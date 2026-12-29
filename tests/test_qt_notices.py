"""licenses/Qt-third-party.txt: the code of others inside Qt is named for the Qt that ships (tools/qt_notices.py).

No test here asks the network: Qt's source is made up."""
import importlib.util
import json
import os

import pytest
from fakes import ROOT


@pytest.fixture(scope="module")
def notices():
    spec = importlib.util.spec_from_file_location("qt_notices", os.path.join(ROOT, "tools", "qt_notices.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FILES = {
    "src/3rdparty/fonts/qt_attribution.json": json.dumps(
        [{"Name": "Font Reader", "Version": "2.1", "License": "Font Licence or another", "LicenseId": "FTL OR GPL-2.0-only",
          "LicenseFile": "LICENSE.txt", "Copyright": ["Copyright A", "Copyright B"], "Homepage": "https://fonts.invalid"},
         {"Name": "Shapes", "LicenseId": "MIT AND Zlib", "LicenseFile": "../shapes/COPYING", "Copyright": "Copyright C\nand D"}]),
    # a line break inside a text, as some of Qt's own files have
    "src/corelib/hash/qt_attribution.json": '{"Name": "Hash", "LicenseId": "CC0-1.0",\n "Description": "two\nlines"}',
    "src/android/qt_attribution.json": '{"Name": "Native Style for Android 9", "LicenseId": "MIT"}',
    "src/testlib/3rdparty/qt_attribution.json": '{"Name": "A test library", "LicenseId": "MIT"}',
    "util/qt_attribution.json": '{"Name": "A tool", "LicenseId": "MIT"}',
    "src/3rdparty/fonts/LICENSE.txt": "Choose one of the two.\r\n",
    "src/3rdparty/shapes/COPYING": "the terms of Shapes  \n",
    "LICENSES/FTL.txt": "the terms of the font licence\n",
    "LICENSES/CC0-1.0.txt": "nobody's\n",
}


def source(notices, files):
    asked = []

    def get(url):
        asked.append(url)
        if url == notices.TREE % "9.8.7":
            return json.dumps({"tree": [{"path": path} for path in files]})
        return files[url.removeprefix(notices.RAW % ("9.8.7", ""))]
    return notices.Source("9.8.7", get), asked


def test_every_part_is_there_with_its_owner_and_its_terms(notices):
    made, _asked = source(notices, FILES)
    text = notices.document(made)
    assert text.startswith("The code of other people inside Qt 9.8.7\n")
    for told in ("Font Reader 2.1\n    Copyright A\n    Copyright B\n", "https://fonts.invalid", "Copyright C\n    and D\n",
                 "Choose one of the two.\n", "the terms of the font licence", "the terms of Shapes\n", "Hash\n", "nobody's"):
        assert told in text, told
    # its own file first, and the licence that file only points at
    assert "Licence: Font Licence or another (text 1, 2)" in text and "Licence: MIT AND Zlib (text 4)" in text
    assert "\r" not in text and " \n" not in text


def test_what_the_packages_do_not_carry_is_not_named(notices):
    made, asked = source(notices, FILES)
    text = notices.document(made)
    for absent in ("Android", "A test library", "A tool"):
        assert absent not in text
    assert not [url for url in asked if "testlib" in url or "/util/" in url]


@pytest.mark.parametrize("broken, said", [
    ({"src/x/qt_attribution.json": '{"Name": "No terms"}'}, "No terms names no licence"),
    ({"src/x/qt_attribution.json": '{"Name": "Lost", "LicenseFile": "GONE"}'}, "has no src/x/GONE"),
])
def test_a_part_without_its_terms_stops_the_tool(notices, broken, said):
    made, _asked = source(notices, broken)
    with pytest.raises(SystemExit, match=said):
        notices.document(made)


def test_the_file_that_ships_is_for_the_qt_that_ships(notices, monkeypatch, tmp_path, capsys):
    """Red after the version of Qt moved: python tools/qt_notices.py writes the file again."""
    assert notices.main(["--check"]) == 0, capsys.readouterr().err
    with open(notices.OUT, encoding="utf-8") as handle:
        text = handle.read()
    for part in ("Freetype 2 ", "HarfBuzz", "PCRE2", "LibPNG", "Unicode Character Database", "Wayland"):
        assert part in text, part
    other = tmp_path / "gui.txt"
    other.write_text("PySide6-Essentials==99.0.1 \\\n    --hash=sha256:0\n", encoding="utf-8")
    monkeypatch.setattr(notices, "pinned", lambda pinned=notices.pinned: pinned(str(other)))
    assert notices.main(["--check"]) == 1 and "99.0.1" in capsys.readouterr().err
    monkeypatch.setattr(notices, "OUT", str(tmp_path / "none.txt"))
    assert notices.written(notices.OUT) == ""


def test_a_file_without_the_pin_says_so(notices, tmp_path):
    other = tmp_path / "gui.txt"
    other.write_text("PySide6-Essentials>=6\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="no PySide6-Essentials"):
        notices.pinned(str(other))
