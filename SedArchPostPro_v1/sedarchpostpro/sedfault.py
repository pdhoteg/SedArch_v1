"""sedfault: fault growth of a SedArch result: throw along each fault, its
rate through time and the growth strata on both sides (see strat_analysis)."""
from __future__ import annotations

import os
import sys

from .gridio import VERSION
from . import strat_analysis as sa
from .strat_model import load_model


def _usage():
    print('Throw, throw rate and growth strata along fault traces')
    print('Usage: sedarchpostpro sedfault sedarch_out.grid traces out '
          '[options]')
    print('  sedarch_out.grid is a SedArch output file')
    print('  traces: a run file (.toml, its [[fault]] traces) or a text '
          'file')
    print('    of x y rows (m from the grid origin), one fault per block of')
    print('    rows, blocks separated by blank lines')
    print('  out is the output name: out.png (figure), out_profiles.csv')
    print('    (each step and trace point) and out_summary.csv (each fault')
    print('    and step)')
    print('Options:')
    print('  --offset d     distance (m) of the measures on each side of the')
    print('                 trace (default two cells)')
    print('  --tectonics    throw from TECTONICS instead of FAULT_THROW')
    print('  --no-figure    tables only')


def run(argv) -> int:
    print(f'Program: SedArchPostPro sedfault, {VERSION} - NO WARRANTY')
    pos, offset, tect, figure = [], None, False, True
    i = 1
    try:
        while i < len(argv):
            a = argv[i]
            if a == '--offset':
                offset = float(argv[i + 1]); i += 2
            elif a == '--tectonics':
                tect = True; i += 1
            elif a == '--no-figure':
                figure = False; i += 1
            else:
                pos.append(a); i += 1
    except (ValueError, IndexError) as e:
        print(f'Invalid argument: {e}', file=sys.stderr)
        return -1
    if len(pos) != 3:
        _usage()
        return 0
    in_path, trace_path, out = pos
    if out.lower().endswith('.png'):
        out = out[:-4]
    if not os.path.exists(trace_path):
        print(f'Trace file not found: {trace_path}', file=sys.stderr)
        return -1
    try:
        traces = sa.read_traces(trace_path)
    except (OSError, ValueError, IndexError, KeyError) as e:
        print(f'ERROR: cannot read the traces in {trace_path}: {e}',
              file=sys.stderr)
        return -1
    if not traces or any(len(t) < 2 for t in traces):
        print(f'ERROR: no fault traces (of 2 points or more) in '
              f'{trace_path}', file=sys.stderr)
        return -1
    m = load_model(in_path)
    if isinstance(m, str):
        print(m, file=sys.stderr)
        return -1
    if m.throw is None and not tect:
        print('No FAULT_THROW in the result: throw from TECTONICS')
    profiles = [sa.fault_profiles(m, t, offset, tect) for t in traces]
    try:
        sa.write_faults(m, profiles, out)
    except OSError:
        print(f'Unable to open output file {out}_profiles.csv',
              file=sys.stderr)
        return -1
    print(f'Wrote {out}_profiles.csv and {out}_summary.csv')
    for j, p in enumerate(profiles):
        th = p['throw'][-1]
        th = th[th == th]
        print(f'Fault {j + 1}: length {p["s"][-1] / 1000:.2f} km, final '
              f'throw max {sa.num(float(th.max()) if th.size else None, 1)} m, '
              f'mean {sa.num(float(th.mean()) if th.size else None, 1)} m')
    if figure:
        try:
            sa.plot_faults(m, profiles, 'Fault growth', out + '.png')
            print(f'Wrote {out}.png')
        except ImportError:
            print('WARNING: matplotlib not found: no figure', file=sys.stderr)
    print('Done')
    return 0
