"""Kinematic faults (normal, reverse, strike-slip, oblique).

Each fault is a surface trace (polyline, model coordinates in m), a dip, a
rake (or a type) and a slip rate (m/ka) with an optional time curve
(multiplier). The vertical displacement per m of slip is computed once at
every node (double precision) and added to TECTONICS.
"""

from __future__ import annotations

import math
import sys

import numpy as np

from ..core.grid_ops import interpolate_value
from ..io.cnum import fmt_g

F32 = np.float32
PI = 3.14159265358979323846
NORMAL, REVERSE, DEXTRAL, SINISTRAL, RAKE = 1, 2, 3, 4, 5
ELLIPTICAL, BELL, NONE = 1, 2, 3
_TYPE_NAMES = {NORMAL: 'normal', REVERSE: 'reverse',
               DEXTRAL: 'dextral strike-slip',
               SINISTRAL: 'sinistral strike-slip'}
_TAPER_NAMES = {ELLIPTICAL: 'elliptical', BELL: 'bell'}

_vexp = np.frompyfunc(math.exp, 1, 1)


def _exp(a):
    """C library exp elementwise, in double"""
    return np.asarray(_vexp(a), np.float64)


def _norm(x, y):
    return math.sqrt(x * x + y * y)


def _unit(x, y):
    n = _norm(x, y)
    return (1.0 / n * x, 1.0 / n * y) if n > 0 else (x, y)


def _hw_normal(rx, ry, hwside):
    return (hwside * ry, -hwside * rx)


class Fault:
    def __init__(self):
        self.trace = np.zeros(0, np.complex64)
        self.factor = F32(0)
        self.type = NORMAL
        self.rake = F32(-90)
        self.dip = F32(60)
        self.hwside = 1
        self.strike = F32(0)
        self.hwdecay = F32(4000)
        self.fwdecay = F32(2000)
        self.fwratio = F32(0.25)
        self.taper = ELLIPTICAL
        self.length = F32(0)
        self.time_curve = np.zeros(0, np.complex64)
        self.response = np.zeros((0, 0), F32)


def fault_response(fault: Fault, nx, ny, cellside) -> bool:
    npts = len(fault.trace)
    cellside = F32(cellside)
    if npts < 2 or nx <= 0 or ny <= 0 or cellside <= 0:
        return False
    nseg = npts - 1
    px = [float(F32(c.real)) for c in fault.trace]
    py = [float(F32(c.imag)) for c in fault.trace]
    seglen = [0.0] * nseg
    cum = [0.0] * nseg
    mid = [0.0] * nseg
    thr = [0.0] * nseg
    sag = [0.0] * nseg
    dirx = [0.0] * nseg
    diry = [0.0] * nseg
    total = 0.0
    for k in range(nseg):
        dx = px[k + 1] - px[k]
        dy = py[k + 1] - py[k]
        seglen[k] = _norm(dx, dy)
        if seglen[k] <= 0:
            return False
        dirx[k] = 1.0 / seglen[k] * dx
        diry[k] = 1.0 / seglen[k] * dy
        cum[k] = total
        mid[k] = total + seglen[k] / 2.0
        total += seglen[k]
    fault.length = F32(total)

    rx, ry = _unit(px[npts - 1] - px[0], py[npts - 1] - py[0])
    if fault.strike != 0:
        az = float(fault.strike) * PI / 180.0
        rx, ry = math.sin(az), math.cos(az)
    if _norm(rx, ry) == 0:
        rx, ry = dirx[0], diry[0]
    nrx, nry = _hw_normal(rx, ry, fault.hwside)
    rake = float(fault.rake) * PI / 180.0
    dip = float(fault.dip) * PI / 180.0
    opening = -math.sin(rake) * math.cos(dip)
    strikeslip = -math.cos(rake)
    dmx, dmy = opening * nrx, opening * nry
    # rotCW(nref) = (nref.y, -nref.x)
    smx, smy = strikeslip * nry, strikeslip * -nrx
    tandip = math.sin(dip) / math.cos(dip)
    for k in range(nseg):
        nkx, nky = _hw_normal(dirx[k], diry[k], fault.hwside)
        thr[k] = (dmx * nkx + dmy * nky) * tandip
        sag[k] = (smx * nkx + smy * nky) * tandip / 2.0

    ratio = float(fault.fwratio) if fault.fwratio > 0 else 0.0
    hwshare = 1.0 / (1.0 + ratio)
    fwshare = ratio / (1.0 + ratio)

    cs = float(cellside)
    pxg = (np.arange(nx, dtype=np.float64) * cs)[:, None] * \
        np.ones((1, ny))
    pyg = np.ones((nx, 1)) * (np.arange(ny, dtype=np.float64) * cs)[None, :]

    # Closest point of the trace (first segment wins ties)
    kbest = np.zeros((nx, ny), np.int64)
    tbest = np.zeros((nx, ny))
    traw = np.zeros((nx, ny))
    d2best = np.full((nx, ny), -1.0)
    for k in range(nseg):
        t = ((pxg - px[k]) * dirx[k] + (pyg - py[k]) * diry[k]) / seglen[k]
        tc = np.where(t < 0, 0.0, np.where(t > 1, 1.0, t))
        f = tc * seglen[k]
        qx = px[k] + f * dirx[k]
        qy = py[k] + f * diry[k]
        ex = pxg - qx
        ey = pyg - qy
        d2 = ex * ex + ey * ey
        better = (d2best < 0) | (d2 < d2best)
        d2best = np.where(better, d2, d2best)
        kbest = np.where(better, k, kbest)
        tbest = np.where(better, tc, tbest)
        traw = np.where(better, t, traw)

    a_len = np.array(seglen)
    a_cum = np.array(cum)
    a_dx = np.array(dirx)
    a_dy = np.array(diry)
    lb = a_len[kbest]
    f = tbest * lb
    qx = np.array(px)[kbest] + f * a_dx[kbest]
    qy = np.array(py)[kbest] + f * a_dy[kbest]
    s = a_cum[kbest] + tbest * lb
    dist = np.sqrt(d2best)

    # Side: at an inner vertex use the mean direction of both segments
    r_x = a_dx[kbest].copy()
    r_y = a_dy[kbest].copy()
    for k in range(nseg):
        for cond, k2 in ((True, k - 1), (False, k + 1)):
            if not (0 <= k2 < nseg):
                continue
            if cond:
                m = (kbest == k) & (tbest == 0)
                sx, sy = dirx[k - 1] + dirx[k], diry[k - 1] + diry[k]
            else:
                m = (kbest == k) & (tbest == 1)
                sx, sy = dirx[k] + dirx[k + 1], diry[k] + diry[k + 1]
            if not m.any():
                continue
            ux, uy = _unit(sx, sy)
            if _norm(ux, uy) == 0:
                ux, uy = dirx[k], diry[k]
            r_x[m] = ux
            r_y[m] = uy
    side = r_x * (pyg - qy) - r_y * (pxg - qx)
    hangingwall = side < 0 if fault.hwside == 1 else side > 0

    # Throw and sag per m of slip at s: linear between segment mid points
    throwunit = np.full((nx, ny), thr[0])
    sagunit = np.full((nx, ny), sag[0])
    if nseg > 1:
        last = s >= mid[nseg - 1]
        throwunit[last] = thr[nseg - 1]
        sagunit[last] = sag[nseg - 1]
        inner = ~last & (s > mid[0])
        kk = np.zeros((nx, ny), np.int64)
        for k in range(nseg - 2):
            kk = np.where(inner & (kk == k) & (s > mid[k + 1]), k + 1, kk)
        a_mid = np.array(mid)
        a_thr = np.array(thr)
        a_sag = np.array(sag)
        fr = (s - a_mid[kk]) / (a_mid[np.minimum(kk + 1, nseg - 1)] -
                                a_mid[kk])
        k1 = np.minimum(kk + 1, nseg - 1)
        tu = a_thr[kk] + fr * (a_thr[k1] - a_thr[kk])
        su = a_sag[kk] + fr * (a_sag[k1] - a_sag[kk])
        throwunit = np.where(inner, tu, throwunit)
        sagunit = np.where(inner, su, sagunit)

    decay = np.where(hangingwall, float(fault.hwdecay),
                     float(fault.fwdecay))
    if fault.taper == NONE:
        beyond = np.zeros((nx, ny))
        if nseg == 1:
            beyond = np.where((kbest == 0) & (traw < 0), -traw * seglen[0],
                              np.where((traw > 1), (traw - 1) * seglen[0],
                                       0.0))
        else:
            beyond = np.where((kbest == 0) & (traw < 0), -traw * seglen[0],
                              beyond)
            beyond = np.where((kbest == nseg - 1) & (traw > 1),
                              (traw - 1) * seglen[nseg - 1], beyond)
        taper = np.ones((nx, ny))
        pos = beyond > 0
        if pos.any():
            taper[pos] = _exp(-beyond[pos] / decay[pos])
    else:
        u = 2.0 * s / total - 1.0
        e = 1.0 - u * u
        e = np.where(e < 0, 0.0, e)
        taper = e * e if fault.taper == BELL else np.sqrt(e)

    expdecay = _exp(-dist / decay)
    dz = np.where(hangingwall, -throwunit * hwshare, throwunit * fwshare)
    dz = dz - sagunit
    fault.response = (dz * expdecay * taper).astype(F32)
    return True


def _at(vec, i):
    return F32(vec[i]) if i < len(vec) else F32(0)


class FaultSet:
    def __init__(self):
        self.faults = []

    def size(self):
        return len(self.faults)

    def build(self, v, nx, ny, ostr=sys.stderr) -> bool:
        self.faults = []
        nf = len(v.fault_factor)
        if nf == 0:
            return True
        if len(v.fault_trace) < nf:
            print(f'ERROR: FAULT_TRACE missing: {len(v.fault_trace)} traces '
                  f'for {nf} FAULT_FACTOR groups', file=ostr)
            return False
        for i in range(nf):
            f = Fault()
            fid = f'Fault {i + 1}: '
            f.factor = F32(v.fault_factor[i])
            f.trace = v.fault_trace[i]
            if len(f.trace) < 2:
                print(f'ERROR: {fid}FAULT_TRACE needs at least 2 points (x y)',
                      file=ostr)
                return False
            ftype = int(_at(v.fault_type, i))
            if ftype == 0:
                ftype = 1
            if ftype < 1 or ftype > 5:
                print(f'ERROR: {fid}FAULT_TYPE must be 1 to 5', file=ostr)
                return False
            f.type = ftype
            strikeslip = False
            if ftype == NORMAL:
                f.rake = F32(-90)
            elif ftype == REVERSE:
                f.rake = F32(90)
            elif ftype == DEXTRAL:
                f.rake = F32(180)
                strikeslip = True
            elif ftype == SINISTRAL:
                f.rake = F32(0)
                strikeslip = True
            else:
                f.rake = _at(v.fault_rake, i)
            dip = _at(v.fault_dip, i)
            if dip == 0:
                dip = F32(70.0 if strikeslip else
                          (45.0 if ftype == REVERSE else 60.0))
            if dip <= 0 or dip >= 90:
                print(f'ERROR: {fid}FAULT_DIP must be between 0 and 90 '
                      'degrees', file=ostr)
                return False
            f.dip = dip
            f.hwside = -1 if _at(v.fault_hw_side, i) < 0 else 1
            f.strike = _at(v.fault_strike, i)
            hwdecay = _at(v.fault_hw_decay, i)
            f.hwdecay = hwdecay if hwdecay > 0 else F32(4000.0)
            fwdecay = _at(v.fault_fw_decay, i)
            f.fwdecay = fwdecay if fwdecay > 0 else \
                (f.hwdecay if strikeslip else f.hwdecay / F32(2.0))
            ratio = _at(v.fault_fw_ratio, i)
            if ratio == 0:
                ratio = F32(0.25)
            f.fwratio = F32(0.0) if ratio < 0 else ratio
            taper = int(_at(v.fault_taper, i))
            if taper == 0:
                taper = 1
            if taper < 1 or taper > 3:
                print(f'ERROR: {fid}FAULT_TAPER must be 1 to 3', file=ostr)
                return False
            f.taper = taper
            if i < len(v.time_fault_curve):
                f.time_curve = v.time_fault_curve[i]
            if not fault_response(f, nx, ny, v.cellside):
                print(f'ERROR: {fid}invalid FAULT_TRACE (repeated point?)',
                      file=ostr)
                return False
            self.faults.append(f)
        return True

    def active(self) -> bool:
        return any(f.factor != 0 for f in self.faults)

    def add_displacement(self, tectonics, timebeg, timeend, throwinc):
        """Adds to tectonics in place; returns (ok, throw increment)"""
        throwinc = np.zeros(tectonics.shape, F32)
        timebeg = F32(timebeg)
        timeend = F32(timeend)
        time = (timebeg + timeend) / F32(2.0)
        timeinc = timeend - timebeg
        for f in self.faults:
            if f.response.shape != tectonics.shape:
                return False, throwinc
            slip = f.factor * timeinc * \
                interpolate_value(f.time_curve, time, 1.0)
            if slip == 0:
                continue
            throwinc += slip * f.response
        tectonics += throwinc
        return True, throwinc

    def print(self, ostr=sys.stderr):
        g = fmt_g
        for i, f in enumerate(self.faults):
            print(f'  Fault {i + 1}: {_TYPE_NAMES.get(f.type, "oblique (rake)")}'
                  f', rake = {g(f.rake)}, dip = {g(f.dip)}', file=ostr)
            print(f'    Slip rate = {g(f.factor)} m/ka, trace points = '
                  f'{len(f.trace)}, length = {g(f.length)} m', file=ostr)
            if f.strike != 0:
                print(f'    Reference strike = {g(f.strike)} degrees',
                      file=ostr)
            side = 'right' if f.hwside == 1 else 'left'
            print(f'    Hanging wall on the {side} of the trace, decay HW/FW = '
                  f'{g(f.hwdecay)}/{g(f.fwdecay)} m, footwall ratio = '
                  f'{g(f.fwratio)}, taper = {_TAPER_NAMES.get(f.taper, "none")}',
                  file=ostr)
            if len(f.time_curve):
                print(f'    Time fault curve entries = {len(f.time_curve)}',
                      file=ostr)
            if f.response.size:
                print(f'    Per m of slip: max subsidence = '
                      f'{g(-f.response.min())} m, max uplift = '
                      f'{g(f.response.max())} m', file=ostr)
