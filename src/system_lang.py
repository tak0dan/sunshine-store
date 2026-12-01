# SPDX-License-Identifier: GPL-3.0-or-later
"""Which theme a new user starts with. People whose system is set up for Ukrainian, Spanish or French
get Scout Camp (Plast). It looks at the locale and at what KDE Plasma, Xfce and Hyprland have set,
including keyboard layouts (Hyprland has no language setting of its own). Only read on first start.
"""
from __future__ import annotations

import glob
import os
import re

PLAST_THEME = "world-plast"
# language codes (locales) and keyboard layout codes, which differ for Ukrainian: "uk" vs "ua"
LANGUAGES = {"uk", "es", "fr"}
KEYBOARDS = {"ua", "es", "latam", "fr"}


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(1_000_000)
    except OSError:
        return ""


def _language(value: str) -> str:
    return re.split(r"[_.@-]", value.strip().lower())[0]


def locales(env: dict, config: str, home: str) -> list:
    """Language codes the session and the desktops are set to."""
    values = []
    for key in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        values += env.get(key, "").split(":")
    for name in ("plasma-localerc", "kdeglobals"):                        # KDE Plasma
        values += _ini_values(_read(os.path.join(config, name)), ("[Formats]", "[Translations]", "[Locale]"),
                              ("LANG", "LANGUAGE", "Language"))
    values += re.findall(r"^Language=(.+)$", _read(os.path.join(home, ".dmrc")), re.M)      # Xfce's login language
    for path in _hypr_files(config):                                      # env = LANG,uk_UA.UTF-8
        values += re.findall(r"""^\s*(?:hl\.)?env\s*[=(]\s*["']?(?:LANG|LANGUAGE|LC_MESSAGES)["']?\s*,\s*["']?([\w.@:-]+)""",
                             _read(path), re.M)
    return [_language(part) for v in values for part in v.split(":") if part.strip()]


def _ini_values(text: str, groups: tuple, keys: tuple) -> list:
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("["):
            inside = line.strip() in groups
        elif inside and "=" in line:
            key, value = line.split("=", 1)
            if key.strip() in keys:
                out.append(value)
    return out


def _hypr_files(config: str) -> list:
    root = os.path.join(glob.escape(config), "hypr")
    found = []
    for pattern in ("*.conf", "*.lua", "*/*.conf", "*/*.lua", "*/*/*.conf", "*/*/*.lua"):
        found += glob.glob(os.path.join(root, pattern))
    return sorted(found)[:300]


def keyboards(config: str) -> list:
    """Keyboard layouts set in KDE Plasma, Xfce and Hyprland."""
    values = _ini_values(_read(os.path.join(config, "kxkbrc")), ("[Layout]",), ("LayoutList",))
    xfce = _read(os.path.join(config, "xfce4/xfconf/xfce-perchannel-xml/keyboard-layout.xml"))
    values += re.findall(r'name="XkbLayout"[^>]*value="([^"]*)"', xfce)
    for path in _hypr_files(config):                                      # kb_layout = us,es,ua   or   kb_layout = "us,es"
        values += re.findall(r"""^[ \t]*kb_layout[ \t]*=[ \t]*["']?([A-Za-z, ]+)""", _read(path), re.M)
    return [part.strip().lower() for v in values for part in v.split(",") if part.strip()]


def preferred_theme(env: dict | None = None, home: str | None = None) -> str:
    """The theme for a first start, or "" to keep the usual default."""
    env = dict(os.environ) if env is None else env
    home = home or os.path.expanduser("~")
    config = env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    if LANGUAGES.intersection(locales(env, config, home)) or KEYBOARDS.intersection(keyboards(config)):
        return PLAST_THEME
    return ""
