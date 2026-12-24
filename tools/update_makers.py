#!/usr/bin/env python3
"""Rebuild ``data/makers.txt``: who made a network device, by the start of its MAC address.

    python tools/update_makers.py              # download the three IEEE lists and write the file
    python tools/update_makers.py --check      # read the file only: is it whole?

The lists are the IEEE Registration Authority's public ones (MA-L, MA-M and MA-S: 6, 7 and 9
hexadecimal digits). The program never downloads them: a person runs this before a release
and commits the result, so a release knows the makers of its day.

What is kept is the maker's name and its prefixes, one maker a line (``Name|0003F9|...``) -
not the postal addresses, which are most of the lists. ``beantester/makers.py`` reads it.
"""
import argparse
import csv
import html
import io
import os
import re
import sys
import unicodedata
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.path.join(ROOT, "data", "makers.txt")
# Each list, the length of its prefixes, and the fewest it is believed with: about four fifths
# of what it had on 2026-12-24 (40226, 6680 and 7336). Fewer: it came back cut.
LISTS = {"https://standards-oui.ieee.org/oui/oui.csv": (6, 32000),
         "https://standards-oui.ieee.org/oui28/mam.csv": (7, 5000),
         "https://standards-oui.ieee.org/oui36/oui36.csv": (9, 5500)}
MAX_BYTES = 32 << 20            # a list is 1 to 4 MB
LONGEST_NAME = 40
# A block the IEEE cut up and handed out in parts, and an owner who asked not to be named.
NOBODY = frozenset({"ieee registration authority", "private"})
# The end of a company's name that says its legal form, not who it is.
LEGAL = re.compile(
    r"[\s,.]+(?:inc|incorporated|corp|corporation|co|company|ltd|limited|llc|l\.l\.c|llp|lp|plc|gmbh|ag|kg|"
    r"se|sa|s\.a|s\.a\.s|sas|spa|s\.p\.a|srl|s\.r\.l|bv|b\.v|nv|n\.v|ab|as|a/s|aps|oy|oyj|kk|k\.k|pty|pte|pvt|"
    r"sdn|bhd|s\.l|sl|slu|lda|ltda|sp\. z o\.o|z o\.o|s\.r\.o|d\.o\.o|co\.,? ?ltd|\(.*\))\.?$", re.IGNORECASE)
PREFIX = re.compile(r"[0-9A-F]{6}|[0-9A-F]{7}|[0-9A-F]{9}")


def _plain(char):
    """Any space or invisible character as a space, any dash as a hyphen."""
    kind = unicodedata.category(char)
    if kind[0] in "CZ":
        return " "
    return "-" if kind == "Pd" else char


def short_name(name):
    """A maker's name for a table cell: one line, no legal form, at most ``LONGEST_NAME``.
    The lists write some names the way a web page does ("R&amp;M", "Caf&#233;")."""
    name = unicodedata.normalize("NFKC", html.unescape(name))
    name = "".join(_plain(c) for c in name)
    name = " ".join(name.replace("|", " ").replace('"', "").split())
    while (shorter := LEGAL.sub("", name).rstrip(" ,.&-")) and shorter != name:
        name = shorter
    return name if len(name) <= LONGEST_NAME else name[:LONGEST_NAME - 3].rstrip() + "..."


def makers_of(texts):
    """``{name: sorted prefixes}`` out of the lists' CSV texts. A prefix with several owners
    (two old ones have them) goes to the first."""
    found, given = {}, set()
    for text in texts:
        for row in csv.DictReader(io.StringIO(text)):
            prefix = (row.get("Assignment") or "").strip().upper()
            name = (row.get("Organization Name") or "").strip()
            if PREFIX.fullmatch(prefix) and prefix not in given and name.lower() not in NOBODY | {""}:
                given.add(prefix)
                found.setdefault(short_name(name) or name, set()).add(prefix)
    return {name: sorted(prefixes) for name, prefixes in found.items()}


def written(makers):
    """The file's text."""
    return "".join(f"{name}|{'|'.join(prefixes)}\n" for name, prefixes in
                   sorted(makers.items(), key=lambda item: (item[0].casefold(), item[0])))


def problems(text):
    """What is wrong with a file's text: a line of another shape, a prefix twice, too few."""
    wrong, seen = [], set()
    for number, line in enumerate(text.splitlines(), 1):
        name, *prefixes = line.split("|")
        if not name or not prefixes or not all(PREFIX.fullmatch(p) for p in prefixes):
            wrong.append(f"line {number}: {line[:60]!r}")
        for prefix in prefixes:
            if prefix in seen:
                wrong.append(f"line {number}: {prefix} belongs to two makers")
            seen.add(prefix)
    for digits, least in LISTS.values():
        found = sum(len(prefix) == digits for prefix in seen)
        if found < least:
            wrong.append(f"{found} prefixes of {digits} digits, at least {least} expected")
    return wrong


def download(url):
    # It says what it is: the server refuses the name Python's library gives by itself (418).
    asked = urllib.request.Request(url, headers={"User-Agent": "update-makers/1.0"})  # noqa: S310
    # S310: the three addresses above, https each.
    with urllib.request.urlopen(asked, timeout=60) as answer:  # noqa: S310
        data = answer.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"{url}: more than {MAX_BYTES} bytes")
    print(f"{url}: {len(data)} bytes")
    return data.decode("utf-8-sig")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="read the file only")
    args = parser.parse_args(argv)
    if args.check:
        with open(FILE, encoding="utf-8") as handle:
            text = handle.read()
    else:
        text = written(makers_of(download(url) for url in LISTS))
    wrong = problems(text)
    for line in wrong[:20]:
        print(line)
    if not wrong and not args.check:
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        with open(FILE, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    print(f"{text.count(chr(10))} makers, {text.count('|')} prefixes, {len(text.encode())} bytes: "
          + ("WRONG, nothing written" if wrong else "ok"))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
