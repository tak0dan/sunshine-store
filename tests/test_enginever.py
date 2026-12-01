import os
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
        # install.ps1 joins this list once its dynamic version is tested on Windows
        for name in ("src/engine.py", "install.sh", ".github/workflows/ci.yml"):
            with open(os.path.join(root, name), encoding="utf-8") as f:
                self.assertNotRegex(f.read(), r"(NEEDED|uni_?ref|ref:)\s*[=:]\s*['\"]?v?\d+\.\d+\.\d+", name)


if __name__ == "__main__":
    unittest.main()
