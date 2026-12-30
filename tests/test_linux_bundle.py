"""``tools/linux_bundle.py``: the libraries the Linux package takes from the system,
and the check CI runs on the package it built. The check is proven able to fail on
each thing it looks for (a tool that cannot fail proves nothing)."""
import os
import re
import sys

import pytest
from fakes import ROOT, check

from beantester import legal

sys.path.insert(0, os.path.join(ROOT, "tools"))

import linux_bundle                                          # noqa: E402

GOOD = ("_internal/libX11.so.6", "_internal/libxcb-cursor.so.0", "_internal/libpython3.15.so.1.0",
        "_internal/libxkbcommon.so.0", "_internal/libxkbcommon-x11.so.0",
        "_internal/pydivert/bpf/libebpfdivert.so",
        "_internal/PySide6/Qt/lib/libQt6Core.so.6",
        "_internal/python3.15/lib-dynload/_ssl.cpython-315-x86_64-linux-gnu.so")
ASKS = b"\x7fELF...\0libc.so.6\0GLIBC_2.4\0GLIBC_%s\0GLIBC_2.17\0GLIBCXX_3.4.29\0"


def _bundle(tmp_path, names, data=ASKS % b"2.35"):
    for name in names:
        path = tmp_path / "BeanNetworkTester" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return str(tmp_path / "BeanNetworkTester")


def _one(tmp_path, name, said):
    """The package with one library more: exactly that one is named."""
    folder = _bundle(tmp_path / name.replace("/", "_"), (*GOOD, f"_internal/{name}"))
    found = linux_bundle.problems(folder)
    check(f"{name} is caught", len(found) == 1 and os.path.basename(name) in found[0] and said in found[0], f"({found})")
    return folder


def test_a_bundle_that_keeps_to_the_list_passes(tmp_path, capsys):
    folder = _bundle(tmp_path, GOOD)
    check("nothing wrong", linux_bundle.problems(folder) == [], f"({linux_bundle.problems(folder)})")
    check("and the command says so", linux_bundle.main(["check", folder]) == 0
          and "none of them the system's own" in capsys.readouterr().out)


@pytest.mark.parametrize("name", [
    # a bundled fontconfig 2.15 rejects Arch's 2.18 configuration (measured)
    "libfontconfig.so.1", "libfreetype.so.6", "libexpat.so.1", "libpng16.so.16", "libbrotlicommon.so.1",
    "libbrotlidec.so.1", "libbz2.so.1.0",
    # one copy in a process: the system's graphics drivers are written in C++ as well
    "libstdc++.so.6", "libgcc_s.so.1",
    # every desktop runs on them
    "libglib-2.0.so.0", "libgthread-2.0.so.0", "libdbus-1.so.3", "libsystemd.so.0", "libpcre2-8.so.0",
    # the system's libxcb needs them, so they are there (measured)
    "libXau.so.6", "libXdmcp.so.6", "libbsd.so.0", "libmd.so.0",
    # one from the build's system looks for certificates where Fedora and Arch keep none (measured)
    "libssl.so.3", "libcrypto.so.3"])
def test_what_the_system_has_is_not_carried(tmp_path, name):
    check(f"{name}: the command fails", linux_bundle.main(["check", _one(tmp_path, name, "from the system")]) == 1)


@pytest.mark.parametrize("name", [
    "python3.15/lib-dynload/_bz2.cpython-315-x86_64-linux-gnu.so",
    "python3.15/lib-dynload/_lzma.cpython-315-x86_64-linux-gnu.so",
    "python3.15/lib-dynload/_zstd.cpython-315-x86_64-linux-gnu.so",
    "python3.15/lib-dynload/_uuid.cpython-315-x86_64-linux-gnu.so",
    "liblzma.so.5", "libuuid.so.1", "libgbm.so.1", "libxcb-glx.so.0"])
def test_what_the_program_never_uses_is_not_carried(tmp_path, name):
    _one(tmp_path, name, "never uses")
    check("a module that only starts like one stays", not linux_bundle.not_needed("_bz2x.cpython-315.so"))


def test_a_library_nobody_named_is_found(tmp_path):
    """It would ship without its licence. One inside a package of Python came with that package."""
    _one(tmp_path, "libsqlite3.so.0", "CARRIED does not name")
    folder = _bundle(tmp_path / "inside", (*GOOD, "_internal/PySide6/Qt/lib/libicudata.so.73"))
    check("one of the toolkit's own is not a stranger", linux_bundle.problems(folder) == [])


def test_every_carried_library_has_its_component():
    """The list of what lies beside the program leads to the licence list, which leads to the texts."""
    known = {name for name, *_ in legal.components("linux")}
    check("every component is in the registry", set(linux_bundle.CARRIED.values()) <= known,
          f"({set(linux_bundle.CARRIED.values()) - known})")


@pytest.mark.parametrize("asked, newest", [
    (ASKS % b"2.35", (2, 35)), (ASKS % b"2.9", (2, 17)), (ASKS % b"2.36", (2, 36)), (b"\x7fELF", None),
    (b"\0GLIBC_PRIVATE\0", None), (b"\0GLIBC_2.2.5\0", (2, 2, 5)), (b"\0GLIBC_2.4\0GLIBC_ABI_DT_RELR\0", (2, 36))])
def test_what_a_library_asks_of_the_c_library_is_read(asked, newest):
    assert linux_bundle.glibc_of(asked) == newest


def test_a_library_that_needs_a_newer_system_than_promised_is_found(tmp_path):
    """The program, not only its libraries, and a text file that speaks of a version is no program."""
    assert linux_bundle.GLIBC == (2, 35)
    folder = _bundle(tmp_path, GOOD)
    _bundle(tmp_path, ["BeanNetworkTester"], ASKS % b"2.38")
    _bundle(tmp_path, ["_internal/notes.txt"], b"\0GLIBC_2.99\0")
    assert linux_bundle.problems(folder) == ["BeanNetworkTester asks for glibc 2.38, and the package promises 2.35"]


def test_a_link_is_found_wherever_it_leads(tmp_path):
    """Found in a review: the wheel and the npm package refuse a link, so a release with one stops there."""
    folder = _bundle(tmp_path, GOOD)
    leads = {"libQt6Core.so.6": "libz.so.1", "libQt6Network.so.6": "gone.so.6", "more": "python3.15"}
    try:
        for name, target in leads.items():
            os.symlink(target, os.path.join(folder, "_internal", name), target_is_directory=name == "more")
    except OSError:
        pytest.skip("this account may not make links")
    assert linux_bundle.problems(folder) == [
        f"has a link {os.path.join('_internal', name)}, and a package of PyPI or npm cannot hold one" for name in leads]


def test_a_bundle_missing_what_it_must_carry_fails(tmp_path):
    # Written out, not read from MUST_CARRY: a part dropped from the list would
    # otherwise drop out of this test too (a mutation measured exactly that).
    for part in ("libebpfdivert.so", "_ssl.", "libxcb-cursor.so", "libxkbcommon.so", "libxkbcommon-x11.so"):
        folder = _bundle(tmp_path / part, [n for n in GOOD if part not in n])
        found = linux_bundle.problems(folder)
        check(f"no {part}: caught", found == [f"does not carry {part}"], f"({found})")
    check("no folder at all fails", linux_bundle.problems(str(tmp_path / "none")) != [])


def test_libraries_the_bundle_keeps_are_not_mistaken_for_the_systems():
    for name in ("libxkbcommon.so.0", "libX11.so.6", "libpython3.15.so.1.0", "libz.so.1", "libzstd.so.1",
                 "libffi.so.8", "_ssl.cpython-315-x86_64-linux-gnu.so"):
        check(f"{name} stays", not linux_bundle.taken_from_system(name) and not linux_bundle.not_needed(name))
    check("a path is judged by its file name",
          linux_bundle.taken_from_system("/x/_internal/libfreetype.so.6"))


def _installed_for_the_package(workflow):
    """What a workflow installs before it starts the package, without the tools of the test itself."""
    text = re.sub(r"\\\n *", "", workflow)
    lists = dict(re.findall(r"^  (\w+): >-\n +(.+)$", text, re.MULTILINE))
    line, = re.findall(r"ci_apt_install\.sh xvfb x11-utils desktop-file-utils (.+)", text)
    return re.sub(r"\$(\w+)", lambda name: lists[name[1]], line).split()


def test_the_package_is_started_beside_what_a_desktop_has_and_nothing_it_brings_itself():
    """Two workflows start it, each with a list of its own. A library the package brings, installed there as
    well, hides that the package has lost it: seen in a review, the two lists were not the same."""
    lists = []
    for name in ("ci.yml", "release.yml"):
        with open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8") as file:
            lists.append(_installed_for_the_package(file.read()))
    assert lists[0] == lists[1] and len(lists[0]) > 4
    assert not [package for package in lists[0] if package.startswith(("libxcb", "libxkbcommon", "libx11"))]
    planted = "env:\n  SOME: >-\n    libegl1 libxkbcommon0\n  bash tools/ci_apt_install.sh xvfb x11-utils desktop-file-utils $SOME\n"
    assert _installed_for_the_package(planted) == ["libegl1", "libxkbcommon0"]


def test_a_wrong_command_line_is_refused(capsys):
    check("usage", linux_bundle.main([]) == 2 and "usage" in capsys.readouterr().err)
