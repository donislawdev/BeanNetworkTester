"""The mutation runner's command line: a mistaken command is a usage error, never a run.

``tools/mutate.py`` is what CI runs to prove the registry's tests can fail. Its own
mistakes have to be loud for the same reason: a filter that matches nothing used
to crash on an empty run (``max()`` of nothing), ``--help`` was taken for a label
filter and crashed the same way, and a second word was dropped without a word.
None of these cases runs a single mutation, so they are instant.

Below them: what a run does to the tree (nothing) and how it reads an answer, on a
repository of three small files, where a mutation takes a second.
"""
import os
import subprocess
import sys
import threading

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import mutate                                               # noqa: E402
from fakes import check                                     # noqa: E402


@pytest.fixture(autouse=True)
def _no_copies(monkeypatch, request):
    """The command line alone: no copy of the tree. ``repo`` below makes real ones."""
    if "repo" not in request.fixturenames:
        monkeypatch.setattr(mutate, "private_copy", lambda folder: folder)


def _answers(monkeypatch, answer):
    """Every entry ends with ``answer(entry)``; the entries that ran, in order."""
    ran = []

    def apply_one(entry, _root):
        ran.append(entry)
        return answer(entry)
    monkeypatch.setattr(mutate, "apply_one", apply_one)
    return ran


def _main(capsys, *args):
    code = mutate.main(["mutate.py", *args])
    out, err = capsys.readouterr()
    return code, out, err


def test_a_label_filter_that_matches_nothing_is_a_usage_error(capsys, monkeypatch):
    ran = _answers(monkeypatch, lambda entry: ("caught", ""))
    code, _out, err = _main(capsys, "no such label anywhere")
    check("exit code 2, not a result", code == 2, f"({code})")
    check("it says which filter matched nothing", "no such label anywhere" in err, f"({err})")
    check("no mutation ran", not ran, f"({ran})")
    # --changed must not turn the same typo into "nothing guarded was touched"
    code, out, _err = _main(capsys, "no such label anywhere", "--changed", "origin/master")
    check("with --changed as well", code == 2 and "nothing guarded" not in out,
          f"({code}, {out})")


def test_help_prints_the_usage_instead_of_running(capsys, monkeypatch):
    ran = _answers(monkeypatch, lambda entry: ("caught", ""))
    for flag in ("--help", "-h"):
        code, out, _err = _main(capsys, flag)
        check(f"{flag} exits 0", code == 0, f"({code})")
        check(f"{flag} prints the usage", "python tools/mutate.py --changed" in out, f"({out})")
    check("and no mutation ran", not ran, f"({len(ran)} ran)")


def test_more_than_one_filter_or_an_unknown_option_is_refused(capsys, monkeypatch):
    ran = _answers(monkeypatch, lambda entry: ("caught", ""))
    for args in (("help", "button"), ("--chnaged", "origin/master"), ("-k", "gui"), ("gui", "--jobs=2")):
        code, _out, err = _main(capsys, *args)
        check(f"{args} is a usage error", code == 2 and "at most one label" in err,
              f"({code}, {err})")
    check("nothing ran", not ran, f"({ran})")


@pytest.mark.parametrize("said", ["0", "-1", "", "four", "2.5", "100", "1 2", "\u0662"])
def test_a_number_of_jobs_that_is_none_is_refused(said, capsys, monkeypatch):
    ran = _answers(monkeypatch, lambda entry: ("caught", ""))
    code, _out, err = _main(capsys, "--jobs", said)
    check(f"{said!r} is a usage error", code == 2 and "--jobs" in err and not ran, f"({code}, {err})")


@pytest.mark.parametrize("option", ["--jobs", "--changed"])
def test_an_option_without_its_value_is_refused(option, capsys):
    with pytest.raises(SystemExit) as ended:
        mutate.main(["mutate.py", option])
    check("exit code 2", ended.value.code == 2 and option in capsys.readouterr().err)


def test_an_entry_that_does_not_compile_fails_every_kind_of_run(capsys, monkeypatch):
    """A mutation that does not compile reddens every test, so it proves nothing. A
    --changed run passed with one (2026-10-27): only the canary's BROKEN was counted."""
    entry = mutate.MUTATIONS[0]
    _answers(monkeypatch, lambda e: ("BROKEN", "does not compile"))
    code, out, _err = _main(capsys, entry["label"])
    check("a filtered run fails and names the entry",
          code == 1 and "BROKEN ENTRIES" in out and entry["label"] in out, f"({code}, {out})")
    monkeypatch.setattr(mutate, "changed_files", lambda ref: {entry["file"]})
    code, out, _err = _main(capsys, "--changed", "origin/master")
    check("so does a --changed run", code == 1 and "BROKEN ENTRIES" in out, f"({code})")
    # The full run: the canary's BROKEN is the one it must have, and no other.
    _answers(monkeypatch, lambda e: ("BROKEN" if e is mutate.CANARY or e is entry else "caught", ""))
    code, out, _err = _main(capsys)
    check("a full run with one more BROKEN than the canary fails",
          code == 1 and "BROKEN ENTRIES" in out and "CANARY DID NOT FIRE" not in out,
          f"({code})")
    _answers(monkeypatch, lambda e: ("BROKEN" if e is mutate.CANARY else "caught", ""))
    code, out, _err = _main(capsys)
    check("and only the canary BROKEN passes", code == 0 and "BROKEN ENTRIES" not in out,
          f"({code})")


def test_a_filter_that_matches_still_runs_only_its_entries(capsys, monkeypatch):
    """The canary for this file: the refusals above must not refuse a good filter."""
    ran = _answers(monkeypatch, lambda entry: ("caught", "t"))
    label = mutate.MUTATIONS[0]["label"]
    code, out, _err = _main(capsys, label)
    check("exit 0", code == 0, f"({code}, {out})")
    labels = [entry["label"] for entry in ran]
    check("the matching entries ran, the canary did not",
          labels and all(label in r for r in labels) and mutate.CANARY["label"] not in labels, f"({labels})")


@pytest.mark.parametrize("state", ["SKIP", "SURVIVED"])
def test_an_entry_without_an_answer_fails_the_run_like_one_that_survived(state, capsys, monkeypatch):
    """One entry said SKIP in every weekly run for months, in the middle of a green log."""
    entry = mutate.MUTATIONS[0]
    _answers(monkeypatch, lambda e: (state if e is entry else "BROKEN" if e is mutate.CANARY else "caught", ""))
    for args in ((entry["label"],), ()):
        code, out, _err = _main(capsys, *args)
        check(f"{args}: the run fails and names it",
              code == 1 and f"{state} ENTRIES" in out and entry["label"] in out.split("ENTRIES")[-1], f"({code})")


def test_entries_run_side_by_side_and_are_told_in_their_order(capsys, monkeypatch):
    """Four at once, each in a copy no other entry is in, and the log reads as one run."""
    entries = mutate.MUTATIONS[:12]
    monkeypatch.setattr(mutate, "MUTATIONS", entries)
    monkeypatch.setattr(mutate, "changed_files", lambda ref: {e["file"] for e in entries})
    together, inside, clash = threading.Barrier(4), set(), []

    def apply_one(entry, root):
        if root in inside:
            clash.append(root)
        inside.add(root)
        together.wait(30)               # opens only when four are here at once
        inside.discard(root)
        return "caught", ""
    monkeypatch.setattr(mutate, "apply_one", apply_one)
    code, out, _err = _main(capsys, "--changed", "origin/master", "--jobs", "4")
    check("all of them ran, four at a time", code == 0 and "caught: 12" in out, f"({code}, {out})")
    check("no two in one copy", not clash, f"({clash})")
    said = [line for line in out.splitlines() if " caught " in line]
    check("told in the registry's order",
          [line.startswith(e["label"]) for line, e in zip(said, entries, strict=True)] == [True] * 12, f"({said})")


# -- a real run, in a small repository ------------------------------------------- #
MODULE = "def double(n):\n    return n * 2\n\n\ndef unused():\n    return 1\n"
TESTS = ("from beantester.small import double\n\n\ndef test_double():\n    assert double(3) == 6\n\n\n"
         "def test_nothing():\n    pass\n")


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    for name, text in (("beantester/__init__.py", ""), ("beantester/small.py", "# committed\n" + MODULE),
                       ("tests/test_small.py", TESTS), ("tools/none.py", ""), (".gitignore", "*.log\n")):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(text.encode())
    for command in (["init", "-q"], ["add", "."],
                    ["-c", "user.name=t", "-c", "user.email=t", "-c", "commit.gpgsign=false",
                     "commit", "-q", "-m", "small"]):
        subprocess.run(["git", *command], cwd=root, check=True)
    # Work that is not committed yet, and CRLF, as some files of the real tree have.
    (root / "beantester" / "small.py").write_bytes(MODULE.replace("\n", "\r\n").encode())
    (root / "tests" / "conftest.py").write_bytes(b"import os, sys\nsys.path.insert(0, os.getcwd())\n")
    (root / "run.log").write_bytes(b"ignored")
    monkeypatch.setattr(mutate, "ROOT", str(root))
    mutate.tests_by_name.cache_clear()
    yield root
    mutate.tests_by_name.cache_clear()


def _tree(root):
    return {str(path.relative_to(root)): path.read_bytes() for path in sorted(root.rglob("*"))
            if path.is_file() and ".git" not in path.relative_to(root).parts}


def _entry(label, old, new, test):
    return {"label": "small: " + label, "file": "beantester/small.py", "old": old, "new": new, "test": test}


def test_a_run_answers_each_entry_and_leaves_the_tree_as_it_was(repo, capsys, monkeypatch):
    entries = {"caught": _entry("guarded", "return n * 2\n", "return n * 3\n", "test_double"),
               "SURVIVED": _entry("not guarded", "return n * 2\n", "return n * 3\n", "test_nothing"),
               "BROKEN": _entry("no syntax", "return n * 2\n", "return n *\n", "test_double")}
    skipped = [_entry("no such text", "no such text", "x", "test_double"),
               _entry("no such test", "return n * 2\n", "return n * 3\n", "test_that_nobody_has"),
               _entry("does not load", "def unused():\n", "import no_such_module\n\n\ndef unused():\n",
                      "test_double")]
    monkeypatch.setattr(mutate, "MUTATIONS", [*entries.values(), *skipped])
    monkeypatch.setattr(mutate, "CANARY", entries["BROKEN"])
    before = _tree(repo)
    code, out, _err = _main(capsys, "small", "--jobs", "2")
    said = {line.split("  ")[0]: line for line in out.splitlines()}
    for state, entry in entries.items():
        check(f"{state}", f" {state} " in said[entry["label"]], f"({said[entry['label']]!r})")
    for entry in skipped:
        check("no answer is a SKIP", " SKIP " in said[entry["label"]], f"({said[entry['label']]!r})")
    check("so the run fails", code == 1)
    check("and nothing in the working tree moved", _tree(repo) == before, f"({sorted(_tree(repo))})")


def test_a_copy_holds_the_work_not_committed_yet_and_no_ignored_file(repo, tmp_path):
    copy = tmp_path / "copy"
    mutate.private_copy(str(copy))
    check("the change on disk, not the commit",
          (copy / "beantester/small.py").read_bytes() == (repo / "beantester/small.py").read_bytes())
    check("a new file is there, an ignored one is not",
          (copy / "tests/conftest.py").is_file() and not (copy / "run.log").exists())
    listed = subprocess.run(["git", "ls-files"], cwd=copy, capture_output=True, text=True, check=True).stdout
    check("and git answers in it", "beantester/small.py" in listed.splitlines(), f"({listed})")


def test_a_test_that_never_ends_is_no_answer(repo, monkeypatch):
    (repo / "tests" / "test_small.py").write_text("def test_waits():\n    import time\n    time.sleep(60)\n",
                                                  encoding="utf-8")
    monkeypatch.setattr(mutate, "TEST_LIMIT_S", 3)
    caught, why = mutate.run_test("test_waits", str(repo))
    check("neither caught nor survived", caught is None and "within 3 s" in why, f"({caught}, {why})")
