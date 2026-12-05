"""Parameter files (.toml) turned into the keyword text the tools read
(KEYWORD = value lines).

Each value is checked against the kind its key holds. Grid values are
.grid files or { values = [[...], ...] } tables; the tools check their
sizes.
"""

from __future__ import annotations

import os

from . import _sedarch  # noqa: F401
from sedarch.errors import InputError
from sedarch.io import toml
from sedarch.io.grid_file import is_grid_path, read_grid_file
from sedarch.io.toml import TomlError, Value

# Kinds of values a key can hold
STR, NUM, VEC, TABLE_K, GRID, BOOL01, ENUM = range(7)

HEADERS = [('plain', '0'), ('grid', '1'), ('gslib', '2')]


def has_extension(path: str, ext: str) -> bool:
    """Whether a path has the extension ext (".toml", ".grid"), any case"""
    return os.path.splitext(path)[1].lower() == ext


def copy_value(v: Value) -> Value:
    c = Value(v.kind, v.file, v.line)
    c.text = v.text
    c.items = list(v.items)
    c.fields = list(v.fields)
    c.table_array = v.table_array
    return c


class ParamWriter:
    """Keyword text of the keys of a parameter file. Relative paths start
    from folder ("" = the current folder)."""

    def __init__(self, folder=''):
        self.folder = folder
        self.lines: list[str] = []

    @staticmethod
    def fail(v, msg=None):
        if msg is None:
            raise InputError(v)
        raise InputError(v.where() + ': ' + msg)

    def path(self, p):
        if os.path.isabs(p) or not self.folder:
            return p
        return os.path.join(self.folder, p)

    def check_keys(self, tab, tname, known):
        for k, v in tab.fields:
            if k not in known:
                self.fail(v, f"unknown key '{k}'" +
                          ('' if not tname else f' in [{tname}]'))

    def merge_includes(self, tab):
        """Add the keys of the files of `include` that tab does not have"""
        inc = tab.find('include')
        if inc is None:
            return
        if inc.is_string():
            files = [inc]
        elif inc.is_array():
            files = list(inc.items)
        else:
            self.fail(inc, 'include must be a file name or a list of names')
        tab.fields = [(k, v) for k, v in tab.fields if k != 'include']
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
            for x in r.items:
                if not x.is_number():
                    self.fail(x, what + ': rows must hold numbers only')
            out.append('  ' + ' '.join(x.text for x in r.items))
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

    def grid(self, v, what):
        if v.is_string():
            if not is_grid_path(v.text):
                self.fail(v, what + ': grid files have the extension .grid '
                          '(or .gridb, binary)')
            try:
                return read_grid_file(self.path(v.text)).rows
            except InputError as e:
                self.fail(v, str(e))
        if v.is_table() and v.find('values') is not None and \
                len(v.fields) == 1:
            vals = v.find('values')
            rows = self.rows(vals, what)
            nx = len(vals.items[0].items)
            for r in vals.items:
                if len(r.items) != nx:
                    self.fail(r, what + ': all rows must have the same length')
            return rows
        self.fail(v, what + ' must be a .grid file name or '
                  '{ values = [[...], ...] } (rows south to north)')

    def write_rows(self, keyword, rows):
        self.line(keyword + ' =')
        for s in rows:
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
            for x in v.items:
                if not x.is_number():
                    self.fail(x, f'{key} must hold numbers only')
            self.line(f'{keyword} =' + ''.join(' ' + x.text for x in v.items))
        elif kind == TABLE_K:
            self.write_rows(keyword, self.table(v, key))
        elif kind == GRID:
            self.write_rows(keyword, self.grid(v, key))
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
                t = dict(names).get(v.text.lower(), '')
                if not t:
                    self.fail(v, f'{key} must be one of: ' +
                              ', '.join(n for n, _ in names))
            else:
                self.fail(v, f'{key} must be a name or a number')
            self.line(f'{keyword} = {t}')

    def write_table(self, tab, tname, specs):
        tab = copy_value(tab)
        self.merge_includes(tab)
        self.check_keys(tab, tname, {s[0] for s in specs})
        for spec in specs:
            v = tab.find(spec[0])
            if v is not None:
                self.write_key(spec, v, spec[1])

    def text(self):
        return ''.join(s + '\n' for s in self.lines)
