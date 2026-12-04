# Sinuous floodbelt: a suspended-load river on a low plain

**Setting.** One mud-rich river, weak reworking, slow subsidence.

**Nearest analog.** Lower Mississippi alluvial valley, USA.

**What to check.** Thin (1-2 m) meander belt with scroll-like loops, sand ribbons in floodplain mud, mud > 50 % of the fill, the belt shifting by avulsion.

Run (from `SedArch_Python_GUI_v1`):

```bash
python -m sedarch examples/03_sinuous_floodbelt/run.toml
```

The result is written to `examples/03_sinuous_floodbelt/output/result.gridb`; open it in the GUI viewer. `python examples/check_examples.py 03_sinuous_floodbelt` prints the measures to compare with the analog.
