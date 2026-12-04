# SedArch engine (`sedarch/`)

The `sedarch` package is the SedArch simulation engine. File formats are in
[FILE_FORMATS.md](FILE_FORMATS.md).

## Running

```bash
python -m sedarch examples/08_ooid_ramp/run.toml             # one run
python -m sedarch stage_1.toml stage_2.toml                  # runs in turn
python -m sedarch --keyword examples/08_ooid_ramp/run.toml   # print the keyword text, no run
```

Relative paths in a run file (maps, curves, `output`) are taken from the
current folder, so the examples are run from the project folder
(`examples/<name>/...`). With the environment variable `WSC_RP` set, they
are taken from the run file's folder instead. The log goes to stderr.

From Python:

```python
from sedarch.model.simulation import Simulation

def on_step(step, total, time, top, sealevel):
    print(step, total, time, top.shape, sealevel)
    return False            # True stops the run after this step

sim = Simulation("examples/08_ooid_ramp/run.toml", step_callback=on_step)
sim.run()                   # False when the input could not be read
sim.ok, sim.cancelled, sim.v.outfile
```

`step_callback` is called after each step is written; `top` is a copy of the
surface, shape `(nx, ny)`. The callback does not change the output.

## Package layout

| Module | Contents |
|---|---|
| `cli.py`, `__main__.py` | command line |
| **model/** | |
| `model/simulation.py` | `Simulation`: read input, select processes, step loop, write steps, postprocess |
| `model/model_input.py` | `ModelInput` (all parameters), initial state, output header |
| **io/** | |
| `io/toml.py` | small TOML reader |
| `io/toml_input.py` | run and curve files: checks, keyword text |
| `io/grid_reader.py` | keyword (`KEY = value`) reader |
| `io/grid_input.py` | keyword registry, `INCLUDE`, repeated keywords |
| `io/grid_data.py` | rank and conversion of read values |
| `io/grid_writer.py` | `.grid` text output (`.gridb` through `gridb.py`) |
| `io/gridb.py` | binary results; `gridb_to_text` |
| `io/surface_names.py` | `BATHYMETRY`, `SURFACE_<time>` |
| `io/surface_import.py` | bathymetry from scattered points or an IRAP grid |
| `io/cnum.py` | number reading (`strtod`/`strtof` rules) and `%g` output |
| **core/** | |
| `core/sediment_column.py` | `SedColumn`: layers of sediment thicknesses, erosion, deposition |
| `core/column_grid.py` | `ColumnGrid`: one column per node |
| `core/grid_ops.py` | interpolation, curves, slopes, grid rotation |
| `core/geometry.py` | points (complex numbers) in grid units |
| `core/triangulation.py` | Delaunay triangulation (exact integer geometry) |
| **processes/** | |
| `processes/waves.py` | wave energy: refraction, dissipation, vectors |
| `processes/dispersion.py` | slope and wave dispersion (diffusion) |
| `processes/channels.py` | channel erosion, deposition, rework, refill |
| `processes/channel_paths.py` | down-slope paths, shifting, avulsion, resampling, profiles |
| `processes/basins.py` | sub-basin detection and filling |
| `processes/growth.py` | in-situ growth (carbonates, aggradation) |
| `processes/tectonics.py` | vertical tectonics |
| `processes/faults.py` | kinematic faults |
| `processes/_dispersion_nb.py`, `_channels_nb.py` | dispersion increments and channel profiles compiled with numba (used when numba is installed) |

## The step loop

`Simulation.run()` reads the input (TOML → keyword text → `ModelInput` and
the sediment columns, writing the output header and the initial state
`BATHYMETRY`, `SED1..n`), reports the input, selects the processes (a group
runs when its factor is not zero) and runs `step_count` steps. Each step:

1. adds an empty layer to every column;
2. refills the channels reworked in the previous step (channels with rework);
3. waves: energy map and vectors (`WAVE_ERG_MAP`, `WAVE_ERGVX_MAP`, `WAVE_ERGVY_MAP`);
4. dispersion;
5. channels (and sub-basin filling where a path ends in a basin);
6. growth;
7. tectonics and faults;
8. writes `TIME`, `SEALEVEL`, `SURFACE_<time>`, `SED1..n` and the maps of the step.

Then the `postprocess` command, if any, is run.

## Data

- Grids are `numpy` float32 arrays of shape `(nx, ny)`, indexed `[ix, iy]`
  (files hold `ny` rows, south first, of `nx` values).
- Curves are complex arrays (`x + 1j*y`).
- Tables (sources, …) are `(nparams, nsrc)` arrays.
- Nodes are `(ix, iy)` tuples; node sets are visited in `(iy, ix)` order and
  distance lists are sorted by `(d², iy, ix)`.

## Reproducible results

- Arithmetic is float32 in a fixed order of operations; where float and double
  are mixed, the double expression is computed and then rounded to float32.
- Transcendental functions (sin, cos, pow, exp, tanh, atan2, log10) are
  computed in double with the C library (`math.*`) and rounded to float32.
- Division by zero gives IEEE inf/nan (`np.divide` under `np.errstate`).
- Node sets are visited in `(iy, ix)` order and distance lists are sorted by
  `(d², iy, ix)`.
- The channel path shift counter (`channel_paths._shift_icall`) runs on
  across the runs of one command; the GUI resets it before each run.
- The numba code keeps the order of operations of the Python code (every
  operand float32), so results are the same with and without numba.
