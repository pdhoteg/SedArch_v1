"""C number conversion (strtod, strtof, atoi) and %g number output."""

from __future__ import annotations

import math
import re

import numpy as np

_DEC = re.compile(r'[ \t\n\v\f\r]*([+-]?)(?:'
                  r'(0[xX](?:[0-9a-fA-F]+\.?[0-9a-fA-F]*|\.[0-9a-fA-F]+)'
                  r'(?:[pP][+-]?[0-9]+)?)'
                  r'|((?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)'
                  r'|([iI][nN][fF](?:[iI][nN][iI][tT][yY])?)'
                  r'|([nN][aA][nN](?:\([0-9A-Za-z_]*\))?))')
_EXP_ONLY = re.compile(r'[eE][+-]?[0-9]+')


def strtod_prefix(s: str):
    """C strtod: (value, number of characters used); (0.0, 0) if none"""
    m = _DEC.match(s)
    if not m:
        return 0.0, 0
    sign = -1.0 if m.group(1) == '-' else 1.0
    if m.group(2):
        t = m.group(2)
        if 'p' not in t and 'P' not in t:
            t += 'p0'
        v = float.fromhex(t)
    elif m.group(3) is not None:
        v = float(m.group(3))
    elif m.group(4):
        v = math.inf
    else:
        v = math.nan
    return sign * v, m.end()


def strtod(s: str) -> float:
    return strtod_prefix(s)[0]


def strtof(s: str) -> np.float32:
    """C strtof (correctly rounded to float)"""
    v, n = strtod_prefix(s)
    return _round_to_float(s, v, n)


def _round_to_float(s, v, n):
    # Decimal string -> float: correctly rounded directly. Going through
    # double first can double-round; use the exact decimal value.
    if n == 0 or not math.isfinite(v) or v == 0.0:
        return np.float32(v)
    from fractions import Fraction
    t = s[:n].strip()
    try:
        if t.lstrip('+-')[:2].lower() == '0x':
            exact = Fraction(v)
        else:
            exact = Fraction(t)
    except (ValueError, ZeroDivisionError):
        exact = Fraction(v)
    f = np.float32(v)
    # Check neighbours of the double-rounded value
    best = f
    besterr = abs(Fraction(float(f)) - exact) if math.isfinite(f) else None
    for c in (np.nextafter(f, np.float32(-np.inf)),
              np.nextafter(f, np.float32(np.inf))):
        if not math.isfinite(c):
            continue
        err = abs(Fraction(float(c)) - exact)
        if besterr is None or err < besterr or (
                err == besterr and (int(c.view(np.uint32)) & 1) == 0):
            best, besterr = c, err
    return np.float32(best)


def atoi(s: str) -> int:
    m = re.match(r'[ \t\n\v\f\r]*([+-]?[0-9]+)', s)
    return int(m.group(1)) if m else 0


def fmt_g(val, prec=6) -> str:
    """A float in the default %g format (6 digits)"""
    v = float(val)
    if math.isnan(v):
        return '-nan' if math.copysign(1.0, v) < 0 else 'nan'
    if math.isinf(v):
        return '-inf' if v < 0 else 'inf'
    return '%.*g' % (prec, v)


def is_number(s: str) -> bool:
    """GridReader isNumber: strtod consumes the whole string"""
    v, n = strtod_prefix(s)
    return n == len(s)
