"""Build the example runs in examples/<name>/.

    python examples/make_examples.py            # all examples
    python examples/make_examples.py name ...   # selected examples

Each example folder gets run.toml, maps/*.grid, curves/*.toml and NOTE.md.
All examples use the same grid: 160 x 100 nodes, 100 m cells (16 x 10 km),
x west to east, y south to north. Unless stated, land is in the west and the
basin in the east. Run from the SedArch_Python_GUI_v1 folder:

    python -m sedarch examples/<name>/run.toml
"""

from __future__ import annotations

import os
import sys

import numpy as np

NX, NY, CS = 160, 100, 100.0
HERE = os.path.dirname(os.path.abspath(__file__))
X = (np.arange(NX) * CS)[:, None] * np.ones((1, NY))   # (nx, ny), m
Y = np.ones((NX, 1)) * (np.arange(NY) * CS)[None, :]
XK, YK = X / 1000.0, Y / 1000.0                          # km

CLASTIC = [2.0, 0.25, 0.02]          # gravel, sand, mud (mm)
MIXED = [2.0, 0.25, 0.02, 1.0]       # + carbonate grains grown in place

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


def write_grid(path, name, z):
    z = np.asarray(z, float)
    assert z.shape == (NX, NY), z.shape
    with open(path, 'w') as f:
        f.write(f'NX = {NX}\nNY = {NY}\nCELLSIDE = {CS:g}\n{name} =\n')
        for iy in range(NY):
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


def _channel(sources, factor=1, rework=0.1, period=None, duration=None,
             comment=''):
    s = f'[[channel]]{"  # " + comment if comment else ""}\n'
    s += f'factor = {factor:g}\nrework_factor = {rework:g}\n'
    if period is not None:
        s += f'event_period = {period:g}  # ka\n'
        s += f'event_duration = {duration:g}  # s\n'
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
    src = [[100, 2500, 150, 2e-4, 1.5e-4, 0.5e-4],
           [100, 5200, 200, 2.5e-4, 2e-4, 0.5e-4],
           [100, 7800, 150, 2e-4, 1.5e-4, 0.5e-4]]
    return dict(
        title='Scree apron: coalescing alluvial fans at a range front',
        process='ephemeral floods from three canyons, no sea',
        analog='Death Valley range-front fans (e.g. Hanaupah, Badwater), '
               'California',
        check='Fan radius 2-6 km, surface slope 1-5 % falling away from the '
              'apex, gravel at the apex fining to sand and mud at the toe, '
              'fans merging into a bajada.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.3, 0.4, 0.3]) + _time(2, 50, -500) +
        _disp(0.05) + _channel(src, rework=0.4, comment='flash floods'))


@example
def braided_gravel_sheet():
    z = profile([0, 16], [70, 6]) + noise(0.6, 2, 4)   # 0.4 % slope
    src = [[100, 3500, 500, 0.006, 0.006, 0.002],
           [100, 6500, 400, 0.005, 0.005, 0.002]]
    return dict(
        title='Braided gravel sheet: high-load rivers on a steep plain',
        process='two bedload rivers, strong lateral reworking',
        analog='Canterbury Plains (Waimakariri and Rakaia rivers), '
               'New Zealand',
        check='Channels entrenched near the apex, spreading downstream into '
              'a wide, often-switching sheet of gravel and sand (coalescing '
              'braided fans), little mud kept, slope about 0.4 %.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.2, 0.5, 0.3]) + _time(2, 50, -100) +
        _disp(0.03) + _channel(src, rework=0.8, comment='braided rivers'))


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
        _disp(0.02) + _channel(src, rework=0.05, comment='meandering river')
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
    z = _shelf(4)
    src = [_river(5000)]
    return dict(
        title="Bird's-foot lobes: river-dominated delta into calm water",
        process='one mud-rich river into a shallow bay, no waves',
        analog='Wax Lake and Atchafalaya deltas, Louisiana (shoal-water '
               'lobes of the Mississippi delta plain)',
        check='Lobate to digitate delta built into water a few m deep, '
              'distributary channels with sandy mouth bars, mud between '
              'them and offshore, shoreline advancing about 1-2 km.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.4, 0.6]) + _time(2, 50, 0) +
        _disp(0.02) + _channel(src, rework=0.05, comment='trunk river'))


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
        _disp(0.04) + _channel(src, rework=0.05, comment='trunk river') +
        _wave(90, 1.5, 8, 1.0, 0.3))


@example
def tidal_funnel():
    z = _shelf(6, 8.0)
    funnel = np.exp(-((YK - 5.0) / np.clip(0.3 + 0.35 * (XK - 2), 0.3, 9))
                    ** 2) * np.clip((XK - 2.0) / 2.0, 0, 1)
    z -= 3.0 * funnel * np.clip((9.0 - XK) / 3.0, 0, 1)   # widening estuary
    src = [_river(5000, 400, 0.001, 0.006, 0.012)]
    lvl = [[-200, 0.5], [-40, 1.0], [-15, 3.0], [-5, 12.0], [0, 15.0],
           [3, 12.0], [6, 2.0], [20, 1.0], [100, 1.5]]
    curves = _curves()
    curves['disp_level'] = (lvl, 'dispersion multiplier vs elevation: '
                            'strong in the intertidal band (tidal currents)')
    return dict(
        title='Tidal funnel: tide-influenced delta mouth',
        process='river into a funnel; strong intertidal dispersion stands '
                'for tidal currents',
        analog='Fly River delta, Gulf of Papua',
        check='Funnel-shaped mouth with elongate sand ridges parallel to '
              'flow, wide muddy intertidal flats, shoreline retreats little.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=curves,
        toml=_sed(CLASTIC, [0.0, 0.4, 0.6]) + _time(2, 50, 0) +
        _disp(0.06) + _channel(src, rework=0.3,
                               comment='river with many distributaries'))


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
        _disp(0.05) + _channel(src, rework=0.05, comment='feeder river') +
        _wave(135, 1.5, 9, 1.0, 0.3))


# 3 ------------------------------------------------------------- carbonates
@example
def ooid_ramp():
    z = profile([0, 3, 16], [4, -1, -60]) + noise(0.3, 8, 6)  # 0.45 % ramp
    return dict(
        title='Ooid ramp: carbonate ramp without a rim',
        process='carbonate growth by depth and wave energy, dispersion',
        analog='Trucial Coast ramp, Abu Dhabi (Persian Gulf)',
        check='Gentle seaward-dipping carbonate wedge, thickest in the top '
              '10 m (shoal belt), no slope break, grading to thin mud '
              'offshore.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level', 'carb_level', 'carb_energy'),
        toml=_sed(MIXED, [0.0, 0.3, 0.7, 0.0]) + _time(2, 50, 0) +
        _disp(0.05) + _wave(90, 1.0, 8) + _growth(1.5, 4, energy=True))


@example
def windward_rim():
    z = profile([0, 8.5, 9.2, 10.5, 16], [-16, -20, -14, -300, -600]) + \
        noise(0.4, 9, 6)
    sl = [[0, 0], [100, 15]]                     # slow rise: aggradation
    return dict(
        title='Windward rim: rimmed carbonate shelf with a reef margin',
        process='growth favoured by waves at the shelf edge, slow sea-level '
                'rise',
        analog='Belize barrier reef / Great Bahama Bank margin',
        check='Reef rim at the shelf break grows faster than the lagoon, a '
              'few m to tens of m of relief, steep foreslope with debris, '
              'quieter lagoon behind.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves={**_curves('disp_level', 'carb_level', 'carb_energy'),
                'sealevel': (sl, 'sea level (time ka, level m)')},
        toml=_sed(MIXED, [0.0, 0.2, 0.8, 0.0]) + _time(2, 50, 0, 'sealevel')
        + _disp(0.05) + _wave(90, 2.0, 10) + _growth(0.6, 4, energy=True))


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
        _disp(0.03) + _channel(src, rework=0.05, comment='river') +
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


@example
def basin_floor_lobes():
    z = _slope(13)
    z += valley(5.0, 30, 0.4, 2.0, 7.2, 1.0)            # feeder canyon
    src = [[2500, 5000, 1e7, 0.25, 0.25, 0.25]]
    return dict(
        title='Basin-floor lobes: sand-rich turbidite fan',
        process='turbidity currents from a shelf-edge canyon, one event per ka',
        analog='Navy Fan, California Borderland (small, sand-rich)',
        check='Canyon-mouth channel splitting into stacked lobes on the '
              'basin floor, sand in the lobes fining to mud at the fringe, '
              'fan radius several km.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.3, 0.7]) + _time(2, 50, 0) +
        _disp(0.02) + _channel(src, rework=0.1, period=1, duration=1,
                               comment='turbidity currents'))


@example
def gullied_slope():
    z = _slope(14, brk=3.0, slope=0.07)
    src = [[2000, y, 1e7, 0.15, 0.25, 0.35] for y in (2000, 4500, 7000,
                                                       9000)]
    return dict(
        title='Gullied slope: erosive slope channels and aprons',
        process='four line-sourced turbidity currents on a steep slope',
        analog='Niger Delta and US Atlantic (New Jersey) continental slopes',
        check='Several straight, slope-perpendicular gullies cut into the '
              'upper slope, coalescing aprons at the base of slope, mud '
              'drape between channels.',
        maps={'bathymetry': ('BATHYMETRY', z)},
        curves=_curves('disp_level'),
        toml=_sed(CLASTIC, [0.0, 0.3, 0.7]) + _time(2, 50, 0) +
        _disp(0.03) + _channel(src, rework=0.05, period=2, duration=1,
                               comment='slope turbidity currents'))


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
        _channel(src, rework=0.1, comment='axial river and footwall fans') +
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
        _disp(0.04) + _channel(src, rework=0.2, comment='transverse rivers') +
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
        _disp(0.03) + _channel(src, rework=0.1, comment='rivers') +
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
            _disp(0.04) + _channel(src, rework=0.08, comment='trunk river'))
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


@example
def incised_valley_fill():
    sl = [[0, 0], [20, -75], [70, -75], [100, 5]]
    z, toml, curves = _delta_run(21, sl, 0, 'sea level (time ka, m): fall, '
                                 'lowstand, rise', water=600,
                                 waves=False)
    # Steeper shelf (25 m deep at the edge) and stronger channel erosion:
    # the river cuts one valley across the exposed shelf
    z = profile([0, 4, 11, 13, 16], [40, 0, -25, -70, -90]) + \
        noise(0.3, 21, 6)
    toml = toml.replace('[[channel]]  # trunk river\nfactor = 1\n',
                        '[[channel]]  # trunk river\nfactor = 3\n')
    return dict(
        title='Incised valley fill: cut at lowstand, filled at rise',
        process='75 m fall, long lowstand, 80 m rise',
        analog='Gironde estuary incised valley, France',
        check='During the fall the river cuts a valley about 1 km wide and '
              '5-8 m deep across the exposed shelf and feeds a thick sandy '
              'lowstand wedge (up to 25-30 m) below the shelf edge; as sea '
              'level rises the valley fills with sand at the base and '
              'estuarine to marine mud above, partly filled as in the '
              'Gironde today.',
        maps={'bathymetry': ('BATHYMETRY', z)}, curves=curves, toml=toml)


# ---------------------------------------------------------------- writing

ORDER = ['scree_apron', 'braided_gravel_sheet', 'sinuous_floodbelt',
         'birdsfoot_lobes', 'cuspate_wavefront', 'tidal_funnel',
         'strandplain_drift', 'ooid_ramp', 'windward_rim', 'lagoon_ring',
         'reef_versus_river', 'pinnacle_field', 'basin_floor_lobes',
         'gullied_slope', 'halfgraben_lake', 'thrustfront_wedge',
         'releasing_bend_trough', 'falling_stage_wedge',
         'drowning_shoreline', 'cyclothem_stack', 'incised_valley_fill']


def folder(i, name):
    return f'{i + 1:02d}_{name}'


def build(i, name):
    e = EX[name]()
    fname = folder(i, name)
    d = os.path.join(HERE, fname)
    os.makedirs(os.path.join(d, 'maps'), exist_ok=True)
    os.makedirs(os.path.join(d, 'curves'), exist_ok=True)
    for f, (key, arr) in e['maps'].items():
        write_grid(os.path.join(d, 'maps', f + '.grid'), key, arr)
    for f, (rows, comment) in e['curves'].items():
        write_curve(os.path.join(d, 'curves', f + '.toml'), rows, comment)
    D = f'examples/{fname}'
    body = e['toml'].replace('{D}', D)
    head = (f'# {e["title"]}\n# Analog: {e["analog"]}\n'
            f'# Run from the SedArch_Python_GUI_v1 folder:\n'
            f'#   python -m sedarch {D}/run.toml\n\n'
            f'title = "{e["title"]}"\n'
            f'output = "{D}/output/result.gridb"\n\n'
            f'[grid]\ncellside = {CS:g}  # m\n\n'
            f'[bathymetry]\nfile = "{D}/maps/bathymetry.grid"\n\n')
    body = body.replace('\n[', '\n\n[')
    with open(os.path.join(d, 'run.toml'), 'w') as f:
        f.write(head + body)
    with open(os.path.join(d, 'NOTE.md'), 'w') as f:
        f.write(f'# {e["title"]}\n\n'
                f'**Setting.** {e["process"][0].upper()}{e["process"][1:]}.'
                f'\n\n**Nearest analog.** {e["analog"]}.\n\n'
                f'**What to check.** {e["check"]}\n\n'
                f'Run (from `SedArch_Python_GUI_v1`):\n\n'
                f'```bash\npython -m sedarch {D}/run.toml\n```\n\n'
                f'The result is written to `{D}/output/result.gridb`; open it '
                'in the GUI viewer. `python examples/check_examples.py '
                f'{fname}` prints the measures to compare with the analog.\n')
    return fname


def main(argv):
    names = argv or ORDER
    for n in names:
        if n not in EX:
            sys.exit(f'unknown example {n}; choose from {", ".join(ORDER)}')
        print(build(ORDER.index(n), n))


if __name__ == '__main__':
    main(sys.argv[1:])
