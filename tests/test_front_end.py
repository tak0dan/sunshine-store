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
        self.assertEqual(names, ["app.py", "engine.py", "enginever.py", "layouts.py", "layouts_ui.py", "nav.py", "perms.py",
                                 "skins.py", "system_lang.py", "term_theme.py", "tui.py"])

    def test_the_makefile_installs_every_module(self):
        with open(os.path.join(ROOT, "Makefile"), encoding="utf-8") as f:
            makefile = f.read()
        for path in glob.glob(os.path.join(ROOT, "src", "*.py")):
            self.assertIn("src/" + os.path.basename(path), makefile)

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
        for w in themes_extra.WORLDS:
            for ground in (w["bg"], w["surface"]):
                self.assertGreaterEqual(contrast(w["secondary"], ground), 7.0, (w["id"], "text"))
                self.assertGreaterEqual(contrast(w["primary"], ground), 3.0, (w["id"], "headings"))


if __name__ == "__main__":
    unittest.main()
