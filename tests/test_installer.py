"""Exercise the Linux installer using an isolated temp home and fake package tools."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "install.sh"


@unittest.skipIf(sys.platform != "linux", "the Linux shell installer is tested on Linux")
class InstallerContract(unittest.TestCase):
    def test_installs_atomically_into_user_data_and_sets_update_check(self):
        with tempfile.TemporaryDirectory(prefix="sunstore-installer-") as temp:
            root = Path(temp)
            home, data, config, fakebin, uni_source = (root / name for name in
                                                       ("home", "data", "config", "bin", "uni-source"))
            fakebin.mkdir()
            uni_source.mkdir()
            os_release = root / "os-release"
            os_release.write_text("ID=debian\n", encoding="utf-8")

            for utility in ("sh", "mkdir", "mktemp", "rm", "mv", "ln", "readlink", "cp", "chmod",
                            "sed", "grep", "head", "tail", "sort"):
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
                "if args and args[0] == '-c' and ('from PyQt6 import QtWidgets' in args[1] or 'import PyQt6.sip, textual, rich' in args[1]):\n"
                "    raise SystemExit(1 if os.environ.get('FAKE_QT_BROKEN') else 0)\n"
                "env = dict(os.environ)\n"
                "site = os.path.join(env['XDG_DATA_HOME'], 'uni', 'venv', 'site')\n"
                "env['PYTHONPATH'] = site + os.pathsep + env.get('PYTHONPATH', '')\n"
                "raise SystemExit(subprocess.call([sys.executable, *args], env=env))\n",
                encoding="utf-8",
            )
            fake_python.chmod(0o755)

            fake_uni = uni_source / "install.sh"
            fake_uni.write_text(
                "#!/bin/sh\n# uni-installer-features:engine-check\nset -eu\n"
                'mkdir -p "$XDG_DATA_HOME/uni/venv/bin" "$XDG_DATA_HOME/uni/venv/site/uni"\n'
                'cp "$FAKE_PYTHON" "$XDG_DATA_HOME/uni/venv/bin/python"\n'
                'printf \'__version__ = "0.8.5"\\n\' > "$XDG_DATA_HOME/uni/venv/site/uni/__init__.py"\n'
                'chmod 755 "$XDG_DATA_HOME/uni/venv/bin/python"\n',
                encoding="utf-8",
            )
            fake_uni.chmod(0o755)
            (fakebin / "id").write_text("#!/bin/sh\nprintf '0\\n'\n", encoding="utf-8")
            (fakebin / "id").chmod(0o755)
            (fakebin / "ldconfig").write_text("#!/bin/sh\nprintf 'libxcb-cursor.so (libc6,x86-64) => /usr/lib/libxcb-cursor.so\\n'\n", encoding="utf-8")
            (fakebin / "ldconfig").chmod(0o755)

            env = dict(os.environ)
            env.update({
                "HOME": str(home),
                "XDG_DATA_HOME": str(data),
                "XDG_CONFIG_HOME": str(config),
                "PATH": str(fakebin),
                "SUNSTORE_REF": "test-ref",
                "SUNSTORE_SOURCE": str(ROOT),
                "UNI_SOURCE": str(uni_source),
                "SUNSTORE_NO_UPDATE_CHECK": "0",
                "FAKE_PYTHON": str(fake_python),
                "OS_RELEASE": str(os_release),
            })
            for manager in ("apt-get", "dnf", "zypper", "xbps-install"):
                self.assertFalse(subprocess.run(["/bin/sh", "-c", f"command -v {manager}"],
                                                 env=env, capture_output=True).returncode == 0)
            result = subprocess.run(["/bin/sh", str(INSTALLER)], env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

            app = data / "sunshine-store" / "app"
            self.assertTrue(app.is_symlink())
            self.assertTrue((app / "app.py").is_file())
            self.assertTrue((home / ".local/bin/sunshine-store").is_file())
            self.assertTrue((home / ".local/bin/sunshine-store-tui").is_file())
            self.assertTrue((data / "applications/sunshine-store.desktop").is_file())
            self.assertTrue((config / "autostart/sunshine-store-update.desktop").is_file())

            env["FAKE_QT_BROKEN"] = "1"
            failed = subprocess.run(["/bin/sh", str(INSTALLER)], env=env, text=True, capture_output=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("no supported system package manager", failed.stderr)
            self.assertTrue(app.is_symlink())


if __name__ == "__main__":
    unittest.main()
