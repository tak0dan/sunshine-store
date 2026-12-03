"""The mobile layout and the gestures: who gets them, that nothing is wider than a phone, and that
synthesized touch, touchpad, mouse and keyboard events do what they should. Real hardware is not tested."""
import os
import unittest
from unittest import mock

import test_ui as U                      # the same headless catalogue fixtures
from test_ui import HAVE_QT, wait_for

import mobile                            # noqa: E402  (test_ui put src/ on the path)
import layouts                           # noqa: E402

if HAVE_QT:
    from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
    from PyQt6.QtGui import QInputDevice, QMouseEvent, QNativeGestureEvent, QPointingDevice, QWheelEvent
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QPushButton, QScrollArea

P = Qt.ScrollPhase if HAVE_QT else None


class Choice(unittest.TestCase):
    def test_mobile_is_the_default_only_on_android(self):
        for android, expected in ((True, "mobile"), (False, "modern")):
            with mock.patch.object(mobile, "is_android", return_value=android):
                self.assertEqual(mobile.layout_id({}), expected)
                self.assertEqual(mobile.layout_id({"layout": "mobile"}), "mobile")      # any system may choose it
                self.assertEqual(mobile.layout_id({"layout": "classic"}), "classic")    # and Android may leave it
                self.assertEqual(mobile.narrow_terminal({}), android)
                self.assertTrue(mobile.narrow_terminal({}, ["--mobile"]))
                self.assertFalse(mobile.narrow_terminal({"layout": "mobile"}, ["--desktop"]))

    def test_layout_numbers_come_from_the_formulas(self):
        x = layouts.get("mobile")
        self.assertEqual((x.card_width, x.card_height, x.gap, x.side),
                         (360 - 2 * mobile.GUTTER, mobile.space(6), mobile.GAP, mobile.GUTTER))
        self.assertEqual((mobile.PAD, mobile.TOUCH, mobile.GAP), (12, 52, 8))
        self.assertGreaterEqual(mobile.TOUCH, 48)


class Window(U.UiLive):
    """Inherits the fixtures; the inherited desktop tests are switched off below."""
    LAYOUT = "mobile"

    @classmethod
    def tearDownClass(cls):
        QApplication.instance().setStyleSheet("")

    def make_store(self):
        A = self.A
        cfg = A.bk.load_config()
        cfg.update(onboarded=True, layout=self.LAYOUT, show_news=False, check_updates=False)
        A.bk.save_config(cfg)
        A.set_layout(cfg)
        self.addCleanup(A.set_layout, {"layout": "modern"})
        # nothing outside the fixtures: no look at this computer's updates, nothing fetched
        for owner, name, value in ((A.ops, "check_updates", A.ops.Updates([], [], [], [])), (A.ops, "upkeep_sources", []),
                                   (A.ops, "leftovers", ([], 0)), (A.addons, "browse", ([], 0))):
            patch = mock.patch.object(owner, name, return_value=value)
            patch.start()
            self.addCleanup(patch.stop)
        app = QApplication.instance()
        if app.styleSheet() != A.build_qss():
            app.setStyleSheet(A.build_qss())
        store = A.Store()
        self.addCleanup(self.dispose, store)
        store.resize(360, 800)
        store.show()
        QTest.qWait(100)
        return store

    def dispose(self, store):
        """Closed stores stay in memory for the run; their filters must not keep looking at every event."""
        store.close()
        for watcher in (store, store.gestures, getattr(store, "fitter", None)):
            if watcher is not None:
                QApplication.instance().removeEventFilter(watcher)

    def results(self):
        s = self.store
        s.search.setText("discord")
        s.do_search()
        self.assertTrue(wait_for(lambda: s.results.findChildren(self.A.Row) and s.stack.currentWidget() is s.results))
        QTest.qWait(300)
        return s.results

    def open_first(self):
        self.store.open_app(self.store.results.findChildren(self.A.Row)[0].app)
        QTest.qWait(300)

    def assert_fits(self, where):
        QTest.qWait(150)
        s = self.store
        self.assertEqual((s.width(), s.height()), (360, 800), where)
        for area in s.findChildren(QScrollArea):
            if area.isVisible() and area.objectName() != "strip" and area.widget():
                self.assertLessEqual(area.widget().minimumSizeHint().width(), area.viewport().width(), f"{where}: {type(area).__name__}")

    def test_a_long_unbroken_text_does_not_widen_a_page(self):
        import ops_ui
        self.assertLess(ops_ui.box(ops_ui.plain("/etc/" + "x" * 200)).minimumSizeHint().width(), 360)

    def test_every_page_fits_a_360_by_800_screen(self):
        s = self.store
        self.results()
        self.assert_fits("results")
        s.open_app(s.results.findChildren(self.A.Row)[0].app)
        self.assert_fits("detail")
        for page in ("home", "installed", "updates", "queue", "history", "upkeep", "addons", "widgets", "windows", "settings"):
            s.go(page)
            self.assert_fits(page)
        for key in s.settings.pages:
            s.settings.show_section(key)
            self.assert_fits("settings/" + key)
        s.term_btn.setChecked(True)
        self.assert_fits("terminal")

    def test_bottom_navigation_and_large_targets(self):
        s = self.store
        bar = [s.nav[k] for k in ("home", "installed", "updates", "addons")] + [s.more_btn]
        for b in bar + [s.back_btn, s.search_btn, s.queue_nav]:
            self.assertTrue(b.isVisible())
            self.assertGreaterEqual(min(b.width(), b.height()), 48, b.text())
            self.assertLessEqual(b.mapTo(s, QPoint(b.width(), 0)).x(), 360)
        self.assertGreater(bar[0].mapTo(s, QPoint(0, 0)).y(), 700)
        self.assertFalse(s.nav["settings"].isVisible())
        self.assertIn("Settings", " ".join(a.text() for a in self.A.mobile_ui._more_menu(s).actions()))

    def test_switching_to_a_desktop_layout_undoes_it(self):
        s = self.store
        s.go("settings")
        QTest.qWait(150)
        s.set_layout_id("modern")
        QTest.qWait(200)
        self.assertFalse(s.more_btn.isVisible())
        self.assertTrue(s.update_btn.isVisible() and s.term_btn.isVisible() and s.nav["widgets"].isVisible())
        self.assertEqual(s.flipped, [])
        s.set_layout_id("mobile")
        QTest.qWait(200)
        self.assertTrue(s.more_btn.isVisible())

    # ---- nothing the desktop layout can do is missing
    def test_every_page_and_function_is_still_reachable(self):
        s, A = self.store, self.A
        menu = " | ".join(a.text() for a in A.mobile_ui._more_menu(s).actions())
        for key, _emoji, label in s.views:
            self.assertTrue(s.nav[key].isVisible() or label in menu, key)
        for word in ("Settings", "Terminal", "Surprise"):
            self.assertIn(word, menu)
        self.assertTrue(s.queue_nav.isVisible() and s.search_btn.isVisible() and s.back_btn.isVisible())
        s.go("updates")
        self.assertTrue(wait_for(lambda: any("Update everything" in b.text() for b in s.updates_page.findChildren(QPushButton))))
        self.assertEqual(set(s.settings.entries), {k for k, *_ in A.Settings.SECTIONS} - ({"password"} if A.bk.WINDOWS else set()))
        self.assertEqual(len(layouts.LAYOUTS), 9)

    def test_a_start_up_flag_does_not_replace_the_saved_layout(self):
        self.addCleanup(setattr, mobile, "forced", "")
        mobile.forced = "desktop"
        self.assertEqual(mobile.layout_id({"layout": "mobile"}), "modern")
        self.assertEqual(mobile.layout_id({"layout": "gaming"}), "gaming")
        mobile.forced = "mobile"
        cfg = {"layout": "gaming"}
        self.assertEqual((mobile.layout_id(cfg), cfg), ("mobile", {"layout": "gaming"}))
        self.store.set_layout_id("classic")
        self.assertEqual((mobile.forced, self.A.LAYOUT.id), ("", "classic"))

    # ---- touchpad
    def swipe(self, widget, dx, dy, steps=8, rest=0.0):
        """A two-finger gesture as Qt delivers it: begin, updates with pixel deltas, end."""
        now = [100.0]
        self.store.gestures.clock = lambda: now[0]
        at = QPointF(widget.width() / 2, widget.height() / 2)

        def send(phase, x, y):
            e = QWheelEvent(at, widget.mapToGlobal(at), QPoint(x, y), QPoint(x * 8, y * 8), Qt.MouseButton.NoButton,
                            Qt.KeyboardModifier.NoModifier, phase, False)
            QApplication.sendEvent(widget, e)
        send(P.ScrollBegin, 0, 0)
        for _ in range(steps):
            now[0] += 0.016
            send(P.ScrollUpdate, dx, dy)
        now[0] += rest
        send(P.ScrollEnd, 0, 0)

    def scrolled_page(self):
        page = self.results()
        bar = page.verticalScrollBar()
        self.assertTrue(wait_for(lambda: bar.maximum() > 500), bar.maximum())
        return page, bar

    def test_two_fingers_scroll_one_to_one_and_glide(self):
        page, bar = self.scrolled_page()
        self.swipe(page.viewport(), 0, -20, rest=1.0)             # rested before lifting: no glide
        self.assertEqual(bar.value(), 160)
        self.assertIsNone(self.store.gestures.glide)
        bar.setValue(0)
        self.swipe(page.viewport(), 0, -20)
        lifted = bar.value()
        self.assertEqual(lifted, 160)
        self.assertTrue(wait_for(lambda: bar.value() > lifted + 50, 2))
        self.swipe(page.viewport(), 0, -2, steps=1, rest=1.0)     # touching again stops the glide
        stopped = bar.value()
        QTest.qWait(200)
        self.assertEqual(bar.value(), stopped)

    def test_a_glide_starts_at_the_fingers_speed(self):
        import gestures
        distance, ms = gestures.coast_plan(1000)
        self.assertAlmostEqual(3 * distance / (ms / 1000), 1000, delta=10)
        self.assertEqual(gestures.coast_plan(0)[0], 0)

    def test_sideways_swipe_goes_back_and_forward_once(self):
        s = self.store
        self.results()
        self.open_first()
        self.swipe(s.detail.body.viewport(), 20, 1, steps=20)
        self.assertIs(s.stack.currentWidget(), s.results)
        self.swipe(s.results.viewport(), -20, 0, steps=20)
        self.assertIs(s.stack.currentWidget(), s.detail)

    def test_sideways_swipe_turns_the_carousel(self):
        s = self.store
        s.go("home")
        self.assertTrue(wait_for(lambda: s.home.findChildren(self.A.Hero)))
        QTest.qWait(1500)                                          # the page is built twice: from memory, then fresh
        hero = s.home.findChildren(self.A.Hero)[-1]
        before, page = hero.index, s.stack.currentWidget()
        self.swipe(hero, -20, 0)
        self.assertEqual(hero.index, (before + 1) % len(hero.apps))
        self.assertIs(s.stack.currentWidget(), page)

    def test_a_mouse_wheel_and_the_keyboard_work_as_before(self):
        page, bar = self.scrolled_page()
        at = QPointF(50, 50)
        e = QWheelEvent(at, page.viewport().mapToGlobal(at), QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, P.NoScrollPhase, False)
        QApplication.sendEvent(page.viewport(), e)
        self.assertGreater(bar.value(), 0)
        self.assertIsNone(self.store.gestures.glide)
        s = self.store
        self.open_first()
        s.activateWindow()
        self.assertTrue(wait_for(s.isActiveWindow, 3))
        QTest.qWait(300)
        QTest.keyClick(s, Qt.Key.Key_Left, Qt.KeyboardModifier.AltModifier)
        self.assertTrue(wait_for(lambda: s.stack.currentWidget() is s.results, 4),
                        (type(s.stack.currentWidget()).__name__, [e[0] for e in s.history.entries], s.history.at,
                         type(QApplication.focusWidget()).__name__))

    def test_a_mouse_click_opens_a_row(self):
        row = self.results().findChildren(self.A.Row)[0]
        QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(100, 20))
        self.assertIs(self.store.stack.currentWidget(), self.store.detail)

    def test_a_text_box_inside_a_page_keeps_its_own_scrolling(self):
        from PyQt6.QtWidgets import QPlainTextEdit
        page = self.results()
        box = QPlainTextEdit("\n".join(str(n) * 200 for n in range(200)))
        box.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        box.setFixedHeight(200)
        page.v.insertWidget(0, box)
        QTest.qWait(300)
        self.swipe(box.viewport(), -30, 0)                         # sideways in the text: not "forward"
        self.assertIs(self.store.stack.currentWidget(), page)
        before = page.verticalScrollBar().value()
        self.swipe(box.viewport(), 0, -20)
        self.assertEqual(page.verticalScrollBar().value(), before)

    # ---- touchscreen. PyQt6 cannot inject touch points, so these are what Qt makes of an unclaimed finger:
    # mouse events carrying the touchscreen as their device, sent to the window so Qt routes and grabs them.
    def finger(self, widget, *points):
        if not hasattr(Window, "screen_device"):
            Window.screen_device = QPointingDevice("test screen", 4711, QInputDevice.DeviceType.TouchScreen,
                                                   QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 5, 0)
        s = self.store
        spots = [widget.mapTo(s, QPoint(100, 20)) + QPoint(*p) for p in points]
        K, left, none = QEvent.Type, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton

        def send(kind, spot, button, held):
            at = QPointF(spot)
            e = QMouseEvent(kind, at, at, QPointF(s.mapToGlobal(spot)), button, held, Qt.KeyboardModifier.NoModifier,
                            Window.screen_device)
            QApplication.sendEvent(s.windowHandle(), e)
            QTest.qWait(10)
        send(K.MouseButtonPress, spots[0], left, left)
        for spot in spots[1:]:
            send(K.MouseMove, spot, none, left)
        send(K.MouseButtonRelease, spots[-1], left, none)
        QTest.qWait(30)

    def test_a_tap_opens_a_row(self):
        row = self.results().findChildren(self.A.Row)[0]
        self.finger(row, (0, 0))
        self.assertIs(self.store.stack.currentWidget(), self.store.detail)

    def test_a_dragging_finger_scrolls_and_opens_nothing(self):
        page, bar = self.scrolled_page()
        row = page.findChildren(self.A.Row)[1]
        self.finger(row, (0, 0), (0, -30), (0, -60), (0, -90))
        self.assertIs(self.store.stack.currentWidget(), page)
        self.assertGreaterEqual(bar.value(), 80)

    def test_a_tap_presses_a_button_once(self):
        page = self.results()
        button = page.findChildren(self.A.Row)[1].add
        pressed = []
        button.clicked.connect(lambda: pressed.append(1))
        self.finger(button, (-100 + button.width() // 2, -20 + button.height() // 2))
        self.assertEqual(pressed, [1])

    def test_a_sideways_finger_goes_back(self):
        s = self.store
        self.results()
        self.open_first()
        QTest.qWait(200)
        self.finger(s.detail.title, (0, 0), (40, 0), (90, 0), (130, 0))       # the page's head: on screen
        self.assertIs(s.stack.currentWidget(), s.results)

    # ---- pinch
    def pinch(self, widget, *values):
        pad = QPointingDevice.primaryPointingDevice()
        at = QPointF(10, 10)
        for kind, value in [(Qt.NativeGestureType.BeginNativeGesture, 0.0)] + [(Qt.NativeGestureType.ZoomNativeGesture, v) for v in values]:
            QApplication.sendEvent(widget, QNativeGestureEvent(kind, pad, 2, at, at, at, value, QPointF()))

    def test_pinch_sizes_the_terminal_text(self):
        s = self.store
        s.term_btn.setChecked(True)
        QTest.qWait(100)
        view = s.term.view
        self.pinch(view.viewport(), 0.1, 0.1)                      # 1.21: one step
        self.assertEqual(s.cfg["term_zoom"], 1)
        self.assertIn("font-size: 15px", view.styleSheet())
        self.pinch(view.viewport(), *[-0.5] * 10)
        self.assertEqual(s.cfg["term_zoom"], -2)
        self.pinch(s.search, 0.5)                                  # elsewhere a pinch is not taken
        self.assertEqual(s.cfg["term_zoom"], -2)


class Desktop(Window):
    LAYOUT = "modern"

    def test_the_desktop_layout_has_no_phone_parts(self):
        s = self.store
        self.assertFalse(hasattr(s, "more_btn"))
        self.assertTrue(s.nav["settings"].isVisible() and s.update_btn.isVisible())


def load_tests(loader, tests, pattern):
    """Only this file's own tests: the base classes' tests run in their own places."""
    import unittest as u
    suite = u.TestSuite(loader.loadTestsFromTestCase(Choice))
    for cls, names in ((Window, [n for n in vars(Window) if n.startswith("test_")]),
                       (Desktop, ["test_the_desktop_layout_has_no_phone_parts", "test_two_fingers_scroll_one_to_one_and_glide",
                                  "test_a_mouse_click_opens_a_row", "test_a_tap_opens_a_row",
                                  "test_a_dragging_finger_scrolls_and_opens_nothing",
                                  "test_a_mouse_wheel_and_the_keyboard_work_as_before"])):
        if HAVE_QT:
            suite.addTests(cls(n) for n in names)
    return suite


if __name__ == "__main__":
    unittest.main()
