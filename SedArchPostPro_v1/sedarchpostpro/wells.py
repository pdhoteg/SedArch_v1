"""wells: extract virtual vertical wells from a SedArch result (usually
after fitdepth) into one scattered-data (.xyz) file."""
from __future__ import annotations

import math
import sys

import numpy as np

from .gridio import (VERSION, SURFACE_KEYWORD, Reader, param_file_text,
                     WELLS, clear_file, append_text, fmt_stream, F32)
from .result_model import untransform_xy, append_header_3d

USAGE = """\
The wells tool extracts virtual wells from a SedArch result file
For results corrected to present day, the file should have
 been processed by fitdepth.
 Grid parameters should have been provided in the input file
Usage: sedarchpostpro wells sedarch_out.grid wells.toml result.xyz
where:
  sedarch_out.grid is the SedArch result file (after processing by fitdepth)
  wells.toml is a parameter file (TOML) containing xy well locations as follows:
    wells = [[x1, y1], [x2, y2], ...]  (X and Y world coordinates)
  result.xyz is the output file containing X Y Z coordinates and values in columns
  Results for all wells will be in a single file
  For results in separate files, perform separate runs
  with a single well in each run"""


def _round(v):
    """round() of C: halves away from zero"""
    a = abs(float(v))
    r = math.floor(a)
    if a - r >= 0.5:
        r += 1
    return F32(math.copysign(r, float(v)))


def run(argv) -> int:
    print(f'Program: SedArchPostPro wells, {VERSION} - NO WARRANTY')
    if len(argv) != 4:
        print(USAGE)
        return 0
    in_path, parm_path, out_path = argv[1], argv[2], argv[3]

    reader = Reader(in_path)
    if not reader.ok:
        print(f"ERROR: Input file not found: '{in_path}'", file=sys.stderr)
        return -1
    okp, ptext = param_file_text(parm_path, WELLS)
    par1reader = Reader(parm_path, ptext)
    if not okp:
        if not parm_path:
            print('Parameter file not given', file=sys.stderr)
        else:
            print(f"ERROR: Parameter file 1: '{parm_path}' not found or "
                  'unable to open', file=sys.stderr)
            return -1

    geo = {'CELLSIDE': F32(1), 'XORIGIN': F32(0), 'YORIGIN': F32(0),
           'ROTATION': F32(0)}
    for k in geo:
        reader.reset()
        ok, v = reader.read_float(k)
        if ok:
            geo[k] = v
    cellside, xorigin = geo['CELLSIDE'], geo['XORIGIN']
    yorigin, rotation = geo['YORIGIN'], geo['ROTATION']
    xywells = np.zeros((0, 0), F32)
    if okp:
        ok, v = par1reader.read_grid('XYWELLS')
        if v is not None:
            xywells = v
    nxw, numwells = xywells.shape
    if nxw != 2:
        print('ERROR: XYWELLS does not have two columns', file=sys.stderr)
        return -1
    if cellside <= 0:
        print('ERROR: cellside must be > 0', file=sys.stderr)
        return -1
    print('Grid parameters:')
    for k in geo:
        print(f'  {k} = {fmt_stream(geo[k])}')

    print('Reading surfaces')
    reader.reset()
    ok, top = reader.read_volume(SURFACE_KEYWORD)
    if not ok:
        print('ERROR: BATHYMETRY / SURFACE_<time> not found')
        return -1
    top = top.copy()
    nxtop, nytop, nztop = top.shape
    if nxtop < 2 or nytop < 2 or nztop < 2:
        print('ERROR: Surfaces have insufficient dimensions', file=sys.stderr)
        return -1

    print('Reading TECTONICS, if present')
    reader.reset()
    ok, tect = reader.read_volume('TECTONICS')
    if not ok:
        print('  Not using TECTONICS')
    else:
        if tect.shape != top.shape:
            print('ERROR: TECTONICS dimensions do not match the surfaces',
                  file=sys.stderr)
            return -1
        print('  Applying TECTONICS')
        top += tect

    # Nearest node of each well
    uxy = xywells.copy()
    untransform_xy(cellside, xorigin, yorigin, rotation, uxy)
    cols = []
    for iw in range(numwells - 1, -1, -1):
        ix, iy = _round(uxy[0, iw]), _round(uxy[1, iw])
        if ix < 0 or ix > nxtop - 1 or iy < 0 or iy > nytop - 1:
            print(f'WARNING: Well {iw + 1} is out of bounds: removing',
                  file=sys.stderr)
            continue
        cols.append((iw, int(ix), int(iy)))
    cols.reverse()
    if not cols:
        print('ERROR: No wells to process', file=sys.stderr)
        return -1
    ixy = [(ix, iy) for _, ix, iy in cols]

    # Property values of the wells: [well][layer][property]
    vals = [[] for _ in range(numwells)]
    names = []
    nx = ny = nz = 0
    ilay = numprops = iprop = 0
    reader.reset()
    while True:
        kv = reader.read_next_key_val()
        if kv is None:
            break
        keyword, model, svals = kv
        if svals or not model or not model[0].size:
            continue
        if keyword == 'TECTONICS':
            continue
        if keyword == SURFACE_KEYWORD:
            for w in vals:
                w.append([F32(0)] * numprops)
            ilay += 1
            iprop = 0
            continue
        nx, ny, nz = model[0].shape
        if nx != nxtop or ny != nytop:
            continue
        if ilay == 1:
            for w in vals:
                for lay in w:
                    lay.append(F32(0))
            names.append(keyword)
            numprops += 1
        jprop = iprop
        if jprop >= numprops or names[jprop] != keyword:
            jprop = names.index(keyword) if keyword in names else -1
            if jprop < 0:
                continue
        for iw in range(len(ixy)):
            ix, iy = ixy[iw]
            vals[iw][ilay - 1][jprop] = model[0][ix, iy, 0]
        iprop = jprop + 1

    clear_file(out_path)
    append_header_3d(out_path, names, nx, ny, nz, F32(0), F32(1), F32(0),
                     F32(1), F32(0), F32(1), False)
    out = []
    for iw in range(len(vals)):
        if iw >= len(ixy):
            break
        x, y = xywells[0, iw], xywells[1, iw]
        ix, iy = ixy[iw]
        for il in range(len(vals[iw])):
            z = top[ix, iy, il]
            line = ' %9.1f%9s%.1f %9.3f' % (x, ' ', y, z)
            line += ''.join(' %9.3f' % v for v in vals[iw][il])
            out.append(line + '\n')
        out.append('\n')
    append_text(out_path, ''.join(out))
    print('Done')
    return 0
