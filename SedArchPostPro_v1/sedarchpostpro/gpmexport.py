"""gpmexport: export a SedArch result as an HDF5 file in the GPM layout.

The result is read as the 3D viewer reads it and written by the same code as
File ▸ Export ▸ GPM HDF5 (model.exporters.export_gpm):
- TOP: row t holds the surfaces 0..t as eroded until t.
- SEDk, ERODABILITYk: column j (1..t) the layer deposited in step j; column 0
  the base. SedArch has no erodability: grids of 1, unless the result has
  ERODABILITYk maps.
- EROSION, SEALEVEL, DEPODEPTH, TOP_SLOPE_X/Y/MAG and the other maps of the
  result: one map per time step in column 0.
Each property has a table of references to its grids (REF_<i>_<name>), a
table of constants and the minimum and maximum of each time step. Nodes
without a value are written as -1e12. Set SOURCE_DATE_EPOCH for a file that
does not change from run to run (the date in HISTORY).
"""
from __future__ import annotations

import sys

from .gridio import VERSION
from .model.grid_parser import GridParser, GridParseError
from .model.exporters import export_gpm, ExportError

USAGE = """\
Export a SedArch result as an HDF5 file (GPM layout)
Usage: sedarchpostpro gpmexport sedarch_out.grid out.hdf5
  sedarch_out.grid is a SedArch result file (.grid or .gridb)
  out.hdf5 is the HDF5 output file (overwritten)"""


def run(argv) -> int:
    print(f'Program: SedArchPostPro gpmexport, {VERSION} - NO WARRANTY')
    if len(argv) != 3:
        print(USAGE)
        return 0
    fin, fout = argv[1], argv[2]
    try:
        m = GridParser(fin).parse()
    except (GridParseError, OSError) as e:
        print(f'ERROR: {e}', file=sys.stderr)
        return -1
    if m.nseq == 0:
        print(f"ERROR: '{fin}' has no time steps", file=sys.stderr)
        return -1
    ny, nx = m.time_steps[0].top.shape
    print(f'Read {fin}: {m.nseq} time steps, {nx} x {ny} nodes, '
          f'{m.n_seds} sediment types')
    try:
        export_gpm(m, fout)
    except (ExportError, OSError) as e:
        print(f'ERROR: {e}', file=sys.stderr)
        return -1
    print(f'Wrote {fout}')
    return 0


if __name__ == '__main__':
    sys.exit(run(sys.argv))
