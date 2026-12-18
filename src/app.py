"""Sunshine Store: an app store for Arch (pacman, AUR, Flatpak, AppImage, Snap) on top of the UNI package
manager, in a GNOME Software layout with its own themes."""
from __future__ import annotations

import codecs
import dataclasses
import json
import datetime
import hashlib
import math
import os
import queue
import random
import re
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import threading
import time
import urllib.request

if sys.platform != "win32":                          # Windows has no pseudo-terminal: see PipeReader
    import fcntl
    import pty
    import termios

from PyQt6.QtCore import QEvent, QFileInfo, QLibraryInfo, QObject, QRect, QRectF, QUrl, QSize, Qt, QThread, QTimer, pyqtSignal, QProcess
from PyQt6.QtGui import (QCursor, QDesktopServices, QColor, QFont, QGuiApplication, QIcon, QImageReader, QKeySequence, QLinearGradient, QPainter,
                         QPixmap, QRadialGradient, QPen, QShortcut, QTextCharFormat, QTextCursor)
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QFileIconProvider, QSlider, QSpinBox, QInputDialog,
                             QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
                             QFileDialog, QDialog, QListWidget)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402,F401  (finds UNI; everything below the window comes from it)
try:
    from uni import checked, msstore  # noqa: E402  (checks, undo script, Store probe; UNI releases after 0.8.8)
except ImportError:  # pragma: no cover
    checked = msstore = None
from uni import aur_review
from uni.engine import appupdate, system, actions, addons, categories, icons, index, news, prefs, themes, themes_extra, windows  # noqa: E402
from uni.engine import backend as bk, widgets as widgets_engine  # noqa: E402
import layouts  # noqa: E402
import layouts_ui  # noqa: E402
import nav  # noqa: E402
import perms  # noqa: E402
import system_lang  # noqa: E402
import term_theme  # noqa: E402
import skins  # noqa: E402

# ---- theme engine --------------------------------------------------------------------------------------------

SERIF = '"Cormorant Garamond","Noto Serif","DejaVu Serif",Georgia,serif'
SANS = '"Inter","Noto Sans","DejaVu Sans",sans-serif'
SRC_NAME = {"msstore": "MS Store", "winget": "winget", "addon": "KDE Store", "aur": "AUR", "pacman": "Pacman", "apt": "APT", "dnf": "DNF", "zypper": "Zypper", "xbps": "XBPS", "pkg": "Termux", "flatpak": "Flatpak", "appimage": "AppImage", "snap": "Snap", "wine": "Wine / Proton", "brew": "Homebrew", "npm": "npm", "pnpm": "pnpm", "pip": "PyPI / pip"}
SRC_KIND = {"msstore": "Microsoft Store app", "winget": "Windows app", "aur": "AUR package", "pacman": "Arch package", "apt": "Debian package", "dnf": "RPM package", "zypper": "openSUSE package", "xbps": "Void package", "pkg": "Termux package", "flatpak": "Flatpak app", "appimage": "AppImage", "snap": "Snap", "wine": "Windows app", "brew": "Homebrew package", "npm": "npm package", "pnpm": "pnpm package", "pip": "Python package (isolated environment)"}
VERSION = "0.12.18"
# the distribution's own manager on this computer ("" on Windows), and every kind there is
NATIVE = system.native()
NATIVE_SOURCES = system.NATIVE_SOURCES
ICON_CACHE = os.path.join(index.CACHE, "icons")
JXL_OK = b"jxl" in [bytes(f).lower() for f in QImageReader.supportedImageFormats()]


def _rgb(h: str):
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hex(c) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in c)


def mix(a: str, b: str, t: float) -> str:
    """Blend colour a toward b by t (0..1)."""
    ra, rb = _rgb(a), _rgb(b)
    return _hex(tuple(ra[i] + (rb[i] - ra[i]) * t for i in range(3)))


def rgba(c: str, alpha: float) -> str:
    r, g, b = _rgb(c)
    return f"rgba({r},{g},{b},{alpha})"


def lum(c: str) -> float:
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in _rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def qcolor(c: str, alpha: int = 255) -> QColor:
    r, g, b = _rgb(c)
    return QColor(r, g, b, alpha)


RADIUS, WINDOW_ALPHA = prefs.DEFAULT_RADIUS, 1.0
SKIN_THEME: dict = {}              # the current theme when it has a skin, else empty
STYLE_ICONS = True


def skin_look(**kw) -> "skins.Look":
    return skins.Look({**SKIN_THEME}, radius=RADIUS, **kw)
LAYOUT = layouts.get("modern")


def set_layout(cfg: dict) -> None:
    global LAYOUT
    LAYOUT = layouts.get(prefs.get(cfg, "layout"))


def R(px: float) -> int:
    """A corner radius under the user's roundness setting. Designs are drawn for the default, 12."""
    return int(round(px * RADIUS / prefs.DEFAULT_RADIUS))


def rounded(qss: str) -> str:
    """Scale every corner radius in a style sheet."""
    return re.sub(r"(border(?:-[a-z]+){0,2}-radius:\s*)(\d+)px", lambda m: f"{m.group(1)}{R(int(m.group(2)))}px", qss)


def set_shape(cfg: dict, theme: dict) -> None:
    global RADIUS, WINDOW_ALPHA, SKIN_THEME
    SKIN_THEME = theme if skins.get(theme) else {}
    chosen_radius = prefs.get(cfg, "radius")
    RADIUS = chosen_radius if chosen_radius >= 0 else theme.get("radius", prefs.DEFAULT_RADIUS)
    chosen = prefs.get(cfg, "opacity")
    # A world's backdrop is its picture: it is never see-through unless the person asked for it
    # (older UNI releases gave some worlds an opacity of their own).
    own = 100 if theme.get("skin") else theme.get("opacity", 100)
    WINDOW_ALPHA = max(40, chosen or own) / 100


def set_icon_styling(enabled: bool) -> None:
    global STYLE_ICONS
    STYLE_ICONS = bool(enabled)


def all_themes(cfg: dict) -> list:
    """The user's own first, then the hand-made ones, then the generated set."""
    custom = cfg.get("custom_theme")
    return (([custom] if isinstance(custom, dict) else []) + prefs.user_themes(cfg) + themes_extra.WORLDS
            + themes_extra.THEMES + themes.THEMES)


# current palette (module globals, rewritten by apply_theme)
THEME_ID = ""
IS_DARK = True
VOID = VOID2 = BURGUNDY = CHERRY = CHERRY_B = BTN_FG = GOLD = GOLD_B = GOLD_DIM = PARCH = PARCH_DIM = MUTED = ""
LINE = OVERLAY = OVERLAY_H = SURFACE_RGBA = HOVER_RGBA = GREEN = DANGER = ""
FRAME: dict = {}


def apply_theme(t: dict) -> None:
    """Derive every colour the UI uses from one palette (bg, surface, primary, secondary=text, accent), keeping text readable."""
    global THEME_ID, IS_DARK, VOID, VOID2, BURGUNDY, CHERRY, CHERRY_B, BTN_FG, GOLD, GOLD_B, GOLD_DIM
    global PARCH, PARCH_DIM, MUTED, LINE, OVERLAY, OVERLAY_H, SURFACE_RGBA, HOVER_RGBA, GREEN, DANGER, FRAME
    global TERM, ANSI_COLORS
    TERM = term_theme.palette(t)
    ANSI_COLORS = term_theme.ansi(TERM)
    bg = t["bg"]
    dark = lum(bg) < 0.30
    text = t["secondary"]
    if contrast(text, bg) < 4.5:
        text = "#f2ece0" if dark else "#241f1b"
    surface = t["surface"]
    brand = next((c for c in (t["primary"], t["accent"], text) if contrast(c, bg) >= 3.0), text)
    accent = t["accent"] if contrast(t["accent"], bg) >= 1.8 else brand
    THEME_ID, IS_DARK = t.get("id", "custom"), dark
    VOID, VOID2 = bg, surface
    GOLD = brand
    GOLD_B = mix(brand, text, 0.30)
    if contrast(GOLD_B, bg) < 3.5:
        GOLD_B = text
    GOLD_DIM = mix(brand, bg, 0.5 if dark else 0.28)     # washed-out small labels are unreadable on light themes
    PARCH, PARCH_DIM, MUTED = text, mix(text, bg, 0.30), mix(text, bg, 0.52)
    BURGUNDY = mix(bg, accent, 0.20)
    CHERRY, CHERRY_B = mix(surface, accent, 0.55), mix(surface, accent, 0.75)
    BTN_FG = text if contrast(text, CHERRY) >= 4.5 else ("#ffffff" if lum(CHERRY) < 0.45 else "#1a1612")
    LINE = rgba(brand, 0.30)
    OVERLAY, OVERLAY_H = rgba(text, 0.06), rgba(text, 0.12)
    SURFACE_RGBA = rgba(surface, 0.78 if dark else 0.90)
    HOVER_RGBA = rgba(mix(surface, accent, 0.22), 0.90)
    GREEN = "#7fb36b" if dark else "#3f8a34"
    DANGER = "#e88a98" if dark else "#b3261e"
    FRAME = {"aur": "#6b9de0" if dark else "#2f6fcf", "pacman": mix(text, bg, 0.22), "flatpak": mix(text, bg, 0.55),
             "appimage": "#a78bd9" if dark else "#7a52c4", "snap": "#d9a05b" if dark else "#b56a12",
             "wine": "#d9858f" if dark else "#b3404f",
             "brew": "#d988aa" if dark else "#b73568", "npm": "#d7ad55" if dark else "#a87800",
             "pnpm": "#e29a5c" if dark else "#b95d10", "pip": "#70a6dc" if dark else "#2468a5",
             **{k: mix(text, bg, 0.22) for k in system.NATIVE_SOURCES if k != "pacman"}, "winget": "#4cc2ff" if dark else "#0067c0", "msstore": "#9ad05a" if dark else "#3b7d00",
             "addon": brand}


def source_name(source: str) -> str:
    """Display a source added by a newer UNI release without breaking this UI."""
    return SRC_NAME.get(source) or source or "Unknown source"


def source_kind(source: str) -> str:
    """Describe a new or third-party source using a safe generic label."""
    return SRC_KIND.get(source) or (f"{source} package" if source else "Package")


def source_color(source: str) -> str:
    """Return a neutral theme colour when UNI adds a source the UI does not know yet."""
    return FRAME.get(source) or PARCH_DIM or "#808080"


def theme_by_id(tid: str, cfg: dict | None = None) -> dict:
    return next((t for t in all_themes(cfg or {}) if t.get("id") == tid), themes.THEMES[0])


def palette_from_image(path: str) -> dict | None:
    """Build a calm dark palette from a wallpaper: its darkest tones for the background, its warmest/brightest for the brand."""
    from PyQt6.QtGui import QImage
    img = QImage(path)
    if img.isNull():
        return None
    img = img.scaled(96, 96, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    px = [img.pixelColor(x, y) for y in range(96) for x in range(96)]
    px.sort(key=lambda c: c.lightnessF())
    def avg(cs):
        n = max(1, len(cs))
        return _hex((sum(c.red() for c in cs) / n, sum(c.green() for c in cs) / n, sum(c.blue() for c in cs) / n))
    dark_end = avg(px[: len(px) // 3])
    bg = mix(dark_end, "#000000", 0.25 if lum(dark_end) > 0.02 else 0)
    bg = mix(bg, "#10131c", 0.35)
    scored = sorted(px, key=lambda c: c.saturationF() * c.lightnessF() ** 0.6, reverse=True)
    brand = avg(scored[: max(8, len(scored) // 40)])
    for _ in range(4):                                # keep it readable on the dark background
        if contrast(brand, bg) >= 4.0:
            break
        brand = mix(brand, "#ffffff", 0.18)
    return {"id": "custom", "label": "From my wallpaper", "bg": bg, "surface": mix(bg, "#ffffff", 0.06), "surface_alt": mix(bg, "#ffffff", 0.10),
            "panel": mix(bg, "#ffffff", 0.04), "primary": brand, "secondary": mix("#efe9dc", brand, 0.08),
            "accent": mix(brand, bg, 0.30), "edge": rgba(brand, 0.2), "source": os.path.basename(path)}


def build_qss() -> str:
    # a skin's own corners are deliberate: they are added after the user's roundness is applied
    return rounded(_qss() + _layout_qss() + _settings_qss()) + _skin_qss()


def _skin_qss() -> str:
    if not SKIN_THEME:
        return ""
    skin = skins.get(SKIN_THEME)
    css = skin.qss(SKIN_THEME) + skin.heading_qss(SKIN_THEME)
    if LAYOUT.nav == "side" and skins.art(SKIN_THEME["skin"]) is not None:      # the navigation is unreadable straight on a painting
        css += f"QFrame#sidebar {{ background: {SURFACE_RGBA}; }}"
    return css


def _settings_qss() -> str:
    return f"""
QFrame#setside {{ background: {SURFACE_RGBA}; border-right: 1px solid {LINE}; }}
QPushButton#setnav {{ text-align: left; padding: 9px 12px; border: none; border-radius: 8px; background: transparent; color: {PARCH}; }}
QPushButton#setnav:hover {{ background: {OVERLAY_H}; }}
QPushButton#setnav:checked {{ background: {CHERRY}; color: {BTN_FG}; font-weight: 700; }}
QFrame#rule {{ background: {LINE}; border: none; }}
QLabel#legend {{ background: {SURFACE_RGBA}; border: 1px solid {LINE}; border-radius: 9px; padding: 4px 10px; color: {PARCH}; }}
"""


def _layout_qss() -> str:
    side = f"""
QFrame#sidebar {{ background: {OVERLAY}; border-right: 1px solid {LINE}; }}
QFrame#dock {{ background: {SURFACE_RGBA}; border-top: 1px solid {LINE}; }}
QPushButton#side {{ border: none; background: transparent; text-align: left; padding: 11px 16px; border-radius: 10px; color: {PARCH_DIM}; font-size: 14px; }}
QPushButton#side:hover {{ background: {OVERLAY}; color: {PARCH}; }}
QPushButton#side:checked {{ background: {rgba(GOLD, 0.16)}; color: {GOLD_B}; font-weight: 700; }}
QPushButton#rail {{ border: none; background: transparent; border-radius: 14px; padding: 0; font-size: 20px; min-width: 52px; max-width: 52px; min-height: 48px; max-height: 48px; }}
QPushButton#rail:hover {{ background: {OVERLAY_H}; }}
QPushButton#rail:checked {{ background: {rgba(GOLD, 0.24)}; }}
QPushButton#dockitem {{ border: none; background: transparent; border-radius: 16px; padding: 6px 22px; color: {PARCH_DIM}; font-size: 12px; font-weight: 600; }}
QPushButton#dockitem:hover {{ background: {OVERLAY}; }}
QPushButton#dockitem:checked {{ background: {rgba(GOLD, 0.20)}; color: {GOLD_B}; }}
QLabel#brand {{ font-family: {SERIF}; font-style: italic; font-weight: 700; font-size: 22px; color: {GOLD_B}; padding: 6px 12px 14px; }}
"""
    flat_tabs = f"""
QFrame#switcher {{ background: transparent; }}
QPushButton#view {{ border-radius: 0px; border: none; border-bottom: 2px solid transparent; padding: 8px 14px; }}
QPushButton#view:checked {{ background: transparent; border-bottom: 2px solid {GOLD}; color: {GOLD_B}; }}
"""
    serif = f"""
QLabel#h1 {{ font-family: {SERIF}; font-style: italic; }}
QLabel#h2 {{ font-family: {SERIF}; font-size: 24px; }}
"""
    extra = {
        "classic": serif + "QPushButton#side { border-radius: 2px; } QPushButton#side:checked { border-left: 2px solid " + GOLD + "; }",
        "sleek": flat_tabs + f"QFrame#header {{ background: transparent; }} QLabel#h2 {{ font-weight: 600; font-size: 21px; }}"
                             f"QLineEdit#search {{ border-radius: 22px; padding: 12px 20px; }}",
        "minimal": flat_tabs + f"""
QFrame#header {{ background: transparent; border: none; }}
QPushButton#update, QPushButton#queue {{ background: transparent; border: none; color: {GOLD_B}; }}
QLineEdit#search {{ background: transparent; border: none; border-bottom: 1px solid {LINE}; border-radius: 0px; }}
QLabel#h2 {{ font-size: 15px; font-weight: 600; color: {PARCH_DIM}; }}
QLabel#step {{ letter-spacing: 0px; }}
""",
        "gaming": f"""
QWidget {{ font-weight: 500; }}
QLabel#h1 {{ font-weight: 900; font-size: 32px; letter-spacing: 1px; }}
QLabel#h2 {{ font-weight: 900; font-size: 15px; letter-spacing: 4px; color: {PARCH}; border-left: 4px solid {GOLD}; padding-left: 10px; }}
QFrame#sidebar {{ background: {mix(VOID, "#000000", 0.55)}; border-right: 1px solid {GOLD}; }}
QFrame#header {{ background: {mix(VOID, "#000000", 0.45)}; border-bottom: 1px solid {rgba(GOLD, 0.55)}; }}
QPushButton#rail {{ border-radius: 0px; border-left: 3px solid transparent; min-width: 48px; max-width: 48px; }}
QPushButton#rail:checked {{ background: {rgba(GOLD, 0.18)}; border-left: 3px solid {GOLD}; }}
QPushButton, QToolButton, QComboBox, QFrame#boxed, QFrame#codebox {{ border-radius: 0px; }}
QLineEdit#search {{ border-radius: 0px; border: 1px solid {rgba(GOLD, 0.55)}; background: {mix(VOID, "#000000", 0.4)}; }}
QFrame#boxed {{ border: 1px solid {rgba(GOLD, 0.55)}; border-left: 4px solid {GOLD}; }}
QLabel#gxhead {{ font-weight: 900; font-size: 13px; letter-spacing: 3px; color: {GOLD_B}; padding-bottom: 4px; border-bottom: 1px solid {rgba(GOLD, 0.45)}; }}
QLabel#gxname {{ font-size: 12px; font-weight: 700; color: {PARCH}; }}
QLabel#gxemoji {{ font-size: 24px; }}
QLabel#gxnumber {{ font-size: 32px; font-weight: 900; color: {GOLD_B}; }}
QPushButton#gxrow {{ border: none; background: transparent; text-align: left; }}
QPushButton#gxrow:hover {{ background: {rgba(GOLD, 0.16)}; }}
QPushButton#gxbutton {{ background: {rgba(GOLD, 0.14)}; border: 1px solid {GOLD}; color: {PARCH}; padding: 9px 12px; font-weight: 800; text-align: left; }}
QPushButton#gxbutton:hover {{ background: {GOLD}; color: {VOID}; }}
""",
        "magazine": serif + flat_tabs + f"QFrame#header {{ border-bottom: 3px double {GOLD_DIM}; }}",
        "compact": "QWidget { font-size: 12px; } QLabel#h2 { font-size: 15px; } QPushButton#pill { padding: 5px 10px; }",
        "dock": "QPushButton#pill { padding: 10px 18px; }",
    }
    return side + extra.get(LAYOUT.id, "")


def _qss() -> str:
    return f"""
* {{ font-family: {SANS}; }}
QWidget {{ background: transparent; color: {PARCH}; font-size: 13px; }}
QLabel {{ background: transparent; }}
QLabel#step {{ color: {GOLD_DIM}; font-size: 10px; letter-spacing: 2px; }}
QLabel#h1 {{ font-weight: 800; font-size: 30px; color: {PARCH}; }}
QLabel#h2 {{ font-weight: 700; font-size: 19px; color: {GOLD_B}; }}
QLabel#h3 {{ font-weight: 700; font-size: 14px; color: {PARCH}; }}
QLabel#dim {{ color: {PARCH_DIM}; }}
QLabel#muted {{ color: {MUTED}; }}
QFrame#header {{ background: {SURFACE_RGBA}; border-bottom: 1px solid {LINE}; }}
QFrame#switcher {{ background: {OVERLAY}; border-radius: 19px; }}
QPushButton#view {{ background: transparent; border: none; border-radius: 15px; padding: 7px 20px; color: {PARCH_DIM}; font-weight: 600; }}
QPushButton#view:hover {{ color: {PARCH}; background: {OVERLAY}; }}
QPushButton#view:checked {{ color: {GOLD_B}; background: {rgba(GOLD, 0.18)}; }}
QPushButton#round {{ border: none; border-radius: 17px; background: {OVERLAY}; padding: 0; font-size: 15px; color: {PARCH}; min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px; }}
QPushButton#round:hover {{ background: {OVERLAY_H}; }}
QPushButton#round:checked {{ background: {rgba(GOLD, 0.22)}; color: {GOLD_B}; }}
QPushButton#round:disabled {{ color: {MUTED}; background: transparent; }}
QPushButton#queue {{ border-radius: 17px; padding: 8px 16px; font-weight: 600; }}
QPushButton#queue[busy="true"] {{ background: {CHERRY}; border: 1px solid {GOLD}; color: {BTN_FG}; }}
QFrame#boxed {{ background: {SURFACE_RGBA}; border: 1px solid {LINE}; border-radius: 14px; }}
QLineEdit#search {{ background: {SURFACE_RGBA}; border: 1px solid {LINE}; border-radius: 10px; padding: 11px 14px; font-size: 14px; color: {PARCH}; }}
QLineEdit#search:focus {{ border: 1px solid {GOLD}; }}
QLineEdit#cmd {{ background: {TERM["bg"]}; color: {TERM["fg"]}; font-family: "JetBrains Mono","DejaVu Sans Mono",monospace; border: 1px solid {LINE}; border-radius: 10px; padding: 10px 12px;
                 font-family: "JetBrains Mono","DejaVu Sans Mono",monospace; color: {TERM["cmd"]}; selection-background-color: {CHERRY}; }}
QPushButton {{ background: {OVERLAY}; border: 1px solid {LINE}; border-radius: 10px; padding: 9px 16px; color: {PARCH_DIM}; }}
QPushButton:hover {{ border-color: {GOLD_DIM}; background: {OVERLAY_H}; }}
QPushButton#pill {{ border-radius: 10px; padding: 8px 16px; }}
QPushButton#pill:checked {{ border-color: {GOLD}; color: {GOLD_B}; background: {rgba(GOLD, 0.12)}; }}
QPushButton#nav {{ border: none; background: transparent; text-align: left; padding: 12px 16px; font-size: 14px; color: {PARCH_DIM}; }}
QPushButton#nav:hover {{ color: {PARCH}; background: {OVERLAY}; }}
QPushButton#nav:checked {{ color: {GOLD_B}; background: {rgba(GOLD, 0.12)}; border-left: 2px solid {GOLD}; }}
QPushButton#get {{ background: {CHERRY}; border: 1px solid {GOLD}; color: {BTN_FG}; font-weight: 600; padding: 10px 30px; font-size: 14px; min-height: 20px;
                   border-top-left-radius: 20px; border-bottom-left-radius: 20px; border-top-right-radius: 0; border-bottom-right-radius: 0; }}
QPushButton#get:hover {{ background: {CHERRY_B}; }}
QToolButton#getarrow {{ background: {CHERRY}; border: 1px solid {GOLD}; border-left: 1px solid {GOLD_DIM}; color: {BTN_FG}; padding: 10px 10px; min-width: 18px; min-height: 20px;
                        border-top-left-radius: 0; border-bottom-left-radius: 0; border-top-right-radius: 20px; border-bottom-right-radius: 20px; }}
QToolButton#getarrow::menu-indicator {{ image: none; }}
QToolButton#getarrow:hover {{ background: {CHERRY_B}; }}
QPushButton#danger {{ border-radius: 18px; border-color: {DANGER}; color: {DANGER}; }}
QPushButton#choice {{ text-align: left; padding: 16px 14px; font-size: 14px; border-radius: 12px; }}
QPushButton#choice:checked {{ border: 1px solid {GOLD}; color: {GOLD_B}; background: {rgba(mix(VOID2, GOLD, 0.2), 0.9)}; }}
QPushButton#primary {{ background: {CHERRY}; border: 1px solid {GOLD}; border-radius: 18px; color: {BTN_FG}; font-weight: 600; padding: 10px 30px; }}
QPushButton#primary:hover {{ background: {CHERRY_B}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: {rgba(VOID, WINDOW_ALPHA)}; width: 10px; }}
QScrollBar::handle:vertical {{ background: {rgba(GOLD, 0.30)}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QPlainTextEdit {{ background: {TERM["bg"]}; color: {TERM["fg"]}; selection-background-color: {TERM["cmd"]}; selection-color: {TERM["bg"]}; border: 1px solid {LINE}; border-radius: 10px; font-family: "JetBrains Mono","DejaVu Sans Mono",monospace; }}
QSlider::groove:horizontal {{ height: 6px; background: {OVERLAY_H}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {GOLD_DIM}; border-radius: 3px; }}
QSlider::handle:horizontal {{ width: 18px; margin: -6px 0; border-radius: 9px; background: {GOLD}; }}
QSpinBox {{ background: {OVERLAY}; border: 1px solid {LINE}; border-radius: 8px; padding: 6px 10px; color: {PARCH}; }}
QMenu {{ background: {VOID2}; color: {PARCH}; border: 1px solid {LINE}; padding: 6px; }}
QMenu::item {{ padding: 8px 22px; }}
QMenu::item:selected {{ background: {BURGUNDY}; color: {GOLD_B}; }}
QComboBox {{ background: {OVERLAY}; border: 1px solid {LINE}; padding: 9px 12px; border-radius: 10px; color: {PARCH}; }}
QComboBox QAbstractItemView {{ background: {VOID2}; color: {PARCH}; border: 1px solid {LINE}; selection-background-color: {BURGUNDY}; }}
QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{ width: 19px; height: 19px; border: 1px solid {GOLD_DIM}; background: {OVERLAY}; }}
QCheckBox::indicator:checked {{ background: {CHERRY}; border-color: {GOLD}; }}
QPushButton#update {{ background: {CHERRY}; border: 1px solid {GOLD}; border-radius: 17px; color: {BTN_FG}; font-weight: 600; padding: 8px 16px; }}
QPushButton#update:hover {{ background: {CHERRY_B}; }}
QFrame#popup {{ background: {VOID2}; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#codebox {{ background: {TERM["bg"]}; border: none; border-radius: 6px; }}
QFrame#codebox QLabel {{ color: {TERM["cmd"]}; font-family: "JetBrains Mono","DejaVu Sans Mono",monospace; font-size: 12px; background: transparent; }}
QToolButton#copy {{ background: transparent; border: none; color: #9aa0ab; font-size: 17px; padding: 2px 6px; }}
QToolButton#copy:hover {{ color: #ffffff; }}
QSplitter::handle:vertical {{ background: {rgba(GOLD, 0.16)}; height: 7px; }}
QSplitter::handle:vertical:hover {{ background: {rgba(GOLD, 0.55)}; }}
"""


apply_theme(theme_by_id(themes.DEFAULT_THEME))


# ---------------------------------------------------------------------------------------------- helpers
class Task(QThread):
    done = pyqtSignal(object)
    progress = pyqtSignal(str)

    def __init__(self, fn, *args, with_progress=False):
        super().__init__()
        self.fn, self.args, self.with_progress = fn, args, with_progress

    def run(self):
        try:
            res = self.fn(*self.args, self.progress.emit) if self.with_progress else self.fn(*self.args)
            self.done.emit(res)
        except Exception as e:                      # keep the UI alive on backend errors
            self.done.emit(e)


_tasks: set = set()


def spawn(fn, *args, on_done=None, on_progress=None, with_progress=False) -> Task:
    t = Task(fn, *args, with_progress=with_progress)
    _tasks.add(t)
    def fin(res):
        _tasks.discard(t)
        if on_done:
            on_done(res)
    t.done.connect(fin)
    if on_progress:
        t.progress.connect(on_progress)
    t.start()
    return t


def letter_pixmap(text: str, color: str, size: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(0, 0, size, size)
    g.setColorAt(0, qcolor(CHERRY))
    g.setColorAt(1, qcolor(BURGUNDY))
    p.setBrush(g)
    p.setPen(QPen(qcolor(GOLD_DIM), 1))
    p.drawRoundedRect(1, 1, size - 2, size - 2, R(6), R(6))
    p.setPen(qcolor(GOLD_B))
    f = QFont("Noto Serif", int(size * 0.40))
    f.setItalic(True)
    f.setBold(True)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, (text[:1] or "?").upper())
    p.end()
    return pm


def _jxl_to_png(path: str) -> str:
    """Repo AppStream icons are JPEG XL; Qt may lack the plugin, so convert once with djxl and cache."""
    import shutil
    import subprocess
    os.makedirs(ICON_CACHE, exist_ok=True)
    out = os.path.join(ICON_CACHE, hashlib.sha1(path.encode()).hexdigest() + ".png")
    if not os.path.exists(out):
        exe = shutil.which("djxl")
        if not exe or subprocess.run([exe, path, out], capture_output=True, timeout=15).returncode != 0:
            raise RuntimeError("no jxl decoder")
    return out


def _fetch_icon(url: str) -> str:
    os.makedirs(ICON_CACHE, exist_ok=True)
    path = os.path.join(ICON_CACHE, hashlib.sha1(url.encode()).hexdigest() + ".png")
    if not os.path.exists(path):
        req = urllib.request.Request(url, headers={"User-Agent": "sunshine-store"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
    return path


class IconService(QObject):
    """Runs the icon finder on a few threads. A long result list must not start a download per row at once."""
    found = pyqtSignal(str, str)

    def __init__(self):
        super().__init__()
        # Daemon threads, not a ThreadPoolExecutor: that one makes the program wait for running downloads when it closes.
        self.jobs: queue.LifoQueue = queue.LifoQueue()      # newest first: what is on screen now
        for n in range(3):
            threading.Thread(target=self._worker, name=f"icons-{n}", daemon=True).start()
        self.waiting: dict = {}
        self.known: dict = {}
        self.download = True
        self.found.connect(self._deliver)           # emitted from workers, delivered on the UI thread

    def request(self, source: str, name: str, callback):
        key = f"{source}:{name}"
        if key in self.known:
            if self.known[key]:
                callback(self.known[key])
            return
        if key in self.waiting:
            self.waiting[key].append(callback)
            return
        self.waiting[key] = [callback]
        self.jobs.put((key, source, name, self.download))

    def _worker(self):
        while True:
            self._work(*self.jobs.get())

    def _work(self, key, source, name, download):
        try:
            path = icons.resolve(source, name, download)
        except Exception:                           # an odd package must never end a worker
            path = ""
        try:
            self.found.emit(key, path)
        except RuntimeError:                        # the window closed while this was running
            pass

    def _deliver(self, key, path):
        self.known[key] = path
        for callback in self.waiting.pop(key, []):
            if path:
                callback(path)


_icon_service = None


def icon_service() -> IconService:
    global _icon_service
    if _icon_service is None:
        _icon_service = IconService()
    return _icon_service


class IconLabel(QLabel):
    """Shows a package icon: file path, theme name or (downloaded and cached) URL; letter avatar as fallback."""

    def __init__(self, size: int):
        super().__init__()
        self.px = size
        self._hovered = False
        self._rendered_icon = QPixmap()
        self._source_icon = QPixmap()
        self.setFixedSize(size, size)
        self.setScaledContents(False)

    def enterEvent(self, e):
        self.set_hovered(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.set_hovered(False)
        super().leaveEvent(e)

    def set_hovered(self, hovered: bool):
        if self._hovered != hovered:
            self._hovered = hovered
            self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self._hovered or self._rendered_icon.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pulse = 0.5 + 0.5 * math.sin(time.monotonic() * 7)
        accent = skins.icon_colors(SKIN_THEME)[1] if SKIN_THEME else GOLD_B
        edge = skins.icon_colors(SKIN_THEME)[2] if SKIN_THEME else GOLD_B
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Keep the source pixels untouched: only the crisp frame animates on hover.
        inset = 1.5
        p.setPen(QPen(QColor(edge), 1.8 + pulse * 0.8, Qt.PenStyle.SolidLine))
        p.drawRoundedRect(QRectF(inset, inset, self.width() - inset * 2, self.height() - inset * 2), 5, 5)
        p.setPen(QPen(QColor(accent), 2.2, Qt.PenStyle.SolidLine))
        length = max(6, min(12, self.px // 5))
        p.drawLine(2, 2, 2 + length, 2)
        p.drawLine(2, 2, 2, 2 + length)
        p.drawLine(self.width() - 3, self.height() - 3, self.width() - 3 - length, self.height() - 3)
        p.drawLine(self.width() - 3, self.height() - 3, self.width() - 3, self.height() - 3 - length)
        p.end()

    def set_app(self, app: bk.App, pkg: bk.Pkg):
        """The catalogue's icon, or one found for any of the app's packages."""
        icon = app.icon or pkg.icon
        self.set_pkg(app.label, icon)
        if not icon:
            for source in ("pacman", "aur", "winget"):
                item = app.items.get(source)
                if item is not None:
                    # Windows knows installed programs by their display name, Linux by package name.
                    if source != "winget" or item.installed:
                        icon_service().request(source, item.label if source == "winget" else item.name, self._loaded)
                    break

    def set_pkg(self, name: str, icon: str):
        self._apply(letter_pixmap(name, GOLD, self.px))
        if not icon:
            return
        if icon.startswith("http"):
            spawn(_fetch_icon, icon, on_done=self._loaded)
            return
        pm = QPixmap()
        if os.path.isabs(icon):
            if icon.endswith(".jxl") and not JXL_OK:
                spawn(_jxl_to_png, icon, on_done=self._loaded)
                return
            pm = QPixmap(icon)
        else:
            ic = QIcon.fromTheme(icon)
            pm = ic.pixmap(self.px, self.px) if not ic.isNull() else QPixmap()
        self._apply(pm)

    def _loaded(self, path):
        if isinstance(path, Exception):
            return
        try:
            if path.lower().endswith(".exe"):
                self._apply(QFileIconProvider().icon(QFileInfo(path)).pixmap(self.px, self.px))
                return
            self._apply(QPixmap(path))
        except RuntimeError:                         # label already deleted
            pass

    def _apply(self, pm: QPixmap):
        if pm.isNull():
            return
        self._source_icon = pm
        self.refresh_icon()

    def refresh_icon(self):
        if self._source_icon.isNull():
            return
        pm = self._source_icon
        if SKIN_THEME and STYLE_ICONS:
            self._rendered_icon = skins.framed_icon(pm, self.px, SKIN_THEME, R(8))
            self.setPixmap(self._rendered_icon)
            return
        self._rendered_icon = pm.scaled(self.px, self.px, Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation)
        self.setPixmap(self._rendered_icon)


class Panel(QFrame):
    """A rounded card with the accent hairline across the top."""

    def __init__(self, strong=False):
        super().__init__()
        self.strong = strong
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, e):
        p = QPainter(self)
        if SKIN_THEME:
            skins.paint_frame(p, QRectF(self.rect()), skin_look(kind="panel"))
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(qcolor(VOID2, (215 if self.strong else 185) if IS_DARK else 235))
        p.setPen(QPen(qcolor(GOLD, 55), 1))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), R(14), R(14))
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0, qcolor(GOLD, 0))
        g.setColorAt(0.5, qcolor(GOLD, 150))
        g.setColorAt(1, qcolor(GOLD, 0))
        p.fillRect(14, 0, max(0, self.width() - 28), 1, g)


def lbl(text="", name="", wrap=False, align=None) -> QLabel:
    if name in ("h1", "h2") and SKIN_THEME and skins.get(SKIN_THEME).upper:
        text = text.upper()
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    if align:
        l.setAlignment(align)
    return l


def frame_color(app: bk.App, pkg: bk.Pkg) -> str:
    return GREEN if (pkg.installed or app.installed) else source_color(pkg.source)


def elide(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


# ---------------------------------------------------------------------------------------------- cards
class Card(QFrame):
    """An app, drawn the way the current layout draws apps (see layouts.Layout.card)."""
    clicked = pyqtSignal(object)

    def __init__(self, app: bk.App, order, parent=None):
        super().__init__(parent)
        self.app = app
        pkg = app.pick(order)
        style = LAYOUT.card
        self.setObjectName("card")
        self._hover = False
        self.index = parent.count() if isinstance(parent, CardFlow) else 0
        self.skinned = bool(SKIN_THEME) and style != "line"      # the minimal layout stays minimal
        self.setStyleSheet("QFrame#card { border: none; background: transparent; } QLabel { background: transparent; border: none; }"
                           if self.skinned else rounded(self._frame(style, app, pkg)))
        self.setFixedHeight(LAYOUT.card_height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(pkg.desc if style in ("compact", "poster") else "")
        icon = IconLabel({"tile": 64, "framed": 60, "soft": 64, "line": 40, "compact": 36, "poster": 104, "story": 56}[style])
        self.icon = icon
        icon.set_app(app, pkg)
        tags = [f"<span style='color:{source_color(x) if x not in NATIVE_SOURCES else PARCH_DIM}'>●</span> {source_name(x)}"
                for x in app.sources[:2 if style in ("poster", "compact") else 3]]
        if app.installed:
            tags.insert(0, f"<span style='color:{GREEN}'>✔ Installed</span>")
        if app.is_new:
            tags.insert(0, f"<span style='color:{GOLD_B}'>★ NEW</span>")
        foot = lbl("&nbsp;&nbsp;".join(tags))
        foot.setTextFormat(Qt.TextFormat.RichText)
        foot.setStyleSheet(f"font-size: 10px; color: {MUTED};")
        chars = max(14, LAYOUT.card_width // 11)
        title = lbl(elide(app.label, chars), "h3")
        words = {"line": 90, "story": 150, "soft": 80}.get(style, 70)
        desc = lbl(elide(pkg.desc or "No description", words), "dim", wrap=style != "line")
        desc.setTextFormat(Qt.TextFormat.PlainText)  # registry summaries are upstream text, never Qt rich text
        desc.setStyleSheet("font-size: 12px;")
        desc.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        for label in (title, desc, foot):
            label.setMinimumWidth(0)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        if style == "poster":
            column = QVBoxLayout(self)
            column.setContentsMargins(10, 14, 10, 10)
            column.addWidget(icon, 0, Qt.AlignmentFlag.AlignHCenter)
            column.addStretch(1)
            title.setText(elide(app.label, 20))
            title.setStyleSheet("font-weight: 900; font-style: italic; font-size: 14px;")
            for label in (title, foot):
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                column.addWidget(label)
        elif style == "story":
            column = QVBoxLayout(self)
            column.setContentsMargins(18, 16, 18, 14)
            column.addWidget(icon, 0, Qt.AlignmentFlag.AlignLeft)
            title.setStyleSheet(f"font-family: {SERIF}; font-size: 19px; font-weight: 700;")
            column.addWidget(title)
            desc.setMaximumHeight(52)
            column.addWidget(desc, 1)
            column.addWidget(foot)
        else:
            row = QHBoxLayout(self)
            row.setContentsMargins(*{"line": (4, 8, 4, 8), "compact": (10, 6, 10, 6)}.get(style, (16, 12, 16, 12)))
            row.setSpacing(10 if style == "compact" else 14)
            row.addWidget(icon, 0, Qt.AlignmentFlag.AlignVCenter)
            column = QVBoxLayout()
            column.setSpacing(2)
            column.addWidget(title)
            if style != "compact":
                desc.setMaximumHeight(18 if style == "line" else 34)
                column.addWidget(desc, 1)
            if style != "line":
                column.addWidget(foot)
            row.addLayout(column, 1)
            if style == "line":
                foot.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
                row.addWidget(foot)

    def enterEvent(self, e):
        self._hover = True
        self.icon.set_hovered(True)
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.icon.set_hovered(False)
        self.update()

    def paintEvent(self, e):
        if not self.skinned:
            super().paintEvent(e)
            return
        painter = QPainter(self)
        skins.paint_frame(painter, QRectF(self.rect()), skin_look(hover=self._hover, index=self.index))

    @staticmethod
    def _frame(style, app, pkg) -> str:
        base = "QLabel { background: transparent; border: none; }"
        if style == "framed":
            return (f"QFrame#card {{ border: 1px solid {frame_color(app, pkg)}; border-radius: 3px; background: {SURFACE_RGBA}; }}"
                    f"QFrame#card:hover {{ background: {HOVER_RGBA}; }}" + base)
        if style == "soft":
            return (f"QFrame#card {{ border: none; border-radius: 18px; background: {OVERLAY}; }}"
                    f"QFrame#card:hover {{ background: {OVERLAY_H}; }}" + base)
        if style == "line":
            return (f"QFrame#card {{ border: none; border-bottom: 1px solid {LINE}; background: transparent; }}"
                    f"QFrame#card:hover {{ background: {OVERLAY}; }}" + base)
        if style == "poster":
            return (f"QFrame#card {{ border: 1px solid {LINE}; border-bottom: 4px solid {GOLD}; border-radius: 6px; background: "
                    f"qlineargradient(x1:0,y1:0,x2:0.7,y2:1, stop:0 {mix(VOID2, GOLD, 0.22)}, stop:0.55 {VOID2}, stop:1 {VOID}); }}"
                    f"QFrame#card:hover {{ border: 2px solid {GOLD}; border-bottom: 4px solid {GOLD}; }}" + base)
        radius = 8 if style == "compact" else 14
        return (f"QFrame#card {{ border: 1px solid {LINE}; border-radius: {radius}px; background: {SURFACE_RGBA}; }}"
                f"QFrame#card:hover {{ background: {HOVER_RGBA}; border-color: {GOLD_DIM}; }}" + base)

    def mousePressEvent(self, e):
        self.clicked.emit(self.app)


class CardFlow(QWidget):
    """Equal columns that grow to fill the row at any window width."""
    GAP, MIN_W = 14, 300

    def __init__(self):
        super().__init__()
        self.cards = []

    def count(self) -> int:
        return len(self.cards)

    def add(self, card):
        card.setParent(self)
        self.cards.append(card)
        card.show()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.relayout()

    def relayout(self):
        w = self.width()
        if w <= 0 or not self.cards:
            return
        cols = max(1, (w + self.GAP) // (self.MIN_W + self.GAP))
        cw = (w - (cols - 1) * self.GAP) // cols
        ch = self.cards[0].height()
        for i, c in enumerate(self.cards):
            r, col = divmod(i, cols)
            c.setGeometry(col * (cw + self.GAP), r * (ch + self.GAP), cw, ch)
        rows = (len(self.cards) + cols - 1) // cols
        self.setMinimumHeight(rows * (ch + self.GAP) - self.GAP)
        self.updateGeometry()


class Row(QFrame):
    """A line in a list of apps, with a button that queues the app without leaving the list."""
    clicked = pyqtSignal(object)

    def __init__(self, app: bk.App, order, store=None):
        super().__init__()
        self.app, self.store = app, store
        pkg = app.pick(order)
        self.pkg = pkg
        self.setObjectName("row")
        self.setStyleSheet(rounded(f"QFrame#row {{ border: 1px solid {LINE}; border-radius: 12px; background: {SURFACE_RGBA}; }}"
                                   f"QFrame#row:hover {{ background: {HOVER_RGBA}; border-color: {GOLD_DIM}; }} QLabel {{ background: transparent; border: none; }}"))
        self.skinned, self._hover = bool(SKIN_THEME), False
        if self.skinned:
            self.setStyleSheet("QFrame#row { border: none; background: transparent; } QLabel { background: transparent; border: none; }")
        self.setFixedHeight(84)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(16)
        ic = IconLabel(56)
        self.icon = ic
        ic.set_app(app, pkg)
        lay.addWidget(ic)
        c = QVBoxLayout()
        c.setSpacing(1)
        c.addWidget(lbl(app.label, "h3"))
        d = lbl(elide(pkg.desc or "No description", 110), "dim")
        d.setStyleSheet("font-size: 12px;")
        d.setMinimumWidth(0)
        d.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        c.addWidget(d)
        tags = "&nbsp;&nbsp;&nbsp;".join(f"<span style='color:{source_color(x) if x not in NATIVE_SOURCES else PARCH_DIM}'>{'●' if x == pkg.source else '○'}</span> {source_name(x)}" for x in app.sources)
        if app.is_new:
            tags = f"<span style='color:{GOLD_B}'>★ NEW</span>&nbsp;&nbsp;&nbsp;" + tags
        t = lbl(tags)
        t.setStyleSheet(f"font-size: 10px; color: {MUTED};")
        c.addWidget(t)
        lay.addLayout(c, 1)
        if app.installed:
            done = lbl("✔ Installed")
            done.setStyleSheet(f"color: {GREEN}; font-weight: 600;")
            lay.addWidget(done)
        elif store is not None and pkg.source != "wine":
            self.add = QPushButton()
            self.add.setObjectName("round")
            self.add.setCheckable(True)
            self.add.clicked.connect(self._queue)
            self._sync()
            lay.addWidget(self.add)

    def enterEvent(self, e):
        self._hover = True
        self.icon.set_hovered(True)
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.icon.set_hovered(False)
        self.update()

    def paintEvent(self, e):
        if not self.skinned:
            super().paintEvent(e)
            return
        painter = QPainter(self)
        skins.paint_frame(painter, QRectF(self.rect()), skin_look(hover=self._hover, index=hash(self.app.key) & 1))

    def _sync(self):
        queued = self.store.is_queued(self.pkg)
        self.add.setChecked(queued)
        self.add.setText("✓" if queued else "+")
        self.add.setToolTip("In the queue. Click to take it out." if queued else "Add to the queue")

    def _queue(self):
        self.store.toggle_queue(self.pkg)
        self._sync()

    def mousePressEvent(self, e):
        self.clicked.emit(self.app)


UPDATE_TEXT = ("One button updates everything winget manages." if sys.platform == "win32" else
               "One button updates the system, the AUR and Flatpak together.") + " The terminal below shows everything that happens."


class Page(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.inner = QWidget()
        self.v = QVBoxLayout(self.inner)
        self.v.setContentsMargins(32, 16, 32, 32)
        self.v.setSpacing(10)
        self.setWidget(self.inner)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        side = max(24, (e.size().width() - LAYOUT.page_width) // 2)
        m = self.v.contentsMargins()
        if m.left() != side:
            self.v.setContentsMargins(side, m.top(), side, m.bottom())

    def clear(self):
        while self.v.count():
            it = self.v.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                self._drop(it.layout())

    def _drop(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                self._drop(it.layout())

    def heading(self, text, sub="", step=""):
        if step:
            self.v.addWidget(lbl(step.upper(), "step"))
        self.v.addWidget(lbl(text, "h2"))
        if sub:
            self.v.addWidget(lbl(sub, "dim", wrap=True))

    def cards(self, apps, order, on_click):
        flow = CardFlow()
        flow.MIN_W, flow.GAP = LAYOUT.card_width, LAYOUT.gap
        for a in apps:
            c = Card(a, order, flow)
            c.clicked.connect(on_click)
            flow.add(c)
        self.v.addWidget(flow)

    def message(self, text):
        m = lbl(text, "muted", wrap=True, align=Qt.AlignmentFlag.AlignCenter)
        self.v.addSpacing(30)
        self.v.addWidget(m)

    def end(self):
        self.v.addStretch(1)


# ---------------------------------------------------------------------------------------------- pages
# ---------------------------------------------------------------------------------------------- terminal
ANSI_RE = re.compile(r"\x1b\[([0-9;?]*)([A-Za-z])|\x1b\][^\x07]*\x07|\x1b[()][A-Z0-9]")
TERM: dict = term_theme.palette({})      # the terminal's colours; apply_theme picks them
ANSI_COLORS: dict = term_theme.ansi(TERM)

CONTROL_RE = re.compile(r"([\r\n\x08])")
UNPRINTABLE_RE = re.compile(r"[\x00-\x07\x0b-\x1f]")
OVERWRITTEN_RE = re.compile(r"[^\r\n]+\r(?=[^\r\n])")
SGR_RE = re.compile(r"\x1b\[[0-9;]*m")
FLUSH_MS = 33


def skip_overwritten(text: str) -> str:
    """Drop progress-bar frames that a later frame in the same batch paints over. Their colour codes
    are kept, because they still decide the colour of what follows."""
    return OVERWRITTEN_RE.sub(lambda m: "".join(SGR_RE.findall(m.group(0))) + "\r", text)


def _signed(code: int) -> int:
    """Windows exit codes are unsigned 32-bit; a Qt int signal is signed."""
    return code - (1 << 32) if code >= (1 << 31) else code


class NewsWindow(QDialog):
    """The whole news log, in the manner of Steam's news: projects to choose from on the left, the headlines of the
    chosen one in the middle, and the full text with a link on the right."""
    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sunshine news")
        self.resize(1080, 640)
        self.items = items
        outer = QHBoxLayout(self)
        self.projects = QListWidget()
        self.projects.setMaximumWidth(190)
        self.projects.addItem("All news")
        for name in dict.fromkeys(i["source"] for i in items):
            self.projects.addItem(name)
        self.headlines = QListWidget()
        self.headlines.setMinimumWidth(330)
        self.headlines.setMaximumWidth(430)
        right = QVBoxLayout()
        self.title = lbl("", "h2", wrap=True)
        self.meta = lbl("", "dim", wrap=True)
        self.body = QPlainTextEdit()
        self.body.setReadOnly(True)
        self.open_btn = QPushButton("Open on GitHub")
        self.open_btn.setObjectName("pill")
        self.open_btn.clicked.connect(self.open_current)
        for w in (self.title, self.meta):
            right.addWidget(w)
        right.addWidget(self.body, 1)
        right.addWidget(self.open_btn, 0, Qt.AlignmentFlag.AlignRight)
        outer.addWidget(self.projects)
        outer.addWidget(self.headlines)
        outer.addLayout(right, 1)
        self.shown = []
        self.projects.currentRowChanged.connect(self.fill)
        self.headlines.currentRowChanged.connect(self.show_item)
        self.projects.setCurrentRow(0)

    def fill(self, row):
        name = self.projects.item(row).text() if row >= 0 else "All news"
        self.shown = [i for i in self.items if name == "All news" or i["source"] == name]
        self.headlines.clear()
        for i in self.shown:
            self.headlines.addItem(f"{i['date']}   {i['source']}\n{i['title']}")
        self.headlines.setCurrentRow(0 if self.shown else -1)

    def show_item(self, row):
        item = self.shown[row] if 0 <= row < len(self.shown) else None
        self.title.setText(item["title"] if item else "")
        self.meta.setText(f"{item['source']}  ·  {item['date']}" if item else "")
        self.body.setPlainText(item.get("summary", "") if item else "")
        self.open_btn.setEnabled(bool(item))

    def open_current(self):
        row = self.headlines.currentRow()
        if 0 <= row < len(self.shown):
            QDesktopServices.openUrl(QUrl(self.shown[row]["url"]))


class ConflictDialog(QDialog):
    """The window for the resolver in uni (uni.conflicts): it shows what UNI found and the ways out UNI offers."""
    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Files belong to another package")
        self.resize(720, 460)
        self.choice = ""
        owners = ", ".join(data.get("owners", []))
        layout = QVBoxLayout(self)
        layout.addWidget(lbl(f"The new package wants files that {owners} already installed.", "h3", wrap=True))
        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText("\n".join(f"{c['path']}    (owned by {c['owner']})" for c in data.get("conflicts", [])))
        layout.addWidget(text, 1)
        options = data.get("options") or [{"id": "", "label": "Cancel", "detail": ""}]
        layout.addWidget(lbl("\n".join(f"{o['label']}: {o['detail']}" for o in options if o.get("detail")), "dim", wrap=True))
        row = QHBoxLayout()
        row.addStretch(1)
        for o in reversed(options):          # what UNI offers, in its words; Cancel stays the default
            b = QPushButton(o["label"])
            b.setAutoDefault(o["id"] == "")
            b.setDefault(o["id"] == "")
            b.clicked.connect(lambda _=False, v=o["id"]: self.pick(v))
            row.addWidget(b)
        layout.addLayout(row)

    def pick(self, value):
        self.choice = value
        self.accept()


class AurReviewDialog(QDialog):
    """Plain text review; closing or pressing Escape always declines."""
    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Review AUR build files")
        self.resize(960, 720)
        layout = QVBoxLayout(self)
        self.review = QPlainTextEdit()
        self.review.setReadOnly(True)
        self.review.setPlainText(text)
        self.review.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self.review, 1)
        self.ack = QCheckBox("I reviewed all build files, diffs and maintainer information and trust this code.")
        layout.addWidget(self.ack)
        buttons = QHBoxLayout()
        cancel = QPushButton("Cancel")
        cancel.setDefault(True)
        cancel.clicked.connect(self.reject)
        self.approve = QPushButton("Approve, build and install")
        self.approve.setEnabled(False)
        self.approve.setAutoDefault(False)
        self.approve.clicked.connect(self.accept)
        self.ack.toggled.connect(self.approve.setEnabled)
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(self.approve)
        layout.addLayout(buttons)


class PipeReader(QThread):
    """The terminal on Windows: the command's output through a pipe, typed answers into its input."""
    data = pyqtSignal(bytes)
    ended = pyqtSignal(int)

    def __init__(self, argv):
        super().__init__()
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        self.proc = subprocess.Popen(actions.unib.resolve_argv(argv), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, env=env, creationflags=0x08000000)     # no console window

    def run(self):
        while True:
            chunk = self.proc.stdout.read1(65536)
            if not chunk:
                break
            self.data.emit(chunk)
        self.ended.emit(_signed(self.proc.wait()))

    def send(self, text: str):
        try:
            self.proc.stdin.write(text.replace("\n", "\r\n").encode())
            self.proc.stdin.flush()
        except OSError:
            pass

    def stop(self):
        # /T takes the installers that winget started along with it.
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True, creationflags=0x08000000)


class PtyReader(QThread):
    data = pyqtSignal(bytes)
    ended = pyqtSignal(int)

    def __init__(self, argv):
        super().__init__()
        self.argv = argv
        self.master, slave = pty.openpty()
        fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 110, 0, 0))
        env = dict(os.environ, TERM="xterm-256color", LANG=os.environ.get("LANG", "C.UTF-8"))
        # This is a real PTY, so sudo should prompt here instead of using a stale GUI askpass helper.
        env.pop("SUDO_ASKPASS", None)
        # A PTY wired to stdio is not enough: without a controlling terminal sudo/paru can decide
        # there is no interactive prompt and fall back to the machine's configured askpass helper.
        # Popen creates the session first; claim the already-connected PTY as its controlling tty.
        self.proc = subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave, close_fds=True,
                                     start_new_session=True,
                                     preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0), env=env)
        os.close(slave)

    def run(self):
        while True:
            try:
                chunk = os.read(self.master, 65536)
            except OSError:
                break
            if not chunk:
                break
            self.data.emit(chunk)
        code = self.proc.wait()
        try:
            os.close(self.master)
        except OSError:
            pass
        self.ended.emit(code)

    def send(self, text: str):
        try:
            os.write(self.master, text.encode())
        except OSError:
            pass

    def stop(self):
        try:
            os.killpg(self.proc.pid, signal.SIGINT)
            QTimer.singleShot(2500, lambda: self.proc.poll() is None and os.killpg(self.proc.pid, signal.SIGTERM))
        except (OSError, ProcessLookupError):
            pass


class TerminalPanel(Panel):
    """Bottom terminal linked to the store's actions: installs and removals run (and print everything) here."""
    finished = pyqtSignal(int)
    conflict = pyqtSignal(dict)      # a build found files that belong to another package: the window asks what to do

    def __init__(self):
        super().__init__(strong=True)
        self.setMinimumHeight(150)
        self._scan = ""
        self.recent = ""            # the output of the running (or last) command, to read why it failed
        self.reader = None
        self.stopped = False
        self._cb = None
        self._fmt = QTextCharFormat()
        self._reset_fmt()
        self._line_start = 0
        self._cr = False
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 8, 14, 10)
        v.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(lbl("TERMINAL", "step"))
        self.title = lbl("", "muted")
        head.addWidget(self.title, 1)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("pill")
        self.stop_btn.clicked.connect(self.stop)
        self.stop_btn.setEnabled(False)
        clr = QPushButton("Clear")
        clr.setObjectName("pill")
        clr.clicked.connect(self.clear)
        self.undo_btn = QPushButton("Undo this change")     # shown after a run that wrote an undo script
        self.undo_btn.setObjectName("pill")
        self.undo_btn.setVisible(False)
        self.undo_btn.clicked.connect(self.run_undo)
        self.undo_path = ""
        head.addWidget(self.undo_btn)
        head.addWidget(self.stop_btn)
        head.addWidget(clr)
        v.addLayout(head)
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setUndoRedoEnabled(False)
        self.view.setMaximumBlockCount(5000)
        self._pending: list = []                       # output waiting for the next redraw
        self._flush_timer = QTimer(self)
        self._flush_timer.setSingleShot(True)
        self._flush_timer.setInterval(FLUSH_MS)
        self._flush_timer.timeout.connect(self.flush_output)
        self.view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        v.addWidget(self.view, 1)
        self.input = QLineEdit()
        self.input.setObjectName("cmd")
        self.input.setPlaceholderText("Type here to answer a prompt, or run any command…")
        self.input.returnPressed.connect(self.submit)
        v.addWidget(self.input)
        self.palette_used = dict(TERM)
        self.say("Sunshine Store terminal. Installs and removals show up here.\n", "dim")

    def retheme(self):
        """Text already on screen follows a theme change: each old colour becomes the new one for its role."""
        old, new = self.palette_used, dict(TERM)
        if old == new:
            return
        swap = {QColor(old[r]).name(): new[r] for r in term_theme.ROLES if r != "bg"}
        before, after = term_theme.ansi(old), term_theme.ansi(new)
        swap.update({QColor(before[c]).name(): after[c] for c in before if QColor(before[c]).name() not in swap})
        doc = self.view.document()
        spans = []
        block = doc.begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                part = it.fragment()
                colour = part.charFormat().foreground().color().name()
                if colour in swap:
                    spans.append((part.position(), part.length(), swap[colour]))
                it += 1
            block = block.next()
        for start, length, colour in spans:
            cur = QTextCursor(doc)
            cur.setPosition(start)
            cur.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(colour))
            cur.mergeCharFormat(fmt)
        self._reset_fmt()
        self.palette_used = new

    def clear(self):
        self._pending.clear()
        self.view.clear()
        self._line_start, self._cr = 0, False

    # ---- output
    def _reset_fmt(self):
        self._fmt = QTextCharFormat()
        self._fmt.setForeground(QColor(TERM["fg"]))

    def say(self, text: str, color: str = ""):
        self.flush_output()                            # keep the order of notes and command output
        old = QTextCharFormat(self._fmt)
        if color:
            self._fmt.setForeground(QColor(TERM.get(color, color)))
        self._write(text)
        self._fmt = old

    def feed(self, text: str):
        """Command output. A command can send thousands of small pieces a second, so they are drawn together."""
        self._pending.append(text)
        self._scan = (self._scan + text)[-65536:]
        self.recent = (self.recent + text)[-200000:]
        while "\n" in self._scan:
            line, self._scan = self._scan.split("\n", 1)
            line = line.strip()
            if line.startswith("UNI-CONFLICT "):
                try:
                    self.conflict.emit(json.loads(line[len("UNI-CONFLICT "):]))
                except ValueError:
                    pass
        if not self._flush_timer.isActive():
            self._flush_timer.start()

    def flush_output(self):
        if self._pending:
            text, self._pending = "".join(self._pending), []
            self._write(skip_overwritten(text))

    def _write(self, text: str):
        bar = self.view.verticalScrollBar()
        follow = bar.value() >= bar.maximum() - 4         # someone reading further up is left where they are
        cur = self.view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.beginEditBlock()
        pos = 0
        for m in ANSI_RE.finditer(text):
            self._emit_plain(cur, text[pos:m.start()])
            pos = m.end()
            if m.group(2) == "m":
                self._sgr(m.group(1))
            elif m.group(2) in ("K", "J") or (m.group(2) == "G"):
                self._clear_line(cur)
        self._emit_plain(cur, text[pos:])
        cur.endEditBlock()
        if follow:
            bar.setValue(bar.maximum())

    def _clear_line(self, cur):
        cur.setPosition(self._line_start)
        cur.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        cur.removeSelectedText()

    def _emit_plain(self, cur, s: str):
        for part in CONTROL_RE.split(s):
            if part == "\r":
                self._cr = True                   # cursor returns to column 0; text that follows overwrites the line
            elif part == "\n":
                self._cr = False
                cur.insertText("\n", self._fmt)
                self._line_start = cur.position()
            elif part == "\x08":
                cur.deletePreviousChar()
            elif part:
                part = UNPRINTABLE_RE.sub("", part)
                if not part:
                    continue
                if self._cr:
                    self._clear_line(cur)
                    self._cr = False
                cur.insertText(part, self._fmt)

    def _sgr(self, params: str):
        codes = [int(x) for x in params.split(";") if x.isdigit()] or [0]
        i = 0
        while i < len(codes):
            c = codes[i]
            if c == 0:
                self._reset_fmt()
            elif c == 1:
                self._fmt.setFontWeight(QFont.Weight.Bold)
            elif c == 22:
                self._fmt.setFontWeight(QFont.Weight.Normal)
            elif c in ANSI_COLORS:
                self._fmt.setForeground(QColor(ANSI_COLORS[c]))
            elif c == 39:
                self._fmt.setForeground(QColor(TERM["fg"]))
            elif c in (38, 48) and i + 2 < len(codes) and codes[i + 1] == 5:
                if c == 38:
                    n = codes[i + 2]
                    self._fmt.setForeground(QColor(self._xterm(n)))
                i += 2
            i += 1

    @staticmethod
    def _xterm(n: int) -> str:
        if n < 16:
            return ANSI_COLORS.get(30 + n if n < 8 else 82 + n, "#d8cdb8")
        if n >= 232:
            g = 8 + (n - 232) * 10
            return f"#{g:02x}{g:02x}{g:02x}"
        n -= 16
        lv = lambda x: 0 if x == 0 else 55 + 40 * x  # noqa: E731
        return f"#{lv(n // 36):02x}{lv(n // 6 % 6):02x}{lv(n % 6):02x}"

    # ---- running things
    @property
    def busy(self) -> bool:
        return self.reader is not None

    def run(self, argv: list, title: str = "", on_finished=None, display_command: str | None = None) -> bool:
        if self.busy:
            self.say("\nAnother task is still running. Wait for it or press Stop.\n", "warn")
            return False
        self._cb = on_finished
        self.stopped = False
        self.recent = ""
        self.title.setText(title)
        self.say("\n$ " + (display_command if display_command is not None else shlex.join(argv)) + "\n", "cmd")
        try:
            self.reader = (PipeReader if bk.WINDOWS else PtyReader)(argv)
        except OSError as e:
            self.say(f"Could not start: {e}\n", "err")
            self.reader = None
            return False
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.reader.data.connect(lambda b: self.feed(decoder.decode(b)))
        self.reader.ended.connect(self._ended)
        self.reader.start()
        self.stop_btn.setEnabled(True)
        return True

    def _ended(self, code: int):
        self.flush_output()
        r, self.reader = self.reader, None
        self.stop_btn.setEnabled(False)
        self.say(("\n✔ Finished" if code == 0 else f"\n✘ Stopped with exit code {code}") + "\n", "ok" if code == 0 else "err")
        if r:
            r.deleteLater()
        cb, self._cb = self._cb, None
        self.title.setText("")
        if cb:
            cb(code)
        self.finished.emit(code)

    def submit(self):
        text = self.input.text()
        self.input.clear()
        if self.busy:
            self.reader.send(text + "\n")             # the pty echoes it back itself
        elif text.strip():
            if bk.WINDOWS:
                self.run(["powershell", "-NoProfile", "-Command", text], "your command", display_command=text)
            else:
                # zshenv (and equivalent shell startup hooks) can re-export SUDO_ASKPASS on launch.
                self.run([os.environ.get("SHELL", "/bin/bash"), "-c", "unset SUDO_ASKPASS; " + text],
                         "your command", display_command=text)

    UNDO_LINE = re.compile(r"undo script:\s*(\S+\.sh)")

    def offer_undo(self, lines):
        """The summary of a run names its undo script: a button runs it (the path alone was all the user got)."""
        for line in lines:
            m = self.UNDO_LINE.search(line)
            if m:
                path = os.path.expanduser(m.group(1))
                if os.path.isfile(path):
                    self.undo_path = path
                    self.undo_btn.setToolTip(path)
                    self.undo_btn.setVisible(True)
                    return
        self.undo_btn.setVisible(False)
        self.undo_path = ""

    def run_undo(self):
        if self.busy or not self.undo_path:
            return
        path = self.undo_path
        self.undo_btn.setVisible(False)
        self.run(["bash", path], "Undoing the last change")

    def stop(self):
        if self.reader:
            self.stopped = True
            self.say("\n^C\n", "warn")
            self.reader.stop()


class Swatch(QPushButton):
    """A clickable mini-preview of one theme."""

    def __init__(self, t: dict):
        super().__init__()
        self.t = t
        self.setFixedSize(156, 86)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{t['label']}  ·  {t.get('source', '')}")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = self.t
        r = self.rect().adjusted(1, 1, -1, -1)
        p.fillRect(r, qcolor(t["bg"]))
        card = QRect(8, 8, r.width() - 14, 38)
        p.fillRect(card, qcolor(t["surface"]))
        txt = t["secondary"] if contrast(t["secondary"], t["bg"]) >= 4.5 else ("#f2ece0" if lum(t["bg"]) < 0.3 else "#241f1b")
        brand = next((c for c in (t["primary"], t["accent"], txt) if contrast(c, t["bg"]) >= 3.0), txt)
        hover = self.underMouse()
        phase = time.monotonic() * 6 if hover else 0
        for i, col in enumerate((brand, t["accent"], txt)):
            p.setBrush(qcolor(col))
            p.setPen(QPen(qcolor(txt, 60), 1))
            size = 18 * (1 + 0.16 * (0.5 + 0.5 * math.sin(phase + i * 1.8))) if hover else 18
            center_x, center_y = card.x() + 17 + i * 22, card.y() + 18
            p.drawEllipse(QRectF(center_x - size / 2, center_y - size / 2, size, size))
        f = p.font()
        f.setPointSize(9)
        p.setFont(f)
        p.setPen(qcolor(txt))
        p.drawText(QRect(8, 52, r.width() - 14, 26), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   p.fontMetrics().elidedText(t["label"], Qt.TextElideMode.ElideRight, r.width() - 14))
        selected = t.get("id") == THEME_ID
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(qcolor(GOLD) if selected else qcolor(brand, 70), 2 if selected else 1))
        p.drawRect(r)
        if selected:
            p.setPen(qcolor(brand))
            p.drawText(QRect(r.width() - 26, 50, 22, 24), Qt.AlignmentFlag.AlignCenter, "✔")


class WorldSwatch(QPushButton):
    """A miniature of a world: its backdrop with one card in its own shape."""
    W = 264

    def __init__(self, t: dict):
        super().__init__()
        self.t = t
        self.setFixedSize(self.W, 128)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(t["source"])

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setClipRect(self.rect())
        p.fillRect(self.rect(), qcolor(self.t["bg"]))
        p.drawPixmap(self.rect(), skins.backdrop_pixmap(self.t, 590, 320))
        card = QRectF(10, 62, self.width() - 20, 56)
        skins.paint_frame(p, card, skins.Look(self.t, hover=self.underMouse(), radius=self.t["radius"]))
        font = QFont(skins.get(self.t).heading[-1])
        font.setFamilies(list(skins.get(self.t).heading))
        font.setPixelSize(14)
        font.setBold(True)
        p.setFont(font)
        p.setPen(qcolor(self.t["primary"]))
        room = int(card.width()) - 28
        p.drawText(card.adjusted(16, 7, -8, -26), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(self.t["label"], Qt.TextElideMode.ElideRight, room))
        small = QFont("Inter")
        small.setPixelSize(10)
        p.setFont(small)
        p.setPen(qcolor(self.t["secondary"]))
        p.drawText(card.adjusted(16, 28, -8, -6), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(self.t["source"], Qt.TextElideMode.ElideRight, room))
        if self.t["id"] == THEME_ID:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#ffffff"), 3))
            p.drawRect(1, 1, self.width() - 3, self.height() - 3)


class SwatchFlow(CardFlow):
    GAP, MIN_W = 12, 156


class Onboarding(QWidget):
    done = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(40, 30, 40, 30)
        outer.addStretch(1)
        panel = Panel(strong=True)
        panel.setMaximumWidth(860)
        v = QVBoxLayout(panel)
        v.setContentsMargins(34, 30, 34, 30)
        v.setSpacing(12)
        v.addWidget(lbl("WELCOME", "step"))
        v.addWidget(lbl("What are you into?", "h1"))
        v.addWidget(lbl("Pick anything that sounds like you. The store will show apps for it first. You can change this any time in Settings.", "dim", wrap=True))
        v.addSpacing(8)
        self.choices = {}
        grid = QWidget()
        gl = QGridLayout(grid)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(8)
        for i, (iid, emoji, label, _, _) in enumerate(bk.INTERESTS):
            b = QPushButton(f"{emoji}\n{label}".replace("&", "&&"))
            b.setObjectName("choice")
            b.setCheckable(True)
            b.setFixedHeight(84)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.choices[iid] = b
            gl.addWidget(b, i // 4, i % 4)
        for column in range(4):
            gl.setColumnStretch(column, 1)
        v.addWidget(grid)
        self.status = lbl("", "muted")
        v.addWidget(self.status)
        row = QHBoxLayout()
        skip = QPushButton("Skip for now")
        skip.clicked.connect(lambda: self.done.emit([]))
        go = QPushButton("Continue")
        go.setObjectName("primary")
        go.clicked.connect(lambda: self.done.emit([k for k, b in self.choices.items() if b.isChecked()]))
        row.addWidget(skip)
        row.addStretch(1)
        row.addWidget(go)
        v.addLayout(row)
        hb = QHBoxLayout()
        hb.addStretch(1)
        hb.addWidget(panel, 10)
        hb.addStretch(1)
        outer.addLayout(hb)
        outer.addStretch(2)

    def preset(self, ids):
        for k, b in self.choices.items():
            b.setChecked(k in ids)


class Hero(Panel):
    """The featured banner: a carousel that turns by itself and with the arrows."""
    opened = pyqtSignal(object)

    def __init__(self, apps: list, order, start: int = 0, height: int = 230, icon: int = 128):
        super().__init__(strong=True)
        self.apps, self.order, self.index = apps, order, start % len(apps)
        self.icon_size = icon
        self.setFixedHeight(height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 18, 14, 12)
        left, right = QPushButton("‹"), QPushButton("›")
        for b, step in ((left, -1), (right, 1)):
            b.setObjectName("round")
            b.setVisible(len(apps) > 1)
            b.clicked.connect(lambda _, d=step: self.turn(d))
        outer.addWidget(left)
        mid = QVBoxLayout()
        self.body = QStackedWidget()
        for app in apps:
            self.body.addWidget(self._slide(app))
        mid.addWidget(self.body, 1)
        self.dots = lbl("", "muted", align=Qt.AlignmentFlag.AlignCenter)
        mid.addWidget(self.dots)
        outer.addLayout(mid, 1)
        outer.addWidget(right)
        self.timer = QTimer(self)
        self.timer.setInterval(7000)
        self.timer.timeout.connect(lambda: self.turn(1))
        if len(apps) > 1:
            self.timer.start()
        self.turn(0)

    def _slide(self, app):
        pkg = app.pick(self.order)
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(20, 6, 20, 0)
        h.setSpacing(26)
        ic = IconLabel(self.icon_size)
        ic.set_app(app, pkg)
        h.addWidget(ic)
        c = QVBoxLayout()
        c.addStretch(1)
        c.addWidget(lbl(app.label, "h1"))
        c.addWidget(lbl(elide(pkg.desc, 160), "dim", wrap=True))
        c.addSpacing(10)
        b = QPushButton("View")
        b.setObjectName("primary")
        b.setFixedWidth(140)
        b.clicked.connect(lambda _, a=app: self.opened.emit(a))
        c.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)     # without this the button's width caps the column
        c.addStretch(1)
        h.addLayout(c, 1)
        return w

    def turn(self, step: int):
        self.index = (self.index + step) % len(self.apps)
        self.body.setCurrentIndex(self.index)
        self.dots.setText("  ".join("●" if n == self.index else "○" for n in range(len(self.apps))))
        if step and self.timer.isActive():
            self.timer.start()                      # a click restarts the countdown

    def paintEvent(self, e):
        p = QPainter(self)
        if SKIN_THEME:
            skins.paint_frame(p, QRectF(self.rect()), skin_look(kind="panel"))
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, qcolor(mix(VOID2, GOLD, 0.30), 240))
        g.setColorAt(1, qcolor(mix(VOID, CHERRY, 0.25), 240))
        p.setBrush(g)
        p.setPen(QPen(qcolor(GOLD, 80), 1))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), R(18), R(18))

    def mousePressEvent(self, e):
        self.opened.emit(self.apps[self.index])


TILE_COLORS = {**{c.id: c.color for c in categories.CATEGORIES}, "addons": "#c04f7c"}


class SunshineCard(QFrame):
    """A small note about Sunshine OS, the system these makers build. The window has no way to close it;
    only "show_sunshine_ad": false in the store's configuration file hides it."""

    def __init__(self, store):
        super().__init__()
        self.store = store
        self.setObjectName("boxed")
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 10, 10, 10)
        h.setSpacing(12)
        sun = lbl("☀")
        sun.setStyleSheet(f"font-size: 24px; color: {GOLD_B};")
        h.addWidget(sun)
        c = QVBoxLayout()
        c.setSpacing(0)
        c.addWidget(lbl("Sunshine OS", "h3"))
        t = lbl("An Arch-based Linux system with a configured desktop, from the makers of this store.", "dim", wrap=True)
        t.setStyleSheet("font-size: 12px;")
        c.addWidget(t)
        h.addLayout(c, 1)
        for text, url in (("Website", prefs.SUNSHINE_SITE), ("GitHub", prefs.SUNSHINE_GITHUB)):
            b = QPushButton(text)
            b.setObjectName("pill")
            b.setToolTip(url)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, u=url: QDesktopServices.openUrl(QUrl(u)))
            h.addWidget(b)


class CategoryTile(QPushButton):
    def __init__(self, iid: str, emoji: str, label: str):
        super().__init__(f"{emoji}  {label}".replace("&", "&&"))   # a lone & is a Qt shortcut mark
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(76)
        self.emoji = emoji
        base = TILE_COLORS.get(iid, "#68737d")
        self.index = list(TILE_COLORS).index(iid) if iid in TILE_COLORS else 0
        self.skinned, self.item = bool(SKIN_THEME), None
        if self.skinned:                      # one family of shapes, each category keeping a hint of its colour
            skin = skins.get(SKIN_THEME)
            self.item = skin.slot_art(SKIN_THEME["skin"], iid)
            painted = skins.art(SKIN_THEME["skin"]) is not None      # over a painting the tiles keep the theme's colour
            self.tint = mix(SKIN_THEME["surface"], base, 0.10 if painted else 0.38)
            if self.item is not None:                          # a world with item paintings keeps its own slot colour
                self.tint = SKIN_THEME["surface"]
                self.setText(label.replace("&", "&&"))
            ink = "#ffffff" if lum(self.tint) < 0.42 else "#14100c"
            room = "padding-left: 84px; text-align: left;" if self.item is not None else ""
            if self.item is None and emoji:              # the emoji becomes an icon coloured like the world's others
                self.setText("  " + label.replace("&", "&&"))
                self.setIcon(QIcon(skins.emoji_pixmap(emoji, 22, SKIN_THEME, STYLE_ICONS)))
                self.setIconSize(QSize(22, 22))
                self._sunstore_base_icon_size = QSize(22, 22)
            self.setStyleSheet(f"QPushButton {{ border: none; background: transparent; color: {ink}; font-size: 14px; font-weight: 700; {room} }}")
            return
        self.setStyleSheet(rounded(
            f"QPushButton {{ border: none; border-radius: 14px; color: white; font-size: 15px; font-weight: 700;"
            f" background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {mix(base, '#ffffff', 0.10)}, stop:1 {mix(base, '#000000', 0.30)}); }}"
            f"QPushButton:hover {{ background: {base}; }}"))

    def refresh_icon(self):
        if self.skinned and self.item is None and self.emoji:
            self.setIcon(QIcon(skins.emoji_pixmap(self.emoji, 22, SKIN_THEME, STYLE_ICONS)))


    def paintEvent(self, e):
        if self.skinned:
            painter = QPainter(self)
            skins.paint_frame(painter, QRectF(self.rect()),
                              skin_look(hover=self.underMouse(), kind="tile", index=self.index, tint=self.tint))
            if self.item is not None:                          # the item sits in a slot of its own at the left
                side = self.height() - 18
                slot = QRect(11, 9, side, side)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                painter.drawPixmap(slot, self.item)
                painter.setPen(QPen(qcolor("#d9a85a", 255 if self.underMouse() else 170), 1))
                painter.drawRect(slot)
            painter.end()
        super().paintEvent(e)


class TileFlow(CardFlow):
    GAP, MIN_W = 12, 230


class CopyBox(QFrame):
    """A code block with a copy icon, like the Flathub install box."""

    def __init__(self, text: str, store):
        super().__init__()
        self.setObjectName("codebox")
        self.text, self.store = text, store
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 10, 8, 10)
        self.label = l = QLabel(text)
        l.setWordWrap(True)
        l.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        h.addWidget(l, 1)
        b = QToolButton()
        b.setObjectName("copy")
        b.setText("⧉")
        b.setToolTip("Copy")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(self.copy)
        h.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)

    def set_text(self, text: str):
        self.text = text
        self.label.setText(text)

    def copy(self):
        QGuiApplication.clipboard().setText(self.text)
        self.store.toast("Copied. Paste it into a terminal.")


class CommandPopup(QFrame):
    """Dropdown under the Install button: Manual install, Run, and the other places to get the app."""

    def __init__(self, store, parent):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("popup")
        self.setFixedWidth(440)
        self.store = store

    def build(self, app: bk.App, pkg: bk.Pkg, switch):
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 20)
        v.setSpacing(8)
        if pkg.source == "wine":
            v.addWidget(lbl("Run", "h3"))
            v.addWidget(CopyBox(bk.run_command_for(pkg), self.store))
            v.addWidget(lbl("Remove", "h3"))
            v.addWidget(lbl("Takes the menu entry away. Use the Wine uninstaller from the Windows page to remove the program itself.", "dim", wrap=True))
            v.addWidget(CopyBox(bk.command_for(pkg, True), self.store))
        else:
            v.addWidget(lbl("Manual Install", "h3"))
            v.addWidget(lbl("This runs immediately. Use Queue install to review the plan before applying it.", "dim", wrap=True))
            v.addWidget(CopyBox(bk.command_for(pkg), self.store))
            v.addWidget(lbl("Run", "h3"))
            v.addWidget(CopyBox(bk.run_command_for(pkg), self.store))
            if pkg.installed:
                v.addWidget(lbl("Remove", "h3"))
                v.addWidget(CopyBox(bk.command_for(pkg, True), self.store))
        others = [s for s in app.sources if s != pkg.source]
        if others:
            v.addSpacing(6)
            v.addWidget(lbl("Get it from somewhere else", "h3"))
            for s in others:
                b = QPushButton(f"{source_name(s)}   ·   {app.items[s].name} {app.items[s].version}")
                b.setObjectName("pill")
                b.clicked.connect(lambda _, s=s: (self.close(), switch(app, app.items[s])))
                v.addWidget(b)

    def show_under(self, button: QWidget):
        self.adjustSize()
        g = button.mapToGlobal(button.rect().bottomRight())
        self.move(g.x() - self.width() + 1, g.y() + 8)
        self.show()


class Detail(QWidget):
    back = pyqtSignal()

    def __init__(self, store):
        super().__init__()
        self.store, self.app, self.pkg = store, None, None
        self._removal = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 14, 32, 14)
        outer.setSpacing(12)
        head = Panel(strong=True)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(26, 22, 26, 22)
        hl.setSpacing(22)
        self.icon = IconLabel(112)
        hl.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        c = QVBoxLayout()
        c.setSpacing(4)
        self.kind = lbl("", "step")
        self.title = lbl("", "h1")
        self.meta = lbl("", "dim")
        c.addWidget(self.kind)
        c.addWidget(self.title)
        c.addWidget(self.meta)
        self.pills = QHBoxLayout()
        self.pills.setSpacing(8)
        c.addSpacing(6)
        c.addWidget(lbl("INSTALL FROM", "step"))
        c.addLayout(self.pills)
        c.addSpacing(8)
        act = QHBoxLayout()
        act.setSpacing(0)
        self.btn = QPushButton("Get")
        self.btn.setObjectName("get")
        self.btn.clicked.connect(self.act)
        self.arrow = QToolButton()
        self.arrow.setObjectName("getarrow")
        self.arrow.setText("▾")
        self.arrow.setToolTip("Manual install, run command, other sources")
        self.arrow.clicked.connect(self.open_popup)
        act.addWidget(self.btn)
        act.addWidget(self.arrow)
        act.addSpacing(12)
        self.heart = QPushButton("♡")
        self.heart.setObjectName("round")
        self.heart.clicked.connect(self.toggle_heart)
        act.addWidget(self.heart)
        act.addSpacing(8)
        self.queue_btn = QPushButton()
        self.queue_btn.setObjectName("queue")
        self.queue_btn.clicked.connect(self.queue_current)
        act.addWidget(self.queue_btn)
        act.addSpacing(12)
        self.rm = QPushButton("Uninstall")
        self.rm.setObjectName("danger")
        self.rm.clicked.connect(lambda: self.queue_current(remove=True, open_queue=True))
        act.addWidget(self.rm)
        act.addStretch(1)
        c.addLayout(act)
        hl.addLayout(c, 1)
        outer.addWidget(head)


        tabs = QHBoxLayout()
        self.tab_btns = []
        for i, name in enumerate(("Overview", "Related versions", "Related software", "Details")):
            t = QPushButton(name)
            t.setObjectName("pill")
            t.setCheckable(True)
            t.clicked.connect(lambda _, i=i: self.tab(i))
            tabs.addWidget(t)
            self.tab_btns.append(t)
        tabs.addStretch(1)
        outer.addLayout(tabs)
        self.body = Page()
        outer.addWidget(self.body, 1)
        self._idx = 0

    def resizeEvent(self, e):
        super().resizeEvent(e)
        side = max(24, (e.size().width() - LAYOUT.page_width) // 2)
        self.layout().setContentsMargins(side, 14, side, 14)

    # ---- content
    def show_app(self, app: bk.App, pkg: bk.Pkg | None = None):
        self.app = app
        self.pkg = pkg or app.pick(self.store.order)
        self._removal = False
        p = self.pkg
        self.icon.set_app(app, p)
        self.kind.setText(source_kind(p.source).upper() + ("  ·  INSTALLED" if p.installed else ""))
        self.title.setText(p.label)
        self.fill_meta()
        while self.pills.count():
            w = self.pills.takeAt(0).widget()
            if w:
                w.deleteLater()
        for s in app.sources:
            pb = QPushButton(source_name(s) + ("  ✔" if app.items[s].installed else ""))
            pb.setObjectName("pill")
            pb.setCheckable(True)
            pb.setChecked(s == p.source)
            col = GREEN if app.items[s].installed else source_color(s)
            pb.setStyleSheet(f"QPushButton#pill {{ border-color: {col}; }} QPushButton#pill:checked {{ background: {OVERLAY_H}; color: {col}; border-width: 2px; }}")
            pb.clicked.connect(lambda _, s=s: self.show_app(app, app.items[s]))
            self.pills.addWidget(pb)
        self.pills.addStretch(1)
        self.btn.setText("Open" if p.source == "wine" else ("Queue reinstall" if p.installed else "Queue install"))
        self.rm.setText("Remove from menu" if p.source == "wine" else "Uninstall")
        self.rm.setVisible(p.installed)
        self.sync_queue()
        self.sync_heart()
        self.tab(0)
        if p.source == "winget":
            spawn(bk.live_winget, p.name, on_done=lambda r, p=p: self.live(p, r))
        if p.source == "aur":                        # catalog is a few hours old at most: freshen this one package
            spawn(bk.live_aur, p.name, on_done=lambda r, p=p: self.live(p, r))

    def fill_meta(self):
        p = self.pkg
        bits = [p.version, p.maintainer and f"by {p.maintainer}"]
        if p.votes:
            bits.append(f"★ {p.votes} votes")
        if p.out_of_date:
            bits.append("⚠ flagged out of date")
        self.meta.setText("  ·  ".join(b for b in bits if b))

    def live(self, p, r):
        if isinstance(r, Exception) or not r or self.pkg is not p:
            return
        for k, v in r.items():
            setattr(p, k, v)
        self.fill_meta()
        if self._idx == 0:
            self.tab(0)

    def _ref(self):
        return self.pkg.app_id if self.pkg.source in ("flatpak", "appimage") else self.pkg.name

    def toggle_heart(self):
        added = prefs.toggle_favourite(self.store.cfg, self.pkg.source, self._ref(), self.pkg.label)
        bk.save_config(self.store.cfg)
        self.store.toast(("Added to your favourites: " if added else "Removed from your favourites: ") + self.pkg.label)
        self.sync_heart()

    def sync_heart(self):
        on = prefs.is_favourite(self.store.cfg, self.pkg.source, self._ref())
        self.heart.setVisible(self.pkg.source != "wine")
        self.heart.setText("♥" if on else "♡")
        self.heart.setToolTip("Remove from favourites" if on else "Add to favourites")

    def queue_current(self, remove=None, open_queue=False):
        if remove is None:
            remove = self.pkg.installed
        self.store.toggle_queue(self.pkg, remove=remove)
        self.sync_queue()
        if open_queue:
            self.store.go("queue")

    def sync_queue(self):
        if not self.pkg:
            return
        self.queue_btn.setVisible(self.pkg.source != "wine")
        if self.store.is_queued(self.pkg):
            self.queue_btn.setText("✓  Queued (click to undo)")
        else:
            self.queue_btn.setText("+  Queue removal" if self.pkg.installed else "+  Add to queue")

    def open_popup(self):
        if not self.pkg:
            return
        pop = CommandPopup(self.store, self)
        pop.build(self.app, self.pkg, self.show_app)
        pop.show_under(self.arrow)

    def act(self):
        if self.pkg.source == "wine":
            QProcess.startDetached("bash", ["-c", windows.run_command({"exec": next((e["exec"] for e in windows.entries() if e["path"] == self.pkg.app_id), "")})])
            self.store.toast("Starting " + self.pkg.label + "…")
        else:
            self.queue_current(remove=False, open_queue=True)

    def tab(self, i):
        self._idx = i
        for j, t in enumerate(self.tab_btns):
            t.setChecked(j == i)
        self.body.clear()
        p, a = self.pkg, self.app
        if i == 0:
            self.body.v.addWidget(lbl(p.desc or "No description available.", "dim", wrap=True))
            if p.cats:
                self.body.v.addWidget(lbl("CATEGORIES", "step"))
                self.body.v.addWidget(lbl(p.cats.replace(",", "  ·  "), "dim"))
            self.body.v.addWidget(lbl("WHERE ELSE YOU CAN GET IT", "step"))
            self.body.v.addWidget(lbl("  ·  ".join(source_name(s) + (" ✔" if a.items[s].installed else "") for s in a.sources), "dim"))
        elif i == 1:
            self.body.v.addWidget(lbl("Release, -bin and -git builds of this app in the AUR.", "dim"))
            self.body.message("Looking…")
            spawn(bk.related, a.key, on_done=self.related_ready)
        elif i == 2:
            self.body.v.addWidget(lbl("Clients, plugins and forks of this app, and what it is a client or fork of.", "dim", wrap=True))
            self.body.message("Looking…")
            spawn(bk.related_software, a.key, a.label, on_done=self.software_ready)
        else:
            rows = [("Package", p.name), ("Source", source_name(p.source) + (f" ({p.repo})" if p.repo else "")), ("Version", p.version),
                    ("Maintainer", p.maintainer), ("Website", p.url), ("Votes", str(p.votes) if p.votes else ""),
                    ("Popularity", f"{p.popularity:.2f}" if p.popularity else ""), ("Identifier", p.app_id)]
            for k, v in rows:
                if v:
                    r = QHBoxLayout()
                    kl = lbl(k.upper(), "step")
                    kl.setFixedWidth(120)
                    r.addWidget(kl)
                    vl = lbl(v, "dim", wrap=True)
                    vl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                    r.addWidget(vl, 1)
                    self.body.v.addLayout(r)
        self.body.end()

    def software_ready(self, res):
        if self._idx != 2:
            return
        self.body.clear()
        self.body.v.addWidget(lbl("Clients, plugins and forks of this app, and what it is a client or fork of.", "dim", wrap=True))
        if isinstance(res, Exception) or not res:
            self.body.message("No related software found in the catalogue yet.")
            return
        for g in res:
            self.body.v.addSpacing(10)
            self.body.v.addWidget(lbl(g.title, "h2"))
            self.body.v.addWidget(lbl(g.sub, "dim"))
            for a, conf, ev, origin in g.entries[:8]:
                r = Row(a, self.store.order, self.store)
                r.setToolTip(f"{origin} · confidence {conf:.0%}\n{ev}")
                r.clicked.connect(self.store.open_app)
                self.body.v.addWidget(r)
        self.body.end()

    def related_ready(self, res):
        if self._idx != 1:
            return
        self.body.clear()
        self.body.v.addWidget(lbl("Release, -bin and -git builds of this app in the AUR.", "dim"))
        if isinstance(res, Exception) or not res:
            self.body.message("No related versions found.")
            return
        apps = []
        for p in res:
            a = bk.App(p.name)
            a.items["aur"] = p
            apps.append(a)
        self.body.cards(apps, self.store.order, lambda a: self.show_app(a, a.items["aur"]))
        self.body.end()


class Preview(QLabel):
    """A screenshot from the web, scaled to fill its box."""

    def __init__(self, w: int, h: int, url: str, text: str = ""):
        super().__init__(text)
        self.box = (w, h)
        self.setFixedSize(w, h)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(rounded(f"background: {OVERLAY}; border-radius: 10px; color: {MUTED};"))
        if url.startswith("https://"):
            spawn(_fetch_icon, url, on_done=self._loaded)

    def _loaded(self, path):
        if isinstance(path, Exception):
            return
        reader = QImageReader(path)
        reader.setDecideFormatFromContent(True)
        image = reader.read()
        if image.isNull():
            return
        try:
            pm = QPixmap.fromImage(image).scaled(*self.box, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                 Qt.TransformationMode.SmoothTransformation)
            self.setPixmap(pm.copy((pm.width() - self.box[0]) // 2, (pm.height() - self.box[1]) // 2, *self.box))
        except RuntimeError:                         # label already deleted
            pass


def _count(n: int) -> str:
    return f"{n / 1_000_000:.1f}M" if n >= 1_000_000 else f"{n / 1000:.0f}k" if n >= 1000 else str(n)


class AddonCard(QFrame):
    clicked = pyqtSignal(object)

    def __init__(self, addon, installed: bool, parent=None):
        super().__init__(parent)
        self.addon = addon
        self.setObjectName("card")
        self.setStyleSheet(rounded(f"QFrame#card {{ border: 1px solid {GREEN if installed else LINE}; border-radius: 14px; background: {SURFACE_RGBA}; }}"
                                   f"QFrame#card:hover {{ background: {HOVER_RGBA}; border-color: {GOLD_DIM}; }} QLabel {{ border: none; }}"))
        self.setFixedHeight(224)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(4)
        v.addWidget(Preview(268, 140, addon.preview, "no preview"), 0, Qt.AlignmentFlag.AlignHCenter)
        v.addWidget(lbl(elide(addon.name, 32), "h3"))
        by = lbl(elide(f"by {addon.author}" if addon.author else "", 38), "dim")
        by.setStyleSheet("font-size: 12px;")
        v.addWidget(by)
        foot = [f"⬇ {_count(addon.downloads)}", f"★ {addon.score / 10:.1f}"] + ([f"<span style='color:{GREEN}'>✔ Installed</span>"] if installed else [])
        info = lbl("&nbsp;&nbsp;&nbsp;".join(foot))
        info.setTextFormat(Qt.TextFormat.RichText)
        info.setStyleSheet(f"font-size: 11px; color: {MUTED};")
        v.addWidget(info)

    def mousePressEvent(self, e):
        self.clicked.emit(self.addon)


class AddonFlow(CardFlow):
    GAP, MIN_W = 14, 290


class AddonsPage(Page):
    """Themes, icons, wallpapers and more from the KDE Store."""

    def __init__(self, store):
        super().__init__()
        self.store = store
        self.kind = addons.available_kinds()[0].id
        self.sort, self.query, self.page_no = "down", "", 0
        self.found: list = []
        self.total = 0
        self._request = 0

    def build(self):
        self.clear()
        self.heading("Add-ons", "Wallpapers from the KDE Store." if bk.WINDOWS else
                     "Themes, icons, cursors, wallpapers and more from the KDE Store. They are installed for you only, without a password.")
        kinds = FlowRow()
        for k in addons.available_kinds():
            b = QPushButton(f"{k.emoji}  {k.label}")
            b.setObjectName("pill")
            b.setCheckable(True)
            b.setChecked(k.id == self.kind)
            b.clicked.connect(lambda _, k=k.id: self.pick(k))
            kinds.add(b)
        self.v.addWidget(kinds)
        bar = QHBoxLayout()
        self.search = QLineEdit(self.query)
        self.search.setObjectName("search")
        self.search.setPlaceholderText(f"Search {addons.BY_ID[self.kind].label.lower()}…  (press Enter)")
        self.search.returnPressed.connect(self.run_search)
        bar.addWidget(self.search, 1)
        self.order = QComboBox()
        for key, label in addons.SORTS:
            self.order.addItem(label, key)
        self.order.setCurrentIndex([k for k, _ in addons.SORTS].index(self.sort))
        self.order.currentIndexChanged.connect(lambda i: (setattr(self, "sort", self.order.itemData(i)), self.reload()))
        bar.addWidget(self.order)
        self.v.addLayout(bar)
        self.holder = QVBoxLayout()
        self.v.addLayout(self.holder)
        self.end()
        self.reload()

    def pick(self, kind):
        self.kind, self.query = kind, ""
        self.build()

    def run_search(self):
        self.query = self.search.text().strip()
        self.reload()

    def reload(self):
        self.page_no, self.found = 0, []
        self.fetch()

    def fetch(self):
        self._request += 1
        mine = self._request
        self.show_results("Asking the KDE Store…")

        def done(res):
            if mine != self._request:
                return
            if isinstance(res, Exception):
                self.show_results(str(res))
                return
            items, self.total = res
            have = {a.id for a in self.found}
            self.found += [a for a in items if a.id not in have]
            self.show_results("" if self.found else "Nothing found.")
        spawn(addons.browse, self.kind, self.query, self.sort, self.page_no, on_done=done)

    def more(self):
        self.page_no += 1
        self.fetch()

    def show_results(self, message=""):
        self._drop(self.holder)
        if self.found:
            installed = addons.load()
            flow = AddonFlow()
            for a in self.found:
                card = AddonCard(a, a.id in installed, flow)
                card.clicked.connect(self.store.open_addon)
                flow.add(card)
            self.holder.addWidget(flow)
        if message:
            self.holder.addWidget(lbl(message, "muted", wrap=True, align=Qt.AlignmentFlag.AlignCenter))
        elif len(self.found) < self.total:
            b = QPushButton(f"Show more  ({len(self.found)} of {self.total:,})")
            b.setObjectName("pill")
            b.clicked.connect(self.more)
            self.holder.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)


class AddonDetail(Page):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.addon = None

    def show_addon(self, addon):
        self.addon = addon
        kind = addons.BY_ID[addon.kind]
        entry = addons.load().get(addon.id)
        self.clear()
        self.verticalScrollBar().setValue(0)
        self.v.addWidget(lbl(addon.name, "h1", wrap=True))
        self.v.addWidget(lbl("  ·  ".join(x for x in (kind.label, f"by {addon.author}" if addon.author else "",
                                                     f"⬇ {_count(addon.downloads)}", f"★ {addon.score / 10:.1f}", addon.version) if x), "dim"))
        shots = FlowRow()
        for url in addon.previews[:4]:
            shots.add(Preview(300, 170, url))
        self.v.addWidget(shots)
        if kind.runs_code:
            warn = lbl("⚠  This kind of add-on can contain code that runs inside your desktop. It is made by a KDE Store user, "
                       "not by Sunshine Store. Install it only if you trust the author.", "dim", wrap=True)
            self.v.addWidget(warn)
        if entry:
            bar = QHBoxLayout()
            rm = QPushButton("Remove")
            rm.setObjectName("danger")
            rm.clicked.connect(lambda: self.store.run_changes([actions.addon_change(addon, remove=True)], self.refresh))
            bar.addWidget(rm)
            if bk.WINDOWS and addons.wallpaper_image(addon.id):
                use = QPushButton("Set as wallpaper")
                use.setObjectName("primary")
                use.clicked.connect(lambda: self.store.toast(
                    "Wallpaper changed." if addons.set_windows_wallpaper(addons.wallpaper_image(addon.id)) else "Windows refused that picture."))
                bar.addWidget(use)
            bar.addStretch(1)
            self.v.addLayout(bar)
            if not bk.WINDOWS and kind.hint:
                self.v.addWidget(lbl(f"Installed. Choose it in {kind.hint}.", "muted", wrap=True))
        self.v.addSpacing(8)
        self.v.addWidget(lbl("Files", "h2"))
        box = QFrame()
        box.setObjectName("boxed")
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 10, 12, 10)
        for f in addon.files[:30]:
            line = QHBoxLayout()
            line.addWidget(lbl(elide(f.name, 70), "h3"))
            size = f"{f.size_kb / 1024:.1f} MB" if f.size_kb >= 1024 else f"{f.size_kb} KB"
            line.addWidget(lbl(size, "muted"), 1)
            here = bool(entry) and entry.get("file") == f.name
            b = QPushButton("✔ Installed" if here else "Install")
            b.setObjectName("pill")
            b.clicked.connect(lambda _, n=f.number: self.install(n))
            line.addWidget(b)
            v.addLayout(line)
        if not addon.files:
            v.addWidget(lbl("This add-on has no direct download. Open its web page.", "dim"))
        self.v.addWidget(box)
        if addon.page:
            link = lbl(f"<a style='color:{GOLD_B}' href='{addon.page}'>Open the add-on's web page</a>")
            link.setOpenExternalLinks(addon.page.startswith("https://"))
            self.v.addWidget(link)
        text = addon.description or addon.summary
        if text:
            self.v.addSpacing(8)
            d = lbl(text[:4000], "dim", wrap=True)
            d.setTextFormat(Qt.TextFormat.PlainText)
            self.v.addWidget(d)
        self.end()

    def confirm_code(self) -> bool:
        if not addons.BY_ID[self.addon.kind].runs_code:
            return True
        return QMessageBox.question(self, "This add-on can run code",
                                    f"“{self.addon.name}” by {self.addon.author or 'an unknown author'} can run code on your desktop. "
                                    "Install it?") == QMessageBox.StandardButton.Yes

    def install(self, number):
        if self.confirm_code():
            self.store.run_changes([actions.addon_change(self.addon, number)], self.refresh)

    def refresh(self):
        if self.store.stack.currentWidget() is self:
            self.show_addon(self.addon)


class FlowRow(QWidget):
    """Widgets of different widths that wrap onto the next line."""
    GAP = 8

    def __init__(self):
        super().__init__()
        self.items: list = []

    def add(self, widget):
        widget.setParent(self)
        self.items.append(widget)
        widget.show()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        x = y = line = 0
        for w in self.items:
            size = w.sizeHint().expandedTo(w.minimumSize())
            if x and x + size.width() > self.width():
                x, y, line = 0, y + line + self.GAP, 0
            w.setGeometry(x, y, size.width(), size.height())
            x += size.width() + self.GAP
            line = max(line, size.height())
        self.setMinimumHeight(y + line)


class WidgetsPage(Page):
    """The desktop's widgets. UNI's widget engine does the work; this page shows it."""

    def __init__(self, store):
        super().__init__()
        self.store = store
        self._request = 0

    def build(self):
        self._request += 1
        mine = self._request
        self.clear()
        desktop = widgets_engine.LABELS[widgets_engine.detect()]
        self.heading("Widgets", f"Widgets for {desktop}.")
        self.message("Looking for widgets…")
        self.end()

        def done(found):
            if mine == self._request:
                self.show_widgets(found)
        spawn(widgets_engine.listing, on_done=done)

    def show_widgets(self, found):
        at = self.verticalScrollBar().value()
        self.clear()
        desktop = widgets_engine.LABELS[widgets_engine.detect()]
        self.heading("Widgets", f"Widgets for {desktop}.")
        if isinstance(found, Exception):
            self.message(f"Could not read the widgets: {found}")
            self.end()
            return
        # Only the desktop's own widgets. Programs that draw widgets of their own are ordinary apps, not part of this page.
        found = [(system, [i for i in items if i.id != "windfall"], error)
                 for system, items, error in found if system.id != "programs"]
        if not found:
            self.message(f"The store cannot manage widgets on {desktop}. It works with KDE Plasma, Xfce and GNOME.")
        for system, items, error in found:
            self.v.addSpacing(10)
            row = QHBoxLayout()
            row.addWidget(lbl(system.label, "h2"))
            row.addStretch(1)
            if system.addon_kind:
                more = QPushButton("Get more from the KDE Store")
                more.setObjectName("pill")
                more.clicked.connect(lambda _=False, k=system.addon_kind: self.get_more(k))
                row.addWidget(more)
            self.v.addLayout(row)
            self.v.addWidget(lbl(system.about, "dim", wrap=True))
            if error:
                self.v.addWidget(lbl(error, "muted", wrap=True))
            if items:
                box = QFrame()
                box.setObjectName("boxed")
                column = QVBoxLayout(box)
                column.setContentsMargins(16, 8, 12, 8)
                for item in items:
                    column.addLayout(self.line(system, item))
                self.v.addWidget(box)
        self.end()
        QTimer.singleShot(0, lambda: self.verticalScrollBar().setValue(at))

    def line(self, system, item):
        row = QHBoxLayout()
        text = QVBoxLayout()
        text.setSpacing(0)
        # a widget that cannot be installed from here says how to get it
        about = "  ·  ".join(x for x in (item.about, item.note if not item.installed else "") if x)
        for value, name in ((item.name, "h3"), (about, "muted")):
            if value:
                label = lbl(elide(value, 120), name)
                label.setTextFormat(Qt.TextFormat.PlainText)      # names come from files on disk
                label.setMinimumWidth(0)
                label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                text.addWidget(label)
        row.addLayout(text, 1)
        if item.enabled:
            on = lbl("● On")
            on.setStyleSheet(f"color: {GREEN}; font-weight: 700;")
            row.addWidget(on)
        if not item.installed and item.package:
            self.button(row, "Install", lambda: self.install(item))
        if item.installed and item.can_enable and not (item.enabled and system.id != "plasma"):
            self.button(row, "Add another" if item.enabled else "Turn on" if system.id != "xfce" else "Add to panel",
                        lambda: self.switch(system, item, True))
        if item.installed and item.can_disable and item.enabled is not False:
            self.button(row, "Turn off", lambda: self.switch(system, item, False))
        return row

    def button(self, row, text, action):
        b = QPushButton(text)
        b.setObjectName("pill")
        b.clicked.connect(lambda _=False: action())
        row.addWidget(b)

    def get_more(self, kind):
        self.store.addons_page.kind = kind
        self.store.go("addons")

    def install(self, item):
        change = actions.Change(item.package[0], item.package[1], item.name)
        self.store.run_changes([change], lambda: self.store.stack.currentWidget() is self and self.build())

    def switch(self, system, item, on):
        def work():
            return system.enable(item.id) if on else system.disable(item.id)

        def done(result):
            self.store.toast(str(result))
            if self.store.stack.currentWidget() is self:
                self.build()
        spawn(work, on_done=done)


class DropZone(QFrame):
    dropped = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setFixedHeight(150)
        self.setObjectName("drop")
        self._style(False)
        v = QVBoxLayout(self)
        v.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon = lbl("⬇", "h1", align=Qt.AlignmentFlag.AlignCenter)
        v.addWidget(icon)
        v.addWidget(lbl("Drop a Windows installer or game here (.exe, .msi)", "h3", align=Qt.AlignmentFlag.AlignCenter))
        v.addWidget(lbl("or", "muted", align=Qt.AlignmentFlag.AlignCenter))
        b = QPushButton("Browse…")
        b.setObjectName("pill")
        b.setFixedWidth(140)
        b.clicked.connect(self.browse)
        v.addWidget(b, 0, Qt.AlignmentFlag.AlignCenter)

    def _style(self, hot: bool):
        col = GOLD if hot else GOLD_DIM
        self.setStyleSheet(f"QFrame#drop {{ border: 2px dashed {col}; border-radius: 8px; background: {rgba(GOLD, 0.10 if hot else 0.04)}; }}"
                           f"QFrame#drop QLabel {{ border: none; background: transparent; }}")

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a Windows program", os.path.expanduser("~/Downloads"),
                                              "Windows programs (*.exe *.msi *.bat *.lnk);;All files (*)")
        if path:
            self.dropped.emit(path)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(u.toLocalFile().lower().endswith(windows.EXTS) for u in e.mimeData().urls()):
            e.acceptProposedAction()
            self._style(True)

    def dragLeaveEvent(self, e):
        self._style(False)

    def dropEvent(self, e):
        self._style(False)
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if p.lower().endswith(windows.EXTS):
                self.dropped.emit(p)
                break


class WindowsPage(Page):
    """Install Windows apps and games with Wine or Proton; the ones already installed show up in the catalog too."""

    def __init__(self, store):
        super().__init__()
        self.store = store
        self.pending = None

    def build(self):
        st = self.store
        self.clear()
        self.heading("Windows apps & games", "Run Windows programs on Sunshine OS. Drop an installer below: it is run with Wine or Proton in the "
                     "terminal at the bottom, and the menu entry is created for you afterwards.", "WINDOWS")
        have = windows.runners()
        if not have:
            p = Panel()
            v = QVBoxLayout(p)
            v.setContentsMargins(22, 18, 22, 18)
            v.addWidget(lbl("Wine is not installed yet", "h3"))
            v.addWidget(lbl("Wine runs Windows programs. Install it from the store, then come back here.", "dim", wrap=True))
            b = QPushButton("Find Wine in the store")
            b.setObjectName("primary")
            b.clicked.connect(lambda: (st.search.setText("wine"), st.do_search()))
            v.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
            self.v.addWidget(p)
        dz = DropZone()
        dz.dropped.connect(self.ask)
        self.v.addWidget(dz)
        self.slot = QVBoxLayout()
        self.v.addLayout(self.slot)

        row = QHBoxLayout()
        scan = QPushButton("Find Steam / Proton games")
        scan.setObjectName("pill")
        scan.setEnabled(windows.has_steam_shortcuts())
        scan.setToolTip("Runs steam-shortcuts: makes menu entries for installed Steam and Proton games" if windows.has_steam_shortcuts()
                        else "steam-shortcuts is not installed")
        scan.clicked.connect(lambda: st.run_steam_shortcuts())
        row.addWidget(scan)
        watch = QCheckBox("Create menu entries automatically after each install")
        watch.setEnabled(windows.has_steam_shortcuts())
        watch.setChecked(windows.watch_enabled())
        watch.toggled.connect(lambda on: st.term.run(["steam-shortcuts", "--install-watch" if on else "--remove-watch"], "Steam shortcuts watcher"))
        row.addWidget(watch)
        row.addStretch(1)
        self.v.addLayout(row)

        self.v.addSpacing(8)
        self.v.addWidget(lbl("Installed Windows apps", "h2"))
        apps = []
        for p in bk.windows_pkgs(True):
            a = bk.App(p.name)
            a.items["wine"] = p
            apps.append(a)
        if apps:
            self.cards(apps, st.order, st.open_app)
        else:
            self.v.addWidget(lbl("Nothing here yet. Apps installed with Wine or Proton, and Steam games, appear here and in search.", "muted", wrap=True))
        self.end()

    def ask(self, exe: str):
        while self.slot.count():
            it = self.slot.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        p = Panel(strong=True)
        v = QVBoxLayout(p)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(lbl("READY TO INSTALL", "step"))
        v.addWidget(lbl(os.path.basename(exe), "h3"))
        v.addWidget(lbl(exe, "muted", wrap=True))
        found = windows.list_runners()
        run_with = QComboBox()
        for r in found:
            run_with.addItem(f"{r.label}   ({r.origin})", r.id)
        install_into = QComboBox()
        for box in (run_with, install_into):
            box.setMinimumWidth(360)
        for text, box in (("Run with", run_with), ("Install into", install_into)):
            row = QHBoxLayout()
            name = lbl(text, "dim")
            name.setFixedWidth(90)
            row.addWidget(name)
            row.addWidget(box)
            row.addStretch(1)
            v.addLayout(row)
        about = lbl("", "muted", wrap=True)
        v.addWidget(about)
        command = CopyBox("", self.store)
        v.addWidget(command)

        def runner():
            return run_with.currentData() or "wine"

        def prefix():
            return install_into.currentData() or ""

        def show_command(*_):
            command.set_text(shlex.join(windows.install_argv(exe, runner(), prefix())))
            about.setText("A new prefix of its own, so one program can never break another." if not prefix()
                          else "Installs next to what is already in this prefix. A different Wine or Proton may upgrade it.")

        def fill_prefixes(*_):
            """Proton without umu-launcher cannot reuse a plain Wine prefix, so none are offered for it."""
            keep = prefix()
            chosen = windows.find_runner(runner())
            install_into.blockSignals(True)
            install_into.clear()
            install_into.addItem("A new prefix", "")
            if not chosen or chosen.kind == "wine" or windows.has_umu():
                for name, folder, origin in windows.list_prefixes():
                    install_into.addItem(f"{name}   ({origin})", folder)
            install_into.setCurrentIndex(max(0, install_into.findData(keep)))
            install_into.blockSignals(False)
            show_command()

        run_with.currentIndexChanged.connect(fill_prefixes)
        install_into.currentIndexChanged.connect(show_command)
        fill_prefixes()
        btns = QHBoxLayout()
        go = QPushButton("Install")
        go.setObjectName("primary")
        go.setEnabled(bool(found))
        go.clicked.connect(lambda: (self.store.install_windows(exe, runner(), prefix=prefix()), p.deleteLater()))
        add = QPushButton("Already installed: just add it to the menu")
        add.setObjectName("pill")
        add.setEnabled(bool(found))
        add.clicked.connect(lambda: (self.store.install_windows(exe, runner(), add_only=True, prefix=prefix()), p.deleteLater()))
        no = QPushButton("Cancel")
        no.clicked.connect(p.deleteLater)
        btns.addWidget(go)
        btns.addWidget(add)
        btns.addStretch(1)
        btns.addWidget(no)
        v.addLayout(btns)
        self.slot.addWidget(p)


FILE_ONLY = ("show_sunshine_ad",)        # changed by editing the configuration file, never from the window


class SettingsPage(QScrollArea):
    """One category's panels, in a readable column."""
    WIDTH = 900

    def __init__(self, title: str):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        self.setWidget(inner)
        self.box = QVBoxLayout(inner)
        self.box.setSpacing(14)
        self.box.addWidget(lbl(title, "h2"))
        self.panels: list = []

    def resizeEvent(self, e):
        super().resizeEvent(e)
        side = max(24, (e.size().width() - self.WIDTH) // 2)
        self.box.setContentsMargins(side, 8, side, 24)


def searchable_text(panel: QWidget) -> str:
    words = []
    for w in panel.findChildren(QWidget):
        if isinstance(w, (QLabel, QCheckBox, QPushButton)):
            words.append(w.text())
        words.append(w.toolTip())
    return " ".join(words).replace("&&", "&").lower()


class Settings(QWidget):
    """Categories in a sidebar with a search box, one category on screen: the way system settings and
    most large apps lay them out."""
    SECTIONS = (("themes", "🎨", "Appearance", "_appearance"), ("layout", "▦", "Layout", "_layouts"),
                ("general", "⚙", "General", "_behaviour"), ("sources", "📦", "Sources", "_sources"),
                ("catalogue", "🔎", "Catalogue", "_catalogue"), ("profiles", "👤", "Profiles", "_profiles"),
                ("password", "🔑", "Password", "_password"), ("cli", "⌨", "Command line", "_command_line"),
                ("advanced", "🛠", "Advanced", "_advanced"))

    def __init__(self, store):
        super().__init__()
        self.store = store
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        side = QFrame()
        side.setObjectName("setside")
        side.setFixedWidth(236)
        column = QVBoxLayout(side)
        column.setContentsMargins(12, 12, 12, 12)
        column.setSpacing(2)
        column.addWidget(lbl("Settings", "h2"))
        self.finder = QLineEdit()
        self.finder.setPlaceholderText("Search settings…")
        self.finder.setClearButtonEnabled(True)
        self.finder.textChanged.connect(self.filter)
        column.addWidget(self.finder)
        column.addSpacing(8)
        self.pages_box = QStackedWidget()
        self.pages, self.entries, self._page = {}, {}, None
        for key, emoji, title, build in self.SECTIONS:
            if key == "password" and bk.WINDOWS:             # Windows asks through its own prompt, per installer
                continue
            self._page = page = SettingsPage(title)
            getattr(self, build)()
            page.box.addStretch(1)
            self.pages[key] = page
            self.pages_box.addWidget(page)
            entry = QPushButton(f"{emoji}   {title}")
            entry.setObjectName("setnav")
            entry.setCheckable(True)
            entry.setCursor(Qt.CursorShape.PointingHandCursor)
            entry.clicked.connect(lambda _, k=key: self.show_section(k))
            self.entries[key] = entry
            column.addWidget(entry)
        column.addStretch(1)
        row.addWidget(side)
        row.addWidget(self.pages_box, 1)
        self.show_section(getattr(store, "settings_section", "themes"))

    def show_section(self, key):
        key = key if key in self.pages else "themes"
        self.store.settings_section = key                    # survives the rebuild after a theme change
        self.pages_box.setCurrentWidget(self.pages[key])
        for k, b in self.entries.items():
            b.setChecked(k == key)

    def verticalScrollBar(self):
        return self.pages_box.currentWidget().verticalScrollBar()

    def filter(self, text):
        needle = text.strip().lower()
        matches = []
        for key, page in self.pages.items():
            titled = needle in self.entries[key].text().lower()
            hit = False
            for panel in page.panels:
                show = not needle or titled or needle in searchable_text(panel)
                panel.setVisible(show)
                hit = hit or show
            self.entries[key].setVisible(not needle or hit)
            if hit:
                matches.append(key)
        current = getattr(self.store, "settings_section", "themes")
        if matches and current not in matches:
            self.show_section(matches[0])

    # ---- building blocks
    def panel(self, title, text=""):
        pa = Panel()
        v = QVBoxLayout(pa)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(8)
        v.addWidget(lbl(title, "h3"))
        if text:
            v.addWidget(lbl(text, "dim", wrap=True))
        self._page.box.addWidget(pa)
        self._page.panels.append(pa)
        return v

    def button(self, text, action, name="pill"):
        b = QPushButton(text)
        b.setObjectName(name)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda _: action())
        return b

    def line(self, v, *widgets, stretch=True):
        row = QHBoxLayout()
        row.setSpacing(8)
        for w in widgets:
            row.addWidget(w)
        if stretch:
            row.addStretch(1)
        v.addLayout(row)
        return row

    def check(self, v, key, text, after=None):
        box = QCheckBox(text)
        box.setChecked(prefs.get(self.store.cfg, key))

        def changed(on):
            self.set_flag(key, on)
            if after:
                after(on)
        box.toggled.connect(changed)
        v.addWidget(box)
        return box

    def set_flag(self, key, value):
        self.store.cfg[key] = value
        bk.save_config(self.store.cfg)

    def say(self, text):
        self.store.toast(text)

    def attempt(self, work):
        """Run a file operation and show why it failed."""
        try:
            work()
        except prefs.PrefsError as exc:
            QMessageBox.warning(self, "Sunshine Store", str(exc))

    # ---- layouts
    def _layouts(self):
        v = self.panel("Layout", "Where navigation sits, what the first page shows and how apps are drawn. Works with every theme.")
        grid = CardFlow()
        grid.MIN_W, grid.GAP = 250, 10
        current = prefs.get(self.store.cfg, "layout")
        for layout in layouts.LAYOUTS:
            b = QPushButton()
            b.setObjectName("choice")
            b.setCheckable(True)
            b.setChecked(layout.id == current)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(96)
            b.setToolTip(layout.about)
            inside = QVBoxLayout(b)
            inside.setContentsMargins(14, 8, 14, 8)
            for text, name in ((layout.label, "h3"), (layout.about, "muted")):
                label = lbl(text, name, wrap=True)
                label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                if name == "muted":
                    label.setStyleSheet("font-size: 11px;")
                inside.addWidget(label)
            b.clicked.connect(lambda _, i=layout.id: self.store.set_layout_id(i))
            grid.add(b)
        v.addWidget(grid)
        self.check(v, "show_news", "Show news on the Explore page (from the Arch Linux and project release feeds)" if not bk.WINDOWS
                   else "Show news on the Explore page (from the project release feeds)")

    # ---- themes
    def _appearance(self):
        v = self.panel("Themes", "Pick a theme; it applies right away. The first group has its own artwork, shapes and fonts. "
                       "They are unofficial and only inspired by what they are named after.")
        worlds = SwatchFlow()
        worlds.MIN_W = WorldSwatch.W
        for t in filter(skins.get, themes_extra.WORLDS):      # a newer engine may know worlds this store cannot draw
            sw = WorldSwatch(t)
            sw.clicked.connect(lambda _, t=t: self.store.set_theme(t["id"]))
            worlds.add(sw)
        v.addWidget(worlds)
        v.addSpacing(10)
        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedHeight(1)
        v.addWidget(rule)
        v.addWidget(lbl("COLOUR THEMES  ·  “Midnight” lets the desktop shine through", "step"))
        flow = SwatchFlow()
        current = self.store.cfg.get("theme", themes.DEFAULT_THEME)
        for t in all_themes(self.store.cfg):
            if t in themes_extra.WORLDS:
                continue                             # shown above the line
            if t["id"] == "gruvbox" and current != "gruvbox":
                continue                             # superseded by Gruvbox Dark; kept for those who use it
            sw = Swatch(t)
            sw.setToolTip(t.get("source", "") or "Your theme")
            sw.clicked.connect(lambda _, t=t: self.store.set_theme(t["id"]))
            flow.add(sw)
        v.addWidget(flow)
        widgets = [self.button("Import theme…", self.import_theme), self.button("Export this theme…", self.export_theme),
                   self.button("Build from a wallpaper…", self.store.theme_from_wallpaper)]
        if current.startswith("user-"):
            widgets.append(self.button("Delete this imported theme", self.delete_theme, "danger"))
        self.line(v, *widgets)

        v.addSpacing(6)
        v.addWidget(lbl("Roundness of corners", "h3"))
        self.radius, self.radius_text = self.slider(-1, prefs.MAX_RADIUS, prefs.get(self.store.cfg, "radius"),
                                                    lambda n: "as the theme says" if n < 0 else "square" if n == 0 else f"{n} px", "radius")
        self.line(v, self.radius, self.radius_text)
        self.check(v, "style_icons", "Style app and navigation icons to match the theme",
                   self.store.set_icon_styling)
        v.addWidget(lbl("Window opacity", "h3"))
        value = prefs.get(self.store.cfg, "opacity")
        self.opacity, self.opacity_text = self.slider(35, 100, value or 35,
                                                      lambda n: "as the theme says" if n < 40 else f"{n}%", "opacity",
                                                      stored=lambda n: 0 if n < 40 else n)
        self.line(v, self.opacity, self.opacity_text)
        if not bk.WINDOWS:
            v.addWidget(lbl("Transparency needs a compositor, such as the one in Hyprland or Plasma.", "muted"))

    def slider(self, low, high, value, describe, key, stored=lambda n: n):
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(low, high)
        s.setValue(value)
        s.setFixedWidth(320)
        text = lbl(describe(value), "dim")
        timer = QTimer(s)
        timer.setSingleShot(True)
        timer.setInterval(120)                       # restyling the whole window on every pixel would stutter

        def commit():
            self.set_flag(key, stored(s.value()))
            self.store.apply_look()
        timer.timeout.connect(commit)
        s.valueChanged.connect(lambda n: (text.setText(describe(n)), timer.start()))
        return s, text

    def import_theme(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import a theme", os.path.expanduser("~"), "Theme files (*.json)")
        if path:
            self.attempt(lambda: self.add_theme_file(path))

    def add_theme_file(self, path):
        theme = prefs.import_theme(path)
        prefs.add_theme(self.store.cfg, theme)
        self.store.set_theme(theme["id"])

    def export_theme(self):
        theme = theme_by_id(self.store.cfg.get("theme", themes.DEFAULT_THEME), self.store.cfg)
        suggested = os.path.join(os.path.expanduser("~"), prefs.slug(theme["label"]) + ".sunshine-theme.json")
        path, _ = QFileDialog.getSaveFileName(self, "Export this theme", suggested, "Theme files (*.json)")
        if path:
            self.attempt(lambda: (prefs.export_theme(theme, path), self.say("Theme saved to " + path)))

    def delete_theme(self):
        prefs.delete_theme(self.store.cfg, self.store.cfg.get("theme", ""))
        self.store.set_theme(themes.DEFAULT_THEME)

    # ---- sources
    def _sources(self):
        v = self.panel("Sources and their order", "When a program is offered by several sources, the one higher in this list is picked. "
                       "Untick a source to leave it out of search results.")
        from uni import sources_setup
        order = list(self.store.order)
        installable = [s for s in sources_setup.toggles() if s not in order]
        order.extend(installable)
        on = self.store._src_on
        for position, source in enumerate(order):
            box = QCheckBox(f"{position + 1}.  {source_name(source)}")
            box.setChecked(source in on)
            missing = source in installable
            box.setEnabled(not missing)
            if not missing:
                box.toggled.connect(lambda ticked, s=source: self.include(s, ticked))
            box.setMinimumWidth(220)
            up, down = self.button("▲", lambda s=source: self.move(s, -1), "round"), self.button("▼", lambda s=source: self.move(s, 1), "round")
            up.setEnabled(not missing and position > 0)
            down.setEnabled(not missing and position < len(self.store.order) - 1)
            row = [box, up, down]
            if missing:
                setup = sources_setup.recipe(source)
                install = self.button("Install", lambda s=source: self.setup_manager(s), "primary")
                install.setEnabled(not setup.manual and bool(setup.steps))
                if setup.manual:
                    install.setToolTip("No supported installer is available on this system.")
                row.append(install)
            self.line(v, *row)
        if bk.WINDOWS:
            self.check(v, "msstore_search", "Search the Microsoft Store as you type (live; needs a connection)")
        self.line(v, self.button("Default order", self.default_order))
        if bk.WINDOWS:
            self._managers()

    # ---- Windows package managers: whether each works, and setting it up from here
    WIN_MANAGERS = (("winget", "Windows programs"), ("msstore", "Microsoft Store apps, reached through winget"),
                    ("flatpak", "Linux apps from Flathub, run in WSL"))

    def _managers(self):
        v = self.panel("Package managers", "What each source needs on this computer. Set up installs or repairs it; "
                       "what it runs is shown in the terminal, and Windows asks before anything runs as administrator.")
        self._mgr = {}
        for source, about in self.WIN_MANAGERS:
            name = QLabel(f"<b>{source_name(source)}</b><br><span style='opacity:.7'>{about}</span>")
            name.setMinimumWidth(260)
            state = lbl("Checking…", "muted")
            state.setWordWrap(True)
            go = self.button("Set up", lambda s=source: self.setup_manager(s))
            go.setEnabled(False)
            self._mgr[source] = (state, go)
            self.line(v, name, state, go)
        self.line(v, self.button("Check again", self.check_managers))
        self.check_managers()

    @staticmethod
    def manager_status() -> dict:
        """Runs in a worker: asking winget and WSL takes seconds."""
        from uni import sources_setup
        out = {}
        for source, _ in Settings.WIN_MANAGERS:
            if source == "msstore" and msstore is not None:
                status = msstore.detect_msstore(fresh=True)      # why it does not work, and what fixes it
                out[source] = (status.ok, status.reason + ("" if status.ok else ". " + status.fix))
            elif source == "msstore":
                problem = sources_setup.msstore_problem()
                out[source] = (not problem, {"": "Works", "no-winget": "Needs winget",
                                             "pinning": "This network blocks it (error 0x8a15005e, certificate check). Set up allows it."
                                             }.get(problem, f"Does not answer: {problem}"))
            elif source == "flatpak":
                ok = sources_setup.installed("flatpak")
                out[source] = (ok, "Works, in WSL" if ok else "Not set up (needs WSL with Ubuntu; the setup installs it)")
            else:
                ok = sources_setup.installed(source)
                out[source] = (ok, "Works" if ok else "Not installed")
        return out

    def check_managers(self):
        for state, go in self._mgr.values():
            state.setText("Checking…")
            go.setEnabled(False)

        def done(found):
            try:
                for source, (state, go) in self._mgr.items():
                    ok, text = found.get(source, (False, "Could not be checked")) if isinstance(found, dict) else (False, str(found))
                    state.setText(("✔ " if ok else "✖ ") + text)
                    go.setText("Repair" if ok else "Set up")
                    go.setEnabled(True)
            except RuntimeError:          # the settings were closed meanwhile
                pass
        spawn(self.manager_status, on_done=done)

    def setup_manager(self, source):
        store = self.store
        if store.term.busy or store.chain is not None:
            store.toast("Another task is running in the terminal. Wait for it or press Stop there.")
            return
        store.term_btn.setChecked(True)

        def done(code):
            bk._cache.pop("wslfp", None)                      # Flatpak in WSL is looked for again
            if code == 0:
                from uni import config as uniconfig, configfile
                # Installation makes the manager available; adding a newly discovered
                # source must not silently enable it.
                try:
                    configfile.set_source(source, enabled=False)
                except (uniconfig.ConfigError, OSError, ValueError):
                    pass
                bk.refresh_sources(store.cfg)
                store.order = bk.source_order(store.cfg)
                store._src_on.discard(source)
                self.set_flag("sources", [s for s in bk.SOURCES if s in store._src_on])
                self.save_order(store.order)
                store.toast(f"{source_name(source)} is set up.")
            else:
                store.toast(f"Setting up {source_name(source)} did not finish. The terminal says why.")
            try:
                self.check_managers()
            except (RuntimeError, AttributeError):
                pass
        store.term.run([actions.python(), "-m", "uni", "enable", source, "--yes"], f"Setting up {source_name(source)}", on_finished=done)

    def include(self, source, ticked):
        self.store._src_on = (self.store._src_on | {source}) if ticked else (self.store._src_on - {source})
        self.set_flag("sources", [s for s in bk.SOURCES if s in self.store._src_on])
        self.write_uni_sources()

    def move(self, source, step):
        order = list(self.store.order)
        at = order.index(source)
        to = max(0, min(len(order) - 1, at + step))
        order[at], order[to] = order[to], order[at]
        self.save_order(order)

    def save_order(self, order):
        self.set_flag("hierarchy", order)
        self.store.order = tuple(order)
        self.write_uni_sources()
        self.store.rebuild_settings()

    def default_order(self):
        self.save_order(list(prefs.ALL_SOURCES))

    def write_uni_sources(self):
        """Keep UNI's source priorities and enabled flags in step with the GUI."""
        from uni import config as uniconfig, configfile
        native = "winget" if bk.WINDOWS else NATIVE
        try:
            uniconfig.ensure_user_config()
            for position, source in enumerate(self.store.order, 1):
                if source == "wine":
                    continue
                name = "native" if source == native and not bk.WINDOWS else source
                configfile.set_source(name, enabled=source in self.store._src_on, priority=position)
        except (uniconfig.ConfigError, OSError, ValueError) as exc:
            QMessageBox.warning(self, "Sunshine Store", f"Could not update the uni settings: {exc}")
            return

    # ---- profiles
    def folder(self):
        return prefs.profiles_dir(bk.CONFIG_PATH)

    def _profiles(self):
        v = self.panel("Profiles", "A profile holds your settings, your imported themes and the list of your apps. Save one before "
                       "reinstalling, or export it to set up another computer. Loading a profile never installs anything by itself: "
                       "missing apps are offered for the queue.")
        self.profile_name = QLineEdit()
        self.profile_name.setObjectName("search")
        self.profile_name.setPlaceholderText("Name of a new profile, for example “Laptop”")
        self.profile_name.setFixedWidth(420)
        self.line(v, self.profile_name, self.button("Create from this computer", self.create_profile, "primary"))
        self.line(v, self.button("Import a profile…", self.import_profile),
                  self.button("Export my apps as an install script…", self.export_script))
        saved = prefs.list_profiles(self.folder())
        if not saved:
            v.addWidget(lbl("No profiles yet.", "muted"))
        for path, profile in saved:
            text = lbl(f"{profile['name']}", "h3")
            info = lbl(f"{len(profile['apps'])} apps  ·  {len(profile['themes'])} own themes  ·  from {profile['system'].title()}", "muted")
            row = self.line(v, text, info)
            for label, action, kind in (("Load", self.load_profile, "pill"), ("Update", self.update_profile, "pill"),
                                        ("Export…", self.export_profile, "pill"), ("Delete", self.delete_profile, "danger")):
                row.addWidget(self.button(label, lambda a=action, p=path: a(p), kind))

    def create_profile(self):
        self.capture(self.profile_name.text())

    def capture(self, name, done=None):
        """Read the installed apps in the background (it takes a few seconds), then save."""
        if not prefs.clean_text(name):
            self.say("Give the profile a name first.")
            return
        cfg = dict(self.store.cfg)
        store = self.store
        store.toast("Reading your installed apps…")

        def finish(pkgs):
            if isinstance(pkgs, Exception):
                store.toast(f"Could not read the installed apps: {pkgs}")
                return
            apps = [{"source": p.source, "ref": p.app_id if p.source in ("flatpak", "appimage") else p.name, "label": p.label}
                    for p in pkgs]
            try:
                profile = prefs.make_profile(name, cfg, apps)
                prefs.save_profile(profile, prefs.profiles_dir(bk.CONFIG_PATH))
            except prefs.PrefsError as exc:
                store.toast(str(exc))
                return
            store.toast(f"Saved the profile “{profile['name']}” with {len(profile['apps'])} apps.")
            store.rebuild_settings()
            if done:
                done(profile)
        spawn(bk.list_installed, True, on_done=finish)

    def export_script(self):
        name = "my-apps.ps1" if bk.WINDOWS else "my-apps.sh"
        target, _ = QFileDialog.getSaveFileName(self, "Export an install script", os.path.join(os.path.expanduser("~"), name))
        if not target:
            return
        store = self.store
        store.toast("Reading your installed apps…")

        def done(pkgs):
            if isinstance(pkgs, Exception):
                store.toast(f"Could not read the installed apps: {pkgs}")
                return
            apps = [{"source": p.source, "ref": p.app_id if p.source in ("flatpak", "appimage") else p.name, "label": p.label}
                    for p in pkgs]
            try:
                with open(target, "w", encoding="utf-8", newline="\n") as f:
                    f.write(prefs.install_script(apps))
                store.toast("Script saved to " + target)
            except OSError as exc:
                store.toast(f"Could not save the script: {exc}")
        spawn(bk.list_installed, True, on_done=done)

    def update_profile(self, path):
        self.attempt(lambda: self.capture(prefs.import_profile(path)["name"]))

    def export_profile(self, path):
        def work():
            profile = prefs.import_profile(path)
            suggested = os.path.join(os.path.expanduser("~"), prefs.slug(profile["name"]) + ".sunshine-profile.json")
            target, _ = QFileDialog.getSaveFileName(self, "Export the profile", suggested, "Profiles (*.json)")
            if target:
                prefs.export_profile(profile, target)
                self.say("Profile saved to " + target)
        self.attempt(work)

    def import_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import a profile", os.path.expanduser("~"), "Profiles (*.json)")
        if path:
            self.attempt(lambda: self.keep_profile(path))

    def keep_profile(self, path):
        profile = prefs.import_profile(path)
        taken = {p["name"].lower() for _, p in prefs.list_profiles(self.folder())}
        base, n = profile["name"], 2
        while profile["name"].lower() in taken:
            profile["name"], n = f"{base} ({n})", n + 1
        prefs.save_profile(profile, self.folder())
        note = f" {profile['skipped']} damaged app entries were left out." if profile["skipped"] else ""
        self.say(f"Imported “{profile['name']}”. Press Load to use it.{note}")
        self.store.rebuild_settings()

    def delete_profile(self, path):
        if QMessageBox.question(self, "Delete the profile", "Delete this saved profile? Your apps are not touched.") == QMessageBox.StandardButton.Yes:
            try:
                os.remove(path)
            except OSError as exc:
                self.say(str(exc))
            self.store.rebuild_settings()

    def load_profile(self, path):
        def work():
            profile = prefs.import_profile(path)
            if QMessageBox.question(self, "Load the profile",
                                    f"Replace your current settings with “{profile['name']}”?") != QMessageBox.StandardButton.Yes:
                return
            store = self.store
            prefs.apply_profile(store.cfg, profile)
            store.apply_settings()
            store.toast("Settings loaded. Checking which apps are missing…")

            def compare(pkgs):
                if isinstance(pkgs, Exception):
                    store.toast(f"Could not read the installed apps: {pkgs}")
                    return
                installed = {(p.source, p.app_id if p.source in ("flatpak", "appimage") else p.name) for p in pkgs}
                # The same package counts as installed whether it came from the repositories or the AUR.
                installed |= {(other, ref) for source, ref in installed for other in ("pacman", "aur") if source in ("pacman", "aur")}
                missing, foreign = prefs.missing_apps(profile, installed)
                store.offer_apps(profile["name"], missing, len(foreign))
            spawn(bk.list_installed, False, on_done=compare)
        self.attempt(work)

    # ---- behaviour
    def _behaviour(self):
        v = self.panel("Behaviour")
        pages = [("home", "Explore"), ("installed", "Installed"), ("updates", "Updates"), ("addons", "Add-ons"), ("queue", "Queue")]
        combo = QComboBox()
        for key, label in pages:
            combo.addItem(label, key)
        combo.setCurrentIndex([k for k, _ in pages].index(prefs.get(self.store.cfg, "start_page")))
        combo.currentIndexChanged.connect(lambda i: self.set_flag("start_page", combo.itemData(i)))
        self.line(v, lbl("Open the store on", "dim"), combo)
        self.check(v, "check_updates", "Look for updates (at start; once a day outside Arch)")
        self.check(v, "auto_terminal", "Open the terminal automatically when something installs")
        height = QSpinBox()
        height.setRange(150, 2000)
        height.setSingleStep(20)
        height.setSuffix(" px")
        height.setValue(prefs.get(self.store.cfg, "term_height"))
        height.valueChanged.connect(lambda n: self.set_flag("term_height", n))
        self.line(v, lbl("Terminal height", "dim"), height)
        self.check(v, "fetch_icons", "Find missing icons (may download small packages, up to 30 MB each)",
                   lambda on: (setattr(icon_service(), "download", on), icon_service().known.clear()))
        self.line(v, self.button("Change interests…", self.store.show_onboarding))

    # ---- catalogue
    def _catalogue(self):
        v = self.panel("Fast search catalog", "The store keeps a local copy of the app lists so searches are instant."
                       + ("" if bk.WINDOWS else " A small background service keeps it fresh: every 5 hours of active use, or every 36 hours "
                          "in total, whichever comes first."))
        self.svc = QCheckBox("Keep the catalog fresh in the background")
        self.svc.setChecked(bk.service_enabled())
        self.svc.toggled.connect(self.toggle_service)
        v.addWidget(self.svc)
        self.svc.setVisible(not bk.WINDOWS)            # the background service is a systemd timer
        self.summary = lbl(bk.catalog_summary(), "muted")
        v.addWidget(self.summary)
        self.srcs = lbl("", "muted", wrap=True)
        v.addWidget(self.srcs)
        self.refresh_btn = self.button("Refresh now", self.store.refresh_catalog)
        self.refresh_msg = lbl("", "muted")
        self.line(v, self.refresh_btn, self.refresh_msg)

    def _password(self):
        v = self.panel("Password", "Your password is never stored. With this on, the system's own authorisation service remembers that "
                       "you approved the store for a few minutes. AUR builds may still ask again, because the AUR helper asks on its own.")
        box = self.check(v, "remember_auth", "Keep my authorisation for a few minutes")
        if not actions.helper_ready():
            box.setEnabled(False)
            box.setToolTip("Available when the store is installed as a package.")

    def _command_line(self):
        """Switches of the uni engine that live in its own config file."""
        from uni import config as uniconfig, configfile
        v = self.panel("Command line (uni / sunstore)", f"Saved in {uniconfig.default_config_path()}. Everything else there is in "
                       "the menu:  sunstore options")
        try:
            current = uniconfig.load()
        except uniconfig.ConfigError as exc:
            v.addWidget(lbl(str(exc), "muted", wrap=True))
            return
        switches = [("safety", "snapper", "Snapshot around changes (needs snapper)"), ("resolver", "repology", "Look up package names on repology.org"),
                    ("syntax", "notice", "Explain translated commands"), ("general", "log", "Keep an activity log")]
        for section, key, label in switches[1:] if bk.WINDOWS else switches:
            box = QCheckBox(label)
            box.setChecked(current[section][key])

            def changed(on, section=section, key=key):
                try:
                    uniconfig.ensure_user_config()
                    configfile.set_value(section, key, on)
                except (OSError, ValueError) as exc:
                    self.say(f"Could not save: {exc}")
            box.toggled.connect(changed)
            v.addWidget(box)

    # ---- everything, as text
    def _advanced(self):
        v = self.panel("All settings", "Every setting of the store as text. Edit and press Apply; values that are not valid are refused "
                       "and named. Reset puts everything back to the defaults and keeps your queue, themes and profiles.")
        self.raw = QPlainTextEdit()
        self.raw.setFixedHeight(280)
        self.raw.setPlainText(self.settings_text())
        v.addWidget(self.raw)
        self.line(v, self.button("Apply", self.apply_raw, "primary"), self.button("Reload", lambda: self.raw.setPlainText(self.settings_text())),
                  self.button("Reset all settings", self.reset_all, "danger"))

    def settings_text(self):
        values = {key: prefs.get(self.store.cfg, key) for key in prefs.SETTINGS if key not in FILE_ONLY}
        values["hierarchy"] = list(self.store.order)
        values["theme"] = self.store.cfg.get("theme", themes.DEFAULT_THEME)
        return json.dumps(values, indent=2)

    def apply_raw(self):
        try:
            data = json.loads(self.raw.toPlainText())
            if not isinstance(data, dict):
                raise ValueError("the text must be one { … } object")
        except ValueError as exc:
            QMessageBox.warning(self, "Sunshine Store", f"That is not valid: {exc}")
            return
        good = {k: v for k, v in prefs.clean_settings(data).items() if k not in FILE_ONLY}
        bad = sorted(set(data) - set(good))
        if bad:
            QMessageBox.warning(self, "Sunshine Store", "Nothing was changed. These are unknown or have a value that is not allowed:\n"
                                + ", ".join(bad))
            return
        self.store.cfg.update(good)
        self.store.apply_settings()
        self.say("Settings applied.")

    def reset_all(self):
        if QMessageBox.question(self, "Reset settings", "Put every setting back to its default?") == QMessageBox.StandardButton.Yes:
            kept = {k: self.store.cfg[k] for k in FILE_ONLY if k in self.store.cfg}
            prefs.reset(self.store.cfg)
            self.store.cfg.update(kept)
            self.store.apply_settings()
            self.say("Settings are back to their defaults.")

    def toggle_service(self, on):
        if not bk.set_service(on):
            self.svc.blockSignals(True)
            self.svc.setChecked(not on)
            self.svc.blockSignals(False)
            self.store.toast("Could not change the background service here (is the store installed system-wide?).")
        else:
            self.store.toast("Background catalog updates " + ("enabled." if on else "disabled."))

    def refresh_summary(self):
        self.summary.setText(bk.catalog_summary())
        col = {"available": GREEN, "stale": GOLD_B, "unavailable": MUTED}
        self.srcs.setText("<br>".join(f"<span style='color:{col.get(st, MUTED)}'>●</span> {txt}" for st, txt in bk.source_lines()))


# ---------------------------------------------------------------------------------------------- main window
# Mice report their thumb buttons as one of two pairs. Linux's BTN_SIDE/BTN_EXTRA arrive as Back/Forward;
# BTN_BACK/BTN_FORWARD arrive in Qt as the extra button 4 and the task button.
BACK_BUTTONS = (Qt.MouseButton.BackButton, Qt.MouseButton.ExtraButton4)
FORWARD_BUTTONS = (Qt.MouseButton.ForwardButton, Qt.MouseButton.TaskButton)


class PermissionBar(QFrame):
    """Some files cannot be read. "Details" says which, whose they are and what would open them."""

    def __init__(self):
        super().__init__()
        self.report = ""
        self.setObjectName("boxed")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 8, 10, 8)
        row.setSpacing(10)
        self.text = lbl("", "h3")
        self.text.setWordWrap(True)
        row.addWidget(self.text, 1)
        self.details = QPushButton("Details")
        self.details.setObjectName("primary")
        self.details.clicked.connect(lambda: self.box().exec())
        self.close_button = QPushButton("✕")
        self.close_button.setObjectName("round")
        self.close_button.setToolTip("Ignore for now")
        self.close_button.setAccessibleName("Ignore for now")
        self.close_button.clicked.connect(self.hide)
        for b in (self.details, self.close_button):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(b)
        self.hide()

    def tell(self, findings):
        if not findings:
            return
        self.report = perms.report(findings)
        names = ", ".join(os.path.basename(f.path) for f in findings[:3]) + (", …" if len(findings) > 3 else "")
        self.text.setText(f"Cannot read {names} (permissions)")
        self.show()

    def box(self) -> QMessageBox:
        box = QMessageBox(QMessageBox.Icon.Warning, "Sunshine Store", self.report, QMessageBox.StandardButton.Ok, self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        # a dialog would otherwise keep the system's background under the theme's text; wide, so paths stay whole
        box.setStyleSheet(f"QMessageBox {{ background: {VOID}; }} QLabel {{ color: {PARCH}; }} QLabel#qt_msgbox_label {{ min-width: 560px; }}")
        return box


def unreadable_files() -> list:
    """The store's and UNI's own, and the Qt plugins this window may load."""
    roots = [QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath), *os.environ.get("QT_PLUGIN_PATH", "").split(os.pathsep)]
    return engine.UNREADABLE + perms.qt_plugins(roots)


class Store(QWidget):
    def __init__(self):
        super().__init__()
        layouts_ui.init(sys.modules[__name__])
        self.setWindowTitle("Sunshine Store")
        if not bk.WINDOWS:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(1240, 800)
        self.cfg = bk.load_config()
        set_icon_styling(prefs.get(self.cfg, "style_icons"))
        bk.refresh_sources(self.cfg)
        self.order = bk.source_order(self.cfg)
        self.procs, self._results, self._query = [], [], ""
        self.history, self._replaying, self._shown = nav.History(), False, {}
        self._src_on = set(prefs.get(self.cfg, "sources")) or set(bk.SOURCES)
        self._read_uni_sources()
        self._building = False
        self._gen, self._gen_seen_at, self._first_build, self._ticks = index.generation(), time.time(), False, 0
        self._rel_open: set = set()
        self._was_running = False
        self._home_data, self._news_busy = None, False

        self.chain = None                           # the steps being run, if any
        self.queue = [actions.Change(**c) for c in self.cfg.get("queue", []) if isinstance(c, dict)]
        icon_service().download = self.cfg.get("fetch_icons", True)

        shell = QHBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.side_box = QVBoxLayout(self.sidebar)
        self.brand = lbl("☀ Sunshine", "brand")
        shell.addWidget(self.sidebar)
        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        shell.addLayout(main, 1)
        header = QFrame()
        header.setObjectName("header")
        self.header_box = QHBoxLayout(header)
        self.header_box.setContentsMargins(14, 10, 14, 10)
        self.header_box.setSpacing(8)

        def round_button(text, tip, checkable=False):
            b = QPushButton(text)
            b.setObjectName("round")
            b.setToolTip(tip)
            b.setCheckable(checkable)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            return b

        self.back_btn = round_button("‹", "Back (Alt+Left)")
        self.back_btn.clicked.connect(self.go_back)
        self.back_btn.setEnabled(False)
        self.search_btn = round_button("⌕", "Search (Ctrl+F)", True)
        self.search_btn.setChecked(True)

        self.switcher = QFrame()
        self.switcher.setObjectName("switcher")
        self.switch_box = QHBoxLayout(self.switcher)
        self.switch_box.setContentsMargins(4, 4, 4, 4)
        self.switch_box.setSpacing(2)
        views = [("home", "⌂", "Explore"), ("installed", "✓", "Installed"), ("updates", "↑", "Updates"), ("addons", "+", "Add-ons"),
                 ("widgets", "⊞", "Widgets")]
        if not bk.WINDOWS:
            views.append(("windows", "▣", "Windows"))     # running Windows programs with Wine
        self.views, self.update_count, self.nav = views, 0, {}
        self._updates_known, self.gx_corner = False, None
        for key, _emoji, _label in views:
            b = QPushButton()
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, k=key: self.go(k))
            self.nav[key] = b

        self.queue_nav = QPushButton("Queue")
        self.queue_nav.setObjectName("queue")
        self.queue_nav.setCheckable(True)
        self.queue_nav.clicked.connect(lambda: self.go("queue"))
        self.update_btn = QPushButton("⟳  Update all")
        self.update_btn.setObjectName("update")
        self.update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_btn.setToolTip("Update everything in one go (runs in the terminal below)")
        self.update_btn.clicked.connect(self.full_update)
        self.nav["settings"] = round_button("⚙︎", "Settings", True)
        self.nav["settings"].clicked.connect(lambda: self.go("settings"))
        # A newer Sunshine Store: appears beside the settings button when one is found (see check_app_update).
        self.store_update = None
        self.store_update_btn = QPushButton()
        self.store_update_btn.setObjectName("get")
        self.store_update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.store_update_btn.clicked.connect(lambda: self.store_update and self.update_app(self.store_update))
        self.store_update_btn.hide()
        main.addWidget(header)
        self.dock = QFrame()
        self.dock.setObjectName("dock")
        self.dock_box = QHBoxLayout(self.dock)
        self.dock_box.setContentsMargins(10, 6, 10, 8)

        self.search_bar = QWidget()
        sb = QHBoxLayout(self.search_bar)
        sb.setContentsMargins(24, 10, 24, 2)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Search apps, games and tools in every source…")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(720)
        self.search.textChanged.connect(self.on_text)
        self.search.returnPressed.connect(self.do_search)
        sb.addStretch(1)
        sb.addWidget(self.search, 10)
        sb.addStretch(1)
        main.addWidget(self.search_bar)
        self.search_btn.toggled.connect(self.show_search)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.focus_search)
        QShortcut(QKeySequence("Alt+Left"), self, activated=self.go_back)
        QShortcut(QKeySequence("Alt+Right"), self, activated=self.go_forward)
        QShortcut(QKeySequence(Qt.Key.Key_Back), self, activated=self.go_back)
        QShortcut(QKeySequence(Qt.Key.Key_Forward), self, activated=self.go_forward)
        QApplication.instance().installEventFilter(self)             # the mouse's side buttons, wherever the pointer is

        self.pillbar = QHBoxLayout()
        self.pillbar.setContentsMargins(32, 6, 32, 4)
        self.pill_w = QWidget()
        self.pill_w.setLayout(self.pillbar)
        self.pill_w.hide()
        main.addWidget(self.pill_w)
        self.status = lbl("", "muted", align=Qt.AlignmentFlag.AlignCenter)
        main.addWidget(self.status)
        self.permission_bar = PermissionBar()
        holder = QHBoxLayout()
        holder.setContentsMargins(24, 0, 24, 0)
        holder.addWidget(self.permission_bar)
        main.addLayout(holder)

        self.stack = QStackedWidget()
        self.onboarding = Onboarding()
        self.onboarding.done.connect(self.finish_onboarding)
        # Scrollable: a stack is as tall as its tallest page demands, which would squeeze the terminal shut.
        self.welcome = QScrollArea()
        self.welcome.setWidgetResizable(True)
        self.welcome.setWidget(self.onboarding)
        self.home = Page()
        self.results = Page()
        self.installed_page = Page()
        self.updates_page = Page()
        self.queue_page = Page()
        self.category_page = Page()
        self.windows_page = WindowsPage(self)
        self.addons_page = AddonsPage(self)
        self.widgets_page = WidgetsPage(self)
        self.addon_detail = AddonDetail(self)
        self.settings = Settings(self)
        self.detail = Detail(self)
        self.detail.back.connect(self.go_back)
        for w in (self.welcome, self.home, self.results, self.installed_page, self.windows_page, self.updates_page, self.queue_page,
                  self.category_page, self.addons_page, self.widgets_page, self.addon_detail, self.settings, self.detail):
            self.stack.addWidget(w)
        self.stack.currentChanged.connect(self.page_changed)
        self.split = QSplitter(Qt.Orientation.Vertical)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(7)
        self.split.addWidget(self.stack)
        self.term = TerminalPanel()
        layouts_ui.ALL_NEWS = self.open_news
        self.term.conflict.connect(self.ask_conflict)
        self.split.addWidget(self.term)
        self.term.hide()
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 0)
        self.split.splitterMoved.connect(self._term_moved)
        main.addWidget(self.split, 1)
        bar = QHBoxLayout()
        bar.setContentsMargins(32, 4, 32, 8)
        self.term_btn = QPushButton("⌨  Terminal")
        self.term_btn.setObjectName("pill")
        self.term_btn.setCheckable(True)
        self.term_btn.setToolTip("Show or hide the terminal (Ctrl+`)")
        self.term_btn.toggled.connect(self.set_terminal)
        bar.addStretch(1)
        bar.addWidget(self.term_btn)
        self.legend = lbl("", "muted")
        self.legend.setObjectName("legend")
        self.fill_legend()
        bar.insertWidget(0, self.legend)
        main.addLayout(bar)
        main.addWidget(self.dock)
        QShortcut(QKeySequence("Ctrl+`"), self, activated=lambda: self.term_btn.toggle())
        self.arrange()
        for number, (key, _emoji, _label) in enumerate(self.views, 1):
            QShortcut(QKeySequence(f"Ctrl+{number}"), self, activated=lambda k=key: self.go(k))
        QShortcut(QKeySequence("Ctrl+,"), self, activated=lambda: self.go("settings"))
        QShortcut(QKeySequence("Ctrl+R"), self, activated=self.surprise)
        QShortcut(QKeySequence("F1"), self, activated=self.show_shortcuts)
        self.sync_queue_button()

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.timeout.connect(self.do_search)
        self.show_all = False

        # The catalogue is on disk: show it at once and refresh in the background (never the other way round).
        if not index.exists():
            self.refresh_catalog(first=True)
        elif (index.due() and not bk.service_enabled()) or index.maintenance_pending():
            QTimer.singleShot(4000, lambda: self.refresh_catalog(quiet=True))
        self._watch = QTimer(self)                  # notices generations published by this app or by the background service
        self._watch.setInterval(3000)
        self._watch.timeout.connect(self.check_catalogue)
        self._watch.start()
        from uni import config as uniconfig
        self._uni_config_path = uniconfig.default_config_path()
        self._uni_config_mtime = self._uni_config_path.stat().st_mtime_ns if self._uni_config_path.exists() else None
        self._uni_watch = QTimer(self)
        self._uni_watch.setInterval(1500)
        self._uni_watch.timeout.connect(self.check_uni_preferences)
        self._uni_watch.start()
        self._glitch = QTimer(self)                 # animate the hovered frame for the selected world
        self._glitch.setInterval(80)
        self._glitch.timeout.connect(self.glitch_tick)
        self._hover_icon_button = None
        self._glitch.start()
        if prefs.get(self.cfg, "check_updates"):
            QTimer.singleShot(7000, self.refresh_update_count)
            QTimer.singleShot(0, self.check_app_update)
        if not self.cfg.get("onboarded"):
            self.show_onboarding()
        else:
            self.go(prefs.get(self.cfg, "start_page"))

    # ---- painting
    def paintEvent(self, e):
        p = QPainter(self)
        # On Linux only the backdrop is see-through, so text and cards stay crisp. Windows can only
        # fade a whole window (see apply_look).
        alpha = 255 if bk.WINDOWS else int(255 * WINDOW_ALPHA)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(self.rect(), qcolor(VOID, alpha))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if SKIN_THEME:
            p.drawPixmap(0, 0, skins.backdrop_pixmap(SKIN_THEME, self.width(), self.height()))
            return
        w, h = self.width(), self.height()
        g = QRadialGradient(w * 0.15, -h * 0.05, max(w, h) * 0.7)
        glow = BURGUNDY if IS_DARK else mix(VOID, GOLD, 0.15)
        g.setColorAt(0, qcolor(glow, 90 if IS_DARK else 70))
        g.setColorAt(1, qcolor(glow, 0))
        p.fillRect(self.rect(), g)
        g2 = QRadialGradient(w, h * 0.2, max(w, h) * 0.5)
        g2.setColorAt(0, qcolor(GOLD, 26))
        g2.setColorAt(1, qcolor(GOLD, 0))
        p.fillRect(self.rect(), g2)

    # ---- helpers
    def check_uni_preferences(self):
        try:
            mtime = self._uni_config_path.stat().st_mtime_ns
        except OSError:
            mtime = None
        if mtime == self._uni_config_mtime:
            return
        self._uni_config_mtime = mtime
        previous = (tuple(self.order), frozenset(self._src_on))
        self._read_uni_sources()
        if previous != (tuple(self.order), frozenset(self._src_on)) and self.stack.currentWidget() is self.settings:
            self.rebuild_settings()

    def _read_uni_sources(self):
        """Use UNI's config as the shared source preference when the GUI starts."""
        from uni import config as uniconfig, configfile
        path = uniconfig.default_config_path()
        native = "winget" if bk.WINDOWS else NATIVE
        if not path.exists():
            # First launch: seed UNI from the existing Store preference so upgrading
            # does not reset a user's order or enabled sources.
            try:
                uniconfig.ensure_user_config()
                for position, source in enumerate(self.order, 1):
                    if source != "wine":
                        name = "native" if source == native and not bk.WINDOWS else source
                        configfile.set_source(name, enabled=source in self._src_on, priority=position)
            except (uniconfig.ConfigError, OSError, ValueError):
                return
        try:
            shared = uniconfig.load()["sources"]
        except uniconfig.ConfigError:
            return
        def uni_name(source):
            return "native" if source == native and not bk.WINDOWS else source
        current = list(bk.source_order(self.cfg))
        priorities = {source: shared.get(uni_name(source), {}).get("priority", 999) for source in current}
        current.sort(key=lambda source: priorities[source])
        hierarchy = current
        enabled = {source for source in bk.SOURCES
                   if shared.get(uni_name(source), {}).get("enabled", False)}
        enabled.update(source for source in prefs.get(self.cfg, "sources") if source == "wine")
        sources = [source for source in bk.SOURCES if source in enabled]
        if self.cfg.get("hierarchy") != hierarchy or self.cfg.get("sources") != sources:
            self.cfg["hierarchy"] = hierarchy
            self.cfg["sources"] = sources
            bk.save_config(self.cfg)
        self.order = bk.source_order(self.cfg)
        self._src_on = enabled

    def set_terminal(self, on):
        if on:
            self.term.show()
            total = max(self.split.height(), 600)
            h = max(150, min(int(self.cfg.get("term_height", 300)), total - 220))
            self.split.setSizes([total - h - 7, h])
            self.term.input.setFocus()
        else:
            self._term_moved()
            self.term.hide()
            bk.save_config(self.cfg)

    def _term_moved(self, *_):
        if self.term.isVisible() and len(self.split.sizes()) > 1 and self.split.sizes()[1] > 0:
            self.cfg["term_height"] = self.split.sizes()[1]

    def closeEvent(self, e):
        self._term_moved()
        bk.save_config(self.cfg)
        super().closeEvent(e)

    def arrange(self):
        """Put navigation where the layout wants it. The widgets are the same ones; only their home changes."""
        where = LAYOUT.nav
        for box in (self.header_box, self.side_box, self.dock_box, self.switch_box):
            while box.count():
                item = box.takeAt(0)
                inner = item.layout()
                if inner is not None:
                    while inner.count():
                        inner.takeAt(0)
        for key, _emoji, _label in self.views:
            self.nav[key].setObjectName({"top": "view", "side": "side", "rail": "rail", "bottom": "dockitem"}[where])
            self.switch_box.addWidget(self.nav[key])
        self.switcher.setObjectName("switcher" if where == "top" else "plain")
        self.switch_box.setDirection(QHBoxLayout.Direction.TopToBottom if where in ("side", "rail") else QHBoxLayout.Direction.LeftToRight)

        left, right = QHBoxLayout(), QHBoxLayout()
        left.setSpacing(8)
        right.setSpacing(8)
        left.addWidget(self.back_btn)
        left.addWidget(self.search_btn)
        left.addStretch(1)
        right.addStretch(1)
        right.addWidget(self.queue_nav)
        right.addWidget(self.update_btn)
        right.addWidget(self.store_update_btn)
        self.nav["settings"].setObjectName("round")
        self.nav["settings"].setText("⚙")
        self.header_box.addLayout(left, 1)
        if where == "top":
            self.header_box.addWidget(self.switcher)
        if where in ("top", "bottom"):
            right.addWidget(self.nav["settings"])
        self.header_box.addLayout(right, 1)

        self.sidebar.setVisible(where in ("side", "rail"))
        self.dock.setVisible(where == "bottom")
        self.brand.setVisible(where == "side")
        if where in ("side", "rail"):
            self.sidebar.setFixedWidth(214 if where == "side" else 76)
            self.side_box.setContentsMargins(*((10, 12, 10, 12) if where == "side" else (12, 12, 12, 12)))
            self.side_box.addWidget(self.brand)
            self.side_box.addWidget(self.switcher, 0, Qt.AlignmentFlag.AlignTop)
            self.side_box.addStretch(1)
            if where == "rail":
                self.nav["settings"].setObjectName("rail")
            else:
                self.nav["settings"].setObjectName("side")
                self.nav["settings"].setText("⚙  Settings")
            self.side_box.addWidget(self.nav["settings"])
        elif where == "bottom":
            self.dock_box.addStretch(1)
            self.dock_box.addWidget(self.switcher)
            self.dock_box.addStretch(1)
        self.legend.setVisible(LAYOUT.legend)
        self.label_nav()
        for widget in [self.switcher, *self.nav.values()]:
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def label_nav(self):
        themed = bool(SKIN_THEME)
        mode = LAYOUT.nav
        for key, emoji, label in self.views:
            count = f"  {self.update_count}" if key == "updates" and self.update_count else ""
            if themed and mode in ("side", "rail", "bottom"):
                self.nav[key].setIcon(QIcon(skins.symbol_pixmap(emoji, 22, SKIN_THEME, STYLE_ICONS)))
                self.nav[key].setIconSize(QSize(22, 22))
                self.nav[key]._sunstore_base_icon_size = QSize(22, 22)
                text = {"top": label + count, "side": f"{label}{count}", "rail": "",
                        "bottom": f"{label}{count}"}[mode]
            else:
                self.nav[key].setIcon(QIcon())
                self.nav[key]._sunstore_base_icon_size = None
                text = {"top": label + count, "side": f"{emoji}   {label}{count}", "rail": emoji,
                        "bottom": f"{emoji}\n{label}{count}"}[mode]
            self.nav[key].setText(text.replace("&", "&&"))
            self.nav[key].setToolTip(label + count if mode == "rail" else "")
        if themed:
            self.search_btn.setIcon(QIcon(skins.symbol_pixmap("⌕", 20, SKIN_THEME, STYLE_ICONS)))
            self.search_btn.setText("")
            self.search_btn._sunstore_base_icon_size = QSize(20, 20)
            self.nav["settings"].setIcon(QIcon(skins.symbol_pixmap("⚙︎", 20, SKIN_THEME, STYLE_ICONS)))
            self.nav["settings"].setText("Settings" if mode == "side" else "")
            self.nav["settings"]._sunstore_base_icon_size = QSize(20, 20)
        else:
            self.search_btn.setIcon(QIcon())
            self.search_btn.setText("⌕")
            self.search_btn._sunstore_base_icon_size = None
            self.nav["settings"].setIcon(QIcon())
            self.nav["settings"].setText("⚙︎  Settings" if mode == "side" else "⚙︎")
            self.nav["settings"]._sunstore_base_icon_size = None

    def set_layout_id(self, layout_id):
        self.cfg["layout"] = layout_id
        bk.save_config(self.cfg)
        self.apply_settings()
        for page in (self.home, self.results, self.installed_page, self.category_page):
            page.clear()
        self.toast("Layout: " + LAYOUT.label)

    def surprise(self):
        """Open a random app from a random category."""
        pool = [c for c in categories.CATEGORIES if c.id not in ("fonts", "accessibility")]

        def done(res):
            if not isinstance(res, Exception) and res[1]:
                self.open_app(random.choice(res[1]))
        spawn(bk.category_apps, random.choice(pool).id, "", 40, on_done=done)

    def show_shortcuts(self):
        QMessageBox.information(self, "Keyboard shortcuts", "\n".join(
            [f"Ctrl+{n}    {label}" for n, (_k, _e, label) in enumerate(self.views, 1)] +
            ["Ctrl+F    Search", "Alt+Left    Back", "Ctrl+,    Settings", "Ctrl+R    Surprise me", "Ctrl+`    Terminal",
             "F1    This list"]))

    def fill_legend(self):
        c = FRAME
        dots = [("winget", "winget")] if bk.WINDOWS else [(s, "Wine" if s == "wine" else source_name(s)) for s in bk.SOURCES]
        self.legend.setText("&nbsp;&nbsp;&nbsp;".join(f"<span style='color:{source_color(k)}'>●</span> {name}" for k, name in dots)
                            + f"&nbsp;&nbsp;&nbsp;<span style='color:{GREEN}'>●</span> Installed")
        self.legend.setStyleSheet("font-size: 10px;")

    def page_changed(self, _=0):
        page = self.stack.currentWidget()
        self.back_btn.setEnabled(page in (self.detail, self.category_page, self.addon_detail))
        # An app page and the first-run page have the window to themselves.
        self.search_bar.setVisible(self.search_btn.isChecked() and page not in (self.detail, self.welcome, self.addons_page, self.widgets_page, self.addon_detail))
        self.pill_w.setVisible(page is self.results and self.pillbar.count() > 0)

    def show_search(self, on):
        self.search_bar.setVisible(on)
        if on:
            self.search.setFocus()
        else:
            self.search.clear()

    def focus_search(self):
        self.search_btn.setChecked(True)
        self.search_bar.show()
        self.search.setFocus()
        self.search.selectAll()

    def apply_look(self):
        """Colours, roundness and transparency from the settings, everywhere."""
        theme = theme_by_id(self.cfg.get("theme", themes.DEFAULT_THEME), self.cfg)
        apply_theme(theme)
        set_shape(self.cfg, theme)
        set_layout(self.cfg)
        set_icon_styling(prefs.get(self.cfg, "style_icons"))
        if bk.WINDOWS:
            self.setWindowOpacity(WINDOW_ALPHA)
        QApplication.instance().setStyleSheet(build_qss())
        if hasattr(self, "nav"):
            self.label_nav()
        for icon in self.findChildren(IconLabel):
            icon.refresh_icon()
        for tile in self.findChildren(CategoryTile):
            tile.refresh_icon()
        self.term.retheme()
        self.fill_legend()
        self.update()

    def set_icon_styling(self, enabled: bool):
        set_icon_styling(enabled)
        for icon in self.findChildren(IconLabel):
            icon.refresh_icon()
        for tile in self.findChildren(CategoryTile):
            tile.refresh_icon()
        self.label_nav()

    def apply_settings(self):
        """After settings changed in bulk (profile, reset, advanced editor)."""
        self.order = bk.source_order(self.cfg)
        self._src_on = set(prefs.get(self.cfg, "sources")) or set(bk.SOURCES)
        set_icon_styling(prefs.get(self.cfg, "style_icons"))
        icon_service().download = prefs.get(self.cfg, "fetch_icons")
        icon_service().known.clear()
        bk.save_config(self.cfg)
        self.apply_look()
        self.arrange()
        self.rebuild_settings()

    def rebuild_settings(self):
        """The settings page is rebuilt so every control shows the current value, at the same scroll position."""
        old = self.settings
        idx, was, at = self.stack.indexOf(old), self.stack.currentWidget() is old, old.verticalScrollBar().value()
        self.settings = Settings(self)
        self.stack.insertWidget(idx, self.settings)
        if was:
            self.stack.setCurrentWidget(self.settings)
            self.settings.refresh_summary()
            QTimer.singleShot(0, lambda: self.settings.verticalScrollBar().setValue(at))
        self._shown.pop(old, None)                      # history must not bring back the deleted page
        self.stack.removeWidget(old)
        old.deleteLater()

    def set_theme(self, tid, custom=None):
        if custom:
            self.cfg["custom_theme"] = custom
        self.cfg["theme"] = tid
        bk.save_config(self.cfg)
        self.apply_look()
        cur = self.stack.currentWidget()
        if cur is self.home:
            self.build_home()
        elif cur is self.installed_page:
            self.build_installed()
        elif cur is self.results and self._results:
            self.render_results(self._query)
        elif cur is self.detail and self.detail.app:
            self.detail.show_app(self.detail.app, self.detail.pkg)
        self.rebuild_settings()
        self.toast("Theme: " + theme_by_id(tid, self.cfg).get("label", tid))

    def theme_from_wallpaper(self):
        start = os.path.expanduser("~/Pictures/wallpapers")
        path, _ = QFileDialog.getOpenFileName(self, "Pick a wallpaper", start if os.path.isdir(start) else os.path.expanduser("~"),
                                              "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if path:
            pal = palette_from_image(path)
            if pal:
                self.set_theme("custom", pal)
            else:
                self.toast("Could not read that image.")

    def toast(self, text):
        self.status.setText(text)

    def open_app(self, app):
        self.detail.show_app(app)
        self.stack.setCurrentWidget(self.detail)
        self.visited(self.detail, ("app", app))

    # ---- back and forward
    def visited(self, page, entry):
        self._shown[page] = entry
        if not self._replaying:
            self.history.record(entry)

    def go_back(self):
        self._travel(-1)

    def go_forward(self):
        self._travel(1)

    def _travel(self, step):
        entry = self.history.move(step)
        if entry is None:
            return
        self._replaying = True
        try:
            self._replay(entry)
        finally:
            self._replaying = False

    def _replay(self, entry):
        # A page that still shows this entry is only brought to the front, which keeps its scroll position.
        page = next((w for w, shown in self._shown.items() if shown == entry), None)
        if page is not None:
            self.toast("")
            self.pill_w.setVisible(page is self.results and self.pillbar.count() > 0)
            self.stack.setCurrentWidget(page)
            self.check_nav(entry[1] if entry[0] == "go" else "")
            return
        kind = entry[0]
        if kind == "go":
            self.go(entry[1])
        elif kind == "app":
            self.open_app(entry[1])
        elif kind == "category":
            self.open_category(entry[1], entry[2])
        elif kind == "addon":
            self.open_addon(entry[1])
        elif kind == "search":
            self.search.blockSignals(True)
            self.search.setText(entry[1])
            self.search.blockSignals(False)
            self._query = ""
            self.do_search()

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseButtonRelease):
            button = event.button()
            if button in BACK_BUTTONS + FORWARD_BUTTONS:
                # A quick second press arrives as a double click and has to count too.
                if kind != QEvent.Type.MouseButtonRelease and self.isActiveWindow():
                    self._travel(-1 if button in BACK_BUTTONS else 1)
                return True                                          # handled once, never passed on to a widget
        return super().eventFilter(obj, event)

    def check_nav(self, key):
        for k, b in self.nav.items():
            b.setChecked(k == key)
        self.queue_nav.setChecked(key == "queue")

    def open_addon(self, addon):
        self.stack.setCurrentWidget(self.addon_detail)
        self.addon_detail.show_addon(addon)
        self.visited(self.addon_detail, ("addon", addon))

    def run_changes(self, changes, after=None):
        def done(failed):
            self.toast("Done." if not failed else "That did not work. The terminal below shows what happened.")
            if after:
                after()
        self.run_steps(actions.plan(changes, self.cfg.get("remember_auth", True)), done)

    # ---- catalog
    def refresh_catalog(self, first=False, quiet=False):
        if self._building:
            return
        self._building = True
        self._first_build = first
        if first:
            self.toast("Preparing the app catalog for the first time. Results appear as each source is ready…")
        self.settings.refresh_btn.setEnabled(False)
        def prog(m):
            self.settings.refresh_msg.setText(m)
            self.term.say("catalog: " + m + "\n", "dim")
            if first:
                self.toast(m)
        def done(res):
            self._building = False
            self._first_build = False
            self.settings.refresh_btn.setEnabled(True)
            self.settings.refresh_summary()
            ok = not isinstance(res, Exception)
            busy = ok and isinstance(res, dict) and res.get("busy")
            self.settings.refresh_msg.setText("A refresh is already running; the catalogue updates by itself when it finishes." if busy else
                                              "Catalog is up to date." if ok else f"Could not refresh: {res}")
            if first and not busy:
                self.toast("Catalog ready." if ok else f"Could not build the catalog: {res}")
            bk.refresh_installed()
            self.check_catalogue()
            self.check_app_update()                     # every re-fetch also asks for a newer store
        def work(progress):                          # "Refresh now" forces a real check of every source
            return index.refresh(progress, force=not (first or quiet))
        spawn(work, on_done=done, on_progress=prog, with_progress=True)

    def glitch_tick(self):
        """Animate hovered app/theme icons and repaint only the affected frames."""
        skin = skins.get(SKIN_THEME) if SKIN_THEME else None
        if not self.isActiveWindow():
            old, self._hover_icon_button = self._hover_icon_button, None
            if old is not None:
                try:
                    old.setIconSize(old._sunstore_base_icon_size)
                except RuntimeError:
                    pass
            return
        w = QApplication.widgetAt(QCursor.pos())
        icon_button = None
        for _ in range(6):
            if w is None or w is self:
                break
            if isinstance(w, (IconLabel, Swatch)):
                w.update()
            if isinstance(w, WorldSwatch):
                preview_skin = skins.get(w.t)
                if preview_skin and (preview_skin.glitch or preview_skin.animation):
                    w.update()
            if isinstance(w, QPushButton) and getattr(w, "_sunstore_base_icon_size", None):
                icon_button = w
            if skin and (skin.glitch or skin.animation):
                w.update()
            w = w.parentWidget()
        if icon_button is not self._hover_icon_button:
            old = self._hover_icon_button
            if old is not None:
                try:
                    old.setIconSize(old._sunstore_base_icon_size)
                    old.update()
                except RuntimeError:
                    pass
            self._hover_icon_button = icon_button
        if icon_button is not None:
            base = icon_button._sunstore_base_icon_size
            pulse = 1.045 + 0.025 * math.sin(time.monotonic() * 7)
            size = QSize(round(base.width() * pulse), round(base.height() * pulse))
            if icon_button.iconSize() != size:
                icon_button.setIconSize(size)

    # ---- live catalogue updates
    def check_catalogue(self):
        """Polled every few seconds: cheap read of the active generation. A new one (published by a refresh started here or by the
        background service) re-runs the current search against it, without touching the query, filters or scroll position."""
        self._ticks += 1
        g = index.generation()
        if g != self._gen:
            self._gen = g
            self.catalogue_updated()
        running = index.refresh_running()
        if running and not self._building:
            self.settings.refresh_msg.setText("Refreshing in the background…")
        elif self._was_running and not running and not self._building:
            self.settings.refresh_msg.setText("Catalog is up to date.")
            self.settings.refresh_summary()
        self._was_running = running
        if self._ticks % 200 == 0 and not self._building and not running and index.due() and not bk.service_enabled():
            self.refresh_catalog(quiet=True)             # re-entering after a long time: freshness check, not a forced download

    def catalogue_updated(self):
        self.settings.refresh_summary()
        self.check_app_update()                         # a re-fetch by the background service counts too
        n = index.new_since(self._gen_seen_at)
        self._gen_seen_at = time.time()
        cur = self.stack.currentWidget()
        if self._first_build:
            if cur is self.home:
                self.build_home()
            if cur is self.results and self._query:
                self.rerun_search()
            return
        if cur is self.results and self._query:
            self.rerun_search()
        self.toast("Catalogue updated" + (f"  ·  {n:,} new packages found" if n else ""))

    def rerun_search(self):
        q = self._query
        def fin(res):
            if q != self._query or isinstance(res, Exception):
                return
            self._keep_scroll(lambda: self.set_results(q, res))
        spawn(bk.search_all, q, on_done=fin)

    def set_results(self, q, res):
        self._results = res
        self.render_results(q)

    def _keep_scroll(self, fn):
        bar = self.results.verticalScrollBar()
        pos = bar.value()
        fn()
        QTimer.singleShot(0, lambda: bar.setValue(pos))

    # ---- onboarding
    def show_onboarding(self):
        self.onboarding.preset(self.cfg.get("interests", []))
        self.check_nav("")
        self.pill_w.hide()
        self.stack.setCurrentWidget(self.welcome)

    def finish_onboarding(self, ids):
        self.cfg["interests"], self.cfg["onboarded"] = ids, True
        bk.save_config(self.cfg)
        self.go("home")

    # ---- navigation
    def go(self, key):
        self.check_nav(key)
        self.pill_w.hide()
        self.toast("")
        pages = {"home": self.home, "installed": self.installed_page, "windows": self.windows_page, "updates": self.updates_page,
                 "addons": self.addons_page, "widgets": self.widgets_page, "queue": self.queue_page}
        page = pages.get(key, self.settings)
        self.visited(page, ("go", key if key in pages else "settings"))
        if key == "home":
            self.stack.setCurrentWidget(self.home)
            self.build_home()
        elif key == "installed":
            self.stack.setCurrentWidget(self.installed_page)
            self.build_installed()
        elif key == "windows":
            self.stack.setCurrentWidget(self.windows_page)
            self.windows_page.build()
        elif key == "updates":
            self.stack.setCurrentWidget(self.updates_page)
            self.build_updates()
        elif key == "addons":
            self.stack.setCurrentWidget(self.addons_page)
            self.addons_page.build()
        elif key == "widgets":
            self.stack.setCurrentWidget(self.widgets_page)
            self.widgets_page.build()
        elif key == "queue":
            self.stack.setCurrentWidget(self.queue_page)
            self.build_queue()
        else:
            previous = (tuple(self.order), frozenset(self._src_on))
            self._read_uni_sources()
            if previous != (tuple(self.order), frozenset(self._src_on)):
                self.rebuild_settings()
            self.settings.refresh_summary()
            self.stack.setCurrentWidget(self.settings)

    def build_home(self):
        pg = self.home
        pg.clear()
        if not index.exists():
            pg.message("Preparing the app catalog…\nThis only happens once and takes a few seconds.")
            return
        pg.message("Loading your shelves…")
        chosen = self.cfg.get("interests") or []
        # Everyone sees every section; what they picked as interests comes first
        ids = list(dict.fromkeys([bk.OLD_INTERESTS.get(i, i) for i in chosen] + [i[0] for i in bk.INTERESTS]))
        favourites = prefs.favourites(self.cfg)
        size = max(LAYOUT.shelf_size, 12)
        self._home_ids = ids
        extra = [(s_, label) for s_, label in (("flatpak", "Popular on Flathub"), ("appimage", "Popular AppImages")) if s_ in bk.SOURCES]

        def work():
            shelves = [bk.interest_shelf(i, size) for i in ids]
            sections = [(label, bk.trending_source(s_, size)) for s_, label in extra]
            return shelves, bk.trending_aur(size), bk.favourite_apps(favourites), sections
        spawn(work, on_done=self.home_ready)
        self.fetch_news()

    def fetch_news(self):
        """The front page shows cached news at once; a newer answer redraws it."""
        if not prefs.get(self.cfg, "show_news") or LAYOUT.news == "none" or news.fresh() or self._news_busy:
            return
        self._news_busy = True
        before = news.cached()

        def done(res):
            self._news_busy = False
            if not isinstance(res, Exception) and res != before and self._home_data and self.stack.currentWidget() is self.home:
                at = self.home.verticalScrollBar().value()
                self.home_ready(self._home_data)
                QTimer.singleShot(0, lambda: self.home.verticalScrollBar().setValue(at))
        spawn(news.latest, on_done=done)

    def home_ready(self, res):
        pg = self.home
        pg.clear()
        if isinstance(res, Exception):
            pg.message(f"Could not load the catalog: {res}")
            return
        self._home_data = res
        shelves, trending, favourites, sections = res
        items = news.cached() if prefs.get(self.cfg, "show_news") else []
        feats, seen = [], set()
        for _title, apps in shelves:                 # one per shelf first, then more, so there are always enough
            for a in apps[:1]:
                feats.append(a)
                seen.add(a.key)
        for _title, apps in shelves:
            for a in apps[1:3]:
                if len(feats) < 6 and a.key not in seen:
                    feats.append(a)
                    seen.add(a.key)

        def heading(text):
            pg.v.addSpacing(12)
            pg.v.addWidget(lbl(text, "h2"))

        style = LAYOUT.hero
        if feats and style in ("carousel", "wide"):
            wide = style == "wide"
            hero = Hero(feats, self.order, datetime.date.today().toordinal(), 290 if wide else 230, 168 if wide else 128)
            hero.opened.connect(self.open_app)
            pg.v.addWidget(hero)
        elif feats and style == "dial":
            heading("SPEED DIAL")
            pool, have = list(feats), {x.key for x in feats}
            for _title, apps in shelves:                       # eight tiles, from the user's own shelves
                for app_ in apps[3:]:
                    if len(pool) < 8 and app_.key not in have:
                        pool.append(app_)
                        have.add(app_.key)
            pg.v.addWidget(layouts_ui.speed_dial(pool, self.order, self.open_app))
        elif len(feats) >= 3 and style == "mosaic":
            tiles = layouts_ui.mosaic(feats, self.order, self.open_app)
            if items and LAYOUT.news == "column":
                row = QHBoxLayout()
                row.setSpacing(14)
                row.addWidget(tiles, 5)
                side = layouts_ui.news_panel(items, 4, compact=True)
                side.setFixedHeight(tiles.height())
                row.addWidget(side, 2)
                pg.v.addLayout(row)
            else:
                pg.v.addWidget(tiles)
        self.gx_corner = None
        if LAYOUT.news == "corner":
            heading("SUNSHINE CORNER")
            meters = [("updates", str(self.update_count) if self._updates_known else "…", "updates waiting"),
                      ("queue", str(len(self.queue)), "changes in the queue"),
                      ("favourites", str(len(favourites)), "favourites")]
            buttons = [("⟳  Update all", self.full_update), ("⌨  Terminal", self.term_btn.toggle),
                       ("☰  Installed apps", lambda: self.go("installed"))]
            self.gx_corner = layouts_ui.gx_corner(items, trending, self.order, self.open_app, (meters, buttons))
            pg.v.addWidget(self.gx_corner)
        if items and LAYOUT.news == "ticker":
            pg.v.addWidget(layouts_ui.NewsTicker(items))
        if prefs.get(self.cfg, "show_sunshine_ad"):
            pg.v.addWidget(SunshineCard(self))

        pg.v.addSpacing(12)
        bar = QHBoxLayout()
        bar.addWidget(lbl("CATEGORIES" if LAYOUT.id == "gaming" else "Categories", "h2"))
        bar.addStretch(1)
        lucky = QPushButton("🎲  Surprise me")
        lucky.setObjectName("pill")
        lucky.clicked.connect(lambda _: self.surprise())
        bar.addWidget(lucky)
        if prefs.get(self.cfg, "show_news"):
            all_news = QPushButton("📰  All news")
            all_news.setObjectName("pill")
            all_news.clicked.connect(lambda _=False: self.open_news())
            bar.addWidget(all_news)
        pg.v.addLayout(bar)
        pg.v.addWidget(self.category_block())

        if favourites:
            heading("♥  Your favourites")
            pg.cards(favourites, self.order, self.open_app)
        if items and LAYOUT.news == "panel":
            pg.v.addSpacing(12)
            pg.v.addWidget(layouts_ui.news_panel(items, 4))
        shown = 0
        more = []
        for index_, (title, apps) in enumerate(shelves):
            if not apps:
                continue
            if shown >= 8:                                      # the rest sit behind one button
                more.append((index_, title, apps))
                continue
            shown += 1
            self._shelf_heading(pg, title.upper() if LAYOUT.id == "gaming" else title, index_)
            pg.cards(apps, self.order, self.open_app)
            if shown == 3:                                      # popular lists between the shelves, so the page has variety
                for label, popular in sections:
                    if popular:
                        heading("⭐  " + label)
                        pg.cards(popular, self.order, self.open_app)
        if trending and LAYOUT.news != "corner":               # the corner already lists them
            heading("🔥  Trending in the AUR")
            pg.cards(trending, self.order, self.open_app)
        if more:
            button = QPushButton(f"Show {len(more)} more sections")
            button.setObjectName("pill")

            def reveal(_=False, rest=more, anchor=button):
                anchor.hide()
                for i_, t_, a_ in rest:
                    self._shelf_heading(pg, t_, i_)
                    pg.cards(a_, self.order, self.open_app)
                pg.end()
            button.clicked.connect(reveal)
            pg.v.addSpacing(12)
            pg.v.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
        pg.end()

    def _shelf_heading(self, pg, text, index_):
        """A shelf title with a link to the whole category."""
        pg.v.addSpacing(12)
        bar = QHBoxLayout()
        bar.addWidget(lbl(text, "h2"))
        bar.addStretch(1)
        ids = getattr(self, "_home_ids", [])
        if 0 <= index_ < len(ids):
            link = QPushButton("See all →")
            link.setObjectName("pill")
            link.clicked.connect(lambda _=False, i=ids[index_]: self.open_category(i))
            bar.addWidget(link)
        pg.v.addLayout(bar)

    def category_block(self) -> QWidget:
        entries = [(c.id, c.emoji, c.label) for c in categories.CATEGORIES]
        entries.append(("addons", "✨", "Themes & wallpapers" if not bk.WINDOWS else "Wallpapers"))

        def opener(iid):
            return (lambda *_: self.go("addons")) if iid == "addons" else (lambda *_, i=iid: self.open_category(i))
        if LAYOUT.categories == "chips":
            row = FlowRow()
            for iid, emoji, label in entries:
                b = QPushButton((label if LAYOUT.id == "minimal" else f"{emoji}  {label}").replace("&", "&&"))
                b.setObjectName("pill")
                b.clicked.connect(opener(iid))
                row.add(b)
            return row
        if LAYOUT.categories == "dial":
            return layouts_ui.category_dial(entries, opener)
        tiles = TileFlow()
        for iid, emoji, label in entries:
            tile = CategoryTile(iid, emoji, label)
            tile.clicked.connect(opener(iid))
            tiles.add(tile)
        return tiles

    def open_category(self, iid, sub=""):
        pg = self.category_page
        self.visited(pg, ("category", iid, sub))
        top = categories.get(iid)
        pg.clear()
        pg.message("Loading…")
        pg.end()
        self.stack.setCurrentWidget(pg)
        self.check_nav("")
        self._category = (iid, sub)

        def done(res):
            if self._category != (iid, sub):
                return
            pg.clear()
            if isinstance(res, Exception):
                pg.message(f"Could not load this category: {res}")
                pg.end()
                return
            title, apps = res
            pg.heading(f"{top.emoji}  {top.label}")
            if top.subs:
                row = FlowRow()
                for node_id, label in [("", "All")] + [(x.id, x.label) for x in top.subs]:
                    b = QPushButton(label.replace("&", "&&"))
                    b.setObjectName("pill")
                    b.setCheckable(True)
                    b.setChecked(node_id == sub)
                    b.clicked.connect(lambda _, n=node_id: self.open_category(iid, n))
                    row.add(b)
                pg.v.addWidget(row)
            if apps:
                pg.cards(apps, self.order, self.open_app)
            else:
                pg.message("Nothing in this category yet. The catalogue may still be loading.")
            pg.end()
        spawn(bk.category_apps, iid, sub, 90, on_done=done)

    # ---- the queue
    def save_queue(self):
        self.cfg["queue"] = [dataclasses.asdict(c) for c in self.queue]
        bk.save_config(self.cfg)
        self.sync_queue_button()

    def offer_apps(self, profile_name, missing, foreign):
        note = f" {foreign} come from sources this system does not have." if foreign else ""
        if not missing:
            self.toast(f"“{profile_name}” is loaded. All of its apps are already here.{note}")
            return
        names = ", ".join(a["label"] for a in missing[:12]) + ("…" if len(missing) > 12 else "")
        if QMessageBox.question(self, "Apps from this profile",
                                f"{len(missing)} app(s) are not installed:\n{names}\n\nAdd them to the queue? You can review the queue "
                                f"before anything is installed.{note}") != QMessageBox.StandardButton.Yes:
            return
        self.queue_apps(missing)

    def queue_apps(self, apps):
        have = {c.key for c in self.queue}
        for a in apps:
            change = actions.Change(a["source"], a["ref"], a["label"])
            if change.key not in have:
                self.queue.append(change)
        self.save_queue()
        self.go("queue")

    def sync_queue_button(self):
        n = len(self.queue)
        self.queue_nav.setText(f"Queue  {n}" if n else "Queue")
        self.queue_nav.setProperty("busy", "true" if n else "false")
        self.queue_nav.style().unpolish(self.queue_nav)
        self.queue_nav.style().polish(self.queue_nav)

    def is_queued(self, pkg) -> bool:
        key = actions.change_for(pkg).key
        return any(c.key == key for c in self.queue)

    def toggle_queue(self, pkg, remove=False):
        change = actions.change_for(pkg, remove)
        current = next((c for c in self.queue if c.key == change.key), None)
        if current and current.remove == remove:
            self.queue = [c for c in self.queue if c.key != change.key]
            self.toast("Taken out of the queue: " + change.label)
        elif current:
            self.queue = [c for c in self.queue if c.key != change.key]
            self.queue.append(change)
            self.toast(f"Changed queued action to {change.verb.lower()}: " + change.label)
        else:
            self.queue.append(change)
            self.toast(f"Queued: {change.verb.lower()} {change.label}. Open the queue to apply everything at once.")
        self.save_queue()

    def unqueue(self, keys):
        self.queue = [c for c in self.queue if c.key not in keys]
        self.save_queue()
        if self.stack.currentWidget() is self.queue_page:
            self.build_queue()

    def build_queue(self):
        pg = self.queue_page
        pg.clear()
        pg.heading("Queue", "Collect what you want to change, then apply it in one go. " + (
            "Windows may ask for permission for each installer." if bk.WINDOWS else
            "Packages that need your password are installed together, so you are asked once for them."))
        if not self.queue:
            pg.message("Nothing is queued.\nPress + next to an app, or “Add to queue” on its page.")
            pg.end()
            return
        bar = QHBoxLayout()
        apply = QPushButton(f"Apply {len(self.queue)} change" + ("s" if len(self.queue) > 1 else ""))
        apply.setObjectName("primary")
        apply.clicked.connect(self.apply_queue)
        clear = QPushButton("Clear")
        clear.setObjectName("danger")
        clear.clicked.connect(lambda: self.unqueue({c.key for c in self.queue}))
        bar.addWidget(apply)
        bar.addWidget(clear)
        bar.addStretch(1)
        pg.v.addLayout(bar)
        box = QFrame()
        box.setObjectName("boxed")
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 10, 12, 10)
        for change in self.queue:
            line = QHBoxLayout()
            verb = lbl(change.verb)
            verb.setFixedWidth(70)
            verb.setStyleSheet(f"font-weight: 700; color: {DANGER if change.remove else GREEN};")
            line.addWidget(verb)
            line.addWidget(lbl(change.label, "h3"))
            line.addWidget(lbl(f"{source_name(change.source)}  ·  {change.ref}", "muted"), 1)
            x = QPushButton("✕")
            x.setObjectName("round")
            x.setToolTip("Take out of the queue")
            x.clicked.connect(lambda _, k=change.key: self.unqueue({k}))
            line.addWidget(x)
            v.addLayout(line)
        pg.v.addWidget(box)
        try:
            steps = actions.plan(self.queue, self.cfg.get("remember_auth", True))
            pg.v.addSpacing(10)
            pg.v.addWidget(lbl(f"What will run  ·  {len(steps)} command" + ("s" if len(steps) != 1 else ""), "h3"))
            pg.v.addWidget(CopyBox("\n".join(shlex.join(step.argv) for step in steps), self))
        except ValueError as exc:
            pg.v.addWidget(lbl(str(exc), "muted", wrap=True))
            apply.setEnabled(False)
        pg.end()

    def apply_queue(self):
        try:
            steps = actions.plan(self.queue, self.cfg.get("remember_auth", True))
        except ValueError as exc:
            self.toast(str(exc))
            return

        def done(failed):
            self.toast("The queue is done." if not failed else "Not everything worked. What is left stays in the queue; see the terminal.")
            if self.stack.currentWidget() is self.queue_page:
                self.build_queue()
        self.run_steps(steps, done, stop_on_error=True,
                       step_done=lambda step: self.unqueue({c.key for c in step.changes}))

    # ---- running steps one after another, each started directly by the store
    def open_news(self):
        """The whole news log in its own window. The list opens at once from the cache; a newer answer is used next time."""
        items = news.archive_cached() or news.cached()
        if not items:
            self.toast("No news yet. Connect to the internet and try again.")
            return
        NewsWindow(items, self).exec()
        spawn(lambda: news.archive(force=True), on_done=lambda *_: None)

    def retry_after_conflict(self, step) -> bool:
        """A step failed because files belong to another package (pacman says so): offer the ways out, and redo it if one is chosen."""
        from uni import conflicts as uniconflicts
        found = uniconflicts.parse_pacman_output(self.term.recent)
        if not found or self.chain is None:
            return False
        dialog = ConflictDialog({"conflicts": found, "owners": uniconflicts.owners(found), "options": uniconflicts.options(found)}, self)
        dialog.exec()
        choice = dialog.choice
        dialog.deleteLater()
        commands = uniconflicts.retry_commands(step.argv, found, choice, actions.HELPER)
        if not commands:
            return False
        last = len(commands) - 1
        self.chain[0:0] = [type(step)(step.title if i == last else "Removing the other package", argv,
                                      step.changes if i == last else [], step.ok_codes)
                           for i, argv in enumerate(commands)]
        return True

    def ask_conflict(self, data):
        """A build in the terminal is waiting for a choice about files of another package."""
        dialog = ConflictDialog(data, self)
        dialog.exec()
        answer = dialog.choice
        dialog.deleteLater()
        reader = self.term.reader
        if reader is not None:
            reader.send(answer + "\n")

    def run_steps(self, steps, on_done, stop_on_error=True, step_done=None) -> bool:
        if self.term.busy or self.chain is not None:
            self.toast("Another task is running in the terminal. Wait for it or press Stop there.")
            self.term_btn.setChecked(True)
            return False
        if not steps:
            self.toast("There is nothing to run.")
            return False
        if self.cfg.get("auto_terminal", True):
            self.term_btn.setChecked(True)
        self.chain = list(steps)
        failed = []
        run = checked.Run() if checked else None

        def finish():
            summary = list(run.summary(1 if failed else 0)) if run else []
            for line in summary:
                self.term.say(line + "\n", "cmd")
            self.term.offer_undo(summary)
            self.chain = None
            bk.refresh_installed()
            on_done(failed)

        def next_step():
            if not self.chain:
                finish()
                return
            step = self.chain.pop(0)
            if getattr(step, "aur_targets", ()) or getattr(step, "aur_upgrade", False):
                self.toast("Fetching AUR build files for review…")
                spawn(lambda: aur_review.prepare(step.aur_targets, upgrade=step.aur_upgrade),
                      on_done=lambda result: reviewed(step, result))
                return
            start(step, step.argv)

        def start(step, argv, session=None):
            # What is there now is looked at, and the undo written, before the command starts. Asking
            # takes a moment, so it is done off the window's thread.
            if run is None:
                launch(step, argv, session, None)
            elif checked.effects(step.argv):
                spawn(run.before, step.argv, on_done=lambda ticket: launch(step, argv, session, ticket))
            else:
                launch(step, argv, session, run.before(step.argv))

        def launch(step, argv, session, ticket):
            def completed(code):
                if session is not None:
                    session.close()
                if ticket is None:
                    ended(step, code)
                elif not (code == 0 or code in step.ok_codes):
                    run.unchanged(ticket)       # a step that did nothing must not be "undone" later
                    ended(step, code)
                elif ticket.effects:
                    spawn(run.after, ticket, on_done=lambda problem: verified(step, code, problem))
                else:
                    verified(step, code, run.after(ticket))
            if isinstance(ticket, Exception):
                self.term.say(f"Not run: the undo script could not be written: {ticket}\n", "err")
                if session is not None:
                    session.close()
                failed.append(step)
                finish()
                return
            if not self.term.run(argv, step.title, on_finished=completed):
                if session is not None:
                    session.close()
                failed.append(step)
                finish()
                return
            self.toast(step.title + "…")

        def reviewed(step, session):
            if isinstance(session, Exception):
                self.term.say(f"AUR review failed: {session}\n", "err")
                failed.append(step)
                finish()
                return
            if not session.data["packages"]:
                session.close()
                ended(step, 0)
                return
            dialog = AurReviewDialog(session.text, self)
            approved = False
            try:
                approved = dialog.exec() == QDialog.DialogCode.Accepted
            finally:
                if not approved:
                    session.close()
                dialog.deleteLater()
            if not approved:
                self.term.say("AUR review canceled; nothing was built.\n", "warn")
                failed.append(step)
                finish()
                return
            start(step, session.argv, session)

        def verified(step, code, problem):
            if not problem:
                ended(step, code)
                return
            self.term.say(f"{problem}\n", "err")
            failed.append(step)
            self.chain.clear()          # nothing is built on a step that did not do its job
            next_step()

        def ended(step, code):
            if code == 0 or code in step.ok_codes:
                if step_done:
                    step_done(step)
            elif self.retry_after_conflict(step):
                pass                      # the person chose a way out: the commands run again from the front of the chain
            else:
                failed.append(step)
                if stop_on_error or self.term.stopped:
                    self.chain.clear()
            next_step()

        next_step()
        return True

    def build_installed(self):
        pg = self.installed_page
        pg.clear()
        pg.heading("Installed", "Everything you added yourself, from every source", "LIBRARY")
        pg.message("Loading…")
        pg.end()
        spawn(bk.list_installed, not self.show_all, on_done=self.installed_ready)

    def installed_ready(self, pkgs):
        pg = self.installed_page
        pg.clear()
        if isinstance(pkgs, Exception):
            pkgs = []
        pg.heading("Installed", f"{len(pkgs)} " + ("packages, including system tools" if self.show_all else "apps"), "LIBRARY")
        tog = QPushButton("Show apps only" if self.show_all else "Show all packages (including system)")
        tog.setObjectName("pill")
        tog.setFixedWidth(300)
        tog.clicked.connect(lambda: (setattr(self, "show_all", not self.show_all), self.build_installed()))
        pg.v.addWidget(tog, 0, Qt.AlignmentFlag.AlignLeft)
        apps = []
        for p in pkgs:
            a = bk.App(p.name)
            a.items[p.source] = p
            apps.append(a)
        pg.cards(apps, self.order, self.open_app)
        pg.end()

    def build_updates(self):
        pg = self.updates_page
        pg.clear()
        pg.heading("Updates", UPDATE_TEXT, "KEEP IT FRESH")
        b = QPushButton("⟳  Update everything now")
        b.setObjectName("primary")
        b.setFixedWidth(280)
        b.clicked.connect(self.full_update)
        pg.v.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        pg.v.addSpacing(8)
        pg.v.addWidget(lbl("Checking what can be updated…", "muted"))
        pg.end()
        def done(res):
            if self.stack.currentWidget() is not pg:
                return
            pg.clear()
            pg.heading("Updates", UPDATE_TEXT, "KEEP IT FRESH")
            b2 = QPushButton("⟳  Update everything now")
            b2.setObjectName("primary")
            b2.setFixedWidth(280)
            b2.clicked.connect(self.full_update)
            pg.v.addWidget(b2, 0, Qt.AlignmentFlag.AlignLeft)
            if isinstance(res, Exception):
                pg.v.addWidget(lbl(f"Could not check for updates: {res}", "muted", wrap=True))
            else:
                total = sum(len(v) for v in res.values())
                pg.v.addSpacing(6)
                pg.v.addWidget(lbl("Everything is up to date." if not total else f"{total} updates available", "h2"))
                for title, key in (("System packages", NATIVE or "pacman"), ("AUR packages", "aur"), ("Flatpak apps", "flatpak"),
                                   ("Windows apps (winget)", "winget")):
                    items = res.get(key, [])
                    if items:
                        pg.v.addWidget(lbl(f"{title}  ·  {len(items)}", "h3"))
                        box = lbl("\n".join(items[:60]) + ("\n…" if len(items) > 60 else ""), "dim")
                        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                        box.setStyleSheet("font-family: monospace; font-size: 12px;")
                        pg.v.addWidget(box)
                self._updates = res
                self.update_count = total
                self.label_nav()
            pg.end()
        spawn(bk.list_updates, on_done=done)

    # ---- search
    def on_text(self, text):
        if len(text.strip()) >= 2:
            self._debounce.start(220)
        elif not text.strip():
            self.go("home")

    def do_search(self):
        q = self.search.text().strip()
        if not q or q == self._query and self.stack.currentWidget() is self.results:
            return
        self._query = q
        self._rel_open = set()
        self.check_nav("")
        self.stack.setCurrentWidget(self.results)
        self.visited(self.results, ("search", q))
        t0 = datetime.datetime.now()
        def fin(res):
            if q != self._query:
                return
            ms = (datetime.datetime.now() - t0).total_seconds() * 1000
            if isinstance(res, Exception):
                self._results = []
            self.show_results(q, res, ms)
            self.start_snap(q)
            self.start_language_sources(q)
        spawn(bk.search_all, q, on_done=fin)

    def start_snap(self, q):
        """Snap Store results arrive after the local ones are on screen (a live request must never delay the catalogue)."""
        if bk.WINDOWS:
            if not prefs.get(self.cfg, "msstore_search"):
                return
            source, search, args = "msstore", bk.msstore_search, (q,)
        else:
            if not shutil.which("snap"):
                return
            source, search, args = "snap", bk.snap_extra, (q, [])
        def fin(extra):
            if q != self._query or isinstance(extra, Exception) or not extra or not isinstance(self._results, list):
                return
            by_key = {a.key: a for a in self._results}
            for k, p in extra:
                a = by_key.get(k)
                if a is None:
                    a = by_key[k] = bk.App(k)
                    self._results.append(a)
                a.items.setdefault(source, p)
            self._keep_scroll(lambda: self.render_results(q))
        spawn(search, *args, on_done=fin)

    def start_language_sources(self, q):
        """Query available language registries after the instant local catalogue results appear."""
        for source in ("brew", "npm", "pnpm", "pip"):
            if source not in bk.SOURCES or source not in prefs.get(self.cfg, "sources"):
                continue
            def fin(extra, source=source):
                if q != self._query or isinstance(extra, Exception) or not extra or not isinstance(self._results, list):
                    return
                by_key = {a.key: a for a in self._results}
                for k, p in extra:
                    a = by_key.get(k)
                    if a is None:
                        a = by_key[k] = bk.App(k)
                        self._results.append(a)
                    a.items.setdefault(source, p)
                self._keep_scroll(lambda: self.render_results(q))
            search = bk.brew_search if source == "brew" else bk.language_search
            args = (q,) if source == "brew" else (q, source)
            spawn(search, *args, on_done=fin)

    def show_results(self, q, res, ms=0):
        if isinstance(res, bk.NoCatalog):
            self.results.clear()
            self.results.message("The catalog is still being prepared. Try again in a few seconds.")
            return
        if isinstance(res, Exception):
            self.results.clear()
            self.results.message(f"Search failed: {res}")
            return
        self._results = res
        self.render_results(q, ms)

    def render_results(self, q, ms=0):
        """Source chips are multi-select toggles (remembered); results show only apps offered by a selected source."""
        while self.pillbar.count():
            w = self.pillbar.takeAt(0).widget()
            if w:
                w.deleteLater()
        counts = {s: sum(1 for a in self._results if s in a.items) for s in bk.SOURCES}
        lab = lbl("SOURCES", "step")
        self.pillbar.addWidget(lab)
        for s in bk.SOURCES:
            b = QPushButton(f"{source_name(s)}  {counts[s]}")
            b.setObjectName("pill")
            b.setCheckable(True)
            b.setChecked(s in self._src_on)
            col = source_color(s)
            b.setStyleSheet(f"QPushButton#pill:checked {{ border-color: {col}; color: {col}; background: {rgba(col, 0.12)}; }}")
            b.setToolTip("Click to include or leave out " + source_name(s))
            b.clicked.connect(lambda _, s=s: self.toggle_source(s, q))
            self.pillbar.addWidget(b)
        allb = QPushButton("All")
        allb.setObjectName("pill")
        allb.clicked.connect(lambda: self.set_sources(set(bk.SOURCES), q))
        self.pillbar.addWidget(allb)
        self.pillbar.addStretch(1)
        self.pill_w.show()
        on = self._src_on
        eff_order = tuple(s for s in self.order if s in on)
        apps = [a for a in self._results if any(s in on for s in a.items)][:80]
        pg = self.results
        pg.clear()
        shown = len(on) < len(bk.SOURCES)
        stale = getattr(self._results, "stale", [])
        pg.heading(f"Results for “{q}”", f"{len(apps)} apps" + (f"  ·  {len(on)} of {len(bk.SOURCES)} sources" if shown else "") + (f"  ·  {ms:.0f} ms" if ms else "")
                   + (f"  ·  ⚠ {'; '.join(stale)}" if stale else ""), "SEARCH")
        if not apps:
            pg.message("Nothing found in the selected sources. Try selecting more of them above, or a more general word.")
        HEAD = bk.HEAD_SIZE                                # best matches first, then what the catalogue knows around them
        def add_rows(items):
            for a in items:
                r = Row(a, eff_order, self)
                r.clicked.connect(self.open_app)
                pg.v.addWidget(r)
        add_rows(apps[:HEAD])
        for grp in getattr(self._results, "related", []):       # clients, plugins, forks: found through the software searched for
            ents = [e for e in grp.entries if any(s in on for s in e[0].items)]
            if not ents:
                continue
            pg.v.addSpacing(16)
            pg.v.addWidget(lbl(grp.title, "h2"))
            pg.v.addWidget(lbl(grp.sub, "dim"))
            opened = grp.title in self._rel_open
            for a, conf, ev, origin in (ents if opened else ents[:5]):
                r = Row(a, eff_order, self)
                r.setToolTip(f"{origin} · confidence {conf:.0%}\n{ev}")
                r.clicked.connect(self.open_app)
                pg.v.addWidget(r)
            if len(ents) > 5 and not opened:
                more = QPushButton(f"Show {len(ents) - 5} more")
                more.setObjectName("pill")
                more.setFixedWidth(160)
                more.clicked.connect(lambda _, t=grp.title: self.open_group(t, q))
                pg.v.addWidget(more, 0, Qt.AlignmentFlag.AlignLeft)
        if len(apps) > HEAD:
            if any(any(s in on for s in e[0].items) for g in getattr(self._results, "related", []) for e in g.entries):
                pg.v.addSpacing(16)
                pg.v.addWidget(lbl("More results", "h2"))
            add_rows(apps[HEAD:])
        pg.end()

    def open_group(self, title, q):
        self._rel_open.add(title)
        self._keep_scroll(lambda: self.render_results(q))

    def toggle_source(self, s, q):
        on = set(self._src_on)
        on.symmetric_difference_update({s})
        self.set_sources(on or set(bk.SOURCES), q)

    def set_sources(self, on, q):
        self._src_on = set(on)
        self.cfg["sources"] = [s for s in bk.SOURCES if s in self._src_on]
        bk.save_config(self.cfg)
        self.render_results(q)

    # ---- updates
    def full_update(self):
        def done(failed):
            self.refresh_update_count()
            if self.nav["updates"].isChecked():
                self.build_updates()
            self.toast("Everything is updated." if not failed else "Some updates did not finish. The terminal below shows why.")
        self.run_steps(actions.update_plan(self.cfg.get("remember_auth", True)), done, stop_on_error=False)

    def refresh_update_count(self):
        def done(res):
            if isinstance(res, Exception):
                return
            n = sum(len(v) for v in res.values())
            self._updates = res
            self.update_count, self._updates_known = n, True
            self.label_nav()
            if self.gx_corner is not None and LAYOUT.news == "corner":
                try:
                    self.gx_corner.numbers["updates"].setText(str(n))
                except RuntimeError:                              # the page was rebuilt meanwhile
                    self.gx_corner = None
            self.update_btn.setText("⟳  Update all" + (f"  ({n})" if n else ""))
        spawn(bk.list_updates, on_done=done)

    # ---- the store's own updates
    def check_app_update(self):
        if not prefs.get(self.cfg, "check_updates") or getattr(self, "_app_update_asking", False):
            return
        self._app_update_asking = True

        def done(found):
            self._app_update_asking = False
            if not isinstance(found, appupdate.Update):
                return                                  # up to date, or offline: a button already shown stays
            self.store_update = found
            where = "the AUR" if found.channel == "aur" else "GitHub"
            self.store_update_btn.setText(f"⬆  Store {found.version}")
            self.store_update_btn.setToolTip(f"Sunshine Store {found.version} is available on {where} (you have {VERSION}). "
                                             "Click to update.")
            self.store_update_btn.show()
        spawn(appupdate.check, VERSION, on_done=done)

    def update_app(self, found):
        argv = appupdate.command(found)
        if not argv:
            QMessageBox.information(self, "Sunshine Store", "Updating from the AUR needs paru or yay.\n"
                                    "Build the sunshine-store package from the AUR the way you installed it.")
            return
        if bk.WINDOWS:
            # The installer replaces the store's files, so it gets its own window and the store closes.
            try:
                subprocess.Popen(argv, creationflags=subprocess.CREATE_NEW_CONSOLE)
            except OSError as exc:
                self.toast(f"Could not start the update: {exc}")
                return
            self.close()
            return
        self.term_btn.setChecked(True)

        def done(code):
            if code == 0:
                self.toast("Updated. Close and reopen the store to use the new version.")
                self.store_update_btn.hide()
        if found.channel == "aur":
            self.run_steps(actions.plan([actions.Change("aur", appupdate.PACKAGE, "Sunshine Store")]),
                           lambda failed: done(1 if failed else 0))
        else:
            self.term.run(argv, f"Updating Sunshine Store to {found.version}", on_finished=done)

    # ---- Windows apps (Wine / Proton)
    def install_windows(self, exe, runner="wine", add_only=False, prefix=""):
        if add_only:
            path = windows.add_to_menu(exe, prefix=prefix, runner=runner)
            bk.refresh_installed()
            self.toast("Added to the menu: " + os.path.basename(path))
            self.go("windows")
            return
        if self.cfg.get("auto_terminal", True):
            self.term_btn.setChecked(True)
        prefix = prefix or windows.default_prefix(exe)
        windows.prepare_prefix(runner, prefix)
        argv = windows.install_argv(exe, runner, prefix)
        def done(code):
            bk.refresh_installed()
            if windows.has_steam_shortcuts():
                self.term.run(windows.run_steam_shortcuts(), "Creating menu entries",
                              on_finished=lambda c: (bk.refresh_installed(), self.go("windows")))
            else:
                self.go("windows")
        self.term.run(argv, "Installing " + os.path.basename(exe), on_finished=done)
        self.toast("Installing " + os.path.basename(exe) + " with " + getattr(windows.find_runner(runner), "label", "Wine") + "…")

    def run_steam_shortcuts(self):
        if self.cfg.get("auto_terminal", True):
            self.term_btn.setChecked(True)
        self.term.run(windows.run_steam_shortcuts(), "Creating menu entries", on_finished=lambda c: (bk.refresh_installed(), self.go("windows")))

    # ---- install / remove (everything runs in the linked terminal)
    def run(self, pkg, remove=False):
        change = actions.change_for(pkg, remove)
        try:
            steps = actions.plan([change], self.cfg.get("remember_auth", True))
        except ValueError as exc:
            self.toast(str(exc))
            return
        self.run_steps(steps, lambda failed: self.finished(pkg, remove, 1 if failed else 0))

    def finished(self, pkg, remove, code):
        if code == 0:
            pkg.installed = not remove
            self.unqueue({actions.change_for(pkg).key})
            if pkg.source == "wine" and remove:
                self.go("windows")
                return
            self.toast(("Removed " if remove else "Installed ") + pkg.label)
            if self.detail.pkg is pkg:
                self.detail.show_app(self.detail.app, pkg)
        else:
            self.toast("That did not work. The terminal below shows what happened.")


def main():
    layouts_ui.init(sys.modules[__name__])
    app = QApplication(sys.argv)
    app.setDesktopFileName("sunshine-store")
    if bk.WINDOWS:                                     # its own taskbar entry and icon, not Python's
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("tak0dan.SunshineStore")
        app.setWindowIcon(QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sunshine-store.png")))
    system.rescan_after_update()          # after an installation or update: detect the package managers again
    cfg0 = bk.load_config()
    if "theme" not in cfg0 and not cfg0.get("onboarded"):          # a new installation
        preferred = system_lang.preferred_theme()
        if preferred:
            cfg0["theme"] = preferred
            bk.save_config(cfg0)
    tid = sys.argv[sys.argv.index("--theme") + 1] if "--theme" in sys.argv else cfg0.get("theme", themes.DEFAULT_THEME)
    if "--layout" in sys.argv:
        cfg0["layout"] = sys.argv[sys.argv.index("--layout") + 1]
    first = theme_by_id(tid, cfg0)
    apply_theme(first)
    set_shape(cfg0, first)
    set_layout(cfg0)
    app.setStyleSheet(build_qss())
    app.setFont(QFont("Inter", 10))
    w = Store()
    if "--theme" in sys.argv:
        w.cfg["theme"] = tid
    if "--layout" in sys.argv:
        w.cfg["layout"] = cfg0["layout"]
    if bk.WINDOWS:
        w.setWindowOpacity(WINDOW_ALPHA)
    if "--size" in sys.argv:
        sw, sh = sys.argv[sys.argv.index("--size") + 1].split("x")
        w.resize(int(sw), int(sh))
    w.show()
    w.permission_bar.tell(unreadable_files())
    if "--shot" in sys.argv:                          # test helper
        arg = lambda k, d="": sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d  # noqa: E731
        out, page, q = arg("--shot"), arg("--page", "home"), arg("--query")
        if arg("--scroll"):
            QTimer.singleShot(int(arg("--wait", "9000")) - 1500,
                              lambda: w.stack.currentWidget().verticalScrollBar().setValue(int(arg("--scroll"))))
        def setup():
            w.cfg.setdefault("interests", ["games", "create", "media"]) if page != "onboarding" else None
            if page == "onboarding":
                w.show_onboarding()
            elif page == "settings":
                w.go("settings")
                if q:                                 # "settings" --query 900 scrolls down
                    QTimer.singleShot(900, lambda: w.settings.verticalScrollBar().setValue(int(q)))
            elif page == "queue":
                w.queue = [actions.Change("pacman", "htop", "htop"), actions.Change("flatpak", "com.spotify.Client", "Spotify"),
                           actions.Change("aur", "netflix", "Netflix"), actions.Change("pacman", "nano", "nano", True)]
                w.sync_queue_button()
                w.save_queue = lambda: w.sync_queue_button()
                w.go("queue")
            elif page == "category":
                w.open_category(q or "games")
            elif page == "widgets":
                w.go("widgets")
            elif page in ("addons", "addon"):
                w.go("addons")
                if page == "addon":
                    QTimer.singleShot(5000, lambda: w.addons_page.found and w.open_addon(w.addons_page.found[0]))
            elif page == "installed":
                w.go("installed")
            elif page == "updates":
                w.go("updates")
            elif page == "windows":
                w.go("windows")
            elif page == "windows-ask":
                w.go("windows")
                QTimer.singleShot(600, lambda: w.windows_page.ask("/home/user/Downloads/GameSetup.exe"))
            elif page == "terminal":
                w.term_btn.setChecked(True)
                w.term.view.clear()
                demo = ("printf 'Resolving dependencies...\\n'; for i in 10 40 70 100; do printf '\\r\\033[1m downloading\\033[0m [%3d%%]' $i; sleep 0.3; done; "
                        "printf '\\n\\033[32m::\\033[0m installing demo-package (1.0-1)\\n\\033[33mwarning:\\033[0m this is a coloured line\\n'; read -p 'Proceed? [Y/n] ' a; echo answered:$a")
                w.term.run(["bash", "-c", demo], "demo")
                QTimer.singleShot(3000, lambda: w.term.reader and (w.term.reader.send("y\n")))
            elif page in ("results", "detail", "popup"):
                w.search.setText(q)
                w.do_search()
        def detail():
            if page in ("detail", "popup"):
                rows = w.results.findChildren(Row)
                if rows:
                    w.open_app(rows[0].app)
                if page == "popup":
                    QTimer.singleShot(1200, w.detail.open_popup)
        def finish():
            pm = w.grab()
            pops = w.detail.findChildren(CommandPopup) if page == "popup" else []
            if pops:
                p = QPainter(pm)
                p.drawPixmap(w.mapFromGlobal(pops[-1].pos()), pops[-1].grab())
                p.end()
            pm.save(out)
            app.quit()
        QTimer.singleShot(300, setup)
        QTimer.singleShot(int(arg("--wait", "9000")) - 3000, detail)
        QTimer.singleShot(int(arg("--wait", "9000")), finish)
    return app.exec()


if __name__ == "__main__":
    if "--tui" in sys.argv:
        import tui
        sys.exit(tui.main([a for a in sys.argv[1:] if a != "--tui"]))
    sys.exit(main())
