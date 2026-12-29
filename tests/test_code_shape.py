"""Size ceilings for the package, as a RATCHET: the numbers may only go down.

Why a ceiling here, when nothing has actually gone wrong yet
-----------------------------------------------------------
Nobody reads this code line by line. There is no reviewer to notice that a function
reached three hundred lines over four sessions, each of which added twenty and each
of which was reasonable on its own. A ceiling is the only mechanism that notices,
and it costs nothing while nothing grows.

Why LOGIC lines and not lines
-----------------------------
Measured before choosing the metric (2026-08-02): of 17 770 lines in ``beantester/``,
only 9 776 are logic - **45% of this package is comments, docstrings and blank
lines**. That is deliberate and it is where the measurements and the reasons live. A
raw-line ceiling would therefore be a ceiling on EXPLAINING, pushing the next session
to delete the paragraph that says why a constant is 0.30 rather than to simplify the
function. So comments and docstrings are free; only executable lines count.

Where the numbers come from
---------------------------
They are today's maxima, not a textbook figure. Nothing has to be rewritten to make this
pass, which is the point - a ceiling picked out of the air either fails on day one or is
set so loose it never fires.

**Lowering these is ordinary work. Raising either is the owner's decision, not a way
to get unblocked** - a threshold bent to fit the code has stopped being a threshold.
When a function crosses it, the answer is to split the function.

What this does NOT check
------------------------
Whether a function does one thing (a tidy twenty-line function doing three things
passes exactly like a good one), whether its name is honest, or whether splitting it
scattered the logic across ten places - that last one has its own cost and no metric.
This guard buys one thing only: nothing grows past what a person can follow without
somebody deciding that it should.

Nesting depth USED to be on that list and was taken off it on 2026-08-21 - see
DEPTH_CEILING. Length, branch count and indent depth are three different questions,
and a function can be quiet in two of them while failing the third.
"""
import ast
import glob
import os
import re
import sys

import pytest

from fakes import ROOT, check

# THE TWO CEILINGS. Each IS today's measurement, and a test below enforces that: a
# ceiling standing above the truth grants headroom nobody decided to grant (FILE_CEILING
# once stood twelve lines above `gui/app.py` for a week). So the largest file and the
# longest function always have ZERO room, by construction: code goes in only when other
# code goes out. Down is routine, up is a decision. How the numbers moved, and what each
# move carved out, is in the git history of this file.
FUNCTION_CEILING = 91           # beantester/cliargs.py::build_arg_parser
FILE_CEILING = 734              # beantester/gui/app.py

# 🔴 THE SECOND KNOB. A ceiling on the worst single item sees one thing growing
# to a record and is blind to everything creeping upward together: five files at
# ninety percent of the limit pass it exactly as cleanly as five files at ten.
#
# So the count of items past a LINE below the ceiling is a ratchet of its own. It may
# fall, and raising it is the same act as raising a ceiling - a decision, not a way to
# get unblocked.
#
# 🔴 THE LINES STAND STILL (the owner's decision, 2026-12-22). A line may be lowered, which
# asks for a new count under it; raising one is a decision like the rest. Until then a
# line was 70% of the ceiling above it, so every cut of the largest file pulled it down
# onto files that had not grown: the counts went up four times for code getting smaller,
# and shortening the three largest files would have taken 5 files to 8 and 6 functions
# to 12. A guard that goes red when code shrinks teaches people to leave it long. The
# values are the 70% lines of the day they stopped.
FILE_LINE = 663
FUNCTION_LINE = 73
FILES_NEAR_CEILING = 4          # gui/app.py, engine.py, portmap.py, nettools/nat.py
FUNCTIONS_NEAR_CEILING = 4      # build_arg_parser, App.__init__, _start_locked,
#                                 toolbox/sockets.py __init__

# 🔴 THE THIRD AXIS, added 2026-08-21 - and this file used to say, in the paragraph
# above, that nesting depth was not measured. It is now, because nothing else can
# see it: ruff has no rule for it (SIM102 and SIM117 collapse joinable statements,
# they do not measure depth), the size ceiling is blind to it by construction, and
# `max-complexity` scores a flat chain of eight `elif` exactly like eight nested
# `if` while a reader does not.
#
# Today, over 942 functions: one reaches 5 and it earns it - `gui/icon.py::
# make_gear_icon` is a supersampling rasteriser, four loops over pixel and sub-pixel
# with the coverage test inside. Eleven sit at 4, 70 at 3, and 860 at 2 or less. So
# this ceiling buys nothing today and is bought for the same reason as the ones
# above it: it costs nothing while nothing grows.
#
# 🔴 These numbers are the SECOND measurement. The first put the band at 3
# functions, and it was wrong: `_nesting_depth` walked an `if` body without adding
# the level the body sits at, so anything nested inside an `if` measured one short.
# `test_the_depth_metric_still_counts_real_nesting` caught it - four nested blocks
# came back as three - which is the entire reason the three metric tests below were
# written before the constants were filled in rather than after.
#
# The line is 4 (DEPTH_BAND): one level lower the count would be dozens and say nothing.
DEPTH_CEILING = 5               # beantester/gui/icon.py::make_gear_icon
DEPTH_BAND = 4                  # stands still, see FILE_LINE
DEPTHS_NEAR_CEILING = 3         # make_gear_icon at 5, two more at 4


def _logic_lines(source):
    """Line numbers that carry executable code: no blanks, comments or docstrings.

    Docstrings are found through the AST rather than by matching quotes, so a string
    that merely LOOKS like one (a multi-line literal assigned to a name) still counts
    as logic - which is right, because it is.
    """
    tree = ast.parse(source)
    lines = source.splitlines()
    doc = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            doc.update(range(node.lineno, (node.end_lineno or node.lineno) + 1))
    live = set()
    for number in range(1, len(lines) + 1):
        text = lines[number - 1].strip()
        if text and not text.startswith("#") and number not in doc:
            live.add(number)
    return tree, live


def _nesting_depth(node):
    """How deep the deepest block inside one function is INDENTED ON SCREEN.

    Two corrections, and both were paid for: the first draft of this metric put
    ``legal.py::component_rows`` at depth 7 when the function is two levels deep to
    a reader. A ceiling standing on a wrong metric is worse than no ceiling, because
    it looks guarded.

    * **An ``elif`` chain is ONE level.** In the AST each ``elif`` is an ``If``
      nested in the ``orelse`` of the one before it, so a flat six-branch chain
      measures six deep unless the whole chain is walked at a single depth.
    * **An ``except`` handler is not a level of its own.** The AST makes it a child
      of the ``Try``; on screen the two bodies sit at the same indent.

    A nested function is skipped and measured on its own, like everywhere else here.
    """
    blocks = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith,
              ast.Try, ast.Match, ast.match_case)

    def step(child, depth):
        """A child that opens a block sits one level in; anything else does not."""
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return depth                             # measured on its own, not here
        return walk(child, depth + (1 if isinstance(child, blocks) else 0))

    def walk(current, depth):
        deepest = depth
        if isinstance(current, ast.If):
            chain = current
            while True:
                for child in chain.body:
                    deepest = max(deepest, step(child, depth))
                if len(chain.orelse) == 1 and isinstance(chain.orelse[0], ast.If):
                    chain = chain.orelse[0]          # elif: same indent, keep going
                    continue
                for child in chain.orelse:           # a real else, same indent again
                    deepest = max(deepest, step(child, depth))
                return deepest
        for child in ast.iter_child_nodes(current):
            deepest = max(deepest, step(child, depth))
        return deepest

    return walk(node, 0)


def _tree_files(tree):
    """Every ``.py`` under one top-level tree, ``__pycache__`` excluded.

    One walk for both trees rather than two copies of it: the second copy arrived
    with the suite axes on 2026-09-06 and immediately made the registry entry that
    empties this list ambiguous - its anchor line existed twice, so the mutation
    reported "occurs 2 times, not 1" instead of running. A shared helper keeps that
    anchor unique, and the mutation now proves BOTH walks read something.
    """
    out = []
    for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, tree)):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        out += [os.path.join(dirpath, n) for n in filenames if n.endswith(".py")]
    return out


def _package_files():
    return _tree_files("beantester")


def _sizes():
    """Every file and every function with its logic-line count, biggest first."""
    files, functions = [], []
    paths = _package_files()
    for path in paths:
        tree, live = _logic_lines(open(path, encoding="utf-8").read())
        rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
        files.append((len(live), rel))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            span = sum(1 for n in live if node.lineno <= n <= (node.end_lineno or 0))
            functions.append((span, f"{rel}::{node.name}"))
    files.sort(reverse=True)
    functions.sort(reverse=True)
    return files, functions, len(paths)


def _depths():
    """Every function in the package with its indent depth, deepest first."""
    out = []
    for path in _package_files():
        rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
        tree = ast.parse(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.append((_nesting_depth(node), f"{rel}::{node.name}"))
    out.sort(reverse=True)
    return out


def _measure():
    """(worst function, worst file) as (name, count) pairs, plus how many files."""
    files, functions, seen = _sizes()
    worst_file = (files[0][1], files[0][0]) if files else ("", 0)
    worst_function = (functions[0][1], functions[0][0]) if functions else ("", 0)
    return worst_function, worst_file, seen


def test_no_function_or_file_has_grown_past_the_ratchet():
    """Nothing in the package is longer than the longest thing was on 2026-08-02.

    Crossing this is not a licence to raise the number. A function over the ceiling
    gets split - which is exactly what happened to the one case another project hit
    on the day it introduced the same guard.
    """
    worst_function, worst_file, seen = _measure()

    # The canary from test_repo_conventions, applied here: a walk that finds nothing
    # satisfies both ceilings perfectly and looks like a guard that works.
    check("the shape scan actually read the package "
          "(an empty scan passes every ceiling ever set)", seen >= 30, f"({seen} files)")

    check(f"no function exceeds {FUNCTION_CEILING} logic lines "
          f"(split it - do not raise the ceiling)",
          worst_function[1] <= FUNCTION_CEILING,
          f"(worst: {worst_function[0]} at {worst_function[1]}, "
          f"{FUNCTION_CEILING - worst_function[1]} lines of headroom left)")
    check(f"no module exceeds {FILE_CEILING} logic lines",
          worst_file[1] <= FILE_CEILING,
          f"(worst: {worst_file[0]} at {worst_file[1]}, "
          f"{FILE_CEILING - worst_file[1]} lines of headroom left)")


def test_no_function_nests_deeper_than_the_ratchet():
    """The third axis - see DEPTH_CEILING for what it buys and what it costs.

    A function can be short, have few branches and still be unreadable because
    every one of them is inside the last. Neither ceiling above sees that.
    """
    depths = _depths()
    check("the depth scan actually read the package "
          "(an empty scan satisfies every ceiling ever set)",
          len(depths) >= 300, f"({len(depths)} functions)")

    deepest = depths[0]
    check(f"no function nests deeper than {DEPTH_CEILING} "
          f"(pull a block out into its own function - do not raise the ceiling)",
          deepest[0] <= DEPTH_CEILING, f"(deepest: {deepest[1]} at {deepest[0]})")

    crowded = [f"{name} ({d})" for d, name in depths if d >= DEPTH_BAND]
    check(f"at most {DEPTHS_NEAR_CEILING} function(s) nested {DEPTH_BAND} deep or "
          f"more - flatten one before adding another",
          len(crowded) <= DEPTHS_NEAR_CEILING, f"({crowded})")


def test_the_depth_ceiling_and_its_count_are_not_set_so_loosely_they_never_fire():
    """Both numbers are today's measurement, exactly - the rule the file lives by.

    Frozen one above the truth, either would grant headroom nobody decided to grant
    and the next arrival would slip in silently.
    """
    depths = _depths()
    check("the depth ceiling IS the deepest function, not a number above it",
          depths[0][0] == DEPTH_CEILING,
          f"({depths[0][1]} is {depths[0][0]}, ceiling is {DEPTH_CEILING} - "
          f"move the ceiling to {depths[0][0]})")
    actual = sum(1 for d, _ in depths if d >= DEPTH_BAND)
    check("the depth crowd count is today's measurement, not a looser number",
          actual == DEPTHS_NEAR_CEILING,
          f"(measured {actual}, frozen at {DEPTHS_NEAR_CEILING} - lower it)")


# The three tests below measure the METRIC, not the code, and they are not
# decoration: the first draft of `_nesting_depth` reported a flat six-branch `elif`
# chain as six levels deep and put `legal.py::component_rows` at 7 when a reader
# sees 2. A ceiling standing on a metric that lies is worse than no ceiling,
# because the suite is green and somebody believes it.
def test_an_elif_chain_is_one_level_not_one_per_branch():
    source = ("def f(x):\n"
              "    if x == 1:\n"
              "        return 'a'\n"
              "    elif x == 2:\n"
              "        return 'b'\n"
              "    elif x == 3:\n"
              "        return 'c'\n"
              "    else:\n"
              "        return 'd'\n")
    node = ast.parse(source).body[0]
    check("a four-branch if/elif/else measures one level deep",
          _nesting_depth(node) == 1, f"(measured {_nesting_depth(node)})")


def test_an_except_handler_is_not_a_level_of_its_own():
    """``try`` and ``except`` bodies share an indent, whatever the AST shape says."""
    plain = ast.parse("def f():\n"
                      "    try:\n"
                      "        g()\n"
                      "    except OSError:\n"
                      "        h()\n").body[0]
    check("try/except is one level, not two",
          _nesting_depth(plain) == 1, f"(measured {_nesting_depth(plain)})")

    nested = ast.parse("def f():\n"
                       "    try:\n"
                       "        g()\n"
                       "    except OSError:\n"
                       "        for item in items:\n"
                       "            h(item)\n").body[0]
    check("a loop inside the handler is the second level, not the third",
          _nesting_depth(nested) == 2, f"(measured {_nesting_depth(nested)})")


def test_the_depth_metric_still_counts_real_nesting():
    """The other half, and the one that keeps the two above honest.

    "An elif chain is flat" is satisfied perfectly by a metric that returns zero for
    everything - and a ceiling standing on a metric stuck at zero passes for ever
    while the code nests deeper underneath it.
    """
    flat = ast.parse("def f():\n    a = 1\n    b = 2\n").body[0]
    check("a function with no blocks is zero deep",
          _nesting_depth(flat) == 0, f"(measured {_nesting_depth(flat)})")

    deep = ast.parse("def f():\n"
                     "    for a in x:\n"
                     "        for b in a:\n"
                     "            if b:\n"
                     "                with open(b) as fh:\n"
                     "                    fh.read()\n").body[0]
    check("four genuinely nested blocks measure four",
          _nesting_depth(deep) == 4, f"(measured {_nesting_depth(deep)})")

    sibling = ast.parse("def f():\n"
                        "    for a in x:\n"
                        "        pass\n"
                        "    for b in y:\n"
                        "        pass\n").body[0]
    check("two loops side by side are one level, not two",
          _nesting_depth(sibling) == 1, f"(measured {_nesting_depth(sibling)})")


def _choices_in_choices(source):
    """The lines with ``a if b else c`` inside another one."""
    return sorted({inner.lineno for outer in ast.walk(ast.parse(source)) if isinstance(outer, ast.IfExp)
                   for inner in ast.walk(outer) if inner is not outer and isinstance(inner, ast.IfExp)})


def test_the_new_window_has_no_choice_inside_a_choice():
    """SonarCloud counts each one as an issue of the PR (S3358), which was heard only after the push: a round
    of the review for a name that was missing. Only ``window/``: the rest has old ones."""
    assert _choices_in_choices("a = 1 if b else 2 if c else 3") == [1], "the check sees nothing"
    assert _choices_in_choices("a = (1 if b else 2) + (3 if c else 4)") == []
    found = []
    for path in glob.glob(os.path.join(ROOT, "beantester", "window", "**", "*.py"), recursive=True):
        with open(path, encoding="utf-8") as file:
            found += [f"{os.path.relpath(path, ROOT)}:{line}" for line in _choices_in_choices(file.read())]
    assert found == [], "give the inner choice a name on a line of its own"


def test_the_ratchet_measures_logic_and_not_explanation():
    """Comments and docstrings must stay free, or the ceiling punishes the thing
    this project is built on.

    Without this, the cheapest way to get back under the limit would be to delete
    the paragraph explaining why a constant is what it is - the exact opposite of
    what convention 5 asks for. Checked directly rather than assumed: a body padded
    with ninety lines of comment measures the same as the body alone.
    """
    bare = "def f():\n" + "    x = 1\n" * 5
    padded = "def f():\n" + '    """Doc."""\n' + "    # note\n" * 90 + "    x = 1\n" * 5
    _, live_bare = _logic_lines(bare)
    _, live_padded = _logic_lines(padded)
    check("ninety lines of comment and a docstring do not count as logic",
          len(live_padded) == len(live_bare),
          f"(bare {len(live_bare)}, padded {len(live_padded)})")


def test_the_metric_still_counts_code(tmp_path):
    """The other half of the test above, and it is not decoration.

    "Comments do not move the number" is satisfied perfectly by a metric that
    counts NOTHING - and a ceiling standing on a metric stuck at zero passes for
    ever while the code grows underneath it. The rule the neighbouring rule set
    states is symmetric on purpose: add N lines of comment and N lines of code to
    the same function, and only the second may move the measure.
    """
    bare = "def f():\n" + "    x = 1\n" * 5
    with_code = "def f():\n" + "    x = 1\n" * 5 + "    y = 2\n" * 7
    _, live_bare = _logic_lines(bare)
    _, live_code = _logic_lines(with_code)
    check("seven more lines of code move the measure by exactly seven",
          len(live_code) - len(live_bare) == 7,
          f"(bare {len(live_bare)}, with code {len(live_code)})")


def _crowd(rows, line):
    """The items at or past ``line``, as text for a message."""
    return [f"{name} ({size})" for size, name in rows if size >= line]


def _check_crowd(what, rows, line, allowed):
    """No more items past the line than ``allowed`` - and no fewer, or it is loose.

    The count must be EXACT: frozen one above the truth it would let the next arrival in
    silently, which is the failure it exists to prevent, wearing its own badge.
    """
    crowd = _crowd(rows, line)
    check(f"at most {allowed} {what} at {line} or more - split one before adding another",
          len(crowd) <= allowed, f"({crowd})")
    check(f"the count of {what} near the ceiling is today's measurement, not a looser one",
          len(crowd) == allowed, f"(measured {len(crowd)}, frozen at {allowed} - lower it)")


def test_nothing_else_is_creeping_up_on_the_ceilings():
    """THE SECOND KNOB - see FILE_LINE for why one is not enough.

    A ceiling on the worst item watches one thing. It cannot see the shape this
    project actually drifts into: several files climbing together, none of them a
    record, all of them past the point where a person can follow them.
    """
    files, functions, seen = _sizes()
    check("the shape scan actually read the package", seen >= 30, f"({seen} files)")
    _check_crowd("modules", files, FILE_LINE, FILES_NEAR_CEILING)
    _check_crowd("functions", functions, FUNCTION_LINE, FUNCTIONS_NEAR_CEILING)


@pytest.mark.parametrize("allowed", [1, 3])
def test_the_crowd_check_goes_red_both_ways(allowed):
    """The canary: two items past the line pass neither a count of one nor of three."""
    rows = [(90, "leader"), (70, "just there"), (69, "one short")]
    check("an item exactly on the line counts, one short of it does not",
          _crowd(rows, 70) == ["leader (90)", "just there (70)"])
    _check_crowd("things", rows, 70, 2)
    with pytest.raises(AssertionError):
        _check_crowd("things", rows, 70, allowed)


def test_every_line_sits_under_its_ceiling():
    """A line at or above its ceiling counts at most the leader and watches nobody else.

    Shrinking the leader is what brings it there, and then it is the LINE's turn.
    """
    for name, line, ceiling in (
            ("FILE_LINE", FILE_LINE, FILE_CEILING),
            ("FUNCTION_LINE", FUNCTION_LINE, FUNCTION_CEILING),
            ("COMPLEX_LINE", COMPLEX_LINE, _max_complexity()),
            ("CLASS_METHOD_LINE", CLASS_METHOD_LINE, CLASS_METHOD_CEILING),
            ("CLASS_ATTR_LINE", CLASS_ATTR_LINE, CLASS_ATTR_CEILING),
            ("DEPTH_BAND", DEPTH_BAND, DEPTH_CEILING),
            ("TEST_FUNCTION_LINE", TEST_FUNCTION_LINE, TEST_FUNCTION_CEILING),
            ("TEST_DEPTH_BAND", TEST_DEPTH_BAND, TEST_DEPTH_CEILING)):
        check(f"{name} ({line}) is under the ceiling it watches ({ceiling})", line < ceiling,
              "(lower the line, and measure the count again)")


def test_the_ceilings_are_not_set_so_loosely_that_they_never_fire():
    """The same rule as above, applied one level up: to the CEILINGS themselves.

    "Down is routine, up is a decision" only holds if down actually happens. A
    ceiling left above the truth grants headroom nobody decided to grant, and the
    next arrival slips in under it silently - so the number has to BE the
    measurement, not merely be above it.

    Measured, not hypothetical: `FILE_CEILING` stayed at 1299 after `gui/crash.py`
    was carved out of `app.py` and left it at 1287. Twelve lines of allowance sat
    there for a week, and nothing was watching that gap - the crowd counts guard
    the population of the top band, not the height of the band. This test is the
    missing half.

    Shrinking something therefore comes with a two-line chore: bring the ceiling
    down with it. That is the routine door, and it is meant to be routine.
    """
    files, functions, _ = _sizes()
    biggest_file = max(files)
    biggest_function = max(functions)
    check("the file ceiling IS the largest module, not a number above it",
          biggest_file[0] == FILE_CEILING,
          f"({biggest_file[1]} is {biggest_file[0]}, ceiling is {FILE_CEILING} - "
          f"move the ceiling to {biggest_file[0]})")
    check("the function ceiling IS the largest function, not a number above it",
          biggest_function[0] == FUNCTION_CEILING,
          f"({biggest_function[1]} is {biggest_function[0]}, ceiling is "
          f"{FUNCTION_CEILING} - move the ceiling to {biggest_function[0]})")


# 🔴 THE SECOND KNOB, on the complexity axis - the counterpart of
# FILES_NEAR_CEILING and FUNCTIONS_NEAR_CEILING, and it was missing until
# 2026-08-21. `max-complexity` watches ONE function: the most branching one in the
# tree. It is blind to the shape the size ratchet already grew a knob for - the
# runners-up climbing together, none of them a record.
#
# Measured over the WHOLE tree, like the ceiling above it and unlike the size counts,
# which walk the package only.
COMPLEX_LINE = 18               # stands still, see FILE_LINE
COMPLEX_NEAR_CEILING = 2        # test_layering._module_level, the live map chaos test


# Ruff is not in requirements-dev.txt: it lives in requirements-lint.txt, which a
# contributor may not have installed. The two checks below skip themselves rather
# than fail in that case - the same choice the admin-only tests make, and for the
# same reason: a red that means "you did not install a tool" teaches people to
# ignore red.
def _ruff_findings(rule, setting, limit):
    """The findings ``rule`` raises with ``setting`` at ``limit``, one line each.

    None when ruff is not installed here, so every caller skips rather than fails.
    """
    import subprocess
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "ruff", "check", "--select", rule,
             "--config", f"{setting} = {limit}",
             "--output-format", "concise", "--no-cache", "."],
            cwd=ROOT, capture_output=True, text=True)
    except OSError:
        return None
    if "No module named" in proc.stderr or proc.returncode not in (0, 1):
        return None
    return [ln for ln in proc.stdout.splitlines() if rule in ln]


def _complex_functions(limit):
    """(complexity, "file:line `name`") of every function above ``limit``, or None."""
    found = _ruff_findings("C901", "lint.mccabe.max-complexity", limit)
    if found is None:
        return None
    rows = []
    for line in found:
        where, told = line.split(" C901 ")
        name, score = re.fullmatch(r"(`\w+`) is too complex \((\d+) > \d+\)", told).groups()
        rows.append((int(score), f"{where} {name}"))
    return sorted(rows, reverse=True)


def _max_complexity():
    import tomllib
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as handle:
        return tomllib.load(handle)["tool"]["ruff"]["lint"]["mccabe"]["max-complexity"]


def test_the_complexity_ceiling_is_the_measurement_not_a_number_above_it():
    """The same rule the file and function ceilings live by, on the third axis.

    A ceiling parked above the truth grants headroom nobody decided to grant, and
    the next arrival slips in under it in silence. So `max-complexity` has to BE
    the most branching function in the tree: nothing may exceed it, and lowering
    it by one must produce a finding.

    Complexity is not length. The size ratchet already watches how long a function
    is, and the two do not move together - a hundred lines of straight-line setup
    is readable, forty lines with eight nested branches is not.
    """
    ceiling = _max_complexity()
    rows = _complex_functions(ceiling - 1)
    if rows is None:
        pytest.skip("ruff is not installed here, so this guard measured nothing")
    check(f"something in the tree has {ceiling} ways through it, or the ceiling is headroom",
          rows, "(lower max-complexity to the real maximum)")
    check(f"nothing in the tree is more complex than {ceiling}", rows[0][0] == ceiling,
          f"({[row for row in rows if row[0] > ceiling]})")


def test_nothing_else_is_creeping_up_on_the_complexity_ceiling():
    """The crowd count, one axis over - see COMPLEX_NEAR_CEILING for why."""
    rows = _complex_functions(COMPLEX_LINE - 1)
    if rows is None:
        pytest.skip("ruff is not installed here, so this guard measured nothing")
    _check_crowd("functions by ways through them", rows, COMPLEX_LINE, COMPLEX_NEAR_CEILING)


def test_the_argument_ceiling_is_the_measurement_not_a_number_above_it():
    """`max-args` on the third axis: how many things a caller must line up.

    Complexity and length are both blind to it - a fifteen-argument constructor
    can be four lines of straight-line assignment and pass them both. The rule at
    ruff's own default of 5 would be red on 25 signatures on day one, so it is
    pinned to the widest one instead and ratchets down from there.
    """
    import tomllib
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as handle:
        ceiling = tomllib.load(handle)["tool"]["ruff"]["lint"]["pylint"]["max-args"]

    over = _ruff_findings("PLR0913", "lint.pylint.max-args", ceiling)
    if over is None:
        pytest.skip("ruff is not installed here, so this guard measured nothing")
    check(f"no signature takes more than {ceiling} arguments "
          f"(split the call - do not raise the ceiling)",
          not over, f"({over})")

    below = _ruff_findings("PLR0913", "lint.pylint.max-args", ceiling - 1)
    check(f"the ceiling {ceiling} IS a real measurement, not headroom",
          below,
          f"(nothing reaches {ceiling} - lower max-args to the real maximum)")


# 🔴 The rule list is a RATCHET, and it is recorded in two places for the reason
# every other double record here exists: nothing stopped a future change from
# deleting a family out of `select` to make a red build green, and a check that
# has vanished cannot fail to announce itself.
#
# `BLOCKING` is the subset the pull request actually stands on. It is written down
# separately because `--select` on the ci.yml command line REPLACES the list in
# pyproject.toml - so a rule can be configured, visible to anyone running plain
# `ruff check`, and yet absent from the only run that can block a merge. That is
# not hypothetical: it is the exact mistake this test was written to make
# impossible, on the day PLR0913 was added.
SELECTED_RULES = {"F", "B", "S", "ASYNC", "C90", "PLR0913"}
BLOCKING_RULES = {"F", "B", "C90", "PLR0913"}


def test_the_selected_rules_only_ever_grow():
    """Growing the list is free (add it in both places); shrinking it reddens."""
    import tomllib
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as handle:
        selected = set(tomllib.load(handle)["tool"]["ruff"]["lint"]["select"])

    lost = sorted(SELECTED_RULES - selected)
    check("no rule family has quietly left the ruff configuration", not lost,
          f"({lost} - dropping one is a decision, so change SELECTED_RULES too)")
    gained = sorted(selected - SELECTED_RULES)
    check("a newly selected rule is recorded here as well", not gained,
          f"({gained} - add it to SELECTED_RULES, that is what makes it stick)")


def test_every_blocking_rule_is_named_in_the_workflow_that_blocks():
    """The configured list and the list CI runs are two different things.

    ci.yml runs ruff twice: once blocking, once reporting with --exit-zero. Between
    them they must account for every selected rule - a rule in neither is a gate
    nobody runs, and a blocking rule missing from the first command is a gate that
    exists only on a developer machine.
    """
    import re
    path = os.path.join(ROOT, ".github", "workflows", "ci.yml")
    with open(path, encoding="utf-8") as handle:
        workflow = handle.read()
    runs = re.findall(r"ruff check --select ([A-Z0-9,]+)", workflow)
    check("ci.yml still runs ruff twice (one blocking, one report)",
          len(runs) == 2, f"(found {len(runs)} ruff invocations)")
    if len(runs) != 2:
        return
    blocking, reporting = (set(r.split(",")) for r in runs)
    check("the blocking run names exactly the rules that must block",
          blocking == BLOCKING_RULES,
          f"(workflow blocks on {sorted(blocking)}, expected {sorted(BLOCKING_RULES)})")
    check("every selected rule is either blocking or reported, none is unrun",
          blocking | reporting == SELECTED_RULES,
          f"(workflow runs {sorted(blocking | reporting)}, "
          f"configured {sorted(SELECTED_RULES)})")


# The modules mypy is strict about, recorded here so the list in pyproject.toml
# cannot quietly shrink. Add to BOTH when a module gains annotations; this one is
# the ratchet, and like every ratchet here it may rise and may not fall.
STRICTLY_TYPED = {
    "beantester.utils",
    "beantester.gui.rates",
    "beantester.gui.scope",
    # 2026-09-06. The list had not grown once since the day it was written, and a
    # ratchet that never moves is a decision to stay where it is that nobody
    # actually made. These three are the next cheapest leaves: no tkinter, narrow
    # public APIs, and two of them sit at the bottom of the layering, where a
    # wrong type travels furthest.
    "beantester.damage",
    "beantester.jsonfile",
    "beantester.filters",
}


def test_the_strictly_typed_modules_only_ever_grow():
    """Gradual typing without a ratchet is a plan, not a property.

    `disallow_untyped_defs` is on for three modules. Nothing stops the next
    change from dropping one out of `pyproject.toml` to make a red build green -
    and nothing would ever say so, because the check that vanished cannot fail.

    So the list is recorded twice: in the configuration, and here. Growing it is
    free (add to both), shrinking it reddens. That is the same shape as
    FILE_CEILING, one axis over.
    """
    import tomllib
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as handle:
        config = tomllib.load(handle)
    strict = set()
    for override in config["tool"]["mypy"].get("overrides", []):
        if override.get("disallow_untyped_defs"):
            module = override.get("module")
            strict |= set(module if isinstance(module, list) else [module])

    lost = sorted(STRICTLY_TYPED - strict)
    check("no module has quietly lost its strict typing", not lost,
          f"({lost} - dropping one is a decision, so change STRICTLY_TYPED too)")
    gained = sorted(strict - STRICTLY_TYPED)
    check("a newly strict module is recorded here as well", not gained,
          f"({gained} - add it to STRICTLY_TYPED, that is what makes it stick)")


# 🔴 THE FOURTH AXIS, added 2026-09-06: the CLASS. The three axes above measure
# files, functions and branches, and a class is none of them - which is not a
# gap in principle but a measured hole in practice. `gui/logview.py` was carved
# out of `app.py` in September and took ninety lines of FILE off the number that
# is watched; `App` came out of it with the same 96 methods it went in with. The
# same is true of `gui/crash.py` and `gui/csv_export.py` before it. Three carves,
# a file ratchet that moved every time, and the object a reader actually has to
# hold in their head did not shrink once.
#
# What this buys that FILE_CEILING cannot: a class is the unit of state. Ninety-six
# methods over eighty attributes is eighty things any of the ninety-six may have
# changed, and splitting the FILE it lives in does not divide that by anything.
#
# Today's measurement. Same rule as every ratchet in this file: down is routine, up is the owner's decision, and the numbers must
# BE the measurement rather than sit above it (two tests below enforce that, the
# same pair that guards the ceilings).
CLASS_METHOD_CEILING = 75       # engine.py::BeanEngine
CLASS_ATTR_CEILING = 74         # core.py::BeanCore
# The crowd counts, past lines that stand still (see FILE_LINE). `BeanCore` is the
# interesting one: a file no size ratchet has had a reason to look at, whose attributes
# are what a decision core with twelve pipeline steps accumulates.
CLASS_METHOD_LINE = 59
CLASS_ATTR_LINE = 54
CLASSES_NEAR_METHOD_CEILING = 2     # App, BeanEngine
CLASSES_NEAR_ATTR_CEILING = 2       # App, BeanCore


def _classes():
    """Every class in the package as (methods, attributes, name), biggest first.

    METHODS are the class body's own defs - a nested helper inside one of them is
    that method's business, not another entry in this class's surface. ATTRIBUTES
    are the distinct `self.x = ...` targets anywhere inside the class, which is
    the honest count of its state: `__init__` is where most of them are bound, but
    an attribute grown in a later method is exactly the kind this axis exists to
    notice.
    """
    methods, attributes = [], []
    for path in _package_files():
        rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
        tree = ast.parse(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            own = [m for m in node.body
                   if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
            state = {sub.attr for sub in ast.walk(node)
                     if isinstance(sub, ast.Attribute)
                     and isinstance(sub.value, ast.Name) and sub.value.id == "self"
                     and isinstance(sub.ctx, ast.Store)}
            methods.append((len(own), f"{rel}::{node.name}"))
            attributes.append((len(state), f"{rel}::{node.name}"))
    methods.sort(reverse=True)
    attributes.sort(reverse=True)
    return methods, attributes


def test_no_class_has_grown_past_the_ratchet():
    """The axis a file split cannot answer - see CLASS_METHOD_CEILING."""
    methods, attributes = _classes()
    check("the class scan actually read the package (an empty scan passes)",
          len(methods) >= 30, f"({len(methods)} classes)")

    worst_methods = methods[0]
    check(f"no class has more than {CLASS_METHOD_CEILING} methods",
          worst_methods[0] <= CLASS_METHOD_CEILING,
          f"({worst_methods[1]} has {worst_methods[0]} - move behaviour out, "
          f"do not raise the number)")
    worst_attributes = attributes[0]
    check(f"no class holds more than {CLASS_ATTR_CEILING} attributes",
          worst_attributes[0] <= CLASS_ATTR_CEILING,
          f"({worst_attributes[1]} holds {worst_attributes[0]} - move state out, "
          f"do not raise the number)")


def test_no_second_class_is_creeping_up_on_the_class_ceilings():
    """The crowd knob for this axis, for the reason written above FILE_LINE.

    A ceiling watches the worst class. It cannot see two classes climbing
    together, which is the shape this package actually drifts into: `App` and
    `BeanEngine` have been the top two on both counts for every release measured.
    """
    methods, attributes = _classes()
    _check_crowd("classes by methods", methods, CLASS_METHOD_LINE, CLASSES_NEAR_METHOD_CEILING)
    _check_crowd("classes by attributes", attributes, CLASS_ATTR_LINE, CLASSES_NEAR_ATTR_CEILING)


def test_the_class_numbers_are_the_measurement_not_a_number_above_them():
    """Both ceilings, pinned - the rule that made this axis worth adding at all.

    A ceiling standing above the truth grants headroom nobody decided to grant,
    and the next arrival slips in under it in silence. That is not hypothetical
    here: `FILE_CEILING` sat twelve lines above `gui/app.py` for a week after
    `gui/crash.py` was carved out, and was found only because somebody printed the
    numbers. This is the same test, one axis over, written at the same time as the
    axis so the gap never opens.
    """
    methods, attributes = _classes()
    check("the method ceiling IS the largest class, not a number above it",
          methods[0][0] == CLASS_METHOD_CEILING,
          f"({methods[0][1]} has {methods[0][0]}, ceiling is "
          f"{CLASS_METHOD_CEILING} - move the ceiling to {methods[0][0]})")
    check("the attribute ceiling IS the widest class, not a number above it",
          attributes[0][0] == CLASS_ATTR_CEILING,
          f"({attributes[0][1]} holds {attributes[0][0]}, ceiling is "
          f"{CLASS_ATTR_CEILING} - move the ceiling to {attributes[0][0]})")


# The window's back door. An underscore says "only App touches this", and these names are used
# from other modules all the same, so nobody can change one by reading `gui/app.py` alone. The
# list is today's measurement (2026-12-22) and only gets shorter: a name leaves it when it moves
# to the module that uses it, or gets a public name because it IS part of the window's surface.
APP_BACK_DOOR = frozenset({
    "_filter_cli_key", "_filter_key", "_form_changed", "_is_admin", "_is_dirty", "_lang",
    "_log_lines", "_page_id", "_profile_key", "_raw_settings", "_refresh_dirty", "_scenario",
    "_scenario_name", "_settings_for_form", "_settings_from_widgets", "_settings_to_widgets",
    "_shown_engine_warning", "_shown_target_warning", "_summary_text", "_switch_language",
    "_sync_profile_widgets", "_sync_running_ui", "_update_scenario_label", "_visible",
})


def _private_names_of_app(sources):
    """{private name: the files that use it on ``app``}, for {file: source text}.

    ``app`` is a parameter or an attribute (``self.app``, ``page.app``); a name given as text
    (``getattr(app, "_x")``) reaches in just the same.
    """
    def is_app(node):
        return (isinstance(node, ast.Name) and node.id == "app"
                or isinstance(node, ast.Attribute) and node.attr == "app")

    found = {}
    for name, source in sources.items():
        for node in ast.walk(ast.parse(source)):
            used = None
            if isinstance(node, ast.Attribute) and is_app(node.value):
                used = node.attr
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in ("getattr", "setattr", "hasattr", "delattr")
                    and len(node.args) > 1 and is_app(node.args[0])
                    and isinstance(node.args[1], ast.Constant)):
                used = str(node.args[1].value)
            if used and used.startswith("_") and not used.startswith("__"):
                found.setdefault(used, set()).add(name)
    return found


def test_no_module_takes_a_new_private_name_from_the_window():
    planted = _private_names_of_app({
        "a.py": "def f(app):\n    app._one()\n    app.public()\n    other._two()\n",
        "b.py": "class P:\n    def g(self):\n        self.app._one = getattr(self.app, '_three', None)\n"})
    check("the scan sees a planted use, by attribute and by text, and nothing else",
          planted == {"_one": {"a.py", "b.py"}, "_three": {"b.py"}}, f"({planted})")

    sources = {}
    for path in _package_files():
        name = os.path.relpath(path, ROOT).replace(os.sep, "/")
        if name != "beantester/gui/app.py":
            with open(path, encoding="utf-8") as handle:
                sources[name] = handle.read()
    found = _private_names_of_app(sources)

    new = {name: sorted(files) for name, files in found.items() if name not in APP_BACK_DOOR}
    check("no module uses a private name of App it did not use before", not new,
          f"({new} - give it a public name, or keep the state in the module that uses it)")
    gone = sorted(APP_BACK_DOOR - set(found))
    check("a name nobody uses from outside any more leaves the list", not gone, f"({gone})")


# --------------------------------------------------------------------------- #
# THE SUITE ITSELF. Everything above measures `beantester/` and nothing has ever
# measured `tests/`, which is 23 359 logic lines against the package's 5 290 -
# **the thing doing the guarding is 4.4x the size of the thing it guards**, and
# only the complexity axis (which runs ruff over the whole tree) has ever looked
# at it. Added 2026-09-06.
#
# 🔴 THERE IS DELIBERATELY NO FILE CEILING HERE, and that is the whole design
# decision rather than an omission. A ratchet pins the ceiling to today's maximum,
# so a file ceiling over `tests/` would be pinned to `test_mutation_registry.py` at
# 1887 - and that file is 237 registry entries at about eight lines each, i.e.
# almost entirely DATA. Every new mutation would redden the suite. That is a
# threshold that punishes adding a proven guard, which is the exact opposite of
# what this repository is trying to make cheap. A test file growing means more
# tests; that is the good direction and nothing should tax it.
#
# What DOES transfer is the per-function shape. One test at 94 logic lines, or
# nested seven deep, is not "more tests" - it is one test nobody can follow, and
# when it fails it will not say what broke. Those two are worth a ceiling for the
# same reason they are in the package: nobody reads this line by line.
TEST_FUNCTION_CEILING = 94      # test_concurrency_chaos.py::test_the_model_worker_survives...
TESTS_NEAR_FUNCTION_CEILING = 3     # the above, test_the_whole_stack_survives..., and
                                    # test_the_live_map_pushes_into_targeting...
TEST_FUNCTION_LINE = 66         # stands still, see FILE_LINE
# Two functions reach 7 - both are property-based sweeps with a matcher loop inside a
# packet loop - and three more sit at 5.
TEST_DEPTH_CEILING = 7
TEST_DEPTH_BAND = 5
TESTS_NEAR_DEPTH_CEILING = 5


def _suite_files():
    return _tree_files("tests")


def _suite_functions():
    """(logic lines, name) and (depth, name) for every function under tests/."""
    sizes, depths = [], []
    for path in _suite_files():
        rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
        tree, live = _logic_lines(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            span = sum(1 for n in live if node.lineno <= n <= (node.end_lineno or 0))
            sizes.append((span, f"{rel}::{node.name}"))
            depths.append((_nesting_depth(node), f"{rel}::{node.name}"))
    sizes.sort(reverse=True)
    depths.sort(reverse=True)
    return sizes, depths


def test_no_test_function_has_grown_past_the_ratchet():
    """One test at a hundred lines is one test nobody can follow - see above."""
    sizes, depths = _suite_functions()
    check("the suite scan actually read tests/ (an empty scan passes everything)",
          len(sizes) > 500, f"({len(sizes)} functions)")

    worst = sizes[0]
    check(f"no test function is longer than {TEST_FUNCTION_CEILING} logic lines",
          worst[0] <= TEST_FUNCTION_CEILING,
          f"({worst[1]} is {worst[0]} - split the scenario, do not raise the number)")
    deepest = depths[0]
    check(f"no test function nests deeper than {TEST_DEPTH_CEILING}",
          deepest[0] <= TEST_DEPTH_CEILING,
          f"({deepest[1]} is {deepest[0]} deep)")


def test_nothing_else_in_the_suite_is_creeping_up_on_those_ceilings():
    """The crowd knob, for the reason written above FILE_LINE."""
    sizes, depths = _suite_functions()
    _check_crowd("test functions by length", sizes, TEST_FUNCTION_LINE,
                 TESTS_NEAR_FUNCTION_CEILING)
    _check_crowd("test functions by depth", depths, TEST_DEPTH_BAND, TESTS_NEAR_DEPTH_CEILING)


def test_the_suite_ceilings_are_the_measurement_not_a_number_above_them():
    """Pinned, like every other ceiling here - see FILE_CEILING for what drifts.

    Also states the omission out loud: there is no file ceiling over `tests/`, and
    a future session must not read that as an oversight to correct. The reason is
    written above TEST_FUNCTION_CEILING.
    """
    sizes, depths = _suite_functions()
    check("the test-function ceiling IS the longest test, not a number above it",
          sizes[0][0] == TEST_FUNCTION_CEILING,
          f"({sizes[0][1]} is {sizes[0][0]}, ceiling is {TEST_FUNCTION_CEILING})")
    check("the test-depth ceiling IS the deepest test",
          depths[0][0] == TEST_DEPTH_CEILING,
          f"({depths[0][1]} is {depths[0][0]}, ceiling is {TEST_DEPTH_CEILING})")
