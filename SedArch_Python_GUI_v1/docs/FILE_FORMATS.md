# SedArch file formats

| File | Use |
|---|---|
| `.toml` | run file (input) and curve files |
| `.grid` | maps (input) and results (output), text |
| `.gridb` | results and maps, binary (32-bit floats) |
| `.pvd`, `.vts`, `.nc` | exported results for ParaView and NetCDF readers (section 6) |
| `.grdecl`, `.zmap`, `.cps`, `.csv`, `.xyz` | exported final layers and horizons for reservoir and mapping programs (section 6) |
| `ensemble.toml`, `.csv` | ensemble file (input; a `.toml` file) and the measures, sensitivity and calibration of an ensemble (output, section 7) |

## 1. Run file (`.toml`)

A run is described in a TOML file. Example (`examples/08_ooid_ramp/run.toml`,
shortened):

```toml
title = "Ooid ramp: carbonate ramp without a rim"
output = "examples/08_ooid_ramp/output/result.gridb"  # .grid (text) or .gridb (binary)

[grid]
cellside = 100  # m

[bathymetry]
file = "examples/08_ooid_ramp/maps/bathymetry.grid"

[sediments]  # ooids, skeletal sand
diameters = [0.35, 0.5]  # mm
base_fractions = [0, 1]

[time]
start = 0
step_duration = 0.1  # ka
step_count = 71  # 7.1 ka in all
sealevel = 0  # m
sealevel_curve = { include = "examples/08_ooid_ramp/curves/sealevel.toml" }

[wave_fronts]
transport = "average"

[[wave]]  # 0.125 m high, 7.23 % of the time
factor = 1
sed_factor = 0.0723
sources = [[90, 0.0625, 3.5]]  # azimuth (deg), amplitude (m), period (s)

# ... one [[wave]] for each of the other five heights

[[growth]]  # ooids
factor = 1  # m/ka, ASSUMED
sed_id = 1
level_curve = { include = "examples/08_ooid_ramp/curves/ooid_level.toml" }

[[growth]]  # skeletal sand
factor = 0.2  # m/ka, ASSUMED
sed_id = 2
level_curve = { include = "examples/08_ooid_ramp/curves/skeletal_level.toml" }
```

### TOML syntax

Comments `#`; strings `"..."` (escapes `\n \t \" \\`) or `'...'`; integers and
decimals (exponent and `_` separators allowed); `true`/`false`; arrays (may span
lines, trailing comma allowed); inline tables `{ k = v, ... }`; tables `[name]`
and arrays of tables `[[name]]`, also with dotted names (`[a.b]`, `[[a.b]]`:
table `b` inside table `a`). Dotted keys, dates, multi-line strings, `inf`
and `nan` are not supported. A key given twice is an error.

### Keys

| Key | Meaning |
|---|---|
| `title` | run title, written to the result |
| `output` | result file, `.grid` (text) or `.gridb` (binary); the folder is created |
| `postprocess` | shell command run after the model (after the export) |
| `export` | a file name or a list: after the run the result is exported to each (`.pvd`, `.vts`, `.nc`, `.grdecl`, `.zmap`, `.cps`, `.csv` or `.xyz`; section 6). Needs `output` |
| `export_every` | with a `.pvd` export, write every n-th time step (default 1; the last step is always written) |
| `continue_from` | an earlier result (`.grid` or `.gridb`): the run continues from its last state (with compaction or lateral motion of faults, its surfaces are first moved by its `HORIZON_SHIFT`, and each layer takes its composition from where it was written, by `HORIZON_DX` and `HORIZON_DY`). `[grid]`, `[bathymetry]` and `[sediments]` are then not allowed, except for the key `mixing_depth` of `[sediments]` |
| `include` | a file name or a list of TOML files merged into this one (keys already present win); also allowed inside a table |
| `initial_tectonics` | map: uplift of the initial state (m); not with `continue_from` |
| `[grid]` `cellside`, `xorigin`, `yorigin`, `rotation` | cell size (m), world position of node (0, 0) (m), rotation (degrees clockwise) |
| `[grid]` `nx`, `ny` | grid size; needed for a `plane` bathymetry, checked against the maps otherwise |
| `[bathymetry]` `file` | a `.grid` map, or a file to import (X Y Z points, `.evg`, IRAP grid; see section 3) |
| `[bathymetry]` `z_factor` | z multiplier for an imported file (−1 for depths positive down) |
| `[bathymetry]` `values` | rows `[[z, z, ...], ...]`, south row first |
| `[bathymetry]` `plane` | `{ z0 = , slope_x = , slope_y = }`: z = z0 + slope_x·x + slope_y·y (slopes in m/m) |
| `[sediments]` `diameters` | grain diameter of each sediment type (mm); at least one per sediment, further values are not used. Required, unless the run continues from an earlier result (`continue_from`): without it the run stops with the file, line and key |
| `[sediments]` `base_fractions` | basement fraction of each type: a number or a `.grid` map each, as many as `diameters`; where they are all 0 the sediments have equal parts. Required, unless the run continues from an earlier result |
| `[sediments]` `mixing_depth` | thickness (m, at least 0.001, default 0.1; both ASSUMED) of the mixing layer at the top of the bed, from which sheet flow, floods and wave drift take their sediment (section 4z3), of the layer that wave currents move sand from (section 4z5b), and of the layer that slope dispersion moves (section 4z4); for the waves of `transport = "average"` it is the depth mixed by burrowing animals (Boudreau 1998: 9.8 ± 4.5 cm; section 4z5) |
| `[sediments]` `roughness` | optional, one value (m, above 0) per sediment: the roughness k_s of the bed where this sediment is the median grain, for the friction of the waves of `transport = "average"` (section 4z5); default 2.5 × the diameter (Soulsby 1997). Reef framework: 0.16 m (measured on a reef flat, Lowe et al. 2005) |
| `[sediments]` `loose_basement`, `rock_wear` | how bare basement is worn (section 4z5). `loose_basement` (default false): waves of `transport = "average"` wear bare rock at most at E = k V² (Zenkovitch 1967, Trenhaile and Layzell 1980), V the largest orbital velocity at the bed (of the wave groups with `sed_factor` above 0), and slope dispersion does not wear it; worn rock becomes sediment with the fractions of the basement. `true`: bare rock is worn as fast as loose grains of its fractions would move (the rule before the wear rate), for waves and slope dispersion. `rock_wear` (m/ka per (m/s)², 0 or more; default 0.0693: 0.06 mm/a at 1 m depth under breaking waves, Vale of Glamorgan, ASSUMED): k; not with `loose_basement = true`. The longshore currents (`[wave_currents]`) keep the loose rule |
| `[sediments]` `mobility_exponent`, `mobility` | how easily slope dispersion moves each size (section 4z4): (1 mm / diameter) to the power `mobility_exponent` (0 to 2, default 0.3, ASSUMED), or `mobility`, one value (0 or more) per sediment, instead. Give one of the two. They act on every process that has no grain-size physics of its own: slope dispersion, sheet flow, stream power, wave currents, wave drift and coastal floods (one law for all, stage 7). Waves go by the settling speed of each size (section 4z5) and rivers by their own transport laws (section 4z6); tides go by the critical velocity of each sediment (`[tide] critical_velocity`). So `mobility` 0 does not keep a size from being moved by waves, `[[channel]]` rivers and turbidity currents, tides, hillslope diffusion or slope failure. Sheet flow and tides settle grains by the law of Ferguson and Church (2004), waves by that of Soulsby (1997). These two and `mixing_depth` are the keys of `[sediments]` allowed with `continue_from` |
| `[time]` `start` | start time (ka, default 0); not with `continue_from` (the run starts at the end of that result) |
| `[time]` `step_duration`, `step_count` | step length (ka, above 0) and number of steps (a whole number, 1 or more). Any other value stops the run with the file, line and key. The time of the end of step n is start + n·step_duration, worked out anew each step in double precision (no sum of steps) |
| `[time]` `substeps` | sub-steps of each step (a whole number, 1 or more; default 1): every process runs once in each sub-step, in the order of the manual, with the sea level the exact mean of the curve over the sub-step; compaction, the layer and its maps come once a step. More sub-steps make the error of the step smaller (`--check-step` measures it), at the cost of time. With one sub-step, tectonics and faults move once a step, after compaction (with `order = "end"`); with more they move in each sub-step, so a difference between one and several also holds this change of order. The step still writes one layer. `[structure] substeps` is the same setting; give one of the two, or both with the same value |
| `[time]` `sealevel`, `sealevel_curve` | initial sea level (m) and sea level through time (time ka, level m). The initial sea level is the one recorded in the starting layer (with `continue_from`: the last layer of that result, written again); without it, the curve at the start. A process uses in each (sub-)step the mean of the curve over it, from the area under its straight pieces (a peak inside a step counts); the layer records the level at the end of the step. With `sealevel` and no curve, the sea stays at `sealevel` |
| `[testing]` `no_balance` | for timing only (`true`/`false`, default `false`): the balance passes after each process are left out, so eqs. 1 and 6 are not checked (validation/loop_benchmarks.py, test 16). The results are the same; the run is not checked |
| `[structure]` `order`, `substeps` | when tectonics and faults move the surface in a step, one table: `order = "end"` (default) after the other processes, `"start"` before them, so that sediment answers the new relief in the same step; `substeps` (default 1) splits each step into that many equal parts, each with its own move and transport (for fast faults); it is the same setting as `[time] substeps`, and two different values are an error. The step still writes one layer. Results depend on these as on `step_duration`; the total tectonic motion does not |
| `[structure]` `fold_layers`, `fold_depth_step`, `stack_thrusts` | with faults (section 4): `fold_layers = true` moves each buried layer by the fault displacement at its own depth (fault profiles that change with depth; levels `fold_depth_step` m apart, default 100); `stack_thrusts = true` (needs `lateral` thrusts) carries thrust sheets over their footwall and sums the sediment they bury in `FAULT_BURIED` |
| `[thrust_sequence]` `faults`, `rule`, `slip`, `critical_taper` | one fault of a list slips at a time (section 4): `faults` fault numbers (1, 2, ... in file order, at least 2), `rule` `"slip"` (each in turn until it has slipped `slip` m: one value or one per fault) or `"taper"` (critical-taper wedge, `critical_taper` in degrees) |
| `[[dispersion]]` `diffusivity`, `mobility`, `level_curve`, `time_curve`, `map`, `wave_base`, `wave_erosion_rate`, `shoreface_length`, `factor` | `diffusivity` (m²/ka, required; 0 or more) of a size with mobility 1, which is 1 mm sand unless mobilities are given, and its multipliers (0 or more) by elevation above sea level, time and position (section 4z4). `mobility`: one value per sediment for this group, instead of those of `[sediments]`; 0: the group does not move that size. `factor` is the old key: `diffusivity` = 10000 × `factor`; a group has one of the two. `wave_base` (m below sea level; default 0, none) adds a wave base, applied after the diffusion of each step: <br>• sea floor shallower than the base is eroded down to it, by at most `wave_erosion_rate` (m/ka; default 0, no cap) × the step; <br>• nothing is laid above the base; the load goes down the steepest path over the sea floor and is laid where there is room below the base (or in the first hollow), never on land. <br>The base is reached `shoreface_length` (m, default 0: at the shoreline) from the shoreline, with depth growing as distance^(2/3). The largest values of all groups are used. Case: `case_studies/gulf_of_lions_500ka` |
| `[[growth]]` `factor`, `sed_id`, `level_curve`, `surface_light`, `saturating_light`, `light_extinction`, `time_curve`, `energy_curve`, `bed_speed_curve`, `bed_speed_slope`, `clarity_curve`, `map`, `factory`, `mud_mixing`, `clarity_distance` | in-situ growth rate (m/ka) of sediment `sed_id` and its multipliers (multiplied together): `level_curve` vs elevation relative to sea level (m), or instead the light law of Bosscher and Schlager (1992), G = `factor` tanh((I0/Ik) e^(−k w)) at water depth w, from `surface_light` I0 and `saturating_light` Ik (µE/m²/s, both or neither, only their ratio counts) and `light_extinction` k (1/m), all above 0 and not with `level_curve`; `energy_curve` vs wave energy, `bed_speed_curve` vs the largest speed of the waves at the bed (m/s; needs `[[wave]]`), not applied where the bed is steeper than `bed_speed_slope` (degrees, above 0 and below 90; not given: applied everywhere; section 4m), `clarity_curve` vs turbidity: the rate (m/ka) at which sediment that is not grown builds up under water in the step, spread over the length L = √(D h / w_s) in each wet cell (h water depth, w_s the settling speed of the finest sediment, Soulsby 1997; D = `mud_mixing`, m²/s, default 0.3, ASSUMED), or over `clarity_distance` (m) when given (0: not spread); `mud_mixing` and `clarity_distance` are one value for the run: groups that give one must give the same value, and the two are not given together (written as `TURBIDITY_MAP`; 0 is clear water); `factory` (`"tropical"`, `"cool_water"` or `"mud_mound"`) a carbonate factory preset that gives `level_curve` (tropical: the light law) and `clarity_curve` where they are not given (section 4m). A group without `level_curve`, light keys, factory or rules grows at its rate at any height (a supply). The light law and the factories give no growth above sea level; a `level_curve` is used as given (a value above 0 above sea level lets the group build up there). Growth is solved exactly over the step (section 4m). A `factor`, `map` or curve value below 0 is an error |
| `[[channel]]` `factor`, `sources`, `time_curve`, `flood_share`, `mud_with_sand`, `avulsion_depths`, `mouth_bar_widths`, `bank_migration`, `old_bank_speed`, `event_period`, `event_duration`, `drag`, `spreading_angle`, `source_width`, `source_thickness`, `mud_critical_stress`, `mud_erosion_rate` | rivers, lakes and deltas from point sources (one row per source; section 4z6); with `event_period` and `event_duration` turbidity currents (section 4z7) |
| `[[wave]]` `factor`, `sed_factor`, `sources`, `time_curve` | waves and the sediment they move (section 4z5). `sources` rows: azimuth the waves come from (degrees), amplitude (m), period (s); 2 × amplitude is the (significant) wave height in deep water. `factor` (0 or more): multiplies the height; `sed_factor` (0 or more; default 1): multiplies the sediment moved by this group; 0: none (such a group also wears no bare rock); 1: the published rates. `time_curve` (by time, ka): multiplies the wave height |
| `[wave_currents]` `transport_coefficient`, `drag`, `mixing`, `breaker_index`, `west_inflow`, `east_inflow`, `south_inflow`, `north_inflow`, `<edge>_inflow_curve` | the longshore current and sand drift of waves that break at an angle, one table; needs `[[wave]]`; all keys optional (section 4z5b). `transport_coefficient` (0 or more, default 0.39): k of the drift formula, significant breaking height; `drag` (> 0, default 0.01): bottom friction coefficient of the current; `mixing` (above 0 and below 0.4, default 0.2, ASSUMED): lateral mixing across the surf zone; `breaker_index` (> 0, default 0.78): breaking height over depth; `<edge>_inflow`: the sand that comes in over an open edge, `"none"` (default), a supply in m³/s of each sediment, or `"continues"`. The keys `factor`, `sed_factor` and `max_depth` of earlier versions are refused |
| `[[sheet_flow]]` `factor`, `map`, `time_curve`, `sed_factor`, `plume_length` | unconfined flow from sources over the land: `map` (required) gives the sources, `factor` the water (m³/s) per unit of the map; the water runs downhill, split among the lower neighbours by slope, and carries `sed_factor` × discharge × slope × time (m³ per m³/s, unit slope and ka) of sediment, eroding below and depositing (coarsest first) above that; at the sea coarse grains fill the water next to the entry up to sea level and fine ones spread as a plume, `plume_length` (m, default 2000) being the decay length of the finest sediment (others settle faster). Fines too fill the water only up to sea level: what would stand above it goes to the nearest cells with room (within 30 cells), and what finds none leaves the model and is logged (stream power and inland floods the same). The flow takes rock of any `erodibility` of a bedrock unit |
| `[compaction]` `porosity`, `decay_length` | mechanical compaction by burial, one table, one value per sediment each: porosity at the surface (0 to below 1) and the depth (m) at which it falls to 1/e of that (φ = φ0·e^(−z/c)); a layer takes the thickness-weighted mean of its sediments. A layer keeps its solid and thins as it goes deeper, after the other processes of the step; it does not swell when erosion unloads it. Typical values for deep burial: sand 0.49 and 3700 m, shale 0.63 and 1960 m, chalk 0.70 and 1400 m; young muds near the surface are looser and compact faster (example 25: 0.75 and 300 m) |
| `[backstrip]` `grain_density`, `mantle_density`, `water_density` | backstripping after the last step, one table (section 4k; needs `[compaction]`): `grain_density` (kg/m3, one value or one per sediment, default 2650), `mantle_density` (default 3300), `water_density` (default 1030) |
| `[synthetic]` `matrix_velocity`, `grain_density`, `porosity`, `decay_length`, `fluid_velocity`, `fluid_density`, `basement_velocity`, `basement_density`, `replacement_velocity`, `datum`, `frequency`, `sample_interval`, `length`, `well_step` | synthetic seismic and wells after the last step, one table (section 4n): `matrix_velocity` (m/s, one value or one per sediment; required), `grain_density` (kg/m3, default 2650), `porosity` and `decay_length` (per sediment; default those of `[compaction]`, required without it; no `decay_length`: constant porosity), `fluid_velocity` 1500 m/s and `fluid_density` 1030 kg/m3 (pore water and sea), `basement_velocity` 4500 m/s and `basement_density` 2600 kg/m3, `replacement_velocity` 2000 m/s (above sea level), `datum` (elevation of time zero, m; default the highest of the final surface and sea level), `frequency` (Ricker peak, Hz, default 30), `sample_interval` (ms, default 2, at most 65), `length` (ms; 0, the default: to the deepest basement plus the wavelet), `well_step` (m, default 0.5) |
| `[[seismic]]` `file`, `x`, `y`, `every` | a synthetic seismic line or volume, one table each (needs `[synthetic]`): `file` (`.sgy` or `.segy`, in the folder of the result; required), `x`, `y` (m from the grid origin: a number for the nearest node line, `[min, max]`; absent: the whole grid), `every` (every n-th node, default 1) |
| `[[well]]` `name`, `x`, `y`, `file` | a synthetic well log at the node nearest to `x`, `y` (m from the grid origin; required), one table each (needs `[synthetic]`): `name` (required), `file` (`.las`, in the folder of the result; default `<name>.las`) |
| `[provenance]` `basement`, `channel`, `growth`, `pelagic`, `bedrock_unit`, `edge_inflow` | provenance tracking, one table (section 4o): the names of the sources (letters, digits and `_`, at most 24; the same name in two places is one source). `basement` (default `"basement"`) the basement, the initial deposits and what is eroded from them; `channel` one name, or one per channel source (all `[[channel]]` groups, in file order; default `channel1`, `channel2`, ...); `growth` one name, or one per `[[growth]]` group (default `"growth"`); `pelagic` (default `"pelagic"`) the pelagic and hemipelagic rain; `bedrock_unit` one name, or one per `[[bedrock_unit]]` (default the `basement` name; a unit with its own name needs its own `fractions`); `edge_inflow` (default `"edge_inflow"`) the supply over the edges of `[wave_currents]`. Not with `continue_from` |
| `[[facies]]` `name`, `water_depth`, `sediments`, `fraction`, `thickness`, `net` | facies classification, one table per class, in order (section 4p): `name` (required; no spaces, commas or slashes), `water_depth` `[min, max]` (m below sea level at the end of the step; negative above it), `sediments` and `fraction` `[min, max]` (part of the deposit made of those grain classes, 1 = SED1, ...; given together), `thickness` `[min, max]` (m, the deposit of the step), `net = true` (a net, reservoir facies; default false). A rule not given always holds; the first class whose rules hold is taken |
| `[[tectonics]]` `factor`, `map`, `time_curve` | vertical uplift / subsidence: `factor` (m/ka) × `map` × `time_curve`; over a step the exact integral of the time curve (taken linear between its points) is used, so the uplift does not depend on the step length |
| `[[fault]]` | a kinematic fault (section 4) |
| `[flexure]` `elastic_thickness`, `mantle_density`, `sediment_density`, `water_density`, `tectonic_density`, `youngs_modulus`, `poisson_ratio`, | flexural isostasy, one table (section 4b); `elastic_thickness` Te (m, a number or a map) is required; Te 0 is local (Airy) isostasy. Defaults: 3300, 2300 and 1030 kg/m³, 0 (structural uplift is no load), 7·10¹⁰ Pa, 0.25 |
| `[stream_power]` `erodibility`, `m`, `n`, `runoff`, `transport`, `sediment_erodibility`, `plume_length`, `rain_gradient`, `wind_azimuth`, `windward_factor` | stream-power erosion of the land, one table (section 4c); `erodibility` (above 0) is required. Defaults: m 0.5, n 1, runoff 0.5 m/a, transport 10⁶, sediment_erodibility 1, plume_length 2000 m; orographic rain off (0) |
| `[[bedrock_unit]]` `base`, `erodibility`, `fractions` | a unit of the rock under the deposits, one table per unit (section 4l): `base` (m, a number or a map; required) its base in the frame of the rock, `erodibility` (0 or more; required) the factor on the `[stream_power]` erodibility where it crops out, `fractions` (one per sediment, default the `[sediments]` `base_fractions`) what it sheds when eroded |
| `[hillslope]` `diffusivity`, `critical_slope` | hillslope diffusion of the land, one table (section 4d): `diffusivity` (m²/ka, required), `critical_slope` (m/m; 0 or absent: linear) |
| `[slope_failure]` `critical_angle`, `runout_angle`, `fine_diameter`, `turbidite_angle`, `bedrock`, `submarine_only`, `failure_depth` | slope failure, one table (section 4e): `critical_angle` (degrees, one per sediment, required), `runout_angle` (degrees, default 2), `fine_diameter` (mm; finer grains run on as turbidity currents; 0, the default: none), `turbidite_angle` (degrees, default 0.5), `bedrock` (the basement may fail too; default false), `submarine_only` (default false), `failure_depth` (m of the column whose composition sets the critical angle; 0, the default: the top layer) |
| `[tide]` `range`, `factor`, `critical_velocity`, `period`, `open_depth`, `excursion`, `time_curve` | tides, one table (section 4g): `range` (tidal range, m; required, 0: off), `factor` (erosion rate scale, m/ka, required), `critical_velocity` (m/s, one per sediment, required), `period` (h, default 12.42), `open_depth` (the sea starts at the grid edges deeper than this below the mean sea level, m, default 10), `excursion` (longest tidal excursion, m; default 0: that of the current, without a limit), `time_curve` (factor of the range vs time) |
| `[pelagic]` `rate`, `composition`, `hemipelagic`, `hemipelagic_composition`, `shore_length`, `min_depth`, `full_depth`, `carbonate`, `lysocline`, `ccd`, `time_curve` | pelagic and hemipelagic rain, one table (section 4h): `rate` (pelagic rain, m/ka) and/or `hemipelagic` (rain at the shore, m/ka), one of them required; `composition` (parts of each sediment in the pelagic rain, required), `hemipelagic_composition` (default: `composition`), `shore_length` (m, default 20000), `min_depth` (m, default 0), `full_depth` (m, default 100), `carbonate` (sediments that dissolve, 1 = SED1), `lysocline` (m; 0, the default: `ccd`), `ccd` (m; 0, the default: no dissolution), `time_curve` (factor of the rates vs time) |
| `[organic]` `productivity`, `productivity_map`, `burial_max`, `burial_rate`, `anoxic_efficiency`, `omz_top`, `omz_bottom`, `stagnant_depth`, `dry_density`, `time_curve` | organic matter (TOC), one table (section 4i): `productivity` (primary production, gC/m2/a, required), `productivity_map` (factor of it, a map: `map("file.grid", "NAME")`), `burial_max` (oxic burial at fast deposition, default 0.6), `burial_rate` (cm/ka of half `burial_max`, default 30), `anoxic_efficiency` (burial without oxygen, default 0.3), `omz_top`, `omz_bottom` (oxygen-minimum zone, m of water; 0, the default: none), `stagnant_depth` (m of water below the sill that hold no oxygen; 0, the default: no stagnation), `dry_density` (kg/m3, default 1600), `time_curve` (factor of the productivity vs time) |
| `[salt]` `thickness`, `roof`, `viscosity`, `load_spread`, `salt_density`, `overburden_density`, `water_density` | salt flow, one table (section 4j): `thickness` (salt thickness, m, a number or a map; required), `roof` (overburden on the salt at the start, m, a number or a map; default 0), `viscosity` (Pa s, default 1e19), `load_spread` (m over which the overburden smooths the head, default 500), `salt_density` (kg/m3, default 2200), `overburden_density` (default 2300), `water_density` (default 1030) |
| `[karst]` `rate`, `soluble`, `cover`, `time_curve` | subaerial exposure and karst, one table (section 4f): `rate` (m of soluble sediment dissolved per ka above the sea, required), `soluble` (the sediments that dissolve, 1 = SED1, required), `cover` (m of insoluble sediment that seals the surface, default 1), `time_curve` (factor of the rate vs time, for the climate) |
| `[cementation]` `from`, `to`, `marine_rate`, `marine_depth`, `marine_max_depth`, `meteoric_rate`, `meteoric_depth`, `time_curve` | early cementation, one table (section 4m): `from` (sediments cemented, 1 = SED1) and `to` (the cemented sediment of each, required), `marine_rate` and `meteoric_rate` (part of the grains cemented per ka, 1/ka; one of them required), `marine_depth` (m below the sea floor, default 1), `marine_max_depth` (m of water at most, default 30), `meteoric_depth` (m below the surface, default 10), `time_curve` (factor of both rates vs time) |
| `[checkpoint]` `every`, `times`, `keep` | checkpoints for a restart, one table (section 4q): `every` (a whole number of steps, 1 or more: after steps n, 2n, ...) and/or `times` (ka: after the step that ends within half a step of each); `keep` `"last"` (default: a new checkpoint removes the one this run wrote before) or `"all"`. One of `every`, `times` is required |
| `[stability]` `diffusion_number`, `cap_factor`, `on_limit` | increments of the explicit schemes, one table (section 4r): `diffusion_number` (largest diffusion number, above 0: of a sub-step of slope dispersion, default 1, and, if at most 0.25, of an increment of hillslope diffusion, which otherwise uses its own count), `cap_factor` (factor on every cap of increments and passes, 1 to 1000, default 1), `on_limit` `"warn"` (default) or `"stop"` (stop the run when a cap cut a call short) |
| `[budget]` `file` | grain-class budget, one table (section 4s): `file` (required) the CSV written in every step, one row per process, of the change of each grain class above the basement; the log ends with the totals |
| `[sequence]` | shoreline trajectory and systems tracts (section 4t): `file` (optional) a CSV written in every step; `still_move` (m, default half a cell side) a shoreline move below which the shoreline counts as still; maps `ACCOMMODATION`, `A_TO_S` and `SYSTEMS_TRACT` in every step and a table at the end of the log |
| `[maps]` `erosion` | `erosion = true` writes `EROSION` and `EXHUMATION` with every step (section 5) |
| `[thermal]` `beta`, `rift_end`, `time_constant`, `e0` | thermal subsidence after rifting, one table (section 4b): `beta` (required) a map of the stretching factor (1 or more), `rift_end` (required) the time stretching ended (ka; before or during the run), `time_constant` (ka, default 62800), `e0` (m; default 3200, or 3200·(ρm − ρw)/ρm with `[flexure]`) |

- **Process groups.** Each `[[name]]` table is one group (one channel group,
  one fault, ...); `factor` is required in each. A single group may be written
  `[name]`. A group with factor 0 is off.
- **Curves and tables** (`*_curve`, `sources`, `trace`): rows
  `[[a, b], [c, d], ...]`, or `{ include = "file.toml" }`, a TOML file holding
  one array key (`examples/*/curves/*.toml` use `curve = [...]`). Curves are
  interpolated linearly and hold their first or last value outside their range.
- **Maps** (`map`, `base`, `base_fractions` entries, ...): a `.grid` file,
  `{ values = [[...], ...] }`, or points in world coordinates (an
  interpreted horizon: X Y Z, CSV or IRAP, resampled on the grid; section
  3): `"top_reservoir.xyz"` or `{ file = "top.xyz", z_factor = -1 }` for
  depths positive down. All maps must have the size of the bathymetry.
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
- Numbers are separated by spaces, tabs or commas (`1 2 3`, `1, 2, 3` or
  `1,2,3`). Decimals are written with a point. A row with commas inside the
  numbers and spaces between them (`1,5 2,5`) is refused, and so are an empty
  value (`1,2,`) and a number too large for a 32-bit float.
- A last line without a line end gives a warning: the file may be cut off.
- For the bathymetry map, a header value that `[grid]` does not give is taken
  from the header; a value `[grid]` does give must be equal. Other maps must
  agree with the grid.
- The name (`BATHYMETRY`, `TECTONICS`, ...) is informative: the TOML key says
  what the map is.
- A map may also be a `.gridb` file holding one grid.
- Groups of a process (`[[dispersion]]`, `[[growth]]`, `[[tectonics]]`)
  that have no `map` are uniform (factor 1) where other groups of the
  same process have one.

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

The name of a SedArch map must end in `.grid` (or `.gridb`). Under any other
name it is refused, because its rows would be read as points.

Node (ix, iy) is at x = XORIGIN + (ix·cos r + iy·sin r)·CELLSIDE,
y = YORIGIN + (−ix·sin r + iy·cos r)·CELLSIDE, r = rotation clockwise. Without
`xorigin`/`yorigin` the origin is the lowest grid corner of the data; without
`nx`/`ny` the grid covers the data. The points are resampled by linear
interpolation in their Delaunay triangulation (exact integer geometry, so the
result is the same on every platform). Nodes outside the data take the value
of the nearest point; the log gives their count.

**Horizons and fault traces from an interpretation.** Any map of the run
file (a `[[bedrock_unit]] base`, a `[[tectonics]] map`, `initial_tectonics`,
...) can be such a points file too:

```toml
[[bedrock_unit]]
base = { file = "interpretation/cover_base_depth.xyz", z_factor = -1 }
```

and a fault trace (section 4) can be a line of an interpretation export:

```toml
[[fault]]
trace = { file = "interpretation/faults.csv", name = "F1" }
```

The lines are read from

- a CSV or text file with a header naming the columns: `x` (or `easting`,
  `east`, `x_utm`), `y` (or `northing`, `north`, `y_utm`) and the line
  (`name`, `fault`, `fault_name`, `id`, `line`, `polyline`, `segment`,
  `stick`); the rows of one line follow each other (e.g. a Petrel export
  `Fault,X,Y,Z`);
- otherwise X Y [Z] rows, the lines separated by a blank line, a line
  starting with `>` (GMT; the text after it names the line) or a row
  `999 999` (Petrel and IRAP lines).

`name` is the line's name, or its number from 1 (unnamed lines are named
by their number); it may be left out when the file holds one line. Z is
not used: the trace is where the fault meets the surface. The points are
turned into model coordinates with the grid's origin, rotation and cell
side; the log lists every map and trace imported. The grid must be placed
when they are read: with `[bathymetry]` imported from points as well,
give `xorigin`, `yorigin`, `nx` and `ny` in `[grid]` (a `.grid`
bathymetry gives the size, `[grid]` the origin and rotation). Example:
`59_imported_fault_interpretation`.

## 4. Faults

Each `[[fault]]` table is one fault. Its vertical displacement is added to the
tectonic uplift every step, so faults combine with `[[tectonics]]` groups.

| Key | Meaning | Default |
|---|---|---|
| `factor` | slip rate on the fault plane (m/ka); 0 switches the fault off | required |
| `trace` | surface trace, rows `[x, y]` in m (model coordinates), at least 2 points, or a line of an interpretation file in world coordinates, `{ file = "faults.csv", name = "F1" }` (section 3) | required |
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
  not change. Relief that stands at the start is taken as already carried:
  where it later moves away or wears down the plate rebounds, from a ground
  that was never bent. If the starting ground is drawn without that bend,
  put it in with `[[tectonics]]` in the first step. The plate is solved on its own grid: the model grid with a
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
node is not cut below its receiver). Where that would cut through the
deposits of a node and the rock under them has another factor, the deposits
are cut first at their rate and the rock then at its own rate for the time
that is left (the time for the deposits, from the same implicit formula:
thickness / (their rate x the drop left above the receiver at their base,
to the power n)). The cut is at most to the transport capacity
`transport` · Q · S · time (m³, time in ka) of its load. The eroded basement
gives the basement fractions. Above its capacity the flow deposits,
the least mobile grains first (section 4z3); at the sea the coarse grains
fill the water next to the entry and the fines spread as a plume (`plume_length`), as in sheet flow.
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

## 4e. Slope failure

`[slope_failure]` lets ground that is steeper than it can stand fail as
slumps and debris flows, on land and under water. A node fails where the
ground is steeper than its critical slope, the mean of
tan(`critical_angle`) of the sediments weighted by the composition of its
top layer (sand stands steeper than mud). It loses the
ground above the critical slope, down to its deposits only, or into the
basement too with `bedrock = true` (failures thinner than 1 cm are
ignored). The failed mass runs out down the steepest descent while the
ground is steeper than `runout_angle`; where it is gentler, each node is
filled until its slope reaches `runout_angle` and
the rest moves on, so the mass comes to rest as a lobe. With
`fine_diameter` > 0 the grains finer than it run on as a turbidity
current, the same way, down to `turbidite_angle`, and settle as a thin
sheet beyond the lobe. A scar steepens the slope above it, so failure
retreats upslope: the nodes are visited from the highest down, in passes
that repeat until nothing fails (at most 100; the log warns when the limit
is reached). With `submarine_only = true` only nodes under the sea fail.
Nothing crosses the grid edges.

All angles are those of the true steepness of the ground, whatever its
direction to the grid. With a and b the heights of the lowest neighbours
along x and y, slope² = (max(z − a, 0)² + max(z − b, 0)²) / cellside² (Rouy
and Tourin 1992, as given by Sethian and Vladimirsky 2000,
doi:10.1073/pnas.090060097). The mass moves along x and y in the ratio of the
two drops, and what it is behind on one of them is carried along its path
(after Orlandini et al. 2003, doi:10.1029/2002WR001639). The debris of a round
cone on a flat floor is round within about a cell and a half (tests:
`validation/slope_failure_benchmarks.py`).

It runs after growth, last of the
transport processes, in each step (its row in the surface budget is
`slope failure`, with the volume moved, the number of node failures and
the part carried on by turbidity currents in the log), and
`SLOPE_FAILURE_MAP` holds the thickness each node lost (< 0, scar) or
gained (> 0, lobe or turbidite) in the step. Subaqueous critical angles
are about 30 to 35 degrees for gravel, 20 to 30 for sand and a few
degrees to about 10 for mud.

With `failure_depth` > 0 the critical slope is the mean of
tan(`critical_angle`) over the top `failure_depth` m of the column,
weighted by thickness (the basement too where the deposits are thinner),
instead of over its top layer: a slump cuts through a slab of that
thickness, so a thin drape of mud laid in the last step no longer sets
the angle of the ground under it. The depth is the thickness of the
failing slab; take it from the scars where they are measured. Cemented
carbonate slopes stand at 35 to 45 degrees (Grammer et al. 1993); give a
cemented sediment (`[cementation]`) that angle.

```toml
[slope_failure]
critical_angle = [30, 20, 8]  # degrees: gravel, sand, mud
runout_angle = 2              # debris flows stop on gentler ground
fine_diameter = 0.05          # mm: finer grains run on as turbidity currents
turbidite_angle = 0.3
```

Example: `40_fan_delta_collapse` (angles under an earthquake, one in each
step).

## 4f. Subaerial exposure and karst

`[karst]` dissolves the soluble sediments (the carbonates) of the ground
above the sea. The time each node spends above the sea in a step is
measured on the sea-level curve, at 10 levels through the step, so short
lowstands inside a step count. While exposed, the node loses `rate` m of
soluble sediment per ka (times `time_curve` at the middle of the step),
from the top down; the insoluble grains of the dissolved layers stay as a
residue. Insoluble sediment shields what is under it: dissolution stops
at the layer below `cover` m of insoluble sediment, so a clastic cover or
a thick residue (terra rossa) seals the surface. Only deposits dissolve,
not the basement. What is dissolved leaves the model in solution: the
budget row `karst` only lowers. It runs after slope failure, before
cementation (section 4m). `EXPOSURE_MAP` holds the time (ka) each node was
above the sea in the step and `KARST_MAP` the thickness it lost (m).
Karst denudation rates are about 0.01 to 0.1 m/ka, highest in humid
tropical climates.

```toml
[karst]
rate = 0.1      # m of soluble sediment dissolved per ka above the sea
soluble = [4]   # the carbonate
cover = 0.5     # m of insoluble sediment that seals the surface
```

Example: `41_karst_cycle_platform`.

## 4g. Tides

`[tide]` makes tidal currents from the tidal prism, erodes where they
are fast and lets the load settle where the water is quiet. The water
rises and falls by `range` m around the mean sea level every `period` h.
Each node under high water stores a prism, the water it takes between
low and high water.

**Current.** The prisms cross the grid to the sea in half a period. Friction
balances the slope of the water: |U| U ~ h^(4/3) grad(water level), with U
the mean velocity over half a period and h the mean water depth (Manning
friction; for tidal basins Rinaldo et al. 1999, Mariotti and Murshid 2018).
The friction factor does not change the flow. Deep places draw more water,
but only as far as the water around them can pass it on. The peak velocity
is pi/2 times U, at most sqrt(g h). The sea is the wet nodes on the grid
edges deeper than `open_depth` below the mean sea level; if there are none,
all wet nodes on the edges; if there are none either, the nodes deeper than
`open_depth`. All other nodes have a current, the deep ones too.

**Erosion.** Where the peak velocity u is above the critical velocity uc of
a sediment, the grains are eroded at `factor` × f × (u²/uc² − 1) m/ka (f its
fraction in the top `mixing_depth` of the bed), but not below the depth at
which the peak flow would just reach uc: the channels come to fit the prism
they carry. What the current leaves behind covers the bed: under
`mixing_depth` of it nothing more is taken in the step, so mud below sand
stays.

**Load.** The tide carries the load to and fro and spreads it: along the
current with the dispersion coefficient K = U² `period`/2, across it with
0.6 h u* (Fischer et al. 1979; u* = 0.05 U). On the grid K across is at
least K along / 25 (ASSUMED: a grid cannot hold a direction more closely).
`excursion` (m) limits the tidal excursion U `period`/2 that enters K along;
0, the default, sets no limit. The load settles where u is below uc, faster
for faster-settling grains: sand stays near the channels and mud builds the
flats up towards high water. The balance of spreading and settling is solved
as equations, not in passes: there is no cap, and `[stability]` does not act
on the tides.

**Limits of the settling rule.** The part that settles in half a period is
(1 − u²/uc²) × min(1, w `period`/2 / h), w the settling velocity. The first
factor is a cutoff of the kind of Krone (1962, not read), taken here at uc.
Newer work finds no such threshold: mud settles all the time, and Krone's
stress is the one at which fresh mud is taken up again (Winterwerp 2007, Proc.
Mar. Sci. 8, 209-226; first page read). The second lets a load settle at most
once in half a period. Both decide how much mud stays in an estuary: without
the second one, the share of the prodelta in example 06 falls from 26 to 8 %.
A trial with mud that settles all the time and is taken up again gave 7 to 9 %
there and depended on the time step, so it is not in the program. The
dispersion K matters more than either (NOTE.md of example 06).

**Sea edge.** At the sea nodes on the grid edges the load leaves the grid
with the tide: the water one node beyond the edge is clean. Land edges, dry
edges, and edges shallower than `open_depth` where a deeper one exists, stay
closed. What leaves is counted for each sediment in the balance of the run
and in the log line of the tides, and is the net of the budget row `tides`.
Load that finds neither quiet water nor a sea edge goes back to the bed it
came from. The loss grows as the edge lies nearer to the estuary: with
currents of 1 m/s fine mud travels tens of km, so leave room for the sea
deposits you want to see, and expect little of the mud to stay on a short
shelf.

It runs right after sheet flow. `TIDE_VELOCITY_MAP` holds the peak velocity
(m/s). Critical velocities are about 0.2 m/s for mud, 0.3 to 0.5 m/s for
sand and 1 m/s or more for gravel; tidal ranges above 4 m are macrotidal.
The current grows with the length of the estuary: an estuary of 10 km has
currents of a few tenths of a m/s with a range of 4 m, one of 100 km has
1 m/s and more. Channels have no banks that cave in or slopes that draw sand
back, so that in long runs with a large `factor` they stay one or a few
nodes wide and become too deep; add `[hillslope]` or a smaller `factor`.
Benchmarks: `validation/tide_benchmarks.py`.

```toml
[tide]
range = 4                          # m
factor = 0.02                      # m/ka
critical_velocity = [1.0, 0.35, 0.2]  # m/s: gravel, sand, mud
```

Example: `42_macrotidal_estuary`.

## 4h. Pelagic and hemipelagic rain

`[pelagic]` lays down the background rain of plankton tests and fine
clay from the water column. Under the sea every node gains, per ka,
`rate` m of the `composition` (the pelagic rain) and `hemipelagic` m of
the `hemipelagic_composition` at the shore, falling off as
exp(−distance / `shore_length`) with the distance to the nearest land
(a chamfer distance; with no land in the grid there is no hemipelagic
rain). Both are scaled by the water depth: none above `min_depth`, all
below `full_depth`, linear in between. The `carbonate` sediments of the
rain dissolve on the way down: their part falls linearly from all at the
`lysocline` to none at the `ccd`. Depths are at the mean sea level of the
step, and the rates are multiplied by `time_curve`. It runs after growth
and before slope failure. The rain is a source: the budget row `pelagic`
only gains. `PELAGIC_MAP` holds the thickness laid down in the step (m).
Pelagic rates are about 0.001 to 0.05 m/ka (1 to 50 m/Ma), hemipelagic
rates on continental slopes 0.05 to 0.5 m/ka; the CCD lies at about 4 to
5 km in today's oceans and was shallower in the past.

```toml
[pelagic]
rate = 0.03                   # m/ka
composition = [0, 0.2, 0.8]   # sand, clay, carbonate ooze
hemipelagic = 0.3             # m/ka at the shore
hemipelagic_composition = [0, 1, 0]
shore_length = 2500           # m
min_depth = 20                # m
carbonate = [3]
lysocline = 900               # m
ccd = 1400                    # m
```

Example: `43_pelagic_drape_ccd`.

## 4i. Organic matter (TOC)

`[organic]` gives the organic carbon content (TOC, weight %) of the
sediment laid down in each step, a source-rock indicator. The surface
water fixes `productivity` gC/m2/a (times `productivity_map` and
`time_curve`); the flux that reaches a floor under h m of water is
J = P / (0.0238 h + 0.212) (Suess 1980). The part of it that is buried
depends on the sedimentation rate S of the step (cm/ka) and on the
oxygen of the bottom water: with oxygen it is
`burial_max` · S² / (S² + `burial_rate`²), without it
`anoxic_efficiency` · S / (S + 1), or the oxic part if that is more.
Floors laid down at less than 0.2 cm/ka keep none. The bottom-water
oxygen (0 to 1, `OXYGEN_MAP`) is 0 between `omz_top` and `omz_bottom` m
of water and falls linearly to 0 in water trapped below the spill level
of its basin: none more than `stagnant_depth` m below it. The buried
carbon over the dry mass of the step's net deposit (`dry_density`) is
`TOC_MAP` (0 where nothing was laid down). It runs last in each step and
changes neither the surface nor the columns: the budget row `organic` is
zero. Typical values: open-ocean productivity 50–150, upwelling zones
250–500 gC/m2/a; TOC of oxic shelf muds 0.5–2 %, of anoxic basins 2–15 %.

```toml
[organic]
productivity = 250            # gC/m2/a
stagnant_depth = 100          # m below the sill: anoxic
```

Example: `44_silled_basin_source_rock`.

## 4j. Salt

`[salt]` puts a layer of salt under the model, `thickness` m thick under
`roof` m of overburden (numbers or maps), that flows as a viscous fluid
and moves the ground above it: salt-withdrawal minibasins under the
depocentres and diapirs and salt walls where the roof is thin. The
overburden b (`SALT_ROOF`) is the roof plus the net deposit since the
start of the run. The salt flows along the gradient of its head
φ = z − b + (ρo b + ρw w) / ρs (z the surface, w the water depth) as a
thin layer between fixed walls, q = −(ρs g h³ / 12 μ) ∇φ, with h the salt
thickness (`SALT_THICKNESS`) and μ the `viscosity`; the head at the start
of each step is smoothed over `load_spread` m, the bending strength of the
overburden, so the salt does not gather in bumps narrower than that. No
salt crosses the grid edges. The change of h raises or lowers the
surface and the layers above it: it is part of `TECTONICS` and of the
budget row of the structure, and runs after the faults and before the
thermal subsidence (any structure part turns on `TECTONICS`). Under a
sloping floor the salt also flows downslope (gravity spreading). The step
is cut into sub-steps short enough for the thickest salt; when more than
20000 are needed the run stops (raise the viscosity or use
`[structure] substeps`). Salt viscosities are about 1e17 to 1e20 Pa s;
young overburden is about as dense as salt (2000–2400 kg/m3), so a thin
roof and the load of the depocentres drive the flow. A run that
continues from a result with salt takes `SALT_THICKNESS` and `SALT_ROOF`
from it.

```toml
[salt]
thickness = "maps/salt.grid"  # m
roof = "maps/roof.grid"       # m of overburden at the start
viscosity = 1e17              # Pa s
load_spread = 500             # m
```

Example: `45_salt_withdrawal_minibasins`.

## 4k. Backstripping

`[backstrip]` (with `[compaction]`) takes the deposits of the run apart
after the last step. For the end of each step k it keeps the layers laid
down up to k (those still in the column at the end; what later erosion
took is lost, as in a well), strips the younger ones off and moves each
layer back up to the surface: it keeps its solid and takes the thickness
the `[compaction]` porosity law gives at its depth at time k
(`BACKSTRIP_THICKNESS`, the decompacted thickness S). With the mean
bulk density ρs of the column (grains of `grain_density` and pore water),
the column is replaced by water in local (Airy) isostasy:

Y = S (ρm − ρs) / (ρm − ρw) + W − ΔSL ρm / (ρm − ρw),

W the water depth at time k as the run had it (sea level less the
surface with its `TECTONICS`; negative on land) and ΔSL the sea-level
change since the start of the run. `BACKSTRIP_SUBSIDENCE` is Y less its
value at the start: the tectonic subsidence since the start (m, positive
down), what the basement would have done with no sediment load and no
sea-level change. It is the water-loaded subsidence: a driving
subsidence T (`[[tectonics]]`, faults, thermal) under local isostasy
gives Y = T ρm / (ρm − ρw), about 1.45 T. With `[flexure]` of an elastic
plate (Te > 0) the load is carried regionally, which a backstrip of each
column on its own does not see; erosion of the basement (an uplifted
footwall, a river valley cut into the upland) unloads the plate without a
record in the deposits. Both are left in `BACKSTRIP_SUBSIDENCE`, as in a
backstrip of real wells. The thickness of each layer is taken back
assuming it swells as it is unloaded, though the forward compaction does
not (`[compaction]`, section 1); with lateral motion of faults each
column is backstripped with the water depths of the nodes it was at.

```toml
[backstrip]
grain_density = 2650   # kg/m3, one value or one per sediment
mantle_density = 3300  # kg/m3
water_density = 1030   # kg/m3
```

Example: `46_backstripped_shelf_margin`.

## 4l. Bedrock units

`[[bedrock_unit]]` tables divide the rock under the deposits (the
basement) into units, such as a layer cake of sandstones and
shales or a granite body in schists. Each has a base, a number or a map
(m), in the frame of the rock: the elevation it had at the start of the
run, which uplift and subsidence (`TECTONICS`, faults, flexure) carry with
the rock. At each step, before the transport processes, the unit at a node
is the one with the highest base at or below the top of the rock there
(the surface less the deposits and the `TECTONICS`); where two bases are
equal the first listed wins. Below all bases the rock keeps the
`[sediments]` `base_fractions` (unit 0). A unit sets:

- `erodibility`: the factor on the `[stream_power]`
  erodibility of the rock where
  it crops out (deposits keep `sediment_erodibility`): above 1 a weak
  rock, below 1 a hard one, 0 a rock rivers do not cut (`[[channel]]`
  rivers know only this value: they cut rock of any factor above 0 alike,
  and they still cut the deposits on it). A rock of 0 is also left by
  turbidity currents (section 4z7): they take the deposits on it and no
  more. What the factor acts on is thus: stream power (as a factor),
  `[[channel]]` rivers and turbidity currents (0 or not; values between 0
  and 1 do not change them, no published basis for a scale). It does not
  act on `[[sheet_flow]]`, hillslope diffusion,
  slope failure with `bedrock = true`, tides, the waves and longshore
  currents, slope dispersion with `loose_basement = true` or wind with
  `loose_basement = true`: these take rock of any factor, 0 included;
- `fractions`: what it sheds when any process erodes it (stream power,
  `[[sheet_flow]]`, tides, slope failure with `bedrock = true`): one value
  per sediment, normalized.

The unit map is written as `BEDROCK_UNIT_MAP` (1, 2, ... in file order, 0
below all). The units are fixed in the rock: lateral motion of faults
does not move them, and the rock under a moved column is the unit at its
new node. The basement of `base_fractions` (unit 0, and units without
`fractions`) moves with the columns, as in a run without units. Without `[stream_power]` only their
fractions are used (a warning says so).

```toml
[[bedrock_unit]]  # weak shale
base = "maps/shale_base.grid"  # m, at the start of the run
erodibility = 4                # x [stream_power] erodibility
fractions = [0, 0.1, 0.9]      # what it sheds

[[bedrock_unit]]  # hard sandstone below it
base = "maps/sand_base.grid"
erodibility = 0.15
fractions = [0.1, 0.8, 0.1]
```

Example: `47_cuesta_scarp_retreat`.

## 4m. Carbonate factories and cementation

**Factory presets.** `factory` in a `[[growth]]` group gives its
`level_curve` (factor vs elevation above sea level; tropical: the light
law) and `clarity_curve` (factor vs turbidity, m/ka) for one of the three
carbonate factories of Schlager (2003); curves the group gives itself
win. `factor` stays the group's own (typical maxima: tropical about 1
m/ka, cool-water 0.1-0.3, mud mound 0.2-0.5). For the tropical factory
`factor` is G_m of the light law; Bosscher and Schlager (1992) give
G_m 10-15 m/ka, I0 2000-2250 µE/m²/s, Ik 50-450 µE/m²/s and k
0.04-0.16 /m for reef growth, while over long times Schlager (1981)
finds about 1 m/ka. The presets are a starting point; wave energy is not
part of them (`energy_curve` is left to the run, its scale depends on the
waves).

| `factory` | Grows | `level_curve` | `clarity_curve` |
|---|---|---|---|
| `"tropical"` | photozoan reefs and shoals: light-dependent | the light law tanh(10 e^(−0.08 d)) at depth d (I0/Ik = 10, k = 0.08 /m, Bosscher and Schlager 1992): 1 at the surface, 0.72 at 30 m, 0.18 at 50 m, 0.001 at 115 m, 0 above sea level; given as a table every 0.125 m (numerical choice, ASSUMED: 0.25 m must also pass the tests, and 0.5 m did not) to where it is below 10⁻⁶ (the light keys of the group replace it) | 1 in clear water, 0.2 at 0.1 m/ka, 0 from 0.3 m/ka |
| `"cool_water"` | heterozoan skeletal sand: light-independent | 0.5 at 5 m, 1 from 15 to 40 m, 0.4 at 150 m, 0 below 250 m | 0.3 at 0.5 m/ka, 0 from 1.5 m/ka |
| `"mud_mound"` | microbial micrite: below the agitated water | 0 above 10 m, 1 from 50 to 120 m, 0.5 at 200 m, 0 below 300 m | 0.2 at 0.2 m/ka, 0 from 0.5 m/ka |

Each factory grows its own sediment (`sed_id`); a growth `map` can place
mud mounds on patches. A group's own `level_curve` replaces the factory's: a
`"tropical"` group that gives one grows by that curve, and uses the light
law only when the factory gives the level curve. The light keys, given
with a factory, replace its law the same way. A group with no
`level_curve`, light keys, factory or rules is a supply: it grows
`factor` × `map` × its time, energy and clarity curves at any height,
above sea level too.

**Growth and the speed of the waves at the bed.** `bed_speed_curve` of a
`[[growth]]` group multiplies its rate by a factor against the largest
orbital speed of the waves at the bed (m/s). It is not given by default, and
then nothing changes. It differs from `energy_curve`, which reads the power
the waves *lose* in a cell: that is almost nothing both in a sheltered lagoon
and on a deep reef front.

```toml
[[wave]]  # rare storms: with several groups the fastest waves count
factor = 7e-5
sources = [[90, 1.34, 9.1]]

[[growth]]  # Caribbean reefs (Graus and Macintyre 1989, fig. 1)
factor = 4.9
sed_id = 1
level_curve = [[-51, 0], [0, 1], [0, 0]]
bed_speed_curve = [[0.6, 0], [0.62, 1], [4, 1], [4, 0]]
bed_speed_slope = 30  # degrees
```

Graus and Macintyre (1989) give the limits of the zones of Caribbean reefs in
this speed: loose sediment covers the bed below about 0.6 m/s (0.62 m/s on
their p. 14; it changes with the period of the waves), corals build from
there to about 4 m/s, and faster water leaves a bare pavement. On slopes
steeper than the angle of repose of sediment (30 degrees) none stays, and
corals grow in slow water too: `bed_speed_slope` leaves the curve out (factor
1) there. The slope is that of the bed over two cells, so large cells do not
see short steep slopes.

- The speed is u = π Hs / (T sinh(k h)), linear waves, with Hs the local
  *significant* height after friction and breaking, where the waves leave
  the cell. The paper does
  not say which height it means (ASSUMED: significant); the root-mean-square
  height gives speeds lower by √2. It is written as `WAVE_BED_SPEED` when a
  group has the curve; 0 on land.
- With several sources or `[[wave]]` groups it is the largest of all, whatever
  the share of the time they act: a rare storm counts in full.
- Just below the sea breaking limits the height to a part of the depth, so
  the speed falls with the root of the depth: from Hs = 0.8 h, u is 0.6 m/s
  at a depth of 0.23 m. A reef with the limits above stops there, and
  sediment has to fill the rest.
- The speed is that of the waves of the same (sub-)step, over the bed before
  they moved sediment, and is kept
  while the bed grows in the step. A reef can so grow past the depth where
  the curve would stop it by what it grows in one step.
- `WAVE_HEIGHT` is the significant height, and the amplitude of `sources`
  means Hs / 2.

**Growth over a step.** Growth is solved exactly, not in sub-steps
(STAGE6_SPECIFICATION section 4). The step is cut at the points of the
sea-level curve and of the time curves, and where a time curve changes by
more than 10 % of its largest value; in each piece the sea moves at a
steady rate and each time curve is taken at its mean over the piece. In
the water depth the growth law of every group is linear between its depth
points (the light law is a table every 0.125 m, ASSUMED), and between two points
the depth follows an exact exponential, so each cell goes from point to
point at the exact times. Where the law jumps (at sea level for the light law) and the flow on both sides points at the jump, the cell is held there; the groups then share the growth, which equals the rise of the sea, by the Filippov combination λ G(above) + (1 − λ) G(below), with λ set so that the total matches the rise. A surface that reaches sea level is held there
and grows with the sea (a reef keeping up); one that falls behind drowns
at the depth where growth no longer keeps up. A piece in which a time
curve changes is checked by step doubling: where the piece and its two
halves differ by more than 10⁻⁴ m (numerical tolerance, ASSUMED) at a cell it
is halved again, down to 10⁻⁶ of the step; reaching that without meeting
the tolerance stops the run with an error. The result does not depend on the step length
(within that tolerance) and groups growing together add up exactly. The
mud spread of `clarity_curve` (equation div(L² grad T) − T + R = 0, no
flow through the shoreline or the edge) is solved by conjugate gradients
to a relative residual of 10⁻⁸.

**Cementation.** `[cementation]` turns the grains of the sediments in
`from` into the cemented sediments in `to` (one each) near the surface:
marine cement in the top `marine_depth` m of the deposits while the water
is at most `marine_max_depth` m deep (where deposition is slow a layer
stays longer in the zone: hardgrounds), meteoric cement in the top
`meteoric_depth` m while the node is above the sea. The time a node spends
in each setting is measured on the sea-level curve (10 levels through the
step); over a time t the part 1 − e^(−r t) of the uncemented grains in the
zone is cemented (r the rate times `time_curve`), a layer partly in the
zone in proportion. Thickness and the surface do not change; the cemented
grains take the properties of their sediment: give it a large diameter so
that transport hardly moves it (a 10 m diameter is 16 times harder to move
than 1 mm carbonate sand), a low porosity in `[compaction]`, and list it
in `[karst]` `soluble` or not. `[[channel]]` rivers do not tell cemented
sediment from any other: they cut it like the layers around it, whatever
its diameter and mobility. It runs after karst. `CEMENT_MAP` holds the
thickness cemented in the step (m); `CEMENT_FRACTION`, written after the
last step, the cemented part of the deposit of each step at the end of
the run.

```toml
[sediments]
diameters = [2, 0.25, 0.02, 1, 1e4]  # mm; SED5: cemented carbonate
base_fractions = [0, 0.3, 0.7, 0, 0]

[[growth]]
factor = 1           # m/ka
sed_id = 4
factory = "tropical"

[cementation]
from = [4]
to = [5]
marine_rate = 0.02   # 1/ka
meteoric_rate = 0.05 # 1/ka
```

Examples: `48_carbonate_factory_ramp`, `49_cemented_platform_top`.

## 4n. Synthetic seismic and wells

`[synthetic]` turns the final sediment columns into velocity and density
after the last step and writes synthetic seismic (`[[seismic]]`, SEG-Y)
and synthetic wells (`[[well]]`, LAS) into the folder of the result
(`sedarch/model/synthetic.py`, `sedarch/io/seismic_files.py`). It does not
change the run or the result file.

Each layer of a column (one per step) gets:

| Property | From |
|---|---|
| porosity φ | mean over the layer of φ0·e^(−z/c), z the depth below the final surface, φ0 and c the thickness-weighted means of its sediments (`porosity`, `decay_length`, by default those of `[compaction]`; without `decay_length` φ = φ0) |
| matrix velocity Vm, grain density ρm | Vm: harmonic (time-average) mean of the sediments' `matrix_velocity`; ρm: their mean, both weighted by thickness |
| density | ρ = φ ρf + (1 − φ) ρm |
| P-wave velocity | Raymer–Hunt–Gardner V = (1 − φ)² Vm + φ Vf up to φ = 0.37; Wood's suspension 1/(ρV²) = φ/(ρf Vf²) + (1 − φ)/(ρm Vm²) from φ = 0.47; slowness linear in φ in between (Raymer et al. 1980) |

The acoustic impedance is I = ρV and the reflection coefficient at the top
of a layer R = (I_below − I_above)/(I_below + I_above): the sea above the
deposit (on land the first layer itself, no reflection), the basement
(`basement_velocity`, `basement_density`) below it. The two-way time t is
counted from `datum`: `replacement_velocity` above sea level, the fluid
velocity in the water, then the layers (2h/V each). A trace is Σ R·w(t −
t_R) with the zero-phase Ricker wavelet w(s) = (1 − 2(πfs)²)·e^(−(πfs)²)
placed at the exact time of each interface: normal incidence, no
multiples, no transmission loss, no attenuation. Layers thinner than about
a quarter of the wavelength (V/4f) are not resolved, as in real seismic.

```toml
[synthetic]
matrix_velocity = [5500, 5500, 3500]  # m/s: gravel, sand, mud
grain_density = [2650, 2650, 2700]
basement_velocity = 2400
basement_density = 2100
frequency = 250                       # Hz (high-resolution shelf seismic)
sample_interval = 0.25                # ms
well_step = 0.1                       # m

[[seismic]]                           # a west-east line
file = "dip_line.sgy"
y = 5000

[[well]]
name = "W3_slope"
x = 14000
y = 5000
```

**SEG-Y** (revision 1): 3200-byte textual header (40 lines, EBCDIC) with
the wavelet, sampling, datum and the header bytes used; 400-byte binary
header (sample interval in µs, samples per trace, format 5 = IEEE float,
metres); then per trace a 240-byte header and its samples, all
big-endian. Trace header bytes (from 1): 1–8 trace sequence, 9–12 and
189–192 inline = grid row (1 = south), 13–16 and 193–196 crossline = grid
column (1 = west), 21–24 CDP, 45–48 surface elevation (scalar −100 at
69–70), 73–88 and 181–188 world X and Y (`XORIGIN`, `YORIGIN`, `ROTATION`;
scalar −100 at 71–72), 115–118 samples and interval. Any seismic program
(e.g. OpendTect, Python `segyio`) reads it.

**LAS** (2.0): depth below the final surface every `well_step` metres down
to the basement. `~Well` gives `WELL`, `X`, `Y` (world), `BASE` (deposit
thickness, m), `TBASE` (two-way time of the basement, ms), `DATUM` and
`SEA` (final sea level). Curves: `DEPT` (m), `ELEV` (m), `TWT` (ms),
`AGE` (ka, the end of the step that laid the layer down; null for the
layers of a run continued from), `PHI`, `VP` (m/s), `RHOB` (kg/m3), `AI`
(10³ kg/m²/s), `SYN` (the synthetic trace at that time: a well tie), and
`SED1`… (fraction of each sediment), with `[provenance]`
`PROV_<NAME>` (fraction from each source, section 4o) and, with
`[[facies]]`, `FACIES` (the class of the layer, section 4p; `~Well`
then lists the classes as `FAC1`, `FAC2`, ... with their names). Null:
−999.25.

Example: `52_synthetic_seismic_margin`.

## 4o. Provenance

`[provenance]` tags the sediment with where it came from
(`sedarch/model/provenance.py`). Every place sediment enters the model is a
source with a name:

| Source | Default name | Sediment |
|---|---|---|
| the basement | `basement` | the basement (`base_fractions`), the initial deposits and all that is eroded from them (by any process) |
| each channel source | `channel1`, `channel2`, ... | the sediment of its row of `sources` |
| each `[[growth]]` group | `growth` | the sediment it grows |
| the pelagic rain | `pelagic` | the pelagic and hemipelagic rain (`[pelagic]`) |
| each `[[bedrock_unit]]` | the basement name | what the unit sheds when eroded (a named unit needs its own `fractions`) |

Sources with the same name are one source: `channel = ["axial",
"footwall", "footwall"]` makes two sources of three channel sources.
Sheet flow, stream power, hillslope diffusion, slope failure, tides and
the other processes have no source of their own: they move what they
take up, with its names.

Each grain class is carried as one copy per source (copy t of class k is
sediment k·g + t of the columns, g the number of sources). The copies of
a class have the same diameter and every setting of the class
(compaction, cementation, critical angles and velocities, synthetic
rock properties, ...); the processes move them together and split them
in proportion, so the run is the run without `[provenance]` to roundoff
(processes that pick channel paths or flow routes from the surface,
sensitive to roundoff, may differ a little in detail).

```toml
[provenance]
basement = "bedrock"                 # the basement and what is eroded
channel = ["axial", "footwall", "footwall", "dipslope"]
```

The result keeps the sediments of the run (`SED1`, ... summed over the
sources) and adds, with every step, `PROV_<NAME>` (the name in capitals):
the part of the deposit of the step (the top layer; where the step left
none, the topmost layer with sediment) that came from the source; the
parts sum to 1. The log lists the sources at the start and, at the end,
the volume (km3) and part of the deposit from each. Synthetic wells log
`PROV_<NAME>` with depth (section 4n), and a `[[measure]]` may count
only some sources (`sources`, section 7).

Example: `53_rift_provenance_fans`.

## 4p. Facies, net-to-gross and net bodies

`[[facies]]` tables class the deposit by user rules
(`sedarch/model/facies.py`). At the end of every step the deposit of the
step at each node (all the layers the step added) gets the first class,
in file order, whose rules it meets:

| Rule | Holds when |
|---|---|
| `water_depth = [min, max]` | sea level less the surface at the end of the step (m) is in the range (negative: above sea level) |
| `sediments = [...]`, `fraction = [min, max]` | the part of the deposit made of those grain classes is in the range |
| `thickness = [min, max]` | the deposit of the step (m, as compacted at the end of the step) is in the range |

A class without rules always holds (a catch-all for the last class). A
deposit that meets no class, and a node where the step left none, gets
class 0. The class stays with the layer for the rest of the run: it moves
with the columns (lateral motion of faults), is not changed by later
compaction or partial erosion, and goes when the layer is eroded away.
With `[provenance]` the rules count the grain classes summed over the
sources. Layers of a run continued from keep the class of their `FACIES`
map, read as a class of this run file (give the same `[[facies]]` tables);
without that map they are class 0. The classes only
read the run: the result is the run without `[[facies]]` plus the maps
below.

```toml
[[facies]]
name = "shoreface"
water_depth = [0, 10]       # m below sea level
sediments = [1, 2]          # gravel and sand
fraction = [0.5, 1]
net = true                  # a reservoir facies

[[facies]]
name = "offshore_mud"       # no rules: everything else
```

Classes with `net = true` are the net facies. After the last step their
layers are joined into bodies: two net layers touch when they follow each
other in a column (empty layers between them do not part them) or lie in
neighbouring columns (west-east or south-north) and overlap in elevation
(sand against sand across a fault counts). The bodies are ranked by
volume.

Written with every step: `FACIES`, the class of the deposit of the step
(0: none). After the last step: `NET_TO_GROSS` (net thickness / deposit
thickness, 0 where there is no deposit), `NET_THICKNESS` (m),
`CONNECTED_FRACTION` (the part of the net thickness at the node that is
in the largest body; 0 where there is no net) and `NET_BODY` (one grid
per step: the rank of the body of the deposit of the step, 1 the largest;
0 not net). The deposit is everything above the basement, the layers of
a continued run included. The log gives the volume (km3) and part of the
deposit of each class, the net volume and net-to-gross, the number of
bodies (and how many hold 1 % of the net or more) and the volume and part
of the net of the largest. Synthetic wells log `FACIES` with depth
(section 4n).

Example: `54_shoreface_facies_cycles`.

## 4q. Checkpoints and restarts

A `[checkpoint]` table writes the full state of the run at chosen steps,
and `python -m sedarch --restart` continues the run from it
(`sedarch/model/checkpoint.py`):

```toml
[checkpoint]
every = 15         # after steps 15, 30, 45, ...
times = [100]      # and after the step that ends at 100 ka
keep = "all"       # "last" (default): only the newest is kept
```

The checkpoint after step k is `<result>_<k>.ckpt` next to the result
(`output/result_15.ckpt` for `output/result.gridb`). It holds the sediment
columns, the surface and every map of the state, and the state each
process carries from step to step: channel paths and the loads they hold,
fault slip, linkage and the traces of linked faults, thrust sequence,
flexure, salt thickness, horizons, facies classes, budgets, the record
of the explicit schemes (section 4r) and the grain-class constants of the
run. It also holds the length of the result
file written up to it and a hash of those bytes. A restart with a larger
`step_count` sets the run up for the longer time, so the grid of the
flexure plate may differ from that of a run made that long at once, or
from the one before the stop. Writing checkpoints does
not change the result. A checkpoint is about the size of the sediment
columns, so it grows with the steps (85 to 187 MB in example 55). It is
written to a temporary file and renamed, so a stopped run leaves no
broken checkpoint.

```
python -m sedarch --restart output/result_30.ckpt run.toml
```

reads the run file, builds the set-up as a new run would, and checks:

- the run file and `--set` values are the ones that wrote the checkpoint;
  only `[time]` `step_count`, `[checkpoint]` and `output` may differ;
- the run has at least as many steps as the checkpoint;
- the result file starts with the bytes written up to the checkpoint;
- the initial state is the one at the start of the result, which catches
  a changed map or curve file that the run reads;
- the checkpoint is whole (its length and a hash of its content).

Any of these failing stops the run with a message, and nothing is
changed. Otherwise the result file is cut back to the checkpoint and the
run goes on from the next step. The result and the files written after
the run (wells, seismic, exports) are byte for byte those of the run
without a stop. A larger `step_count` continues a finished run, from its
last checkpoint, to a later time: the same as a run with that many steps
from the start. The result file and its checkpoints may be moved together
(`--set output=...` for the new place).

The checkpoint file is binary, little-endian, with a 60-byte header:

| Bytes | Content |
|---|---|
| 8 | `SEDARCKP` |
| 4 | version (4) |
| 8 | fingerprint of the run file (a hash of its keys and values after `--set`, without `step_count`, `[checkpoint]` and `output`) |
| 4 | step k (int32) |
| 4 | time at the end of step k (ka, float32) |
| 8 | length of the result file at the checkpoint (bytes) |
| 8 | hash of those bytes |
| 8 | length n of the state (bytes) |
| 8 | hash of the state |
| n | the state: the objects of the run (a Python pickle, read back only as sedarch, numpy and plain Python objects) |

The hashes are 8-byte BLAKE2b.

A checkpoint of version 3 or older was written by the run loop before
stage 7 (sub-steps, times and sea levels worked out another way), and one
of version 2 or older holds the sediment in another form. Both are refused
with a message; the run can be made again from the start. The result of such a run can still be continued
with `continue_from`.

Limits: a restart needs the same version of sedarch, as the state holds
its objects as they are. Input
files are checked only through the initial state they give: a change
that leaves it the same (a curve point after the checkpoint, for
example) is not seen. `--restart` takes one run file, and not with
`--ensemble`.

Example: `55_gulf_rift_checkpoints`; `examples/check_examples.py` lists
the checkpoints of a run and checks their headers.

## 4r. Stability of the explicit schemes

The explicit schemes split each step into increments (sub-steps or
passes) to stay stable. Every run records, per scheme, how many each call
needed and used, and the log ends with a table and warnings
(`sedarch/model/stability.py`):

```
Stability of the explicit schemes (...):
  scheme               calls        most   number   limit  capped
  slope dispersion        40           4    0.981   1.000       0
  hillslope               40           1    0.008   0.250       0
  slope failure           40         100        -       -       3
WARNING: slope failure: 3 call(s) cut short by the cap of passes (first in step 4); ...
```

- `most`: the most increments (or passes) of one call;
- `number`: for the diffusions, the highest diffusion number D·dt/dx²
  of an increment for the fastest sediment, and `limit` its explicit
  limit: 0.25 for the five-point scheme of hillslope diffusion, 0.05
  for salt (a fifth of it, as the flow is non-linear). Slope dispersion is solved implicitly and is stable for
  any number; its `limit` is the number allowed, for accuracy
  (section 4z4);
- `capped`: calls that reached the scheme's cap before they were done.
  The caps: hillslope 2000 sub-steps, salt 20000 (above it the run
  stops with an error), sheet flow and stream power 500 increments,
  slope failure 100 passes. Growth is
  exact and has no cap: its row gives the pieces of the step as `most`
  and `exact` for `number`.
  For waves the cap is the number of times they can be computed again in
  a step, 10 000: a call is counted as capped when the bed changed by more
  than `max_change` before the waves could be computed again (section
  4z5). Nothing is cut short then.
  Slope dispersion has none.

Recording does not change the result. Hillslope diffusion takes
4 × its diffusion number over the step, rounded up, at least 5
increments, which keeps the number of an increment at most 0.25 (the
explicit limit: the scheme is stable and makes no new highs or lows); a
single pit or peak can still turn round by a little in an increment
above 0.2. `[stability]` changes the increments:

```toml
[stability]
diffusion_number = 0.2   # at most per increment (limit 0.25)
cap_factor = 15          # on every cap of increments and passes
on_limit = "warn"        # "stop": stop the run when a cap is reached
```

- `diffusion_number` (above 0): slope dispersion takes the sub-steps that
  keep the number of each at most this (default 1). Up to 0.25 it also
  holds for hillslope diffusion, which takes at least the increments that
  keep it (never fewer than without it); a higher value does not act on
  it, since it is not stable above 0.25.
  0.2 keeps a pit or a peak from overshooting (the five-point scheme
  turns a single pit or peak round above 1/5);
- `cap_factor` (1 to 1000, default 1): multiplies every cap above;
- `on_limit`: `"warn"` (default) writes the warnings at the end;
  `"stop"` stops the run after the first step in which a cap cut a call
  short, with a message naming the scheme, the step and the cap. The
  steps written stay in the result; the program ends with an error.

Without the table the run is the same as before, to the byte. The table
is part of the run file checked by a restart (section 4q); the record so
far is kept in the checkpoint. The channels have their own stable
increments (at most 0.25, one dimension along the path), growth is
solved exactly (section 4m), the tides are solved as a balance (section 4g),
and slope failure runs passes until the load has settled.

Example: `56_ria_stability_control`.

## 4s. Grain-class budget

The log of every run ends with the surface budget: how much each process
raised and lowered the surface. `[budget]` adds the budget of each grain
class: before and after each process of each step it sums the volume of
every class in the layers of every column above the basement (thickness
× cell area; the copies of a class from different sources, section 4o,
count as the class), and the difference is the change made by that
process.

```toml
[budget]
file = "output/budget.csv"   # relative to the run file
```

`budget.csv` has a row per step and process that ran in the step:

```
step,time_ka,process,SED1,SED2,SED3,all
1,2,"channels",39883.872,2793567.619,4642677.005,7476128.496
1,2,"waves",0.000,348133.342,522200.027,870333.369
```

`time_ka` is the end of the step, the changes are in m³ (3 decimals),
`all` their sum; process names are quoted (`"tectonics, faults"`). The
log ends with the totals of the run in km³ per process and class, their
sum and the change of the grid between the start and the end, which is
the same.

What a row means: the basement is not reduced by erosion (it is as
thick as needed), so sediment a process takes from it counts as a gain
of the process, and sediment it carries over an open edge as a loss. A
river row is thus its supply plus what it cut from the basement less
what left the grid; waves and dispersion gain what they take from the
old shelf; compaction loses volume (the solid stays, the pores close);
lateral motion of the columns gains or loses what moves over the edges.

The layers read from the result (the surfaces written at the end of
each step times the grain fractions) hold a little less: a node eroded
below its last surface and filled again within one step keeps a layer
that the surfaces do not show (1–2 % in example 58).

Without the table the run is the same as before, to the byte, and the
results are the same with it. The table is part of the run file checked
by a restart (section 4q): a checkpoint written with it keeps the totals,
and the restart keeps the rows of `budget.csv` up to the checkpoint and
writes the rest, the same bytes as the full run. In an ensemble
(section 7) each member writes `budget.csv` in its own folder.

Example: `58_shelf_sediment_budget`.

## 4t. Shoreline trajectory and systems tracts

`[sequence]` measures the shoreline of the whole grid at the start and
at the end of every step and names the systems tract of the step.

```toml
[sequence]
file = "output/sequence.csv"   # optional, relative to the run file
still_move = 50                # m (default: half a cell side)
```

The sea is the water (nodes below sea level) joined, by the four
neighbours of each node, to water at the grid edge; water not joined to
it (a lake, a flooded valley cut off from the sea) counts as land, and
when no water touches the edge all water is sea. The shoreline is the
contour of sea level between the sea and the land (marching squares).
In each step:

- the shoreline move (m, + basinward: regression) is the land gained
  in the step divided by the mean length of the shoreline at the start
  and at the end;
- the relative sea-level change at the shoreline (m) is the change of
  sea level less the mean uplift of the step (the change of
  `TECTONICS`) at the sea nodes next to the land at the start.

The tract of the step follows from both:

| tract | code | when |
|---|---|---|
| FSST (falling-stage) | 1 | relative sea level falls |
| LST (lowstand) | 2 | it rises (or stands) and the shoreline moves basinward by more than `still_move`, after a forced regression |
| TST (transgressive) | 3 | it rises and the shoreline moves landward by more than `still_move` |
| HST (highstand) | 4 | it rises (or stands) and the shoreline moves basinward by more than `still_move`, after a transgression (or at the start) |

and a still shoreline keeps the tract of the step before (HST in the
first step). The rules are those of `strat_analysis.py`, which applies
them to the shoreline along one section. Where the tract changes, the
base of the step is a key surface: BSFR (basal surface of forced
regression) into an FSST; SB (sequence boundary) out of an FSST, with
MRS (maximum regressive surface) when the next tract is a TST; MRS into
a TST otherwise; MFS (maximum flooding surface) out of a TST.

Maps of each step in the result (section 5):

- `ACCOMMODATION`: the accommodation made in the step (m), the change
  of sea level less the uplift of the node;
- `A_TO_S`: the accommodation over the deposit of the step, where the
  step left 1 cm or more (0 elsewhere): above 1 the deposit did not fill
  what was made, below 0 it was built while accommodation was lost;
- `SYSTEMS_TRACT`: the code of the tract (table above) where the step
  left 1 cm or more, 0 elsewhere.

`sequence.csv` has a row per step:

```
step,time_ka,sea_level_m,rel_sea_level_change_m,land_area_km2,shoreline_length_km,shoreline_move_m,tract,key_surface
24,48,-2.000,0.022,84.3200,12.427,-14.8,FSST,
25,50,-2.000,0.022,84.3200,12.496,77.6,LST,SB
```

`time_ka`, `sea_level_m`, the land area and the shoreline length are at
the end of the step; the key surface is at its base (`"SB, MRS"` is
quoted). A step without a shoreline (all land or all sea) has no tract
(`-`, code 0). The log ends with the number of steps and the volume
deposited in each tract and the key surfaces with their times.

The measures do not change the run: the result is the same with
`[sequence]`, plus its maps. The section is part of the run file checked
by a restart (section 4q): the checkpoint keeps the tract so far and the
table, and the restart keeps the rows of `sequence.csv` up to the
checkpoint. In an ensemble (section 7) each member writes its own
`sequence.csv`.

Example: `60_shelf_systems_tracts`.

## 4z3. Exchange of sediment with a flow

Sheet flow and stream power take sediment from the bed and lay it down by the rules
below (`sedarch/core/exchange.py`). Channels do not use them yet. Slope
dispersion and the sediment moved by waves have the same mixing layer and
their own equations (sections 4z4 and 4z5).

Each sediment i has a mobility M_i. A load of L_i (m over the cell) fills
the part R = sum of L_i / M_i of the capacity C of the flow (Hirano 1971;
Parker 1991).

- **Erosion (R < C).** The top of the bed is a mixing layer, `mixing_depth`
  thick and well mixed. Each sediment leaves it in proportion to its share
  times its mobility, and sediment from below keeps the layer at its
  thickness. Mobile grains leave first, so the bed becomes coarser and
  protects what lies below (armouring). After the step the mixing layer is
  laid back as part of the deposit of the step.
- **Thin cover and bare rock.** Only loose sediment is mixed. Cover thinner
  than `mixing_depth` is mixed as a whole. When it is gone, the flow wears
  the basement away as it lies, so only rock that is really removed becomes
  sediment. Rock that contains grains with mobility 0 is not eroded by this
  rule. Limit: a cover of any thickness protects the rock completely until it
  is gone; partly exposed rock is not described.
- **Grains that cannot move** (mobility 0). They stay in the bed and cover
  their share of it, so that the flow takes up less of the other grains: with
  S_i the thickness of sediment i in a thin cover, the flow that goes down a
  path s fills sum of S_i (1 − exp(−M_i s)) / M_i + S_0 s of its capacity,
  S_0 being the thickness of the grains that cannot move. Cover that holds
  any of them is never used up and protects the rock. Such grains in the load
  settle first; the flow may then erode with the capacity that is left.
- **Deposition (R > C).** Each sediment settles in proportion to L_i / M_i
  (Fedele and Paola 2007). The least mobile grains settle first, so a
  deposit becomes finer down the flow.
- **Incision by stream power.** It takes the bed as it lies, without
  sorting, until the load fills the capacity.

```toml
[sediments]
diameters = [0.5, 0.1]
base_fractions = [0.4, 0.6]
mixing_depth = 0.1   # m, default
```

The default of 0.1 m is ASSUMED. Measured values are a few grain sizes for
gravel and the height of the bed forms for sand. Over a step of thousands of
years the bed may be reworked more deeply, but no value is known for that.
A thicker mixing layer sorts the bed more slowly and to a greater depth.

Limit: the equations of a mixing layer can become ill-posed. False
oscillations then appear, and their size depends on the grid. This happens
mostly where a bed erodes into finer sediment, but it can also happen while a
bed builds up and, with three grain classes, while it erodes into coarser
sediment (Chavarrías and others 2018). It does not happen if the mixing layer
is thin enough or thick enough. The exchange inside one cell is not affected;
a flow over many cells may be. Compare runs with another cell size and
another `mixing_depth` before you interpret patterns of grain size that are
only a few cells wide.

References: Hirano (1971); Parker (1991), doi:10.1061/(ASCE)0733-9429(1991)117:2(131);
Fedele and Paola (2007), doi:10.1029/2005JF000409; Chavarrías, Stecca and Blom
(2018), doi:10.1016/j.advwatres.2018.02.011.

## 4z4. Slope dispersion

`[[dispersion]]` is the diffusion of sediment down the slope
(`sedarch/processes/slope_diffusion.py`). It stands for the sum of creep,
wash, storms and small gravity flows over a long time (Flemings and Jordan
1989; Paola and others 1992). Several grain sizes are moved together, and
the mass of each is kept (Rivenæs 1992).

```toml
[sediments]
diameters = [0.5, 0.1]
base_fractions = [0.4, 0.6]
mobility_exponent = 0.3   # default (ASSUMED)
# mobility = [1, 2]       # instead: one value per sediment
mixing_depth = 0.1        # m, default (ASSUMED)

[[dispersion]]
diffusivity = 500         # m2/ka, of a size with mobility 1
level_curve = [[-60, 1], [0, 10], [20, 1]]

[[dispersion]]            # a second group, for the mud only
diffusivity = 200
mobility = [0, 1]
level_curve = [[-200, 1], [-30, 3], [0, 1]]
```

**Flux.** The volume of size i that crosses 1 m of width in 1 ka is

    q_i = K_i · F_i · slope            (m²/ka)

- F_i is the share of size i in the mixing layer, the top `mixing_depth` of
  the bed.
- K_i is the sum over the groups of `diffusivity` × `level_curve` ×
  `time_curve` × `map` × mobility M_i.
- M_i = (1 mm / diameter)^`mobility_exponent`. `diffusivity` is therefore
  that of 1 mm sand. With the default 0.3, a size ten times finer moves twice
  as easily. The default is ASSUMED. Rivenæs (1992) lets mud move 1.5 times
  as easily as sand, and in Eymard and others (2004) the two sediments
  differ 2 to 10 times, but neither gives diameters.

**Unit.** `diffusivity` is in m²/ka (1000 m²/ka = 1 m²/a). The old key
`factor` was described in m²/ka too, but its real diffusivity was 10000 times
larger. Files with `factor` still run: it is read as `diffusivity` = 10000 ×
`factor`, and the log says so.

**Bed.** The surface of a node changes by what comes in less what goes out.
Where it is eroded, sediment of the layers below enters the mixing layer with
their composition. Where it builds up, the deposit has the composition of the
mixing layer (Rivenæs 1992, eqs 6 to 8). Mobile sizes leave first, so a slope
that loses sediment becomes coarser. A node never gives more than it has.
The mixing layer is laid back in the deposit of the step. Nodes where nothing
moves are not mixed.

**Bare rock.** Sediment of any thickness protects the basement until it is
gone; a size that cannot move (K_i = 0) stays and goes on protecting it. Then
the rock is worn as it lies, by what the slope can still carry, in the
fractions of the basement (`base_fractions`, its map, or those of the bedrock
unit). Rock never enters the mixing layer, and only rock that is really
removed becomes sediment. Rock that holds a size that cannot move is not worn.

**Solution.** Finite volumes on the grid nodes, with closed edges. The new
surface is found implicitly, for all nodes at once. The level curve is
averaged over the heights between two nodes, and the composition and the map
are those of the higher one, where the sediment comes from (Eymard and others
2004). The sizes are then moved from the highest node down. This is done
twice per sub-step. Sea level is that of the middle of the sub-step. The
method is stable for any step and makes no new highs or lows; the step is
split so that K_i · dt / dx² stays at or below `[stability]
diffusion_number` (default 1), for accuracy. On a test coast of 8 × 8 km in
20 ka (cells of 100 m, the curve of example 04) the largest error was 0.03 m
at 1, 0.09 m at 4 and 0.005 m at 0.25.

**Limits**
- Diffusion does not describe single events, channels or turbidity currents.
- Unless groups have a `mobility` of their own, all sizes share one level
  curve, and the ratio of their diffusivities is the same at every depth.
- Hard rock has no slower rate of its own: bare rock is worn as fast as loose
  sediment of the same sizes, and the `erodibility` of a bedrock unit does not
  act on dispersion. Eymard and others (2004) add a largest rate of
  erosion; this is not done here.
- It gives smooth slopes. A sharp foreset comes from the level curve, and
  the curve acts only as finely as the cells show it: where it changes within
  5 m of height, cells that span 3 m of height or more are too coarse.
- `diffusivity` is an effective value for the cell size and the time span of
  a run. It is calibrated, not measured.

Tests: `validation/slope_diffusion_benchmarks.py`.

References: Flemings and Jordan (1989), J. Geophys. Res. 94(B4), 3851–3866;
Paola, Heller and Angevine (1992), Basin Res. 4, 73–90; Rivenæs (1992),
doi:10.1111/j.1365-2117.1992.tb00136.x; Eymard, Gallouët, Granjeon, Masson
and Tran (2004), doi:10.1002/nme.974.

## 4z5. Waves

`[[wave]]` brings waves from deep water to the shore and lets them move
sediment. They are simple and fast (`transport = "average"`): the waves
are computed once in a model step. `[wave_fronts]` `transport = "average"`
says this and is the default.

`sedarch/processes/wave_power.py`

```toml
[[wave]]
sources = [[270, 1.0, 8]]  # from the west, Hs 2 m, period 8 s
factor = 1                 # multiplies the height
sed_factor = 1             # default; 1: the published rates, 0: no sediment

[sediments]
diameters = [0.5, 0.2, 0.05]
roughness = [0.16, 0.0005, 0.000125]  # optional, k_s of each (m)
```

The waves are computed once in a model step, at its middle.

**Power.** Each source of significant height Hs (2 × amplitude × `factor` ×
`time_curve`) and period T enters from deep water and travels across the
grid along the rays of the wave field: the times of arrival, by fast
marching, bend them by refraction. Its power per m of crest is

    F = E c_g,   E = rho g Hrms² / 8,   Hrms = Hs / √2              (1)

with c_g and k from ω² = g k tanh(k h) (h: depth). Along the way

    dF/ds = −D_f − D_b                                              (2)

    D_f = rho f_w u_b³ / 4,   u_b = pi Hrms / (T sinh(k h))         (3)

(friction; Madsen 1994, eq. 9 of Lowe et al. 2005 with the dissipation factor
equal to the friction factor)

    f_w = 0.00251 exp(5.21 r^−0.19) for r > 1.57, 0.3 below,
    r = A / k_s,   A = u_b T / (2 pi)                               (4)

(Swart 1974, as given by Soulsby 1997, eqs. 60a and 60b). Soulsby's eq. 62a,
1.39 (A / z0)^−0.52 with z0 = k_s / 30, was not taken: for the reef flat
measured by Lowe et al. (2005: u_b 0.27 m/s, ω 1.00 1/s, k_w 0.16 m) it gives
f_w = 0.18 against the measured 0.28; Swart gives 0.28. k_s is
the roughness of the median grain of the top `mixing_depth` of the bed: 2.5 ×
its diameter (a flat bed of grains, Soulsby 1997), or its value of
`[sediments]` `roughness` (m, above 0, one per sediment). Use `roughness` for
beds rougher than their grains: for reef framework the measured roughness of
a reef flat is 0.16 m (Lowe et al. 2005). Eq. 2 is integrated through each cell
in Runge-Kutta steps of at most a tenth of F.

Breaking (Thornton and Guza 1983, inner surf zone):

    Hrms ≤ gamma h,   gamma = 0.42                                  (5)

Where the waves would arrive higher, the excess is lost in that cell (D_b).
The first cell of land takes all that is left. The power spent on the bed is
what came in less what left over the grid edges; the log gives both.

**Maps.** `WAVE_ERG_MAP` is D_f + D_b (W/m²) times a reference length of 100 m,
so in W/m, whatever the size of the cells; `WAVE_ERGVX_MAP` and
`WAVE_ERGVY_MAP` are its parts along x and y. `WAVE_HEIGHT` is the local Hs
(√2 Hrms after friction and breaking), the largest of all sources.

**Bed in motion.** The waves carry the composition of the top

    S = max(S_bio, S_surf)                                          (6)

of the bed. S_bio is `[sediments]` `mixing_depth` (default 0.1 m), the depth
mixed by burrowing animals: 9.8 ± 4.5 cm worldwide (Boudreau 1998). S_surf =
1.86 Hb tan β in cells where the waves break, with Hb the local Hs and tan β
the slope of the bed (Ferreira et al. 2000), and 0 where they do not break
(King 1951).

**Transport.** The slope terms of the energetics model of Bailard (1981,
eq. 11) carry each size down the slope of the bed:

    q_i = −K_i F_i grad z                                           (7)

    K_i = rho c_f [eps_B <|u|³> / tan² phi + eps_S² <|u|⁵> / W_i²]
          / ((rho_s − rho) g (1 − p_i))                             (8)

c_f = f_w / 2, eps_B = 0.21, eps_S = 0.025, tan phi = 0.63 (Bailard 1981),
<|u|³> = 4 u_b³ / (3 pi) and <|u|⁵> = 16 u_b⁵ / (15 pi) for the orbital
velocity u_b sin ωt. W_i is the settling speed of the size (Soulsby 1997,
eq. 102); finer grains than 0.0625 mm (the boundary of sand and silt,
Wentworth 1922) settle here as fast as grains of 0.0625 mm, since the slope
term holds only while u_b tan β / W is well below 1, which fails for mud. rho_s = 2650 kg/m³ and p_i the porosity of `[compaction]` at the
surface, or 0.4 without it (a well-sorted sand; Beard and Weyl 1973 give 0.28 to
0.42). F_i is the share of the size in the top S of the cell that the sediment
leaves. K is converted from m²/s to m²/ka. The sources add their K, each times
the `sed_factor` of its group (default 1: the published rates). Between two
cells the harmonic mean of their K is used; on land u_b = 0, so K = 0: the
waves carry nothing on to land and build no bed above the sea.

Eq. 7 is solved implicitly with the scheme of slope dispersion (section 4z4):
the surface at the end of a sub-step, then the sizes cell by cell from high to
low, with S as the mixing layer of each cell, its rock rule and closed grid
edges. A model step is split into sub-steps in which no cell changes by more
than 16 times its S (ASSUMED, for speed): on the former example 09 (until 29
December 2026) the bed is then within 7 % of the mean change of sub-steps of S,
at half the run time. One implicit step per model step is not enough: wet cells
could rise above the sea.

The sub-steps are also limited so that no cell sends out more than 64 times
its S in one sub-step (ASSUMED: a numerical limit, not a property of nature).
The limit is checked again in each sub-step, and the time left is split
further where a cell would send out more. Without it, a bed nearly flat under
a large K (mud in shallow water) passes many times its S through a cell in one
sub-step: the cell is made bare, its rock is worn for all it sends out, the
inflow fills it again, and the surface turns into a checkerboard over tens of
metres of worn rock (example 54, step 2). Against 16 times S, taken as
converged, one call with 64 times S is within 0.5 cm on example 54, step 2,
and within 2.1 cm (99 %) and 3.5 cm (largest) on a flat muddy bed under 1 m
waves. The limit costs time: examples 09, 18, 19, 22, 54, 57 and 58 run 4 to
25 times slower than without it, most where mud lies in shallow water, and
very strong waves can need 10⁵ sub-steps or more in a step.

Runs with "average" waves are reproducible: the same file gives the same
bytes. They are not reproducible to centimetres across numerical limits: the
small differences of one call grow over the steps, and whole runs with the
limit at 64 and at 16 times S end 0.3 to 4 m apart (99 % of the cells) on the
examples above. Compare runs made with the same version and settings.

**Limits**
- No onshore push of asymmetric waves (Bailard's <|u|² u> terms) and no
  longshore drift (`[wave_currents]`): the waves only carry sediment down the
  slope, faster where they are stronger.
- K is large: for sand of 0.2 mm under an orbital velocity of 0.5 m/s it is
  about 6e5 m²/ka, and for the finest grains (0.0625 mm) at 1 to 1.5 m/s
  3e8 to 2e9 m²/ka. Silt and clay are spread almost at once over the area the
  waves reach, and a bed without the onshore terms is planed down quickly.
- Friction is that of a flat bed of grains unless `roughness` is given; ripples
  are not known.

Tests: `validation/wave_power_benchmarks.py`.

## 4z5b. Longshore currents and drift

`[wave_currents]` (`sedarch/processes/wave_currents.py`; tests:
`validation/longshore_benchmarks.py`) adds the current that waves drive
along the shore when they break at an angle, and the sand it carries. The
waves are those of `[[wave]]` in the transport of the run; no second wave
model is used.

**Current** (Longuet-Higgins 1970). At the breaker line, with breaking height
H_b, depth h_b = H_b / γ_b, floor slope s and angle θ_b between crests and
contours:

```
v0 = (5 π / 8) (α / C) sqrt(g h_b) s sin θ_b                        (1)
```

Across the shore, X = h / h_b and V = v / v0:

```
V = A X + B1 X^p1    (0 < X < 1),     V = B2 X^p2    (X > 1)        (2)
A = 1 / (1 − 5P/2),  p1,2 = −3/4 ± sqrt(9/16 + 1/P)                 (3)
B1 = (p2 − 1) A / (p1 − p2),   B2 = (p1 − 1) A / (p1 − p2)
```

α = 0.41, C = `drag`, P = `mixing`.

**Drift** (CERC 1984, as given by Mil-Homens 2016, eq. 2.1), solid volume of
sand per second along a shore:

```
Q = k ρ sqrt(g) H_sb^(5/2) sin 2θ_b / (16 sqrt(γ_b) (ρ_s − ρ))      (5)
```

k = `transport_coefficient` (significant height), ρ = 1025, ρ_s = 2650 kg/m³;
the deposit takes 1 / (1 − p) times it, p the porosity of the class (of
`[compaction]` at the surface, else 0.4).

**The waves at the breakers.** The wave model gives the power per metre of
crest F, the direction of the crests and the wave speed at every cell. They are read where the waves begin to break (their depth limit; ASSUMED) and carried
shoreward along the rays; outside, a cell reads its own waves. The height
follows from F by shallow water theory, H_sb = (16 F sqrt(γ_b) / (ρ
g^1.5))^0.4, and the angle at h_b follows from Snell's law.

**Where the sand moves** (all ASSUMED). Contour direction and slope are those
of the bed smoothed with a standard deviation of 200 m. Q is shared across
the shore in proportion to eq. 2: a cell takes the part of the integral of V
(out to X = 4) within the depths h ∓ s d / 2 that it spans (d the cell
width); the cell next to land takes it from X = 0, so a surf zone narrower
than a cell is all in that cell. Elsewhere the upper of the two depths counts
as at least h / 2, and a cell whose upper depth is 4 h_b or more moves
nothing. Without these two bounds a hole in the bed, with steep sides, takes
a full share of the surf zone and is dug ever deeper. Drift aimed at land or
a closed edge turns along the other grid direction, or stops.

**The bed.** Only sand (0.0625 to 2 mm) moves. A cell sends the sand share of
its mixing layer (`mixing_depth`), and takes up what comes in in the same sub-
step, cell after cell along the current. Gravel and mud stay, and rock that
holds either is not worn. The balance of each
sediment is checked (eq. 6).

**Edges.** Over an open edge sand leaves as the
drift takes it. What comes in is said for each edge by `west_inflow`,
`east_inflow`, `south_inflow` and `north_inflow`:

| value | what comes in |
|---|---|
| `"none"` (default) | nothing: sand can only leave |
| `[0, 0.02, 0]` | a supply: m³/s of each sediment, pores included, long-term mean, as in the `sources` of a river. Sand only (0 for the others). `<edge>_inflow_curve` (by time, ka) multiplies it |
| `"continues"` | what a shore like that of the edge cells sends: sand of their mixing layer and, where that is not full, of the sand rock under it |

A supply enters whole, shared among the cells of the edge in proportion to
the drift that would come in there (or, where the drift runs out all along the
edge, to that; ASSUMED). What the drift cannot carry on stays at the edge.
Where the drift moves nothing at the edge nothing enters, and the log warns.
What came in stands under "in" in the balance of the run, and for each edge in
the log. With `[provenance]` the supply is a source of its own, `edge_inflow`.

With `"none"` the shore is worn back from the edge the drift comes from. The
wear reaches about sqrt(D t) into the grid (D the diffusivity of the shore;
Pelnard-Considère 1956), so in a short run a wide grid keeps it away from the
part that matters; a long run needs a supply. In the first cells at the edge
(the length of the smoothing, 200 m) the bed is worn too deep. `"continues"`
has no limit: once a little sand lies in the edge cells more comes in, and the
sum can be far above what the sources give. It is meant for short runs of a
uniform shore.

**Time.** Each source of waves drives the drift for all of a step; `sed_factor` of `[[wave]]` does not apply. The waves are computed once a step.

**Drift between cells and sub-steps** (numerical). Near the shore the drift
grows with depth, so that unevenness of the bed runs against it. The drift is
therefore taken at the faces between the cells with the flux of Godunov (1959;
LeVeque 2002, section 12.5), from the depths on both sides. The bed is solved
implicitly (linearly implicit Euler, Hairer and Wanner 1996, section IV.7), the
share of sand in each cell and sand that goes round between cells included.
Neither evening out of the shore nor bed forms limit the sub-step, and a
uniform beach stays uniform away from its edges. For accuracy no cell changes
by more than 5 % of its depth (at least 1 m; ASSUMED) in a sub-step. Every flux
leaves one cell and enters the next, so sand is kept whatever the error of the
solution. Bends of the shore still grow under waves that break at more than 45°
(Ashton and Murray 2006); sub-steps follow that growth up to 1000 a step
(ASSUMED), so in steps much longer than the time of growth such bends grow too
slowly. A step that would need more than 2 million sub-steps stops the run with
an error.

**Limits.** The breaking waves are those over the bed at the start of the step, however much the drift then changes it: take short steps. The deposit depends strongly on the smoothing length. The
current map is the time-weighted current over the bed at the start of the
step. The wave set-up, which would lower the slope and the current by some
12 % (Longuet-Higgins 1970, part 1, appendix 1), is not applied.

References: Ashton and Murray (2006), J. Geophys. Res. 111, F04011; CERC (1984)
Shore Protection Manual; Godunov (1959), Mat. Sbornik 47, 271–306; Hairer and
Wanner (1996), Solving Ordinary Differential Equations II; LeVeque (2002),
Finite Volume Methods for Hyperbolic Problems; Longuet-Higgins (1970),
J. Geophys. Res. 75, 6778–6789 and 6790–6801; McCowan (1894); Mil-Homens
(2016), thesis, TU Delft; Pelnard-Considère (1956), 4èmes Journées de
l'Hydraulique, 289–298; Wentworth (1922).

## 4z6. Rivers, lakes and deltas

A `[[channel]]` group without `event_period` and `event_duration` is a river
(`sedarch/processes/rivers.py`, `lakes.py`, `bends.py`; tests:
`validation/river_benchmarks.py`). A group with them is a turbidity current
(section 4z7).

**All the supply enters the model.** The sediment of a source row (m³/s of
each sediment, pores included) is the volume laid down, as a long-term mean
rate over the whole time, whatever the step length. What leaves over the
grid edges is written in the log at the end of the run, and so is what the
river took from the basement where it cut through all the layers (that
joins the load: laid + lost = supply + basement taken).

**Run files written before 22 Dec 2026.** The old river code added each
sediment rate × 3.1e6 s to the river every step, whatever the step length,
so the numbers of those files are one step's volume / 3.1e6 s. Convert them
to mean rates as value × 3.1e6 / (step_duration in s), with 1 ka = 1000 ×
365.25 × 86400 s (about 1e5 times smaller for steps of 10 ka). The examples
and case studies were converted on 22 Dec 2026 (a comment above `sources`
says so).

**Size of the river.** For a load of mean diameter d (of its sand and
gravel, at least 0.15 mm) and the water of the source in flood Q:

- sand (d < 2 mm): width, resistance and load in flood of the fit to 60
  measured sand-bed rivers (Wilkerson and Parker 2011, eqs. 21a, 40 and 42),
  with the transport law of Engelund and Hansen (1967);
- gravel (d of 2 mm or more): Parker et al. (2007, eqs. 10a, 35, 36, 37) with
  the transport law of Parker (1978). They use the median diameter of the
  bed surface; the model uses the mean of the load, an approximation.

Width follows from the water and d. Depth and slope (used for the sub-steps,
hollows, changes of course and bends) are those of the load in flood of
eq. 42 (gravel: eq. 37), of the water and d alone, or of the supply in flood
(below) where that is larger. Outside
the measured rivers (sand: 12 to 21 600 m³/s, 0.094 to 0.5 mm; gravel: 2.7 to
5440 m³/s, 27 to 167.5 mm) the log says the law is an extension.

**Flood share.** Rivers do their work in floods. I is the share of the time
in flood. It is set by the water, not by the sediment: `flood_share`, or else
0.1, the median flood intermittency of 201 gauged rivers (Hayden, Lamb and
McElroy 2021, doi:10.1029/2021GL092598). Their 5 to 95 per cent range is
0.0064 to 0.73 (sand beds: median 0.16, gravel beds: 0.092, not told apart
within their uncertainty), so give `flood_share` where the river is known.

The load in flood that enters is the supply of sand and gravel / I. The river
carries what its slope allows: fed less, it takes up its bed (with no supply
it only erodes); fed more, it raises and steepens its bed. All of the supply
enters in either case. Where supply / I is above the load of eq. 42 (gravel:
eq. 37) the log says so once per source.

**Bed.** Along its course the river raises or lowers its bed until it can
carry its load (eq. 5 of Paola et al. 1992, solved implicitly). Where it lays
sediment, each size takes a share in proportion to its settling speed times
its share of the load; where it erodes, it takes what the layers hold. Mud
(finer than 0.062 mm) is not part of the bed load; on land `mud_with_sand`
parts of mud are laid with each part of sand and gravel, as long as there is
mud (Parker et al. 2008).

**Sea and lakes.** At the mouth the load spreads in the water. After the
water has crossed an area A, the share of a size still carried is
exp(−w A/Q), w its settling speed (Soulsby 1997); cells take it in the order
of their distance from the mouth, and nothing is laid above the water level.
A lake is a hollow deeper than the river; its level is that of its lowest
outlet (priority flood, Barnes et al. 2014), and what it does not keep goes
on from the outlet. Shallower hollows are crossed.

**Course and change of course.** The river takes the steepest way down from
the source. The way down may have any direction: at each cell it is that of
the steepest of the eight triangles between the cell, a neighbour across a
side and one across a corner (Tarboton 1997, doi:10.1029/96WR03137). The
course goes to the one of the two neighbours that keeps it nearer to this way
over its whole length (method D8-LTD, Orlandini et al. 2003,
doi:10.1029/2002WR001639), so a river does not turn to the lines of the grid. It
keeps its course until the bed of a cell on it has risen by
`avulsion_depths` channel depths (Mohrig et al. 2000); then it takes the
steepest way again. Below a lake it also takes it again from where the kept
course would meet its new course above the lake: the river passes no cell
twice. The course never leaves the grid over the edge beside
its source (two cells or fewer away, ASSUMED). A step of the run is split so
that no cell rises by more than one depth in a part, and one part lays down
no more than 4 H Δ² max(1, B/Δ) (Δ the cell side, B the width). Several
sources are taken in turn, in an order that changes from step to step.

**Mouth.** A bar grows in front of a river mouth until the water over it is
less than 0.4 of the depth of the channel; then the flow goes round it and the
channel forks (Edmonds and Slingerland 2007). Each time the mouth has moved on
by `mouth_bar_widths` channel widths (one cell at least, ASSUMED), the river
leaves its course at the fork, the last land cell when the course was taken,
and takes the steepest way from there. The default, 10, is the mean of 10
river-dominated deltas (Wright et al. 1974, as given by Fagherazzi et al.
2015); simulations gave 3.5 to 12. Only the way the river has built itself
counts, not a mouth moved by the sea level, waves or tides. The arms carry the
water in turn and start at the same fork (ASSUMED).

**Bends.** With `bank_migration` above 0 the centre line of the course moves
by the bend law of Howard and Knutson (1984) in the form of Ikeda, Parker and
Sawai (1981): the bank moves at k B (B C) minus 2.5 times the same weighted
over the river upstream (weight exp(−2 C_f ξ / H)), C the curvature; the
rate falls as the sinuosity^−2/3 and the depth grows as its 1/3 power. A loop
that comes back to within one width of itself is cut off. The first 20
widths of the course are held straight and the rate grows to its value over
the next 20. `old_bank_speed` slows the bank in ground the river has not yet
reworked.

| Key in `[[channel]]` | Meaning |
|---|---|
| `factor` | water of every source times this (0: the group is off) |
| `sources` | one row per source: x (m), y (m), water in flood (m³/s), then the supply of each sediment (m³/s, pores included, long-term mean) |
| `time_curve` | the water through time, times `factor` |
| `flood_share` | share of the time in flood, above 0 to 1; default 0.1 (above) |
| `mud_with_sand` | parts of mud laid on land with each part of sand and gravel; default 1 (ASSUMED, Parker et al. 2008) |
| `avulsion_depths` | rise of the bed, in channel depths, at which the river changes course; default 0.8 (Mohrig et al. 2000) |
| `mouth_bar_widths` | distance a mouth moves before the river goes round its bar, in channel widths, above 0; default 10 (Wright et al. 1974) |
| `bank_migration` | k, the share of the width the bank moves per year in a bend with B C = 1; default 0 (no bends). Sylvester et al. (2019) give about 0.04 to 0.13 per year for the Juruá, one of the fastest rivers known; a smaller value is the safer start |
| `old_bank_speed` | speed of the bank in ground not yet reworked by the river, as a share of the speed in its own deposits, 0 to 1; default 1 |

Limits: deltas are round (no levees or cohesive banks); a river crossing a
fault scarp cuts it at once (eq. 4 is for loose sediment); a course is at
least one cell wide; bends are not drawn finer than a cell; tides, waves at
the mouth, plumes and evaporation are not part of the rivers (waves and
dispersion act on the delta as their own processes).

References: Barnes, Lehman and Mulla (2014), doi:10.1016/j.cageo.2013.04.024;
Edmonds and Slingerland (2007), doi:10.1029/2006JF000574; Fagherazzi et al.
(2015), doi:10.1002/2014RG000451;
Engelund and Hansen (1967); Howard and Knutson (1984),
doi:10.1029/WR020i011p01659; Ikeda, Parker and Sawai (1981),
doi:10.1017/S0022112081000451; Mohrig et al. (2000), doi:10.1130/0016-7606(2000)112<1787:IAAAFF>2.0.CO;2;
Paola, Heller and Angevine (1992), doi:10.1111/j.1365-2117.1992.tb00145.x;
Parker (1978), doi:10.1017/S0022112078002487; Parker et al. (2007),
doi:10.1029/2006JF000549; Parker et al. (2008),
doi:10.1111/j.1365-3091.2008.00962.x; Soulsby (1997); Sylvester, Durkin and
Covault (2019), doi:10.1130/G45608.1; Wilkerson and Parker (2011),
doi:10.1061/(ASCE)HY.1943-7900.0000352.

## 4z7. Turbidity currents

A `[[channel]]` group with `event_period` and `event_duration` (both above 0)
is a turbidity current: a short flow under water, one every `event_period`,
lasting `event_duration` (`sedarch/processes/turbidity.py`; tests:
`validation/turbidity_benchmarks.py`). The events of a step are
floor(t_end / event_period) − floor(t_begin / event_period), t from the start
of the run; each source of the group has its current in each of them.

**The current.** It is layer-averaged (thickness h, velocity U, volume
concentration C_i of each size, mean turbulent kinetic energy K, width B) and
steady: the four-equation model of Parker, Fukushima and Pantin (1986),
integrated down a path, with for several sizes and a changing width

```
d(UhB)/dx      = e_w U B                                          water
d(U C_i h B)/dx = B D_i,   D_i = w_i (F_i E_i − r0_i C_i)         each size
(h/U) dU/dx    = [Ri S − e_w (1 + Ri/2) − u*²/U² − R g h ΣD_i / (2U³)
                  + Ri (h/B) dB/dx] / (1 − Ri)                    momentum
dK/dx          = [e_w (1 − Ri) U²/2 + u*² − e_w K − β K^1.5/U
                  − R g h Σ w_i C_i / U − R g h ΣD_i / (2U)] / h    energy
```

Ri = R g ΣC_i h / U², R = 1.65, S the slope, w_i the settling speed
(Soulsby 1997), F_i the share of size i in the bed, u*² = α K with α = 0.1,
e_w = 0.00153 / (0.0204 + Ri), r0 = 1 + 31.5 (u*/w)^−1.46 (u*/w taken not
below 5, ASSUMED) and β = [e_w (1 − Ri − 2c/α)/2 + c] / (c/α)^1.5, c the bed
friction `drag`. The entrainment of sand and coarser sizes (0.062 mm and up)
is that of Garcia and Parker (1993):
E = A Z⁵ / (1 + A Z⁵/0.3), A = 1.3·10⁻⁷, Z = (u*/w) Rp^0.6,
Rp = √(R g d) d / ν. Their data cover Rp of about 1.2 to 37: gravel is an
extension, and it is taken up far more readily than is likely.

**Mud** (finer than 0.062 mm) is cohesive and erodes by the law of
Partheniades (1965) in the form of Ariathurai and Arulanandan (1978):

```
E_m = M (τ_b / τ_c − 1)   for τ_b > τ_c, else 0        [kg m⁻² s⁻¹]
τ_b = ρ u*²                                            [kg m⁻³ · m² s⁻² = Pa]
```

ρ = 1000 kg/m³. E_m over the density of the grains (2650 kg/m³) is a volume of
grains per area and time (m/s), the unit of w_i E_i, so that for mud
D_i = F_i E_m / 2650 − k w_i r0_i C_i (k: below). A bed of mud and sand gives each size its
share F_i by mass (ASSUMED; there is no mud share at which the whole bed turns
cohesive). The basement is loose sediment to a current: its mud erodes by the
same law with the same τ_c and M; a mudstone or a consolidated clay is
stronger than that.

**Settling of mud.** Mud settles whatever the stress, but what has just
settled is loose, and the current takes it up again:

```
E_l = M_l (τ_b − τ_l)   for τ_b > τ_l, else 0          [kg m⁻² s⁻¹]
k   = max(0, 1 − E_l / (2650 S)),   S = Σ w_i r0_i C_i over the mud sizes
```

k is the share of the settling mud that stays, the same for each size
(ASSUMED). So mud comes to rest where the current is weak or carries much of
it, and passes on where the current is strong. That mud settles and is eroded
at the same time, without a critical stress for deposition, is the view of
Sanford and Halka (1993), Winterwerp (2007) and Winterwerp et al. (2012);
other laboratory work finds a critical stress for deposition of 0.03 to
0.06 Pa (Ha and Maa 2009). Both leave little mud under a stress well above
0.1 Pa. τ_l = 0.10 Pa and M_l = 0.09 kg N⁻¹ s⁻¹ are the values for the mud of
one lake (Lake Apopka, Florida; Mehta, Coastal Wiki, eq. 32), ASSUMED for
other mud, and are not keys. In clouds in basins and at the ends of currents
all mud settles.

Mud in the sea often settles in flocs, faster than its single grains. The
settling speed follows from the diameter alone (Soulsby 1997), so a floc is
stated today by the diameter of the quartz grain that settles as fast (1 mm/s:
0.036 mm). Mud ends at 0.062 mm, 3 mm/s. Every process then takes that
diameter.

The defaults, τ_c = 0.7 Pa and M = 7·10⁻⁵ kg m⁻² s⁻¹, are ASSUMED: the
geometric middle of the ranges 0.1 to 5 Pa and 10⁻⁵ to 5·10⁻⁴ kg m⁻² s⁻¹
that Winterwerp et al. (2012) give as typical of the literature. The papers
of Partheniades and of Ariathurai and Arulanandan were not read. Both values
vary widely from mud to mud: give your own where you know them.

Extensions to the papers, all ASSUMED: the term in dB/dx (conservation in a
layer of varying width); several sizes, each with its own flux and terms
summed; near Ri = 1 the current jumps at Ri = 0.95 to the subcritical state
with the same water, sediment and momentum.

**Slow currents** (Ri above 1). Their thickness is set from downstream, by the
balance of momentum solved from the end of the path up,

```
d(U² h B + g' h² B / 2)/dx = g' h B S − u*² B + (g' h² / 2) dB/dx,   g' = R g ΣC_i
```

while water, sediment and K are carried down the path; the two are repeated
until they agree to 1 % (at most 20 times; where they do not agree by then the
last is taken). On a constant slope this tends to
Ri S = u*²/U² + e_w (1 + Ri/2). A current whose turbulence has died takes up
nothing more and only settles (ASSUMED: friction c U²).

**Spill over banks.** Where there is ground on both sides, within the width of
the current (at least one cell), that rises more steeply across the path than
the path falls, a current thicker than the bank spills. Per metre of bank

```
q = (2/3)^1.5 √g' E^1.5,   E = h − bank + (U sin a)² / (2 g')
```

leaves (critical flow over a broad crest), the last term only at the outer bank
of a bend by the angle a. It comes from the layer above the bank: that share of
the water, and of each size the share in that layer by the profile of Rouse
(1937; bed level at 0.05 h, ASSUMED). It keeps its speed and goes on as a
current of its own, by its own way, and may divide again; parts whose ways meet
join. Both parts must hold at least 5 % of the load of the event (ASSUMED);
smaller spills are gathered along the bank until they do. Nothing spills to
where there is no water beyond the bank. The rate is an upper
bound where water stands over the bank already, so on straight reaches a
current probably loses its top too early. A channel narrower than about a cell
is not on the map: nothing spills there.

**Inflow.** The source gives the water and the sediment discharge (m³/s of
grains, without pores). K starts at c_D U²/α. Without `source_thickness` the
thickness is that of Ri = 0.2 (ASSUMED); without `source_width` the width is
one cell. The sediment must be at most 0.3 of the volume (ASSUMED). A source
that is not under water sends no current.

**Water depth** (ASSUMED rules). A current under water is not thicker than
the water over it.

- At the source: an inflow thicker than the depth H is made H thick and
  widened from w to w (h / H)^1.5, at the same discharges and Richardson
  number; the log says so once. A source never widens beyond the longer side
  of the grid: where that would be needed, the source's first current stops
  the run with the file and line of `sources`, and a later one (the water over
  the source has become shallower, for example under its own deposit) does not
  form, as at a dry source. Its water and sediment are then not supplied.
- Along the path: where the current is as thick as the water it takes up no
  water (e_w = 0) and spreads to the width Q / (U H) at the same fluxes. It
  ends where that is wider than the longer side of the grid, or at ground at
  the sea surface.

**Ground that rises** (ASSUMED, from an energy balance without losses). A
current runs at most U²/(2g') + h/2 = h (1 + 1/Ri) / 2 up from the lowest
ground it has passed, with g' = R g ΣC_i: at higher ground it ends and what it
carries settles. A current therefore does not climb out of a hollow deeper
than this that it or an earlier one has worn; it fills it.

**Path.** The steepest way down from the source, straight on where the floor
is flat; a hollow shallower than the inflow thickness is crossed. The path is
taken anew from the source once deposit or erosion has changed the bed of a
cell of it by half the inflow thickness (ASSUMED), and at the start of a
(sub-)step in which other processes or the tectonics have changed the
surface. The current spreads at `spreading_angle` to each
side where the ground lets it and follows a valley narrower than that, the
valley walls being the ground above the top of the current.

**Bed.** Each cell of the path gets, over the event, what the sediment flux
loses between its upstream and downstream side, divided by 1 − porosity
(`[compaction]` initial porosity where given, else 0.4), across the width of
the current. Erosion takes from the layers size by size; where they lack,
from the basement, which gives its own mixture, and what the current does not
take stays as a layer. Ground above the top of the current gets nothing, and no
cell is laid higher than that top: what finds no room there stays in the
current and settles farther on, so no current builds its bed above the water.
Rock of a `[[bedrock_unit]]` of `erodibility` 0
gives nothing: a current takes the deposits on it and, where it is bare,
nothing; other values of the factor do not change what a current takes.

**End.** The current ends where it has died (K or U near 0), in a hollow too
deep to cross, at ground it cannot run up, where it no longer fits in the
water, or at the edge of the grid. Only what it carries over the edge leaves
the model.

- In a closed basin it makes a cloud. The cloud of a size with settling speed w
  loses water at w A, A its area at its top, so its top rises at Q/A − w until
  the event ends or it reaches the sill. All that settles is laid in the cloud:
  nearest the entry first, the coarse first (as at a river mouth, section 4z6),
  the rest in proportion to the depth of the cloud. When the cloud is full,
  what does not settle goes on over the sill as a current of its own, if it is
  at least 5 % of the load of the event (else it stays; ASSUMED). The current is
  held by the level at half the event (ASSUMED). Currents that end in the same
  basin share one cloud.
- On open ground it settles around the end up to the top of the current, and
  what is still in the water then over the sea floor around in proportion to
  the depth of the water left above the new bed (ASSUMED).

The log gives, per source, the volumes supplied, eroded, laid down (of it in
closed basins and around ends on open ground) and lost over the edges.

**Many events.** Events are applied together only while the bed changes by
less than a tenth of the current's thickness (ASSUMED); with many events per
step the run takes longer in proportion. Where the path is near a change (a
deposit at a source nearing the sea surface, a strongly eroding open slope)
the result depends on how the events are grouped, by tens of percent.

The same holds where the current divides over its banks. Which way it divides
depends on small differences of the bed, so over several events a change of the
starting bed by a millionth of a metre can change the volume of the bed change
by about 30 % (a strong source in shallow water, benchmark 13; without
division the parts of the events matter by less than 5 %). Take such a run as
one of several likely outcomes, and compare runs by their pattern, not cell by
cell.

**Cell size.** What goes over a bank depends on how well the cells show the
channel: on the map of Navy Fan (example 13) the same muddy current left 0.8,
2.5 and 10.5 million m³ on the upper fan with cells of 500, 250 and 125 m. Try a finer grid before the shares are
read as numbers.

| Key in `[[channel]]` | Meaning |
|---|---|
| `event_period` | time between events (ka), above 0 |
| `event_duration` | length of an event (s), above 0 |
| `sources` | one row per source: x (m), y (m), water discharge (m³/s), then the discharge of each sediment (m³/s of grains) |
| `factor` | water and sediment of every source times this (0: the group is off); default 1 |
| `time_curve` | water and sediment through time, times `factor` |
| `drag` | bed friction c_D*, 0.001 to 0.03; default 0.004 (the value of Parker et al.'s example) |
| `spreading_angle` | half angle of spreading where unconfined, degrees, 0 to 45; default 5 (ASSUMED) |
| `source_width` | width of the inflow (m); default one cell; wider where the inflow would not fit in the water |
| `source_thickness` | thickness of the inflow (m); default from Ri = 0.2; at most the water depth |
| `mud_critical_stress` | τ_c of mud (Pa), above 0, at most 100; default 0.7 (ASSUMED) |
| `mud_erosion_rate` | M of mud (kg m⁻² s⁻¹), 0 to 0.1; default 7·10⁻⁵ (ASSUMED); 0: the mud of the bed is not eroded (mud that settles is still taken up again) |

A wrong or missing value stops the run with the file, the line and the key.

Note on the discharges: a source is a flow through `source_width` times a
thickness that must fit in the water. A large water discharge with little
sediment (say 10⁶ m³/s holding 1 m³/s of sand) asks for a current kilometres
thick and is refused; real turbidity currents are concentrated far more
(0.1 to some percent of sediment).

Limits: the current is steady (no head, no build-up or waning), builds no
levees of its own shape, no Coriolis force and no plunging from a river mouth; bedforms do not
change the friction; mud forms no flocs on its way; the basement cut by a current is not hard rock, except
that rock of `erodibility` 0 is not cut at all.

References: Ariathurai and Arulanandan (1978), J. Hydraul. Div. ASCE 104,
279-283 (not read); Garcia and Parker (1993), J. Geophys. Res. 98, 4793-4807;
Ha and Maa (2009), Mar. Geol. 265, 120-129 (summary read); Lamb, Toniolo and
Parker (2006), Sedimentology 53, 147-160 (abstract read); Mehta, Sediment
deposition and erosion processes, Coastal Wiki (read December 2026); Parker, Fukushima and Pantin (1986), J. Fluid Mech. 171, 145-181;
Partheniades (1965), J. Hydraul. Div. ASCE 91, 105-139 (not read); Reece,
Dorrell and Straub (2024), Nat. Commun. 15, 2075; Rouse (1937), Trans. ASCE
102, 463-543 (not read); Sanford and Halka (1993), Mar. Geol. 114, 37-57
(summaries read); Soulsby (1997); Toniolo, Lamb and Parker (2006),
J. Sediment. Res. 76, 783-797 (abstract read); Winterwerp (2007), Proc. Mar. Sci. 8, 209-226
(first page read); Winterwerp et al. (2012), J. Geophys. Res. 117, C10036.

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
  <ny rows of nx values>
SED2 = ...
[TECTONICS = ...]
[FAULT_THROW = ...]             ! models with faults
[FAULT_BURIED = ...]            ! with stack_thrusts (0)
[FLEX_DEFLECTION, THERMAL_SUBS] ! with flexure, thermal subsidence (0)
[SALT_THICKNESS, SALT_ROOF]     ! with salt (m)
[EROSION, EXHUMATION]           ! with [maps] erosion = true (0)
[every other map of the steps]  ! 0: no value yet (see below)

TIME = 20                       ! then once per step
SEALEVEL = ...
SURFACE_P20 = ...
SED1 = ... SEDn = ...
[WAVE_ERG_MAP, WAVE_ERGVX_MAP, WAVE_ERGVY_MAP]               ! with waves (W/m)
[WAVE_CUR_VX_MAP, WAVE_CUR_VY_MAP]                          ! with wave currents (m/s)
[WAVE_HEIGHT]                                               ! with waves (m, root mean square)
[SFLOW_DISCHARGE_MAP, SFLOW_DEPTH_MAP]                      ! with sheet flow (m3/s, m)
[WAVE_BED_SPEED]                                            ! with a bed_speed_curve (m/s, of the significant height)
[TURBIDITY_MAP]                                             ! with a clarity_curve or a clastic_rate rule (m/ka)
[PELAGIC_MAP]                                               ! with pelagic rain (m)
[SLOPE_FAILURE_MAP]                                         ! with slope failure (m, - scar, + lobe)
[EXPOSURE_MAP, KARST_MAP]                                   ! with karst (ka above the sea, m dissolved)
[CEMENT_MAP]                                                ! with cementation (m cemented)
[TIDE_VELOCITY_MAP]                                         ! with tides (peak m/s)
[TOC_MAP, OXYGEN_MAP]                                       ! with organic matter (wt %, 0-1)
[BEDROCK_UNIT_MAP]                                          ! with bedrock units (unit at the top of the rock)
[PROV_<NAME>]                                               ! with [provenance], one per source (0-1)
[FACIES]                                                    ! with [[facies]] (class of the deposit, 0 none)
[ACCOMMODATION, A_TO_S, SYSTEMS_TRACT]                      ! with [sequence] (m, ratio, tract code 0-4)
[TECTONICS]                                                 ! when present
[FAULT_THROW = ...]
[FLEX_DEFLECTION = ...]         ! with flexure (m, + down, since the first run)
[THERMAL_SUBS = ...]            ! with thermal subsidence (m, + down)
[SALT_THICKNESS, SALT_ROOF]     ! with salt (m)
[FAULT_BURIED = ...]            ! with stack_thrusts (m)
[EROSION, EXHUMATION]           ! with [maps] erosion = true (m)
[HORIZON_SHIFT = ...]           ! with compaction, lateral motion or fold_layers, last step only
[HORIZON_DX, HORIZON_DY]        ! with lateral motion of faults (m), last step only
[BACKSTRIP_THICKNESS, BACKSTRIP_SUBSIDENCE] ! with [backstrip] (m), last step only
[CEMENT_FRACTION = ...]         ! with [cementation] (0-1), last step only
[NET_TO_GROSS, NET_THICKNESS, CONNECTED_FRACTION] ! with [[facies]] (0-1, m, 0-1), last step only
[NET_BODY = ...]                ! with [[facies]] (body rank per step), last step only
```

Every map of the steps is in the initial state too, from the first layer
on: a map the run writes in its steps and that has no value at the start
(waves, sequence, facies and the like) is
written there as 0, which means "no value yet". The parts of each source
(`PROV_<NAME>`) are of the deposit, as `SEDn`, and are not written there;
nor are the records of the last step only. With `continue_from` the maps
are added to the last layer of the earlier result, the start of the run,
with the values that layer had in the earlier result where it had them.
Within a layer the order of the maps may differ between versions: read
them by name.

- One block per time step; block k is layer k of the stratigraphy. The surface
  is the surface at the end of the step; `SEDi` is the fraction of sediment
  type i in the deposit of that step.
- Grids are written as ny rows, south row first.
- In a text result the surfaces (`BATHYMETRY`, `SURFACE_<time>`) have 9
  significant digits, which keep the 32-bit value exactly; `SED<i>` have 3
  decimals.
- A result that is cut off is refused: the last step must hold the records of
  the steps before it, and a text file must end with a line end. If only the
  map of a process is missing in the last step there is a warning, because a
  later stage of a run may leave that process out. A file cut after its last
  complete step, where only the maps written once at the end are missing,
  cannot be recognised.
- Surfaces are written without the tectonics: a surface lies at its values
  plus the `TECTONICS` of its step, whatever the `[structure]` order.
- `FAULT_THROW` is the vertical displacement of all faults in that step (m,
  + up; summed over its sub-steps), already included in `TECTONICS`.
- `FLEX_DEFLECTION` and `THERMAL_SUBS` are the cumulative flexural
  deflection and thermal subsidence (m, positive down) at the end of the
  step, already included in `TECTONICS` (section 4b).
- `BEDROCK_UNIT_MAP` (with `[[bedrock_unit]]`): the unit at the top of
  the rock at the start of the step's transport (1, 2, ... in file order;
  0 below all bases; section 4l).
- `PROV_<NAME>` (with `[provenance]`; one per source, in the order of
  the sources): the part (0 to 1) of the deposit of the step from that
  source; `SED<i>` are summed over the sources (section 4o).
- `FACIES` (with `[[facies]]`): the class (1, 2, ... in file order; 0
  none) of the deposit of the step. After the last step `NET_TO_GROSS`,
  `NET_THICKNESS`, `CONNECTED_FRACTION` (maps) and `NET_BODY` (one grid
  per step, as `CEMENT_FRACTION`): section 4p.
- `ACCOMMODATION`, `A_TO_S` and `SYSTEMS_TRACT` (with `[sequence]`):
  the accommodation made in the step, its ratio to the deposit of the
  step and the systems tract of the step where it left 1 cm or more
  (section 4t).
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
  apart from the surface as the faults folded it (section 4); folding
  raises horizons as well as lowering them, so it may be negative. The
  result does not record `fold_layers`: the export takes a negative value
  as folding and keeps the shift as it is; with compaction alone (never
  negative) it keeps the estimated part after an earlier step (section 6,
  ParaView series) at 0 or more.
- `HORIZON_SHIFT` (with compaction; grids, one per time step, written once
  after the last step): how far (m) each surface of the result sank, from
  when it was written to the end of the run, as the sediment below it
  compacted. A horizon at the end of the run lies at its surface plus the
  `TECTONICS` of the last step (the whole movement of the run: the
  surfaces are written without it) less its `HORIZON_SHIFT`, then cut by
  the later
  surfaces. Where erosion cut a surface, its shift stops growing (the later
  surfaces mark the horizon there). The export (section 6) applies it.
  With lateral motion of faults it is also written, as the surface written
  less the horizon that lies at the node at the end of the run (moved
  there with the columns; either sign), so the same rule gives the
  horizons.
- `HORIZON_DX`, `HORIZON_DY` (with lateral motion of faults; written with
  `HORIZON_SHIFT`): how far (m, x east, y north) the deposit of each step
  that lies at a node at the end of the run has moved since it was
  written. Its composition is the `SED<i>` of its step at the node it was
  written at, (ix, iy) less the offset in cells. The export,
  `continue_from`, the example scripts and the GUI Check tab apply it.
- `BACKSTRIP_THICKNESS`, `BACKSTRIP_SUBSIDENCE` (with `[backstrip]`;
  grids, one per time step of the run, the initial block not counted,
  written once after the last step): the decompacted thickness of the
  deposit at the end of each step and the tectonic subsidence since the
  start of the run (m, positive down; section 4k). `continue_from` does
  not carry them on: a continued run backstrips its own steps, with the
  layers of the earlier run in the column.
- `CEMENT_FRACTION` (with `[cementation]`; grids, one per time step of the
  run, the initial block not counted, written once after the last step):
  the cemented part (0 to 1) of what is left of the deposit of each step
  at the end of the run (`SED<i>` gives each layer as it was laid down).
  `continue_from` rebuilds the columns from the `SED<i>` of the result, so
  the cement of earlier steps is not carried on.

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

## 6. Export for ParaView, NetCDF, reservoir and mapping programs

A result can be exported at the end of a run (`export = ["output/x.pvd", "output/x.nc"]` in the run file). The output name chooses the format (`sedarch/io/result_export.py`):

| Name | Contents |
|---|---|
| `x.pvd` | ParaView time series (open `x.pvd` in ParaView). One VTK structured grid per written time step in the folder `x_vts/` (`x_0000.vts`, ...) with the layers deposited until then, the surfaces eroded by the surfaces written up to that step; and one sea-level plane per step (`x_sea_0000.vts`, ...). With `export_every`, every n-th step and the last one |
| `x.vts` | VTK structured grid of the final state (all layers) |
| `x.nc` | NetCDF, classic 64-bit offset format (CDF-2), CF-1.8 attributes; all time steps in one file |

The surfaces of a result are written without the tectonics (section 5).
Every exported horizon is placed at its position at the end of the step
shown: raised by the `TECTONICS` of that step at its node (the last step
for `.vts`, the NetCDF `horizon` and the reservoir and mapping formats;
step t for the grid of step t in the `.pvd` series), in the frame of
`SEALEVEL`. Erosion between horizons is found before that, since each
column moves as a whole. With lateral motion `TECTONICS` stays with the
grid (the plate under the moving ground) and is added at the node. A
result without `TECTONICS` (no structure) is exported as written. Only the
NetCDF `surface` variable keeps the surfaces as written, without
`TECTONICS`.

VTK grids (XML, appended raw binary, little-endian):

- Points are the grid nodes in world coordinates (`XORIGIN`, `YORIGIN`, `ROTATION` clockwise, `CELLSIDE`; double precision); the k-th layer of points is surface k (k = 0: bathymetry), eroded by the later surfaces (and lowered by `HORIZON_SHIFT` with compaction; for the state at an earlier step, by the part of the shift that came before it), raised by the `TECTONICS` of the step of the grid. Point data: `ELEVATION`.
- Cell k lies between surfaces k and k + 1 and holds the layer deposited in step k + 1. Cell data: every per-step map of the result (`SED1`…, `TECTONICS`, `WAVE_*_MAP`, …), each the mean of the four node values; `THICKNESS` (m), `DEPOSITION_TIME` (ka), `LAYER` (1, 2, ...); with sediment fractions, `DOMINANT_SED` (1 = SED1, ...; 0 = none) and `MEAN_DIAMETER` (fraction-weighted mean of `SED_DIAMETERS`, mm). Layers removed by erosion have `THICKNESS` 0 (use a ParaView *Threshold* on `THICKNESS` > 0 to hide them).
- Time step 0 (before the first step) is the bathymetry as one layer of flat cells holding the base fractions.
- Field data: `TIME` (ka) and `SEALEVEL` (m).

NetCDF (`x.nc`), dimensions `x`, `y` (nodes) and `time`:

| Variable | Dimensions | Contents |
|---|---|---|
| `x`, `y` | `x`, `y` | distances along the grid rows/columns from the grid origin (m) |
| `time` | `time` | time of each step (ka) |
| `x_world`, `y_world` | `y, x` | world coordinates of the nodes (m) |
| `sealevel` | `time` | sea level (m) |
| `surface` | `time, y, x` | surface written at the end of the step (step 0: bathymetry), not eroded, without `TECTONICS` (its elevation at that time is `surface` + the `TECTONICS` of the step) |
| `horizon` | `time, y, x` | the same surface eroded by all later surfaces, lowered by `HORIZON_SHIFT` and raised by the `TECTONICS` of the last step (final stratigraphy, where it lies at the end of the run) |
| `thickness` | `time, y, x` | final thickness of the layer deposited in the step (step 0: 0) |
| `SED1`, …, other maps | `time, y, x` | the per-step maps of the result, unchanged; missing values are NaN (`_FillValue`) |

Global attributes: `title`, `cellside`, `xorigin`, `yorigin`, `rotation`, `sed_diameters`. ParaView opens the file with its *NetCDF Reader* (CF): a 2D grid in grid coordinates with all variables and one time step per step (choose that reader if ParaView offers another one); other programs (Python `xarray`/`netCDF4`/`scipy`, QGIS, ...) read it as well.

### Reservoir and mapping formats (`.grdecl`, `.zmap`, `.cps`, `.csv`, `.xyz`)

These hold the final state: the layers and horizons as they lie at the end
of the run (`sedarch/io/result_export.py`). Horizon k is the surface
written at the end of step k (k = 0: the bathymetry), eroded by the later
surfaces, lowered by compaction (`HORIZON_SHIFT`) and raised by the
`TECTONICS` of the last step, as in the VTK grids; layer L lies between
horizons L − 1 and L and holds the deposit of step L.
With lateral motion the values of a layer are those of the node it came
from.

| Name | Contents |
|---|---|
| `x.grdecl` | Eclipse corner-point grid (ASCII GRDECL, for Petrel, ResInsight, OPM, Eclipse and other reservoir programs) |
| `x.zmap` | ZMAP+ grid of the top horizon; every horizon in `x_zmap/` (`x_0000.zmap` = bathymetry, ...) |
| `x.cps` | CPS-3 grid of the top horizon; every horizon in `x_cps/` |
| `x.csv` | one row per node and layer: `ix`, `iy`, `x`, `y`, `layer`, `time_ka`, `top`, `base`, `thickness` (m), `porosity` (when known, as `PORO` below), then every map of the step of the layer (`SED1`…, `FACIES`, `PROV_`…, …; empty where missing), and `NET_BODY` with `[[facies]]` |
| `x.xyz` | the horizons as points, one per line: `x y z horizon` (world coordinates, elevation in m, horizon 0 = bathymetry); no header |

Corner-point grid (`x.grdecl`):

- One cell per grid node and layer: `SPECGRID` nx ny nz, I west–east along
  the grid rows, J south–north, K = 1 the layer of the last step (top) down
  to K = nz the layer of the first step. Cells are centred on the nodes:
  the pillars (`COORD`) stand at the cell corners, half a cell from the
  nodes (the grid is one cell side wider and longer than the node grid),
  in world coordinates (`XORIGIN`, `YORIGIN`, `ROTATION`), vertical, from
  the top horizon to the bathymetry (at least 1 m long).
- `ZCORN`: the depth of each horizon at a corner is the mean of the
  horizon at the (up to four) nodes around it, so neighbouring cells share
  their corners and a layer that thins out at a node thins out between the
  cells. Depths are in m below elevation 0, positive down (`MAPUNITS` and
  `GRIDUNIT` METRES), to 1 mm.
- `ACTNUM`: 1 where the layer is 1 cm thick or more at the node, else 0.
  Thin and eroded layers are inactive cells of no thickness; connect the
  layers across them with `PINCH` in the simulation deck.
- Cell properties (0 in inactive cells): `PORO` (when the porosity law is
  known: that of `[synthetic]`, else of `[compaction]`): the mean over the
  layer of φ₀ exp(−z / c), z the depth below the top horizon, φ₀ and c
  weighted by the grain fractions `SED<i>` of the step's deposit (a
  constant φ₀ without decay lengths); `SED1`…`SEDn` (fractions); `DOMSED`
  (1 = SED1, ...) and `MEANDIAM` (mm), as in the VTK grids; `DEPTIME`
  (ka) and `LAYER`; with `[[facies]]`, `FACIES` (class, 1 = the first
  table), `NTG` (1 in the net bodies, 0 elsewhere) and `NETBODY` (rank of
  the body, from `NET_BODY`); with `[provenance]`, `PROV1`… (the part from
  each source; the header comments name them). The header comments also
  give the grain diameters.

ZMAP+ (`x.zmap`): header `@HORIZON_<k> HEADER, GRID, 5`, field width 15,
null value 1.0E+30, 4 decimals; nodes ny (rows) × nx (columns) from
`XORIGIN`, `YORIGIN` to the last node; the values column by column from
the west, each column from the north down, five to a line. CPS-3 (`x.cps`):
`FSASCI`, `FSATTR`, `FSLIMI` (x, y and z limits), `FSNROW` ny nx, `FSXINC`
(cell side), `->HORIZON_<k>`, then the values row by row from the north,
each row from the west. Both are node-registered grids without rotation:
a rotated grid cannot be written to them (use `.xyz` or `.csv`).

The export does not change the result file. It reads the result file just written, so it needs `output`.

## 7. Command line, measures, ensembles and calibration

```
python -m sedarch [--set key=value ...] [--measures file.toml] run.toml [run2.toml ...]
python -m sedarch [--set key=value ...] --restart file.ckpt run.toml
python -m sedarch --ensemble ensemble.toml
```

**`--restart file.ckpt`** continues the run of the run file from a
checkpoint written by its `[checkpoint]` table (section 4q).

**`--set key=value`** changes one value of the run files as they are read,
before they are checked; it can be given any number of times. The key is
the path of the value in the run file: table names and keys separated by
`.`, and elements of arrays and of `[[...]]` tables counted from 1 in
brackets. The value is written as in TOML:

| Setting | Changes |
|---|---|
| `output='runs/a/result.gridb'` | the result file (a TOML literal string: no escapes, also for Windows paths) |
| `tide.range=6` | `range` in `[tide]` |
| `dispersion[1].factor=0.05` | `factor` of the first `[[dispersion]]` table |
| `channel[1].sources[1][5]=4e-05` | the 5th number of the first source of the first channel group (sand supply, m3/s, long-term mean) |
| `time.sealevel_curve[2][2]=-20` | the level of the second point of the sea-level curve |

A key may be new in a table that exists (it is then checked like any key);
tables and elements on the way must exist. The settings are listed at the
start of the run's log.

**`--measures file.toml`** reads the `[[measure]]` tables of the file (other
keys are ignored) and writes their values at the end of each run to
`measures.csv` in the folder of the result (`measure,value` lines; `nan`
where there is nothing to measure):

| Key | Value |
|---|---|
| `name` | name of the measure (no spaces, commas or quotes) |
| `kind` | `thickness` (mean thickness of the deposit over the region, m), `volume` (km3), `fraction` (part of the deposit made of the sediments listed), `net_to_gross` (part of the deposit in layers in which the sediments listed make at least `cutoff`), `elevation` (mean surface, m), `shoreline` (mean distance of the shoreline from the grid origin, km), `thickness_misfit` (root mean square, m, of the deposit thickness of the sediments listed less the map `map`: an observed isopach), `surface_misfit` (root mean square, m, of the surface at the end less the map `map`: an observed horizon) |
| `sediments` | sediments counted (from 1; default all) |
| `sources` | with `[provenance]`: the sources counted, a name or an array of names (default all); with `sediments`, only those sediments from those sources |
| `cutoff` | `net_to_gross`: least part of the sediments listed in a net layer (default 0.5) |
| `from` | `shoreline`: the land side, `"west"` (default), `"east"`, `"south"` or `"north"`; along each row (or column) of the region the shoreline is the first node below sea level coming from that side, and the measure is the mean over the rows that have one |
| `map` | `thickness_misfit`, `surface_misfit`: the map file (`.grid` or `.gridb`, the size of the grid; a map of another size gives `nan`); its path follows the rule of run files |
| `x`, `y` | region, in m from the grid origin (as channel sources): a number (the nearest row or column of nodes) or `[min, max]`; the whole grid when not given |

The deposit is everything above the basement at the end of the run, after
compaction, erosion and the moves of the faults; the sea level is the one
at the end.

**`--ensemble ensemble.toml`** runs a base run file many times, each member
with some of its values changed, collects the measures of every member and
says which values the measures depend on most. Example
(`examples/50_delta_supply_ensemble/ensemble.toml`, shortened):

```toml
run = "examples/50_delta_supply_ensemble/run.toml"  # base run file
output = "examples/50_delta_supply_ensemble/output/ensemble"  # members folder
method = "morris"
trajectories = 8  # 8 x (4 parameters + 1) = 40 members
levels = 4
seed = 50
threads = 4

[[parameter]]
key = "channel[1].sources[1][5]"  # sand supply (m3/s)
min = 9.82331e-06
max = 4.91165e-05

[[parameter]]
key = "dispersion[1].factor"
min = 0.01
max = 0.1
scale = "log"

[[measure]]
name = "shoreline_km"
kind = "shoreline"
```

| Key | Value |
|---|---|
| `run` | base run file |
| `output` | folder of the members (made if needed) |
| `method` | `latin_hypercube` (default), `grid`, `morris`, `list` or `calibrate` (below) |
| `members` | `latin_hypercube`: number of members (at least 2) |
| `levels` | `grid`: values per parameter (default 3; a `[[parameter]]` may give its own); `morris`: values per parameter on the Morris grid (default 4) |
| `trajectories` | `morris`: number of trajectories (default 10) |
| `seed` | seed of the random numbers (default 1): the same seed gives the same members on every computer |
| `threads` | members run at a time (default 0: one per processor core) |
| `keep_results` | keep the result of each member (default false: only its log and measures) |
| `max_runs` | `calibrate`: most members (default 100) |
| `tolerance` | `calibrate`: stop when the simplex is smaller than this part of each range (default 0.01) |
| `initial_step` | `calibrate`: the first steps from the start, as a part of each range (default 0.25) |
| `[[parameter]]` | `key` (a path as for `--set`), `min` and `max` (all methods but `list`), `scale` (`"linear"`, default, or `"log"`: values spread evenly in log10, `min` > 0), `levels` (`grid`), `values` (`list`), `start` (`calibrate`: the first guess, default the middle of the range) |
| `[[measure]]` | as for `--measures` (at least one) |
| `[[target]]` | `calibrate` (at least one): `measure` (a name of the `[[measure]]` tables), `value` (observed) and `sigma` (its uncertainty, default 1) |

Methods:

- `latin_hypercube`: each parameter's range is cut into `members` equal
  parts with one value in each, and the parts of the parameters are
  paired at random. Sensitivity: the Spearman rank correlation of each
  measure with each parameter (−1 to 1).
- `grid`: every combination of `levels` values per parameter, from `min` to
  `max` (the last parameter changing fastest). Sensitivity as above.
- `morris`: Morris elementary effects. Each trajectory starts at a random
  point of a grid of `levels` values per parameter and changes one
  parameter at a time, in random order, by `levels / (2 (levels − 1))` of
  its range (2/3 for 4 levels); `trajectories × (parameters + 1)` members.
  The elementary effect of a step is the change of the measure divided by
  the change of the parameter as a part of its range. Sensitivity:
  `mu_star` (mean of the absolute effects: how much the measure depends on
  the parameter), `mu` (mean effect, with its sign) and `sigma` (their
  standard deviation: large when the effect depends on the other
  parameters or is not linear), in measure units per whole range.
- `list`: the members take the `values` of the parameters in turn (every
  parameter gives as many). No sensitivity.
- `calibrate`: a Nelder–Mead simplex search for the values that fit the
  targets best. The misfit of a member is the mean over the targets of
  `((measure − value) / sigma)²` (10^30 for a failed member or a `nan`
  measure). The search works with each range scaled to [0, 1] (`log`
  parameters in log10) and stays in it. The first simplex is the start and
  one point `initial_step` away along each parameter. Each iteration then
  runs the reflection, expansion, outside and inside contraction of the
  worst point at once and keeps the one the Nelder–Mead rules take (a
  shrink runs the other points again); a point already run is not run
  again. Because all four run, the search takes the same path at any
  number of `threads`. It stops when every point of the simplex is
  within `tolerance` of the best, or when the next iteration would pass
  `max_runs`. For a misfit map (`thickness_misfit`, `surface_misfit`) the
  target is `value = 0`, with `sigma` the misfit the model can be
  expected to reach.

The values are written with six significant digits and the members run
with exactly those. A parameter that must be a whole number (e.g.
`time.step_count`) is used as the run file uses it (step counts are
rounded to the nearest).

Each member runs as its own `python -m sedarch` process (the program that runs the
ensemble), with `--set` for its values and its result, and `--measures`
with the ensemble file: `output/member_001/` holds its `run.log` and
`measures.csv` (and `result.gridb` with `keep_results`). Paths in the
ensemble file follow the rule of run files (the current folder, or the
ensemble file's folder with `SEDARCH_RUN_RELATIVE`); the base run file reads
its own paths as when it runs alone. The base run file is checked with the
values of the first member before any member runs. A failed member is
marked `failed` in `members.csv` and left out of the sensitivity.

Outputs in the `output` folder:

| File | Contents |
|---|---|
| `members.csv` | `member,status,<parameter keys>,<measure names>`: one line per member, its values and measures |
| `sensitivity.csv` | `morris`: `measure,parameter,mu_star,mu,sigma,rank`; `latin_hypercube` and `grid`: `measure,parameter,spearman,rank`; rank 1 is the parameter the measure depends on most |
| `members.csv` (`calibrate`) | `member,status,stage,<parameter keys>,<measure names>,misfit`, in the order run; `stage` is `start`, `reflect`, `expand`, `contract_out`, `contract_in` or `shrink` |
| `best.csv` (`calibrate`) | `kind,name,value,observed,sigma`: the best member (`member`), its misfit (`misfit`), values (`parameter`) and measures (`measure`, with the observed value and sigma of the targets) |

The log of the ensemble lists, for each measure, the parameters from the
most to the least influential; calibrating, the best misfit of each
iteration, the fit of the best member to each target and the command
that runs it.
