"""Export of SedArch results for ParaView and other programs.

A result (.grid or .gridb) is exported, chosen by the output name:
  .pvd  ParaView time series: one VTK structured grid (.vts) per time step
        in the folder <name>_vts/, with the layers deposited until then
        (surfaces as eroded at that time) and a sea-level plane
  .vts  VTK structured grid of the final state (all layers)
  .nc   NetCDF (classic 64-bit offset format, CF conventions) with all time
        steps: the surface and the maps of each step, the final (eroded)
        horizons and layer thicknesses

In the VTK grids the points are the grid nodes of the surfaces, from the
bathymetry (k = 0) up; cell k lies between surfaces k and k + 1 and holds the
layer deposited in step k + 1. Cell values are the means of the four node
values of the layer, plus THICKNESS, DEPOSITION_TIME, LAYER and, with
sediment fractions, DOMINANT_SED (1 = SED1, ...) and MEAN_DIAMETER (mm).
Point data holds the ELEVATION. Before the first step (time step 0) the grid
is the bathymetry with the base fractions.

Coordinates are world coordinates (XORIGIN, YORIGIN, ROTATION clockwise in
degrees, CELLSIDE). Values are little-endian (VTK) or big-endian (NetCDF).
"""
from __future__ import annotations

import math
import os
import struct

import numpy as np

from .gridio import Reader, SURFACE_KEYWORD, convert_value, convert_vec, \
    convert_grid, F32

NAN32 = F32('nan')


class ResultSteps:
    """Time steps of a SedArch result"""

    def __init__(self):
        self.title = ''
        self.diameters = np.zeros(0, F32)
        self.cellside = 100.0
        self.xorigin = 0.0
        self.yorigin = 0.0
        self.rotation = 0.0
        self.nx = 0
        self.ny = 0
        self.time = []      # per step (float values)
        self.sealevel = []
        self.surface = []   # per step, (nx, ny)
        self.names = []     # maps of the steps, in first-seen order
        self.maps = []      # per step: name -> (nx, ny)


class ExportError(Exception):
    pass


def _fmt(v):
    return '%.9g' % v


def _fmt_f(v):
    return '%.7g' % v


def _xml(s):
    return (s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('"', '&quot;'))


def read_result_steps(path) -> ResultSteps:
    if not os.path.exists(path):
        raise ExportError(f"result file '{path}' not found")
    reader = Reader(path)
    if not reader.ok:
        raise ExportError(f"cannot read result file '{path}'")
    r = ResultSteps()
    while True:
        kv = reader.read_next_key_val()
        if kv is None:
            break
        key, mod, svals = kv
        if key == 'TITLE':
            r.title = ' '.join(svals)
            continue
        if key == 'SED_DIAMETERS':
            _, v = convert_vec(mod)
            if v is not None:
                r.diameters = v
            continue
        if key in ('CELLSIDE', 'XORIGIN', 'YORIGIN', 'ROTATION'):
            ok, v = convert_value(mod)
            if ok:
                setattr(r, key.lower(), float(v))
            continue
        if key == 'TIME':
            ok, v = convert_value(mod)
            if not ok:
                raise ExportError(f"bad TIME in '{path}'")
            r.time.append(float(v))
            r.sealevel.append(0.0)
            r.surface.append(None)
            r.maps.append({})
            continue
        if not r.time:
            continue
        if key == 'SEALEVEL':
            ok, v = convert_value(mod)
            if ok:
                r.sealevel[-1] = float(v)
            continue
        if not mod:
            continue
        ok, g = convert_grid(mod)
        if not ok or g.size < 1:
            continue
        if key == SURFACE_KEYWORD:
            if r.nx == 0:
                r.nx, r.ny = g.shape
            r.surface[-1] = g
            continue
        r.maps[-1][key] = g
        if key not in r.names:
            r.names.append(key)
    if not r.time:
        raise ExportError(f"'{path}' is not a SedArch result (no TIME)")
    for t, s in zip(r.time, r.surface):
        if s is None or s.size == 0:
            raise ExportError(f"'{path}': no surface at TIME = {_fmt(t)}")
        if s.shape != (r.nx, r.ny):
            raise ExportError(f"'{path}': the surface at TIME = {_fmt(t)} "
                              'has another size than the bathymetry')
    keep = []
    for name in r.names:
        if all(name not in m or m[name].shape == (r.nx, r.ny)
               for m in r.maps):
            keep.append(name)
        else:
            for m in r.maps:
                m.pop(name, None)
    r.names = keep
    return r


def is_export_path(path) -> bool:
    return os.path.splitext(path)[1].lower() in ('.pvd', '.vts', '.nc')


# --------------------------------------------------------------- geometry

def node_xy(r):
    """World x, y of the nodes, index ix + nx * iy (float64)"""
    rot = -r.rotation * math.pi / 180.0
    c, s = math.cos(rot), math.sin(rot)
    iy, ix = np.mgrid[0:r.ny, 0:r.nx]
    ix = ix.ravel().astype(np.float64)
    iy = iy.ravel().astype(np.float64)
    x = (ix * c - iy * s) * r.cellside + r.xorigin
    y = (ix * s + iy * c) * r.cellside + r.yorigin
    return x, y


def eroded_surfaces(r, last):
    z = [None] * (last + 1)
    z[last] = r.surface[last]
    for k in range(last - 1, -1, -1):
        z[k] = np.minimum(r.surface[k], z[k + 1])
    return z


def cell_means(g):
    """Means of the finite corner values of every cell (cx, cy)"""
    nx, ny = g.shape
    ix = np.arange(max(nx - 1, 1))
    iy = np.arange(max(ny - 1, 1))
    ix1 = np.minimum(ix + 1, nx - 1)
    iy1 = np.minimum(iy + 1, ny - 1)
    v = [g[ix][:, iy], g[ix1][:, iy], g[ix][:, iy1], g[ix1][:, iy1]]
    s = np.zeros(v[0].shape, np.float64)
    n = np.zeros(v[0].shape, np.int64)
    for a in v:
        fin = np.isfinite(a)
        s = s + np.where(fin, a.astype(np.float64), 0.0)
        n += fin
    with np.errstate(invalid='ignore', divide='ignore'):
        m = (s / n).astype(F32)
    return np.where(n > 0, m, NAN32)


def num_seds(r):
    n = 0
    while 'SED' + str(n + 1) in r.names:
        n += 1
    return n


# ----------------------------------------------------------------- VTK

def _cells(a):
    """Cell values (cx, cy) in VTK order (i fastest)"""
    return np.asarray(a).T.ravel()


def write_file(path, data: bytes):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    try:
        with open(path, 'wb') as f:
            f.write(data)
    except OSError:
        raise ExportError(f"cannot write '{path}'")


def write_vts(path, g):
    """g: dict nx, ny, nz, points (float64 array), point (list of (name,
    type, bytes)), cell (same), field (list of (name, value))"""
    extent = f"0 {g['nx'] - 1} 0 {g['ny'] - 1} 0 {g['nz'] - 1}"
    h = []
    data = bytearray()
    offset = 0

    def tag(name, typ, ncomp, b):
        nonlocal offset
        s = f'        <DataArray type="{typ}" Name="{_xml(name)}"'
        if ncomp > 1:
            s += f' NumberOfComponents="{ncomp}"'
        s += f' format="appended" offset="{offset}"/>\n'
        h.append(s)
        data.extend(struct.pack('<Q', len(b)))
        data.extend(b)
        offset += 8 + len(b)

    h.append('<?xml version="1.0"?>\n'
             '<VTKFile type="StructuredGrid" version="1.0" '
             'byte_order="LittleEndian" header_type="UInt64">\n'
             f'  <StructuredGrid WholeExtent="{extent}">\n')
    if g['field']:
        h.append('    <FieldData>\n')
        for name, v in g['field']:
            h.append(f'      <DataArray type="Float64" Name="{_xml(name)}" '
                     f'NumberOfTuples="1" format="ascii">{_fmt_f(v)}'
                     '</DataArray>\n')
        h.append('    </FieldData>\n')
    h.append(f'    <Piece Extent="{extent}">\n')
    pd = g['point']
    h.append('      <PointData' + (f' Scalars="{_xml(pd[0][0])}"' if pd
                                   else '') + '>\n')
    for a in pd:
        tag(a[0], a[1], 1, a[2])
    h.append('      </PointData>\n')
    h.append('      <CellData>\n')
    for a in g['cell']:
        tag(a[0], a[1], 1, a[2])
    h.append('      </CellData>\n')
    h.append('      <Points>\n')
    tag('Points', 'Float64', 3,
        np.asarray(g['points'], '<f8').tobytes())
    h.append('      </Points>\n')
    h.append('    </Piece>\n  </StructuredGrid>\n'
             '  <AppendedData encoding="raw">\n_')
    write_file(path, ''.join(h).encode('latin-1') + bytes(data) +
               b'\n  </AppendedData>\n</VTKFile>\n')


def _f32(name, v):
    return (name, 'Float32', np.asarray(v, '<f4').tobytes())


def _i32(name, v):
    return (name, 'Int32', np.asarray(v, '<i4').tobytes())


def state_grid(r, xy, last):
    """3D grid of the state at the end of step last (0: the bathymetry)"""
    z = eroded_surfaces(r, last)
    nz = last + 1
    pts = np.empty((nz, r.ny, r.nx, 3), np.float64)
    elev = np.empty((nz, r.ny, r.nx), F32)
    for k in range(nz):
        pts[k, :, :, 0] = xy[0].reshape(r.ny, r.nx)
        pts[k, :, :, 1] = xy[1].reshape(r.ny, r.nx)
        pts[k, :, :, 2] = z[k].T
        elev[k] = z[k].T
    g = {'nx': r.nx, 'ny': r.ny, 'nz': nz, 'points': pts.ravel(),
         'point': [_f32('ELEVATION', elev.ravel())], 'cell': [], 'field': []}

    cx, cy = max(r.nx - 1, 1), max(r.ny - 1, 1)
    ncz = max(nz - 1, 1)
    layer_of = [0 if last == 0 else k + 1 for k in range(ncz)]
    ix = np.arange(cx)
    iy = np.arange(cy)
    ix1 = np.minimum(ix + 1, r.nx - 1)
    iy1 = np.minimum(iy + 1, r.ny - 1)
    thick, dtime, layer = [], [], []
    for L in layer_of:
        if L == 0:
            t = np.zeros((cx, cy), F32)
        else:
            a, b = z[L], z[L - 1]
            s = a[ix][:, iy] - b[ix][:, iy]
            s = (s + a[ix1][:, iy]) - b[ix1][:, iy]
            s = (s + a[ix][:, iy1]) - b[ix][:, iy1]
            s = (s + a[ix1][:, iy1]) - b[ix1][:, iy1]
            t = s / F32(4)
        thick.append(_cells(t))
        dtime.append(np.full(cx * cy, F32(r.time[L]), F32))
        layer.append(np.full(cx * cy, L, np.int32))
    cellv = {}
    for name in r.names:
        parts = []
        for L in layer_of:
            m = r.maps[L]
            if name in m:
                parts.append(_cells(cell_means(m[name])))
            else:
                parts.append(np.full(cx * cy, NAN32, F32))
        cellv[name] = np.concatenate(parts)
    for name in r.names:
        g['cell'].append(_f32(name, cellv[name]))
    g['cell'].append(_f32('THICKNESS', np.concatenate(thick)))
    g['cell'].append(_f32('DEPOSITION_TIME', np.concatenate(dtime)))
    g['cell'].append(_i32('LAYER', np.concatenate(layer)))

    nsed = num_seds(r)
    if nsed > 0:
        ncell = cx * cy * ncz
        dom = np.zeros(ncell, np.int32)
        best = np.zeros(ncell, np.float64)
        tot = np.zeros(ncell, np.float64)
        sumd = np.zeros(ncell, np.float64)
        has_diam = r.diameters.size >= nsed
        for i in range(nsed):
            f = cellv['SED' + str(i + 1)]
            fin = np.isfinite(f)
            better = fin & (f.astype(np.float64) > best)
            best = np.where(better, f.astype(np.float64), best)
            dom = np.where(better, i + 1, dom).astype(np.int32)
            tot = tot + np.where(fin, f.astype(np.float64), 0.0)
            if has_diam:
                fd = (f * r.diameters[i]).astype(np.float64)
                sumd = sumd + np.where(fin, fd, 0.0)
        g['cell'].append(_i32('DOMINANT_SED', dom))
        if has_diam:
            with np.errstate(invalid='ignore', divide='ignore'):
                d = (sumd / tot).astype(F32)
            g['cell'].append(_f32('MEAN_DIAMETER',
                                  np.where(tot > 0.0, d, NAN32)))
    g['field'] = [('TIME', r.time[last]), ('SEALEVEL', r.sealevel[last])]
    return g


def sea_grid(r, xy, last):
    """Sea-level plane over the grid at the end of step last"""
    pts = []
    for j in (0, r.ny - 1):
        for i in (0, r.nx - 1):
            n = i + r.nx * j
            pts += [xy[0][n], xy[1][n], r.sealevel[last]]
    return {'nx': 2, 'ny': 2, 'nz': 1, 'points': np.array(pts, np.float64),
            'point': [], 'cell': [],
            'field': [('TIME', r.time[last]),
                      ('SEALEVEL', r.sealevel[last])]}


def export_vts(r, path):
    write_vts(path, state_grid(r, node_xy(r), len(r.time) - 1))


def export_pvd(r, path, every=1):
    xy = node_xy(r)
    stem = os.path.splitext(os.path.basename(path))[0]
    dirname = stem + '_vts'
    folder = os.path.join(os.path.dirname(path), dirname)
    nt = len(r.time)
    width = max(4, len(str(nt - 1)))
    every = max(every, 1)
    h = ['<?xml version="1.0"?>\n<VTKFile type="Collection" version="1.0" '
         'byte_order="LittleEndian">\n  <Collection>\n']
    for t in range(nt):
        if t % every != 0 and t != nt - 1:
            continue
        num = str(t).rjust(width, '0')
        fmodel = f'{stem}_{num}.vts'
        fsea = f'{stem}_sea_{num}.vts'
        write_vts(os.path.join(folder, fmodel), state_grid(r, xy, t))
        write_vts(os.path.join(folder, fsea), sea_grid(r, xy, t))
        h.append(f'    <DataSet timestep="{_fmt_f(r.time[t])}" part="0" '
                 f'file="{_xml(dirname + "/" + fmodel)}" name="model"/>\n')
        h.append(f'    <DataSet timestep="{_fmt_f(r.time[t])}" part="1" '
                 f'file="{_xml(dirname + "/" + fsea)}" name="sealevel"/>\n')
    h.append('  </Collection>\n</VTKFile>\n')
    write_file(path, ''.join(h).encode('latin-1'))


# --------------------------------------------------------------- NetCDF

NC_CHAR, NC_FLOAT, NC_DOUBLE = 2, 5, 6


def _pad(b: bytearray):
    while len(b) % 4:
        b.append(0)


def _name(b, s):
    e = s.encode('latin-1')
    b += struct.pack('>I', len(e)) + e
    _pad(b)


def _attrs(b, attrs):
    if not attrs:
        b += struct.pack('>II', 0, 0)
        return
    b += struct.pack('>II', 0x0C, len(attrs))
    for name, typ, val in attrs:
        _name(b, name)
        b += struct.pack('>I', typ)
        if typ == NC_CHAR:
            e = val.encode('latin-1')
            b += struct.pack('>I', len(e)) + e
        else:
            b += struct.pack('>I', len(val))
            for v in val:
                b += struct.pack('>f' if typ == NC_FLOAT else '>d', v)
        _pad(b)


def write_netcdf(path, dims, gattrs, nvars):
    """nvars: list of (name, dims, attrs, type, data bytes)"""
    vars_ = []
    for name, vd, attrs, typ, data in nvars:
        data = bytearray(data)
        if len(data) >= 0xFFFFFFFC:
            raise ExportError(f"NetCDF variable '{name}' is too large (4 GB)")
        _pad(data)
        vars_.append((name, vd, attrs, typ, data))

    def header(begins):
        b = bytearray(b'CDF\x02')
        b += struct.pack('>I', 0)
        b += struct.pack('>II', 0x0A, len(dims))
        for n, size in dims:
            _name(b, n)
            b += struct.pack('>I', size)
        _attrs(b, gattrs)
        b += struct.pack('>II', 0x0B, len(vars_))
        for i, (name, vd, attrs, typ, data) in enumerate(vars_):
            _name(b, name)
            b += struct.pack('>I', len(vd))
            for d in vd:
                b += struct.pack('>I', d)
            _attrs(b, attrs)
            b += struct.pack('>II', typ, len(data))
            b += struct.pack('>Q', begins[i])
        return b

    pos = len(header([0] * len(vars_)))
    begins = []
    for v in vars_:
        begins.append(pos)
        pos += len(v[4])
    b = header(begins)
    for v in vars_:
        b += v[4]
    write_file(path, bytes(b))


def export_netcdf(r, path):
    nt = len(r.time)
    xy = node_xy(r)
    z = eroded_surfaces(r, nt - 1)
    DX, DY, DT = 0, 1, 2
    dims = [('x', r.nx), ('y', r.ny), ('time', nt)]
    t = lambda n, s: (n, NC_CHAR, s)  # noqa: E731
    g = [t('Conventions', 'CF-1.8'), t('title', r.title),
         t('source', 'SedArch'),
         t('comment', 'x, y: distances along the grid axes from the grid '
           'origin; x_world, y_world: world coordinates. surface: surface at '
           'the end of each time step (step 0: bathymetry), as written; '
           'horizon: the same surface eroded by the later ones; thickness: '
           'final thickness of the layer deposited in the step. Other '
           'variables are the maps of the result file.'),
         ('cellside', NC_DOUBLE, [r.cellside]),
         ('xorigin', NC_DOUBLE, [r.xorigin]),
         ('yorigin', NC_DOUBLE, [r.yorigin]),
         ('rotation', NC_DOUBLE, [r.rotation])]
    if r.diameters.size > 0:
        g.append(('sed_diameters', NC_FLOAT,
                  [float(d) for d in r.diameters]))

    nv = []

    def vec(name, dim, v, attrs):
        nv.append((name, [dim], attrs, NC_DOUBLE,
                   np.asarray(v, '>f8').tobytes()))

    vec('x', DX, [i * r.cellside for i in range(r.nx)],
        [t('long_name', 'distance along the grid rows from the grid origin'),
         t('units', 'm'), t('axis', 'X')])
    vec('y', DY, [i * r.cellside for i in range(r.ny)],
        [t('long_name', 'distance along the grid columns from the grid '
           'origin'), t('units', 'm'), t('axis', 'Y')])
    vec('time', DT, r.time, [t('long_name', 'time'), t('units', 'ka'),
                             t('axis', 'T')])
    nv.append(('x_world', [DY, DX],
               [t('long_name', 'x world coordinate (easting)'),
                t('units', 'm')], NC_DOUBLE, xy[0].astype('>f8').tobytes()))
    nv.append(('y_world', [DY, DX],
               [t('long_name', 'y world coordinate (northing)'),
                t('units', 'm')], NC_DOUBLE, xy[1].astype('>f8').tobytes()))
    nv.append(('sealevel', [DT], [t('long_name', 'sea level'),
                                  t('units', 'm')], NC_FLOAT,
               np.asarray(r.sealevel, '>f4').tobytes()))

    def map_var(name, attrs, grids):
        attrs = attrs + [t('coordinates', 'x_world y_world'),
                         ('_FillValue', NC_FLOAT, [math.nan])]
        data = b''.join(np.asarray(gr, F32).T.astype('>f4').tobytes()
                        for gr in grids)
        nv.append((name, [DT, DY, DX], attrs, NC_FLOAT, data))

    map_var('surface', [t('long_name', 'surface at the end of the time step '
                          '(step 0: bathymetry)'), t('units', 'm')],
            r.surface)
    map_var('horizon', [t('long_name', 'surface of the time step eroded by '
                          'the later surfaces'), t('units', 'm')], z)
    map_var('thickness', [t('long_name', 'final thickness of the layer '
                            'deposited in the time step'), t('units', 'm')],
            [np.zeros((r.nx, r.ny), F32) if k == 0 else z[k] - z[k - 1]
             for k in range(nt)])
    for name in r.names:
        map_var(name, [t('long_name', name + ' of the result file')],
                [r.maps[k][name] if name in r.maps[k] else
                 np.full((r.nx, r.ny), NAN32, F32) for k in range(nt)])
    write_netcdf(path, dims, g, nv)


def export_result(r, path, every=1):
    e = os.path.splitext(path)[1].lower()
    if e == '.pvd':
        export_pvd(r, path, every)
    elif e == '.vts':
        export_vts(r, path)
    elif e == '.nc':
        export_netcdf(r, path)
    else:
        raise ExportError(f"export file '{path}' must end in .pvd, .vts or "
                          '.nc')
