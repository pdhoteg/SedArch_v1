"""A SedArch result as a strat_analysis.Model (for wheeler, sedfault and
structure), and the step maps of a result by name (load_maps)."""
from __future__ import annotations

import numpy as np

from .gridio import Reader, SURFACE_KEYWORD
from .strat_analysis import Model


def load_model(path):
    """Model of a result, or an error message (str)"""
    reader = Reader(path)
    if not reader.ok:
        return f"ERROR: Input file not found: '{path}'"
    keywords, _ = reader.find_keywords()

    def vol(key):
        if key not in keywords:
            return None
        reader.reset()
        ok, v = reader.read_volume(key)
        return np.transpose(v, (2, 0, 1)) if ok and v is not None else None

    def vec(key):
        if key not in keywords:
            return None
        reader.reset()
        return reader.read_vec(key)[1]

    top = vol(SURFACE_KEYWORD)
    if top is None:
        return 'ERROR: BATHYMETRY / SURFACE_<time> not found in file'
    n = top.shape[0]
    cellside = 100.0
    if 'CELLSIDE' in keywords:
        reader.reset()
        ok, v = reader.read_float('CELLSIDE')
        if ok:
            cellside = float(v)
    time = vec('TIME')
    sea = vec('SEALEVEL')
    if time is None or len(time) != n:
        return 'ERROR: TIME of every step not found in file'
    if sea is None or len(sea) != n:
        sea = np.zeros(n)
    diam = vec('SED_DIAMETERS')
    diam = [] if diam is None else list(np.atleast_1d(diam))
    sed = []
    for i in range(len(diam)):
        v = vol('SED' + str(i + 1))
        if v is None or v.shape != top.shape:
            break
        sed.append(v)
    frac = np.stack(sed, axis=1) if sed else None

    def same(v):
        return v if v is not None and v.shape == top.shape else None

    # Lateral motion of faults: the deposit of step k at a node was
    # written at the node it came from (HORIZON_DX, HORIZON_DY, m)
    dx, dy = same(vol('HORIZON_DX')), same(vol('HORIZON_DY'))
    if frac is not None and dx is not None and dy is not None:
        nx, ny = top.shape[1:]
        ix, iy = np.meshgrid(np.arange(nx), np.arange(ny), indexing='ij')
        for k in range(n):
            sx = np.clip(ix - np.floor(dx[k] / cellside + 0.5).astype(int),
                         0, nx - 1)
            sy = np.clip(iy - np.floor(dy[k] / cellside + 0.5).astype(int),
                         0, ny - 1)
            frac[k] = frac[k][:, sx, sy]

    return Model(cellside, time, sea, top, tect=same(vol('TECTONICS')),
                 throw=same(vol('FAULT_THROW')),
                 frac=frac, shift=same(vol('HORIZON_SHIFT')),
                 diameters=diam[:len(sed)])


def load_maps(path, names):
    """Maps of each step of a result, (n, nx, ny) each, by name: those in
    names that the result holds in every step (others are left out)"""
    reader = Reader(path)
    if not reader.ok:
        return {}
    keywords, _ = reader.find_keywords()
    out = {}
    for key in names:
        if key not in keywords:
            continue
        reader.reset()
        ok, v = reader.read_volume(key)
        if ok and v is not None:
            out[key] = np.transpose(v, (2, 0, 1))
    return out
