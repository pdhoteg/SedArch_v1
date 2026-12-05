"""Flexural isostasy and thermal subsidence.

Flexure: an elastic plate of thickness Te over a fluid mantle carries the
change of load since the start of the run,
q = g (rho_s dh + rho_w dD + rho_t dT), with dh the net deposit, dD the
change of the water depth and dT the structural uplift (rho_t = 0 by
default: the uplift is no load). Its deflection w (positive down) solves
    D lap(lap(w)) + rho_m g w = q,   D = E Te^3 / (12 (1 - nu^2)).
The plate is solved on its own grid: the model grid and a margin of four
flexural parameters alpha = (4 D / (rho_m g))^(1/4) on each side, with
cells of at least alpha / 16 (13-point finite differences, w = 0 beyond
the margin, banded Cholesky factor computed once). Te = 0 gives local
(Airy) isostasy, w = q / (rho_m g).

Thermal subsidence (uniform stretching): after rifting with stretching
factor beta ended at t0,
    S(t) = E0 r(beta) (1 - exp(-(t - t0) / tau)),
    r(beta) = (beta / pi) sin(pi / beta).
"""

from __future__ import annotations

import math

import numpy as np

from .._jit import njit
from ..errors import InputError
from ..io.numbers import format_g
from ..numerics import REAL

GRAVITY = 9.81  # m/s2
MAX_PLATE_NODES = 160  # plate nodes along each side, at most
CELLS_PER_ALPHA = 16.0  # plate cells per flexural parameter
MARGIN = 4.0  # plate margin, in flexural parameters

_STENCIL = np.array([[0, 0], [-1, 0], [1, 0], [0, -1], [0, 1], [-1, -1],
                     [1, -1], [-1, 1], [1, 1], [-2, 0], [2, 0], [0, -2],
                     [0, 2]], np.int64)
_COEF = np.array([20, -8, -8, -8, -8, 2, 2, 2, 2, 1, 1, 1, 1], np.float64)


def flexure_on(f) -> bool:
    return f.te >= 0


def thermal_on(t) -> bool:
    return t.beta is not None and t.beta.size > 0


@njit
def _index(i, j, xfirst, pnx, pny):
    return i + j * pnx if xfirst else j + i * pny


@njit
def _factor(pnx, pny, band, c, k, stencil, coef):
    """Banded Cholesky factor (row by row, band + 1 values per row) of the
    plate matrix; empty if it is not positive definite"""
    xfirst = pnx <= pny
    n = pnx * pny
    w = band + 1
    chol = np.zeros(n * w)
    for j in range(pny):
        for i in range(pnx):
            p = _index(i, j, xfirst, pnx, pny)
            for s in range(13):
                i2 = i + stencil[s, 0]
                j2 = j + stencil[s, 1]
                if i2 < 0 or i2 >= pnx or j2 < 0 or j2 >= pny:
                    continue
                q = _index(i2, j2, xfirst, pnx, pny)
                if q > p:
                    continue
                chol[p * w + (q - p + band)] = coef[s] * c + \
                    (k if s == 0 else 0.0)
    for i in range(n):
        oi = i * w
        j0 = max(0, i - band)
        for j in range(j0, i + 1):
            oj = j * w
            s = chol[oi + j - i + band]
            for m in range(j0, j):
                s -= chol[oi + m - i + band] * chol[oj + m - j + band]
            if j == i:
                if not s > 0:
                    return np.zeros(0)
                chol[oi + band] = math.sqrt(s)
            else:
                chol[oi + j - i + band] = s / chol[oj + band]
    return chol


@njit
def _locate(ix, cs, h, pad):
    u = ix * cs / h + pad
    i0 = int(math.floor(u))
    return i0, u - i0


@njit
def _solve(q, chol, pnx, pny, band, cs, h, pad, wout):
    nx, ny = q.shape
    xfirst = pnx <= pny
    n = pnx * pny
    w = band + 1
    b = np.zeros(n)
    area = cs * cs / (h * h)
    for iy in range(ny):
        j0, fy = _locate(np.float64(iy), cs, h, pad)
        for ix in range(nx):
            i0, fx = _locate(np.float64(ix), cs, h, pad)
            f = np.float64(q[ix, iy]) * area
            b[_index(i0, j0, xfirst, pnx, pny)] += f * (1 - fx) * (1 - fy)
            b[_index(i0 + 1, j0, xfirst, pnx, pny)] += f * fx * (1 - fy)
            b[_index(i0, j0 + 1, xfirst, pnx, pny)] += f * (1 - fx) * fy
            b[_index(i0 + 1, j0 + 1, xfirst, pnx, pny)] += f * fx * fy
    for i in range(n):
        oi = i * w
        s = b[i]
        for m in range(max(0, i - band), i):
            s -= chol[oi + m - i + band] * b[m]
        b[i] = s / chol[oi + band]
    for i in range(n - 1, -1, -1):
        s = b[i]
        m1 = min(n - 1, i + band)
        for m in range(i + 1, m1 + 1):
            s -= chol[m * w + (i - m + band)] * b[m]
        b[i] = s / chol[i * w + band]
    for iy in range(ny):
        j0, fy = _locate(np.float64(iy), cs, h, pad)
        for ix in range(nx):
            i0, fx = _locate(np.float64(ix), cs, h, pad)
            wout[ix, iy] = REAL(
                b[_index(i0, j0, xfirst, pnx, pny)] * (1 - fx) * (1 - fy) +
                b[_index(i0 + 1, j0, xfirst, pnx, pny)] * fx * (1 - fy) +
                b[_index(i0, j0 + 1, xfirst, pnx, pny)] * (1 - fx) * fy +
                b[_index(i0 + 1, j0 + 1, xfirst, pnx, pny)] * fx * fy)


class Flexure:
    def __init__(self, f, cellside, nx, ny, log):
        """f: FlexureSettings. Raises InputError."""
        self.f = f
        self.cellside = float(REAL(cellside))
        self.nx, self.ny = nx, ny
        self.log = log
        if not (f.mantle_density > f.water_density and f.water_density > 0
                and f.sed_density > 0 and f.young > 0 and f.poisson >= 0
                and f.poisson < REAL(0.5) and f.tect_density >= 0):
            raise InputError(
                '[flexure] needs densities above 0 with the mantle density '
                'above the water density (the structural uplift density 0 '
                "or more), Young's modulus above 0 and Poisson's ratio from "
                '0 to below 0.5')
        self.rigidity = self.alpha = self.h = 0.0
        self.pad = self.pnx = self.pny = self.band = 0
        if f.te == 0:  # local (Airy) isostasy
            self.print()
            return
        te = float(f.te)
        nu = float(f.poisson)
        self.rigidity = float(f.young) * te * te * te / (12.0 *
                                                         (1.0 - nu * nu))
        self.alpha = math.sqrt(math.sqrt(4.0 * self.rigidity /
                                         (float(f.mantle_density) * GRAVITY)))
        cs = self.cellside
        lx = (nx - 1) * cs
        ly = (ny - 1) * cs
        h = max(cs, self.alpha / CELLS_PER_ALPHA)
        while True:
            pad = int(math.ceil(MARGIN * self.alpha / h))
            pnx = 2 * pad + int(math.ceil(lx / h - 1e-9)) + 1
            pny = 2 * pad + int(math.ceil(ly / h - 1e-9)) + 1
            if max(pnx, pny) <= MAX_PLATE_NODES:
                break
            h *= 1.1
        self.h, self.pad, self.pnx, self.pny = h, pad, pnx, pny
        self.band = 2 * (pnx if pnx <= pny else pny)
        c = self.rigidity / (h * h * h * h)
        k = float(f.mantle_density) * GRAVITY
        self.chol = _factor(pnx, pny, self.band, c, k, _STENCIL, _COEF)
        if self.chol.size == 0:
            raise InputError('[flexure]: the plate matrix is not positive '
                             'definite')
        self.print()

    def print(self):
        f, g = self.f, format_g
        text = (f'Flexure: densities (kg/m3) mantle {g(f.mantle_density)}, '
                f'deposits {g(f.sed_density)}, water {g(f.water_density)}')
        if f.tect_density > 0:
            text += f', structural uplift {g(f.tect_density)}'
        if f.te == 0:
            print(text + '; local (Airy) isostasy', file=self.log)
            return
        print(text + f'; Te = {g(f.te)} m, E = {g(f.young)} Pa, nu = '
              f'{g(f.poisson)}\n    rigidity D = {self.rigidity:g} N m, '
              f'flexural parameter = {self.alpha / 1000:g} km; plate of '
              f'{self.pnx} x {self.pny} nodes {self.h:g} m apart, margin '
              f'{self.pad * self.h / 1000:g} km', file=self.log)

    def load(self, dh, dd, dt=None):
        """Load change g (rho_s dh + rho_w dd (+ rho_t dt)) of each node"""
        f = self.f
        rs = float(f.sed_density)
        rw = float(f.water_density)
        rt = float(f.tect_density)
        dh = dh.astype(np.float64)
        dd = dd.astype(np.float64)
        if dt is not None and rt > 0:
            q = GRAVITY * (rs * dh + rw * dd + rt * dt.astype(np.float64))
        else:
            q = GRAVITY * (rs * dh + rw * dd)
        return q.astype(REAL)

    def solve(self, q):
        """Deflection (m, down) under the load q"""
        k = float(self.f.mantle_density) * GRAVITY
        if self.f.te == 0:
            return (q.astype(np.float64) / k).astype(REAL)
        w = np.zeros(q.shape, REAL)
        _solve(q, self.chol, self.pnx, self.pny, self.band, self.cellside,
               self.h, float(self.pad), w)
        return w


class ThermalSubsidence:
    def __init__(self, t, flexure, mantle_density, water_density, nx, ny,
                 log):
        """t: ThermalSettings. Raises InputError."""
        self.t = t
        beta = t.beta
        if beta.shape != (nx, ny):
            raise InputError(f'[thermal] beta is {beta.shape[0]} x '
                             f'{beta.shape[1]} nodes; the model grid is '
                             f'{nx} x {ny}')
        if not t.tau > 0:
            raise InputError('[thermal] time_constant must be above 0')
        bad = beta[~(beta >= 1)]
        if bad.size:
            raise InputError('[thermal] beta: stretching factors must be 1 '
                             f'or more (found {format_g(bad[0])})')
        if t.e0 >= 0:
            self.e0 = float(t.e0)
        elif flexure:
            md = float(mantle_density)
            self.e0 = 3200.0 * (md - float(water_density)) / md
        else:
            self.e0 = 3200.0
        r = np.zeros(nx * ny, REAL)
        flat = beta.ravel(order='F')
        for i in range(flat.size):
            b = float(flat[i])
            r[i] = REAL(self.e0 * b / math.pi * math.sin(math.pi / b))
        self.r = r.reshape((nx, ny), order='F')
        note = ''
        if t.e0 < 0:
            note = (' (default, without water load)' if flexure else
                    ' (default, water-loaded)')
        g = format_g
        print(f'Thermal subsidence: E0 = {self.e0:g} m{note}, time constant '
              f'= {g(t.tau)} ka, stretching ended at {g(t.rift_end)} ka, '
              f'beta {g(beta.min())} to {g(beta.max())}', file=log)

    def curve(self, time):
        dt = float(time) - float(self.t.rift_end)
        return 1.0 - math.exp(-dt / float(self.t.tau)) if dt > 0 else 0.0

    def step(self, timebeg, timeend):
        """Subsidence (m) of each node over the step"""
        f = self.curve(timeend) - self.curve(timebeg)
        return (self.r.astype(np.float64) * f).astype(REAL)
