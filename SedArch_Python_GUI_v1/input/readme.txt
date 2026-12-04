This directory contains sample input files for SedArch.
All these files produce simple models meant to illustrate
the use of various parameters.

Run them from the project folder (the folder that holds input/):

  python -m sedarch input/aggradation.toml

or open them in the GUI (python sedarch_gui.py). The result goes to the
output subdirectory (the "output" key of the run file).

Files:
  *.toml          run files (TOML): grid, bathymetry, sediments, time and processes
  maps/*.grid     grids (bathymetry, tectonic maps): an optional header
                  (NX, NY, CELLSIDE, XORIGIN, YORIGIN, ROTATION), then
                  NAME = and one row of values per line, south row first
  curves/*.toml   curves (sea level, depth and time multipliers): curve = [[x, y], ...]
  imported/       scattered X Y Z points for bathymetry import

Edit these files with a text editor. The formats are described in
docs/FILE_FORMATS.md.
