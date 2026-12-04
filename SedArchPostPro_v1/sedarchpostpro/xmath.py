"""Element-wise math of the C library on float32 arrays.

The transcendental functions are evaluated in double precision by the C
library (as in the other SedArch programs) and rounded to float, so the
results do not depend on the vectorized implementations of numpy.
"""
from __future__ import annotations

import math

import numpy as np

F32 = np.float32


def _log(x):
    if x > 0.0:
        return math.log(x)
    if x == 0.0:
        return -math.inf
    return math.nan


def _exp(x):
    try:
        return math.exp(x)
    except OverflowError:
        return math.inf


def _pow(a, b):
    try:
        return math.pow(a, b)
    except ZeroDivisionError:
        return math.inf
    except ValueError:
        if a == 0.0 and b < 0:
            return math.inf
        return math.nan
    except OverflowError:
        return math.inf


_vlog = np.frompyfunc(_log, 1, 1)
_vexp = np.frompyfunc(_exp, 1, 1)
_vpow = np.frompyfunc(_pow, 2, 1)


def flog(a):
    """(float) log((double) a)"""
    return np.asarray(_vlog(np.asarray(a, np.float64)), np.float64).astype(F32)


def fexp(a):
    """(float) exp((double) a)"""
    return np.asarray(_vexp(np.asarray(a, np.float64)), np.float64).astype(F32)


def fpow(a, b):
    """(float) pow((double) a, (double) b)"""
    return np.asarray(_vpow(np.asarray(a, np.float64),
                            np.asarray(b, np.float64)),
                      np.float64).astype(F32)
