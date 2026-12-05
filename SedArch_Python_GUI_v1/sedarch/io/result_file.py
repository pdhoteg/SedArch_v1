"""Reading a SedArch result to continue a run from it.

A result (.grid text or .gridb binary) holds a header (TITLE,
SED_DIAMETERS, CELLSIDE, XORIGIN, YORIGIN, ROTATION) and then one layer per
time: TIME, SEALEVEL, the surface, SED1..SEDn (top-layer fractions) and
optionally TECTONICS, FAULT_THROW and the wave energy maps. Values are
returned in the engine's precision (numerics.REAL).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field

import numpy as np

from ..errors import InputError
from ..numerics import REAL
from . import grid_data as gd
from .grid_reader import GridReader
from .surface_names import SURFACE_KEYWORD


def _empty(ndim):
    return np.zeros((0,) * ndim, REAL)


@dataclass
class ResultLayer:
    """One layer of a result. time is the time of the next layer (of this
    layer for the last one); timeprev the time of this layer."""
    time: REAL = REAL(0)
    timeprev: REAL = REAL(0)
    sealevel: REAL = REAL(0)
    top: np.ndarray = field(default_factory=lambda: _empty(2))
    sed: np.ndarray = field(default_factory=lambda: _empty(3))
    tectonics: np.ndarray = field(default_factory=lambda: _empty(2))
    fault_throw: np.ndarray = field(default_factory=lambda: _empty(2))
    wave_erg: np.ndarray = field(default_factory=lambda: _empty(2))
    wave_ergvx: np.ndarray = field(default_factory=lambda: _empty(2))
    wave_ergvy: np.ndarray = field(default_factory=lambda: _empty(2))


@dataclass
class Result:
    title: str | None = None
    diameters: np.ndarray | None = None
    geometry: dict = field(default_factory=dict)  # CELLSIDE, ... -> REAL
    layers: list[ResultLayer] = field(default_factory=list)
    sealevel_given: bool = False


_GEOMETRY = ('CELLSIDE', 'XORIGIN', 'YORIGIN', 'ROTATION')
_LAYER_GRIDS = {SURFACE_KEYWORD: 'top', 'TECTONICS': 'tectonics',
                'WAVE_ERG_MAP': 'wave_erg', 'WAVE_ERGVX_MAP': 'wave_ergvx',
                'WAVE_ERGVY_MAP': 'wave_ergvy'}


def _sed_index(key: str) -> int:
    """n of SEDn (0 if key is not SEDn)"""
    if key.startswith('SED') and key[3:].isdigit():
        return int(key[3:])
    return 0


def _blocks(reader: GridReader):
    """(keyword, numbers or strings) of each keyword of a result"""
    while True:
        key = reader.advance_to_equal()
        if key is None:
            return
        if reader.next_is_number():
            yield key, reader.read_raw_data() or []
        else:
            yield key, reader.read_raw_strings() or []


def _value(key, data):
    v = gd.convert_value(data)
    if v is None:
        raise InputError(f'{key} must be one number')
    return REAL(v)


def _grid(key, data):
    g = gd.convert_grid(data)
    if g is None:
        raise InputError(f'{key} must be a grid')
    return g.astype(REAL)


def read_result(path: str, err=sys.stderr) -> Result:
    """The header and layers of a result file. Raises InputError."""
    reader = GridReader(path)
    if not reader.ok:
        raise InputError(f"unable to read result file '{path}'")
    res = Result()
    cur = ResultLayer()
    sed = _empty(3)
    fault_throw = _empty(2)
    time = timeprev = REAL(0)
    ntime = 0
    nsedkeys = 0

    def close_layer(next_time):
        res.layers.append(ResultLayer(
            next_time, timeprev, cur.sealevel, cur.top, sed.copy(),
            cur.tectonics, fault_throw, cur.wave_erg, cur.wave_ergvx,
            cur.wave_ergvy))

    for key, data in _blocks(reader):
        if key == 'TITLE':
            if res.title is None and data and isinstance(data[0], str):
                res.title = data[0]
        elif key == 'SED_DIAMETERS':
            v = gd.convert_vec(data)
            if v is None:
                raise InputError('SED_DIAMETERS must be numbers')
            res.diameters = v.astype(REAL)
        elif key in _GEOMETRY:
            res.geometry[key] = _value(key, data)
        elif key == 'TIME':
            ntime += 1
            if ntime > 1:
                time = _value(key, data)
                close_layer(time)
                cur = ResultLayer()
                continue
            time = _value(key, data)
        elif key == 'SEALEVEL':
            cur.sealevel = _value(key, data)
            res.sealevel_given = True
        elif key in _LAYER_GRIDS:
            setattr(cur, _LAYER_GRIDS[key], _grid(key, data))
        elif key == 'FAULT_THROW':
            fault_throw = _grid(key, data)
        elif _sed_index(key):
            timeprev = time
            lay = _grid(key, data)
            nsedkeys += 1
            if nsedkeys == 1:
                sed = np.zeros((lay.shape[0], lay.shape[1], 1), REAL)
            i = _sed_index(key) - 1
            if i >= sed.shape[2]:
                sed = gd.resize(sed, (sed.shape[0], sed.shape[1], i + 1))
            if lay.shape != sed.shape[:2]:
                raise InputError(f'{key}: the grid size differs from SED1')
            sed[:, :, i] = lay
    if ntime <= 1:
        timeprev = time
    close_layer(time)
    return res
