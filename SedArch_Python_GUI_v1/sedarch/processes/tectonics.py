"""Vertical tectonics."""

from __future__ import annotations

import numpy as np

from ..core.grid_ops import add_multiply, interpolate_value

F32 = np.float32


def update_tectonics(tectonics, timebeg, timeend, tect_factor, tect_map,
                     time_tect_curve) -> bool:
    """Add the uplift of this step to tectonics (in place)"""
    if len(tect_factor) != tect_map.shape[2]:
        return False
    if len(tect_factor) != len(time_tect_curve):
        return False
    timebeg = F32(timebeg)
    timeend = F32(timeend)
    time = (timebeg + timeend) / F32(2.0)
    timeinc = timeend - timebeg
    for igroup in range(len(tect_factor)):
        factor = F32(tect_factor[igroup]) * timeinc * \
            interpolate_value(time_tect_curve[igroup], time, 1.0)
        if factor == 0:
            continue
        sl = tect_map[:, :, igroup]
        if sl.size:
            add_multiply(tectonics, sl, factor)
        else:
            tectonics += factor
    return True
