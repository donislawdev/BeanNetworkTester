"""What the new window keeps so that a person does not do it twice: values a network replaced, what the
running session has and the form does not, the programs of the last sessions, favourite networks, a warning
that was read. All of it behind the window: no toolkit, no screen, no driver.
"""
import json
import threading

import pytest
import window_rig as rig

from beantester import tones
from beantester.gui import assistant_link
from beantester.i18n import T, set_language
from beantester.presets import PRESETS
from beantester.scenario import parse_scenario
from beantester.settings import DEFAULT_SETTINGS, apply_settings
from beantester.targeting import ProcessTargeting
from beantester.window.core import counters, keys, last_programs, networks, questions, session, state, summary
from beantester.window.core.events import event_key, note_of


@pytest.fixture
def program(tmp_path):
    set_language("en")
    with rig.running(tmp_path) as made:
        yield made


def play(program, **typed):
    for key, raw in typed.items():
        program.form.put(key, raw)
    program.session.start()
    program.session.wait()
    assert program.session.running, program.session.fault


def end(program):
    program.session.stop()
    program.session.wait()


# -- own values a network replaced -------------------------------------------------------------------------- #
def test_values_a_network_replaced_come_back_also_after_a_second_network(program):
    form = program.form
    form.put("latency", "33")
    form.put("target", "a.exe")
    mine = dict(form.values)
    for name in ("presets.cafe", "presets.lte", "presets.lte"):
        program.choose_network(name)
        assert form.lost is not None and form.profile == name
    form.put("dst_port", "443")                             # not a part of a network
    form.give_back()
    assert form.values == {**mine, "dst_port": "443"}
    assert form.lost is None and form.profile == ""


def test_nothing_is_offered_back_when_nothing_was_lost(program):
    form = program.form
    program.choose_network("presets.cafe")
    program.choose_network("presets.lte")
    assert form.lost is None, "a ready network is one press away"
    form.put("latency", "33")
    program.networks.save("Mine", form.values)
    program.choose_network("Mine")
    program.choose_network("presets.cafe")
    assert form.lost is None, "a saved network is one press away"


@pytest.mark.parametrize("change", [
    lambda form: form.put("loss", "7"), lambda form: form.clear(), lambda form: form.let_go(),
    lambda form: form.replace({**DEFAULT_SETTINGS, "loss": 9})], ids=["typed", "cleared", "sent away", "a file"])
def test_the_offer_ends_with_the_next_values(program, change):
    program.form.put("latency", "33")
    program.choose_network("presets.cafe")
    change(program.form)
    assert program.form.lost is None


# -- what the session has -> what it will have --------------------------------------------------------------- #
def facts(program):
    return {fact.name: fact for fact in summary.facts(program)}


def test_a_change_that_waits_says_both_values(program):
    play(program, latency="30", loss="3", target="chrome.exe")
    assert not any(fact.waits or fact.was for fact in summary.facts(program))
    program.form.put("latency", "120")
    program.form.put("loss", "0")
    program.form.put("target", "")
    program.form.put("block_port", "53")
    found = facts(program)
    late, lost, who = found["Latency"], found["Loss"], found["Programs"]
    assert (late.was, late.value, late.waits, late.on) == ("30 ms", "120 ms", True, True)
    assert (lost.was, lost.value, lost.waits, lost.on) == ("3%", "0%", True, False), "it left the form, not the session"
    assert (who.was, who.value, who.on) == ("chrome.exe", T("win.sum.all_programs"), False)
    assert [(fact.was, fact.on) for fact in found.values() if fact.value == "53"] == [(T("win.sum.none"), True)]
    assert sum(summary.counts(summary.facts(program))) == 2, "the dots count what is set"
    program.session.apply()
    assert set(facts(program)) == {"Latency", next(name for name in found if found[name].value == "53")}


def test_a_setting_the_session_has_can_be_brought_back_with_its_switch(program):
    form = program.form
    form.put_all({"asym": True})
    play(program, latency="30", latency_up="90")
    form.put_all({"asym": False})
    fact = facts(program)["Latency"]
    assert (fact.was, fact.value) == ("↓ 30  ↑ 90 ms", "30 ms")
    form.put("latency", "0")
    fact = facts(program)["Latency"]
    assert not fact.on
    form.bring_back(fact.keys)
    assert form.values["asym"] and form.values["latency_up"] == 90 and not form.pending()


def test_what_a_switch_wakes_keeps_doing_what_it_does_now(program):
    """The loss of upload slept with an old number of its own. It must not come back with the delay."""
    form = program.form
    form.put_all({"asym": True, "loss_up": 1})
    play(program, latency="30", latency_up="90", loss="5")
    form.put_all({"asym": False})
    form.put("loss", "7")                                       # for both ways now
    form.bring_back(facts(program)["Latency"].keys)
    assert (form.values["latency_up"], form.values["loss"], form.values["loss_up"]) == (90, 7, 7)


def on_the_bar(program, begins):
    return summary.not_applied(program, begins) if program.form.pending() else summary.in_words(
        program, program.form.applied or program.form.values, begins)


def test_the_network_of_the_session_keeps_its_name_while_changes_wait(program):
    """"Not applied yet: Latency" alone left out what the session goes on with."""
    form = program.form
    program.choose_network("presets.cafe")
    assert form.playing() == "", "nothing runs yet"
    play(program)
    cafe, waits = networks.shown_name("presets.cafe"), T("win.bar.pending", names="")
    assert form.playing() == "presets.cafe" and cafe in on_the_bar(program, summary.NOW)
    program.choose_network("presets.lte")
    assert (form.profile, form.playing()) == ("presets.lte", "presets.cafe")
    said = on_the_bar(program, summary.NOW)
    assert cafe in said and waits in said and networks.shown_name("presets.lte") not in said
    assert on_the_bar(program, summary.NOT_YET).startswith(waits), "it imitates nothing for anybody yet"
    form.put("latency", "7")
    assert (form.profile, form.playing()) == ("", "presets.cafe")
    program.session.apply()
    assert form.playing() == "" and T("win.bar.own", n=len(facts(program))) in on_the_bar(program, summary.NOW)
    form.put("loss", "9")
    assert on_the_bar(program, summary.NOW).startswith(waits), "values without a name have none"
    end(program)
    assert form.playing() == ""


def test_a_session_that_only_watches_is_not_said_to_imitate(program):
    play(program)
    program.form.put("latency", "7")
    assert on_the_bar(program, summary.NOW).startswith(T("win.bar.pending", names=""))


@pytest.mark.parametrize("typed, does", [
    ({}, False), ({"target": "chrome.exe", "duration": "60", "dst_port": "443"}, False), ({"latency": "5"}, True),
    ({"block_port": "53"}, True), ({"down": "100"}, True)], ids=str)
def test_start_does_something_only_when_the_traffic_would_change(program, typed, does):
    for key, raw in typed.items():
        program.form.put(key, raw)
    assert summary.would_change(program) is does
    said = summary.in_words(program, program.form.values, summary.BEFORE)
    assert (said == T("win.bar.would_watch")) is not does
    program.scenario.use(object(), "steps.json")
    assert summary.would_change(program), "its steps do"


def test_every_setting_says_something_when_it_is_empty(program):
    """"12 -> " would be a riddle."""
    for _tab, item in questions.items_by_tab():
        said = questions.chosen(item, DEFAULT_SETTINGS) if item in questions.ONE_OF else summary._said(
            summary.FIELDS[item], DEFAULT_SETTINGS[item])
        assert said.strip(), item


# -- a warning that was read ----------------------------------------------------------------------------------- #
def shown(program):
    program.warnings.look()
    return [name for name, _kind, _words in program.warnings.now]


def test_it_reaches_everything_stays_away_until_the_session_ends(program):
    play(program, latency="30")
    assert "reach" in shown(program)
    program.warnings.close("reach")
    program.form.put("latency", "60")
    program.session.apply()
    assert "reach" not in shown(program)
    end(program)
    assert "reach" not in shown(program)            # the window looks whenever a session starts or ends
    play(program)
    assert "reach" in shown(program), "another session, another decision"


def test_it_comes_back_after_the_session_was_narrow_for_a_while(program):
    play(program, latency="30")
    program.warnings.close("reach")
    for target, wanted in (("a.exe", False), ("", True)):
        program.form.put("target", target)
        program.session.apply()
        assert ("reach" in shown(program)) is wanted


# -- the programs of the last sessions --------------------------------------------------------------------------- #
def test_the_programs_of_the_last_sessions(tmp_path):
    with rig.running(tmp_path) as program:
        for target in ("chrome.exe", "1234", "msedge.exe, slack.exe", "", "1000-2000", ">4, 77", "CHROME.exe"):
            play(program, target=target)
            end(program)
        assert program.last_programs.targets == ["CHROME.exe", "msedge.exe, slack.exe"], "no number of a process, no twins"
        play(program)
        program.form.put("target", "zoom.exe")
        program.session.apply()
    with rig.running(tmp_path) as program:
        assert program.last_programs.targets[0] == "zoom.exe"
        for at in range(9):
            program.last_programs.note(f"p{at}.exe")
        assert program.last_programs.targets == [f"p{at}.exe" for at in (8, 7, 6, 5, 4)]
        told = []
        program.last_programs.changed.connect(lambda: told.append(1))
        program.last_programs.note("p8.exe")
        assert not told, "nothing new, nothing is drawn"
        program.last_programs.forget()
        assert told == [1]
    with rig.running(tmp_path) as program:
        assert program.last_programs.targets == []


def test_a_view_that_breaks_on_the_news_leaves_a_session_that_can_be_stopped(program):
    """The driver holds the network by then: the way back must work whatever breaks on the screen."""
    def breaks():
        raise RuntimeError("a card")
    program.last_programs.changed.connect(breaks)
    program.form.put("target", "chrome.exe")
    program.session.start()
    with pytest.raises(RuntimeError):
        program.session.wait()
    assert program.session.running
    end(program)
    assert program.session.state == session.STOPPED and not program.session.engine.is_running()


def test_what_an_assistant_tests_is_not_remembered(program, monkeypatch):
    monkeypatch.setattr(assistant_link, "test_running", lambda _app: True)
    play(program, target="chrome.exe")
    assert program.last_programs.targets == []


# -- favourites, open cards ------------------------------------------------------------------------------------- #
def test_favourites_keep_their_order_their_new_name_and_the_next_start(tmp_path):
    with rig.running(tmp_path) as program:
        nets = program.networks
        nets.save("Office", program.form.values)
        for name in ("presets.lte", "Office", "presets.good_wifi"):
            nets.star(name, True)
        nets.star("Office", True)                           # twice is once
        assert nets.favourites() == ["Office", "presets.good_wifi", "presets.lte"]
        nets.rename("Office", "Home")
        nets.star("presets.lte", False)
        program.open_cards.put("link_more", True)
        with open(program.ui.path, encoding="utf-8") as file:
            kept = json.load(file)
        assert (kept[networks.FAVOURITES], kept[state.OPEN_CARDS]) == (["presets.good_wifi", "Home"], ["link_more"]), \
            "at once, not when the program closes: it may never get to that"
    with rig.running(tmp_path) as program:
        nets = program.networks
        assert nets.favourites() == ["Home", "presets.good_wifi"] and program.open_cards.has("link_more")
        nets.delete("Home")
        nets.save("Home", program.form.values)
        assert nets.favourites() == ["presets.good_wifi"], "another network of an old name is another network"
        program.forget_layout()
        assert not program.open_cards.has("link_more") and nets.favourites() == ["presets.good_wifi"]


def test_the_few_networks_on_the_page(program):
    nets = program.networks
    assert nets.quick("") == list(networks.QUICK) and set(networks.QUICK) < set(PRESETS)
    assert list(networks.QUICK) == [name for name in PRESETS if name in networks.QUICK], "from the best to the worst"
    assert nets.quick("presets.modem56k") == [*networks.QUICK[:-1], "presets.modem56k"], "the chosen one is always there"
    nets.save("Office", program.form.values)
    assert nets.quick("")[:2] == ["presets.perfect", "Office"] and len(nets.quick("")) == len(networks.QUICK)
    nets.star("presets.satellite", True)
    assert nets.quick("")[:3] == ["presets.perfect", "presets.satellite", "Office"]
    for name in PRESETS:
        nets.star(name, True)
    assert set(nets.quick("Office")) == {*PRESETS, "Office"}, "who marks all of them wants all of them"
    assert nets.quick("a network that is gone") == nets.quick("")


def test_a_mark_moves_nothing_and_a_search_finds_by_every_word(program):
    told = []
    program.networks.changed.connect(lambda: told.append(1))
    program.networks.star("presets.cafe", True)
    assert told == [], "a list put in another order at once would jump under the pointer"
    program.networks.save("Office wifi", program.form.values)
    assert program.networks.found(["wifi", "office"]) == ["Office wifi"] and told == [1]
    assert program.networks.found(["wifi"])[0] == "Office wifi" and program.networks.found(["no such"]) == []
    assert len(program.networks.found([])) <= networks.MOST_FOUND


ODD = [None, 7, "", {"a": 1}, ["x"], "no such network", "x" * 10_000, "presets.cafe", "presets.cafe", "a.exe\nb"]


def test_lists_edited_by_hand_are_read_as_far_as_they_make_sense(tmp_path):
    data = json.dumps({networks.FAVOURITES: ODD, state.OPEN_CARDS: ODD, last_programs.KEY: ODD}).encode()
    with rig.running(tmp_path, ui=data) as program:
        assert program.networks.favourites() == ["presets.cafe"]
        assert program.last_programs.targets == ["no such network", "presets.cafe", "presets.cafe", "a.exe\nb"]
        program.last_programs.note("b.exe")
        program.networks.star("presets.cafe", False)
        program.open_cards.put("call", True)
        assert program.networks.favourites() == [] and program.open_cards.has("call")


@pytest.mark.parametrize("change", [
    lambda program: program.networks.star("presets.cafe", True), lambda program: program.open_cards.put("call", True),
    lambda program: program.tools.shelf.star("ping", True),
    lambda program: program.last_programs.note("a.exe")], ids=["favourite", "open card", "favourite tool", "last program"])
def test_what_could_not_be_saved_is_said_and_kept_until_the_end(program, monkeypatch, change):
    monkeypatch.setattr(program.ui, "persist", lambda: "the disk is full")
    change(program)
    program.settle()
    assert program.log.tail(1)[0].endswith(f"{T('dialogs.not_saved')}: the disk is full")
    assert [bool(program.networks.favourites()), program.open_cards.has("call"),
            bool(program.tools.favourites()), bool(program.last_programs.targets)].count(True) == 1, (
        "it holds while the program is open")


def test_every_ready_network_can_be_a_favourite(program):
    for name in PRESETS:
        program.networks.star(name, True)
    assert program.networks.favourites() == list(PRESETS)


# -- how many connections it touches --------------------------------------------------------------------------- #
class Silence:
    """The driver of a computer on which nothing happens: the test makes every connection itself."""

    def __init__(self):
        self.over = threading.Event()

    def open(self):
        """Nothing to open."""

    def recv(self, *_args):
        self.over.wait()
        raise OSError("closed")

    def send(self, *_args, **_named):
        """Nothing came, so nothing is sent on."""

    def close(self):
        self.over.set()


@pytest.fixture
def alone(tmp_path):
    set_language("en")
    with rig.running(tmp_path) as made:
        made.session.open_divert = Silence
        yield made


def flow(program, port, scoped=True):
    program.session.engine._conns_log.log((port, "1.1.1.1", 443), "1.1.1.1", 443, port, True, 100, 1.0, "TCP",
                                          scoped=scoped)


def tick(program):
    program.samples.take()
    program.warnings.look()


def affected(program):
    return next(said for name, _title, said, _tip in counters.session_facts(program) if name == "affected")


def test_the_affected_connections_are_counted_only_when_something_is_changed(alone):
    program = alone
    play(program)
    flow(program, 1)
    tick(program)
    assert affected(program) == "-", "a session that only watches affects nothing"
    program.form.put("loss", "3")
    tick(program)
    assert affected(program) == "-", "it waits for Apply"
    program.session.apply()
    for _packet in range(3):
        flow(program, 2)
    flow(program, 3, scoped=False)
    tick(program)
    assert affected(program) == "1", "the first one was only watched"
    program.form.put("loss", "0")
    program.session.apply()
    flow(program, 4)
    tick(program)
    assert affected(program) == "1", "it did change that one, and nothing since"
    end(program)
    assert affected(program) == "1", "and it says so after the end"
    program.form.put("loss", "3")
    play(program)
    tick(program)
    assert affected(program) == "0"


def test_what_was_only_watched_is_not_said_to_be_affected(alone):
    """Every connection is in scope while nothing is chosen, and none of them is changed."""
    program = alone
    play(program)
    for port in range(300):
        flow(program, port)
    program.form.put("loss", "10")
    program.session.apply()
    flow(program, 1)
    tick(program)
    assert affected(program) == "1"


def test_the_last_number_is_the_one_of_the_end(alone):
    """Between the last tick and the end there may be a second, and a session can end before its first one."""
    program = alone
    play(program, loss="3")
    flow(program, 1)
    end(program)
    assert affected(program) == "1"
    program.form.put("loss", "0")
    play(program)
    flow(program, 1)
    end(program)
    assert affected(program) == "-"


def test_a_reset_is_counted_also_when_the_session_only_watches(alone):
    program = alone
    play(program)
    flow(program, 1)
    program.session.reset_now()
    program.session.engine._conns_log.log((1, "1.1.1.1", 443), "1.1.1.1", 443, 1, True, 100, 1.0, "TCP", dropped=True,
                                          scoped=True)
    flow(program, 2)
    tick(program)
    assert affected(program) == "1", "the one it cut, not the one that went on"


def test_a_scenario_affects_connections_only_from_the_step_that_changes_something(alone):
    program = alone
    program.scenario.use(parse_scenario([{"at": 0, "settings": {"loss": 0}}, {"at": 0.4, "settings": {"loss": 50}},
                                         {"at": 60, "settings": {}}]), "steps.json")
    play(program)
    assert program.session.engine.core.loss == 0, "the test came too late to say anything"
    flow(program, 1)
    tick(program)
    assert affected(program) == "0"
    rig.until(lambda: program.session.engine.core.loss, program.tick)
    flow(program, 2)
    tick(program)
    assert affected(program) == "1"


def test_a_scenario_of_the_session_before_is_not_named_again(alone):
    program = alone
    play(program, loss="3")
    program.scenario.playing = "Train ride"         # as when it was started with one
    end(program)
    assert program.scenario.playing == ""


def test_chosen_traffic_that_does_not_come_is_said_after_a_while(alone, monkeypatch):
    program = alone
    now = [1000.0]
    monkeypatch.setattr(session.time, "monotonic", lambda: now[0])
    play(program, dst_ip="203.0.113.7", loss="5")
    names = lambda: [name for name, _kind, _words in program.warnings.now]      # noqa: E731
    tick(program)
    assert "unused" not in names(), "nobody opens a connection in no time"
    now[0] += session.SILENT_S
    tick(program)
    assert "unused" in names() and program.warnings.idle
    program.session.engine._bump("scoped_seen")
    tick(program)
    assert "unused" not in names() and not program.warnings.idle
    program.form.put("loss", "6")
    program.session.apply()
    now[0] += 60
    tick(program)
    assert "unused" not in names(), "the same traffic as before, and there was some"
    program.form.put("dst_ip", "203.0.113.8")
    program.session.apply()
    tick(program)
    assert "unused" not in names()
    now[0] += session.SILENT_S
    tick(program)
    assert "unused" in names(), "the new choice is another traffic"
    end(program)
    program.warnings.look()
    assert "unused" not in names()


def test_a_packet_that_came_while_the_session_was_starting_counts(alone, monkeypatch):
    """The capture is open before the window hears that it is."""
    program = alone
    now = [1000.0]
    monkeypatch.setattr(session.time, "monotonic", lambda: now[0])
    program.form.put("dst_ip", "203.0.113.7")
    program.form.put("loss", "5")
    program.session.start()
    program.session._worker.join()
    program.session.engine._bump("scoped_seen")
    program.session.wait()
    now[0] += 60
    tick(program)
    assert "unused" not in [name for name, _kind, _words in program.warnings.now]


def test_the_traffic_that_does_not_come_is_the_one_a_scenario_aims_at(alone, monkeypatch):
    program = alone
    now = [1000.0]
    monkeypatch.setattr(session.time, "monotonic", lambda: now[0])
    said = lambda: next((words for name, _kind, words in program.warnings.now if name == "unused"), "")     # noqa: E731
    monkeypatch.setattr(ProcessTargeting, "matched", True)
    play(program, target="typed.exe", loss="5")
    now[0] += 60
    tick(program)
    assert "typed.exe" in said()
    apply_settings(program.session.engine, {"target": "aimed.exe", "loss": 5})
    tick(program)
    assert "aimed.exe" in said() and "typed.exe" not in said()


def test_a_session_for_everybody_or_one_that_watches_is_never_called_unused(program, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(session.time, "monotonic", lambda: now[0])
    for typed in ({"loss": "5"}, {"loss": "0", "dst_ip": "203.0.113.7"}):
        play(program, **typed)
        now[0] += 60
        tick(program)
        assert "unused" not in [name for name, _kind, _words in program.warnings.now], typed
        end(program)


# -- the moment of a bug ------------------------------------------------------------------------------------------ #
def bugs(program):
    return [event for event in program.events.look() if event[2] == "BUG"]


def test_the_keys_of_every_program_mark_a_moment_and_a_note_comes_later(program):
    told = []
    program.session.marked.connect(lambda: told.append(1))
    play(program)
    keys.fire_everywhere(program, "mark_bug")
    keys.fire_everywhere(program, "mark_bug")
    first, second = bugs(program)
    assert told == [1, 1] and note_of(first) == note_of(second) == ""
    assert program.events.note(second, "the photo did not load")
    assert sorted(note_of(event) for event in bugs(program)) == ["", "the photo did not load"]
    program.events.query = "photo"
    assert len(program.events.look()) == 1, "a search finds it by the note"
    program.events.query = ""
    noted = next(event for event in bugs(program) if note_of(event))
    assert event_key(noted) == event_key(second), "the row stays chosen"
    end(program)
    assert program.events.note(noted, ""), "after the session too"
    assert [note_of(event) for event in bugs(program)] == ["", ""]
    play(program)
    assert not program.events.note(first, "too late"), "another session, another list"


@pytest.mark.parametrize("key", ["key.save", "global.start_stop"])
def test_the_page_of_shortcuts_says_who_has_the_keys_of_the_mark(program, key):
    chord = program.prefs["global.mark_bug"]
    program.prefs.put(key, chord)
    assert keys.standing(program, "mark_bug")[0] == "", "off: nothing is taken from anybody"
    program.prefs.put("global_enabled", True)
    assert keys.standing(program, "mark_bug") == (
        T("shortcuts.err_taken_by", chord=chord, action=keys.name(key)), "warn")
    program.prefs.put(key, "Ctrl+Alt+Shift+F9")
    assert keys.standing(program, "mark_bug")[0] == ""


def test_marking_without_a_session_says_so_and_marks_nothing(program, monkeypatch):
    played = []
    monkeypatch.setattr(session.sound, "play", played.append)
    program.prefs.put("sounds", True)
    assert program.session.mark() is None and bugs(program) == []
    program.settle()
    assert T("win.log.not_marked") in " ".join(words for _at, words in program.log.lines) and played == ["error"]
    play(program)
    program.session.mark()
    assert played == ["error", "start", "mark"]


def test_every_tone_can_be_told_from_the_others():
    heard = {tones.wav(name) for name in tones.NOTES}
    assert len(heard) == len(tones.NOTES) == 4 and all(len(sound) > 1000 for sound in heard)
