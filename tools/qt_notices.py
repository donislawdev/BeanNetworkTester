#!/usr/bin/env python3
"""Write ``licenses/Qt-third-party.txt``: the code of other people inside Qt, and its licences.

    python tools/qt_notices.py            # for the Qt pinned in requirements-gui.txt
    python tools/qt_notices.py --check    # is the file the one for that Qt? asks nobody

Qt draws the window with libraries of others compiled into its own: FreeType, HarfBuzz, PCRE2, libpng and
some forty more. Their licences ask that the notice travels with the program, and the wheels of Qt for
Python bring no such text. Qt's source does: a ``qt_attribution.json`` beside each part says whose it is
and which file is its licence. This reads them at the tag of the pinned version.

Run it when the version of Qt moves; ``tests/test_qt_notices.py`` is red until then. A part that is new in
that Qt is taken by itself. ``LEFT_OUT`` names the ones the packages do not carry.
"""
import argparse
import json
import os
import posixpath
import re
import sys
import urllib.request
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PINS = os.path.join(ROOT, "requirements-gui.txt")
OUT = os.path.join(ROOT, "licenses", "Qt-third-party.txt")

TREE = "https://api.github.com/repos/qt/qtbase/git/trees/v%s?recursive=1"
RAW = "https://raw.githubusercontent.com/qt/qtbase/v%s/%s"
NOTE = "qt_attribution.json"
TITLE = "The code of other people inside Qt %s"

# Beginnings of the names of the parts that are not in the packages, and why.
LEFT_OUT = {
    "Native Style for Android": "Android",
    "Gradle wrapper": "a tool that builds for Android",
    "Cocoa Platform Plugin": "macOS",
    "QEventDispatcher on macOS": "macOS",
    "DejaVu Fonts": "Qt in a web browser",
    "SQLite": "Qt SQL, which tools/window_bundle.py leaves out",
    "The Public Suffix List": "Qt Network, which tools/window_bundle.py leaves out",
    "libpsl": "Qt Network, which tools/window_bundle.py leaves out",
}
# Folders of the source whose notes are about tests and tools.
NOT_SHIPPED = ("src/testlib/", "src/testinternal/")
# A licence file that only points at another text: the text to add.
ALSO = {"FTL": "LICENSES/FTL.txt"}

RULE = "=" * 78


def pinned(path=PINS):
    with open(path, encoding="utf-8") as handle:
        found = re.search(r"^PySide6-Essentials==(\d+\.\d+\.\d+)\b", handle.read(), re.M)
    if not found:
        raise SystemExit(f"qt_notices: no PySide6-Essentials==x.y.z in {path}")
    return found.group(1)


def fetch(url, timeout=30):
    # Both addresses are literals of this file; what is put into them is a version of digits and dots (pinned)
    # and a path GitHub listed, escaped, so neither the scheme nor the host can move.
    # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
    with urllib.request.urlopen(url, timeout=timeout) as response:
        data = response.read()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


class Source:
    """The text files of Qt's source at one version."""

    def __init__(self, version, get=fetch):
        self.version, self.get = version, get
        self.paths = {one["path"] for one in json.loads(get(TREE % version))["tree"]}

    def read(self, path):
        if path not in self.paths:
            raise SystemExit(f"qt_notices: Qt {self.version} has no {path}")
        return self.get(RAW % (self.version, quote(path)))

    def notes(self):
        """[(folder, entry)] of every part a package can carry."""
        found = []
        for path in sorted(self.paths):
            if path.startswith("src/") and path.endswith("/" + NOTE) and not path.startswith(NOT_SHIPPED):
                # strict=False: some of these files have line breaks inside their texts
                read = json.loads(self.read(path), strict=False)
                found += [(posixpath.dirname(path), one) for one in (read if isinstance(read, list) else [read])]
        return [(folder, one) for folder, one in found if not one["Name"].startswith(tuple(LEFT_OUT))]


def _lines(value):
    return [value] if isinstance(value, str) else list(value or [])


def texts_of(folder, entry):
    """The paths of the licence texts of one part: its own file, or Qt's copy of the licence it names."""
    own = _lines(entry.get("LicenseFile")) + _lines(entry.get("LicenseFiles"))
    ids = re.findall(r"[\w.+-]+", re.sub(r"\b(AND|OR|WITH)\b", " ", entry.get("LicenseId", "")))
    paths = [posixpath.normpath(posixpath.join(folder, name)) for name in own]
    paths = paths or [f"LICENSES/{one}.txt" for one in ids]
    return paths + [ALSO[one] for one in ids if one in ALSO and ALSO[one] not in paths]


def document(source):
    numbers, parts = {}, []
    for folder, entry in sorted(source.notes(), key=lambda pair: pair[1]["Name"].lower()):
        paths = texts_of(folder, entry)
        if not paths:
            raise SystemExit(f"qt_notices: {entry['Name']} names no licence")
        for path in paths:
            numbers.setdefault(path, len(numbers) + 1)
        told = ", ".join(str(numbers[path]) for path in paths)
        lines = [" ".join(filter(None, (entry["Name"], entry.get("Version", ""))))]
        lines += [f"    {one.strip()}" for value in _lines(entry.get("Copyright")) for one in value.splitlines() if one.strip()]
        lines += [f"    Licence: {entry.get('License') or entry.get('LicenseId')} (text {told})"]
        lines += [f"    {entry['Homepage']}"] if entry.get("Homepage") else []
        parts.append("\n".join(lines))
    head = [TITLE % source.version,
            "",
            "Qt draws the window of Bean Network Tester. These parts of it were written by",
            "others and are used under the licences below. The list is Qt's own, from the notes",
            f"in the source of qtbase {source.version}, and covers the packages for Windows and for Linux:",
            "a few parts are only in one of them.",
            ""]
    body = ["\n\n".join(parts), ""]
    for path, number in numbers.items():
        body += [RULE, f"Text {number}: {posixpath.basename(path)}", RULE, "", source.read(path).strip("\r\n"), ""]
    lines = "\n".join(head + body).replace("\r\n", "\n").split("\n")
    return "\n".join(line.rstrip() for line in lines).rstrip("\n") + "\n"


def written(path=OUT):
    """The version of Qt the file was written for, or "" without one."""
    try:
        with open(path, encoding="utf-8") as handle:
            first = handle.readline().strip()
    except OSError:
        return ""
    before = TITLE % ""
    return first.removeprefix(before) if first.startswith(before) else ""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="write nothing, say whether the file fits the pinned Qt")
    args = parser.parse_args(argv)
    version = pinned()
    if args.check:
        has = written()
        if has != version:
            print(f"qt_notices: the notices are for Qt {has or '(none)'}, the pin is {version}: "
                  f"run python tools/qt_notices.py", file=sys.stderr)
            return 1
        return 0
    text = document(Source(version))
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print(f"{os.path.relpath(OUT, ROOT)}: Qt {version}, {len(text) // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
