# SPDX-License-Identifier: GPL-3.0-or-later
"""Which UNI engine the store needs, and how to compare it with what is there.

MINIMUM is the only place the requirement is written. The runtime check, both installers, CI and the
packaging recipe all read it from here (standard library only: installers run this before anything
is installed).

It is the UNI release that was the newest when this store was released: the engine it was built and
tested with. tools/release.py writes it, and CI refuses a release tag whose MINIMUM is older than the
newest UNI. UNI stays backwards compatible, so the installers always pull the newest UNI release.
"""
from __future__ import annotations

import re
import sys

MINIMUM = "0.8.4"                     # written by tools/release.py: the newest UNI at release time

# A version may arrive as a tag (v0.5.0), a package (uni-pkg-0.5.0-1-any, uni-engine=0.5.0, 1:0.5.0-2),
# a development build (0.5.0.r20.g61761e8, 0.5.0+3.gabc), program output ("uni 0.5.0") or a pre-release (0.6.0rc1).
_FOUND = re.compile(r"(?:^|[\s=/_-]|(?<![\w.])v|\d+:)v?(\d+(?:\.\d+)+)((?:[._-]?(?:alpha|beta|rc|pre|dev)\.?\d*)?)", re.I)


def parse(text: str) -> tuple[tuple[int, ...], int] | None:
    """(release numbers without trailing zeros, 0 for a pre-release and 1 for a release), or None."""
    found = _FOUND.search(str(text).strip())
    if not found:
        return None                   # e.g. "r20.61761e8": a commit count says nothing about the release
    numbers = [int(n) for n in found.group(1).split(".")]
    while len(numbers) > 1 and numbers[-1] == 0:
        numbers.pop()
    return tuple(numbers), 0 if found.group(2) else 1


def satisfies(have: str, minimum: str = MINIMUM) -> bool:
    got, need = parse(have), parse(minimum)
    if need is None:
        raise ValueError(f"not a version: {minimum!r}")
    return got is not None and got >= need


def newest(names, minimum: str = MINIMUM) -> str | None:
    """The newest released tag among names that satisfies minimum, spelled as it was given."""
    good = [n for n in names if re.fullmatch(r"v?\d+(\.\d+)+", n) and satisfies(n, minimum)]
    return max(good, key=parse, default=None)


def main(argv: list[str]) -> int:
    """`minimum` prints MINIMUM; `check VERSION` exits 0 if it is enough; `pick` reads tag names from stdin."""
    if argv == ["minimum"]:
        print(MINIMUM)
    elif len(argv) == 2 and argv[0] == "check":
        return 0 if satisfies(argv[1]) else 1
    elif argv == ["pick"]:
        tag = newest(sys.stdin.read().split())
        if tag is None:
            print(f"no UNI release {MINIMUM} or newer was found", file=sys.stderr)
            return 1
        print(tag)
    else:
        print(main.__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
