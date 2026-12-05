"""Compilation of the loop kernels.

`njit` compiles a function with numba when numba is installed; without it
the function runs as plain Python (slower, same results). Kernels written
for it keep every float in the engine's type: numerics.REAL(...) around
literals and integers, as numba turns int * float32 into float64.
"""

from __future__ import annotations

try:
    import numba as _numba
except ImportError:  # pragma: no cover
    _numba = None

HAVE_NUMBA = _numba is not None


def njit(fn):
    if _numba is None:
        return fn
    return _numba.njit(cache=True)(fn)
