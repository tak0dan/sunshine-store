# SPDX-License-Identifier: GPL-3.0-or-later
"""Translations of the store's own texts: English (the source), Ukrainian, Spanish and French.

tr("English text") gives the text in the chosen language; a text with no translation comes back as
the English it was written in, so nothing ever shows as an id. Texts with values in them use
{0}, {1} ... and are filled in after translating: tr("Saved to {0}").format(path).

The language: SUNSHINE_STORE_LANG, then the file ~/.config/sunshine-store/language (one code, or "auto"),
then the system locale (LC_ALL, LC_MESSAGES, LANGUAGE, LANG). The catalogues are the catalog_<code>.py files
beside this one, each a dict called STRINGS.
"""
from __future__ import annotations

import importlib
import locale
import os
import re

SUPPORTED = ("en", "uk", "es", "fr")
NAMES = {"en": "English", "uk": "Українська", "es": "Español", "fr": "Français"}
_catalog: dict = {}
_current = "en"


def config_file() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "sunshine-store", "language")


def _code(value: str) -> str:
    """'uk_UA.UTF-8' -> 'uk'; '' or an unsupported language -> ''."""
    code = re.split(r"[_.@:-]", (value or "").strip().lower())[0]
    return code if code in SUPPORTED else ""


def saved() -> str:
    """What the user chose: a language code, or 'auto'."""
    try:
        with open(config_file(), encoding="utf-8") as f:
            value = f.read(40).strip().lower()
    except OSError:
        return "auto"
    return value if value in SUPPORTED else "auto"


def save(value: str) -> None:
    value = value if value in SUPPORTED else "auto"
    os.makedirs(os.path.dirname(config_file()), exist_ok=True)
    with open(config_file(), "w", encoding="utf-8") as f:
        f.write(value + "\n")


def detect(env: dict | None = None) -> str:
    env = os.environ if env is None else env
    forced = _code(env.get("SUNSHINE_STORE_LANG", ""))
    if forced:
        return forced
    choice = saved()
    if choice != "auto":
        return choice
    for name in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        for part in env.get(name, "").split(":"):     # LANGUAGE is a list: uk:en
            if _code(part):
                return _code(part)
    try:
        return _code(locale.getlocale()[0] or "") or "en"        # Windows has no LANG
    except (ValueError, TypeError):
        return "en"


def set_language(code: str) -> str:
    global _catalog, _current
    code = code if code in SUPPORTED else "en"
    _catalog = {} if code == "en" else dict(importlib.import_module("catalog_" + code).STRINGS)
    _current = code
    return code


def current() -> str:
    return _current


def tr(text: str) -> str:
    return _catalog.get(text, text)


set_language(detect())
