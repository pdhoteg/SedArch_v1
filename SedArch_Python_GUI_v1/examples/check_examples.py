"""Measures and figures for the example runs.

    python examples/check_examples.py            # every example with a result
    python examples/check_examples.py 04_birdsfoot_lobes ...

For each example it reads output/result.gridb, prints measures to compare
with the analog named in NOTE.md and writes output/summary.png: initial and
final surface with the shorelines, deposit thickness and composition, and a
west-east and a south-north section coloured by composition. The measures
and the figure come from sedarch_check.py, which works on any result.
"""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from sedarch_check import Result, measures, figure  # noqa: E402

# Section lines: (west-east row y in km, south-north column x in km)
SECTIONS = {'01_scree_apron': (5.2, 3.5), '15_halfgraben_lake': (5.0, 8.0),
            '16_thrustfront_wedge': (5.0, 6.0),
            '17_releasing_bend_trough': (5.0, 7.5),
            '10_lagoon_ring': (5.0, 8.0), '12_pinnacle_field': (4.5, 7.5),
            '13_basin_floor_lobes': (5.0, 10.0),
            '14_gullied_slope': (4.5, 6.0),
            '28_offset_fan_belt': (5.0, 5.5),
            '33_detachment_fold_growth': (5.0, 9.0),
            '43_pelagic_drape_ccd': (5.0, 7.0),
            '45_salt_withdrawal_minibasins': (2.0, 12.5)}


def main(argv):
    names = argv or sorted(n for n in os.listdir(HERE)
                           if n[:2].isdigit() and os.path.isdir(
                               os.path.join(HERE, n)))
    for name in names:
        res = os.path.join(HERE, name, 'output', 'result.gridb')
        if not os.path.exists(res):
            print(f'{name}: no result yet')
            continue
        r = Result(res)
        print(f'\n{name}')
        for k, v in measures(r).items():
            print(f'  {k:34s} {v}')
        title = open(os.path.join(HERE, name, 'run.toml')).readline()
        ysec, xsec = SECTIONS.get(name, (5.0, 8.0))
        figure(r, os.path.join(HERE, name, 'output', 'summary.png'),
               f'{name}: {title[2:].strip()}', ysec, xsec)


if __name__ == '__main__':
    main(sys.argv[1:])
