# SedArch

SedArch is a set of programs for sedimentary and stratigraphic forward
modelling: simulating sediment transport, carbonate growth, sea-level change,
tectonics, waves and fluvial processes over geological time, and looking at
the results.

| Folder | What it is |
|--------|------------|
| [`SedArch_Python_GUI_v1/`](SedArch_Python_GUI_v1) | the SedArch simulation engine (Python) and its desktop GUI (PySide6): run files, runner, viewer, run comparison |
| [`SedArchPostPro_v1/`](SedArchPostPro_v1) | SedArchPostPro: 4D viewer and post-processing tools for SedArch models (PySide6, OpenGL): fitdepth, rockprops, wells, crop, avgmaps, regrid, mcstats, ParaView/NetCDF and GPM HDF5 export |
| [`SedArch_Paleobathymetry/`](SedArch_Paleobathymetry) | paleobathymetry by 3D backstripping, with a browser GUI: restores present-day horizons to their paleo water depth, tied to well and facies data, and writes SedArch_v1 start surfaces (`BATHYMETRY` `.grid` / `.xyz`) |

See the README of each folder for installation and use.

---

## License

GNU General Public License v3.0 — see [LICENSE](LICENSE).
