# SPDX-License-Identifier: GPL-3.0-or-later
"""Sunshine Store is a graphical front end: everything it does is done by UNI's engine.

This finds that engine. An installed UNI package comes first. While developing, a checkout next
to this one (or UNI_PATH) is used instead.
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
NEEDED = "0.4.0"
for _path in (os.environ.get("UNI_PATH"), os.path.join(_HERE, "..", "..", "UNI-pkg-manager")):
    if _path and os.path.isdir(os.path.join(_path, "uni", "engine")):
        sys.path.insert(0, os.path.abspath(_path))
        break

try:
    import uni
    from uni.engine import (actions, addons, appimage, backend, categories, icons, index, news, prefs, themes,  # noqa: F401
                            themes_extra, widgets, windows)
except ImportError as exc:      # pragma: no cover
    sys.exit(f"Sunshine Store needs UNI {NEEDED} or newer (package uni-pkg): {exc}\n"
             "https://github.com/tak0dan/UNI-pkg-manager")

if tuple(int(x) for x in uni.__version__.split(".")[:2]) < tuple(int(x) for x in NEEDED.split(".")[:2]):
    sys.exit(f"Sunshine Store needs UNI {NEEDED} or newer; this is {uni.__version__}.")
