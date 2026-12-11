import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import updatecheck  # noqa: E402

from uni.engine import appupdate  # noqa: E402

NEW = appupdate.Update("99.1.0", "github", "")


class DailyCheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = mock.patch.dict(os.environ, {"XDG_STATE_HOME": folder.name, "LOCALAPPDATA": folder.name})
        env.start()
        self.addCleanup(env.stop)
        self.told = []

    def run_check(self, found=NEW, works=True, enabled=True):
        return updatecheck.run(lambda current: found, lambda v: self.told.append(v) or works, enabled)

    def test_each_release_is_announced_once(self):
        self.assertEqual(self.run_check(), "99.1.0")
        self.assertEqual(self.run_check(), "")
        self.assertEqual(self.run_check(appupdate.Update("99.2.0", "github", "")), "99.2.0")
        self.assertEqual(self.told, ["99.1.0", "99.2.0"])

    def test_nobody_to_tell_means_try_again(self):
        self.assertEqual(self.run_check(works=False), "")
        self.assertEqual(self.run_check(), "99.1.0")

    def test_switched_off_offline_or_up_to_date(self):
        self.assertEqual(self.run_check(enabled=False), "")
        self.assertEqual(self.run_check(found=None), "")
        self.assertEqual(self.told, [])

    def test_installed_version_is_the_stores(self):
        self.assertRegex(updatecheck.installed_version(), r"^\d+\.\d+\.\d+(?:\.\d+)?$")

    def test_without_a_display_or_notify_send_nothing_is_shown(self):
        with mock.patch.object(sys, "platform", "linux"), mock.patch("shutil.which", lambda name: None), \
                mock.patch.dict(os.environ, {"DISPLAY": "", "WAYLAND_DISPLAY": ""}):
            self.assertFalse(updatecheck.announce("99.1.0"))

    def test_a_hanging_notify_send_is_not_a_crash(self):
        hang = mock.Mock(side_effect=subprocess.TimeoutExpired("notify-send", 30))
        with mock.patch.object(sys, "platform", "linux"), mock.patch("shutil.which", lambda name: "/bin/notify-send"), \
                mock.patch("subprocess.run", hang), mock.patch.dict(os.environ, {"DISPLAY": "", "WAYLAND_DISPLAY": ""}):
            self.assertFalse(updatecheck.announce("99.1.0"))


if __name__ == "__main__":
    unittest.main()
