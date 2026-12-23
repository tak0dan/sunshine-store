#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the website's Ukrainian, Spanish and French pages (docs/uk, docs/es, docs/fr) from docs/index.html and
the translation table tools/site_l10n_table.py, and put the language switcher and hreflang links into every page.

    python3 tools/build-site-l10n.py          write the pages
    python3 tools/build-site-l10n.py --list   show the English texts that have no translation

docs/index.html stays the English source. A text in it is translated when the table has it word for word:
text between tags, alt / aria-label / content attributes, and whole blocks of markup (the BLOCKS part of the table).
Texts the script in the page builds are looked up at run time in window.L10N (the RUNTIME and DATA parts).
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import site_l10n_table as table  # noqa: E402

BASE = "https://tak0dan.github.io/sunshine-store/"
LANGS = ("en", "uk", "es", "fr")
LABEL = {"en": "EN", "uk": "UA", "es": "ES", "fr": "FR"}
NAME = {"en": "English", "uk": "Українська", "es": "Español", "fr": "Français"}
COLUMN = {"uk": 0, "es": 1, "fr": 2}
SLOT = re.compile(r"\{[a-z]\}")


def _regex(key: str):
    return re.compile("^" + SLOT.sub(r"([\\d.]+)", re.escape(key).replace(r"\{", "{").replace(r"\}", "}")) + "$") if SLOT.search(key) else None


def translate(text: str, lang: str, found: set):
    """The translation of one text, or None. Keys may hold {a}, {b}: numbers that are carried over."""
    key = text.strip()
    if key in table.NODES:
        found.add(key)
        return text.replace(key, table.NODES[key][COLUMN[lang]])
    for k, v in table.NODES.items():
        if "{a}" in k:
            m = _regex(k).match(key)
            if m:
                found.add(k)
                out = v[COLUMN[lang]]
                for slot, value in zip(SLOT.findall(k), m.groups()):
                    out = out.replace(slot, value, 1)
                return text.replace(key, out)
    return None


def split_body(page: str):
    """(markup before the page's script, the rest): only the markup is translated here."""
    cut = page.index('<script src="data.js">')
    return page[:cut], page[cut:]


PARTS = re.compile(r"(<script.*?</script>|<style.*?</style>)", re.S)
ATTRS = re.compile(r'(alt|aria-label|content)="([^"]*)"')


def apply(markup: str, lang: str, found: set) -> str:
    """Translate the text between tags and the alt / aria-label / content attributes; scripts and styles are left alone."""
    def one(part: str) -> str:
        part = re.sub(r">([^<>]+)<", lambda m: ">" + (translate(m.group(1), lang, found) or m.group(1)) + "<", part)
        part = ATTRS.sub(lambda m: f'{m.group(1)}="{translate(m.group(2), lang, found) or m.group(2)}"', part)
        return re.sub(r"(<title>)([^<]*)(</title>)", lambda m: m.group(1) + (translate(m.group(2), lang, found) or m.group(2)) + m.group(3), part)
    return "".join(p if PARTS.fullmatch(p) else one(p) for p in PARTS.split(markup))


def untranslated(markup: str) -> list:
    """English texts of the page that the table does not know and does not list as KEEP (names, commands)."""
    out = []
    for part in PARTS.split(markup):
        if PARTS.fullmatch(part):
            continue
        texts = [m.group(1) for m in re.finditer(r">([^<>]+)<", part)] + [m.group(2) for m in ATTRS.finditer(part)] + re.findall(r"<title>([^<]*)</title>", part)
        for text in texts:
            text = text.strip()
            if re.search(r"[A-Za-z]{3}", text) and text not in table.KEEP and translate(text, "uk", set()) is None:
                out.append(text)
    return out


def switcher(lang: str) -> str:
    up = "" if lang == "en" else "../"
    links = []
    for code in LANGS:
        href = (up + ("" if code == "en" else code + "/")) or "./"
        current = ' aria-current="page"' if code == lang else ""
        links.append(f'<a href="{href}" hreflang="{code}" lang="{code}" title="{NAME[code]}"{current}>{LABEL[code]}</a>')
    return "".join(links)


def hreflang(lang: str) -> str:
    rows = [f'<link rel="canonical" href="{BASE}{"" if lang == "en" else lang + "/"}">']
    rows += [f'<link rel="alternate" hreflang="{c}" href="{BASE}{"" if c == "en" else c + "/"}">' for c in LANGS]
    rows.append(f'<link rel="alternate" hreflang="x-default" href="{BASE}">')
    return "\n".join(rows)


def region(page: str, name: str, content: str) -> str:
    return re.sub(rf"<!--{name}-->.*?<!--/{name}-->", lambda _: f"<!--{name}-->{content}<!--/{name}-->", page, flags=re.S)


def build(lang: str, source: str, found: set) -> str:
    page = region(region(source, "lang", switcher(lang)), "hreflang", "\n" + hreflang(lang) + "\n")
    if lang == "en":
        return page
    markup, script = split_body(page)
    for english, words in table.BLOCKS.items():
        assert english in markup, "block not found: " + english[:60]
        markup = markup.replace(english, words[COLUMN[lang]])
        found.add(english)
    markup = re.sub(r'<script>try\{var l=localStorage.*?</script>\n?', '', markup, flags=re.S)       # only the English page forwards to a saved language
    markup = markup.replace('<html lang="en">', f'<html lang="{lang}">')
    markup = apply(markup, lang, found)
    runtime = {k: v[COLUMN[lang]] for k, v in {**table.RUNTIME, **table.DATA}.items()}
    markup += "<script>window.L10N=" + json.dumps(runtime, ensure_ascii=False, separators=(",", ":")) + ";</script>\n"
    page = markup + script
    page = re.sub(r"""(["'(])img/""", r"\1../img/", page)
    return page.replace('<script src="data.js">', '<script src="../data.js">').replace('href="img/icon.png"', 'href="../img/icon.png"')


def main() -> int:
    path = os.path.join(ROOT, "docs", "index.html")
    source = open(path, encoding="utf-8").read()
    if "--list" in sys.argv:
        prepared = source
        for english in table.BLOCKS:
            prepared = prepared.replace(english, "")
        print("\n".join(untranslated(split_body(prepared)[0])))
        return 0
    found: set = set()
    english = build("en", source, found)
    if english != source:
        open(path, "w", encoding="utf-8").write(english)
    for lang in LANGS[1:]:
        os.makedirs(os.path.join(ROOT, "docs", lang), exist_ok=True)
        with open(os.path.join(ROOT, "docs", lang, "index.html"), "w", encoding="utf-8") as f:
            f.write(build(lang, english, found))
    unused = [k for k in list(table.NODES) + list(table.BLOCKS) if k not in found and k not in table.RELEASE]
    if unused:
        print("table texts that are not on the page any more:", *unused, sep="\n  ")
        return 1
    print("docs/uk, docs/es, docs/fr written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
