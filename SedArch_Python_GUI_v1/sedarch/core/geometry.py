"""Operations on points in grid units.

A point is a numpy complex64 (x + iy). Every operation works on the float32
components (complex<float> arithmetic), in a fixed order so the results
are reproducible; transcendental functions are computed in double precision
and rounded to float.
"""

from __future__ import annotations

import math

import numpy as np

F32 = np.float32
C64 = np.complex64


def point(x, y) -> np.complex64:
    return C64(complex(F32(x), F32(y)))


def _re(p):
    return F32(p.real)


def _im(p):
    return F32(p.imag)


def sub(p2, p1):
    """p2 - p1"""
    return point(_re(p2) - _re(p1), _im(p2) - _im(p1))


def add(p1, p2):
    return point(_re(p1) + _re(p2), _im(p1) + _im(p2))


def mul_scalar(p, f):
    f = F32(f)
    return point(_re(p) * f, _im(p) * f)


def div_scalar(p, f):
    f = F32(f)
    return point(_re(p) / f, _im(p) / f)


def sca_pro(p1, p2):
    return _re(p1) * _re(p2) + _im(p1) * _im(p2)


def vec_pro(p1, p2):
    return _re(p1) * _im(p2) - _im(p1) * _re(p2)


def dist_xy(p1, p2):
    return sub(p2, p1)


def dist_man(p1, p2):
    d = sub(p2, p1)
    return _re(d) + _im(d)


def dot_abs(p) -> float:
    x = float(_re(p))
    y = float(_im(p))
    return math.sqrt(x * x + y * y)


def dist2(p1, p2) -> float:
    dx = _re(p2) - _re(p1)
    dy = _im(p2) - _im(p1)
    return float(dx * dx + dy * dy)


def dist(p1, p2) -> float:
    return dot_abs(sub(p2, p1))


def unit_vec(p1, p2=None):
    if p2 is not None:
        p1 = sub(p2, p1)
    d = dot_abs(p1)
    return div_scalar(p1, F32(d)) if d > 0.0 else p1


def projpt(s1, s2, px):
    d12 = sub(s2, s1)
    d1x = sub(px, s1)
    dlen2 = F32(dist2(s1, s2))
    if dlen2 == 0:
        return F32(0.0)
    return sca_pro(d12, d1x) / dlen2


def distpt(s1, s2, px):
    d12 = sub(s2, s1)
    d1x = sub(px, s1)
    dlen = F32(dist(s1, s2))
    if dlen == 0:
        return F32(dist(s1, px))
    return vec_pro(d12, d1x) / dlen


def distptseg(s1, s2, px):
    proj = projpt(s1, s2, px)
    if proj <= 0:
        return F32(dist(s1, px))
    if proj >= 1:
        return F32(dist(s2, px))
    return distpt(s1, s2, px)


def ang(p1, p2):
    d = sub(p2, p1)
    return F32(math.atan2(float(_im(d)), float(_re(d))))


def angdif(p1, p2, q1=None, q2=None):
    if q1 is not None:
        return angdif(sub(p2, p1), sub(q2, q1))
    return F32(math.atan2(float(vec_pro(p1, p2)), float(sca_pro(p1, p2))))


def rotate(p, angle):
    """p rotated about the origin by angle (radians, counterclockwise)"""
    a = float(F32(angle))
    sincos = point(F32(math.sin(a)), F32(math.cos(a)))
    return point(vec_pro(p, sincos), sca_pro(p, sincos))


def rotate_about(p1, p2, angle):
    """p2 rotated about p1"""
    return add(p1, rotate(sub(p2, p1), angle))
