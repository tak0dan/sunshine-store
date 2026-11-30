# SPDX-License-Identifier: GPL-3.0-or-later
"""Widgets that only some layouts use: tilted panels, the magazine mosaic and the news blocks.

`ui` is the running app module (passed to init): colours and helpers live there and change
with the theme, so they are always read through it.
"""
from __future__ import annotations

from PyQt6.QtCore import QPointF, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QLinearGradient, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

ui = None
SKEW = 24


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


class TiltCard(QFrame):
    """A slanted rectangle (a parallelogram) with a kicker line, a title, some text and maybe an icon."""
    clicked = pyqtSignal()

    def __init__(self, title: str, kicker: str = "", text: str = "", tint: str = "", icon=None, height: int = 190,
                 centred: bool = False):
        super().__init__()
        self.tint, self.hover = tint, False
        self.setFixedHeight(height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(SKEW + 12, 12, SKEW + 8, 12)
        column = QVBoxLayout()
        column.setSpacing(4)
        if centred:
            label = _wrapped(title, "h3", 40)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("color: white; font-size: 14px; font-weight: 900; font-style: italic;")
            column.addWidget(label)
        else:
            if icon is not None:
                column.addWidget(icon)
            column.addStretch(1)
            if kicker:
                k = ui.lbl(kicker.upper(), "step")
                k.setStyleSheet(f"color: {ui.GOLD_B}; font-weight: 800;")
                column.addWidget(k)
            t = _wrapped(title, "h3", 64)
            t.setStyleSheet("font-size: 16px; font-weight: 900; font-style: italic;")
            column.addWidget(t)
            if text:
                d = _wrapped(text, "dim", 90)
                d.setStyleSheet("font-size: 11px;")
                d.setMaximumHeight(32)
                column.addWidget(d)
        outer.addLayout(column)

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        self.clicked.emit()

    def outline(self) -> QPolygonF:
        w, h = self.width() - 1.5, self.height() - 1.5
        return QPolygonF([QPointF(SKEW, 1), QPointF(w, 1), QPointF(w - SKEW, h), QPointF(1, h)])

    def hitButton(self, point):
        return self.outline().containsPoint(QPointF(point), Qt.FillRule.OddEvenFill)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        base = self.tint or ui.mix(ui.VOID2, ui.GOLD, 0.18)
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, ui.qcolor(ui.mix(base, "#ffffff", 0.14 if self.hover else 0.04)))
        g.setColorAt(1, ui.qcolor(ui.mix(base, "#000000" if ui.IS_DARK or self.tint else "#ffffff", 0.42)))
        p.setBrush(g)
        p.setPen(QPen(ui.qcolor(ui.GOLD, 255 if self.hover else 90), 2 if self.hover else 1))
        p.drawPolygon(self.outline())
        p.setPen(QPen(ui.qcolor(ui.GOLD, 220), 4))        # the accent stripe along the slanted left edge
        p.drawLine(QPointF(SKEW - 1, 3), QPointF(3, self.height() - 3))


class TiltGrid(QWidget):
    """Tilted cards side by side, overlapping so that their slanted edges run parallel with a thin gap."""
    GAP = 8

    def __init__(self, min_width: int = 220):
        super().__init__()
        self.cards, self.min_width = [], min_width

    def add(self, card: TiltCard):
        card.setParent(self)
        self.cards.append(card)
        card.show()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not self.cards or self.width() <= 0:
            return
        overlap = SKEW - self.GAP
        columns = max(1, min(len(self.cards), (self.width() - overlap) // (self.min_width - overlap)))
        width = (self.width() + (columns - 1) * overlap) // columns
        height = self.cards[0].height()
        for n, card in enumerate(self.cards):
            row, col = divmod(n, columns)
            card.setGeometry(col * (width - overlap), row * (height + self.GAP), width, height)
        rows = (len(self.cards) + columns - 1) // columns
        self.setMinimumHeight(rows * (height + self.GAP) - self.GAP)


def tilted_suggestions(apps, order, on_open) -> TiltGrid:
    grid = TiltGrid(250)
    tints = ("#7b2ff7", "#0f8a6a", "#c2410c", "#1d4ed8")
    for n, app in enumerate(apps[:4]):
        pkg = app.pick(order)
        icon = ui.IconLabel(72)
        icon.set_app(app, pkg)
        card = TiltCard(app.label, "Suggested", pkg.desc, ui.mix(tints[n % 4], ui.VOID, 0.35), icon, height=210)
        card.clicked.connect(lambda a=app: on_open(a))
        grid.add(card)
    return grid


def elide_title(title: str) -> str:
    return ui.elide(title, 46)             # two lines at most, so the summary below keeps its room


def tilted_news(items) -> TiltGrid:
    grid = TiltGrid(270)
    for item in items[:4]:
        card = TiltCard(elide_title(item["title"]), f"{item['source']}  ·  {item['date']}", item["summary"], height=158)
        card.setToolTip(item["url"])
        card.clicked.connect(lambda u=item["url"]: open_url(u))
        grid.add(card)
    return grid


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
        icon.set_app(app, pkg)
        top = QHBoxLayout()
        top.addWidget(icon)
        top.addStretch(1)
        column.addLayout(top)
        column.addStretch(1)
        if big:
            column.addWidget(ui.lbl("TODAY'S STORY", "step"))
        column.addWidget(_wrapped(app.label, "h1" if big else "h3", 40))
        if big:
            column.addWidget(_wrapped(pkg.desc, "dim", 170))

    def mousePressEvent(self, e):
        self.clicked.emit(self.app)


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
    column.addWidget(ui.lbl("News", "h2"))
    for item in items[:count]:
        column.addWidget(NewsLine(item, compact))
    column.addStretch(1)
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
        button = QPushButton("Read")
        button.setObjectName("pill")
        button.clicked.connect(lambda: open_url(self.items[self.index]["url"]))
        row.addWidget(button)
        self.show_item(0)
        timer = QTimer(self)
        timer.setInterval(8000)
        timer.timeout.connect(lambda: self.show_item(self.index + 1))
        timer.start()

    def show_item(self, index):
        self.index = index % len(self.items)
        item = self.items[self.index]
        self.text.setText(f"📰  {item['source']}  ·  {item['title']}")
