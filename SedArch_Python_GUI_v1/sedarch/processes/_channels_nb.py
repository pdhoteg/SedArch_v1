"""Compiled (numba) channel profile iterations.

Same operations as the loop in channels.advance_channel(), in the same
order: the level differences are float32, scaled in double and rounded to
float32; each node first gets the flow from upstream, then loses the flow
downstream. The results are the same bit for bit.
"""

from __future__ import annotations

import numpy as np
from numba import njit


@njit(cache=True)
def profile_iterations(profile, niter, first, c):
    """profile (float32, changed in place) after niter iterations; c is the
    double factor fact_joint * 0.5"""
    n = profile.shape[0]
    pn = profile.copy()
    yt = np.empty(max(n - 1, 0), np.float32)
    for _ in range(niter):
        pn[0] = pn[0] + first
        for j in range(n - 1):
            yt[j] = np.float32(c * np.float64(profile[j] - profile[j + 1]))
        for j in range(1, n):
            pn[j] = pn[j] + yt[j - 1]
        for j in range(n - 1):
            pn[j] = pn[j] - yt[j]
        for j in range(n):
            profile[j] = pn[j]
