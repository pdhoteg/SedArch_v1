"""Input parameters: keyword registration, reading the initial state."""

from __future__ import annotations

import os
import sys

import numpy as np

from ..core.sediment_column import SedColumn
from ..io import grid_data as gd
from ..io import grid_writer as gw
from ..io.grid_input import (
    GridInput, IGNORE, OVERWRITE, OVERHALT, OVERLAST, APPEND, APPHALT, ERROR,
    VALUE, VECTOR, GRID, VOLUME, CURVE, CURVELIST, TABLELIST, STRING)
from ..io.surface_import import GridGeometry, import_surface
from ..io.surface_names import SURFACE_KEYWORD, layer_surface_name

F32 = np.float32


class ModelInput:
    """All variables read into the main program"""

    def __init__(self):
        e_v, e_g, e_vol = gd.empty_vec, gd.empty_grid, gd.empty_volume
        # a. Basic variables
        self.title = ''
        self.outfile = ''
        self.postprocess = ''
        self.cellside = F32(100.0)
        self.xorigin = F32(0.0)
        self.yorigin = F32(0.0)
        self.rotation = F32(0.0)
        self.bathymetry_file = ''
        self.bathymetry_z_factor = F32(1.0)
        self.grid_nx = F32(0.0)
        self.grid_ny = F32(0.0)
        self.sed_diameters = e_v()
        self.sed_base_fracs = e_v()
        # b. Last values
        self.time = F32(0)
        self.timeprev = F32(0)
        self.sealevel = F32(0)
        self.top = e_g()
        self.tectonics = e_g()
        # c. Top-layer sediment fractions
        self.sed = e_vol()
        # d. Time control
        self.step_duration = F32(1.0)
        self.step_count = F32(1.0)
        self.time_sealevel_curve = gd.empty_curve()
        # Growth
        self.growth_factor = e_v()
        self.growth_sed_id = e_v()
        self.level_growth_curve = []
        self.growth_map = e_vol()
        self.time_growth_curve = []
        self.erg_growth_curve = []
        self.clarity_growth_curve = []
        # Dispersion
        self.disp_factor = e_v()
        self.level_disp_curve = []
        self.time_disp_curve = []
        self.disp_map = e_vol()
        # Channels
        self.channel_factor = e_v()
        self.channel_rework_factor = e_v()
        self.channel_event_period = e_v()
        self.channel_event_duration = e_v()
        self.channel_sources = []
        self.time_channel_curve = []
        # Waves
        self.wave_factor = e_v()
        self.wave_sed_factor = F32(0)
        self.wave_sources = []
        self.time_wave_curve = []
        self.wave_erg_map = e_vol()
        self.wave_ergvx_map = e_vol()
        self.wave_ergvy_map = e_vol()
        self.wave_erg_map_read = e_g()
        self.wave_ergvx_map_read = e_g()
        self.wave_ergvy_map_read = e_g()
        self.wave_cur_factor = e_v()
        self.wave_cur_sed_factor = F32(0)
        # Vertical tectonics
        self.tect_factor = e_v()
        self.tect_map = e_vol()
        self.time_tect_curve = []
        # Faults
        self.fault_factor = e_v()
        self.fault_trace = []
        self.fault_type = e_v()
        self.fault_rake = e_v()
        self.fault_dip = e_v()
        self.fault_hw_side = e_v()
        self.fault_strike = e_v()
        self.fault_hw_decay = e_v()
        self.fault_fw_decay = e_v()
        self.fault_fw_ratio = e_v()
        self.fault_taper = e_v()
        self.time_fault_curve = []
        self.fault_throw_read = e_g()
        # Sheet flow and tides (read only)
        self.sflow_factor = e_v()
        self.sflow_sed_factor = F32(0)
        self.time_sflow_curve = []
        self.sflow_source_map = e_vol()
        self.tide_factor = e_v()
        self.time_tide_curve = []

    def check_map_sizes(self, err=sys.stderr) -> bool:
        top = self.top
        nxt, nyt = top.shape
        if self.tectonics.size:
            if self.tectonics.shape != top.shape:
                print('ERROR: Incompatible dimensions of TECTONICS: '
                      f'{_dims(self.tectonics.shape)}', file=err)
                print(f'       BATHYMETRY dimensions are: {_dims(top.shape)}',
                      file=err)
                return False
        if self.sed.size:
            nx, ny, ns = self.sed.shape
            for is_ in range(ns):
                if (nx > 1 and nx != nxt) or (ny > 1 and ny != nyt):
                    print(f'ERROR: Incompatible dimensions of SED{is_ + 1}: '
                          f'{nx}, {ny}', file=err)
                    print(f'       BATHYMETRY dimensions are: {nxt}, {nyt}',
                          file=err)
                    return False
        for name, vol in (('GROWTH_MAP', self.growth_map),
                          ('DISP_MAP', self.disp_map),
                          ('TECT_MAP', self.tect_map)):
            if vol.size:
                for im in range(vol.shape[2]):
                    if vol.shape[:2] != top.shape:
                        print(f'ERROR: Incompatible dimensions of {name} '
                              f'{im + 1}: {_dims(vol.shape[:2])}', file=err)
                        print('       BATHYMETRY dimensions are: '
                              f'{_dims(top.shape)}', file=err)
                        return False
        return True


def _dims(shape):
    return f'{shape[0]}x{shape[1]}'


_KEYWORDS = [
    # a. Basic variables
    ('TITLE', IGNORE, STRING, 'title'),
    ('OUTFILE', ERROR, STRING, 'outfile'),
    ('POSTPROCESS', ERROR, STRING, 'postprocess'),
    ('CELLSIDE', ERROR, VALUE, 'cellside'),
    ('XORIGIN', ERROR, VALUE, 'xorigin'),
    ('YORIGIN', ERROR, VALUE, 'yorigin'),
    ('ROTATION', ERROR, VALUE, 'rotation'),
    ('SED_DIAMETERS', ERROR, VECTOR, 'sed_diameters'),
    ('SED_BASE_FRACS', ERROR, VECTOR, 'sed_base_fracs'),
    ('BATHYMETRY_FILE', ERROR, STRING, 'bathymetry_file'),
    ('BATHYMETRY_Z_FACTOR', ERROR, VALUE, 'bathymetry_z_factor'),
    ('NX', ERROR, VALUE, 'grid_nx'),
    ('NY', ERROR, VALUE, 'grid_ny'),
    # b. Last values
    ('TIME', OVERHALT, VALUE, 'time'),
    ('TIMEPREV', ERROR, VALUE, 'timeprev'),
    ('SEALEVEL', OVERHALT, VALUE, 'sealevel'),
    (SURFACE_KEYWORD, OVERWRITE, GRID, 'top'),
    ('TECTONICS', OVERHALT, GRID, 'tectonics'),
    # c. Sediment fractions
    ('SED#', APPHALT, VOLUME, 'sed'),
    # d. Time control and sea level
    ('STEP_DURATION', IGNORE, VALUE, 'step_duration'),
    ('STEP_COUNT', IGNORE, VALUE, 'step_count'),
    ('TIME_SEALEVEL_CURVE', IGNORE, CURVE, 'time_sealevel_curve'),
    # Growth
    ('GROWTH_FACTOR', APPHALT, VECTOR, 'growth_factor'),
    ('GROWTH_SED_ID', OVERLAST, VECTOR, 'growth_sed_id'),
    ('LEVEL_GROWTH_CURVE', OVERLAST, CURVELIST, 'level_growth_curve'),
    ('GROWTH_MAP', OVERLAST, VOLUME, 'growth_map'),
    ('TIME_GROWTH_CURVE', OVERLAST, CURVELIST, 'time_growth_curve'),
    ('ERG_GROWTH_CURVE', OVERLAST, CURVELIST, 'erg_growth_curve'),
    ('CLARITY_GROWTH_CURVE', OVERLAST, CURVELIST, 'clarity_growth_curve'),
    # Dispersion
    ('DISP_FACTOR', APPHALT, VECTOR, 'disp_factor'),
    ('LEVEL_DISP_CURVE', OVERLAST, CURVELIST, 'level_disp_curve'),
    ('TIME_DISP_CURVE', OVERLAST, CURVELIST, 'time_disp_curve'),
    ('DISP_MAP', OVERLAST, VOLUME, 'disp_map'),
    # Sheet flow
    ('SFLOW_FACTOR', APPHALT, VECTOR, 'sflow_factor'),
    ('SFLOW_SED_FACTOR', ERROR, VALUE, 'sflow_sed_factor'),
    ('TIME_SFLOW_CURVE', OVERLAST, CURVELIST, 'time_sflow_curve'),
    ('SFLOW_SOURCE_MAP', OVERLAST, VOLUME, 'sflow_source_map'),
    # Tides
    ('TIDE_FACTOR', APPHALT, VECTOR, 'tide_factor'),
    ('TIME_TIDE_CURVE', OVERLAST, CURVELIST, 'time_tide_curve'),
    # Channels
    ('CHANNEL_FACTOR', APPHALT, VECTOR, 'channel_factor'),
    ('CHANNEL_REWORK_FACTOR', OVERLAST, VECTOR, 'channel_rework_factor'),
    ('CHANNEL_EVENT_PERIOD', OVERLAST, VECTOR, 'channel_event_period'),
    ('CHANNEL_EVENT_DURATION', OVERLAST, VECTOR, 'channel_event_duration'),
    ('CHANNEL_SOURCES', OVERLAST, TABLELIST, 'channel_sources'),
    ('TIME_CHANNEL_CURVE', OVERLAST, CURVELIST, 'time_channel_curve'),
    # Waves
    ('WAVE_FACTOR', APPHALT, VECTOR, 'wave_factor'),
    ('WAVE_SED_FACTOR', APPEND, VALUE, 'wave_sed_factor'),
    ('WAVE_SOURCES', APPEND, TABLELIST, 'wave_sources'),
    ('TIME_WAVE_CURVE', APPEND, CURVELIST, 'time_wave_curve'),
    ('WAVE_ERG_MAP', OVERWRITE, GRID, 'wave_erg_map_read'),
    ('WAVE_ERGVX_MAP', OVERWRITE, GRID, 'wave_ergvx_map_read'),
    ('WAVE_ERGVY_MAP', OVERWRITE, GRID, 'wave_ergvy_map_read'),
    # Wave-induced currents
    ('WAVE_CUR_FACTOR', ERROR, VECTOR, 'wave_cur_factor'),
    ('WAVE_CUR_SED_FACTOR', ERROR, VALUE, 'wave_cur_sed_factor'),
    # Vertical tectonics
    ('TECT_FACTOR', APPHALT, VECTOR, 'tect_factor'),
    ('TECT_MAP', OVERLAST, VOLUME, 'tect_map'),
    ('TIME_TECT_CURVE', OVERLAST, CURVELIST, 'time_tect_curve'),
    # Faults
    ('FAULT_FACTOR', APPHALT, VECTOR, 'fault_factor'),
    ('FAULT_TRACE', OVERLAST, CURVELIST, 'fault_trace'),
    ('FAULT_TYPE', OVERLAST, VECTOR, 'fault_type'),
    ('FAULT_RAKE', OVERLAST, VECTOR, 'fault_rake'),
    ('FAULT_DIP', OVERLAST, VECTOR, 'fault_dip'),
    ('FAULT_HW_SIDE', OVERLAST, VECTOR, 'fault_hw_side'),
    ('FAULT_STRIKE', OVERLAST, VECTOR, 'fault_strike'),
    ('FAULT_HW_DECAY', OVERLAST, VECTOR, 'fault_hw_decay'),
    ('FAULT_FW_DECAY', OVERLAST, VECTOR, 'fault_fw_decay'),
    ('FAULT_FW_RATIO', OVERLAST, VECTOR, 'fault_fw_ratio'),
    ('FAULT_TAPER', OVERLAST, VECTOR, 'fault_taper'),
    ('TIME_FAULT_CURVE', OVERLAST, CURVELIST, 'time_fault_curve'),
    ('FAULT_THROW', OVERWRITE, GRID, 'fault_throw_read'),
]

# Keys resized with the factor of each group
_GROUPS = {
    'WAVE_FACTOR': ['WAVE_FACTOR', 'WAVE_SOURCES', 'TIME_WAVE_CURVE'],
    'DISP_FACTOR': ['DISP_FACTOR', 'LEVEL_DISP_CURVE', 'TIME_DISP_CURVE',
                    'DISP_MAP'],
    'SFLOW_FACTOR': ['SFLOW_FACTOR', 'TIME_SFLOW_CURVE', 'SFLOW_SOURCE_MAP'],
    'TIDE_FACTOR': ['TIDE_FACTOR', 'TIME_TIDE_CURVE'],
    'CHANNEL_FACTOR': ['CHANNEL_FACTOR', 'CHANNEL_SOURCES',
                       'TIME_CHANNEL_CURVE', 'CHANNEL_REWORK_FACTOR',
                       'CHANNEL_EVENT_PERIOD', 'CHANNEL_EVENT_DURATION'],
    'GROWTH_FACTOR': ['GROWTH_FACTOR', 'GROWTH_SED_ID', 'LEVEL_GROWTH_CURVE',
                      'GROWTH_MAP', 'TIME_GROWTH_CURVE', 'ERG_GROWTH_CURVE',
                      'CLARITY_GROWTH_CURVE'],
    'TECT_FACTOR': ['TECT_FACTOR', 'TIME_TECT_CURVE', 'TECT_MAP'],
    'FAULT_FACTOR': ['FAULT_FACTOR', 'FAULT_TRACE', 'FAULT_TYPE',
                     'FAULT_RAKE', 'FAULT_DIP', 'FAULT_HW_SIDE',
                     'FAULT_STRIKE', 'FAULT_HW_DECAY', 'FAULT_FW_DECAY',
                     'FAULT_FW_RATIO', 'FAULT_TAPER', 'TIME_FAULT_CURVE'],
}


def register_keywords(gridinput: GridInput, v: ModelInput) -> bool:
    ok = True
    for key, action, dtype, attr in _KEYWORDS:
        ok = ok and gridinput.register(key, action, dtype, v, attr)
    return ok


def on_keyword_recurrence(gridinput: GridInput, ipos_halting: int,
                          err=sys.stderr) -> bool:
    """Called when a halting keyword recurs, before its data is read.
    Returns whether the layer is done."""
    varname = gridinput.registered_variable_name_at(ipos_halting)
    numoccurr = gridinput.num_occurr_at(ipos_halting)
    if varname in _GROUPS:
        highdim = gridinput.high_dim_at(varname)
        for key in _GROUPS[varname]:
            gridinput.resize_high_dim_at(key, highdim + 1)
    elif varname == 'SED#':
        if not gridinput.copy_variable('TIME', 'TIMEPREV'):
            print('WARNING: Unable to copy previous time', file=err)
    elif varname == 'TIME':
        if numoccurr > 1:
            return True
    return False


def read_initial_state(gridinput: GridInput, v: ModelInput, seq,
                       ostr=sys.stdout):
    """Read all input and write the initial state.
    Returns (ok, number of layers read incl. basement)."""
    SedColumn.reset_sediments()
    v.outfile = ''
    v.cellside = F32(100.0)
    v.xorigin = F32(0.0)
    v.yorigin = F32(0.0)
    v.rotation = F32(0.0)
    v.bathymetry_file = ''
    v.bathymetry_z_factor = F32(1.0)
    v.grid_nx = F32(0.0)
    v.grid_ny = F32(0.0)
    v.time = F32(0)
    v.sealevel = F32(0)
    v.top = gd.empty_grid()
    v.tectonics = gd.empty_grid()

    prevtop = gd.empty_grid()
    more = True
    numlayers = 0
    while True:
        print(f'Reading layer {numlayers}', file=ostr)
        ok, more = gridinput.read(on_keyword_recurrence)
        if not ok:
            more = False
        if not more:
            print('Done reading\n', file=ostr)

        if v.sed.ndim != 3:
            v.sed = gd.empty_volume()
        nx, ny, numsed = v.sed.shape
        numsedmap = numsed if (nx > 1 or ny > 1) else 0

        if numlayers == 0:
            fracs = gd.empty_vec()
            if numsed == 0 and v.sed_base_fracs.size:
                numsed = int(v.sed_base_fracs.shape[0])
                fracs = v.sed_base_fracs.astype(F32).copy()
            if numsed == 0 and v.sed_diameters.size:
                numsed = int(v.sed_diameters.shape[0])
                fracs = np.full(numsed, F32(1.0) / F32(numsed), F32)
            if numsed == 0:
                print('WARNING: Basement sediment fractions not found\n'
                      '    Assuming 3 sediment types of equal proportions',
                      file=ostr)
                numsed = 3
                fracs = np.full(numsed, F32(1.0) / F32(numsed), F32)
            if numsedmap == 0 and nx == 1 and ny == 1:
                fracs = np.array([v.sed[0, 0, is_] for is_ in range(numsed)],
                                 F32)

            print(f'Number of sediment types used = {numsed}', file=ostr)
            SedColumn.set_num_sediments(numsed)
            v.sed = gd.set_size(v.sed, (nx, ny, numsed))

            if v.bathymetry_file:
                if v.top.size:
                    print('ERROR: Both BATHYMETRY_FILE and a BATHYMETRY grid '
                          'given', file=ostr)
                    return False, numlayers
                v.bathymetry_file = GridInput.rel_path(
                    v.bathymetry_file, gridinput.parent_string())
                geom = GridGeometry()
                geom.xorigin = float(v.xorigin)
                geom.yorigin = float(v.yorigin)
                geom.cellside = float(v.cellside)
                geom.rotation = float(v.rotation)
                geom.nx = int(v.grid_nx)
                geom.ny = int(v.grid_ny)
                fitorigin = (gridinput.num_occurr_at('XORIGIN') == 0 and
                             gridinput.num_occurr_at('YORIGIN') == 0)
                top = import_surface(v.bathymetry_file, v.bathymetry_z_factor,
                                     fitorigin, geom, ostr)
                if top is None:
                    return False, numlayers
                v.top = top
                v.xorigin = F32(geom.xorigin)
                v.yorigin = F32(geom.yorigin)
                print(file=ostr)

            if not v.top.size:
                print('ERROR: BATHYMETRY (or BATHYMETRY_FILE) absent or '
                      'misplaced in input', file=ostr)
                return False, numlayers
            if numsedmap == 0:
                seq.create_basement(v.top.shape[0], v.top.shape[1], fracs)
            else:
                seq.create_basement_map(v.top.shape[0], v.top.shape[1], v.sed)

            if v.sed_diameters.size > 0:
                if v.sed_diameters.size < numsed:
                    print('ERROR: Number of sediment diameters '
                          f'({v.sed_diameters.size}) is less than number of '
                          f'initial sediments ({numsed})', file=ostr)
                    return False, numlayers
            else:
                diam = F32(10.0 ** (numsed // 2 - 1))
                msg = 'WARNING: Sediment diameters not found, using (in mm): '
                d = np.zeros(numsed, F32)
                for is_ in range(numsed):
                    msg += ' ' + gw.fmt_g(diam)
                    d[is_] = diam
                    diam = F32(diam / F32(10.0))
                print(msg, file=ostr)
                v.sed_diameters = d
            SedColumn.set_sed_trans_from_diam(v.sed_diameters)

            write_output_header(gridinput, v, ostr)

            if gridinput.num_occurr_at('TIME') <= 1:
                v.timeprev = v.time
        else:
            if numsedmap < numsed:
                print('ERROR: Insufficient sediment fraction information at '
                      f'layer {numlayers}', file=ostr)
                print('       Possibly multiple occurrences of a state '
                      'variable', file=ostr)
                return False, numlayers
            seq.add_layer_from_tops(prevtop, v.top, v.sed)

        prevtop = v.top.copy()

        if gridinput.num_occurr_at('SEALEVEL') == 0 and \
                gridinput.num_occurr_at('TIME_SEALEVEL_CURVE') > 0:
            v.sealevel = F32(v.time_sealevel_curve[0].imag)

        if v.time < v.timeprev:
            print('\nWARNING: Reversed time step in input file: '
                  f'{gw.fmt_g(v.timeprev)} to {gw.fmt_g(v.time)}', file=ostr)

        usecolumns = numlayers == 0
        write_input_layer(gridinput, v, prevtop, seq, usecolumns, ostr)

        if more:
            for key in ('SEALEVEL', SURFACE_KEYWORD, 'TECTONICS',
                        'WAVE_ERG_MAP', 'WAVE_ERGVX_MAP', 'WAVE_ERGVY_MAP'):
                gridinput.clear_data_at(key)

        numlayers += 1
        if not more:
            break

    highdimfact = gridinput.high_dim_at('GROWTH_FACTOR')
    highdimid = gridinput.high_dim_at('GROWTH_SED_ID')
    if highdimid != highdimfact:
        print(f'ERROR: Number of GROWTH_FACTOR ({highdimfact}) does not '
              f'equal number of GROWTH_SED_ID ({highdimid})', file=ostr)
        return False, numlayers

    print(f'Number of initial layers including base = {numlayers}',
          file=ostr)
    return True, numlayers


def write_output_header(gridinput: GridInput, v: ModelInput,
                        ostr=sys.stdout, err=sys.stderr) -> bool:
    if v.outfile:
        v.outfile = GridInput.rel_path(v.outfile, gridinput.parent_string())
        print(f"OUTPUT file: '{v.outfile}'", file=ostr)
        parent = os.path.dirname(v.outfile)
        if parent and not os.path.isdir(parent):
            try:
                os.makedirs(parent, exist_ok=True)
            except OSError:
                print('ERROR: Unable to create output directory: '
                      f'"{parent}"', file=err)
                raise SystemExit(-1)
        gw.clear_file(v.outfile)
    gw.write_string(v.outfile, 'TITLE', v.title)
    gw.write_vec(v.outfile, 'SED_DIAMETERS', v.sed_diameters)
    gw.write_float(v.outfile, 'CELLSIDE', v.cellside)
    gw.write_float(v.outfile, 'XORIGIN', v.xorigin)
    gw.write_float(v.outfile, 'YORIGIN', v.yorigin)
    gw.write_float(v.outfile, 'ROTATION', v.rotation)
    return True


def write_input_layer(gridinput: GridInput, v: ModelInput, prevtop, seq,
                      usecolumns: bool, ostr=sys.stdout) -> bool:
    out = v.outfile
    gw.write_string(out, '', '')
    gw.write_float(out, 'TIME', v.timeprev)
    gw.write_float(out, 'SEALEVEL', v.sealevel)
    gw.write_grid(out, layer_surface_name(0 if usecolumns else 1, v.timeprev),
                  prevtop)
    if usecolumns:
        if not seq.write_sed(out, 'SED'):
            return False
    else:
        for is_ in range(SedColumn.num_sediments()):
            if not gw.write_grid(out, f'SED{is_ + 1}', v.sed[:, :, is_]):
                return False

    if v.tectonics.size:
        gw.write_grid(out, 'TECTONICS', v.tectonics)
        samedims = v.fault_throw_read.shape == v.tectonics.shape
        if samedims or bool(np.any(v.fault_factor != F32(0))):
            if samedims:
                gw.write_grid(out, 'FAULT_THROW', v.fault_throw_read)
            else:
                gw.write_grid(out, 'FAULT_THROW',
                              np.zeros(v.tectonics.shape, F32))

    if v.wave_erg_map_read.size:
        gw.write_grid(out, 'WAVE_ERG_MAP', v.wave_erg_map_read)
    if v.wave_ergvx_map_read.size:
        gw.write_grid(out, 'WAVE_ERGVX_MAP', v.wave_ergvx_map_read)
    if v.wave_ergvy_map_read.size:
        gw.write_grid(out, 'WAVE_ERGVY_MAP', v.wave_ergvy_map_read)
    return True
