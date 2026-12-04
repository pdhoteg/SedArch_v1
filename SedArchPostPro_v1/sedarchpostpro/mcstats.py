"""mcstats: mean and standard deviation of every property of several
SedArch results (Monte Carlo realizations)."""
from __future__ import annotations

import os
import sys

from .gridio import VERSION, Reader, clear_file
from .result_model import ResultModel


def _usage():
    print('Generate mean and standard deviation for all properties')
    print('  of multiple SedArch output models')
    print('Usage: sedarchpostpro mcstats stats_out.grid sedarch_out*.grid')
    print('  sedstats_out.grid is the output file containing statistics')
    print('  sedarch_out*.grid is one or more SedArch result files')
    print('If the output file already exist, the SedArch result file(s) '
          'will be merged into it')


def run(argv) -> int:
    print(f'Program: SedArchPostPro mcstats, {VERSION} - NO WARRANTY')
    if len(argv) < 3:
        _usage()
        return 0
    out_path = argv[1]
    for in_path in argv[2:]:
        if not in_path or in_path[0] == '-':
            print(f'ERROR: Invalid input file name: {in_path}',
                  file=sys.stderr)
            return -1
        if in_path == out_path or \
                os.path.realpath(in_path) == os.path.realpath(out_path):
            print(f'ERROR: Input file name: {in_path}', file=sys.stderr)
            print(f'       cannot be the same as output file name: '
                  f'{out_path}', file=sys.stderr)
            return -1
        print(f'Input file = {in_path}')
        isoutnew = not os.path.isfile(out_path)

        reader = Reader(in_path)
        if not reader.ok:
            print(f"ERROR: Input file not found: '{in_path}'",
                  file=sys.stderr)
            return -1
        stats_in = ResultModel()
        stats_in.read_all(reader)
        if stats_in.n_realizations == 0:
            stats_in.reset_stdv_to_0()

        if isoutnew:
            stats_in.write_all(out_path, False)
            continue

        stats_out = ResultModel()
        readerout = Reader(out_path)
        if not readerout.ok:
            print('Unable to open stats file', file=sys.stderr)
        stats_out.read_all(readerout)
        if stats_out.n_realizations == 0:
            print(f'WARNING: file {out_path} does not contain a valid entry '
                  'for N_REALIZATIONS', file=sys.stderr)
            print('         Assuming 1 realization', file=sys.stderr)
            stats_out.reset_stdv_to_0()
        print(f'Previous number of realizations = '
              f'{stats_out.n_realizations}')
        print(f'Added number of realizations = {stats_in.n_realizations}')
        if not stats_out.combine_with(stats_in):
            print('ERROR: Unable to merge files, possible dimensional '
                  'inconsistency', file=sys.stderr)
            return -1
        clear_file(out_path)
        stats_out.write_all(out_path)
    print('Done')
    return 0
