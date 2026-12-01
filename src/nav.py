# SPDX-License-Identifier: GPL-3.0-or-later
"""Back and forward through the pages, for the header button, Alt+Left/Right and the mouse's side buttons.

An entry is a tuple that is enough to show a page again: ("go", key), ("app", app), ("category", id, sub),
("addon", addon) or ("search", query).
"""
from __future__ import annotations

LIMIT = 100


class History:
    def __init__(self):
        self.entries: list = []
        self.at = -1

    @property
    def current(self):
        return self.entries[self.at] if self.at >= 0 else None

    def record(self, entry: tuple) -> None:
        """A page the user opened. Anything that was "forward" of here is gone, as in a browser."""
        now = self.current
        if now == entry:
            return
        if now and now[0] == entry[0] == "search":          # typing is one visit, not one per letter
            self.entries[self.at] = entry
            del self.entries[self.at + 1:]
            return
        del self.entries[self.at + 1:]
        self.entries.append(entry)
        del self.entries[:-LIMIT]
        self.at = len(self.entries) - 1

    def can(self, step: int) -> bool:
        return 0 <= self.at + step < len(self.entries)

    def move(self, step: int):
        """One page back (-1) or forward (+1); None when there is nowhere to go."""
        if not self.can(step):
            return None
        self.at += step
        return self.current
