# SedArch file formats

| File | Use |
|---|---|
| `.toml` | run file (input) and curve files |
| `.grid` | maps (input) and results (output), text |
| `.gridb` | results and maps, binary (32-bit floats) |

## 1. Run file (`.toml`)

A run is described in a TOML file. Example (`examples/08_ooid_ramp/run.toml`):

```toml
title = "Ooid ramp: carbonate ramp without a rim"
output = "examples/08_ooid_ramp/output/result.gridb"  # .grid (text) or .gridb (binary)

[grid]
cellside = 100  # m

[bathymetry]
file = "examples/08_ooid_ramp/maps/bathymetry.grid"

[sediments]
diameters = [2, 0.25, 0.02, 1]  # mm
base_fractions = [0, 0.3, 0.7, 0]

[time]
start = 0
step_duration = 2  # ka
step_count = 50
sealevel = 0  # m
sealevel_curve = [[0, 0]]  # constant

[[dispersion]]
factor = 0.05  # m2/ka
level_curve = { include = "examples/08_ooid_ramp/curves/disp_level.toml" }

[[wave]]
factor = 1
sources = [  # azimuth (deg), amplitude (m), period (s)
  [90, 1, 8],
]

[[growth]]
factor = 1.5  # m/ka
sed_id = 4
level_curve = { include = "examples/08_ooid_ramp/curves/carb_level.toml" }
energy_curve = { include = "examples/08_ooid_ramp/curves/carb_energy.toml" }
```

### TOML syntax

Comments `#`; strings `"..."` (escapes `\n \t \" \\`) or `'...'`; integers and
decimals (exponent and `_` separators allowed); `true`/`false`; arrays (may span
lines, trailing comma allowed); inline tables `{ k = v, ... }`; tables `[name]`
and arrays of tables `[[name]]`. Dotted keys, dates, multi-line strings, `inf`
and `nan` are not supported. A key given twice is an error.

### Keys

| Key | Meaning |
|---|---|
| `title` | run title, written to the result |
| `output` | result file, `.grid` (text) or `.gridb` (binary); the folder is created |
| `postprocess` | shell command run after the model |
| `continue_from` | an earlier result (`.grid` or `.gridb`): the run continues from its last state. `[grid]`, `[bathymetry]` and `[sediments]` are then not allowed |
| `include` | a file name or a list of TOML files merged into this one (keys already present win); also allowed inside a table |
| `initial_tectonics` | map: uplift of the initial state (m); not with `continue_from` |
| `[grid]` `cellside`, `xorigin`, `yorigin`, `rotation` | cell size (m), world position of node (0, 0) (m), rotation (degrees clockwise) |
| `[grid]` `nx`, `ny` | grid size; needed for a `plane` bathymetry, checked against the maps otherwise |
| `[bathymetry]` `file` | a `.grid` map, or a file to import (X Y Z points, `.evg`, IRAP grid; see section 3) |
| `[bathymetry]` `z_factor` | z multiplier for an imported file (−1 for depths positive down) |
| `[bathymetry]` `values` | rows `[[z, z, ...], ...]`, south row first |
| `[bathymetry]` `plane` | `{ z0 = , slope_x = , slope_y = }`: z = z0 + slope_x·x + slope_y·y (slopes in m/m) |
| `[sediments]` `diameters` | grain diameter of each sediment type (mm) |
| `[sediments]` `base_fractions` | basement fraction of each type: a number or a `.grid` map each |
| `[time]` `start` | start time (ka, default 0) |
| `[time]` `step_duration`, `step_count` | step length (ka) and number of steps |
| `[time]` `sealevel`, `sealevel_curve` | initial sea level (m) and sea level through time (time ka, level m) |
| `[[dispersion]]` `factor`, `level_curve`, `time_curve`, `map` | diffusion coefficient (m²/ka) and its multipliers by elevation, time and position |
| `[[growth]]` `factor`, `sed_id`, `level_curve`, `time_curve`, `energy_curve`, `clarity_curve`, `map` | in-situ growth rate (m/ka) of sediment `sed_id` and its multipliers (multiplied together) |
| `[[channel]]` `factor`, `rework_factor`, `event_period`, `event_duration`, `sources`, `time_curve` | channel flow from point sources (one row per source) |
| `[[wave]]` `factor`, `sed_factor`, `sources`, `time_curve` | wave energy; `sources` rows: azimuth (degrees), amplitude (m), period (s) |
| `[[tectonics]]` `factor`, `map`, `time_curve` | vertical uplift / subsidence |
| `[[fault]]` | a kinematic fault (section 4) |

- **Process groups.** Each `[[name]]` table is one group (one channel group,
  one fault, ...); `factor` is required in each. A single group may be written
  `[name]`. A group with factor 0 is off.
- **Curves and tables** (`*_curve`, `sources`, `trace`): rows
  `[[a, b], [c, d], ...]`, or `{ include = "file.toml" }`, a TOML file holding
  one array key (`examples/*/curves/*.toml` use `curve = [...]`). Curves are
  interpolated linearly and hold their first or last value outside their range.
- **Maps** (`map`, `base_fractions` entries): a `.grid` file or
  `{ values = [[...], ...] }`. All maps must have the size of the bathymetry.
- **Paths** are relative to the current folder (the run folder), or to the run
  file's folder when the environment variable `SEDARCH_RUN_RELATIVE` is set.
- **Checks.** The run stops with `file:line` and a message on an unknown key,
  a wrong type or value name, a missing `factor`, several bathymetry sources,
  maps of the wrong size, or `.grid` header values that disagree with `[grid]`.

## 2. Maps (`.grid`)

One map per file: an optional header, then `NAME =` and NY rows of NX values,
south row first, values west to east. `!` starts a comment.

```
NX = 35
NY = 35
CELLSIDE = 100          ! optional header: NX, NY, CELLSIDE,
XORIGIN = 0             !   XORIGIN, YORIGIN, ROTATION
BATHYMETRY =
 -40.71 -40.81 ...      ! row iy = 0 (south), 35 values
 -40.30 -40.32 ...
 ...
```

- `NX`/`NY` must match the data.
- For the bathymetry map, a header value that `[grid]` does not give is taken
  from the header; a value `[grid]` does give must be equal. Other maps must
  agree with the grid.
- The name (`BATHYMETRY`, `TECTONICS`, ...) is informative: the TOML key says
  what the map is.
- A map may also be a `.gridb` file holding one grid.

The grid has nx (west–east) × ny (south–north) nodes; node (ix, iy) is at
x = ix·cellside, y = iy·cellside in model coordinates.

## 3. Surfaces

**Names.** The first surface of a result is `BATHYMETRY`; the surface at the
end of each step is `SURFACE_<time>`, time in ka:

| Time (ka) | Name |
|---|---|
| −45955 | `SURFACE_N45955` |
| 0 | `SURFACE_0` |
| +100 | `SURFACE_P100` |
| +12.5 | `SURFACE_P12p5` (`p` = decimal point) |

**Forecasting.** Time runs forward: a run from `start` ends at
`start + step_count·step_duration`, and future (positive) times are allowed.
Time curves are not extrapolated, so a forecast needs curve points for the
future (sample `bathymetry_import.toml`).

**Import.** Instead of a `.grid` map, `[bathymetry] file` can name a file in
world (e.g. UTM) coordinates:

- an IRAP classic ASCII grid (first number `-996`): the defined nodes (null
  9999900), with the IRAP rotation applied;
- otherwise X Y Z text (also EarthVision `.evg`): the first three numbers of
  each line, separated by blanks, tabs, commas or semicolons; lines starting
  with `#` or `!` and header lines are skipped; |z| ≥ 9999900 is null.

Node (ix, iy) is at x = XORIGIN + (ix·cos r + iy·sin r)·CELLSIDE,
y = YORIGIN + (−ix·sin r + iy·cos r)·CELLSIDE, r = rotation clockwise. Without
`xorigin`/`yorigin` the origin is the lowest grid corner of the data; without
`nx`/`ny` the grid covers the data. The points are resampled by linear
interpolation in their Delaunay triangulation (exact integer geometry, so the
result is the same on every platform). Nodes outside the data take the value
of the nearest point; the log gives their count.

## 4. Faults

Each `[[fault]]` table is one fault. Its vertical displacement is added to the
tectonic uplift every step, so faults combine with `[[tectonics]]` groups.

| Key | Meaning | Default |
|---|---|---|
| `factor` | slip rate on the fault plane (m/ka); 0 switches the fault off | required |
| `trace` | surface trace, rows `[x, y]` in m (model coordinates), at least 2 points | required |
| `type` | `"normal"`, `"reverse"`, `"dextral"`, `"sinistral"`, `"rake"` | normal |
| `rake` | degrees, for type `"rake"`: −90 normal, +90 reverse, 180 dextral, 0 sinistral | 0 |
| `dip` | degrees, 0 < dip < 90 | 60 normal, 45 reverse, 70 strike-slip |
| `hw_side` | 1: hanging wall right of the trace direction (first → last point), −1: left | 1 |
| `strike` | reference strike azimuth (degrees from north) for the slip direction | first → last trace point |
| `hw_decay` | e-folding distance of the hanging-wall motion (m) | 4000 |
| `fw_decay` | e-folding distance of the footwall motion (m) | `hw_decay`/2 (strike-slip: `hw_decay`) |
| `fw_ratio` | footwall / hanging-wall motion (dip-slip part); negative = no footwall motion | 0.25 |
| `taper` | along-strike taper: `"elliptical"`, `"bell"`, `"none"` | elliptical |
| `time_curve` | slip-rate multiplier through time | 1 |

- The rake gives the horizontal motion of the hanging wall relative to the
  reference strike. On each trace segment the part of it normal to the segment
  gives the vertical motion: throw = opening·tan(dip), shared between hanging
  wall 1/(1+r) and footwall r/(1+r), r = `fw_ratio`. Strike-slip gives
  subsidence at releasing bends (pull-apart) and uplift at restraining bends.
- Motion is interpolated along the trace, decays as exp(−distance/decay) away
  from it and tapers to zero at the tips.
- A run that continues an earlier result needs `TECTONICS` in that result.

Samples: `fault_normal.toml` (half-graben), `fault_thrust.toml` (thrust with
carbonate growth), `fault_pullapart.toml` (dextral fault with a releasing bend).

## 5. Results (`.grid`)

```
TITLE = "..."
SED_DIAMETERS =  20 10 5 1
CELLSIDE = 100
XORIGIN = 0
YORIGIN = 0
ROTATION = 0
                                ! blank line before each time step
TIME = 0                        ! initial state
SEALEVEL = -50
BATHYMETRY =
  <ny rows of nx values>
SED1 =
  <ny rows of nx values, 3 decimals>
SED2 = ...
[TECTONICS = ...]
[FAULT_THROW = ...]             ! models with faults

TIME = 20                       ! then once per step
SEALEVEL = ...
SURFACE_P20 = ...
SED1 = ... SEDn = ...
[WAVE_ERG_MAP, WAVE_ERGVX_MAP, WAVE_ERGVY_MAP, TECTONICS]   ! when present
[FAULT_THROW = ...]
```

- One block per time step; block k is layer k of the stratigraphy. The surface
  is the surface at the end of the step; `SEDi` is the fraction of sediment
  type i in the deposit of that step.
- Grids are written as ny rows, south row first.
- `TECTONICS` of a step is applied after the surface is written.
- `FAULT_THROW` is the vertical displacement of all faults in that step (m,
  + up), already included in `TECTONICS`.

### Binary results (`.gridb`)

The same keywords and values as the text result, each value a 32-bit float,
so nothing is rounded and the file is smaller. A `.gridb` result can be used
wherever a `.grid` result can (`continue_from`, maps, the GUI viewer).
`sedarch.io.gridb.gridb_to_text` turns it into text.

Layout, little-endian:

| Part | Contents |
|---|---|
| header | 8 bytes `SEDGRIDB`, uint32 version (1) |
| record | uint8 kind, uint16 keyword length, keyword bytes, then the data |
| kind 0 | blank line (separates time steps) |
| kind 1 | number: float32 |
| kind 2 | vector: uint32 n, n float32 |
| kind 3 | grid: uint32 nx, ny, then ny rows of nx float32 (south row first) |
| kind 4 | grids: uint8 as-column, uint32 nx, ny, nz, then nz grids |
| kind 5 | raw data: uint32 nw, then nw times (nx, ny, nz and nz grids) |
| kind 6 | curve: uint32 n, n pairs (x, y) float32 |
| kind 7 | string: uint32 length, bytes |
| kind 8 | strings: uint8 as-column, uint32 count, count times (uint32 length, bytes) |
| kind 9 | rows of numbers: uint32 lines, each (uint32 n, n float32) |
| kind 10 | text line: uint32 length, bytes |

Continuing from a `.gridb` result starts from the unrounded state, so it can
differ slightly from a run continued from the text result.
