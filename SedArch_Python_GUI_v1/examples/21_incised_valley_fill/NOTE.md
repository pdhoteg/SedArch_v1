# Incised valley fill: cut at lowstand, filled at rise

**Setting.** 60 m fall, long lowstand, 65 m rise.

**Nearest analog.** Gironde estuary incised valley, France.

**What to check.** River cuts valleys (here a few m deep) across the exposed shelf during the fall and feeds a lowstand wedge at the shelf edge; the valleys fill with sand at the base and estuarine to marine mud above as sea level rises.

Run (from `SedArch_Python_GUI_v1`):

```bash
python -m sedarch examples/21_incised_valley_fill/run.toml
```

The result is written to `examples/21_incised_valley_fill/output/result.gridb`; open it in the GUI viewer. `python examples/check_examples.py 21_incised_valley_fill` prints the measures to compare with the analog.
