#!/usr/bin/env python3
"""Build the project website from ``site/`` into a directory of static files.

    python tools/build_site.py                 # -> build/site
    python tools/build_site.py --out _site     # what the Pages workflow uses

Why a generator of our own instead of a static-site generator
-------------------------------------------------------------
The page is a landing surface with a handful of subpages, and every candidate
generator brings a second ecosystem (Node or Ruby) into a repository that ships
one runtime dependency. What we would get in exchange - templating, i18n routing,
asset pipelines - is a few hundred lines here, and what we would pay is a
dependency tree, a second CI cache and a framework that changes its API. The
decisive argument is the other direction: this project keeps only what a machine
enforces, and a site built by our own code is a site the existing pytest suite can
hold to the same conventions as the program (see tests/test_site.py).

What is a single source, and what that buys
-------------------------------------------
* colours come from ``beantester/gui/theme.py``, read with ``ast`` rather than
  imported - so this runs on a Linux runner with no tkinter, and the page cannot
  drift into a second, slightly different dark theme;
* the copyright line comes from ``beantester/appinfo.py``;
* URLs are derived from one ``repo_url``, so the download button cannot point at a
  stale place;
* the version is deliberately NOT printed on the page. ``VERSION.txt`` is the next
  version from the moment the owner bumps it, which is BEFORE that release exists,
  so a page advertising it would offer a download that is not published yet. The
  button points at ``/releases/latest``, which is correct at every moment.

Failure is loud on purpose
--------------------------
Every mistake this thing can make - a missing translation, an empty description, a
placeholder nobody defined, two pages claiming one slug - produces a page that
looks fine and ranks nowhere, and nobody would notice for months. So each one
raises ``SiteError`` instead of falling back to a default. The one thing a builder
must never do is succeed quietly.
"""
import argparse
import ast
import functools
import hashlib
import html
import json
import os
import posixpath
import re
import shutil
import struct
import sys
import types
import unicodedata
from urllib.parse import urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from beantester import (appinfo, cli, exitcodes, fields, filters,  # noqa: E402
                        presets, scenario, settings)
from beantester.window.core import counters, form, questions, tables  # noqa: E402

SITE_DIR = "site"
# What the site's explanations were last checked against (``doc_sources``).
DOC_SOURCES = os.path.join(SITE_DIR, "doc-sources.json")
DEFAULT_OUT = os.path.join("build", "site")
THEME_FILE = os.path.join("beantester", "gui", "theme.py")

# Search engines truncate a title around 60 characters and a description around
# 160. These are the bounds a page has to live inside to be shown whole, and they
# are checked rather than trusted, because "the description got cut in half" is
# invisible from the source.
#
# They are measured in DISPLAY WIDTH (see ``display_width``), not in characters:
# the truncation is by pixels, and a Chinese or Japanese character is as wide as
# two Latin ones. Counting characters would let a Chinese description of 160
# characters through, which a result page shows as barely half of itself. For a
# Latin-script text the two numbers are the same, so nothing else changes.
TITLE_LEN = (15, 65)
DESC_LEN = (50, 160)
# A nav label, not a title: long enough to say what the page is, short enough that
# nine of them fit in a footer without wrapping into a wall.
LINK_LEN = (4, 42)

# A description may say how many scenarios ship. A number typed into prose is a number
# that stops being true the day a file is added - the pages said "seven" while the
# folder held eight - so the count is read from the folder, here and in the page bodies
# (``{{page.scenario_count}}``).
SCENARIO_COUNT_MARKER = "{scenario_count}"

SLUG_RE = re.compile(r"^$|^[a-z0-9]+(?:-[a-z0-9]+)*(?:/[a-z0-9]+(?:-[a-z0-9]+)*)*$")
PLACEHOLDER_RE = re.compile(r"\{\{([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*)\}\}")


class SiteError(Exception):
    """A source file is wrong in a way that would publish a broken page."""


def display_width(text):
    """How many Latin-letter columns ``text`` takes up.

    A full-width character (Chinese, Japanese, Korean) is two, and a combining mark or
    a joiner (the vowel signs of Hindi, the zero-width joiners of Arabic and Hindi) is
    none, because it is drawn on top of the letter before it. The unit the title and
    description bounds are really about. Unicode already classifies every character for
    exactly this purpose (East Asian Width, general category), so nothing here is a list
    somebody has to keep up to date.
    """
    width = 0
    for ch in text:
        if unicodedata.category(ch) in ("Mn", "Me", "Cf"):
            continue
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


class Raw(str):
    """A context value that is already HTML and must not be escaped again.

    Everything else IS escaped: page titles, descriptions and every translated
    string land inside attributes and text nodes, and one apostrophe or ampersand
    in Polish copy would otherwise break the markup around it.
    """


# -- reading the sources -------------------------------------------------------- #

def _read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError as exc:
        raise SiteError("missing file: %s" % path) from exc
    except json.JSONDecodeError as exc:
        raise SiteError("%s is not valid JSON: %s" % (path, exc)) from exc


def _read_text(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError as exc:
        raise SiteError("missing file: %s" % path) from exc


def load_registry(root):
    """``site/site.json``: the one place the address, the languages and the palette
    mapping live. A move to another domain is meant to be one line, here."""
    reg = _read_json(os.path.join(root, SITE_DIR, "site.json"))
    for key in ("base_url", "repo_url", "default_language", "languages", "palette"):
        if not reg.get(key):
            raise SiteError("site.json: '%s' is missing or empty" % key)
    if reg["base_url"].endswith("/"):
        raise SiteError("site.json: base_url must not end with '/' (it is joined with paths)")

    # One code per language, used for THREE things: the directory, the `lang`
    # attribute and `hreflang`. There used to be a separate `html_lang` field
    # holding the same value in both languages, which is a second place for one
    # fact and would have drifted the day somebody edited one of them. The code is
    # the BCP-47 tag (`pt-BR` if it ever comes to that), and tag matching is
    # case-insensitive, so the lower-case directory name is the same tag.
    codes, dirs = [], []
    for lang in reg["languages"]:
        for key in ("code", "name", "dir"):
            if key not in lang:
                raise SiteError("site.json: language %r has no '%s'" % (lang, key))
        codes.append(lang["code"])
        dirs.append(lang["dir"])
    if len(set(codes)) != len(codes):
        raise SiteError("site.json: duplicate language code in %s" % codes)
    if len(set(dirs)) != len(dirs):
        raise SiteError("site.json: two languages share one directory in %s" % dirs)
    for lang in reg["languages"]:
        if lang.get("direction", "ltr") not in ("ltr", "rtl"):
            raise SiteError("site.json: language %r has direction %r (ltr or rtl)"
                            % (lang["code"], lang.get("direction")))
        declared = lang.get("app_language", "")
        if not isinstance(declared, str) or not re.fullmatch(r"[a-z]*", declared):
            raise SiteError("site.json: language %r has app_language %r, which is not a "
                            "lang/<code>.json name" % (lang["code"], declared))
    if reg["default_language"] not in codes:
        raise SiteError("site.json: default_language %r is not one of %s"
                        % (reg["default_language"], codes))
    if dict(zip(codes, dirs, strict=True))[reg["default_language"]] != "":
        raise SiteError("site.json: the default language must live at the root (dir \"\")")
    _check_articles(reg.get("articles", []), codes)
    return reg


def _check_articles(articles, codes):
    """Each article a published page can link: every field, an https address, a language."""
    for article in articles:
        for key in ("title", "site", "language", "url"):
            if not isinstance(article.get(key), str) or not article[key].strip():
                raise SiteError("site.json: article %r has no '%s'" % (article, key))
        parts = urlsplit(article["url"])
        if parts.scheme != "https" or not parts.netloc:
            raise SiteError("site.json: article %r is not an https:// address" % article["url"])
        if article["language"] not in codes:
            raise SiteError("site.json: article %r is in %r, which is not one of %s"
                            % (article["url"], article["language"], codes))


def language_codes(registry):
    return [lang["code"] for lang in registry["languages"]]


def _program_file(root, name):
    return os.path.join(root, "lang", "%s.json" % name)


def program_language(root, registry, code):
    """Which of the PROGRAM's language files names things on this language's pages.

    A page says "pick the profile X" and "fill in the field Y", and the reader has to
    find X and Y on screen, so the names come from the language the program itself
    would show that reader. That is ``lang/<code>.json``, except that

    * a site language may name its program file (``app_language`` in ``site.json``),
      because the two codes need not match: this site says ``zh-Hans`` for Simplified
      Chinese while the program's file is ``lang/zh.json``;
    * a language the program has no file for is answered in the default language,
      exactly as the program answers it at runtime ("English is the fallback"). A
      reader of the Arabic pages really does see an English window, and a page that
      quoted Arabic names would send them looking for words that are not there. The day
      a file is added the pages follow with no edit - which is why ``pages.yml``
      watches ``lang/**``.

    A DECLARED ``app_language`` whose file is missing is an error, not a fallback: that
    is a typo, and a typo that silently publishes English names is the quiet failure
    this builder exists to refuse.
    """
    declared = _language(registry, code).get("app_language")
    if declared:
        if not os.path.isfile(_program_file(root, declared)):
            raise SiteError("site.json: language %r takes its program strings from "
                            "lang/%s.json, which is not there" % (code, declared))
        return declared
    if os.path.isfile(_program_file(root, code)):
        return code
    default = registry["default_language"]
    return _language(registry, default).get("app_language") or default


def program_string_notes(root, registry):
    """One line per language whose pages quote the program in another language.

    The fallback above is deliberate, but a build that did it without a word would be
    the quiet success the rest of this file refuses, so the command line says it.
    """
    default = registry["default_language"]
    notes = []
    for code in language_codes(registry):
        used = program_language(root, registry, code)
        if code != default and used == program_language(root, registry, default):
            notes.append("%s: no lang/%s.json yet, so its pages name the program's profiles "
                         "and settings as the %s window does" % (code, code, default))
    return notes


def palette(root, mapping):
    """CSS custom properties read out of ``theme.py`` WITHOUT importing it.

    Importing would pull in tkinter, which the Linux runner does not need to have,
    and would make a website build depend on the GUI stack. Parsing also has to
    handle the shape the file really uses: ``FG, MUT = "#e4e6eb", "#9aa0aa"`` is a
    tuple assignment, and a parser that only understood ``NAME = value`` would
    silently miss five of the eleven colours (verified against theme.py, which
    declares FG/MUT and ACC/OK/WARN that way).

    A name that is no longer in theme.py raises. The alternative - falling back to
    a literal - is how a renamed constant turns into two dark themes nobody
    compared.
    """
    tree = ast.parse(_read_text(os.path.join(root, THEME_FILE)))
    found = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target, value = node.targets[0], node.value
        if isinstance(target, ast.Name) and isinstance(value, ast.Constant):
            found[target.id] = value.value
        elif isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple):
            # `a, b = 1, 2, 3` parses, so the two sides may differ in length:
            # read the pairs that exist rather than raising on the rest.
            for name, item in zip(target.elts, value.elts, strict=False):
                if isinstance(name, ast.Name) and isinstance(item, ast.Constant):
                    found[name.id] = item.value

    out = {}
    for var, name in mapping.items():
        if name not in found:
            raise SiteError("theme.py no longer declares %r (mapped to %s in site.json)"
                            % (name, var))
        colour = found[name]
        if not (isinstance(colour, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", colour)):
            raise SiteError("theme.py: %s is %r, which is not a 6-digit colour" % (name, colour))
        out[var] = colour
    return out


def load_i18n(root, codes, default_code):
    """One file per language, flat dotted keys, exactly like ``lang/*.json``.

    The same three rules the program's own i18n test enforces (convention 9):
    identical key sets, no empty text, and the default language never leaves a key
    as its own translation. A half-translated page is worse than an untranslated
    one, because it looks finished.
    """
    texts = {}
    for code in codes:
        data = _read_json(os.path.join(root, SITE_DIR, "i18n", "%s.json" % code))
        meta = data.pop("_meta", None)
        if not isinstance(meta, dict) or meta.get("code") != code:
            raise SiteError("i18n/%s.json: _meta must declare {\"code\": \"%s\", \"name\": ...}"
                            % (code, code))
        texts[code] = data

    reference = set(texts[default_code])
    for code, data in texts.items():
        missing = sorted(reference - set(data))
        extra = sorted(set(data) - reference)
        if missing or extra:
            raise SiteError("i18n/%s.json: key sets differ from %s (missing: %s, extra: %s)"
                            % (code, default_code, missing[:5], extra[:5]))
        for key, value in sorted(data.items()):
            if not isinstance(value, str) or not value.strip():
                raise SiteError("i18n/%s.json: %r has no text" % (code, key))
        if code == default_code:
            same = sorted(k for k, v in data.items() if v == k)
            if same:
                raise SiteError("i18n/%s.json: %s left as its own key" % (code, same[:5]))
    return texts


def load_app_strings(root, code):
    """The PROGRAM's own language file, exposed to the pages as ``app.<key>``.

    The site names things the reader will see on screen - field labels, preset names -
    and those strings live in ``lang/<code>.json``, which is where the program itself
    reads them. Writing them out by hand got three preset names and two field labels
    wrong on the first attempt, in a way nothing could catch: the prose read
    perfectly, and only a comparison against the language file found it. A guide that
    tells somebody to fill in a field that does not exist under that name is worse
    than no guide.

    Trailing colons are stripped for the same reason ``i18n.field_name`` strips them:
    a label is written to sit in front of an input, and a sentence quoting it is not a
    form (convention 17a). Every colon a window writes, the full-width one included.

    A missing key raises through ``render``, so a renamed string breaks the build
    instead of quietly publishing yesterday's name.
    """
    data = _read_json(os.path.join(root, "lang", "%s.json" % code))
    out = {}
    for key, value in data.items():
        if key == "_meta" or not isinstance(value, str):
            continue
        out["app." + key] = _program_label(value) if value.endswith(tuple(_LABEL_COLONS)) else value
    if not out:
        raise SiteError("lang/%s.json holds no strings" % code)
    return out


def load_pages(root, registry):
    """Every page directory under ``site/pages/``, with its metadata and bodies.

    A page exists in EVERY declared language or the build fails. Adding a language
    is meant to be a directory of files, and the honest moment to find out that a
    translation is missing is here, not in a search result.

    Two declared exceptions, both data rather than a magic page name:
    * ``output`` writes the page to one exact path (``404.html``, which is the file
      GitHub Pages serves for a miss) in the default language only. Pages serves one
      error document per site, so a translated set of them would be dead weight.
    * ``noindex`` keeps the page out of the sitemap and gives it a robots meta
      instead of a canonical. An error page that advertises itself as a destination
      is an error page in search results.
    """
    base = os.path.join(root, SITE_DIR, "pages")
    if not os.path.isdir(base):
        raise SiteError("no page directory: %s" % base)

    pages, seen = [], {}
    for page_id in sorted(os.listdir(base)):
        page_dir = os.path.join(base, page_id)
        if not os.path.isdir(page_dir):
            continue
        meta = _read_json(os.path.join(page_dir, "page.json"))
        if meta.get("id") != page_id:
            raise SiteError("pages/%s/page.json: 'id' must be %r, not %r"
                            % (page_id, page_id, meta.get("id")))
        if meta.get("schema") not in (None, "software_application"):
            raise SiteError("pages/%s/page.json: unknown schema %r "
                            "(the only kind today is 'software_application')"
                            % (page_id, meta.get("schema")))
        codes = ([registry["default_language"]] if meta.get("output")
                 else language_codes(registry))
        per_lang = meta.get("languages") or {}
        missing = [c for c in codes if c not in per_lang]
        if missing:
            raise SiteError("pages/%s: no metadata for language(s) %s" % (page_id, missing))
        if meta.get("output") and sorted(per_lang) != codes:
            raise SiteError("pages/%s: a page with 'output' is written once, in %s only, "
                            "so it must declare exactly that language (declares %s)"
                            % (page_id, codes[0], sorted(per_lang)))

        page = {"id": page_id, "order": meta.get("order", 999), "languages": {},
                "output": meta.get("output"), "noindex": bool(meta.get("noindex")),
                "schema": meta.get("schema"), "codes": codes}
        for code in codes:
            entry = per_lang[code]
            slug = entry.get("slug", None)
            title = (entry.get("title") or "").strip()
            description = (entry.get("description") or "").strip()
            if SCENARIO_COUNT_MARKER in description:
                description = description.replace(SCENARIO_COUNT_MARKER,
                                                  str(len(scenario_files(root))))
            link_text = (entry.get("link_text") or "").strip()
            if slug is None or not SLUG_RE.match(slug):
                raise SiteError("pages/%s [%s]: %r is not a valid slug "
                                "(lower case, digits and '-', '/' between segments)"
                                % (page_id, code, slug))
            if not TITLE_LEN[0] <= display_width(title) <= TITLE_LEN[1]:
                raise SiteError("pages/%s [%s]: the title is %d columns wide, allowed %d..%d"
                                % (page_id, code, display_width(title), *TITLE_LEN))
            if not DESC_LEN[0] <= display_width(description) <= DESC_LEN[1]:
                raise SiteError("pages/%s [%s]: the description is %d columns wide, "
                                "allowed %d..%d"
                                % (page_id, code, display_width(description), *DESC_LEN))
            if not LINK_LEN[0] <= display_width(link_text) <= LINK_LEN[1]:
                raise SiteError("pages/%s [%s]: link_text is %d columns wide, allowed %d..%d "
                                "(it is a nav label, not a title)"
                                % (page_id, code, display_width(link_text), *LINK_LEN))

            lang = _language(registry, code)
            if page["output"]:
                # Written to one exact file at the root, so it owns no directory and
                # cannot collide with a page that does.
                dir_path = ""
            else:
                dir_path = posixpath.join(lang["dir"], slug).strip("/")
                if dir_path in seen:
                    raise SiteError("pages/%s [%s]: '%s' is already taken by %s"
                                    % (page_id, code, dir_path or "/", seen[dir_path]))
                seen[dir_path] = "%s [%s]" % (page_id, code)

            page["languages"][code] = {
                "slug": slug, "title": title, "description": description,
                "link_text": link_text,
                "dir_path": dir_path,
                "body": _read_text(os.path.join(page_dir, "%s.html" % code)),
            }
        pages.append(page)

    if not pages:
        raise SiteError("site/pages/ holds no pages")
    return sorted(pages, key=lambda p: (p["order"], p["id"]))


def _language(registry, code):
    for lang in registry["languages"]:
        if lang["code"] == code:
            return lang
    raise SiteError("no language %r in site.json" % code)


# -- rendering ------------------------------------------------------------------ #

def render(text, context, where):
    """Substitute ``{{dotted.key}}`` from ``context``. An unknown key is an error.

    A templating engine that leaves an unresolved placeholder on the page, or
    quietly replaces it with an empty string, publishes the mistake. There is no
    silent mode here on purpose.
    """
    missing = []

    def one(match):
        key = match.group(1)
        if key not in context:
            missing.append(key)
            return match.group(0)
        value = context[key]
        return value if isinstance(value, Raw) else html.escape(str(value), quote=True)

    out = PLACEHOLDER_RE.sub(one, text)
    if missing:
        raise SiteError("%s: nothing defines %s" % (where, sorted(set(missing))))
    return out


def _merge(context, extra, where):
    """Add keys, refusing to shadow one that already exists.

    Silent shadowing is how a translated string starts being overwritten by a
    computed value that happens to share its name, and the page still renders.
    """
    for key, value in extra.items():
        if key in context:
            raise SiteError("%s: %r is defined twice" % (where, key))
        context[key] = value
    return context


def _absolute(base_url, dir_path):
    """The public address of a page directory, with the trailing slash Pages serves."""
    return "%s/%s" % (base_url, dir_path + "/" if dir_path else "")


def _root_prefix(registry):
    """Path prefix for a document that can be served from ANY address.

    Everything else on this site uses relative references, which keeps the output
    working under a domain root and under a project path alike. The error document
    cannot: GitHub Pages returns ``404.html`` AT the address that missed, without
    redirecting, so a relative reference resolves against the missing path. A miss at
    ``/pl/x/y/`` would look for ``/pl/x/y/assets/style.css`` and render the error page
    with no styling, and its "home" button would point back at the address that had
    just failed - the page would be broken exactly when it is used.

    Taken from the configured address rather than hard-coded to "/", so a deployment
    under a project path keeps working.
    """
    path = urlsplit(registry["base_url"]).path.rstrip("/")
    return (path + "/") if path else "/"


def asset_source(registry, root, target):
    """The repository file that produces an output asset, or a loud failure.

    ``og_image`` names a path on the SITE (``assets/og-image.png``), while the file lives
    somewhere else in the repository (``docs/og-image.png``), and the asset list is what ties
    the two together. Looking it up instead of guessing means an ``og:image`` that
    names a file nothing produces fails the build rather than the card: a social
    preview pointing at a 404 is invisible until somebody shares the link.
    """
    for asset in registry.get("assets", []):
        if asset["target"] == target:
            path = os.path.join(root, asset["source"].replace("/", os.sep))
            if not os.path.isfile(path):
                # Reached before the copy step, so it has to say the same thing that
                # step would: a missing source is a missing source, not an OSError
                # from whoever happened to open it first.
                raise SiteError("site.json lists an asset that is not there: %s"
                                % asset["source"])
            return path
    raise SiteError("site.json: og_image is %r, which no entry in 'assets' produces "
                    "(so the card would point at a missing file)" % target)


def _png_size(path):
    """(width, height) from a PNG header, or None for anything else.

    Social cards render faster when the dimensions arrive with the tag, and the file
    itself is the only honest source for them - a number typed into a registry beside
    the image is a number that stops being true when the image is replaced.
    """
    with open(path, "rb") as handle:
        head = handle.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def head_meta(page, code, registry, texts, description, root, home):
    """Canonical, hreflang, social cards and structured data, as HTML.

    Composed here and not in the template because the set differs per page and the
    template language has no conditionals - and because every one of these is a
    claim a test can then read back out of the output.

    Two decisions worth keeping straight:
    * ``hreflang`` is emitted for EVERY language including this one, which is what
      makes the annotations reciprocal - Google ignores a set where a version does
      not list itself. Exactly one ``x-default``, pointing at the default language.
    * a page marked ``noindex`` (the 404) gets that and nothing else. A canonical or
      an alternate on an error page tells a crawler the error page is a destination.
    """
    entry = page["languages"][code]
    base = registry["base_url"]
    if page.get("noindex"):
        return Raw('<meta name="robots" content="noindex">')

    canonical = _absolute(base, entry["dir_path"])
    lines = ['<link rel="canonical" href="%s">' % html.escape(canonical, quote=True)]
    for lang in registry["languages"]:
        target = _absolute(base, page["languages"][lang["code"]]["dir_path"])
        lines.append('<link rel="alternate" hreflang="%s" href="%s">'
                     % (html.escape(lang["code"], quote=True),
                        html.escape(target, quote=True)))
    default_url = _absolute(base, page["languages"][registry["default_language"]]["dir_path"])
    lines.append('<link rel="alternate" hreflang="x-default" href="%s">'
                 % html.escape(default_url, quote=True))

    # The image is a 1200x630 banner (docs/og-image.png), which is what
    # `summary_large_image` wants. The card type and the image come as a pair: that
    # card cropped a square icon, and `summary` shrinks a banner to a thumbnail, so
    # replacing the image means checking this line (a test compares the two).
    image = "%s/%s" % (base, registry["og_image"].lstrip("/"))
    size = _png_size(asset_source(registry, root, registry["og_image"]))
    lang = _language(registry, code)
    social = [("og:type", "website"), ("og:site_name", texts[code]["site.name"]),
              ("og:title", entry["title"]), ("og:description", description),
              ("og:url", canonical), ("og:image", image),
              ("og:locale", lang.get("og_locale", code)),
              ("og:image:alt", texts[code]["og.image_alt"])]
    if size:
        social += [("og:image:width", size[0]), ("og:image:height", size[1])]
    social += [("og:locale:alternate", other.get("og_locale", other["code"]))
               for other in registry["languages"] if other["code"] != code]
    for prop, value in social:
        lines.append('<meta property="%s" content="%s">'
                     % (prop, html.escape(str(value), quote=True)))
    for name, value in (("twitter:card", "summary_large_image"),
                        ("twitter:title", entry["title"]),
                        ("twitter:description", description), ("twitter:image", image),
                        ("twitter:image:alt", texts[code]["og.image_alt"])):
        lines.append('<meta name="%s" content="%s">'
                     % (name, html.escape(str(value), quote=True)))

    if page.get("schema") == "software_application":
        lines.append(_software_json_ld(registry, texts[code], canonical, description, code))
    if page["id"] != home["id"]:
        lines.append(_breadcrumb_json_ld(registry, page, home, code, canonical))
    return Raw("\n".join(lines))


def _breadcrumb_json_ld(registry, page, home, code, canonical):
    """The trail from the home page to this one.

    Added after MEASURING the built output, which found every guide carrying no
    structured data at all. The idea had been dismissed once with "nine flat pages
    have no hierarchy", and that was wrong: home -> page IS the hierarchy, it is the
    trail a search result shows in place of a raw URL, and it costs one generated
    block per page.

    Built from the registry, so the names are the same labels the navigation uses and
    a renamed page cannot leave a stale trail behind.
    """
    base = registry["base_url"]
    data = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1,
             "name": home["languages"][code]["link_text"],
             "item": _absolute(base, home["languages"][code]["dir_path"])},
            {"@type": "ListItem", "position": 2,
             "name": page["languages"][code]["link_text"],
             "item": canonical},
        ],
    }
    body = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    return '<script type="application/ld+json">\n%s\n</script>' % body.replace("<", "\\u003c")


def _software_json_ld(registry, texts, canonical, description, code):
    """``SoftwareApplication``, honestly: no rating, and no version.

    Google's rich result for a software app needs ``aggregateRating`` or ``review``.
    This project has neither - there is no rating to report - and inventing one
    would be a fabricated review, so the markup describes the application and does
    not become rich-result eligible. That is a deliberate trade, and the test
    ``test_the_structured_data_invents_neither_a_rating_nor_a_version`` keeps a
    later session from "fixing" it with a number nobody gave us.

    ``softwareVersion`` is left out for the same reason the page does not print a
    version: VERSION.txt names the next release from the moment it is bumped, which
    is before that release exists.
    """
    software = registry.get("software") or {}
    data = {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "applicationCategory": software.get("application_category", "DeveloperApplication"),
        "author": {"@type": "Person", "name": appinfo.AUTHOR},
        "description": description,
        "downloadUrl": "%s/releases/latest" % registry["repo_url"].rstrip("/"),
        "featureList": [texts["feature.%s.name" % name] for name in registry.get("features", [])],
        "inLanguage": code,
        "isAccessibleForFree": True,
        "license": software.get("license_url", ""),
        "name": texts["site.name"],
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        "operatingSystem": software.get("operating_system", ""),
        "url": canonical,
    }
    # `</script>` inside the block would end the element early, so the one character
    # that can do that is escaped. sort_keys keeps two builds byte-identical.
    body = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    return '<script type="application/ld+json">\n%s\n</script>' % body.replace("<", "\\u003c")


def sitemap(pages, registry):
    """Every indexable page, and NOTHING else in the file.

    🔴 The first version carried the language alternates as ``xhtml:link`` elements,
    the form Google documents, and it made the file **fail XSD validation**. The
    mechanism, read out of the official schema rather than guessed: ``tUrl`` ends with

        <xsd:any namespace="##other" ... processContents="strict"/>

    and *strict* means a validator has to resolve a schema for the foreign element.
    Nothing imports an XHTML schema there, so every XSD validator rejects the
    document while Google accepts it. A file that a validator calls broken is a
    signal we cannot tell apart from a real fault, which is worse than no signal.

    Removing them costs nothing, and that is the point: the reciprocal ``hreflang``
    set already sits in the ``<head>`` of every page, and Google asks for ONE of the
    three methods, not all of them. This file is now a plain list of addresses that
    validates strictly.

    No ``lastmod`` either: it would need a clock, two builds would stop being
    byte-identical, and a date that is not the real date of a change is worse than
    none.
    """
    base = registry["base_url"]
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for page in pages:
        if page.get("noindex") or page.get("output"):
            continue
        for code in language_codes(registry):
            out.append("  <url>")
            out.append("    <loc>%s</loc>"
                       % html.escape(_absolute(base, page["languages"][code]["dir_path"])))
            out.append("  </url>")
    out.append("</urlset>")
    return "\n".join(out) + "\n"


def llms_txt(pages, registry, code, texts, app):
    """``/llms.txt``: the site in Markdown, for something reading it without eyes.

    Checked before adding it (2026-08-11, llmstxt.org): it is a proposal rather than a
    W3C standard, at version 2 since August 2026, published by OpenAI, Anthropic and
    Google for their own documentation, generated by Mintlify, GitBook, WordPress and
    Wix, audited by Chrome's Lighthouse, and used by thousands of sites. So: a
    convention with real adoption, not a standard - worth one generated file, not
    worth restructuring anything for.

    Why it earns its place here in particular: people ask an assistant which tool to
    use, and an assistant answering that question has to extract what this program is,
    what it costs, what it runs on and where to get it. A page built for a person
    buries those facts in prose between a navigation bar and a footer. This file states
    them once, in the order that matters, with a link per page - and it is generated
    from the same registry as the pages, so it cannot describe a site that no longer
    exists.
    """
    base = registry["base_url"]
    lines = ["# %s" % texts["site.name"], "",
             "> %s" % texts["llms.summary"], "",
             texts["llms.note"], "",
             "## %s" % texts["features.heading"], ""]
    lines += ["- **%s**: %s" % (name, text) for name, text in feature_texts(registry, texts, app)]
    lines += ["", "## %s" % texts["llms.pages"], ""]
    for page in pages:
        if page.get("noindex") or page.get("output") or code not in page["languages"]:
            continue
        entry = page["languages"][code]
        lines.append("- [%s](%s): %s" % (entry["link_text"],
                                         _absolute(base, entry["dir_path"]),
                                         entry["description"]))
    lines += ["", "## %s" % texts["llms.source"], "",
              "- [%s](%s)" % (texts["nav.source"], registry["repo_url"]),
              "- [%s](%s)" % (texts["cta.download"],
                              "%s/releases/latest" % registry["repo_url"].rstrip("/")),
              ""]
    return "\n".join(lines)


def robots(registry):
    """Open to everything, and it names the sitemap.

    There is nothing here worth hiding, and the one line that earns its place is the
    sitemap pointer: it is the only way a crawler finds the file without being told
    in Search Console.
    """
    return ("User-agent: *\n"
            "Allow: /\n"
            "\n"
            "Sitemap: %s/sitemap.xml\n" % registry["base_url"])


def _asset_prefix(dir_path):
    depth = len([part for part in dir_path.split("/") if part])
    return "../" * depth


@functools.lru_cache(maxsize=None)
def _relative_url(from_dir, to_dir):
    """A relative link between two page directories, always ending in '/'.

    Relative rather than root-absolute so the same output works under a domain root
    AND under a project path like /BeanNetworkTester/ - the fallback we may need if
    the custom domain is ever dropped.
    """
    rel = posixpath.relpath(to_dir or ".", from_dir or ".")
    if rel == ".":
        return "./"
    return rel if rel.endswith("/") else rel + "/"


def page_links(pages, current, code, css_class, root_prefix=None):
    """Links to the site's other pages, as HTML - the footer's list, and only there.

    Generated from the page registry for the same reason the language row is: a
    hand-written list is a list that forgets the page added after it. This is also
    what keeps a page from becoming an orphan - a page nothing links to is a page a
    crawler reaches only through the sitemap, and a reader never.

    The list is not repeated inside a page's text. Every guide used to end with it,
    so each page carried the same links as content; the sister sites built the same
    way keep it in the footer and are indexed, and this one was not (2026-10-19).
    ``tests/test_site.py::test_the_list_of_every_page_stays_out_of_the_page_text``.

    ``root_prefix`` exists for the error document, and it is not a detail: 404.html is
    served AT the address that missed, so a relative link from it resolves against a
    path that does not exist. The stylesheet was fixed for this once already, and this
    list reintroduced the same bug by another route until the guard from that fix
    caught it. Anything that can be served from an unknown address addresses the site
    from its root.
    """
    here = current["languages"][code]["dir_path"]
    items = []
    for page in pages:
        if page["output"] or page["id"] == current["id"]:
            continue
        entry = page["languages"][code]
        if root_prefix is not None:
            href = root_prefix + (entry["dir_path"] + "/" if entry["dir_path"] else "")
        else:
            href = _relative_url(here, entry["dir_path"])
        items.append('<li><a href="%s">%s</a></li>'
                     % (html.escape(href, quote=True),
                        html.escape(entry["link_text"], quote=True)))
    if not items:
        return Raw("")
    return Raw('<ul class="%s">%s</ul>' % (css_class, "".join(items)))


def language_switcher(page, current_code, registry, label):
    """The language row in the header, as HTML.

    Built here rather than in the template because the template language has no
    loops, and a hand-written row would go stale the moment a third language is
    added - which is exactly the drift this project keeps losing to.

    A page that exists in one language only (the 404) gets no row at all. Offering a
    language this page does not have would be a link to a miss, from the page that
    exists because of a miss.
    """
    if len(page["codes"]) < 2:
        return Raw("")
    parts = []
    here = page["languages"][current_code]["dir_path"]
    for lang in registry["languages"]:
        code = lang["code"]
        if code not in page["languages"]:
            continue
        name = html.escape(lang["name"], quote=True)
        if code == current_code:
            parts.append('<span aria-current="page" lang="%s">%s</span>'
                         % (html.escape(code, quote=True), name))
        else:
            target = page["languages"][code]["dir_path"]
            parts.append('<a href="%s" hreflang="%s" lang="%s">%s</a>'
                         % (html.escape(_relative_url(here, target), quote=True),
                            html.escape(code, quote=True),
                            html.escape(code, quote=True), name))
    # Twenty-odd names in a row would fill the header, so the row folds into a native
    # <details> menu: no script, keyboard and screen reader behaviour for free, and every
    # link stays in the markup, where a crawler reads it whether the menu is open or not.
    current_name = next(l["name"] for l in registry["languages"] if l["code"] == current_code)
    return Raw('<details class="langmenu"><summary>%s: <span lang="%s">%s</span></summary>'
               '<span class="langs" role="group" aria-label="%s">%s</span></details>'
               % (html.escape(label, quote=True), html.escape(current_code, quote=True),
                  html.escape(current_name, quote=True), html.escape(label, quote=True),
                  "".join(parts)))


def language_homes(registry, home, skip, label, prefix):
    """The home page of every language except ``skip``, as a row of links.

    For the one page that has no language row of its own: the error document is written
    once, in the default language, so a reader who followed a dead link from a German or
    a Japanese page lands on English text with nothing to say where the rest of the site
    is. Every one of these addresses exists (they are the home pages), so it is not the
    link to a miss that ``language_switcher`` refuses to offer.

    ``prefix`` is the site root and not a relative path, for the reason ``page_links``
    gives: this document is served at whatever address missed.
    """
    parts = []
    for lang in registry["languages"]:
        code = lang["code"]
        if code == skip:
            continue
        dir_path = home["languages"][code]["dir_path"]
        parts.append('<a href="%s" hreflang="%s" lang="%s">%s</a>'
                     % (html.escape(prefix + (dir_path + "/" if dir_path else ""), quote=True),
                        html.escape(code, quote=True), html.escape(code, quote=True),
                        html.escape(lang["name"], quote=True)))
    if not parts:
        return Raw("")
    return Raw('<span class="langs" role="group" aria-label="%s">%s</span>'
               % (html.escape(label, quote=True), "".join(parts)))


def _cell(value, unit=""):
    """A number for a reference table: zero reads as "not set", not as "0"."""
    if value in (0, 0.0, None, ""):
        return "-"
    text = ("%g" % value) if isinstance(value, (int, float)) else str(value)
    return "%s %s" % (text, unit) if unit else text


def preset_table(app, texts):
    """Every shipped profile with the numbers it really sets, from ``presets.PRESETS``.

    This is the kind of table that exists on a site as a hand-typed copy and is wrong
    within two releases. Generated, it is worth more than that: it is the only place a
    reader can compare all seventeen profiles at once, and it cannot disagree with the
    program. Column heads come from the program's own field labels, so they match the
    window a reader is looking at.
    """
    heads = [texts["table.preset"], *(_program_label(app["app." + name]) for name in (
        "fields.loss", "win.link.loss_burst", "fields.latency", "fields.jitter",
        "win.link.download", "win.link.upload"))]
    rows = ["<tr>%s</tr>" % "".join("<th>%s</th>" % html.escape(h, quote=True) for h in heads)]
    for key, values in presets.PRESETS.items():
        # The run length sits next to the loss it shapes, and it is here rather
        # than left out with the other advanced fields for one reason: without it
        # the loss column means two different things from row to row, and a reader
        # comparing "2%" against "2%" has no way to see that one of them arrives
        # in runs. A column that changes meaning silently is worse than a wider table.
        cells = [html.escape(app["app." + key], quote=True),
                 _cell(values.get("loss"), "%"), _cell(values.get("loss_burst")),
                 _cell(values.get("lat"), "ms"),
                 _cell(values.get("jit"), "ms"), _cell(values.get("down"), "KB/s"),
                 _cell(values.get("up"), "KB/s")]
        rows.append("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in cells))
    return Raw("<table>%s</table>" % "".join(rows))


def _number(value):
    """A number as a reader writes it: ``10000000``, not the ``1e+07`` of ``%g``."""
    return "%d" % value if float(value).is_integer() else "%g" % value


# The window puts a colon after a field's label; a heading does not take one. The
# second is the full-width colon of the Chinese window.
_LABEL_COLONS = ":" + chr(0xFF1A)


def _program_label(text):
    return text.rstrip().rstrip(_LABEL_COLONS).rstrip()


def plain_sentence(texts, key, app):
    """A site sentence with the program's own words put in, as plain text.

    A sentence may name a button or a part of the window through ``{{app.<key>}}``,
    the same placeholder the page bodies use, so a page names the button its reader
    will find on screen, which is the English one in a language the program does not
    speak. A placeholder the program does not have is an error, not a blank.
    """
    if key not in texts:
        raise SiteError("the site has no sentence %r: add it to every site/i18n/*.json" % key)

    def program_word(match):
        name = match.group(1)
        if not name.startswith("app.") or name not in app:
            raise SiteError("%r names %r, which the program has no text for" % (key, name))
        return app[name]
    return PLACEHOLDER_RE.sub(program_word, texts[key])


def explained(texts, key, app):
    """``plain_sentence`` as HTML."""
    return html.escape(plain_sentence(texts, key, app), quote=True)


def feature_texts(registry, texts, app):
    """Everything the program can do, as ``(name, sentence)`` in plain text.

    One list behind three outputs: the home page, its structured data and ``llms.txt``.
    ``site.json`` gives the order, the language files give the words. The English words are
    the README's "What it can do", which a test compares.
    """
    features = registry.get("features", [])
    known = {"feature.%s.%s" % (name, part) for name in features for part in ("name", "text")}
    stray = sorted(key for key in texts if key.startswith("feature.") and key not in known)
    if stray:
        raise SiteError("site.json lists no feature for %s" % stray[:5])
    return [(plain_sentence(texts, "feature.%s.name" % name, app),
             plain_sentence(texts, "feature.%s.text" % name, app)) for name in features]


def feature_list(registry, texts, app):
    """``feature_texts`` as an HTML list.

    No links to the guides: with them the home page linked most of the site from its text,
    which is the footer's job (a test holds the line). The sentence is a paragraph of its
    own, so whatever reads the page without its stylesheet still gets two lines.
    """
    return Raw('<ul class="features">%s</ul>' % "".join(
        "<li><strong>%s</strong><p>%s</p></li>" % (html.escape(name, quote=True), html.escape(text, quote=True))
        for name, text in feature_texts(registry, texts, app)))


def _setting_values(field, app, texts, syntax_url=""):
    """What a setting accepts, read from the registry it is validated against; an
    expression links to the page that explains the syntax, when there is one."""
    kind = field.kind
    words = {fields.BOOL: "ref.switch", fields.SCHEDULE: "ref.schedule",
             fields.SEED: "ref.seed", fields.CHOICE: "ref.choice"}
    if kind in words:
        return explained(texts, words[kind], app)
    unit = app.get("app." + field.unit_key, field.unit) if field.unit_key else field.unit
    bounds = field.bounds
    span = "%s - %s" % (_number(bounds[0]), _number(bounds[1])) if bounds else ""
    parts = [html.escape(p, quote=True) for p in (unit, span) if p]
    if kind == fields.EXPR:
        words = explained(texts, "ref.expression", app)
        if syntax_url:
            words = '<a href="%s">%s</a>' % (html.escape(syntax_url, quote=True), words)
        parts.insert(0, words)
    return ", ".join(parts)


def _setting_default(field, app, texts):
    """The default when it is something other than "off", or ``""``."""
    value = settings.DEFAULT_SETTINGS.get(field.key)
    if value in (None, "", False, 0, -1):
        return ""
    if isinstance(value, str):
        shown = "<code>%s</code>" % html.escape(value, quote=True)
    else:
        unit = app.get("app." + field.unit_key, field.unit) if field.unit_key else field.unit
        shown = html.escape(" ".join(p for p in (_number(value), unit) if p), quote=True)
    return explained(texts, "ref.default", app).replace("{value}", shown)


def _setting_when(field, app, texts):
    """When a change reaches a session that is running, from the registry's flags."""
    if field.ui_only:
        return explained(texts, "ref.when.view", app)
    if field.start_only:
        return explained(texts, "ref.when.start", app)
    return explained(texts, "ref.when.live", app)


def _setting_choices(field, app):
    """The values of a dropdown, each with the words the window shows for it."""
    if field.key != "filter":
        raise SiteError("no list of values for the dropdown %r: teach settings_reference "
                        "where its choices live" % field.key)
    items = ["<li><code>%s</code> %s</li>" % (html.escape(key, quote=True),
                                              html.escape(app["app." + label], quote=True))
             for key, label, _ in filters.FILTER_DEFS]
    return '<ul class="choices">%s</ul>' % "".join(items)


def _link_settings():
    """The settings of the card with the link's own table, as a reader meets them: the
    values for both directions, the switch that splits them, then those of uploads."""
    rows = questions.all_link_rows()
    speed = questions.LINK_FIRST[0]
    return [*speed[:2], *(down for down, *_ in rows if down not in speed), "asym",
            *(up for _down, up, *_ in rows if up and up not in speed)]


def setting_name(key, app):
    """What the window calls a setting. Where one row or one question stands for two
    settings, both parts: "Latency: Upload", "Cut off: The internet"."""
    def said(name):
        return _program_label(app["app." + name])
    for one in questions.ONE_OF.values():
        if key in dict(one.choices):
            return "%s: %s" % (said(one.title), said(dict(one.choices)[key]))
    down, up = questions.LINK_FIRST[0][:2]
    for one, other, name, _about in questions.all_link_rows():
        if key == other or key == down:
            return "%s: %s" % (said(name), said("win.link.upload" if key == other else "win.link.download"))
        if key == one:
            return said(name)
    return said(form.FIELDS[key].label)


def window_cards(root):
    """``[(id, title, where, [settings])]``: the cards of the window that hold settings, in
    its own order, with the words that lead to each: the page and its tab."""
    cards = []
    for tab in questions.TABS:
        for section in tab.sections:
            if section == "link":
                keys, title = _link_settings(), "win.card.link"
            elif section in questions.SHAPED:
                continue
            else:
                keys = [key for item in questions.section_items(section) for key in questions.item_keys(item)]
                title = questions.CARDS[section][0]
            cards.append((section, title, ("win.page.simulation", tab.title), keys))
    for title, names in _literal(root, SETTINGS_PAGE, "CARDS"):
        keys = [name for name in names if name in fields.FIELDS]
        if keys:
            cards.append((keys[0], title, ("buttons.settings", "win.set.general"), keys))
    return cards


def settings_reference(root, app, texts, syntax_url=""):
    """Every setting, under the card of the window it sits in.

    The name comes from the window; the flag, the name in a file, the values, the default
    and when a change takes effect come from the registry the program validates against, so
    this says the same thing as the form and as ``--help`` without being a third copy of
    either. Only the sentence saying what each setting does is the site's own
    (``setting.<key>``), and ``doc_sources`` ties it to the program's text about the
    same setting.
    """
    placed = set()
    blocks = []
    for card, title, where, keys in window_cards(root):
        head = '<h3 class="group" id="settings-%s">%s</h3><p class="where">%s</p>' % (
            card, html.escape(app["app." + title], quote=True),
            html.escape(" > ".join(app["app." + name] for name in where), quote=True))
        entries = []
        for key in keys:
            field = fields.FIELDS[key]
            placed.add(key)
            meta = ["<code>--%s</code>" % html.escape(field.cli, quote=True),
                    explained(texts, "ref.in_file", app).replace(
                        "{name}", "<code>%s</code>" % html.escape(key, quote=True)),
                    _setting_values(field, app, texts, syntax_url),
                    _setting_when(field, app, texts),
                    _setting_default(field, app, texts)]
            body = '<p class="meta">%s</p><p>%s</p>' % (
                "".join("<span>%s</span>" % part for part in meta if part),
                explained(texts, "setting." + key, app))
            if field.kind == fields.CHOICE:
                body += _setting_choices(field, app)
            entries.append('<dt id="setting-%s">%s</dt><dd>%s</dd>' % (
                key, html.escape(setting_name(key, app), quote=True), body))
        blocks.append('%s<dl class="settings">%s</dl>' % (head, "".join(entries)))
    missing = [f.key for f in fields.FIELD_DEFS if f.key not in placed]
    if missing:
        raise SiteError("settings in no section of the window, so missing from the "
                        "reference: %s" % ", ".join(missing))
    return Raw("".join(blocks))


# The command-line options that are not a setting's flag, grouped for the reader. A
# setting's flag is documented with the setting (``settings_reference``); everything
# else the parser accepts sits in exactly one group here, or the build fails, so a new
# option cannot reach the program without reaching this page.
CLI_GROUPS = (
    ("program", ("--help", "--version", "--license", "--gui", "--mcp", "--install-desktop",
                 "--remove-desktop")),
    ("sources", ("--config", "--preset", "--print-config", "--save-config")),
    ("run", ("--simulate", "--scenario", "--loop", "--interval", "--log-conns",
             "--repro-out", "--stop-on-stdin-close")),
    ("output", ("--verbose", "--quiet", "--log-level", "--log-file", "--format")),
    ("checks", ("--dry-run", "--doctor", "--min-packets", "--fail-on-no-traffic",
                "--cleanup-driver")),
)


def _long_name(action):
    return next(o for o in action.option_strings if o.startswith("--"))


def cli_options():
    """The parser's options that are not a setting's flag, by their long name."""
    flags = {"--" + field.cli for field in fields.FIELD_DEFS if field.cli}
    return {_long_name(action): action for action in cli.build_arg_parser()._actions
            if action.option_strings and _long_name(action) not in flags}


def _option_values(action, app, texts):
    if action.choices:
        values = ", ".join("<code>%s</code>" % html.escape(str(c), quote=True)
                           for c in action.choices)
        return explained(texts, "cli.one_of", app).replace("{values}", values)
    return explained(texts, "cli.switch" if action.nargs == 0 else "cli.value", app)


def cli_reference(app, texts):
    """Every command-line option that is not a setting, from the program's own parser.

    The option names, the values a choice takes and the defaults come from
    ``cli.build_arg_parser``; the sentence saying what each one does is the site's
    (``flag.<dest>``), tied to the option's ``--help`` line by ``doc_sources``.
    """
    options = cli_options()
    grouped = [name for _, names in CLI_GROUPS for name in names]
    missing = sorted(set(options) - set(grouped))
    unknown = sorted(set(grouped) - set(options))
    if missing or unknown or len(grouped) != len(set(grouped)):
        raise SiteError("CLI_GROUPS does not match the parser: not placed %s, not an "
                        "option %s, or placed twice" % (missing, unknown))
    blocks = []
    for group, names in CLI_GROUPS:
        entries = []
        for name in names:
            action = options[name]
            # The heading is the long name; the line under it repeats it only when
            # there is a short form to add, such as -v.
            aliases = [o for o in action.option_strings if o != name]
            meta = [" ".join("<code>%s</code>" % html.escape(o, quote=True)
                             for o in aliases + [name])] if aliases else []
            meta.append(_option_values(action, app, texts))
            default = action.default
            if action.nargs != 0 and default not in (None, "", 0, argparse.SUPPRESS):
                shown = "<code>%s</code>" % html.escape(
                    _number(default) if isinstance(default, float) else str(default),
                    quote=True)
                meta.append(explained(texts, "ref.default", app).replace("{value}", shown))
            entries.append('<dt id="flag-%s">%s</dt><dd><p class="meta">%s</p><p>%s</p></dd>' % (
                name[2:], html.escape(name, quote=True),
                "".join("<span>%s</span>" % part for part in meta),
                explained(texts, "flag." + action.dest, app)))
        blocks.append('<h3 class="group" id="options-%s">%s</h3><dl class="settings">%s</dl>'
                      % (group, explained(texts, "cli.group." + group, app), "".join(entries)))
    return Raw("".join(blocks))


@functools.lru_cache(maxsize=None)
def _literal(root, relpath, name):
    """A module-level literal of the program, read from its source rather than imported:
    a module that draws imports its toolkit, which the site build must not need. Cached for one
    build, since every page of every language asks; ``build`` and ``doc_sources`` empty
    the cache on entry, so a second call in the same process reads an edited source."""
    tree = ast.parse(_read_text(os.path.join(root, relpath)))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise SiteError("%s has no literal %s" % (relpath, name))


SETTINGS_PAGE = "beantester/window/pages/settings.py"
CSV_EXPORT = "beantester/gui/csv_export.py"

# Each column of the connections CSV, by the table column it is the unabbreviated
# form of. A CSV column with no table column here needs its own sentence
# (``csv.conn.<name>``), or the build fails: a column added to the file cannot reach
# the site undocumented.
CONN_CSV_TABLE_COLUMN = {
    "process": "proc", "pid": "pid", "proto": "proto", "remote_ip": "remote_ip",
    "remote_port": "remote_port", "local_port": "local_port", "packets": "packets",
    "impaired": "scoped", "dropped": "dropped", "delivered_down_bytes": "down",
    "delivered_up_bytes": "up", "delivered_total_bytes": "kb",
    "captured_down_bytes": "down_seen", "captured_up_bytes": "up_seen",
    "avg_bytes": "avg", "duration_s": "dur", "idle_s": "idle", "ice": "ice"}


# The large numbers of the Live page that the counters below them add up to, so no column
# of the CSV holds them.
WITHOUT_A_COLUMN = ("lost", "data")
# The window writes a speed in the unit a person chose, the CSV always in this one.
CSV_UNITS = {"down": " (KB/s)", "up": " (KB/s)"}


def live_counters():
    """``[(heading or None, [(key, name, tip)])]``: the Live page from top to bottom, with
    the two counters only Linux has."""
    groups = [(None, [(key, name, tip) for key, name, _icon, _since, tip in counters.LARGE])]
    groups += [(title, [(key, name, counters.tip(tip)) for key, name, tip in found])
               for title, _about, found in counters.GROUPS]
    groups[-1][1].extend((key, name, counters.tip(tip)) for key, name, tip in counters.OVERLOAD)
    return groups


def counter_reference(root, app, texts):
    """Every number on the Live page, in the window's own groups: its name, its column in
    the statistics CSV and a sentence ``counter.<key>``."""
    csv_names = _literal(root, CSV_EXPORT, "CSV_COLUMNS")
    blocks = []
    for title, found in live_counters():
        entries = []
        for key, name, _tip in found:
            meta = "" if key in WITHOUT_A_COLUMN else '<p class="meta"><span>%s</span></p>' % (
                explained(texts, "csv.in_file", app).replace(
                    "{name}", "<code>%s</code>%s" % (html.escape(csv_names.get(key, key), quote=True),
                                                     CSV_UNITS.get(key, ""))))
            entries.append('<dt id="counter-%s">%s</dt><dd>%s<p>%s</p></dd>' % (
                key, html.escape(app["app." + name], quote=True), meta,
                explained(texts, "counter." + key, app)))
        head = '<h3 class="group">%s</h3>' % html.escape(app["app." + title], quote=True) if title else ""
        blocks.append('%s<dl class="settings">%s</dl>' % (head, "".join(entries)))
    return Raw("".join(blocks))


def connection_columns():
    """The columns of the Connections page. The table asks the program only while it draws
    a cell, and nothing here draws one."""
    listed = types.SimpleNamespace(sort="", descending=False)
    program = types.SimpleNamespace(connections=listed, prefs=None, session=types.SimpleNamespace(engine=None))
    return tables.connection_table(program).columns


def column_reference(app, texts):
    """Every column of the Connections page, from its registry: the header the window
    shows, a sentence ``column.<key>``, and whether a reader has to turn it on first."""
    entries = []
    for column in connection_columns():
        meta = "" if column.shown else '<p class="meta"><span>%s</span></p>' % (
            explained(texts, "column.hidden", app))
        entries.append('<dt id="column-%s">%s</dt><dd>%s<p>%s</p></dd>' % (
            column.key, html.escape(app["app." + column.title], quote=True), meta,
            explained(texts, "column." + column.key, app)))
    return Raw('<dl class="settings">%s</dl>' % "".join(entries))


def conn_csv_table(root, app, texts):
    """The connections CSV, column by column, from ``CONN_CSV_HEADER``: the table column
    each one spells out, or its own sentence."""
    header = _literal(root, CSV_EXPORT, "CONN_CSV_HEADER")
    columns = {column.key: column.title for column in connection_columns()}
    heads = [texts["table.csv_column"], texts["table.meaning"]]
    rows = ["<tr>%s</tr>" % "".join("<th>%s</th>" % html.escape(h, quote=True) for h in heads)]
    for name in header:
        column = CONN_CSV_TABLE_COLUMN.get(name)
        if column:
            meaning = explained(texts, "csv.same_as_column", app).replace(
                "{column}", '<a href="#column-%s">%s</a>' % (
                    column, html.escape(app["app." + columns[column]], quote=True)))
        else:
            meaning = explained(texts, "csv.conn." + name, app)
        rows.append("<tr><td><code>%s</code></td><td>%s</td></tr>"
                    % (html.escape(name, quote=True), meaning))
    return Raw("<table>%s</table>" % "".join(rows))


def tool_csv_columns(root, app, texts):
    """The columns of the three Tools exports, read from their headers."""
    blocks = []
    for kind, literal, tab in (("sockets", "SOCKETS_CSV_HEADER", "tools.sockets.tab"),
                               ("ports", "PORTS_CSV_HEADER", "tools.portcheck.tab"),
                               ("scan", "PORT_SCAN_CSV_HEADER", "tools.portscan.tab")):
        names = ", ".join("<code>%s</code>" % html.escape(n, quote=True)
                          for n in _literal(root, CSV_EXPORT, literal))
        blocks.append("<dt>%s</dt><dd><p>%s</p><p>%s</p></dd>" % (
            html.escape(app["app." + tab], quote=True),
            explained(texts, "csv." + kind, app), names))
    return Raw('<dl class="settings">%s</dl>' % "".join(blocks))


def _fingerprint(parts):
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:12]


def doc_sources(root):
    """A fingerprint of the program's own English text behind each site explanation.

    A sentence on the site that says what a setting does is a second description of
    it, next to the program's tooltip, its help sheet and its ``--help`` line. When
    one of those changes, the setting probably changed, and the site sentence, in
    every language, has to be read again. ``DOC_SOURCES`` records what the sentences
    were last checked against; ``test_site`` compares, and ``--stamp-sources``
    records again once they have been read.
    """
    _literal.cache_clear()
    app = load_app_strings(root, "en")
    helps = {option: action.help or "" for action in cli.build_arg_parser()._actions
             for option in action.option_strings}
    out = {}
    for field in fields.FIELD_DEFS:
        parts = [app.get("app." + key, "") for key in (field.tip, field.help_body) if key]
        parts.append(helps.get("--" + field.cli, ""))
        out["setting." + field.key] = _fingerprint(parts)
    for action in cli_options().values():
        out["flag." + action.dest] = _fingerprint([action.help or ""])
    for _title, found in live_counters():
        for key, name, tip in found:
            out["counter." + key] = _fingerprint([app.get("app." + name, ""), app.get("app." + tip, "")])
    for column in connection_columns():
        out["column." + column.key] = _fingerprint([app.get("app." + column.tip, "")])
    # A shipped scenario's sentence says what the file reproduces: an edit to the file
    # may change that.
    for name in scenario_files(root):
        with open(os.path.join(root, "scenarios", name), "rb") as handle:
            out["scenario.file." + name[:-len(".json")]] = hashlib.sha256(
                handle.read().replace(b"\r\n", b"\n")).hexdigest()[:12]
    return out


def stamp_doc_sources(root):
    """Record what the site's explanations were checked against (see ``doc_sources``)."""
    data = doc_sources(root)
    _write(root, DOC_SOURCES, json.dumps(data, indent=2, sort_keys=True) + "\n")
    return data


def exit_code_table(texts):
    """Every exit code the program can return, from ``exitcodes``.

    The numbers and their canonical names are read out of the module. The sentence
    explaining each one lives in the site's own language files, because the program
    prints its table in English only (convention 3) and a Polish page must not carry
    an English column. ``test_site.py`` requires a sentence for every code, in every
    language, so a new exit code cannot be published as a blank row.
    """
    numbered = sorted((value, name) for name, value in vars(exitcodes).items()
                      if name.isupper() and isinstance(value, int))
    heads = [texts["table.code"], texts["table.meaning"]]
    rows = ["<tr>%s</tr>" % "".join("<th>%s</th>" % html.escape(h, quote=True) for h in heads)]
    for value, name in numbered:
        key = "exit.%s" % name.lower()
        if key not in texts:
            raise SiteError("the site has no sentence for exit code %d (%s): add %r"
                            % (value, name, key))
        rows.append("<tr><td>%d</td><td>%s</td></tr>"
                    % (value, html.escape(texts[key], quote=True)))
    return Raw("<table>%s</table>" % "".join(rows))


def program_languages(root):
    """The codes the window speaks, sorted: one file of ``lang/`` each."""
    codes = sorted(name[:-5] for name in os.listdir(os.path.join(root, "lang"))
                   if name.endswith(".json"))
    if not codes:
        raise SiteError("no language files in lang/ (a page would say the window speaks none)")
    return codes


def scenario_files(root):
    """The scenario files that ship, sorted: the one list the table and the count read."""
    folder = os.path.join(root, "scenarios")
    files = sorted(f for f in os.listdir(folder) if f.endswith(".json")) \
        if os.path.isdir(folder) else []
    if not files:
        raise SiteError("no scenario files in %s (the table would be empty and the page "
                        "would claim the program ships none)" % folder)
    return files


def scenario_table(root, texts):
    """The scenario files that ship next to the program, read from ``scenarios/``.

    A scenario is a timeline: ``{"loop": bool, "steps": [{"at": seconds, "settings":
    {...}}]}``. What a reader wants before opening one is how long it runs, how many
    times conditions change and whether it repeats - and those are facts in the file,
    so they are read rather than described.

    This is the point where the SITE starts depending on the scenario corpus, which is
    why ``pages.yml`` had to gain ``scenarios/**`` in its paths filter: without it,
    editing a scenario would change this table and never redeploy, which looks exactly
    like a page nobody edited.
    """
    folder = os.path.join(root, "scenarios")
    files = scenario_files(root)
    heads = [texts["table.scenario"], texts["table.reproduces"], texts["table.steps"],
             texts["table.length"], texts["table.repeats"]]
    rows = ["<tr>%s</tr>" % "".join("<th>%s</th>" % html.escape(h, quote=True) for h in heads)]
    for name in files:
        data = _read_json(os.path.join(folder, name))
        steps = data.get("steps") or []
        if not steps:
            raise SiteError("scenarios/%s has no steps" % name)
        last = max(int(step.get("at", 0)) for step in steps)
        about = "scenario.file." + name[:-len(".json")]
        if about not in texts:
            raise SiteError("the site has no sentence for scenarios/%s: add %r" % (name, about))
        rows.append("<tr><td><code>%s</code></td><td>%s</td><td>%d</td><td>%d s</td><td>%s</td>"
                    "</tr>" % (html.escape(name, quote=True),
                               html.escape(texts[about], quote=True), len(steps), last,
                               html.escape(texts["table.yes"] if data.get("loop")
                                           else texts["table.no"], quote=True)))
    return Raw("<table>%s</table>" % "".join(rows))


def scenario_reference(app, texts):
    """Every key a scenario file may hold and every action a step may take, from
    ``scenario``: a key or an action the validator gains appears here, and fails the
    build until it has a sentence (``scenario.key.<key>``, ``scenario.action.<name>``).
    The limits in the sentences come from the same module."""
    numbers = {"{max_steps}": str(scenario.MAX_STEPS),
               "{max_action}": _number(scenario.MAX_ACTION_S)}

    def sentence(key):
        text = explained(texts, key, app)
        for marker, value in numbers.items():
            text = text.replace(marker, value)
        return text

    groups = (("file", scenario.FILE_KEYS, "scenario.key."),
              ("step", scenario.STEP_KEYS, "scenario.key."),
              ("actions", scenario.ACTIONS, "scenario.action."))
    blocks = []
    for group, names, prefix in groups:
        entries = "".join('<dt id="scenario-%s"><code>%s</code></dt><dd><p>%s</p></dd>'
                          % (name, html.escape(name, quote=True), sentence(prefix + name))
                          for name in names)
        blocks.append('<h3 class="group" id="scenario-%s-keys">%s</h3><dl class="settings">%s</dl>'
                      % (group, explained(texts, "scenario.group." + group, app), entries))
    return Raw("".join(blocks))


def scenario_not_live(app):
    """The settings a scenario step cannot change, by the names the window shows."""
    names = [setting_name(key, app) for key in sorted(settings.NOT_APPLIED_LIVE)]
    return Raw("<ul>%s</ul>" % "".join("<li>%s</li>" % html.escape(n, quote=True)
                                         for n in names))


def social_links(registry, texts):
    """The owner's accounts, as text with a drawn glyph - never a brand mark.

    Checked before writing this (2026-08-11): the GitHub logo and the Octocat are
    trademarks with NO open-source licence, modification is forbidden and anything
    beyond a narrow list needs written permission. The same is true of the other
    marks. Convention 35 requires every third-party asset in this repository to be
    GPLv3-compatible, with a notice, a licence text and a registry entry - a
    trademark-restricted file cannot be, and a fork would be redistributing somebody
    else's mark. So the names are used NOMINATIVELY as text, which is what the
    trademark sections of both READMEs already describe, and the glyph is ours.
    """
    items = []
    for entry in registry.get("social", []):
        items.append('<li><a href="%s" rel="me noopener">%s</a></li>'
                     % (html.escape(entry["url"], quote=True),
                        html.escape(entry["name"], quote=True)))
    if not items:
        return Raw("")
    return Raw('<p class="social-label">%s</p><ul class="social">%s</ul>'
               % (html.escape(texts["footer.elsewhere"], quote=True), "".join(items)))


def article_links(registry, texts, code):
    """The articles other sites wrote about the program, from the registry.

    A plain link, with no rel that asks a search engine to ignore it: these sites wrote
    about the tool. The title stays in the article's own language, marked with ``lang``
    for a screen reader, and the page says which language that is unless it is its own
    (``articles.lang.<code>``; an article in a new language fails the build until the key
    is in every language file).
    """
    items = []
    for entry in registry.get("articles", []):
        language = html.escape(entry["language"], quote=True)
        label = ("" if entry["language"] == code
                 else " " + html.escape(texts["articles.lang." + entry["language"]], quote=True))
        items.append('<li><a href="%s" hreflang="%s" lang="%s">%s</a> - %s%s</li>'
                     % (html.escape(entry["url"], quote=True), language, language,
                        html.escape(entry["title"], quote=True),
                        html.escape(entry["site"], quote=True), label))
    return Raw("<ul>%s</ul>" % "".join(items)) if items else Raw("")


# A branch of source code: two nodes and a fork. Drawn here rather than taken from
# anywhere, so the repository carries no third-party mark (see social_links).
SOURCE_GLYPH = (
    '<svg class="glyph" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" '
    'focusable="false" fill="none" stroke="currentColor" stroke-width="1.6" '
    'stroke-linecap="round">'
    '<circle cx="4" cy="3.5" r="1.8"/><circle cx="4" cy="12.5" r="1.8"/>'
    '<circle cx="12" cy="8" r="1.8"/>'
    '<path d="M4 5.3v5.4"/><path d="M5.8 3.9h2.9a1.5 1.5 0 0 1 1.5 1.5v1.1"/>'
    '</svg>')


def language_context(code, registry, texts, home, colours, root):
    """What every page of one language may refer to, whichever page it is.

    Read and worked out once for a language. The tables are the expensive part of a
    build, and doing them again for each of some thirty pages took two thirds of it
    (2026-12-23).
    """
    repo = registry["repo_url"].rstrip("/")
    context = dict(texts[code])
    app = load_app_strings(root, program_language(root, registry, code))
    _merge(context, app, "program strings [%s]" % code)
    return _merge(context, {
        "site.base_url": registry["base_url"],
        "site.repo_url": repo,
        "site.download_url": "%s/releases/latest" % repo,
        "site.issues_url": "%s/issues" % repo,
        "site.copyright": appinfo.COPYRIGHT,
        "site.theme_color": colours["--bg"],
        "page.lang": code,
        "page.direction": _language(registry, code).get("direction", "ltr"),
        "page.language_homes": language_homes(registry, home, code,
                                              texts[code]["nav.language"],
                                              _root_prefix(registry)),
        "page.preset_table": preset_table(app, texts[code]),
        "page.cli_reference": cli_reference(app, texts[code]),
        "page.exit_code_table": exit_code_table(texts[code]),
        "page.scenario_table": scenario_table(root, texts[code]),
        "page.scenario_reference": scenario_reference(app, texts[code]),
        "page.scenario_not_live": scenario_not_live(app),
        "page.counter_reference": counter_reference(root, app, texts[code]),
        "page.column_reference": column_reference(app, texts[code]),
        "page.conn_csv_table": conn_csv_table(root, app, texts[code]),
        "page.tool_csv_columns": tool_csv_columns(root, app, texts[code]),
        "page.scenario_count": len(scenario_files(root)),
        "page.language_count": len(program_languages(root)),
        "page.social_links": social_links(registry, texts[code]),
        "page.articles": article_links(registry, texts[code], code),
        "page.source_glyph": Raw(SOURCE_GLYPH),
    }, "every page [%s]" % code)


def page_context(page, code, registry, texts, home, root, pages, shared, settings_tables):
    """Everything a page's template and body may refer to, for one language.

    ``shared`` is that language's ``language_context``. ``settings_tables`` keeps the
    table of settings by the one thing in it a page decides, the address of the syntax
    page as seen from it, so pages of the same depth share one.
    """
    entry = page["languages"][code]
    # The reference page links each expression field to the syntax page, in this language.
    syntax = next((p for p in pages if p["id"] == "syntax"), None)
    syntax_url = (_relative_url(entry["dir_path"], syntax["languages"][code]["dir_path"])
                  if syntax and code in syntax["languages"] else "")
    if (code, syntax_url) not in settings_tables:
        app = {key: text for key, text in shared.items() if key.startswith("app.")}
        settings_tables[code, syntax_url] = settings_reference(root, app, texts[code], syntax_url)
    return _merge(dict(shared), {
        "page.title": entry["title"],
        "page.description": entry["description"],
        "page.url": "%s/%s" % (registry["base_url"],
                               entry["dir_path"] + "/" if entry["dir_path"] else ""),
        "page.asset_prefix": (_root_prefix(registry) if page["output"]
                              else _asset_prefix(entry["dir_path"])),
        "page.home_url": (_root_prefix(registry) if page["output"]
                          else _relative_url(entry["dir_path"],
                                             home["languages"][code]["dir_path"])),
        "page.language_switcher": language_switcher(page, code, registry,
                                                    texts[code]["nav.language"]),
        "page.settings_reference": settings_tables[code, syntax_url],
        "page.features": feature_list(registry, texts[code], shared),
        "page.nav_links": page_links(pages, page, code, "foot-nav",
                                     root_prefix=_root_prefix(registry) if page["output"]
                                     else None),
        "page.head_meta": head_meta(page, code, registry, texts, entry["description"], root,
                                    home),
    }, "page %s [%s]" % (page["id"], code))


# -- writing -------------------------------------------------------------------- #

def _write(out, rel_path, text):
    path = os.path.join(out, rel_path.replace("/", os.sep))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # newline="\n" on purpose: the same bytes on Windows and on the CI runner, so
    # "the build changed" never means "the machine changed".
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return rel_path


def _copy(out, source, rel_path):
    path = os.path.join(out, rel_path.replace("/", os.sep))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    shutil.copyfile(source, path)
    return rel_path


def _prune(out, written):
    """Delete whatever a previous build left behind, and the empty directories.

    Without this a renamed page keeps serving from its old address forever, which
    is the one kind of stale that a visitor sees and we do not.
    """
    keep = {os.path.normpath(p.replace("/", os.sep)) for p in written}
    for dirpath, _dirnames, filenames in os.walk(out, topdown=False):
        for name in filenames:
            full = os.path.join(dirpath, name)
            if os.path.normpath(os.path.relpath(full, out)) not in keep:
                os.remove(full)
        if dirpath != out and not os.listdir(dirpath):
            os.rmdir(dirpath)


def build(root=ROOT, out=None):
    """Generate the whole site. Returns the relative paths written, sorted."""
    _literal.cache_clear()
    out = out or os.path.join(root, DEFAULT_OUT)
    if os.path.isdir(out) and os.listdir(out) and not os.path.isfile(
            os.path.join(out, "index.html")):
        raise SiteError("refusing to write into %s: it holds files and no index.html, "
                        "so it does not look like a previous site build" % out)

    registry = load_registry(root)
    texts = load_i18n(root, language_codes(registry), registry["default_language"])
    pages = load_pages(root, registry)
    colours = palette(root, registry["palette"])
    template = _read_text(os.path.join(root, SITE_DIR, "templates", "base.html"))

    home = next((p for p in pages if p["id"] == "home"), pages[0])
    shared = {code: language_context(code, registry, texts, home, colours, root)
              for code in texts}
    settings_tables = {}
    written = []
    for page in pages:
        for code in page["codes"]:
            entry = page["languages"][code]
            context = page_context(page, code, registry, texts, home, root, pages,
                                   shared[code], settings_tables)
            body = render(entry["body"], context,
                          "pages/%s/%s.html" % (page["id"], code))
            context["page.body"] = Raw(body)
            document = render(template, context, "templates/base.html")
            target = page["output"] or posixpath.join(
                entry["dir_path"], "index.html").lstrip("/")
            written.append(_write(out, target, document))

    written.append(_write(out, "sitemap.xml", sitemap(pages, registry)))
    # One at the root for the default language, one per language directory: the
    # convention allows a file on any subpath, and a Polish reader's assistant should
    # not have to answer from the English text.
    for lang in registry["languages"]:
        target = posixpath.join(lang["dir"], "llms.txt").lstrip("/")
        written.append(_write(out, target,
                              llms_txt(pages, registry, lang["code"], texts[lang["code"]],
                                       shared[lang["code"]])))
    written.append(_write(out, "robots.txt", robots(registry)))
    # Pages built by a workflow are served as they are, so this changes nothing today.
    # It costs one empty file and removes a whole class of surprise if the source is
    # ever switched to a branch: Jekyll would then drop every path starting with an
    # underscore, silently.
    written.append(_write(out, ".nojekyll", ""))
    written.append(_write(out, "assets/style.css", _stylesheet(root, colours)))
    for asset in registry.get("assets", []):
        source = os.path.join(root, asset["source"].replace("/", os.sep))
        if not os.path.isfile(source):
            raise SiteError("site.json lists an asset that is not there: %s" % asset["source"])
        written.append(_copy(out, source, asset["target"]))

    _prune(out, written)
    return sorted(written)


def _stylesheet(root, colours):
    """The palette from theme.py, in front of the hand-written CSS, in one file.

    One file rather than two: a second stylesheet is a second request for no
    benefit, and the variables have to arrive before the rules that use them.
    """
    lines = ["/* Generated by tools/build_site.py from beantester/gui/theme.py.",
             "   Do not edit: change the colour in theme.py, where the program reads it too. */",
             ":root {"]
    lines += ["  %s: %s;" % (var, value) for var, value in colours.items()]
    lines += ["}", ""]
    return "\n".join(lines) + _read_text(os.path.join(root, SITE_DIR, "assets", "style.css"))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the Bean Network Tester website.")
    parser.add_argument("--out", default=None,
                        help="output directory (default: %s)" % DEFAULT_OUT)
    parser.add_argument("--stamp-sources", action="store_true",
                        help="record the program texts the site's explanations were "
                             "checked against (%s), after re-reading the sentences "
                             "test_site named, in every language" % DOC_SOURCES)
    args = parser.parse_args(argv)
    if args.stamp_sources:
        print("recorded %d sources in %s" % (len(stamp_doc_sources(ROOT)), DOC_SOURCES))
        return 0
    try:
        written = build(ROOT, args.out)
    except SiteError as exc:
        print("site build failed: %s" % exc, file=sys.stderr)
        return 1
    print("wrote %d files to %s" % (len(written), args.out or DEFAULT_OUT))
    for note in program_string_notes(ROOT, load_registry(ROOT)):
        print("note: %s" % note)
    for path in written:
        print("  %s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
