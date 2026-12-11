#!/usr/bin/env python3
"""Write the AUR recipe for a store release. Nothing in it is typed by hand:

    tools/release-aur.py VERSION [--uni TAG]

the engine requirement from src/enginever.py,
the bundled engine is the newest UNI release that satisfies it, and the checksums are computed from the
published archives. Needs makepkg (for .SRCINFO).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import enginever  # noqa: E402

AUR = os.path.join(ROOT, "packaging", "aur")


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "release-script"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def checksum(repo: str, tag: str) -> str:
    # The short codeload form is accepted consistently; the refs/tags form
    # intermittently returns 404 even when the tag is already advertised.
    return hashlib.sha256(fetch(f"https://codeload.github.com/tak0dan/{repo}/tar.gz/{tag}")).hexdigest()


def main() -> int:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("version", help="the store release, e.g. 0.9.1 (its tag must be published)")
    args.add_argument("--uni", help="bundle this UNI tag instead of the newest one")
    opts = args.parse_args()
    listing = subprocess.run(["git", "ls-remote", "--tags", "--refs", "https://github.com/tak0dan/UNI-pkg-manager"],
                             capture_output=True, text=True, check=True).stdout   # not subject to the API rate limit
    tags = [line.rsplit("refs/tags/", 1)[1] for line in listing.splitlines() if "refs/tags/" in line]
    uni = opts.uni or enginever.newest(tags)
    if not uni or not enginever.satisfies(uni):
        print(f"no UNI release {enginever.MINIMUM} or newer", file=sys.stderr)
        return 1
    path = os.path.join(AUR, "PKGBUILD")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    sums = f"sha256sums=('{checksum('sunshine-store', 'v' + opts.version)}'\n            '{checksum('UNI-pkg-manager', uni)}')"
    for pattern, value in ((r"(?m)^pkgver=.*$", f"pkgver={opts.version}"), (r"(?m)^pkgrel=.*$", "pkgrel=1"),
                           (r"(?m)^_univer=.*$", f"_univer={uni.lstrip('v')}"),
                           (r"(?m)^_unimin=.*$", f"_unimin={enginever.MINIMUM}"), (r"sha256sums=\([^)]*\)", sums)):
        text, count = re.subn(pattern, value, text, count=1)
        if count != 1:
            print(f"PKGBUILD has no line matching {pattern}", file=sys.stderr)
            return 1
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    srcinfo = subprocess.run(["makepkg", "--printsrcinfo"], cwd=AUR, capture_output=True, text=True, check=True).stdout
    with open(os.path.join(AUR, ".SRCINFO"), "w", encoding="utf-8") as f:
        f.write(srcinfo)
    print(f"store {opts.version}, bundled UNI {uni}, needs UNI {enginever.MINIMUM} or newer")
    return 0


if __name__ == "__main__":
    sys.exit(main())
