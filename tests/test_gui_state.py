"""GUI state that must survive a rebuild, and the no-auto-apply rule.

The language switch destroys and rebuilds every widget. It used to rebuild them
from scratch: a running session came back showing "START" / "Stopped" with the
traffic filter unlocked, and a loaded scenario silently disappeared from the UI
while still being scheduled. Nothing covered that - hence this file.
"""
import pytest

from gui_harness import run_gui


def test_a_damaged_language_file_is_said_and_the_window_keeps_its_language():
    """The file is read when its language is picked, so that is when its damage shows.
    The window, the list and the remembered choice stay with the language there was."""
    run_gui("""
        import os, shutil, tempfile
        import beantester.gui.dialogs as dialogs
        from beantester import i18n
        from fakes import LANG_DIR

        shown = []
        dialogs.show_error = lambda parent, title, message: shown.append((parent, message))
        folder = tempfile.mkdtemp()
        for name in ("en.json", "pl.json"):
            shutil.copy(os.path.join(LANG_DIR, name), folder)
        with open(os.path.join(LANG_DIR, "de.json"), "rb") as whole:
            with open(os.path.join(folder, "de.json"), "wb") as cut:
                cut.write(whole.read()[:5000])
        i18n.load_languages(folder)
        app._build_ui()
        assert "Deutsch" in app.lang_name2code, "its head is whole, so it is offered"

        app.ui.set("language", "pl")
        app.vars["loss"].set("7")
        app.open_window("settings")
        app.lang_var.set("Deutsch")
        app._switch_language()
        # over the window the list is in, or that one goes behind the main one
        assert shown == [(app.lang_cb.winfo_toplevel(),
                          bnt.translate("dialogs.language_damaged", "pl", name="Deutsch"))], shown
        assert shown[0][0] is not app.root
        assert (app._lang, app.lang_var.get(), app.ui.get("language")) == ("pl", "Polski", "pl")
        assert bnt.current_language() == "pl" and app.vars["loss"].get() == "7"

        app.lang_var.set("English")          # and the next choice is an ordinary one
        app._switch_language()
        assert len(shown) == 1 and app._lang == "en" == app.ui.get("language"), (shown, app._lang)

        app._lang = "de"                     # the language of the last run, damaged since
        app._build_ui()
        assert (app._lang, app.lang_var.get()) == ("en", "English"), (app._lang, app.lang_var.get())
        shutil.rmtree(folder)
    """)


def test_language_switch_keeps_running_state():
    run_gui("""
        app.running = True                      # pretend a session is live
        app._sync_running_ui()
        app.lang_var.set("English")
        app._switch_language()

        assert app.running is True
        assert app.btn_start.kw["text"] == bnt.T("buttons.stop"), app.btn_start.kw
        assert app.status.kw["text"] == bnt.T("app.status.running")
        assert app.status.kw["style"] == "Good.TLabel"
        # the title bar carries the RUNNING tag while a capture is live
        assert bnt.T("app.title.running") in app.root.kw["title"], app.root.kw
        # convention 7: the traffic filter is applied at start -> locked while running
        assert app.filter_cb.kw.get("state") == "disabled", app.filter_cb.kw

        app.running = False                     # stop -> title back to bare app name
        app._sync_running_ui()
        assert app.root.kw["title"] == bnt.APP_NAME, app.root.kw
    """)


def test_the_running_icon_lands_on_the_window_not_just_the_default():
    """The recording dot must reach the window the user is looking at.

    ``iconphoto(True, img)`` is Tk's ``-default``: the icon for toplevels created
    from then on. On Windows it lands on the window class, and the main window
    keeps the icon it owns from ``iconbitmap(bean.ico)`` - so the swap showed the
    dot on the next dialog opened and never on the title bar or the taskbar,
    which is exactly how the bug reached a release. Measured with WM_GETICON: the
    window's icon handle did not change at all until the ``False`` call was added.
    """
    run_gui("""
        app.root.kw["icons"] = []               # forget the startup icon calls
        app.running = True
        app._sync_running_ui()
        icons = app.root.kw["icons"]
        assert ("window", app._icon_running) in icons, icons
        assert ("default", app._icon_running) in icons, icons   # future toplevels

        app.root.kw["icons"] = []
        app.running = False
        app._sync_running_ui()
        icons = app.root.kw["icons"]
        assert ("window", app._icon_idle) in icons, icons
    """)


def test_language_switch_keeps_scenario_and_loop():
    run_gui("""
        import json, tempfile, os
        path = os.path.join(tempfile.mkdtemp(), "s.json")
        json.dump({"loop": True, "steps": [{"at": 0, "settings": {"loss": 5}}]},
                  open(path, "w"))
        import tkinter.filedialog as fd
        fd.askopenfilename = lambda *a, **k: path
        app.load_scenario()
        before = app.scenario_lbl.kw["text"]
        assert "s.json" in before

        app.lang_var.set("English")
        app._switch_language()
        assert app._scenario is not None
        assert "s.json" in app.scenario_lbl.kw["text"], app.scenario_lbl.kw
        assert app.loop_var.get() is True
    """)


def test_loading_a_scenario_says_what_its_steps_cannot_change():
    """External review P3-12: the GUI hears what the CLI hears, in the log."""
    run_gui("""
        import json, tempfile, os
        path = os.path.join(tempfile.mkdtemp(), "s.json")
        json.dump({"steps": [{"at": 0, "settings": {"loss": 5, "seed": 7}}]}, open(path, "w"))
        import tkinter.filedialog as fd
        fd.askopenfilename = lambda *a, **k: path
        app.load_scenario()
        app._logview.drain()
        # The exact sentence, in whatever language the app came up in.
        from beantester.i18n import translate
        warning = translate("log.scenario_step_cannot_change", None, step=1, field="seed")
        said = [line for line in app._log_lines if warning in line]
        assert said, (warning, app._log_lines[-3:])
        assert app._scenario is not None, "the file must still load"
    """)


def test_language_switch_keeps_page_sorting_and_filter():
    run_gui("""
        app.select_page("connections")
        app.conn_sort = {"col": "idle", "reverse": False}
        app.set_filter_cli_key("udp")
        app.lang_var.set("English")
        app._switch_language()

        assert app._page_id == "connections"
        assert app._filter_cli_key() == "udp"        # not reset by the rebuild
        assert app.pages["connections"].table.sort["col"] == "idle"
    """)


def test_preset_and_lan_do_not_auto_apply():
    """Nothing applies itself: the form fills, "Apply changes" pushes."""
    run_gui("""
        app.running = True
        app.session.applied_sig = app._signature(app._raw_settings())
        assert app._is_dirty() is False

        app.profile_var.set(bnt.T("presets.terrible"))
        app.load_selected_profile()
        assert float(app.loss_var.get()) == 10.0
        assert app._is_dirty() is True               # form differs from the engine
        assert app.engine.core.loss == 0.0           # ...and the engine was NOT touched

        app.session.applied_sig = app._signature(app._raw_settings())
        app.lan_var.set(True)
        app.on_form_changed()
        assert app._is_dirty() is True
        assert app.engine.core.lan_only is False     # LAN goes through Apply too
    """)


def test_apply_clears_the_dirty_flag():
    run_gui("""
        app.running = True
        app.session.applied_sig = app._signature(app._raw_settings())
        app.loss_var.set("7")
        app.on_form_changed()
        assert app._is_dirty() is True
        app.apply_if_running(announce=True)
        assert app._is_dirty() is False
        assert abs(app.engine.core.loss - 0.07) < 1e-9
    """)


def test_an_edit_made_while_start_is_under_way_is_not_marked_applied():
    """External review P3-24: the "applied" fingerprint was read when the start
    FINISHED (0.5-2 s after the click), so a value typed meanwhile counted as
    applied although the engine had started without it."""
    run_gui("""
        import threading
        loading = threading.Event()              # the driver load, held open
        app.engine.start = lambda filt, divert=None, duration=0, **kw: loading.wait(120)
        app.session.start()
        assert app.session.transition is not None, "the start must still be under way"
        app.loss_var.set("33")                   # typed while the driver loads
        loading.set()
        app.session.wait_until_settled()
        assert app.running is True
        assert app._is_dirty() is True, "the edit never reached the engine"
    """)


def test_apply_leaves_the_start_only_keys_as_start_gave_them():
    """External review P2-16c, owner decision D-7.

    Apply does not send the keys a session takes at START, and taking them from
    the form marked as applied a filter the engine never used. A config loaded
    mid-session can change them in the form: the form then stays "dirty" until
    the next START, which is the truth.
    """
    run_gui("""
        app.engine.start = lambda filt, divert=None, duration=0, **kw: None
        app.session.start(); app.session.wait_until_settled()
        start_filter = app._filter_cli_key()

        app.set_filter_cli_key("udp")            # what a "Load config" does to it
        app.loss_var.set("5")
        app.on_form_changed()
        app.apply_if_running()
        applied = dict(app.session.applied_sig)
        assert applied["filter"] == start_filter, applied["filter"]
        assert applied["loss"] == "5", applied["loss"]
        assert app._is_dirty() is True, "the form holds a filter the session is not using"

        app.set_filter_cli_key(start_filter)
        app.on_form_changed()
        assert app._is_dirty() is False, "the rest was applied"
    """)


def test_summary_prefix_tells_the_truth_about_the_session():
    """The strip used to say "Active:" even while the app was stopped."""
    run_gui("""
        app.loss_var.set("5")          # the form starts perfect: give it something to say
        app.on_form_changed()
        app._refresh_summary()
        assert app._summary_text.startswith(bnt.T("summary.prefix_preview")), app._summary_text

        app.running = True
        app.session.applied_sig = app._signature(app._raw_settings())
        app._form_changed = True
        app._refresh_summary()
        assert app._summary_text.startswith(bnt.T("summary.prefix")), app._summary_text

        app.loss_var.set("42")
        app.on_form_changed()
        app._refresh_summary()
        assert app._summary_text.startswith(bnt.T("summary.prefix_pending")), app._summary_text
    """)


def test_a_button_that_needs_a_session_is_off_without_one():
    """UX audit 2026-11-13 (UX-GUI-014, -016): with no session "Apply changes" and
    "Mark bug moment" only wrote "works after START" into the log; and the Events
    table was a blank rectangle that never said what would appear in it."""
    run_gui("""
        app.engine.start = lambda *a, **k: None
        stats = app.pages["statistics"]
        assert app.btn_apply.kw.get("state") == "disabled", app.btn_apply.kw
        stats.refresh_session()
        assert stats.mark_btn.kw.get("state") == "disabled", stats.mark_btn.kw

        app.session.start(); app.session.wait_until_settled()
        assert app.btn_apply.kw.get("state") == "normal", app.btn_apply.kw
        stats.refresh_session()
        assert stats.mark_btn.kw.get("state") == "normal", stats.mark_btn.kw

        app.session.stop(); app.session.wait_until_settled()
        assert app.btn_apply.kw.get("state") == "disabled", app.btn_apply.kw

        stats.refresh_events()
        note = stats.events._empty_note
        assert note is not None and note.kw.get("text") == bnt.T("tables.no_events_yet"), (
            note and note.kw)
    """)


def test_during_a_session_the_strip_says_what_runs_and_what_waits_apart():
    """UX audit 2026-11-13 (UX-GUI-004, -013): mid-session the strip read "Not
    applied yet: +200 ms ping, 10% loss" while +200 ms had run since START and only
    the 10% waited; stopped, it said "Active: no impairments", and it described
    values the form refused ("250% loss")."""
    run_gui("""
        app.engine.start = lambda *a, **k: None
        app.engine.is_running = lambda: True
        app.vars["latency"].set("200")
        app.session.start(); app.session.wait_until_settled()
        app._form_changed = True
        app._refresh_summary()
        active = bnt.T("summary.prefix") + bnt.T("summary.latency", v="200") + "."
        assert app._summary_text == active, app._summary_text

        app.vars["loss"].set("10")
        app.on_form_changed()
        app._refresh_summary()
        after = (bnt.T("summary.prefix_pending") + bnt.T("summary.latency", v="200") + ", "
                 + bnt.T("summary.loss", v="10") + ".")
        assert app._summary_text == active + " " + after, app._summary_text

        app.apply_if_running()
        app._refresh_summary()
        assert app._summary_text.startswith(bnt.T("summary.prefix")), app._summary_text
        assert bnt.T("summary.prefix_pending") not in app._summary_text, app._summary_text

        app.session.stop(); app.session.wait_until_settled()
        for key in ("latency", "loss"):
            app.vars[key].set("0")
        app.on_form_changed()
        app._refresh_summary()
        assert app._summary_text == bnt.T("summary.none_preview"), app._summary_text

        app.vars["loss"].set("250")
        app.form.validate_all()
        app.on_form_changed()
        app._refresh_summary()
        assert app._summary_text == (bnt.T("summary.none_preview") + " "
                                     + bnt.T("summary.skips_refused")), app._summary_text
    """)


def test_connection_row_feeds_the_targeting_fields():
    run_gui("""
        from beantester.gui.field_actions import target_process
        target_process(app, "chrome.exe")
        assert app.target_var.get() == "chrome.exe"
        s = app._settings_from_widgets()
        assert s["target"] == "chrome.exe"

        app.set_destination("10.0.0.7", "443")
        s = app._settings_from_widgets()
        assert s["dst_ip"] == "10.0.0.7" and s["dst_port"] == "443"
    """)


def test_the_target_from_a_row_means_that_program_only():
    """``host.exe`` as it stands also finds every ``svchost.exe``: the network of the
    system's own services was impaired with it. Told apart, and said in the log."""
    run_gui("""
        from beantester.gui import field_actions as rows
        real = rows.portmap.process_names
        rows.portmap.process_names = lambda: {4: "System", 8: "SvcHost.exe", 9: "host.exe", 10: None}
        rows._running = snapshot_of_programs
        said = lambda name: any(bnt.T("log.name_exact", name=name) in line for line in app._log_lines)

        rows.target_process(app, "chrome.exe")
        app._logview.drain()
        assert app.target_var.get() == "chrome.exe" and not said("chrome.exe")
        rows.target_process(app, "host.exe")
        app._logview.drain()
        assert app.target_var.get() == "re:^host" + chr(92) + ".exe$", app.target_var.get()
        assert said("host.exe"), app._log_lines[-3:]

        app.target_var.set("")
        for _ in range(2):
            rows.leave_process_alone(app, "render,worker")
        assert app.target_var.get() == "!re:^render" + chr(92) + ",worker$", app.target_var.get()
        target = bnt.parse_matcher(app._settings_from_widgets()["target"], bnt.KIND_PROCESS)
        assert not target.matches(1, "render,worker") and target.matches(1, "render")

        for nobody in ("", "?", None):
            rows.target_process(app, nobody)
        assert app.target_var.get().startswith("!re:"), "a row with no name changes nothing"
        rows.portmap.process_names = real
    """)


def test_a_row_action_and_a_rebuild_keep_a_number_as_it_was_typed():
    """"2,5" stays "2,5"; it used to come back as "0" (external review P1-7).

    Every road that re-reads the form hands its TEXT back to ``form.set_values``
    - a row action from a table, a language switch, "Reset layout" - and that
    formatted the text as a number: ``float("2,5")`` fails, so a loss the engine
    accepts as 2.5% was replaced by 0, and the next Apply sent 0. "inf" raised
    there instead, halfway: the target was written, while the dirty flag and the
    log line never came (NOWE-3-3).

    A value from a file is a number, and is still shown as one.
    """
    run_gui("""
        app.vars["loss"].set("2,5")
        app.vars["latency"].set("150,5")
        from beantester.gui.field_actions import target_process
        target_process(app, "chrome.exe")
        assert (app.vars["loss"].get(), app.vars["latency"].get()) == ("2,5", "150,5")
        assert app._settings_from_widgets()["loss"] == 2.5

        app.lang_var.set("English")
        app._switch_language()                 # rebuilds the form from its own text
        assert app.vars["loss"].get() == "2,5", app.vars["loss"].get()

        app.vars["loss"].set("inf")
        app._form_changed = False
        target_process(app, "firefox.exe")
        app._logview.drain()
        assert app._form_changed, "the row action stopped before on_form_changed"
        assert any("firefox.exe" in line for line in app._log_lines), app._log_lines[-3:]
        assert app.vars["loss"].get() == "inf"
        app._refresh_summary()                 # used to raise OverflowError
        assert "firefox.exe" in app._summary_text, app._summary_text

        app._settings_to_widgets(dict(bnt.DEFAULT_SETTINGS, loss=2.5, latency=100.0))
        assert (app.vars["loss"].get(), app.vars["latency"].get()) == ("2.5", "100")
    """)


def test_a_row_action_fills_the_form_and_does_not_reach_a_running_engine():
    """Convention 15 for the Connections context menu: nothing applies itself.

    The test above proves the FIELDS get the values. It says nothing about the
    engine, which is the half that matters: these actions are one click away from
    the running session, and "helpfully" pushing them straight through is the
    obvious future change that would break the rule while every test stayed green.
    Same shape as the preset and profile pickers, which have had this guard for
    longer, and same shape as the bug that made `narrow_filter` stay editable.

    So this asserts BOTH directions - untouched engine before Apply, changed
    engine after it - because only the pair distinguishes "did not apply" from
    "did not work at all".

    🔴 It TICKS. Until 2026-09-28 it did not, and the tick was exactly where the
    target field went to the engine without Apply - so this test stayed green
    while the rule it names was broken on every tick of every session.
    """
    run_gui("""
        app.running = True
        app.engine.start("both", divert=bnt.SyntheticDivert(gen_kbps=1))
        core = app.engine.core
        assert not core.target_active and not core.dst_active, "engine starts unaimed"

        from beantester.gui.field_actions import target_process
        target_process(app, "chrome.exe")
        app.set_destination("10.0.0.7", "443")
        assert app._form_changed, "the Apply button must light up instead"
        for _ in range(3):
            app._tick()                     # the loop that used to apply the field

        assert not core.target_active, "targeting reached the engine without Apply"
        assert not core.dst_active, "destination reached the engine without Apply"
        s = app._settings_from_widgets()
        assert s["target"] == "chrome.exe" and s["dst_ip"] == "10.0.0.7"

        app.apply_if_running(announce=False)
        assert core.target_active and core.dst_active, "Apply did not push them"
        app.engine.stop()
    """)


def test_blocking_and_excluding_from_a_row_accumulate():
    """"Block this IP" and "Leave this process alone" ADD, they do not replace.

    Both are used one row at a time - block this address, then that one - so
    replacing would silently discard the address blocked a moment ago, and the
    second click would look broken. A repeat is dropped instead of doubled,
    because `8.8.8.8,8.8.8.8` means the same thing and only reads as a bug.

    The exclusion is `!name` in the target field. With the target empty that is
    not a narrowing but a flip: "impair everything" becomes "impair everything
    except this", which is the case the menu entry exists for.
    """
    run_gui("""
        from beantester.gui.field_actions import block_ip_address, leave_process_alone

        block_ip_address(app, "8.8.8.8")
        block_ip_address(app, "1.1.1.1")
        block_ip_address(app, "8.8.8.8")
        assert app._settings_from_widgets()["block_ip"] == "8.8.8.8,1.1.1.1"

        leave_process_alone(app, "chrome.exe")
        leave_process_alone(app, "msedge.exe")
        assert app._settings_from_widgets()["target"] == "!chrome.exe,!msedge.exe"

        # a row with no known process must not write "!?" into the target
        before = app._settings_from_widgets()["target"]
        leave_process_alone(app, "?")
        leave_process_alone(app, "")
        assert app._settings_from_widgets()["target"] == before
    """)


def test_no_section_carries_an_enable_checkbox():
    """The three "Enable" boxes are gone.

    They were switches that did nothing: an empty target / destination and a zero
    flap period already mean "no restriction", so the checkbox only ever cost a
    click (and could be left unticked over a filled-in field, which read as a bug).
    """
    run_gui("""
        assert app.toggles == {}, app.toggles
        assert [s.id for s in bnt.SECTIONS if s.toggle] == []

        # an untouched form restricts nothing
        s = app._settings_from_widgets()
        assert s["target"] == "" and s["dst_ip"] == "" and s["flap_period"] == 0

        # ...and a typed value reaches the engine with no box to tick first
        app.target_var.set("chrome.exe")
        assert app._settings_from_widgets()["target"] == "chrome.exe"
        assert app.form.entries["target"].kw.get("state") != "disabled"
    """)


def test_importing_a_config_overwrites_every_field():
    """A loaded config describes the traffic completely: a field the file does not
    mention goes back to its default instead of keeping whatever was there."""
    run_gui("""
        app.dst_ip_var.set("1.2.3.4")

        app._settings_to_widgets(dict(bnt.DEFAULT_SETTINGS, loss=5))
        assert app.dst_ip_var.get() == ""
        assert app._settings_from_widgets()["dst_ip"] == ""

        app._settings_to_widgets(dict(bnt.DEFAULT_SETTINGS, dst_ip="5.6.7.8"))
        assert app.dst_ip_var.get() == "5.6.7.8"
        assert app._settings_from_widgets()["dst_ip"] == "5.6.7.8"
    """)


def test_connection_menu_needs_a_row_to_act_on():
    """The context menu popped up on an empty table, offering "Copy row" with no row."""
    run_gui("""
        from beantester.gui.theme import MENU_ENTRY_INERT, MENU_ENTRY_LIVE
        page = app.pages["connections"]
        tree = page.table.tree

        class Ev:
            x = y = x_root = y_root = 10

        tree.row_at = None                      # empty table / clicked below the rows
        assert page.table.row_menu_at_pointer(Ev()) == "break"
        assert page.menu.posted == 0, "menu shown with nothing to act on"

        # a real row. The table is virtualised, so identify_row() gives back a
        # VIEWPORT SLOT id (__v0, __v1, ...), which the table maps to the model key -
        # the widget ids are recycled and say nothing about which row was clicked.
        #
        # Built FROM the column registry rather than by hand: this fixture used to
        # carry nine values for a seventeen-column table and nobody noticed,
        # because the row-to-dict zip truncated in silence.
        def row(proc):
            values = ["-"] * len(page.table.columns)
            values[0] = proc
            return tuple(values)

        page.table.sync([("r1", row("chrome.exe"))])
        tree.row_at = page.table._slots[0]
        page.table.row_menu_at_pointer(Ev())
        assert page.table.selected_keys() == ["r1"]
        assert page.menu.posted == 1
        assert page.menu.entry_states[page.TARGET_INDEX] == MENU_ENTRY_LIVE

        # a row whose process could not be resolved cannot be targeted
        page.table.sync([("r2", row("?"))])
        tree.row_at = page.table._slots[0]
        page.table.row_menu_at_pointer(Ev())
        assert page.menu.entry_states[page.TARGET_INDEX] == MENU_ENTRY_INERT

        # clicking a slot BELOW the last row acts on nothing
        tree.row_at = page.table._slots[-1]
        page.menu.posted = 0
        assert page.table.row_menu_at_pointer(Ev()) == "break"
        assert page.menu.posted == 0, "menu shown for an empty viewport slot"
    """)


def test_connection_menu_offers_a_reset_only_for_tcp_over_ipv4():
    """Windows resets TCP over IPv4 only (``tcpreset``): every other row gets the
    entry greyed, the way a row with no process gets "Target this process". Linux
    resets TCP over IPv6 too. Each system's rule, on either runner."""
    run_gui("""
        from beantester import tcpreset
        from beantester.gui.theme import MENU_ENTRY_INERT, MENU_ENTRY_LIVE
        tcpreset.supported = lambda: True       # the Linux runner too (capabilities)
        page = app.pages["connections"]
        tree = page.table.tree
        keys = list(page.table.columns)

        class Ev:
            x = y = x_root = y_root = 10

        def row(proto, ip):
            values = ["-"] * len(keys)
            values[keys.index("proto")], values[keys.index("remote_ip")] = proto, ip
            return values

        for system, ipv6 in ((tcpreset._System, MENU_ENTRY_INERT),
                             (tcpreset._Linux, MENU_ENTRY_LIVE)):
            tcpreset._system_class = lambda system=system: system
            for proto, ip, state in (("TCP", "198.51.100.7", MENU_ENTRY_LIVE),
                                     ("UDP", "198.51.100.7", MENU_ENTRY_INERT),
                                     ("ICMP", "198.51.100.7", MENU_ENTRY_INERT),
                                     ("TCP", "2001:db8::7", ipv6)):
                page.table.sync([("r", row(proto, ip))])
                tree.row_at = page.table._slots[0]
                page.table.row_menu_at_pointer(Ev())
                got = page.menu.entry_states[page.RESET_INDEX]
                assert got == state, (system.__name__, proto, ip, got)
        assert page._reset_connection() is None, "a row with no port numbers starts nothing"
    """)


def test_connection_menu_pings_the_far_end_of_any_row_with_one_address():
    """"Ping this address": any protocol (a ping row too), one address on the other end
    - and the Tools tab's Ping on screen, pinging it."""
    run_gui("""
        from beantester.gui.theme import MENU_ENTRY_INERT, MENU_ENTRY_LIVE
        from beantester.gui.toolbox import ping as pp
        from beantester.i18n import T
        from beantester.nettools import ping as pg
        from beantester import icmp
        icmp.supported = lambda: True           # the Linux runner too (capabilities)
        app._build_ui()                         # Ping's tab was built at start, before it
        sent = []
        pg.send = lambda target, wait_s, system=None, size=32: (
            sent.append(target.address), icmp.Echo(0, 1, 64, target.address))[1]
        page = app.pages["connections"]
        tree = page.table.tree
        keys = list(page.table.columns)
        entry = page.menu.commands[page.PING_INDEX]
        assert entry.get("label") == T("menu.ping_address"), entry

        class Ev:
            x = y = x_root = y_root = 10

        def row(proto, ip):
            values = ["-"] * len(keys)
            values[keys.index("proto")], values[keys.index("remote_ip")] = proto, ip
            return values

        for proto, ip, state in (("TCP", "198.51.100.7", MENU_ENTRY_LIVE),
                                 ("UDP", "2001:db8::7", MENU_ENTRY_LIVE),
                                 ("ICMP", "198.51.100.7", MENU_ENTRY_LIVE),
                                 ("TCP", "0.0.0.0", MENU_ENTRY_INERT),
                                 ("TCP", "", MENU_ENTRY_INERT)):
            page.table.sync([("r", row(proto, ip))])
            tree.row_at = page.table._slots[0]
            page.table.row_menu_at_pointer(Ev())
            got = page.menu.entry_states[page.PING_INDEX]
            assert got == state, (proto, ip, got)
        page.table.sync([("r", row("ICMP", "198.51.100.7"))])
        tree.row_at = page.table._slots[0]
        page.table.row_menu_at_pointer(Ev())
        page._ping()
        assert app.pages["tools"].current() == "ping", "Ping is put on screen"
        runner = pp.window_run(app)
        import time
        deadline = time.monotonic() + 30
        while runner.poller.now():
            assert time.monotonic() < deadline
            time.sleep(0.01)
        assert sent == ["198.51.100.7"], sent
        runner.stop()
    """)


def test_connection_menu_offers_tcp_health_for_tcp_over_both_families():
    """TCP health has an IPv6 form (``tcpestats``), the reset does not - so the two
    entries side by side answer differently for an IPv6 row."""
    run_gui("""
        from beantester import tcpestats
        from beantester.gui.theme import MENU_ENTRY_INERT, MENU_ENTRY_LIVE
        from beantester.i18n import T
        tcpestats.supported = lambda: True      # the Linux runner too
        page = app.pages["connections"]
        tree = page.table.tree
        keys = list(page.table.columns)
        entry = page.menu.commands[page.HEALTH_INDEX]
        assert entry.get("label") == T("menu.show_tcp_health"), entry

        class Ev:
            x = y = x_root = y_root = 10

        def row(proto, ip):
            values = ["-"] * len(keys)
            values[keys.index("proto")], values[keys.index("remote_ip")] = proto, ip
            return values

        for proto, ip, state in (("TCP", "198.51.100.7", MENU_ENTRY_LIVE),
                                 ("TCP", "2001:db8::7", MENU_ENTRY_LIVE),
                                 ("UDP", "198.51.100.7", MENU_ENTRY_INERT),
                                 ("ICMP", "198.51.100.7", MENU_ENTRY_INERT)):
            page.table.sync([("r", row(proto, ip))])
            tree.row_at = page.table._slots[0]
            page.table.row_menu_at_pointer(Ev())
            got = page.menu.entry_states[page.HEALTH_INDEX]
            assert got == state, (proto, ip, got)
    """)


def test_a_row_menu_greys_out_what_this_system_lacks():
    """Reset, TCP health and Ping on a TCP/IPv4 row, which each would offer - on a
    system without their API (``capabilities``). Measured before this on Linux: the
    reset entry was live and ended in an ``AttributeError`` recorded as a fault. The
    socket table's menu asks the same two gates for its own entries.

    And a click on a greyed-out entry does nothing: it is only coloured inert
    (``theme.MENU_ENTRY_INERT``), so its command still runs. Reset and TCP health
    once acted anyway - the reset reached the missing ``SetTcpEntry`` - while
    Ping refused."""
    run_gui("""
        from beantester import icmp, tcpestats, tcpreset
        from beantester.gui.theme import MENU_ENTRY_INERT, MENU_ENTRY_LIVE
        from beantester.gui.toolbox import ping as pp, tcphealth as th
        page = app.pages["connections"]
        tree = page.table.tree
        keys = list(page.table.columns)
        resets, watched = [], []
        tcpreset.reset = lambda target: resets.append(target) or tcpreset.Outcome(tcpreset.GONE)
        th.watch_from = lambda app, request: watched.append(request)

        class Ev:
            x = y = x_root = y_root = 10

        values = ["-"] * len(keys)
        values[keys.index("proto")], values[keys.index("remote_ip")] = "TCP", "198.51.100.7"
        values[keys.index("local_port")], values[keys.index("remote_port")] = "51000", "443"
        page.table.sync([("r", values)])
        tree.row_at = page.table._slots[0]
        entries = (page.RESET_INDEX, page.HEALTH_INDEX, page.PING_INDEX)
        for has_it, state in ((True, MENU_ENTRY_LIVE), (False, MENU_ENTRY_INERT)):
            for module in (icmp, tcpestats, tcpreset):
                module.supported = lambda has_it=has_it: has_it
            page.table.row_menu_at_pointer(Ev())
            got = [page.menu.entry_states[i] for i in entries]
            assert got == [state] * 3, (has_it, got)
            assert th.offered("TCP", "198.51.100.7", "ESTABLISHED") is has_it
            assert pp.offered("198.51.100.7") is has_it
            del resets[:], watched[:]
            worker = page._reset_connection()
            if worker is not None:
                worker.join(20)
            page._show_health()
            assert (worker is not None, len(resets)) == (has_it, int(has_it)), (has_it, resets)
            assert len(watched) == int(has_it), (has_it, watched)
    """)


def test_a_connection_reset_runs_off_the_ui_thread_and_says_how_it_ended():
    run_gui("""
        import threading
        from beantester import tcpreset
        # Both tables' row menus reset through the same helpers (field_actions).
        from beantester.gui import field_actions as conns
        asked = []

        def fake_reset(target):
            asked.append((target, threading.current_thread().name))
            return tcpreset.Outcome(tcpreset.REFUSED, "TIME_WAIT", 317)

        tcpreset.reset = fake_reset
        row = {"proto": "TCP", "remote_ip": "198.51.100.7", "remote_port": 443,
               "local_port": 51000}
        conns.reset_connection(app, row).join(20)
        app._logview.drain()   # a worker's log line lands on the next tick
        assert asked == [(tcpreset.Target(51000, "198.51.100.7", 443), "conn-reset")], asked
        assert any("198.51.100.7:443" in line and "TIME_WAIT" in line
                   for line in app._log_lines), app._log_lines[-3:]
        assert conns.reset_connection(app, dict(row, local_port="")) is None, \\
            "a row with no ports must start nothing"
        assert set(conns.RESET_LOG) == {tcpreset.RESET, tcpreset.GONE, tcpreset.AMBIGUOUS,
                                        tcpreset.REFUSED, tcpreset.NEEDS_ADMIN,
                                        tcpreset.UNREADABLE, tcpreset.NOT_IPV4,
                                        tcpreset.FAILED}, "an outcome with no sentence"
        # Linux says three of them in its own words (root, its rule on states, and a
        # socket that may belong to another network namespace), the rest as Windows.
        linux, windows = conns.reset_log("linux"), conns.reset_log("win32")
        assert windows is conns.RESET_LOG, "Windows' sentences changed"
        assert set(linux) == set(windows), "an outcome with no Linux sentence"
        assert {kind for kind in linux if linux[kind] != windows[kind]} == {
            tcpreset.GONE, tcpreset.REFUSED, tcpreset.NEEDS_ADMIN}, linux
        from beantester.i18n import T
        assert all(T(key) != key for key in linux.values()), "a sentence with no text"
        # ... and the worker says the sentence of the system it is on.
        conns.reset_log = lambda platform=None: linux
        conns.reset_connection(app, row).join(20)
        app._logview.drain()
        said = T("log.conn_reset_refused_linux", address="198.51.100.7:443", state="TIME_WAIT")
        assert said in app._log_lines[-1], (said, app._log_lines[-1:])
    """)


def test_dialogs_are_in_app_and_translated():
    """Native message boxes are white AND take their buttons from the OS - an
    English UI still asked "Tak / Nie" on a Polish Windows."""
    run_gui("""
        import beantester.gui.app as appmod
        import beantester.gui.dialogs as dialogs

        src = open(appmod.__file__, encoding="utf-8").read()
        assert "messagebox." not in src and "simpledialog." not in src, src[:0]
        # file pickers stay native on purpose
        assert "filedialog." in src

        for key in ("buttons.ok", "buttons.cancel", "buttons.yes", "buttons.no"):
            for lang in LANGS:
                assert bnt.translate(key, lang) != key, (key, lang)

        calls = []
        dialogs.ask_yes_no = lambda parent, title, msg: calls.append(title) or False
        app.running = True
        app.on_close()                       # user answers "No" -> nothing happens
        assert calls and app.running is True
    """)


def test_target_verdict_is_recorded_not_rendered_off_the_main_thread():
    """``_refresh_target_verdict`` leaves its verdict in a field, never draws it.

    The method used to call ``set_target_warning`` directly, so
    ``.config()`` / ``.winfo_ismapped()`` / ``.pack()`` ran on a worker thread.
    On Windows that either hangs Tk - and a hung GUI keeps the WinDivert handle
    open, which is the one thing FAIL-OPEN exists to prevent - or raises
    ``RuntimeError: main thread is not in main loop`` into a bare ``except``,
    silently swallowing the very banner that is supposed to shout.

    The background refresher that made this urgent is gone (resolving moved to
    ``target_resolver``), but the SHAPE is the guard: as long as the verdict goes
    into ``_pending_target_warning`` and only ``_drain_target_warning`` renders it,
    calling this from a thread again can never put a Tcl call on one. The test
    still runs it on a worker thread, which is the hostile case.
    """
    run_gui("""
        import threading

        touched = []
        banner = app.target_warning
        for name in ("config", "configure", "pack", "pack_forget", "winfo_ismapped"):
            original = getattr(banner, name, None)
            if original is None:
                continue

            def spy(*a, _n=name, _o=original, **kw):
                touched.append((_n, threading.current_thread() is threading.main_thread()))
                return _o(*a, **kw)

            setattr(banner, name, spy)

        # an APPLIED expression that resolves to no process at all: the branch that
        # raises the "your target catches nothing" banner
        from beantester.settings import apply_targeting
        apply_targeting(app.engine, "no_such_process_anywhere_xyz", announce=False)
        app.session.applied_target = "no_such_process_anywhere_xyz"

        worker = threading.Thread(target=app._refresh_target_verdict,
                                  name="target-refresher")
        worker.start()
        worker.join(timeout=30)
        assert not worker.is_alive(), "the refresher thread hung"

        # 1) the worker thread touched NOTHING
        off_main = [t for t in touched if not t[1]]
        assert not off_main, f"Tcl called from a worker thread: {off_main}"

        # 2) but the verdict was recorded, and the main thread renders it
        assert app._pending_target_warning == bnt.T("fields.target_no_match")
        app._drain_target_warning()
        assert touched, "the banner was never applied on the main thread"
        assert all(is_main for _, is_main in touched)
        assert banner.kw.get("text") == bnt.T("fields.target_no_match")

        # 3) a matching target clears it again, and an unchanged verdict is free
        before = len(touched)
        app._drain_target_warning()
        assert len(touched) == before, "an unchanged banner must cost no widget work"
    """)


# A GUI session over a FAKE socket table (one process, `realapp.exe`, owning port
# 5001) and synthetic traffic, plus `settle()`, which ticks for a while. Shared by
# the two target-session tests below, which used to carry a copy each.
_TARGET_SESSION = """
        import time
        from beantester import portmap
        from beantester.synthetic import SyntheticDivert

        class FakeTable:
            def __init__(self):
                self.ports = {5001: 200}
                self.info = {200: ("realapp.exe", 1)}
            def refresh(self, now=None, force=False): return True
            def snapshot(self): return dict(self.ports)
            def name_of(self, pid, cheap=False): return self.info.get(pid, ("", None))[0]
            def ancestors(self, pid, depth=8): return []
            def warm_names(self): return None
            def refresh_if_stale(self, now=None, miss=False): return True
            def process_for_port(self, port, now=None, allow_refresh=True): return ""
            def pid_for(self, port): return self.ports.get(port)

        table = FakeTable()
        portmap.default_table = lambda: table
        # The engine bound portmap.default_table() at construction, BEFORE this
        # monkeypatch, and targeting now resolves against that bound table
        # (engine._owners.table = the one shared instance), so point it at the fake too -
        # exactly as the resolver and socket-watcher tests inject their table.
        app.engine._owners.table = table

        real_start = app.engine.start
        app.engine.start = (lambda filt, divert=None, duration=0, **kw:
                            real_start(filt, divert=SyntheticDivert(seed=21),
                                       duration=duration))

        def settle(seconds=1.0):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                app._tick()
                time.sleep(0.02)
"""


@pytest.mark.clock
def test_a_gui_session_keeps_the_target_banner_honest():
    """A session end to end: the target changes on Apply, the tick only reports.

    The engine's resolver keeps the port set fresh and `_tick` reads the verdict.
    This pins the behaviour a session must keep:

      * a target that matches nothing raises the banner - a run in which nothing
        broke looks exactly like a run in which everything held up;
      * a target that DOES match takes it back down;
      * 🔴 an emptied or half-typed field changes NOTHING until "Apply changes".
        Until 2026-09-28 the tick pushed the raw field to the engine: clearing it
        to type a new name, or typing `re:^fire(`, switched targeting off - every
        connection impaired - and the banner said traffic was NOT impaired;
      * applying an empty field drops targeting altogether;
      * none of it stalls the capture.

    The socket table is faked so the test is deterministic and fast. Against the
    real one the first resolve costs about 1.7 s on a normal desktop, which is a
    measurement worth knowing but not worth spending in every suite run.
    """
    run_gui(_TARGET_SESSION + """
        app.session.start(); app.session.wait_until_settled()
        assert app.running is True, "the GUI did not start"
        settle(0.3)
        assert app.engine.resolver().is_running(), "no resolver for the session"
        assert app._pending_target_warning == "", repr(app._pending_target_warning)
        seen1 = app.engine.stats_snapshot()["seen"]
        assert seen1 > 0, "no traffic"

        # a target nothing matches: the banner must shout
        app.vars["target"].set("no_such_process_xyz")
        app.apply_if_running()
        settle(1.0)
        tg = app.engine.targeting()
        assert app.session.applied_target == "no_such_process_xyz", app.session.applied_target
        assert tg is not None and tg.refreshes > 0, "the resolver never resolved it"
        assert app._pending_target_warning == bnt.T("fields.target_no_match"), \
            "banner should shout: %r" % app._pending_target_warning
        assert app._shown_target_warning == app._pending_target_warning, "not rendered"

        # a target that DOES own a socket: the banner must come back down
        app.vars["target"].set("realapp")
        app.apply_if_running()
        settle(1.0)
        tg = app.engine.targeting()
        assert tg.expression == "realapp", tg.expression
        assert tg.matched is True and len(tg.ports()) > 0, sorted(tg.ports())
        assert app._pending_target_warning == "", \
            "a matching target must clear the banner: %r" % app._pending_target_warning
        assert app._shown_target_warning == "", "the banner was not taken down"

        # the user empties the field to type another name, then gets half-way
        # through a regex. NEITHER is applied: the engine keeps the target it had.
        refused = bnt.T("log.targeting_error")
        for typed in ("", "re:^fire("):
            app.vars["target"].set(typed)
            settle(0.4)
            assert app.engine.core.target_active, \\
                "the field %r reached the engine without Apply" % typed
            assert app.engine.targeting().expression == "realapp", \\
                app.engine.targeting().expression
            assert app._pending_target_warning == "", app._pending_target_warning
            assert not any(refused in line for line in app._log_lines), \\
                "a half-typed field was compiled: %r" % app._log_lines[-3:]
            assert app._is_dirty(), "the Apply button must say the form differs"

        # applying the empty field drops targeting entirely
        app.vars["target"].set("")
        app.apply_if_running()
        settle(0.4)
        assert app.engine.targeting() is None, "applying an empty field must drop targeting"
        assert app._pending_target_warning == "", "no target, no banner"

        assert app.engine.stats_snapshot()["seen"] > seen1, "traffic stalled"

        t0 = time.monotonic()
        app.session.stop(); app.session.wait_until_settled()
        stop_ms = (time.monotonic() - t0) * 1000
        assert app.running is False, "the GUI did not stop"
        assert stop_ms < 900, "STOP took %.0f ms" % stop_ms
        assert not app.engine.resolver().is_running(), "resolver outlived the session"
    """)


def test_a_target_that_dies_mid_session_raises_the_banner_without_being_retyped():
    """The banner must follow the PROCESS, not just the text in the field.

    The test above only ever moves the expression: the user types something that
    matches nothing, then something that does. The case that actually happens to a
    tester moves the other end - the field is left alone and the targeted program
    exits, or the harness restarts it and Windows hands it a new pid. Nothing
    covered that, and a handoff note had already concluded from reading the code
    that the verdict was only taken at session start. It is not:
    ``_refresh_target_verdict`` re-reads it on every tick. This pins that, because prose is what the project
    keeps getting wrong here, and prose is what nothing tests.

    The recovery half mirrors what was MEASURED against a real capture
    (2026-07-28): targeting BY NAME picks the restarted program up by itself,
    while targeting by pid cannot, since the pid is gone. So the banner has to
    come back DOWN on its own too - a warning that stays up after the program is
    back is the same lie in the other direction.
    """
    run_gui(_TARGET_SESSION + """
        app.session.start(); app.session.wait_until_settled()
        app.vars["target"].set("realapp")
        app.apply_if_running()
        settle(1.0)
        assert app.engine.targeting().matched is True, "the target never matched"
        assert app._pending_target_warning == "", app._pending_target_warning

        # The program exits. NOBODY touches the field.
        typed = app.session.applied_target
        table.ports.clear()
        table.info.clear()
        settle(1.0)
        assert app.session.applied_target == typed, \\
            "the expression moved, so this is the old test again: %r" % app.session.applied_target
        assert app.engine.targeting().matched is False, "the target still matches nothing"
        assert app._pending_target_warning == bnt.T("fields.target_no_match"), \\
            "a target that died must raise the banner: %r" % app._pending_target_warning
        assert app._shown_target_warning == app._pending_target_warning, \\
            "the verdict was recorded but never rendered"

        # It comes back under a NEW pid, same name - the measured NAME behaviour.
        table.ports[5002] = 201
        table.info[201] = ("realapp.exe", 1)
        settle(1.0)
        tg = app.engine.targeting()
        assert tg.matched is True, "the restarted process was not picked up"
        assert 5002 in tg.ports(), sorted(tg.ports())
        assert app._pending_target_warning == "", \\
            "the banner outlived the problem: %r" % app._pending_target_warning
        assert app._shown_target_warning == "", "the banner was not taken down"

        app.session.stop(); app.session.wait_until_settled()
    """)


def test_the_chosen_columns_are_remembered_and_restored():
    """The column layout survives a restart, and cancelling changes nothing.

    It lands in `ui.json` next to the sort order, which is the established home
    for per-page view state. A dialog that only works until you close the program
    is a setting nobody uses twice.
    """
    run_gui("""
        from beantester.gui import columns_dialog
        header = app.pages["connections"].table.header
        order = ["remote_ip", *(c for c in header.order if c != "remote_ip")]
        hidden = set(order) - {"proc", "remote_ip", "speed"}

        columns_dialog.choose = lambda *a, **k: (tuple(order), frozenset(hidden))
        header.choose()
        assert header.shown() == ["remote_ip", "proc", "speed"], header.shown()
        kept = app.ui.get("tables")["connections"]
        assert kept["order"] == order and kept["shown"] == ["speed"], kept
        assert "net" not in kept["hidden"], "a column that comes hidden is not a choice"

        columns_dialog.choose = lambda *a, **k: None          # cancelled
        header.choose()
        assert header.shown() == ["remote_ip", "proc", "speed"]

        # what a restart does: the page is built again and reads the saved layout
        app._build_ui()
        again = app.pages["connections"].table.header
        assert again is not header and again.shown() == ["remote_ip", "proc", "speed"]

        # "Default columns" is the table as it comes, and that is remembered too
        again.reset_columns()
        app._build_ui()
        header = app.pages["connections"].table.header
        assert header.layout() == header.standard(), header.layout()
    """)


def test_a_column_added_since_the_layout_was_saved_is_shown_once():
    """A saved layout lists what to SHOW, so a column added later stayed hidden from
    everyone who had ever chosen columns - they never saw it, so they never chose to
    hide it. It is shown, and from the first change on the layout is theirs again. One
    that comes hidden stays hidden: showing it would widen a table somebody narrowed.
    """
    run_gui("""
        # a ui.json from before the ICE column, and before conn_columns_known
        app.ui.set("conn_columns", ["proc", "proto", "remote_ip", "packets"])
        app.ui.data.pop("conn_columns_known", None)
        app._build_ui()
        header = app.pages["connections"].table.header
        assert header.shown() == ["proc", "proto", "ice", "remote_ip", "packets",
                                  "loss"], header.shown()
        assert "connections" not in app.ui.get("tables"), "opening a table changes nothing"

        # hidden by the user: it stays hidden over a restart
        header.hide("ice")
        app._build_ui()
        assert app.pages["connections"].table.header.shown() == [
            "proc", "proto", "remote_ip", "packets", "loss"]
        # an older version opened afterwards still finds the layout it knows
        assert app.ui.get("conn_columns") == ["proc", "proto", "remote_ip", "packets"]
    """)


def test_a_damaged_column_layout_does_not_stop_the_window_from_being_built():
    """ui.json is meant to be hand-edited, and its cleaning checks only that the two
    column entries are lists. A dict inside one reached a set (unhashable) while the
    Connections page was built, so the program did not start."""
    run_gui("""
        app.ui.set("conn_columns", ["proc", {}, "pid"])
        app.ui.set("conn_columns_known", [{}])
        app._build_ui()
        shown = app.pages["connections"].table.header.shown()
        assert shown == ["proc", "pid", "ice", "loss"], shown
    """)


def test_the_gui_says_the_same_thing_when_an_unbounded_session_starts():
    """The warning is not a CLI feature: in the GUI the same run is one click.

    Same sentence and the same condition as the CLI
    (``settings.unbounded_impairment``), logged once the session RUNS - and the
    banner above every page keeps saying it while it does. Logged before the
    driver opened, a START refused for missing rights said "affects every
    connection" over a run that never touched one (UX audit, UX-GUI-019).
    """
    run_gui("""
        app.engine.start = lambda *a, **k: None

        def start_with(**values):
            app.clear_log()
            for key, value in values.items():
                app.vars[key].set(value)
            app.session.start(); app.session.wait_until_settled()
            return list(app._log_lines)

        warning = bnt.T("warn.global_impairment")

        def warned(log):
            return any(warning in line for line in log)

        def refused(*a, **k):
            raise PermissionError(1, "Operation not permitted")
        app.engine.start = refused
        import beantester.gui.dialogs as _dlg
        _dlg.show_start_failure = lambda *a, **k: None
        log = start_with(loss=50, target="", duration=0)
        assert not app.running and not warned(log), \
            "a START that never ran warned about its reach: %r" % log
        app.engine.start = lambda *a, **k: None

        log = start_with(loss=50, target="", duration=0)
        assert warned(log), "no warning for an unscoped, endless run: %r" % log

        log = start_with(loss=50, target="probe.exe")
        assert not warned(log), "warned about a targeted run: %r" % log

        log = start_with(loss=50, target="", duration=30)
        assert not warned(log), "warned about a run with a deadline: %r" % log

        log = start_with(loss=0, duration=0, lan_mode=True)
        assert warned(log), "LAN mode alone cuts the internet: %r" % log

        # a session can BECOME unbounded: start aimed, then clear the target
        log = start_with(loss=50, lan_mode=False, target="probe.exe")
        assert not warned(log), "warned about a targeted start: %r" % log
        app.running = True
        app.clear_log()
        app.vars["target"].set("")
        app.apply_if_running()
        assert warned(list(app._log_lines)), \
            "clearing the target mid-session went unannounced: %r" % app._log_lines
    """)


def test_a_session_that_reaches_every_connection_says_so_above_every_page():
    """UX audit 2026-11-13 (UX-GUI-003): a session with nothing to narrow it and
    nothing to end it impairs the browser, the messenger and the remote desktop,
    and only one line in the log said so - cut at the window's edge - while the
    window showed "Running". The banner sits on the root, so on every page, and
    follows what the SESSION was given, not the form."""
    run_gui("""
        app.engine.start = lambda *a, **k: None
        app.engine.is_running = lambda: True       # what "Apply changes" records against

        def shown():
            banner = app.reach_warning
            on = banner in app.root.pack_slaves()
            said = banner.kw.get("text") == bnt.T("warn.global_impairment")
            assert on == said, "the text and the layout disagree: %r" % on
            return on

        def start_with(**values):
            for key, value in values.items():
                app.vars[key].set(value)
            app.session.start(); app.session.wait_until_settled()

        assert not shown(), "a stopped window warned about a session"
        start_with(loss=30, target="", duration=0)
        assert app.running and shown(), "an unbounded session ran with no banner"

        # an edit nobody applied changes nothing yet: the banner follows the session
        app.vars["target"].set("probe.exe")
        app.on_form_changed()
        assert shown(), "an unapplied target took the banner away"
        app.apply_if_running()
        assert not shown(), "the applied target did not take it away"
        app.vars["target"].set("")
        app.apply_if_running()
        assert shown(), "clearing the target mid-session put no banner up"

        # a language change rebuilds every banner - this one comes back with it
        app.lang_var.set("English")
        app._switch_language()
        assert shown(), "the banner was lost in the rebuild"

        app.session.stop(); app.session.wait_until_settled()
        assert not app.running and not shown(), "the banner outlived the session"

        start_with(loss=30, target="", duration=60)
        assert app.running and not shown(), "a session with a run time ends on its own"
    """)


# --- the rebuild has to tell the pages first ---------------------------------- #
#
# ``_build_ui`` destroys every child of the root, which is what a language change
# does. Nothing told the pages, so whatever they had scheduled through ``after()``
# was still queued against widgets that no longer existed - and Tk deletes a
# widget's registered commands when it destroys it, so those timers fire into
# nothing. Seven of them existed across the pages, the form and the panels.


def test_a_language_switch_cancels_what_the_pages_had_scheduled():
    """Every page timer is cancelled BEFORE its widget is destroyed, not after.

    Asserted through ``after_cancel`` actually being called, not just through the
    attribute ending up None: setting the field to None without cancelling leaves
    the timer armed, which is the bug wearing the fix's clothes.
    """
    run_gui("""
        conns = app.pages["connections"]
        stats = app.pages["statistics"]
        control = app.pages["control"]

        conns._poll_job = "poll-1"
        conns._search_job = "search-1"
        stats._chart_job = "chart-1"
        control._job = "control-1"
        app.form._relayout_job = "form-1"

        cancelled = []
        for widget, page in ((conns.frame, conns), (stats.frame, stats),
                             (control.frame, control)):
            widget.after_cancel = lambda job, c=cancelled: c.append(job)
        app.form.host.after_cancel = lambda job, c=cancelled: c.append(job)

        app.lang_var.set("English")
        app._switch_language()

        for job in ("poll-1", "search-1", "chart-1", "control-1", "form-1"):
            assert job in cancelled, (job, cancelled)
    """)


def test_the_teardown_of_one_page_cannot_stop_the_rebuild():
    """A page that raises must not cost the user the language they asked for.

    The same rule ``pref_changed`` lives by, and for the same reason: refusing a
    rebuild because a timer would not cancel is a worse answer than a log line.
    """
    run_gui("""
        def explode():
            raise RuntimeError("teardown exploded")
        app.pages["statistics"].teardown = explode

        app.lang_var.set("English")
        app._switch_language()

        assert app.pages, "the UI must have been rebuilt anyway"
        assert app.log_box is not None
    """, allow_faults=("teardown exploded",))


def test_logging_into_a_destroyed_box_is_not_an_error():
    """A destroyed Tk widget is NOT None - it is the same object with a dead path.

    ``App.log`` drains synchronously when it is on the main thread, and the box
    attribute keeps pointing at the corpse from the moment ``_build_ui`` destroys
    it until a new one is attached. A guard written as ``if box is None`` passes
    there and every call after it raises TclError, in a window nothing catches.
    """
    run_gui("""
        app.log("before")
        box = app.log_box
        box.destroy()
        assert box.winfo_exists() == 0, "the fake must model a destroyed widget"

        app.log("during the rebuild")           # must not raise

        # ...and the line is not lost: it is applied to the widget that comes next.
        app._build_ui()
        assert any("during the rebuild" in line for line in app._log_lines), \
            app._log_lines[-3:]
    """)


# The Connections page with rows the test controls, and a way to wait for the
# worker: refresh() hands the rebuild to a thread, _drain_model() picks it up.
_CONNS_SETUP = """
    import time
    page = app.pages["connections"]

    def conn(port, packets):
        return dict(local_port=port, remote_ip="1.1.1.1", remote_port=443, proto="TCP",
                    packets=packets, bytes=100 * packets, bytes_in=50 * packets,
                    bytes_out=50 * packets, sent=100 * packets, sent_in=50 * packets,
                    sent_out=50 * packets, dropped=0, scoped=True, pid=None,
                    first=1.0, last=9.0, dir="out", proc="app.exe")

    rows = [conn(50001, 2), conn(50002, 3), conn(50003, 1)]
    app.engine.now_ref = lambda: 10.0
    app.engine.connections_snapshot = lambda limit=None: list(rows)

    def settle():
        deadline = time.monotonic() + 30
        while page._model.busy() and time.monotonic() < deadline:
            page._drain_model()
            time.sleep(0.01)
        assert not page._model.busy(), "the worker never answered"

    page.table.sort.update(col="packets", reverse=True)
    page.refresh(force=True)
    settle()
    assert [c["packets"] for c in page.table.items] == [3, 2, 1], page.table.items
"""


def test_freeze_holds_back_a_rebuild_already_on_its_way():
    """External review, P3-25: Freeze stopped new rebuilds but not the one already
    running - it landed through the page's catch-up poll and changed the frozen
    table."""
    run_gui(_CONNS_SETUP + """
    shown = list(page.table.items)
    rows.append(conn(50004, 9))           # new traffic...
    page.refresh(force=True)              # ...a rebuild on its way...
    page.pause_var.set(True)              # ...and then Freeze
    settle()
    assert page.table.items == shown, [c["packets"] for c in page.table.items]
    """)


def test_a_header_click_under_freeze_sorts_the_frozen_rows():
    """External review, NOWE-6-3: under Freeze a header click turned the arrow
    and moved nothing. It sorts the rows on screen - and only those: no new
    traffic, the count and the totals as they were."""
    run_gui(_CONNS_SETUP + """
    count, totals = page.count.cget("text"), page.totals.cget("text")
    page.pause_var.set(True)
    rows.append(conn(50004, 9))           # traffic Freeze must keep out
    page.table.sort.update(col="packets", reverse=False)
    page._on_sort(page.table.sort)        # what a header click ends in
    settle()
    assert [c["packets"] for c in page.table.items] == [1, 2, 3], \\
        [c["packets"] for c in page.table.items]
    assert page.count.cget("text") == count, page.count.cget("text")
    assert page.totals.cget("text") == totals, page.totals.cget("text")
    """)
