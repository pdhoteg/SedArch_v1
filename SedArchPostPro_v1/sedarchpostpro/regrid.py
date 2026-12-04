"""regrid: regularize (rasterize) one property of a SedArch result into a
regular 3D grid of cells of a given thickness."""
from __future__ import annotations

import math
import sys

import numpy as np

from .gridio import (VERSION, SURFACE_KEYWORD, Reader, param_file_text,
                     REGRID, clear_file, is_gridb_path, write_volume,
                     append_text, fmt_stream, F32)
from . import _sedarch  # noqa: F401
from sedarch.io.grid_writer import text_volume, text_string

USAGE = """\
Regularizes (rasterizes) one property of a grid file
Usage: sedarchpostpro regrid filein fileparam fileout
filein is a grid file (usually the output of SedArch)
  containing the surfaces (BATHYMETRY, SURFACE_<time>) and one or more
  properties to be regularized, of the same dimensions as the surfaces
fileparam is a parameter file (.toml)
fileout is an output file (that will be overwritten)
Example parameter file : 
 property = "SED2"     # Name of property to regularize
 multiplicity = 1      # Multiplicity (integer) old cell side / new cell side
 horizontalize = false # Whether to horizontalize the base
 cell_thickness = 10   # Cell thickness (m)
 empty_value = -1      # Empty value
 headers = "gslib"     # plain (values only), grid or gslib (SGeMS)
"""

ONE = F32(1)


def _corners(pos, n):
    """Cell index and residual of positions along an axis of n nodes"""
    ic = np.floor(pos).astype(np.int64)
    d = (pos - ic.astype(F32)).astype(F32)
    lo, hi = ic < 0, ic > n - 2
    ic = np.where(lo, 0, np.where(hi, n - 2, ic))
    d = np.where(lo, F32(0), np.where(hi, ONE, d)).astype(F32)
    return ic, d


def values_in_cells(m, ic, dx, jc, dy):
    """Bilinear interpolation of grid m at every (x, y) pair (as
    valueInCell): result (len(x), len(y))"""
    i0, i1 = ic[:, None], ic[:, None] + 1
    j0, j1 = jc[None, :], jc[None, :] + 1
    z0, z1, z2, z3 = m[i0, j0], m[i1, j0], m[i1, j1], m[i0, j1]
    dx = dx[:, None]
    dy = dy[None, :]
    return ((z0 * (ONE - dx) + z1 * dx) * (ONE - dy) +
            (z3 * (ONE - dx) + z2 * dx) * dy).astype(F32)


def run(argv) -> int:
    print(f'Program: SedArchPostPro regrid, {VERSION} - NO WARRANTY')
    if len(argv) != 4:
        print(USAGE)
        return 0
    filein, filepar, fileout = argv[1], argv[2], argv[3]
    reader = Reader(filein)
    if not reader.ok:
        print(f"\nERROR: Input file not found: '{filein}'", file=sys.stderr)
        return -1
    ok, ptext = param_file_text(filepar, REGRID)
    readerp = Reader(filepar, ptext)
    if not ok:
        print(f"\nERROR: Parameter file not found: '{filepar}'",
              file=sys.stderr)
        return -1

    keyword = SURFACE_KEYWORD
    ok, tops = reader.read_volume(keyword)
    if not ok:
        print(f"ERROR: Unable to read '{keyword}'", file=sys.stderr)
        return -1
    if tops.size == 0:
        print(f"ERROR: '{keyword}' does not appear to have 3 regular "
              'dimensions ', file=sys.stderr)
        return -1
    nx, ny, nlay = tops.shape
    print(f'{keyword} dimensions = {nx} * {ny} * {nlay}')
    if nx < 2 or ny < 2:
        print(f"ERROR: '{keyword} needs at least 2 elements in each "
              'horizontal dimension', file=sys.stderr)
        return -1
    print('Tops have been read successfully.')
    tops = tops.copy()

    reader.reset()
    ok, tect = reader.read_volume('TECTONICS')
    if ok:
        tops += tect[:, :, tect.shape[2] - 1][:, :, None]
    else:
        print('No TECTONICS present, continuing', file=sys.stderr)

    readerp.reset()
    if not readerp.seek_keyword('PROPERTY'):
        print('ERROR: Unable to find PROP (name of property to regularize) '
              'in parameter file', file=sys.stderr)
        return -1
    strs = readerp.read_raw_strings()
    if not strs:
        print('ERROR: Unable to read PROPERTY (name of property to '
              'regularize) in parameter file', file=sys.stderr)
        return -1
    keyword = strs[0]

    reader.reset()
    ok, vals = reader.read_volume(keyword)
    if not ok:
        print(f"ERROR: '{keyword}' not found ", file=sys.stderr)
        return -1
    if vals.size == 0:
        print(f"Error: '{keyword}' does not appear to have 3 regular "
              'dimensions ', file=sys.stderr)
        return -1
    print(f'\n{keyword} dimensions = {vals.shape[0]} * {vals.shape[1]} * '
          f'{vals.shape[2]}')
    if vals.size != tops.size:
        print(f"Error: '{keyword} has different dimensions than the "
              'surfaces', file=sys.stderr)
        return -1

    def number(key, what, required=True):
        readerp.reset()
        ok, v = readerp.read_float(key)
        if not ok and required:
            print(f'ERROR: Unable to read {what} in parameter file',
                  file=sys.stderr)
        return ok, v

    ok, fmult = number('MULTIPLICITY', 'MULTIPLICITY')
    if not ok:
        return -1
    mult = int(fmult)
    nxo = (nx - 1) * mult + 1
    nyo = (ny - 1) * mult + 1
    print(f'\nNew number of nodes in x and y direction: {nxo} * {nyo}')

    topmin, topmax = tops.min(), tops.max()
    if topmax - topmin <= 0:
        print('Warning: There is no vertical thickness', file=sys.stderr)
    print(f'Minimum surface = {fmt_stream(topmin)}')
    print(f'Maximum surface = {fmt_stream(topmax)}')

    ok, fhor = number('HORIZONTALIZE', 'HORIZONTALIZE')
    if not ok:
        return -1
    baseh = fhor != 0
    print('Basement will ' + ('' if baseh else 'not ') + 'be horizontalized',
          file=sys.stderr)
    if baseh:
        basement = tops[:, :, 0].copy()
        for lay in range(1, nlay):
            tops[:, :, lay] -= basement
        tops[:, :, 0] = 0
        topmin, topmax = tops.min(), tops.max()
        if topmax - topmin <= 0:
            print('Warning: There is no vertical thickness', file=sys.stderr)
        print()
        print(f'Horizontalized minimum surface = {fmt_stream(topmin)}')
        print(f'Horizontalized maximum surface = {fmt_stream(topmax)}')

    ok, dz = number('CELLTHICK', 'CELLTHICK')
    if not ok:
        return -1
    print(f'Cell thickness = {fmt_stream(dz)}', file=sys.stderr)
    if dz <= 0:
        print('ERROR: Cell thickness must be > 0', file=sys.stderr)
        return -1
    rng = F32(topmax - topmin)
    if rng <= 0:
        rng = ONE
    q = float(F32(rng / dz))
    nzo = int(math.copysign(math.floor(abs(q) + 0.5), q))
    if nzo <= 0:
        nzo = 1
    print(f'\nNumber of output layers: {nzo}')

    ok, v = number('EMPTYVALUE', 'EMPTYVALUE', False)
    emptyval = v if ok else F32(-999)
    if not ok:
        print('WARNING: Unable to read EMPTYVALUE in parameter file; will '
              'use default', file=sys.stderr)
    print(f'Empty value = {fmt_stream(emptyval)}', file=sys.stderr)

    ok, fhead = number('HEADERS', 'HEADERS')
    if not ok:
        return -1
    head = int(fhead)
    names = {0: ' None (plain grid)', 1: ' grid (SedArchPostPro)',
             2: ' GsLib (SGems)'}
    if head not in names:
        print(f'Headers = {head}ERROR: Invalid HEADERS value; must be 0, 1 '
              'or 2', file=sys.stderr)
        return -1
    print(f'Headers = {head}{names[head]}', file=sys.stderr)

    # Regular volume: for every node, layers from the top down
    xs = (np.arange(nxo).astype(F32) / F32(mult)).astype(F32)
    ys = (np.arange(nyo).astype(F32) / F32(mult)).astype(F32)
    ic, dx = _corners(xs, nx)
    jc, dy = _corners(ys, ny)
    ztop = np.stack([values_in_cells(tops[:, :, k], ic, dx, jc, dy)
                     for k in range(nlay)], axis=2)
    zval = np.stack([values_in_cells(vals[:, :, k], ic, dx, jc, dy)
                     for k in range(nlay)], axis=2)
    reg = np.zeros((nxo, nyo, nzo), F32)
    itop = np.full((nxo, nyo), nlay, np.int64)
    ii, jj = np.indices((nxo, nyo))
    for iz in range(nzo - 1, -1, -1):
        zcenter = F32(topmin + F32(F32(F32(iz) + F32(0.5)) * dz))
        while True:
            k = np.maximum(itop - 1, 0)
            down = (itop > 0) & ~(zcenter > ztop[ii, jj, k])
            if not down.any():
                break
            itop = itop - down
        inside = itop < nlay
        reg[:, :, iz] = np.where(
            inside, zval[ii, jj, np.minimum(itop, nlay - 1)], emptyval)

    if is_gridb_path(fileout):
        if head != 1:
            print('ERROR: plain and gslib output are text files: use another '
                  'extension than .gridb', file=sys.stderr)
            return -1
        clear_file(fileout)
        if not write_volume(fileout, keyword, reg, False):
            print(f"ERROR: Unable to write output file : '{fileout}'",
                  file=sys.stderr)
            return -1
        return 0
    clear_file(fileout)
    if head == 0:
        text = text_volume('', reg)
    elif head == 1:
        text = text_volume(keyword, reg)
    else:
        text = text_string('', 'TITLE') + text_string('', '1') + \
            text_string('', keyword) + text_volume('', reg, True)
    try:
        append_text(fileout, text)
    except OSError:
        print(f"ERROR: Unable to open output file : '{fileout}'",
              file=sys.stderr)
        return -1
    print('DONE')
    return 0
