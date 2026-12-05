"""The interface of a process.

A simulation runs a list of processes on the model state at every time
step. A process is built from its groups of the run settings; `prepare`
checks them against the initial state, `begin_step` runs before any process
of the step and `run` changes the state.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from ..numerics import REAL


@dataclass(frozen=True)
class Step:
    index: int             # 0 for the first step
    count: int             # number of steps of the run
    begin: REAL             # ka
    end: REAL               # ka (begin + duration)
    duration: REAL          # ka
    sealevel_begin: REAL    # m
    sealevel_end: REAL      # m


class Process:
    name = ''

    def __init__(self, groups, log=sys.stderr):
        self.groups = list(groups)
        self.log = log

    @property
    def active(self) -> bool:
        """Whether the process runs"""
        return any(g.factor != 0 for g in self.groups)

    def say(self, *text):
        print(*text, sep='', file=self.log)

    def report(self):
        """Describe the groups in the log"""
        self.say(f'{self.name} groups: {len(self.groups)}')

    def prepare(self, state, cfg):
        """Check the groups against the initial state; raises InputError"""

    def begin_step(self, state, step: Step):
        """Runs at the start of each step, before any process"""

    def run(self, state, step: Step) -> bool:
        """Change the state over one step; False on failure"""
        return True

    def end_step(self, state, step: Step):
        """Runs after the surface of the step is written"""
