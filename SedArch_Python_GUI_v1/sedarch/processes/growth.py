"""In-situ growth of sediment (carbonates, aggradation)."""

from __future__ import annotations

import sys

import numpy as np

from ..core.grid_ops import (interpolate_value, interpolate_values,
                             max_curve_rate)
from ..core.sediment_column import SedColumn

F32 = np.float32


def grow_sediment(top, columns, timebeg, timeend, time_sealevel_curve,
                  growth_factor, growth_sed_id, level_growth_curve,
                  growth_map, time_growth_curve, erg_growth_curve, erg_map,
                  clarity_growth_curve, clarity_map, err=sys.stderr) -> bool:
    """Grow or accumulate sediments in situ (top and columns in place).
    The nodes are processed together; every node gets the same float32
    operations in the same order."""
    timebeg = F32(timebeg)
    timeend = F32(timeend)
    timeinc = timeend - timebeg
    timeavg = (timebeg + timeend) / F32(2.0)
    numgroups = len(growth_factor)
    if (len(growth_sed_id) != numgroups or
            len(level_growth_curve) != numgroups or
            growth_map.shape[2] != numgroups or
            len(time_growth_curve) != numgroups or
            len(erg_growth_curve) != numgroups or
            len(clarity_growth_curve) != numgroups):
        print('ERROR: GROWTH module: Incompatible number of parameters',
              file=err)
        return False
    factors = [F32(0) + F32(growth_factor[g]) * timeinc *
               interpolate_value(time_growth_curve[g], timeavg, 1.0)
               for g in range(numgroups)]
    nsed = SedColumn.nsed
    nx, ny = top.shape
    numinct = 100
    topmin = top.min()
    topmax = top.max()
    toprange = topmax - topmin
    if toprange > 0:
        ncells = max(nx, ny)
        searate = max_curve_rate(time_sealevel_curve)
        numinct = int(F32(ncells) * searate * timeinc / toprange * F32(2))
    numinct = min(max(numinct, 1), 1000)

    usemap = growth_map.shape[2] > 0 and growth_map.shape[:2] == (nx, ny)
    useerg = erg_map is not None and erg_map.shape == (nx, ny)
    ids = [int(F32(growth_sed_id[g]) + F32(0.5)) - 1 for g in range(numgroups)]

    # Top layers of all columns (only growth changes them meanwhile)
    tops = np.empty((nx, ny, nsed), F32)
    for iy in range(ny):
        for ix in range(nx):
            tops[ix, iy] = columns(ix, iy).layers[-1]

    ergfac = [interpolate_values(erg_growth_curve[g], erg_map, 1.0)
              if useerg else None for g in range(numgroups)]
    fnum = F32(numinct)
    for inct in range(numinct):
        time = timebeg + timeinc / fnum * (F32(inct) + F32(0.5))
        sea = interpolate_value(time_sealevel_curve, time, 0.0)
        rel_level = top - sea
        load = np.zeros((nsed, nx, ny), F32)
        for g in range(numgroups):
            load_group = np.full((nx, ny), factors[g] / fnum, F32)
            load_group *= interpolate_values(level_growth_curve[g],
                                             rel_level, 1.0)
            if usemap:
                load_group *= growth_map[:, :, g]
            if useerg:
                load_group *= ergfac[g]
            load[ids[g]] += load_group
        totalload = np.zeros((nx, ny), F32)
        for is_ in range(nsed):
            totalload += load[is_]
        mask = totalload >= 0
        for is_ in range(nsed):
            tops[:, :, is_][mask] += load[is_][mask]
        top[mask] += totalload[mask]

    for iy in range(ny):
        for ix in range(nx):
            columns(ix, iy).layers[-1][:] = tops[ix, iy]
    return True
