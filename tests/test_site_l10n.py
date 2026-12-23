"""The website in Ukrainian, Spanish and French: built from the table, complete, linked and up to date."""
import importlib.util
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
spec = importlib.util.spec_from_file_location("site_l10n_build", os.path.join(ROOT, "tools", "build-site-l10n.py"))
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
table = build.table


def read(*parts):
    with open(os.path.join(ROOT, "docs", *parts), encoding="utf-8") as f:
        return f.read()


SOURCE = read("index.html")
DATA = json.loads(read("data.js").split("=", 1)[1].strip().rstrip(";"))


class SiteL10n(unittest.TestCase):
    def test_pages_are_up_to_date_with_the_table(self):
        for lang in ("uk", "es", "fr"):
            self.assertEqual(build.build(lang, SOURCE, set()), read(lang, "index.html"), f"run tools/build-site-l10n.py ({lang})")

    def test_html_lang_hreflang_and_switcher(self):
        for lang in build.LANGS:
            page = SOURCE if lang == "en" else read(lang, "index.html")
            self.assertIn(f'<html lang="{lang}">', page)
            for code in build.LANGS:
                self.assertIn(f'hreflang="{code}" href="{build.BASE}{"" if code == "en" else code + "/"}"', page)
                self.assertRegex(page, rf'<a href="[^"]*" hreflang="{code}" lang="{code}"')
            self.assertIn('hreflang="x-default"', page)
            self.assertEqual(len(re.findall(r'<nav class="lang"[^>]*><!--lang-->(?:<a [^>]*>[^<]*</a>){4}<!--/lang--></nav>', page)), 1)
            self.assertIn('aria-current="page">' + build.LABEL[lang], page)
            self.assertIn("min-height:44px", page)

    def test_only_the_english_page_forwards_and_choice_is_remembered(self):
        self.assertIn("location.replace", SOURCE)
        for lang in ("uk", "es", "fr"):
            self.assertNotIn("location.replace", read(lang, "index.html"))
        self.assertIn('save("lang"', SOURCE)

    def test_no_english_text_left_on_the_page(self):
        prepared = SOURCE
        for english in table.BLOCKS:
            prepared = prepared.replace(english, "")
        self.assertEqual(build.untranslated(build.split_body(prepared)[0]), [])

    def test_runtime_and_data_texts_are_all_in_the_table(self):
        used = set(re.findall(r'tx\("((?:[^"\\]|\\.)*)"\)', SOURCE)) - {"{0} theme", "{0} layout"}
        used |= {"{0} theme", "{0} layout"}
        self.assertEqual(sorted(k for k in used if k not in table.RUNTIME), [])
        data = {l["about"] for l in DATA["layouts"]} | {c["label"] for c in DATA["categories"]} | {t["about"] for t in DATA["themes"] if "skin" in t}
        data |= {re.sub(r"^\S+\s", "", a) for a in DATA["addons"]}
        self.assertEqual(sorted(k for k in data if k not in {**table.DATA, **table.RUNTIME}), [])

    def test_every_translation_is_present_and_keeps_numbers_and_markup(self):
        for group in (table.NODES, table.BLOCKS, table.RUNTIME, table.DATA):
            for key, words in group.items():
                self.assertEqual(len(words), 3, key)
                for word in words:
                    self.assertTrue(word.strip(), key)
                    self.assertEqual(sorted(re.findall(r"\{[a-z0-9]\}", word)), sorted(re.findall(r"\{[a-z0-9]\}", key)), key)
                    self.assertEqual(sorted(re.findall(r"<[a-z/][^>]*>", word)), sorted(re.findall(r"<[a-z/][^>]*>", key)), key)

    def test_assets_resolve_from_the_language_folders(self):
        for lang in ("uk", "es", "fr"):
            page = read(lang, "index.html")
            self.assertIn('<script src="../data.js">', page)
            self.assertNotRegex(page, r"""["'(]img/""")


if __name__ == "__main__":
    unittest.main()
