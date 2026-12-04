"""Wave energy (refraction, dissipation) and its vectors."""

from __future__ import annotations

import math
import sys

import numpy as np

from ..core.grid_ops import (add_radial_to_cartesian, cum_sum,
                             interpolate_value, rotate_grid,
                             unrotate_angle_grid, unrotate_grid_accum)

F32 = np.float32
_ZERO = F32(0.0)
_HALF = F32(0.5)
_TWO = F32(2.0)


def _libm(fn):
    vf = np.frompyfunc(fn, 1, 1)

    def apply(a):
        return np.asarray(vf(np.asarray(a, np.float64)), np.float64)
    return apply


_tanh = _libm(math.tanh)
_exp = _libm(math.exp)
_sqrt = np.sqrt  # Correctly rounded everywhere
_vatan2 = np.frompyfunc(math.atan2, 2, 1)


def simulate_waves(top, columns, cellside, timebeg, timeend,
                   time_sealevel_curve, wave_factor, wave_sources,
                   time_wave_curve, erg, ergvx, ergvy, err=sys.stderr):
    numgroups = len(wave_factor)
    if len(time_wave_curve) != numgroups:
        print('ERROR: WAVE module: Incompatible number of parameters',
              file=err)
        return False
    timebeg = F32(timebeg)
    timeend = F32(timeend)
    time = (timebeg + timeend) / _TWO
    sealev_start = interpolate_value(time_sealevel_curve, timebeg, 0.0)
    sealev_end = interpolate_value(time_sealevel_curve, timeend, 0.0)
    sealev = (sealev_start + sealev_end) / _TWO
    for g in range(numgroups):
        ok = wave_group(top, cellside, sealev, time, wave_factor[g],
                        wave_sources[g], time_wave_curve[g], erg, ergvx,
                        ergvy, err)
        if not ok:
            print(f'WAVE module: ERROR in group {g + 1}', file=err)
            return False
    return True


def wave_group(top, cellside, sealev, time, wave_factor, wave_sources,
               time_wave_curve, erg, ergvx, ergvy, err=sys.stderr):
    wft = interpolate_value(time_wave_curve, time, 1.0) * F32(wave_factor)
    src = np.asarray(wave_sources)
    numsrcs = src.shape[1] if src.ndim == 2 else 0
    if numsrcs <= 0:
        print('WAVE module: No sources found in wave group', file=err)
        return False
    for isrc in range(numsrcs):
        wave_source(top, cellside, sealev, wft, src[:, isrc], erg, ergvx,
                    ergvy)
    return True


def wave_source(top, cellside, sealev, wave_factor_time, wave_source_col,
                erg, ergvx, ergvy):
    azim = F32(wave_source_col[0]) - F32(180.0)
    height = F32(wave_source_col[1]) * F32(wave_factor_time)
    period = F32(wave_source_col[2])
    rotgrid = rotate_grid(top, azim)
    orthoerg, orthoaz = wave_power_ortho(rotgrid, cellside, sealev, height,
                                         period)
    srcerg = np.zeros(top.shape, F32)
    unrotate_grid_accum(srcerg, azim, orthoerg)
    erg += srcerg
    ergaz = np.zeros(top.shape, F32)
    unrotate_angle_grid(ergaz, azim, orthoaz)
    add_radial_to_cartesian(ergvx, ergvy, ergaz, srcerg)
    return True


def wave_vel(wperiod, depth):
    wperiod = F32(wperiod)
    depth = F32(depth)
    if depth <= 0:
        return _ZERO
    deepc = F32(9.81) / F32(6.28) * wperiod
    wlen = deepc * wperiod
    wnum = F32(6.28) / wlen
    return F32(math.sqrt(float(F32(9.81) / wnum) *
                         math.tanh(float(wnum * depth))))


def _wave_vel_array(wperiod, depth):
    """wave_vel elementwise (float32 array of depths)"""
    deepc = F32(9.81) / F32(6.28) * wperiod
    wlen = deepc * wperiod
    wnum = F32(6.28) / wlen
    out = np.zeros(depth.shape, F32)
    wet = depth > 0
    if wet.any():
        a = float(F32(9.81) / wnum)
        out[wet] = _sqrt(a * _tanh((wnum * depth[wet]).astype(F32))
                         ).astype(F32)
    return out


def wave_vel_field(top, sealevel, wperiod):
    depth = (F32(sealevel) - top).astype(F32)
    return _wave_vel_array(F32(wperiod), depth)


def wave_power_ortho(orthotop, cellside, sealev, wheight, wperiod):
    """(orthoerg, orthoaz): power dissipated and wave azimuth [deg]"""
    sealev = F32(sealev)
    cellside = F32(cellside)
    wheight = F32(wheight)
    wperiod = F32(wperiod)
    nx, ny = orthotop.shape
    orthoerg = np.zeros((nx, ny), F32)
    orthoaz = np.zeros((nx, ny), F32)
    wavevel = wave_vel_field(orthotop, sealev, wperiod)
    ergline = np.ones(nx, F32)
    xtemp = np.ones(nx, F32)
    cum_sum(xtemp)

    k = F32(0.01)
    rad2deg = F32(180.0) / F32(3.1415926)
    rad2deg_d = float(rad2deg)
    cel_deep = F32(9.81) * wperiod * wperiod / F32(6.28)
    wlen_deep = cel_deep * wperiod
    negcs_k = -cellside  # (-cellside * r) * k

    ergline[(orthotop[:, 0] - sealev) > 0] = 0

    ixs = np.arange(nx)
    inner = (ixs > 0) & (ixs < nx - 1)
    for iy in range(ny):
        wv = wavevel[:, iy]
        vleft = np.empty(nx, F32)
        vright = np.empty(nx, F32)
        vleft[0] = wv[0]
        vleft[1:] = wv[:-1]
        vright[-1] = wv[-1]
        vright[:-1] = wv[1:]
        dvx = vleft - vright
        dvx[inner] = dvx[inner] / _TWO
        az = np.asarray(_vatan2(dvx.astype(np.float64),
                                wv.astype(np.float64)), np.float64)
        orthoaz[:, iy] = (az * rad2deg_d).astype(F32)
        pos = wv > 0
        dx = np.zeros(nx, F32)
        dx[pos] = dvx[pos] / wv[pos]
        col = orthotop[:, iy]
        for ix in np.nonzero((dx > 1) | (dx < -1))[0]:
            d = dx[ix]
            if d > 1:
                for i in range(1, min(int(math.floor(d)), nx - ix - 1) + 1):
                    if col[ix + i] > sealev:
                        dx[ix] = F32(i)
                        break
            else:
                for i in range(-1, max(int(math.ceil(d)), -ix) - 1, -1):
                    if col[ix + i] > sealev:
                        dx[ix] = F32(i)
                        break
        xtemp += dx
        shift_wave_energy(xtemp, ergline)

        depnew = (sealev - col).astype(F32)
        if iy > 0:
            depold = (sealev - orthotop[:, iy - 1]).astype(F32)
        else:
            depold = depnew
        depmean = (depold + depnew) / _TWO
        wet = (depnew > 0) & (depmean > 0)
        erow = orthoerg[:, iy]
        if wet.any():
            dm_ = depmean[wet]
            wlen = wlen_deep * _wave_vel_array(wperiod, dm_) / cel_deep
            r = _exp((F32(-6.28) * dm_ / wlen).astype(F32)).astype(F32)
            fac = _exp((negcs_k * r * k).astype(F32)).astype(F32)
            el = ergline[wet]
            ergnew = el * fac
            erow[wet] = el - ergnew
            ergline[wet] = ergnew
        dry = ~wet
        erow[dry] = ergline[dry]
        ergline[dry] = 0

    ppd = F32(480.0) * wheight * wheight * wperiod
    orthoerg *= ppd
    return orthoerg, orthoaz


def _add_wave_segment(xa, va, xb, vb, vals):
    nx = len(vals)
    if xa > xb:
        xa, xb = xb, xa
        va, vb = vb, va
    length = xb - xa
    if length <= 0:
        i = int(math.floor(xa + _HALF))
        if 0 <= i < nx:
            vals[i] = vals[i] + (va + vb) / _TWO
        return
    ca = max(xa, F32(-0.5))
    cb = min(xb, F32(nx) - _HALF)
    if ca >= cb:
        return
    ibeg = max(int(math.floor(ca + _HALF)), 0)
    iend = min(int(math.floor(cb + _HALF)), nx - 1)
    dv = vb - va
    for i in range(ibeg, iend + 1):
        fi = F32(i)
        s0 = max(ca, fi - _HALF)
        s1 = min(cb, fi + _HALF)
        if s1 <= s0:
            continue
        z0 = va + dv * (s0 - xa) / length
        z1 = va + dv * (s1 - xa) / length
        vals[i] = vals[i] + (z0 + z1) / _TWO * (s1 - s0) / length


def shift_wave_energy(xpos, vals):
    """Shift wave energy to new ray positions and resample at the nodes
    (xpos, vals float32 arrays, in place)"""
    nx = len(vals)
    if nx == 0:
        return
    if nx == 1:
        xpos[0] = 0
        return
    valsnew = [_ZERO] * nx
    xp = [F32(x) for x in xpos]
    vl = [F32(x) for x in vals]
    for ix in range(1, nx):
        _add_wave_segment(xp[ix - 1], vl[ix - 1], xp[ix], vl[ix], valsnew)
    h0 = vl[0] / _TWO
    _add_wave_segment(xp[0] - _HALF, h0, xp[0], h0, valsnew)
    hn = vl[nx - 1] / _TWO
    _add_wave_segment(xp[nx - 1], hn, xp[nx - 1] + _HALF, hn, valsnew)
    vals[:] = valsnew
    xpos[:] = np.arange(nx, dtype=F32)
