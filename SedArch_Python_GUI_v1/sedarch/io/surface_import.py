"""Import of a surface (e.g. the bathymetry) from scattered points or a grid
file, resampled on the model grid.

- IRAP classic ASCII grid (first number -996): the defined nodes; null value
  9999900
- otherwise X Y Z text (also EarthVision .evg): the first three numbers of
  each line (separated by blanks, tabs, commas or semicolons); lines starting
  with # or ! and lines not starting with a number are skipped; points with
  |z| >= 9999900 (null) are skipped
z is multiplied by zfactor (-1 for depths positive downwards).
"""

from __future__ import annotations

import math
import re
import sys

import numpy as np

from ..core.triangulation import Triangulation
from .numbers import parse_prefix
from .grid_writer import format_g
from ..numerics import REAL

_NULL = 9999900.0
_PI = 3.14159265358979323846
_WS = re.compile('[ \t\n\r\v\f]+')


def _split(s):
    return [t for t in _WS.split(s) if t]


def _is_null(z):
    return not math.isfinite(z) or abs(z) >= _NULL


def _number(tok):
    v, n = parse_prefix(tok)
    if n == 0 or n != len(tok):
        return None
    return v


class GridGeometry:
    """Node (ix, iy) is at
      x = xorigin + (ix cos(r) + iy sin(r)) * cellside
      y = yorigin + (-ix sin(r) + iy cos(r)) * cellside
    with r = rotation in degrees clockwise"""

    def __init__(self):
        self.xorigin = 0.0
        self.yorigin = 0.0
        self.cellside = 100.0
        self.rotation = 0.0
        self.nx = 0
        self.ny = 0

    def node_xy(self, ix, iy):
        r = -self.rotation * _PI / 180.0
        c, s = math.cos(r), math.sin(r)
        return (self.xorigin + (ix * c - iy * s) * self.cellside,
                self.yorigin + (ix * s + iy * c) * self.cellside)

    def grid_xy(self, x, y):
        r = -self.rotation * _PI / 180.0
        c, s = math.cos(r), math.sin(r)
        dx = x - self.xorigin
        dy = y - self.yorigin
        return ((dx * c + dy * s) / self.cellside,
                (-dx * s + dy * c) / self.cellside)


def _read_irap(tokens, zfactor, x, y, z, ostr):
    it = iter(tokens)
    head = []
    for _ in range(19):
        v = _number(next(it, ''))
        if v is None:
            print('ERROR: Incomplete IRAP header', file=ostr)
            return False
        head.append(v)
    ny, nx = int(head[1]), int(head[8])
    xinc, yinc, xmin, ymin = head[2], head[3], head[4], head[6]
    rot = head[9] * _PI / 180.0
    xrot, yrot = head[10], head[11]
    if nx < 1 or ny < 1:
        print(f'ERROR: IRAP grid size {nx} x {ny}', file=ostr)
        return False
    c, s = math.cos(rot), math.sin(rot)
    print(f'IRAP grid: {nx} x {ny} nodes, increments {format_g(xinc)} '
          f'{format_g(yinc)}, rotation {format_g(head[9])}', file=ostr)
    nnull = 0
    for iy in range(ny):
        for ix in range(nx):
            v = _number(next(it, ''))
            if v is None:
                print(f'ERROR: IRAP grid has fewer than {nx * ny} values',
                      file=ostr)
                return False
            if _is_null(v):
                nnull += 1
                continue
            dx = xmin + ix * xinc - xrot
            dy = ymin + iy * yinc - yrot
            x.append(xrot + dx * c - dy * s)
            y.append(yrot + dx * s + dy * c)
            z.append(v * zfactor)
    print(f'  null nodes skipped: {nnull}', file=ostr)
    return True


def _read_xyz(text, zfactor, x, y, z, ostr):
    nskip = nnull = 0
    for line in text.split('\n'):
        st = line.lstrip(' \t\r')
        if not st or st[0] in '#!':
            continue
        for ch in ',;\t\r':
            line = line.replace(ch, ' ')
        toks = _split(line)
        v = []
        for k in range(3):
            n = _number(toks[k]) if k < len(toks) else None
            if n is None:
                break
            v.append(n)
        if len(v) < 3:
            nskip += 1
            continue
        if _is_null(v[2]) or not math.isfinite(v[0]) or \
                not math.isfinite(v[1]):
            nnull += 1
            continue
        x.append(v[0])
        y.append(v[1])
        z.append(v[2] * zfactor)
    if nskip > 0:
        print(f'  text lines skipped: {nskip}', file=ostr)
    if nnull > 0:
        print(f'  null points skipped: {nnull}', file=ostr)
    return True


def read_surface_points(path, zfactor, ostr=sys.stdout):
    """(x, y, z) lists, or None on error"""
    try:
        with open(path, 'r', encoding='latin-1', newline='') as f:
            text = f.read()
    except OSError:
        print(f"ERROR: Unable to open surface file '{path}'", file=ostr)
        return None
    print(f"Importing surface file '{path}'", file=ostr)
    x, y, z = [], [], []
    tokens = _split(text)
    zfactor = float(zfactor)
    if tokens and tokens[0] == '-996':
        ok = _read_irap(tokens, zfactor, x, y, z, ostr)
    else:
        ok = _read_xyz(text, zfactor, x, y, z, ostr)
    if not ok:
        return None
    if not x:
        print(f"ERROR: No points found in '{path}'", file=ostr)
        return None
    print(f'  points read: {len(x)}, z from {format_g(min(z))} to '
          f'{format_g(max(z))}', file=ostr)
    return x, y, z


def fit_geometry(x, y, fitorigin, geom: GridGeometry, ostr=sys.stdout):
    if geom.cellside <= 0.0:
        print('ERROR: CELLSIDE must be positive', file=ostr)
        return False
    if not x:
        return False
    gxmin = gxmax = gymin = gymax = 0.0
    for i in range(len(x)):
        gx, gy = geom.grid_xy(x[i], y[i])
        if i == 0:
            gxmin = gxmax = gx
            gymin = gymax = gy
        gxmin = min(gxmin, gx)
        gxmax = max(gxmax, gx)
        gymin = min(gymin, gy)
        gymax = max(gymax, gy)
    if fitorigin:
        geom.xorigin, geom.yorigin = geom.node_xy(gxmin, gymin)
        gxmax -= gxmin
        gymax -= gymin
    eps = 1e-6
    if geom.nx <= 0:
        if gxmax < -eps:
            print('ERROR: Surface data lie before XORIGIN; set NX', file=ostr)
            return False
        geom.nx = int(math.floor(gxmax + eps)) + 1
    if geom.ny <= 0:
        if gymax < -eps:
            print('ERROR: Surface data lie before YORIGIN; set NY', file=ostr)
            return False
        geom.ny = int(math.floor(gymax + eps)) + 1
    return True


def regrid_surface(x, y, z, geom: GridGeometry, ostr=sys.stdout):
    """Grid (nx, ny) float32, or None on error"""
    if geom.nx < 1 or geom.ny < 1:
        print(f'ERROR: Grid size {geom.nx} x {geom.ny}', file=ostr)
        return None
    tri = Triangulation()
    nused = tri.build(x, y, z)
    if nused < len(x):
        print(f'  points at the same position skipped: {len(x) - nused}',
              file=ostr)
    grid = np.zeros((geom.nx, geom.ny), REAL)
    nfill = 0
    for iy in range(geom.ny):
        for ix in range(geom.nx):
            wx, wy = geom.node_xy(float(ix), float(iy))
            val = tri.interpolate(wx, wy)
            if val is None:
                val = tri.nearest(wx, wy)
                nfill += 1
            grid[ix, iy] = REAL(val)
    print(f'  grid: {geom.nx} x {geom.ny} nodes, cell side '
          f'{format_g(geom.cellside)}, origin {geom.xorigin:.2f} '
          f'{geom.yorigin:.2f}, rotation {format_g(geom.rotation)}', file=ostr)
    print(f'  z on grid from {format_g(grid.min())} to {format_g(grid.max())}',
          file=ostr)
    if nfill > 0:
        print(f'WARNING: {nfill} of {geom.nx * geom.ny} grid nodes lie '
              'outside the surface data; they take the value of the nearest '
              'point', file=ostr)
    return grid


def import_surface(path, zfactor, fitorigin, geom: GridGeometry,
                   ostr=sys.stdout):
    """Read a file and resample it on the grid; Grid or None"""
    pts = read_surface_points(path, zfactor, ostr)
    if pts is None:
        return None
    x, y, z = pts
    if not fit_geometry(x, y, fitorigin, geom, ostr):
        return None
    return regrid_surface(x, y, z, geom, ostr)
