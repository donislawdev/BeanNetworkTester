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
They are today's maxima, not a textbook figure: ``init_style`` at 167 logic lines and
``gui/app.py`` at 1299. Nothing has to be rewritten to make this pass, which is the
point - a ceiling picked out of the air either fails on day one or is set so loose it
never fires.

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
import os
import sys

import pytest

from fakes import ROOT, check

# Today's maxima, measured 2026-08-02. Ratchet: down is routine, up is a decision.
# Lowered 2026-08-10 from 167 (`gui/theme.py::init_style`) after that function was
# split by style family. The ceiling had been pinned to it exactly, so ANY change to
# the theme reddened the suite - and the ratchet's own answer to that is to move code
# out, not to raise the number. Down is routine: this took the routine door.
#
# 🔴 BOTH ARE PINNED TO TODAY'S MEASUREMENT, and a test below enforces that. A
# ceiling standing ABOVE the truth is a knob that has quietly loosened: it grants
# headroom nobody decided to grant, and the next arrival slips in under it in
# silence. This one had drifted - `FILE_CEILING` stayed at 1299 after `gui/crash.py`
# was carved out of `app.py` and left it at 1287, so twelve lines of allowance sat
# there for a week and were found only because somebody printed the numbers. That is
# the same defect the crowd counts below exist to catch, one level up.
# Lowered 2026-09-06 from 133 (`cli.py::_run_session`), the routine door again:
# that function was split into the three phases it always had - open, drive,
# report - which each have a different FAILURE contract, and the largest function
# in the package is now `gui/app.py::_build_ui`.
# 🔴 There is NO headroom downwards here, and the arithmetic is worth stating
# because it is not obvious: the band is 70% of the ceiling, and the two runners-up
# (`app.py::__init__` and `core.decide`) both sit at exactly 86. 86 / 0.7 = 122.9,
# so the moment `_build_ui` loses a single line the band drops under 86 and BOTH
# of them join the crowd, taking the count from 2 to 4. Carving `_build_ui`
# therefore has to happen in the same change as carving one of those two.
#
# 🔴 MEASURED 2026-09-06, before anyone spends a day on the wrong one of them: the
# headroom is `123 - max(decide, __init__) / 0.7`, so it is set by the LARGER of
# the pair and cutting only one buys nothing. Taking `core.decide` from 86 to 50
# moves the headroom from 0.1 lines to 0.1 lines, because `App.__init__` still
# stands at 86 - which means a hot-path change to the decision core would be paid
# for a return of zero.
#
# And `App.__init__` cannot be cut on its own terms: 86 logic lines of which only
# two are a block, the rest being one `self.x = ...` after another. That is not a
# function that can be split, it is the 80-attribute god object showing through.
# So this ceiling is unblocked by narrowing `App`'s contract and by nothing else -
# it is the same work as H2.3, wearing a different hat.
# Lowered 2026-10-14 from 123: the header's donate button (five lines) became one
# call that builds both page buttons (`gui/links.py`, with GitHub). The band falls
# to 83.3 and `App.__init__` is 82 - 1.3 lines clear, so the arithmetic above now
# bites at the next line `__init__` gains, not the next `_build_ui` loses.
# Lowered 2026-11-13 from 119: the window's three red banners went to
# `gui/banners.py` (UX audit, the reach banner joined them), so `_build_ui` is 112
# and the ceiling is the next function down, `cli.build_arg_parser`. The band falls
# to 81.2 and `App.__init__` is 81 - its next line puts it in the crowd.
# Lowered 2026-11-25 from 116: `--stop-on-stdin-close` took `build_arg_parser` to 120,
# so it was split along seams its comments already drew - the output and CI/CD
# groups, the upload-direction flags, and (from `_add_scope_arguments`) the flags that
# look inside a packet. `_build_ui` is the ceiling again, the band falls to 78.4 and
# the crowd is `_build_ui` and `App.__init__` at 81, with `build_arg_parser` at 77.
# 112 -> 104 on 2026-12-01: the gear button went to `icon.gear_button` (issue #311).
FUNCTION_CEILING = 104          # beantester/gui/app.py::_build_ui
# Lowered 2026-09-02 from 1192, the routine door again: the four GUI lifecycle fixes
# needed room in `app.py`, which was pinned to the ceiling exactly, so the log box's
# own bookkeeping moved to `gui/logview.py` and the fixes went in under the number
# instead of over it. 🔴 The band matters more than usual now: at 1166 it sits at
# 816, and `engine.py` is 808 after gaining the capture-thread pulse, so there are
# EIGHT lines between it and joining `FILES_NEAR_CEILING`. Carving more out of
# `app.py` from here does not buy room - it lowers the band onto `engine.py` and
# forces the crowd count up, which is the one direction these numbers may not go.
# Lowered 2026-08-19 from 1202: fifteen compatibility aliases assigned one per line
# became a loop over their names, which is also what mypy asked for (a class does not
# grow attributes from outside its own body). Ten lines out, ten lines off the ceiling.
# Lowered 2026-08-12 from 1287, the same routine door: moving the user files out of
# the install directory needed three lines in `app.py`, which was pinned to the
# ceiling exactly, so the two CSV exports moved to `gui/csv_export.py` instead of the
# number moving up. The crowd band below was re-measured after the drop (`engine.py`
# is 779, still clear of it) - lowering a ceiling tightens that band too.
# Lowered 2026-09-28 from 1166: the target field stopped being applied from the
# tick (convention 15), which took `_snapshot_target` and half of the old
# `_refresh_target` out of `app.py`.
# Lowered 2026-09-29 from 1150: the repro report and "Copy CLI command" moved to
# `gui/session_repro.py` with the record of the session's settings they are now
# built from (external review, P2-15). The band falls to 791; `engine.py` is 768
# after gaining the session facts the repro command needs - 23 lines clear.
# Lowered 2026-09-29 from 1130: "Apply changes" hands the settings to
# `session_repro.apply`, which also rebases a running scenario (external review
# P2-17), so two lines in `app.py` became one.
# Lowered 2026-09-29 from 1129: the peak throughput moved to `gui/rates.py`
# (`SessionPeaks`, one peak per view - external review P3-26) and the "applied"
# fingerprint to `gui/applied.py` (P2-16c, P3-24), which paid for the two lines
# "Reset layout" needed to reset the live table sorts (NOWE-1-1).
# Lowered 2026-09-30 from 1120: closing the window no longer waits for a START in
# flight - the engine asks the start's `admit` under its own stop lock (external
# review P2-14). The band falls to 781.9; `engine.py` is 780 after taking `admit`.
# Lowered 2026-10-02 from 1117: writing the clipboard moved to `gui/clipboard.py`
# (`put`, which leaves the clipboard alone for an empty text - external review
# P3-31), so `App.copy_to_clipboard` is one line. The band falls to 779.1;
# `engine.py` is 775, four lines clear - the next engine change pays for itself.
# Lowered 2026-10-02 from 1113: the startup check asks `driver.pydivert_available(
# load=False)` instead of importing pydivert in a try (performance review W-D5),
# five lines become one. The band falls to 776.3, and `engine.py` paid in advance:
# its header-cache drop (W-A1) cost four lines, the packet reads moved to
# `BeanCore.packet_meta` gave back 24, so it is 755 - 21 lines clear.
# Lowered 2026-10-03 from 1109: the port -> process map moved to the one page
# that reads it (performance review W-B3, five lines out) and the engine banner
# reads the tick's own snapshot (W-C6, one out); the root <Configure> filter
# took two back. The band falls to 773.5; `engine.py` is 766 after taking
# `connections_settled` (W-C1), seven lines clear.
# Lowered 2026-10-14 from 1105: the donate button and `open_donate` moved to
# `gui/links.py` with the new GitHub button, and `_fit_header` asks it whether a
# page button is cut and Tk how wide the header asks to be. Fourteen lines out,
# and the band falls to 763.7 - UNDER
# `engine.py` (766), which joins the crowd. FILES_NEAR_CEILING went from 1 to 2 for
# that, by the OWNER's decision of the same day, over the alternative of keeping
# three lines in `app.py` written longer than they need to be to hold the count.
# `cli.py` is 757, seven lines under the band. 1086 -> 1083 on 2026-10-27: the choice
# of the geometry the window opens with moved into `scaling.restored_geometry`.
# 1083 -> 1073 on 2026-11-09: the "matches nothing" banner's packing moved into
# `labels.show_banner`, shared with the call card's line.
# 1073 -> 966 on 2026-11-13: the UX audit's fixes needed room in `app.py`, pinned to
# the ceiling exactly, so the profile picker's actions went to `gui/profile_actions.py`,
# the summary strip's sentences to `gui/summary_strip.py` and the banners to
# `gui/banners.py`. The band falls to 676.2, onto `portmap.py` (693) and
# `nettools/nat.py` (678), neither of which grew - see FILES_NEAR_CEILING.
# 966 -> 964 the same day: the strip's wrap width went to `summary_strip.wrap`.
# 964 -> 963 the same day: the section lookup `app.py` and `form.py` each built for
# themselves became one, `fields.SECTION_BY_ID`.
# 963 -> 947 on 2026-12-01 (issue #311): the shortcuts went to `gui/keymap.py` and the
# gear button to `icon.gear_button`, less the clock and tone hooks that came in.
FILE_CEILING = 946              # beantester/gui/app.py

# 🔴 THE SECOND KNOB. A ceiling on the worst single item sees one thing growing
# to a record and is blind to everything creeping upward together: five files at
# ninety percent of the limit pass it exactly as cleanly as five files at ten.
#
# So the count of items already in the top band is a ratchet of its own. It may
# fall, and raising it is the same act as raising a ceiling - a decision, not a
# way to get unblocked.
#
# The band is 70%, measured rather than picked (2026-08-06). The distribution
# here is steeply skewed: one file sits at the ceiling and the next is at 60% of
# it, so a tighter band would be a constant 1 and would say nothing. At 70% the
# counts are small and the next candidate is real - `engine.py` has about 130
# lines of headroom before it joins the count.
CROWD_BAND = 0.70
# 2 -> 3 on 2026-10-20, the owner's decision: `app.py` lost 5 lines when the window's
# rights questions moved into `capture_backend` (Linux stage 2a), the ceiling followed
# it to 1086 and the band to 760.2 - and `cli.py`, 761 since Linux stage 1, is in it.
# 3 -> 5 on 2026-11-13, the owner's decision, for the reason of 2026-10-14: the band
# came down onto two files when `app.py` lost 107 lines, and the alternative was an
# `app.py` kept longer than it needs to be to hold the count.
FILES_NEAR_CEILING = 5          # gui/app.py, cli.py, engine.py, portmap.py, nettools/nat.py
# 2 -> 6 on 2026-12-02, the owner's decision, for the same reason: `_build_ui` lost its
# gear button (112 -> 104, issue #311), the band came down to 72.8 and took in four
# functions that did not grow. The alternative was a `_build_ui` kept longer.
FUNCTIONS_NEAR_CEILING = 6      # _build_ui, App.__init__, build_arg_parser,
#                                 _start_locked, decide, toolbox/sockets.py __init__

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
# The band here is ABSOLUTE, not the 70% the size counts use, and that is measured
# rather than lazy: 70% of 5 is 3.5, so the band would be "4 or more" today - the
# same as below - but the moment the ceiling dropped to 4 it would become "3 or
# more" and the count would jump from 12 to 82. A band that reshapes itself under
# the thing it is watching says nothing. Percentages need a range to be a
# percentage OF, and depth here runs 0 to 5.
DEPTH_CEILING = 5               # beantester/gui/icon.py::make_gear_icon
DEPTH_BAND = 4                  # absolute: see above
# Lowered 2026-09-06 from 12, the routine direction: `core.decide` gave the
# token bucket its own function, which took `core.py::decide` out of the band
# without anyone aiming at this axis. Lowering a crowd count is free; the test
# below is what forces it, and that is the whole point of pinning it. 11 -> 10 on
# 2026-09-29 the same way: the scenario reader nested inside the --dry-run branch
# of `cli.py` became one function for both doors (R-13a). 10 -> 9 on 2026-09-30:
# the target binding left `engine._start_locked` for its own method when the start
# order changed (external review P1-5). 9 -> 8 on 2026-09-30: the snapshot merge
# left `portmap.PortTable.info` for a function of its own (external review P2-9).
# 8 -> 7 on 2026-10-02: the packet reads left `engine._capture_loop` for
# `BeanCore.packet_meta` (performance review R-1). 7 -> 6 the same day: the queue
# peak in `engine._enqueue` stopped taking a lock of its own (performance review
# R-2, W-A6), and the block that held it was the function's deepest. 6 -> 5 on
# 2026-11-11: the user files adopted from beside a frozen program stopped cleaning
# up their own temp file in a nested try (`paths.write_atomically` does it).
# 5 -> 4 on 2026-11-13: the banner packing left `App._drain_engine_warning` for
# `gui/banners.show`, which is shallower.
DEPTHS_NEAR_CEILING = 4         # make_gear_icon at 5, three more at 4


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


def test_nothing_else_is_creeping_up_on_the_ceilings():
    """THE SECOND KNOB - see CROWD_BAND for why one is not enough.

    A ceiling on the worst item watches one thing. It cannot see the shape this
    project actually drifts into: several files climbing together, none of them a
    record, all of them past the point where a person can follow them. The count
    of items already in the top band is the ratchet for that, and like every
    ratchet here it may fall and may not rise without a decision.
    """
    files, functions, seen = _sizes()
    check("the shape scan actually read the package", seen >= 30, f"({seen} files)")

    file_band = FILE_CEILING * CROWD_BAND
    crowded_files = [f"{name} ({n})" for n, name in files if n >= file_band]
    check(f"at most {FILES_NEAR_CEILING} module(s) within {CROWD_BAND:.0%} of the "
          f"ceiling ({file_band:.0f} lines) - split one before adding another",
          len(crowded_files) <= FILES_NEAR_CEILING, f"({crowded_files})")

    function_band = FUNCTION_CEILING * CROWD_BAND
    crowded_functions = [f"{name} ({n})" for n, name in functions if n >= function_band]
    check(f"at most {FUNCTIONS_NEAR_CEILING} function(s) within {CROWD_BAND:.0%} of "
          f"the ceiling ({function_band:.0f} lines)",
          len(crowded_functions) <= FUNCTIONS_NEAR_CEILING, f"({crowded_functions})")


def test_the_crowd_counts_are_not_set_so_loosely_that_they_never_fire():
    """A ratchet parked far above the current state is a ratchet that never moves.

    The counts above are today's measurements, so they must be EXACT, not
    generous. Frozen one above the truth, the guard would allow the next arrival
    silently - which is the failure it exists to prevent, wearing its own badge.
    """
    files, functions, _ = _sizes()
    actual_files = sum(1 for n, _ in files if n >= FILE_CEILING * CROWD_BAND)
    actual_functions = sum(1 for n, _ in functions if n >= FUNCTION_CEILING * CROWD_BAND)
    check("the module count is today's measurement, not a looser number",
          actual_files == FILES_NEAR_CEILING,
          f"(measured {actual_files}, frozen at {FILES_NEAR_CEILING} - lower it)")
    check("the function count is today's measurement, not a looser number",
          actual_functions == FUNCTIONS_NEAR_CEILING,
          f"(measured {actual_functions}, frozen at {FUNCTIONS_NEAR_CEILING} - lower it)")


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
# runners-up climbing together, none of them a record. With the ceiling at 29,
# `cli._run_session` could go from 27 to 29 across three sessions and every gate in
# this repository would stay green the whole way.
#
# Today's measurement, same 70% band as the size counts (CROWD_BAND): three
# functions reach 21 or more - `core.decide` (29), `cli._run_session` (27) and
# `summary.settings_summary` (25). `engine._capture_loop` is next at 20, roughly
# one branch of headroom, which is what makes this band a real one rather than a
# number that can never fire.
#
# Measured over the WHOLE tree, like the ceiling above it and unlike the size
# counts, which walk the package only. That is deliberate: the ceiling this band
# hangs from is repo-wide, so a band scoped to the package would be measuring a
# different thing from the number it is a percentage of.
# 🔴 5 since 2026-08-31, and the reason matters more than the number: NOTHING grew
# into this band. The band came down to two functions that were already there.
# `core.decide` was split for the address-family gate, which lowered the ceiling
# from 29 to 27 (the rule beside max-complexity), and 70% of 27 is 18 where 70% of
# 29 was 20 - so `engine._capture_loop` at 20 and `test_layering._module_level` at
# 19 are in the band without either of them changing by a line.
#
# That is worth writing down because the count alone reads like a regression and
# is the opposite: `decide` went 29 -> 27 and `summary.settings_summary` came back
# to 25 from the 27 the same change had pushed it to. Lowering a ceiling tightens
# the band that hangs off it, and this number has to be re-measured when it moves,
# exactly like the ceiling itself.
# 5 -> 4 on 2026-09-06: `_run_session` left the band by being split into three
# phases. `decide` is not split to move this number - its twelve steps are a
# pipeline whose ORDER is a contract pinned by two other tests, so splitting it to
# move a metric would be damaging something that works in order to make a number
# look better. (It is 24 today and `summary.settings_summary` holds the ceiling of
# 26 - measured with ruff 2026-10-01; read them there, a comment does not move.)
# 4 -> 3 on 2026-10-02: `_capture_loop` left the band when its packet reads moved
# to `BeanCore.packet_meta` (performance review R-1).
COMPLEX_NEAR_CEILING = 3    # decide, settings_summary, test_layering._module_level


# Ruff is not in requirements-dev.txt: it lives in requirements-lint.txt, which a
# contributor may not have installed. The two checks below skip themselves rather
# than fail in that case - the same choice the admin-only tests make, and for the
# same reason: a red that means "you did not install a tool" teaches people to
# ignore red.
def _ruff_findings(rule, setting, limit):
    """How many findings ``rule`` raises with ``setting`` at ``limit``.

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
    return len([ln for ln in proc.stdout.splitlines() if rule in ln])


def _ruff_complexity_findings(limit):
    """How many functions ruff reports above ``limit``, or None if ruff is absent."""
    return _ruff_findings("C901", "lint.mccabe.max-complexity", limit)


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
    import tomllib
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as handle:
        ceiling = tomllib.load(handle)["tool"]["ruff"]["lint"]["mccabe"]["max-complexity"]

    at_ceiling = _ruff_complexity_findings(ceiling)
    if at_ceiling is None:
        pytest.skip("ruff is not installed here, so this guard measured nothing")
    check(f"nothing in the tree is more complex than {ceiling}",
          at_ceiling == 0, f"({at_ceiling} function(s) over the ceiling)")

    below = _ruff_complexity_findings(ceiling - 1)
    check(f"the ceiling {ceiling} IS a real measurement, not headroom",
          below and below > 0,
          f"(nothing reaches {ceiling} - lower max-complexity to the real maximum)")


def test_nothing_else_is_creeping_up_on_the_complexity_ceiling():
    """The crowd count, one axis over - see COMPLEX_NEAR_CEILING for why.

    Both halves live in ONE test on purpose, which is a deviation from the size
    ratchet above and it is about cost, not tidiness: every reading here is a ruff
    subprocess over the whole tree (measured 0.6 s warm, 2.4 s cold), and splitting
    the two questions would pay for the same measurement twice to print two
    sentences. `check` gives each half its own wording, which is what the split was
    ever for.
    """
    import tomllib
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as handle:
        ceiling = tomllib.load(handle)["tool"]["ruff"]["lint"]["mccabe"]["max-complexity"]

    band = int(ceiling * CROWD_BAND)
    crowded = _ruff_complexity_findings(band)
    if crowded is None:
        pytest.skip("ruff is not installed here, so this guard measured nothing")

    check(f"at most {COMPLEX_NEAR_CEILING} function(s) within {CROWD_BAND:.0%} of "
          f"max-complexity ({band + 1} or more) - simplify one before adding another",
          crowded <= COMPLEX_NEAR_CEILING,
          f"({crowded} in the band, COMPLEX_NEAR_CEILING is {COMPLEX_NEAR_CEILING})")
    check("the complexity crowd count is today's measurement, not a looser number",
          crowded == COMPLEX_NEAR_CEILING,
          f"(measured {crowded}, frozen at {COMPLEX_NEAR_CEILING} - lower it)")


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
          over == 0, f"({over} signature(s) over the ceiling)")

    below = _ruff_findings("PLR0913", "lint.pylint.max-args", ceiling - 1)
    check(f"the ceiling {ceiling} IS a real measurement, not headroom",
          below and below > 0,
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
# Today's measurement, and both are `gui/app.py::App`. Same rule as every ratchet
# in this file: down is routine, up is the owner's decision, and the numbers must
# BE the measurement rather than sit above it (two tests below enforce that, the
# same pair that guards the ceilings).
# Lowered 2026-10-14 from 93: `App.open_donate` went to `gui/links.py` with the
# GitHub button. The band falls to 64.4 and `SortableTree` is 64 - it has NO method
# left to gain before it joins the crowd.
# 92 -> 85 on 2026-11-13: six profile helpers left App with `gui/profile_actions.py`
# (UX audit), and `_short_label` is an alias of its function now. The band falls to
# 59.5 and takes `SortableTree` (64) in - see CLASSES_NEAR_METHOD_CEILING.
# 85 -> 84 on 2026-12-01: `_bind_shortcuts` became `gui/keymap.py` (issue #311).
CLASS_METHOD_CEILING = 84       # gui/app.py::App (95 until 2026-09-29: _peak_rates, _signature)
CLASS_ATTR_CEILING = 76         # gui/app.py::App (77 until 2026-10-03: _proc_refresh_t)
# The crowd counts, on the same 70% band as the sizes. Methods: App (92) and
# BeanEngine (75) against a band of 64.4. Attributes: App (76) and BeanCore (57)
# against a band of 53.2 - and BeanCore is the interesting one, because it is a
# 485-line file that no size ratchet has ever had a reason to look at. Fifty-seven
# attributes is what a decision core with twelve pipeline steps accumulates.
# 2 -> 3 on 2026-11-13, the owner's decision: SortableTree did not grow, the band fell.
CLASSES_NEAR_METHOD_CEILING = 3     # App, BeanEngine, SortableTree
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
    """The crowd knob for this axis, for the reason written above CROWD_BAND.

    A ceiling watches the worst class. It cannot see two classes climbing
    together, which is the shape this package actually drifts into: `App` and
    `BeanEngine` have been the top two on both counts for every release measured.
    """
    methods, attributes = _classes()
    method_band = CLASS_METHOD_CEILING * CROWD_BAND
    crowded = [f"{name} ({n})" for n, name in methods if n >= method_band]
    check(f"at most {CLASSES_NEAR_METHOD_CEILING} class(es) within "
          f"{CROWD_BAND:.0%} of the method ceiling ({method_band:.0f})",
          len(crowded) <= CLASSES_NEAR_METHOD_CEILING, f"({crowded})")

    attr_band = CLASS_ATTR_CEILING * CROWD_BAND
    crowded = [f"{name} ({n})" for n, name in attributes if n >= attr_band]
    check(f"at most {CLASSES_NEAR_ATTR_CEILING} class(es) within "
          f"{CROWD_BAND:.0%} of the attribute ceiling ({attr_band:.0f})",
          len(crowded) <= CLASSES_NEAR_ATTR_CEILING, f"({crowded})")


def test_the_class_numbers_are_the_measurement_not_a_number_above_them():
    """Both ceilings and both counts, pinned - the rule that made this axis worth
    adding in the first place.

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

    in_method_band = sum(1 for n, _ in methods if n >= CLASS_METHOD_CEILING * CROWD_BAND)
    in_attr_band = sum(1 for n, _ in attributes if n >= CLASS_ATTR_CEILING * CROWD_BAND)
    check("the method crowd count is today's measurement, not a looser number",
          in_method_band == CLASSES_NEAR_METHOD_CEILING,
          f"(measured {in_method_band}, frozen at {CLASSES_NEAR_METHOD_CEILING} "
          f"- lower it)")
    check("the attribute crowd count is today's measurement, not a looser number",
          in_attr_band == CLASSES_NEAR_ATTR_CEILING,
          f"(measured {in_attr_band}, frozen at {CLASSES_NEAR_ATTR_CEILING} "
          f"- lower it)")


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
# Absolute, like DEPTH_BAND above and for the same reason written there: a
# percentage of a number this small is noise. Two functions reach 7 - both are
# property-based sweeps with a matcher loop inside a packet loop - and three more
# sit at 5.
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
    """The crowd knob, for the reason written above CROWD_BAND."""
    sizes, depths = _suite_functions()
    band = TEST_FUNCTION_CEILING * CROWD_BAND
    crowded = [f"{name} ({n})" for n, name in sizes if n >= band]
    check(f"at most {TESTS_NEAR_FUNCTION_CEILING} test function(s) within "
          f"{CROWD_BAND:.0%} of {TEST_FUNCTION_CEILING} ({band:.0f} or more)",
          len(crowded) <= TESTS_NEAR_FUNCTION_CEILING, f"({crowded})")

    deep = [f"{name} ({n})" for n, name in depths if n >= TEST_DEPTH_BAND]
    check(f"at most {TESTS_NEAR_DEPTH_CEILING} test function(s) at depth "
          f"{TEST_DEPTH_BAND} or more",
          len(deep) <= TESTS_NEAR_DEPTH_CEILING, f"({deep})")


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

    in_size_band = sum(1 for n, _ in sizes if n >= TEST_FUNCTION_CEILING * CROWD_BAND)
    in_depth_band = sum(1 for n, _ in depths if n >= TEST_DEPTH_BAND)
    check("the test-size crowd count is today's measurement",
          in_size_band == TESTS_NEAR_FUNCTION_CEILING,
          f"(measured {in_size_band}, frozen at {TESTS_NEAR_FUNCTION_CEILING})")
    check("the test-depth crowd count is today's measurement",
          in_depth_band == TESTS_NEAR_DEPTH_CEILING,
          f"(measured {in_depth_band}, frozen at {TESTS_NEAR_DEPTH_CEILING})")
