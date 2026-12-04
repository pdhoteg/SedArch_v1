"""Slope and wave dispersion of sediment (diffusion)."""

from __future__ import annotations

import sys

import numpy as np

from ..core.grid_ops import (get_adjacent_delt4, interpolate_value,
                             is_all_zero, map_matrix_from_curve,
                             max_curve_val, max_element)
from ..core.sediment_column import SedColumn

F32 = np.float32
_ZERO = F32(0.0)
_ONE = F32(1.0)
_IXDIF = (-1, 0, 1, 0)
_IYDIF = (0, -1, 0, 1)

try:  # compiled increments (same results); plain Python without numba
    from . import _dispersion_nb as _nb
except ImportError:  # pragma: no cover
    _nb = None


class Increments:
    """Runs dispersion increments on a ColumnGrid.

    With numba the columns are packed into one float32 array for the
    increments and the layers that changed are copied back by finish()."""

    def __init__(self, columns, coeffs_map):
        self.columns = columns
        self.packed = (_nb is not None and coeffs_map is not None and
                       coeffs_map.dtype == F32 and SedColumn.nsed > 0)
        if not self.packed:
            return
        cols = columns.cols
        n = len(cols)
        nlay = np.array([len(c.layers) for c in cols], np.int64)
        self.nlay = nlay
        self.sed = np.zeros((n, int(nlay.max()), SedColumn.nsed), F32)
        for c, col in enumerate(cols):
            self.sed[c, :nlay[c]] = col.layers
        self.lowest = nlay - 1
        self.trans = np.ascontiguousarray(SedColumn.trans_, F32)
        self.iord = np.array(SedColumn.iord_, np.int64)

    def step(self, topused, coeffs_map, coeff, merge=True):
        if not self.packed or topused.dtype != F32 or \
                coeffs_map.dtype != F32:
            if self.packed:  # not expected: go back to the columns
                self.finish()
            return dispersion_increment(topused, self.columns, coeffs_map,
                                        coeff, merge)
        topnew = _nb.increment(topused, self.sed, self.nlay, self.lowest,
                               coeffs_map, coeffs_map.size > 0, F32(coeff),
                               self.trans, self.iord, F32(1.0e30), merge)
        _check_finite(topnew, topused)
        return topnew

    def finish(self):
        """Copy the changed layers back into the columns"""
        if not self.packed:
            return
        self.packed = False
        sed = self.sed
        for c, col in enumerate(self.columns.cols):
            layers = col.layers
            for k in range(int(self.lowest[c]), int(self.nlay[c])):
                layers[k][:] = sed[c, k]


def count_node_types(top):
    """(inflows, outflows, nodes with outflows and no inflows)"""
    nx, ny = top.shape
    numunin = np.zeros((nx, ny), np.int32)
    numunou = np.zeros((nx, ny), np.int32)
    nodes = []
    # Vectorised counts, same as num_io_flows per node
    c = top
    nin = np.zeros((nx, ny), np.int32)
    nou = np.zeros((nx, ny), np.int32)
    d = c[:-1, :] - c[1:, :]  # left neighbour - node, for nodes 1..nx-1
    nin[1:, :] += d > 0
    nou[1:, :] += d < 0
    d = c[:, :-1] - c[:, 1:]  # bottom neighbour - node
    nin[:, 1:] += d > 0
    nou[:, 1:] += d < 0
    d = c[1:, :] - c[:-1, :]  # right neighbour - node
    nin[:-1, :] += d > 0
    nou[:-1, :] += d < 0
    d = c[:, 1:] - c[:, :-1]  # top neighbour - node
    nin[:, :-1] += d > 0
    nou[:, :-1] += d < 0
    numunin[:] = nin
    numunou[:] = nou
    start = (nou > 0) & (nin == 0)
    for iy in range(ny):
        for ix in np.nonzero(start[:, iy])[0]:
            nodes.append((int(ix), iy))
    return numunin, numunou, nodes


def disperse_sediment(top, columns, cellside, timebeg, timeend,
                      time_sealevel_curve, disp_factor, level_disp_curve,
                      time_disp_curve, disp_map, err=sys.stderr) -> bool:
    """Move sediments according to dispersion (top and columns in place)"""
    numgroups = len(disp_factor)
    if (len(level_disp_curve) != numgroups or
            len(time_disp_curve) != numgroups or
            disp_map.shape[2] != numgroups):
        print('ERROR: DISPERSION module: Incompatible number of parameters',
              file=err)
        return False
    if is_all_zero(disp_factor):
        return True
    timebeg = F32(timebeg)
    timeend = F32(timeend)
    cellside = F32(cellside)
    timeinc = timeend - timebeg
    time = (timebeg + timeend) / F32(2.0)
    sealev_start = interpolate_value(time_sealevel_curve, timebeg, 0.0)
    sealev_end = interpolate_value(time_sealevel_curve, timeend, 0.0)
    scoeff = F32(100.0)

    max_disp_sum = _ZERO
    for g in range(numgroups):
        max_disp_level = max_curve_val(level_disp_curve[g])
        if max_disp_level <= 0:
            max_disp_level = _ONE
        max_disp_map = max_element(disp_map[:, :, g])
        if max_disp_map <= 0:
            max_disp_map = _ONE
        factor = F32(disp_factor[g]) * \
            interpolate_value(time_disp_curve[g], time, 1.0)
        max_disp_sum = max_disp_sum + factor * max_disp_level * max_disp_map
    numinct = int(F32(4) * timeinc * scoeff * SedColumn.max_trans() *
                  max_disp_sum / (cellside * cellside))
    if numinct < 5:
        numinct = 5
    coeff = timeinc * scoeff / (cellside * cellside * F32(numinct))

    columns.add_empty_layer()
    columns.add_empty_layer()

    def group_map(g, sealevelused):
        if len(level_disp_curve[g]):
            gm = (top - sealevelused).astype(F32)
            map_matrix_from_curve(level_disp_curve[g], gm)
        else:
            gm = np.ones(top.shape, F32)
        if disp_map.size:
            gm *= disp_map[:, :, g]
        if len(time_disp_curve[g]):
            gm *= interpolate_value(time_disp_curve[g], time, 1.0)
        gm *= F32(disp_factor[g])
        return gm

    fixed = [None] * numgroups
    all_fixed = True
    for g in range(numgroups):
        if not len(level_disp_curve[g]):
            fixed[g] = group_map(g, _ZERO)
        else:
            all_fixed = False

    topnew = top.copy()
    coeffs_map = None
    incs = None
    fnum = F32(numinct)
    for inct in range(numinct):
        sealevelused = sealev_start + (sealev_end - sealev_start) / fnum * \
            (F32(inct) + F32(0.5))
        if inct == 0 or not all_fixed:
            coeffs_map = np.zeros(top.shape, F32)
            for g in range(numgroups):
                if fixed[g] is not None:
                    coeffs_map += fixed[g]
                else:
                    coeffs_map += group_map(g, sealevelused)
        if incs is None:
            incs = Increments(columns, coeffs_map)
        topnew = incs.step(topnew, coeffs_map, coeff)
    if incs is not None:
        incs.finish()

    columns.remove_top_layer()
    topnew -= top
    top += topnew
    return True


def disperse_by_waves(top, columns, cellside, timebeg, timeend,
                      time_sealevel_curve, wave_sed_factor,
                      wave_erg_map) -> bool:
    """Move sediments according to wave energy (top and columns in place)"""
    timebeg = F32(timebeg)
    timeend = F32(timeend)
    cellside = F32(cellside)
    wave_sed_factor = F32(wave_sed_factor)
    timeinc = timeend - timebeg
    scoeff = F32(100.0)
    emax = wave_erg_map.max() if wave_erg_map.size else F32('nan')
    max_disp_sum = emax * wave_sed_factor
    with np.errstate(invalid='ignore', over='ignore'):
        val = F32(4) * timeinc * scoeff * SedColumn.max_trans() * \
            max_disp_sum / (cellside * cellside)
    numinct = int(val) if np.isfinite(val) else 0
    if numinct < 5:
        numinct = 5
    coeff = timeinc * scoeff / (cellside * cellside * F32(numinct))

    columns.add_empty_layer()
    columns.add_empty_layer()
    if not wave_erg_map.size:
        return False
    coeffs_map = wave_erg_map
    topnew = wave_erg_map.copy()
    c = coeff * wave_sed_factor
    incs = Increments(columns, coeffs_map)
    for _ in range(numinct):
        topnew = incs.step(topnew, coeffs_map, c)
    incs.finish()
    columns.remove_top_layer()
    topnew -= wave_erg_map
    top += topnew
    return True


def dispersion_increment(topused, columns, coeffs_map, coeff, merge=True):
    """One increment of sediment movement; returns the new top.

    Nodes are processed from the highest down: a node is processed once all
    its inflows are; it erodes what its outflows carry (in proportion to the
    level differences) and deposits it into the top layer of its lower
    neighbours."""
    nx, ny = topused.shape
    topnew = topused.copy()
    numunin, numunou, nodestodo = count_node_types(topused)
    nsed = SedColumn.nsed
    load = np.zeros(nsed, F32)
    coeff = F32(coeff)
    hascoeffs = coeffs_map is not None and coeffs_map.size > 0
    cols = columns.cols
    cnx = columns.nx
    rounds = 0
    while nodestodo:
        nodesnext = []
        for ix, iy in nodestodo:
            coeff_center = coeffs_map[ix, iy] if hascoeffs else _ONE
            diff4 = get_adjacent_delt4(topused, ix, iy)
            equiv4 = [d * coeff * coeff_center if d < 0 else _ZERO
                      for d in diff4]
            equivtot = equiv4[0] + equiv4[1] + equiv4[2] + equiv4[3]
            load[:] = 0
            if equivtot < 0:
                topnew[ix, iy] += cols[iy * cnx + ix].erode(load, -equivtot,
                                                            True)
            for it in range(4):
                if diff4[it] >= 0:
                    continue
                iyto = iy + _IYDIF[it]
                ixto = ix + _IXDIF[it]
                if iyto < 0 or iyto >= ny or ixto < 0 or ixto >= nx:
                    continue
                if equivtot < 0:
                    partial = load * (equiv4[it] / equivtot)
                    topnew[ixto, iyto] += \
                        cols[iyto * cnx + ixto].deposit_all(partial)
                if numunin[ixto, iyto] > 0:
                    numunin[ixto, iyto] -= 1
                if numunin[ixto, iyto] == 0 and numunou[ixto, iyto] > 0:
                    nodesnext.append((ixto, iyto))
            numunou[ix, iy] = 0
        nodestodo = nodesnext
        rounds += 1

    _check_finite(topnew, topused)

    if merge:
        columns.merge_top_layer()
    return topnew


def _check_finite(topnew, topused):
    bad = ~np.isfinite(topnew)
    if bad.any():
        # First non-number in column-major order (x fastest)
        idx = np.argwhere(bad.T)[0]
        irow, icol = int(idx[0]), int(idx[1])
        print(f'WARNING: dispersion: top has a non-number at row {irow}, '
              f'column {icol}', file=sys.stderr)
        print('  Reduce dispersion factor', file=sys.stderr)
        topnew[icol, irow] = topused[icol, irow]
