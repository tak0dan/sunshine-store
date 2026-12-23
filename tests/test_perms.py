"""Unreadable files are found, explained and never "fixed" behind the person's back. Runs as a normal user."""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNI = os.path.abspath(os.environ.get("UNI_PATH") or os.path.join(ROOT, "..", "UNI-pkg-manager"))
sys.path.insert(0, os.path.join(ROOT, "src"))
import perms  # noqa: E402
import i18n  # noqa: E402
i18n.set_language("en")        # these tests read the English messages

try:
    import PyQt6  # noqa: F401
    HAVE_QT = True
except ImportError:      # pragma: no cover
    HAVE_QT = False
try:
    import textual  # noqa: F401
    HAVE_TEXTUAL = True
except ImportError:      # pragma: no cover
    HAVE_TEXTUAL = False


@unittest.skipIf(sys.platform == "win32" or os.geteuid() == 0, "needs POSIX permissions and a normal user")
class Unreadable(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="sstore-perms-")
        self.closed = []
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(lambda: [os.chmod(p, 0o755) for p in reversed(self.closed)])

    def file(self, name, text="", closed=False):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        if closed:
            self.close(path)
        return path

    def close(self, path):
        os.chmod(path, 0)
        self.closed.append(path)

    def test_finds_files_and_closed_folders_once_and_skips_caches_and_dead_links(self):
        a = self.file("t/a.py", closed=True)
        self.file("t/closed/inner.py")
        self.file("t/__pycache__/x.pyc", closed=True)
        self.file("t/fine.py")
        os.symlink("/nowhere/at/all", os.path.join(self.dir, "t", "dangling"))
        self.close(os.path.join(self.dir, "t", "closed"))
        top = os.path.join(self.dir, "t")
        self.assertEqual(perms.unreadable(top), [a, os.path.join(top, "closed")])
        self.assertEqual(perms.unreadable(os.path.join(self.dir, "absent")), [])

    def test_only_code_and_data_are_fatal(self):
        self.file("store/app.py", closed=True)
        self.file("store/art/x.jpg", closed=True)
        found = perms.own_files(os.path.join(self.dir, "store"), None)
        self.assertEqual([(os.path.basename(f.path), f.fatal) for f in found], [("app.py", True), ("x.jpg", False)])

    def test_foreign_plugin_is_explained_with_package_and_command(self):
        so = self.file("plugins/styles/dark ly.so", closed=True)
        self.file("plugins/unrelated/z.so", closed=True)
        found = perms.qt_plugins([os.path.join(self.dir, "plugins")] * 2)
        self.assertEqual(found, [perms.Finding(so)])
        with mock.patch.object(perms, "owner", return_value="darkly-bin"):
            text = perms.report(found)
        self.assertIn("package darkly-bin (a Qt plugin or library, not part of Sunshine Store)", text)
        self.assertIn(f"chmod a+rX '{so}'", text)
        self.assertNotIn("sudo", text)                      # the file is this user's own
        self.assertIn("Qt does without", text)
        self.assertNotIn("Qt does", perms.report([perms.Finding(so, os.path.dirname(so))]))
        self.assertEqual(os.stat(so).st_mode & 0o777, 0)    # nothing was changed

    def test_someone_elses_file_needs_sudo(self):
        self.assertEqual(perms.command(["/etc/shadow"]), "sudo chmod a+rX /etc/shadow")

    def test_owner_without_a_package(self):
        self.assertIsNone(perms.owner(self.file("nobody")))

    def run_copy(self, close, *args, found_by="UNI_PATH"):
        """A copy of the store and the engine with one file closed, started as the person would."""
        store, engine = os.path.join(self.dir, "store"), os.path.join(self.dir, "engine")
        skip = shutil.ignore_patterns("__pycache__")
        shutil.copytree(os.path.join(ROOT, "src"), store, ignore=skip)
        shutil.copytree(os.path.join(UNI, "uni"), os.path.join(engine, "uni"), ignore=skip)
        self.close(os.path.join(self.dir, close))
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", SUNSHINE_STORE_LANG="en", HOME=self.dir,
                   XDG_CONFIG_HOME=self.dir, XDG_CACHE_HOME=self.dir)
        env.pop("PYTHONPATH", None)
        env.pop("UNI_PATH", None)
        env[found_by] = engine
        return subprocess.run([sys.executable, os.path.join(store, args[0]), *args[1:]], env=env,
                              capture_output=True, text=True, timeout=90)

    def check_stopped(self, done, name):
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn(name, done.stderr)
        self.assertIn("chmod -R a+rX", done.stderr)
        self.assertIn("cannot start", done.stderr)

    @unittest.skipUnless(HAVE_QT, "PyQt6 not installed")
    def test_window_with_unreadable_engine(self):
        self.check_stopped(self.run_copy("engine/uni/__init__.py", "app.py"), "uni/__init__.py")

    def test_terminal_with_unreadable_engine_folder(self):
        # as an installed package is found: on Python's path
        self.check_stopped(self.run_copy("engine/uni", "tui.py", found_by="PYTHONPATH"), "engine/uni")

    def test_terminal_with_unreadable_own_module(self):
        self.check_stopped(self.run_copy("store/system_lang.py", "tui.py"), "system_lang.py")

    @unittest.skipUnless(HAVE_TEXTUAL, "textual not installed")
    def test_unreadable_picture_does_not_stop(self):
        done = self.run_copy("store/art/desert.jpg", "tui.py", "--help")
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_message_goes_to_stderr(self):
        err = io.StringIO()
        with redirect_stderr(err), mock.patch.object(perms, "owner", return_value=None), self.assertRaises(SystemExit):
            perms.stop([perms.Finding("/x/y.py", "/x", True)])
        self.assertIn("not owned by any package", err.getvalue())


if __name__ == "__main__":
    unittest.main()
