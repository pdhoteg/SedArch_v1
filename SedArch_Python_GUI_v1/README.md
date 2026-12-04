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
- [Examples](#examples)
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
| **Speed** | Optional numba compilation: the 160 × 100-node examples run in seconds to a few minutes |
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
python sedarch_gui.py examples/04_birdsfoot_lobes/run.toml   # open a run file

# Command line
python -m sedarch examples/04_birdsfoot_lobes/run.toml
# writes examples/04_birdsfoot_lobes/output/result.gridb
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
├── examples/               # 21 depositional-system examples
│   ├── <NN_name>/          # run.toml, maps/, curves/, NOTE.md, output/
│   ├── make_examples.py    # builds the example inputs
│   ├── run_examples.py     # runs them, several at a time
│   └── check_examples.py   # measures and summary figures
└── docs/
    ├── FILE_FORMATS.md     # run files, maps, results
    └── ENGINE.md           # engine layout, step loop, Python API
```

Each run writes its result to the `output` path given in its run file.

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
loaded from a curve file (`curve = [[x, y], ...]`, as in `examples/*/curves/`). An edited curve
is written into the run file as an inline array.

Paths in a run file are relative to the run folder: the project folder for the examples
(their paths read `"examples/<name>/maps/..."`) and for files kept in an `input/` folder
(`"input/maps/..."`), otherwise the run file's own folder.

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
output = "output/result.gridb"  # .grid (text) or .gridb (binary)

[grid]
cellside = 100  # m

[bathymetry]
file = "maps/bathymetry.grid"  # or values = [...], or plane = {...}

[sediments]
diameters = [10, 1, 0.1]  # mm
base_fractions = [0.34, 0.33, 0.33]

[time]
start = -1000  # ka
step_duration = 20  # ka
step_count = 10
sealevel = -100  # m
sealevel_curve = { include = "curves/sealevel.toml" }

[[dispersion]]
factor = 0.1  # m^2/ka
level_curve = { include = "curves/disp_level.toml" }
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

## Examples

[`examples/`](examples/README.md) holds 21 runs (160 × 100 nodes of 100 m, 50 steps of
2 ka), one per classic depositional setting, each with its nearest real-world analog and
what to check:

| Group | Examples |
|---|---|
| Alluvial and fluvial | coalescing alluvial fans · braided gravel plain · meandering river |
| Deltas and coasts | river-dominated delta · wave-dominated delta · tide-influenced delta · strandplain |
| Carbonates | ooid ramp · rimmed shelf · atoll · mixed reef–river shelf · pinnacle reefs |
| Deep water | basin-floor turbidite fan · gullied slope |
| Tectonic basins | half-graben lake · thrust-front foreland wedge · pull-apart trough |
| Sea level | forced regression · transgression · highstand–lowstand cycles · incised valley fill |

Each folder holds the run file, its maps and curves, a note, and the result with a summary
figure (`output/summary.png`: maps, thickness, composition and two sections).
`examples/check_examples.py` prints measures to compare with the analog. See
[`examples/README.md`](examples/README.md) for the full table, run times and how to run them.

---

## Command Line

Run from the project folder:

```bash
# One run
python -m sedarch examples/10_lagoon_ring/run.toml

# Several in turn (a run with continue_from reads the result of the one before)
python -m sedarch stage_1.toml stage_2.toml

# Show the keyword text a run file is turned into (no run)
python -m sedarch --keyword examples/10_lagoon_ring/run.toml
```

Each result goes to the `output` file of its run file. Relative paths are taken from the
current folder (from the run file's folder when the environment variable `WSC_RP` is set).

The engine can also be used from Python, with a callback after every step (see
[`docs/ENGINE.md`](docs/ENGINE.md)):

```python
from sedarch.model.simulation import Simulation

sim = Simulation("examples/08_ooid_ramp/run.toml",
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
