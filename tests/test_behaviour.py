"""History, the first-start theme and the terminal's palettes. No window needed."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

import nav  # noqa: E402
import system_lang  # noqa: E402
import term_theme  # noqa: E402


class Navigation(unittest.TestCase):
    def test_back_and_forward(self):
        h = nav.History()
        for key in ("home", "installed", "updates"):
            h.record(("go", key))
        self.assertEqual(h.move(-1), ("go", "installed"))
        self.assertEqual(h.move(-1), ("go", "home"))
        self.assertIsNone(h.move(-1))
        self.assertEqual(h.move(1), ("go", "installed"))
        h.record(("app", "vlc"))
        self.assertIsNone(h.move(1), "a new page drops what was forward")

    def test_typing_a_search_is_one_visit(self):
        h = nav.History()
        h.record(("go", "home"))
        for q in ("vl", "vlc"):
            h.record(("search", q))
        self.assertEqual(h.move(-1), ("go", "home"))


class FirstTheme(unittest.TestCase):
    def theme(self, env=None, files=None):
        with tempfile.TemporaryDirectory() as home:
            for name, text in (files or {}).items():
                path = os.path.join(home, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as f:
                    f.write(text)
            return system_lang.preferred_theme(env or {}, home)

    def test_locale(self):
        for lang in ("uk_UA.UTF-8", "es_ES.UTF-8", "fr_FR@euro"):
            self.assertEqual(self.theme({"LANG": lang}), "world-plast", lang)
        for lang in ("en_GB.UTF-8", "C", "de_DE.UTF-8"):
            self.assertEqual(self.theme({"LANG": lang}), "", lang)

    def test_desktop_settings(self):
        for files in ({".config/plasma-localerc": "[Translations]\nLANGUAGE=uk:en_US\n"},
                      {".config/kxkbrc": "[Layout]\nLayoutList=us,ua\n"},
                      {".config/xfce4/xfconf/xfce-perchannel-xml/keyboard-layout.xml":
                       '<property name="XkbLayout" type="string" value="us,fr"/>'},
                      {".config/hypr/hyprland.conf": "input {\n    kb_layout = us,es,ua\n}\n"},
                      {".config/hypr/modules/input.lua": '  kb_layout = "us, ua",\n'},
                      {".config/hypr/env.conf": "env = LANG,fr_FR.UTF-8\n"}):
            self.assertEqual(self.theme(files=files), "world-plast", files)

    def test_comments_and_english_do_not_count(self):
        self.assertEqual(self.theme(files={".config/hypr/hyprland.conf": "# kb_layout = ua\nkb_layout = us,gb\n"}), "")


class TerminalColours(unittest.TestCase):
    def test_every_palette_is_a_readable_night(self):
        themes = [{"skin": s} for s in term_theme.WORLDS]
        themes.append({"bg": "#f6efe3", "secondary": "#2a2320", "primary": "#8a5a2b", "accent": "#c18f55"})
        for t in themes:
            p = term_theme.palette(t)
            self.assertLess(term_theme._lum(p["bg"]), 0.03, t)
            self.assertGreaterEqual(term_theme.contrast(p["fg"], p["bg"]), 9.0, t)
            for role in ("cmd", "ok", "warn", "err"):
                self.assertGreaterEqual(term_theme.contrast(p[role], p["bg"]), 4.5, (t, role))


if __name__ == "__main__":
    unittest.main()
