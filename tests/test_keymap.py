"""The window's shortcuts: bound from the preferences, re-bound live, recorded in Settings."""
from beantester import hotkeys
from beantester.gui import keymap
from gui_harness import run_gui


def test_every_action_does_something():
    """An action in hotkeys.WINDOW_ACTIONS without a handler would be a Settings row
    that records a chord and then does nothing when it is pressed."""
    ids = {action.id for action in hotkeys.WINDOW_ACTIONS}
    assert ids == set(keymap.HANDLERS)
    assert set(keymap.ADVERTISED) <= ids


def test_the_defaults_are_bound_and_f5_is_not():
    run_gui("""
        bound = root.bindings
        for sequence in ("<Control-Key-e>", "<Control-Key-E>", "<Control-Key-Return>",
                         "<Control-Key-s>", "<Control-Key-o>", "<Control-Key-Tab>",
                         "<Control-Shift-Key-Tab>", "<Control-Key-comma>"):
            assert len(bound.get(sequence, [])) == 1, (sequence, bound.get(sequence))
        for old in ("<F5>", "<Key-F5>", "<Control-l>", "<Control-Key-l>"):
            assert old not in bound, old

        toggled = []
        app.toggle = lambda: toggled.append(1)
        assert bound["<Control-Key-e>"][0](None) == "break"
        assert toggled == [1]
    """)


def test_a_changed_shortcut_is_live_and_its_tooltip_says_so():
    run_gui("""
        from beantester.gui import keymap
        app.set_pref("key.start_stop", "F5")
        keymap.bind(app)
        assert "<Key-F5>" in root.bindings
        assert "<Control-Key-e>" not in root.bindings
        assert "[F5]" in app.btn_start._bnt_tooltip.text

        app.set_pref("key.start_stop", "")
        keymap.bind(app)
        assert "<Key-F5>" not in root.bindings
        assert "[" not in app.btn_start._bnt_tooltip.text, app.btn_start._bnt_tooltip.text
    """)


def test_a_language_switch_leaves_one_binding_per_sequence():
    """The rebuild binds again on the SAME root: the old binding must go first, or
    every switch would stack one more toggle on Ctrl+E (two = start then stop)."""
    run_gui("""
        app._switch_language_to = None
        from beantester.gui import keymap
        for _ in range(3):
            keymap.bind(app)
        assert len(root.bindings["<Control-Key-e>"]) == 1
    """)


def test_ctrl_tab_steps_through_the_tabs_and_wraps():
    run_gui("""
        from beantester.gui.pages import PAGES
        ids = [p.id for p in PAGES]
        app.select_page(ids[-1])
        root.bindings["<Control-Key-Tab>"][0](None)
        assert app._page_id == ids[0]
        root.bindings["<Control-Shift-Key-Tab>"][0](None)
        assert app._page_id == ids[-1]
    """)


def test_a_hand_edited_duplicate_goes_to_the_first_action_only():
    run_gui("""
        from beantester.gui import keymap
        app.set_pref("key.clear_log", "Ctrl+E")
        assert keymap.chords(app)["start_stop"] == "Ctrl+E"
        assert keymap.chords(app)["clear_log"] == ""
    """)


def test_every_refusal_has_a_sentence_in_every_language():
    """Each reason a ChordError can carry (read from the code that raises them, so a
    new reason is covered without editing this list) reads as a finished sentence:
    no placeholder left open and not the bare i18n key."""
    import re
    from pathlib import Path

    from beantester.gui import shortcut_rows
    from beantester.i18n import current_language, set_language
    from fakes import LANGS

    root = Path(__file__).resolve().parents[1] / "beantester"
    source = (root / "hotkeys.py").read_text(encoding="utf-8") + (
        root / "gui" / "shortcut_rows.py").read_text(encoding="utf-8")
    reasons = set(re.findall(r'ChordError\("(\w+)"', source))
    assert {"unknown_key", "needs_ctrl_alt", "altgr", "reserved", "taken_by"} <= reasons
    detail = {"name": "E", "chord": "Ctrl+C", "use": "edit", "action": "x"}
    original = current_language()
    try:
        for lang in LANGS:
            set_language(lang)
            for reason in reasons:
                text = shortcut_rows.message(hotkeys.ChordError(reason, **detail))
                assert "{" not in text and not text.startswith("shortcuts."), (lang, text)
            for use in set(hotkeys.RESERVED.values()):
                text = shortcut_rows.message(hotkeys.ChordError("reserved", chord="X",
                                                                use=use))
                assert "shortcuts.use_" not in text, (lang, text)
    finally:
        set_language(original)


def _key(state, keysym):
    return 'type("E", (), {"state": %d, "keysym": %r})()' % (state, keysym)


def test_the_settings_recorder_records_refuses_and_removes():
    run_gui(f"""
        panel = app.open_window("settings")
        rows = panel.shortcut_rows
        key = "key.start_stop"

        assert rows.on_key(key, {_key(0x4, "r")}) == "break"
        assert app.pref(key) == "Ctrl+R"
        assert "<Control-Key-r>" in root.bindings, "a recorded chord is live at once"
        assert rows.vars[key].get() == "Ctrl+R"

        # refused: a bare letter, a chord the program already uses, another action's
        for event, words in (({_key(0x0, "e")}, "E"), ({_key(0x4, "c")}, "Ctrl+C"),
                             ({_key(0x4, "s")}, "Ctrl+S")):
            assert rows.on_key(key, event) == "break"
            assert app.pref(key) == "Ctrl+R", "a refused chord must not be stored"
            assert words in rows.error.kw["text"], rows.error.kw["text"]
            assert rows.error.pack_info is not None, "the reason must be on screen"

        # a modifier alone waits, Tab alone moves on, Escape keeps the old one
        assert rows.on_key(key, {_key(0x4, "Control_L")}) == "break"
        assert rows.on_key(key, {_key(0x0, "Tab")}) is None
        assert rows.on_key(key, {_key(0x0, "Escape")}) == "break"
        assert app.pref(key) == "Ctrl+R"

        # Backspace removes it, and the error line goes once something is stored
        rows.on_key(key, {_key(0x0, "BackSpace")})
        assert app.pref(key) == ""
        assert "<Control-Key-r>" not in root.bindings
        assert rows.error.kw["text"] == ""

        # restoring replaces what the person set: asked first, No keeps it
        from beantester.gui import dialogs
        asked, answer = [], [False]
        dialogs.ask_yes_no = lambda *a, **k: asked.append(k.get("careful")) or answer[0]
        rows.restore_defaults()
        assert asked == [True] and app.pref(key) == "", "No keeps the person's shortcuts"
        answer[0] = True
        rows.restore_defaults()
        assert app.pref(key) == "Ctrl+E"
        assert "<Control-Key-e>" in root.bindings
        rows.restore_defaults()
        assert len(asked) == 2, "all defaults already: nothing to ask"
    """)


def test_a_window_chord_a_global_shortcut_holds_is_refused():
    run_gui("""
        panel = app.open_window("settings")
        rows = panel.shortcut_rows
        held = app.pref("global.start_stop")
        app.set_pref("key.clear_log", "")
        chord = __import__("beantester").hotkeys.parse(held)
        state = (0x4 if "Ctrl" in chord.mods else 0) | (0x1 if "Shift" in chord.mods else 0) \\
            | ((0x20000 if sys.platform == "win32" else 0x8) if "Alt" in chord.mods else 0)
        E = type("E", (), {"state": state, "keysym": chord.key.lower()})
        rows.on_key("key.clear_log", E())
        assert app.pref("key.clear_log") == "", "the global shortcut would swallow it"
        from beantester import hotkeys
        from beantester.i18n import T
        label = T(next(a for a in hotkeys.GLOBAL_ACTIONS if a.id == "start_stop").label)
        assert label in rows.error.kw["text"], ("refused as taken", rows.error.kw["text"])
        app.set_pref("global.start_stop", "")
        rows.on_key("key.clear_log", E())
        assert app.pref("key.clear_log") == held, "free once the global one lets it go"
    """)


def test_the_window_shortcuts_come_before_a_widgets_own_keys():
    """Tk runs a widget's class bindings before the root's, and an Entry's Ctrl+T
    swaps two letters (measured, real Tk): the shortcuts sit on a tag AHEAD of the
    class in every main-window widget, and answer "break" there."""
    run_gui('''
        from beantester.gui import keymap
        from fake_tk import CLASS_BINDINGS, REGISTERED
        entry = app.entries["latency"] if hasattr(app, "entries") else None
        widgets = [w for w in root.winfo_children()]
        probe = widgets[0]
        tags = probe.bindtags()
        assert tags[1] == keymap.TAG, tags
        script = CLASS_BINDINGS[(keymap.TAG, "<Control-Key-t>")]
        assert script.endswith("break") and "countdown_window" in script, script
        command = script.split("[")[1].split()[0]
        before = app.pref("countdown_window")
        assert REGISTERED[command]("countdown_window") == "break"
        assert app.pref("countdown_window") is (not before)

        panel = app.open_window("settings")
        recorder = panel.shortcut_rows.entries["key.start_stop"]
        assert keymap.TAG not in recorder.bindtags(), "Settings keeps its own keys"

        keymap.bind(app)
        assert probe.bindtags().count(keymap.TAG) == 1, "tagged once, rebuild or not"
        app.set_pref("key.countdown_window", "")
        keymap.bind(app)
        assert (keymap.TAG, "<Control-Key-t>") not in CLASS_BINDINGS, "a chord taken back"
    ''')
