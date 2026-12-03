"""Exercise the Linux installer against isolated fake tools, never the host package manager."""
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "install.sh"


class InstallerContract(unittest.TestCase):
    def test_native_library_fallback_is_selected_and_install_stays_in_temp_home(self):
        # Each iteration exposes exactly one fake distro manager on PATH. The installer cannot
        # discover or invoke the host's apt/dnf/zypper, and fake commands only record arguments.
        expected = {
            "apt-get": ["install", "-y", "libgl1", "libegl1", "libglib2.0-0"],
            "dnf": ["install", "-y", "libglvnd-glx", "libglvnd-egl", "glib2"],
            "zypper": ["--non-interactive", "install", "Mesa-libGL1", "Mesa-libEGL1"],
        }
        for manager, prefix in expected.items():
            with self.subTest(manager=manager), tempfile.TemporaryDirectory(prefix="sunstore-installer-") as temp:
                root = Path(temp)
                home = root / "home"
                data = root / "data"
                fakebin = root / "bin"
                uni_source = root / "uni-source"
                fakebin.mkdir()
                uni_source.mkdir()

                # Supply the ordinary shell utilities the installer needs, but no host manager.
                for utility in ("sh", "mkdir", "mktemp", "grep", "sed", "sort", "tail", "cp", "chmod", "rm"):
                    source = Path("/usr/bin") / utility
                    if not source.exists():
                        source = Path("/bin") / utility
                    (fakebin / utility).symlink_to(source)

                fake_python = root / "fake-python"
                fake_python.write_text(
                    "#!" + sys.executable + "\n"
                    "import os, subprocess, sys\n"
                    "args = sys.argv[1:]\n"
                    "if args[:2] == ['-m', 'pip']:\n    raise SystemExit(0)\n"
                    "if args and args[0] == '-c':\n"
                    "    if 'from PyQt6 import QtWidgets' in args[1]:\n        raise SystemExit(1)\n"
                    "    env = dict(os.environ)\n"
                    "    site = os.path.join(env['XDG_DATA_HOME'], 'uni', 'venv', 'site')\n"
                    "    env['PYTHONPATH'] = site + os.pathsep + env.get('PYTHONPATH', '')\n"
                    "    raise SystemExit(subprocess.call([sys.executable, '-c', args[1], *args[2:]], env=env))\n"
                    "raise SystemExit(4)\n",
                    encoding="utf-8",
                )
                fake_python.chmod(0o755)
                install_uni = uni_source / "install.sh"
                install_uni.write_text(
                    "#!/bin/sh\nset -eu\n"
                    'mkdir -p "$XDG_DATA_HOME/uni/venv/bin" "$XDG_DATA_HOME/uni/venv/site/uni"\n'
                    'cp "$FAKE_PYTHON" "$XDG_DATA_HOME/uni/venv/bin/python"\n'
                    'printf \'__version__ = "0.5.1"\\n\' > "$XDG_DATA_HOME/uni/venv/site/uni/__init__.py"\n'
                    'printf \'#!/bin/sh\\nexit 0\\n\' > "$XDG_DATA_HOME/uni/venv/bin/uni"\n'
                    'chmod 755 "$XDG_DATA_HOME/uni/venv/bin/python" "$XDG_DATA_HOME/uni/venv/bin/uni"\n',
                    encoding="utf-8",
                )
                install_uni.chmod(0o755)

                (fakebin / "id").write_text("#!/bin/sh\nprintf '0\\n'\n", encoding="utf-8")
                (fakebin / "id").chmod(0o755)
                # No xcb-cursor entry forces the library fallback. Its resulting package command
                # is intercepted by the selected fake manager and recorded for assertions.
                (fakebin / "ldconfig").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                (fakebin / "ldconfig").chmod(0o755)
                log = root / "manager-call.txt"
                manager_script = fakebin / manager
                manager_script.write_text(
                    "#!" + sys.executable + "\n"
                    "import os, sys\n"
                    "open(os.environ['INSTALLER_MANAGER_LOG'], 'w', encoding='utf-8').write(' '.join(sys.argv[1:]))\n",
                    encoding="utf-8",
                )
                manager_script.chmod(0o755)

                env = dict(os.environ)
                env.update({
                    "HOME": str(home),
                    "XDG_DATA_HOME": str(data),
                    "PATH": str(fakebin),
                    "SUNSTORE_REF": "test-ref",
                    "SUNSTORE_SOURCE": str(ROOT),
                    "UNI_SOURCE": str(uni_source),
                    "UNI_YES": "1",
                    "FAKE_PYTHON": str(fake_python),
                    "INSTALLER_MANAGER_LOG": str(log),
                })
                result = subprocess.run(["/bin/sh", str(INSTALLER)], env=env, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertTrue(log.is_file(), result.stdout + result.stderr)
                args = shlex.split(log.read_text(encoding="utf-8"))
                self.assertEqual(args[:len(prefix)], prefix)

                app = data / "sunshine-store" / "app"
                self.assertTrue((app / "app.py").is_file())
                self.assertTrue((home / ".local/bin/sunshine-store").is_file())
                self.assertTrue((home / ".local/bin/sunshine-store-tui").is_file())
                desktop = (data / "applications/sunshine-store.desktop").read_text(encoding="utf-8")
                self.assertIn(str(home / ".local/bin/sunshine-store"), desktop)


if __name__ == "__main__":
    unittest.main()
