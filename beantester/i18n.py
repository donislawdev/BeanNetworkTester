"""i18n - translations loaded from ``lang/<code>.json`` files.

Only English slug keys (e.g. ``app.tabs.statistics``) appear in the code;
texts live in the JSON files. The lookup chain is: selected language ->
English fallback -> the key itself. Adding a language = adding a JSON file;
no code changes are needed.
"""
import json
import os
import re
import string
import threading

from . import winenv
from .jsonfile import load_json
from .paths import lang_dir

FALLBACK_LANGUAGE = "en"

# Chinese is two scripts, not one with regional spellings, and a reader of either may not
# read the other: `zh.json` is Simplified, `zh-Hant.json` Traditional. These are the parts
# of a locale name that ask for Traditional - the script itself, or a place that writes it.
TRADITIONAL_CHINESE = {"hant", "tw", "hk", "mo"}

# The colon a form label ends with, in either width - the second (U+FF1A) is what
# a CJK label carries. Built from its code point, not typed, so the two cannot be
# mistaken for each other in a review. See field_name().
LABEL_COLONS = ":" + chr(0xFF1A)

# The full-width sentence ends (U+3002 full stop, U+FF01 exclamation mark, U+FF1F
# question mark): Chinese and Japanese put no space after them. Built from code points,
# like the colon above. See sentences().
WIDE_STOPS = (chr(0x3002), chr(0xFF01), chr(0xFF1F))


class _Catalogue:
    """The languages of one folder: their names at once, their texts when first asked for.

    A run uses two languages, its own and English. Reading all of them cost every start
    2 ms and a third of a megabyte a file (measured 2026-12-23), and there are twenty.
    """

    # What `"_meta"` looks like at the head of a file. One that does not start this way is
    # read whole at once, so a stray or broken file is still found before it is offered.
    HEAD = re.compile(rb'(?:\xef\xbb\xbf)?\s*\{\s*"_meta"\s*:\s*(\{[^{}]*\})\s*,')

    def __init__(self, directory):
        self.names = {}                 # code -> the language's own name
        self._waiting = {}              # code -> path of a file not read yet
        self._texts = {}                # code -> {key: text}
        self._everywhere = {}           # keys somebody asked for in every language -> the answer
        self._lock = threading.Lock()   # one reading of a file, however many threads ask
        try:
            files = sorted(os.listdir(directory))
        except OSError:
            files = []
        for fname in files:
            if fname.lower().endswith(".json"):
                self._add(os.path.join(directory, fname))

    def _add(self, path):
        meta, texts = self._head(path), None
        if meta is None:
            texts = _read_language(path)
            if texts is None:
                return
            meta = texts.pop("_meta", None)
        if not isinstance(meta, dict):      # "_meta": "en" - the texts are still good
            meta = {}
        code = str(meta.get("code") or os.path.splitext(os.path.basename(path))[0]).strip().lower()
        if not code:
            return
        if code in self.names and texts is None:
            # A second file for this language. Read now, so that a broken one cannot take
            # the place of one that works.
            texts = _read_language(path)
            if texts is None:
                return
            texts.pop("_meta", None)
        self.names[code] = str(meta.get("name") or code)
        # Of two files with one code the later one is the language, whichever way it was read.
        self._waiting.pop(code, None)
        self._texts.pop(code, None)
        if texts is None:
            self._waiting[code] = path
        else:
            self._texts[code] = texts

    def _head(self, path):
        """The ``_meta`` object a language file starts with, or None to read it whole."""
        try:
            with open(path, "rb") as handle:
                found = self.HEAD.match(handle.read(512))
            return json.loads(found.group(1)) if found else None
        except (OSError, ValueError):
            return None

    def texts(self, code):
        """``{key: text}`` of a language, empty for one there is not.

        A file that turns out broken only here leaves the list, and English answers.
        """
        texts = self._texts.get(code)
        if texts is not None or code not in self.names:
            return texts or {}
        with self._lock:
            path = self._waiting.pop(code, None)
            if path is not None:
                texts = _read_language(path)
                if texts is None:
                    self.names.pop(code, None)
                else:
                    texts.pop("_meta", None)
                    self._texts[code] = texts
        return self._texts.get(code) or {}

    def everywhere(self, keys):
        """``((key, text), ...)``: what each of ``keys`` is called in every language, English where one is silent.

        Only the answer is kept, and one file at a time is read for it: all of them together are 8 MB,
        and saving a network under a new name asks this (measured 2026-12-29).
        """
        keys = tuple(keys)
        if keys not in self._everywhere:
            english = self.texts(FALLBACK_LANGUAGE)
            with self._lock:
                languages = [(code, self._texts.get(code) or self._waiting.get(code) or {}) for code in self.names]
            said = []
            for code, texts in languages:
                if isinstance(texts, str):
                    texts = self._read_once(code, texts)
                said.append([texts.get(key, english.get(key, key)) for key in keys])
            self._everywhere[keys] = tuple(
                (key, texts[at]) for at, key in enumerate(keys) for texts in said)
        return self._everywhere[keys]

    def _read_once(self, code, path):
        """The texts of a file that is not kept. One that turns out broken leaves the list, as in ``texts``."""
        texts = _read_language(path)
        if texts is None:
            with self._lock:
                if self._waiting.get(code) == path:
                    del self._waiting[code]
                    self.names.pop(code, None)
        return texts or {}


def _read_language(path):
    """The whole of one language file, or None for one that cannot be used."""
    try:
        data = load_json(path)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return {str(k): v if k == "_meta" else str(v) for k, v in data.items()}


_catalogue = None       # read lazily on first use (see _languages)
_LANG = None            # resolved lazily on first use (see _resolve_language)

# Guards the LAZY load only - never a lookup, and never load_languages() itself.
# See _languages for both halves of why.
_load_lock = threading.Lock()


def load_languages(directory=None):
    """(Re)read the translation files of the lang directory; the set of their codes.

    Each file maps translation keys to texts and may carry a ``"_meta"`` object
    with ``{"code": ..., "name": ...}``. A broken or unreadable file is skipped
    so it can never break app startup.
    """
    global _catalogue
    _catalogue = _Catalogue(directory or lang_dir())
    return set(_catalogue.names)


def _languages():
    """The catalogue, read once however many threads ask at the same time.

    Both entry points happen to load eagerly today (``run_cli`` and
    ``App._build_ui`` each call ``set_language`` as one of their first statements,
    before any worker thread exists), so the lock is hardening rather than a bug
    being fixed: "nobody reaches it today" is a fact about the callers, not a
    property of the module.

    It deliberately does NOT wrap ``load_languages`` itself: that one is public,
    tests call it directly to reload, and a lock around it would be a lock held
    across disk I/O for callers who are not racing anybody.
    """
    if _catalogue is None:
        with _load_lock:
            if _catalogue is None:       # somebody else may have read it while we
                load_languages()         # waited - checked again inside the lock
    return _catalogue


def language_codes():
    """The codes of every language there is, whether its texts were read yet or not."""
    return list(_languages().names)


def said_everywhere(keys):
    """``((key, text), ...)`` of a few texts in every language, without keeping the languages in memory."""
    return _languages().everywhere(keys)


def available_languages():
    """``[(code, display name), ...]`` with the fallback (English) listed first."""
    return sorted(_languages().names.items(), key=lambda pair: (pair[0] != FALLBACK_LANGUAGE, pair[0]))


def _system_locale():
    """What the system says about its language: "pl_PL.UTF-8", "zh-Hant-TW", or "".

    The variables come first, on Windows too: somebody who sets one means it. Windows
    itself is asked for a name with an ISO code in it, because ``locale.getlocale()``
    answers there in words ("Polish_Poland", "Chinese (Traditional)_Taiwan").
    """
    for name in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        if os.environ.get(name):
            return os.environ[name]
    if winenv.is_windows():
        return winenv.user_locale_name()
    import locale
    try:
        return locale.getlocale()[0] or ""
    except ValueError:                      # a locale name Python cannot read
        return ""


def detect_language():
    """Pick the startup language from the system locale (best match, else English)."""
    tag = _system_locale().split(":")[0].split(".")[0].split("@")[0].lower().replace("_", "-")
    codes = language_codes()
    language, *rest = tag.split("-")
    if language == "zh":
        traditional = "hans" not in rest and TRADITIONAL_CHINESE.intersection(rest)
        wanted = ["zh-hant" if traditional else "zh"]
    else:
        # Itself, then its language, then the one variant of that language there is: a
        # reader in Lisbon is served better by Brazilian Portuguese than by English.
        wanted = [tag, language, *(code for code in codes if code.startswith(language + "-"))]
    return next((code for code in wanted if code in codes), FALLBACK_LANGUAGE)


def _resolve_language():
    """Return the active language, detecting it lazily on first use.

    Detection scans the ``lang/`` directory, so doing it at import time made
    ``import beantester`` perform disk I/O as a side effect.
    """
    global _LANG
    if _LANG is None:
        _LANG = detect_language()
    return _LANG


def set_language(lang):
    """Switch the UI language and say which one is in use now.

    An unknown or unreadable one falls back to English.
    """
    global _LANG
    lang = str(lang or "").strip().lower()
    languages = _languages()
    languages.texts(lang)               # read now, so a broken file is known by the next line
    _LANG = lang if lang in languages.names else FALLBACK_LANGUAGE
    return _LANG


def current_language():
    return _resolve_language()


class _PlainFieldsOnly(string.Formatter):
    """Substitutes ``{name}`` and nothing else - no attributes, no indexing.

    ``str.format`` walks attributes: ``"{x.__class__.__mro__}".format(x=1)`` is a
    perfectly valid template. The text being walked comes out of
    ``lang/<code>.json``, and this module's own docstring calls adding one of those
    the way to add a language - "no code changes are needed". So the first
    translation somebody contributes is untrusted input by any honest reading, and
    it was being handed a language feature nobody needs.

    MEASURED 2026-08-26, both halves: a poisoned string rendered the internals of
    its argument into a GUI label, and a template naming an attribute that does not
    exist raised ``AttributeError`` - which ``translate`` did not catch, so one
    stray character in a translation file could take the program down in whatever
    window happened to render it.

    The rule is as strict as it is because the files say it can be: every
    placeholder in the shipped language files is a plain name. No positional field,
    no attribute, no index, no format spec. Nothing legitimate is refused here - that
    was checked before the rule was chosen, not after.
    """

    def get_field(self, field_name, args, kwargs):
        if not field_name.isidentifier():
            raise ValueError(f"unsupported placeholder: {field_name!r}")
        return kwargs[field_name], field_name


_FORMATTER = _PlainFieldsOnly()


def translate(key, lang=None, **fmt):
    """Translate a key: requested language -> English fallback -> the key itself.

    Non-string input passes through unchanged. Optional keyword arguments are
    substituted into ``{name}`` placeholders; a malformed template never raises.
    A code may be written the way its file is ("pt-BR").
    """
    if not isinstance(key, str):
        return key
    languages = _languages()
    text = languages.texts(lang.lower() if lang else _resolve_language()).get(key)
    if text is None:
        text = languages.texts(FALLBACK_LANGUAGE).get(key, key)
    if fmt:
        # The untranslated text is a better answer than a crash OR than a leak:
        # anything this formatter refuses comes back with its braces showing,
        # which is visibly wrong to the translator and harmless to the user.
        try:
            return _FORMATTER.vformat(text, (), fmt)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            return text
    return text


def T(key, **fmt):
    """Translate a key in the current UI language."""
    return translate(key, None, **fmt)


def field_name(key, lang=None):
    """A field label for use INSIDE a sentence: the same text, without its colon.

    A field label is written for the form, where it stands to the left of the box
    you type in and ends with a colon ("Latency:"). Every other reader puts that
    same string into running text - an error message names the field, the profile
    warning lists several - and there the colon is punctuation from a different
    sentence: ``Field 'Latency:' must be between 0 and 600000.``

    So the colon belongs to the label and stripping it belongs HERE, in one place,
    rather than in each message. The GUI's own short form builds on this and drops
    the parenthetical too, which only a compact list wants.

    Both widths are stripped. A CJK label ends in the full-width colon (U+FF1A),
    which is correct there - it carries its own spacing, which is why the Chinese
    prefixes have no trailing space where English does - and ``rstrip(":")`` walks
    straight past it. No shipped label needs this today; it is here because the
    one that does would fail silently, mid-sentence, in a language whose reader
    is least likely to be the person reading this file.
    """
    return str(translate(key, lang)).rstrip().rstrip(LABEL_COLONS).rstrip()


def section_name(key, lang=None):
    """A form section's title for use INSIDE a sentence: the title without its hint.

    Some titles carry a hint for the form ("Speed limit  (0 = unlimited)"), which in
    a sentence is a second sentence wedged into the first. Most languages set the hint
    off with two spaces, Chinese and Japanese with a full-width parenthesis (U+FF08) and no
    space, so the title ends at whichever comes first. A name that keeps its own
    parenthesis with ONE space ("Blocking (firewall)") stays whole, and the Chinese one
    loses it, which still names the section.
    """
    title = str(translate(key, lang))
    for mark in ("  ", chr(0xFF08)):          # U+FF08, the full-width "("
        title = title.split(mark)[0]
    return title.strip()


def sentences(texts):
    """Translated sentences as one line: a space between two, as English writes them,
    and none after a full-width stop - there a space is a gap in the middle of a
    Chinese line (the NAT and STUN conclusions, seen on the render 2026-11-10)."""
    out = ""
    for text in texts:
        if out and not out.endswith(WIDE_STOPS):
            out += " "
        out += text
    return out


def event_kind_label(kind, lang=None):
    """Human-readable label for a canonical event kind (START, CHANGE, ...)."""
    key = "events.kind_" + str(kind).lower()
    out = translate(key, lang)
    return str(kind) if out == key else out

