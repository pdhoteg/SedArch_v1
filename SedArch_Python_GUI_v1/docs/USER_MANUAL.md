# SedArch user manual

This manual shows how to build, run and read SedArch models, from the
command line and in the GUI. Each process
and each structural regime is explained, most with a worked example: a run of
`examples/` that you can start in a few seconds, change and run again.

- Part I covers the ideas and a first run.
- Part II covers the sedimentary processes.
- Part III covers the structural regimes.
- Part IV covers reading, exporting and testing results, ensembles and
  long runs.

Every key is listed in [FILE_FORMATS.md](FILE_FORMATS.md), and this
manual points to its sections (§). The engine is described in
[ENGINE.md](ENGINE.md), and the GUI in the [README](../README.md).

All commands are run from the `SedArch_Python_GUI_v1` folder, after
`pip install -r requirements.txt` (see the README). A run is
`python -m sedarch run.toml`. The GUI is `python sedarch_gui.py`, and it
runs the same engine. The figures and measures use NumPy and Matplotlib
(SciPy for a few of them). With numba installed, runs are many times
faster and give the same results.

## Contents

**Part I: Getting started**
1. [How SedArch works](#1-how-sedarch-works)
2. [A first run](#2-a-first-run)
3. [Building your own model](#3-building-your-own-model)

**Part II: Sedimentary processes**

4. [Dispersion](#4-dispersion)
5. [Channels and turbidity currents](#5-channels-and-turbidity-currents)
6. [Waves and longshore currents](#6-waves-and-longshore-currents)
7. [Sheet flow](#7-sheet-flow)
8. [Tides](#8-tides)
9. [Carbonates: growth, factories, karst and cement](#9-carbonates-growth-factories-karst-and-cement)
10. [Pelagic rain and organic matter](#10-pelagic-rain-and-organic-matter)
11. [Eroding land: stream power, hillslopes and bedrock](#11-eroding-land-stream-power-hillslopes-and-bedrock)
12. [Slope failure](#12-slope-failure)
13. [Compaction and backstripping](#13-compaction-and-backstripping)
14. [Sea level](#14-sea-level)

**Part III: Structural regimes**

15. [Faults: the common ideas](#15-faults-the-common-ideas)
16. [Vertical tectonics from maps](#16-vertical-tectonics-from-maps)
17. [Extension](#17-extension)
18. [Strike-slip](#18-strike-slip)
19. [Compression: thrusts and folds](#19-compression-thrusts-and-folds)
20. [Flexure and thermal subsidence](#20-flexure-and-thermal-subsidence)
21. [Salt](#21-salt)
22. [Starting from an interpretation](#22-starting-from-an-interpretation)

**Part IV: Results and workflow**

23. [Reading the results](#23-reading-the-results)
24. [Export to other programs](#24-export-to-other-programs)
25. [Synthetic seismic and wells](#25-synthetic-seismic-and-wells)
26. [Provenance, facies, budget and systems tracts](#26-provenance-facies-budget-and-systems-tracts)
27. [Changing values, ensembles and calibration](#27-changing-values-ensembles-and-calibration)
28. [Long runs: checkpoints and stability](#28-long-runs-checkpoints-and-stability)
29. [Troubleshooting](#29-troubleshooting)
30. [Index of examples by topic](#30-index-of-examples-by-topic)

---

# Part I: Getting started

## 1. How SedArch works

**The grid.** A model is a regular grid of nodes, `nx` west–east by `ny`
south–north, `cellside` metres apart. In model coordinates, node
(ix, iy) is at x = ix · cellside and y = iy · cellside. `[grid]`
`xorigin`, `yorigin` and `rotation` place the grid in the world. The
examples use 160 × 100 nodes with 100 m cells (16 × 10 km).

**Sediments.** A model has a few sediment types, each given by a grain
diameter (`[sediments] diameters`, mm). Coarse grains move less readily
than fine ones (their transportability follows from the diameter).
Most examples use gravel (2 mm), sand (0.25 mm) and mud (0.02 mm). The
carbonate runs add a fourth type that grows in place. In the run file,
sediments are numbered from 1 (SED1, SED2, ...).

**Columns and layers.** Under every node is a column of layers, each
with its thickness of every sediment. The bottom layer is the
*basement*, with the composition `base_fractions`. Every time step adds
the step's deposit as new layers, and erosion removes material from the
top. A result therefore holds the full 3-D stratigraphy, and every step
can be read back as a surface.

**Time steps.** A run is `step_count` steps of `step_duration` ka
(`step_count` a whole number of at least 1, `step_duration` above 0;
other values stop the run with the file, line and key). The end of step
n is at start + n · step_duration, worked out anew every step. With
`[time] substeps = N` (default 1) each step is cut into N equal
sub-steps, and the processes run once in each. In each (sub-)step the
processes run in turn:
- tectonics and faults move the ground, before or after the transport
  (`[structure] order`);
- the transport processes move sediment;
- growth produces it in place;
- compaction thins what is buried;
- a few processes (karst, cementation, organic matter) act on what was
  deposited.

The surface, the composition and the maps of the step are then written
to the result, once a step whatever the sub-steps.

**The error of the step.** Running the processes one after another over
a step is an approximation (splitting of first order): a shorter step
or more sub-steps make its error smaller, not zero. On the test problem
of the stage 7 specification, halving the step halves the error. The
option `--check-step` measures it for a run file (chapter 28).

**What each process may do.** The surface is the top of the rock plus
the sediment above it, and only structure (tectonics, faults, salt,
flexure, thermal subsidence) may raise the rock. After each process the
run checks that this holds, and that the volume of sediment changed by
what the process took in (supply, growth, rain) less what it gave out
(over the grid edges, dissolved) and the rock it wore. A process that
breaks either stops the run with its name, the time and the amount; the
result file up to that step is kept. The log ends with the balance of
every process.

**Process groups.** Each process is written as a table in the run file.
A process that can occur several times with different settings is an
array of tables: `[[channel]]`, `[[growth]]`, `[[fault]]`, ... Each
`[[...]]` table is one *group*. A group's `factor` sets its strength,
and a factor of 0 turns it off. Processes that exist once are single
tables: `[tide]`, `[salt]`, `[flexure]`, ...

**Curves and maps.** Most strengths can be varied:
- through time, with `time_curve` (a factor against time in ka);
- with elevation, with `level_curve` (a factor against elevation
  relative to sea level, m);
- across the grid, with `map` (a factor at each node).

A curve is a list of `[x, value]` points, interpolated linearly and held
constant beyond its ends. It is written inline, or kept in its own file
and read with `{ include = "file.toml" }`. A map is a `.grid` file
(§2), a table of values, or points in world coordinates (§3).

**Explicit schemes.** Diffusion and most transport are explicit: each
step is split into increments small enough to keep them stable. SedArch
records what every scheme needed, and the log ends with a table of it
(chapter 28).

**Precision.** The engine computes in double precision only. The
stored example results are double precision. Most numbers in the
examples' `NOTE.md` come from single-precision runs of an earlier
version, so they are approximate for the stored results. A note that
gives the double-precision numbers says so.

## 2. A first run

Run the river-dominated delta:

```bash
python -m sedarch examples/04_birdsfoot_lobes/run.toml
```

The log shows the input as SedArch understood it, one line per step, and
at the end the time taken, the sediment budget and the stability table.
The result is `examples/04_birdsfoot_lobes/output/result.gridb`.

Look at it:

```bash
python examples/check_examples.py 04_birdsfoot_lobes
```

This prints measures of the deposit: volume, area, thickness,
composition, the movement of the shoreline and the slope. It also draws
`output/summary.png`, which shows:
- the initial and final surface;
- the deposit thickness and its composition;
- two cross-sections coloured by sediment.

The example's `NOTE.md` names its real analog (the Wax Lake Delta) and
says which values to compare.

Now open `examples/04_birdsfoot_lobes/run.toml`:

```toml
[sediments]
diameters = [2, 0.18, 0.004]  # mm
base_fractions = [0, 0.4, 0.6]

[time]
start = 0
step_duration = 0.001  # ka
step_count = 43  # 0.043 ka in all
sealevel = 0  # m
sealevel_curve = [[0, 0]]  # constant

[[dispersion]]
factor = 0.02  # m2/ka
level_curve = { include = "examples/04_birdsfoot_lobes/curves/disp_level.toml" }

[[channel]]  # Wax Lake Outlet
factor = 1
mud_with_sand = 0.49
flood_share = 0.06
sources = [  # x (m), y (m), water (m3/s), sediment of each type (m3/s)
  [100, 5000, 4800, 0, 0.09184, 0.4184],
]
```

(The comments of the file, which give the source of each value, are left
out here.) A river enters at the middle of the west edge, carrying
4800 m³/s of water in flood, sand and mud. Dispersion spreads what it
brings. Its `level_curve` makes dispersion ten times stronger at sea
level, where waves and currents work, than on the land or the deep sea
floor.

Change one value without editing the file, and send the result
elsewhere:

```bash
python -m sedarch examples/04_birdsfoot_lobes/run.toml \
  --set "channel[1].sources[1][5]=0.18368" \
  --set "output='my_runs/sandier/result.gridb'"
```

With twice the sand supply, compare the shoreline and the sand
fraction that `check_examples.py` prints with those of the stored run.
`--set` is explained in chapter 27.

**In the GUI.** `python sedarch_gui.py examples/04_birdsfoot_lobes/run.toml`
opens the run file in the **Input Editor** tab. The form fields change
the common keys (grid, sediments, sea-level curve, the first dispersion
and growth groups). The raw TOML text below them is the whole file. In
the GUI:
- **Run** starts the engine in the background, with a progress bar, the
  log and a preview of the surface after every step. **Stop** stops the
  run after the current step.
- **Check** shows the measures, the example's `NOTE.md` and the summary
  figure, as `check_examples.py` does.
- **Batch Run** runs several run files at a time.
- **Visualize** shows maps and sections of any result.
- **Compare** compares two runs.

A run in the GUI writes the same result as `python -m sedarch` run from
the run folder. **File → Copy Run as New Project…** copies a run file
and every file it names into a new folder. This is the easiest way to
start from an example (chapter 3). The README describes every tab.

## 3. Building your own model

Start from the example closest to your setting (chapter 30), copy its
run file, and change it step by step:

```bash
mkdir -p my_runs
cp examples/10_lagoon_ring/run.toml my_runs/lagoon.toml
```

Change `output` first, so you do not overwrite the example's result.

**Grid and bathymetry.** The starting surface is the bathymetry. It can
be given in any of these ways:
- a `.grid` map: `[bathymetry] file = "maps/bathymetry.grid"`. Its header
  gives `NX`, `NY` and `CELLSIDE`, and its rows run south to north (§2).
- an inclined plane: `plane = { z0 = -10, slope_x = -0.002, slope_y = 0 }`,
  with `[grid] nx`, `ny` and `cellside`.
- a table of values in the run file: `values = [[...], ...]`.
- an interpretation export in world coordinates (X Y Z points, `.evg`,
  IRAP grid). It is resampled on the grid, which is placed by `[grid]`
  `xorigin`, `yorigin`, `rotation` and `cellside`. Use `z_factor = -1`
  for depths that are positive down (§3, chapter 22).

Every other map must have the size of the bathymetry.

**Sediments.** Use as few types as the question needs, since every type
costs time. `base_fractions` gives the composition of the basement, as
one number per type or one map per type. It matters wherever the
basement is eroded.

`mixing_depth` (m, default 0.1, ASSUMED) is the thickness of the top of
the bed that sheet flow, floods, waves and wave currents mix and
sort. A bed that loses its mobile grains becomes coarser and protects
what lies below. Only loose sediment is mixed; bare basement is worn away as
it lies. Limit: a cover of any thickness, however thin, protects the basement
completely until it is gone. In some cases these equations give false
oscillations of the grain size whose size depends on the grid. Before you
interpret patterns only a few cells wide, repeat the run with another cell
size and another `mixing_depth` (FILE_FORMATS, section 4z3).

**Time and sea level.** `[time] start` (ka), `step_duration` (ka),
`step_count`, the initial `sealevel` (m) and `sealevel_curve`.
- Shorter steps give more layers and a finer stratigraphy. Results
  depend on the step length, as they do on the grid size.
- Steps of 2–10 ka suit most basin-scale questions.
- Times may run into the future: a run is not tied to the present.

**Output.**
- `output` is the result file: `.gridb` (binary, smaller and faster) or
  `.grid` (text).
- `export` lists files to write after the run (chapter 24).
- `[maps] erosion = true` adds maps of the erosion of every step and of
  the exhumation since the start.

**Splitting and reusing files.**
- `include = "common.toml"` merges another TOML file into the run file.
  Keys already in the run file win.
- A long run can be built in parts: `continue_from = "earlier/result.gridb"`
  starts from the last state of an earlier result. `[grid]`,
  `[bathymetry]` and `[sediments]` then come from that result.
- Several run files can be given at once
  (`python -m sedarch a.toml b.toml`), and they run in turn.

**Paths** are taken from the folder you run in. Set the environment
variable `SEDARCH_RUN_RELATIVE` to take them from the run file's folder
instead.

**Checks.** A misspelled key, a wrong type, a map of the wrong size or a
missing `factor` stops the run at once, with the file, the line and the
reason. Nothing is silently ignored.

---

# Part II: Sedimentary processes

Each chapter gives:
- what the process does;
- the example that shows it, with the part of its run file;
- what to look at in the result;
- what to try next.

## 4. Dispersion

**What it does.** Dispersion is the diffusion of sediment down slope:
the flux is proportional to the slope, and fine grains move more
readily than coarse ones. The mass of every size is kept (equations:
`FILE_FORMATS.md`, section 4z4). It stands for all the small-scale processes
(creep, wash, storms, gravity flows) that smooth the surface and spread
sediment away from where it arrives. Nodes are processed from the
highest down, and each passes what it erodes to its lower neighbours.

**Example 04_birdsfoot_lobes** (above):

```toml
[[dispersion]]
factor = 0.02  # m2/ka
level_curve = { include = "examples/04_birdsfoot_lobes/curves/disp_level.toml" }
```

with the curve

```toml
# dispersion multiplier vs elevation above sea level (m)
curve = [[-200, 0.5], [-60, 1], [-30, 2], [-15, 4], [-5, 8], [0, 10],
         [5, 2], [20, 1], [100, 1.5], [400, 3]]
```

The diffusivity (m²/ka) of 1 mm sand is `diffusivity` times the curve's
value at the elevation. `factor` is the old key of this file:
`diffusivity` = 10000 × `factor`, here 200 m²/ka.
- The peak at sea level makes a delta front and shoreface.
- The low value below 60 m keeps mud on the basin floor.
- Rising values on high ground stand for steeper, faster-eroding slopes.

**Also:**
- `time_curve` changes the strength through time (for the climate);
- `map` changes it from place to place (soft and hard substrates, for
  example);
- several `[[dispersion]]` groups add up;
- `mobility` in a group gives each size its own strength there (0: not
  moved), so that sand and mud can have different curves.

**Look at:** the shape of the delta front and its slope in the
sections of `summary.png`.

**Try:**
- Double `factor` (or `diffusivity`): the delta is smoother and more lobate, with gentler
  foresets.
- Halve it: the delta is steeper and more digitate.

## 5. Rivers, deltas and turbidity currents

**What it does.** Water and sediment enter at point sources. A river takes
the steepest way down, in any direction to the grid, to the sea, a lake or
the grid edge, and shapes its own bed until it can carry its load
(FILE_FORMATS 4z6):

- its width, depth and slope come from the water and the grain size, by the
  fit to 60 measured sand-bed rivers (Wilkerson and Parker 2011) or, for a
  load of 2 mm or more, to 72 gravel-bed rivers (Parker et al. 2007; they
  use the median of the bed surface, the model the mean of the load: an
  approximation);
- it lays sediment where it carries more than it can and takes it up where
  it can carry more; mud goes on to standing water, except one part laid
  with each part of sand and gravel on land (`mud_with_sand`);
- in the sea and in lakes the load settles as the water spreads, the
  coarse first; a lake lets through what it does not keep;
- when its bed has risen by 0.8 channel depths (`avulsion_depths`) the
  river changes course;
- when its mouth has moved 10 channel widths (`mouth_bar_widths`) the river
  goes round its mouth bar, so a delta grows as a lobe and not as a jetty;
- with `bank_migration` above 0 the course bends and its loops are cut off.

**All the supply enters the model.** The sediment of a source row is the
volume laid down (pores included) as a long-term mean rate over the run, in
m³/s, whatever the step length. What leaves over
the grid edges is written in the log at the end of the run (with what the
river cut from the basement below all the layers, if any), with the share
of the time the river was in flood (`flood_share`, 0.1 unless you give it).

**The flood share is set by the water, not the sediment.** The default 0.1 is
the median of 201 gauged rivers (Hayden et al. 2021; 5 to 95 per cent: 0.0064
to 0.73). While in flood the river gets supply / flood share: with less than
it can carry it erodes its bed (with no supply at all too), with more it
builds it up. Doubling the flood share doubles the time the river works on
its bed with the same sediment.

**Run files from before 22 Dec 2026** gave the supply by the old rule: the
old river code added each rate × 3.1e6 s every step, whatever the step
length. Convert such a value to a mean rate as value × 3.1e6 /
(step_duration in s), 1 ka = 1000 × 365.25 × 86400 s. The examples and case
studies were converted on 22 Dec 2026; a comment above `sources` says so.

**The converted examples are demonstrations, not real cases.** Their
supplies have not been calibrated; they are far below what natural rivers
of their water carry. Examples 01, 02, 04, 06 and 21 carry a measured
supply (see their `NOTE.md`). The case studies
carry the natural supply of their papers (0.4 km³/ka). For a real case,
give the supply of the natural river.

**Example 04_birdsfoot_lobes:** one river, 4800 m³/s, at x = 100 m,
y = 5000 m. A source row is

```
[x (m), y (m), water in flood (m3/s), SED1, SED2, ... (m3/s)]
```

so a three-sediment model has six numbers per source. A group may have
several sources, and a model may have several groups with different
settings. Deltas are round: fingers need levees and cohesive banks, which
are not modelled.

| Key in `[[channel]]` | Default | Meaning |
|---|---|---|
| `factor` | 1 | water of every source times this |
| `sources` | | x, y, water, supply of each sediment, one row per source |
| `time_curve` | 1 | the water through time |
| `flood_share` | 0.1 | share of the time in flood, above 0 to 1 |
| `mud_with_sand` | 1 | parts of mud laid on land with each part of sand and gravel |
| `avulsion_depths` | 0.8 | rise of the bed, in depths, at which the river changes course |
| `mouth_bar_widths` | 10 | distance a mouth moves before the river goes round its bar, in channel widths |
| `bank_migration` | 0 | k: bend migration, share of the width per year (0: no bends) |
| `old_bank_speed` | 1 | bank speed in ground not yet reworked, share of that in its own deposits |

For `bank_migration`, Sylvester et al. (2019) give about 0.04 to 0.13 per
year for the Juruá, one of the fastest rivers known: a smaller value is the
safer start. With 0.02 per year a river of 5000 m³/s builds a belt of bends
about 16 widths wide in 5000 years and 40 in 20 000, while it keeps its
course.

**Turbidity currents. Example 13_basin_floor_lobes:** a group with
`event_period` and `event_duration` is a turbidity current, a short flow
under water (FILE_FORMATS 4z7):

```toml
[[channel]]  # sandy flows, six from 10 to 7 ka ago
factor = 1
event_period = 0.5  # ka between events
event_duration = 92700  # s
source_width = 1000  # m
source_thickness = 10  # m
time_curve = [[-10, 1], [-7, 1], [-6.9, 0], [0, 0]]  # none after 7 ka ago
sources = [
  [40500, 31750, 15000, 88.67, 35.92, 83.82],  # x, y, water, sediments (m3/s)
]
```

A current under water cannot be thicker than the water. If the inflow of a
source does not fit in the depth over it, it is made as thick as the water and
wider (the log says so); if it would have to be wider than the grid, the run
stops and names the line of `sources`: lower the water discharge or put the
source in deeper water. A source whose own deposit has made the water too
shallow sends no more currents. A current that meets ground it cannot run up,
such as the side of a hollow it has worn, ends there and fills it.

A current thicker than the banks of its channel spills over them, most at the
outer side of a bend: the part above the bank, mostly fine mud, goes on as a
current of its own. For this the channel and its banks must be on the map:
use cells smaller than the channel is wide. A current that ends in a closed
basin makes a cloud there and its sediment settles in it; if the basin fills
up to its sill, what is left goes on over the sill. The log says how much
settled in closed basins, how much around ends on open ground, and how much
left over the edges of the grid.

One current comes every `event_period` ka and lasts `event_duration`
seconds. It takes the steepest way down, speeds up or slows down with the
slope, takes up sediment where it is fast and lays it down where it slows,
the coarse first; it spreads on open floor and follows valleys. The sediment
of a source is its discharge in grains (m³/s) during the event, not a
long-term mean. The optional keys are `drag`, `spreading_angle`,
`source_width`, `source_thickness`, and for mud `mud_critical_stress` and
`mud_erosion_rate`: mud is cohesive, and a current takes it up only where the
stress on the bed passes the first (default 0.7 Pa), at a rate set by the
second (default 7·10⁻⁵ kg m⁻² s⁻¹). Both defaults are assumed. Mud
settles only where the current is weak (a stress on the bed of about 0.1 Pa)
or carries much of it; a strong current takes it farther. Where a current
divides depends on small differences of the bed and on the cell size, so take
the volumes of single lobes as one likely outcome. Example 13 runs measured
flows on the real floor of Navy Fan and lists what it meets and what it
misses (its NOTE.md). Example 14 buries gullies of the slope off northern
California under mud. The gullies are put in and the values of its currents are
assumed, so it does not show how gullies start, grow or fill.

Flows of different kinds in one run are groups of their own, each with its
`event_period` and a `time_curve` that is 0 while that kind does not come
(example 13: six sandy flows, then a muddy one).

**Look at:** changes of course and lobe switching in the thickness map; the
coarse river deposits, the sand of the delta front and the mud beyond it in
the sections.

**Try:**
- Give `bank_migration = 0.02` in example 03 for a belt of bends.
- Lower `avulsion_depths` (0.8 → 0.5): the river changes course more often
  and the delta is rounder.
- Add a second source with a different composition (example 11: a river
  beside a reef; example 53: rift fans).

## 6. Waves and longshore currents

**What it does.** `[[wave]]` brings wave energy from offshore sources.
The waves bend over the sea floor (refraction), lose power to the friction of
the bed and break where the water becomes too shallow for them. Where
`sed_factor` is above 0 they also carry sediment down the slope of the bed,
the more the stronger they are and the finer the grains (Bailard 1981); they
carry nothing on to land. The equations, the papers behind every number and
their limits are in FILE_FORMATS section 4z5.
The sediment moved by the "average" waves is computed in sub-steps that
keep each cell from changing, or sending out, more than a set multiple of its
mixing layer (FILE_FORMATS section 4z5). Where mud lies in shallow water
this needs many sub-steps, and such runs take minutes rather than seconds.
Two runs of one file give the same result, but runs made with a different
numerical limit or version can end metres apart in places, because small
differences grow from step to step: compare runs of one version only.
`[wave_currents]` adds the current that waves drive along the shore when
they break at an angle, and the sand it carries (longshore drift). The drift
builds spits and deflects river mouths. It follows published equations
(Longuet-Higgins 1970; CERC 1984; FILE_FORMATS 4z5b); the table alone is
enough, its keys have published defaults. Only sand moves. Nothing comes in
over the edges of the grid unless you say so: give the edge the drift comes
from a supply (`south_inflow = [0, 0.02, 0]`, m³/s of each sediment), or keep
it far from the part that matters in a short run. The drift of
strong waves acting all the time is large (waves 3 m high at an angle can carry
some million m³ a year). Away from the edges a uniform beach stays uniform over
steps of any length. With `transport = "average"` the waves are computed once a
step, though, so where the drift changes the coast much within a step the
result depends on the step: compare with shorter steps (FILE_FORMATS 4z5b).

**Example 05_cuspate_wavefront** (a wave-dominated delta):

```toml
[[wave]]
factor = 1
sed_factor = 0.3  # waves move sediment
sources = [  # azimuth (deg), amplitude (m), period (s)
  [90, 1.5, 8],
]
```

The waves come from the east (azimuth 90°) with an amplitude of 1.5 m,
which is a height of 3 m, and an 8 s period, onto the river
of example 04. The delta becomes cuspate, with
straight, smooth beach ridges.

**Numbers to give:**
- `factor` multiplies the wave height, so the power goes with its square.
- `sed_factor` multiplies the sediment the waves carry. Default 1: the
  published rates; 0: the waves move none (example 05 takes 0.3).
- `[sediments]` `roughness` (m, one per sediment) is the roughness of a bed
  made of that sediment; default 2.5 × its diameter. Rougher beds take more
  power from the waves. For reef framework take 0.16 m, measured on a reef
  flat (Lowe et al. 2005). The friction factor is that of Swart (1974, as
  given by Soulsby 1997, eq. 60); it matches the 0.28 measured on that reef
  flat, while Soulsby's eq. 62a, which gives 0.18 there, was not taken.
- `[sediments]` `mixing_depth` (default 0.1 m, the depth burrowing animals
  mix) is the thickness whose grains the waves carry; in the surf zone it is
  thicker, 1.86 × wave height × slope (Ferreira et al. 2000).
- The energy map is the power spent per area (W/m²) times a reference length
  of 100 m, so it is in W/m, whatever the size of the cells. The energy curves
  of growth refer to it.

## 7. Sheet flow

**What it does.** `[[sheet_flow]]` is unconfined flow from rain over
source areas. The water runs downhill, split among the lower neighbours
by slope.
- It carries an amount of sediment set by its discharge and slope,
  eroding below that and depositing above it. Mobile grains leave the bed
  first and the least mobile grains settle first.
- At the sea, coarse grains fill the water near the entry up to sea
  level, and fines spread offshore as a plume. `plume_length` is the
  decay length of the finest sediment. Fines too stop at sea level; where
  the sea near the mouth is full they go to the nearest water with room.

**Example 23_sheetflood_fan_delta:**

```toml
[[sheet_flow]]  # rain over the catchment
factor = 0.07  # water (m3/s) per unit of the source map
sed_factor = 2e+06  # sediment (m3) per m3/s of water, unit slope and ka
plume_length = 2000  # m
map = "examples/23_sheetflood_fan_delta/maps/catchment.grid"
```

The map marks the catchment, and the factor turns it into water. A
gravelly fan delta builds where the flood reaches the sea.

**Look at:** the discharge and flow depth maps (`SFLOW_DISCHARGE_MAP`,
`SFLOW_DEPTH_MAP`) and the grain-size grading from apex to toe.

**Try:** halve `plume_length` to keep the mud nearer the shore.

## 8. Tides

**What it does.** `[tide]` computes the tidal prism of every bay and
estuary: the water that fills and drains it in each tide. The prism
crosses to the sea at the grid edges, against the friction of the bed,
and gives a peak current. Where the
current exceeds a sediment's `critical_velocity`, the bed erodes, until
the channel is deep enough to carry its prism. The tide spreads the load
mostly along the current. Sand stays near the channels, and mud settles
on the flats where the current is weak. Load that reaches the open sea at
the grid edges leaves the model; the log says how much.

**Mind the size.** The current grows with the length of the estuary. A
bay of 10 km with a 4 m range has only a few tenths of a m/s; currents of
1 m/s and more, as in the Severn or the Fly, need estuaries of 100 km.
Example 06_tidal_funnel is the Fly at its real size; its `NOTE.md` compares
the run with the measured sediment budget.

**Firm old ground.** Every bed erodes until its peak current is down to its
`critical_velocity`. Where the ground at the start is firmer than fresh
sediment, make it a sediment of its own with a higher `critical_velocity`
and give it all of `base_fractions`, as in 06_tidal_funnel. It keeps that
value when it is eroded and laid down again.

**Example 42_macrotidal_estuary:**

```toml
[tide]  # semidiurnal tide
range = 4  # m, tidal range
factor = 0.02  # m/ka, erosion rate scale
critical_velocity = [1, 0.35, 0.2]  # m/s, per sediment
```

A river enters a funnel-shaped bay, 9 km long, with a 4 m tide. The
currents reach 0.3 to 0.4 m/s: enough to move the mud, hardly the sand.
The head of the bay fills, and its floor deepens evenly to the sea.

**Look at:** `TIDE_VELOCITY_MAP` (peak m/s) and the bed change along the
bay.

**Try:**
- Range 2 m against range 6 m.
- `time_curve` for a changing tidal range.
- Example 56 is a ria with a slow-settling mud (chapter 28).

## 9. Carbonates: growth, factories, karst and cement

**Growth.** `[[growth]]` produces sediment `sed_id` in place at `factor`
m/ka, times its curves:
- `level_curve`: against elevation relative to sea level (the depth
  window of the factory);
- or the light law instead of it: G = `factor` tanh((I0/Ik) e^(−k w))
  at water depth w (Bosscher and Schlager 1992), from `surface_light`
  (I0), `saturating_light` (Ik), both in µE/m²/s, and
  `light_extinction` (k, 1/m). They give G_m 10-15 m/ka, I0 2000-2250,
  Ik 50-450 and k 0.04-0.16 for reefs; Schlager (1981) finds about
  1 m/ka over long times;
- `energy_curve`: against wave energy (the power waves lose there);
- `bed_speed_curve`: against the largest speed of the waves at the bed (m/s),
  which tells an exposed reef front from a sheltered lagoon. It needs
  `[[wave]]`; the fastest waves of all groups count, so give the storms too.
  Graus and Macintyre (1989) give 0.6 to 4 m/s for Caribbean reefs. With
  `bed_speed_slope` (degrees; theirs is 30) the curve is left out where the
  bed is steeper, since no loose sediment stays there. `WAVE_BED_SPEED` in
  the result shows the speed;
- `clarity_curve`: against the turbidity from incoming clastics. The
  mud that is not grown is spread over a length L = √(D h / w_s) in each
  wet cell (h the water depth, w_s the settling speed of the finest
  sediment, Soulsby 1997), with the mixing D = `mud_mixing` (m²/s,
  default 0.3, ASSUMED: not well known; with h = 10 m and fine silt it
  gives about 170 m). `clarity_distance` (m) sets L itself instead;
  give one of them, with the same value in every group that gives it;
- `time_curve` and `map`.

A group with none of `level_curve`, the light keys, `factory` grows at its rate at any height: a sediment supply. The light law
and the factories grow nothing above sea level; a
`level_curve` is used as given. A `factor`, `map` or curve value below 0
stops the run with an error.

Growth is solved exactly over each step (no sub-steps): a reef that
reaches sea level is held there and keeps up with a rising sea, one that
falls behind drowns at the depth where its growth no longer matches the
rise. The result does not depend on the length of the steps (within
10⁻⁴ m, a numerical tolerance ASSUMED for curves that change in time).
Where two groups meet at sea level, for example a reef that only grows
under water and a supply that grows at any height, the surface is held at
sea level and the reef gets the rise that the supply leaves over.

**Example 09_windward_rim** (one of its two wave groups and one of its three
growth groups):

```toml
[[wave]]  # the largest waves outside hurricanes
factor = 7.1e-5  # share of the time: 1 of 14000 records
sed_factor = 1
sources = [[74.5, 1.344, 9.1]]

[[growth]]  # bound reef
factor = 3.366  # m/ka
sed_id = 1
level_curve = { include = "examples/09_windward_rim/curves/reef_level.toml" }
bed_speed_curve = { include = "examples/09_windward_rim/curves/reef_speed.toml" }
bed_speed_slope = 30  # degrees
```

The level curve lets growth fall in a straight line from the surface to
nothing at 51 m, with none above sea level. The speed curve lets the reef
grow only where the storm moves the water at the bed faster than 0.6 m/s
(and slower than 4). A reef grows up to the sea on the windward (eastern)
side and stops the waves; behind it the water is slow, only a little sand
settles, and a lagoon stays.

**Carbonate factories. Example 48_carbonate_factory_ramp:** each group
has a `factory` that fills in the curves it does not give:

```toml
[[growth]]  # photozoan shoal grains
factor = 1
sed_id = 4
factory = "tropical"
[[growth]]  # heterozoan skeletal sand
factor = 0.2
sed_id = 5
factory = "cool_water"
[[growth]]  # microbial micrite on patches
factor = 0.4
sed_id = 6
factory = "mud_mound"
map = "examples/48_carbonate_factory_ramp/maps/mound_patches.grid"
```

- `tropical`: shallow, light-dependent (the light law with I0/Ik = 10
  and k = 0.08 /m), stopped by turbid water.
- `cool_water`: grows over a much deeper window.
- `mud_mound`: grows deeper still, here only on the patches of its map.

**Karst. Example 41_karst_cycle_platform:** a platform through
sea-level cycles.

```toml
[karst]  # dissolution when exposed
rate = 0.1  # m of soluble sediment dissolved per ka above the sea
soluble = [4]  # sediments that dissolve
cover = 0.5  # m of insoluble sediment that seals the surface
```

While the platform top is above the sea, the soluble carbonate
dissolves. Half a metre of insoluble cover protects it. The maps
`EXPOSURE_MAP` (ka above the sea in the step) and `KARST_MAP` (m
dissolved) show where.

**Cementation. Example 49_cemented_platform_top:**

```toml
[cementation]  # grains of SED4 become cemented SED5
from = [4]
to = [5]
marine_rate = 0.02  # part cemented per ka on the sea floor
marine_depth = 1  # m below the sea floor
marine_max_depth = 20  # m of water at most
meteoric_rate = 0.05  # part cemented per ka above the sea
meteoric_depth = 10  # m below the surface
```

Cemented grains are a separate sediment type with a very large diameter,
so they hardly move. Hardgrounds and exposed tops resist erosion, except by
`[[channel]]` rivers, which cut them like any layer.
`CEMENT_MAP` gives the cement of each step, and `CEMENT_FRACTION` the
cemented part of each step's deposit after the run.

**Try:**
- Example 10 (atoll on a sinking cone): change the subsidence rate and
  watch the atoll drown.
- Example 12 (pinnacle reefs): change the sea-level rise.
- Example 24 (reef cut by fan deltas): the clarity control.

## 10. Pelagic rain and organic matter

**Pelagic rain.** `[pelagic]` adds a background rain from the water
column:
- `rate`: pelagic rain everywhere (m/ka);
- `hemipelagic`: rain at the shore, fading offshore over `shore_length`.

Both ramp up from `min_depth` to `full_depth` of water. Carbonate
(`carbonate`) dissolves increasingly below the `lysocline` and
completely below the `ccd`.

**Example 43_pelagic_drape_ccd:**

```toml
[pelagic]
rate = 0.03  # m/ka
composition = [0, 0.2, 0.8]
hemipelagic = 0.3  # m/ka at the shore
hemipelagic_composition = [0, 1, 0]
shore_length = 2500  # m
min_depth = 20
full_depth = 100
carbonate = [3]
lysocline = 900
ccd = 1400
```

The drape thins away from the shore. Below 1400 m it has no carbonate,
and starved deep floors carry condensed sections. Here the sediment
types are a sand, a clay and an ooze (example 43's `[sediments]`).

**Organic matter. Example 44_silled_basin_source_rock:**

```toml
[organic]
productivity = 250  # gC/m2/a
stagnant_depth = 100  # m of water trapped below the sill: anoxic
```

The TOC of each step's deposit follows from:
- the surface productivity and the flux that reaches the sea floor;
- the sedimentation rate (fast burial preserves more);
- the bottom-water oxygen.

Water more than `stagnant_depth` below the sill of a closed basin holds
no oxygen. An oxygen-minimum zone can be given with `omz_top` and
`omz_bottom`. The maps are `TOC_MAP` (wt %) and `OXYGEN_MAP` (0–1). The
silled basin floor becomes a source rock, while the open slope stays
lean.

**Try:**
- Remove `stagnant_depth` and compare the TOC.
- Raise `productivity`.

## 11. Eroding land: stream power, hillslopes and bedrock

**Stream power.** `[stream_power]` cuts valleys into rising ground. Rain
(`runoff`) falls on all the land and gathers into rivers. They erode the
bed at a rate of `erodibility` · Q^m · S^n (Q discharge, S slope), and
carry the debris (up to `transport` capacity) to fans, lakes and the
sea. Orographic rain can be added:
- `rain_gradient`: more rain with height;
- `wind_azimuth` and `windward_factor`: more rain on slopes facing the
  wind.

**Hillslope diffusion.** `[hillslope]` moves soil down the slopes of the
land, linearly, or non-linearly up to `critical_slope`.

**Example 36_orographic_range_rain:** a thrust lifts a range (chapter
19), which rivers and soil creep wear down:

```toml
[stream_power]
erodibility = 100
m = 0.5
n = 1
runoff = 0.6  # m/a
transport = 1e+08
sediment_erodibility = 2  # deposits erode twice as fast
rain_gradient = 1  # rain doubles every km of height
wind_azimuth = 90  # wind from the east (the sea)
windward_factor = 20

[hillslope]
diffusivity = 20  # m2/ka
critical_slope = 0.6

[maps]
erosion = true
```

The windward (eastern) flank gets more rain, is dissected more deeply
and sheds more sediment than the lee. `EROSION` and `EXHUMATION` show
where the range lost the most.

**Bedrock units. Example 47_cuesta_scarp_retreat:** the rock under the
deposits is split into units, each with its own erodibility and the
sediment it sheds:

```toml
[[bedrock_unit]]  # upper shale: weak
base = "examples/47_cuesta_scarp_retreat/maps/shale_top.grid"
erodibility = 4  # x [stream_power] erodibility
fractions = [0, 0.1, 0.9]
[[bedrock_unit]]  # upper sandstone: hard
base = "examples/47_cuesta_scarp_retreat/maps/sand_upper.grid"
erodibility = 0.15
fractions = [0.1, 0.8, 0.1]
# ... two more units
```

A unit's `base` is its lower surface in the frame of the rock (m), a
number or a map. A unit lies between its base and the base of the unit
listed above it. As the upland rises and erodes:
- hard sandstones hold scarps (cuestas);
- weak shales are stripped from in front of them;
- the scarps retreat down dip.

`BEDROCK_UNIT_MAP` is the geological map of the outcrop.

Where the rivers cut through the deposits into a unit, they cut the deposits
first and the rock then at its own rate. `erodibility = 0` is a rock that
rivers, turbidity currents and tsunami and storm events do not cut: they
take only what lies on it. Sheet flow, floods, hillslopes, slope failure,
tides, waves and wind still wear it (FILE_FORMATS 4l).

**Try:**
- Set every `erodibility` to 1: the cuestas vanish.
- `windward_factor = 1` in example 36 for even rain.

## 12. Slope failure

**What it does.** `[slope_failure]` acts where the ground is steeper
than the `critical_angle` of its sediment:
- the slope fails, and the material runs out as a debris flow until the
  ground is gentler than `runout_angle`;
- grains finer than `fine_diameter` run on as turbidity currents to
  `turbidite_angle`.

The angles are those of the steepness of the ground in any direction, not
only along the grid lines.

**Example 40_fan_delta_collapse:** the fan delta of the Meganitis river
(Gulf of Corinth, Greece) builds into 350 m of water for 6000 years. One
step is 50 years and holds one strong earthquake, so the critical angles
are those of shaken ground, gentler than at rest (35, 30 and 25 degrees):

```toml
[slope_failure]
critical_angle = [14.2, 9.2, 15.2]  # degrees, per sediment
runout_angle = 2
fine_diameter = 0.05  # mm
turbidite_angle = 0.3
failure_depth = 5  # m
```

The delta front fails in every step. `SLOPE_FAILURE_MAP` shows the scars
(negative) and the lobes (positive) of each step. The program has no
earthquakes of its own: they are in the angles and in the length of the step.

**Try:**
- The angles without an earthquake, `[35, 30, 25]`: a steeper front.
- `submarine_only = true` to keep the land intact: the last cell of land
  then stays as a cliff over the failing front.
- `bedrock = true` to let the basement fail too.
- `failure_depth = 0` to take the critical angle from the top layer
  instead of the top 5 m of the column: a thin mud drape then sets the
  angle of a sandy or cemented slope.

## 13. Compaction and backstripping

**Compaction.** `[compaction]` gives each sediment a surface porosity
and a decay length (φ = φ0 · e^(−z/c)). Buried layers thin as they go
deeper. The surfaces above them sink, and the result records by how
much (`HORIZON_SHIFT`).

**Example 25_compacting_mud_delta:**

```toml
[[tectonics]]
factor = -0.3  # m/ka x map: basinward subsidence
map = "examples/25_compacting_mud_delta/maps/subsidence.grid"

[compaction]
porosity = [0.35, 0.45, 0.75]  # at the surface
decay_length = [2000, 1500, 300]  # m
```

The muddy delta loses thickness as it is buried, most where it is
thickest, and makes room for more sediment. Compare a run with
`--set "compaction.porosity=[0,0,0]"` (no compaction).

**Backstripping. Example 46_backstripped_shelf_margin:**

```toml
[flexure]
elastic_thickness = 0  # local (Airy) isostasy
sediment_density = 1600
[compaction]
porosity = [0.45, 0.55, 0.75]
decay_length = [2000, 1000, 300]
[backstrip]
grain_density = 2650
mantle_density = 3300
water_density = 1030
```

After the run, the deposits of each step are decompacted and replaced
by water. This gives:
- `BACKSTRIP_THICKNESS`: the decompacted thickness of each step;
- `BACKSTRIP_SUBSIDENCE`: the tectonic subsidence through time.

The example's `NOTE.md` compares the recovered tectonic subsidence with
the water-loaded subsidence the run was given (1.45 times its subsidence
map).

## 14. Sea level

`[time] sealevel_curve` is the sea level against time. Every process
that depends on depth follows it: dispersion through its `level_curve`,
waves, growth, karst, pelagic rain and tides. A process uses in each
(sub-)step the mean level over it, from the area under the straight
pieces of the curve, so a high or low stand inside a step counts; the
layer records the level at the end of the step.

| Example | Sea level | What forms |
|---|---|---|
| 18_falling_stage_wedge | steady fall of 70 m | forced regression: downstepping, attached shoreface wedges |
| 19_drowning_shoreline | rise | transgression: backstepping shoreline, ravinement |
| 20_cyclothem_stack | repeated cycles | stacked regressive–transgressive cycles |
| 21_incised_valley_fill | rise of 120 m, then a stand | the Gironde valley, given as it was at the lowstand, floods and fills from its head |

```toml
sealevel_curve = { include = "examples/18_falling_stage_wedge/curves/sealevel.toml" }
# curve = [[0, 0], [100, -70]]
```

**Look at:**
- the `wheeler` tool of SedArchPostPro (chapter 23) draws the Wheeler
  (time–distance) diagram and the systems tracts along a section;
- `[sequence]` names the tracts in the run itself (chapter 26).

---

# Part III: Structural regimes

## 15. Faults: the common ideas

Every `[[fault]]` is a kinematic fault. Its key settings are:
- `trace`: the line where the fault meets the surface;
- `type`: normal, reverse, dextral, sinistral, or any `rake`;
- `dip`: the dip in degrees;
- `hw_side`: the hanging-wall side;
- `factor`: the slip rate, in m/ka on the fault plane.

Each step its displacement is added to the tectonic uplift.

- **Hanging-wall side.** `hw_side = 1` puts the hanging wall to the
  right of the trace, looking from its first point to its last.
  - A trace drawn south to north with `hw_side = 1` has its hanging wall
    in the east.
  - A trace drawn north to south with `hw_side = 1` has it in the west.
- **Across the fault.** The motion decays with distance:
  - `hw_decay` and `fw_decay` are the decay distances;
  - `fw_ratio` is the footwall motion as a share of the hanging-wall
    motion (negative: the footwall does not move).
- **Along the fault.** The motion tapers to zero at the tips:
  `taper = "elliptical"`, `"bell"`, or `"none"` for a fault that runs
  off the grid.
- **Profile.** `profile` changes the shape across the fault (listric,
  trishear, elastic, fault-bend, detachment fold); see the chapters
  below.
- **Through time.** `time_curve` changes the slip rate through time. A
  curve that is 0 and then 1 starts a fault late.
- **Horizontal motion.** With `lateral = true` the sediment columns also
  move horizontally with the blocks (strike-slip offset, thrust sheets).
- **When faults move.**
  - `[structure] order = "start"` moves the faults before the transport
    of each step, so sediment answers the new relief in the same step.
  - `substeps` splits each step into several moves, for fast faults.

`FAULT_THROW` (m) is written with each step.
The `sedfault` tool of SedArchPostPro (chapter 23) draws, along each
fault:
- the throw and the throw rate;
- the growth strata (expansion index).

## 16. Vertical tectonics from maps

The simplest structure is a map of uplift (positive) or subsidence
(negative), times `factor` (m/ka) and a `time_curve`:

```toml
[[tectonics]]
factor = -0.3  # m/ka x map: basinward subsidence
map = "examples/25_compacting_mud_delta/maps/subsidence.grid"
```

Over a step the uplift is the exact integral of `factor` × `map` ×
`time_curve` (linear between its points), so it does not depend on the
length of the steps. Several groups add up, and they combine with faults. Example 16 uses a
`[[tectonics]]` map for the flexural subsidence in front of a thrust.
Example 47 uses one for the uplift of an eroding upland. `TECTONICS`
in the result is the total so far.

## 17. Extension

**Half-graben. Example 15_halfgraben_lake:**

```toml
[[fault]]
factor = 1.0  # m/ka
type = "normal"
dip = 60
hw_side = 1  # hanging wall east of the trace
hw_decay = 4000
fw_decay = 1500
fw_ratio = 0.2
taper = "elliptical"
trace = [[6000, 0], [6200, 5000], [6000, 10000]]
```

The hanging wall tilts toward the fault and the footwall rises a little.
A lake fills the wedge-shaped depocentre, which is thickest against the
fault at its centre.

**Relay ramp and fault linkage. Example 26_relay_ramp_rift:** two
overlapping faults make a relay ramp between them.

```toml
[structure]
order = "start"
substeps = 2

[[fault]]  # western fault: links to the eastern one
factor = 1
type = "normal"
dip = 60
hw_side = 1
link_to = 2
link_threshold = 40  # m of slip: links at 40 ka
time_curve = [[0, 1], [40, 1], [40.5, 1.6], [100, 1.6]]  # faster once linked
trace = [[5000, 500], [5000, 6500]]
# (hw_decay, fw_decay, fw_ratio, taper as above)

[[fault]]  # eastern fault
factor = 1
type = "normal"
dip = 60
hw_side = 1
trace = [[7000, 4000], [7000, 9500]]
```

Once the western fault has slipped 40 m, it breaks across the ramp and
joins the eastern one, and the longer fault slips faster. A river
enters through the ramp. The log gives the time of the link.
`sedfault` shows the throw profile change from two peaks to one.

**Listric fault and rollover. Example 29_listric_rollover_delta:**

```toml
[[fault]]  # listric growth fault
factor = 1.5
type = "normal"
dip = 60
hw_side = 1
fw_ratio = 0.1
taper = "none"
profile = "inclined_shear"
detachment_depth = 3000
shear_angle = 60  # antithetic shear, from horizontal
trace = [[6000, -1000], [6000, 11000]]
```

The fault flattens into a detachment at 3 km. The hanging wall collapses
along antithetic shear lines into a rollover, and a delta thickens over
it (growth strata).

**Footwall uplift. Example 31_footwall_uplift_gulf:** `profile =
"elastic"`, with the fault cutting from the surface to `bottom_depth =
10000` m in an elastic half-space. The footwall rises and the hanging
wall sinks as computed for a dislocation in an elastic half-space, so
the uplifted footwall sheds fans into the gulf.

**Linked faults, long run. Example 55** is a relay rift with flexure and
compaction, run in four restartable parts (chapter 28).

**Try:**
- `[structure] order = "end"` against `"start"` in example 26.
- Raise `hw_decay` for a broader hanging-wall syncline.
- `fw_ratio = -1` for a fixed footwall.

## 18. Strike-slip

**Releasing bend. Example 17_releasing_bend_trough:**

```toml
[[fault]]
factor = 1.0
type = "dextral"
dip = 70
strike = 90  # main strands run east
hw_decay = 1500
fw_decay = 1500
taper = "none"
trace = [[-2000, 7000], [6000, 7000], [9000, 3000], [18000, 3000]]
```

The trace steps across between two eastward strands. With dextral motion
along `strike`, the stepping segment opens, so a pull-apart trough sinks
at the bend. A restraining bend (the step the other way) would rise.

**Offset of the deposits. Example 28_offset_fan_belt:**

```toml
[[fault]]
factor = 20  # m/ka
type = "dextral"
dip = 80
hw_side = 1
taper = "none"
lateral = true
lateral_decay = 0  # rigid blocks
trace = [[4500, -1000], [4500, 11000]]
```

With `lateral = true` the columns themselves move with the blocks. Fans
built against the fault are carried away from their feeders, and new
ones grow, so a belt of offset fans forms. `HORIZON_DX` and
`HORIZON_DY` record the lateral motion of each layer.

## 19. Compression: thrusts and folds

**Thrust front and foreland. Example 16_thrustfront_wedge:** a reverse
fault (`dip = 30`, `fw_ratio = -1`, so the foreland stays put). It is
combined with a `[[tectonics]]` map of flexural subsidence in front of
it. A clastic wedge thickens toward the thrust front.

**Fault-propagation fold (trishear). Example 30_blind_thrust_fold:**

```toml
[[fault]]  # blind thrust
factor = 2
type = "reverse"
dip = 30
hw_side = 1
fw_ratio = -1
taper = "elliptical"
profile = "trishear"
tip_depth = 1200  # m below the surface
trishear_angle = 60
propagation = 2
trace = [[9000, 10500], [9000, -500]]
```

The fault does not reach the surface, and the ground above its tip folds
over a triangular shear zone. With `propagation = 2` the tip climbs 2 m
for every metre of slip, so the fold tightens and the fault approaches
the surface. Rivers deflect around the growing anticline.

**Folding the buried layers. Example 38_trishear_folded_layers:** the
same kind of fold, but with

```toml
[structure]
fold_layers = true
fold_depth_step = 10  # m
```

every buried layer moves by the displacement at its own depth. A
carbonate platform built before the fault starts (at 150 ka) is folded
as a whole: limbs dip more than the growth strata above them.
`python examples/structure_analysis.py 38_trishear_folded_layers` gives
the limb dips along a row.

**Fault-bend fold and piggy-back basin. Example 32_fault_bend_piggyback:**

```toml
[[fault]]
factor = 8
type = "reverse"
dip = 25
hw_side = 1
taper = "none"
profile = "fault_bend"
detachment_depth = 2000  # lower flat
flat_depth = 400  # upper flat under the foreland
lateral = true  # the sheet carries its columns
lateral_decay = 0
trace = [[6000, 10500], [6000, -500]]
```

The thrust sheet rides from the lower flat up the ramp onto the upper
flat. It carries a basin on its back, which fills while it moves.

**Detachment fold. Example 33_detachment_fold_growth:** `profile =
"detachment_fold"` with `detachment_depth = 1500` and `fold_width = 3000`
m. A symmetric fold over a weak layer forms, with growth strata thinning
onto its crest.

**Thrust sequences. Examples 37 and 39.**

`[thrust_sequence]` makes one of several faults slip at a time.

Example 37 is a critical-taper wedge:

```toml
[thrust_sequence]
faults = [1, 2, 3]  # hinterland to foreland
rule = "taper"
critical_taper = 3  # degrees
```

The front thrust is active while the wedge is steeper than its critical
taper. Erosion or sedimentation that lowers the taper brings the thrust
in the hinterland back into action (out of sequence).

Example 39 stacks the thrust sheets:

```toml
[thrust_sequence]
faults = [1, 2]
rule = "slip"
slip = 600  # m on each before the next
[structure]
stack_thrusts = true
```

Each sheet slips 600 m, then the next one in front of it takes over
(forward-breaking). With `stack_thrusts = true` (and `lateral` faults)
each sheet is carried over its footwall, and the sediment it buries is
summed in `FAULT_BURIED`. The stratigraphy is then repeated in the
wells.

**Thrust load and foredeep. Example 35_thrust_load_foredeep:** the
thrust sheet itself loads an elastic plate (chapter 20):

```toml
[flexure]
elastic_thickness = 500
tectonic_density = 2600  # the thrust sheet loads the plate
```

A foredeep sinks in front of the range and fills.

**Range and foreland. Example 34** adds stream-power erosion of the
range, and **example 36** orographic rain (chapter 11).

## 20. Flexure and thermal subsidence

**Flexure.** `[flexure]` bends an elastic plate of thickness
`elastic_thickness` (Te, m) under the changing load. The load is the
sediment, the water and, with `tectonic_density` above 0, the uplift of
thrusts and folds. `elastic_thickness = 0` gives local (Airy) isostasy.
`FLEX_DEFLECTION` is the deflection (m, positive down).

**Thermal subsidence. Example 27_flexural_sag_delta:**

```toml
[flexure]
elastic_thickness = 1000  # flexural parameter about 5 km
sediment_density = 2300

[thermal]
beta = "examples/27_flexural_sag_delta/maps/beta.grid"  # stretching factor
rift_end = -2000  # ka: stretching ended 2 Myr before the start
time_constant = 62800  # ka
```

A stretched basin cools and sinks, fastest where `beta` is highest. The
delta that fills it loads the plate and deepens the sag further.
`THERMAL_SUBS` is the thermal part.

**Try:**
- `elastic_thickness = 0`: the load is compensated right under itself.
- `elastic_thickness = 5000`: the plate spreads the load widely.

FILE_FORMATS.md, section 4b, gives the details.

## 21. Salt

**Example 45_salt_withdrawal_minibasins:**

```toml
[salt]
thickness = "examples/45_salt_withdrawal_minibasins/maps/salt.grid"  # m
roof = "examples/45_salt_withdrawal_minibasins/maps/roof.grid"  # m of overburden at the start
viscosity = 1e+17  # Pa s
load_spread = 500  # m
salt_density = 2200
overburden_density = 2300
```

A viscous salt layer lies under the model. Where the delta loads it, it
flows away toward thin roofs:
- minibasins sink under the depocentres;
- salt rises in walls and diapirs between them.

`SALT_THICKNESS` and `SALT_ROOF` are written every step. `load_spread`
smooths the head over the strength of the overburden. Set it too small
and the salt collapses into single-node diapirs.

**Try:** a lower `viscosity` gives faster withdrawal and deeper
minibasins.

## 22. Starting from an interpretation

**Example 59_imported_fault_interpretation** builds a half-graben on a
UTM grid from interpretation exports:

```toml
[grid]
cellside = 100
xorigin = 612000  # m (UTM) of node (0, 0)
yorigin = 4210000
rotation = 20  # degrees clockwise

[[bedrock_unit]]  # soft pre-rift cover
base = { file = "examples/59_imported_fault_interpretation/interpretation/cover_base_depth.xyz", z_factor = -1 }
erodibility = 4
fractions = [0, 0.2, 0.8]

[[fault]]  # border fault
factor = 0.6
type = "normal"
trace = { file = "examples/59_imported_fault_interpretation/interpretation/faults.csv", name = "F1" }
# ...
[[fault]]  # from fault sticks
trace = { file = "examples/59_imported_fault_interpretation/interpretation/fault_sticks.xyz", name = 1 }
```

- Fault traces come from a CSV of named lines or from fault sticks (a
  stick number). They are given in world coordinates and turned into
  model coordinates by `[grid]`.
- A depth horizon (`z_factor = -1`: positive down) is resampled on the
  grid as the base of a bedrock unit.
- The bathymetry can be imported the same way.

§3 lists the formats.

---

# Part IV: Results and workflow

## 23. Reading the results

A result (`.grid` text or `.gridb` binary) holds:
- the grid;
- the initial state;
- for every step: the time, the sea level, the surface (`SURFACE_P<n>`),
  the composition of the step (`SED1`, ...) and the maps of the
  processes that ran (§5).

The tools in `examples/` read results; each takes an example name or a
result file:

| Script | Gives |
|---|---|
| `check_examples.py` | measures and `summary.png`: surfaces, thickness, composition, two sections; extra figures for the features a run uses (facies, provenance, budget, sequence, ...) |
| `structure_analysis.py` | limb dips, throw, exhumation and buried strips along a west–east row: `structure_analysis.py 38_trishear_folded_layers` |
| `run_examples.py` | runs several examples at a time (`-j 2`) |

`python sedarch_check.py <result.gridb> --png summary.png` gives the
measures and summary figure of any result. The GUI shows the same in its
**Check** and **Visualize** tabs.

Two more tools are in SedArchPostPro (the `SedArchPostPro_v1` folder
beside this one). Run them from that folder:

| Tool | Gives |
|---|---|
| `wheeler` | Wheeler diagram, shoreline trajectory, systems tracts and key surfaces along a section: `python -m sedarchpostpro wheeler <result.gridb> <out> [x0 y0 x1 y1]` |
| `sedfault` | throw, throw rate and growth strata along each fault, with the traces read from the run file: `python -m sedarchpostpro sedfault <result.gridb> <run.toml> <out>` |

For 3-D viewing, export to ParaView (chapter 24): `.pvd` files step
through the model as it grows.

The **log** of a run ends with:
- the time taken;
- the sediment budget (how much each process raised and lowered the
  surface);
- the stability table (chapter 28);
- the tables of the features in use: grain-class budget, provenance
  volumes, systems tracts.

Keep it: `python -m sedarch run.toml > run.log 2>&1`. The GUI shows it
in the log panel of the **Run** tab.

## 24. Export to other programs

`export` lists files written after the run, by extension:

| Extension | For |
|---|---|
| `.pvd` (+ `.vts` per step) | ParaView time series; `export_every = n` keeps every n-th step |
| `.vts` | one ParaView file of the final state |
| `.nc` | NetCDF with all steps |
| `.grdecl` | Eclipse corner-point grid of the final layers: porosity, facies, net, provenance (Petrel, ResInsight, OPM) |
| `.zmap`, `.cps` | ZMAP+ and CPS-3 grids of the horizons |
| `.csv`, `.xyz` | tables of the layers and horizons |

**Example 57_deltaic_reservoir_export:**

```toml
export = [
  "examples/57_deltaic_reservoir_export/output/model.grdecl",
  "examples/57_deltaic_reservoir_export/output/model.zmap",
  "examples/57_deltaic_reservoir_export/output/model.cps",
  "examples/57_deltaic_reservoir_export/output/model.csv",
  "examples/57_deltaic_reservoir_export/output/model.xyz",
]
```

With `[[facies]]`, `[provenance]` and `[compaction]` in the run, the
corner-point grid carries facies, net, source and porosity. §6 gives the
details: the layers that are merged, pinch-outs, and coordinates.

The horizons are exported where they lie at the end of the run, with the
uplift and subsidence of tectonics, faults, flexure, thermal subsidence
and salt (`TECTONICS`): depths in the corner-point grid are below
elevation 0, in the frame of the sea level. The result file itself writes
each surface without `TECTONICS`; when you plot a `SURFACE` from it, add
the `TECTONICS` of its step.

## 25. Synthetic seismic and wells

**Example 52_synthetic_seismic_margin** turns the final deposit into
seismic and well logs:

```toml
[synthetic]
matrix_velocity = [5500, 5500, 3500]  # m/s, per sediment
grain_density = [2650, 2650, 2700]
basement_velocity = 2400
basement_density = 2100
frequency = 250  # Hz, Ricker peak
sample_interval = 0.25  # ms
well_step = 0.1  # m

[[seismic]]  # dip line
file = "dip_line.sgy"
y = 5000
[[seismic]]  # strike line
file = "strike_line.sgy"
x = 11500

[[well]]
name = "W1_shelf"
x = 7000
y = 5000
```

How it is computed:
- Porosity comes from `[compaction]`, or from `porosity` and
  `decay_length` given here.
- Velocity follows the Raymer and Wood rock physics, and density
  follows from the porosity.
- Normal-incidence reflectivity is convolved with a Ricker wavelet.

What it writes:
- SEG-Y lines (one row or column; `[min, max]` for a strip; no `x` or
  `y` for a volume);
- LAS 2.0 logs with porosity, velocity, density, impedance, age,
  lithology and the synthetic trace;
- with `[[facies]]` or `[provenance]` in the run, also facies and source
  logs.

The frequency is high here because the example is only a few tens of
metres thick. Use 20–40 Hz to compare with field seismic.

## 26. Provenance, facies, budget and systems tracts

**Provenance. Example 53_rift_provenance_fans:**

```toml
[provenance]
basement = "bedrock"
channel = ["axial", "footwall", "footwall", "dipslope"]  # one per channel source
```

Each sediment is carried as one copy per source. Sources with the same
name are counted together. The result has:
- `PROV_<NAME>` maps (the part of each step's deposit from each source);
- the source volumes in the log;
- source curves in the wells;
- `sources` in `[[measure]]` tables.

Growth, pelagic rain and bedrock units can be named too (§4o).

**Facies. Example 54_shoreface_facies_cycles:** rules taken in order,
the first that holds wins.

```toml
[[facies]]
name = "fluvial_channel"
water_depth = [-1000, 0]  # above sea level
sediments = [1, 2]
fraction = [0.6, 1]
net = true
[[facies]]
name = "floodplain"
water_depth = [-1000, 0]
[[facies]]
name = "shoreface"
water_depth = [0, 10]
sediments = [1, 2]
fraction = [0.5, 1]
net = true
# ... offshore_transition, shelf_sand (thickness = [0.05, 1000]) ...
[[facies]]
name = "offshore_mud"  # everything else
```

The result has:
- `FACIES` for every step;
- after the run: `NET_TO_GROSS`, `NET_THICKNESS`, `NET_BODY` (the
  connected net bodies, ranked by volume) and `CONNECTED_FRACTION` (the
  part of the net in the largest body).

**Grain-class budget. Example 58_shelf_sediment_budget:**

```toml
[budget]
file = "examples/58_shelf_sediment_budget/output/budget.csv"
```

The file has one row per step and process, with the volume of each grain
class added to or taken from the deposit. The log ends with the totals,
which close on the change of the grid.

**Systems tracts. Example 60_shelf_systems_tracts:**

```toml
[sequence]
file = "examples/60_shelf_systems_tracts/output/sequence.csv"
```

Every step:
- the shoreline of the whole grid is measured: land area, length and
  mean move;
- the relative sea-level change at the shoreline is computed (sea level
  less uplift);
- the tract follows from both:
  - FSST: falling relative sea level;
  - TST: rising, with the shore moving landward;
  - LST: rising, with the shore moving basinward after a fall;
  - HST: rising, with the shore moving basinward after a transgression;
- the key surfaces BSFR, SB, MRS and MFS are placed where the tract
  changes.

The maps are `ACCOMMODATION`, `A_TO_S` and `SYSTEMS_TRACT`. The log ends
with a table of the tracts.

## 27. Changing values, ensembles and calibration

**`--set`** changes any value of the run file:
- the key is its path, with tables separated by `.` and array elements
  counted from 1;
- the value is written in TOML, and a string needs quotes inside the
  shell quotes.

```bash
python -m sedarch run.toml --set "dispersion[1].factor=0.05" \
  --set "time.sealevel_curve[2][2]=-20" --set "output='runs/b/result.gridb'"
```

**`--measures file.toml`** writes measures of the result to
`measures.csv`: thickness, volume, fraction, net-to-gross, elevation,
shoreline, or the misfit to an observed isopach or horizon map. Each can
be taken over a region, by sediment and by source (§7).

**Ensembles. Example 50_delta_supply_ensemble:**

```bash
python -m sedarch --ensemble examples/50_delta_supply_ensemble/ensemble.toml
```

```toml
run = "examples/50_delta_supply_ensemble/run.toml"
output = "examples/50_delta_supply_ensemble/output/ensemble"
method = "morris"
trajectories = 8  # 8 x (4 + 1) = 40 members
levels = 4
seed = 50
threads = 4

[[parameter]]
key = "channel[1].sources[1][5]"  # sand supply
min = 9.82331e-06
max = 4.91165e-05
# ... subsidence, sea level, dispersion (scale = "log")

[[measure]]
name = "shoreline_km"
kind = "shoreline"
# ... volume, sand fraction, net-to-gross in a well area, offshore mud
```

The members run `threads` at a time, each as its own
`python -m sedarch` process. `members.csv` gets the values and
measures of each member, and `sensitivity.csv` the Morris μ* and σ:
which value moves which measure most. Other methods are:
- `latin_hypercube`;
- `grid`;
- `list` (your own members).

**Calibration. Example 51_delta_calibration:** `method = "calibrate"`
with `[[target]]` tables:

```toml
method = "calibrate"  # Nelder-Mead simplex
max_runs = 120
tolerance = 0.02
initial_step = 0.25

[[target]]
measure = "sand_fraction"
value = 0.281419
sigma = 0.005
[[target]]
measure = "isopach_rms_m"  # thickness_misfit against an observed map
value = 0
sigma = 3
```

A simplex search finds the values that bring the measures nearest their
targets (each weighted by 1/σ), running its trial points together.
`best.csv` gets the best fit. The example is a twin experiment: its
observations come from a run with known values, which the calibration
recovers.

## 28. Long runs: checkpoints and stability

**Checkpoints. Example 55_gulf_rift_checkpoints:**

```toml
[checkpoint]
every = 15  # steps: after steps 15, 30, 45 and 60
keep = "all"  # "last" (default): only the newest
```

Each checkpoint (`result_<step>.ckpt`) holds the full state. If a run
stops:

```bash
python -m sedarch --restart examples/55_gulf_rift_checkpoints/output/result_30.ckpt \
  examples/55_gulf_rift_checkpoints/run.toml
```

This goes on from step 30, and the result is the same, byte for byte,
as a run without a stop. With a larger `step_count`, a finished run
runs on. A checkpoint refuses a run file whose inputs have changed. Checkpoints of
older versions are refused too; continue their results with
`continue_from`.

**Stability. Example 56_ria_stability_control:** every run ends with a
table of each explicit scheme. For each it gives:
- the increments it needed and used;
- the largest diffusion number it reached against its limit;
- the calls that a cap cut short.

A warning names the scheme and what to change.

```toml
[stability]
diffusion_number = 0.2  # at most per increment
cap_factor = 15  # on every cap of increments and passes
on_limit = "warn"  # "stop": stop the run when a cap is reached
```

`diffusion_number` sets the sub-steps of slope dispersion (default 1; any
value above 0 is stable, a smaller one is more accurate) and, up to 0.25,
adds increments to hillslope diffusion. `cap_factor` raises the caps that
keep runaway cases short.

**How large is the error of the step?**

```bash
python -m sedarch --check-step examples/12_pinnacle_field/run.toml
```

runs the file three times: as given, with twice the sub-steps, and as
given from a starting surface shaken by up to 5 cm (`--check-shake 0.1`
for 10 cm; the 5 cm is ASSUMED). It reports, for the second and the third
against the first, the mean, the 99th percentile and the largest
difference of the surface at the end, the change in land area and in the
volume of each sediment. When the difference of the step is not larger
than that of the shaken start, more sub-steps cannot be shown to help,
and it says so. It is an estimate, not a bound, and it compares the
model with itself, not with nature. It takes about four times as long as
the run. The results of the second and third runs are written beside the
result, as `result.check2.gridb` and `result.check3.gridb`.

Runs with rivers, stream power or platforms that can drown can differ by
tens of metres at single points between two good runs: judge them by
several starts, not by one map.

## 29. Troubleshooting

| Symptom | What to check |
|---|---|
| The run stops at once with `file:line` | a misspelled key, a wrong type, a map of the wrong size, a missing `factor`, a step count that is not a whole number, missing `diameters` or `base_fractions`; the message says which |
| The run stops with "the balance does not close" | a process changed the volume of sediment by more than it took in and gave out, or raised the rock; the message names the process, the time and the amount. Please report it with the run file |
| Checkerboard or spiky surfaces | the stability table at the end of the log: set `[stability] diffusion_number = 0.2`, or reduce the `step_duration` |
| A warning that a cap was reached | raise `[stability] cap_factor`, or reduce the process strength; `on_limit = "stop"` makes it an error |
| Nothing is deposited | the sources are on the grid (x, y in m from node (0, 0)); the sediment supply has one number per sediment type; `factor` is not 0; the curves are not 0 over the elevations of interest |
| A channel stops in a hollow | it fills closed hollows first; more water or a smaller hollow, or dispersion to smooth the start surface |
| Waves do nothing | `sed_factor` above 0 so that they move sediment; the azimuth is where the waves come *from* (90 = east) |
| A fault moves the wrong side | `hw_side` is relative to the trace direction (chapter 15) |
| Lateral fault motion does nothing | motion under half a cell over the run moves no columns; use a higher rate or smaller cells |
| Different results after a code change | run the examples again into a copy of `examples/` (`run_examples.py`) and compare each result with the stored one (`cmp`): every example must stay byte-identical unless the change is meant to alter results |
| Slow runs | install numba (README), which compiles dispersion and the channel profiles; the channel and dispersion schemes dominate, and waves over mud in shallow water, which need many sub-steps (chapter 6); fewer sediment types, larger cells or longer steps help; an ensemble runs members in parallel (`threads`) |

Two runs of the same input give the same bytes. Any difference
therefore comes from a change in the input or the code.

## 30. Index of examples by topic

| Topic | Examples |
|---|---|
| Dispersion, channels | 01 scree apron, 02 braided gravel sheet, 03 sinuous floodbelt, 04 bird's-foot lobes |
| Turbidity currents | 13 basin-floor lobes, 14 gullied slope (gullies buried by mud) |
| Waves, longshore currents | 05 cuspate wavefront, 07 strandplain drift, 22 longshore spit (longshore currents) |
| Sheet flow | 23 sheetflood fan delta, 40 fan-delta collapse |
| Tides | 06 tidal funnel (the Fly River delta at real size), 21 incised valley fill (the Gironde at real size), 42 macrotidal estuary, 56 ria stability control |
| Carbonate growth | 08 ooid ramp, 09 windward rim, 10 lagoon ring, 11 reef versus river, 12 pinnacle field, 24 reef gap fans, 48 carbonate factory ramp |
| Karst, cementation | 41 karst cycle platform, 49 cemented platform top |
| Pelagic rain, organic matter | 14 gullied slope, 43 pelagic drape and CCD, 44 silled-basin source rock |
| Eroding land | 34 thrust range and foreland, 36 orographic range rain, 47 cuesta scarp retreat |
| Slope failure | 40 fan-delta collapse |
| Compaction, backstripping | 25 compacting mud delta, 46 backstripped shelf margin |
| Sea level | 18 falling-stage wedge, 19 drowning shoreline, 20 cyclothem stack, 21 incised valley fill, 60 shelf systems tracts |
| Extension | 15 half-graben lake, 26 relay ramp rift, 29 listric rollover delta, 31 footwall uplift gulf, 53 rift provenance fans, 55 gulf rift checkpoints, 59 imported fault interpretation |
| Strike-slip | 17 releasing bend trough, 28 offset fan belt |
| Compression | 16 thrust-front wedge, 30 blind thrust fold, 32 fault-bend piggy-back, 33 detachment fold growth, 34 thrust range and foreland, 35 thrust-load foredeep, 37 critical-taper wedge, 38 trishear folded layers, 39 thrust stack repeat |
| Flexure, thermal subsidence | 27 flexural sag delta, 35 thrust-load foredeep, 46 backstripped shelf margin |
| Salt | 45 salt withdrawal minibasins |
| Ensembles, calibration | 50 delta supply ensemble, 51 delta calibration |
| Synthetic seismic and wells | 52 synthetic seismic margin (wells also in 53, 54, 55) |
| Provenance, facies | 53 rift provenance fans, 54 shoreface facies cycles, 57 deltaic reservoir export |
| Export, budget, import | 57 deltaic reservoir export, 58 shelf sediment budget, 59 imported fault interpretation |
| Checkpoints, stability | 55 gulf rift checkpoints, 56 ria stability control |

Each example folder has a `NOTE.md` with its analog, what to look for
and the measured values. [examples/README.md](../examples/README.md)
lists them all.
