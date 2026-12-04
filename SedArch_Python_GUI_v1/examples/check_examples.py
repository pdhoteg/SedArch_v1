"""Measures and figures for the example runs.

    python examples/check_examples.py            # every example with a result
    python examples/check_examples.py 04_birdsfoot_lobes ...

For each example it reads output/result.gridb, prints measures to compare
with the analog named in NOTE.md and writes output/summary.png: initial and
final surface with the shorelines, deposit thickness and composition, and a
west-east and a south-north section coloured by composition.
"""

from __future__ import annotations

import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TYPE_NAMES = {2.0: 'gravel', 0.25: 'sand', 0.02: 'mud', 1.0: 'carbonate'}
TYPE_COLORS = {'gravel': (0.80, 0.45, 0.15), 'sand': (0.98, 0.85, 0.35),
               'mud': (0.45, 0.50, 0.42), 'carbonate': (0.30, 0.65, 0.90)}
# Section lines: (west-east row y in km, south-north column x in km)
SECTIONS = {'01_scree_apron': (5.2, 3.5), '15_halfgraben_lake': (5.0, 8.0),
            '16_thrustfront_wedge': (5.0, 6.0),
            '17_releasing_bend_trough': (5.0, 7.5),
            '10_lagoon_ring': (5.0, 8.0), '12_pinnacle_field': (4.5, 7.5),
            '13_basin_floor_lobes': (5.0, 10.0),
            '14_gullied_slope': (4.5, 6.0)}


# ------------------------------------------------------------- reading

def read_gridb(path):
    """Records of a .gridb result as (keyword, value) in file order"""
    with open(path, 'rb') as f:
        data = f.read()
    if data[:8] != b'SEDGRIDB':
        raise ValueError(f'{path} is not a .gridb file')
    pos, out = 12, []

    def u32():
        nonlocal pos
        v = struct.unpack_from('<I', data, pos)[0]
        pos += 4
        return v

    def floats(n):
        nonlocal pos
        a = np.frombuffer(data, '<f4', n, pos)
        pos += 4 * n
        return a

    while pos < len(data):
        kind = data[pos]
        klen = struct.unpack_from('<H', data, pos + 1)[0]
        key = data[pos + 3:pos + 3 + klen].decode()
        pos += 3 + klen
        if kind == 0:
            out.append(('', None))
        elif kind == 1:
            out.append((key, float(floats(1)[0])))
        elif kind == 2:
            out.append((key, floats(u32()).copy()))
        elif kind == 3:
            nx, ny = u32(), u32()
            out.append((key, floats(nx * ny).reshape(ny, nx).T.copy()))
        elif kind in (7, 10):
            n = u32()
            out.append((key, data[pos:pos + n].decode()))
            pos += n
        else:
            raise ValueError(f'{path}: record kind {kind} not expected')
    return out


class Result:
    def __init__(self, path):
        recs = read_gridb(path)
        self.diam = []
        self.cellside = 100.0
        steps, cur = [], None
        for k, v in recs:
            if k == 'SED_DIAMETERS':
                self.diam = [float(d) for d in np.atleast_1d(v)]
            elif k == 'CELLSIDE':
                self.cellside = v
            elif k == 'TIME':
                cur = {'time': v, 'sed': []}
                steps.append(cur)
            elif cur is None:
                continue
            elif k == 'SEALEVEL':
                cur['sea'] = v
            elif k == 'BATHYMETRY' or k.startswith('SURFACE_'):
                cur['top'] = v
            elif k.startswith('SED') and k[3:].isdigit():
                cur['sed'].append(v)
            elif k == 'TECTONICS':
                cur['tect'] = v
        self.steps = steps
        self.names = [TYPE_NAMES.get(round(d, 3), f'{d:g} mm')
                      for d in self.diam]
        nx, ny = steps[0]['top'].shape
        self.nx, self.ny = nx, ny
        zero = np.zeros((nx, ny))
        # TECTONICS is the uplift summed since the start. Surfaces are
        # written without it (the uplift is added after writing), so all
        # surfaces share one frame; the surface at the end of step k sat at
        # top + cum[k], and today it sits at top + cum[-1].
        cum = [s.get('tect', zero) for s in steps]
        n = len(steps)
        self.abs_top = [steps[k]['top'] + cum[k] for k in range(n)]
        surf = [None] * n
        for k in range(n):
            # Surfaces moved to their final position ...
            surf[k] = steps[k]['top'] + cum[-1]
        # ... and cut by later erosion
        for k in range(n - 2, -1, -1):
            surf[k] = np.minimum(surf[k], surf[k + 1])
        self.surf = np.array(surf)                 # (n, nx, ny)
        self.cum = cum
        self.frac = np.array([np.array(s['sed']) if s['sed'] else
                              np.zeros((len(self.diam), nx, ny))
                              for s in steps])     # (n, nsed, nx, ny)
        self.sea = np.array([s.get('sea', 0.0) for s in steps])
        self.time = np.array([s['time'] for s in steps])

    def thickness(self):
        return np.diff(self.surf, axis=0)          # (n-1, nx, ny)


# ------------------------------------------------------------- measures

def shoreline_x(top, sea, cellside):
    """Mean x (km) of the first node below sea level along each row"""
    xs = []
    for iy in range(top.shape[1]):
        wet = np.nonzero(top[:, iy] < sea)[0]
        if wet.size:
            xs.append(wet[0] * cellside / 1000)
    return np.mean(xs) if xs else np.nan


def measures(r):
    th = r.thickness()
    tot = th.sum(axis=0)
    cs = r.cellside
    vol = th.clip(0).sum() * cs * cs
    comp = []
    for i, name in enumerate(r.names):
        v = (th.clip(0) * r.frac[1:, i]).sum() * cs * cs
        comp.append((name, v / vol if vol else 0))
    eroded = np.minimum(r.steps[-1]['top'] - r.steps[0]['top'],
                        0).sum() * cs * cs
    m = {
        'time span (ka)': f'{r.time[0]:g} to {r.time[-1]:g}',
        'sea level (m)': f'{r.sea[0]:g} to {r.sea[-1]:g}',
        'deposit volume (km3)': f'{vol / 1e9:.3f}',
        'net erosion volume (km3)': f'{-eroded / 1e9:.3f}',
        'area with > 1 m deposit (km2)':
            f'{(tot > 1).sum() * cs * cs / 1e6:.1f}',
        'max deposit thickness (m)': f'{tot.max():.1f}',
        'composition': ', '.join(f'{n} {p * 100:.0f} %' for n, p in comp),
    }
    s0 = shoreline_x(r.abs_top[0], r.sea[0], cs)
    s1 = shoreline_x(r.abs_top[-1], r.sea[-1], cs)
    if np.isfinite(s0) and np.isfinite(s1):
        m['mean shoreline x (km)'] = f'{s0:.2f} to {s1:.2f} ' \
            f'({"advance" if s1 > s0 else "retreat"} {abs(s1 - s0):.2f} km)'
    top = r.abs_top[-1]
    gy, gx = np.gradient(top, cs)[1], np.gradient(top, cs)[0]
    slope = np.hypot(gx, gy)
    dep = tot > 1
    if dep.any():
        m['median slope on the deposit (%)'] = \
            f'{np.median(slope[dep]) * 100:.2f}'
    return m


# ------------------------------------------------------------- figure

def colours(r, k_from=1):
    """RGB of each deposit layer from its composition"""
    cols = np.array([TYPE_COLORS.get(n, (0.6, 0.6, 0.6)) for n in r.names])
    f = r.frac[k_from:]                              # (n, nsed, nx, ny)
    s = f.sum(axis=1, keepdims=True)
    f = np.where(s > 0, f / np.where(s > 0, s, 1), 0)
    return np.einsum('kixy,ic->kxyc', f, cols)


def figure(r, name, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    cs = r.cellside / 1000
    ext = [0, r.nx * cs, 0, r.ny * cs]
    xk = np.arange(r.nx) * cs
    yk = np.arange(r.ny) * cs
    th = r.thickness()
    tot = th.sum(axis=0)
    rgb = colours(r)
    w = np.clip(th, 0, None)
    mean_rgb = (rgb * w[..., None]).sum(0) / np.maximum(w.sum(0), 1e-6)[..., None]
    mean_rgb[tot < 0.2] = 1.0
    ysec, xsec = SECTIONS.get(name, (5.0, 8.0))
    iy = min(int(round(ysec / cs)), r.ny - 1)
    ix = min(int(round(xsec / cs)), r.nx - 1)

    fig = plt.figure(figsize=(14, 9.5))
    gs = fig.add_gridspec(3, 3, height_ratios=[1, 1, 1.1])
    ax = [fig.add_subplot(gs[0, i]) for i in range(3)]
    for a, k, t in ((ax[0], 0, 'Initial surface'),
                    (ax[1], -1, 'Final surface')):
        z = r.abs_top[k].T
        im = a.imshow(z, origin='lower', extent=ext, cmap='terrain',
                      vmin=min(z.min(), -50), vmax=max(z.max(), 50),
                      aspect='equal')
        a.contour(xk, yk, z, [r.sea[k]], colors='k', linewidths=1.2)
        a.set_title(f'{t} (t = {r.time[k]:g} ka, sea {r.sea[k]:g} m)')
        fig.colorbar(im, ax=a, shrink=0.8, label='m')
    im = ax[2].imshow(tot.T, origin='lower', extent=ext, cmap='viridis',
                      aspect='equal')
    ax[2].contour(xk, yk, tot.T, [-1], colors='r', linewidths=0.8)
    ax[2].set_title('Net deposit thickness (red: >1 m net erosion)')
    fig.colorbar(im, ax=ax[2], shrink=0.8, label='m')
    for a in ax:
        a.axhline(ysec, color='w', lw=0.8, ls='--')
        a.axvline(xsec, color='w', lw=0.8, ls='--')

    a = fig.add_subplot(gs[1, 0])
    a.imshow(np.transpose(mean_rgb, (1, 0, 2)), origin='lower', extent=ext,
             aspect='equal')
    a.set_title('Deposit composition (thickness-weighted)')
    a.legend(handles=[Patch(color=TYPE_COLORS.get(n, (0.6, 0.6, 0.6)),
                            label=n) for n in r.names],
             loc='upper right', fontsize=7)
    a = fig.add_subplot(gs[1, 1:])
    _section(a, r, rgb, xk, r.surf[:, :, iy], rgb[:, :, iy],
             f'West-east section at y = {ysec:g} km')
    a = fig.add_subplot(gs[2, :])
    _section(a, r, rgb, yk, r.surf[:, ix, :], rgb[:, ix, :],
             f'South-north section at x = {xsec:g} km')
    title = open(os.path.join(HERE, name, 'run.toml')).readline()[2:].strip()
    fig.suptitle(f'{name}: {title}', fontsize=13)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def _section(a, r, rgb, d, surf, col, title):
    n = surf.shape[0]
    for k in range(n - 1):
        lo, hi = surf[k], surf[k + 1]
        if np.all(hi - lo < 0.01):
            continue
        for j in range(len(d) - 1):
            if hi[j] - lo[j] < 0.01 and hi[j + 1] - lo[j + 1] < 0.01:
                continue
            a.fill_between(d[j:j + 2], lo[j:j + 2], hi[j:j + 2],
                           color=col[k, j], lw=0)
    a.fill_between(d, surf[0], surf[0].min() - 10, color='0.85', lw=0)
    for k in range(0, n, 5):
        a.plot(d, surf[k], color='k', lw=0.3)
    a.plot(d, surf[-1], color='k', lw=1)
    lo, hi = surf[0].min() - 10, surf.max()
    if lo - 0.2 * (hi - lo) < r.sea[-1] < hi + 0.2 * (hi - lo):
        a.axhline(r.sea[-1], color='b', lw=0.8, ls='--')
        title += ' (blue: final sea level)'
    a.set_ylim(lo, hi + 0.05 * (hi - lo))
    a.set_xlim(d[0], d[-1])
    a.set_xlabel('km')
    a.set_ylabel('m')
    a.set_title(title + ' (time lines every 5 steps)')


def main(argv):
    names = argv or sorted(n for n in os.listdir(HERE)
                           if n[:2].isdigit() and os.path.isdir(
                               os.path.join(HERE, n)))
    for name in names:
        res = os.path.join(HERE, name, 'output', 'result.gridb')
        if not os.path.exists(res):
            print(f'{name}: no result yet')
            continue
        r = Result(res)
        print(f'\n{name}')
        for k, v in measures(r).items():
            print(f'  {k:34s} {v}')
        figure(r, name, os.path.join(HERE, name, 'output', 'summary.png'))


if __name__ == '__main__':
    main(sys.argv[1:])
