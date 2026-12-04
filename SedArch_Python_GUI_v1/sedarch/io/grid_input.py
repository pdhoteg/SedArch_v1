"""Keyword registry: reads grid files (with INCLUDE) into variables.

A variable is registered with a keyword, a data type, an action for when
the keyword occurs again, and a reference (object, attribute name).
"""

from __future__ import annotations

import os
import sys

import numpy as np

from . import grid_data as gd
from .grid_reader import GridReader
from .toml_input import has_extension, toml_run_to_keywords, InputError

F32 = np.float32

# Data types
VALUE, VECTOR, GRID, VOLUME, GRIDDATA, COORD, CURVE, CURVELIST, TABLELIST, \
    STRING, VSTRING = range(11)

# Re-read actions
IGNORE, OVERWRITE, OVERHALT, OVERLAST, APPEND, APPHALT, ERROR = range(7)

NPOS = -1


class _Variable:
    __slots__ = ('name', 'iswild', 'dtype', 'rank', 'obj', 'attr',
                 'rereadaction', 'numoccurr')

    def __init__(self, name, dtype, rank, obj, attr, action):
        self.name = name
        self.iswild = GridInput.is_valid_wild_name(name)
        self.dtype = dtype
        self.rank = rank
        self.obj = obj
        self.attr = attr
        self.rereadaction = action
        self.numoccurr = 0

    def get(self):
        return getattr(self.obj, self.attr)

    def set(self, v):
        setattr(self.obj, self.attr, v)


_RANKS = {VALUE: 0, VECTOR: 1, GRID: 2, VOLUME: 3, CURVE: 2, CURVELIST: 2,
          TABLELIST: 2, STRING: 0, VSTRING: 1}


def _canonical(path):
    try:
        p = os.path.realpath(path, strict=True)
    except (OSError, TypeError):
        try:
            if not os.path.exists(path):
                return None
            p = os.path.realpath(path)
        except OSError:
            return None
    return p


class GridInput:
    def __init__(self, filepath: str, err=sys.stderr):
        self.readerstack: list[GridReader] = []
        self.regvars: list[_Variable] = []
        can_path = _canonical(filepath)
        if can_path is None:
            print(f"ERROR: Input file '{filepath}' not found", file=err)
            print('       Path must be relative to current path: '
                  f"'{os.getcwd()}'", file=err)
            raise SystemExit(-1)
        self.wsc_rp = bool(os.environ.get('WSC_RP'))
        if self.wsc_rp:
            self.parentstr = _canonical(os.path.dirname(filepath) or '.')
            print('  NOTE: WSC_RP is set. Therefore, relative paths of OUTPUT '
                  'and INCLUDE files will be relative to \n'
                  '        the directory of the input file: '
                  f"'{self.parentstr}'", file=err)
        else:
            self.parentstr = ''
            print('  NOTE: Relative paths of OUTPUT and INCLUDE files will be '
                  'relative to \n        the current working directory: '
                  f"'{os.getcwd()}'", file=err)
        if not has_extension(filepath, '.toml'):
            print(f"ERROR: Input file '{filepath}' is not a .toml file.\n"
                  '       SedArch run files are TOML files (see '
                  'FILE_FORMATS.md)', file=err)
            raise SystemExit(-1)
        try:
            text = toml_run_to_keywords(filepath, self.parentstr)
        except InputError as e:
            print(f'ERROR: {e}', file=err)
            raise SystemExit(-1)
        self.keyword_text = text
        reader = GridReader(can_path, text)
        self.readerstack.append(reader)
        print(f'Opened file "{can_path}"', file=err)

    # Registration

    def register(self, keyword, action, dtype, obj, attr) -> bool:
        if self.find_registered_variable(keyword)[0] < len(self.regvars):
            return False
        self.regvars.append(_Variable(keyword, dtype, _RANKS[dtype], obj,
                                      attr, action))
        return True

    def unregister_variable_at(self, ipos) -> bool:
        if ipos >= len(self.regvars):
            return False
        del self.regvars[ipos]
        return True

    def registered_variable_name_at(self, ipos) -> str:
        if ipos < 0 or ipos >= len(self.regvars):
            return ''
        return self.regvars[ipos].name

    def parent_string(self) -> str:
        return self.parentstr

    # Reading

    def read(self, haltfunc, err=sys.stderr):
        """Read registered variables until a halt. Returns (ok, more)."""
        more = False
        rd = self.readerstack[-1]
        if rd.linenum != 0:
            print(f'  Resuming read {rd.file_name()}', file=err)
        else:
            print(f'  Starting read {rd.file_name()}', file=err)
        newinclude = True
        while newinclude:
            reader = self.readerstack[-1]
            newinclude = False
            while True:
                keyword = reader.advance_to_equal()
                if keyword is None:
                    break
                newinclude = False
                if keyword == 'INCLUDE':
                    if reader.next_is_number():
                        print('ERROR: INCLUDE directive not followed by file '
                              'name', file=err)
                        raise SystemExit(-1)
                    strs = reader.read_raw_strings() or []
                    if not strs:
                        print('ERROR: Unable to read INCLUDE filename',
                              file=err)
                        raise SystemExit(-1)
                    if len(strs) > 1:
                        print('ERROR: Multiple strings for INCLUDE filename '
                              'or missing quotes', file=err)
                        raise SystemExit(-1)
                    if not self.open_include(strs[0], err):
                        raise SystemExit(-1)
                    newinclude = True
                    more = True
                    break
                print(f"  '{keyword}'", end='', file=err)
                iposvar, isuf = self.find_registered_variable(keyword)
                ipos_halting = iposvar
                if iposvar < len(self.regvars):
                    var = self.regvars[iposvar]
                    if var.numoccurr > 0:
                        a = var.rereadaction
                        if a == IGNORE:
                            print(f" Ignoring recurrence of '{var.name}'",
                                  end='', file=err)
                            self.unregister_variable_at(iposvar)
                            continue
                        elif a == OVERWRITE:
                            print(f" Overreading '{var.name}'", end='',
                                  file=err)
                            self.clear_data_at(iposvar)
                        elif a == OVERHALT:
                            print(f" Overreading and pausing '{var.name}'",
                                  end='', file=err)
                            more = True
                            self.clear_data_at(iposvar)
                        elif a == APPEND:
                            print(f" Appending '{var.name}'", end='',
                                  file=err)
                        elif a == APPHALT:
                            print(f" Appending and pausing '{var.name}'",
                                  end='', file=err)
                            more = True
                        elif a == ERROR:
                            print(f"  ERROR: Variable '{var.name}' not "
                                  'allowed to appear more than once in group',
                                  file=err)
                            return False, more
                    print(' Reading', file=err)
                    var.numoccurr += 1
                else:
                    print(' Keyword not recognized, skipping', file=err)
                    continue
                a = var.rereadaction
                append = a in (APPEND, APPHALT, OVERLAST)
                halt = a in (OVERHALT, APPHALT)
                layerdone = False
                if halt:
                    layerdone = haltfunc(self, iposvar)
                if reader.next_is_number():
                    model = reader.read_raw_data()
                    if model is None:
                        model = []
                    iposdim = isuf - 1
                    if a == OVERLAST:
                        iposdim = self.high_dim_at(iposvar) - 1
                    self.append_to_variable_at(iposvar, model, append, iposdim,
                                               err)
                else:
                    strs = reader.read_raw_strings()
                    if strs is None:
                        strs = []
                    self.append_strings_at(iposvar, strs, err)
                if layerdone:
                    return True, True
            if not newinclude:
                print(f"Leaving file '{self.readerstack[-1].file_name()}",
                      file=err)
                self.readerstack.pop()
                if not self.readerstack:
                    return False, more
                newinclude = True
        return True, False

    @staticmethod
    def rel_path(filestr: str, parentstr: str) -> str:
        """A path relative to parentstr (or the current folder)"""
        if not filestr:
            return filestr
        if os.path.isabs(filestr):
            return filestr
        if not parentstr:
            return _weakly_canonical(filestr)
        return os.path.join(parentstr, filestr)

    def open_include(self, incname, err=sys.stderr) -> bool:
        fullname = self.rel_path(incname, self.parent_string())
        can_path = _canonical(fullname)
        if can_path is None:
            print(f"ERROR: Include file '{incname}' not found", file=err)
            if self.wsc_rp:
                print('       Path must be either absolute or relative to\n'
                      '       the directory of the input file: '
                      f"'{self.parent_string()}'", file=err)
            else:
                print('       Path must be either absolute or relative to\n'
                      f"       the current path: '{os.getcwd()}'", file=err)
            print('No such file or directory', file=err)
            return False
        for r in self.readerstack:
            if r.path() == can_path:
                print(f"ERROR: Include file '{can_path}' produces a circular "
                      'nested inclusion', file=err)
                return False
        print(f"Reading include file '{can_path}'", file=err)
        reader = GridReader(can_path)
        if not reader.ok:
            print(f"ERROR: Unable to open include file '{can_path}'",
                  file=err)
            return False
        self.readerstack.append(reader)
        return True

    def find_registered_variable(self, name):
        """(position, numerical suffix of a wildcard)"""
        for ipos, var in enumerate(self.regvars):
            if var.iswild:
                ok, isuf = self.match_wild(name, var.name)
                if ok:
                    return ipos, isuf
                if name == var.name:
                    return ipos, 0
            elif name == var.name:
                return ipos, 0
        return len(self.regvars), 0

    def _pos(self, key):
        if isinstance(key, str):
            return self.find_registered_variable(key)[0]
        return key

    def append_to_variable_at(self, ipos, mod, append, iposdim, err):
        var = self.regvars[ipos]
        irank, nx, ny, nz, nw = gd.rank_used_data(mod)
        if irank > var.rank:
            print('ERROR: Attempting to append model of higher rank than '
                  'variable', file=err)
            return False
        dt = var.dtype
        if dt == VALUE:
            val = gd.convert_value(mod)
            if val is None:
                print('ERROR (0): Incompatible dimensions assigning values '
                      f'to {var.name}', file=err)
                return False
            var.set(val)
        elif dt == VECTOR:
            if append:
                val = gd.convert_value(mod)
                if val is None:
                    print('ERROR (1): Incompatible dimensions appending '
                          f'values to {var.name}', file=err)
                    return False
                if iposdim != NPOS:
                    if iposdim >= self.high_dim_at(ipos):
                        self.resize_high_dim_at(ipos, iposdim + 1)
                    var.get()[iposdim] = val
                else:
                    var.get()[-1] = val
            else:
                vec = gd.convert_vec(mod)
                if vec is None:
                    print('ERROR (2): Incompatible dimensions assigning '
                          f'values to {var.name}', file=err)
                    return False
                var.set(vec)
        elif dt == GRID:
            if var.numoccurr <= 1:
                var.set(gd.resize(var.get(), (nx, 0)))
            if append:
                vec = gd.convert_vec(mod)
                if vec is None:
                    print('ERROR (3): Incompatible dimensions appending '
                          f'values to {var.name}', file=err)
                    return False
                if iposdim != NPOS:
                    if iposdim >= self.high_dim_at(ipos):
                        self.resize_high_dim_at(ipos, iposdim + 1)
                    var.get()[:, iposdim] = vec
                else:
                    m = var.get()
                    m = gd.resize(m, (m.shape[0], m.shape[1] + 1))
                    m[:, -1] = vec
                    var.set(m)
            else:
                lay = gd.convert_grid(mod)
                if lay is None:
                    print('ERROR (4): Incompatible dimensions assigning '
                          f'values to {var.name}', file=err)
                    return False
                var.set(lay)
        elif dt == VOLUME:
            if var.numoccurr == 1:
                var.set(gd.resize(var.get(), (nx, ny, 1)))
            if append:
                lay = gd.convert_grid(mod)
                if lay is None:
                    print('ERROR (5): Incompatible dimensions appending '
                          f'values to {var.name}', file=err)
                    return False
                if iposdim != NPOS:
                    if iposdim >= self.high_dim_at(ipos):
                        self.resize_high_dim_at(ipos, iposdim + 1)
                    v = var.get()
                    if lay.shape != v.shape[:2]:
                        print('ERROR (6): Incompatible dimensions assigning '
                              f'values to {var.name}', file=err)
                        return False
                    v[:, :, iposdim] = lay
                else:
                    v = var.get()
                    v = gd.resize(v, (v.shape[0], v.shape[1], v.shape[2] + 1))
                    v[:, :, -1] = lay
                    var.set(v)
            else:
                vol = gd.convert_volume(mod)
                if vol is None:
                    print('ERROR (7): Incompatible dimensions assigning '
                          f'values to {var.name}', file=err)
                    return False
                var.set(vol)
        elif dt == CURVE:
            if append:
                print(f'ERROR: Cannot append curve to {var.name}', file=err)
                return False
            cur = gd.convert_curve(mod)
            if cur is None:
                print('ERROR (8): Incompatible dimensions assigning values '
                      f'to {var.name}', file=err)
                return False
            var.set(cur)
        elif dt == CURVELIST:
            if append:
                cur = gd.convert_curve(mod)
                if cur is None:
                    print('ERROR (9): Incompatible dimensions appending '
                          f'values to {var.name}', file=err)
                    return False
                if iposdim != NPOS:
                    if iposdim >= self.high_dim_at(ipos):
                        self.resize_high_dim_at(ipos, iposdim + 1)
                    var.get()[iposdim] = cur
                else:
                    var.get()[-1] = cur
            else:
                vcur = gd.convert_curve_list(mod)
                if vcur is None:
                    print('ERROR (10): Incompatible dimensions assigning '
                          f'values to {var.name}', file=err)
                    return False
                var.set(vcur)
        elif dt == TABLELIST:
            if append:
                lay = gd.convert_grid(mod)
                if lay is None:
                    print('ERROR (11): Incompatible dimensions appending '
                          f'values to {var.name}', file=err)
                    return False
                if iposdim != NPOS:
                    if iposdim >= self.high_dim_at(ipos):
                        self.resize_high_dim_at(ipos, iposdim + 1)
                    var.get()[iposdim] = lay
                else:
                    var.get()[-1] = lay
            else:
                vtab = gd.convert_table_list(mod)
                if vtab is None:
                    print('ERROR (12): Incompatible dimensions assigning '
                          f'values to {var.name}', file=err)
                    return False
                var.set(vtab)
        else:
            print('ERROR: Attempting to append string to numerical variable',
                  file=err)
            return False
        return True

    def append_strings_at(self, ipos, strings, err):
        var = self.regvars[ipos]
        if var.dtype == STRING:
            if not strings:
                return False
            if len(strings) > 1:
                print('ERROR: Attempt to read multiple strings into '
                      'single-string variable', file=err)
                return False
            var.set(strings[0])
        elif var.dtype == VSTRING:
            if not strings:
                return False
            var.set(list(strings))
        else:
            print('ERROR: Attempting to append variable to string', file=err)
            return False
        return True

    def resize_high_dim_at(self, key, num) -> bool:
        ipos = self._pos(key)
        if ipos >= len(self.regvars):
            return False
        var = self.regvars[ipos]
        v = var.get()
        dt = var.dtype
        if dt == VECTOR:
            var.set(gd.resize(v, (num,)))
        elif dt == GRID:
            var.set(gd.resize(v, (v.shape[0], num)))
        elif dt == VOLUME:
            var.set(gd.resize(v, (v.shape[0], v.shape[1], num)))
        elif dt == CURVELIST:
            var.set((v + [gd.empty_curve() for _ in range(num - len(v))])
                    [:num])
        elif dt == TABLELIST:
            var.set((v + [gd.empty_grid() for _ in range(num - len(v))])
                    [:num])
        else:
            return False
        return True

    def high_dim_at(self, key) -> int:
        ipos = self._pos(key)
        if ipos >= len(self.regvars):
            return NPOS
        var = self.regvars[ipos]
        v = var.get()
        dt = var.dtype
        if dt in (VALUE, CURVE, STRING):
            return 1
        if dt == VECTOR:
            return v.shape[0]
        if dt == GRID:
            return v.shape[1]
        if dt == VOLUME:
            return v.shape[2]
        if dt in (CURVELIST, TABLELIST, VSTRING):
            return len(v)
        return NPOS

    def clear_data_at(self, key) -> bool:
        ipos = self._pos(key)
        if ipos >= len(self.regvars):
            return False
        var = self.regvars[ipos]
        dt = var.dtype
        if dt == VALUE:
            var.set(F32(0))
        elif dt == VECTOR:
            var.set(gd.empty_vec())
        elif dt == GRID:
            var.set(gd.empty_grid())
        elif dt == VOLUME:
            var.set(gd.empty_volume())
        elif dt == CURVE:
            var.set(gd.empty_curve())
        elif dt in (CURVELIST, TABLELIST, VSTRING):
            var.set([])
        elif dt == STRING:
            var.set('')
        else:
            return False
        return True

    def num_occurr_at(self, key) -> int:
        ipos = self._pos(key)
        if ipos >= len(self.regvars):
            return 0  # Unregistered (ignored recurrence)
        return self.regvars[ipos].numoccurr

    def copy_variable(self, namefm, nameto) -> bool:
        fm = self.regvars[self._pos(namefm)]
        to = self.regvars[self._pos(nameto)]
        if fm.dtype != VALUE:
            return False
        to.set(fm.get())
        return True

    @staticmethod
    def is_valid_wild_name(test: str) -> bool:
        if not test:
            return False
        c0 = test[0]
        if not (_isalpha(c0) or c0 in '_*'):
            return False
        has_wild = False
        for c in test:
            if not (_isalnum(c) or c in '_*#'):
                return False
            if c in '*#':
                if has_wild:
                    return False
                has_wild = True
        return has_wild

    @staticmethod
    def match_wild(test: str, wild: str):
        """(match, numerical suffix) with "*" for any or "#" for digits"""
        ia = wild.find('*')
        inum = wild.find('#')
        if ia >= 0 and inum >= 0:
            return False, 0
        if ia < 0 and inum < 0:
            return wild == test, 0
        if ia >= 0:
            tail = len(test) - (len(wild) - ia + 1)
            ok = wild[:ia] == test[:ia] and tail >= 0 and \
                wild[ia + 1:] == test[tail:]
            return ok, 0
        start = len(test) - (len(wild) - inum) + 1
        if wild[:inum] != test[:inum]:
            return False, 0
        if start > len(test) or start < 0:
            return False, 0
        if wild[inum + 1:] != test[start:]:
            return False, 0
        n = len(test) - (len(wild) - inum + 1)
        num = test[inum:] if n < 0 else test[inum:inum + n]
        if not num or not all('0' <= c <= '9' for c in num):
            return False, 0
        return True, int(num)


def _isalpha(c):
    return c.isascii() and c.isalpha()


def _isalnum(c):
    return c.isascii() and c.isalnum()


def _weakly_canonical(p):
    return os.path.normpath(os.path.abspath(p))
