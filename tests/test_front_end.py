"""What is the store's own: skins, layouts, and that nothing of the engine has crept back in."""
import glob
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import engine  # noqa: E402,F401

from uni.engine import prefs, themes_extra  # noqa: E402

import layouts  # noqa: E402

try:
    import skins  # noqa: E402
except ImportError:      # pragma: no cover
    skins = None


class FrontEnd(unittest.TestCase):
    def test_the_store_has_only_front_end_modules(self):
        names = sorted(os.path.basename(p) for p in glob.glob(os.path.join(ROOT, "src", "*.py")))
        self.assertEqual(names, ["app.py", "catalog_es.py", "catalog_fr.py", "catalog_uk.py", "engine.py", "enginever.py",
                                 "i18n.py", "layouts.py", "layouts_ui.py", "nav.py", "perms.py", "skins.py", "system_lang.py", "term_theme.py", "tui.py", "updatecheck.py"])

    def test_every_native_source_has_a_name_and_a_colour(self):
        import app
        from uni.engine import system
        for source in system.NATIVE_SOURCES:
            self.assertIn(source, app.SRC_NAME)
            self.assertIn(source, app.SRC_KIND)
            self.assertIn(source, app.FRAME)

    def test_language_and_brew_sources_have_gui_and_terminal_names(self):
        import app
        import tui
        for source in ("brew", "npm", "pnpm", "pip"):
            self.assertIn(source, app.SRC_NAME)
            self.assertIn(source, app.SRC_KIND)
            self.assertIn(source, app.FRAME)
            self.assertIn(source, tui.NAMES)

    def test_new_engine_sources_use_safe_ui_fallbacks_everywhere(self):
        import app
        import tui
        source = "future-manager"
        self.assertEqual(app.source_name(source), source)
        self.assertEqual(app.source_kind(source), "future-manager package")
        self.assertTrue(app.source_color(source))
        self.assertEqual(tui.source_name(source), source)
        with open(os.path.join(ROOT, "src", "app.py"), encoding="utf-8") as f:
            code = f.read()
        with open(os.path.join(ROOT, "src", "tui.py"), encoding="utf-8") as f:
            tui_code = f.read()
        self.assertNotIn("SRC_NAME[", code)
        self.assertNotIn("SRC_KIND[", code)
        self.assertNotIn("FRAME[", code)
        self.assertNotIn("NAMES[", tui_code)

    def test_the_makefile_installs_every_module(self):
        with open(os.path.join(ROOT, "Makefile"), encoding="utf-8") as f:
            makefile = f.read()
        for path in glob.glob(os.path.join(ROOT, "src", "*.py")):
            name = os.path.basename(path)
            self.assertTrue("src/" + name in makefile or (name.startswith("catalog_") and "src/catalog_*.py" in makefile), name)

    def test_eight_layouts_and_unknown_ones_fall_back(self):
        self.assertEqual(len(layouts.LAYOUTS), 8)
        self.assertEqual(layouts.get("nonsense").id, "modern")
        for layout in layouts.LAYOUTS:
            self.assertEqual(prefs.get({"layout": layout.id}, "layout"), layout.id)

    @unittest.skipIf(skins is None, "PyQt6 not installed")
    def test_every_world_has_a_skin_and_readable_text(self):

        def lum(c):
            def ch(v):
                v /= 255
                return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
            r, g, b = (ch(int(c[i:i + 2], 16)) for i in (1, 3, 5))
            return 0.2126 * r + 0.7152 * g + 0.0722 * b

        def contrast(a, b):
            hi, lo = sorted((lum(a), lum(b)), reverse=True)
            return (hi + 0.05) / (lo + 0.05)
        self.assertEqual(set(skins.SKINS), set(prefs.SKIN_IDS))
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "src", "art", "new-world.jpg")))
        for w in themes_extra.WORLDS:
            for ground in (w["bg"], w["surface"]):
                self.assertGreaterEqual(contrast(w["secondary"], ground), 7.0, (w["id"], "text"))
                self.assertGreaterEqual(contrast(w["primary"], ground), 3.0, (w["id"], "headings"))

    @unittest.skipIf(skins is None, "PyQt6 not installed")
    def test_no_window_shape_crops_what_a_painting_must_keep(self):
        sizes = ((1920, 1080), (1280, 800), (1024, 768), (800, 1200), (360, 780), (3440, 1440), (5120, 1440), (1600, 400), (264, 128))
        keeping = {name: s.keep for name, s in skins.SKINS.items() if s.keep}
        self.assertEqual(set(keeping), {"arch", "lofi-kohana", "hob", "witcher"})
        for name, keep in keeping.items():
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "src", "art", name + ".jpg")))
            for pw, ph in ((3840, 2160), (1824, 862), (1920, 2002)):
                for w, h in sizes:
                    r = skins.art_place(pw, ph, w, h, keep)
                    box = (r.x() + keep[0] * r.width(), r.y() + keep[1] * r.height(),
                           r.x() + keep[2] * r.width(), r.y() + keep[3] * r.height())
                    self.assertTrue(box[0] >= -.5 and box[1] >= -.5 and box[2] <= w + .5 and box[3] <= h + .5, (name, w, h, box))

    @unittest.skipIf(skins is None, "PyQt6 not installed")
    def test_other_paintings_cover_the_window_from_the_bottom(self):
        for w, h in ((1920, 1080), (800, 1200), (3440, 1440)):
            r = skins.art_place(1672, 941, w, h)
            self.assertLessEqual(r.x(), .5)
            self.assertLessEqual(r.y(), .5)
            self.assertAlmostEqual(r.bottom(), h, delta=.5)
            self.assertAlmostEqual(r.center().x(), w / 2, delta=.5)


if __name__ == "__main__":
    unittest.main()
