"""A length of time as a person writes one: 30m, 1h 30m, 1:30:00, or plain seconds.

One reader (``validators.seconds_from``) serves the form, a settings file, a scenario and ``--duration``,
and one writer (``utils.length_text``) says it back in the window.
"""
import json
import string

import pytest
from fuzzing import finds, inputs, json_values
from hypothesis import given
from hypothesis import strategies as st

from beantester import cliargs, validators
from beantester import settings as settings_module
from beantester.cliargs import build_arg_parser, config_from_args
from beantester.fields import FIELD_DEFS, FIELDS, NUMBER
from beantester.i18n import translate
from beantester.utils import clock_duration, length_text
from beantester.validators import seconds_from

DURATION = FIELDS["duration"]
READS = {
    "0": 0, "90": 90, "1.5": 1.5, "2,5": 2.5, " 45 ": 45, "1e3": 1000,
    "45s": 45, "45 sec": 45, "30m": 1800, "30 min": 1800, "30 MIN": 1800, "30 minutes": 1800, "0.5m": 30, "0,5 m": 30,
    "1h": 3600, "1 hour": 3600, "2 hrs": 7200, "1.5h": 5400, "1h30m": 5400, "1h 30m": 5400, "1 h 30 min 15 s": 5415,
    "1h15s": 3615, "90m": 5400, "0h": 0,
    "1:30": 90, "0:05": 5, "90:00": 5400, "1:30:00": 5400, "10:00:00": 36000, "0:00": 0,
}
REFUSED = ("", "  ", "abc", "m", "h m s", "30x", "30m 1h", "1h 1h", "1:5", "1:60", "1:60:00", "1:00:60", ":30", "1:", "1::00",
           "1:2:3:4", "1h:30", "-30m", "- 5 s", "+1:30", "1h 30", "30 m s", "nan", "inf", "٣٠m", "9" * 60 + "h",
           "1" + " " * 60 + "h", None, [], {}, True,
           "1e999s", "1e400 m", "1e308h", "1h 1e999s")      # too long for a number: 0 would mean "no limit"


@pytest.mark.parametrize("text", READS)
def test_what_a_person_types_is_read_as_they_meant_it(text):
    assert seconds_from(text) == READS[text]


@pytest.mark.parametrize("text", REFUSED, ids=repr)
def test_what_is_not_a_length_of_time_is_none(text):
    assert seconds_from(text) is None


def test_the_window_writes_what_it_reads():
    assert [length_text(n) for n in (0, 45, 300, 5400, 5415, 86400, 0.5)] == [
        "0 s", "45 s", "5 min", "1 h 30 min", "1 h 30 min 15 s", "24 h", "0.5 s"]


# -- every door ------------------------------------------------------------------------------------------- #
def test_a_limit_too_long_for_a_number_is_refused_and_never_means_no_limit(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"duration": "1e999s"}), encoding="utf-8")
    with pytest.raises(ValueError):
        settings_module.load_config_file(str(path))
    with pytest.raises(SystemExit):
        build_arg_parser().parse_args(["--simulate", "--duration", "1e999s"])


@pytest.mark.parametrize("text, seconds", [("30m", 1800.0), ("1:30:00", 5400.0), ("90", 90.0)])
def test_every_door_takes_it_and_keeps_seconds(tmp_path, text, seconds):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"duration": text}), encoding="utf-8")
    typed = config_from_args(build_arg_parser().parse_args(["--simulate", "--duration", text]))
    assert typed["duration"] == typed["settings"]["duration"] == seconds
    assert settings_module.load_config_file(str(path))["duration"] == seconds
    assert settings_module.settings_from_raw({"duration": text})["duration"] == seconds


def test_only_a_length_of_time_takes_units():
    lengths = {field.key for field in FIELD_DEFS if field.length}
    assert lengths == {"duration"} and DURATION.kind == NUMBER
    with pytest.raises(ValueError, match="number"):
        settings_module.settings_from_raw({"latency": "30m"}, "en")


@pytest.mark.parametrize("value, words", [
    ("30x", "for example 30m"), ("25h", "between 0 s and 24 h"), (-5, "between 0 s and 24 h")])
def test_a_wrong_one_says_what_would_be_right(value, words):
    with pytest.raises(ValueError, match=words):
        settings_module.settings_from_raw({"duration": value}, "en")


def test_a_settings_file_with_a_wrong_one_says_what_would_be_right(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"duration": "half an hour"}', encoding="utf-8")
    with pytest.raises(ValueError, match="duration") as said:
        settings_module.load_config_file(str(path))
    assert translate("fields.expects_length", None, min="0 s", max="24 h") in str(said.value)


def test_the_command_line_names_a_wrong_one(capsys):
    with pytest.raises(SystemExit) as ended:
        build_arg_parser().parse_args(["--duration", "30x"])
    assert ended.value.code == 2 and "not a length of time: '30x'" in capsys.readouterr().err


# -- any input at all ----------------------------------------------------------------------------------------- #
def reads_back(seconds):
    assert seconds_from(length_text(seconds)) == seconds


@pytest.mark.hypothesis
@inputs(300)
@given(seconds=st.integers(0, 10 ** 7) | st.floats(0, 86400))
def test_any_length_reads_back_as_itself(seconds):
    reads_back(seconds)


def test_a_writer_that_rounds_is_noticed(monkeypatch):
    monkeypatch.setitem(globals(), "length_text", lambda seconds: f"{int(seconds)} s")
    finds(reads_back, seconds=st.floats(0, 86400))


@pytest.mark.hypothesis
@inputs(200)
@given(seconds=st.integers(0, 10 ** 6))
def test_the_clock_of_a_session_can_be_typed_in(seconds):
    assert seconds_from(clock_duration(seconds)) == seconds


amount = st.none() | st.integers(0, 999)


@pytest.mark.hypothesis
@inputs(200)
@given(parts=st.tuples(amount, amount, amount).filter(any), gap=st.sampled_from(["", " ", "  "]), loud=st.booleans())
def test_units_add_up_in_any_spelling(parts, gap, loud):
    text = gap.join(f"{n}{gap}{unit}" for n, unit in zip(parts, ("h", "min", "s"), strict=True) if n is not None)
    text = text.upper() if loud else text
    if len(text) <= validators._LONGEST_LENGTH:
        assert seconds_from(text) == sum((n or 0) * size for n, size in zip(parts, (3600, 60, 1), strict=True))


@pytest.mark.hypothesis
@inputs(400)
@given(value=json_values | st.text(alphabet="0123456789:.,hmsinec -+" + string.whitespace, max_size=14))
def test_anything_is_seconds_or_a_sentence_and_the_doors_agree(value):
    """The form, a file and the command line. None of them raises anything but its own refusal."""
    try:
        read = settings_module.coerce_field(DURATION, value)
    except ValueError as said:
        read = None
        assert len(str(said)) > 20
    assert read == seconds_from(value)
    if isinstance(value, str) and read is not None:
        assert cliargs._run_time(value) == read
