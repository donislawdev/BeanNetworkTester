"""GUI regressions for the 1.3 release fixes (run on the fake tkinter)."""
from pathlib import Path

import pytest

from gui_harness import run_gui


def test_the_form_starts_on_a_perfect_link():
    """It used to open on a hidden 100 ms / 20 ms / 1% impairment."""
    run_gui("""
        assert app._profile_key == "presets.perfect"
        assert app.profile_var.get() == bnt.T("presets.perfect")
        s = app._settings_from_widgets()
        assert (s["latency"], s["jitter"], s["loss"]) == (0.0, 0.0, 0.0), s
        assert app._summary_text in (None, bnt.T("summary.none_preview"))
    """)


def test_a_profile_survives_a_language_switch():
    """The combobox stored the DISPLAYED name, so switching language left an
    English name sitting over a Polish list (and no lookup could find it)."""
    run_gui("""
        app.profile_var.set(bnt.T("presets.roaming"))
        app.load_selected_profile()
        assert app._profile_key == "presets.roaming"
        assert app.profile_var.get() == "Roaming zagraniczny"

        app.lang_var.set("English")
        app._switch_language()
        assert app._profile_key == "presets.roaming"           # unchanged
        assert app.profile_var.get() == "Foreign roaming"      # now in English
        assert app.profile_var.get() in app.profile_names()    # not stale in the menu
    """)


def test_delete_is_disabled_for_a_built_in_preset():
    """It used to look live and then silently do nothing."""
    run_gui("""
        assert app.btn_delete_profile.kw.get("state") == "disabled"

        app.profiles.set("Moje VPN", {k: 0.0 for k in
                                      ("loss", "corrupt", "dup", "lat", "jit", "down", "up")})
        app._profile_key = "Moje VPN"
        app._sync_profile_widgets()
        assert app.btn_delete_profile.kw.get("state") == "normal"

        import beantester.gui.dialogs as _dlg
        _dlg.ask_yes_no = lambda *a, **k: True     # "Delete the profile?" -> Yes
        app.delete_profile()
        assert "Moje VPN" not in app.profiles
        # The fallback is what the NEXT start restores (test_prefs pins that);
        # now no profile is named, because the form still holds the deleted
        # one's values (external review, P3-27).
        assert app.ui.get("profile") == "presets.perfect", app.ui.get("profile")
        assert app._profile_key == "", app._profile_key
        assert app.btn_delete_profile.kw.get("state") == "disabled"
    """)


def test_deleting_the_loaded_profile_names_no_profile_over_its_values():
    """External review, P3-27: the picker read "Perfect network" while the form
    still held the deleted profile's impairments, and START applied them under
    that name. A language switch refills the picker - it must stay blank."""
    run_gui("""
        app.loss_var.set("37")
        app.profiles.set("Moje VPN", app._settings_from_widgets())
        app.select_profile("Moje VPN")
        import beantester.gui.dialogs as _dlg
        _dlg.ask_yes_no = lambda *a, **k: True     # "Delete the profile?" -> Yes
        app.delete_profile()
        assert app.loss_var.get() == "37", "deleting a profile must not reset the form"
        assert app.profile_var.get() == "", app.profile_var.get()
        app.lang_var.set("English")
        app._switch_language()
        assert app.profile_var.get() == "", app.profile_var.get()
    """)


def test_ctrl_c_copies_the_selected_rows():
    run_gui("""
        import fake_tk
        page = app.pages["connections"]
        table = page.table
        def row(**said):
            return tuple(said.get(column, "") for column in table.columns)

        table.sync([("a", row(proc="chrome.exe", pid="7", proto="TCP", remote_ip="1.2.3.4")),
                    ("b", row(proc="msedge.exe", pid="8", proto="TCP", remote_ip="5.6.7.8"))])
        # the table is virtualised: its widget item ids are recycled viewport slots,
        # so a row is selected by its MODEL key, not by a widget id
        table.select_keys(["a", "b"])
        assert table.selected_keys() == ["a", "b"]

        fake_tk.CLIPBOARD.clear()
        table.copying._on_keys()
        text = "".join(fake_tk.CLIPBOARD)
        assert text.count("\\n") == 1, text            # two rows
        assert text.splitlines()[0].split("\\t")[:5] == [
            "chrome.exe", "7", "TCP", "", "1.2.3.4"], text
        assert "msedge.exe" in text, text

        # what is copied is what is on screen: the columns shown, in their order
        table.header.hide("pid")
        table.header.move("remote_ip", "proc")
        fake_tk.CLIPBOARD.clear()
        table.copying._on_keys()
        text = "".join(fake_tk.CLIPBOARD)
        assert text.splitlines()[0].split("\\t")[:3] == ["1.2.3.4", "chrome.exe", "TCP"], text
    """)


def test_column_widths_are_bounded():
    """ttk has minwidth but no maximum: a column could be dragged over everything."""
    run_gui("""
        table = app.pages["connections"].table
        natural = table.tree.column("proc", "width")
        table.tree.column("proc", width=natural * 20)
        table.header.clamp_widths()
        assert table.tree.column("proc", "width") == table.header.max_width("proc")
        assert table.tree.column("proc", "width") < natural * 20

        table.header.reset_widths()
        assert table.tree.column("proc", "width") == natural
    """)


def test_the_bug_marker_row_is_colour_coded():
    run_gui("""
        app.running = True
        app.engine.start("test", divert=bnt.SyntheticDivert(gen_kbps=1))
        app.engine.log_event("BUG", "events.bug_marker")
        stats = app.pages["statistics"]
        stats.select("events")
        stats.refresh_events()
        app.engine.stop()

        tree = stats.events.tree
        tagged = {tree.tags[iid][0] for iid in tree.order if tree.tags[iid]}
        assert "BUG" in tagged, tagged
        assert "BUG" in tree.tag_styles, tree.tag_styles
    """)


def test_tooltip_is_suppressed_while_a_dropdown_is_open():
    """A profile/preset tooltip used to fire over the just-opened combobox list,
    covering the very options the user was about to pick."""
    run_gui("""
        from beantester.gui import tooltip
        w = app.profile_cb

        assert tooltip._grab_active(w) is False           # nothing grabbing yet

        root.grab_set()                                   # popdown opens -> grab
        assert tooltip._grab_active(w) is True
        # short-circuits before touching the bubble window
        assert tooltip._show_bubble(w, "Presets", 100, 100) is None
    """)


def test_short_dropdowns_do_not_spawn_a_popdown_scrollbar():
    """A list that fits must not add the popdown scrollbar - it renders as a light
    bar over the near-black dropdown. height == item count keeps ttk from adding one."""
    run_gui("""
        assert app.filter_cb.kw.get("height") == len(app.filter_display), app.filter_cb.kw
        app.open_window("settings")      # the language box lives in Settings now
        assert app.lang_cb.kw.get("height") == len(app.lang_name2code), app.lang_cb.kw
    """)


def test_profile_picker_is_the_same_widget_as_the_traffic_filter():
    """Conv 41: a dropdown looks like its sibling by BEING it. The picker spent a
    while as a Menubutton + tk.Menu imitating a combobox, and the imitation could
    not be finished - on Windows a tk.Menu is a native Win32 popup, so its frame,
    its width and the highlight on the current row are outside Tk's reach."""
    source = (Path(__file__).resolve().parents[1]
              / "beantester" / "gui" / "pages" / "control.py").read_text(encoding="utf-8")
    assert "ttk.Combobox(" in source
    assert "Menubutton" not in source and "tk.Menu(" not in source
    run_gui("""
        cb = app.profile_cb
        assert cb.kw.get("state") == "readonly", cb.kw
        assert not cb.kw.get("style"), cb.kw        # the plain, shared TCombobox look
        assert list(cb.kw["values"]) == app.profile_names(), cb.kw
        # a list that fits must not spawn the popdown scrollbar
        assert cb.kw["height"] == len(app.profile_names()), cb.kw
    """)


def test_scenario_dialog_defaults_to_the_bundled_scenarios_dir():
    """The picker used to open wherever the OS last left it; the examples live under
    _internal/scenarios, which the user would never find on their own."""
    import os
    from beantester.paths import scenarios_dir
    d = scenarios_dir()
    assert os.path.basename(d) == "scenarios"
    assert os.path.isdir(d)


def test_shortcut_buttons_advertise_their_key():
    """A control with a keyboard shortcut must show it in its own tooltip (conv 40).

    It used to assert on btn_start and btn_apply only, so dropping `shortcut=` from
    "Save file" or "Load file" left the suite green (verified by mutation, 2026-07-21).
    Since the shortcuts became the person's to change (2026-12-01) every control in
    `keymap.ADVERTISED` is checked against the chord it is bound to, and the five
    are counted, so a control dropped from the table is noticed too.

    And every control that binds its OWN shortcut, which is the half this test did
    not have when Ctrl+F arrived (2026-08-03): the Connections search box binds it
    on the root itself, so a control outside the keymap can advertise nothing and
    nobody would notice.
    """
    run_gui("""
        from beantester.gui import keymap
        chords = keymap.chords(app)
        assert chords["start_stop"] == "Ctrl+E"
        assert len(keymap.ADVERTISED) == 5
        for action_id, (attr, _) in keymap.ADVERTISED.items():
            widget = getattr(app, attr)
            key = "[" + chords[action_id] + "]"
            tip = getattr(widget, "_bnt_tooltip", None)
            assert tip is not None, attr + " lost its tooltip"
            assert key in tip.text, attr + " does not advertise " + key + ": " + tip.text

        entry = app.pages["connections"]._search_entry
        tip = getattr(entry, "_bnt_tooltip", None)
        assert tip is not None, "the search box lost its tooltip"
        assert "Ctrl+F" in tip.text,             "the search box does not advertise Ctrl+F: " + tip.text
    """)


def test_the_wheel_does_not_scroll_the_page_behind_an_open_dropdown():
    run_gui("""
        import fake_tk
        scrolled = []
        app._wheel._resolve = lambda w: ("native", type("T", (), {
            "yview_scroll": lambda self, *a: scrolled.append(a)})())

        event = type("E", (), {"delta": -120, "num": None, "widget": None,
                               "x_root": 10, "y_root": 10})()
        fake_tk.GRAB[0] = None
        app._wheel._on_wheel(event)
        assert scrolled, "the wheel must still scroll when nothing is grabbed"

        scrolled.clear()
        fake_tk.GRAB[0] = object()          # a combobox popdown is open
        app._wheel._on_wheel(event)
        assert not scrolled, "the page must not move under an open dropdown"
        fake_tk.GRAB[0] = None
    """)


def test_the_window_is_capped_and_cannot_be_maximised():
    run_gui("""
        maximum = app.root.kw.get("maxsize")
        assert maximum and maximum[0] > 0 and maximum[1] > 0, maximum
        screen = (app.root.winfo_screenwidth(), app.root.winfo_screenheight())
        assert maximum[0] <= screen[0] and maximum[1] <= screen[1], maximum
        assert "zoomed" not in app.ui.data
    """)


def test_a_target_that_matches_nothing_says_so_on_the_page():
    """A run in which nothing broke looks exactly like a run in which it held up.

    ``_refresh_target_verdict`` only records the verdict on the APPLIED target;
    the banner itself is put on screen by the main thread (``_tick`` ->
    ``_drain_target_warning``).
    """
    run_gui("""
        from beantester.settings import apply_targeting

        apply_targeting(app.engine, "definitely-no-such-process", announce=False)
        app.session.applied_target = "definitely-no-such-process"
        app._refresh_target_verdict()
        app._drain_target_warning()          # what _tick() does on the main thread
        assert app.target_warning.kw.get("text") == bnt.T("fields.target_no_match")
        assert app.target_warning.winfo_ismapped()

        apply_targeting(app.engine, "", announce=False)
        app.session.applied_target = ""
        app._refresh_target_verdict()
        app._drain_target_warning()
        assert app.target_warning.kw.get("text") == ""
        assert not app.target_warning.winfo_ismapped()
    """)


def test_a_call_scope_that_meets_no_call_says_so_in_its_card():
    """A call scope with no call impairs nothing, and said nothing about it.

    The synthetic packets are zeros, so no part of a call ever passes: the line is
    up for the whole run. Once a ticked part has passed it goes, and it goes with
    the session. Without a call scope there is no line at all. Driven through the
    tick, which refreshes the page on screen - the Control page here."""
    run_gui("""
        from beantester.synthetic import SyntheticDivert

        real_start = app.engine.start
        app.engine.start = (lambda filt, divert=None, duration=0, **kw:
                            real_start(filt, divert=SyntheticDivert(seed=3),
                                       duration=duration))
        note = bnt.T("fields.call_no_match")
        page = app.pages["control"]
        assert app.current_page() is page

        app.session.start(); app.session.wait_until_settled()
        app._tick()
        line = page._call_note
        assert line.kw.get("text") == "", "a line with no call scope"
        assert not line.winfo_ismapped()
        app.session.stop(); app.session.wait_until_settled()

        app.vars["call_checks"].set(True)
        app.session.start(); app.session.wait_until_settled()
        app._tick()
        assert line.kw.get("text") == note, line.kw
        assert line.winfo_ismapped()

        app.engine.core.call_met = True      # what a check in scope does
        app._tick()
        assert line.kw.get("text") == "", line.kw
        assert not line.winfo_ismapped()

        app.engine.core.call_met = False
        app._tick()
        assert line.kw.get("text") == note
        app.session.stop(); app.session.wait_until_settled()
        app._tick()
        assert line.kw.get("text") == "", "the line outlived the session"
        assert not line.winfo_ismapped()
    """)


def test_a_target_that_cannot_be_used_says_everything_is_impaired():
    """The banner used to say the OPPOSITE of the truth here.

    A target that was applied but could not be used - no psutil, an expression
    that narrows nothing, a regex refused at apply time - leaves the engine with
    no targeting at all, so EVERY connection in the filter is impaired. The banner
    said "traffic is NOT being impaired". Both ways in (START and "Apply
    changes") are covered, and the banner goes away with the session.
    """
    run_gui("""
        from beantester.synthetic import SyntheticDivert

        def no_psutil(matcher):
            raise ImportError("psutil is not installed")

        app.engine.target_for = no_psutil
        real_start = app.engine.start
        app.engine.start = (lambda filt, divert=None, duration=0, **kw:
                            real_start(filt, divert=SyntheticDivert(seed=3),
                                       duration=duration))
        everything = bnt.T("fields.target_all_traffic")

        app.vars["target"].set("chrome.exe")
        app.session.start(); app.session.wait_until_settled()
        assert app.running and app.engine.targeting() is None
        app._tick(); app._tick()     # verdict, then render
        assert app._pending_target_warning == everything, app._pending_target_warning
        assert app.target_warning.kw.get("text") == everything

        app.vars["target"].set("")                  # applied: nothing was aimed at
        app.apply_if_running()
        app._tick(); app._tick()     # verdict, then render
        assert app._pending_target_warning == "", app._pending_target_warning

        app.vars["target"].set("firefox.exe")       # applied again, same failure
        app.apply_if_running()
        app._tick(); app._tick()     # verdict, then render
        assert app._pending_target_warning == everything, app._pending_target_warning

        app.session.stop(); app.session.wait_until_settled()
        app._tick(); app._tick()     # verdict, then render
        assert app._pending_target_warning == "", "the banner outlived the session"
        assert not app.target_warning.winfo_ismapped()
    """, allow_faults=("psutil is not installed",))


def test_start_only_fields_are_locked_while_a_session_runs():
    """EVERY field the registry marks start_only greys out mid-session, on
    whichever surface renders it.

    This used to name ``duration`` and the filter combobox by hand, which made it
    a test of two EXAMPLES rather than of the rule (convention 16's mistake, and
    PROJECT_NOTES rule 2.6: one value, several consumers, a guard on one of them).
    ``narrow_filter`` was added to the registry later, landed on the Settings
    window's own ControlForm, and stayed clickable for an entire session whenever
    that window was open before START - with this test green throughout. Deriving
    the list from FIELD_DEFS means the fourth start_only field cannot repeat it.

    The window is opened BEFORE the session starts on purpose: that is the order
    that was broken. Opened after, the build path already read the registry.
    """
    run_gui("""
        from beantester.fields import CHOICE, FIELD_DEFS, FIELDS, SECTIONS

        surface_of = {key: sec.surface for sec in SECTIONS for key in sec.fields}
        start_only = [f.key for f in FIELD_DEFS if f.start_only]
        assert start_only, "no start_only field in the registry - the rule lost its subject"

        app.open_window("settings")
        settings_form = app.windows._open["settings"].form

        def widget(key):
            # the traffic filter is a CHOICE and belongs to App, not to a form
            if FIELDS[key].kind == CHOICE:
                return app.filter_cb
            form = settings_form if surface_of[key] == "settings" else app.form
            return form.entries[key]

        for key in start_only:
            assert widget(key).kw.get("state") in (None, "normal", "readonly"), key

        app.running = True
        app._sync_running_ui()
        for key in start_only:
            assert widget(key).kw.get("state") == "disabled", (
                key + " stayed editable while a session was running")

        app.running = False
        app._sync_running_ui()
        for key in start_only:
            expected = ("readonly" if FIELDS[key].kind == CHOICE
                        else "normal")
            assert widget(key).kw.get("state") == expected, key
    """)


def test_the_scenario_controls_lock_while_a_session_runs():
    """External review P2-17, owner decisions D-6 and D-29.

    Load and Clear changed the label and the log mid-session while the timeline
    started at START went on unchanged, and Loop is read at START only. They lock
    with the START-only fields, and the section's note says why - a disabled
    button cannot explain itself.
    """
    run_gui("""
        from beantester.i18n import T

        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)

        texts = {T("buttons.load_scenario"), T("buttons.clear"), T("fields.loop")}
        body = app.form.sections["repro"].body
        controls = [w for w in descendants(body) if w.kw.get("text") in texts]
        assert len(controls) == 3, [w.kw.get("text") for w in descendants(body)]
        note = app.form.notes["repro"]

        app.running = True
        app._sync_running_ui()
        assert [w.kw.get("state") for w in controls] == ["disabled"] * 3, controls
        assert note.kw.get("text") == T("fields.locked_running"), note.kw

        app.running = False
        app._sync_running_ui()
        assert [w.kw.get("state") for w in controls] == ["normal"] * 3, controls
        assert not note.kw.get("text"), note.kw
    """)


def test_a_column_switch_keeps_the_filter_the_lock_and_the_labels():
    """External review P2-16a, b, d.

    Crossing the one/two-column width rebuilds the form, and the widgets the App
    keeps in step came back as new: the filter the user had picked reverted to
    the previous one (and START captured that), the filter was editable
    mid-session, the scenario label said "no scenario" with one loaded, and
    "Delete" came back live for a built-in preset.
    """
    run_gui("""
        from types import SimpleNamespace
        from beantester.filters import i18n_key_for
        from beantester.i18n import T

        def switch_columns():
            app.form.set_columns(3 - app.form.columns)

        app.vars["filter"].set(T(i18n_key_for("out")))
        app.form._on_choice(SimpleNamespace(widget=app.filter_cb))
        switch_columns()
        assert app._filter_cli_key() == "out", app._filter_cli_key()

        app._scenario_name = "Scenario: mine.json"
        app._update_scenario_label()
        assert app.btn_delete_profile.kw.get("state") == "disabled", "a preset to start with"
        switch_columns()
        assert app.scenario_lbl.kw.get("text") == "Scenario: mine.json", app.scenario_lbl.kw
        assert app.btn_delete_profile.kw.get("state") == "disabled", app.btn_delete_profile.kw

        app.running = True
        app._sync_running_ui()
        switch_columns()
        assert app.filter_cb.kw.get("state") == "disabled", app.filter_cb.kw
        app.running = False
        app._sync_running_ui()
    """)


def test_long_notes_wrap_instead_of_being_cut():
    """The "all captured connections" note was clipped at the frame edge."""
    run_gui("""
        page = app.pages["connections"]
        notes = [w for w in page.frame.winfo_children()
                 if w.kw.get("text") == bnt.T("conns.scope_note")]
        assert notes, "the scope note is missing"
        wrap = notes[0].kw.get("wraplength")
        assert wrap and wrap > 0, notes[0].kw
        assert wrap <= notes[0].master.winfo_width(), (wrap, notes[0].master.winfo_width())
    """)


# The instrument of the test below: every ``bind_wraplength`` call from here on is
# recorded with the line that made it, and ``across`` / ``inner`` read the margins a
# label is placed in - Tk's padx and its container's ttk padding - as pixels.
_RECORD_WRAPPING_LABELS = """
        import os
        import traceback
        from beantester.gui import labels

        built = []
        plain = labels.bind_wraplength

        def recording(label, container=None, pad=16):
            # Named by the line that built it, the first one outside gui/labels.py.
            where = next(f"{os.path.basename(frame.filename)}:{frame.lineno}"
                         for frame in reversed(traceback.extract_stack()[:-1])
                         if os.path.basename(frame.filename) != "labels.py")
            built.append((label, container, pad, where))
            return plain(label, container, pad)

        labels.bind_wraplength = recording

        def across(value):
            # Tk's padx: one number for both sides, or a (left, right) pair.
            if isinstance(value, (tuple, list)):
                return sum(int(v) for v in value)
            return 2 * int(value or 0)

        def inner(holder):
            # ttk's padding: left [top [right [bottom]]], right defaulting to left.
            value = holder.kw.get("padding") if holder is not None else None
            if value in (None, ""):
                return 0
            parts = [int(v) for v in (str(value).split() if isinstance(value, str) else
                                      value if isinstance(value, (tuple, list)) else [value])]
            return parts[0] + (parts[2] if len(parts) > 2 else parts[0])
"""


@pytest.mark.parametrize("dpi", [96.0, 168.0], ids=["100%", "175%"])
def test_every_wrapping_label_wraps_inside_its_own_margins(dpi):
    """A wrapping label wraps at its container's width minus ``pad``, so ``pad`` has to
    cover the margins it is packed with, and the label's own padding on top.

    The test above asks only "narrower than the container", which a label packed with
    ``padx=space("page")`` passes while it is cut: the default pad of 16 is less than
    its two 10 px margins. That shipped on the Tools tab - every tool's status line and
    the notes under the buttons - and real Tk measured it on Linux, where the Polish
    note under "Clean up the driver" lost the last 1-3 px of a full line. Every
    wrapping label the window builds is checked here, so a new one packed on a page
    margin without ``PAGE_WRAP_PAD`` fails in this test, not on a screen.

    What is compared is what Tk is told - the container's width less the label's
    wraplength - at 175 % too: a pad scaled as one sum was a pixel short there of the
    margins, each scaled on its own (42 px against 18 + 18 + 7). And the labels packed
    only while they say something - every error line, the "matches nothing" banner,
    the narrowing verdict - are made to say it first, each through its own path:
    unplaced, they were skipped, and two of them still had the default pad.
    """
    run_gui(_RECORD_WRAPPING_LABELS + """
        from beantester.fields import FIELDS
        from beantester.gui.form import SECTION_BY_ID, VALIDATED_KINDS
        from beantester.gui.prefs import PREFS_BY_KEY
        from beantester.gui.scaling import scaled
        from beantester.gui.theme import SPACE

        app._build_ui()
        from beantester.gui.toolbox import TOOLS
        for tool in TOOLS:                  # a tool's panel is built on its first view
            app.pages["tools"].select(tool.id)
        for window in ("settings", "about"):    # the windows with wrapping prose
            assert app.open_window(window) is not None, window
        settings = app.open_window("settings")

        # The narrowing verdict first: an invalid destination below takes it away.
        app.vars["narrow_filter"].set(True)
        settings._sync_scope_status()
        app.set_target_warning("matches nothing")
        from beantester.gui.labels import show_banner
        show_banner(app.pages["control"]._call_note, "nothing ticked has passed", "test")
        # Every section's error line, on the Control page and in Settings: its switch
        # on, and a broken pattern, which every kind of validated field refuses ("((" is
        # a process name, "-1" a seed).
        for form in (app.form, settings.form):
            for section_id in form.errors:
                if section_id in app.toggles:
                    app.toggles[section_id].set(True)
                for key in SECTION_BY_ID[section_id].fields:
                    if FIELDS[key].kind in VALIDATED_KINDS:
                        app.vars[key].set("re:(")
            form.validate_all()
        for _error, keys in settings._pref_errors.values():
            settings._pref_vars[keys[0]].set("x")
            settings._on_pref_number(PREFS_BY_KEY[keys[0]])
        # The shortcut cards' refusal line, under the window's and the global card.
        for rows in (settings.shortcut_rows, settings.global_rows):
            rows._say("Ctrl+C is already taken: it copies, cuts, pastes or undoes text.")
        # The AI assistants card's line for a switch change that was not saved.
        settings.assistant_rows._say("The change was not saved: disk full.")
        # ...and its line on whether assistants can run their tests in this window.
        settings.assistant_rows._say("Another window takes the AI assistants' tests.",
                                     settings.assistant_rows.reach)

        squeezed, unplaced, checked = [], [], 0
        for label, container, pad, where in built:
            if not label.winfo_exists():
                continue
            placed = label.__dict__.get("pack_info") or label.__dict__.get("grid_info")
            if not placed:
                unplaced.append(where)
                continue
            holder = container if container is not None else label.master
            # Only the container the label is placed in is measured here: a label
            # wrapped to the width of another widget answers to that widget's layout.
            if holder is not label.master:
                continue
            reserved = holder.winfo_width() - int(label.kw["wraplength"])
            needs = across(placed.get("padx", 0)) + inner(holder) + scaled(SPACE["tight"])
            if reserved < needs:
                squeezed.append(f"{where}: {reserved} px kept off the wrap, its margins "
                                f"and padding {needs} px")
            checked += 1
        assert scaled(100) == round({dpi} / 96 * 100), scaled(100)
        assert not unplaced, ("never shown, so never checked - show it above: "
                              + ", ".join(sorted(set(unplaced))))
        assert checked > 40, f"only {checked} wrapping label(s) checked"
        assert not squeezed, "\\n".join(sorted(set(squeezed)))
    """.replace("{dpi}", str(dpi)), dpi=dpi)


def test_the_ui_rebuild_does_not_pile_up_configure_handlers_on_the_root():
    """`_build_ui` runs on every language switch, and the root window outlives it.

    It used to bind `<Configure>` on the root each time - once for
    `_on_root_configure`, and once more for every banner built with
    `wrapping_label(root, ...)` - all with `add="+"` and nothing to remove them. So
    the handlers multiplied one per rebuild: measured 2 after the first build, 8
    after three language switches. Each is cheap, but it is O(rebuilds) work on
    every resize, forever. The handler is now bound once in __init__, and the
    banners wrap through it instead of self-binding, so the count is fixed at one.
    """
    run_gui("""
        def configure_handlers():
            return root.bindings.get("<Configure>", [])

        assert len(configure_handlers()) == 1, configure_handlers()

        for _ in range(4):                       # what four language switches do
            app._lang = "en" if app._lang == "pl" else "pl"
            app._build_ui()

        assert len(configure_handlers()) == 1, (
            "the rebuild leaked a <Configure> handler onto the root", configure_handlers())

        # ...and the banner still wraps: the leak was closed by folding it into the
        # single handler, not by dropping the wrapping. Assert the width-derived
        # value, not just "truthy" - a banner keeps its initial build-time
        # wraplength, so only checking for one would pass even if the fold were gone.
        from beantester.gui.scaling import scaled
        app.engine_warning.config(text="a long overflow warning that has to wrap")
        app._on_root_configure()
        assert app.engine_warning.kw.get("wraplength") == root.winfo_width() - scaled(28), (
            app.engine_warning.kw.get("wraplength"), root.winfo_width())
    """)


def test_a_resize_after_the_label_is_gone_is_not_a_crash():
    """``wrapping_label`` binds <Configure> on the CONTAINER, not on the label.

    The container routinely outlives the label - the two banners at app.py:395 and
    :403 hang off the root window itself, and every ``_build_ui`` rebuild destroys
    the labels and leaves their handlers behind. Nothing unbinds them, so the next
    resize called ``configure`` on a destroyed widget: TclError("invalid command
    name .!label"), recorded once per dead handler, and one more handler added per
    rebuild.
    """
    run_gui("""
        import tkinter as tk
        from beantester import crashlog
        from beantester.gui.labels import wrapping_label

        recorded = []
        crashlog.record = lambda exc, **kw: recorded.append(
            (type(exc).__name__, kw.get("subsystem")))

        holder = tk.Frame(app.root)
        label = wrapping_label(holder, "a note long enough to wrap")
        assert label.kw.get("wraplength"), "the label must wrap while it lives"

        handlers = holder.bindings.get("<Configure>") or []
        assert handlers, "wrapping_label must listen on its container"

        label.destroy()
        for handler in handlers:                    # the resize still arrives
            handler(type("Event", (), {"width": 500})())

        assert [r for r in recorded if r[1] == "gui.labels"] == [], recorded
    """)


def test_the_connection_table_has_no_stretch_columns():
    """A stretch column is recomputed by ttk and snaps back after a drag."""
    run_gui("""
        table = app.pages["connections"].table
        for col in table.columns:
            assert table.tree.cols[col].get("stretch") is False, col
    """)


def test_the_header_never_clips_a_page_button():
    """At 1366x768 - the minimum resolution this tool documents - the Polish
    "Wesprzyj projekt" rendered as "Wesp".

    Tk's pack hands the LAST widget packed whatever space is left, and the page
    buttons are last, so one of them is what gets cut off. English "Donate" fits,
    which is exactly why no test caught it: the bug only exists in the language
    most of the users speak. The author line - the only decorative thing in the
    header - gives way instead.

    BOTH buttons are checked, one at a time. With GitHub added it is GitHub that
    is packed last, and MEASURED on real Tk at the minimum window (620 px) it was
    cut to 8 px in English while the author line stayed - the check had only ever
    looked at Donate.
    """
    run_gui("""
        from beantester.gui.header import fit
        donate, github = app.link_btns
        header = donate.master

        # the fake tkinter reports fixed sizes, so state the situation outright:
        # a button that ASKS for 143 px and is only GIVEN 64 is a button with its
        # text cut off - which is exactly what "Wesprzyj projekt" -> "Wesp" was.
        for button in (donate, github):
            button.winfo_reqwidth = lambda: 143
            button.winfo_width = lambda: 143
        for cut in (donate, github):
            cut.winfo_width = lambda: 64
            app.author_shown = True
            fit(app, header, 762)
            assert not app.author_shown, (
                "the author line must give way, not " + cut.kw["text"])
            cut.winfo_width = lambda: 143

        # Once the buttons are whole again it comes back when the room the header
        # does not ASK for holds it. Real-Tk numbers at 760 px, English: with the
        # line hidden the header asks 560 of its 732 px and the line is 115 - it
        # fits. The old rule summed every child's request, the hidden line's too,
        # and then wanted its width again on top, so it never came back.
        for button in (donate, github):
            button.winfo_reqwidth = lambda: 103
            button.winfo_width = lambda: 103
        for child in header.winfo_children():
            if child not in (app.author_label, donate, github):
                child.winfo_reqwidth = lambda: 105      # title, status, gear
        app.author_label.winfo_reqwidth = lambda: 115
        header.winfo_reqwidth = lambda: 560
        fit(app, header, 600)
        assert not app.author_shown, "no room for it at 600 px - it stays hidden"
        fit(app, header, 732)
        assert app.author_shown, "the author line must return when it fits"
    """)


def test_a_page_button_opens_its_page_and_the_log_says_whether_it_did():
    """Donate and GitHub: one click, one page, one log line that tells the truth.

    ``webbrowser`` is replaced - nothing here opens a real browser. On Windows it
    does not raise when the browser fails to start, it returns False (it catches
    ``os.startfile``'s OSError itself), and the log used to say "Support page
    opened" anyway. A False now reads "could not open the browser" with the
    address, and a raise is an error line - never a success.
    """
    run_gui("""
        import webbrowser
        from beantester.appinfo import REPO_URL, SUPPORT_URL

        opened, answer = [], [True]

        def fake_open(url):
            opened.append(url)
            return answer[0]

        def last_line():
            app._logview.drain()
            return app._log_lines[-1]

        webbrowser.open_new_tab = fake_open
        donate, github = app.link_btns
        assert donate.kw["text"] == bnt.T("buttons.donate"), donate.kw
        assert github.kw["text"] == bnt.T("buttons.github"), github.kw

        github.kw["command"]()
        assert opened == [REPO_URL], opened
        assert last_line().endswith(bnt.T("log.github_opened") + ": " + REPO_URL), last_line()
        donate.kw["command"]()
        assert opened[-1] == SUPPORT_URL, opened
        assert last_line().endswith(bnt.T("log.donate_opened") + ": " + SUPPORT_URL)

        answer[0] = False                       # no browser started
        github.kw["command"]()
        assert last_line().endswith(bnt.T("log.page_not_opened") + ": " + REPO_URL), (
            "a browser that did not open must not be reported as opened: " + last_line())

        def broken(url):
            raise OSError("no handler for https")

        webbrowser.open_new_tab = broken
        donate.kw["command"]()
        # the same sentence and the address - the raw exception goes to crashlog only
        assert last_line().endswith(bnt.T("log.page_not_opened") + ": " + SUPPORT_URL), (
            last_line())
        assert "no handler for https" not in last_line(), last_line()
    """, allow_faults=("no handler for https",))


def test_the_about_window_carries_both_page_buttons():
    """The About window has Donate AND GitHub, with the same pages as the header."""
    run_gui("""
        import webbrowser
        from beantester.appinfo import REPO_URL, SUPPORT_URL

        opened = []
        webbrowser.open_new_tab = lambda url: opened.append(url) or True
        panel = app.open_window("about")

        def buttons(widget, found):
            for child in widget.winfo_children():
                if child.kw.get("style") in ("Donate.TButton", "GitHub.TButton"):
                    found.append(child)
                buttons(child, found)
            return found

        found = buttons(panel.body, [])
        texts = [b.kw["text"] for b in found]
        assert texts == [bnt.T("buttons.donate"), bnt.T("buttons.github")], texts
        for button in found:
            button.kw["command"]()
        assert opened == [SUPPORT_URL, REPO_URL], opened
    """)


def test_the_queue_overflow_banner_is_actually_in_the_layout():
    """A banner that is not packed is not a warning.

    The first version packed it with ``before=self.nb`` - but the notebook lives
    inside its own holder, so it is not a sibling of the banner and pack() refuses.
    Wrapped in ``crashlog.quiet``, that refusal was silent: the widget existed, it
    had the text, ``winfo_ismapped()`` even said yes, and it drew NOTHING. Only
    rendering the window showed it. So the test is not "is there a label" - it is
    "is the label in the geometry manager's list".
    """
    run_gui("""
        # the tool is dropping the user's own packets
        app.engine.st["drop_overflow"] = 500
        app._sample()                  # the tick's snapshot, read by the banner
        app._drain_engine_warning()

        assert app.engine_warning.kw.get("text") == bnt.T("warn.queue_overflow")
        slaves = app.root.pack_slaves()
        assert app.engine_warning in slaves, (
            "the banner is not in the layout - it will render as nothing")

        # and it goes away again when the numbers are clean
        app.engine.st["drop_overflow"] = 0
        app._sample()                  # the tick's snapshot, read by the banner
        app._drain_engine_warning()
        assert app.engine_warning not in app.root.pack_slaves()
        assert app.engine_warning.kw.get("text") == ""
    """)


def test_a_linux_window_shows_what_the_driver_let_past_or_dropped():
    """eBPFDivert counts what an overloaded session did (``capture_backend``): packets
    let PAST the tool unimpaired, and packets the driver dropped. MEASURED on Linux: a
    session told to drop everything said 100% while a third of the traffic arrived. On
    the Linux backend the Statistics grid has both counters, each cell shows its count
    as the tick refreshes the grid, and the banner says each; the Windows grid has
    neither (``test_the_counters_tab_copies...`` counts it). The cells once sat at "0"
    beside a banner saying packets went around the tool: the refresh kept its own list."""
    run_gui("""
        from beantester import capture_backend
        from beantester.gui.pages import stats
        capture_backend._CURRENT = capture_backend._EBPFDIVERT
        app._build_ui()
        page = app.pages["statistics"]
        keys = [key for key, *_rest in page.cells]
        assert keys[-2:] == list(capture_backend.OVERLOAD_STATS), keys
        assert len(page.cells) == len(stats.CELLS) + 2
        for key in capture_backend.OVERLOAD_STATS:
            assert key in page.stat_labels, key

        for counter, banner in (("kernel_bypassed", "warn.ebpf_bypassed"),
                                ("driver_dropped", "warn.ebpf_driver_dropped")):
            setattr(app.engine._driver_wait, "bypassed" if counter == "kernel_bypassed"
                    else "dropped", 9)
            app._sample()
            app._drain_engine_warning()
            assert app.engine_warning.kw.get("text") == bnt.T(banner), (counter, app.engine_warning.kw)
            assert app.engine_warning in app.root.pack_slaves()
            page.refresh_counters()
            assert page.stat_labels[counter].cget("text") == "9", (
                counter, page.stat_labels[counter].cget("text"))
            assert bnt.T("stats." + counter) + ": 9" in page.live_text(), page.live_text()
            app.engine._driver_wait.bypassed = app.engine._driver_wait.dropped = 0
            app._sample()
            app._drain_engine_warning()
            assert app.engine_warning.kw.get("text") == "", counter
            page.refresh_counters()
            assert page.stat_labels[counter].cget("text") == "0", counter
    """)


def test_the_banner_also_fires_when_the_tool_cannot_re_inject():
    """A failed injection loses the user's packets exactly as an overflow does,
    so it has to be as loud. Overflow keeps precedence: it is the one the user
    can act on by lowering the latency or the rate."""
    run_gui("""
        app.engine.st["drop_send"] = 12
        app._sample()                  # the tick's snapshot, read by the banner
        app._drain_engine_warning()
        assert app.engine_warning.kw.get("text") == bnt.T("warn.send_failed")
        assert app.engine_warning in app.root.pack_slaves(), (
            "the banner is not in the layout - it will render as nothing")

        # both at once: the overflow message wins, and neither is silent
        app.engine.st["drop_overflow"] = 3
        app._sample()                  # the tick's snapshot, read by the banner
        app._drain_engine_warning()
        assert app.engine_warning.kw.get("text") == bnt.T("warn.queue_overflow")

        app.engine.st["drop_overflow"] = 0
        app.engine.st["drop_send"] = 0
        app._sample()                  # the tick's snapshot, read by the banner
        app._drain_engine_warning()
        assert app.engine_warning.kw.get("text") == ""
    """)


def test_the_statistics_copy_menu_is_dark_like_every_other_context_menu():
    """It came up WHITE in the middle of a dark program - reported from a running
    build, 2026-08-19.

    ttk styles do not reach a classic ``tk.Menu``: on Windows it is a native Win32
    popup, so it keeps the system colours unless something configures it. The
    connection table wraps its menu in ``theme.style_menu``; this one was built
    bare. Nothing could go red over it, because the fake tkinter records colours
    and never renders them - which is why the rule guard in
    ``test_repo_conventions.py`` was added beside this test rather than instead
    of it: this one proves THIS menu is dark, that one proves the next menu
    somebody adds cannot repeat the mistake.
    """
    run_gui("""
        from beantester.gui.theme import ACC, BG2, FG
        page = app.pages["statistics"]
        menu = page._copy_menu()
        assert menu.cget("background") == BG2, menu.kw
        assert menu.cget("foreground") == FG, menu.kw
        assert menu.cget("activebackground") == ACC, menu.kw
        # the cached menu is the SAME object on the second call, so a second
        # right-click cannot get an unstyled one
        assert page._copy_menu() is menu
    """)


def test_an_entry_a_row_cannot_use_is_coloured_inert_not_disabled():
    """Entries a row cannot use read BLURRED on Windows - seen on a running build,
    2026-09-24, in the Sockets and Port check menus.

    Tk draws a disabled menu label first in the system's white 3-D highlight, one
    pixel down and right, and no option turns that off. So the entry stays
    "normal" and only its colours say it is inert - and going back to usable has
    to hand EVERY one of those colours back to the menu, or an entry greyed out
    once stays grey on the next row that can use it. What this cannot see is the
    drawing itself (the fake tkinter never renders); that was checked with a probe
    on real Tk 9.0 and 8.6.
    """
    run_gui("""
        from beantester.gui.theme import (DIS_FG, MENU_ENTRY_INERT,
                                          set_menu_entry_available)
        menu = app.pages["connections"].menu
        set_menu_entry_available(menu, 4, False)
        inert = menu.entry_states[4]
        assert "state" not in inert, inert
        assert inert["foreground"] == DIS_FG, inert
        assert inert["activeforeground"] == DIS_FG, inert
        set_menu_entry_available(menu, 4, True)
        live = menu.entry_states[4]
        assert live == dict.fromkeys(MENU_ENTRY_INERT, ""), live
    """)


def test_a_long_log_line_can_be_read_to_its_end():
    """UX audit 2026-11-13 (UX-GUI-002): the log at the bottom of the window cut
    every line at its right edge, with no horizontal bar and no way to reach the
    rest - and some warnings, errors and the paths of saved files are said nowhere
    else. It wraps at word boundaries; trimming still counts LOGICAL lines."""
    run_gui("""
        assert app.log_box.kw.get("wrap") == "word", app.log_box.kw.get("wrap")
    """)


def test_a_number_keeps_its_width_on_a_row_of_its_own():
    """"Buffer" has a row of its own (its hint needs the room) and its box stretched
    across the whole card, while every other number is short (UX audit 2026-11-13,
    UX-GUI-017). An expression on a row of its own still grows with it."""
    run_gui("""
        buffer, target = app.form.entries["buffer"], app.form.entries["target"]
        assert buffer.pack_info.get("expand") is False, buffer.pack_info
        assert target.pack_info.get("expand") is True, target.pack_info
    """)


def test_the_strip_at_the_top_holds_three_lines_of_its_text():
    """During a session the strip says what runs AND what waits - two sentences,
    which took both of its two lines at 1441 px and lost the second one in a
    narrower window (UX audit 2026-11-13, UX-GUI-004). Still a fixed height, so
    typing never makes the page jump."""
    run_gui("""
        from beantester.gui import summary_strip
        from beantester.gui.scaling import line_height
        from beantester.gui.theme import space
        want = line_height() * summary_strip.STRIP_LINES + space("tight")
        assert summary_strip.STRIP_LINES == 3
        assert app.summary_holder.kw.get("height") == want, app.summary_holder.kw
    """)


def test_a_strip_text_longer_than_the_strip_ends_with_an_ellipsis_and_the_bubble_has_it_all():
    """Every impairment, asymmetry and a target with an edit waiting took six lines
    at the window's smallest width, and the strip showed three: the sentence that
    says what waits was gone, with nothing saying so (real Tk, 2026-11-13)."""
    run_gui("""
        import math
        from beantester.gui import summary_strip
        from beantester.gui.scaling import line_height
        from beantester.gui.tooltip import tooltip_text
        label = app.summary
        per_line = 60                                   # characters a line holds here
        label.winfo_reqheight = lambda: line_height() * max(
            1, math.ceil(len(str(label.cget("text"))) / per_line))
        limit = per_line * summary_strip.STRIP_LINES
        explain = tooltip_text("tips.summary")

        whole = " ".join("word%03d" % n for n in range(60))      # 479 characters
        app._summary_text = whole
        summary_strip.fit(app)
        shown = str(label.cget("text"))
        assert shown.endswith(summary_strip.ELLIPSIS), shown
        kept = shown[:-1]
        assert whole.startswith(kept + " "), "cut at a word: " + shown
        assert len(shown) <= limit < len(kept) + len(" word000") + 1, (len(shown), limit)
        assert label._bnt_tooltip.text == whole + "\\n\\n" + explain, label._bnt_tooltip.text

        app._summary_text = "Preview: +100 ms of ping."    # fits: as it is, bubble as before
        summary_strip.fit(app)
        assert label.cget("text") == app._summary_text, label.cget("text")
        assert label._bnt_tooltip.text == explain, label._bnt_tooltip.text
    """)
