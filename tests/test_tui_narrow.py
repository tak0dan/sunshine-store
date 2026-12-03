"""The terminal store on a phone-sized terminal (Termux is about 40 to 50 columns)."""
import asyncio
import os
import tempfile
import unittest
from unittest import mock

import test_tui as base
from test_tui import HAVE


@unittest.skipUnless(HAVE, "textual not installed")
class Narrow(unittest.TestCase):
    setUp = base.Tui.setUp
    settle = base.Tui.settle

    def drive(self, steps, width=44, argv=("--mobile",)):
        async def run():
            app = self.tui.StoreTUI(argv)
            async with app.run_test(size=(width, 30)) as pilot:
                await pilot.pause()
                await steps(app, pilot)
        asyncio.run(run())

    def test_android_gets_the_narrow_arrangement_and_others_do_not(self):
        seen = []

        async def steps(app, pilot):
            seen.append((app.narrow, len(app.table("search").columns)))
        for android in (True, False):
            with mock.patch.object(self.tui.mobile, "is_android", return_value=android):
                self.drive(steps, argv=())
        self.assertEqual(seen, [(True, 2), (False, 3)])

    def test_tables_and_dialog_fit_40_to_50_columns(self):
        for width in (40, 50):
            async def steps(app, pilot):
                await pilot.press("slash", *"discord", "enter")
                table = app.table("search")
                self.assertTrue(await self.settle(app, pilot, lambda: table.row_count))
                await pilot.pause()
                self.assertLessEqual(table.virtual_size.width, table.size.width, width)
                table.focus()
                await pilot.press("enter")
                self.assertTrue(await self.settle(app, pilot, lambda: isinstance(app.screen, self.tui.AppDetail)))
                await pilot.pause()
                for button in app.screen.query(self.tui.Button):
                    if button.display:
                        self.assertTrue(0 <= button.region.x and button.region.right <= width, (width, button.id, button.region))
                app.save_screenshot(f"tui-{width}-detail.svg", path=self.shots)
                await pilot.press("escape")
                app.save_screenshot(f"tui-{width}-search.svg", path=self.shots)
                app.set_focus(None)
                for tab in ("explore", "queue", "addons", "profiles", "settings"):
                    app.query_one("#tabs").active = tab
                    await pilot.pause(0.2)
                    for widget in app.query_one("#tabs").get_pane(tab).query("*"):
                        if widget.region.width:
                            self.assertLessEqual(widget.region.right, width, (tab, widget))
                    app.save_screenshot(f"tui-{width}-{tab}.svg", path=self.shots)
            self.shots = os.environ.get("TUI_SHOTS") or tempfile.mkdtemp(prefix="sstore-shots-")
            self.drive(steps, width)

    def test_nothing_is_lost_in_the_narrow_arrangement(self):
        tabs, full = [], {}

        async def steps(app, pilot):
            tabs.append([p.id for p in app.query(self.tui.TabPane)])
            if app.narrow:
                await pilot.press("slash", *"discord", "enter")
                self.assertTrue(await self.settle(app, pilot, lambda: app.table("search").row_count))
                await pilot.pause(0.2)
                full["peek"] = str(app.query_one("#peek").render())
        self.drive(steps)
        self.drive(steps, 120, ("--desktop",))
        self.assertEqual(tabs[0], tabs[1])
        for word in ("App:", "Sources:", "Description: Chat for gamers"):
            self.assertIn(word, full["peek"])

    def test_the_setting_gives_the_window_layout_back(self):
        seen = []

        async def steps(app, pilot):
            app.query_one("#tabs").active = "settings"
            await pilot.pause()
            for _ in range(2):
                app.query_one("#narrow").toggle()
                await pilot.pause()
                seen.append(app.cfg["layout"])
        self.tui.bk.save_config({**self.tui.bk.load_config(), "layout": "gaming"})
        self.drive(steps, argv=())
        self.assertEqual(seen, ["mobile", "gaming"])

    def test_the_setting_switches_live(self):
        async def steps(app, pilot):
            app.query_one("#tabs").active = "settings"
            await pilot.pause()
            app.query_one("#narrow").toggle()
            await pilot.pause()
            self.assertEqual((app.narrow, app.cfg["layout"], len(app.table("search").columns)), (False, "modern", 3))
        self.drive(steps)


if __name__ == "__main__":
    unittest.main()
