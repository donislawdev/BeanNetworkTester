"""Random settings through every door they come in by, and out again as a command.

The doors: the window's form, a ``--config`` file, a ``--scenario`` file and the line an
AI assistant's session sends. Whatever is in them, the answer is settings or a
``ValueError`` with a finished sentence - any other exception is a traceback for a person.

The way out: the command that repeats a session. The program's own parser must take it and
get the same session back; a command that is refused, or that means something else, is
worse than none.
"""
import contextlib
import ctypes
import io
import json
import sys
import time

import pytest
from hypothesis import given
from hypothesis import strategies as st

from beantester import DEFAULT_SETTINGS, clicontrol, repro, scenario
from beantester import fields as F
from beantester import settings as settings_module
from beantester.cli import build_arg_parser, config_from_args
from beantester.matchers import KIND_PROCESS, parse_matcher
from fuzzing import (expression, finds, inputs, ip_term, json_values, name_term, port_term,
                     schedule, session_fields, some_settings)

PARSER = build_arg_parser()
KEYS = st.sampled_from(sorted(DEFAULT_SETTINGS))


# -- the command that repeats a session ------------------------------------------- #
def the_command_gives_the_session_back(raw):
    try:
        wanted = settings_module.settings_from_raw(raw)
    except ValueError:
        return
    argv = repro.settings_to_cli(wanted)
    said = io.StringIO()
    try:
        with contextlib.redirect_stderr(said):
            back = config_from_args(PARSER.parse_args(argv))["settings"]
    except (SystemExit, ValueError) as exc:
        raise AssertionError(f"refused: {argv} {exc} {said.getvalue()[-160:]}") from exc
    for field in session_fields():
        a, b = wanted[field.key], back[field.key]
        if field.kind == F.NUMBER:
            whole = field.key in repro.WHOLE_NUMBER_FLAGS
            same = float(int(a) if whole else a) == float(b)
        else:
            same = str(a or "").strip() == str(b or "").strip()
        assert same, f"{field.key}: {a!r} came back as {b!r} through {argv}"


@inputs(250)
@given(raw=some_settings)
def test_the_command_for_any_settings_gives_the_same_settings_back(raw):
    the_command_gives_the_session_back(raw)


def test_a_command_that_loses_a_setting_is_noticed(monkeypatch):
    monkeypatch.setattr(repro, "_with_value", lambda flag, text: [flag, text])
    finds(the_command_gives_the_session_back, raw=some_settings)


# What each argument may hold: any text a person can type, and the characters shells and
# CommandLineToArgvW treat specially, packed together.
ARGUMENTS = st.lists(st.text(alphabet=st.characters(blacklist_categories=("Cs", "Cc")), max_size=16)
                     | st.text(alphabet='ab\\" ^&|<>!;,', max_size=10), min_size=1, max_size=4)


def _windows_argv(line):
    shell = ctypes.windll.shell32
    shell.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
    shell.CommandLineToArgvW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
    count = ctypes.c_int()
    found = shell.CommandLineToArgvW(line, ctypes.byref(count))
    return [found[i] for i in range(count.value)][1:]


def windows_hands_over_what_was_quoted(values):
    values = [v for v in values if "re:" not in v.lower()]     # those are respelled on purpose
    line = " ".join(repro._quote(v) for v in values)
    assert _windows_argv("x " + line) == values, line


@pytest.mark.skipif(sys.platform != "win32", reason="CommandLineToArgvW is Windows' own")
@inputs(400)
@given(values=ARGUMENTS)
def test_windows_reads_every_quoted_argument_as_it_was(values):
    windows_hands_over_what_was_quoted(values)


@pytest.mark.skipif(sys.platform != "win32", reason="CommandLineToArgvW is Windows' own")
def test_a_missing_escape_in_the_quotes_is_noticed(monkeypatch):
    monkeypatch.setattr(repro, "_quote", lambda v: f'"{v}"')
    finds(windows_hands_over_what_was_quoted, values=ARGUMENTS)


# -- a pattern that never comes back ------------------------------------------------ #
_LETTER = st.sampled_from("bcqxz7_-")
_CLASS = st.sampled_from([r"\w", r"\D", r"\S", "[b-f]", "[^x]", "[^a-c]", "[xz_]"])
_REPEATED = st.one_of(
    _LETTER.map(lambda c: f"({c}+)+"), _CLASS.map(lambda c: f"({c}+)+"),
    _LETTER.map(lambda c: f"({c}+{c}+)+"), st.tuples(_LETTER, _LETTER).map(lambda t: "({0}|{0}{1}|{1})+".format(*t)),
    st.tuples(_CLASS, _LETTER).map(lambda t: "({}+{}?)+".format(*t)), _LETTER.map(lambda c: f"({c}*)*"),
    st.tuples(_LETTER, _LETTER).map(lambda t: "({}{}*)+".format(*t)), _LETTER.map(lambda c: f"{c}+"))


@inputs(150)
@given(body=_REPEATED, before=st.sampled_from(["^", "", "^x?"]), after=st.sampled_from(["$", "q$", r"\.exe$"]),
       unit=st.text(alphabet="bcqxz7_-", min_size=1, max_size=2), end=st.sampled_from("!1ax. "))
@pytest.mark.clock
def test_a_pattern_that_was_accepted_comes_back_for_any_name(body, before, after, unit, end):
    """Refused, or quick on a name of its own letters: a search cannot be interrupted, and
    one that runs away holds the thread that picks the target's packets. The answer itself
    comes soon too: the window asks for it on a keystroke."""
    asked = time.perf_counter()
    try:
        matcher = parse_matcher(f"re:{before}{body}{after}", KIND_PROCESS)
    except ValueError:
        assert time.perf_counter() - asked < 5, body
        return
    name = (unit * 22)[:22] + end           # long enough to show it, short enough to end
    began = time.perf_counter()
    matcher.matches(1, name)
    assert time.perf_counter() - began < 0.5, (body, name)


# -- the doors -------------------------------------------------------------------- #
def only_a_sentence(read, *args):
    """``read(*args)``, or None when it refused - with a sentence, all of it filled in."""
    try:
        return read(*args)
    except ValueError as exc:
        assert str(exc).strip(), f"{read.__name__} refused without a word"
        return None


def the_form_takes_or_refuses(raw):
    only_a_sentence(settings_module.settings_from_raw, raw)


def a_config_object_is_settings_or_a_sentence(raw):
    read = only_a_sentence(settings_module.settings_from_object, raw)
    if read is not None and not settings_module.range_errors(read):
        only_a_sentence(settings_module.validate_settings, read, "en")


FORMS = st.dictionaries(KEYS, json_values | st.floats() | expression(name_term) | expression(ip_term)
                        | expression(port_term), max_size=4)
CONFIGS = st.dictionaries(KEYS | st.text(max_size=8), json_values, max_size=4)


@inputs(300)
@given(raw=FORMS)
def test_the_form_takes_any_value_or_says_why_not(raw):
    the_form_takes_or_refuses(raw)


@inputs(300)
@given(raw=CONFIGS)
def test_a_config_with_any_values_is_settings_or_a_sentence(raw):
    a_config_object_is_settings_or_a_sentence(raw)


def test_a_door_that_raises_something_else_is_noticed(monkeypatch):
    def careless(raw):
        return {key: float(value) for key, value in raw.items()}       # TypeError, OverflowError
    monkeypatch.setattr(settings_module, "settings_from_raw", careless)
    monkeypatch.setattr(settings_module, "settings_from_object", careless)
    finds(the_form_takes_or_refuses, raises=(TypeError, OverflowError), raw=FORMS)
    finds(a_config_object_is_settings_or_a_sentence, raises=(TypeError, OverflowError),
          raw=CONFIGS)


STEP = st.fixed_dictionaries({}, optional={
    "at": st.floats(0, 100) | json_values, "settings": some_settings | json_values,
    "action": st.sampled_from(["reset", "stop"]) | json_values,
    "duration": st.floats(0, 100) | json_values, "comment": json_values, "zz": json_values})
SCENARIOS = json_values | st.lists(STEP, max_size=4) | st.fixed_dictionaries(
    {"steps": st.lists(STEP, max_size=4)}, optional={"loop": json_values, "x": json_values})


def a_scenario_plays_or_is_refused(data, moment):
    read = only_a_sentence(scenario.parse_scenario, data)
    if read is None:
        return
    base = dict(DEFAULT_SETTINGS)
    for state in scenario.every_state(base, read):
        state = state if isinstance(state, dict) else state[-1]
        assert set(state) >= set(DEFAULT_SETTINGS), f"a step lost {set(DEFAULT_SETTINGS) - set(state)}"
    read.settings_at(moment, base)
    json.dumps(read.steps)


@inputs(250)
@given(data=SCENARIOS, moment=st.floats(0, 1e6))
def test_any_scenario_plays_to_any_moment_or_says_why_not(data, moment):
    a_scenario_plays_or_is_refused(data, moment)


def test_a_scenario_reader_that_trusts_its_file_is_noticed(monkeypatch):
    monkeypatch.setattr(scenario, "parse_scenario",
                        lambda data: sorted(data, key=lambda step: step["at"]))
    finds(a_scenario_plays_or_is_refused, raises=(TypeError, KeyError, AttributeError),
          data=SCENARIOS, moment=st.floats(0, 1e6))


@inputs(200)
@given(raw=st.dictionaries(st.sampled_from(["settings", "scenario", "x"]),
                           json_values | SCENARIOS, max_size=3))
def test_an_assistants_session_line_is_taken_or_refused(raw):
    with contextlib.suppress(ValueError, clicontrol.BadScenario):
        clicontrol.request(raw)


@inputs(300)
@given(text=st.text(alphabet="0123456789.:,-+eEinfa ", max_size=24) | schedule)
def test_every_speed_schedule_that_is_taken_can_be_run(text):
    for lasts, down, up in only_a_sentence(settings_module.parse_schedule, text) or ():
        assert 0 < lasts < float("inf") and 0 <= down < float("inf") and 0 <= up < float("inf")
