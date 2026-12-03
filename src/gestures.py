# SPDX-License-Identifier: GPL-3.0-or-later
"""Touchpad and touchscreen gestures for the window, from Qt's own events. Mouse and keyboard are left alone.

Two fingers (or one finger on a screen) scroll lists and keep them gliding after the lift; a sideways
swipe goes back or forward, or turns the carousel under it; a pinch over the terminal sizes its text.
"""
from __future__ import annotations

import math
import time

from PyQt6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QPropertyAnimation, Qt
from PyQt6.QtGui import QInputDevice, QMouseEvent
from PyQt6.QtWidgets import QAbstractScrollArea, QAbstractSlider, QApplication, QLineEdit, QScrollArea, QWidget

import mobile as m

SWIPE = m.space(4)                  # 64 px sideways make a swipe
DOMINANCE = 2                       # and it has to be this many times more sideways than up or down (rho ** 2)
WINDOW = m.duration(m.GRID) / 1000  # seconds of movement the lift-off speed is measured over
ZOOM_RATIO = 2 ** 0.25              # one text step, the type scale's ratio
ZOOM_STEPS = (-2, 4)
TERM_TEXT = 13                      # the window's own text size, step 0

TOUCH_MOUSE = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease,
               QEvent.Type.MouseButtonDblClick)


def coast_plan(speed: float) -> tuple:
    """(distance in px, milliseconds) of the glide after lifting at `speed` px/s. With a cubic ease-out
    the glide starts at 3 * distance / time, so it leaves the finger at the finger's own speed."""
    ms = m.duration(0)
    for _ in range(20):             # converges fast: the time grows only with the logarithm of the distance
        ms = m.duration(speed * ms / 3000)
    return speed * ms / 3000, ms


class Stroke:
    """One gesture from touch-down to lift: which way it goes, how far, and how fast it ended."""

    def __init__(self, clock):
        self.clock = clock
        self.x = self.y = 0.0
        self.axis = ""              # "x" or "y", once it has moved far enough to tell
        self.fired = False
        self.samples: list = []

    def add(self, dx: float, dy: float) -> tuple:
        """Returns the movement to apply now (everything so far, when the direction has just been settled)."""
        self.x += dx
        self.y += dy
        self.samples.append((self.clock(), dx, dy))
        if self.axis:
            return dx, dy
        if max(abs(self.x), abs(self.y)) < QApplication.startDragDistance():
            return 0, 0
        self.axis = "x" if abs(self.x) > DOMINANCE * abs(self.y) else "y"
        return self.x, self.y

    def speed(self) -> float:
        """px/s along the axis just before now; 0 when the fingers rested before lifting."""
        since = self.clock() - WINDOW
        recent = [s for s in self.samples if s[0] >= since]
        return sum(s[1 if self.axis == "x" else 2] for s in recent) / WINDOW


def ancestors(w: QWidget):
    while w is not None:
        yield w
        if w.isWindow():
            return
        w = w.parentWidget()


def own_scrolling(w: QWidget, axis: str) -> bool:
    """A text box, list or table around `w` that scrolls itself along `axis`: its gesture is left to Qt."""
    for a in ancestors(w):
        if isinstance(a, QAbstractScrollArea):
            if isinstance(a, QScrollArea):
                return False
            bar = a.horizontalScrollBar() if axis == "x" else a.verticalScrollBar()
            if bar.maximum() > bar.minimum():
                return True
    return False


def scroller(w: QWidget, axis: str):
    """The scroll bar of the nearest scrolling page around `w` that can move along `axis`."""
    for a in ancestors(w):
        if isinstance(a, QScrollArea):      # scrolls in pixels; text views and tables keep Qt's own handling
            if axis == "x" and a.objectName() != "strip" \
                    and a.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff:
                continue                    # a page that is a few pixels too wide must not swallow "back"
            bar = a.horizontalScrollBar() if axis == "x" else a.verticalScrollBar()
            if bar.maximum() > bar.minimum():
                return bar
    return None


class Gestures(QObject):
    def __init__(self, store, clock=time.monotonic):
        super().__init__(store)
        self.store, self.clock = store, clock
        self.stroke = None          # the touchpad gesture in progress
        self.touch = None           # (stroke, widget, last global position, press event copy) of a finger on the screen
        self.glide = None
        self.pinch = 1.0
        self._replaying = False
        self.zoom_text(0)
        QApplication.instance().installEventFilter(self)

    # ---- dispatch
    def eventFilter(self, obj, event):
        kind = event.type()
        if not (kind in TOUCH_MOUSE or kind in (QEvent.Type.Wheel, QEvent.Type.NativeGesture, QEvent.Type.KeyPress)):
            return False
        if self._replaying or not obj.isWidgetType() or obj.window() is not self.store:
            return False
        if kind == QEvent.Type.Wheel:
            return self.wheel(obj, event)
        if kind == QEvent.Type.NativeGesture:
            return self.native(obj, event)
        if kind == QEvent.Type.KeyPress:
            self.stop()
            return False
        if event.pointingDevice().type() == QInputDevice.DeviceType.TouchScreen:
            return self.finger(obj, event)
        if kind == QEvent.Type.MouseButtonPress:
            self.stop()
        return False

    # ---- gliding
    def stop(self):
        glide, self.glide = self.glide, None
        if glide is not None:
            try:
                glide.stop()
            except RuntimeError:    # went with its page
                pass

    def coast(self, bar, speed: float):
        """Keep `bar` moving after the fingers left at `speed` (px/s, positive moves the content down or right)."""
        distance, ms = coast_plan(speed)
        end = max(bar.minimum(), min(bar.maximum(), round(bar.value() - distance)))
        if abs(end - bar.value()) < m.GRID:
            return
        self.glide = QPropertyAnimation(bar, b"value", bar)
        self.glide.setDuration(ms)
        self.glide.setStartValue(bar.value())
        self.glide.setEndValue(end)
        self.glide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.glide.start()

    # ---- sideways
    def sideways(self, w: QWidget, dx: float) -> bool:
        """A swipe: fingers moving right (dx > 0) bring what is on the left, as on a page of text."""
        for a in ancestors(w):
            if hasattr(a, "turn"):                      # the carousel
                a.turn(-1 if dx > 0 else 1)
                return True
        if not self.store.stack.isAncestorOf(w):
            return False
        (self.store.go_back if dx > 0 else self.store.go_forward)()
        return True

    def moved(self, stroke: Stroke, w: QWidget, dx: float, dy: float) -> bool:
        """Apply a movement of the fingers. False when nothing here can use it."""
        dx, dy = stroke.add(dx, dy)
        if not stroke.axis:
            return True
        if own_scrolling(w, stroke.axis):
            return False
        bar = scroller(w, stroke.axis)
        if bar is not None:
            bar.setValue(round(bar.value() - (dx if stroke.axis == "x" else dy)))
            return True
        if stroke.axis == "x":
            if not stroke.fired and abs(stroke.x) >= SWIPE and abs(stroke.x) > DOMINANCE * abs(stroke.y):
                stroke.fired = self.sideways(w, stroke.x)
            return True
        return False

    def lifted(self, stroke: Stroke, w: QWidget):
        bar = scroller(w, stroke.axis) if stroke.axis and not own_scrolling(w, stroke.axis) else None
        if bar is not None:
            self.coast(bar, stroke.speed())

    # ---- touchpad: wheel events that have a beginning and an end (a mouse wheel's have neither)
    def wheel(self, w, e) -> bool:
        phase = e.phase()
        self.stop()
        if phase == Qt.ScrollPhase.NoScrollPhase or e.modifiers() & Qt.KeyboardModifier.ControlModifier \
                or any(isinstance(a, QAbstractSlider) for a in ancestors(w)):
            self.stroke = None
            return False
        if phase == Qt.ScrollPhase.ScrollMomentum:     # the system glides by itself: do not add to it
            self.stroke = None
            return False
        if phase == Qt.ScrollPhase.ScrollBegin or self.stroke is None:
            self.stroke = Stroke(self.clock)
        d = e.pixelDelta() if not e.pixelDelta().isNull() else e.angleDelta() / 8
        used = True
        if not d.isNull():
            used = self.moved(self.stroke, w, d.x(), d.y())
        if phase == Qt.ScrollPhase.ScrollEnd:
            stroke, self.stroke = self.stroke, None
            self.lifted(stroke, w)
        if used:
            e.accept()
        return used

    # ---- touchscreen: Qt turns an unclaimed finger into mouse events; hold the press until we know it is a tap
    def finger(self, w, e) -> bool:
        kind = e.type()
        if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            self.stop()
            self.touch = None
            if e.button() != Qt.MouseButton.LeftButton or isinstance(w, (QLineEdit, QAbstractSlider)) \
                    or not self.store.stack.isAncestorOf(w) and scroller(w, "x") is None:
                return False
            if any(isinstance(a, QAbstractSlider) for a in ancestors(w)):
                return False
            self.touch = (Stroke(self.clock), w, e.globalPosition(), e.clone())
            return True
        if self.touch is None:
            return False
        stroke, target, last, press = self.touch
        if kind == QEvent.Type.MouseMove:
            at = e.globalPosition()
            d = at - last
            self.moved(stroke, target, d.x(), d.y())
            self.touch = (stroke, target, at, press)
            return True
        self.touch = None
        if stroke.axis:                                 # a drag: the widget never hears of it
            self.lifted(stroke, target)
            return True
        self._replaying = True                          # a tap: deliver the press we held, then this release
        try:
            QApplication.sendEvent(target, press)
        finally:
            self._replaying = False
        return False

    # ---- pinch
    def native(self, w, e) -> bool:
        kind = e.gestureType()
        if kind == Qt.NativeGestureType.BeginNativeGesture:
            self.pinch = 1.0
            return False
        if kind != Qt.NativeGestureType.ZoomNativeGesture or not (w is self.store.term or self.store.term.isAncestorOf(w)):
            return False
        self.pinch *= max(0.1, 1 + e.value())
        steps = int(math.log(self.pinch) / math.log(ZOOM_RATIO))    # whole steps, towards zero
        if steps:
            self.pinch /= ZOOM_RATIO ** steps
            self.zoom_text(steps)
        e.accept()
        return True

    def zoom_text(self, steps: int):
        try:
            now = int(self.store.cfg.get("term_zoom", 0))
        except (TypeError, ValueError):
            now = 0
        level = max(ZOOM_STEPS[0], min(ZOOM_STEPS[1], now + steps))
        if steps:
            self.store.cfg["term_zoom"] = level         # saved with the configuration when the store closes
        view = self.store.term.view
        view.setStyleSheet(f"QPlainTextEdit {{ font-size: {round(TERM_TEXT * ZOOM_RATIO ** level)}px; }}" if level else "")
