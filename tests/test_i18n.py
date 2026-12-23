"""The catalogues: every text in every language, same placeholders, English fallback, language choice."""
import importlib.util
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import i18n  # noqa: E402

spec = importlib.util.spec_from_file_location("i18n_keys", os.path.join(ROOT, "tools", "i18n-keys.py"))
keys_tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(keys_tool)
KEYS = keys_tool.keys()
OTHERS = [c for c in i18n.SUPPORTED if c != "en"]
SLOT = re.compile(r"\{\d+(?:![rsa])?(?::[^}]*)?\}")


def catalog(code):
    return __import__("catalog_" + code).STRINGS


class Catalogues(unittest.TestCase):
    def test_every_text_exists_in_every_language_and_nothing_is_left_over(self):
        for code in OTHERS:
            with self.subTest(code=code):
                strings = catalog(code)
                self.assertEqual([k for k in KEYS if k not in strings], [])
                self.assertEqual([k for k in strings if k not in KEYS], [])

    def test_placeholders_and_edges_match_the_english(self):
        for code in OTHERS:
            for key, text in catalog(code).items():
                with self.subTest(code=code, key=key):
                    self.assertEqual(sorted(SLOT.findall(text)), sorted(SLOT.findall(key)))
                    self.assertEqual(text[:1].isspace(), key[:1].isspace())
                    self.assertEqual(text.endswith(("\n", " ")), key.endswith(("\n", " ")))
                    self.assertEqual(sorted(re.findall(r"<[^>]+>", text)), sorted(re.findall(r"<[^>]+>", key)))
                    n = len({s[1:2] for s in SLOT.findall(key)})
                    text.format(*range(1, 1 + max(3, n)))        # must not raise

    def test_translations_are_real_text(self):
        for code in OTHERS:
            same = [k for k, v in catalog(code).items() if v == k]
            self.assertLess(len(same), len(KEYS) * 0.08, (code, same[:10]))
            for key, text in catalog(code).items():
                self.assertTrue(text.strip(), key)
                self.assertNotRegex(text, r"^[a-z_]+(\.[a-z_]+)+$", key)       # never a raw id

    def test_ukrainian_is_cyrillic(self):
        for key, text in catalog("uk").items():
            if re.search(r"[A-Za-z]{4}", re.sub(r"<[^>]+>|\{[^}]*\}", "", key)) and text != key:
                self.assertRegex(text, r"[А-Яа-яІіЇїЄєҐґ]", key)


class Choice(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self._env = dict(os.environ)
        os.environ["XDG_CONFIG_HOME"] = self.home.name
        os.environ.pop("SUNSHINE_STORE_LANG", None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        i18n.set_language("en")
        self.home.cleanup()

    def test_fallback_is_the_english_text(self):
        i18n.set_language("fr")
        self.assertEqual(i18n.tr("A text nobody translated"), "A text nobody translated")
        i18n.set_language("xx")
        self.assertEqual(i18n.current(), "en")
        self.assertEqual(i18n.tr("Cancel"), "Cancel")

    def test_translation_is_used(self):
        for code, word in (("uk", "Скасувати"), ("es", "Cancelar"), ("fr", "Annuler")):
            i18n.set_language(code)
            self.assertEqual(i18n.tr("Cancel"), word)

    def test_language_from_the_system_locale(self):
        for env, want in (({"LANG": "uk_UA.UTF-8"}, "uk"), ({"LANG": "es_MX.UTF-8"}, "es"), ({"LANG": "fr_CA"}, "fr"),
                          ({"LANG": "de_DE.UTF-8"}, "en"), ({"LANG": "C"}, "en"), ({"LANGUAGE": "de:fr", "LANG": "en_US"}, "fr"),
                          ({"LC_ALL": "fr_FR.UTF-8", "LANG": "uk_UA"}, "fr")):
            with self.subTest(env=env):
                self.assertEqual(i18n.detect(env), want)

    def test_setting_beats_locale_and_env_beats_setting(self):
        i18n.save("es")
        self.assertEqual(i18n.detect({"LANG": "fr_FR"}), "es")
        self.assertEqual(i18n.detect({"LANG": "fr_FR", "SUNSHINE_STORE_LANG": "uk"}), "uk")
        i18n.save("auto")
        self.assertEqual(i18n.detect({"LANG": "fr_FR"}), "fr")
        i18n.save("klingon")
        self.assertEqual(i18n.saved(), "auto")


if __name__ == "__main__":
    unittest.main()
