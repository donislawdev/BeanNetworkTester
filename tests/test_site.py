"""The website generator: the page must never publish quietly-broken SEO.

Why these guards and not others
-------------------------------
A landing page fails differently from a program. Nothing crashes: the page renders,
the visitor sees something reasonable, and the mistake is a truncated description,
a language nobody can reach, a stylesheet with a misspelled variable, or a download
button pointing at a stale address. None of that shows up in a screenshot, and the
whole point of the site is the click that leaves it. So the tests spend their effort
on the two failure modes that are invisible:

* the SOURCES are wrong in a way that still builds (a missing translation, a
  description search engines will cut, two pages claiming one address) - the builder
  has to refuse, and here it is held to refusing;
* the OUTPUT drifts away from the program (a second dark theme, a link that no
  longer reaches the releases page) - the palette is read out of ``theme.py`` and
  the URLs out of one registry, and these check that it stayed that way.
"""
import contextlib
import glob
import html
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import urllib.parse

import pytest

from fakes import ROOT, check

sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_site                                                   # noqa: E402

SITE = os.path.join(ROOT, "site")
HEX = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b")
EXTERNAL = re.compile(r'(?:href|src|srcset|content)="((?:https?:)?//[^"]+)"')
# A stylesheet reaches the network too, and a web font is exactly how a page starts
# telling somebody else who is reading it.
CSS_EXTERNAL = re.compile(r'(?:@import\s+|url\()\s*["\']?((?:https?:)?//[^"\')\s]+)')


def _state(folder):
    """What a folder holds, cheaply: every file with its size and the time it was written."""
    return {os.path.join(at, name): (os.stat(os.path.join(at, name)).st_size,
                                     os.stat(os.path.join(at, name)).st_mtime_ns)
            for at, _, names in os.walk(folder) for name in names}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The real site, built ONCE for every test that only reads it: ``(out, files)``.

    A build writes some seven hundred files, and one for each of these tests was the
    slowest thing in the whole suite on CI (2026-12-23). A test that writes builds a
    site of its own, and the comparison at the end names the one that did not.
    """
    out = str(tmp_path_factory.mktemp("site") / "out")
    written = build_site.build(ROOT, out)
    before = _state(out)
    yield out, written
    after = _state(out)
    changed = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
    check("no test changed the site the others read", not changed, f"({changed[:5]})")


def _read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def _read_json(path):
    return json.loads(_read(path))


def _sandbox(base):
    """A copy of ``site/`` plus the files the builder reads outside it.

    The listed assets are only copied, never parsed, so a one-byte stand-in keeps a
    sandbox cheap enough to make one per mutation.
    """
    root = str(base)
    os.makedirs(root, exist_ok=True)
    shutil.copytree(SITE, os.path.join(root, "site"))
    gui = os.path.join(root, "beantester", "gui")
    os.makedirs(gui)
    shutil.copyfile(os.path.join(ROOT, build_site.THEME_FILE), os.path.join(gui, "theme.py"))
    # The pages name field labels and preset names through the program's own language
    # files, so a sandbox without them is not a copy of the real inputs.
    shutil.copytree(os.path.join(ROOT, "lang"), os.path.join(root, "lang"))
    # The scenarios page reads the shipped corpus, so a sandbox without it is not a
    # copy of the real inputs.
    shutil.copytree(os.path.join(ROOT, "scenarios"), os.path.join(root, "scenarios"))
    # The reference pages read the cards of the settings page and the CSV headers from
    # their source files.
    for relpath in (build_site.SETTINGS_PAGE, build_site.CSV_EXPORT):
        target = os.path.join(root, relpath.replace("/", os.sep))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, relpath.replace("/", os.sep)), target)
    for asset in build_site.load_registry(ROOT).get("assets", []):
        target = os.path.join(root, asset["source"].replace("/", os.sep))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as handle:
            handle.write(b"x")
    return root


def _fails(root, out, why):
    """Assert the build refuses, and say what it should have refused."""
    try:
        build_site.build(root, out)
    except build_site.SiteError:
        return
    check("the build refuses when %s" % why, False)


@contextlib.contextmanager
def _broken(root, relpath):
    """Give the path of one file or folder of a sandbox to break, and put it back afterwards.

    A sandbox is a copy of some seven hundred files, so the faults share one.
    """
    path = os.path.join(root, relpath.replace("/", os.sep))
    kept = os.path.join(root, "kept-aside")
    copy = shutil.copytree if os.path.isdir(path) else shutil.copyfile
    copy(path, kept)
    try:
        yield path
    finally:
        if os.path.isdir(path):
            shutil.rmtree(path)
        elif os.path.exists(path):
            os.remove(path)
        os.replace(kept, path)


def _edit_json(path, mutate):
    import json
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    mutate(data)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


# -- the output ----------------------------------------------------------------- #

def test_the_builder_writes_a_page_for_every_language(built):
    """Every declared language gets a real file, and the default one sits at the root."""
    out, written = built
    registry = build_site.load_registry(ROOT)
    check("the build wrote files at all (an empty build passes every check below)",
          len(written) >= 4, f"({written})")
    for lang in registry["languages"]:
        target = os.path.join(out, lang["dir"], "index.html") if lang["dir"] else \
            os.path.join(out, "index.html")
        check(f"{lang['code']}: the page exists at {lang['dir'] or '/'}",
              os.path.isfile(target), f"({target})")
        html = _read(target)
        check(f"{lang['code']}: the document declares its language",
              f'<html lang="{lang["code"]}"' in html)
        check(f"{lang['code']}: nothing is left unsubstituted",
              "{{" not in html, f"({[m for m in re.findall(r'{{.*?}}', html)][:3]})")


def test_every_page_carries_a_title_and_a_description_search_engines_can_show(built):
    """Bounds, not presence: a description cut in half is invisible from the source."""
    out, written = built
    pages = [p for p in written if p.endswith(".html")]
    check("there are pages to measure", pages, "(none)")
    for rel in pages:
        html = _read(os.path.join(out, rel.replace("/", os.sep)))
        title = re.search(r"<title>(.*?)</title>", html, re.S)
        desc = re.search(r'<meta name="description" content="(.*?)">', html, re.S)
        check(f"{rel}: has a title", title and title.group(1).strip())
        check(f"{rel}: has a description", desc and desc.group(1).strip())
        # Measured in display width, as the builder does: a full-width character is as
        # wide as two Latin ones in a result page, so counting characters would pass a
        # Chinese description that a search engine shows half of.
        check(f"{rel}: the title fits in {build_site.TITLE_LEN[1]} columns",
              build_site.display_width(title.group(1)) <= build_site.TITLE_LEN[1],
              f"({build_site.display_width(title.group(1))})")
        check(f"{rel}: the description fits in {build_site.DESC_LEN[1]} columns",
              build_site.display_width(desc.group(1)) <= build_site.DESC_LEN[1],
              f"({build_site.display_width(desc.group(1))})")


def test_the_download_button_points_at_the_release_page(built):
    """The site has exactly one job: send the visitor to the download.

    Pinned to ``/releases/latest`` rather than to an asset file name, because the
    asset carries the version (``BeanNetworkTester-v0.4.0-windows-x64.zip``), so a
    direct link would 404 for every release after the one it was written for.
    """
    out, written = built
    expected = "%s/releases/latest" % build_site.load_registry(ROOT)["repo_url"].rstrip("/")
    for rel in [p for p in written if p.endswith("index.html")]:
        html = _read(os.path.join(out, rel.replace("/", os.sep)))
        check(f"{rel}: links to the releases page", f'href="{expected}"' in html,
              f"(expected {expected})")


def test_the_page_asks_nothing_of_a_third_party(built):
    """No external font, script, image or tracker - measured on the output.

    Two reasons, and the second is the one a test can hold: the program sends no
    data anywhere, so a page that quietly reports its visitors to somebody else
    would contradict it, and every third-party request is a request that can be
    slow, blocked or gone.

    🔴 A REQUEST is not a LINK, and the first version of this test conflated them. It
    matched `href` and `src` together, so adding the owner's accounts to the footer
    made it fail - correctly by its own wording, wrongly by its purpose. What must be
    ours is everything the page FETCHES: images, stylesheets, scripts, and whatever CSS
    pulls in with `url()` or `@import`. Where a visitor can CLICK is a different
    question, answered by the test below.

    Checked by HOST, not by string prefix: an earlier version compared the start of the
    URL against ours, which a host like `github.com.example.net` satisfies.
    """
    from urllib.parse import urlsplit
    out, written = built
    registry = build_site.load_registry(ROOT)
    ours = urlsplit(registry["base_url"]).netloc.lower()

    fetched = []
    for rel in written:
        if not rel.endswith((".html", ".css")):
            continue
        text = _read(os.path.join(out, rel.replace("/", os.sep)))
        fetched += [(rel, u) for u in re.findall(r'(?:src|srcset)="([^"]+)"', text)]
        fetched += [(rel, u) for u in re.findall(r'<link\b[^>]*href="([^"]+)"', text)]
        fetched += [(rel, u) for u in CSS_EXTERNAL.findall(text)]
    check("the scan found things the page fetches", len(fetched) >= 10, f"({len(fetched)})")
    for rel, url in fetched:
        if not url.startswith(("http://", "https://", "//")):
            continue                      # relative: served from this site by definition
        host = urlsplit(url if "//" in url else "//" + url).netloc.lower()
        check(f"{rel}: fetches {url} from somebody else", host == ours,
              f"(only {ours} may be fetched)")


def test_every_outbound_link_goes_somewhere_we_named(built):
    """Links may leave the site - but only to hosts the registry lists.

    The other half of the split above. A page is allowed to point at GitHub and at the
    owner's accounts, because those are in `site.json`. Anything else absolute is
    either a typo or something nobody decided to publish, and both should fail here
    rather than ship.
    """
    from urllib.parse import urlsplit
    out, written = built
    registry = build_site.load_registry(ROOT)
    allowed = {urlsplit(registry["base_url"]).netloc.lower(),
               urlsplit(registry["repo_url"]).netloc.lower()}
    allowed |= {urlsplit(entry["url"]).netloc.lower() for entry in registry.get("social", [])}
    allowed |= {urlsplit(entry["url"]).netloc.lower() for entry in registry.get("articles", [])}
    check("the allow list came from the registry", len(allowed) >= 4, f"({sorted(allowed)})")

    seen = 0
    for rel in [p for p in written if p.endswith(".html")]:
        text = _read(os.path.join(out, rel.replace("/", os.sep)))
        for url in re.findall(r'<a\b[^>]*href="((?:https?:)?//[^"]+)"', text):
            host = urlsplit(url if "//" in url else "//" + url).netloc.lower()
            check(f"{rel}: {url} is a host the registry names", host in allowed,
                  f"(allowed: {sorted(allowed)})")
            seen += 1
    check("there were outbound links to check", seen >= 10, f"({seen})")


def test_every_page_has_one_headline_and_no_image_without_a_description(built):
    """Two mechanical rules that no screenshot shows.

    A page with two ``h1`` elements, or none, tells a crawler nothing about what it
    is. An image without ``alt`` is invisible to a screen reader and to image search
    alike, and it is the easiest thing in the world to leave out.
    """
    out, written = built
    for rel in [p for p in written if p.endswith(".html")]:
        page = _read(os.path.join(out, rel.replace("/", os.sep)))
        # One search, one number. The second copy of the pattern used to live
        # inside an f-string EXPRESSION, where a backslash is legal only from
        # Python 3.12 - and `requires-python` here says 3.10.
        headings = re.findall(r"<h1[\s>]", page)
        check(f"{rel}: exactly one h1", len(headings) == 1, f"({len(headings)})")
        for tag in re.findall(r"<img\b[^>]*>", page):
            check(f"{rel}: every image describes itself ({tag[:60]})",
                  re.search(r'\balt="', tag))


def test_the_language_switcher_reaches_every_language_and_marks_the_current_one(built):
    """A language nobody can click is a language that does not exist."""
    out, _ = built
    registry = build_site.load_registry(ROOT)
    for lang in registry["languages"]:
        rel = os.path.join(lang["dir"], "index.html") if lang["dir"] else "index.html"
        html = _read(os.path.join(out, rel))
        check(f"{lang['code']}: the current language is marked, not linked",
              f'<span aria-current="page" lang="{lang["code"]}">{lang["name"]}</span>' in html)
        for other in registry["languages"]:
            if other["code"] == lang["code"]:
                continue
            check(f"{lang['code']}: links to {other['code']}",
                  f'hreflang="{other["code"]}"' in html)


def test_building_twice_writes_the_same_bytes(tmp_path):
    """Second run, same target: the class of bug only a repeat can see.

    A timestamp, a set iterated in hash order or a file left behind by the first run
    all look perfect once. This is also what keeps a deploy from reporting changes
    that are not changes.
    """
    out = str(tmp_path / "twice")
    first = build_site.build(ROOT, out)
    snapshot = {rel: _read(os.path.join(out, rel.replace("/", os.sep)))
                for rel in first if rel.endswith((".html", ".css"))}
    second = build_site.build(ROOT, out)
    check("the same files are written", first == second,
          f"(only in one run: {set(first) ^ set(second)})")
    for rel, text in snapshot.items():
        check(f"{rel}: identical on the second build",
              text == _read(os.path.join(out, rel.replace("/", os.sep))))


def test_the_builder_runs_as_a_script(tmp_path):
    """The workflow calls it as a script, so the script path is the one under test."""
    out = str(tmp_path / "cli")
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "build_site.py"),
                           "--out", out], capture_output=True, text=True)
    check("the builder exits clean", proc.returncode == 0, f"({proc.stderr[-400:]})")
    check("it says what it wrote", "wrote" in proc.stdout, f"({proc.stdout[:200]})")
    check("the page is there", os.path.isfile(os.path.join(out, "index.html")))


# -- more than one page: reachability, uniqueness, links ------------------------ #

def test_no_page_is_an_orphan(built):
    """Every page is linked from every other page, in its own language.

    A page nothing links to is reachable through the sitemap and nowhere else: a
    reader never finds it, and a crawler treats it as an afterthought. The footer
    list is generated from the page registry precisely so that adding a page cannot
    forget to link it, and this is the check that the generation really happened.
    """
    out, written = built
    registry = build_site.load_registry(ROOT)
    pages = build_site.load_pages(ROOT, registry)
    indexable = [p for p in pages if not p["output"]]
    check("there is more than one page to link", len(indexable) > 1, f"({len(indexable)})")

    for code in build_site.language_codes(registry):
        for page in indexable:
            rel = posixpath.join(page["languages"][code]["dir_path"], "index.html").lstrip("/")
            text = _read(os.path.join(out, rel.replace("/", os.sep)))
            for other in indexable:
                if other["id"] == page["id"]:
                    continue
                label = other["languages"][code]["link_text"]
                check(f"{rel} links to {other['id']} ({label})",
                      f">{label}</a>" in text, "(missing from the footer list)")


def test_the_list_of_every_page_stays_out_of_the_page_text(built):
    """The list of every page is in the footer, once, and not inside ``<main>``.

    Every guide used to end with a list of all the others inside its text, so each
    page carried the same fifteen links as content. The two sister sites built the
    same way keep that list in the footer only and are indexed; this one, measured
    2026-10-19, was not. A page's text links to the pages it talks about. A list of
    half the site or more is the site map, and the footer already has it.
    """
    out, written = built
    registry = build_site.load_registry(ROOT)
    pages = build_site.load_pages(ROOT, registry)
    indexable = [p for p in pages if not p["output"]]

    for code in build_site.language_codes(registry):
        page_at = {}
        for page in indexable:
            dir_path = page["languages"][code]["dir_path"]
            page_at[dir_path + "/" if dir_path else ""] = page["id"]
        for page in indexable:
            dir_path = page["languages"][code]["dir_path"]
            rel = posixpath.join(dir_path, "index.html").lstrip("/")
            main = re.search(r"<main\b[^>]*>(.*?)</main>",
                             _read(os.path.join(out, rel.replace("/", os.sep))), re.S)
            check(f"{rel} has its text in <main>", main is not None)
            # Resolved against the page's own address: "../latency-and-jitter/" means
            # nothing on its own (the orphan check once got this wrong).
            base = "https://site.invalid/" + (dir_path + "/" if dir_path else "")
            linked = set()
            for href in re.findall(r'<a\b[^>]*\bhref="([^"]*)"', main.group(1)):
                target = urllib.parse.urljoin(base, html.unescape(href))
                path = urllib.parse.urlsplit(target).path.lstrip("/")
                if page_at.get(path, page["id"]) != page["id"]:
                    linked.add(page_at[path])
            check(f"{rel} links to fewer than half the site from its text",
                  len(linked) < len(indexable) // 2, f"({len(linked)}: {sorted(linked)})")


def test_no_two_pages_claim_the_same_title_or_description(tmp_path):
    """Duplicate titles and descriptions are a real defect, not untidiness.

    Two pages with one title compete for the same result, and a search engine picks
    one and quietly discounts the other. It is also the most likely mistake when a
    page is created by copying its neighbour, which is exactly how these were made.
    """
    registry = build_site.load_registry(ROOT)
    pages = build_site.load_pages(ROOT, registry)
    for code in build_site.language_codes(registry):
        for field in ("title", "description", "link_text"):
            values = [p["languages"][code][field] for p in pages if code in p["languages"]]
            duplicates = sorted({v for v in values if values.count(v) > 1})
            check(f"{code}: every page has its own {field}", not duplicates,
                  f"({duplicates})")


def test_every_translated_page_has_a_translated_address(tmp_path):
    """A localised page with an English address is a half-translated page.

    Not cosmetic: the words in a URL are read by both a person deciding whether to
    click and a search engine deciding what the page is about. The home page is
    exempt - its slug is empty in every language by design. Scripts that a URL cannot
    carry unescaped (Chinese, Japanese, Korean, Hindi, Arabic, Russian) are written in
    Latin letters, which is still a translated address and not a copied one.
    """
    registry = build_site.load_registry(ROOT)
    pages = build_site.load_pages(ROOT, registry)
    default = registry["default_language"]
    for page in pages:
        if page["output"] or page["id"] == "home":
            continue
        for code in page["codes"]:
            if code == default:
                continue
            own = page["languages"][code]["slug"]
            english = page["languages"][default]["slug"]
            check(f"{page['id']} [{code}]: the address is translated, not copied",
                  own and own != english, f"({own!r} vs {english!r})")


def test_every_internal_link_reaches_a_page_that_exists(built):
    """A broken internal link is invisible from the source and obvious to a visitor.

    Resolved against the built tree the way a browser would: relative to the
    directory the page sits in, with a directory link meaning its index.html. This is
    the guard that makes localised slugs safe to hand-write - get one wrong and the
    link that names it fails here instead of in production.
    """
    out, written = built
    pages = [p for p in written if p.endswith(".html")]
    checked = 0
    for rel in pages:
        text = _read(os.path.join(out, rel.replace("/", os.sep)))
        here = posixpath.dirname(rel)
        for href in re.findall(r'(?:href|src)="([^"]+)"', text):
            if href.startswith(("http://", "https://", "mailto:", "#", "data:")):
                continue
            target = href.split("#")[0].split("?")[0]
            if not target:
                continue
            full = posixpath.normpath(posixpath.join(here, target.lstrip("/"))
                                      if target.startswith("/")
                                      else posixpath.join(here, target))
            if target.startswith("/"):
                full = posixpath.normpath(target.lstrip("/"))
            candidates = [full, posixpath.join(full, "index.html")]
            exists = any(os.path.exists(os.path.join(out, c.replace("/", os.sep)))
                         for c in candidates)
            check(f"{rel}: {href} reaches something", exists, f"(looked for {candidates})")
            checked += 1
    check("the link scan actually followed links", checked >= 20, f"({checked})")


# Pages that describe the thing a preset is called after: Wi-Fi on a plane is slow, whatever
# the profile is named, and in some languages it is named exactly that. Only there may the
# words stand in a sentence. In quotes, in bold or alone in a cell they are the name.
DESCRIBED = {("packet-loss", "presets.weak_wifi"), ("bandwidth", "presets.inflight"),
             ("clumsy-alternative", "presets.inflight"), ("latency", "presets.inflight"),
             ("clumsy-alternative", "presets.modem56k"), ("ci", "presets.terrible"),
             ("home", "presets.terrible"), ("target-one-app", "presets.terrible")}


def _by_hand(page, preset, name, text):
    """Whether ``text`` of a page writes the name of a preset itself."""
    if (page, preset) not in DESCRIBED:
        return name in text
    marks = "\"'“”„‘’«»‹›「」『』"
    return re.search(rf"[{marks}>]\s*{re.escape(name)}\s*[{marks}<]", text) is not None


def test_the_pages_never_write_a_name_from_the_program_by_hand(tmp_path):
    """A preset name in the prose must come from ``lang/<code>.json``, not from memory.

    Measured, not feared: the first draft of these guides invented three Polish preset
    names and two field labels. The prose read perfectly and no test could see it,
    because a guide that tells somebody to fill in a field nobody can find is wrong in
    the same way a correct sentence is right. The pages now name them through
    ``{{app.<key>}}``, so a rename in the program either follows or fails the build.

    Field labels are not looked for: "Buffer" and "Jitter" are ordinary words that start
    sentences, so the placeholder mechanism carries them and the test below only proves
    the wiring works. That half is deliberately not airtight, and saying so is better
    than a guard with false alarms nobody trusts.
    """
    weak = ("presets.weak_wifi", "Weak Wi-Fi")
    for said in ('pick "Weak Wi-Fi" here', "„Weak Wi-Fi“", "« Weak Wi-Fi »",
                 "<strong>Weak Wi-Fi</strong>", "<td>Weak Wi-Fi</td>"):
        check(f"canary: a name is found in {said!r}", _by_hand("packet-loss", *weak, said))
    check("canary: a page that describes the thing may use the words",
          not _by_hand("packet-loss", *weak, "<td>Weak Wi-Fi. Pages load slowly.</td>"))
    check("canary: any other page may not", _by_hand("lag", *weak, "<p>Select the Weak Wi-Fi preset.</p>"))
    import json as jsonlib
    from beantester import presets
    registry = build_site.load_registry(ROOT)
    described = set()
    for code in build_site.language_codes(registry):
        # The names a page quotes are the ones of the program language it reads, which
        # is the default language's while the program has no file for this one.
        program = build_site.program_language(ROOT, registry, code)
        strings = jsonlib.load(open(os.path.join(ROOT, "lang", "%s.json" % program),
                                    encoding="utf-8"))
        names = {key: strings[key] for key in presets.PRESETS if key in strings}
        check(f"{code}: there are preset names to look for", len(names) > 10, f"({len(names)})")
        for path in sorted(glob_pages(code)):
            page, text = os.path.basename(os.path.dirname(path)), _read(path)
            described |= {(page, key) for key, name in names.items() if name in text}
            for key, name in names.items():
                check(f"{page} [{code}]: {name!r} is written by hand instead of {{{{app.{key}}}}}",
                      not _by_hand(page, key, name, text), "(use the placeholder)")
    check("every page let off still describes its thing", described == DESCRIBED, f"({DESCRIBED - described})")


def glob_pages(code):
    import glob
    return glob.glob(os.path.join(SITE, "pages", "*", "%s.html" % code))


def test_the_pages_never_call_a_signed_program_unsigned():
    """Every release since 0.5.0 is signed, and the site went on saying it was not.

    The download page said "not signed with a paid certificate" and the questions page
    "new and unsigned", in both languages, for weeks after the first signed release -
    while the README told the right story. Prose that nothing reads is prose that
    rots. The fact lives in ``legal.CODESIGN_SHA256``: while it pins a certificate, no
    page may say the program is unsigned. Emptying that constant is the day this test
    and the pages change together, which is why it fails instead of skipping.
    """
    from beantester import legal
    check("a signing certificate is pinned", bool(legal.CODESIGN_SHA256),
          "(if signing stopped, rewrite this test together with the pages)")
    # One alternative per language, each the plain way to say "not signed". A language
    # that is missing from this list is a language where the old claim could return
    # unseen, so adding a site language means adding its phrase here.
    denial = re.compile("|".join([
        r"\bunsigned\b", r"\bnot signed\b",                             # English
        r"niepodpisan", r"nie jest podpisan",                              # Polish
        r"未签名", r"没有签名", r"未簽章", r"未簽署", r"沒有簽章", r"沒有簽署",    # Chinese
        r"未署名", r"署名されていません",                                    # Japanese
        r"unsigniert", r"nicht signiert",                                  # German
        r"non sign[eé]", r"pas sign[eé]",                                  # French
        r"sin firmar", r"no est[aá] firmad",                               # Spanish
        r"n[aã]o (?:est[aá] )?assinad",                                    # Portuguese
        r"non firmat", r"non [eè] firmat",                                 # Italian
        r"tidak (?:ditandatangani|bertanda tangan)", r"belum ditandatangani",  # Indonesian
        r"не подписан", r"без подписи",                                    # Russian
        r"не підписан", r"непідписан",                                     # Ukrainian
        r"imzas[ıi]z", r"imzalanmam[ıi]ş", r"imzal[ıi] de[gğ]il",          # Turkish
        r"nepodeps", r"není podeps",                                       # Czech
        r"chưa (?:được )?ký", r"không được ký",                            # Vietnamese
        r"हस्ताक्षरित नहीं", r"बिना हस्ताक्षर", r"अहस्ताक्षरित",                # Hindi
        r"서명되지 않", r"서명이 없",                                         # Korean
        r"غير موقّع", r"غير موقَّع", r"غير موقع",                           # Arabic
        r"nesemnat", r"nu este semnat",                                    # Romanian
        r"niet ondertekend", r"niet gesigneerd",                           # Dutch
        r"ไม่ได้ลงนาม", r"ยังไม่ลงนาม", r"ไม่มีลายเซ็น",                      # Thai
    ]), re.I)
    registry = build_site.load_registry(ROOT)
    seen = 0
    for code in build_site.language_codes(registry):
        for path in sorted(glob_pages(code)):
            seen += 1
            found = denial.findall(_read(path))
            check(f"{os.path.basename(os.path.dirname(path))} [{code}]: "
                  f"does not call the program unsigned", not found, f"({found})")
    check("there are pages to read", seen > 20, f"({seen})")


def test_the_program_strings_really_reach_the_built_pages(built):
    """The other half: every ``{{app.*}}`` a page uses resolves to the program's text.

    Proves the wiring rather than the absence of hand-written copies - so a renamed
    field label shows up on the site, and a key that stops existing fails the build.
    """
    out, _ = built
    registry = build_site.load_registry(ROOT)
    pages = build_site.load_pages(ROOT, registry)
    used = 0
    for code in build_site.language_codes(registry):
        strings = build_site.load_app_strings(
            ROOT, build_site.program_language(ROOT, registry, code))
        for page in pages:
            if code not in page["languages"]:
                continue
            body = page["languages"][code]["body"]
            keys = re.findall(r"\{\{(app\.[a-z0-9_.]+)\}\}", body)
            if not keys:
                continue
            rel = posixpath.join(page["languages"][code]["dir_path"], "index.html").lstrip("/")
            target = page["output"] or rel
            text = _read(os.path.join(out, target.replace("/", os.sep)))
            for key in keys:
                check(f"{target}: {key} is a real key in the program's language file",
                      key in strings, "(missing)")
                # as render() writes it: "Reproducibility & scenario" is &amp; on a page
                check(f"{target}: the page shows {strings[key]!r} for {key}",
                      html.escape(strings[key], quote=True) in text,
                      "(not in the built page)")
                used += 1
    check("the pages use the program's strings at all", used >= 10, f"({used})")


def test_every_flag_a_page_names_is_one_the_command_line_has():
    """A command in a guide is a promise that it runs when pasted.

    The guides carry commands people copy into a terminal, and a flag that was renamed
    or never existed fails there, in front of the reader, with nothing on the site to
    say so. The program's own ``--help`` is the list of record, so this reads the
    pages (every language, source files, before any templating) and holds each
    ``--flag`` in them to it. The flags are compared as written: ``--loss-burst`` is
    not ``--loss`` followed by something.
    """
    from beantester import build_arg_parser
    known = set(re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", build_arg_parser().format_help()))
    check("the help lists the command line's flags", len(known) >= 40, f"({len(known)})")
    # The download page shows how to verify the file with the GitHub CLI and, on Linux,
    # with sha256sum, and these flags are those tools'. The Docker page starts the image
    # with `docker run` and checks it with the GitHub CLI. Named per page, so a Bean
    # command on any other page cannot hide behind them. On the Docker page itself,
    # tests/test_ci_docker_image.py holds every flag after the image to this same list.
    other_tools = {"download": {"--repo", "--predicate-type", "--ignore-missing"},
                   "docker": {"--rm", "--network", "--cap-add", "--pid", "--security-opt",
                              "--privileged", "--owner", "--predicate-type"}}
    seen = 0
    for path in sorted(glob.glob(os.path.join(SITE, "pages", "*", "*.html"))):
        rel = os.path.relpath(path, SITE).replace(os.sep, "/")
        page = rel.split("/")[1]
        for flag in sorted(set(re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", _read(path)))):
            if flag in other_tools.get(page, ()):
                continue
            check(f"{rel}: {flag} is a flag the program has", flag in known)
            seen += 1
    check("the pages name flags at all", seen >= 100, f"({seen})")


def test_the_exit_codes_on_the_page_are_the_programs_exit_codes(built):
    """A hand-written table of exit codes is a second copy of ``exitcodes.py``.

    It is on the site because a pipeline author needs it, and it is guarded because
    the whole point of that table is that a build can trust the numbers. Until the
    table is generated (which is the honest fix), this is what stands between it and
    a silent divergence.
    """
    from beantester import exitcodes
    out, written = built
    codes = {value for name, value in vars(exitcodes).items()
             if name.isupper() and isinstance(value, int)}
    check("there are exit codes to look for", len(codes) >= 8, f"({sorted(codes)})")
    # Selected through the registry, not by substring: the first version matched
    # "limit-predkosci" because it contains "ci", and then asserted that a page about
    # speed limits lists every exit code.
    registry = build_site.load_registry(ROOT)
    ci = [p for p in build_site.load_pages(ROOT, registry) if p["id"] == "ci"]
    check("the CI page is in the registry", len(ci) == 1, f"({[p['id'] for p in ci]})")
    pages = [posixpath.join(ci[0]["languages"][code]["dir_path"], "index.html").lstrip("/")
             for code in ci[0]["codes"]]
    for rel in pages:
        text = _read(os.path.join(out, rel.replace("/", os.sep)))
        listed = {int(n) for n in re.findall(r"<td>(\d+)(?:\s*/\s*\d+)?</td>", text)}
        listed |= {int(n) for n in re.findall(r"<td>\d+\s*/\s*(\d+)</td>", text)}
        missing = sorted(codes - listed)
        check(f"{rel}: every exit code the program can return is on the page", not missing,
              f"(missing {missing}, found {sorted(listed)})")


# -- the layer search engines read ---------------------------------------------- #

def test_every_indexable_page_declares_itself_canonical(built):
    """One canonical, absolute, and pointing at the page it sits on.

    A relative or missing canonical lets a crawler pick which of several addresses
    is the real one, and a canonical copied from another page hands the ranking to
    that page. Both are silent.
    """
    out, written = built
    base = build_site.load_registry(ROOT)["base_url"]
    for rel in [p for p in written if p.endswith("index.html")]:
        page = _read(os.path.join(out, rel.replace("/", os.sep)))
        found = re.findall(r'<link rel="canonical" href="([^"]+)">', page)
        check(f"{rel}: exactly one canonical", len(found) == 1, f"({found})")
        expected = "%s/%s" % (base, rel[:-len("index.html")])
        check(f"{rel}: the canonical is this page, absolute", found[0] == expected,
              f"(got {found[0]}, expected {expected})")


def test_the_language_annotations_are_reciprocal_with_one_x_default(built):
    """Google's two hard requirements for hreflang, checked across the real files.

    Each version must list ITSELF as well as every other, or the whole set can be
    ignored - so this reads every page and compares the sets, rather than trusting
    that one generator wrote them all the same way. And exactly one ``x-default``,
    because two is undefined behaviour dressed as thoroughness.
    """
    out, _ = built
    registry = build_site.load_registry(ROOT)
    base = registry["base_url"]
    default = registry["default_language"]
    # Derived per PAGE, not per language: every page has its own localised address in
    # each language, so a set of expectations built from the language directories
    # alone would only ever have described the home page. The first version of this
    # test did exactly that and passed until a second page existed.
    pages = [p for p in build_site.load_pages(ROOT, registry) if not p["output"]]
    check("there are pages to compare", len(pages) >= 2, f"({len(pages)})")
    for page in pages:
        expected = {code: "%s/%s" % (base, entry["dir_path"] + "/" if entry["dir_path"] else "")
                    for code, entry in page["languages"].items()}
        for code in page["codes"]:
            rel = posixpath.join(page["languages"][code]["dir_path"], "index.html").lstrip("/")
            text = _read(os.path.join(out, rel.replace("/", os.sep)))
            pairs = dict(re.findall(
                r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">', text))
            for other, url in expected.items():
                check(f"{rel}: lists {other} (including itself)", pairs.get(other) == url,
                      f"(got {pairs.get(other)}, expected {url})")
            x_default = re.findall(r'hreflang="x-default" href="([^"]+)"', text)
            check(f"{rel}: exactly one x-default", len(x_default) == 1, f"({x_default})")
            check(f"{rel}: x-default is the default language",
                  x_default[0] == expected[default], f"({x_default[0]})")


def test_the_social_card_says_the_same_thing_as_the_page(built):
    """A card that contradicts the page is what gets shared, not the page."""
    out, written = built
    for rel in [p for p in written if p.endswith("index.html")]:
        page = _read(os.path.join(out, rel.replace("/", os.sep)))
        title = re.search(r"<title>(.*?)</title>", page, re.S).group(1)
        desc = re.search(r'<meta name="description" content="(.*?)">', page, re.S).group(1)
        canonical = re.search(r'<link rel="canonical" href="([^"]+)">', page).group(1)
        meta = dict(re.findall(r'<meta (?:property|name)="((?:og|twitter):[^"]+)" '
                               r'content="([^"]*)">', page))
        for key, value in (("og:title", title), ("og:description", desc),
                           ("og:url", canonical), ("twitter:title", title),
                           ("twitter:description", desc)):
            check(f"{rel}: {key} matches the page", meta.get(key) == value,
                  f"(got {meta.get(key)!r})")
        for key in ("og:type", "og:site_name", "og:image", "og:locale", "twitter:card",
                    "twitter:image", "og:image:alt", "twitter:image:alt"):
            check(f"{rel}: {key} is set", meta.get(key), "(missing)")


def test_the_card_image_reports_the_size_the_file_really_has(built):
    """Dimensions read from the PNG, not typed next to it.

    A number typed into a registry beside an image is a number that stops being true
    the day the image is replaced, and a card with wrong dimensions reflows or crops
    in somebody else's timeline, where we never see it.
    """
    out, written = built
    registry = build_site.load_registry(ROOT)
    source = build_site.asset_source(registry, ROOT, registry["og_image"])
    width, height = build_site._png_size(source)
    check("the card image is a PNG with real dimensions", width > 0 and height > 0,
          f"({width}x{height})")
    for rel in [p for p in written if p.endswith("index.html")]:
        page = _read(os.path.join(out, rel.replace("/", os.sep)))
        check(f"{rel}: the declared width is the file's width",
              f'content="{width}"' in page, f"({width})")
        check(f"{rel}: the declared height is the file's height",
              f'content="{height}"' in page, f"({height})")


def test_the_pictures_of_the_window_are_not_stretched_on_any_page(built):
    """Every page types a picture's width and height, so the text below does not jump while
    the file loads. A new picture of another shape is drawn stretched until all of them are
    changed."""
    out, written = built
    files = {os.path.basename(asset["target"]): os.path.join(ROOT, asset["source"])
             for asset in build_site.load_registry(ROOT)["assets"] if "/window-" in asset["source"]}
    check("there are pictures of the window", len(files) >= 3, f"({sorted(files)})")
    shapes = {name: build_site._png_size(path) for name, path in files.items()}

    def stretched(page):
        """(the pictures of the window on a page, those whose typed size has another shape)."""
        shown = re.findall(r'assets/(window-[a-z]+[.]png)"[^>]*?width="([0-9]+)" height="([0-9]+)"', page)
        return [name for name, *_ in shown], [
            (name, w, h) for name, w, h in shown
            if name not in shapes or int(h) != round(int(w) * shapes[name][1] / shapes[name][0])]

    square = 'assets/window-live.png" width="820" height="820"'
    check("a square picture would be noticed",
          stretched(square) == (["window-live.png"], [("window-live.png", "820", "820")]))
    seen = {}                           # {a picture: the languages that show it}
    for rel in [p for p in written if p.endswith("index.html")]:
        page = _read(os.path.join(out, rel.replace("/", os.sep)))
        shown, wrong = stretched(page)
        for name in shown:
            seen.setdefault(name, set()).add(re.search(r'<html[^>]* lang="([^"]+)"', page)[1])
        check(f"{rel}: the pictures keep their shape", not wrong, f"({wrong}, the files: {shapes})")
    everywhere = set().union(*seen.values())
    check("all the languages are looked at", len(everywhere) == len(build_site.load_registry(ROOT)["languages"]))
    missing = {name: sorted(everywhere - seen.get(name, set())) for name in files}
    check("every picture is shown in every language", not any(missing.values()), f"({missing})")


def test_the_card_type_fits_the_shape_of_the_card_image(built):
    """A banner needs the large card and a square icon the small one.

    ``summary_large_image`` crops to roughly 2:1 and ``summary`` shows a thumbnail, so a
    banner under the small card (or an icon under the large one) is shrunk or cropped
    in somebody else's timeline, where nobody here sees it. The two are chosen
    together, so this ties them: it fails the day one of them is replaced alone.
    """
    out, written = built
    registry = build_site.load_registry(ROOT)
    width, height = build_site._png_size(
        build_site.asset_source(registry, ROOT, registry["og_image"]))
    expected = "summary_large_image" if width >= 1.5 * height else "summary"
    for rel in [p for p in written if p.endswith("index.html")]:
        page = _read(os.path.join(out, rel.replace("/", os.sep)))
        check(f"{rel}: the card type fits a {width}x{height} image",
              f'name="twitter:card" content="{expected}"' in page, f"(wanted {expected})")


def test_the_browser_chrome_colour_comes_from_the_programs_palette(built):
    """`theme-color` paints the address bar on a phone, so it is a colour like any
    other: it lives in theme.py or it becomes a second dark theme."""
    out, written = built
    registry = build_site.load_registry(ROOT)
    expected = build_site.palette(ROOT, registry["palette"])["--bg"]
    for rel in [p for p in written if p.endswith(".html")]:
        page = _read(os.path.join(out, rel.replace("/", os.sep)))
        check(f"{rel}: theme-color is the page background from theme.py",
              f'<meta name="theme-color" content="{expected}">' in page, f"({expected})")


def test_the_structured_data_invents_neither_a_rating_nor_a_version(built):
    """The honest half of the schema, and the half a later session might "fix".

    Google's software-app rich result needs ``aggregateRating`` or ``review``. This
    project has neither, so the markup is not rich-result eligible - and the fix for
    that is NOT to write a number down. A rating nobody gave is a fabricated review.
    ``softwareVersion`` is absent for the same reason the page prints no version: the
    file naming it names the NEXT release from the moment it is bumped.
    """
    import json as jsonlib
    out, written = built
    blocks = 0
    for rel in [p for p in written if p.endswith(".html")]:
        page = _read(os.path.join(out, rel.replace("/", os.sep)))
        for raw in re.findall(r'<script type="application/ld\+json">\n(.*?)\n</script>',
                              page, re.S):
            blocks += 1
            check(f"{rel}: the block does not close its own script element",
                  "</script>" not in raw)
            data = jsonlib.loads(raw.replace("\\u003c", "<"))
            # Two kinds are expected now, and an unexpected third one is a finding:
            # this test used to assert that EVERY block is a SoftwareApplication, which
            # was true until the breadcrumbs arrived and then failed for the right
            # reason. The allow list keeps that signal instead of dropping the check.
            kind = data.get("@type")
            check(f"{rel}: {kind} is a kind this site publishes on purpose",
                  kind in ("SoftwareApplication", "BreadcrumbList"), f"({kind})")
            if kind != "SoftwareApplication":
                continue
            for field in ("name", "url", "operatingSystem", "downloadUrl"):
                check(f"{rel}: {field} is set", data.get(field), "(missing)")
            check(f"{rel}: a free app declares the price Google requires",
                  data.get("offers", {}).get("price") == "0", f"({data.get('offers')})")
            for invented in ("aggregateRating", "review", "ratingValue", "softwareVersion"):
                check(f"{rel}: no {invented} (nobody gave us one)", invented not in data)
    check("the site carries structured data at all", blocks >= 1, f"({blocks})")


def test_every_guide_carries_the_trail_back_to_the_home_page(built):
    """A breadcrumb, in the language of the page, generated from the registry.

    Found by measuring the built output rather than by reading the plan: the guides
    carried no structured data at all, because the idea had been waved off with "flat
    pages have no hierarchy". Home -> page is the hierarchy, and it is what a search
    result shows instead of a bare URL.

    The home page must NOT have one (a trail of length one says nothing) and neither
    must the error page, which asks not to be indexed at all.
    """
    import json as jsonlib
    out, _ = built
    registry = build_site.load_registry(ROOT)
    base = registry["base_url"]
    pages = build_site.load_pages(ROOT, registry)
    home = next(p for p in pages if p["id"] == "home")

    def trails(rel):
        text = _read(os.path.join(out, rel.replace("/", os.sep)))
        found = []
        for raw in re.findall(r'<script type="application/ld\+json">\n(.*?)\n</script>',
                              text, re.S):
            data = jsonlib.loads(raw.replace("\\u003c", "<"))
            if data.get("@type") == "BreadcrumbList":
                found.append(data["itemListElement"])
        return found

    check("the home page has no trail",
          not trails("index.html"), "(a one-step trail says nothing)")
    check("the error page has no trail", not trails("404.html"), "(it is noindex)")

    seen = 0
    for page in pages:
        if page["output"] or page["id"] == "home":
            continue
        for code in page["codes"]:
            rel = posixpath.join(page["languages"][code]["dir_path"], "index.html").lstrip("/")
            found = trails(rel)
            check(f"{rel}: exactly one breadcrumb trail", len(found) == 1, f"({len(found)})")
            steps = found[0]
            check(f"{rel}: the trail is home then this page", len(steps) == 2, f"({steps})")
            check(f"{rel}: it starts at the home page of this language",
                  steps[0]["item"] == "%s/%s" % (
                      base, home["languages"][code]["dir_path"] + "/"
                      if home["languages"][code]["dir_path"] else ""),
                  f"({steps[0]['item']})")
            check(f"{rel}: it names the page with its own label",
                  steps[1]["name"] == page["languages"][code]["link_text"],
                  f"({steps[1]['name']!r})")
            check(f"{rel}: both steps are absolute",
                  all(step["item"].startswith(base) for step in steps), f"({steps})")
            seen += 1
    check("there were trails to check", seen >= 4, f"({seen})")


def test_the_sitemap_lists_exactly_the_pages_that_may_be_indexed(built):
    """Both directions: every indexable page is in it, and nothing else is.

    A missing page is a page Google finds late. An extra entry is worse - a sitemap
    that lists a 404 or a noindex page is a sitemap Search Console reports as broken,
    and the report is about the sitemap, not about the page.
    """
    from xml.etree import ElementTree
    out, written = built
    base = build_site.load_registry(ROOT)["base_url"]
    xml = _read(os.path.join(out, "sitemap.xml"))
    root = ElementTree.fromstring(xml)
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    listed = sorted(node.text for node in root.findall("s:url/s:loc", ns))
    indexable = sorted("%s/%s" % (base, rel[:-len("index.html")])
                       for rel in written if rel.endswith("index.html"))
    check("the sitemap lists every indexable page", listed == indexable,
          f"(only in one: {set(listed) ^ set(indexable)})")
    check("the 404 page is not offered as a destination",
          not any("404" in loc for loc in listed), f"({listed})")
    check("every entry is absolute", all(loc.startswith(base) for loc in listed))


def test_the_sitemap_is_the_shape_a_validator_will_accept(built):
    """Nothing in the file except the sitemap namespace - no foreign elements.

    🔴 This is a fixed bug with a guard, not a precaution. The first sitemap carried
    the language alternates as ``xhtml:link``, which is the form Google documents, and
    it made the file **fail XSD validation**: ``tUrl`` in the official schema ends with
    ``<xsd:any namespace="##other" processContents="strict"/>``, and *strict* means a
    validator must resolve a schema for the foreign element. Nothing imports an XHTML
    schema, so validators reject the document while Google accepts it - and a file a
    validator calls broken is a signal nobody can tell apart from a real fault.

    The alternates were removed rather than defended: the reciprocal ``hreflang`` set
    already sits in the head of every page, and one method is what Google asks for.
    """
    from xml.etree import ElementTree
    out, written = built
    registry = build_site.load_registry(ROOT)
    ns = "http://www.sitemaps.org/schemas/sitemap/0.9"
    root = ElementTree.fromstring(_read(os.path.join(out, "sitemap.xml")))
    check("the root is a urlset in the sitemap namespace", root.tag == "{%s}urlset" % ns,
          f"({root.tag})")

    allowed = {"{%s}%s" % (ns, name) for name in ("loc", "lastmod", "changefreq", "priority")}
    urls = list(root)
    check("there are url entries", urls, "(none)")
    for url in urls:
        check("every child of urlset is a url", url.tag == "{%s}url" % ns, f"({url.tag})")
        kinds = [child.tag for child in url]
        foreign = [tag for tag in kinds if tag not in allowed]
        check("no foreign-namespace elements inside url (strict validation rejects them)",
              not foreign, f"({foreign})")
        check("exactly one loc", kinds.count("{%s}loc" % ns) == 1, f"({kinds})")

    locs = [url.find("{%s}loc" % ns).text for url in urls]
    check("every address is absolute",
          all(loc.startswith(registry["base_url"]) for loc in locs), f"({locs[:3]})")
    check("no address is listed twice", len(set(locs)) == len(locs),
          f"({len(locs) - len(set(locs))} duplicates)")
    pages = [p for p in build_site.load_pages(ROOT, registry) if not p["output"]]
    expected = len(pages) * len(build_site.language_codes(registry))
    check(f"every page in every language is listed ({expected})", len(locs) == expected,
          f"(got {len(locs)})")


def test_the_reference_tables_are_generated_from_the_registries(built):
    """The three tables on the reference page come from the program, not from prose.

    This is the drift the site could not otherwise avoid: seventeen profiles,
    twenty-nine flags and ten exit codes are exactly the kind of list that is copied
    once and then quietly disagrees with the program for years.
    """
    from beantester import exitcodes, fields, presets
    out, written = built
    registry = build_site.load_registry(ROOT)
    ref = next(p for p in build_site.load_pages(ROOT, registry) if p["id"] == "reference")
    for code in ref["codes"]:
        app = build_site.load_app_strings(
            ROOT, build_site.program_language(ROOT, registry, code))
        rel = posixpath.join(ref["languages"][code]["dir_path"], "index.html").lstrip("/")
        text = _read(os.path.join(out, rel.replace("/", os.sep)))
        for key in presets.PRESETS:
            name = app["app." + key]
            check(f"{rel}: the profile {name!r} is in the table", f"<td>{html.escape(name)}</td>" in text,
                  "(missing row)")
        for field in fields.FIELD_DEFS:
            if getattr(field, "cli", None):
                check(f"{rel}: --{field.cli} is in the table",
                      f"<code>--{field.cli}</code>" in text, "(missing row)")
            check(f"{rel}: {field.key} has its own entry to link to",
                  f'<dt id="setting-{field.key}">' in text, "(missing entry)")
        # A range is written the way a reader types it: "%g" printed the speed limit's
        # upper bound as 1e+07.
        check(f"{rel}: no range in scientific notation", "e+0" not in text, "(1e+07?)")
        for name, value in vars(exitcodes).items():
            if name.isupper() and isinstance(value, int):
                check(f"{rel}: exit code {value} is in the table", f"<td>{value}</td>" in text,
                      "(missing row)")


def test_the_scenario_table_lists_exactly_what_ships(built):
    """Every scenario file appears, and nothing that is not a file does.

    The numbers - steps, length, whether it repeats - are read out of the JSON rather
    than described, because a sentence about a timeline is exactly the kind of prose
    that survives the timeline being edited. Both directions: a new scenario has to show
    up, and a row cannot name a file that is gone.
    """
    import glob
    out, _ = built
    registry = build_site.load_registry(ROOT)
    page = next(p for p in build_site.load_pages(ROOT, registry) if p["id"] == "scenarios")
    shipped = sorted(os.path.basename(p) for p in
                     glob.glob(os.path.join(ROOT, "scenarios", "*.json")))
    check("the program ships scenarios to list", len(shipped) >= 5, f"({shipped})")
    for code in page["codes"]:
        rel = posixpath.join(page["languages"][code]["dir_path"], "index.html").lstrip("/")
        text = _read(os.path.join(out, rel.replace("/", os.sep)))
        listed = re.findall(r"<td><code>([^<]+\.json)</code></td>", text)
        check(f"{rel}: every shipped scenario is in the table", sorted(listed) == shipped,
              f"(only in one: {set(listed) ^ set(shipped)})")


def test_no_page_writes_its_own_table_of_exit_codes(tmp_path):
    """The CI page used to carry a hand-typed copy. It uses the generated one now.

    Kept as a guard rather than as a memory: a second table is easy to add and hard to
    notice, and the whole argument for generating this one was that a pipeline author
    trusts the numbers.
    """
    import glob
    from beantester import exitcodes
    codes = sorted(str(value) for name, value in vars(exitcodes).items()
                   if name.isupper() and isinstance(value, int))
    offenders = []
    for path in glob.glob(os.path.join(SITE, "pages", "*", "*.html")):
        text = _read(path)
        rows = re.findall(r"<td>(\d+)</td>", text)
        if len([c for c in rows if c in codes]) >= 3:
            offenders.append(os.path.relpath(path, ROOT))
    check("no page body lists exit codes by hand (use {{page.exit_code_table}})",
          not offenders, f"({offenders})")


def test_every_exit_code_has_a_sentence_in_every_language():
    """A new exit code must not reach the site as a blank row.

    The program prints its own table in English only (convention 3), so the sentence
    lives in the site's language files - which means it needs the same completeness
    rule as everything else there.
    """
    import json as jsonlib
    from beantester import exitcodes
    registry = build_site.load_registry(ROOT)
    names = [name for name, value in vars(exitcodes).items()
             if name.isupper() and isinstance(value, int)]
    check("there are exit codes to describe", len(names) >= 8, f"({names})")
    for code in build_site.language_codes(registry):
        strings = jsonlib.load(open(os.path.join(SITE, "i18n", "%s.json" % code),
                                    encoding="utf-8"))
        for name in names:
            key = "exit.%s" % name.lower()
            check(f"{code}: {key} has a sentence", strings.get(key, "").strip(), "(missing)")


def _site_strings(code):
    import json as jsonlib
    return jsonlib.load(open(os.path.join(SITE, "i18n", "%s.json" % code), encoding="utf-8"))


def test_every_setting_is_explained_and_every_explanation_names_a_setting():
    """The reference page says what each setting does, and only settings that exist.

    A new field fails the build until it has a sentence (``explained`` raises); this
    is the other direction: a field that was removed or renamed must not leave its
    sentence behind, translated 22 times and read by nothing.
    """
    from beantester import fields
    strings = _site_strings("en")
    written = sorted(key[len("setting."):] for key in strings if key.startswith("setting."))
    check("there are explanations to compare", len(written) >= 40, f"({len(written)})")
    check("every explanation names a setting the program has",
          not set(written) - set(fields.FIELDS), f"({sorted(set(written) - set(fields.FIELDS))})")
    check("every setting has an explanation",
          not set(fields.FIELDS) - set(written), f"({sorted(set(fields.FIELDS) - set(written))})")


def test_every_command_line_option_is_explained_once(built):
    """Every option the parser accepts is on the site: a setting's flag on the reference
    page, everything else once on the command-line page, and no sentence is left for an
    option the parser no longer has."""
    options = build_site.cli_options()
    check("there are options beyond the settings", len(options) >= 20, f"({len(options)})")
    grouped = [name for _, names in build_site.CLI_GROUPS for name in names]
    check("each option sits in exactly one group",
          sorted(grouped) == sorted(options), f"({sorted(set(grouped) ^ set(options))})")
    dests = {action.dest for action in options.values()}
    written = {key[len("flag."):] for key in _site_strings("en") if key.startswith("flag.")}
    check("every option has a sentence and every sentence an option",
          written == dests, f"({sorted(written ^ dests)})")
    out, _ = built
    registry = build_site.load_registry(ROOT)
    page = next(p for p in build_site.load_pages(ROOT, registry) if p["id"] == "cli")
    for code in page["codes"]:
        rel = posixpath.join(page["languages"][code]["dir_path"], "index.html").lstrip("/")
        text = _read(os.path.join(out, rel.replace("/", os.sep)))
        for name in options:
            check(f"{rel}: {name} has its own entry", f'<dt id="flag-{name[2:]}">' in text,
                  "(missing entry)")


_EXAMPLE = re.compile(r'<code data-kind="(process|ip|port)(-wrong)?">(.*?)</code>', re.S)


def _example_verdicts(text):
    """``(kind, expression, meant_to_fail, error)`` for every marked example in a page:
    ``error`` is the parser's message, or ``None`` when the expression parses."""
    from beantester import matchers
    kinds = {"process": (matchers.KIND_PROCESS, None), "ip": (matchers.KIND_IP, None),
             "port": (matchers.KIND_INT, (0, 65535))}
    out = []
    for kind, wrong, raw in _EXAMPLE.findall(text):
        expression = html.unescape(raw)
        matcher_kind, bounds = kinds[kind]
        try:
            matchers.validate_matcher(expression, matcher_kind, bounds=bounds)
            error = None
        except ValueError as exc:
            error = str(exc)
        out.append((kind, expression, bool(wrong), error))
    return out


def test_every_syntax_example_says_what_the_parser_does():
    """An example of the filter syntax is checked against the program's parser, on every
    language's page: one shown as working must parse, one shown as a mistake must be
    refused. Prose about syntax rots silently, and an example the program refuses sends
    a reader looking for a fault in their own typing."""
    canary = _example_verdicts('<code data-kind="port">80,!</code>'
                               '<code data-kind="ip-wrong">10.0.0.1</code>')
    check("canary: a broken example and a working 'mistake' are both caught",
          [(c[2], c[3] is None) for c in canary] == [(False, False), (True, True)], f"({canary})")
    pages = sorted(glob.glob(os.path.join(SITE, "pages", "syntax", "*.html")))
    check("the syntax page exists in every language", len(pages) == 22, f"({len(pages)})")
    for path in pages:
        verdicts = _example_verdicts(_read(path))
        check(f"{os.path.basename(path)}: there are examples to check", len(verdicts) >= 30,
              f"({len(verdicts)})")
        for kind, expression, meant_to_fail, error in verdicts:
            if meant_to_fail:
                check(f"{os.path.basename(path)}: {expression!r} ({kind}) is refused",
                      error is not None, "(the parser accepts it)")
            else:
                check(f"{os.path.basename(path)}: {expression!r} ({kind}) parses",
                      error is None, f"({error})")


def test_every_counter_column_and_csv_column_is_explained():
    """The statistics page explains every number of the Live page, every column of the
    Connections page and every column of the connections CSV, and no sentence is left
    for one that is gone."""
    shown = {key for _title, found in build_site.live_counters() for key, _name, _tip in found}
    check("the counters only Linux has are among them", {"kernel_bypassed", "driver_dropped"} <= shown)
    columns = {column.key for column in build_site.connection_columns()}
    header = build_site._literal(ROOT, build_site.CSV_EXPORT, "CONN_CSV_HEADER")
    strings = _site_strings("en")
    counters = {k[len("counter."):] for k in strings if k.startswith("counter.")}
    written = {k[len("column."):] for k in strings if k.startswith("column.")}
    own = {k[len("csv.conn."):] for k in strings if k.startswith("csv.conn.")}
    check("every counter, and no other", counters == shown, f"({sorted(counters ^ shown)})")
    written.discard("hidden")       # the sentence of every column a person has to turn on
    check("every column, and no other", written == columns, f"({sorted(written ^ columns)})")
    mapped = set(build_site.CONN_CSV_TABLE_COLUMN)
    check("the CSV map names only real CSV and table columns",
          mapped <= set(header) and set(build_site.CONN_CSV_TABLE_COLUMN.values()) <= columns,
          f"({sorted(mapped - set(header))})")
    check("every CSV column is a table column or has its own sentence, never both",
          own == set(header) - mapped, f"({sorted(own ^ (set(header) - mapped))})")


def test_every_scenario_key_action_and_shipped_file_is_explained():
    """The scenarios page explains each key and action the validator accepts and says
    what each shipped file reproduces; a sentence left for a key, an action or a file
    that is gone fails here, since the build only notices the missing ones."""
    from beantester import scenario
    strings = _site_strings("en")
    keys = {k[len("scenario.key."):] for k in strings if k.startswith("scenario.key.")}
    actions = {k[len("scenario.action."):] for k in strings if k.startswith("scenario.action.")}
    files = {k[len("scenario.file."):] for k in strings if k.startswith("scenario.file.")}
    shipped = {name[:-len(".json")] for name in build_site.scenario_files(ROOT)}
    check("every key the validator accepts, and no other",
          keys == set(scenario.FILE_KEYS) | set(scenario.STEP_KEYS), f"({sorted(keys)})")
    check("every action, and no other", actions == set(scenario.ACTIONS), f"({sorted(actions)})")
    check("every shipped file, and no other", files == shipped, f"({sorted(files ^ shipped)})")


def test_every_explanation_was_read_against_the_program_text_it_explains():
    """A site sentence about a setting was checked against what the program says of it.

    The program describes each setting three times (tooltip, help sheet, ``--help``);
    the site describes it a fourth time, in 22 languages. When the program's English
    changes, the setting has probably changed, and nothing else would notice that the
    site still describes the old one. ``site/doc-sources.json`` records the program text
    each sentence was last read against.
    """
    import json as jsonlib
    recorded = jsonlib.load(open(os.path.join(ROOT, build_site.DOC_SOURCES), encoding="utf-8"))
    current = build_site.doc_sources(ROOT)
    changed = sorted(key for key in current if recorded.get(key) != current[key])
    gone = sorted(set(recorded) - set(current))
    check("the program's text is the one the site sentences were read against",
          not changed and not gone,
          f"(changed: {changed}; no longer in the program: {gone}. Re-read those sentences "
          f"in site/i18n/*.json, in every language, then run "
          f"python tools/build_site.py --stamp-sources)")


def test_the_explanation_fingerprint_moves_with_the_program_text(tmp_path, monkeypatch):
    """Canary for the check above: a changed tooltip changes that setting's fingerprint
    and no other, and a fingerprint that never moved would let every change through."""
    import json as jsonlib
    os.makedirs(os.path.join(str(tmp_path), "lang"))
    shutil.copytree(os.path.join(ROOT, "scenarios"), os.path.join(str(tmp_path), "scenarios"))
    strings = jsonlib.load(open(os.path.join(ROOT, "lang", "en.json"), encoding="utf-8"))
    path = os.path.join(str(tmp_path), "lang", "en.json")
    with open(path, "w", encoding="utf-8") as handle:
        jsonlib.dump(strings, handle)
    before = build_site.doc_sources(str(tmp_path))
    check("the copy reads like the real tree", before == build_site.doc_sources(ROOT))
    strings["tips.loss"] = strings["tips.loss"] + " Changed."
    with open(path, "w", encoding="utf-8") as handle:
        jsonlib.dump(strings, handle)
    shipped = os.path.join(str(tmp_path), "scenarios", "cafe-wifi.json")
    with open(shipped, "a", encoding="utf-8") as handle:
        handle.write("\n")
    # A counter that explains itself with another text.
    monkeypatch.setattr(build_site.counters, "LARGE", tuple(
        (*large[:4], "tips.stat_queue") if large[0] == "seen" else large for large in build_site.counters.LARGE))
    after = build_site.doc_sources(str(tmp_path))
    moved = sorted(key for key in before if before[key] != after[key])
    check("only what changed moves",
          moved == ["counter.seen", "scenario.file.cafe-wifi", "setting.loss"], f"({moved})")


def _english_copies(english, translated, shortest=40):
    """Keys whose translation is still the English sentence. Short texts may match on
    purpose (the site's name, "Code", "Pages"), so only sentences count."""
    return sorted(key for key, value in translated.items()
                  if key != "_meta" and value == english.get(key) and len(value) >= shortest)


def test_no_translation_is_left_as_the_english_sentence():
    """A language forgotten after ``internal_tools/site_i18n.py fill`` would ship in English.

    The fill copies new keys into every translation so the build stays green while the
    translations are written, and every other check passes on a copy.
    """
    check("canary: a copied sentence is found",
          _english_copies({"k": "A sentence long enough to be a sentence."},
                          {"k": "A sentence long enough to be a sentence."}) == ["k"])
    registry = build_site.load_registry(ROOT)
    english = _site_strings(registry["default_language"])
    for code in build_site.language_codes(registry):
        if code == registry["default_language"]:
            continue
        left = _english_copies(english, _site_strings(code))
        check(f"{code}: every sentence is translated", not left, f"(still English: {left[:6]})")


def test_every_home_page_links_the_articles_written_about_the_tool(built):
    """Each article under its own title, a plain link, and its language said where it differs.

    A backlink: the sites that wrote about the tool get a link a search engine follows,
    so no ``rel`` may ask it not to. The title is the article's own, in its language.
    """
    registry = build_site.load_registry(ROOT)
    articles = registry.get("articles", [])
    check("there are articles to link", len(articles) >= 2, f"({articles})")
    texts = {"articles.lang.en": "(in English)", "articles.lang.pl": "(in Polish)"}
    one = [{"title": "T", "site": "S", "language": "pl", "url": "https://example.test/a"}]
    check("canary: an article in another language says which",
          "(in Polish)" in str(build_site.article_links({"articles": one}, texts, "en")))
    check("canary: an article in the page's own language says nothing more",
          "(in Polish)" not in str(build_site.article_links({"articles": one}, texts, "pl")))
    try:
        build_site.article_links({"articles": [{**one[0], "language": "de"}]}, texts, "en")
        check("canary: an article in a language with no label fails the build", False)
    except KeyError:
        pass
    def has_lang(attributes, code):
        return re.search(r'(?:^|\s)lang="%s"' % re.escape(code), attributes) is not None
    check("canary: hreflang alone is not a lang", not has_lang(' href="x" hreflang="pl"', "pl"))
    check("a lang after hreflang is found", has_lang(' hreflang="pl" lang="pl"', "pl"))
    good = {"title": "T", "site": "S", "language": "pl", "url": "https://example.test/a"}
    for what, bad in {"an http address": {**good, "url": "http://example.test/a"},
                      "no address": {**good, "url": ""}, "no title": {**good, "title": " "},
                      "a language the site lacks": {**good, "language": "xx"}}.items():
        try:
            build_site._check_articles([bad], ["en", "pl"])
            check(f"canary: the registry refuses {what}", False)
        except build_site.SiteError:
            pass
    build_site._check_articles([good], ["en", "pl"])
    out, written = built
    homes = [posixpath.join(lang["dir"], "index.html") for lang in registry["languages"]]
    check("every language has a home page", all(h in written for h in homes),
          f"({[h for h in homes if h not in written]})")
    for rel in homes:
        text = _read(os.path.join(out, rel.replace("/", os.sep)))
        for entry in articles:
            link = re.search(r'<a href="%s"([^>]*)>([^<]*)</a>' % re.escape(entry["url"]), text)
            check(f"{rel}: links {entry['site']}", link is not None, "(missing)")
            if link:
                check(f"{rel}: {entry['site']} in its own language",
                      has_lang(link.group(1), entry["language"]), f"({link.group(1)})")
                check(f"{rel}: {entry['site']} is a plain link", "rel=" not in link.group(1),
                      f"({link.group(1)})")
                check(f"{rel}: {entry['site']} under its own title",
                      html.unescape(link.group(2)) == entry["title"], f"({link.group(2)})")


def _readme_features(text):
    """The README's "What it can do", as ``(name, sentence)``, each on one line."""
    block = text.split("**What it can do**", 1)[1].split("<p align", 1)[0]
    items = re.split(r"(?m)^- ", block)[1:]
    return [re.fullmatch(r"\*\*(.+?)\*\* - (.+)", " ".join(item.split())).groups()
            for item in items]


def _feature_differences(readme, site):
    """What the two lists disagree on. The site's program words stand for anything here:
    the README writes them out, and the site takes them from the program."""
    if [name for name, _ in readme] != [name for name, _ in site]:
        return sorted({name for name, _ in readme} ^ {name for name, _ in site}) or ["the order"]
    different = []
    for (name, said), (_, sentence) in zip(readme, site, strict=True):
        pattern = ".+?".join(re.escape(part) for part in re.split(r"\{\{.*?\}\}", sentence))
        if not re.fullmatch(pattern, said[:1].upper() + said[1:]):
            different.append(name)
    return different


def test_the_home_page_lists_every_feature_the_readme_does(built):
    """One list of features, on the home page, in its structured data and in llms.txt.

    The home page is what a visitor and an AI assistant read first, often the only thing.
    A feature added to the README and forgotten here would not exist for either.
    """
    registry = build_site.load_registry(ROOT)
    english = _read_json(os.path.join(SITE, "i18n", "en.json"))
    site = [(english["feature.%s.name" % f], english["feature.%s.text" % f]) for f in registry["features"]]
    readme = _readme_features(_read(os.path.join(ROOT, "README.md")))
    check("the README's list was found", len(readme) >= 20, f"({len(readme)})")
    check("canary: a feature only the README has is named",
          _feature_differences([*readme, ("New thing", "it does more.")], site) == ["New thing"])
    check("canary: a sentence that says something else is named",
          _feature_differences([(readme[0][0], "no delay at all."), *readme[1:]], site) == [readme[0][0]])
    check("canary: another order is seen", _feature_differences(readme[::-1], site) == ["the order"])
    different = _feature_differences(readme, site)
    check("the site and the README say the same", not different, f"({different})")

    out, _written = built
    for lang in registry["languages"]:
        code, folder = lang["code"], os.path.join(out, lang["dir"].replace("/", os.sep))
        words = _read_json(os.path.join(SITE, "i18n", code + ".json"))
        names = [words["feature.%s.name" % f] for f in registry["features"]]
        page = _read(os.path.join(folder, "index.html"))
        shown = re.search(r'<ul class="features">(.*?)</ul>', page, re.S)
        items = re.findall(r"<li><strong>(.*?)</strong><p>(.+?)</p></li>", shown.group(1)) if shown else []
        check(f"{code}: the home page lists them all, in order",
              [html.unescape(name) for name, _ in items] == names, f"({len(items)})")
        data = re.search(r'"featureList": (\[.*?\])', page, re.S)
        check(f"{code}: the structured data names them",
              data is not None and json.loads(data.group(1)) == names)
        listed = _read(os.path.join(folder, "llms.txt"))
        missing = [name for name in names if "- **%s**: " % name not in listed]
        check(f"{code}: llms.txt lists them", not missing, f"({missing})")
        check(f"{code}: every program word was put in", "{{" not in str(items) + listed)


def test_a_wrong_feature_list_fails_the_build():
    """A feature with no words and words with no feature are both errors, not a gap."""
    texts = {"feature.a.name": "A", "feature.a.text": "It says {{app.x}}."}
    listed = str(build_site.feature_list({"features": ["a"]}, texts, {"app.x": "<b>"}))
    check("the program's words are put in and escaped",
          listed == '<ul class="features"><li><strong>A</strong><p>It says &lt;b&gt;.</p></li></ul>',
          f"({listed})")
    for features, words in ((["b"], {}), ([], texts), (["a", "b"], texts)):
        with pytest.raises(build_site.SiteError):
            build_site.feature_list({"features": features}, words, {"app.x": "X"})


def test_the_footer_names_the_accounts_and_carries_no_brand_mark(built):
    """Accounts as text plus a glyph we drew - never somebody else's mark.

    Checked at the source (2026-08-11): the GitHub logo and the Octocat are trademarks
    with no open-source licence and modification forbidden, and the other networks are
    the same. Convention 35 requires every third-party asset here to be
    GPLv3-compatible with a notice, a licence text and a registry entry, which a
    trademark-restricted file cannot be - and a fork would be redistributing it. So
    this asserts both halves: the links are there, and no vendored mark is.
    """
    import glob
    out, written = built
    registry = build_site.load_registry(ROOT)
    accounts = registry.get("social", [])
    check("there are accounts to link", len(accounts) >= 3, f"({accounts})")
    for rel in [p for p in written if p.endswith("index.html")]:
        text = _read(os.path.join(out, rel.replace("/", os.sep)))
        for entry in accounts:
            check(f"{rel}: links {entry['name']}", f'href="{entry["url"]}"' in text, "(missing)")
            check(f"{rel}: names {entry['name']} in words", f">{entry['name']}</a>" in text,
                  "(missing)")
        check(f"{rel}: carries the drawn glyph", 'class="glyph"' in text, "(missing)")

    vendored = [os.path.relpath(p, ROOT) for p in
                glob.glob(os.path.join(SITE, "**", "*.svg"), recursive=True)]
    check("no vendored mark or icon file under site/", not vendored, f"({vendored})")
    for path in glob.glob(os.path.join(SITE, "**", "*.*"), recursive=True):
        lowered = _read(path).lower() if path.endswith((".html", ".css", ".json")) else ""
        check(f"{os.path.basename(path)}: no brand mark by name",
              "octocat" not in lowered and "invertocat" not in lowered, "(found)")


def test_llms_txt_describes_the_site_it_was_built_from(built):
    """One file per language, listing every page, generated from the registry.

    Verified before adding it: llms.txt is a proposal at version 2 (August 2026), not a
    standard, but it is published by OpenAI, Anthropic and Google for their own docs,
    generated by several documentation platforms and audited by Lighthouse. It earns a
    generated file here because people ask an assistant which tool to use, and an
    assistant has to extract what this is, what it costs, what it runs on and where to
    get it - facts a page for humans spreads across a layout.
    """
    out, written = built
    registry = build_site.load_registry(ROOT)
    base = registry["base_url"]
    pages = [p for p in build_site.load_pages(ROOT, registry) if not p["output"]]
    for lang in registry["languages"]:
        rel = posixpath.join(lang["dir"], "llms.txt").lstrip("/")
        check(f"{rel} was written", rel in written, f"({[w for w in written if 'llms' in w]})")
        text = _read(os.path.join(out, rel.replace("/", os.sep)))
        check(f"{rel}: starts with the site name as an H1", text.startswith("# "),
              f"({text[:40]!r})")
        check(f"{rel}: carries the one-blockquote summary the format asks for",
              "\n> " in text, "(no blockquote)")
        for page in pages:
            url = "%s/%s" % (base, page["languages"][lang["code"]]["dir_path"] + "/"
                             if page["languages"][lang["code"]]["dir_path"] else "")
            check(f"{rel}: lists {page['id']}", url in text, f"(missing {url})")
        check(f"{rel}: points at the download", "/releases/latest" in text, "(missing)")
        check(f"{rel}: says what it runs on", "Windows" in text, "(missing)")


def test_robots_lets_everything_in_and_names_the_sitemap(built):
    """The pointer is the only line here that does any work."""
    out, _ = built
    base = build_site.load_registry(ROOT)["base_url"]
    text = _read(os.path.join(out, "robots.txt"))
    check("robots.txt allows crawling", "Disallow: /\n" not in text, f"({text})")
    check("robots.txt names the sitemap", f"Sitemap: {base}/sitemap.xml" in text, f"({text})")


def test_the_error_page_works_from_an_address_that_does_not_exist(built):
    """The one page whose own address is unknown when it is served.

    GitHub Pages returns `404.html` AT the path that missed and does not redirect, so
    a relative reference resolves against that path: a miss at `/pl/x/y/` would fetch
    `/pl/x/y/assets/style.css` and the error page would render unstyled, with a home
    button pointing back at the address that had just failed. Measured on the built
    file, because the first version of this page did exactly that.
    """
    out, _ = built
    page = _read(os.path.join(out, "404.html"))
    prefix = build_site._root_prefix(build_site.load_registry(ROOT))
    refs = re.findall(r'(?:href|src)="([^"]+)"', page)
    check("the error page has links to check", refs, "(none)")
    for ref in refs:
        ok = ref.startswith(("http://", "https://", "#")) or ref.startswith(prefix)
        check(f"404.html: {ref} does not depend on where the page was served from", ok,
              f"(expected an absolute URL, a fragment, or a path under {prefix})")


def test_the_error_page_is_a_file_pages_serves_and_asks_not_to_be_indexed(built):
    """GitHub Pages serves `/404.html` on a miss, and only that path."""
    out, written = built
    check("404.html sits at the root", "404.html" in written, f"({written})")
    page = _read(os.path.join(out, "404.html"))
    check("it asks not to be indexed", '<meta name="robots" content="noindex">' in page)
    check("it carries no canonical", "rel=\"canonical\"" not in page)
    check("it carries no language alternates", 'rel="alternate"' not in page)
    check("it offers a way out", "href=" in page)
    check(".nojekyll is written", ".nojekyll" in written)


# -- what the added languages needed: widths, directions, counts ---------------- #

def test_the_width_of_a_text_counts_columns_not_characters():
    """The bound on a title is about what a result shows, and scripts differ in that.

    Fifty characters of Latin and fifty of Chinese are not the same line: the second
    is twice as wide. A vowel sign of Thai or Hindi is drawn on the letter before it
    and takes no room at all. The bounds are in columns for exactly this reason.
    """
    width = build_site.display_width
    check("Latin letters are one column each", width("Windows 11") == 10)
    check("a Han character is two columns", width("\u7f51\u7edc") == 4)
    check("katakana is two columns", width("\u30cd\u30c3\u30c8\u30ef\u30fc\u30af") == 12)
    check("Hangul is two columns", width("\ud55c\uad6d\uc5b4") == 6)
    check("Thai vowel and tone marks take none", width("\u0e17\u0e35\u0e48") == 1)
    check("a Devanagari virama takes none", width("\u0928\u094d") == 1)
    check("a zero-width joiner takes none", width("a\u200db") == 2)
    check("nothing is nothing", width("") == 0)


def test_the_pages_quote_the_program_in_the_language_the_program_would_show(tmp_path):
    """A page that names a profile has to name the one the reader will find on screen.

    The program answers a language it has no file for in English, so without a German
    ``lang/de.json`` a German reader sees an English window. Quoting German names
    on the page would send them looking for words that are not there. Written against
    a made-up registry and folder, so the day a real translation lands in ``lang/`` this
    test does not change its mind.
    """
    import json
    root = str(tmp_path)
    os.makedirs(os.path.join(root, "lang"))
    for name in ("en", "pl", "zh"):
        with open(os.path.join(root, "lang", "%s.json" % name), "w", encoding="utf-8") as handle:
            json.dump({}, handle)
    registry = {"default_language": "en", "languages": [
        {"code": "en", "name": "English", "dir": ""},
        {"code": "pl", "name": "Polski", "dir": "pl"},
        {"code": "zh-Hans", "name": "Chinese", "dir": "zh-hans", "app_language": "zh"},
        {"code": "de", "name": "Deutsch", "dir": "de"},
    ]}
    program = build_site.program_language
    check("the default language reads its own file", program(root, registry, "en") == "en")
    check("a language with a file of its own reads it", program(root, registry, "pl") == "pl")
    check("a declared program file wins over the site code",
          program(root, registry, "zh-Hans") == "zh")
    check("a language the program lacks is answered in the default",
          program(root, registry, "de") == "en")
    notes = build_site.program_string_notes(root, registry)
    check("only the language that falls back is reported",
          len(notes) == 1 and notes[0].startswith("de:"), f"({notes})")
    registry["languages"].append(
        {"code": "fr", "name": "Francais", "dir": "fr", "app_language": "fr"})
    try:
        program(root, registry, "fr")
    except build_site.SiteError:
        pass
    else:
        check("a declared program file that is missing is an error, not a fallback", False)


def test_the_scenario_count_is_the_number_of_files_that_ship(tmp_path, built):
    """The page said "Seven" for a while after the eighth scenario shipped.

    A number written into prose is a number nobody updates, so the page and the
    description take it from the folder. Both directions: every page in every language
    carries no unresolved token, and adding a file changes what the page says.
    """
    import glob
    shipped = len(glob.glob(os.path.join(ROOT, "scenarios", "*.json")))
    out, _ = built
    registry = build_site.load_registry(ROOT)
    page = next(p for p in build_site.load_pages(ROOT, registry) if p["id"] == "scenarios")
    for code in page["codes"]:
        rel = posixpath.join(page["languages"][code]["dir_path"], "index.html").lstrip("/")
        text = _read(os.path.join(out, rel.replace("/", os.sep)))
        check(f"{rel}: no count token is left unresolved",
              "{{page.scenario_count}}" not in text and "{scenario_count}" not in text)
    en = _read(os.path.join(out, "scenarios-over-time", "index.html"))
    check("the English heading states the number that ship",
          f"{shipped} ready-made scenarios ship with the program" in en)
    check("the English description states it too", f"{shipped} ready ones ship" in en)

    root = _sandbox(tmp_path / "one_more")
    shutil.copyfile(os.path.join(root, "scenarios", "cafe-wifi.json"),
                    os.path.join(root, "scenarios", "zzz-one-more.json"))
    # A shipped file needs its sentence in every language, or the build refuses it.
    import json as jsonlib
    for path in glob.glob(os.path.join(root, "site", "i18n", "*.json")):
        with open(path, encoding="utf-8") as handle:
            strings = jsonlib.load(handle)
        strings["scenario.file.zzz-one-more"] = "One more scenario, for this test."
        with open(path, "w", encoding="utf-8") as handle:
            jsonlib.dump(strings, handle, ensure_ascii=False)
    out = str(tmp_path / "one-more-out")
    build_site.build(root, out)
    en = _read(os.path.join(out, "scenarios-over-time", "index.html"))
    check("a new scenario file changes the count on the page",
          f"{shipped + 1} ready-made scenarios ship with the program" in en)


def test_a_label_quoted_in_a_sentence_has_no_colon_in_any_script(tmp_path):
    """A label ends in a colon to sit before a box, and a sentence quoting it is no form.

    Chinese and Japanese windows write the full-width colon and a French one puts a
    no-break space before it. The Chinese guides showed that colon in the middle of a
    sentence, because only the ASCII one was cut.
    """
    import json
    os.makedirs(tmp_path / "lang")
    labels = {"fields.plain": "Latency:", "fields.wide": "\u5ef6\u8fdf\uff1a",
              "fields.french": "Latence\u00a0:", "summary.prefix": "Active: ", "buttons.start": "START"}
    (tmp_path / "lang" / "xx.json").write_text(json.dumps(labels), encoding="utf-8")
    app = build_site.load_app_strings(str(tmp_path), "xx")
    check("the ASCII colon is cut", app["app.fields.plain"] == "Latency")
    check("the full-width colon is cut", app["app.fields.wide"] == "\u5ef6\u8fdf")
    check("the no-break space before a colon goes with it", app["app.fields.french"] == "Latence")
    check("a text that only leads into another keeps its colon", app["app.summary.prefix"] == "Active: ")
    check("a text without a colon stays as it is", app["app.buttons.start"] == "START")


def test_the_language_count_is_the_number_of_files_in_the_folder(tmp_path, built):
    """One page says how many languages the window speaks, so the folder does the counting."""
    spoken = build_site.program_languages(ROOT)
    out, _ = built
    page = _read(os.path.join(out, "clumsy-alternative", "index.html"))
    check("the page states the number of files", f"{len(spoken)} languages" in page)
    os.makedirs(tmp_path / "lang")
    try:
        build_site.program_languages(str(tmp_path))
    except build_site.SiteError:
        pass
    else:
        check("an empty folder is an error, not a page that says zero", False)


def test_a_language_says_which_way_it_is_written(tmp_path, built):
    """``dir`` is on the root element, and it comes from the registry.

    A right-to-left language rendered left to right is a page that reads as noise
    punctuated by misplaced full stops. And a registry typo must not slip through as
    "left to right by default".
    """
    out, _ = built
    registry = build_site.load_registry(ROOT)
    directions = {}
    for lang in registry["languages"]:
        expected = lang.get("direction", "ltr")
        directions[lang["code"]] = expected
        rel = os.path.join(lang["dir"], "index.html") if lang["dir"] else "index.html"
        html = _read(os.path.join(out, rel))
        check(f"{lang['code']}: the root element carries lang and dir",
              f'<html lang="{lang["code"]}" dir="{expected}">' in html,
              f"({re.findall('<html[^>]*>', html)})")
    check("Arabic is written right to left", directions.get("ar") == "rtl", f"({directions})")
    check("English is written left to right", directions.get("en") == "ltr")

    root = _sandbox(tmp_path / "sideways")
    _edit_json(os.path.join(root, "site", "site.json"),
               lambda d: d["languages"][1].update({"direction": "sideways"}))
    _fails(root, str(tmp_path / "sideways-out"), "a language has a direction that is not ltr or rtl")


def test_the_language_menu_holds_every_language_and_marks_the_current_one(built):
    """Twenty-odd names fold into one native menu, and none of them stops being a link.

    A <details> element needs no script, so the page keeps its rule of loading and
    running nothing of anyone's. The links stay in the markup whether the menu is open
    or not, which is what a crawler reads.
    """
    out, _ = built
    registry = build_site.load_registry(ROOT)
    for lang in registry["languages"]:
        rel = os.path.join(lang["dir"], "index.html") if lang["dir"] else "index.html"
        html = _read(os.path.join(out, rel))
        check(f"{lang['code']}: the languages sit inside the menu",
              re.search(r'<details class="langmenu"><summary>.*?</summary>'
                        r'<span class="langs".*?</span></details>', html, re.S))
        summary = re.search(r"<summary>(.*?)</summary>", html, re.S).group(1)
        check(f"{lang['code']}: the closed menu names the current language",
              lang["name"] in summary, f"({summary})")


def test_the_error_page_points_to_the_home_page_of_every_language(built):
    """The error page is written once, in English, and a reader may have come from any.

    Every one of these addresses exists, because they are the home pages, and each is
    absolute because the document is served at whatever address missed.
    """
    out, _ = built
    registry = build_site.load_registry(ROOT)
    prefix = build_site._root_prefix(registry)
    page = _read(os.path.join(out, "404.html"))
    for lang in registry["languages"]:
        if lang["code"] == registry["default_language"]:
            continue
        check(f"404.html links to the {lang['code']} home page",
              f'href="{prefix}{lang["dir"]}/" hreflang="{lang["code"]}"' in page,
              f"({lang['dir']})")


def test_the_stylesheet_pins_nothing_to_the_left_or_the_right():
    """A page that mirrors itself needs rules that speak of start and end.

    ``padding-left`` on a list is the wrong side in Arabic, and ``left: -9999px`` on
    the skip link makes a right-to-left page scroll sideways. Logical properties do the
    right thing in both directions, so the physical ones are not allowed back. The one
    exception is a command block, which reads left to right in every language.
    """
    css = _read(os.path.join(SITE, "assets", "style.css"))
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    physical = re.compile(r"(?<![\w-])(?:margin|padding|border)-(?:left|right)\b"
                          r"|(?<![\w-])(?:left|right)\s*:")
    check("no physical margin, padding, border or offset", not physical.search(css),
          f"({physical.findall(css)})")
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if re.search(r"text-align\s*:\s*(?:left|right)\b", body):
            check(f"only a command block may align text to a side ({selector.strip()})",
                  selector.strip() == "pre")


# -- the workflow that publishes it --------------------------------------------- #
# Read as text, not through a YAML library: PyYAML is not in requirements-dev.txt, so
# importing it would make these tests an error on a fresh checkout. Every scan below
# fails when it cannot find what it expects - a guard that passes vacuously because
# the file moved under it is not a guard. Same approach as
# test_version_and_release.py::test_ci_and_release_freeze_the_same_python.

WORKFLOW = os.path.join(ROOT, ".github", "workflows", "pages.yml")


def _workflow():
    """The workflow with its comment lines removed.

    A comment is not configuration, and a scan over raw text cannot tell them apart.
    Found immediately: the first version of the permissions check below failed on this
    very workflow, because a comment explaining why `pages: write` is NOT granted to
    the whole file contains those two words. Reading the prose as settings would have
    been the other failure too - a guard satisfied by a comment claiming the right
    thing while the setting says something else.
    """
    raw = _read(WORKFLOW)
    check("the Pages workflow is still there and non-trivial", len(raw) > 500,
          f"({len(raw)} bytes)")
    return "\n".join(line for line in raw.splitlines()
                     if not line.lstrip().startswith("#"))


def _jobs(text):
    """The workflow's jobs, as {name: block}. Only what follows the `jobs:` line."""
    lines = text.splitlines()
    start = [i for i, line in enumerate(lines) if line.rstrip() == "jobs:"]
    check("the workflow declares jobs", len(start) == 1, f"({start})")
    body = lines[start[0] + 1:]
    heads = [i for i, line in enumerate(body) if re.match(r"^  [A-Za-z0-9_-]+:\s*$", line)]
    check("the jobs are named", heads, "(none found)")
    out = {}
    for position, index in enumerate(heads):
        end = heads[position + 1] if position + 1 < len(heads) else len(body)
        out[body[index].strip().rstrip(":")] = "\n".join(body[index:end])
    return out


def test_the_workflow_uploads_exactly_what_it_built(tmp_path):
    """The directory the generator writes and the directory Pages takes are one.

    A mismatch here is the quietest failure in the whole chain: the build is green,
    the deployment is green, and the site that goes live is whatever was in the other
    directory - which is nothing.
    """
    text = _workflow()
    built = re.findall(r"build_site\.py --out (\S+)", text)
    uploaded = re.findall(r"^\s+path:\s*(\S+)\s*$", text, re.M)
    check("the workflow builds the site", len(built) == 1, f"({built})")
    check("the workflow uploads one directory", len(uploaded) == 1, f"({uploaded})")
    check("it uploads what it built", built[0] == uploaded[0],
          f"(built {built[0]}, uploaded {uploaded[0]})")


def test_the_workflow_rebuilds_when_any_source_of_the_page_changes(tmp_path):
    """Every input the page is built from is in the paths filter.

    Derived from the registry rather than typed twice: the asset list in
    `site/site.json` names the files the page ships, and an asset missing from the
    filter means replacing the icon or the screenshot changes nothing on the live
    site - and looks exactly like a page nobody edited.
    """
    text = _workflow()
    registry = build_site.load_registry(ROOT)
    needed = ["site/**", "tools/build_site.py", build_site.THEME_FILE.replace(os.sep, "/")]
    needed += [asset["source"] for asset in registry.get("assets", [])]
    # Derived, not typed: if the generator reads the scenario corpus - and it does, for
    # the table on the scenarios page - then editing a scenario changes the site, so the
    # filter has to fire on it. Without this the page would keep serving the previous
    # list and look like a page nobody edited.
    builder_text = _read(os.path.join(ROOT, "tools", "build_site.py"))
    if "scenarios" in builder_text:
        needed.append("scenarios/**")
    # The same rule for the program's language files: the pages quote the program's own
    # words from them, so a translation merged into `lang/` changes the published pages.
    if '"lang"' in builder_text:
        needed.append("lang/**")
    # And the program modules the generator imports: the reference tables are read out
    # of them, so a new profile, setting or exit code changes the site. They were
    # missing from the filter while the theme was in it, so such a change reached the
    # live page only with the next edit under site/.
    program = _program_modules(builder_text)
    check("the generator's program imports are found", "beantester/presets.py" in program,
          f"(found {program})")
    needed += program
    # The sources read as text for the reference pages count the same way.
    needed += [build_site.SETTINGS_PAGE, build_site.CSV_EXPORT]
    patterns = _filter_patterns(text)
    for entry in needed:
        files = _files_behind(entry)
        check(f"{entry} stands for files in the repository", files, "(none found)")
        missing = [path for path in files
                   if not any(_glob_covers(pattern, path) for pattern in patterns)]
        check(f"the paths filter covers {entry}", not missing,
              f"(not covered: {missing[:5]}, filter {patterns})")


def _files_behind(entry, root=ROOT):
    """A required input as the files it stands for: a folder's ``/**`` becomes every file
    under it. Matching the glob string itself would let ``site/*`` pass for ``site/**``,
    because ``**`` holds no slash for ``*`` to stop at."""
    if not entry.endswith("/**"):
        return [entry] if os.path.isfile(os.path.join(root, entry)) else []
    found = []
    for folder, dirs, names in os.walk(os.path.join(root, entry[:-len("/**")])):
        dirs[:] = [name for name in dirs if name != "__pycache__"]
        found += [os.path.relpath(os.path.join(folder, name), root).replace(os.sep, "/")
                  for name in names]
    return sorted(found)


def _program_modules(builder_text):
    """The ``beantester`` modules ``build_site.py`` imports, as repository paths."""
    import ast
    found = []
    for node in ast.walk(ast.parse(builder_text)):
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "beantester":
            found += ["%s/%s.py" % (node.module.replace(".", "/"), alias.name) for alias in node.names]
    return sorted(found)


def _filter_patterns(text):
    """The patterns under the push trigger's ``paths:``."""
    block = text.split("paths:", 1)[1].split("workflow_dispatch:", 1)[0]
    return re.findall(r'-\s*"([^"]+)"', block)


def _glob_covers(pattern, path):
    """Whether a paths-filter pattern matches ``path``: ``**`` crosses folders, ``*``
    stays inside one, as GitHub reads them."""
    rx = (re.escape(pattern).replace(r"\*\*", "\0").replace(r"\*", "[^/]*")
          .replace("\0", ".*"))
    return re.fullmatch(rx, path) is not None


def test_the_paths_filter_reader_can_say_no():
    """Canary for the check above: a reader that matched everything would pass it."""
    check("** crosses folders", _glob_covers("beantester/**", "beantester/gui/theme.py"))
    check("* stays in one folder", not _glob_covers("beantester/*.py", "beantester/gui/theme.py"))
    check("another folder is not covered", not _glob_covers("site/**", "beantester/fields.py"))
    check("a plain path covers only itself", not _glob_covers("bean.png", "docs/bean.png"))
    nested = "site/pages/syntax/en.html"
    check("a folder stands for the files under it", nested in _files_behind("site/**"))
    check("site/* does not cover a nested page", not _glob_covers("site/*", nested))
    check("site/** does", _glob_covers("site/**", nested))


def test_only_the_job_that_deploys_may_write_to_pages():
    """Least privilege, and the comment in ci.yml said where it belongs.

    A workflow-level `pages: write` would hand that power to every job in the file,
    including the one that runs a build and could one day run something else.
    """
    text = _workflow()
    jobs = _jobs(text)
    top = text.split("jobs:")[0]
    check("the workflow token only reads the repository by default",
          re.search(r"(?m)^permissions:\s*$\s+contents: read\s*$", top), f"({top[-200:]})")
    for scope in ("pages: write", "id-token: write"):
        check(f"{scope} is not granted at the top of the file", scope not in top)
        owners = [name for name, block in jobs.items() if scope in block]
        check(f"exactly one job asks for {scope}", len(owners) == 1, f"({owners})")
        check(f"{scope} belongs to the job that deploys",
              "deploy-pages" in jobs[owners[0]], f"({owners})")
    builders = [name for name, block in jobs.items() if "build_site.py --out" in block]
    check("the building job asks to READ the Pages configuration, not to write it",
          "pages: read" in jobs[builders[0]], "(missing)")


def test_the_site_guards_run_before_anything_is_published():
    """The tests in this file gate the publication, in the job that builds it."""
    text = _workflow()
    jobs = _jobs(text)
    builders = [name for name, block in jobs.items() if "build_site.py --out" in block]
    check("one job builds the site", len(builders) == 1, f"({builders})")
    block = jobs[builders[0]]
    check("it runs the site guards", "pytest tests/test_site.py" in block, "(missing)")
    check("the guards run before the build, not after",
          block.index("pytest tests/test_site.py") < block.index("build_site.py --out"))


def test_a_deployment_is_never_cancelled_half_way():
    """Cancelling a deploy in flight can leave a half-replaced site, and Pages has
    no rollback. Late is better."""
    text = _workflow()
    check("the workflow serialises deployments",
          re.search(r"(?m)^concurrency:\s*$\s+group: pages\s*$", text), "(missing)")
    check("a running deployment is not cancelled",
          re.search(r"(?m)^\s+cancel-in-progress: false\s*$", text), "(missing)")


def test_the_workflow_refuses_to_publish_to_an_address_the_pages_do_not_claim():
    """The owner's DNS step, enforced instead of remembered.

    Every canonical, hreflang and sitemap entry in the output names `base_url`. If the
    repository publishes somewhere else - because the custom domain is not set yet -
    the pages would point at an address that does not serve them, and Google would be
    reading a set of canonicals aimed into the dark. So the build compares the two and
    stops, before anything is uploaded.
    """
    text = _workflow()
    jobs = _jobs(text)
    builders = [name for name, block in jobs.items() if "build_site.py --out" in block]
    block = jobs[builders[0]]
    check("the build reads the Pages configuration",
          "actions/configure-pages@" in block, "(missing)")
    check("it compares that address with base_url", "base_url" in block, "(missing)")
    check("the comparison happens before the upload",
          block.index("base_url") < block.index("upload-pages-artifact"))
    check("a mismatch stops the run", "sys.exit(1)" in block, "(missing)")
    deployers = [name for name, b in jobs.items() if "deploy-pages@" in b]
    check("one job deploys", len(deployers) == 1, f"({deployers})")
    after = jobs[deployers[0]]
    for evidence in ('<link rel="canonical"', 'hreflang="x-default"', "sitemap.xml"):
        check(f"the deployed site is read back for {evidence}", evidence in after,
              "(missing)")


# -- the single sources --------------------------------------------------------- #

def test_the_palette_is_read_out_of_the_theme_module(built):
    """The page and the program must not become two different dark themes.

    The parser also has to survive the shape ``theme.py`` really uses: ``FG, MUT``
    and ``ACC, OK, WARN`` are tuple assignments, and a reader that only understood
    ``NAME = value`` would miss five of the colours and fall back to nothing.
    """
    registry = build_site.load_registry(ROOT)
    colours = build_site.palette(ROOT, registry["palette"])
    check("every mapped variable got a colour",
          set(colours) == set(registry["palette"]), f"({sorted(colours)})")
    theme = _read(os.path.join(ROOT, build_site.THEME_FILE))
    for var, name in registry["palette"].items():
        value = colours[var]
        check(f"{var} is {name} from theme.py, verbatim",
              re.search(r"\b%s\b[^\n]*%s" % (re.escape(name), re.escape(value)), theme),
              f"({value})")
    out, _ = built
    css = _read(os.path.join(out, "assets", "style.css"))
    for var, value in colours.items():
        check(f"the stylesheet declares {var}", "%s: %s;" % (var, value) in css)


def test_no_colour_is_written_down_a_second_time(tmp_path):
    """A hex literal under site/ would be a colour living in two places.

    Derived shades come from ``color-mix`` so that "slightly lighter accent" cannot
    become an independent value that stops following the program.
    """
    offenders = []
    for dirpath, _dirnames, filenames in os.walk(SITE):
        for name in filenames:
            if not name.endswith((".html", ".css", ".json", ".svg", ".js")):
                continue
            path = os.path.join(dirpath, name)
            for number, line in enumerate(_read(path).splitlines(), 1):
                if HEX.search(line):
                    offenders.append("%s:%d" % (os.path.relpath(path, ROOT), number))
    check("no hex colour under site/ (they live in beantester/gui/theme.py)",
          not offenders, f"({offenders[:5]})")


def test_the_stylesheet_uses_only_variables_it_declares(built):
    """A misspelled ``var(--acccent)`` renders an unstyled page and nothing else."""
    out, _ = built
    css = _read(os.path.join(out, "assets", "style.css"))
    declared = set(re.findall(r"^\s*(--[a-z0-9-]+):", css, re.M))
    used = set(re.findall(r"var\((--[a-z0-9-]+)", css))
    check("the scan found variables at all", declared and used,
          f"(declared {len(declared)}, used {len(used)})")
    check("every variable the CSS uses is declared", not used - declared,
          f"({sorted(used - declared)})")


def test_every_language_file_carries_the_same_keys_and_real_text():
    """Convention 9, applied to the site: identical key sets, nothing empty.

    Same rule as ``lang/*.json`` and for the same reason - a half-translated page
    looks finished, so nobody reports it.
    """
    registry = build_site.load_registry(ROOT)
    codes = build_site.language_codes(registry)
    texts = build_site.load_i18n(ROOT, codes, registry["default_language"])
    reference = set(texts[registry["default_language"]])
    check("there are texts to compare", len(reference) >= 10, f"({len(reference)})")
    for code in codes:
        check(f"{code}: the same keys as {registry['default_language']}",
              set(texts[code]) == reference,
              f"({sorted(set(texts[code]) ^ reference)[:5]})")


# -- refusing to publish something broken --------------------------------------- #

def test_the_sandbox_the_rejection_tests_use_is_itself_valid(tmp_path):
    """An UNMUTATED sandbox has to build, or every rejection test below is vacuous.

    ``_fails`` accepts any ``SiteError``, so a sandbox missing one file of its own
    would make every mutation below "pass" while proving nothing - the same shape as
    the fake packet whose two ports were equal, which made assertions about
    direction hold without checking anything. Measured, not assumed: this builds,
    and each mutation then fails with its own message.
    """
    root = _sandbox(tmp_path / "clean")
    written = build_site.build(root, str(tmp_path / "clean-out"))
    check("the sandbox builds when nothing is mutated", len(written) >= 4, f"({written})")


def test_the_build_refuses_a_source_that_would_publish_a_broken_page(tmp_path):
    """Twelve ways to be wrong, each of which still renders a plausible page.

    This is the half of the guard that matters: every one of these would go
    unnoticed for months, because the page would look fine. The sandbox builds again
    at the end, so each refusal was about the fault planted for it and not about one
    left behind by the fault before.
    """
    out = str(tmp_path / "rejected")
    root = _sandbox(tmp_path / "sandbox")

    def edited(relpath, mutate, why):
        with _broken(root, relpath) as path:
            _edit_json(path, mutate)
            _fails(root, out, why)

    edited("site/i18n/pl.json", lambda d: d.pop("cta.download"), "a language is missing a key")
    edited("site/i18n/pl.json", lambda d: d.update({"cta.download": "   "}), "a translation is blank")
    edited("site/pages/home/page.json",
           lambda d: d["languages"]["en"].update({"description": "x" * 400}),
           "a description is longer than a search result shows")
    edited("site/site.json", lambda d: d["palette"].update({"--bg": "NO_SUCH_COLOUR"}),
           "theme.py no longer declares a mapped colour")
    edited("site/site.json", lambda d: d.update({"og_image": "assets/nothing-makes-this.png"}),
           "the social card names an image the build does not produce")
    edited("scenarios/cafe-wifi.json", lambda d: d.update({"steps": []}),
           "a shipped scenario has no steps")
    edited("site/pages/home/page.json", lambda d: d.update({"schema": "Prodcut"}),
           "a page asks for a kind of structured data that does not exist")
    edited("site/pages/404/page.json",
           lambda d: d["languages"].update({"pl": dict(d["languages"]["en"])}),
           "a single-output page declares a language that will never be written")

    with _broken(root, "site/pages/home/en.html") as body:
        with open(body, "a", encoding="utf-8") as handle:
            handle.write("\n<p>{{cta.nothing_defines_this}}</p>\n")
        _fails(root, out, "a body names a placeholder nobody defines")
    with _broken(root, "site/pages/home/pl.html") as body:
        os.remove(body)
        _fails(root, out, "a page has no body in one of the languages")
    with _broken(root, "bean.png") as asset:
        os.remove(asset)
        _fails(root, out, "a listed asset is not in the repository")
    with _broken(root, "scenarios") as folder:
        shutil.rmtree(folder)
        _fails(root, out, "the scenario corpus is missing entirely")

    build_site.build(root, str(tmp_path / "healed"))


def test_two_pages_may_not_claim_one_address(tmp_path):
    """A duplicate slug means one of the two pages silently never ships."""
    root = _sandbox(tmp_path / "duplicate")
    home = os.path.join(root, "site", "pages", "home")
    clone = os.path.join(root, "site", "pages", "zzz-clone")
    shutil.copytree(home, clone)
    _edit_json(os.path.join(clone, "page.json"), lambda d: d.update({"id": "zzz-clone"}))
    _fails(root, str(tmp_path / "dup-out"), "two pages resolve to the same address")


def test_the_builder_will_not_write_into_a_directory_that_is_not_a_site(tmp_path):
    """`--out` is a path a human types, and pruning deletes files.

    So the builder only prunes what looks like its own previous output. Anything
    else, it refuses to touch.
    """
    out = tmp_path / "someones_folder"
    out.mkdir()
    (out / "important.txt").write_text("not mine", encoding="utf-8")
    _fails(ROOT, str(out), "the target holds files that are not a previous build")
    check("the stranger's file is still there", (out / "important.txt").is_file())


def test_a_renamed_page_stops_being_served(tmp_path):
    """Stale output is the one kind of stale a visitor sees and we do not."""
    out = str(tmp_path / "pruned")
    build_site.build(ROOT, out)
    stale = os.path.join(out, "old-page", "index.html")
    os.makedirs(os.path.dirname(stale), exist_ok=True)
    with open(stale, "w", encoding="utf-8") as handle:
        handle.write("<!doctype html>")
    build_site.build(ROOT, out)
    check("the file left by an earlier build is gone", not os.path.exists(stale))
