"""Sediment columns packed into one array, and the column operations on it.

pack() copies the layers of a ColumnGrid into sed[c, layer, is] (c = iy *
nx + ix) with nlay[c] layers in column c and room for `extra` more;
unpack() copies them back. The col_* kernels do what the SedColumn methods
of the same name do, in the same order, so the results are the same bit
for bit; they are compiled with numba when it is installed (sedarch._jit).
"""

from __future__ import annotations

import numpy as np

from .._jit import njit
from ..numerics import REAL
from .sediment_column import SedColumn


class Packed:
    """The columns of a ColumnGrid as one array"""

    def __init__(self, columns, extra=0):
        self.columns = columns
        cols = columns.cols
        n = len(cols)
        nsed = SedColumn.nsed
        self.nlay = np.array([len(c.layers) for c in cols], np.int64)
        maxlay = int(self.nlay.max()) if n else 0
        self.sed = np.zeros((n, maxlay + extra, nsed), REAL)
        for c, col in enumerate(cols):
            self.sed[c, :self.nlay[c]] = col.layers
        self.trans = np.ascontiguousarray(SedColumn.trans_, REAL)
        self.iord = np.array(SedColumn.iord_, np.int64)
        self.nsed = nsed

    def unpack(self):
        """Copy the layers back into the columns"""
        sed, nlay = self.sed, self.nlay
        for c, col in enumerate(self.columns.cols):
            col.layers = list(sed[c, :nlay[c]].copy())


@njit
def col_sum(sed, nsed):
    total = REAL(0.0)
    for i in range(nsed):
        total = total + sed[i]
    return total


@njit
def col_equiv(sed, trans, nsed):
    equiv = REAL(0.0)
    for i in range(nsed):
        equiv = equiv + sed[i] / trans[i]
    return equiv


@njit
def col_normalize(sed, nsed):
    norm = sed.copy()
    total = col_sum(sed, nsed)
    if total <= 0:
        return norm
    f = REAL(1.0) / total
    for i in range(nsed):
        norm[i] = norm[i] * f
    return norm


@njit
def col_trans_mean(sed, trans, nsed):
    normfrac = col_normalize(sed, nsed)
    fnum = REAL(1.0)
    fdenom = REAL(0.0)
    for i in range(nsed):
        fnum = fnum * trans[i]
        term = normfrac[i]
        for j in range(nsed):
            if j != i:
                term = term * trans[j]
        fdenom = fdenom + term
    if fnum == 0:
        return REAL(0.0)
    if fdenom <= 0:
        return REAL(0.0)
    return fnum / fdenom


@njit
def col_is_empty(sed, nsed):
    for i in range(nsed):
        if sed[i] != 0:
            return False
    return True


@njit
def col_remove(top, load, equiv, trans, iord, nsed):
    """SedColumn.remove: (transferred, equiv left)"""
    transferred = REAL(0.0)
    ind = nsed
    while ind != 0 and equiv > 0:
        ind -= 1
        k = iord[ind]
        tr = trans[k]
        s = top[k]
        if s / tr > equiv:
            take = equiv * tr
            top[k] = s - take
            load[k] = load[k] + take
            transferred = transferred - take
            equiv = REAL(0.0)
            break
        equiv = equiv - s / tr
        load[k] = load[k] + s
        transferred = transferred - s
        top[k] = REAL(0.0)
    return transferred, equiv


@njit
def col_erode(col, nlay, load, equiv, useextratop, erodmax, trans, iord,
              nsed):
    """SedColumn.erode on col[0:nlay]: minus the thickness removed"""
    one = REAL(1.0)
    transferred = REAL(0.0)
    layer = nlay
    if useextratop:
        layer -= 1
        transferred, equiv = col_remove(col[layer], load, equiv, trans, iord,
                                        nsed)
        if equiv == 0:
            return transferred
    while layer != 0:
        layer -= 1
        sed = col[layer]
        if layer > 0 and col_is_empty(sed, nsed):
            continue
        eqthick = col_equiv(sed, trans, nsed)
        thick = col_sum(sed, nsed)
        if eqthick > equiv:
            if layer == 0:
                transmean = col_trans_mean(sed, trans, nsed)
                totalload = equiv * transmean
                if -(transferred - totalload) > erodmax:
                    totalload = erodmax + transferred
                transferred = transferred - totalload
                basefrac = col_normalize(sed, nsed)
                for i in range(nsed):
                    load[i] = load[i] + basefrac[i] * totalload
            else:
                frac = equiv / eqthick
                if -(transferred - thick * frac) > erodmax and thick > 0:
                    frac = (erodmax + transferred) / thick
                transferred = transferred - thick * frac
                f1 = one - frac
                for i in range(nsed):
                    load[i] = load[i] + sed[i] * frac
                    sed[i] = sed[i] * f1
            break
        frac = one
        if -(transferred - thick) > erodmax and thick > 0:
            frac = (erodmax + transferred) / thick
        equiv = equiv - eqthick * frac
        for i in range(nsed):
            load[i] = load[i] + sed[i] * frac
        transferred = transferred - thick * frac
        f1 = one - frac
        for i in range(nsed):
            sed[i] = sed[i] * f1
    return transferred


@njit
def col_deposit(top, load, equiv, deposmax, trans, nsed):
    """SedColumn.deposit into the top layer: (transferred, equiv left)"""
    one = REAL(1.0)
    transferred = REAL(0.0)
    sumequiv = col_equiv(load, trans, nsed)
    if sumequiv <= 0:
        return REAL(0.0), equiv
    if equiv <= 0:
        return REAL(0.0), equiv
    fracdepo = equiv / sumequiv
    if fracdepo < one:
        for i in range(nsed):
            tr = trans[i]
            if load[i] / tr < equiv:
                transis = load[i] * fracdepo
                if transferred + transis > deposmax:
                    transis = deposmax - transferred
                top[i] = top[i] + transis
                transferred = transferred + transis
                load[i] = load[i] - transis
                equiv = equiv - transis / tr
            else:
                transis = equiv * tr
                if transferred + transis > deposmax:
                    transis = deposmax - transferred
                top[i] = top[i] + transis
                transferred = transferred + transis
                load[i] = load[i] - transis
                equiv = equiv - transis / tr
                break
        if equiv < 0:
            equiv = REAL(0.0)
    else:
        totalload = col_sum(load, nsed)
        frac = one
        if deposmax < totalload and totalload > 0:
            frac = deposmax / totalload
        for i in range(nsed):
            tr = trans[i]
            lf = load[i] * frac
            equiv = equiv - lf / tr
            top[i] = top[i] + lf
            transferred = transferred + lf
            load[i] = load[i] * (one - frac)
    return transferred, equiv


@njit
def col_erode_thickness(col, nlay, load, thickness, nsed):
    """SedColumn.erode_thickness on col[0:nlay]: (layers left, thickness
    left)"""
    one = REAL(1.0)
    layer = nlay
    while layer > 1 and thickness > 0:
        layer -= 1
        sed = col[layer]
        thicklayer = col_sum(sed, nsed)
        if thicklayer <= 0:
            nlay -= 1
        elif thicklayer <= thickness:
            thickness = thickness - thicklayer
            for i in range(nsed):
                load[i] = load[i] + sed[i]
            nlay -= 1
        else:
            frac = thickness / thicklayer
            for i in range(nsed):
                load[i] = load[i] + sed[i] * frac
            f1 = one - frac
            for i in range(nsed):
                sed[i] = sed[i] * f1
            thickness = REAL(0.0)
    if thickness > 0:
        sed = col[0]
        total = col_sum(sed, nsed)
        if total > 0:
            for i in range(nsed):
                load[i] = load[i] + sed[i] / total * thickness
            thickness = REAL(0.0)
    return nlay, thickness


@njit
def col_deposit_all(top, load, nsed):
    """SedColumn.deposit_all into the top layer: the thickness deposited"""
    transferred = col_sum(load, nsed)
    for i in range(nsed):
        top[i] = top[i] + load[i]
        load[i] = REAL(0.0)
    return transferred


@njit
def merge_top_layers(sed, nlay, nsed):
    """ColumnGrid.merge_top_layer on every column"""
    for c in range(sed.shape[0]):
        n = nlay[c]
        if n <= 1:
            continue
        for i in range(nsed):
            sed[c, n - 2, i] = sed[c, n - 2, i] + sed[c, n - 1, i]
            sed[c, n - 1, i] = REAL(0.0)
