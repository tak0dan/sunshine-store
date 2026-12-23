# SPDX-License-Identifier: GPL-3.0-or-later
"""The daily update check on systems where the store does not come from a package manager.

The installers run it once a day (systemd user timer, XDG autostart or Windows Task Scheduler).
It only tells: updating stays the "Update" button in the store. Each release is announced once.
It follows the store's own setting "Look for updates".
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import engine  # noqa: E402,F401  (finds UNI)
from i18n import tr  # noqa: E402
from uni.engine import appupdate, backend, prefs  # noqa: E402


def installed_version(folder: str = _HERE) -> str:
    """VERSION of the store beside this file, read as text: importing app.py would start Qt."""
    with open(os.path.join(folder, "app.py"), encoding="utf-8") as fh:
        found = re.search(r"""(?m)^VERSION\s*=\s*["']([0-9.]+)["']""", fh.read())
    return found[1] if found else ""


def state_file() -> str:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "sunshine-store", "announced-update")


def announce(version: str) -> bool:
    """True when the user was told. False (no desktop to tell) means: try again next time."""
    title = f"Sunshine Store {version} is available"
    if sys.platform != "win32":
        tool = shutil.which("notify-send")
        if tool:
            try:
                if subprocess.run([tool, "-a", "Sunshine Store", "-i", "sunshine-store", title,
                                   tr("Open Sunshine Store and press Update.")], timeout=30).returncode == 0:
                    return True
            except (OSError, subprocess.SubprocessError):      # broken or hanging: use the window below
                pass
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return False
    # Windows, and desktops without a notification tool: a small window of our own.
    from PyQt6.QtWidgets import QApplication, QMessageBox

    app = QApplication.instance() or QApplication(["sunshine-store"])
    box = QMessageBox(QMessageBox.Icon.Information, "Sunshine Store", title + ".")
    open_button = box.addButton(tr("Open Sunshine Store"), QMessageBox.ButtonRole.AcceptRole)
    box.addButton(tr("Later"), QMessageBox.ButtonRole.RejectRole)
    box.exec()
    if box.clickedButton() is open_button:
        subprocess.Popen([sys.executable, os.path.join(_HERE, "app.py")], start_new_session=True)
    del app
    return True


def run(check=appupdate.check, tell=announce, enabled=None) -> str:
    """The announced version, or "" when there was nothing to say."""
    if enabled is None:
        enabled = prefs.get(backend.load_config(), "check_updates")
    if not enabled:
        return ""
    found = check(installed_version())
    if not found:                       # up to date, offline, or an answer that makes no sense
        return ""
    path = state_file()
    try:
        with open(path, encoding="utf-8") as fh:
            if fh.read().strip() == found.version:
                return ""
    except OSError:
        pass
    if not tell(found.version):
        return ""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(found.version + "\n")
    return found.version


if __name__ == "__main__":
    announced = run()
    if announced:
        print(f"announced Sunshine Store {announced}")
