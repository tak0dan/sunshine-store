# SPDX-License-Identifier: GPL-3.0-or-later
"""Themes added by hand (themes.py is generated). "opacity" below 100 makes the window see-through.

The five "Site" themes use the palettes of the Sunshine OS website. Rosé Pine and Gruvbox use
the published colour values of those palettes (rosepinetheme.com; morhetz/gruvbox).
"""


def T(id, label, bg, surface, primary, text, accent, opacity=100, source=""):
    return {"id": id, "label": label, "bg": bg, "surface": surface, "primary": primary, "secondary": text, "accent": accent,
            "opacity": opacity, "source": source}


THEMES = [
    T("midnight", "Midnight (translucent)", "#060a18", "#0b1226", "#f3c55a", "#e8dfc4", "#4a68c8", 82, "Sunshine OS website"),
    T("site-sunrise", "Sunrise", "#0e0a1a", "#151024", "#ffb12e", "#f3e6d0", "#d9531e", source="Sunshine OS website"),
    T("site-noon", "Noon", "#f4eedd", "#fbf7ea", "#c96a00", "#241a0c", "#a8500a", source="Sunshine OS website"),
    T("site-ember", "Ember", "#120a08", "#1b0f0b", "#ff6a2b", "#f4dccf", "#a8300f", source="Sunshine OS website"),
    T("site-dusk", "Evening", "#150e28", "#1d1536", "#ff8fa3", "#f0dcea", "#8f4fa8", source="Sunshine OS website"),
    T("rose-pine", "Rosé Pine", "#191724", "#1f1d2e", "#ebbcba", "#e0def4", "#c4a7e7", source="Rosé Pine"),
    T("rose-pine-moon", "Rosé Pine Moon", "#232136", "#2a273f", "#ea9a97", "#e0def4", "#c4a7e7", source="Rosé Pine"),
    T("rose-pine-dawn", "Rosé Pine Dawn", "#faf4ed", "#fffaf3", "#b4637a", "#464261", "#907aa9", source="Rosé Pine"),
    T("gruvbox-dark", "Gruvbox Dark", "#282828", "#3c3836", "#fabd2f", "#ebdbb2", "#d65d0e", source="Gruvbox"),
    T("gruvbox-light", "Gruvbox Light", "#fbf1c7", "#f2e5bc", "#af3a03", "#3c3836", "#b57614", source="Gruvbox"),
]
