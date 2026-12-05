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
| `continue_from` | an earlier result (`.grid` or `.gridb`): the run continues from its last state (with compaction or lateral motion of faults, its surfaces are first moved by its `HORIZON_SHIFT`, and each layer takes its composition from where it was written, by `HORIZON_DX` and `HORIZON_DY`). `[grid]`, `[bathymetry]` and `[sediments]` are then not allowed |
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
| `[time]` `start` | start time (ka, default 0); not with `continue_from` (the run starts at the end of that result) |
| `[time]` `step_duration`, `step_count` | step length (ka) and number of steps |
| `[time]` `sealevel`, `sealevel_curve` | initial sea level (m) and sea level through time (time ka, level m) |
| `[structure]` `order`, `substeps` | when tectonics and faults move the surface in a step, one table: `order = "end"` (default) after the other processes, `"start"` before them, so that sediment answers the new relief in the same step; `substeps` (default 1) splits each step into that many equal parts, each with its own move and transport (for fast faults). The step still writes one layer. Results depend on these as on `step_duration`; the total tectonic motion does not |
| `[structure]` `fold_layers`, `fold_depth_step`, `stack_thrusts` | with faults (section 4): `fold_layers = true` moves each buried layer by the fault displacement at its own depth (fault profiles that change with depth; levels `fold_depth_step` m apart, default 100); `stack_thrusts = true` (needs `lateral` thrusts) carries thrust sheets over their footwall and sums the sediment they bury in `FAULT_BURIED` |
| `[thrust_sequence]` `faults`, `rule`, `slip`, `critical_taper` | one fault of a list slips at a time (section 4): `faults` fault numbers (1, 2, ... in file order, at least 2), `rule` `"slip"` (each in turn until it has slipped `slip` m: one value or one per fault) or `"taper"` (critical-taper wedge, `critical_taper` in degrees) |
| `[[dispersion]]` `factor`, `level_curve`, `time_curve`, `map` | diffusion coefficient (m²/ka) and its multipliers by elevation, time and position |
| `[[growth]]` `factor`, `sed_id`, `level_curve`, `time_curve`, `energy_curve`, `clarity_curve`, `map` | in-situ growth rate (m/ka) of sediment `sed_id` and its multipliers (multiplied together): `level_curve` vs elevation relative to sea level (m), `energy_curve` vs wave energy, `clarity_curve` vs turbidity: the rate (m/ka) at which sediment that is not grown builds up under water in the step, smoothed over about 350 m (written as `TURBIDITY_MAP`; 0 is clear water) |
| `[[channel]]` `factor`, `rework_factor`, `event_period`, `event_duration`, `sources`, `time_curve` | channel flow from point sources (one row per source) |
| `[[wave]]` `factor`, `sed_factor`, `sources`, `time_curve` | wave energy; `sources` rows: azimuth (degrees), amplitude (m), period (s) |
| `[wave_currents]` `factor`, `sed_factor`, `max_depth` | wave-induced (longshore) currents, one table; needs `[[wave]]`. `factor`: current speed per unit of wave energy along the shore; `sed_factor`: sediment carried per unit of speed; `max_depth`: depth (m, default 10) at which the current fades to zero (it is strongest at the shoreline) |
| `[[sheet_flow]]` `factor`, `map`, `time_curve`, `sed_factor`, `plume_length` | unconfined flow from sources over the land: `map` (required) gives the sources, `factor` the water (m³/s) per unit of the map; the water runs downhill, split among the lower neighbours by slope, and carries `sed_factor` × discharge × slope × time (m³ per m³/s, unit slope and ka) of sediment, eroding below and depositing (coarsest first) above that; at the sea coarse grains fill the water next to the entry up to sea level and fine ones spread as a plume, `plume_length` (m, default 2000) being the decay length of the finest sediment (others settle faster). `sed_factor` and `plume_length` are one value for all groups |
| `[compaction]` `porosity`, `decay_length` | mechanical compaction by burial, one table, one value per sediment each: porosity at the surface (0 to below 1) and the depth (m) at which it falls to 1/e of that (φ = φ0·e^(−z/c)); a layer takes the thickness-weighted mean of its sediments. A layer keeps its solid and thins as it goes deeper, after the other processes of the step; it does not swell when erosion unloads it. Typical values for deep burial: sand 0.49 and 3700 m, shale 0.63 and 1960 m, chalk 0.70 and 1400 m; young muds near the surface are looser and compact faster (example 25: 0.75 and 300 m) |
| `[[tectonics]]` `factor`, `map`, `time_curve` | vertical uplift / subsidence |
| `[[fault]]` | a kinematic fault (section 4) |
| `[flexure]` `elastic_thickness`, `mantle_density`, `sediment_density`, `water_density`, `tectonic_density`, `youngs_modulus`, `poisson_ratio` | flexural isostasy, one table (section 4b); `elastic_thickness` Te (m) is required, 0 for local (Airy) isostasy. Defaults: 3300, 2300 and 1030 kg/m³, 0 (structural uplift is no load), 7·10¹⁰ Pa, 0.25 |
| `[stream_power]` `erodibility`, `m`, `n`, `runoff`, `transport`, `sediment_erodibility`, `plume_length`, `rain_gradient`, `wind_azimuth`, `windward_factor` | stream-power erosion of the land, one table (section 4c); `erodibility` (above 0) is required. Defaults: m 0.5, n 1, runoff 0.5 m/a, transport 10⁶, sediment_erodibility 1, plume_length 2000 m; orographic rain off (0) |
| `[hillslope]` `diffusivity`, `critical_slope` | hillslope diffusion of the land, one table (section 4d): `diffusivity` (m²/ka, required), `critical_slope` (m/m; 0 or absent: linear) |
| `[maps]` `erosion` | `erosion = true` writes `EROSION` and `EXHUMATION` with every step (section 5) |
| `[thermal]` `beta`, `rift_end`, `time_constant`, `e0` | thermal subsidence after rifting, one table (section 4b): `beta` (required) a map of the stretching factor (1 or more), `rift_end` (required) the time stretching ended (ka; before or during the run), `time_constant` (ka, default 62800), `e0` (m; default 3200, or 3200·(ρm − ρw)/ρm with `[flexure]`) |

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
future.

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
| `link_to` | number of another fault (1, 2, ... in file order) this one hard-links to | none |
| `link_threshold` | accumulated slip (m) of this fault at which it links | 0 |
| `lateral` | `true`: the sediment columns also move horizontally with the fault blocks | false |
| `lateral_decay` | e-folding distance (m) of the lateral motion away from the trace; 0: rigid blocks | 0 |
| `profile` | cross-fault profile: `"decay"`, `"inclined_shear"`, `"trishear"`, `"elastic"`, `"fault_bend"`, `"detachment_fold"` | decay |
| `detachment_depth` | inclined shear: depth (m) of the detachment the listric fault flattens into; fault bend: depth of the lower flat; detachment fold: depth of the detachment | 6000 |
| `flat_depth` | fault bend: depth (m) of the upper flat the ramp climbs onto; 0: the ramp reaches the surface | 0 |
| `fold_width` | detachment fold: half-width (m) of the fold | 2 × `detachment_depth` |
| `shear_angle` | inclined shear: angle of the antithetic shear from horizontal (degrees, up to 90 = vertical) | 60 |
| `tip_depth` | trishear, elastic: depth (m) of the upper tip; 0: the fault reaches the surface | 0 |
| `trishear_angle` | trishear: apex angle of the shear zone in front of the tip (degrees) | 60 |
| `propagation` | trishear, elastic: tip propagation / slip (P/S); the tip rises as the fault slips | 0 |
| `bottom_depth` | elastic: depth (m) of the lower edge of the fault | 10000 |

- The rake gives the horizontal motion of the hanging wall relative to the
  reference strike. On each trace segment the part of it normal to the segment
  gives the vertical motion: throw = opening·tan(dip), shared between hanging
  wall 1/(1+r) and footwall r/(1+r), r = `fw_ratio`. Strike-slip gives
  subsidence at releasing bends (pull-apart) and uplift at restraining bends.
- Motion is interpolated along the trace, decays as exp(−distance/decay) away
  from it and tapers to zero at the tips.
- Overlapping faults add up, so two en-echelon faults make a relay ramp
  between them by themselves (soft linkage).
- Hard linkage: once a fault with `link_to` has slipped `link_threshold` m,
  its trace is joined to that of the other fault: where the two overlap along
  strike, a breaching segment runs across the relay ramp from the tip of one
  to the tip of the other. The joined fault keeps the keys of the linking
  fault (slip rate, time curve, taper over the joined length, ...) and the
  other fault stops. The hanging walls must be on the same side, and neither
  trace may lie wholly inside the other along strike. The log gives the time
  of the link. A longer fault usually slips faster: raise `time_curve` after
  the link (example 26). The accumulated slip is not carried over by
  `continue_from`.
- A run that continues an earlier result needs `TECTONICS` in that result.
- Lateral motion (`lateral = true`): the horizontal motion of the rake
  (heave, opening·slip, and the strike-slip part) moves the sediment
  columns, half of it with the hanging wall and half the other way with the
  footwall, tapered like the vertical motion and decaying with
  `lateral_decay`. Each column carries the motion it has not made yet and
  moves by whole cells once that reaches them, keeping its elevation (the
  vertical motion is then added where it arrives). Where columns converge
  (thrusts, motion decaying away from the fault) a node keeps the column
  arriving closest to it and the others are lost (the hanging wall is not
  stacked over the footwall); a node no column reaches keeps a copy of its
  own (the gap opened by heave at the fault is filled by the stretched
  column there; columns are copied in over the grid edge where a block
  moves in). A column never crosses a lateral fault. Motion below half a
  cell over the run moves nothing: with 100 m cells, a normal fault at 1
  m/ka and 60° dip opens only 50 m in 100 ka. The log budget shows the
  volume moved; the result gets `HORIZON_SHIFT`, `HORIZON_DX` and
  `HORIZON_DY` (section 5). The motion not yet made is not carried over by
  `continue_from`.
- Profiles (`profile`) shape the vertical motion across the fault; all use
  the throw, taper and slip of the decay profile:
  - `"decay"`: hanging wall and footwall motion decay as
    exp(−distance/decay).
  - `"inclined_shear"`: a listric fault, dip `dip` at the surface,
    flattening exponentially into a detachment at `detachment_depth`
    (depth(x) = D (1 − exp(−x tan(dip)/D))); the hanging wall collapses by
    simple shear along lines at `shear_angle`, so its subsidence at a
    point is the throw times the fault slope (relative to the surface dip)
    where the shear line through it meets the fault: largest at the fault,
    fading over about D/tan(dip) (a rollover). With `shear_angle` 90 it is
    the decay profile with `hw_decay` = D/tan(dip). The footwall keeps the
    decay profile.
  - `"trishear"`: a fault whose upper tip lies at `tip_depth`, with a
    triangular zone of distributed shear (apex `trishear_angle`, centred on
    the fault) above the tip (linear velocity field); the ground over the
    zone folds (fault-propagation fold) instead of breaking. Outside the
    zone the hanging wall moves rigidly (with the hanging-wall decay) and
    the footwall keeps the decay profile. The trace is where the fault
    would reach the surface; the tip lies `tip_depth`/tan(dip) from it on
    the hanging-wall side.
  - `"elastic"`: the surface displacement of a rectangular dislocation in
    an elastic half-space (Okada 1985, Poisson's ratio 0.25), the fault
    running from `tip_depth` to `bottom_depth` along the trace; with a
    taper the trace is cut into 40 patches, each with the slip of its
    middle. Gives footwall uplift and hanging-wall subsidence from one
    formula; `hw_decay`, `fw_decay` and `fw_ratio` are not used, and the
    lateral motion (with `lateral`) is the elastic one too.
  - `"fault_bend"`: a flat–ramp–flat thrust: the sheet slides along a
    lower flat at `detachment_depth`, up a ramp of dip `dip` and onto an
    upper flat at `flat_depth` (0: the ramp reaches the surface). Ground
    over the ramp rises by sin(dip) per m of slip: on the hanging-wall side
    between the surface ends of the two axial surfaces, at
    `flat_depth`·k and `detachment_depth`·k from the trace, with
    k = cot(dip) + tan(dip/2); elsewhere it does not move vertically. With
    `lateral` the sheet moves 1 m per m of slip on the flats and cos(dip)
    over the ramp, so the uplifted ground is carried off the ramp toward
    the foreland (a flat-crested anticline with a back limb and a forelimb
    that moves forward); with `flat_depth` > 0 the footwall side of the
    trace is part of the moving sheet too.
  - `"detachment_fold"`: a fold over a detachment at `detachment_depth`
    with no fault reaching it: the crest (the trace) rises by
    detachment_depth / `fold_width` per m of shortening (conservation of
    area), falling off as a cosine to nothing at `fold_width` on either
    side. With `lateral` the limbs move toward the crest by half the
    shortening each.
  - `propagation` (trishear, elastic; blind faults): the tip rises by
    P/S × slip × sin(dip) as the fault slips, until it reaches the
    surface. The tip depth is not carried over by `continue_from`.
  - The vertical motion is the same for all layers of a column (a fold
    shows in the growth strata deposited over it), unless
    `[structure] fold_layers = true`: then the faults whose profile
    changes with depth (inclined shear, trishear, fault bend, detachment
    fold) move each buried layer by their displacement at its depth. At
    depth d the fault is the same with its tip, flat and detachment d
    shallower and its trace d/tan(dip) toward the hanging wall (the trace
    of a detachment fold stays); below the detachment nothing moves.
    Displacements are computed every `fold_depth_step` m (default 100) and
    interpolated. Each layer thickens or thins by the difference of the
    displacement at its top and base, and the horizons (`HORIZON_SHIFT`)
    move by the displacement at their depth less that of the surface, so
    the older beds, nearer a blind tip, fold more tightly than the growth
    strata above them.
- Thrust sequence (`[thrust_sequence]`): of the faults listed, one at a
  time slips (the others rest, whatever their `time_curve`; the faults not
  listed slip as usual). With `rule = "slip"` each slips `slip` m in the
  order listed, then the next takes over (the last one goes on); list them
  hinterland to foreland for a forward-breaking sequence, foreland to
  hinterland for break-back, and a fault again later in the list to make
  it slip out of sequence. With `rule = "taper"` the faults are listed
  hinterland to foreland and the wedge grows by its critical taper: the
  crest of a thrust is where its uplift per m of slip is at least half the
  largest, its height the mean surface there. When the slope from the
  highest crest to the crest of the next thrust ahead reaches
  `critical_taper` (degrees), that thrust starts; when the slope from the
  highest crest to the front falls below it (the wedge is eroded or
  subcritical), the thrust behind the front with the lowest crest slips out
  of sequence and thickens the wedge; else the front thrust slips. The log
  reports each change. Not carried over by `continue_from`.
- Thrust stacking (`[structure] stack_thrusts = true`, with `lateral`
  thrusts): a fault with a reverse rake carries its hanging wall over the
  footwall instead of stopping the columns at the trace. The columns that
  cross the trace keep moving with the sheet, so the sheet covers its
  footwall by its heave; each footwall column it covers is buried: its
  sediment thickness (above the basement) is added to `FAULT_BURIED` at
  its node, the repeated section under the sheet. A thrust that does not
  slip is crossed by the columns another fault moves, burying nothing.

Examples: `15_halfgraben_lake` (normal fault), `16_thrustfront_wedge` (thrust
with tectonics), `17_releasing_bend_trough` (dextral fault with a releasing
bend), `26_relay_ramp_rift` (two overlapping faults that link, structure at
the start of each step in two sub-steps), `28_offset_fan_belt` (dextral
fault moving the columns as rigid blocks), `29_listric_rollover_delta`
(inclined shear), `30_blind_thrust_fold` (trishear with tip propagation),
`31_footwall_uplift_gulf` (elastic dislocation), `32_fault_bend_piggyback`
(fault bend with the sheet moving), `33_detachment_fold_growth` (detachment
fold), `34_thrust_range_foreland` (fault bend eroded by stream power),
`35_thrust_load_foredeep` (fault bend loading a flexed plate),
`37_critical_taper_wedge` (thrust sequence by critical taper),
`38_trishear_folded_layers` (folding of buried layers),
`39_thrust_stack_repeat` (thrust sequence by slip and thrust stacking).

## 4b. Flexure and thermal subsidence

Both lower (or raise) the surface through `TECTONICS`, like `[[tectonics]]`,
at the end of each step after the faults; they are regional subsidence, the
sediment does not see them until the next step.

- **Flexure.** A thin elastic plate over a fluid mantle carries the change of
  load since the start of the run, q = g (ρs Δh + ρw ΔD + ρt ΔT): Δh is the
  net deposit (the surface less the initial one, so erosion unloads), ΔD the
  change of water depth below the sea level of the step and ΔT the
  structural uplift (tectonics and faults, without the flexure and thermal
  subsidence) with ρt = `tectonic_density` (default 0: no load). With
  `tectonic_density` (about 2600 kg/m³) thrust sheets and folds load the
  plate, which bends down under and in front of them (a flexural foreland
  basin, with a small bulge beyond), and the subsidence of normal faults
  unloads it. Its deflection w
  (positive down) solves D ∇⁴w + ρm g w = q with D = E Te³ / (12 (1 − ν²)).
  The flexural parameter α = (4D / (ρm g))^¼ (Te 1 km: about 5 km; 5 km:
  about 18 km; 20 km: about 50 km) sets how far a load is spread; Te = 0
  gives local (Airy) isostasy, w = q / (ρm g). The load beyond the grid does
  not change. The plate is solved on its own grid: the model grid with a
  margin of 4α on each side, cells of at least α/16 and at most 160 nodes a
  side (coarser for a stiff plate under a large model), factorised once.
  The water load uses the depth at the end of the step before, so a basin
  that deepens fills with water over a few steps (each step adds ρw/ρm of
  the one before). The log gives D, α and the plate.
- **Thermal subsidence** (uniform stretching): after rifting with stretching
  factor β ended at t0, S(t) = E0 r(β) (1 − exp(−(t − t0) / τ)), with
  r(β) = (β/π) sin(π/β). E0 = 3200 m is the subsidence of a water-filled
  basin; with `[flexure]` the default is that of the bare plate,
  3200 (ρm − ρw)/ρm, since the plate then adds the water and sediment loads
  (with the flexure densities). The rate is at most E0/τ, about 0.035 m/ka
  with flexure: over a run of 100 ka it gives metres, not tens of metres.
- A run with either needs no `[[tectonics]]`; the results write `TECTONICS`
  (minus the sum of the two, plus any other tectonics) and the cumulative
  `FLEX_DEFLECTION` and `THERMAL_SUBS` (m, positive down) of each step.
  `continue_from` carries both on: the flexure of the new run is that of
  the load change since its start, added to the deflection of the result
  (the plate is linear); `rift_end` is an absolute time.

Examples: `27_flexural_sag_delta` (Te 1 km, β 1.2 to 2.2, 2 Myr after
rifting), `35_thrust_load_foredeep` (Te 500 m, a thrust sheet as the load).

## 4c. Stream power

`[stream_power]` erodes the land by rivers that every land node feeds:
rain (`runoff`, m/a) runs off each node above sea level, so the discharge Q
(m³/s) of a node grows with its drainage area. The water runs along the
steepest path; depressions are filled to their spill level for the routing
(the water runs on through lakes, where the load settles), and it drains to
the sea (over the grid edges only if the grid has no sea). Each node is
lowered by the detachment-limited incision E = `erodibility` · Q^m · S^n
(m/ka; S slope), times `sediment_erodibility` where deposits lie on the
basement, solved implicitly down the flow paths (stable for long steps: a
node is not cut below its receiver), and at most to the transport capacity
`transport` · Q · S · time (m³, time in ka) of its load. The eroded basement
gives the basement fractions. Above its capacity the flow deposits,
coarsest first; at the sea the coarse grains fill the water next to the
entry and the fines spread as a plume (`plume_length`), as in sheet flow.
The step is cut into increments of at most 1 m of erosion or deposition.

Dispersion smooths the valleys away if it is strong on land: the examples
give it a small multiplier above sea level. Run after sheet flow in each
step; the log lists the parameters and the budget the volume brought to the
sea and carried over the grid edges (including the plume).

Orographic rain: the runoff of a land node is multiplied by
(1 + `rain_gradient` · h / 1000) · (1 + `windward_factor` · S), each factor
0 at least, h its height above sea level (m) and S the slope of the ground
along the direction the wind blows to (wind from `wind_azimuth`, degrees
clockwise from north): rain grows by `rain_gradient` per km of height,
slopes facing the wind get more and slopes in their lee less.

Examples: `34_thrust_range_foreland` (a range rising over a thrust ramp,
cut into valleys, its debris building fans and the coast),
`35_thrust_load_foredeep`, `36_orographic_range_rain` (wind from the east:
the windward front is cut faster), `37_critical_taper_wedge`.

## 4d. Hillslope diffusion

`[hillslope]` moves the ground of the land down the slopes by soil creep
and slope wash, apart from the rivers (`[stream_power]`) and from the
dispersion, which also acts under water and is usually kept small on land.
Between a land node and each lower neighbour (four neighbours) the flux per
m of width is q = `diffusivity` · S (m²/ka), or, with `critical_slope` Sc,
q = `diffusivity` · S / (1 − (S/Sc)²): the flux grows fast as the slope
nears Sc (the ratio is held below 0.95), so slopes hardly steepen beyond
it. Ground leaves land nodes only; nodes under the sea receive it and keep
it. The step is split so that the explicit scheme is stable. The ground
taken carries the composition of the eroded layers (the basement supplies
its fractions) and is laid down where it arrives; nothing crosses the grid
edges. It runs before stream power in each step (its row in the surface
budget is `hillslope`). Typical diffusivities are 1 to 50 m²/ka.

Examples: `36_orographic_range_rain`, `37_critical_taper_wedge`.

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
[FAULT_BURIED = ...]            ! with stack_thrusts (0)
[FLEX_DEFLECTION, THERMAL_SUBS] ! with flexure, thermal subsidence (0)
[EROSION, EXHUMATION]           ! with [maps] erosion = true (0)

TIME = 20                       ! then once per step
SEALEVEL = ...
SURFACE_P20 = ...
SED1 = ... SEDn = ...
[WAVE_ERG_MAP, WAVE_ERGVX_MAP, WAVE_ERGVY_MAP]               ! with waves
[WAVE_CUR_VX_MAP, WAVE_CUR_VY_MAP]                          ! with wave currents (m/s)
[SFLOW_DISCHARGE_MAP, SFLOW_DEPTH_MAP]                      ! with sheet flow (m3/s, m)
[TURBIDITY_MAP]                                             ! with a clarity_curve (m/ka)
[TECTONICS]                                                 ! when present
[FAULT_THROW = ...]
[FLEX_DEFLECTION = ...]         ! with flexure (m, + down, since the first run)
[THERMAL_SUBS = ...]            ! with thermal subsidence (m, + down)
[FAULT_BURIED = ...]            ! with stack_thrusts (m)
[EROSION, EXHUMATION]           ! with [maps] erosion = true (m)
[HORIZON_SHIFT = ...]           ! with compaction, lateral motion or fold_layers, last step only
[HORIZON_DX, HORIZON_DY]        ! with lateral motion of faults (m), last step only
```

- One block per time step; block k is layer k of the stratigraphy. The surface
  is the surface at the end of the step; `SEDi` is the fraction of sediment
  type i in the deposit of that step.
- Grids are written as ny rows, south row first.
- Surfaces are written without the tectonics: a surface lies at its values
  plus the `TECTONICS` of its step, whatever the `[structure]` order.
- `FAULT_THROW` is the vertical displacement of all faults in that step (m,
  + up; summed over its sub-steps), already included in `TECTONICS`.
- `FLEX_DEFLECTION` and `THERMAL_SUBS` are the cumulative flexural
  deflection and thermal subsidence (m, positive down) at the end of the
  step, already included in `TECTONICS` (section 4b).
- `FAULT_BURIED` (with `stack_thrusts`): the sediment thickness (m) of the
  footwall columns buried under thrust sheets since the start of the run,
  at the node where each was covered (section 4).
- `EROSION` and `EXHUMATION` (with `[maps] erosion = true`): the thickness
  (m) the transport processes took off the surface in the step (where they
  lowered it; their net change, so a node eroded and refilled in one step
  counts the net only) and its sum since the start of the run (the
  exhumation: rock and sediment removed). Both move with the columns under
  lateral motion of faults.
- `FAULT_BURIED`, `EROSION` and `EXHUMATION` count from the start of the
  run: `continue_from` does not carry them on.
- With `fold_layers` `HORIZON_SHIFT` also holds how far each horizon moved
  apart from the surface as the faults folded it (section 4).
- `HORIZON_SHIFT` (with compaction; grids, one per time step, written once
  after the last step): how far (m) each surface of the result sank, from
  when it was written to the end of the run, as the sediment below it
  compacted. A horizon at the end of the run lies at its surface plus the
  later `TECTONICS` less its `HORIZON_SHIFT`, then cut by the later
  surfaces. Where erosion cut a surface, its shift stops growing (the later
  surfaces mark the horizon there).
  With lateral motion of faults it is also written, as the surface written
  less the horizon that lies at the node at the end of the run (moved
  there with the columns; either sign), so the same rule gives the
  horizons.
- `HORIZON_DX`, `HORIZON_DY` (with lateral motion of faults; written with
  `HORIZON_SHIFT`): how far (m, x east, y north) the deposit of each step
  that lies at a node at the end of the run has moved since it was
  written. Its composition is the `SED<i>` of its step at the node it was
  written at, (ix, iy) less the offset in cells. `continue_from`, the
  example scripts and the GUI Check tab apply it.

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
