"""A SedArch result with derived properties, statistics of several results
and XY/XYZ exports (shared by the SedArchPostPro tools).

Arithmetic is done in 32-bit floats where the values are floats, so the
results are the same on every platform.
"""
from __future__ import annotations

import math
import sys

import numpy as np

from .gridio import (F32, SURFACE_KEYWORD, SURFACE_STDV_KEYWORD,
                     layer_surface_name, layer_surface_stdv_name,
                     write_float, write_vec, write_grid, append_text)

F64 = np.float64
_E = np.zeros(0, F32)


def empty(a) -> bool:
    return a is None or a.size == 0


class ResultModel:
    """Values of a result (and, for statistics, their standard deviations)"""

    PROCESSED = ('end_thick', 'depo_level', 'burial', 'por', 'permh', 'permv')

    def __init__(self):
        self.n_realizations = 0
        for base in ('seddiams', 'time', 'sealevel', 'top', 'tectonics') + \
                self.PROCESSED:
            setattr(self, base, _E)
            setattr(self, base + '_stdv', _E)
        self.sed = []
        self.sed_stdv = []

    # ------------------------------------------------------------- read
    def read_all(self, reader, readprocessed=True) -> bool:
        self.n_realizations = 0
        realizations = F32(0)
        reader.reset()
        ok, v = reader.read_float('N_REALIZATIONS')
        if ok:
            realizations = v
        if realizations > 0:
            self.n_realizations = int(realizations)

        def vec(key):
            reader.reset()
            _, v = reader.read_vec(key)
            return v

        def vol(key):
            reader.reset()
            ok, v = reader.read_volume(key)
            return ok, v

        v = vec('SED_DIAMETERS')
        if v is not None:
            self.seddiams = v
        v = vec('TIME')
        if v is not None:
            self.time = v
        v = vec('SEALEVEL')
        if v is not None:
            self.sealevel = v
        ok, v = vol(SURFACE_KEYWORD)
        if ok:
            self.top = v
        self.sed = []
        for n in range(9):
            ok, v = vol('SED' + str(n + 1))
            if not ok:
                break
            self.sed.append(v)
        ok, v = vol('TECTONICS')
        if ok:
            self.tectonics = v
        reader.reset()
        if not readprocessed:
            return True

        for attr, key in (('depo_level', 'DEPO_LEVEL'),
                          ('burial', 'BURIAL_X_TIME'), ('por', 'POR'),
                          ('permh', 'PERMH'), ('permv', 'PERMV')):
            ok, v = vol(key)
            if ok:
                setattr(self, attr, v)
        for attr, key in (('seddiams_stdv', 'SED_DIAMETERS_STDV'),
                          ('time_stdv', 'TIME_STDV'),
                          ('sealevel_stdv', 'SEALEVEL_STDV')):
            v = vec(key)
            if v is not None:
                setattr(self, attr, v)
        ok, v = vol(SURFACE_STDV_KEYWORD)
        if ok:
            self.top_stdv = v
        for n in range(9):
            ok, v = vol('SED' + str(n + 1) + '_STDV')
            if not ok:
                break
            self.sed_stdv.append(v)
        for attr, key in (('tectonics_stdv', 'TECTONICS_STDV'),
                          ('depo_level_stdv', 'DEPO_LEVEL_STDV'),
                          ('burial_stdv', 'BURIAL_X_TIME_STDV'),
                          ('por_stdv', 'POR_STDV'),
                          ('permh_stdv', 'PERMH_STDV'),
                          ('permv_stdv', 'PERMV_STDV')):
            ok, v = vol(key)
            if ok:
                setattr(self, attr, v)
        return True

    def reset_stdv_to_0(self) -> bool:
        """Standard deviations of 0 for every value, one realization"""
        self.n_realizations = 1
        for base in ('seddiams', 'time', 'sealevel', 'top', 'tectonics') + \
                self.PROCESSED:
            a = getattr(self, base)
            if not empty(a):
                setattr(self, base + '_stdv', np.zeros(a.shape, F32))
        if self.sed:
            self.sed_stdv = [np.zeros(v.shape, F32) if not empty(v) else _E
                             for v in self.sed]
        return True

    # ------------------------------------------------------------ write
    def write_lay(self, path, ilay, processed_only=False) -> bool:
        t = self.time[ilay] if not empty(self.time) else F32(0)
        if not processed_only:
            if not empty(self.time):
                write_float(path, 'TIME', self.time[ilay])
            if not empty(self.sealevel):
                write_float(path, 'SEALEVEL', self.sealevel[ilay])
            if not empty(self.top):
                write_grid(path, layer_surface_name(ilay, t),
                           self.top[:, :, ilay])
            for i, v in enumerate(self.sed):
                if not empty(v):
                    write_grid(path, 'SED' + str(i + 1), v[:, :, ilay])
            if not empty(self.tectonics):
                write_grid(path, 'TECTONICS', self.tectonics[:, :, ilay])
        for attr, key in (('end_thick', 'END_THICK'),
                          ('depo_level', 'DEPO_LEVEL'), ('burial', 'BURIAL'),
                          ('por', 'POR'), ('permh', 'PERMH'),
                          ('permv', 'PERMV')):
            a = getattr(self, attr)
            if not empty(a):
                write_grid(path, key, a[:, :, ilay])
        if not processed_only:
            if not empty(self.time_stdv):
                write_float(path, 'TIME_STDV', self.time_stdv[ilay])
            if not empty(self.sealevel_stdv):
                write_float(path, 'SEALEVEL_STDV', self.sealevel_stdv[ilay])
            if not empty(self.top_stdv):
                write_grid(path, layer_surface_stdv_name(ilay, t),
                           self.top_stdv[:, :, ilay])
            if self.sed_stdv:
                for i in range(len(self.sed)):
                    v = self.sed_stdv[i]
                    if not empty(v):
                        write_grid(path, 'SED' + str(i + 1) + '_STDV',
                                   v[:, :, ilay])
            if not empty(self.tectonics_stdv):
                write_grid(path, 'TECTONICS_STDV',
                           self.tectonics_stdv[:, :, ilay])
        for attr, key in (('end_thick', 'END_THICK'),
                          ('depo_level', 'DEPO_LEVEL'), ('burial', 'BURIAL'),
                          ('por', 'POR'), ('permh', 'PERMH'),
                          ('permv', 'PERMV')):
            a = getattr(self, attr + '_stdv')
            if not empty(a):
                write_grid(path, key + '_STDV', a[:, :, ilay])
        return True

    def write_all(self, path, processed_only=False) -> bool:
        if self.n_realizations > 0:
            write_float(path, 'N_REALIZATIONS', self.n_realizations)
        if not empty(self.seddiams_stdv):
            write_vec(path, 'SED_DIAMETERS_STDV', self.seddiams_stdv)
        nlays = self.top.shape[2] if self.top.ndim == 3 else 0
        for ilay in range(nlays):
            self.write_lay(path, ilay, processed_only)
        return True

    # ------------------------------------------------------- statistics
    def combine_with(self, other) -> bool:
        nr = self.n_realizations if self.n_realizations > 0 else 1
        nro = other.n_realizations if other.n_realizations > 0 else 1
        pairs = [('seddiams', False), ('time', False), ('sealevel', False),
                 ('top', False)]
        for base, uselog in pairs:
            if not empty(getattr(self, base)):
                if not combine(nr, getattr(self, base),
                               getattr(self, base + '_stdv'), nro,
                               getattr(other, base),
                               getattr(other, base + '_stdv'), uselog):
                    return False
        for i, v in enumerate(self.sed):
            if not empty(v):
                if not combine(nr, v, self.sed_stdv[i], nro, other.sed[i],
                               other.sed_stdv[i]):
                    return False
        for base, uselog in [('tectonics', False), ('end_thick', False),
                             ('depo_level', False), ('burial', False),
                             ('por', False), ('permh', True),
                             ('permv', True)]:
            if not empty(getattr(self, base)):
                if not combine(nr, getattr(self, base),
                               getattr(self, base + '_stdv'), nro,
                               getattr(other, base),
                               getattr(other, base + '_stdv'), uselog):
                    return False
        self.n_realizations += other.n_realizations
        return True

    def allocate_processed(self) -> bool:
        for attr in self.PROCESSED:
            setattr(self, attr, np.zeros(self.top.shape, F32))
        return True


def combine(nr, mean, stdv, nro, omean, ostdv, uselog=False) -> bool:
    """Combine the mean and standard deviation of nro other realizations
    into mean and stdv (in place; nr realizations so far).

    Of a vector only the first element is combined, of a grid the first
    value (ix = 0) of every column, of a volume that of every layer, so
    that the statistics files stay as SedArch writes them."""
    if stdv.shape != mean.shape or omean.shape != mean.shape or \
            ostdv.shape != mean.shape:
        if not (mean.ndim == 1 and stdv.size == mean.size and
                omean.size == mean.size and ostdv.size == mean.size):
            return False
    if mean.size == 0:
        return True
    idx = (slice(0, 1),) + (slice(None),) * (mean.ndim - 1)
    m, s = mean[idx], stdv[idx]
    om, os_ = omean[idx], ostdv[idx]
    nrnew = nr + nro
    if not uselog:
        tot = (m * F32(nr)).astype(F64)
        sumsq = ((s * s) * F32(nr - 1)).astype(F64) + tot * tot / nr
        sumo = (om * F32(nro)).astype(F64)
        sumsqo = ((os_ * os_) * F32(nro - 1)).astype(F64) + sumo * sumo / nro
        tot = tot + sumo
        sumsq = sumsq + sumsqo
        mean[idx] = (tot / nrnew).astype(F32)
        rad = (sumsq - (tot * tot / nrnew)) / (nrnew - 1)
        with np.errstate(invalid='ignore'):
            r = np.sqrt(np.where(rad <= 0.0, 0.0, rad)).astype(F32)
        stdv[idx] = np.where(rad <= 0.0, F32(0), r)
    else:
        eps = 1.0e-10
        vm = np.fmin(eps, m.astype(F64))
        vs = np.fmin(eps, s.astype(F64))
        vmo = np.fmin(eps, om.astype(F64))
        vso = np.fmin(eps, os_.astype(F64))
        with np.errstate(divide='ignore', invalid='ignore'):
            sumlog = np.log(vm) * nr
            sumsqlog = np.log(vs) * np.log(vs) * (nr - 1) + \
                sumlog * sumlog / nr
            sumolog = np.log(vmo) * nro
            sumsqolog = np.log(vso) * np.log(vso) * (nro - 1) + \
                sumolog * sumolog / nro
            sumlog = sumlog + sumolog
            sumsqlog = sumsqlog + sumsqolog
            mean[idx] = np.exp(sumlog / nrnew).astype(F32)
            rad = (sumsqlog - (sumlog * sumlog / nrnew)) / (nrnew - 1)
            base = np.where(rad <= 0.0, 0.0,
                            np.sqrt(np.where(rad <= 0.0, 0.0, rad))
                            .astype(F32).astype(F64))
            stdv[idx] = np.exp(base).astype(F32)
    return True


# ------------------------------------------------------------- functions

def weighted_avg(vec, weights):
    """Arithmetic weighted average (weights add to 1), in float"""
    if len(vec) != len(weights):
        print('Error: Vectors must have the same size.', file=sys.stderr)
        return F32(0)
    s = F32(0)
    for v, w in zip(vec, weights):
        s = F32(s + F32(F32(v) * F32(w)))
    return s


def weighted_avg_h(vec, weights):
    """Harmonic weighted average (weights add to 1), in float"""
    if len(vec) != len(weights):
        print('Error: Vectors must have the same size.', file=sys.stderr)
        return F32(0)
    s = F32(0)
    for v, w in zip(vec, weights):
        w = F32(w)
        v = F32(v)
        if w <= 0:
            continue
        if v <= 0:
            return F32(0)
        s = F32(s + F32(w / v))
    with np.errstate(divide='ignore'):
        return F32(F32(1) / s)


def find_thickness(top):
    """Thicknesses from the surfaces (basement 0); None on error"""
    nx, ny, nz = top.shape
    if nz <= 1:
        print('ERROR: Cannot find thicknesses. Insufficient number of tops',
              file=sys.stderr)
        return None
    thick = np.zeros(top.shape, F32)
    topmin = top[:, :, nz - 1].copy()
    for ilay in range(nz - 1, 0, -1):
        below = top[:, :, ilay - 1]
        thick[:, :, ilay] = np.maximum(F32(0), topmin - below)
        topmin = np.minimum(topmin, below)
    return thick


def transform_point(x, y, xscale, yscale, rotation, xorigin, yorigin):
    degtorad = F32(F32(-3.1415926) / F32(180))
    rotrad = F32(F32(rotation) * degtorad)
    cosrot = F32(math.cos(float(rotrad)))
    sinrot = F32(math.sin(float(rotrad)))
    x = F32(F32(x) * F32(xscale))
    y = F32(F32(y) * F32(yscale))
    xrot = F32(F32(x * cosrot) - F32(y * sinrot))
    yrot = F32(F32(x * sinrot) + F32(y * cosrot))
    return F32(xrot + F32(xorigin)), F32(yrot + F32(yorigin))


def untransform_xy(cellside, xorigin, yorigin, rotation, xy):
    """World to cell coordinates of points (2, n), in place"""
    rotrad = F32(F32(F32(rotation) * F32(3.1415926)) / F32(180))
    sinrot = F32(math.sin(float(rotrad)))
    cosrot = F32(math.cos(float(rotrad)))
    if xy.shape[0] != 2:
        print('ERROR: XY coordinates must have two columns', file=sys.stderr)
        return False
    if cellside <= 0:
        print('ERROR: cellside must be > 0', file=sys.stderr)
    x = (xy[0] - F32(xorigin)) / F32(cellside)
    y = (xy[1] - F32(yorigin)) / F32(cellside)
    xy[0] = x * cosrot - y * sinrot
    xy[1] = x * sinrot + y * cosrot
    return True


def append_header_3d(path, propnames, nx, ny, nz, xmin, ymin, zmin, xmax,
                     ymax, zmax, writecells=False):
    """Append a scattered-data header for 3D properties"""
    g = lambda v: _g(v)  # noqa: E731
    s = ['# Type: scattered data', '# Version: 6',
         '# Description: No description', '# Format: free',
         '# Field: 1 x', '# Field: 2 y', '# Field: 3 z meters']
    for i, n in enumerate(propnames):
        s.append(f'# Field: {i + 4} {n}')
    s += ['# Projection: Local Rectangular', '# Units: meters', '# End:',
          '# Information from grid:',
          f'# Grid_size: {nx} x {ny} x {nz}',
          f'# Grid_space: {g(xmin)}, {g(xmax)}, {g(ymin)}, {g(ymax)}, '
          f'{g(zmin)}, {g(zmax)}',
          '# Scattered data : Not_available', '# Z_field : z',
          '# Vertical_faults : Not_available', '# History : No history',
          '# Z_units : unspecified']
    append_text(path, ''.join(x + '\n' for x in s))
    return True


def _g(v):
    from .gridio import fmt_stream
    return fmt_stream(v)


# --------------------------------------------------------- petrophysics

def porosity(por, frac, diam, fmix=0.5):
    """Porosity of a mixture from the porosities of the pure types and the
    fractions (grains sorted by decreasing diameter)"""
    diam = np.asarray(diam, F32)
    isort = np.argsort(-diam, kind='stable')
    fmix = F32(fmix)
    one = F32(1)
    p0 = F32(por[isort[0]])
    psp = F32(F32(F32(frac[isort[0]]) * p0) / F32(one - p0))
    for i in range(1, len(por)):
        fi = F32(frac[isort[i]])
        if fi <= 0:
            continue
        rpsp = F32(F32(psp * diam[isort[i]]) / diam[isort[i - 1]])
        apsp = F32(psp - rpsp)
        apsp = F32(apsp * fmix)
        pi = F32(por[isort[i]])
        gvladded = fi
        pspadded = F32(F32(fi * pi) / F32(one - pi))
        tvladded = F32(gvladded + pspadded)
        if tvladded > apsp:
            surplus = F32(F32(tvladded - apsp) / tvladded)
            psp = F32(psp - F32(gvladded * F32(one - surplus)))
            psp = F32(psp + F32(pspadded * surplus))
        else:
            psp = F32(psp - gvladded)
    return F32(psp / F32(one + psp))


def perm_factors(por0, por1, per0, per1, diam):
    """(factor, exponent) of perm = factor * por^exponent"""
    if per0 <= 0 or per1 <= 0 or por0 <= 0 or por1 <= 0 or diam <= 0 or \
            por0 == por1:
        return F32(0), F32(0)
    b0 = F32(math.log(float(per0)))
    b1 = F32(math.log(float(per1)))
    a0 = F32(math.log(float(por0)))
    a1 = F32(math.log(float(por1)))
    c = F32(F32(2) * F32(math.log(float(diam))))
    if F32(a0 - a1) == 0:
        x1 = F32(0)
        x0 = F32(b0 - c)
    else:
        x1 = F32(F32(b0 - b1) / F32(a0 - a1))
        x0 = F32(F32(b0 - F32(a0 * x1)) - c)
    return F32(math.exp(float(x0))), x1
