"""``tools/window_bundle.py``: what of the window a frozen build carries, and the check of a built one. The
check is shown each thing it looks for, because one that cannot fail proves nothing."""
import ast
import importlib.util
import os
import sys

import pytest
from fakes import ROOT

from beantester.tool_registry import TOOLS
from beantester.window.core.pages import PAGES

sys.path.insert(0, os.path.join(ROOT, "tools"))

import window_bundle  # noqa: E402

QT = "_internal/PySide6"
NEEDED = {
    "win32": [f"{QT}/Qt6Core.dll", f"{QT}/Qt6Gui.dll", f"{QT}/Qt6Widgets.dll", f"{QT}/Qt6Svg.dll",
              f"{QT}/plugins/platforms/qwindows.dll", f"{QT}/plugins/imageformats/qico.dll"],
    "linux": [f"{QT}/Qt/lib/libQt6Core.so.6", f"{QT}/Qt/lib/libQt6Gui.so.6", f"{QT}/Qt/lib/libQt6Widgets.so.6",
              f"{QT}/Qt/lib/libQt6Svg.so.6", f"{QT}/Qt/plugins/platforms/libqxcb.so",
              f"{QT}/Qt/plugins/imageformats/libqico.so", "_internal/libxcb-cursor.so.0"]}


def built(folder, platform, more=(), without=""):
    """A made-up build with everything in it but ``without``."""
    look = [f"_internal/{base}/{os.path.basename(source)}" for source, base in window_bundle.data_files()]
    for name in (*NEEDED[platform], *look, *more):
        if not without or without not in name:
            place = folder / name.replace("\\", "/")
            place.parent.mkdir(parents=True, exist_ok=True)
            place.write_bytes(b"x")
    return str(folder)


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_a_build_with_all_of_it_and_nothing_else_passes(tmp_path, platform):
    assert window_bundle.problems(built(tmp_path, platform), platform) == []


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_a_build_without_a_part_of_the_window_is_found(tmp_path, platform):
    for at, part in enumerate((*window_bundle.MUST_CARRY[platform], "sheet.qss", "sizes.json")):
        found = window_bundle.problems(built(tmp_path / str(at), platform, without=part), platform)
        assert len(found) == 1 and part in found[0], (part, found)


@pytest.mark.parametrize("name", [
    f"{QT}/Qt6Network.dll", f"{QT}/opengl32sw.dll", f"{QT}/plugins/sqldrivers/qsqlite.dll",
    f"{QT}/plugins/imageformats/qtiff.dll", f"{QT}/plugins/platforms/qoffscreen.dll", f"{QT}/translations/qt_de.qm",
    f"{QT}/Qt/lib/libQt6Quick.so.6", f"{QT}/Qt/plugins/platformthemes/libqgtk3.so",
    f"{QT}/Qt/plugins/tls/libqopensslbackend.so"])
def test_what_the_window_never_uses_is_found(tmp_path, name):
    found = window_bundle.problems(built(tmp_path, "win32", [name]), "win32")
    assert len(found) == 1 and os.path.basename(name) in found[0], found
    assert window_bundle.left_out(name.replace("/", "\\")), "the same file as Windows writes its place"


def test_the_files_of_others_are_nobodys_business():
    """The rule is about the toolkit: a library with such a name somewhere else is not ours to leave out."""
    for name in ("_internal/pydivert/translations/x.txt", "_internal/Qt6Network.dll", "lang/de.json"):
        assert not window_bundle.left_out(name), name


@pytest.mark.parametrize("above", ["C:/plugins/project", "/srv/translations/project"])
def test_where_the_toolkit_itself_lies_does_not_matter(above):
    """Found in a review: a folder with such a name above the project left the whole toolkit out."""
    assert not window_bundle.left_out(f"{above}/site-packages/PySide6/Qt6Core.dll")
    assert window_bundle.left_out(f"{above}/site-packages/PySide6/translations/qt_de.qm")


def test_an_empty_folder_is_no_build(tmp_path, capsys):
    assert window_bundle.main(["check", str(tmp_path / "nothing")]) == 1
    assert "no such folder" in capsys.readouterr().err
    assert window_bundle.main([]) == 2


def test_every_page_and_every_tool_is_named():
    """They are loaded by name when they are opened: a build without one opens, and breaks at that press."""
    named = set(window_bundle.modules())
    assert "beantester.window" in named and "beantester.window.start" in named
    pages = {page.view.split(":")[0] for page in PAGES.values()}
    assert {f"beantester.window.pages.{name}" for name in pages} <= named
    assert {f"beantester.window.core.toolbox.{tool.id}" for tool in TOOLS} <= named
    assert all(importlib.util.find_spec(name) for name in named), "a name that is no module"


def test_the_window_uses_no_part_of_the_toolkit_that_is_left_out():
    """A page that begins to use Qt's network would work from the sources and break in the build."""
    used = set()
    for name in window_bundle.modules():
        with open(importlib.util.find_spec(name).origin, encoding="utf-8") as file:
            for node in ast.walk(ast.parse(file.read())):
                if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("PySide6."):
                    used.add(node.module)
                elif isinstance(node, ast.Import):
                    used |= {one.name for one in node.names if one.name.startswith("PySide6.")}
    assert {"PySide6.QtWidgets", "PySide6.QtSvg"} <= used, "nothing was read"
    assert not used & set(window_bundle.EXCLUDED_MODULES)
