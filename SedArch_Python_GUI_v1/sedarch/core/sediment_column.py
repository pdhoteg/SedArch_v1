"""Sediment column: layers of sediment thicknesses.

A column holds, for every layer from the basement (layer 0) up, the
thickness (m) of each sediment type. All columns of a run share the
sediment types: their number and transportabilities are class-wide.

A layer or load is an array of numSediments() thicknesses; layers are
views that change the column in place.

Equivalent thickness: thickness divided by transportability, summed over
the sediment types (easily transported sediment counts less).
"""

from __future__ import annotations

import numpy as np
from ..numerics import REAL

_ZERO = REAL(0.0)
_ONE = REAL(1.0)


class SedColumn:
    nsed: int = 0
    trans_: np.ndarray = np.zeros(0, REAL)
    iord_: list = []

    __slots__ = ('layers',)

    def __init__(self, totalthick=0.0, fractions=None):
        n = SedColumn.nsed
        assert n > 0
        totalthick = REAL(totalthick)
        base = np.full(n, totalthick / REAL(n), REAL)
        if fractions is not None and len(fractions):
            fr = np.asarray(fractions, REAL)
            total = _ZERO
            for x in fr:
                total = total + x
            if total > 0:
                base = (fr / total * totalthick).astype(REAL)
        self.layers = [base]

    def copy(self):
        c = SedColumn.__new__(SedColumn)
        c.layers = [x.copy() for x in self.layers]
        return c

    # Sediment types

    @classmethod
    def reset_sediments(cls):
        cls.nsed = 0
        cls.trans_ = np.zeros(0, REAL)
        cls.iord_ = []

    @classmethod
    def set_num_sediments(cls, nsed):
        assert cls.nsed == 0 and nsed > 0
        cls.nsed = nsed
        cls.trans_ = np.array([100.0 * 2.0 ** i for i in range(nsed)], REAL)
        cls.iord_ = list(range(nsed))

    @classmethod
    def set_sed_trans_from_diam(cls, diam):
        d = np.asarray(diam, REAL)
        t = np.zeros(cls.nsed, REAL)
        for i in range(cls.nsed):
            if d[i] <= REAL(10000.0):
                t[i] = REAL(100.0 / float(d[i]) ** 0.30103)
            else:
                t[i] = REAL(62500.0) / d[i]
        cls.trans_ = t
        cls._make_iord()

    @classmethod
    def num_sediments(cls):
        return cls.nsed

    @classmethod
    def trans(cls, is_):
        return cls.trans_[is_]

    @classmethod
    def max_trans(cls):
        m = cls.trans_[0]
        for i in range(1, cls.nsed):
            if m < cls.trans_[i]:
                m = cls.trans_[i]
        return m

    @classmethod
    def scale_trans(cls, factor):
        cls.trans_ = (cls.trans_ * REAL(factor)).astype(REAL)

    @classmethod
    def _make_iord(cls):
        n = cls.nsed
        t = cls.trans_
        iord = list(range(n))
        for i in range(n):
            tmin = t[iord[i]]
            imin = i
            for j in range(i + 1, n):
                if t[iord[j]] < tmin:
                    tmin = t[iord[j]]
                    imin = j
            if imin != i:
                iord[i], iord[imin] = iord[imin], iord[i]
        cls.iord_ = iord

    # Layers

    def n_layers(self):
        return len(self.layers)

    def __getitem__(self, layer):
        return self.layers[layer]

    def sed_at(self, layer):
        if layer >= len(self.layers):
            return None
        return self.layers[layer]

    def sed_top(self):
        return self.layers[-1]

    def thick_at(self, layer):
        return SedColumn.sum(self.layers[layer])

    def thick_top(self):
        return SedColumn.sum(self.layers[-1])

    def eq_thick_at(self, layer):
        return SedColumn.equiv_of(self.layers[layer])

    def eq_thick_top(self):
        return SedColumn.equiv_of(self.layers[-1])

    def significant_top_frac(self, is_):
        layer = len(self.layers)
        while layer != 0:
            layer -= 1
            thick = self.thick_at(layer)
            if thick <= 0:
                continue
            return self.layers[layer][is_] / thick
        return _ONE / REAL(SedColumn.nsed)

    def resize(self, num, thick=0.0):
        n = SedColumn.nsed
        if num <= len(self.layers):
            del self.layers[num:]
        else:
            v = REAL(thick) / REAL(n)
            self.layers.extend(np.full(n, v, REAL)
                               for _ in range(num - len(self.layers)))

    def assign(self, num, thick=0.0):
        n = SedColumn.nsed
        v = REAL(thick) / REAL(n)
        self.layers = [np.full(n, v, REAL) for _ in range(num)]

    def push_back(self):
        self.layers.append(np.zeros(SedColumn.nsed, REAL))

    def remove_back(self):
        if len(self.layers) >= 2:
            self.layers.pop()

    def _is_empty_layer(self, layer):
        return not self.layers[layer].any()

    # Erosion, deposition

    def erode(self, load, equiv, useextratop, erodmax=1.0e30):
        """Erode equiv from the top down into load. Returns minus the
        thickness removed."""
        equiv = REAL(equiv)
        erodmax = REAL(erodmax)
        transferred = _ZERO
        layer = len(self.layers)
        if useextratop:
            layer -= 1
            transferred, equiv = self.remove(load, equiv)
            if equiv == 0:
                return transferred
        while layer != 0:
            layer -= 1
            if layer > 0 and self._is_empty_layer(layer):
                continue
            sed = self.layers[layer]
            eqthick = SedColumn.equiv_of(sed)
            thick = SedColumn.sum(sed)
            if eqthick > equiv:
                if layer == 0:
                    transmean = SedColumn.trans_mean(sed)
                    totalload = equiv * transmean
                    if -(transferred - totalload) > erodmax:
                        totalload = erodmax + transferred
                    transferred = transferred - totalload
                    basefrac = SedColumn.normalize(sed)
                    load += basefrac * totalload
                else:
                    frac = equiv / eqthick
                    if -(transferred - thick * frac) > erodmax and thick > 0:
                        frac = (erodmax + transferred) / thick
                    transferred = transferred - thick * frac
                    load += sed * frac
                    sed *= _ONE - frac
                break
            frac = _ONE
            if -(transferred - thick) > erodmax and thick > 0:
                frac = (erodmax + transferred) / thick
            equiv = equiv - eqthick * frac
            load += sed * frac
            transferred = transferred - thick * frac
            sed *= _ONE - frac
        return transferred

    def erode_all(self, thick):
        thick = REAL(thick)
        layer = len(self.layers)
        while layer > 1:
            layer -= 1
            thicklayer = self.thick_at(layer)
            if thicklayer <= 0:
                self.remove_back()
            elif thicklayer <= thick:
                thick = thick - thicklayer
                self.remove_back()
            else:
                frac = thick / thicklayer
                self.layers[layer] *= _ONE - frac
                break

    def erode_thickness(self, load, thickness):
        """Erode thickness into load; returns the thickness left"""
        thickness = REAL(thickness)
        layer = len(self.layers)
        while layer > 1 and thickness > 0:
            layer -= 1
            thicklayer = self.thick_at(layer)
            if thicklayer <= 0:
                self.remove_back()
            elif thicklayer <= thickness:
                thickness = thickness - thicklayer
                load += self.layers[layer]
                self.remove_back()
            else:
                frac = thickness / thicklayer
                sed = self.layers[layer]
                load += sed * frac
                sed *= _ONE - frac
                thickness = _ZERO
        if thickness > 0:
            sed = self.layers[0]
            total = SedColumn.sum(sed)
            if total > 0:
                load += sed / total * thickness
                thickness = _ZERO
        return thickness

    def remove(self, load, equiv):
        """Remove equiv from the top layer into load, finest first.
        Returns (minus the thickness removed, equiv left)."""
        equiv = REAL(equiv)
        transferred = _ZERO
        sedtop = self.layers[-1]
        trans = SedColumn.trans_
        iord = SedColumn.iord_
        ind = SedColumn.nsed
        while ind != 0 and equiv > 0:
            ind -= 1
            is_ = iord[ind]
            tr = trans[is_]
            s = sedtop[is_]
            if s / tr > equiv:
                take = equiv * tr
                sedtop[is_] = s - take
                load[is_] = load[is_] + take
                transferred = transferred - take
                equiv = _ZERO
                break
            equiv = equiv - s / tr
            load[is_] = load[is_] + s
            transferred = transferred - s
            sedtop[is_] = 0
        return transferred, equiv

    def deposit(self, load, equiv, deposmax=1e30):
        """Deposit equiv from load into the top layer, coarsest first.
        Returns (thickness deposited, equiv left)."""
        equiv = REAL(equiv)
        deposmax = REAL(deposmax)
        transferred = _ZERO
        sedtop = self.layers[-1]
        trans = SedColumn.trans_
        n = SedColumn.nsed
        sumequiv = SedColumn.equiv_of(load)
        if sumequiv <= 0:
            return _ZERO, equiv
        if equiv <= 0:
            return _ZERO, equiv
        fracdepo = equiv / sumequiv
        if fracdepo < _ONE:
            for is_ in range(n):
                tr = trans[is_]
                if load[is_] / tr < equiv:
                    transis = load[is_] * fracdepo
                    if transferred + transis > deposmax:
                        transis = deposmax - transferred
                    sedtop[is_] = sedtop[is_] + transis
                    transferred = transferred + transis
                    load[is_] = load[is_] - transis
                    equiv = equiv - transis / tr
                else:
                    transis = equiv * tr
                    if transferred + transis > deposmax:
                        transis = deposmax - transferred
                    sedtop[is_] = sedtop[is_] + transis
                    transferred = transferred + transis
                    load[is_] = load[is_] - transis
                    equiv = equiv - transis / tr
                    break
            if equiv < 0:
                equiv = _ZERO
        else:
            totalload = SedColumn.sum(load)
            frac = _ONE
            if deposmax < totalload and totalload > 0:
                frac = deposmax / totalload
            for is_ in range(n):
                tr = trans[is_]
                lf = load[is_] * frac
                equiv = equiv - lf / tr
                sedtop[is_] = sedtop[is_] + lf
                transferred = transferred + lf
                load[is_] = load[is_] * (_ONE - frac)
        return transferred, equiv

    def deposit_thickness(self, load, thickness, coarsefirst=True):
        """Returns (thickness deposited, thickness left)"""
        thickness = REAL(thickness)
        transferred = _ZERO
        if thickness <= 0:
            return transferred, thickness
        loadtotal = SedColumn.sum(load)
        if loadtotal <= 0:
            return transferred, thickness
        sedtop = self.layers[-1]
        n = SedColumn.nsed
        if coarsefirst:
            for is_ in range(n):
                li = load[is_]
                if li <= 0:
                    continue
                if thickness > li:
                    load[is_] = 0
                    sedtop[is_] = sedtop[is_] + li
                    thickness = thickness - li
                    transferred = transferred + li
                else:
                    fracdepo = thickness / li
                    transis = li * fracdepo
                    load[is_] = li - transis
                    sedtop[is_] = sedtop[is_] + transis
                    thickness = _ZERO
                    transferred = transferred + transis
                    break
        else:
            fracdepo = thickness / loadtotal
            if fracdepo > _ONE:
                fracdepo = _ONE
            for is_ in range(n):
                transis = load[is_] * fracdepo
                load[is_] = load[is_] - transis
                sedtop[is_] = sedtop[is_] + transis
                thickness = thickness - transis
                transferred = transferred + transis
        return transferred, thickness

    def deposit_all(self, load):
        sedtop = self.layers[-1]
        transferred = SedColumn.sum(load)
        sedtop += load
        load[:] = 0
        return transferred

    def aggrade(self, load):
        self.layers[-1] += load

    def new_top(self, oldtop, top, frac):
        delt = REAL(top) - REAL(oldtop)
        if delt <= 0:
            self.erode_all(-delt)
        else:
            self.layers[-1] += delt * np.asarray(frac, REAL)

    # Operations on one layer or load

    @staticmethod
    def sum(sed):
        total = _ZERO
        for x in sed:
            total = total + x
        return total

    @staticmethod
    def equiv_of(sed):
        trans = SedColumn.trans_
        equiv = _ZERO
        for is_ in range(SedColumn.nsed):
            equiv = equiv + sed[is_] / trans[is_]
        return equiv

    @staticmethod
    def normalize(sed):
        """Fractions of sed (copy of sed if it adds to 0 or less)"""
        norm = np.array(sed, REAL)
        total = SedColumn.sum(sed)
        if total <= 0:
            return norm
        norm *= _ONE / total
        return norm

    @staticmethod
    def trans_mean(sed):
        normfrac = SedColumn.normalize(sed)
        trans = SedColumn.trans_
        n = SedColumn.nsed
        fnum = _ONE
        fdenom = _ZERO
        for is_ in range(n):
            fnum = fnum * trans[is_]
            term = normfrac[is_]
            for js in range(n):
                if js != is_:
                    term = term * trans[js]
            fdenom = fdenom + term
        if fnum == 0:
            return _ZERO
        if fdenom <= 0:
            return _ZERO
        return fnum / fdenom
