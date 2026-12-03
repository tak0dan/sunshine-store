"""The terminal interface, driven headlessly on a small catalogue."""
import asyncio
import importlib.util
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNI = os.path.abspath(os.environ.get("UNI_PATH") or os.path.join(ROOT, "..", "UNI-pkg-manager"))
sys.path[:0] = [os.path.join(ROOT, "src"), UNI, os.path.join(ROOT, "tests")]
# The catalogue fixtures live with the engine. Loaded by path: both projects have a "tests" folder.
_spec = importlib.util.spec_from_file_location("uni_catalogue_fixtures", os.path.join(UNI, "tests", "test_catalogue.py"))
T = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(T)

try:
    import textual  # noqa: F401
    HAVE = True
except ImportError:      # pragma: no cover
    HAVE = False


@unittest.skipUnless(HAVE, "textual not installed")
class Tui(unittest.TestCase):
    def setUp(self):
        self.dir = T.fresh_env(self)
        cfg = tempfile.mkdtemp(prefix="sstore-tui-")
        T.index.refresh(lambda m: None, source_list=T.sources(), enrich=False)
        import isolated
        isolated.isolate(self)
        import tui
        self.tui = tui
        real = tui.bk.CONFIG_PATH
        tui.bk.CONFIG_PATH = os.path.join(cfg, "config.json")
        self.addCleanup(setattr, tui.bk, "CONFIG_PATH", real)
        # the made-up catalogue is Arch's, whatever system runs the tests
        tui.bk.save_config({"sources": ["aur", "pacman", "flatpak"], "hierarchy": ["aur", "pacman", "flatpak"]})

    def drive(self, steps):
        async def run():
            app = self.tui.StoreTUI()
            async with app.run_test(size=(120, 36)) as pilot:
                await pilot.pause()
                await steps(app, pilot)
        asyncio.run(run())

    async def settle(self, app, pilot, ready):
        for _ in range(100):
            if ready():
                return True
            await pilot.pause(0.05)
        return False

    def test_search_queue_and_apply(self):
        ran = []

        async def steps(app, pilot):
            await pilot.press("slash")
            for ch in "discord":
                await pilot.press(ch)
            await pilot.press("enter")
            self.assertTrue(await self.settle(app, pilot, lambda: app.rows.get("search")))
            await pilot.press("a")
            self.assertEqual(len(app.queue), 1)
            self.assertEqual(len(self.tui.ops.entries()), 1)

            def run(argv, title):
                ran.append(argv)
                return 0, []
            # the top result may be an AUR package: planning it needs a helper, which a CI machine lacks
            with mock.patch.object(self.tui.actions, "aur_helper", return_value="paru"), \
                    mock.patch.object(app, "hand_over", side_effect=lambda work: work(run)):
                app.apply_queue()
                self.assertTrue(await self.settle(app, pilot, lambda: isinstance(app.screen, self.tui.Confirm)))
                self.assertEqual(ran, [], "nothing runs before the summary is confirmed")
                await pilot.pause()
                await pilot.click("#yes")
                self.assertTrue(await self.settle(app, pilot, lambda: not app.queue))
            self.assertEqual(app.queue, [])
        self.drive(steps)
        self.assertTrue(ran)

    def test_language_packages_are_off_until_ticked_and_listed_after(self):
        if not self.tui.LANGUAGES:
            self.skipTest("this UNI has no language sources")
        bk = self.tui.bk
        entry = bk.App("npm:discord-thing")
        entry.items["npm"] = bk.Pkg(name="discord-thing", source="npm", desc="[b]x")

        async def steps(app, pilot):
            from textual.widgets import Switch
            switch = app.query_one("#lang-npm", Switch)
            self.assertFalse(switch.value)
            switch.value = True
            await pilot.pause()
            self.assertIn("npm", bk.load_config()["sources"])
            self.assertIn("pacman", bk.load_config()["sources"])
            with mock.patch.object(bk, "enabled_languages", return_value=["npm"]), \
                    mock.patch.object(bk, "language_search", return_value=([entry], ["a note"])):
                await pilot.press("slash")
                app.query_one("#tabs").active = "search"
                query = app.query_one("#query")
                query.value = "discord"
                query.focus()
                await pilot.press("enter")
                self.assertTrue(await self.settle(app, pilot, lambda: entry in app.rows.get("search", [])))
            self.assertIs(app.rows["search"][-1], entry)
            self.assertGreater(len(app.rows["search"]), 1)

        with mock.patch.object(bk, "SOURCES", ("pacman", "aur", "npm")):
            self.drive(steps)

    def test_failed_steps_stay_queued(self):
        async def steps(app, pilot):
            app.enqueue(self.tui.actions.Change("pacman", "a", "a"))
            with mock.patch.object(app, "hand_over", side_effect=lambda work: work(lambda argv, title: (1, ["no"]))):
                app.apply_queue()
                self.assertTrue(await self.settle(app, pilot, lambda: isinstance(app.screen, self.tui.Confirm)))
                await pilot.pause()
                await pilot.click("#yes")
                self.assertTrue(await self.settle(app, pilot, lambda: self.tui.ops.history_entries()))
            self.assertEqual(len(app.queue), 1)
            self.assertEqual(self.tui.ops.entries()[0].state, "failed")
        self.drive(steps)

    def test_every_tab_opens_and_order_can_change(self):
        async def steps(app, pilot):
            from textual.widgets import TabbedContent, OptionList
            tabs = app.query_one("#tabs", TabbedContent)
            with mock.patch.object(app, "load_addons"), mock.patch.object(self.tui.bk, "list_installed", return_value=[]), \
                    mock.patch.object(self.tui.ops, "check_updates", return_value=self.tui.ops.Updates([], [], [], [])), \
                    mock.patch.object(self.tui.ops, "upkeep_sources", return_value=[]), \
                    mock.patch.object(self.tui.ops, "leftovers", return_value=([], 0)):
                for name in ("explore", "search", "installed", "updates", "queue", "history", "upkeep", "addons", "news", "favourites", "profiles", "settings"):
                    tabs.active = name
                    await pilot.pause()
            second = app.order[1]
            box = app.query_one("#order", OptionList)
            box.focus()
            box.highlighted = 1
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(app.order[0], second)
            self.assertEqual(self.tui.bk.load_config()["hierarchy"][0], second)
        self.drive(steps)

    def test_package_text_is_not_treated_as_markup(self):
        async def steps(app, pilot):
            pkg = self.tui.bk.Pkg(name="x", source="pacman", desc="[bold red]boom[/] [link=file:///]x", title="[b]t")
            entry = self.tui.bk.App("x")
            entry.items["pacman"] = pkg
            app.fill("search", [entry], app.app_line)
            app.push_screen(self.tui.AppDetail(entry))
            await pilot.pause()
        self.drive(steps)


if __name__ == "__main__":
    unittest.main()
