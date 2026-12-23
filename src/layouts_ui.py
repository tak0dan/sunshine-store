# SPDX-License-Identifier: GPL-3.0-or-later
"""Widgets that only some layouts use: the gaming start page, the magazine mosaic and the news blocks.

`ui` is the running app module (passed to init): colours and helpers live there and change
with the theme, so they are always read through it.
"""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QLinearGradient, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget
from i18n import tr

ui = None


def init(module) -> None:
    global ui
    ui = module


def open_url(url: str) -> None:
    if url.startswith("https://"):
        QDesktopServices.openUrl(QUrl(url))


def _wrapped(text: str, name: str, limit: int):
    label = ui.lbl(ui.elide(text, limit), name, wrap=True)
    label.setTextFormat(Qt.TextFormat.PlainText)          # feed and package text is never markup
    label.setMinimumWidth(0)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return label


# ------------------------------------------------------------------------------------------------ gaming
# Laid out like a gaming browser's start page: a speed dial of square tiles, then a "corner" of three
# columns (news, what is trending, and controls), all in dark boxes with one cut corner and an accent line.
CUT = 14


def cut_outline(w: float, h: float, cut: int = CUT) -> QPolygonF:
    return QPolygonF([QPointF(1, 1), QPointF(w - cut, 1), QPointF(w - 1, cut), QPointF(w - 1, h - 1),
                      QPointF(cut, h - 1), QPointF(1, h - cut)])


class GxBox(QFrame):
    """The layout's one shape. `clickable` boxes light up under the pointer."""
    clicked = pyqtSignal()

    def __init__(self, clickable: bool = False, index: int = 0):
        super().__init__()
        self.clickable, self.hover, self.index = clickable, False, index
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, e):
        self.hover = self.clickable
        icon = getattr(self, "icon", None)
        if icon is not None:
            icon.set_hovered(True)
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        icon = getattr(self, "icon", None)
        if icon is not None:
            icon.set_hovered(False)
        self.update()

    def mousePressEvent(self, e):
        if self.clickable and e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if ui.SKIN_THEME:
            ui.skins.paint_frame(p, QRectF(self.rect()), ui.skin_look(hover=self.hover, index=self.index))
            return
        base = ui.mix(ui.VOID, "#000000", 0.30) if ui.IS_DARK else ui.mix(ui.VOID2, "#ffffff", 0.30)
        p.setBrush(ui.qcolor(ui.mix(base, ui.GOLD, 0.16) if self.hover else base, 238))
        p.setPen(QPen(ui.qcolor(ui.GOLD, 255 if self.hover else 105), 2 if self.hover else 1))
        shape = cut_outline(self.width(), self.height())
        p.drawPolygon(shape)
        p.setPen(QPen(ui.qcolor(ui.GOLD, 255), 3))                       # the lit edge along the cut
        p.drawLine(QPointF(self.width() - CUT - 22, 2), QPointF(self.width() - CUT, 2))
        p.drawLine(QPointF(self.width() - CUT, 2), QPointF(self.width() - 2, CUT))


def dial_tile(label: str, art: QWidget, height: int = 126, index: int = 0) -> GxBox:
    tile = GxBox(clickable=True, index=index)
    if isinstance(art, ui.IconLabel):
        tile.icon = art
    tile.setFixedHeight(height)
    column = QVBoxLayout(tile)
    column.setContentsMargins(8, 12, 8, 8)
    column.setSpacing(6)
    column.addWidget(art, 1, Qt.AlignmentFlag.AlignCenter)
    name = _wrapped(label, "gxname", 28)
    name.setAlignment(Qt.AlignmentFlag.AlignCenter)
    name.setFixedHeight(32)
    column.addWidget(name)
    tile.setToolTip(label)
    return tile


def speed_dial(apps, order, on_open):
    grid = ui.CardFlow()
    grid.MIN_W, grid.GAP = 150, 10
    for index, app in enumerate(apps[:8]):
        pkg = app.pick(order)
        icon = ui.IconLabel(56)
        icon.set_app(app, pkg)
        tile = dial_tile(app.label, icon, index=index)
        tile.clicked.connect(lambda a=app: on_open(a))
        grid.add(tile)
    return grid


def category_dial(entries, opener):
    grid = ui.CardFlow()
    grid.MIN_W, grid.GAP = 122, 8
    for index, (iid, emoji, label) in enumerate(entries):
        art = ui.lbl(emoji, "gxemoji")
        tile = dial_tile(label, art, 92, index)
        tile.clicked.connect(opener(iid))
        grid.add(tile)
    return grid


def _column(title: str):
    box = GxBox(index=1)
    column = QVBoxLayout(box)
    column.setContentsMargins(16, 12, 16, 14)
    column.setSpacing(6)
    column.addWidget(ui.lbl(title, "gxhead"))
    return box, column


ALL_NEWS = None           # set by the store: opens the whole news log in its own window


def all_news_button(gx: bool = False):
    """The button under a news list that opens the whole log; None while the store has not set what it opens."""
    if ALL_NEWS is None:
        return None
    button = QPushButton(tr("📰  All news"))
    button.setObjectName("gxbutton" if gx else "pill")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(lambda _=False: ALL_NEWS())
    return button


def gx_corner(news_items, trending, order, on_open, controls) -> QWidget:
    """`controls` is a list of (number or "", caption) and a list of (button text, action)."""
    corner = QWidget()
    row = QHBoxLayout(corner)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(12)
    if news_items:
        box, column = _column("NEWS")
        for item in news_items[:4]:
            column.addWidget(NewsLine(item, compact=True))
        column.addStretch(1)
        more = all_news_button(gx=True)
        if more:
            column.addWidget(more)
        row.addWidget(box, 5)
    if trending:
        box, column = _column(tr("TRENDING IN THE AUR") if any("aur" in a.items for a in trending) else tr("TRENDING"))
        for app in trending[:5]:
            line = QPushButton()
            line.setObjectName("gxrow")
            line.setCursor(Qt.CursorShape.PointingHandCursor)
            line.setFixedHeight(42)
            inside = QHBoxLayout(line)
            inside.setContentsMargins(6, 3, 6, 3)
            pkg = app.pick(order)
            icon = ui.IconLabel(32)
            icon.set_app(app, pkg)
            name = _wrapped(app.label, "gxname", 34)
            for w in (icon, name):
                w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            inside.addWidget(icon)
            inside.addWidget(name, 1)
            line.clicked.connect(lambda _=False, a=app: on_open(a))
            column.addWidget(line)
        column.addStretch(1)
        row.addWidget(box, 4)
    meters, buttons = controls
    box, column = _column(tr("CONTROL"))
    numbers = {}
    for key, number, caption in meters:
        line = QHBoxLayout()
        value = ui.lbl(number, "gxnumber")
        value.setMinimumWidth(74)
        line.addWidget(value)
        line.addWidget(ui.lbl(caption, "dim", wrap=True), 1)
        column.addLayout(line)
        numbers[key] = value
    column.addStretch(1)
    for text, action in buttons:
        button = QPushButton(text)
        button.setObjectName("gxbutton")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda _=False, f=action: f())
        column.addWidget(button)
    row.addWidget(box, 3)
    corner.numbers = numbers
    return corner


def elide_title(title: str) -> str:
    return ui.elide(title, 46)             # two lines at most, so the summary below keeps its room


class StoryTile(QFrame):
    """A featured app in the magazine layout."""
    clicked = pyqtSignal(object)

    def __init__(self, app, order, big: bool):
        super().__init__()
        self.app = app
        pkg = app.pick(order)
        self.setObjectName("story")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(ui.rounded(
            f"QFrame#story {{ border-radius: 14px; border: 1px solid {ui.LINE}; background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            f" stop:0 {ui.mix(ui.VOID2, ui.GOLD, 0.26 if big else 0.10)}, stop:1 {ui.VOID2}); }}"
            f"QFrame#story:hover {{ border-color: {ui.GOLD}; }} QLabel {{ border: none; }}"))
        column = QVBoxLayout(self)
        column.setContentsMargins(22, 16, 22, 16)
        icon = ui.IconLabel(112 if big else 44)
        self.icon = icon
        icon.set_app(app, pkg)
        top = QHBoxLayout()
        top.addWidget(icon)
        top.addStretch(1)
        column.addLayout(top)
        column.addStretch(1)
        if big:
            column.addWidget(ui.lbl(tr("TODAY'S STORY"), "step"))
        column.addWidget(_wrapped(app.label, "h1" if big else "h3", 40))
        if big:
            column.addWidget(_wrapped(pkg.desc, "dim", 170))

    def mousePressEvent(self, e):
        self.clicked.emit(self.app)

    def enterEvent(self, e):
        self.icon.set_hovered(True)
        self.update()

    def leaveEvent(self, e):
        self.icon.set_hovered(False)
        self.update()


def mosaic(apps, order, on_open) -> QWidget:
    box = QWidget()
    box.setFixedHeight(330)
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(14)
    first = StoryTile(apps[0], order, True)
    first.clicked.connect(on_open)
    row.addWidget(first, 5)
    side = QVBoxLayout()
    side.setSpacing(14)
    for app in apps[1:3]:
        tile = StoryTile(app, order, False)
        tile.clicked.connect(on_open)
        side.addWidget(tile, 1)
    row.addLayout(side, 3)
    return box


class NewsLine(QFrame):
    def __init__(self, item: dict, compact: bool = False):
        super().__init__()
        self.url = item["url"]
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(item["url"])
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 4, 0, 4)
        column.setSpacing(0)
        meta = ui.lbl(f"{item['source']}  ·  {item['date']}", "step")
        column.addWidget(meta)
        column.addWidget(_wrapped(item["title"], "h3", 70 if compact else 110))
        if not compact and item.get("summary"):
            summary = _wrapped(item["summary"], "muted", 130)
            summary.setStyleSheet("font-size: 11px;")
            column.addWidget(summary)

    def mousePressEvent(self, e):
        open_url(self.url)


def news_panel(items, count: int = 4, compact: bool = False) -> QFrame:
    box = QFrame()
    box.setObjectName("boxed")
    column = QVBoxLayout(box)
    column.setContentsMargins(18, 12, 18, 12)
    column.addWidget(ui.lbl(tr("News"), "h2"))
    for item in items[:count]:
        column.addWidget(NewsLine(item, compact))
    column.addStretch(1)
    more = all_news_button()
    if more:
        column.addWidget(more, 0, Qt.AlignmentFlag.AlignRight)
    return box


class NewsTicker(QFrame):
    """One headline at a time, for the compact layout."""

    def __init__(self, items):
        super().__init__()
        self.items, self.index = items[:6], 0
        self.setObjectName("boxed")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 4, 8, 4)
        self.text = _wrapped("", "dim", 160)
        self.text.setWordWrap(False)
        row.addWidget(self.text, 1)
        button = QPushButton(tr("Read"))
        button.setObjectName("pill")
        button.clicked.connect(lambda: open_url(self.items[self.index]["url"]))
        row.addWidget(button)
        more = all_news_button()
        if more:
            row.addWidget(more)
        self.show_item(0)
        timer = QTimer(self)
        timer.setInterval(8000)
        timer.timeout.connect(lambda: self.show_item(self.index + 1))
        timer.start()

    def show_item(self, index):
        self.index = index % len(self.items)
        item = self.items[self.index]
        self.text.setText(f"📰  {item['source']}  ·  {item['title']}")
