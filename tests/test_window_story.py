"""What a session is told as: its network, its changes and its bugs, on the screen and in the text for a bug tracker."""
import json
import platform
import re
import time
from types import SimpleNamespace

import pytest
import window_rig as rig
from fuzzing import inputs
from hypothesis import given
from hypothesis import strategies as st

from beantester import appinfo
from beantester.eventlog import MOST
from beantester.gui import session_repro
from beantester.i18n import T, set_language
from beantester.repro import session_command
from beantester.window.core import counters, files, report, story
from beantester.window.core.networks import shown_name
from beantester.window.core.times import face, moment
from beantester.window.words import closed, sentences

WEAK, SLOW = "presets.weak_wifi", "presets.3g"


@pytest.fixture
def program(tmp_path):
    with rig.running(tmp_path) as made:
        set_language("en")
        yield made


def play(program, network=WEAK, **typed):
    if network:
        program.choose_network(network)
    for key, value in typed.items():
        program.form.put(key, value)
    program.session.start()
    program.session.wait()
    assert program.session.running, program.session.fault
    program.tick()


def end(program):
    program.session.stop()
    program.session.wait()


def mark(program, note=None):
    program.desk.typed = note
    time.sleep(0.02)            # an event knows its time to a hundredth of a second
    program.events.mark()
    return program.story.bugs()[-1]


def lines(program):
    return report.for_bug(program).splitlines()


# -- the text for a bug tracker ------------------------------------------------------------------------------- #
def test_nothing_is_told_before_the_first_session(program):
    assert not report.there_is(program) and report.for_bug(program) == ""
    assert [said for _id, _name, said, _tip in program.story.simulated()] == ["-"]


def test_a_session_nobody_changed_says_its_network_value_by_value(program):
    play(program, target="game.exe", seed="7")
    mark(program, "the photo did not load")
    mark(program)
    end(program)
    said = lines(program)
    assert said[0] == f"{appinfo.APP_NAME} {appinfo.__version__}"
    for line in ("- Network: Weak WiFi", "- Latency: 80 ms", "- Loss: 2%", "- Affected traffic: Only game.exe"):
        assert said.count(line) == 1, line
    bugs = said[said.index(f"{T('win.story.bugs')}:") + 1:][:2]
    assert [re.sub(r"\d+:\d\d", "TIME", line) for line in bugs] == [
        "- TIME  Bug 1: the photo did not load", "- TIME  Bug 2, no note"]
    assert said[-1] == session_command(program.session.engine, session_repro.settings_of(program.app)) and "--seed 7" in said[-1]


def test_above_every_bug_stands_the_network_it_was_seen_in(program):
    """Also when the change came within the same hundredth of a second, which is as exact as an event is."""
    play(program, latency="33")
    mark(program, "before")
    time.sleep(0.02)            # two marks within a hundredth of a second are one press
    program.choose_network(SLOW)
    program.session.apply()
    program.desk.typed = "after"
    program.events.mark()
    end(program)
    said = lines(program)
    course = said[said.index(T("win.report.course")) + 1:said.index(T("win.report.repeat_bugs", bugs="Bug 1")) - 1]
    assert len(course) == 4
    for line, word in zip(course, ("Custom values: ", "Bug 1: before", "3G network: ", "Bug 2: after"), strict=True):
        assert word in line, course
    assert "- Changes during the session: 1" in said and not any(line.startswith("- Network") for line in said)


def commands(program):
    """{what it repeats: the command} of the text."""
    said = lines(program)
    return {line: said[at + 1] for at, line in enumerate(said) if line.startswith("To repeat")}


def test_a_command_brings_back_the_network_its_bug_was_seen_in(program):
    """The session ended with another one: with that the first bug would not come back."""
    play(program, seed="7")
    mark(program)
    program.choose_network(SLOW)
    program.session.apply()
    mark(program)
    program.choose_network(WEAK)
    program.session.apply()
    mark(program)
    found = commands(program)
    assert list(found) == ["To repeat the network (Bug 1, Bug 3):", "To repeat the network (Bug 2):"]
    first, second = found.values()
    assert "--latency 80 " in first and "--latency 90 " in second and "--seed 7" in first and "--seed 7" in second
    assert first == session_command(program.session.engine, session_repro.settings_of(program.app)), "as it ended"


def test_a_session_nobody_marked_a_bug_in_has_one_command(program):
    play(program)
    program.choose_network(SLOW)
    program.session.apply()
    assert list(commands(program)) == [T("win.report.repeat")] and "--latency 90 " in commands(program)[T("win.report.repeat")]


def ladder(folder):
    """A scenario file in ``folder``, long enough for a test."""
    path = folder / "bad_evening.json"
    path.write_text(json.dumps({"steps": [
        {"at": 0, "settings": {"latency": 70}}, {"at": 600, "settings": {"latency": 90}}]}), encoding="utf-8")
    return path


def test_a_scenario_is_in_every_command_and_its_folder_in_none(program, tmp_path):
    """The folder can hold the name of a person, and this text goes to other people. What the person applied by hand
    during it is a network of its own."""
    path = ladder(tmp_path)
    files.use_scenario(program, str(path))
    play(program, target="one.exe")
    mark(program)
    assert [line for line in commands(program).values() if "--scenario bad_evening.json" in line]
    assert str(tmp_path) not in report.for_bug(program) and tmp_path.name not in report.for_bug(program)
    mine = session_command(program.session.engine, session_repro.settings_of(program.app))
    assert tmp_path.name in mine, "the command a person copies for themselves runs as it is"
    program.form.put("target", "two.exe")
    program.session.apply()
    mark(program)
    first, second = commands(program).values()
    assert "one.exe" in first and "two.exe" in second and first.count("--scenario") == second.count("--scenario") == 1
    assert tmp_path.name not in report.for_bug(program), "nor in the commands of the bugs"


def test_the_same_settings_again_are_no_change(program):
    """Ctrl+Enter with nothing to apply, or the keys of a network that runs already."""
    play(program)
    for _press in range(2):
        time.sleep(0.02)
        program.session.apply()
    assert program.story.changes == 0 and T("win.report.course") not in lines(program)
    again = [program.events.said(event) for event in program.events.look() if event[2] == "CHANGE"]
    assert len(again) == 2 and all(words.startswith("Weak WiFi: ") for words in again), "the list knows what they were"
    program.choose_network(SLOW)
    program.session.apply()
    assert program.story.changes == 1


def test_what_was_applied_after_the_end_is_in_no_story(program, monkeypatch):
    """The window still says "running" until it hears that the engine has ended the session."""
    play(program)
    monkeypatch.setattr(program.session.engine, "is_running", lambda: False)
    program.choose_network(SLOW)
    program.session.apply()
    assert program.story.changes == 0 and "3G network" not in report.for_bug(program)


def test_a_bug_outlives_the_list_of_events(program):
    """A scenario that repeats fills the list in an hour, and then the oldest events go."""
    play(program)
    first = mark(program, "seen early")
    for step in range(MOST):
        program.session.engine.log_event("SCENARIO", str(step))
    assert first not in program.session.engine.events.snapshot(), "nothing is checked below"
    assert "Bug 1: seen early" in report.for_bug(program) and program.story.marked(5)[0][0][2] == "seen early"
    program.desk.typed = "seen early,\ntwice"
    program.events.write(program.story.bugs()[0])
    assert "Bug 1: seen early, twice" in report.for_bug(program) and program.desk.faults == []


def test_a_note_for_a_bug_of_the_last_session_is_refused_in_words(program):
    """Its row or its menu can still be there when the keys start another session."""
    play(program)
    old = mark(program)
    end(program)
    time.sleep(0.02)
    play(program)
    before = len(program.desk.asked)
    program.events.write(old)
    assert len(program.desk.asked) == before and program.desk.faults[-1][0] == T("win.note.lost_title")


@inputs(60)
@given(st.lists(st.tuples(st.floats(0, 1e5), st.sampled_from("abc")), max_size=400))
def test_the_number_of_changes_is_how_often_the_network_became_another_one(steps):
    made, _events = told({"name": "a"})
    names = ["a"]
    for at, name in steps:
        made.change(at, {"name": name})
        names.append(name)
        assert made.begun_at(at).settings == {"name": name}
    assert made.changes == sum(one != two for one, two in zip(names, names[1:], strict=False))
    assert len(made.stages) <= story.MOST + 1 and len(made._begun) <= story.MOST


@pytest.mark.parametrize("stats, said", [
    ({"drop_overflow": 1200, "drop_send": 3}, "- Lost by this program: Queue overflow 1,200, Send failed 3"),
    ({"drop_shutdown": 90, "drop_loss": 4}, None), ({}, None)])
def test_who_reads_the_report_learns_that_the_program_lost_packets_too(program, stats, said):
    play(program)
    program.samples.stats = {"seen": 5000, "drop_rate": 900, **stats}
    found = [line for line in lines(program) if line.startswith("- Lost by this program")]
    assert found == ([said] if said else []), "what still waited at Stop is no fault"
    assert counters.limit_explains(program.samples.stats) == (said is None), "nothing is normal about that"


@inputs(200)
@given(st.integers(0, 10**8))
def test_a_clock_says_the_second_the_list_says(hundredths):
    """A bug at 11.97 is "12.0" in the list of events. "0:11" beside it would be another one."""
    at = hundredths / 100
    assert moment(at) == face(float(f"{at:.1f}"))


def test_the_moment_of_a_bug_is_the_same_wherever_it_is_said(program):
    play(program)
    event = (11.97, "2026-12-30 12:00:00", "BUG", "it broke")
    program.story.bugs = lambda: [event]
    program.story.mark(event)
    abouts = []
    program.desk.note = lambda _title, about, _now, _longest: abouts.append(about)
    program.events.write(event)
    assert "0:12" in program.story.marked(1)[0][0][1] and "- 0:12  Bug 1: it broke" in lines(program)
    assert "0:12 after the start" in abouts[0]


@pytest.mark.parametrize("changed, once", [({"loss": "9"}, True), ({"target": "other.exe"}, False)])
def test_whose_traffic_it_was_is_said_once_unless_it_changed(program, changed, once):
    play(program, target="game.exe")
    for key, value in changed.items():
        program.form.put(key, value)
    program.session.apply()
    said = lines(program)
    assert ("- Affected traffic: Only game.exe" in said) == once
    assert sum("Only game.exe" in line for line in said) == 1
    assert any("Only other.exe" in line for line in said) != once


def test_a_session_that_only_watches_says_so(program):
    play(program, network=None)
    assert f"- Network: {T('win.story.watched')}" in lines(program)


def test_the_text_does_not_say_whose_computer_it_is(program):
    """It goes to other people. "Copy all" has the name and the addresses, and says so."""
    mine = program.host.name, program.host.ipv4, program.host.ipv6 = "PRIVATE-PC", "192.168.7.7", "fe80::7:7"
    play(program)
    mark(program, "the photo did not load")
    assert all(one in counters.as_text(program) for one in mine), "nothing is checked below"
    assert not any(one in report.for_bug(program) for one in (*mine, platform.node()))


def test_a_copy_goes_to_the_clipboard_and_is_said(program):
    play(program)
    report.copy(program)
    assert program.desk.clipboard == report.for_bug(program) and program.desk.told[-1][1]


def test_a_new_session_begins_a_new_story(program):
    play(program)
    mark(program, "of the first")
    end(program)
    assert "of the first" in report.for_bug(program), "it stays until the next start"
    play(program, network=SLOW)
    text = report.for_bug(program)
    assert "of the first" not in text and shown_name(SLOW) in text and program.story.bugs() == []
    mark(program)
    assert program.story.bug(program.story.bugs()[0]).startswith("Bug 1")


def test_a_start_that_failed_leaves_the_story_of_the_last_session(program):
    play(program)
    end(program)
    before = report.for_bug(program)

    def broken():
        raise OSError("no driver")
    program.session.open_divert = broken
    program.session.start()
    program.session.wait()
    assert program.session.fault and program.session.ended_after() == ""
    assert program.story.told and before.splitlines()[2] in report.for_bug(program)


def test_a_scenario_is_called_by_the_name_of_its_file(program):
    program.story.begin(program.form.settings(), "bad_evening.json")
    assert program.story.network(program.story.stages[0]) == "bad_evening.json"


# -- the list of the events --------------------------------------------------------------------------------------- #
def test_the_list_says_which_network_worked(program):
    play(program)
    mark(program, "the photo did not load")
    program.choose_network(SLOW)
    program.session.apply()
    mark(program)
    said = [program.events.said(event) for event in program.events.look() if event[2] in ("START", "BUG", "CHANGE")]
    start, first, change, second = said
    assert start.startswith("Weak WiFi: Speed limit") and first == "Bug 1: the photo did not load · Weak WiFi"
    assert change.startswith("3G network: ") and second == "Bug 2, no note · 3G network"
    program.events.query = "bug 1 weak"
    assert len(program.events.look()) == 1, "a search finds what the list says"


def test_a_bug_nobody_told_the_story_of_keeps_its_own_words(program):
    """Events come from more places than the window: a line without a number is better than a fault."""
    play(program)
    event = program.session.engine.log_event("BUG", "events.bug_marker")
    assert program.events.said(event) == T("events.bug_marker") and event not in program.story.bugs()


def test_a_note_that_is_not_written_loses_no_bug(program):
    play(program)
    bug = mark(program, None)
    assert program.story.bug(bug) == "Bug 1, no note"
    program.desk.typed = "later"
    program.events.write(bug)
    assert program.story.bug(program.story.bugs()[0]) == "Bug 1: later"
    assert program.desk.asked[-1].startswith("Bug 1. ")


# -- what is remembered ------------------------------------------------------------------------------------------- #
def told(settings=None):
    """A story without a program around it. ``events`` = what the engine wrote down."""
    events = []
    form = SimpleNamespace(network_of=lambda values: values.get("name", ""), anything_set=lambda _values: True)
    engine = SimpleNamespace(events=SimpleNamespace(snapshot=lambda: list(events)))
    made = story.Story(SimpleNamespace(form=form, session=SimpleNamespace(engine=engine)))
    made.begin(settings or {"name": "first"})
    return made, events


@inputs(150)
@given(steps=st.lists(st.sampled_from(("change", "bug")), max_size=60), most=st.integers(2, 8))
def test_no_bug_loses_its_network_however_long_the_session(steps, most):
    made, events = told()
    now, was, story_most = {"name": "first"}, {}, story.MOST
    story.MOST = most
    try:
        for at, step in enumerate(steps, 1):
            if step == "change":
                now = {"name": f"network {at}"}
                made.change(at / 100, now)
            else:
                events.append((at / 100, "2026-12-30 12:00:00", "BUG", "events.bug_marker"))
                made.mark(events[-1])
                was[at / 100] = now["name"]
    finally:
        story.MOST = story_most
    assert [made.about(event).number for event in made.bugs()] == list(range(1, len(was) + 1))
    assert {event[0]: made.about(event).stage.network for event in made.bugs()} == was
    assert made.stages[0].network == "first" and made.stages[-1].network == now["name"]
    assert made.changes == steps.count("change")
    assert [one.at for one in made.stages] == sorted(one.at for one in made.stages)
    assert all(made.about(event).stage in made.stages for event in made.bugs()), "it could not be drawn in the report"
    assert len(made.stages) <= max(most, 2 + len(set(was.values())))


def test_a_value_changed_later_does_not_change_the_story():
    """The settings are the session's own object, and a later change writes into it."""
    settings = {"name": "first"}
    made, _events = told(settings)
    settings["name"] = "changed"
    assert made.stages[0].settings == {"name": "first"}


# -- after a session ------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("network, normal", [(WEAK, True), (None, False)])
def test_after_a_session_the_program_says_that_the_network_is_normal_again(program, network, normal):
    session = program.session
    assert session.ended_after() == session.normal_again() == "", "nothing has ended yet"
    play(program, network=network)
    assert session.ended_after() == "", "it runs"
    end(program)
    assert session.ended_after().startswith("Session ended after ")
    assert bool(session.normal_again()) == normal, "a session that only watched changed nothing"
    program.settle()
    assert any(session.ended_after() in words for _time, words in program.log.lines), "the log says it as well"
    play(program)
    assert session.ended_after() == session.normal_again() == ""


def test_after_a_session_the_bar_says_how_many_bugs_wait_for_a_report(program):
    play(program)
    mark(program)
    mark(program)
    end(program)
    assert program.session.ended_after().endswith(" · bugs marked: 2")


@pytest.mark.parametrize("language, end", [
    ("en", "."), ("pl", "."), ("ko", "."), *((code, "\N{IDEOGRAPHIC FULL STOP}") for code in ("ja", "zh", "zh-Hant"))])
def test_the_words_of_a_heading_end_as_a_sentence_of_their_language(language, end):
    assert closed("It is over", language) == "It is over" + end


@inputs(100)
@given(parts=st.lists(st.sampled_from(("", "One.", "\N{HIRAGANA LETTER A}\N{IDEOGRAPHIC FULL STOP}", "Two.")), max_size=5))
def test_sentences_stand_after_one_another(parts):
    said = sentences(*parts)
    assert said.replace(" ", "") == "".join(parts).replace(" ", "")
    assert "  " not in said and said == said.strip() and "\N{IDEOGRAPHIC FULL STOP} " not in said
