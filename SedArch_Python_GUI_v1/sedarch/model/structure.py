"""Structure: vertical tectonics, faults (with lateral motion of the
columns), thermal subsidence and flexure.

The structure changes the TECTONICS map, which the surface includes. By
default it runs once at the end of each step ([structure] order "end",
one sub-step); otherwise each step is divided into sub-steps and the
structure moves at the start or the end of each.
"""

from __future__ import annotations

import sys

import numpy as np

from ..core.grid_ops import interpolate_value
from ..errors import InputError
from ..io import grid_writer as gw
from ..io.numbers import format_g
from ..numerics import REAL
from ..processes.faults import FaultSet
from ..processes.isostasy import (Flexure, ThermalSubsidence, flexure_on,
                                  thermal_on)
from ..processes.tectonics import update_tectonics


def _empty():
    return np.zeros((0, 0), REAL)


class Structure:
    def __init__(self):
        self.cfg = None
        self.faults = FaultSet()
        self.tect_on = self.faults_on = self.lateral_on = False
        self.flexure_on = self.thermal_on = False
        self.first_ = False
        self.substeps_ = 1
        self.flexure = None
        self.thermal = None
        self.step_throw = _empty()
        self.flex_before = _empty()
        self.thermal_before = _empty()
        self.flex = _empty()
        self.flex_top0 = _empty()
        self.flex_water0 = _empty()
        self.flex_tect0 = _empty()
        self.thermal_subs = _empty()

    def setup(self, cfg, state, continued, log=sys.stderr):
        """Raises InputError"""
        self.cfg = cfg
        nx, ny = state.top.shape
        self.tect_on = len(cfg.tectonics) > 0
        if self.tect_on:
            print(f'Tectonics: {len(cfg.tectonics)} group(s)', file=log)
            for i, g in enumerate(cfg.tectonics):
                text = f'  group {i + 1}: factor {format_g(g.factor)}'
                if len(g.time_curve):
                    text += f', {len(g.time_curve)} time curve point(s)'
                print(text, file=log)
        if not self.faults.build(cfg.faults, nx, ny, state.cellside, log):
            raise InputError('invalid [[fault]]')
        if self.faults.size() > 0:
            print(f'Faults: {self.faults.size()}', file=log)
            self.faults.print(log)
        self.faults_on = self.faults.active()
        self.lateral_on = self.faults_on and self.faults.lateral()
        order = cfg.structure.order
        nsub = REAL(cfg.structure.substeps)
        if order not in (0, 1) or nsub < 1 or nsub != np.floor(nsub):
            raise InputError('[structure]: order must be "end" or "start" '
                             'and substeps a whole number of 1 or more')
        self.first_ = order == 1
        self.substeps_ = int(nsub)
        if self.split():
            print(f'Structure: at the {"start" if self.first_ else "end"} '
                  f'of each step, {self.substeps_} sub-step'
                  f'{"s" if self.substeps_ > 1 else ""} per step', file=log)
        f = cfg.flexure
        self.flexure_on = flexure_on(f)
        self.thermal_on = thermal_on(cfg.thermal)
        if self.flexure_on:
            self.flexure = Flexure(f, state.cellside, nx, ny, log)
        if self.thermal_on:
            self.thermal = ThermalSubsidence(
                cfg.thermal, self.flexure_on, f.mantle_density,
                f.water_density, nx, ny, log)
        if self.on() and not state.tectonics.size and continued:
            raise InputError(
                'tectonics, faults, flexure and thermal subsidence need the '
                'TECTONICS map of the result continued from; run that stage '
                'with a [[tectonics]] group (factor = 0 will do)')

        def carried(g, on):
            if g is not None and g.shape == state.top.shape:
                return np.array(g, REAL)
            return np.zeros(state.top.shape, REAL) if on else _empty()

        self.flex_before = carried(state.carried_flexure, self.flexure_on)
        self.thermal_before = carried(state.carried_thermal,
                                      self.thermal_on)
        top, tect = state.top, state.tectonics
        if self.flexure_on:
            self.flex = np.zeros(top.shape, REAL)
            self.flex_top0 = top.copy() if not tect.size else top - tect
            sea0 = interpolate_value(cfg.time.sealevel_curve, state.time)
            self.flex_water0 = np.clip(REAL(sea0) - top, REAL(0),
                                       np.finfo(REAL).max).astype(REAL)
            self.flex_tect0 = np.zeros(top.shape, REAL) if not tect.size \
                else tect.copy()
        if self.thermal_on:
            self.thermal_subs = np.zeros(top.shape, REAL)

    def on(self) -> bool:
        return self.tect_on or self.faults_on or self.flexure_on or \
            self.thermal_on

    def split(self) -> bool:
        return self.first_ or self.substeps_ > 1

    def first(self) -> bool:
        return self.first_

    def substeps(self) -> int:
        return self.substeps_

    def lateral(self) -> bool:
        return self.lateral_on

    def begin_step(self):
        self.step_throw = _empty()

    def parts(self):
        names = []
        if self.tect_on:
            names.append('tectonics')
        if self.faults_on:
            names.append('faults, with lateral motion' if self.lateral_on
                         else 'faults')
        if self.thermal_on:
            names.append('thermal subsidence')
        if self.flexure_on:
            names.append('flexure')
        return names

    def run(self, t, s, log, move) -> bool:
        """Move the structure over the (sub-)step t: the surface s.top is
        left without the tectonics. move(src, told) moves the columns"""
        cfg = self.cfg
        out = s.output
        if not s.tectonics.size:  # first step: written as initial state
            s.tectonics = np.zeros(s.top.shape, REAL)
            gw.write_grid(out, 'TECTONICS', s.tectonics)
            if self.faults_on:
                gw.write_grid(out, 'FAULT_THROW', s.tectonics)
            if self.flex_before.size:
                gw.write_grid(out, 'FLEX_DEFLECTION', self.flex_before)
            if self.thermal_before.size:
                gw.write_grid(out, 'THERMAL_SUBS', self.thermal_before)
        s.top -= s.tectonics
        told = s.tectonics.copy() if self.lateral_on else _empty()
        update_tectonics(s.tectonics, t.begin, t.end, cfg.tectonics)
        if self.faults_on:
            ok, thr = self.faults.add_displacement(s.tectonics, t.begin,
                                                   t.end, log)
            if not ok:
                print(f'\nERROR: faults failed in step {t.step + 1}',
                      file=log)
                return False
            self.step_throw = thr if not self.step_throw.size else \
                self.step_throw + thr
            if self.lateral_on:
                moved, src = self.faults.lateral_sources()
                move(src if moved else np.zeros(0, np.int64), told)
        if self.thermal_on:
            dz = self.thermal.step(t.begin, t.end)
            s.tectonics -= dz
            self.thermal_subs += dz
        if self.flexure_on:
            fl = self.flexure
            sea = REAL(interpolate_value(cfg.time.sealevel_curve, t.end))
            depth = np.clip(sea - (s.top + s.tectonics), REAL(0),
                            np.finfo(REAL).max).astype(REAL)
            if cfg.flexure.tect_density > 0:
                dt = s.tectonics + self.flex - self.flex_tect0
                if self.thermal_on:
                    dt += self.thermal_subs
                w = fl.solve(fl.load(s.top - self.flex_top0,
                                     depth - self.flex_water0, dt))
            else:
                w = fl.solve(fl.load(s.top - self.flex_top0,
                                     depth - self.flex_water0))
            s.tectonics -= w - self.flex
            self.flex = w
        return True

    def write_maps(self, out):
        if self.faults_on:
            gw.write_grid(out, 'FAULT_THROW', self.step_throw)
        if self.flex_before.size:
            gw.write_grid(out, 'FLEX_DEFLECTION',
                          self.flex_before + self.flex if self.flexure_on
                          else self.flex_before)
        if self.thermal_before.size:
            gw.write_grid(out, 'THERMAL_SUBS',
                          self.thermal_before + self.thermal_subs
                          if self.thermal_on else self.thermal_before)
