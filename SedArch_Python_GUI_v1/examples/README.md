# Depositional-system examples

Twenty-one runs, each a classic depositional setting, from alluvial fans to atolls,
rift lakes and sea-level cycles. Each one names its nearest real-world analog and
says what to look for in the result, so you can check the model against geology
you know.

All examples use the same grid and time span:

| | |
|---|---|
| Grid | 160 × 100 nodes, 100 m cells (16 km west–east × 10 km south–north) |
| Time | 50 steps of 2 ka (100 ka) |
| Orientation | x west → east, y south → north; land in the west unless stated |
| Sediments | gravel 2 mm, sand 0.25 mm, mud 0.02 mm, plus carbonate (1 mm) grown in place |

## The examples

| Folder | Setting | Processes | Nearest analog |
|---|---|---|---|
| [01_scree_apron](01_scree_apron/NOTE.md) | **Scree apron**: coalescing alluvial fans at a range front | Dispersion · Channels | Death Valley range-front fans (e.g. Hanaupah, Badwater), California |
| [02_braided_gravel_sheet](02_braided_gravel_sheet/NOTE.md) | **Braided gravel sheet**: high-load rivers on a steep plain | Dispersion · Channels | Canterbury Plains (Waimakariri and Rakaia rivers), New Zealand |
| [03_sinuous_floodbelt](03_sinuous_floodbelt/NOTE.md) | **Sinuous floodbelt**: a suspended-load river on a low plain | Dispersion · Channels · Tectonics | Lower Mississippi alluvial valley, USA |
| [04_birdsfoot_lobes](04_birdsfoot_lobes/NOTE.md) | **Bird's-foot lobes**: river-dominated delta into calm water | Dispersion · Channels | Wax Lake and Atchafalaya deltas, Louisiana |
| [05_cuspate_wavefront](05_cuspate_wavefront/NOTE.md) | **Cuspate wavefront**: wave-dominated delta | Dispersion · Channels · Waves | Sao Francisco delta, Brazil |
| [06_tidal_funnel](06_tidal_funnel/NOTE.md) | **Tidal funnel**: tide-influenced delta mouth | Dispersion · Channels | Fly River delta, Gulf of Papua |
| [07_strandplain_drift](07_strandplain_drift/NOTE.md) | **Strandplain drift**: wave-built shoreface fed by longshore drift | Dispersion · Channels · Waves | Nayarit strandplain, Pacific coast of Mexico |
| [08_ooid_ramp](08_ooid_ramp/NOTE.md) | **Ooid ramp**: carbonate ramp without a rim | Dispersion · Waves · Growth | Trucial Coast ramp, Abu Dhabi (Persian Gulf) |
| [09_windward_rim](09_windward_rim/NOTE.md) | **Windward rim**: rimmed carbonate shelf with a reef margin | Dispersion · Waves · Growth · Sea-level curve | Belize barrier reef / Great Bahama Bank margin |
| [10_lagoon_ring](10_lagoon_ring/NOTE.md) | **Lagoon ring**: atoll on a subsiding volcanic cone | Dispersion · Waves · Growth · Tectonics · Sea-level curve | Enewetak / Bikini atolls, Marshall Islands |
| [11_reef_versus_river](11_reef_versus_river/NOTE.md) | **Reef versus river**: mixed carbonate-siliciclastic shelf | Dispersion · Channels · Waves · Growth | Central Great Barrier Reef shelf (Burdekin River), Australia |
| [12_pinnacle_field](12_pinnacle_field/NOTE.md) | **Pinnacle field**: isolated reefs on a drowning ramp | Dispersion · Growth · Sea-level curve | Silurian pinnacle reefs of the Michigan Basin; modern pinnacles of the South China Sea |
| [13_basin_floor_lobes](13_basin_floor_lobes/NOTE.md) | **Basin-floor lobes**: sand-rich turbidite fan | Dispersion · Channels | Navy Fan, California Borderland |
| [14_gullied_slope](14_gullied_slope/NOTE.md) | **Gullied slope**: erosive slope channels and aprons | Dispersion · Channels | Niger Delta and US Atlantic (New Jersey) continental slopes |
| [15_halfgraben_lake](15_halfgraben_lake/NOTE.md) | **Half-graben lake**: rift basin with a fluctuating lake | Dispersion · Channels · Faults · Lake-level curve | Lake Tanganyika and Lake Malawi half-grabens, East African Rift |
| [16_thrustfront_wedge](16_thrustfront_wedge/NOTE.md) | **Thrust-front wedge**: foreland basin in front of a thrust | Dispersion · Channels · Tectonics · Faults | South-Pyrenean foreland (Tremp-Graus basin), Spain |
| [17_releasing_bend_trough](17_releasing_bend_trough/NOTE.md) | **Releasing-bend trough**: pull-apart basin on a strike-slip fault | Dispersion · Channels · Faults | Dead Sea basin; Ridge Basin, California |
| [18_falling_stage_wedge](18_falling_stage_wedge/NOTE.md) | **Falling-stage wedge**: forced regression | Dispersion · Channels · Waves · Sea-level curve | Late Pleistocene forced-regressive wedges, Rhone shelf (Gulf of Lions) |
| [19_drowning_shoreline](19_drowning_shoreline/NOTE.md) | **Drowning shoreline**: transgression | Dispersion · Channels · Waves · Sea-level curve | Holocene transgression of the US mid-Atlantic shelf |
| [20_cyclothem_stack](20_cyclothem_stack/NOTE.md) | **Cyclothem stack**: highstand and lowstand cycles | Dispersion · Channels · Waves · Sea-level curve | Late Pleistocene shelf-margin deltas of the Gulf of Mexico (Lagniappe delta) |
| [21_incised_valley_fill](21_incised_valley_fill/NOTE.md) | **Incised valley fill**: cut at lowstand, filled at rise | Dispersion · Channels · Sea-level curve | Gironde estuary incised valley, France |

Each folder holds:

| File | Content |
|---|---|
| `run.toml` | The run file |
| `maps/*.grid` | Bathymetry and any growth, tectonics or subsidence maps |
| `curves/*.toml` | Dispersion, carbonate and sea-level curves |
| `NOTE.md` | Setting, nearest analog and what to check |
| `output/` | Created by the run

## Running

From the `SedArch_Python_GUI_v1` folder:

```bash
python -m sedarch examples/04_birdsfoot_lobes/run.toml
```

or open the `run.toml` in the GUI. To run several at a time (four in parallel by default):

```bash
python examples/run_examples.py
```

```bash
python examples/run_examples.py -j 2 10_lagoon_ring 15_halfgraben_lake
```

With numba, carbonate-only runs take 7–90 s and runs with channels 1–6 min each; the
whole set takes about 30 min on four cores. Each result (`output/result.gridb`) is
13–29 MB, about 400 MB for all 21.

## Checking the results

```bash
python examples/check_examples.py 10_lagoon_ring
```

prints measures to compare with the analog (the same as the GUI's Check tab, from
`sedarch_check.py`): deposit volume and area, maximum thickness,
net erosion, composition, shoreline advance or retreat, and slope on the deposit. It also
writes `output/summary.png` with:

- the initial and final surface with the shoreline
- a net-thickness map and a composition map
- west–east and south–north sections coloured by composition, with time lines every
  10 ka

Without names it checks every example that has a result. In the GUI, open the run file,
run it, and the Check tab shows these measures next to the example's `NOTE.md`; the Batch
Run tab runs several examples at a time.

## Rebuilding the inputs

The inputs are made by `make_examples.py`. Edit the example there and rebuild:

```bash
python examples/make_examples.py 05_cuspate_wavefront
```

Without names it rebuilds all 21.

## Modelling notes

- Rivers take most of their load from the upland they cut into, so the river examples
  start from an upland about 40 m high falling to the coast at 4 km.
- Source sediment rates mainly control how fast closed basins (lakes, pull-aparts) fill.
- Deep water is kept inside the grid wherever waves are used; shallow water on the grid
  edge lets waves pile up or scour sediment against the boundary.
- Tides are represented by strong dispersion in the intertidal zone (`06_tidal_funnel`).
- Tectonic movement is stored as cumulative uplift (`TECTONICS`), separate from the
  surfaces. A surface's present-day position is the stored surface plus the final
  uplift; `check_examples.py` does this for the sections and maps.
