"""Headless UI test: the store opens on the persisted catalogue, shows related software, and follows a background refresh live.
Skipped when PyQt6 is not installed.  Run: python3 -m unittest tests.test_ui   (uses QT_QPA_PLATFORM=offscreen)"""
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

# This suite is intentionally headless.  Respecting a desktop session's
# Wayland/XCB setting makes Qt load a display plugin during unittest discovery
# and can abort the entire test process on machines without a usable display.
os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNI = os.path.abspath(os.environ.get("UNI_PATH") or os.path.join(ROOT, "..", "UNI-pkg-manager"))
sys.path[:0] = [os.path.join(ROOT, "src"), UNI, os.path.join(ROOT, "tests")]
import importlib.util   # noqa: E402

# The catalogue fixtures live with the engine. Loaded by path: both projects have a "tests" folder.
_spec = importlib.util.spec_from_file_location("uni_catalogue_fixtures", os.path.join(UNI, "tests", "test_catalogue.py"))
T = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(T)

try:
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QLabel
    HAVE_QT = True
except ImportError:      # pragma: no cover
    HAVE_QT = False


def wait_for(cond, timeout=8.0):
    from PyQt6.QtTest import QTest
    for _ in range(int(timeout * 20)):
        if cond():
            return True
        QTest.qWait(50)
    return cond()


@unittest.skipUnless(HAVE_QT, "PyQt6 not installed")
class UiLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qapp = QApplication.instance() or QApplication([])

    def setUp(self):
        self.dir = T.fresh_env(self)
        cfg = tempfile.mkdtemp(prefix="sstore-cfg-")
        os.environ["XDG_CONFIG_HOME"] = cfg
        self.addCleanup(os.environ.pop, "XDG_CONFIG_HOME", None)
        self.srcs = T.sources()
        # enough unrelated "discord*" packages that the visible head of the results cannot swallow every relation
        self.filler = [T.R("aur", f"discord-stats-{i}", "1", "Chat statistics", votes=1000 + i) for i in range(8)]
        self.srcs[1].set(T.AUR + self.filler)
        T.index.refresh(lambda m: None, source_list=self.srcs, enrich=False)
        import isolated
        isolated.isolate(self)
        import app as A
        self.A = A
        # the config path is read once at import: point it at this test's own folder
        real = A.bk.CONFIG_PATH
        A.bk.CONFIG_PATH = os.path.join(cfg, "sunshine-store", "config.json")
        self.addCleanup(setattr, A.bk, "CONFIG_PATH", real)
        # the made-up catalogue is Arch's, whatever system runs the tests
        A.bk.save_config({"sources": ["aur", "pacman", "flatpak"], "hierarchy": ["aur", "pacman", "flatpak"]})
        self.store = self.make_store()

    def make_store(self):
        store = self.A.Store()
        store.show()
        self.addCleanup(store.close)
        return store

    def labels(self, page=None):
        page = page or self.store.results
        return [w.text() for w in page.inner.findChildren(QLabel) if w.text()]

    def test_opens_on_cached_catalogue_without_any_refresh(self):
        self.assertTrue(T.index.exists())
        self.assertFalse(self.store._building, "no refresh was needed to show the catalogue")

    def test_search_shows_related_groups_and_survives_a_live_generation(self):
        st = self.store
        st.search.setText("discord")
        st.do_search()
        self.assertTrue(wait_for(lambda: st.results.inner.findChildren(self.A.Row)))
        heads = [t for t in self.labels() if t.startswith(("Clients", "Plugins"))]
        self.assertIn("Clients & front-ends for Discord", heads)
        gen = st._gen
        # a background refresh (another "process") publishes a new generation containing a brand-new client
        srcs = self.srcs
        srcs[1].set(T.AUR + self.filler + [T.R("aur", "newcord", "0.1", "Terminal Discord client written in Zig", votes=2)])
        th = threading.Thread(target=lambda: T.index.refresh(lambda m: None, source_list=srcs, enrich=False))
        th.start()
        self.assertTrue(wait_for(lambda: st._gen != gen and not th.is_alive(), 15))
        self.assertTrue(wait_for(lambda: any("newcord" in t for t in self.labels()), 8))
        self.assertEqual(st.search.text(), "discord", "the query is left alone")
        self.assertTrue(any("NEW" in t for t in self.labels()), "new discovery is badged")
        self.assertIn("Catalogue updated", st.status.text())

    def test_stale_source_is_called_out_in_results(self):
        from uni.engine import sources          # a system without Flatpak does not report on Flathub
        patched = mock.patch.object(sources, "default_sources", return_value=self.srcs)
        patched.start()
        self.addCleanup(patched.stop)
        db = T.cat.connect()
        db.execute("UPDATE source_sync_state SET last_success=last_success-864000, status='error', error='offline' WHERE source='flatpak'")
        db.close()
        st = self.store
        st.search.setText("firefox")
        st.do_search()
        self.assertTrue(wait_for(lambda: st.results.inner.findChildren(self.A.Row)))
        self.assertTrue(any("Flathub results are from" in t for t in self.labels()))


@unittest.skipUnless(HAVE_QT, "PyQt6 not installed")
class UiQueue(UiLive):
    """Queue two changes and apply them with harmless commands in place of the real ones."""

    def fake_plan(self, codes):
        from uni.engine import actions

        def plan(changes, remember=True, helper=None):
            return [actions.Step(f"step {c.label}", ["sh", "-c", f"exit {codes[c.ref]}"], [c]) for c in changes]
        real = actions.plan
        actions.plan = plan
        self.addCleanup(setattr, actions, "plan", real)
        self.asked = []
        self.store.confirm = lambda title, text, yes="Run": self.asked.append((title, text)) or True

    def queue_two(self):
        from uni.engine import backend as bk
        for name in ("one", "two"):
            self.store.toggle_queue(bk.Pkg(name=name, source="pacman"))
        self.assertEqual(self.store.queue_nav.text(), "Queue  2")

    def test_apply_empties_the_queue_and_it_persists(self):
        self.fake_plan({"one": 0, "two": 0})
        self.queue_two()
        self.assertEqual(len(self.A.ops.entries()), 2)
        self.store.go("queue")
        self.store.apply_queue()
        self.assertTrue(wait_for(lambda: self.store.chain is None and not self.store.term.busy))
        self.assertEqual(self.store.queue, [])
        self.assertEqual(self.A.ops.entries(), [])
        done = self.A.ops.history_entries()
        self.assertEqual([(e["op"], e["origin"], e["rc"]) for e in done], [("install", "store", 0)])

    def test_a_failure_stops_the_run_and_keeps_what_is_left(self):
        self.fake_plan({"one": 1, "two": 0})
        self.queue_two()
        self.store.apply_queue()
        self.assertTrue(wait_for(lambda: self.store.chain is None and not self.store.term.busy))
        self.assertEqual([c.ref for c in self.store.queue], ["one", "two"])

    def test_pressing_plus_twice_takes_it_out_again(self):
        from uni.engine import backend as bk
        pkg = bk.Pkg(name="one", source="pacman")
        self.store.toggle_queue(pkg)
        self.store.toggle_queue(pkg)
        self.assertEqual(self.store.queue, [])


@unittest.skipUnless(HAVE_QT, "PyQt6 not installed")
class UiEngine(UiLive):
    """Updates and rules, history, upkeep and build files, on made-up answers."""

    def shows(self, page, words):
        return wait_for(lambda: any(words in w.text() for w in page.findChildren(QLabel)))

    def answers(self, **values):
        for name, value in values.items():
            how = {"side_effect": value} if isinstance(value, Exception) else {"return_value": value}
            patch = mock.patch.object(self.A.ops, name, **how)
            patch.start()
            self.addCleanup(patch.stop)

    def test_updates_say_why_update_everything_cannot_run_and_rules_can_be_removed(self):
        ops = self.A.ops
        item = ops.updates.Item("pacman", "<b>nano</b>", "1.0-1", "2.0-1")
        rule = ops.rules.Rule("aur", "netflix", "hold")
        self.answers(check_updates=ops.Updates([item], [], [], [rule], "rules hold apt packages"),
                     update_all=ValueError("rules hold apt packages"))
        self.store.go("updates")
        page = self.store.updates_page
        self.assertTrue(self.shows(page, "rules hold apt packages"))
        self.assertTrue(self.shows(page, "<b>nano</b>"), "names from outside are not markup")
        self.assertTrue(self.shows(page, "netflix: held"))
        self.store.full_update()
        self.assertTrue(wait_for(lambda: self.store.chain is None and "rules hold" in self.store.status.text()))

    def test_history_upkeep_and_an_app_pages_new_tabs(self):
        ops = self.A.ops
        ops.history.record("install", [{"source": "pacman", "name": "htop", "before": False}], [["x"]], 0, 0.0)
        found = ops.buildfiles.BuildFile("aur", "discord", "discord", "PKGBUILD", "https://example.org", "pkgname=<i>x</i>")
        self.answers(upkeep_sources=["pacman"], orphans=["libfoo"], leftovers=(["/etc/a.pacnew"], 0),
                     other_versions=["0.9-1"], build_file=found)
        self.store.go("history")
        self.assertTrue(self.shows(self.store.history_page, "pacman:htop"))
        self.store.go("upkeep")
        from PyQt6.QtWidgets import QPlainTextEdit
        self.assertTrue(wait_for(lambda: any("/etc/a.pacnew" in v.toPlainText()
                                             for v in self.store.upkeep_page.findChildren(QPlainTextEdit))))
        self.store.open_versions("pacman", "discord")
        self.assertEqual([t for t, _ in self.store.detail.extra_tabs], ["Versions", "Build files"])
        self.store.detail.tab_named("Build files")
        self.assertTrue(wait_for(lambda: any(v.toPlainText() == found.text
                                             for v in self.store.detail.body.findChildren(QPlainTextEdit))))


# the parent's tests need not run a second time
for _name in [n for n in vars(UiLive) if n.startswith("test_")]:
    setattr(UiQueue, _name, None)
    setattr(UiEngine, _name, None)


if __name__ == "__main__":
    unittest.main()
