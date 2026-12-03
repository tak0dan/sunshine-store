# SPDX-License-Identifier: GPL-3.0-or-later
"""Sunshine Store is a graphical front end: everything it does is done by UNI's engine.

This finds that engine. An installed UNI package comes first. While developing, a checkout next
to this one (or UNI_PATH) is used instead.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

import enginever
import perms

_HERE = os.path.dirname(os.path.abspath(__file__))
NEEDED = enginever.MINIMUM
for _path in (os.environ.get("UNI_PATH"), os.path.join(_HERE, "..", "..", "UNI-pkg-manager")):
    if _path and os.path.isdir(os.path.join(_path, "uni", "engine")):
        sys.path.insert(0, os.path.abspath(_path))
        break

_vendor = os.path.join(_HERE, "vendor")      # the .deb only: textual for a distribution whose own is too old
if os.path.isdir(_vendor):
    sys.path.insert(0, _vendor)

# before UNI is imported: an unreadable file would end in a traceback that explains nothing
UNREADABLE = perms.own_files(_HERE, perms.package_dir("uni", sys.path))
if any(f.fatal for f in UNREADABLE):
    perms.stop(UNREADABLE)

# this front end can show npm, pnpm and pip; the engine hides them from one that does not say so
os.environ["UNI_FRONT_END_LANGUAGES"] = "1"

try:
    import uni
    from uni.engine import (actions, addons, appimage, backend, categories, icons, index, news, prefs, themes,  # noqa: F401
                            themes_extra, widgets, windows)
except PermissionError as exc:      # something UNI needs, outside the two folders just checked
    perms.stop(UNREADABLE + [perms.Finding(exc.filename or str(exc), fatal=True)])
except ImportError as exc:      # pragma: no cover
    sys.exit(f"Sunshine Store needs UNI {NEEDED} or newer (package uni-pkg): {exc}\n"
             "https://github.com/tak0dan/UNI-pkg-manager")

def _engine_package() -> str | None:
    """The installed package that owns the engine, found by its file: uni-pkg, uni-pkg-git or any other name."""
    if not shutil.which("pacman"):
        return None
    done = subprocess.run(["pacman", "-Qqo", uni.__file__], capture_output=True, text=True)
    return done.stdout.strip() or None


if not enginever.satisfies(uni.__version__):
    _package = _engine_package()
    sys.exit(f"Sunshine Store needs UNI {NEEDED} or newer; this is {uni.__version__}"
             + (f", from the package {_package}. Update that package." if _package else f" ({uni.__file__})."))
