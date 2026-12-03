"""Static checks for platform install choices shown on the public site."""
import os
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class SiteInstallOptions(unittest.TestCase):
    def test_supported_linux_installers_are_listed(self):
        with open(os.path.join(ROOT, "docs/index.html"), encoding="utf-8") as file:
            page = file.read()
        for name in ("Arch Linux", "Debian / Ubuntu", "Fedora", "openSUSE", "Windows 10 / 11"):
            with self.subTest(platform=name):
                self.assertIn(f'"{name}":[[', page)
        installer = "curl -fsSL https://raw.githubusercontent.com/tak0dan/sunshine-store/main/install.sh | sh"
        self.assertEqual(page.count(installer), 3)


if __name__ == "__main__":
    unittest.main()
