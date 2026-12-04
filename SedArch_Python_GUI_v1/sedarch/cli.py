"""SedArch command line program.

Usage: python -m sedarch input1.toml [input2.toml ...]
       python -m sedarch --keyword input1.toml [input2.toml ...]
Each input file is a separate run (see model/simulation.py). With --keyword
nothing runs: the keyword text each TOML file is turned into is printed to
stdout.
"""

from __future__ import annotations

import os
import sys
import time

from .io.cnum import fmt_g
from .io.toml_input import InputError, has_extension, toml_run_to_keywords
from .model.simulation import Simulation

VERSION = 'Rev. 1.0'


def _usage():
    e = sys.stderr
    print('No input file given', file=e)
    print('Usage: SedArch inputfile.toml', file=e)
    print('   OR: SedArch inputfile.toml > outputfile.grid', file=e)
    print('Note: In the second case, do not give output in your input file.',
          file=e)
    print('   OR: SedArch --keyword inputfile.toml', file=e)
    print('       (print the keywords the file is turned into; does not run)',
          file=e)


def _print_keywords(infile) -> bool:
    if not has_extension(infile, '.toml'):
        print(f"ERROR: Input file '{infile}' is not a .toml file",
              file=sys.stderr)
        return False
    parentstr = ''
    if os.environ.get('WSC_RP'):
        parentstr = os.path.realpath(os.path.dirname(infile) or '.')
    try:
        text = toml_run_to_keywords(infile, parentstr)
    except (InputError, OSError) as e:
        print(f'ERROR: {e}', file=sys.stderr)
        return False
    sys.stdout.write(f'! Keywords read from {infile}\n{text}')
    return True


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    print(f'Program SedArch, {VERSION} - NO WARRANTY', file=sys.stderr)
    begin = time.monotonic()
    if not argv:
        _usage()
        return -1
    keywords_only = any(a in ('--keyword', '--keywords') for a in argv)
    nfiles = sum(1 for a in argv if a and a[0] != '-')
    if keywords_only:
        if nfiles == 0:
            _usage()
            return -1
        for a in argv:
            if not a or a[0] == '-':
                continue
            if not _print_keywords(a):
                return -1
        return 0

    ok = True
    for infile in argv:
        if not infile:
            continue
        if infile[0] == '-':
            print(f"WARNING: Ignoring unknown option '{infile}'",
                  file=sys.stderr)
            continue
        print('\n' + '=' * 58, file=sys.stderr)
        print(f'Input file = {infile}', file=sys.stderr)
        sim = Simulation(infile)
        if not sim.run():
            return -1
        ok = sim.ok
    elapsed = time.monotonic() - begin
    print('\nRun completed ' + ('normally.' if ok else 'with errors.'),
          file=sys.stderr)
    print(f'Total elapsed time = {fmt_g(elapsed)} sec', file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
