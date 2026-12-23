"""Run the mutation registry: break a guarded behaviour, prove the named test reddens.

What question this closes
-------------------------
"Is this test actually guarding what its name says?" A green suite proves nothing
about a behaviour whose guard never fails. The only proof is the sentence "this test
would be red if I broke this" - executed, not asserted.

The registry lives in `tests/test_mutation_registry.py`, because it must ship and
must be checked by the normal suite. This runner is in git because CI runs it.

Traps this already fell into, all paid for elsewhere and worth keeping
----------------------------------------------------------------------
1. **An entry without an answer fails the run.** `SKIP` is a pattern that no longer
   occurs exactly once, a test nobody has, or a tree so broken that pytest never got
   to the test. None of them is a proof, and a line in a green log is read by nobody:
   one entry said SKIP in every weekly run for months (found 2026-12-23).
2. **The working tree is never touched.** Each worker has a copy of it, so a run that
   is killed leaves no mutant behind (it did, 2026-11-11), entries can run side by
   side, and uncommitted work is what gets tested.
3. **Aim at ONE test.** Naming two tests with `or` and seeing red proves only that
   one of them fell. The entry that names the other would then report "not caught"
   in a full run and look like a hole in the product.
4. **The canary.** One entry is deliberately broken syntax and MUST come back as
   BROKEN. Without it, a runner whose subprocess call is misconfigured reports
   "everything caught" and the whole run is a lie.
5. **Any OTHER entry that comes back BROKEN fails the run.** A mutation that does
   not compile reddens every test, whatever it guards, so it proves nothing.
6. **Stale bytecode.** Python trusts a `.pyc` whose source has the same size and the
   same second of change, and here a file changes twice within one. So the copies are
   compiled once with the source's HASH inside, and nothing writes bytecode later.

Usage
-----
    python tools/mutate.py                     # every entry, plus the canary
    python tools/mutate.py gui                 # entries whose label contains "gui"
    python tools/mutate.py --changed origin/master
                                               # only entries whose FILE changed
                                               # against that ref - what a pull
                                               # request runs
    python tools/mutate.py --jobs 2            # how many at once (4 at most unless
                                               # said here, fewer on a small machine)

A filter that matches no label, a second word or an unknown option is a usage
error (exit 2) and runs nothing: it is not a result, green or red.

`--changed` compares with `git diff --name-only <ref>...HEAD`, the three-dot form, so
a change on the base branch does not drag unrelated entries in. With no entry
matching, it says so and exits 0 - a pull request that touches nothing guarded is not
a failure.
"""
import contextlib
import functools
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import warnings
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from test_mutation_registry import CANARY, MUTATIONS  # type: ignore[import-not-found]  # noqa: E402

MOST_JOBS = 4
# A test needs seconds. A mutant that never ends (a loop whose way out was the mutated
# line) would otherwise hold its worker until the CI job's own limit.
TEST_LIMIT_S = 300


@functools.lru_cache(maxsize=None)
def tests_by_name():
    """``{test function: files of tests/ that define it}``: pytest is given the one file
    a test is in, because collecting all of them took longer than most of the tests."""
    found = {}
    folder = os.path.join(ROOT, "tests")
    for name in sorted(os.listdir(folder)):
        if name.startswith("test_") and name.endswith(".py"):
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                for test in re.findall(r"^[ ]*(?:async )?def (test_\w+)", handle.read(), re.M):
                    found.setdefault(test, set()).add("tests/" + name)
    return found


def run_test(test_name, root):
    """``(did the named test FAIL, why there is no answer)``, run in the copy at ``root``.

    Read from pytest's exit code alone: 0 passed, 1 failed, and only those two are
    answers. 5 is "nothing collected", 2 to 4 are a tree that did not run. The output is
    not looked at: a traceback may quote any word one would search for.
    """
    files = sorted(set().union(*(where for name, where in tests_by_name().items() if test_name in name)))
    if not files:
        return None, "no test matched %r" % test_name
    try:
        code = subprocess.run(
            [sys.executable, "-m", "pytest", *files, "-k", test_name, "-q", "-x",
             "-p", "no:randomly", "-p", "no:cacheprovider"],
            cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=TEST_LIMIT_S).returncode
    except subprocess.TimeoutExpired:
        return None, "%s did not end within %d s" % (test_name, TEST_LIMIT_S)
    if code == 5:
        return None, "no test matched %r" % test_name
    if code not in (0, 1):
        return None, "%s never ran: pytest ended with %d" % (test_name, code)
    return code == 1, ""


def apply_one(entry, root):
    """``(state, detail)`` of one entry, applied to the copy at ``root`` and undone."""
    path = os.path.join(root, entry["file"])
    with open(path, "rb") as handle:
        original = handle.read()
    # Newlines are NORMALISED before matching, and put back before writing.
    #
    # 🔴 Without this, every entry aiming at one of the files that still carry CRLF
    # in this tree reported SKIP - and the registry test in `tests/` did not notice,
    # because it reads in TEXT mode, where universal newlines turn `\r\n` into `\n`
    # and the pattern matches. So the suite said the entry was healthy while the
    # runner quietly refused to run it, which is the exact shape of a guard that
    # proves nothing while looking fine. Found on `sortable_tree.py` (600 CRLF).
    crlf = b"\r\n" in original
    text = original.decode("utf-8").replace("\r\n", "\n")
    if text.count(entry["old"]) != 1:
        return "SKIP", "pattern occurs %d times, not 1" % text.count(entry["old"])
    mutated = text.replace(entry["old"], entry["new"], 1)
    if path.endswith(".py") and not _compiles(mutated, path):
        return "BROKEN", "the mutated tree does not compile"
    try:
        with open(path, "wb") as handle:
            handle.write((mutated.replace("\n", "\r\n") if crlf else mutated).encode("utf-8"))
        caught, why = run_test(entry["test"], root)
    finally:
        with open(path, "wb") as handle:   # bytes, so line endings survive
            handle.write(original)
    if caught is None:
        return "SKIP", why
    return ("caught" if caught else "SURVIVED"), entry["test"]


def _compiles(source, path):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(source, path, "exec")
    except (SyntaxError, ValueError):
        return False
    return True


def private_copy(folder):
    """The working tree as it stands now, in a repository of its own at ``folder``.

    A clone, because some tests ask git which files it tracks, with the files of the
    working tree on top, because uncommitted work is what a person wants to prove.
    """
    _git("clone", "-q", "--shared", "--no-checkout", ROOT, folder)
    for name in set(_git("ls-files", "-z", "-co", "--exclude-standard").split("\0")):
        source, target = os.path.join(ROOT, name), os.path.join(folder, name)
        if name and os.path.isfile(source):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(source, target)
            shutil.copymode(source, target)
    _git("-C", folder, "reset", "-q")
    subprocess.run([sys.executable, "-m", "compileall", "-q", "--invalidation-mode", "checked-hash",
                    "beantester", "tests", "tools"], cwd=folder, stdout=subprocess.DEVNULL, check=True)
    return folder


def _git(*arguments):
    done = subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        # Not a result: a runner that cannot ask git must not go on with half an answer.
        print("mutate: git %s failed: %s" % (" ".join(arguments[:3]), done.stderr.strip()[:200]),
              file=sys.stderr)
        raise SystemExit(2)
    return done.stdout


def changed_files(ref):
    """Repository-relative paths that differ from ``ref``, in the three-dot sense."""
    listed = _git("diff", "--name-only", "%s...HEAD" % ref)
    return {line.strip().replace("\\", "/") for line in listed.splitlines() if line.strip()}


def _option(argv, name):
    """The value after ``name``, taken out of ``argv``; None without the option."""
    if name not in argv:
        return None
    position = argv.index(name)
    if position + 1 == len(argv):
        print("mutate: %s needs a value" % name, file=sys.stderr)
        raise SystemExit(2)
    value = argv[position + 1]
    del argv[position:position + 2]
    return value


def main(argv):
    argv = list(argv[1:])
    if any(arg in ("-h", "--help") for arg in argv):
        print(__doc__[__doc__.index("Usage"):].rstrip())
        return 0
    ref = _option(argv, "--changed")
    jobs = _option(argv, "--jobs")
    if jobs is None:
        jobs = str(min(MOST_JOBS, os.cpu_count() or 1))
    if not re.fullmatch(r"[1-9][0-9]?", jobs):
        print("mutate: --jobs takes a number from 1 to 99, got %r" % jobs, file=sys.stderr)
        return 2
    # Anything else that is not ONE label filter is a mistake in the command, and
    # it used to be read as a filter: `--help` crashed on an empty run, and a
    # second word was dropped without a word, so the run looked narrower than asked.
    if len(argv) > 1 or any(arg.startswith("-") for arg in argv):
        print("mutate: expected at most one label filter, got %s" % argv, file=sys.stderr)
        return 2
    needle = argv[0] if argv else ""

    entries = [m for m in MUTATIONS if needle in m["label"]]
    if needle and not entries:
        # Not a result, before --changed can call it one: a typo in the filter would
        # otherwise print "nothing guarded was touched" and exit 0.
        print("mutate: no registry entry has %r in its label" % needle, file=sys.stderr)
        return 2
    if ref is not None:
        touched = changed_files(ref)
        entries = [m for m in entries if m["file"].replace("\\", "/") in touched]
        print("changed against %s: %d file(s), %d matching registry entr(ies)"
              % (ref, len(touched), len(entries)))
        if not entries:
            print("nothing guarded by the registry was touched")
            return 0
    elif not needle:
        entries = entries + [CANARY]
    # The canary only rides along on a FULL run. A filtered run (a label, or
    # --changed) has none, and demanding one there would make every pull request
    # fail for the shape of the run rather than for its result.
    return _verdict(_run(entries, int(jobs)), full=not needle and ref is None)


def _verdict(outcomes, full):
    """The run's exit code, said in words where it is not 0."""
    canary_ok = not full or any(entry is CANARY and state == "BROKEN" for entry, state in outcomes)
    if not canary_ok:
        print("CANARY DID NOT FIRE - this whole run proves nothing")
    of = {state: [entry["label"] for entry, was in outcomes if was == state and entry is not CANARY]
          for state in ("BROKEN", "SKIP", "SURVIVED")}
    for state, why in (("BROKEN", "their mutated code does not compile, so they prove nothing"),
                       ("SKIP", "their test never gave an answer, so they prove nothing"),
                       ("SURVIVED", "their test passes with the behaviour broken")):
        if of[state]:
            print("%s ENTRIES - %s: %s" % (state, why, "; ".join(of[state])))
    return 0 if canary_ok and not any(of.values()) else 1


def _run(entries, jobs):
    """Apply every entry, ``jobs`` at a time, and print them in order as they finish:
    ``[(entry, state), ...]``."""
    width = max(len(m["label"]) for m in entries)
    counts, outcomes = {}, []
    with contextlib.closing(_outcomes(entries, min(jobs, len(entries)))) as finished:
        for entry, (state, detail) in finished:
            counts[state] = counts.get(state, 0) + 1
            outcomes.append((entry, state))
            print("%-*s  %-9s %s" % (width, entry["label"], state, detail), flush=True)
    print("\n" + "  ".join("%s: %d" % kv for kv in sorted(counts.items())))
    return outcomes


def _outcomes(entries, jobs):
    with (tempfile.TemporaryDirectory(prefix="bnt-mutate-", ignore_cleanup_errors=True) as parent,
          ThreadPoolExecutor(jobs) as pool):
        copies = queue.SimpleQueue()
        for folder in pool.map(private_copy, [os.path.join(parent, str(n)) for n in range(jobs)]):
            copies.put(folder)

        def one(entry):
            folder = copies.get()
            try:
                return apply_one(entry, folder)
            finally:
                copies.put(folder)
        try:
            yield from zip(entries, pool.map(one, entries), strict=True)
        finally:
            pool.shutdown(cancel_futures=True)   # Ctrl+C does not wait for the whole registry


if __name__ == "__main__":
    sys.exit(main(sys.argv))
