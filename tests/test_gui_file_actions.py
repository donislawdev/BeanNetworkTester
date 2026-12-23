"""Save/Load file and Save repro - the ACTIONS, not just the modules behind them.

``settings.load/save_config_file`` and ``repro.save_repro_report`` are covered as
modules (``test_settings_config_scenario.py``, ``test_summary_repro_views.py``),
and both write formats frozen by "Kontrakty publiczne". What had no test is the
App side: which values the form hands over, what comes back into the widgets, and
what happens when the write fails. Measured 2026-08-01: ``save_repro`` (12 lines),
``load_config_file`` (10) and ``save_config_file`` (8) were the three largest
uncovered blocks in ``gui/app.py``.

The file dialogs are replaced per test, which is also the point - a cancelled
dialog returning "" must do nothing at all, and that branch is how the user backs
out of every one of these.
"""

from gui_harness import run_gui


def test_saving_a_config_writes_what_the_form_currently_holds():
    run_gui("""
        import json, os, tempfile
        from tkinter import filedialog

        target = os.path.join(tempfile.mkdtemp(), "cfg.json")
        filedialog.asksaveasfilename = lambda **k: target

        app.vars["loss"].set("13")
        app.vars["latency"].set("240")
        app.save_config_file()

        assert os.path.exists(target), "the config was not written"
        saved = json.load(open(target, encoding="utf-8"))
        assert float(saved["loss"]) == 13.0, saved
        assert float(saved["latency"]) == 240.0, saved
        assert any("cfg.json" in line for line in app._log_lines), app._log_lines[-3:]
    """)


def test_loading_a_config_puts_it_back_into_the_widgets():
    """Round trip through the real on-disk format, not through a dict."""
    run_gui("""
        import json, os, tempfile
        from tkinter import filedialog

        target = os.path.join(tempfile.mkdtemp(), "cfg.json")
        filedialog.asksaveasfilename = lambda **k: target
        filedialog.askopenfilename = lambda **k: target

        app.vars["loss"].set("21")
        app.vars["latency"].set("310")
        app.save_config_file()

        app.vars["loss"].set("0")
        app.vars["latency"].set("0")
        app.load_config_file()

        assert float(app.vars["loss"].get()) == 21.0, app.vars["loss"].get()
        assert float(app.vars["latency"].get()) == 310.0, app.vars["latency"].get()
    """)


def test_cancelling_the_dialog_writes_nothing_and_changes_nothing():
    """An empty path is how the user backs out; it must not reach the writer."""
    run_gui("""
        from tkinter import filedialog

        filedialog.asksaveasfilename = lambda **k: ""
        filedialog.askopenfilename = lambda **k: ""

        app.vars["loss"].set("7")
        before = len(app._log_lines)

        app.save_config_file()
        app.load_config_file()

        assert float(app.vars["loss"].get()) == 7.0, "a cancelled load must not clear the form"
        assert len(app._log_lines) == before, app._log_lines[before:]
    """)


def test_an_unwritable_path_reports_the_error_instead_of_crashing():
    """The handler is what stands between a bad path and a traceback in the UI.

    The app uses its own dark modal (``gui/dialogs.show_error``), not
    ``tkinter.messagebox`` - the native one is un-themable and takes its button
    labels from the OS locale - so that is what the spy replaces.
    """
    run_gui("""
        from tkinter import filedialog
        import beantester.gui.dialogs as dialogs

        shown = []
        dialogs.show_error = lambda parent, title, message: shown.append(message)

        # a directory that does not exist - the write must fail, not the app
        filedialog.asksaveasfilename = lambda **k: "Z:/nope/does/not/exist/cfg.json"
        app.save_config_file()

        assert shown, "a failed save must tell the user"
        assert "cfg.json" not in " ".join(app._log_lines[-2:]), (
            "and it must NOT claim the file was saved: " + str(app._log_lines[-2:]))
    """)


def test_loading_a_file_that_is_not_a_config_is_refused_readably():
    """Broken JSON raises out of ``settings.load_config_file``; the form must be
    left alone rather than half-filled from a partial read."""
    run_gui("""
        import os, tempfile
        from tkinter import filedialog
        import beantester.gui.dialogs as dialogs

        shown = []
        dialogs.show_error = lambda parent, title, message: shown.append(message)

        junk = os.path.join(tempfile.mkdtemp(), "junk.json")
        open(junk, "w", encoding="utf-8").write("this is not json at all {{{")
        filedialog.askopenfilename = lambda **k: junk

        app.vars["loss"].set("33")
        app.load_config_file()

        assert shown, "a broken file must be reported, not swallowed"
        assert float(app.vars["loss"].get()) == 33.0, "the form must survive a bad load"
        # in the window's language, with where it broke - not the parser's English
        # "Expecting value: line 1 column 1 (char 0)" (UX audit 2026-11-13, UX-GUI-010)
        assert shown[-1] == bnt.T("dialogs.not_json", line=1, column=1), shown[-1]

        # a refusal that is not about JSON keeps its own words
        odd = os.path.join(tempfile.mkdtemp(), "odd.json")
        open(odd, "w", encoding="utf-8").write("[1, 2]")
        filedialog.askopenfilename = lambda **k: odd
        shown.clear()                     # the first refusal must not answer for this one
        app.load_config_file()
        assert len(shown) == 1, shown
        assert shown[0].startswith(bnt.T("dialogs.not_loaded") + ": "), shown[0]
        assert shown[0] != bnt.T("dialogs.not_json", line=1, column=1), shown[0]
        assert float(app.vars["loss"].get()) == 33.0, "the form must survive this one too"
    """)


def test_copying_the_command_before_any_session_says_it_is_the_forms():
    """"Save repro report" beside it asks for START first; "Copy CLI command" copied
    the form's command in silence about where it came from (UX-GUI-014)."""
    run_gui("""
        app.vars["loss"].set("7")
        app.copy_repro_cli()
        assert app._log_lines[-1].split("] ", 1)[1].startswith(
            bnt.T("log.copied_from_form") + ": "), app._log_lines[-1]
        assert "--loss 7" in app._log_lines[-1], app._log_lines[-1]
    """)


def test_a_file_seed_written_42_0_no_longer_blocks_start():
    """The window's own saved seed came back as "42.0" and blocked START (review P2-5).

    ``"seed": 42`` loaded as 42.0, the form showed "42.0", and the seed field
    refuses that - so a file the program wrote made the program refuse to start
    until the field was edited by hand. Files that already say 42.0 load too.
    A switch written as the text "false", which used to turn it ON, is now a
    readable refusal that leaves the form as it was (review P1-2).
    """
    run_gui("""
        import json, os, tempfile
        from tkinter import filedialog
        import beantester.gui.dialogs as dialogs

        shown = []
        dialogs.show_error = lambda parent, title, message: shown.append(message)
        folder = tempfile.mkdtemp()

        def load(content):
            path = os.path.join(folder, "cfg.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(content, f)
            filedialog.askopenfilename = lambda **k: path
            app.load_config_file()

        load({"seed": 42.0})
        assert app.vars["seed"].get() == "42", app.vars["seed"].get()
        assert app._settings_from_widgets()["seed"] == 42, "START would be blocked"
        assert not shown, shown

        app.vars["lan_mode"].set(False)
        load({"lan_mode": "false"})
        assert shown and "lan_mode" in shown[-1], shown
        assert app.vars["lan_mode"].get() is False, "the refused file must not switch it on"
    """)


def test_a_config_of_the_wrong_shape_is_refused_too():
    """Valid JSON, wrong type. A settings file that is an ARRAY is what anything
    writing one entry per line produces, so it is not an exotic input."""
    run_gui("""
        import os, tempfile
        from tkinter import filedialog
        import beantester.gui.dialogs as dialogs

        shown = []
        dialogs.show_error = lambda parent, title, message: shown.append(message)

        wrong = os.path.join(tempfile.mkdtemp(), "list.json")
        open(wrong, "w", encoding="utf-8").write('[{"loss": 5}]')
        filedialog.askopenfilename = lambda **k: wrong

        app.load_config_file()
        assert shown, "a JSON array is not a config and must be refused"
    """)


def test_a_misspelled_setting_reaches_the_user_as_a_dialog():
    """The CLI is not the only reader of a config file.

    Unknown keys became an error so a typo cannot pass a pipeline's --dry-run in
    silence. The same raise travels through "Load file" here, and the GUI half of
    that change is worth its own guard: this window is where a hand-written file
    is most likely to be opened, and the form must survive the refusal with the
    values the user already had.
    """
    run_gui("""
        import json, os, tempfile
        from tkinter import filedialog
        import beantester.gui.dialogs as dialogs

        shown = []
        dialogs.show_error = lambda parent, title, message: shown.append(message)

        typo = os.path.join(tempfile.mkdtemp(), "typo.json")
        with open(typo, "w", encoding="utf-8") as f:
            json.dump({"loss": 10, "latancy": 300}, f)
        filedialog.askopenfilename = lambda **k: typo

        app.vars["loss"].set("33")
        app.load_config_file()

        assert shown, "a misspelled setting must be reported, not swallowed"
        assert "latancy" in shown[0], f"the dialog must name the key: {shown[0]!r}"
        assert float(app.vars["loss"].get()) == 33.0, "the form must survive it"
    """)


def test_a_repro_report_needs_a_session_before_it_can_be_saved():
    """Without a seed there is nothing to reproduce, so the app says so rather
    than writing a report that cannot be replayed."""
    run_gui("""
        from tkinter import filedialog

        called = []
        filedialog.asksaveasfilename = lambda **k: called.append(1) or ""

        assert app.engine.effective_seed() is None, "this test needs a stopped engine"
        app.save_repro()
        assert not called, "it must not even open the dialog without a session"
        assert app._log_lines, "and it must say why"
    """)


def test_saving_a_repro_writes_the_report_and_logs_the_command_to_replay_it():
    """The report is a frozen on-disk format AND the CLI line the user pastes
    back; the log has to carry that line or the report is half useless."""
    run_gui("""
        import json, os, tempfile
        from tkinter import filedialog
        from beantester.synthetic import SyntheticDivert

        target = os.path.join(tempfile.mkdtemp(), "repro.json")
        filedialog.asksaveasfilename = lambda **k: target

        app.engine.set_seed(4242)
        app.engine.start("test", divert=SyntheticDivert(gen_kbps=500, seed=3))
        try:
            app.save_repro()
        finally:
            app.engine.stop()

        assert os.path.exists(target), "no report was written"
        report = json.load(open(target, encoding="utf-8"))
        assert report["seed"] == 4242, report
        assert report.get("cli_command"), report
        assert any(report["cli_command"] in line for line in app._log_lines), (
            "the replay command must reach the log: " + str(app._log_lines[-3:]))
    """)


def test_the_repro_describes_the_session_the_engine_ran_not_the_form():
    """The report and "Copy CLI command" repeat the SESSION (external review, P2-15).

    They read the form, so a Loss typed but never applied went into the command
    next to the seed of a session that never ran with it, and one field left
    mid-edit made the report of a finished session impossible to save. What START
    and "Apply changes" gave the engine is recorded, and only a START that worked.
    """
    run_gui("""
        import json, os, tempfile
        from tkinter import filedialog
        import beantester.gui.dialogs as dialogs
        from beantester.synthetic import SyntheticDivert

        def command():
            app.copy_repro_cli()
            app._logview.drain()
            return [line for line in app._log_lines if "--seed 4242" in line][-1]

        app.vars["loss"].set("5")
        app.session.starting_with = app._settings_from_widgets()
        app.engine.set_seed(4242)
        app.engine.start("test", divert=SyntheticDivert(gen_kbps=300, seed=3))
        try:
            app.session._finish_start(None)
            app.vars["loss"].set("20")                  # typed, NOT applied
            assert "--loss 5 " in command() and "--loss 20" not in command(), command()

            app.vars["latency"].set("abc")              # a field left mid-edit
            assert "--loss 5 " in command(), command()
            target = os.path.join(tempfile.mkdtemp(), "repro.json")
            filedialog.asksaveasfilename = lambda **k: target
            app.save_repro()
            with open(target, encoding="utf-8") as f:
                report = json.load(f)
            assert report["settings"]["loss"] == 5, report["settings"]
            assert "--loss 5 " in report["cli_command"], report["cli_command"]

            app.vars["latency"].set("0")
            app.apply_if_running()                      # now it IS applied
            assert "--loss 20" in command(), command()

            shown = []
            dialogs.show_error = lambda *a, **k: shown.append(a)
            app.session.starting_with = dict(app._settings_from_widgets(), loss=77)
            app.session._finish_start(OSError("the driver refused"))
            assert shown, "the failed start must be reported"
            assert "--loss 20" in command(), ("a failed START records nothing", command())
        finally:
            app.engine.stop()
    """)


def test_apply_during_a_running_scenario_is_what_repeats_the_session():
    """An Apply during a scenario becomes the scenario's base (owner decision D-6),
    so the command repeats the scenario over it (owner decision D-28): the Apply
    settings plus ``--scenario``. A scenario that ships with the program is named
    from the program's folder, not by the absolute path the dialog returns (owner
    decision 2026-09-29): it carries no account name and runs on any install."""
    run_gui("""
        import os, tempfile
        from beantester.gui import session_repro
        from beantester.paths import scenarios_dir
        from beantester.synthetic import SyntheticDivert

        app._scenario = session_repro.read_scenario(
            os.path.join(scenarios_dir(), "cafe-wifi.json"), app.log)
        app.loop_var.set(True)
        app.vars["loss"].set("5")
        app.session.starting_with = app._settings_from_widgets()
        app.engine.start("test", divert=SyntheticDivert(gen_kbps=300, seed=3))
        try:
            app.session._finish_start(None)                     # starts the scenario as well
            assert app.engine._scenario_runner.running()
            app.vars["loss"].set("20")
            app.apply_if_running()
            app.copy_repro_cli()
            app._logview.drain()
            line = [l for l in app._log_lines if "--scenario" in l][-1]
            assert "--loss 20" in line, line
            # the ARGUMENT, not a substring: the absolute path ends the same way
            shipped = os.path.join("scenarios", "cafe-wifi.json")
            assert "--scenario " + shipped + " --loop" in line, line
        finally:
            app.engine.stop()

        elsewhere = os.path.join(tempfile.mkdtemp(), "mine.json")
        assert session_repro.command_path(elsewhere) == elsewhere
    """)


def test_the_step_after_an_apply_builds_on_what_apply_set():
    """External review P2-17: the next step put the START settings back.

    Every step is laid over the scenario's base, and the base was frozen at
    START - so the step after an Apply undid it, target and destination
    included. Through the real "Apply changes": jitter, which no step sets,
    must still be in the settings the second step applies.
    """
    run_gui("""
        import json, os, tempfile, time
        from beantester.gui import session_repro
        from beantester.synthetic import SyntheticDivert

        path = os.path.join(tempfile.mkdtemp(), "two_steps.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"steps": [{"at": 0, "settings": {"latency": 40}},
                                 {"at": 0.6, "settings": {"latency": 80}}]}, f)
        app._scenario = session_repro.read_scenario(path, app.log)
        app.session.starting_with = app._settings_from_widgets()
        app.engine.start("test", divert=SyntheticDivert(gen_kbps=300, seed=3))
        try:
            app.session._finish_start(None)                     # starts the scenario as well
            app.vars["jitter"].set("7")
            app.apply_if_running()
            steps = []
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline and len(steps) < 2:
                time.sleep(0.05)
                steps = [text for _, _, kind, text in app.engine.events_snapshot()
                         if kind == "SCENARIO"]
            assert len(steps) >= 2, steps
            assert "+80 ms" in steps[-1] and "jitter +/-7 ms" in steps[-1], steps
        finally:
            app.engine.stop()
    """)


def test_an_apply_while_stop_is_under_way_does_not_rewrite_the_session():
    """STOP runs on a worker thread and the window says "running" until it ends.

    The engine has already ended the session by then, so an Apply that lands in
    that gap changes nothing that ran - and it used to become the session's
    record: the copied command said ``--loss 20`` for a session that ran at 5.
    """
    run_gui("""
        from beantester.gui import session_repro
        from beantester.synthetic import SyntheticDivert

        app.vars["loss"].set("5")
        app.session.starting_with = app._settings_from_widgets()
        app.engine.start("test", divert=SyntheticDivert(gen_kbps=300, seed=3))
        app.session._finish_start(None)
        app.engine.stop()                   # the transition worker's half of STOP
        assert app.running and not app.engine.is_running()
        app.vars["loss"].set("20")
        app.apply_if_running()              # lands before the stop finishes
        assert session_repro.settings_of(app)["loss"] == 5, session_repro.settings_of(app)
        app.session.ended()
        app.copy_repro_cli()
        app._logview.drain()
        line = [l for l in app._log_lines if "--seed" in l][-1]
        assert "--loss 5 " in line and "--loss 20" not in line, line
    """)


def test_saving_a_profile_with_a_bad_value_names_the_field():
    """The precise message existed and was thrown away.

    ``_settings_from_widgets`` raises a translated ValueError naming the field
    and its range; this handler caught it and showed "Values must be numbers",
    which named neither - while ``_start``, in the same file, has always shown
    ``str(e)`` for the same exception from the same call.
    """
    run_gui("""
        import beantester as bnt
        seen = []
        bnt.gui.dialogs.show_error = lambda root, title, body: seen.append(body)
        bnt.gui.dialogs.ask_string = lambda *a, **k: "my profile"

        app.vars["loss"].set("not a number")
        app.save_profile()

        assert seen, "no error was shown at all"
        assert any("Utrata" in body or "Loss" in body for body in seen), \
            "the message does not name the field: %r" % seen
    """)
