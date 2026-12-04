"""Readers for the files the SedArchPostPro GUI shows.

- SedArch results and SedArchPostPro outputs: text ``.grid`` and binary
  ``.gridb``, read with the parser of the 3D viewer
  (model.grid_parser.read_records)
- wells output: ``.xyz`` scattered data with ``# Field:`` header lines

A result is read into a :class:`Result`: the header keywords (TITLE,
SED_DIAMETERS, CELLSIDE, ...), maps given before the first TIME (e.g. the
averages of avgmaps), and one :class:`Step` per TIME block. Grids are numpy
arrays of shape (ny, nx), row 0 being the south row, as in the files.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import numpy as np

from ..model.grid_parser import is_gridb, read_records

Value = Union[float, str, np.ndarray, List[str]]

_KEY = re.compile(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$')


@dataclass
class Step:
    """One TIME block of a result."""
    time: float
    values: Dict[str, Value] = field(default_factory=dict)

    @property
    def maps(self) -> Dict[str, np.ndarray]:
        return {k: v for k, v in self.values.items()
                if isinstance(v, np.ndarray) and v.ndim == 2}

    @property
    def sealevel(self) -> Optional[float]:
        v = self.values.get('SEALEVEL')
        return float(v) if isinstance(v, (int, float)) else None


@dataclass
class Result:
    path: Path
    header: Dict[str, Value] = field(default_factory=dict)
    steps: List[Step] = field(default_factory=list)

    @property
    def header_maps(self) -> Dict[str, np.ndarray]:
        return {k: v for k, v in self.header.items()
                if isinstance(v, np.ndarray) and v.ndim == 2}

    @property
    def shape(self) -> Optional[Tuple[int, int]]:
        """(ny, nx) of the first map found."""
        for m in list(self.header_maps.values()) + \
                [m for s in self.steps for m in s.maps.values()]:
            return m.shape
        return None

    @property
    def num_sediments(self) -> int:
        d = self.header.get('SED_DIAMETERS')
        if isinstance(d, np.ndarray):
            return int(d.size)
        if isinstance(d, (int, float)):
            return 1
        names = {k for s in self.steps for k in s.maps}
        return sum(1 for k in names if re.fullmatch(r'SED\d+', k))

    def map_names(self) -> List[str]:
        """Names of the maps, in the order they first appear."""
        seen: Dict[str, None] = {}
        for k in self.header_maps:
            seen.setdefault(k, None)
        for s in self.steps:
            for k in s.maps:
                seen.setdefault(_surface_kind(k), None)
        return list(seen)

    def step_map(self, istep: int, name: str) -> Optional[np.ndarray]:
        """Map of a step; 'SURFACE' finds BATHYMETRY / SURFACE_<time>."""
        if istep < 0:
            return self.header_maps.get(name)
        vals = self.steps[istep].maps
        if name.startswith('SURFACE') and name not in vals:
            for k, v in vals.items():
                if _surface_kind(k) == name:
                    return v
            return None
        return vals.get(name)

    def float_header(self, key: str, default: float = 0.0) -> float:
        v = self.header.get(key)
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, np.ndarray) and v.size == 1:
            return float(v.ravel()[0])
        return default


def _surface_kind(name: str) -> str:
    """'SURFACE' for BATHYMETRY / SURFACE_<time> (and '_STDV' versions)."""
    m = re.fullmatch(r'(BATHYMETRY|SURFACE_[A-Z]?[\d.]+)(_STDV)?', name)
    if m:
        return 'SURFACE' + (m.group(2) or '')
    return name


# ---------------------------------------------------------------- text

def _numbers(text: str) -> List[float]:
    out = []
    for tok in text.split():
        try:
            out.append(float(tok))
        except ValueError:
            return []
    return out


def _value(raw) -> Value:
    """A record value of model.grid_parser.read_records as the viewer of
    the Post-Processing tab uses it: a quoted string becomes str (or a list of str),
    one line of numbers (or a one-row array) a float or a float64 vector, several lines a
    float32 grid (rows of the longest length), arrays stay arrays."""
    if isinstance(raw, np.ndarray):
        if raw.ndim == 2 and raw.shape[0] == 1:   # one line of numbers
            v = raw[0].astype(np.float64)
            return float(v[0]) if v.size == 1 else v
        return raw.astype(np.float32) if raw.ndim == 2 else raw
    s = raw.strip()
    if s.startswith('"'):
        strs = re.findall(r'"([^"]*)"', s)
        return strs[0] if len(strs) == 1 else strs
    rows = [n for n in (_numbers(ln) for ln in s.splitlines()) if n]
    if not rows:
        return s
    if len(rows) == 1:
        v = rows[0]
        return float(v[0]) if len(v) == 1 else np.array(v, dtype=np.float64)
    n = max(len(r) for r in rows)
    return np.array([r for r in rows if len(r) == n], dtype=np.float32)


# ---------------------------------------------------------------- result

def read_result(path: Union[str, Path]) -> Result:
    """Read a .grid or .gridb result (or map) file."""
    path = Path(path)
    res = Result(path)
    cur: Optional[Step] = None
    for key, raw in read_records(path):
        val = _value(raw)
        if key == 'TIME' and isinstance(val, (int, float)):
            cur = Step(float(val))
            res.steps.append(cur)
            continue
        target = res.header if cur is None else cur.values
        target[key] = val
    return res


def keywords(path: Union[str, Path]) -> List[str]:
    """Keyword names of a result, without reading values (fast scan)."""
    path = Path(path)
    if is_gridb(path):
        return list(dict.fromkeys(k for k, _ in read_records(path) if k))
    out: Dict[str, None] = {}
    with open(path, 'r', encoding='latin-1') as f:
        for line in f:
            m = _KEY.match(line)
            if m:
                out.setdefault(m.group(1), None)
    return list(out)


# ---------------------------------------------------------------- wells

@dataclass
class WellData:
    fields: List[str]
    wells: List[np.ndarray]  # one array (rows x fields) per well


def read_xyz(path: Union[str, Path]) -> WellData:
    """Read the scattered-data output of wells; wells are split where x or y
    change (or at blank lines)."""
    fields: List[str] = []
    rows: List[List[float]] = []
    breaks: List[int] = []
    with open(path, 'r', encoding='latin-1') as f:
        for line in f:
            s = line.strip()
            if s.startswith('#'):
                m = re.match(r'#\s*Field:\s*\d+\s+(\S+)', s)
                if m:
                    fields.append(m.group(1))
                continue
            if not s:
                breaks.append(len(rows))
                continue
            nums = _numbers(s)
            if nums:
                rows.append(nums)
    if not rows:
        return WellData(fields, [])
    n = max(len(r) for r in rows)
    a = np.array([r for r in rows if len(r) == n])
    if not fields or len(fields) != n:
        fields = [f'col{i + 1}' for i in range(n)]
    cut = set(b for b in breaks if 0 < b < len(a))
    for i in range(1, len(a)):
        if a[i, 0] != a[i - 1, 0] or a[i, 1] != a[i - 1, 1]:
            cut.add(i)
    edges = [0] + sorted(cut) + [len(a)]
    wells = [a[edges[i]:edges[i + 1]] for i in range(len(edges) - 1)
             if edges[i + 1] > edges[i]]
    return WellData(fields, wells)


# ---------------------------------------------------------------- geometry

def node_xy(res: Result, ny: int, nx: int) -> Tuple[np.ndarray, np.ndarray]:
    """World x, y of every node (ROTATION is clockwise; node (ix, iy) at
    XORIGIN + (ix cos r + iy sin r) CELLSIDE,
    YORIGIN + (-ix sin r + iy cos r) CELLSIDE)."""
    cs = res.float_header('CELLSIDE', 1.0)
    x0 = res.float_header('XORIGIN', 0.0)
    y0 = res.float_header('YORIGIN', 0.0)
    r = np.radians(res.float_header('ROTATION', 0.0))
    iy, ix = np.mgrid[0:ny, 0:nx].astype(float)
    x = x0 + (ix * np.cos(r) + iy * np.sin(r)) * cs
    y = y0 + (-ix * np.sin(r) + iy * np.cos(r)) * cs
    return x, y
