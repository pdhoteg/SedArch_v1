"""Vertical tectonics."""

from __future__ import annotations

from ..core.grid_ops import add_multiply, interpolate_value
from ..numerics import REAL


def update_tectonics(tectonics, timebeg, timeend, groups):
    """Add the uplift of this step of the tectonics groups
    (config.TectonicsGroup) to tectonics (in place)"""
    timebeg = REAL(timebeg)
    timeend = REAL(timeend)
    time = (timebeg + timeend) / REAL(2.0)
    timeinc = timeend - timebeg
    for g in groups:
        factor = REAL(g.factor) * timeinc * \
            interpolate_value(g.time_curve, time, 1.0)
        if factor == 0:
            continue
        if g.map is not None:
            add_multiply(tectonics, g.map, factor)
        else:
            tectonics += factor
