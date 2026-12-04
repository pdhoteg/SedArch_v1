"""TOML run and parameter files, .grid files.

SedArch runs are given in TOML files. Each file is checked (unknown keys,
wrong types, grid sizes) and turned into the keyword text the grid reader
reads (KEYWORD = value lines).

A .grid file holds one grid: an optional header (NX, NY, CELLSIDE, XORIGIN,
YORIGIN, ROTATION), then "NAME =" and NY rows of NX values, south row first,
values west to east. Header values must agree with the grid data and with
the [grid] table of the run. A map may also be a binary .gridb file holding
one grid (see gridb.py).
"""

from __future__ import annotations

import os

from . import toml
from .toml import Value, TomlError, TABLE
from .cnum import strtof, strtod_prefix, atoi


class InputError(Exception):
    pass


def has_extension(path: str, ext: str) -> bool:
    """Whether a path has the extension ext (".toml", ".grid"), any case"""
    return os.path.splitext(path)[1].lower() == ext


def is_grid_path(path: str) -> bool:
    """.grid (text) or .gridb (binary) file"""
    return has_extension(path, '.grid') or has_extension(path, '.gridb')


def _resolve(p: str, parentstr: str) -> str:
    if os.path.isabs(p) or not parentstr:
        return p
    return os.path.join(parentstr, p)


def _trim(s: str) -> str:
    return s.strip(' \t\r')


def _same_number(a, b):
    return strtof(a) == strtof(b)


# Kinds of values a key can hold
STR, NUM, VEC, TABLE_K, GRID, BOOL01, ENUM = range(7)

FAULT_TYPES = [('normal', '1'), ('reverse', '2'), ('dextral', '3'),
               ('sinistral', '4'), ('rake', '5')]
FAULT_TAPERS = [('elliptical', '1'), ('bell', '2'), ('none', '3')]
HEADERS = [('plain', '0'), ('grid', '1'), ('gslib', '2')]

# Process groups of a run, in the order they are written; the first key
# opens the group
GROUPS = [
    ('dispersion', [
        ('factor', 'DISP_FACTOR', NUM, None),
        ('level_curve', 'LEVEL_DISP_CURVE', TABLE_K, None),
        ('time_curve', 'TIME_DISP_CURVE', TABLE_K, None),
        ('map', 'DISP_MAP', GRID, None)]),
    ('growth', [
        ('factor', 'GROWTH_FACTOR', NUM, None),
        ('sed_id', 'GROWTH_SED_ID', NUM, None),
        ('level_curve', 'LEVEL_GROWTH_CURVE', TABLE_K, None),
        ('time_curve', 'TIME_GROWTH_CURVE', TABLE_K, None),
        ('energy_curve', 'ERG_GROWTH_CURVE', TABLE_K, None),
        ('clarity_curve', 'CLARITY_GROWTH_CURVE', TABLE_K, None),
        ('map', 'GROWTH_MAP', GRID, None)]),
    ('channel', [
        ('factor', 'CHANNEL_FACTOR', NUM, None),
        ('rework_factor', 'CHANNEL_REWORK_FACTOR', NUM, None),
        ('event_period', 'CHANNEL_EVENT_PERIOD', NUM, None),
        ('event_duration', 'CHANNEL_EVENT_DURATION', NUM, None),
        ('sources', 'CHANNEL_SOURCES', TABLE_K, None),
        ('time_curve', 'TIME_CHANNEL_CURVE', TABLE_K, None)]),
    ('wave', [
        ('factor', 'WAVE_FACTOR', NUM, None),
        ('sed_factor', 'WAVE_SED_FACTOR', NUM, None),
        ('sources', 'WAVE_SOURCES', TABLE_K, None),
        ('time_curve', 'TIME_WAVE_CURVE', TABLE_K, None)]),
    ('tectonics', [
        ('factor', 'TECT_FACTOR', NUM, None),
        ('map', 'TECT_MAP', GRID, None),
        ('time_curve', 'TIME_TECT_CURVE', TABLE_K, None)]),
    ('fault', [
        ('factor', 'FAULT_FACTOR', NUM, None),
        ('type', 'FAULT_TYPE', ENUM, FAULT_TYPES),
        ('rake', 'FAULT_RAKE', NUM, None),
        ('dip', 'FAULT_DIP', NUM, None),
        ('hw_side', 'FAULT_HW_SIDE', NUM, None),
        ('strike', 'FAULT_STRIKE', NUM, None),
        ('hw_decay', 'FAULT_HW_DECAY', NUM, None),
        ('fw_decay', 'FAULT_FW_DECAY', NUM, None),
        ('fw_ratio', 'FAULT_FW_RATIO', NUM, None),
        ('taper', 'FAULT_TAPER', ENUM, FAULT_TAPERS),
        ('trace', 'FAULT_TRACE', TABLE_K, None),
        ('time_curve', 'TIME_FAULT_CURVE', TABLE_K, None)]),
    # Experimental: read, but the processes are not implemented yet
    ('sheet_flow', [
        ('factor', 'SFLOW_FACTOR', NUM, None),
        ('sed_factor', 'SFLOW_SED_FACTOR', NUM, None),
        ('time_curve', 'TIME_SFLOW_CURVE', TABLE_K, None),
        ('map', 'SFLOW_SOURCE_MAP', GRID, None)]),
    ('tide', [
        ('factor', 'TIDE_FACTOR', NUM, None),
        ('time_curve', 'TIME_TIDE_CURVE', TABLE_K, None)]),
]

# Grid geometry keys: TOML key, keyword, default
GEOM_KEYS = [('cellside', 'CELLSIDE', '100'), ('xorigin', 'XORIGIN', '0'),
             ('yorigin', 'YORIGIN', '0'), ('rotation', 'ROTATION', '0'),
             ('nx', 'NX', ''), ('ny', 'NY', '')]


class GridFile:
    """Contents of a .grid file"""

    def __init__(self, path=''):
        self.path = path
        self.name = ''  # Keyword before the values (informative)
        self.rows: list[str] = []  # Value rows as written, south first
        self.nx = 0
        self.ny = 0
        self.header: dict[str, str] = {}  # NX, NY, CELLSIDE, ...


def _copy(v: Value) -> Value:
    c = Value(v.kind, v.file, v.line)
    c.text = v.text
    c.items = list(v.items)
    c.fields = list(v.fields)
    c.table_array = v.table_array
    return c


def _strtod_full(s):
    """strtod that must consume the whole string (as *end == '\\0')"""
    val, n = strtod_prefix(s)
    return n > 0 and n == len(s)


class _Writer:
    def __init__(self, parentstr):
        self.parent = parentstr
        self.lines: list[str] = []
        self.geom: dict[str, str] = {}
        self.geom_from: dict[str, str] = {}
        self.check_geom = True

    @staticmethod
    def fail(v, msg=None):
        if msg is None:
            raise InputError(v)
        raise InputError(v.where() + ': ' + msg)

    def path(self, p):
        return _resolve(p, self.parent)

    def check_keys(self, tab, tname, known):
        for k, v in tab.fields:
            if k not in known:
                self.fail(v, f"unknown key '{k}'" +
                          ('' if not tname else f' in [{tname}]'))

    def merge_includes(self, tab):
        inc = tab.find('include')
        if inc is None:
            return
        if inc.is_string():
            files = [inc]
        elif inc.is_array():
            files = list(inc.items)
        else:
            self.fail(inc, 'include must be a file name or a list of names')
        for i, (k, _) in enumerate(tab.fields):
            if k == 'include':
                del tab.fields[i]
                break
        for f in files:
            if not f.is_string():
                self.fail(f, 'include must list file names')
            try:
                sub = toml.parse_file(self.path(f.text))
            except TomlError as e:
                self.fail(f, str(e))
            self.merge_includes(sub)
            for sk, sv in sub.fields:
                if tab.find(sk) is None:
                    tab.fields.append((sk, sv))

    def number(self, v, what):
        if not v.is_number():
            self.fail(v, f'{what} must be a number, not {v.kind_name()}')
        return v.text

    def line(self, s):
        self.lines.append(s)

    def rows(self, v, what):
        if not v.is_array() or not v.items:
            self.fail(v, what + ' must be an array of rows, e.g. '
                      '[[0, 1], [10, 2]]')
        rs = list(v.items) if v.items[0].is_array() else [v]
        out = []
        for r in rs:
            if not r.is_array() or not r.items:
                self.fail(r, what + ': every row must be an array of numbers')
            s = ''
            for x in r.items:
                if not x.is_number():
                    self.fail(x, what + ': rows must hold numbers only')
                s += ('  ' if not s else ' ') + x.text
            out.append(s)
        return out

    def table(self, v, what):
        if v.is_table():
            inc = v.find('include')
            if inc is None or len(v.fields) != 1 or not inc.is_string():
                self.fail(v, what + ': use rows [[...], ...] or '
                          '{ include = "file.toml" }')
            try:
                sub = toml.parse_file(self.path(inc.text))
            except TomlError as e:
                self.fail(inc, str(e))
            if len(sub.fields) != 1 or not sub.fields[0][1].is_array():
                self.fail(inc, f"'{inc.text}' must hold exactly one key with "
                          'an array, e.g. curve = [[0, 1]]')
            return self.rows(sub.fields[0][1], f'{what} (from {inc.text})')
        return self.rows(v, what)

    def check_grid_header(self, g, adopt):
        if not self.check_geom:
            return
        for hk in sorted(g.header):
            hv = g.header[hk]
            if hk in ('NX', 'NY'):
                continue
            if hk in self.geom:
                have = self.geom[hk]
                frm = self.geom_from.get(hk, '')
            elif adopt:
                self.geom[hk] = hv
                self.geom_from[hk] = g.path
                continue
            else:
                have = ''
                for _, kw, dv in GEOM_KEYS:
                    if hk == kw:
                        have = dv
                frm = 'the default'
            if not _same_number(have, hv):
                self.fail(f'{g.path}: {hk} = {hv} differs from {hk} = {have}'
                          f' ({frm})')
        for k in ('NX', 'NY'):
            n = g.nx if k == 'NX' else g.ny
            if k in self.geom:
                if atoi(self.geom[k]) != n:
                    self.fail(f'{g.path}: the grid has {k} = {n}, the model '
                              f'has {k} = {self.geom[k]} '
                              f'({self.geom_from.get(k, "")})')
            elif adopt:
                self.geom[k] = str(n)
                self.geom_from[k] = g.path

    def grid(self, v, what, adopt):
        if v.is_string():
            if not is_grid_path(v.text):
                self.fail(v, what + ': grid files have the extension .grid '
                          '(or .gridb, binary)')
            try:
                g = read_grid_file(self.path(v.text))
            except InputError as e:
                self.fail(v, str(e))
            g.path = v.text
        elif v.is_table() and v.find('values') is not None and \
                len(v.fields) == 1:
            g = GridFile()
            vals = v.find('values')
            g.rows = self.rows(vals, what)
            g.ny = len(g.rows)
            g.nx = len(vals.items[0].items)
            for r in vals.items:
                if len(r.items) != g.nx:
                    self.fail(r, what + ': all rows must have the same length')
            g.path = v.where()
        else:
            self.fail(v, what + ' must be a .grid file name or '
                      '{ values = [[...], ...] } (rows south to north)')
        self.check_grid_header(g, adopt)
        return g.rows

    def write_rows(self, keyword, r):
        self.line(keyword + ' =')
        for s in r:
            self.line(s)

    def write_key(self, spec, v, keyword):
        key, _, kind, names = spec
        if kind == STR:
            if not v.is_string():
                self.fail(v, f'{key} must be a string')
            if '"' in v.text:
                self.fail(v, f"{key} must not contain '\"'")
            self.line(f'{keyword} = "{v.text}"')
        elif kind == NUM:
            self.line(f'{keyword} = {self.number(v, key)}')
        elif kind == VEC:
            if not v.is_array() or not v.items:
                self.fail(v, f'{key} must be an array of numbers')
            t = ''
            for x in v.items:
                if not x.is_number():
                    self.fail(x, f'{key} must hold numbers only')
                t += ' ' + x.text
            self.line(f'{keyword} ={t}')
        elif kind == TABLE_K:
            self.write_rows(keyword, self.table(v, key))
        elif kind == GRID:
            self.write_rows(keyword, self.grid(v, key, False))
        elif kind == BOOL01:
            if v.is_bool():
                t = '1' if v.text == 'true' else '0'
            else:
                t = self.number(v, key)
            self.line(f'{keyword} = {t}')
        elif kind == ENUM:
            if v.is_number():
                t = v.text
            elif v.is_string():
                t = ''
                for n, num in names:
                    if v.text.lower() == n:
                        t = num
                if not t:
                    self.fail(v, f'{key} must be one of: ' +
                              ', '.join(n for n, _ in names))
            else:
                self.fail(v, f'{key} must be a name or a number')
            self.line(f'{keyword} = {t}')

    def write_table(self, tab, tname, specs):
        tab = _copy(tab)
        self.merge_includes(tab)
        self.check_keys(tab, tname, {s[0] for s in specs})
        for spec in specs:
            v = tab.find(spec[0])
            if v is not None:
                self.write_key(spec, v, spec[1])

    def text(self):
        return ''.join(s + '\n' for s in self.lines)


def _write_run(w: _Writer, root: Value):
    w.merge_includes(root)
    known = {'title', 'output', 'postprocess', 'continue_from', 'grid',
             'bathymetry', 'sediments', 'time', 'initial_tectonics',
             'wave_currents'}
    known.update(g for g, _ in GROUPS)
    w.check_keys(root, '', known)

    for key, kw in (('title', 'TITLE'), ('output', 'OUTFILE'),
                    ('postprocess', 'POSTPROCESS')):
        v = root.find(key)
        if v is not None:
            w.write_key((key, '', STR, None), v, kw)

    cont = root.find('continue_from')
    if cont is not None:
        if not cont.is_string():
            w.fail(cont, 'continue_from must be the name of a SedArch '
                   'result file (.grid or .gridb)')
        for t in ('grid', 'bathymetry', 'sediments'):
            if root.find(t) is not None:
                w.fail(root.find(t), f'[{t}] is taken from the continue_from '
                       'file; remove it')
        if root.find('initial_tectonics') is not None:
            w.fail(root.find('initial_tectonics'), 'initial_tectonics is '
                   'taken from the continue_from file; remove it')
        w.line(f'INCLUDE = "{cont.text}"')

    # Sediment diameters
    sed = Value(TABLE)
    v = root.find('sediments')
    if v is not None:
        if not v.is_table():
            w.fail(v, 'sediments must be a table [sediments]')
        sed = _copy(v)
        w.merge_includes(sed)
        w.check_keys(sed, 'sediments', {'diameters', 'base_fractions'})
        v = sed.find('diameters')
        if v is not None:
            w.write_key(('diameters', '', VEC, None), v, 'SED_DIAMETERS')

    # Grid geometry
    v = root.find('grid')
    if v is not None:
        if not v.is_table():
            w.fail(v, 'grid must be a table [grid]')
        grid = _copy(v)
        w.merge_includes(grid)
        w.check_keys(grid, 'grid', {k for k, _, _ in GEOM_KEYS})
        for k, kw, _ in GEOM_KEYS:
            gv = grid.find(k)
            if gv is not None:
                w.geom[kw] = w.number(gv, k)
                w.geom_from[kw] = f'[grid] in {gv.file}'

    # Bathymetry
    bathy_rows: list[str] = []
    bathy_file = zfactor = ''
    import_file = False
    v = root.find('bathymetry')
    if v is not None:
        if not v.is_table():
            w.fail(v, 'bathymetry must be a table [bathymetry]')
        b = _copy(v)
        w.merge_includes(b)
        w.check_keys(b, 'bathymetry', {'file', 'values', 'plane', 'z_factor'})
        nsrc = sum(b.find(k) is not None for k in ('file', 'values', 'plane'))
        if nsrc != 1:
            w.fail(b, '[bathymetry] needs exactly one of file, values, plane')
        v = b.find('z_factor')
        if v is not None:
            zfactor = w.number(v, 'z_factor')
            if b.find('file') is None or is_grid_path(b.find('file').text):
                w.fail(v, 'z_factor applies to imported X Y Z, .evg or IRAP '
                       'files only')
        if b.find('file') is not None:
            v = b.find('file')
            if not v.is_string():
                w.fail(v, 'file must be a file name')
            if is_grid_path(v.text):
                bathy_rows = w.grid(v, 'bathymetry', True)
            else:
                import_file = True
                bathy_file = v.text
        elif b.find('values') is not None:
            v = b.find('values')
            t = Value(TABLE, v.file, v.line)
            t.fields.append(('values', v))
            bathy_rows = w.grid(t, 'bathymetry values', True)
        else:
            p = b.find('plane')
            if not p.is_table():
                w.fail(p, 'plane must be { z0 = ..., slope_x = ..., '
                       'slope_y = ... } (m, m/m along the grid axes)')
            w.check_keys(p, 'bathymetry plane', {'z0', 'slope_x', 'slope_y'})
            if p.find('z0') is None:
                w.fail(p, 'plane must be { z0 = ..., slope_x = ..., '
                       'slope_y = ... } (m, m/m along the grid axes)')
            for k in ('NX', 'NY', 'CELLSIDE'):
                if k not in w.geom:
                    w.fail(p, f'plane needs {k.lower()} in [grid]')
            z0t = w.number(p.find('z0'), 'z0')
            sxt = syt = '0'
            if p.find('slope_x') is not None:
                sxt = w.number(p.find('slope_x'), 'slope_x')
            if p.find('slope_y') is not None:
                syt = w.number(p.find('slope_y'), 'slope_y')
            z0 = strtod_prefix(z0t)[0]
            sx = strtod_prefix(sxt)[0]
            sy = strtod_prefix(syt)[0]
            cs = strtod_prefix(w.geom['CELLSIDE'])[0]
            nx = atoi(w.geom['NX'])
            ny = atoi(w.geom['NY'])
            if nx < 1 or ny < 1:
                w.fail(p, 'plane needs nx and ny of 1 or more')
            for iy in range(ny):
                bathy_rows.append(''.join(
                    ' %.9g' % (z0 + sx * ix * cs + sy * iy * cs)
                    for ix in range(nx)))

    # Write the grid geometry
    for _, kw, _ in GEOM_KEYS:
        if kw in ('NX', 'NY') and not import_file:
            continue  # Given by the grid itself
        if kw in w.geom:
            w.line(f'{kw} = {w.geom[kw]}')
    if import_file:
        w.line(f'BATHYMETRY_FILE = "{bathy_file}"')
        if zfactor:
            w.line(f'BATHYMETRY_Z_FACTOR = {zfactor}')
    elif bathy_rows:
        w.write_rows('BATHYMETRY', bathy_rows)

    # Base sediment fractions: numbers or grids
    v = sed.find('base_fractions')
    if v is not None:
        if not v.is_array() or not v.items:
            w.fail(v, 'base_fractions must be an array (a number or a '
                   '.grid file for each sediment)')
        for i, x in enumerate(v.items):
            kw = f'SED{i + 1}'
            if x.is_number():
                w.line(f'{kw} = {x.text}')
            else:
                w.write_rows(kw, w.grid(x, 'base_fractions', False))

    # Initial tectonics (uplift of the initial state, m)
    v = root.find('initial_tectonics')
    if v is not None:
        w.write_rows('TECTONICS', w.grid(v, 'initial_tectonics', False))

    # Time and sea level
    v = root.find('time')
    if v is not None:
        if not v.is_table():
            w.fail(v, 'time must be a table [time]')
        w.write_table(v, 'time', [
            ('start', 'TIME', NUM, None),
            ('sealevel', 'SEALEVEL', NUM, None),
            ('step_duration', 'STEP_DURATION', NUM, None),
            ('step_count', 'STEP_COUNT', NUM, None),
            ('sealevel_curve', 'TIME_SEALEVEL_CURVE', TABLE_K, None)])

    # Processes
    for gname, keys in GROUPS:
        v = root.find(gname)
        if v is None:
            continue
        if v.is_table():
            tabs = [v]
        elif v.is_array() and v.table_array:
            tabs = list(v.items)
        else:
            w.fail(v, f'{gname} must be a table [{gname}] or tables '
                   f'[[{gname}]]')
        once = None
        for t in tabs:
            if gname == 'sheet_flow' and t.find('sed_factor') is not None:
                if once is not None:
                    w.fail(t.find('sed_factor'), 'sed_factor of '
                           '[[sheet_flow]] is one value for all groups; it '
                           f'is already given at {once.where()}')
                once = t.find('sed_factor')
            t = _copy(t)
            w.merge_includes(t)
            if t.find(keys[0][0]) is None:
                w.fail(t, f'[{gname}] needs {keys[0][0]}')
            w.write_table(t, gname, keys)

    # Wave-induced currents (experimental: read, not implemented yet)
    v = root.find('wave_currents')
    if v is not None:
        if not v.is_table() or v.table_array:
            w.fail(v, 'wave_currents must be one table [wave_currents]')
        t = _copy(v)
        w.merge_includes(t)
        w.check_keys(t, 'wave_currents', {'factor', 'sed_factor'})
        f = t.find('factor')
        if f is None:
            w.fail(t, '[wave_currents] needs factor')
        if f.is_number():
            w.line(f'WAVE_CUR_FACTOR = {f.text}')
        else:
            w.write_key(('factor', '', VEC, None), f, 'WAVE_CUR_FACTOR')
        f = t.find('sed_factor')
        if f is not None:
            w.write_key(('sed_factor', '', NUM, None), f,
                        'WAVE_CUR_SED_FACTOR')


def read_grid_file(path: str) -> GridFile:
    """Read a .grid (or one-grid .gridb) file. Raises InputError."""
    from .gridb import is_gridb_path, gridb_to_text, GridbError
    g = GridFile(path)
    if is_gridb_path(path):
        try:
            text = gridb_to_text(path)
        except GridbError as e:
            raise InputError(str(e))
        lines = text.split('\n')
        if lines and lines[-1] == '':
            lines.pop()
    else:
        try:
            with open(path, 'rb') as f:
                data = f.read().decode('latin-1')
        except OSError:
            raise InputError(f"unable to open grid file '{path}'")
        lines = data.split('\n')
        if lines and lines[-1] == '':
            lines.pop()
    data_seen = False
    hdr = ('NX', 'NY', 'CELLSIDE', 'XORIGIN', 'YORIGIN', 'ROTATION')
    for ln, s in enumerate(lines, 1):
        c = s.find('!')
        if c >= 0:
            s = s[:c]
        s = _trim(s)
        if not s:
            continue
        eq = s.find('=')
        if eq >= 0:
            if data_seen:
                raise InputError(f'{path}:{ln}: a .grid file holds one grid '
                                 '(found a second keyword)')
            key = _trim(s[:eq])
            val = _trim(s[eq + 1:])
            if key in hdr:
                if not val or not _strtod_full(val):
                    raise InputError(f'{path}:{ln}: {key} must be a number')
                g.header[key] = val
                continue
            g.name = key
            data_seen = True
            if val:
                g.rows.append('  ' + val)
            continue
        if not data_seen:
            raise InputError(f'{path}:{ln}: values before the grid keyword '
                             '(e.g. BATHYMETRY =)')
        g.rows.append('  ' + s)
    if not data_seen or not g.rows:
        raise InputError(f'{path}: no grid found')
    g.ny = len(g.rows)
    for i, r in enumerate(g.rows):
        n = 0
        for tok in r.split():
            if not _strtod_full(tok):
                raise InputError(f"{path}: row {i + 1}: '{tok}' is not a "
                                 'number')
            n += 1
        if i == 0:
            g.nx = n
        elif n != g.nx:
            raise InputError(f'{path}: row {i + 1} has {n} values, row 1 has '
                             f'{g.nx}')
    for k in ('NX', 'NY'):
        n = g.nx if k == 'NX' else g.ny
        if k in g.header and atoi(g.header[k]) != n:
            raise InputError(f'{path}: header {k} = {g.header[k]} but the '
                             f'grid has {n} ' +
                             ('values per row' if k == 'NX' else 'rows'))
    return g


def toml_run_to_keywords(path: str, parentstr: str) -> str:
    """Turn a SedArch run file (.toml) into keyword text. parentstr: folder
    relative paths start from ("" = current folder). Raises InputError."""
    try:
        root = toml.parse_file(path)
        w = _Writer(parentstr)
        _write_run(w, root)
    except TomlError as e:
        raise InputError(str(e))
    return w.text()
