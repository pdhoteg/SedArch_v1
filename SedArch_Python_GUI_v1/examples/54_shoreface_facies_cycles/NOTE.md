# Shoreface facies cycles: facies, net-to-gross and sand bodies

**Setting.** A wave-influenced delta on a shelf through two 20 m sea-level cycles; [[facies]] rules (grain fractions, water depth at deposition, bed thickness) class every step's deposit as fluvial channel, floodplain, shoreface, offshore transition, shelf sand or offshore mud; channel, shoreface and shelf sands are net. The result maps net-to-gross and the part of the net in the largest connected sand body; three synthetic wells log the facies.

**Nearest analog.** regressive-transgressive shoreface cycles of the Upper Cretaceous Book Cliffs (Utah, USA) and the Late Quaternary Rhone shelf, where shoreface sands of each cycle are cut off from the next by transgressive mud.

**What to check.** 0.64 km3 of deposit, up to 29 m, as sea level falls to -15 m and rises to +5 m twice. The log gives the volume of each facies: offshore mud 0.38 km3 (60 %), offshore transition 0.14 (22 %), shelf sand 0.058 (9 %), shoreface 0.049 (8 %), floodplain 0.009 and fluvial channel 0.007 (1 % each); net 0.113 km3, net-to-gross 0.18. The net forms 2683 bodies, but only 3 hold 1 % of the net or more: the largest, 0.094 km3 (84 % of the net), joins the shoreface and shelf sands over the delta front from 6 to 13 km (CONNECTED_FRACTION near 1 there); the river-mouth channel sands near the coast form separate small bodies, the next 0.002 km3 or less. In facies.png net-to-gross is highest along the river course and the mouth; the section shows thin shoreface tongues at 7-10 km and shelf sand beds at 9-13 km inside transition and mud, capped by mud; the wells log transition with a 1.3 m shoreface bed (W1), transition and mud (W2) and mud over a basal shelf sand (W3, 15 % shelf sand). check_examples.py classes the deposits again from the SED maps and water depth (96 % agree: SED holds the top layer of a step), finds the net within 1.1 % of NET_THICKNESS, joins the bodies again (2673, the largest 84 % of the net) and the same largest body as NET_BODY in 99.6 % of the layers.

Run (from `SedArch_Python_GUI_v1`):

```bash
python -m sedarch examples/54_shoreface_facies_cycles/run.toml
```

The result is written to `examples/54_shoreface_facies_cycles/output/result.gridb`; open it in the GUI viewer. `python examples/check_examples.py 54_shoreface_facies_cycles` prints the measures to compare with the analog.
