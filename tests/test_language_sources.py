"""Cross-platform Store wiring for live language sources; all package actions are mocked/planned."""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNI = os.path.abspath(os.environ.get("UNI_PATH") or os.path.join(ROOT, "..", "UNI-pkg-manager"))
sys.path[:0] = [os.path.join(ROOT, "src"), UNI]

from uni.engine import actions, backend, system
from uni.engine.actions import Change
from uni.engine.backend import Pkg


class LanguageSources(unittest.TestCase):
    def test_live_registry_results_are_adapted_to_store_packages(self):
        candidate = mock.Mock(ref="requests", version="2.32.0", description="HTTP library", url="https://example.test")
        with mock.patch.object(system, "available_sources", return_value=("pip",)), \
             mock.patch("uni.engine.backend.shutil.which", return_value="/bin/pip"), \
             mock.patch("uni.langpkg.installed", return_value={"requests"}), \
             mock.patch("uni.langpkg.search", return_value=[candidate]):
            found = backend.language_search("requests", "pip")
        self.assertEqual(len(found), 1)
        key, pkg = found[0]
        self.assertEqual((pkg.name, pkg.source, pkg.version, pkg.desc, pkg.url, pkg.installed),
                         ("requests", "pip", "2.32.0", "HTTP library", "https://example.test", True))
        self.assertTrue(key)

    def test_store_plan_uses_user_scoped_commands_without_root(self):
        for source in ("npm", "pnpm", "pip"):
            with self.subTest(source=source):
                plan = actions.plan([Change(source, "demo-package", "demo-package")], helper="paru")
                self.assertEqual(len(plan), 1)
                self.assertEqual(plan[0].argv[-1], "demo-package")
                self.assertIn("user-level", plan[0].title)
                self.assertNotIn("sudo", plan[0].argv)
                self.assertNotIn("pkexec", plan[0].argv)

    def test_existing_brew_backend_preserves_formula_and_cask_actions(self):
        formula = actions.change_for(Pkg(name="ripgrep", source="brew", repo="Homebrew formula"))
        cask = actions.change_for(Pkg(name="visual-studio-code", source="brew", repo="Homebrew cask"))
        self.assertEqual(formula.ref, "ripgrep")
        self.assertEqual(cask.ref, "cask:visual-studio-code")
        formula_plan = actions.plan([formula], helper="paru")
        cask_plan = actions.plan([cask], helper="paru")
        self.assertEqual(formula_plan[0].argv, ["brew", "install", "--formula", "ripgrep"])
        self.assertEqual(cask_plan[0].argv, ["brew", "install", "--cask", "visual-studio-code"])

    def test_installed_language_packages_are_in_store_installed_listing(self):
        with mock.patch.object(system, "native", return_value=""), \
             mock.patch.object(system, "available_sources", return_value=("npm", "pnpm", "pip")), \
             mock.patch("uni.engine.backend.shutil.which", return_value="/bin/manager"), \
             mock.patch("uni.langpkg.installed", side_effect=lambda source: {"demo"}):
            result = backend.language_installed_pkgs()
        self.assertEqual({(p.name, p.source) for p in result}, {("demo", "npm"), ("demo", "pnpm"), ("demo", "pip")})

    def test_existing_brew_backend_preserves_formula_and_cask_actions(self):
        formula = actions.change_for(Pkg(name="ripgrep", source="brew", repo="Homebrew formula"))
        cask = actions.change_for(Pkg(name="visual-studio-code", source="brew", repo="Homebrew cask"))
        self.assertEqual(formula.ref, "ripgrep")
        self.assertEqual(cask.ref, "cask:visual-studio-code")
        plan = actions.plan([cask], helper="paru")
        self.assertEqual(plan[0].argv, ["brew", "install", "--cask", "visual-studio-code"])


if __name__ == "__main__":
    unittest.main()
