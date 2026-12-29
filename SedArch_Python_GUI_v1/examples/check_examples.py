# SedArch - stratigraphic forward modelling
# Copyright (C) 2026 Prashant Dhote (pdhoteg@gmail.com)
#
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option)
# any later version. This program is distributed in the hope that it will be
# useful, but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General
# Public License for more details. You should have received a copy of the
# GNU General Public License along with this program (the LICENSE file);
# if not, see <https://www.gnu.org/licenses/>.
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
lists them and checks their headers. Where it exported the reservoir
formats (output/model.grdecl, ...) it reads them back, compares them with
the result and draws output/reservoir.png; where it wrote a sediment budget
(output/budget.csv) it checks it against the log and the layers and draws
output/budget.png; where it imported an interpretation (interpretation/)
it places the files on the grid again and draws output/imported.png; where
it measured systems tracts (output/sequence.csv) it checks them and draws
output/sequence.png. For an ensemble or
calibration (ensemble.toml) it reports output/ensemble and draws
output/summary.png. The measures and the figure come from sedarch_check.py,
which works on any result.
"""

from __future__ import annotations

import math

import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from sedarch_check import (Result, measures, figure, colours,  # noqa: E402
                           read_gridb,
                           _section, TYPE_COLORS)

# Sediments named by their role where the grain size does not tell them apart
NAMES = {'08_ooid_ramp': ['ooids', 'skeletal sand'],
         '09_windward_rim': ['bound reef', 'reef sand', 'sand of quiet water'],
         '13_basin_floor_lobes': ['sand, 0.105 mm', 'coarse mud (3 mm/s)',
                                  'fine mud (1 mm/s)'],
         '06_tidal_funnel': ['older ground', 'sand', 'mud'],
         '21_incised_valley_fill': ['older ground', 'gravel', 'sand', 'mud']}

# Section lines: (west-east row y in km, south-north column x in km)
SECTIONS = {'01_scree_apron': (5.2, 3.5), '06_tidal_funnel': (50.0, 100.0),
            '15_halfgraben_lake': (5.0, 8.0),
            '16_thrustfront_wedge': (5.0, 6.0),
            '17_releasing_bend_trough': (5.0, 7.5),
            '21_incised_valley_fill': (75.0, 90.0),
            '08_ooid_ramp': (5.0, 2.5),
            '09_windward_rim': (0.5, 2.9),
            '10_lagoon_ring': (5.0, 8.0), '12_pinnacle_field': (4.5, 7.5),
            '13_basin_floor_lobes': (32.0, 25.0),
            '14_gullied_slope': (2.4, 6.0),
            '28_offset_fan_belt': (5.0, 5.5),
            '33_detachment_fold_growth': (5.0, 9.0),
            '40_fan_delta_collapse': (3.0, 2.8),
            '43_pelagic_drape_ccd': (5.0, 7.0),
            '45_salt_withdrawal_minibasins': (2.0, 12.5),
            '52_synthetic_seismic_margin': (5.0, 11.5),
            '53_rift_provenance_fans': (5.0, 7.5),
            '54_shoreface_facies_cycles': (5.0, 8.5),
            '55_gulf_rift_checkpoints': (5.2, 6.2),
            '57_deltaic_reservoir_export': (7.5, 8.0),
            '58_shelf_sediment_budget': (5.0, 5.0),
            '59_imported_fault_interpretation': (5.0, 5.0),
            '60_shelf_systems_tracts': (5.0, 5.0)}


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


def _edge_joined(wet):
    """Nodes of wet joined to the grid edge (through side neighbours)"""
    sea = np.zeros_like(wet)
    sea[0], sea[-1], sea[:, 0], sea[:, -1] = (wet[0], wet[-1], wet[:, 0],
                                              wet[:, -1])
    while True:
        grow = sea.copy()
        grow[1:] |= sea[:-1]
        grow[:-1] |= sea[1:]
        grow[:, 1:] |= sea[:, :-1]
        grow[:, :-1] |= sea[:, 1:]
        grow &= wet
        if (grow == sea).all():
            return sea
        sea = grow


def read_grdecl(path):
    """Keywords of an Eclipse grid file: {name: numpy array} (n*v runs
    expanded; comments and MAPUNITS/GRIDUNIT skipped)"""
    out, name, vals = {}, None, []
    with open(path) as f:
        for line in f:
            line = line.split('--')[0].strip()
            if not line:
                continue
            for tok in line.split():
                if name is None:
                    name, vals = tok, []
                elif tok == '/':
                    if name not in ('MAPUNITS', 'GRIDUNIT'):
                        out[name] = np.array(vals, dtype=float)
                    name = None
                elif name in ('MAPUNITS', 'GRIDUNIT'):
                    continue
                elif '*' in tok:
                    n, v = tok.split('*')
                    vals += [float(v)] * int(n)
                else:
                    try:
                        vals.append(float(tok))
                    except ValueError:             # SPECGRID F
                        pass
    return out


def read_zmap(path):
    """A ZMAP+ grid: (x0, x1, y0, y1, z (nx, ny))"""
    with open(path) as f:
        lines = [ln for ln in f if not ln.startswith('!')]
    head = [ln.strip() for ln in lines[:5]]
    null = float(head[1].split(',')[1])
    nr, nc, x0, x1, y0, y1 = [float(v) for v in head[2].split(',')]
    nr, nc = int(nr), int(nc)
    v = np.array(' '.join(lines[5:]).split(), dtype=float)
    z = v.reshape(nc, nr)[:, ::-1]                 # columns from the north
    z[z == null] = np.nan
    return x0, x1, y0, y1, z


def read_cps(path):
    """A CPS-3 grid: (limits, z (nx, ny))"""
    with open(path) as f:
        lines = f.readlines()
    lim = [float(v) for v in lines[2].split()[1:]]
    nr, nc = [int(v) for v in lines[3].split()[1:]]
    v = np.array(' '.join(lines[6:]).split(), dtype=float)
    z = v.reshape(nr, nc)[::-1].T                  # rows from the north
    return lim, z


def export_report(r, name, folder, path):
    """Reservoir export: reads the corner-point grid, the ZMAP+, CPS-3,
    XYZ and CSV files back and compares them with the result: corner
    depths, active cells, porosity (Athy law again from the grain
    fractions and depths), facies, net and sources; draws a section of
    the grid by porosity and by net, and the top horizon of the ZMAP+"""
    import csv
    import tomllib
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    with open(os.path.join(HERE, name, 'run.toml'), 'rb') as f:
        run = tomllib.load(f)
    g = read_grdecl(os.path.join(folder, 'model.grdecl'))
    nx, ny, nz = [int(v) for v in g['SPECGRID'][:3]]
    n = len(r.steps) - 1
    area = r.cellside ** 2
    print(f'  corner-point grid: {nx} x {ny} x {nz} cells '
          f'({nx * ny * nz} cells; result {r.nx} x {r.ny}, {n} steps)')
    surf = r.surf                                  # (n+1, nx, ny)

    # Corner depths: the mean of the horizon at the nodes around a corner
    pad = np.pad(surf, ((0, 0), (1, 1), (1, 1)), mode='edge')
    cnt = np.pad(np.ones((r.nx, r.ny)), 1)
    s4 = (pad[:, :-1, :-1] * cnt[:-1, :-1] + pad[:, 1:, :-1] * cnt[1:, :-1] +
          pad[:, :-1, 1:] * cnt[:-1, 1:] + pad[:, 1:, 1:] * cnt[1:, 1:])
    c4 = cnt[:-1, :-1] + cnt[1:, :-1] + cnt[:-1, 1:] + cnt[1:, 1:]
    corner = -s4 / c4                              # (n+1, nx+1, ny+1)
    zc = g['ZCORN'].reshape(nz, 2, ny, 2, nx, 2)   # K, face, J, side, I, e
    worst = 0.0
    neg = 0
    for K in range(nz):
        L = nz - K
        for face, h in ((0, L), (1, L - 1)):
            for side in (0, 1):
                for e in (0, 1):
                    want = corner[h][e:e + nx, side:side + ny].T  # (J, I)
                    worst = max(worst, np.abs(zc[K, face, :, side, :, e] -
                                              want).max())
        neg += int((zc[K, 1] < zc[K, 0] - 1e-3).sum())
    print(f'  ZCORN: corner depths within {worst:.4f} m of the mean of the '
          f'horizons around them; {neg} corners with the base above the top')

    th = np.diff(surf, axis=0)                     # (n, nx, ny)
    def cells(key):                                # (n, nx, ny), layer order
        a = g[key].reshape(nz, ny, nx)[::-1]
        return np.transpose(a, (0, 2, 1))
    act = cells('ACTNUM') > 0
    want = th >= 0.01
    vol = (th * act).sum() * area / 1e9
    print(f'  ACTNUM: {act.sum()} active cells, {(act == want).mean():.2%} '
          f'as layers of 1 cm or more; their volume {vol:.4f} km3 of '
          f'{np.clip(th, 0, None).sum() * area / 1e9:.4f} km3 deposited')
    # Bulk volume of the corner-point cells (corner thicknesses)
    cth = (zc[:, 1] - zc[:, 0]).mean(axis=(2, 4))  # (K, J, I)
    print(f'  corner-point bulk volume {cth.sum() * area / 1e9:.4f} km3')

    # Porosity: Athy law of [compaction] over the layer, from the grain
    # fractions of the step's deposit and its depth below the top
    comp = run['compaction']
    phi0 = np.array(comp['porosity'], float)
    c = np.array(comp['decay_length'], float)
    top = surf[-1]
    phi = np.zeros((n, r.nx, r.ny))
    for L in range(1, n + 1):
        a = np.maximum(top - surf[L], 0)
        b = np.maximum(top - surf[L - 1], 0)
        f = r.frac[L]                              # (nsed, nx, ny)
        num = np.zeros((r.nx, r.ny))
        for i in range(len(phi0)):
            d = np.where(b - a > 1e-6, b - a, 1.0)
            p = np.where(b - a > 1e-6, phi0[i] * c[i] / d *
                         (np.exp(-a / c[i]) - np.exp(-b / c[i])),
                         phi0[i] * np.exp(-a / c[i]))
            num += f[i] * p
        tot = f.sum(axis=0)
        phi[L - 1] = np.where(tot > 0, num / np.where(tot > 0, tot, 1), 0)
    poro = cells('PORO')
    dp = np.abs(poro - phi)[act].max()
    pv = (poro * th * act).sum() * area / 1e9
    print(f'  PORO: within {dp:.5f} of the Athy law again; '
          f'{poro[act].min():.3f} to {poro[act].max():.3f}, pore volume '
          f'{pv:.4f} km3 (mean {pv / vol:.3f})')

    # Facies, net and sources against the result
    fac = cells('FACIES')
    same = (fac[act] == r.facies[1:][act].round()).mean()
    ntg = cells('NTG')
    net = (ntg * th * act).sum() * area / 1e9
    body = cells('NETBODY')
    bsame = (body[act] == np.asarray(r.body)[act]).mean()
    print(f'  FACIES as in the result in {same:.2%} of the active cells; '
          f'NTG: net {net:.4f} km3, net-to-gross {net / vol:.3f}; NETBODY '
          f'as NET_BODY in {bsame:.2%}')
    if r.prov is not None:
        dprov = max(np.abs(cells(f'PROV{t + 1}') - r.prov[1:, t])[act].max()
                    for t in range(len(r.sources)))
        print(f'  PROV1..{len(r.sources)} ({", ".join(r.sources)}) within '
              f'{dprov:.5f} of the PROV_ maps')

    # Horizons: ZMAP+, CPS-3 and XYZ
    stem = os.path.join(folder, 'model')
    dz = dc = 0.0
    for k in range(n + 1):
        _, _, _, _, z = read_zmap(os.path.join(
            stem + '_zmap', f'model_{k:04d}.zmap'))
        dz = max(dz, np.abs(z - surf[k]).max())
        _, z = read_cps(os.path.join(stem + '_cps', f'model_{k:04d}.cps'))
        dc = max(dc, np.abs(z - surf[k]).max())
    x0, x1, y0, y1, ztop = read_zmap(stem + '.zmap')
    xyz = np.loadtxt(stem + '.xyz')
    dx = np.abs(xyz[:, 2] - surf[xyz[:, 3].astype(int),
                                 np.rint(xyz[:, 0] / r.cellside).astype(int),
                                 np.rint(xyz[:, 1] / r.cellside).astype(int)]
                ).max()
    print(f'  horizons ({n + 1}): ZMAP+ within {dz:.5f} m, CPS-3 within '
          f'{dc:.5f} m, XYZ within {dx:.5f} m; model.zmap the top '
          f'({np.abs(ztop - surf[-1]).max():.5f} m), extent {x0:g}-{x1:g} '
          f'x {y0:g}-{y1:g} m')
    with open(stem + '.csv') as f:
        rows = list(csv.DictReader(f))
    tcsv = np.zeros((n, r.nx, r.ny))
    pcsv = np.zeros((n, r.nx, r.ny))
    for row in rows:
        L, ix, iy = int(row['layer']), int(row['ix']), int(row['iy'])
        tcsv[L - 1, ix, iy] = float(row['thickness'])
        pcsv[L - 1, ix, iy] = float(row['porosity'])
    print(f'  CSV: {len(rows)} rows, thickness within '
          f'{np.abs(tcsv - th).max():.5f} m, porosity as PORO within '
          f'{np.abs(pcsv - poro)[act].max():.5f}')

    # Figure: section along the sandy river by porosity and by net, top
    sec_y = SECTIONS.get(name, (5.0, 8.0))[0]
    jy = int(round(sec_y * 1000 / r.cellside))
    cs = r.cellside / 1000
    xk = np.arange(r.nx + 1) * cs - cs / 2
    fig, axes = plt.subplots(3, 1, figsize=(11, 11))
    for ax, val, title, cmap, lim in (
            (axes[0], poro, 'PORO (Athy porosity at the final depth)',
             'viridis', (0.2, 0.7)),
            (axes[1], ntg + 0.0, 'NTG (net facies: channel and delta-front '
             'sand)', 'YlOrBr', (0, 1))):
        for L in range(n):
            ztop_c = -zc[nz - 1 - L, 0, jy, 0, :, :].reshape(-1)
            zbot_c = -zc[nz - 1 - L, 1, jy, 0, :, :].reshape(-1)
            xs = np.repeat(xk, 2)[1:-1]
            for I in range(r.nx):
                if not act[L, I, jy]:
                    continue
                xx = [xs[2 * I], xs[2 * I + 1], xs[2 * I + 1], xs[2 * I]]
                yy = [ztop_c[2 * I], ztop_c[2 * I + 1], zbot_c[2 * I + 1],
                      zbot_c[2 * I]]
                v = (val[L, I, jy] - lim[0]) / (lim[1] - lim[0])
                ax.fill(xx, yy, color=plt.get_cmap(cmap)(np.clip(v, 0, 1)),
                        lw=0)
        ax.plot(np.arange(r.nx) * cs, surf[0][:, jy], 'k', lw=0.8)
        ax.plot(np.arange(r.nx) * cs, surf[-1][:, jy], 'k', lw=0.8)
        sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(*lim))
        fig.colorbar(sm, ax=ax, shrink=0.8)
        ax.set_title(f'{title}, corner-point cells at y = {sec_y:g} km')
        ax.set_xlabel('x (km)')
        ax.set_ylabel('elevation (m)')
        ax.set_xlim(4, 16)
    im = axes[2].imshow(ztop.T, origin='lower', extent=[x0 / 1000,
                        x1 / 1000, y0 / 1000, y1 / 1000], cmap='terrain')
    axes[2].contour(np.arange(r.nx) * cs, np.arange(r.ny) * cs, ztop.T,
                    [0], colors='k', linewidths=0.8)
    axes[2].axhline(sec_y, color='r', lw=0.8)
    fig.colorbar(im, ax=axes[2], shrink=0.8, label='m')
    axes[2].set_title('model.zmap: top horizon (ZMAP+), shoreline 0 m')
    axes[2].set_xlabel('x (km)')
    axes[2].set_ylabel('y (km)')
    fig.suptitle(f'{name}: reservoir export read back')
    fig.tight_layout()
    fig.savefig(path, dpi=90)
    plt.close(fig)


def budget_report(r, name, folder, path):
    """Grain-class budget ([budget]): reads budget.csv, checks each row
    (the all column is the sum of the classes), the run totals against the
    table at the end of the log and the sum of the processes against the
    volume of each class in the final layers worked out again from the
    result (layer thicknesses times grain fractions); draws the change of
    every process in each step and the cumulative change of each class"""
    import csv
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    with open(os.path.join(folder, 'budget.csv')) as f:
        rows = list(csv.reader(f))
    head, rows = rows[0], rows[1:]
    nc = len(head) - 4
    procs = list(dict.fromkeys(row[2] for row in rows))
    nstep = max(int(row[0]) for row in rows)
    d = {p: np.zeros((nstep, nc)) for p in procs}
    worst = 0.0
    for row in rows:
        v = np.array([float(x) for x in row[3:3 + nc]])
        d[row[2]][int(row[0]) - 1] = v
        worst = max(worst, abs(v.sum() - float(row[-1])))
    print(f'  budget.csv: {len(rows)} rows, {nstep} steps, '
          f'{len(procs)} processes ({", ".join(procs)}), {nc} classes; '
          f'all = sum of the classes within {worst:.3f} m3')
    tot = {p: d[p].sum(axis=0) for p in procs}
    # The table at the end of the log
    log = {}
    with open(os.path.join(folder, 'run.log')) as f:
        lines = f.read().splitlines()
    i0 = next(i for i, ln in enumerate(lines)
              if ln.startswith('Grain-class budget'))
    for ln in lines[i0 + 2:]:
        if not ln.startswith('  '):
            break
        parts = ln.split()
        log[' '.join(parts[:-nc - 1])] = np.array(
            [float(x) for x in parts[-nc - 1:]])
    diff = max(np.abs(tot[p] * 1e-9 - log[p][:nc]).max() for p in procs)
    print(f'  run totals of budget.csv = the log table within {diff:.1e} '
          f'km3')
    names = (r.names + [f'class {k + 1}' for k in range(nc)])[:nc]
    for p in procs:
        print(f'    {p:20s}' + ''.join(f'{v * 1e-9:9.4f}' for v in tot[p]) +
              f'  ({tot[p].sum() * 1e-9:.4f} km3)')
    allsum = sum(tot.values())
    # Final layers from the result: thickness times grain fractions
    th = np.clip(r.thickness(), 0, None)           # (n-1, nx, ny)
    frac = r.frac[1:]                              # (n-1, nsed, nx, ny)
    g = frac.shape[1] // nc
    fr = frac.reshape(frac.shape[0], nc, g, r.nx, r.ny).sum(axis=2)
    fs = fr.sum(axis=1, keepdims=True)
    fr = np.where(fs > 0, fr / np.where(fs > 0, fs, 1), 0)
    vol = (th[:, None] * fr).sum(axis=(0, 2, 3)) * r.cellside ** 2
    print('  sum of the processes against the final layers of the result '
          '(km3):')
    for k in range(nc):
        print(f'    {names[k]:12s} budget {allsum[k] * 1e-9:8.4f}   layers '
              f'{vol[k] * 1e-9:8.4f}   ({(allsum[k] - vol[k]) * 1e-9:+.4f})')
    print(f'    {"all":12s} budget {allsum.sum() * 1e-9:8.4f}   layers '
          f'{vol.sum() * 1e-9:8.4f}   '
          f'({(allsum.sum() - vol.sum()) / vol.sum() * 100:+.2f} %)')
    # Steps where a process took sediment away
    for p in procs:
        neg = np.nonzero(d[p].sum(axis=1) < -1)[0]
        if neg.size:
            print(f'  {p} took sediment away in {neg.size} step(s): '
                  + ', '.join(str(k + 1) for k in neg[:12]))

    t = r.time[1:]
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
    for p in procs:
        if np.abs(d[p]).max() > 0:
            ax[0].plot(t, d[p].sum(axis=1) * 1e-6, marker='.', label=p)
    ax[0].axhline(0, color='0.6', lw=0.6)
    ax[0].set_xlabel('time (ka)')
    ax[0].set_ylabel('change in the step (million m$^3$)')
    ax[0].set_title('every grain class, by process')
    ax[0].legend(fontsize=8)
    cum = np.cumsum(sum(d.values()), axis=0) * 1e-9
    for k in range(nc):
        ax[1].plot(t, cum[:, k], label=names[k])
    ax[1].plot(t, cum.sum(axis=1), color='k', lw=1.5, label='all')
    ax2 = ax[1].twinx()
    ax2.plot(r.time, r.sea, color='tab:blue', ls=':', lw=1)
    ax2.set_ylabel('sea level (m, dotted)')
    ax[1].set_xlabel('time (ka)')
    ax[1].set_ylabel('volume above the basement (km$^3$)')
    ax[1].set_title('cumulative change of each class')
    ax[1].legend(fontsize=8, loc='upper left')
    fig.suptitle(f'{name}: grain-class budget')
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    print(f'  wrote {os.path.relpath(path, HERE)}')


def read_lines_file(path):
    """Lines of an interpretation file as SedArch reads them: a CSV with a
    header naming x, y and the line, or X Y [Z] rows separated by blank
    lines, > lines or 999 999 rows; returns [(name, [(x, y), ...])]"""
    lines, cur, header = [], None, None
    xs = ('x', 'easting', 'east', 'x_utm', 'xcoord', 'x_coord')
    ys = ('y', 'northing', 'north', 'y_utm', 'ycoord', 'y_coord')
    ns = ('name', 'fault', 'fault_name', 'id', 'line', 'polyline',
          'segment', 'stick')
    first = True
    for raw in open(path):
        t = raw.strip()
        if not t:
            cur = None
            continue
        if t[0] in '#!':
            continue
        if t[0] == '>':
            cur = [t[1:].strip(), []]
            lines.append(cur)
            continue
        f = [v.strip() for v in (t.replace(';', ',').replace('\t', ',')
                                 .split(',') if any(c in t for c in ',;\t')
                                 else t.split())]
        if first:
            first = False
            try:
                float(f[0])
            except ValueError:
                h = [v.lower().strip('"') for v in f]
                header = (next(i for i, v in enumerate(h) if v in xs),
                          next(i for i, v in enumerate(h) if v in ys),
                          next((i for i, v in enumerate(h) if v in ns), -1))
                continue
        if header:
            x, y = float(f[header[0]]), float(f[header[1]])
            n = f[header[2]].strip('"') if header[2] >= 0 else ''
            if cur is None or (header[2] >= 0 and n != cur[0]):
                cur = [n, []]
                lines.append(cur)
        else:
            x, y = float(f[0]), float(f[1])
            if x == 999.0 and y == 999.0:
                cur = None
                continue
            if cur is None:
                cur = ['', []]
                lines.append(cur)
        if not cur[1] or cur[1][-1] != (x, y):
            cur[1].append((x, y))
    lines = [ln for ln in lines if ln[1]]
    for i, ln in enumerate(lines):
        if not ln[0]:
            ln[0] = str(i + 1)
    return lines


def sequence_report(r, name, folder, path):
    """Shoreline trajectory and systems tracts ([sequence]): reads
    sequence.csv, checks the tract of each step against its relative
    sea-level change and shoreline move (the rules of strat_analysis.py),
    works out the land area of every step again from the result (sea:
    water joined to the grid edge) and the tract maps of the result, and
    compares the tracts with those strat_analysis.py picks from the
    shoreline along a dip section; draws the trajectory and the tracts"""
    import csv
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    try:  # strat_analysis.py of SedArchPostPro (installed, or beside this folder)
        from sedarchpostpro.tools import strat_analysis as sa
    except ImportError:
        pp = os.path.join(os.path.dirname(os.path.dirname(HERE)),
                          'SedArchPostPro_v1')
        if os.path.isdir(pp) and pp not in sys.path:
            sys.path.append(pp)
        try:
            from sedarchpostpro.tools import strat_analysis as sa
        except ImportError:
            try:
                import strat_analysis as sa
            except ImportError:
                sa = None

    with open(os.path.join(folder, 'sequence.csv')) as f:
        rows = list(csv.DictReader(f))
    n = len(rows)
    tr = [row['tract'] for row in rows]
    drsl = np.array([float(row['rel_sea_level_change_m'] or 'nan')
                     for row in rows])
    move = np.array([float(row['shoreline_move_m'] or 'nan') for row in rows])
    land = np.array([float(row['land_area_km2']) for row in rows])
    still = 0.5 * r.cellside
    # The rules, step by step
    prev = last = None
    bad = 0
    for k in range(n):
        if not np.isfinite(drsl[k]):
            t = '-'
        elif drsl[k] < 0:
            t = 'FSST'
        elif move[k] < -still:
            t = 'TST'
        elif move[k] > still:
            t = 'LST' if last == 'FSST' else 'HST'
        else:
            t = prev or 'HST'
        if t in ('FSST', 'TST'):
            last = t
        if t != '-':
            prev = t
        bad += t != tr[k]
    print(f'  sequence.csv: {n} steps; tracts follow the rules from the '
          f'relative sea-level change and the shoreline move in '
          f'{n - bad} of {n}')
    # Land area again from the result
    worst = 0.0
    for k in range(1, len(r.steps)):
        z = r.abs_top[k]
        wet = z < r.sea[k]
        sea = _edge_joined(wet)
        a = (~sea).sum() * r.cellside ** 2 * 1e-6
        worst = max(worst, abs(a - land[k - 1]))
    print(f'  land area of every step = the result (sea joined to the grid '
          f'edge) within {worst:.4f} km2')
    # Maps of the result
    maps = _step_maps(folder, ['SYSTEMS_TRACT'])
    code = {'FSST': 1, 'LST': 2, 'TST': 3, 'HST': 4}
    if len(maps['SYSTEMS_TRACT']) == n + 1:   # the starting record has one too (all 0)
        maps = {k: v[1:] for k, v in maps.items()}
    ok = sum(set(np.unique(m[m > 0]).tolist()) <= {code.get(tr[k], 0)}
             for k, m in enumerate(maps['SYSTEMS_TRACT']))
    th = np.diff(r.surf, axis=0)                   # layers left at the end
    print(f'  SYSTEMS_TRACT maps: {len(maps["SYSTEMS_TRACT"])}, the tract '
          f'of the step wherever it left 1 cm or more in {ok}')
    # strat_analysis.py along the dip section through the middle river
    if sa is None:
        print('  strat_analysis.py (SedArchPostPro) not found: tracts along '
              'the dip section not compared')
    else:
        m = sa.Model(r.cellside, r.time, r.sea, np.array([s['top'] for s in
                                                          r.steps]),
                     tect=np.array(r.cum))
        sec = sa.Section(m)
        st = sa.systems_tracts(m, sec)
        py = st['tract'][1:]
        same = sum(a == b for a, b in zip(py, tr))
        print(f'  strat_analysis.py, shoreline along the dip section through '
              f'the middle: the same tract in {same} of {n} steps')
    vol = {t: 0.0 for t in code}
    for k in range(n):
        if tr[k] in vol:
            vol[tr[k]] += np.clip(th[k], 0, None).sum() * r.cellside ** 2
    print('  deposit left at the end of each tract (km3): ' +
          ', '.join(f'{t} {v * 1e-9:.4f}' for t, v in vol.items()))
    step = float(rows[0]['time_ka']) - r.time[0]
    surf = [(float(row['time_ka']) - step, row['key_surface'])
            for row in rows if row['key_surface']]
    print('  key surfaces (at the base of the step): ' +
          '; '.join(f'{s} at {t:g} ka' for t, s in surf))

    col = {'FSST': (0.85, 0.35, 0.25), 'LST': (0.95, 0.75, 0.25),
           'TST': (0.35, 0.65, 0.35), 'HST': (0.30, 0.50, 0.85)}
    if sa is not None:
        col = {t: sa.TRACT_COLOURS.get(t, c) for t, c in col.items()}
    t = np.array([float(row['time_ka']) for row in rows])
    dt = t[0] - r.time[0]
    fig, ax = plt.subplots(3, 1, figsize=(10, 10),
                           gridspec_kw=dict(height_ratios=[1, 1, 1.6]))
    a = ax[0]
    for k in range(n):
        if tr[k] in col:
            a.axvspan(t[k] - dt, t[k], color=col[tr[k]], alpha=0.35, lw=0)
    a.plot(r.time, r.sea, 'b-', label='sea level')
    a.set_ylabel('sea level (m)')
    b = a.twinx()
    b.plot(t, np.cumsum(np.nan_to_num(move)) * 1e-3, 'k-',
           label='shoreline (cumulative move)')
    b.set_ylabel('shoreline, + basinward (km)')
    a.legend(loc='upper left', fontsize=8)
    b.legend(loc='upper right', fontsize=8)
    a.set_title(f'{name}: shoreline trajectory and systems tracts')
    a = ax[1]
    a.bar(t - dt / 2, move, width=dt * 0.9,
          color=[col.get(x, (0.6, 0.6, 0.6)) for x in tr])
    a.axhline(still, color='k', lw=0.5, ls=':')
    a.axhline(-still, color='k', lw=0.5, ls=':')
    a.set_ylabel('shoreline move in the step (m)')
    a.set_xlabel('time (ka)')
    a.legend(handles=[Patch(color=c, label=x) for x, c in col.items()],
             fontsize=8, ncol=4)
    a = ax[2]
    d = sec.from_land() * 1e-3
    o = np.argsort(d)
    sv = sec.values(r.surf)                        # (n+1, npts)
    for k in range(n):
        if tr[k] in col:
            a.fill_between(d[o], sv[k][o], sv[k + 1][o], color=col[tr[k]],
                           lw=0)
    for k in range(0, n + 1, 5):
        a.plot(d[o], sv[k][o], 'k-', lw=0.3)
    a.plot(d[o], sv[0][o], 'k-', lw=1)
    a.set_xlabel('distance from the landward end (km)')
    a.set_ylabel('elevation (m)')
    a.set_title('dip section through the middle: layers by systems tract',
                fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def import_report(r, name, folder, path):
    """Imported interpretation: reads the fault traces and horizons the run
    file takes from interpretation files (world coordinates), places them
    on the model grid as SedArch does, and checks that the faults moved the
    ground along the traces (the steepest step of the uplift across each
    trace) and that the rock unit at the surface is the one the imported
    base puts there"""
    import tomllib
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from scipy.interpolate import griddata

    root = os.path.dirname(HERE)
    with open(os.path.join(HERE, name, 'run.toml'), 'rb') as f:
        run = tomllib.load(f)
    g = run.get('grid', {})
    cs = g.get('cellside', 100.0)
    x0, y0 = g.get('xorigin', 0.0), g.get('yorigin', 0.0)
    rot = np.radians(g.get('rotation', 0.0))

    def to_model(x, y):
        dx, dy = np.asarray(x) - x0, np.asarray(y) - y0
        return (dx * np.cos(rot) - dy * np.sin(rot),
                dx * np.sin(rot) + dy * np.cos(rot))

    nodes_x = np.arange(r.nx) * cs
    nodes_y = np.arange(r.ny) * cs
    wx = x0 + nodes_x[:, None] * np.cos(rot) + nodes_y[None, :] * np.sin(rot)
    wy = y0 - nodes_x[:, None] * np.sin(rot) + nodes_y[None, :] * np.cos(rot)
    print(f'  grid placed at ({x0:.0f}, {y0:.0f}), turned '
          f'{np.degrees(rot):g} degrees clockwise')
    uplift = r.cum[-1]                              # (nx, ny), m

    def at(mx, my):                                 # bilinear in the grid
        fx = np.clip(mx / cs, 0, r.nx - 1.001)
        fy = np.clip(my / cs, 0, r.ny - 1.001)
        i, j = fx.astype(int), fy.astype(int)
        a, b = fx - i, fy - j
        return (uplift[i, j] * (1 - a) * (1 - b) + uplift[i + 1, j] * a *
                (1 - b) + uplift[i, j + 1] * (1 - a) * b +
                uplift[i + 1, j + 1] * a * b)

    traces = []
    for k, fl in enumerate(run.get('fault', [])):
        t = fl.get('trace')
        if not isinstance(t, dict):
            continue
        lines = read_lines_file(os.path.join(root, t['file']))
        want = str(t.get('name', ''))
        ln = next((v for v in lines if v[0] == want), None) if want else \
            lines[0]
        if ln is None and want.isdigit():
            ln = lines[int(want) - 1]
        pts = np.array(ln[1])
        mx, my = to_model(pts[:, 0], pts[:, 1])
        side = fl.get('hw_side', 1)
        offs, steps = [], np.arange(-800, 801, 10.0)
        for i in range(len(mx) - 1):
            seg = np.hypot(mx[i + 1] - mx[i], my[i + 1] - my[i])
            ux, uy = (mx[i + 1] - mx[i]) / seg, (my[i + 1] - my[i]) / seg
            nx_, ny_ = uy * side, -ux * side        # towards the hanging wall
            for f in np.linspace(0.1, 0.9, 9):
                px, py = mx[i] + f * seg * ux, my[i] + f * seg * uy
                qx, qy = px + steps * nx_, py + steps * ny_
                ok = (qx > cs) & (qx < (r.nx - 2) * cs) & (qy > cs) & \
                    (qy < (r.ny - 2) * cs)
                if not ok.all():
                    continue
                d = np.diff(at(qx, qy))
                offs.append(0.5 * (steps[np.argmin(d)] +
                                   steps[np.argmin(d) + 1]))
        offs = np.abs(np.array(offs))
        traces.append((fl.get('factor', 0), mx, my))
        km = np.hypot(np.diff(mx), np.diff(my)).sum() / 1000
        fname = t['file'].split('/')[-1]
        print(f'  fault {k + 1}: trace "{ln[0]}" of {fname}'
              f' ({len(mx)} points, {km:.2f} km): the uplift steps down '
              f'across the trace '
              f'within {offs.mean():.0f} m on average, at most '
              f'{offs.max():.0f} m ({len(offs)} profiles)')
    for k, u in enumerate(run.get('bedrock_unit', [])):
        b = u.get('base')
        if not isinstance(b, (str, dict)) or (isinstance(b, str) and
                                              b.endswith('.grid')):
            continue
        file = b['file'] if isinstance(b, dict) else b
        zf = b.get('z_factor', 1.0) if isinstance(b, dict) else 1.0
        p = np.array([[float(v) for v in ln.split()[:3]] for ln in
                      open(os.path.join(root, file))
                      if ln.strip() and ln.strip()[0] not in '#!'])
        base = griddata(p[:, :2], p[:, 2] * zf, (wx, wy), method='linear')
        top = r.steps[0]['top']
        unit = r.unit[0]
        above = top > base
        agree = ((unit == k + 1) == above).mean()
        print(f'  bedrock unit {k + 1}: base from {file.split("/")[-1]} '
              f'({len(p)} points, z x {zf:g}): {base.min():.1f} to '
              f'{base.max():.1f} m on the grid; the unit is at the surface '
              f'at the start where the ground is above it at '
              f'{agree * 100:.2f} % of the nodes '
              f'({(unit == k + 1).mean() * 100:.0f} % of the area)')

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.6))
    ext = [-cs / 2000, (r.nx - 0.5) * cs / 1000, -cs / 2000,
           (r.ny - 0.5) * cs / 1000]
    im = ax[0].imshow(uplift.T, origin='lower', extent=ext, cmap='RdBu',
                      vmin=-np.abs(uplift).max(), vmax=np.abs(uplift).max())
    for _, mx, my in traces:
        ax[0].plot(mx / 1000, my / 1000, 'k-o', ms=3, lw=1.2)
    fig.colorbar(im, ax=ax[0], label='uplift since the start (m)')
    ax[0].set_title('fault motion and the imported traces')
    im = ax[1].imshow(r.unit[-1].T, origin='lower', extent=ext,
                      cmap='Pastel1', vmin=0, vmax=8)
    th = r.thickness().sum(axis=0)
    ax[1].contour(nodes_x / 1000, nodes_y / 1000, th.T, [1, 5, 10, 20],
                  colors='k', linewidths=0.6)
    for _, mx, my in traces:
        ax[1].plot(mx / 1000, my / 1000, 'k-', lw=1)
    ax[1].set_title('top of the rock at the end (blue: unit 1, pink: '
                    'below all units); deposit 1, 5, 10, 20 m', fontsize=10)
    for a in ax:
        a.set_xlabel('x (km, model)')
        a.set_ylabel('y (km, model)')
        a.set_aspect('equal')
    fig.suptitle(f'{name}: imported interpretation')
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    print(f'  wrote {os.path.relpath(path, HERE)}')



def _maps_of(folder, keys):
    """All maps of the given keywords in the result, in step order"""
    out = {k: [] for k in keys}
    for k, v in read_gridb(os.path.join(folder, 'result.gridb')):
        if k in out:
            out[k].append(np.asarray(v, np.float64))
    return out


def _step_maps(folder, keys):
    """The maps of the given keywords of the steps only, in step order: the
    first is that of step 1. Results now also hold each map for the starting
    surface (the first TIME); older ones have some of them from step 1 on"""
    out = {k: [] for k in keys}
    layer = -1
    for k, v in read_gridb(os.path.join(folder, 'result.gridb')):
        if k == 'TIME':
            layer += 1
        elif k in out and layer > 0:
            out[k].append(np.asarray(v, np.float64))
    return out


def _patches(on):
    """Labels (1, 2, ...; 0 outside) of the connected cells of a mask, the
    four sides counted"""
    lab = np.zeros(on.shape, np.int64)
    n = 0
    for i0, j0 in zip(*np.nonzero(on)):
        if lab[i0, j0]:
            continue
        n += 1
        lab[i0, j0] = n
        todo = [(i0, j0)]
        while todo:
            i, j = todo.pop()
            for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if 0 <= a < on.shape[0] and 0 <= b < on.shape[1] and \
                        on[a, b] and not lab[a, b]:
                    lab[a, b] = n
                    todo.append((a, b))
    return lab, n


def _quantiles(v, w, q):
    """Quantiles q of the values v with the weights w"""
    o = np.argsort(v)
    c = np.cumsum(w[o])
    return [float(v[o][min(np.searchsorted(c, p * c[-1]), v.size - 1)])
            for p in q]


def fan_delta_measures(r, folder, front=150.0, least=0.5):
    """Numbers of the fan delta (40) at the end of the run. The front is the
    first `front` m of the sea floor from the shore, the slope lies from
    there to 250 m of water, the apron below it. least: thickness (m) from
    which a cell counts as scar, lobe or deposit"""
    cs = r.cellside
    area = cs * cs
    z0 = np.asarray(r.abs_top[0], np.float64)
    z = np.asarray(r.abs_top[-1], np.float64)
    sea = float(r.sea[-1])
    th = np.clip(r.thickness(), 0, None).sum(0)
    ix = np.arange(r.nx)
    out = {'th': th, 'z': z, 'z0': z0}
    # Shore of each row: the last land cell from the west
    land = z >= sea
    shore = np.where(land.all(0), r.nx - 1, np.argmin(land, axis=0) - 1)
    shore0 = np.argmin(z0 >= sea, axis=0) - 1
    out['advance'] = (shore - shore0) * cs
    fed = (shore - shore0) * cs >= 100.0         # rows where the delta grew
    out['fed'] = fed
    n = int(round(front / cs))
    fs, ss, sa, edge = [], [], [], []
    zone = np.full(z.shape, 0)                   # 0 land, 1 front, 2 slope,
    for j in range(r.ny):                        # 3 apron and floor
        d = ix - shore[j]
        zone[(d > 0) & (d <= n), j] = 1
        deep = z[:, j] < sea - 250.0
        zone[(d > n) & ~deep, j] = 2
        zone[(d > n) & deep, j] = 3
        if not fed[j]:
            continue
        s = shore[j]
        fs.append((z[s, j] - z[s + n, j]) / (n * cs))
        edge.append((z[s, j] - z[s + 1, j]) / cs)
        k = s + n
        e = int(np.argmax((ix > k) & deep))
        if e > k:
            ss.append((z[k, j] - z[e, j]) / ((e - k) * cs))
        lobe = np.nonzero((ix > e) & (th[:, j] > least))[0]
        if lobe.size and lobe[-1] > e:
            f = min(lobe[-1], r.nx - 1)
            sa.append((z[e, j] - z[f, j]) / ((f - e) * cs))
    out['zone'] = zone

    def deg(v):
        v = np.degrees(np.arctan(np.array(v))) if len(v) else \
            np.array([np.nan])
        return float(np.mean(v)), float(v.min()), float(v.max())
    out['front'], out['slope'], out['apron'] = deg(fs), deg(ss), deg(sa)
    out['edge'] = deg(edge)
    # Slope of the plain along the river, 0.2 km below the source to the shore
    j = r.ny // 2
    i0 = int(round(300.0 / cs))
    i1 = max(shore[j], i0 + 1)
    out['plain'] = math.degrees(math.atan((z[i0, j] - z[i1, j]) /
                                          ((i1 - i0) * cs)))
    vol = th * area
    out['volume'] = float(vol.sum())
    out['share'] = [float(vol[zone == k].sum() / vol.sum()) for k in range(4)]
    under = (zone == 1) | (zone == 2)
    out['thick'] = {}
    for k, m in (('front', zone == 1), ('slope', zone == 2),
                 ('both', under)):
        t = th[m & (th > least) & fed[None, :]]
        out['thick'][k] = (float(t.mean()), float(np.median(t)),
                           float(t.max())) if t.size else (0.0, 0.0, 0.0)
    # Failures: net change of the failures in each step
    maps = _step_maps(folder, ['SLOPE_FAILURE_MAP'])['SLOPE_FAILURE_MAP']
    each, single, scar, lobe = [], [], [], []
    for m in maps:
        cut = np.clip(-m, 0, None)
        each.append(float(cut.sum()) * area)
        lab, n = _patches(cut > least)
        if n:
            single += list(np.bincount(lab.ravel(),
                                       cut.ravel())[1:] * area)
        scar.append(cut[cut > least])
        lobe.append(m[m > least])
    out['each'] = np.array(each)
    out['single'] = np.array(single)
    out['scar'] = np.concatenate(scar) if scar else np.zeros(0)
    out['lobe'] = np.concatenate(lobe) if lobe else np.zeros(0)
    out['maps'] = maps
    return out


def fan_delta_report(r, name, folder, path):
    """Fan delta collapse (40): slopes, thickness, failures and where the
    sediment lies, against the Meganitis fan delta (Papatheodorou and
    Ferentinos 1997; Lykousis et al. 2009; Beckers et al. 2018), and
    fandelta.png"""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    m = fan_delta_measures(r, folder)
    age = float(r.steps[-1]['time']) - float(r.steps[0]['time'])
    adv = m['advance'][m['fed']]
    print(f'  shore: moved seaward on {m["fed"].sum() * r.cellside / 1000:.1f}'
          f' km of the coast, {adv.mean() if adv.size else 0:.0f} m on '
          f'average, at most {m["advance"].max():.0f} m')
    for k, t, v in (('front', 'front (first 150 m)', 14),
                    ('slope', 'slope to 250 m of water', 8),
                    ('apron', 'apron', 2)):
        a, b, c = m[k]
        print(f'  {t:26s} {a:5.1f} degrees ({b:.1f} to {c:.1f}); measured '
              f'{v}')
    a, b, c = m['edge']
    print(f'  {"first cell off the shore":26s} {a:5.1f} degrees ({b:.1f} to '
          f'{c:.1f})')
    print(f'  {"plain along the river":26s} {m["plain"]:5.2f} degrees; '
          'measured 1.1')
    for k, (a, b, c) in m['thick'].items():
        print(f'  thickness, {k:15s} mean {a:.1f}, median {b:.1f}, most '
              f'{c:.1f} m; {a / age:.1f} m/ka')
    print(f'  deposit {m["volume"] / 1e9:.3f} km3: ' + ', '.join(
        f'{t} {100 * s:.0f} %' for t, s in zip(
            ('land', 'front', 'slope', 'apron and floor'), m['share'])))
    if m['each'].size:
        e = m['each']
        s = m['single']
        print('  failed per step (net loss of the scars): '
              f'{e.min():.2g} to {e.max():.2g} m3, median '
              f'{np.median(e):.2g}; {e.sum() / 1e9:.3f} km3 in all, '
              f'{100 * e.sum() / m["volume"]:.0f} % of the deposit')
        if s.size:
            q = np.percentile(s, [10, 50, 90])
            print(f'  single scars: {s.size / e.size:.1f} per step, '
                  f'{s.min():.2g} to {s.max():.2g} m3 (10, 50, 90 %: '
                  f'{q[0]:.2g}, {q[1]:.2g}, {q[2]:.2g})')
            for t, v in (('scars', m['scar']), ('lobes', m['lobe'])):
                q = np.percentile(v, [10, 50, 90])
                w = _quantiles(v, v, [0.5])[0]
                print(f'  {t} deeper than 0.5 m: 10, 50, 90 % of the area '
                      f'{q[0]:.1f}, {q[1]:.1f}, {q[2]:.1f} m, half of the '
                      f'volume above {w:.1f} m, most {v.max():.1f} m')
    cs = r.cellside / 1000
    xk, yk = np.arange(r.nx) * cs, np.arange(r.ny) * cs
    ext = [0, r.nx * cs, 0, r.ny * cs]
    fig, ax = plt.subplots(2, 2, figsize=(13, 9))
    a = ax[0, 0]
    im = a.imshow(m['th'].T, origin='lower', extent=ext, cmap='viridis')
    c = a.contour(xk, yk, m['z'].T, np.arange(-350, 1, 50), colors='w',
                  linewidths=0.7)
    a.clabel(c, fmt='%d', fontsize=7)
    fig.colorbar(im, ax=a, label='m', shrink=0.8)
    a.set_title('Deposit and depth at the end')
    a = ax[0, 1]
    if m['each'].size:
        k = int(np.argmax(m['each']))
        v = max(5.0, float(np.percentile(np.abs(m['maps'][k]), 99.5)))
        im = a.imshow(m['maps'][k].T, origin='lower', extent=ext,
                      cmap='RdBu', vmin=-v, vmax=v)
        a.contour(xk, yk, np.asarray(r.abs_top[k + 1]).T, [r.sea[k + 1]],
                  colors='k', linewidths=0.8)
        fig.colorbar(im, ax=a, label='m (red: scar, blue: lobe)', shrink=0.8)
        a.set_title('Largest failure, at '
                    f'{float(r.steps[k + 1]["time"]):.2f} ka: '
                    f'{m["each"][k] / 1e6:.2f} million m3')
    a.set_xlabel('km')
    a = ax[1, 0]
    j = r.ny // 2
    for k in np.linspace(0, len(r.steps) - 1, 7).round().astype(int):
        a.plot(xk, np.asarray(r.abs_top[k])[:, j], lw=1,
               label=f'{float(r.steps[k]["time"]):g} ka')
    a.legend(fontsize=7)
    a.set_xlabel('km')
    a.set_ylabel('m')
    a.set_title('Surface along the river')
    a = ax[1, 1]
    if m['single'].size:
        a.hist(m['single'], bins=np.logspace(2, 8, 25), color='0.5')
        a.set_xscale('log')
        a.axvspan(4e3, 3e6, color='tab:orange', alpha=0.2,
                  label='1995 failures, 4e3 to 3e6 m3 per site')
        a.legend(fontsize=8)
        a.set_xlabel('volume of a single scar (m3)')
        a.set_ylabel('number')
        a.set_title('Failures of all steps')
    for a in ax[0]:
        a.set_aspect('equal')
        a.set_ylabel('km')
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# Water-depth windows of the Wheeler diagram (m, + below sea level): the
# six windows of Ding et al. (2019), with the bounds of their code
# (land 10 m and more above sea level, 0-10 m above it, then 0-10, 10-50,
# 50-200, 200-500 and 500-800 m of water)


# Automatic trajectory classes of Ding et al. (2019, Fig. 7), Myr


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
        with open(os.path.join(HERE, name, 'run.toml'), encoding='utf-8') as f:
            tables = f.read()
        if not any(t in tables for t in ('[growth', '[pelagic',
                                         '[carbonatePlatform',
                                         '[paleoEnvironment')):
            # Result names 1 mm carbonate; without these it is sand
            r.names = [f'{d:g} mm' if n == 'carbonate' else n
                       for n, d in zip(r.names, r.diam)]
        r.names = NAMES.get(name, r.names)
        print(f'\n{name}')
        for k, v in measures(r).items():
            print(f'  {k:34s} {v}')
        title = open(os.path.join(HERE, name, 'run.toml')).readline()
        ysec, xsec = SECTIONS.get(name, (5.0, 8.0))
        figure(r, os.path.join(HERE, name, 'output', 'summary.png'),
               f'{name}: {title[2:].strip()}', ysec, xsec)
        out = os.path.join(HERE, name, 'output')
        if any(f.endswith('.sgy') and not f.startswith('carbonate_')
               for f in os.listdir(out)):
            seismic_report(r, name, out, os.path.join(out, 'seismic.png'))
        if r.prov is not None:
            provenance_report(r, name, out,
                              os.path.join(out, 'provenance.png'))
        if r.facies is not None:
            facies_report(r, name, out, os.path.join(out, 'facies.png'))
        if any(f.endswith('.ckpt') for f in os.listdir(out)):
            checkpoint_report(name, out)
        if os.path.exists(os.path.join(out, 'model.grdecl')):
            export_report(r, name, out, os.path.join(out, 'reservoir.png'))
        if os.path.exists(os.path.join(out, 'budget.csv')):
            budget_report(r, name, out, os.path.join(out, 'budget.png'))
        if os.path.isdir(os.path.join(HERE, name, 'interpretation')):
            import_report(r, name, out, os.path.join(out, 'imported.png'))
        if os.path.exists(os.path.join(out, 'sequence.csv')):
            sequence_report(r, name, out, os.path.join(out, 'sequence.png'))
        if name.endswith('fan_delta_collapse'):
            fan_delta_report(r, name, out, os.path.join(out, 'fandelta.png'))
        if name.endswith('ooid_ramp'):
            ooid_ramp_report(r, name, out, os.path.join(out, 'ramp.png'))
        if name.endswith('windward_rim'):
            barrier_reef_report(r, name, out, os.path.join(out, 'reef.png'))
        if name.endswith('tidal_funnel'):
            tidal_delta_report(r, name, out, os.path.join(out, 'delta.png'))
        if name.endswith('basin_floor_lobes'):
            navy_report(r, name, out, os.path.join(out, 'navy_fan.png'))
        if name.endswith('gullied_slope'):
            gully_report(r, name, out, os.path.join(out, 'gullies.png'))
        if name.endswith('incised_valley_fill'):
            valley_report(r, name, out, os.path.join(out, 'valley.png'))


def ooid_ramp_report(r, name, folder, path):
    """The ooid ramp (08) against nature: the shore, the distances of the
    2, 5 and 10 m contours from it, the share of ooids in the top 10 cm by
    depth, the thickness and the steepest slope, and ramp.png"""
    x = np.arange(r.nx) * r.cellside / 1000
    z = [a.astype(np.float64) - s for a, s in zip(r.abs_top, r.sea)]

    def contour(bed, depth):      # km from the west, median of the rows
        out = []
        for row in bed.T:
            k = np.where(row > -depth)[0]
            if len(k) and k[-1] + 1 < r.nx:
                k = k[-1]
                out.append(x[k] + (row[k] + depth) / (row[k] - row[k + 1]) *
                           (x[1] - x[0]))
        return float(np.median(out)) if out else math.nan

    # today's sea level for the start too, as on the map
    beds = (('start', r.abs_top[0].astype(np.float64) - r.sea[-1]),
            ('end', z[-1]))
    for label, bed in beds:
        shore = contour(bed, 0)
        print(f'  {label}: shore at {shore:.2f} km; water 2, 5 and 10 m deep '
              + ', '.join(f'{contour(bed, d) - shore:.2f}'
                          for d in (2, 5, 10)) +
              ' km from it (map 0.7, 1.25, 2.9)')
    print('  shore (km) at the sea level of the time: ' + ', '.join(
        f'{float(r.time[k]):.1f} ka {contour(z[k], 0):.2f}'
        for k in np.linspace(0, len(z) - 1, 8).round().astype(int)))
    th = np.clip(r.thickness(), 0, None).astype(np.float64)
    left = np.full(z[0].shape, 0.1)
    ooid = np.zeros_like(left)    # m of ooids in the top 0.1 m
    for t, f in zip(th[::-1], r.frac[:0:-1, 0]):
        take = np.minimum(t, left)
        ooid += take * f
        left -= take
    share = 100 * ooid / 0.1
    bins = ((0, 1), (1, 2), (2, 5), (5, 10), (10, 15))
    print('  ooids in the top 10 cm, by depth: ' + ', '.join(
        f'{a}-{b} m {share[m].mean():.0f} %' for a, b in bins
        for m in [(-z[-1] >= a) & (-z[-1] < b)] if m.any()) +
        ' (nature: nearly pure to about 2 m, then skeletal sand)')
    dz = (r.abs_top[-1] - r.abs_top[0]).astype(np.float64)
    mean, sea = dz.mean(axis=1), z[-1] < 0
    print(f'  thickest {mean.max():.1f} m at {x[mean.argmax()]:.1f} km (mean '
          f'along the coast), {dz.max():.1f} m in one cell; less than 2 m in '
          f'{100 * (dz[sea] < 2).mean():.0f} % of the sea (nature: up to '
          'about 10 m, large areas less than 2 m)')
    steep = [np.degrees(np.arctan(np.abs(np.diff(a, axis=0)) /
                                  r.cellside)).max()
             for a in (z[0].mean(axis=1)[:, None],
                       z[-1].mean(axis=1)[:, None], z[-1])]
    print(f'  steepest slope {steep[1]:.2f} degrees (mean along the coast; '
          f'start {steep[0]:.2f}), {steep[2]:.2f} between two cells')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.4))
    ax[0].plot(x, beds[0][1].mean(axis=1), 'k--', lw=1, label='start')
    ax[0].plot(x, z[-1].mean(axis=1), 'k', lw=1.5, label='end')
    shore = contour(z[-1], 0)
    ax[0].plot([shore + d for d in (0, 0.7, 1.25, 2.9)], [0, -2, -5, -10],
               'o', color='#d95f02', label='map (Loreau and Purser 1973)')
    ax[0].axhline(0, color='#1f78b4', lw=0.8)
    ax[0].set_xlim(0, 10)
    ax[0].set_ylim(-13, 2)
    ax[0].set_xlabel('km from the west')
    ax[0].set_ylabel('m from the sea level at the end')
    ax[0].set_title('bed, mean along the coast')
    ax[0].legend(fontsize=8)
    im = ax[1].pcolormesh(x, np.arange(r.ny) * r.cellside / 1000, share.T,
                          shading='auto', cmap='YlOrBr', vmin=0, vmax=100)
    lines = ax[1].contour(x, np.arange(r.ny) * r.cellside / 1000, z[-1].T,
                          levels=[-10, -5, -2, 0], colors='k',
                          linewidths=0.8, linestyles='solid')
    ax[1].clabel(lines, fmt=lambda v: f'{abs(v):g} m', fontsize=8)
    ax[1].set_xlim(0, 10)
    ax[1].set_xlabel('km from the west')
    ax[1].set_ylabel('km from the south')
    ax[1].set_title('ooids in the top 10 cm; depth of the water')
    fig.colorbar(im, ax=ax[1], label='%')
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# Reef at Carrie Bow Cay: metres along the study transect and depth (m), from
# the text and table 1 of Ruetzler and Macintyre (1982)
CARRIE_BOW = [(10, 1.8), (50, 1.4), (100, 1.0), (197, 0.6), (255, 0.2),
              (270, 0.1), (302, 1.8), (370, 5), (480, 10), (550, 15),
              (575, 22), (595, 23), (615, 22), (625, 13), (645, 14),
              (655, 30)]
# Water depth at the cores (Shinn et al. 1982, table 5): RC1, 60 m seaward of
# the crest; CB1, 150 m west of the cay; CB2 lies 150 m outside the grid
CARRIE_BOW_CORES = [('RC1', 335, 6.7), ('CB1', -80, 2.5), ('CB2', -2740, 7.3)]
# Depth (m below today's sea) and age (ka, middle of the calibrated range) of
# the 36 corals along the barrier reef (Gischler and Hudson 2004, tables 1, 2)
BELIZE_CORALS = [
    (3.1, 4.875), (8.4, 6.445), (14.2, 7.325), (2.3, 5.055), (4.7, 6.675),
    (4.4, 6.65), (9.3, 7.705), (20.9, 7.755), (2.3, 3.235), (6.6, 6.61),
    (9.9, 7.685), (3.7, 0.99), (8.2, 6.135), (14.9, 7.66), (3.8, 4.435),
    (8.2, 5.81), (3.6, 4.695), (7.0, 5.85), (3.2, 2.975), (8.6, 6.0),
    (14.8, 6.99), (20.3, 8.26), (4.1, 0.66), (11.9, 5.34), (16.7, 7.07),
    (21.0, 8.04), (2.5, 5.39), (4.5, 6.22), (7.3, 7.46), (2.3, 5.34),
    (4.7, 6.525), (7.1, 6.995), (11.4, 8.148), (12.8, 6.963), (8.6, 6.259),
    (9.5, 6.705)]


def barrier_reef_report(r, name, folder, path):
    """The barrier reef (09) against Carrie Bow Cay: the crest, the flat and
    the lagoon behind it, the fore reef, the thickness, the bound and loose
    parts, the waves behind the crest and the reef top through time, and
    reef.png, with the variant without a speed curve where it was run"""
    def bed(q):                          # transect (m), depth (m) of the end
        return (np.arange(q.nx) * q.cellside - 2740.0,
                q.sea[-1] - q.abs_top[-1].astype(np.float64))

    def seaward(depth, limit):  # seaward end of the bed shallower than limit
        out = []
        for row in depth.T:
            k = np.where(row < limit)[0]
            if len(k) and k[-1] + 1 < r.nx:
                k = k[-1]
                out.append(x[k] + (limit - row[k]) / (row[k + 1] - row[k]) *
                           r.cellside)
        return np.array(out)

    x, d = bed(r)
    mean = np.median(d, axis=1)
    at = lambda place: float(np.interp(place, x, mean))
    front = seaward(d, 0.5)
    if not len(front):
        print(f'  no crest within 0.5 m of the sea; shallowest {d.min():.1f} '
              'm')
    else:
        crest = float(np.median(front))
        flat = {}
        for limit in (0.1, 1, 2):        # landward end of the reef flat
            deep = np.where((mean > limit) & (x < crest - r.cellside))[0]
            flat[limit] = crest - x[deep[-1]] if len(deep) else math.inf
        print(f'  crest: 0.5 m of water at {crest:.0f} m on the transect '
              f'({front.min():.0f}-{front.max():.0f} along the reef; nature '
              '275), ' + ', '.join(
                  f'shallower than {k:g} m for ' + (
                      f'{v:.0f} m' if v < math.inf else
                      'the whole way to the west edge')
                  for k, v in flat.items()) +
              ' behind it (nature: crest 20-35 m wide, then 0.1-1 m deep for '
              '195 m)')
        print(f'  lagoon: {at(crest - 1000):.1f} m deep 1 km and '
              f'{at(crest - 2000):.1f} m 2 km behind the crest, '
              f'{d[0].mean():.1f} m at the west edge')
        th = np.clip(r.thickness(), 0, None).astype(np.float64)
        col = (x >= crest - 100) & (x <= crest)
        total = th.sum(axis=0)
        parts = (th[:, None] * r.frac[1:]).sum(axis=0)   # sediment, x, y
        print(f'  thickness: {total[col].mean():.1f} m in the last 100 m '
              f'behind the edge of the crest, '
              f'{np.interp(335, x, total.mean(axis=1)):.1f} m at core RC1 '
              '(nature over 18), '
              f'{np.interp(90, x, total.mean(axis=1)):.1f} m under the cay '
              '(nature 16)')
        loose = 100 * (1 - parts[0][col].sum() / total[col].sum())
        back = (x >= crest - 220) & (x <= crest - 30)
        left = np.full(total.shape, 1.0)
        bound = np.zeros_like(left)      # m of bound reef in the top 1 m
        for t, f in zip(th[::-1], r.frac[:0:-1, 0]):
            take = np.minimum(t, left)
            bound += take * f
            left -= take
        print(f'  loose part: {loose:.0f} % at the crest (nature 31 % of the '
              f'cores), {100 * (1 - bound[back].mean()):.0f} % of the top 1 m '
              'of the flat behind it (nature: sand and rubble)')
        waves = [v for k, v in read_gridb(r.path) if k == 'WAVE_HEIGHT']
        if waves:
            h = waves[-1].astype(np.float64).mean(axis=1)
            print(f'  waves: {100 * np.interp(crest - 50, x, h) / h[-1]:.0f}, '
                  f'{100 * np.interp(crest - 100, x, h) / h[-1]:.0f} and '
                  f'{100 * np.interp(crest - 300, x, h) / h[-1]:.0f} % of '
                  'their height 50, 100 and 300 m behind the edge of the '
                  'crest (another model for this reef: 12-21 %)')
    speed = [v for k, v in read_gridb(r.path) if k == 'WAVE_BED_SPEED']
    if speed:
        u = np.median(speed[-1].astype(np.float64), axis=1)
        print('  fastest waves at the bed (m/s) at ' + ', '.join(
            f'{p} m {np.interp(p, x, u):.2f}'
            for p in (-2000, -500, 100, 335, 370, 480, 595, 635)) +
            f'; the largest of any cell and step '
            f'{max(float(v.max()) for v in speed):.2f}')
    ridge = (x >= 600) & (x <= 700)
    print(f'  outer ridge: least depth between 600 and 700 m '
          f'{mean[ridge].min():.1f} m (nature 12-14), sand trough before it '
          f'{mean[(x >= 550) & (x <= 620)].max():.1f} m (nature 23)')
    print('  water depth on the transect, model (nature): ' + ', '.join(
        f'{p} m {at(p):.1f} ({v:g})' for p, v in CARRIE_BOW if p > 270))
    print('  water depth at the cores, model (nature): ' + ', '.join(
        f'{n} {at(p):.1f} ({v:g})' for n, p, v in CARRIE_BOW_CORES))
    # the reef top through time, at the crest and where the limestone is highest
    top = np.array([np.median(a.astype(np.float64), axis=1)
                    for a in r.abs_top]) - float(r.sea[-1])
    place = crest - 25 if len(front) else 250.0
    ago = float(r.time[-1]) - r.time.astype(np.float64)
    line, cay = (np.array([np.interp(p, x, t) for t in top])
                 for p in (place, 90))
    corals = np.array(BELIZE_CORALS)
    for label, way in (('at the crest', line), ('under the cay', cay)):
        gap = corals[:, 0] + np.interp(corals[:, 1], ago[::-1], way[::-1])
        print(f'  reef top {label} against the 36 dated corals along the '
              f'barrier: {(gap >= 0).sum()} lie below it, as a coral must; '
              f'{(gap < 0).sum()} above it, at most {max(-gap.min(), 0):.1f} '
              f'm; the top is on the mean {abs(gap.mean()):.1f} m '
              + ('above' if gap.mean() > 0 else 'below') + ' the corals; '
              f'it comes within 0.5 m of the sea '
              + (f'{ago[k[0]]:.1f} ka ago' if len(
                  k := np.where(r.sea - r.sea[-1] - way < 0.5)[0])
                 else 'never'))
    rate = np.diff(line) / np.diff(r.time.astype(np.float64))
    print(f'  growth at the crest {rate.min():.2f}-{rate.max():.2f} m/ka, '
          f'{(line[-1] - line[0]) / (ago[0] - ago[-1]):.2f} on the mean '
          '(nature, between dates: 0.87-6.59, mean 3.25)')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(16, 4.6),
                           gridspec_kw={'width_ratios': [1.2, 1.2, 1]})
    other = os.path.join(folder, 'no_speed_curve', 'result.gridb')
    runs = [(r, 'k', 'model')]
    if os.path.exists(other):
        runs.append((Result(other), '#7570b3', 'model without a speed '
                     'curve'))
    for a in ax[:2]:
        a.plot(x, np.median(r.abs_top[0], axis=1), color='0.6', lw=1.2,
               label='older limestone (put in)')
        for q, colour, label in runs:
            xq, dq = bed(q)
            a.plot(xq, -np.median(dq, axis=1), color=colour, lw=1.5,
                   label=label)
        a.plot(*np.array([(p, -v) for p, v in CARRIE_BOW]).T, 'o-', ms=4,
               lw=0.8, color='#d95f02', label='measured transect')
        a.plot(*np.array([(p, -v) for _, p, v in CARRIE_BOW_CORES]).T, 's',
               color='#1b9e77', label='water depth at cores')
        a.axhline(0, color='#1f78b4', lw=0.8)
        a.set_xlabel('m along the transect (west to east)')
        a.set_ylabel('m from the sea of today')
    ax[0].set_xlim(x[0], 800)
    ax[0].set_ylim(-45, 2)
    ax[0].set_title('median along the reef')
    ax[1].set_xlim(-200, 700)
    ax[1].set_ylim(-45, 2)
    ax[1].set_title('the reef front')
    ax[1].legend(fontsize=7, loc='lower left')
    ax[2].plot(ago, r.sea - r.sea[-1], color='#1f78b4', label='sea level')
    ax[2].plot(ago, line, 'k', label='reef top at the crest')
    ax[2].plot(ago, cay, 'k--', lw=1, label='reef top under the cay')
    ax[2].plot(corals[:, 1], -corals[:, 0], '+', color='#d95f02',
               label='36 dated corals')
    ax[2].invert_xaxis()
    ax[2].set_xlabel('thousand years ago')
    ax[2].set_ylabel('m from the sea of today')
    ax[2].set_title('reef top through time')
    ax[2].legend(fontsize=7, loc='lower right')
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def tidal_delta_report(r, name, folder, path):
    """The Fly River delta (06) against nature: where the river's sediment
    went, by the depth at the start, the accumulation rates, the channels of
    the estuary, the advance of the prodelta slope and the peak currents.
    path: None or the PNG of the change of the bed and the currents"""
    x = np.arange(r.nx)[:, None] * r.cellside / 1000 * np.ones((1, r.ny))
    z0, z1 = r.abs_top[0] - r.sea[0], r.abs_top[-1] - r.sea[-1]
    dz, cell = z1 - z0, (r.cellside / 1000) ** 2          # m, km2
    years = float(r.time[-1] - r.time[0]) * 1000
    import tomllib
    with open(os.path.join(HERE, name, 'run.toml'), 'rb') as f:
        src = tomllib.load(f)['channel'][0]['sources'][0][3:]
    supply = sum(src) * 365.25 * 86400 * years / 1e6      # Mm3 = m x km2
    coast = 120.0
    sea = (x >= coast) & (z0 < 0)
    zones = (('estuary', (x < coast) & (z0 < 0), ''),
             ('delta front, under 17 m', sea & (z0 > -17), '28 %, 1.7 cm/a'),
             ('prodelta, 17-45 m', sea & (z0 <= -17) & (z0 > -45),
              '26 %, 4.0 cm/a'),
             ('distal, over 45 m', sea & (z0 <= -45), '1 %, 0.39 cm/a'),
             ('islands and land', z0 >= 0, ''))
    print(f'  river: {supply / 1000:.2f} km3 with pores in {years:g} years; '
          'nature: Harris et al. (1993)')
    left = kept = 100.0
    th = r.thickness().clip(0)
    own = None if r.prov is None or 'river' not in r.sources else \
        (th * r.prov[1:, r.sources.index('river')]).sum(axis=0)
    print('  net change of the ground (laid less eroded), and the river\'s '
          'own sediment left there, in % of what the river brought:')
    for label, m, nature in zones:
        share = 100 * dz[m].sum() * cell / supply
        left -= share
        laid = th[:, m].sum()
        mud = (th * r.frac[1:, -1])[:, m].sum() / laid if laid else 0
        mine = '' if own is None else \
            f', own {100 * own[m].sum() * cell / supply:5.1f} %'
        if own is not None:
            kept -= 100 * own[m].sum() * cell / supply
        print(f'  {label:24s} net {share:6.1f} %{mine}, '
              f'{dz[m].mean() / years * 100:6.2f} cm/a over '
              f'{m.sum() * cell:.0f} km2, {mud * 100:.0f} % mud in what '
              'was laid' + (f' (nature {nature})' if nature else ''))
    print(f'  {"off the grid":24s} net {left:6.1f} %' +
          ('' if own is None else f', own {kept:5.1f} %') +
          ' (nature 45 %, with what stays in the estuary)')
    fifth = max((len(r.time) - 1) // 5, 1)
    print('  the same, one fifth of the run after the other: net % of what '
          'the river brought in it (cm/a)')
    for label, m, _ in zones[:4]:
        print(f'  {label:24s} ' + ', '.join(
            f'{100 * d * m.sum() * cell / supply * years / dt:.0f} '
            f'({d / dt * 100:.2f})'
            for k in range(0, 5 * fifth, fifth)
            for d, dt in [((r.abs_top[k + fifth] - r.abs_top[k])[m].mean(),
                           float(r.time[k + fifth] - r.time[k]) * 1000)]))
    est = (x < coast) & (z0 < 0)
    for label, m in (('estuary', est), ('head, x < 60 km', est & (x < 60)),
                     ('outer part', est & (x >= 60))):
        wet0, wet1 = m, (x < coast) & (z1 < 0) & \
            ((x < 60) if 'head' in label else
             (x >= 60) if 'outer' in label else True)
        text = [f'{w.sum() * cell:.0f} km2' + (
            f', mean depth {-z[w].mean():.1f} m, deepest '
            f'{-z[w].min():.1f} m' if w.any() else '')
            for w, z in ((wet0, z0), (wet1, z1))]
        print(f'  open water, {label}: {text[0]}; at the end {text[1]}')

    def advance(depths):                   # km, mean along the coast
        return np.mean([((z1 > -d) & (x >= coast)).sum() -
                        ((z0 > -d) & (x >= coast)).sum()
                        for d in depths]) / r.ny * r.cellside / 1000
    print(f'  advance of the slope: 20-40 m contours '
          f'{advance(range(20, 41, 2)) * 1000 / years:.1f} m/a (nature about '
          f'6), 10 m contour {advance([10]) * 1000 / years:.1f} m/a')
    tide = _maps_of(folder, ['TIDE_VELOCITY_MAP'])
    tide = tide.get('TIDE_VELOCITY_MAP') if tide else None
    if tide is not None and len(tide):
        for label, u, z in (('first step', tide[0], z0),
                            ('last step', tide[-1], z1)):
            u = np.asarray(u)
            ch, fr = (x < coast) & (z < -2), (x >= coast) & (z > -17) & \
                (z < -2)
            print(f'  peak tidal current, {label}: channels median '
                  f'{np.median(u[ch]):.2f}, highest tenth over '
                  f'{np.percentile(u[ch], 90):.2f} m/s; front median '
                  f'{np.median(u[fr]):.2f}, 15 km off the coast '
                  f'{np.median(u[int(coast) + 15]):.2f} m/s')
    if path:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        ext = (0, r.nx * r.cellside / 1000, 0, r.ny * r.cellside / 1000)
        fig, ax = plt.subplots(2, 2, figsize=(14, 9))
        for a, v, title, kw in (
                (ax[0, 0], z0, 'surface at the start (m)',
                 dict(cmap='terrain', vmin=-50, vmax=30)),
                (ax[0, 1], z1, f'surface after {years:g} years (m)',
                 dict(cmap='terrain', vmin=-50, vmax=30)),
                (ax[1, 0], dz, 'change of the surface (m)',
                 dict(cmap='RdBu', vmin=-12, vmax=12)),
                (ax[1, 1], np.zeros_like(z0) if tide is None or
                 not len(tide) else np.asarray(tide[-1]),
                 'peak tidal current, last step (m/s)',
                 dict(cmap='viridis', vmin=0, vmax=1.2))):
            im = a.imshow(v.T, origin='lower', extent=ext, **kw)
            a.contour(np.linspace(0, ext[1], r.nx), np.linspace(
                0, ext[3], r.ny), z1.T, levels=[-45, -17, 0], colors='k',
                linewidths=0.6, linestyles='solid')
            a.set_title(title + '; lines: 0, 17 and 45 m deep at the end',
                        fontsize=9)
            a.set_xlabel('km')
            fig.colorbar(im, ax=a, shrink=0.8)
        fig.tight_layout()
        fig.savefig(path, dpi=100)
        plt.close(fig)


def navy_report(r, name, folder, path):
    """Navy Fan (13): what each flow of the history laid in the areas of the
    fan, and the two measured beds alone (variants, where they have been run)
    against nature. path: None or a PNG"""
    from make_examples import NAVY_AREAS, NAVY_BEDS, navy_areas, navy_floor
    cs = r.cellside / 1000
    areas = navy_areas(navy_floor(r.cellside)[1], r.cellside)

    def row(label, d):
        v = [d[areas == k].sum() * cs * cs for k in (1, 2, 3, 4, 5, 0)]
        print(f'  {label:28s}' + ''.join(f'{x:8.1f}' for x in v) +
              f'   {d.min():6.2f} to {d.max():.2f} m')

    print('  net volume, 1e6 m3 with pores: ' + ', '.join(NAVY_AREAS) +
          ', beside the fan; change of the bed')
    tops = np.asarray(r.abs_top, float)
    steps = [k for k in range(1, len(tops))
             if np.abs(tops[k] - tops[k - 1]).max() > 0]
    for k in steps:
        row(f'flow in the step to {float(r.time[k]) + 0.0:g} ka',
            tops[k] - tops[k - 1])
    row('all of them', tops[-1] - tops[0])
    alone = {}
    for bed, (sand, mud) in NAVY_BEDS.items():
        res = os.path.join(folder, f'turbidite_{bed}', 'result.gridb')
        if not os.path.exists(res):
            continue
        v = Result(res)
        alone[bed] = np.asarray(v.abs_top[-1] - v.abs_top[0], float)
        row(f'Turbidite {bed} alone', alone[bed])
        print(f'  {"  nature (Bowen et al.)":28s}' + ''.join(
            f'{a + b:8.1f}' for a, b in zip(sand, mud)))
    if path is None:
        return
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    ext = (0, r.nx * cs, 0, r.ny * cs)
    x, y = (np.arange(r.nx) + 0.5) * cs, (np.arange(r.ny) + 0.5) * cs
    show = [('six sandy flows, 10 to 7 ka ago (m)',
             tops[steps[-2]] - tops[0], 3),
            ('the muddy flow at the end (m)', tops[-1] - tops[steps[-2]],
             0.5)] + [(f'Turbidite {b} alone (m)', d, 0.5)
                      for b, d in alone.items()]
    fig, ax = plt.subplots(1, 1 + len(show), figsize=(5.2 * (1 + len(show)),
                                                      6.2))
    for a, (label, d, most) in zip(ax, [('sea floor (m)', tops[0], 0)] +
                                   show):
        kw = dict(cmap='RdBu', vmin=-most, vmax=most) if most else \
            dict(cmap='viridis', vmin=-1925, vmax=-1700)
        im = a.imshow(d.T, origin='lower', extent=ext, **kw)
        a.contour(x, y, tops[0].T, levels=np.arange(-1920, -1690, 20),
                  colors='k', linewidths=0.3)
        for k in range(1, 6):
            a.contour(x, y, (areas == k).T.astype(float), levels=[0.5],
                      colors='tab:orange', linewidths=0.7)
        a.set_xlim(8, 47)
        a.set_ylim(4, 55)
        a.set_title(label, fontsize=10)
        a.set_xlabel('km')
        fig.colorbar(im, ax=a, shrink=0.8)
    fig.tight_layout()
    fig.savefig(path, dpi=90)
    plt.close(fig)


GULLY_TIMES = ((-40, 'LGS', 1.5), (-25, 'MGS', 2.1), (-18, 'lowstand', 1.8),
               (0, 'sea floor', 1.4))  # ka, name, mean relief in nature (m)


def gully_relief(z, cs, gullies, below, half=250.0):
    """(relief, ridge, floor, width) in m of each gully at the distances
    below (m) under its current source, means over 2 x half m down the slope;
    NaN off the grid. Relief: the median height 62 to 138 m from the axis
    less the lowest cell; width: between the points 0.1 m under the ridge"""
    from make_examples import GULLY
    nx, ny = z.shape
    x, y = (np.arange(nx) + 0.5) * cs, (np.arange(ny) + 0.5) * cs
    out = np.full((4, len(gullies), len(below)), np.nan)
    for i, (axis, head) in enumerate(gullies):
        for j, b in enumerate(below):
            at = head + GULLY['ramp'] + b
            if at + half > nx * cs:
                continue
            p = z[np.abs(x - at) < half].mean(0)
            d = np.abs(y - axis)
            ridge = np.median(p[(d > 62) & (d < 138)])
            floor = p[d < 26].min()
            wide = 0.0
            for side in (y <= axis + cs / 2, y >= axis - cs / 2):
                dd, pp = d[side], p[side]
                o = np.argsort(dd)
                dd, pp = dd[o], pp[o]
                k = np.nonzero(pp >= ridge - 0.1)[0]
                if len(k) and k[0] > 0:
                    k = k[0]
                    wide += dd[k - 1] + (dd[k] - dd[k - 1]) * (
                        ridge - 0.1 - pp[k - 1]) / (pp[k] - pp[k - 1])
            out[:, i, j] = ridge - floor, ridge, floor, wide
    return out


def gully_report(r, name, folder, path):
    """Gullied slope (14): the four surfaces that Spinelli and Field (2001)
    map, against nature. path: None or a PNG"""
    from make_examples import eel_gullies, GULLY
    cs = float(r.cellside)
    gullies = eel_gullies(cs, r.ny * cs)
    tops = np.asarray(r.abs_top, float)
    times = np.asarray(r.time, float)
    ks = [int(np.argmin(np.abs(times - t))) for t, _, _ in GULLY_TIMES]
    far = np.arange(250.0, 10000.0, 250.0)
    at = [250.0, 500.0, 1000.0, 2000.0, 3000.0, 4000.0]
    print('  relief of the gullies (m) at distances below their sources')
    print(f'  {"":26s}{"mean":>6s}{"nature":>8s}' + ''.join(
        f'{b / 1000:6g}' for b in at) + ' km   width (m)  filled')
    for k, (t, label, nature) in zip(ks, GULLY_TIMES):
        a = gully_relief(tops[k], cs, gullies, far)
        b = gully_relief(tops[k], cs, gullies, at)
        whole = np.nanmean(a[0], 1)
        print(f'  {label + f", {-t} ka ago":26s}{np.nanmean(a[0]):6.2f}'
              f'{nature:8.1f}' + ''.join(
                  f'{v:6.2f}' for v in np.nanmean(b[0], 0)) +
              f'{np.nanmean(a[3]):12.0f}'
              f'{int((whole < 0.5).sum()):6d} of {len(gullies)}')
    print('  mud between the surfaces (m): on the ridges, on the floors')
    for (k0, a0), (k1, a1) in zip(zip(ks, GULLY_TIMES),
                                  zip(ks[1:], GULLY_TIMES[1:])):
        u = gully_relief(tops[k0], cs, gullies, far)
        v = gully_relief(tops[k1], cs, gullies, far)
        print(f'  {a0[1] + " to " + a1[1]:26s}'
              f'{np.nanmean(v[1] - u[1]):6.2f}{np.nanmean(v[2] - u[2]):6.2f}')
    # heads: the least depth of today where the floor lies 0.5 m deep, about
    # what the seismic lines of the paper resolve
    x = (np.arange(r.nx) + 0.5) * cs
    y = (np.arange(r.ny) + 0.5) * cs
    for k, (t, label, _) in zip(ks, GULLY_TIMES):
        deep = []
        for axis, _ in gullies:
            d = np.abs(y - axis)
            rel = np.median(tops[k][:, (d > 62) & (d < 138)], 1) - \
                tops[k][:, d < 26].min(1)
            i = np.nonzero(rel >= 0.5)[0]
            if len(i):
                deep.append(-np.median(tops[-1][i[0], (d > 62) & (d < 138)]))
        print(f'  heads, {label:19s}{min(deep):6.0f} to {max(deep):.0f} m of '
              'water today')
    if path is None:
        return
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig = plt.figure(figsize=(13, 13.5))
    grid = fig.add_gridspec(4, 1, height_ratios=[1.25, 1.25, 1.35, 1.0])
    ext = (0, r.nx * cs / 1000, 0, r.ny * cs / 1000)
    a = fig.add_subplot(grid[0])
    # height above the ridge level: the slope itself taken away
    rel = tops[-1] - np.percentile(tops[-1], 90, axis=1)[:, None]
    im = a.imshow(rel.T, origin='lower', extent=ext, cmap='cividis',
                  vmin=-2.5, vmax=0, aspect='auto')
    c = a.contour(x / 1000, y / 1000, -tops[-1].T, colors='w',
                  levels=np.arange(300, 800, 100), linewidths=0.8)
    a.clabel(c, fmt='%d m')
    src = [(h + GULLY['ramp']) / 1000 for _, h in gullies]
    a.plot(src, [g / 1000 for g, _ in gullies], 'o', color='tab:red', ms=4)
    a.set_title('sea floor at the end: height against the ridges (m); white: '
                'water depth; red: where the currents start')
    fig.colorbar(im, ax=a, pad=0.01)
    a.set_ylabel('km along the slope')
    a.set_xlabel('km down the slope')
    a = fig.add_subplot(grid[1])
    gain = tops[ks[1]] - tops[ks[0]] - (times[ks[1]] - times[ks[0]])
    im = a.imshow(gain.T, origin='lower', extent=ext, cmap='magma', vmin=-0.6,
                  vmax=0, aspect='auto')
    a.set_title('what the currents took, 40 to 25 ka ago (m)')
    a.set_ylabel('km along the slope')
    a.set_xlabel('km down the slope')
    fig.colorbar(im, ax=a, pad=0.01)
    xs = float(np.interp(505, -tops[-1][:, 0], x))
    i = int(xs / cs)
    a = fig.add_subplot(grid[2])
    for k in range(ks[0], len(tops)):
        a.plot(y / 1000, tops[k][i], color='0.75', lw=0.5)
    for k, (t, label, _), col in zip(ks, GULLY_TIMES, (
            'tab:brown', 'tab:red', 'tab:blue', 'k')):
        a.plot(y / 1000, tops[k][i], color=col, lw=1.6)
        a.text(r.ny * cs / 1000 + 0.02, tops[k][i, -1], f'{label}\n{-t} ka',
               color=col, va='center', fontsize=9)
    a.set_xlim(0, r.ny * cs / 1000)
    a.set_xlabel('km along the slope')
    a.set_ylabel('m')
    a.set_title(' ')
    middle = a
    a = fig.add_subplot(grid[3])
    for k, (t, label, nature), col in zip(ks, GULLY_TIMES, (
            'tab:brown', 'tab:red', 'tab:blue', 'k')):
        b = gully_relief(tops[k], cs, gullies, far)[0]
        n = np.isfinite(b).sum(0)
        ok = n >= 3
        a.plot(far[ok] / 1000, np.nanmean(b[:, ok], 0), 'o-', color=col,
               ms=4, label=f'{label}, run')
        a.axhline(nature, color=col, lw=0.9, ls='--')
    a.plot([], [], 'k--', lw=0.9, label='nature: mean of each surface')
    a.legend(fontsize=9, ncol=2)
    a.set_ylim(0, 2.6)
    a.set_xlabel('km below the source of the current')
    a.set_ylabel('mean relief (m)')
    fig.tight_layout()
    box = middle.get_window_extent()
    ve = (box.height / np.ptp(middle.get_ylim())) / (box.width / (r.ny * cs))
    middle.set_title(
        f'section along the slope {x[i] / 1000:.1f} km down, 500 m of water: '
        f'a line each 1000 years; heights {ve:.0f} times too large')
    fig.savefig(path, dpi=90)
    plt.close(fig)


SECONDS_PER_KA = 1000 * 365.25 * 86400


def valley_measures(r, supply, low):
    """Numbers of the Gironde run (21). supply: gravel, sand and mud of the
    river (m3/s with pores); low: half of the tidal range (m). Lengths in
    km, volumes in km3"""
    from make_examples import _gironde
    cs = r.cellside / 1000
    x = np.arange(r.nx)[:, None] * cs * np.ones((1, r.ny))
    y = np.ones((r.nx, 1)) * np.arange(r.ny)[None, :] * cs
    up = 130.5 - x                                 # km inland of the mouth
    inside = _gironde(x, y - 75)[1]
    fill = inside & (up > 0) & (up <= 115)         # mouth to the bayline
    t = np.array([float(v) for v in r.time])
    rate = np.array(supply) * SECONDS_PER_KA / 1e9          # km3/ka
    tops = np.array(r.abs_top)

    def laid(k, m):
        """River gravel, sand and mud lying in m at step k (km3)"""
        s = np.minimum.accumulate(tops[k::-1], axis=0)[::-1]
        th = np.diff(s, axis=0)
        return (th[:, None] * r.frac[1:k + 1, 1:])[..., m].sum(
            axis=(0, 2)) * cs * cs / 1000

    end, late = len(t) - 1, int(np.argmin(np.abs(t + 4)))
    out = {'supply': rate * (t[-1] - t[0]), 'time': t}
    for key, m in (('valley', fill), ('inland', up > 115),
                   ('beside', ~inside & (up > 0) & (up <= 115)),
                   ('shelf', up <= 0)):
        now, then = laid(end, m), laid(late, m)
        out[key] = now / out['supply'] * 100
        out[key + ' all'] = now.sum() / out['supply'].sum() * 100
        out[key + ' late'] = (now - then) / (rate * (t[-1] - t[late])) * 100
        out[key + ' late all'] = (now - then).sum() / (
            rate.sum() * (t[-1] - t[late])) * 100
    wet = np.array([tops[k] < r.sea[k] for k in range(len(t))])
    reach = {'0-80 km': fill & (up <= 80), '80-115 km': fill & (up > 80)}
    for key, m in reach.items():
        out['open ' + key] = [(w & m).sum() * cs * cs for w in wet]
        out['deep ' + key] = ((tops[-1] < r.sea[-1] - low) & m).sum() * \
            cs * cs
    # Along the valley: deepest node of the start in each section
    rows = []
    for d in (2, 10, 20, 40, 60, 75, 95, 115):
        i = int(np.argmin(np.abs(up[:, 0] - d)))
        j = int(np.where(inside[i], tops[0][i], np.inf).argmin())
        th = np.clip(r.thickness()[:, i, j], 0, None)
        mud, tot = r.frac[1:, 3, i, j], th.sum()
        muddy = np.nonzero((mud > 0.6) & (th > 0.01))[0]
        first = muddy[0] if len(muddy) else len(th)
        base = r.surf[0][i, j]
        flood = [k for k in range(1, len(t)) if base < r.sea[k] and
                 tops[k][i, j] < r.sea[k]]
        mix = (th[:, None] * r.frac[1:, :, i, j]).sum(0) / max(tot, 1e-9)
        w = inside[i]
        rows.append(dict(
            km=d, start=tops[0][i, j], cut=tops[0][i, j] - base, fill=tot,
            coarse=th[:first].sum(), mix=mix * 100,
            late=th[late:].sum(), end=tops[-1][i, j],
            mean=np.clip(tops[-1] - r.surf[0], 0, None)[i][w].mean(),
            open=(wet[-1][i] & w).sum() / w.sum() * 100,
            flood=t[flood[0]] if flood else np.nan))
    out['rows'] = rows
    # Front of the bayhead delta: going seaward from the bayline, the first
    # section from where more than half of the valley is under water over
    # 6 km
    share = np.array([(wet[-1][i] & fill[i]).sum() / max(fill[i].sum(), 1)
                      for i in range(r.nx)])
    n = int(round(6 / cs))
    out['front'] = np.nan
    for i in np.nonzero(fill.any(axis=1))[0]:
        if up[i, 0] >= 6 and (share[i:i + n] > 0.5).all():
            out['front'] = float(up[i, 0])
            break
    return out


def valley_report(r, name, folder, path):
    """The fill of the Gironde valley (21) against nature: how much of the
    river's gravel, sand and mud stays, the open estuary, the fill along
    the valley and the delta at its head. path: None or a PNG"""
    import tomllib
    with open(os.path.join(HERE, name, 'run.toml'), 'rb') as f:
        run = tomllib.load(f)
    src = run['channel'][0]['sources'][0][4:]
    low = run.get('tide', {}).get('range', 0) / 2
    m = valley_measures(r, src, low)
    s = m['supply']
    print(f'  river: {s.sum():.1f} km3 with pores (gravel {s[0]:.1f}, sand '
          f'{s[1]:.1f}, mud {s[2]:.1f})')
    print('  where it lies at the end, % of the supply: all (gravel, sand, '
          'mud); and of what came in the last 4 ka')
    for key, label in (('valley', 'valley, mouth to bayline'),
                       ('inland', 'inland of the bayline'),
                       ('beside', 'beside the valley'),
                       ('shelf', 'shelf')):
        print(f'  {label:26s}' + ';'.join(
            f' {m[key + e + " all"]:5.1f} (' + ', '.join(
                f'{v:.0f}' for v in m[key + e]) + ')' for e in ('', ' late')))
    print('  nature today: all of the sand and about 75 % (Allen and '
          'Posamentier 1993) or 40 % (Kapsimalis et al. 2004) of the fines '
          'stay in the estuary')
    t = m['time']
    print('  open water in the valley (km2), nature about 560 today:')
    for key in ('0-80 km', '80-115 km'):
        print(f'  {key:12s}' + ', '.join(
            f'{-v:g} ka {m["open " + key][int(np.argmin(np.abs(t - v)))]:.0f}'
            for v in (-10, -8, -6, -4, -2, 0)) +
              f'; below low water today {m["deep " + key]:.0f}')
    print('  along the valley, at its deepest node of the start (m): floor '
          'at the start, cut deeper, fill (since 4 ka), river bed at its '
          'base (layers of up to 60 % mud), gravel/sand/mud of the fill '
          '(%), surface at the end; mean fill and open part (%) of the '
          'section; first under the sea (ka)')
    for q in m['rows']:
        print(f'  {q["km"]:4d} km {q["start"]:6.1f} {q["cut"]:5.1f} '
              f'{q["fill"]:5.1f} ({q["late"]:4.1f}) {q["coarse"]:5.1f}  ' +
              '/'.join(f'{v:.0f}' for v in q['mix'][1:]) +
              f'  {q["end"]:6.1f};  {q["mean"]:5.1f} {q["open"]:4.0f} %; '
              f'{q["flood"]:g}')
    print(f'  front of the bayhead delta (half of the valley filled): '
          f'{m["front"]:.0f} km from the mouth')
    tide = _maps_of(folder, ['TIDE_VELOCITY_MAP'])
    tide = tide.get('TIDE_VELOCITY_MAP') if tide else None
    cs = r.cellside / 1000
    up = 130.5 - np.arange(r.nx) * cs
    if tide is not None and len(tide):
        print('  peak tidal current at the end, strongest in the section '
              '(m/s): ' + ', '.join(
                  f'{d} km {np.asarray(tide[-1])[np.argmin(np.abs(up - d))].max():.2f}'
                  for d in (-10, 2, 20, 40, 60)))
    if path is None:
        return
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    ext = (up[0], up[-1], 0, r.ny * cs)
    fig = plt.figure(figsize=(14, 10))
    gs = fig.add_gridspec(3, 2, height_ratios=[1, 1, 1.4])
    total = r.surf[-1] - r.surf[0]
    k4 = int(np.argmin(np.abs(t + 4)))
    for pos, v, lines, title, kw in (
            (gs[0, 0], r.abs_top[0], r.abs_top[0] - r.sea[1],
             'surface at 18 ka BP (m); line: the shore',
             dict(cmap='terrain', vmin=-120, vmax=60)),
            (gs[0, 1], r.abs_top[-1], r.abs_top[-1],
             'surface today (m); line: the shore',
             dict(cmap='terrain', vmin=-120, vmax=60)),
            (gs[1, 0], total, r.abs_top[-1], 'thickness of the fill (m)',
             dict(cmap='viridis', vmin=0, vmax=40)),
            (gs[1, 1], r.abs_top[-1] - r.abs_top[k4], r.abs_top[-1],
             'change of the surface since 4 ka BP (m)',
             dict(cmap='RdBu', vmin=-15, vmax=15))):
        a = fig.add_subplot(pos)
        im = a.imshow(v.T, origin='lower', extent=ext, aspect='auto', **kw)
        a.contour(up, np.arange(r.ny) * cs, lines.T, levels=[0],
                  colors='k', linewidths=0.6)
        a.set_ylim(40, 110)
        a.set_title(title, fontsize=9)
        a.set_xlabel('km inland of the mouth')
        fig.colorbar(im, ax=a)
    a = fig.add_subplot(gs[2, :])
    j = int(round(75 / cs))
    _section(a, r, up, r.surf[:, :, j], colours(r)[:, :, j],
             'Section along the axis of the valley (m)')
    a.set_xlim(120, -100)
    a.set_ylim(-130, 25)
    a.set_xlabel('km inland of the mouth')
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)


if __name__ == '__main__':
    main(sys.argv[1:])

