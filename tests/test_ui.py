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
sys.path[:0] = [os.path.join(ROOT, "src"), UNI]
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
        import app as A
        self.A = A
        # The catalogue is deliberately an Arch fixture on every runner; do
        # not let Ubuntu/macOS source detection hide its pacman/AUR rows.
        old_sources, old_order, old_refresh = A.bk.SOURCES, A.bk.DEFAULT_ORDER, A.bk.refresh_sources
        A.bk.SOURCES = ("pacman", "aur", "flatpak")
        A.bk.DEFAULT_ORDER = A.bk.SOURCES
        A.bk.refresh_sources = lambda _cfg: None
        self.addCleanup(setattr, A.bk, "SOURCES", old_sources)
        self.addCleanup(setattr, A.bk, "DEFAULT_ORDER", old_order)
        self.addCleanup(setattr, A.bk, "refresh_sources", old_refresh)
        # the config path is read once at import: point it at this test's own folder
        real = A.bk.CONFIG_PATH
        A.bk.CONFIG_PATH = os.path.join(cfg, "sunshine-store", "config.json")
        self.addCleanup(setattr, A.bk, "CONFIG_PATH", real)
        # the made-up catalogue is Arch's, whatever system runs the tests
        A.bk.save_config({"sources": ["aur", "pacman", "flatpak"], "hierarchy": ["aur", "pacman", "flatpak"]})
        # A fresh fixture catalogue can still be marked stale by identity
        # metadata. Let the test drive generation changes explicitly instead
        # of starting the store's delayed real-source refresh during a search.
        with mock.patch.object(A.index, "due", return_value=False), \
             mock.patch.object(A.index, "maintenance_pending", return_value=False):
            self.store = A.Store()
        self.store.show()
        self.addCleanup(self.store.close)

    def labels(self, page=None):
        page = page or self.store.results
        return [w.text() for w in page.inner.findChildren(QLabel) if w.text()]

    def test_main_page_has_many_sections_and_see_all_links(self):
        st = self.store
        bk = self.A.bk
        mk = lambda n, src="aur": bk.App(n, {src: bk.Pkg(name=n, source=src)})
        shelves = [(f"Shelf {i}", [mk(f"app{i}-{j}") for j in range(3)]) for i in range(10)]
        sections = [("Popular on Flathub", [mk("fh1", "flatpak")]), ("Popular AppImages", [mk("ai1", "appimage")])]
        st._home_ids = [c.id for c in self.A.categories.CATEGORIES][:10]
        st.home_ready((shelves, [mk("t1")], [], sections))
        texts = self.labels(st.home)
        for expected in ("Shelf 0", "Shelf 7", "⭐  Popular on Flathub", "⭐  Popular AppImages"):
            self.assertIn(expected, texts)
        self.assertNotIn("Shelf 9", texts)              # beyond the first eight: behind "Show more sections"
        buttons = [b.text() for b in st.home.inner.findChildren(self.A.QPushButton)]
        self.assertIn("Show 2 more sections", buttons)
        self.assertIn("See all →", buttons)

    def test_conflicting_files_open_the_window_and_redo_the_step_with_overwrite(self):
        import json
        from unittest import mock
        st, A = self.store, self.A
        step = A.actions.Step("Installing x", ["pkexec", A.actions.HELPER, json.dumps({"install": ["x"]})])
        st.term.recent = ("error: failed to commit transaction (conflicting files)\n"
                          "x: /usr/share/fish/vendor_completions.d/pnpm.fish exists in filesystem (owned by pnpm)\n")
        st.chain = []

        def choose(dialog):
            dialog.choice = "overwrite"
        with mock.patch.object(A.ConflictDialog, "exec", choose):
            self.assertTrue(st.retry_after_conflict(step))
        self.assertEqual(len(st.chain), 1)
        self.assertEqual(json.loads(st.chain[0].argv[2])["overwrite"], ["/usr/share/fish/vendor_completions.d/pnpm.fish"])
        st.chain = []
        with mock.patch.object(A.ConflictDialog, "exec", lambda d: None):      # window closed: Cancel
            self.assertFalse(st.retry_after_conflict(step))
        st.term.recent = "error: target not found: x\n"
        self.assertFalse(st.retry_after_conflict(step))
        st.chain = None

    def test_news_window_filters_by_project_and_shows_the_text(self):
        items = [{"source": "Sunshine OS", "title": "Release A", "url": "https://x/a", "date": "2026-12-11", "summary": "Full text A"},
                 {"source": "Windfall", "title": "Release W", "url": "https://x/w", "date": "2026-12-10", "summary": "Full text W"}]
        from PyQt6.QtWidgets import QPushButton
        self.assertTrue(self.A.layouts_ui.ALL_NEWS)
        for box in (self.A.layouts_ui.news_panel(items), self.A.layouts_ui.gx_corner(items, [], (), None, ([], []))):
            self.assertIn("📰  All news", [b.text() for b in box.findChildren(QPushButton)])
        win = self.A.NewsWindow(items)
        self.assertEqual(win.headlines.count(), 2)
        win.projects.setCurrentRow(2)                           # "Windfall"
        self.assertEqual(win.headlines.count(), 1)
        self.assertEqual(win.title.text(), "Release W")
        self.assertEqual(win.body.toPlainText(), "Full text W")

    def test_opens_on_cached_catalogue_without_any_refresh(self):
        self.assertTrue(T.index.exists())
        self.assertFalse(self.store._building, "no refresh was needed to show the catalogue")

    def test_search_shows_related_groups_and_survives_a_live_generation(self):
        st = self.store
        st.search.setText("discord")
        st.do_search()
        # Relationship lookup scales with the test catalogue; hosted macOS/Linux
        # runners need more time than a developer workstation for the first query.
        self.assertTrue(wait_for(lambda: st.results.inner.findChildren(self.A.Row), 25))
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
        self.assertTrue(wait_for(lambda: st.results.inner.findChildren(self.A.Row), 25))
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

    def queue_two(self):
        from uni.engine import backend as bk
        for name in ("one", "two"):
            self.store.toggle_queue(bk.Pkg(name=name, source="pacman"))
        self.assertEqual(self.store.queue_nav.text(), "Queue  2")

    def test_apply_empties_the_queue_and_it_persists(self):
        self.fake_plan({"one": 0, "two": 0})
        self.queue_two()
        self.assertEqual(len(self.A.bk.load_config()["queue"]), 2)
        self.store.go("queue")
        self.store.apply_queue()
        self.assertTrue(wait_for(lambda: self.store.chain is None and not self.store.term.busy))
        self.assertEqual(self.store.queue, [])
        self.assertEqual(self.A.bk.load_config()["queue"], [])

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


# the parent's tests need not run a second time
for _name in [n for n in vars(UiLive) if n.startswith("test_")]:
    setattr(UiQueue, _name, None)


@unittest.skipUnless(HAVE_QT, 'PyQt6 not installed')
class AurReviewUi(UiLive):
    def test_review_is_plain_text_and_requires_checkbox_and_approval(self):
        A = self.A
        self.assertTrue(hasattr(A, 'AurReviewDialog'), 'Store must have its own explicit AUR review')
        dialog = A.AurReviewDialog('PKGBUILD\n<script>untrusted</script>\nMAINTAINER CHANGED: alice -> bob\n')
        self.addCleanup(dialog.close)
        dialog.show()
        self.assertIn('<script>untrusted</script>', dialog.review.toPlainText())
        self.assertFalse(dialog.approve.isEnabled())
        self.assertEqual(dialog.result(), 0)
        dialog.ack.setChecked(True)
        self.assertTrue(dialog.approve.isEnabled())
        dialog.approve.click()
        self.assertEqual(dialog.result(), A.QDialog.DialogCode.Accepted)

    def test_canceling_aur_review_keeps_queue_and_never_runs_build(self):
        from uni.engine import actions
        st = self.store
        c = actions.Change('aur', 'safe-local', 'Safe')
        st.queue = [c]
        st.save_queue()
        session = mock.Mock()
        session.text = 'PKGBUILD\nMAINTAINER CHANGED: alice -> bob'
        session.data = {'packages': [{}]}
        # plan() refuses AUR changes off Arch or without paru/yay (CI, macOS): hand over the step it would make.
        step = actions.Step('AUR', ['must-not-run'], [c], aur_targets=('safe-local',))
        with mock.patch.object(actions, 'plan', return_value=[step]), \
             mock.patch.object(A := self.A, 'spawn', side_effect=lambda fn, *args, on_done=None, **kw: on_done(session)), \
             mock.patch.object(A.AurReviewDialog, 'exec', return_value=0), \
             mock.patch.object(st.term, 'run') as run:
            st.apply_queue()
        run.assert_not_called()
        self.assertEqual(st.queue, [c])
        self.assertIsNone(st.chain)
        session.close.assert_called_once()

    def test_approval_runs_manifest_command_and_cleans_up_after_success(self):
        from uni.engine import actions
        st = self.store
        step = actions.Step('AUR', ['must-not-run'], aur_targets=('safe-local',))
        session = mock.Mock()
        session.text = 'PKGBUILD'
        session.data = {'packages': [{}]}
        session.argv = ['python', '-m', 'uni.aur_review', 'build', '/tmp/review', '--approval', 'digest']
        done = []
        with mock.patch.object(A := self.A, 'spawn', side_effect=lambda fn, *args, on_done=None, **kw: on_done(session)), \
             mock.patch.object(A.AurReviewDialog, 'exec', return_value=1), \
             mock.patch.object(st.term, 'run', return_value=True) as run:
            st.run_steps([step], done.append)
            self.assertEqual(run.call_args.args[0], session.argv)
            session.close.assert_not_called()
            run.call_args.kwargs['on_finished'](0)
        session.close.assert_called_once()
        self.assertEqual(done, [[]])

    def test_a_step_that_did_not_do_its_job_stops_the_chain(self):
        checked = self.A.checked
        if checked is None:
            self.skipTest("this UNI has no step checks")
        from uni.engine import actions
        st = self.store
        first = actions.Step('one', ['pacman', '-S', 'ghost'])
        second = actions.Step('two', ['pacman', '-S', 'never'])
        done = []
        with mock.patch.object(self.A, 'spawn', side_effect=lambda fn, *args, on_done=None, **kw: on_done(fn(*args))), \
             mock.patch.object(checked, 'query', side_effect=lambda argv, timeout=60: (1 if argv[1] == '-Q' else 0, '')), \
             mock.patch.object(st.term, 'run', return_value=True) as run:
            st.run_steps([first, second], done.append)
            run.call_args.kwargs['on_finished'](0)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(done, [[first]])
        self.assertIsNone(st.chain)

    def test_a_failed_step_that_changed_nothing_leaves_no_live_undo(self):
        checked = self.A.checked
        if checked is None:
            self.skipTest("this UNI has no step checks")
        from uni.engine import actions
        st = self.store
        done = []
        with mock.patch.object(self.A, 'spawn', side_effect=lambda fn, *args, on_done=None, **kw: on_done(fn(*args))), \
             mock.patch.object(checked, 'query', side_effect=lambda argv, timeout=60: (1 if argv[1] == '-Q' else 0, '')), \
             mock.patch.object(checked.Run, 'unchanged') as unchanged, \
             mock.patch.object(st.term, 'run', return_value=True) as run:
            st.run_steps([actions.Step('one', ['pacman', '-S', 'a'])], done.append)
            run.call_args.kwargs['on_finished'](1)
        unchanged.assert_called_once()


for _name in [n for n in vars(UiLive) if n.startswith("test_")]:
    setattr(AurReviewUi, _name, None)


if __name__ == "__main__":
    unittest.main()
