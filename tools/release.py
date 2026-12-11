#!/usr/bin/env python3
"""Prepare a store release: the version, and the UNI engine it is built against.

    tools/release.py VERSION            set VERSION and require the newest UNI release
    tools/release.py --check            exit 1 when MINIMUM is older than the newest UNI release (CI, on tags)

A store release always requires the UNI release that was the newest when it was made: that is the
engine it was built and tested with. UNI stays backwards compatible, so the installers then pull the
newest UNI that exists, which is that one or a later one. No engine version is typed by hand.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from urllib.error import HTTPError, URLError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import enginever  # noqa: E402

TAGS = "https://api.github.com/repos/tak0dan/UNI-pkg-manager/tags?per_page=100"
TAG_REFS = "https://github.com/tak0dan/UNI-pkg-manager.git/info/refs?service=git-upload-pack"
APP = os.path.join(ROOT, "src", "app.py")
ENGINEVER = os.path.join(ROOT, "src", "enginever.py")


def newest_uni() -> str:
    """The newest released UNI, without the v."""
    request = urllib.request.Request(TAGS, headers={"User-Agent": "release-script", "Accept": "application/vnd.github+json"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            names = [t["name"] for t in json.load(response)]
    except (HTTPError, URLError):
        refs = urllib.request.Request(TAG_REFS, headers={"User-Agent": "release-script"})
        with urllib.request.urlopen(refs, timeout=60) as response:
            names = [name.decode("ascii", "replace")
                     for name in re.findall(rb"refs/tags/([^\s\x00^]+)", response.read())]
    tag = enginever.newest(names, "0.0")
    if tag is None:
        raise SystemExit("no UNI release was found")
    return tag.removeprefix("v")


def rewrite(path: str, pattern: str, value: str) -> None:
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    new, count = re.subn(pattern, lambda m: m.group(1) + value + m.group(2), text, count=1, flags=re.M)
    if count != 1:
        raise SystemExit(f"{os.path.relpath(path, ROOT)}: the line to change was not found")
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(new)


def main(argv: list[str]) -> int:
    if argv == ["--check"]:
        uni = newest_uni()
        if not enginever.satisfies(enginever.MINIMUM, uni):
            print(f"src/enginever.py requires UNI {enginever.MINIMUM}, but UNI {uni} is the newest release. "
                  f"Run tools/release.py with the store version to build against it.", file=sys.stderr)
            return 1
        print(f"requires UNI {enginever.MINIMUM}; the newest release is {uni}")
        return 0
    if len(argv) != 1 or not re.fullmatch(r"\d+\.\d+\.\d+(?:\.\d+)?", argv[0]):
        print(__doc__, file=sys.stderr)
        return 2
    uni = newest_uni()
    rewrite(APP, r'^(VERSION = ")[^"]*(")', argv[0])
    rewrite(ENGINEVER, r'^(MINIMUM = ")[^"]*(")', uni)
    print(f"Sunshine Store {argv[0]}, built against UNI {uni} (the newest release); "
          f"commit as: Release Sunshine Store {argv[0]} (needs UNI {uni})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
