"""The session clock beside START and the always-on-top session window (issue #311)."""
import pytest

from beantester.gui.scaling import pinned_position
from beantester.utils import clock_duration
from gui_harness import run_gui


@pytest.mark.parametrize("seconds, round_up, text", [
    (0, False, "0:00"), (59.9, False, "0:59"), (59.9, True, "1:00"), (0.4, True, "0:01"),
    (272, True, "4:32"), (3723, False, "1:02:03"), (93600, False, "26:00:00"),
    (-5, True, "0:00"), (None, False, "0:00"),
])
def test_clock_duration_keeps_one_shape(seconds, round_up, text):
    assert clock_duration(seconds, round_up=round_up) == text


SCREEN = (0, 0, 1920, 1040)


def test_the_window_opens_at_the_top_centre_the_first_time():
    x, y = pinned_position(None, 200, 40, SCREEN)
    assert x == (1920 - 200) // 2 and 0 < y < 40


def test_the_window_opens_where_it_was_left():
    assert pinned_position([300, 500], 200, 40, SCREEN) == (300, 500)


def test_a_window_left_on_a_lost_monitor_comes_back_whole():
    """Saved at x=2500 on a second monitor that is gone: pulled onto the one left,
    the whole window inside it."""
    assert pinned_position([2500, 1200], 200, 40, SCREEN) == (1720, 1000)
    assert pinned_position([-900, -50], 200, 40, SCREEN) == (0, 0)


def test_a_saved_place_that_is_no_number_falls_back_to_the_first_time_place():
    """ui.json is the person's file: Python reads Infinity and NaN from it."""
    first = pinned_position(None, 200, 40, SCREEN)
    for saved in ([float("inf"), 5], [float("nan"), 5], ["x", 5], [1, 2, 3]):
        assert pinned_position(saved, 200, 40, SCREEN) == first, saved


def test_a_monitor_left_of_the_primary_one_keeps_its_negative_corner():
    assert pinned_position([-1500, 20], 200, 40, (-1920, 0, 0, 1040)) == (-1500, 20)


@pytest.mark.parametrize("saved", ["12", {"x": 1}, [1], [1, 2, 3], ["a", "b"], True])
def test_a_saved_place_that_is_not_two_numbers_is_ignored(saved):
    assert pinned_position(saved, 200, 40, SCREEN) == pinned_position(None, 200, 40, SCREEN)


def test_the_clock_says_time_left_or_time_so_far_and_nothing_when_stopped():
    run_gui("""
        from beantester.gui import session_feedback
        from beantester.i18n import set_language
        set_language("en")
        state = app.root._bnt_feedback
        assert state.label.kw.get("text", "") == ""

        timers = []
        root.after = lambda ms, func, *a: timers.append((ms, func, a)) or "after#1"
        app.running = True
        app.engine.time_left = lambda: 271.2
        session_feedback.sync(app)
        assert state.label.kw["text"] == "4:32 left", state.label.kw
        assert [t[0] for t in timers] == [session_feedback.CLOCK_MS], timers
        session_feedback.sync(app)
        assert len(timers) == 1, "one timer, not one more per sync"
        timers[0][1](*timers[0][2])                  # the timer fires: it re-arms
        assert len(timers) == 2

        app.engine.time_left = lambda: None
        app.engine.session_info = lambda: {"elapsed": 723.9}
        session_feedback.sync(app)
        assert state.label.kw["text"] == "12:03 so far"

        app.running = False
        session_feedback.sync(app)
        assert state.label.kw["text"] == ""
    """, lang="en")


def test_the_session_window_is_off_by_design_and_only_there_while_a_session_runs():
    """Owner's decision 2026-12-02: off until turned on, and even then never left on
    the screen of someone who has stopped testing."""
    run_gui("""
        from beantester.gui import session_feedback
        state = app.root._bnt_feedback
        assert app.pref("countdown_window") is False
        app.running = True
        app.engine.time_left = lambda: 30
        session_feedback.sync(app)
        assert state.overlay is None, "a window over every program must be asked for"

        app.running = False
        session_feedback.sync(app)
        root.bindings["<Control-Key-t>"][0](None)
        assert app.pref("countdown_window") is True
        assert state.overlay is None, "turned on while stopped: nothing on screen yet"

        app.running = True
        session_feedback.sync(app)
        overlay = state.overlay
        assert overlay is not None and overlay.alive()
        assert "0:30" in overlay.clock.kw["text"], overlay.clock.kw
        stopped = []
        app.toggle = lambda: stopped.append(1)
        overlay._stop()
        assert stopped == [1]

        app.running = False
        session_feedback.sync(app)
        assert state.overlay is None and not overlay.alive(), "STOP takes it away"

        app.running = True
        session_feedback.sync(app)
        root.bindings["<Control-Key-t>"][0](None)
        assert app.pref("countdown_window") is False
        assert state.overlay is None
    """)


def test_the_session_window_survives_a_language_switch():
    """A rebuild destroys every child of the root, the window included; the next
    sync must notice and build a new one rather than talk to a dead one."""
    run_gui("""
        from beantester.gui import session_feedback
        app.set_pref("countdown_window", True)
        app.running = True
        app.engine.time_left = lambda: 30
        session_feedback.sync(app)
        first = app.root._bnt_feedback.overlay
        app._build_ui()
        app._sync_running_ui()
        second = app.root._bnt_feedback.overlay
        assert not first.alive()
        assert second is not first and second.alive()
    """)


def test_a_saved_place_of_infinity_still_shows_the_window():
    run_gui("""
        from beantester.gui import session_feedback
        from beantester.gui.overlay import POS_KEY
        app.ui.set(POS_KEY, [float("inf"), 0])
        app.set_pref("countdown_window", True)
        app.running = True
        app.engine.time_left = lambda: 30
        session_feedback.sync(app)
        assert app.root._bnt_feedback.overlay.alive()
    """)


def test_a_dragged_window_remembers_where_it_was_left():
    run_gui("""
        from beantester.gui import session_feedback
        from beantester.gui.overlay import POS_KEY
        app.set_pref("countdown_window", True)
        app.running = True
        app.engine.time_left = lambda: 30
        session_feedback.sync(app)
        overlay = app.root._bnt_feedback.overlay
        start = overlay._at
        event = type("E", (), {"widget": overlay.win, "x_root": start[0] + 10,
                               "y_root": start[1] + 5})()
        overlay._press(event)
        event.x_root, event.y_root = start[0] + 310, start[1] + 305
        overlay._drag(event)
        overlay._release(event)
        assert app.ui.get(POS_KEY) == [start[0] + 300, start[1] + 300]

        # a press on STOP is a click, not the start of a drag
        overlay._press(type("E", (), {"widget": overlay.stop, "x_root": 0, "y_root": 0})())
        assert overlay._grip is None
    """)


def test_the_settings_switch_follows_ctrl_t():
    run_gui("""
        panel = app.open_window("settings")
        var = panel._pref_vars["countdown_window"]
        assert var.get() is False
        root.bindings["<Control-Key-t>"][0](None)
        panel.refresh()
        assert var.get() is True
    """)
