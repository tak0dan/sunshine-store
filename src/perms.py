# SPDX-License-Identifier: GPL-3.0-or-later
"""Files the store cannot read, said in plain words.

A package built in a folder with restrictive default permissions (an ACL that shuts "others" out)
can install files only root can open. This finds them in the store, in UNI and among Qt's
plugins, names the package that owns each, and shows the command that would open them. It never
runs that command. Standard library only: it runs before UNI or any Qt plugin is loaded.
"""
from __future__ import annotations

import os
import shlex
import shutil
import stat
import subprocess
import sys
from typing import NamedTuple

from i18n import tr

# the plugin folders a Qt window loads from
QT_FOLDERS = ("styles", "platforms", "platformthemes", "platforminputcontexts", "imageformats", "iconengines",
              "xcbglintegrations", "wayland-shell-integration", "wayland-decoration-client",
              "wayland-graphics-integration-client", "tls")
SHOWN = 6                     # paths listed per package


class Finding(NamedTuple):
    path: str
    tree: str = ""            # for the store's and UNI's own files: the folder to open as a whole
    fatal: bool = False       # the program cannot start without it


def _can_read(path: str) -> bool:
    try:
        mode = os.stat(path).st_mode
    except PermissionError:
        return False
    except OSError:
        return True           # gone, or a dangling link: not a permission problem
    return os.access(path, os.R_OK | os.X_OK if stat.S_ISDIR(mode) else os.R_OK)


def unreadable(top: str) -> list[str]:
    """Files and folders at or below top that this user cannot open. A closed folder is listed once."""
    if sys.platform == "win32" or not os.path.lexists(top):
        return []
    if not _can_read(top):
        return [top]
    found = []
    for folder, folders, files in os.walk(top):
        # Python ignores an unreadable cache and reads the source
        folders[:] = [d for d in folders if d != "__pycache__"]
        for name in list(folders):
            if not _can_read(os.path.join(folder, name)):
                found.append(os.path.join(folder, name))
                folders.remove(name)
        found += [p for p in (os.path.join(folder, f) for f in files) if not _can_read(p)]
    return sorted(found)


def package_dir(name: str, paths: list[str]) -> str | None:
    """Where `import name` would look, found without opening anything inside it."""
    for entry in paths:
        candidate = os.path.join(entry or ".", name)
        if os.path.isdir(candidate):
            return os.path.abspath(candidate)
    return None


def own_files(store_dir: str, uni_dir: str | None) -> list[Finding]:
    found = []
    for tree in (store_dir, uni_dir):
        if tree:
            for path in unreadable(tree):
                needed = path.endswith((".py", ".toml", ".json")) or os.path.isdir(path)
                found.append(Finding(path, tree, needed))
    return found


def qt_plugins(roots: list[str]) -> list[Finding]:
    seen, found = set(), []
    for root in roots:
        if not root or os.path.realpath(root) in seen:
            continue
        seen.add(os.path.realpath(root))
        if not _can_read(root):
            found.append(Finding(root))
            continue
        for name in QT_FOLDERS:
            found += [Finding(p) for p in unreadable(os.path.join(root, name))]
    return found


def owner(path: str) -> str | None:
    """The installed package a file belongs to, asked of the package database."""
    asks = []
    if os.path.isdir("/var/lib/pacman/local"):          # Debian has a game called pacman
        asks.append(["pacman", "-Qqo", path])
    asks += [["dpkg-query", "-S", path], ["rpm", "-qf", "--qf", "%{NAME}\n", path]]
    for argv in asks:
        if not shutil.which(argv[0]):
            continue
        try:
            done = subprocess.run(argv, capture_output=True, text=True, timeout=15, env={**os.environ, "LC_ALL": "C"})
        except (OSError, subprocess.SubprocessError):
            continue
        lines = done.stdout.strip().splitlines()
        if done.returncode == 0 and lines:
            return lines[0].partition(": /")[0].strip()      # dpkg says "package: /path"
    return None


def command(paths: list[str]) -> str:
    """The command that lets every user read these. Shown to the person, never run."""
    def mine(path):
        try:
            return os.stat(path).st_uid == os.getuid()
        except OSError:
            return False
    parts = ["chmod"] if all(mine(p) for p in paths) else ["sudo", "chmod"]
    if any(os.path.isdir(p) for p in paths):
        parts.append("-R")
    return " ".join(parts + ["a+rX"] + [shlex.quote(p) for p in paths])


def report(findings: list[Finding]) -> str:
    groups: dict = {}
    for f in findings:
        groups.setdefault((owner(f.path), f.tree), []).append(f.path)
    lines = [tr("Some files cannot be read: their permissions shut your user out.")]
    for (package, tree), paths in groups.items():
        whose = f"package {package}" if package else "not owned by any package"
        part = "part of Sunshine Store or UNI" if tree else "a Qt plugin or library, not part of Sunshine Store"
        lines += ["", f"{whose} ({part}):"]
        lines += [f"  {p}" for p in paths[:SHOWN]]
        if len(paths) > SHOWN:
            lines.append(f"  ... and {len(paths) - SHOWN} more")
        lines += [tr("To open them, you can run:"), "  " + command([tree] if tree else paths)]
    lines.append("")
    if any(f.fatal for f in findings):
        lines.append(tr("Sunshine Store cannot start until this is fixed."))
    elif all(f.tree for f in findings):
        lines.append(tr("Sunshine Store works meanwhile, without these files."))
    else:
        lines.append(tr("Sunshine Store works meanwhile; Qt does without such a plugin (without a style, the look differs)."))
    lines.append(tr("The usual cause is a package built in a folder whose default permissions (ACL) shut other users "
                 "out; building it there again brings the problem back. Nothing was changed."))
    return "\n".join(lines)


def stop(findings: list[Finding]) -> None:
    """Explain and leave. Started from a menu there is no terminal to read, so also try a message box."""
    text = report(findings)
    print(text, file=sys.stderr)
    widgets = sys.modules.get("PyQt6.QtWidgets")
    if widgets and not (sys.stderr and sys.stderr.isatty()) and os.environ.get("QT_QPA_PLATFORM") != "offscreen" \
            and (sys.platform == "darwin" or os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        _app = widgets.QApplication.instance() or widgets.QApplication(sys.argv[:1])
        widgets.QMessageBox.critical(None, "Sunshine Store", text)
    sys.exit(1)
