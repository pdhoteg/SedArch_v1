"""Measures and figures for the example runs.

    python examples/check_examples.py            # every example with a result
    python examples/check_examples.py 04_birdsfoot_lobes ...

For each example it reads output/result.gridb, prints measures to compare
with the analog named in NOTE.md and writes output/summary.png: initial and
final surface with the shorelines, deposit thickness and composition, and a
west-east and a south-north section coloured by composition. Where the
run wrote synthetic seismic (output/*.sgy) and wells (output/*.las) it also
checks them and draws output/seismic.png; where it tracked provenance
(PROV_ maps) it draws output/provenance.png: the deposit and the sections
coloured by source, and the source logs of the wells; where it classed
facies (FACIES maps) it draws output/facies.png: net-to-gross, the part of
the net in the largest body, the facies logs of the wells and sections by
facies and by net body. Where the run wrote checkpoints (output/*.ckpt) it
lists them and checks their headers. For an ensemble or
calibration (ensemble.toml) it reports output/ensemble and draws
output/summary.png. The measures and the figure come from sedarch_check.py,
which works on any result.
"""

from __future__ import annotations

import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from sedarch_check import (Result, measures, figure, colours,  # noqa: E402
                           _section, TYPE_COLORS)

# Section lines: (west-east row y in km, south-north column x in km)
SECTIONS = {'01_scree_apron': (5.2, 3.5), '15_halfgraben_lake': (5.0, 8.0),
            '16_thrustfront_wedge': (5.0, 6.0),
            '17_releasing_bend_trough': (5.0, 7.5),
            '10_lagoon_ring': (5.0, 8.0), '12_pinnacle_field': (4.5, 7.5),
            '13_basin_floor_lobes': (5.0, 10.0),
            '14_gullied_slope': (4.5, 6.0),
            '28_offset_fan_belt': (5.0, 5.5),
            '33_detachment_fold_growth': (5.0, 9.0),
            '43_pelagic_drape_ccd': (5.0, 7.0),
            '45_salt_withdrawal_minibasins': (2.0, 12.5),
            '52_synthetic_seismic_margin': (5.0, 11.5),
            '53_rift_provenance_fans': (5.0, 7.5),
            '54_shoreface_facies_cycles': (5.0, 8.5),
            '55_gulf_rift_checkpoints': (5.2, 6.2)}


# ------------------------------------------------------------- synthetics

def read_segy(path):
    """Traces (n, ns), sample interval (ms), and per trace (inline,
    crossline, cdp x, cdp y, elevation) of a SEG-Y file written by SedArch"""
    with open(path, 'rb') as f:
        b = f.read()
    dt = struct.unpack('>H', b[3216:3218])[0] / 1000.0
    ns = struct.unpack('>H', b[3220:3222])[0]
    size = 240 + 4 * ns
    n = (len(b) - 3600) // size
    tr = np.zeros((n, ns), np.float32)
    head = []
    for k in range(n):
        o = 3600 + k * size
        h = b[o:o + 240]
        il, xl = struct.unpack('>ii', h[188:196])
        x, y = struct.unpack('>ii', h[180:188])
        elev = struct.unpack('>i', h[44:48])[0]
        head.append((il, xl, x / 100, y / 100, elev / 100))
        tr[k] = np.frombuffer(b, '>f4', ns, o + 240)
    return tr, dt, np.array(head)


def read_las(path):
    """Well name, x, y and the curves (name -> array; null as NaN) with
    the other values of the ~Well section (name -> number)"""
    well, x, y, names, rows = '', 0.0, 0.0, [], []
    params = {}
    section = ''
    with open(path) as f:
        for line in f:
            if line.startswith('~'):
                section = line[1].upper()
                continue
            if section == 'W':
                key = line.split('.')[0].strip()
                val = line[line.index('.') + 1:line.rindex(':')].split(
                    None, 1)[-1].strip()
                if key == 'WELL':
                    well = val
                elif key == 'X':
                    x = float(val)
                elif key == 'Y':
                    y = float(val)
                elif key not in ('STRT', 'STOP', 'STEP', 'NULL'):
                    params[key] = float(val)
            elif section == 'C':
                names.append(line.split('.')[0].strip())
            elif section == 'A' and line.strip():
                rows.append([float(v) for v in line.split()])
    a = np.array(rows).reshape(-1, len(names))
    a[a == -999.25] = np.nan
    curves = {n: a[:, i] for i, n in enumerate(names)}
    curves.update(params)                          # BASE, TBASE, DATUM, SEA
    return well, x, y, curves


def ricker(t, f):
    a = (np.pi * f * t) ** 2
    return np.where(a > 40, 0.0, (1 - 2 * a) * np.exp(-a))


def rock(phi, vm, rhom, vf=1500.0, rhof=1030.0):
    """Velocity of the synthetics (Raymer-Hunt-Gardner, Wood, slowness
    interpolated between porosities 0.37 and 0.47)"""
    def raymer(p):
        return (1 - p) ** 2 * vm + p * vf

    def wood(p):
        rho = p * rhof + (1 - p) * rhom
        comp = p / (rhof * vf * vf) + (1 - p) / (rhom * vm * vm)
        return np.sqrt(1 / (rho * comp))
    if phi <= 0.37:
        return raymer(phi)
    if phi >= 0.47:
        return wood(phi)
    a = (phi - 0.37) / 0.10
    return 1 / ((1 - a) / raymer(0.37) + a / wood(0.47))


def check_well(c, run, trace, dt):
    """Check a synthetic well against the rock physics and the trace:
    velocity and density made again from its porosity and fractions
    (largest relative difference), and the trace made again from its
    impedance blocks (correlation with the SEG-Y trace)"""
    import tomllib
    sy = tomllib.loads(run)['synthetic']
    seds = sorted(k for k in c if k.startswith('SED') and k[3:].isdigit())
    n = len(seds)

    def per(key, d):
        v = sy.get(key, d)
        return np.array(v if isinstance(v, list) else [v] * n, float)
    vm, rhom = per('matrix_velocity', 0), per('grain_density', 2650)
    vf, rhof = sy.get('fluid_velocity', 1500), sy.get('fluid_density', 1030)
    ib = sy.get('basement_velocity', 4500) * sy.get('basement_density', 2600)
    f = sy['frequency']
    ok = np.isfinite(c['VP'])
    if not ok.any():
        return np.nan, np.nan
    fr = np.array([c[k][ok] for k in seds])
    fr = fr / fr.sum(0)
    phi = c['PHI'][ok]
    vmat = 1 / (fr / vm[:, None]).sum(0)
    rm = (fr * rhom[:, None]).sum(0)
    v = np.array([rock(p, a, b, vf, rhof) for p, a, b in zip(phi, vmat, rm)])
    rho = phi * rhof + (1 - phi) * rm
    err = max(np.max(np.abs(v / c['VP'][ok] - 1)),
              np.max(np.abs(rho / c['RHOB'][ok] - 1)))
    # Impedance blocks: an interface half a step above the first sample
    # of a new value; the sea above, the basement below
    ai = c['AI'][ok] * 1e3
    tw = c['TWT'][ok] * 1e-3
    above = rhof * vf if c['SEA'] > c['ELEV'][0] else ai[0]
    st, sr = [], []
    for i in range(len(ai)):
        if ai[i] != above:
            t = tw[i] if i == 0 else 0.5 * (tw[i - 1] + tw[i])
            st.append(t)
            sr.append((ai[i] - above) / (ai[i] + above))
            above = ai[i]
    st.append(c['TBASE'] * 1e-3)
    sr.append((ib - above) / (ib + above))
    st, sr = np.array(st), np.array(sr)
    tt = np.arange(trace.size) * dt * 1e-3
    win = (tt > tw[0] - 0.01) & (tt < c['TBASE'] * 1e-3 + 0.01)
    own = (sr[None, :] * ricker(tt[win, None] - st[None, :], f)).sum(1)
    return err, float(np.corrcoef(own, trace[win])[0, 1])


def seismic_report(r, name, folder, path):
    """Check the synthetic seismic and wells of a run and draw them"""
    import glob
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    run = open(os.path.join(HERE, name, 'run.toml')).read()
    freq = float(run.split('frequency =')[1].split()[0])
    lines = {os.path.basename(p)[:-4]: read_segy(p)
             for p in sorted(glob.glob(os.path.join(folder, '*.sgy')))}
    wells = [read_las(p) for p in sorted(glob.glob(os.path.join(folder,
                                                                '*.las')))]
    cs = r.cellside
    print('  synthetic seismic (Ricker {:g} Hz)'.format(freq))
    for k, (tr, dt, hd) in lines.items():
        print(f'    {k:18s} {tr.shape[0]} traces x {tr.shape[1]} samples '
              f'of {dt:g} ms, peak amplitude {np.abs(tr).max():.3f}')
    dip = next(iter(lines.values()))
    for well, x, y, c in wells:
        ok = np.isfinite(c['VP'])
        h, t0, t1 = c['BASE'], c['TWT'][0], c['TBASE']
        vint = 2 * h / ((t1 - t0) * 1e-3) if t1 > t0 else np.nan
        sand = np.nanmean(c['SED2'][ok]) if ok.any() else np.nan
        # Same trace in the SEG-Y line (by its coordinates)
        tr, dt, hd = dip
        j = np.argmin(np.hypot(hd[:, 2] - x, hd[:, 3] - y))
        trace = tr[j]
        tt = np.arange(trace.size) * dt
        seis = np.interp(c['TWT'], tt, trace)
        tie = np.corrcoef(seis, c['SYN'])[0, 1]
        rock_err, rec = check_well(c, run, trace, dt)
        print(f'    well {well}: {h:.1f} m of deposit in {t1 - t0:.1f} ms '
              f'(mean velocity {vint:.0f} m/s), porosity '
              f'{np.nanmax(c["PHI"]):.2f} to {np.nanmin(c["PHI"]):.2f}, '
              f'sand {sand * 100:.0f} %, top Vp {c["VP"][0]:.0f} m/s; '
              f'tie SEG-Y/LAS r = {tie:.4f}; from the logs: velocity and '
              f'density within {rock_err * 100:.4f} %, trace r = {rec:.3f}')

    fig = plt.figure(figsize=(15, 11))
    gs = fig.add_gridspec(3, 4, height_ratios=[1, 1, 1.15])
    ysec = SECTIONS.get(name, (5.0, 8.0))[0]
    iy = min(int(round(ysec * 1000 / cs)), r.ny - 1)
    xk = np.arange(r.nx) * cs / 1000
    a = fig.add_subplot(gs[0, :])
    _section(a, r, xk, r.surf[:, :, iy], colours(r)[:, :, iy],
             f'Geological dip section at y = {ysec:g} km')
    for well, x, y, c in wells:
        a.axvline(x / 1000, color='m', lw=1)
        a.text(x / 1000, a.get_ylim()[0], ' ' + well, color='m',
               fontsize=8, ha='left', va='bottom')
    for row, (k, (tr, dt, hd)) in zip((1, 2), lines.items()):
        if row == 2:
            a = fig.add_subplot(gs[2, :2])
        else:
            a = fig.add_subplot(gs[1, :])
        along = hd[:, 2] if np.ptp(hd[:, 2]) > np.ptp(hd[:, 3]) else hd[:, 3]
        along = along / 1000
        v = np.percentile(np.abs(tr), 99.5)
        busy = np.nonzero(np.abs(tr).max(0) > 0.02 * v)[0]
        t0 = max(busy[0] - 10, 0) * dt
        t1 = min(busy[-1] + 10, tr.shape[1] - 1) * dt
        a.imshow(tr.T, aspect='auto', cmap='seismic', vmin=-v, vmax=v,
                 extent=[along[0], along[-1], tr.shape[1] * dt, 0])
        a.set_ylim(t1, t0)
        a.set_ylabel('two-way time (ms)')
        a.set_xlabel('km')
        a.set_title(f'Synthetic seismic: {k} (Ricker {freq:g} Hz; red: '
                    'impedance increase)')
        if row == 1:
            for well, x, y, c in wells:
                a.axvline(x / 1000, color='m', lw=0.8)
    # Logs of the deepest well against the trace
    well, x, y, c = max(wells, key=lambda w: np.nanmax(w[3]['DEPT']))
    tr, dt, hd = dip
    j = np.argmin(np.hypot(hd[:, 2] - x, hd[:, 3] - y))
    tt = np.arange(tr.shape[1]) * dt
    ok = np.isfinite(c['VP'])
    a = fig.add_subplot(gs[2, 2])
    a.plot(c['VP'][ok], c['TWT'][ok], 'k', lw=1, label='Vp (m/s)')
    a.plot(c['RHOB'][ok], c['TWT'][ok], 'g', lw=1, label='density (kg/m3)')
    a.set_ylim(c['TWT'][ok][-1] + 5, c['TWT'][0] - 5)
    a.set_ylabel('two-way time (ms)')
    a.legend(fontsize=7, loc='lower left')
    a.set_title(f'{well}: logs')
    b = fig.add_subplot(gs[2, 3], sharey=a)
    sand = c['SED2'][ok] + c['SED1'][ok]
    b.fill_betweenx(c['TWT'][ok], 0, sand, color=TYPE_COLORS['sand'],
                    step='mid', label='sand + gravel fraction')
    b.plot(tr[j] / max(np.abs(tr[j]).max(), 1e-9) * 0.5 + 0.5, tt, 'b',
           lw=1, label='trace (SEG-Y)')
    b.plot(c['SYN'] / max(np.abs(tr[j]).max(), 1e-9) * 0.5 + 0.5,
           c['TWT'], 'r:', lw=1.5, label='SYN (LAS)')
    b.set_xlim(0, 1)
    b.legend(fontsize=7, loc='lower left')
    b.set_title(f'{well}: lithology and synthetic')
    title = open(os.path.join(HERE, name, 'run.toml')).readline()[2:].strip()
    fig.suptitle(f'{name}: {title}', fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# ------------------------------------------------------------- provenance

SOURCE_COLORS = [(0.55, 0.55, 0.55), (0.15, 0.45, 0.85), (0.85, 0.35, 0.15),
                 (0.20, 0.65, 0.30), (0.75, 0.25, 0.70), (0.95, 0.75, 0.15),
                 (0.40, 0.80, 0.85), (0.50, 0.30, 0.10)]


def source_colours(r, k_from=1):
    """RGB of each deposit layer from the parts of its sources"""
    cols = np.array([SOURCE_COLORS[i % len(SOURCE_COLORS)]
                     for i in range(len(r.sources))])
    f = r.prov[k_from:]
    s = f.sum(axis=1, keepdims=True)
    f = np.where(s > 0, f / np.where(s > 0, s, 1), 0)
    return np.einsum('kixy,ic->kxyc', f, cols)


def provenance_report(r, name, folder, path):
    """Sources of the deposit: map and sections coloured by source, and
    the source logs of the synthetic wells"""
    import glob
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    cs = r.cellside / 1000
    ext = [0, r.nx * cs, 0, r.ny * cs]
    xk, yk = np.arange(r.nx) * cs, np.arange(r.ny) * cs
    th = np.clip(r.thickness(), 0, None)
    tot = th.sum(0)
    rgb = source_colours(r)
    mean = (rgb * th[..., None]).sum(0) / np.maximum(tot, 1e-6)[..., None]
    mean[tot < 0.2] = 1.0
    wells = [read_las(p) for p in sorted(glob.glob(os.path.join(folder,
                                                                '*.las')))]
    print('  provenance (thickness-weighted parts of the deposit)')
    for i, t in enumerate(r.sources):
        part = (th * r.prov[1:, i]).sum(0) / np.maximum(tot, 1e-6)
        big = tot > 1
        main = (part > 0.5) & big
        print(f'    {t:12s} main source over {main.sum() * cs * cs:.1f} km2'
              + (f', max part {part[big].max():.2f}' if big.any() else ''))
    for well, x, y, c in wells:
        keys = [k for k in c if isinstance(c[k], np.ndarray) and
                k.startswith('PROV_')]
        ok = np.isfinite(c['VP'])
        if not keys or not ok.any():
            continue
        s = sum(c[k][ok] for k in keys)
        print(f'    well {well}: {c["BASE"]:.1f} m; ' + ', '.join(
            f'{k[5:].lower()} {np.mean(c[k][ok]) * 100:.0f} %'
            for k in keys) + f' (curves sum to 1 within '
            f'{np.abs(s - 1).max():.1e})')

    ysec, xsec = SECTIONS.get(name, (5.0, 8.0))
    iy = min(int(round(ysec / cs)), r.ny - 1)
    ix = min(int(round(xsec / cs)), r.nx - 1)
    fig = plt.figure(figsize=(14, 9.5))
    gs = fig.add_gridspec(2, 3, height_ratios=[1, 1])
    a = fig.add_subplot(gs[0, 0])
    a.imshow(np.transpose(mean, (1, 0, 2)), origin='lower', extent=ext,
             aspect='equal')
    a.contour(xk, yk, r.abs_top[-1].T, [r.sea[-1]], colors='k',
              linewidths=1.0)
    a.axhline(ysec, color='k', lw=0.8, ls='--')
    a.axvline(xsec, color='k', lw=0.8, ls='--')
    for well, x, y, c in wells:
        a.plot(x / 1000, y / 1000, 'm^', ms=7)
        a.text(x / 1000, y / 1000, ' ' + well, color='m', fontsize=7)
    a.set_title('Source of the deposit (thickness-weighted)')
    a.legend(handles=[Patch(color=SOURCE_COLORS[i % len(SOURCE_COLORS)],
                            label=t) for i, t in enumerate(r.sources)],
             loc='upper right', fontsize=7)
    a = fig.add_subplot(gs[0, 1:])
    _section(a, r, xk, r.surf[:, :, iy], rgb[:, :, iy],
             f'West-east section at y = {ysec:g} km, coloured by source')
    a = fig.add_subplot(gs[1, :2])
    _section(a, r, yk, r.surf[:, ix, :], rgb[:, ix, :],
             f'South-north section at x = {xsec:g} km, coloured by source')
    a = fig.add_subplot(gs[1, 2])
    for j, (well, x, y, c) in enumerate(wells):
        keys = [k for k in c if isinstance(c[k], np.ndarray) and
                k.startswith('PROV_')]
        ok = np.isfinite(c['VP'])
        left = np.full(ok.sum(), float(j))
        for k in keys:
            i = r.sources.index(k[5:].lower()) if k[5:].lower() in \
                r.sources else 0
            a.fill_betweenx(c['DEPT'][ok], left, left + c[k][ok] * 0.9,
                            color=SOURCE_COLORS[i % len(SOURCE_COLORS)],
                            step='mid', lw=0)
            left = left + c[k][ok] * 0.9
        a.text(j + 0.45, 0, well, ha='center', va='bottom', fontsize=8)
    a.invert_yaxis()
    a.set_xticks([])
    a.set_ylabel('depth below the final surface (m)')
    a.set_title('Source logs of the wells (PROV_ curves)')
    title = open(os.path.join(HERE, name, 'run.toml')).readline()[2:].strip()
    fig.suptitle(f'{name}: {title}', fontsize=13)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# ------------------------------------------------------------- ensembles

# Short names of ensemble parameters for the figures
PARAM_LABELS = {
    'channel[1].sources[1][5]': 'sand supply (m3/s)',
    'tectonics[1].factor': 'subsidence factor (m/ka)',
    'time.sealevel_curve[2][2]': 'sea level at the end (m)',
    'dispersion[1].factor': 'dispersion (m2/ka)',
}


# ------------------------------------------------------------- facies

FACIES_COLORS = [(0.95, 0.75, 0.10), (0.55, 0.75, 0.35), (0.95, 0.50, 0.15),
                 (0.70, 0.60, 0.45), (0.85, 0.25, 0.20), (0.45, 0.50, 0.60),
                 (0.40, 0.75, 0.85), (0.60, 0.35, 0.70), (0.30, 0.55, 0.30),
                 (0.80, 0.80, 0.80)]


def facies_classes(name):
    """[[facies]] tables of the run file of an example"""
    import tomllib
    with open(os.path.join(HERE, name, 'run.toml'), 'rb') as f:
        t = tomllib.load(f).get('facies', [])
    return [t] if isinstance(t, dict) else t


def facies_class(classes, frac, depth, thick):
    """Class (from 1; 0: none) of deposits with the parts frac (nsed, ...)
    of the grain classes, water depth and thickness"""
    out = np.zeros(depth.shape, int)
    for i, c in reversed(list(enumerate(classes))):
        ok = np.ones(depth.shape, bool)
        if 'water_depth' in c:
            ok &= (depth >= c['water_depth'][0]) & \
                (depth <= c['water_depth'][1])
        if 'thickness' in c:
            ok &= (thick >= c['thickness'][0]) & (thick <= c['thickness'][1])
        if 'fraction' in c:
            f = sum(frac[k - 1] for k in c['sediments'])
            ok &= (f >= c['fraction'][0]) & (f <= c['fraction'][1])
        out[ok] = i + 1
    return out


def net_bodies(surf, net):
    """Join net layers (net (n-1, nx, ny); layer k between surf[k] and
    surf[k + 1]) as the simulator does: up a column across empty layers, and
    across neighbouring columns where they overlap in elevation. Return
    the volume per node of each body (m), largest first, and the body
    (rank from 1; 0: not net) of every layer"""
    lo, hi = surf[:-1], surf[1:]
    full = hi - lo > 1e-4
    net = net & full
    nk, nx, ny = net.shape
    parent = np.arange(nk * nx * ny)

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def unite(a, b):
        a, b = find(a), find(b)
        if a != b:
            parent[max(a, b)] = min(a, b)

    def cell(k, x, y):
        return (k * nx + x) * ny + y
    for x in range(nx):
        for y in range(ny):
            ks = np.nonzero(full[:, x, y])[0]
            for a, b in zip(ks[:-1], ks[1:]):
                if net[a, x, y] and net[b, x, y]:
                    unite(cell(a, x, y), cell(b, x, y))
    for x in range(nx):
        for y in range(ny):
            pa = np.nonzero(net[:, x, y])[0]
            if not len(pa):
                continue
            for x2, y2 in ((x + 1, y), (x, y + 1)):
                if x2 >= nx or y2 >= ny:
                    continue
                pb = np.nonzero(net[:, x2, y2])[0]
                i = j = 0
                while i < len(pa) and j < len(pb):
                    p, q = pa[i], pb[j]
                    if min(hi[p, x, y], hi[q, x2, y2]) > \
                            max(lo[p, x, y], lo[q, x2, y2]):
                        unite(cell(p, x, y), cell(q, x2, y2))
                    if hi[p, x, y] < hi[q, x2, y2]:
                        i += 1
                    else:
                        j += 1
    cells = np.nonzero(net.ravel())[0]
    roots = np.array([find(c) for c in cells])
    th = (hi - lo).ravel()[cells]
    ids, inv = np.unique(roots, return_inverse=True)
    vol = np.bincount(inv, th)
    order = np.argsort(-vol, kind='stable')
    rank = np.empty(len(ids), int)
    rank[order] = np.arange(1, len(ids) + 1)
    body = np.zeros(nk * nx * ny, int)
    body[cells] = rank[inv]
    return vol[order], body.reshape(nk, nx, ny)


def facies_report(r, name, folder, path):
    """Facies of the deposit: the classes checked from the grain fractions
    and water depths, net-to-gross and the net bodies checked by a second
    count, maps, sections by facies and by body, and the facies logs of
    the synthetic wells"""
    import glob
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    classes = facies_classes(name)
    names = [c['name'] for c in classes]
    isnet = np.array([False] + [bool(c.get('net', False)) for c in classes])
    cs = r.cellside / 1000
    area = r.cellside ** 2
    ext = [0, r.nx * cs, 0, r.ny * cs]
    xk, yk = np.arange(r.nx) * cs, np.arange(r.ny) * cs
    th = np.clip(r.thickness(), 0, None)
    fac = r.facies[1:].round().astype(int)            # (n-1, nx, ny)

    # Classes again from the SED maps, water depth and the rise of the
    # surface in the step (the thickness of the step's deposit)
    same = total = 0
    for k in range(1, len(r.steps)):
        dep = fac[k - 1] > 0
        if not dep.any():
            continue
        depth = r.sea[k] - r.abs_top[k]
        rise = r.steps[k]['top'] - r.steps[k - 1]['top']
        c = facies_class(classes, r.frac[k], depth, rise)
        same += (c[dep] == fac[k - 1][dep]).sum()
        total += dep.sum()
    gross = th.sum()
    vols = [(th * (fac == i)).sum() for i in range(len(classes) + 1)]
    netv = sum(v for i, v in enumerate(vols) if isnet[i])
    print('  facies (thickness-weighted, from the FACIES maps of each step)')
    for i, v in enumerate(vols):
        if i == 0 and v <= 0:
            continue
        print(f'    {"(none)" if i == 0 else names[i - 1]:20s} '
              f'{v * area / 1e9:.4f} km3  {v / max(gross, 1e-9):.3f}'
              + ('  net' if isnet[i] else ''))
    print(f'    classes again from the SED maps and water depth: '
          f'{same / max(total, 1) * 100:.1f} % of {total} deposits agree '
          '(SED is the top layer of the step, the class is of all the '
          'layers it added)')
    netmap = (th * isnet[fac]).sum(0)
    print(f'    net from the FACIES maps {netv * area / 1e9:.4f} km3, '
          f'net-to-gross {netv / max(gross, 1e-9):.3f}; NET_THICKNESS '
          f'{r.net.sum() * area / 1e9:.4f} km3: within '
          f'{abs(netv - r.net.sum()) / max(r.net.sum(), 1e-9) * 100:.1f} % '
          '(nodes cut and filled within a step differ)')
    vol, body = net_bodies(r.surf, isnet[fac])
    if len(vol):
        print(f'    net bodies counted again: {len(vol)}, the largest '
              f'{vol[0] * area / 1e9:.4f} km3 ({vol[0] / vol.sum():.3f} of '
              'the net)')
    if r.body is not None:
        same_body = ((body == 1) == (r.body == 1))[th > 1e-4].mean()
        print(f'    largest body: same layers as NET_BODY at '
              f'{same_body * 100:.1f} % of the layers')
    wells = [read_las(p) for p in sorted(glob.glob(os.path.join(folder,
                                                                '*.las')))]
    for well, x, y, c in wells:
        if 'FACIES' not in c:
            continue
        ok = np.isfinite(c['VP'])
        f = c['FACIES'][ok].round().astype(int)
        parts = [(names[i - 1], (f == i).mean()) for i in range(1,
                                                                 len(names) + 1)]
        print(f'    well {well}: {c["BASE"]:.1f} m; ' + ', '.join(
            f'{n} {p * 100:.0f} %' for n, p in parts if p > 0))

    colours = np.array([(1.0, 1.0, 1.0)] + [FACIES_COLORS[i % len(
        FACIES_COLORS)] for i in range(len(names))])
    ysec, xsec = SECTIONS.get(name, (5.0, 8.0))
    iy = min(int(round(ysec / cs)), r.ny - 1)
    fig = plt.figure(figsize=(14, 12))
    gs = fig.add_gridspec(3, 3, height_ratios=[1, 0.8, 0.8])
    for j, (m, t, cmap) in enumerate((
            (r.ntg, 'Net-to-gross (NET_TO_GROSS)', 'YlOrBr'),
            (r.connected, 'Part of the net in the largest body '
             '(CONNECTED_FRACTION)', 'viridis'))):
        a = fig.add_subplot(gs[0, j])
        im = a.imshow(np.where(th.sum(0) > 0.2, m, np.nan).T, origin='lower',
                      extent=ext, aspect='equal', cmap=cmap, vmin=0, vmax=1)
        fig.colorbar(im, ax=a, shrink=0.8)
        a.contour(xk, yk, r.abs_top[-1].T, [r.sea[-1]], colors='b',
                  linewidths=1.0)
        a.axhline(ysec, color='k', lw=0.8, ls='--')
        for well, x, y, c in wells:
            a.plot(x / 1000, y / 1000, 'm^', ms=7)
            a.text(x / 1000, y / 1000, ' ' + well, color='m', fontsize=7)
        a.set_title(t, fontsize=10)
    a = fig.add_subplot(gs[0, 2])
    for j, (well, x, y, c) in enumerate(wells):
        if 'FACIES' not in c:
            continue
        ok = np.isfinite(c['VP'])
        f = c['FACIES'][ok].round().astype(int)
        d = c['DEPT'][ok]
        for i in range(1, len(names) + 1):
            a.fill_betweenx(d, j, j + 0.8, where=f == i, color=colours[i],
                            step='mid', lw=0)
        a.text(j + 0.4, 0, well, ha='center', va='bottom', fontsize=8)
    a.invert_yaxis()
    a.set_xticks([])
    a.set_ylabel('depth below the final surface (m)')
    a.set_title('Facies logs of the wells (FACIES curves)', fontsize=10)
    a = fig.add_subplot(gs[1, :])
    col = colours[fac]
    _section(a, r, xk, r.surf[:, :, iy], col[:, :, iy],
             f'West-east section at y = {ysec:g} km, coloured by facies')
    a.legend(handles=[Patch(color=colours[i + 1], label=n + (' (net)' if
                                                            isnet[i + 1]
                                                            else ''))
                      for i, n in enumerate(names)], loc='lower left',
             fontsize=7, ncol=3)
    a = fig.add_subplot(gs[2, :])
    b = r.body if r.body is not None else body
    bc = np.where((b == 1)[..., None], np.array([0.85, 0.15, 0.15]),
                  np.where((b > 1)[..., None], np.array([0.95, 0.70, 0.30]),
                           np.array([0.85, 0.85, 0.85])))
    _section(a, r, xk, r.surf[:, :, iy], bc[:, :, iy],
             f'West-east section at y = {ysec:g} km: the largest net body '
             '(red), other net bodies (orange)')
    title = open(os.path.join(HERE, name, 'run.toml')).readline()[2:].strip()
    fig.suptitle(f'{name}: {title}', fontsize=13)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)




def read_csv(path):
    with open(path) as f:
        rows = [line.rstrip('\n').split(',') for line in f if line.strip()]
    return rows[0], rows[1:]


def ensemble_report(name, folder, path):
    """Print the sensitivity ranking of an ensemble and draw its figure:
    mu* (or the rank correlation) of every measure and parameter, and each
    of the first two measures against its most influential parameter"""
    head, rows = read_csv(os.path.join(folder, 'members.csv'))
    shead, srows = read_csv(os.path.join(folder, 'sensitivity.csv'))
    ok = [r for r in rows if r[1] == 'ok']
    params = [h for h in head[2:] if any(h == s[1] for s in srows)]
    meas = [h for h in head[2 + len(params):]]
    morris = shead[2] == 'mu_star'
    val = {(s[0], s[1]): float(s[2]) for s in srows}
    print(f'  members: {len(rows)} ({len(rows) - len(ok)} failed), '
          f'{"Morris mu* per whole range" if morris else "Spearman rho"}')
    top = {}
    for m in meas:
        order = sorted(params, key=lambda p: -abs(val[(m, p)]))
        top[m] = order
        print(f'  {m:20s} ' + ', '.join(
            f'{PARAM_LABELS.get(p, p)} {val[(m, p)]:.3g}' for p in order))
    col = {h: i for i, h in enumerate(head)}

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(16, 5.2),
                           gridspec_kw={'width_ratios': [1.3, 1, 1]})
    a = ax[0]
    grid = np.array([[abs(val[(m, p)]) for p in params] for m in meas])
    norm = grid / np.maximum(grid.max(axis=1, keepdims=True), 1e-12)
    a.imshow(norm, cmap='Blues', vmin=0, vmax=1, aspect='auto')
    for i in range(len(meas)):
        for j in range(len(params)):
            a.text(j, i, f'{grid[i, j]:.3g}', ha='center', va='center',
                   color='w' if norm[i, j] > 0.6 else 'k', fontsize=9)
    a.set_xticks(range(len(params)))
    a.set_xticklabels([PARAM_LABELS.get(p, p) for p in params],
                      rotation=25, ha='right', fontsize=8)
    a.set_yticks(range(len(meas)))
    a.set_yticklabels(meas, fontsize=8)
    a.set_title(('Morris mu* (measure units per whole range)' if morris else
                 '|Spearman rank correlation|') + '\nshaded per measure')
    for a, m in zip(ax[1:], meas[:2]):
        p, q = top[m][0], top[m][1]
        x = [float(r[col[p]]) for r in ok]
        y = [float(r[col[m]]) for r in ok]
        c = [float(r[col[q]]) for r in ok]
        sc = a.scatter(x, y, c=c, cmap='viridis', s=30, edgecolors='k',
                       linewidths=0.4)
        fig.colorbar(sc, ax=a, label=PARAM_LABELS.get(q, q))
        a.set_xlabel(PARAM_LABELS.get(p, p))
        a.set_ylabel(m)
        a.set_title(f'{m}: most influential parameter')
        a.grid(alpha=0.3)
    fig.suptitle(f'{name}: {len(rows)} members')
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def calibration_report(name, folder, path):
    """Print the best member of a calibration and draw its figure: the
    misfit of the members in order, the members in the plane of two
    parameters, and the fit of the best member to each target"""
    head, rows = read_csv(os.path.join(folder, 'members.csv'))
    _, best = read_csv(os.path.join(folder, 'best.csv'))
    col = {h: i for i, h in enumerate(head)}
    member = next(r[1] for r in best if r[0] == 'member')
    misfit = next(r[2] for r in best if r[0] == 'misfit')
    value = {r[1]: float(r[2]) for r in best if r[0] == 'parameter'}
    params = list(value)
    targets = [r[1:] for r in best if r[0] == 'measure' and r[3] != '']
    print(f'  members: {len(rows)}, best {member}, misfit {misfit}')
    for p in params:
        print(f'  {PARAM_LABELS.get(p, p):34s} {value[p]:g}')
    for r in targets:
        print(f'  {r[0]:34s} {r[1]} (observed {r[2]} +- {r[3]})')
    truth = {}
    try:                      # A twin experiment: the values of the truth
        from make_examples import TRUTH_51
        if name.endswith('delta_calibration'):
            truth = {k: float(v) for k, v in
                     (t.split('=') for t in TRUTH_51)}
    except ImportError:
        pass

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(16, 5.2))
    f = np.array([float(r[col['misfit']]) for r in rows])
    a = ax[0]
    a.semilogy(np.arange(1, len(f) + 1), f, 'o', ms=4, color='0.6',
               label='member')
    a.semilogy(np.arange(1, len(f) + 1), np.minimum.accumulate(f), '-',
               color='C3', label='best so far')
    a.set_xlabel('member (run order)')
    a.set_ylabel('misfit (mean of squared residual / sigma)')
    a.set_title('Nelder-Mead search')
    a.legend()
    a.grid(alpha=0.3)
    a = ax[1]
    px, py = params[0], params[-1]
    x = [float(r[col[px]]) for r in rows]
    y = [float(r[col[py]]) for r in rows]
    sc = a.scatter(x, y, c=np.log10(f), cmap='viridis_r', s=30,
                   edgecolors='k', linewidths=0.4)
    a.plot(x, y, '-', color='0.8', lw=0.5, zorder=0)
    fig.colorbar(sc, ax=a, label='log10 misfit')
    a.plot(value[px], value[py], '*', ms=16, color='C3',
           mec='k', label='best')
    if px in truth and py in truth:
        a.plot(truth[px], truth[py], 'P', ms=13, color='w', mec='k',
               label='truth')
    a.set_xlabel(PARAM_LABELS.get(px, px))
    a.set_ylabel(PARAM_LABELS.get(py, py))
    a.set_title('members')
    a.legend()
    a.grid(alpha=0.3)
    a = ax[2]
    res = [(float(r[1]) - float(r[2])) / float(r[3]) for r in targets]
    a.barh(range(len(res)), res, color=['C0' if abs(v) <= 1 else 'C3'
                                        for v in res])
    a.axvline(0, color='k', lw=0.8)
    for v in (-1, 1):
        a.axvline(v, color='0.5', ls='--', lw=0.8)
    a.set_yticks(range(len(res)))
    a.set_yticklabels([r[0] for r in targets], fontsize=8)
    lim = max(1.5, 1.1 * max(abs(v) for v in res))
    a.set_xlim(-lim, lim)
    a.set_xlabel('(model - observed) / sigma')
    a.set_title('fit of the best member')
    a.grid(alpha=0.3, axis='x')
    lines = [f'{PARAM_LABELS.get(p, p)}: {value[p]:.3g}' +
             (f' (truth {truth[p]:g})' if p in truth else '')
             for p in params]
    fig.suptitle(f'{name}: {len(rows)} members; best ' + '; '.join(lines),
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def checkpoint_report(name, folder):
    """List the checkpoints of a run (output/*.ckpt): step, time, the part
    of the result file written up to them and the size of the state;
    checks the header (FILE_FORMATS.md, checkpoint file)"""
    files = sorted((f for f in os.listdir(folder) if f.endswith('.ckpt')),
                   key=lambda f: int(f.rsplit('_', 1)[1].split('.')[0]))
    result = os.path.getsize(os.path.join(folder, 'result.gridb'))
    print(f'  checkpoints: {len(files)}')
    prev = None
    for f in files:
        path = os.path.join(folder, f)
        with open(path, 'rb') as h:
            head = h.read(60)
        magic, version, fp, step, time, rsize, rhash, ssize, shash = \
            struct.unpack('<8sIQifQQQQ', head)
        ok = (magic == b'SEDARCKP' and version == 1 and
              os.path.getsize(path) == 60 + ssize and rsize <= result)
        grow = '' if prev is None else f', +{(rsize - prev) / 1048576:.2f} MB'
        prev = rsize
        print(f'    {f:16s} step {step:3d} ({time:g} ka): result written '
              f'{rsize / 1048576:.2f} MB ({rsize / result:.0%}{grow}), '
              f'state {ssize / 1048576:.1f} MB, header '
              f'{"ok" if ok else "BAD"}')


def main(argv):
    names = argv or sorted(n for n in os.listdir(HERE)
                           if n[:2].isdigit() and os.path.isdir(
                               os.path.join(HERE, n)))
    for name in names:
        ens = os.path.join(HERE, name, 'output', 'ensemble')
        if os.path.exists(os.path.join(HERE, name, 'ensemble.toml')):
            if not os.path.exists(os.path.join(ens, 'members.csv')):
                print(f'{name}: no ensemble yet')
                continue
            print(f'\n{name}')
            report = calibration_report if os.path.exists(
                os.path.join(ens, 'best.csv')) else ensemble_report
            report(name, ens, os.path.join(HERE, name, 'output',
                                           'summary.png'))
            continue
        res = os.path.join(HERE, name, 'output', 'result.gridb')
        if not os.path.exists(res):
            print(f'{name}: no result yet')
            continue
        r = Result(res)
        print(f'\n{name}')
        for k, v in measures(r).items():
            print(f'  {k:34s} {v}')
        title = open(os.path.join(HERE, name, 'run.toml')).readline()
        ysec, xsec = SECTIONS.get(name, (5.0, 8.0))
        figure(r, os.path.join(HERE, name, 'output', 'summary.png'),
               f'{name}: {title[2:].strip()}', ysec, xsec)
        out = os.path.join(HERE, name, 'output')
        if any(f.endswith('.sgy') for f in os.listdir(out)):
            seismic_report(r, name, out, os.path.join(out, 'seismic.png'))
        if r.prov is not None:
            provenance_report(r, name, out,
                              os.path.join(out, 'provenance.png'))
        if r.facies is not None:
            facies_report(r, name, out, os.path.join(out, 'facies.png'))
        if any(f.endswith('.ckpt') for f in os.listdir(out)):
            checkpoint_report(name, out)


if __name__ == '__main__':
    main(sys.argv[1:])
