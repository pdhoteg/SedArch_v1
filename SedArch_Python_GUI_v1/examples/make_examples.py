# SedArch - stratigraphic forward modelling
# Copyright (C) 2026 Prashant Dhote (pdhoteg@gmail.com)
#
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option)
# any later version. This program is distributed in the hope that it will be
# useful, but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General
# Public License for more details. You should have received a copy of the
# GNU General Public License along with this program (the LICENSE file);
# if not, see <https://www.gnu.org/licenses/>.
"""Build the example runs in examples/<name>/.

    python examples/make_examples.py            # all examples
    python examples/make_examples.py name ...   # selected examples
    python examples/make_examples.py --truth
        # observations of delta_calibration (a run with known values)

Each example folder gets run.toml, maps/*.grid, curves/*.toml and NOTE.md.
All examples use the same grid: 160 x 100 nodes, 100 m cells (16 x 10 km),
x west to east, y south to north. Unless stated, land is in the west and the
basin in the east. Run from the SedArch_Python_GUI_v1 folder:

    python -m sedarch examples/<name>/run.toml
"""

from __future__ import annotations

import os
import re
import sys

import math

import numpy as np

# River sediment supply. The source rows of the examples below are written
# as they were for the old river code, which added each rate (m3/s) x
# 3.1e6 s to the river every step, whatever the step length. The present
# code reads a long-term mean rate, so build() converts the sediment
# columns of each [[channel]] (not those of turbidity currents, whose rates
# are those during an event) and the ensemble ranges of those columns:
# mean rate = old value x 3.1e6 / (step_duration in s). The same functions
# converted the run files on 22 Dec 2026.
OLD_SECONDS = 3.1e6  # s: what the old rule added per step, x the rate
SECONDS_PER_KA = 1000 * 365.25 * 86400
NOTE = ('# sediment: long-term mean rate (converted 22 Dec 2026 from the old '
        'per-step rule: \u00d7 3.1e6 s / step)')
MEASURED = '# sediment: long-term mean rate (pores included), from'  # rates as
# they are, not of the old rule: a [[channel]] with this line is left alone
STALE = '# (the sediment rates are the volume of one step / 3.1e6 s, see make_case)'


def _step_seconds(text):
    m = re.findall(r'^step_duration\s*=\s*([-+0-9.eE]+)', text, re.M)
    if len(m) != 1:
        raise ValueError(f'{len(m)} step_duration keys')
    return float(m[0]) * SECONDS_PER_KA


def _mean_rates(text):
    """(converted text, [(channel number, kind)]) kind: 'converted',
    'turbidity' (event_period / event_duration: left as it is), 'done'
    (already converted, or measured mean rates)"""
    factor = OLD_SECONDS / _step_seconds(text)
    lines = text.split('\n')
    out, report, k, i = [], [], 0, 0
    while i < len(lines):
        if not lines[i].startswith('[[channel]]'):
            out.append(lines[i])
            i += 1
            continue
        j = i + 1
        while j < len(lines) and not lines[j].startswith('['):
            j += 1
        block = lines[i:j]
        k += 1
        if any(re.match(r'event_(period|duration)\s*=', x) for x in block):
            report.append((k, 'turbidity'))
            out += block
        elif NOTE in block or any(x.startswith(MEASURED) for x in block):
            report.append((k, 'done'))
            out += block
        else:
            report.append((k, 'converted'))
            rows = False
            for x in block:
                if x == STALE:
                    continue  # replaced by NOTE above sources
                if x.startswith('sources = ['):
                    out.append(NOTE)
                    out.append(x)
                    rows = True
                    continue
                if rows and x.startswith(']'):
                    rows = False
                if rows:
                    m = re.match(r'^(\s*)\[([^\]]*)\](.*)$', x)
                    if not m:
                        raise ValueError(f'source row not understood: {x!r}')
                    v = [s.strip() for s in m.group(2).split(',')]
                    v = v[:3] + [f'{float(s) * factor:g}' for s in v[3:]]
                    x = f'{m.group(1)}[{", ".join(v)}]{m.group(3)}'
                out.append(x)
        i = j
    return '\n'.join(out), report


def _mean_rate_ensemble(text, run_text):
    """Parameters of ensemble text whose key is a sediment column of a
    channel source (channel[k].sources[r][c], c of 4 or more): min, max and
    start converted with the run's step"""
    factor = OLD_SECONDS / _step_seconds(run_text)
    out, sed, n = [], False, 0
    for x in text.split('\n'):
        if x.startswith('['):
            sed = False
        m = re.match(r'key = "channel\[\d+\]\.sources\[\d+\]\[(\d+)\]"', x)
        if m:
            sed = int(m.group(1)) >= 4
        m = re.match(r'^(min|max|start) = ([-+0-9.eE]+)(.*)$', x)
        if sed and m:
            x = f'{m.group(1)} = {float(m.group(2)) * factor:g}{m.group(3)}'
            n += 1
        out.append(x)
    return '\n'.join(out), n


NX, NY, CS = 160, 100, 100.0
HERE = os.path.dirname(os.path.abspath(__file__))
X = (np.arange(NX) * CS)[:, None] * np.ones((1, NY))   # (nx, ny), m
Y = np.ones((NX, 1)) * (np.arange(NY) * CS)[None, :]
XK, YK = X / 1000.0, Y / 1000.0                          # km

CLASTIC = [2.0, 0.25, 0.02]          # gravel, sand, mud (mm)
MIXED = [2.0, 0.25, 0.02, 1.0]       # + carbonate grains grown in place
PELAGIC = [0.25, 0.004, 0.03]        # sand, clay, carbonate ooze (forams)

# Dispersion multiplier vs elevation above sea level: strongest in the
# surf zone, weak on land and in deep water
DISP_LEVEL = [[-200, 0.5], [-60, 1.0], [-30, 2.0], [-15, 4.0], [-5, 8.0],
              [0, 10.0], [5, 2.0], [20, 1.0], [100, 1.5], [400, 3.0]]
# Carbonate factory: photic zone, best in the top 10 m, nothing above sea
CARB_LEVEL = [[-80, 0.0], [-50, 0.05], [-30, 0.2], [-15, 0.6], [-8, 1.0],
              [-2, 1.0], [0, 0.0]]
# Reef growth vs wave energy: needs agitated water
CARB_ENERGY = [[0, 0.1], [100, 0.2], [250, 0.6], [400, 1.0]]


# ---------------------------------------------------------------- helpers

def smooth(a, passes):
    for _ in range(passes):
        p = np.pad(a, 1, mode='edge')
        a = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]
             + 4 * p[1:-1, 1:-1]) / 8.0
    return a


def noise(amp, seed, passes=8):
    """Smooth random relief, standard deviation amp (m)"""
    r = smooth(np.random.default_rng(seed).standard_normal((NX, NY)), passes)
    return r / r.std() * amp


def profile(xs_km, zs, along=None):
    """Elevation interpolated along x (or another coordinate in km)"""
    return np.interp(XK if along is None else along, xs_km, zs)


def gauss(x0, y0, r, amp=1.0):
    return amp * np.exp(-(((XK - x0) ** 2 + (YK - y0) ** 2) / (r * r)))


def valley(y0, depth, width, x0=-1.0, x1=99.0, taper=1.0):
    """Channel-shaped low along x between x0 and x1 (km)"""
    w = np.exp(-((YK - y0) / width) ** 2)
    on = np.clip(np.minimum(XK - x0, x1 - XK) / taper, 0, 1)
    return -depth * w * on


def write_grid(path, name, z, cs=None):
    """A map; cs: cell side of an example on its own grid (None: the common
    160 x 100 grid of 100 m cells)"""
    z = np.asarray(z, float)
    if cs is None:
        assert z.shape == (NX, NY), z.shape
    nx, ny = z.shape
    with open(path, 'w') as f:
        f.write(f'NX = {nx}\nNY = {ny}\nCELLSIDE = {cs or CS:g}\n'
                f'{name} =\n')
        for iy in range(ny):
            f.write(' '.join(f'{v:.2f}' for v in z[:, iy]) + '\n')


def fmt_rows(rows, indent='  '):
    out = []
    for r in rows:
        out.append(indent + '[' + ', '.join(f'{v:g}' for v in r) + '],')
    return '\n'.join(out)


def write_curve(path, rows, comment):
    with open(path, 'w') as f:
        f.write(f'# {comment}\ncurve = [\n{fmt_rows(rows)}\n]\n')


def sine_sealevel(t_end, dt, base, amp, period, trend=0.0, phase=0.0):
    t = np.arange(0, t_end + dt / 2, dt)
    z = base + trend * t + amp * np.sin(2 * np.pi * (t / period) + phase)
    return [[float(a), round(float(b), 2)] for a, b in zip(t, z)]


# ---------------------------------------------------------------- examples
#
# Each function returns a dict:
#   title, analog, check (what to compare with the analog), process (short
#   line), maps {file: (NAME, array)}, curves {file: (rows, comment)},
#   toml (body after the [grid] table; paths written as {D}/...)

EX = {}


def example(fn):
    EX[fn.__name__] = fn
    return fn


def _disp(factor, curve='disp_level'):
    return (f'[[dispersion]]\nfactor = {factor:g}  # m2/ka\n'
            f'level_curve = {{ include = "{{D}}/curves/{curve}.toml" }}\n')


def _drop_tables(body, heads):
    """body without the TOML tables whose header line starts with one of
    heads (with their sub-tables)"""
    out, skip = [], False
    for line in body.split('\n'):
        if line.startswith('['):
            skip = any(line.startswith(h) for h in heads)
        if not skip:
            out.append(line)
    return '\n'.join(out).replace('\n\n\n', '\n\n')


def _time(dt, n, sea, curve=None):
    s = (f'[time]\nstart = 0\nstep_duration = {dt:g}  # ka\n'
         f'step_count = {n}  # {dt * n:g} ka in all\nsealevel = {sea:g}  # m\n')
    if curve:
        s += f'sealevel_curve = {{ include = "{{D}}/curves/{curve}.toml" }}\n'
    else:
        s += f'sealevel_curve = [[0, {sea:g}]]  # constant\n'
    return s


def _sed(d, base):
    return (f'[sediments]\ndiameters = [{", ".join(f"{v:g}" for v in d)}]'
            f'  # mm\nbase_fractions = [{", ".join(f"{v:g}" for v in base)}]\n')


def _channel(sources, factor=1, period=None, duration=None,
             comment='', width=None, thickness=None):
    s = f'[[channel]]{"  # " + comment if comment else ""}\n'
    s += f'factor = {factor:g}\n'
    if period is not None:
        s += f'event_period = {period:g}  # ka\n'
        s += f'event_duration = {duration:g}  # s\n'
    if width is not None:
        s += f'source_width = {width:g}  # m\n'
    if thickness is not None:
        s += f'source_thickness = {thickness:g}  # m\n'
    s += ('sources = [  # x (m), y (m), water (m3/s), sediment of each type '
          '(m3/s)\n' + fmt_rows(sources) + '\n]\n')
    return s


def _wave(az, amp, period, factor=1.0, sed=None):
    s = f'[[wave]]\nfactor = {factor:g}\n'
    if sed is not None:
        s += f'sed_factor = {sed:g}  # waves move sediment\n'
    rows = [[a, amp, period] for a in (az if isinstance(az, list) else [az])]
    s += ('sources = [  # azimuth (deg), amplitude (m), period (s)\n' +
          fmt_rows(rows) + '\n]\n')
    return s


def _growth(factor, sed_id, energy=False, gmap=None):
    s = (f'[[growth]]\nfactor = {factor:g}  # m/ka\nsed_id = {sed_id}\n'
         'level_curve = { include = "{D}/curves/carb_level.toml" }\n')
    if energy:
        s += 'energy_curve = { include = "{D}/curves/carb_energy.toml" }\n'
    if gmap:
        s += f'map = "{{D}}/maps/{gmap}.grid"\n'
    return s


def _curves(*names):
    lib = {'disp_level': (DISP_LEVEL, 'dispersion multiplier vs elevation '
                          'above sea level (m)'),
           'carb_level': (CARB_LEVEL, 'carbonate growth multiplier vs '
                          'elevation above sea level (m)'),
           'carb_energy': (CARB_ENERGY, 'carbonate growth multiplier vs '
                           'wave energy')}
    return {n: lib[n] for n in names}


# 1 -------------------------------------------------------------- alluvial
@example
def scree_apron():
    z = profile([0, 2.0, 2.4, 16], [420, 170, 150, 90]) + noise(1.5, 1)
    for yc in (2.5, 5.2, 7.8):                       # three range-front canyons
        z += valley(yc, 25, 0.25, -1, 2.3, 0.4)
    # Jayko (2005), Table 3: y of the source (m), fan volume (m3), watershed
    # (m2) of S Badwater 2, 4 and 3
    fans = [(2500, 18477439, 5225226), (5200, 22303292, 6118007),
            (7800, 6447842, 3872495)]
    mix = [0.4, 0.4, 0.2]                             # ASSUMED
    rows = ''
    for y, volume, area in fans:
        # 1-in-50-year flood: cfs, square miles
        q = 760 * (area / 2.589988e6) ** 0.506 * 0.0283168
        rate = volume / (24 * SECONDS_PER_KA)
        rows += (f'  [2000, {y}, {q:.3g}, ' +
                 ', '.join(f'{rate * m:.4g}' for m in mix) + '],\n')
    share = 5 * 3600 / (0.05 * SECONDS_PER_KA)        # 5 h every 50 a
    return dict(
        title='Scree apron: coalescing alluvial fans at a range front',
        process='ephemeral floods from three canyons, no sea',
        analog='Three neighbouring fans south of Badwater on the Black '
               'Mountains front, Death Valley, California (Jayko 2005, '
               'Earth-Science Reviews 73, 271-289, '
               'doi:10.1016/j.earscirev.2005.04.009, Table 3: S Badwater 2, '
               '4 and 3)',
        check='Numbers of the run as given, at 100 ka; the first number '
              'of each three is the fan at y = 2.5 km, then 5.2 and 7.8 km. '
              'Distances are from the source, slopes and radii means and '
              'medians over directions within 30 degrees of straight out '
              'from the front.\n\n'
              '- Radius of the deposit of 1 m and more: 2.25, 2.2 and 1.95 '
              'km.\n'
              '- Slope in the first km 4.5, 4.9 and 2.3 % (2.6, 2.8 and 1.3 '
              'degrees), in the second 2.0, 2.2 and 1.0 %, in the third 0.6, '
              '0.7 and 0.6 %: concave, falling away from the apex.\n'
              '- Grain sizes 50, 1 and 0.05 mm: 69, 14 and 17 % of the '
              'deposit within 0.5 km of the sources, 9, 60 and 32 % beyond 2 '
              'km.\n'
              '- Thickness 60, 64 and 25 m at the sources, 18, 20 and 6 m 1 '
              'km out, 1.5 to 3 m 2 km out.\n'
              '- The fans merge: a deposit of 1 m and more joins the first '
              'and second since 38 ka and the second and third since 42 ka. '
              'At the end it is nowhere thinner than 11 m between the first '
              'two sources, 0.4 km out from the front, and than 7 m between '
              'the others, 0.7 km out.\n\n'
              '**Measured inputs.** Supply: the volumes of the three fans, '
              '18477439, 22303292 and 6447842 m3, over the 24 ka since which '
              'they grew (Jayko 2005, Table 3). Water: the 1-in-50-year '
              'flood of their watersheds of 5.2, 6.1 and 3.9 km2, Q = 760 '
              'A^0.506 (cfs, square miles; Gotvald et al. 2012, as given in '
              'doi:10.3133/sir20205082, eq. 2): 30.7, 33.2 and 26.4 m3/s. '
              'Size 50 mm: median of the late Pleistocene fan surfaces of '
              'northern Death Valley, 50 +- 5 mm, grains above 5 mm only '
              '(Brooke et al. 2018, doi:10.1029/2018JF004622).\n\n'
              '**Against nature.** The measured fans hold what came down in '
              'some 24 ka; the run goes on at that rate for 100 ka and holds '
              'about four times as much. At 24 ka its fans are 1.4, 1.3 and '
              '0.9 km in radius, 40, 42 and 16 m thick at the sources, 3.9, '
              '4.2 and 2.0 % steep in the first km, and not yet merged. Small '
              'fans of Death Valley are much steeper: the means in the table '
              'of Volker et al. (2007, doi:10.1016/j.geomorph.2006.10.008) '
              'are 5.7 and 15 degrees (10 and 27 %), 2 to 12 times the first '
              'km here. The run shows the form, the fining and the merging, '
              'not the slope. The source is a fixed point, so each cone also '
              'builds back towards the mountain and leaves ground 4 to 15 m '
              'lower than the source behind it, which a real canyon mouth '
              'does not have.\n\n'
              '**Assumed.** One 1-in-50-year flood of 5 h every 50 a (5 h is '
              'the length of the rain of one storm elsewhere in Death '
              'Valley), the sizes 1 and 0.05 mm, the shares 0.4, 0.4 and 0.2 '
              'of the supply, the grains of the older ground, and the same '
              'supply for 100 ka. The volumes are upper limits. The supply '
              'in flood is some 660 to 2000 times what the river law gives '
              'for the river it would shape itself (the log says so), and its '
              'mean grain, 25.5 mm, lies just outside the rivers measured for '
              'that law.\n\n'
              '**Other floods.** The same supply with the 1-in-25-year flood '
              '(403 A^0.506: 16.3, 17.6 and 14 m3/s, flood_share 2.28e-5) and '
              'the 1-in-100-year flood (1350 A^0.506: 54.5, 59.1 and 46.9 '
              'm3/s, 5.7e-6), 5 h each, changes little: slope in the first km '
              '4.3, 4.7 and 2.3 % and 4.9, 5.4 and 2.5 %; thickness at the '
              'second source 63 and 69 m; radius within 0.2 km; grain shares '
              'near the sources and beyond 2 km within 4 points; all three '
              'merged since 40 and 42 ka.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml='[sediments]\n'
        '# 50 mm: median of the late Pleistocene fan surfaces of northern '
        'Death Valley, 50 +- 5 mm,\n'
        '# grains above 5 mm only (Brooke et al. 2018, '
        'doi:10.1029/2018JF004622, section 4.2);\n'
        '# 1 and 0.05 mm: ASSUMED\n'
        'diameters = [50, 1, 0.05]  # mm\n'
        'base_fractions = [0.3, 0.4, 0.3]  # ASSUMED\n' +
        _time(2, 50, -500).replace(
            '100 ka in all', '100 ka in all; the measured fans grew in some '
            '24 ka, that the supply held for 100 ka is ASSUMED') +
        _disp(0.05) +
        '[[channel]]  # flash floods\nfactor = 1\n'
        '# one 1-in-50-year flood of 5 h every 50 a: ASSUMED (5 h: length of '
        'the rain of the storm of\n'
        "# October 2015 at Scotty's Castle, doi:10.3133/sir20205082, not of "
        'a flood measured here)\n'
        f'flood_share = {share:.3g}\n'
        '# water: 1-in-50-year flood of each watershed, Q = 760 A^0.506 '
        '(cfs, square miles; Gotvald et al.\n'
        '# 2012, as given in doi:10.3133/sir20205082, eq. 2)\n' + MEASURED +
        ' the fan volumes of Jayko (2005,\n'
        '# Table 3), 18477439, 22303292 and 6447842 m3, over 24 ka: upper '
        'limits (built since about 24 ka);\n'
        '# shares of the sizes 0.4, 0.4, 0.2: ASSUMED\n'
        'sources = [  # x (m), y (m), water (m3/s), sediment of each type '
        '(m3/s)\n' + rows + ']\n')


@example
def braided_gravel_sheet():
    z = profile([0, 16], [70, 6]) + noise(0.6, 2, 4)   # 0.4 % slope
    year = SECONDS_PER_KA / 1000
    bed = 260000 / year                         # m3/s
    mud = 3.1e9 / (2650 * (1 - 0.4)) / year     # 3.1 Mt/a, pores included
    row = (f'  [100, 5000, 1520, {bed * 0.7:.4g}, {bed * 0.3:.4g}, '
           f'{mud:.4g}],\n')
    return dict(
        title='Braided gravel sheet: a high-load river on a steep plain',
        process='one gravel river, strong lateral reworking',
        analog='The Waimakariri River on the Canterbury Plains, New Zealand '
               '(Hudson 2005, Environment Canterbury Report R05/15; Hicks et '
               'al. 2002, IAHS Publ. 276, 373-380)',
        check='Numbers of the run as given, at 5 ka; the four reaches are '
              '0.2-4, 4-8, 8-12 and 12-15.8 km from the west edge, slopes '
              'and thicknesses means within 1 km of the middle.\n\n'
              '- Slope 0.44, 0.46, 0.46 and 0.42 % (0.39 to 0.41 % at the '
              'start; the measured bed 0.48 %).\n'
              '- Thickness 6.6, 4.3, 2.1 and 0.5 m, at most 9.3 m; the '
              'surface rises more than 1 m on 64.5 of the 160 km2.\n'
              '- Shares of 28, 0.5 and 0.02 mm in the deposit: 90, 5 and 5 % '
              'in the first 4 km, 89, 6 and 5 % at 4-8 km, 87, 8 and 5 % at '
              '8-12 km, 82, 13 and 5 % beyond: a gravel sheet with little mud '
              'that hardly fines.\n'
              '- The river changes its course 350 times.\n'
              '- As much as 98 % of the supply leaves the grid, nearly all of '
              'it mud: 99.9 % of the mud, 99 % of the sand, 77 % of the '
              'gravel, 83 % of the bedload.\n\n'
              '**Measured inputs.** Mean annual flood 1520 m3/s, bedload '
              '260000 +- 10000 m3/a (Griffiths 1991) and suspended load 3.1 '
              'Mt/a (Hicks 1998), all as given by Hudson (2005, p. 1). Size '
              '28 mm: d50 of the bed at Crossbank, where the bed slopes 0.48 '
              '% and is 1 km wide (Hicks et al. 2002, citing Carson and '
              'Griffiths 1989, J. Hydrol. 109, 201-220).\n\n'
              '**Assumed.** The flood lasts one day a year (flood_share '
              '0.00274). The bedload volume includes the pores and is 70 % '
              'gravel and 30 % sand. The suspended load has 2650 kg/m3 and '
              'porosity 0.4 and is all of 0.02 mm. The sizes 0.5 and 0.02 mm, '
              'the grains of the older ground, mud_with_sand 0.05 (the '
              'default 1, made for sand rivers with floodplains, would make '
              'half of the sheet mud), and the same rates for 5 ka.\n\n'
              '**Against nature.**\n\n'
              '- The river law has one channel, 160 m wide and 2.4 m deep in '
              'flood, not braids over a bed 1 km wide. For the load of the '
              'flood that matters less than it seems: by the same law one '
              'channel needs a slope of 0.40 %, twelve channels that share '
              'water and load 0.49 %.\n'
              '- The assumed flood time decides the outcome (table). With '
              '1.5 days a year the river carries its whole load, cuts one '
              'channel and builds no sheet; with 12 hours the sheet is three '
              'times as thick at the source.\n'
              '- Gravel leaves over the east edge, and at times over the '
              'south and north edges; in nature it stops short of the '
              'coast.\n'
              '- The load in flood is some 470 times what the law gives for a '
              'river that shapes its own bed (the log says so), and its mean '
              'grain, 19.8 mm, is finer than in the rivers measured for the '
              'law (27 to 167.5 mm).\n'
              '- The low strip in the first 100 m, behind the source, is not '
              'a landform: a river that comes in over a grid edge is not '
              'let back to that edge, so the sheet does not fill it.\n\n'
              '| Flood time, supply | Slope by reach (%) | Mean thickness 0.2-4 '
              'km (m) | Thickest (m) | Area above 1 m (km2) | Changes of '
              'course | Bedload that leaves (%) |\n'
              '|---|---|---|---|---|---|---|\n'
              '| 0.5 day a year | 0.64, 0.61, 0.50, 0.45 | 19.6 | 26.9 | 104 '
              '| 1512 | 45 |\n'
              '| **1 day a year (this run)** | 0.44, 0.46, 0.46, 0.42 | 6.6 | '
              '9.3 | 64.5 | 350 | 83 |\n'
              '| 1.5 days a year | 0.40, 0.40, 0.42, 0.38 | none, cut by up '
              'to 4.3 m | 0.8 | 0 | 0 | 100 |\n'
              '| 1 day a year, supply x 1.5 | 0.55, 0.56, 0.50, 0.44 | 15.2 | '
              '20.4 | 102 | 1101 | 70 |',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml='[sediments]\n'
        '# 28 mm: d50 of the bed at Crossbank (Hicks et al. 2002, citing '
        'Carson and Griffiths 1989);\n'
        '# 0.5 and 0.02 mm: ASSUMED\n'
        'diameters = [28, 0.5, 0.02]  # mm\n'
        'base_fractions = [0.2, 0.5, 0.3]  # ASSUMED\n' +
        _time(0.1, 50, -100) + _disp(0.03) +
        '[[channel]]  # gravel river\nfactor = 1\n'
        '# mud laid with the sand and gravel, parts per part: ASSUMED (the '
        'default 1 is of sand rivers\n'
        '# with floodplains and would make half of the sheet mud)\n'
        'mud_with_sand = 0.05\n'
        'flood_share = 0.00274  # the mean annual flood lasts one day a '
        'year: ASSUMED\n'
        '# water: mean annual flood, 1520 m3/s (Hudson 2005, p. 1)\n' +
        MEASURED + ' the bedload of 260000 +- 10000 m3/a\n'
        '# (Griffiths 1991) and the suspended load of 3.1 Mt/a (Hicks 1998), '
        'both as given by Hudson\n'
        '# (2005, p. 1). ASSUMED: the bedload volume includes the pores and is '
        '70 % gravel and 30 % sand;\n'
        '# the suspended load has 2650 kg/m3 and porosity 0.4 and is all of '
        'the 0.02 mm size\n'
        'sources = [  # x (m), y (m), water (m3/s), sediment of each type '
        '(m3/s)\n' + row + ']\n')


@example
def sinuous_floodbelt():
    z = profile([0, 16], [12, 2]) + noise(0.25, 3, 6)  # 0.06 % slope
    z += valley(5.0, 1.5, 1.2)                          # broad valley axis
    src = [[100, 5000, 2000, 0.0008, 0.016, 0.048]]
    return dict(
        title='Sinuous floodbelt: a suspended-load river on a low plain',
        process='one large mud-rich river, weak reworking, subsidence',
        analog='Lower Mississippi alluvial valley, USA',
        check='Meander belt about 1-2 km wide and 2-3 m thick, sand '
              'ribbons and point-bar sands in floodplain mud, mud > 50 % '
              'of the fill, the belt aggrading and shifting by avulsion.',
        maps={'bathymetry': ('BATHYMETRY', z),
              'subsidence': ('TECTONICS', np.ones_like(z))},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.3, 0.7]) + _time(2, 50, -100) +
        _disp(0.02) + _channel(src, comment='meandering river')
        + '[[tectonics]]\nfactor = -0.3  # m/ka, subsidence stacks the '
        'belts\nmap = "{D}/maps/subsidence.grid"\n')


# 2 ---------------------------------------------------------------- coasts
def _shelf(seed, depth=6.0, upland=40.0, coast_km=4.0):
    """Eroding upland in the west (the rivers' sediment source), coast at
    coast_km, shallow shelf deepening to `depth` m at the east edge; sea
    level 0"""
    return profile([0, coast_km, 16], [upland, 0, -depth]) + \
        noise(0.3, seed, 6)


# River source: water (m3/s) and sediment (m3/s) of gravel, sand, mud; most
# of the load is picked up by erosion of the upland on the way
def _river(y, water=300, gravel=0.002, sand=0.006, mud=0.009, x=100):
    return [x, y, water, gravel, sand, mud]


@example
def birdsfoot_lobes():
    # Bay flat 2.3 m below MLLW, which is the sea level 0 here (Shaw 2013,
    # ch. 3); the low plain of 3 km and the ramp of 1 km: ASSUMED
    z = profile([0, 3, 4, 16], [1, 0.3, -2.3, -2.3]) + noise(0.1, 4, 6)
    supply = 25.6e9 / (2650 * (1 - 0.4)) / (SECONDS_PER_KA / 1000)  # m3/s
    row = f'  [100, 5000, 4800, 0, {supply * 0.18:.4g}, {supply * 0.82:.4g}],\n'
    return dict(
        title="Bird's-foot lobes: river-dominated delta into calm water",
        process='one mud-rich river into a shallow bay, no waves, no tides',
        analog='Wax Lake Delta, Louisiana, 1973-2016 (Shaw 2013, PhD thesis, '
               'University of Texas at Austin; Shaw et al. 2018, Earth '
               'Surface Dynamics 6, 1155-1168, doi:10.5194/esurf-6-1155-2018)',
        check='Numbers of the run as given, after 43 years (1973-2016). "Delta" '
              'is ground higher than 0.43 m below sea level where the bay was '
              'deeper at the start; "land" is ground above sea level where '
              'the bay was below it.\n\n'
              '- Delta 46.6 km2, land 35.5 km2. The delta grows by 1.62 '
              'km2/a, the land by 1.28 km2/a (lines fitted to years 1-29).\n'
              '- Advance: the farthest tip about 270 m/a, the front averaged '
              'over the width of the grid 164 m/a.\n'
              '- 72 % sand in the delta (measured 67 %, to which the mud was '
              'calibrated), 45 % in the whole deposit, with 0.9 m of mostly '
              'mud over the rest of the bay.\n'
              '- Foreset slope 0.23 % over the first 500 m beyond the front '
              '(0.19 to 0.27 %), 0.40 % in the steepest 100 m.\n'
              '- 32 % of the sand and 83 % of the mud leave the grid.\n'
              '- The river reaches the east edge of the grid in year 30 '
              '(2003). From then on its sand leaves there and the delta all '
              'but stops growing: compare growth rates before that year, not '
              'the final area.\n- Much of this is chance. The floor of the '
              'bay has a random roughness of 0.1 m. On eight such floors, '
              'this run among them, the river built seven deltas; on the '
              'eighth it left over the side of the grid at once. The seven '
              'grew by 1.49 to 1.71 km2/a, but ended with 40 to 71 km2, 64 to '
              '75 % sand and the river first at an edge in year 19 to 40.\n\n'
              '**Measured inputs.** Water 4800 m3/s: this daily discharge is '
              'exceeded 6 % of the time, 1986-2012 (Shaw 2013, ch. 4). Supply '
              '25.6 Mt/a, 18 % sand: the lower end of 25.6-38.4 Mt/a (Kim et '
              'al. 2009, supplement, as cited by Shaw 2013, ch. 2). Bay flat '
              '2.3 m below mean lower low water, taken as sea level, and sand '
              'of 0.18 mm (Shaw 2013, ch. 3). mud_with_sand 0.49: a delta of '
              '67 % sand (Roberts et al. 1997, as cited by Shaw 2013).\n\n'
              '**Calibrated, not measured: the mud of 0.004 mm.** It is set '
              'so that the delta, not the whole deposit, holds the measured '
              '67 % sand (Roberts et al. 1997, as cited by Shaw 2013, ch. 2). '
              'It was set with an earlier rule for the direction of the '
              'river, which gave 68 %; the present rule gives 72 %, and the '
              'size was left as it was, because chance alone moves the share '
              'by as much. The source says 67 % "sandy deposits", which may '
              'mean sandy beds; the match assumes grains of sand. The size '
              'stands in for the tides and waves that carry mud out of the '
              'bay, which this example leaves out. The sand share is '
              'therefore no test of the model, and the growth depends on the '
              'choice (table).\n\n'
              '**Assumed.** One flood discharge for the whole flood time (its '
              'share of the time is measured), 2650 kg/m3 and porosity 0.4, '
              'the low plain of 1 to 0.3 m over 3 km, the ramp of 1 km, the '
              'grains of the older ground, and a constant sea level.\n\n'
              '**Against nature.**\n\n'
              '- Area: Shaw et al. (2018) give 38.6 km2 in 1974, 113.4 km2 in '
              '2016 and a steady 1.72 km2/a. They join the tips of the '
              'channels under water into one outline, with the water between '
              'the islands and what had been built under water before 1974; '
              'the run starts from an empty bay and counts only ground above '
              '-0.43 m. So compare the growth: 1.62 against 1.72 km2/a. The '
              'match is partly luck: 32 and 38.4 Mt/a, also measured, give '
              '2.1 and 2.7 km2/a. The land above water was 50 km2 in 2015 '
              '(Olliver and Edmonds 2017, as cited by Shaw et al. 2018), here '
              'only 35.5 km2, as the river leaves the grid from year 30 on.\n'
              '- Advance: the sources disagree. Channel tips advance 60-116 '
              'm/a (Shaw et al. 2018), but a model fitted to surveys gives '
              '270 m/a and 5.0 km2/a above -0.43 m for 1980-2002 (Parker and '
              'Sequeiros 2006, as cited by Shaw 2013). The farthest tip here '
              'is as fast as the second, the area grows as in the first.\n'
              '- Foreset: at most 0.1-0.2 % in the west and 1 % in the east '
              '(Shaw 2013); the run is a little steeper than the west.\n'
              '- Form: the river has one channel at a time and moves its '
              'mouth, so it lays lobe beside lobe. The Wax Lake Delta has '
              'several channels at once, with islands between them. The bed '
              'of the river here meets the sea at sea level.\n'
              '- The strip raised along the river on the low plain, up to 2.6 '
              'm above it when the river is longest, is its bed: a river that '
              'grows longer over a flat bay must stand higher at the source '
              'to keep its slope of 0.014 %. That it stands above the plain '
              'as a bare ridge one cell wide is a limit of the model, which '
              'builds no levees.\n\n'
              '| Run | Delta (km2) | Growth before the edge (km2/a) | Land '
              '(km2) | Sand in the delta (%) | Sand in the whole deposit (%) '
              '| Sand, mud that leave (%) | River at an edge in year |\n'
              '|---|---|---|---|---|---|---|---|\n'
              '| **As given: 25.6 Mt/a, mud 0.004 mm** | 46.6 | 1.62 | 35.5 | '
              '72 | 45 | 32, 83 | 30 |\n'
              '| 32 Mt/a | 68.4 | 2.13 | 54.9 | 65 | 47 | 28, 84 | 32 |\n'
              '| 38.4 Mt/a | 76.5 | 2.72 | 61.4 | 63 | 47 | 35, 85 | 28 |\n'
              '| Steps of 1/3 year | 66.6 | 1.72 | 50.8 | 65 | 46 | 11, 79 | '
              '39 |\n'
              '| Mud 0.0025 mm | 59.5 | 1.40 | 46.5 | 82 | 66 | 0.5, 90 | '
              'never |\n'
              '| Mud 0.005 mm | 76.2 | 2.15 | 57.7 | 53 | 38 | 19, 73 | 35 |\n'
              '| Mud 0.02 mm | 105.8 | 5.5 | 55.3 | 19 | 17 | 60, 61 | 14 '
              '|\n\n'
              'The final areas depend on the year in which the river finds an '
              'edge, the growth before that does not: compare the growth.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml='[sediments]\n'
        '# 2 mm: not supplied; 0.18 mm: the sand of the delta (Shaw 2013, '
        'ch. 3)\n'
        '# 0.004 mm: CALIBRATED, not measured. Set so that the delta (ground '
        'above -0.43 m where the\n'
        '# bay was deeper) holds the measured 67 % sand; with the present rule '
        'for the direction of\n'
        '# the river it holds 72 % (NOTE.md: chance alone moves it by as '
        'much). The size stands in for\n'
        '# the tides and waves that carry mud out of the bay, which this '
        'example leaves out (see NOTE.md\n'
        '# for other sizes)\n'
        'diameters = [2, 0.18, 0.004]  # mm\n'
        'base_fractions = [0, 0.4, 0.6]  # ASSUMED\n' +
        _time(0.001, 43, 0) + _disp(0.02) +
        '[[channel]]  # Wax Lake Outlet\nfactor = 1\n'
        '# mud laid with the sand, parts per part: the delta is 67 % sand '
        '(Roberts et al. 1997, as\n'
        '# cited by Shaw 2013)\n'
        'mud_with_sand = 0.49\n'
        '# water: a daily discharge of 4800 m3/s is exceeded 6 % of the time, '
        '1986-2012 (Shaw 2013,\n'
        '# ch. 4); ASSUMED: that one discharge stands for the whole flood '
        'time\n'
        'flood_share = 0.06\n' +
        MEASURED + ' 25.6 Mt/a, 18 % of it sand,\n'
        '# the lower end of 25.6-38.4 Mt/a (Kim et al. 2009, supplement, as '
        'cited by Shaw 2013, ch. 2);\n'
        '# ASSUMED: 2650 kg/m3 and porosity 0.4\n'
        'sources = [  # x (m), y (m), water (m3/s), sediment of each type '
        '(m3/s)\n' + row + ']\n')


@example
def cuspate_wavefront():
    z = profile([0, 4, 12, 14, 16], [40, 0, -5, -30, -50]) + noise(0.3, 5, 6)
    src = [_river(5000)]
    return dict(
        title='Cuspate wavefront: wave-dominated delta',
        process='river plus strong onshore swell that moves sediment',
        analog='Sao Francisco delta, Brazil',
        check='Smooth arcuate to cuspate shoreline, sand concentrated in a '
              'belt along the coast, shoreline advancing about 2 km at the '
              'river mouth, mud pushed offshore; sand that escapes the coast '
              'collects at the foot of the shelf break.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.5, 0.5]) + _time(2, 50, 0) +
        _disp(0.04) + _channel(src, comment='trunk river') +
        _wave(90, 1.5, 8, 1.0, 0.3))


@example
def tidal_funnel():
    # Today's Fly River delta in km. Funnel: about 11 km wide at the apex
    # (x = 10 km) and 92 km at the coast (x = 120 km), channels 8 m deep; the
    # front falls from 5 to 17 m over 20 km, the prodelta to 45 m over 10 km
    x, y = XK * 10, YK * 10
    half = np.interp(x, [0, 10, 120], [1.0, 5.5, 46.0])
    off = y - 50
    # The water ends over 1.5 km of bank, and the coast beside the funnel
    # falls to the front over 6 km, so that no step is left at its corners
    wet = np.clip((half - np.abs(off)) / 1.5, 0, 1)
    sea, deep = [120, 140, 150, 160], [-5, -17, -45, -48]
    bed = np.interp(x, [0, 112] + sea, [-8, -8] + deep)
    coast = np.interp(x, [0, 118, 124] + sea[1:], [3, 3, -7.4] + deep[1:])
    z = wet * bed + (1 - wet) * coast
    # Long islands of the size of Kiwai (60 x 5-10 km) or smaller: first and
    # last x, place across the funnel (-1 to 1) and width. Places: SCHEMATIC
    for x0, x1, across, width in ((25, 60, 0, 4), (55, 118, 0.33, 7),
                                  (62, 120, -0.33, 7), (80, 121, 0, 5),
                                  (92, 121, 0.66, 4), (92, 121, -0.66, 4)):
        s = np.clip((x - x0) / (x1 - x0), 0, 1)
        hw = width / 2 * np.sqrt(np.sin(np.pi * s))
        on = np.clip(hw - np.abs(off - across * half) + 0.5, 0, 1)
        on = on * ((x > x0) & (x < x1))
        z = np.maximum(z, 3 * on + z * (1 - on))
    z = z + noise(0.3, 6, 4)
    # 85 Mt/a as volume with pores (2650 kg/m3, porosity 0.4: ASSUMED)
    supply = 85e9 / (2650 * (1 - 0.4)) / (SECONDS_PER_KA / 1000)  # m3/s
    row = (f'  [1000, 50000, 6500, 0, {supply * 0.1:.4g}, '
           f'{supply * 0.9:.4g}],\n')
    return dict(
        title='Tidal funnel: the Fly River delta at its real size',
        process='one river into the head of a funnel 110 km long, 11 km '
                'wide at the apex and 92 km at the coast, with channels 8'
                ' m deep between long islands; the tide erodes, carries '
                'and lays down the sediment; no waves (160 x 100 cells of'
                ' 1 km, 500 years in 50 steps)',
        analog='Fly River delta, Gulf of Papua, Papua New Guinea (Harris'
               ' et al. 1993, sediment budget and accumulation rates; '
               'Wolanski et al. 1995, Estuarine, Coastal and Shelf '
               'Science 40, 321-337, mud and tides; Harris et al. 1996, '
               'Journal of Sedimentary Research 66, 801-819; Harris et '
               'al. 2004, Continental Shelf Research 24, 2431-2454, '
               'currents; Canestrelli et al. 2010, Journal of '
               'Geophysical Research 115, F04033, tides and channels; '
               'Winterwerp et al. 2012, Journal of Geophysical Research '
               '117, C10020, erosion constants)',
        check='**Main result.** After the first century the shares change '
              'slowly: the estuary takes 31 to 33, then 28 % of what the '
              'river brings, the prodelta 27 to 29 %. Over 500 years the '
              'prodelta takes 26 % (measured: 26), the estuary 39 %, the '
              'front only 2 % (measured: 28), the distal delta 12 % '
              '(measured: 1); 22 % leaves the grid. One input is chosen, not '
              'measured: the older ground starts to erode at 1 m/s, because '
              "the Fly's channels keep about 1 m/s and their area. **That the "
              'channels keep their depth and the front holds its place is '
              'therefore partly put in and is no test of the model.** The '
              'shares by zone, how steady they are, and the rates are the '
              'comparison.\n'
              '\n'
              'Matches:\n'
              '\n'
              '- Share of the prodelta, 26 % (27 to 29 % in each century '
              'after the first). It is mostly mud from the river. The factor '
              'of the tide and the mud size change this share (4 to 28 %, '
              'last table), so the close agreement is partly luck. It also '
              'hangs on a limit in the program: a load settles at most once '
              'in half a tide. Without it for the mud the prodelta takes 8 % '
              'and the estuary 80 %.\n'
              '- Front, prodelta and distal delta together 39 %, 46 % in the '
              'last century; measured 55 % (34 to 76).\n'
              '- The 20-40 m contours advance 6.3 m/a; measured about 6.\n'
              '\n'
              'Misses:\n'
              '\n'
              '- **The front holds but hardly grows:** 0.05 cm/a, '
              'measured 1.7.\n'
              '- **Too much goes to the distal delta,** 12 %, and its '
              'share still rises (17 % in the last century).\n'
              '- **The prodelta grows too slowly:** 1.34 cm/a, or 2.1 at the '
              'density Harris et al. use; measured 4.0.\n'
              '- **The head of the delta fills.** West of x = 60 km the open '
              'water shrinks from 1369 to 619 km2, and what is left is 1.9 m '
              'deep. In the whole estuary it shrinks by 24 %; no major change '
              'is known in nature.\n'
              '- Sand and mud of the river spread alike (45 and 46 % stay in '
              'the estuary, 22 and 22 % on the prodelta). In nature the front '
              'is sand and the prodelta mud.\n'
              '\n'
              '**After 500 years.** "Net" is what was laid less what was '
              'eroded, "own" the river\'s own sediment that lies there at '
              'the end, both in % of what the river brought. The zones '
              'go by the depth at the start.\n'
              '\n'
              '| | Net (%) | Own (%) | Net rate (cm/a) | Mud in what was '
              'laid (%) | Nature: share (%), rate (cm/a), mud (%) |\n'
              '|---|---|---|---|---|---|\n'
              '| Estuary, 4624 km2 | 39 | 46 | 0.45 | 85 | not measured |\n'
              '| Delta front, under 17 m, 2049 km2 | 2 | 1 | 0.05 | 17 | '
              '28, 1.7, under 20 |\n'
              '| Prodelta, 17-45 m, 1025 km2 | 26 | 22 | 1.34 | 77 | 26, 4.0, '
              'over 90 |\n'
              '| Distal, over 45 m, 923 km2 | 12 | 11 | 0.68 | 84 | 1, 0.39, '
              '- |\n'
              '| Off the grid | 22 | 20 | - | - | 45, with the estuary |\n'
              '\n'
              'Nature: Harris et al. (1993). They take 1 m3 of deposit '
              'as 1 t; here it holds 1.59 t, so at their density the '
              'rates of the run are 1.6 times higher. Their areas are '
              '1440, 526 and 235 km2.\n'
              '\n'
              '**By century,** net in % of what the river brought in it '
              '(cm/a):\n'
              '\n'
              '| Years | 0-100 | 100-200 | 200-300 | 300-400 | 400-500 |\n'
              '|---|---|---|---|---|---|\n'
              '| Estuary | 68 (0.79) | 31 (0.36) | 33 (0.39) | 32 (0.37) | 28 '
              '(0.33) |\n'
              '| Delta front | 3 (0.08) | 2 (0.06) | 2 (0.04) | 1 (0.03) | 1 '
              '(0.04) |\n'
              '| Prodelta | 15 (0.79) | 29 (1.51) | 29 (1.52) | 27 (1.41) | '
              '28 (1.46) |\n'
              '| Distal | 4 (0.20) | 11 (0.64) | 13 (0.78) | 14 (0.81) | 17 '
              '(0.97) |\n'
              '\n'
              '**Channels and currents.**\n'
              '\n'
              '| | Run | Nature |\n'
              '|---|---|---|\n'
              '| Mean depth of the open water in the estuary (partly put in) '
              '| 7.3 m, at the end 7.0 m; deepest 11.5 m | about 8 m (Spencer '
              '1975, as cited by Harris et al. 1993) |\n'
              '| Open water in the estuary | 4624 to 3506 km2 | no major '
              'change (Baker 1999 and Wolanski et al. 1998, as cited by '
              'Canestrelli et al. 2010) |\n'
              '| Peak current, channels, median (partly put in) | 1.04 m/s, '
              'at the end 0.83 m/s | about 1 m/s at spring tides, highest '
              '1.35 (Harris et al. 2004); about 1.5 in the southern channel '
              '(Wolanski et al. 1995) |\n'
              '| Peak current, 15 km off the coast | 0.75 m/s, at the end '
              '0.64 m/s | under 0.5 m/s (Harris et al. 2004) |\n'
              '\n'
              '**How much stays in the estuary? The measurements '
              'disagree.**\n'
              '\n'
              '- Harris et al. (1993) dated cores: 47 of 85 Mt/a, between 29 '
              'and 65, so 55 % (34 to 76) is laid seaward of the mouths. The '
              'run: 39 %.\n'
              '- Harris et al. (2004) reason that the net amount leaving the '
              "mouths should be about the river's whole load, since islands "
              'and channels do not grow. In the run 61 % leaves, 72 % in the '
              'last century.\n'
              '- Wolanski et al. (1995) infer from fluxes in the southern '
              'channel that at least 75 % of the fine sediment may be trapped '
              'in the estuary. They warn that the net flux is the small '
              'difference of two very large ones. In the run 46 % of the '
              "river's mud lies there.\n"
              '\n'
              '**The older ground.** The critical velocity of 1 m/s is '
              'ASSUMED and not measured for the Fly. With the drag that '
              'makes 0.5 m/s 0.3 Pa (Canestrelli et al. 2010) it is 1.2 '
              'Pa; 0.1 to 5 Pa are usual (Winterwerp et al. 2012). Firm '
              'ground is known there: cores from 5-7 m of water held '
              'compacted fine sand, and the sand banks lie on clays '
              'older than the Holocene (Harris et al. 1993). The older '
              'ground is its own sediment in `run.toml`, sand of the '
              'same 0.1 mm as the river\'s. A limit of this device: once '
              'eroded and laid down again it still needs 1 m/s, although '
              'it is loose then. With 0.5 m/s, where the loose mud of '
              'the bed starts to move, the tides dig up the channels and '
              'the front (table), because in the model every bed erodes '
              'until its peak current is down to its critical velocity.\n'
              '\n'
              '**What the model lacks.**\n'
              '\n'
              '- Its tides spread the load too well: the dispersion along the '
              'channels is about 2000 m2/s at a peak current of 0.5 m/s and '
              '9000 at 1 m/s, 20 to 300 times the 30 to 100 m2/s of Wolanski '
              'et al. (1995). A smaller dispersion alone does not help: with '
              'an excursion of 1.2 km (about 65 m2/s) 90 % stays in the '
              'estuary and 1 % reaches the prodelta. In nature something else '
              'carries the load out.\n'
              '- Settling at slack water, the differences between ebb '
              'and flood, the circulation driven by the salt, and fluid '
              'mud (Wolanski et al. 1995; Harris et al. 2004).\n'
              '- Waves and wind, which rework the front in the '
              'trade-wind season and make the bed of the estuary erode '
              'up to four times faster (Wolanski et al. 1995), and the '
              'coastal current.\n'
              '- The head fills because the river drops its load where '
              'the sea starts, at the apex. Slow settling in fresh water '
              'does not explain it: with mud of 0.01 mm the head fills '
              'as much.\n'
              '\n'
              '**Measured inputs.** Water 6500 m3/s, 25 % more or less '
              'with the seasons (Wolanski et al. 1997, as cited by '
              'Harris et al. 2004; also Harris et al. 1996; Wolanski et '
              'al. 1995 and Canestrelli et al. 2010 give 6000). Load 85 '
              'Mt/a, 10 % of it bed load, taken as sand of 0.1 mm (Ok '
              'Tedi Mining Ltd 1988, as cited by Harris et al. 1993; '
              'Harris et al. 1996), the load before the mine. Critical '
              'velocity of the river\'s sediment 0.5 m/s, where the mud '
              'of the bed starts to erode (Wolanski et al. 1995). '
              'Channels 8 m deep, front 5-17 m, prodelta 17-45 m (Harris '
              'et al. 1993); front 20 km wide (Harris et al. 2004); apex '
              '110 km inland, islands of the size of Kiwai, 60 x 5-10 '
              'km, or smaller (Canestrelli et al. 2010).\n'
              '\n'
              '**Derived.** Tidal range 2.46 m: twice the root of the '
              'summed squares of the six amplitudes in Canestrelli et '
              'al. (2010, fig. 3). The tide is 4 m at spring and 1 m at '
              'neap tides (Wolanski et al. 1995). Mud 0.035 mm: not a '
              'measured grain size but the grain that settles at 1 mm/s, '
              'the speed in sea water at 0.4 g/l, the mean of the river '
              '(Wolanski et al. 1995, fig. 7, read from the plot). They '
              'measured 2 to 5 mm/s at 1 to 10 g/l and 0.05 to 0.6 mm/s '
              'in fresh water. The grains themselves are finer: 0.005 mm '
              'in suspension, 0.007-0.018 mm on the prodelta (Harris et '
              'al. 1993).\n'
              '\n'
              '**Assumed.** The critical velocity of the older ground; '
              '0.5 m/s also for the river\'s sand; the tide factor of 10 '
              'm/ka, which sets how fast the bed gives way (as an '
              'erosion constant it is 5e-7 kg/m2/s, 20 to 1000 times '
              'below the usual ones of Winterwerp et al. 2012); the '
              'places of the islands (schematic), the widths of the '
              'funnel (roughly after the map of Canestrelli et al. 2010, '
              'fig. 1b), the width of the prodelta (10 km), the land at '
              '3 m, older ground of sand only, 2650 kg/m3 and porosity '
              '0.4, a constant sea level.\n'
              '\n'
              '**Other inputs.** Zones in the order estuary, front, prodelta, '
              'distal delta. Runs that differ only by rounding differ by '
              'about 2 points, with mud of 0.07 mm by 6.\n'
              '\n'
              '| Run | Net, and off the grid (%) | Net, last century (%) '
              '| River\'s sediment kept in the estuary (%) | Mean depth '
              'of the estuary (m) | Peak current in the channels at the '
              'end (m/s) | Advance (m/a) |\n'
              '|---|---|---|---|---|---|---|\n'
              '| **As given** | 39, 2, 26, 12; 22 | 28, 1, 28, 17 | 46 | 7.0 '
              '| 0.83 | 6.3 |\n'
              '| Older ground 0.5 m/s | 18, -20, 38, 25; 39 | 56, 4, 11, 9 | '
              '64 | 9.8 | 0.52 | 11.3 |\n'
              '| Older ground 0.8 m/s | 32, -1, 30, 14; 25 | 34, 2, 23, 17 | '
              '47 | 7.8 | 0.74 | 7.6 |\n'
              '| Older ground 1.35 m/s | 46, 1, 23, 10; 19 | 30, 1, 29, 16 | '
              '47 | 6.3 | 0.96 | 5.7 |\n'
              '| No tide | 100, 0, 0, 0; 0 | 100, 0, 0, 0 | 100 | 6.4 | - | '
              '0.0 |\n'
              '| Tidal range 1.84 m (M2 alone) | 69, 6, 16, 2; 7 | 57, 12, '
              '21, 3 | 70 | 5.4 | 0.63 | 3.0 |\n'
              '| Tidal range 4 m (spring tide) | -16, -16, 24, 18; 90 | -6, '
              '-5, 9, 11 | 22 | 9.7 | 1.08 | 6.4 |\n'
              '| Tide factor 1 m/ka | 69, 1, 12, 3; 16 | 47, 2, 23, 7 | 70 | '
              '4.8 | 0.81 | 2.5 |\n'
              '| Tide factor 3 m/ka | 47, 1, 22, 9; 20 | 21, 2, 31, 16 | 50 | '
              '5.9 | 0.93 | 5.1 |\n'
              '| Tide factor 30 m/ka | 36, 2, 28, 13; 20 | 39, 1, 24, 17 | 48 '
              '| 7.7 | 0.74 | 7.0 |\n'
              '| Mud 0.01 mm (0.09 mm/s) | 36, 1, 12, 5; 46 | 27, 1, 12, 6 | '
              '43 | 7.0 | 0.86 | 2.4 |\n'
              '| Mud 0.07 mm (4 mm/s) | 74, 1, 4, 1; 7 | 61, 0, 2, 1 | 79 | '
              '6.8 | 0.59 | 0.7 |\n'
              '| Steps of 5 years | 38, 2, 25, 12; 23 | 30, 1, 26, 17 | 45 | '
              '7.0 | 0.82 | 6.2 |\n'
              '| Tidal excursion 1.2 km | 90, 3, 1, 0; 6 | 94, 0, 0, 0 | 93 | '
              '5.7 | 0.51 | 0.2 |\n'
              '\n'
              '- Older ground: 0.8 to 1.35 m/s gives much the same '
              'shares; at 0.5 m/s the front is lost and the prodelta is '
              'built of older ground.\n'
              '- The tidal range matters most. With 4 m, the spring '
              'tide, the estuary and the front lose ground and 90 % '
              'leaves the grid. Without tide everything stays in the '
              'estuary.\n'
              '- Factor: from 3 to 30 m/ka the prodelta takes 22 to 28 %. '
              'With 1 m/ka the bed answers so slowly that 500 years are not '
              'enough (12 %, 23 % in the last century).\n'
              '- Mud: finer mud leaves the grid, coarser mud stays in '
              'the estuary. The prodelta gets less in both.\n'
              '- Half the time step changes little.',
        cellside=1000.0,
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={},
        toml='[sediments]\n'
        '# 1, 0.1 mm: the older ground, everything that is there at the '
        'start. Taken as sand of the\n'
        '# same size as the river\'s (the estuary is mostly sand, Harris et '
        'al. 1993), but firmer: see\n'
        '# critical_velocity. The river brings none\n'
        '# 2, 0.1 mm: the mean size of the bed load of the river (Harris et '
        'al. 1996)\n'
        '# 3, 0.035 mm: not a measured grain size. It is the grain that '
        'settles '
        'at 1 mm/s, the speed\n'
        '# measured for the mud in sea water at 0.4 g/l, the mean of the '
        'river (Wolanski et al.\n'
        '# 1995, fig. 7, read from the plot). Faster in thicker sea water, '
        'slower in fresh water:\n'
        '# NOTE.md shows other sizes. The grains measure 0.005 mm in '
        'suspension (Wolanski et al. 1995)\n'
        '# and 0.007 to 0.018 mm on the prodelta (Harris et al. 1993)\n'
        'diameters = [0.1, 0.1, 0.035]  # mm\n'
        'base_fractions = [1, 0, 0]\n' +
        _time(0.01, 50, 0) +
        '[tide]\n'
        '# 2.46 m, derived: 2 x the root of the summed squares of the '
        'amplitudes of M2, S2, N2, K1, K2\n'
        '# and O1 at Umuda Island (0.921, 0.590, 0.419, 0.305, 0.160, 0.147 '
        'm; Canestrelli et al.\n'
        '# 2010, fig. 3). The tide is 4 m at spring and 1 m at neap tides '
        '(Wolanski et al. 1995)\n'
        'range = 2.46  # m\n'
        '# ASSUMED: how fast the bed gives way; NOTE.md shows 1, 3, 10 and '
        '30\n'
        'factor = 10  # m/ka\n'
        '# River sediment 0.5 m/s: the mud of the bed starts to erode '
        '(Wolanski et al. 1995); ASSUMED\n'
        '# the same for the sand.\n'
        '# Older ground 1 m/s: ASSUMED, not measured for the Fly. Chosen '
        'because its channels keep\n'
        '# about 1 m/s and their area. With the drag that makes 0.5 m/s 0.3 '
        'Pa (Canestrelli et al.\n'
        '# 2010) it is 1.2 Pa; 0.1 to 5 Pa are usual (Winterwerp et al. '
        '2012). Firm ground is known\n'
        '# there: compacted fine sand in cores, clays under the sand banks '
        '(Harris et al. 1993)\n'
        'critical_velocity = [1, 0.5, 0.5]  # m/s, per sediment\n'
        '[[channel]]  # Fly River\nfactor = 1\n'
        '# water: mean 6500 m3/s, varying by only 25 % with the seasons, so '
        'it stands for the whole\n'
        '# year (Wolanski et al. 1997, as cited by Harris et al. 2004)\n'
        'flood_share = 1\n' +
        MEASURED + ' 85 Mt/a, 10 % of it bed\n'
        '# load, taken as the sand (Harris et al. 1993, 1996), the load '
        'before the mine;\n'
        '# ASSUMED: 2650 kg/m3 and porosity 0.4\n'
        'sources = [  # x (m), y (m), water (m3/s), sediment of each type '
        '(m3/s)\n' + row + ']\n'
        '[provenance]  # tells the river\'s own sediment from the older '
        'ground the tides rework\n'
        'basement = "old_ground"\nchannel = ["river"]\n')


@example
def strandplain_drift():
    z = profile([0, 4, 12, 14, 16], [40, 0, -6, -30, -50]) + noise(0.3, 7, 6)
    src = [_river(1500, 300, 0.001, 0.009, 0.005)]
    return dict(
        title='Strandplain drift: wave-built shoreface fed by longshore drift',
        process='small river in the south, oblique swell from the south-east',
        analog='Nayarit strandplain, Pacific coast of Mexico',
        check='Shoreline prograding 1-3 km, most at the river and tapering '
              'downdrift to the north (asymmetric strandplain), sandy '
              'shoreface over offshore mud.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.5, 0.5]) + _time(2, 50, 0) +
        _disp(0.05) + _channel(src, comment='feeder river') +
        _wave(135, 1.5, 9, 1.0, 0.3))


# 3 ------------------------------------------------------------- carbonates
# Waves off Saadiyat, north-western sector (Hamza et al. 2018, table 4): middle
# of the class of the significant height (m), share of the time; the periods
# (s) are those of fig. 7, the longest with the highest waves (ASSUMED)
SAADIYAT = [(0.125, 3.5, 0.0723), (0.375, 3.5, 0.0559), (0.75, 5.0, 0.0701),
            (1.25, 6.7, 0.0353), (1.75, 7.5, 0.0038), (2.25, 7.5, 0.0006)]


@example
def ooid_ramp():
    # Shore at 1 km; 2, 5 and 10 m of water 0.7, 1.25 and 2.9 km off it
    # (Loreau and Purser 1973, fig. 9), then 35 cm/km
    z = profile([0, 1, 1.7, 2.25, 3.9, 16],
                [1.5, 0, -2, -5, -10, -14.24]) + noise(0.1, 8, 6)
    sea = [[0, 0.2], [0.5, 0.2], [1.8, 1], [3.1, 1], [5.8, 0], [7.1, 0]]
    waves = ''.join(
        f'[[wave]]  # {h:g} m high, {100 * f:.2f} % of the time\n'
        'factor = 1\n'
        f'sed_factor = {f:g}\n'
        f'sources = [[90, {h / 2:g}, {t:g}]]  # azimuth (deg), amplitude (m), '
        'period (s)\n' for h, t, f in SAADIYAT)
    return dict(
        title='Ooid ramp: carbonate ramp without a rim',
        process='open coast swept by the waves of the north-western wind, over '
                'the last 7.1 thousand years: ooids grow in less than 3 m of '
                'water, skeletal sand down to the end of the grid; the waves '
                'carry both down the slope; sea level rises 1 m above '
                'today\'s and falls back',
        analog='Ooid sands of western Sabkha Matti near Sila, Abu Dhabi, '
               'Persian Gulf (Loreau and Purser 1973, pp. 288-290, figs. 8 '
               'and 9)',
        check='A gentle ramp without a rim, with a shoal of ooid sand along '
              'the shore. At the end the water is 2, 5 and 10 m deep at 0.9, '
              '1.25 and 6.0 km from the shore (map: 0.7, 1.25 and 2.9 km). '
              'Ooids make up 94 % of the top 10 cm in less than 1 m of water, '
              '89 % at 1-2 m, 80 % at 2-5 m and 5 % at 5-10 m (nature: '
              'nearly pure on a flat 0.5 km wide down to about 2 m, then '
              'rapidly skeletal sand; 10-90 % at 2-5 m on the tidal delta '
              'near Abu Dhabi). The deposit is at most 4.8 m thick (mean '
              'along the coast) and thinner than 2 m in 90 % of the sea '
              '(nature: up to about 10 m, large areas less than 2 m; Kassler '
              '1973). Steepest slope 0.5 degrees (mean along the coast; 1.3 '
              'between two cells).\n\n'
              '**What is put in and what comes out.** Put in: the sea floor '
              'at the start is today\'s, so the agreement of the 2 and 5 m '
              'contours proves little; the depths where ooids grow are '
              'given. The thickness follows from the ASSUMED growth rates: '
              'with ooids at half and at twice the rate it is 4.0 and 5.9 m. '
              'Results: the ooids stay in a belt along the shore, the '
              'ooid share falls with depth, and the front of the shoal '
              'steepens from 0.3 to 0.5 degrees but builds no rim. The shore ends 1.0 km farther out; this '
              'comes from the fall of sea level: with today\'s sea level '
              'throughout it does not move, and without growth it goes back '
              '0.3 km.\n\n'
              '**Limits.** The 10 m contour ends at twice its distance on '
              'the map: the floor there is nearly flat, and 1.4 m of skeletal '
              'sand moves the contour far. At 2-5 m there are more ooids than '
              'the rapid change at Sila suggests. The front of the shoal '
              'becomes uneven along the coast (its 3 m contour by 0.5 km), '
              'from the small relief of the start and waves that come '
              'exactly square to the coast; with waves at 45 degrees it stays '
              'straight. No tide, no currents along the coast, no wind-blown '
              'sand, no mud. The well-known ooid shoals of eastern Abu Dhabi '
              'are not used: they lie on tidal deltas, which need tides and '
              'inlets.\n\n'
              '**Measured inputs.** Distances of the 2, 5 and 10 m contours: '
              'read from fig. 9 of Loreau and Purser (1973). Slope farther '
              'out 35 cm/km (Purser and Seibold 1973, p. 3). Ooids 0.35 mm '
              '(0.3-0.4 mm on the flat, Loreau and Purser). Skeletal sand '
              '0.5 mm: the limit between the medium and the coarse shell '
              'sands of Wagner and van der Togt (1973, types 1 and 2). Ooids '
              'in less than 3 m of water (Wagner and van der Togt, p. 140). '
              'Sea level: 0.2 m above today\'s 7.1-6.9 thousand years ago, at '
              'least 1 m after 5.3-4.6, today\'s by 1.4-1.2 (Lokier et al. '
              '2015). Waves: heights and their share of the time in the '
              'north-western sector, measured in 6 m of water off Saadiyat '
              '(Hamza et al. 2018, table 4), one group for each class.\n\n'
              '**ASSUMED.** Growth 1.0 m/ka for ooids and 0.2 m/ka for '
              'skeletal sand (no source gives a rate; not fitted). The sea '
              'floor of 7.1 thousand years ago is today\'s. Land rising 1.5 m '
              'in 1 km; relief of 0.1 m. Sea level straight between the '
              'dates, 1 m from 5.3 to 4.0 thousand years ago (1 m is a '
              'minimum). Ooids grow fully from 0.5 to 2 m of water; skeletal '
              'sand fully from 2 m to 20 m, the wave base (Purser and Seibold '
              '1973), and none below 36 m. The waves of Saadiyat, some 270 km '
              'to the east, hold at Sila and in deep water; they come square '
              'to the coast; the highest waves have the longest periods; '
              'waves from other directions are left out.\n\n'
              '**Sources.** Purser, B.H. (ed.) 1973, The Persian Gulf, '
              'Springer, doi:10.1007/978-3-642-65545-6 (chapters by Kassler, by Loreau and Purser, by Purser '
              'and Seibold, and by Wagner and van der Togt). Lokier et al. '
              '2015, Quaternary Research, doi:10.1016/j.yqres.2015.04.007. '
              'Hamza et al. 2018, Water 10, 985, doi:10.3390/w10080985.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={'sealevel': (sea, 'sea level (time ka, level m); 0 is '
                             '7.1 ka ago'),
                'ooid_level': ([[-3, 0], [-2, 1], [-0.5, 1], [0, 0]],
                               'growth of ooids vs elevation above sea level '
                               '(m)'),
                'skeletal_level': ([[-36, 0], [-20, 1], [-2, 1], [0, 0]],
                                   'growth of skeletal sand vs elevation '
                                   'above sea level (m)')},
        toml='[sediments]  # ooids, skeletal sand\n'
        'diameters = [0.35, 0.5]  # mm\nbase_fractions = [0, 1]\n' +
        _time(0.1, 71, 0, 'sealevel') +
        '[wave_fronts]\ntransport = "average"\n' + waves +
        '[[growth]]  # ooids\nfactor = 1  # m/ka, ASSUMED\nsed_id = 1\n'
        'level_curve = { include = "{D}/curves/ooid_level.toml" }\n'
        '[[growth]]  # skeletal sand\nfactor = 0.2  # m/ka, ASSUMED\n'
        'sed_id = 2\n'
        'level_curve = { include = "{D}/curves/skeletal_level.toml" }\n')


TEXTS09 = dict(
    title=(
        'Windward rim: barrier reef in front of a lagoon'),
    process=(
        'a barrier reef facing the trade wind grows for 8.3 thousand years '
        'on an older, drowned limestone while the sea rises 8 m; reef grows'
        ' only where the fastest waves at the bed, those of rare storms, '
        'are fast enough to keep sediment off it, and sand settles '
        'elsewhere; the waves carry loose reef sand behind the crest'),
    analog=(
        'Belize barrier reef at Carrie Bow Cay (Ruetzler and Macintyre '
        '1982; Shinn et al. 1982; Gischler and Hudson 2004)'),
    check=(
        'A reef with a steep front that reaches the sea, a sand flat behind'
        ' it, and a lagoon that deepens to the west. The report gives '
        'places in metres along the measured transect (0 is 2.74 km from '
        'the west edge of the grid). The bed lies less than 1 m deep for '
        '534 m behind the front of the crest, then slopes to 4.1 m of water'
        ' 1 km and 14.8 m 2 km behind it. The top metre of the flat is 77 %'
        ' loose sand (nature: sand and rubble); at the crest 31 % is loose '
        '(cores: 31 %, put in).\n\n'
        '**What does not agree.** The front of the crest lies at 444 m, 170'
        ' m too far seaward (nature: 275 m). There is no water over core '
        'RC1, where nature has 6.7 m, and 2.9 m instead of 10 m at 480 m. '
        'Seaward of 540 m the reef drowns: 33.5 m of water at 595 m, where '
        'nature has a sand trough 23 m deep, and no outer ridge (nature: '
        '12-14 m deep at 625-645 m). Cells of 25 m are too large for that '
        'ridge: with 12.5 m the bed at the shelf edge is steeper than 30 '
        'degrees, reef grows there, and a ridge one cell wide stands 11 m '
        'above the bed behind it, 23 m deep at 648 m. The flat is more than'
        ' twice too wide (nature: about 200 m) and lies at sea level. The '
        'lagoon is 17.5 m deep at the west edge (core CB2, close to it: 7.3'
        ' m). No waves pass the crest (another model for this reef: 12-21 %'
        ' of their height). The reef top under the cay reaches the sea 4.8 '
        'thousand years ago; 21 of the 36 dated corals of the barrier lie '
        'below it, as a coral must, and 15 above it, by up to 5.3 m.\n\n'
        '**What the speed curve does.** Without it '
        '(`variants/no_speed_curve.toml`) the crest is at the same place, '
        'the flat reaches to the west edge and there is no lagoon; the bed '
        'at 595 m comes up to 12.9 m. With it reef grows where the storm '
        'moves the water at the bed faster than 0.6 m/s, and quiet sand '
        'settles elsewhere. Behind the reef and on the deep outer slope the'
        ' water is slower. Without the storm no reef reaches the sea.\n\n'
        '**What is put in and what comes out.** Put in: the older limestone'
        ' with its edge, sea level, the growth rate, its decrease with '
        'depth, the limits of speed, the waves, and the shares of bound '
        'reef and loose sand. No map says where the reef is. Results: the '
        'place of the crest, the flat, the lagoon, the loose sand on the '
        'flat. The crest stays at 422-445 m with half the time step, cells '
        'of 50 and 12.5 m, usual waves from 52 or 97 degrees or of 1.4 m '
        'and 6.8 s, and another older surface behind the reef. It lies at '
        '445 m with a limit of 0.5 m/s and at 360 m with 0.8 m/s; at 311 m '
        'with a storm of 3 m and 7.5 s; at 335 m if the speeds of the paper'
        ' are those of the root-mean-square wave; at 228 m with a surface '
        'rate of 3.25 m/ka and 536 m with 7.8 m/ka. The depth of the lagoon'
        ' in the west depends on the ASSUMED older surface: 12.5 m at the '
        'west edge if that is level and 7.5 m if it rises to 10.8 m.\n\n'
        '**Measured inputs.** Older limestone: 15.7 m deep under the cay; '
        'not reached at 25.0 m in core RC1, 60 m seaward of the crest '
        '(Shinn et al. 1982, table 5); at least 35 m deep under the sand '
        'trough (23 m of water, more than 12 m of sand); shelf edge at 645 '
        'm (Ruetzler and Macintyre 1982); slopes below it from James and '
        'Ginsburg (1979). Sea level: solid line of fig. 5 of Gischler and '
        'Hudson (2004), digitised. Growth 4.9 m/ka at the surface: the mean'
        ' of their 10 pairs of dates from 5 m of water or more, each '
        'divided by the growth law at its depth; 68.7 % corals and cemented'
        ' rock, 31.3 % loose (the same). Growth falls in a straight line '
        'from the surface to 0 at 51 m (coral Montastrea annularis at '
        'Carrie Bow Cay, Graus and Macintyre 1982, p. 445). Sand of quiet '
        "water at a tenth of the reef's rate (Shinn et al. 1982, p. 73). "
        'Usual waves 1.0-1.5 m high, 4-5 s (Kjerfve 1982, p. 60), from 74.5'
        ' degrees (Burke 1982), 70 % of the time. Storm: the largest waves '
        'in 2005-2013 outside the hurricane season, 3.8 m and 9.1 s '
        '(Guannel et al. 2016, table 2). Friction of live coral 0.2 (the '
        'same, table 1). Limits of reef growth: below 0.6 m/s at the bed '
        'sediment covers it, above 4 m/s it is bare pavement, and on slopes'
        ' over 30 degrees no sediment stays (Graus and Macintyre 1989).\n\n'
        '**ASSUMED.** The limits of speed say where reefs occur; here '
        'growth is full between them and nothing outside. The wave height '
        'of the paper is the significant one. The limit of 4 m/s is never '
        'reached (at most 2.7 m/s). The storm lasts one of 14000 '
        'three-hourly records; its share of the time only matters for the '
        'sand it moves, because the fastest waves of all count for growth. '
        'It comes from the direction of the usual waves. The older surface:'
        ' at its least possible depth where a core or probe did not reach '
        'it, 21 m deep 3.1 km behind the cay, straight between; its slope '
        "below the edge is today's; relief 0.5 m. Bound reef does not move:"
        ' it is put in as blocks of 10 m. Loose sand 1 mm (medium sand to '
        'gravel in the grooves, no median given), sand of quiet water 0.18 '
        'mm (very fine to medium). The usual height is a significant one, '
        'so the run has 0.88 m as root-mean-square height. No hurricanes, '
        'tides or currents.\n\n'
        '**Sources.** Ruetzler, K. and Macintyre, I.G. (eds) 1982, '
        'Smithsonian Contributions to the Marine Sciences 12 (chapters by '
        'Ruetzler and Macintyre, by Kjerfve, by Shinn et al., by Graus and '
        'Macintyre, and by Burke). Graus, R.R. and Macintyre, I.G. 1989, '
        'Coral Reefs 8, 9-18. Gischler, E. and Hudson, J.H. 2004, '
        'Sedimentary Geology 164, 223-236. James, N.P. and Ginsburg, R.N. '
        '1979, International Association of Sedimentologists Special '
        'Publication 3 (extracts reprinted in 1990). Guannel, G. et al. '
        '2016, PLoS ONE 11, e0158094, doi:10.1371/journal.pone.0158094.'))


# The older limestone under the reef at Carrie Bow Cay: metres along the study
# transect of Ruetzler and Macintyre (1982, fig. 5; 0 in the lagoon, reef crest
# at 245-275 m, seaward positive) and height (m, today's sea level is 0).
# Measured: 15.7 m deep under the cay; not reached at 25.0 m in core RC1 (60 m
# seaward of the crest; Shinn et al. 1982, table 5); at least 35 m deep under
# the sand trough at 595 m (23 m of water and more than 12 m of sand); the edge
# at 645 m; from there today's slopes (James and Ginsburg 1979): 50 degrees to
# 65 m, a wall to 120 m, 37.5 degrees to 140 m and 25 degrees to 200 m, then 10
# degrees. The rest is ASSUMED: straight lines through the least depths, 21 m
# 3.1 km behind the cay, and that the slope was then as it is today
CARRIE_BOW_ROCK = ([-3010, 90, 335, 595, 645, 668.6, 670.2, 696.3, 825, 1960],
                   [-21, -15.7, -25, -35, -36.9, -65, -120, -140, -200, -400])
CARRIE_BOW_ZERO = 2740.0   # m from the west: the zero of the transect
# Sea level (ka before present, m), the solid line of Gischler and Hudson
# (2004, fig. 5), digitised; 0 today
BELIZE_SEA = [(8.5, -9.23), (8.3, -8.11), (8, -6.64), (7.5, -4.82),
              (7, -3.54), (6.5, -2.72), (6, -2.21), (5.5, -1.84), (5, -1.58),
              (4.5, -1.35), (4, -1.17), (3.5, -0.98), (3, -0.81),
              (2.5, -0.65), (2, -0.51), (1.5, -0.4), (1, -0.29),
              (0.5, -0.18), (0, 0)]
# m/ka at the surface: the mean of the 10 pairs of dates of Gischler and Hudson
# (2004, tables 1 and 2) that grew under 5 m of water or more, each divided by
# the growth law at its depth
REEF_RATE = 4.9
REEF_BOUND = 0.687   # corals and cemented rock; the rest is loose sand
LAGOON_RATE = 0.49   # m/ka, a tenth of the reef's (Shinn et al. 1982, p. 73)
# Speed of the waves at the bed (m/s) between which Caribbean reefs build, and
# the slope (degrees) above which no sediment stays, so that corals grow in
# slower water too (Graus and Macintyre 1989, fig. 1 and pp. 13-14). The step
# at 0.6 m/s is drawn as a short ramp up to their 0.62 m/s
REEF_SPEED = [[0.6, 0], [0.62, 1], [4, 1], [4, 0]]
REEF_SLOPE = 30


def carrie_bow_rock(cs=25.0, relief=0.5, seed=9):
    """The surface of the older limestone, with an ASSUMED relief (m, standard
    deviation) of about 100 m across"""
    nx, ny = round(4000 / cs), round(1000 / cs)
    x = np.arange(nx) * cs - CARRIE_BOW_ZERO
    r = smooth(np.random.default_rng(seed).standard_normal((nx, ny)), 6)
    return np.interp(x, *CARRIE_BOW_ROCK)[:, None] + r / r.std() * relief


@example
def windward_rim():
    sea = [[round(8.3 - t, 1), z] for t, z in BELIZE_SEA[1:]]

    def grow(name, rate, sed, curve, more=''):
        return (f'[[growth]]  # {name}\nfactor = {rate:.4g}  # m/ka\n'
                f'sed_id = {sed}\n'
                'level_curve = { include = "{D}/curves/reef_level.toml" }\n'
                f'bed_speed_curve = {{ include = "{{D}}/curves/{curve}.toml" '
                '}\n' + more)
    slope = f'bed_speed_slope = {REEF_SLOPE}  # degrees\n'
    reef = (grow('bound reef', REEF_RATE * REEF_BOUND, 1, 'reef_speed',
                 slope),
            grow('loose sand of the reef', REEF_RATE * (1 - REEF_BOUND), 2,
                 'reef_speed', slope))
    lagoon = grow('sand of quiet water', LAGOON_RATE, 3, 'quiet_speed')
    # the same without the speed curves, for the variant
    path = 'examples/09_windward_rim'
    free = {g.replace('{D}', path): '\n'.join(
        k for k in g.replace('{D}', path).split('\n') if 'speed' not in k)
        for g in reef}
    return dict(
        TEXTS09,
        cellside=25.0,
        maps={'bathymetry': ('BATHYMETRY', carrie_bow_rock())},
        curves={'sealevel': (sea, 'sea level (time ka, level m); 0 is 8.3 ka '
                             'ago (Gischler and Hudson 2004, fig. 5)'),
                'reef_level': ([[-51, 0], [0, 1], [0, 0]], 'growth vs '
                               'elevation above sea level (m): the straight '
                               'line of Graus and Macintyre (1982)'),
                'reef_speed': (REEF_SPEED, 'growth of the reef vs the speed '
                               'of the waves at the bed (m/s): Graus and '
                               'Macintyre (1989)'),
                'quiet_speed': ([[0.6, 1], [0.62, 0]], 'sand of quiet water '
                                'vs the speed of the waves at the bed (m/s): '
                                'where the reef does not grow')},
        variants={'no_speed_curve': (
            [], 'the reef grows alike in quiet and in rough water',
            {**free, '\n' + lagoon.replace('{D}', path): ''})},
        toml='[sediments]  # bound reef (blocks no wave moves), loose reef '
        'sand, sand of quiet water\n'
        'diameters = [10000, 1, 0.18]  # mm\nbase_fractions = [1, 0, 0]\n' +
        _time(0.1, 83, -8.11, 'sealevel') +
        '[wave_fronts]\ntransport = "shoreface"\nfriction = 0.2  # live '
        'coral\n'
        '[[wave]]\nfactor = 0.7  # share of the time\nsed_factor = 1\n'
        'sources = [[74.5, 0.442, 4.5]]  # azimuth (deg), amplitude (m): '
        'root-mean-square height 0.884 m = 1.25 m / 1.414, period (s)\n'
        '[[wave]]  # the largest waves outside hurricanes\n'
        'factor = 7.1e-5  # share of the time: 1 of 14000 records\n'
        'sed_factor = 1\nsources = [[74.5, 1.344, 9.1]]  # '
        'root-mean-square height 2.687 m = 3.8 m / 1.414\n' +
        ''.join(reef) + lagoon)


@example
def lagoon_ring():
    r = np.hypot(XK - 8, YK - 5)
    # summit platform at -18 m ringed by a shallow rim
    z = np.interp(r, [0, 2.6, 3.1, 3.5, 4.2, 7, 12],
                  [-18, -16, -6, -6, -60, -600, -1500])
    z += noise(0.3, 10, 6)
    tect = np.interp(r, [0, 12], [1.0, 0.6])     # subsiding volcano
    sl = [[0, 0], [100, 10]]
    return dict(
        title='Lagoon ring: atoll on a subsiding volcanic cone',
        process='thermal subsidence, carbonate growth by depth and wave '
                'energy, swell from all sides',
        analog='Enewetak / Bikini atolls, Marshall Islands',
        check='Ring-shaped reef keeping up at sea level, deeper central '
              'lagoon with fine sediment, steep outer flanks; windward side '
              'better developed.',
        maps={'bathymetry': ('BATHYMETRY', z), 'subsidence': ('TECTONICS',
                                                              tect)},
        curves={**_curves('disp_level', 'carb_level', 'carb_energy'),
                'sealevel': (sl, 'sea level (time ka, level m)')},
        toml=_sed(MIXED, [0.0, 0.2, 0.8, 0.0]) + _time(2, 50, 0, 'sealevel')
        + _disp(0.03) + _wave([90, 0, 180, 270], 1.5, 10) +
        _growth(1.0, 4, energy=True) +
        '[[tectonics]]\nfactor = -0.3  # m/ka, subsidence\n'
        'map = "{D}/maps/subsidence.grid"\n')


@example
def reef_versus_river():
    z = profile([0, 4, 13, 14, 16], [40, 0, -30, -150, -300]) + \
        noise(0.3, 11, 6)
    gmap = 1.0 - 0.95 * np.exp(-((YK - 3.0) / 2.0) ** 2) * \
        np.clip((10 - XK) / 6, 0, 1)                  # turbid water near river
    src = [_river(3000) + [0.0]]  # no carbonate from the river
    return dict(
        title='Reef versus river: mixed carbonate-siliciclastic shelf',
        process='river in the south, reef growth suppressed in its turbid '
                'plume (growth map)',
        analog='Central Great Barrier Reef shelf (Burdekin River), Australia',
        check='Clastic wedge in the south, carbonate in clear water to the '
              'north, a reef at the shelf break, interfingering at the '
              'clastic-carbonate boundary.',
        maps={'bathymetry': ('BATHYMETRY', z), 'clarity': ('GROWTH', gmap)},
        curves=_curves('disp_level', 'carb_level', 'carb_energy'),
        toml=_sed(MIXED, [0.0, 0.4, 0.6, 0.0]) + _time(2, 50, 0) +
        _disp(0.03) + _channel(src, comment='river') +
        _wave(90, 1.5, 9) + _growth(0.5, 4, energy=True, gmap='clarity'))


@example
def pinnacle_field():
    z = profile([0, 16], [-10, -35]) + noise(0.5, 12, 6)
    seeds = [(3, 2.5), (5, 7.5), (7.5, 4.5), (10, 1.8), (10.5, 7.8),
             (13, 5.2), (4.2, 5.0), (8.5, 8.8)]
    hill = sum(gauss(x, y, 0.45) for x, y in seeds)
    z += 6 * hill                                     # knolls on the ramp
    gmap = np.clip(hill * 1.2, 0.05, 1.0)             # reef seeds
    sl = [[0, 0], [100, 30]]
    return dict(
        title='Pinnacle field: isolated reefs on a drowning ramp',
        process='fast relative rise, growth only where reef seeds exist',
        analog='Silurian pinnacle reefs of the Michigan Basin; modern '
               'pinnacles of the South China Sea',
        check='Steep-sided isolated build-ups that keep up with sea level '
              'while the ramp between them drowns and gets only thin mud.',
        maps={'bathymetry': ('BATHYMETRY', z), 'reef_seeds': ('GROWTH', gmap)},
        curves={**_curves('disp_level', 'carb_level'),
                'sealevel': (sl, 'sea level (time ka, level m)')},
        toml=_sed(MIXED, [0.0, 0.3, 0.7, 0.0]) + _time(2, 50, 0, 'sealevel')
        + _disp(0.02) + _growth(2.0, 4, gmap='reef_seeds'))


# 4 -------------------------------------------------------------- deepwater
def _slope(seed, brk=4.0, shelf=0.002, slope=0.05, rise=0.008):
    zb = -10 - shelf * 1000 * brk
    zt = zb - slope * 1000 * 3.0
    z = profile([0, brk, brk + 3.0, 16],
                [-10, zb, zt, zt - rise * 1000 * (16 - brk - 3.0)])
    return z + noise(0.5, seed, 6)


# Navy Fan, km from the south-west corner of the map. Depths (m): points read
# by eye off the 10 m contours of Normark and Piper (1984, fig. 2); below 1890
# in the north-west basin and in the middle of the south-west basin, where the
# figure has no contour, ASSUMED so that the floor falls less than 1:500.
NAVY_DEPTHS = {
    1650: [
        (51.08, 30.81)],
    1665: [
        (47.42, 30.81)],
    1685: [
        (46.08, 31.13)],
    1700: [
        (42.26, 35.48), (42.31, 34.41), (42.04, 33.6), (40.97, 33.06),
        (41.51, 32.58), (42.2, 31.99), (43.01, 31.51), (44.62, 31.94),
        (45.43, 31.83), (45.16, 31.51), (44.62, 31.67), (43.66, 31.08),
        (41.67, 31.24), (41.02, 30.75), (41.02, 30.38), (41.67, 30.11),
        (41.13, 28.76)],
    1710: [
        (41.83, 35.48), (41.83, 34.3), (40.86, 33.49), (39.95, 32.96),
        (40.59, 32.42), (43.17, 31.24), (41.67, 31.34), (40.59, 30.54),
        (40.43, 30.11), (40.81, 29.03)],
    1720: [
        (41.45, 36.02), (41.4, 34.68), (40.32, 33.6), (39.68, 32.96),
        (40.32, 32.26), (41.13, 31.88), (40.59, 31.29), (39.89, 30.48),
        (40.22, 29.3), (39.25, 28.49)],
    1730: [
        (40.48, 36.45), (40.54, 35.22), (39.52, 34.14), (38.92, 33.06),
        (39.09, 32.26), (39.78, 32.04), (39.09, 31.83), (38.6, 31.08),
        (39.14, 29.57), (38.44, 28.23)],
    1740: [
        (40, 36.29), (39.89, 35.38), (39.35, 34.78), (38.71, 33.76),
        (37.96, 33.06), (38.28, 32.37), (38.01, 32.15), (37.9, 30.91),
        (37.74, 30.11), (37.96, 28.76)],
    1750: [
        (38.17, 36.45), (38.17, 34.95), (37.74, 33.87), (36.88, 33.6),
        (37.58, 32.74), (37.04, 32.26), (36.77, 31.45), (36.13, 30.65),
        (33.87, 30.05)],
    1760: [
        (37.42, 36.29), (37.42, 34.14), (36.29, 33.76), (36.13, 33.33),
        (36.88, 32.74), (36.18, 32.53), (35.86, 31.18), (35.48, 30.65),
        (34.14, 30.38)],
    1770: [
        (36.88, 36.45), (36.45, 34.68), (35.48, 34.25), (34.89, 33.6),
        (35.7, 32.96), (34.68, 32.53), (34.62, 31.18), (34.84, 30.43),
        (33.76, 30.48)],
    1780: [
        (35.48, 36.83), (35.86, 36.29), (34.95, 35.32), (34.41, 33.98),
        (34.52, 33.6), (34.03, 32.96), (34.57, 32.8), (34.19, 32.15),
        (34.14, 30.97)],
    1790: [
        (34.95, 37.1), (34.25, 35.48), (33.55, 34.41), (33.92, 33.44),
        (33.39, 32.69), (34.41, 32.9), (33.98, 32.37), (32.58, 31.88),
        (32.69, 31.61)],
    1800: [
        (34.25, 37.63), (33.49, 35.48), (32.85, 34.52), (33.06, 33.87),
        (32.31, 33.71), (31.99, 32.53), (32.26, 31.4), (33.01, 31.56),
        (32.53, 30.91), (32.31, 30.27)],
    1810: [
        (32.9, 37.63), (32.58, 35.75), (32.26, 34.68), (31.67, 33.76),
        (31.4, 32.26), (31.61, 31.45), (32.2, 30.91), (31.51, 30.38),
        (31.34, 29.57), (33.33, 29.57), (34.68, 28.49)],
    1820: [
        (32.1, 37.47), (31.4, 36.02), (31.51, 34.95), (30.91, 33.6),
        (30.54, 32.53), (31.08, 31.61), (31.18, 30.91), (30.48, 30.54),
        (30.32, 29.57), (31.72, 28.49), (32.15, 28.98), (33.6, 27.9),
        (35.48, 27.69)],
    1830: [
        (31.08, 37.63), (30.22, 36.02), (30.54, 35.48), (30.91, 34.95),
        (30.38, 34.3), (30.32, 33.6), (29.52, 32.26), (29.84, 30.91),
        (29.35, 29.57), (30.11, 28.39), (31.18, 27.9), (32.26, 28.28),
        (33.87, 26.94), (35.75, 27.26)],
    1840: [
        (30.11, 37.85), (29.57, 36.83), (29.68, 35.75), (29.03, 34.68),
        (29.3, 34.14), (28.92, 33.06), (28.6, 31.99), (28.71, 30.91),
        (28.33, 29.57), (29.57, 27.96), (30.91, 27.26), (31.45, 26.61),
        (32.8, 26.13), (35.75, 26.61)],
    1850: [
        (28.49, 40.32), (29.35, 38.71), (28.87, 37.63), (28.82, 36.29),
        (28.17, 34.95), (27.85, 33.87), (28.23, 32.8), (26.99, 31.72),
        (26.83, 30.38), (28.23, 27.96), (29.57, 26.88), (30.38, 26.08),
        (32.8, 24.19), (32.8, 23.39)],
    1860: [
        (27.69, 41.94), (28.49, 39.52), (28.6, 38.71), (27.26, 37.1),
        (27.2, 35.75), (26.77, 34.68), (26.4, 33.76), (26.77, 32.69),
        (25.54, 31.45), (25.81, 29.84), (27.42, 27.15), (29.03, 25.81),
        (30.75, 24.19), (30.65, 22.31)],
    1870: [
        (26.34, 42.47), (28.12, 39.25), (26.72, 38.17), (26.34, 36.83),
        (25.11, 34.95), (25.54, 33.98), (25.27, 33.33), (24.25, 32.53),
        (24.46, 30.65), (25.27, 29.03), (26.34, 26.34), (28.23, 24.57),
        (26.88, 23.55), (25.27, 21.77)],
    1880: [
        (24.46, 44.89), (26.45, 43.01), (26.51, 40.86), (25.54, 38.98),
        (24.73, 37.1), (23.92, 36.02), (23.12, 34.41), (22.96, 35.48),
        (22.04, 29.41), (23.92, 27.96), (24.46, 26.34), (25.91, 24.73),
        (25.27, 22.58)],
    1890: [
        (23.92, 44.62), (24.09, 41.4), (23.92, 39.78), (23.23, 38.82),
        (22.31, 40.32), (21.77, 28.71), (22.85, 26.88), (24.46, 24.73),
        (24.46, 22.58)],
    1892: [
        (15.59, 53.23), (15.05, 51.61), (18.82, 50), (20.97, 47.85),
        (19.35, 47.31), (22.58, 45.7), (20.43, 43.55)],
    1900: [
        (19.35, 27.1), (20.97, 27.96), (21.77, 26.34), (23.12, 23.92),
        (23.44, 22.58), (22.31, 21.88)],
    1910: [
        (17.58, 26.61), (20.16, 26.72), (21.24, 25.81), (21.51, 23.66),
        (20.7, 22.31)],
    1920: [
        (16.67, 27.42), (17.2, 26.45), (18.98, 25.27), (18.55, 24.19),
        (16.67, 23.12), (16.45, 22.04), (16.94, 20.97), (12.37, 24.19),
        (12.37, 18.82), (13.98, 13.44), (16.67, 8.06), (9.14, 6.99),
        (16.4, 13.44)],
}
# Edge of the fan (same figure), open to the canyon in the east
NAVY_EDGE = [
    (14.84, 54.14), (15.59, 53.66), (19.35, 51.08), (22.58, 47.31),
    (26.08, 43.55), (28.49, 40.86), (30.11, 38.71), (31.18, 37.74),
    (34.14, 37.53), (37.1, 36.56), (40.86, 36.51), (41.61, 36.34),
    (42.47, 34.95), (43.01, 33.33), (43.55, 32.74), (45.7, 32.15),
    (47.42, 31.4), (51.08, 31.4), (51.08, 30.22), (47.58, 30.22),
    (46.24, 30.54), (45.16, 31.24), (44.35, 31.29), (43.28, 30.65),
    (42.47, 29.57), (40.86, 28.49), (37.63, 27.9), (36.83, 28.76),
    (34.95, 30.38), (33.33, 31.08), (32.74, 30.75), (32.74, 30.38),
    (34.95, 28.76), (36.02, 27.42), (36.18, 25.81), (35.48, 24.46),
    (34.95, 23.98), (32.8, 23.28), (30.11, 21.67), (27.69, 22.96),
    (26.88, 22.58), (24.73, 21.77), (22.04, 21.83), (19.35, 21.24),
    (17.74, 19.62), (17.47, 17.2), (16.4, 15.86), (18.82, 11.83), (19.89, 8.6),
    (16.83, 5.38), (7.96, 6.34), (9.14, 9.14), (11.29, 11.83), (11.56, 15.59),
    (10.75, 24.19), (10.75, 30.65), (11.29, 32.37), (11.72, 32.26),
    (11.83, 29.57), (12.9, 28.76), (14.78, 28.49), (16.13, 27.53),
    (18.82, 27.31), (21.51, 29.57), (22.58, 30.11), (22.85, 32.26),
    (22.69, 35.48), (22.15, 38.71), (20.43, 41.94), (19.35, 45.7),
    (18.55, 46.77), (14.52, 51.08), (14.25, 52.15)]
# Channel down the active system: x, y, depth of its floor (m), width (m; Normark
# and Piper 1984, fig. 1; between their sections ASSUMED)
NAVY_CHANNEL = [
    (51.08, 30.81, 1650, 700), (47.42, 30.81, 1665, 700),
    (45.43, 31.67, 1700, 710), (43.17, 31.24, 1712, 1000),
    (41.13, 31.88, 1722, 900), (39.78, 32.04, 1732, 840),
    (38.28, 32.37, 1742, 840), (37.58, 32.74, 1752, 700),
    (36.88, 32.74, 1762, 600), (35.7, 32.96, 1772, 430),
    (34.84, 32.58, 1783, 430), (34.09, 31.94, 1794, 430),
    (33.12, 31.45, 1803, 450), (32.2, 30.91, 1812, 450),
    (31.18, 30.86, 1821, 450), (30.11, 30.81, 1828, 450)]


def navy_floor(cs=250.0):
    """(elevation (m), is it fan) of Navy Fan on cells of cs m. Between the
    points linear over triangles; the channel cut in at least three cells of
    125 m wide; beside the fan basin sides of 50 m/km (ASSUMED, about the
    slope of the contours there)"""
    from matplotlib.path import Path
    from matplotlib.tri import LinearTriInterpolator, Triangulation
    nx, ny = int(51000 / cs), int(57000 / cs)
    x = (np.arange(nx) + 0.5)[:, None] * cs / 1000 * np.ones((1, ny))
    y = np.ones((nx, 1)) * (np.arange(ny) + 0.5)[None, :] * cs / 1000
    p = np.array([(a, b, d) for d, v in NAVY_DEPTHS.items() for a, b in v],
                 float)
    z = LinearTriInterpolator(Triangulation(p[:, 0], p[:, 1]), p[:, 2])(x, y)
    out = np.ma.getmaskarray(z)
    z = np.ma.filled(z, 0.0)
    for i, j in zip(*np.nonzero(out)):      # outside the points: the nearest
        z[i, j] = p[np.argmin((p[:, 0] - x[i, j]) ** 2 +
                              (p[:, 1] - y[i, j]) ** 2), 2]
    fan = Path(NAVY_EDGE).contains_points(
        np.c_[x.ravel(), y.ravel()]).reshape(nx, ny)
    z = smooth(z, max(1, round(2 * (250.0 / cs) ** 2)))
    q = np.pad(fan, 1)
    rim = np.argwhere(fan & ~(q[:-2, 1:-1] & q[2:, 1:-1] & q[1:-1, :-2] &
                              q[1:-1, 2:]))
    for i, j in np.argwhere(~fan):
        d = ((rim - (i, j)) ** 2).sum(axis=1)
        k = int(np.argmin(d))
        z[i, j] = z[tuple(rim[k])] - 50.0 * math.sqrt(d[k]) * cs / 1000
    for (xa, ya, da, wa), (xb, yb, db, wb) in zip(NAVY_CHANNEL[:-1],
                                                  NAVY_CHANNEL[1:]):
        dx, dy = xb - xa, yb - ya
        s = np.clip(((x - xa) * dx + (y - ya) * dy) / (dx * dx + dy * dy),
                    0, 1)
        off = 1000 * np.hypot(x - xa - s * dx, y - ya - s * dy)      # m
        z = np.where(off <= max((wa + wb) / 4, 187.5),
                     np.maximum(z, da + s * (db - da)), z)
    return -z, fan


NAVY_AREAS = ('upper fan', 'NW middle and lower fan', 'NW basin',
              'SW middle and lower fan', 'SW basin')
# Volume of the two measured beds in them, 1e6 m3 with pores, sand and mud
# (Bowen et al. 1984, table 1; trace: 0)
NAVY_BEDS = {'I': ((0, 0, 0, 0.6, 0), (1.5, 7, 12, 1.5, 0)),
             'II': ((0.9, 8, 0, 4.8, 0), (0.9, 4, 10, 3.6, 0))}


def navy_areas(fan, cs=250.0):
    """1 to 5: the areas of NAVY_AREAS, 0 off the fan; the lines between them
    read off Bowen et al. (1984, fig. 2)"""
    nx, ny = fan.shape
    x = (np.arange(nx) + 0.5)[:, None] * cs / 1000
    y = (np.arange(ny) + 0.5)[None, :] * cs / 1000
    # west edge of the upper fan, along the spur ridge in the south
    upper = x > np.interp(y, [0, 31.02, 33.23, 36.67],
                          [32.67, 32.67, 34.6, 36.64])
    north = (y > np.interp(x, [23.23, 32.2], [30.02, 30.81])) & \
        ((x > 21) | (y > 36))  # not the north end of the south-west basin
    nw = (y - 39.14) * (25.86 - 22.69) > (x - 22.69) * (41.77 - 39.14)
    sw = (x < 18.71) | (y < 21.51)
    out = np.where(north, np.where(nw, 3, 2), np.where(sw, 5, 4))
    # east of the upper fan's edge and south of the ridge: middle fan
    ridge = (y < 31.02) & (y < np.interp(x, [32.67, 37.63], [31.02, 27.9]))
    return np.where(fan, np.where(upper & ~ridge, 1, out), 0)


# Fan sediments, mm: 0.105 (3.25 phi, sand laid beside the channel; Bowen et
# al. 1984) and two of mud with the settling speeds they use for the mud of
# the north-west fan and of its basin, 3e-3 and 1e-3 m/s
NAVY_GRAINS = [0.105, 0.0615, 0.0365]


def navy_flows():
    """{bed: (water (m3/s), sediment (m3/s of grains, each size), duration
    (s), width (m), thickness (m))} of the two measured flows at section 2 of
    Bowen et al. (1984)"""
    out = {}
    for bed, u, h, seconds in (('I', 0.75, 20.0, 5e5), ('II', 1.5, 10.0, None)):
        sand, mud = (sum(v) for v in NAVY_BEDS[bed])
        grains = 0.6e6 * np.array([sand, 0.3 * mud, 0.7 * mud])  # m3; the
        # split of the mud ASSUMED
        water = 1000.0 * h * u
        if seconds is None:  # from the concentration at Froude number 1
            c = u * u / (1.65 * 9.81 * h)
            seconds = float(f'{grains.sum() / (water * c):.3g}')
        out[bed] = (water, grains / seconds, seconds, 1000.0, h)
    return out


TEXTS13 = dict(
    title='Basin-floor lobes: Navy Fan',
    process=
        'seven turbidity currents in 10 000 years on the real sea floor of '
        'a small fan in 1650 to 1920 m of water, 204 x 228 cells of 250 m; '
        'the two youngest widespread beds are measured, the other flows are '
        'assumed to be like the sandy one',
    analog=
        'Navy Fan, California Borderland (Normark et al. 1979; Piper and '
        'Normark 1983; Bowen et al. 1984; Normark and Piper 1984)',
    check=
        '**Main result.** The two measured beds, each run alone on today\'s '
        'sea floor, land on the right parts of the fan in part only. The '
        'middle and lower fan in the north-west gets about what it has in '
        'nature (Turbidite I 10.3 against 7, Turbidite II 11.1 against 12 '
        'million m3). The basin beyond it gets a third of its mud, and five '
        'times too much of the sandy bed stays on the upper fan. The shares '
        'change with the cell size, so they are no fine measure.\n\n'
        '**Read this first.** The run starts from today\'s sea floor, which '
        'already holds these beds and the lobes. It shows where flows go on '
        'it and what they lay, not how the present lobes were built. No '
        'value was fitted to the result.\n\n'
        'Matches:\n\n'
        '- Both flows leave the channel at its first bend and go on '
        'north-west over the bank, as in nature (Bowen et al. call it flow '
        'stripping).\n'
        '- North-west middle and lower fan: Turbidite II 11.1 against 12, '
        'Turbidite I 10.3 against 7.\n'
        '- Turbidite I in the south-west, 2.1 against 2.1 (3.0 and 0.8 with '
        'other cells, so partly luck). Its mud is 7 cm thick on the '
        'north-west middle and lower fan (median); measured 3 to 10 cm.\n'
        '- Turbidite I at the first bend: 0.50 m/s, 20 m thick, 22 m3/s of '
        'sediment; Bowen et al. derive 0.70 m/s, 25 m and 15 m3/s.\n\n'
        'Misses:\n\n'
        '- **The north-west basin gets a third of its bed:** 3.7 against 12 '
        'and 3.6 against 10. The mud is 10 cm thick in its southern half; '
        'measured 40 to 55 cm.\n'
        '- **Too much of Turbidite II stays on the upper fan:** 9.0 against '
        '1.8, most of it in a heap up to 9.8 m high beside the inflow. The '
        'measured bed is centimetres to decimetres thick.\n'
        '- **Too little of Turbidite II in the south-west:** 3.0 against '
        '8.4.\n'
        '- **Some goes where nature has none:** 0.7 and 1.5 to the '
        'south-west basin, 3.2 and 4.1 up the basin sides, whose slope is '
        'assumed.\n'
        '- **The currents take in too much water:** on the north-west fan '
        'and in the basin they carry 4 and 7 times the water that Bowen et '
        'al. derive, and they are too wide.\n'
        '- **The history piles up too high:** 18 m near the second bend. In '
        'nature all beds of the last 10 000 years together are less than 2 '
        'm thick; in the run 1.7 % of the fan gets more than that from the '
        'six sandy flows.\n'
        '- **The history digs too deep:** up to 7.6 m, and more than 2 m over '
        '1.9 km2 at the first bend and upstream of it. In nature these '
        'currents changed the older shape of the fan only slightly (Piper '
        'and Normark 1983).\n\n'
        '**Each measured flow alone** (the two variants). Net volume with '
        'pores, million m3. Nature: Bowen et al. (1984, table 1).\n\n'
        '| | Upper fan | NW middle and lower fan | NW basin | SW middle and '
        'lower fan | SW basin | Beside the fan |\n'
        '|---|---|---|---|---|---|---|\n'
        '| Turbidite I, run | 2.5 | 10.3 | 3.7 | 2.1 | 0.7 | 3.2 |\n'
        '| nature | 1.5 | 7 | 12 | 2.1 | 0 | - |\n'
        '| Turbidite II, run | 9.0 | 11.1 | 3.6 | 3.0 | 1.5 | 4.1 |\n'
        '| nature | 1.8 | 12 | 10 | 8.4 | 0 | - |\n\n'
        '**The flow at the sections of Bowen et al.** (1984, table 4; they '
        'derive these numbers from the bed and the channel). Where the '
        'current of the run has divided, speed and thickness are means and '
        'width, water and sediment are sums. For Turbidite II they give '
        'only about 1.5 m/s in the upper valley, a thickness of less than '
        '10 m at the bend and 40 % leaving the channel there.\n\n'
        '| | Speed (m/s) | Thickness (m) | Width (m) | Water (m3/s) | '
        'Sediment (m3/s) |\n'
        '|---|---|---|---|---|---|\n'
        '| Turbidite I, first bend | 0.50 | 20 | 6900 | 64 000 | 22 |\n'
        '| nature | 0.70 | 25 | 800 | 14 000 | 15 |\n'
        '| Turbidite I, north-west fan | 0.34 | 34 | 14 600 | 160 000 | 15 |\n'
        '| nature | 0.32 | 15 | 8000 | 38 000 | 16 |\n'
        '| Turbidite I, north-west basin | 0.20 | 71 | 20 700 | 280 000 | 6 '
        '|\n'
        '| nature | 0.12 | 75 | 3000 | 38 000 | 14 |\n'
        '| Turbidite II, first bend | 1.17 | 18 | 4500 | 80 000 | 174 |\n'
        '| Turbidite II, north-west fan | 0.72 | 30 | 14 600 | 280 000 | '
        '124 |\n'
        '| Turbidite II, north-west basin | 0.31 | 98 | 20 900 | 460 000 | '
        '54 |\n\n'
        '**Cell size.** Same table, other cells. In the 125 m run more '
        'stays near the inflow and less gets to the basin, so finer cells '
        'do not close the gap.\n\n'
        '| | Upper fan | NW middle and lower fan | NW basin | SW middle and '
        'lower fan | SW basin | Beside the fan |\n'
        '|---|---|---|---|---|---|---|\n'
        '| Turbidite I, 500 m | 0.8 | 10.5 | 3.7 | 3.0 | 0.9 | 3.7 |\n'
        '| Turbidite I, 250 m | 2.5 | 10.3 | 3.7 | 2.1 | 0.7 | 3.2 |\n'
        '| Turbidite I, 125 m | 10.5 | 8.6 | 1.1 | 0.8 | 0.2 | 1.5 |\n'
        '| Turbidite II, 500 m | 6.8 | 11.2 | 1.9 | 4.3 | 4.5 | 3.4 |\n'
        '| Turbidite II, 250 m | 9.0 | 11.1 | 3.6 | 3.0 | 1.5 | 4.1 |\n'
        '| Turbidite II, 125 m | 13.9 | 8.9 | 2.5 | 1.9 | 2.3 | 2.7 |\n\n'
        '**The history (`run.toml`).** Seven flows in the last 10 000 '
        'years: six like Turbidite II, 500 years apart from 10 to 7 ka ago, '
        'then one like Turbidite I at the end. The number is the sum of the '
        'beds counted on the two sides of the fan, four in the north and '
        'three in the south (Piper and Normark 1983). Turbidites I and II '
        'lie on both sides, so some flows are probably counted twice, and '
        'four to seven flows fit the cores. All but the youngest are older '
        'than 7000 years. Only two beds are measured: that the others were '
        'like Turbidite II, and their even spacing, are ASSUMED. Where a '
        'flow goes is a result.\n\n'
        '| Flow | Upper fan | NW middle and lower fan | NW basin | SW '
        'middle and lower fan | SW basin | Beside the fan |\n'
        '|---|---|---|---|---|---|---|\n'
        '| 1, sandy | 9.0 | 11.1 | 3.6 | 3.0 | 1.5 | 4.1 |\n'
        '| 2, sandy | 4.7 | 13.4 | 4.1 | 3.3 | 2.2 | 4.6 |\n'
        '| 3, sandy | 2.7 | 13.4 | 4.1 | 3.2 | 4.4 | 4.3 |\n'
        '| 4, sandy | 4.3 | 11.4 | 4.9 | 3.6 | 3.9 | 4.1 |\n'
        '| 5, sandy | 2.1 | 13.3 | 4.4 | 4.3 | 4.7 | 3.4 |\n'
        '| 6, sandy | 2.3 | 12.9 | 4.0 | 4.0 | 5.0 | 4.0 |\n'
        '| 7, muddy | 0.9 | 9.0 | 1.6 | 3.9 | 4.4 | 2.8 |\n'
        '| All | 25.9 | 84.5 | 26.8 | 25.3 | 26.1 | 27.1 |\n\n'
        'Every flow goes to both sides, most of it north. The part that '
        'goes south grows as the beds fill the way north: the last flow, '
        'the same as Turbidite I alone, lays 8.3 in the south instead of '
        '2.8. Four flows instead of seven (three sandy, one muddy) give '
        '20.8, 45.1, 14.6, 12.7, 10.4 and 15.6.\n\n'
        '**Do lobes form?** Lobes of nature are 2 to 3 km long and 5 to 10 '
        'm high (Normark et al. 1979). In a trial that is not stored, 20 '
        'sandy flows 100 years apart (the spacing and their likeness to '
        'Turbidite II ASSUMED) stand for the frequent sandy flows of the '
        'lowstand, 18 000 to 20 000 years ago. They do not build the three '
        'lobes of the fan. One body of 2 x 2.5 km, up to 12.7 m high, forms '
        'near lobe A in the north-west; at lobe B about 1 m is laid and at '
        'lobe C 0.2 m. The largest bodies lie elsewhere: 28 m beside the '
        'inflow, 25 m at the second bend, and a sheet 6 x 12 km and up to 8 '
        'm thick at the foot of the north-west fan.\n\n'
        '**Measured inputs.**\n\n'
        '- Sea floor: about 270 points read by eye off the 10 m depth '
        'contours of Normark and Piper (1984, fig. 2), depths and widths of '
        'the channel from their fig. 1, joined by straight lines on cells '
        'of 250 m. The fan covers 553 km2, in nature 560.\n'
        '- Volumes of sand and mud of both beds, with 40 % pores (Bowen et '
        'al. 1984, table 1).\n'
        '- Turbidite I: 0.75 m/s, 20 m thick, 1000 m wide, 500 000 s, '
        'within the 2 to 9 days they give.\n'
        '- Turbidite II: about 1.5 m/s.\n'
        '- Sand 0.105 mm, the sand laid beside the channel. Settling speed '
        'of the mud 3 mm/s on the north-west fan and 1 mm/s in its basin. '
        'The diameters of the mud in `run.toml` are the grains that settle '
        'at these speeds, not measured grain sizes.\n\n'
        '**Derived.** Turbidite II 10 m thick and lasting 92 700 s: from '
        'its speed, a Froude number of 1 and its volume, with the width of '
        '1000 m of Turbidite I.\n\n'
        '**Assumed.** The mud is 30 % of the coarser and 70 % of the finer '
        'kind. Older ground of 40 % sand, 20 % coarser and 40 % finer mud. '
        'Basin sides of 50 m/km. The deepest parts of both basins, inside '
        'the last contour. The inflow lies in the channel on the upper fan, '
        'where the current of Turbidite I is described, so the canyon is '
        'left out. The strength of the mud against erosion and its settling '
        'under a current are the defaults of the program; both rest on '
        'experiments with the mud of one lake.\n\n'
        '**Left out.** The rain of fine sediment between the flows, 0.1 mm '
        'a year, about 1 m in 10 000 years; slow creep of the sea floor, '
        'for which no measured value was found; the change of sea level, '
        'which matters little in 1800 m of water.\n\n'
        '**References.** Bowen, A.J., Normark, W.R. and Piper, D.J.W. '
        '(1984). Modelling of turbidity currents on Navy Submarine Fan, '
        'California Continental Borderland. Sedimentology 31, 169-185 (read '
        'in the reprint in Stow, D.A.V., ed., 1992, Deep-Water Turbidite '
        'Systems, International Association of Sedimentologists). Normark, '
        'W.R. and Piper, D.J.W. (1984). Navy Fan, California Borderland: '
        'growth pattern and depositional processes. Geo-Marine Letters 3, '
        '101-108. Normark, W.R., Piper, D.J.W. and Hess, G.R. (1979). '
        'Distributary channels, sand lobes, and mesotopography of Navy '
        'Submarine Fan, California Borderland, with applications to ancient '
        'fan sediments. Sedimentology 26, 749-774. Piper, D.J.W. and '
        'Normark, W.R. (1983). Turbidite depositional patterns and flow '
        'characteristics, Navy Submarine Fan, California Borderland. '
        'Sedimentology 30, 681-694.')


@example
def basin_floor_lobes():
    z, fan = navy_floor()
    x, y = 162 * 250, 127 * 250                    # section 2, channel floor
    flow = navy_flows()
    group = {}
    for bed, period, comment in (
            ('II', 0.5, 'sandy flows like Turbidite II, six from 10 to 7 ka '
             'ago (ASSUMED)'),
            ('I', 10, 'the muddy flow of Turbidite I, once, at the end')):
        water, sed, seconds, width, thick = flow[bed]
        group[bed] = _channel(
            [[x, y, water] + [float(f'{v:.4g}') for v in sed]],
            period=period, duration=seconds, width=width, thickness=thick,
            comment=comment)
    group['II'] = group['II'].replace(
        'sources = [', 'time_curve = [[-10, 1], [-7, 1], [-6.9, 0], [0, 0]]  '
        '# none after 7 ka ago\nsources = [')
    return dict(
        TEXTS13,
        cellside=250.0,
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(NAVY_GRAINS, [0.4, 0.2, 0.4]).replace(
            'diameters', '# sand, and the mud that settles at 3 and at 1 mm/s '
            '(Bowen et al. 1984)\ndiameters').replace(
            '0.2, 0.4]', '0.2, 0.4]  # ASSUMED') +
        _time(0.5, 20, 0).replace('start = 0', 'start = -10') +
        group['II'] + group['I'],
        variants={
            'turbidite_I': (('[[channel]]  # sandy',),
                            'the measured flow of Turbidite I alone',
                            {'step_count = 20  # 10 ka in all':
                             'step_count = 1  # one flow',
                             'event_period = 10 ': 'event_period = 0.5 '}),
            'turbidite_II': (('[[channel]]  # the muddy',),
                             'the measured flow of Turbidite II alone',
                             {'step_count = 20  # 10 ka in all':
                              'step_count = 1  # one flow'})})


TEXTS14 = dict(
    title=
        'Gullied slope: gullies buried by mud',
    process=
        'eleven gullies, put in at the start, are buried by 40 m of mud '
        'in 40 000 years. **The run does not show how gullies start, grow'
        ' or fill.** The slope is 10 x 4 km in 300 to 750 m of water, '
        'with cells of 25 m',
    analog=
        'Continental slope off northern California, north of the Eel '
        'River (Spinelli and Field 2001; Field et al. 1999)',
    check=
        '**Main result.** From 25 ka ago on, the gullies keep their shape'
        ' exactly while the mud buries them. Nature did the same, but '
        'only until 18 ka ago. The rest of the known history is missed: '
        'the gullies hardly grow before 25 ka, and none fills after 18 '
        'ka.\n\n'
        '**What is put in and what comes out.** The gullies, their '
        'number, spacing, width, relief and heads are inputs. So is the '
        'mud, 1 m in 1000 years and even over the slope, and with it the '
        'thickness between the surfaces. An even rain must keep the shape'
        ' of the bed, so the match of the drape is a check of the program'
        ' and of the idea of an even rain, not a discovery. Results are '
        'what the currents do to the gullies, and that nothing else in '
        'the run fills them.\n\n'
        'Spinelli and Field map four surfaces. Relief is the height of '
        'the ridges, 62 to 138 m from the axis, over the lowest cell of '
        'the gully, the mean from 250 m below the source of the current '
        'to the edge of the grid.\n\n'
        '| Surface | Age (ka) | Relief, nature (m) | Relief, run (m) | '
        'Heads, nature (m of water today) | Heads, run |\n'
        '|---|---|---|---|---|---|\n'
        '| Lowest gullied (LGS) | about 40 | 1.5 | 1.50 (put in) | 400 to'
        ' 500 | 427 to 502 (put in) |\n'
        '| Largest gullies (MGS) | about 25 | 2.1 | 1.52 | 300 to 450 | '
        '427 to 503 |\n'
        '| Lowstand | 18 | 1.8 | 1.52 | about 400 | 427 to 503 |\n'
        '| Sea floor | 0 | 1.4 | 1.52 | about 400 | 427 to 503 |\n\n'
        'The spread of nature is large (standard deviation 1.5 to 2.2 m),'
        ' and each surface has other gullies in its mean. Field et al. '
        '(1999) give only about 0.5 m for the gullies on the sea floor. '
        'The two older ages are estimates of the authors from the rate of'
        ' 1 m in 1000 years.\n\n'
        '| | Nature | Run |\n'
        '|---|---|---|\n'
        '| Where the relief grows from 40 to 25 ka | everywhere, more '
        'down the slope | only the first 750 m below the source: 2.02 m '
        'at 250 m, 1.79 at 500 m, 1.47 at 1 km, 1.50 at 4 km |\n'
        '| Width | 75 to 150 m at all depths | 93 m put in, 110 m at the '
        'end |\n'
        '| Mud, 40 to 25 ka (m) | about 17 (fig. 4, by eye) | 14.7 |\n'
        '| Mud, 25 to 18 ka (m) | about 5 (fig. 4), 5 to 12 (fig. 7), by '
        'eye | 7.0 |\n'
        '| Mud, 18 ka to today (m) | 10 to 20, mostly 15 to 20 | 18.0 |\n'
        '| Gullies filled since 18 ka | about half | 0 of 11 |\n'
        '| Taken by one flow | less than 0.5 m | at most about 0.06 m |\n\n'
        'Matches:\n\n'
        '- From 25 to 18 ka floor and ridge get the same 7.0 m. In nature'
        ' the drape is even on the middle slope; on the upper and lower '
        'slope the floors get slightly more.\n'
        '- The buried surfaces lie at about the right depths, because the'
        ' rate is an input taken from the same slope.\n\n'
        'Misses:\n\n'
        '- **Hardly any growth:** 0.02 m in the mean instead of 0.6 m. It'
        ' is largest at the source and gone 1 km below it; in nature it '
        'grows down the slope. That relief just below the sources comes '
        'near the 2.1 m of nature means nothing.\n'
        '- **Nothing fills:** nature lost 0.4 m of relief and half of its'
        ' gullies after 18 ka. The authors think of near-bed currents or '
        'internal waves, which the run does not have.\n'
        '- **The heads do not move.** In nature they went up the slope by'
        ' the time of the largest gullies and back later.\n'
        '- **The gullies do not join.** They are straight lines put in '
        'side by side.\n\n'
        '**Why the currents do so little.** A current grows wider and '
        'thicker than its gully within a few hundred metres. The program '
        'lets it wear its whole width alike, so floor and ridge go down '
        'together: the currents take 0.3 m from both in 15 000 years and '
        'lay nothing.\n\n'
        '**Controls** (not stored).\n\n'
        '| Run | Mean relief 40 ka (m) | 25 ka | 0.25 km below the '
        'source, 25 ka | 1 km, 25 ka |\n'
        '|---|---|---|---|---|\n'
        '| This example | 1.50 | 1.52 | 2.02 | 1.47 |\n'
        '| Rain only | 1.50 | 1.50 | 1.50 | 1.50 |\n'
        '| Steps of 500 years | 1.50 | 1.52 | 2.02 | 1.47 |\n'
        '| Cells of 50 m | 1.12 | 1.15 | 1.51 | 1.09 |\n'
        '| Cells of 12.5 m | 1.31 | 1.34 | 1.80 | 1.27 |\n'
        '| Mud with 70 % pores | 1.50 | 1.55 | 2.58 | 1.44 |\n\n'
        'The other cells do not start at 1.50 m because their centres '
        'miss the axis of the gullies; what counts is the change. Growth '
        'near the source follows the pores of the mud, so its size is no '
        'result to rely on.\n\n'
        '**Measured inputs.**\n\n'
        '- Slope: distances between the depth contours of Spinelli and '
        'Field (2001, fig. 2), read by eye on nine lines along the '
        'gullies, 300 to 700 m of water in 9.0 km. That is 2.0 to 3.0 '
        'degrees, 2.5 in the mean; Field et al. (1999) give less than 2 '
        'to 4.0 degrees. The last kilometre goes on at the same gradient.\n'
        '- Gullies: relief 1.5 m, about 100 m wide, heads in 400 to 500 m'
        ' of water, spacing 180 to 1000 m with a mean of 380 (Field et '
        'al. 1999).\n'
        "- Mud: 1 m in 1000 years, the authors' mean since 18 ka, used by"
        ' them for the older mud as well. It is the thickness as it lies '
        'today, so it is not compacted again.\n'
        '- Grains: 0.0059 to 0.0084 mm, the range of core Y450 in 450 m '
        'of water on this slope, without sand (Alexander and Simoneau '
        '1999).\n\n'
        '**Assumed.**\n\n'
        '- **Everything about the currents.** Nothing was measured: 1 '
        'm/s, 1.5 m thick, 100 m wide, 25 hours, two in 1000 years, a '
        'Richardson number of 0.33, one source per gully, none after 25 '
        'ka. Many others would do, and no better set was searched for.\n'
        '- The form of the spacing (180 m and an exponential part), drawn'
        ' once with the fixed seed 14. This draw gives 200 to 500 m, 323 '
        'in the mean, closer than in nature.\n'
        '- Heads spread evenly over their range of depth, each gully '
        'reaching its full relief over 300 m; the V shape; the same 1.5 m'
        ' for all.\n'
        '- Equal parts of the two grain sizes; 40 % pores, the default of'
        ' the program (no value was found for this slope).\n'
        '- The strength of the mud against erosion, the default of the '
        'program.\n\n'
        '**Left out.** The change of sea level: the grid lay in about 200'
        ' m of water or more all the time. The start of the gullies, '
        'older than the run. Slow creep of the sea floor, for which no '
        'measured rate was found. The lower part of the gullies: they are'
        ' 10 to 15 km long in nature, and 5 to 8 km fit in the grid, '
        'which therefore begins at 300 m of water, just above the heads.\n\n'
        '**References.** Alexander, C.R. and Simoneau, A.M. (1999). '
        'Spatial variability in sedimentary processes on the Eel '
        'continental slope. Marine Geology 154, 243-254. Field, M.E., '
        'Gardner, J.V. and Prior, D.B. (1999). Geometry and significance '
        'of stacked gullies on the northern California slope. Marine '
        'Geology 154, 271-286. Spinelli, G.A. and Field, M.E. (2001). '
        'Evolution of continental slope gullies on the northern '
        'California margin. Journal of Sedimentary Research 71, 237-245.')


# Slope north of the Eel River: water depth (m) against distance (km) down the
# slope, read by eye off the depth contours of Spinelli and Field (2001, fig.
# 2) on nine lines along the gullies; the last 1 km goes on at the gradient
# of 600 to 700 m
EEL_SLOPE = ([0, 1.9, 4.7, 6.9, 9.0, 10.0], [300, 400, 500, 600, 700, 748])
GULLY = dict(relief=1.5, width=100.0, ramp=300.0)     # m
EEL_SCALE = 220.0   # m: an exponential part cut at 820 m has the mean 200 m
EEL_START = -40                                       # ka
EEL_RAIN = 1.0                                        # m/ka


def eel_gullies(cs=25.0, width=4000.0, seed=14):
    """Axis y and head x (m) of the gullies put in. Spacing: 180 m and an
    exponential part, at most 1000 m, 380 m in the mean (Field et al. 1999
    give least, most and mean; the form is ASSUMED); heads evenly spread
    over 400 to 500 m of water of today"""
    rng = np.random.default_rng(seed)
    y, out = 200.0, []
    while y < width - 200:
        deep = rng.uniform(400, 500)
        out.append(((math.floor(y / 25) + 0.5) * 25,
                    1000 * float(np.interp(deep, EEL_SLOPE[1],
                                           EEL_SLOPE[0]))))
        step = 1e9
        while step > 820:
            step = rng.exponential(EEL_SCALE)
        y += 180 + step
    return out


def eel_slope(cs=25.0, width=4000.0):
    """The bed 40 ka ago: today's slope less the mud laid since, with the
    gullies, V-shaped"""
    nx, ny = round(10000 / cs), round(width / cs)
    x, y = (np.arange(nx) + 0.5) * cs, (np.arange(ny) + 0.5) * cs
    z = -np.interp(x / 1000, *EEL_SLOPE) + EEL_START * EEL_RAIN
    z = np.repeat(np.round(z, 2)[:, None], ny, 1)
    for axis, head in eel_gullies(cs, width):
        v = np.clip(1 - np.abs(y - axis) / (GULLY['width'] / 2), 0, 1)
        z -= GULLY['relief'] * v[None] * np.clip(
            (x - head) / GULLY['ramp'], 0, 1)[:, None]
    return z


def eel_sources():
    """One current at the head of each gully, where it has its full relief:
    1 m/s, 1.5 m thick, 100 m wide, Richardson number 0.33; all ASSUMED"""
    u, h, b, ri = 1.0, 1.5, 100.0, 0.33
    mud = ri * u ** 3 * b / (1.65 * 9.81)
    return [[(math.floor((head + GULLY['ramp']) / 25) + 0.5) * 25, axis,
             u * h * b, float(f'{mud / 2:.4g}'), float(f'{mud / 2:.4g}')]
            for axis, head in eel_gullies()]


@example
def gullied_slope():
    return dict(
        TEXTS14,
        cellside=25.0,
        maps={'bathymetry': ('BATHYMETRY', eel_slope())},
        curves=_curves('disp_level'),
        toml=_sed([0.0084, 0.0059], [0.5, 0.5]).replace(
            'diameters', '# clayey silt: mean grain sizes of core Y450, 7.4 '
            'to 6.9 phi (Alexander and Simoneau 1999)\ndiameters').replace(
            '0.5, 0.5]', '0.5, 0.5]  # ASSUMED') +
        _time(1, 40, 0).replace('start = 0', f'start = {EEL_START}') +
        '[pelagic]  # mud from the river plumes, even over the slope\n'
        f'rate = {EEL_RAIN:g}  # m/ka, pores included (Spinelli and Field '
        '2001)\ncomposition = [0.5, 0.5]  # ASSUMED\n' +
        _channel(eel_sources(), period=0.5, duration=90000, width=100,
                 thickness=1.5,
                 comment='currents down the gullies, all ASSUMED').replace(
            'sources = [', 'time_curve = [[-40, 1], [-25, 1], [-24.9, 0], '
            '[0, 0]]  # none after 25 ka ago\nsources = ['))


# 5 -------------------------------------------------------------- tectonics
@example
def halfgraben_lake():
    z = profile([0, 16], [80, 40]) + noise(0.5, 15, 6)
    lake = [[0, 20], [20, 35], [40, 25], [60, 45], [80, 35], [100, 50]]
    trace = [[6000, 0], [6200, 5000], [6000, 10000]]
    src = [[13000, 9800, 300, 0.00002, 0.00008, 0.0001],  # axial river
           [5500, 3000, 100, 0.00004, 0.00003, 0.00001],   # footwall fans
           [5500, 7000, 100, 0.00004, 0.00003, 0.00001]]
    return dict(
        title='Half-graben lake: rift basin with a fluctuating lake',
        process='normal border fault, lake level swings, axial river and '
                'footwall fans',
        analog='Lake Tanganyika and Lake Malawi half-grabens, East African '
               'Rift',
        check='Wedge-shaped fill thickening toward the border fault, coarse '
              'fans at the footwall, axial delta from the north, lake muds '
              'in the depocentre; shorelines shift with lake level.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={**_curves('disp_level'),
                'lake_level': (lake, 'lake level (time ka, level m)')},
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(2, 50, 20, 'lake_level')
        + _disp(0.03) +
        _channel(src, comment='axial river and footwall fans') +
        '[[fault]]\nfactor = 1.0  # m/ka\ntype = "normal"\ndip = 60\n'
        'hw_side = 1  # hanging wall east of the trace\nhw_decay = 4000\n'
        'fw_decay = 1500\nfw_ratio = 0.2\ntaper = "elliptical"\n'
        'trace = [\n' + fmt_rows(trace) + '\n]\n')


@example
def thrustfront_wedge():
    z = profile([0, 16], [40, -20]) + noise(0.5, 16, 6)
    flex = np.interp(XK, [0, 5, 16], [0.0, -1.0, -0.1])  # flexural moat
    trace = [[3000, 10000], [3300, 5000], [3000, 0]]
    src = [[300, 2500, 300, 0.004, 0.005, 0.004],
           [300, 7500, 300, 0.004, 0.005, 0.004]]
    return dict(
        title='Thrust-front wedge: foreland basin in front of a thrust',
        process='reverse fault uplift, flexural subsidence, transverse '
                'rivers',
        analog='South-Pyrenean foreland (Tremp-Graus basin), Spain',
        check='Uplifted hanging wall shedding coarse fans, asymmetric '
              'foredeep wedge thickest next to the thrust front, fining and '
              'thinning toward the foreland.',
        maps={'bathymetry': ('BATHYMETRY', z), 'flexure': ('TECTONICS',
                                                           flex)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(2, 50, 0) +
        _disp(0.04) + _channel(src, comment='transverse rivers') +
        '[[tectonics]]\nfactor = 0.4  # m/ka x map: flexural subsidence\n'
        'map = "{D}/maps/flexure.grid"\n'
        '[[fault]]\nfactor = 1.0  # m/ka\ntype = "reverse"\ndip = 30\n'
        'hw_side = 1  # hanging wall west of the trace (trace runs south)\n'
        'hw_decay = 3000\nfw_ratio = -1  # foreland not uplifted\n'
        'taper = "none"\ntrace = [\n' + fmt_rows(trace) + '\n]\n')


@example
def releasing_bend_trough():
    z = profile([0, 16], [30, 10]) + noise(0.5, 17, 6)
    trace = [[-2000, 7000], [6000, 7000], [9000, 3000], [18000, 3000]]
    src = [[100, 6000, 300, 0.00003, 0.0001, 0.00012],
           [8000, 9800, 150, 0.00004, 0.00005, 0.00003]]
    return dict(
        title='Releasing-bend trough: pull-apart basin on a strike-slip '
              'fault',
        process='dextral fault stepping to the right (releasing bend), rivers',
        analog='Dead Sea basin (Dead Sea Transform); Ridge Basin, '
               'California',
        check='Rhomb-shaped depocentre at the bend with steep margins, fill '
              'much thicker than outside, depocentre lengthening along '
              'strike.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(2, 50, 0) +
        _disp(0.03) + _channel(src, comment='rivers') +
        '[[fault]]\nfactor = 1.0  # m/ka\ntype = "dextral"\ndip = 70\n'
        'strike = 90  # main strands run east\nhw_decay = 1500\n'
        'fw_decay = 1500\ntaper = "none"  # strands continue off the grid\n'
        'trace = [\n' + fmt_rows(trace) + '\n]\n')


# 6 ------------------------------------------------ sequence stratigraphy
def _delta_run(seed, sealevel_rows, sl0, comment, water=300,
               sed=(0.002, 0.006, 0.009), waves=True):
    z = profile([0, 4, 11, 13, 16], [40, 0, -10, -60, -90]) + \
        noise(0.3, seed, 6)                               # shelf edge 11 km
    src = [_river(5000, water, *sed)]
    toml = (_sed(CLASTIC, [0.0, 0.4, 0.6]) + _time(2, 50, sl0, 'sealevel') +
            _disp(0.04) + _channel(src, comment='trunk river'))
    if waves:
        toml += _wave(90, 1.0, 8, 1.0, 0.5)
    return z, toml, {**_curves('disp_level'),
                     'sealevel': (sealevel_rows, comment)}


@example
def falling_stage_wedge():
    sl = [[0, 0], [100, -70]]
    z, toml, curves = _delta_run(18, sl, 0, 'sea level (time ka, m): steady '
                                 'fall')
    return dict(
        title='Falling-stage wedge: forced regression',
        process='sea level falls 70 m in 100 ka',
        analog='Late Pleistocene forced-regressive wedges, Rhone shelf '
               '(Gulf of Lions)',
        check='Shoreline steps basinward and downward, offlapping thin '
              'sandy wedges, top truncated by subaerial erosion, rivers '
              'incise the abandoned shelf.',
        maps={'bathymetry': ('BATHYMETRY', z)}, curves=curves, toml=toml)


@example
def drowning_shoreline():
    sl = [[0, -60], [20, -40], [60, -10], [100, 0]]
    z, toml, curves = _delta_run(19, sl, -60, 'sea level (time ka, m): fast '
                                 'then slowing rise', water=200)
    return dict(
        title='Drowning shoreline: transgression',
        process='60 m rise, fast at first, with modest supply',
        analog='Holocene transgression of the US mid-Atlantic shelf',
        check='Shoreline moves landward, backstepping retrogradational '
              'sands, thin transgressive lag and offshore mud drape over '
              'the shelf.',
        maps={'bathymetry': ('BATHYMETRY', z)}, curves=curves, toml=toml)


@example
def cyclothem_stack():
    sl = sine_sealevel(100, 2, -30, 30, 50, trend=0.1, phase=np.pi / 2)
    z, toml, curves = _delta_run(20, sl, sl[0][1], 'sea level (time ka, m): '
                                 '50 ka cycles of 60 m on a slow rise')
    return dict(
        title='Cyclothem stack: highstand and lowstand cycles',
        process='two full 60 m sea-level cycles on a slow rise',
        analog='Late Pleistocene shelf-margin deltas of the Gulf of Mexico '
               '(Lagniappe delta)',
        check='Alternating highstand deltas on the shelf and lowstand '
              'wedges at the shelf edge, transgressive mud between them, '
              'stacked sequences.',
        maps={'bathymetry': ('BATHYMETRY', z)}, curves=curves, toml=toml)


def _gironde(x, y):
    """The Gironde valley at the lowstand and the ground around it (m above
    today's sea level). x: km from the landward edge, the mouth at 130.5;
    y: km from the axis of the valley"""
    up = 130.5 - x                                  # km upstream of the mouth
    # Ground beside the valley: coastal plain 0.038 m/km to 115 km inland,
    # alluvial plain 0.28 m/km (Allen and Posamentier 1993), 2 m at the mouth
    # ASSUMED; shelf 35 m deep at 10 km (Lericolais et al. 2001, text) and 50,
    # 100 and 200 m at 35, 85 and 130 km (read from their fig. 1)
    bay = 2 + 0.038 * 115
    ground = np.interp(up, [-130, -85, -35, -10, 0, 115, 215],
                       [-200, -100, -50, -35, 2, bay, bay + 28])
    # Floor: 45 m deep at the mouth; inland read from the boreholes of Allen
    # and Posamentier (1993, fig. 5, A-A'); straight to 70 m deep 50 km off,
    # where the valley ends (Lericolais et al. 2001)
    floor = np.interp(up, [-50, 0, 50, 74, 94, 106, 115, 136],
                      [-70, -45, -37, -30, -23.5, -16, -10.5, -5])
    # Full width (km): inland read from the map of Allen and Posamentier
    # (fig. 2), scaled so that the widest reach is their 20 km; 11.4 at the
    # mouth and 4.3 at 75 km (sections B-B' and C-C', fig. 5); 5.6 off the
    # mouth (Lericolais et al. 2001, fig. 3)
    width = np.interp(up, [-10, 0, 8, 21, 27, 38, 59, 66, 75, 115, 136],
                      [5.6, 11.4, 18, 20, 19, 12, 12.5, 6, 4.3, 6, 5])
    # Across: 0 the floor, 1 the ground beside it, by the distance from the
    # axis over the half width: B-B' at the mouth (the mean of its two
    # sides), C-C' at 75 km and off the mouth, between them in proportion
    u = np.abs(y) / (width / 2)
    side_b = np.interp(u, [0, 0.25, 0.5, 0.65, 0.85, 1],
                       [0, 0.12, 0.21, 0.41, 0.55, 1])
    side_c = np.interp(u, [0, 0.72, 1], [0, 0, 1])
    part = np.interp(up, [-10, 0, 75], [1, 0, 1])
    side = part * side_c + (1 - part) * side_b
    valley = floor + (ground - floor) * side
    cut = (up >= -50) & (u < 1)
    return np.where(cut, np.minimum(valley, ground), ground), cut


@example
def incised_valley_fill():
    x, y = XK * 15, YK * 15                         # km, cells of 1.5 km
    z, _ = _gironde(x, y - 75)
    z = z + noise(0.3, 21, 6)
    # Mt/a as volume with pores (2650 kg/m3, porosity 0.4: ASSUMED)
    rate = 1e9 / (2650 * (1 - 0.4)) / (SECONDS_PER_KA / 1000)  # m3/s
    row = (f'  [750, 75000, 4000, 0, {rate * 0.35:.4g}, {rate * 0.35:.4g}, '
           f'{rate * 2.2:.4g}],\n')
    return dict(
        title='Incised valley fill: the Gironde since 18 ka BP at its real '
              'size',
        process='the valley of the Gironde as it was at the lowstand 18 '
                'ka BP, 45 m deep at the mouth and up to 20 km wide, '
                'fills with the load of its river while the sea rises '
                '120 m and then stands; rivers and tides, no waves (160 '
                'x 100 cells of 1.5 km, 18 ka in 36 steps)',
        analog='Gironde estuary, south-west France (Allen and '
               'Posamentier 1993, Journal of Sedimentary Petrology 63, '
               '378-391, valley, fill and tides; Lericolais et al. 2001, '
               'Marine Geology 175, 183-197, the valley on the shelf; '
               'Kapsimalis et al. 2004, Journal of Coastal Research, '
              'Special Issue 41, river load and size of the estuary; '
              'Fuentes-Cid et al. 2014, Comptes Rendus Geoscience '
              '346, 28-36, flood)',
        check='**Main result.** The valley is an input, taken from boreholes '
              'and seismic lines; the run shows how it fills from the '
              'lowstand to today. The order of events is the known one: the '
              'river passes through to the shelf while the sea is low, the '
              'sea floods the valley, and since 4 ka BP a delta fills its '
              'head. But the fill falls short: **the open estuary is 878 km2 '
              'where nature has about 560, the delta front stands 62 km from '
              'the mouth where nature has it at 33 to 40, and the outer '
              'valley stays nearly empty** (fill in its axis 10 m near the '
              'mouth; nature up to 45). Much of this is the budget and not '
              'the processes: see "Is there enough sediment?".\n'
              '\n'
              'Matches:\n'
              '\n'
              '- Since 4 ka BP no gravel or sand of the river passes the '
              'mouth; nature the same (Allen 1972, as cited by Allen and '
              'Posamentier 1993).\n'
              '- Before the sea came in, the river laid only its own bed in '
              'the valley, and from 95 to 40 km that bed is 4 to 13 m thick; '
              'nature about 10 m.\n'
              '\n'
              'Misses:\n'
              '\n'
              '- **Hardly any fill in the outer valley.** The mean fill of '
              'the section is 1 m near the mouth, 3 m at 20 and at 40 km. In '
              'nature the axis holds 45 m at the mouth, the upper part, up to '
              '25 m, sand that waves and tides brought in from the open '
              'coast. There are no waves and no coastal sand here.\n'
              '- **The open estuary is nearly 60 % too large** (842 km2 of it '
              'below low water).\n'
              '- **Too little mud leaves:** 4 % of the mud of the last 4 ka '
              'passes the mouth. In nature it is between about 25 % (Castaing '
              '1981, as cited by Allen and Posamentier 1993) and about 60 % '
              '(Kapsimalis et al. 2004): the two papers disagree, and the run '
              'is outside both.\n'
              '- **The river cuts 14 m below the measured floor,** one '
              'cell (1.5 km) wide, from the mouth to 50 km inland. To '
              'the model the Tertiary carbonate is loose gravel of 2 mm.\n'
              '- **Half of the river bed is mud** where nature has '
              'gravel and coarse sand: the rule for rivers lays one part '
              'of mud with each part of sand and gravel.\n'
              '- **The plain at the head grows too high,** 10 m at the '
              'bayline (nature about 5). There the river leaves the '
              'valley late in the run and builds a small second delta at '
              '23 km.\n'
              '\n'
              '**Where the river\'s sediment lies,** in % of what it '
              'brought: all (gravel, sand, mud).\n'
              '\n'
              '| | Whole run, 32.8 km3 | Last 4 ka | Nature today |\n'
              '|---|---|---|---|\n'
              '| Valley, mouth to bayline | 38 (40, 41, 37) | 72 (38, 58, 79) '
              '| all of the sand, about 40 to 75 % of the fines |\n'
              '| Inland of the bayline | 7 (19, 10, 5) | 17 (47, 24, 11) | |\n'
              '| Beside the valley | 2 (3, 4, 1) | 8 (14, 17, 6) | |\n'
              '| Shelf | 51 (36, 45, 54) | 3 (0, 0, 4) | about 25 to 60 % of '
              'the fines |\n'
              '| Off the grid | 3 | under 1 | |\n'
              '\n'
              'Half of the load of the 18 ka lies on the shelf. Most of '
              'it went there before the sea reached the valley, when '
              'nature too had it pass through. No measured share is '
              'known to us.\n'
              '\n'
              '**Along the valley,** in its axis (m). Nature: Allen and '
              'Posamentier (1993), text and fig. 5, read from the plot; '
              '"ground" is today\'s estuarine plain, so there is less '
              'fill under the present channels.\n'
              '\n'
              '| km from the mouth | Fill, run | River bed at its base, '
              'run | Ground today, run | Nature |\n'
              '|---|---|---|---|---|\n'
              '| 2 | 10 | 10 | -50 | fill up to 45, the river bed up to 15 |\n'
              '| 20 | 16 | 16 | -37 | present channel at about -11 |\n'
              '| 40 | 12 | 12 | -34 | river bed about 10, present channel at '
              'about -10 |\n'
              '| 60 | 34 | 4 | 0 | river bed 7, plain at 2 to 3 |\n'
              '| 75 | 38 | 13 | 2 | river bed 6 to 10, plain at 3 |\n'
              '| 95 | 29 | 8 | 5 | river bed 4 to 5, plain at 4 |\n'
              '| 115, the bayline | 33 | 33, all of the fill | 10 | fill 10 '
              '(text), plain at 5 |\n'
              '\n'
              'Inland of the delta front the valley is full, so the '
              'thickness there is the room that was put in and no test '
              'of the model.\n'
              '\n'
              '**The sequence upward** at 60 to 95 km: river bed, half '
              'of it mud (nature: gravel and coarse sand); then mud, 75 '
              'to 100 % (nature: tidal sand and mud); then the delta of '
              'the last 4 ka, 60 to 99 % mud with sand and gravel at the '
              'top. The sand of the estuary mouth is missing. The run '
              'shows no tidal sand bars; cells of 1.5 km cannot hold '
              'them.\n'
              '\n'
              '**When the sea came in.** Over the floor at the mouth at 8.5 '
              'ka BP, at 40 km at 7.5 and at 75 km at 6.5; nature about 10 ka '
              'BP near the present estuary (Feral 1970, as cited by Allen and '
              'Posamentier 1993). This follows from the assumed sea level and '
              'the measured floor and is no test.\n'
              '\n'
              '**Open estuary** from the mouth to 80 km, where the rivers '
              'meet: 369 km2 at 8 ka BP, 898 at 6, 997 at 4, 952 at 2 and 878 '
              'today. Nature, about 560 km2, is derived and not a published '
              'area: the estuary narrows from at most 11 km near the mouth to '
              'less than 3 km where the rivers meet, 80 km inland (Kapsimalis '
              'et al. 2004), taken as straight sides. The map of Allen and '
              'Posamentier (fig. 2) gives 450 to 730 for the same reach (our '
              'reading; its scale bar and the distances in the text '
              'disagree). At 4 ka BP nearly the whole valley is under water: '
              'that area is the width that was put in.\n'
              '\n'
              "**Is there enough sediment?** Below today's sea level the "
              'valley of the run holds 33 km3. If the present estuary were 10 '
              'm deep on average, about the depth of its channels, about 6 '
              "km3 of water would be left and 27 km3 filled. At today's load "
              'the river brought 18 km3 in the 10 ka since the flooding. So '
              'sand from the coast, a larger load in the past or a smaller '
              'valley is needed, whatever the model. With twice the load the '
              'estuary shrinks to 756 km2 and the front comes to 56 km, but '
              'then 29 % of the mud passes the mouth and the bed load piles '
              'up inland; it is not used here, as nothing measured supports '
              'it.\n'
              '\n'
              '**Can the model cut this valley?** Tested apart, with the same '
              'river and tides from 100 ka BP on ground of loose gravel, sand '
              'and mud without a valley (cells of 2 km, steps of 1 and 0.5 '
              "ka): it cuts to 34 to 35 m below today's sea level near the "
              'mouth with the longer steps and to 43 to 44 m with the shorter '
              'ones (nature 45), but one cell (2 km) wide where nature has up '
              'to 20 km. A river of the model does not widen its valley. That '
              'is why the valley is given here.\n'
              '\n'
              '**Measured inputs.** Valley floor 45 m deep at the mouth, '
              'inland by the boreholes of Allen and Posamentier (1993, '
              'fig. 5); widest 20 km (their text), its width along the '
              'valley from their map (fig. 2), 11.4 km at the mouth and '
              '4.3 km at 75 km with the shapes across from their '
              'sections B-B\' and C-C\'. Off the mouth 5.6 km wide, ending '
              '50 km out at -70 m (Lericolais et al. 2001). Coastal '
              'plain 0.038 m/km, alluvial plain 0.28 m/km, bayline at '
              '115 km (Allen and Posamentier 1993). Shelf 35 m deep 10 '
              'km off the mouth, 50, 100 and 200 m at 35, 85 and 130 km '
              '(Lericolais et al. 2001, text and fig. 1). Lowstand at 18 '
              'ka BP, present sea level since 4 ka BP (Fairbanks 1989, '
              'as cited by Allen and Posamentier 1993). River in flood '
              '4000 m3/s, the flood peak of January 2013 (Fuentes-Cid '
              'et al. 2014). Load 0.7 Mt/a of bed '
              'load and 2.2 Mt/a in suspension (Migniot 1971 and '
              'Castaing 1981, as cited by Kapsimalis et al. 2004).\n'
              '\n'
              '**Derived.** Tidal range 3.95 m, from 5 m at spring and '
              '2.5 m at neap tides (Allen and Posamentier 1993): two '
              'tides of 1.875 and 0.625 m amplitude make these, and the '
              'range is twice the root of their summed squares.\n'
              '\n'
              '**Assumed.**\n'
              '\n'
              '- Sea level: -120 m at the lowstand (the papers say only '
              'that the shore was at or near the shelf edge) and a '
              'straight rise from 18 to 4 ka BP.\n'
              '- River: today\'s load for all of the 18 ka; in flood 3 % '
              'of the time; half of the bed load gravel; grains of 2, '
              '0.5 and 0.01 mm; one river, although two meet 80 km '
              'inland.\n'
              '- Tide: today\'s range at all times; factor 10 m/ka; '
              'critical velocities 1.5 m/s for the older ground and the '
              'gravel, 0.5 m/s for sand and mud.\n'
              '- Older ground: grains of 2 mm, without cement.\n'
              '- Valley: straight, the same on both sides; widths scaled '
              'so that the widest reach is 20 km, because the scale bar '
              'of the map does not fit the distances in the text; its '
              'shape between the sections in proportion; its floor off '
              'the mouth straight to -70 m. One seismic line has more '
              'than 30 m of cut in 35 m of water 10 km off, so about -65 '
              'm where the run has -50 (table).\n'
              '- Ground beside the valley: 2 m high at the mouth; '
              'roughness of 0.3 m. 2650 kg/m3 and porosity 0.4.\n'
              '\n'
              '**What the model lacks.** Waves and the drift along the '
              'coast, which feed the mouth with sand; the widening of '
              'valleys; the circulation driven by the salt, which holds '
              'the mud; hard rock under the river in this set-up.\n'
              '\n'
              '**Other inputs,** one change each. The runs differ by a '
              'few points from chance alone (second row).\n'
              '\n'
              '| Run | Kept in the valley, whole run (%) | Last 4 ka: '
              'gravel/sand/mud (%) | Mud past the mouth, last 4 ka (%) | '
              'Open estuary (km2) | Delta front (km from the mouth) | '
              'Lowest cut 2 km inside the mouth (m) | Fill at 2 and 20 '
              'km (m) |\n'
              '|---|---|---|---|---|---|---|---|\n'
              '| **As given** | 38 | 38/58/79 | 4 | 878 | 62 | -60 | 10, 16 '
              '|\n'
              '| Other random roughness of the ground | 38 | 37/56/76 | 7 | '
              '880 | 60 | -60 | 8, 15 |\n'
              '| No tide | 43 | 33/50/79 | 3 | 830 | 56 | -60 | 22, 18 |\n'
              '| Tidal range 2.5 m (neap) | 40 | 36/55/77 | 5 | 846 | 58 | '
              '-60 | 16, 14 |\n'
              '| Tidal range 5 m (spring) | 35 | 40/57/79 | 5 | 914 | 69 | '
              '-60 | 0, 16 |\n'
              '| Tide factor 3 m/ka | 37 | 37/55/73 | 10 | 891 | 63 | -60 | '
              '12, 15 |\n'
              '| Tide factor 30 m/ka | 38 | 35/53/79 | 3 | 889 | 63 | -60 | '
              '4, 16 |\n'
              '| River in flood 10 % of the time | 46 | 76/88/92 | 3 | 857 | '
              '57 | -71 | 0, 7 |\n'
              '| A quarter of the bed load gravel | 38 | 45/63/76 | 11 | 882 '
              '| 60 | -63 | 1, 16 |\n'
              '| Mud 0.02 mm | 39 | 39/56/73 | 10 | 862 | 60 | -60 | 10, 15 '
              '|\n'
              "| No mud laid with the river's sand and gravel | 35 | 42/65/90 "
              '| 10 | 936 | 70 | -61 | 0, 11 |\n'
              '| Steps of 0.25 ka | 36 | 47/65/77 | 9 | 900 | 63 | -63 | 0, '
              '15 |\n'
              '| Older ground 1 m/s | 38 | 40/59/81 | 3 | 871 | 60 | -60 | '
              '15, 16 |\n'
              '| Older ground 2 m/s | 38 | 37/54/80 | 3 | 886 | 63 | -60 | 4, '
              '16 |\n'
              '| Half the load | 36 | 59/74/86 | 4 | 994 | 90 | -78 | 0, 4 |\n'
              '| Twice the load | 33 | 12/19/44 | 29 | 756 | 56 | -57 | 17, '
              '25 |\n'
              '| Lowstand at -100 m | 41 | 39/58/77 | 6 | 862 | 60 | -55 | 3, '
              '11 |\n'
              '| Ground beside the valley 10 m higher | 41 | 66/84/91 | 1 | '
              '846 | 56 | -60 | 10, 16 |\n'
              '| Straight floor, 0.23 m/km, rounder valley | 35 | 35/43/66 | '
              '8 | 853 | 64 | -46 | 1, 18 |\n'
              '| Valley floor at -65 m 10 km off the mouth | 37 | 35/52/73 | '
              '8 | 900 | 63 | -61 | 7, 16 |\n'
              '| Cells of 1 km | 38 | 44/63/78 | 7 | 898 | 62 | -61 | 15, 16 '
              '|\n'
              '\n'
              '- The tide changes little: without it the estuary is 830 km2, '
              'with 5 m 914.\n'
              '- No input alone gives the size of today\'s estuary; the '
              'load matters most.\n'
              '- The time in flood sets how deep the river cuts: 25 m below '
              'the measured floor with 10 %.\n'
              '- Ground 10 m higher beside the valley keeps the river inside '
              'it: the valley then keeps 88 % of the last 4 ka, but the '
              'estuary is still 846 km2.\n'
              '- Smaller cells, shorter steps and another valley shape change '
              'little, except close to the mouth: how deep the river cuts '
              'there and the fill on top are the least certain numbers.',
        cellside=1500.0,
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={},
        toml='[sediments]\n'
        '# 1: the older ground, Tertiary carbonate, everything that is there '
        'at the start. ASSUMED to\n'
        '# give way like loose gravel of 2 mm; the river brings none\n'
        '# 2, 3 and 4: gravel, sand and mud of the river. Grain sizes '
        'ASSUMED; NOTE.md shows mud of 0.02 mm\n'
        'diameters = [2, 2, 0.5, 0.01]  # mm\n'
        'base_fractions = [1, 0, 0, 0]\n'
        '[time]\n'
        'start = -18  # ka: the lowstand (Allen and Posamentier 1993)\n'
        'step_duration = 0.5  # ka\n'
        'step_count = 36  # 18 ka in all\n'
        'sealevel = 0  # m\n'
        '# Present level since 4 ka BP (Allen and Posamentier 1993). '
        'ASSUMED: -120 m at the lowstand and\n'
        '# a straight rise\n'
        'sealevel_curve = [[-18, -120], [-4, 0], [0, 0]]\n'
        '[tide]\n'
        '# 3.95 m, derived from 5 m at spring and 2.5 m at neap tides (Allen '
        'and Posamentier 1993): two\n'
        '# tides of 1.875 and 0.625 m amplitude; 2 x the root of their '
        'summed squares. ASSUMED the same\n'
        '# at all times\n'
        'range = 3.95  # m\n'
        '# ASSUMED: how fast the bed gives way; NOTE.md shows 3, 10 and 30\n'
        'factor = 10  # m/ka\n'
        '# ASSUMED; NOTE.md shows 1 and 2 m/s for the older ground\n'
        'critical_velocity = [1.5, 1.5, 0.5, 0.5]  # m/s, per sediment\n'
        '[[channel]]  # Garonne and Dordogne, taken as one river\n'
        'factor = 1\n'
        '# water: 4000 m3/s, the flood peak of January 2013 (Fuentes-Cid et '
        'al. 2014). The share of\n# the time is ASSUMED\n'
        'flood_share = 0.03\n' +
        MEASURED + ' 0.7 Mt/a of bed\n'
        '# load and 2.2 Mt/a in suspension (Migniot 1971 and Castaing 1981, '
        'as cited by Kapsimalis\n'
        '# et al. 2004). ASSUMED: the same for 18 ka,\n'
        '# half of the bed load gravel, 2650 kg/m3 and porosity 0.4\n'
        'sources = [  # x (m), y (m), water (m3/s), sediment of each type '
        '(m3/s)\n' + row + ']\n'
        '[provenance]  # tells the river\'s own sediment from the older '
        'ground\n'
        'basement = "old_ground"\nchannel = ["river"]\n')


def _wave_currents(k=0.39, drag=0.01, mixing=0.2, gamma=0.78):
    return (f'[wave_currents]  # longshore current and sand drift, published '
            f'equations\ntransport_coefficient = {k:g}  # of the CERC (1984) '
            f'drift, significant height\ndrag = {drag:g}  # bottom friction of '
            f'the current\nmixing = {mixing:g}  # lateral mixing across the '
            f'surf zone\nbreaker_index = {gamma:g}  # breaking height over '
            f'depth\n')


@example
def longshore_spit():
    # Straight coast in the south; north of y = 6 km the coast steps back
    # west into a bay, so the drift runs on past the corner into deeper water
    # Steep shoreface and deep water offshore, so that the swell reaches
    # the coast; the bay floor is a 15 m deep platform, below the surf zone
    bay = 1 / (1 + np.exp(-(YK - 6.2) / 0.4))              # 0 south, 1 bay
    xs = 5.0 - 3.5 * bay                                   # shoreline x (km)
    z = np.interp(XK - xs, [-6, 0, 0.3, 0.8, 1.5, 2.5, 4, 20],
                  [30, 0, -2, -6, -15, -60, -100, -100])
    floor = np.interp(XK, [0, 1.5, 3, 7, 9, 16], [0, -10, -15, -15, -100, -100])
    z = z + bay * (np.maximum(z, floor) - z)
    z = smooth(z, 2) + noise(0.2, 22, 6)
    src = [_river(1000, 300, 0.0, 0.012, 0.004)]
    return dict(
        title='Longshore spit: drift-built spit at a coastal corner',
        process='river in the south, oblique swell from the east-south-east '
                'driving a longshore current to the north; the coast steps '
                'back west into a 15 m deep bay north of y = 6 km; sandy '
                'coastal plain',
        analog='Sandy Hook spit, New Jersey',
        check='Sand leaves over the edges and none comes in (the default), '
              'so the only new sand is that of the small river. The '
              'shoreline in the south holds its place while the shoreface '
              'below it is worn by up to about 12 m; the sand is laid down '
              'deeper, most of it 25-45 m deep: a belt along the southern '
              'coast up to some 20 m thick and a lobe round the corner, at '
              'y = 5.5-7 km, up to some 24 m thick. The longshore current '
              'reaches 0.9 m/s in the first step and fades along most of '
              'the coast as the shoreface deepens. No spit grows across the'
              ' bay mouth: that takes much more sand from beyond the south '
              'edge. [wave_currents] south_inflow gives such a supply (m3/s'
              ' of each sediment) or, with "continues", sand without a '
              'limit, which in steps of 0.02 ka builds a shoal across the '
              'bay to the north edge within 60 years.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.8, 0.2]) + _time(2, 50, 0) +
        _disp(0.02) + _channel(src, comment='feeder river') +
        _wave(120, 1.5, 9, 1.0, 0.1) + _wave_currents())


def _sheet_flow(factor, sed, plume, smap, comment=''):
    return (f'[[sheet_flow]]{"  # " + comment if comment else ""}\n'
            f'factor = {factor:g}  # water (m3/s) per unit of the source map\n'
            f'sed_factor = {sed:g}  # sediment (m3) per m3/s of water, '
            f'unit slope and ka\n'
            f'plume_length = {plume:g}  # m, plume length of the finest '
            f'sediment\n'
            f'map = "{{D}}/maps/{smap}.grid"\n')


@example
def sheetflood_fan_delta():
    # Steep range in the west, a gravelly piedmont and a narrow coastal plain,
    # then a steep coast into deep water; rain over a catchment in the range
    # runs off as sheet flow, which builds a fan delta into the sea
    z = np.interp(XK, [0, 2.0, 4.3, 4.5, 5.0, 7.0, 16],
                  [500, 150, 3, 0, -20, -300, -500])
    z = smooth(z, 2) + noise(1.0, 23, 6)
    catch = np.exp(-((YK - 5.0) / 1.2) ** 2) * (XK < 1.8)
    return dict(
        title='Sheetflood fan delta: unconfined floods building a fan into '
              'the sea',
        process='a steep range in the west with a 3 km wide catchment, a '
                'gravelly piedmont and a narrow coastal plain, then a steep '
                'coast into deep water; rain over the catchment runs off as '
                'sheet flow (30 m3/s on average), eroding the range and '
                'spreading over the piedmont to the sea, where its load '
                'settles: coarse grains next to the coast, mud in a plume',
        analog='Dahab and Nuweiba fan deltas, Gulf of Aqaba',
        check='The catchment lowered by sheet flow (about 60 m in 100 ka); '
              'a gravel fan up to about 25 m thick spreading from the range '
              'front, sandier down the fan; at the coast a sandy fan delta '
              'building about 0.4 km out into the sea opposite the '
              'catchment, while the coast on either side, without supply, '
              'retreats a little; mud carried offshore in the plume, about '
              '2 m thick next to the delta and a few cm thick 6 km out. '
              'The flow is spread thin over the fan (a few cm deep for the '
              'long-term mean discharge, listed as SFLOW_DEPTH_MAP).',
        maps={'bathymetry': ('BATHYMETRY', z),
              'catchment': ('SOURCES', catch)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.3, 0.5, 0.2]) + _time(2, 50, 0) +
        _disp(0.02) + _sheet_flow(0.07, 2e6, 2000, 'catchment',
                                  'rain over the catchment'))


# Carbonate growth multiplier vs turbidity (rate, m/ka, at which sediment
# that is not grown builds up nearby): reefs need clear water
CARB_CLARITY = [[0, 1.0], [0.003, 1.0], [0.01, 0.3], [0.02, 0.0]]


@example
def reef_gap_fans():
    # Arid coast as in sheetflood_fan_delta, with a shallow reef platform
    # along the shore; two catchments in the range feed two fan deltas
    z = np.interp(XK, [0, 2.0, 4.3, 4.5, 5.2, 5.5, 7.0, 16],
                  [500, 150, 3, 0, -8, -40, -300, -500])
    z = smooth(z, 2) + noise(1.0, 24, 6)
    catch = (np.exp(-((YK - 2.5) / 0.8) ** 2) +
             np.exp(-((YK - 7.5) / 0.8) ** 2)) * (XK < 1.8)
    return dict(
        title='Reef gap fans: fringing reef cut by fan deltas',
        process='arid coast with a steep range, a gravelly piedmont and a '
                'shallow reef platform along the shore; two catchments in '
                'the range shed sheet floods that build fan deltas at y = 2.5 '
                'and 7.5 km; carbonate grows on the platform where the water '
                'is clear, less where the fans bring in sediment',
        analog='Fringing reefs of the Gulf of Aqaba between Eilat and '
               'Nuweiba, with gaps at the wadi fan deltas',
        check='A reef 30 to 45 m thick grows to sea level between and beyond '
              'the fans and builds the edge of the platform about 0.4 km '
              'seawards; opposite each fan there is a gap about 2.7 km wide '
              'with less than 10 m of carbonate, filled by up to 15 m of sand '
              'and gravel from the fan. The water off the fans is turbid '
              '(TURBIDITY_MAP 0.05-0.10 m/ka after 20 ka; the reef stops '
              'growing at 0.02) and clear between them (0.004-0.006). The '
              'reef grows fastest in the first steps and slows as it reaches '
              'sea level. Steps of 4, 1 and 0.5 ka change the bed by 2 to '
              '3 % of its change and the gaps from 2.3 to 3.0 km. In nature: '
              'fans form at the wadi mouths of this coast, and a reef near '
              'Eilat ends abruptly at a fan-like bulge of pebbles (Shaked et '
              'al. 2002, EGU Stephan Mueller Spec. Publ. Ser. 2, 105-111); no '
              'measured width of a gap was found to compare with. Limits: '
              'sea level stays the same for 100 ka, which it did not in '
              'nature, so the reef has no drowned or exposed terraces; the '
              'catchments lose 24 m on average (0.24 m/ka, ASSUMED through '
              'sed_factor, not measured); the shore moves about as far '
              'seawards at the fans as between them, so the fans do not stand '
              'out as bulges.',
        maps={'bathymetry': ('BATHYMETRY', z),
              'catchments': ('SOURCES', catch)},
        curves={**_curves('disp_level', 'carb_level'),
                'carb_clarity': (CARB_CLARITY, 'carbonate growth multiplier '
                                 'vs turbidity (m/ka)')},
        toml=_sed(MIXED, [0.3, 0.5, 0.2, 0.0]) + _time(2, 50, 0) +
        _disp(0.02) + _sheet_flow(0.07, 2e6, 2000, 'catchments',
                                  'rain over the catchments') +
        _growth(1.0, 4) +
        'clarity_curve = { include = "{D}/curves/carb_clarity.toml" }\n')


# Porosity of young sediment falling with burial (Athy's law); muds start
# loose and compact fastest
def _compaction(porosity, decay):
    return ('[compaction]\n'
            f'porosity = [{", ".join(f"{v:g}" for v in porosity)}]'
            '  # at the surface, per sediment\n'
            f'decay_length = [{", ".join(f"{v:g}" for v in decay)}]'
            '  # m, depth where the porosity falls to 1/e\n')


@example
def compacting_mud_delta():
    z = _shelf(25)
    sub = np.clip((XK - 3.0) / 5.0, 0, 1)               # basinward ramp
    src = [_river(5000, 400, 0.1, 0.8, 3.0)]  # high supply: thick muds
    return dict(
        title='Compacting mud delta: a muddy delta sinking under its own '
              'weight',
        process='mud-rich river delta on a slowly subsiding shelf, its '
                'muds compacting as they are buried',
        analog='Mississippi River delta plain, Louisiana (subsidence by '
               'compaction of Holocene muds)',
        check='Mud-rich delta (about 75 % mud) about 10 m thick across the '
              'subsiding shelf and up to about 19 m in a lobe 2-4 km off the '
              'old shoreline; the shoreline builds about 1 km out at the '
              'river mouth, 0.2 km on average. Horizons sink after they form '
              'where mud thickens over them, by up to about 2 m (summary: '
              'horizon lowering by compaction); the surface budget of the '
              'run shows compaction taking about 4 % of the net deposit '
              '(0.023 of 0.60 km3). The rates are far below the mm/a of the '
              'Holocene Mississippi delta plain, whose muds were laid down '
              'much faster.',
        maps={'bathymetry': ('BATHYMETRY', z), 'subsidence': ('TECTONICS',
                                                              sub)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.3, 0.7]) + _time(2, 50, 0) +
        _disp(0.03) + _channel(src, comment='muddy trunk river')
        + '[[tectonics]]\nfactor = -0.3  # m/ka x map: basinward '
        'subsidence\nmap = "{D}/maps/subsidence.grid"\n' +
        _compaction([0.35, 0.45, 0.75], [2000, 1500, 300]))


def _fault(factor, trace, comment='', **kw):
    s = f'[[fault]]{"  # " + comment if comment else ""}\n'
    s += f'factor = {factor:g}  # m/ka\n'
    for k, v in kw.items():
        s += f'{k} = {v}\n'
    return s + 'trace = [\n' + fmt_rows(trace) + '\n]\n'


@example
def relay_ramp_rift():
    z = profile([0, 4, 16], [60, 8, -25]) + noise(0.5, 26, 6)
    f1 = [[5000, 500], [5000, 6500]]     # western fault, south
    f2 = [[7000, 4000], [7000, 9500]]    # eastern fault, north
    src = [_river(5250, 300, 0.01, 0.03, 0.03),  # through the relay ramp
           _river(2000, 100, 0.004, 0.006, 0.002)]  # over the footwall
    common = dict(type='"normal"', dip=60, hw_side='1  # hanging wall east',
                  hw_decay=3000, fw_decay=1500, fw_ratio=0.2,
                  taper='"elliptical"')
    return dict(
        title='Relay ramp rift: two overlapping normal faults that link',
        process='two en-echelon normal faults overlapping across a relay '
                'ramp; a river enters the rift through the ramp; the faults '
                'hard-link through the ramp half way through the run; the '
                'faults move at the start of each step, in two sub-steps',
        analog='relay ramps of the Gulf of Suez rift, Egypt, and of the '
               'Gulf of Corinth rift, Greece',
        check='Before linkage (40 ka) two hanging-wall depocentres, about '
              '28 m of subsidence each, are separated by the relay ramp '
              '(about 13 m at x = 6.2, y = 5.2 km), which carries the '
              'river into the rift; the log reports the link. After it a '
              'diagonal breaching fault cuts the ramp and the joined fault '
              'subsides along its whole length: at the ramp from 0.33 to '
              'about 0.97 m/ka, and its fill thickens from about 7 m before '
              'the link to about 42 m after it. The summary shows the '
              'faulted area growing (fault subsidence first step: max 0.89 '
              'm/ka over 53 km2; last step: max 1.05 m/ka over 60 km2), '
              'wedges thickening into the faults (max about 71 m), '
              'footwalls eroded (about 0.4 km3) and the shoreline about '
              '1.3 km farther west. Changing order to "end" or substeps '
              'changes the fill a little (0.84 to 0.95 km3 for end/1 to '
              'start/4), never the fault motion.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(2, 50, 0) +
        '[structure]\norder = "start"  # faults move before transport\n'
        'substeps = 2\n' +
        _disp(0.03) +
        _channel(src, comment='relay river and footwall stream')
        + _fault(1.0, f1, 'western fault: links to the eastern one',
                 **common, link_to=2,
                 link_threshold='40  # m of slip: links at 40 ka',
                 time_curve='[[0, 1], [40, 1], [40.5, 1.6], [100, 1.6]]'
                 '  # faster once linked: 1.6 x longer')
        + _fault(1.0, f2, 'eastern fault', **common))


# Regional subsidence: the plate bends under the deposit and the water
# (flexure), and the lithosphere stretched by an older rift cools and sinks
# (thermal subsidence)
@example
def flexural_sag_delta():
    z = profile([0, 2, 9, 12, 16], [60, 0, -20, -70, -90]) + \
        noise(0.3, 27, 6)                               # shelf edge 10 km
    beta = 1.2 + 0.8 * np.clip((XK - 2.0) / 12.0, 0, 1) + \
        0.3 * gauss(12.0, 5.0, 3.0)                     # stretched eastward
    src = [_river(5000, 400, 0.01, 0.04, 0.06)]
    return dict(
        title='Flexural sag delta: a shelf-edge delta loading a cooling '
              'rift margin',
        process='river delta building over a passive margin 2 Myr after '
                'rifting: the stretched lithosphere cools and sinks '
                '(stretching factor 1.2 in the west to 2.2 in the east), '
                'and a thin elastic plate (Te 1 km) bends under the '
                'deposit and the water filling the space',
        analog='post-rift deltas of the Nile and Niger margins, whose '
               'thick deltaic wedges are carried by flexural and thermal '
               'subsidence',
        check='Thermal subsidence grows eastward with the stretching, from '
              'about 1.3 m in the west to about 4.7 m over the most '
              'stretched area (x = 12 km) in 200 ka (summary: thermal '
              'subsidence at the end). The plate bends down under the '
              'shelf-edge wedge (up to about 22 m thick) by up to about 1.9 '
              'm, over a band wider than the wedge, and rises by up to about '
              '1.3 m under the eroded upland in the west (summary: flexural '
              'deflection at the end, positive down). Together they lower '
              'the margin by up to about 6.6 m (TECTONICS is minus the sum '
              'of FLEX_DEFLECTION and THERMAL_SUBS). The river channels '
              'cross the sinking shelf and build the wedge on the slope '
              '(about 0.53 km3); the shoreline steps about 0.4 km back.',
        maps={'bathymetry': ('BATHYMETRY', z), 'beta': ('THERMAL_BETA',
                                                        beta)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.4, 0.6]) + _time(5, 40, 0) +
        _disp(0.02) + _channel(src, comment='trunk river') +
        '[flexure]\nelastic_thickness = 1000  # m: flexural parameter '
        'about 5 km\nmantle_density = 3300  # kg/m3\n'
        'sediment_density = 2300  # deposits\nwater_density = 1030\n' +
        '[thermal]\nbeta = "{D}/maps/beta.grid"  # stretching factor\n'
        'rift_end = -2000  # ka: stretching ended 2 Myr before the start\n'
        'time_constant = 62800  # ka\n')


# Lateral motion: the sediment columns move with the fault blocks
@example
def offset_fan_belt():
    z = profile([0, 4, 5, 11, 16], [70, 14, 10, 0, -30]) + \
        noise(0.5, 28, 6)                       # mountain front at 4.5 km
    trace = [[4500, -1000], [4500, 11000]]               # runs north
    src = [_river(3500, 200, 0.01, 0.04, 0.03),
           _river(7000, 200, 0.01, 0.04, 0.03)]
    return dict(
        title='Offset fan belt: river fans carried along a strike-slip '
              'fault',
        process='two rivers cross a dextral strike-slip fault at the foot '
                'of an upland; the eastern block, with the fans built on '
                'it, moves south past the western block (20 m/ka, 2 km in '
                '100 ka); the sediment columns move with the blocks',
        analog='alluvial fans offset along the Dead Sea Transform '
               '(Arava valley) and streams offset by the San Andreas '
               'fault (Carrizo Plain)',
        check='No vertical motion on the straight fault (fault subsidence '
              '0): the blocks only slide, and the log budget shows the '
              'lateral motion. Each block carries its columns 1 km, the '
              'eastern one south and the western one north: the base is '
              'offset by -1 to 1 km in y and none in x, the mid-run layer by '
              'half that (summary: lateral offset). The rivers leave the '
              'upland at the fault; their fans are dragged south with the '
              'eastern block while new fans build at the river exits, so the '
              'deposit (about 0.30 km3, up to about 14 m thick) forms a belt '
              'stretched along the fault (south-north section at x = 5.5 km) '
              'rather than two round fans, with a sharp seam at the fault '
              'where the layers of the two blocks meet. Where a block moves '
              'in over the grid edge (south-west, north-east) the edge '
              'columns are copied in.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(2, 50, 0) +
        _disp(0.03) + _channel(src, comment='upland rivers') +
        _fault(20.0, trace, 'dextral fault: the columns move', type='"dextral"',
               dip=80, hw_side='1  # eastern block (right of the trace)',
               hw_decay=2000, taper='"none"  # continues off the grid',
               lateral='true',
               lateral_decay='0  # rigid blocks'))


@example
def listric_rollover_delta():
    z = profile([0, 3, 6, 16], [15, 2, -20, -60]) + noise(0.5, 29, 6)
    trace = [[6000, -1000], [6000, 11000]]               # runs north
    src = [_river(3000, 300, 0.002, 0.008, 0.012),
           _river(7000, 300, 0.002, 0.008, 0.012)]
    return dict(
        title='Listric rollover delta: growth fault with inclined shear',
        process='a listric normal fault (dip 60 at the surface, flattening '
                'into a detachment at 3 km) cuts a delta shelf; the hanging '
                'wall collapses by antithetic inclined shear (60 degrees), '
                'so it subsides most at the fault and rolls over toward it; '
                'two rivers feed the delta across the fault',
        analog='syn-depositional growth faults of the Niger Delta and the '
               'Texas Gulf Coast (Frio Formation)',
        check='Fault subsidence per step is the same at the start and the '
              'end (constant slip, about 1.15 m/ka at the fault). After '
              '150 m of slip the hanging wall has sunk about 100 m next to '
              'the fault, half of that 2 km away and a tenth 6 km away '
              '(detachment depth / tan(dip), widened by the shear angle): '
              'a rollover basin dipping back toward the fault. It fills '
              'with a growth wedge up to about 80 m thick against the fault '
              '(west-east section at y = 5 km), sand and gravel at its foot, '
              'thinning basinward; the rivers cannot keep up, so the '
              'shoreline steps back about 2 km and the footwall coastal '
              'plain keeps only channel belts.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(2, 50, 0) +
        _disp(0.04) + _channel(src, comment='delta rivers') +
        _fault(1.5, trace, 'listric growth fault', type='"normal"', dip=60,
               hw_side='1  # hanging wall east of the trace',
               fw_ratio=0.1, taper='"none"  # continues off the grid',
               profile='"inclined_shear"', detachment_depth=3000,
               shear_angle='60  # antithetic shear, from horizontal'))


@example
def blind_thrust_fold():
    z = profile([0, 4, 16], [60, 25, -5]) + noise(0.5, 30, 6)
    trace = [[9000, 10500], [9000, -500]]       # runs south: hanging wall west
    src = [_river(2500, 300, 0.004, 0.006, 0.006),
           _river(7500, 300, 0.004, 0.006, 0.006)]
    return dict(
        title='Blind thrust fold: fault-propagation fold with growth strata',
        process='a blind thrust (dip 30, tip 1.2 km deep) folds the plain '
                'above it by trishear (apex 60 degrees); the tip propagates '
                'upward twice as fast as the slip (P/S 2); two rivers from '
                'the upland cross the growing fold',
        analog='Wheeler Ridge fault-propagation fold (San Joaquin Valley, '
               'California) and the growth strata of Sant Llorenc de '
               'Morunys (south Pyrenees)',
        check='No surface break: the log gives at most 0.35 m of uplift per '
              'm of slip. After 200 m of slip the fold crest at x = 7.5 km '
              'stands about 70 m higher, the backlimb falls off westward and '
              'a forelimb about 2.5 km wide drops to the foreland (west-east '
              'section at y = 5 km); the tip rises from 1.2 to 1.0 km, which '
              'steepens the forelimb. The fold plunges to the north and '
              'south (elliptical taper, south-north section at x = 8 km). '
              'The rivers are ponded behind the fold: a backlimb basin with '
              'up to about 10 m of gravel, sand and mud at x = 3-6 km; the '
              'crest is bare or eroded, a thin coarse strip lies on the '
              'upper forelimb and little sediment reaches the foreland.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(2, 50, 0) +
        _disp(0.04) + _channel(src, comment='upland rivers') +
        _fault(2.0, trace, 'blind thrust', type='"reverse"', dip=30,
               hw_side='1  # hanging wall west of the trace (trace runs '
                       'south)',
               fw_ratio='-1  # foreland not uplifted',
               taper='"elliptical"  # fold plunges at both ends',
               profile='"trishear"',
               tip_depth='1200  # m below the surface',
               trishear_angle=60, propagation=2))


@example
def footwall_uplift_gulf():
    z = profile([0, 5, 6.5, 9, 16], [120, 30, 0, -80, -200]) + \
        noise(0.5, 31, 6)
    trace = [[6500, 0], [6700, 5000], [6500, 10000]]     # runs north
    src = [_river(3000, 300, 0.006, 0.006, 0.004),
           _river(7000, 300, 0.006, 0.006, 0.004)]
    return dict(
        title='Footwall uplift gulf: elastic dislocation on a rift margin',
        process='a normal fault (dip 50, from the surface to 10 km depth) '
                'moves an elastic crust: the hanging wall subsides and the '
                'footwall rises, both fading over several km (Okada '
                'solution, slip tapered toward the fault tips); rivers '
                'cross the rising footwall into the deepening gulf',
        analog='southern margin of the Gulf of Corinth (Greece): uplifted '
               'footwall terraces and Gilbert-type fan deltas',
        check='The log gives the response: at most 0.65 m of hanging-wall '
              'subsidence and 0.14 m of footwall uplift per m of slip, at '
              'the fault centre (step about sin(50) = 0.77 of the slip), '
              'less toward the tips. After 150 m of slip the footwall next '
              'to the fault has risen about 17 m, still about 9 m 2.5 km '
              'away, and the hanging wall has sunk about 85 m, still 20 m 8 '
              'km away: broad, smooth flanks, unlike the decay profile. The '
              'rivers cut into the rising upland; the coast stays at the '
              'fault scarp, worn back about 0.8 km; the eroded sediment '
              'builds a coarse wedge up to about 75 m thick against the '
              'fault and fan deltas spreading into the gulf, mud farther out '
              '(west-east section at y = 5 km).',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(2, 50, 0) +
        _disp(0.04) + _channel(src, comment='footwall rivers') +
        _fault(1.5, trace, 'rift border fault', type='"normal"', dip=50,
               hw_side='1  # hanging wall east of the trace',
               taper='"elliptical"', profile='"elastic"',
               bottom_depth='10000  # m: lower edge of the fault'))


@example
def fault_bend_piggyback():
    z = profile([0, 5, 8, 16], [80, 30, 2, -25]) + noise(0.5, 32, 6)
    trace = [[6000, 10500], [6000, -500]]       # runs south: hanging wall west
    src = [_river(3000, 300, 0.006, 0.008, 0.008),
           _river(7000, 300, 0.006, 0.008, 0.008)]
    return dict(
        title='Fault-bend piggy-back basin: a thrust sheet over a ramp',
        process='a thrust sheet slides east (8 m/ka) from a lower flat at '
                '2 km depth up a 25 degree ramp onto an upper flat at '
                '400 m depth that runs on under the foreland; the ground '
                'passing over the ramp rises (fault-bend fold) and the sheet '
                'carries it, with the basin on its back, toward the '
                'foreland; two rivers from the hinterland cross the fold',
        analog='piggy-back (thrust-top) basins of the south-central '
               'Pyrenees (Ager and Tremp basins on the Montsec sheet) and '
               'the Pine Mountain thrust sheet, Appalachians',
        check='The log gives 0.42 m of uplift per m of slip (sin 25) '
              'between the surface ends of the two axial surfaces, 0.9 to '
              '4.7 km west of the trace (x = 1.3 to 5.1 km), none '
              'elsewhere. The sheet moves 800 m east in 100 ka (lateral '
              'offset of the base 0.8 km, up to 1 km where a column is '
              'stretched at the front of the ramp): the ground lifted over '
              'the ramp is carried off it, so a flat-crested anticline '
              'about 340 m high forms between a back limb at x = 1.3-2 km '
              'and a forelimb pushed east to x = 5-6 km (west-east section '
              'at y = 5 km). The rivers cross the rising fold and build '
              'deltas on the sheet in front of it (the piggy-back basin, '
              'carried east with the sheet); the eroded forelimb sheds an '
              'apron up to about 65 m thick at its foot, and thin strips '
              'of deposit cling to the back limb.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(2, 50, 0) +
        _disp(0.04) + _channel(src, comment='hinterland rivers') +
        _fault(8.0, trace, 'flat-ramp-flat thrust', type='"reverse"', dip=25,
               hw_side='1  # hanging wall west of the trace (trace runs '
                       'south)',
               taper='"none"  # continues off the grid',
               profile='"fault_bend"',
               detachment_depth='2000  # m: lower flat',
               flat_depth='400  # m: upper flat under the foreland',
               lateral='true  # the sheet carries its columns',
               lateral_decay=0))


@example
def detachment_fold_growth():
    z = profile([0, 3, 16], [10, -30, -60]) + noise(0.5, 33, 6)
    trace = [[9000, 10500], [9000, -500]]                # fold axis
    src = [_river(3000, 300, 0.002, 0.008, 0.012),
           _river(7000, 300, 0.002, 0.008, 0.012)]
    return dict(
        title='Detachment fold growth strata: a fold rising in a delta '
              'front',
        process='shortening of 1 m/ka over a detachment at 1.5 km depth '
                'folds the shelf into an anticline 6 km wide that plunges '
                'to the north and south; two deltas build out from the '
                'west toward and over the growing fold',
        analog='growth strata over detachment folds of the Niger Delta '
               'toe and of the Zagros (Dezful embayment)',
        check='The log gives 0.5 m of crest uplift per m of shortening '
              '(1.5 km depth / 3 km half-width) at the fold centre, less '
              'toward its ends. The crest rises about 50 m in 100 ka at the '
              'centre and emerges as an island (final surface); the deltas '
              'are held back behind the fold: up to about 8 m of layers '
              'thicken into the syncline west of it (x = 3-7 km) and thin '
              'and onlap onto the rising limb (growth strata, west-east '
              'section at y = 5 km); the crest gets no deposit and its '
              'flanks are reworked into strips of sand and gravel; mud '
              'reaches the deeper water east of the fold around its '
              'plunging ends (south-north section at x = 9 km: the fold '
              'dies out to the north and south).',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(2, 50, 0) +
        _disp(0.04) + _channel(src, comment='delta rivers') +
        _fault(1.0, trace, 'shortening taken up by the fold',
               type='"reverse"', hw_side=1, taper='"elliptical"',
               profile='"detachment_fold"',
               detachment_depth='1500  # m',
               fold_width='3000  # m: half-width'))


def _stream_power(k, runoff, transport, plume=2000, comment=''):
    return (f'[stream_power]{"  # " + comment if comment else ""}\n'
            f'erodibility = {k:g}  # m/ka per (m3/s)^m at unit slope\n'
            f'm = 0.5  # discharge exponent\nn = 1  # slope exponent\n'
            f'runoff = {runoff:g}  # m/a of rain running off the land\n'
            f'transport = {transport:g}  # m3 per m3/s, unit slope and ka\n'
            f'sediment_erodibility = 2  # deposits erode twice as fast\n'
            f'plume_length = {plume:g}  # m\n')


@example
def thrust_range_foreland():
    z = profile([0, 6, 9, 16], [120, 20, 0, -40]) + noise(3.0, 34, 4)
    trace = [[6500, 8500], [6500, 1500]]        # runs south: hanging wall west
    return dict(
        title='Thrust range and foreland: a rising range cut by rivers',
        process='a thrust ramp (dip 30, 1 m/ka of slip) under a coastal '
                'plain lifts a block 4 km wide and 7 km long, plunging at '
                'its ends, at 0.5 m/ka into a range over 500 ka; rain '
                '(1 m/a of runoff) drains down the land along the steepest '
                'paths, through hollows and lakes, to the sea and cuts the '
                'range by stream power (detachment-limited incision); the '
                'debris builds fans at the foot of the range, fills the '
                'trough behind it and pushes the coast out',
        analog='young ranges at thrust fronts with transverse rivers, '
               'such as the Siwalik front of the Himalaya and the '
               'foothills of western Taiwan (in form only: the Siwalik front '
               'rises up to 15 mm/a, Lave and Avouac 2000, this range '
               '0.5 mm/a)',
        check='The log gives 0.5 m of uplift per m of slip (sin 30) over the '
              'range (x = 2.5-6.5 km, y = 1.5-8.5 km, less toward its ends): '
              '250 m in 500 ka at the centre. Stream power lowers it by '
              'about 1.7 km3 (a third of the 5.6 km3 of uplift): the crest '
              'only by 20 to 30 m, the edges of the steep front and back by '
              '110 to 130 m, cut into valleys about 25-45 m deep that reach '
              'back into the range (at x = 5-6 km). The debris builds '
              'gravelly fans up to about 100 m thick at the foot of the front '
              '(x = 6.6-7.5 km; they slope 6 degrees at the top and less than '
              '2 degrees from x = 7.8 km) and up to about 95 m thick in the '
              'trough behind the range (x = 1-2.4 km), sand over the coastal '
              'plain, and moves the coast about 2.1 km out (mean shoreline '
              'x = 8.8 to 10.9 km), with mud spread offshore. About 0.29 km3 '
              'reaches the sea and 0.08 km3 is carried off the grid, mostly '
              'mud in the plume. With steps of 20 to 1.25 ka the eroded and '
              'the laid down volume change by 1 % or less, the volume '
              'brought to the sea by up to 10 %. Unlike nature: the hanging '
              'wall rises straight up and is not carried over the foreland, '
              'and the plate does not bend under it, so no foredeep forms.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={'disp_level': ([[-200, 0.5], [-60, 1], [-30, 2], [-15, 4],
                                [-5, 8], [0, 10], [5, 0.2], [400, 0.2]],
                               'dispersion multiplier vs elevation above '
                               'sea level (m): weak on land, where the '
                               'rivers shape the range')},
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(10, 50, 0) +
        _disp(0.04) +
        _fault(1.0, trace, 'thrust ramp under the range', type='"reverse"',
               dip=30, hw_side='1  # hanging wall west of the trace',
               taper='"elliptical"  # the range plunges at its ends',
               profile='"fault_bend"', detachment_depth='2000  # m') +
        _stream_power(100, 1.0, 1e8, comment='rivers cutting the range'))


@example
def thrust_load_foredeep():
    z = profile([0, 5, 9, 16], [100, 30, 0, -30]) + noise(3.0, 35, 4)
    trace = [[5000, 10500], [5000, -500]]       # runs south: hanging wall west
    return dict(
        title='Thrust-load foredeep: a flexural foreland basin',
        process='a thrust ramp (dip 30, 2 m/ka of slip) lifts a sheet 4 km '
                'wide at 1 m/ka into a range over 500 ka; the thickened '
                'crust is a load (2600 kg/m3) on a thin elastic plate '
                '(Te 500 m), which bends down under and in front of the '
                'range; rivers cut the range by stream power and fill the '
                'foredeep, and the sea floods it',
        analog='flexural foreland basins in front of growing thrust '
               'belts: the Ebro basin (Pyrenees), the Swiss Molasse '
               '(Alps) and the Ganges foredeep (Himalaya), at a small '
               'scale',
        check='The log gives 0.5 m of uplift per m of slip over the sheet (x '
              '= 1-5 km) and lists the structural uplift density 2600 kg/m3 '
              'for the flexure. The plate bends down by up to about 200 m '
              'under the range (x = 3 km, y = 5 km), about 135 m at the '
              'thrust front, fading eastward to nothing at x = 13 km with a '
              'slight bulge (about 3 m up) beyond (summary: flexural '
              'deflection at the end, positive down; less toward the north '
              'and south ends of the grid, where the load stops). The range '
              'still rises to about 390 m. The foredeep in front of it sinks '
              'below sea level, the shoreline steps back about 3.6 km to the '
              'thrust front (mean x = 8.9 to 5.3 km), and the debris of the '
              'range (about 3.8 km3 eroded) fills it with a wedge that '
              'thickens toward the front: about 200 m of gravel and sand at '
              'its foot, thinning to about 10 m of mud 4 km out (west-east '
              'section at y = 5 km); a river keeps a gap through the range '
              'near y = 4 km, and the hinterland trough behind the range '
              'fills with up to about 75 m.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={'disp_level': ([[-200, 0.5], [-60, 1], [-30, 2], [-15, 4],
                                [-5, 8], [0, 10], [5, 0.2], [400, 0.2]],
                               'dispersion multiplier vs elevation above '
                               'sea level (m): weak on land, where the '
                               'rivers shape the range')},
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(10, 50, 0) +
        _disp(0.04) +
        _fault(2.0, trace, 'thrust ramp under the range', type='"reverse"',
               dip=30, hw_side='1  # hanging wall west of the trace',
               taper='"none"  # continues off the grid',
               profile='"fault_bend"', detachment_depth='2000  # m') +
        _stream_power(100, 1.0, 1e8, comment='rivers cutting the range') +
        '[flexure]\nelastic_thickness = 500  # m: flexural parameter about 3 km\n'
        'mantle_density = 3300  # kg/m3\n'
        'sediment_density = 2300  # deposits\nwater_density = 1030\n'
        'tectonic_density = 2600  # the thrust sheet loads the plate\n')


_RANGE_DISP = ([[-200, 0.5], [-60, 1], [-30, 2], [-15, 4], [-5, 8], [0, 10],
                [5, 0.2], [400, 0.2]],
               'dispersion multiplier vs elevation above sea level (m): '
               'weak on land, where rivers and hillslopes shape the range')


def _hillslope(k, sc=0, comment=''):
    s = (f'[hillslope]{"  # " + comment if comment else ""}\n'
         f'diffusivity = {k:g}  # m2/ka: soil creep on land\n')
    if sc:
        s += f'critical_slope = {sc:g}  # non-linear creep near this slope\n'
    return s


@example
def orographic_range_rain():
    z = profile([0, 6, 9, 16], [120, 20, 0, -40]) + noise(3.0, 36, 4)
    trace = [[6500, 8500], [6500, 1500]]        # runs south: hanging wall west
    return dict(
        title='Orographic range: rain on the windward front, hillslope creep',
        process='the thrust range of example 34 (dip 30, 1 m/ka of slip, '
                'fault-bend fold) rises in a wind from the sea in the east; '
                'the rain (0.6 m/a of runoff at sea level) doubles every km '
                'of height and grows on slopes facing the wind, so the '
                'eastern front is wetter than the western back slope; '
                'rivers cut it by stream power and soil creep (hillslope '
                'diffusion, non-linear near a slope of 0.6) rounds the '
                'valley sides; the erosion and exhumation of each step are '
                'written as maps',
        analog='ranges with a windward-lee rainfall contrast, such as the '
               'Southern Alps of New Zealand and the Olympic Mountains '
               '(Washington), at a small scale',
        check='The log lists the orographic rain (gradient 1 per km, wind '
              'from 90 degrees, windward factor 20) and the hillslope '
              'diffusivity. Over 500 ka the EXHUMATION map (eroded '
              'thickness summed since the start; structure_analysis.py '
              'gives its mean along y = 5 km per km) is about twice as '
              'large on '
              'the eastern, windward front of the range (x = 5-6.5 km, mean '
              'about 85 m) as on its western back slope (x = 2.5-4 km, about '
              '35 m); without the orographic rain the two are close (about '
              '55 and 45 m). Hillslope creep moves about 0.3 km3 of ground '
              'into the valleys and onto the plains at the foot of the '
              'range (the hillslope row of the surface budget) and the fans '
              'at the foot of the eastern front (up to about 90 m) are '
              'thicker than the fill of the trough behind the range (up to '
              'about 75 m).',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={'disp_level': _RANGE_DISP},
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(10, 50, 0) +
        _disp(0.04) +
        _fault(1.0, trace, 'thrust ramp under the range', type='"reverse"',
               dip=30, hw_side='1  # hanging wall west of the trace',
               taper='"elliptical"  # the range plunges at its ends',
               profile='"fault_bend"', detachment_depth='2000  # m') +
        _stream_power(100, 0.6, 1e8, comment='rivers cutting the range') +
        'rain_gradient = 1  # rain doubles every km of height\n'
        'wind_azimuth = 90  # wind from the east (the sea)\n'
        'windward_factor = 20  # more rain on slopes facing the wind\n' +
        _hillslope(20, 0.6, 'soil creep on the slopes') +
        '[maps]\nerosion = true  # EROSION and EXHUMATION of every step\n')


@example
def critical_taper_wedge():
    z = profile([0, 9, 12, 16], [100, 10, 0, -30]) + noise(2.0, 37, 4)
    traces = [[[3500, 10500], [3500, -500]], [[6000, 10500], [6000, -500]],
              [[8500, 10500], [8500, -500]]]
    kw = dict(type='"reverse"', dip=30, hw_side=1,
              taper='"none"  # continues off the grid',
              profile='"fault_bend"', detachment_depth='1500  # m')
    return dict(
        title='Critical-taper wedge: thrusts that break forward in turn',
        process='three thrusts 2.5 km apart over a detachment at 1.5 km '
                'depth (dip 30, 2 m/ka of slip each when active) take the '
                'shortening one at a time: a new thrust starts in front of '
                'the wedge when its surface slopes at the critical taper '
                '(3 degrees) from its highest crest to the next thrust, an '
                'inner thrust slips out of sequence when the wedge is below '
                'it; rivers erode the wedge and fill the foreland',
        analog='forward-breaking thrust wedges with out-of-sequence '
               'thrusting, such as the Taiwan foothills and the sub-Andean '
               'belt of Bolivia, at a small scale',
        check='The log reports when each thrust starts (in sequence, from '
              'west to east: the middle one at 150 ka and the eastern one '
              'at 360 ka, each once the wedge reaches the critical taper of '
              '3 degrees) and when an inner one slips out of sequence to '
              'build the wedge back up (the western one from 160 ka, the '
              'middle one from 370 ka). The crests rise in turn, the inner '
              'ones highest (about 330-410 m at the end, the frontal one '
              'about 150 m), and the surface of the wedge from x = 3 to 9 '
              'km keeps close to the critical taper (about 3 degrees). The '
              'FAULT_THROW of each step shows which thrust slipped '
              '(structure_analysis.py lists where the largest throw is '
              'through time). The '
              'rivers cut the crests (EXHUMATION up to about 350 m) and the '
              'debris fills the lows between the sheets and the foreland '
              'in front of the active thrust.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={'disp_level': _RANGE_DISP},
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(10, 60, 0) +
        _disp(0.04) +
        ''.join(_fault(2.0, t, f'thrust {i + 1}', **kw)
                for i, t in enumerate(traces)) +
        '[thrust_sequence]  # one thrust at a time\n'
        'faults = [1, 2, 3]  # hinterland to foreland\n'
        'rule = "taper"\n'
        'critical_taper = 3  # degrees\n' +
        _stream_power(50, 0.5, 1e8, comment='rivers cutting the wedge') +
        _hillslope(10, comment='soil creep on the slopes') +
        '[maps]\nerosion = true  # EROSION and EXHUMATION of every step\n')


@example
def trishear_folded_layers():
    z = profile([0, 16], [-3, -12]) + noise(0.5, 38, 6)
    trace = [[9000, 10500], [9000, -500]]       # hanging wall west
    sl = [[0, 0], [150, 150], [250, 180]]
    return dict(
        title='Trishear folded layers: a blind thrust folds a carbonate '
              'platform',
        process='a carbonate platform keeps up with a fast sea-level rise '
                'for 150 ka (pre-growth beds, about 150 m); then a blind '
                'thrust (dip 30, 2 m/ka, upper tip 400 m deep, apex 60 '
                'degrees, P/S 1) folds it by trishear for 100 ka while the '
                'platform keeps growing over the fold; the buried layers '
                'move with the displacement at their own depth '
                '(fold_layers), so the older beds, nearer the tip, fold '
                'more tightly than the surface and the growth strata',
        analog='fault-propagation folds with growth strata such as the '
               'Sant Llorenc de Morunys fold (south Pyrenees) and the '
               'folded carbonate platforms of the Zagros',
        check='The log reports the folding of buried layers. The platform '
              'keeps up with the sea-level rise: about 150 m of pre-growth '
              'beds (0-150 ka). In the west-east section at y = 5 km the '
              'horizons are folded over the tip, and the older the horizon '
              'the steeper and narrower its forelimb: about 23.5 degrees '
              'over 100 m for the oldest, 15 degrees over 200 m in the '
              'middle of the pre-growth beds, about 10 degrees in the '
              'growth strata and 8.4 degrees at the surface (structure_'
              'analysis.py with --x 6 12). With fold_layers = false all '
              'pre-growth horizons keep one forelimb (14 degrees over 200 '
              'm). The growth strata (150-250 ka) thin from about 30 m off '
              'the fold to 0-2 m over the crest, which grows up to sea '
              'level. HORIZON_SHIFT holds how far each horizon moved apart '
              'from the surface: up to about 40 m on the forelimb.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={**_curves('carb_level'),
                'sea_level': (sl, 'sea level (time ka, level m)')},
        toml=_sed(MIXED, [0.1, 0.4, 0.4, 0.1]) +
        _time(2.5, 100, 0, 'sea_level') +
        '[[dispersion]]\nfactor = 0.02  # m2/ka\n' +
        _growth(1.2, 4) +
        _fault(2.0, trace, 'blind thrust', type='"reverse"', dip=30,
               hw_side='1  # hanging wall west of the trace',
               fw_ratio='-1  # foreland not uplifted',
               taper='"elliptical"  # the fold plunges at both ends',
               profile='"trishear"',
               tip_depth='400  # m below the surface',
               trishear_angle=60, propagation=1,
               time_curve='[[0, 0], [150, 0], [150.5, 1], [250, 1]]  '
                          '# starts at 150 ka') +
        '[structure]\nfold_layers = true  # buried layers fold at their '
        'own depth\nfold_depth_step = 10  # m\n')


@example
def thrust_stack_repeat():
    z = profile([0, 4, 7, 16], [40, 5, -15, -30]) + noise(0.5, 39, 6)
    traces = [[[6000, 10500], [6000, -500]], [[9000, 10500], [9000, -500]]]
    src = [_river(3000, 300, 0.01, 0.03, 0.03),
           _river(7000, 300, 0.01, 0.03, 0.03)]
    kw = dict(type='"reverse"', dip=30, hw_side=1,
              taper='"none"  # continues off the grid',
              profile='"fault_bend"', detachment_depth='1500  # m',
              lateral='true  # the sheet carries its columns',
              lateral_decay=0)
    return dict(
        title='Thrust stack: imbricates carry their hanging wall over the '
              'basin fill',
        process='deltas fill a basin for 100 ka; then two emergent thrusts '
                '(dip 30, 10 m/ka) break forward one after the other '
                '(thrust sequence by slip: 600 m on the western one, then '
                'the eastern one); each carries its hanging wall east over '
                'the footwall (stack_thrusts), so the basin fill in front '
                'of it is overridden and buried under the sheet: a repeated '
                'section, summed in FAULT_BURIED',
        analog='imbricate thrust stacks with repeated sections, such as '
               'the foothills of the Canadian Rockies and the Moine thrust '
               'belt (Scotland), at a small scale',
        check='The log lists the thrust sequence and reports when the '
              'eastern thrust takes the slip (after 600 m on the western '
              'one, at 160 ka). Each sheet moves east over its footwall by '
              'its heave: FAULT_BURIED shows a strip east of each trace '
              'where the basin fill of the footwall now lies under the '
              'sheet, about 0.5 km wide and 3-26 m thick (thicker towards '
              'the basin) at x = 6 km, about 0.3 km wide and 10-20 m thick '
              'at x = 9 km, about 0.13 km3 in all (structure_analysis.py). '
              'Without stack_thrusts the sheet stops at the trace and the '
              'overridden columns are lost.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(2, 100, 0) +
        _disp(0.04) + _channel(src, comment='delta rivers') +
        ''.join(_fault(10.0, t, f'thrust {i + 1}',
                       time_curve='[[0, 0], [100, 0], [100.5, 1], [200, 1]]'
                                  '  # starts at 100 ka', **kw)
                for i, t in enumerate(traces)) +
        '[thrust_sequence]  # forward-breaking\n'
        'faults = [1, 2]\nrule = "slip"\nslip = 600  # m on each before the '
        'next\n' +
        '[structure]\nstack_thrusts = true  # hanging wall over the '
        'footwall\n')


def _slope_failure(angles, runout, fine=0, turb=0.5, comment=''):
    s = (f'[slope_failure]{"  # " + comment if comment else ""}\n'
         f'critical_angle = [{", ".join(f"{a:g}" for a in angles)}]'
         '  # degrees, per sediment: steeper ground fails\n'
         f'runout_angle = {runout:g}  # degrees: debris flows stop on '
         'gentler ground\n')
    if fine:
        s += (f'fine_diameter = {fine:g}  # mm: finer grains run on as '
              'turbidity currents\n'
              f'turbidite_angle = {turb:g}  # degrees: where they stop\n')
    return s


PROCESS_40 = ('the river Meganitis lays gravel, sand and mud at a straight coast '
              'for 6000 years at constant sea level and builds a delta into 350 m '
              'of water. Every step of 50 years holds one strong earthquake (19 % '
              'g): ground steeper than 14.2 degrees (gravel), 9.2 '
              '(sand) or 15.2 (mud) fails; the debris stops on ground gentler '
              'than 2 degrees and the mud runs on as turbidity currents down to '
              '0.3 degrees')
CHECK_40 = (
    'Numbers of the run as given, at 6 ka. Slopes are means over the '
    'rows of the grid where the coast grew by 100 m or more; in '
    'brackets the slopes in front of the river.\n'
    '\n'
    '| | Run | Nature |\n'
    '|---|---|---|\n'
    '| Delta front, first 150 m | 10.8 (12.1) degrees | 14 (Papatheodorou and '
    'Ferentinos 1997), 15-35 (Beckers et al. 2018) |\n'
    '| Slope below it, to 250 m of water | 10.9 (12.6) degrees | 8 |\n'
    '| Apron | 1.6 degrees | 2 |\n'
    '| Plain along the river | 1.16 degrees | 1.1 |\n'
    '| Thickness on the front | 65 m on average, at most 100 m | 40-60 m in '
    'the Holocene, in places over 100 m |\n'
    '| Thickness on front and slope | 25 m on average, 4.2 m/ka | 3-5 m/ka on '
    'prodeltas of western Greece |\n'
    '| Failed in one earthquake | 0.20 to 2.7 million m3, median 1.5 | 1995, '
    'off the Meganitis: 5 m over 0.2 km2, 1 million |\n'
    '| Single scars | 1300 m3 to 2.6 million, median 96000; 92 % in the range '
    'of 1995 | 1995, four sites: 4000 to 3 million |\n'
    '| Depth of the scars | 0.8 to 14 m on 80 % of the area, median 3.6, at '
    'most 31 m; half of the volume from more than 10 m | 5-6 m |\n'
    '| Thickness of the lobes | 0.5 to 1.3 m on 80 % of the area, at most 3.3 '
    'm | 2-10 m |\n'
    '\n'
    '- Of the 0.55 km3 of deposit 35 % lies on land, 10 % on the front, 22 % '
    'on the slope and 34 % on the apron and the floor. Nothing leaves the '
    'grid.\n'
    '- The shore moves out by 750 m at the river and 510 m on average.\n'
    '- SLOPE_FAILURE_MAP shows the scars at the shore and the lobes 1.5 to 5 '
    'km from it: the debris passes the slope, which is steeper than 2 '
    'degrees, and leaves gravel and sand on the apron while mud covers the '
    'slope.\n'
    '- Without `[slope_failure]` the front stands at 26 degrees on average, '
    'up to 38, and 1 % of the deposit reaches the apron and the floor.\n'
    '\n'
    '**What the run was given and what it shows.** Given: the angles '
    'at which ground fails, the 2 degrees where debris stops (so the '
    'apron) and the time in flood (so the slope of the plain). Shown: '
    'how much fails, the size of the scars, the thickness of the '
    'deposit and where it lies.\n'
    '\n'
    '**Measured inputs.** Suspended load 60000 m3/a (class 40000 to '
    '80000), bedload to suspended load 35:65, bed of 31.8 mm, 55.8 m '
    'wide, slope 1.1 degrees (Watkins et al. 2020, catchment 67). Sea '
    'floor: 8 degrees down to 250 m of water, then the 300 and 350 m '
    'contours of fig. 2a of Papatheodorou and Ferentinos (1997). '
    'Strength of the mud and earthquakes of 19-30 % g in 50 years '
    '(Lykousis et al. 2009).\n'
    '\n'
    '**Assumed.** The river floods with 170 m3/s, which gives the '
    'measured width by the law of the program, for 4.7 hours a year, '
    'which lets it carry its load on the measured slope. A quarter of '
    'the suspended load is sand, mud is 0.02 mm. Friction angles of 35 '
    '(gravel) and 30 degrees (sand), and wet ground twice as heavy as '
    'under water. mud_with_sand 0.05, the dispersion, the grains of '
    'the older ground, the starting noise of 0.5 m, 0.3 degrees for '
    'the turbidity currents. No uplift, subsidence, waves or change of '
    'sea level.\n'
    '\n'
    '**Against nature.**\n'
    '\n'
    '- There is no break between a steep front and a gentler slope: mud and '
    'sand settle close to the shore, the mud stands up to 15.2 degrees, and '
    'in front of the river the upper slope steepens to nearly that (14.9 '
    'degrees over its first 500 m).\n'
    '- The scars are uneven, not slabs of 5 m, and the lobes are too '
    'thin. The rule takes away all the ground above the critical '
    'slope; failure_depth only sets the depth over which the angle is '
    'averaged. The debris spreads until its surface has 2 degrees.\n'
    '- The channel 40 m deep off the river mouth does not form: floods '
    'do not run on under water here.\n'
    '- With 25 % g the sand fails at 3.4 and the gravel at 8.4 '
    'degrees, while the sea floor starts at 8: no delta grows, and 98 '
    '% of the supply ends on the apron and the floor. All ground above '
    'its angle fails in every earthquake, so only the low end of the '
    'expected acceleration can be used.\n'
    '- With `submarine_only = true` the last cell of land cannot fail: a '
    'cliff of up to 48 degrees stays at the shore and a quarter less fails.\n'
    '- In plan the shore lies between an arc and a triangle, nearer the arc '
    '(38 m off it and 54 m off the triangle, root mean square). The river '
    'draws it: without `[slope_failure]` it does the same (42 and 72 m).\n'
    '- Thin mud reaches the north and south edges of the grid (at most 7 m), '
    'where it cannot leave.\n'
    '\n'
    '| Run | Front, slope (degrees) | Shore, most (m) | Failed in a '
    'step, median (million m3) | Failed in all (km3) | On apron and '
    'floor (%) |\n'
    '|---|---|---|---|---|---|\n'
    '| **This run** | 10.8, 10.9 | 750 | 1.5 | 0.185 | 34 |\n'
    '| No `[slope_failure]` | 25.9, 10.8 | 1100 | - | 0 | 1 |\n'
    '| Angles without an earthquake: 35, 30, 25 | 21.1, 11.0 | 1000 | 0.43 | '
    '0.055 | 10 |\n'
    '| 25 % g: 8.4, 3.4, 6.9 | no delta | 0 | 4.6 | 0.543 | 98 |\n'
    '| submarine_only = true | 16.6, 10.8 | 950 | 1.1 | 0.135 | 25 |\n'
    '| Suspended load 40000 m3/a | 10.2, 10.7 | 700 | 1.1 | 0.137 | 37 |\n'
    '| Suspended load 80000 m3/a | 10.7, 11.3 | 800 | 1.8 | 0.234 | 32 |\n'
    '| In flood 1 day a year | 9.3, 12.1 | 900 | 2.4 | 0.292 | 53 |\n'
    '| No dispersion | 11.2, 10.8 | 750 | 1.5 | 0.192 | 35 |\n'
    '| failure_depth 0 | 10.3, 10.9 | 750 | 1.5 | 0.189 | 34 |\n'
    '| Other starting noise | 10.8, 10.9 | 750 | 1.5 | 0.187 | 34 |\n'
    '| An earthquake every 25 years | 10.5, 10.9 | 750 | 0.74 | 0.190 | 35 |\n'
    '| An earthquake every 100 years | 10.9, 10.9 | 750 | 2.9 | 0.175 | 32 |\n'
    '| Cells of 100 m | 9.8, 10.7 | 800 | 1.5 | 0.186 | 34 |\n'
    '| Cells of 100 m, 10 % of the suspended load is sand | 9.5, 11.2 | 800 | '
    '1.2 | 0.157 | 29 |\n'
    '| Cells of 100 m, 50 % of the suspended load is sand | 9.1, 10.1 | 700 | '
    '2.1 | 0.249 | 45 |\n'
    '\n'
    'With 1 day in flood a year the plain is gentler, 0.73 degrees. Steps of '
    '25 and 100 years change the bed by 3 and 5 % of the change of height, '
    'and by 2 % without `[slope_failure]`; another starting noise changes it '
    'by 4 %. The run takes about 15 minutes; with cells of 100 m it takes 2 '
    'minutes and gives nearly the same numbers.')


@example
def fan_delta_collapse():
    # The Meganitis fan delta on a 50 m grid: a plain at the measured slope of
    # the river bed, a straight shore and the sea floor off the river mouth
    # (Papatheodorou and Ferentinos 1997: 8 degrees, then the 300 and 350 m
    # contours of their fig. 2a), without the delta front
    cs, nx, ny = 50.0, 160, 120
    x = np.arange(nx) * cs / 1000
    tan = math.tan
    plain = tan(math.radians(1.1))
    foot = 2 + 0.25 / tan(math.radians(8))       # 250 m of water, km
    z = np.interp(x, [0, 2, foot, 4.4, 5.25, 8],
                  [2000 * plain, 0, -250, -300, -350, -350])
    rough = _smooth_noise(40, nx, ny)
    z = z[:, None] + 0.5 * rough / rough.std()
    year = SECONDS_PER_KA / 1000
    suspended = 60e3 / year                      # m3/s, pores included
    bed = suspended * 35 / 65
    row = (f'  [100, 3000, 170, {bed:.4g}, {suspended * 0.25:.4g}, '
           f'{suspended * 0.75:.4g}],\n')
    return dict(
        title='Fan-delta collapse: slumps, debris lobes and turbidites',
        process=PROCESS_40,
        analog='The fan delta of the Meganitis river west of Aigio, Gulf of '
               'Corinth, Greece (Papatheodorou and Ferentinos 1997, Mar. '
               'Geol. 137, 287-304; Lykousis et al. 2009, Int. J. Earth '
               'Sci. 98, 807-822; Beckers et al. 2018, Nat. Hazards Earth '
               'Syst. Sci. 18, 1411-1425; Watkins et al. 2020, Basin Res., '
               'doi:10.1111/bre.12444)',
        check=CHECK_40,
        cellside=cs,
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml='[sediments]\n'
        '# 31.8 mm: d50 of the river bed near the mouth, and 0.25 mm: typical '
        'sand (Watkins et al.\n'
        '# 2020, table 1 and sect. 3.4); 0.02 mm: ASSUMED\n'
        'diameters = [31.8, 0.25, 0.02]  # mm\n'
        'base_fractions = [0.3, 0.3, 0.4]  # ASSUMED\n' +
        _time(0.05, 120, 0).replace('[time]\n', '[time]\n'
        '# One step is 50 years and holds one strong earthquake: 19 to 30 % g '
        'is expected in 50\n'
        '# years (Lykousis et al. 2009). The step is part of the setting; do '
        'not change it alone.\n'
        '# Sea level at its present height for 6 ka, no uplift or '
        'subsidence: ASSUMED\n') +
        _disp(0.02).replace('[[dispersion]]\n', '[[dispersion]]\n'
        '# creep and stirring by small waves: ASSUMED; without it the run '
        'is nearly the same\n') +
        '[[channel]]  # the Meganitis\nfactor = 1\n'
        'mud_with_sand = 0.05  # as example 02: ASSUMED\n'
        '# share of the time in flood at which the river carries its sand and '
        'gravel on the\n'
        '# measured slope of its bed, 1.1 degrees: 4.7 hours a year\n'
        'flood_share = 0.00054\n'
        '# water: the flood whose width is the measured one, 55.8 m, by the '
        'law of the program\n' +
        MEASURED + ' a suspended load of 60000 m3/a\n'
        '# (class 40000 to 80000, Watkins et al. 2020, fig. 3) and bedload to '
        'suspended load 35:65\n'
        '# (sect. 3.4). ASSUMED: a quarter of the suspended load is sand; '
        'all the bedload is 31.8 mm\n'
        'sources = [  # x (m), y (m), water (m3/s), sediment of each type '
        '(m3/s)\n' + row + ']\n' +
        _slope_failure([14.2, 9.2, 15.2], 2, 0.05, 0.3).replace(
            '[slope_failure]\n', '[slope_failure]\n'
            '# Critical angles under an earthquake of 19 % g, the low end of '
            'what is expected in 50\n'
            '# years. Mud: strength of Lykousis et al. (2009, table 4). '
            'Gravel and sand: friction\n'
            '# angles 35 and 30 degrees less atan(0.19 x 2), 2 the wet over '
            'the submerged weight:\n'
            '# ASSUMED. Without an earthquake: 35, 30 and 25 degrees\n') +
        '# the shore fails with the front, whose face is under water; with '
        'true the last cell of\n'
        '# land cannot fail and stays as a cliff\n'
        'submarine_only = false\n'
        'failure_depth = 5  # m: thickness of the slabs that failed in 1995 '
        '(Papatheodorou and Ferentinos 1997)\n')


def _karst(rate, soluble, cover, comment=''):
    return (f'[karst]{"  # " + comment if comment else ""}\n'
            f'rate = {rate:g}  # m of soluble sediment dissolved per ka '
            'above the sea\n'
            f'soluble = [{", ".join(str(i) for i in soluble)}]  # sediments '
            'that dissolve\n'
            f'cover = {cover:g}  # m of insoluble sediment that seals the '
            'surface\n')


@example
def karst_cycle_platform():
    # Flat-topped carbonate platform with a margin at x = 10 km; sea level
    # swings 20 m in 40 ka cycles while rising slowly, so every lowstand
    # exposes the platform top
    z = profile([0, 10.0, 11.0, 16], [-4, -6, -40, -300]) + \
        noise(0.4, 41, 6)
    sl = sine_sealevel(200, 2, 0, 10, 40, trend=0.05)
    return dict(
        title='Karst cycle platform: exposure surfaces on a carbonate '
              'platform',
        process='carbonate growth on a flat-topped platform under glacial '
                'sea-level cycles (20 m swings every 40 ka, rising 10 m in '
                '200 ka); each lowstand exposes the platform top, where '
                'rain dissolves the carbonate at 0.1 m/ka (0.5 m of '
                'insoluble cover would seal it, but the grown carbonate is '
                'pure and leaves no residue)',
        analog='Pleistocene of the Bahamas and Florida Keys (stacked '
               'highstand units separated by karstified exposure surfaces '
               'and terra rossa)',
        check='Five exposure periods of 28-32 ka (EXPOSURE_MAP), one per '
              'lowstand, from 14-46 ka to 172-200 ka; the outer margin is '
              'exposed for a shorter time and the slope (x > 11.4 km) '
              'stays under water. Each period dissolves about 3 m of the '
              'platform top (KARST_MAP), 15 m in all, 1.6 km3 against 4.4 '
              'km3 grown (budget row "karst"). Most of it is grown again '
              'in the next highstand, so the platform ends only about 3 m '
              'thinner (20 m of carbonate against 23 m without [karst]); '
              'in the section each highstand unit is cut by an exposure '
              'surface where its top was dissolved, with no layers from '
              'the exposed steps. The rate, 100 mm/ka, lies in the 50-120 '
              'mm/ka calculated for Middle Caicos (Mylroie and Mylroie '
              '2016, GSA Annual Meeting, poster); Guam gives about 50 '
              'mm/ka (Mylroie and Mylroie 2017, doi 10.1144/SP466.2), '
              'with which this run would dissolve 8 m and end 21.6 m '
              'thick. The 20 m sea-level swings are smaller than the '
              'glacial ones of the Pleistocene (about 120 m).',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={**_curves('disp_level', 'carb_level'),
                'sealevel': (sl, 'sea level (time ka, level m)')},
        toml=_sed(MIXED, [0.0, 0.3, 0.7, 0.0]) +
        _time(2, 100, sl[0][1], 'sealevel') + _disp(0.02) +
        _growth(1.0, 4) + _karst(0.1, [4], 0.5, 'dissolution when exposed'))


def _tide(rng, factor, uc, comment=''):
    return (f'[tide]{"  # " + comment if comment else ""}\n'
            f'range = {rng:g}  # m, tidal range\n'
            f'factor = {factor:g}  # m/ka, erosion rate scale\n'
            f'critical_velocity = [{", ".join(f"{u:g}" for u in uc)}]'
            '  # m/s, per sediment\n')


@example
def macrotidal_estuary():
    # Coastal plain 2.5-3.5 m above sea level (above high water) cut by a
    # funnel-shaped embayment
    # 0.6 km wide at its head (x = 3 km) and 6 km wide at its mouth
    # (x = 11 km), a few m deep; open shelf beyond
    z = profile([0, 3.0, 11.0, 13.0, 16], [3.5, 3.0, 2.5, -12, -25])
    half = np.clip(0.3 + 2.7 * (XK - 3.0) / 8.0, 0.3, 3.0)
    inside = np.exp(-((YK - 5.0) / half) ** 4) * (XK > 2.6)
    z = z - inside * (z - profile([0, 3.0, 11.0, 13.0, 16],
                                  [-1.0, -1.5, -6.0, -12, -25]))
    z += noise(0.3, 42, 6)
    src = [_river(5000, 300, 0.0, 0.004, 0.012, x=100)]
    return dict(
        title='Macrotidal estuary: tidal channels, sand bars and mud flats',
        process='a river brings sand and mud to the head of a funnel-shaped '
                'estuary with a 4 m tidal range; the tidal prism drains '
                'through the estuary, its currents scour the channels where '
                'they are faster than the critical velocity of the grains '
                '(sand 0.35 m/s, mud 0.2 m/s) and the load settles where '
                'the water is quiet',
        analog='Severn estuary and Bristol Channel (UK); Cobequid Bay - '
               'Salmon River estuary, Bay of Fundy (Canada)',
        check='Peak tidal currents (TIDE_VELOCITY_MAP) reach 2.5 m/s in the '
              'first step and settle at 1.2-1.5 m/s as the channels deepen '
              'to fit the prism; they stay near 0.2 m/s on the flats. Two '
              'channels, 300-400 m wide, cut along the estuary and deepen '
              'seaward (thalweg 4 m at x = 6 km, 8 m at 8 km, 11-12 m at the '
              'mouth, 1-6 m below the start) around a sand bar up to 5 m '
              'thick at x = 9-12 km. The rest of the estuary fills with mud '
              'flats, 1.7 m on average, and the intertidal area grows from '
              '17 % to 47 % of the estuary. The channels keep 76 % sand, the '
              'flats 23 %. Without [tide] the river sand spreads over the '
              'estuary floor (59 % sand), there are no channels deeper than '
              '3 m and the intertidal area stays below 20 %.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.5, 0.5]) + _time(2, 50, 0) +
        _disp(0.02) + _channel(src, comment='river') +
        _tide(4, 0.02, [1.0, 0.35, 0.2], 'semidiurnal tide'))


def _pelagic(rate, comp, hemi, hcomp, shore, mind, fulld, carb, lyso, ccd,
             comment=''):
    return (f'[pelagic]{"  # " + comment if comment else ""}\n'
            f'rate = {rate:g}  # m/ka, pelagic rain\n'
            f'composition = [{", ".join(f"{v:g}" for v in comp)}]'
            '  # parts per sediment\n'
            f'hemipelagic = {hemi:g}  # m/ka at the shore\n'
            'hemipelagic_composition = '
            f'[{", ".join(f"{v:g}" for v in hcomp)}]\n'
            f'shore_length = {shore:g}  # m, decay away from the shore\n'
            f'min_depth = {mind:g}  # m, no rain in shallower water\n'
            f'full_depth = {fulld:g}  # m, full rain below\n' +
            (f'carbonate = [{", ".join(str(c) for c in carb)}]'
             '  # dissolves below the lysocline\n'
             f'lysocline = {lyso:g}  # m\n'
             f'ccd = {ccd:g}  # m, carbonate compensation depth\n'
             if ccd else ''))


@example
def pelagic_drape_ccd():
    # Coastal plain, shelf to x = 5 km, slope to a basin floor 1.4-1.8 km
    # deep; no river: the shelf, slope and basin get only the rain, moved
    # on by slope dispersion
    z = profile([0, 2.0, 5.0, 9.0, 16], [40, 0, -60, -1400, -1800]) + \
        noise(0.5, 43, 6)
    return dict(
        title='Pelagic drape and CCD: hemipelagic mud, carbonate ooze and '
              'a condensed basin floor',
        process='a sediment-starved margin where only rain arrives: '
                'hemipelagic mud, 0.3 '
                'm/ka at the shore falling off over 2.5 km, and pelagic '
                'carbonate ooze (80 % carbonate, 20 % clay) at 0.03 m/ka; '
                'the carbonate dissolves below the lysocline (900 m) and '
                'none reaches the floor below the CCD (1400 m)',
        analog='Pleistocene hemipelagic drape of the northern Gulf of '
               'Mexico slope; carbonate ooze above the CCD and red clay '
               'below it on the flanks of the Ontong Java Plateau',
        check='The rain (PELAGIC_MAP, budget row "pelagic", 2.0 km3) '
              'drapes the whole margin below 20 m of water: up to 57 m on '
              'the upper slope (x = 5-6 km, 0.11 m/ka), 30 m at 1 km '
              'depth and only 4-6 m on the basin floor in 500 ka, a '
              'condensed section of 8-12 m/Ma; the inner shelf gets '
              'little (the rain ramps up from 20 to 100 m of water). The '
              'ooze in the top layer rises offshore as the hemipelagic '
              'clay thins, from 10 % on the outer shelf to 40-45 % at '
              '0.9-1.2 km depth, and vanishes below the CCD (x > 9 km, '
              'deeper than 1.4 km), where only clay is laid down (the '
              'composition map shows the carbonate belt on the slope). '
              'Without [pelagic] the slope and basin get nothing.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(PELAGIC, [0.4, 0.6, 0.0]) + _time(10, 50, 0) +
        _disp(0.005) +
        _pelagic(0.03, [0, 0.2, 0.8], 0.3, [0, 1, 0], 2500, 20, 100,
                 [3], 900, 1400, 'rain from the water column'))


def _organic(prod, stagnant=0, omz=None, comment=''):
    s = (f'[organic]{"  # " + comment if comment else ""}\n'
         f'productivity = {prod:g}  # gC/m2/a, primary production\n')
    if stagnant:
        s += (f'stagnant_depth = {stagnant:g}  # m of water trapped below '
              'the sill: anoxic\n')
    if omz:
        s += (f'omz_top = {omz[0]:g}  # m, oxygen-minimum zone\n'
              f'omz_bottom = {omz[1]:g}  # m\n')
    return s


@example
def silled_basin_source_rock():
    # Shelf deepening gently to 150 m at the east edge, with an enclosed
    # basin 600 m deep behind sills 100-150 m deep; only rain reaches it
    zb = profile([0, 1.5, 4.0, 16], [20, 0, -80, -150])
    bowl = np.clip(1 - ((XK - 9.0) / 4.0) ** 2 - ((YK - 5.0) / 3.5) ** 2,
                   0, None)
    z = zb - 470 * np.sqrt(bowl) + noise(0.5, 44, 6)
    return dict(
        title='Silled basin source rock: organic-rich mud under stagnant '
              'water',
        process='hemipelagic clay and pelagic ooze rain on a shelf and '
                'into an enclosed basin; the '
                'water below its sills is stagnant and anoxic, so more of '
                'the organic carbon of the surface production (250 '
                'gC/m2/a) is buried there than on the oxic shelf',
        analog='Cariaco Basin (Venezuela) and the Black Sea (laminated '
               'organic-rich muds); Kimmeridge Clay of the North Sea',
        check='The water below the sills (more than 100 m of it in the '
              'basin) holds no oxygen (OXYGEN_MAP 0 from x = 5.3 to 13 '
              'km) all through the run, while the shelf and the open '
              'water beyond the eastern sill stay oxic (close to 1). The '
              'basin floor aggrades 16-26 m of clay and ooze in 500 ka '
              '(3-5 cm/ka) and its TOC (TOC_MAP) is 7-9 %, rising to '
              '10-17 % at the foot of the steep wall, where less mud '
              'dilutes the carbon; the wall itself stays bare rock. The '
              'oxic shelf has 1-2 % and the water outside the sill 0.7 %. '
              'The run buries 130 Mt of organic carbon; with '
              'stagnant_depth = 0 (no stagnation) the basin floor gets '
              '0.3-0.5 % TOC and the run buries 30 Mt. A few nodes reach '
              '39 % (0.25 % of the deposit holds more than 15 %). The '
              'Cariaco Basin has 2-5 % TOC under water without oxygen '
              'below 300 m, at 30-140 cm/ka and 520 gC/m2/a (Riboulleau '
              'et al. 2011): the more carbon-rich mud of this run goes '
              'with its slower deposition. The basin is made up, not a '
              'copy of Cariaco.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(PELAGIC, [0.4, 0.6, 0.0]) + _time(10, 50, 0) +
        _disp(0.005) +
        _pelagic(0.02, [0, 0.3, 0.7], 0.1, [0, 1, 0], 3000, 20, 100, [3],
                 0, 0, 'rain from the water column') +
        _organic(250, 100, comment='organic carbon (TOC)'))


def _salt(viscosity, comment=''):
    s = f'[salt]{"  # " + comment if comment else ""}\n'
    s += ('thickness = "{D}/maps/salt.grid"  # m\n'
          'roof = "{D}/maps/roof.grid"  # m of overburden at the start\n')
    return s + (f'viscosity = {viscosity:.0e}  # Pa s\n'
                'load_spread = 500  # m: the overburden spreads the load\n'
                'salt_density = 2200  # kg/m3\n'
                'overburden_density = 2300  # kg/m3\n')


@example
def salt_withdrawal_minibasins():
    # Delta shelf over a salt layer 600 m thick east of x = 6 km
    # (pinching out at x = 4 km) under 400 m of overburden, thinned to
    # about 50 m over three spots (seeds of diapirs)
    z = profile([0, 2, 5, 16], [40, 0, -15, -35]) + noise(0.3, 45, 6)
    salt = 600 * np.clip((XK - 4.0) / 2.0, 0, 1)
    roof = 400 - 350 * np.maximum.reduce([gauss(10.0, 2.0, 0.6),
                                          gauss(12.5, 7.5, 0.6),
                                          gauss(14.5, 3.5, 0.6)])
    src = [_river(5000, 400, 0.05, 0.2, 0.3)]
    return dict(
        title='Salt withdrawal minibasins: a delta sinking into salt',
        process='two rivers build a delta over a salt layer 600 m thick; '
                'the load of the delta drives the salt away from under it '
                '(withdrawal minibasins) toward three spots with a thin '
                'roof, which rise as diapirs',
        analog='northern Gulf of Mexico salt basin (Pliocene-Pleistocene '
               'minibasins); Lower Congo Basin, Angola',
        check='The salt (SALT_THICKNESS, 65.7 km3, the same at the end) '
              'flows toward the three thin-roofed spots, which rise as '
              'diapirs: 31 m in the first 50 ka and 82-90 m in 200 ka (about '
              '0.45 m/ka; TECTONICS), domes about 1.5 km wide whose crests '
              'come up from 24-32 m to 0-4 m below the sea; there the roof '
              'is stripped (SALT_ROOF 0) and the salt, up to 690 m thick, '
              'reaches the floor. Rim synclines 9-15 m deep ring them and '
              'hold the thickest deposit (12-15 m), with the older layers '
              'arched over the domes. The delta lobe (x = 5-9 km) sinks 5 m '
              'on average (up to 10 m) and keeps 4.8 m of sediment, against '
              '3.2 m without the salt, and the salt edge (x = 4.5-5 km) '
              'sinks into an 8 m trough filled with 4.5 m (1.5 m without '
              'salt). The run keeps 0.46 km3 of deposit, 0.30 km3 without '
              'the salt. The salt thins to no less than 500 m (no welds).',
        maps={'bathymetry': ('BATHYMETRY', z), 'salt': ('SALT', salt),
              'roof': ('ROOF', roof)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.4, 0.6]) + _time(5, 40, 0) +
        _disp(0.02) + _channel(src, comment='trunk river') +
        _salt(1e17, 'salt layer under the delta'))


# Backstripping: the deposits of each step taken back to the surface
# (decompacted) and replaced by water, to recover the tectonic subsidence
@example
def backstripped_shelf_margin():
    z = profile([0, 3, 12, 16], [40, 0, -30, -45]) + noise(0.3, 46, 6)
    sub = np.clip((XK - 2.0) / 12.0, 0, 1)              # basinward ramp
    src = [_river(5000, 400, 0.1, 1.0, 3.0)]
    sl = sine_sealevel(200, 5, 0, 15, 100)
    return dict(
        title='Backstripped shelf margin: tectonic subsidence recovered '
              'from the deposits',
        process='muddy delta on a margin that sinks basinward (0 to 0.2 '
                'm/ka) and sinks further under its own load (local '
                'isostasy), its muds compacting, with two 30 m sea-level '
                'cycles; after the run the deposits are backstripped',
        analog='backstripping of passive-margin wells, US Atlantic margin '
               '(COST B-2) and North Sea',
        check='The margin sinks 0 to 40 m in 200 ka (0.2 m/ka x the ramp '
              'from x = 2 to 14 km); backstripping gives it as the '
              'water-loaded subsidence, rho_m / (rho_m - rho_w) = 1.45 times '
              'more: 0 to 58 m. Over the 90 km2 under the sea all run long '
              '(x > 6 km) BACKSTRIP_SUBSIDENCE at the end is within 0.9 m '
              'RMS of that (95 % within 1.5 m; max 58.3 against 58.1 m), and '
              'within 0.4 to 1.1 m RMS at every step, the most when sea '
              'level changes fastest (the plate takes the water load a step '
              'late). In the west the river cuts its valley into the upland '
              '(0.46 km3 eroded) and the plate rises up to 38 m under it '
              '(FLEX_DEFLECTION); the deposits do not record that, and the '
              'backstrip there is up to about 48 m off. The deposit (up to '
              '28 m, 71 % mud) compacts: horizons sink by up to 1.5 m; where '
              'the sea floor only built up, the deposit of the first 100 ka '
              'was up to 0.9 m (12 %) thicker at 100 ka than now, and '
              'BACKSTRIP_THICKNESS gives its thickness then within 0.3 m.',
        maps={'bathymetry': ('BATHYMETRY', z), 'subsidence': ('TECTONICS',
                                                              sub)},
        curves={**_curves('disp_level'),
                'sealevel': (sl, 'sea level (time ka, m): two 100 ka '
                             'cycles of 30 m')},
        toml=_sed(CLASTIC, [0.0, 0.3, 0.7]) + _time(5, 40, 0, 'sealevel') +
        _disp(0.03) + _channel(src, comment='trunk river') +
        '[[tectonics]]\nfactor = -0.2  # m/ka x map: basinward '
        'subsidence\nmap = "{D}/maps/subsidence.grid"\n' +
        '[flexure]\nelastic_thickness = 0  # local (Airy) isostasy\n'
        'mantle_density = 3300  # kg/m3\n'
        'sediment_density = 1600  # young, loose deposits\nwater_density = 1030\n' +
        _compaction([0.45, 0.55, 0.75], [2000, 1000, 300]) +
        '[backstrip]  # after the run: decompaction and tectonic subsidence\n'
        'grain_density = 2650  # kg/m3, every sediment\n'
        'mantle_density = 3300  # kg/m3\nwater_density = 1030  # kg/m3\n')


# Bedrock units: layered rock of different erodibility under the land
def _bedrock_unit(base, k, fractions=None, comment=''):
    s = f'[[bedrock_unit]]{"  # " + comment if comment else ""}\n'
    s += f'base = {base}\n'
    s += f'erodibility = {k:g}  # x [stream_power] erodibility\n'
    if fractions:
        s += (f'fractions = [{", ".join(f"{v:g}" for v in fractions)}]'
              '  # what it sheds\n')
    return s


@example
def cuesta_scarp_retreat():
    # Coastal upland on east-dipping layered rock (3 % dip, steeper than
    # the land): two weak shales and two hard sandstones over the basement
    z = profile([0, 10, 12, 16], [150, 5, -5, -25]) + noise(2.0, 47, 4)
    dip = 30.0 * XK                                   # m down to the east
    bases = {'shale_top': 200 - dip, 'sand_upper': 130 - dip,
             'shale_mid': 70 - dip, 'sand_lower': -80 - dip}
    up = np.clip(1.0 - XK / 10.0, 0, 1)              # uplift in the west
    return dict(
        title='Cuesta scarp retreat: rivers cutting layered rock',
        process='a coastal upland rises in the west (0.2 m/ka at the west '
                'edge, nothing from x = 10 km) over 500 ka while rain (1 m/a '
                'of runoff) cuts it by stream power; the rock under it is '
                'four layers dipping 3 % east, two weak shales (4 x the '
                'erodibility, shedding mud) and two hard sandstones (0.15 x, '
                'shedding sand), set by [[bedrock_unit]] base maps; the '
                'layers stay fixed in the rising rock, so the rivers strip '
                'them one after the other and the scarps of the sandstones '
                'retreat down the dip',
        analog='cuestas and retreating escarpments of gently dipping '
               'layered rock, such as the Book Cliffs and the Grand '
               'Staircase of the Colorado Plateau (Utah) and the Cotswold '
               'and Chiltern escarpments of southern England',
        check='BEDROCK_UNIT_MAP shows the outcrop belts: the upper shale '
              'over most of the land at first, then the upper sandstone, the '
              'middle shale (from about 100 ka) and the lower sandstone '
              '(from about 250 ka) come out in the west as the land is cut '
              'down. The scarp at the top of the lower sandstone (the east '
              'edge of the middle shale) moves east from x = 1.8 to 4.6 km '
              'between 100 and 500 ka: it retreats down the dip. Against a '
              'run without the units (the same input with no '
              '[[bedrock_unit]]), the sandstone outcrops end steeper (mean '
              'slope 33 against 24 m/km on the upper, 68 against 54 m/km on '
              'the lower sandstone), the middle shale gentler (22 against 36 '
              'm/km), and the hard rock holds the crest at 142 m against 119 '
              'm. The debris fills the sea (the coast moves from x = 11 km '
              'to the east edge), and the shales shed mud: the fill (x = '
              '11-16 km) is 7 % gravel and 36 % mud against 33 % gravel and '
              '14 % mud without the units. Stream power lowers the land by '
              '9.2 km3; most of the debris (7.5 km3) is carried off the '
              'grid.',
        maps={'bathymetry': ('BATHYMETRY', z), 'uplift': ('TECTONICS', up),
              **{k: ('BASE', v) for k, v in bases.items()}},
        curves={'disp_level': _RANGE_DISP},
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(10, 50, 0) +
        _disp(0.04) +
        '[[tectonics]]\nfactor = 0.2  # m/ka x map: the west rises\n'
        'map = "{D}/maps/uplift.grid"\n' +
        _stream_power(100, 1.0, 1e10, comment='rivers cutting the upland') +
        _bedrock_unit('"{D}/maps/shale_top.grid"  # m, dips 3 % east', 4.0,
                      [0, 0.1, 0.9], 'upper shale: weak') +
        _bedrock_unit('"{D}/maps/sand_upper.grid"', 0.15, [0.1, 0.8, 0.1],
                      'upper sandstone: hard') +
        _bedrock_unit('"{D}/maps/shale_mid.grid"', 4.0, [0, 0.1, 0.9],
                      'middle shale: weak') +
        _bedrock_unit('"{D}/maps/sand_lower.grid"', 0.15, [0.1, 0.8, 0.1],
                      'lower sandstone: hard'))

def _factory(factor, sed_id, name, gmap=None, comment=''):
    s = (f'[[growth]]{"  # " + comment if comment else ""}\n'
         f'factor = {factor:g}  # m/ka\nsed_id = {sed_id}\n'
         f'factory = "{name}"  # preset depth and clarity curves\n')
    if gmap:
        s += f'map = "{{D}}/maps/{gmap}.grid"\n'
    return s


# Clastic grains plus three carbonate grains, one per factory
FACTORIES = [2.0, 0.25, 0.02, 1.0, 0.5, 0.01]


@example
def carbonate_factory_ramp():
    # Ramp from a low coast (x = 0) to 300 m of water at the east edge;
    # mud mounds nucleate on scattered patches of the outer ramp
    z = profile([0, 1.0, 6.0, 12.0, 16], [1, -5, -40, -150, -300]) + \
        noise(0.4, 48, 6)
    patches = np.clip((noise(1.0, 148, 3) - 0.8) * 2.0, 0, 1)
    return dict(
        title='Carbonate factory ramp: tropical shoal, cool-water ramp '
              'and mud mounds',
        process='three carbonate factories grow on a ramp from the coast to '
                '300 m of water over 100 ka at constant sea level, each a '
                '[[growth]] group with a factory preset for its depth and '
                'water-clarity curves: tropical (photozoan, 1 m/ka, light '
                'saturation in the top 20 m), cool-water (heterozoan, 0.2 '
                'm/ka, light-independent across the shelf to about 200 m) '
                'and mud mounds (microbial micrite, 0.4 m/ka below the '
                'agitated water, 20-300 m, on scattered patches given by a '
                'growth map)',
        analog='Lower Carboniferous (Mississippian) ramps of Ireland, '
               'Belgium and New Mexico: oolitic and skeletal shoals on the '
               'inner ramp, crinoidal skeletal sands on the mid ramp and '
               'Waulsortian mud mounds on the outer ramp',
        check='The factories sort themselves by depth. The tropical one '
              'fills the inner ramp to sea level and builds a flat-topped '
              'platform that progrades as its margin catches up from '
              'deeper water: the platform edge (first node deeper than '
              '5 m at y = 5 km) moves from x = 4.3 km at 20 ka to 6.5 km '
              'at 50 ka and 7.5 km at 100 ka, with the margin falling to '
              '-41 m within 1 km; its grains are 20-37 m thick at x = 4-8 '
              'km (1.74 km3). Cool-water skeletal sand peaks below it, '
              '16-19 m at 70-100 m of water (x = 7-10 km; 1.15 km3), '
              'thinning to nothing by 280 m. Mud mounds grow on their '
              'patches, up to 29 m high at 120 m of water (x = 10-11 km), '
              'more than 5 m on 24 km2 (0.42 km3), and none in the shallow '
              'water.',
        maps={'bathymetry': ('BATHYMETRY', z),
              'mound_patches': ('GROWTH', patches)},
        curves=_curves('disp_level'),
        toml=_sed(FACTORIES, [0.0, 0.3, 0.7, 0.0, 0.0, 0.0]) +
        _time(2, 50, 0) + _disp(0.02) +
        _factory(1.0, 4, 'tropical', comment='photozoan shoal grains') +
        _factory(0.2, 5, 'cool_water', comment='heterozoan skeletal sand') +
        _factory(0.4, 6, 'mud_mound', 'mound_patches',
                 comment='microbial micrite on patches'))


def _cementation(frm, to, marine, meteoric, comment=''):
    return (f'[cementation]{"  # " + comment if comment else ""}\n'
            f'from = [{", ".join(str(v) for v in frm)}]  # sediments cemented'
            f'\nto = [{", ".join(str(v) for v in to)}]  # their cemented '
            'sediment\n'
            f'marine_rate = {marine:g}  # part cemented per ka on the sea '
            'floor\n'
            'marine_depth = 1  # m below the sea floor\n'
            'marine_max_depth = 20  # m of water at most\n'
            f'meteoric_rate = {meteoric:g}  # part cemented per ka above the '
            'sea\n'
            'meteoric_depth = 10  # m below the surface\n')


@example
def cemented_platform_top():
    # The karst_cycle_platform setting: a flat-topped platform with a margin
    # at x = 10 km, exposed at every lowstand, and swell from the east
    z = profile([0, 10.0, 11.0, 16], [-4, -6, -40, -300]) + \
        noise(0.4, 49, 6)
    sl = sine_sealevel(200, 2, 0, 10, 40, trend=0.05)
    return dict(
        title='Cemented platform top: hardgrounds and meteoric cement',
        process='carbonate grows on a flat-topped platform under glacial '
                'sea-level cycles (20 m swings every 40 ka, rising 10 m in '
                '200 ka), with swell from the east and dispersion shedding '
                'the platform sand down its slope; [cementation] turns the '
                'carbonate grains (SED4) into cemented grains (SED5, given a '
                'diameter of 10 m so that they hardly move): meteoric '
                'cement at 0.05 per ka in the top 10 m while the platform '
                'is exposed, marine cement at 0.02 per ka in the top 1 m '
                'under at most 20 m of water',
        analog='Pleistocene of the Bahamas and Florida (meteoric '
               'cementation of exposed grainstones, aragonite to calcite '
               'below exposure surfaces) and the hardgrounds of shallow '
               'Persian Gulf and Bahamian platforms',
        check='CEMENT_MAP gives the thickness cemented in each step: most '
              'of it at the lowstands, when the platform top is exposed. '
              'CEMENT_FRACTION (written after the last step) gives the '
              'cemented part of the deposit of each step at the end: 80 % '
              'of the platform deposit (x < 10 km), all of it in the '
              'layers laid down between 20 and 140 ka, about half in the '
              'youngest highstand unit, which has not been exposed for '
              'long; 35 % at the margin (x = 10-11 km) and 1 % on the slope '
              '(x > 11 km), which stays under water. The cemented platform '
              'sheds less down its slope: against the same run without '
              '[cementation], the slope apron (x > 11 km) holds 0.76 '
              'against 0.93 km3 and the margin is a little steeper (3.3 '
              'against 3.0 degrees). 2.0 km3 is cemented in all (budget '
              'line "cementation turned ...").',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={**_curves('disp_level', 'carb_level'),
                'sealevel': (sl, 'sea level (time ka, level m)')},
        toml=_sed(MIXED + [1.0e4], [0.0, 0.3, 0.7, 0.0, 0.0]) +
        _time(2, 100, sl[0][1], 'sealevel') + _disp(0.2) +
        _wave(90, 1.5, 8, sed=1.0) + _growth(1.0, 4) +
        _cementation([4], [5], 0.02, 0.05,
                     'grains of SED4 become cemented SED5'))


# ---------------------------------------------------------------- writing

# Synthetic seismic and wells: the result seen as a geophysicist would
def _synthetic(vm, rho, freq, dt, comment=''):
    return ('[synthetic]' + (f'  # {comment}' if comment else '') + '\n'
            f'matrix_velocity = [{", ".join(f"{v:g}" for v in vm)}]'
            '  # m/s, per sediment\n'
            f'grain_density = [{", ".join(f"{v:g}" for v in rho)}]'
            '  # kg/m3\n'
            'fluid_velocity = 1500  # m/s, pore water and sea\n'
            'fluid_density = 1030  # kg/m3\n'
            'basement_velocity = 2400  # m/s, older shelf deposits\n'
            'basement_density = 2100  # kg/m3\n'
            f'frequency = {freq:g}  # Hz, Ricker peak\n'
            f'sample_interval = {dt:g}  # ms\n'
            'well_step = 0.1  # m\n')


@example
def synthetic_seismic_margin():
    z = profile([0, 4, 11, 13, 16], [40, 0, -10, -60, -90]) + \
        noise(0.3, 52, 6)                                # shelf edge 11 km
    sub = np.clip((XK - 4.0) / 10.0, 0, 1)              # basinward ramp
    src = [_river(5000, 600, 0.2, 3.0, 6.0)]
    sl = sine_sealevel(200, 5, -10, 30, 100)
    return dict(
        title='Synthetic seismic margin: a shelf-margin delta seen in '
              'seismic and wells',
        process='sandy-muddy delta building out over a shelf edge into '
                '90 m of water, on a margin sinking basinward (0 to 0.6 '
                'm/ka), through two '
                '60 m sea-level cycles; after the run the deposits are '
                'turned into velocity and density, a high-resolution '
                'seismic dip line and strike line (SEG-Y) and three wells '
                '(LAS)',
        analog='high-resolution seismic of the Late Quaternary '
               'shelf-margin wedges of the Gulf of Lions (Rhone shelf)',
        check='The delta bypasses the shelf (5 m at W1_shelf) and builds a '
              'wedge of up to 53 m at the shelf margin (1.2 km3, 29 % sand); '
              'where the river enters (x = 0-1 km) a sandy fan piles up to '
              'about 90 m above the plain. In seismic.png the dip line shows '
              'the sea floor, clinoforms dipping basinward and downlapping '
              'onto the basement reflection between x = 10 and 15 km, and '
              'the strike line the mounded, overlapping lobes. Rock physics: '
              'the sea-floor muds (porosity 0.69) are slower than the water '
              '(1452 m/s, as measured in high-porosity clays), the sands '
              '1740-1850 m/s; the sea-floor reflection is about +0.19 on mud '
              'and +0.37 on sand. W3_slope: 39.2 m of deposit in 51.0 ms '
              '(mean velocity 1537 m/s, mostly mud). The SEG-Y trace at each '
              'well matches the SYN log (r = 0.9999); velocity and density '
              'made again from the logged porosity and fractions agree '
              'within 0.02 % (the rounding of the log), and the trace made '
              'again from the logged impedance matches the SEG-Y trace (r = '
              '0.994 to 0.999). With the 250 Hz wavelet (about 7 m '
              'wavelength in the sediment) beds thinner than a quarter '
              'wavelength (about 1.7 m) merge into one loop.',
        maps={'bathymetry': ('BATHYMETRY', z), 'subsidence': ('TECTONICS',
                                                              sub)},
        curves={**_curves('disp_level'),
                'sealevel': (sl, 'sea level (time ka, m): two 100 ka '
                             'cycles of 60 m around -10 m')},
        toml=_sed(CLASTIC, [0.0, 0.3, 0.7]) + _time(5, 40, -10, 'sealevel') +
        _disp(0.04) + _channel(src, comment='trunk river') +
        _wave(90, 1.0, 8, 1.0, 0.5) +
        '[[tectonics]]\nfactor = -0.6  # m/ka x map: basinward '
        'subsidence\nmap = "{D}/maps/subsidence.grid"\n' +
        _compaction([0.40, 0.45, 0.70], [2000, 1500, 500]) +
        _synthetic([5500, 5500, 3500], [2650, 2650, 2700], 250, 0.25,
                   'after the run: synthetic seismic and wells') +
        '[[seismic]]  # dip line along the river axis\n'
        'file = "dip_line.sgy"\ny = 5000  # m: the row nearest to it\n'
        '[[seismic]]  # strike line across the shelf edge\n'
        'file = "strike_line.sgy"\nx = 11500\n'
        '[[well]]\nname = "W1_shelf"\nx = 7000\ny = 5000\n'
        '[[well]]\nname = "W2_shelf_edge"\nx = 11500\ny = 5000\n'
        '[[well]]\nname = "W3_slope"\nx = 14000\ny = 5000\n')


# Provenance: every sediment entry point is a named source; the result maps
# the part of the deposit that came from each
@example
def rift_provenance_fans():
    z = profile([0, 5.8, 6.3, 12, 16], [70, 45, -25, -6, 12]) + \
        noise(0.4, 53, 6)                     # footwall west, dip slope east
    trace = [[6000, 0], [6200, 5000], [6000, 10000]]
    src = [[11000, 9800, 300, 0.00004, 0.0002, 0.0003],   # axial river
           [5500, 3000, 100, 0.0001, 0.00006, 0.00002],   # footwall fans
           [5500, 7000, 100, 0.0001, 0.00006, 0.00002],
           [14500, 5000, 200, 0.0, 0.0003, 0.0003]]       # dip-slope stream
    return dict(
        title='Rift provenance fans: footwall, axial and dip-slope supply',
        process='a marine half-graben on a normal border fault fed from '
                'three sides: gravelly fans off the footwall, an axial '
                'river from the north and a small stream down the '
                'hanging-wall dip slope; the eroded footwall bedrock is a '
                'fourth source. [provenance] names the sources and the '
                'result maps the part of the deposit from each; two '
                'synthetic wells log the sources with depth',
        analog='footwall fan deltas and axial deltas of the Gulf of Corinth '
               'rift (Greece) and the Gulf of Suez rift (Egypt), where '
               'clast and heavy-mineral provenance separates footwall from '
               'axial supply',
        check='The border fault drops the hanging wall by up to 72 m and the '
              'trough fills with a wedge of up to 64 m (0.82 km3 of deposit, '
              '32 % gravel). The log gives the source of the deposit: '
              'bedrock 0.442 km3 (54 %: the footwall scarp and the dip slope '
              'eroded and reworked), footwall fans 0.225 km3 (28 %), axial '
              'river 0.099 km3 (12 %), dip-slope stream 0.045 km3 (6 %); '
              'check_examples.py finds the same parts from the PROV_ maps of '
              'each step (within 1 %) and that they sum to 1 (within 3e-7). '
              'In provenance.png the sections show the fill starting with '
              'reworked bedrock and dip-slope sand, then footwall gravel '
              'along the fault interfingering with axial sand that spreads '
              'south from the north end of the trough. The wells log the '
              'sources with depth (PROV_ curves): W1_fault, 48.5 m, mostly '
              'footwall (54 %) with axial (17 %), bedrock (17 %) and '
              'dip-slope (12 %) beds; W2_axial, 18.0 m, axial 35 %, footwall '
              '47 %. Run without [provenance] the model is the same to '
              'roundoff (channel paths, sensitive to roundoff, move a '
              'little); a [[measure]] with sources = "axial" gives 0.0994 '
              'km3, as the log.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.3, 0.4, 0.3]) + _time(2, 50, 0) +
        _disp(0.03) +
        _channel(src, comment='axial river, footwall fans, dip-slope stream') +
        _fault(1.0, trace, 'border fault', type='"normal"', dip=60,
               hw_side='1  # hanging wall east of the trace',
               hw_decay=4000, fw_decay=1500, fw_ratio=0.2,
               taper='"elliptical"') +
        '[provenance]  # names of the sources (same name: one source)\n'
        'basement = "bedrock"  # the basement and what is eroded from it\n'
        'channel = ["axial", "footwall", "footwall", "dipslope"]  # in the '
        'order of the channel sources\n' +
        _compaction([0.40, 0.45, 0.70], [2000, 1500, 500]) +
        _synthetic([5500, 5500, 3500], [2650, 2650, 2700], 120, 0.5,
                   'after the run: wells logging the sources') +
        '[[well]]  # hanging wall next to the fault\nname = "W1_fault"\n'
        'x = 6800\ny = 5000\n'
        '[[well]]  # axial delta\nname = "W2_axial"\nx = 7800\n'
        'y = 8500\n')


def _facies(name, comment='', depth=None, sediments=None, fraction=None,
            thickness=None, net=False):
    s = f'[[facies]]{"  # " + comment if comment else ""}\nname = "{name}"\n'
    if depth is not None:
        s += f'water_depth = [{depth[0]:g}, {depth[1]:g}]  # m below sea level\n'
    if sediments is not None:
        s += (f'sediments = [{", ".join(str(k) for k in sediments)}]\n'
              f'fraction = [{fraction[0]:g}, {fraction[1]:g}]  # part of the '
              'deposit made of them\n')
    if thickness is not None:
        s += (f'thickness = [{thickness[0]:g}, {thickness[1]:g}]  # m, deposit '
              'of the step\n')
    if net:
        s += 'net = true  # reservoir facies\n'
    return s


@example
def shoreface_facies_cycles():
    sl = sine_sealevel(100, 2, -5, 10, 50, phase=np.pi / 2)
    z = profile([0, 4, 16], [40, 0, -40]) + noise(0.3, 54, 6)
    sub = np.clip((XK - 2.0) / 10.0, 0, 1)              # basinward ramp
    src = [_river(5000, 600, 0.05, 0.8, 1.0)]
    toml = (_sed(CLASTIC, [0.0, 0.4, 0.6]) + _time(2, 50, sl[0][1],
                                                   'sealevel') +
            _disp(0.04) + _channel(src, comment='trunk river') +
            _wave(90, 1.0, 8, 1.0, 0.5))
    curves = {**_curves('disp_level'),
              'sealevel': (sl, 'sea level (time ka, m): two 20 m cycles')}
    return dict(
        title='Shoreface facies cycles: facies, net-to-gross and sand bodies',
        process='a wave-influenced delta on a shelf through two 20 m '
                'sea-level cycles; [[facies]] rules (grain fractions, water '
                'depth at deposition, bed thickness) class every step\'s '
                'deposit as fluvial channel, floodplain, shoreface, offshore '
                'transition, shelf sand or offshore mud; channel, shoreface '
                'and shelf sands are net. The result maps net-to-gross and '
                'the part of the net in the largest connected sand body; '
                'three synthetic wells log the facies',
        analog='regressive-transgressive shoreface cycles of the Upper '
               'Cretaceous Book Cliffs (Utah, USA) and the Late Quaternary '
               'Rhone shelf, where shoreface sands of each cycle are cut off '
               'from the next by transgressive mud',
        check='0.62 km3 of deposit, up to 15 m, as sea level falls to -15 m '
              'and rises to +5 m twice. The log gives the volume of each '
              'facies: offshore mud 0.37 km3 (60 %), shelf sand 0.10 (16 %), '
              'offshore transition 0.098 (16 %), shoreface 0.038 (6 %), '
              'fluvial channel 0.008 and floodplain 0.006 (1 % each); net '
              '0.146 km3, net-to-gross 0.24. The net forms 2692 bodies, but '
              'only 5 hold 1 % of the net or more: the largest, 0.123 km3 '
              '(84 % of the net), joins the shoreface and shelf sands over '
              'the delta front and shelf from 5 to 15 km (CONNECTED_FRACTION '
              'near 1 there); the channel sands of the river course and the '
              'coast form separate small bodies, the next 0.005 km3 or less. '
              'In facies.png net-to-gross is highest along the river course '
              'and the mouth; the section shows thin shoreface tongues at '
              '8-11 km and shelf sand beds at 10-15 km inside transition and '
              'mud; the wells log transition with thin shoreface beds (W1, '
              '14 %), transition and mud with a 0.9 m shoreface bed (W2), '
              'and mud and transition between shelf sands at the top and the '
              'base (W3, 24 % shelf sand). check_examples.py classes the '
              'deposits again from the SED maps and water depth (96 % agree: '
              'SED holds the top layer of a step), finds the net within 0.9 '
              '% of NET_THICKNESS, joins the bodies again (2572, the largest '
              '86 % of the net) and the same largest body as NET_BODY in '
              '99.4 % of the layers.',
        maps={'bathymetry': ('BATHYMETRY', z),
              'subsidence': ('TECTONICS', sub)}, curves=curves,
        toml=toml +
        '[[tectonics]]\nfactor = -0.2  # m/ka x map: basinward '
        'subsidence\nmap = "{D}/maps/subsidence.grid"\n' +
        _facies('fluvial_channel', 'above sea level, sandy', (-1000, 0),
                [1, 2], (0.6, 1), net=True) +
        _facies('floodplain', 'above sea level, the rest', (-1000, 0)) +
        _facies('shoreface', 'shallow marine sand', (0, 10), [1, 2],
                (0.5, 1), net=True) +
        _facies('offshore_transition', 'heterolithic', (0, 25), [1, 2],
                (0.2, 1)) +
        _facies('shelf_sand', 'deeper sand beds of 5 cm or more', None,
                [1, 2], (0.5, 1), (0.05, 1000), net=True) +
        _facies('offshore_mud', 'everything else') +
        _compaction([0.40, 0.45, 0.70], [2000, 1500, 500]) +
        _synthetic([5500, 5500, 3500], [2650, 2650, 2700], 120, 0.5,
                   'after the run: wells logging the facies') +
        '[[well]]  # inner wedge\nname = "W1_inner"\nx = 8000\ny = 5000\n'
        '[[well]]  # mid wedge\nname = "W2_mid"\nx = 10000\ny = 5000\n'
        '[[well]]  # outer wedge\nname = "W3_outer"\nx = 12000\ny = 5000\n')


@example
def delta_supply_ensemble():
    z = _shelf(50, depth=30.0)
    sub = np.clip((XK - 3.0) / 5.0, 0, 1)               # basinward ramp
    src = [_river(5000, 400, 0.1, 0.5, 2.0)]
    return dict(
        title='Delta supply ensemble: what moves the shoreline',
        process='a river delta on a subsiding shelf (the base run) run 40 '
                'times by an ensemble file (Morris method, 8 trajectories): '
                'sand supply, subsidence rate, sea level at the end and '
                'dispersion vary; measures: shoreline position, delta '
                'volume, sand fraction, net-to-gross at a well on the delta '
                'front and offshore mud',
        analog='Supply versus accommodation in shelf deltas (the '
               'shoreline-trajectory controls of the Holocene Rhone and Ebro '
               'deltas); sensitivity studies of forward models',
        check='members.csv holds the four values and five measures of each '
              'member, sensitivity.csv the Morris mu* (mean of the '
              'absolute elementary effects, in measure units per whole '
              'range), mu and sigma. Sea level controls the shoreline: mu* '
              '6.6 km over the 40 m range (mu negative: a fall moves it '
              'out), from 1.6-2.1 km at +20 m to 5.2-13.4 km at -20 m, '
              'where the shelf is laid bare (forced regression); then '
              'subsidence (0.86 km), sand supply (0.36 km) and dispersion '
              '(0.21 km, landward when stronger). Sand supply controls the '
              'sand fraction (mu* 0.18: 0.15-0.19 at 9.82e-06 m3/s, '
              '0.34-0.35 at 4.91e-05 m3/s; the others below 0.02) and the '
              'delta volume (0.15 km3; dispersion 0.11 km3, more erosion of '
              'the upland); sea level the offshore mud (1.7 m). '
              'Net-to-gross at the well responds most to sand supply (mu* '
              '0.34) and sea level (0.24), with sigma near mu*: the '
              'parameters interact there. 40 members, 4 at a time, take '
              'about 6 min.',
        maps={'bathymetry': ('BATHYMETRY', z), 'subsidence': ('TECTONICS',
                                                              sub)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.3, 0.7]) +
        '[time]\nstart = 0\nstep_duration = 2  # ka\nstep_count = 50  # '
        '100 ka in all\nsealevel = 0  # m\nsealevel_curve = [[0, 0], [100, '
        '0]]  # m; the ensemble changes the level at 100 ka\n' +
        _disp(0.03) + _channel(src, comment='trunk river') +
        '[[tectonics]]\nfactor = -0.2  # m/ka x map: basinward '
        'subsidence\nmap = "{D}/maps/subsidence.grid"\n',
        ensemble=ENSEMBLE_50)


ENSEMBLE_50 = """# Ensemble of {D}/run.toml: which parameter moves the shoreline?
# Run from the repository folder:
#   python -m sedarch --ensemble {D}/ensemble.toml

run = "{D}/run.toml"
output = "{D}/output/ensemble"
method = "morris"  # elementary effects
trajectories = 8  # 8 x (4 + 1) = 40 members
levels = 4
seed = 50
threads = 4

[[parameter]]
key = "channel[1].sources[1][5]"  # sand supply of the river (m3/s)
min = 0.2
max = 1.0

[[parameter]]
key = "tectonics[1].factor"  # subsidence (m/ka x map; negative: down)
min = -0.5
max = -0.05

[[parameter]]
key = "time.sealevel_curve[2][2]"  # sea level at 100 ka (m)
min = -20
max = 20

[[parameter]]
key = "dispersion[1].factor"  # m2/ka
min = 0.01
max = 0.1
scale = "log"

[[measure]]
name = "shoreline_km"  # mean distance of the shoreline from the west edge
kind = "shoreline"

[[measure]]
name = "delta_volume_km3"
kind = "volume"

[[measure]]
name = "sand_fraction"  # gravel and sand in the whole deposit
kind = "fraction"
sediments = [1, 2]

[[measure]]
name = "well_net_to_gross"  # layers with at least half gravel and sand
kind = "net_to_gross"
sediments = [1, 2]
cutoff = 0.5
x = [5000, 7000]
y = [4000, 6000]

[[measure]]
name = "offshore_mud_m"  # mean mud thickness beyond 10 km
kind = "thickness"
sediments = [3]
x = [10000, 16000]
"""


@example
def delta_calibration():
    e = dict(EX['delta_supply_ensemble']())    # the same base run
    e.update(
        title='Delta calibration: recovering supply, subsidence and sea '
              'level',
        process='a twin experiment on the base run of example 50: the run '
                'with sand supply 3.44e-05 m3/s, subsidence factor -0.3 and '
                'sea '
                'level -6 m at 100 ka (the truth, made by make_examples.py '
                '--truth) gives the observations: the sand fraction of the '
                'deposit, the shoreline, an isopach map and the map of the '
                'top surface (a seismic horizon); an ensemble file with method '
                'calibrate (Nelder-Mead simplex) starts from 1.47e-05 m3/s, '
                '-0.1 '
                'and +10 m and searches the three values that fit them best',
        analog='Calibration of stratigraphic forward models to wells and '
               'seismic horizons (inversion of supply, accommodation and '
               'sea level); twin experiments test that the values can be '
               'recovered',
        check=CHECK_51,
        ensemble=_observed(ENSEMBLE_51, OBSERVED_51))
    return e


def _observed(text, values):
    for k, v in values.items():
        text = text.replace(f'@{k}@', f'{v:g}')
    return text


# The sand supply of the truth: 0.7 in the old per-step units above, a
# long-term mean of 0.7 x 3.1e6 s / 2 ka
TRUTH_51 = ['channel[1].sources[1][5]=3.43816e-05', 'tectonics[1].factor=-0.3',
            'time.sealevel_curve[2][2]=-6']

CHECK_51 = ('members.csv holds the values, measures and misfit of each run '
            'in the order run (stage: start, reflect, expand, contract_out, '
            'contract_in, shrink), best.csv the best member. From 1.47e-05 '
            'm3/s, -0.1 and +10 m (misfit 113) the search stops after 22 '
            'iterations and 91 runs (simplex below 0.02 of each range) at '
            'sand supply 3.45e-05 m3/s, subsidence -0.301 and sea level '
            '-5.4 m (truth 3.44e-05, -0.3 and -6), misfit 0.035: the sand '
            'fraction (0.289 against 0.288) and the shoreline (4.70 against '
            '4.67 km) fit within their sigma, the maps to 0.69 m (isopach) '
            'and 0.69 m (top) RMS. The lobes of the delta move with any '
            'change of the values, so the maps do not fit exactly away from '
            'the truth; point measures (sand at one well) jump from run to '
            'run for the same reason and are not used as targets. Sand '
            'fraction pins the supply, the top surface the subsidence, the '
            'shoreline then the sea level. About 14 min with 4 runs at a '
            'time.')

# The measures of the truth run (make_examples.py --truth)
OBSERVED_51 = {'sand_fraction': 0.288422, 'shoreline_km': 4.673}

ENSEMBLE_51 = """# Calibration of {D}/run.toml to observations made by a run with known
# values (a twin experiment): can the values be found again?
# Run from the repository folder:
#   python -m sedarch --ensemble {D}/ensemble.toml

run = "{D}/run.toml"
output = "{D}/output/ensemble"
method = "calibrate"  # Nelder-Mead simplex
max_runs = 120
tolerance = 0.02  # of each range: stop when the simplex is this small
initial_step = 0.25
threads = 4

[[parameter]]
key = "channel[1].sources[1][5]"  # sand supply of the river (m3/s)
min = 0.2
max = 1.0
start = 0.3

[[parameter]]
key = "tectonics[1].factor"  # subsidence (m/ka x map; negative: down)
min = -0.5
max = -0.05
start = -0.1

[[parameter]]
key = "time.sealevel_curve[2][2]"  # sea level at 100 ka (m)
min = -20
max = 20
start = 10

[[measure]]
name = "sand_fraction"  # gravel and sand in the whole deposit
kind = "fraction"
sediments = [1, 2]

[[measure]]
name = "shoreline_km"  # mean distance of the shoreline from the west edge
kind = "shoreline"

[[measure]]
name = "isopach_rms_m"  # against the observed isopach
kind = "thickness_misfit"
map = "{D}/maps/observed_isopach.grid"

[[measure]]
name = "top_rms_m"  # against the observed top surface (a seismic horizon)
kind = "surface_misfit"
map = "{D}/maps/observed_top.grid"

[[measure]]
name = "delta_volume_km3"  # reported, not fitted
kind = "volume"

# Observations (from the truth run) and their uncertainty. The maps are
# matched to the noise of the lobes (which move with any change of the
# values): about 3 m
[[target]]
measure = "sand_fraction"
value = @sand_fraction@
sigma = 0.005

[[target]]
measure = "shoreline_km"
value = @shoreline_km@
sigma = 0.2

[[target]]
measure = "isopach_rms_m"
value = 0
sigma = 3

[[target]]
measure = "top_rms_m"
value = 0
sigma = 3
"""


# Restart: the full state written at chosen steps; a run continues from it
@example
def gulf_rift_checkpoints():
    z = profile([0, 4, 16], [60, 8, -30]) + noise(0.5, 55, 6)
    f1 = [[5000, 500], [5000, 6500]]     # western fault, south
    f2 = [[7000, 4000], [7000, 9500]]    # eastern fault, north
    src = [_river(5250, 300, 0.01, 0.03, 0.03),  # through the relay ramp
           _river(2000, 100, 0.004, 0.006, 0.002)]  # over the footwall
    common = dict(type='"normal"', dip=60, hw_side='1  # hanging wall east',
                  hw_decay=3000, fw_decay=1500, fw_ratio=0.2,
                  taper='"elliptical"')
    return dict(
        title='Gulf rift checkpoints: a long rift run written in four '
              'restartable parts',
        process='two en-echelon normal faults that hard-link half way '
                'through the run, a river through the relay ramp and a '
                'footwall stream, waves from the east, compaction, flexure '
                'of the plate under the fill and water, facies and a '
                'synthetic well; [checkpoint] writes the full state every '
                '15 steps (keep = "all"), and python -m sedarch --restart '
                'continues the run from any of them',
        analog='the linked border faults and fan deltas of the Gulf of '
               'Corinth rift (Greece), simulated as long runs that are '
               'stopped and continued',
        check='The run writes four checkpoints, result_15.ckpt to '
              'result_60.ckpt next to the result: the log names each '
              'with its size (85, 119, 153 and 187 MB: the state grows '
              'with the layers of every column). The model itself is a linked '
              'rift: the faults link at 50 ka (joined length 9.7 km) and '
              'speed up; 1.07 km3 of deposit, up to 93 m in the hanging '
              'walls, the plate bent down 0.7 to 1.5 m under it; facies: '
              'prodelta 60 %, basin mud 15 %, fan-delta front 14 % and '
              'top 7 % (net), net-to-gross 0.21, the largest sand body '
              '85 % of the net. Restarting with python -m sedarch --restart '
              'examples/55_gulf_rift_checkpoints/output/result_30.ckpt '
              'examples/55_gulf_rift_checkpoints/run.toml cuts the result '
              'back to step 30 (20.8 of 48.5 MB; check_examples.py lists '
              'each checkpoint, its step and the part of the result '
              'written up to it) and runs steps 31 to 60 again: result '
              'and well log are the same bytes as the full run, from any '
              'of the four. With --set time.step_count=70 the step-60 '
              'checkpoint continues the run to 140 ka, the same bytes as a '
              '70-step run. A restart is refused, with a message, when a '
              'parameter differs (e.g. --set flexure.elastic_thickness='
              '4000), when the result file is not the one written up to '
              'the checkpoint, when the run is shorter than the '
              'checkpoint, when the checkpoint is damaged, and when a file '
              'the run reads has changed (the initial state differs).',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.2, 0.4, 0.4]) + _time(2, 60, 0) +
        '[checkpoint]  # full state for a restart\n'
        'every = 15  # steps: after steps 15, 30, 45 and 60\n'
        'keep = "all"  # keep every checkpoint ("last": only the newest)\n' +
        '[structure]\norder = "start"  # faults move before transport\n'
        'substeps = 2\n' +
        _disp(0.03) +
        _channel(src, comment='relay river and footwall stream')
        + _wave(90, 1.0, 6, 1.0, 0.3)
        + _fault(1.0, f1, 'western fault: links to the eastern one',
                 **common, link_to=2,
                 link_threshold='50  # m of slip: links at 50 ka',
                 time_curve='[[0, 1], [50, 1], [50.5, 1.6], [200, 1.6]]'
                 '  # faster once linked')
        + _fault(1.0, f2, 'eastern fault', **common) +
        '[flexure]\nelastic_thickness = 3000  # m\n'
        'mantle_density = 3300  # kg/m3\n'
        'sediment_density = 2300  # deposits\nwater_density = 1030\n' +
        _compaction([0.40, 0.45, 0.70], [2000, 1500, 500]) +
        _facies('fan_delta_top', 'above sea level, coarse', (-1000, 0),
                [1, 2], (0.6, 1), net=True) +
        _facies('alluvial_mud', 'above sea level, the rest', (-1000, 0)) +
        _facies('fan_delta_front', 'shallow marine gravel and sand',
                (0, 15), [1, 2], (0.5, 1), net=True) +
        _facies('prodelta', 'heterolithic', (0, 40), [1, 2], (0.2, 1)) +
        _facies('basin_mud', 'everything else') +
        _synthetic([5500, 5500, 3500], [2650, 2650, 2700], 120, 0.5,
                   'after the run: a well in the relay depocentre') +
        '[[well]]  # hanging wall at the relay ramp\nname = "W1_relay"\n'
        'x = 6200\ny = 5200\n')


@example
def ria_stability_control():
    # Plateau 40 m above sea level cut by a drowned river valley (a ria):
    # steep walls, 0.8 km wide at its head (x = 3 km) and 2.4 km at its
    # mouth (x = 12 km), floor -2 to -14 m; open shelf beyond
    z = profile([0, 3.0, 12.0, 13.0, 16], [45, 42, 38, -15, -25])
    half = np.clip(0.4 + 0.8 * (XK - 3.0) / 9.0, 0.4, 1.2)
    inside = np.exp(-((YK - 5.0) / half) ** 6) * (XK > 2.6)
    z = z - inside * (z - profile([0, 3.0, 12.0, 13.0, 16],
                                  [2.0, -2.0, -14.0, -15, -25]))
    z += noise(0.5, 56, 4)
    src = [_river(5000, 200, 0.002, 0.006, 0.010, x=100)]
    return dict(
        title='Ria stability control: steep valley walls and a tide, '
              'with the increments that keep the schemes stable',
        process='a drowned river valley with steep walls fills with river '
                'sand and mud, slope dispersion, soil creep and a 6 m '
                'tide that keeps the mud moving (critical velocity 0.07 '
                'm/s); '
                '[stability] diffusion_number = 0.2 takes the increments '
                'that keep slope and wave dispersion and hillslope '
                'diffusion at a number of 0.2 (the default keeps the '
                'explicit limit 0.25; below 0.2 a pit or a peak does not '
                'turn round), and cap_factor = 15 '
                'raises the cap of tidal passes from 2000 to 30000; the '
                'log ends with a '
                'table of what every explicit scheme needed and used',
        analog='the rias of Galicia (NW Spain) and the drowned valleys of '
               'south-west England (Fal, Dart)',
        check='The run fills the ria: 77 % of the valley floor '
              'starts below sea level and 11 % is still below it after '
              '80 ka, under 11.6 m of fill on average (up to 29 m). The '
              'log ends with the stability table: slope dispersion took '
              'at most 17 increments a step and reached a diffusion '
              'number of 0.191 (limit 0.25); 0.01 % of the ties between '
              'neighbours turned the other way round by more than 1 cm in '
              'one increment, at most 0.90 m; the tides needed up to '
              '3553 passes, above their own cap of 2000 and under the '
              'raised cap of 30000; there is no warning. Delete the '
              '[stability] table and the run takes each scheme\'s own '
              'increments: dispersion 13 a step at most, the number '
              'reaches the limit 0.25 and 0.015 % of the ties turn '
              'round (at most 0.84 m), and the tides stop at 2000 '
              'passes in step 5 with mud still moving; the log warns '
              'about the tides. The valley fills a little differently '
              '(the surface differs by 0.31 m on average, up to 5 m '
              'where the river took another way). '
              'With --set '
              'stability.cap_factor=1 --set stability.on_limit=\'"stop"\' '
              'the run stops after step 5, the first step the tides need '
              'more than 2000 passes, with a message naming the scheme, '
              'the step and the cap, and python -m sedarch ends with an '
              'error (the steps written stay in the result). The numbers '
              'are those of double precision; with SEDARCH_PRECISION=32 '
              'the tides need up to 22894 passes, without the table they '
              'stop at their cap in 3 steps (the first is step 4), and '
              'the run with the cap of 2000 stops after step 4.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.5, 0.5]) + _time(2, 40, 0) +
        '[stability]  # explicit schemes: increments and caps\n'
        'diffusion_number = 0.2  # at most per increment (limit 0.25)\n'
        'cap_factor = 15  # on every cap of increments and passes\n'
        'on_limit = "warn"  # "stop": stop the run when a cap is reached\n' +
        _disp(0.05) + _channel(src, comment='river') +
        _hillslope(40, comment='soil creep on the plateau and walls') +
        _tide(6, 0.02, [1.0, 0.3, 0.07], 'semidiurnal tide; slow mud'))


# Reservoir export: the final layers as a corner-point grid, horizons as
# grids and points, the layers as a table
@example
def deltaic_reservoir_export():
    z = profile([0, 5, 16], [30, 0, -45]) + noise(0.3, 57, 6)
    sl = [[0, 0], [10, -3], [20, -8], [30, -12], [40, -9], [50, -3],
          [60, 2]]
    src = [_river(7500, 500, 0.02, 0.6, 0.5),   # sandy river, north
           _river(2500, 400, 0.0, 0.15, 0.9)]   # muddy river, south
    return dict(
        title='Deltaic reservoir export: corner-point grid, horizon grids '
              'and layer table',
        process='two rivers build a wave-influenced delta on a shelf '
                'through a 12 m fall and rise of sea level, with '
                'compaction, facies (channel and delta-front sands '
                'net) and the source of the deposit; after the run '
                'the final layers are exported as an Eclipse corner-point '
                'grid (model.grdecl: geometry, ACTNUM, PORO, grain '
                'fractions, facies, NTG, sources), the horizons as ZMAP+ '
                'and CPS-3 grids and as points, and the layers as a table',
        analog='the forced-regressive and transgressive deltaic wedges of '
               'the Late Pleistocene Rhone and Ebro shelves, built into '
               'reservoir grids for flow simulation and geomodelling',
        check='0.354 km3 of deposit, up to 11 m, mostly the shelf reworked '
              'by the waves (82 %, the rivers 10 % and 8 %); the log gives '
              'the facies (shelf mud 55 %, prodelta 30 %, delta front 9 %, '
              'floodplain 4 %, channel sand 2 %) and the net, and lists the '
              'five exported files. model.grdecl is a corner-point grid of '
              '160 x 100 x 12 cells (one per node and step, K = 1 the top): '
              'check_examples.py reads it back and finds the corner depths '
              'within 0.5 mm of the mean of the horizons around each corner, '
              'no corner with its base above its top, 68744 active cells '
              '(every layer of 1 cm or more) holding 0.3532 of the 0.3535 '
              'km3, the corner-point bulk volume 0.3535 km3, PORO within '
              '5e-5 of the Athy law of [compaction] worked out again from '
              'the grain fractions and depths (0.40 to 0.70, pore volume '
              '0.21 km3), FACIES and NETBODY as in the result in every '
              'active cell, NTG giving 0.035 km3 of net (net-to-gross 0.099) '
              'and PROV1-3 within 5e-5 of the PROV_ maps. The 13 horizons of '
              'model_zmap/ (ZMAP+), model_cps/ (CPS-3) and model.xyz, the '
              'top in model.zmap and model.cps, and the thickness and '
              'porosity of the 192000 rows of model.csv all match the result '
              'within 5e-5 m. reservoir.png shows the cells along the sandy '
              'river by porosity and by net, and the top horizon read from '
              'model.zmap. The numbers are those of double precision; with '
              'SEDARCH_PRECISION=32 they differ a little.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={**_curves('disp_level'),
                'sealevel': (sl, 'sea level (time ka, m): 12 m fall and '
                             'rise')},
        top='export = [  # after the run: reservoir and mapping formats\n'
            '  "{D}/output/model.grdecl",\n  "{D}/output/model.zmap",\n'
            '  "{D}/output/model.cps",\n  "{D}/output/model.csv",\n'
            '  "{D}/output/model.xyz",\n]\n',
        toml=_sed(CLASTIC, [0.0, 0.4, 0.6]) +
        _time(5, 12, 0, 'sealevel') + _disp(0.04) +
        _channel(src, comment='sandy north, muddy south') +
        _wave(90, 1.0, 8, 1.0, 0.5) +
        _facies('channel_sand', 'above sea level, sandy', (-1000, 0),
                [1, 2], (0.6, 1), net=True) +
        _facies('floodplain', 'above sea level, the rest', (-1000, 0)) +
        _facies('delta_front', 'shallow marine sand', (0, 12), [1, 2],
                (0.5, 1), net=True) +
        _facies('prodelta', 'heterolithic', (0, 30), [1, 2], (0.2, 1)) +
        _facies('shelf_mud', 'everything else') +
        '[provenance]  # names of the sources\n'
        'basement = "shelf"  # the older shelf and what is eroded from it\n'
        'channel = ["north", "south"]  # in the order of the channel '
        'sources\n' +
        _compaction([0.40, 0.45, 0.70], [2000, 1500, 500]))


@example
def shelf_sediment_budget():
    z = profile([0, 4, 16], [25, 0, -40]) + noise(0.3, 58, 6)
    sub = np.clip((XK - 4.0) / 8.0, 0, 1)               # basinward ramp
    sl = [[0, 0], [20, -10], [30, -15], [40, -10], [60, 0]]
    src = [_river(5000, 500, 0.03, 0.3, 0.5)]
    return dict(
        title='Shelf sediment budget: volume of each grain class by '
              'process and step',
        process='a river and waves build a shelf through a 15 m fall and '
                'rise of sea level on a basinward-subsiding margin, with '
                'compaction; [budget] measures in every step how much of '
                'each grain class every process added to or took from the '
                'layers above the basement, and writes the table to '
                'budget.csv',
        analog='sediment budgets of late Quaternary shelves through a '
               'sea-level cycle, such as the Gulf of Lions and the Adriatic '
               'shelf, where supply, shoreface erosion and compaction are '
               'weighed against each other',
        check='0.318 km3 of sediment added above the basement: the river '
              '0.262 km3 (82 %), dispersion 0.045, the waves 0.014 (both '
              'take it from the old shelf), compaction -0.002; gravel 0.002, '
              'sand 0.129, mud 0.187 km3. The log ends with this table per '
              'process and class, and the sum of the processes equals the '
              'change of the grid between start and end. budget.csv has one '
              'row per step and process: the river adds 2 to 20 million m3 a '
              'step (0.153 km3 during the fall, 0.109 in the rise; it takes '
              'gravel away in steps 7, 27 and 30), the waves 0.012 km3 '
              'during the fall and 0.0025 in the rise, compaction takes '
              'about 0.07 million m3 a step. check_examples.py checks every '
              'row (all = the sum of the classes), the run totals against '
              'the log table (within the 4 decimals) and the classes against '
              'the final layers read from the result (thickness times grain '
              'fractions): these hold 0.315 km3, 1.1 % less, as a node '
              'eroded below its last surface and filled again within one '
              'step keeps a layer that the surfaces written at the step ends '
              'do not show. budget.png shows the change of each process per '
              'step and the cumulative change of each class with sea level. '
              'The numbers are those of double precision; with '
              'SEDARCH_PRECISION=32 they differ a little.',
        maps={'bathymetry': ('BATHYMETRY', z), 'subsidence': ('TECTONICS',
                                                              sub)},
        curves={**_curves('disp_level'),
                'sealevel': (sl, 'sea level (time ka, m): 15 m fall and '
                             'rise')},
        toml=_sed(CLASTIC, [0.0, 0.4, 0.6]) +
        _time(2, 30, 0, 'sealevel') + _disp(0.03) +
        _channel(src, comment='trunk river') +
        _wave(90, 1.0, 8, 1.0, 0.5) +
        '[[tectonics]]\nfactor = -0.2  # m/ka x map: basinward '
        'subsidence\nmap = "{D}/maps/subsidence.grid"\n' +
        _compaction([0.40, 0.45, 0.70], [2000, 1500, 500]) +
        '[budget]  # per step, per process and grain class\n'
        'file = "{D}/output/budget.csv"\n')


# World placement of example 59: UTM origin of node (0, 0) and the grid
# turned 20 degrees clockwise
W59 = dict(x0=612000.0, y0=4210000.0, rot=20.0)


def to_world(mx, my, w=W59):
    """Model coordinates (m) to world coordinates (as SedArch's grid)"""
    r = np.radians(w['rot'])
    mx, my = np.asarray(mx, float), np.asarray(my, float)
    return (w['x0'] + mx * np.cos(r) + my * np.sin(r),
            w['y0'] - mx * np.sin(r) + my * np.cos(r))


F59 = {'F1': [[5200, 300], [4900, 2500], [4700, 5000], [4900, 7500],
              [5300, 9700]],                 # border fault, hanging wall E
       'F2': [[11500, 8500], [11300, 5500], [11600, 2500]],  # antithetic
       'F3': [[8200, 1500], [8000, 4500]]}   # intra-basin, from the .xyz
# Base of the soft pre-rift cover: a plane in world coordinates (depth
# below sea level positive down, as interpreted in depth)
P59 = dict(d0=-35.0, gx=0.004, gy=0.0015)    # m, and m/m east and north


def cover_base_depth(x, y, w=W59, p=P59):
    return p['d0'] + p['gx'] * (x - w['x0']) + p['gy'] * (y - w['y0'])


@example
def imported_fault_interpretation():
    z = profile([0, 4.8, 5.2, 16], [70, 45, -10, -25]) + noise(1.0, 59, 6)
    src = [_river(9800, 300, 0.01, 0.1, 0.2, x=8000)]  # axial, from N
    # Faults from a Petrel-style CSV (F1, F2) with depth column
    csv = ['Fault,X,Y,Z']
    for name in ('F1', 'F2'):
        tx, ty = to_world(*np.array(F59[name]).T)
        csv += [f'{name},{x:.2f},{y:.2f},0.00' for x, y in zip(tx, ty)]
    # F3 and a stray stick in an XYZ file with 999 separators
    tx, ty = to_world(*np.array(F59['F3']).T)
    xyz = ['# fault sticks, X Y Z; lines end with 999 999 999']
    xyz += [f'{x:.2f} {y:.2f} -120.0' for x, y in zip(tx, ty)]
    xyz += ['999.000000 999.000000 999.000000']
    sx, sy = to_world([14000, 14300], [9000, 9500])
    xyz += [f'{x:.2f} {y:.2f} -80.0' for x, y in zip(sx, sy)]
    xyz += ['999.000000 999.000000 999.000000']
    # Cover base: depths on a 250 m north-up lattice over the grid
    cx, cy = to_world([0, 15900, 0, 15900], [0, 0, 9900, 9900])
    gx = np.arange(np.floor(cx.min() / 250) * 250, cx.max() + 500, 250)
    gy = np.arange(np.floor(cy.min() / 250) * 250, cy.max() + 500, 250)
    pts = ['# base of the pre-rift cover, depth (m below sea level)',
           '# X Y DEPTH']
    for y in gy:
        for x in gx:
            pts.append(f'{x:.1f} {y:.1f} {cover_base_depth(x, y):.3f}')
    D = '{D}'
    return dict(
        title='Imported fault interpretation: a half-graben from '
              'interpreted traces and horizons',
        process='a half-graben on a grid placed in UTM coordinates and '
                'turned 20 degrees; its three normal faults are read from '
                'interpretation exports (a Petrel-style CSV of fault '
                'traces, an X Y Z file of fault sticks separated by 999 '
                'rows) and the base of the soft pre-rift cover from a '
                'depth horizon of scattered points; the footwall is cut by '
                'stream power, faster in the cover than in the rock under '
                'it, and an axial river fills the basin',
        analog='half-graben basins built from seismic interpretation, as '
               'the Viking Graben tilted fault blocks (North Sea) and the '
               'Gulf of Corinth rift',
        check='The log lists what was imported: the cover base (4712 points, '
              'resampled on the turned grid), F1 and F2 from faults.csv (5 '
              'and 3 points) and line 1 of fault_sticks.xyz (2 points; the '
              'second stick is not used). The border fault lowers its '
              'hanging wall by up to 45 m and lifts the footwall by 6 m; the '
              'half-graben fills with up to 49 m of mostly muddy deposit '
              '(0.82 km3) while stream power cuts the footwall, through the '
              'soft cover first: the cover is the rock at the top on 79 km2 '
              'at the end. check_examples.py reads the interpretation files '
              'again, places them on the grid as SedArch does (origin '
              '612000, 4210000, turned 20 degrees) and finds the uplift '
              'stepping down across each imported trace within about 40 m of it on '
              'average (at most 85 m, under one cell; 63 profiles), and the '
              'cover at the surface at the start exactly where the ground is '
              'above the base resampled from the depth points (100 % of the '
              'nodes). imported.png shows the fault motion with the traces '
              'and the rock under the deposit at the end.',
        grid='xorigin = 612000  # m (UTM) of node (0, 0)\n'
             'yorigin = 4210000\n'
             'rotation = 20  # degrees clockwise\n',
        files={'interpretation/faults.csv': '\n'.join(csv) + '\n',
               'interpretation/fault_sticks.xyz': '\n'.join(xyz) + '\n',
               'interpretation/cover_base_depth.xyz': '\n'.join(pts) + '\n'},
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.1, 0.4, 0.5]) + _time(2.5, 40, 0) +
        _disp(0.03) +
        _channel(src, comment='axial river') +
        _stream_power(60, 1.0, 1e10, comment='rivers cutting the footwall') +
        _bedrock_unit('{ file = "' + D + '/interpretation/cover_base_depth.'
                      'xyz", z_factor = -1 }  # depths: positive down', 4.0,
                      [0, 0.2, 0.8], 'soft pre-rift cover') +
        _fault(0.6, [], 'border fault', type='"normal"', dip=60,
               hw_side=1, hw_decay=4000, fw_decay=2000, fw_ratio=0.15,
               taper='"elliptical"').replace(
            'trace = [\n\n]\n', 'trace = { file = "' + D +
            '/interpretation/faults.csv", name = "F1" }\n') +
        _fault(0.25, [], 'antithetic fault', type='"normal"', dip=60,
               hw_side=1, hw_decay=2000, fw_decay=1000, fw_ratio=0.1,
               taper='"elliptical"').replace(
            'trace = [\n\n]\n', 'trace = { file = "' + D +
            '/interpretation/faults.csv", name = "F2" }\n') +
        _fault(0.15, [], 'intra-basin fault: the first line of the sticks',
               type='"normal"', dip=60, hw_side=1, hw_decay=1500,
               fw_decay=800, fw_ratio=0.1, taper='"elliptical"').replace(
            'trace = [\n\n]\n', 'trace = { file = "' + D +
            '/interpretation/fault_sticks.xyz", name = 1 }\n'))


@example
def shelf_systems_tracts():
    z = _shelf(4)
    sub = np.clip((XK - 4.0) / 8.0, 0, 1)               # basinward ramp
    sl = [[0, 0], [24, 0], [40, -2], [56, -2], [64, 0], [110, 0]]
    src = [_river(5000)]
    return dict(
        title='Shelf systems tracts: shoreline trajectory through a '
              'sea-level cycle',
        process='a mud-rich river builds a delta into a shallow bay through '
                'a stillstand, a 2 m fall, a lowstand, a rise and a second '
                'stillstand, on a slowly basinward-subsiding margin; '
                '[sequence] measures the shoreline of the whole grid in '
                'every step, names the systems tract of the step from the '
                'relative sea-level change at the shoreline and the move of '
                'the shoreline, and maps the accommodation, A/S and the '
                'tract of each layer',
        analog='the shoreline-trajectory classes (Helland-Hansen and '
               'Martinsen 1996) and systems tracts (Catuneanu 2006) of late '
               'Quaternary shelf deltas built through a sea-level cycle, '
               'such as the forced-regressive wedges and lowstand deltas '
               'of the Rhone and Po shelves',
        check='The log ends with the tracts: HST 35 steps (0.142 km3 '
              'deposited), FSST 16 (0.041), TST 4 (0.010) and no LST, and '
              'the key surfaces in the order of the cycle: BSFR at 24 ka '
              '(sea level starts to fall), SB and MRS together at 56 ka (the '
              'rise starts while the lowstand shoreline is still, so there '
              'is no lowstand tract) and MFS at 64 ka (after the flooding '
              'the shoreline first moves 71 m basinward). The shoreline '
              'advances 0.85 km in the first highstand and 2.1 km in the '
              'fall (190-320 m a step), is still during the lowstand (20-30 '
              'm landward a step, under still_move, so the FSST goes on), '
              'goes back 1.8 km in the 8 ka rise and barely moves in the '
              'last 46 ka (under 0.1 km: the delta fills the flooded bay; a '
              'still shoreline keeps the tract). sequence.csv has a row a '
              'step; check_examples.py checks that every tract follows the '
              'rules from its relative sea-level change and shoreline move '
              '(55 of 55), works out the land area of every step again from '
              'the result (the same within 0.0001 km2) and checks the '
              'SYSTEMS_TRACT maps (55 of 55); strat_analysis.py '
              '(SedArchPostPro), from the shoreline along the dip section '
              'through the river only, picks the same tract in 49 of 55 '
              'steps. Of the deposit left at the end 0.102 km3 is HST, 0.025 '
              'FSST and 0.005 TST. sequence.png shows sea level, the '
              'shoreline and its move in each step coloured by tract, and '
              'the dip section with the layers by tract. The numbers are '
              'those of double precision; with SEDARCH_PRECISION=32 the '
              'lowstand shoreline moves basinward again (an LST of 4 steps, '
              'SB at 48 ka, MRS at 56 ka, MFS at 72 ka).',
        maps={'bathymetry': ('BATHYMETRY', z), 'subsidence': ('TECTONICS',
                                                              sub)},
        curves={**_curves('disp_level'),
                'sealevel': (sl, 'sea level (time ka, m): stillstand, 2 m '
                             'fall, lowstand, rise, stillstand')},
        toml=_sed(CLASTIC, [0.0, 0.4, 0.6]) +
        _time(2, 55, 0, 'sealevel') + _disp(0.02) +
        _channel(src, comment='trunk river') +
        '[[tectonics]]\nfactor = -0.02  # m/ka x map: basinward '
        'subsidence\nmap = "{D}/maps/subsidence.grid"\n' +
        '[sequence]  # shoreline trajectory and systems tracts\n'
        'file = "{D}/output/sequence.csv"\n')


# ---- slopes and gravity flows (76-77) ----------------------------------
# 76: a ridge 1 km x 600 m at 10 m cells between channels held at base
# level (the rim) rises at 0.15 m/ka (the soil flux of Roering et al.
# 1999, Fig. 2: 0.075 mm/a x rho_r/rho_s 2) for 3 Ma; creep only, K 3.2
# m2/ka and Sc 1.25 (their calibration, Oregon Coast Range).
# 77: a mountain front (1 m/ka) shedding its load over a narrow shelf cut
# by a canyon onto a slope (0.07) and a basin floor (0.002); rain 0.5 m/a;
# the river load plunges at 1 kg/m3 (convective settling, Parsons et al.
# 2001) and runs to the foot of the slope (bypass 0.01); [slope_failure]
# with critical angles of 30, 20 and 8 degrees.


def _smooth_noise(seed, nx, ny, passes=2):
    n = np.random.default_rng(seed).normal(0.0, 1.0, (nx, ny))
    for _ in range(passes):
        n = 0.2 * (n + np.roll(n, 1, 0) + np.roll(n, -1, 0) +
                   np.roll(n, 1, 1) + np.roll(n, -1, 1))
    return n / np.abs(n).max()


ORDER = ['scree_apron', 'braided_gravel_sheet', 'sinuous_floodbelt',
         'birdsfoot_lobes', 'cuspate_wavefront', 'tidal_funnel',
         'strandplain_drift', 'ooid_ramp', 'windward_rim', 'lagoon_ring',
         'reef_versus_river', 'pinnacle_field', 'basin_floor_lobes',
         'gullied_slope', 'halfgraben_lake', 'thrustfront_wedge',
         'releasing_bend_trough', 'falling_stage_wedge', 'drowning_shoreline',
         'cyclothem_stack', 'incised_valley_fill', 'longshore_spit',
         'sheetflood_fan_delta', 'reef_gap_fans', 'compacting_mud_delta',
         'relay_ramp_rift', 'flexural_sag_delta', 'offset_fan_belt',
         'listric_rollover_delta', 'blind_thrust_fold', 'footwall_uplift_gulf',
         'fault_bend_piggyback', 'detachment_fold_growth',
         'thrust_range_foreland', 'thrust_load_foredeep',
         'orographic_range_rain', 'critical_taper_wedge',
         'trishear_folded_layers', 'thrust_stack_repeat', 'fan_delta_collapse',
         'karst_cycle_platform', 'macrotidal_estuary', 'pelagic_drape_ccd',
         'silled_basin_source_rock', 'salt_withdrawal_minibasins',
         'backstripped_shelf_margin', 'cuesta_scarp_retreat',
         'carbonate_factory_ramp', 'cemented_platform_top',
         'delta_supply_ensemble', 'delta_calibration',
         'synthetic_seismic_margin', 'rift_provenance_fans',
         'shoreface_facies_cycles', 'gulf_rift_checkpoints',
         'ria_stability_control', 'deltaic_reservoir_export',
         'shelf_sediment_budget', 'imported_fault_interpretation',
         'shelf_systems_tracts']


def folder(i, name):
    return f'{i + 1:02d}_{name}'


def build(i, name):
    e = EX[name]()
    fname = folder(i, name)
    d = os.path.join(HERE, fname)
    os.makedirs(os.path.join(d, 'maps'), exist_ok=True)
    os.makedirs(os.path.join(d, 'curves'), exist_ok=True)
    for f, (key, arr) in e['maps'].items():
        write_grid(os.path.join(d, 'maps', f + '.grid'), key, arr,
                   e.get('cellside'))
    for f, (rows, comment) in e['curves'].items():
        write_curve(os.path.join(d, 'curves', f + '.toml'), rows, comment)
    for f, text in e.get('files', {}).items():  # e.g. interpretation files
        os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
        with open(os.path.join(d, f), 'w') as out:
            out.write(text)
    D = f'examples/{fname}'
    body = e['toml'].replace('{D}', D)
    head = (f'# {e["title"]}\n# Analog: {e["analog"]}\n'
            f'# Run from the SedArch_Python_GUI_v1 folder:\n'
            f'#   python -m sedarch {D}/run.toml\n\n'
            f'title = "{e["title"]}"\n'
            f'output = "{D}/output/result.gridb"\n'
            + e.get('top', '').replace('{D}', D) + '\n' +
            f'[grid]\ncellside = {e.get("cellside", CS):g}  # m\n' +
            e.get('grid', '') + '\n'
            f'[bathymetry]\nfile = "{D}/maps/bathymetry.grid"\n\n')
    body = body.replace('\n[', '\n\n[')
    text = head + body
    if '[[channel]]' in text:
        text = _mean_rates(text)[0]
    with open(os.path.join(d, 'run.toml'), 'w') as f:
        f.write(text)
    # variants: the run with some tables left out or values changed, each
    # to output/<name>
    for v, spec in e.get('variants', {}).items():
        drop, note = spec[0], spec[1]
        swap = spec[2] if len(spec) > 2 else {}
        os.makedirs(os.path.join(d, 'variants'), exist_ok=True)
        vh = head.replace(f'{D}/run.toml',
                          f'{D}/variants/{v}.toml').replace(
            f'output = "{D}/output/result.gridb"',
            f'output = "{D}/output/{v}/result.gridb"').replace(
            f'# Analog: {e["analog"]}\n', f'# Variant: {note}\n')
        with open(os.path.join(d, 'variants', v + '.toml'), 'w') as f:
            vb = _drop_tables(body, drop)
            for old, new in swap.items():  # values changed in the variant
                assert vb.count(old) == 1, (v, old)
                vb = vb.replace(old, new)
            f.write(vh + vb)
    run = f'python -m sedarch {D}/run.toml'
    if 'ensemble' in e:
        with open(os.path.join(d, 'ensemble.toml'), 'w') as f:
            f.write(_mean_rate_ensemble(e['ensemble'].replace('{D}', D),
                                        text)[0])
        run = f'python -m sedarch --ensemble {D}/ensemble.toml'
    with open(os.path.join(d, 'NOTE.md'), 'w') as f:
        f.write(f'# {e["title"]}\n\n'
                f'**Setting.** {e["process"][0].upper()}{e["process"][1:]}.'
                f'\n\n**Nearest analog.** {e["analog"]}.\n\n'
                f'**What to check.** {e["check"]}\n\n'
                f'Run (from `SedArch_Python_GUI_v1`):\n\n'
                f'```bash\n{run}\n```\n\n'
                + (f'The members are written to `{D}/output/ensemble/` '
                   '(`members.csv`, `sensitivity.csv`). '
                   if 'ensemble' in e else
                   f'The result is written to `{D}/output/result.gridb`; '
                   'open it in the GUI viewer. ') +
                '`python examples/check_examples.py '
                f'{fname}` prints the measures to compare with the analog.\n')
    return fname


def truth(program=None):
    """Twin experiment of delta_calibration: run the truth (TRUTH_51) and
    write the observed maps (maps/observed_isopach.grid, the deposit
    thickness, and maps/observed_top.grid, the surface at the end) and
    the observed measures (put into the targets of ensemble.toml)"""
    import subprocess
    import tempfile
    from check_examples import Result
    program = program or [sys.executable, '-m', 'sedarch']
    name = 'delta_calibration'
    fname = folder(ORDER.index(name), name)
    d = os.path.join(HERE, fname)
    maps = {'observed_isopach': 'ISOPACH', 'observed_top': 'HORIZON'}
    for f, key in maps.items():                # Placeholders first
        path = os.path.join(d, 'maps', f + '.grid')
        if not os.path.exists(path):
            write_grid(path, key, np.zeros((NX, NY)))
    root = os.path.dirname(HERE)
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, 'truth.gridb')
        args = list(program) + [f'examples/{fname}/run.toml']
        for s in TRUTH_51 + [f"output='{out}'"]:
            args += ['--set', s]
        mfile = os.path.join(tmp, 'measures.toml')
        with open(mfile, 'w') as f:                # The [[measure]] tables
            f.write(ENSEMBLE_51.split('# Observations')[0].replace(
                '{D}', f'examples/{fname}'))
        args += ['--measures', mfile]
        subprocess.run(args, cwd=root, check=True, capture_output=True)
        r = Result(out)
        write_grid(os.path.join(d, 'maps', 'observed_isopach.grid'),
                   'ISOPACH', r.surf[-1] - r.surf[0])
        write_grid(os.path.join(d, 'maps', 'observed_top.grid'), 'HORIZON',
                   r.abs_top[-1])
        with open(os.path.join(tmp, 'measures.csv')) as f:
            print(f.read(), end='')


def main(argv):
    if argv[:1] == ['--truth']:
        truth(argv[1:] or None)
        return
    names = argv or ORDER
    for n in names:
        if n[:2].isdigit() and n[2:3] == '_':  # a folder name: 05_cuspate_...
            n = n[3:]
        if n not in EX:
            sys.exit(f'unknown example {n}; choose from {", ".join(ORDER)}')
        print(build(ORDER.index(n), n))


if __name__ == '__main__':
    main(sys.argv[1:])
