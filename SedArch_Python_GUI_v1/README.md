# SedArch

**Sedimentary architecture forward modelling, with a desktop GUI**

SedArch simulates how sedimentary basins fill over geological time. On a 2-D grid it
models sediment dispersion, channel flow (with rework and sub-basin filling), carbonate
and in-situ growth, wave energy, sea-level change, vertical tectonics and kinematic
faults, and records the deposits of every time step as a layered stratigraphy.

This repository holds the simulation engine (`sedarch/`, Python) and a **PySide6 GUI**
to build, run, visualise and compare simulations.

---

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Project Structure](#project-structure)
- [Workflow](#workflow)
- [File Formats](#file-formats)
- [Sample Runs](#sample-runs)
- [Command Line](#command-line)
- [Keyboard Shortcuts](#keyboard-shortcuts)
- [License](#license)

---

## Features

| Category | Details |
|---|---|
| **Processes** | Dispersion · Channels (rework, sub-basins) · Growth · Waves · Sea level · Tectonics · Faults |
| **Input** | TOML run files; maps as `.grid`; bathymetry import from X Y Z points or IRAP grids |
| **Output** | `.grid` (text) or `.gridb` (binary) results; PNG export at 200 dpi |
| **GUI** | PySide6 (Qt 6): TOML editor with curve editors, runner with live preview, viewer, run comparison |
| **Visualisation** | 9 plot types: maps, cross-sections, time series, strat columns, net-change maps |
| **Speed** | Optional numba compilation: every sample runs in under a minute |
| **Reproducible** | float32 arithmetic in a fixed order: the same input gives the same output file, with or without numba |

---

## Requirements

| Package | Minimum version |
|---|---|
| Python | 3.9 |
| NumPy | 1.23 |
| PySide6 | 6.4 (GUI only) |
| Matplotlib | 3.6 (GUI only) |
| Numba | 0.59 (optional) |

With numba, dispersion and channel profiles are compiled and run many times faster; without
it the same code runs in plain Python with the same results.

---

## Installation

```bash
cd SedArch_v1/SedArch_Python_GUI_v1

# optional: a virtual environment
python -m venv .venv
source .venv/bin/activate        # Linux / macOS
.venv\Scripts\activate           # Windows

pip install -r requirements.txt  # numpy, PySide6, matplotlib, numba
```

> **Windows Store Python:** if you see `DLL load failed while importing QtCore`, install
> Python from [python.org](https://www.python.org/downloads/) instead.

---

## Quick Start

```bash
# GUI
python sedarch_gui.py
python sedarch_gui.py input/carboclastics.toml   # open a run file

# Command line
python -m sedarch input/carboclastics.toml       # writes output/carboclastics_out.grid
```

---

## Project Structure

```
SedArch_Python_GUI_v1/
├── sedarch_gui.py          # GUI application
├── sedarch/                # simulation engine
│   ├── cli.py, __main__.py # command line: python -m sedarch run.toml
│   ├── model/              # Simulation (step loop), ModelInput (parameters)
│   ├── io/                 # TOML reader, .grid / .gridb reading and writing
│   ├── core/               # sediment columns, grid operations, geometry
│   └── processes/          # waves, dispersion, channels, basins, growth,
│                           # tectonics, faults
├── input/                  # 40 sample run files (*.toml)
│   ├── maps/               # bathymetry and tectonic maps (.grid)
│   ├── curves/             # sea-level, growth, dispersion curves (.toml)
│   └── imported/           # scattered points for bathymetry import
└── docs/
    ├── FILE_FORMATS.md     # run files, maps, results
    └── ENGINE.md           # engine layout, step loop, Python API
```

Results are written to `output/` (created by the first run).

---

## Workflow

### ✏ Input Editor tab

Build or edit a TOML run file. The raw TOML text (bottom of the tab) is the
file; the form fields above it are a convenient way to change the common keys.

| Section | Editable parameters |
|---|---|
| **General** | `title` · `output` (`.grid` or `.gridb`) · `step_count` · `step_duration` (ka) · `start` (ka) |
| **Grid** | `cellside` (m) · bathymetry from a map file (`file`) or a `plane` (`z0`, slopes, `nx`, `ny`) |
| **Sediments** | number of sediment types, `diameters` (mm) and `base_fractions` |
| **Sea Level** | initial `sealevel` and an interactive `sealevel_curve` editor |
| **Dispersion** | `factor` and `level_curve` of the first `[[dispersion]]` group |
| **Growth** | `factor` and `sed_id` of the first `[[growth]]` group |
| **Raw TOML** | the whole file: channels, waves, tectonics, faults, further groups, comments |

**Apply Fields to TOML** writes the fields you changed into the TOML text, one key at a
time; everything else in the file (other groups, comments, `include` curves) is kept.
**Read TOML into Fields** does the reverse after you edit the text. *Save* applies the
changed fields, checks that the text is valid TOML, and writes the file.

**Curve editors** — a table with a live chart. Rows can be added, removed and edited, or
loaded from a curve file (`curve = [[x, y], ...]`, as in `input/curves/`). An edited curve
is written into the run file as an inline array.

Paths in a run file are relative to the run folder: the folder above `input/` for files kept
in an `input/` folder (as in the samples: `"input/maps/..."`, `"output/..."`), otherwise the
run file's own folder.

---

### ▶ Run tab

Execute the simulation and watch it progress in real time.

1. Browse for a `.toml` run file (or it is filled in after saving from the Editor). The *Run Folder*,
   from which the file's relative paths are taken, is filled in from it and can be changed.
2. Click **▶ Run** — the engine starts in a background thread so the UI stays responsive.
3. The **progress bar** and **elapsed timer** update every step.
4. The **live topography preview** (right panel) refreshes after every step — shoreline contour dashed.
5. All simulation output is captured in the **Log** panel.
6. On completion a dialog offers to load the output directly into the Visualizer.
7. **⬛ Stop** stops after the current step; the steps written so far stay in the output file.

A run in the GUI writes the same output file as `python -m sedarch` run from the run folder.

---

### 📊 Visualize tab

Load any `.grid` or `.gridb` result and explore the full time sequence interactively. The
sediment diameters are read from the file (`SED_DIAMETERS`).

| Plot type | Description |
|---|---|
| **Topography Map** | 2-D colour map + shoreline contour; scrub with time slider |
| **Sediment Maps** | surface fraction of each sediment type |
| **E–W Cross-Section** | Centreline elevation profiles, multiple timesteps overlaid |
| **N–S Cross-Section** | Same, perpendicular direction |
| **Sea Level & Shoreline** | Dual-axis time-series: sea level (m) and shoreline position (km) |
| **Grain-Size Timeseries** | Surface sediment fractions at grid centre through time |
| **Strat Column** | Marine vs. terrestrial exposure history at grid centre |
| **Net Change Map** | Final − initial topography (red/blue diverging scale) |
| **Overview** | Six-panel summary dashboard |

Controls: time slider · colormap selector · shoreline / grid toggles · **Export PNG** (200 dpi) · Matplotlib navigation toolbar (zoom, pan, save).

---

### ⚖ Compare tab

Load two results (Run A and Run B) and compare them side by side.

| Plot type | Description |
|---|---|
| **Topography Maps** | Side-by-side colour maps at the same timestep |
| **Cross-sections** | Both runs' centreline profiles overlaid |
| **Sea Level & Shoreline** | Combined time-series on one chart |
| **Grain-size** | Two-panel grain-size timeseries |
| **Difference Map** | A − B elevation + distribution histogram |

A single **synchronised timestep slider** steps both runs together.

---

## File Formats

A run is described in a TOML file:

```toml
title = "A trivial example of dispersion"
output = "output/simple_out.grid"  # .grid (text) or .gridb (binary)

[grid]
cellside = 100  # m

[bathymetry]
file = "input/maps/top_slope_4p_60x40.grid"  # or values = [...], or plane = {...}

[sediments]
diameters = [10, 1, 0.1]  # mm
base_fractions = [0.34, 0.33, 0.33]

[time]
start = -1000  # ka
step_duration = 20  # ka
step_count = 10
sealevel = -100  # m
sealevel_curve = { include = "input/curves/sealevel_rise.toml" }

[[dispersion]]
factor = 0.1  # m^2/ka
level_curve = { include = "input/curves/dispersion_curve.toml" }
```

Process groups are `[[dispersion]]`, `[[growth]]`, `[[channel]]`, `[[wave]]`,
`[[tectonics]]` and `[[fault]]` (as many of each as needed); `continue_from` continues an
earlier result. Unknown keys are errors.

A result (`.grid`) holds a header (`TITLE`, `SED_DIAMETERS`, `CELLSIDE`, `XORIGIN`, `YORIGIN`,
`ROTATION`) and one block per step: `TIME`, `SEALEVEL`, the surface (`BATHYMETRY`, then
`SURFACE_<time>`), `SED1..n` and the optional maps (`TECTONICS`, `FAULT_THROW`, `WAVE_*`).
Grids are written as `ny` rows, south first. A `.gridb` result holds the same in binary
(32-bit floats).

See [`docs/FILE_FORMATS.md`](docs/FILE_FORMATS.md) for the complete reference.

---

## Sample Runs

The 40 samples in `input/` show each process. Run any of them from the GUI or the command
line, from the project folder.

| File | Processes | Grid (nodes) | Steps |
|---|---|---|---|
| `agg_small.toml` | Growth | 3 × 4 | 50 |
| `aggradation.toml` | Growth | 10 × 10 | 10 |
| `atoll.toml` | Growth · Waves · Sea level | 61 × 41 | 30 |
| `atoll_add.toml` | Growth · Waves · Sea level | 61 × 41 | 30 |
| `atoll_mult.toml` | Growth · Waves · Sea level | 61 × 41 | 30 |
| `basins.toml` | Channels · Sea level | 61 × 41 | 20 |
| `bathymetry_import.toml` | Dispersion · Sea level (bathymetry from scattered points) | 61 × 41 | 5 |
| `carb_mound.toml` | Growth · Waves · Sea level | 61 × 41 | 20 |
| `carb_reef.toml` | Growth · Waves · Sea level | 61 × 41 | 20 |
| `carboclastics.toml` | Dispersion · Growth · Sea level | 61 × 41 | 100 |
| `carbonates.toml` | Growth · Sea level | 61 × 41 | 100 |
| `delta.toml` | Dispersion · Channels · Sea level | 61 × 41 | 40 |
| `dispersion.toml` | Dispersion · Sea level | 61 × 41 | 10 |
| `dispersion_long.toml` | Dispersion · Sea level | 61 × 41 | 100 |
| `dispersion_long_sealevel.toml` | Dispersion · Sea level (with an initial `sealevel`) | 61 × 41 | 100 |
| `fault_normal.toml` | Dispersion · Channels · Faults · Sea level | 61 × 41 | 40 |
| `fault_pullapart.toml` | Dispersion · Channels · Faults · Sea level | 61 × 41 | 30 |
| `fault_thrust.toml` | Dispersion · Growth · Faults · Sea level | 61 × 41 | 30 |
| `fluvial.toml` | Growth · Channels · Sea level | 61 × 41 | 5 |
| `fluvial_long.toml` | Dispersion · Growth · Channels · Sea level | 61 × 41 | 50 |
| `fluvial_multi.toml` | Dispersion · Channels · Sea level | 160 × 100 | 11 |
| `fluvial_simple.toml` | Growth · Channels · Sea level | 61 × 41 | 3 |
| `fluvial_volve_1.toml` | Dispersion · Growth · Sea level (stage 1 of 4) | 160 × 100 | 16 |
| `fluvial_volve_2.toml` | Dispersion · Channels · Sea level (continues stage 1) | 160 × 100 | 10 |
| `fluvial_volve_3.toml` | Dispersion · Growth · Sea level (continues stage 2) | 160 × 100 | 16 |
| `fluvial_volve_4.toml` | Dispersion · Channels · Sea level (continues stage 3) | 160 × 100 | 5 |
| `idle.toml` | Sea level only (no transport) | 4 × 3 | 16 |
| `simple.toml` | Dispersion | 4 × 3 | 1 |
| `single_cell.toml` | Growth (single cell test) | 2 × 2 | 2 |
| `stage_1.toml` | Dispersion · Growth · Sea level (stage 1 of 2; tectonics factor 0) | 61 × 41 | 5 |
| `stage_2.toml` | Dispersion · Channels · Tectonics · Sea level (continues stage 1) | 61 × 41 | 5 |
| `tectonics.toml` | Dispersion · Tectonics · Sea level | 61 × 41 | 100 |
| `time_curves.toml` | Dispersion · Channels · Waves · Sea level (two channel groups switched by time curves) | 35 × 35 | 10 |
| `turb_erosive.toml` | Dispersion · Channels · Sea level | 61 × 41 | 50 |
| `turb_fan.toml` | Dispersion · Channels · Sea level | 61 × 41 | 10 |
| `turb_fan_long.toml` | Dispersion · Growth · Channels · Sea level | 61 × 41 | 40 |
| `turb_mound.toml` | Dispersion · Channels · Sea level | 61 × 41 | 9 |
| `turbidites.toml` | Dispersion · Channels · Sea level | 61 × 41 | 50 |
| `waves.toml` | Waves · Sea level | 61 × 41 | 3 |
| `waves_mound.toml` | Dispersion · Waves · Sea level | 61 × 41 | 10 |

Runs that continue an earlier stage (`continue_from`) read that stage's result from
`output/`, so run the stages in order (`stage_1` before `stage_2`, `fluvial_volve_1` to `_4`).

### Depositional-system examples

[`examples/`](examples/README.md) holds 21 larger runs (160 × 100 nodes, 100 ka), one per
classic depositional setting: alluvial fans, braided and meandering rivers, river-, wave-
and tide-influenced deltas, strandplains, carbonate ramps, rimmed shelves, atolls,
pinnacle reefs, turbidite fans, slope gullies, rift, foreland and pull-apart basins, and
sea-level-driven sequences. Each names its nearest real-world analog and what to check,
and `examples/check_examples.py` draws maps and sections to compare with it.

---

## Command Line

Run from the project folder:

```bash
# One run
python -m sedarch input/carboclastics.toml

# Several in turn (stage_2 continues from stage_1's result)
python -m sedarch input/stage_1.toml input/stage_2.toml

# Show the keyword text a run file is turned into (no run)
python -m sedarch --keyword input/simple.toml
```

Each result goes to the `output` file of its run file. Relative paths are taken from the
current folder (from the run file's folder when the environment variable `WSC_RP` is set).

The engine can also be used from Python, with a callback after every step (see
[`docs/ENGINE.md`](docs/ENGINE.md)):

```python
from sedarch.model.simulation import Simulation

sim = Simulation("input/waves.toml",
                 step_callback=lambda step, total, time, top, sealevel: False)
sim.run()
```

---

## Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+N` | New run file |
| `Ctrl+O` | Open TOML run file |
| `Ctrl+S` | Save current file |
| `F5` | Start simulation |

---

## License

GNU General Public License v3.0 — see [LICENSE](../LICENSE).

---

_Built with [NumPy](https://numpy.org/), [PySide6](https://doc.qt.io/qtforpython/),
[Matplotlib](https://matplotlib.org/) and [Numba](https://numba.pydata.org/)._
