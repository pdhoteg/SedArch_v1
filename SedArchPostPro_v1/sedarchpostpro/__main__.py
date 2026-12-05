"""SedArchPostPro: one program for all tools.
Usage: python -m sedarchpostpro <tool> [arguments]"""
from __future__ import annotations

import importlib
import sys

from .gridio import VERSION

TOOLS = [
    ('avgmaps', 'Vertical average of the properties over a range of layers'),
    ('crop', 'Extract the final model of a result, cut to an x/y window'),
    ('fitdepth', 'Fit the thickness and depth of a result to a top, base or '
     'isopach'),
    ('gpmexport', 'Write a result as GPM HDF5'),
    ('mcstats', 'Mean and standard deviation of several results (Monte '
     'Carlo runs)'),
    ('modelexport', 'Export a result for ParaView (.pvd, .vts) or as NetCDF '
     '(.nc)'),
    ('regrid', 'Regularize (rasterize) one property of a grid file'),
    ('rockprops', 'Thickness, depth of deposition, burial, porosity and '
     'other rock properties'),
    ('sedfault', 'Fault throw, throw rate and growth strata along fault '
     'traces'),
    ('structure', 'Folds, thrusts and erosion along a west-east row'),
    ('wells', 'Extract virtual vertical wells from a result'),
    ('wheeler', 'Wheeler diagram and systems tracts along a section'),
]


def tools_text():
    s = (f'SedArchPostPro {VERSION}: post-processing tools for SedArch results\n'
         'Usage: sedarchpostpro <tool> [arguments]\n'
         "       sedarchpostpro <tool>   (prints the tool's usage)\n\nTools:\n")
    for name, summary in TOOLS:
        s += '  ' + name.ljust(13) + summary + '\n'
    return s


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ('help', '-h', '--help'):
        sys.stdout.write(tools_text())
        return 1 if not argv else 0
    for name, _ in TOOLS:
        if argv[0] == name:
            mod = importlib.import_module('.' + name, __package__)
            rc = mod.run(argv)
            sys.stdout.flush()
            return rc & 0xFF if rc < 0 else rc
    sys.stderr.write(f"ERROR: Unknown tool '{argv[0]}'\n\n" + tools_text())
    return 1


if __name__ == '__main__':
    sys.exit(main())
