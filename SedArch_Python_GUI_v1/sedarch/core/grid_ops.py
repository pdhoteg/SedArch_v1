"""Grid, curve and rotation utilities.

Grids are float32 arrays indexed (ix, iy); curves are complex64 arrays of
(x + iy) points. All arithmetic is float32 in a fixed order;
transcendental functions are computed in double and rounded to float.
"""

from __future__ import annotations

import math

import numpy as np

F32 = np.float32
_ONE = F32(1.0)
_ZERO = F32(0.0)
FLT_MAX = F32(3.4028234663852886e38)
DEG2RAD = F32(3.1415926) / F32(180.0)


# Curves

def interpolate_value(curve, xpos, default=0.0):
    """Linear interpolation of a curve sorted by x; the end values outside
    it; default if the curve is empty"""
    if curve is None or len(curve) == 0:
        return F32(default)
    xs = curve.real.astype(F32)
    ys = curve.imag.astype(F32)
    x = F32(xpos)
    n = len(xs)
    i = 0
    while i < n:
        if xs[i] > x:
            break
        i += 1
    if i == 0:
        return ys[0]
    if i == n:
        return ys[-1]
    return ys[i - 1] + (ys[i] - ys[i - 1]) / (xs[i] - xs[i - 1]) * \
        (x - xs[i - 1])


def interpolate_values(curve, values, default=0.0):
    """interpolate_value of every element of an array"""
    values = np.asarray(values, F32)
    if curve is None or len(curve) == 0:
        return np.full(values.shape, F32(default), F32)
    xs = curve.real.astype(F32)
    ys = curve.imag.astype(F32)
    n = len(xs)
    x = values.ravel()
    above = xs[None, :] > x[:, None]
    i = np.where(above.any(axis=1), np.argmax(above, axis=1), n)
    im = np.clip(i - 1, 0, n - 1)
    ic = np.clip(i, 0, n - 1)
    with np.errstate(divide='ignore', invalid='ignore', over='ignore'):
        mid = ys[im] + (ys[ic] - ys[im]) / (xs[ic] - xs[im]) * (x - xs[im])
    z = np.where(i == 0, ys[0], np.where(i == n, ys[-1], mid))
    return z.astype(F32).reshape(values.shape)


def map_matrix_from_curve(curve, matrix):
    """Every value replaced by its interpolation from the curve (in place)"""
    if curve is None or len(curve) == 0:
        matrix[:] = 0
        return
    xs = curve.real.astype(F32)
    ys = curve.imag.astype(F32)
    n = len(xs)
    x = matrix.astype(F32).ravel()
    above = xs[None, :] > x[:, None]
    i = np.where(above.any(axis=1), np.argmax(above, axis=1), n)
    im = np.clip(i - 1, 0, n - 1)
    ic = np.clip(i, 0, n - 1)
    with np.errstate(divide='ignore', invalid='ignore', over='ignore'):
        mid = ys[im] + (ys[ic] - ys[im]) / (xs[ic] - xs[im]) * (x - xs[im])
    z = np.where(i == 0, ys[0], np.where(i == n, ys[-1], mid))
    matrix[:] = z.astype(F32).reshape(matrix.shape)


def max_curve_val(curve):
    m = -FLT_MAX
    for c in np.asarray(curve, np.complex64):
        if F32(c.imag) > m:
            m = F32(c.imag)
    return m


def max_curve_rate(curve):
    absratemax = _ZERO
    c = np.asarray(curve, np.complex64)
    for i in range(len(c) - 1):
        denom = F32(c[i + 1].real) - F32(c[i].real)
        if denom != 0:
            absrate = abs((F32(c[i + 1].imag) - F32(c[i].imag)) / denom)
            if absrate > absratemax:
                absratemax = absrate
    return absratemax


# Grids

def interpolate_grid(matrix, xpos, ypos, default=0.0, isangle=False):
    """Bilinear interpolation, position clamped to the grid"""
    nx, ny = matrix.shape
    if nx <= 0 or ny <= 0:
        return F32(default)
    xpos = F32(xpos)
    ypos = F32(ypos)
    if xpos < 0:
        xpos = _ZERO
    elif xpos > F32(nx - 1):
        xpos = F32(nx - 1)
    if ypos < 0:
        ypos = _ZERO
    elif ypos > F32(ny - 1):
        ypos = F32(ny - 1)
    ix = min(int(math.floor(xpos)), nx - 1)
    xr = xpos - F32(ix)
    iy = min(int(math.floor(ypos)), ny - 1)
    yr = ypos - F32(iy)
    val = matrix[ix, iy] * (_ONE - xr) * (_ONE - yr)
    if ix < nx - 1:
        val = val + matrix[ix + 1, iy] * xr * (_ONE - yr)
    if iy < ny - 1:
        val = val + matrix[ix, iy + 1] * (_ONE - xr) * yr
    if ix < nx - 1 and iy < ny - 1:
        val = val + matrix[ix + 1, iy + 1] * xr * yr
    return val


def get_adjacent4(matrix, icol, irow):
    """Neighbours left, bottom, right, top (the node itself at the edges)"""
    nx, ny = matrix.shape
    c = matrix[icol, irow]
    return [matrix[icol - 1, irow] if icol > 0 else c,
            matrix[icol, irow - 1] if irow > 0 else c,
            matrix[icol + 1, irow] if icol < nx - 1 else c,
            matrix[icol, irow + 1] if irow < ny - 1 else c]


def get_adjacent_delt4(matrix, icol, irow):
    """Neighbour - centre, left, bottom, right, top (0 at the edges)"""
    nx, ny = matrix.shape
    c = matrix[icol, irow]
    return [_ZERO if icol == 0 else matrix[icol - 1, irow] - c,
            _ZERO if irow == 0 else matrix[icol, irow - 1] - c,
            _ZERO if icol == nx - 1 else matrix[icol + 1, irow] - c,
            _ZERO if irow == ny - 1 else matrix[icol, irow + 1] - c]


def num_io_flows(matrix, icol, irow):
    """(inflows, outflows) of a node; equal levels not counted"""
    numin = numou = 0
    for d in get_adjacent_delt4(matrix, icol, irow):
        if d < 0:
            numou += 1
        elif d > 0:
            numin += 1
    return numin, numou


def get_adjacent8(matrix, icol, irow):
    """left, bottom, right, top, lowleft, lowright, upright, upleft"""
    nx, ny = matrix.shape
    f = get_adjacent4(matrix, icol, irow)
    c = matrix[icol, irow]
    f.append(c if irow == 0 or icol == 0 else matrix[icol - 1, irow - 1])
    f.append(c if irow == 0 or icol == nx - 1 else matrix[icol + 1, irow - 1])
    f.append(c if irow == ny - 1 or icol == nx - 1
             else matrix[icol + 1, irow + 1])
    f.append(c if irow == ny - 1 or icol == 0 else matrix[icol - 1, irow + 1])
    return f


def get_adjacent_nodes4(node):
    """Adjacent nodes counterclockwise from W (no bounds checking)"""
    ix, iy = node
    return [(ix - 1, iy), (ix, iy - 1), (ix + 1, iy), (ix, iy + 1)]


def sum4(f):
    return f[0] + f[1] + f[2] + f[3]


def get_cell_corners4(matrix, x, y):
    """Corners counterclockwise from SW and residual position (dx, dy)"""
    numcols, numrows = matrix.shape
    x = F32(x)
    y = F32(y)
    icell = int(math.floor(x))
    jcell = int(math.floor(y))
    dx = x - F32(icell)
    dy = y - F32(jcell)
    if icell < 0:
        icell = 0
        dx = _ZERO
    elif icell > numcols - 2:
        icell = numcols - 2
        dx = _ONE
    if jcell < 0:
        jcell = 0
        dy = _ZERO
    elif jcell > numrows - 2:
        jcell = numrows - 2
        dy = _ONE
    return ([matrix[icell, jcell], matrix[icell + 1, jcell],
             matrix[icell + 1, jcell + 1], matrix[icell, jcell + 1]], dx, dy)


def value_in_cell(matrix, x, y):
    z, dx, dy = get_cell_corners4(matrix, x, y)
    return (z[0] * (_ONE - dx) + z[1] * dx) * (_ONE - dy) + \
        (z[3] * (_ONE - dx) + z[2] * dx) * dy


def slope_in_cell(matrix, x, y):
    z, dx, dy = get_cell_corners4(matrix, x, y)
    sx = (z[0] - z[1]) * (_ONE - dy) + (z[3] - z[2]) * dy
    sy = (z[0] - z[3]) * (_ONE - dx) + (z[1] - z[2]) * dx
    return sx, sy


def slope_in_cell_center(matrix, icell, jcell):
    return slope_in_cell(matrix, F32(icell) + F32(0.5), F32(jcell) + F32(0.5))


def add_multiply(matrix, add, mult):
    """matrix += add * mult (in place)"""
    matrix += add * F32(mult)


_vsin = np.frompyfunc(math.sin, 1, 1)
_vcos = np.frompyfunc(math.cos, 1, 1)


def add_radial_to_cartesian(vx, vy, az, v):
    """C library sin and cos, computed in double"""
    a = (az * DEG2RAD).astype(F32).astype(np.float64)
    vx += np.asarray(_vsin(a), np.float64).astype(F32) * v
    vy += np.asarray(_vcos(a), np.float64).astype(F32) * v


def count_zeros_in(matrix):
    return int(np.count_nonzero(matrix == 0))


def count_non_zeros_in(matrix):
    return matrix.size - count_zeros_in(matrix)


def max_element(matrix):
    if matrix.size == 0:
        return -FLT_MAX
    m = matrix.max()
    return m if m > -FLT_MAX else -FLT_MAX


def cum_sum(vec):
    """Running sum in place, first element forced to 0 (float32)"""
    if len(vec) == 0:
        return
    vec[0] = 0
    for i in range(1, len(vec)):
        vec[i] = F32(vec[i]) + F32(vec[i - 1])


def limit_bottom(matrix, base, frac=0.0):
    base = F32(base)
    frac = F32(frac)
    np.maximum(matrix, base - (base - matrix) * frac, out=matrix)


def slopes(matrix):
    """(sx, sy): negative gradient without dividing by the cell side; last
    column of sx and last row of sy are 0"""
    nx, ny = matrix.shape
    sx = np.zeros_like(matrix)
    sy = np.zeros_like(matrix)
    sx[:nx - 1, :] = matrix[:nx - 1, :] - matrix[1:, :]
    sy[:, :ny - 1] = matrix[:, :ny - 1] - matrix[:, 1:]
    return sx, sy


def has_inf(arr) -> bool:
    return not bool(np.isfinite(arr).all())


def is_all_zero(arr) -> bool:
    return not bool(np.any(arr != 0))


# Rotations

def rotate_xy(x, y, xcent, ycent, sinang, cosang, xrcent, yrcent):
    """(x, y) rotated counterclockwise about (xcent, ycent), moved to
    (xrcent, yrcent)"""
    x = F32(x) - F32(xcent)
    y = F32(y) - F32(ycent)
    xnew = x * cosang - y * sinang
    ynew = x * sinang + y * cosang
    return xnew + F32(xrcent), ynew + F32(yrcent)


def rot_grid_limits(nx, ny, sinang, cosang):
    xc = F32(nx - 1) / F32(2.0)
    yc = F32(ny - 1) / F32(2.0)
    x0, y0 = rotate_xy(_ZERO, _ZERO, xc, yc, sinang, cosang, 0, 0)
    x1, y1 = rotate_xy(_ZERO, F32(ny - 1), xc, yc, sinang, cosang, 0, 0)
    two = F32(2.0)
    eps = F32(0.001)
    nxr = int(math.ceil(max(abs(x0), abs(x1)) * two - eps)) + 1
    nyr = int(math.ceil(max(abs(y0), abs(y1)) * two - eps)) + 1
    return nxr, nyr


def _sincos(angdeg):
    a = float(F32(angdeg) * DEG2RAD)
    return F32(math.sin(a)), F32(math.cos(a))


def rotate_grid(grid, angdeg, rotgrid=None):
    """Grid rotated by angdeg (rotgrid sized if None or empty)"""
    sinang, cosang = _sincos(angdeg)
    nx, ny = grid.shape
    if nx == 0 or ny == 0:
        return None
    two = F32(2.0)
    xcent = F32(nx - 1) / two
    ycent = F32(ny - 1) / two
    if rotgrid is None or rotgrid.size == 0:
        nxr, nyr = rot_grid_limits(nx, ny, sinang, cosang)
        rotgrid = np.zeros((nxr, nyr), F32)
    nxr, nyr = rotgrid.shape
    xrcent = F32(nxr - 1) / two
    yrcent = F32(nyr - 1) / two
    for iyr in range(nyr):
        for ixr in range(nxr):
            x, y = rotate_xy(F32(ixr), F32(iyr), xrcent, yrcent, -sinang,
                             cosang, xcent, ycent)
            rotgrid[ixr, iyr] = interpolate_grid(grid, x, y)
    return rotgrid


def _unrotate_positions(nx, ny, nxr, nyr, sinang, cosang):
    two = F32(2.0)
    xcent = F32(nx - 1) / two
    ycent = F32(ny - 1) / two
    xrcent = F32(nxr - 1) / two
    yrcent = F32(nyr - 1) / two
    for iy in range(ny):
        for ix in range(nx):
            x, y = rotate_xy(F32(ix), F32(iy), xcent, ycent, sinang, cosang,
                             xrcent, yrcent)
            yield ix, iy, x, y


def unrotate_grid_accum(grid, angdeg, rotgrid) -> bool:
    sinang, cosang = _sincos(angdeg)
    nx, ny = grid.shape
    if nx == 0 or ny == 0 or rotgrid.size == 0:
        return False
    nxr, nyr = rotgrid.shape
    for ix, iy, x, y in _unrotate_positions(nx, ny, nxr, nyr, sinang,
                                            cosang):
        grid[ix, iy] = grid[ix, iy] + interpolate_grid(rotgrid, x, y)
    return True


def unrotate_angle_grid(grid, angdeg, rotgrid) -> bool:
    sinang, cosang = _sincos(angdeg)
    nx, ny = grid.shape
    if nx == 0 or ny == 0 or rotgrid.size == 0:
        return False
    nxr, nyr = rotgrid.shape
    angdeg = F32(angdeg)
    for ix, iy, x, y in _unrotate_positions(nx, ny, nxr, nyr, sinang,
                                            cosang):
        grid[ix, iy] = interpolate_grid(rotgrid, x, y, 0.0, True) + angdeg
    return True
