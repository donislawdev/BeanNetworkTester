"""i18n system: file discovery, fallback chain, placeholders, translated exceptions.

Ported 1:1 from the original monolithic suite; every ``check(...)`` from the
270-assertion baseline is preserved as a pytest assertion.
"""
import json
import locale
import os
import re
import string
import sys
import threading
import time
import weakref

import pytest

from beantester import BeanEngine, i18n, winenv
from fakes import LANG_DIR, LANGS, check, repeated_sentences

_FORMATTER = string.Formatter()

# The ASCII semicolon and the full-width one a CJK keyboard produces (U+FF1B).
# The second is built from its code point rather than typed, the way
# ``tools/check_public_text.py`` builds the dashes it hunts for: the two are one
# pixel apart in a review, and a guard that spells its own target out invites a
# copy of it into the file next door.
SEMICOLONS = (";", chr(0xFF1B))

# The first part of every key, written here and not read from the language files.
# Read from them, a namespace deleted from all three would drop out of the key
# scan too, and code still naming its keys would pass (measured: removing the two
# `scope.*` keys from en.json left the scan green). The scan checks this list
# against en.json, so a namespace added or removed there has to be added or
# removed here as well.
KEY_NAMESPACES = frozenset({
    "about", "app", "buttons", "chart", "conns", "dialogs", "errors", "events",
    "fields", "filters", "frames", "ladder", "log", "menu", "prefs", "presets", "scope",
    "session", "shortcuts", "stats", "summary", "tables", "tips", "tools", "warn",
    "win", "windows",
})


def _placeholders(value):
    return {name for _, name, _, _ in _FORMATTER.parse(value)
            if name is not None}



def test_i18n():
    import beantester as n
    orig = n.current_language()
    n.set_language("en")
    check("i18n: translates a known key (EN)", n.T("app.tabs.statistics") == "Statistics",
          f"({n.T('app.tabs.statistics')})")
    check("i18n: unknown key passes through", n.T("no.such.key") == "no.such.key")
    n.set_language("pl")
    check("i18n: translates a known key (PL, diacritics)",
          n.T("app.tabs.connections") == "Połączenia", f"({n.T('app.tabs.connections')})")
    n.set_language("zh")
    check("i18n: translates a known key (ZH)",
          n.T("app.tabs.connections") == "连接", f"({n.T('app.tabs.connections')})")
    check("i18n: detect returns an available code",
          n.detect_language() in dict(n.available_languages()))
    n.set_language(orig)


def _languages_in(folder, *codes):
    """A lang folder with one file per code, each said to be its own name."""
    for code in codes:
        (folder / f"{code}.json").write_text(
            json.dumps({"_meta": {"code": code, "name": code}, "k.hello": f"hello in {code}"}),
            encoding="utf-8")
    return i18n.load_languages(str(folder))


# What a system says about its language, and the file that answers it.
LOCALES = {
    "pl-PL": "pl", "pl_PL.UTF-8": "pl", "PL": "pl", "de_AT@euro": "de", "de:en": "de",
    "en-US": "en", "C": "en", "C.UTF-8": "en", "POSIX": "en", "": "en", "sv-SE": "en", "Polish_Poland": "en",
    # One file for the language: it answers for the countries that have none.
    "pt-BR": "pt-br", "pt_BR.UTF-8": "pt-br", "pt-PT": "pt-br", "pt": "pt-br",
    # Two scripts, never one for the other. Singapore writes Simplified.
    "zh-CN": "zh", "zh_CN.UTF-8": "zh", "zh-SG": "zh", "zh-Hans-HK": "zh", "zh": "zh",
    "zh-TW": "zh-hant", "zh_TW.UTF-8": "zh-hant", "zh-HK": "zh-hant", "zh-MO": "zh-hant",
    "zh-Hant": "zh-hant", "zh-Hant-TW": "zh-hant",
}


@pytest.mark.parametrize("road", ["LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE", "Windows", "getlocale"])
def test_the_system_language_picks_the_file_that_answers_it(road, tmp_path, monkeypatch):
    """Every road the locale comes by: a variable, Windows' own name, Python's on Linux."""
    _languages_in(tmp_path, "en", "pl", "de", "pt-BR", "zh", "zh-Hant")
    for name in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(winenv, "is_windows", lambda: road == "Windows")
    for said, want in LOCALES.items():
        if road == "Windows":
            monkeypatch.setattr(winenv, "user_locale_name", lambda said=said: said)
        elif road == "getlocale":
            monkeypatch.setattr(locale, "getlocale", lambda *_a, said=said: (said or None, "UTF-8"))
        else:
            monkeypatch.setattr(locale, "getlocale", lambda *_a: (None, None))
            monkeypatch.setenv(road, said)
        got = i18n.detect_language()
        check(f"{road}: {said!r} is answered by {want}", got == want, f"({got})")


def test_chinese_in_the_other_script_is_not_an_answer(tmp_path, monkeypatch):
    """Without a Traditional file a reader in Taiwan gets English, not Simplified."""
    _languages_in(tmp_path, "en", "zh")
    for said, want in (("zh_TW", "en"), ("zh-Hant", "en"), ("zh_CN", "zh")):
        monkeypatch.setenv("LC_ALL", said)
        check(f"{said} -> {want}", i18n.detect_language() == want, f"({i18n.detect_language()})")


def test_a_locale_python_cannot_read_means_english(monkeypatch):
    def refuses(*_a):
        raise ValueError("unknown locale: UTF-8")

    for name in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(winenv, "is_windows", lambda: False)
    monkeypatch.setattr(locale, "getlocale", refuses)
    check("English", i18n.detect_language() == "en")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows names the locale")
def test_windows_names_the_locale_with_its_iso_code():
    name = winenv.user_locale_name()
    check("two or three letters first, then what narrows them",
          re.fullmatch(r"[a-z]{2,3}(-[A-Za-z0-9_]+)*", name) is not None, f"({name!r})")


# -- a language is read when somebody asks for it ------------------------------- #
@pytest.fixture
def reads(monkeypatch):
    """The names of the language files read whole, in order."""
    done, real = [], i18n.load_json

    def counted(path):
        done.append(os.path.basename(path))
        return real(path)
    monkeypatch.setattr(i18n, "load_json", counted)
    return done


def test_the_list_of_languages_costs_no_reading_and_a_language_one(tmp_path, reads):
    codes = _languages_in(tmp_path, "en", "de", "pl")
    check("all three are there, with their names", codes == {"en", "de", "pl"}
          and i18n.available_languages() == [("en", "en"), ("de", "de"), ("pl", "pl")])
    check("and no file was read for it", reads == [], f"({reads})")
    i18n.set_language("de")
    for _ in range(3):
        check("its text", i18n.T("k.hello") == "hello in de")
    check("a key it lacks is asked of English", i18n.T("k.nowhere") == "k.nowhere")
    check("two files read, once each, and not the third", reads == ["de.json", "en.json"], f"({reads})")


def test_a_few_texts_in_every_language_keep_no_language_in_memory(tmp_path, reads):
    """Saving a network asks what the ready ones are called in all of them. Kept, the files are 8 MB."""
    (tmp_path / "fr.json").write_text('{"_meta": {"code": "fr", "name": "fr"}, "k.hello": ', encoding="utf-8")
    (tmp_path / "it.json").write_text('{"_meta": {"code": "it", "name": "it"}, "k.other": "x"}', encoding="utf-8")
    _languages_in(tmp_path, "en", "de", "pl")
    i18n.set_language("de")
    said = i18n.said_everywhere(["k.hello", "k.nowhere"])
    check("every language answers, a broken or silent file in English, an unknown key as itself",
          sorted(said) == sorted([("k.hello", f"hello in {code}") for code in ("de", "en", "en", "en", "pl")]
                                 + [("k.nowhere", "k.nowhere")] * 5), f"({said})")
    check("and the broken one is offered no more", [code for code, _name in i18n.available_languages()]
          == ["en", "de", "it", "pl"], f"({i18n.available_languages()})")
    seen = len(reads)
    check("asked again it reads nothing", i18n.said_everywhere(["k.hello", "k.nowhere"]) == said and len(reads) == seen)
    check("the language in use stays", i18n.T("k.hello") == "hello in de" and len(reads) == seen, f"({reads})")
    check("another one was let go, so its first text reads the file",
          i18n.translate("k.hello", "pl") == "hello in pl" and reads[seen:] == ["pl.json"], f"({reads[seen:]})")


def test_every_language_is_asked_one_file_at_a_time(tmp_path, monkeypatch):
    """And the answers come in the order the caller counts on: key by key, not language by language."""
    class Watched(dict):            # a plain dict takes no weak reference
        pass

    really, given, held = i18n._read_language, [], []

    def read(path):
        held.append(sum(one() is not None for one in given))
        texts = Watched(really(path))
        given.append(weakref.ref(texts))
        return texts

    _languages_in(tmp_path, "de", "en", "fr", "pl")
    i18n.set_language("en")
    i18n.T("k.hello")               # English is read and stays
    monkeypatch.setattr(i18n, "_read_language", read)
    said = i18n.said_everywhere(["k.hello", "k.nowhere"])
    check("three files, and none was still held when the next one was read", held == [0, 0, 0], f"({held})")
    check("key by key", said == tuple(("k.hello", f"hello in {code}") for code in ("de", "en", "fr", "pl"))
          + (("k.nowhere", "k.nowhere"),) * 4, f"({said})")


@pytest.mark.parametrize("head", [
    '{"_meta": {"code": "de", "name": "Deutsch"}, "k.hello": ',         # cut in the middle
    '{"_meta": {"code": "de", "name": "Deutsch"}, "k.hello": NaN}',
    '{"_meta": {"code": "de", "name": "Deutsch"}, }'])
def test_a_file_that_turns_out_broken_when_chosen_leaves_the_list(head, tmp_path):
    _languages_in(tmp_path, "en")
    (tmp_path / "de.json").write_text(head, encoding="utf-8")
    check("its head is fine, so it is offered", i18n.load_languages(str(tmp_path)) == {"en", "de"})
    i18n.set_language("de")
    check("choosing it gives English", i18n.current_language() == "en" and i18n.T("k.hello") == "hello in en")
    check("and it is not offered again", i18n.available_languages() == [("en", "en")])
    check("nor looked up", i18n.translate("k.hello", "de") == "hello in en")


@pytest.mark.parametrize("name, later", [("en-copy.json", False), ("en_copy.json", True)])
def test_a_second_file_of_a_language_counts_only_when_it_can_be_read(name, later, tmp_path):
    """Two files say "en", read before and after the one that works. A broken one must not
    take its place: English gone would leave every text of the window a bare key."""
    _languages_in(tmp_path, "en")
    copy = tmp_path / name
    copy.write_text('{"_meta": {"code": "en", "name": "copy"}, "k.hello": ', encoding="utf-8")
    i18n.load_languages(str(tmp_path))
    check("the broken copy is nowhere", i18n.available_languages() == [("en", "en")])
    check("and the texts are there", i18n.translate("k.hello", "en") == "hello in en")
    copy.write_text('{"_meta": {"code": "en", "name": "copy"}, "k.hello": "from the copy"}', encoding="utf-8")
    i18n.load_languages(str(tmp_path))
    check("of two that can be read the later one is the language",
          (i18n.available_languages(), i18n.translate("k.hello", "en"))
          == (([("en", "copy")], "from the copy") if later else ([("en", "en")], "hello in en")))


@pytest.mark.parametrize("code", LANGS)
def test_a_language_answers_to_the_code_its_file_is_named_by(code):
    """``pt-BR.json`` is "pt-br" inside. Asked for as "pt-BR" it answered in English, so
    every loop of this suite over the files measured English for two of them."""
    with open(os.path.join(LANG_DIR, f"{code}.json"), encoding="utf-8") as f:
        texts = json.load(f)
    check("by the name of its file", i18n.translate("app.tabs.connections", code) == texts["app.tabs.connections"])
    check("and choosing it says which language is in use",
          i18n.set_language(code) == code.lower() == i18n.current_language())
    check("one there is no file for is English", i18n.set_language("xx") == "en")


@pytest.mark.parametrize("written, name", [
    ('{"_meta": {"code": "de", "name": "Deutsch"}, "k.hello": "Hallo"}', "Deutsch"),
    ('\ufeff \n{\n "_meta" : {\n"name": "Deutsch", "code": "DE"} ,"k.hello": "Hallo"}', "Deutsch"),
    ('{"k.hello": "Hallo", "_meta": {"code": "de", "name": "Deutsch"}}', "Deutsch"),
    ('{"_meta": {"code": "de", "name": "{Deutsch}"}, "k.hello": "Hallo"}', "{Deutsch}"),
    ('{"_meta": {"code": "de", "name": null}, "k.hello": "Hallo"}', "de"),
    ('{"_meta": {"code": "de", "name": "' + "D" * 600 + '"}, "k.hello": "Hallo"}', "D" * 600),
    ('{"_meta": {}, "k.hello": "Hallo"}', "de"),
    ('{"k.hello": "Hallo"}', "de")])
def test_a_file_written_another_way_is_the_same_language(written, name, tmp_path):
    """The quick look at a file's head may miss, and never changes what the file means."""
    (tmp_path / "de.json").write_text(written, encoding="utf-8")
    check("its code", i18n.load_languages(str(tmp_path)) == {"de"})
    check("its name", i18n.available_languages() == [("de", name)], f"({i18n.available_languages()})")
    check("its texts", i18n.translate("k.hello", "de") == "Hallo")


def test_one_language_asked_for_by_many_threads_is_read_once(tmp_path, reads, monkeypatch):
    _languages_in(tmp_path, "en", "de")
    counted = i18n.load_json

    def slow(path):
        time.sleep(0.05)                # widens the moment a second reader would use
        return counted(path)
    monkeypatch.setattr(i18n, "load_json", slow)
    ready, seen = threading.Barrier(6), []

    def reader():
        ready.wait(timeout=120)
        seen.append(i18n.translate("k.hello", "de"))
    threads = [threading.Thread(target=reader) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    check("one reading", reads == ["de.json"], f"({reads})")
    check("and one answer for all", seen == ["hello in de"] * 6, f"({seen})")


def test_field_name_strips_a_colon_of_either_width(monkeypatch):
    """The label a CJK language writes ends in U+FF1A, not in ':'.

    No shipped label needs this yet, which is exactly why it is worth a test: the
    day one does, the failure is a colon sitting in the middle of a sentence in a
    language nobody here reads, on a machine nobody here owns. The stripping lives
    in one place, so the guard can too - and a live language file would only prove
    today's data, not the rule.
    """
    label = "延迟" + chr(0xFF1A)      # a label ending in a full-width colon
    monkeypatch.setitem(i18n._languages()._texts, "xx", {"fields.probe": label})
    check("field_name strips a full-width colon",
          i18n.field_name("fields.probe", "xx") == "延迟",
          f"({i18n.field_name('fields.probe', 'xx')!r})")


def test_section_name_drops_the_form_hint_in_either_script(monkeypatch):
    """A section title carries a hint for the form after two spaces in English and
    Polish, and after a full-width parenthesis in Chinese. Inside a sentence the
    hint goes and the name stays - including a name whose own parenthesis is set
    off with one space."""
    wide = chr(0xFF08) + "0 = " + chr(0x4E0D) + chr(0xFF09)        # "（0 = 不）"
    monkeypatch.setitem(i18n._languages()._texts, "xx", {
        "frames.a": "Speed limit  (0 = unlimited)",
        "frames.b": "Blocking (firewall)",
        "frames.c": chr(0x9650) + chr(0x901F) + wide,               # "限速（0 = 不）"
        "frames.d": "Session"})
    for key, want in (("frames.a", "Speed limit"), ("frames.b", "Blocking (firewall)"),
                      ("frames.c", chr(0x9650) + chr(0x901F)), ("frames.d", "Session")):
        got = i18n.section_name(key, "xx")
        check(f"section_name({key}) is {want!r}", got == want, f"({got!r})")


def test_sentences_join_with_a_space_except_after_a_full_width_stop():
    """The NAT and STUN conclusions are two sentences in one line: English needs a
    space between them, Chinese none after its full stop ("电脑。 这里" was on the
    render of 2026-11-10)."""
    stop = chr(0x3002)
    check("English sentences get a space",
          i18n.sentences(["One.", "Two."]) == "One. Two.", f"({i18n.sentences(['One.', 'Two.'])!r})")
    check("none after a full-width stop",
          i18n.sentences(["电脑" + stop, "这里" + stop]) == "电脑" + stop + "这里" + stop)
    check("nothing, and one sentence, stay as they are",
          i18n.sentences([]) == "" and i18n.sentences(["One."]) == "One.")


def test_no_semicolons_in_ui_text():
    """People do not write semicolons in ordinary prose - a full stop or a comma
    (PROJECT_NOTES convention 1b).

    Unlike readability, this one IS mechanical and has no false positives, which
    is exactly why it is worth a test: 21 tooltips had drifted into semicolons
    before anybody looked. A semicolon joins two independent clauses, so the
    right replacement is almost always a full stop.

    The full-width form is checked for the same reason and was found the hard way:
    the loop was widened to Chinese while the search stayed ASCII, so the guard
    reported clean over 34 keys holding 35 of them. A test that covers a language
    it cannot read is worse than one that skips it - the skip is at least visible.
    """
    import json as _json
    for code in LANGS:
        with open(os.path.join(LANG_DIR, f"{code}.json"), encoding="utf-8") as f:
            data = _json.load(f)
        data.pop("_meta", None)
        offenders = sorted(k for k, v in data.items()
                           if isinstance(v, str)
                           and any(mark in v for mark in SEMICOLONS))
        check(f"i18n {code}: no semicolons in user-facing text", not offenders,
              f"({offenders[:6]})")


# What a person may copy out of a text and paste: an address, a network, a file, an option.
VERBATIM = re.compile(r"[0-9a-f]*::[0-9a-f:%]*[0-9a-f]|\d+(?:\.\d+){3}(?:/\d+)?"
                      r"|--[a-z][a-z-]+|\b[\w.-]+\.(?:exe|json|com|log)\b")


def _reworded(english, said):
    """The addresses, files and options of an English text that its translation spells otherwise."""
    return sorted(token for token in set(VERBATIM.findall(english)) if token not in said)


def test_an_address_or_an_option_reads_the_same_in_every_language():
    """Four languages said "fe80::1 %12", the space their grammar puts before a percent
    sign. The field refuses that, so the example led straight into an error."""
    check("canary: a space in an address is found",
          _reworded("e.g. fe80::1%12", "z. B. fe80::1\u00a0%12") == ["fe80::1%12"])
    check("canary: a lost option and a renamed file are found",
          _reworded("--dst-ip, chrome.exe", "chrom.exe") == ["--dst-ip", "chrome.exe"])
    texts = {}
    for code in LANGS:
        with open(os.path.join(LANG_DIR, f"{code}.json"), encoding="utf-8") as f:
            texts[code] = json.load(f)
    english = {key: text for key, text in texts["en"].items() if key != "_meta" and VERBATIM.search(text)}
    check("there are such texts", len(english) > 20, f"({len(english)})")
    for code, said in texts.items():
        wrong = {key: _reworded(text, said[key]) for key, text in english.items() if _reworded(text, said[key])}
        check(f"{code}: written the way they are typed", not wrong, f"({wrong})")


# A plain space that lets a line break push the mark after it to the next line: before
# : ? ! and a closing guillemet, and after an opening one. A mark that opens a word is
# syntax ("!53", ":port"), so the sign has to end one.
LOOSE_MARK = re.compile(r"(?<=\S) [:?!](?=[\s.,)]|$)| \u00bb|\u00ab ")


def test_a_french_mark_stays_on_the_line_of_its_word():
    """French sets : ? ! and the inside of guillemets off with a space, and a plain one
    lets the window start a line with the mark. The no-break space looks the same in
    every editor, so only a check can tell that one is missing."""
    solid = "\u00ab\u00a0D\u00e9marrer\u00a0\u00bb\u00a0: pr\u00eat\u00a0? !53, :port"
    check("canary: a plain space before a colon is found", LOOSE_MARK.search("Latence : 5"))
    check("canary: and one inside guillemets", LOOSE_MARK.search("\u00ab oui\u00a0\u00bb"))
    check("canary: no-break spaces and filter syntax are left alone", not LOOSE_MARK.search(solid))
    with open(os.path.join(LANG_DIR, "fr.json"), encoding="utf-8") as f:
        texts = json.load(f)
    loose = {k: LOOSE_MARK.search(v).group() for k, v in texts.items()
             if isinstance(v, str) and LOOSE_MARK.search(v)}
    check("i18n fr: every mark has a no-break space beside it", not loose, f"({loose})")


def test_no_text_says_the_same_sentence_twice():
    """A tooltip that repeats a sentence reads as a mistake in every language at
    once. The canary first: the check must find a repeat with a space between the
    sentences and one after a full-width stop with none, and must leave distinct
    sentences, decimals and file names alone - or a clean run below proves nothing."""
    import json as _json
    wide = chr(0x3002)
    check("canary: a repeat after a space is found",
          repeated_sentences("Turn it on. It runs. Turn it on.") == ["Turn it on."])
    check("canary: a repeat after a full-width stop is found",
          repeated_sentences("开启" + wide + "运行" + wide + "开启" + wide) == ["开启" + wide])
    check("canary: distinct sentences, a decimal and a file name are not repeats",
          repeated_sentences("Wait 0.5 s. See ci.yml. Wait 0.5 s then.") == [])
    for code in LANGS:
        with open(os.path.join(LANG_DIR, f"{code}.json"), encoding="utf-8") as f:
            data = _json.load(f)
        data.pop("_meta", None)
        offenders = sorted((k, repeated_sentences(v)[0][:60]) for k, v in data.items()
                           if isinstance(v, str) and repeated_sentences(v))
        check(f"i18n {code}: no text says a sentence twice", not offenders,
              f"({offenders[:4]})")


def test_i18n_coverage():
    """Language files stay in sync: same keys, no empty texts, EN differs from keys."""
    import json as _json
    import beantester as n
    langs = {}
    for code in LANGS:
        with open(os.path.join(LANG_DIR, f"{code}.json"), encoding="utf-8") as f:
            data = _json.load(f)
        data.pop("_meta", None)
        langs[code] = data
    english_keys = set(langs["en"])
    key_diffs = {code: sorted(english_keys ^ set(values))[:5]
                 for code, values in langs.items() if set(values) != english_keys}
    check("i18n files: every language matches the English key set",
          not key_diffs, f"(diffs={key_diffs})")
    empty = [k for d in langs.values() for k, v in d.items() if not str(v).strip()]
    check("i18n files: no empty translations", not empty, f"({empty[:5]})")
    same = [k for k, v in langs["en"].items() if v == k]
    check("i18n files: EN text never equals its key", not same, f"({same[:5]})")
    diacritics = set("ąćęłńóśżźĄĆĘŁŃÓŚŻŹ")
    has_pl = any(diacritics & set(v) for v in langs["pl"].values())
    check("i18n files: PL uses proper diacritics", has_pl)
    has_zh = any(any("\u4e00" <= char <= "\u9fff" for char in value)
                 for value in langs["zh"].values())
    check("i18n files: ZH uses Chinese characters", has_zh)
    placeholder_diffs = {
        code: [key for key, value in values.items()
               if _placeholders(value) != _placeholders(langs["en"][key])]
        for code, values in langs.items() if code != "en"
    }
    placeholder_diffs = {code: keys for code, keys in placeholder_diffs.items() if keys}
    check("i18n files: placeholders match English",
          not placeholder_diffs, f"(diffs={placeholder_diffs})")
    # everything referenced in code resolves through the files
    used = ["app.tabs.control", "frames.traffic", "stats.packets", "session.seed",
            "conns.remote_ip", "events.col_type", "filters.udp", "presets.5g",
            "log.ready", "dialogs.profile_name", "tips.filter", "summary.none",
            "errors.field_number", "events.kind_bug", "events.manual_reset"]
    n_orig = n.current_language()
    n.set_language("en")
    unresolved = [k for k in used if n.T(k) == k]
    n.set_language(n_orig)
    check("i18n: sampled UI keys resolve to text", not unresolved, f"({unresolved})")


def test_every_key_the_code_names_is_in_the_language_files():
    """A key renamed in the code but not in ``lang/`` shows the key to the user.

    ``translate`` falls back to the key itself, so nothing raises, and the sample
    above resolves fifteen keys out of hundreds. Measured 2026-09-29: with one
    key removed from all three files, every test in this module still passed.
    The parity check above cannot see it either - the three files agree.

    A string constant counts as a key when the WHOLE of it is one: one of
    ``KEY_NAMESPACES``, a dot, then key characters. So a key quoted in a
    sentence or in a docstring is not read as one, and needs no exception. One
    ending in ``.`` or ``_`` is a prefix the code completes at run time
    (``f"tips.{name}"``, ``"events.kind_" + kind``): it must lead to at least one
    key. What this cannot see: a typo in the first part (``"tipz.filter"`` does
    not look like a key at all).
    """
    import ast
    import json as _json
    import re
    from source_imports import package_modules
    with open(os.path.join(LANG_DIR, "en.json"), encoding="utf-8") as f:
        english = _json.load(f)
    english.pop("_meta", None)
    looks_like_a_key = re.compile(r"(?:%s)\.[A-Za-z0-9_.]*" % "|".join(sorted(KEY_NAMESPACES)))
    seen, missing = 0, []
    for path in sorted(package_modules().values()):
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            text = node.value if isinstance(node, ast.Constant) else None
            if not (isinstance(text, str) and looks_like_a_key.fullmatch(text)):
                continue
            seen += 1
            if text.endswith((".", "_")):
                found = any(key.startswith(text) for key in english)
            else:
                found = text in english
            if not found:
                rel = os.path.relpath(path, os.path.dirname(LANG_DIR)).replace(os.sep, "/")
                missing.append(f"{text} ({rel}:{node.lineno})")
    # A scan that reads nothing passes every time, so it has to have read something.
    check("the scan found the keys the package uses", seen >= 500, f"({seen} keys)")
    # A string that only LOOKS like a key (a file name such as "stats.csv") would
    # land here too: rename it, or build it so the whole of it is not one string.
    check("every key named in the code is in lang/en.json", not missing,
          f"({missing[:5]})")
    # After the scan on purpose: a namespace deleted while the code still uses
    # it fails above, naming the code; one the code no longer uses fails here.
    in_file = {key.split(".", 1)[0] for key in english}
    check("KEY_NAMESPACES are the namespaces lang/en.json uses", in_file == KEY_NAMESPACES,
          f"(only in the file: {sorted(in_file - KEY_NAMESPACES)}, "
          f"only in the list: {sorted(KEY_NAMESPACES - in_file)})")


def test_the_language_files_stay_sorted():
    """Keys in file order, so a new one has exactly one place to go.

    The note has said these files are sorted since they existed and NOTHING
    enforced it, which is this project's own definition of decoration. Found by
    running the check by hand on 2026-08-17 while removing an unused key: one pair
    was out of order (`log.driver_wait` before `log.driver_still_unloading`) and had
    been for however long, in both files identically.

    Why it is worth a guard rather than a shrug: the language files are edited in
    lockstep and diffed against each other constantly (`test_i18n_coverage` above
    compares their key sets), and a key inserted "roughly where it looks right"
    turns every later diff into a puzzle. `_meta` sorts before every dotted key on
    its own, so it needs no exception.
    """
    import json as _json
    for code in LANGS:
        with open(os.path.join(LANG_DIR, f"{code}.json"), encoding="utf-8") as f:
            keys = list(_json.load(f))
        out_of_order = [(a, b) for a, b in zip(keys, keys[1:], strict=False) if a > b]
        check(f"{code}.json keys are sorted", not out_of_order,
              f"(first offender: {out_of_order[:1]})")
        check(f"{code}.json opens with _meta", keys and keys[0] == "_meta",
              f"({keys[:1]})")


def test_app_name():
    import beantester
    check("application name = Bean Network Tester", beantester.APP_NAME == "Bean Network Tester",
          f"({beantester.APP_NAME})")


# --- CLI tests ------------------------------------------------------------- #


def test_lang_discovery_and_meta():
    import tempfile, os as _os, json as _json
    import beantester as n
    d = tempfile.mkdtemp(prefix="ns_lang_")
    _json.dump({"_meta": {"code": "en", "name": "English"}, "k.hello": "Hello"},
               open(_os.path.join(d, "en.json"), "w", encoding="utf-8"))
    _json.dump({"_meta": {"code": "de", "name": "Deutsch"}, "k.hello": "Hallo"},
               open(_os.path.join(d, "de.json"), "w", encoding="utf-8"))
    _json.dump({"k.hello": "Bonjour"},
               open(_os.path.join(d, "fr.json"), "w", encoding="utf-8"))   # no _meta
    open(_os.path.join(d, "xx.json"), "w").write("{ broken json !!")       # broken file
    open(_os.path.join(d, "notes.txt"), "w").write("not a language file")
    try:
        codes = n.load_languages(d)
        check("i18n discovery: JSON files loaded, broken one skipped",
              codes == {"en", "de", "fr"}, f"({sorted(codes)})")
        names = dict(n.available_languages())
        check("i18n discovery: _meta names used, filename is the fallback code",
              names.get("de") == "Deutsch" and names.get("fr") == "fr", f"({names})")
        check("i18n discovery: English listed first",
              n.available_languages()[0][0] == "en")
        n.set_language("de")
        check("i18n discovery: new language usable immediately",
              n.T("k.hello") == "Hallo")
    finally:
        n.load_languages()            # restore the real language files
        n.set_language("pl")


def test_a_cold_catalogue_is_loaded_once_however_many_threads_ask():
    """The lazy load used to be an unguarded check-then-act, in five places.

    Readers live on the engine's worker threads and on the UI thread, so two of
    them could both find the catalogue empty and both scan ``lang/`` - the same
    answer produced twice, at the cost of a second pass over every file.

    Both entry points happen to load eagerly today (``run_cli`` and
    ``App._build_ui`` call ``set_language`` among their first statements, before
    any worker exists), which is a fact about the CALLERS and not a property of
    this module. This pins the property.
    """


    saved = (i18n._catalogue, i18n._LANG)
    loads, seen, ready = [], [], threading.Barrier(6)
    real_load = i18n.load_languages

    def slow_load(directory=None):
        loads.append(1)
        time.sleep(0.05)            # widen the window a racing reader would use
        return real_load(directory)

    i18n.load_languages = slow_load
    try:
        i18n._catalogue = None                                  # a cold module
        errors = []

        def reader():
            ready.wait(timeout=120)
            try:
                seen.append(i18n.T("app.name"))
            except Exception as exc:                # noqa: BLE001 - reported below
                errors.append(exc)

        threads = [threading.Thread(target=reader) for _ in range(5)]
        for t in threads:
            t.start()
        ready.wait(timeout=30)
        for t in threads:
            t.join(timeout=30)

        check("no reader failed on a half-loaded catalogue", not errors, f"({errors})")
        check("the catalogue was scanned once, not once per thread",
              len(loads) == 1, f"({len(loads)} loads for {len(threads)} readers)")
        check("and every reader got the same answer",
              len(set(seen)) == 1 and seen[0], f"({set(seen)})")
    finally:
        i18n.load_languages = real_load
        i18n._catalogue, i18n._LANG = saved


def test_fallback_chain():
    import tempfile, os as _os, json as _json
    import beantester as n
    d = tempfile.mkdtemp(prefix="ns_fb_")
    _json.dump({"_meta": {"code": "en", "name": "English"},
                "k.both": "Both EN", "k.only_en": "Only EN"},
               open(_os.path.join(d, "en.json"), "w", encoding="utf-8"))
    _json.dump({"_meta": {"code": "pl", "name": "Polski"}, "k.both": "Oba PL"},
               open(_os.path.join(d, "pl.json"), "w", encoding="utf-8"))
    try:
        n.load_languages(d)
        n.set_language("pl")
        check("fallback: key present in PL -> Polish text", n.T("k.both") == "Oba PL")
        check("fallback: key missing in PL -> English text", n.T("k.only_en") == "Only EN")
        check("fallback: key missing everywhere -> the key itself",
              n.T("k.nowhere") == "k.nowhere")
        n.set_language("xx")
        check("fallback: unknown language code -> English", n.current_language() == "en")
        check("fallback: explicit language via translate()",
              n.translate("k.both", "pl") == "Oba PL")
    finally:
        n.load_languages()
        n.set_language("pl")


def test_translate_placeholders():
    import beantester as n
    n.set_language("pl")
    msg = n.T("errors.field_number", name="Utrata")
    check("placeholders: value substituted", "Utrata" in msg and "{name}" not in msg,
          f"({msg})")
    check("placeholders: missing argument never raises",
          isinstance(n.T("errors.field_number"), str))
    check("placeholders: unused kwargs are harmless",
          "latency" in n.translate("summary.latency", "en", v=100, extra=1))


def test_a_translation_file_cannot_reach_inside_the_values_it_formats():
    """A language file is contributed input, and it was being handed `str.format`.

    "Adding a language = adding a JSON file; no code changes are needed" is this
    module's own docstring, so the first translation somebody sends is untrusted
    text - and `str.format` walks attributes. Measured before the fix:
    `{name.__class__.__mro__}` rendered the internals of the argument into the
    label, and `{name.nope}` raised AttributeError, which `translate` did not catch.
    One stray character in a translation could take the program down.

    The three cases are the three outcomes that matter: nothing leaks, nothing
    raises, and the thing translations actually do still works.
    """

    i18n.load_languages()
    poisoned = {
        "probe.leak": "leak: {name.__class__.__mro__}",
        "probe.missing_attr": "{name.no_such_attribute}",
        "probe.index": "{name[0]}",
        "probe.plain": "hello {name}",
    }
    english = i18n._languages().texts("en")
    english.update(poisoned)
    try:
        leak = i18n.translate("probe.leak", "en", name="x")
        # Compared against the raw template, not searched for words: the template
        # ITSELF contains "__class__", so "no internals leaked" has to mean
        # "nothing was substituted at all" to be worth anything.
        check("i18n: a template cannot walk into the value it was given",
              leak == poisoned["probe.leak"] and "<class" not in leak, f"({leak})")

        for key in ("probe.missing_attr", "probe.index"):
            out = i18n.translate(key, "en", name="x")
            check(f"i18n: {key} does not raise, it comes back unrendered",
                  isinstance(out, str) and "{" in out, f"({out!r})")

        check("i18n: a plain placeholder still works",
              i18n.translate("probe.plain", "en", name="world") == "hello world")
    finally:
        for key in poisoned:
            english.pop(key, None)


def test_settings_summary_uses_current_language():
    import beantester as n
    orig = n.current_language()
    n.set_language("pl")
    pl = n.settings_summary({"loss": 5})
    n.set_language("en")
    en = n.settings_summary({"loss": 5})
    n.set_language(orig)
    check("summary: defaults to the current UI language",
          "strat" in pl and "loss" in en, f"(pl={pl}, en={en})")


def test_event_kind_labels():
    import beantester as n
    check("event kinds: translated for display",
          n.event_kind_label("BUG", "pl") == "BŁĄD"
          and n.event_kind_label("CHANGE", "pl") == "ZMIANA"
          and n.event_kind_label("BUG", "en") == "BUG")
    check("event kinds: unknown code passes through",
          n.event_kind_label("CUSTOM", "pl") == "CUSTOM")


def test_event_descriptions_translated_at_display():
    import beantester as n
    sh = BeanEngine()
    sh.log_event("RESET", "events.manual_reset")
    desc = sh.events_snapshot()[-1][3]
    check("events: stored as a key, translated at display",
          desc == "events.manual_reset"
          and n.translate(desc, "pl") == "ręczne zerwanie połączeń TCP (RST)"
          and n.translate(desc, "en") == "manual TCP connection reset (RST)")


def test_i18n_non_string_passthrough():
    import beantester as n
    orig = n.current_language()
    n.set_language("en")
    ok = n.T(123) == 123 and n.T(None) is None
    n.set_language(orig)
    check("i18n: non-string passes through unchanged", ok)




# --- i18n system tests (JSON files, fallback chain, placeholders) ----------- #


def test_translated_exceptions():
    import beantester as n
    n.set_language("pl")
    try:
        n.parse_schedule("1:2")
    except ValueError as e:
        msg_pl = str(e)
    check("exceptions: raised in the current UI language (PL)",
          "harmonogramu" in msg_pl, f"({msg_pl})")
    n.set_language("en")
    try:
        n.parse_schedule("1:2")
    except ValueError as e:
        msg_en = str(e)
    check("exceptions: English in EN mode (so the CLI stays English)",
          "Schedule step" in msg_en, f"({msg_en})")
    n.set_language("pl")
    # Through `field_name`, which is how every real caller builds it - the label
    # is "Utrata:" for the form, and a sentence naming the field drops the colon.
    check("exceptions: GUI field error translated with the field name",
          "Pole „Utrata” musi" in n.T("errors.field_number",
                                      name=n.field_name("fields.loss")))
    n.set_language("en")
    check("exceptions: English field error",
          "must be a number" in n.T("errors.field_number", name="Loss"))
    n.set_language("pl")


# blame words: the message describes the INPUT, never the person who typed it
# (Nielsen Norman Group's error-message guidance).
# Deliberately whole words, and deliberately not "not valid" - "X is not a valid
# IP address" describes the value and tells the reader what shape was wanted,
# which is the opposite of blame.
BLAME = {
    "en": (r"\binvalid\b", r"\billegal\b", r"\bbad\b", r"\bwrong\b"),
    "pl": (r"nieprawid", r"niepoprawn", r"\bz[lł]y\b", r"\bz[lł]e\b",
           r"\bz[lł]a\b", r"b[lł][eę]dn"),
}


def _texts_of(code, prefix=""):
    import json as _json
    with open(os.path.join(LANG_DIR, f"{code}.json"), encoding="utf-8") as f:
        data = _json.load(f)
    return {k: v for k, v in data.items()
            if k.startswith(prefix) and isinstance(v, str) and k != "_meta"}


def test_no_message_blames_the_person_reading_it():
    """"Invalid value for 'loss'" told the user they were wrong and nothing else.

    The config loader said that about the very same value the form describes as
    "must be between 0 and 100" - so the tool already knew the useful sentence
    and used the useless one in the file path. Four texts across the two
    languages carried a blame word, and one of them ("bad schedule step") was
    also the only error starting in lower case.

    EVERY text, not just ``errors.*``. The first version of this guard scanned
    that namespace alone, which would have missed the very offender that started
    this: ``log.filter_skipped`` said "Invalid filter expression" and lives under
    ``log.``. Measured when the scope was widened - zero offenders in any
    namespace - so the wider rule costs nothing today and is the one that
    actually holds.

    Deliberately not banned: "is not a valid IP address". It describes the value
    and names the shape that was wanted, which is the opposite of blame. If a
    text ever genuinely needs one of these words, this test is where that
    argument gets made.
    """
    import re as _re
    for code, patterns in BLAME.items():
        texts = _texts_of(code)
        check(f"i18n {code}: the scan actually read the language file",
              len(texts) >= 200, f"({len(texts)} keys)")
        offenders = sorted(k for k, v in texts.items()
                           if any(_re.search(p, v, _re.I) for p in patterns))
        check(f"i18n {code}: no message blames the reader", not offenders,
              f"({offenders})")


def test_every_error_reads_like_a_sentence():
    """Capital letter at the front, terminal punctuation at the end.

    Not pedantry: these strings are shown on their own - under a field in the
    form, in a dialog, after ``[bean] error:`` - so a fragment reads as a
    truncation. Three were missing their full stop and one began lower case,
    which is what a namespace with no guardian looks like after a few years.
    """
    stops = (".", "?", "!", *i18n.WIDE_STOPS)
    for code in LANGS:
        texts = _texts_of(code, "errors.")
        check(f"i18n {code}: the error namespace is not empty", len(texts) >= 20,
              f"({len(texts)} keys)")
        no_stop = sorted(k for k, v in texts.items()
                         if not v.rstrip().endswith(stops))
        check(f"i18n {code}: every error ends a sentence", not no_stop,
              f"({no_stop})")
        lower = sorted(k for k, v in texts.items()
                       if v[:1].islower())
        check(f"i18n {code}: every error starts a sentence", not lower,
              f"({lower})")
