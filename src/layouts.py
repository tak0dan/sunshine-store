# SPDX-License-Identifier: GPL-3.0-or-later
"""The store's layouts. A layout decides where navigation sits, what the first page is made of
and how an app is drawn. Colours come from the theme, so every layout works with every theme.

Pure data: the window, the terminal interface and the website generator all read it.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Layout:
    id: str
    label: str
    about: str
    nav: str = "top"             # "top": header switcher; "side": sidebar; "rail": narrow icon column; "bottom": dock
    hero: str = "carousel"       # "carousel", "wide", "dial", "mosaic", "none"
    categories: str = "tiles"    # "tiles", "chips", "dial", "list"
    card: str = "tile"           # "tile", "soft", "line", "poster", "compact", "framed", "story"
    news: str = "panel"          # "panel", "corner", "column", "ticker", "none"
    card_width: int = 300
    card_height: int = 104
    gap: int = 14
    page_width: int = 1080
    legend: bool = True
    shelf_size: int = 9
    side: int = 24              # the least space left and right of a page


LAYOUTS = (
    Layout("modern", "Modern", "A header switcher, a carousel, colourful category tiles and rounded app cards. The default."),
    Layout("classic", "Classic", "The familiar sidebar, a featured banner and cards framed in their source's colour.",
           nav="side", categories="chips", card="framed", card_width=330, card_height=124, page_width=1400),
    Layout("sleek", "Sleek", "Underlined tabs, a wide banner, category chips and soft borderless cards with room to breathe.",
           hero="wide", categories="chips", card="soft", card_width=340, card_height=112, gap=18, page_width=1160,
           legend=False, shelf_size=6),
    Layout("minimal", "Minimalistic", "Nothing but the apps: text navigation, plain lines, no banner and no decoration.",
           hero="none", categories="chips", card="line", news="none", card_width=640, card_height=66, gap=2,
           page_width=860, legend=False, shelf_size=6),
    Layout("gaming", "Gaming", "Like a gaming browser's start page: a thin icon bar, a speed dial, and a corner with news, trends and controls.",
           nav="rail", hero="dial", categories="dial", card="poster", news="corner", card_width=190, card_height=226,
           gap=16, page_width=1400, legend=False, shelf_size=6),
    Layout("magazine", "Magazine", "Editorial: one big story beside two smaller ones, a news column and large story cards.",
           hero="mosaic", categories="chips", card="story", news="column", card_width=300, card_height=190, gap=18,
           page_width=1180, legend=False, shelf_size=6),
    Layout("compact", "Compact", "For small screens and long lists: an icon rail, a news line and many small cards.",
           nav="rail", hero="none", categories="chips", card="compact", news="ticker", card_width=240, card_height=58,
           gap=8, page_width=1600, shelf_size=12),
    Layout("dock", "Dock", "Navigation in a dock at the bottom, like on a phone or tablet, with large touchable tiles.",
           nav="bottom", hero="wide", categories="tiles", card="tile", card_width=320, card_height=112, gap=16,
           page_width=1040, legend=False),
    # its numbers are mobile.py's: card_width 360 - 2 * GUTTER, card_height space(6), gap GAP, side GUTTER
    Layout("mobile", "Mobile", "For phones and narrow windows: one column, navigation at the bottom and large touch targets. The default on Android.",
           nav="bottom", hero="wide", categories="chips", card="tile", news="ticker", card_width=336, card_height=128,
           gap=8, page_width=1600, legend=False, shelf_size=6, side=12),
)
IDS = tuple(x.id for x in LAYOUTS)
BY_ID = {x.id: x for x in LAYOUTS}


def get(layout_id: str) -> Layout:
    return BY_ID.get(layout_id, BY_ID["modern"])
