# SedArch

SedArch is a set of programs for sedimentary and stratigraphic forward
modelling: simulating sediment transport, carbonate growth, sea-level change,
tectonics, waves and fluvial processes over geological time, and looking at
the results.

| Folder | What it is |
|--------|------------|
| [`SedArch_Python_GUI_v1/`](SedArch_Python_GUI_v1) | the SedArch simulation engine (Python) and its desktop GUI (PySide6): run files, runner, viewer, run comparison |
| [`SAView_v1/`](SAView_v1) | SAView, a GPU-accelerated 4D viewer of stratigraphic models (PyQt6, OpenGL) |
| [`SedArchPostPro_v1/`](SedArchPostPro_v1) | SedArchPostPro: 4D viewer and post-processing tools for SedArch models (PySide6, OpenGL): fitdepth, rockprops, wells, crop, avgmaps, regrid, mcstats, ParaView/NetCDF and GPM HDF5 export |

---

## SAView — 4D Stratigraphic Viewer

A GPU-accelerated desktop application for visualising **4D geological sequence models**: SedArch results (`.grid`, `.gridb`) and run files (`.toml`), and surfaces and models from other programs (X Y Z points, IRAP, Surfer, ESRI ASCII, ZMAP+, HDF5). Built with **PyQt6**, **OpenGL 3.3**, and **NumPy**.

---

### Features

#### 3D View
- GPU-accelerated rendering of multi-layer stratigraphic surfaces using OpenGL 3.3 Core Profile
- Per-vertex sediment lithology colour blending (up to 6 end-members)
- Phong lighting with two-sided illumination and smooth normals
- Vertical exaggeration (1× – 100×)
- Transparent sea-level plane that tracks the simulated sea level at each timestep
- Terrain-following grid lines, stratigraphic boundary perimeters, inner/outer bounding frames
- Wireframe overlay toggle

#### Movable Overlays (drag anywhere to reposition)
| Overlay | Default Position | Description |
|---------|-----------------|-------------|
| **Sediment Legend** | Top-right | Colour swatches for each sediment; click a swatch to recolour |
| **Ternary Triangle** | Bottom-right | Triangular gradient showing blends of 3 selectable corner sediments; click a corner label to reassign which sediment it represents |
| **XYZ Compass** | Bottom-left | Live orientation indicator that rotates with the camera |
| **North arrow** | Top-left (fixed) | Points to north, turning with the camera; also in the top-right of the XY plan view. North is map north of the grid (the grid's `rotation`, clockwise); the grid convergence of a map projection is not applied |

#### Animation Players
| Player | Controls | Drives |
|--------|----------|--------|
| **Timestep** | ⏮ Rewind · ▶ Play / ⏸ Pause | Advances geological time; updates sea level, grid and strati lines |
| **Layer** | ⏮ Rewind · ▶ Play / ⏸ Pause · ⏭ End | Steps through deposited layers; synchronised with Timestep slider |

Both players share the same position counter and remain in sync. **Show all layers** displays every deposited surface from layer 0 up to the current position (stratigraphic build-up).

#### 2D Cross-Sections
Three dockable cross-section panels render CPU-side raster images:
- **XY** — plan view (horizontal slice)
- **XZ** — W–E vertical section
- **YZ** — S–N vertical section

All sections update in real time as the timestep changes and support the same lithology colouring as the 3D view.

#### Colour
The **Colour** group of the control panel chooses what the surfaces are
coloured by, in the 3-D view and the sections:

| Colour by | Values |
|-----------|--------|
| Lithology (sediment mix) | blend of the sediment colours by fraction (default when there are sediments) |
| Elevation / the surface value | z of each surface (default for imported surfaces) |
| Layer thickness | surface minus the surface below it |
| SED*k* fraction | fraction of one sediment, 0 – 1 |
| Other maps | maps stored with each time step: `ERG_MAP`, `ERG_VX`, `TECTONICS`, ... in `.grid`/`.gridb`; `EROSION`, `DEPODEPTH`, `WAVE_...`, `ERODABILITY...` in HDF5 models |

Values are shown with a colour map (Viridis, Turbo, Terrain, Bathymetry,
Rainbow, Cool–warm, Grey; **Rev.** reverses it) over their range in all
time steps, or over a range you set (untick **Auto range**). A colour bar
replaces the sediment legend and ternary in the 3-D view (drag it to move it).
A level surface in the 3-D view has exactly the colours of the sections and
the colour bar; the lighting only brightens or darkens slopes a little.

#### Sea-Level Curve
A dockable time-series chart shows the simulated sea-level history. Click any point on the chart to jump to that timestep.

#### Controls Panel
Left-hand dockable panel exposes:
- Timestep slider + spinbox + Play controls
- Layer slider + Play controls + **Show all layers** checkbox
- Display toggles: sea-level plane, wireframe, grid, inner/outer frames, stratigraphic lines
- Surface opacity slider
- Vertical exaggeration slider
- Camera reset

---

### Mouse & Keyboard Controls

#### 3D View — Mouse
| Action | Result |
|--------|--------|
| Left-drag | Orbit (azimuth + elevation) |
| Middle-drag / Scroll wheel | Zoom |
| Right-drag | Pan (vertical translation) |
| Left-click on legend swatch | Open colour picker for that sediment |
| Left-click on ternary corner label | Reassign which sediment appears at that corner |
| Left-drag on any overlay | Reposition legend / compass / ternary |

#### Keyboard
| Key | Action |
|-----|--------|
| `R` | Reset camera |
| `W` | Toggle wireframe overlay |
| `A` | Toggle all layers |
| `S` | Toggle sea-level plane |

---

### Installation

All commands below are run from the `SAView_v1` folder.

#### Requirements
- Python 3.10 or later
- OpenGL 3.3-capable GPU

#### Quick start (macOS, Windows, Linux)

Use the launcher for your system. The first run makes a private Python
environment in `.venv` and installs `requirements.txt` into it (a few
minutes); later runs start at once. Because SAView then runs in its own
environment, other Python or Qt installs (Anaconda, PyQt5) cannot get in the way.

| System | Start SAView |
|--------|--------------|
| macOS | double-click `run_saview.command`, or `./run_saview.sh [file]` |
| Linux | `./run_saview.sh [file]` |
| Windows | double-click `run_saview.bat`, or `run_saview.bat [file]` |

To rebuild the environment, delete the `.venv` folder and run the launcher again.

> **Qt platform plugin error** (`Could not find the Qt platform plugin "cocoa"`
> / `"windows"` / `"xcb"`): this happens when another Qt (for example Anaconda's
> Qt 5) is found first. SAView makes PyQt6 use its own plugins, and the
> launchers avoid the problem completely. On Linux, if `xcb` still fails, install
> the system library: `sudo apt install libxcb-cursor0`.

#### Install dependencies by hand
```bash
pip install -r requirements.txt
```

**requirements.txt**
```
PyQt6>=6.4.0
PyOpenGL>=3.1.6
PyOpenGL-accelerate>=3.1.6
numpy>=1.22.0
tomli>=2.0; python_version < "3.11"
h5py>=3.8
```

> **Windows note:** If `PyOpenGL-accelerate` fails to build, install the pre-built wheel:
> `pip install PyOpenGL PyOpenGL-accelerate --extra-index-url https://pypi.org/simple`

---

### Running

```bash
# Open with file picker
python main.py

# Load a file directly
python main.py "Example_output/Atoll_With_Rising_Sealevel.grid"
python main.py "Example_output/Atoll_With_Rising_Sealevel.gridb"
python main.py path/to/dispersion_out.grid
python main.py path/to/dispersion.toml
python main.py path/to/surface.xyz      # or .evg .irap .gri .grd .asc .zmap ...
```

---

### Files

| File | What SAView shows |
|------|-------------------|
| `.grid` | SedArch result (text): all time steps. A map file (one grid, no `TIME`) is shown as one surface |
| `.gridb` | The same, binary |
| Unknown keyword format | `KEYWORD = value` text of another program, any extension: you say which keyword is which (below) |
| `.toml` | SedArch run file: the initial state of the run (bathymetry, base fractions, start time and sea level). With `continue_from`, the last state of the result it continues |
| `.xyz` `.evg` `.csv` `.txt` `.dat` `.pts` | X Y Z points (EarthVision `.evg` too) |
| `.irap` `.gri` `.irapbin` | IRAP classic ASCII grid, IRAP (RMS) binary grid |
| `.grd` | Surfer grid: ASCII (DSAA), Surfer 6 binary (DSBB), Surfer 7 binary (DSRB) |
| `.asc` | ESRI ASCII grid |
| `.zmap` `.zmp` | ZMAP+ grid |
| `.hdf5` `.h5` `.he5` | HDF5: a stratigraphic model result (all time steps, sediments, sea level), or else its first 2-D grid as one surface |

#### Results — `.grid`

```
TITLE = "Model name"
SED_DIAMETERS = 1 0.1 0.01 0.001  ← grain sizes in mm (one per sediment)
CELLSIDE = 100                    ← cell width in metres
XORIGIN = 0                       ← grid origin and rotation (optional)
YORIGIN = 0
ROTATION = 0

TIME = 0                          ← simulation time
SEALEVEL = -50                    ← sea level in metres
BATHYMETRY =                      ← first surface, ny rows of nx values
  5.00  4.59  4.18 ...            ← south row first, values west to east
  ...
SED1 =                            ← sediment 1 fraction grid (ny × nx, sums ≈ 1)
  0.50  0.50 ...
  ...
SED2 = ...

TIME = 3                          ← next time step
SEALEVEL = -48
SURFACE_P3 =                      ← surface at the end of the step: SURFACE_<time>,
  ...                               N = minus, P = plus, p = decimal point
SED1 = ...
...
```

- `!` starts a comment.
- Grid dimensions (`nx`, `ny`) are taken from the data.
- Other grids of a time step (`ERG_MAP`, `TECTONICS`, ...) are kept as maps
  to colour by; standard deviations (`<surface>_STDV`) are skipped.
- Up to **6 sediment end-members** (SED1–SED6) are supported.
- Missing sediment arrays default to zero fraction.

#### Results — `.gridb`

Binary form of the same records (little-endian): `SEDGRIDB`, version
(uint32, 1), then records of kind (uint8), keyword length (uint16),
keyword and data. Grids are stored as nx, ny (uint32) and ny rows of nx
float32, south row first. The full layout is in `grid_parser.py`.

#### Run files — `.toml`

SAView reads `[grid]` (cellside, xorigin, yorigin, rotation, nx, ny),
`[bathymetry]` (`file` = a `.grid`/`.gridb` map, `values` or `plane`),
`[sediments]` (diameters, base_fractions: a number, a `.grid` map or
`{ values = [...] }`) and `[time]` (start, sealevel or the first entry of
sealevel_curve, as SedArch does). `include` files are merged; keys
already present win. Paths are relative to the folder SedArch is run
from; SAView looks for them from the current folder, the run file's
folder and the folders above it. A bathymetry imported from an X Y Z or
IRAP file is resampled as SedArch does it (see below).

#### Surfaces from other programs

A surface file is shown as one surface (no sediments, no sea level). The
format is found from the content, so `.txt` or `.dat` can hold any of the
text formats. On opening, SAView shows what it found and asks:

- **z is**: an **elevation**; a **depth** (positive downwards), shown
  going down; or **another property**
  (porosity, thickness, ...): give its name and units. A property is shown
  as a flat map coloured by its values, or as relief if you tick **Show
  its values as relief**.
- **Cell side** (scattered points only): the points are resampled on a
  square grid by linear interpolation on their Delaunay triangulation, as
  SedArch imports a bathymetry; nodes outside the points take the value of
  the nearest point. The suggested cell side is about the point spacing.

X Y Z text: the first three numbers of each line, separated by blanks,
tabs, commas or semicolons; lines starting with `#` or `!` and lines not
starting with a number (headers) are skipped; z ≥ 9999900 is null. Points
on a regular lattice are placed on it directly, without resampling.

Grids are shown node for node: rotated IRAP and Surfer 7 grids keep their
rotation, cells that are not square are resampled to square cells of the
smaller increment, null nodes are filled from the nearest defined node and
the grid is cut to the extent of the defined nodes. Grids of more than 800
nodes a side are thinned for display (the status bar says so).

**Show as** (Display group, for one surface) changes how the values are
shown at any time, in the 3-D view and the sections:

| Show as | The surface |
|---------|-------------|
| Elevation (values up) | the values as heights; the axes show them as they are |
| Depth (values down) | the values as depths below 0; the axes count depth positive downwards |
| Flat map | no relief, only the colours |

The surface keeps the colours of its values whatever it is shown as. An
imported surface is drawn fully opaque and without the sea-level plane.

A run file whose `[bathymetry] file` is an X Y Z, `.evg` or IRAP file is
shown with that file resampled on the run's grid, as SedArch does it
(`cellside`, origin, `nx`, `ny` and `rotation` from `[grid]`, those left
out fitted to the data; `z_factor` applied).

#### Keyword files of other programs

A file of `KEYWORD = value` records (a `!` starts a comment; a grid is
rows of numbers on the lines after its keyword, south row first) is read
whatever its keywords and extension. SedArch's
keywords are tried first. When they do not find the surfaces, SAView lists the
keywords of the file — how often each occurs and whether it holds a
number, numbers, text or a grid — and asks which keyword holds:

| Role | Example | Note |
|------|---------|------|
| Surface of a time step | `TOP`, `HZ`, `SURFACE_*` | needed; `*` patterns, several separated by commas |
| Time | `TIME`, `AGE` | starts a time step; none: each surface is one step |
| Sea level | `SEALEVEL`, `EUSTASY` | |
| Sediment fractions | `SED`, `FRAC` | a prefix: `FRAC1`, `FRAC2`, ... |
| Title, sediment diameters, cell side, X / Y origin, rotation | | the header |

The usual names are filled in already. Other grids of a time step can be
kept as maps to colour by.
**File ▸ Open with Keywords…** (Ctrl+Shift+O) asks for the keywords of any
keyword file, also one SAView would read by itself.

#### HDF5 — `.hdf5`, `.h5`

- **Model results** with a property × time reference layout (`AGESET`,
  `PROPERTIES_REFERENCES`, `REF_<i>_TOP`, `REF_<i>_SED<k>`,
  `REF_<i>_SEALEVEL`, `XCORNERS` / `YCORNERS`, as in GPM results) are shown with all their time steps: time step *j* is
  surface *j* and the sediment fractions of the layer below it, **as
  preserved at the last time** (after later erosion), with the sea level of
  time *j*. Ages are shown in ka; grain sizes are converted from m to mm.
- **Any other HDF5 file**: its first 2-D numeric dataset is shown as one
  surface; the cell side comes from a `cellside` / `cellsize` / `dx`
  attribute (else 1), and `nodata`, `missing_value`, `_FillValue` or
  `ZNULL` mark nulls.

---

### Export

**File ▸ Export** writes the open model in other formats. The model's
origin, cell side and rotation are kept, so every format sits at the same
world coordinates.

| Menu item | Writes | Open in |
|-----------|--------|---------|
| GPM HDF5… | `<name>.hdf5` | GPM and other programs that read GPM results; SAView |
| ParaView… | `<name>.pvd` with `<name>_vts/` (time series), or `<name>.vts` (final state) | ParaView |
| QGIS GeoTIFF… | `<name>_<PROP>.tif`, one per property | QGIS, GDAL, ArcGIS |
| CSV of Properties… | `<name>_<PROP>.csv`, one per property | Excel, Python, GIS (X/Y columns) |
| Image… (Ctrl+E) | PNG / JPEG / BMP of the 3D view | |

**GPM HDF5** has the layout of GPM results: file attributes (`NUMROWS`,
`NUMCOLS`, `ZNULL`, `VERSION` …), a property × time matrix of references
for each property (`REF_<i>_<PROP>` with constants in `REF_<i>_<PROP>_CONST`
and min/max per time in `STATREF_<i>_<PROP>`), `AGESET` / `TIMESET` in
years, corners in world coordinates and sediment diameters in metres.
Properties, in order: `TOP` (element [i, j] is surface j eroded by the
surfaces up to time i), `SED<k>` and `ERODABILITY<k>`, `EROSION`,
`SEALEVEL`, `DEPODEPTH`, then the other maps of the model (for example
waves) and `TOP_SLOPE_X/Y/MAG`. Erosion, depth of deposition and slopes are
worked out from the surfaces when the model does not have them. Nodes
without a value are written as `ZNULL`.

**ParaView**: each time step is a VTK structured grid of the deposited
layers. The point array is `ELEVATION`. The cell arrays are `THICKNESS`,
`DEPOSITION_TIME`, `LAYER`, `SED<k>`, `DOMINANT_SED`, `MEAN_DIAMETER` and
the model's other maps. `TIME` and `SEALEVEL` are field data. The sea
surface is written as a second part. With a time series, *every n steps*
keeps the files small; the last step is always written.

**QGIS GeoTIFF**: Float32, one band per time step, named `T = <t> ka`.
Rotated grids keep their rotation. The no-data value is −9999. An EPSG code
(for example 32631) can be given, otherwise the coordinates are in metres
with no CRS.

**CSV**: columns `IX, IY, X, Y` (node and world coordinates), then one
column per time step `T=<t>ka`; a cell is empty where there is no value.

For both GeoTIFF and CSV the properties are: `SURFACE` (the surface of the
step), `HORIZON` (that surface eroded by all later ones), `THICKNESS` (the
final thickness of the step's layer), `SED<k>` and the model's other maps.
An imported surface has its value instead (for example `ELEVATION_M`).
Choose all steps or the current one.

---

### Example Models

The repository includes example results for a range of depositional systems. Each comes
twice, with the same data: `<name>.grid` (text) and `<name>.gridb` (binary, about 40 % smaller
and faster to open).

| Model | Description |
|-------|-------------|
| `Aggradation_No Fluctuating_Sealevel` | Simple layercake aggradation |
| `Atoll_With_Rising_Sealevel` | Carbonate atoll with rising sea level |
| `CarbonateGrowth_Topography_With_Mound` | Carbonate growth on a mound |
| `Dispersion_Two_Cycle_Sealevel_Fluctuation` | Two-cycle sea-level driven dispersion |
| `Example_Turbite_Fan_&_Channels` | Turbidite fan and channel system |
| `Example_Verticle_Tectonics_out` | Vertical tectonics sequence |
| `Fluvial_Channel_Development` | Fluvial channel migration |

---

### Project Structure

```
SAView_v1/
├── main.py               # Entry point — Qt plugin fix, OpenGL 3.3 config, app setup
├── run_saview.sh         # Launcher, macOS / Linux (makes .venv on first run)
├── run_saview.command    # macOS double-click launcher
├── run_saview.bat        # Windows launcher
├── main_window.py        # Main window, file loading, dock layout, signal wiring
├── gl_view.py            # OpenGL 3D viewer — GPU meshes, overlays, mouse interaction
├── section_view.py       # 2D cross-section raster rendering (XY / XZ / YZ)
├── settings_panel.py     # Left control panel — timestep, layers, display options
├── sea_level_panel.py    # Sea-level time-series chart
├── data_model.py         # Core data structures (GridModel, TimeStep, SED_COLORS)
├── north_arrow.py        # North arrow overlay (3-D view and plan view)
├── colouring.py          # Colour modes (lithology, z, thickness, SEDk, maps) and colour maps
├── grid_parser.py        # Reader of .grid, .gridb, .toml and keyword files
├── keyword_map.py        # Which keyword is which: scan, guess, keyword maps
├── keyword_dialog.py     # Dialog to choose the keywords of a file
├── surface_import.py     # X Y Z, IRAP, Surfer, ESRI and ZMAP+ surfaces
├── triangulation.py      # Delaunay resampling of scattered points
├── hdf5_model.py         # HDF5 model results and grids
├── exporters.py          # Export: GPM HDF5, ParaView (.pvd/.vts), GeoTIFF, CSV
├── export_dialog.py      # Options of File ▸ Export
├── requirements.txt
└── Example_output/       # Seven example results, each as .grid and .gridb
```

---

### Architecture Overview

```
GridParser ──► GridModel ──► GLView (OpenGL 3.3)
                 │              │
                 │         2-D overlays (QPainter)
                 │         ├─ Sediment legend  (movable)
                 │         ├─ Ternary triangle (movable)
                 │         └─ XYZ compass      (movable)
                 │
                 ├──► SectionView × 3  (XY / XZ / YZ)
                 ├──► SeaLevelPanel    (time-series chart)
                 └──► SettingsPanel    (controls)

Signal flow:
  SettingsPanel.stepChanged  ──► GLView, all SectionViews, SeaLevelPanel
  SettingsPanel.layerChanged ──► GLView (layer player)
  GLView.sedColorsChanged    ──► all SectionViews
```

#### Rendering Pipeline (per frame)
1. **GPU surface meshes** — one VAO/VBO per timestep; vertices carry `[xyz | rgb | normal]`
2. **Lithology colour** — computed CPU-side as weighted sum of SED end-member colours, baked into vertex colour attributes
3. **Phong lighting** — fragment shader applies diffuse + ambient; two-sided
4. **Depth-sorted layers** — earlier layers drawn first at reduced opacity
5. **2-D overlays** — drawn via `QPainter` after `paintGL` completes

---

### Sediment Colour System

| Sediment | Default colour | Typical grain size |
|----------|---------------|-------------------|
| SED1 | Orange | Gravel / coarse |
| SED2 | Yellow | Sand |
| SED3 | Brown | Fine sand / silt |
| SED4 | Grey | Clay / mud |
| SED5 | Sky blue | Carbonate |
| SED6 | Pink | Bioclastic |

Colours are fully user-editable — click any swatch in the sediment legend overlay. Changes propagate immediately to all views and the ternary triangle gradient.

---

### Contributing

Pull requests are welcome. For major changes, please open an issue first to discuss the proposed change.

---

## License

GNU General Public License v3.0 — see [LICENSE](LICENSE).
