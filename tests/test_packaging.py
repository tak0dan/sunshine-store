# SPDX-License-Identifier: GPL-3.0-or-later
"""The release one-liners (bootstrap.sh, bootstrap.ps1) and what goes into the packages."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return fh.read()


VERSION = re.search(r'(?m)^VERSION = "([0-9.]+)"', read("src/app.py"))[1]


class Pins(unittest.TestCase):
    def test_one_liners_are_pinned_to_this_release(self):
        self.assertIn(f"\n    release=v{VERSION} ", read("bootstrap.sh"))
        self.assertIn(f"$release = 'v{VERSION}'", read("bootstrap.ps1"))
        for name in ("README.md", "bootstrap.sh", "bootstrap.ps1"):
            tags = re.findall(r"sunshine-store/([^/\s]+)/bootstrap\.(?:sh|ps1)", read(name))
            self.assertTrue(tags, name)
            self.assertEqual(set(tags), {f"v{VERSION}"}, name)

    def test_powershell_files_are_ascii_and_never_exit(self):
        text = read("bootstrap.ps1")
        text.encode("ascii")
        self.assertNotRegex(text, r"(?m)^\s*exit\b")

    def test_every_source_file_is_installed_by_make(self):
        makefile = read("Makefile")
        for name in os.listdir(os.path.join(ROOT, "src")):
            if name.endswith(".py"):
                self.assertIn(f"src/{name} ", makefile)


@unittest.skipIf(sys.platform == "win32", "needs a POSIX shell")
class Bootstrap(unittest.TestCase):
    """Every outside command is a stub that only writes its name down."""
    STUBS = ("curl wget tar gzip sed awk grep sort mktemp apt-get dnf zypper xbps-install pacman pkg sudo paru git "
             "makepkg rm cp head tail sh sunshine sunshine_ sun s").split()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name
        self.bin = os.path.join(self.dir, "bin")
        os.mkdir(self.bin)
        self.log = os.path.join(self.dir, "log")
        for name in self.STUBS:
            self.stub(name, f'echo "{name} $*" >> "{self.log}"')
        self.stub("uname", 'echo "${FAKE_KERNEL:-Linux}"')
        self.stub("id", 'echo "${FAKE_UID:-1000}"')

    def stub(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w") as fh:
            fh.write("#!/bin/sh\n" + body + "\n")
        os.chmod(path, 0o755)

    def run_script(self, text, os_release="ID=debian", **env):
        release = os.path.join(self.dir, "os-release")
        with open(release, "w") as fh:
            fh.write(os_release + "\n")
        # a new session has no terminal, as under "curl | sh" with nobody watching
        return subprocess.run([shutil.which("sh")], input=text, capture_output=True, text=True, cwd=self.dir,
                              start_new_session=True, timeout=30,
                              env={"PATH": self.bin, "OS_RELEASE": release, "HOME": self.dir, **env})

    def calls(self):
        if not os.path.exists(self.log):
            return ""
        with open(self.log) as fh:
            return fh.read()

    def test_a_cut_off_download_does_nothing(self):
        text = read("bootstrap.sh")
        whole = len(text.rstrip())                      # anything shorter lacks the closing brace
        bad = []
        ends = set(range(0, whole, 11)) | set(range(whole - 40, whole)) | {m.end() for m in re.finditer("\n", text[:whole])}
        for end in sorted(ends):
            done = self.run_script(text[:end], SUNSTORE_YES="1")
            if done.stdout or self.calls():
                bad.append((end, done.stdout, self.calls()))
                break
        self.assertEqual(bad, [])

    def test_other_systems_are_refused_honestly(self):
        for kernel, words in (("Darwin", "macOS support has not been built"), ("MINGW64_NT-10.0", "bootstrap.ps1"),
                              ("FreeBSD", "not FreeBSD")):
            done = self.run_script(read("bootstrap.sh"), FAKE_KERNEL=kernel, SUNSTORE_YES="1")
            self.assertEqual(done.returncode, 1, kernel)
            self.assertIn(words, done.stderr)
        self.assertEqual(self.calls(), "")
        for name in ("apt-get", "dnf", "zypper", "xbps-install"):
            os.remove(os.path.join(self.bin, name))
        done = self.run_script(read("bootstrap.sh"), "ID=alpine", SUNSTORE_YES="1")
        self.assertIn("no supported package manager", done.stderr)
        self.assertEqual(self.calls(), "")

    def test_nobody_to_ask_changes_nothing(self):
        done = self.run_script(read("bootstrap.sh"))
        self.assertEqual(done.returncode, 1)
        self.assertIn("Nothing was changed", done.stderr)
        self.assertEqual(self.calls(), "")

    def test_not_through_sudo(self):
        done = self.run_script(read("bootstrap.sh"), FAKE_UID="0", SUDO_USER="someone", SUNSTORE_YES="1")
        self.assertIn("without sudo", done.stderr)
        self.assertEqual(self.calls(), "")

    def test_arch_uses_the_aur_helper(self):
        done = self.run_script(read("bootstrap.sh"), "ID=cachyos\nID_LIKE=arch", SUNSTORE_YES="1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("paru -S --needed --noconfirm sunshine-store", self.calls())
        self.assertNotIn("pacman -S ", self.calls())

    def test_an_incomplete_installer_is_not_run(self):
        source = os.path.join(self.dir, "source")
        os.mkdir(source)
        for tool in ("cp", "head", "tail", "mktemp", "rm"):          # the real ones, for this test
            os.remove(os.path.join(self.bin, tool))
            os.symlink(shutil.which(tool), os.path.join(self.bin, tool))
        marker = os.path.join(self.dir, "ran")
        for body, runs in (("<html>sign in</html>\n", False), ('#!/bin/sh\nmain() {\n', False),
                           (f'#!/bin/sh\nmain() {{ echo "$SUNSTORE_REF ${{UNI_YES:-}}" > "{marker}"; }}\nmain "$@"\n', True)):
            with open(os.path.join(source, "install.sh"), "w") as fh:
                fh.write(body)
            self.stub("sh", f'exec {shutil.which("sh")} "$@"')
            done = self.run_script(read("bootstrap.sh"), SUNSTORE_YES="1", SUNSTORE_SOURCE=source, TMPDIR=self.dir)
            self.assertEqual(os.path.exists(marker), runs, done.stderr)
        with open(marker) as fh:
            self.assertEqual(fh.read(), f"v{VERSION} 1\n")


if __name__ == "__main__":
    unittest.main()
