"""Access to the sedarch package (grid files, TOML parameter files).

SedArchPostPro reads and writes SedArch results with the sedarch package. It
is found as an installed package, or in the folder SedArch_Python_GUI_v1
next to SedArchPostPro_v1 (as in the SedArch repository).
"""
from __future__ import annotations

import os
import sys

try:
    import sedarch  # noqa: F401
except ImportError:
    _here = os.path.dirname(os.path.realpath(__file__))
    _repo = os.path.dirname(os.path.dirname(_here))
    _gui = os.path.join(_repo, 'SedArch_Python_GUI_v1')
    if os.path.isdir(os.path.join(_gui, 'sedarch')):
        sys.path.insert(0, _gui)
    import sedarch  # noqa: F401
