"""One SedArch run: read the run file, build the initial state, run the time
steps and write the result.

Each time step adds a layer on top of every sediment column, then runs the
processes (model/processes.py) in this order:
  1. waves: wave energy, then dispersion of sediment by waves
  2. dispersion: slope-driven dispersion of sediment
  3. channels: flow, erosion and deposition, then rework (the reworked
     load is put back at the start of the next step)
  4. growth: in-situ sediment growth
  5. tectonics and faults
and writes TIME, SEALEVEL, SURFACE_<time>, SED, the wave maps, TECTONICS
and FAULT_THROW.
"""

from __future__ import annotations

import os
import subprocess
import sys

from ..config import RunConfig, read_run
from ..core.grid_ops import interpolate_value
from ..errors import InputError
from ..io import grid_writer as gw
from ..io.numbers import format_g
from ..io.surface_names import surface_name
from ..numerics import REAL, HUGE
from ..processes.base import Step
from .processes import build_processes
from .state import ModelState, initial_state

# Environment variable: when set, relative paths of a run file start from
# the folder of the run file instead of the current folder
RUN_RELATIVE = 'SEDARCH_RUN_RELATIVE'


def run_folder(infile: str) -> str:
    """The folder relative paths of a run file start from ("" = current)"""
    if os.environ.get(RUN_RELATIVE):
        return os.path.realpath(os.path.dirname(infile) or '.')
    return ''


class Simulation:
    def __init__(self, infile, err=sys.stderr, step_callback=None):
        """step_callback(step, total, time, top, sealevel) is called after
        each step is written (top is a copy, (nx, ny)); returning True
        stops the run."""
        self.infile = infile
        self.err = err
        self.step_callback = step_callback
        self.cancelled = False
        self.ok = True
        self.cfg: RunConfig | None = None
        self.state: ModelState | None = None
        self.processes = []
        self.last_top = None
        self.sealevel_last = REAL(0)
        self.timelast = REAL(-HUGE)

    @property
    def output(self) -> str:
        """The result file ("" = standard output, or not started)"""
        return self.state.output if self.state is not None else ''

    def say(self, *text):
        print(*text, sep='', file=self.err)

    def run(self) -> bool:
        """Run all steps; False if the run file or initial state is wrong
        (self.ok is False if a step failed)"""
        try:
            self.setup()
        except InputError as e:
            self.say(f'ERROR: {e}')
            self.ok = False
            return False
        cfg, state = self.cfg, self.state
        count = int(REAL(cfg.time.step_count) + REAL(0.5))
        self.say('\nRunning...')
        for index in range(count):
            begin = REAL(state.time)
            end = REAL(state.time + cfg.time.step_duration)
            step = Step(index, count, begin, end, cfg.time.step_duration,
                        interpolate_value(state.sealevel_curve, begin),
                        interpolate_value(state.sealevel_curve, end))
            if not self.step(step):
                self.ok = False
                break
            if self.step_callback is not None and self.step_callback(
                    index + 1, count, float(state.time), self.last_top,
                    float(self.sealevel_last)):
                self.cancelled = True
                self.say('\nRun cancelled')
                break
        self.say()
        self.postprocess()
        return True

    # Set up

    def setup(self):
        """Read the run file, build the initial state and the processes.
        Raises InputError."""
        infile = self.infile
        if not os.path.isfile(infile):
            raise InputError(f"run file '{infile}' not found (paths start "
                             f"from '{os.getcwd()}')")
        if not infile.lower().endswith('.toml'):
            raise InputError(f"run file '{infile}' is not a .toml file "
                             '(see FILE_FORMATS.md)')
        folder = run_folder(infile)
        self.say(f"  NOTE: relative paths start from '{folder or os.getcwd()}'")
        self.cfg = cfg = read_run(infile, folder)
        self.state = state = initial_state(cfg, self.err)
        self.timelast = REAL(state.time)
        self.processes = build_processes(cfg, self.err)
        for p in self.processes:
            p.prepare(state, cfg)
        self.report()

    def report(self):
        cfg, state = self.cfg, self.state
        g = format_g
        numcols, numrows = state.top.shape
        self.say(f'Number of nodes: E_W = {numcols}, S-N = {numrows}, '
                 f'total nodes = {numrows * numcols}')
        self.say(f'Cell side: = {g(state.cellside)} m')
        self.say(f'Total grid size: = {g(REAL(numcols - 1) * state.cellside)} '
                 f'm (W-E) x {g(REAL(numrows - 1) * state.cellside)} m (S-N)')
        self.say(f'Sea-level curve entries = {len(state.sealevel_curve)}')
        for p in self.processes:
            p.report()
        count = int(REAL(cfg.time.step_count) + REAL(0.5))
        total = REAL(count) * REAL(cfg.time.step_duration)
        self.say(f'Initial time = {g(state.time)} ka')
        self.say(f'Number of steps to process = {count}')
        self.say(f'Step duration = {g(cfg.time.step_duration)} ka')
        self.say(f'Total time to simulate = {g(total)} ka')
        self.say(f'Ending time = {g(total + REAL(state.time))} ka')
        self.say('Will run the following modules:')
        for p in self.processes:
            if p.active:
                self.say(f'  {p.name}')
        for name, groups in (('sheet flow', cfg.sheet_flow),
                             ('tides', cfg.tides)):
            if any(gr.factor != 0 for gr in groups):
                self.say(f'WARNING: {name} is not implemented yet: ignored')

    # Time step

    def step(self, step: Step) -> bool:
        state = self.state
        print(f'  step = {step.index + 1} of {step.count}, time = '
              f'{format_g(step.begin)} to {format_g(step.end)} ka', end='\r',
              file=self.err)
        active = [p for p in self.processes if p.active]
        state.columns.add_empty_layer()
        for p in active:
            p.begin_step(state, step)
        for p in active:
            if not p.run(state, step):
                return False
        return self.write_step(step, active)

    def write_step(self, step: Step, active) -> bool:
        state = self.state
        out = state.output
        if not gw.write_string(out, '', ''):
            self.say(f'\nERROR: Unable to write the result file: {out}\n'
                     '       Either its folder does not exist or it cannot '
                     'be written')
            return False
        state.time = REAL(state.time + step.duration)
        if state.time <= self.timelast:
            self.say(f'\nWARNING: Reversed time step: '
                     f'{format_g(self.timelast)} to {format_g(state.time)}')
        self.timelast = state.time
        gw.write_float(out, 'TIME', state.time)
        gw.write_float(out, 'SEALEVEL', step.sealevel_end)
        gw.write_grid(out, surface_name(state.time), state.top)
        self.sealevel_last = step.sealevel_end
        if self.step_callback is not None:
            self.last_top = state.top.copy()
        for p in active:
            p.end_step(state, step)
        state.columns.write_sed(out, 'SED')
        for name, m in (('WAVE_ERG_MAP', state.wave_energy),
                        ('WAVE_ERGVX_MAP', state.wave_energy_x),
                        ('WAVE_ERGVY_MAP', state.wave_energy_y)):
            if m.size:
                gw.write_grid(out, name, m)
        if state.tectonics.size:
            gw.write_grid(out, 'TECTONICS', state.tectonics)
        if state.fault_throw is not None:
            gw.write_grid(out, 'FAULT_THROW', state.fault_throw)
        return True

    # Postprocessing

    def postprocess(self):
        command = self.cfg.postprocess if self.cfg else ''
        if not command:
            return
        curpath = os.getcwd()
        folder = self.cfg.folder
        if folder:
            os.chdir(folder)
        self.say(f"\n\nPostprocessing command '{command}'")
        self.say(f"  will be run in directory '{os.getcwd()}'")
        iret = subprocess.call(command, shell=True)
        if iret == 0:
            self.say('Postprocessing command completed')
        else:
            self.say(f'Postprocessing command failed with code {iret}')
        if folder:
            os.chdir(curpath)
