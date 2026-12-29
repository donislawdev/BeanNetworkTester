#!/usr/bin/env python3
"""The addresses of the website's guides, for the help of the window (F1).

    python tools/window_guides.py            writes beantester/window/core/guide_paths.py
    python tools/window_guides.py --check    ends with 1 when that file is out of date

The slugs of the website are translated, so the address of one guide is different in every language, and the
program ships without the website. This writes them into a module: no data file to package, nothing to read at
start. Which guide belongs to which page of the window is decided in ``beantester/window/core/help.py``.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]

import build_site  # noqa: E402

MODULE = os.path.join("beantester", "window", "core", "guide_paths.py")
HEAD = '''"""Where the guides of the website are, in every language of the program.

Written by ``tools/window_guides.py`` from ``site/``. Do not edit: run it again.
"""
# the id of a page in ``site/pages`` -> {a language of the program: its path under ``appinfo.SITE_URL``}
PATHS = {
'''


def paths(root):
    """{page id: {language of the program: its path under the address of the site}}. The languages in small letters, as
    ``i18n.current_language()`` says them: "pt-BR" would lead a person in Brazil to the English page."""
    registry = build_site.load_registry(root)
    named = {lang["code"]: (lang.get("app_language") or lang["code"]).lower() for lang in registry["languages"]}
    program = {name[:-5].lower() for name in os.listdir(os.path.join(root, "lang")) if name.endswith(".json")}
    found = {}
    for page in build_site.load_pages(root, registry):
        if page["output"]:              # the page for an address that does not exist
            continue
        found[page["id"]] = {named[code]: entry["dir_path"] for code, entry in page["languages"].items()
                             if named[code] in program}
    return found


def text(root, wanted):
    """The module, with the guides in ``wanted`` only: nobody can get to the others from the window."""
    found, lines = paths(root), [HEAD]
    for page in sorted(wanted):
        lines.append(f'    "{page}": {{\n')
        lines += [f'        "{code}": "{path}",\n' for code, path in sorted(found[page].items())]
        lines.append("    },\n")
    return "".join([*lines, "}\n"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--check", action="store_true", help="only say whether the module is up to date")
    args = parser.parse_args(argv)
    from beantester.window.core.help import GUIDES
    wanted, path = text(ROOT, set(GUIDES.values()) | {"home"}), os.path.join(ROOT, MODULE)
    try:
        with open(path, encoding="utf-8", newline="") as file:
            now = file.read()
    except FileNotFoundError:
        now = ""
    if now == wanted:
        print(f"{MODULE}: up to date")
        return 0
    if args.check:
        print(f"{MODULE}: out of date, run python tools/window_guides.py", file=sys.stderr)
        return 1
    with open(path, "w", encoding="utf-8", newline="") as file:
        file.write(wanted)
    print(f"{MODULE}: written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
