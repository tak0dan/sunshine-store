# SPDX-License-Identifier: GPL-3.0-or-later
"""Skins: what makes a "world" theme more than a palette.

A skin has a backdrop (drawn behind everything), a shape for cards, panels and category tiles,
and its own style sheet details and heading fonts. The drawing code here is original; some worlds
show a supplied wallpaper (art/<skin>.jpg) instead of their drawn backdrop. These themes are
unofficial and only inspired by the games, bands and projects they are named after: no logos or
fonts of theirs are included.

Fonts are looked up on the computer; when one is missing, the next in the list is used.
"""
from __future__ import annotations

import math
import os
import random
import time

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient


# ------------------------------------------------------------------------------------------------ painted art
# A world may have paintings. They are optional files: without them the world is drawn in code.
# Looked for in the user's own folder first, then next to the program, then in a source checkout.
def art_folders() -> list:
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local/share")
    here = os.path.dirname(os.path.abspath(__file__))
    return [os.environ.get("SUNSTORE_ART") or os.path.join(data, "sunshine-store", "art"),
            os.path.join(here, "art"), os.path.join(here, "..", "art")]


_art: dict = {}


def art_file(name: str, extension: str = "jpg") -> str:
    """The path of a theme asset, or "" when it is not there."""
    return next((p for f in art_folders() if os.path.isfile(p := os.path.join(f, f"{name}.{extension}"))), "")


def art(name: str) -> QPixmap | None:
    if name not in _art:
        path = art_file(name)
        pm = QPixmap(path) if path else QPixmap()
        _art[name] = None if pm.isNull() else pm
    return _art[name]


def art_place(pw: int, ph: int, w: int, h: int, keep: tuple | None = None) -> QRectF:
    """Where a pw x ph painting goes in a w x h window: it covers the window, centred and standing on
    its bottom edge. keep (left, top, right, bottom, as fractions of the painting) is never cropped:
    the crop moves to it, and a window too narrow or too wide for it gets the painting zoomed out."""
    zoom = max(w / pw, h / ph)
    if keep:
        x0, y0, x1, y1 = keep
        zoom = min(zoom, w / ((x1 - x0) * pw), h / ((y1 - y0) * ph))
    sw, sh = w / zoom, h / zoom                           # the window, in the painting's pixels
    left, top = (pw - sw) / 2, ph - sh
    if keep:
        left = max(min(left, x0 * pw), x1 * pw - sw)
        top = max(min(top, y0 * ph), y1 * ph - sh)
        left = min(max(left, 0), pw - sw) if sw <= pw else (pw - sw) / 2
        top = min(max(top, 0), ph - sh) if sh <= ph else (ph - sh) / 2
    return QRectF(-left * zoom, -top * zoom, pw * zoom, ph * zoom)


def paint_art(p: QPainter, picture: QPixmap, w: int, h: int, edge: int, middle: int, shade: str,
              keep: tuple | None = None) -> None:
    """The painting behind everything. The middle and the sides are dimmed towards the theme's
    background by each world's own amounts."""
    place = art_place(picture.width(), picture.height(), w, h, keep)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    if place.width() < w - 0.5 or place.height() < h - 0.5:     # zoomed out: carry on the painting's edge colour
        p.fillRect(QRectF(0, 0, w, h), picture.copy(0, 0, 1, 1).toImage().pixelColor(0, 0))
    if place.width() < picture.width():                         # averaged when shrinking, so thin lettering survives
        picture = picture.scaled(round(place.width()), round(place.height()), Qt.AspectRatioMode.IgnoreAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
    p.drawPixmap(place, picture, QRectF(picture.rect()))
    veil = QLinearGradient(0, 0, w, 0)
    for at, alpha in ((0.0, edge), (0.13, edge), (0.27, middle), (0.73, middle), (0.87, edge), (1.0, edge)):
        veil.setColorAt(at, C(shade, alpha))
    p.fillRect(QRectF(0, 0, w, h), veil)
    top = QLinearGradient(0, 0, 0, 150)                   # the header has to stay readable over any sky
    top.setColorAt(0, C(shade, 150))
    top.setColorAt(1, C(shade, 0))
    p.fillRect(QRectF(0, 0, w, 150), top)


def C(color: str, alpha: int = 255) -> QColor:
    c = QColor(color)
    c.setAlpha(max(0, min(255, int(alpha))))
    return c


def _lum(color: str) -> float:
    c = QColor(color)
    def channel(value: int) -> float:
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    return 0.2126 * channel(c.red()) + 0.7152 * channel(c.green()) + 0.0722 * channel(c.blue())


def _mix(a: str, b: str, amount: float) -> str:
    low, high = QColor(a), QColor(b)
    f = max(0.0, min(1.0, amount))
    return QColor(round(low.red() * (1 - f) + high.red() * f),
                  round(low.green() * (1 - f) + high.green() * f),
                  round(low.blue() * (1 - f) + high.blue() * f)).name()


def _polygon(points) -> QPainterPath:
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
    path.closeSubpath()
    return path


def _fill(p, path, brush, pen=None):
    p.setBrush(brush)
    p.setPen(pen if pen is not None else Qt.PenStyle.NoPen)
    p.drawPath(path)


def _line(p, color, width, *xy, style=Qt.PenStyle.SolidLine):
    pen = QPen(color, width, style)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.drawLine(QPointF(xy[0], xy[1]), QPointF(xy[2], xy[3]))


def _glow(p, x, y, radius, color, alpha):
    g = QRadialGradient(x, y, radius)
    g.setColorAt(0, C(color, alpha))
    g.setColorAt(1, C(color, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawEllipse(QPointF(x, y), radius, radius)


def _dots(p, rng, w, h, color, count, size, alpha, top=0.0, bottom=1.0):
    p.setPen(Qt.PenStyle.NoPen)
    for _ in range(count):
        p.setBrush(C(color, rng.randint(alpha[0], alpha[1])))
        s = rng.uniform(*size)
        p.drawEllipse(QPointF(rng.uniform(0, w), rng.uniform(h * top, h * bottom)), s, s)


def _ridge(p, rng, w, h, base, height, color, step=90):
    """A mountain ridge across the window."""
    points, x = [(0, h)], 0.0
    while x < w + step:
        points.append((x, h * base - rng.uniform(0.15, 1.0) * height))
        x += rng.uniform(step * 0.6, step * 1.4)
        points.append((x, h * base - rng.uniform(0.0, 0.25) * height))
        x += rng.uniform(step * 0.4, step)
    points.append((w + step, h))
    _fill(p, _polygon(points), color)


def _pines(p, rng, w, h, base, tall, color, count):
    for _ in range(count):
        x, t = rng.uniform(0, w), rng.uniform(tall * 0.45, tall)
        y = h * base + rng.uniform(-6, 14)
        for tier in range(3):
            top = y - t + tier * t * 0.24
            half = t * (0.14 + tier * 0.065)
            _fill(p, _polygon([(x, top), (x + half, top + t * 0.40), (x - half, top + t * 0.40)]), color)
        p.fillRect(QRectF(x - t * 0.03, y - t * 0.18, t * 0.06, t * 0.2), color)


def _relic(p, kind: str, x: float, y: float, size: float, color: str, accent: str) -> None:
    """Small original vector studies of the named game items; never copied game art."""
    p.save()
    p.setOpacity(.27)
    p.translate(x - size / 2, y - size / 2)
    p.scale(size / 100, size / 100)
    ink, glint = C(color), C(accent)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(ink, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if kind == "relic-chip":
        p.drawRoundedRect(QRectF(25, 20, 50, 60), 7, 7)
        p.drawRoundedRect(QRectF(34, 30, 32, 40), 3, 3)
        for n in (30, 43, 56, 69):
            p.drawLine(QPointF(n, 12), QPointF(n, 20)); p.drawLine(QPointF(n, 80), QPointF(n, 88))
        p.setPen(QPen(glint, 2)); p.drawEllipse(QPointF(50, 50), 8, 8)
    elif kind == "wolf-medallion":
        p.drawEllipse(QRectF(19, 17, 62, 66))
        _fill(p, _polygon([(29, 41), (32, 22), (45, 33), (55, 33), (68, 22), (71, 41), (64, 69), (50, 79), (36, 69)]), Qt.BrushStyle.NoBrush, QPen(ink, 3))
        p.drawLine(QPointF(36, 48), QPointF(45, 51)); p.drawLine(QPointF(55, 51), QPointF(64, 48))
        p.drawLine(QPointF(44, 64), QPointF(50, 68)); p.drawLine(QPointF(56, 64), QPointF(50, 68))
    elif kind == "hammer":
        p.setPen(QPen(ink, 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(QPointF(39, 43), QPointF(70, 79))
        p.setPen(QPen(glint, 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(QPointF(27, 24), QPointF(68, 24))
        p.drawLine(QPointF(35, 18), QPointF(35, 32)); p.drawLine(QPointF(61, 18), QPointF(61, 32))
    elif kind == "diamond-pickaxe":
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(ink)
        for bx, by in ((22, 18), (34, 18), (46, 18), (58, 18), (70, 18), (70, 30), (58, 30),
                       (46, 30), (34, 30), (34, 42), (46, 42), (46, 54), (58, 54), (58, 66), (70, 66), (70, 78)):
            p.drawRect(QRectF(bx, by, 11, 11))
    elif kind == "vegvisir":
        p.drawEllipse(QRectF(16, 16, 68, 68)); p.drawEllipse(QRectF(42, 42, 16, 16))
        for n in range(8):
            a = math.tau * n / 8
            x1, y1 = 50 + math.cos(a) * 8, 50 + math.sin(a) * 8
            x2, y2 = 50 + math.cos(a) * 35, 50 + math.sin(a) * 35
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
            p.drawLine(QPointF(x2, y2), QPointF(x2 - math.cos(a - .45) * 10, y2 - math.sin(a - .45) * 10))
            p.drawLine(QPointF(x2, y2), QPointF(x2 - math.cos(a + .45) * 10, y2 - math.sin(a + .45) * 10))
    elif kind == "backpack":
        p.drawRoundedRect(QRectF(24, 28, 52, 58), 12, 12)
        p.drawRoundedRect(QRectF(36, 16, 28, 23), 8, 8)
        p.drawRoundedRect(QRectF(34, 48, 32, 22), 5, 5)
        p.drawLine(QPointF(50, 48), QPointF(50, 70)); p.drawLine(QPointF(17, 45), QPointF(25, 70))
    p.restore()


# ------------------------------------------------------------------------------------------------ shapes
def chamfer(r: QRectF, cut: float) -> QPainterPath:
    return _polygon([(r.left() + cut, r.top()), (r.right(), r.top()), (r.right(), r.bottom() - cut),
                     (r.right() - cut, r.bottom()), (r.left(), r.bottom()), (r.left(), r.top() + cut)])


def rounded_path(r: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(r, radius, radius)
    return path


def leaf(r: QRectF, big: float, small: float) -> QPainterPath:
    """Two generous corners and two tight ones, opposite each other."""
    big = min(big, r.height() / 2)
    path = QPainterPath()
    path.moveTo(r.left() + big, r.top())
    path.lineTo(r.right() - small, r.top())
    path.quadTo(r.right(), r.top(), r.right(), r.top() + small)
    path.lineTo(r.right(), r.bottom() - big)
    path.quadTo(r.right(), r.bottom(), r.right() - big, r.bottom())
    path.lineTo(r.left() + small, r.bottom())
    path.quadTo(r.left(), r.bottom(), r.left(), r.bottom() - small)
    path.lineTo(r.left(), r.top() + big)
    path.quadTo(r.left(), r.top(), r.left() + big, r.top())
    return path


def rough(r: QRectF, rng, jitter: float, step: float = 26) -> QPainterPath:
    """A hand-torn rectangle."""
    points = []
    x = r.left()
    while x < r.right():
        points.append((x, r.top() + rng.uniform(0, jitter)))
        x += step
    y = r.top()
    while y < r.bottom():
        points.append((r.right() - rng.uniform(0, jitter), y))
        y += step
    x = r.right()
    while x > r.left():
        points.append((x, r.bottom() - rng.uniform(0, jitter)))
        x -= step
    y = r.bottom()
    while y > r.top():
        points.append((r.left() + rng.uniform(0, jitter), y))
        y -= step
    return _polygon(points)


class Look:
    """What a frame painter needs to know."""

    def __init__(self, theme: dict, hover=False, kind="card", index=0, tint="", radius=12):
        self.theme, self.hover, self.kind, self.index, self.tint, self.radius = theme, hover, kind, index, tint, radius

    def __getattr__(self, key):
        try:
            return self.theme[key]
        except KeyError:
            raise AttributeError(key) from None

    def body(self, alpha=232) -> QColor:
        if self.tint:
            c = C(self.tint, 240)
            return c.lighter(118) if self.hover else c
        c = C(self.surface, alpha)
        return c.lighter(122) if self.hover else c


# ------------------------------------------------------------------------------------------------ the skins
class Skin:
    heading: tuple = ()
    veil = (20, 150)                 # how much the painting is dimmed at the sides and in the middle
    keep: tuple | None = None        # the part of the painting no window shape may crop (see art_place)
    trim: tuple | None = None        # the part of the painting to use at all (left, top, right, bottom fractions)
    # Icons. A cozy world keeps them in full colour; every other world maps their shades onto three
    # theme colours. icon_edge controls the frame around the icon.
    cozy = False
    icon = ""                        # dark end of the tonal range; defaults to the theme surface
    icon_highlight = ""              # light end of the tonal range; defaults to the theme primary
    glitch = False                   # hovered frames are repainted several times a second (see Cyberpunk.frame)
    animation = ""                   # optional motion drawn only while a card is hovered
    icon_edge = ""                   # "" = the icon colour
    slots: dict = {}                 # category -> number of an item painting, for worlds that have them

    def slot_art(self, name: str, iid: str) -> QPixmap | None:
        number = self.slots.get(iid)
        return None if number is None else art(f"{name}-item-{number:02d}")
    upper = False
    italic = False
    letter = 0

    def backdrop(self, p: QPainter, w: int, h: int, t: dict, rng: random.Random) -> None:
        raise NotImplementedError

    def frame(self, p: QPainter, r: QRectF, look: Look) -> None:
        raise NotImplementedError

    def qss(self, t: dict) -> str:
        return ""

    def heading_qss(self, t: dict) -> str:
        family = ", ".join(f'"{f}"' for f in self.heading)
        rules = f"font-family: {family};" if family else ""
        rules += f" font-style: {'italic' if self.italic else 'normal'}; letter-spacing: {self.letter}px;"
        return f"QLabel#h1, QLabel#h2, QLabel#brand {{ {rules} }}"



class Cyberpunk(Skin):
    """Night-city neon: cut corners, hazard yellow, cyan ticks, scanlines and a perspective grid."""
    heading = ("Rajdhani", "Orbitron", "Oxanium", "Share Tech Mono", "Fira Sans Compressed", "DejaVu Sans Condensed")
    icon, icon_highlight, icon_edge = "#08090b", "#fcee0a", "#fcee0a"
    glitch = True
    veil = (112, 176)
    upper, letter = True, 3

    def backdrop(self, p, w, h, t, rng):
        # Fully opaque background
        p.fillRect(0, 0, w, h, C("#080b16", 255))

        # Neon glows
        _glow(p, w * 0.85, h * 0.1, w * 0.45, "#ff2a6d", 255)
        _glow(p, w * 0.05, h * 0.75, w * 0.4, "#00f0ff", 255)

        horizon = h * 0.62

        # Perspective grid
        for i in range(-14, 15):
            _line(p, C("#00f0ff", 255), 1,
                  w / 2 + i * 26, horizon,
                  w / 2 + i * w * 0.14, h)

        # Horizontal grid
        y, gap = horizon, 5.0
        while y < h:
            _line(p, C("#ff2a6d", 255), 1, 0, y, w, y)
            y += gap
            gap *= 1.32

        # Scanlines
        for y in range(0, h, 4):
            p.fillRect(0, y, w, 1, C("#000000", 255))

        # Glitch bars
        for _ in range(26):
            p.fillRect(
                QRectF(
                    rng.uniform(0, w),
                    rng.uniform(0, h),
                    rng.uniform(14, 150),
                    rng.choice((2, 3, 6))
                ),
                C(rng.choice(("#fcee0a", "#00f0ff", "#ff2a6d")), 255)
            )

        # Relic
        _relic(p, "relic-chip", w * .90, h * .22,
               min(w, h) * .19, "#00f0ff", "#fcee0a")

    def frame(self, p, r, k):
        cut = 16 if k.kind != "panel" else 26
        body = r.adjusted(1, 1, -1, -1)
        _fill(p, chamfer(body, cut), k.body(255), QPen(C("#00f0ff" if k.hover else "#fcee0a", 255), 2 if k.hover else 1))
        # Night City UI furniture, the same at both cut corners (top left, and mirrored at bottom right):
        # a solid wedge in the cut-off corner, a rail along the edge ending in a block, a bar down the side
        # with data ticks below it. Yellow leads and cyan trails; hovering swaps them.
        lead, trail = ("#00f0ff", "#fcee0a") if k.hover else ("#fcee0a", "#00f0ff")
        span = min(64.0, body.width() * 0.22)
        bar = min(26.0, body.height() / 3)

        def box(xa, ya, xb, yb):
            return QRectF(QPointF(xa, ya), QPointF(xb, yb)).normalized()

        for sx, x0, y0 in ((1, body.left(), body.top()), (-1, body.right(), body.bottom())):
            sy = sx
            wedge = cut - 7
            _fill(p, _polygon([(x0, y0), (x0 + sx * wedge, y0), (x0, y0 + sy * wedge)]), C(lead, 255))
            rail_y = y0 + sy * 3
            _line(p, C(trail, 255), 2, x0 + sx * (cut + 4), rail_y, x0 + sx * (cut + 4 + span), rail_y)
            p.fillRect(box(x0 + sx * (cut + 8 + span), y0 + sy * 1.5, x0 + sx * (cut + 18 + span), y0 + sy * 4.5), C(lead, 255))
            p.fillRect(box(x0 + sx * 1, y0 + sy * (cut + 5), x0 + sx * 4, y0 + sy * (cut + 5 + bar)), C(lead, 255))
            for n in range(3):
                ty = y0 + sy * (cut + 9 + bar + n * 5)
                p.fillRect(box(x0 + sx * 1, ty, x0 + sx * 4, ty + sy * 2), C(trail, 230 - n * 50))
        if k.hover:
            self.glitch_burst(p, body, cut)

    @staticmethod
    def glitch_burst(p, body, cut):
        """A hacked display: in bursts, the outline splits into cyan and yellow, slices tear sideways and
        noise blocks flicker. A new picture about twelve times a second (the store repaints hovered frames)."""
        tick = int(time.monotonic() * 12)
        rng = random.Random(tick * 7919 + int(body.width()) * 31 + int(body.height()))
        if rng.random() > 0.55:                                          # calm between bursts
            return
        w, h = body.width(), body.height()
        shift = rng.choice((-1, 1)) * rng.uniform(2, 5)
        p.save()
        _fill(p, chamfer(body.translated(shift, 0), cut), Qt.BrushStyle.NoBrush, QPen(C("#00f0ff", 150), 1))
        _fill(p, chamfer(body.translated(-shift, 0), cut), Qt.BrushStyle.NoBrush, QPen(C("#fcee0a", 120), 1))
        for _ in range(rng.randint(2, 4)):                               # torn slices
            y = body.top() + rng.uniform(0.08, 0.92) * h
            tall = rng.choice((1, 2, 2, 3, 5))
            x = body.left() + rng.uniform(0, 0.6) * w
            wide = rng.uniform(0.15, 0.45) * w
            color = rng.choice(("#00f0ff", "#00f0ff", "#fcee0a"))
            p.fillRect(QRectF(x + rng.uniform(-8, 8), y, wide, tall), C(color, rng.randint(70, 170)))
            p.fillRect(QRectF(x + wide + 3, y, rng.uniform(4, 18), tall), C(color, 220))
        for _ in range(rng.randint(3, 8)):                               # noise blocks
            s = rng.choice((2, 3, 4))
            p.fillRect(QRectF(body.left() + rng.uniform(0, w - s), body.top() + rng.uniform(0, h - s), s * rng.uniform(1, 3), s),
                       C(rng.choice(("#00f0ff", "#fcee0a", "#ffffff")), rng.randint(120, 230)))
        if rng.random() < 0.35:                                          # a scan band rolling through
            y = body.top() + (tick % 12) / 12 * h
            p.fillRect(QRectF(body.left(), y, w, 3), C("#00f0ff", 45))
        p.restore()

    def qss(self, t):
        return f"""
QPushButton#primary, QPushButton#get, QPushButton#update {{ background: #fcee0a; color: #0a0a0f; border: none; font-weight: 800; border-radius: 0px; }}
QPushButton#primary:hover, QPushButton#get:hover, QPushButton#update:hover {{ background: #00f0ff; color: #0a0a0f; }}
QToolButton#getarrow {{ background: #fcee0a; color: #0a0a0f; border: none; border-radius: 0px; }}
QLabel#step {{ color: #00f0ff; letter-spacing: 4px; }}
QLineEdit#search {{ border: 1px solid #00f0ff; border-left: 6px solid #fcee0a; }}
QFrame#boxed {{ border: 1px solid #00f0ff; border-left: 4px solid #fcee0a; }}
QPushButton#view:checked, QPushButton#side:checked {{ background: #fcee0a; color: #0a0a0f; }}
"""


class Witcher(Skin):
    """A monster hunter's journal: old leather, drifting embers, double gilt rules with diamond corners."""
    heading = ("Cinzel", "IM Fell English", "Cormorant Garamond", "Noto Serif Display", "Noto Serif", "DejaVu Serif")
    icon, icon_highlight, icon_edge = "#100d0a", "#ffe07a", "#e4ae3b"
    letter = 1
    veil = (40, 120)
    animation = "sparks"
    keep = (0.10, 0.52, 0.27, 0.90)       # the rider on the left

    def backdrop(self, p, w, h, t, rng):
        _dots(p, rng, w, h, "#000000", int(w * h / 900), (0.6, 2.6), (14, 60))       # leather grain
        _dots(p, rng, w, h, "#c9a45c", int(w * h / 5200), (0.4, 1.2), (10, 40))
        _glow(p, w * 0.5, h * 1.15, w * 0.7, "#a3321a", 95)
        _glow(p, w * 0.1, h * 0.05, w * 0.35, "#4a5d63", 45)
        for _ in range(90):                                                         # embers rising
            x, y = rng.uniform(0, w), h - abs(rng.gauss(0, h * 0.32))
            _glow(p, x, y, rng.uniform(2.0, 6.0), rng.choice(("#ff7a1a", "#ffb347", "#c0392b")), rng.randint(60, 170))
        v = QRadialGradient(w / 2, h / 2, max(w, h) * 0.72)
        v.setColorAt(0.55, C("#000000", 0))
        v.setColorAt(1, C("#000000", 170))
        p.fillRect(0, 0, w, h, v)
        _relic(p, "wolf-medallion", w * .89, h * .20, min(w, h) * .20, "#c9a45c", "#e6d8b8")

    def frame(self, p, r, k):
        outer = r.adjusted(1.5, 1.5, -1.5, -1.5)
        _fill(p, rounded_path(outer, 2), k.body(228), QPen(C(k.primary, 255 if k.hover else 150), 1.6))
        inner = outer.adjusted(4, 4, -4, -4)
        _fill(p, rounded_path(inner, 1), Qt.BrushStyle.NoBrush, QPen(C(k.primary, 90 if k.hover else 48), 1))
        for x, y in ((outer.left(), outer.top()), (outer.right(), outer.top()), (outer.left(), outer.bottom()), (outer.right(), outer.bottom())):
            _fill(p, _polygon([(x, y - 5), (x + 5, y), (x, y + 5), (x - 5, y)]), C(k.primary, 235))
        if k.kind == "panel":
            mid = outer.center().x()
            _fill(p, _polygon([(mid, outer.top() - 1), (mid + 9, outer.top() + 5), (mid, outer.top() + 11), (mid - 9, outer.top() + 5)]),
                  C("#8e1f1f"), QPen(C(k.primary), 1))
        if k.hover:
            rng = random.Random(k.index * 41 + 9)
            phase = time.monotonic() * 32
            for n in range(5):
                side = n % 2
                x = outer.left() + 7 if side == 0 else outer.right() - 7
                y = outer.bottom() - ((phase + n * 31) % max(1, outer.height() - 14)) - 7
                size = rng.uniform(1.5, 3.2)
                alpha = int(210 * (0.45 + 0.55 * math.sin((phase / 15 + n) % math.tau) ** 2))
                color = ("#ffb347", "#e6d8b8", "#c0392b")[n % 3]
                _line(p, C(color, alpha), 1.4, x - size, y, x + size, y)
                _line(p, C(color, alpha), 1.4, x, y - size, x, y + size)

    def qss(self, t):
        return f"""
QPushButton#primary, QPushButton#get, QPushButton#update {{ background: #6e1a14; color: #f0dfb4; border: 1px solid {t['primary']}; border-radius: 2px; }}
QPushButton#primary:hover, QPushButton#get:hover, QPushButton#update:hover {{ background: #8e2318; }}
QToolButton#getarrow {{ background: #6e1a14; color: #f0dfb4; border: 1px solid {t['primary']}; }}
QFrame#boxed {{ border: 3px double {t['primary']}; border-radius: 2px; }}
QFrame#header {{ border-bottom: 3px double {t['primary']}; }}
"""


class NewWorld(Skin):
    """An untamed island of old stone and deep forest, with weathered brass expedition details."""
    heading = ("Cinzel", "IM Fell English", "Cormorant Garamond", "Noto Serif Display", "Noto Serif", "DejaVu Serif")
    icon, icon_highlight, icon_edge = "#11150e", "#e0bd69", "#8a7744"
    veil = (42, 158)
    animation = "embers"
    letter = 0.5

    def backdrop(self, p, w, h, t, rng):
        # Fallback if the optional art file is missing: a dusky island, gold horizon and fireflies.
        p.fillRect(0, 0, w, h, C("#10130d"))
        _glow(p, w * .68, h * .38, w * .47, "#c78c42", 115)
        _glow(p, w * .14, h * .16, w * .36, "#607347", 95)
        for base, height, color in ((.66, h * .20, C("#40513a", 170)),
                                    (.78, h * .26, C("#263528", 215)),
                                    (.94, h * .34, C("#141e17", 250))):
            _ridge(p, rng, w, h, base, height, color, max(35, w * .06))
        for _ in range(max(24, int(w * h / 18000))):
            x, y = rng.uniform(0, w), rng.uniform(h * .24, h * .88)
            _glow(p, x, y, rng.uniform(2, 8), rng.choice(("#e6c46e", "#9cb276", "#f2df9c")), rng.randint(25, 100))

    def frame(self, p, r, k):
        body = r.adjusted(1.5, 1.5, -1.5, -1.5)
        cut = min(12.0, body.height() * .16, body.width() * .08)
        gold = "#e0bd69" if k.hover else "#927b45"
        steel = "#d8e0de" if k.hover else "#89989a"
        green = "#9aac70" if k.hover else "#58694a"
        gradient = QLinearGradient(body.topLeft(), body.bottomRight())
        gradient.setColorAt(0, C("#20251a", 245))
        gradient.setColorAt(1, C("#11150f", 245))
        _fill(p, chamfer(body, cut), gradient, QPen(C(steel, 235 if k.hover else 145), 1.7 if k.hover else 1.2))
        inset = body.adjusted(5, 5, -5, -5)
        _fill(p, chamfer(inset, max(2, cut - 3)), Qt.BrushStyle.NoBrush, QPen(C(gold, 210 if k.hover else 130), 1.0))
        inner = inset.adjusted(3, 3, -3, -3)
        _fill(p, chamfer(inner, max(1, cut - 5)), Qt.BrushStyle.NoBrush, QPen(C(green, 175 if k.hover else 100), 0.8))
        # Etched corner brackets and a small compass-like crest echo expedition plate work.
        arm = min(13.0, body.width() * .12, body.height() * .24)
        for x, y, sx, sy in ((body.left() + 8, body.top() + 8, 1, 1),
                             (body.right() - 8, body.top() + 8, -1, 1),
                             (body.left() + 8, body.bottom() - 8, 1, -1),
                             (body.right() - 8, body.bottom() - 8, -1, -1)):
            _line(p, C(steel, 225 if k.hover else 155), 1.5, x, y + sy * arm, x, y)
            _line(p, C(steel, 225 if k.hover else 155), 1.5, x, y, x + sx * arm, y)
            _fill(p, _polygon([(x, y - 2.4), (x + 2.4, y), (x, y + 2.4), (x - 2.4, y)]), C(gold, 220))
        mid = body.center().x()
        _fill(p, _polygon([(mid, body.top() - 1), (mid + 5, body.top() + 4), (mid, body.top() + 9),
                           (mid - 5, body.top() + 4)]), C("#d5b366", 210 if k.hover else 140))
        if k.kind == "panel":
            _line(p, C(green, 170), 1, body.left() + 26, body.top() + 4, mid - 12, body.top() + 4)
            _line(p, C(green, 170), 1, mid + 12, body.top() + 4, body.right() - 26, body.top() + 4)
        if k.hover:
            phase = time.monotonic() * 22
            rng = random.Random(k.index * 67 + 13)
            for n in range(5):
                x = body.left() + ((phase * (1 if n % 2 else -1) + n * 37) % max(1, body.width()))
                y = body.bottom() - ((phase * .7 + n * 29) % max(1, body.height()))
                size = rng.uniform(1.2, 2.5)
                _glow(p, x, y, size * 2.5, "#e4c675", 85)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(C("#f0d892", 210))
                p.drawEllipse(QPointF(x, y), size, size)

    def qss(self, t):
        button = art_file("new-world-button", "svg").replace("\\", "/")
        bars = art_file("new-world-bar", "svg").replace("\\", "/")
        return f"""
QPushButton#primary, QPushButton#get, QPushButton#update {{
  color: #f1eee2; font-family: "Cinzel", "Noto Serif", serif; font-weight: 700; letter-spacing: 1px;
  border: none; border-image: url("{button}") 20 52 20 52 stretch stretch; padding: 8px 34px;
}}
QPushButton#primary:hover, QPushButton#get:hover, QPushButton#update:hover {{ color: #fff6d8; }}
QToolButton#getarrow {{ color: #f1eee2; border: none; border-image: url("{button}") 20 52 20 52 stretch stretch; padding: 4px 9px; }}
QLabel#step {{ color: #dfc47d; letter-spacing: 2px; }}
QLineEdit#search {{ border: 1px solid #98a5a9; border-left: 4px solid #d5b66e; }}
QFrame#boxed {{ border: 1px solid #796a43; border-left: 4px solid #71844e; }}
QFrame#header {{ background: #141811 url("{bars}") repeat; border-bottom: 2px solid #877342; }}
QFrame#rule {{ background: #141811 url("{bars}") repeat-x center; border: none; min-height: 3px; }}
QPushButton#view:checked, QPushButton#side:checked {{ background: #536a70; border: 1px solid #b5c2c1; color: #fff6df; }}
"""


class Hob(Skin):
    """A quiet overgrown machine world: soft hills, great sunken gears, drifting spores, leaf-shaped cards."""
    heading = ("Quicksand", "Comfortaa", "Exo 2", "Fira Sans", "Noto Sans")
    veil = (10, 150)
    icon, icon_edge = "#8ee8e4", "#5fbfbb"     # the sky blue of the Old World
    keep = (0.42, 0.86, 0.58, 0.97)       # the hero on the ledge; the sky above gives way to wide windows
    trim = (0.04, 0.0, 0.95, 1.0)         # the lower corners are open sky: they would edge the window in teal
    animation = "runes"

    def backdrop(self, p, w, h, t, rng):
        _glow(p, w * 0.72, h * 0.18, w * 0.42, "#ffd27a", 70)
        for cx, cy, radius, teeth in ((w * 0.86, h * 0.80, h * 0.30, 26), (w * 0.10, h * 0.30, h * 0.15, 16)):
            for ring, alpha in ((1.0, 55), (0.74, 40), (0.40, 55)):
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(C("#7fe0cf", alpha), 7 if ring == 1.0 else 3))
                p.drawEllipse(QPointF(cx, cy), radius * ring, radius * ring)
            for n in range(teeth):
                a = math.tau * n / teeth
                _line(p, C("#7fe0cf", 55), 10, cx + math.cos(a) * radius, cy + math.sin(a) * radius,
                      cx + math.cos(a) * radius * 1.09, cy + math.sin(a) * radius * 1.09)
        for base, color, alpha in ((0.80, "#1f6f63", 120), (0.90, "#175247", 170), (1.00, "#0c2f2a", 215)):
            path = QPainterPath(QPointF(0, h))
            path.lineTo(0, h * base)
            x = 0.0
            while x < w:
                step = rng.uniform(w * 0.16, w * 0.30)
                path.quadTo(x + step / 2, h * base - rng.uniform(30, 120), x + step, h * base + rng.uniform(-14, 20))
                x += step
            path.lineTo(w + 300, h)
            _fill(p, path, C(color, alpha))
        for _ in range(70):
            _glow(p, rng.uniform(0, w), rng.uniform(0, h), rng.uniform(2.5, 7), rng.choice(("#c6ff8a", "#7fe0cf", "#ffd27a")), rng.randint(50, 150))

    def frame(self, p, r, k):
        path = leaf(r.adjusted(1.5, 1.5, -1.5, -1.5), 12 + k.radius, 5)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, k.body(232))
        g.setColorAt(1, C("#0f2c2c", 232) if not k.tint else k.body())
        _fill(p, path, g, QPen(C("#ffd27a" if k.hover else "#7fe0cf", 220 if k.hover else 85), 2))
        _line(p, C(k.primary, 235), 3, r.left() + 4, r.bottom() - 18 - k.radius, r.left() + 4, r.bottom() - 10)
        if k.hover:
            phase = time.monotonic() * 24
            runes = (
                ((0, -7, 0, 7), (0, -4, 5, -7), (0, 0, 5, -3)),
                ((0, -7, 0, 7), (0, -2, -5, -6), (0, 2, 5, 6)),
                ((-4, -7, 4, -7), (0, -7, 0, 7), (-4, 7, 4, 7)),
                ((-4, -7, 4, -7), (-4, -7, 0, 0), (0, 0, 4, 7), (-4, 7, 4, 7)),
            )
            for n in range(4):
                y = r.top() + 22 + ((phase + n * 30) % max(1, r.height() - 34))
                left, right = r.left() + 9, r.right() - 9
                p.setPen(QPen(C("#42bfd0" if n % 2 else "#8ee8e4", 215), 1.7, Qt.PenStyle.SolidLine,
                              Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                for x, strokes, center_y in ((left, runes[n], y), (right, runes[(n + 1) % len(runes)], r.bottom() - (y - r.top()))):
                    for x1, y1, x2, y2 in strokes:
                        p.drawLine(QPointF(x + x1, center_y + y1), QPointF(x + x2, center_y + y2))

    def qss(self, t):
        wall = art_file("hob-header").replace("\\", "/")
        if not wall:
            return ""
        return f"""
QFrame#header {{ background: {t['bg']} url("{wall}") repeat-x top left; border-bottom: 2px solid #5fbfbb; }}
"""


def sewing_button(p, x, y, s, color):
    """A small four-hole button with a thread across it."""
    p.setBrush(C(color, 235))
    p.setPen(QPen(C(color, 255).darker(135), 1))
    p.drawEllipse(QPointF(x, y), s, s)
    p.setBrush(C("#fff4e0", 230))
    p.setPen(Qt.PenStyle.NoPen)
    for dx, dy in ((-0.3, -0.3), (0.3, -0.3), (-0.3, 0.3), (0.3, 0.3)):
        p.drawEllipse(QPointF(x + dx * s, y + dy * s), s * 0.15, s * 0.15)
    _line(p, C("#7a5c43", 170), 0.9, x - 0.3 * s, y - 0.3 * s, x + 0.3 * s, y + 0.3 * s)


class ItTakesTwo(Skin):
    """A handmade story for two: a torn-paper split of coral and sky blue, buttons, and stitched cards."""
    heading = ("Comfortaa", "Quicksand", "Baloo 2", "Fredoka", "Ubuntu", "Noto Sans")
    veil = (91, 155)
    cozy = True
    animation = "stitches"
    PAIR = ("#e8503a", "#1f7fd6")

    def backdrop(self, p, w, h, t, rng):
        seam = [(w * 0.62, 0)]
        for n in range(1, 25):
            seam.append((w * (0.62 - 0.24 * n / 24) + rng.uniform(-9, 9), h * n / 24))
        _fill(p, _polygon([(0, 0), *seam, (0, h)]), C(self.PAIR[0], 38))
        _fill(p, _polygon([(w, 0), *seam, (w, h)]), C(self.PAIR[1], 38))
        for (x, y), (x2, y2) in zip(seam, seam[1:]):
            _line(p, C("#7a5c43", 130), 2, x, y, x2, y2, style=Qt.PenStyle.DashLine)
        for _ in range(18):                                              # sewing buttons
            x, y, s = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(9, 24)
            color = rng.choice((*self.PAIR, "#f2b134", "#67a86b"))
            p.setBrush(C(color, 85))
            p.setPen(QPen(C(color, 140), 2))
            p.drawEllipse(QPointF(x, y), s, s)
            p.setBrush(C("#fff4e0", 220))
            p.setPen(Qt.PenStyle.NoPen)
            for dx, dy in ((-0.28, -0.28), (0.28, -0.28), (-0.28, 0.28), (0.28, 0.28)):
                p.drawEllipse(QPointF(x + dx * s, y + dy * s), s * 0.12, s * 0.12)
            _line(p, C("#7a5c43", 120), 1.5, x - 0.28 * s, y - 0.28 * s, x + 0.28 * s, y + 0.28 * s)
        _relic(p, "hammer", w * .89, h * .19, min(w, h) * .18, "#e8503a", "#1f7fd6")

    def frame(self, p, r, k):
        color = self.PAIR[k.index % 2]                                    # cards take turns: one, two, one, two
        shadow = r.adjusted(5, 6, -1, -1)
        _fill(p, rounded_path(shadow, 4 + k.radius), C(color, 120 if k.hover else 70))
        body = r.adjusted(1.5, 1.5, -5, -6)
        _fill(p, rounded_path(body, 4 + k.radius), k.body(250), QPen(C(color, 230), 2))
        pen = QPen(C(color, 190), 1.4, Qt.PenStyle.CustomDashLine)
        pen.setDashPattern([4, 4])
        if k.hover:
            pen.setDashOffset((time.monotonic() * 7) % 8)
        _fill(p, rounded_path(body.adjusted(5, 5, -5, -5), max(0, k.radius)), Qt.BrushStyle.NoBrush, pen)
        inset = 9 + k.radius * 0.3                                        # tiny sewing buttons hold the corners down
        for n, (x, y) in enumerate(((body.left() + inset, body.top() + inset), (body.right() - inset, body.top() + inset),
                                    (body.left() + inset, body.bottom() - inset), (body.right() - inset, body.bottom() - inset))):
            sewing_button(p, x, y, 4.2, (*self.PAIR, "#f2b134", "#67a86b")[(n + k.index) % 4])

    def qss(self, t):
        return """
QPushButton#primary, QPushButton#get, QPushButton#update { background: #c93f2b; color: #fff8ec; border: 2px dashed #ffe7c2; }
QPushButton#primary:hover, QPushButton#get:hover, QPushButton#update:hover { background: #1a6bb5; }
QToolButton#getarrow { background: #c93f2b; color: #fff8ec; border: 2px dashed #ffe7c2; }
QFrame#boxed { border: 2px dashed #1f7fd6; }
"""


class Plast(Skin):
    """A scout camp in the Carpathians: dusk sky, stars, ridges, pines, a campfire, and rope-lashed cards."""
    heading = ("Montserrat", "Oswald", "Ubuntu", "Fira Sans", "Noto Sans")
    cozy = True
    letter = 1
    veil = (0, 105)

    def backdrop(self, p, w, h, t, rng):
        sky = QLinearGradient(0, 0, 0, h)
        sky.setColorAt(0, C("#0d1f3c", 150))
        sky.setColorAt(0.6, C("#2d5a6b", 100))
        sky.setColorAt(1, C("#0f2418", 0))
        p.fillRect(0, 0, w, h, sky)
        _dots(p, rng, w, h, "#fff6c8", 130, (0.5, 1.6), (80, 220), 0.0, 0.55)
        _ridge(p, rng, w, h, 0.80, h * 0.34, C("#24495a", 150), 150)
        _ridge(p, rng, w, h, 0.90, h * 0.24, C("#1c3d33", 200), 110)
        _pines(p, rng, w, h, 0.985, h * 0.17, C("#0b2016", 235), int(w / 22))
        fx, fy = w * 0.16, h * 0.955
        _glow(p, fx, fy, h * 0.17, "#ff9b2f", 125)
        for dx, tall, color in ((-9, 26, "#ff7a1a"), (8, 22, "#ff7a1a"), (0, 38, "#ffb52e"), (1, 20, "#fff2a8")):
            flame = QPainterPath(QPointF(fx + dx - 8, fy))
            flame.quadTo(fx + dx - 8, fy - tall * 0.5, fx + dx, fy - tall)
            flame.quadTo(fx + dx + 9, fy - tall * 0.45, fx + dx + 8, fy)
            _fill(p, flame, C(color, 235))
        _line(p, C("#5c3a1e"), 6, fx - 24, fy + 3, fx + 22, fy - 3)
        _line(p, C("#5c3a1e"), 6, fx - 22, fy - 3, fx + 24, fy + 3)

    def frame(self, p, r, k):
        body = r.adjusted(2, 2, -2, -2)
        _fill(p, rounded_path(body, 6 + k.radius / 2), k.body(232), QPen(C(k.primary if k.hover else "#a88a54", 235), 2))
        rope = QPen(C("#e3c88f", 200 if k.hover else 130), 2.4, Qt.PenStyle.CustomDashLine)
        rope.setDashPattern([3, 2])
        p.setPen(rope)
        p.drawLine(QPointF(body.left() + 14, body.top() + 4), QPointF(body.right() - 14, body.top() + 4))
        for x, y, sx, sy in ((body.left(), body.top(), 1, 1), (body.right(), body.top(), -1, 1),
                             (body.left(), body.bottom(), 1, -1), (body.right(), body.bottom(), -1, -1)):
            for n in (0, 5):                                             # square lashings in the corners
                _line(p, C("#e3c88f", 225), 2, x + sx * (4 + n), y + sy * 12, x + sx * (12 + n), y + sy * 4)

    def qss(self, t):
        return f"""
QPushButton#primary, QPushButton#get, QPushButton#update {{ background: {t['primary']}; color: #14251a; border: 2px solid #8a6a34; font-weight: 800; }}
QPushButton#primary:hover, QPushButton#get:hover, QPushButton#update:hover {{ background: #ffe27a; }}
QToolButton#getarrow {{ background: {t['primary']}; color: #14251a; border: 2px solid #8a6a34; }}
QFrame#boxed {{ border: 2px solid #a88a54; }}
"""


class LinkinPark(Skin):
    """Raw alternative-rock poster: spray paint, drips, stencil stripes, film grain and torn black cards."""
    heading = ("Oswald", "Bebas Neue", "Anton", "Fira Sans Compressed", "DejaVu Sans Condensed")
    upper, letter = True, 2
    animation = "distortion"

    def backdrop(self, p, w, h, t, rng):
        for cx, cy, color, spread in ((w * 0.86, h * 0.14, "#c8102e", 120), (w * 0.08, h * 0.82, "#e8e4dc", 95), (w * 0.55, h * 0.62, "#c8102e", 55)):
            _glow(p, cx, cy, spread * 1.6, color, 40)
            p.setPen(Qt.PenStyle.NoPen)
            for _ in range(520):
                a, d = rng.uniform(0, math.tau), abs(rng.gauss(0, spread * 0.62))
                s = max(0.5, rng.gauss(1.6, 1.4) * (1.5 - min(1.3, d / spread)))
                p.setBrush(C(color, rng.randint(20, 105)))
                p.drawEllipse(QPointF(cx + math.cos(a) * d, cy + math.sin(a) * d), s, s)
            for _ in range(7):                                           # paint running down
                x, y = cx + rng.uniform(-spread * 0.6, spread * 0.6), cy + rng.uniform(-10, 30)
                length = rng.uniform(30, 150)
                _line(p, C(color, 80), rng.uniform(1.5, 4), x, y, x, y + length)
                p.drawEllipse(QPointF(x, y + length), 3.0, 3.6)
        for n in range(9):
            _fill(p, _polygon([(w * 0.30 + n * 34, 0), (w * 0.30 + n * 34 + 12, 0), (w * 0.30 + n * 34 - 80, 120), (w * 0.30 + n * 34 - 92, 120)]),
                  C("#e8e4dc", 14))
        _dots(p, rng, w, h, "#ffffff", int(w * h / 1600), (0.4, 0.9), (10, 50))

    def frame(self, p, r, k):
        rng = random.Random(k.index * 31 + int(r.width()))
        _fill(p, rough(r.adjusted(6, 6, -1, -1), rng, 4), C("#c8102e", 210 if k.hover else 85))
        _fill(p, rough(r.adjusted(1, 1, -5, -5), rng, 3), k.body(244), QPen(C("#e8e4dc", 210 if k.hover else 70), 1.4))
        p.fillRect(QRectF(r.left() + 10, r.top() + 5, 34, 3), C("#c8102e", 240))
        if k.hover:
            phase = time.monotonic() * 18
            for n in range(4):
                y = r.top() + 12 + ((phase + n * 23) % max(1, r.height() - 24))
                shift = math.sin(phase / 5 + n) * 5
                width = r.width() * (0.18 + 0.06 * (n % 3))
                p.fillRect(QRectF(r.left() + shift, y, width, 2), C("#c8102e", 160))
                p.fillRect(QRectF(r.right() - width - shift, y + 3, width * 0.55, 1), C("#e8e4dc", 130))

    def qss(self, t):
        return """
QPushButton#primary, QPushButton#get, QPushButton#update { background: #c8102e; color: #ffffff; border: none; border-radius: 0px; font-weight: 800; }
QPushButton#primary:hover, QPushButton#get:hover, QPushButton#update:hover { background: #e8e4dc; color: #121212; }
QToolButton#getarrow { background: #c8102e; color: #ffffff; border: none; border-radius: 0px; }
QFrame#boxed { border: none; border-left: 6px solid #c8102e; border-radius: 0px; }
QLineEdit#search { border: none; border-bottom: 3px solid #c8102e; border-radius: 0px; }
"""


class Arch(Skin):
    """Arch proper: a pacman transaction log, tiled window geometry and restrained Arch blue."""
    heading = ("JetBrains Mono", "Fira Code", "Source Code Pro", "DejaVu Sans Mono")
    animation = "matrix"
    veil = (0, 130)   # balance: app text over its white commands == its blue commands over the ground (1.9:1)
    keep = (0.17, 0.15, 0.86, 0.83)       # the commands and the logo, with room above for the header
    HISTORY = ("$ sudo pacman -Syu", ":: Synchronizing package databases...", " core is up to date", " extra is up to date",
               ":: Starting full system upgrade...", " there is nothing to do", "$ makepkg -si", "$ systemctl --failed",
               "0 loaded units listed.", "$ journalctl -p 3 -xb", "$ vim /etc/pacman.conf", "$ uname -r")

    def backdrop(self, p, w, h, t, rng):
        for x in range(0, w, 40):
            p.fillRect(x, 0, 1, h, C("#1793d1", 16))
        for y in range(0, h, 40):
            p.fillRect(0, y, w, 1, C("#1793d1", 16))
        font = QFont("JetBrains Mono")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPixelSize(13)
        p.setFont(font)
        for column in range(3):
            y = rng.randint(30, 90)
            while y < h:
                p.setPen(C("#1793d1", rng.randint(24, 62)))
                p.drawText(QPointF(w * (0.03 + 0.36 * column) + rng.randint(0, 40), y), rng.choice(self.HISTORY))
                y += rng.randint(26, 78)
        p.fillRect(QRectF(w * 0.74, h * 0.88, 9, 17), C("#1793d1", 150))        # the cursor
        _glow(p, w * 0.5, -h * 0.1, w * 0.55, "#1793d1", 60)

    def frame(self, p, r, k):
        body = r.adjusted(1, 1, -1, -1)
        radius = k.radius / 3
        _fill(p, rounded_path(body, radius), k.body(236), QPen(C("#1793d1", 255 if k.hover else 95), 2 if k.hover else 1))
        p.fillRect(QRectF(body.left() + 1, body.top() + 1, body.width() - 2, 3), C("#1793d1", 255 if k.hover else 150))
        p.setPen(Qt.PenStyle.NoPen)
        for n in range(3):
            p.setBrush(C("#1793d1" if n == 0 and k.hover else "#5b6b7a", 190))
            p.drawEllipse(QPointF(body.right() - 10 - n * 9, body.top() + 11), 2.4, 2.4)
        if k.hover:
            p.save()
            p.setClipRect(body.adjusted(3, 5, -3, -5))
            font = QFont("JetBrains Mono")
            font.setPixelSize(9)
            p.setFont(font)
            phase = time.monotonic() * 22
            for col in range(3):
                x = body.left() + 5 + col * 5
                y = body.top() + ((phase + col * 19) % max(1, body.height()))
                p.setPen(C("#1793d1", 165 - col * 25))
                p.drawText(QPointF(x, y), "01")
                p.drawText(QPointF(body.right() - 18 + col * 4, body.bottom() - y + body.top()), "10")
            p.restore()

    def qss(self, t):
        return """
QPushButton#primary, QPushButton#get, QPushButton#update { background: #1793d1; color: #06121a; border: none; font-family: "JetBrains Mono", monospace; font-weight: 700; }
QPushButton#primary:hover, QPushButton#get:hover, QPushButton#update:hover { background: #4fb8ec; }
QToolButton#getarrow { background: #1793d1; color: #06121a; border: none; }
QLabel#step { font-family: "JetBrains Mono", monospace; color: #1793d1; }
QFrame#boxed { border: 1px solid #1793d1; border-top: 3px solid #1793d1; }
"""


class SunshineOS(Skin):
    """Sunshine OS: the gold sun sigil, starfield and flowing orbit lines from its wallpaper."""
    heading = ("Geist", "Inter", "Fira Sans", "Noto Sans")
    veil = (20, 135)
    animation = "rays"

    def backdrop(self, p, w, h, t, rng):
        _dots(p, rng, w, h, "#fff2b8", 110, (0.5, 1.5), (40, 170), 0.0, 0.5)
        cx, cy = w * 0.5, h * 1.06
        for n in range(-9, 10, 2):
            a, spread = -math.pi / 2 + n * 0.16, 0.055
            _fill(p, _polygon([(cx, cy), (cx + math.cos(a - spread) * w, cy + math.sin(a - spread) * w),
                               (cx + math.cos(a + spread) * w, cy + math.sin(a + spread) * w)]), C("#ffb12e", 17))
        _glow(p, cx, cy, h * 0.75, "#ff8a3a", 110)
        for ring, color, alpha in ((0.34, "#d9531e", 60), (0.27, "#ff8a3a", 80), (0.20, "#ffb12e", 105), (0.13, "#fff2b8", 125)):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(C(color, alpha))
            p.drawEllipse(QPointF(cx, cy), h * ring, h * ring)

    def frame(self, p, r, k):
        body = r.adjusted(1.5, 1.5, -1.5, -1.5)
        g = QLinearGradient(body.topLeft(), body.bottomLeft())
        g.setColorAt(0, k.body(236).lighter(128))
        g.setColorAt(0.5, k.body(232))
        _fill(p, rounded_path(body, 4 + k.radius), g, QPen(C(k.primary, 230 if k.hover else 62), 1.5))
        top = QLinearGradient(body.left(), 0, body.right(), 0)
        for stop, alpha in ((0, 0), (0.5, 255 if k.hover else 170), (1, 0)):
            top.setColorAt(stop, C("#fff2b8", alpha))
        p.fillRect(QRectF(body.left() + 12, body.top(), body.width() - 24, 2), top)
        if k.hover:
            phase = time.monotonic() * 3
            cx = body.center().x()
            for n in range(7):
                offset = (n - 3) * 12 + math.sin(phase + n * 0.7) * 5
                reach = 6 + 5 * (0.5 + 0.5 * math.sin(phase * 1.7 + n))
                _line(p, C("#fff2b8", 150 + n * 12), 1.4,
                      cx + offset, body.top() + 3, cx + offset + offset * 0.12, body.top() + 3 + reach)


class EndeavourOS(Skin):
    """EndeavourOS: a deep space voyage in the project's violet, blue and red, with the EOS compass mark."""
    heading = ("Exo 2", "Montserrat", "Ubuntu", "Fira Sans", "Noto Sans")
    letter = 1
    animation = "stars"

    def backdrop(self, p, w, h, t, rng):
        _glow(p, w * 0.18, h * 0.22, w * 0.42, "#7f3fbf", 95)
        _glow(p, w * 0.82, h * 0.68, w * 0.46, "#2f6fd0", 80)
        _glow(p, w * 0.62, h * 0.10, w * 0.24, "#ff7f7f", 55)
        _dots(p, rng, w, h, "#ffffff", int(w * h / 3800), (0.4, 1.4), (50, 200))
        for _ in range(14):
            x, y, s = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(4, 9)
            _line(p, C("#ffffff", 140), 1, x - s, y, x + s, y)
            _line(p, C("#ffffff", 140), 1, x, y - s, x, y + s)
        p.save()
        p.translate(w * 0.80, h * 0.24)
        p.rotate(-22)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for n, (rx, ry) in enumerate(((150, 48), (230, 78), (330, 116))):
            p.setPen(QPen(C(("#ff7f7f", "#9d6fe0", "#5aa0ff")[n], 70), 1.4))
            p.drawEllipse(QPointF(0, 0), rx, ry)
            p.setBrush(C(("#ff7f7f", "#9d6fe0", "#5aa0ff")[n], 210))
            p.drawEllipse(QPointF(rx * math.cos(n * 2.2), ry * math.sin(n * 2.2)), 4.5, 4.5)
            p.setBrush(Qt.BrushStyle.NoBrush)
        p.restore()

    def frame(self, p, r, k):
        body = r.adjusted(1.5, 1.5, -1.5, -1.5)
        edge = QLinearGradient(body.topLeft(), body.bottomRight())
        for stop, color in ((0, "#9d6fe0"), (0.5, "#4f8ff0"), (1, "#ff7f7f")):
            edge.setColorAt(stop, C(color, 255 if k.hover else 135))
        pen = QPen(edge, 2.4 if k.hover else 1.4)
        _fill(p, rounded_path(body, 2 + k.radius), k.body(228), pen)
        arm = min(r.width(), r.height()) * 0.045
        for x, y, dx, dy in ((body.center().x(), body.top() + 4, 0, 1), (body.center().x(), body.bottom() - 4, 0, -1),
                             (body.left() + 4, body.center().y(), 1, 0), (body.right() - 4, body.center().y(), -1, 0)):
            _line(p, C("#ff7f7f" if k.hover else "#9d6fe0", 205), 1.5, x, y, x + arm * dx, y + arm * dy)
        if k.hover:
            rng = random.Random(k.index * 29 + 7)
            phase = time.monotonic() * 4
            for n in range(6):
                x = body.left() + 8 + rng.random() * max(1, body.width() - 16)
                y = body.top() + 7 if n % 2 == 0 else body.bottom() - 7
                size = 2.5 + (n % 3)
                alpha = int(90 + 165 * (0.5 + 0.5 * math.sin(phase + n * 1.8)))
                color = ("#ffffff", "#9d6fe0", "#5aa0ff")[n % 3]
                _line(p, C(color, alpha), 1.2, x - size, y, x + size, y)
                _line(p, C(color, alpha), 1.2, x, y - size, x, y + size)


class Minecraft(Skin):
    """Minecraft: block terrain, diamond ore and a pixel-built diamond pickaxe, with square inventory frames."""
    heading = ("Monocraft", "Press Start 2P", "Silkscreen", "VT323", "DejaVu Sans Mono")
    upper, letter = True, 1
    BLOCK = 24

    def backdrop(self, p, w, h, t, rng):
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        b = self.BLOCK
        sky = QLinearGradient(0, 0, 0, h)
        sky.setColorAt(0, C("#4f7fd0", 120))
        sky.setColorAt(0.75, C("#8fb8ee", 55))
        p.fillRect(0, 0, w, h, sky)
        for _ in range(7):                                                       # square clouds
            x, y = rng.randrange(0, w, b), rng.randrange(b, int(h * 0.4), b)
            for row, length in ((0, rng.randint(2, 4)), (1, rng.randint(4, 7))):
                p.fillRect(x - row * b, y + row * b, length * b, b, C("#ffffff", 34))
        ground = (h // b - 4) * b
        height = 0
        for x in range(0, w + b, b):
            height = max(-2, min(2, height + rng.choice((-1, 0, 0, 0, 1))))
            top = ground + height * b
            for y in range(top, h + b, b):
                shades = (("#5aa02c", "#4f9226", "#68b035") if y == top else
                          ("#7a5233", "#6d4a2d", "#85603f") if y < top + 3 * b else ("#6f6f6f", "#626262", "#7b7b7b"))
                for dx in range(0, b, 6):
                    for dy in range(0, b, 6):
                        p.fillRect(x + dx, y + dy, 6, 6, C(rng.choice(shades), 165))
                if y >= top + 3 * b and rng.random() < 0.07:                     # ore
                    color = rng.choice(("#4de3e3", "#ffd83d", "#222222", "#d84a3a"))
                    for dx, dy in ((6, 6), (12, 12), (6, 12)):
                        p.fillRect(x + dx, y + dy, 6, 6, C(color, 230))
        _relic(p, "diamond-pickaxe", w * .89, h * .20, min(w, h) * .22, "#55ffff", "#b8ffff")

    def frame(self, p, r, k):
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        x, y, w, h = int(r.x()), int(r.y()), int(r.width()), int(r.height())
        p.fillRect(x, y, w, h, C("#111111", 245))
        p.fillRect(x + 2, y + 2, w - 4, h - 4, k.body(244))
        light, dark = C("#ffffff", 95 if k.hover else 55), C("#000000", 130)
        p.fillRect(x + 2, y + 2, w - 4, 3, light)
        p.fillRect(x + 2, y + 2, 3, h - 4, light)
        p.fillRect(x + 2, y + h - 6, w - 4, 4, dark)
        p.fillRect(x + w - 6, y + 2, 4, h - 4, dark)
        rng = random.Random(k.index * 17 + w)
        for _ in range(int(w * h / 1400)):                                       # stone speckle
            p.fillRect(x + rng.randrange(6, max(7, w - 10), 4), y + rng.randrange(6, max(7, h - 10), 4), 4, 4,
                       C(rng.choice(("#000000", "#ffffff")), 16))
        if k.hover:
            p.setPen(QPen(C("#ffffff"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(x + 1, y + 1, w - 2, h - 2)

    def qss(self, t):
        return """
QPushButton, QPushButton#pill, QPushButton#view, QPushButton#queue { border-radius: 0px; }
QPushButton#primary, QPushButton#get, QPushButton#update { background: #3c8527; color: #ffffff; border-radius: 0px;
  border-top: 3px solid #6cc349; border-left: 3px solid #6cc349; border-bottom: 3px solid #1d4313; border-right: 3px solid #1d4313; }
QPushButton#primary:hover, QPushButton#get:hover, QPushButton#update:hover { background: #4aa231; }
QToolButton#getarrow { background: #3c8527; color: #ffffff; border-radius: 0px; border: 3px solid #1d4313; }
QPushButton#round { border-radius: 0px; }
QLineEdit#search { background: #000000; border: 3px solid #a0a0a0; border-radius: 0px; }
QFrame#boxed { border: 3px solid #111111; border-radius: 0px; }
"""

    def heading_qss(self, t):
        return super().heading_qss(t) + "QLabel#h1 { font-size: 26px; } QLabel#h2 { font-size: 17px; }"


class Valheim(Skin):
    """Valheim: aurora and fjord beneath the Vegvisir, with rune-carved timber and iron-riveted frames."""
    heading = ("Norse", "Cinzel", "IM Fell English", "Cormorant Garamond", "Noto Serif", "DejaVu Serif")
    veil = (69, 136)
    letter = 2
    RUNES = "ᚠᚢᚦᚨᚱᚲᚷᚹᚺᚾᛁᛃᛇᛈᛉᛊᛏᛒᛖᛗᛚᛜᛞᛟ"

    def backdrop(self, p, w, h, t, rng):
        for band, color in enumerate(("#4fd6a8", "#5aa8d8", "#7fe08f")):          # aurora curtains
            x = rng.uniform(0, w * 0.5)
            for n in range(60):
                tall = rng.uniform(60, 210)
                top = h * 0.04 + band * 34 + math.sin(n / 7 + band) * 36
                g = QLinearGradient(0, top, 0, top + tall)
                g.setColorAt(0, C(color, 0))
                g.setColorAt(0.6, C(color, 30))
                g.setColorAt(1, C(color, 0))
                p.fillRect(QRectF(x + n * 9, top, 7, tall), g)
        _ridge(p, rng, w, h, 0.78, h * 0.36, C("#243238", 175), 170)
        for base, alpha in ((0.76, 40), (0.88, 55)):
            mist = QLinearGradient(0, h * base - 50, 0, h * base + 50)
            mist.setColorAt(0, C("#b8c8c8", 0))
            mist.setColorAt(0.5, C("#b8c8c8", alpha))
            mist.setColorAt(1, C("#b8c8c8", 0))
            p.fillRect(QRectF(0, h * base - 50, w, 100), mist)
            _pines(p, rng, w, h, base + 0.09, h * 0.16, C("#0d1716", 215), int(w / 34))
        font = QFont("Noto Sans Runic")
        font.setPixelSize(19)
        p.setFont(font)
        p.setPen(C("#e0a43a", 62))
        for y in range(96, h - 30, 34):
            p.drawText(QPointF(10, y), rng.choice(self.RUNES))
            p.drawText(QPointF(w - 24, y), rng.choice(self.RUNES))
        _relic(p, "vegvisir", w * .89, h * .20, min(w, h) * .20, "#e0a43a", "#f1d28c")

    def frame(self, p, r, k):
        outer = r.adjusted(1, 1, -1, -1)
        _fill(p, rounded_path(outer, 3), C("#4a3422", 250), QPen(C("#e0a43a" if k.hover else "#1b120b", 255), 2))
        inner = outer.adjusted(5, 5, -5, -5)
        _fill(p, rounded_path(inner, 2), k.body(250))
        rng = random.Random(k.index * 13 + int(r.width()))
        for _ in range(int(r.height() / 14)):                                    # wood grain in the frame
            y = rng.uniform(outer.top() + 3, outer.bottom() - 3)
            for left, right in ((outer.left() + 1, inner.left() - 1), (inner.right() + 1, outer.right() - 1)):
                _line(p, C("#2a1c10", 170), 1, left, y, right, y + rng.uniform(-3, 3))
        for x in (outer.left() + 6, outer.right() - 6):                           # rivets
            for y in (outer.top() + 6, outer.bottom() - 6):
                p.setPen(QPen(C("#14100c"), 1))
                p.setBrush(C("#8b8f8c"))
                p.drawEllipse(QPointF(x, y), 3.6, 3.6)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(C("#d8dcd8", 200))
                p.drawEllipse(QPointF(x - 1, y - 1), 1.2, 1.2)

    def qss(self, t):
        return """
QPushButton#primary, QPushButton#get, QPushButton#update { background: #5a3d24; color: #f2dfb4; border: 2px solid #e0a43a; border-radius: 3px; }
QPushButton#primary:hover, QPushButton#get:hover, QPushButton#update:hover { background: #75502f; }
QToolButton#getarrow { background: #5a3d24; color: #f2dfb4; border: 2px solid #e0a43a; }
QFrame#boxed { border: 4px solid #4a3422; border-radius: 3px; }
QFrame#header { border-bottom: 4px solid #4a3422; }
"""


class Outward(Skin):
    """Outward: a 16-slot adventurer's backpack, with dark slate, aged-gold frames and survival-kit relics."""
    heading = ("IM Fell English", "Cormorant Garamond", "EB Garamond", "Noto Serif", "DejaVu Serif")
    veil = (126, 86)
    slots = {"internet": 0, "media": 1, "multimedia": 1, "audiovideo": 1, "games": 2, "graphics": 3, "office": 4, "development": 5,
             "education": 6, "science": 7, "system": 8, "utilities": 9, "utility": 9, "accessibility": 10, "fonts": 11,
             "addons": 12}
    GOLD, GOLD_DIM, SLATE = "#d9a85a", "#8a6a3a", "#171c25"

    def backdrop(self, p, w, h, t, rng):                      # only when the painting is not there
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, C("#1d2430"))
        g.setColorAt(1, C("#0d1015"))
        p.fillRect(QRectF(0, 0, w, h), g)
        _dots(p, rng, w, h, "#000000", int(w * h / 900), (0.6, 2.2), (20, 70))
        _relic(p, "backpack", w * .89, h * .21, min(w, h) * .20, self.GOLD, "#efe5cf")

    def frame(self, p, r, k):
        outer = r.adjusted(1, 1, -1, -1)
        body = QLinearGradient(outer.topLeft(), outer.bottomLeft())
        top = C(k.tint or self.SLATE, 236)
        body.setColorAt(0, top.lighter(122 if k.hover else 108))
        body.setColorAt(1, top.darker(122))
        _fill(p, rounded_path(outer, 3), body, QPen(C("#05070a", 235), 2))
        gold = C("#ffd890" if k.hover else self.GOLD_DIM, 255 if k.hover else 215)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(gold, 2 if k.hover else 1.3))
        p.drawRect(outer.adjusted(3, 3, -3, -3))
        p.setPen(QPen(C(self.GOLD, 70), 1))
        p.drawRect(outer.adjusted(6, 6, -6, -6))
        for x, y, dx, dy in ((outer.left() + 3, outer.top() + 3, 1, 1), (outer.right() - 3, outer.top() + 3, -1, 1),
                             (outer.left() + 3, outer.bottom() - 3, 1, -1), (outer.right() - 3, outer.bottom() - 3, -1, -1)):
            _line(p, C(self.GOLD, 255), 2.2, x, y, x + 11 * dx, y)
            _line(p, C(self.GOLD, 255), 2.2, x, y, x, y + 11 * dy)
        if k.hover:                                           # the selected slot glows, as in the game
            _glow(p, outer.center().x(), outer.bottom(), outer.width() * 0.45, "#ffb752", 52)

    def qss(self, t):
        return """
QPushButton#primary, QPushButton#get, QPushButton#update { background: #3a2c18; color: #ffe2a8; border: 1px solid #d9a85a; border-radius: 2px; }
QPushButton#primary:hover, QPushButton#get:hover, QPushButton#update:hover { background: #5a4220; border-color: #ffd890; }
QToolButton#getarrow { background: #3a2c18; color: #ffe2a8; border: 1px solid #d9a85a; border-radius: 2px; }
QPushButton#pill, QPushButton#view { border-radius: 2px; }
QPushButton#view:checked, QPushButton#side:checked, QPushButton#setnav:checked { background: #3a2c18; color: #ffe2a8; border: 1px solid #d9a85a; border-radius: 2px; }
QLineEdit#search { background: #10141b; border: 1px solid #8a6a3a; border-radius: 2px; }
QFrame#boxed { border: 1px solid #8a6a3a; border-radius: 2px; background: rgba(23,28,37,0.94); }
"""


class AbstractFlower(Skin):
    """The supplied sculptural flower: deep teal silk, ivory petals and a vivid coral heart."""
    heading = ("Cormorant Garamond", "Noto Serif Display", "Georgia", "serif")
    veil = (14, 176)

    def backdrop(self, p, w, h, t, rng):
        _glow(p, w * .72, h * .72, h * .8, "#ef5d29", 75)
        _glow(p, w * .34, h * .82, h * .6, "#6aa8b3", 34)

    def frame(self, p, r, k):
        body = r.adjusted(1.5, 1.5, -1.5, -1.5)
        _fill(p, rounded_path(body, 19), k.body(222),
              QPen(C("#f08b61" if k.hover else "#c2af8d", 210 if k.hover else 105), 1.8))
        _line(p, C("#f4d9b8", 130), 1, body.left() + 26, body.top() + 3, body.right() - 26, body.top() + 3)


class SpaceNebula(Skin):
    """The supplied Rosé Pine Moon astronaut in a rose nebula; translucent, cool and star-lit."""
    heading = ("Inter", "Fira Sans", "Noto Sans", "sans-serif")
    veil = (8, 166)

    def backdrop(self, p, w, h, t, rng):
        _glow(p, w * .46, h * .32, w * .34, "#eb9a97", 58)
        _dots(p, rng, w, h, "#e0def4", int(w * h / 2600), (.4, 1.2), (36, 130))

    def frame(self, p, r, k):
        body = r.adjusted(1.5, 1.5, -1.5, -1.5)
        _fill(p, rounded_path(body, 16), k.body(218),
              QPen(C("#eb9a97" if k.hover else "#c4a7e7", 225 if k.hover else 118), 2 if k.hover else 1.2))
        _line(p, C("#e0def4", 150), 1, body.left() + 18, body.bottom() - 3, body.right() - 18, body.bottom() - 3)


class Desert(Skin):
    """The supplied planetary desert: ember dunes, a bright horizon and Saturn's rings."""
    heading = ("Montserrat", "Inter", "Noto Sans", "sans-serif")
    veil = (5, 152)

    def backdrop(self, p, w, h, t, rng):
        _glow(p, w * .5, h * .63, w * .48, "#ffb768", 42)

    def frame(self, p, r, k):
        body = r.adjusted(1.5, 1.5, -1.5, -1.5)
        _fill(p, rounded_path(body, 8), k.body(222),
              QPen(C("#ffc17b" if k.hover else "#ff895f", 220 if k.hover else 100), 1.7))
        _line(p, C("#ffe1ab", 165), 1.3, body.left() + 16, body.top() + 3, body.right() - 16, body.top() + 3)


class DesertDuality(Desert):
    """The supplied cool-and-fire desert: pale ash flats split by molten orange ridges."""
    veil = (8, 160)

    def backdrop(self, p, w, h, t, rng):
        _glow(p, w * .52, h * .78, w * .5, "#ff5a32", 48)
        _glow(p, w * .48, h * .18, w * .55, "#9ad6e6", 34)

    def frame(self, p, r, k):
        body = r.adjusted(1.5, 1.5, -1.5, -1.5)
        _fill(p, rounded_path(body, 6), k.body(218),
              QPen(C("#ff704c" if k.hover else "#b8a5bd", 225 if k.hover else 110), 1.8))
        _line(p, C("#9ad6e6", 160), 1, body.left() + 18, body.top() + 3, body.right() - 18, body.top() + 3)


class LofiKohana(Skin):
    """The supplied late study session: a desk lamp, a violet dusk window and soft rounded cards."""
    heading = ("Comfortaa", "Quicksand", "Nunito", "Ubuntu", "Noto Sans")
    veil = (114, 146)
    cozy = True
    keep = (0.40, 0.09, 0.57, 0.36)       # her face

    def backdrop(self, p, w, h, t, rng):                      # only when the painting is not there
        _glow(p, w * .06, h * .22, h * .7, t["primary"], 80)
        _glow(p, w * .80, h * .14, h * .6, t["accent"], 90)

    def frame(self, p, r, k):
        body = r.adjusted(1.5, 1.5, -1.5, -1.5)
        alpha = self.veil[1] if k.kind == "panel" else 222    # big panels sit over her face: only as dense as the veil
        _fill(p, rounded_path(body, k.radius), k.body(alpha),
              QPen(C(k.primary if k.hover else k.accent, 230 if k.hover else 140), 1.6))
        _line(p, C(k.primary, 170), 1.3, body.left() + 18, body.top() + 3, body.right() - 18, body.top() + 3)


SKINS = {"cyberpunk": Cyberpunk(), "witcher": Witcher(), "hob": Hob(), "new-world": NewWorld(), "it-takes-two": ItTakesTwo(), "plast": Plast(),
         "linkin-park": LinkinPark(), "arch": Arch(), "sunshine-os": SunshineOS(), "endeavouros": EndeavourOS(),
         "minecraft": Minecraft(), "valheim": Valheim(), "outward": Outward(), "abstract-flower": AbstractFlower(),
         "space-nebula": SpaceNebula(), "desert": Desert(), "desert-duality": DesertDuality(), "lofi-kohana": LofiKohana()}


def get(theme: dict) -> Skin | None:
    return SKINS.get(theme.get("skin", ""))


# ------------------------------------------------------------------------------------------------ icons
def icon_colors(theme: dict) -> tuple:
    """A theme's dark ground, bright accent and frame colour; empty colours outside world themes."""
    skin = get(theme)
    if skin is None:
        return "", "", ""
    glyph = skin.icon or theme.get("surface", theme.get("background", theme["primary"]))
    highlight = skin.icon_highlight or theme["primary"]
    return glyph, highlight, skin.icon_edge or highlight


def icon_transform_colors(theme: dict) -> tuple:
    """Pick three well-spaced shades, falling back to the surface if a skin's dark end is too light."""
    shadow, highlight, _ = icon_colors(theme)
    surface = theme.get("surface", theme.get("background", "#17191f"))
    if _lum(shadow) > 0.42 or _lum(highlight) - _lum(shadow) < 0.20:
        shadow = surface

    middle = theme.get("accent", "")
    if (not middle or _lum(middle) - _lum(shadow) < 0.12
            or _lum(highlight) - _lum(middle) < 0.12):
        middle = _mix(shadow, highlight, 0.5)
    return shadow, middle, highlight


def tritone(image: QImage, shadow: str, middle: str, highlight: str) -> QImage:
    """Map icon luminance across three theme shades while preserving transparency and detail."""
    src = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    out = src.convertToFormat(QImage.Format.Format_Grayscale8).convertToFormat(QImage.Format.Format_Indexed8)
    low, mid, high = QColor(shadow), QColor(middle), QColor(highlight)
    table = []
    for level in range(256):
        if level < 128:
            a, b, f = low, mid, level / 127
        else:
            a, b, f = mid, high, (level - 128) / 127
        table.append(QColor(round(a.red() * (1 - f) + b.red() * f),
                            round(a.green() * (1 - f) + b.green() * f),
                            round(a.blue() * (1 - f) + b.blue() * f)).rgba())
    out.setColorTable(table)
    out = out.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(out)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    p.drawImage(0, 0, src)
    p.end()
    return out


def framed_icon(picture: QPixmap, size: int, theme: dict, radius: float = 8) -> QPixmap:
    """A world's icon: tritone unless the world is cozy, always inside a theme-coloured border."""
    glyph, highlight, edge = icon_colors(theme)
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    if picture is None or picture.isNull():
        return pm
    p = QPainter(pm)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    box = QRectF(1, 1, size - 2, size - 2)
    p.setBrush(C(theme.get("surface", "#000000"), 215))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(box, radius, radius)
    inner = round(size * 0.74)
    image = picture.toImage().scaled(inner, inner, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    if not get(theme).cozy and glyph and highlight:
        image = tritone(image, *icon_transform_colors(theme))
    p.drawImage(QPointF((size - image.width()) / 2, (size - image.height()) / 2), image)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(C(edge, 235), max(1.5, size / 40)))
    p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    p.end()
    return pm


def emoji_pixmap(emoji: str, size: int, theme: dict, style: bool = True) -> QPixmap:
    """An emoji drawn once and coloured like the world's other icons (no frame: it sits in a tile)."""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    font = QFont("Segoe UI Emoji")
    font.setFamilies(["Segoe UI Emoji", "Noto Color Emoji", "Apple Color Emoji"])
    font.setPixelSize(round(size * 1.6))
    p.setFont(font)
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, emoji)
    p.end()
    glyph, highlight, _ = icon_colors(theme)
    image = pm.toImage()
    if style and glyph and highlight:
        image = tritone(image, *icon_transform_colors(theme))
    return QPixmap.fromImage(image)


def symbol_pixmap(symbol: str, size: int, theme: dict, style: bool = True) -> QPixmap:
    """Draw simple monochrome navigation symbols, then apply the theme's high-contrast palette."""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    font = QFont("DejaVu Sans")
    font.setFamilies(["DejaVu Sans", "Noto Sans Symbols 2", "Segoe UI Symbol"])
    font.setPixelSize(round(size * 1.5))
    p.setFont(font)
    p.setPen(QColor(theme.get("primary", "#ffffff") if style else theme.get("secondary", "#ffffff")))
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, symbol)
    p.end()
    shadow, highlight, _ = icon_colors(theme)
    image = pm.toImage()
    if style and shadow and highlight:
        image = tritone(image, *icon_transform_colors(theme))
    return QPixmap.fromImage(image)


_cache: dict = {}


def backdrop_pixmap(theme: dict, width: int, height: int) -> QPixmap:
    """The backdrop, drawn once per theme and size. The seed is fixed: it looks the same every time."""
    key = (theme.get("id"), width, height)
    if key not in _cache:
        if len(_cache) > 40:                      # resizing leaves old sizes behind
            _cache.clear()
        pm = QPixmap(max(1, width), max(1, height))
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        picture = art(theme.get("skin", ""))
        if picture is not None:
            skin = get(theme)
            if skin.trim:
                x0, y0, x1, y1 = skin.trim
                pw, ph = picture.width(), picture.height()
                picture = picture.copy(round(x0 * pw), round(y0 * ph), round((x1 - x0) * pw), round((y1 - y0) * ph))
            paint_art(painter, picture, width, height, *skin.veil, theme["bg"], skin.keep)
        else:
            get(theme).backdrop(painter, width, height, theme, random.Random(theme.get("skin", "") + ":backdrop"))
        painter.end()
        _cache[key] = pm
    return _cache[key]


def paint_frame(painter: QPainter, rect: QRectF, look: Look) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    get(look.theme).frame(painter, rect, look)
    painter.restore()
