"""What a person types into the new window, and what a damaged settings file holds, at random.

Everything here is behind the window (``beantester/window/core``) and needs no toolkit. The window itself
under random hands is ``test_window_hands.py``.
"""
import json

import pytest
import window_rig as rig
from fuzzing import (damaged, expression, finds, inputs, ip_term, json_values, name_term, port_term, schedule,
                     some_settings)
from hypothesis import given
from hypothesis import strategies as st

from beantester import hotkeys
from beantester.gui.prefs import ui_key
from beantester.presets import PRESETS
from beantester.settings import DEFAULT_SETTINGS
from beantester.window.core import form as form_module
from beantester.window.core import keys, networks, questions, summary, tables
from beantester.window.core.form import FIELDS, read
from beantester.window.core.pages import PAGES
from beantester.window.core.prefs import KNOWN, SCALES

pytestmark = pytest.mark.hypothesis         # what the weekly run selects its tests by

anything = st.one_of(json_values, expression(port_term), expression(ip_term), expression(name_term), schedule,
                     st.sampled_from(["1,5", "1_0", " 5 ", chr(0x663), chr(0), "0x10", "5e3", "-0", "+1"]))
typing = st.lists(st.tuples(st.sampled_from(sorted(FIELDS)), anything), min_size=1, max_size=8)


@pytest.fixture(scope="module")
def program(tmp_path_factory):
    with rig.running(tmp_path_factory.mktemp("window")) as made:
        yield made


def what_the_form_holds_a_session_takes(program, typed):
    form = program.form
    form.faults.clear()
    form.replace(DEFAULT_SETTINGS)
    for key, raw in typed:
        form.put(key, raw)
        assert key not in form.faults or form.raw()[key] == str(raw), "a mistake stays as it was typed"
    for key, value in form.values.items():
        assert read(FIELDS[key], value) == value, (key, value)
    if form.faults:
        with pytest.raises(ValueError, match="."):
            form.settings()
    else:
        assert set(form.settings()) == set(DEFAULT_SETTINGS)
    found = summary.facts(program)
    assert sum(summary.counts(found)) == len(found)
    assert all(fact.name and fact.value and not fact.waits for fact in found)
    assert summary.in_words(program, form.values, summary.BEFORE)
    form.clear()
    assert form.nothing_differs() and set(form.faults) <= form_module.APART       # those are on the Settings page


@inputs(150)
@given(typed=typing)
def test_what_is_typed_never_leaves_a_value_the_engine_refuses(program, typed):
    what_the_form_holds_a_session_takes(program, typed)


def test_a_form_that_keeps_mistakes_is_found(program, monkeypatch):
    monkeypatch.setattr(form_module, "read", lambda _field, raw: raw)
    finds(lambda typed: what_the_form_holds_a_session_takes(program, typed), raises=Exception, typed=typing)


@inputs(80)
@given(first=some_settings, second=some_settings)
def test_a_file_and_the_way_back(program, first, second):
    """Settings come from a file, a session runs with them, others come, "Undo" and "Clear all" bring them back."""
    form = program.form
    form.replace({**DEFAULT_SETTINGS, **first})
    good = dict(form.values)
    form.applied = dict(good)
    try:
        form.replace({**DEFAULT_SETTINGS, **second})
        found = summary.facts(program)
        waiting = {key for fact in found if fact.waits for key in fact.keys}
        assert form.pending() | form.waiting() <= waiting | form_module.APART
        for fact in found:
            assert fact.value and fact.was != fact.value and (fact.on or fact.waits)
        for fact in found:
            form.bring_back(fact.keys)
        assert not any(fact.waits for fact in summary.facts(program)), "line by line is all of it"
        form.take_back()
        assert form.values == good and not form.pending() and not form.waiting()
        assert form.profile == form.playing(), "the same values are the same network"
        form.clear()
        form.unclear()
        assert form.values == good
    finally:
        form.applied = None


# -- the networks on the page ---------------------------------------------------------------------------------- #
@given(liked=st.sets(st.sampled_from(sorted(PRESETS))), own=st.integers(0, 12),
                  chosen=st.sampled_from(["", "gone", "Own 0", *PRESETS]))
def test_any_choice_of_networks_makes_a_list_without_doubles(liked, own, chosen):
    made = networks.Networks.__new__(networks.Networks)
    names = [f"Own {at}" for at in range(own)]
    made.names, made.favourites = lambda: names, lambda: [name for name in PRESETS if name in liked]
    made.get = lambda name: name in PRESETS or name in names
    shown = made.quick(chosen)
    assert len(set(shown)) == len(shown) >= len(networks.QUICK) and shown[0] == "presets.perfect"
    assert liked <= set(shown) and len(shown) <= max(len(networks.QUICK), len(liked) + 2)
    assert (chosen in shown) == bool(chosen and made.get(chosen)) or chosen == ""


# -- the settings file ------------------------------------------------------------------------------------- #
OWN = ["page", "conn_sort", "event_sort", "profile", "language", "tables", "main_window", "overlay.pos",
       "recent_targets", "favourite_networks", "open_cards"]
files = st.dictionaries(st.sampled_from(OWN + [ui_key(key) for key in KNOWN]), json_values, max_size=6)
GOOD = json.dumps({"page": "live", "language": "pl", ui_key("theme"): "ocean", ui_key("interface_size"): 125,
                   "conn_sort": {"col": "proc", "reverse": False},
                   "tables": {"window.events": {"order": ["what"], "hidden": [], "widths": {"what": 30}}}}).encode()


def the_program_opens(folder, data):
    with rig.running(folder, ui=data, profiles=data) as program:
        program.open()
        program.tick()
        assert program.page in PAGES
        for key, sizes in SCALES.items():
            assert program.prefs[key] in sizes
        for table in (tables.connection_table(program), tables.events_table(program)):
            assert set(tables.arrangement(program, table).order) == {column.key for column in table.columns}
        assert program.connections.limit >= 0
        assert all(text.strip() for text in program.last_programs.targets) and program.networks.favourites() is not None
        for name in program.networks.names():
            assert summary.network_line(program, name)
            program.choose_network(name)


@inputs(40)
@given(data=files)
def test_any_value_in_the_settings_file(tmp_path_factory, data):
    the_program_opens(tmp_path_factory.mktemp("any"), json.dumps(data).encode())


@inputs(40)
@given(data=damaged([GOOD]))
def test_a_damaged_settings_file(tmp_path_factory, data):
    the_program_opens(tmp_path_factory.mktemp("damaged"), data)


# -- a number, keys, a search ------------------------------------------------------------------------------ #
@inputs(150)
@given(text=st.text(max_size=12) | st.floats().map(str) | st.integers().map(str))
def test_a_typed_preference_is_a_good_number_or_a_reason(program, text):
    for key in ("log_lines", "chart_seconds"):
        pref = KNOWN[key]
        if pref.bounds is None:
            continue
        before = program.prefs[key]
        fault = program.prefs.typed(key, text)
        now = program.prefs[key]
        assert now == before if fault else pref.bounds[0] <= now <= pref.bounds[1]


@inputs(150)
@given(text=st.text(max_size=14) | st.sampled_from(["Ctrl+F", "Ctrl+Shift+K", "F5", "Ctrl+Alt+Delete", "A"]))
def test_keys_are_taken_or_refused_with_a_reason(program, text):
    for key in (*keys.HERE, *keys.EVERYWHERE):
        try:
            chord = hotkeys.parse(text)
            assert chord is not None or not text.strip()
            if chord is not None:
                keys.check(program, key, chord)
        except hotkeys.ChordError as refused:
            said = keys.words(refused)
            assert said and ("{" not in said or "{" in text)


@inputs(150)
@given(words=st.text(max_size=20) | st.lists(st.sampled_from(["loss", "DNS", "port", "upload", "nat"])).map(" ".join))
def test_a_search_of_the_settings(words):
    split = words.casefold().split()
    found = questions.found_cards(split)
    assert len(found) == len(set(found))
    assert set(questions.found_cards(split * 2)) == set(found) and (split or found)
