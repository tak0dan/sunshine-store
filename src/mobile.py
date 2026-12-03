# SPDX-License-Identifier: GPL-3.0-or-later
"""The mobile interface: who gets it, and the sizes it is drawn with. No Qt here, the terminal reads it too.

Sizes are not picked by hand: they follow the author's design-math formulas (tokens.py) from one base size.
"""
from __future__ import annotations

import math

import engine  # noqa: F401  (finds UNI)
from uni.engine import prefs, system

ID = "mobile"
BASE, RHO = 16, math.sqrt(2)
GRID = math.gcd(BASE, 4)


def snap(x: float) -> int:
    return int(max(GRID, round(x / GRID) * GRID))


def space(n: int) -> int:
    return snap(BASE * RHO ** n)


def text(n: int) -> int:
    return snap(BASE * RHO ** (n / 2))


def line(size: int) -> int:
    return int(math.ceil(size * (1.2 + 0.4 * BASE / size) / GRID - 1e-9) * GRID)


def duration(distance: float) -> int:
    """Milliseconds a movement over `distance` pixels takes: logarithmically longer for longer travel."""
    return int(round(80 * (1 + math.log(1 + abs(distance) / GRID))))


PAD = space(-1)                               # 12
TOUCH = line(text(0)) + 2 * PAD               # 52: a control; above the usual 44 to 48 minimum for a finger
GUTTER, GAP = space(-1), space(-2)            # 12, 8
RADIUS = space(-1)


def is_android() -> bool:
    probe = getattr(system, "is_android", None)       # a UNI older than the platform facts is never Android
    return bool(probe and probe())


forced = ""                # "mobile" or "desktop": a flag for this run only; the saved choice is left alone


def layout_id(cfg: dict) -> str:
    """The user's layout. Without a choice: mobile on Android, the desktop default everywhere else."""
    chosen = ID if "layout" not in cfg and is_android() else prefs.get(cfg, "layout")
    if forced == "mobile":
        return ID
    return "modern" if forced == "desktop" and chosen == ID else chosen


def narrow_terminal(cfg: dict, argv=()) -> bool:
    """Whether the terminal store uses its narrow arrangement: a flag first, then the layout rule above."""
    if "--mobile" in argv:
        return True
    if "--desktop" in argv:
        return False
    return layout_id(cfg) == ID

