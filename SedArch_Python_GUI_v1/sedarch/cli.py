"""SedArch command line program.

Usage: python -m sedarch run1.toml [run2.toml ...]
Each run file is a separate run (see model/simulation.py).
"""

from __future__ import annotations

import sys
import time

from .io.numbers import format_g
from .model.simulation import Simulation

VERSION = 'Rev. 1.0'


def _usage():
    e = sys.stderr
    print('No run file given', file=e)
    print('Usage: SedArch run.toml', file=e)
    print('   OR: SedArch run.toml > result.grid', file=e)
    print('Note: In the second case, do not give output in the run file.',
          file=e)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    print(f'Program SedArch, {VERSION} - NO WARRANTY', file=sys.stderr)
    begin = time.monotonic()
    if not argv:
        _usage()
        return -1
    ok = True
    for infile in argv:
        if not infile:
            continue
        if infile[0] == '-':
            print(f"WARNING: Ignoring unknown option '{infile}'",
                  file=sys.stderr)
            continue
        print('\n' + '=' * 58, file=sys.stderr)
        print(f'Run file = {infile}', file=sys.stderr)
        sim = Simulation(infile)
        if not sim.run():
            return -1
        ok = sim.ok
    elapsed = time.monotonic() - begin
    print('\nRun completed ' + ('normally.' if ok else 'with errors.'),
          file=sys.stderr)
    print(f'Total elapsed time = {format_g(elapsed)} sec', file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
