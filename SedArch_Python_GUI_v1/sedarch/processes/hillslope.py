"""Hillslope diffusion of the land ([hillslope]).

Soil creep and slope wash move the ground down the slope at a rate that
grows with the slope, apart from the rivers ([stream_power]) and from the
dispersion (which also acts under water).

Between a land node and each lower neighbour (four neighbours) the flux
per m of width is q = diffusivity * S (m2/ka), S the slope, or, with
critical_slope Sc, q = diffusivity * S / (1 - (S / Sc)^2) (non-linear
creep: the flux grows fast as the slope nears Sc; the ratio is held below
0.95). Ground leaves land nodes only; nodes under the sea receive it. The
time step is split so that the explicit scheme stays stable. The ground
taken carries the composition of the eroded layers (the basement supplies
its fractions) and is laid down in the top layer where it arrives. Nothing
crosses the grid edges.
"""

from __future__ import annotations

import math

import numpy as np

from .._jit import njit
from ..core.packed import (Packed, col_deposit_all, col_erode_thickness,
                           col_sum)
from ..numerics import REAL

MAX_RATIO = 0.95  # Highest (S / Sc)^2 of non-linear creep
MAX_SUBSTEPS = 2000
_DX = np.array([1, -1, 0, 0], np.int64)
_DY = np.array([0, 0, 1, -1], np.int64)


def hillslope_on(h) -> bool:
    return float(h.diffusivity) > 0


@njit
def _diffusivity_at(s, dif, sc):
    """Flux per m of width and per unit of slope (m2/ka) at slope s"""
    if sc <= 0:
        return dif
    r = s / sc
    return dif / (1.0 - min(r * r, MAX_RATIO))


@njit
def _diffuse(top, sed, nlay, nsed, cs, duration, sealevel, dif, sc, dx, dy):
    nx, ny = top.shape
    area = cs * cs
    moved = 0.0
    to_sea = 0.0
    kmax = dif
    for iy in range(ny):
        for ix in range(nx):
            if top[ix, iy] < sealevel:
                continue
            for d in range(4):
                jx, jy = ix + dx[d], iy + dy[d]
                if jx < 0 or jx >= nx or jy < 0 or jy >= ny:
                    continue
                s = (np.float64(top[ix, iy]) - np.float64(top[jx, jy])) / cs
                if s > 0:
                    kmax = max(kmax, _diffusivity_at(s, dif, sc))
    nsub = int(math.ceil(4.0 * kmax * np.float64(duration) / area))
    nsub = min(max(nsub, 1), MAX_SUBSTEPS)
    dt = np.float64(duration) / nsub

    n = nx * ny
    out = np.zeros(n)
    share = np.zeros(4 * n)
    load = np.zeros(nsed, REAL)
    inload = np.zeros((n, nsed), REAL)
    for sub in range(nsub):
        out[:] = 0.0
        share[:] = 0.0
        for iy in range(ny):
            for ix in range(nx):
                if top[ix, iy] < sealevel:
                    continue
                i = iy * nx + ix
                for d in range(4):
                    jx, jy = ix + dx[d], iy + dy[d]
                    if jx < 0 or jx >= nx or jy < 0 or jy >= ny:
                        continue
                    s = (np.float64(top[ix, iy]) -
                         np.float64(top[jx, jy])) / cs
                    if s <= 0:
                        continue
                    v = _diffusivity_at(s, dif, sc) * s * cs * dt  # m3
                    share[4 * i + d] = v
                    out[i] += v
                # Never more than a quarter of the drop to the lowest
                # neighbour per neighbour
                lim = 0.0
                for d in range(4):
                    jx, jy = ix + dx[d], iy + dy[d]
                    if jx < 0 or jx >= nx or jy < 0 or jy >= ny:
                        continue
                    lim = max(lim, (np.float64(top[ix, iy]) -
                                    np.float64(top[jx, jy])) / 4.0)
                cap = lim * area
                if out[i] > cap and out[i] > 0:
                    f = cap / out[i]
                    for d in range(4):
                        share[4 * i + d] *= f
                    out[i] = cap
        # Erode the givers, then lay the ground down where it arrives
        inload[:, :] = REAL(0.0)
        for i in range(n):
            if out[i] <= 0:
                continue
            ix, iy = i % nx, i // nx
            load[:] = REAL(0.0)
            thick = REAL(out[i] / area)
            nl, _ = col_erode_thickness(sed[i], nlay[i], load, thick, nsed)
            nlay[i] = nl
            top[ix, iy] = top[ix, iy] - thick
            total = col_sum(load, nsed)
            if total <= 0:
                continue
            for d in range(4):
                v = share[4 * i + d]
                if v <= 0:
                    continue
                j = (iy + dy[d]) * nx + ix + dx[d]
                f = REAL(v / out[i])
                for k in range(nsed):
                    inload[j, k] = inload[j, k] + load[k] * f
        for j in range(n):
            lj = inload[j]
            t = col_sum(lj, nsed)
            if t <= 0:
                continue
            jx, jy = j % nx, j // nx
            sea = top[jx, jy] < sealevel
            col_deposit_all(sed[j, nlay[j] - 1], lj, nsed)
            top[jx, jy] = top[jx, jy] + t
            moved += np.float64(t) * area
            if sea:
                to_sea += np.float64(t) * area
    return moved, to_sea


def diffuse_hillslopes(top, columns, cellside, duration, sealevel, h):
    """Diffuse the land over duration (ka) at sea level sealevel; returns
    (volume moved, volume moved into the sea) in m3"""
    nx, ny = top.shape
    if not duration > 0 or nx < 1 or ny < 1:
        return 0.0, 0.0
    p = Packed(columns)
    moved, to_sea = _diffuse(top, p.sed, p.nlay, p.nsed,
                             np.float64(REAL(cellside)), REAL(duration),
                             REAL(sealevel), np.float64(REAL(h.diffusivity)),
                             np.float64(REAL(h.critical_slope)), _DX, _DY)
    p.unpack()
    return moved, to_sea
