"""avgmaps: thickness-weighted vertical average of the properties of a
SedArch result over a range of layers."""
from __future__ import annotations

import sys

import numpy as np

from .gridio import VERSION, SURFACE_KEYWORD, Reader, write_grid, F32
from .result_model import find_thickness


def _usage():
    print('Average layers of a SedArch result file')
    print('Usage: sedarchpostpro avgmaps sedarch_out.grid layer.grid m n')
    print('  sedarch_out.grid is a SedArch output file')
    print('  layer.grid is the output file (need not exist)')
    print('  m and n are optional numbers of the bottom and top')
    print('  layers of the package to average (m <= n)')
    print('  The basement is 0 and is not included in the average')
    print('  If m and n are not provided, all layers are included')


def find_sums(fprop, layfm, layto, thick=None):
    """Vertical sum of layers layfm..layto (weighted by thick)"""
    nz = fprop.shape[2]
    s = np.zeros(fprop.shape[:2], F32)
    for iz in range(max(layfm, 0), min(layto, nz - 1) + 1):
        s += fprop[:, :, iz] if thick is None else \
            fprop[:, :, iz] * thick[:, :, iz]
    return s


def run(argv) -> int:
    print(f'Program: SedArchPostPro avgmaps, {VERSION} - NO WARRANTY')
    if len(argv) not in (3, 5):
        _usage()
        return 0
    in_path, out_path = argv[1], argv[2]
    layfm, layto = 1, 1000000
    if len(argv) == 5:
        try:
            layfm, layto = int(argv[3]), int(argv[4])
        except ValueError as e:
            print(f'Invalid argument: {e}', file=sys.stderr)
            return -1
    if layfm <= 0 or layto <= 0 or layfm > layto:
        print('ERROR: top layer must be greater than or equal\n'
              'to bottom layer and both must be > 0', file=sys.stderr)
    try:
        open(in_path, 'rb').close()
    except OSError:
        print(f'Input file not found: {in_path}', file=sys.stderr)
        return -1
    reader = Reader(in_path)
    if not reader.ok:
        print(f"ERROR: Input file not found: '{in_path}'", file=sys.stderr)
        return -1
    try:
        open(out_path, 'w').close()
    except OSError:
        print(f'Unable to open output file {out_path}', file=sys.stderr)
        return -1

    keywords, numtimes = reader.find_keywords()
    reader.reset()
    ok, top = reader.read_volume(SURFACE_KEYWORD)
    if not ok:
        print('ERROR: BATHYMETRY / SURFACE_<time> not found in file',
              file=sys.stderr)
        return -1
    nx, ny, nz = top.shape
    if SURFACE_KEYWORD not in keywords:
        print('ERROR: Surfaces not found in keywords', file=sys.stderr)
        return -1
    numtimestop = numtimes[keywords.index(SURFACE_KEYWORD)]

    if layto > nz - 1:
        layto = nz - 1
    if layfm > nz - 1:
        print(f'ERROR: Cannot process from layer {layfm}', file=sys.stderr)
        print(f'       because there are only {nz - 1} layers (not counting '
              'basement)', file=sys.stderr)
        return -1
    print(f'Processing from layer {layfm} to layer {layto}')

    print('Finding THICKNESS')
    thick = find_thickness(top)
    if thick is None:
        return -1
    thicktotal = find_sums(thick, layfm, layto)
    write_grid(out_path, 'THICKNESS', thicktotal)

    for key, n in zip(keywords, numtimes):
        if key in (SURFACE_KEYWORD, 'TECTONICS'):
            continue
        if n < 2 or n != numtimestop:
            continue
        reader.reset()
        ok, fprop = reader.read_volume(key)
        if fprop is None or fprop.shape != top.shape:
            continue
        print(f"Processing '{key}'")
        favg = find_sums(fprop, layfm, layto, thick)
        with np.errstate(divide='ignore', invalid='ignore'):
            favg = np.where(thicktotal <= F32(0.001), F32(0),
                            favg / thicktotal).astype(F32)
        write_grid(out_path, key + '_AVG', favg)
    print('Done')
    return 0
