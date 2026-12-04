"""fitdepth: fit the thickness and depth of a SedArch result to a present-day
top, base or isopach (two of the three), optionally adding an overburden."""
from __future__ import annotations

import math
import sys

import numpy as np

from .gridio import (VERSION, SURFACE_KEYWORD, BATHYMETRY_NAME, Reader,
                     param_file_text, FITDEPTH, clear_file, write_strings,
                     write_float, write_grid, surface_name, F32)

USAGE = """\
fitdepth adjusts the thickness and vertical position of a
SedArch output model to fit a given top, base, or isopach
(any two of these three surfaces should be provided)
Usage: sedarchpostpro fitdepth sedarch_out.grid parmfile1.toml (parmfile2.toml) result.grid
where:
  sedarch_out.grid is the SedArch result file
  parmfile1.toml is a parameter file containing one or both required surfaces
  (parmfile2.toml) is an optional parameter file containing the second required surface
  result.grid is the result file containing the corrected SedArch model
Notes: The surfaces are given in the parameter file as .grid files:
  present_top = "top.grid", present_base = ..., present_isopach = ...
Additionally, the parameter file may contain overburden
 information as one of 2 numbers: overburden_top or overburden_thickness"""


def get_stats(m):
    """(mean, stdv) of the values of a grid"""
    m = np.asarray(m, F32)
    s = float(np.sum(m.ravel(order='F').astype(np.float64)))
    sq = float(np.sum((m * m).ravel(order='F').astype(np.float64)))
    n = m.size
    mean = F32(s / n)
    with np.errstate(invalid='ignore'):
        stdv = F32(math.sqrt(max((sq - s * s / n) / (n - 1), 0.0))
                   if (sq - s * s / n) / (n - 1) >= 0 else math.nan)
    return mean, stdv


def run(argv) -> int:
    print(f'Program: SedArchPostPro fitdepth, {VERSION} - NO WARRANTY')
    if len(argv) not in (4, 5):
        print(USAGE)
        return 0
    in_path, out_path = argv[1], argv[-1]
    par1 = argv[2]
    par2 = argv[3] if len(argv) == 5 else ''

    reader = Reader(in_path)
    if not reader.ok:
        print(f"ERROR: Input file not found: '{in_path}'", file=sys.stderr)
        return -1
    ok, p1text = param_file_text(par1, FITDEPTH)
    par1reader = Reader(par1, p1text)
    if not ok:
        print(f"ERROR: Parameter file 1: '{par1}' not found or unable to "
              'open', file=sys.stderr)
        return -1
    ok2, p2text = param_file_text(par2, FITDEPTH)
    par2reader = Reader(par2, p2text)
    if not ok2:
        if not par2:
            print('Parameter file 2 not given', file=sys.stderr)
        else:
            print(f"ERROR: Parameter file 2: '{par2}' not found or unable "
                  'to open', file=sys.stderr)
            return -1

    print('Reading surfaces')
    ok, top = reader.read_volume(SURFACE_KEYWORD)
    if not ok:
        print('ERROR: BATHYMETRY / SURFACE_<time> not found', file=sys.stderr)
        return -1
    top = top.copy()
    nx, ny, nz = top.shape

    print('Reading TECTONICS, if present')
    reader.reset()
    ok, tect = reader.read_volume('TECTONICS')
    if not ok:
        print('  Not using TECTONICS')
    else:
        print('  Applying TECTONICS')
        top += tect

    # Old base (limited by a value of the surfaces: element ilay in
    # column-major memory order) and old isopach
    flat = top.ravel(order='F')
    oldbase = top[:, :, 0].copy()
    for ilay in range(1, nz):
        oldbase = np.minimum(oldbase, flat[ilay])
    oldisop = top[:, :, nz - 1] - oldbase
    oldisop = np.maximum(oldisop, F32(0))

    print('Reading surfaces')
    par1reader.reset()
    okptop, ptop = par1reader.read_grid('PRESENT_TOP')
    par1reader.reset()
    okpbase, pbase = par1reader.read_grid('PRESENT_BASE')
    par1reader.reset()
    okisop, isop = par1reader.read_grid('PRESENT_ISOPACH')
    if ok2:
        if not okptop:
            par2reader.reset()
            okptop, ptop = par2reader.read_grid('PRESENT_TOP')
        if not okpbase:
            par2reader.reset()
            okpbase, pbase = par2reader.read_grid('PRESENT_BASE')
        if not okisop:
            par2reader.reset()
            okisop, isop = par2reader.read_grid('PRESENT_ISOPACH')
        if okptop:
            print('Found PRESENT_TOP')
        if okpbase:
            print('Found PRESENT_BASE')
        if okisop:
            print('Found ISOPACH')
    if not okptop and not okpbase and not okisop:
        print('ERROR: No PRESENT_TOP, PRESENT_BASE, or ISOPACH found',
              file=sys.stderr)
        return -1
    if okptop and okpbase and okisop:
        print('ERROR: Redundant information: All 3 of\n'
              '  PRESENT_TOP, PRESENT_BASE, and ISOPACH were given.\n'
              '  Only 2 of these must be given', file=sys.stderr)
        return -1

    if not (okpbase and okisop):
        if okptop and okisop:
            pbase = ptop - isop
        elif okptop and okpbase:
            isop = ptop.copy()
            pbase = pbase - isop
        elif okptop:
            isop = oldisop.copy()
            pbase = ptop - oldisop
        elif okisop:
            pbase = oldbase.copy()

    par1reader.reset()
    okovbd_level, ovbd_level = par1reader.read_float('OVBD_TOP')
    par1reader.reset()
    okovbd_thick, ovbd_thick = par1reader.read_float('OVBD_THICK')
    if okovbd_level and okovbd_thick:
        print('ERROR: Redundant information:\n'
              '  Both OVBD_TOP and OVBD_THICK were given.\n'
              '  At most 1 of these must be given', file=sys.stderr)
        return -1

    clear_file(out_path)
    ilay = 0
    nsed = 0
    curtime = F32(0)
    reader.reset()
    while True:
        kv = reader.read_next_key_val()
        if kv is None:
            break
        keyword, model, svals = kv
        if svals:
            write_strings(out_path, keyword, svals)
        elif model and model[0].size:
            if keyword == 'TECTONICS':
                continue
            if keyword in ('SEALEVEL', 'TIME'):
                if keyword == 'TIME':
                    curtime = model[0][0, 0, 0]
                write_float(out_path, keyword, 0)
            elif keyword == SURFACE_KEYWORD:
                if ilay == 0:
                    write_grid(out_path, BATHYMETRY_NAME, pbase)
                if ilay > 0:
                    frac = F32(F32(ilay) / F32(nz - 1))
                    t = top[:, :, ilay]
                    t = ((pbase + t) - oldbase) + (isop - oldisop) * frac
                    top[:, :, ilay] = t
                    write_grid(out_path, surface_name(curtime), t)
                ilay += 1
            else:
                if keyword[:3] == 'SED' and len(keyword) > 3 and \
                        keyword[3].isdigit():
                    digits = ''
                    for c in keyword[3:]:
                        if not c.isdigit():
                            break
                        digits += c
                    nsed = max(nsed, int(digits))
                write_grid(out_path, keyword, model[0][:, :, 0])

    if okovbd_level or okovbd_thick:
        finaltop = top[:, :, nz - 1].copy()
        if okovbd_thick:
            finaltop += ovbd_thick
        else:
            finaltop = np.full((nx, ny), ovbd_level, F32)
        write_grid(out_path, surface_name(F32(0)), finaltop)
        with np.errstate(divide='ignore'):
            fill = F32(F32(1) / F32(nsed))
        finaltop = np.full((nx, ny), fill, F32)
        for i in range(nsed):
            write_grid(out_path, 'SED' + str(i + 1), finaltop)

    meaniso, _ = get_stats(isop)
    meandif, stdvdif = get_stats(isop - oldisop)
    print(f' Mean thickness error = '
          f'{_g(float(meandif) / float(meaniso) * 100.0)} %')
    print('   (if positive: model exceeds target')
    print('    if negative: model does not reach target)')
    print(f' Mean shape error = {_g(float(stdvdif) / float(meaniso) * 100.0)}'
          ' %')
    print('   (always positive: root mean square of thickness')
    print('    differences relative to target thickness)')
    return 0


def _g(v):
    s = '%g' % v
    return s
