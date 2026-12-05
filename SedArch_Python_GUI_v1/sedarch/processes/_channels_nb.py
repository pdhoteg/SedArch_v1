"""Compiled (numba) channel profile iterations.

Same operations as the loop in channels.advance_channel(), in the same
order: each node first gets the flow from upstream, then loses the flow
downstream. The results are the same bit for bit.
"""

from __future__ import annotations

import numpy as np

from ..numerics import REAL
from numba import njit


@njit(cache=True)
def profile_iterations(profile, niter, first, c):
    """profile (changed in place) after niter iterations; c is the
    double factor fact_joint * 0.5"""
    n = profile.shape[0]
    pn = profile.copy()
    yt = np.empty(max(n - 1, 0), REAL)
    for _ in range(niter):
        pn[0] = pn[0] + first
        for j in range(n - 1):
            yt[j] = REAL(c * np.float64(profile[j] - profile[j + 1]))
        for j in range(1, n):
            pn[j] = pn[j] + yt[j - 1]
        for j in range(n - 1):
            pn[j] = pn[j] - yt[j]
        for j in range(n):
            profile[j] = pn[j]
