"""Damaged and odd files, through every reader this program has for a file of the user's.

Two kinds of file, two promises:

* **the program's own** (window state, profiles): the window always opens, what can be read
  is used, and a file that cannot be read is moved aside whole - never written over;
* **a file the person points at** (``--config``, ``--scenario``): settings, or a
  ``ValueError`` with a sentence, and the file stays as it was. Somebody else's file is not
  ours to rename.

Two ways a file goes bad: JSON of any shape somebody typed or a tool wrote, and a good file
with some bytes changed or its end missing (a full disk, a copy that stopped half way).
"""
import itertools
import json
import math
import os

import pytest
from hypothesis import given
from hypothesis import strategies as st

from beantester import DEFAULT_SETTINGS, hotkeys, jsonfile, scenario
from beantester import settings as settings_module
from beantester.gui import prefs, profiles, ui_state
from beantester.mcp import gate
from fuzzing import DEPTH, ODD, damaged, finds, inputs, json_values
from gui_harness import ROOT, run_gui


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    """A new empty folder per call: a broken file is moved aside inside its own folder."""
    root, number = tmp_path_factory.mktemp("files"), itertools.count()

    def new():
        path = root / str(next(number))
        path.mkdir()
        return path
    return new


def _as_bytes(value):
    return json.dumps(value).encode()


# -- the program's own files ------------------------------------------------------ #
STATE_KEYS = sorted(ui_state.DEFAULTS) + [prefs.ui_key(p.key) for p in prefs.PREFS]
GOOD_STATE = _as_bytes(dict(ui_state.DEFAULTS, **{prefs.ui_key(p.key): p.default for p in prefs.PREFS
                                                  if p.default is not None}))
# One odd value under EVERY key first: drawn as a key and a value apart, the one pair that
# matters comes up about once in 250 files (measured - it missed two real faults).
STATES = (json_values.map(lambda value: _as_bytes(dict.fromkeys(STATE_KEYS, value)))
          | st.dictionaries(st.sampled_from(STATE_KEYS) | st.text(max_size=6), json_values,
                            max_size=6).map(_as_bytes)
          | json_values.map(_as_bytes) | st.binary(max_size=60) | damaged([GOOD_STATE]))


def _nothing_was_lost(path, raw, store):
    """Either the store took the file, or the same bytes stand beside it under another name."""
    if path.is_file():
        assert path.read_bytes() == raw
        return
    kept = [p.read_bytes() for p in path.parent.iterdir()]
    assert kept == [raw], f"{len(kept)} files where the broken one stood"
    assert store.problem, "a file was moved aside in silence"


def window_state_is_read_whatever_it_holds(raw, folder):
    path = folder() / "ui.json"
    path.write_bytes(raw)
    levels = gate.read_levels(str(path))          # the assistants' reader, which moves nothing
    assert path.read_bytes() == raw
    assert not levels.act or levels.read
    store = ui_state.UiStateStore(str(path))
    _nothing_was_lost(path, raw, store)
    for key, default in ui_state.DEFAULTS.items():
        assert isinstance(store.get(key), type(default)), f"{key}: {store.get(key)!r}"
    for pref in prefs.PREFS:
        value = prefs.coerce(pref, store.get(prefs.ui_key(pref.key), pref.default))
        json.dumps(value, allow_nan=False)
        assert prefs.coerce(pref, value) == value, f"{pref.key}: {value!r} reads as something else"
        if pref.kind == prefs.CHOICE:
            assert value in [choice for choice, _label in pref.choices], f"{pref.key}: {value!r}"
        if pref.kind == prefs.NUMBER and pref.bounds:
            assert pref.bounds[0] <= value <= pref.bounds[1], f"{pref.key}: {value!r}"


@inputs(250)
@given(raw=STATES)
def test_the_window_state_is_read_whatever_the_file_holds(raw, folder):
    window_state_is_read_whatever_it_holds(raw, folder)


def test_a_state_reader_that_trusts_the_file_is_noticed(monkeypatch, folder):
    monkeypatch.setattr(ui_state.UiStateStore, "_clean", staticmethod(lambda data: (data, [])))
    finds(window_state_is_read_whatever_it_holds, raw=STATES, folder=st.just(folder))


GOOD_PROFILES = _as_bytes({"Office": {"lat": 40, "jit": 5}, "Train": {"loss": 2.5, "down": 384}})
PROFILES = (json_values.map(lambda value: _as_bytes({"Mine": {"lat": value}, "Other": {"lat": 40}}))
            | st.dictionaries(st.text(max_size=8), json_values | st.dictionaries(
                st.sampled_from(["lat", "jit", "loss", "down", "buffer", "zz"]), json_values, max_size=4),
                              max_size=4).map(_as_bytes)
            | json_values.map(_as_bytes) | st.binary(max_size=60) | damaged([GOOD_PROFILES]))


def profiles_are_read_whatever_the_file_holds(raw, folder):
    path = folder() / "profiles.json"
    path.write_bytes(raw)
    store = profiles.ProfileStore(str(path))
    _nothing_was_lost(path, raw, store)
    for name in store.names():
        assert all(math.isfinite(v) for v in store.get(name).values()), f"{name}: {store.get(name)}"


@inputs(250)
@given(raw=PROFILES)
def test_the_profiles_are_read_whatever_the_file_holds(raw, folder):
    profiles_are_read_whatever_the_file_holds(raw, folder)


def test_a_broken_file_that_is_deleted_instead_of_kept_is_noticed(monkeypatch, folder):
    monkeypatch.setattr(jsonfile, "quarantine", lambda path: os.remove(path) or "gone")
    finds(profiles_are_read_whatever_the_file_holds, raw=PROFILES, folder=st.just(folder))


def test_the_window_opens_whatever_its_two_files_hold():
    """The promise itself, through the real App: every key it reads while it opens, found by
    asking it, holds something odd - several at once, as in a file somebody edited."""
    run_gui("""
        import json, random
        import beantester.gui.profiles as _profiles
        import beantester.gui.ui_state as _ui
        from beantester import globalkeys
        globalkeys.backend = lambda *a, **k: None       # a file may turn system-wide shortcuts on

        asked, real = set(), _ui.UiStateStore.get
        def get(self, key, default=None):
            asked.add(key)
            return real(self, key, default)
        _ui.UiStateStore.get = get
        bnt.App(tk.Tk())._tick()
        assert len(asked) > 20 and "page" in asked and "pref.rate_unit" in asked, sorted(asked)

        ODD = %r + ["control", "1x1+0+0", ["kb", 3], {"col": "kb", "reverse": "yes"}, {"x": {"y": [1]}},
                    {"connections": {"order": [{}, "pid"], "hidden": 5, "widths": {"proc": "x"}}, "events": 7}]
        rng, broken = random.Random(20261222), []
        state = _ui.UiStateStore.__init__.__defaults__[0]
        kept = _profiles.ProfileStore.__init__.__defaults__[0]
        for _ in range(%d):
            wrong = {key: rng.choice(ODD) for key in rng.sample(sorted(asked), rng.randint(1, 8))}
            mine = {"Mine": rng.choice([*ODD, {"lat": rng.choice(ODD)}])}
            for path, content in ((state, wrong), (kept, mine)):
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(content, fh)
            try:
                window = tk.Tk()
                bnt.App(window)._tick()
                window.destroy()
            except Exception as exc:
                broken.append(f"{wrong} {mine}: {type(exc).__name__}: {str(exc)[:80]}")
        assert not broken, "the window did not open: " + " || ".join(b[:400] for b in broken[:3])
    """ % (ODD, min(400, 40 * DEPTH)))


# -- files the person points at ---------------------------------------------------- #
def _shipped_scenarios():
    where = os.path.join(ROOT, "scenarios")
    names = [os.path.join(where, name) for name in sorted(os.listdir(where)) if name.endswith(".json")]
    assert len(names) >= 3, names
    contents = []
    for name in names:
        with open(name, "rb") as fh:
            contents.append(fh.read())
    return contents


READERS = {"config": (settings_module, "load_config_file"), "scenario": (scenario, "load_scenario_file")}
GOOD_FILES = {"config": [_as_bytes(dict(DEFAULT_SETTINGS, loss=5, target="chrome.exe"))],
              "scenario": _shipped_scenarios()}


def a_named_file_is_read_or_refused(kind, raw, folder):
    module, name = READERS[kind]
    path = folder() / "mine.json"
    path.write_bytes(raw)
    try:
        getattr(module, name)(str(path))
    except ValueError as exc:
        assert str(exc).strip(), "refused without a word"
    assert path.read_bytes() == raw and len(list(path.parent.iterdir())) == 1, "the file was touched"


def _content(kind):
    return damaged(GOOD_FILES[kind]) | json_values.map(_as_bytes) | st.binary(max_size=60)


@pytest.mark.parametrize("kind", sorted(READERS))
@inputs(150)
@given(data=st.data())
def test_a_damaged_file_is_settings_or_a_sentence_and_stays_where_it_is(kind, data, folder):
    a_named_file_is_read_or_refused(kind, data.draw(_content(kind)), folder)


@pytest.mark.parametrize("kind", sorted(READERS))
def test_a_reader_that_moves_the_persons_file_is_noticed(monkeypatch, kind, folder):
    def careless(path):
        found, problem = jsonfile.read_json(path)
        if problem:
            raise ValueError(problem)
        return found
    monkeypatch.setattr(*READERS[kind], careless)
    finds(lambda raw: a_named_file_is_read_or_refused(kind, raw, folder), raw=_content(kind),
          raises=(AssertionError, FileNotFoundError))


# -- the pieces -------------------------------------------------------------------- #
@inputs(400)
@given(raw=st.binary(max_size=60) | json_values.map(_as_bytes)
       | st.text(alphabet='{}[]",:0123456789eE+-.\\utrfalsn \n', max_size=40).map(str.encode))
def test_any_bytes_are_json_or_a_value_error(raw):
    for unique in (False, True):
        try:
            jsonfile.parse(raw, unique_keys=unique)
        except ValueError:
            pass


@inputs(100)
@given(value=json_values)
def test_what_is_written_is_read_back_the_same(value, folder):
    path = str(folder() / "value.json")
    assert jsonfile.write_json(path, value) is None
    assert jsonfile.load_json(path) == value


CHORDS = st.lists(st.sampled_from(["Ctrl", "ctrl", "Alt", "Shift", "Win", "Super", "A", "z", "5", "F5", "F24",
                                   "F25", ",", "Tab", "Space", " ", "", "\u00df", "\u0661", "Return"]),
                  max_size=5).map("+".join) | st.text(max_size=12)


@inputs(400)
@given(text=CHORDS)
def test_any_shortcut_text_is_one_shortcut_or_refused(text):
    try:
        chord = hotkeys.parse(text)
    except hotkeys.ChordError:
        return
    if chord is None:
        return
    assert hotkeys.parse(chord.text()) == chord, f"{text!r} is shown as {chord.text()!r}"
    for platform in ("win32", "linux"):
        for rule in (hotkeys.check_window, hotkeys.check_global):
            try:
                rule(chord, platform)
            except hotkeys.ChordError:
                pass
        assert hotkeys.tk_sequences(chord, platform), f"{chord.text()!r} would never fire on {platform}"
