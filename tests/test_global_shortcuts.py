"""Shortcuts that work from any program (issue #311): the rules, the Windows
backend, and what a press does in the window."""
import sys

import pytest

from beantester import globalkeys, hotkeys
from beantester.hotkeys import ChordError
from gui_harness import run_gui

GLOBAL_OK = ["Alt+Shift+S", "Ctrl+Shift+F5", "Ctrl+Shift+K", "Alt+Shift+F1",
             "Ctrl+Shift+Enter", "Alt+Shift+Up"]
GLOBAL_REFUSED = [
    ("Ctrl+E", "needs_two_modifiers"), ("Alt+F5", "needs_two_modifiers"),
    ("F5", "needs_two_modifiers"), ("Shift+F9", "needs_two_modifiers"),
    ("Win+Shift+E", "win_key"), ("Alt+Shift+Tab", "reserved"),
    ("Ctrl+Shift+Escape", "reserved"),
]


@pytest.mark.parametrize("platform", ["win32", "linux"])
@pytest.mark.parametrize("text", GLOBAL_OK)
def test_a_global_chord_with_two_modifiers_passes(text, platform):
    hotkeys.check_global(hotkeys.parse(text), platform)


@pytest.mark.parametrize("platform", ["win32", "linux"])
@pytest.mark.parametrize("text, reason", GLOBAL_REFUSED)
def test_a_global_chord_that_would_cost_other_programs_a_key_is_refused(
        text, reason, platform):
    with pytest.raises(ChordError) as caught:
        hotkeys.check_global(hotkeys.parse(text), platform)
    assert caught.value.reason == reason


def test_windows_keeps_f12_and_altgr_for_itself():
    for text, reason in (("Alt+Shift+F12", "f12"), ("Ctrl+Alt+S", "altgr")):
        with pytest.raises(ChordError) as caught:
            hotkeys.check_global(hotkeys.parse(text), "win32")
        assert caught.value.reason == reason
        hotkeys.check_global(hotkeys.parse(text), "linux")      # free on X11


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_the_global_defaults_pass_their_own_rules_and_differ(platform):
    texts = [action.default(platform) for action in hotkeys.GLOBAL_ACTIONS]
    for text in texts:
        hotkeys.check_global(hotkeys.parse(text), platform)
    assert not hotkeys.duplicates(texts)
    window = {action.default for action in hotkeys.WINDOW_ACTIONS}
    assert not window & set(texts), "a global default would swallow a window shortcut"


def test_linux_defaults_never_switch_a_console():
    """Ctrl+Alt+F1..F12 switch virtual consoles on Linux."""
    for action in hotkeys.GLOBAL_ACTIONS:
        chord = hotkeys.parse(action.default("linux"))
        assert not ({"Ctrl", "Alt"} <= set(chord.mods) and chord.key.startswith("F"))


@pytest.mark.parametrize("text, mods, vk", [
    ("Alt+Shift+S", 0x4000 | 0x1 | 0x4, ord("S")),
    ("Ctrl+Shift+F5", 0x4000 | 0x2 | 0x4, 0x74),
    ("Alt+Shift+F24", 0x4000 | 0x1 | 0x4, 0x87),
    ("Ctrl+Alt+Shift+7", 0x4000 | 0x1 | 0x2 | 0x4, ord("7")),
    ("Alt+Shift+,", 0x4000 | 0x1 | 0x4, 0xBC),
    ("Alt+Shift+PageDown", 0x4000 | 0x1 | 0x4, 0x22),
])
def test_win32_hotkey_maps_every_chord_and_never_repeats(text, mods, vk):
    assert hotkeys.win32_hotkey(hotkeys.parse(text)) == (mods, vk)


def test_normalise_global_falls_back_for_a_chord_it_would_refuse():
    assert hotkeys.normalise_global("Ctrl+E", "Alt+Shift+S", "win32") == "Alt+Shift+S"
    assert hotkeys.normalise_global("", "Alt+Shift+S", "win32") == ""
    assert hotkeys.normalise_global("shift+alt+q", "Alt+Shift+S", "win32") == "Alt+Shift+Q"


def test_no_backend_where_there_is_none():
    assert globalkeys.backend("darwin") is None


@pytest.mark.skipif(sys.platform != "win32", reason="RegisterHotKey is Windows")
def test_the_windows_backend_registers_tells_taken_apart_and_lets_go():
    """Real RegisterHotKey, no key pressed: a chord no keyboard has (F24)."""
    from beantester.globalkeys.windows import WindowsHotkeys

    chord = hotkeys.parse("Ctrl+Alt+Shift+F24")
    first, second = WindowsHotkeys(), WindowsHotkeys()
    try:
        assert first.bind([("a", chord)]) == [globalkeys.Registration("a", globalkeys.OK)]
        taken = second.bind([("b", chord)])
        assert taken == [globalkeys.Registration("b", globalkeys.TAKEN)], taken
        first.bind([])                                      # an empty table lets go
        assert second.bind([("b", chord)])[0].status == globalkeys.OK
    finally:
        first.close()
        second.close()
    third = WindowsHotkeys()
    try:
        assert third.bind([("c", chord)])[0].status == globalkeys.OK, "close let go"
    finally:
        third.close()


FAKE = """
        import queue
        from beantester import globalkeys
        from beantester.gui import global_shortcuts

        class FakeBackend:
            def __init__(self):
                self.fired = queue.Queue()
                self.tables = []
                self.taken = set()
            def bind(self, table):
                self.tables.append([(a, c.text()) for a, c in table])
                return [globalkeys.Registration(a, globalkeys.TAKEN if c.text() in self.taken
                                                else globalkeys.OK) for a, c in table]
            def close(self):
                self.tables.append("closed")

        fake = FakeBackend()
        made = []
        global_shortcuts.globalkeys.backend = lambda: made.append(1) or fake
"""


def test_nothing_is_registered_until_the_person_turns_it_on():
    run_gui(FAKE + """
        from beantester.gui import keymap
        keymap.bind(app)
        assert made == [], "off by default: no chord is taken from other programs"

        app.set_pref("global_enabled", True)
        keymap.bind(app)
        assert [a for a, _ in fake.tables[-1]] == ["start_stop", "countdown_window", "mark_bug"]
        assert fake.tables[-1][0][1] == app.pref("global.start_stop")
        assert all(a not in ("profile_1", "profile_2", "profile_3")
                   for a, _ in fake.tables[-1]), "a slot without a profile takes nothing"

        count = len(fake.tables)
        keymap.bind(app)                  # a rebuild with nothing changed
        assert len(fake.tables) == count, "the chords are not let go and taken again"

        app.set_pref("global.profile_1.profile", "presets.perfect")
        keymap.bind(app)
        assert ("profile_1", fake.tables[-1][-1][1]) == fake.tables[-1][-1]

        app.set_pref("global_enabled", False)
        keymap.bind(app)
        assert fake.tables[-1] == [], "turned off: every chord is let go"
    """)


def test_the_first_keys_of_an_action_give_way_to_the_same_ones_a_person_chose():
    """A new version brought "Mark" with Alt+Shift+M. Whoever had given those keys to a profile keeps them."""
    run_gui(FAKE + """
        from beantester.gui import keymap
        keys = app.pref("global.mark_bug")
        app.set_pref("global_enabled", True)
        app.set_pref("global.profile_1", keys)
        app.set_pref("global.profile_1.profile", "presets.perfect")
        keymap.bind(app)
        assert ("profile_1", keys) in fake.tables[-1], fake.tables[-1]
        assert "mark_bug" not in dict(fake.tables[-1]), "it would be the first to ask for them"

        app.set_pref("global.profile_1.profile", "")
        keymap.bind(app)
        assert dict(fake.tables[-1]).get("mark_bug") == keys and "profile_1" not in dict(fake.tables[-1]), \
            "a slot without a profile does nothing, so nothing gives way to it"

        app.set_pref("global.profile_1", "Alt+Shift+F1")
        app.set_pref("key.save", keys)
        keymap.bind(app)
        assert "mark_bug" not in dict(fake.tables[-1]), "from any program they would never reach Save again"
        app.set_pref("key.save", "Ctrl+S")
        app.set_pref("key.start_stop", app.pref("global.start_stop"))
        keymap.bind(app)
        assert ("mark_bug", keys) in fake.tables[-1], "free again"
        assert "start_stop" in dict(fake.tables[-1]), "the same keys for the same thing"
    """)


def test_the_settings_card_says_who_has_the_keys_that_gave_way():
    run_gui(FAKE + """
        from beantester.gui import keymap
        app.set_pref("global_enabled", True)
        app.set_pref("key.save", app.pref("global.mark_bug"))
        keymap.bind(app)
        panel = app.open_window("settings")
        panel.refresh()
        said = panel.global_rows.status["mark_bug"]
        assert bnt.T("shortcuts.save") in said.kw["text"] and app.pref("key.save") in said.kw["text"], said.kw
        assert said.kw["style"] == "Bad.TLabel"
        app.set_pref("key.save", "Ctrl+S")
        keymap.bind(app)
        panel.refresh()
        assert bnt.T("shortcuts.save") not in said.kw["text"], said.kw
    """)


def test_a_press_from_another_program_starts_stops_and_switches():
    run_gui(FAKE + """
        from beantester.gui import keymap, session_feedback
        app.set_pref("global_enabled", True)
        app.set_pref("global.profile_2.profile", "presets.perfect")
        keymap.bind(app)
        toggles, failed, selected = [], [], []
        app.toggle = lambda: toggles.append(app.running)
        session_feedback.start_failed = lambda a: failed.append(1)

        global_shortcuts.fire(app, "start_stop")
        assert toggles == [False], "stopped + a good form: START"

        def refuse():
            raise ValueError("Latency: not a number")
        real = app._settings_from_widgets
        app._settings_from_widgets = refuse
        global_shortcuts.fire(app, "start_stop")
        assert toggles == [False] and failed == [1], "a refused form is not handed to START"
        app._settings_from_widgets = real

        app.running = True
        global_shortcuts.fire(app, "start_stop")
        assert toggles == [False, True], "running: STOP"

        from beantester.gui import profile_actions
        profile_actions.select = lambda a, key, apply=False: selected.append((key, apply))
        global_shortcuts.fire(app, "profile_2")
        assert selected == [("presets.perfect", True)]
        global_shortcuts.fire(app, "profile_3")              # nothing chosen
        assert selected == [("presets.perfect", True)]

        marks = []
        app.mark_bug = lambda: marks.append(1)
        global_shortcuts.fire(app, "mark_bug")
        assert marks == [1]

        before = app.pref("countdown_window")
        global_shortcuts.fire(app, "countdown_window")
        assert app.pref("countdown_window") is (not before)
    """)


def test_presses_are_drained_on_the_tk_thread_by_the_poll():
    run_gui(FAKE + """
        from beantester.gui import keymap
        fired = []
        global_shortcuts.fire = lambda a, action: fired.append(action)
        timers = []
        root.after = lambda ms, func, *a: timers.append((ms, func, a)) or "after#1"
        app.set_pref("global_enabled", True)
        keymap.bind(app)
        assert [t[0] for t in timers] == [global_shortcuts.POLL_MS]
        fake.fired.put("start_stop")
        fake.fired.put("countdown_window")
        timers[0][1](*timers[0][2])
        assert fired == ["start_stop", "countdown_window"]
        assert len(timers) == 2, "it keeps polling while chords are registered"
    """)


def test_the_settings_card_says_what_the_system_said_and_refuses_bad_chords():
    run_gui(FAKE + """
        panel = app.open_window("settings")
        rows = panel.global_rows
        assert rows.enabled.get() is False
        rows.enabled.set(True)
        rows._toggle()
        assert app.pref("global_enabled") is True
        panel.refresh()
        assert rows.status["start_stop"].kw["text"] != ""
        assert rows.status["profile_1"].kw["text"] != "", "a chord with no profile says so"

        fake.taken.add(app.pref("global.countdown_window"))
        app.set_pref("global.countdown_window", "Alt+Shift+K")
        fake.taken.add("Alt+Shift+K")
        from beantester.gui import keymap
        keymap.bind(app)
        panel.refresh()
        assert rows.status["countdown_window"].kw["style"] == "Bad.TLabel"

        key = "global.start_stop"
        E = lambda state, keysym: type("E", (), {"state": state, "keysym": keysym})()
        rows.on_key(key, E(0x4, "e"))                         # Ctrl+E: one modifier
        assert app.pref(key) != "Ctrl+E"
        assert "Ctrl+E" in rows.error.kw["text"]
        rows.on_key(key, E(0x4 | 0x1, "Tab"))                 # the window's prev tab
        assert app.pref(key) != "Ctrl+Shift+Tab"
        rows.on_key(key, E(0x4 | 0x1, "Y"))                   # Ctrl+Shift+Y: fine
        assert app.pref(key) == "Ctrl+Shift+Y"
        assert ("start_stop", "Ctrl+Shift+Y") in fake.tables[-1]
    """)


LATE = """
        import queue
        from beantester import globalkeys
        from beantester.globalkeys import common
        from beantester.gui import dialogs, global_shortcuts, keymap

        class LateBackend:
            # Linux: the answer comes later, from the desktop (globalkeys/linux.py)
            def __init__(self):
                self.fired = queue.Queue()
                self.answer = []
                self.entry = None
                self.removed = 0
            def bind(self, table):
                self.answer = []
                return [globalkeys.Registration(a, common.PENDING) for a, _ in table]
            def results(self):
                return self.answer
            def take_entry(self):
                written, self.entry = self.entry, None
                return written
            def remove_entry(self):
                self.removed += 1
            def close(self):
                pass

        late = LateBackend()
        global_shortcuts.globalkeys.backend = lambda: late
        asked = []
        dialogs.ask_yes_no = lambda parent, title, message: asked.append(message) or answer[0]
        answer = [False]
"""


def test_a_late_answer_is_shown_and_the_menu_entry_is_offered_back_once():
    """Linux under Wayland: "waiting for the desktop" until it answers, its own
    words for the chord it gave, and the applications-menu entry the shortcuts
    added is offered back when they are turned off - asked once, removed on Yes."""
    run_gui(LATE + """
        timers = []
        root.after = lambda ms, func, *a: timers.append((func, a)) or "after#1"
        panel = app.open_window("settings")
        rows = panel.global_rows
        rows.enabled.set(True)
        rows._toggle()
        panel.refresh()
        from beantester.i18n import T
        assert rows.status["start_stop"].kw["text"] == T("shortcuts.status_pending")

        late.answer = [globalkeys.Registration("start_stop", common.OK, "Press <Control><Alt>s"),
                       globalkeys.Registration("countdown_window", common.FAILED,
                                               common.CANCELLED)]
        late.entry = "/u/ana/.local/share/applications/x.desktop"
        timers[0][0](*timers[0][1])                       # the poll records the entry
        assert app.ui.get(global_shortcuts.MENU_ENTRY) == (
            "/u/ana/.local/share/applications/x.desktop")
        panel.refresh()
        assert "Press <Control><Alt>s" in rows.status["start_stop"].kw["text"]
        assert rows.status["countdown_window"].kw["text"] == T("shortcuts.status_cancelled")
        assert rows.status["countdown_window"].kw["style"] == "Bad.TLabel"

        rows.enabled.set(False)
        rows._toggle()
        assert len(asked) == 1 and late.removed == 0, "No keeps the entry"
        assert not app.ui.get(global_shortcuts.MENU_ENTRY), "and is not asked again"
        rows.enabled.set(True)
        rows._toggle()
        rows.enabled.set(False)
        rows._toggle()
        assert len(asked) == 1, "nothing recorded: nothing asked"

        app.ui.set(global_shortcuts.MENU_ENTRY, "/x.desktop")
        answer[0] = True
        rows.enabled.set(True)
        rows._toggle()
        rows.enabled.set(False)
        rows._toggle()
        assert len(asked) == 2 and late.removed == 1, "Yes removes it"
    """)


def test_each_answer_of_the_linux_helper_has_its_own_words():
    from beantester.globalkeys import common
    from beantester.gui.global_rows import status_words
    from beantester.i18n import T
    R = globalkeys.Registration
    cases = {R("a", common.OK): "shortcuts.status_ok",
             R("a", common.OK, "Press <Control><Alt>s"): "shortcuts.status_given",
             R("a", common.PENDING): "shortcuts.status_pending",
             R("a", common.TAKEN): "shortcuts.status_taken",
             R("a", common.UNAVAILABLE): "shortcuts.status_unavailable",
             R("a", common.FAILED, "code 5"): "shortcuts.status_failed",
             R("a", common.FAILED, common.NEEDS_ENTRY): "shortcuts.status_needs_entry",
             R("a", common.FAILED, common.NOT_GIVEN): "shortcuts.status_not_given",
             R("a", common.FAILED, common.CANCELLED): "shortcuts.status_cancelled",
             R("a", common.FAILED, common.STOPPED): "shortcuts.status_stopped",
             R("a", "something new"): "shortcuts.status_failed"}
    for result, key in cases.items():
        assert status_words(result)[0] == key, result
        assert T(key, detail=result.detail) != key, f"{key} has no text"
