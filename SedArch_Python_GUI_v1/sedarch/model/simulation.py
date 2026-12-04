"""One SedArch run: read the input, run the time steps, write the output.

Each time step runs the processes in this order:
  1. a new layer on top of every sediment column
  2. channels: refill the channels reworked in the previous step
  3. waves: wave energy, then dispersion of sediment by waves
  4. dispersion: slope-driven dispersion of sediment
  5. channels: flow, erosion and deposition, then rework
  6. growth: in-situ sediment growth
  7. tectonics and faults
  8. output: TIME, SEALEVEL, SURFACE_<time>, SED, wave maps, TECTONICS,
     FAULT_THROW
"""

from __future__ import annotations

import os
import subprocess
import sys

import numpy as np

from ..core.column_grid import ColumnGrid
from ..core.grid_ops import FLT_MAX, interpolate_value, is_all_zero
from ..io import grid_writer as gw
from ..io.cnum import fmt_g
from ..io.grid_input import GridInput
from ..io.surface_names import surface_name
from ..processes.dispersion import disperse_by_waves, disperse_sediment
from ..processes.growth import grow_sediment
from ..processes.tectonics import update_tectonics
from .model_input import ModelInput, read_initial_state, register_keywords

F32 = np.float32


def _count_active(factor) -> int:
    return int(np.count_nonzero(np.asarray(factor) != 0))


def _g(x):
    return fmt_g(x)


class Simulation:
    def __init__(self, infile, err=sys.stderr, step_callback=None):
        """step_callback(step, total, time, top, sealevel) is called after
        each step is written (top is a copy, (nx, ny)); returning True
        stops the run."""
        self.infile = infile
        self.err = err
        self.step_callback = step_callback
        self.cancelled = False
        self.sealevel_last = F32(0)
        self.input = GridInput(infile, err=err)
        self.v = ModelInput()
        self.numlayers = 0
        self.columns = ColumnGrid()
        self.timelast = F32(0)
        self.ok = True
        self.numcycles = 0
        self.n_waves = self.n_dispersion = self.n_channels = 0
        self.n_growth = self.n_tectonics = 0
        self.do_cur_waves = False
        self.do_channel_rework = False
        self.do_faults = False
        self.wave_erg_map = np.zeros((0, 0), F32)
        self.wave_ergvx_map = np.zeros((0, 0), F32)
        self.wave_ergvy_map = np.zeros((0, 0), F32)
        self.clarity_map = np.zeros((0, 0), F32)
        self.mult = []
        self.event_time = []
        self.ipath = []
        self.load_held = []
        self.faults = None
        self.fault_throw = np.zeros((0, 0), F32)

    def run(self) -> bool:
        if not self.read_input():
            return False
        if not self.report_input():
            return False
        self.select_processes()
        self.check_channel_sources()
        err = self.err
        print('\nRunning...', file=err)
        for icycle in range(self.numcycles):
            if not self.step(icycle):
                break
            if self.step_callback is not None and self.step_callback(
                    icycle + 1, self.numcycles, float(self.v.time),
                    self.last_top, float(self.sealevel_last)):
                self.cancelled = True
                print('\nRun cancelled', file=err)
                break
        print(file=err)
        self.postprocess()
        return True

    # Set up

    def read_input(self) -> bool:
        err = self.err
        self.ok = register_keywords(self.input, self.v)
        if not self.ok:
            print(f'ERROR registering variables{self.infile}', file=err)
            return False
        self.timelast = F32(-FLT_MAX)
        self.ok, self.numlayers = read_initial_state(self.input, self.v,
                                                     self.columns, ostr=err)
        if not self.ok:
            return False
        self.ok = self.v.check_map_sizes(err)
        if not self.ok:
            return False
        self.timelast = F32(self.v.time)
        if self.v.tectonics.size:
            self.v.top += self.v.tectonics
        return True

    def report_input(self) -> bool:
        v = self.v
        err = self.err
        p = lambda *a: print(*a, sep='', file=err)  # noqa: E731
        numcols, numrows = v.top.shape
        p(f'Number of nodes: E_W = {numcols}, S-N = {numrows}, '
          f'total nodes = {numrows * numcols}')
        p(f'Cell side: = {_g(v.cellside)} m')
        p(f'Total grid size: = {_g(F32(numcols - 1) * v.cellside)} m (W-E) '
          f'x {_g(F32(numrows - 1) * v.cellside)} m (S-N)')
        p(f'Sea-level curve entries = {len(v.time_sealevel_curve)}')

        nw = len(v.wave_factor)
        p(f'WAVE groups: {nw}')
        if nw:
            p(f'    Sed. factor (for all groups) = {_g(v.wave_sed_factor)}')
        for i in range(nw):
            p(f'  Group {i + 1}')
            p(f'    Factor = {_g(v.wave_factor[i])}, number of sources = '
              f'{_ncols(v.wave_sources[i])}')

        p(f'DISPERSION groups: {len(v.disp_factor)}')
        for i in range(len(v.disp_factor)):
            p(f'  Group {i + 1}')
            p(f'    Factor = {_g(v.disp_factor[i])}, Level disp. curve '
              f'entries = {len(v.level_disp_curve[i])}')

        p(f'GROWTH groups: {len(v.growth_factor)}')
        for i in range(len(v.growth_factor)):
            p(f'  Group {i + 1}')
            sid = F32(v.growth_sed_id[i])
            if int(sid + F32(0.5)) < 1:
                p(f'  ERROR: Sediment id for group {i + 1} ({_g(sid)}) is '
                  'missing or less than 1')
                raise SystemExit(-1)
            if sid > len(v.sed_diameters):
                p(f'  ERROR: Sediment id for group {i + 1} ({_g(sid)})\n'
                  '         is larger than the number of sediment '
                  f'diameters ({len(v.sed_diameters)})')
                raise SystemExit(-1)
            p(f'    Factor = {_g(v.growth_factor[i])}, Sed ID = {_g(sid)}\n'
              '    Time   growth curve entries = '
              f'{len(v.time_growth_curve[i])}\n'
              '    Level  growth curve entries = '
              f'{len(v.level_growth_curve[i])}\n'
              '    Energy growth curve entries = '
              f'{len(v.erg_growth_curve[i])}')

        p(f'CHANNELS groups: {len(v.channel_factor)}')
        for i in range(len(v.channel_factor)):
            src = v.channel_sources[i]
            p(f'  Group {i + 1}')
            p(f'    Factor = {_g(v.channel_factor[i])}, rework factor = '
              f'{_g(v.channel_rework_factor[i])}, event period [ka] = '
              f'{_g(v.channel_event_period[i])}, event duration [s] = '
              f'{_g(v.channel_event_duration[i])}, number of sources = '
              f'{_ncols(src)}')
            nr = _nrows(src)
            for j in range(nr):
                if nr < 4:
                    p(f'  ERROR: Number of channel input parameters in group '
                      f'{i + 1}, source {j} ({_ncols(src)})\n'
                      '          incorrect: line must contain: X, Y, flow, '
                      'sed1,... sedn')
                    raise SystemExit(-1)
                if nr - 3 != len(v.sed_diameters):
                    p('  ERROR: Number of channel input sediments in group '
                      f'{i + 1}, source {j} ({nr - 3})\n'
                      '         does not equal number of sediment diameters '
                      f'({len(v.sed_diameters)})')
                    raise SystemExit(-1)

        p(f'TECTONICS groups: {len(v.tect_factor)}')
        if len(v.tect_factor) > 0 and not v.tectonics.size and \
                self.numlayers > 1:
            p('ERROR: Attempting to run tectonics on previous stage with no '
              'tectonics\n'
              '       Re run previous stage with TECT_FACTOR = 0\n'
              '       or add tectonics to previous stage')
            raise SystemExit(-1)
        for i in range(len(v.tect_factor)):
            p(f'  Group {i + 1}')
            p(f'    Factor = {_g(v.tect_factor[i])}')
            if len(v.time_tect_curve):
                p(f'    Time tect curve entries = {len(v.time_tect_curve[i])}')
            if v.tect_map.size:
                p(f'    Time tect map entries = {v.tect_map.shape[2]}')

        from ..processes.faults import FaultSet
        self.faults = FaultSet()
        nx, ny = v.top.shape
        if not self.faults.build(v, nx, ny, err):
            return False
        p(f'FAULT groups: {self.faults.size()}')
        self.faults.print(err)
        self.do_faults = self.faults.active()
        if self.do_faults and not v.tectonics.size and self.numlayers > 1:
            p('ERROR: Attempting to run faults on previous stage with no '
              'tectonics\n'
              '       Re run previous stage with TECT_FACTOR = 0\n'
              '       or add tectonics to previous stage')
            raise SystemExit(-1)
        return True

    def select_processes(self):
        v = self.v
        err = self.err
        p = lambda *a: print(*a, sep='', file=err)  # noqa: E731
        self.numcycles = int(F32(v.step_count) + F32(0.5))
        p(f'Initial time = {_g(v.time)} ka')
        p(f'Number of steps to process = {self.numcycles}')
        p(f'Step duration = {_g(v.step_duration)} ka')
        total = F32(self.numcycles) * F32(v.step_duration)
        p(f'Total time to simulate = {_g(total)} ka')
        p(f'Ending time = {_g(total + F32(v.time))} ka')

        self.n_dispersion = _count_active(v.disp_factor)
        self.n_growth = _count_active(v.growth_factor)
        self.n_channels = _count_active(v.channel_factor)
        self.do_channel_rework = (self.n_channels > 0 and
                                  len(v.channel_rework_factor) > 0 and
                                  not is_all_zero(v.channel_rework_factor))
        self.n_waves = len(v.wave_factor)
        self.do_cur_waves = (self.n_waves > 0 and
                             len(v.wave_cur_factor) > 0 and
                             not is_all_zero(v.wave_cur_factor))
        self.n_tectonics = _count_active(v.tect_factor)

        p('Will run the following modules:')
        if self.n_waves > 0:
            p('  WAVES')
            if self.do_cur_waves:
                p('    WAVE CURRENTS (not implemented yet: ignored)')
        if self.n_dispersion > 0:
            p('  DISPERSION')
        if self.n_channels > 0:
            p('  CHANNELS')
            if self.do_channel_rework:
                p('    CHANNEL REWORK')
        if self.n_growth > 0:
            p('  GROWTH')
        if self.n_tectonics > 0:
            p('  TECTONICS')
        if self.do_faults:
            p('  FAULTS')
        if _count_active(v.sflow_factor) > 0:
            p('WARNING: SHEET FLOW (SFLOW_*) is not implemented yet: ignored')
        if _count_active(v.tide_factor) > 0:
            p('WARNING: TIDES (TIDE_*) are not implemented yet: ignored')

        n = len(v.channel_factor)
        self.mult = [1] * n
        self.event_time = [F32(0)] * n

    def check_channel_sources(self):
        v = self.v
        numcols, numrows = v.top.shape
        for g in range(len(v.channel_factor)):
            if (v.channel_event_period[g] <= 0) != \
                    (v.channel_event_duration[g] <= 0):
                print(f'ERROR: CHANNELS group {g + 1}:\n'
                      '  CHANNEL_EVENT_PERIOD and CHANNEL_EVENT DURATION\n'
                      '  must both be given and greater than 0 '
                      '(for unsteady flow),\n'
                      '  or both absent or 0 (for steady flow)',
                      file=self.err)
                raise SystemExit(-1)
            src = v.channel_sources[g]
            for isrc in range(_ncols(src)):
                xpos = F32(src[0, isrc])
                ypos = F32(src[1, isrc])
                if (xpos < 0 or ypos < 0 or
                        xpos / v.cellside >= numcols - 1 or
                        ypos / v.cellside >= numrows - 1):
                    print(f'ERROR: CHANNELS group {g + 1}:\n  Source '
                          f'{isrc + 1}: {_g(xpos)}, {_g(ypos)}\n'
                          '  is out of bounds\n', file=self.err)
                    raise SystemExit(-1)

    # Time step

    def _do_tect(self):
        return (self.n_tectonics > 0 or len(self.v.tect_factor) > 0 or
                self.do_faults)

    def step(self, icycle) -> bool:
        v = self.v
        print(f'  cycle = {icycle + 1} of {self.numcycles}, time = '
              f'{_g(v.time)} to {_g(v.time + v.step_duration)} ka', end='\r',
              file=self.err)
        timebeg = F32(v.time)
        timeend = F32(v.time + v.step_duration)
        sealev_start = interpolate_value(v.time_sealevel_curve, timebeg)
        sealev_end = interpolate_value(v.time_sealevel_curve, timeend)

        self.columns.add_empty_layer()

        if self.n_channels > 0:
            self.refill_reworked_channels(timebeg, timeend, sealev_start,
                                          sealev_end)
        if self.n_waves > 0 and not self.run_waves(icycle):
            return False
        if self.n_dispersion > 0:
            self.run_dispersion()
        if self.n_channels > 0 and not self.run_channels(
                icycle, timebeg, timeend, sealev_start, sealev_end):
            return False
        if self.n_growth > 0 and not self.run_growth(icycle):
            return False
        if self._do_tect() and not self.run_tectonics(icycle):
            return False
        return self.write_step(sealev_end)

    def refill_reworked_channels(self, timebeg, timeend, sealev_start,
                                 sealev_end):
        from ..processes import channels
        v = self.v
        if self.ipath and self.load_held:
            channels.refill_channels(
                v.top, self.columns, v.cellside, timebeg, timeend,
                sealev_start, sealev_end, v.channel_rework_factor,
                v.channel_event_period, v.channel_event_duration, self.mult,
                v.channel_sources, v.time_channel_curve, self.ipath,
                self.load_held)
        if not self.ipath or not self.load_held:
            n = len(v.channel_factor)
            self.ipath = [[] for _ in range(n)]
            self.load_held = [[] for _ in range(n)]

    def run_waves(self, icycle) -> bool:
        from ..processes.waves import simulate_waves
        v = self.v
        nx, ny = v.top.shape
        if not self.wave_erg_map.size:
            self.wave_erg_map = np.zeros((nx, ny), F32)
            if not v.wave_erg_map_read.size:
                self.ok = gw.write_grid(v.outfile, 'WAVE_ERG_MAP',
                                        self.wave_erg_map)
        else:
            self.wave_erg_map.fill(0)
        if not self.wave_ergvx_map.size or not self.wave_ergvy_map.size:
            self.wave_ergvx_map = np.zeros((nx, ny), F32)
            self.wave_ergvy_map = np.zeros((nx, ny), F32)
            if not v.wave_ergvx_map_read.size:
                self.ok = gw.write_grid(v.outfile, 'WAVE_ERGVX_MAP',
                                        self.wave_ergvx_map)
            if not v.wave_ergvy_map_read.size:
                self.ok = gw.write_grid(v.outfile, 'WAVE_ERGVY_MAP',
                                        self.wave_ergvy_map)
        else:
            self.wave_ergvx_map.fill(0)
            self.wave_ergvy_map.fill(0)
        tend = F32(v.time + v.step_duration)
        self.ok = simulate_waves(
            v.top, self.columns, v.cellside, v.time, tend,
            v.time_sealevel_curve, v.wave_factor, v.wave_sources,
            v.time_wave_curve, self.wave_erg_map, self.wave_ergvx_map,
            self.wave_ergvy_map, self.err)
        if not self.ok:
            print(f'\nWAVE failed in cycle {icycle + 1}', file=self.err)
            return False
        wave_disp_map = self.wave_erg_map * F32(0.01)
        self.ok = disperse_by_waves(v.top, self.columns, v.cellside, v.time,
                                    tend, v.time_sealevel_curve,
                                    v.wave_sed_factor, wave_disp_map)
        if not self.ok:
            print(f'\nWAVE DISPERSION failed in cycle {icycle + 1}',
                  file=self.err)
            return False
        return True

    def run_dispersion(self):
        v = self.v
        self.ok = disperse_sediment(
            v.top, self.columns, v.cellside, v.time,
            F32(v.time + v.step_duration), v.time_sealevel_curve,
            v.disp_factor, v.level_disp_curve, v.time_disp_curve, v.disp_map,
            self.err)

    def run_channels(self, icycle, timebeg, timeend, sealev_start,
                     sealev_end) -> bool:
        from ..processes import channels
        v = self.v
        for g in range(len(v.channel_factor)):
            per = F32(v.channel_event_period[g])
            if per <= 0 or v.channel_event_duration[g] <= 0:
                continue
            num0 = int(self.event_time[g] / per)
            self.event_time[g] = F32(self.event_time[g] + v.step_duration)
            num1 = int(self.event_time[g] / per)
            self.mult[g] = num1 - num0
        self.ok = channels.simulate_channels(
            v.top, self.columns, v.cellside, v.time,
            F32(v.time + v.step_duration), v.time_sealevel_curve,
            v.channel_factor, v.channel_rework_factor,
            v.channel_event_period, v.channel_event_duration, self.mult,
            v.channel_sources, v.time_channel_curve, self.ipath,
            self.load_held)
        if not self.ok:
            print(f'\nCHANNELS failed in cycle {icycle + 1}', file=self.err)
            return False
        channels.rework_channels(
            v.top, self.columns, v.cellside, timebeg, timeend, sealev_start,
            sealev_end, v.channel_factor, v.channel_rework_factor,
            v.channel_event_period, v.channel_event_duration, self.mult,
            v.channel_sources, v.time_channel_curve, self.ipath,
            self.load_held)
        return True

    def run_growth(self, icycle) -> bool:
        v = self.v
        self.ok = grow_sediment(
            v.top, self.columns, v.time, F32(v.time + v.step_duration),
            v.time_sealevel_curve, v.growth_factor, v.growth_sed_id,
            v.level_growth_curve, v.growth_map, v.time_growth_curve,
            v.erg_growth_curve, self.wave_erg_map, v.clarity_growth_curve,
            self.clarity_map, self.err)
        if not self.ok:
            print(f'\nGROWTH failed in cycle {icycle + 1}', file=self.err)
            return False
        return True

    def run_tectonics(self, icycle) -> bool:
        v = self.v
        if not v.tectonics.size:
            v.tectonics = np.zeros(v.top.shape, F32)
            self.ok = gw.write_grid(v.outfile, 'TECTONICS', v.tectonics)
            if self.do_faults:
                self.ok = gw.write_grid(v.outfile, 'FAULT_THROW',
                                        v.tectonics)
        v.top -= v.tectonics
        tend = F32(v.time + v.step_duration)
        self.ok = update_tectonics(v.tectonics, v.time, tend, v.tect_factor,
                                   v.tect_map, v.time_tect_curve)
        if not self.ok:
            print(f'\nTECTONICS failed in cycle {icycle + 1}', file=self.err)
            return False
        if self.do_faults:
            self.ok, self.fault_throw = self.faults.add_displacement(
                v.tectonics, v.time, tend, self.fault_throw)
            if not self.ok:
                print(f'\nFAULTS failed in cycle {icycle + 1}', file=self.err)
                return False
        return True

    def write_step(self, sealev_end) -> bool:
        v = self.v
        out = v.outfile
        self.ok = gw.write_string(out, '', '')
        if not self.ok:
            print(f'\nERROR: Unable to write output file: {out}\n'
                  '       Either the output directory does not exist\n'
                  '       or it has insufficient writing permissions',
                  file=self.err)
            return False
        v.time = F32(v.time + v.step_duration)
        if v.time <= self.timelast:
            print(f'\nWARNING: Reversed time step: {_g(self.timelast)} to '
                  f'{_g(v.time)}', file=self.err)
        self.ok = gw.write_float(out, 'TIME', v.time)
        self.timelast = v.time
        self.ok = gw.write_float(out, 'SEALEVEL', sealev_end)
        self.ok = gw.write_grid(out, surface_name(v.time), v.top)
        self.sealevel_last = sealev_end
        if self.step_callback is not None:
            self.last_top = v.top.copy()
        if self._do_tect():
            v.top += v.tectonics
        self.ok = self.columns.write_sed(out, 'SED')
        if self.wave_erg_map.size:
            self.ok = gw.write_grid(out, 'WAVE_ERG_MAP', self.wave_erg_map)
        if self.wave_ergvx_map.size:
            self.ok = gw.write_grid(out, 'WAVE_ERGVX_MAP',
                                    self.wave_ergvx_map)
        if self.wave_ergvy_map.size:
            self.ok = gw.write_grid(out, 'WAVE_ERGVY_MAP',
                                    self.wave_ergvy_map)
        if v.tectonics.size:
            self.ok = gw.write_grid(out, 'TECTONICS', v.tectonics)
        if self.do_faults:
            self.ok = gw.write_grid(out, 'FAULT_THROW', self.fault_throw)
        return True

    # Postprocessing

    def postprocess(self):
        v = self.v
        if not v.postprocess:
            return
        curpath = os.getcwd()
        parent = self.input.parent_string()
        if parent:
            os.chdir(parent)
        print(f"\n\nPostprocessing command '{v.postprocess}'", file=self.err)
        print(f"  will be run in directory '{os.getcwd()}'", file=self.err)
        iret = subprocess.call(v.postprocess, shell=True)
        if iret == 0:
            print('Postprocessing command completed', file=self.err)
        else:
            print(f'Postprocessing command failed with code {iret}',
                  file=self.err)
        if parent:
            os.chdir(curpath)


def _ncols(m):
    m = np.asarray(m)
    return m.shape[1] if m.ndim == 2 else 0


def _nrows(m):
    m = np.asarray(m)
    return m.shape[0] if m.ndim == 2 else 0
