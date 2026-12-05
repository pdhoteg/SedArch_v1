"""structure: folds, thrusts and erosion of a SedArch result along a
west-east row: forelimb dip of every horizon, where the faults slipped in
each step, exhumation and the sediment buried under thrust sheets."""
from __future__ import annotations

import sys

import numpy as np

from .gridio import VERSION
from .strat_analysis import num
from .strat_model import load_maps, load_model


def _usage():
    print('Folds, thrusts and erosion along a west-east row')
    print('Usage: sedarchpostpro structure sedarch_out.grid out [options]')
    print('  sedarch_out.grid is a SedArch output file')
    print('  out is the output name: out.png (figure), out_horizons.csv')
    print('    (each horizon: largest dip, its place and width, relief,')
    print('    shift), out_row.csv (each node of the row: final elevation,')
    print('    EXHUMATION, FAULT_BURIED) and out_throw.csv (each step: where')
    print('    the largest FAULT_THROW of the row is)')
    print('Options:')
    print('  --row y        row (m from the grid origin; default the middle)')
    print('  --x x0 x1      part of the row for the horizon dips (m)')
    print('  --no-figure    tables only')


def dips(h, cellside):
    """Dip (degrees) between neighbouring nodes of a profile"""
    return np.degrees(np.arctan(np.abs(np.diff(h)) / cellside))


def horizon_table(m, iy, i0, i1):
    """For each horizon k: (largest dip, its x (m), width (m) over which
    the dip is above half of it, relief (m), largest |shift| (m)) within
    nodes i0..i1-1 of row iy"""
    rows = []
    for k in range(m.n):
        h = m.surf[k, i0:i1, iy]
        d = dips(h, m.cellside)
        i = int(np.argmax(d))
        top = float(d[i])
        width = float((d > 0.5 * top).sum() * m.cellside) if top > 0 else 0.0
        rows.append((top, (i0 + i + 0.5) * m.cellside, width,
                     float(h.max() - h.min()),
                     float(np.abs(m.shift[k, i0:i1, iy]).max())))
    return rows


def throw_table(m, iy):
    """For each step k >= 1: (x (m) of the largest throw along the row,
    that throw (m)), or None without throw"""
    out = [None]
    for k in range(1, m.n):
        t = m.throw[k, :, iy]
        if not np.any(t > 0):
            out.append(None)
            continue
        i = int(np.argmax(t))
        out.append((i * m.cellside, float(t[i])))
    return out


def strips(v, cellside):
    """Runs of nodes with v > 0 along a profile: (x0, x1) m"""
    out, start = [], None
    for i, a in enumerate(list(v) + [0.0]):
        if a > 0 and start is None:
            start = i
        elif a <= 0 and start is not None:
            out.append((start * cellside, i * cellside))
            start = None
    return out


def write_tables(m, iy, hz, th, maps, out):
    with open(out + '_horizons.csv', 'w') as f:
        f.write('step,time_ka,max_dip_deg,x_m,width_m,relief_m,'
                'max_shift_m\n')
        for k, (d, x, w, rel, sh) in enumerate(hz):
            f.write(f'{k},{num(m.time[k], 3)},{num(d, 3)},{num(x, 1)},'
                    f'{num(w, 1)},{num(rel, 3)},{num(sh, 3)}\n')
    exh = maps.get('EXHUMATION')
    bur = maps.get('FAULT_BURIED')
    with open(out + '_row.csv', 'w') as f:
        f.write('x_m,y_m,elevation_m,exhumation_m,buried_m\n')
        for i in range(m.nx):
            e = exh[-1, i, iy] if exh is not None else None
            b = bur[-1, i, iy] if bur is not None else None
            f.write(f'{num(i * m.cellside, 1)},{num(iy * m.cellside, 1)},'
                    f'{num(m.surf[-1, i, iy], 3)},{num(e, 3)},{num(b, 3)}\n')
    with open(out + '_throw.csv', 'w') as f:
        f.write('step,time_ka,x_m,max_throw_m\n')
        for k in range(1, m.n):
            t = th[k] if th is not None else None
            f.write(f'{k},{num(m.time[k], 3)},'
                    f'{num(t[0] if t else None, 1)},'
                    f'{num(t[1] if t else None, 3)}\n')


def plot(m, iy, maps, out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    x = np.arange(m.nx) * m.cellside / 1000
    exh, bur = maps.get('EXHUMATION'), maps.get('FAULT_BURIED')
    npan = 1 + (exh is not None or bur is not None) + (m.throw is not None)
    fig, axes = plt.subplots(npan, 1, figsize=(10, 3.2 * npan),
                             squeeze=False)
    ax = axes[0][0]
    every = max(1, (m.n - 1) // 20)
    for k in range(0, m.n, every):
        ax.plot(x, m.surf[k, :, iy], lw=0.6, color='0.45')
    ax.plot(x, m.surf[-1, :, iy], lw=1.3, color='k')
    ax.set_ylabel('elevation (m)')
    each = 'every step' if every == 1 else f'every {every} steps'
    ax.set_title(f'Horizons {each}, row y = {iy * m.cellside / 1000:g} km')
    p = 1
    if exh is not None or bur is not None:
        ax = axes[p][0]
        p += 1
        if exh is not None:
            ax.plot(x, exh[-1, :, iy], label='exhumation (EXHUMATION)')
        if bur is not None:
            ax.plot(x, bur[-1, :, iy],
                    label='buried under thrusts (FAULT_BURIED)')
        ax.set_ylabel('thickness (m)')
        ax.legend(fontsize=8)
    if m.throw is not None:
        ax = axes[p][0]
        im = ax.imshow(m.throw[1:, :, iy], aspect='auto', origin='lower',
                       cmap='viridis',
                       extent=[x[0], x[-1], m.time[0], m.time[-1]])
        ax.set_ylabel('time (ka)')
        ax.set_title('Fault throw of each step (FAULT_THROW)')
        fig.colorbar(im, ax=ax, label='m')
    axes[-1][0].set_xlabel('x (km)')
    fig.tight_layout()
    fig.savefig(out + '.png', dpi=110)
    plt.close(fig)


def run(argv) -> int:
    print(f'Program: SedArchPostPro structure, {VERSION} - NO WARRANTY')
    pos, row, xr, figure = [], None, None, True
    i = 1
    try:
        while i < len(argv):
            a = argv[i]
            if a == '--row':
                row = float(argv[i + 1]); i += 2
            elif a == '--x':
                xr = (float(argv[i + 1]), float(argv[i + 2])); i += 3
            elif a == '--no-figure':
                figure = False; i += 1
            else:
                pos.append(a); i += 1
    except (ValueError, IndexError) as e:
        print(f'Invalid argument: {e}', file=sys.stderr)
        return -1
    if len(pos) != 2:
        _usage()
        return 0
    in_path, out = pos
    if out.lower().endswith('.png'):
        out = out[:-4]
    m = load_model(in_path)
    if isinstance(m, str):
        print(m, file=sys.stderr)
        return -1
    if m.n < 2:
        print('ERROR: the result has no time step', file=sys.stderr)
        return -1
    maps = {k: v for k, v in
            load_maps(in_path, ['EXHUMATION', 'FAULT_BURIED']).items()
            if v.shape == m.top.shape}
    cs = m.cellside
    iy = m.ny // 2 if row is None else int(round(row / cs))
    iy = min(max(iy, 0), m.ny - 1)
    i0, i1 = 0, m.nx
    if xr:
        i0 = min(max(int(round(min(xr) / cs)), 0), m.nx - 2)
        i1 = min(max(int(round(max(xr) / cs)) + 1, i0 + 2), m.nx)
    hz = horizon_table(m, iy, i0, i1)
    th = throw_table(m, iy) if m.throw is not None else None
    try:
        write_tables(m, iy, hz, th, maps, out)
    except OSError:
        print(f'Unable to open output file {out}_horizons.csv',
              file=sys.stderr)
        return -1
    print(f'Wrote {out}_horizons.csv, {out}_row.csv and {out}_throw.csv')
    print(f'Row y = {iy * cs:g} m, dips from x = {i0 * cs:g} to '
          f'{(i1 - 1) * cs:g} m')
    for k in sorted({1, (m.n - 1) // 2, m.n - 1}):
        d, x, w, rel, sh = hz[k]
        print(f'Horizon of {m.time[k]:g} ka: largest dip {d:.2f} deg at x = '
              f'{x:g} m over {w:g} m, relief {rel:.1f} m')
    print(f'Largest horizon shift: {np.abs(m.shift).max():.2f} m')
    if th is not None:
        last = None
        for k in range(1, m.n):
            if th[k] is None:
                continue
            x = th[k][0]
            if last is None or abs(x - last[2]) > 500:
                if last is not None:
                    print(f'Largest throw {last[0]:g}-{last[1]:g} ka at '
                          f'x = {last[2]:g} m')
                last = [m.time[k - 1], m.time[k], x]
            else:
                last[1] = m.time[k]
        if last is not None:
            print(f'Largest throw {last[0]:g}-{last[1]:g} ka at '
                  f'x = {last[2]:g} m')
    if 'EXHUMATION' in maps:
        e = maps['EXHUMATION'][-1]
        print(f'Exhumation: max {e.max():.1f} m, along the row max '
              f'{e[:, iy].max():.1f} m')
    if 'FAULT_BURIED' in maps:
        b = maps['FAULT_BURIED'][-1]
        print(f'Buried under thrust sheets: {b.sum() * cs * cs / 1e9:.3f} '
              f'km3, up to {b.max():.1f} m')
        for x0, x1 in strips(b[:, iy], cs):
            print(f'  x = {x0:g}-{x1:g} m along the row')
    if figure:
        try:
            plot(m, iy, maps, out)
            print(f'Wrote {out}.png')
        except ImportError:
            print('WARNING: matplotlib not found: no figure', file=sys.stderr)
    print('Done')
    return 0
