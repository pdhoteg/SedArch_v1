"""Reading and writing of SedArch grid files and SedArchPostPro parameter files.

Arrays are float32 numpy arrays indexed as in the grid files:
  Vec     (n,)
  Grid    (nx, ny)        value of node (ix, iy)
  Volume  (nx, ny, nz)    one grid per layer
A file may be text (.grid) or binary (.gridb); the reader and the writers
choose by the extension.
"""
from __future__ import annotations

import os
import sys

import numpy as np

from . import _sedarch  # noqa: F401
from sedarch.io.grid_reader import GridReader
from sedarch.io.grid_data import rank_used_data, append_data
from sedarch.io import grid_writer as _gw
from sedarch.io import gridb as _gridb
from sedarch.io.cnum import fmt_g
from sedarch.io.surface_names import (  # noqa: F401
    SURFACE_KEYWORD, SURFACE_STDV_KEYWORD, BATHYMETRY_NAME, surface_name,
    layer_surface_name)
from sedarch.io import toml as _toml
from sedarch.io.toml_input import (
    _Writer, _copy, InputError, has_extension, NUM, STR, TABLE_K, GRID,
    BOOL01, ENUM, HEADERS)

F32 = np.float32
VERSION = 'Rev. 1.0'


def layer_surface_stdv_name(ilay: int, time) -> str:
    return layer_surface_name(ilay, time) + '_STDV'


def err(*args):
    print(*args, file=sys.stderr)


# ----------------------------------------------------------------- reading

def convert_value(mod):
    """(ok, value)"""
    if not mod or rank_used_data(mod)[0] > 0:
        return False, None
    return True, F32(mod[0][0, 0, 0])


def convert_vec(mod):
    """(ok, vec); a repeated single value gives a vector of the values,
    but ok is False (vec may be set when not ok)"""
    if not mod:
        return False, None
    r, nx, ny, nz, nw = rank_used_data(mod)
    if r <= 1:
        return True, mod[0][:, 0, 0].copy()
    if nz == 1 and ny == 1 and nx == 1:
        return False, np.array([m[0, 0, 0] for m in mod], F32)
    return False, None


def convert_grid(mod):
    if not mod:
        return False, None
    r, nx, ny, nz, nw = rank_used_data(mod)
    if r <= 2:
        return True, mod[0][:, :, 0].copy()
    if nz == 1 and ny == 1:
        lay = np.zeros((nx, nw), F32)
        for i in range(nw):
            lay[:, i] = mod[i][:, 0, 0]
        return True, lay
    return False, None


def convert_volume(mod):
    if not mod:
        return False, None
    r, nx, ny, nz, nw = rank_used_data(mod)
    if r <= 3:
        return True, mod[0].copy()
    if nz == 1:
        vol = np.zeros((nx, ny, nw), F32)
        for i in range(nw):
            vol[:, :, i] = mod[i][:, :, 0]
        return True, vol
    return False, None


class Reader:
    """A grid file (or keyword text) read keyword by keyword"""

    def __init__(self, path, text=None):
        self.path = str(path)
        self.r = GridReader(self.path, text)
        self.ok = self.r.ok

    def reset(self):
        if self.ok:
            self.r.reset()

    def close(self):
        pass

    def advance_to_equal(self):
        if not self.ok:
            return None
        return self.r.advance_to_equal()

    def find_keywords(self):
        """(keywords, number of times each occurs), from the beginning"""
        self.reset()
        keys, counts = [], []
        while True:
            k = self.advance_to_equal()
            if k is None:
                break
            if k in keys:
                counts[keys.index(k)] += 1
            else:
                keys.append(k)
                counts.append(1)
        return keys, counts

    def seek_keyword(self, keyword) -> bool:
        while True:
            k = self.advance_to_equal()
            if k is None:
                return False
            if k == keyword:
                return True

    def read_raw_data(self):
        """(ok, mod)"""
        if not self.ok:
            return False, []
        mod = self.r.read_raw_data()
        if mod is None:
            return False, []
        return True, mod

    def read_raw_strings(self):
        if not self.ok:
            return []
        s = self.r.read_raw_strings()
        return s if s is not None else []

    def read_next_key_val(self):
        """(keyword, model, strings) of the next keyword, or None"""
        k = self.advance_to_equal()
        if k is None:
            return None
        if self.r.next_is_number():
            ok, mod = self.read_raw_data()
            if not ok:
                return None
            return k, mod, []
        s = self.r.read_raw_strings()
        if s is None:
            return None
        return k, [], s

    def read_data(self, keyword, repetitions=True):
        """(ok, mod): all occurrences of keyword from here (repetitions) or
        the next one"""
        mod = []
        if not repetitions:
            if not self.seek_keyword(keyword):
                err(f"WARNING: Unable to find keyword '{keyword}'")
                return False, mod
            ok, mod = self.read_raw_data()
            if not ok:
                err(f"WARNING: Unable to read '{keyword}'")
                return False, mod
            return True, mod
        ntimes = 0
        while self.seek_keyword(keyword):
            ok, app = self.read_raw_data()
            if not ok:
                err(f"WARNING: Unable to read '{keyword}'")
                return False, mod
            if not append_data(mod, app):
                err(f"ERROR: Unable to append '{keyword}'")
                return False, mod
            ntimes += 1
        if ntimes == 0:
            err(f"WARNING: Unable to find keyword '{keyword}'")
            return False, mod
        return True, mod

    def read_float(self, keyword):
        """(ok, value) of the next occurrence (value None if not ok)"""
        self.seek_keyword(keyword)
        ok, mod = self.read_raw_data()
        return convert_value(mod)

    def read_vec(self, keyword, repetitions=True):
        _, mod = self.read_data(keyword, repetitions)
        return convert_vec(mod)

    def read_grid(self, keyword, repetitions=True):
        _, mod = self.read_data(keyword, repetitions)
        return convert_grid(mod)

    def read_volume(self, keyword, repetitions=True):
        _, mod = self.read_data(keyword, repetitions)
        return convert_volume(mod)


# ----------------------------------------------------------------- writing

def clear_file(path) -> bool:
    return _gw.clear_file(path)


def write_float(path, keyword, val):
    return _gw.write_float(path, keyword, F32(val))


def write_vec(path, keyword, vec):
    return _gw.write_vec(path, keyword, np.asarray(vec, F32))


def write_grid(path, keyword, lay):
    return _gw.write_grid(path, keyword, np.asarray(lay, F32))


def write_volume(path, keyword, vol, ascolumn=False):
    return _gw.write_volume(path, keyword, np.asarray(vol, F32), ascolumn)


def write_string(path, keyword, s):
    return _gw.write_string(path, keyword, s)


def text_strings(keyword, strs, ascolumn=False):
    s = f'{keyword} = ' if keyword else ''
    for st in strs:
        s += f'"{st}"' + ('\n' if ascolumn else ' ')
    s += '\n'
    if not ascolumn:
        s += '\n'
    return s


def write_strings(path, keyword, strs, ascolumn=False):
    if _gridb.is_gridb_path(path):
        return _gridb.write_strings(path, keyword, strs, ascolumn)
    return _gw._append(path, text_strings(keyword, strs, ascolumn))


def append_text(path, text):
    with open(path, 'a', encoding='latin-1', newline='') as f:
        f.write(text)


def is_gridb_path(path) -> bool:
    return _gridb.is_gridb_path(path)


def copy_grid_file(src, dst):
    """Copy a grid file, as text or binary as the names say; error text or
    None"""
    bin_in, bin_out = is_gridb_path(src), is_gridb_path(dst)
    try:
        if bin_in:
            text = _gridb.gridb_to_text(src)
        else:
            with open(src, 'rb') as f:
                text = f.read().decode('latin-1')
    except (OSError, _gridb.GridbError) as e:
        return f"unable to open '{src}'" if isinstance(e, OSError) else str(e)
    try:
        if bin_in == bin_out:
            with open(src, 'rb') as fi, open(dst, 'wb') as fo:
                fo.write(fi.read())
            return None
        if bin_out:
            _gridb.gridb_from_text(text, dst)
            return None
        with open(dst, 'w', encoding='latin-1') as fo:
            fo.write(text)
    except (OSError, _gridb.GridbError):
        return f"unable to write '{dst}'"
    return None


# ------------------------------------------------------- parameter files

ROCKPROPS, WELLS, FITDEPTH, REGRID = range(4)


def toml_params_to_keywords(path, kind) -> str:
    """Keyword text of a SedArchPostPro parameter file; InputError on error"""
    try:
        root = _toml.parse_file(path)
    except _toml.TomlError as e:
        raise InputError(str(e))
    w = _Writer('')
    w.check_geom = False  # Parameter grids are checked by the tools
    w.merge_includes(root)
    if kind == ROCKPROPS:
        w.check_keys(root, '', {'sediment'})
        s = root.find('sediment')
        if s is None or not s.is_array() or not s.table_array:
            w.fail(s if s is not None else root, 'give one [[sediment]] '
                   'table per sediment type, in SED1, SED2, ... order')
        for i, item in enumerate(s.items):
            n = str(i + 1)
            specs = [('porosity_0', '', NUM, None),
                     ('porosity_1000', '', NUM, None),
                     ('perm_0', '', NUM, None), ('perm_1000', '', NUM, None),
                     ('perm_ratio', '', NUM, None)]
            kws = ['POR' + n + '_0', 'POR' + n + '_1000', 'PERM' + n + '_0',
                   'PERM' + n + '_1000', 'PERMRATIO' + n]
            t = _copy(item)
            w.merge_includes(t)
            w.check_keys(t, 'sediment', {sp[0] for sp in specs})
            for sp, kw in zip(specs, kws):
                v = t.find(sp[0])
                if v is None:
                    w.fail(t, f'[[sediment]] {n} needs {sp[0]}')
                w.write_key(sp, v, kw)
    elif kind == WELLS:
        w.write_table(root, '', [('wells', 'XYWELLS', TABLE_K, None)])
    elif kind == FITDEPTH:
        w.write_table(root, '', [
            ('present_top', 'PRESENT_TOP', GRID, None),
            ('present_base', 'PRESENT_BASE', GRID, None),
            ('present_isopach', 'PRESENT_ISOPACH', GRID, None),
            ('overburden_top', 'OVBD_TOP', NUM, None),
            ('overburden_thickness', 'OVBD_THICK', NUM, None)])
    elif kind == REGRID:
        w.write_table(root, '', [
            ('property', 'PROPERTY', STR, None),
            ('multiplicity', 'MULTIPLICITY', NUM, None),
            ('horizontalize', 'HORIZONTALIZE', BOOL01, None),
            ('cell_thickness', 'CELLTHICK', NUM, None),
            ('empty_value', 'EMPTYVALUE', NUM, None),
            ('headers', 'HEADERS', ENUM, HEADERS)])
    return w.text()


def param_file_text(path, kind):
    """(ok, keyword text) of a parameter file; not ok if the path is empty
    or missing (the caller reports that) or, with a message, if it is not a
    valid .toml file"""
    if not path or not os.path.exists(path):
        return False, ''
    if not has_extension(path, '.toml'):
        err(f"ERROR: Parameter file '{path}' is not a .toml file (parameter "
            'files are TOML files, see FILE_FORMATS.md)')
        return False, ''
    try:
        return True, toml_params_to_keywords(path, kind)
    except InputError as e:
        err(f'ERROR: {e}')
        return False, ''


def fmt_stream(v) -> str:
    """A float in the default stream format (%g, 6 digits)"""
    return fmt_g(F32(v))
