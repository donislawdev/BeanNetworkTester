"""Docs guards for the two README parts that are NOT generated and drifted.

``test_cli_docs`` already pins the CLI flag tables to the parser. These two guard
the other hand-maintained mirrors of the code:

  1. the "Project layout" tree - every top-level module must be listed, in both
     READMEs. It fell behind reality (a whole ``gui/panels/`` subpackage plus
     ``model_worker.py`` / ``windows.py`` / ``crashlog.py`` and others existed
     but were unlisted) because nothing checked it.
  2. the "How it works" pipeline - prose that restates the numbered order in
     ``BeanCore.decide()``. It lost the LAN-mode and blocking steps once; this
     ties the English wording back to the docstring so a reorder goes red.
  3. the ``--preset`` id list - a hand-typed mirror of ``PRESETS``. Five presets
     were added in one sitting and the only thing standing between the docs and
     a stale list was remembering to edit two files.
"""
import ast
import glob
import os
import re
import unicodedata
from itertools import pairwise

from fakes import ROOT, check, repeated_sentences

# One README since 2026-09-03 (owner's decision): the Polish translation is gone
# and the Polish documentation lives on the project website instead. The tuple
# stays a tuple rather than collapsing into the literal - every guard below is
# written to walk a SET of READMEs, and a second language would otherwise have to
# reintroduce the loop into each of them.
READMES = ("README.md",)


def _read(name):
    return open(os.path.join(ROOT, name), encoding="utf-8").read()


def _top_level_modules():
    """Basenames of the modules the layout lists individually (dunders and the
    ``pages``/``panels``/``widgets`` subpackages, shown by directory, excluded)."""
    paths = glob.glob(os.path.join(ROOT, "beantester", "*.py"))
    paths += glob.glob(os.path.join(ROOT, "beantester", "gui", "*.py"))
    return sorted(os.path.basename(p) for p in paths
                  if os.path.basename(p) not in ("__init__.py", "__main__.py"))


def test_project_layout_lists_every_module():
    mods = _top_level_modules()
    for readme in READMES:
        text = _read(readme)
        missing = [m for m in mods if m not in text]
        check(f"{readme} 'Project layout' lists every top-level module",
              not missing, f"(missing: {missing})")


def _subpackages():
    """Every package directory under ``beantester/``, as ``name/``.

    The module check above globs two directories on purpose - subpackages are
    shown in the layout by DIRECTORY, not file by file - which made every
    subpackage invisible to it: ``nettools/`` and ``gui/toolbox/`` could have been
    missing from the README with that test green.
    """
    found = []
    for base, dirs, files in os.walk(os.path.join(ROOT, "beantester")):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "build", "dist")]
        if "__init__.py" in files and base != os.path.join(ROOT, "beantester"):
            found.append(os.path.basename(base) + "/")
    return sorted(found)


def test_project_layout_names_every_subpackage():
    packages = _subpackages()
    check("the subpackage scan found the ones that exist",
          {"gui/", "pages/", "nettools/", "toolbox/"} <= set(packages), f"({packages})")
    for readme in READMES:
        text = _section(_read(readme), "Project layout")
        missing = [p for p in packages if not re.search(r"(?m)^\s+" + re.escape(p), text)]
        check(f"{readme} 'Project layout' names every subpackage", not missing,
              f"(missing: {missing})")


# Mechanism keywords that appear verbatim in BOTH the core docstring and the
# README prose, in pipeline order. Latency and bandwidth are paraphrased
# differently on each side (latency/delay, bandwidth/throughput), so they are not
# pinned by name - their neighbours bracket them.
PIPELINE = ("targeting", "LAN", "blocking", "NAT", "RST", "flapping", "MTU",
            "SYN", "loss", "corruption", "duplication")


def _keyword_order(text):
    """The PIPELINE keywords present in ``text``, in first-occurrence order."""
    seen = [(text.find(w), w) for w in PIPELINE if text.find(w) >= 0]
    return [w for _, w in sorted(seen)]


def _section(text, heading):
    """The body of a ``## heading ...`` section, up to the next ``## ``."""
    m = re.search(r"(?m)^## " + re.escape(heading) + r".*$", text)
    if not m:
        return ""
    rest = text[m.end():]
    nxt = re.search(r"(?m)^## ", rest)
    return rest[:nxt.start()] if nxt else rest


def _core_pipeline_order():
    doc = ast.get_docstring(ast.parse(
        _read(os.path.join("beantester", "core.py"))))
    return _keyword_order(doc or "")


def test_english_readme_pipeline_matches_core_decide():
    core = _core_pipeline_order()
    readme = _keyword_order(_section(_read("README.md"), "How it works"))
    check("README.md 'How it works' order matches BeanCore.decide()",
          core == readme, f"(core={core} readme={readme})")


def test_both_readmes_list_every_preset_id():
    """The ``--preset`` id list is typed by hand in both READMEs.

    It is the same failure shape as the project layout above: a registry with a
    prose mirror and nothing tying the two together. A missing id is worse than
    a cosmetic gap, because the list is what a reader copies into a script -
    a preset absent from it effectively does not exist.

    Extras are checked too: an id that was renamed away leaves a line pointing
    at a ``--preset`` value the CLI now rejects.
    """
    from beantester.presets import PRESETS
    ids = set(PRESETS)
    for readme in READMES:
        found = set(re.findall(r"`(presets\.[a-z0-9_]+)`", _read(readme)))
        check(f"{readme} lists every preset id", not (ids - found),
              f"(missing: {sorted(ids - found)})")
        check(f"{readme} lists no preset id that no longer exists",
              not (found - ids), f"(stale: {sorted(found - ids)})")


def test_both_readmes_document_every_csv_column():
    """The two CSV headers are registries with a hand-typed mirror in the docs.

    A CSV column nobody documented is worse than an undocumented GUI column: the
    GUI has a tooltip on every header, a CSV has nothing but the word itself, and
    the connections export deliberately does NOT reuse the table's labels
    (``impaired`` for "Affected", ``delivered_down_bytes`` for "Downloaded").
    """
    from beantester.gui import csv_export
    names = (set(csv_export.CONN_CSV_HEADER) | set(csv_export.SOCKETS_CSV_HEADER)
             | set(csv_export.PORTS_CSV_HEADER) | set(csv_export.PORT_SCAN_CSV_HEADER))
    names |= {csv_export.CSV_COLUMNS.get(k, k) for k in csv_export.CSV_COLUMNS}
    # Session columns are part of the same header and just as undocumentable by
    # inspection - `capture_narrowed` decides what `packets_seen` next to it even
    # counted.
    names |= set(csv_export.CSV_SESSION_COLUMNS.values())
    # The driver's overload counters reach the stats header under their own names,
    # and only on a backend that counts them (Linux), so no registry above names them.
    from beantester import capture_backend
    names |= set(capture_backend.OVERLOAD_STATS)
    for readme in READMES:
        text = _read(readme)
        # Each as a whole name in backticks, as the column tables write them: as a
        # bare substring `changed_at` alone would pass for `change` too.
        missing = sorted(n for n in names if f"`{n}`" not in text)
        check(f"{readme} documents every CSV column", not missing,
              f"(missing: {missing})")


def test_both_readmes_document_every_connections_column():
    """Same rule for the table itself: every column is explained.

    The check is on the i18n LABEL rather than the internal key, because the
    label is what the reader sees in the app and has to find in the docs - and on
    its ROW in the table there: "network" alone is on every second line of a README
    about networks. The row also says which columns wait behind the Columns button.
    """
    import json
    import os as _os
    from unittest import mock

    from beantester.window.core.tables import connection_table
    columns = connection_table(mock.MagicMock()).columns
    check("the table has its columns", len(columns) > 20 and not all(column.shown for column in columns))
    for readme, lang in zip(READMES, ("en",), strict=True):
        with open(_os.path.join(ROOT, "lang", f"{lang}.json"), encoding="utf-8") as f:
            names = json.load(f)
        text = _read(readme)
        rows = [f"{names[column.title]}{'' if column.shown else ' (hidden at first)'}" for column in columns]
        missing = sorted(row for row in rows if f"\n| {row} |" not in text)
        check(f"{readme} documents every Connections column", not missing,
              f"(missing: {missing})")


def test_both_readmes_list_every_scenario_action_and_shipped_file():
    """The action list is two entries and the shipped set is seven files; both are
    exactly the kind of thing that grows once and is never written down."""
    import glob
    import os as _os
    from beantester.scenario import ACTIONS, FILE_KEYS, STEP_KEYS
    files = sorted(_os.path.basename(p)
                   for p in glob.glob(_os.path.join(ROOT, "scenarios", "*.json")))
    for readme in READMES:
        text = _read(readme)
        for name, items in (("action", ACTIONS), ("step key", STEP_KEYS),
                            ("file key", FILE_KEYS)):
            missing = [i for i in items if f"`{i}`" not in text]
            check(f"{readme} documents every scenario {name}", not missing,
                  f"(missing: {missing})")
        missing_files = [f for f in files if f not in text]
        check(f"{readme} describes every shipped scenario", not missing_files,
              f"(missing: {missing_files})")


def test_no_semicolons_in_readme_prose():
    """Same rule as the UI text (PROJECT_NOTES convention 1b): a full stop or a
    comma, because that is what people write.

    Code is exempt and has to be, since a semicolon is syntax there - bash,
    JSON, PowerShell, filter expressions. So fenced blocks and inline `code
    spans` are cut out before looking, which is what keeps this check free of
    false positives.

    It used to skip any line INDENTED by four spaces as well, on the theory that
    those are indented code blocks. In markdown they are also how a nested list
    continues, and that is what the exemption actually hid: a semicolon lived in
    a nested bullet of README.md while this guard reported the file clean.
    MEASURED before removing it - of the indented lines outside fences, 16 in
    README.md and 8 in the Polish README that then existed, EVERY one was list
    text and none was code. The file fences all its code, so the exemption
    protected nothing and blinded the check. Should an indented code block ever
    arrive, this test will say so and the answer is to fence it, which is better
    markdown regardless.
    """
    for readme in READMES:
        offenders, fenced = [], False
        for number, line in enumerate(_read(readme).splitlines(), 1):
            if line.lstrip().startswith("```"):
                fenced = not fenced
                continue
            if fenced:
                continue
            prose = re.sub(r"`[^`]*`", "", line)
            if ";" in prose:
                offenders.append(f"{number}: {prose.strip()[:60]}")
        check(f"{readme}: no semicolons in prose", not offenders,
              f"({offenders[:4]})")


# A line that opens a new block of its own: a list item, a table row or a heading. The
# group is the marker, which is not part of the block's first sentence.
_BLOCK_START = re.compile(r"\s*([-*+] |\d+\. |\|\s*|#+ )")
# A code fence: three or more backticks or tildes (CommonMark).
_FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)$")


def _prose_blocks(markdown):
    """Each paragraph, list item, table row and heading of ``markdown`` as one line,
    without its list, table or heading marker, fenced code left out. Two list items may
    say the same thing (two tools that both save a CSV); one paragraph may not.

    A fence closes only on the same character, at least as long as the one that opened
    it, with nothing after it: a ```` fence may show ``` inside."""
    block, fence = [], ""
    for line in markdown.splitlines():
        marker = _FENCE.match(line)
        if fence:
            if marker and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence) \
                    and not marker.group(2).strip():
                fence = ""
            continue
        if marker:
            fence = marker.group(1)
            line = ""
        start = _BLOCK_START.match(line)
        if not line.strip() or start:
            if block:
                yield " ".join(block)
            block = []
        if start:
            line = line[start.end():]
        if line.strip():
            block.append(line.strip())
    if block:
        yield " ".join(block)


def test_no_readme_paragraph_says_the_same_sentence_twice():
    """Every README, translations included: a script that rewrote a paragraph and
    ran twice left its new sentence in twice, and only a reader of that language
    would have seen it. The canary proves the blocks are cut where markdown cuts
    them: a wrapped paragraph and a list item that repeat themselves are caught (the
    item's marker is not part of its first sentence), and the same sentence in two
    list items, or inside a code fence of either kind and any length, is not."""
    planted = ("It runs here.\nIt stops.\nIt runs here.\n\n"
               "- Save CSV writes the rows.\n- Save CSV writes the rows.\n\n"
               "- It waits. It waits.\n\n"
               "```\necho a. echo a.\n```\n"
               "````\n```\nshown. shown.\n```\nstill code. still code.\n````\n"
               "~~~\ntilde. tilde.\n~~~\n")
    found = [repeated_sentences(block) for block in _prose_blocks(planted)]
    check("canary: the paragraph's and the list item's repeats are found, nothing else",
          [hit for hit in found if hit] == [["It runs here."], ["It waits."]], f"({found})")
    for path in sorted(glob.glob(os.path.join(ROOT, "README*.md"))):
        offenders = [hit[0][:60] for hit in map(repeated_sentences, _prose_blocks(_read(path)))
                     if hit]
        check(f"{os.path.basename(path)}: no paragraph says a sentence twice", not offenders,
              f"({offenders[:4]})")


def _bold_left_as_text(block):
    """The ``**`` in ``block`` that markdown does not take for bold, with the words around them.

    CommonMark: a ``**`` opens only when what follows is not a space, and not a sign unless a space or a sign
    stands before it. It closes the same way from the other side. So ``**"Save"**`` is bold before a space and
    stays as asterisks before a letter, which is where Korean and Chinese put their next word."""
    block = re.sub(r"`[^`]*`", lambda code: "`" + "x" * (len(code[0]) - 2) + "`", block)
    left, opened, mark = [], False, None
    for mark in re.finditer(r"\*\*", block):
        outside, inside = block[:mark.start()][-1:] or " ", block[mark.end():][:1] or " "
        if opened:
            outside, inside = inside, outside
        if inside.isspace() or not (inside.isalnum() or outside.isspace() or not outside.isalnum()):
            left.append(block[max(0, mark.start() - 20):mark.end() + 20])
        opened = not opened
    if opened:                          # and nothing closes the last one
        left.append(block[max(0, mark.start() - 20):mark.end() + 20])
    return left


def test_no_readme_shows_the_asterisks_of_its_bold():
    """The Korean README did in 19 places: a name in quotes or a link was bold, and the ending of the word
    followed at once. GitHub shows that as ``**`` around plain text. The canary: both ways it happens are
    caught, and the ways to write it that work are not."""
    planted = ['**"\uc800\uc7a5"**\ub294 x', '\u7684**\u201c\u5b8c\u7f8e\u201d\u5f00\u59cb**', "**`.msi`**\ub294 x", "a ** b", "a **b"]
    works = ['"**\uc800\uc7a5**"\ub294 x', '**"\uc800\uc7a5"** \ub294', "\u6309**\u5f00\u59cb**\u3002", "(**a**), **`x`**.", "`**` b"]
    check("canary: bold that is not drawn is found", all(map(_bold_left_as_text, planted)),
          f"({[text for text in planted if not _bold_left_as_text(text)]})")
    check("canary: bold that is drawn is left alone", not any(map(_bold_left_as_text, works)),
          f"({[text for text in works if _bold_left_as_text(text)]})")
    for path in sorted(glob.glob(os.path.join(ROOT, "README*.md"))):
        left = [hit for block in _prose_blocks(_read(path)) for hit in _bold_left_as_text(block)]
        check(f"{os.path.basename(path)}: every bold is drawn as bold", not left, f"({left[:4]})")


def _refused_by_pip(text):
    """Commands that install a file with hashes and, beside it, a package by its bare name. pip then asks for a
    hash of every package and refuses the bare one."""
    hashed = {os.path.basename(path) for path in glob.glob(os.path.join(ROOT, "requirements*.txt"))
              if "--hash=" in _read(path)}
    found = []
    for line in re.findall(r"^.*\bpip install +(.*)$", text, re.M):
        words = line.split(" #")[0].split()
        files = {after for word, after in pairwise(words) if word == "-r"}
        if files & hashed and [word for word in words if not word.startswith("-") and word not in files]:
            found.append(line)
    return found


def test_no_document_tells_pip_what_it_refuses():
    """Eight READMEs said ``pip install pyinstaller -r requirements.txt``: on a clean computer that stops at once."""
    check("canary: a bare name beside a file with hashes",
          _refused_by_pip("pip install pyinstaller -r requirements.txt") == ["pyinstaller -r requirements.txt"]
          and not _refused_by_pip("pip install --require-hashes -r requirements.txt  # all of it\npip install pillow"))
    for path in (*sorted(glob.glob(os.path.join(ROOT, "README*.md"))), os.path.join(ROOT, "CONTRIBUTING.md")):
        wrong = _refused_by_pip(_read(path))
        check(f"{os.path.basename(path)}: pip takes every command", not wrong, f"({wrong})")


def _heading_anchor(heading):
    """What GitHub calls ``heading`` in a link: lower case, a hyphen for a space, signs left out."""
    heading = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading).replace("`", "").replace("*", "").strip().lower()
    return "".join("-" if sign == " " else sign for sign in heading
                   if sign in " -_" or unicodedata.category(sign)[0] in "LNM")


def _dead_links(markdown):
    """Links to a heading that is not there, and to a file of the repository that is not there."""
    prose = re.sub(r"^```.*?^```", "", markdown, flags=re.S | re.M)
    anchors = {_heading_anchor(heading) for heading in re.findall(r"^#+ (.+)$", prose, re.M)}
    files = re.findall(r'(?:src="|\]\()((?!https?:|#|mailto:)[^")\s#]+)', prose)
    return ([link for link in re.findall(r"\]\(#([^)]+)\)", prose) if link not in anchors]
            + [name for name in files if not os.path.exists(os.path.join(ROOT, name))])


def test_every_link_inside_a_readme_leads_somewhere():
    """A heading is translated in one place and linked from another, and a link to nothing only does nothing
    when it is clicked. The canary has one of each kind."""
    planted = "## Two words (here)\n[a](#two-words-here) [b](#two-words) [c](LICENSE) [d](no/such.png)\n"
    check("canary: the dead link and the missing file are found, the two that work are not",
          _dead_links(planted) == ["two-words", "no/such.png"], f"({_dead_links(planted)})")
    for path in sorted(glob.glob(os.path.join(ROOT, "README*.md"))):
        dead = _dead_links(_read(path))
        check(f"{os.path.basename(path)}: every link inside it leads somewhere", not dead, f"({dead[:4]})")


def test_both_readmes_list_every_job_the_ci_workflow_runs():
    """Prose about CI is the first thing to go stale, and nothing was watching it.

    The workflow gained four jobs in two days. A reader deciding whether to trust
    this project reads the README, not the YAML - so the table there has to be the
    set of jobs, exactly: a new job that nobody documented reddens this, and so
    does a documented job that no longer exists.

    Parsed by hand rather than with PyYAML, which is deliberately not a test
    dependency (see the same choice in test_site.py).
    """
    import re
    with open(os.path.join(ROOT, ".github", "workflows", "ci.yml"), encoding="utf-8") as f:
        lines = f.read().splitlines()
    inside, jobs = False, []
    for line in lines:
        if re.match(r"^jobs:\s*$", line):
            inside = True
            continue
        if inside:
            if line and not line.startswith((" ", "\t", "#")):
                break                                   # a new top-level key
            match = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
            if match:
                jobs.append(match.group(1))
    check("the workflow scan found its jobs", len(jobs) >= 5, f"({jobs})")

    for readme in READMES:
        text = _read(readme)
        # Only the marked table: both READMEs are full of tables whose first
        # column is a backticked lowercase name (CLI flags, CSV columns), and a
        # guard that reads all of them measures the wrong thing.
        block = re.search(r"<!-- ci-jobs:start -->(.*?)<!-- ci-jobs:end -->", text, re.S)
        check(f"{readme} carries the marked CI table", block is not None)
        documented = set(re.findall(r"^\| `([a-z0-9_-]+)` \|", block.group(1) if block else "",
                                    re.MULTILINE))
        missing = sorted(set(jobs) - documented)
        extra = sorted(documented - set(jobs))
        check(f"{readme} documents every CI job", not missing, f"(missing: {missing})")
        check(f"{readme} documents no job that no longer exists", not extra,
              f"(stale: {extra})")
