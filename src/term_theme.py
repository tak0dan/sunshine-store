# SPDX-License-Identifier: GPL-3.0-or-later
"""The terminal's colours for each theme.

The terminal does not copy the window. Its background is picked to be read for a long time (always a
deep "night" colour, also under light themes) and the theme shows in the colour of the letters.
Roles: bg, fg (output), dim (notes), cmd (the command being run), ok, warn, err, info, extra, cyan.
"""
from __future__ import annotations

ROLES = ("bg", "fg", "dim", "cmd", "ok", "warn", "err", "info", "extra", "cyan")


def _p(*values) -> dict:
    return dict(zip(ROLES, values, strict=True))


WORLDS = {
    #                  background  text       notes      command    ok         warning    error      blue       magenta    cyan
    "plast":        _p("#0a1030", "#e9f0dc", "#8792b8", "#f5cf47", "#93d67e", "#ffb347", "#ff7a6b", "#8fb8ff", "#c9a8ff", "#7fe0cf"),
    "cyberpunk":    _p("#0e100f", "#d4b2ae", "#869691", "#ff6f6d", "#009d29", "#a37a00", "#e23d3f", "#0084e3", "#00aabb", "#0090af"),
    "witcher":      _p("#0c0907", "#e6d8b8", "#8d7c62", "#e0b866", "#9dba6a", "#d9963c", "#d9564a", "#8ea9c4", "#b58bb0", "#7fb5a8"),
    "hob":          _p("#06181c", "#e4f6e6", "#6f9a96", "#ffad5c", "#7be08c", "#ffd36b", "#ff7f98", "#76cfe8", "#e69ac8", "#5fe3cf"),
    "new-world":    _p("#11150e", "#ebe7d7", "#a2a587", "#e0bd69", "#a6c078", "#efc579", "#ed8c70", "#9bb9c8", "#d0a6ce", "#82b8a0"),
    "it-takes-two": _p("#120e0e", "#d2b2a8", "#aa8a84", "#ea7f5c", "#358c3d", "#9a7515", "#c65953", "#2b7ecb", "#c85855", "#1486a2"),
    "linkin-park":  _p("#0b0b0b", "#e4e0d8", "#7d7a74", "#ff4d5e", "#a8c97f", "#e8b04a", "#ff2338", "#8aa4bf", "#bf8aa8", "#8cbfba"),
    "arch":         _p("#0f0f10", "#a0bdce", "#8e9294", "#6fa3c0", "#5f845f", "#8e7849", "#a46d69", "#5a7ea2", "#c45b54", "#458395"),
    "sunshine-os":  _p("#0a0716", "#f3e6d0", "#8c7ea6", "#ffb12e", "#a6d48a", "#ffd166", "#ff7059", "#8fb0ff", "#e29ad8", "#86dccb"),
    "endeavouros":  _p("#0b0918", "#e8e4f5", "#827ca6", "#c9a2ff", "#8fd9a8", "#f0c674", "#ff7a93", "#82aaff", "#e59cf0", "#7fdbe6"),
    "minecraft":    _p("#101014", "#f0f0f0", "#8b8b8b", "#ffff55", "#55ff55", "#ffaa00", "#ff5555", "#7a9cff", "#ff55ff", "#55ffff"),
    "valheim":      _p("#110f0e", "#aebad5", "#9e8f83", "#809be1", "#4d8950", "#997621", "#b6645e", "#447fb7", "#f18143", "#1286a2"),
    "outward":      _p("#100f0f", "#d0b4a3", "#9c8f8f", "#e4853f", "#489f4f", "#ad8200", "#d2615b", "#398ddc", "#f3b859", "#0098b9"),
    "abstract-flower": _p("#0b1417", "#f4e3c9", "#7b9da1", "#f17847", "#9ccc8a", "#ffbd67", "#e55f58", "#88bfd0", "#d7a1bd", "#77c8be"),
    "space-nebula": _p("#171624", "#e0def4", "#908ca8", "#ea9a97", "#9ccf9a", "#f2c37f", "#eb6f92", "#8ca9df", "#c4a7e7", "#8bd5ca"),
    "desert": _p("#1a1119", "#f2dfd3", "#a68b8d", "#ffb768", "#a8c879", "#f1c46d", "#ed7052", "#83b5ce", "#d79ab4", "#7dc7bd"),
    "desert-duality": _p("#151923", "#e8e5ee", "#9399a8", "#ff7657", "#a8cc8a", "#efc477", "#f06b77", "#94c9d8", "#c2a8d7", "#7fd2c2"),
    "lofi-kohana":  _p("#110f0f", "#d0b4a3", "#9f8e8d", "#ea823b", "#4eab55", "#b98b00", "#e16962", "#3d98ec", "#7573c4", "#00a4c6"),
}


def _rgb(c: str):
    return [int(c[i:i + 2], 16) for i in (1, 3, 5)]


def _mix(a: str, b: str, t: float) -> str:
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(_rgb(a), _rgb(b)))


def _lum(c: str) -> float:
    r, g, b = ((v / 255 / 12.92 if v / 255 <= 0.03928 else ((v / 255 + 0.055) / 1.055) ** 2.4) for v in _rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _readable(colour: str, bg: str, want: float = 4.5) -> str:
    """The colour, lightened just enough to be read on the dark background."""
    for step in range(11):
        candidate = _mix(colour, "#ffffff", step / 10)
        if contrast(candidate, bg) >= want:
            return candidate
    return "#ffffff"


def palette(theme: dict) -> dict:
    """Curated for the worlds; for every other theme a night version of its own colours."""
    if theme.get("skin") in WORLDS:
        return dict(WORLDS[theme["skin"]])
    bg_t, text_t = theme.get("bg", "#14161c"), theme.get("secondary", "#d8d8d2")
    dark_source = bg_t if _lum(bg_t) < _lum(text_t) else text_t          # a light theme's ink makes its night
    bg = _mix(dark_source, "#05060f", 0.55)
    fg = _readable(_mix(theme.get("primary", "#d8d8d2"), "#ececec", 0.78), bg, 9.0)
    cmd = _readable(theme.get("primary", "#e8c98e"), bg, 7.0)
    return _p(bg, fg, _readable(_mix(fg, bg, 0.5), bg), cmd, _readable("#8fc979", bg), _readable("#e5c07b", bg),
              _readable("#e8737d", bg), _readable("#6cacee", bg), _readable(theme.get("accent", "#c88be0"), bg),
              _readable("#61bfca", bg))


def ansi(p: dict) -> dict:
    """The 16 ANSI foreground codes in a palette."""
    names = ("dim", "err", "ok", "warn", "info", "extra", "cyan", "fg")
    out = {30 + i: p[n] for i, n in enumerate(names)}
    out.update({90 + i: _mix(p[n], "#ffffff", 0.25) for i, n in enumerate(names)})
    return out
