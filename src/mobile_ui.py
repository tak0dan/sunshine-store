# SPDX-License-Identifier: GPL-3.0-or-later
"""The window under the mobile layout: bottom navigation, large targets and nothing wider than the screen.

Like layouts_ui, `ui` is the running app module (passed to init). Every function can be undone,
because the layout can be changed while the store runs.
"""
from __future__ import annotations

import textwrap

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer
from PyQt6.QtWidgets import (QBoxLayout, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QRadioButton,
                             QScrollArea, QScrollBar, QSizePolicy, QWidget)

import mobile as m

PRIMARY = ("home", "installed", "updates", "addons")          # four places and "More": five targets fit 360 px
NARROWEST = 320
ANY = 16777215                                                # QWIDGETSIZE_MAX
ui = None


def init(module) -> None:
    global ui
    ui = module


def active() -> bool:
    return ui.LAYOUT.id == m.ID


def qss() -> str:
    tall = m.TOUCH - 2                                        # the style sheet's height excludes the 1 px border
    half, body, small = m.TOUCH // 2, m.text(0), m.text(-2)
    return f"""
QWidget {{ font-size: {body}px; }}
QLabel#h1 {{ font-size: {m.text(2)}px; }}
QLabel#h2 {{ font-size: {m.text(1)}px; }}
QLabel#h3 {{ font-size: {body}px; }}
QLabel#step, QLabel#muted {{ font-size: {small}px; }}
QPushButton, QComboBox, QSpinBox, QToolButton {{ min-height: {tall}px; padding-top: 0; padding-bottom: 0; }}
QLineEdit, QLineEdit#search, QLineEdit#cmd {{ min-height: {tall}px; padding: 0 {m.PAD}px; font-size: {body}px; }}
QPushButton#round {{ min-width: {tall}px; max-width: {tall}px; max-height: {tall}px; border-radius: {half - 1}px; }}
QPushButton#queue, QPushButton#primary, QPushButton#danger {{ border-radius: {half}px; padding: 0 {m.PAD}px; }}
QPushButton#get, QToolButton#getarrow {{ min-height: {tall}px; }}
QPushButton#dockitem {{ min-height: {tall}px; padding: 0; border-radius: {m.RADIUS}px; font-size: {small}px; }}
QPushButton#setnav {{ padding: 0 {m.PAD}px; text-align: center; }}
QCheckBox, QRadioButton {{ min-height: {m.TOUCH}px; spacing: {m.PAD}px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: {m.space(1)}px; height: {m.space(1)}px; }}
QSlider {{ min-height: {m.TOUCH}px; }}
QSlider::handle:horizontal {{ width: {m.space(2)}px; margin: -{m.PAD}px 0; border-radius: {m.space(0)}px; }}
QMenu::item {{ padding: {m.PAD}px {m.space(1)}px; }}
"""


def strip(widgets) -> QScrollArea:
    """One row that scrolls sideways (by finger or two fingers) instead of forcing the window wider."""
    inner = QWidget()
    row = QHBoxLayout(inner)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(m.GAP)
    for w in widgets:
        row.addWidget(w)
    area = QScrollArea()
    area.setObjectName("strip")
    area.setWidget(inner)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setFixedHeight(m.TOUCH)
    area.setMinimumWidth(0)
    return area


class PillBar(QScrollArea):
    """The row of source filters under the search box: as tall as its pills, scrolling sideways when too wide."""

    def __init__(self, row):
        super().__init__()
        inner = QWidget()
        inner.setLayout(row)
        self.setWidget(inner)
        self.setObjectName("strip")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return self.widget().sizeHint()

    def minimumSizeHint(self):
        size = self.widget().sizeHint()
        size.setWidth(0)
        return size

    def eventFilter(self, obj, event):
        if obj is self.widget() and event.type() == QEvent.Type.LayoutRequest:
            self.updateGeometry()                            # pills were added or removed
        return super().eventFilter(obj, event)


def settings_nav(row, side, column, entries) -> None:
    """Settings' sidebar becomes a strip of categories above the page."""
    row.setDirection(QBoxLayout.Direction.TopToBottom)
    side.setMinimumWidth(0)
    side.setMaximumWidth(ANY)
    while column.count() and column.itemAt(column.count() - 1).spacerItem():
        column.takeAt(column.count() - 1)
    for b in entries:
        column.removeWidget(b)
    column.addWidget(strip(entries))


def _more_menu(store) -> QMenu:
    menu = QMenu(store)
    for key, emoji, label in store.views:
        if key not in PRIMARY:
            menu.addAction(f"{emoji}  {label}", lambda k=key: store.go(k))
    menu.addAction("⚙  Settings", lambda: store.go("settings"))
    menu.addAction("⌨  Terminal", store.term_btn.toggle)
    menu.addAction("🎲  Surprise me", store.surprise)
    return menu


def arrange(store) -> None:
    """After Store.arrange has placed the widgets for a "bottom" layout (or any other)."""
    on = active()
    if not hasattr(store, "more_btn"):
        if not on:
            return
        store.more_btn = QPushButton("⋯\nMore")
        store.more_btn.setObjectName("dockitem")
        store.more_btn.setCheckable(True)
        store.more_btn.clicked.connect(lambda _: _open_more(store))
        Fitter(store)
    for key, b in store.nav.items():
        b.setVisible(not on or key in PRIMARY)
        policy = QSizePolicy.Policy.Ignored if on and key in PRIMARY else QSizePolicy.Policy.Minimum
        b.setSizePolicy(policy, QSizePolicy.Policy.Fixed)
    store.more_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    store.more_btn.setVisible(on)
    store.update_btn.setVisible(not on)                       # the Updates page has the same button
    store.term_btn.setVisible(not on)                         # in "More"
    store.search_bar.layout().setContentsMargins(*((m.GUTTER, m.GAP, m.GUTTER, 0) if on else (24, 10, 24, 2)))
    store.pillbar.setContentsMargins(*((m.GUTTER, m.GAP, m.GUTTER, 0) if on else (32, 6, 32, 4)))
    store.header_box.setContentsMargins(*((m.GAP, m.GAP, m.GAP, m.GAP) if on else (14, 10, 14, 10)))
    store.header_box.setSpacing(m.GAP)
    finder = store.search_bar.layout()
    for side in (0, 2):
        finder.setStretch(side, 0 if on else 1)
    store.detail.head_box.setContentsMargins(*([m.GUTTER] * 4 if on else (26, 22, 26, 22)))
    if on:
        store.switch_box.addWidget(store.more_btn)
        store.detail.column.setContentsMargins(m.GUTTER, m.GAP, m.GUTTER, m.GAP)
        store.dock_box.setContentsMargins(m.GAP // 2, m.GAP // 2, m.GAP // 2, m.GAP // 2)
        store.dock_box.setStretch(0, 0)
        store.dock_box.setStretch(1, 1)                       # the switcher, between two empty stretches
        store.dock_box.setStretch(2, 0)
    else:
        store.dock_box.setContentsMargins(10, 6, 10, 8)
        restore(store)
        for page in _growing(store):
            page.inner.setMinimumHeight(0)
        store.detail.body.setMinimumHeight(0)
    store.setMinimumWidth(NARROWEST if on else 0)            # or the window could not get narrow enough to be fitted
    store.fitter.later()


def _open_more(store) -> None:
    store.more_btn.setChecked(False)
    menu = _more_menu(store)
    menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    corner = store.more_btn.mapToGlobal(store.more_btn.rect().topRight())
    size = menu.sizeHint()
    menu.popup(corner - type(corner)(size.width(), size.height()))


def _growing(store) -> list:
    return [p for p in (getattr(store, name, None) for name in ("queue_page", "updates_page", "history_page", "upkeep_page"))
            if p is not None]


def restore(store) -> None:
    for layout in getattr(store, "flipped", []):
        try:
            layout.setDirection(QBoxLayout.Direction.LeftToRight)
        except RuntimeError:                                  # its page was rebuilt meanwhile
            pass
    store.flipped = []


def _in_list(w) -> bool:
    """Cards and rows have a fixed height and elide their own text."""
    while w is not None:
        if w.objectName() in ("card", "row"):
            return True
        w = w.parentWidget()
    return False


def fit(store) -> None:
    """Nothing wider than the window: long texts wrap, fixed widths give way and rows that
    cannot fit become columns."""
    if not active():
        return
    restore(store)
    room = max(1, store.width() - 5 * m.GUTTER)               # page margins, a panel's own and a scroll bar
    chars = max(12, (room - m.TOUCH) // (m.text(0) // 2 + 1))
    for w in store.findChildren(QWidget):
        if room // 2 < w.minimumWidth() < w.maximumWidth() and w.window() is store and w is not store:
            w.setMinimumWidth(0)                              # "at least this wide" gives way first
        if isinstance(w, QLabel) and not _in_list(w):
            if not w.wordWrap() and w.sizeHint().width() > room // 3:
                w.setWordWrap(True)
                w.setMinimumWidth(0)
        elif isinstance(w, QComboBox):
            w.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            w.setMinimumContentsLength(8)
        elif isinstance(w, (QCheckBox, QRadioButton, QPushButton)):
            if w.sizeHint().width() > room and "\n" not in w.text():
                w.setText(textwrap.fill(w.text(), chars))
        if w.minimumWidth() > room and w.window() is store:
            fixed = w.maximumWidth() == w.minimumWidth()
            w.setMinimumWidth(0)
            if fixed:
                w.setMaximumWidth(room)
    for w in store.findChildren(QWidget):
        w.updateGeometry()                                    # layouts cache sizes of pages that were not on screen
    own = (store.header_box, store.switch_box, store.dock_box)
    for layout in reversed(store.findChildren(QBoxLayout)):       # the innermost first
        if layout in own or layout is store.pillbar or layout.direction() != QBoxLayout.Direction.LeftToRight:
            continue
        holder = layout.parentWidget()
        if holder is not None and isinstance(holder.parentWidget(), QWidget) \
                and holder.parentWidget().parentWidget() is not None \
                and holder.parentWidget().parentWidget().objectName() == "strip":
            continue                                          # a strip scrolls sideways on purpose
        if layout.minimumSize().width() > room:
            layout.setDirection(QBoxLayout.Direction.TopToBottom)
            store.flipped.append(layout)
    for page in _growing(store):                              # wrapped text and stacked rows need their full height
        page.inner.setMinimumHeight(0)
        lay = page.inner.layout()
        if page is store.stack.currentWidget() and lay.hasHeightForWidth():
            page.inner.setMinimumHeight(lay.totalHeightForWidth(page.viewport().width()))
    body = store.detail.body                                  # one scroll, not a small one inside another
    inner = body.inner.layout()
    body.setMinimumHeight(max(m.space(8), inner.totalHeightForWidth(store.width() - 2 * m.GUTTER)
                              if inner.hasHeightForWidth() else inner.sizeHint().height()))


class Fitter(QObject):
    """Runs fit() once after pages are (re)built or the window changes width."""

    def __init__(self, store):
        super().__init__(store)
        self.store = store
        store.fitter, store.flipped = self, []
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: fit(store))
        ui.QApplication.instance().installEventFilter(self)

    def later(self):
        if not self.timer.isActive():
            self.timer.start(0)

    def eventFilter(self, obj, event):
        kind = event.type()
        if (kind == QEvent.Type.Show or (kind == QEvent.Type.Resize and obj is self.store)) \
                and obj.isWidgetType() and not isinstance(obj, QScrollBar) \
                and obj.window() is self.store and active():
            self.later()              # not for scroll bars: fitting makes them come and go, which would never end
        return False
