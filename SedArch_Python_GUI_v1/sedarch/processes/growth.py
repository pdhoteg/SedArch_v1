"""In-situ growth of sediment (carbonates, aggradation)."""

from __future__ import annotations

import numpy as np

from ..core.grid_ops import (interpolate_value, interpolate_values,
                             max_curve_rate)
from ..core.sediment_column import SedColumn
from ..numerics import REAL



def grow_sediment(top, columns, timebeg, timeend, sealevel_curve, groups,
                  erg_map) -> bool:
    """Grow or accumulate sediments in situ (top and columns in place) for
    the growth groups (config.GrowthGroup); erg_map is the wave energy
    (used by the energy curves) or an empty grid. The nodes are processed
    together; every node gets the same operations in the same
    order."""
    timebeg = REAL(timebeg)
    timeend = REAL(timeend)
    timeinc = timeend - timebeg
    timeavg = (timebeg + timeend) / REAL(2.0)
    factors = [REAL(0) + REAL(g.factor) * timeinc *
               interpolate_value(g.time_curve, timeavg, 1.0) for g in groups]
    nsed = SedColumn.nsed
    nx, ny = top.shape
    numinct = 100
    topmin = top.min()
    topmax = top.max()
    toprange = topmax - topmin
    if toprange > 0:
        ncells = max(nx, ny)
        searate = max_curve_rate(sealevel_curve)
        numinct = int(REAL(ncells) * searate * timeinc / toprange * REAL(2))
    numinct = min(max(numinct, 1), 1000)

    useerg = erg_map is not None and erg_map.shape == (nx, ny)
    maps = [g.map if g.map is not None and g.map.shape == (nx, ny) else None
            for g in groups]
    ids = [int(REAL(g.sed_id) + REAL(0.5)) - 1 for g in groups]

    # Top layers of all columns (only growth changes them meanwhile)
    tops = np.empty((nx, ny, nsed), REAL)
    for iy in range(ny):
        for ix in range(nx):
            tops[ix, iy] = columns(ix, iy).layers[-1]

    ergfac = [interpolate_values(g.energy_curve, erg_map, 1.0)
              if useerg else None for g in groups]
    fnum = REAL(numinct)
    for inct in range(numinct):
        time = timebeg + timeinc / fnum * (REAL(inct) + REAL(0.5))
        sea = interpolate_value(sealevel_curve, time, 0.0)
        rel_level = top - sea
        load = np.zeros((nsed, nx, ny), REAL)
        for ig, g in enumerate(groups):
            load_group = np.full((nx, ny), factors[ig] / fnum, REAL)
            load_group *= interpolate_values(g.level_curve, rel_level, 1.0)
            if maps[ig] is not None:
                load_group *= maps[ig]
            if useerg:
                load_group *= ergfac[ig]
            load[ids[ig]] += load_group
        totalload = np.zeros((nx, ny), REAL)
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
