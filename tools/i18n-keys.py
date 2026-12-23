#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""List every text the store passes to tr(), in source order, one JSON array: the keys the catalogues need."""
import ast
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def keys():
    seen = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "src", "*.py"))):
        if os.path.basename(path).startswith("catalog_") or path.endswith("i18n.py"):
            continue
        for node in ast.walk(ast.parse(open(path, encoding="utf-8").read())):
            if (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and len(node.args) == 1
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                seen.setdefault(node.args[0].value, None)
    return list(seen)


if __name__ == "__main__":
    json.dump(keys(), sys.stdout, ensure_ascii=False, indent=0)
