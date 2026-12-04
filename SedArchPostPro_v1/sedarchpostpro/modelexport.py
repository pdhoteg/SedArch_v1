"""modelexport: export a SedArch result for ParaView (.pvd, .vts) or as
NetCDF (.nc)."""
from __future__ import annotations

import sys

from .gridio import VERSION
from .result_export import (read_result_steps, export_result, is_export_path,
                            ExportError)

USAGE = """\
Export a SedArch result for ParaView or as NetCDF
Usage: sedarchpostpro modelexport sedarch_out.grid out.pvd [out.vts out.nc ...] [--every n]
  sedarch_out.grid is a SedArch result file (.grid or .gridb),
  also the result of rockprops, crop, fitdepth or mcstats
  The output type is chosen by the extension:
  .pvd  ParaView time series: a 3D grid per time step (in the
        folder <name>_vts/) and a sea-level plane
  .vts  3D grid of the final state (VTK structured grid)
  .nc   NetCDF with all time steps (maps of each step, final
        horizons and thicknesses)
  --every n  with .pvd, write every n-th time step (the last one
        is always written)"""


def _stoi(s):
    s = s.lstrip()
    j = 0
    if j < len(s) and s[j] in '+-':
        j += 1
    k = j
    while k < len(s) and s[k].isdigit():
        k += 1
    if k == j:
        raise ValueError(s)
    return int(s[:k])


def run(argv) -> int:
    print(f'Program: SedArchPostPro modelexport, {VERSION} - NO WARRANTY')
    files = []
    every = 1
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == '--every':
            if i + 1 >= len(argv):
                print('ERROR: --every needs a number', file=sys.stderr)
                return -1
            i += 1
            try:
                every = _stoi(argv[i])
            except ValueError:
                every = 0
            if every < 1:
                print('ERROR: --every needs a number >= 1', file=sys.stderr)
                return -1
        elif a.startswith('-'):
            print(f"ERROR: unknown option '{a}'", file=sys.stderr)
            return -1
        else:
            files.append(a)
        i += 1
    if len(files) < 2:
        print(USAGE)
        return 0
    for f in files[1:]:
        if not is_export_path(f):
            print(f"ERROR: output file '{f}' must end in .pvd, .vts or .nc",
                  file=sys.stderr)
            return -1
    try:
        res = read_result_steps(files[0])
        print(f'Read {files[0]}: {len(res.time)} time steps, {res.nx} x '
              f'{res.ny} nodes, {len(res.names)} maps per step')
        for f in files[1:]:
            export_result(res, f, every)
            print(f'Wrote {f}')
    except ExportError as e:
        print(f'ERROR: {e}', file=sys.stderr)
        return -1
    return 0
