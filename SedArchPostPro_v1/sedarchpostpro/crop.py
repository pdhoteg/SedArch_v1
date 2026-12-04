"""crop: extract the final model of a SedArch result, cut to an x/y window
(and optionally a range of layers)."""
from __future__ import annotations

import sys

from .gridio import (VERSION, SURFACE_KEYWORD, Reader, clear_file,
                     write_strings, write_string, write_vec, write_grid,
                     layer_surface_name, F32)

BIG = 10000000


def _usage():
    print('crop extracts the final model from a SedArch result file')
    print('Usage: sedarchpostpro crop sedarch_out.grid sedarch_out_ex.grid'
          ' xmin xmax ymin ymax')
    print('where:')
    print('  sedarch_out.grid is the SedArch result file')
    print('  sedarch_out_ex.grid is the extracted result file')
    print("  'xmin, xmax, ymin, ymax' are optional limits ")
    print('  (in cell units starting at 0) of a rectangular area to extract')
    print('  If no limits are given, the extracted model will be the same '
          'size as the original,\n  but the file will be reduced by showing '
          'only last state after tectonics')
    print('Two additional parameters may be given: zmin, zmax')
    print('  to extract only selected layers')


def run(argv) -> int:
    print(f'Program: SedArchPostPro crop, {VERSION} - NO WARRANTY')
    if len(argv) not in (3, 7, 9):
        _usage()
        return 0
    in_path, out_path = argv[1], argv[2]
    ixfm = iyfm = izfm = 0
    ixto = iyto = izto = BIG
    if len(argv) >= 7:
        try:
            ixfm, ixto, iyfm, iyto = (int(a) for a in argv[3:7])
            if len(argv) == 9:
                izfm, izto = int(argv[7]), int(argv[8])
        except ValueError:
            print('Error: Invalid numerical argument or arguments out of '
                  'order', file=sys.stderr)
            return -1

    reader = Reader(in_path)
    if not reader.ok:
        print(f'Input file not found: {in_path}', file=sys.stderr)
        return -1

    print('Reading surfaces')
    reader.reset()
    ok, top = reader.read_volume(SURFACE_KEYWORD)
    if not ok:
        print('ERROR: BATHYMETRY / SURFACE_<time> not found')
        return -1
    nxtop, nytop, nztop = top.shape
    ixfm, iyfm, izfm = max(0, ixfm), max(0, iyfm), max(0, izfm)
    ixto = min(nxtop - 1, ixto)
    iyto = min(nytop - 1, iyto)
    izto = min(nztop - 1, izto)
    print('Limits:')
    print(f'  X from {ixfm} to {ixto}')
    print(f'  Y from {iyfm} to {iyto}')
    print(f'  Z from {izfm} to {izto}')
    if ixfm > ixto or iyfm > iyto or izfm > izto:
        print('ERROR: Invalid limits', file=sys.stderr)
        return -1
    if ixto - ixfm < 1 or iyto - iyfm < 1 or izto - izfm < 1:
        print('ERROR: Need at least a range of 2 elements along each axis',
              file=sys.stderr)
        return -1
    nznew = izto - izfm + 1

    top = top[ixfm:ixto + 1, iyfm:iyto + 1, izfm:izto + 1].copy()

    print('Reading TECTONICS')
    reader.reset()
    ok, tect = reader.read_volume('TECTONICS')
    if not ok:
        print("'TECTONICS' not found, continuing")
    else:
        tect = tect[ixfm:ixto + 1, iyfm:iyto + 1, izfm:izto + 1]
        last = tect[:, :, tect.shape[2] - 1]
        for iz in range(nznew):
            top[:, :, iz] += last

    # Copy the keywords, cutting the maps of the size of the surfaces
    reader.reset()
    clear_file(out_path)
    itime = isealevel = itop = 0
    curtime = F32(0)
    while True:
        kv = reader.read_next_key_val()
        if kv is None:
            break
        keyword, model, svals = kv
        if svals and keyword == 'TITLE':
            write_string(out_path, keyword, svals[0])
            continue
        if keyword == 'TIME':
            itime += 1
        if keyword == 'SEALEVEL':
            isealevel += 1
        if keyword == SURFACE_KEYWORD:
            itop += 1
        if itime < izfm or isealevel < izfm or itop < izfm:
            continue  # Out of range layer
        if itime > izto or isealevel > izto or itop > izto:
            break  # Out of range layer
        if svals:
            write_strings(out_path, keyword, svals)
            continue
        if not model:
            continue
        if model[0].size:
            if keyword == 'TECTONICS':
                continue  # The surfaces include the tectonics
            if keyword in ('SEALEVEL', 'TIME'):
                towrite = model[0][:, 0, 0]
                if keyword == 'TIME':
                    curtime = towrite[0]
                write_vec(out_path, keyword, towrite)
                continue
            if keyword == SURFACE_KEYWORD:
                write_grid(out_path,
                           layer_surface_name(itop - 1 - izfm, curtime),
                           top[:, :, itop - 1])
                continue
        nx, ny = model[0].shape[0], model[0].shape[1]
        lay = model[0][:, :, 0]
        if nx != nxtop or ny != nytop:
            write_grid(out_path, keyword, lay)
        else:
            write_grid(out_path, keyword, lay[ixfm:ixto + 1, iyfm:iyto + 1])
    print('Done')
    return 0
