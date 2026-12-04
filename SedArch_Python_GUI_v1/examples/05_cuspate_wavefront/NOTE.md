# Cuspate wavefront: wave-dominated delta

**Setting.** River plus strong onshore swell that moves sediment.

**Nearest analog.** Sao Francisco delta, Brazil.

**What to check.** Smooth arcuate to cuspate shoreline, sand concentrated in a belt along the coast, shoreline advancing about 2 km at the river mouth, mud pushed offshore. Waves breaking on the steep shelf break also build a sand ridge there (a model effect).

Run (from `SedArch_Python_GUI_v1`):

```bash
python -m sedarch examples/05_cuspate_wavefront/run.toml
```

The result is written to `examples/05_cuspate_wavefront/output/result.gridb`; open it in the GUI viewer. `python examples/check_examples.py 05_cuspate_wavefront` prints the measures to compare with the analog.
