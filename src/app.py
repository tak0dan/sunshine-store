"""Sunshine Store: an app store for Arch (pacman, AUR, Flatpak, AppImage, Snap) on top of the UNI package
manager, in a GNOME Software layout with its own themes."""
from __future__ import annotations

import dataclasses
import datetime
import fcntl
import hashlib
import os
import pty
import queue
import re
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import termios
import threading
import time
import urllib.request

from PyQt6.QtCore import QObject, QRect, QSize, Qt, QThread, QTimer, pyqtSignal, QProcess
from PyQt6.QtGui import (QColor, QFont, QGuiApplication, QIcon, QImageReader, QKeySequence, QLinearGradient, QPainter,
                         QPixmap, QRadialGradient, QPen, QShortcut, QTextCharFormat, QTextCursor)
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu,
                             QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
                             QFileDialog)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import actions  # noqa: E402
import backend as bk  # noqa: E402
import icons  # noqa: E402
import index  # noqa: E402
import windows  # noqa: E402

# ---- theme engine --------------------------------------------------------------------------------------------
import themes  # noqa: E402

SERIF = '"Cormorant Garamond","Noto Serif","DejaVu Serif",Georgia,serif'
SANS = '"Inter","Noto Sans","DejaVu Sans",sans-serif'
SRC_NAME = {"aur": "AUR", "pacman": "Pacman", "flatpak": "Flatpak", "appimage": "AppImage", "snap": "Snap", "wine": "Wine / Proton"}
SRC_KIND = {"aur": "AUR package", "pacman": "Arch package", "flatpak": "Flatpak app", "appimage": "AppImage", "snap": "Snap", "wine": "Windows app"}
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
    GOLD_DIM = mix(brand, bg, 0.5)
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
             "wine": "#d9858f" if dark else "#b3404f"}


def theme_by_id(tid: str, custom: dict | None = None) -> dict:
    if tid == "custom" and custom:
        return custom
    return next((t for t in themes.THEMES if t["id"] == tid), themes.THEMES[0])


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
QLineEdit#cmd {{ background: #14161c; border: 1px solid {LINE}; border-radius: 10px; padding: 10px 12px;
                 font-family: "JetBrains Mono","DejaVu Sans Mono",monospace; color: #e8c98e; selection-background-color: {CHERRY}; }}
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
QScrollBar:vertical {{ background: {VOID}; width: 10px; }}
QScrollBar::handle:vertical {{ background: {rgba(GOLD, 0.30)}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: {VOID}; }}
QPlainTextEdit {{ background: #14161c; color: #d8d8d2; border: 1px solid {LINE}; border-radius: 10px; font-family: "JetBrains Mono","DejaVu Sans Mono",monospace; }}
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
QFrame#codebox {{ background: #14161c; border: none; border-radius: 6px; }}
QFrame#codebox QLabel {{ color: #e8c98e; font-family: "JetBrains Mono","DejaVu Sans Mono",monospace; font-size: 12px; background: transparent; }}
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
    p.drawRoundedRect(1, 1, size - 2, size - 2, 6, 6)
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
        self.setFixedSize(size, size)
        self.setScaledContents(False)

    def set_app(self, app: bk.App, pkg: bk.Pkg):
        """The catalogue's icon, or one found for any of the app's packages."""
        icon = app.icon or pkg.icon
        self.set_pkg(app.label, icon)
        if not icon:
            for source in ("pacman", "aur"):
                item = app.items.get(source)
                if item is not None:
                    icon_service().request(source, item.name, self._loaded)
                    break

    def set_pkg(self, name: str, icon: str):
        self.setPixmap(letter_pixmap(name, GOLD, self.px))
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
            self._apply(QPixmap(path))
        except RuntimeError:                         # label already deleted
            pass

    def _apply(self, pm: QPixmap):
        if not pm.isNull():
            self.setPixmap(pm.scaled(self.px, self.px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))


class Panel(QFrame):
    """A rounded card with the accent hairline across the top."""

    def __init__(self, strong=False):
        super().__init__()
        self.strong = strong
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(qcolor(VOID2, (215 if self.strong else 185) if IS_DARK else 235))
        p.setPen(QPen(qcolor(GOLD, 55), 1))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 14, 14)
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0, qcolor(GOLD, 0))
        g.setColorAt(0.5, qcolor(GOLD, 150))
        g.setColorAt(1, qcolor(GOLD, 0))
        p.fillRect(14, 0, max(0, self.width() - 28), 1, g)


def lbl(text="", name="", wrap=False, align=None) -> QLabel:
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    if align:
        l.setAlignment(align)
    return l


def frame_color(app: bk.App, pkg: bk.Pkg) -> str:
    return GREEN if (pkg.installed or app.installed) else FRAME[pkg.source]


def elide(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


# ---------------------------------------------------------------------------------------------- cards
class Card(QFrame):
    """An app tile: icon, name, one-line summary, where it comes from."""
    clicked = pyqtSignal(object)

    def __init__(self, app: bk.App, order, parent=None):
        super().__init__(parent)
        self.app = app
        pkg = app.pick(order)
        self.setObjectName("card")
        self.setStyleSheet(f"QFrame#card {{ border: 1px solid {LINE}; border-radius: 14px; background: {SURFACE_RGBA}; }}"
                           f"QFrame#card:hover {{ background: {HOVER_RGBA}; border-color: {GOLD_DIM}; }} QLabel {{ background: transparent; border: none; }}")
        self.setFixedHeight(104)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(14)
        ic = IconLabel(64)
        ic.set_app(app, pkg)
        lay.addWidget(ic, 0, Qt.AlignmentFlag.AlignVCenter)
        c = QVBoxLayout()
        c.setSpacing(3)
        t = lbl(elide(app.label, 28), "h3")
        d = lbl(elide(pkg.desc or "No description", 70), "dim", wrap=True)
        d.setStyleSheet("font-size: 12px;")
        d.setMaximumHeight(34)
        d.setAlignment(Qt.AlignmentFlag.AlignTop)
        tags = [f"<span style='color:{FRAME[x] if x != 'pacman' else PARCH_DIM}'>●</span> {SRC_NAME[x]}" for x in app.sources[:3]]
        if app.installed:
            tags.insert(0, f"<span style='color:{GREEN}'>✔ Installed</span>")
        if app.is_new:
            tags.insert(0, f"<span style='color:{GOLD_B}'>★ NEW</span>")
        foot = lbl("&nbsp;&nbsp;".join(tags))
        foot.setStyleSheet(f"font-size: 10px; color: {MUTED};")
        c.addWidget(t)
        c.addWidget(d, 1)
        c.addWidget(foot)
        lay.addLayout(c, 1)

    def mousePressEvent(self, e):
        self.clicked.emit(self.app)


class CardFlow(QWidget):
    """Equal columns that grow to fill the row at any window width."""
    GAP, MIN_W = 14, 300

    def __init__(self):
        super().__init__()
        self.cards = []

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
        self.setStyleSheet(f"QFrame#row {{ border: 1px solid {LINE}; border-radius: 12px; background: {SURFACE_RGBA}; }}"
                           f"QFrame#row:hover {{ background: {HOVER_RGBA}; border-color: {GOLD_DIM}; }} QLabel {{ background: transparent; border: none; }}")
        self.setFixedHeight(84)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(16)
        ic = IconLabel(56)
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
        tags = "&nbsp;&nbsp;&nbsp;".join(f"<span style='color:{FRAME[x] if x != 'pacman' else PARCH_DIM}'>{'●' if x == pkg.source else '○'}</span> {SRC_NAME[x]}" for x in app.sources)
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


PAGE_WIDTH = 1080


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
        side = max(24, (e.size().width() - PAGE_WIDTH) // 2)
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
ANSI_COLORS = {30: "#555555", 31: "#e06c75", 32: "#7fae6a", 33: "#e5c07b", 34: "#61afef", 35: "#c678dd", 36: "#56b6c2", 37: "#d8cdb8",
               90: "#7a6f63", 91: "#ff8a94", 92: "#9fd18a", 93: "#f0d594", 94: "#8ec5ff", 95: "#dba0ee", 96: "#7fd3df", 97: "#f5ecda"}


class PtyReader(QThread):
    data = pyqtSignal(bytes)
    ended = pyqtSignal(int)

    def __init__(self, argv):
        super().__init__()
        self.argv = argv
        self.master, slave = pty.openpty()
        fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 110, 0, 0))
        env = dict(os.environ, TERM="xterm-256color", LANG=os.environ.get("LANG", "C.UTF-8"))
        self.proc = subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave, close_fds=True, start_new_session=True, env=env)
        os.close(slave)

    def run(self):
        while True:
            try:
                chunk = os.read(self.master, 4096)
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

    def __init__(self):
        super().__init__(strong=True)
        self.setMinimumHeight(150)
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
        clr.clicked.connect(lambda: self.view.clear())
        head.addWidget(self.stop_btn)
        head.addWidget(clr)
        v.addLayout(head)
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(5000)
        self.view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        v.addWidget(self.view, 1)
        self.input = QLineEdit()
        self.input.setObjectName("cmd")
        self.input.setPlaceholderText("Type here to answer a prompt, or run any command…")
        self.input.returnPressed.connect(self.submit)
        v.addWidget(self.input)
        self.say("Sunshine Store terminal. Installs and removals show up here.\n", "#8a8f99")

    # ---- output
    def _reset_fmt(self):
        self._fmt = QTextCharFormat()
        self._fmt.setForeground(QColor("#d8d8d2"))

    def say(self, text: str, color: str = ""):
        old = QTextCharFormat(self._fmt)
        if color:
            self._fmt.setForeground(QColor(color))
        self.feed(text)
        self._fmt = old

    def feed(self, text: str):
        cur = self.view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        pos = 0
        for m in ANSI_RE.finditer(text):
            self._emit_plain(cur, text[pos:m.start()])
            pos = m.end()
            if m.group(2) == "m":
                self._sgr(m.group(1))
            elif m.group(2) in ("K", "J") or (m.group(2) == "G"):
                self._clear_line(cur)
        self._emit_plain(cur, text[pos:])
        self.view.setTextCursor(cur)
        self.view.ensureCursorVisible()

    def _clear_line(self, cur):
        cur.setPosition(self._line_start)
        cur.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        cur.removeSelectedText()

    def _emit_plain(self, cur, s: str):
        buf = ""
        def flush():
            nonlocal buf
            if buf:
                cur.insertText(buf, self._fmt)
                buf = ""
        for ch in s:
            if ch == "\r":
                flush()
                self._cr = True                   # cursor returns to column 0; text that follows overwrites the line
            elif ch == "\n":
                flush()
                self._cr = False
                cur.insertText("\n", self._fmt)
                self._line_start = cur.position()
            elif ch == "\x08":
                flush()
                cur.deletePreviousChar()
            elif ch >= " " or ch == "\t":
                if self._cr:
                    flush()
                    self._clear_line(cur)
                    self._cr = False
                buf += ch
        flush()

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
                self._fmt.setForeground(QColor("#d8d8d2"))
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

    def run(self, argv: list, title: str = "", on_finished=None) -> bool:
        if self.busy:
            self.say("\nAnother task is still running. Wait for it or press Stop.\n", "#e5c07b")
            return False
        self._cb = on_finished
        self.stopped = False
        self.title.setText(title)
        self.say("\n$ " + " ".join(argv) + "\n", "#e8c98e")
        try:
            self.reader = PtyReader(argv)
        except OSError as e:
            self.say(f"Could not start: {e}\n", "#e06c75")
            self.reader = None
            return False
        self.reader.data.connect(lambda b: self.feed(b.decode(errors="replace")))
        self.reader.ended.connect(self._ended)
        self.reader.start()
        self.stop_btn.setEnabled(True)
        return True

    def _ended(self, code: int):
        r, self.reader = self.reader, None
        self.stop_btn.setEnabled(False)
        self.say(("\n✔ Finished" if code == 0 else f"\n✘ Stopped with exit code {code}") + "\n", "#7fb36b" if code == 0 else "#e06c75")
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
            shell = os.environ.get("SHELL", "/bin/bash")
            self.run([shell, "-c", text], "your command")

    def stop(self):
        if self.reader:
            self.stopped = True
            self.say("\n^C\n", "#e5c07b")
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
        for i, col in enumerate((brand, t["accent"], txt)):
            p.setBrush(qcolor(col))
            p.setPen(QPen(qcolor(txt, 60), 1))
            p.drawEllipse(card.x() + 8 + i * 22, card.y() + 9, 18, 18)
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
        gl = QHBoxLayout(grid)
        gl.setContentsMargins(0, 0, 0, 0)
        cols = [QVBoxLayout(), QVBoxLayout(), QVBoxLayout(), QVBoxLayout()]
        for c in cols:
            gl.addLayout(c)
        for i, (iid, emoji, label, _, _) in enumerate(bk.INTERESTS):
            b = QPushButton(f"{emoji}\n{label}".replace("&", "&&"))
            b.setObjectName("choice")
            b.setCheckable(True)
            b.setMinimumHeight(84)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.choices[iid] = b
            cols[i % 4].addWidget(b)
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

    def __init__(self, apps: list, order, start: int = 0):
        super().__init__(strong=True)
        self.apps, self.order, self.index = apps, order, start % len(apps)
        self.setFixedHeight(230)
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
        ic = IconLabel(128)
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
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, qcolor(mix(VOID2, GOLD, 0.30), 240))
        g.setColorAt(1, qcolor(mix(VOID, CHERRY, 0.25), 240))
        p.setBrush(g)
        p.setPen(QPen(qcolor(GOLD, 80), 1))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 18, 18)

    def mousePressEvent(self, e):
        self.opened.emit(self.apps[self.index])


TILE_COLORS = {"web": "#2f7fd0", "media": "#a347ba", "games": "#2f9e63", "create": "#d1662b", "study": "#b8912a",
               "code": "#4a5fc1", "science": "#1f949a", "tools": "#68737d"}


class CategoryTile(QPushButton):
    def __init__(self, iid: str, emoji: str, label: str):
        super().__init__(f"{emoji}  {label}".replace("&", "&&"))   # a lone & is a Qt shortcut mark
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(76)
        base = TILE_COLORS.get(iid, "#68737d")
        self.setStyleSheet(
            f"QPushButton {{ border: none; border-radius: 14px; color: white; font-size: 15px; font-weight: 700;"
            f" background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {mix(base, '#ffffff', 0.10)}, stop:1 {mix(base, '#000000', 0.30)}); }}"
            f"QPushButton:hover {{ background: {base}; }}")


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
        l = QLabel(text)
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
            v.addWidget(lbl("Prefer the terminal? Run this instead of pressing Install.", "dim", wrap=True))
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
                b = QPushButton(f"{SRC_NAME[s]}   ·   {app.items[s].name} {app.items[s].version}")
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
        self.queue_btn = QPushButton()
        self.queue_btn.setObjectName("queue")
        self.queue_btn.clicked.connect(self.queue_current)
        act.addWidget(self.queue_btn)
        act.addSpacing(12)
        self.rm = QPushButton("Uninstall")
        self.rm.setObjectName("danger")
        self.rm.clicked.connect(lambda: self.store.run(self.pkg, remove=True))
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
        side = max(24, (e.size().width() - PAGE_WIDTH) // 2)
        self.layout().setContentsMargins(side, 14, side, 14)

    # ---- content
    def show_app(self, app: bk.App, pkg: bk.Pkg | None = None):
        self.app = app
        self.pkg = pkg or app.pick(self.store.order)
        self._removal = False
        p = self.pkg
        self.icon.set_app(app, p)
        self.kind.setText(SRC_KIND[p.source].upper() + ("  ·  INSTALLED" if p.installed else ""))
        self.title.setText(p.label)
        self.fill_meta()
        while self.pills.count():
            w = self.pills.takeAt(0).widget()
            if w:
                w.deleteLater()
        for s in app.sources:
            pb = QPushButton(SRC_NAME[s] + ("  ✔" if app.items[s].installed else ""))
            pb.setObjectName("pill")
            pb.setCheckable(True)
            pb.setChecked(s == p.source)
            col = GREEN if app.items[s].installed else FRAME[s]
            pb.setStyleSheet(f"QPushButton#pill {{ border-color: {col}; }} QPushButton#pill:checked {{ background: {OVERLAY_H}; color: {col}; border-width: 2px; }}")
            pb.clicked.connect(lambda _, s=s: self.show_app(app, app.items[s]))
            self.pills.addWidget(pb)
        self.pills.addStretch(1)
        self.btn.setText("Open" if p.source == "wine" else ("Reinstall" if p.installed else "Get"))
        self.rm.setText("Remove from menu" if p.source == "wine" else "Uninstall")
        self.rm.setVisible(p.installed)
        self.sync_queue()
        self.tab(0)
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

    def queue_current(self):
        self.store.toggle_queue(self.pkg, remove=self.pkg.installed)
        self.sync_queue()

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
            self.store.run(self.pkg)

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
            self.body.v.addWidget(lbl("  ·  ".join(SRC_NAME[s] + (" ✔" if a.items[s].installed else "") for s in a.sources), "dim"))
        elif i == 1:
            self.body.v.addWidget(lbl("Release, -bin and -git builds of this app in the AUR.", "dim"))
            self.body.message("Looking…")
            spawn(bk.related, a.key, on_done=self.related_ready)
        elif i == 2:
            self.body.v.addWidget(lbl("Clients, plugins and forks of this app, and what it is a client or fork of.", "dim", wrap=True))
            self.body.message("Looking…")
            spawn(bk.related_software, a.key, a.label, on_done=self.software_ready)
        else:
            rows = [("Package", p.name), ("Source", SRC_NAME[p.source] + (f" ({p.repo})" if p.repo else "")), ("Version", p.version),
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
        row = QHBoxLayout()
        row.addWidget(lbl("Run with", "dim"))
        combo = QComboBox()
        for r in windows.runners() or ["wine"]:
            combo.addItem({"wine": "Wine", "proton": "Proton (umu-launcher)"}[r], r)
        row.addWidget(combo)
        row.addStretch(1)
        v.addLayout(row)
        v.addWidget(lbl("Each program gets its own Wine prefix, so one app can never break another.", "muted", wrap=True))
        v.addWidget(CopyBox(" ".join(windows.install_argv(exe, combo.currentData() or "wine")), self.store))
        btns = QHBoxLayout()
        go = QPushButton("Install")
        go.setObjectName("primary")
        go.clicked.connect(lambda: (self.store.install_windows(exe, combo.currentData() or "wine"), p.deleteLater()))
        add = QPushButton("Already installed: just add it to the menu")
        add.setObjectName("pill")
        add.clicked.connect(lambda: (self.store.install_windows(exe, combo.currentData() or "wine", add_only=True), p.deleteLater()))
        no = QPushButton("Cancel")
        no.clicked.connect(p.deleteLater)
        btns.addWidget(go)
        btns.addWidget(add)
        btns.addStretch(1)
        btns.addWidget(no)
        v.addLayout(btns)
        self.slot.addWidget(p)


class Settings(QScrollArea):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        self.setWidget(inner)
        outer = QVBoxLayout(inner)
        outer.setContentsMargins(32, 8, 32, 24)
        outer.setSpacing(14)
        outer.addWidget(lbl("PREFERENCES", "step"))
        outer.addWidget(lbl("Settings", "h2"))

        pa = Panel()
        v = QVBoxLayout(pa)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(lbl("Appearance", "h3"))
        v.addWidget(lbl("Pick a look; it applies right away. The Sunshine themes come from your wallpapers, the others are palettes from the Ingama Textil theme set.", "dim", wrap=True))
        flow = SwatchFlow()
        custom = store.cfg.get("custom_theme")
        for t in ([custom] if custom else []) + themes.THEMES:
            sw = Swatch(t)
            sw.clicked.connect(lambda _, t=t: store.set_theme(t["id"], t if t.get("id") == "custom" else None))
            flow.add(sw)
        v.addWidget(flow)
        wp = QPushButton("🖼  Build a theme from a wallpaper…")
        wp.setFixedWidth(300)
        wp.clicked.connect(store.theme_from_wallpaper)
        v.addWidget(wp, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addWidget(pa)

        p1 = Panel()
        v = QVBoxLayout(p1)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(lbl("Fast search catalog", "h3"))
        v.addWidget(lbl("The store keeps a local copy of every app list so searches are instant. A small background service keeps it fresh: "
                        "every 5 hours of active use, or every 36 hours in total, whichever comes first.", "dim", wrap=True))
        self.svc = QCheckBox("Keep the catalog fresh in the background")
        self.svc.setChecked(bk.service_enabled())
        self.svc.toggled.connect(self.toggle_service)
        v.addWidget(self.svc)
        self.summary = lbl(bk.catalog_summary(), "muted")
        v.addWidget(self.summary)
        self.srcs = lbl("", "muted", wrap=True)
        v.addWidget(self.srcs)
        r = QHBoxLayout()
        self.refresh_btn = QPushButton("Refresh now")
        self.refresh_btn.clicked.connect(store.refresh_catalog)
        self.refresh_msg = lbl("", "muted")
        r.addWidget(self.refresh_btn)
        r.addWidget(self.refresh_msg, 1)
        v.addLayout(r)
        outer.addWidget(p1)

        p2 = Panel()
        v = QVBoxLayout(p2)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(lbl("Where apps come from", "h3"))
        v.addWidget(lbl("When the same app is available from several places, this is the order the store picks from.", "dim", wrap=True))
        self.order = QComboBox()
        for k, label in bk.ORDER_LABELS.items():
            self.order.addItem(label, k)
        self.order.setCurrentIndex(max(0, list(bk.ORDER_LABELS).index(store.cfg.get("order", "aur-first"))))
        self.order.currentIndexChanged.connect(self.set_order)
        v.addWidget(self.order)
        outer.addWidget(p2)

        p2b = Panel()
        v = QVBoxLayout(p2b)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(lbl("Terminal", "h3"))
        v.addWidget(lbl("Installs and removals run in the terminal at the bottom of the window, so you can see exactly what happens.", "dim", wrap=True))
        self.auto_term = QCheckBox("Open the terminal automatically when something installs")
        self.auto_term.setChecked(store.cfg.get("auto_terminal", True))
        self.auto_term.toggled.connect(lambda on: (store.cfg.__setitem__("auto_terminal", on), bk.save_config(store.cfg)))
        v.addWidget(self.auto_term)
        outer.addWidget(p2b)

        pq = Panel()
        v = QVBoxLayout(pq)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(lbl("Password and downloads", "h3"))
        v.addWidget(lbl("Your password is never stored. With this on, the system's own authorisation service remembers that you approved "
                        "the store for a few minutes. AUR builds may still ask again, because the AUR helper asks on its own.", "dim", wrap=True))
        self.remember = QCheckBox("Keep my authorisation for a few minutes")
        self.remember.setChecked(store.cfg.get("remember_auth", True) and actions.helper_ready())
        self.remember.setEnabled(actions.helper_ready())
        if not actions.helper_ready():
            self.remember.setToolTip("Available when the store is installed as a package.")
        self.remember.toggled.connect(lambda on: self.set_flag("remember_auth", on))
        v.addWidget(self.remember)
        self.fetch_icons = QCheckBox("Find missing icons (may download small packages, up to 30 MB each)")
        self.fetch_icons.setChecked(store.cfg.get("fetch_icons", True))
        self.fetch_icons.toggled.connect(lambda on: (self.set_flag("fetch_icons", on), setattr(icon_service(), "download", on), icon_service().known.clear()))
        v.addWidget(self.fetch_icons)
        outer.addWidget(pq)

        p3 = Panel()
        v = QVBoxLayout(p3)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(lbl("Your interests", "h3"))
        v.addWidget(lbl("Choose again what the Home page highlights.", "dim"))
        b = QPushButton("Change interests…")
        b.setFixedWidth(200)
        b.clicked.connect(store.show_onboarding)
        v.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addWidget(p3)
        outer.addStretch(1)

    def set_flag(self, key, on):
        self.store.cfg[key] = on
        bk.save_config(self.store.cfg)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        side = max(24, (e.size().width() - 880) // 2)
        self.widget().layout().setContentsMargins(side, 16, side, 24)

    def toggle_service(self, on):
        if not bk.set_service(on):
            self.svc.blockSignals(True)
            self.svc.setChecked(not on)
            self.svc.blockSignals(False)
            self.store.toast("Could not change the background service here (is the store installed system-wide?).")
        else:
            self.store.toast("Background catalog updates " + ("enabled." if on else "disabled."))

    def set_order(self, i):
        key = self.order.itemData(i)
        self.store.cfg["order"] = key
        bk.save_config(self.store.cfg)
        self.store.order = bk.ORDERS[key]
        self.store.toast("Source order saved.")

    def refresh_summary(self):
        self.summary.setText(bk.catalog_summary())
        col = {"available": GREEN, "stale": GOLD_B, "unavailable": MUTED}
        self.srcs.setText("<br>".join(f"<span style='color:{col.get(st, MUTED)}'>●</span> {txt}" for st, txt in bk.source_lines()))


# ---------------------------------------------------------------------------------------------- main window
class Store(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sunshine Store")
        self.resize(1240, 800)
        self.cfg = bk.load_config()
        self.order = bk.ORDERS.get(self.cfg.get("order", "aur-first"), bk.DEFAULT_ORDER)
        self.procs, self._results, self._query = [], [], ""
        self._src_on = {s for s in self.cfg.get("sources", list(bk.SOURCES)) if s in bk.SOURCES} or set(bk.SOURCES)
        self._building = False
        self._gen, self._gen_seen_at, self._first_build, self._ticks = index.generation(), time.time(), False, 0
        self._rel_open: set = set()
        self._was_running = False

        self.chain = None                           # the steps being run, if any
        self.queue = [actions.Change(**c) for c in self.cfg.get("queue", []) if isinstance(c, dict)]
        icon_service().download = self.cfg.get("fetch_icons", True)

        main = QVBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        header = QFrame()
        header.setObjectName("header")
        top = QHBoxLayout(header)
        top.setContentsMargins(14, 10, 14, 10)
        top.setSpacing(8)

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
        self.search_btn = round_button("🔍", "Search (Ctrl+F)", True)
        self.search_btn.setChecked(True)
        left = QHBoxLayout()
        left.setSpacing(8)
        left.addWidget(self.back_btn)
        left.addWidget(self.search_btn)
        left.addStretch(1)

        switcher = QFrame()
        switcher.setObjectName("switcher")
        sw = QHBoxLayout(switcher)
        sw.setContentsMargins(4, 4, 4, 4)
        sw.setSpacing(2)
        self.nav = {}
        for key, label in (("home", "Explore"), ("installed", "Installed"), ("updates", "Updates"), ("windows", "Windows")):
            b = QPushButton(label)
            b.setObjectName("view")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, k=key: self.go(k))
            sw.addWidget(b)
            self.nav[key] = b

        right = QHBoxLayout()
        right.setSpacing(8)
        right.addStretch(1)
        self.queue_nav = QPushButton("Queue")
        self.queue_nav.setObjectName("queue")
        self.queue_nav.setCheckable(True)
        self.queue_nav.clicked.connect(lambda: self.go("queue"))
        right.addWidget(self.queue_nav)
        self.update_btn = QPushButton("⟳  Update all")
        self.update_btn.setObjectName("update")
        self.update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_btn.setToolTip("Update system packages, AUR and Flatpak apps in one go (runs in the terminal below)")
        self.update_btn.clicked.connect(self.full_update)
        right.addWidget(self.update_btn)
        self.nav["settings"] = round_button("⚙", "Settings", True)
        self.nav["settings"].clicked.connect(lambda: self.go("settings"))
        right.addWidget(self.nav["settings"])
        top.addLayout(left, 1)
        top.addWidget(switcher)
        top.addLayout(right, 1)
        main.addWidget(header)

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

        self.pillbar = QHBoxLayout()
        self.pillbar.setContentsMargins(32, 6, 32, 4)
        self.pill_w = QWidget()
        self.pill_w.setLayout(self.pillbar)
        self.pill_w.hide()
        main.addWidget(self.pill_w)
        self.status = lbl("", "muted", align=Qt.AlignmentFlag.AlignCenter)
        main.addWidget(self.status)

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
        self.settings = Settings(self)
        self.detail = Detail(self)
        self.detail.back.connect(self.go_back)
        for w in (self.welcome, self.home, self.results, self.installed_page, self.windows_page, self.updates_page, self.queue_page,
                  self.category_page, self.settings, self.detail):
            self.stack.addWidget(w)
        self.stack.currentChanged.connect(self.page_changed)
        self.split = QSplitter(Qt.Orientation.Vertical)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(7)
        self.split.addWidget(self.stack)
        self.term = TerminalPanel()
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
        self.fill_legend()
        bar.insertWidget(0, self.legend)
        main.addLayout(bar)
        QShortcut(QKeySequence("Ctrl+`"), self, activated=lambda: self.term_btn.toggle())
        self.sync_queue_button()

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.timeout.connect(self.do_search)
        self._prev, self._category_prev = self.home, self.home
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
        QTimer.singleShot(7000, self.refresh_update_count)
        if not self.cfg.get("onboarded"):
            self.show_onboarding()
        else:
            self.go("home")

    # ---- painting
    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), qcolor(VOID))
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

    def fill_legend(self):
        c = FRAME
        dots = [("aur", "AUR"), ("pacman", "Pacman"), ("flatpak", "Flatpak"), ("appimage", "AppImage"), ("snap", "Snap"), ("wine", "Wine")]
        self.legend.setText("&nbsp;&nbsp;&nbsp;".join(f"<span style='color:{c[k]}'>●</span> {name}" for k, name in dots)
                            + f"&nbsp;&nbsp;&nbsp;<span style='color:{GREEN}'>●</span> Installed")
        self.legend.setStyleSheet("font-size: 10px;")

    def page_changed(self, _=0):
        page = self.stack.currentWidget()
        self.back_btn.setEnabled(page in (self.detail, self.category_page))
        # An app page and the first-run page have the window to themselves.
        self.search_bar.setVisible(self.search_btn.isChecked() and page not in (self.detail, self.welcome))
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

    def set_theme(self, tid, custom=None):
        t = theme_by_id(tid, custom or self.cfg.get("custom_theme"))
        apply_theme(t)
        QApplication.instance().setStyleSheet(build_qss())
        self.cfg["theme"] = tid
        if custom:
            self.cfg["custom_theme"] = custom
        bk.save_config(self.cfg)
        self.fill_legend()
        cur = self.stack.currentWidget()
        if cur is self.home:
            self.build_home()
        elif cur is self.installed_page:
            self.build_installed()
        elif cur is self.results and self._results:
            self.render_results(self._query)
        elif cur is self.detail and self.detail.app:
            self.detail.show_app(self.detail.app, self.detail.pkg)
        idx, was = self.stack.indexOf(self.settings), cur is self.settings
        self.stack.removeWidget(self.settings)
        self.settings.deleteLater()
        self.settings = Settings(self)
        self.stack.insertWidget(idx, self.settings)
        if was:
            self.stack.setCurrentWidget(self.settings)
        self.update()
        self.toast("Theme: " + t.get("label", tid))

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
        if self.stack.currentWidget() is not self.detail:
            self._prev = self.stack.currentWidget()
        self.detail.show_app(app)
        self.stack.setCurrentWidget(self.detail)

    def go_back(self):
        if self.stack.currentWidget() is self.detail:
            self.stack.setCurrentWidget(self._prev if self._prev is not self.detail else self.home)
        elif self.stack.currentWidget() is self.category_page:
            self.stack.setCurrentWidget(self._category_prev)

    def check_nav(self, key):
        for k, b in self.nav.items():
            b.setChecked(k == key)
        self.queue_nav.setChecked(key == "queue")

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
            self.term.say("catalog: " + m + "\n", "#8a8f99")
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
        def work(progress):                          # "Refresh now" forces a real check of every source
            return index.refresh(progress, force=not (first or quiet))
        spawn(work, on_done=done, on_progress=prog, with_progress=True)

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
        elif key == "queue":
            self.stack.setCurrentWidget(self.queue_page)
            self.build_queue()
        else:
            self.settings.refresh_summary()
            self.stack.setCurrentWidget(self.settings)

    def build_home(self):
        pg = self.home
        pg.clear()
        if not index.exists():
            pg.message("Preparing the app catalog…\nThis only happens once and takes a few seconds.")
            return
        pg.message("Loading your shelves…")
        ids = self.cfg.get("interests") or [i[0] for i in bk.INTERESTS[:3]]
        def work():
            shelves = [bk.interest_shelf(i, 9) for i in ids[:5]]
            return shelves, bk.trending_aur(9)
        spawn(work, on_done=self.home_ready)

    def home_ready(self, res):
        pg = self.home
        pg.clear()
        if isinstance(res, Exception):
            pg.message(f"Could not load the catalog: {res}")
            return
        shelves, trending = res
        feats = [a for t, apps in shelves for a in apps[:1]]
        if feats:
            hero = Hero(feats, self.order, datetime.date.today().toordinal())
            hero.opened.connect(self.open_app)
            pg.v.addWidget(hero)
        pg.v.addSpacing(12)
        pg.v.addWidget(lbl("Categories", "h2"))
        tiles = TileFlow()
        for iid, emoji, label, _names, _cats in bk.INTERESTS:
            tile = CategoryTile(iid, emoji, label)
            tile.clicked.connect(lambda _, i=iid: self.open_category(i))
            tiles.add(tile)
        pg.v.addWidget(tiles)
        for title, apps in shelves:
            if apps:
                pg.v.addSpacing(10)
                pg.v.addWidget(lbl(title, "h2"))
                pg.cards(apps, self.order, self.open_app)
        if trending:
            pg.v.addSpacing(10)
            pg.v.addWidget(lbl("🔥  Trending in the AUR", "h2"))
            pg.cards(trending, self.order, self.open_app)
        pg.end()

    def open_category(self, iid):
        self._category_prev = self.stack.currentWidget()
        pg = self.category_page
        pg.clear()
        pg.message("Loading…")
        self.stack.setCurrentWidget(pg)
        self.check_nav("")
        self._category = iid

        def done(res):
            if self._category != iid:
                return
            pg.clear()
            if isinstance(res, Exception):
                pg.message(f"Could not load this category: {res}")
                return
            title, apps = res
            pg.heading(title, f"{len(apps)} picks")
            pg.cards(apps, self.order, self.open_app)
            pg.end()
        spawn(bk.interest_shelf, iid, 48, on_done=done)

    # ---- the queue
    def save_queue(self):
        self.cfg["queue"] = [dataclasses.asdict(c) for c in self.queue]
        bk.save_config(self.cfg)
        self.sync_queue_button()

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
        if any(c.key == change.key for c in self.queue):
            self.queue = [c for c in self.queue if c.key != change.key]
            self.toast("Taken out of the queue: " + change.label)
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
        pg.heading("Queue", "Collect what you want to change, then apply it in one go. Packages that need your password are "
                   "installed together, so you are asked once for them.")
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
            line.addWidget(lbl(f"{SRC_NAME[change.source]}  ·  {change.ref}", "muted"), 1)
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

        def finish():
            self.chain = None
            bk.refresh_installed()
            on_done(failed)

        def next_step():
            if not self.chain:
                finish()
                return
            step = self.chain.pop(0)
            if not self.term.run(step.argv, step.title, on_finished=lambda code: ended(step, code)):
                failed.append(step)
                finish()
                return
            self.toast(step.title + "…")

        def ended(step, code):
            if code == 0:
                if step_done:
                    step_done(step)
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
        pg.heading("Updates", "One button updates the system, the AUR and Flatpak together. The terminal below shows everything that happens.", "KEEP IT FRESH")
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
            pg.heading("Updates", "One button updates the system, the AUR and Flatpak together. The terminal below shows everything that happens.", "KEEP IT FRESH")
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
                for title, key in (("System packages", "pacman"), ("AUR packages", "aur"), ("Flatpak apps", "flatpak")):
                    items = res.get(key, [])
                    if items:
                        pg.v.addWidget(lbl(f"{title}  ·  {len(items)}", "h3"))
                        box = lbl("\n".join(items[:60]) + ("\n…" if len(items) > 60 else ""), "dim")
                        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                        box.setStyleSheet("font-family: monospace; font-size: 12px;")
                        pg.v.addWidget(box)
                self._updates = res
                self.nav["updates"].setText("Updates" + (f"  {total}" if total else ""))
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
        t0 = datetime.datetime.now()
        def fin(res):
            if q != self._query:
                return
            ms = (datetime.datetime.now() - t0).total_seconds() * 1000
            self.show_results(q, res, ms)
            self.start_snap(q)
        spawn(bk.search_all, q, on_done=fin)

    def start_snap(self, q):
        """Snap Store results arrive after the local ones are on screen (a live request must never delay the catalogue)."""
        if not shutil.which("snap"):
            return
        def fin(extra):
            if q != self._query or isinstance(extra, Exception) or not extra or not isinstance(self._results, list):
                return
            by_key = {a.key: a for a in self._results}
            for k, p in extra:
                a = by_key.get(k)
                if a is None:
                    a = by_key[k] = bk.App(k)
                    self._results.append(a)
                a.items.setdefault("snap", p)
            self._keep_scroll(lambda: self.render_results(q))
        spawn(bk.snap_extra, q, [], on_done=fin)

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
            b = QPushButton(f"{SRC_NAME[s]}  {counts[s]}")
            b.setObjectName("pill")
            b.setCheckable(True)
            b.setChecked(s in self._src_on)
            col = FRAME[s]
            b.setStyleSheet(f"QPushButton#pill:checked {{ border-color: {col}; color: {col}; background: {rgba(col, 0.12)}; }}")
            b.setToolTip("Click to include or leave out " + SRC_NAME[s])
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
            self.nav["updates"].setText("Updates" + (f"  {n}" if n else ""))
            self.update_btn.setText("⟳  Update all" + (f"  ({n})" if n else ""))
        spawn(bk.list_updates, on_done=done)

    # ---- Windows apps (Wine / Proton)
    def install_windows(self, exe, runner="wine", add_only=False):
        if add_only:
            path = windows.add_to_menu(exe, runner=runner)
            bk.refresh_installed()
            self.toast("Added to the menu: " + os.path.basename(path))
            self.go("windows")
            return
        if self.cfg.get("auto_terminal", True):
            self.term_btn.setChecked(True)
        argv = windows.install_argv(exe, runner)
        def done(code):
            bk.refresh_installed()
            if windows.has_steam_shortcuts():
                self.term.run(windows.run_steam_shortcuts(), "Creating menu entries",
                              on_finished=lambda c: (bk.refresh_installed(), self.go("windows")))
            else:
                self.go("windows")
        self.term.run(argv, "Installing " + os.path.basename(exe), on_finished=done)
        self.toast("Installing " + os.path.basename(exe) + " with " + runner.title() + "…")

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
    app = QApplication(sys.argv)
    app.setDesktopFileName("sunshine-store")
    cfg0 = bk.load_config()
    tid = sys.argv[sys.argv.index("--theme") + 1] if "--theme" in sys.argv else cfg0.get("theme", themes.DEFAULT_THEME)
    apply_theme(theme_by_id(tid, cfg0.get("custom_theme")))
    app.setStyleSheet(build_qss())
    app.setFont(QFont("Inter", 10))
    w = Store()
    if "--size" in sys.argv:
        sw, sh = sys.argv[sys.argv.index("--size") + 1].split("x")
        w.resize(int(sw), int(sh))
    w.show()
    if "--shot" in sys.argv:                          # test helper
        arg = lambda k, d="": sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d  # noqa: E731
        out, page, q = arg("--shot"), arg("--page", "home"), arg("--query")
        def setup():
            w.cfg.setdefault("interests", ["games", "create", "media"]) if page != "onboarding" else None
            if page == "onboarding":
                w.show_onboarding()
            elif page == "settings":
                w.go("settings")
            elif page == "queue":
                w.queue = [actions.Change("pacman", "htop", "htop"), actions.Change("flatpak", "com.spotify.Client", "Spotify"),
                           actions.Change("aur", "netflix", "Netflix"), actions.Change("pacman", "nano", "nano", True)]
                w.sync_queue_button()
                w.save_queue = lambda: w.sync_queue_button()
                w.go("queue")
            elif page == "category":
                w.open_category("games")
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
    sys.exit(main())
