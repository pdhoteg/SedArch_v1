"""The processes of a simulation, in the order they run in a time step.

Each process holds its groups of the run settings and what it keeps from
one step to the next; the numerical work is in sedarch.processes.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field

import numpy as np

from ..errors import InputError
from ..io import grid_writer as gw
from ..io.numbers import format_g
from ..numerics import REAL
from ..processes import channels as channel_flow
from ..processes.base import Process, Step
from ..processes.dispersion import disperse_by_waves, disperse_sediment
from ..processes.faults import FaultSet
from ..processes.growth import grow_sediment
from ..processes.tectonics import update_tectonics
from ..processes.waves import simulate_waves


def _ncols(m):
    m = np.asarray(m)
    return m.shape[1] if m.ndim == 2 else 0


def _nrows(m):
    m = np.asarray(m)
    return m.shape[0] if m.ndim == 2 else 0


class Waves(Process):
    """Wave energy, then dispersion of sediment by the waves"""
    name = 'WAVE'

    def __init__(self, groups, sed_factor, current_factor, log=sys.stderr):
        super().__init__(groups, log)
        self.sed_factor = REAL(sed_factor)
        self.currents = bool(np.any(np.asarray(current_factor) != 0))

    @property
    def active(self) -> bool:
        return bool(self.groups)

    def report(self):
        super().report()
        if self.groups:
            self.say(f'    Sed. factor (for all groups) = '
                     f'{format_g(self.sed_factor)}')
        for i, g in enumerate(self.groups):
            self.say(f'  Group {i + 1}')
            self.say(f'    Factor = {format_g(g.factor)}, number of sources '
                     f'= {_ncols(g.sources)}')
        if self.currents:
            self.say('WARNING: wave currents are not implemented yet: '
                     'ignored')

    def run(self, state, step: Step) -> bool:
        nx, ny = state.top.shape
        # The first step writes empty maps for the initial state
        if not state.wave_energy.size:
            state.wave_energy = np.zeros((nx, ny), REAL)
            if 'WAVE_ERG_MAP' not in state.initial_wave_maps:
                gw.write_grid(state.output, 'WAVE_ERG_MAP',
                              state.wave_energy)
        else:
            state.wave_energy.fill(0)
        if not state.wave_energy_x.size or not state.wave_energy_y.size:
            state.wave_energy_x = np.zeros((nx, ny), REAL)
            state.wave_energy_y = np.zeros((nx, ny), REAL)
            for name, m in (('WAVE_ERGVX_MAP', state.wave_energy_x),
                            ('WAVE_ERGVY_MAP', state.wave_energy_y)):
                if name not in state.initial_wave_maps:
                    gw.write_grid(state.output, name, m)
        else:
            state.wave_energy_x.fill(0)
            state.wave_energy_y.fill(0)
        if not simulate_waves(state.top, state.cellside, step.begin, step.end,
                              state.sealevel_curve, self.groups,
                              state.wave_energy, state.wave_energy_x,
                              state.wave_energy_y, self.log):
            self.say(f'\nWAVE failed in step {step.index + 1}')
            return False
        disperse_by_waves(state.top, state.columns, state.cellside,
                          step.begin, step.end, state.sealevel_curve,
                          self.sed_factor, state.wave_energy * REAL(0.01))
        return True


class Dispersion(Process):
    """Slope-driven dispersion of sediment"""
    name = 'DISPERSION'

    def report(self):
        super().report()
        for i, g in enumerate(self.groups):
            self.say(f'  Group {i + 1}')
            self.say(f'    Factor = {format_g(g.factor)}, Level disp. curve '
                     f'entries = {len(g.level_curve)}')

    def run(self, state, step: Step) -> bool:
        disperse_sediment(state.top, state.columns, state.cellside,
                          step.begin, step.end, state.sealevel_curve,
                          self.groups)
        return True


@dataclass
class ChannelRun:
    """What a channel group keeps from one step to the next"""
    events: int = 1              # flow events in this step
    event_time: REAL = REAL(0)     # ka since the first step
    paths: list = field(default_factory=list)   # node paths of the channels
    loads: list = field(default_factory=list)   # load taken up by rework


class Channels(Process):
    """Channel flow, erosion and deposition, then rework of the channels.
    The load reworked in a step is put back at the start of the next."""
    name = 'CHANNELS'

    def __init__(self, groups, log=sys.stderr):
        super().__init__(groups, log)
        self.runs = [ChannelRun() for _ in self.groups]
        self.refill = False

    @property
    def rework(self) -> bool:
        return any(g.rework_factor != 0 for g in self.groups)

    def report(self):
        super().report()
        for i, g in enumerate(self.groups):
            self.say(f'  Group {i + 1}')
            self.say(f'    Factor = {format_g(g.factor)}, rework factor = '
                     f'{format_g(g.rework_factor)}, event period [ka] = '
                     f'{format_g(g.event_period)}, event duration [s] = '
                     f'{format_g(g.event_duration)}, number of sources = '
                     f'{_ncols(g.sources)}')

    def prepare(self, state, cfg):
        numcols, numrows = state.top.shape
        ndiam = len(state.diameters)
        for i, g in enumerate(self.groups):
            gid = f'channel group {i + 1}'
            if (g.event_period <= 0) != (g.event_duration <= 0):
                raise InputError(
                    f'{gid}: event_period and event_duration must both be '
                    'greater than 0 (unsteady flow) or both absent or 0 '
                    '(steady flow)')
            nvalues = _nrows(g.sources)
            if nvalues and nvalues < 4:
                raise InputError(f'{gid}: each source needs X, Y, flow and a '
                                 'rate for each sediment')
            if nvalues and nvalues - 3 != ndiam:
                raise InputError(f'{gid}: the sources have {nvalues - 3} '
                                 f'sediment rates for {ndiam} sediments')
            for isrc in range(_ncols(g.sources)):
                x = REAL(g.sources[0, isrc])
                y = REAL(g.sources[1, isrc])
                if (x < 0 or y < 0 or x / state.cellside >= numcols - 1 or
                        y / state.cellside >= numrows - 1):
                    raise InputError(f'{gid}: source {isrc + 1} '
                                     f'({format_g(x)}, {format_g(y)}) is '
                                     'outside the grid')

    def begin_step(self, state, step: Step):
        if self.refill:
            channel_flow.refill_channels(
                state.top, state.columns, state.cellside, step.begin,
                step.end, step.sealevel_begin, step.sealevel_end,
                self.groups, self.runs)
        self.refill = True

    def run(self, state, step: Step) -> bool:
        for g, r in zip(self.groups, self.runs):
            per = REAL(g.event_period)
            if per <= 0 or g.event_duration <= 0:
                continue
            num0 = int(r.event_time / per)
            r.event_time = REAL(r.event_time + step.duration)
            r.events = int(r.event_time / per) - num0
        if not channel_flow.simulate_channels(
                state.top, state.columns, state.cellside, step.begin,
                step.end, state.sealevel_curve, self.groups, self.runs,
                self.log):
            self.say(f'\nCHANNELS failed in step {step.index + 1}')
            return False
        channel_flow.rework_channels(
            state.top, state.columns, state.cellside, step.begin, step.end,
            step.sealevel_begin, step.sealevel_end, self.groups, self.runs)
        return True


class Growth(Process):
    """In-situ growth of sediment"""
    name = 'GROWTH'

    def report(self):
        super().report()
        for i, g in enumerate(self.groups):
            self.say(f'  Group {i + 1}')
            self.say(f'    Factor = {format_g(g.factor)}, Sed ID = '
                     f'{format_g(g.sed_id)}\n'
                     f'    Time   growth curve entries = {len(g.time_curve)}\n'
                     f'    Level  growth curve entries = {len(g.level_curve)}\n'
                     '    Energy growth curve entries = '
                     f'{len(g.energy_curve)}')

    def prepare(self, state, cfg):
        for i, g in enumerate(self.groups):
            sid = REAL(g.sed_id)
            if int(sid + REAL(0.5)) < 1:
                raise InputError(f'growth group {i + 1}: sed_id '
                                 f'({format_g(sid)}) is missing or less '
                                 'than 1')
            if sid > len(state.diameters):
                raise InputError(f'growth group {i + 1}: sed_id '
                                 f'({format_g(sid)}) is larger than the '
                                 'number of sediments '
                                 f'({len(state.diameters)})')

    def run(self, state, step: Step) -> bool:
        grow_sediment(state.top, state.columns, step.begin, step.end,
                      state.sealevel_curve, self.groups, state.wave_energy)
        return True


class Tectonics(Process):
    """Vertical tectonics, then fault displacement. The surface is lowered
    by the uplift while the step runs and raised back once written."""
    name = 'TECTONICS'

    def __init__(self, groups, fault_groups, log=sys.stderr):
        super().__init__(groups, log)
        self.fault_groups = list(fault_groups)
        self.faults = FaultSet()

    @property
    def active(self) -> bool:
        return bool(self.groups) or self.faults.active()

    def report(self):
        super().report()
        for i, g in enumerate(self.groups):
            self.say(f'  Group {i + 1}')
            self.say(f'    Factor = {format_g(g.factor)}')
            if len(g.time_curve):
                self.say(f'    Time tect curve entries = {len(g.time_curve)}')
        self.say(f'FAULT groups: {self.faults.size()}')
        self.faults.print(self.log)

    def prepare(self, state, cfg):
        nx, ny = state.top.shape
        if not self.faults.build(self.fault_groups, nx, ny, state.cellside,
                                 self.log):
            raise InputError('invalid fault group')
        what = None
        if self.groups:
            what = 'tectonics'
        elif self.faults.active():
            what = 'faults'
        if what and state.continued and not state.tectonics.size:
            raise InputError(
                f'{what} on a result without tectonics: run the earlier '
                'stage again with a [tectonics] group of factor 0')

    def run(self, state, step: Step) -> bool:
        faults = self.faults.active()
        if not state.tectonics.size:
            state.tectonics = np.zeros(state.top.shape, REAL)
            gw.write_grid(state.output, 'TECTONICS', state.tectonics)
            if faults:
                gw.write_grid(state.output, 'FAULT_THROW', state.tectonics)
        state.top -= state.tectonics
        update_tectonics(state.tectonics, step.begin, step.end, self.groups)
        if faults:
            ok, state.fault_throw = self.faults.add_displacement(
                state.tectonics, step.begin, step.end, state.fault_throw)
            if not ok:
                self.say(f'\nFAULTS failed in step {step.index + 1}')
                return False
        return True

    def end_step(self, state, step: Step):
        state.top += state.tectonics


def build_processes(cfg, log=sys.stderr) -> list[Process]:
    """The processes of a run, in the order they run in a step"""
    return [
        Waves(cfg.waves, cfg.wave_sed_factor, cfg.wave_current_factor, log),
        Dispersion(cfg.dispersion, log),
        Channels(cfg.channels, log),
        Growth(cfg.growth, log),
        Tectonics(cfg.tectonics, cfg.faults, log),
    ]
