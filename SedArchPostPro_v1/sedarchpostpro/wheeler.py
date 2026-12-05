"""wheeler: Wheeler diagram and systems tracts of a SedArch result along a
section (see strat_analysis)."""
from __future__ import annotations

import sys

from .gridio import VERSION
from . import strat_analysis as sa
from .strat_model import load_model


def _usage():
    print('Wheeler diagram and systems tracts along a section')
    print('Usage: sedarchpostpro wheeler sedarch_out.grid out [x0 y0 x1 y1] '
          '[options]')
    print('  sedarch_out.grid is a SedArch output file')
    print('  out is the output name: out.png (figure), out_tracts.csv')
    print('    (each step: shoreline, relative sea-level change, systems')
    print('    tract, key surface) and out_cells.csv (each step and point)')
    print('  x0 y0 x1 y1: ends of the section in m from the grid origin')
    print('    (default: west to east through the middle)')
    print('Options:')
    print('  --min-thickness t  thinner changes are a hiatus (m, default '
          '0.01)')
    print('  --smooth n         running mean of the shoreline over n steps')
    print('  --no-figure        tables only')


def run(argv) -> int:
    print(f'Program: SedArchPostPro wheeler, {VERSION} - NO WARRANTY')
    pos, thick, smooth, figure = [], 0.01, 1, True
    i = 1
    try:
        while i < len(argv):
            a = argv[i]
            if a == '--min-thickness':
                thick = float(argv[i + 1]); i += 2
            elif a == '--smooth':
                smooth = int(argv[i + 1]); i += 2
            elif a == '--no-figure':
                figure = False; i += 1
            else:
                pos.append(a); i += 1
        if len(pos) not in (2, 6):
            _usage()
            return 0
        sec = [float(v) for v in pos[2:]]
    except (ValueError, IndexError) as e:
        print(f'Invalid argument: {e}', file=sys.stderr)
        return -1
    in_path, out = pos[0], pos[1]
    if out.lower().endswith('.png'):
        out = out[:-4]
    m = load_model(in_path)
    if isinstance(m, str):
        print(m, file=sys.stderr)
        return -1
    s = sa.Section(m, *sec) if sec else sa.Section(m)
    print(f'Section from ({s.ends[0]:g}, {s.ends[1]:g}) to ({s.ends[2]:g}, '
          f'{s.ends[3]:g}) m, {len(s.dist)} points; land at the '
          f'{"end" if s.reversed else "start"}')
    cls, net, kept, dom = sa.wheeler(m, s, thick)
    st = sa.systems_tracts(m, s, smooth)
    try:
        sa.write_wheeler(m, s, cls, net, kept, dom, st, out)
    except OSError:
        print(f'Unable to open output file {out}_tracts.csv', file=sys.stderr)
        return -1
    print(f'Wrote {out}_tracts.csv and {out}_cells.csv')
    print('Steps per tract: ' + ', '.join(
        f'{t} {st["tract"].count(t)}' for t in sa.TRACTS))
    for k in range(1, m.n):
        if st['surface'][k]:
            print(f'  {st["surface"][k]} at {m.time[k - 1]:g} ka')
    if figure:
        try:
            sa.plot_wheeler(m, s, cls, st, 'Wheeler diagram and systems '
                            'tracts', out + '.png')
            print(f'Wrote {out}.png')
        except ImportError:
            print('WARNING: matplotlib not found: no figure', file=sys.stderr)
    print('Done')
    return 0
