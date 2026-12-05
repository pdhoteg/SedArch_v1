"""The transport processes of a simulation, in the order they run in a
(sub-)step:
  1. channel refill: the load reworked in the previous step is put back
  2. waves: wave energy, then dispersion of sediment by the waves
  3. wave currents
  4. dispersion: slope-driven dispersion of sediment
  5. channel flow: flow, erosion and deposition, then rework
  6. sheet flow
  7. stream power
  8. growth: in-situ sediment growth
Each process holds its settings and what it keeps from one step to the
next; the numerical work is in sedarch.processes.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field

import numpy as np

from ..core.grid_ops import interpolate_value
from ..errors import InputError
from ..io import grid_writer as gw
from ..io.numbers import format_g
from ..numerics import REAL
from ..processes import channels as channel_flow
from ..processes.base import Process, StepTime
from ..processes.dispersion import disperse_by_waves, disperse_sediment
from ..processes.growth import (clastic_thickness, grow_sediment,
                                growth_uses_clarity, turbidity_map)
from ..processes.hillslope import diffuse_hillslopes, hillslope_on
from ..processes.sheet_flow import erode_by_stream_power, move_by_sheet_flow
from ..processes.wave_currents import (move_by_wave_currents,
                                       wave_current_drive, wave_current_map)
from ..processes.waves import simulate_waves


def mean_sea_level(curve, begin, end):
    """Mean sea level over a time span (0 without a sea-level curve)"""
    return REAL((interpolate_value(curve, begin, 0.0) +
                 interpolate_value(curve, end, 0.0)) / REAL(2.0))


def _first_nonfinite(g):
    """(ix, iy) of the first value that is not finite (in the order of the
    nodes), None if all are"""
    bad = ~np.isfinite(g.ravel(order='F'))
    if not bad.any():
        return None
    i = int(np.argmax(bad))
    return i % g.shape[0], i // g.shape[0]


def _ncols(m):
    m = np.asarray(m)
    return m.shape[1] if m.ndim == 2 else 0


def _nrows(m):
    m = np.asarray(m)
    return m.shape[0] if m.ndim == 2 else 0


# Channels

@dataclass
class ChannelRun:
    """What a channel group keeps from one step to the next"""
    events: int = 1              # flow events in this step
    event_time: REAL = REAL(0)   # ka since the first step
    paths: list = field(default_factory=list)   # node paths of the channels
    loads: list = field(default_factory=list)   # load taken up by rework


class ChannelShared:
    """What the channel refill and flow share"""

    def __init__(self, ngroups):
        self.started = False
        self.runs = [ChannelRun() for _ in range(ngroups)]


class ChannelRefill(Process):
    name = 'channels'

    def __init__(self, cfg, shared, log=sys.stderr):
        super().__init__(cfg, log)
        self.shared = shared

    def run(self, t, s) -> bool:
        sh = self.shared
        if not sh.started:  # first step: nothing held yet
            sh.started = True
            return True
        curve = self.cfg.time.sealevel_curve
        channel_flow.refill_channels(
            s.top, s.columns, s.cellside, t.begin, t.limit,
            interpolate_value(curve, t.begin), interpolate_value(curve,
                                                                 t.limit),
            self.cfg.channels, sh.runs)
        return True


class ChannelFlow(Process):
    name = 'channels'

    def __init__(self, cfg, shared, log=sys.stderr):
        super().__init__(cfg, log)
        self.shared = shared

    def describe(self):
        for i, g in enumerate(self.cfg.channels):
            self.say(f'  channel group {i + 1}: factor {format_g(g.factor)}, '
                     f'rework factor {format_g(g.rework_factor)}, event '
                     f'period {format_g(g.event_period)} ka, event duration '
                     f'{format_g(g.event_duration)} s, '
                     f'{_ncols(g.sources)} source(s)')

    def run(self, t, s) -> bool:
        groups = self.cfg.channels
        runs = self.shared.runs
        for g, r in zip(groups, runs):
            per = REAL(g.event_period)
            if per <= 0 or g.event_duration <= 0:
                continue
            num0 = int(r.event_time / per)
            r.event_time = REAL(r.event_time + t.duration)
            r.events = int(r.event_time / per) - num0
        curve = self.cfg.time.sealevel_curve
        if not channel_flow.simulate_channels(
                s.top, s.columns, s.cellside, t.begin, t.end, curve, groups,
                runs, self.log):
            return self.failed(t)
        channel_flow.rework_channels(
            s.top, s.columns, s.cellside, t.begin, t.limit,
            interpolate_value(curve, t.begin), interpolate_value(curve,
                                                                 t.limit),
            groups, runs)
        return True


def _check_channels(cfg, nx, ny, cellside, ndiam):
    for i, g in enumerate(cfg.channels):
        gid = f'[[channel]] {i + 1}'
        nvalues = _nrows(g.sources)
        if _ncols(g.sources) > 0 and nvalues != 3 + ndiam:
            raise InputError(f'{gid}: each source has {nvalues} values; it '
                             'needs x, y, water discharge and one rate for '
                             f'each of the {ndiam} sediments')
        if (g.event_period <= 0) != (g.event_duration <= 0):
            raise InputError(
                f'{gid}: event_period and event_duration must both be above '
                '0 (unsteady flow) or both 0 (steady flow)')
        for isrc in range(_ncols(g.sources)):
            x = REAL(g.sources[0, isrc])
            y = REAL(g.sources[1, isrc])
            if (x < 0 or y < 0 or x / cellside >= nx - 1 or
                    y / cellside >= ny - 1):
                raise InputError(f'{gid}: source {isrc + 1} '
                                 f'({format_g(x)}, {format_g(y)}) is outside '
                                 'the grid')


# Waves

class Waves(Process):
    name = 'waves'

    def describe(self):
        for i, g in enumerate(self.cfg.waves):
            self.say(f'  wave group {i + 1}: factor {format_g(g.factor)}, '
                     f'{_ncols(g.sources)} source(s)')

    def run(self, t, s) -> bool:
        out = s.output
        shape = s.top.shape
        # The maps are made in the first step (and written with the initial
        # state, unless carried from the result continued from), then reset
        if not s.wave_energy.size:
            s.wave_energy = np.zeros(shape, REAL)
            if 'WAVE_ERG_MAP' not in s.carried:
                gw.write_grid(out, 'WAVE_ERG_MAP', s.wave_energy)
        else:
            s.wave_energy.fill(0)
        if not s.wave_energy_x.size or not s.wave_energy_y.size:
            s.wave_energy_x = np.zeros(shape, REAL)
            s.wave_energy_y = np.zeros(shape, REAL)
            if 'WAVE_ERGVX_MAP' not in s.carried:
                gw.write_grid(out, 'WAVE_ERGVX_MAP', s.wave_energy_x)
            if 'WAVE_ERGVY_MAP' not in s.carried:
                gw.write_grid(out, 'WAVE_ERGVY_MAP', s.wave_energy_y)
        else:
            s.wave_energy_x.fill(0)
            s.wave_energy_y.fill(0)
        if not simulate_waves(s.top, s.cellside, t.begin, t.end,
                              self.cfg.time.sealevel_curve, self.cfg.waves,
                              s.wave_energy, s.wave_energy_x,
                              s.wave_energy_y, self.log):
            return self.failed(t)
        disperse_by_waves(s.top, s.columns, s.cellside, t.begin, t.end,
                          self.cfg.time.sealevel_curve,
                          REAL(self.cfg.wave_sed_factor),
                          s.wave_energy * REAL(0.01))
        return True


class WaveCurrents(Process):
    name = 'wave currents'

    def __init__(self, cfg, log=sys.stderr):
        super().__init__(cfg, log)
        self.lost = 0.0
        self.gained = 0.0

    def describe(self):
        c = self.cfg.wave_currents
        self.say(f'  wave currents: factor {format_g(c.factor)}, sediment '
                 f'factor {format_g(c.sed_factor)}, surf zone depth '
                 f'{format_g(c.max_depth)} m')

    def run(self, t, s) -> bool:
        c = self.cfg.wave_currents
        sea = mean_sea_level(self.cfg.time.sealevel_curve, t.begin, t.end)
        if not s.current_x.size:  # first step: written like the wave maps
            s.current_x = np.zeros(s.top.shape, REAL)
            s.current_y = np.zeros(s.top.shape, REAL)
            if 'WAVE_CUR_VX_MAP' not in s.carried:
                gw.write_grid(s.output, 'WAVE_CUR_VX_MAP', s.current_x)
            if 'WAVE_CUR_VY_MAP' not in s.carried:
                gw.write_grid(s.output, 'WAVE_CUR_VY_MAP', s.current_y)
        drivex, drivey = wave_current_drive(s.top, sea, c.factor,
                                            s.wave_energy_x, s.wave_energy_y)
        bad = _first_nonfinite(drivex) or _first_nonfinite(drivey)
        if bad:
            return self.not_number(t, 'current', *bad)
        s.current_x, s.current_y = wave_current_map(s.top, sea, c.max_depth,
                                                    drivex, drivey)
        lost, gained = move_by_wave_currents(
            s.top, s.columns, s.cellside, t.begin, t.end, sea, c.max_depth,
            c.sed_factor, drivex, drivey)
        self.lost += lost
        self.gained += gained
        return True

    def report_totals(self):
        self.say(f'  wave currents carried {self.lost * 1e-9:g} km3 out over '
                 f'the grid edges and brought {self.gained * 1e-9:g} km3 in')


# Dispersion

class Dispersion(Process):
    name = 'dispersion'

    def describe(self):
        for i, g in enumerate(self.cfg.dispersion):
            self.say(f'  dispersion group {i + 1}: factor '
                     f'{format_g(g.factor)}, {len(g.level_curve)} level '
                     'curve point(s)')

    def run(self, t, s) -> bool:
        disperse_sediment(s.top, s.columns, s.cellside, t.begin, t.end,
                          self.cfg.time.sealevel_curve, self.cfg.dispersion)
        return True


# Sheet flow and stream power

class SheetFlow(Process):
    name = 'sheet flow'

    def __init__(self, cfg, log=sys.stderr):
        super().__init__(cfg, log)
        self.lost = 0.0
        self.to_sea = 0.0

    def describe(self):
        for i, g in enumerate(self.cfg.sheet_flow):
            self.say(f'  sheet flow group {i + 1}: factor '
                     f'{format_g(g.factor)} m3/s')

    def run(self, t, s) -> bool:
        cfg = self.cfg
        sea = mean_sea_level(cfg.time.sealevel_curve, t.begin, t.end)
        if not s.sheet_discharge.size:  # first step: initial state
            s.sheet_discharge = np.zeros(s.top.shape, REAL)
            s.sheet_depth = np.zeros(s.top.shape, REAL)
            if 'SFLOW_DISCHARGE_MAP' not in s.carried:
                gw.write_grid(s.output, 'SFLOW_DISCHARGE_MAP',
                              s.sheet_discharge)
            if 'SFLOW_DEPTH_MAP' not in s.carried:
                gw.write_grid(s.output, 'SFLOW_DEPTH_MAP', s.sheet_depth)
        q, d, lost, to_sea = move_by_sheet_flow(
            s.top, s.columns, s.cellside, t.begin, t.end, sea, s.diameters,
            cfg.sheet_flow, cfg.sheet_flow_sed_factor,
            cfg.sheet_flow_plume_length)
        s.sheet_discharge[...] = q
        s.sheet_depth[...] = d
        self.lost += lost
        self.to_sea += to_sea
        bad = _first_nonfinite(s.sheet_discharge) or \
            _first_nonfinite(s.sheet_depth)
        if bad:
            return self.not_number(t, 'flow', *bad)
        return True

    def report_totals(self):
        self.say(f'  sheet flow brought {self.to_sea * 1e-9:g} km3 to the sea '
                 f'and carried {self.lost * 1e-9:g} km3 out over the grid '
                 'edges')


class StreamPower(Process):
    name = 'stream power'

    def __init__(self, cfg, log=sys.stderr):
        super().__init__(cfg, log)
        self.lost = 0.0
        self.to_sea = 0.0
        self.discharge = None

    def describe(self):
        p = self.cfg.stream_power
        g = format_g
        self.say(f'  stream power: K {g(p.k)}, m {g(p.m)}, n {g(p.n)}, runoff '
                 f'{g(p.runoff)} m/a, transport {g(p.transport)}, sediment '
                 f'erodibility x {g(p.sed_k)}, plume {g(p.plume_length)} m')
        if p.rain_gradient != 0 or p.windward != 0:
            self.say(f'  orographic rain: gradient {g(p.rain_gradient)} per '
                     f'km, wind from {g(p.wind_azimuth)} degrees, windward '
                     f'factor {g(p.windward)}')

    def run(self, t, s) -> bool:
        sea = mean_sea_level(self.cfg.time.sealevel_curve, t.begin, t.end)
        self.discharge, lost, to_sea = erode_by_stream_power(
            s.top, s.columns, s.cellside, t.begin, t.end, sea, s.diameters,
            self.cfg.stream_power)
        self.lost += lost
        self.to_sea += to_sea
        bad = _first_nonfinite(self.discharge)
        if bad:
            return self.not_number(t, 'discharge', *bad)
        return True

    def report_totals(self):
        self.say(f'  stream power brought {self.to_sea * 1e-9:g} km3 to the '
                 f'sea and carried {self.lost * 1e-9:g} km3 out over the grid '
                 'edges')


# Hillslope diffusion

class Hillslope(Process):
    name = 'hillslope'

    def __init__(self, cfg, log=sys.stderr):
        super().__init__(cfg, log)
        self.moved = 0.0
        self.to_sea = 0.0

    def describe(self):
        h = self.cfg.hillslope
        text = f'  hillslope: diffusivity {format_g(h.diffusivity)} m2/ka'
        if h.critical_slope > 0:
            text += f', critical slope {format_g(h.critical_slope)}'
        self.say(text)

    def run(self, t, s) -> bool:
        sea = mean_sea_level(self.cfg.time.sealevel_curve, t.begin, t.end)
        moved, to_sea = diffuse_hillslopes(s.top, s.columns, s.cellside,
                                           t.duration, sea,
                                           self.cfg.hillslope)
        self.moved += moved
        self.to_sea += to_sea
        return True

    def report_totals(self):
        self.say(f'  hillslope moved {self.moved * 1e-9:g} km3, '
                 f'{self.to_sea * 1e-9:g} km3 of it into the sea')


def stream_power_on(p) -> bool:
    return p.k > 0


def _check_stream_power(p):
    if p.m < 0 or p.n <= 0 or p.runoff <= 0 or p.transport < 0 or \
            p.sed_k <= 0 or p.plume_length <= 0:
        raise InputError('[stream_power]: m must be 0 or more; n, runoff, '
                         'sediment erodibility and plume length above 0; '
                         'transport 0 or more')


# Growth

class Growth(Process):
    name = 'growth'

    def __init__(self, cfg, log=sys.stderr):
        super().__init__(cfg, log)
        self.clarity = growth_uses_clarity(cfg.growth)
        self.clastic_before = None

    def describe(self):
        for i, g in enumerate(self.cfg.growth):
            self.say(f'  growth group {i + 1}: factor {format_g(g.factor)}, '
                     f'sediment {format_g(g.sed_id)}; curve points: time '
                     f'{len(g.time_curve)}, level {len(g.level_curve)}, '
                     f'energy {len(g.energy_curve)}, clarity '
                     f'{len(g.clarity_curve)}')

    def prepare(self, t, s):
        if self.clarity:  # sediment not grown at the start of the step
            nx, ny = s.top.shape
            self.clastic_before = clastic_thickness(s.columns,
                                                    self.cfg.growth, nx, ny)

    def run(self, t, s) -> bool:
        cfg = self.cfg
        if self.clarity:
            if not s.turbidity.size and 'TURBIDITY_MAP' not in s.carried:
                gw.write_grid(s.output, 'TURBIDITY_MAP',
                              np.zeros(s.top.shape, REAL))
            sea = mean_sea_level(cfg.time.sealevel_curve, t.begin, t.end)
            s.turbidity = turbidity_map(s.columns, cfg.growth, s.top, sea,
                                        self.clastic_before, t.duration)
        if not grow_sediment(s.top, s.columns, t.begin, t.end,
                             cfg.time.sealevel_curve, cfg.growth,
                             s.wave_energy, s.turbidity):
            return self.failed(t)
        return True


def _check_growth(cfg, ndiam):
    for i, g in enumerate(cfg.growth):
        sid = REAL(g.sed_id)
        if int(sid + REAL(0.5)) < 1 or sid > ndiam:
            raise InputError(f'[[growth]] {i + 1}: sed_id ({format_g(sid)}) '
                             f'must be a sediment, 1 to {ndiam}')


def _count_active(groups):
    return sum(1 for g in groups if g.factor != 0)


def make_transport(cfg, state, log=sys.stderr) -> list[Process]:
    """The transport processes of a run, in the order they run. Raises
    InputError."""
    nx, ny = state.top.shape
    ndiam = len(state.diameters)
    _check_growth(cfg, ndiam)
    _check_channels(cfg, nx, ny, state.cellside, ndiam)
    if stream_power_on(cfg.stream_power):
        _check_stream_power(cfg.stream_power)
    if cfg.hillslope.diffusivity < 0 or cfg.hillslope.critical_slope < 0:
        raise InputError('[hillslope]: diffusivity and critical_slope must '
                         'be 0 or more')
    channels = _count_active(cfg.channels) > 0
    waves = len(cfg.waves) > 0  # also with zero factors
    out = []
    shared = None
    if channels:
        shared = ChannelShared(len(cfg.channels))
        out.append(ChannelRefill(cfg, shared, log))
    if waves:
        out.append(Waves(cfg, log))
    if cfg.wave_currents.factor != 0:
        if waves:
            out.append(WaveCurrents(cfg, log))
        else:
            print('WARNING: [wave_currents] needs [[wave]] groups: ignored',
                  file=log)
    if _count_active(cfg.dispersion) > 0:
        out.append(Dispersion(cfg, log))
    if channels:
        out.append(ChannelFlow(cfg, shared, log))
    if _count_active(cfg.sheet_flow) > 0:
        out.append(SheetFlow(cfg, log))
    if hillslope_on(cfg.hillslope):
        out.append(Hillslope(cfg, log))
    if stream_power_on(cfg.stream_power):
        out.append(StreamPower(cfg, log))
    if _count_active(cfg.growth) > 0:
        out.append(Growth(cfg, log))
    return out


__all__ = ['StepTime', 'make_transport', 'mean_sea_level']
