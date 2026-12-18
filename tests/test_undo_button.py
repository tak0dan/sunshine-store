"""The terminal offers the undo script of a run as a button (the summary only named its path)."""
import os
import sys
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNI = os.path.abspath(os.environ.get("UNI_PATH") or os.path.join(ROOT, "..", "UNI-pkg-manager"))
sys.path[:0] = [os.path.join(ROOT, "src"), UNI]
try:
    from PyQt6.QtWidgets import QApplication
    import app as A
    HAVE = True
except Exception:   # pragma: no cover
    HAVE = False


@unittest.skipUnless(HAVE, "needs PyQt6 and UNI")
class UndoButton(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qapp = QApplication.instance() or QApplication([])

    def test_button_follows_the_summary(self):
        term = A.TerminalPanel()
        with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False) as f:
            f.write("#!/bin/sh\n")
        self.addCleanup(os.unlink, f.name)
        term.offer_undo(["done", f"undo script: {f.name}"])
        self.assertFalse(term.undo_btn.isHidden())
        self.assertEqual(term.undo_path, f.name)
        term.offer_undo(["done"])
        self.assertTrue(term.undo_btn.isHidden())

    def test_a_missing_script_shows_no_button(self):
        term = A.TerminalPanel()
        term.offer_undo(["undo script: /nonexistent/undo-1.sh"])
        self.assertTrue(term.undo_btn.isHidden())


if __name__ == "__main__":
    unittest.main()
