"""Model state and the initial state of a run.

The state is the sediment columns, the surface (`top`), the tectonic uplift
and the maps the processes share (wave energy). The initial state is built
from the run settings: from the bathymetry and basement fractions of a new
run, or from the layers of an earlier result (`continue_from`). The output
file starts with a header and the layers of the initial state.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

import numpy as np

from ..config import RunConfig
from ..core.column_grid import ColumnGrid
from ..core.sediment_column import SedColumn
from ..errors import InputError
from ..io import grid_writer as gw
from ..io.numbers import format_g
from ..io.result_file import ResultLayer, read_result
from ..io.surface_import import GridGeometry, import_surface
from ..io.surface_names import layer_surface_name
from ..numerics import REAL

WAVE_MAPS = ('WAVE_ERG_MAP', 'WAVE_ERGVX_MAP', 'WAVE_ERGVY_MAP')


def _empty_grid():
    return np.zeros((0, 0), REAL)


@dataclass
class ModelState:
    columns: ColumnGrid
    top: np.ndarray                 # surface (m), (nx, ny)
    cellside: REAL
    time: REAL                       # ka
    sealevel_curve: np.ndarray
    output: str                     # result file ("" = standard output)
    numlayers: int                  # layers of the initial state
    diameters: np.ndarray           # mm, one for each sediment or more
    tectonics: np.ndarray = field(default_factory=_empty_grid)
    wave_energy: np.ndarray = field(default_factory=_empty_grid)
    wave_energy_x: np.ndarray = field(default_factory=_empty_grid)
    wave_energy_y: np.ndarray = field(default_factory=_empty_grid)
    # fault throw of the last step (None if the run has no active faults)
    fault_throw: np.ndarray | None = None
    # wave maps the initial state holds (WAVE_MAPS names)
    initial_wave_maps: frozenset = frozenset()

    @property
    def continued(self) -> bool:
        """Whether the run continues an earlier result"""
        return self.numlayers > 1


@dataclass
class _Header:
    title: str
    diameters: np.ndarray | None
    cellside: REAL
    xorigin: REAL
    yorigin: REAL
    rotation: REAL


def _dims(shape):
    return f'{shape[0]}x{shape[1]}'


def _fresh_layer(cfg: RunConfig, top) -> ResultLayer:
    """The one layer of the initial state of a new run"""
    t = cfg.time
    time = t.start if t.start is not None else REAL(0)
    if t.sealevel is not None:
        sealevel = t.sealevel
    elif len(t.sealevel_curve):
        sealevel = REAL(t.sealevel_curve[0].imag)
    else:
        sealevel = REAL(0)
    lay = ResultLayer(time=time, timeprev=time, sealevel=sealevel, top=top)
    if cfg.initial_tectonics is not None:
        lay.tectonics = cfg.initial_tectonics
    return lay


def _import_bathymetry(cfg: RunConfig, hdr: _Header, log) -> np.ndarray:
    g = cfg.grid
    geom = GridGeometry()
    geom.xorigin = float(g.xorigin)
    geom.yorigin = float(g.yorigin)
    geom.cellside = float(g.cellside)
    geom.rotation = float(g.rotation)
    geom.nx = g.nx
    geom.ny = g.ny
    top = import_surface(cfg.resolve(cfg.bathymetry_file),
                         cfg.bathymetry_z_factor, not g.origin_given, geom,
                         log)
    if top is None:
        raise InputError(f"unable to import '{cfg.bathymetry_file}'")
    hdr.xorigin = REAL(geom.xorigin)
    hdr.yorigin = REAL(geom.yorigin)
    print(file=log)
    return top


def _create_basement(columns: ColumnGrid, top, sed, hdr: _Header, log):
    """Basement fractions: one map for each sediment, one number for each
    sediment, or equal fractions of the sediments of the diameters (of 3
    sediments if there are none)"""
    nx, ny = top.shape
    maps = sed is not None and sed.ndim == 3
    if sed is not None and len(sed):
        numsed = sed.shape[-1]
        fracs = sed
    else:
        if hdr.diameters is not None and len(hdr.diameters):
            numsed = len(hdr.diameters)
        else:
            print('WARNING: Basement sediment fractions not found\n'
                  '    Assuming 3 sediment types of equal proportions',
                  file=log)
            numsed = 3
        fracs = np.full(numsed, REAL(1.0) / REAL(numsed), REAL)
    print(f'Number of sediment types used = {numsed}', file=log)
    SedColumn.set_num_sediments(numsed)
    if maps:
        if sed.shape[:2] != (nx, ny):
            raise InputError('the basement fraction maps are '
                             f'{_dims(sed.shape)}, the bathymetry is '
                             f'{_dims(top.shape)}')
        columns.create_basement_map(nx, ny, sed)
    else:
        columns.create_basement(nx, ny, fracs)

    if hdr.diameters is not None and len(hdr.diameters):
        if len(hdr.diameters) < numsed:
            raise InputError(f'{len(hdr.diameters)} sediment diameters for '
                             f'{numsed} sediments')
    else:
        # 10^(n/2 - 1) mm for the first, each next one 10 times finer
        diam = REAL(10.0 ** (numsed // 2 - 1))
        d = np.zeros(numsed, REAL)
        for i in range(numsed):
            d[i] = diam
            diam = REAL(diam / REAL(10.0))
        print('WARNING: Sediment diameters not found, using (in mm): ' +
              ' '.join(format_g(x) for x in d), file=log)
        hdr.diameters = d
    SedColumn.set_sed_trans_from_diam(hdr.diameters)
    return numsed


def _start_output(path: str, hdr: _Header, log):
    if path:
        print(f"OUTPUT file: '{path}'", file=log)
        parent = os.path.dirname(path)
        if parent and not os.path.isdir(parent):
            try:
                os.makedirs(parent, exist_ok=True)
            except OSError:
                raise InputError('unable to create the output folder '
                                 f'"{parent}"')
        gw.clear_file(path)
    gw.write_string(path, 'TITLE', hdr.title)
    gw.write_vec(path, 'SED_DIAMETERS', hdr.diameters)
    gw.write_float(path, 'CELLSIDE', hdr.cellside)
    gw.write_float(path, 'XORIGIN', hdr.xorigin)
    gw.write_float(path, 'YORIGIN', hdr.yorigin)
    gw.write_float(path, 'ROTATION', hdr.rotation)


def _write_layer(path, lay: ResultLayer, prevtop, columns, first: bool,
                 faults: bool):
    """Write one layer of the initial state. The first one is the basement
    (fractions of the columns), the others the fractions they were read
    with. faults: whether the run has active faults."""
    gw.write_string(path, '', '')
    gw.write_float(path, 'TIME', lay.timeprev)
    gw.write_float(path, 'SEALEVEL', lay.sealevel)
    gw.write_grid(path, layer_surface_name(0 if first else 1, lay.timeprev),
                  prevtop)
    if first:
        columns.write_sed(path, 'SED')
    else:
        for i in range(SedColumn.num_sediments()):
            gw.write_grid(path, f'SED{i + 1}', lay.sed[:, :, i])
    if lay.tectonics.size:
        gw.write_grid(path, 'TECTONICS', lay.tectonics)
        if lay.fault_throw.shape == lay.tectonics.shape:
            gw.write_grid(path, 'FAULT_THROW', lay.fault_throw)
        elif faults:
            gw.write_grid(path, 'FAULT_THROW',
                          np.zeros(lay.tectonics.shape, REAL))
    for name, m in zip(WAVE_MAPS, (lay.wave_erg, lay.wave_ergvx,
                                   lay.wave_ergvy)):
        if m.size:
            gw.write_grid(path, name, m)


def initial_state(cfg: RunConfig, log=sys.stderr) -> ModelState:
    """Build the initial state of a run and write it to the output file.
    Raises InputError."""
    SedColumn.reset_sediments()
    columns = ColumnGrid()
    if cfg.continue_from:
        path = cfg.resolve(cfg.continue_from)
        if not os.path.isfile(path):
            raise InputError(f"continue_from file '{cfg.continue_from}' not "
                             f"found ('{path}')")
        res = read_result(path)
        geo = res.geometry
        hdr = _Header(res.title or '', res.diameters,
                      geo.get('CELLSIDE', REAL(100)), geo.get('XORIGIN', REAL(0)),
                      geo.get('YORIGIN', REAL(0)), geo.get('ROTATION', REAL(0)))
        layers = res.layers
        last = layers[-1]
        if cfg.time.sealevel is not None:
            last.sealevel = cfg.time.sealevel
        elif not res.sealevel_given and len(cfg.time.sealevel_curve):
            last.sealevel = REAL(cfg.time.sealevel_curve[0].imag)
        basement = layers[0].sed
        if not basement.size:
            basement = None
    else:
        g = cfg.grid
        hdr = _Header('', cfg.diameters, g.cellside, g.xorigin, g.yorigin,
                      g.rotation)
        if cfg.bathymetry_file:
            top = _import_bathymetry(cfg, hdr, log)
        elif cfg.bathymetry is not None:
            top = cfg.bathymetry
        else:
            raise InputError('no [bathymetry] in the run file')
        layers = [_fresh_layer(cfg, top)]
        basement = cfg.base_fractions
    if cfg.title is not None:
        hdr.title = cfg.title

    top0 = layers[0].top
    if not top0.size:
        raise InputError('the initial state has no surface')
    numsed = _create_basement(columns, top0, basement, hdr, log)
    output = cfg.resolve(cfg.output)
    _start_output(output, hdr, log)

    faults = any(f.factor != 0 for f in cfg.faults)
    prevtop = _empty_grid()
    for i, lay in enumerate(layers):
        print(f'Initial layer {i}', file=log)
        if i > 0:
            if lay.sed.ndim != 3 or lay.sed.shape[2] < numsed:
                raise InputError(f'layer {i} of the result has fractions of '
                                 f'fewer than {numsed} sediments')
            columns.add_layer_from_tops(prevtop, lay.top, lay.sed)
        prevtop = lay.top.copy()
        if lay.time < lay.timeprev:
            print('\nWARNING: Reversed time step in the initial state: '
                  f'{format_g(lay.timeprev)} to {format_g(lay.time)}',
                  file=log)
        last = i == len(layers) - 1
        _write_layer(output, lay, prevtop, columns, i == 0, faults and last)
    print(f'Number of initial layers including base = {len(layers)}',
          file=log)

    lay = layers[-1]
    top = lay.top.copy()
    if lay.tectonics.size and lay.tectonics.shape != top.shape:
        raise InputError('the initial tectonics map is '
                         f'{_dims(lay.tectonics.shape)}, the surface is '
                         f'{_dims(top.shape)}')
    for name, groups in (('growth', cfg.growth), ('dispersion',
                                                  cfg.dispersion),
                         ('tectonics', cfg.tectonics)):
        for ig, gr in enumerate(groups):
            if gr.map is not None and gr.map.shape != top.shape:
                raise InputError(f'the map of {name} group {ig + 1} is '
                                 f'{_dims(gr.map.shape)}, the surface is '
                                 f'{_dims(top.shape)}')
    state = ModelState(
        columns=columns, top=top, cellside=hdr.cellside, time=lay.time,
        sealevel_curve=cfg.time.sealevel_curve, output=output,
        numlayers=len(layers), diameters=hdr.diameters,
        tectonics=lay.tectonics.copy(),
        initial_wave_maps=frozenset(
            n for n, m in zip(WAVE_MAPS, (lay.wave_erg, lay.wave_ergvx,
                                          lay.wave_ergvy)) if m.size))
    if state.tectonics.size:
        state.top += state.tectonics
    return state
