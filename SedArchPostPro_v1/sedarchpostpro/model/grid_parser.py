"""
grid_parser.py  –  Reader of SedArch files for SedArchPostPro.

Files read (chosen by the extension):

  .grid    SedArch result (text) or one map (bathymetry, fractions, ...)
  .gridb   SedArch result or map, binary
  .toml    SedArch run file: the initial state of the run (bathymetry,
           base fractions, start time and sea level); with continue_from,
           the last state of the result it continues
  .hdf5    HDF5 model results or grids: see hdf5_model.py
  others   surfaces of other programs (X Y Z, IRAP, Surfer, ESRI, ZMAP+):
           see surface_import.py

Any other keyword file (unknown keyword format) is read with a keyword map (see keyword_map.py):
when the usual keywords do not find its surfaces, parse() raises
NeedKeywords with the keywords of the file, so that the user can say which
is which and the file is read again with that map.

Keyword text (.grid):
──────────────────────────────────────────────────────────────────
TITLE = "..."
SED_DIAMETERS =  d1 d2 d3 d4
CELLSIDE = 100

TIME = 0
SEALEVEL = 150
BATHYMETRY =          ← first surface
 <ny rows × nx columns of floats, south row first>
SED1 =
 <ny × nx floats>
SED2 = ...

TIME = 3              ← next time step
SURFACE_P3 =          ← surface at the end of the step (SURFACE_<time>)
...
──────────────────────────────────────────────────────────────────
A `!` starts a comment. Grid dimensions (nx, ny) are taken from the data.

Binary .gridb (little-endian): "SEDGRIDB", uint32 version 1, then records
of uint8 kind, uint16 keyword length, keyword, data:
  0 blank, 1 float32, 2 vector (uint32 n, n float32), 3 grid (uint32 nx,
  ny, ny rows of nx float32), 4 grids (uint8, uint32 nx ny nz, data),
  5 raw data (uint32 nw, nw times nx ny nz + data), 6 curve (uint32 n,
  n pairs), 7 string (uint32 length, bytes), 8 strings (uint8, uint32 n,
  n strings), 9 rows of numbers (uint32 lines, each uint32 n + n float32),
  10 text line (uint32 length, bytes).
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

import numpy as np

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    try:
        import tomli as tomllib  # type: ignore
    except ModuleNotFoundError:
        tomllib = None

from .data_model import TimeStep, GridModel
from . import surface_import
from . import hdf5_model
from .surface_import import SurfaceError
from . import keyword_map
from .keyword_map import KeywordMap, Scan, KeyInfo


class GridParseError(Exception):
    pass


class NeedKeywords(GridParseError):
    """The keywords of the file's surfaces are not known: scan lists the
    keywords of the file, guess the roles found from the usual names."""

    def __init__(self, msg: str, scan: Scan, guess: KeywordMap):
        super().__init__(msg)
        self.scan = scan
        self.guess = guess


# ── keyword text ──────────────────────────────────────────────────────────────

_KEY_RE = re.compile(r'^[ \t]*([A-Za-z_][A-Za-z0-9_#]*)[ \t]*=[ \t]*',
                     re.MULTILINE)


def _strip_comments(text: str) -> str:
    return re.sub(r'!.*', '', text)


def _tokenise(text: str):
    """Yield (keyword, raw_value_string) pairs from keyword text."""
    matches = list(_KEY_RE.finditer(text))
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        yield m.group(1), text[start:end].strip()


def _parse_scalar(s) -> str:
    """Return the first value (handles quoted strings)."""
    if isinstance(s, np.ndarray):
        return repr(float(s.flat[0])) if s.size else ""
    s = s.strip()
    if s.startswith('"'):
        end = s.find('"', 1)
        return s[1:end] if end != -1 else s[1:]
    return s.split()[0] if s.split() else s


def _parse_float_array(s, nx: int = 0, ny: int = 0) -> np.ndarray:
    """Values as a 2-D array (rows = lines, south row first).

    If nx/ny are 0, the shape is taken from the data."""
    if isinstance(s, np.ndarray):
        arr = np.asarray(s, dtype=np.float64)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        if (nx and arr.shape[1] != nx) or (ny and arr.shape[0] != ny):
            out = np.zeros((ny or arr.shape[0], nx or arr.shape[1]))
            h = min(out.shape[0], arr.shape[0])
            w = min(out.shape[1], arr.shape[1])
            out[:h, :w] = arr[:h, :w]
            return out
        return arr
    lines = [ln for ln in s.splitlines() if ln.strip()]
    if not lines:
        return np.zeros((max(ny, 1), max(nx, 1)))
    flat = s.split()
    if (len(flat) % len(lines) == 0
            and (nx in (0, len(flat) // len(lines)))
            and (ny in (0, len(lines)))):
        try:                                   # regular rows: fast path
            return np.array(flat, dtype=np.float64).reshape(len(lines), -1)
        except ValueError:
            pass

    rows = [list(map(float, ln.split())) for ln in lines]
    inferred_nx = max(len(r) for r in rows)
    inferred_ny = len(rows)
    if nx == 0:
        nx = inferred_nx
    if ny == 0:
        ny = inferred_ny

    arr = np.zeros((ny, nx))
    for yi, row in enumerate(rows):
        if yi >= ny:
            break
        for xi, v in enumerate(row):
            if xi >= nx:
                break
            arr[yi, xi] = v
    return arr


def is_surface_key(key: str) -> bool:
    """BATHYMETRY, SURFACE, SURFACE_<time>;
    not the standard deviations (<surface>_STDV)."""
    if key.endswith("_STDV"):
        return False
    return (key in ("BATHYMETRY", "SURFACE")
            or key.startswith("SURFACE_"))


# ── binary .gridb ─────────────────────────────────────────────────────────────

_GRIDB_MAGIC = b"SEDGRIDB"
_GRIDB_VERSION = 1


def is_gridb(path) -> bool:
    return str(path).lower().endswith(".gridb")


def read_gridb_records(path) -> list:
    """(keyword, value) pairs of a .gridb file. A value is a string (as
    it would be written after "KEYWORD = ") or a 2-D float array."""
    data = Path(path).read_bytes()
    if data[:8] != _GRIDB_MAGIC or len(data) < 12:
        raise GridParseError(f"'{path}' is not a .gridb file")
    (version,) = struct.unpack_from("<I", data, 8)
    if version != _GRIDB_VERSION:
        raise GridParseError(f"'{path}': .gridb version {version} is not "
                            f"supported (this program reads version "
                            f"{_GRIDB_VERSION})")
    pos = 12
    start = pos
    n = len(data)
    out: list = []
    rows_key = None          # kind 9 block being gathered
    rows: list = []

    def need(k):
        if pos + k > n:
            raise GridParseError(f"'{path}': damaged .gridb record at byte "
                                f"{start}")

    def u8():
        nonlocal pos
        need(1)
        v = data[pos]
        pos += 1
        return v

    def u16():
        nonlocal pos
        need(2)
        (v,) = struct.unpack_from("<H", data, pos)
        pos += 2
        return v

    def u32():
        nonlocal pos
        need(4)
        (v,) = struct.unpack_from("<I", data, pos)
        pos += 4
        return v

    def floats(k):
        nonlocal pos
        need(4 * k)
        a = np.frombuffer(data, dtype="<f4", count=k, offset=pos)
        pos += 4 * k
        return a.astype(np.float64)

    def string():
        nonlocal pos
        k = u32()
        need(k)
        s = data[pos:pos + k].decode("utf-8", errors="replace")
        pos += k
        return s

    def num(f) -> str:
        return repr(float(np.float32(f)))

    def flush_rows():
        nonlocal rows_key, rows
        if rows_key is None:
            return
        if rows and all(len(r) == len(rows[0]) for r in rows):
            out.append((rows_key, np.vstack(rows)))
        else:
            out.append((rows_key, "\n".join(
                " ".join(num(v) for v in r) for r in rows)))
        rows_key, rows = None, []

    while pos < n:
        start = pos
        kind = u8()
        klen = u16()
        need(klen)
        key = data[pos:pos + klen].decode("utf-8", errors="replace")
        pos += klen
        if kind == 9:
            nl = u32()
            if key:
                flush_rows()
                rows_key = key
            for _ in range(nl):
                rows.append(floats(u32()))
            continue
        flush_rows()
        if kind == 0:
            pass
        elif kind == 1:
            out.append((key, num(floats(1)[0])))
        elif kind == 2:
            v = floats(u32())
            out.append((key, " ".join(num(x) for x in v)))
        elif kind == 3:
            nx, ny = u32(), u32()
            out.append((key, floats(nx * ny).reshape(ny, nx)))
        elif kind == 4:
            u8()
            nx, ny, nz = u32(), u32(), u32()
            a = floats(nx * ny * nz).reshape(nz, ny, nx)
            if nz == 1:
                out.append((key, a[0]))
        elif kind == 5:
            nw = u32()
            for _ in range(nw):
                nx, ny, nz = u32(), u32(), u32()
                floats(nx * ny * nz)
        elif kind == 6:
            floats(2 * u32())
        elif kind == 7:
            out.append((key, '"' + string() + '"'))
        elif kind == 8:
            u8()
            for _ in range(u32()):
                string()
        elif kind == 10:
            out.extend(_tokenise(_strip_comments(string())))
        else:
            raise GridParseError(f"'{path}': damaged .gridb record at byte "
                                f"{start}")
    flush_rows()
    return out


def read_records(path) -> list:
    """(keyword, value) pairs of a keyword file, text or binary."""
    path = Path(path)
    if not path.exists():
        raise GridParseError(f"File not found: {path}")
    if is_gridb(path):
        return read_gridb_records(path)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise GridParseError(f"Cannot read file: {e}") from e
    return list(_tokenise(_strip_comments(text)))




def scan_records(records, path) -> Scan:
    """Keywords of records already read (binary .gridb)."""
    keys: dict = {}
    for k, v in records:
        info = keys.setdefault(k, KeyInfo(k))
        info.count += 1
        if info.kind:
            continue
        if isinstance(v, np.ndarray) and v.ndim == 2 and v.shape[0] > 1:
            info.kind, (info.rows, info.cols) = "grid", v.shape
            info.example = f"{v.shape[0]} x {v.shape[1]} grid"
        elif isinstance(v, np.ndarray):
            info.kind, info.example = "numbers", f"{v.size} numbers"
        else:
            t = str(v).strip()
            info.kind = ("text" if t.startswith('"') else
                         "numbers" if len(t.split()) > 1 else
                         "number" if t else "empty")
            info.example = t[:40]
    return Scan(Path(path), keys, True)

_HEADER_KEYS = ("NX", "NY", "CELLSIDE", "XORIGIN", "YORIGIN", "ROTATION")


def _first_map(records, path):
    """(keyword, grid, header values) of the first grid in records."""
    header: dict = {}
    for key, val in records:
        if key in _HEADER_KEYS:
            try:
                header[key] = float(_parse_scalar(val))
            except ValueError:
                pass
            continue
        try:
            arr = _parse_float_array(val)
        except ValueError:
            continue
        if arr.size > 1 or key == "BATHYMETRY":
            return key, arr, header
    raise GridParseError(f"No grid found in '{path}'")


def read_map(path) -> tuple[str, np.ndarray, dict]:
    """One map (.grid or .gridb): (keyword, grid, header values)."""
    return _first_map(read_records(path), path)


# ── main parser ───────────────────────────────────────────────────────────────

class GridParser:
    """Read a SedArch file and return a GridModel."""

    def __init__(self, filepath: str | Path):
        self.filepath = Path(filepath)
        self.model = GridModel()

    def parse(self, kmap: KeywordMap | None = None) -> GridModel:
        """kmap: the keywords to read a keyword file with (None: SedArch's,
        for any other keyword file too)."""
        if not self.filepath.exists():
            raise GridParseError(f"File not found: {self.filepath}")
        self.model.filename = str(self.filepath)
        ext = self.filepath.suffix.lower()
        if ext == ".toml":
            _TomlRun(self.filepath, self.model).build()
            return self.model
        if hdf5_model.is_hdf5_file(self.filepath):
            try:
                return hdf5_model.load_hdf5(self.filepath)
            except SurfaceError as e:
                raise GridParseError(str(e)) from e
        binary = is_gridb(self.filepath)
        keyword_text = (not binary
                        and keyword_map.is_keyword_text(self.filepath))
        if (kmap is None and not keyword_text and not binary
                and surface_import.is_surface_file(self.filepath)):
            try:
                return surface_import.load_surface(self.filepath)
            except SurfaceError as e:
                raise GridParseError(str(e)) from e
        if not binary and not keyword_text:
            raise GridParseError(
                f"'{self.filepath.name}' is not a file SedArchPostPro reads: no "
                "KEYWORD = value lines and not a known surface format")

        if binary:
            records = read_records(self.filepath)
            scan = scan_records(records, self.filepath)
        else:
            scan = keyword_map.scan_keywords(self.filepath)
            records = None
        sedarch = ext in (".grid", ".gridb")
        if kmap is None:
            kmap = keyword_map.SEDARCH
            if sedarch and "TIME" not in scan.keys:   # one map: its first grid
                if records is None:
                    records = read_records(self.filepath)
                self._parse_map(records)
                return self.model
        if not keyword_map.map_finds_surface(kmap, scan):
            raise NeedKeywords(
                f"'{self.filepath.name}': no surface keyword known "
                f"({kmap.surface or 'none given'}); say which keyword "
                "holds the surfaces", scan, keyword_map.guess_map(scan))
        if records is None:
            records = read_records(self.filepath)
        self._parse_records(records, kmap,
                            bool(kmap.time) and kmap.time in scan.keys)
        if not self.model.time_steps:
            raise GridParseError(f"No surface found in '{self.filepath}'")
        if not sedarch:
            self.model.source_info = (
                f"keywords: surface {kmap.surface}"
                + (f", time {kmap.time}" if kmap.time else ", no time")
                + (f", fractions {kmap.sed}<k>" if kmap.sed else ""))
        return self.model

    # ── internal ──────────────────────────────────────────────────────────────

    def _parse_map(self, records) -> None:
        """A map file: its grid shown as one surface."""
        m = self.model
        m.title = self.filepath.name
        _, arr, header = _first_map(records, self.filepath)
        _apply_header(m, header)
        _set_grid_size(m, arr)
        m.time_steps.append(TimeStep(0.0, 0.0, arr, []))

    def _parse_records(self, records, km: KeywordMap | None = None,
                       timed: bool = True) -> None:
        """timed False: the file has no time keyword, each surface starts
        a time step (times 0, 1, 2, ...)."""
        km = km or keyword_map.SEDARCH
        m = self.model
        current_time: float | None = None
        current_sealevel: float = 0.0
        current_top: np.ndarray | None = None
        current_seds: dict = {}
        current_props: dict = {}
        nx, ny = 0, 0  # node counts, from the first surface
        nsurf = 0

        def _flush_timestep():
            nonlocal current_time, current_top, current_seds, current_props
            if current_time is not None and current_top is not None:
                seds = []
                if current_seds:
                    for k in range(1, max(current_seds) + 1):
                        seds.append(current_seds.get(
                            k, np.zeros_like(current_top)))
                m.time_steps.append(
                    TimeStep(current_time, current_sealevel,
                             current_top, seds, dict(current_props))
                )
            current_time = None
            current_top = None
            current_seds = {}
            current_props = {}

        for key, val in records:
            if km.title and key == km.title:
                m.title = _parse_scalar(val)

            elif km.diameters and key == km.diameters:
                try:
                    m.sed_diameters = [float(v) for v in
                                       _vector_text(val).split()]
                except ValueError:
                    pass

            elif km.header_key(key):
                _apply_header(m, {km.header_key(key): _parse_scalar(val)})

            elif timed and key == km.time:
                # Flush previous time step before starting new one
                _flush_timestep()
                try:
                    current_time = float(_parse_scalar(val))
                except ValueError:
                    current_time = 0.0

            elif km.sealevel and key == km.sealevel:
                try:
                    current_sealevel = float(_parse_scalar(val))
                except ValueError:
                    pass

            elif km.is_surface(key):
                try:
                    arr = _parse_float_array(val, nx, ny)
                except ValueError:
                    continue
                if not timed:
                    _flush_timestep()
                    current_time = float(nsurf)
                nsurf += 1
                if ny == 0:
                    ny, nx = arr.shape
                    _set_grid_size(m, arr)
                current_top = arr

            elif km.sed_index(key):
                try:
                    current_seds[km.sed_index(key)] = \
                        _parse_float_array(val, nx, ny)
                except ValueError:
                    pass

            elif km.props and current_time is not None and ny:
                # Other maps of the step (ERG_MAP, TECTONICS, ...): colour by
                try:
                    arr = _parse_float_array(val)
                except ValueError:
                    continue
                if arr.shape == (ny, nx):
                    current_props[key] = arr

        _flush_timestep()

        if m.nx == 0:
            m.nx, m.ny = 1, 1

    # ── convenience ───────────────────────────────────────────────────────────

    @classmethod
    def load(cls, filepath: str | Path) -> GridModel:
        """Convenience wrapper: parse and return model."""
        return cls(filepath).parse()


def _vector_text(val) -> str:
    if isinstance(val, np.ndarray):
        return " ".join(repr(float(v)) for v in val.ravel())
    return val


def _set_grid_size(m: GridModel, arr: np.ndarray) -> None:
    ny, nx = arr.shape        # node counts
    m.nx = nx - 1             # cell counts = nodes - 1
    m.ny = ny - 1


def _apply_header(m: GridModel, header: dict) -> None:
    for key, attr in (("CELLSIDE", "cell_side"), ("XORIGIN", "grid_orig_x"),
                      ("YORIGIN", "grid_orig_y"),
                      ("ROTATION", "grid_rotation")):
        if header.get(key) is not None:
            try:
                setattr(m, attr, float(header[key]))
            except (TypeError, ValueError):
                pass


# ── SedArch run file (.toml) ─────────────────────────────────────────────────

class _TomlRun:
    """Initial state of a SedArch run file.

    Paths in a run file are relative to the folder SedArch is run from
    (usually the SedArch folder, with the run files in input/); they are
    looked for from the current folder, the run file's folder and the
    folders above it."""

    def __init__(self, path: Path, model: GridModel):
        self.path = path
        self.m = model

    def fail(self, msg: str):
        raise GridParseError(f"{self.path.name}: {msg}")

    def resolve(self, name: str) -> Path:
        p = Path(name)
        if p.is_absolute():
            if p.exists():
                return p
            self.fail(f"file not found: '{name}'")
        bases = [Path.cwd()]
        d = self.path.resolve().parent
        for _ in range(4):
            bases.append(d)
            d = d.parent
        for b in bases:
            if (b / p).exists():
                return b / p
        self.fail(f"file not found: '{name}'")

    def load_toml(self, path: Path) -> dict:
        if tomllib is None:
            self.fail("reading .toml needs Python 3.11 or the tomli package")
        try:
            with open(path, "rb") as f:
                return tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError) as e:
            raise GridParseError(f"{path.name}: {e}") from e

    def merge_includes(self, tab: dict, top: bool = True) -> dict:
        """include = "file" or [files] in any table: keys already present
        win. { include = "file.toml" } as a sea-level curve is kept."""
        for k, v in list(tab.items()):
            if isinstance(v, dict) and not (k == "sealevel_curve"):
                tab[k] = self.merge_includes(v, False)
        inc = tab.pop("include", None) if (top or len(tab) > 1) else None
        if inc is not None:
            for name in ([inc] if isinstance(inc, str) else inc):
                other = self.merge_includes(
                    self.load_toml(self.resolve(name)), top)
                _merge(tab, other)
        return tab

    def curve(self, val) -> np.ndarray:
        """Rows [[a, b], ...] or { include = "file.toml" }."""
        if isinstance(val, dict) and "include" in val:
            doc = self.load_toml(self.resolve(val["include"]))
            arrays = [v for v in doc.values() if isinstance(v, list)]
            if len(arrays) != 1:
                self.fail(f"'{val['include']}' must hold one array")
            val = arrays[0]
        a = np.asarray(val, dtype=np.float64)
        if a.ndim == 1:
            a = a.reshape(1, -1)
        return a

    def grid_value(self, val, shape, what: str) -> np.ndarray:
        """A map: a number, a .grid/.gridb file or { values = [...] }."""
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return np.full(shape, float(val))
        if isinstance(val, str):
            _, arr, _ = read_map(self.resolve(val))
        elif isinstance(val, dict) and "values" in val:
            arr = np.asarray(val["values"], dtype=np.float64)
        else:
            self.fail(f"{what}: give a number, a .grid file or "
                      f"{{ values = [...] }}")
        if arr.shape != shape:
            self.fail(f"{what}: {arr.shape[1]} x {arr.shape[0]} values, "
                      f"the bathymetry is {shape[1]} x {shape[0]}")
        return arr

    def build(self) -> None:
        m = self.m
        doc = self.merge_includes(self.load_toml(self.path))
        grid = doc.get("grid", {})
        bathy = doc.get("bathymetry", {})
        seds = doc.get("sediments", {})
        tim = doc.get("time", {})

        if "continue_from" in doc:
            # The run starts from the last state of the result
            res = GridParser.load(self.resolve(doc["continue_from"]))
            for attr in ("sed_diameters", "cell_side", "grid_orig_x",
                         "grid_orig_y", "grid_rotation", "nx", "ny"):
                setattr(m, attr, getattr(res, attr))
            last = res.time_steps[-1]
            m.title = doc.get("title", res.title)
            m.time_steps.append(TimeStep(last.time, last.sea_level,
                                         last.top, list(last.seds)))
            return

        m.title = doc.get("title", self.path.stem)
        header: dict = {}
        sources = [k for k in ("file", "values", "plane") if k in bathy]
        if len(sources) != 1:
            self.fail("[bathymetry] needs one of file, values or plane")
        if "file" in bathy:
            name = bathy["file"]
            if not name.lower().endswith((".grid", ".gridb")):
                top, header = self.imported_bathymetry(name, bathy, grid)
            else:
                _, top, header = read_map(self.resolve(name))
        elif "values" in bathy:
            top = np.asarray(bathy["values"], dtype=np.float64)
        else:
            pl = bathy["plane"]
            nx, ny = int(grid.get("nx", 0)), int(grid.get("ny", 0))
            if nx < 1 or ny < 1:
                self.fail("a plane bathymetry needs [grid] nx and ny")
            cs = float(grid.get("cellside", 100))
            ix = np.arange(nx) * cs
            iy = np.arange(ny) * cs
            top = (float(pl.get("z0", 0)) +
                   float(pl.get("slope_x", 0)) * ix[None, :] +
                   float(pl.get("slope_y", 0)) * iy[:, None])
        if top.ndim != 2:
            self.fail("the bathymetry must be rows of values")

        m.cell_side = 100.0
        _apply_header(m, header)
        _apply_header(m, {"CELLSIDE": grid.get("cellside"),
                          "XORIGIN": grid.get("xorigin"),
                          "YORIGIN": grid.get("yorigin"),
                          "ROTATION": grid.get("rotation")})
        _set_grid_size(m, top)

        m.sed_diameters = [float(d) for d in seds.get("diameters", [])]
        fracs = seds.get("base_fractions", [])
        sed_grids = [self.grid_value(f, top.shape, f"base_fractions[{i + 1}]")
                     for i, f in enumerate(fracs)]

        start = float(tim.get("start", 0.0))
        m.time_steps.append(TimeStep(start, self.sea_level(tim), top,
                                     sed_grids))

    def imported_bathymetry(self, name, bathy: dict, grid: dict):
        """X Y Z, .evg or IRAP file resampled on the run's grid, as
        SedArch does it (origin, nx and ny fitted to the data when not
        given)."""
        try:
            top, xo, yo = surface_import.import_on_grid(
                self.resolve(name), float(bathy.get("z_factor", 1.0)),
                float(grid.get("cellside", 100)),
                grid.get("xorigin"), grid.get("yorigin"),
                int(grid.get("nx", 0)), int(grid.get("ny", 0)),
                float(grid.get("rotation", 0.0)))
        except SurfaceError as e:
            self.fail(str(e))
        return top, {"XORIGIN": xo, "YORIGIN": yo}

    def sea_level(self, tim: dict) -> float:
        """[time] sealevel, else the first sea level of the curve (as
        SedArch does)."""
        if "sealevel" in tim:
            return float(tim["sealevel"])
        if "sealevel_curve" in tim:
            c = self.curve(tim["sealevel_curve"])
            if c.size >= 2:
                return float(c[0, 1])
        return 0.0


def _merge(tab: dict, other: dict) -> None:
    """Add the keys of other that tab does not have (recursively)."""
    for k, v in other.items():
        if k not in tab:
            tab[k] = v
        elif isinstance(tab[k], dict) and isinstance(v, dict):
            _merge(tab[k], v)


# ── standalone test ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else ""
    if not path:
        print("Usage: python grid_parser.py <file.grid | .gridb | .toml | surface>")
        sys.exit(1)

    model = GridParser.load(path)
    tx, ty, zmin, zmax = model.get_extent()
    print(f"Title     : {model.title}")
    if model.source_info:
        print(f"Read as   : {model.source_info}")
    print(f"Grid      : {model.nx} × {model.ny} cells @ {model.cell_side} m")
    print(f"Extent    : {tx:.0f} m × {ty:.0f} m")
    print(f"Z range   : {zmin:.1f} → {zmax:.1f} m")
    print(f"Seds      : {model.sed_diameters}")
    print(f"Time steps: {model.nseq}")
    if model.time_steps:
        times = [ts.time for ts in model.time_steps]
        print(f"Times     : {times[:5]}{'...' if len(times) > 5 else ''}")
        print(f"Sea level : {model.time_steps[0].sea_level}")
