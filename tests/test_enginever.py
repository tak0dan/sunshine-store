import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import enginever as ev


class Versions(unittest.TestCase):
    def test_every_spelling_of_the_same_release(self):
        for text in ("0.5.0", "v0.5.0", "0.5", "uni 0.5.0", "uni-pkg-0.5.0-1-any", "uni-engine=0.5.0", "1:0.5.0-2",
                     "0.5.0.r20.g61761e8", "0.5.0+3.gabc", "refs/tags/v0.5.0", "UNI_v0.5.0"):
            self.assertEqual(ev.parse(text), ((0, 5), 1), text)

    def test_newer_is_accepted_older_is_not(self):
        for have in ("0.5.0", "0.5.1", "0.6.0", "0.10.0", "1.0", "0.6.0rc1"):
            self.assertTrue(ev.satisfies(have, "0.5.0"), have)
        for have in ("0.4.9", "0.5.0rc1", "0.5.0-beta2", "r20.61761e8", "", "unknown"):
            self.assertFalse(ev.satisfies(have, "0.5.0"), have)

    def test_patch_level_counts(self):                 # the old check compared two numbers only
        self.assertFalse(ev.satisfies("0.5.0", "0.5.2"))

    def test_newest_release_tag(self):
        tags = ["v0.4.0", "v0.5.0", "v0.10.0", "v0.9.1", "v0.11.0rc1", "nightly"]
        self.assertEqual(ev.newest(tags, "0.5.0"), "v0.10.0")
        self.assertIsNone(ev.newest(["v0.4.0"], "0.5.0"))

    def test_requirement_is_written_once(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        # Windows pins are checked separately below; these values come from the engine minimum.
        for name in ("src/engine.py", "install.sh", ".github/workflows/ci.yml"):
            with open(os.path.join(root, name), encoding="utf-8") as f:
                self.assertNotRegex(f.read(), r"(NEEDED|uni_?ref|ref:)\s*[=:]\s*['\"]?v?\d+\.\d+\.\d+", name)

    def test_windows_installer_defaults_to_app_release_and_keeps_override(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "install.ps1"), encoding="utf-8") as f:
            script = f.read()
        with open(os.path.join(root, "src/app.py"), encoding="utf-8") as f:
            app = f.read()
        selected = re.search(r"\$storeRef\s*=\s*if\s*\(\$env:SUNSTORE_REF\)\s*\{\s*\$env:SUNSTORE_REF\s*\}\s*else\s*\{\s*'([^']+)'\s*\}", script)
        version = re.search(r'^VERSION = "([^"]+)"$', app, re.MULTILINE)
        self.assertIsNotNone(selected, "Windows installer must keep SUNSTORE_REF as its override")
        self.assertIsNotNone(version, "the store UI must declare its release version")
        self.assertEqual(selected.group(1), "v" + version.group(1))

    def test_windows_installer_engine_meets_minimum(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "install.ps1"), encoding="utf-8") as f:
            script = f.read()
        engine = re.search(r"^\s*\$uniRef\s*=\s*'([^']+)'", script, re.MULTILINE)
        self.assertIsNotNone(engine, "Windows installer must pin a UNI release")
        self.assertTrue(ev.satisfies(engine.group(1), ev.MINIMUM), (engine.group(1), ev.MINIMUM))


if __name__ == "__main__":
    unittest.main()
