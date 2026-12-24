"""``tools/update_makers.py``: the public lists of the IEEE become ``data/makers.txt``.

It runs once a release, by hand, over three files somebody else writes. So what it keeps is
checked here on a small list with every oddity the real ones hold, and what it must refuse
to write is planted.
"""
import importlib.util
import os

import pytest
from conftest import ROOT
from fakes import check


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location(
        "update_makers", os.path.join(ROOT, "tools", "update_makers.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HEAD = "Registry,Assignment,Organization Name,Organization Address\n"
LARGE = HEAD + (
    'MA-L,000393,"Apple, Inc.","1 Infinite Loop Cupertino CA US 95014 "\n'
    'MA-L,A4D1D2,"Apple, Inc.","1 Infinite Loop Cupertino CA US 95014 "\n'
    'MA-L,B827EB,Raspberry Pi Foundation,"Mitchell Wood House Caldecote GB CB23 7NU "\n'
    'MA-L,70B3D5,IEEE Registration Authority,445 Hoes Lane Piscataway NJ US 08554\n'
    "MA-L,F8A2CF,Private,\n"
    "MA-L,080030,CERN,CH-1211 GENEVE SUISSE\n"
    "MA-L,080030,ROYAL MELBOURNE INST OF TECH,GPO BOX 2476V AU\n"
    "MA-L,00G000,Not a prefix,\n"
    "MA-L,001122,,\n")
SMALL = HEAD + 'MA-S,70B3D5FFF,"Funk|Pipe ""Radio"" GmbH & Co. KG",Somewhere DE\n'


def test_a_maker_keeps_its_prefixes_and_loses_its_address(tool):
    made = tool.makers_of([LARGE, SMALL])
    check("one maker, all its blocks", made["Apple"] == ["000393", "A4D1D2"], f"({made})")
    check("a block handed out in parts and one without a public owner name nobody",
          not {"IEEE Registration Authority", "Private"} & set(made), f"({made})")
    check("a prefix with two owners goes to the first",
          made["CERN"] == ["080030"] and len(made) == 4, f"({made})")
    text = tool.written(made)
    check("no postal address in the file", "Cupertino" not in text and "Hoes" not in text)
    check("a line is a name and its prefixes, whatever the name held",
          "Funk Pipe Radio|70B3D5FFF\n" in text, f"({text})")


@pytest.mark.parametrize("name, short", [
    ("Apple, Inc.", "Apple"),
    ("HUAWEI TECHNOLOGIES CO.,LTD", "HUAWEI TECHNOLOGIES"),
    ("Samsung Electronics Co.,Ltd", "Samsung Electronics"),
    ("Robert Bosch GmbH", "Robert Bosch"),
    ("Co., Ltd.", "Co"),                                # nothing but a legal form: something stays
    ("ACME\u3000\u200bNetworks\n", "ACME Networks"),     # a wide space, an invisible one
    ("AVM \u2013 Berlin", "AVM - Berlin"),
    ("x" * 60, "x" * 37 + "..."),
    ("R&amp;M", "R&M"),                                  # written the way a web page does
    ("Caf&#233; &amp; Co. KG", "Caf\u00e9"),
])
def test_a_name_that_fits_a_cell(tool, name, short):
    check(f"{name!r}", tool.short_name(name) == short, f"({tool.short_name(name)!r})")


def lists(large, medium=0, small=0):
    """The three lists, each believed with that many prefixes."""
    return {"large": (6, large), "medium": (7, medium), "small": (9, small)}


def test_what_must_not_be_written_is_named(tool, monkeypatch):
    monkeypatch.setattr(tool, "LISTS", lists(2))
    good = "Apple|000393|A4D1D2\nCERN|080030\n"
    check("a whole file is fine", tool.problems(good) == [])
    for wrong, why in (("Apple\n" + good, "a line without a prefix"),
                       ("|001122\n" + good, "a line without a name"),
                       ("X|12345\n" + good, "a prefix of another length"),
                       ("X|080030\n" + good, "a prefix twice"),
                       ("Apple|000393\n", "a list that came back cut")):
        check(why, len(tool.problems(wrong)) == 1, f"({tool.problems(wrong)})")


def test_a_cut_list_leaves_the_file_as_it_was(tool, monkeypatch, tmp_path, capsys):
    path = tmp_path / "makers.txt"
    path.write_text("Apple|000393\n", encoding="utf-8")
    monkeypatch.setattr(tool, "FILE", str(path))
    monkeypatch.setattr(tool, "LISTS", lists(100))
    monkeypatch.setattr(tool, "download", lambda _url: LARGE)
    check("it answers 1", tool.main([]) == 1)
    check("and says nothing was written", "nothing written" in capsys.readouterr().out)
    check("nor was it", path.read_text(encoding="utf-8") == "Apple|000393\n")
    monkeypatch.setattr(tool, "LISTS", lists(3))
    check("a whole one is written", tool.main([]) == 0
          and path.read_bytes() == b"Apple|000393|A4D1D2\nCERN|080030\nRaspberry Pi Foundation|B827EB\n",
          f"({path.read_bytes()})")
    check("and --check reads that one", tool.main(["--check"]) == 0)


def test_one_list_that_came_back_empty_is_seen_behind_the_big_one(tool):
    """Counted together, 40 000 large blocks hid that all 7 000 small ones were missing."""
    with open(tool.FILE, encoding="utf-8") as handle:
        whole = handle.read()
    check("canary: the file is whole", tool.problems(whole) == [], f"({tool.problems(whole)})")
    for digits in (6, 7, 9):
        cut = "".join(line + "\n" for line in whole.splitlines()
                      if all(len(prefix) != digits for prefix in line.split("|")[1:]))
        wrong = tool.problems(cut)
        check(f"without the {digits}-digit list", any(f"of {digits} digits" in line for line in wrong), f"({wrong})")
