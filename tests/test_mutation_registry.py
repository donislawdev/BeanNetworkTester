"""The registry of mutation proofs, and the guard that keeps it honest.

Why this file exists
--------------------
This project's strongest claim about its own tests is the sentence "verified by
mutation". It appears in PROJECT_NOTES more than twenty times and in a dozen
docstrings - and until now **nothing checked a single one of them**. That is the
exact failure mode convention 5 exists to prevent, applied to the evidence for
convention 5 itself: prose nobody guards, trusted precisely because it sounds
rigorous.

So the claims move here, as data, in three lists that say three different things:

* ``MUTATIONS`` - re-runnable today. ``tools/mutate.py`` breaks the named
  behaviour and proves the named test reddens. This is the only list that is proof.
* ``PROVEN_BY_HAND`` - a mutation WAS performed and dated, by a session, with no
  re-runnable entry. The claim rests on that record, not on anything a machine can
  repeat. This list should only shrink: entries move to ``MUTATIONS`` when someone
  writes the patch down.
* ``NOT_PROVEN`` - no mutation, said out loud. An empty-looking guard and an
  unproven one must not be indistinguishable, which is what happens when the third
  list is missing.

What the SUITE checks here (cheap, every run) is the bookkeeping: that every named
test exists, that no test is filed under two states, and - the one that matters -
that **every mutation's search pattern still occurs exactly once**. A pattern that
went stale would make the runner report SKIP, but only when someone runs it; the
suite catches it the day the code moves. Running the mutations themselves is not a
pytest job: each one costs a subprocess suite run.

Deliberately NOT checked here: whether a mutation is *aimed well*. A patch can
redden its test for the wrong reason - see the note in convention 5 about a test
that passed because a transposition broke a different field than the one it named.
"""
import ast
import glob
import os

from fakes import ROOT, check


# -- the three states ---------------------------------------------------------- #
# label -> what to break -> which single test must go red. Keep `old` long enough to
# be unambiguous and short enough to survive unrelated edits nearby.
MUTATIONS = [
    {
        "label": "upgrade: a config file stops getting defaults for keys it omits",
        "file": "beantester/settings.py",
        "old": "    s = dict(DEFAULT_SETTINGS)\n"
               "    s.update({k: _coerce_setting(k, v) for k, v in data.items()})\n"
               "    return s",
        "new": "    return {k: _coerce_setting(k, v) for k, v in data.items()}",
        "test": "test_a_config_file_from_every_release_still_loads",
    },
    {
        # The historical bug in miniature: absence collapsing into zero, where
        # zero on `buffer` means an UNBOUNDED queue.
        "label": "upgrade: an absent profile field zero-fills instead of "
                 "taking its own default",
        "file": "beantester/presets.py",
        "old": "            raw = PRESET_DEFAULTS[key]",
        "new": "            raw = 0",
        "test": "test_a_profile_from_every_release_still_loads_with_its_own_defaults",
    },
    {
        # Names a field instead of reading the registry - the exact shape the
        # guard used to have, and the one that let narrow_filter through.
        "label": "gui: is_locked names a field instead of reading start_only",
        "file": "beantester/gui/form.py",
        "old": '        return bool(FIELDS[key].start_only and getattr(self.app, "running", False))',
        "new": '        return bool(key == "duration" and getattr(self.app, "running", False))',
        "test": "test_start_only_fields_are_locked_while_a_session_runs",
    },
    {
        # "I could not check" printing as a clean bill of health - the same lie the
        # WinDivert row was fixed for, one check further down.
        "label": "doctor: an unchecked program folder reports as a pass",
        "file": "beantester/driver.py",
        "old": '    if is_admin():\n        return ("program folder", "warn",',
        "new": '    if is_admin():\n        return ("program folder", "ok",',
        "test": "test_doctor_says_when_anything_running_as_you_could_replace_the_driver",
    },
    {
        # P3-10: a 15.6 ms clock passed as fine.
        "label": "doctor: a coarse session clock reports as a pass",
        "file": "beantester/driver.py",
        "old": "    if info.resolution <= CLOCK_FINE_S:\n",
        "new": "    if info.resolution <= 1.0:\n",
        "test": "test_doctor_says_when_the_session_clock_is_too_coarse_to_time_an_impairment",
    },
    {
        # pydivert 4.0.0 loads the library this variable names at `import pydivert`,
        # inside an elevated process (measured 2026-10-20).
        "label": "driver: the variable pydivert 4 loads a library from survives the import",
        "file": "beantester/driver.py",
        "old": "os.environ.pop(_PYDIVERT_LIBRARY_VARIABLE, None)\n",
        "new": "pass\n",
        "test": "test_importing_the_package_drops_the_variable_pydivert_loads_a_library_from",
    },
    {
        # The hand-rolled quoting, restored exactly as it shipped: an argument
        # ending in a backslash escapes its own closing quote.
        "label": "winenv: relaunch quoting goes back to wrapping each argument",
        "file": "beantester/winenv.py",
        "old": "    import subprocess\n"
               "    return subprocess.list2cmdline([str(a) for a in args])",
        "new": "    return ' '.join('\"%s\"' % str(a).replace('\"', chr(92) + '\"')\n"
               "                    for a in args)",
        "test": "test_the_relaunch_quoting_survives_the_arguments_windows_reparses",
    },
    {
        # Back to str.format, which walks attributes into whatever it was given.
        "label": "i18n: a translation file gets str.format back",
        "file": "beantester/i18n.py",
        "old": "            return _FORMATTER.vformat(text, (), fmt)",
        "new": "            return text.format(**fmt)",
        "test": "test_a_translation_file_cannot_reach_inside_the_values_it_formats",
    },
    {
        # The half that was missing for years: the step's setting NAMES were
        # checked, its VALUES went to the engine untouched.
        "label": "scenario: a step's settings values stop being validated",
        "file": "beantester/scenario.py",
        "old": "            settings = validated_patch(settings)",
        "new": "            settings = dict(settings)",
        "test": "test_a_scenario_value_is_checked_when_the_file_is_opened",
    },
    {
        "label": "scenario: at goes back to float(), which accepts Infinity",
        "file": "beantester/scenario.py",
        "old": '        at = parse_number(step["at"], bounds=(0, None))',
        "new": '        at = float(step["at"])',
        "test": "test_a_scenario_step_cannot_be_scheduled_at_infinity",
    },
    {
        # The timeline dies, the session keeps impairing traffic, nobody is told.
        "label": "scenario: a broken timeline stops telling the engine",
        "file": "beantester/scenario_runner.py",
        "old": "                self.engine.worker_failed(exc)",
        "new": "                pass",
        "test": "test_a_timeline_that_breaks_takes_the_session_down_with_it",
    },
    {
        # Back to saying it first: a held console keeps the session impairing
        # traffic for as long as it is held.
        "label": "scenario: a broken timeline says so before the engine is told",
        "file": "beantester/scenario_runner.py",
        "old": "                self.engine.worker_failed(exc)\n"
               "                log(T(\"log.scenario_failed\", e=f\"{type(exc).__name__}: {exc}\"))",
        "new": "                log(T(\"log.scenario_failed\", e=f\"{type(exc).__name__}: {exc}\"))\n"
               "                self.engine.worker_failed(exc)",
        "test": "test_a_broken_timeline_stops_the_session_before_it_says_so",
    },
    {
        # The shipped stop(): a flag and a return. The thread is still between two
        # steps and applies one more set of settings after the caller moved on.
        "label": "scenario: stop() goes back to setting a flag and returning",
        "file": "beantester/scenario_runner.py",
        "old": "        thread = self._thread\n"
               "        if (thread is not None and thread.is_alive()\n"
               "                and thread is not threading.current_thread()):\n"
               "            thread.join(timeout=timeout)",
        "new": "        return",
        "test": "test_stop_returns_with_the_thread_already_gone",
    },
    {
        # Joining the calling thread raises - and raises INSIDE the net that
        # handles the timeline's own failure, because worker_failed comes back here
        # on the runner thread.
        "label": "scenario: stop() joins whichever thread called it",
        "file": "beantester/scenario_runner.py",
        "old": "                and thread is not threading.current_thread()):",
        "new": "                and True):",
        "test": "test_stopping_from_inside_the_runner_thread_does_not_raise",
    },
    {
        # start() back to clearing the stop flag over a thread it never stopped:
        # the orphan keeps applying its own timeline to the same engine.
        "label": "scenario: start() abandons the thread it already owns",
        "file": "beantester/scenario_runner.py",
        "old": "        self.stop()\n        self._wake.clear()",
        "new": "        self._wake.clear()",
        "test": "test_starting_again_leaves_no_orphan_applying_the_old_timeline",
    },
    {
        # The exact shape that walked past all four JSON loaders: RecursionError is
        # neither OSError nor ValueError, so re-raising it is the bug restored.
        "label": "jsonfile: deep nesting escapes the reader again",
        "file": "beantester/jsonfile.py",
        "old": '        raise ValueError("nesting is too deep to read") from exc',
        "new": "        raise",
        "test": "test_no_loader_can_be_taken_down_by_a_hostile_file",
    },
    {
        # `parse_constant` back to the permissive default: float("NaN") and
        # float("Infinity") are exactly what json would have produced on its own.
        "label": "jsonfile: the NaN and Infinity literals are accepted again",
        "file": "beantester/jsonfile.py",
        "old": '    raise ValueError(f"{name} is not a value a JSON file may carry")',
        "new": "    return float(name)",
        "test": "test_no_loader_can_be_taken_down_by_a_hostile_file",
    },
    {
        "label": "jsonfile: the size limit stops being checked",
        "file": "beantester/jsonfile.py",
        "old": "    size = os.path.getsize(path)                     "
               "# OSError if it is not there",
        "new": "    size = 0",
        "test": "test_no_loader_can_be_taken_down_by_a_hostile_file",
    },
    {
        # The name that shipped: derived from the target, so two writers of one
        # file are two writers of one temp file. This is not an invented break.
        "label": "jsonfile: the temp file gets a predictable name again",
        "file": "beantester/paths.py",
        "old": ("        handle, tmp = tempfile.mkstemp(dir=directory, prefix=name + \".\", "
                "suffix=\".tmp\")\n"),
        "new": ("        tmp = path + \".tmp\"\n"
                "        handle = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)\n"),
        "test": "test_two_writers_do_not_share_one_temp_file",
    },
    {
        # TypeError back out of the tuple: a value json has no rule for escapes
        # the writer again, past its own temp-file cleanup.
        "label": "jsonfile: a value json cannot write escapes the writer",
        "file": "beantester/jsonfile.py",
        "old": "    except (OSError, TypeError, ValueError) as e:",
        "new": "    except (OSError, ValueError) as e:",
        "test": "test_a_value_json_cannot_write_is_an_error_not_a_crash",
    },
    {
        "label": "paths: two copies migrate through one temp file again",
        "file": "beantester/paths.py",
        "old": ("        handle, tmp = tempfile.mkstemp(dir=directory, prefix=name + \".\", "
                "suffix=\".tmp\")\n"),
        "new": ("        tmp = path + \".tmp\"\n"
                "        handle = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)\n"),
        "test": "test_two_copies_migrating_at_once_do_not_share_one_temp_file",
    },
    {
        # The 2026-08-26 report in one line. "The screen" is SM_CXSCREEN on
        # Windows, which is the PRIMARY monitor whatever the window is on, so this
        # patch is not an invented break: it is the code that shipped.
        "label": "gui: the tooltip bubble is clamped to the primary monitor again",
        "file": "beantester/gui/tooltip.py",
        "old": "                                  _bounds_for(widget, x_root, y_root))",
        "new": "                                  (0, 0, widget.winfo_screenwidth() or 1920,\n"
               "                                   widget.winfo_screenheight() or 1080))",
        "test": "test_the_bubble_opens_on_the_monitor_the_widget_is_on",
    },
    {
        # The caller half of the same fix: `geometry_fits` grew an argument, and
        # the quiet way to lose the fix is to stop passing it - the default is the
        # old primary-screen answer, so nothing looks broken.
        "label": "gui: the main window validates its geometry against the primary screen",
        "file": "beantester/gui/app.py",
        "old": "                                     screen_w, screen_h, winenv.monitor_work_area)\n",
        "new": "                                     screen_w, screen_h)\n",
        "test": "test_the_main_window_goes_back_to_the_second_monitor_it_was_left_on",
    },
    {
        "label": "gui: a panel centres on the primary monitor, not on the app's",
        "file": "beantester/gui/windows.py",
        "old": "            x, y = centred_in(self._app_monitor(screen_w, screen_h), width, height)",
        "new": "            x, y = centred_in((0, 0, screen_w, screen_h), width, height)",
        "test": "test_a_window_opens_on_the_monitor_the_application_is_on",
    },
    {
        "label": "gui: a panel forgets a position that is not on the primary screen",
        "file": "beantester/gui/windows.py",
        "old": "        if saved and screen_w and geometry_fits(saved, screen_w, screen_h,\n"
               "                                                winenv.monitor_work_area):",
        "new": "        if saved and screen_w and geometry_fits(saved, screen_w, screen_h):",
        "test": "test_a_window_opens_on_the_monitor_the_application_is_on",
    },
    {
        # The SBOM could not name the tool that froze the binary, whose bootloader
        # ships inside it under its own licence.
        "label": "sbom: the registry stops asking for the PyInstaller version",
        "file": "beantester/legal.py",
        "old": '        elif name.startswith("PyInstaller"):\n'
               "            version = _pyinstaller_version()\n",
        "new": "",
        "test": "test_the_sbom_names_the_pyinstaller_that_froze_the_build",
    },
    {
        # The other direction, which matters more: inside the shipped exe there is
        # no PyInstaller to ask, and the answer there must stay "no assertion".
        "label": "sbom: an absent build tool gets an invented version",
        "file": "beantester/legal.py",
        "old": '        return "bundled"\n\n\ndef _ebpfdivert_version():',
        "new": '        return "0.0.0"\n\n\ndef _ebpfdivert_version():',
        "test": "test_a_build_tool_that_is_not_installed_is_not_invented",
    },
    {
        # The one defect in this work that CI found and this machine could not:
        # relpath raises across drives, and the Windows runner keeps the repo and
        # the temp directory on different ones.
        "label": "packaging: the renderer raises when its output is on another drive",
        "file": "tools/build_packages.py",
        "old": "    try:\n        return os.path.relpath(path, ROOT)\n"
               "    except ValueError:\n        return path\n",
        "new": "    return os.path.relpath(path, ROOT)\n",
        "test": "test_rendering_onto_another_drive_is_not_a_crash",
    },
    {
        # The only place the interface answers "where are my profiles". This guard
        # was VACUOUS at first: it asserted the path alone, and from sources the
        # data directory is the project root, which is a prefix of the licence-texts
        # path shown two lines below - so another line satisfied it. It now asserts
        # the whole rendered sentence.
        "label": "about: the window stops naming the user's data directory",
        "file": "beantester/gui/panels/about.py",
        "old": '        text.insert("end", "\\n" + T("about.data_dir", '
               'path=user_data_dir()) + "\\n")\n',
        "new": "",
        "test": "test_the_about_window_says_where_the_users_files_are",
    },
    {
        # The line moved into driver.format_doctor (2026-09-23), which --doctor and
        # the Tools tab's report both print through; the CLI test still reads it.
        "label": "doctor: stops printing where the user's files are",
        "file": "beantester/driver.py",
        "old": '    lines.append(f"user files: {data_dir}")\n',
        "new": "",
        "test": "test_doctor_says_where_the_users_own_files_are",
    },
    {
        # Back onto the UI thread: a full filter and sort with no row cap, then a
        # row-by-row CSV write, on a table that may hold 200 000 flows.
        "label": "gui: the connection export is run inline instead of started",
        "file": "beantester/gui/csv_export.py",
        "old": "    worker.start()\n    return worker",
        "new": "    worker.run()\n    return worker",
        "test": "test_the_connection_export_does_not_run_on_the_ui_thread",
    },
    {
        # One fixed path, two workers: whichever finishes last publishes, and the
        # other one's file is gone. Easier to hit now that the window stays
        # responsive during the write.
        "label": "gui: two clicks can start two exports of the same snapshot",
        "file": "beantester/gui/csv_export.py",
        "old": ("    if not _EXPORT_LOCK.acquire(blocking=False):\n"
                "        # Two clicks, one snapshot. Refusing out loud beats two workers"
                " writing\n"
                "        # the same rows, the first of them into a file nobody asked for"
                " twice.\n"
                '        app.log(T("log.conns_export_busy"))\n'
                "        return None\n"),
        "new": "    _EXPORT_LOCK.acquire(blocking=False)\n",
        "test": "test_a_second_export_is_refused_while_the_first_is_still_writing",
    },
    {
        # The split that lets one filtering pass answer both the sorted view and
        # the footer's total. A half that stops filtering makes them disagree.
        "label": "views: the filtering half of the split stops filtering",
        "file": "beantester/views.py",
        "old": "    return _filter_connections(conns, query, proc_map)\n\n\ndef sum_traffic",
        "new": "    return list(conns)\n\n\ndef sum_traffic",
        "test": "test_the_split_halves_agree_with_the_pair_they_replace",
    },
    {
        # `_pending` is cleared here or by poll() reading a result, so a build that
        # ends any other way wedges the table for the rest of the session.
        "label": "gui: a model build that fails oddly wedges the table for good",
        "file": "beantester/gui/model_worker.py",
        "old": "        except BaseException as exc:",
        "new": "        except Exception as exc:",
        "test": "test_a_build_that_fails_outside_Exception_does_not_wedge_the_table",
    },
    {
        # Back to a rebuild that destroys every widget without telling the pages,
        # leaving their after() timers armed against commands Tk has deleted.
        "label": "gui: a language switch stops telling the pages to put their timers away",
        "file": "beantester/gui/app.py",
        "old": "        if getattr(self, \"pages\", None):\n            teardown_pages(self)\n",
        "new": "",
        "test": "test_a_language_switch_cancels_what_the_pages_had_scheduled",
    },
    {
        # The guard that reads as thorough and is not: a DESTROYED Tk widget is not
        # None, so `box is None` passes and every call after it raises TclError.
        "label": "gui: the log box guard trusts the attribute instead of the widget",
        "file": "beantester/gui/logview.py",
        "old": "        try:\n            return bool(box.winfo_exists())",
        "new": "        try:\n            return True",
        "test": "test_logging_into_a_destroyed_box_is_not_an_error",
    },
    {
        # `crashlog.record` deduplicates and counts. The dialog deduplicated
        # nothing, so a binding firing in a series stacked modal windows.
        "label": "gui: every occurrence of one fault opens its own modal window again",
        "file": "beantester/gui/app.py",
        "old": "        if key in self._ui_errors_shown:\n            return\n",
        "new": "",
        "test": "test_one_window_per_fault_not_one_per_occurrence",
    },
    {
        # The shipped P0: every tick pushed the RAW target field to the engine, so
        # an emptied or half-typed field switched targeting off without Apply.
        "label": "gui: the tick pushes the target field to the engine again",
        "file": "beantester/gui/app.py",
        "old": "                self._refresh_target_verdict()\n            else:",
        "new": "                self._refresh_target_verdict()\n"
               "                __import__(\"beantester.settings\", fromlist=[\"x\"])"
               ".apply_targeting(self.engine, "
               "str(self.vars[\"target\"].get()).strip(), announce=False)\n"
               "            else:",
        "test": "test_a_row_action_fills_the_form_and_does_not_reach_a_running_engine",
    },
    {
        # Back to the banner that said the opposite of the truth: a target that
        # could not be used leaves EVERY connection impaired, not none.
        "label": "gui: an unusable target is reported as impairing nothing",
        "file": "beantester/gui/app.py",
        "old": 'T("fields.target_all_traffic") if self._applied_target else "")',
        "new": 'T("fields.target_no_match") if self._applied_target else "")',
        "test": "test_a_target_that_cannot_be_used_says_everything_is_impaired",
    },
    {
        "label": "gui: START forgets which target it applied",
        "file": "beantester/gui/app.py",
        "old": "        self._applied_target = str(s.get(\"target\", \"\")).strip()\n"
               "        self._sync_running_ui()",
        "new": "        self._applied_target = \"\"\n"
               "        self._sync_running_ui()",
        "test": "test_a_target_that_cannot_be_used_says_everything_is_impaired",
    },
    {
        "label": "gui: Apply changes forgets which target it applied",
        "file": "beantester/gui/app.py",
        "old": "        session_repro.apply(self, s)\n"
               "        self._applied_target = str(s.get(\"target\", \"\")).strip()",
        "new": "        session_repro.apply(self, s)",
        "test": "test_a_target_that_cannot_be_used_says_everything_is_impaired",
    },
    {
        # "Every connection is being impaired" must not outlive the session.
        "label": "gui: the target banner stays up after STOP",
        "file": "beantester/gui/app.py",
        "old": "                self._pending_target_warning = \"\"   "
               "# nothing is impaired when stopped",
        "new": "                pass",
        "test": "test_a_target_that_cannot_be_used_says_everything_is_impaired",
    },
    {
        # The exact shape before 2026-09-02: the put outside the try, and a catch
        # narrow enough for anything else to escape past it - which leaves
        # `_transition` set forever and START/STOP dead for the life of the window.
        "label": "gui: a transition worker can end without ever feeding the queue",
        "file": "beantester/gui/app.py",
        "old": ("            err = None\n"
                "            try:\n"
                "                work()\n"
                "            except BaseException as e:  # carried to the main thread,"
                " never swallowed\n"
                "                err = e\n"
                "            finally:\n"
                "                self._ui_queue.put((kind, err))"),
        "new": ("            try:\n"
                "                work()\n"
                "                err = None\n"
                "            except Exception as e:\n"
                "                err = e\n"
                "            self._ui_queue.put((kind, err))"),
        "test": "test_a_start_that_fails_outside_Exception_still_gives_the_button_back",
    },
    {
        # Back to the watchdog as it stood before 2026-09-02, which asked
        # `is_alive()` and nothing else - so a thread spinning in a regular
        # expression or blocked on a driver that stopped answering was healthy.
        "label": "engine: the watchdog stops noticing a capture thread that stalled",
        "file": "beantester/engine.py",
        "old": "            if self._capture_has_stalled():",
        "new": "            if False:",
        "test": "test_a_capture_thread_that_is_alive_but_no_longer_moving_fails_open",
    },
    {
        # The shipped order before 2026-09-28: say it, then stop. A console held by
        # a text selection kept the session running past its --duration.
        "label": "engine: the deadline is said before the session is stopped",
        "file": "beantester/engine.py",
        "old": "                self._worker_stop(\n"
               "                    \"duration\", (T(\"log.duration_reached\", "
               "v=f\"{self._duration:g}\"),), session)",
        "new": "                self.log(T(\"log.duration_reached\", v=f\"{self._duration:g}\"))\n"
               "                self._worker_stop(\"duration\", session=session)",
        "test": "test_a_stop_closes_the_divert_while_the_log_is_still_blocked",
    },
    {
        # The fault line said by the worker before it asks for the stop: every
        # watchdog fault and the foreign-worker door hold the divert open again.
        "label": "engine: a fault is said before the session is stopped",
        "file": "beantester/engine.py",
        "old": "        say = (*lead, T(\"log.engine_fault\", e=str(error)))",
        "new": "        self._say((*lead, T(\"log.engine_fault\", e=str(error))))\n"
               "        say = ()",
        "test": "test_a_stop_closes_the_divert_while_the_log_is_still_blocked",
    },
    {
        # The stop itself says why before it closes - the callers hand the lines
        # over correctly and it still waits for the log.
        "label": "engine: a stop says why before it closes the divert",
        "file": "beantester/engine.py",
        "old": "        if self._divert is not None:\n"
               "            # The session's own handle",
        "new": "        self._say(say)\n"
               "        say = ()\n"
               "        if self._divert is not None:\n"
               "            # The session's own handle",
        "test": "test_a_stop_closes_the_divert_while_the_log_is_still_blocked",
    },
    {
        # The first version of this fix: said at the divert close, before the rest
        # of the teardown - a held log kept the timer request, the switch interval
        # and the atexit entry until it moved.
        "label": "engine: a stop says why before the rest of its teardown",
        "file": "beantester/engine.py",
        "old": "        self.log_event(\"STOP\", self.EVENT_BY_REASON.get(reason, "
               "\"events.stopped\"))",
        "new": "        self._say(say)\n"
               "        say = ()\n"
               "        self.log_event(\"STOP\", self.EVENT_BY_REASON.get(reason, "
               "\"events.stopped\"))",
        "test": "test_a_stop_closes_the_divert_while_the_log_is_still_blocked",
    },
    {
        # START's failure handler said its fault first, then stopped.
        "label": "engine: a failed start says its fault before stopping",
        "file": "beantester/engine.py",
        "old": "            self._stop_locked(\"fault\", say=(T(\"log.engine_fault\", e=str(exc)),))",
        "new": "            self.log(T(\"log.engine_fault\", e=str(exc)))\n"
               "            self._stop_locked(\"fault\")",
        "test": "test_a_stop_closes_the_divert_while_the_log_is_still_blocked",
    },
    {
        # The capture thread said the recv error itself before asking for the stop.
        "label": "engine: a recv error is said before the stop",
        "file": "beantester/engine.py",
        "old": "                    self._fail_stop(e, lead=(f\"{T('log.recv_error')}: {e}\",), "
               "session=session)",
        "new": "                    self.log(f\"{T('log.recv_error')}: {e}\")\n"
               "                    self._fail_stop(e, session=session)",
        "test": "test_a_stop_closes_the_divert_while_the_log_is_still_blocked",
    },
    {
        # The sink's exception reaches the watchdog again: it dies on the deadline
        # line and the session never stops.
        "label": "engine: a log that raises escapes into the caller again",
        "file": "beantester/engine.py",
        "old": "        try:\n"
               "            self._log_fn(msg)\n"
               "        except Exception as _exc:\n"
               "            crashlog.note(_exc, \"engine.log\")",
        "new": "        self._log_fn(msg)",
        "test": "test_a_log_that_raises_cannot_cancel_a_stop",
    },
    {
        # The other direction, and the more expensive one to get wrong: without the
        # phase, a thread parked in recv() on a link with no traffic looks exactly
        # like a stalled one, and the watchdog would kill a healthy session.
        "label": "engine: the stall check forgets which side of recv the thread is on",
        "file": "beantester/engine.py",
        "old": "        if self._cap_beat_at is None or self._cap_waiting:",
        "new": "        if self._cap_beat_at is None:",
        "test": "test_a_quiet_link_is_never_mistaken_for_a_stalled_capture_thread",
    },
    {
        # Back to the state before 2026-09-02: `re.compile` succeeding was the
        # whole check, so a pattern that parses but never finishes went straight
        # onto the capture thread.
        "label": "matchers: a pattern that cannot finish is no longer refused",
        "file": "beantester/matchers.py",
        "old": "    if _blows_the_budget(rx) and _blows_the_budget(rx):",
        "new": "    if False:",
        "test": "test_a_pattern_that_cannot_finish_is_refused_at_parse_time",
    },
    {
        # The other way to make the guard useless without touching its call: stop
        # the ladder before it reaches a length where backtracking shows. The
        # budget cannot be loosened instead - a mutant with no ceiling would run
        # the explosive pattern at 45 characters and hang the suite rather than
        # fail it.
        "label": "matchers: the probe ladder stops before backtracking shows",
        "file": "beantester/matchers.py",
        "old": "_REGEX_PROBE_LENGTHS = (6, 8, 10, 12, 14, 16, 20, 24, 32, 45)",
        "new": "_REGEX_PROBE_LENGTHS = (6,)",
        "test": ("test_a_pattern_that_cannot_finish_leaves_the_table_search"
                 "_answering_normally"),
    },
    {
        # Back to a ladder of bare runs, which the pattern matches: every repeat
        # inside a repeat that fails only at its end walks through again.
        "label": "matchers: the probe forgets the character after the run",
        "file": "beantester/matchers.py",
        "old": "_REGEX_PROBE_TAILS = (\"\", \"!\")",
        "new": "_REGEX_PROBE_TAILS = (\"\",)",
        "test": "test_a_pattern_that_fails_only_at_its_end_is_refused_too",
    },
    {
        # OverflowError and RecursionError escape `parse_matcher` again.
        "label": "matchers: only re.error becomes a ValueError again",
        "file": "beantester/matchers.py",
        "old": "    except (re.error, OverflowError, RecursionError) as exc:",
        "new": "    except re.error as exc:",
        "test": "test_a_pattern_the_parser_cannot_build_is_a_value_error_on_every_kind",
    },
    {
        # Every compile judges again: the form's "yes" and Apply's answer can differ.
        "label": "matchers: an accepted pattern is judged again at every compile",
        "file": "beantester/matchers.py",
        "old": "@functools.lru_cache(maxsize=256)\ndef _accepted_regex(pattern):",
        "new": "def _accepted_regex(pattern):",
        "test": "test_an_accepted_pattern_is_not_judged_again",
    },
    {
        # The shipped tolerance: a destination that could not be read is switched
        # OFF, which impairs everything.
        "label": "settings: a bad destination at apply switches it off again",
        "file": "beantester/settings.py",
        "old": "            log(f\"{T('log.filter_skipped')}: {e}\")\n"
               "            dest = None",
        "new": "            log(f\"{T('log.filter_skipped')}: {e}\")\n"
               "            dest = (False, *compile_endpoint(None, None))",
        "test": "test_a_bad_destination_at_apply_leaves_the_previous_one_in_place",
    },
    {
        "label": "settings: a bad block at apply switches blocking off again",
        "file": "beantester/settings.py",
        "old": "        if block is not None:\n"
               "            engine.set_block(*block)",
        "new": "        engine.set_block(*(block or (False, *compile_endpoint(None, None),"
               " False)))",
        "test": "test_a_bad_block_at_apply_leaves_the_previous_one_in_place",
    },
    {
        # Targeting switched off by an expression that could not be read: every
        # connection in the filter impaired.
        "label": "settings: a bad target at apply switches targeting off again",
        "file": "beantester/settings.py",
        "old": "            return engine.targeting()",
        "new": "            engine.set_target(False)\n"
               "            return None",
        "test": "test_apply_targeting_logs_and_keeps_the_target_on_a_bad_expression",
    },
    {
        # P3-7c: the NDJSON sample without the MTU and link-flap drops.
        "label": "cli: the NDJSON sample leaves out the MTU and flap drops",
        "file": "beantester/cli.py",
        "old": '                drop_mtu=s["drop_mtu"], drop_flap=s["drop_flap"],\n',
        "new": "",
        "test": "test_every_drop_a_reason_can_name_is_in_each_sample",
    },
    {
        # P3-7c: the same two left out of the text line.
        "label": "cli: the text sample leaves out the MTU and flap drops",
        "file": "beantester/cli.py",
        "old": "f\"block={s['drop_block']} mtu={s['drop_mtu']} flap={s['drop_flap']} \"",
        "new": "f\"block={s['drop_block']} \"",
        "test": "test_every_drop_a_reason_can_name_is_in_each_sample",
    },
    {
        # CodeRabbit on PR #247: both numbers present under swapped labels.
        "label": "cli: the text sample swaps the MTU and flap labels",
        "file": "beantester/cli.py",
        "old": "f\"block={s['drop_block']} mtu={s['drop_mtu']} flap={s['drop_flap']} \"",
        "new": "f\"block={s['drop_block']} mtu={s['drop_flap']} flap={s['drop_mtu']} \"",
        "test": "test_every_drop_a_reason_can_name_is_in_each_sample",
    },
    {
        # Back to the check as it stood before 2026-09-02, which is the exact
        # shape that let NaN through: `float('nan') <= 0` is False.
        "label": "cli: the report interval is only checked for being above zero",
        "file": "beantester/cli.py",
        "old": "if not (0 < interval <= MAX_INTERVAL_S):",
        "new": "if interval <= 0:",
        "test": ("test_the_report_interval_is_refused_while_it_is_still_a_number"
                 "_on_a_command_line"),
    },
    {
        "label": "doctor: the JSON report loses the data_dir field",
        "file": "beantester/cli.py",
        "old": 'log.data(dict(event="doctor", ok=ok, data_dir=where,',
        "new": 'log.data(dict(event="doctor", ok=ok,',
        "test": "test_doctor_says_where_the_users_own_files_are",
    },
    {
        # Without this field WinGet reaches the exe through a symlink, which severs
        # it from the _internal directory it cannot run without. The package would
        # install cleanly and then fail to start.
        "label": "packaging: the winget manifest drops ArchiveBinariesDependOnPath",
        "file": "packaging/winget/installer.yaml.in",
        "old": "ArchiveBinariesDependOnPath: true\n",
        "new": "",
        "test": "test_the_winget_manifest_keeps_the_exe_with_its_siblings",
    },
    {
        # Convention 34 in the place it is easiest to break: a manifest with a
        # hand-typed version still parses, and still points at the wrong build.
        "label": "packaging: a version number is typed into a manifest",
        "file": "packaging/winget/version.yaml.in",
        "old": "PackageVersion: {{VERSION}}",
        "new": "PackageVersion: 0.4.0",
        "test": "test_no_package_source_carries_a_version_number",
    },
    {
        # This one SURVIVED at first: the guard searched the whole file, so the
        # comment explaining the call satisfied it after the call itself was gone.
        # The fix was to the test, which now reads only lines that invoke the exe.
        "label": "packaging: the chocolatey hook stops releasing the driver",
        "file": "packaging/chocolatey/tools/chocolateybeforemodify.ps1.in",
        "old": "& $exe --cleanup-driver | Write-Host",
        "new": "& $exe --version | Write-Host",
        "test": "test_the_chocolatey_scripts_release_the_driver_before_a_change",
    },
    {
        # The Start Menu entry, WinGet half. Older clients keep the FIRST applicable
        # installer, so a zip listed ahead of the MSI is a fresh install with no
        # Start Menu entry again - the fault this whole change exists to remove.
        "label": "packaging: winget offers the zip ahead of the MSI again",
        "file": "packaging/winget/installer.yaml.in",
        "old": "Installers:\n- Architecture: x64\n  InstallerType: wix\n",
        "new": "Installers:\n- Architecture: x64\n  InstallerType: zip\n"
               "  NestedInstallerType: portable\n  InstallerUrl: {{URL}}\n"
               "  InstallerSha256: {{SHA256_UPPER}}\n"
               "- Architecture: x64\n  InstallerType: wix\n",
        "test": "test_a_fresh_winget_install_gets_the_msi",
    },
    {
        # Measured: with the MSI alone, upgrading a portable install ends in "No
        # applicable installer found". The zip entry is what existing installs
        # upgrade through.
        "label": "packaging: winget drops the portable installer existing installs need",
        "file": "packaging/winget/installer.yaml.in",
        "old": "  InstallerType: zip\n  NestedInstallerType: portable\n",
        "new": "  InstallerType: wix\n",
        "test": "test_existing_winget_installs_keep_their_upgrade_path",
    },
    {
        # At the root a field is inherited by every installer, the MSI included.
        "label": "packaging: a portable-only field moves back to the manifest root",
        "file": "packaging/winget/installer.yaml.in",
        "old": "ReleaseDate: {{RELEASE_DATE}}\n",
        "new": "ReleaseDate: {{RELEASE_DATE}}\nNestedInstallerType: portable\n",
        "test": "test_existing_winget_installs_keep_their_upgrade_path",
    },
    {
        # WinGet matches the installed MSI against this value EXACTLY, and the
        # registry spells it with braces. Without them the match fails quietly.
        "label": "packaging: the MSI's UpgradeCode reaches winget without its braces",
        "file": "tools/build_packages.py",
        "old": '        "UPGRADE_CODE_BRACED": "{" + MSI_UPGRADE_CODE + "}",\n',
        "new": '        "UPGRADE_CODE_BRACED": MSI_UPGRADE_CODE,\n',
        "test": "test_winget_recognises_its_msi_by_the_code_that_never_changes",
    },
    {
        # Without the named refusal the generic "unknown placeholder" fires, which
        # sends the reader looking for a typo instead of the missing MSI line.
        "label": "packaging: a sums file without the MSI is not refused by name",
        "file": "tools/build_packages.py",
        "old": '        if msi is None and any(name.startswith("MSI_") for name in wanted):\n',
        "new": "        if False:\n",
        "test": "test_a_sums_file_without_the_msi_cannot_make_the_winget_manifest",
    },
    {
        # The renderer used to write each package as it went; a refusal half-way
        # left the earlier ones on disk, looking like a finished render.
        "label": "packaging: a refused render leaves the packages written so far",
        "file": "tools/build_packages.py",
        "old": "        rendered.append((os.path.join(OUT_DIR, relative)"
               "[: -len(TEMPLATE_SUFFIX)], text))\n",
        "new": "        early = os.path.join(OUT_DIR, relative)[: -len(TEMPLATE_SUFFIX)]\n"
               "        os.makedirs(os.path.dirname(early), exist_ok=True)\n"
               "        with open(early, \"w\", encoding=\"utf-8\") as f:\n"
               "            f.write(text)\n"
               "        rendered.append((early, text))\n",
        "test": "test_a_sums_file_without_the_msi_cannot_make_the_winget_manifest",
    },
    {
        # Raised by CodeRabbit on PR #253: a digest that is not 64 hex digits rode
        # straight into InstallerSha256 and the Chocolatey checksum.
        "label": "packaging: a damaged checksum reaches the manifests",
        "file": "tools/build_packages.py",
        "old": "            if not SHA256_HEX.fullmatch(digest):\n",
        "new": "            if False:\n",
        "test": "test_a_damaged_checksum_is_refused",
    },
    {
        # Two lines for one asset means two sums files were concatenated.
        "label": "packaging: a second zip line silently replaces the first",
        "file": "tools/build_packages.py",
        "old": "            if suffix in found:\n",
        "new": "            if False:\n",
        "test": "test_two_lines_for_one_asset_are_refused",
    },
    {
        # Phase B renders the MSI's source BEFORE the MSI exists, from a sums file
        # holding the zip alone - and the WinGet manifest refuses that file.
        "label": "release: the signing ritual renders every package before the MSI exists",
        "file": "tools/sign_release.py",
        "old": '"--sums", sums_path, "--version", version, "--only", "msi"])',
        "new": '"--sums", sums_path, "--version", version])',
        "test": "test_the_render_before_signing_needs_no_msi",
    },
    {
        # The Start Menu entry, Chocolatey half: Chocolatey itself adds a shim to
        # PATH and nothing to the Start Menu (measured from the public feed).
        "label": "packaging: chocolatey stops adding the Start Menu entry",
        "file": "packaging/chocolatey/tools/chocolateyinstall.ps1.in",
        "old": "    Install-ChocolateyShortcut `\n",
        "new": "    Write-Verbose `\n",
        "test": "test_the_chocolatey_package_adds_a_start_menu_entry",
    },
    {
        # With the MSI installed too, the entry is the MSI's: overwriting it hands it
        # to Chocolatey, whose uninstall then deletes the MSI's only entry.
        "label": "packaging: chocolatey overwrites the Start Menu entry of another install",
        "file": "packaging/chocolatey/tools/chocolateyinstall.ps1.in",
        "old": "if ($owner) {\n",
        "new": "if ($false) {\n",
        "test": "test_neither_chocolatey_script_touches_an_entry_it_does_not_own",
    },
    {
        "label": "packaging: chocolatey's uninstall deletes an entry it does not own",
        "file": "packaging/chocolatey/tools/chocolateyuninstall.ps1.in",
        "old": "    if ($target -and $target.StartsWith($toolsDir + '\\', "
               "[System.StringComparison]::OrdinalIgnoreCase)) {\n",
        "new": "    if ($true) {\n",
        "test": "test_neither_chocolatey_script_touches_an_entry_it_does_not_own",
    },
    {
        # A name of its own would be a second "Bean Network Tester" beside the MSI's
        # entry, and the foreign-entry rule would never see the MSI's file.
        "label": "packaging: chocolatey's Start Menu entry gets a name of its own",
        "file": "packaging/chocolatey/tools/chocolateyinstall.ps1.in",
        "old": "$shortcut = Join-Path ([Environment]::GetFolderPath('CommonPrograms')) "
               "'{{APP_NAME}}.lnk'\n",
        "new": "$shortcut = Join-Path ([Environment]::GetFolderPath('CommonPrograms')) "
               "'{{APP_NAME}} (Chocolatey).lnk'\n",
        "test": "test_the_start_menu_entry_has_one_name_for_every_installer",
    },
    {
        # The tagline is website copy inside a single-quoted PowerShell string.
        "label": "packaging: an apostrophe in the tagline reaches PowerShell undoubled",
        "file": "tools/build_packages.py",
        "old": "        \"TAGLINE_PS\": tagline.replace(\"'\", \"''\"),\n",
        "new": "        \"TAGLINE_PS\": tagline,\n",
        "test": "test_an_apostrophe_in_the_tagline_cannot_break_the_install_script",
    },
    {
        # A parse error is an install that fails on every machine, and no text check
        # sees one. Windows PowerShell 5.1 is what Chocolatey runs - and what the
        # mutation job's windows runner has.
        "label": "packaging: a chocolatey script stops parsing",
        "file": "packaging/chocolatey/tools/chocolateyinstall.ps1.in",
        "old": "    $ours = $target -and",
        "new": "    $ours = ($target -and",
        "test": "test_the_rendered_chocolatey_scripts_parse_in_windows_powershell",
    },
    {
        # The message that answers "where is my file". It was the basename while the
        # file sat next to the exe, and nothing else on screen names the directory.
        "label": "csv: the export log names the file but not where it went",
        "file": "beantester/gui/csv_export.py",
        "old": "app.log(f\"{T('log.conns_saved_to')} {path} ({len(rows)})\")",
        "new": "app.log(f\"{T('log.conns_saved_to')} {os.path.basename(path)} ({len(rows)})\")",
        "test": "test_both_exports_tell_the_user_the_whole_path",
    },
    {
        # The whole point of moving the user files: a package manager owns the
        # install directory and wipes it on upgrade. This is the old behaviour
        # put back, which is also what any writability probe would degrade into.
        "label": "paths: a frozen build writes user files next to the executable again",
        "file": "beantester/paths.py",
        "old": "    return os.path.join(_local_app_data(), TOOL_ID)",
        "new": "    return executable_dir()",
        "test": "test_a_frozen_build_keeps_no_user_file_next_to_the_executable",
    },
    {
        # The display's source order. Reversed, a connection row names whatever a
        # snapshot taken a few times a second last saw, while the gate is judging
        # by the live map - the exact reported shape, from the other direction.
        "label": "attribution: the display asks the poller before the live map",
        "file": "beantester/engine.py",
        "old": "        watcher = self._socketwatch      # read ONCE: stop() clears it concurrently\n"
               "        if watcher is not None:\n"
               "            pid = watcher.pid_for(local_port)\n"
               "            if pid is not None:\n"
               "                return pid\n"
               "        return self._ports.pid_for(local_port)\n",
        "new": "        pid = self._ports.pid_for(local_port)\n"
               "        if pid is not None:\n"
               "            return pid\n"
               "        watcher = self._socketwatch\n"
               "        return watcher.pid_for(local_port) if watcher is not None else None\n",
        "test": "test_the_gate_and_the_display_agree_whenever_the_live_map_knows_the_port",
    },
    {
        # A fifth consumer inherits the fallback silently. This is the entry that
        # makes the guard a RULE rather than a check on two functions.
        "label": "attribution: a new consumer of the owner lookup appears",
        "file": "beantester/engine.py",
        "old": "    def stats_snapshot(self):\n",
        "new": "    def owner_hint(self, port):\n"
               "        return self._live_pid(port)\n\n"
               "    def stats_snapshot(self):\n",
        "test": "test_every_consumer_of_the_owner_lookup_is_one_this_file_knows_about",
    },
    {
        # The gate's side of the same rule. It SURVIVED at first: the real
        # process-wide poller answers None for an unused port, so the fallback was
        # invisible until the test made that poller answer.
        "label": "attribution: the gate grows a second source underneath",
        "file": "beantester/targeting.py",
        "old": "        pid = pid_for(port)\n        return pid is not None and pid in self._pids\n",
        "new": "        pid = pid_for(port)\n"
               "        if pid is None:\n"
               "            from . import portmap\n"
               "            pid = portmap.default_table().pid_for(port)\n"
               "        return pid is not None and pid in self._pids\n",
        "test": "test_the_gate_resolves_against_exactly_one_table",
    },
    {
        # Widget creation during Tk's destroy cascade, on a path bound to
        # <Destroy>. Reproduced on real Tk before the fix (see _hide_bubble).
        "label": "gui: hiding a bubble goes back to the path that CREATES one",
        "file": "beantester/gui/tooltip.py",
        "old": "        entry = _BUBBLES.get(str(widget.winfo_toplevel()))",
        "new": "        entry = _bubble_for(widget)",
        "test": "test_hiding_a_bubble_never_builds_a_window",
    },
    {
        # The cache is keyed by toplevel NAME and Tk does not reuse names.
        "label": "gui: dead bubble windows stop being pruned",
        "file": "beantester/gui/tooltip.py",
        "old": "    for dead in [k for k, e in _BUBBLES.items() if not _alive(e)]:\n"
               "        del _BUBBLES[dead]\n",
        "new": "",
        "test": "test_dead_bubbles_do_not_pile_up_across_windows",
    },
    {
        # A ratchet frozen one above the truth allows the next arrival in
        # silence - which is the drift it exists to catch, wearing its badge.
        "label": "ratchet: the crowd count is frozen looser than the measurement",
        "file": "tests/test_code_shape.py",
        # Re-anchored 2026-10-14 (1 -> 2, engine.py joined the band when the
        # page buttons left app.py) and 2026-10-20 (2 -> 3, cli.py joined it when
        # the window's rights questions left app.py) and 2026-11-13 (3 -> 5,
        # portmap.py and nettools/nat.py joined it when the UX audit's carve-outs
        # left app.py) - the owner's decisions. Same proof: a count frozen looser
        # than the measurement is caught by the equality half.
        "old": "FILES_NEAR_CEILING = 5          # gui/app.py",
        "new": "FILES_NEAR_CEILING = 6          # gui/app.py",
        "test": "test_the_crowd_counts_are_not_set_so_loosely_that_they_never_fire",
    },
    {
        # The same knob on the complexity axis, which had no crowd count at all
        # until 2026-08-21: `max-complexity` watches the single most branching
        # function and cannot see the runners-up climbing together underneath it.
        "label": "ratchet: the complexity crowd count is frozen looser than the measurement",
        "file": "tests/test_code_shape.py",
        # Re-anchored 2026-08-31 (3 -> 5), 2026-09-06 (5 -> 4, when
        # `_run_session` was split into three phases and left the band) and
        # 2026-10-02 (4 -> 3, `_capture_loop` left it - performance review R-1).
        # The mutation still proves the same thing - a count frozen looser than
        # today's measurement is caught by the equality half of that test, not by
        # the "at most" half. Re-anchoring is the routine cost of a pattern that
        # pins exact source text; a stale one reports SKIP, which reads like a
        # result and is not one.
        "old": "COMPLEX_NEAR_CEILING = 3    # decide, settings_summary, test_layering._module_level",
        "new": "COMPLEX_NEAR_CEILING = 6    # decide, settings_summary, test_layering._module_level",
        "test": "test_nothing_else_is_creeping_up_on_the_complexity_ceiling",
    },
    {
        # A rule deleted from `select` to turn a red build green is a check that
        # vanished - and a check that has vanished cannot fail to announce itself.
        "label": "ruff: a selected rule quietly leaves the configuration",
        "file": "pyproject.toml",
        "old": 'select = ["F", "B", "S", "ASYNC", "C90", "PLR0913"]',
        "new": 'select = ["F", "B", "S", "ASYNC", "C90"]',
        "test": "test_the_selected_rules_only_ever_grow",
    },
    {
        # The notice exists because a cron is easy to miss. Pointed at pull
        # requests it becomes an issue factory instead - one per pull request -
        # and the fastest way to teach everyone that these issues are noise.
        "label": "cron notice: the weekly notice starts firing on pull requests",
        "file": ".github/workflows/ci.yml",
        "old": "      && (github.event_name == 'schedule' || github.event_name == 'workflow_dispatch')",
        "new": "      && (github.event_name == 'schedule' || github.event_name == 'pull_request')",
        "test": "test_the_cron_notice_watches_every_job_in_the_workflow",
    },
    {
        # A job outside `needs` fails every Monday in silence - the same defect
        # the notice itself exists to cure, one level up.
        "label": "cron notice: a job drops out of what the weekly notice watches",
        "file": ".github/workflows/ci.yml",
        "old": "    needs: [public-text, lint, types, semgrep, audit, mutations, tests, linux-capture, build, build-linux]",
        "new": "    needs: [public-text, lint, types, semgrep, audit, mutations, tests, linux-capture, build]",
        "test": "test_the_cron_notice_watches_every_job_in_the_workflow",
    },
    {
        # A tag can be cut days before the next cron, so the pinned set has to be
        # asked about when it CHANGES, not only when the calendar turns.
        "label": "audit: the pinned set stops being checked when a pull request moves it",
        "file": ".github/workflows/ci.yml",
        "old": "      || github.event_name == 'pull_request'",
        "new": "      || false",
        "test": "test_the_audit_job_answers_to_a_pull_request_that_moves_the_pins",
    },
    {
        # File mode covers 7 of the 9 packages and silently skips `packaging` and
        # `setuptools` - measured 2026-08-11. A release audited that way reads
        # clean for a reason that has nothing to do with being clean.
        "label": "release: the pre-release audit reads the requirement files instead of the install",
        "file": ".github/workflows/release.yml",
        "old": "          pip-audit --path audit-env/Lib/site-packages -f json -o release-audit.json",
        "new": "          pip-audit -r requirements.txt -f json -o release-audit.json",
        "test": "test_the_release_audits_its_pins_before_it_builds",
    },
    {
        # The files are named rather than discovered, so a file dropped from the
        # list is a file nobody scans - while every run stays green.
        "label": "osv-scanner: the scheduled scan stops reading the lint set",
        "file": ".github/workflows/osv-scanner.yml",
        "old": "        --lockfile=requirements.txt:./requirements-lint.txt\n"
               "        --lockfile=requirements.txt:./requirements-scan.txt\n"
               "      fail-on-vuln: true\n",
        "new": "        --lockfile=requirements.txt:./requirements-scan.txt\n"
               "      fail-on-vuln: true\n",
        "test": "test_osv_scanner_reads_every_pinned_requirements_file",
    },
    {
        "label": "osv-scanner: the pull-request scan stops reading the scan set",
        "file": ".github/workflows/osv-scanner.yml",
        "old": "        --lockfile=requirements.txt:./requirements-scan.txt\n"
               "      # 🔴 No SARIF from a pull request.",
        "new": "      # 🔴 No SARIF from a pull request.",
        "test": "test_osv_scanner_reads_every_pinned_requirements_file",
    },
    {
        # A fork's pull request has a read-only token: the upload fails, and the
        # check goes red on every outside contribution.
        "label": "osv-scanner: the pull-request scan starts uploading SARIF",
        "file": ".github/workflows/osv-scanner.yml",
        "old": "      upload-sarif: false\n",
        "new": "      upload-sarif: true\n",
        "test": "test_osv_scanner_reads_every_pinned_requirements_file",
    },
    {
        # Measured on #255: 35 advisory ids for versions pip never installs.
        "label": "osv-scanner: the scheduled scan lets the scanner guess transitive versions",
        "file": ".github/workflows/osv-scanner.yml",
        "old": "      scan-args: |-\n        --no-resolve\n        --lockfile=requirements.txt:./requirements.txt\n"
               "        --lockfile=requirements.txt:./requirements-build.txt\n"
               "        --lockfile=requirements.txt:./requirements-lint.txt\n"
               "        --lockfile=requirements.txt:./requirements-scan.txt\n"
               "      fail-on-vuln: true\n",
        "new": "      scan-args: |-\n        --lockfile=requirements.txt:./requirements.txt\n"
               "        --lockfile=requirements.txt:./requirements-build.txt\n"
               "        --lockfile=requirements.txt:./requirements-lint.txt\n"
               "        --lockfile=requirements.txt:./requirements-scan.txt\n"
               "      fail-on-vuln: true\n",
        "test": "test_osv_scanner_reads_every_pinned_requirements_file",
    },
    {
        # Without the wait, a pull request carrying old-results.json replaces the
        # baseline and the comparison passes whatever it added.
        "label": "osv-scanner: the pull-request scan stops waiting for the result-path check",
        "file": ".github/workflows/osv-scanner.yml",
        "old": "    needs: result-paths\n",
        "new": "",
        "test": "test_osv_scanner_reads_every_pinned_requirements_file",
    },
    {
        # The gap the pairing exists for: `--select` on the command line REPLACES
        # the list in pyproject.toml, so a rule can stay configured, stay visible
        # to `ruff check` on a developer machine, and stop blocking anything.
        "label": "ci: a blocking ruff rule drops out of the workflow command",
        "file": ".github/workflows/ci.yml",
        "old": "        run: ruff check --select F,B,C90,PLR0913 --output-format github",
        "new": "        run: ruff check --select F,B,C90 --output-format github",
        "test": "test_every_blocking_rule_is_named_in_the_workflow_that_blocks",
    },
    {
        # A ceiling standing above the truth grants headroom nobody decided to
        # grant - the same defect the file and function ceilings are guarded for.
        "label": "ratchet: the argument ceiling is raised above the widest signature",
        "file": "pyproject.toml",
        "old": "max-args = 14",
        "new": "max-args = 20",
        "test": "test_the_argument_ceiling_is_the_measurement_not_a_number_above_it",
    },
    {
        # The third axis, added the same day. Aimed at the COUNT rather than at
        # `_nesting_depth` itself for the reason written next to the depth metric
        # tests in PROVEN_BY_HAND: any patch to the metric reddens three tests at
        # once, and an entry that fells a crowd proves nothing about any one of them.
        "label": "ratchet: the nesting crowd count is frozen looser than the measurement",
        "file": "tests/test_code_shape.py",
        "old": "DEPTHS_NEAR_CEILING = 4         # make_gear_icon at 5, three more at 4",
        "new": "DEPTHS_NEAR_CEILING = 20        # make_gear_icon at 5, eleven more at 4",
        "test": "test_the_depth_ceiling_and_its_count_are_not_set_so_loosely_they_never_fire",
    },
    {
        # The step the notes' "how to add an impairment" recipe does not mention:
        # a new core setter needs a forwarder, and forgetting one used to surface
        # much later as an AttributeError out of apply_settings, in whatever ran
        # first. Aimed at the ADDITION rather than at a deleted forwarder, because
        # that is the direction a session actually takes.
        "label": "engine: a new core setter arrives without its forwarder",
        "file": "beantester/core.py",
        "old": "    def set_nat(self, timeout_s):",
        "new": "    def set_brand_new_thing(self, x):\n"
               "        return x\n\n"
               "    def set_nat(self, timeout_s):",
        "test": "test_every_core_setter_has_a_forwarder_that_matches_it",
    },
    {
        # The other half, and the one no other check in the repository can reach:
        # a loop built entirely out of lazy imports. It runs, it passes every
        # direction check, and it becomes an ImportError the day somebody hoists
        # the import to the top of the file for tidiness. `cli` imports `views`,
        # so one deferred import pointing back closes the ring.
        "label": "layering: a new lazy import cycle appears with no reason declared",
        "file": "beantester/views.py",
        "old": "def filter_sort_connections(",
        "new": "def _probe():\n"
               "    from . import cli\n"
               "    return cli\n\n\n"
               "def filter_sort_connections(",
        "test": "test_every_lazy_import_cycle_is_one_this_file_knows_about",
    },
    {
        # The loop the four DIRECTION checks in that file cannot see. `utils` is
        # the bottom layer and `core` imports it, so one line pointing back is a
        # genuine cycle and reaches nothing else: no other test in the repository
        # asserts anything about what utils.py imports.
        "label": "layering: an import cycle appears at module load",
        "file": "beantester/utils.py",
        "old": "import math\n",
        "new": "import math\n\nfrom . import core\n",
        "test": "test_the_package_has_no_import_cycle_at_module_load",
    },
    {
        # The FOURTH axis, added 2026-09-06. Aimed at the class GROWING rather
        # than at a loosened constant, because that is the direction this axis
        # exists for: three carves out of `app.py` moved the file ratchet every
        # time and left `App` at the same 96 methods, so the object a reader has
        # to hold in their head was never once measured.
        "label": "ratchet: a class quietly grows another method",
        "file": "beantester/gui/app.py",
        "old": "    def _reveal(self):\n",
        "new": "    def _ratchet_probe(self):\n"
               "        return None\n\n"
               "    def _reveal(self):\n",
        "test": "test_no_class_has_grown_past_the_ratchet",
    },
    {
        # The same axis from the other side: a ceiling parked above the truth.
        # Kept separate from the entry above because they fail for different
        # reasons, and an entry that reddens both proves neither.
        "label": "ratchet: the class attribute ceiling is raised above the truth",
        "file": "tests/test_code_shape.py",
        "old": "CLASS_ATTR_CEILING = 76         # gui/app.py::App",
        "new": "CLASS_ATTR_CEILING = 86         # gui/app.py::App",
        "test": "test_the_class_numbers_are_the_measurement_not_a_number_above_them",
    },
    {
        # D-11 / P3-1: the release as it stood until 2026-10-02 - the LATER of the
        # queue and the latency, so a full queue hid inside the latency.
        "label": "rate: the time in the queue hides inside the latency",
        "file": "beantester/core.py",
        "old": "        return finish + (release - now)\n",
        "new": "        return finish if finish > release else release\n",
        "test": "test_latency_adds_to_the_time_spent_in_the_queue",
    },
    {
        # The bucket is a virtual FINISH TIME, not a token count, so a link that
        # has been quiet leaves it in the past. Charging from a stale one banks
        # the idleness as burst credit: the shaper adds no delay until the bucket
        # catches up, and `queued` goes negative so the bounded buffer cannot
        # tail-drop either. Found UNGUARDED on 2026-09-06 - deleting this clamp
        # survived all 1405 tests - while giving the token bucket its own
        # function, and the test was written from this mutation rather than from
        # the code.
        "label": "rate: an idle shaped link banks its silence as burst credit",
        "file": "beantester/core.py",
        "old": "        b = self._bucket[is_outbound]\n        if b < now:\n            b = now\n",
        "new": "        b = self._bucket[is_outbound]\n",
        "test": "test_an_idle_shaped_link_does_not_bank_burst_credit",
    },
    {
        # The other half of what the shared helper now owns: the duplicate is a
        # second copy on the wire and has to be charged for, or a shaped link
        # quietly carries (1 + dup%) of its limit. This one WAS guarded before the
        # extraction and the entry records that it still is afterwards.
        "label": "rate: a duplicate rides the shaped link for free",
        "file": "beantester/core.py",
        "old": "                if rate <= 0 or self._charge(is_outbound, size, at, rate) is not None:",
        "new": "                if True:",
        "test": "test_a_duplicate_is_charged_to_the_speed_limit",
    },
    {
        # The suite's own axes, added 2026-09-06. Aimed at a test GROWING, which
        # is the direction they exist for: 23 359 logic lines of tests guarded the
        # package while nothing measured their shape, and one test at a hundred
        # lines is not "more tests" - it is one test nobody can follow, which will
        # not say what broke when it fails. The ceiling is pinned to this exact
        # function, so one statement is enough to cross it.
        "label": "ratchet: a test function grows past the suite ceiling",
        "file": "tests/test_concurrency_chaos.py",
        "old": "def test_the_model_worker_survives_a_live_connection_table():",
        "new": "def test_the_model_worker_survives_a_live_connection_table():\n"
               "    _ratchet_probe = 1",
        "test": "test_no_test_function_has_grown_past_the_ratchet",
    },
    {
        # The rule itself: a definition nothing names must be caught.
        #
        # 🔴 RE-AIMED 2026-09-06, after this entry SURVIVED on CI. It used to drop
        # `tests` from `USAGE_TREES`, on the reasoning that half the package is
        # only ever named from the suite, so a scan that stops reading tests/
        # would call a live helper dead. That reasoning stopped being true on
        # 2026-09-02, when a mention from the test tree stopped counting as LIFE
        # (backlog B-16): the twelve definitions that would go dead are now all in
        # KNOWN_UNUSED already, so removing the tree changes the `unexpected` list
        # from empty to empty.
        #
        # MEASURED while re-aiming, and it is worth writing down because it is
        # larger than this one entry: dropping ANY of the five trees - `tests`,
        # `tools`, `lang` or `scenarios` - leaves the guard green. `USAGE_TREES`
        # is a knob no mutation can reach any more, and its real job (an allow
        # list, so that a tree existing only on the maintainer's machine cannot
        # make a name look alive locally and dead on CI) is a property about
        # ABSENT directories, which nothing present can demonstrate. Aiming at the
        # rule is honest; aiming at a knob that no longer moves the answer is the
        # SKIP-shaped non-result this registry exists to avoid.
        #
        # Verified by hand before being written down: an unreferenced helper added
        # to `summary.py` reddens this test by name.
        "label": "dead code: a definition nothing names is left in the package",
        "file": "beantester/summary.py",
        "old": "def settings_summary(",
        "new": "def _orphan_helper(value):\n"
               "    return value\n\n\n"
               "def settings_summary(",
        "test": "test_no_definition_in_the_package_is_unreferenced",
    },
    {
        # The quiet direction, and the reason the exception list is a ratchet
        # rather than a note: a scan blinded here finds NOTHING and reads exactly
        # like a clean package. What catches it is the list of names that are
        # supposed to still be unreferenced - they stop being reported, and the
        # second test says so.
        "label": "dead code: the scan stops recognising an unreferenced definition",
        "file": "tests/test_code_hygiene.py",
        "old": "            if not living:\n                dead.add(key)",
        "new": "            if False:\n                dead.add(key)",
        "test": "test_the_known_unused_list_only_ever_shrinks",
    },
    {
        # The leak guard's newest half. It runs in CI and had never been shown
        # able to fail - the canary that finally did found it blind to exactly
        # the class the convention names first.
        "label": "leak: the private-literal check drops out of the scanner",
        "file": "tools/check_public_text.py",
        "old": "        low = line.lower()\n"
               "        if any(value in low for value in literals):",
        "new": "        low = line.lower()\n"
               "        if False and any(value in low for value in literals):",
        "test": "test_a_literal_from_the_private_list_is_caught_without_being_printed",
    },
    {
        # Half the predicate is what shipped, and half a guard on this question
        # let `--target *` silence the warning about damaging every connection
        # on the machine.
        "label": "blast radius: the narrowing check reads only half the question",
        "file": "beantester/settings.py",
        "old": "        if not matcher.bounds_nothing:",
        "new": "        if not matcher.selects_nothing_in_particular:",
        "test": "test_a_target_that_matches_everything_is_not_a_bound_either",
    },
    {
        # P3-17: without the group of real socket owners, `*.exe` - every program
        # but System - passes as a narrow target again.
        "label": "blast radius: no probe stands for the programs that own sockets",
        "file": "beantester/matchers.py",
        "old": ('                     (2, "svchost.exe"), (65000, "a")),\n'
                '                    ((1234, "chrome.exe"), (2, "svchost.exe"), (65000, "a.exe")))\n'),
        "new": '                     (2, "svchost.exe"), (65000, "a")),)\n',
        "test": "test_a_target_that_names_every_exe_is_not_a_bound",
    },
    {
        # The class that already crashed this project once (driver._advapi). The
        # generic half of the guard: argtypes is the only part of a prototype that
        # ctypes leaves as None, so it is the only part a walk can check.
        "label": "native: a declared binding loses its argtypes",
        "file": "beantester/winenv.py",
        "old": "        lib.SetWindowPos.argtypes = [H, H, ctypes.c_int, ctypes.c_int,\n"
               "                                     ctypes.c_int, ctypes.c_int, wintypes.UINT]\n",
        "new": "",
        "test": "test_every_declared_native_function_has_a_full_prototype",
    },
    {
        # The specific half: a result that must be pointer-sized. Checked by name
        # because `restype` defaults to c_long and `c_long is c_int is BOOL` on
        # Windows, so "a restype was declared" is not a checkable statement.
        "label": "native: a handle-returning call is truncated to 32 bits",
        "file": "beantester/winenv.py",
        "old": "        lib.GetParent.restype = H\n",
        "new": "        lib.GetParent.restype = ctypes.c_int\n",
        "test": "test_every_declared_native_function_has_a_full_prototype",
    },
    {
        # What forces the NEXT native call into a factory instead of repeating
        # the history in a third module.
        "label": "native: a direct ctypes.windll call comes back into the theme",
        "file": "beantester/gui/theme.py",
        # Anchored on the line after it: the GetParent call itself appears in BOTH
        # theme functions, and the registry rightly refuses an ambiguous pattern.
        "old": "        hwnd = user32.GetParent(window.winfo_id())\n"
               "        get_long = ",
        "new": "        import ctypes\n"
               "        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())\n"
               "        get_long = ",
        "test": "test_no_new_native_call_bypasses_a_prototype",
    },
    {
        # The GUI half of native-crash capture. Without it a hard crash in a
        # process that never started a session is recorded NOWHERE - which is how
        # the 2026-08-04 access violation in `tkinter mainloop` came within one
        # earlier session of leaving nothing at all behind.
        "label": "crash: the GUI entry point stops arming native capture",
        "file": "beantester/cli.py",
        "old": "    crashlog.arm_native()\n    root = None\n    try:\n        import tkinter as tk",
        "new": "    root = None\n    try:\n        import tkinter as tk",
        "test": "test_the_gui_arms_native_capture_without_ever_starting_a_capture",
    },
    {
        # The mechanism can be perfect and still record nothing if the one caller
        # stops calling. This is the half that rots silently.
        "label": "crash: the GUI tick stops leaving a breadcrumb",
        "file": "beantester/gui/app.py",
        "old": "            gui_crash.leave_breadcrumb(self)   # state a NATIVE crash cannot write\n",
        "new": "",
        "test": "test_the_running_gui_actually_leaves_one",
    },
    {
        "label": "gui: the settings form stops refreshing its field states",
        "file": "beantester/gui/panels/settings.py",
        "old": "            self.form.refresh_field_states()\n",
        "new": "",
        "test": "test_start_only_fields_are_locked_while_a_session_runs",
    },
    {
        "label": "gui: start/stop stops ticking the open windows",
        "file": "beantester/gui/app.py",
        "old": "        with crashlog.quiet(\"gui.app\"):\n            self.windows.refresh()",
        "new": "        with crashlog.quiet(\"gui.app\"):\n            pass",
        "test": "test_start_only_fields_are_locked_while_a_session_runs",
    },
    {
        "label": "gui: a row action pushes straight through to the running engine",
        "file": "beantester/gui/app.py",
        "old": ("        self.on_form_changed()\n"
                "        self.log(f\"{T('log.target_set')}: {expression}\")"),
        "new": ("        self.on_form_changed()\n"
                "        self.apply_if_running(announce=False)\n"
                "        self.log(f\"{T('log.target_set')}: {expression}\")"),
        "test": "test_a_row_action_fills_the_form_and_does_not_reach_a_running_engine",
    },
    {
        "label": "columns: hiding every column is allowed again",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        if not wanted:\n            wanted = [next(iter(self.columns))]",
        "new": "        if not wanted:\n            pass",
        "test": "test_hiding_columns_never_leaves_the_table_with_none",
    },
    {
        "label": "columns: the saved layout stops being restored",
        "file": "beantester/gui/pages/conns.py",
        "old": "            self.table.set_visible_columns(shown)",
        "new": "            pass",
        "test": "test_the_chosen_columns_are_remembered_and_restored",
    },
    {
        "label": "search: a text column is judged in the pid position again",
        "file": "beantester/views.py",
        "old": "            tests.append(lambda c, m, x=matcher, g=getter: x.matches(None, g(c, m)))",
        "new": "            tests.append(lambda c, m, x=matcher, g=getter: x.matches(g(c, m)))",
        "test": "test_a_text_column_is_matched_case_insensitively",
    },
    {
        "label": "guards: the repository collector returns nothing",
        "file": "tests/test_repo_conventions.py",
        "old": "    out = []\n    for dirpath, dirnames, filenames in os.walk(ROOT):",
        "new": "    out = []\n    for dirpath, dirnames, filenames in []:",
        "test": "test_the_repository_scanners_actually_read_files",
    },
    {
        "label": "guards: the whole-tree walk points at a root that is not there",
        "file": "tests/test_repo_conventions.py",
        "old": "for dirpath, dirnames, filenames in os.walk(ROOT):",
        "new": "for dirpath, dirnames, filenames in os.walk(ROOT + '_nope'):",
        "test": "test_the_repository_scanners_actually_read_files",
    },
    {
        "label": "warning: an unbounded run is judged bounded",
        "file": "beantester/settings.py",
        "old": "    if not armed_global_impairments(s):\n        return False",
        "new": "    if armed_global_impairments(s) is not None:\n        return False",
        "test": "test_a_run_that_impairs_everything_forever_says_so_before_it_starts",
    },
    {
        "label": "warning: LAN mode is demoted from impairment to scenery",
        "file": "beantester/fields.py",
        "old": "          tip=\"tips.lan_mode\", span=False, cli=\"lan-mode\", impairs=IMPAIRS_ALL,",
        "new": "          tip=\"tips.lan_mode\", span=False, cli=\"lan-mode\",",
        "test": "test_the_warning_names_lan_mode_which_reads_like_a_scope",
    },
    {
        "label": "warning: blocking counts as a bound for every other impairment",
        "file": "beantester/fields.py",
        "old": "          width=26, tip=\"tips.block\", span=True, cli=\"block-ip\",\n"
               "          impairs=IMPAIRS_MATCHED),",
        "new": "          width=26, tip=\"tips.block\", span=True, cli=\"block-ip\",\n"
               "          narrows=True),",
        "test": "test_blocking_bounds_only_its_own_damage",
    },
    {
        "label": "warning: an expression of pure exclusions passes as a target",
        "file": "beantester/matchers.py",
        "old": "        return not self._positives",
        "new": "        return False",
        "test": "test_an_exclusion_only_target_is_not_a_bound",
    },
    {
        "label": "scenario: the file is read only after the capture is open again",
        "file": "beantester/cli.py",
        "old": "    if scen is None and cfg[\"scenario\"]:\n        scen = _read_scenario(",
        "new": "    if False:\n        scen = _read_scenario(",
        "test": "test_a_broken_scenario_never_opens_the_capture",
    },
    {
        "label": "warning: the GUI starts an unbounded run in silence",
        "file": "beantester/gui/app.py",
        "old": "        warn_if_unbounded(s, self.log)\n"
               "        self.running = True",
        "new": "        pass\n"
               "        self.running = True",
        "test": "test_the_gui_says_the_same_thing_when_an_unbounded_session_starts",
    },
    {
        "label": "warning: a session that BECOMES unbounded says nothing",
        "file": "beantester/gui/app.py",
        "old": "        warn_if_unbounded(s, self.log)\n"
               "        banners.refresh_reach(self)\n",
        "new": "        pass\n"
               "        banners.refresh_reach(self)\n",
        "test": "test_the_gui_says_the_same_thing_when_an_unbounded_session_starts",
    },
    {
        "label": "warning: --dry-run previews the values but not the shape",
        "file": "beantester/cli.py",
        "old": "        if not cfg[\"simulate\"]:\n"
               "            warn_if_unbounded(cfg[\"settings\"], log.warn)",
        "new": "        if False:\n"
               "            warn_if_unbounded(cfg[\"settings\"], log.warn)",
        "test": "test_dry_run_previews_the_shape_and_not_only_the_values",
    },
    {
        "label": "help: a semicolon creeps back into a flag's help text",
        "file": "beantester/cli.py",
        "old": "help=\"which traffic to capture at all (IPv4 and IPv6). Ports are \"",
        "new": "help=\"which traffic to capture at all (IPv4 and IPv6); ports are \"",
        "test": "test_no_semicolons_in_the_help_a_user_reads",
    },
    {
        "label": "errors: a config value is called invalid and left at that",
        "file": "beantester/settings.py",
        "old": "                                   field=key, value=repr(value),\n"
               "                                   expected=_expected_shape(key)))",
        "new": "                                   field=key, value=repr(value),\n"
               "                                   expected=\"\"))",
        "test": "test_a_config_value_says_what_the_setting_takes",
    },
    {
        "label": "errors: the scenario stops suggesting a correction",
        "file": "beantester/scenario.py",
        "old": "            if len(unknown) == 1 and close:",
        "new": "            if False:",
        "test": "test_a_misspelled_scenario_setting_gets_the_same_help_as_a_config_one",
    },
    {
        "label": "errors: a blame word creeps back into a message",
        "file": "lang/en.json",
        "old": "\"errors.bad_schedule_step\": \"Schedule step '{part}' is not in "
               "the form dur:down:up.\"",
        "new": "\"errors.bad_schedule_step\": \"bad schedule step: '{part}'.\"",
        "test": "test_no_message_blames_the_person_reading_it",
    },
    {
        "label": "errors: saving a profile throws the precise message away again",
        "file": "beantester/gui/profile_actions.py",
        "old": "        dialogs.show_error(app.root, T(\"log.error\"), str(e))\n",
        "new": "        dialogs.show_error(app.root, T(\"log.error\"), \"nope\")\n",
        "test": "test_saving_a_profile_with_a_bad_value_names_the_field",
    },
    {
        "label": "errors: a message loses its full stop",
        "file": "lang/en.json",
        "old": "\"errors.scenario_bad_json\": \"Not a valid JSON file: {error}.\"",
        "new": "\"errors.scenario_bad_json\": \"Not a valid JSON file: {error}\"",
        "test": "test_every_error_reads_like_a_sentence",
    },
    {
        # Replaced 2026-08-18, and the reason is worth more than the entry was.
        # This used to break the Connections page's Ctrl+F by moving its binding
        # from the root onto the entry. Since the Control page grew a search box
        # of its own, BOTH pages bind the same dispatcher on the root - so losing
        # one of the two bindings changes nothing a user can see, and the old
        # mutation SURVIVED without anything being wrong. What is worth guarding
        # now is the dispatcher's decision: the shortcut must reach the box on the
        # page you are looking at, not always the table.
        "label": "keyboard: Ctrl+F ignores which page is in front",
        "file": "beantester/gui/pages/__init__.py",
        "old": "    page = app.current_page()",
        "new": "    page = None",
        "test": "test_one_ctrl_f_reaches_whichever_search_box_is_in_front",
    },
    {
        "label": "public: the privacy scan reads an empty file list",
        "file": "tests/test_repo_conventions.py",
        "old": "    files = repo_text_files((\".py\", \".md\", \".json\", \".txt\", \".toml\", \".spec\", \".yml\")\n"
               "                            + WEB_EXTS)\n"
               "    check(\"the privacy scan actually read the repository\"",
        "new": "    files = []\n"
               "    check(\"the privacy scan actually read the repository\"",
        "test": "test_nothing_private_to_this_machine_reaches_the_public_repository",
    },
    {
        # The site exists to produce this one click. A generator that points it a
        # level up still builds, still renders and still looks right.
        "label": "site: the download button stops at the releases list",
        "file": "tools/build_site.py",
        "old": "        \"site.download_url\": \"%s/releases/latest\" % repo,",
        "new": "        \"site.download_url\": \"%s/releases\" % repo,",
        "test": "test_the_download_button_points_at_the_release_page",
    },
    {
        # Two dark themes drifting apart is the failure nobody reports: each page
        # looks fine on its own, and only a side-by-side would show it.
        "label": "site: the palette stops coming from theme.py",
        "file": "tools/build_site.py",
        "old": "    colours = palette(root, registry[\"palette\"])",
        "new": "    colours = {var: \"#010203\" for var in registry[\"palette\"]}",
        "test": "test_the_palette_is_read_out_of_the_theme_module",
    },
    {
        # A title bound counted in characters lets a Chinese title through at twice the
        # width a result shows, and cuts a Thai one that is perfectly short.
        "label": "site: a wide character is counted as one column again",
        "file": "tools/build_site.py",
        "old": '        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1',
        "new": "        width += 1",
        "test": "test_the_width_of_a_text_counts_columns_not_characters",
    },
    {
        "label": "site: a combining mark is counted as a column again",
        "file": "tools/build_site.py",
        "old": '        if unicodedata.category(ch) in ("Mn", "Me", "Cf"):\n            continue\n',
        "new": "        if False:\n            continue\n",
        "test": "test_the_width_of_a_text_counts_columns_not_characters",
    },
    {
        # The pages would quote words the reader's window does not contain, in a
        # language the program has no file for yet.
        "label": "site: a language the program lacks quotes its own missing words",
        "file": "tools/build_site.py",
        "old": '    default = registry["default_language"]\n'
               '    return _language(registry, default).get("app_language") or default',
        "new": "    return code",
        "test": "test_the_pages_quote_the_program_in_the_language_the_program_would_show",
    },
    {
        "label": "site: a declared program file that is missing is quietly replaced",
        "file": "tools/build_site.py",
        "old": "        if not os.path.isfile(_program_file(root, declared)):\n"
               "            raise SiteError(",
        "new": "        if False:\n            raise SiteError(",
        "test": "test_the_pages_quote_the_program_in_the_language_the_program_would_show",
    },
    {
        # The page said seven for as long as nobody counted.
        "label": "site: the scenario count on the page is typed in again",
        "file": "tools/build_site.py",
        "old": '        "page.scenario_count": len(scenario_files(root)),',
        "new": '        "page.scenario_count": 7,',
        "test": "test_the_scenario_count_is_the_number_of_files_that_ship",
    },
    {
        "label": "site: the scenario count in a description is typed in again",
        "file": "tools/build_site.py",
        "old": "                description = description.replace(SCENARIO_COUNT_MARKER,\n"
               "                                                  str(len(scenario_files(root))))",
        "new": '                description = description.replace(SCENARIO_COUNT_MARKER, "7")',
        "test": "test_the_scenario_count_is_the_number_of_files_that_ship",
    },
    {
        # Arabic rendered left to right reads as noise with full stops in the wrong place.
        "label": "site: every page is written left to right",
        "file": "tools/build_site.py",
        "old": '        "page.direction": _language(registry, code).get("direction", "ltr"),',
        "new": '        "page.direction": "ltr",',
        "test": "test_a_language_says_which_way_it_is_written",
    },
    {
        "label": "site: a direction that is neither ltr nor rtl is accepted",
        "file": "tools/build_site.py",
        "old": '        if lang.get("direction", "ltr") not in ("ltr", "rtl"):',
        "new": "        if False:",
        "test": "test_a_language_says_which_way_it_is_written",
    },
    {
        "label": "site: the language menu stops being a menu",
        "file": "tools/build_site.py",
        "old": """    return Raw('<details class="langmenu"><summary>%s: <span lang="%s">%s</span></summary>'""",
        "new": """    return Raw('<div class="langmenu"><summary>%s: <span lang="%s">%s</span></summary>'""",
        "test": "test_the_language_menu_holds_every_language_and_marks_the_current_one",
    },
    {
        "label": "site: the error page offers no language to a reader who is lost",
        "file": "tools/build_site.py",
        "old": "        if code == skip:\n            continue\n        dir_path = home",
        "new": "        if True:\n            continue\n        dir_path = home",
        "test": "test_the_error_page_points_to_the_home_page_of_every_language",
    },
    {
        # A translation merged into lang/ would change the pages and never redeploy.
        "label": "site: the workflow stops watching the program's language files",
        "file": ".github/workflows/pages.yml",
        "old": '      - "lang/**"\n      - "bean.png"',
        "new": '      - "bean.png"',
        "test": "test_the_workflow_rebuilds_when_any_source_of_the_page_changes",
    },
    {
        # The reference tables, the command-line page and the statistics page are read
        # out of program modules; with only the two old files watched, a new setting,
        # option or counter would reach the live site only with the next site/ edit.
        "label": "site: the workflow watches two program files instead of the package",
        "file": ".github/workflows/pages.yml",
        "old": '      - "beantester/**"',
        "new": '      - "beantester/gui/theme.py"\n      - "beantester/appinfo.py"',
        "test": "test_the_workflow_rebuilds_when_any_source_of_the_page_changes",
    },
    {
        # The wrong side of a list in Arabic, and a skip link that makes the page scroll.
        "label": "site: a list indents from the left again",
        "file": "site/assets/style.css",
        "old": "  padding-inline-start: 1.4rem;\n  max-width: 70ch;",
        "new": "  padding-left: 1.4rem;\n  max-width: 70ch;",
        "test": "test_the_stylesheet_pins_nothing_to_the_left_or_the_right",
    },
    {
        # A banner under the small card is shrunk to a thumbnail in somebody else's
        # timeline, where nobody here would ever see it.
        "label": "site: the card type stops fitting the card image",
        "file": "tools/build_site.py",
        "old": '("twitter:card", "summary_large_image")',
        "new": '("twitter:card", "summary")',
        "test": "test_the_card_type_fits_the_shape_of_the_card_image",
    },
    {
        # A command a reader pastes into a terminal and that fails there.
        "label": "site: a guide names a flag the program does not have",
        "file": "site/pages/netem/en.html",
        "old": "<code>--loss 5 --loss-burst 4</code>",
        "new": "<code>--loss 5 --loss-bursts 4</code>",
        "test": "test_every_flag_a_page_names_is_one_the_command_line_has",
    },
    {
        # Every page carrying the same list of every other page as its own text: the
        # sister sites keep that list in the footer and are indexed, and this one,
        # with it in the text, was not.
        "label": "site: the list of every page is back inside the page text",
        "file": "site/templates/base.html",
        "old": "<main id=\"main\">\n{{page.body}}\n</main>",
        "new": "<main id=\"main\">\n{{page.body}}\n{{page.nav_links}}\n</main>",
        "test": "test_the_list_of_every_page_stays_out_of_the_page_text",
    },
    {
        # The regression this feature could most easily cause: a search that
        # unfolds the page FOR GOOD. `toggle` runs the accordion's callback, which
        # persists the fold state through App.on_sections_changed; `set_open` does
        # not, which is the whole reason the reveal path uses it.
        "label": "search: revealing a hit writes the fold state to ui.json",
        "file": "beantester/gui/pages/control.py",
        "old": "        if not panel.is_open:\n            panel.set_open(True)",
        "new": "        if not panel.is_open:\n            panel.toggle()",
        "test": "test_a_hit_in_a_folded_section_is_opened_but_never_remembered",
    },
    {
        # Reported from the running program: with a column hidden, every header
        # to its right explained the wrong one - including columns that were not
        # on screen at all. Forcing the fallback path puts that back.
        "label": "tables: a header tooltip counts hidden columns again",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "            identifier = self.tree.column(spec, \"id\")",
        "new": "            identifier = None",
        "test": "test_a_header_tooltip_still_names_its_own_column_after_others_are_hidden",
    },
    {
        # A second hand-written list of rows is how the copy comes to show
        # yesterday's panel: the text has to be built from the registry the panel
        # itself renders.
        "label": "stats: the session copy stops following the row registry",
        "file": "beantester/gui/pages/stats.py",
        "old": "            for key, cap, _tip in SESSION_ROWS if key in self.sess_labels)",
        "new": "            for key, cap, _tip in SESSION_ROWS[:4] if key in self.sess_labels)",
        "test": "test_the_session_panel_copies_exactly_what_it_shows",
    },
    {
        # The owner's report: with several matches, nothing said which one Enter
        # had taken you to. If every hit is painted the same the count is a
        # promise the page does not keep.
        "label": "search: every match is painted as the current one",
        "file": "beantester/gui/pages/control.py",
        "old": "                widget.configure(style=current if index == self._at else other)",
        "new": "                widget.configure(style=current)",
        "test": "test_the_hit_you_are_on_looks_different_from_the_rest",
    },
    {
        # Measured on real Tk: a dropdown marks its section header, and that
        # header is often a hit itself - the second claim repainted the first and
        # the current hit vanished.
        "label": "search: two hits may claim the same widget again",
        "file": "beantester/gui/pages/control.py",
        "old": "            if mark is None or any(mark[0] is widget for widget in seen):",
        "new": "            if mark is None:",
        "test": "test_two_hits_never_fight_over_one_widget",
    },
    {
        # Half a feature, and the half nobody can diagnose from outside: Polish
        # labels carry diacritics and people type without them.
        "label": "search: matching stops ignoring Polish diacritics",
        "file": "beantester/gui/form_search.py",
        "old": "    decomposed = unicodedata.normalize(\"NFKD\", str(text or \"\").translate(_NO_MARK))",
        "new": "    decomposed = str(text or \"\").translate(_NO_MARK)",
        "test": "test_an_accented_label_is_reachable_without_its_accents",
    },
    {
        "label": "licence: the notices name a WinDivert file that is not shipped",
        "file": "THIRD-PARTY-NOTICES.md",
        "old": "## WinDivert (`WinDivert64.dll`, `WinDivert64.sys`, the Windows zip)",
        "new": "## WinDivert (`WinDivert.dll`, `WinDivert64.sys`, the Windows zip)",
        "test": "test_the_notices_name_the_windivert_files_that_are_really_shipped",
    },
    {
        "label": "licence: the written offer drops below the three-year floor",
        "file": "THIRD-PARTY-NOTICES.md",
        "old": "**Written offer:** for at least three years from the date of this release, the\n"
               "Author will supply, on request and at no charge beyond the cost of delivery, the\n"
               "complete corresponding source of the PyDivert",
        "new": "**Written offer:** for as long as this release is distributed, the\n"
               "Author will supply, on request and at no charge beyond the cost of delivery, the\n"
               "complete corresponding source of the PyDivert",
        "test": "test_the_written_offer_lasts_as_long_as_the_licence_demands",
    },
    {
        "label": "licence: the Linux package's written offer drops below the floor",
        "file": "THIRD-PARTY-NOTICES.md",
        "old": "**Written offer:** for at least three years from the date of this release, the\n"
               "Author will supply, on request and at no charge beyond the cost of delivery, the\n"
               "complete corresponding source of the eBPFDivert",
        "new": "**Written offer:** for as long as this release is distributed, the\n"
               "Author will supply, on request and at no charge beyond the cost of delivery, the\n"
               "complete corresponding source of the eBPFDivert",
        "test": "test_the_written_offer_lasts_as_long_as_the_licence_demands",
    },
    {
        "label": "licence: the About window drops the no-warranty notice",
        "file": "beantester/gui/panels/about.py",
        "old": "        line(text=T(\"about.no_warranty\"), style=\"Muted.TLabel\").pack(",
        "new": "        line(text=\"\", style=\"Muted.TLabel\").pack(",
        "test": "test_the_about_window_is_a_complete_legal_notice",
    },
    {
        "label": "keyboard: the search box stops advertising its shortcut",
        "file": "beantester/gui/pages/conns.py",
        "old": "        add_tooltip(entry, \"tips.conn_search\", shortcut=\"Ctrl+F\")",
        "new": "        add_tooltip(entry, \"tips.conn_search\")",
        "test": "test_shortcut_buttons_advertise_their_key",
    },
    {
        "label": "keyboard: the context menu goes back to mouse-only",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        for sequence in (\"<Shift-F10>\", menu_key):",
        "new": "        for sequence in ():",
        "test": "test_the_table_is_reachable_and_readable_without_a_mouse",
    },
    {
        "label": "tables: an empty table goes back to a blank rectangle",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": ("        self.repaint()\n"
                "        self._show_empty_note(not self.items)"),
        "new": "        self.repaint()",
        "test": "test_an_empty_table_says_so_instead_of_showing_a_blank_rectangle",
    },
    {
        "label": "tables: an unsearched empty table blames a search nobody made",
        "file": "beantester/gui/pages/conns.py",
        "old": ("        self.table.set_empty_text(\"tables.no_conns_match\" if self.search_var.get().strip()\n"
                "                                  else \"tables.no_conns_yet\" if self.app.running\n"
                "                                  else \"tables.no_conns_stopped\")"),
        "new": "        self.table.set_empty_text(\"tables.no_conns_match\")",
        "test": "test_an_empty_table_says_so_instead_of_showing_a_blank_rectangle",
    },
    {
        "label": "help: an example hardcodes the .py name the exe user lacks",
        "file": "beantester/cli.py",
        "old": "  %(prog)s --simulate --loss 20 --duration 10",
        "new": "  bean_network_tester.py --simulate --loss 20 --duration 10",
        "test": "test_the_examples_name_whatever_this_build_is_called",
    },
    {
        "label": "help: the usage wall comes back over the examples",
        "file": "beantester/cli.py",
        "old": "        usage=\"%(prog)s [options]\",",
        "new": "",
        "test": "test_help_opens_with_examples_and_not_with_a_wall_of_usage",
    },
    {
        "label": "tables: every column goes back to being left-aligned",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": ("        if col in self._numeric:\n"
                "            return \"e\""),
        "new": ("        if False:\n"
                "            return \"e\""),
        "test": "test_numeric_columns_are_right_aligned_and_the_registry_is_honest",
    },
    {
        "label": "tables: a number is left touching the text beside it",
        "file": "beantester/gui/pages/conns.py",
        "old": "CENTERED = frozenset({\"proto\", \"ice\", \"scoped\"})",
        "new": "CENTERED = frozenset({\"proto\", \"ice\"})",
        "test": "test_numeric_columns_are_right_aligned_and_the_registry_is_honest",
    },
    {
        "label": "tables: the numeric registry quietly loses a column",
        "file": "beantester/gui/pages/conns.py",
        "old": "NUMERIC = frozenset({\"pid\", \"remote_port\", \"local_port\", \"packets\", \"dropped\",",
        "new": "NUMERIC = frozenset({\"remote_port\", \"local_port\", \"packets\", \"dropped\",",
        "test": "test_numeric_columns_are_right_aligned_and_the_registry_is_honest",
    },
    {
        "label": "tables: an impaired row is marked by colour alone again",
        "file": "beantester/gui/theme.py",
        "old": "    \"impaired\": {\"foreground\": CAUTION, \"font\": (FONT, 9, \"bold\")},",
        "new": "    \"impaired\": {\"foreground\": CAUTION},",
        "test": "test_an_impaired_row_is_not_marked_by_colour_alone",
    },
    {
        "label": "readme: a semicolon hides inside a nested list again",
        "file": "README.md",
        "old": "With nothing set they are equal. The moment",
        "new": "With nothing set they are equal; the moment",
        "test": "test_no_semicolons_in_readme_prose",
    },
    {
        "label": "help: the semicolon scan reads an empty parser",
        "file": "tests/test_cli_docs.py",
        "old": "    helps = [a for a in parser._actions if a.help]",
        "new": "    helps = []",
        "test": "test_no_semicolons_in_the_help_a_user_reads",
    },
    {
        "label": "guards: a HANDOFF brief falls back into the scanned set",
        "file": "tests/test_repo_conventions.py",
        "old": "SKIP_PREFIXES = (\"HANDOFF-\",)",
        "new": "SKIP_PREFIXES = ()",
        "test": "test_the_repository_scanners_stay_out_of_what_is_not_in_the_repository",
    },
    {
        "label": "guards: internal_tools falls back into the scanned set",
        "file": "tests/test_repo_conventions.py",
        "old": "\"internal_tools\", \".claude\", \"crashes\"}",
        "new": "\".claude\", \"crashes\"}",
        "test": "test_the_repository_scanners_stay_out_of_what_is_not_in_the_repository",
    },
    {
        # Since 2026-09-06 this one line is the walk for BOTH trees (the package
        # and the suite), so emptying it proves both canaries at once. It briefly
        # existed twice, when the suite axes arrived with their own copy, and the
        # runner said "occurs 2 times, not 1" instead of running - which is how a
        # duplicated helper turns a proven guard into a non-result.
        "label": "shape: the tree walk finds no files to measure",
        "file": "tests/test_code_shape.py",
        "old": "        out += [os.path.join(dirpath, n) for n in filenames if n.endswith(\".py\")]",
        "new": "        out += []",
        "test": "test_no_function_or_file_has_grown_past_the_ratchet",
    },
    {
        "label": "shape: comments start counting as logic",
        "file": "tests/test_code_shape.py",
        "old": "        if text and not text.startswith(\"#\") and number not in doc:",
        "new": "        if text:",
        "test": "test_the_ratchet_measures_logic_and_not_explanation",
    },
    {
        "label": "hot path: decide() starts keeping one object per packet",
        "file": "beantester/core.py",
        "old": "        with self._lock:\n            # 0) NAT filtering learns",
        "new": ("        with self._lock:\n"
                "            self.__dict__.setdefault(\"_leak\", []).append(size)\n"
                "            # 0) NAT filtering learns"),
        "test": "test_the_decision_path_retains_nothing_per_packet",
    },
    {
        "label": "hot path: the allocation meter stops seeing retention",
        "file": "tests/test_hot_path_allocations.py",
        "old": "        kept = [object() for _ in range(5000)]",
        "new": "        kept = [object() for _ in range(0)]",
        "test": "test_the_meter_can_actually_see_retention",
    },
    {
        "label": "driver: a start failure goes back to blaming the user's rights",
        "file": "beantester/gui/dialogs.py",
        "old": "    key = current().open_failure_hint(err, elevated)",
        "new": "    key = \"dialogs.run_as_admin\"",
        "test": "test_the_start_failure_advice_fits_the_failure_not_every_failure",
    },
    {
        "label": "driver: the console drops the advice and prints the raw error",
        "file": "beantester/cli.py",
        "old": "        _fail(exitcodes.RUNTIME, f\"cannot start the capture: {e}\"\n"
               "              + (f\"\\n{T(hint)}\" if hint else \"\"))",
        "new": "        _fail(exitcodes.RUNTIME, f\"cannot start the capture: {e}\")",
        "test": "test_the_console_also_says_what_to_do_about_a_driver_that_will_not_open",
    },
    {
        "label": "driver: the exit path stops a driver another instance is using",
        "file": "beantester/driver.py",
        "old": "        if _drop_use_marker():",
        "new": "        if _drop_use_marker() and False:",
        "test": "test_the_exit_path_stands_down_when_another_instance_is_using_the_driver",
    },
    {
        "label": "driver: --doctor calls a machine mid-unload healthy again",
        "file": "beantester/driver.py",
        "old": "                           \"warn\" if (running or blocked or stopping) else \"ok\",",
        "new": "                           \"warn\" if (running or blocked) else \"ok\",",
        "test": "test_doctor_does_not_call_a_machine_healthy_while_nothing_can_start",
    },
    {
        "label": "driver: a start no longer waits for a driver that is unloading",
        "file": "beantester/engine.py",
        "old": "                self._open_with_retry(self._divert.open)",
        "new": "                self._divert.open()",
        "test": "test_a_driver_that_is_still_unloading_is_waited_for_not_reported",
    },
    {
        "label": "targeting: a new socket of a targeted process waits for a rebuild",
        "file": "beantester/targeting.py",
        "old": "        if pid in self._pids:\n            with self._ports_lock:",
        "new": "        if False:\n            with self._ports_lock:",
        "test": "test_a_new_socket_of_a_targeted_process_is_in_scope_from_its_event",
    },
    {
        "label": "targeting: a brand-new process is never adopted from its event",
        "file": "beantester/targeting.py",
        "old": "                if self._pid_matches(pid, name, table):\n"
               "                    matched.add(pid)",
        "new": "                if False:\n"
               "                    matched.add(pid)",
        "test": "test_a_brand_new_process_is_adopted_from_its_first_socket_event",
    },
    {
        "label": "targeting: the resolver stops draining pending pids",
        "file": "beantester/target_resolver.py",
        "old": "                targeting.adopt_new_pids()",
        "new": "                pass",
        "test": "test_the_resolver_adopts_a_new_pid_without_waiting_for_its_floor",
    },
    {
        "label": "targeting: a failed adoption is left to kill the resolver thread",
        "file": "beantester/target_resolver.py",
        "old": "            try:\n"
               "                targeting.adopt_new_pids()\n"
               "            except Exception as exc:\n"
               "                crashlog.note(exc, \"targeting.adopt\")"
               "   # note, not once: see below",
        "new": "            targeting.adopt_new_pids()",
        "test": "test_a_failing_adoption_does_not_kill_the_resolver",
    },
    {
        # `once` keys on the subsystem NAME, so the first failure silences every
        # later one - including a different fault, which is the one worth reading.
        "label": "targeting: only the resolver's FIRST kind of failure is recorded",
        "file": "beantester/target_resolver.py",
        "old": "                crashlog.note(exc, \"targeting.resolver\")",
        "new": "                crashlog.once(\"targeting.resolver\", exc)",
        "test": "test_a_second_kind_of_resolver_failure_is_recorded_too",
    },
    {
        # The shipped shape: an unguarded check-then-act, in five copies. Two
        # readers both find the catalogue empty and both scan lang/.
        "label": "i18n: the lazy load goes back to being unguarded",
        "file": "beantester/i18n.py",
        "old": "    if _translations:\n"
               "        return\n"
               "    with _load_lock:\n"
               "        if not _translations:       "
               "# somebody else may have loaded it while we\n"
               "            load_languages()        "
               "# waited - checked again inside the lock",
        "new": "    if not _translations:\n        load_languages()",
        "test": "test_a_cold_catalogue_is_loaded_once_however_many_threads_ask",
    },
    {
        # Cleared only on success, as shipped: a socket table that keeps hiccupping
        # leaves the dict growing, and growing STALE - the rescue then puts a port
        # back in scope whose socket closed long ago.
        "label": "targeting: late owners survive a walk that failed",
        "file": "beantester/targeting.py",
        "old": "            with self._ports_lock:\n"
               "                self._late_owners = {}\n"
               "            table.refresh(force=force)",
        "new": "            table.refresh(force=force)",
        "test": "test_a_failing_refresh_does_not_leave_late_owners_behind",
    },
    {
        # The shipped shape: fourteen setters, fourteen separate holds of the lock
        # a packet is judged under, so a packet in the middle sees a mixture.
        #
        # 🔴 There is deliberately NO companion entry turning `core._lock` back
        # into a plain `Lock`. That mutation does not FAIL, it DEADLOCKS - the
        # batch holds the lock and the first setter inside it waits forever - and
        # this runner has no timeout, so the "proof" would be a hung suite rather
        # than a red one. The reentrancy is REQUIRED by the entry below; it is not
        # separately provable this way, and pretending otherwise would be the kind
        # of claim this whole registry exists to refuse.
        "label": "settings: an apply goes back to separate lock holds per setter",
        "file": "beantester/settings.py",
        "old": "    with _batch(engine):",
        "new": "    with nullcontext():",
        "test": "test_a_packet_decided_during_an_apply_never_sees_half_of_it",
    },
    {
        # A compiled matcher stringified back into text is a matcher compiled
        # AGAIN - and inside the batch, which is the one place compilation may not
        # happen. Not invented: it is what the first version of this batch did,
        # and the guard is what found it.
        "label": "settings: a batched apply recompiles its port expressions",
        "file": "beantester/core.py",
        "old": "            parse_matcher(port if isinstance(port, Matcher) "
               "else port_expression(port),",
        "new": "            parse_matcher(port_expression(port),",
        "test": "test_an_apply_holds_the_core_lock_over_assignments_only",
    },
    {
        "label": "targeting: a pid whose name will not resolve is written off",
        "file": "beantester/targeting.py",
        "old": "                elif name:\n                    judged.add(pid)",
        "new": "                else:\n                    judged.add(pid)",
        "test": "test_a_pid_whose_name_will_not_resolve_yet_is_asked_again_not_written_off",
    },
    {
        "label": "targeting: a rebuild in flight loses a socket the event added",
        "file": "beantester/targeting.py",
        "old": "                resolved |= late\n",
        "new": "",
        "test": "test_a_rebuild_in_flight_does_not_lose_a_socket_the_event_added",
    },
    {
        "label": "targeting: a rescued port stops being checked against its owner",
        "file": "beantester/targeting.py",
        "old": "                late = frozenset(port for port, owner in self._late_owners.items()\n"
               "                                 if owner in pids)",
        "new": "                late = frozenset(self._late_owners)",
        "test": "test_a_recycled_pid_reaches_further_through_the_push_path_but_not_further_in_time",
    },
    {
        "label": "targeting: an adopted pid is kept for ever instead of re-judged",
        "file": "beantester/targeting.py",
        "old": "                self._pids = frozenset(pids)",
        "new": "                self._pids = self._pids | frozenset(pids)",
        "test": "test_an_adopted_pid_still_falls_out_at_the_next_rebuild",
    },
    {
        "label": "targeting: a ruled-out pid is looked up again on every socket",
        "file": "beantester/targeting.py",
        "old": "                with self._ports_lock:\n"
               "                    self._not_ours = self._not_ours | judged\n"
               "                return False",
        "new": "                return False",
        "test": "test_a_pid_that_does_not_match_is_judged_once_not_once_per_socket",
    },
    {
        "label": "targeting: the System process takes a port off a user process again",
        "file": "beantester/socketwatch.py",
        "old": "                if pid == _SYSTEM_PID and self._ports.get(port, _SYSTEM_PID) != _SYSTEM_PID:",
        "new": "                if False:",
        "test": "test_the_system_process_does_not_take_a_port_off_a_user_process",
    },
    {
        "label": "targeting: refusing a System event freezes the entry against the snapshot",
        "file": "beantester/socketwatch.py",
        "old": "                    self._events += 1\n                    return\n                self._ports[port] = pid",
        "new": "                    self._evidence[port] = self.clock()\n                    self._events += 1\n                    return\n                self._ports[port] = pid",
        "test": "test_refusing_the_system_event_leaves_the_snapshot_able_to_heal",
    },
    {
        "label": "targeting: the live map stops telling anybody about a new socket",
        "file": "beantester/socketwatch.py",
        "old": "                with crashlog.quiet(\"socketwatch.listener\"):\n"
               "                    listener(port, pid)",
        "new": "                pass",
        "test": "test_a_listener_is_told_about_each_socket_the_map_gains",
    },
    {
        "label": "targeting: clearing the target leaves the map calling an orphan",
        "file": "beantester/engine.py",
        "old": "        self._bind_socket_listener()\n"
               "        self.core.set_target(active, ports)",
        "new": "        self.core.set_target(active, ports)",
        "test": "test_the_engine_wires_the_live_map_to_targeting_and_unwires_it",
    },
    {
        "label": "targeting: a running watcher is not published for stop() to find",
        "file": "beantester/engine.py",
        "old": ("        self._socketwatch = watcher\n        try:\n"
                "            self._open_with_retry(watcher.start)"),
        "new": "        try:\n            self._open_with_retry(watcher.start)",
        "test": "test_the_socket_watcher_survives_start_stop_cycles",
    },
    {
        "label": "targeting: the bootstrap snapshot is taken before subscribing",
        "file": "beantester/engine.py",
        "old": "        try:\n"
               "            self._open_with_retry(watcher.start)\n"
               "        except Exception as exc:\n",
        "new": "        ports, collected_at = self._ports.collected()\n"
               "        try:\n"
               "            self._open_with_retry(watcher.start)\n"
               "        except Exception as exc:\n",
        "test": "test_the_event_source_is_open_before_the_bootstrap_snapshot_is_taken",
    },
    {
        "label": "driver: a scheduled removal is reported as a failure again",
        "file": "beantester/driver.py",
        "old": "    if err == _ERROR_SERVICE_MARKED_FOR_DELETE:\n"
               "        return f\"{stop} (removal was already scheduled)\"",
        "new": "    if False:\n"
               "        return f\"{stop} (removal was already scheduled)\"",
        "test": "test_a_removal_windivert_already_scheduled_is_not_reported_as_a_failure",
    },
    {
        # The cap is what makes the fit safe: without it a single narrow column
        # would be stretched to the whole tree, far past anything a drag can reach.
        "label": "gui: the column fit stops respecting the drag cap",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        take = min(caps[col] - out[col], int(slack * base[col] / total))",
        "new": "        take = int(slack * base[col] / total)",
        "test": "test_a_fit_never_takes_a_column_past_the_width_a_drag_could_reach",
    },
    {
        # With every column shown the table is WIDER than the tree and the
        # horizontal scrollbar is the right answer; fitting there would shrink
        # columns, which is the one thing this function must never do.
        "label": "gui: the column fit runs even when there is no slack",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "    if slack <= 0:\n        return {}",
        "new": "    if slack < -(10 ** 9):\n        return {}",
        "test": "test_a_full_or_overflowing_table_is_left_alone",
    },
    {
        # The memo is the rule that keeps a fit from undoing a drag. Removing it
        # makes every resize event overwrite the width the user chose.
        "label": "gui: a column fit forgets what it was last computed for",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "            if not force and token == self._fitted_for:",
        "new": "            if False:",
        "test": "test_a_width_the_user_dragged_survives_a_fit_but_hiding_a_column_re_fits",
    },
    {
        # The reported fault: a scroll region shorter than its viewport lets Tk
        # move the canvas origin above the content, so the Settings window showed
        # a blank band and the scrollbar swore there was nothing to scroll.
        "label": "gui: the scroll region stops being clamped to the viewport",
        "file": "beantester/gui/scrollable.py",
        "old": "    return (x0, y0, x1, max(y1, y0 + height))",
        "new": "    return (x0, y0, x1, y1)",
        "test": "test_a_scroller_whose_content_fits_is_still_confined_to_it",
    },
    {
        # The second way into the same fault, found while fixing the first:
        # configure(scrollregion=None) clears the region, and an unconfined canvas
        # is exactly what the clamp exists to prevent.
        "label": "gui: an empty canvas passes None through as its scroll region",
        "file": "beantester/gui/scrollable.py",
        "old": "    if not bbox:\n        x0 = y0 = x1 = y1 = 0",
        "new": "    if bbox is None:\n        return None",
        "test": "test_an_empty_canvas_still_gets_a_region_instead_of_none",
    },
    {
        # The 2026-08-17 failure in one line: an unpinned builder in a workflow.
        # CI resolved PyInstaller 6.22.1, this machine had 6.21.0, and only the
        # older one mis-handles Python 3.14's DLL-embedded Tcl/Tk 9 archive - so
        # the same commit built a working exe there and a crashing one here.
        "label": "release: a workflow installs the freezer unpinned again",
        "file": ".github/workflows/ci.yml",
        "old": "          pip install --require-hashes -r requirements.txt -r requirements-build.txt",
        "new": "          pip install -r requirements.txt pyinstaller",
        "test": "test_both_workflows_install_the_same_pinned_builder",
    },
    {
        # The other half: the file is wired in, but stops actually pinning. Kept
        # version-agnostic on purpose - `pyinstaller==` survives every bump, while
        # spelling the number here would make this entry go stale on each one.
        "label": "release: the builder pin loosens into a range",
        "file": "requirements-build.txt",
        "old": "pyinstaller==",
        "new": "pyinstaller>=",
        "test": "test_both_workflows_install_the_same_pinned_builder",
    },
    {
        # The one unverified link in a hash-checked chain: an unpinned pip, fetched
        # from the index a line before it is asked to verify our hashes. Additive on
        # purpose - it puts the line back without taking anything away, so exactly
        # one test answers.
        # 🔴 RE-ANCHORED 2026-08-21, and the reason is the trap itself: this used to
        # aim at the bare `pip install --require-hashes -r requirements-lint.txt`
        # line, which was unique only while ONE job installed the linter. The
        # moment the mutation job needed ruff too, the pattern matched twice and
        # the entry stopped proving anything - the suite said so the same day.
        # The anchor now names two requirement files in one command, which is
        # unique for a reason that has nothing to do with the property guarded
        # here, so extending the linter install again cannot break it.
        "label": "supply chain: a workflow upgrades pip from the index again",
        "file": ".github/workflows/ci.yml",
        "old": "          pip install --require-hashes -r requirements.txt -r requirements-build.txt",
        "new": "          python -m pip install --upgrade pip\n"
               "          pip install --require-hashes -r requirements.txt -r requirements-build.txt",
        "test": "test_no_workflow_bootstraps_pip_from_the_index",
    },
    {
        # The flag, not the file. Without --require-hashes the hashes still get
        # checked today and stop being checked the day a line loses its block -
        # a downgrade with no error anywhere.
        "label": "supply chain: an analysis job stops asking pip to check hashes",
        "file": ".github/workflows/ci.yml",
        "old": "      - name: Install the linter\n"
               "        run: pip install --require-hashes -r requirements-lint.txt",
        "new": "      - name: Install the linter\n"
               "        run: pip install -r requirements-lint.txt",
        "test": "test_every_install_of_a_hashed_file_asks_pip_to_check_the_hashes",
    },
    {
        # Version-agnostic like the pyinstaller entry above, and for the same
        # reason: spelling the number here would make the entry go stale on the
        # next bump. A closure line that stops being a pin breaks hash-checking
        # for the whole install, not just for itself.
        "label": "supply chain: a line in the lint closure loosens into a range",
        "file": "requirements-lint.txt",
        "old": "pluggy==",
        "new": "pluggy>=",
        "test": "test_the_analysis_tools_carry_their_artefact_hashes_too",
    },
    {
        # The permission that outlives the job it was written for: back at the top
        # of release.yml, where every job added later inherits it.
        # The filter a user reads stops being the filter that runs: a term ending
        # in a backslash escapes the separator `describe()` writes after it, and
        # two terms silently become one.
        "label": "matchers: a term keeps a trailing escape that eats the separator",
        "file": "beantester/matchers.py",
        "old": "        term = _without_a_dangling_escape(part.strip())",
        "new": "        term = part.strip()",
        "test": "test_a_term_may_not_end_in_an_escape_that_swallows_the_separator",
    },
    {
        # The OVER-correction, which is the likelier future mistake: stripping the
        # whole tail looks tidier and breaks `a\\`, which already round-tripped.
        "label": "matchers: the escape fix widens into stripping every trailing backslash",
        "file": "beantester/matchers.py",
        "old": "    return term[:-1] if trailing % 2 else term",
        "new": r'    return term.rstrip("\\")',
        "test": "test_a_term_may_not_end_in_an_escape_that_swallows_the_separator",
    },
    {
        # The command in the README stops matching what we attest, and every user who
        # follows it gets an error. Nothing here runs `gh`, so only this pairing can
        # notice.
        #
        # 🔴 Anchored on `.sigstore.json` rather than on the flag alone. The flag now
        # appears three times in README.md - it was added to the two ONLINE forms on
        # 2026-08-21, after the one without it shipped in 0.5.0 answering HTTP 404 -
        # and a pattern that matches three places proves nothing about any of them.
        # This anchor is version-independent: the file name carries the version, the
        # extension does not.
        "label": "release: the documented OFFLINE verify command loses its predicate type",
        "file": "README.md",
        "old": "v0.5.0.sigstore.json --repo donislawdev/BeanNetworkTester"
               " --predicate-type https://spdx.dev/Document/v2.3",
        "new": "v0.5.0.sigstore.json --repo donislawdev/BeanNetworkTester",
        "test": "test_the_documented_verify_command_matches_what_we_actually_attest",
    },
    {
        # The Linux package's own offline line (2026-10-28), which comes FIRST in the
        # README - the test used to read only the first offline line it found.
        "label": "release: the Linux package's OFFLINE verify command loses its predicate type",
        "file": "README.md",
        "old": "v1.0.0-linux.sigstore.json --repo donislawdev/BeanNetworkTester"
               " --predicate-type https://spdx.dev/Document/v2.3",
        "new": "v1.0.0-linux.sigstore.json --repo donislawdev/BeanNetworkTester",
        "test": "test_the_documented_verify_command_matches_what_we_actually_attest",
    },
    {
        # The other half, and the one that actually broke. `-R` is the online form's
        # short flag and appears nowhere else in the file, so this anchor stays unique
        # for the same reason the one above does.
        "label": "release: the documented ONLINE verify command loses its predicate type",
        "file": "README.md",
        "old": "windows-x64.zip -R donislawdev/BeanNetworkTester"
               " --predicate-type https://spdx.dev/Document/v2.3",
        "new": "windows-x64.zip -R donislawdev/BeanNetworkTester",
        "test": "test_the_documented_verify_command_matches_what_we_actually_attest",
    },
    {
        "label": "release: the Linux package's ONLINE verify command loses its predicate type",
        "file": "README.md",
        "old": "linux-x64.tar.gz -R donislawdev/BeanNetworkTester"
               " --predicate-type https://spdx.dev/Document/v2.3",
        "new": "linux-x64.tar.gz -R donislawdev/BeanNetworkTester",
        "test": "test_the_documented_verify_command_matches_what_we_actually_attest",
    },
    {
        # The escaping removed as "noise" - and the tool that writes our supply-chain
        # hashes can again be pointed at a different PyPI endpoint by a `?` in a
        # version string, silently answering about something else.
        "label": "supply chain: the hash generator stops escaping what it asks about",
        "file": "tools/pin_hashes.py",
        "old": 'return API % (quote(name, safe=""), quote(version, safe=""))',
        "new": "return API % (name, version)",
        "test": "test_no_version_can_truncate_the_path_into_a_query",
    },
    {
        # The simplification that puts an UNSIGNED executable on a public release
        # page for as long as the signing ritual takes. It looks like tidying: the
        # archive is right there, why not attach it.
        "label": "release: the draft ships the unsigned archive after all",
        "file": ".github/workflows/release.yml",
        "old": 'gh release create "$GITHUB_REF_NAME" "$SBOM" "$LINUX_SBOM" "$LINUX_ARCHIVE" "${flags[@]}"',
        "new": 'gh release create "$GITHUB_REF_NAME" "$ASSET" "$SBOM" "$LINUX_SBOM" "$LINUX_ARCHIVE" "${flags[@]}"',
        "test": "test_the_release_never_publishes_an_unsigned_archive",
    },
    # -- the Linux package in the release (2026-10-28, owner: 1.0.0 with Linux) ------ #
    {
        # The race the gate's `needs` closes: the draft opened, and the maintainer
        # sent to the card, before the Linux package was in it.
        "label": "release: the draft is opened without waiting for the Linux package",
        "file": ".github/workflows/release.yml",
        "old": "    needs: [audit, gate, linux]\n",
        "new": "    needs: [audit, gate]\n",
        "test": "test_the_linux_package_is_checked_and_in_the_draft_before_signing_is_asked",
    },
    {
        "label": "release: the Linux package builds before the gate has refused anything",
        "file": ".github/workflows/release.yml",
        "old": "    needs: [audit, gate]\n    runs-on: ubuntu-24.04\n",
        "new": "    needs: audit\n    runs-on: ubuntu-24.04\n",
        "test": "test_one_gate_refuses_a_tag_before_either_build",
    },
    {
        "label": "release: the draft carries no Linux package",
        "file": ".github/workflows/release.yml",
        "old": '"$SBOM" "$LINUX_SBOM" "$LINUX_ARCHIVE" "${flags[@]}"',
        "new": '"$SBOM" "${flags[@]}"',
        "test": "test_the_linux_package_is_checked_and_in_the_draft_before_signing_is_asked",
    },
    {
        "label": "release: the Linux package ships without a real capture",
        "file": ".github/workflows/release.yml",
        "old": "          sudo \"$(command -v python)\" tools/ci_linux_capture_smoke.py --require \\\n",
        "new": "          true \\\n",
        "test": "test_the_linux_package_is_checked_and_in_the_draft_before_signing_is_asked",
    },
    {
        "label": "release: a draft is complete when every ending matches",
        "file": "tools/sign_release.py",
        "old": "        missing = [name for name in wanted if name not in assets]\n",
        "new": "        missing = []\n",
        "test": "test_a_complete_draft_is_known_by_its_file_names",
    },
    {
        "label": "release: the published checksums are not held to the Linux package",
        "file": "tools/sign_release.py",
        "old": "        if \"%s *%s\" % (digest, name) not in published:\n",
        "new": "        if False:\n",
        "test": "test_a_complete_draft_is_known_by_its_file_names",
    },
    {
        "label": "release: the Linux package gets no checksum",
        "file": "tools/sign_release.py",
        "old": (r'    sum_lines = ["%s *%s\n" % (sha256_of(signed), archives[0]),' + "\n"
                + r'                 "%s *%s\n" % (sha256_of(linux), linux_name)]'),
        "new": r'    sum_lines = ["%s *%s\n" % (sha256_of(signed), archives[0])]',
        "test": "test_the_linux_package_is_verified_before_its_checksum_is_written",
    },
    {
        "label": "release: the Linux package is summed without its attestation checked",
        "file": "tools/sign_release.py",
        "old": "    run([\"gh\", \"attestation\", \"verify\", linux, \"--repo\", REPO])\n",
        "new": "",
        "test": "test_the_linux_package_is_verified_before_its_checksum_is_written",
    },
    {
        "label": "attestation: the Linux SBOM is bound to the Windows archive",
        "file": ".github/workflows/attest-release.yml",
        "old": "          subject-path: ${{ env.LINUX_ARCHIVE }}\n",
        "new": "          subject-path: ${{ env.ARCHIVE }}\n",
        "test": "test_the_linux_package_is_attested_like_the_zip",
    },
    {
        "label": "attestation: the Linux package is not held to its checksum",
        "file": ".github/workflows/attest-release.yml",
        "old": "          grep -F \" *${linux}\" SHA256SUMS.txt | sha256sum -c - || {\n",
        "new": "          true || {\n",
        "test": "test_the_linux_package_is_attested_like_the_zip",
    },
    {
        "label": "verification: the published Linux package is never checked",
        "file": ".github/workflows/verify-release.yml",
        "old": "    if: needs.which.outputs.linux == 'true'\n",
        "new": "    if: false\n",
        "test": "test_the_published_linux_package_is_checked_and_run",
    },
    {
        "label": "verification: the published Linux package is checked but never run",
        "file": ".github/workflows/verify-release.yml",
        "old": "            python3 -u tools/ci_linux_package_smoke.py unpacked/BeanNetworkTester/BeanNetworkTester\n",
        "new": "            true\n",
        "test": "test_the_published_linux_package_is_checked_and_run",
    },
    {
        "label": "verification: the checksums are not seen to name the Linux package",
        "file": ".github/workflows/verify-release.yml",
        "old": "          grep -qF \" *BeanNetworkTester-${TAG}-linux-x64.tar.gz\" SHA256SUMS.txt || {\n",
        "new": "          true || {\n",
        "test": "test_the_published_linux_package_is_checked_and_run",
    },
    {
        "label": "release: the Windows build reads the pip cache again",
        "file": ".github/workflows/release.yml",
        "old": "          check-latest: true  # newest 3.15.x, not the runner image's cached one\n\n"
               "      - name: Install dependencies\n",
        "new": "          check-latest: true  # newest 3.15.x, not the runner image's cached one\n"
               "          cache: pip\n\n      - name: Install dependencies\n",
        "test": "test_the_release_builds_read_no_cache_and_keep_no_token",
    },
    {
        "label": "release: the Windows build's checkout keeps its token",
        "file": ".github/workflows/release.yml",
        "old": "      # GH_TOKEN, never through git, and holds `contents: write`.\n"
               "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1\n"
               "        with:\n          persist-credentials: false\n",
        "new": "      # GH_TOKEN, never through git, and holds `contents: write`.\n"
               "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1\n",
        "test": "test_the_release_builds_read_no_cache_and_keep_no_token",
    },
    {
        "label": "spec: the Windows build is stripped too",
        "file": "BeanNetworkTester.spec",
        "old": "STRIP = not WINDOWS\n",
        "new": "STRIP = True\n",
        "test": "test_only_the_linux_build_is_stripped",
    },
    {
        # "Signed" going back to being a claim instead of a measurement. A second
        # code-signing certificate on the same machine would then sign a release
        # under this project's name and nothing would say so.
        # Anchored on the line ABOVE as well, and that is not decoration: the
        # installer is signed by the same ritual and carries the same check one
        # indent deeper, so the bare `if actual != ...` line became a SUBSTRING of
        # its own copy and the count went to two. `certificate_of(exe)` is the half
        # that stays unique.
        "label": "release: the signing script stops checking WHICH certificate signed",
        "file": "tools/sign_release.py",
        "old": "        actual = certificate_of(exe)\n        if actual != CODESIGN_SHA256:",
        "new": "        actual = certificate_of(exe)\n        if actual == CODESIGN_SHA256:",
        "test": "test_the_signing_certificate_is_pinned_by_its_bytes",
    },
    {
        # The installer is the SECOND thing this ritual signs, and it needed its own
        # entry the moment it existed: the guard above was written when there was one
        # comparison in the file, and a bare substring search cannot tell which copy
        # it found. It reported SURVIVED on the day the installer landed.
        "label": "release: the signing script stops checking who signed the INSTALLER",
        "file": "tools/sign_release.py",
        "old": "            actual = certificate_of(msi)\n            if actual != CODESIGN_SHA256:",
        "new": "            actual = certificate_of(msi)\n            if actual == CODESIGN_SHA256:",
        "test": "test_the_signing_certificate_is_pinned_by_its_bytes",
    },
    {
        # The tempting shortcut in the attestation half: it was HANDED a digest, so
        # why download the file. Because then it attests something nobody checked -
        # a rumour with a signature on it.
        "label": "attestation: the signed release is attested from a digest, not the file",
        "file": ".github/workflows/attest-release.yml",
        "old": "          subject-path: ${{ env.ARCHIVE }}",
        "new": "          subject-digest: sha256:${{ inputs.digest }}",
        "test": "test_the_signed_archive_is_attested_over_bytes_the_job_holds",
    },
    {
        # The one job here that costs money per run, and the line that decides whether
        # it runs at all. Measured at $2.92 a run before it was made optional, so an
        # automatic trigger put back "while tidying" is a standing bill nobody chose.
        "label": "review: the optional review goes back to running by itself",
        "file": ".github/workflows/claude-review.yml",
        "old": "  issue_comment:",
        "new": "  pull_request:\n    types: [opened]\n  issue_comment:",
        "test": "test_the_optional_review_never_runs_by_itself",
    },
    {
        "label": "supply chain: release.yml grants write at the file level again",
        "file": ".github/workflows/release.yml",
        "old": "permissions:\n  contents: read",
        "new": "permissions:\n  contents: write",
        "test": "test_the_release_workflow_grants_write_on_the_job_not_the_whole_file",
    },
    {
        # The correction that stops a rounded figure being printed in a unit
        # that cannot hold it: 1023.7 B rounds to 1024 B, and the byte band
        # ends at 1023. Leaving it out is the mistake every hand-rolled size
        # formatter makes, and it shows only on two values in a thousand.
        "label": "units: a rounded byte figure prints in a unit too small for it",
        "file": "beantester/utils.py",
        "old": "    if (index < len(BYTE_UNITS) - 1",
        "new": "    if False and (index < len(BYTE_UNITS) - 1",
        "test": "test_human_bytes_reads_at_every_size",
    },
    {
        # The change itself, in one cell: back to a fixed KB, where a 5 GB flow
        # reads "5242880.0" and a ninety-byte one reads "0.0".
        "label": "gui: a connection traffic cell goes back to a fixed unit",
        "file": "beantester/gui/pages/conns.py",
        "old": '                human_bytes(c.get(\"sent_in\", 0)),',
        "new": '                str(round(c.get(\"sent_in\", 0) / 1024.0, 1)),',
        "test": "test_connection_columns_tag_and_footer",
    },
    {
        # The footer carries the largest numbers on the page and is summed
        # separately from the cells, which is exactly how one of the two gets
        # left behind on a change like this.
        "label": "gui: the connections footer keeps a fixed unit",
        "file": "beantester/gui/pages/conns.py",
        "old": '                                  total=human_bytes(t[\"total\"])))',
        "new": '                                  total=str(round(t[\"total\"] / 1024.0, 1))))',
        "test": "test_connection_columns_tag_and_footer",
    },
    {
        # The exact line Semgrep found, put back: a `${{ }}` expanded into a
        # script is source code, not an argument. The guard has to see it
        # wherever in the block it sits, so this mutates only one of the two
        # variables and leaves the other in its safe form.
        "label": "ci: a workflow interpolates a GitHub expression into a script",
        "file": ".github/workflows/ci.yml",
        "old": 'python tools/check_public_text.py --commits \"origin/$BASE_REF..$HEAD_SHA\"',
        "new": 'python tools/check_public_text.py --commits origin/${{ github.base_ref }}..$HEAD_SHA',
        "test": "test_no_workflow_puts_a_github_expression_inside_a_shell_script",
    },
    {
        # One action slides back onto a floating tag - the state the whole
        # repository was in, and the one a hand-written `uses:` falls into.
        # Both entries of this rule anchor on the action's name, never on its
        # digest: Dependabot rewrites the digest with every bump, and an anchor
        # on it broke the registry on the first one. Here the pin is pushed
        # behind a tag and becomes a comment.
        "label": "ci: an action goes back to a movable tag",
        "file": ".github/workflows/dependency-review.yml",
        "old": "uses: actions/dependency-review-action@",
        "new": "uses: actions/dependency-review-action@v5 #",
        "test": "test_every_action_a_workflow_uses_is_pinned_to_a_commit",
    },
    {
        # The other half of the same rule: a digest with nothing saying which
        # version it is. Legal YAML, unreadable diff, and Dependabot has
        # nothing to rewrite when it bumps the pin. A digest is put in front
        # and the old pin, comment and all, moves to a comment line of its own.
        "label": "ci: a pinned action stops saying which version it is",
        "file": ".github/workflows/dependency-review.yml",
        "old": "uses: actions/dependency-review-action@",
        "new": "uses: actions/dependency-review-action@" + "0" * 40 + "\n#",
        "test": "test_every_action_a_workflow_uses_is_pinned_to_a_commit",
    },
    {
        # The check that keeps `--repo` inside its own meaning. Without it the
        # value still lands in the PATH of an api.github.com URL, so
        # `../../gists` asks a different endpoint and prints the answer as if
        # those were releases.
        "label": "tools: the downloads repository argument stops being checked",
        "file": "tools/downloads.py",
        "old": "    if not REPO.match(str(repo or \"\")):",
        "new": "    if False and not REPO.match(str(repo or \"\")):",
        "test": "test_the_downloads_tool_refuses_anything_that_is_not_owner_slash_name",
    },
    {
        # The crash id is printed in a record a user may paste into a report,
        # so its shape is the contract - not the hash behind it.
        "label": "crashlog: the crash id stops being twelve characters",
        "file": "beantester/crashlog.py",
        "old": ".hexdigest()[:12]",
        "new": ".hexdigest()",
        "test": "test_different_faults_get_different_fingerprints",
    },
    {
        # Written from the GUI tick, so the shared name is 1.4 chances a second
        # for as long as two windows are open.
        "label": "crashlog: the breadcrumb temp file gets a predictable name again",
        "file": "beantester/paths.py",
        "old": ("        handle, tmp = tempfile.mkstemp(dir=directory, prefix=name + \".\", "
                "suffix=\".tmp\")\n"),
        "new": ("        tmp = path + \".tmp\"\n"
                "        handle = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)\n"),
        "test": "test_two_breadcrumb_writers_do_not_share_one_temp_file",
    },
    {
        # Back to removing one known name. With a unique temp file that sweeps
        # nothing, and one orphan keeps `crashes/` alive for ever after.
        "label": "crashlog: the sweep for orphaned temp breadcrumbs stops sweeping",
        "file": "beantester/crashlog.py",
        "old": "            if now - os.path.getmtime(leftover) > keep:\n",
        "new": "            if False:\n",
        "test": "test_a_temp_breadcrumb_left_by_a_kill_is_swept_on_the_next_clean_exit",
    },
    {
        # atexit is LIFO, so without this call the diverts are closed by engine.py's
        # own handler AFTER faulthandler is off - which is what shipped.
        "label": "crashlog: the diverts are closed after the native handler is off",
        "file": "beantester/crashlog.py",
        "old": "            live._stop_live_engines()       "
               "# idempotent: stop() forgets the engine",
        "new": "            pass",
        "test": "test_the_diverts_are_closed_while_the_native_handler_is_still_armed",
    },
    {
        # The shipped cliff: full table -> new fingerprints refused -> every
        # occurrence of a fault that arrived late is a fresh record and a write.
        "label": "crashlog: the crash table refuses new faults instead of making room",
        "file": "beantester/crashlog.py",
        "old": "        _seen[fingerprint] = entry\n"
               "        if len(_seen) > MAX_RECORDS:\n"
               "            _seen.popitem(last=False)       "
               "# the least recently seen fault",
        "new": "        if len(_seen) < MAX_RECORDS:\n"
               "            _seen[fingerprint] = entry",
        "test": "test_a_repeating_fault_is_still_deduplicated_when_the_table_is_full",
    },
    {
        # Bounded, but evicting by ARRIVAL: the fault firing right now is thrown
        # out to make room for faults seen once each.
        "label": "crashlog: the crash table evicts by arrival instead of by recency",
        "file": "beantester/crashlog.py",
        "old": "    _seen.move_to_end(fingerprint)",
        "new": "    pass",
        "test": "test_the_table_makes_room_by_dropping_the_coldest_fault_not_the_busiest",
    },
    {
        # The provider recorded its own fault and was asked again from inside
        # itself: the same failing code, another record, another ask.
        "label": "crashlog: a provider's own fault asks the provider again",
        "file": "beantester/crashlog.py",
        "old": '    if getattr(_local, "in_provider", False):',
        "new": "    if False:",
        "test": "test_a_provider_that_records_a_fault_of_its_own_does_not_wedge_the_logger",
    },
    {
        # The shipped deadlock: the App's provider runs while the logger's only
        # lock is held, so a slow or re-entering provider wedges every thread.
        "label": "crashlog: the context provider runs under the lock again",
        "file": "beantester/crashlog.py",
        "old": "        extra = _context_provider() or {}",
        "new": "        with _lock:\n"
               "            extra = _context_provider() or {}",
        "test": "test_two_threads_can_build_their_context_at_the_same_time",
    },
    {
        # Two threads built a context for the same NEW fault; without the second
        # look the loser overwrites the record and writes it to disk again.
        "label": "crashlog: a fault recorded twice at once is written twice",
        "file": "beantester/crashlog.py",
        "old": "disk write. The context built here is simply dropped.\n"
               "            return _count_again(existing, fingerprint)",
        "new": "disk write. The context built here is simply dropped.\n"
               "            pass",
        "test": "test_the_same_new_fault_from_two_threads_at_once_is_one_record",
    },
    {
        # Back to reading the Tk variables on whichever thread failed: a Tcl call
        # from a worker waits for a main loop that may be waiting on the logger.
        "label": "crash: the GUI's crash report reads the form through Tk again",
        "file": "beantester/gui/crash.py",
        "old": "    raw = _FORMS.get(app)",
        "new": "    raw = app._raw_settings()",
        "test": "test_a_gui_crash_report_never_reads_tk_off_the_main_thread",
    },
    {
        # One byte of the recorded driver hash. The version resource still reads
        # 2.2 - which is exactly what a swapped kernel driver looks like.
        "label": "legal: the recorded WinDivert driver hash stops matching",
        "file": "beantester/legal.py",
        "old": "8da085332782708d8767bcace5327a6ec7283c17cfb85e40b03cd2323a90ddc2",
        "new": "0da085332782708d8767bcace5327a6ec7283c17cfb85e40b03cd2323a90ddc2",
        "test": "test_the_shipped_driver_is_byte_for_byte_the_one_we_recorded",
    },
    {
        # The line that makes an undetectable licence block. Without it this gate
        # agrees with the official action: informs, and passes.
        "label": "deps: an undetectable licence stops blocking",
        "file": "tools/dependency_gate.py",
        "old": "    if licence is None or not str(licence).strip():",
        "new": "    if False and (licence is None or not str(licence).strip()):",
        "test": "test_an_unknown_licence_blocks",
    },
    {
        # pydivert 4.0.0 blocked on a licence GPL-3.0 can take (2026-10-20).
        "label": "deps: GPL-2.0-or-later blocks again",
        "file": "tools/dependency_gate.py",
        "old": "    \"GPL-2.0-or-later\", \"GPL-3.0-only\", \"GPL-3.0-or-later\",\n",
        "new": "    \"GPL-3.0-only\", \"GPL-3.0-or-later\",\n",
        "test": "test_gpl2_or_later_passes_because_it_can_be_taken_under_gpl3",
    },
    {
        # Scorecard alert 20 (mcp pinned by semgrep): an ignore must expire.
        "label": "deps: an advisory set aside in osv-scanner.toml has no end date",
        "file": "osv-scanner.toml",
        "old": "ignoreUntil = 2026-11-20\n",
        "new": "# ignoreUntil = 2026-11-20\n",
        "test": "test_every_ignored_advisory_says_why_and_until_when",
    },
    {
        "label": "deps: the build-time hooks lose their named exception",
        "file": "tools/dependency_gate.py",
        "old": "    \"pyinstaller-hooks-contrib\": \"build-time hooks (GPL-2.0-or-later, runtime \"\n",
        "new": "    \"pyinstaller-hooks-contrib-x\": \"build-time hooks (GPL-2.0-or-later, runtime \"\n",
        "test": "test_an_exception_is_a_named_package_with_a_reason_beside_it",
    },
    {
        # A module quietly dropping out of the strict list. The check that
        # vanishes cannot fail, which is why the list is recorded twice.
        "label": "types: a module loses its strict typing quietly",
        "file": "pyproject.toml",
        "old": 'module = ["beantester.utils", "beantester.gui.rates", "beantester.gui.scope",',
        "new": 'module = ["beantester.gui.rates", "beantester.gui.scope",',
        "test": "test_the_strictly_typed_modules_only_ever_grow",
    },
    {
        # How the white menu got in: one of the two menus in the program was
        # built bare. The rule guard reads the source, so this is the patch it
        # has to see.
        "label": "gui: a context menu is built without the dark theme",
        "file": "beantester/gui/pages/stats.py",
        "old": "menu = style_menu(tk.Menu(self.frame, tearoff=0))",
        "new": "menu = tk.Menu(self.frame, tearoff=0)",
        "test": "test_every_context_menu_is_handed_to_the_dark_theme",
    },
    {
        # The other half, and the reason both exist: "style_menu was called" and
        # "the menu is dark" are two claims. This one breaks the wrapper while
        # leaving every call site intact, so only the behavioural test can see it.
        "label": "gui: the menu theme stops setting a background",
        "file": "beantester/gui/theme.py",
        "old": "        menu.configure(background=BG2, foreground=FG,",
        "new": "        menu.configure(foreground=FG,",
        "test": "test_the_statistics_copy_menu_is_dark_like_every_other_context_menu",
    },
    {
        # pack hands out space in CALL order, so a bar packed with nothing to sit
        # before goes in last and lands UNDER the whole page body. The fake cannot
        # render that - it can see the order and that the call stopped saying it.
        "label": "gui: the search bar comes back without saying where to sit",
        "file": "beantester/gui/pages/control.py",
        "old": "                       pady=(scaled(12), scaled(3)), before=self.scroll.canvas)",
        "new": "                       pady=(scaled(12), scaled(3)))",
        "test": "test_the_control_search_bar_can_be_switched_off_and_back_on",
    },
    {
        # The SAME call, broken the other way, and it is a different defect with a
        # different guard: named before the SCROLLBAR the bar takes the full width
        # first, so the scrollbar covers only what sits below this row. Measured on
        # real Tk: 269 px of a 300 px frame instead of 299.
        "label": "gui: the scrollbar stops short of the search row",
        "file": "beantester/gui/pages/control.py",
        "old": "before=self.scroll.canvas)",
        "new": "before=self.scroll.vsb)",
        "test": "test_the_scrollbar_covers_the_page_not_only_what_sits_below_the_search_bar",
    },
    {
        # The marks live on the FORM, so hiding the bar without clearing leaves
        # fields highlighted with nothing left to clear them from.
        "label": "gui: hiding the search leaves its marks on the form",
        "file": "beantester/gui/pages/control.py",
        "old": '        self.query_var.set("")\n'
               "        self._apply()               # unmarks, refolds, forgets the query",
        "new": "        pass",
        "test": "test_hiding_the_search_takes_its_marks_and_its_folds_with_it",
    },
    {
        # Focusing a widget that is not on screen swallows whatever the user
        # types next - the shortcut has to decline instead.
        "label": "gui: Ctrl+F still claims a hidden search box",
        "file": "beantester/gui/pages/control.py",
        "old": "        if not self._search_shown:\n            return False",
        "new": "        pass",
        "test": "test_one_ctrl_f_reaches_whichever_search_box_is_in_front",
    },
    {
        # Text written, translated and reviewed, then drawn by nobody: the BOOL
        # row returns before the hint. The field registry has had this guard for
        # a while; the pref registry did not, and lost a paragraph to it.
        "label": "prefs: a checkbox declares a hint its row cannot draw",
        "file": "beantester/gui/prefs.py",
        "old": '         default=False, section="scope"),',
        "new": '         default=False, hint="prefs.scope_view", section="scope"),',
        "test": "test_only_prefs_that_can_show_a_hint_declare_one",
    },
    {
        "label": "core: the Internet-only gate stops cutting the local network",
        "file": "beantester/core.py",
        "old": "        if self.internet_only and is_lan_ip(remote_ip):\n"
               '            return "internet_only"',
        "new": "        pass",
        "test": "test_internet_only_gate",
    },
    {
        # The carve-out the owner asked for. Without it the switch takes down the
        # local development server on the machine running the tool.
        "label": "utils: loopback stops being carved out of the local network",
        "file": "beantester/utils.py",
        "old": "    return \"loopback\" if address.is_loopback else \"lan\"",
        "new": "    return \"lan\"",
        "test": "test_is_lan_ip_carves_out_loopback",
    },
    {
        # Without its own row the drop falls through to the unnamed default and
        # is reported as packet LOSS - the exact confusion drop_flap was split
        # out to end.
        # Moved with DROP_BY_REASON when damage.py was carved out of engine.py
        # (2026-09-04). The registry reported it the same day: a pattern that no
        # longer matches is a SKIP, and a skip reads like a pass.
        "label": "engine: the Internet-only drop loses its own counter",
        "file": "beantester/damage.py",
        "old": '                  "internet_only": "drop_internet_only", "block": "drop_block",',
        "new": '                  "block": "drop_block",',
        "test": "test_every_drop_counter_and_drop_reason_is_classified",
    },
    {
        # Both switches on cuts everything but loopback. Silence there looks like
        # a broken tool rather than a tool doing as it was told.
        "label": "settings: both LAN switches on stops saying so",
        "file": "beantester/settings.py",
        "old": '        log(T("log.lan_and_internet_only"))',
        "new": "        pass",
        "test": "test_both_lan_switches_at_once_are_allowed_and_said_out_loud",
    },
    {
        # P2-13: every loopback packet is outbound, and nothing said so.
        "label": "settings: the loopback filter stops saying everything is upload",
        "file": "beantester/settings.py",
        "old": '    if g("filter") == "loopback" and _depends_on_direction(g):\n',
        "new": "    if False:\n",
        "test": "test_the_loopback_filter_says_that_everything_is_upload",
    },
    {
        "label": "settings: the loopback warning comes with the default filter too",
        "file": "beantester/settings.py",
        "old": '    if g("filter") == "loopback" and _depends_on_direction(g):\n',
        "new": '    if g("filter") in ("loopback", "both") and _depends_on_direction(g):\n',
        "test": "test_the_loopback_filter_says_that_everything_is_upload",
    },
    {
        "label": "settings: the loopback warning comes on every loopback run",
        "file": "beantester/settings.py",
        "old": '    return bool(g("down") or g("up") or g("asym") or g("nat_timeout")\n',
        "new": '    return True or bool(g("down") or g("up") or g("asym") or g("nat_timeout")\n',
        "test": "test_the_loopback_filter_says_that_everything_is_upload",
    },
    {
        # The subtlest of the six: a target is not a value with a direction, but
        # with loopback only its own sends carry its port as the local one.
        "label": "settings: a target process does not count for the loopback warning",
        "file": "beantester/settings.py",
        "old": '                or str(g("target") or "").strip())\n',
        "new": "                )\n",
        "test": "test_the_loopback_filter_says_that_everything_is_upload",
    },
    {
        # The hand-written list falling behind the registry: the command then
        # reproduces a DIFFERENT run, with nothing red to say so. That is how
        # --narrow-filter went missing for weeks.
        "label": "repro: a flag drops out of the reproduction command",
        "file": "beantester/repro.py",
        # The seven switches became a table when the complexity ratchet fired on
        # the seventh, so the mutation drops one ROW instead of one branch. Same
        # statement, and the same test still has to redden.
        "old": '("internet_only", "--internet-only"),\n',
        "new": "",
        "test": "test_every_setting_with_a_flag_reaches_the_reproduction_command",
    },
    {
        # The harness itself. It claimed pack order for months while answering in
        # creation order, so every ordering question had to go to a live render.
        "label": "harness: the fake stops honouring before= when packing",
        "file": "tests/fake_tk.py",
        "old": "        if before is not None and before in order:\n"
               "            index = order.index(before)",
        "new": "        if False:\n            index = 0",
        "test": "test_the_harness_models_pack_order_so_layout_tests_can_ask_about_it",
    },
    {
        # A checkbox takes a whole row BY KIND, so the pair goes back to a column
        # the moment the registry's override stops being read.
        "label": "gui: the form ignores a field's span override",
        "file": "beantester/gui/form.py",
        "old": "    return field.kind in SPAN_KINDS if field.span is None else field.span",
        "new": "    return field.kind in SPAN_KINDS",
        "test": "test_the_two_lan_switches_share_one_row",
    },
    {
        # How they shipped touching: the checkbox branch packed with no padding
        # while every other kind went through a cell that had some, so the pair
        # only looked wrong once two of them ended up in one row.
        "label": "gui: paired checkboxes lose the gap between them",
        "file": "beantester/gui/form.py",
        "old": '            widget.pack(side="left", anchor="w", padx=(0, _gap_after(field)))',
        "new": '            widget.pack(side="left", anchor="w")',
        "test": "test_the_two_lan_switches_share_one_row",
    },
    {
        # The measured reason there are two chains: one shared chain splits every
        # run across both directions, so each side sees about half the length the
        # user typed - and the error follows the traffic mix, so there is not even
        # a constant anyone could correct for.
        "label": "burst loss: the two run chains collapse into one shared flag",
        "file": "beantester/core.py",
        "old": "        self._loss_bad[is_outbound] = bad\n        return bad",
        "new": "        self._loss_bad[True] = bad\n        return bad",
        "test": "test_each_direction_gets_a_run_of_the_length_that_was_asked_for",
    },
    {
        # The bug the second analysis caught before it shipped: `p` depends on the
        # loss as much as on the run length, so leaving this to `set_loss_burst`
        # alone would let the ORDER of two setter calls decide correctness.
        "label": "burst loss: changing only the loss leaves the chain stale",
        "file": "beantester/core.py",
        # `_recompute_burst` became `_recompute` when the value sets went per
        # direction (it now re-derives both of them, not only the chain), so the
        # pattern follows the rename. Same statement: drop the re-derivation from
        # the setter that can change the loss.
        "old": "            # for the burst chain, from the run length too), so it has to be\n"
               "            # re-derived here - see _recompute.\n"
               "            self._recompute()",
        "new": "            pass",
        "test": "test_changing_only_the_loss_re_derives_the_chain",
    },
    {
        # A clamp that reports the number it was ASKED for is the silent lie this
        # whole feature was built to avoid: the session would deliver 83% while
        # every surface said 90%.
        "label": "burst loss: an impossible pair claims to deliver what was asked",
        "file": "beantester/core.py",
        "old": "        return (1.0, r, 1.0 / (1.0 + r))",
        "new": "        return (1.0, r, loss)",
        "test": "test_a_pair_that_cannot_exist_is_clamped_and_says_so",
    },
    {
        # Restarting a session inside a run means the first packets of the next
        # one vanish for a reason belonging to the previous session.
        "label": "burst loss: a new session starts inside the previous run",
        "file": "beantester/core.py",
        "old": "            self._loss_bad[True] = self._loss_bad[False] = False\n"
               "            self.loss_bursts = 0",
        "new": "            self.loss_bursts = 0",
        "test": "test_a_session_never_starts_inside_a_run",
    },
    {
        # The counter exists to tell "too short a session" from "this is not
        # working", so a counter stuck at zero is worse than none at all.
        "label": "burst loss: the run counter never counts",
        "file": "beantester/core.py",
        "old": "            bad = True\n            self.loss_bursts += 1",
        "new": "            bad = True",
        "test": "test_the_run_counter_answers_did_this_fire_at_all",
    },
    {
        # The shape the external review found (P1-1): a chain told to "stay bad"
        # at 100% still leaves the bad state at r and lets that packet through.
        "label": "burst loss: total loss walks the chain and lets packets through",
        "file": "beantester/core.py",
        "old": "        # way. This branch is also what keeps the division below from raising.\n"
               "        return None",
        "new": "        # way. This branch is also what keeps the division below from raising.\n"
               "        return (1.0, r, 1.0)",
        "test": "test_total_loss_loses_every_packet_whatever_the_run_length",
    },
    {
        # The shipped scenario walked step by step on one engine: the steps around
        # its outage must deliver their own loss, so a chain derived wrongly shows
        # up there even though the outage itself still drops everything.
        "label": "burst loss: the steps around a scenario's outage deliver the wrong loss",
        "file": "beantester/core.py",
        "old": "    p = loss * r / room",
        "new": "    p = r",
        "test": "test_the_shipped_lte_to_3g_outage_loses_everything",
    },
    {
        # The upload walks its own chain from its own loss, so it clamps on its
        # own - and until P3-4 the apply log never asked about it.
        "label": "burst loss: the upload's clamp and gap go unsaid",
        "file": "beantester/settings.py",
        "old": "    if g(\"asym\"):\n"
               "        _say_burst_loss_for(g(\"loss_up\"), g(\"loss_burst\"), _BURST_LINES_UP, log)",
        "new": "    pass",
        "test": "test_an_upload_the_runs_cannot_carry_is_said_out_loud",
    },
    {
        # The other half of the same helper: with the switch off the upload values
        # are not read, so a line about them describes a link nobody is producing.
        "label": "burst loss: leftover upload values are said with asymmetry off",
        "file": "beantester/settings.py",
        "old": "    if g(\"asym\"):\n"
               "        _say_burst_loss_for(g(\"loss_up\")",
        "new": "    if True:\n"
               "        _say_burst_loss_for(g(\"loss_up\")",
        "test": "test_upload_values_the_session_does_not_read_are_not_said",
    },
    {
        # The upload half of the strip said its loss without its run length, so an
        # upload losing in runs read exactly like one losing evenly (P3-4).
        "label": "summary: the upload loss is described without its run length",
        "file": "beantester/summary.py",
        "old": "             + _loss_parts(g, tr, num, \"loss_up\")",
        "new": "             + _plain_parts(g, tr, num, ((\"loss_up\", \"summary.loss\"),))",
        "test": "test_the_summary_strip_names_the_runs_each_direction_really_gets",
    },
    {
        # A threshold instead of asking the function that DECIDES: the strip then
        # claims runs the engine is not producing - at 100% loss, for one.
        "label": "summary: the upload's run length is compared instead of asked",
        "file": "beantester/summary.py",
        "old": "    if burst_loss_params(number_or_zero(g(key)) / 100.0,\n"
               "                         number_or_zero(g(\"loss_burst\"))) is not None:",
        "new": "    if number_or_zero(g(\"loss_burst\")) > 1.0:",
        "test": "test_the_summary_strip_names_the_runs_each_direction_really_gets",
    },
    {
        # The same shortcut in the download half, which asks inline (it says there
        # why): at 100% loss the strip would promise runs the engine never makes.
        "label": "summary: the download's run length is compared instead of asked",
        "file": "beantester/summary.py",
        "old": "        if burst_loss_params(number_or_zero(g(\"loss\")) / 100.0,\n"
               "                             number_or_zero(g(\"loss_burst\"))) is not None:",
        "new": "        if number_or_zero(g(\"loss_burst\")) > 1.0:",
        "test": "test_the_summary_strip_names_the_runs_each_direction_really_gets",
    },
    {
        # The plainest way to break convention 36, and the one a session in a
        # hurry would reach for: an update check, a crash reporter, a "quick
        # ping home". The static layer answers this one.
        "label": "telemetry: a network client is imported into the shipped package",
        "file": "beantester/summary.py",
        "old": "def settings_summary",
        "new": "import urllib.request\n\n\ndef settings_summary",
        "test": "test_the_shipped_package_imports_no_network_client",
    },
    {
        # The bypass a module-name scan cannot see: `windll.wininet` needs no
        # import statement, so nothing about its spelling looks like networking.
        # This is the entry that justifies the ctypes half existing at all.
        "label": "telemetry: a network library reached through ctypes",
        "file": "beantester/winenv.py",
        "old": "        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))",
        "new": "        ctypes.windll.wininet.InternetOpenW(0, 0, 0, 0, 0)",
        "test": "test_ctypes_opens_only_local_windows_libraries",
    },
    {
        # The bypass the entry above cannot see: the library is ALLOWED. iphlpapi
        # reads the socket table for portmap.py and exports IcmpSendEcho2 for
        # anybody, and the check by library name passed this line on 2026-09-21
        # without a word. The function-level half is what reddens it.
        "label": "telemetry: a ping through the allowed iphlpapi",
        "file": "beantester/winenv.py",
        "old": "        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))",
        "new": "        ctypes.windll.iphlpapi.IcmpSendEcho2(0, 0, 0, 0, 0, 0, 0, 0, 0, 0)",
        "test": "test_no_allowed_library_is_used_to_send_a_packet",
    },
    {
        # The bypass an outside review found, and the measurement confirmed: the
        # scan read `socket.x(...)` and nothing else, so `import socket as s`
        # walked straight through - as did the from-import form. Registering the
        # IMPORT is what closes it, because a statement names its module whatever
        # the local name becomes.
        "label": "telemetry: a module reaches for socket under an alias",
        "file": "beantester/views.py",
        "old": "def sort_events(",
        "new": "import socket as _s\n\n\ndef sort_events(",
        "test": "test_only_named_files_may_import_a_module_that_reaches_outside",
    },
    {
        # The RUNTIME half, and the only one of the three that no AST can answer:
        # the module name is assembled from two strings. Measured: the audit hook
        # reported urllib, http, http.client and ssl the moment the line ran.
        "label": "telemetry: a client imported under a computed name at runtime",
        "file": "beantester/cli.py",
        "old": "    args = build_arg_parser().parse_args(argv)\n",
        "new": "    args = build_arg_parser().parse_args(argv)\n"
               "    __import__('url' + 'lib.request')\n",
        "test": "test_a_real_run_raises_no_network_audit_event",
    },
    {
        # The counter simply not counting. Its own tile would read 0 for ever,
        # which is indistinguishable from a session where nothing overtook
        # anything - the exact confusion the counter exists to end.
        "label": "reordering: an overtaken packet is not counted",
        "file": "beantester/engine.py",
        "old": '            self._bump("reordered")',
        "new": "            pass",
        "test": "test_a_packet_that_is_overtaken_is_counted_as_reordered",
    },
    {
        # The other direction, and the one a bare "does it count?" test misses:
        # a counter that increments per delivered packet passes the test above
        # and means nothing.
        "label": "reordering: every packet counts as reordered",
        "file": "beantester/engine.py",
        "old": "        if arrived < self._last_sent[is_out]:",
        "new": "        if True:",
        "test": "test_packets_that_keep_their_order_are_not_counted",
    },
    {
        # One shared high-water mark instead of one per direction. Ordinary
        # two-way traffic then ticks the counter for inbound and outbound
        # packets overtaking each other, which no receiver can observe.
        "label": "reordering: one high-water mark shared by both directions",
        "file": "beantester/engine.py",
        "old": "        if arrived < self._last_sent[is_out]:\n"
               '            self._bump("reordered")\n'
               "        else:\n"
               "            self._last_sent[is_out] = arrived",
        "new": "        if arrived < self._last_sent[True]:\n"
               '            self._bump("reordered")\n'
               "        else:\n"
               "            self._last_sent[True] = arrived",
        "test": "test_the_two_directions_are_judged_separately",
    },
    {
        # Marking a packet as sent on the FAILURE path. The packet behind it is
        # then judged against one that never reached the stack and reported as
        # overtaken by it. Surgical on purpose: it touches only the except
        # branch, so the other four tests here stay green and this one is shown
        # to be load-bearing on its own.
        "label": "reordering: a refused send still moves the mark",
        "file": "beantester/engine.py",
        "old": '                if self._release_lost(copy, key, "drop_send") and session.live:\n',
        "new": "                self._note_order(arrived,\n"
               '                                 bool(getattr(packet, "is_outbound", True)))\n'
               '                if self._release_lost(copy, key, "drop_send") and session.live:\n',
        "test": "test_a_packet_the_driver_refused_does_not_make_the_next_one_look_overtaken",
    },
    {
        # The mark surviving a restart while the counter is zeroed. The next
        # session then reports reordering it never did, on its very first
        # packets, and the numbers look plausible.
        "label": "reordering: a restart keeps the previous high-water mark",
        "file": "beantester/engine.py",
        "old": "        self._last_sent = {True: -1, False: -1}",
        "new": '        self._last_sent = getattr(self, "_last_sent", {True: -1, False: -1})',
        "test": "test_a_restarted_session_does_not_inherit_the_previous_high_water_mark",
    },
    {
        # The comfortable answer: a megabit as 1024*1024 bits makes 1024 KB/s come
        # out as exactly 8.00, which is the number a reader expects and is 4.9%
        # wrong. Nothing but an assertion on the digits can catch it, because the
        # wrong version looks MORE right than the correct one.
        "label": "units: a megabit becomes binary, so 1024 KB/s reads 8.00",
        "file": "beantester/gui/rates.py",
        "old": '    ("mbit", "Mbit/s", 1024.0 * 8.0 / 1_000_000.0),',
        "new": '    ("mbit", "Mbit/s", 1024.0 * 8.0 / 1_048_576.0),',
        "test": "test_a_kilobyte_here_is_1024_bytes_and_a_megabit_is_a_million_bits",
    },
    {
        # Writing the LABEL into ui.json instead of the value. It survives the
        # restart, matches no known unit, falls back to KB/s - and reads as "the
        # preference does not stick" rather than as a bug in the write.
        "label": "units: the dropdown stores its label instead of its value",
        "file": "beantester/gui/panels/settings.py",
        "old": "                     self._store(k, m.get(v.get())), add=\"+\")",
        "new": "                     self._store(k, v.get()), add=\"+\")",
        "test": "test_the_dropdown_stores_the_value_and_never_the_label",
    },
    {
        # The view over the registry replaced by a list of names - the drift this
        # project keeps paying for, and invisible until a third rate field exists.
        "label": "units: the rate fields become a hand-written list",
        "file": "beantester/gui/rates.py",
        "old": "RATE_FIELD_KEYS = tuple(f.key for f in FIELD_DEFS if f.unit == BASE_LABEL)",
        "new": 'RATE_FIELD_KEYS = ("down",)',
        "test": "test_the_rate_fields_are_a_view_over_the_registry_not_a_list_of_names",
    },
    {
        # "1024 KB/s" printed beside a box that says 1024. Harmless-looking, and
        # the reason the readout exists at all is that it says something the box
        # does not.
        "label": "units: the converted readout repeats the value in the base unit",
        "file": "beantester/gui/form.py",
        "old": "            if unit == DEFAULT_UNIT or var is None:",
        "new": "            if var is None:",
        "test": "test_the_converted_readout_appears_only_when_there_is_something_to_convert",
    },
    {
        # The WIRING rather than the label: the page stops reacting to the
        # preference, so the readout keeps naming the unit you just changed away
        # from until something else rebuilds the form. Worth its own entry because
        # this reaction has already moved once (out of App.set_pref, which sits on
        # the size ratchet) and the test had to be pointed at the real path before
        # it could see the difference.
        "label": "units: the Control page stops reacting to the unit preference",
        "file": "beantester/gui/pages/control.py",
        "old": "            self.form.sync_rate_hints()",
        "new": "            pass",
        "test": "test_the_converted_readout_appears_only_when_there_is_something_to_convert",
    },
    {
        # The reset that answers a SYN loses its ACK - which is the shape the
        # project measured being IGNORED in SYN_SENT twice, a year and a month
        # apart. It looks like it works: the reset goes out and rst_sent counts it.
        "label": "block: the reset answering a SYN goes back to having no ACK",
        "file": "beantester/core.py",
        "old": "                seq, ack = 0, (getattr(tcp, \"seq_num\", 0) + 1) & 0xFFFFFFFF",
        "new": "                seq, ack = getattr(tcp, \"ack_num\", 0), None",
        "test": "test_the_reset_that_answers_a_syn_acknowledges_it",
    },
    {
        # The SYN-ACK arms the reset again: a connection made while RST is on never
        # opens (connect() times out, rst_sent counting) instead of being reset.
        "label": "rst: a new connection's SYN-ACK arms the reset again",
        "file": "beantester/core.py",
        "old": "                trigger = not (is_syn or is_synack) and (",
        "new": "                trigger = not is_syn and (",
        "test": "test_a_reset_switched_on_before_a_connection_lets_it_open_and_resets_it",
    },
    {
        # The same, one step earlier: packet_meta stops telling a SYN-ACK apart (the
        # reading before 2026-11-04 - a SYN-ACK is neither a SYN nor a SYN-ACK).
        "label": "rst: packet_meta does not tell a SYN-ACK apart",
        "file": "beantester/core.py",
        "old": "                    is_synack = bool(getattr(tcp, \"ack\", False))\n"
               "                    is_syn = not is_synack",
        "new": "                    is_syn = not getattr(tcp, \"ack\", False)",
        "test": "test_a_reset_switched_on_before_a_connection_lets_it_open_and_resets_it",
    },
    {
        # A refusal counted as a connection torn down. Both numbers reach the user
        # (connections_reset in the CSV and the repro report), and neither would
        # mean anything afterwards.
        "label": "block: a refusal is counted as a connection torn down",
        "file": "beantester/engine.py",
        "old": "                    self._bump(RST_BY_REASON.get(dec.reason, \"rst_reset\"))",
        "new": "                    self._bump(\"rst_reset\")",
        "test": "test_every_forged_reset_is_counted_under_its_own_cause",
    },
    {
        # The mode stops being a mode: every block answers, which changes what
        # every existing block does to the traffic it was already blocking.
        "label": "block: the refuse mode is ignored and every block answers",
        "file": "beantester/core.py",
        "old": "                                self.block_reject and is_tcp and is_outbound)",
        "new": "                                is_tcp and is_outbound)",
        "test": "test_a_blocked_connection_is_refused_only_when_the_mode_is_on",
    },
    {
        # The rate limit goes back to a log line per failed injection. The RST
        # feature could only fail slowly (a cooldown per flow); a refusal fires on
        # every SYN retransmit, and the GUI applies every line on the UI thread.
        "label": "block: a failed refusal is logged per packet again",
        "file": "beantester/engine.py",
        "old": "            self._warn_rst_failed(e)",
        "new": "            self.log(f\"{T('log.rst_inject_failed')} ({e})\")",
        "test": "test_a_reset_that_cannot_be_injected_is_reported_once_not_per_packet",
    },
    {
        # The two limits that would forge a reset nobody receives. UDP first: a
        # blocked datagram would get a TCP reset built from a packet with no TCP
        # header at all.
        "label": "block: the refusal stops checking that this is outbound TCP",
        "file": "beantester/core.py",
        "old": "                                self.block_reject and is_tcp and is_outbound)",
        "new": "                                self.block_reject)",
        "test": "test_what_the_refusal_deliberately_does_not_answer",
    },
    {
        # The exact line Chocolatey's moderation refused, and the branch pin that
        # came with it. One line carries both faults, so one mutation restores both.
        "label": "packaging: the Chocolatey icon goes back to a branch on github.com",
        "file": "packaging/chocolatey/bean-network-tester.nuspec.in",
        "old": "    <iconUrl>{{ICON_URL}}</iconUrl>",
        "new": "    <iconUrl>{{REPO_URL}}/raw/master/bean.png</iconUrl>",
        "test": "test_the_chocolatey_icon_is_a_pinned_cdn_url",
    },
    {
        # Two directions losing different amounts need two chains, because p is
        # derived from the loss. Sharing one pair meant re-deriving it reset BOTH
        # runs, so a change to the upload ended the download's run in flight.
        "label": "core: the burst chains share one reset again",
        "file": "beantester/core.py",
        "old": "                self._loss_bad[outbound] = False",
        "new": "                self._loss_bad[True] = self._loss_bad[False] = False",
        "test": "test_raising_the_upload_loss_does_not_cut_a_download_run_in_flight",
    },
    {
        # ...and the other half of the same fix: both chains derived from the
        # DOWNLOAD loss, so the upload walks a chain built for the wrong number.
        "label": "core: both burst chains come from the download loss",
        "file": "beantester/core.py",
        "old": "        params = burst_loss_params(loss, self.loss_burst)",
        "new": "        params = burst_loss_params(self.loss, self.loss_burst)",
        "test": "test_raising_the_upload_loss_does_not_cut_a_download_run_in_flight",
    },
    {
        # The rejected design, where an absent upload value simply means zero. A
        # profile written before asymmetry then silently becomes "7% down, 0% up"
        # - it still LOADS, which is why loading was never the question.
        "label": "core: upload values are read whether or not the switch is on",
        "file": "beantester/core.py",
        "old": "        if self.asymmetric:",
        "new": "        if True:",
        "test": "test_a_profile_written_before_asymmetry_still_means_what_it_meant",
    },
    {
        # Without impairs, `--asym --loss-up 50` cuts half of everything this
        # machine sends, with no target and no deadline, and starts in silence.
        "label": "fields: an upload impairment stops declaring its blast radius",
        "file": "beantester/fields.py",
        "old": '          cli="loss-up", impairs=IMPAIRS_ALL, live_when="asym",',
        "new": '          cli="loss-up", live_when="asym",',
        "test": "test_an_upload_impairment_earns_the_blast_radius_warning",
    },
    {
        # ...and without live_when it cries wolf on the ordinary path of trying
        # the feature and unticking the box again.
        "label": "fields: an upload impairment forgets which switch reads it",
        "file": "beantester/fields.py",
        "old": '          cli="loss-up", impairs=IMPAIRS_ALL, live_when="asym",',
        "new": '          cli="loss-up", impairs=IMPAIRS_ALL,',
        "test": "test_an_upload_value_left_behind_by_the_switch_warns_about_nothing",
    },
    {
        # The switch is the first BOOL in the profile scope. Dropped from it,
        # every saved asymmetric profile comes back symmetric with all seven
        # values present - the wrong link, described in full.
        "label": "fields: the asymmetry switch leaves the profile scope",
        "file": "beantester/fields.py",
        "old": '          tip="tips.asym", span=True, cli="asym", in_profile=True,',
        "new": '          tip="tips.asym", span=True, cli="asym", in_profile=False,',
        "test": "test_the_switch_survives_a_profile_round_trip",
    },
    {
        # The uniform number_string both form loaders used before a profile field
        # could be a checkbox: the switch arrives as the string "0", which real
        # tkinter coerces back to False by luck.
        "label": "fields: a profile switch reaches the form as text",
        "file": "beantester/fields.py",
        "old": "    return bool(value) if FIELDS[key].kind == BOOL else number_string(value)",
        "new": "    return number_string(value)",
        "test": "test_a_profile_switch_reaches_the_form_as_a_switch_not_as_text",
    },
    # -- the Tools tab (2026-09-23) -------------------------------------------- #
    {
        # A hand-written list here is what hid two Statistics tabs from the render
        # check for months; derived, a new tool is measured the day it lands.
        "label": "toolbox: the sub-tab list stops following the registry",
        "file": "beantester/gui/pages/toolbox.py",
        "old": "    SUBPAGES = tuple((tool.id, tool.label) for tool in TOOLS)",
        "new": "    SUBPAGES = ()",
        "test": "test_the_tools_page_is_the_renderer_of_its_registry",
    },
    {
        # The render check selects a sub-tab and measures at once; a panel built
        # only from <<NotebookTabChanged>> would be an empty tab when measured.
        "label": "toolbox: select no longer builds the panel it shows",
        "file": "beantester/gui/pages/toolbox.py",
        "old": "            self.tool_nbs[group_id].select(in_group.index(tool_id))\n"
               "        self._ensure(tool_id)",
        "new": "            self.tool_nbs[group_id].select(in_group.index(tool_id))",
        "test": "test_a_panel_is_built_on_first_view_and_the_open_tab_is_remembered",
    },
    {
        # The row menus know tools, not groups: "Ping this address" from the
        # Sockets tool would land on the This computer group's row.
        "label": "toolbox groups: select shows the tool but not its group",
        "file": "beantester/gui/pages/toolbox.py",
        "old": "            self.nb.select([group.id for group in self.groups].index(group_id))\n",
        "new": "",
        "test": "test_the_tools_page_is_the_renderer_of_its_registry",
    },
    {
        "label": "toolbox groups: a group with no tool still gets a tab",
        "file": "beantester/gui/pages/toolbox.py",
        "old": "        self.groups = tuple(group for group in GROUPS if tools_in(group.id, TOOLS))",
        "new": "        self.groups = GROUPS",
        "test": "test_a_panel_is_built_on_first_view_and_the_open_tab_is_remembered",
    },
    {
        # A click on a group's tab changes the tool on screen: unheard, ui.json
        # would keep the tool of the group left behind.
        "label": "toolbox groups: a click on a group is not heard",
        "file": "beantester/gui/pages/toolbox.py",
        "old": "        self.nb.bind(\"<<NotebookTabChanged>>\", lambda e: self._on_subpage())\n",
        "new": "",
        "test": "test_a_group_keeps_its_own_tool_and_ui_json_keeps_the_tool",
    },
    {
        "label": "toolbox: a tool that is gone from the registry breaks the page",
        "file": "beantester/gui/pages/toolbox.py",
        "old": "        if tool_id not in TOOL_BY_ID:\n            tool_id = TOOLS[0].id",
        "new": "        if False:\n            tool_id = TOOLS[0].id",
        "test": "test_a_panel_is_built_on_first_view_and_the_open_tab_is_remembered",
    },
    # -- what this system offers (capabilities, Linux stage 2, 2026-10-20) --------- #
    {
        # MEASURED on Linux before the gate: every ping "failed" with code -1, and the
        # Adapters tab was two blank tables.
        "label": "toolbox: a tool this system lacks gets its panel built anyway",
        "file": "beantester/gui/pages/toolbox.py",
        "old": "            if reason is not None:\n",
        "new": "            if False:\n",
        "test": "test_a_tool_this_system_lacks_says_so_and_builds_nothing",
    },
    {
        "label": "capabilities: every system is said to have every API",
        "file": "beantester/capabilities.py",
        "old": "    return bool(CAPABILITIES[name].module.supported())\n",
        "new": "    return True\n",
        "test": "test_windows_offers_every_capability_and_linux_ping_when_it_may_send",
    },
    {
        # A tool that needs nothing would be hidden on every system, without a word.
        "label": "capabilities: a tool that needs nothing is said to need something",
        "file": "beantester/capabilities.py",
        "old": "    if not name:\n        return True\n",
        "new": "    if not name:\n        return False\n",
        "test": "test_a_tool_that_needs_nothing_is_always_available_and_a_typo_is_loud",
    },
    {
        "label": "capabilities: Ping forgets what it needs",
        "file": "beantester/gui/toolbox/__init__.py",
        "old": "PingPanel, NETWORK, sends=True, needs=\"ping\"),\n",
        "new": "PingPanel, NETWORK, sends=True),\n",
        "test": "test_every_tool_needs_a_real_capability_and_the_one_its_logic_imports",
    },
    {
        "label": "capabilities: a reset is said to exist off Windows without asking the kernel",
        "file": "beantester/tcpreset.py",
        "old": "    if sys.platform.startswith(\"win\"):\n        return True\n"
               "    return sys.platform.startswith(\"linux\") and _Linux().can_destroy()\n",
        "new": "    return True\n",
        "test": "test_windows_offers_every_capability_and_linux_ping_when_it_may_send",
    },
    {
        "label": "capabilities: the row menus offer Ping on a system without it",
        "file": "beantester/gui/toolbox/ping.py",
        "old": "    if not capabilities.available(\"ping\"):\n        return False\n",
        "new": "    if False:\n        return False\n",
        "test": "test_a_row_menu_greys_out_what_this_system_lacks",
    },
    {
        "label": "capabilities: the row menus offer TCP health on a system without it",
        "file": "beantester/gui/toolbox/tcphealth.py",
        "old": "    return capabilities.available(\"tcp_health\") and tcphealth.watchable(",
        "new": "    return tcphealth.watchable(",
        "test": "test_a_row_menu_greys_out_what_this_system_lacks",
    },
    {
        "label": "capabilities: the Connections page offers a reset on a system without one",
        "file": "beantester/gui/field_actions.py",
        "old": "    return capabilities.available(\"tcp_reset\") and tcpreset.resettable(\n",
        "new": "    return tcpreset.resettable(\n",
        "test": "test_a_row_menu_greys_out_what_this_system_lacks",
    },
    {
        # App._tick refreshes the page in one try with the summary bar and the
        # secondary windows: an unguarded panel would stop them every 700 ms.
        "label": "toolbox: a panel's refresh reaches the tick unguarded",
        "file": "beantester/gui/pages/toolbox.py",
        "old": '            self._each("refresh", panels=(panel,))',
        "new": "            panel.refresh()",
        "test": "test_a_tool_that_fails_does_not_take_the_tab_or_the_tick_down",
    },
    {
        "label": "toolbox: a rebuild no longer tears the panels down",
        "file": "beantester/gui/pages/toolbox.py",
        "old": '    def teardown(self):\n        self._each("teardown")',
        "new": "    def teardown(self):\n        pass",
        "test": "test_a_rebuild_puts_the_typing_timer_away_first",
    },
    {
        # Saved only when the pause runs out, a language change inside it loses
        # the last word typed.
        "label": "toolbox: the tester remembers what was typed only after the pause",
        "file": "beantester/gui/toolbox/exprtest.py",
        "old": "        self.memory[name] = self.vars[name].get()\n        self.debounce()",
        "new": "        self.debounce()",
        "test": "test_the_tester_answers_and_names_the_term_that_decided",
    },
    {
        # Empty in the Process field means ALL traffic once applied.
        "label": "toolbox: Use sends an empty expression into the Control field",
        "file": "beantester/gui/toolbox/exprtest.py",
        "old": '        return verdict.state in USABLE and bool(self.vars["expression"].get().strip())',
        "new": "        return verdict.state in USABLE",
        "test": "test_use_replaces_the_field_and_refuses_an_empty_or_unreadable_expression",
    },
    {
        # matches() says False for a value it cannot read; shown to a person that
        # is a statement about the expression, which is fine.
        "label": "exprtest: an address that is not one answers 'does not match'",
        "file": "beantester/nettools/exprtest.py",
        "old": '        raise _BadValue("tools.exprtest.bad_ip") from None',
        "new": "        return (text,)",
        "test": "test_an_unreadable_value_is_reported_as_the_value_not_as_no_match",
    },
    {
        "label": "exprtest: a number is anything isdigit() accepts",
        "file": "beantester/nettools/exprtest.py",
        "old": "    if not _DIGITS.fullmatch(text):",
        "new": "    if not text.isdigit():",
        "test": "test_only_ascii_digits_are_a_number",
    },
    {
        "label": "exprtest: a pid left in the box is held against an address",
        "file": "beantester/nettools/exprtest.py",
        "old": "    if field.expr_kind != KIND_PROCESS:\n        pid = \"\"",
        "new": "    if False:\n        pid = \"\"",
        "test": "test_a_pid_left_behind_does_not_touch_a_field_that_has_none",
    },
    {
        # A session skips an empty block matcher; the tester said "Matches" there.
        "label": "exprtest: an empty block field matches everything again",
        "file": "beantester/nettools/exprtest.py",
        "old": "    idle = matcher.is_empty and field.impairs == IMPAIRS_MATCHED\n",
        "new": "    idle = False\n",
        "test": "test_the_tester_answers_what_a_session_does_with_the_same_value",
    },
    {
        "label": "exprtest: every empty field blocks nothing, the target and destination too",
        "file": "beantester/nettools/exprtest.py",
        "old": "    idle = matcher.is_empty and field.impairs == IMPAIRS_MATCHED\n",
        "new": "    idle = matcher.is_empty\n",
        "test": "test_an_empty_field_takes_every_value_where_it_bounds_and_none_where_it_blocks",
    },
    {
        "label": "exprtest: an empty block field is flagged but still tested as everything",
        "file": "beantester/nettools/exprtest.py",
        "old": "    if idle:\n        return Verdict(NO_MATCH, **shape)\n",
        "new": "    if False:\n        return Verdict(NO_MATCH, **shape)\n",
        "test": "test_the_tester_answers_what_a_session_does_with_the_same_value",
    },
    {
        "label": "exprtest: an empty block field also says it matches everything",
        "file": "beantester/nettools/exprtest.py",
        "old": '    shape = {"canonical": matcher.describe(), "everything": matcher.is_empty and not idle,\n',
        "new": '    shape = {"canonical": matcher.describe(), "everything": matcher.is_empty,\n',
        "test": "test_an_empty_field_takes_every_value_where_it_bounds_and_none_where_it_blocks",
    },
    {
        "label": "toolbox: the tester does not say an empty block field blocks nothing",
        "file": "beantester/gui/toolbox/exprtest.py",
        "old": "        if verdict.takes_no_part:\n            lines.append(T(\"tools.exprtest.note_takes_no_part\"))\n",
        "new": "        if False:\n            lines.append(T(\"tools.exprtest.note_takes_no_part\"))\n",
        "test": "test_an_empty_block_field_reads_as_blocking_nothing",
    },
    {
        "label": "toolbox: an empty block field also reads 'no part of the expression covers'",
        "file": "beantester/gui/toolbox/exprtest.py",
        "old": "                and not verdict.takes_no_part):\n",
        "new": "                and True):\n",
        "test": "test_an_empty_block_field_reads_as_blocking_nothing",
    },
    {
        # The logic package calls the window: the day a --tool form of it could no
        # longer exist without a display.
        "label": "exprtest: the logic imports the window",
        "file": "beantester/nettools/exprtest.py",
        "old": "from ..fields import EXPR, FIELDS, IMPAIRS_MATCHED\n",
        "new": "from ..fields import EXPR, FIELDS, IMPAIRS_MATCHED\n"
               "from ..gui import theme  # noqa: F401\n",
        "test": "test_nettools_never_reaches_up_into_the_window",
    },
    {
        # The README promise edited on its own: without the exact-sentence check the
        # guard below it would go quiet while the reworded promise stood unchecked.
        "label": "toolbox promise: the README sentence is reworded behind the check",
        "file": "README.md",
        "old": "  own public address, when you press Check, and Port scan connects to the ports you choose on\n",
        "new": "  own public address, when you press Check, and Port scan connects to any ports it likes on\n",
        "test": "test_the_tools_tab_promise_holds_for_everything_its_code_can_send",
    },
    {
        # One allowlist entry and a reason would let a sending tool past the
        # package-wide guard; the tab's own promise must still go red.
        "label": "toolbox promise: a tool reaches for a socket",
        "file": "beantester/nettools/exprtest.py",
        "old": "import ipaddress\nimport re\n",
        "new": "import ipaddress\nimport re\nimport socket  # noqa: F401\n",
        "test": "test_the_tools_tab_promise_holds_for_everything_its_code_can_send",
    },
    {
        # a tool that sends is not marked as sending, so the promise would not name it.
        "label": "toolbox promise: Ping is not marked as sending",
        "file": "beantester/gui/toolbox/__init__.py",
        "old": "    Tool(PingPanel.ID, PingPanel.LABEL, PingPanel, NETWORK, sends=True, needs=\"ping\"),\n",
        "new": "    Tool(PingPanel.ID, PingPanel.LABEL, PingPanel, NETWORK, needs=\"ping\"),\n",
        "test": "test_the_promise_names_exactly_the_tools_that_send",
    },
    {
        # the echo named by a second module: WIRE_ALLOWED names a PLACE.
        "label": "telemetry: a module other than icmp.py names the echo request",
        "file": "beantester/nettools/ping.py",
        "old": "def send(target, wait_s, system=None, size=DEFAULT_SIZE):\n",
        "new": ('def send(target, wait_s, system=None, size=DEFAULT_SIZE):\n'
                '    _unused = "IcmpSendEcho2"\n'),
        "test": "test_no_allowed_library_is_used_to_send_a_packet",
    },
    {
        # Learn's other layout: the TTL read from a byte of the data pointer.
        "label": "ping: the reply is read with the 32-bit layout",
        "file": "beantester/icmp.py",
        "old": "_V4_TTL = 24\n",
        "new": "_V4_TTL = 20\n",
        "test": "test_an_ipv4_reply_is_read_with_the_native_layout",
    },
    {
        # a mistyped address handed to the name lookup puts a DNS query on the wire.
        "label": "ping: a mistyped address goes to the name lookup",
        "file": "beantester/nettools/ping.py",
        "old": '    if ":" in name or "%" in name or _NUMERIC.match(name.rsplit(".", 1)[-1]):\n',
        "new": '    if ":" in name or "%" in name:\n',
        "test": "test_what_is_not_one_address_or_name_is_refused_before_any_lookup",
    },
    {
        # the last answer of a replaced run counted as the new run's first.
        "label": "ping: an answer for a replaced run lands on the new one",
        "file": "beantester/gui/toolbox/ping.py",
        "old": "        if run is not self.run:\n",
        "new": "        if False:\n",
        "test": "test_an_answer_for_a_replaced_run_is_dropped",
    },
    {
        # a request asked for before Stop and started after it still looks the name up.
        "label": "ping: a request stopped before it began still looks up",
        "file": "beantester/nettools/ping.py",
        "old": ("    if wanted is not None and not wanted():\n        return target, None\n"
                "    target = resolve(target, lookup)\n"),
        "new": "    target = resolve(target, lookup)\n",
        "test": "test_a_request_no_longer_wanted_before_or_after_the_lookup_sends_nothing",
    },
    {
        # Stop pressed during a lookup that takes seconds: the echo goes after it.
        "label": "ping: Stop during the lookup still sends the echo",
        "file": "beantester/nettools/ping.py",
        "old": ("    target = resolve(target, lookup)\n    if wanted is not None and not wanted():\n"
                "        return target, None\n"),
        "new": "    target = resolve(target, lookup)\n",
        "test": "test_nothing_is_sent_after_stop_even_by_a_request_asked_for_before_it",
    },
    {
        # a run replaced by "Ping this address" during its lookup still pings its address.
        "label": "ping: a replaced run's lookup still sends",
        "file": "beantester/gui/toolbox/ping.py",
        "old": "        return self.running and self.run is run\n",
        "new": "        return self.running\n",
        "test": "test_nothing_is_sent_after_stop_even_by_a_request_asked_for_before_it",
    },
    {
        # a reset, a bug marker or a warning cut the Ping's run as if the session changed.
        "label": "engine: every event kind moves the session mark",
        "file": "beantester/engine.py",
        "old": "            if kind in MARK_KINDS:\n",
        "new": "            if True:\n",
        "test": "test_the_session_mark_moves_only_when_the_impairing_changes",
    },
    {
        # the ping out while the session changed counted in the part it went in.
        "label": "ping: a ping across a change is counted in a part",
        "file": "beantester/nettools/ping.py",
        "old": "        counted = answered_mark == mark\n",
        "new": "        counted = True\n",
        "test": "test_a_run_is_cut_into_parts_where_the_session_changed",
    },
    {
        # one part for the whole run: the average across the change again.
        "label": "ping: a run is never cut into parts",
        "file": "beantester/nettools/ping.py",
        "old": "        if not self.parts or self.parts[-1].mark != mark:\n",
        "new": "        if not self.parts:\n",
        "test": "test_a_run_is_cut_into_parts_where_the_session_changed",
    },
    {
        # jitter as the signed sum: a round trip going up and down cancels out.
        "label": "ping: jitter sums signed moves",
        "file": "beantester/nettools/ping.py",
        "old": "            self._moved += abs(rtt - self._last)\n",
        "new": "            self._moved += rtt - self._last\n",
        "test": "test_jitter_the_95th_percentile_and_the_longest_run_of_losses",
    },
    {
        # a reply does not end the run of losses: the longest run is all of them.
        "label": "ping: a reply does not end a run of losses",
        "file": "beantester/nettools/ping.py",
        "old": "        self._lost_now = 0\n        self.replies += 1\n",
        "new": "        self.replies += 1\n",
        "test": "test_jitter_the_95th_percentile_and_the_longest_run_of_losses",
    },
    {
        # the 95th percentile read as the highest.
        "label": "ping: the 95th percentile is the highest",
        "file": "beantester/nettools/ping.py",
        "old": "        rank, seen = math.ceil(0.95 * self.replies), 0\n",
        "new": "        rank, seen = self.replies, 0\n",
        "test": "test_jitter_the_95th_percentile_and_the_longest_run_of_losses",
    },
    {
        # a size past ping.exe's largest let through.
        "label": "ping: a size over 65500 is let through",
        "file": "beantester/nettools/ping.py",
        "old": "    if not _SIZE.match(typed) or int(typed) > MAX_SIZE:\n",
        "new": "    if not _SIZE.match(typed):\n",
        "test": "test_a_size_that_is_not_whole_bytes_up_to_the_largest_is_refused",
    },
    {
        # "until Stop" (0) done at once.
        "label": "ping: a run without a number is done at once",
        "file": "beantester/nettools/ping.py",
        "old": "        return bool(self.count) and self.total.sent >= self.count\n",
        "new": "        return self.total.sent >= self.count\n",
        "test": "test_a_run_asked_for_a_number_of_pings_is_done_after_the_last",
    },
    {
        # only the run's totals in the report, not each part's.
        "label": "ping: the report leaves out the parts' numbers",
        "file": "beantester/nettools/ping.py",
        "old": "    if len(run.parts) > 1:\n",
        "new": "    if False:\n",
        "test": "test_a_run_is_cut_into_parts_where_the_session_changed",
    },
    {
        # the mark read once, at the request: a change while it was out goes unseen.
        "label": "ping: the session mark is not read again at the answer",
        "file": "beantester/gui/toolbox/ping.py",
        "old": "        run.add(sent_at, answer, mark, self._mark())\n",
        "new": "        run.add(sent_at, answer, mark, mark)\n",
        "test": "test_the_summary_splits_the_run_where_the_session_changed",
    },
    {
        # the run goes on past the number of pings asked for.
        "label": "ping: a run does not stop at its number",
        "file": "beantester/gui/toolbox/ping.py",
        "old": "        if self.running and run.done():\n",
        "new": "        if False:\n",
        "test": "test_ping_sends_the_size_typed_and_stops_by_itself_after_the_number_chosen",
    },
    {
        # the summary averages across the change.
        "label": "ping: the summary never says the parts",
        "file": "beantester/gui/toolbox/ping.py",
        "old": "    if len(run.parts) < 2:\n",
        "new": "    if True:\n",
        "test": "test_the_summary_splits_the_run_where_the_session_changed",
    },
    {
        # the size changed during a run: the report would say one size over another.
        "label": "ping: the size can change during a run",
        "file": "beantester/gui/toolbox/ping.py",
        "old": "        for widget in (self.entry, self.size_entry):\n",
        "new": "        for widget in (self.entry,):\n",
        "test": "test_ping_sends_the_size_typed_and_stops_by_itself_after_the_number_chosen",
    },
    {
        # a big ping's reply in a buffer of the old fixed size.
        "label": "icmp: the reply buffer does not grow with the size",
        "file": "beantester/icmp.py",
        "old": "    return REPLY_ROOM + size\n",
        "new": "    return REPLY_ROOM\n",
        "test": "test_a_ping_of_any_size_carries_ping_exes_pattern_and_compares_all_of_it",
    },
    {
        # a size over 32 sends 32 bytes.
        "label": "icmp: the pattern is not repeated",
        "file": "beantester/icmp.py",
        "old": "    return (PAYLOAD * (size // len(PAYLOAD) + 1))[:size]\n",
        "new": "    return PAYLOAD[:size]\n",
        "test": "test_a_ping_of_any_size_carries_ping_exes_pattern_and_compares_all_of_it",
    },
    {
        # the change line's dashes a smear beside a line twice as thick at 200%.
        "label": "chart: the Ping chart's dashes stay 4 and 3 px at any scale",
        "file": "beantester/gui/chart.py",
        "old": "    dash = tuple(scaled(px) for px in CHANGE_DASH)",
        "new": "    dash = CHANGE_DASH",
        "test": "test_the_ping_chart_draws_a_dashed_line_where_the_session_changed",
    },
    {
        # the moment the session changed not drawn.
        "label": "chart: the Ping chart draws no change line",
        "file": "beantester/gui/chart.py",
        "old": "    for i in changes:\n",
        "new": "    for i in ():\n",
        "test": "test_the_ping_chart_draws_a_dashed_line_where_the_session_changed",
    },
    {
        # the run tied to its panel: a language change would stop the ping.
        "label": "ping: a rebuild of the window stops the run",
        "file": "beantester/gui/toolbox/ping.py",
        "old": "    def teardown(self):\n        self.runner.watch(None)\n",
        "new": "    def teardown(self):\n        self.runner.watch(None)\n        self.runner.stop()\n",
        "test": "test_the_ping_goes_on_behind_another_page_and_across_a_rebuild",
    },
    {
        # a lost ping drawn as a 0 ms round trip.
        "label": "chart: a value of None is drawn as zero",
        "file": "beantester/gui/chart.py",
        "old": "        for i, v in enumerate(hist):\n            if v is None:\n",
        "new": "        for i, v in enumerate(hist):\n            v = 0 if v is None else v\n            if v is None:\n",
        "test": "test_a_value_of_none_breaks_the_line_instead_of_drawing_a_zero",
    },
    {
        # the session line said without asking the engine.
        "label": "ping: the session line is said without a session",
        "file": "beantester/gui/toolbox/ping.py",
        "old": '        if not self.app.running:\n            return "tools.ping.session.none"\n',
        "new": '        if not self.app.running:\n            return "tools.ping.session.impaired"\n',
        "test": "test_the_session_line_says_what_the_engine_did_to_these_pings",
    },
    {
        # the sentence of what a tool sends no longer shown above it.
        "label": "toolbox: the sending tool's sentence is not shown",
        "file": "beantester/gui/pages/toolbox.py",
        "old": "            if tool.sends:\n",
        "new": "            if False:\n",
        "test": "test_the_tab_says_above_the_tool_what_it_sends_and_only_there",
    },
    {
        # Ping offered for a row with no address on the other end.
        "label": "conns: Ping this address is offered on every row",
        "file": "beantester/gui/pages/conns.py",
        "old": '            set_menu_entry_available(self.menu, self.PING_INDEX,\n                                     ping_tool.offered(selected.get("remote_ip")))\n',
        "new": "            set_menu_entry_available(self.menu, self.PING_INDEX, True)\n",
        "test": "test_connection_menu_pings_the_far_end_of_any_row_with_one_address",
    },
    {
        # the log's sticky flag ignored: every captured ping read as impaired.
        "label": "connlog: scope_of ignores what the row recorded",
        "file": "beantester/connlog.py",
        "old": '            return None if row is None else bool(row.get("scoped"))\n',
        "new": "            return None if row is None else True\n",
        "test": "test_the_ping_tool_reads_what_the_session_did_to_its_pings_from_the_log",
    },
    {
        # Only exclusions ("!chromedriver") must still match everything else - the
        # rule matches() has always had, and the one the tester explains.
        "label": "matchers: explain forgets that no positive term means everything",
        "file": "beantester/matchers.py",
        "old": "        matched = (not self._positives or bool(selected)) and not excluded",
        "new": "        matched = bool(selected) and not excluded",
        "test": "test_explain_names_the_terms_that_decided",
    },
    {
        # The import extractor resolving nothing: the page's tkinter import alone
        # used to keep the canary green, so only the gui/ half can prove this.
        "label": "layering canary: the import extractor resolves nothing",
        "file": "tests/test_layering.py",
        "old": "    eager, lazy = _internal_imports(path)\n    upward = sorted(",
        "new": "    eager, lazy = set(), set()\n    upward = sorted(",
        "test": "test_nettools_never_reaches_up_into_the_window",
    },
    {
        # The raw-key pattern back to one dot: `tools.exprtest.tab` on screen went
        # unseen that way, with every translation check green.
        "label": "smoke: the raw-key pattern stops seeing nested keys",
        "file": "smoke_gui.py",
        "old": 'RAW_KEY = re.compile(r"^(%s)(\\.[a-z0-9_]+)+$"',
        "new": 'RAW_KEY = re.compile(r"^(%s)\\.[a-z0-9_]+$"',
        "test": "test_gui_smoke_script",
    },
    {
        # The shared "?" with its sheet's two keys swapped: the right window, the
        # wrong words, on every "?" at once.
        "label": "help button: the sheet opens with title and body swapped",
        "file": "beantester/gui/dialogs.py",
        "old": "command=lambda: show_help(root, T(title_key), sheet_text(body_key)))",
        "new": "command=lambda: show_help(root, sheet_text(body_key), T(title_key)))",
        "test": "test_every_question_mark_opens_its_own_sheet",
    },
    {
        # One caller handing over another place's sheet - the connection search
        # opening the expression cheat sheet it used to be copied from.
        "label": "help button: the connection search opens the expression sheet",
        "file": "beantester/gui/pages/conns.py",
        "old": '"dialogs.conn_search_help_title",\n                            '
               '"dialogs.conn_search_help",',
        "new": '"dialogs.match_help_title",\n                            '
               '"dialogs.match_help",',
        "test": "test_every_question_mark_opens_its_own_sheet",
    },
    {
        # The runner's own refusal gone: a typo'd filter falls through to an empty
        # run again, which crashed - or, with --changed, reported "nothing touched".
        "label": "mutate: a label filter that matches nothing is run anyway",
        "file": "tools/mutate.py",
        "old": "    if needle and not entries:\n",
        "new": "    if False:\n",
        "test": "test_a_label_filter_that_matches_nothing_is_a_usage_error",
    },
    {
        # Usage printed, exit 0 - and a run behind it: only counting the runs sees it.
        "label": "mutate: --help prints the usage and runs mutations anyway",
        "file": "tools/mutate.py",
        "old": "        print(__doc__[__doc__.index(\"Usage\"):].rstrip())\n        return 0\n",
        "new": "        print(__doc__[__doc__.index(\"Usage\"):].rstrip())\n        argv = [\"mutate:\"]\n",
        "test": "test_help_prints_the_usage_instead_of_running",
    },
    # -- the Tools tab: diagnostics (T-1) -------------------------------------- #
    {
        # The driver unloaded under the window's own session.
        "label": "diagnostics: the cleanup forgets a running session",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "return not self.blocker and not self._session_busy() and not self.job.busy()",
        "new": "return not self.blocker and not self.job.busy()",
        "test": "test_cleaning_up_waits_for_the_session_and_for_a_yes",
    },
    {
        # A session starting or stopping holds the handle while `running` says no.
        "label": "diagnostics: a start or stop in flight is not a session",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": 'return bool(self.app.running) or getattr(self.app, "_transition", None) is not None',
        "new": "return bool(self.app.running)",
        "test": "test_cleaning_up_waits_for_the_session_and_for_a_yes",
    },
    {
        # Unloaded before anyone read what it interrupts.
        "label": "diagnostics: the cleanup runs without a yes",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "        if not dialogs.ask_yes_no(self.app.root,",
        "new": "        if False and dialogs.ask_yes_no(self.app.root,",
        "test": "test_cleaning_up_waits_for_the_session_and_for_a_yes",
    },
    {
        # The window keeps its marker, so "another instance" can never be seen.
        "label": "driver: the window's cleanup keeps its own use marker",
        "file": "beantester/driver.py",
        "old": "someone_else = (_drop_use_marker() if release_own",
        "new": "someone_else = (_drop_use_marker() if False",
        "test": "test_a_window_lets_its_own_marker_go_before_asking_about_others",
    },
    {
        # The other half of the same promise: the tab asking the read-only way.
        "label": "diagnostics: the tab cleans up without letting its marker go",
        "file": "beantester/nettools/diagnostics.py",
        "old": "return tuple(driver.cleanup_driver(release_own=True, opens_seen=opens_seen))",
        "new": "return tuple(driver.cleanup_driver(opens_seen=opens_seen))",
        "test": "test_the_window_cleans_up_with_its_own_marker_let_go_first",
    },
    {
        # A START pressed during the cleanup opens its handle while the driver stops.
        "label": "driver: a window's cleanup runs outside the claim",
        "file": "beantester/driver.py",
        "old": "    with _CLAIM:\n        return _cleanup_claimed(release_own, opens_seen, on_exit, yield_to_others)",
        "new": "    if True:\n        return _cleanup_claimed(release_own, opens_seen, on_exit, yield_to_others)",
        "test": "test_a_window_cleanup_and_a_start_hold_one_claim",
    },
    {
        # ...and the other side: a start that does not wait for a cleanup running.
        "label": "driver: a start marks the driver without waiting for a cleanup",
        "file": "beantester/driver.py",
        "old": "    with _CLAIM:\n        _DRIVER_USED[0] = True",
        "new": "    if True:\n        _DRIVER_USED[0] = True",
        "test": "test_a_window_cleanup_and_a_start_hold_one_claim",
    },
    {
        "label": "driver: taking the use marker is two steps again",
        "file": "beantester/driver.py",
        "old": "    with _CLAIM:        # \"none yet\" and \"now ours\" must be one step",
        "new": "    if True:        # \"none yet\" and \"now ours\" must be one step",
        "test": "test_each_marker_step_is_one_step",
    },
    {
        # Two threads read the same handle and both close it.
        "label": "driver: dropping the use marker is two steps again",
        "file": "beantester/driver.py",
        "old": "    with _CLAIM:\n        marker, _USE_MARKER[0] = _USE_MARKER[0], None",
        "new": "    if True:\n        marker, _USE_MARKER[0] = _USE_MARKER[0], None",
        "test": "test_each_marker_step_is_one_step",
    },
    {
        # The START won the claim first; the cleanup stops the driver under it.
        "label": "driver: a cleanup asked for before a start unloads it anyway",
        "file": "beantester/driver.py",
        "old": "    if opens_seen is not None and _OPENS[0] != opens_seen:",
        "new": "    if False:",
        "test": "test_a_cleanup_asked_for_before_a_start_stands_down_for_it",
    },
    {
        # Read by the worker, the count already includes the START it must catch.
        "label": "diagnostics: the open count is read by the worker, not at the yes",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "        self._run(CLEAN, lambda: diagnostics.clean_up(seen))",
        "new": "        self._run(CLEAN, lambda: diagnostics.clean_up(diagnostics.opens_so_far()))",
        "test": "test_the_cleanup_is_held_to_what_was_open_at_the_yes",
    },
    {
        # One test's starts reach the next test's count (conftest's teardown).
        "label": "tests: the open count survives into the next test",
        "file": "tests/fakes.py",
        "old": "    driver._OPENS[0] = 0",
        "new": "    driver._OPENS[0] += 0",
        "test": "test_no_test_hands_its_driver_state_to_the_next",
    },
    {
        # ...and its flag, so the next test's exit path unloads a driver it never used.
        "label": "tests: the driver-used flag survives into the next test",
        "file": "tests/fakes.py",
        "old": "    driver._DRIVER_USED[0] = False",
        "new": "    driver._DRIVER_USED[0] = driver._DRIVER_USED[0]",
        "test": "test_no_test_hands_its_driver_state_to_the_next",
    },
    {
        # A report whose crash-log block failed still starts with "crash log: ".
        "label": "diagnostics: the crash-log block of the report cannot be read",
        "file": "beantester/nettools/diagnostics.py",
        "old": "    counts = crashlog.summary()",
        "new": "    counts = crashlog.summary_that_is_not_there()",
        "test": "test_the_report_is_the_version_line_and_the_doctor_output",
    },
    {
        # doctor() grows or renames a check and the window shows it unnamed.
        "label": "diagnostics: a check doctor gives has no name in the language files",
        "file": "beantester/driver.py",
        "old": 'checks.append(("driver queue", "ok",',
        "new": 'checks.append(("driver queues", "ok",',
        "test": "test_every_check_doctor_can_give_has_a_name_in_every_language",
    },
    {
        # External review P2-22: every line began "stopped", whatever STOP did.
        "label": "driver: the result of the STOP is thrown away",
        "file": "beantester/driver.py",
        "old": "            stop = _stop_service(api, handle)\n",
        "new": "            _stop_service(api, handle)\n            stop = \"stopped\"\n",
        "test": "test_a_stop_that_did_not_happen_is_not_reported_as_stopped",
    },
    {
        "label": "driver: a driver still unloading reads as stopped",
        "file": "beantester/driver.py",
        "old": '        return "stop pending, it unloads when the last program using it closes"\n',
        "new": '        return "stopped"\n',
        "test": "test_a_stop_that_did_not_happen_is_not_reported_as_stopped",
    },
    {
        # External review P2-23: every exit stopped every WinDivert service by name.
        "label": "driver: the exit path stops another program's WinDivert service",
        "file": "beantester/driver.py",
        "old": "        drivers = {n: s for n, s in drivers.items() if n == OWN_SERVICE}\n",
        "new": "        pass\n",
        "test": "test_the_exit_path_leaves_another_programs_windivert_service_alone",
    },
    {
        "label": "driver: the exit path warns about a new instance and stops its driver",
        "file": "beantester/driver.py",
        "old": "    if someone_else and (on_exit or yield_to_others):\n        return [_STAND_DOWN]\n",
        "new": "",
        "test": "test_the_exit_path_stands_down_for_an_instance_that_started_meanwhile",
    },
    {
        "label": "driver: the exit path runs the cleanup somebody asks for",
        "file": "beantester/driver.py",
        "old": "        lines = cleanup_driver(on_exit=True)\n",
        "new": "        lines = cleanup_driver()\n",
        "test": "test_the_last_instance_out_still_unloads_the_driver",
    },
    {
        # Review of #238: the session-local marker name was never asked about.
        "label": "driver: only the global marker name is asked about",
        "file": "beantester/driver.py",
        "old": ("    for name in _USE_MARKER_NAMES:\n"
                "        other = api.OpenMutexW(_SYNCHRONIZE, False, name)\n"),
        "new": ("    for name in _USE_MARKER_NAMES[:1]:\n"
                "        other = api.OpenMutexW(_SYNCHRONIZE, False, name)\n"),
        "test": "test_an_instance_on_the_session_local_marker_is_seen_too",
    },
    {
        # Review of #238: "NOT stopped" left the person with nothing to do.
        "label": "driver: a driver that could not be stopped comes with no next step",
        "file": "beantester/driver.py",
        "old": "        lines.append(_UNLOADED_AT_RESTART)\n",
        "new": "        pass\n",
        "test": "test_a_driver_that_could_not_be_stopped_comes_with_what_to_do",
    },
    {
        "label": "diagnostics: one broken report section takes the report down",
        "file": "beantester/nettools/diagnostics.py",
        "old": '        except Exception as exc:\n            crashlog.note(exc, "nettools.diagnostics")',
        "new": '        except ZeroDivisionError as exc:\n            crashlog.note(exc, "nettools.diagnostics")',
        "test": "test_a_section_that_fails_costs_its_own_block_and_nothing_else",
    },
    {
        # The template asks for --doctor's output; the copy drifts from it.
        "label": "diagnostics: the report stops being the --doctor output",
        "file": "beantester/nettools/diagnostics.py",
        "old": "return driver.format_doctor(diagnosis.checks, diagnosis.data_dir)",
        "new": "return driver.format_doctor(diagnosis.checks[:1], diagnosis.data_dir)",
        "test": "test_the_report_is_the_version_line_and_the_doctor_output",
    },
    {
        # A tool whose work raises: the status line would say "working" for ever.
        "label": "toolbox: a failed run never reaches the status line",
        "file": "beantester/gui/toolbox/base.py",
        "old": "    except BaseException as exc:",
        "new": "    except ZeroDivisionError as exc:",
        "test": "test_a_check_that_fails_says_why_and_keeps_the_rows_it_had",
    },
    {
        # The worker kept on the panel: a language change loses the running answer.
        "label": "toolbox: a rebuild starts a new worker and loses the running answer",
        "file": "beantester/gui/toolbox/base.py",
        "old": "    if tool_id not in jobs:",
        "new": "    if True:",
        "test": "test_a_rebuild_mid_check_hands_the_answer_to_the_new_panel",
    },
    {
        # `pending()` looks while a timer is armed: the forgotten one keeps a chain.
        "label": "toolbox: looking now leaves the armed timer behind",
        "file": "beantester/gui/toolbox/base.py",
        "old": "        self.cancel()\n        outcome = self._job.collect()",
        "new": "        self._timer = None\n        outcome = self._job.collect()",
        "test": "test_looking_now_puts_the_armed_timer_away_first",
    },
    {
        # Refilling the old container: its resize handlers pile up per check.
        "label": "diagnostics: re-checking keeps the old rows container alive",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "        if self.rows is not None:\n            self.rows.destroy()",
        "new": "        if self.rows is not None:\n            self.rows.pack_forget()",
        "test": "test_diagnostics_shows_every_check_with_its_verdict_and_checks_once_by_itself",
    },
    {
        "label": "diagnostics: the first view does not check by itself",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": ("        if CHECK not in self.job.last and not self.job.busy():\n"
                "            self.check()"),
        "new": "        if False:\n            self.check()",
        "test": "test_diagnostics_shows_every_check_with_its_verdict_and_checks_once_by_itself",
    },
    {
        # The tool the window reopens on is built with it: a check there runs at
        # every start of the program (B-21).
        "label": "diagnostics: the check runs when the window opens",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "        self.poller = Poller(self.frame, self.job, self._on_outcome)",
        "new": ("        self.poller = Poller(self.frame, self.job, self._on_outcome)\n"
                "        self._check_if_never()"),
        "test": "test_diagnostics_checks_when_first_looked_at_and_not_at_start_up",
    },
    {
        # A check that failed is asked again on every tick, forever.
        "label": "diagnostics: a failed first check is retried on every tick",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "        if CHECK not in self.job.last and not self.job.busy():",
        "new": "        if not self.job.value and not self.job.busy():",
        "test": "test_a_first_check_that_fails_says_so_and_is_not_retried_by_itself",
    },
    {
        # Real Tk runs the constructor's own tab change once the window is built,
        # with another page in front: the tool on that tab goes to work at start-up.
        "label": "toolbox: a tab change off screen puts the tool to work",
        "file": "beantester/gui/pages/toolbox.py",
        "old": "        if self.app.current_page() is self:\n            self.refresh()",
        "new": "        if True:\n            self.refresh()",
        "test": "test_the_socket_table_reads_when_first_looked_at_and_not_at_start_up",
    },
    {
        # The shared copy, moved out of the Statistics page: a cheerful lie again.
        "label": "clipboard: a copy is confirmed without reading it back",
        "file": "beantester/gui/clipboard.py",
        "old": "        if app.root.clipboard_get() == text:",
        "new": "        if True:",
        "test": "test_a_copy_is_confirmed_only_when_the_clipboard_really_has_it",
    },
    {
        # P3-31: "Copy" with no row selected emptied another program's clipboard.
        "label": "clipboard: an empty copy empties the clipboard",
        "file": "beantester/gui/clipboard.py",
        "old": "    if not text:\n        return False\n    try:\n",
        "new": "    try:\n",
        "test": "test_copy_with_nothing_to_copy_leaves_the_clipboard_alone",
    },
    {
        # P3-33: the event log's action bar packed after the table, Copy cut in half.
        "label": "event log: the action bar takes the height the table left",
        "file": "beantester/gui/panels/event_log.py",
        "old": '        actions.pack(side="bottom", fill="x", pady=(scaled(8), 0))\n',
        "new": '        actions.pack(fill="x", pady=(scaled(8), 0))\n',
        "test": "test_a_panel_window_reserves_its_footer_before_its_content",
    },
    {
        # NOWE-6-2: the same on the Connections page, the totals line unmapped.
        "label": "connections: the totals line takes the height the table left",
        "file": "beantester/gui/pages/conns.py",
        "old": '        self.totals.pack(side="bottom", fill="x", padx=space("page"), pady=(0, space("row")))\n',
        "new": '        self.totals.pack(fill="x", padx=space("page"), pady=(0, space("row")))\n',
        "test": "test_the_connections_totals_are_reserved_before_the_table",
    },
    {
        # P3-25: Freeze stopped new rebuilds, not the one already on its way.
        "label": "connections: a rebuild on its way lands in the frozen table",
        "file": "beantester/gui/pages/conns.py",
        "old": '        if result is not None and ("frozen" in result or not self.pause_var.get()):\n',
        "new": "        if result is not None:\n",
        "test": "test_freeze_holds_back_a_rebuild_already_on_its_way",
    },
    {
        # NOWE-6-3: under Freeze a header click turned the arrow and moved nothing.
        "label": "connections: a header click under Freeze only turns the arrow",
        "file": "beantester/gui/pages/conns.py",
        "old": "        if self.pause_var.get():\n            self._resort_frozen()\n",
        "new": "        if False:\n            self._resort_frozen()\n",
        "test": "test_a_header_click_under_freeze_sorts_the_frozen_rows",
    },
    {
        # P3-27: "Perfect network" over the deleted profile's values, applied by START.
        "label": "app: a deleted profile's values sit under the fallback's name",
        "file": "beantester/gui/profile_actions.py",
        "old": '    set_key(app, DEFAULT_PROFILE, current="")\n',
        "new": "    set_key(app, DEFAULT_PROFILE)\n",
        "test": "test_deleting_the_loaded_profile_names_no_profile_over_its_values",
    },
    {
        # UX audit 2026-11-13 (UX-GUI-005): one Enter replaced a profile for good.
        "label": "profiles: saving under an existing name replaces it without asking",
        "file": "beantester/gui/profile_actions.py",
        "old": "    if name in app.profiles and not dialogs.ask_yes_no(\n",
        "new": "    if False and name in app.profiles and not dialogs.ask_yes_no(\n",
        "test": "test_saving_under_an_existing_name_asks_before_replacing_it",
    },
    {
        # UX audit 2026-11-13 (UX-GUI-006): "Delete" deleted on the first click.
        "label": "profiles: Delete removes the profile without asking",
        "file": "beantester/gui/profile_actions.py",
        "old": "    if not dialogs.ask_yes_no(app.root, T(\"dialogs.delete_profile_title\"),\n",
        "new": "    if False and not dialogs.ask_yes_no(app.root, T(\"dialogs.delete_profile_title\"),\n",
        "test": "test_deleting_a_profile_asks_first_and_no_keeps_it",
    },
    {
        # UX audit 2026-11-13 (UX-GUI-003): "Running" over a machine-wide impairment.
        "label": "banners: a session that reaches every connection shows no banner",
        "file": "beantester/gui/banners.py",
        "old": "    if not running or settings is None or not unbounded_impairment(settings):\n",
        "new": "    if True:\n",
        "test": "test_a_session_that_reaches_every_connection_says_so_above_every_page",
    },
    {
        # P3-35: NFKD leaves the l-stroke whole; nine Polish labels unreachable.
        "label": "form search: the l-stroke is left as it is",
        "file": "beantester/gui/form_search.py",
        "old": '    decomposed = unicodedata.normalize("NFKD", str(text or "").translate(_NO_MARK))\n',
        "new": '    decomposed = unicodedata.normalize("NFKD", str(text or ""))\n',
        "test": "test_an_accented_label_is_reachable_without_its_accents",
    },
    {
        # P3-36: the newest view was the latest by the wall clock.
        "label": "sockets: the newest view is the latest by the wall clock",
        "file": "beantester/nettools/sockets.py",
        "old": "                next(_MADE), show, total)\n",
        "new": "                time.time(), show, total)\n",
        "test": "test_a_clock_set_back_does_not_bring_an_older_view_back",
    },
    {
        # P3-34: Type sorted by its code, Description by its language key.
        "label": "views: events sort by what is stored, not what is shown",
        "file": "beantester/views.py",
        "old": "    shown = _SHOWN.get(sort_col, str)\n",
        "new": "    shown = str\n",
        "test": "test_events_sort_by_what_their_columns_show",
    },
    {
        # NOWE-6-1: the search matched the type code, not the label on screen.
        "label": "event log: the search matches the type code again",
        "file": "beantester/gui/panels/event_log.py",
        "old": '        return " ".join(event_cells(event)[1:]).lower()\n',
        "new": '        return f"{event[1]} {event[2]} {T(event[3])}".lower()\n',
        "test": "test_the_event_log_search_finds_the_type_it_shows",
    },
    {
        # A tab filled by a worker measured empty, every label outside the check.
        "label": "render check: a surface is measured before its worker answered",
        "file": "tools/ci_gui_render.py",
        "old": "    while pending():",
        "new": "    while False:",
        "test": "test_the_render_check_walks_every_page_and_every_sub_tab",
    },
    {
        # The promise read off the tab's own files only, blind to driver.py.
        "label": "toolbox promise: the modules the tab reaches into go unread",
        "file": "tests/test_no_telemetry.py",
        "old": "        names |= eager | lazy\n",
        "new": "        names |= set()\n",
        "test": "test_the_tools_tab_promise_holds_for_everything_its_code_can_send",
    },
    {
        # The staged mid-tick stop detaches a watcher nobody stops: its thread parks
        # for the rest of the process and reddens later thread counts elsewhere.
        "label": "tests: the mid-tick stop test leaves its watcher thread running",
        "file": "tests/test_socketwatch_wiring.py",
        "old": "        if ports.detached is not None:\n            ports.detached.stop()",
        "new": "        if False:\n            ports.detached.stop()",
        "test": "test_a_stop_landing_mid_tick_does_not_fault_the_watchdog",
    },
    {
        # An __init__ read as a module of its parent: its own edges lost or misfiled.
        "label": "layering: a package's __init__ resolves its imports one level too high",
        "file": "tests/source_imports.py",
        "old": "    if not is_package:\n        parts = parts[:-1]\n",
        "new": "    parts = parts[:-1]\n",
        "test": "test_a_package_init_resolves_its_relative_imports_inside_itself",
    },
    {
        # NOWE-4-5: the name read back through the ANSI code page and its 260-byte
        # field, which is what the old entry points did.
        "label": "portmap: the process snapshot names through the ANSI code page",
        "file": "beantester/portmap.py",
        "old": "                    entry.szExeFile, int(entry.th32ParentProcessID), None)\n",
        "new": "                    entry.szExeFile.encode(\"mbcs\", \"replace\")[:259].decode(\"mbcs\", \"replace\"), int(entry.th32ParentProcessID), None)\n",
        "test": "test_the_snapshot_names_a_process_whose_name_is_not_ansi",
    },
    {
        # The walk the capture-side port map and the Tools tab share: a table that
        # outgrew the first buffer is dropped instead of asked again.
        "label": "portmap: the socket table stops growing its buffer",
        "file": "beantester/portmap.py",
        "old": "            if rc != _ERROR_INSUFFICIENT_BUFFER:\n                return None",
        "new": "            if True:\n                return None",
        "test": "test_the_walk_grows_its_buffer_and_remembers_the_size",
    },
    {
        # The capture side's map starts installing TIME_WAIT rows as PID 0's ports.
        "label": "portmap: the port map keeps the socket no process owns",
        "file": "beantester/portmap.py",
        "old": "            if port and pid:\n                # LAST ROW WINS",
        "new": "            if port:\n                # LAST ROW WINS",
        "test": "test_the_socket_table_keeps_every_row_the_port_map_drops",
    },
    {
        # A listener shows the 1.2.3.4:99 its row happens to hold.
        "label": "portmap: a listener shows the remote half it does not have",
        "file": "beantester/portmap.py",
        "old": "                     \"\" if idle else _ipv4(row.dwRemoteAddr),",
        "new": "                     _ipv4(row.dwRemoteAddr),",
        "test": "test_the_socket_table_keeps_every_row_the_port_map_drops",
    },
    {
        # Learn's "network byte order", which the measurement contradicts.
        "label": "portmap: the IPv6 scope is byte-swapped the way the docs say",
        "file": "beantester/portmap.py",
        "old": "    return f\"{text}%{int(scope)}\" if scope else text",
        "new": ("    return (f\"{text}%{int.from_bytes(int(scope).to_bytes(4, 'little'), 'big')}\"\n"
                "            if scope else text)"),
        "test": "test_the_socket_table_keeps_every_row_the_port_map_drops",
    },
    {
        # The two paths stop speaking the same words: state:syn_received misses psutil's.
        "label": "portmap: psutil's state names are shown as psutil spells them",
        "file": "beantester/portmap.py",
        "old": "    state = _PSUTIL_STATES.get(conn.status, conn.status) if proto == \"TCP\" else \"\"",
        "new": "    state = conn.status if proto == \"TCP\" else \"\"",
        "test": "test_psutil_rows_speak_the_same_words_as_the_native_ones",
    },
    {
        # One refusing table throws away the three that answered.
        "label": "portmap: one broken table sends the whole socket table to psutil",
        "file": "beantester/portmap.py",
        "old": "        if len(failed) < len(_ROW_CONVERTERS):",
        "new": "        if not failed:",
        "test": "test_an_empty_table_is_an_answer_and_an_error_code_is_not",
    },
    {
        # "Nobody may read it" becomes an empty table: a claim about the machine.
        "label": "portmap: a refused socket table reads as an empty one",
        "file": "beantester/portmap.py",
        "old": "        raise SocketTableUnavailable(\n            \"denied\",",
        "new": "        return []\n        raise SocketTableUnavailable(\n            \"denied\",",
        "test": "test_a_table_nobody_may_read_is_said_to_be_one",
    },
    {
        # The panel checks each answer against the box; without it a search typed
        # during a read is never run.
        "label": "sockets: a search typed during a read is never answered",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": ("        if latest is not None and not self._answers_the_inputs(latest):\n"
                "            self._asked_again()"),
        "new": "        if False:\n            self._asked_again()",
        "test": "test_a_search_typed_during_a_read_is_answered_on_that_read",
    },
    {
        # The first tool is built with the window: a read there runs at every start.
        "label": "sockets: the table is read when the window opens",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        self.poller = Poller(self.frame, self.job, self._on_outcome)",
        "new": ("        self.poller = Poller(self.frame, self.job, self._on_outcome)\n"
                "        self._read_if_never()"),
        "test": "test_the_socket_table_reads_when_first_looked_at_and_not_at_start_up",
    },
    {
        # A read that failed is asked again on every tick, forever.
        "label": "sockets: a failed first read is retried on every tick",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        if READ not in self.job.last and not self.job.busy():",
        "new": "        if not self.job.value and not self.job.busy():",
        "test": "test_a_first_read_that_fails_is_not_an_empty_machine_and_is_not_retried_by_itself",
    },
    {
        # The PID shows under "process" and the name under "PID".
        "label": "sockets: a cell sits under another column's header",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "    return (proc_text(s), \"\" if s.pid is None else s.pid, s.proto,",
        "new": "    return (\"\" if s.pid is None else s.pid, proc_text(s), s.proto,",
        "test": "test_the_socket_table_reads_when_first_looked_at_and_not_at_start_up",
    },
    {
        # fe80::5%12 goes into dst_ip / block_ip: an interface, not an address.
        "label": "sockets: the IPv6 zone goes into the Control field",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "    return s.remote_ip.split(\"%\")[0]",
        "new": "    return s.remote_ip",
        "test": "test_the_row_menu_offers_what_the_row_can_do_and_fills_the_control_fields",
    },
    {
        # "Target this process" offered on a TIME_WAIT row, "Block" on a listener.
        "label": "sockets: the row menu offers what the row cannot do",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "set_menu_entry_available(self.menu, index, allowed)",
        "new": "set_menu_entry_available(self.menu, index, True)",
        "test": "test_the_row_menu_offers_what_the_row_can_do_and_fills_the_control_fields",
    },
    {
        # A free port has no program: "Target this process" offered for nobody.
        "label": "portcheck: the row menu offers a process for a free port",
        "file": "beantester/gui/toolbox/portcheck.py",
        "old": "set_menu_entry_available(self.menu, index, named)",
        "new": "set_menu_entry_available(self.menu, index, True)",
        "test": "test_the_port_check_row_menu_acts_on_the_program_that_holds_the_port",
    },
    {
        "label": "conns: the row menu offers to target a process it could not name",
        "file": "beantester/gui/pages/conns.py",
        "old": "self.TARGET_INDEX, bool(name and name != \"?\"))",
        "new": "self.TARGET_INDEX, True)",
        "test": "test_connection_menu_needs_a_row_to_act_on",
    },
    {
        # Back to Tk's own disabled state: blurred on Windows, and invisible to
        # the fake tkinter, which records options and never draws them.
        "label": "theme: an unavailable menu entry goes back to Tk's disabled state",
        "file": "beantester/gui/theme.py",
        "old": "menu.entryconfigure(index, **(MENU_ENTRY_LIVE if available else MENU_ENTRY_INERT))",
        "new": "menu.entryconfigure(index, state=\"normal\" if available else \"disabled\")",
        "test": "test_an_entry_a_row_cannot_use_is_coloured_inert_not_disabled",
    },
    {
        # The fourth table copies the pattern it finds: a call site greys out on its own.
        "label": "sockets: a row menu greys an entry out with Tk's state again",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "set_menu_entry_available(self.menu, index, allowed)",
        "new": "self.menu.entryconfigure(index, state=\"normal\" if allowed else \"disabled\")",
        "test": "test_no_menu_entry_is_greyed_out_with_tk_disabled_state",
    },
    {
        # Two identical sockets, one key: a click on one selects the other.
        "label": "sockets: two identical sockets share one key",
        "file": "beantester/nettools/sockets.py",
        "old": "        key = f\"{base}|{repeat}\"\n",
        "new": "        key = f\"{base}\"\n",
        "test": "test_two_identical_sockets_are_two_rows_with_two_keys",
    },
    {
        # A TIME_WAIT row is named "[System Process]", the snapshot's PID 0. Aimed
        # at _names since PR #324's CI: the same test in _sockets as well left that
        # copy dead, and its mutation SURVIVED.
        "label": "sockets: a socket no process owns is named after PID 0",
        "file": "beantester/nettools/sockets.py",
        "old": "    pids = {row.pid for row in rows if row.pid}\n",
        "new": "    pids = {row.pid for row in rows if row.pid is not None}\n",
        "test": "test_a_read_names_each_row_after_the_table_and_keeps_what_failed",
    },
    {
        # 127.0.0.1 before 93.184.216.34, and IPv6 among IPv4.
        "label": "sockets: addresses sort as text",
        "file": "beantester/nettools/sockets.py",
        "old": "        key = cache[text] = (address.version, int(address))",
        "new": "        key = cache[text] = (0, text)",
        "test": "test_a_column_sorts_by_value_with_empty_cells_last_both_ways",
    },
    {
        # An empty cell is sorted as the smallest value instead of no value.
        "label": "sockets: empty cells sort first",
        "file": "beantester/nettools/sockets.py",
        "old": "    return [s for _k, s in present] + [s for k, s in keyed if k is None]",
        "new": "    return [s for k, s in keyed if k is None] + [s for _k, s in present]",
        "test": "test_a_column_sorts_by_value_with_empty_cells_last_both_ways",
    },
    {
        # A search after a failed Refresh shows the old rows as if they were fresh.
        "label": "sockets: a search after a failed read drops the rows' age",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "self._notes(snapshot, stale=self._read_failed())",
        "new": "self._notes(snapshot, stale=False)",
        "test": "test_a_read_that_fails_says_why_and_keeps_the_rows_it_had",
    },
    {
        # The reason is lost on the way: portmap's exception reaches the window as is.
        "label": "sockets: a refused table reaches the window without its reason",
        "file": "beantester/nettools/sockets.py",
        "old": "        raise Unreadable(UNREADABLE_KEYS.get(exc.reason, \"\"), str(exc)) from exc",
        "new": "        raise",
        "test": "test_a_table_nobody_may_read_becomes_a_reason_the_window_can_say",
    },
    {
        # The reason stays, the way out goes: "install it" with no command to type.
        "label": "sockets: a missing psutil no longer says how to get it",
        "file": "lang/en.json",
        "old": "Install it with pip install psutil, then start the program again.",
        "new": "Install it, then start the program again.",
        "test": "test_a_missing_psutil_says_how_to_get_it_in_every_language",
    },
    {
        # A failure the tool can name is shown as an English exception anyway.
        "label": "toolbox: a known failure is shown as program text",
        "file": "beantester/gui/toolbox/base.py",
        "old": ("            error = (T(outcome.error_key, **dict(outcome.error_args)) if outcome.error_key\n"
                "                     else outcome.error)"),
        "new": "            error = outcome.error",
        "test": "test_a_socket_table_the_system_refuses_is_said_in_the_windows_language",
    },
    {
        # The middle button opens the row menu on Windows and X11 again.
        "label": "tables: the row menu opens on a middle click",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        self.tree.bind(\"<<ContextMenu>>\", self.row_menu_at_pointer)",
        "new": ("        self.tree.bind(\"<<ContextMenu>>\", self.row_menu_at_pointer)\n"
                "        self.tree.bind(\"<Button-2>\", self.row_menu_at_pointer)"),
        "test": "test_the_table_is_reachable_and_readable_without_a_mouse",
    },
    {
        # The right click binds nothing: the handler exists, the table never calls it.
        "label": "tables: the right click opens no menu",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        self.tree.bind(\"<<ContextMenu>>\", self.row_menu_at_pointer)",
        "new": "        self.tree.bind(\"<<ContextMenu>>\", lambda _event: \"break\")",
        "test": "test_the_table_is_reachable_and_readable_without_a_mouse",
    },
    {
        # External review P1-4: the window holds a partial row and a buffer below
        # the rows on screen, so a bottom measured in slots hid the last rows.
        "label": "tables: the bottom is measured in slots again",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        return max(0, len(self.items) - self._fits)",
        "new": "        return max(0, len(self.items) - self.window())",
        "test": "test_scrolling_moves_the_window_and_stays_in_range",
    },
    {
        "label": "tables: the scrollbar thumb is measured in slots again",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        last = min(1.0, (self.offset + self._fits) / total)",
        "new": "        last = min(1.0, (self.offset + self.window()) / total)",
        "test": "test_scrolling_moves_the_window_and_stays_in_range",
    },
    {
        # The thumb dragged to the end asks for 1 - fits/total, a float a hair
        # under the last offset: truncating it stops one row short.
        "label": "tables: dragging the thumb to the end stops a row short",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "            self.set_offset(round(float(value) * total))",
        "new": "            self.set_offset(int(float(value) * total))",
        "test": "test_scrolling_moves_the_window_and_stays_in_range",
    },
    {
        # P2-18: Tk answers every selection the table writes with a QUEUED
        # <<TreeviewSelect>>, and rebuilding from it kept only the rows on screen.
        "label": "tables: the echo of our own selection wipes it again",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        if chosen == self._written:",
        "new": "        if False:",
        "test": "test_selection_is_by_model_key_and_survives_sorting",
    },
    {
        # Without "break" ttk's class binding runs after ours and `see`s a slot,
        # which scrolls the widget's own view under the window.
        "label": "tables: a key lets ttk's own handler run after it",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "            self._choose(max(0, min(count - 1, target)), extend=extend)\n"
               "        return \"break\"",
        "new": "            self._choose(max(0, min(count - 1, target)), extend=extend)\n"
               "        return None",
        "test": "test_the_keyboard_moves_a_cursor_through_the_model",
    },
    {
        "label": "tables: PageDown skips the rows past the ones in full",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "                                 \"page_down\": self._fits}[step]",
        "new": "                                 \"page_down\": self.window()}[step]",
        "test": "test_the_keyboard_moves_a_cursor_through_the_model",
    },
    {
        "label": "tables: Shift ranges forget their anchor",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        anchor = self._position_of(self._anchor) if self._multi and extend else None",
        "new": "        anchor = None",
        "test": "test_shift_selects_a_range_across_pages_and_scrolling_keeps_it",
    },
    {
        "label": "tables: a chosen row is left where it is, half cut off",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        self._cursor = key\n        self._reveal(position)",
        "new": "        self._cursor = key",
        "test": "test_a_click_chooses_by_model_row_and_brings_the_half_row_into_view",
    },
    {
        "label": "tables: a click lets ttk's own press run after it",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "            self._selection_moved(before)\n        return \"break\"\n\n"
               "    def _on_extend_press",
        "new": "            self._selection_moved(before)\n        return None\n\n"
               "    def _on_extend_press",
        "test": "test_a_click_chooses_by_model_row_and_brings_the_half_row_into_view",
    },
    {
        # The count starts from the height as if nothing sat under the rows; the
        # border is found by asking Tk. Without the step back it is a row too many.
        "label": "tables: the border under the rows is counted as a row",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": ("    while rows > 1 and region_at(x, top + rows * row_height - 1) not in (\"cell\", \"tree\"):\n"
                "        rows -= 1\n"),
        "new": "",
        "test": "test_the_rows_in_full_are_asked_of_tks_own_layout",
    },
    {
        # Scrolled sideways, the first row's box starts left of the widget: asked
        # at its left edge, Tk finds no row anywhere and the count collapses to one.
        "label": "tables: the rows are asked about left of the widget",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "    x = (max(left, 0) + min(left + span, int(width))) // 2",
        "new": "    x = left + 1",
        "test": "test_the_rows_in_full_are_asked_of_tks_own_layout",
    },
    {
        # Columns narrower than the widget leave blank space right of them, and
        # the middle of the widget is then no row at all.
        "label": "tables: the rows are asked about right of the columns",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "    x = (max(left, 0) + min(left + span, int(width))) // 2",
        "new": "    x = int(width) // 2",
        "test": "test_the_rows_in_full_are_asked_of_tks_own_layout",
    },
    {
        # Tk 8.6.14 lays a treeview out when idle: without yview first, bbox and
        # identify inside <Configure> read the layout of the size before.
        "label": "tables: a resize is measured on the layout before it",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "            self.tree.yview()\n",
        "new": "",
        "test": "test_a_resize_is_measured_on_the_new_layout_not_the_old_one",
    },
    {
        # A set rebuilt from the selection on every repaint: a scroll paid for
        # every selected row (200 000 selected: 0.07 -> 9.9 ms per row scrolled).
        "label": "tables: every repaint copies the whole selection",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        selected = self._selected\n",
        "new": "        selected = set(self._selected)\n",
        "test": "test_a_huge_selection_does_not_make_every_scroll_pay_for_it",
    },
    {
        # An emptied selection kept its anchor, and Shift ranged from a row that
        # had been cleared away.
        "label": "tables: select_keys([]) keeps the old anchor",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        self._cursor = self._anchor = next(iter(self._selected), None)",
        "new": ("        if self._selected:\n"
                "            self._cursor = self._anchor = next(iter(self._selected))"),
        "test": "test_a_cleared_selection_leaves_no_anchor_behind",
    },
    {
        "label": "tables: a click on a blank slot keeps the old anchor",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "            self._selected = {}\n            self._cursor = self._anchor = None\n",
        "new": "            self._selected = {}\n",
        "test": "test_a_cleared_selection_leaves_no_anchor_behind",
    },
    {
        # The pixel half of the table tests lives in the render check under Xvfb;
        # dropping its pass from main would leave every fake-Tk test green.
        "label": "render: CI stops measuring the table viewport",
        "file": "tools/ci_gui_render.py",
        "old": "    rc = subprocess.run(\n"
               "        [sys.executable, os.path.abspath(__file__), \"--tables\"]).returncode\n"
               "    ok = (rc == 0) and ok\n",
        "new": "",
        "test": "test_the_render_check_measures_the_table_viewport_on_real_tk",
    },
    {
        # proc: on another table stops reading the PID: `proc:1234` finds nothing.
        "label": "search: another table's proc: judges the name alone",
        "file": "beantester/views.py",
        "old": "            tests.append(lambda c, m, x=matcher, g=getter: x.matches(*g(c, m)))",
        "new": "            tests.append(lambda c, m, x=matcher, g=getter: x.matches(None, g(c, m)[1]))",
        "test": "test_the_search_is_the_connection_tables_language_on_these_columns",
    },
    {
        # A dual-stack server on [::]: every bind succeeds beside it (measured), so a
        # verdict that asks the bind first calls a held port free.
        "label": "portcheck: a holder only a table can see counts for nothing",
        "file": "beantester/nettools/portcheck.py",
        "old": "    if owners:\n        return IN_USE",
        "new": "    if owners and code:\n        return IN_USE",
        "test": "test_a_holder_no_bind_can_see_still_holds_the_port",
    },
    {
        "label": "portcheck: TIME_WAIT is counted as a holder",
        "file": "beantester/nettools/portcheck.py",
        "old": "        if s.state == \"TIME_WAIT\":",
        "new": "        if False:",
        "test": "test_time_wait_holds_nothing_and_a_refusal_beside_it_is_closing",
    },
    {
        # Off Windows, EACCES is a port the account may not use, not a reservation.
        "label": "portcheck: access denied reads as a reservation everywhere",
        "file": "beantester/nettools/portcheck.py",
        "old": "        return RESERVED if WINDOWS else DENIED",
        "new": "        return RESERVED",
        "test": "test_access_denied_is_a_reservation_on_windows_only",
    },
    {
        # bind(0) is "any free port" - checking it answers a question nobody asked.
        "label": "portcheck: port 0 is checked like a port",
        "file": "beantester/nettools/portcheck.py",
        "old": "    wanted = tuple(port for port in range(1, 65536) if matcher.matches(port))",
        "new": "    wanted = tuple(port for port in range(0, 65536) if matcher.matches(port))",
        "test": "test_the_ports_an_expression_names",
    },
    {
        # The wildcard address: still silent without a listen, but it is not what
        # the Tools tab's quiet exception says the probe does.
        "label": "portcheck: the probe binds every address instead of loopback",
        "file": "beantester/nettools/portcheck.py",
        "old": "_LOOPBACK = {4: (socket.AF_INET, \"127.0.0.1\"), 6: (socket.AF_INET6, \"::1\")}",
        "new": "_LOOPBACK = {4: (socket.AF_INET, \"0.0.0.0\"), 6: (socket.AF_INET6, \"::\")}",
        "test": "test_a_port_check_only_creates_and_binds_sockets_on_loopback",
    },
    {
        "label": "portcheck: a missing IP version is asked about port by port",
        "file": "beantester/nettools/portcheck.py",
        "old": "            if code in NO_FAMILY_CODES:\n                return None",
        "new": "            if code in NO_FAMILY_CODES:\n                continue",
        "test": "test_a_machine_without_an_ip_version_is_said_once_not_per_port",
    },
    {
        # Read only at the end of a 35 s check, a short connection that held a port
        # at its bind is gone: its refused bind names nobody.
        "label": "portcheck: a long check reads the table only at its end",
        "file": "beantester/nettools/portcheck.py",
        "old": "        if now - self._since >= READ_EVERY_S:\n            self.resolve()",
        "new": "        if False:\n            self.resolve()",
        "test": "test_a_long_check_reads_the_table_as_it_goes",
    },
    {
        # A read after another lists the sockets that closed since: not holders.
        "label": "portcheck: a socket that closed since the last read holds its port",
        "file": "beantester/nettools/portcheck.py",
        "old": "        if s.change == sockets.CLOSED:\n            continue",
        "new": "        if False:\n            continue",
        "test": "test_a_socket_gone_since_the_last_read_holds_nothing",
    },
    {
        # The Tools tab's promise for the Port scan: the typed address and no other.
        "label": "portscan: the scan connects somewhere other than the typed address",
        "file": "beantester/nettools/portscan.py",
        "old": "                code = sock.connect_ex(sockaddr(self.address, port))",
        "new": "                code = sock.connect_ex(sockaddr(\"127.0.0.2\", port))",
        "test": "test_a_scan_connects_only_to_the_address_typed",
    },
    {
        # Behind a router every silent port holds an entry in its connection table:
        # the owner's pace (2026-11-11) is at most 20 new a second.
        "label": "portscan: a scan behind a router is not held to its rate",
        "file": "beantester/nettools/portscan.py",
        "old": "        return not self.per_second or now >= self.next_at()",
        "new": "        return True",
        "test": "test_behind_a_router_no_more_than_the_pace_allows",
    },
    {
        # A scan's worker outlives the window: closing it must stop the sending.
        "label": "portscan: closing the window leaves the scan running",
        "file": "beantester/gui/toolbox/portscan.py",
        "old": "    if progress is not None:\n        progress.stop()",
        "new": "    if False:\n        progress.stop()",
        "test": "test_closing_the_window_stops_a_running_scan",
    },
    {
        # MEASURED 2026-11-03: Linux lists a dual-stack server once, under IPv6.
        "label": "portcheck: a refused IPv4 bind beside a server on [::] names nobody",
        "file": "beantester/nettools/portcheck.py",
        "old": "        found = wide.get((port, proto), ())\n",
        "new": "        found = ()\n",
        "test": "test_linux_lists_a_dual_stack_server_once_and_its_refusal_names_it",
    },
    {
        # [::] for IPv6 alone lets the IPv4 bind through: it holds nothing there.
        "label": "portcheck: a server on [::] is named on IPv4 although the bind worked",
        "file": "beantester/nettools/portcheck.py",
        "old": "    if (not WINDOWS and not found and family == 4 and code in IN_USE_CODES\n",
        "new": "    if (not WINDOWS and not found and family == 4\n",
        "test": "test_linux_lists_a_dual_stack_server_once_and_its_refusal_names_it",
    },
    {
        # Windows lists a dual-stack socket under IPv4 too: no IPv4 row there is none.
        "label": "portcheck: Windows names a socket on [::] for an IPv4 refusal",
        "file": "beantester/nettools/portcheck.py",
        "old": "    if (not WINDOWS and not found and family == 4",
        "new": "    if (not found and family == 4",
        "test": "test_windows_never_names_a_socket_on_any_for_an_ipv4_refusal",
    },
    {
        "label": "portcheck: a socket on ::1 counts as one on [::]",
        "file": "beantester/nettools/portcheck.py",
        "old": "        if family == 6 and s.local_ip == \"::\":\n",
        "new": "        if family == 6:\n",
        "test": "test_linux_lists_a_dual_stack_server_once_and_its_refusal_names_it",
    },
    {
        "label": "portcheck: an ::ffff: address holds IPv6",
        "file": "beantester/nettools/portcheck.py",
        "old": "        return 4\n    return s.family\n",
        "new": "        return s.family\n    return s.family\n",
        "test": "test_an_ipv4_address_written_the_ipv6_way_holds_ipv4",
    },
    {
        # A dual-stack server's closed connections leave TIME_WAIT beside it.
        "label": "portcheck: TIME_WAIT beside a server on [::] hides the server",
        "file": "beantester/nettools/portcheck.py",
        "old": "            and where not in native_closing):\n",
        "new": "            and where not in closing):\n",
        "test": "test_an_ipv4_address_written_the_ipv6_way_holds_ipv4",
    },
    {
        # The ::ffff: TIME_WAIT a dual-stack server leaves is not an IPv4 socket's.
        "label": "portcheck: a dual-stack server's own TIME_WAIT hides the server",
        "file": "beantester/nettools/portcheck.py",
        "old": "            if s.family == 4:\n",
        "new": "            if family == 4:\n",
        "test": "test_an_ipv4_address_written_the_ipv6_way_holds_ipv4",
    },
    {
        # MEASURED 2026-11-04: [::] for IPv6 alone beside an IPv4 connection's TIME_WAIT.
        "label": "portcheck: an IPv4 TIME_WAIT's refusal names a server on [::]",
        "file": "beantester/nettools/portcheck.py",
        "old": "                native_closing.add(where)\n",
        "new": "                pass\n",
        "test": "test_an_ipv4_time_wait_explains_a_refusal_beside_a_server_on_any",
    },
    {
        # A table that failed cannot say nobody holds the port (a dual-stack server
        # is invisible to a bind).
        "label": "portcheck: a table that did not answer still says free",
        "file": "beantester/nettools/portcheck.py",
        "old": "    return UNREAD if unread and said in (FREE, RESERVED) else said\n",
        "new": "    return said\n",
        "test": "test_a_table_that_did_not_answer_cannot_say_free_or_reserved",
    },
    {
        # Another program's exclusive socket answers WSAEACCES like a reservation.
        "label": "portcheck: a reservation is said without its table",
        "file": "beantester/nettools/portcheck.py",
        "old": "said in (FREE, RESERVED)",
        "new": "said in (FREE,)",
        "test": "test_a_table_that_did_not_answer_cannot_say_free_or_reserved",
    },
    {
        # "Not free" is what a program could not take; an unknown row may be either.
        "label": "portcheck: an unknown port is counted as not free",
        "file": "beantester/nettools/portcheck.py",
        "old": "    return sum(row.size() for row in rows if row.verdict not in (FREE, UNREAD))\n",
        "new": "    return sum(row.size() for row in rows if row.verdict != FREE)\n",
        "test": "test_a_table_that_did_not_answer_cannot_say_free_or_reserved",
    },
    {
        "label": "portcheck: every port that is not free is counted as unknown",
        "file": "beantester/nettools/portcheck.py",
        "old": "    return sum(row.size() for row in rows if row.verdict == UNREAD)\n",
        "new": "    return sum(row.size() for row in rows if row.verdict != FREE)\n",
        "test": "test_a_table_that_did_not_answer_cannot_say_free_or_reserved",
    },
    {
        "label": "portcheck: a failed table is named although it was not checked",
        "file": "beantester/nettools/portcheck.py",
        "old": "                self.unread.add((proto, family))\n",
        "new": "                self.unread.update(failed)\n",
        "test": "test_only_the_tables_that_were_checked_are_named_as_unread",
    },
    {
        "label": "portcheck: the probe leaves its socket open",
        "file": "beantester/nettools/portcheck.py",
        "old": "    with sock:\n        try:",
        "new": "    if sock:\n        try:",
        "test": "test_the_probe_closes_every_socket_it_makes",
    },
    {
        # "1001 ports, 1000 at most" written into the crash log as a fault.
        "label": "toolbox: a refusal of the input is recorded as a fault",
        "file": "beantester/gui/toolbox/base.py",
        "old": "        if not isinstance(exc, Refused):",
        "new": "        if True:",
        "test": "test_a_refusal_from_a_worker_is_said_with_its_numbers_in_the_windows_language",
    },
    {
        "label": "toolbox: a known failure loses its numbers on the worker",
        "file": "beantester/gui/toolbox/base.py",
        "old": "        error_args = tuple(sorted((getattr(exc, \"user_args\", None) or {}).items()))",
        "new": "        error_args = ()",
        "test": "test_a_refusal_from_a_worker_is_said_with_its_numbers_in_the_windows_language",
    },
    {
        "label": "toolbox: a known failure is said without its numbers",
        "file": "beantester/gui/toolbox/base.py",
        "old": "            error = (T(outcome.error_key, **dict(outcome.error_args)) if outcome.error_key",
        "new": "            error = (T(outcome.error_key) if outcome.error_key",
        "test": "test_a_refusal_from_a_worker_is_said_with_its_numbers_in_the_windows_language",
    },
    {
        # A second check queued behind a running one would land on stale inputs.
        "label": "portcheck panel: Check stays on while a check runs",
        "file": "beantester/gui/toolbox/portcheck.py",
        "old": "        return (not self.job.busy() and bool(self.ports.get().strip())",
        "new": "        return (bool(self.ports.get().strip())",
        "test": "test_one_check_at_a_time_and_a_rebuild_mid_check_gets_the_answer",
    },
    {
        "label": "portcheck panel: the parser's sentence is not shown",
        "file": "beantester/gui/toolbox/portcheck.py",
        "old": "            self.status.refused(str(exc))",
        "new": "            self.status.refused(\"\")",
        "test": "test_ports_the_parser_refuses_never_reach_the_worker",
    },
    {
        "label": "portcheck panel: a table that did not answer is not named",
        "file": "beantester/gui/toolbox/portcheck.py",
        "old": "        if answer.unread:\n",
        "new": "        if False:\n",
        "test": "test_a_socket_table_that_did_not_answer_is_named_and_its_rows_read_unknown",
    },
    {
        "label": "portcheck panel: the count does not say how many ports are unknown",
        "file": "beantester/gui/toolbox/portcheck.py",
        "old": "                                 total=total) if unknown\n",
        "new": "                                 total=total) if False\n",
        "test": "test_a_socket_table_that_did_not_answer_is_named_and_its_rows_read_unknown",
    },
    {
        "label": "portcheck panel: an unknown port is not coloured",
        "file": "beantester/gui/toolbox/portcheck.py",
        "old": "            portcheck.UNREAD: \"unsure\"}",
        "new": "            portcheck.UNREAD: \"\"}",
        "test": "test_a_socket_table_that_did_not_answer_is_named_and_its_rows_read_unknown",
    },
    {
        "label": "portcheck panel: a held port is not coloured",
        "file": "beantester/gui/toolbox/portcheck.py",
        "old": "ROW_TAGS = {portcheck.IN_USE: \"blocked\",",
        "new": "ROW_TAGS = {portcheck.IN_USE: \"\",",
        "test": "test_the_port_check_waits_to_be_asked_and_answers_per_protocol_and_ip_version",
    },
    {
        "label": "portcheck panel: the IP-version boxes are ignored",
        "file": "beantester/gui/toolbox/portcheck.py",
        "old": "        families = tuple(f for f, var in self.families.items() if var.get())",
        "new": "        families = tuple(self.families)",
        "test": "test_the_boxes_choose_what_is_checked_and_are_kept_across_a_rebuild",
    },
    {
        # Name and PID apart again: two holders of one port lose which PID is whose.
        "label": "portcheck panel: the holder loses its PID",
        "file": "beantester/gui/toolbox/portcheck.py",
        "old": "        return T(\"tools.portcheck.holder\", name=name, pid=pid)",
        "new": "        return name",
        "test": "test_the_port_check_waits_to_be_asked_and_answers_per_protocol_and_ip_version",
    },
    {
        # T() never raises on a missing argument: the whole line comes back raw.
        "label": "engine: the driver queue line stops passing the warning threshold",
        "file": "beantester/engine.py",
        "old": ("t=q[\"queue_time\"], kb=q[\"queue_size\"] // 1024,\n"
                "                           warn=f\"{driverwait.WARN_MS:g}\"))"),
        "new": "t=q[\"queue_time\"], kb=q[\"queue_size\"] // 1024))",
        "test": "test_the_start_line_about_the_driver_queue_is_filled_in_to_the_last_number",
    },
    {
        # Bytes printed as KB: 4194304 KB. The queue LENGTH is 4096 as well, so a
        # test that only looks for "4096" cannot see this.
        "label": "engine: the driver queue line prints the size in bytes",
        "file": "beantester/engine.py",
        "old": "kb=q[\"queue_size\"] // 1024,",
        "new": "kb=q[\"queue_size\"],",
        "test": "test_the_start_line_about_the_driver_queue_is_filled_in_to_the_last_number",
    },
    {
        # External review P1-3: the report's command was built from the settings
        # alone, so it lost --simulate (and never had the scenario).
        "label": "repro: the report's command forgets what only the engine knows",
        "file": "beantester/repro.py",
        "old": "        cli_command=session_command(engine, settings),",
        "new": "        cli_command=settings_to_cli_string(settings, seed=seed),",
        "test": "test_the_session_command_takes_the_scenario_and_the_stand_in_from_the_engine",
    },
    {
        # Performance review W-D9: one snapshot at the end of a CLI run, cut for
        # the listing, the summary and the report. Each of these four puts back a
        # second walk of the log or a wrong cut.
        "label": "repro: the report keeps every row it is handed, uncut",
        "file": "beantester/repro.py",
        "old": "                     if connections is None else connections[:REPORT_CONNECTIONS]),",
        "new": "                     if connections is None else connections),",
        "test": "test_the_report_cuts_the_rows_it_is_given_instead_of_walking_the_log_again",
    },
    {
        "label": "cli: the repro report walks the connection log again",
        "file": "beantester/cli.py",
        "old": "            save_repro_report(cfg[\"repro_out\"], engine, cfg[\"settings\"],\n"
               "                              connections=conns)",
        "new": "            save_repro_report(cfg[\"repro_out\"], engine, cfg[\"settings\"])",
        "test": "test_a_finished_run_takes_one_connection_snapshot_for_every_artefact",
    },
    {
        "label": "cli: the summary walks the connection log again",
        "file": "beantester/cli.py",
        "old": "        record[\"connections\"] = conns[:CONSOLE_CONNECTIONS]",
        "new": "        record[\"connections\"] = engine.connections_snapshot(limit=CONSOLE_CONNECTIONS)",
        "test": "test_a_finished_run_takes_one_connection_snapshot_for_every_artefact",
    },
    {
        "label": "cli: the one snapshot is sized for the listing, not the report",
        "file": "beantester/cli.py",
        "old": "            limit=max(REPORT_CONNECTIONS, CONSOLE_CONNECTIONS))",
        "new": "            limit=CONSOLE_CONNECTIONS)",
        "test": "test_a_finished_run_takes_one_connection_snapshot_for_every_artefact",
    },
    {
        "label": "repro: the command drops the scenario",
        "file": "beantester/repro.py",
        "old": "    if scenario:\n        args += [\"--scenario\", str(scenario)]\n",
        "new": "    if False:\n        args += [\"--scenario\", str(scenario)]\n",
        "test": "test_the_reproduction_command_parses_back_into_the_same_run",
    },
    {
        # P3-15: the field holds 1400.5, the flag is type=int - exit 2.
        "label": "repro: --max-size keeps its fraction and argparse refuses it",
        "file": "beantester/repro.py",
        "old": "        if key in WHOLE_NUMBER_FLAGS and math.isfinite(to_number(value)):",
        "new": "        if False:",
        "test": "test_the_reproduction_command_parses_back_into_the_same_run",
    },
    {
        # P3-14: the old trigger list, which had no ^ - cmd.exe eats a bare one.
        "label": "repro: a bare ^ is left for cmd.exe to eat",
        "file": "beantester/repro.py",
        "old": "    if arg and all(ch in _BARE for ch in arg):",
        "new": "    if not any(ch in arg for ch in ' ,!<>*?|&$()\"'):",
        "test": "test_the_command_survives_the_shell_it_is_pasted_into",
    },
    {
        # A quote written \" ends cmd's quoting, and a | after it becomes a pipe.
        "label": "repro: a quote in a pattern is escaped the way only argv reads",
        "file": "beantester/repro.py",
        "old": "    if \"re:\" in arg.lower():",
        "new": "    if False:",
        "test": "test_the_command_survives_the_shell_it_is_pasted_into",
    },
    {
        "label": "engine: a stand-in driver is not reported as one",
        "file": "beantester/engine.py",
        "old": "            self._simulated = not real_windivert",
        "new": "            self._simulated = False",
        "test": "test_the_session_command_takes_the_scenario_and_the_stand_in_from_the_engine",
    },
    {
        "label": "engine: the scenario a session ran is not recorded",
        "file": "beantester/engine.py",
        "old": "        self._scenario_file = getattr(scenario, \"source\", None)",
        "new": "        self._scenario_file = None",
        "test": "test_the_session_command_takes_the_scenario_and_the_stand_in_from_the_engine",
    },
    {
        "label": "engine: a new session keeps the last one's scenario",
        "file": "beantester/engine.py",
        "old": "            self._scenario_file, self._scenario_loop = None, False    # start_scenario sets\n",
        "new": "",
        "test": "test_the_session_command_takes_the_scenario_and_the_stand_in_from_the_engine",
    },
    {
        # Cleared before the handle opened: a start that then FAILED erased the
        # facts of the session whose seed and counters are still on screen.
        "label": "engine: a failed start erases the last session's scenario",
        "file": "beantester/engine.py",
        "old": "        self._divert = divert\n",
        "new": "        self._divert = divert\n        self._scenario_file = None\n",
        "test": "test_the_session_command_takes_the_scenario_and_the_stand_in_from_the_engine",
    },
    {
        # External review P2-15: the command came from the form, unapplied edits
        # and all.
        "label": "gui: Copy CLI reads the form again",
        "file": "beantester/gui/session_repro.py",
        "old": "        recorded = settings_of(app)\n        if recorded is None:",
        "new": "        recorded = None\n        if recorded is None:",
        "test": "test_the_repro_describes_the_session_the_engine_ran_not_the_form",
    },
    {
        "label": "gui: a START that failed is recorded as the session",
        "file": "beantester/gui/app.py",
        "old": "            dialogs.show_start_failure(self.root, err, self._is_admin)\n",
        "new": ("            session_repro.started(self, self._pending_start_settings)\n"
                "            dialogs.show_start_failure(self.root, err, self._is_admin)\n"),
        "test": "test_the_repro_describes_the_session_the_engine_ran_not_the_form",
    },
    {
        # Owner decision D-28: an Apply during a scenario is its new base, so it
        # is what repeats the session. Recorded only without a scenario - the
        # behaviour before the runner took a new base - it is dropped again.
        "label": "gui: an Apply during a running scenario is not recorded",
        "file": "beantester/gui/session_repro.py",
        "old": ("        apply_settings(engine, settings, app.log)\n"
                "    if engine.is_running():\n"
                "        _SESSIONS[app] = dict(settings)"),
        "new": ("        apply_settings(engine, settings, app.log)\n"
                "        if engine.is_running():\n"
                "            _SESSIONS[app] = dict(settings)"),
        "test": "test_apply_during_a_running_scenario_is_what_repeats_the_session",
    },
    {
        # The window says "running" until the stop worker finishes; the engine
        # has ended the session before that.
        "label": "gui: an Apply while STOP is under way rewrites the session",
        "file": "beantester/gui/session_repro.py",
        "old": "    if engine.is_running():\n        _SESSIONS[app] = dict(settings)",
        "new": "    if True:\n        _SESSIONS[app] = dict(settings)",
        "test": "test_an_apply_while_stop_is_under_way_does_not_rewrite_the_session",
    },
    {
        # Every install puts the exe on PATH: the copied command runs from any
        # folder, where the program-relative name found nothing (exit 4).
        "label": "scenario: a shipped name opens only from the program's folder",
        "file": "beantester/scenario.py",
        "old": "    found = path if os.path.exists(path) else (shipped_scenario(path) or path)",
        "new": "    found = path",
        "test": "test_the_names_a_repro_command_writes_open_from_any_folder",
    },
    {
        "label": "scenario: a shipped file wins over the working folder's",
        "file": "beantester/scenario.py",
        "old": "    found = path if os.path.exists(path) else (shipped_scenario(path) or path)",
        "new": "    found = shipped_scenario(path) or path",
        "test": "test_a_file_in_the_working_folder_still_wins",
    },
    {
        "label": "paths: any missing relative path opens a shipped scenario",
        "file": "beantester/paths.py",
        "old": "    if folders not in _SHIPPED_SCENARIO_FOLDERS:\n        return None",
        "new": "    if False:\n        return None",
        "test": "test_only_the_names_the_command_writes_fall_back",
    },
    {
        "label": "paths: the exe's _internal name is not read back",
        "file": "beantester/paths.py",
        "old": '_SHIPPED_SCENARIO_FOLDERS = (("scenarios",), ("_internal", "scenarios"))',
        "new": '_SHIPPED_SCENARIO_FOLDERS = (("scenarios",),)',
        "test": "test_the_command_path_and_its_reading_are_one_round_trip",
    },
    # -- a run under sudo hands its files back (Linux stage 2a, 2026-10-20) ---------- #
    {
        # MEASURED before: ui.json root-owned 0600 in the person's folder, set aside
        # as corrupt by their next start.
        "label": "sudo files: an atomic write publishes root's temp file",
        "file": "beantester/paths.py",
        "old": "        hand_back(made[0])\n        os.replace(made[0], path)\n",
        "new": "        os.replace(made[0], path)\n",
        "test": "test_every_atomic_write_publishes_a_file_that_is_theirs",
    },
    {
        "label": "sudo files: a file in root's own place is given away",
        "file": "beantester/paths.py",
        "old": "        if os.stat(os.path.dirname(os.path.abspath(path))).st_uid != uid:\n"
               "            return False\n",
        "new": "",
        "test": "test_a_file_is_handed_back_only_inside_the_persons_own_directory",
    },
    {
        "label": "sudo files: any process hands its files to SUDO_UID",
        "file": "beantester/paths.py",
        "old": "    if not running_as_root():\n        return None\n",
        "new": "",
        "test": "test_who_ran_it_is_read_from_sudo_and_only_by_root",
    },
    {
        "label": "sudo files: Windows counts as root",
        "file": "beantester/paths.py",
        "old": "    if sys.platform == \"win32\":\n        return False\n    return os.geteuid() == 0\n",
        "new": "    return os.geteuid() == 0\n",
        "test": "test_who_ran_it_is_read_from_sudo_and_only_by_root",
    },
    {
        # The person owns the directory, so they can swap the file for a link before
        # the chown: following it hands them whatever root can reach (review of #281).
        "label": "sudo files: hand_back follows a link",
        "file": "beantester/paths.py",
        "old": "        os.chown(path, uid, gid, follow_symlinks=False)\n",
        "new": "        os.chown(path, uid, gid)\n",
        "test": "test_a_file_is_handed_back_only_inside_the_persons_own_directory",
    },
    {
        "label": "sudo files: new directories are handed back bottom up",
        "file": "beantester/paths.py",
        "old": "    for level in reversed(created):\n",
        "new": "    for level in created:\n",
        "test": "test_make_dirs_hands_back_only_the_levels_it_created_top_down",
    },
    {
        "label": "sudo files: the stats CSV stays root's",
        "file": "beantester/gui/csv_export.py",
        "old": "        hand_back(CSV_FILE)             # a window run with sudo: the file stays theirs\n",
        "new": "",
        "test": "test_every_place_that_makes_a_file_hands_it_back",
    },
    {
        # MEASURED before: webbrowser answered True through a background xdg-open,
        # nothing opened, and the log said "opened".
        "label": "sudo files: the page buttons start a browser as root",
        "file": "beantester/gui/links.py",
        "old": "    if running_as_root():\n",
        "new": "    if False:\n",
        "test": "test_the_page_buttons_start_no_browser_as_root",
    },
    {
        # Root without SUDO_UID - su, doas, a root login - is root all the same.
        "label": "sudo files: the page buttons start a browser for root without sudo",
        "file": "beantester/gui/links.py",
        "old": "    if running_as_root():\n",
        "new": "    if __import__(\"os\").environ.get(\"SUDO_UID\"):\n",
        "test": "test_the_page_buttons_start_no_browser_as_root",
    },
    # -- a greyed-out row-menu entry does nothing (review of #281) ------------------- #
    {
        # MEASURED before on Linux: the reset reached None.SetTcpEntry, a fault.
        "label": "conns: a greyed-out Reset still starts a reset",
        "file": "beantester/gui/pages/conns.py",
        "old": "        if not row or not can_reset(row):\n",
        "new": "        if not row:\n",
        "test": "test_a_row_menu_greys_out_what_this_system_lacks",
    },
    {
        "label": "conns: a greyed-out Show TCP health still opens the tool",
        "file": "beantester/gui/pages/conns.py",
        "old": "        if row and tcphealth.offered(row.get(\"proto\"), row.get(\"remote_ip\")):\n",
        "new": "        if row:\n",
        "test": "test_a_row_menu_greys_out_what_this_system_lacks",
    },
    {
        "label": "conns: the Reset entry is never greyed out",
        "file": "beantester/gui/pages/conns.py",
        "old": "            set_menu_entry_available(self.menu, self.RESET_INDEX, can_reset(selected))\n",
        "new": "            set_menu_entry_available(self.menu, self.RESET_INDEX, True)\n",
        "test": "test_a_row_menu_greys_out_what_this_system_lacks",
    },
    {
        # The dialog's absolute path carries the Windows account name into every
        # shared report (owner decision 2026-09-29).
        "label": "gui: a shipped scenario is named by the dialog's absolute path",
        "file": "beantester/gui/session_repro.py",
        "old": "        return os.path.relpath(here, home)",
        "new": "        return path",
        "test": "test_apply_during_a_running_scenario_is_what_repeats_the_session",
    },
    {
        "label": "crash: the report's command is the form's again",
        "file": "beantester/gui/crash.py",
        "old": "        state[\"repro_command\"] = session_command(app.engine, session)",
        "new": "        pass",
        "test": "test_a_gui_crash_report_repeats_the_session_not_the_form",
    },
    {
        # External review P1-2: bool("false") is True - "lan_mode": "false"
        # switched on the mode that cuts all public traffic.
        "label": "validators: a switch takes the truth of any value again",
        "file": "beantester/validators.py",
        "old": "    if isinstance(value, bool):\n        return value\n"
               "    if isinstance(value, (int, float)) and value in (0, 1):",
        "new": "    if not isinstance(value, (list, dict)):\n        return bool(value)\n"
               "    if isinstance(value, (int, float)) and value in (0, 1):",
        "test": "test_a_switch_in_a_file_is_true_or_false_and_nothing_else",
    },
    {
        # P2-4: "tcpp" reached the driver, "outbound" became a raw filter.
        "label": "validators: the traffic filter takes any text again",
        "file": "beantester/validators.py",
        "old": "    if text in choices:\n        return text",
        "new": "    if text is not None:\n        return text",
        "test": "test_the_filter_in_a_file_is_one_the_program_knows",
    },
    {
        # P2-5: 1.9 became 1 in silence.
        "label": "validators: a fractional seed is taken again",
        "file": "beantester/validators.py",
        "old": "        if not value.is_integer() or abs(value) > _EXACT_FLOAT_INT:",
        "new": "        if False:",
        "test": "test_a_seed_in_a_file_is_a_whole_number",
    },
    {
        # P2-5: 42 came back as 42.0, which the seed field refuses - START blocked.
        "label": "validators: a seed written 42.0 stays a float",
        "file": "beantester/validators.py",
        "old": "        return int(value)\n    if isinstance(value, int):",
        "new": "        return value\n    if isinstance(value, int):",
        "test": "test_a_file_seed_written_42_0_no_longer_blocks_start",
    },
    {
        "label": "settings: the form and scenario steps skip the type layer",
        "file": "beantester/settings.py",
        "old": "            s[f.key] = coerce_field(f, raw[f.key], lang, bounded=True)",
        "new": "            s[f.key] = raw[f.key]",
        "test": "test_a_switch_in_a_file_is_true_or_false_and_nothing_else",
    },
    {
        # NOWE-3-1: {"target": 1e400} became the process name "inf".
        "label": "settings: an infinite number becomes an expression's text again",
        "file": "beantester/settings.py",
        "old": "        if isinstance(value, float) and not math.isfinite(value):",
        "new": "        if False:",
        "test": "test_a_number_too_large_for_a_float_is_refused_not_a_crash",
    },
    {
        # P2-2: a time of 0 or less became a 10 ms step.
        "label": "schedule: any step time is taken again",
        "file": "beantester/settings.py",
        "old": "        if not (0 < dur <= F.SECONDS[1]\n",
        "new": "        if not (True\n",
        "test": "test_a_schedule_step_is_a_real_time_and_real_speeds",
    },
    {
        # P2-2: a negative speed meant NO limit, NaN crashed the run.
        "label": "schedule: any step speed is taken again",
        "file": "beantester/settings.py",
        "old": "                and all(F.RATE[0] <= rate <= F.RATE[1] for rate in (dn, up))):",
        "new": "                and True):",
        "test": "test_a_schedule_step_is_a_real_time_and_real_speeds",
    },
    {
        # P1-2: "loop": "false" looped, and a CI run without --duration never ended.
        "label": "scenario: loop takes the truth of any value again",
        "file": "beantester/scenario.py",
        "old": "            loop = parse_bool(data.get(\"loop\", False))",
        "new": "            loop = bool(data.get(\"loop\", False))",
        "test": "test_a_switch_in_a_file_is_true_or_false_and_nothing_else",
    },
    {
        # NOWE-3-5: a run that never began was reported as "finishing".
        "label": "cli: a failure before the session is called finishing the run",
        "file": "beantester/cli.py",
        "old": "        log.error(f\"unexpected failure outside the session: \"",
        "new": "        log.error(f\"unexpected failure while finishing the run: \"",
        "test": "test_a_failure_before_the_session_is_not_called_finishing_the_run",
    },
    {
        # P2-24: as an Exception, a signal inside engine.start was a failed start
        # (exit 1) and left the engine running.
        "label": "cli: a termination signal is an Exception again",
        "file": "beantester/cli.py",
        "old": "class _Terminated(BaseException):\n",
        "new": "class _Terminated(Exception):\n",
        "test": "test_a_signal_while_the_capture_starts_stops_the_engine_before_the_driver_goes",
    },
    {
        # P2-24: every signal raised, so a second one cut the cleanup short.
        "label": "cli: a second signal cuts the cleanup short",
        "file": "beantester/cli.py",
        "old": "        if not _signal_gate[0]:\n            return\n",
        "new": "",
        "test": "test_one_signal_ends_the_run_and_a_second_cannot_cut_the_cleanup_short",
    },
    {
        "label": "cli: Ctrl+Break is called SIGTERM",
        "file": "beantester/cli.py",
        "old": '_SIGNAL_LABELS = {"SIGTERM": "SIGTERM", "SIGBREAK": "Ctrl+Break"}\n',
        "new": '_SIGNAL_LABELS = {"SIGTERM": "SIGTERM", "SIGBREAK": "SIGTERM"}\n',
        "test": "test_one_signal_ends_the_run_and_a_second_cannot_cut_the_cleanup_short",
    },
    {
        "label": "cli: restoring the signal handlers restores nothing",
        "file": "beantester/cli.py",
        "old": "            signal.signal(sig, old)\n",
        "new": "            pass\n",
        "test": "test_one_signal_ends_the_run_and_a_second_cannot_cut_the_cleanup_short",
    },
    {
        "label": "cli: the run leaves its signal handlers installed",
        "file": "beantester/cli.py",
        "old": "            _restore_signal_handlers(previous_signals)\n",
        "new": "            pass\n",
        "test": "test_a_termination_is_logged_under_the_name_of_its_signal",
    },
    {
        # Review of #237: a signal between the handler and the open gate was lost.
        "label": "cli: a signal while the handlers are installed is dropped",
        "file": "beantester/cli.py",
        "old": "            _signal_held[0] = _signal_held[0] or label\n",
        "new": "            pass\n",
        "test": "test_a_signal_while_the_handlers_are_installed_ends_the_run_it_cancelled",
    },
    {
        # Review of #237: installed before the try, a signal or Ctrl+C escaped.
        "label": "cli: the signal handlers are installed outside the try",
        "file": "beantester/cli.py",
        "old": ("    try:\n"
                "        try:\n"
                "            # Inside the try, and the gate opens last: a signal while the handlers\n"
                "            # were installed escaped as a traceback, or was dropped (see above).\n"
                "            _install_signal_handlers(previous_signals)\n"),
        "new": "    _install_signal_handlers(previous_signals)\n    try:\n        try:\n",
        "test": "test_an_installation_cut_short_still_puts_back_what_it_replaced",
    },
    {
        "label": "cli: the old signal handler is known only from signal.signal",
        "file": "beantester/cli.py",
        "old": ("            previous[sig] = signal.getsignal(sig)\n"
                "            signal.signal(sig, handler)\n"),
        "new": "            previous[sig] = signal.signal(sig, handler)\n",
        "test": "test_an_installation_cut_short_still_puts_back_what_it_replaced",
    },
    {
        # Review of #237: a second Ctrl+C in the driver release skipped the restore.
        "label": "cli: an interrupted cleanup leaves the signal handlers installed",
        "file": "beantester/cli.py",
        "old": ("        finally:\n"
                "            # After the unloading, which a restored SIGTERM could cut short again,\n"
                "            # and even when a second Ctrl+C did.\n"
                "            _restore_signal_handlers(previous_signals)\n"),
        "new": ("        except BaseException:\n"
                "            raise\n"
                "        _restore_signal_handlers(previous_signals)\n"),
        "test": "test_a_ctrl_c_during_the_cleanup_still_puts_the_handlers_back",
    },
    {
        "label": "cli: the session log calls every termination SIGTERM",
        "file": "beantester/cli.py",
        "old": ('        log.warn(f"Terminated ({exc.label}).")\n'
                '        code, stop_reason = exitcodes.TERMINATED, "terminated"\n'),
        "new": ('        log.warn("Terminated (SIGTERM).")\n'
                '        code, stop_reason = exitcodes.TERMINATED, "terminated"\n'),
        "test": "test_a_termination_is_logged_under_the_name_of_its_signal",
    },
    {
        # P2-24/NOWE-5b-1: a signal between engine.start and the loop's finally.
        "label": "cli: the session guard leaves the engine running",
        "file": "beantester/cli.py",
        "old": "        finally:\n            engine.stop()\n        raise\n",
        "new": "        finally:\n            pass\n        raise\n",
        "test": "test_a_signal_while_the_capture_starts_stops_the_engine_before_the_driver_goes",
    },
    {
        # Review of #237: a signal on the guard's gate close skipped the engine stop.
        "label": "cli: a signal on the session guard's gate skips the engine stop",
        "file": "beantester/cli.py",
        "old": ("        try:\n"
                "            _close_signal_gate()\n"
                "        finally:\n"
                "            engine.stop()\n"
                "        raise\n"),
        "new": "        _close_signal_gate()\n        engine.stop()\n        raise\n",
        "test": "test_a_signal_on_the_session_guard_still_stops_the_engine",
    },
    {
        # Review of #237: closed only in the last finally, a signal on the way out
        # escaped as a traceback and an error was reported with the gate open.
        "label": "cli: the gate stays open until run_cli's last finally",
        "file": "beantester/cli.py",
        "old": "            _close_signal_gate()\n    except CliError as e:\n",
        "new": "            pass\n    except CliError as e:\n",
        "test": "test_a_signal_on_the_way_out_is_still_a_coded_exit_with_its_cleanup",
    },
    {
        # NOWE-5b-1: a Ctrl+C while the scenario starts escapes with no summary.
        "label": "cli: the scenario is armed outside the session's try",
        "file": "beantester/cli.py",
        "old": "    try:\n        armed = scen is None or _arm_scenario(engine, cfg, log, scen)\n",
        "new": "    armed = scen is None or _arm_scenario(engine, cfg, log, scen)\n    try:\n",
        "test": "test_a_signal_or_ctrl_c_while_the_scenario_starts_is_an_ordinary_interrupted_run",
    },
    {
        # P2-21: the loop slept to the next report before it looked.
        "label": "cli: the report loop sleeps until the next report",
        "file": "beantester/cli.py",
        "old": "            sleep(min(wake - now, POLL_S))\n",
        "new": "            sleep(wake - now)\n",
        "test": "test_the_end_of_a_scenario_is_seen_without_waiting_for_the_next_report",
    },
    {
        # Review of #237: below the clock's resolution no pass napped at all.
        "label": "cli: a report due at once takes no nap",
        "file": "beantester/cli.py",
        "old": "            sleep(min(interval, POLL_S))\n",
        "new": "            pass\n",
        "test": "test_a_report_on_every_pass_still_naps_for_the_interval",
    },
    {
        "label": "cli: a report due at once naps for zero seconds",
        "file": "beantester/cli.py",
        "old": "            sleep(min(interval, POLL_S))\n",
        "new": "            sleep(0)\n",
        "test": "test_a_report_on_every_pass_still_naps_for_the_interval",
    },
    {
        # P3-18: stepping to the next tick never ends below the clock's resolution.
        "label": "cli: the next report is stepped to instead of computed",
        "file": "beantester/cli.py",
        "old": "            next_report = _next_tick(t0, interval, now)\n",
        "new": ("            while next_report <= now:\n"
                "                next_report += interval\n"),
        "test": "test_a_report_interval_finer_than_the_clock_still_ends_the_run",
    },
    {
        "label": "cli: a report a hair before its tick leaves that tick next",
        "file": "beantester/cli.py",
        "old": "    ticks = (now + 1e-9 - t0) / interval\n",
        "new": "    ticks = (now - t0) / interval\n",
        "test": "test_a_report_taken_a_hair_before_its_tick_is_that_tick_and_not_taken_twice",
    },
    {
        # P2-20: closing the console ended the process before any Python ran.
        "label": "cli: the console handler is never registered",
        "file": "beantester/cli.py",
        "old": "            _console_token[0] = winenv.add_console_ctrl_handler(_on_console_event)\n",
        "new": "            pass\n",
        "test": "test_closing_the_console_ends_the_run_with_its_cleanup",
    },
    {
        "label": "cli: a closed console is not handed to the main thread",
        "file": "beantester/cli.py",
        "old": "    _interrupt_main(signal.SIGBREAK)\n",
        "new": "    pass\n",
        "test": "test_closing_the_console_ends_the_run_with_its_cleanup",
    },
    {
        "label": "cli: a closed console is called Ctrl+Break",
        "file": "beantester/cli.py",
        "old": ("        if signum == breaks and _console_label[0]:   # see _on_console_event\n"
                "            label = _console_label[0]\n"),
        "new": "",
        "test": "test_closing_the_console_ends_the_run_with_its_cleanup",
    },
    {
        "label": "cli: the run leaves the console handler taking closes",
        "file": "beantester/cli.py",
        "old": "    _console_active[0] = False\n    # Left installed, the handler outlived",
        "new": "    pass\n    # Left installed, the handler outlived",
        "test": "test_closing_the_console_ends_the_run_with_its_cleanup",
    },
    {
        "label": "cli: a closed console names the next run's Ctrl+Break",
        "file": "beantester/cli.py",
        "old": "    _console_active[0] = False\n    _console_label[0] = None\n",
        "new": "    _console_active[0] = False\n",
        "test": "test_closing_the_console_ends_the_run_with_its_cleanup",
    },
    {
        # First in the list, the handler would swallow what Python handles itself.
        "label": "cli: the console handler takes Ctrl+C and Ctrl+Break too",
        "file": "beantester/cli.py",
        "old": "    if ctrl_type != _CTRL_CLOSE_EVENT or not _console_active[0]:\n",
        "new": "    if not _console_active[0]:\n",
        "test": "test_the_console_handler_takes_only_a_close_during_a_run",
    },
    {
        "label": "cli: the console handler takes a close outside a run",
        "file": "beantester/cli.py",
        "old": "    if ctrl_type != _CTRL_CLOSE_EVENT or not _console_active[0]:\n",
        "new": "    if ctrl_type != _CTRL_CLOSE_EVENT:\n",
        "test": "test_the_console_handler_takes_only_a_close_during_a_run",
    },
    {
        # Returning ends the process at once: no cleanup, exit 0xC000013A.
        "label": "cli: the console handler returns without holding the process",
        "file": "beantester/cli.py",
        "old": "    _hold_the_process(_CONSOLE_HOLD_S)\n",
        "new": "    pass\n",
        "test": "test_the_console_handler_takes_only_a_close_during_a_run",
    },
    {
        # Review of #240: a refused handler stayed in the keep-alive list.
        "label": "winenv: a refused console handler is kept anyway",
        "file": "beantester/winenv.py",
        "old": "        _CONSOLE_HANDLERS.remove(token)\n",
        "new": "        pass\n",
        "test": "test_a_console_handler_windows_refuses_is_let_go_and_said",
    },
    {
        "label": "winenv: a refused console handler is not said",
        "file": "beantester/winenv.py",
        "old": ("        crashlog.note(OSError(_last_error(), \"SetConsoleCtrlHandler refused the \"\n"
                "                              \"console handler\"), \"winenv.console_handler\")\n"),
        "new": "",
        "test": "test_a_console_handler_windows_refuses_is_let_go_and_said",
    },
    {
        "label": "winenv: a fault in the console handler escapes to Windows' thread",
        "file": "beantester/winenv.py",
        "old": ("    def call(ctrl_type):\n"
                "        with crashlog.quiet(\"winenv.console_handler\"):\n"
                "            return bool(handler(ctrl_type))\n"
                "        return False\n"),
        "new": ("    def call(ctrl_type):\n"
                "        return bool(handler(ctrl_type))\n"),
        "test": "test_a_console_handler_windows_refuses_is_let_go_and_said",
    },
    {
        # External review P2-19: Tab to "No", Enter answered "Yes" - on closing
        # the window during a session and on unloading the driver.
        "label": "dialogs: Enter presses the default whatever has the focus",
        "file": "beantester/gui/dialogs.py",
        "old": "        (focused if focused in buttons else default).invoke()",
        "new": "        default.invoke()",
        "test": "test_enter_presses_the_button_the_keyboard_is_on",
    },
    {
        "label": "dialogs: the keypad Enter does nothing",
        "file": "beantester/gui/dialogs.py",
        "old": 'ENTER_KEYS = ("<Return>", "<KP_Enter>")',
        "new": 'ENTER_KEYS = ("<Return>",)',
        "test": "test_enter_presses_the_button_the_keyboard_is_on",
    },
    {
        "label": "dialogs: Enter on Cancel saves the typed name",
        "file": "beantester/gui/dialogs.py",
        "old": "    _enter_presses(win, [cancel, ok], ok)",
        "new": "    _enter_presses(win, [ok], ok)",
        "test": "test_enter_presses_the_button_the_keyboard_is_on",
    },
    {
        # Owner decision D-2: the keyboard starts on the default button.
        "label": "dialogs: a yes/no opens with the keyboard on no button",
        "file": "beantester/gui/dialogs.py",
        "old": "    _center(win, parent, focus=first)",
        "new": "    _center(win, parent)",
        "test": "test_a_dialog_opens_with_the_keyboard_on_its_default_button",
    },
    {
        "label": "dialogs: the help sheet opens with the keyboard on no button",
        "file": "beantester/gui/dialogs.py",
        "old": "    _center(win, parent, focus=ok)",
        "new": "    _center(win, parent)",
        "test": "test_a_dialog_opens_with_the_keyboard_on_its_default_button",
    },
    {
        "label": "dialogs: the warning paints a raw colour again",
        "file": "beantester/gui/dialogs.py",
        "old": "    return _message(parent, title, message, CAUTION,",
        "new": "    return _message(parent, title, message, \"#ffb454\",",
        "test": "test_no_gui_module_but_the_theme_names_a_colour",
    },
    {
        "label": "render check: main no longer runs the dialogs' keyboard pass",
        "file": "tools/ci_gui_render.py",
        "old": "        [sys.executable, os.path.abspath(__file__), \"--dialogs\"]).returncode",
        "new": "        [sys.executable, os.path.abspath(__file__), \"--lang\"]).returncode",
        "test": "test_the_render_check_presses_the_dialogs_keys_on_real_tk",
    },
    {
        # Review of #218: with Tab excused, the check passed on Escape alone.
        "label": "render check: a Tk that cannot deliver Tab passes the dialogs",
        "file": "tools/ci_gui_render.py",
        "old": 'DIALOG_OPTIONAL_KEYS = ("<KP_Enter>",)',
        "new": 'DIALOG_OPTIONAL_KEYS = ("<KP_Enter>", "<Tab>", "<Return>")',
        "test": "test_the_render_check_presses_the_dialogs_keys_on_real_tk",
    },
    {
        # External review P2-6: a BOM (Notepad) or UTF-16 (PowerShell 5.1 `>`)
        # file was refused, and profiles.json quarantined with every profile.
        "label": "jsonfile: user files are read as UTF-8 text again",
        "file": "beantester/jsonfile.py",
        "old": '    with open(path, "rb") as f:',
        "new": '    with open(path, encoding="utf-8") as f:',
        "test": "test_a_file_saved_by_notepad_or_powershell_loads_through_every_door",
    },
    {
        # External review P3-16: the first save after a failed quarantine wrote
        # over the file the quarantine was protecting.
        "label": "jsonfile: a save writes over a file it could not move aside",
        "file": "beantester/jsonfile.py",
        "old": "    if unread and os.path.isfile(path) and quarantine(path) is None:\n"
               "        return \"the file could not be read or moved aside, so it was not overwritten\"\n",
        "new": "",
        "test": "test_a_broken_file_that_cannot_be_moved_aside_is_never_saved_over",
    },
    {
        "label": "jsonfile: a file left in place is reported like a quarantined one",
        "file": "beantester/jsonfile.py",
        "old": "    if os.path.isfile(path):\n"
               "        return f\"{detail} (could not be moved aside, so it is left as it is)\"\n",
        "new": "",
        "test": "test_a_broken_file_that_cannot_be_moved_aside_is_never_saved_over",
    },
    {
        "label": "profiles: the store forgets its file could not be moved aside",
        "file": "beantester/gui/profiles.py",
        "old": "        error = write_json(self.path, self.profiles, unread=self._unread)",
        "new": "        error = write_json(self.path, self.profiles)",
        "test": "test_a_broken_file_that_cannot_be_moved_aside_is_never_saved_over",
    },
    {
        "label": "ui state: the store forgets its file could not be moved aside",
        "file": "beantester/gui/ui_state.py",
        "old": "        error = write_json(self.path, self.data, unread=self._unread)",
        "new": "        error = write_json(self.path, self.data)",
        "test": "test_a_broken_file_that_cannot_be_moved_aside_is_never_saved_over",
    },
    {
        # External review P3-28: `{"col": "kb"}` is a dict, and the app did not start.
        "label": "ui state: a dict value is checked as a dict and no further",
        "file": "beantester/gui/ui_state.py",
        "old": "        return all(k in value and isinstance(value[k], type(v)) for k, v in default.items())",
        "new": "        return True",
        "test": "test_a_sort_order_must_be_whole_and_the_extra_keys_stay",
    },
    {
        "label": "ui state: a dict value needs its keys but not their types",
        "file": "beantester/gui/ui_state.py",
        "old": "        return all(k in value and isinstance(value[k], type(v)) for k, v in default.items())",
        "new": "        return all(k in value for k in default)",
        "test": "test_a_sort_order_must_be_whole_and_the_extra_keys_stay",
    },
    {
        # The floor under the strictness: keys a newer version adds cost nothing.
        "label": "ui state: a sort order with an extra key is thrown away",
        "file": "beantester/gui/ui_state.py",
        "old": "        return all(k in value and isinstance(value[k], type(v)) for k, v in default.items())",
        "new": "        return value.keys() == default.keys() and all(\n"
               "            isinstance(value[k], type(v)) for k, v in default.items())",
        "test": "test_a_sort_order_must_be_whole_and_the_extra_keys_stay",
    },
    {
        # External review P1-7: the strip read the form through float(), so a
        # "2,5" the engine takes as 2.5% was described as a perfect link.
        "label": "summary: the strip reads typed numbers through float() again",
        "file": "beantester/summary.py",
        "old": "from .validators import number_or_zero",
        "new": "from .utils import to_number as number_or_zero",
        "test": "test_the_summary_reads_a_typed_number_the_way_the_engine_does",
    },
    {
        # The half a fix of the tests alone leaves behind: "2,5" is described,
        # as "0% loss".
        "label": "summary: the described value is read apart from the test for it",
        "file": "beantester/summary.py",
        "old": "    num = lambda k: number_string(number_or_zero(g(k)))",
        "new": "    num = lambda k: number_string(g(k))",
        "test": "test_the_summary_reads_a_typed_number_the_way_the_engine_does",
    },
    {
        "label": "form: text handed back to the form is formatted as a number again",
        "file": "beantester/gui/form.py",
        "old": "                var.set(value if isinstance(value, str) else number_string(value))",
        "new": "                var.set(number_string(value))",
        "test": "test_a_row_action_and_a_rebuild_keep_a_number_as_it_was_typed",
    },
    {
        # The other direction: a number from a file is still shown as a number,
        # "100" and not "100.0".
        "label": "form: a number from a file is shown as Python prints it",
        "file": "beantester/gui/form.py",
        "old": "                var.set(value if isinstance(value, str) else number_string(value))",
        "new": "                var.set(str(value))",
        "test": "test_a_row_action_and_a_rebuild_keep_a_number_as_it_was_typed",
    },
    {
        "label": "utils: number_string raises on infinity and NaN again",
        "file": "beantester/utils.py",
        "old": "    if not math.isfinite(f):\n        return str(f)\n",
        "new": "",
        "test": "test_a_number_that_cannot_be_written_as_digits_is_displayed_not_raised",
    },
    {
        # Owner decision D-3: the comma is a decimal separator, in ONE place.
        "label": "validators: the decimal comma is no longer read",
        "file": "beantester/validators.py",
        "old": "    text = str(\"\" if value is None else value).strip().replace(\",\", \".\")",
        "new": "    text = str(\"\" if value is None else value).strip()",
        "test": "test_number_or_zero_reads_what_parse_number_reads_and_zero_where_it_refuses",
    },
    {
        "label": "validators: infinity and NaN pass as numbers",
        "file": "beantester/validators.py",
        "old": "    return number if math.isfinite(number) else None",
        "new": "    return number",
        "test": "test_number_or_zero_reads_what_parse_number_reads_and_zero_where_it_refuses",
    },
    {
        # External review P1-6: `--format json` on a redirected Windows stdout
        # lost the whole record (0 bytes, exit 0) over one non-ASCII character.
        "label": "clilog: a JSON record carries non-ASCII text as it is",
        "file": "beantester/clilog.py",
        "old": "        _write(self._out, json.dumps(record, ensure_ascii=True)",
        "new": "        _write(self._out, json.dumps(record, ensure_ascii=False)",
        "test": "test_a_json_record_is_ascii_so_no_code_page_can_drop_it",
    },
    {
        # ...and a text line vanished the same way: with the branch that never
        # matches, the encoding error falls to the ValueError of a closed stream
        # and is swallowed - the old code exactly.
        "label": "clilog: a line the code page cannot hold is swallowed again",
        "file": "beantester/clilog.py",
        "old": "    except UnicodeEncodeError:",
        "new": "    except ZeroDivisionError:",
        "test": "test_a_line_the_code_page_cannot_hold_arrives_escaped_not_lost",
    },
    {
        # External review P2-3 / owner decision D-5: the loop wrapped before the
        # last step's settings and action were due, so they never ran.
        "label": "scenario runner: a loop wraps without playing its last step",
        "file": "beantester/scenario_runner.py",
        "old": "                self._play(scenario, prev_t, scenario.duration, last, log)\n",
        "new": "",
        "test": "test_a_loop_plays_its_last_step_before_it_starts_over",
    },
    {
        "label": "scenario runner: each cycle restarts from now and drifts",
        "file": "beantester/scenario_runner.py",
        "old": "                start += (t // scenario.duration) * scenario.duration",
        "new": "                start = self._clock()",
        "test": "test_a_loop_does_not_drift",
    },
    {
        # External review P2-1: every Apply and every scenario step restarted the
        # schedule's cycle.
        "label": "core: the same schedule applied again restarts its cycle",
        "file": "beantester/core.py",
        "old": "            if schedule != self.schedule:",
        "new": "            if True:",
        "test": "test_the_same_schedule_applied_again_keeps_its_cycle",
    },
    {
        # The other half: a changed schedule restarts the clock AND replaces the
        # steps. With the first one kept, only the step lengths tell them apart.
        "label": "core: a changed schedule restarts its cycle but keeps the old steps",
        "file": "beantester/core.py",
        "old": "                self.schedule = schedule\n",
        "new": "                self.schedule = self.schedule or schedule\n",
        "test": "test_the_same_schedule_applied_again_keeps_its_cycle",
    },
    {
        "label": "core: a reset still running carries into the next session",
        "file": "beantester/core.py",
        "old": "            self._reset_now_deadline = 0.0\n",
        "new": "",
        "test": "test_a_reset_still_running_does_not_carry_into_the_next_session",
    },
    {
        # External review NOWE-2-3 / owner decision D-26.
        "label": "scenario: a reset that lasts no time loads",
        "file": "beantester/scenario.py",
        "old": "        if duration <= 0:",
        "new": "        if duration < 0:",
        "test": "test_a_reset_that_lasts_no_time_or_an_hour_and_more_is_refused",
    },
    {
        "label": "scenario: a reset has no upper bound again",
        "file": "beantester/scenario.py",
        "old": "        duration = parse_number(value, bounds=(0, MAX_ACTION_S))",
        "new": "        duration = parse_number(value, bounds=(0, None))",
        "test": "test_a_reset_that_lasts_no_time_or_an_hour_and_more_is_refused",
    },
    {
        # External review P3-12: a step setting a START-only key loaded in silence.
        "label": "scenario: the keys a step cannot change are not looked for",
        "file": "beantester/scenario.py",
        "old": "        ignored = [k for k in settings if k in NOT_APPLIED_LIVE]",
        "new": "        ignored = []",
        "test": "test_a_step_setting_what_a_step_cannot_change_loads_and_says_so",
    },
    {
        # Owner decision D-30: the seed is START-only in the registry, which is
        # also what puts it among the keys a step cannot change.
        "label": "settings: the seed is taken for a setting a step can change",
        "file": "beantester/fields.py",
        "old": "hint=\"fields.seed_hint\", cli=\"seed\", start_only=True),",
        "new": "hint=\"fields.seed_hint\", cli=\"seed\"),",
        "test": "test_a_step_setting_what_a_step_cannot_change_loads_and_says_so",
    },
    {
        "label": "cli: the scenario's load warnings are not said",
        "file": "beantester/cli.py",
        "old": "    for warning in scen.warnings:\n        log.warn(warning)\n",
        "new": "",
        "test": "test_a_scenario_step_setting_what_it_cannot_change_is_said_by_the_dry_run_and_the_run",
    },
    {
        "label": "gui: the scenario's load warnings are not said",
        "file": "beantester/gui/session_repro.py",
        "old": "    for warning in scenario.warnings:\n        log(warning)\n",
        "new": "",
        "test": "test_loading_a_scenario_says_what_its_steps_cannot_change",
    },
    {
        # D-27: our own DNS scenario set the traffic filter in a step, where it
        # does nothing.
        "label": "shipped scenario: failing-dns sets the filter in a step again",
        "file": "scenarios/failing-dns.json",
        "old": "\"settings\": { \"dst_port\": \"53\",",
        "new": "\"settings\": { \"filter\": \"udp\", \"dst_port\": \"53\",",
        "test": "test_every_shipped_scenario_parses",
    },
    {
        # External review P2-17 / owner decision D-6: the step after an Apply put
        # the START settings back, and an unchanged step was re-applied over it.
        "label": "scenario runner: an Apply is undone at the next tick",
        "file": "beantester/scenario_runner.py",
        "old": "                if last is not None and not moved:",
        "new": "                if False:",
        "test": "test_an_apply_stands_until_the_timeline_moves_and_the_next_step_builds_on_it",
    },
    {
        "label": "scenario runner: the step after an Apply puts the START base back",
        "file": "beantester/scenario_runner.py",
        "old": "            self._base = dict(base)\n            return True",
        "new": "            return True",
        "test": "test_an_apply_stands_until_the_timeline_moves_and_the_next_step_builds_on_it",
    },
    {
        "label": "scenario runner: an Apply in the tick a step begins swallows the step",
        "file": "beantester/scenario_runner.py",
        "old": "                moved = scenario.settings_at(t, self._rebased_from) != last",
        "new": "                moved = False",
        "test": "test_an_apply_in_the_tick_a_step_begins_does_not_swallow_the_step",
    },
    {
        # A fresh lock each time excludes nobody: the step and the Apply race.
        "label": "scenario runner: a step is applied outside the lock an Apply takes",
        "file": "beantester/scenario_runner.py",
        "old": "        with self._lock:\n            s = scenario.settings_at(t, self._base)",
        "new": "        with threading.Lock():\n            s = scenario.settings_at(t, self._base)",
        "test": "test_an_apply_waits_for_a_step_being_applied",
    },
    {
        "label": "gui: Apply during a scenario goes around the runner",
        "file": "beantester/gui/session_repro.py",
        "old": "    if not engine.rebase_scenario(settings, app.log):",
        "new": "    if True:",
        "test": "test_the_step_after_an_apply_builds_on_what_apply_set",
    },
    {
        # Owner decisions D-6 and D-29: Load, Clear and Loop act at START only.
        "label": "gui: the scenario controls stay live during a session",
        "file": "beantester/gui/pages/control.py",
        "old": "        return loop, clear, load, ladder\n",
        "new": "",
        "test": "test_the_scenario_controls_lock_while_a_session_runs",
    },
    {
        # A key renamed in the code and not in lang/: every other i18n test stays
        # green, and the user reads the key instead of the sentence.
        "label": "i18n: a key the code names is missing from the language files",
        "file": "beantester/gui/app.py",
        "old": '        self.log(T("log.scenario_cleared"))',
        "new": '        self.log(T("log.scenario_was_cleared"))',
        "test": "test_every_key_the_code_names_is_in_the_language_files",
    },
    {
        # A whole namespace gone from the English file while the window titles
        # still name it. With the namespaces read from that same file, the scan
        # stopped looking for them and passed. The comma goes too, so the file
        # stays valid JSON and the scan is what fails.
        "label": "i18n: a namespace the code uses is gone from the language files",
        "file": "lang/en.json",
        "old": (',\n  "windows.about": "About Bean Network Tester",\n'
                '  "windows.event_log": "Event log",\n'
                '  "windows.settings": "Settings"\n'),
        "new": "\n",
        "test": "test_every_key_the_code_names_is_in_the_language_files",
    },
    {
        # External review P3-26: one window for both views mixed the targeted
        # bytes with all bytes after a switch (348 000 KB/s).
        "label": "rates: the two views share one peak window",
        "file": "beantester/gui/rates.py",
        "old": "        self._windows = {view: PeakWindow(window_s, warmup_s) for view in (False, True)}",
        "new": "        self._windows = dict.fromkeys((False, True), PeakWindow(window_s, warmup_s))",
        "test": "test_each_view_keeps_its_own_peak_and_they_never_mix",
    },
    {
        # Owner decision D-7: Apply does not send what a session takes at START.
        "label": "applied: Apply marks the form's start-only keys as applied",
        "file": "beantester/gui/applied.py",
        "old": "    kept = {k: v for k, v in (applied or ()) if k in START_ONLY_KEYS}",
        "new": "    kept = {}",
        "test": "test_after_apply_keeps_the_start_only_keys_start_gave",
    },
    {
        # External review P3-24: the fingerprint read when the start FINISHED.
        "label": "gui: the applied fingerprint is read when the start finishes",
        "file": "beantester/gui/app.py",
        "old": "        self.peaks.reset()\n",
        "new": ("        self._applied_sig = self._signature(self._raw_settings())\n"
                "        self.peaks.reset()\n"),
        "test": "test_an_edit_made_while_start_is_under_way_is_not_marked_applied",
    },
    {
        # External review P2-16a: the pick was never the filter a rebuild restored.
        "label": "form: picking a filter leaves the remembered one behind",
        "file": "beantester/gui/form.py",
        "old": "        self.app.set_filter_cli_key(self.app._filter_cli_key())\n",
        "new": "",
        "test": "test_a_column_switch_keeps_the_filter_the_lock_and_the_labels",
    },
    {
        # External review P2-16b, d: the column switch rebuilt the App's widgets
        # and left them as new - unlocked, "no scenario", Delete live.
        "label": "control page: a column switch leaves the App's widgets as new",
        "file": "beantester/gui/pages/control.py",
        "old": ("        app = self.app\n        app._sync_profile_widgets()\n"
                "        app._update_scenario_label()\n        app._sync_running_ui()\n"),
        "new": "",
        "test": "test_a_column_switch_keeps_the_filter_the_lock_and_the_labels",
    },
    {
        # External review P3-32: closed AFTER the reset, the open windows wrote
        # back the geometry it had just cleared.
        "label": "gui: Reset layout closes the windows after forgetting them",
        "file": "beantester/gui/app.py",
        "old": ("        self.windows.close_all()\n"
                "        for key in (\"geometry\", \"page\", \"stats_page\", \"tools_page\", \"collapsed\",\n"
                "                    \"log_height\", \"conn_sort\", \"event_sort\"):\n"
                "            self.ui.set(key, UI_DEFAULTS[key])\n"
                "        for wid in list(self.ui.data):\n"
                "            if wid.startswith(\"window.\"):        # secondary-window geometries\n"
                "                self.ui.set(wid, \"\")\n"),
        "new": ("        for key in (\"geometry\", \"page\", \"stats_page\", \"tools_page\", \"collapsed\",\n"
                "                    \"log_height\", \"conn_sort\", \"event_sort\"):\n"
                "            self.ui.set(key, UI_DEFAULTS[key])\n"
                "        for wid in list(self.ui.data):\n"
                "            if wid.startswith(\"window.\"):        # secondary-window geometries\n"
                "                self.ui.set(wid, \"\")\n"
                "        self.windows.close_all()\n"),
        "test": "test_reset_layout_forgets_open_windows_and_live_sorts_and_keeps_the_filter",
    },
    {
        # External review NOWE-1-1: the tables are rebuilt from the live sorts.
        "label": "gui: Reset layout keeps the live table sorts",
        "file": "beantester/gui/app.py",
        "old": ("        self.conn_sort, self.event_sort = dict(UI_DEFAULTS[\"conn_sort\"]), "
                "dict(UI_DEFAULTS[\"event_sort\"])\n"),
        "new": "",
        "test": "test_reset_layout_forgets_open_windows_and_live_sorts_and_keeps_the_filter",
    },
    {
        # External review P2-14: a START still resolving its target when the
        # window closes goes on to open the driver after the window is gone.
        "label": "gui: a start still resolving when the window closes opens the driver",
        "file": "beantester/gui/app.py",
        "old": ("            self.engine.start(filt, duration=duration, "
                "narrow=bool(s.get(\"narrow_filter\")),\n"
                "                              admit=lambda: not self._closing)"),
        "new": ("            self.engine.start(filt, duration=duration, "
                "narrow=bool(s.get(\"narrow_filter\")))"),
        "test": "test_closing_the_window_while_start_resolves_opens_no_driver_afterwards",
    },
    {
        # External review P2-14: the driver release runs before the stop, while a
        # start is still loading the driver, so it finds nothing to unload.
        "label": "gui: closing unloads the driver before stopping a start loading it",
        "file": "beantester/gui/app.py",
        "old": ("            self.engine.stop()\n"
                "            self.running = False\n"),
        "new": ("            driver.release_on_exit(lambda line: "
                "self.log(f\"{T('log.driver')}: {line}\"))\n"
                "            self.engine.stop()\n"
                "            self.running = False\n"),
        "test": "test_closing_the_window_waits_for_a_start_already_opening_the_driver",
    },
    {
        # CodeRabbit on PR #230: "still wanted?" asked BEFORE the stop lock - a
        # close landing between the answer and the start stops nothing and
        # releases nothing, and the start then loads a driver nobody unloads.
        "label": "engine: a start's admit is asked before the stop lock, not under it",
        "file": "beantester/engine.py",
        "old": ("        with self._stop_lock:\n"
                "            if admit is not None and not admit():\n"
                "                return False\n"),
        "new": ("        if admit is not None and not admit():\n"
                "            return False\n"
                "        with self._stop_lock:\n"),
        "test": "test_a_window_that_closes_right_after_admit_stops_after_the_start",
    },
    {
        # The start ignores admit's "no" and opens the driver anyway.
        "label": "engine: a start that admit turned down opens anyway",
        "file": "beantester/engine.py",
        "old": ("            if admit is not None and not admit():\n"
                "                return False\n"),
        "new": "",
        "test": "test_a_start_asks_admit_under_the_lock_its_stop_takes",
    },
    {
        # External review P3-30: the scenario's failure escapes _finish_start and
        # leaves a running session behind a START button.
        "label": "gui: a scenario that cannot start leaves the session running",
        "file": "beantester/gui/app.py",
        "old": "            self.engine.worker_failed(e)\n",
        "new": "            raise\n",
        "test": "test_a_scenario_that_cannot_start_ends_the_session",
    },
    {
        # CodeRabbit on PR #230: the crash record (a file write, a context
        # request) stands between the failed scenario and the stop that gives
        # the network back.
        "label": "gui: a failed scenario is recorded before its session is stopped",
        "file": "beantester/gui/app.py",
        "old": ("            self.engine.worker_failed(e)\n"
                "            crashlog.note(e, \"gui.app\")\n"),
        "new": ("            crashlog.note(e, \"gui.app\")\n"
                "            self.engine.worker_failed(e)\n"),
        "test": "test_a_scenario_that_cannot_start_ends_the_session",
    },
    {
        # The start-failed dialog moved to dialogs: a missing pydivert is an
        # install, and gets its own dialog.
        "label": "dialogs: a missing pydivert gets the generic start-failed dialog",
        "file": "beantester/gui/dialogs.py",
        "old": ("    if isinstance(err, ImportError):\n"
                "        return show_error(parent, T(\"dialogs.missing_library\"), "
                "T(\"dialogs.install_pydivert\"))\n"),
        "new": "",
        "test": "test_a_start_that_fails_shows_the_dialog_that_fits_the_failure",
    },
    {
        # External review P2-12: the capture thread reads the engine's flag and
        # handle live again, so one that outlived its join is revived by the next
        # START and reads the new session's traffic.
        "label": "engine: the capture thread reads the engine's live state again",
        "file": "beantester/engine.py",
        "old": ("        divert = session.divert         # this session's handle, never the next one's\n"
                "        while session.live:\n"
                "            # Three stores per packet and not one allocation: `True`/`False` are\n"
                "            # singletons and `now` below is a float this loop already reads. That\n"
                "            # matters because this is the hot path - see the module's \"What this\n"
                "            # actually sustains\" section.\n"
                "            self._cap_waiting = True\n"
                "            try:\n"
                "                packet = divert.recv()"),
        "new": ("        while self._running:\n"
                "            self._cap_waiting = True\n"
                "            try:\n"
                "                packet = self._divert.recv()"),
        "test": "test_a_capture_thread_that_outlives_its_session_never_reads_the_next_one",
    },
    {
        # P2-12: the same for the injector - one hung in send() past its join
        # comes back into the next session's queue.
        "label": "engine: the inject thread loops on the engine's flag again",
        "file": "beantester/engine.py",
        "old": ("        while session.live:\n"
                "            with self._cv:\n"
                "                while session.live and not self._heap:\n"
                "                    self._cv.wait()\n"
                "                if not session.live:\n"
                "                    break"),
        "new": ("        while self._running:\n"
                "            with self._cv:\n"
                "                while self._running and not self._heap:\n"
                "                    self._cv.wait()\n"
                "                if not self._running:\n"
                "                    break"),
        "test": "test_an_inject_thread_that_outlives_its_session_ends_with_it",
    },
    {
        # P2-12: a finished session's watchdog records its fault on the next one.
        "label": "engine: a fault from a finished session is recorded again",
        "file": "beantester/engine.py",
        "old": ("        if session is not None and session is not self._session:\n"
                "            return\n"
                "        if not self._running:\n"
                "            self._say(lead)"),
        "new": ("        if not self._running:\n"
                "            self._say(lead)"),
        "test": "test_a_watchdog_that_outlives_its_session_never_faults_the_next_one",
    },
    {
        # P2-12: a finished session's worker, bowing out of a stop it finds taken,
        # says its lines into the running session's log.
        "label": "engine: a finished session's worker speaks when it bows out",
        "file": "beantester/engine.py",
        "old": ("        if session is not None and session is not self._session:\n"
                "            return                      # a worker of a session that is over: _Session\n"),
        "new": "",
        "test": "test_a_stop_or_a_fault_from_a_finished_session_leaves_the_running_one_alone",
    },
    {
        # P2-12: the check under the lock - a worker that waited for it across a
        # STOP and a START stops the new session.
        "label": "engine: a finished session's worker can stop the running one",
        "file": "beantester/engine.py",
        "old": ("        if session is not None and session is not self._session:\n"
                "            return\n"
                "        if not self._running:\n"
                "            self._say(say)"),
        "new": ("        if not self._running:\n"
                "            self._say(say)"),
        "test": "test_a_stop_or_a_fault_from_a_finished_session_leaves_the_running_one_alone",
    },
    {
        # P2-12: the resolver's shared stop signal, which start() cleared - any
        # thread keeps looping while the resolver owns SOME thread.
        "label": "target_resolver: a thread that outlived its stop is revived by start()",
        "file": "beantester/target_resolver.py",
        "old": "        while self._thread is me:",
        "new": "        while self._thread is not None:",
        "test": "test_a_thread_that_outlived_its_stop_is_not_revived_by_the_next_start",
    },
    {
        # P2-12: the runner's flag alone, which start() clears for the new thread.
        "label": "scenario_runner: the live timeline is the flag, not the thread",
        "file": "beantester/scenario_runner.py",
        "old": "        return not self._stop and self._thread is threading.current_thread()",
        "new": "        return not self._stop",
        "test": "test_a_thread_still_in_a_step_when_started_again_is_not_the_timeline_any_more",
    },
    {
        # P2-12: a step that fails after STOP is reported as a dead worker of
        # whatever session runs now.
        "label": "scenario_runner: a stopped timeline's failure stops the session again",
        "file": "beantester/scenario_runner.py",
        "old": ("                if not self._owns():\n"
                "                    # A step that failed after STOP: whatever session is running\n"
                "                    # now is not this timeline's, and must not be stopped for it.\n"
                "                    return\n"),
        "new": "",
        "test": "test_a_thread_still_in_a_step_when_started_again_is_not_the_timeline_any_more",
    },
    {
        # P2-12: a step that outlasted STOP logs its SCENARIO event in the next
        # session.
        "label": "scenario_runner: a step applied after STOP is still recorded",
        "file": "beantester/scenario_runner.py",
        "old": ("                if not self._owns():\n"
                "                    return last         # stopped while it applied: nothing more of it\n"),
        "new": "",
        "test": "test_a_scenario_step_still_resolving_at_stop_never_reaches_the_next_session",
    },
    {
        # P2-12: the step no longer tells apply_settings when it stopped being
        # the timeline, so the old target lands in the next session.
        "label": "scenario_runner: a step's target is installed after STOP again",
        "file": "beantester/scenario_runner.py",
        "old": "                apply_settings(eng, s, log, live=self._owns)",
        "new": "                apply_settings(eng, s, log)",
        "test": "test_a_scenario_step_still_resolving_at_stop_never_reaches_the_next_session",
    },
    {
        # P2-12: the question is asked but nothing waits for the answer.
        "label": "settings: a target resolved after its session ended is installed",
        "file": "beantester/settings.py",
        "old": ("            targeting.refresh()\n"
                "    if live is not None and not live():\n"
                "        return None\n"),
        "new": "            targeting.refresh()\n",
        "test": "test_a_scenario_step_still_resolving_at_stop_never_reaches_the_next_session",
    },
    {
        # P2-12, after review: a step that lost its session before its target was
        # even looked up still publishes it through target_for - or, with no
        # target, switches the running session's target off.
        "label": "settings: a stale step still reaches the target",
        "file": "beantester/settings.py",
        "old": ("    if live is not None and not live():\n"
                "        return None\n"
                "    matcher = target if hasattr(target, \"matches\") else None"),
        "new": "    matcher = target if hasattr(target, \"matches\") else None",
        "test": "test_an_apply_that_is_no_longer_live_changes_nothing",
    },
    {
        # P2-12, after review: a stale step's impairment values land in the
        # session that runs now.
        "label": "settings: a stale step still applies its values",
        "file": "beantester/settings.py",
        "old": ("    if live is not None and not live():\n"
                "        return\n"
                "    with _batch(engine):"),
        "new": "    with _batch(engine):",
        "test": "test_an_apply_that_is_no_longer_live_changes_nothing",
    },
    {
        # P3-9: the injector never says it is on a packet, so a hung send()
        # leaves the session running with nothing delivered.
        "label": "engine: the inject thread's busy marker is never set",
        "file": "beantester/engine.py",
        "old": ("                heapq.heappop(self._heap)\n"
                "                # Busy from HERE, not from the wait above: a packet waiting out its\n"
                "                # delay is the job, and seconds of it are normal. Until the line\n"
                "                # after the except, so a warning held by the log counts as well.\n"
                "                session.busy = now\n"),
        "new": "                heapq.heappop(self._heap)\n",
        "test": "test_an_inject_thread_that_is_alive_but_no_longer_moving_fails_open",
    },
    {
        # P3-9: the marker outlives its packet - a quiet link after one packet
        # reads as a stalled injector and stops a healthy session.
        "label": "engine: the inject thread's busy marker is never cleared",
        "file": "beantester/engine.py",
        "old": ("                    self._send_failed(e, session)\n"
                "            session.busy = None"),
        "new": "                    self._send_failed(e, session)",
        "test": "test_a_packet_waiting_out_its_delay_is_not_a_stalled_injector",
    },
    {
        # P3-9: waiting out a packet's delay counts as being stuck on it.
        "label": "engine: a packet waiting out its delay counts as a busy injector",
        "file": "beantester/engine.py",
        "old": ("                now = time.monotonic()\n"
                "                if release > now:"),
        "new": ("                now = session.busy = time.monotonic()\n"
                "                if release > now:"),
        "test": "test_a_packet_waiting_out_its_delay_is_not_a_stalled_injector",
    },
    {
        # P3-9: the marker is kept, and nobody reads it.
        "label": "engine: the watchdog stops noticing an inject thread that stalled",
        "file": "beantester/engine.py",
        "old": "            if busy is not None and time.monotonic() - busy > self.CAPTURE_STALL_S:",
        "new": "            if False:",
        "test": "test_an_inject_thread_that_is_alive_but_no_longer_moving_fails_open",
    },
    {
        # NOWE-5a-2: each stuck worker gets a whole join of its own again.
        "label": "engine: STOP gives each stuck worker its own join timeout",
        "file": "beantester/engine.py",
        "old": "            t.join(timeout=max(0.0, deadline - time.monotonic()))",
        "new": "            t.join(timeout=self.JOIN_S)",
        "test": "test_stop_gives_its_stuck_workers_one_budget_between_them",
    },
    {
        # D-32: the watchdog is left to sleep out its tick, and STOP's join waits
        # for it.
        "label": "engine: STOP no longer wakes the watchdog",
        "file": "beantester/engine.py",
        "old": "        self._session.woken.set()\n",
        "new": "",
        "test": "test_an_ordinary_stop_does_not_wait_for_the_watchdog_tick",
    },
    {
        # D-33: the stuck worker is known, and START keeps quiet about it.
        "label": "engine: START no longer says the previous session is still stuck",
        "file": "beantester/engine.py",
        "old": ("        if stuck:\n"
                "            self.log(T(\"log.previous_session_stuck\"))\n"),
        "new": "",
        "test": "test_a_start_says_when_part_of_the_previous_session_is_still_stuck",
    },
    {
        # D-33: STOP no longer records the workers it gave up on.
        "label": "engine: STOP forgets the workers it could not join",
        "file": "beantester/engine.py",
        "old": "        self._session.stuck += tuple(t for t in workers if t.is_alive())\n",
        "new": "",
        "test": "test_a_start_says_when_part_of_the_previous_session_is_still_stuck",
    },
    {
        # D-33: only the session right before is asked, so a worker stuck two
        # sessions ago is forgotten after one clean session.
        "label": "engine: a stuck worker is not carried into the next session",
        "file": "beantester/engine.py",
        "old": "        session = self._session = _Session(divert, stuck)",
        "new": "        session = self._session = _Session(divert)",
        "test": "test_a_start_says_when_part_of_the_previous_session_is_still_stuck",
    },
    {
        # D-33: a worker that has since ended is still reported at every START.
        "label": "engine: a stuck worker that has ended is still reported",
        "file": "beantester/engine.py",
        "old": "        stuck = tuple(t for t in previous.stuck if t.is_alive()) if previous else ()",
        "new": "        stuck = tuple(previous.stuck) if previous else ()",
        "test": "test_a_start_says_when_part_of_the_previous_session_is_still_stuck",
    },
    # -- the driver-wait measurement, carved out of engine.py (driverwait.py) ----- #
    {
        # A later, healthier packet erases the worst moment.
        "label": "driverwait: a healthier sample lowers the recorded peak",
        "file": "beantester/driverwait.py",
        "old": ("        if waited_ms > self.peak_ms:\n"
                "            self.peak_ms = round(waited_ms, 3)\n"),
        "new": "        self.peak_ms = round(waited_ms, 3)\n",
        "test": "test_a_shorter_wait_never_lowers_the_recorded_peak",
    },
    {
        # One line per sample: the log fills with the same complaint.
        "label": "driverwait: the warning is said on every sample",
        "file": "beantester/driverwait.py",
        "old": ("        if now - self._warned < WARN_S:\n"
                "            return\n"),
        "new": "",
        "test": "test_a_long_driver_wait_warns_once_not_per_packet",
    },
    {
        # A test's QPC frequency overwritten by the machine's: on Windows a known
        # 200 ms wait reads 20 ms, on Linux there is no frequency at all.
        "label": "driverwait: a session start overwrites a supplied QPC frequency",
        "file": "beantester/driverwait.py",
        "old": ("        if self.freq is None:\n"
                "            self.freq = self._stamp_frequency()\n"),
        "new": "        self.freq = self._stamp_frequency()\n",
        "test": "test_the_capture_loop_actually_takes_the_sample",
    },
    # -- capture_backend: the ONE place that picks the platform's driver ----------
    # Every test behind these runs on a stand-in pydivert, so no mutation here can
    # reach this machine's real driver (test_capture_backend.py's docstring).
    {
        "label": "capture_backend: Windows opens a filter other than the session's",
        "file": "beantester/capture_backend.py",
        "old": "        divert = pydivert.WinDivert(filt)\n",
        "new": "        divert = pydivert.WinDivert(\"false\")\n",
        "test": "test_the_windows_backend_builds_windivert_with_the_filter_then_marks_the_driver",
    },
    {
        "label": "capture_backend: Windows skips the driver-used marker",
        "file": "beantester/capture_backend.py",
        "old": "        driver.mark_driver_used()\n",
        "new": "        pass\n",
        "test": "test_the_windows_backend_builds_windivert_with_the_filter_then_marks_the_driver",
    },
    {
        "label": "capture_backend: Windows offers no SOCKET event source",
        "file": "beantester/capture_backend.py",
        "old": "        return windivert_socket_source\n",
        "new": "        return None\n",
        "test": "test_the_windows_event_source_is_the_windivert_socket_layer",
    },
    {
        "label": "capture_backend: an empty filter is put to WinDivert's parser",
        "file": "beantester/capture_backend.py",
        "old": "        direction.\n        \"\"\"\n        if not text:\n            return False\n",
        "new": "        direction.\n        \"\"\"\n",
        "test": "test_the_windows_filter_check_asks_windivert_and_never_guesses",
    },
    {
        "label": "capture_backend: an empty filter is put to eBPFDivert's compiler",
        "file": "beantester/capture_backend.py",
        "old": "        libebpfdivert - no handle and no root needed.\n        \"\"\"\n        if not text:\n            return False\n",
        "new": "        libebpfdivert - no handle and no root needed.\n        \"\"\"\n",
        "test": "test_the_linux_filter_check_asks_ebpfdivert_and_never_guesses",
    },
    {
        "label": "capture_backend: the Windows stamp clock is not QPC",
        "file": "beantester/capture_backend.py",
        "old": "        return winenv.qpc_now()\n",
        "new": "        return 0\n",
        "test": "test_the_windows_clock_is_the_qpc_winenv_reads",
    },
    {
        "label": "engine: the capture handle is built without asking the backend",
        "file": "beantester/engine.py",
        "old": "            divert = capture_backend.current().open_network(filt)\n",
        "new": "            divert = capture_backend._WINDIVERT.open_network(filt)\n",
        "test": "test_the_engine_opens_its_capture_through_the_backend",
    },
    {
        "label": "engine: the SOCKET event source is chosen without asking the backend",
        "file": "beantester/engine.py",
        "old": "            factory = capture_backend.current().socket_source_factory()\n",
        "new": "            factory = capture_backend._WINDIVERT.socket_source_factory()\n",
        "test": "test_the_engine_takes_its_event_source_from_the_backend",
    },
    {
        "label": "filters: the filter compile check stops asking the backend",
        "file": "beantester/filters.py",
        "old": "    return current().filter_compiles(text)\n",
        "new": "    return False\n",
        "test": "test_the_filter_check_is_the_backends",
    },
    # -- the Linux backend (eBPFDivert) and what it changed around it ------------
    {
        "label": "capture_backend: Linux opens with an interface list (drops loopback)",
        "file": "beantester/capture_backend.py",
        "old": "        return pydivert.EBPFDivert(filt)\n",
        "new": "        return pydivert.EBPFDivert(filt, interfaces=[\"lo\"])\n",
        "test": "test_linux_opens_ebpfdivert_with_the_filter_and_nothing_else",
    },
    {
        "label": "capture_backend: Linux listens to SOCKET events that carry no port",
        "file": "beantester/capture_backend.py",
        "old": ("        only through the poller); polling alone, for its first exchange only.\n"
                "        \"\"\"\n        return None\n"),
        "new": ("        only through the poller); polling alone, for its first exchange only.\n"
                "        \"\"\"\n        from .socketwatch import windivert_socket_source\n"
                "        return windivert_socket_source\n"),
        "test": "test_linux_polls_the_socket_table_instead_of_the_socket_events",
    },
    {
        "label": "capture_backend: Linux says every filter compiles",
        "file": "beantester/capture_backend.py",
        "old": "            return bool(EBPFDivert.check_filter(text)[0])\n",
        "new": "            return True\n",
        "test": "test_the_linux_filter_check_asks_ebpfdivert_and_never_guesses",
    },
    {
        "label": "capture_backend: the Linux stamp clock runs at the wrong rate",
        "file": "beantester/capture_backend.py",
        "old": "        return 1_000_000_000\n",
        "new": "        return 10_000_000\n",
        "test": "test_the_linux_clock_is_clock_monotonic_in_nanoseconds",
    },
    {
        "label": "capture_backend: Linux swaps let-past and dropped",
        "file": "beantester/capture_backend.py",
        "old": ("        return {\"bypassed\": int(counts.get(\"ringbuf_full\", 0)),\n"
                "                \"dropped\": int(counts.get(\"queue_full\", 0))}\n"),
        "new": ("        return {\"bypassed\": int(counts.get(\"queue_full\", 0)),\n"
                "                \"dropped\": int(counts.get(\"ringbuf_full\", 0))}\n"),
        "test": "test_only_the_linux_driver_counts_what_it_let_past_or_dropped",
    },
    {
        "label": "capture_backend: Linux never reads EPERM as missing rights",
        "file": "beantester/capture_backend.py",
        "old": "        return _euid() != 0 or _root_without_rights()\n",
        "new": "        return False\n",
        "test": "test_linux_answers_an_unprivileged_open_with_permission",
    },
    {
        "label": "capture_backend: root refused by the kernel is told to use sudo",
        "file": "beantester/capture_backend.py",
        "old": "        return _euid() != 0 or _root_without_rights()\n",
        "new": "        return True\n",
        "test": "test_only_linux_reads_an_open_failure_as_missing_rights",
    },
    {
        "label": "capture_backend: root refused by the kernel gets the sudo hint",
        "file": "beantester/capture_backend.py",
        "old": "        if code in _REFUSED and _euid() == 0:\n",
        "new": "        if False:\n",
        "test": "test_only_linux_reads_an_open_failure_as_missing_rights",
    },
    {
        "label": "capture_backend: doctor calls any kernel new enough",
        "file": "beantester/capture_backend.py",
        "old": "            new_enough = (major, minor) >= (5, 10)\n",
        "new": "            new_enough = True\n",
        "test": "test_the_linux_doctor_rows_say_what_is_missing_and_fail_what_stops_a_capture",
    },
    {
        # MEASURED before: the Diagnostics tab said "Nothing here stops a session from
        # starting" under "a capture needs sudo" (owner, 2026-10-20: fail as Windows).
        "label": "capture_backend: doctor calls a process without rights only a warning",
        "file": "beantester/capture_backend.py",
        "old": "    return (\"privileges\", \"fail\", \"not root, and without CAP_BPF,",
        "new": "    return (\"privileges\", \"warn\", \"not root, and without CAP_BPF,",
        "test": "test_the_linux_doctor_rows_say_what_is_missing_and_fail_what_stops_a_capture",
    },
    {
        "label": "capture_backend: Linux gets the WinDivert backend",
        "file": "beantester/capture_backend.py",
        "old": "    return _EBPFDIVERT if platform.startswith(\"linux\") else _WINDIVERT\n",
        "new": "    return _WINDIVERT\n",
        "test": "test_linux_gets_the_ebpfdivert_backend",
    },
    {
        # MEASURED 2026-10-20: unregister() after a SIGKILL changed nothing (2.6 s
        # either way), so Linux has no cleanup to offer - and must not say "Windows only".
        "label": "cleanup: Linux says the cleanup works on Windows only",
        "file": "beantester/capture_backend.py",
        "old": "    CLEANUP_BLOCKER = \"tools.diagnostics.clean_linux\"\n",
        "new": "    CLEANUP_BLOCKER = \"tools.diagnostics.clean_windows_only\"\n",
        "test": "test_why_the_driver_cannot_be_cleaned_up_from_here",
    },
    # -- what an overloaded driver did, in the statistics (Linux stage 2a) ----------- #
    {
        # MEASURED on Linux: told to drop everything, a session said 100% while a
        # third of the traffic went around the tool.
        "label": "overload: the driver's counters never reach the statistics",
        "file": "beantester/engine.py",
        "old": "        if capture_backend.current().counts_overload:\n",
        "new": "        if False:\n",
        "test": "test_the_drivers_counters_reach_the_statistics_only_where_it_counts",
    },
    {
        # Windows' snapshot is its CSV header and its JSON counters: two new keys
        # there would rotate every stats CSV and change a frozen schema.
        "label": "overload: every platform's snapshot grows the driver's counters",
        "file": "beantester/engine.py",
        "old": "        if capture_backend.current().counts_overload:\n",
        "new": "        if True:\n",
        "test": "test_the_drivers_counters_reach_the_statistics_only_where_it_counts",
    },
    {
        "label": "overload: the Statistics grid leaves the driver's counters out",
        "file": "beantester/gui/pages/stats.py",
        "old": "    return CELLS + (OVERLOAD_CELLS if capture_backend.current().counts_overload else ())\n",
        "new": "    return CELLS\n",
        "test": "test_a_linux_window_shows_what_the_driver_let_past_or_dropped",
    },
    {
        "label": "overload: the banner stays quiet while packets go around the tool",
        "file": "beantester/gui/app.py",
        "old": "                       (\"kernel_bypassed\", \"warn.ebpf_bypassed\"),\n",
        "new": "",
        "test": "test_a_linux_window_shows_what_the_driver_let_past_or_dropped",
    },
    {
        "label": "overload: the repro report leaves the driver's counters out",
        "file": "beantester/repro.py",
        "old": "        if key in stats:\n            metrics[key] = stats[key]\n",
        "new": "        if False:\n            metrics[key] = stats[key]\n",
        "test": "test_the_drivers_counters_reach_the_statistics_only_where_it_counts",
    },
    # -- the window asks the backend about rights (Linux stage 2a, 2026-10-20) ------- #
    {
        # MEASURED before: a Linux window logged "capture works only on Windows"
        # over a session that was running.
        "label": "gui rights: the startup note goes back to assuming Windows",
        "file": "beantester/gui/app.py",
        "old": "        note = capture_backend.current().startup_note(self._is_admin)\n",
        "new": "        note = \"log.note_windows\"\n",
        "test": "test_a_linux_window_says_what_capturing_needs_and_the_advice_that_fits",
    },
    {
        "label": "gui rights: the red line keeps the Windows words everywhere",
        "file": "beantester/gui/banners.py",
        "old": "        app.admin_warning.config(text=T(capture_backend.current().rights_banner()))\n",
        "new": "        app.admin_warning.config(text=T(\"warn.not_admin\"))\n",
        "test": "test_a_linux_window_says_what_capturing_needs_and_the_advice_that_fits",
    },
    {
        "label": "gui rights: the window assumes it may capture",
        "file": "beantester/gui/app.py",
        "old": "            return capture_backend.current().has_capture_rights()\n",
        "new": "            return True\n",
        "test": "test_a_linux_window_says_what_capturing_needs_and_the_advice_that_fits",
    },
    {
        "label": "capture_backend: Linux says any process may capture",
        "file": "beantester/capture_backend.py",
        "old": "        return _rights(_euid(), \"/\", None) is not None\n",
        "new": "        return True\n",
        "test": "test_the_linux_backend_reads_rights_the_way_the_doctor_row_does",
    },
    {
        "label": "capture_backend: some of the capabilities are enough",
        "file": "beantester/capture_backend.py",
        "old": "        if caps & needed == needed:\n",
        "new": "        if caps & needed:\n",
        "test": "test_the_linux_backend_reads_rights_the_way_the_doctor_row_does",
    },
    {
        # MEASURED 2026-11-03: without CAP_PERFMON the open is refused (EACCES) - the
        # three capabilities the row named before.
        "label": "capture_backend: a capture is allowed without CAP_PERFMON",
        "file": "beantester/capture_backend.py",
        "old": "_CAPTURE_RIGHTS = ((_SENDS | (1 << _CAP_BPF) | (1 << _CAP_PERFMON),\n",
        "new": "_CAPTURE_RIGHTS = ((_SENDS | (1 << _CAP_BPF),\n",
        "test": "test_the_linux_backend_reads_rights_the_way_the_doctor_row_does",
    },
    {
        # MEASURED 2026-11-03: without CAP_NET_RAW the open succeeds and no packet goes back.
        "label": "capture_backend: a capture is allowed without CAP_NET_RAW",
        "file": "beantester/capture_backend.py",
        "old": "_SENDS = (1 << _CAP_NET_ADMIN) | (1 << _CAP_NET_RAW)\n",
        "new": "_SENDS = (1 << _CAP_NET_ADMIN)\n",
        "test": "test_the_linux_backend_reads_rights_the_way_the_doctor_row_does",
    },
    {
        "label": "capture_backend: root is named by its capabilities, not as root",
        "file": "beantester/capture_backend.py",
        "old": "            return \"root\" if euid == 0 else names\n",
        "new": "            return names\n",
        "test": "test_the_linux_backend_reads_rights_the_way_the_doctor_row_does",
    },
    {
        "label": "capture_backend: root without the capabilities is told it is not root",
        "file": "beantester/capture_backend.py",
        "old": "        return \"warn.ebpf_root_without_caps\" if _euid() == 0 else \"warn.ebpf_not_root\"\n",
        "new": "        return \"warn.ebpf_not_root\"\n",
        "test": "test_the_linux_backend_reads_rights_the_way_the_doctor_row_does",
    },
    {
        "label": "capture_backend: a container's root is told about the kernel's policy",
        "file": "beantester/capture_backend.py",
        "old": ("            return cls.ROOT_WITHOUT_RIGHTS_HINT if _root_without_rights() "
                "else cls.ROOT_REFUSED_HINT\n"),
        "new": "            return cls.ROOT_REFUSED_HINT\n",
        "test": "test_only_linux_reads_an_open_failure_as_missing_rights",
    },
    {
        # A firewall rule that drops what this program sends answers EPERM too.
        "label": "capture_backend: every refused send stops the session",
        "file": "beantester/capture_backend.py",
        "old": "        return \"\" if _capabilities(\"/\", None) & (1 << _CAP_NET_RAW) else cls.SEND_REFUSED_HINT\n",
        "new": "        return cls.SEND_REFUSED_HINT\n",
        "test": "test_linux_stops_only_for_a_send_it_knows_will_be_refused_for_good",
    },
    {
        "label": "engine: a send refused for good leaves the session holding its traffic",
        "file": "beantester/engine.py",
        "old": "        if refused:\n",
        "new": "        if False:\n",
        "test": "test_a_send_refused_for_good_stops_the_session_and_says_why",
    },
    {
        "label": "engine: a send refused for good is not recorded as a missing right",
        "file": "beantester/engine.py",
        "old": "session=session, rights_missing=True)",
        "new": "session=session)",
        "test": "test_a_send_refused_for_good_stops_the_session_and_says_why",
    },
    {
        "label": "engine: a new session keeps the last one's missing right",
        "file": "beantester/engine.py",
        "old": "            self.fault = None\n            self.fault_rights_missing = False\n",
        "new": "            self.fault = None\n",
        "test": "test_a_send_refused_for_good_stops_the_session_and_says_why",
    },
    {
        # The exit 7 names: a job tells a missing right from a driver that broke.
        "label": "cli: a session stopped for a missing right exits RUNTIME again",
        "file": "beantester/cli.py",
        "old": "        code = exitcodes.PERMISSION if engine.fault_rights_missing else exitcodes.RUNTIME\n",
        "new": "        code = exitcodes.RUNTIME\n",
        "test": "test_a_session_the_system_will_not_let_put_packets_back_exits_permission",
    },
    {
        "label": "cli: every session fault exits PERMISSION",
        "file": "beantester/cli.py",
        "old": "        code = exitcodes.PERMISSION if engine.fault_rights_missing else exitcodes.RUNTIME\n",
        "new": "        code = exitcodes.PERMISSION\n",
        "test": "test_a_session_the_system_will_not_let_put_packets_back_exits_permission",
    },
    {
        # Root a container started without the capabilities lacks a right for certain.
        "label": "capture_backend: a container's root refused at the open exits RUNTIME again",
        "file": "beantester/capture_backend.py",
        "old": "        return _euid() != 0 or _root_without_rights()\n",
        "new": "        return _euid() != 0\n",
        "test": "test_only_linux_reads_an_open_failure_as_missing_rights",
    },
    {
        # Without CAP_NET_RAW alone START works: "cannot start" promises the wrong thing.
        "label": "capture_backend: the doctor's root row says START fails, and no more",
        "file": "beantester/capture_backend.py",
        "old": "\"a capture session cannot run: START fails, or the \"",
        "new": "\"a capture session cannot start \"",
        "test": "test_the_linux_doctor_rows_say_what_is_missing_and_fail_what_stops_a_capture",
    },
    {
        "label": "capture_backend: an unelevated Windows window is not told to elevate",
        "file": "beantester/capture_backend.py",
        "old": "        return None if has_rights else \"log.note_admin\"\n",
        "new": "        return None\n",
        "test": "test_the_windows_backend_asks_the_window_s_rights_questions_as_the_window_did",
    },
    {
        # The window decides what an unreadable token means; swallowed here, it would
        # turn into "not elevated" - a banner on a window that may well be elevated.
        "label": "capture_backend: an unreadable Windows token reads as not elevated",
        "file": "beantester/capture_backend.py",
        "old": "        import ctypes\n        return bool(ctypes.windll.shell32.IsUserAnAdmin())\n",
        "new": "        import ctypes\n        try:\n            return bool(ctypes.windll.shell32.IsUserAnAdmin())\n"
               "        except Exception:\n            return False\n",
        "test": "test_the_windows_backend_asks_the_window_s_rights_questions_as_the_window_did",
    },
    {
        "label": "cli: an EPERM open on Linux stays a RUNTIME failure",
        "file": "beantester/cli.py",
        "old": "        if backend.is_permission_error(e):\n",
        "new": "        if False:\n",
        "test": "test_linux_answers_an_unprivileged_open_with_permission",
    },
    {
        "label": "driverwait: an overloaded driver is never said",
        "file": "beantester/driverwait.py",
        "old": "            if grew and now - self._overflow_warned >= WARN_S:\n",
        "new": "            if False:\n",
        "test": "test_an_overloaded_driver_is_said_once_per_window_and_totalled_at_stop",
    },
    {
        "label": "driverwait: the overload is said on every tick",
        "file": "beantester/driverwait.py",
        "old": "            if grew and now - self._overflow_warned >= WARN_S:\n",
        "new": "            if grew:\n",
        "test": "test_an_overloaded_driver_is_said_once_per_window_and_totalled_at_stop",
    },
    {
        "label": "driverwait: STOP never says the overload totals",
        "file": "beantester/driverwait.py",
        "old": "        if self.bypassed or self.dropped:\n",
        "new": "        if False:\n",
        "test": "test_an_overloaded_driver_is_said_once_per_window_and_totalled_at_stop",
    },
    {
        "label": "driverwait: a stats reset forgets the driver's last reading",
        "file": "beantester/driverwait.py",
        "old": "        self._overflow_base = self._overflow_last\n",
        "new": "        self._overflow_base = None\n",
        "test": "test_a_stats_reset_counts_from_the_drivers_last_reading_not_from_zero",
    },
    {
        "label": "engine: the watchdog never asks the driver's overload counters",
        "file": "beantester/engine.py",
        "old": "            self._driver_wait.watch_overflow(\n",
        "new": "            (lambda *_a: None)(\n",
        "test": "test_the_engine_watches_the_drivers_counters_and_says_its_own_words",
    },
    {
        # Fail-open: a counter read that hangs in the driver library must not hold the
        # user's packets - STOP closes the handle after GUARD_S whatever the read does.
        "label": "engine: STOP waits without a limit for the watchdog's counter read",
        "file": "beantester/engine.py",
        "old": "            guarded = self.guard.acquire(timeout=wait_s)\n",
        "new": "            guarded = self.guard.acquire()\n",
        "test": "test_stop_closes_the_handle_after_a_counter_read_in_flight_not_during_it",
    },
    {
        "label": "engine: STOP leaves out the overload totals",
        "file": "beantester/engine.py",
        "old": "        self._driver_wait.say_overflow_total()   # said only when there were any\n",
        "new": "        pass\n",
        "test": "test_the_engine_watches_the_drivers_counters_and_says_its_own_words",
    },
    {
        "label": "engine: the START queue line names WinDivert on every platform",
        "file": "beantester/engine.py",
        "old": "                self.log(T(capture_backend.current().text(\"driver_queue\"), n=q[\"queue_len\"],\n",
        "new": "                self.log(T(\"log.driver_queue\", n=q[\"queue_len\"],\n",
        "test": "test_the_engine_watches_the_drivers_counters_and_says_its_own_words",
    },
    {
        "label": "linux smoke: the latency judge passes a session that added nothing",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "    if m[\"during\"] is not None and not 0.9 * added <= m[\"during\"] <= added + 100:\n",
        "new": "    if False:\n",
        "test": "test_every_broken_latency_session_is_named",
    },
    {
        "label": "linux smoke: --require lets a machine that cannot run it pass",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "        return 1 if args.require else 0\n",
        "new": "        return 0\n",
        "test": "test_a_machine_that_cannot_run_it_skips_and_ci_turns_that_into_a_failure",
    },
    {
        "label": "driverwait: the stamp frequency is not the backend's",
        "file": "beantester/driverwait.py",
        "old": "        self._stamp_frequency = backend.stamp_frequency\n",
        "new": "        self._stamp_frequency = lambda: None\n",
        "test": "test_the_driver_wait_reads_the_backends_clock",
    },
    {
        # The measurement exists and the packet path never reaches it.
        "label": "engine: the capture loop never samples the driver wait",
        "file": "beantester/engine.py",
        "old": "                wait.sample(packet, now)\n",
        "new": "                pass\n",
        "test": "test_the_capture_loop_actually_takes_the_sample",
    },
    {
        # The peak is measured and never reaches the stats, the CSV or the report.
        "label": "engine: the stats leave out the driver-wait peak",
        "file": "beantester/engine.py",
        "old": "        s[\"driver_wait_peak_ms\"] = self._driver_wait.peak_ms\n",
        "new": "",
        "test": "test_the_wait_inside_the_driver_is_measured_and_kept",
    },
    {
        # The first session's worst moment handed to every later one.
        "label": "engine: a stats reset keeps the driver-wait peak",
        "file": "beantester/engine.py",
        "old": "        self._driver_wait.reset()\n",
        "new": "",
        "test": "test_a_stats_reset_starts_a_new_driver_wait_window",
    },
    # -- the start order (external review P1-5) ------------------------------------ #
    {
        # The socket watcher and the target resolve back in the gap between the
        # open and the capture thread, holding every matching packet.
        "label": "engine: the slow start work runs after the handle opens again",
        "file": "beantester/engine.py",
        "old": ("            socket_error = self._start_socketwatch(real_windivert, socket_source)\n"
                "            self._bind_targeting()\n"
                "            if hasattr(self._divert, \"open\"):\n"
                "                self._open_with_retry(self._divert.open)\n"),
        "new": ("            if hasattr(self._divert, \"open\"):\n"
                "                self._open_with_retry(self._divert.open)\n"
                "            socket_error = self._start_socketwatch(real_windivert, socket_source)\n"
                "            self._bind_targeting()\n"),
        "test": "test_the_slow_part_of_a_start_runs_before_the_handle_opens",
    },
    {
        # The NETWORK handle refuses and the socket watcher opened before it sniffs on.
        "label": "engine: a handle that will not open leaves the socket watcher running",
        "file": "beantester/engine.py",
        "old": ("            self._divert = None\n"
                "            self._stop_socketwatch()\n"
                "            raise\n"),
        "new": ("            self._divert = None\n"
                "            raise\n"),
        "test": "test_a_handle_that_will_not_open_leaves_no_socket_watcher_behind",
    },
    {
        # D-35: the SOCKET half of a start that fails anyway is a crash record.
        "label": "engine: a socket handle failure is recorded before the start opens",
        "file": "beantester/engine.py",
        "old": ("            self._socketwatch = None\n"
                "            return exc\n"),
        "new": ("            self._socketwatch = None\n"
                "            crashlog.note(exc, \"engine.socketwatch.start\")\n"
                "            return None\n"),
        "test": "test_a_socket_handle_failure_is_recorded_only_for_a_start_that_opened",
    },
    {
        # D-35: a SOCKET handle that failed alone is no longer recorded at all.
        "label": "engine: a socket handle that failed alone is not recorded",
        "file": "beantester/engine.py",
        "old": "                crashlog.note(socket_error, \"engine.socketwatch.start\")\n",
        "new": "                pass\n",
        "test": "test_a_socket_handle_failure_is_recorded_only_for_a_start_that_opened",
    },
    {
        # P1-5 after review: the SOCKET record written again before the capture
        # thread reads - a file write and the GUI's context while nothing drains.
        "label": "engine: a socket handle failure is recorded before the capture reads",
        "file": "beantester/engine.py",
        "old": ("            self._driver_wait.begin()\n"
                "            self._t_cap.start()\n"
                "            self._t_inj.start()\n"
                "            if socket_error is not None:\n"),
        "new": ("            if socket_error is not None:\n"
                "                crashlog.note(socket_error, \"engine.socketwatch.start\")\n"
                "            self._driver_wait.begin()\n"
                "            self._t_cap.start()\n"
                "            self._t_inj.start()\n"
                "            if False:\n"),
        "test": "test_a_socket_handle_failure_is_recorded_only_for_a_start_that_opened",
    },
    {
        # A watcher whose thread would not start is dropped with its handle open.
        "label": "engine: a socket watcher that cannot start keeps its handle open",
        "file": "beantester/engine.py",
        "old": ("            watcher.stop()\n"
                "            self._socketwatch = None\n"
                "            return exc\n"),
        "new": ("            self._socketwatch = None\n"
                "            return exc\n"),
        "test": "test_a_socket_watcher_that_cannot_start_its_thread_closes_its_handle",
    },
    {
        # The SOCKET handle, now first, meets an unloading driver without waiting.
        "label": "engine: the socket handle does not wait for an unloading driver",
        "file": "beantester/engine.py",
        "old": "            self._open_with_retry(watcher.start)\n",
        "new": "            watcher.start()\n",
        "test": "test_a_socket_handle_waits_for_an_unloading_driver_too",
    },
    {
        # A step between the open and the try again: its exception escapes with
        # the session "running" and the handle open.
        "label": "engine: a step right after the open escapes the try that stops a start",
        "file": "beantester/engine.py",
        "old": "        session = self._session = _Session(divert, stuck)\n",
        "new": ("        session = self._session = _Session(divert, stuck)\n"
                "        self._fine_timers = winenv.request_fine_timers()\n"),
        "test": "test_a_failure_right_after_the_handle_opens_still_closes_it",
    },
    {
        # The start line said again before the capture thread exists: a log that
        # blocks on it holds all the filtered traffic.
        "label": "engine: the start line is said before the capture thread reads",
        "file": "beantester/engine.py",
        "old": ("            self._driver_wait.begin()\n"
                "            self._t_cap.start()\n"),
        "new": ("            self.log(f\"{T('log.start_filter')}: {filt}  "
                "(seed={self._effective_seed})\")\n"
                "            self._driver_wait.begin()\n"
                "            self._t_cap.start()\n"),
        "test": "test_a_start_line_held_by_the_log_does_not_hold_the_traffic",
    },
    {
        # The packet queued while the start still resolved its target is sampled,
        # and the start's wait becomes the peak and a false warning.
        "label": "driverwait: the start's own wait counts as a driver wait",
        "file": "beantester/driverwait.py",
        "old": "        if not stamp or not freq or stamp < self.floor:\n",
        "new": "        if not stamp or not freq:\n",
        "test": "test_a_packet_queued_before_the_capture_thread_started_is_not_a_driver_wait",
    },
    {
        # P2-10(a): the owner of a late port the walk never saw is dropped unjudged,
        # and its connection waits for the next rebuild.
        "label": "targeting: a pid the walk never saw is dropped unjudged",
        "file": "beantester/targeting.py",
        "old": ("                unseen = frozenset(owner for owner in self._late_owners.values()\n"
                "                                   if owner not in seen)\n"),
        "new": "                unseen = frozenset()\n",
        "test": "test_a_target_with_no_socket_at_the_walk_is_judged_again_when_it_opens_one",
    },
    {
        # P2-10(a): a late owner the walk saw and ruled out is queued to be judged again.
        "label": "targeting: a pid the walk ruled out is queued again",
        "file": "beantester/targeting.py",
        "old": "                                   if owner not in seen)\n",
        "new": "                                   if owner not in pids)\n",
        "test": "test_a_target_with_no_socket_at_the_walk_is_judged_again_when_it_opens_one",
    },
    {
        # P2-10(a): what the walk queued waits for a bell that some packet rings.
        "label": "targeting: the resolver is not rung for what the walk queued",
        "file": "beantester/targeting.py",
        "old": ("            if pending and wake is not None:\n"
                "                wake()\n"),
        "new": "",
        "test": "test_a_target_with_no_socket_at_the_walk_is_judged_again_when_it_opens_one",
    },
    {
        # P2-10(b): the walk empties the whole queue, judged or not.
        "label": "targeting: the walk empties a queue it did not judge",
        "file": "beantester/targeting.py",
        "old": "                pending = (self._pending_pids - seen) | unseen\n",
        "new": "                pending = unseen\n",
        "test": "test_a_new_process_announced_while_a_walk_runs_is_still_judged",
    },
    {
        # P2-10: what a walk queues grows the queue past its ceiling.
        "label": "targeting: a walk pushes the queue past its ceiling",
        "file": "beantester/targeting.py",
        "old": "                    pending = frozenset(keep + rest)\n",
        "new": "                    pending = pending\n",
        "test": "test_the_pending_queue_cannot_grow_without_a_bound",
    },
    {
        # P2-10 after review: the cap cuts in set order and drops the owners the
        # walk queued - the ones P2-10 exists to rescue.
        "label": "targeting: a full queue drops the owners the walk queued",
        "file": "beantester/targeting.py",
        "old": "                    pending = frozenset(keep + rest)\n",
        "new": "                    pending = frozenset(list(pending)[:self.MAX_PENDING_PIDS])\n",
        "test": "test_the_pending_queue_cannot_grow_without_a_bound",
    },
    {
        # P2-10(b): a pid the walk judged stays queued and is judged twice.
        "label": "targeting: a pid the walk judged stays queued",
        "file": "beantester/targeting.py",
        "old": "                pending = (self._pending_pids - seen) | unseen\n",
        "new": "                pending = self._pending_pids | unseen\n",
        "test": "test_a_new_process_announced_while_a_walk_runs_is_still_judged",
    },
    {
        # P3-20: a walk that reads self.table at every step mixes two tables.
        "label": "targeting: a walk reads names from a table swapped under it",
        "file": "beantester/targeting.py",
        "old": ("                name = table.name_of(pid)\n"
                "                if self._pid_matches(pid, name, table):\n"
                "                    matched.add(pid)"),
        "new": ("                name = self.table.name_of(pid)\n"
                "                if self._pid_matches(pid, name, table):\n"
                "                    matched.add(pid)"),
        "test": "test_a_table_swap_does_not_wait_for_a_walk_nor_change_the_one_under_way",
    },
    {
        # P3-20: the swap under the walk's lock - STOP waits for a walk in flight.
        "label": "targeting: a table swap waits for the walk under way",
        "file": "beantester/targeting.py",
        "old": ("        on the table it started with.\n"
                "        \"\"\"\n"
                "        self.table = table if table is not None else portmap.default_table()\n"),
        "new": ("        on the table it started with.\n"
                "        \"\"\"\n"
                "        with self._lock:\n"
                "            self.table = table if table is not None else portmap.default_table()\n"),
        "test": "test_a_table_swap_does_not_wait_for_a_walk_nor_change_the_one_under_way",
    },
    {
        # P3-20: targeting stays on the session's stopped socket map after STOP.
        "label": "engine: targeting stays on the stopped socket watcher",
        "file": "beantester/engine.py",
        "old": ("            with self._target_lock:\n"
                "                if self._targeting is not None:\n"
                "                    self._targeting.set_table(self._ports)\n"
                "            watcher.stop()\n"),
        "new": "            watcher.stop()\n",
        "test": "test_between_sessions_the_target_resolves_against_the_poller",
    },
    {
        # P3-19: a failed refresh dates the OLD map as freshly collected.
        "label": "portmap: a failed refresh dates the old map as new",
        "file": "beantester/portmap.py",
        "old": "                self._tried = now                    # do not hammer a broken lookup\n",
        "new": "                self._last = self._tried = now\n",
        "test": "test_a_refresh_that_failed_does_not_make_the_old_map_look_new",
    },
    {
        # P3-19: a failed refresh no longer paces the next attempt.
        "label": "portmap: a failed refresh does not pace the next one",
        "file": "beantester/portmap.py",
        "old": "                self._tried = now                    # do not hammer a broken lookup\n",
        "new": "                pass\n",
        "test": "test_a_refresh_that_failed_does_not_make_the_old_map_look_new",
    },
    {
        # P3-19: refresh() paces by the last success again - a broken lookup is hammered.
        "label": "portmap: refresh paces by the last success",
        "file": "beantester/portmap.py",
        "old": "            if not force and (now - self._tried) < self.interval and self._ports:\n",
        "new": "            if not force and (now - self._last) < self.interval and self._ports:\n",
        "test": "test_a_refresh_that_failed_does_not_make_the_old_map_look_new",
    },
    {
        # P3-19: refresh_if_stale judges by the last success again.
        "label": "portmap: staleness is judged by the last success",
        "file": "beantester/portmap.py",
        "old": "        if (now - self._tried) >= limit or not self._ports:\n",
        "new": "        if (now - self._last) >= limit or not self._ports:\n",
        "test": "test_a_refresh_that_failed_does_not_make_the_old_map_look_new",
    },
    {
        # P2-9: a pid typed as a number follows the NUMBER to its next holder.
        "label": "targeting: a pid typed as a number matches whoever holds it now",
        "file": "beantester/targeting.py",
        "old": "        if created is None or created <= self._set_at + self.LITERAL_PID_SLACK_S:\n",
        "new": "        if True:\n",
        "test": "test_a_pid_typed_as_a_number_is_not_handed_to_its_next_holder",
    },
    {
        # P2-9, D-38 (T) kept after review: the moment is refreshed whenever the same
        # text is applied again - every Apply and every scenario step does that.
        "label": "engine: applying the same target again resets the moment it was set",
        "file": "beantester/engine.py",
        "old": "        # Pointing the RESOLVER at it is set_target's job (one place, one\n",
        "new": ("        current._set_at = time.time()\n"
                "        # Pointing the RESOLVER at it is set_target's job (one place, one\n"),
        "test": "test_applying_the_same_pid_again_does_not_hand_it_to_its_next_holder",
    },
    {
        # P2-9: "cannot tell" read as "somebody else" - the literal pid stops matching.
        "label": "targeting: an unknown start time makes a literal pid a stranger",
        "file": "beantester/targeting.py",
        "old": "        if created is None or created <= self._set_at + self.LITERAL_PID_SLACK_S:\n",
        "new": "        if created is not None and created <= self._set_at + self.LITERAL_PID_SLACK_S:\n",
        "test": "test_what_the_identity_check_leaves_as_it_was",
    },
    {
        # P2-9: judged against "now" - every running process is older than that.
        "label": "targeting: a literal pid is judged against now, not the moment it was set",
        "file": "beantester/targeting.py",
        "old": "        if created is None or created <= self._set_at + self.LITERAL_PID_SLACK_S:\n",
        "new": "        if created is None or created <= time.time() + self.LITERAL_PID_SLACK_S:\n",
        "test": "test_the_moment_a_target_was_set_is_read_once",
    },
    {
        # P2-9: no slack - two clocks read a moment apart disown the real target.
        "label": "targeting: a process started a moment after the target was set is a stranger",
        "file": "beantester/targeting.py",
        "old": "        if created is None or created <= self._set_at + self.LITERAL_PID_SLACK_S:\n",
        "new": "        if created is None or created <= self._set_at:\n",
        "test": "test_the_moment_a_target_was_set_is_read_once",
    },
    {
        # P2-9: `!1234` excludes the NUMBER, so the app's next process under it too.
        "label": "targeting: an exclusion by pid follows the number",
        "file": "beantester/targeting.py",
        "old": "        if self._excluded(own, name):\n",
        "new": "        if self._excluded(pid, name):\n",
        "test": "test_a_pid_excluded_by_number_stays_with_the_process_it_named",
    },
    {
        # P2-9: the next holder's CHILD is matched through its parent's number.
        "label": "targeting: an ancestor typed as a number is matched by the number",
        "file": "beantester/targeting.py",
        "old": "            if self._matches(self._as_named(ancestor_pid, table), ancestor_name):\n",
        "new": "            if self._matches(ancestor_pid, ancestor_name):\n",
        "test": "test_a_pid_typed_as_a_number_is_not_handed_to_its_next_holder",
    },
    {
        # P2-9: a range or a comparison is checked as if it named one process.
        "label": "targeting: every pid is checked as if typed as a number",
        "file": "beantester/targeting.py",
        "old": "        if pid not in self._literal_pids:\n",
        "new": "        if False:\n",
        "test": "test_what_the_identity_check_leaves_as_it_was",
    },
    {
        # P2-9: `!1234` is not known as a literal pid - its "!" hides the number.
        "label": "matchers: an excluded pid is not a literal pid",
        "file": "beantester/matchers.py",
        "old": "        bodies = (_split_negation(term.text)[1] for term in self.terms)\n",
        "new": "        bodies = (term.text for term in self.terms)\n",
        "test": "test_a_pid_written_as_a_bare_number_names_a_process",
    },
    {
        # P2-9: a new process under a dead parent's number is walked as its parent.
        "label": "portmap: the ancestor walk goes on past a younger parent",
        "file": "beantester/portmap.py",
        "old": "                    and parent_born - born >= _SAME_START_S):\n",
        "new": "                    and parent_born - born >= 1e18):\n",
        "test": "test_a_parent_younger_than_its_child_is_not_its_parent",
    },
    {
        # P2-9: "cannot tell" cuts the chain - Chrome's hardened children fall off.
        "label": "portmap: an unknown start time breaks the ancestor walk",
        "file": "beantester/portmap.py",
        "old": ("            if (parent_born is not None and born is not None\n"
                "                    and parent_born - born >= _SAME_START_S):\n"),
        "new": ("            if (parent_born is None or born is None\n"
                "                    or parent_born - born >= _SAME_START_S):\n"),
        "test": "test_a_parent_younger_than_its_child_is_not_its_parent",
    },
    {
        # P2-9: a stamp asked of the OS per ancestor (~5.7 ms a pid where denied).
        "label": "portmap: the ancestor walk asks the OS for every start time",
        "file": "beantester/portmap.py",
        "old": "            parent_born = self._stamp(current)\n",
        "new": "            parent_born = self.created_of(current)\n",
        "test": "test_a_parent_younger_than_its_child_is_not_its_parent",
    },
    {
        # P2-9: the cache's stamp for "no pid" raises - `ancestors(None)` with it.
        "label": "portmap: the cached stamp of no pid raises",
        "file": "beantester/portmap.py",
        "old": ("        \"\"\"The start time the cache holds for ``pid``. Never asks the OS.\"\"\"\n"
                "        if pid is None:\n"
                "            return None\n"),
        "new": "        \"\"\"The start time the cache holds for ``pid``. Never asks the OS.\"\"\"\n",
        "test": "test_a_parent_younger_than_its_child_is_not_its_parent",
    },
    {
        # P2-9: the snapshot writes over a verified entry and strips its stamp again.
        "label": "portmap: a snapshot overwrites a verified entry",
        "file": "beantester/portmap.py",
        "old": ("        if (old is None or old[2] is None or old[0].lower() != name.lower()\n"
                "                or _looks_recycled(created, old[2])):\n"),
        "new": "        if True:\n",
        "test": "test_a_snapshot_does_not_strip_a_verified_start_time",
    },
    {
        # P2-9: a verified entry survives a snapshot naming ANOTHER process.
        "label": "portmap: a snapshot keeps an entry under another name",
        "file": "beantester/portmap.py",
        "old": "        if (old is None or old[2] is None or old[0].lower() != name.lower()\n",
        "new": "        if (old is None or old[2] is None or False\n",
        "test": "test_a_snapshot_still_replaces_an_entry_about_another_process",
    },
    {
        # Performance review NOWE-1: a snapshot entry is never stamped.
        "label": "portmap: an entry with no start time is never given one",
        "file": "beantester/portmap.py",
        "old": ("            if entry[2] is None:\n"
                "                return self._stamped(pid, entry, now)\n"),
        "new": ("            if False:\n"
                "                return self._stamped(pid, entry, now)\n"),
        "test": "test_a_younger_parent_is_caught_after_a_snapshot_wrote_both_entries",
    },
    {
        # D-3 = B: one handle, never psutil behind it.
        "label": "portmap: a snapshot entry is stamped through psutil as well",
        "file": "beantester/portmap.py",
        "old": "        read = _native_process_info(pid)\n",
        "new": "        read = _process_info(pid)\n",
        "test": "test_a_snapshot_entry_that_will_not_open_keeps_what_the_snapshot_said",
    },
    {
        # "Cannot tell" is not "another process": a refusal keeps the entry.
        "label": "portmap: a snapshot entry that will not open is blanked",
        "file": "beantester/portmap.py",
        "old": ("        if read is None or read is _GONE:\n"
                "            return (entry[0], entry[1])\n"),
        "new": ("        if read is None or read is _GONE:\n"
                "            return (\"\", None)\n"),
        "test": "test_a_snapshot_entry_that_will_not_open_keeps_what_the_snapshot_said",
    },
    {
        # NOWE-1: the rule that tells "nobody holds it" from "it refuses".
        "label": "portmap: no refused OpenProcess is ever called gone",
        "file": "beantester/portmap.py",
        "old": "    return _GONE if pid > 0 and error == _ERROR_INVALID_PARAMETER else None\n",
        "new": "    return None\n",
        "test": "test_only_a_number_nobody_holds_is_called_gone",
    },
    {
        "label": "portmap: the idle process is called gone",
        "file": "beantester/portmap.py",
        "old": "    return _GONE if pid > 0 and error == _ERROR_INVALID_PARAMETER else None\n",
        "new": "    return _GONE if error == _ERROR_INVALID_PARAMETER else None\n",
        "test": "test_only_a_number_nobody_holds_is_called_gone",
    },
    {
        "label": "portmap: the handle read never asks why OpenProcess refused",
        "file": "beantester/portmap.py",
        "old": "        return _open_failure(int(pid), ctypes.get_last_error())\n",
        "new": "        return None\n",
        "test": "test_only_a_number_nobody_holds_is_called_gone",
    },
    {
        "label": "portmap: psutil is asked about a pid the kernel says is gone",
        "file": "beantester/portmap.py",
        "old": "    return resolved if resolved is not None else _psutil_process_info(pid)\n",
        "new": ("    return (resolved if resolved is not None and resolved is not _GONE\n"
                "            else _psutil_process_info(pid))\n"),
        "test": "test_only_a_number_nobody_holds_is_called_gone",
    },
    {
        "label": "portmap: a pid the kernel says is gone runs the whole-system snapshot",
        "file": "beantester/portmap.py",
        "old": "            return self._unresolved(pid, now, scan=resolved is None)\n",
        "new": "            return self._unresolved(pid, now, scan=True)\n",
        "test": "test_a_targeting_walk_asks_the_os_once_per_pid",
    },
    {
        # Performance review W-B1(a): one answer per pid per walk.
        "label": "portmap: a walk's block answers nothing from its memo",
        "file": "beantester/portmap.py",
        "old": "        answer = memo.get(pid)\n",
        "new": "        answer = None\n",
        "test": "test_a_targeting_walk_asks_the_os_once_per_pid",
    },
    {
        "label": "portmap: the walk's memo is shared by every thread",
        "file": "beantester/portmap.py",
        "old": "        self._pass = threading.local()\n",
        "new": "        self._pass = type(\"Shared\", (), {})()\n",
        "test": "test_one_lookup_per_pid_is_one_walk_on_one_thread",
    },
    {
        "label": "portmap: the walk's memo outlives its block",
        "file": "beantester/portmap.py",
        "old": ("        finally:\n"
                "            local.memo = None\n"),
        "new": ("        finally:\n"
                "            pass\n"),
        "test": "test_one_lookup_per_pid_is_one_walk_on_one_thread",
    },
    {
        "label": "portmap: a nested block throws the outer answers away",
        "file": "beantester/portmap.py",
        "old": ("        if getattr(local, \"memo\", None) is not None:\n"
                "            yield\n"
                "            return\n"),
        "new": "",
        "test": "test_one_lookup_per_pid_is_one_walk_on_one_thread",
    },
    {
        "label": "targeting: a rebuild walks without one lookup per pid",
        "file": "beantester/targeting.py",
        "old": ("        with portmap.lookup_scope(table):\n"
                "            for pid in candidates:\n"),
        "new": ("        with portmap.lookup_scope(None):\n"
                "            for pid in candidates:\n"),
        "test": "test_a_targeting_walk_asks_the_os_once_per_pid",
    },
    {
        "label": "socketwatch: the live map does not hand the walk's block on",
        "file": "beantester/socketwatch.py",
        "old": "        return portmap.lookup_scope(self._names)\n",
        "new": "        return portmap.lookup_scope(None)\n",
        "test": "test_a_walk_over_the_live_socket_map_asks_once_per_pid_too",
    },
    {
        # Performance review W-B4.
        "label": "portmap: warm_names goes through the same map again",
        "file": "beantester/portmap.py",
        "old": ("        if ports is self._warmed:\n"
                "            return\n"),
        "new": "",
        "test": "test_warm_names_does_not_go_through_the_same_map_twice",
    },
    {
        "label": "portmap: collected() copies the map again",
        "file": "beantester/portmap.py",
        "old": "            return self._ports, self._last\n",
        "new": "            return dict(self._ports), self._last\n",
        "test": "test_collected_hands_out_the_installed_map_not_a_copy",
    },
    {
        "label": "socketwatch: one walk handed over twice is two absences",
        "file": "beantester/socketwatch.py",
        "old": "            if collected_at <= self._reconciled_at:\n",
        "new": "            if collected_at < self._reconciled_at:\n",
        "test": "test_one_walk_handed_over_twice_is_one_absence_not_two",
    },
    {
        "label": "socketwatch: reconcile never records what it applied",
        "file": "beantester/socketwatch.py",
        "old": "            self._reconciled_at = collected_at\n",
        "new": "",
        "test": "test_an_older_walk_than_one_applied_changes_nothing",
    },
    {
        # Performance review W-B8.
        "label": "settings: an unchanged running target is rebuilt on every apply",
        "file": "beantester/settings.py",
        "old": "    if announce and not _kept_fresh(engine, targeting):\n",
        "new": "    if announce:\n",
        "test": "test_an_unchanged_target_is_left_to_the_running_resolver",
    },
    {
        "label": "resolver: the same target again wakes it",
        "file": "beantester/target_resolver.py",
        "old": ("        if targeting is not previous:\n"
                "            self._wake.set()\n"),
        "new": ("        if True:\n"
                "            self._wake.set()\n"),
        "test": "test_the_same_target_again_neither_wakes_nor_needs_a_rebuild",
    },
    {
        "label": "resolver: a stopped resolver claims to keep its target fresh",
        "file": "beantester/target_resolver.py",
        "old": "        return self.is_running() and self._targeting is targeting\n",
        "new": "        return self._targeting is targeting\n",
        "test": "test_the_same_target_again_neither_wakes_nor_needs_a_rebuild",
    },
    {
        # P2-9: a verified entry survives a start time that proves another process.
        "label": "portmap: a snapshot keeps an entry another start time disproves",
        "file": "beantester/portmap.py",
        "old": "                or _looks_recycled(created, old[2])):\n",
        "new": "                or False):\n",
        "test": "test_a_snapshot_still_replaces_an_entry_about_another_process",
    },
    {
        # P2-9: an entry nobody verified is no longer refreshed by a snapshot.
        "label": "portmap: a snapshot stops refreshing an unverified entry",
        "file": "beantester/portmap.py",
        "old": "        if (old is None or old[2] is None or old[0].lower() != name.lower()\n",
        "new": "        if (old is None or old[0].lower() != name.lower()\n",
        "test": "test_a_snapshot_still_replaces_an_entry_about_another_process",
    },
    {
        # P2-9: "Chrome.exe" and "chrome.exe" taken for two processes.
        "label": "portmap: a snapshot compares process names case by case",
        "file": "beantester/portmap.py",
        "old": "        if (old is None or old[2] is None or old[0].lower() != name.lower()\n",
        "new": "        if (old is None or old[2] is None or old[0] != name\n",
        "test": "test_a_snapshot_does_not_strip_a_verified_start_time",
    },
    {
        # P2-9: the cache is read without verifying - the previous holder's stamp.
        "label": "portmap: created_of answers without verifying the entry",
        "file": "beantester/portmap.py",
        "old": ("        self.info(pid)\n"
                "        created = self._stamp(pid)\n"),
        "new": "        created = self._stamp(pid)\n",
        "test": "test_created_of_answers_for_the_process_holding_the_number_now",
    },
    {
        # P2-9: an entry the snapshot wrote has no stamp, and nobody asks psutil.
        "label": "portmap: created_of gives up on an entry without a stamp",
        "file": "beantester/portmap.py",
        "old": "        return created if created is not None else _psutil_created(pid)\n",
        "new": "        return created\n",
        "test": "test_created_of_answers_for_the_process_holding_the_number_now",
    },
    {
        # P2-9: a real session resolves against the watcher, which keeps it back.
        "label": "socketwatch: the live map keeps start times to itself",
        "file": "beantester/socketwatch.py",
        "old": "        return created_of(pid) if created_of is not None else None\n",
        "new": "        return None\n",
        "test": "test_a_pid_typed_as_a_number_is_checked_through_the_live_map_too",
    },
    {
        # P2-8: one endpoint's CLOSE frees the port of a server still listening.
        "label": "socketwatch: every CLOSE frees the port again",
        "file": "beantester/socketwatch.py",
        "old": "                if self._ports.get(port) == pid and self._closed(port, pid, ev):\n",
        "new": "                if self._ports.get(port) == pid:\n",
        "test": "test_a_port_stays_its_owners_until_the_last_of_its_endpoints_closes",
    },
    {
        # P2-8: a listener opened before the watcher is never learnt from its ACCEPT.
        "label": "socketwatch: an event's parent endpoint is not counted",
        "file": "beantester/socketwatch.py",
        "old": ("        if ev.parent:\n"
                "            endpoints.add(ev.parent)\n"),
        "new": "        pass\n",
        "test": "test_a_port_stays_its_owners_until_the_last_of_its_endpoints_closes",
    },
    {
        # P2-8: a CLOSE ends ANY endpoint, as a count would - UDP's comes twice.
        "label": "socketwatch: endpoints are counted instead of named",
        "file": "beantester/socketwatch.py",
        "old": "        endpoints.discard(ev.endpoint)\n",
        "new": "        endpoints.pop()\n",
        "test": "test_a_port_stays_its_owners_until_the_last_of_its_endpoints_closes",
    },
    {
        # P2-8: the next owner's endpoints go on top of the previous owner's.
        "label": "socketwatch: the next owner inherits the previous owner's endpoints",
        "file": "beantester/socketwatch.py",
        "old": ("        if owner != pid:\n"
                "            endpoints = set()\n"),
        "new": ("        if owner is None:\n"
                "            endpoints = set()\n"),
        "test": "test_endpoints_of_the_previous_owner_do_not_hold_the_port_for_the_next",
    },
    {
        # P2-8: a port known from a snapshot only outlives every CLOSE.
        "label": "socketwatch: a port with no endpoint known outlives its CLOSE",
        "file": "beantester/socketwatch.py",
        "old": ("        if owner != pid:\n"
                "            return True\n"),
        "new": ("        if owner != pid:\n"
                "            return False\n"),
        "test": "test_a_port_with_no_endpoint_known_is_freed_by_any_close_as_before",
    },
    {
        # P2-8: the endpoints of a port the snapshots pruned stay for ever.
        "label": "socketwatch: a pruned port keeps its endpoints",
        "file": "beantester/socketwatch.py",
        "old": "                     if merged.get(port) != entry[0]]\n",
        "new": "                     if False]\n",
        "test": "test_a_port_the_snapshots_prune_forgets_its_endpoints",
    },
    {
        # P2-8 after review: a snapshot's new owner inherits the old owner's endpoints.
        "label": "socketwatch: a port a snapshot hands on keeps the old endpoints",
        "file": "beantester/socketwatch.py",
        "old": "                     if merged.get(port) != entry[0]]\n",
        "new": "                     if port not in merged]\n",
        "test": "test_a_port_a_snapshot_hands_to_another_pid_drops_the_old_endpoints",
    },
    {
        # P2-8 after review: ids whose CLOSE was missed pile up for a whole session.
        "label": "socketwatch: a port's endpoints grow without a bound",
        "file": "beantester/socketwatch.py",
        "old": ("        if len(endpoints) > self.MAX_ENDPOINTS_PER_PORT:\n"
                "            del self._endpoints[port]\n"),
        "new": "        pass\n",
        "test": "test_the_endpoints_kept_for_one_port_are_bounded",
    },
    {
        # P2-8: the empty endpoint set of a freed port stays behind.
        "label": "socketwatch: a freed port leaves its endpoint set behind",
        "file": "beantester/socketwatch.py",
        "old": ("        del self._endpoints[port]\n"
                "        return True\n"),
        "new": "        return True\n",
        "test": "test_a_port_stays_its_owners_until_the_last_of_its_endpoints_closes",
    },
    {
        # P3-21: a reader that dies mid-session does not say so.
        "label": "socketwatch: a reader that dies does not say so",
        "file": "beantester/socketwatch.py",
        "old": "                self._died = True\n",
        "new": "",
        "test": "test_a_dead_socket_reader_hands_targeting_back_to_the_poller",
    },
    {
        # P3-21, D-44: a reader's death is recorded once per PROCESS again.
        "label": "socketwatch: a reader's death is recorded once per process",
        "file": "beantester/socketwatch.py",
        "old": "                crashlog.note(exc, \"socketwatch.loop\")\n",
        "new": "                crashlog.once(\"socketwatch.loop\", exc)\n",
        "test": "test_stop_does_not_record_the_close_induced_error_as_a_crash",
    },
    {
        # P3-21: a dead socket map stays the session's - targeting waits for snapshots.
        "label": "engine: a dead socket watcher stays in the session",
        "file": "beantester/engine.py",
        "old": "                if watcher is not None and watcher.died:\n",
        "new": "                if False:\n",
        "test": "test_a_dead_socket_reader_hands_targeting_back_to_the_poller",
    },
    {
        # P3-21: a watchdog kept past its session retires the next session's watcher.
        "label": "engine: another session's watchdog retires the socket watcher",
        "file": "beantester/engine.py",
        "old": "        if session is not self._session or not self._stop_lock.acquire(blocking=False):\n",
        "new": "        if not self._stop_lock.acquire(blocking=False):\n",
        "test": "test_only_its_own_session_retires_a_dead_watcher_and_never_waits_for_a_stop",
    },
    {
        # P3-21: retiring waits for a STOP that holds the lock while joining this thread.
        "label": "engine: retiring a dead socket watcher waits for STOP",
        "file": "beantester/engine.py",
        "old": "        if session is not self._session or not self._stop_lock.acquire(blocking=False):\n",
        "new": "        if session is not self._session or not self._stop_lock.acquire():\n",
        "test": "test_only_its_own_session_retires_a_dead_watcher_and_never_waits_for_a_stop",
    },
    {
        # P3-21: a watcher that is not the session's any more is stopped anyway.
        "label": "engine: a socket watcher the session replaced is retired",
        "file": "beantester/engine.py",
        "old": "            if self._socketwatch is watcher:\n",
        "new": "            if True:\n",
        "test": "test_only_its_own_session_retires_a_dead_watcher_and_never_waits_for_a_stop",
    },
    {
        # P3-21, D-44: a SOCKET handle that failed alone is recorded once per PROCESS.
        "label": "engine: a socket handle failure is recorded once per process",
        "file": "beantester/engine.py",
        "old": "                crashlog.note(socket_error, \"engine.socketwatch.start\")\n",
        "new": "                crashlog.once(\"engine.socketwatch.start\", socket_error)\n",
        "test": "test_a_socket_handle_failure_is_recorded_in_every_session",
    },
    {
        # P3-22: the old copy of the whole port set per new socket of the target.
        "label": "targeting: every new socket of the target copies the whole port set",
        "file": "beantester/targeting.py",
        "old": "                self._ports.add(port)          # in place: see _ports in __init__\n",
        "new": "                self._ports = self._ports | {port}\n",
        "test": "test_a_new_socket_of_the_target_joins_the_port_set_without_copying_it",
    },
    {
        # P3-22: adoption copies the whole port set.
        "label": "targeting: adoption copies the whole port set",
        "file": "beantester/targeting.py",
        "old": "                self._ports.update(ports)\n",
        "new": "                self._ports = self._ports | ports\n",
        "test": "test_a_new_socket_of_the_target_joins_the_port_set_without_copying_it",
    },
    {
        # P3-22: iterating the target walks the set the watcher adds to.
        "label": "targeting: iterating the target walks the live port set",
        "file": "beantester/targeting.py",
        "old": "        return iter(self.ports())\n",
        "new": "        return iter(self._ports)\n",
        "test": "test_iterating_the_target_survives_a_socket_announced_meanwhile",
    },
    {
        # P3-22: a rebuild empties and refills the set a packet may be holding.
        "label": "targeting: a rebuild refills the port set in place",
        "file": "beantester/targeting.py",
        "old": "                self._ports = resolved\n",
        "new": "                self._ports.clear()\n                self._ports.update(resolved)\n",
        "test": "test_a_rebuild_never_changes_the_set_a_packet_may_be_holding",
    },
    {
        # D-46, kept after review: the old return value, but now the LIVE set.
        "label": "targeting: a rebuild hands out the live port set",
        "file": "beantester/targeting.py",
        "old": "            if pending and wake is not None:\n                wake()\n",
        "new": ("            if pending and wake is not None:\n                wake()\n"
                "            return self._ports\n"),
        "test": "test_what_a_rebuild_returns_cannot_change_the_target",
    },
    {
        # P2-11: a retry asks for exactly the size the table reported.
        "label": "portmap: a retry asks for exactly the size the table reported",
        "file": "beantester/portmap.py",
        "old": "            size.value = self._roomy(size.value, row_type)\n",
        "new": "",
        "test": "test_a_table_that_grows_while_it_is_read_is_still_read_in_one_walk",
    },
    {
        # P2-11: the first attempt asks for exactly the size remembered.
        "label": "portmap: the first attempt asks for exactly the size remembered",
        "file": "beantester/portmap.py",
        "old": "        size = wintypes.DWORD(self._roomy(need, row_type) if need else 8192)\n",
        "new": "        size = wintypes.DWORD(need or 8192)\n",
        "test": "test_a_table_that_grows_while_it_is_read_is_still_read_in_one_walk",
    },
    {
        # P2-11: the buffer's size is remembered, so the room compounds.
        "label": "portmap: the buffer's size is remembered, room included",
        "file": "beantester/portmap.py",
        "old": "        self._counts[(proto, family)] = count\n",
        "new": "        self._counts[(proto, family)] = (size.value - header) // ctypes.sizeof(row_type)\n",
        "test": "test_the_size_remembered_is_what_the_table_needed_not_the_buffer",
    },
    {
        # P2-11, D-48: a failing socket table is recorded once per PROCESS.
        "label": "portmap: a failing socket table is recorded once per process",
        "file": "beantester/portmap.py",
        "old": "            crashlog.note(error, \"portmap.native.\" + \".\".join(failed))\n",
        "new": "            crashlog.once(\"portmap.native.\" + \".\".join(failed), error)\n",
        "test": "test_a_table_that_fails_is_recorded_every_time_and_so_is_none_answering",
    },
    {
        # P2-11, D-48: no table answering at all is not recorded.
        "label": "portmap: no socket table answering is not recorded",
        "file": "beantester/portmap.py",
        "old": "        if failed:\n            error = RuntimeError(\n",
        "new": "        if 0 < len(failed) < 4:\n            error = RuntimeError(\n",
        "test": "test_a_table_that_fails_is_recorded_every_time_and_so_is_none_answering",
    },
    {
        # P3-2: stamps frozen while NAT was off judged a busy flow as silent.
        "label": "core: NAT switched back on keeps the stamps that stopped moving",
        "file": "beantester/core.py",
        "old": "            if self.nat_timeout_s > 0 and not was_on:\n",
        "new": "            if False:\n",
        "test": "test_switching_nat_back_on_does_not_judge_a_busy_flow_by_old_stamps",
    },
    {
        # P3-2: forgetting on EVERY set_nat would end each blackhole at the next Apply.
        "label": "core: every set_nat forgets the NAT stamps",
        "file": "beantester/core.py",
        "old": "            if self.nat_timeout_s > 0 and not was_on:\n",
        "new": "            if self.nat_timeout_s > 0:\n",
        "test": "test_applying_the_same_nat_timeout_again_keeps_an_expired_mapping_shut",
    },
    {
        # P3-8: TCP and UDP on the same ports and peer shared one NAT mapping.
        "label": "core: the flow key of the NAT table loses its protocol",
        "file": "beantester/core.py",
        "old": "            key = self._flowkey(local_port, remote_ip, remote_port, is_tcp)\n",
        "new": "            key = self._flowkey(local_port, remote_ip, remote_port)\n",
        "test": "test_a_udp_flow_does_not_keep_a_tcp_mapping_alive",
    },
    {
        # P3-7a: the injector threw the copy flag away, as it shipped.
        "label": "engine: the injector forgets which release is a copy",
        "file": "beantester/engine.py",
        "old": "                release, arrived, packet, copy, key, modified, scoped = self._heap[0]\n",
        "new": "                release, arrived, packet, _, key, modified, scoped = self._heap[0]\n"
               "                copy = False\n",
        "test": "test_a_copy_the_driver_refused_is_not_a_lost_packet",
    },
    {
        # P3-7a: a refused copy counted as a lost packet.
        "label": "engine: a refused copy counts as a lost packet",
        "file": "beantester/engine.py",
        "old": "        if copy:\n            return False\n        self._bump(counter)\n",
        "new": "        self._bump(counter)\n",
        "test": "test_a_copy_the_driver_refused_is_not_a_lost_packet",
    },
    {
        # P3-7a: a copy stranded between the pop and the send counted at STOP.
        "label": "engine: a copy stranded at STOP counts as a lost packet",
        "file": "beantester/engine.py",
        "old": "                    self._release_lost(copy, key, \"drop_shutdown\")\n",
        "new": "                    self._release_lost(False, key, \"drop_shutdown\")\n",
        "test": "test_a_duplicate_copy_popped_after_the_session_ended_is_not_a_lost_packet",
    },
    {
        # NOWE-2-4: the warning fired for a copy, quoting a count it did not raise.
        "label": "engine: a refused copy warns that sends are failing",
        "file": "beantester/engine.py",
        "old": "                if self._release_lost(copy, key, \"drop_send\") and session.live:\n",
        "new": "                self._release_lost(copy, key, \"drop_send\")\n"
               "                if session.live:\n",
        "test": "test_a_copy_the_driver_refused_is_not_a_lost_packet",
    },
    {
        # P3-7b: every late copy read as a packet overtaken.
        "label": "engine: a duplicate copy counts as reordered",
        "file": "beantester/engine.py",
        "old": "        if copy:\n            return\n        if arrived < self._last_sent[is_out]:\n",
        "new": "        if arrived < self._last_sent[is_out]:\n",
        "test": "test_a_duplicate_copy_is_not_counted_as_overtaken",
    },
    {
        # P3-7b: the injector does not tell the order check it sent a copy.
        "label": "engine: the order check is not told the release was a copy",
        "file": "beantester/engine.py",
        "old": "                    self._note_order(arrived, bool(is_out), copy)\n",
        "new": "                    self._note_order(arrived, bool(is_out))\n",
        "test": "test_a_duplicate_copy_is_not_counted_as_overtaken",
    },
    {
        # P3-5: "blocking 203.0.113.0/24:8080" read as both at once.
        "label": "summary: an address-and-port block reads as both at once",
        "file": "beantester/summary.py",
        "old": "    if block_ip and block_port:\n        return tr(\"summary.block_either\"",
        "new": "    if False:\n        return tr(\"summary.block_either\"",
        "test": "test_a_block_on_an_address_and_a_port_reads_as_either_not_both",
    },
    {
        # P3-6: simulated inbound traffic came from this machine's own address.
        "label": "synthetic: inbound packets come from the local address again",
        "file": "beantester/synthetic.py",
        "old": "            src_addr=local if is_outbound else remote,\n"
               "            dst_addr=remote if is_outbound else local,\n",
        "new": "            src_addr=local,\n"
               "            dst_addr=remote,\n",
        "test": "test_simulated_inbound_traffic_comes_from_the_remote_end",
    },
    {
        # P3-41: every clean exit took the temp file another copy was writing.
        "label": "crashlog: a clean exit sweeps temp files of any age",
        "file": "beantester/crashlog.py",
        "old": "            keep = STALE_TEMP_S\n",
        "new": "            keep = -1.0\n",
        "test": "test_a_temp_breadcrumb_another_copy_is_writing_survives_a_clean_exit",
    },
    {
        # P3-41: every clean exit - a --doctor too - took whatever breadcrumb was there.
        # One file per process since NOWE-5b-3: the age rule is what keeps the others.
        "label": "crashlog: a clean exit takes any breadcrumb, not only its own",
        "file": "beantester/crashlog.py",
        "old": "            keep = BREADCRUMB_KEEP_S\n",
        "new": "            keep = -1.0\n",
        "test": "test_a_clean_exit_leaves_the_breadcrumb_of_a_copy_still_running",
    },
    {
        # P3-41: pids come back within seconds, so a pid is not an owner. Since
        # NOWE-5b-3 the name carries the start too; without it the restart that got
        # a crashed copy's pid wrote over that copy's breadcrumb and took it.
        "label": "crashlog: a breadcrumb is named by its pid alone",
        "file": "beantester/crashlog.py",
        "old": '    return f"{BREADCRUMB_PREFIX}-{start:%Y%m%dT%H%M%SZ}-{pid}.json"\n',
        "new": '    return f"{BREADCRUMB_PREFIX}-{pid}.json"\n',
        "test": "test_a_clean_exit_leaves_a_crashed_copys_breadcrumb_that_had_our_pid",
    },
    {
        # NOWE-5b-3: one name for every copy - the restart after a native crash
        # replaced the crashed copy's breadcrumb and its clean exit deleted it.
        "label": "crashlog: every copy writes one shared breadcrumb again",
        "file": "beantester/crashlog.py",
        "old": '    return f"{BREADCRUMB_PREFIX}-{start:%Y%m%dT%H%M%SZ}-{pid}.json"\n',
        "new": "    return BREADCRUMB_NAME\n",
        "test": "test_a_restart_after_a_crash_keeps_the_crashed_copys_breadcrumb",
    },
    {
        # CodeRabbit on PR #247: an unchanged state never written again, so a GUI
        # left alone for a month lost its breadcrumb to another copy's exit sweep.
        "label": "crashlog: an unchanged breadcrumb is never written again",
        "file": "beantester/crashlog.py",
        "old": "            and time.time() - _breadcrumb_written_at < BREADCRUMB_REFRESH_S):\n",
        "new": "            and True):\n",
        "test": "test_an_unchanged_breadcrumb_is_written_again_before_a_sweep_takes_it",
    },
    {
        # P3-41: one name for every copy, so "ours" is the text this process wrote.
        "label": "crashlog: any readable breadcrumb counts as this process's own",
        "file": "beantester/crashlog.py",
        "old": "            return f.read(len(text) + 1) == text\n",
        "new": "            return bool(f.read(len(text) + 1))\n",
        "test": "test_a_breadcrumb_no_parser_can_read_does_not_stop_the_exit_cleanup",
    },
    {
        # CodeRabbit on PR #242: the exit parsed the file, and RecursionError
        # walked out of the cleanup. This is the pid check it replaced.
        "label": "crashlog: the exit parses the breadcrumb to see whose it is",
        "file": "beantester/crashlog.py",
        "old": "            return f.read(len(text) + 1) == text\n",
        "new": "            return json.load(f).get(\"pid\") == os.getpid()\n",
        "test": "test_a_breadcrumb_no_parser_can_read_does_not_stop_the_exit_cleanup",
    },
    {
        # NOWE-5b-2: the state was remembered before the write, so a failed write
        # was never tried again.
        "label": "crashlog: a breadcrumb is remembered before it is written",
        "file": "beantester/crashlog.py",
        "old": "    text = _write_breadcrumb(state)\n",
        "new": "    _breadcrumb_last = dict(state)\n    text = _write_breadcrumb(state)\n",
        "test": "test_a_breadcrumb_write_that_failed_is_tried_again",
    },
    {
        # CodeRabbit on PR #242: a write that kept failing was tried on every tick.
        "label": "crashlog: a failed breadcrumb write is tried again on every tick",
        "file": "beantester/crashlog.py",
        "old": "    if now < _breadcrumb_retry_at:\n",
        "new": "    if False:\n",
        "test": "test_a_breadcrumb_write_that_keeps_failing_waits_longer_each_time",
    },
    {
        "label": "crashlog: the wait after a failed breadcrumb write never grows",
        "file": "beantester/crashlog.py",
        "old": "        _breadcrumb_wait = min(_breadcrumb_wait * 2, BREADCRUMB_RETRY_MAX_S)\n",
        "new": "        _breadcrumb_wait = min(_breadcrumb_wait, BREADCRUMB_RETRY_MAX_S)\n",
        "test": "test_a_breadcrumb_write_that_keeps_failing_waits_longer_each_time",
    },
    {
        "label": "crashlog: the wait after a failed breadcrumb write has no ceiling",
        "file": "beantester/crashlog.py",
        "old": "        _breadcrumb_wait = min(_breadcrumb_wait * 2, BREADCRUMB_RETRY_MAX_S)\n",
        "new": "        _breadcrumb_wait = _breadcrumb_wait * 2\n",
        "test": "test_a_breadcrumb_write_that_keeps_failing_waits_longer_each_time",
    },
    {
        "label": "crashlog: a breadcrumb write that works keeps the long wait",
        "file": "beantester/crashlog.py",
        "old": "    _breadcrumb_wait = BREADCRUMB_RETRY_S\n    return True\n",
        "new": "    return True\n",
        "test": "test_a_breadcrumb_write_that_keeps_failing_waits_longer_each_time",
    },
    {
        # NOWE-5b-2: a write retried every tick must not create a file it cannot fill.
        "label": "crashlog: a temp breadcrumb exists before its text does",
        "file": "beantester/crashlog.py",
        "old": "        text = json.dumps(payload, ensure_ascii=False, indent=2)\n",
        "new": "        write_atomically(os.path.join(directory, BREADCRUMB_NAME), lambda f: None)\n"
               "        text = json.dumps(payload, ensure_ascii=False, indent=2)\n",
        "test": "test_a_state_json_cannot_hold_never_creates_a_file",
    },
    {
        # P3-40: every failure at the GUI import was "No tkinter".
        "label": "cli: any failure before the window is called a missing tkinter",
        "file": "beantester/cli.py",
        "old": "    if isinstance(exc, ImportError) and exc.name in _TK_MODULES:\n",
        "new": "    if True:\n",
        "test": "test_a_broken_gui_package_is_not_called_a_missing_tkinter",
    },
    {
        # P3-40: a Python without Tk is not a crash of this program.
        "label": "cli: a missing tkinter is recorded as a crash",
        "file": "beantester/cli.py",
        "old": "    if isinstance(exc, ImportError) and exc.name in _TK_MODULES:\n",
        "new": "    if False:\n",
        "test": "test_a_missing_tkinter_is_not_a_crash",
    },
    {
        # P3-40: the bug reached no crash log.
        "label": "cli: a window that did not open is not recorded",
        "file": "beantester/cli.py",
        "old": "        if crashlog.record(exc, source=\"gui-start\") is not None:\n",
        "new": "        if False:\n",
        "test": "test_a_broken_gui_package_is_not_called_a_missing_tkinter",
    },
    {
        # P3-40: the frozen build has no console left - the exe just vanished.
        "label": "cli: the frozen build stays silent when its window does not open",
        "file": "beantester/cli.py",
        "old": "        winenv.show_error(appinfo.APP_NAME, text)\n",
        "new": "        pass\n",
        "test": "test_the_frozen_build_shows_why_its_window_did_not_open",
    },
    {
        # P3-40: the Tk root is the same failure as the import - no window.
        "label": "cli: a Tk that cannot start escapes the window guard",
        "file": "beantester/cli.py",
        "old": "        winenv.set_dpi_awareness()            # before the Tk root exists\n"
               "        # The class the Linux menu entry names (StartupWMClass): Tk's default \"Tk\"\n"
               "        # matches no entry, and GNOME shows such a window as a program of its own.\n"
               "        root = tk.Tk(className=desktop.WINDOW_CLASS)\n"
               "        App(root)\n"
               "    except Exception as exc:\n"
               "        # A copy pkexec started whose Tk cannot start (the person's display out of its\n"
               "        # reach) answers NO_WINDOW: the person's process then opens the window. Not a\n"
               "        # failure, so no crash report: until 2026-11-04 this went through\n"
               "        # _window_did_not_open first, which said \"The window could not open\" and left\n"
               "        # a crash report in the person's data folder a moment before the window\n"
               "        # opened (measured by the `linux_pkexec` rig's no_window case). The line names\n"
               "        # no cause on purpose: a Tk that cannot start for any OTHER reason fails the\n"
               "        # same way in the person's process, which then reports it as theirs.\n"
               "        if root is None and type(exc).__name__ == \"TclError\" and linuxenv.started_by_pkexec():\n"
               "            print(\"The window could not open as administrator: it opens without \"\n"
               "                  \"administrator rights\", file=sys.stderr)\n"
               "            return linuxenv.NO_WINDOW\n"
               "        return _window_did_not_open(exc)\n",
        "new": "    except Exception as exc:\n"
               "        return _window_did_not_open(exc)\n"
               "    winenv.set_dpi_awareness()\n"
               "    root = tk.Tk(className=desktop.WINDOW_CLASS)\n"
               "    App(root)\n",
        "test": "test_a_tk_that_cannot_start_is_said_and_recorded",
    },
    {
        # pkexec's copy without a screen reports a failed window again: "The window
        # could not open" and a crash report, a moment before the window opens fine.
        "label": "cli: pkexec's copy without a screen leaves a crash report again",
        "file": "beantester/cli.py",
        "old": "            print(\"The window could not open as administrator: it opens without \"\n"
               "                  \"administrator rights\", file=sys.stderr)\n",
        "new": "            _window_did_not_open(exc)\n",
        "test": "test_a_copy_that_cannot_reach_the_screen_hands_the_window_back",
    },
    {
        # P3-40: the box must say what stderr says, under the program's name.
        "label": "winenv: the error box swaps its title and its text",
        "file": "beantester/winenv.py",
        "old": "        return bool(lib.MessageBoxW(None, str(text), str(title),\n",
        "new": "        return bool(lib.MessageBoxW(None, str(title), str(text),\n",
        "test": "test_the_error_box_carries_the_text_under_the_program_name",
    },
    {
        # P3-39: the copy started for elevation asked again - for ever, where
        # "runas" cannot elevate.
        "label": "cli: the copy started for elevation asks again",
        "file": "beantester/cli.py",
        "old": "    if winenv.is_windows() and not winenv.is_admin() and not relaunched:\n",
        "new": "    if winenv.is_windows() and not winenv.is_admin():\n",
        "test": "test_a_copy_started_for_elevation_never_asks_again",
    },
    {
        # P3-39: the marker left in reaches the CLI parser (exit 2, no window).
        "label": "cli: the elevated copy's marker reaches the CLI parser",
        "file": "beantester/cli.py",
        "old": "    argv = [arg for arg in argv if arg != winenv.UAC_RELAUNCH]\n",
        "new": "",
        "test": "test_a_copy_started_for_elevation_never_asks_again",
    },
    {
        # P3-39: without the marker the copy cannot know it is the copy.
        "label": "winenv: the elevated copy is not told it was relaunched",
        "file": "beantester/winenv.py",
        "old": "        program, args = _relaunch_command(argv + [UAC_RELAUNCH])\n",
        "new": "        program, args = _relaunch_command(argv)\n",
        "test": "test_the_elevated_copy_is_started_the_way_this_one_was",
    },
    {
        # P3-38: the copy is started from sys.argv[0], as it shipped.
        "label": "winenv: the elevated copy is started from sys.argv[0] again",
        "file": "beantester/winenv.py",
        "old": "    head = list(sys.orig_argv[1:len(sys.orig_argv) - (len(sys.argv) - 1)])\n",
        "new": "    head = [os.path.abspath(sys.argv[0])]\n",
        "test": "test_the_elevated_copy_is_started_the_way_this_one_was",
    },
    {
        # P3-38: a relative script path is left to the working directory.
        "label": "winenv: a relative script path is passed on as given",
        "file": "beantester/winenv.py",
        "old": "        head[-1] = os.path.abspath(head[-1])\n",
        "new": "        pass\n",
        "test": "test_the_elevated_copy_is_started_the_way_this_one_was",
    },
    {
        # P3-38: an interpreter with no command line to repeat starts nothing.
        "label": "winenv: no command line to repeat starts nothing",
        "file": "beantester/winenv.py",
        "old": "        head = [sys.argv[0]]\n",
        "new": "        pass\n",
        "test": "test_the_elevated_copy_is_started_the_way_this_one_was",
    },
    {
        # Performance review W-A1/W-A3: a queued packet held pydivert's header
        # cache, a reference cycle only a FULL collection frees (p99.9 128 ms late).
        "label": "engine (W-A1): a queued packet keeps pydivert's header cache",
        "file": "beantester/engine.py",
        "old": "            if type(packet) is real_packet:\n"
               "                packet.__dict__.clear()\n",
        "new": "            if type(packet) is real_packet:\n"
               "                pass\n",
        "test": "test_a_queued_pydivert_packet_holds_no_header_cache",
    },
    {
        # pydivert 4.0.0 moved the bytes to `_raw`, and the old name switched the
        # clear off without a sound (caught on the bump, 2026-10-20).
        "label": "engine (W-A1): the layout check still names pydivert 3.1.3's raw slot",
        "file": "beantester/engine.py",
        "old": "PYDIVERT_SLOTS = frozenset({\"_raw\", \"_wd_addr\", \"_direction\", \"__dict__\"})\n",
        "new": "PYDIVERT_SLOTS = frozenset({\"raw\", \"_wd_addr\", \"_direction\", \"__dict__\"})\n",
        "test": "test_a_queued_pydivert_packet_holds_no_header_cache",
    },
    {
        "label": "engine (W-A1): pydivert's packet class is never found",
        "file": "beantester/engine.py",
        "old": "        real_packet = getattr(sys.modules.get(\"pydivert\"), \"Packet\", None)\n",
        "new": "        real_packet = None\n",
        "test": "test_a_queued_pydivert_packet_holds_no_header_cache",
    },
    {
        # Review of PR #248: an unpinned install or a future pydivert with its fields
        # in __dict__ must be left alone, not emptied before send().
        "label": "engine (W-A1): a pydivert laid out another way is cleared anyway",
        "file": "beantester/engine.py",
        "old": "        if not PYDIVERT_SLOTS <= set(getattr(real_packet, \"__slots__\", ())):\n"
               "            real_packet = None\n",
        "new": "        if False:\n"
               "            real_packet = None\n",
        "test": "test_a_pydivert_laid_out_another_way_is_left_alone",
    },
    {
        # The synthetic packet and the fakes keep their real fields in __dict__.
        "label": "engine (W-A1): every packet type loses its __dict__",
        "file": "beantester/engine.py",
        "old": "            if type(packet) is real_packet:\n",
        "new": "            if True:\n",
        "test": "test_only_pydivert_s_own_packets_lose_their_cache",
    },
    {
        # W-D3: the first fault on the capture thread built the context there.
        "label": "engine (W-D3): a real start arms without building the crash context",
        "file": "beantester/engine.py",
        "old": "            crashlog.arm_for_capture()\n",
        "new": "            crashlog.arm_native()\n",
        "test": "test_a_real_capture_start_builds_the_crash_context_before_the_handle_opens",
    },
    {
        # W-D2: extract_tb ran for every occurrence (198-380 us a repeat).
        "label": "crashlog (W-D2): a repeat reads its traceback again",
        "file": "beantester/crashlog.py",
        "old": "        fingerprint = _quick.get(quick)\n",
        "new": "        fingerprint = None\n",
        "test": "test_a_repeated_fault_is_counted_without_reading_its_traceback_again",
    },
    {
        "label": "crashlog (W-D2): the shortcut map grows without a ceiling",
        "file": "beantester/crashlog.py",
        "old": "        if len(_quick) >= _QUICK_MAX:\n            _quick.clear()\n",
        "new": "        pass\n",
        "test": "test_the_shortcut_never_merges_two_faults_and_survives_being_cleared",
    },
    {
        # W-D3: platform.platform() is 58-151 ms of WMI the first time.
        "label": "crashlog (W-D3): the fixed context is built for every record",
        "file": "beantester/crashlog.py",
        "old": "    static = _static\n    if static is None:\n",
        "new": "    static = None\n    if static is None:\n",
        "test": "test_the_fixed_context_is_built_once_per_process",
    },
    {
        "label": "crashlog (W-D3): arming for a capture builds no context",
        "file": "beantester/crashlog.py",
        "old": "    arm_native()\n    _static_context()\n",
        "new": "    arm_native()\n",
        "test": "test_a_real_capture_start_leaves_no_context_to_build_on_a_worker",
    },
    {
        "label": "crashlog (W-D3): a failing platform lookup loses the record",
        "file": "beantester/crashlog.py",
        "old": "    except Exception as exc:\n"
               "        return f\"{sys.platform} (platform.platform() failed",
        "new": "    except ZeroDivisionError as exc:\n"
               "        return f\"{sys.platform} (platform.platform() failed",
        "test": "test_a_platform_lookup_that_fails_still_leaves_the_record",
    },
    {
        # W-D3: importing pydivert from a crash report cost ~97 ms.
        "label": "crashlog (W-D3): the context imports a module that was not loaded",
        "file": "beantester/crashlog.py",
        "old": "    module = sys.modules.get(name)\n    if module is None:\n"
               "        return \"not loaded\"\n",
        "new": "    module = sys.modules.get(name) or __import__(name)\n    if module is None:\n"
               "        return \"not loaded\"\n",
        "test": "test_a_crash_report_never_imports_a_module",
    },
    {
        # W-D5: the GUI's startup line imported pydivert (~97 ms before the window).
        "label": "driver (W-D5): asking without loading imports pydivert anyway",
        "file": "beantester/driver.py",
        "old": "    if not load:\n",
        "new": "    if False:\n",
        "test": "test_pydivert_available_can_answer_without_importing_it",
    },
    {
        "label": "driver (W-D5): a blocked pydivert import counts as installed",
        "file": "beantester/driver.py",
        "old": "            return (sys.modules.get(\"pydivert\") is not None\n",
        "new": "            return (\"pydivert\" in sys.modules\n",
        "test": "test_pydivert_available_can_answer_without_importing_it",
    },
    {
        # The packet reads moved from engine._capture_loop to BeanCore.packet_meta
        # (R-1): the guards that drive the whole engine must still see them there.
        "label": "core (W-A1 move): an inbound packet's ports are read the wrong way round",
        "file": "beantester/core.py",
        "old": "                local_port, remote_port = packet.dst_port, packet.src_port\n",
        "new": "                local_port, remote_port = packet.src_port, packet.dst_port\n",
        "test": "test_every_remote_endpoint_gate_fires_in_both_directions",
    },
    {
        "label": "core (W-A1 move): a ping is no longer labelled ICMP",
        "file": "beantester/core.py",
        "old": "                proto = \"ICMP\"\n",
        "new": "                pass\n",
        "test": "test_portless_traffic_reaches_the_connection_log",
    },
    {
        "label": "gui (W-D5): the startup line imports pydivert",
        "file": "beantester/gui/app.py",
        "old": "driver.pydivert_available(load=False) else",
        "new": "driver.pydivert_available() else",
        "test": "test_the_gui_startup_line_does_not_import_pydivert",
    },
    {
        # Performance review W-A2: an IP or port filter parsed the value again for
        # every packet (decide() 8.98 -> 3.05 us with a destination IP and port).
        "label": "matchers (W-A2): a remembered verdict is never looked up",
        "file": "beantester/matchers.py",
        "old": "        verdict = verdicts.get(value)\n",
        "new": "        verdict = None\n",
        "test": "test_an_address_is_parsed_once_however_many_packets_carry_it",
    },
    {
        "label": "matchers (W-A2): the verdict memory grows without a ceiling",
        "file": "beantester/matchers.py",
        "old": "            if len(verdicts) >= self.VERDICTS_MAX:\n"
               "                verdicts.clear()\n",
        "new": "            pass\n",
        "test": "test_the_verdict_memory_has_a_ceiling",
    },
    {
        # True == 1 == 1.0 as dict keys; `!1` lets True through and refuses 1.
        "label": "matchers (W-A2): a bool borrows the verdict of an int",
        "file": "beantester/matchers.py",
        "old": "        if cls is not str and cls is not int:\n",
        "new": "        if value is None:\n",
        "test": "test_a_remembered_verdict_never_answers_for_a_value_of_another_type",
    },
    {
        # W-A2: LAN mode and Internet only parsed the address for every packet.
        "label": "utils (W-A2): an address is classified again for every packet",
        "file": "beantester/utils.py",
        "old": "@functools.lru_cache(maxsize=4096)\ndef _address_class(",
        "new": "@functools.lru_cache(maxsize=0)\ndef _address_class(",
        "test": "test_an_address_is_classified_once_for_lan_mode_and_internet_only",
    },
    {
        "label": "utils (W-A2): the address memory has no ceiling",
        "file": "beantester/utils.py",
        "old": "@functools.lru_cache(maxsize=4096)\ndef _address_class(",
        "new": "@functools.lru_cache(maxsize=None)\ndef _address_class(",
        "test": "test_an_address_is_classified_once_for_lan_mode_and_internet_only",
    },
    {
        "label": "utils (W-A2): an address that is not one is called global",
        "file": "beantester/utils.py",
        "old": "    except ValueError:\n        return \"invalid\"\n",
        "new": "    except ValueError:\n        return \"global\"\n",
        "test": "test_the_remembered_address_class_answers_as_the_old_code_did",
    },
    {
        # W-A5: a long schedule was walked step by step for every packet
        # (decide() with 1000 steps 6.09 -> 2.66 us).
        "label": "core (W-A5): the schedule is walked from its first step again",
        "file": "beantester/core.py",
        "old": "        step = bisect.bisect_right(self._sched_ends, pos)\n",
        "new": "        step = next((i for i, e in enumerate(itertools.accumulate(\n"
               "            s[0] for s in self.schedule)) if pos < e), len(self.schedule))\n",
        "test": "test_the_schedule_step_is_found_not_walked",
    },
    {
        "label": "core (W-A5): a step boundary belongs to the step before it",
        "file": "beantester/core.py",
        "old": "        step = bisect.bisect_right(self._sched_ends, pos)\n",
        "new": "        step = bisect.bisect_left(self._sched_ends, pos)\n",
        "test": "test_the_found_step_is_the_step_the_walk_stopped_at",
    },
    {
        "label": "core (W-A5): a changed schedule keeps the old step ends",
        "file": "beantester/core.py",
        "old": "                self._sched_ends = list(itertools.accumulate(s[0] for s in schedule))\n",
        "new": "",
        "test": "test_the_found_step_is_the_step_the_walk_stopped_at",
    },
    {
        # W-A7: two len() calls on empty flow tables for every packet.
        "label": "core (W-A7): the prune gate asks the tables their length",
        "file": "beantester/core.py",
        "old": "            if key is not None and (self._flow_last._new or self._flow_last._old\n"
               "                                    or self._reset_until._new or self._reset_until._old):\n",
        "new": "            if key is not None and (self._flow_last or self._reset_until):\n",
        "test": "test_the_default_path_does_no_flow_table_or_schedule_work",
    },
    {
        "label": "core (W-A7): the prune gate forgets the RST table",
        "file": "beantester/core.py",
        "old": "            if key is not None and (self._flow_last._new or self._flow_last._old\n"
               "                                    or self._reset_until._new or self._reset_until._old):\n",
        "new": "            if key is not None and (self._flow_last._new or self._flow_last._old):\n",
        "test": "test_rst_cooldowns_are_still_retired_without_nat",
    },
    {
        # W-A7: every TCP packet looked itself up in an empty RST table.
        "label": "core (W-A7): every TCP packet looks up the RST table again",
        "file": "beantester/core.py",
        "old": "            if is_tcp and key is not None and (\n"
               "                    self.rst_prob > 0 or now < self._reset_now_deadline\n"
               "                    or self._reset_until._new or self._reset_until._old):\n",
        "new": "            if is_tcp and key is not None:\n",
        "test": "test_the_default_path_does_no_flow_table_or_schedule_work",
    },
    {
        "label": "core (W-A7): a recorded cooldown is ignored once RST is off",
        "file": "beantester/core.py",
        "old": "                    self.rst_prob > 0 or now < self._reset_now_deadline\n"
               "                    or self._reset_until._new or self._reset_until._old):\n",
        "new": "                    self.rst_prob > 0 or now < self._reset_now_deadline):\n",
        "test": "test_a_reset_still_holds_down_after_the_reset_switch_goes_off",
    },
    {
        "label": "core (W-A7): a manual reset with RST off is skipped",
        "file": "beantester/core.py",
        "old": "                    self.rst_prob > 0 or now < self._reset_now_deadline\n",
        "new": "                    self.rst_prob > 0\n",
        "test": "test_a_reset_still_holds_down_after_the_reset_switch_goes_off",
    },
    {
        "label": "core (W-A7): the constant rates are read through the schedule again",
        "file": "beantester/core.py",
        "old": "            down_bps, up_bps = (self._current_rates(at) if self.schedule\n"
               "                                else (self.rate_down, self.rate_up))\n",
        "new": "            down_bps, up_bps = self._current_rates(at)\n",
        "test": "test_the_default_path_does_no_flow_table_or_schedule_work",
    },
    {
        # W-A4: every queued packet woke the injector to see "not yet" (CPU per
        # packet 172-180 -> 133-137 us on the real driver at 8000/s).
        "label": "engine (W-A4): every queued packet wakes the injector",
        "file": "beantester/engine.py",
        "old": "                if wake:\n                    self._cv.notify()\n",
        "new": "                self._cv.notify()\n",
        "test": "test_the_injector_is_woken_only_for_a_new_head",
    },
    {
        "label": "engine (W-A4): a new head does not wake the injector",
        "file": "beantester/engine.py",
        "old": "                wake = not self._heap or release < self._heap[0][0]\n",
        "new": "                wake = not self._heap\n",
        "test": "test_a_packet_due_sooner_is_not_held_behind_a_later_head",
    },
    {
        # W-A6: a lock hand-off for every packet queued and every packet delivered.
        "label": "engine (W-A6): the queue peak takes the stats lock again",
        "file": "beantester/engine.py",
        "old": "                st = self.st\n"
               "                if q > st[\"peak_queue\"]:\n"
               "                    st[\"peak_queue\"] = q\n",
        "new": "                with self._slock:\n"
               "                    if q > self.st[\"peak_queue\"]:\n"
               "                        self.st[\"peak_queue\"] = q\n",
        "test": "test_the_queue_peak_and_the_delivered_bytes_take_no_stats_lock",
    },
    {
        "label": "engine (W-A6): the queue peak is no longer recorded",
        "file": "beantester/engine.py",
        "old": "                    st[\"peak_queue\"] = q\n",
        "new": "                    pass\n",
        "test": "test_the_queue_peak_and_the_delivered_bytes_take_no_stats_lock",
    },
    {
        "label": "engine (W-A6): the delivered bytes take the stats lock again",
        "file": "beantester/engine.py",
        "old": "        st[total] = st[total] + size\n",
        "new": "        self._bump(total, size)\n",
        "test": "test_the_queue_peak_and_the_delivered_bytes_take_no_stats_lock",
    },
    {
        # W-A8: a ping row retried an owner lookup by port it does not have.
        "label": "connlog (W-A8): a portless row asks for its owner for every packet",
        "file": "beantester/connlog.py",
        "old": "            elif not c[\"proc\"] and local_port is not None:\n",
        "new": "            elif not c[\"proc\"]:\n",
        "test": "test_a_portless_row_asks_for_its_owner_once",
    },
    {
        "label": "connlog (W-A8): a row with a port stops asking for its owner",
        "file": "beantester/connlog.py",
        "old": "            elif not c[\"proc\"] and local_port is not None:\n",
        "new": "            elif not c[\"proc\"] and local_port is None:\n",
        "test": "test_a_portless_row_asks_for_its_owner_once",
    },
    {
        # R-4 (W-C2/W-C4): the helper every skipped configure goes through.
        "label": "configure (R-4): an option that already holds is configured again",
        "file": "beantester/gui/configure.py",
        "old": ("    if str(widget.cget(name)) != str(value):\n"
                "        return False\n"),
        "new": ("    if True:\n"
                "        return False\n"),
        "test": "test_configure_changed_leaves_an_unchanged_option_alone",
    },
    {
        "label": "configure (R-4): a ttk state is judged by its option alone",
        "file": "beantester/gui/configure.py",
        "old": "    if name != \"state\" or not hasattr(widget, \"instate\"):\n",
        "new": "    if True:\n",
        "test": "test_configure_changed_does_not_trust_the_state_option_alone",
    },
    {
        "label": "stats (R-4, W-C2): the live counters are rewritten every tick",
        "file": "beantester/gui/pages/stats.py",
        "old": ("            configure_changed(self.stat_labels[key],\n"
                "                              text=str(self.app.scoped_stat(snap, key)))\n"),
        "new": ("            self.stat_labels[key].configure(\n"
                "                              text=str(self.app.scoped_stat(snap, key)))\n"),
        "test": "test_the_live_counters_are_not_rewritten_when_nothing_moved",
    },
    {
        # The refresh kept a list of its own and left the driver's two cells at "0"
        # beside a banner saying packets went around the tool (review of #281).
        "label": "stats: the driver's overload cells are never refreshed",
        "file": "beantester/gui/pages/stats.py",
        "old": "        self._counter_keys = tuple(key for key, *_rest in self.cells\n",
        "new": "        self._counter_keys = tuple(key for key, *_rest in CELLS\n",
        "test": "test_a_linux_window_shows_what_the_driver_let_past_or_dropped",
    },
    {
        "label": "stats (R-4, W-C2): the chart is redrawn from the same data",
        "file": "beantester/gui/pages/stats.py",
        "old": ("            if source == self._chart_drawn:\n"
                "                return\n"),
        "new": ("            if False:\n"
                "                return\n"),
        "test": "test_the_chart_is_not_redrawn_from_the_same_data",
    },
    {
        "label": "form (R-4, W-C4): a keystroke re-marks every field it validates",
        "file": "beantester/gui/form.py",
        "old": "            configure_changed(entry, style=\"TEntry\" if ok else \"Bad.TEntry\")\n",
        "new": "            entry.config(style=\"TEntry\" if ok else \"Bad.TEntry\")\n",
        "test": "test_a_keystroke_reconfigures_nothing_that_did_not_change",
    },
    {
        "label": "form (R-4, W-C4): a keystroke re-sets the state of every overridable field",
        "file": "beantester/gui/form.py",
        "old": "                        configure_changed(entry, state=\"disabled\" if dead else \"normal\")\n",
        "new": "                        entry.config(state=\"disabled\" if dead else \"normal\")\n",
        "test": "test_a_keystroke_reconfigures_nothing_that_did_not_change",
    },
    {
        "label": "app (R-4, W-C4): a keystroke re-sets the START button's state",
        "file": "beantester/gui/app.py",
        "old": "            configure.configure_changed(btn, state=\"disabled\" if blocked else \"normal\")\n",
        "new": "            btn.config(state=\"disabled\" if blocked else \"normal\")\n",
        "test": "test_a_keystroke_reconfigures_nothing_that_did_not_change",
    },
    {
        "label": "icon (R-4, W-D6): every pixel of the dot is its own put again",
        "file": "beantester/gui/icon.py",
        "old": "        if runs and runs[-1][0] + len(runs[-1][1]) == x:\n",
        "new": "        if False:\n",
        "test": "test_the_running_dot_is_the_same_picture_in_far_fewer_tk_calls",
    },
    {
        "label": "icon (R-4, W-D6): a row of the dot lands one pixel to the right",
        "file": "beantester/gui/icon.py",
        "old": "            img.put(\"{%s}\" % \" \".join(colours), to=(x0, y))\n",
        "new": "            img.put(\"{%s}\" % \" \".join(colours), to=(x0 + 1, y))\n",
        "test": "test_the_running_dot_is_the_same_picture_in_far_fewer_tk_calls",
    },
    {
        "label": "icon (R-4, W-D6): the dot's box loses its right-hand column",
        "file": "beantester/gui/icon.py",
        "old": "    columns = range(max(0, int(dcx - dr)), min(size, int(dcx + dr) + 2))\n",
        "new": "    columns = range(max(0, int(dcx - dr)), min(size, int(dcx + dr)))\n",
        "test": "test_the_running_dot_is_the_same_picture_in_far_fewer_tk_calls",
    },
    {
        "label": "app (R-4, W-C6): the engine banner takes a stats snapshot of its own",
        "file": "beantester/gui/app.py",
        "old": "        snap = self.last_snapshot or {}\n        text = next((T(key)",
        "new": "        snap = self.engine.stats_snapshot()\n        text = next((T(key)",
        "test": "test_one_tick_takes_one_stats_snapshot_and_the_banner_reads_it",
    },
    {
        "label": "app (R-4, W-C6): the engine banner reads the previous tick's snapshot",
        "file": "beantester/gui/app.py",
        "old": ("            self._sample()                 # BEFORE the banner: it reads this snapshot\n"
                "            self._drain_engine_warning()   # \"the tool itself is dropping packets\"\n"),
        "new": ("            self._drain_engine_warning()   # \"the tool itself is dropping packets\"\n"
                "            self._sample()                 # BEFORE the banner: it reads this snapshot\n"),
        "test": "test_one_tick_takes_one_stats_snapshot_and_the_banner_reads_it",
    },
    {
        "label": "app (R-4, W-C6): every child's resize rewraps the root labels",
        "file": "beantester/gui/app.py",
        "old": "        if event is not None and event.widget not in (\n",
        "new": "        if False and event.widget not in (\n",
        "test": "test_a_resize_inside_the_window_does_not_rewrap_the_root_labels",
    },
    {
        "label": "logview (R-4, W-C3): queued lines are written one by one",
        "file": "beantester/gui/logview.py",
        "old": ("        if batch:\n"
                "            self._write_lines(batch)\n"),
        "new": ("        for line in batch:\n"
                "            self._write_lines([line])\n"),
        "test": "test_queued_log_lines_reach_the_box_in_one_write",
    },
    {
        "label": "stats (R-4, W-C5): the host identity is asked on every tick",
        "file": "beantester/gui/pages/stats.py",
        "old": "        if self._host is None or now - self._host_at >= self.HOST_IDENTITY_S:\n",
        "new": "        if True:\n",
        "test": "test_the_session_page_asks_for_the_host_once_per_half_minute",
    },
    {
        "label": "stats (R-4, W-C5): coming back to the sub-page keeps an old host answer",
        "file": "beantester/gui/pages/stats.py",
        "old": "        self._host = None               # coming back to Session asks the OS again\n",
        "new": "        pass\n",
        "test": "test_the_session_page_asks_for_the_host_once_per_half_minute",
    },
    {
        "label": "processes (R-4, W-B3): the port map verifies a name once per port",
        "file": "beantester/processes.py",
        "old": ("        names = {pid: (table.name_of(pid) or str(pid)) for pid in set(ports.values())}\n"
                "        return {port: names[pid] for port, pid in ports.items()}\n"),
        "new": "        return {port: (table.name_of(pid) or str(pid)) for port, pid in ports.items()}\n",
        "test": "test_port_process_map_asks_once_per_process_not_once_per_port",
    },
    {
        "label": "processes (R-4, W-B3): refresh=False still refreshes the socket table",
        "file": "beantester/processes.py",
        "old": ("        if refresh:\n"
                "            table.refresh_if_stale()\n"),
        "new": ("        if True:\n"
                "            table.refresh_if_stale()\n"),
        "test": "test_port_process_map_asks_once_per_process_not_once_per_port",
    },
    {
        "label": "conns (R-4, W-B3): the page refreshes the socket table on the UI thread",
        "file": "beantester/gui/pages/conns.py",
        "old": "            app.proc_map = port_process_map(refresh=False) or app.proc_map\n",
        "new": "            app.proc_map = port_process_map() or app.proc_map\n",
        "test": "test_the_process_map_is_read_by_the_connections_page_on_sight_and_in_a_session",
    },
    {
        "label": "conns (R-4, W-B3): a stopped session keeps rebuilding the process map",
        "file": "beantester/gui/pages/conns.py",
        "old": "        if self._proc_t is None or (app.running and now - self._proc_t > PROC_MAP_S):\n",
        "new": "        if self._proc_t is None or now - self._proc_t > PROC_MAP_S:\n",
        "test": "test_the_process_map_is_read_by_the_connections_page_on_sight_and_in_a_session",
    },
    {
        "label": "conns (R-4, W-B3): the process map is rebuilt on every refresh",
        "file": "beantester/gui/pages/conns.py",
        "old": "        if self._proc_t is None or (app.running and now - self._proc_t > PROC_MAP_S):\n",
        "new": "        if self._proc_t is None or app.running:\n",
        "test": "test_the_process_map_is_read_by_the_connections_page_on_sight_and_in_a_session",
    },
    {
        # review of PR #251: a session run on another page, the page opened after STOP
        "label": "conns (R-4, W-B3): the page opened after STOP never reads the process map",
        "file": "beantester/gui/pages/conns.py",
        "old": "        if self._proc_t is None or (app.running and now - self._proc_t > PROC_MAP_S):\n",
        "new": "        if app.running and (self._proc_t is None or now - self._proc_t > PROC_MAP_S):\n",
        "test": "test_the_process_map_is_read_by_the_connections_page_on_sight_and_in_a_session",
    },
    {
        "label": "engine (R-4, W-C1a): a stop never says its connection log is final",
        "file": "beantester/engine.py",
        "old": "        self._conns_settled = True      # after the last write to the log: the charges\n",
        "new": "",
        "test": "test_the_connection_log_settles_only_after_the_stop_has_charged_its_rows",
    },
    {
        "label": "engine (R-4, W-C1a): a running session claims a final connection log",
        "file": "beantester/engine.py",
        "old": "        self._conns_settled = False     # the log moves from here until STOP is over\n",
        "new": "",
        "test": "test_the_connection_log_settles_only_after_the_stop_has_charged_its_rows",
    },
    {
        "label": "engine (R-4, W-C1a): the log is called final before the stop charges its rows",
        "file": "beantester/engine.py",
        "old": ("        self._running = False\n"
                "        self._session.live = False\n"),
        "new": ("        self._running = False\n"
                "        self._conns_settled = True\n"
                "        self._session.live = False\n"),
        "test": "test_the_connection_log_settles_only_after_the_stop_has_charged_its_rows",
    },
    {
        "label": "engine (R-4, W-C1a): a start that never ran unsettles the log",
        "file": "beantester/engine.py",
        "old": ("        # changing a single packet - the kind of cosmetic lie this project hunts.\n"
                "        self._narrowed = False\n"),
        "new": ("        # changing a single packet - the kind of cosmetic lie this project hunts.\n"
                "        self._narrowed = False\n"
                "        self._conns_settled = False\n"),
        "test": "test_a_start_that_fails_before_running_leaves_the_log_settled",
    },
    {
        "label": "conns (R-4, W-C1a): a final log is rebuilt every interval after STOP",
        "file": "beantester/gui/pages/conns.py",
        "old": "        if not force and made_from is not None and made_from == self._built_from:\n",
        "new": "        if False:\n",
        "test": "test_a_stopped_session_rebuilds_the_table_once_and_then_leaves_it",
    },
    {
        "label": "conns (R-4, W-C1a): a log that can still move is treated as final",
        "file": "beantester/gui/pages/conns.py",
        "old": ("        if not engine.connections_settled():\n"
                "            return None\n"),
        "new": ("        if False:\n"
                "            return None\n"),
        "test": "test_a_stopped_session_rebuilds_the_table_once_and_then_leaves_it",
    },
    {
        "label": "conns (R-4, W-C1a): the page forgets what it built from",
        "file": "beantester/gui/pages/conns.py",
        "old": "        self._built_from = result.get(\"made_from\")\n",
        "new": "        self._built_from = None\n",
        "test": "test_a_stopped_session_rebuilds_the_table_once_and_then_leaves_it",
    },
    {
        "label": "conns (R-4, W-C1c): the rebuild gap ignores what the rebuild took",
        "file": "beantester/gui/pages/conns.py",
        "old": "    return min(MAX_REBUILD_S, max(REBUILD_MS / 1000.0, DUTY * took))\n",
        "new": "    return min(MAX_REBUILD_S, max(REBUILD_MS / 1000.0, took))\n",
        "test": "test_a_big_table_is_rebuilt_less_often_and_never_rarer_than_the_cap",
    },
    {
        "label": "conns (R-4, W-C1c): the rebuild gap has no upper bound",
        "file": "beantester/gui/pages/conns.py",
        "old": "    return min(MAX_REBUILD_S, max(REBUILD_MS / 1000.0, DUTY * took))\n",
        "new": "    return max(REBUILD_MS / 1000.0, DUTY * took)\n",
        "test": "test_a_big_table_is_rebuilt_less_often_and_never_rarer_than_the_cap",
    },
    {
        "label": "conns (R-4, W-C1c): the page keeps the fixed one-second gap",
        "file": "beantester/gui/pages/conns.py",
        "old": "        if not force and (now - self._last_build) < rebuild_interval(self._took):\n",
        "new": "        if not force and (now - self._last_build) < REBUILD_MS / 1000.0:\n",
        "test": "test_a_big_table_is_rebuilt_less_often_and_never_rarer_than_the_cap",
    },
    {
        "label": "conns (R-4, W-C1c): the page never learns what a rebuild took",
        "file": "beantester/gui/pages/conns.py",
        "old": "        self._took = result.get(\"took\", self._took)\n",
        "new": "        pass\n",
        "test": "test_a_big_table_is_rebuilt_less_often_and_never_rarer_than_the_cap",
    },
    {
        "label": "views (R-4, W-C1b): the chunks are merged in ascending order whatever is asked",
        "file": "beantester/views.py",
        "old": "    merged = heapq.merge(*parts, key=key, reverse=reverse)\n",
        "new": "    merged = heapq.merge(*parts, key=key)\n",
        "test": "test_a_big_sort_goes_in_chunks_and_keeps_the_exact_order",
    },
    {
        "label": "views (R-4, W-C1b): a chunk is sorted ascending whatever is asked",
        "file": "beantester/views.py",
        "old": "        part.sort(key=key, reverse=reverse)\n",
        "new": "        part.sort(key=key)\n",
        "test": "test_a_big_sort_goes_in_chunks_and_keeps_the_exact_order",
    },
    {
        "label": "views (R-4, W-C1b): the chunked sort ignores the row limit",
        "file": "beantester/views.py",
        "old": "    return list(itertools.islice(merged, limit or None))\n",
        "new": "    return list(merged)\n",
        "test": "test_a_big_sort_goes_in_chunks_and_keeps_the_exact_order",
    },
    {
        "label": "views (R-4, W-C1b): a big table is sorted in one piece again",
        "file": "beantester/views.py",
        "old": "    if len(out) > 2 * SORT_CHUNK:\n",
        "new": "    if len(out) > 2 * SORT_CHUNK * 10 ** 9:\n",
        "test": "test_a_big_sort_goes_in_chunks_and_keeps_the_exact_order",
    },
    # -- the Tools tab's network adapters (T-4, 2026-10-13) ----------------------- #
    {
        "label": "adapters: a field past the record's Length is read anyway",
        "file": "beantester/adapters.py",
        "old": "    return spec.offset + spec.size <= record.Length\n",
        "new": "    return True\n",
        "test": "test_a_field_past_the_records_length_is_not_read",
    },
    {
        "label": "adapters: a prefix Learn calls illegal is shown",
        "file": "beantester/adapters.py",
        "old": "            prefix = None               # Learn: 255 \"is commonly used\" for illegal\n",
        "new": "            pass\n",
        "test": "test_a_prefix_the_system_calls_illegal_is_not_shown",
    },
    {
        "label": "adapters: an address list is walked past its bound",
        "file": "beantester/adapters.py",
        "old": "    for _ in range(MAX_ENTRIES if limit is None else limit):\n",
        "new": "    for _ in range(limit or 10 ** 4):\n",
        "test": "test_a_list_that_never_ends_stops_at_its_bound",
    },
    {
        "label": "adapters: a name is read past its bound",
        "file": "beantester/adapters.py",
        "old": "    for i in range(min(MAX_TEXT, room)):\n",
        "new": "    for i in range(min(10 ** 4, room)):\n",
        "test": "test_a_name_is_read_up_to_its_bound",
    },
    {
        "label": "adapters: a record outside the answer is followed",
        "file": "beantester/adapters.py",
        "old": "        answer.room(ctypes.cast(node, ctypes.c_void_p).value, "
               "ctypes.sizeof(node._type_))\n",
        "new": "        pass\n",
        "test": "test_a_pointer_outside_the_answer_is_refused_not_followed",
    },
    {
        "label": "adapters: an address outside the answer is read",
        "file": "beantester/adapters.py",
        "old": "    answer.room(address.lpSockaddr, length)\n",
        "new": "    pass\n",
        "test": "test_a_pointer_outside_the_answer_is_refused_not_followed",
    },
    {
        "label": "adapters: a record that ends past the answer is read",
        "file": "beantester/adapters.py",
        "old": "        if not (self.start <= pointer and pointer + need <= self.end):\n",
        "new": "        if not (self.start <= pointer < self.end):\n",
        "test": "test_nothing_is_read_past_the_end_of_the_answer",
    },
    {
        "label": "adapters: a pointer before the answer is followed",
        "file": "beantester/adapters.py",
        "old": "        if not (self.start <= pointer and pointer + need <= self.end):\n",
        "new": "        if not (pointer + need <= self.end):\n",
        "test": "test_nothing_is_read_past_the_end_of_the_answer",
    },
    {
        "label": "adapters: a string is read past the end of the answer",
        "file": "beantester/adapters.py",
        "old": "    for i in range(min(MAX_TEXT, room)):\n",
        "new": "    for i in range(MAX_TEXT):\n",
        "test": "test_nothing_is_read_past_the_end_of_the_answer",
    },
    {
        "label": "adapters: the buffer is not grown to what the system asks for",
        "file": "beantester/adapters.py",
        "old": "            if rc != ERROR_BUFFER_OVERFLOW:\n                break\n",
        "new": "            break\n",
        "test": "test_the_buffer_grows_to_what_the_system_asks_for",
    },
    {
        "label": "adapters: no adapters to list reads as a failure",
        "file": "beantester/adapters.py",
        "old": "        if rc == ERROR_NO_DATA:\n",
        "new": "        if rc == -1:\n",
        "test": "test_the_documented_answers_of_the_call",
    },
    {
        "label": "adapters: an index of 0 marks every adapter without IPv6 as the way out",
        "file": "beantester/nettools/adapters.py",
        "old": "    if routes.get(6) and row.ipv6_index == routes[6]:\n",
        "new": "    if row.ipv6_index == routes.get(6, 0):\n",
        "test": "test_an_index_of_zero_never_marks_an_adapter",
    },
    {
        "label": "adapters: the ranking puts adapters that are down among the rest",
        "file": "beantester/nettools/adapters.py",
        "old": "key=lambda i: (not found[i].internet, not found[i].up, i))",
        "new": "key=lambda i: (not found[i].internet, i))",
        "test": "test_the_list_opens_with_the_way_out_then_what_is_up_then_the_rest",
    },
    {
        "label": "adapters: Windows' placeholder DNS is offered as a server",
        "file": "beantester/nettools/adapters.py",
        "old": "        if _bare(server) in PLACEHOLDER_DNS:\n",
        "new": "        if False:\n",
        "test": "test_the_details_say_what_ipconfig_says_and_what_each_address_is",
    },
    {
        "label": "adapters: a duplicate address is not coloured",
        "file": "beantester/nettools/adapters.py",
        "old": "tag=\"duplicate\" if address.dad == DUPLICATE else \"\"",
        "new": "tag=\"\"",
        "test": "test_the_details_say_what_ipconfig_says_and_what_each_address_is",
    },
    {
        "label": "adapters: the network adapters go into every environment report",
        "file": "beantester/nettools/diagnostics.py",
        "old": "        if section.optional and section.id not in include:\n            continue\n",
        "new": "",
        "test": "test_the_network_adapters_are_in_the_report_only_when_asked_for",
    },
    {
        "label": "adapters: an adapter list that cannot be read fails the whole check",
        "file": "beantester/nettools/diagnostics.py",
        "old": "    try:\n        return Found(section.read(), \"\")\n",
        "new": "    return Found(section.read(), \"\")\n    try:\n        pass\n",
        "test": "test_an_adapter_list_that_cannot_be_read_costs_its_own_section",
    },
    {
        "label": "adapters: the tick for the adapters is forgotten in a rebuild",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "            self.memory[section_id] = \"1\" if ticked.get() else \"\"\n",
        "new": "            pass\n",
        "test": "test_the_environment_report_adds_the_adapters_only_when_ticked",
    },
    # -- the Adapters tool's proxy row (T-13, 2026-10-14) -------------------------- #
    {
        "label": "proxy: a string winhttp handed over is never freed",
        "file": "beantester/proxy.py",
        "old": "                if pointer:\n                    self.kernel32.GlobalFree(pointer)\n",
        "new": "                if False:\n                    self.kernel32.GlobalFree(pointer)\n",
        "test": "test_the_account_settings_are_read_and_every_string_freed_once",
    },
    {
        "label": "proxy: a string is not freed when reading another one fails",
        "file": "beantester/proxy.py",
        "old": "        try:\n            return [_wide(p) for p in pointers]\n        finally:\n",
        "new": "        texts = [_wide(p) for p in pointers]\n        if True:\n",
        "test": "test_a_string_that_cannot_be_read_is_still_freed",
    },
    {
        "label": "proxy: no settings at all read as a failure",
        "file": "beantester/proxy.py",
        "old": "            if code == ERROR_FILE_NOT_FOUND:\n",
        "new": "            if code == -1:\n",
        "test": "test_no_settings_at_all_are_nothing_and_another_failure_is_one",
    },
    {
        "label": "proxy: a direct WinHTTP reads as the strings that came with it",
        "file": "beantester/proxy.py",
        "old": "        if info.dwAccessType != WINHTTP_ACCESS_TYPE_NAMED_PROXY:\n",
        "new": "        if False:\n",
        "test": "test_the_machine_proxy_is_named_or_direct",
    },
    {
        "label": "proxy: a variable's name is matched in one case only",
        "file": "beantester/proxy.py",
        "old": "        if key.upper() == name:\n",
        "new": "        if key == name:\n",
        "test": "test_the_variables_come_from_the_registry_a_users_over_the_machines",
    },
    {
        "label": "proxy: a user's variable does not say it replaces the machine's",
        "file": "beantester/proxy.py",
        "old": "replaces=machine is not None))\n",
        "new": "replaces=False))\n",
        "test": "test_the_variables_come_from_the_registry_a_users_over_the_machines",
    },
    {
        "label": "proxy: a binding that will not load raises into the adapter list",
        "file": "beantester/proxy.py",
        "old": "        native, why = _part(_Linux if linux else _Native, \"proxy\")\n",
        "new": "        native, why = (_Linux if linux else _Native)(), \"\"\n",
        "test": "test_a_binding_that_will_not_load_costs_the_proxy_and_raises_nothing",
    },
    {
        "label": "proxy: the variables failing take the whole read down",
        "file": "beantester/proxy.py",
        "old": "    env, env_error = _part(native.env, \"proxy.env\")\n",
        "new": "    env, env_error = native.env(), \"\"\n",
        "test": "test_one_part_that_fails_costs_only_itself",
    },
    {
        "label": "proxy: a password in a URL reaches the screen",
        "file": "beantester/nettools/proxy.py",
        "old": "    return _USERINFO.sub(r\"\\1\\2***@\", value)\n",
        "new": "    return value\n",
        "test": "test_a_password_never_survives_and_the_report_drops_a_query",
    },
    {
        "label": "proxy: a password without scheme:// reaches the screen",
        "file": "beantester/nettools/proxy.py",
        "old": "_USERINFO = re.compile(rf\"(^|\\s|;(?={_NEXT_ENTRY}))((?:{_SCHEME}=)?(?:{_SCHEME}://)?)\"\n",
        "new": "_USERINFO = re.compile(rf\"(^|\\s|;(?={_NEXT_ENTRY}))((?:{_SCHEME}=)?(?:{_SCHEME}://))\"\n",
        "test": "test_a_password_never_survives_and_the_report_drops_a_query",
    },
    {
        "label": "proxy: a password holding an @ leaves its tail on screen",
        "file": "beantester/nettools/proxy.py",
        "old": "                       rf\"(?:[^/\\s;]|;(?!{_NEXT_ENTRY}))*@\")\n",
        "new": "                       rf\"(?:[^/@\\s;]|;(?!{_NEXT_ENTRY}))*@\")\n",
        "test": "test_a_password_never_survives_and_the_report_drops_a_query",
    },
    {
        "label": "proxy: a password holding a ; leaves its first half on screen",
        "file": "beantester/nettools/proxy.py",
        "old": "                       rf\"(?:[^/\\s;]|;(?!{_NEXT_ENTRY}))*@\")\n",
        "new": "                       rf\"(?:[^/\\s;])*@\")\n",
        "test": "test_a_password_never_survives_and_the_report_drops_a_query",
    },
    {
        "label": "proxy: a server list is split at a ; in a password before it is hidden",
        "file": "beantester/nettools/proxy.py",
        "old": "    return entries(masked(text or \"\"))\n",
        "new": "    return entries(text or \"\")\n",
        "test": "test_the_details_say_what_each_setting_is_and_offer_only_addresses",
    },
    {
        "label": "proxy: the report keeps a setup script's query",
        "file": "beantester/nettools/proxy.py",
        "old": "    return re.sub(r\"[?#][^\\s;]*\", \"\", masked(value))\n",
        "new": "    return masked(value)\n",
        "test": "test_a_password_never_survives_and_the_report_drops_a_query",
    },
    {
        "label": "proxy: a server given as a name is offered to the Control page",
        "file": "beantester/nettools/proxy.py",
        "old": "    except ValueError:\n        return \"\"\n",
        "new": "    except ValueError:\n        return host_of(entry)\n",
        "test": "test_a_proxy_list_is_split_the_way_learn_writes_it",
    },
    {
        "label": "proxy: NO_PROXY is offered as a place to send the impairments",
        "file": "beantester/nettools/proxy.py",
        "old": "        address = address_of(variable.value) if _sends(variable) else \"\"\n",
        "new": "        address = address_of(variable.value)\n",
        "test": "test_the_details_say_what_each_setting_is_and_offer_only_addresses",
    },
    {
        "label": "proxy: NO_PROXY alone marks the proxy as in use",
        "file": "beantester/nettools/proxy.py",
        "old": "                or any(_sends(v) for v in reading.env))\n",
        "new": "                or bool(reading.env))\n",
        "test": "test_the_row_says_in_use_not_set_or_could_not_be_read",
    },
    {
        "label": "proxy: the proxy row is sorted among the adapters",
        "file": "beantester/gui/toolbox/adapters.py",
        "old": "            rows = [ProxyEntry(known.proxy), *rows]     # first, whatever the sort\n",
        "new": "            rows = [*rows, ProxyEntry(known.proxy)]\n",
        "test": "test_the_adapters_are_read_when_first_looked_at_and_the_way_out_comes_first",
    },
    {
        "label": "proxy: Copy report leaves the proxy out",
        "file": "beantester/gui/toolbox/adapters.py",
        "old": "                text += \"\\n\\n\" + proxy.report(known.proxy)\n",
        "new": "                pass\n",
        "test": "test_the_adapters_report_is_copied_whole",
    },
    {
        "label": "proxy: the environment check does not read the proxy",
        "file": "beantester/nettools/diagnostics.py",
        "old": "    Section(\"proxy\", _proxy, optional=True, read=_read_proxy),\n",
        "new": "    Section(\"proxy\", _proxy, optional=True),\n",
        "test": "test_the_proxy_is_in_the_report_only_when_asked_for",
    },
    {
        "label": "tcpreset: the row asks for a state other than DELETE_TCB",
        "file": "beantester/tcpreset.py",
        "old": "MIB_TCP_STATE_DELETE_TCB = 12\n",
        "new": "MIB_TCP_STATE_DELETE_TCB = 2\n",
        "test": "test_the_row_is_the_one_learn_describes",
    },
    {
        "label": "tcpreset: a port goes to Windows in host byte order",
        "file": "beantester/tcprow.py",
        "old": "    return _dword(struct.pack(\">HH\", port, 0))\n",
        "new": "    return _dword(struct.pack(\"<HH\", port, 0))\n",
        "test": "test_the_row_is_the_one_learn_describes",
    },
    {
        "label": "tcpreset: a UDP or ICMP row is offered a reset",
        "file": "beantester/tcpreset.py",
        "old": "    if proto != \"TCP\":\n",
        "new": "    if False:\n",
        "test": "test_only_tcp_over_ipv4_is_offered",
    },
    {
        "label": "tcpreset: an IPv6 row is offered a reset Windows cannot do",
        "file": "beantester/tcpreset.py",
        "old": "    FAMILIES = (4,)             # SetTcpEntry takes MIB_TCPROW: IPv4 only\n",
        "new": "    FAMILIES = (4, 6)\n",
        "test": "test_only_tcp_over_ipv4_is_offered",
    },
    {
        "label": "tcpreset: a UDP socket on the same ports is taken for the connection",
        "file": "beantester/tcprow.py",
        "old": "            if row.proto == \"TCP\" and row.local_port == target.local_port\n",
        "new": "            if row.local_port == target.local_port\n",
        "test": "test_the_one_matching_connection_is_reset_with_its_local_address",
    },
    {
        "label": "tcpreset: a connection on another remote port is taken for this one",
        "file": "beantester/tcprow.py",
        "old": "            and _same(row.remote_ip, target.remote_ip) and row.remote_port == target.remote_port]\n",
        "new": "            and _same(row.remote_ip, target.remote_ip)]\n",
        "test": "test_the_one_matching_connection_is_reset_with_its_local_address",
    },
    {
        # Measured: counting off = rc 0, the flag FALSE and RANDOM numbers.
        "label": "tcpestats: a reading is believed while counting is off",
        "file": "beantester/tcpestats.py",
        "old": "        if counting != 1:\n",
        "new": "        if False:\n",
        "test": "test_a_reading_is_believed_only_while_both_kinds_count",
    },
    {
        "label": "tcpestats: the reason for a refusal is read from the number",
        "file": "beantester/tcpestats.py",
        "old": "            return Reading(REFUSED if system.is_admin() else NEEDS_ADMIN, code=code)\n",
        "new": "            return Reading(NEEDS_ADMIN if code == 5 else REFUSED, code=code)\n",
        "test": "test_a_refusal_to_count_is_named_by_the_token_not_by_the_number",
    },
    {
        "label": "tcpestats: a connection in TIME_WAIT (50) reads as a failure, not ended",
        "file": "beantester/tcpestats.py",
        "old": "    return code in (ERROR_NOT_FOUND, ERROR_NOT_SUPPORTED)\n",
        "new": "    return code == ERROR_NOT_FOUND\n",
        "test": "test_an_ended_connection_answers_1168_or_50_and_anything_else_is_a_failure",
    },
    {
        "label": "tcpestats: a round trip not measured yet reads as 0 ms",
        "file": "beantester/tcpestats.py",
        "old": "    measured = path.CountRtt > 0\n",
        "new": "    measured = True\n",
        "test": "test_round_trips_are_unknown_until_windows_measured_one",
    },
    # TCP health on Linux (2026-10-27): tcp_info through sock_diag, by the list's id.
    {
        # Measured: an orphan in FIN_WAIT2 is answered without tcp_info.
        "label": "tcpestats: on Linux a connection its program closed reads as open",
        "file": "beantester/tcpestats.py",
        "old": "        if code == ENOENT or (code == 0 and (found.info is None or found.state in _NOT_OPEN)):\n",
        "new": "        if code == ENOENT or (code == 0 and found.state in _NOT_OPEN):\n",
        "test": "test_a_reading_is_asked_by_the_handle_alone_and_ends_where_the_kernel_says_so",
    },
    {
        "label": "tcpestats: on Linux a connection that is gone reads as a failure",
        "file": "beantester/tcpestats.py",
        "old": "        if code == ENOENT or (code == 0 and (found.info is None or found.state in _NOT_OPEN)):\n",
        "new": "        if code == 0 and (found.info is None or found.state in _NOT_OPEN):\n",
        "test": "test_a_reading_is_asked_by_the_handle_alone_and_ends_where_the_kernel_says_so",
    },
    {
        "label": "tcpestats: on Linux the listener's answer is read as the connection's",
        "file": "beantester/tcpestats.py",
        "old": "_NOT_OPEN = frozenset({\"TIME_WAIT\", \"CLOSED\", \"LISTEN\"})\n",
        "new": "_NOT_OPEN = frozenset({\"TIME_WAIT\", \"CLOSED\"})\n",
        "test": "test_a_listener_answering_for_a_connection_is_never_its_numbers",
    },
    {
        # "< 1 ms" means under one: 0.999 ms rounded to the nearest would say 1.
        "label": "tcpestats: on Linux round trips are rounded to the nearest ms",
        "file": "beantester/tcpestats.py",
        "old": "    return value // US_PER_MS\n",
        "new": "    return round(value / US_PER_MS)\n",
        "test": "test_a_round_trip_linux_has_not_measured_yet_is_said_so",
    },
    {
        "label": "tcpestats: on Linux a round trip of 0 reads as one under a millisecond",
        "file": "beantester/tcpestats.py",
        "old": "    measured = bool(info.get(\"rtt\"))\n",
        "new": "    measured = True\n",
        "test": "test_a_round_trip_linux_has_not_measured_yet_is_said_so",
    },
    {
        "label": "tcpestats: a field an older kernel lacks reads as 0",
        "file": "beantester/tcpestats.py",
        "old": "    absent = LINUX_ABSENT | {field for field, name in _FROM_KERNEL.items() if name not in info}\n",
        "new": "    absent = LINUX_ABSENT\n",
        "test": "test_an_older_kernel_without_a_field_has_no_row_for_it",
    },
    {
        "label": "tcpestats: watching on Linux is said to need administrator rights",
        "file": "beantester/tcpestats.py",
        "old": "    return sys.platform.startswith(\"win\")\n",
        "new": "    return True\n",
        "test": "test_linux_is_asked_whether_it_lists_and_never_needs_rights",
    },
    {
        "label": "tcpestats: Linux has TCP health without its kernel being asked",
        "file": "beantester/tcpestats.py",
        "old": "    return sys.platform.startswith(\"linux\") and _Linux().can_list()\n",
        "new": "    return sys.platform.startswith(\"linux\")\n",
        "test": "test_linux_is_asked_whether_it_lists_and_never_needs_rights",
    },
    {
        # psutil writes a dual-stack socket as ::ffff:, the row not: GONE.
        "label": "tcpestats: a Connections row on Linux is looked up in psutil's table",
        "file": "beantester/tcpestats.py",
        "old": "        return _Linux().rows()\n",
        "new": "        return portmap.socket_rows()\n",
        "test": "test_a_connections_row_is_looked_up_in_the_kernels_list_on_linux",
    },
    {
        "label": "tcpestats: on Linux two sockets with one connection's numbers: one is guessed",
        "file": "beantester/tcpestats.py",
        "old": "        if len(found) > 1:\n",
        "new": "        if False:\n",
        "test": "test_a_connection_not_in_the_list_or_named_twice_is_not_guessed_at",
    },
    {
        "label": "tcpestats: a dual-stack socket is not found by psutil's spelling",
        "file": "beantester/tcpestats.py",
        "old": "    return getattr(address, \"ipv4_mapped\", None) or address\n",
        "new": "    return address\n",
        "test": "test_a_socket_opened_as_ipv6_is_found_by_either_spelling",
    },
    {
        # A failed watch carries no handle and is read again: None.kernel_family was an
        # AttributeError recorded as a fault, and the connection never came back.
        "label": "tcpestats: on Linux a watch that found no socket is read by no id",
        "file": "beantester/tcpestats.py",
        "old": "        if handle is None:\n",
        "new": "        if False:\n",
        "test": "test_a_watch_that_found_no_socket_looks_for_it_again",
    },
    {
        "label": "linux smoke: the TCP health client counts a closed far end as data",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "    \"            raise ConnectionError('the far end closed ' + when)\\n\"\n",
        "new": "    \"            break\\n\"\n",
        "test": "test_the_tcp_health_client_stops_when_the_far_end_closes",
    },
    {
        "label": "tcpestats: a list the Linux kernel refused is a fault of the program",
        "file": "beantester/tcpestats.py",
        "old": "            return Reading(FAILED, detail=str(exc))\n",
        "new": "            raise\n",
        "test": "test_what_the_kernel_refuses_is_said_in_its_words_and_never_raised",
    },
    {
        "label": "sockdiag: a lookup asks without tcp_info",
        "file": "beantester/sockdiag.py",
        "old": "                           EVERY_STATE, INFO))\n",
        "new": "                           EVERY_STATE))\n",
        "test": "test_one_socket_is_looked_up_by_its_id_and_its_tcp_info_reads_as_ss_read_it",
    },
    {
        # Measured on route get: no DUMP and no ACK = no end to the answer.
        "label": "sockdiag: a lookup asks with no end to its answer",
        "file": "beantester/sockdiag.py",
        "old": "    replies = talk(request(SOCK_DIAG_BY_FAMILY, NLM_F_REQUEST | NLM_F_ACK, kernel_family, sid,\n",
        "new": "    replies = talk(request(SOCK_DIAG_BY_FAMILY, NLM_F_REQUEST, kernel_family, sid,\n",
        "test": "test_one_socket_is_looked_up_by_its_id_and_its_tcp_info_reads_as_ss_read_it",
    },
    {
        "label": "sockdiag: a field past an older kernel's tcp_info is read",
        "file": "beantester/sockdiag.py",
        "old": "            if at + shape.size <= len(raw)}\n",
        "new": "            if True}\n",
        "test": "test_an_older_kernels_shorter_tcp_info_has_only_the_fields_inside_it",
    },
    {
        "label": "sockdiag: a socket that keeps no tcp_info reads as one with it",
        "file": "beantester/sockdiag.py",
        "old": "    return 0, Found(_socket(answers[0]).state, info[0] if info else None)\n",
        "new": "    return 0, Found(_socket(answers[0]).state, info[0] if info else b\"\")\n",
        "test": "test_a_socket_that_keeps_no_tcp_info_or_is_gone_is_answered_so",
    },
    {
        "label": "sockdiag: whether the kernel lists is asked with a list of every socket",
        "file": "beantester/sockdiag.py",
        "old": "                                 sockid(), NO_STATES, INFO))) == 0\n",
        "new": "                                 sockid(), CONNECTED, INFO))) == 0\n",
        "test": "test_whether_the_kernel_lists_tcp_sockets_is_asked_with_a_list_of_nothing",
    },
    {
        "label": "sockdiag: two answers for one id: the first is taken",
        "file": "beantester/sockdiag.py",
        "old": "    if len(answers) != 1:\n",
        "new": "    if not answers:\n",
        "test": "test_a_lookup_that_does_not_add_up_is_an_error",
    },
    {
        "label": "tcp health: Linux's counters wrap at Windows' 32 bits",
        "file": "beantester/nettools/tcphealth.py",
        "old": "    return 2 ** sample.widths.get(field, 32)\n",
        "new": "    return 2 ** 32\n",
        "test": "test_linux_counters_wrap_at_their_own_widths",
    },
    {
        "label": "tcp health: what a stack does not keep gets a row anyway",
        "file": "beantester/nettools/tcphealth.py",
        "old": "    return all(watch.has(f) if not f.startswith(\"!\") else not watch.has(f[1:]) for f in fields)\n",
        "new": "    return True\n",
        "test": "test_the_details_and_the_report_say_the_numbers_since_watching",
    },
    {
        "label": "tcp health: Linux is said not to have measured its round trip",
        "file": "beantester/nettools/tcphealth.py",
        "old": "        if not self.has(\"rtt_samples\"):\n",
        "new": "        if False:\n",
        "test": "test_a_linux_reading_says_only_what_its_kernel_keeps",
    },
    {
        "label": "tcp health: the report says what Linux does not keep",
        "file": "beantester/nettools/tcphealth.py",
        "old": "    return [text for field, text in parts if watch.has(field)]\n",
        "new": "    return [text for field, text in parts]\n",
        "test": "test_a_linux_reading_says_only_what_its_kernel_keeps",
    },
    {
        "label": "tcp health: the chart draws a line Linux has no numbers for",
        "file": "beantester/nettools/tcphealth.py",
        "old": "    sample = [p[2] for p in points] if watch is None or watch.has(\"sample_rtt\") else []\n",
        "new": "    sample = [p[2] for p in points]\n",
        "test": "test_a_linux_reading_says_only_what_its_kernel_keeps",
    },
    {
        "label": "tcp health: the handle a watch gave is not kept",
        "file": "beantester/nettools/tcphealth.py",
        "old": "            self.handle = reading.handle\n",
        "new": "            pass\n",
        "test": "test_the_handle_a_watch_gave_is_what_its_connection_is_read_by",
    },
    {
        "label": "tcp health: a reading without a handle drops the one kept",
        "file": "beantester/nettools/tcphealth.py",
        "old": "        if reading.handle is not None:\n",
        "new": "        if True:\n",
        "test": "test_the_handle_a_watch_gave_is_what_its_connection_is_read_by",
    },
    {
        "label": "tcp health: a cycle reads without the handle",
        "file": "beantester/nettools/tcphealth.py",
        "old": "    return Result(tuple(added), {key_of(c): read(c, handle=handle) for c, handle in watched})\n",
        "new": "    return Result(tuple(added), {key_of(c): read(c) for c, handle in watched})\n",
        "test": "test_the_handle_a_watch_gave_is_what_its_connection_is_read_by",
    },
    {
        "label": "tcp health: Linux is told to start as administrator",
        "file": "beantester/nettools/tcphealth.py",
        "old": "    if tcpestats.needs_rights() and not driver.is_admin():\n",
        "new": "    if not driver.is_admin():\n",
        "test": "test_no_note_about_rights_where_watching_needs_none",
    },
    {
        "label": "tcp health: a Connections row is looked up in psutil's table on Linux",
        "file": "beantester/nettools/tcphealth.py",
        "old": "                table = _table(rows or tcpestats.socket_rows)\n",
        "new": "                table = _table(rows or portmap.socket_rows)\n",
        "test": "test_a_connections_row_is_looked_up_in_the_systems_own_table",
    },
    {
        "label": "tcp health: Linux gets Windows' help sheet",
        "file": "beantester/gui/toolbox/tcphealth.py",
        "old": "    return HELP_LINUX if _is_linux(platform) else HELP\n",
        "new": "    return HELP\n",
        "test": "test_linux_has_its_own_sheet_tips_and_legend_and_windows_keeps_its_keys",
    },
    {
        "label": "tcp health: Linux's legend names a line its chart does not draw",
        "file": "beantester/gui/toolbox/tcphealth.py",
        "old": "    return LEGEND_LINUX if _is_linux(platform) else LEGEND\n",
        "new": "    return LEGEND\n",
        "test": "test_linux_has_its_own_sheet_tips_and_legend_and_windows_keeps_its_keys",
    },
    {
        "label": "tcp health: Linux's column tips name Windows",
        "file": "beantester/gui/toolbox/tcphealth.py",
        "old": "    return TIPS_LINUX if _is_linux(platform) else TIPS\n",
        "new": "    return TIPS\n",
        "test": "test_linux_has_its_own_sheet_tips_and_legend_and_windows_keeps_its_keys",
    },
    {
        "label": "tcp health: Linux's Stop tip names Windows",
        "file": "beantester/gui/toolbox/tcphealth.py",
        "old": "    return STOP_TIP_LINUX if _is_linux(platform) else STOP_TIP\n",
        "new": "    return STOP_TIP\n",
        "test": "test_linux_has_its_own_sheet_tips_and_legend_and_windows_keeps_its_keys",
    },
    {
        "label": "linux smoke: TCP health's numbers are not held against ss",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "        if watched.get(name) != value:\n",
        "new": "        if False:\n",
        "test": "test_every_broken_tcp_health_reading_is_named",
    },
    {
        "label": "linux smoke: the latency TCP health saw is not judged",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "    if during.get(\"state\") != \"ok\" or srtt is None or not 0.6 * added <= srtt <= 5 * added:\n",
        "new": "    if during.get(\"state\") != \"ok\" or srtt is None:\n",
        "test": "test_every_broken_tcp_health_reading_is_named",
    },
    {
        "label": "linux smoke: a connection still open once closed passes",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "    if during.get(\"closed\") != \"ended\":\n",
        "new": "    if False:\n",
        "test": "test_every_broken_tcp_health_reading_is_named",
    },
    {
        "label": "tcp health: a 32-bit counter that wrapped reads as a huge drop",
        "file": "beantester/nettools/tcphealth.py",
        "old": "    return (getattr(new, field) - getattr(old, field)) % _span(new, field)\n",
        "new": "    return getattr(new, field) - getattr(old, field)\n",
        "test": "test_counters_are_differences_from_the_first_reading_and_wrap_at_32_bits",
    },
    {
        "label": "tcp health: a counter that wraps twice while watched keeps only its last step",
        "file": "beantester/nettools/tcphealth.py",
        "old": "                self.counted[field] += _grown(self.last, sample, field)\n",
        "new": "                self.counted[field] = _grown(self.last, sample, field)\n",
        "test": "test_a_counter_that_wraps_twice_while_watched_keeps_both_wraps",
    },
    {
        "label": "tcp health: a port taken by a new connection mixes its numbers in",
        "file": "beantester/nettools/tcphealth.py",
        "old": "        if reading.state == tcpestats.OK and self.last is not None and _went_back(\n",
        "new": "        if False and _went_back(\n",
        "test": "test_a_port_taken_by_a_new_connection_stops_the_watch_instead_of_mixing_numbers",
    },
    {
        "label": "tcp health: an ended connection is read again",
        "file": "beantester/nettools/tcphealth.py",
        "old": "FINAL = frozenset({tcpestats.ENDED, tcpestats.NEEDS_ADMIN, tcpestats.REFUSED, STOPPED})\n",
        "new": "FINAL = frozenset({tcpestats.NEEDS_ADMIN, tcpestats.REFUSED, STOPPED})\n",
        "test": "test_an_ended_connection_keeps_its_last_numbers_and_is_read_no_more",
    },
    {
        "label": "tcp health: the socket table is read once per Connections row",
        "file": "beantester/nettools/tcphealth.py",
        "old": "            if table is None:\n",
        "new": "            if True:\n",
        "test": "test_a_cycle_reads_the_socket_table_once_and_only_for_connections_rows",
    },
    {
        # A run waiting behind another is REPLACED (ToolJob): the request in it is lost.
        "label": "tcp health: a run is started while one is out",
        "file": "beantester/gui/toolbox/tcphealth.py",
        "old": "        if self.job.busy() or not self.list.busy():\n",
        "new": "        if not self.list.busy():\n",
        "test": "test_connections_asked_in_quick_succession_all_reach_the_list",
    },
    {
        "label": "tcp health: the numbers are read while another page is on screen",
        "file": "beantester/gui/toolbox/tcphealth.py",
        "old": "        if self.list.pending or self.background.get() or self._on_screen():\n",
        "new": "        if True:\n",
        "test": "test_the_numbers_are_read_while_on_screen_or_in_the_background_and_never_after_the_end",
    },
    {
        "label": "tcp health: the socket table offers it for a listener and TIME_WAIT",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        if not (s and offered(s.proto, s.remote_ip, s.state)):\n",
        "new": "        if not s:\n",
        "test": "test_show_tcp_health_from_the_socket_table_watches_that_connection",
    },
    {
        "label": "tcp health: the Connections page offers it for UDP",
        "file": "beantester/gui/pages/conns.py",
        "old": "            set_menu_entry_available(self.menu, self.HEALTH_INDEX, tcphealth.offered(\n"
               "                selected.get(\"proto\"), selected.get(\"remote_ip\")))\n",
        "new": "            set_menu_entry_available(self.menu, self.HEALTH_INDEX, True)\n",
        "test": "test_connection_menu_offers_tcp_health_for_tcp_over_both_families",
    },
    {
        # MEASURED: with 100 ms or more each way Windows stopped measuring round trips.
        "label": "tcp health: a round trip Windows stopped measuring reads as current",
        "file": "beantester/nettools/tcphealth.py",
        "old": "        return waited if sent and waited >= STALE_S else 0\n",
        "new": "        return 0\n",
        "test": "test_a_round_trip_windows_stopped_measuring_while_data_went_out_is_said_to_be_old",
    },
    {
        "label": "tcp health: the RTT axis near zero marks fractions of a millisecond",
        "file": "beantester/gui/chart.py",
        "old": "RTT_LEAST_PEAK = 4      # ms: the lowest top of the round-trip axis\n",
        "new": "RTT_LEAST_PEAK = 1      # ms: the lowest top of the round-trip axis\n",
        "test": "test_the_rtt_chart_keeps_its_ticks_apart_near_zero_and_says_the_smoothed_value",
    },
    {
        "label": "chart: the readouts of two series are drawn on one line",
        "file": "beantester/gui/chart.py",
        "old": "        c.create_text(right, y0 + scaled(8 + 16 * row), anchor=\"e\", fill=line.color,\n",
        "new": "        c.create_text(right, y0 + scaled(8), anchor=\"e\", fill=line.color,\n",
        "test": "test_the_throughput_chart_draws_the_picture_it_drew_before_the_shared_chart",
    },
    {
        # The socket table writes IPv6 its own way; a Connections row may not.
        "label": "tcprow: an IPv6 address is matched by its spelling",
        "file": "beantester/tcprow.py",
        "old": "        return _bare(a) == _bare(b)\n",
        "new": "        return str(a) == str(b)\n",
        "test": "test_a_connections_row_finds_its_socket_by_the_address_not_by_its_spelling",
    },
    {
        "label": "tcprow: a link-local IPv6 row loses its zone",
        "file": "beantester/tcprow.py",
        "old": "    row.dwLocalScopeId, row.dwRemoteScopeId = _scope(local), _scope(remote)\n",
        "new": "    row.dwLocalScopeId, row.dwRemoteScopeId = 0, 0\n",
        "test": "test_a_zone_becomes_the_scope_id_as_the_socket_table_read_it",
    },
    {
        # The Note column was cut at the smallest window: the growth rides in the value.
        "label": "tcp health: a counter's growth since the last read is not said",
        "file": "beantester/nettools/tcphealth.py",
        "old": "    return f\"{watch.since_watching(field)}{unit}\" + (f\" (+{step})\" if step else \"\")\n",
        "new": "    return f\"{watch.since_watching(field)}{unit}\"\n",
        "test": "test_the_details_and_the_report_say_the_numbers_since_watching",
    },
    {
        "label": "tcp health: the resent column sorts as text",
        "file": "beantester/nettools/tcphealth.py",
        "old": "        resent = watch.since_watching(\"resent_bytes\")\n",
        "new": "        resent = str(watch.since_watching(\"resent_bytes\"))\n",
        "test": "test_the_list_sorts_round_trips_and_counts_as_numbers",
    },
    {
        # Windows counts whole milliseconds: its 0 is a round trip under one.
        "label": "tcp health: a round trip under a millisecond reads as 0 ms",
        "file": "beantester/nettools/tcphealth.py",
        "old": "    return \"< 1\" if value == 0 else str(value)\n",
        "new": "    return str(value)\n",
        "test": "test_a_round_trip_under_a_millisecond_is_said_so_not_as_none",
    },
    {
        "label": "tcp health: the chart's readout says 0 ms",
        "file": "beantester/gui/chart.py",
        "old": "    readout = (T(\"tools.tcphealth.chart_now\", v=rtt_number(round(smoothed[-1])))\n",
        "new": "    readout = (T(\"tools.tcphealth.chart_now\", v=f\"{smoothed[-1]:.0f}\")\n",
        "test": "test_the_rtt_chart_keeps_its_ticks_apart_near_zero_and_says_the_smoothed_value",
    },
    {
        "label": "tcp health: a round trip not measured leaves its list row uncoloured",
        "file": "beantester/nettools/tcphealth.py",
        "old": "    return \"stale\" if watch.unmeasured_for() else \"\"\n",
        "new": "    return \"\"\n",
        "test": "test_a_round_trip_windows_stopped_measuring_while_data_went_out_is_said_to_be_old",
    },
    {
        "label": "tcp health: an ended connection keeps the not-measured marker",
        "file": "beantester/nettools/tcphealth.py",
        "old": "        if self.state != tcpestats.OK or self.last is None or self.measured_at is None:\n",
        "new": "        if self.last is None or self.measured_at is None:\n",
        "test": "test_a_round_trip_windows_stopped_measuring_while_data_went_out_is_said_to_be_old",
    },
    {
        # MEASURED 2026-11-03: DataBytesOut ran 0.1-5% above the data that went out.
        "label": "tcp health: data sent is Windows' own DataBytesOut again",
        "file": "beantester/tcpestats.py",
        "old": "                  path.CurMss, data.ThruBytesAcked + in_flight + path.BytesRetrans,\n",
        "new": "                  path.CurMss, data.DataBytesOut,\n",
        "test": "test_data_sent_is_what_went_out_not_windows_own_byte_count",
    },
    {
        "label": "tcp health: data sent leaves out the data not acknowledged yet",
        "file": "beantester/tcpestats.py",
        "old": "                  path.CurMss, data.ThruBytesAcked + in_flight + path.BytesRetrans,\n",
        "new": "                  path.CurMss, data.ThruBytesAcked + path.BytesRetrans,\n",
        "test": "test_data_sent_is_what_went_out_not_windows_own_byte_count",
    },
    {
        "label": "tcp health: the data in flight ignores the sequence numbers' wrap",
        "file": "beantester/tcpestats.py",
        "old": "    in_flight = (data.SndMax - data.SndUna) % 2 ** 32",
        "new": "    in_flight = data.SndMax - data.SndUna",
        "test": "test_data_sent_is_what_went_out_not_windows_own_byte_count",
    },
    {
        "label": "tcp health: a resend counter's wrap reads as a new connection",
        "file": "beantester/nettools/tcphealth.py",
        "old": "    return _sent_once(new) < _sent_once(old) or new.bytes_in < old.bytes_in\n",
        "new": "    return new.bytes_out < old.bytes_out or new.bytes_in < old.bytes_in\n",
        "test": "test_a_resend_counter_that_wraps_is_neither_a_new_connection_nor_a_huge_number",
    },
    {
        "label": "tcp health: data sent is one counter across the resends' wrap",
        "file": "beantester/nettools/tcphealth.py",
        "old": "    if field == \"bytes_out\":\n",
        "new": "    if False:\n",
        "test": "test_a_resend_counter_that_wraps_is_neither_a_new_connection_nor_a_huge_number",
    },
    {
        "label": "tcp health: the list is drawn without the rows' colours",
        "file": "beantester/gui/toolbox/tcphealth.py",
        "old": "                             tag_of=tcphealth.tag_of)\n",
        "new": "                             tag_of=None)\n",
        "test": "test_a_round_trip_not_measured_colours_its_row_on_the_list",
    },
    {
        "label": "tcpreset: two matching connections are guessed between",
        "file": "beantester/tcpreset.py",
        "old": "    if len(found) > 1:\n",
        "new": "    if len(found) > 2:\n",
        "test": "test_none_is_gone_two_are_ambiguous_and_neither_calls_windows",
    },
    {
        "label": "tcpreset: a refused reset reads as done",
        "file": "beantester/tcpreset.py",
        "old": "        if code == 0:\n",
        "new": "        if code in (0, 317):\n",
        "test": "test_a_refusal_is_named_by_the_token_not_by_the_number",
    },
    {
        "label": "tcpreset: the reason for a refusal is read from the number",
        "file": "beantester/tcpreset.py",
        "old": "        return Outcome(REFUSED if self.is_admin() else NEEDS_ADMIN, found.state, code)\n",
        "new": "        return Outcome(NEEDS_ADMIN if code == 317 else REFUSED, found.state, code)\n",
        "test": "test_a_refusal_is_named_by_the_token_not_by_the_number",
    },
    {
        "label": "tcpreset: an IPv6 target reads the socket table",
        "file": "beantester/tcpreset.py",
        "old": "    if not resettable(\"TCP\", target.remote_ip, system):\n",
        "new": "    if False:\n",
        "test": "test_what_cannot_be_asked_ends_in_an_outcome_never_a_raise",
    },
    {
        "label": "tcpreset: an unreadable table reads as a closed connection",
        "file": "beantester/tcpreset.py",
        "old": "    except portmap.SocketTableUnavailable:\n        return Outcome(UNREADABLE)\n",
        "new": "    except portmap.SocketTableUnavailable:\n        return Outcome(GONE)\n",
        "test": "test_what_cannot_be_asked_ends_in_an_outcome_never_a_raise",
    },
    {
        "label": "tcpreset: a table that did not answer reads as a closed connection",
        "file": "beantester/tcpreset.py",
        "old": "    if IPV4_TCP in failed:\n",
        "new": "    if False:\n",
        "test": "test_a_table_that_did_not_answer_is_said_and_not_taken_for_closed",
    },
    {
        "label": "tcpreset: a fault escapes onto a thread nobody watches",
        "file": "beantester/tcpreset.py",
        "old": "    except Exception as exc:\n",
        "new": "    except OSError as exc:\n",
        "test": "test_what_cannot_be_asked_ends_in_an_outcome_never_a_raise",
    },
    {
        # MEASURED 2026-10-26: by its numbers alone the kernel took the LISTENER.
        "label": "tcpreset: Linux destroys a socket by its numbers, not its cookie",
        "file": "beantester/tcpreset.py",
        "old": "        code = self.destroy(found.kernel_family, found.sockid)\n",
        "new": "        code = self.destroy(found.kernel_family, found.sockid[:40] + bytes([255]) * 8)\n",
        "test": "test_linux_resets_the_one_socket_by_its_id_with_the_cookie_in_it",
    },
    {
        # Without NLM_F_ACK a destroy that worked is answered with nothing at all.
        "label": "tcpreset: Linux's destroy asks for no answer",
        "file": "beantester/tcpreset.py",
        "old": "            SOCK_DESTROY, sockdiag.NLM_F_REQUEST | sockdiag.NLM_F_ACK, kernel_family, sid)))\n",
        "new": "            SOCK_DESTROY, sockdiag.NLM_F_REQUEST, kernel_family, sid)))\n",
        "test": "test_linux_resets_the_one_socket_by_its_id_with_the_cookie_in_it",
    },
    {
        "label": "tcpreset: Linux resets a connection still opening or closing",
        "file": "beantester/tcpreset.py",
        "old": "        if found.state not in RESETS:\n",
        "new": "        if False:\n",
        "test": "test_linux_resets_only_where_the_other_end_gets_a_reset",
    },
    {
        "label": "tcpreset: a kernel without SOCK_DESTROY is said to have one",
        "file": "beantester/tcpreset.py",
        "old": "            return self.destroy(sockdiag.LINUX_AF_INET, NOBODY) == ENOENT\n",
        "new": "            return self.destroy(sockdiag.LINUX_AF_INET, NOBODY) in (ENOENT, 95)\n",
        "test": "test_linux_has_a_reset_when_its_kernel_destroys_sockets",
    },
    {
        "label": "tcpreset: on Linux a missing right reads as a failure",
        "file": "beantester/tcpreset.py",
        "old": "        if code == EPERM:\n",
        "new": "        if False:\n",
        "test": "test_linux_names_each_answer_of_the_kernel",
    },
    {
        "label": "tcpreset: on Linux a socket gone since the list reads as reset",
        "file": "beantester/tcpreset.py",
        "old": "            return Outcome(RESET if code == 0 else GONE)    # ENOENT: closed since the read\n",
        "new": "            return Outcome(RESET)\n",
        "test": "test_linux_names_each_answer_of_the_kernel",
    },
    {
        "label": "tcpreset: on Linux a list the kernel refused reads as a closed connection",
        "file": "beantester/tcpreset.py",
        "old": "            raise portmap.SocketTableUnavailable(\"missing\", str(exc)) from exc\n",
        "new": "            return [], []\n",
        "test": "test_linux_guesses_nothing_and_reads_no_missing_list_as_closed",
    },
    {
        "label": "sockdiag: a socket opened as IPv6 for an IPv4 address keeps the mapped form",
        "file": "beantester/sockdiag.py",
        "old": "    return str(getattr(address, \"ipv4_mapped\", None) or address)\n",
        "new": "    return str(address)\n",
        "test": "test_linux_finds_a_socket_opened_as_ipv6_for_an_ipv4_address",
    },
    {
        "label": "sockdiag: the IPv6 list is never asked for",
        "file": "beantester/sockdiag.py",
        "old": "    for family in (LINUX_AF_INET, LINUX_AF_INET6):\n",
        "new": "    for family in (LINUX_AF_INET,):\n",
        "test": "test_the_kernels_own_list_reads_as_the_sockets_said_of_themselves",
    },
    {
        "label": "sockdiag: ports are read in the machine's byte order",
        "file": "beantester/sockdiag.py",
        "old": "_PORTS = struct.Struct(\"!HH\")",
        "new": "_PORTS = struct.Struct(\"=HH\")",
        "test": "test_the_kernels_own_list_reads_as_the_sockets_said_of_themselves",
    },
    {
        "label": "netlink: a cut answer is read as the whole list",
        "file": "beantester/netlink.py",
        "old": "            if flags & MSG_TRUNC:\n",
        "new": "            if False:\n",
        "test": "test_what_does_not_add_up_is_an_error_never_a_shorter_list",
    },
    {
        "label": "netlink: a message cut off by its datagram is read as a shorter one",
        "file": "beantester/netlink.py",
        "old": "        if length < HEADER.size or offset + length > len(data):\n",
        "new": "        if length < HEADER.size:\n",
        "test": "test_what_does_not_add_up_is_an_error_never_a_shorter_list",
    },
    {
        "label": "sockdiag: a list the kernel refused reads as an empty one",
        "file": "beantester/sockdiag.py",
        "old": "        if code:\n",
        "new": "        if False:\n",
        "test": "test_a_list_the_kernel_refuses_is_an_error_for_both_families",
    },
    {
        "label": "netlink: an answer from another port is read as the kernel's",
        "file": "beantester/netlink.py",
        "old": "            if sender[0] != KERNEL:\n",
        "new": "            if False:\n",
        "test": "test_an_answer_that_does_not_add_up_is_an_error_never_a_shorter_list",
    },
    {
        "label": "netlink: a list the kernel says changed is not marked so",
        "file": "beantester/netlink.py",
        "old": "                replies.interrupted |= bool(message_flags & NLM_F_DUMP_INTR)\n",
        "new": "                replies.interrupted |= False\n",
        "test": "test_an_answer_that_does_not_add_up_is_an_error_never_a_shorter_list",
    },
    {
        "label": "netlink: an attribute longer than its message is read short",
        "file": "beantester/netlink.py",
        "old": "        if length < _ATTRIBUTE.size or offset + length > len(data):\n",
        "new": "        if length < _ATTRIBUTE.size:\n",
        "test": "test_an_answer_that_does_not_add_up_is_an_error_never_a_shorter_list",
    },
    {
        "label": "rtnetlink: a route lookup asks for no acknowledgement and waits for ever",
        "file": "beantester/rtnetlink.py",
        "old": "    replies = talk(netlink.message(RTM_GETROUTE, NLM_F_REQUEST | NLM_F_ACK, body))\n",
        "new": "    replies = talk(netlink.message(RTM_GETROUTE, NLM_F_REQUEST, body))\n",
        "test": "test_a_route_lookup_is_what_ip_route_get_asks_and_sends_nothing",
    },
    {
        "label": "rtnetlink: a list that changed while it was read is kept",
        "file": "beantester/rtnetlink.py",
        "old": "        if not interrupted:\n",
        "new": "        if True:\n",
        "test": "test_a_list_that_changed_while_it_was_read_is_read_again_and_then_refused",
    },
    {
        "label": "rtnetlink: no route is an error, not 'no adapter'",
        "file": "beantester/rtnetlink.py",
        "old": "    if code in NO_ROUTE:\n",
        "new": "    if False:\n",
        "test": "test_no_route_is_no_adapter_and_any_other_refusal_an_error",
    },
    {
        "label": "rtnetlink: a kernel without IPv6 cannot list anything",
        "file": "beantester/rtnetlink.py",
        "old": "        if family == LINUX_AF_INET6 and exc.errno == EAFNOSUPPORT:\n",
        "new": "        if False:\n",
        "test": "test_a_kernel_without_ipv6_still_lists_and_a_refused_list_is_an_error",
    },
    {
        "label": "rtnetlink: a refused IPv6 list reads as no IPv6",
        "file": "beantester/rtnetlink.py",
        "old": "        if family == LINUX_AF_INET6 and exc.errno == EAFNOSUPPORT:\n",
        "new": "        if family == LINUX_AF_INET6:\n",
        "test": "test_a_kernel_without_ipv6_still_lists_and_a_refused_list_is_an_error",
    },
    {
        "label": "rtnetlink: a route with several ways out keeps one",
        "file": "beantester/rtnetlink.py",
        "old": "            for way, via in (hops or [(oif, gateway)])]\n",
        "new": "            for way, via in [(oif, gateway)]]\n",
        "test": "test_a_route_with_several_ways_out_is_one_row_per_way",
    },
    {
        "label": "adapters: Linux's UNKNOWN with its link reads as unknown",
        "file": "beantester/adapters.py",
        "old": "    if (link.operstate == IF_OPER_UNKNOWN\n",
        "new": "    if (False\n",
        "test": "test_linux_rows_read_as_the_kernel_holds_them",
    },
    {
        "label": "adapters: on Linux a duplicate reads as tentative",
        "file": "beantester/adapters.py",
        "old": "    if address.flags & IFA_F_DADFAILED:     # it comes with TENTATIVE (measured)\n",
        "new": "    if False:\n",
        "test": "test_linux_says_where_each_address_came_from_and_its_dad_state",
    },
    {
        "label": "adapters: on Linux a deprecated address reads as in use",
        "file": "beantester/adapters.py",
        "old": "    if address.flags & IFA_F_DEPRECATED or address.preferred == 0:\n",
        "new": "    if False:\n",
        "test": "test_linux_says_where_each_address_came_from_and_its_dad_state",
    },
    {
        "label": "adapters: an IPv6 lease is guessed to be the router's",
        "file": "beantester/adapters.py",
        "old": "    return ORIGIN_DHCP if ip.version == 4 else LEASE\n",
        "new": "    return ORIGIN_DHCP if ip.version == 4 else ORIGIN_ROUTER\n",
        "test": "test_linux_says_where_each_address_came_from_and_its_dad_state",
    },
    {
        "label": "adapters: a Linux adapter is keyed by its index",
        "file": "beantester/adapters.py",
        "old": "            \"if:\" + link.name.decode(\"utf-8\", errors=\"backslashreplace\"), link.ifindex,\n",
        "new": "            \"if:\" + str(link.ifindex), link.ifindex,\n",
        "test": "test_linux_rows_read_as_the_kernel_holds_them",
    },
    {
        "label": "adapters: resolved's servers are read when programs do not ask its stub",
        "file": "beantester/adapters.py",
        "old": "        if stubs:\n",
        "new": "        if True:\n",
        "test": "test_linux_reads_resolveds_servers_only_when_programs_ask_its_stub",
    },
    {
        "label": "adapters: more nameservers than glibc asks are shown",
        "file": "beantester/adapters.py",
        "old": "        listed = _nameservers(paths.read_small_file(self._path(RESOLV_CONF)), MAX_NAMESERVERS)\n",
        "new": "        listed = _nameservers(paths.read_small_file(self._path(RESOLV_CONF)), MAX_ENTRIES)\n",
        "test": "test_linux_reads_resolveds_servers_only_when_programs_ask_its_stub",
    },
    {
        "label": "adapters: a link speed is read for an adapter that is down",
        "file": "beantester/adapters.py",
        "old": "        device = self._device(link, status == STATUS_UP)\n",
        "new": "        device = self._device(link, True)\n",
        "test": "test_linux_rows_read_as_the_kernel_holds_them",
    },
    {
        "label": "nettools adapters: the resolver's stub is offered to the Control page",
        "file": "beantester/nettools/adapters.py",
        "old": "        elif server in row.stub_dns:\n",
        "new": "        elif False:\n",
        "test": "test_linux_lists_each_dns_server_at_the_adapter_it_is_asked_through",
    },
    {
        "label": "paths: a file someone else owns is read",
        "file": "beantester/paths.py",
        "old": "        if not stat.S_ISREG(status.st_mode) or (owner is not None and status.st_uid != owner):\n",
        "new": "        if not stat.S_ISREG(status.st_mode):\n",
        "test": "test_a_small_file_is_read_whole_up_to_its_bound",
    },
    {
        "label": "proxy: under sudo the desktop asked is root's",
        "file": "beantester/proxy.py",
        "old": "        if self.uid != self.own_uid:\n",
        "new": "        if False:\n",
        "test": "test_under_sudo_the_desktop_asked_is_the_persons_and_nothing_else_reaches_the_child",
    },
    {
        "label": "proxy: gsettings gets this process's environment",
        "file": "beantester/proxy.py",
        "old": "                          timeout=GSETTINGS_WAIT_S, env=env, check=False)\n",
        "new": "                          timeout=GSETTINGS_WAIT_S, check=False)\n",
        "test": "test_the_one_program_started_gets_nothing_of_this_process",
    },
    {
        "label": "proxy: the desktop proxy's password is read",
        "file": "beantester/proxy.py",
        "old": "        if len(parts) != 3 or parts[1] in GNOME_SECRETS:\n",
        "new": "        if len(parts) != 3:\n",
        "test": "test_the_desktops_manual_proxy_reads_as_the_servers_and_what_goes_around",
    },
    {
        "label": "proxy: a system without GNOME reads as a failure",
        "file": "beantester/proxy.py",
        "old": "        if \"No such schema\" in said or \"'memory' GSettings backend\" in said:\n",
        "new": "        if False:\n",
        "test": "test_a_system_without_the_desktops_settings_has_no_such_part",
    },
    {
        "label": "proxy: an unknown desktop proxy mode reads as none",
        "file": "beantester/proxy.py",
        "old": "    raise ValueError(f\"gsettings: a proxy mode this program does not know: {mode!r}\")\n",
        "new": "    return NOTHING\n",
        "test": "test_each_mode_of_the_desktop_reads_as_windows_reads_its_own",
    },
    {
        "label": "proxy: a person's variable over every account's does not say so",
        "file": "beantester/proxy.py",
        "old": "                                        replaces=scope == \"user\" and name in machine)\n",
        "new": "                                        replaces=False)\n",
        "test": "test_the_variables_come_from_every_file_a_new_program_gets_them_from",
    },
    {
        "label": "proxy: Linux reads WinHTTP's part",
        "file": "beantester/proxy.py",
        "old": "    machine, machine_error = (_part(native.machine, \"proxy.machine\") if has_machine\n",
        "new": "    machine, machine_error = (_part(native.machine, \"proxy.machine\") if True\n",
        "test": "test_a_gsettings_that_fails_costs_only_the_desktops_part",
    },
    {
        "label": "nettools proxy: a part the system lacks reads as unreadable",
        "file": "beantester/nettools/proxy.py",
        "old": "                or (reading.machine is None and reading.machine_error)\n",
        "new": "                or (reading.machine is None)\n",
        "test": "test_a_gsettings_that_fails_costs_only_the_desktops_part",
    },
    {
        "label": "nettools proxy: Windows' curl is told it skips HTTP_PROXY",
        "file": "beantester/nettools/proxy.py",
        "old": "        if reading.system == \"linux\" and variable.name == CURL_SKIPS:\n",
        "new": "        if variable.name == CURL_SKIPS:\n",
        "test": "test_the_rows_and_the_report_say_linuxs_places",
    },
    {
        "label": "nettools proxy: Linux shows a WinHTTP row",
        "file": "beantester/nettools/proxy.py",
        "old": "    if machine is None and not reading.machine_error:\n",
        "new": "    if False:\n",
        "test": "test_the_rows_and_the_report_say_linuxs_places",
    },
    {
        "label": "nettools proxy: an uppercase variable on Linux sends nowhere",
        "file": "beantester/nettools/proxy.py",
        "old": "    return variable.name.upper() in PROXY_VARIABLES\n",
        "new": "    return variable.name in PROXY_VARIABLES\n",
        "test": "test_the_rows_and_the_report_say_linuxs_places",
    },
    {
        "label": "adapters panel: Linux is shown Windows' sheet",
        "file": "beantester/gui/toolbox/adapters.py",
        "old": "    return HELP_LINUX if _is_linux(platform) else HELP\n",
        "new": "    return HELP\n",
        "test": "test_only_the_sheet_and_two_tips_are_linuxs_own_and_windows_keeps_its_keys",
    },
    {
        "label": "diagnostics panel: Linux's proxy box says WinHTTP",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "        return BOX_TIPS_LINUX.get(box.section, box.tip)\n",
        "new": "        return box.tip\n",
        "test": "test_only_the_sheet_and_two_tips_are_linuxs_own_and_windows_keeps_its_keys",
    },
    {
        "label": "smoke: the Adapters phase does not compare DAD states",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "    if mine[3] != _ip_dad(theirs):\n",
        "new": "    if False:\n",
        "test": "test_every_broken_adapters_reading_is_named",
    },
    {
        "label": "smoke: the Adapters phase passes a namespace without its states",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "        if states and not any(x[0] == ip and x[field] == value for x in mine.values()):\n",
        "new": "        if False:\n",
        "test": "test_every_broken_adapters_reading_is_named",
    },
    {
        "label": "adapters: a resolver file it may not read costs the whole list",
        "file": "beantester/adapters.py",
        "old": "        except OSError as exc:      # a resolver file it may not read costs the DNS servers only\n",
        "new": "        except ValueError as exc:\n",
        "test": "test_a_resolver_file_it_may_not_read_costs_the_dns_servers_only",
    },
    {
        "label": "proxy: an empty variable reads as a proxy in use",
        "file": "beantester/proxy.py",
        "old": "                     if name in values and values[name].value)\n",
        "new": "                     if name in values)\n",
        "test": "test_an_empty_variable_unsets_it_and_sends_nobody_anywhere",
    },
    {
        "label": "proxy: gsettings and setpriv are looked up on this process's PATH",
        "file": "beantester/proxy.py",
        "old": "    return shutil.which(name, path=CHILD_PATH)\n",
        "new": "    return shutil.which(name)\n",
        "test": "test_the_programs_started_are_found_where_the_child_looks_never_on_this_path",
    },
    {
        "label": "proxy: an empty home is looked up instead",
        "file": "beantester/proxy.py",
        "old": "        self.home = home if home is not None else paths.home_of(self.uid)\n",
        "new": "        self.home = home or paths.home_of(self.uid)\n",
        "test": "test_under_sudo_the_desktop_asked_is_the_persons_and_nothing_else_reaches_the_child",
    },
    {
        "label": "smoke: the Adapters phase does not compare indexes",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "    if mine[\"index\"] != theirs.get(\"ifindex\"):\n",
        "new": "    if False:\n",
        "test": "test_every_broken_adapters_reading_is_named",
    },
    {
        "label": "smoke: the machine's own addresses go into the log",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "        said = (f\"{len(differ)}, on {sorted({key[0] for key in differ})}\" if private\n",
        "new": "        said = (str(differ) if private\n",
        "test": "test_every_broken_adapters_reading_is_named",
    },
    {
        "label": "conns: Linux is told Windows' sentences",
        "file": "beantester/gui/field_actions.py",
        "old": "    return RESET_LOG_LINUX if (platform or sys.platform).startswith(\"linux\") else RESET_LOG\n",
        "new": "    return RESET_LOG\n",
        "test": "test_a_connection_reset_runs_off_the_ui_thread_and_says_how_it_ended",
    },
    {
        "label": "conns: a reset's sentence is not the system's own",
        "file": "beantester/gui/field_actions.py",
        "old": "    app.log(T(reset_log().get(outcome.kind, \"log.conn_reset_failed\"),\n",
        "new": "    app.log(T(RESET_LOG.get(outcome.kind, \"log.conn_reset_failed\"),\n",
        "test": "test_a_connection_reset_runs_off_the_ui_thread_and_says_how_it_ended",
    },
    {
        "label": "conns: the row menu offers a reset for a row Windows cannot reset",
        "file": "beantester/gui/field_actions.py",
        "old": "        row.get(\"proto\"), row.get(\"remote_ip\"))\n",
        "new": "        row.get(\"proto\"), row.get(\"remote_ip\")) or True\n",
        "test": "test_connection_menu_offers_a_reset_only_for_tcp_over_ipv4",
    },
    {
        "label": "conns: a connection reset runs on the UI thread",
        "file": "beantester/gui/field_actions.py",
        "old": "    worker.start()\n",
        "new": "    _reset_and_say(app, target)\n",
        "test": "test_a_connection_reset_runs_off_the_ui_thread_and_says_how_it_ended",
    },
    {
        "label": "conns: a refused reset says another outcome's sentence",
        "file": "beantester/gui/field_actions.py",
        "old": "             tcpreset.REFUSED: \"log.conn_reset_refused\",\n",
        "new": "             tcpreset.REFUSED: \"log.conn_reset_failed\",\n",
        "test": "test_a_connection_reset_runs_off_the_ui_thread_and_says_how_it_ended",
    },
    {
        "label": "adapters: the tool reads the system when the window opens",
        "file": "beantester/gui/toolbox/adapters.py",
        "old": "        self._sync_buttons()\n\n    # -- building",
        "new": "        self._sync_buttons()\n        self.read()\n\n    # -- building",
        "test": "test_the_adapters_are_read_when_first_looked_at_and_the_way_out_comes_first",
    },
    {
        "label": "adapters: a refresh forgets the chosen adapter",
        "file": "beantester/gui/toolbox/adapters.py",
        "old": "        chosen = self.memory.get(\"adapter\")\n",
        "new": "        chosen = None\n",
        "test": "test_the_chosen_adapter_shows_its_details_and_outlives_a_refresh_and_a_rebuild",
    },
    {
        # The table does not report its own write as a choice: without this the menu
        # copied the adapter chosen BEFORE the right click.
        "label": "adapters: the list menu copies the adapter chosen before the right click",
        "file": "beantester/gui/toolbox/adapters.py",
        "old": "        if keys and keys[0] != self.memory.get(\"adapter\"):\n",
        "new": "        if False:\n",
        "test": "test_the_list_menu_copies_the_one_adapter_the_right_click_chose",
    },
    {
        "label": "adapters: one adapter's copy loses the time it was read",
        "file": "beantester/nettools/adapters.py",
        "old": "    return \"\\n\".join([f\"network adapter, read {_read_at(read_at)}\", "
               "*adapter_lines(adapter)])",
        "new": "    return \"\\n\".join(adapter_lines(adapter))",
        "test": "test_one_adapter_is_copied_in_the_reports_own_words_under_its_read_time",
    },
    {
        "label": "adapters: limiting to a gateway empties the port the person set",
        "file": "beantester/gui/toolbox/details.py",
        "old": "            fill_field(self.app, \"dst_ip\", detail.address, self.limited_key)\n",
        "new": "            self.app.set_destination(detail.address, \"\")\n",
        "test": "test_the_details_menu_copies_a_value_and_limits_to_a_gateway_keeping_the_port",
    },
    {
        "label": "sortable tree: pressing the chosen row again tells the page again",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        if self.on_select is not None and tuple(self._selected) != before:\n",
        "new": "        if self.on_select is not None:\n",
        "test": "test_a_person_choosing_rows_is_told_to_the_page_and_the_pages_own_write_is_not",
    },
    {
        "label": "sortable tree: a keyboard choice is not told to the page",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        self._restore_selection()\n        self._selection_moved(before)\n\n"
               "    def _on_key",
        "new": "        self._restore_selection()\n\n    def _on_key",
        "test": "test_a_person_choosing_rows_is_told_to_the_page_and_the_pages_own_write_is_not",
    },
    {
        "label": "links: a cut page button is not seen unless it is the first one",
        "file": "beantester/gui/links.py",
        "old": "               for button in buttons)\n",
        "new": "               for button in buttons[:1])\n",
        "test": "test_the_header_never_clips_a_page_button",
    },
    {
        "label": "links: the header watches only Donate, as it did before GitHub",
        "file": "beantester/gui/app.py",
        "old": "            clipped = links.clipped(buttons)\n",
        "new": "            clipped = links.clipped(buttons[:1])\n",
        "test": "test_the_header_never_clips_a_page_button",
    },
    {
        "label": "links: the header counts the hidden author line twice",
        "file": "beantester/gui/app.py",
        "old": "                spare = width - header.winfo_reqwidth()\n",
        "new": "                spare = width - sum(child.winfo_reqwidth() for child in header.winfo_children())\n",
        "test": "test_the_header_never_clips_a_page_button",
    },
    {
        "label": "links: a browser that did not start is reported as opened",
        "file": "beantester/gui/links.py",
        "old": "    log(f\"{T(page.opened if opened else 'log.page_not_opened')}: {page.url}\")\n",
        "new": "    log(f\"{T(page.opened)}: {page.url}\")\n",
        "test": "test_a_page_button_opens_its_page_and_the_log_says_whether_it_did",
    },
    {
        "label": "links: a browser that raised is reported as opened",
        "file": "beantester/gui/links.py",
        "old": "        log(f\"{T('log.page_not_opened')}: {page.url}\")\n",
        "new": "        log(f\"{T(page.opened)}: {page.url}\")\n",
        "test": "test_a_page_button_opens_its_page_and_the_log_says_whether_it_did",
    },
    {
        "label": "links: the GitHub button opens the support page",
        "file": "beantester/gui/links.py",
        "old": "GITHUB = Page(REPO_URL, \"buttons.github\", \"tips.github\", \"log.github_opened\",\n",
        "new": "GITHUB = Page(SUPPORT_URL, \"buttons.github\", \"tips.github\", \"log.github_opened\",\n",
        "test": "test_a_page_button_opens_its_page_and_the_log_says_whether_it_did",
    },
    {
        "label": "links: the About window has no GitHub button",
        "file": "beantester/gui/panels/about.py",
        "old": "        links.footer_buttons(foot, self.app.log)\n",
        "new": "        links.page_button(foot, links.DONATE, self.app.log).pack(side=\"left\")\n",
        "test": "test_the_about_window_carries_both_page_buttons",
    },
    {
        "label": "appinfo: the GitHub address drifts from the one the site and packages use",
        "file": "beantester/appinfo.py",
        "old": "REPO_URL = \"https://github.com/donislawdev/BeanNetworkTester\"\n",
        "new": "REPO_URL = \"https://github.com/donislawdev/BeanNetworkTester-old\"\n",
        "test": "test_the_github_button_opens_the_repository_the_site_and_packages_name",
    },
    # -- Diagnostics on Linux: its own words, its own boxes (2026-10-21) ---------- #
    {
        "label": "diagnostics: off Windows the cleanup tip describes WinDivert's button",
        "file": "beantester/nettools/diagnostics.py",
        "old": "    return CLEAN_TIP if driver.is_windows() else cleanup_blocker()\n",
        "new": "    return CLEAN_TIP\n",
        "test": "test_the_cleanup_tip_and_the_help_speak_of_the_system_they_run_on",
    },
    {
        "label": "diagnostics: the Linux sheet explains Windows' rows",
        "file": "beantester/nettools/diagnostics.py",
        "old": "    return WINDOWS_HELP if driver.is_windows() else capture_backend.current().DIAGNOSTICS_HELP\n",
        "new": "    return WINDOWS_HELP\n",
        "test": "test_the_cleanup_tip_and_the_help_speak_of_the_system_they_run_on",
    },
    {
        "label": "capture_backend: Linux's Diagnostics sheet says nothing of its rows",
        "file": "beantester/capture_backend.py",
        "old": "    DIAGNOSTICS_HELP: Tuple[str, ...] = (\"tools.diagnostics.help_linux\", CLEANUP_BLOCKER)\n",
        "new": "    DIAGNOSTICS_HELP: Tuple[str, ...] = (CLEANUP_BLOCKER,)\n",
        "test": "test_the_cleanup_tip_and_the_help_speak_of_the_system_they_run_on",
    },
    {
        "label": "diagnostics: the Linux sheet leaves out the kernel row",
        "file": "lang/en.json",
        "old": "    Linux kernel: capturing needs Linux 5.10 or newer.\\n",
        "new": "    The kernel: capturing needs Linux 5.10 or newer.\\n",
        "test": "test_the_linux_help_names_every_row_that_can_stop_a_session",
    },
    {
        "label": "diagnostics: the Linux sheet says root is the only way to capture rights",
        "file": "lang/en.json",
        "old": "    Capture rights: capturing traffic needs root, or the capabilities CAP_BPF, CAP_PERFMON, CAP_NET_ADMIN and CAP_NET_RAW. Start the program with sudo.\\n",
        "new": "    Capture rights: capturing traffic needs root. Start the program with sudo.\\n",
        "test": "test_the_linux_help_names_every_row_that_can_stop_a_session",
    },
    {
        "label": "diagnostics: a report box is offered for a section this system cannot read",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "            offered = capabilities.available(spec.needs)\n",
        "new": "            offered = True\n",
        "test": "test_diagnostics_on_linux_speaks_of_linux_and_greys_out_what_it_cannot_read",
    },
    {
        "label": "diagnostics: a greyed-out box still reaches the report",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "            self.boxes[spec.section] = (box, ticked)\n",
        "new": "            self.boxes[spec.section] = (box, ticked)\n            self.include[spec.section] = ticked\n",
        "test": "test_diagnostics_on_linux_speaks_of_linux_and_greys_out_what_it_cannot_read",
    },
    {
        "label": "diagnostics: the sheet explains a box this system does not offer",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "            + tuple(box.help for box in OPTIONAL_BOXES if capabilities.available(box.needs)))\n",
        "new": "            + tuple(box.help for box in OPTIONAL_BOXES))\n",
        "test": "test_diagnostics_on_linux_speaks_of_linux_and_greys_out_what_it_cannot_read",
    },
    {
        "label": "diagnostics: the cleanup button keeps its Windows tip everywhere",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "                                      diagnostics.cleanup_tip(), self.clean)\n",
        "new": "                                      \"tips.tools_diagnostics_clean\", self.clean)\n",
        "test": "test_diagnostics_on_linux_speaks_of_linux_and_greys_out_what_it_cannot_read",
    },
    {
        "label": "help button: a sheet of several paragraphs runs them together",
        "file": "beantester/gui/dialogs.py",
        "old": "    return \"\\n\\n\".join(T(key) for key in body_key)\n",
        "new": "    return \"\\n\".join(T(key) for key in body_key)\n",
        "test": "test_diagnostics_on_linux_speaks_of_linux_and_greys_out_what_it_cannot_read",
    },
    # -- Ping on Linux (stage 2b): icmpsock, its words in icmp, and what shows them -- #
    {
        # MEASURED on the VM: an error after 5 ms was answered after the whole 2 s wait.
        "label": "ping on Linux: the error queue is read while the socket still waits",
        "file": "beantester/icmpsock.py",
        "old": "    sock.settimeout(0)\n",
        "new": "    sock.settimeout(None)\n",
        "test": "test_an_icmp_error_is_read_from_the_error_queue_at_once",
    },
    {
        "label": "ping on Linux: any echo reply is taken as this request's",
        "file": "beantester/icmpsock.py",
        "old": "        if got is None or got[:3] != (ECHO_REPLY[version], ident, SEQ):\n",
        "new": "        if got is None:\n",
        "test": "test_what_is_not_this_requests_reply_is_passed_over",
    },
    {
        # Ubuntu 24.04 refuses the ping socket to root too: no Ping under sudo there.
        "label": "ping on Linux: the raw socket is never tried",
        "file": "beantester/icmpsock.py",
        "old": "KINDS = (DGRAM, RAW)\n",
        "new": "KINDS = (DGRAM,)\n",
        "test": "test_the_ping_socket_first_and_the_raw_one_when_it_is_refused",
    },
    {
        "label": "ping on Linux: a raw IPv4 reply is read from its IP header",
        "file": "beantester/icmpsock.py",
        "old": "        start = (raw[0] & 0x0F) * 4\n",
        "new": "        start = 0\n",
        "test": "test_a_raw_ipv4_reply_is_read_after_its_ip_header",
    },
    {
        "label": "ping on Linux: the kernel's receive time is not believed",
        "file": "beantester/icmpsock.py",
        "old": "        rtt = stamp - sent_wall if stamped and stamp is not None else None\n",
        "new": "        rtt = None\n",
        "test": "test_a_ping_socket_reply_is_taken_with_its_ttl_and_the_kernels_time",
    },
    {
        "label": "ping on Linux: an ICMP error is read as an errno",
        "file": "beantester/icmpsock.py",
        "old": "            if origin in (SO_EE_ORIGIN_ICMP, SO_EE_ORIGIN_ICMP6):\n",
        "new": "            if False:\n",
        "test": "test_measured_error_queue_entries_read_as_the_kernel_said",
    },
    {
        "label": "ping on Linux: an IPv6 sender is read at the IPv4 offset",
        "file": "beantester/icmpsock.py",
        "old": "        return str(ipaddress.IPv6Address(bytes(raw[8:24])))\n",
        "new": "        return str(ipaddress.IPv6Address(bytes(raw[4:20])))\n",
        "test": "test_measured_error_queue_entries_read_as_the_kernel_said",
    },
    {
        "label": "ping on Linux: a raw IPv4 request goes without its checksum",
        "file": "beantester/icmpsock.py",
        "old": "        head = _HEAD.pack(ECHO_REQUEST[version], 0, checksum(head + sent), ident, SEQ)\n",
        "new": "        head = head\n",
        "test": "test_the_checksum_of_the_request_the_kernel_took",
    },
    {
        "label": "ping on Linux: the socket is left open",
        "file": "beantester/icmpsock.py",
        "old": "    finally:\n        sock.close()\n",
        "new": "    finally:\n        pass\n",
        "test": "test_the_socket_is_closed_whatever_happens",
    },
    {
        # if_nametoindex("") took 7-13 ms as root on Ubuntu 26.04, inside every IPv6 RTT.
        "label": "ping on Linux: an address without a zone asks for the interface ''",
        "file": "beantester/icmpsock.py",
        "old": "    if not zone:\n        return str(address), 0, 0, 0\n",
        "new": "    if False:\n        return str(address), 0, 0, 0\n",
        "test": "test_an_address_without_a_zone_asks_for_no_interface",
    },
    {
        "label": "ping on Linux: the packet is built inside the round trip",
        "file": "beantester/icmpsock.py",
        "old": "    packet, target = request(version, kind, wire_ident, sent), _target(address)\n"
               "    sent_wall, sent_at = clock.time_ns(), clock.monotonic_ns()",
        "new": "    target = _target(address)\n"
               "    sent_wall, sent_at = clock.time_ns(), clock.monotonic_ns()\n"
               "    packet = request(version, kind, wire_ident, sent)",
        "test": "test_the_round_trip_starts_when_the_request_leaves",
    },
    {
        "label": "ping on Linux: the address is made inside the round trip",
        "file": "beantester/icmpsock.py",
        "old": "    packet, target = request(version, kind, wire_ident, sent), _target(address)\n"
               "    sent_wall, sent_at = clock.time_ns(), clock.monotonic_ns()",
        "new": "    packet = request(version, kind, wire_ident, sent)\n"
               "    sent_wall, sent_at = clock.time_ns(), clock.monotonic_ns()\n"
               "    target = _target(address)",
        "test": "test_the_round_trip_starts_when_the_request_leaves",
    },
    {
        "label": "ping on Linux: TTL expired is said as a general failure",
        "file": "beantester/icmp.py",
        "old": "        (3, 4): IP_PACKET_TOO_BIG, (11, 0): IP_TTL_EXPIRED_TRANSIT},\n",
        "new": "        (3, 4): IP_PACKET_TOO_BIG},\n",
        "test": "test_linux_answers_are_said_in_the_words_windows_answers_are",
    },
    {
        "label": "ping on Linux: IPv6's packet too big is taken by its code",
        "file": "beantester/icmp.py",
        "old": "        status = (IP_PACKET_TOO_BIG if version == 6 and kind == ICMPV6_PACKET_TOO_BIG\n",
        "new": "        status = (IP_PACKET_TOO_BIG if False\n",
        "test": "test_linux_answers_are_said_in_the_words_windows_answers_are",
    },
    {
        "label": "ping on Linux: the echo goes to the Windows binding",
        "file": "beantester/icmp.py",
        "old": "        if system is None and sys.platform.startswith(\"linux\"):\n"
               "            system = Sockets()\n",
        "new": "        if False:\n            system = Sockets()\n",
        "test": "test_on_linux_an_echo_goes_through_the_sockets_and_a_given_system_is_kept",
    },
    {
        "label": "ping on Linux: Ping is said to be on every Linux",
        "file": "beantester/icmp.py",
        "old": "    return sys.platform.startswith(\"linux\") and icmpsock.kind() is not None\n",
        "new": "    return sys.platform.startswith(\"linux\")\n",
        "test": "test_ping_is_here_on_windows_and_on_a_linux_that_lets_this_process_send",
    },
    {
        "label": "capabilities: a module's own words for this system are not asked",
        "file": "beantester/capabilities.py",
        "old": "    return (own() if own else None) or capability.reason\n",
        "new": "    return capability.reason\n",
        "test": "test_a_linux_without_the_right_to_ping_says_how_to_get_it",
    },
    {
        "label": "ping on Linux: what it said is hidden behind General failure",
        "file": "beantester/nettools/ping.py",
        "old": "    if echo.said:\n        # Before the numbers",
        "new": "    if False:\n        # Before the numbers",
        "test": "test_what_linux_said_is_shown_and_reported_in_its_own_name",
    },
    {
        "label": "ping on Linux: the report says Windows answered",
        "file": "beantester/nettools/ping.py",
        "old": "    if kind == FAILED and echo.said:\n",
        "new": "    if False:\n",
        "test": "test_what_linux_said_is_shown_and_reported_in_its_own_name",
    },
    {
        "label": "ping on Linux: a zone typed as an interface name is refused",
        "file": "beantester/nettools/ping.py",
        "old": "    if scope is not None and not scope.isdigit() and not _interface(scope):\n",
        "new": "    if scope is not None and not scope.isdigit():\n",
        "test": "test_a_named_zone_is_an_interface_on_linux_and_nowhere_on_windows",
    },
    {
        "label": "ping on Linux: the sheet gives Windows' wait in steps of half a second",
        "file": "beantester/nettools/ping.py",
        "old": "    return LINUX_HELP if sys.platform.startswith(\"linux\") else ()\n",
        "new": "    return WINDOWS_HELP\n",
        "test": "test_the_sheet_has_a_paragraph_about_the_system_it_runs_on",
    },
    {
        "label": "ping: the ? opens the one old body instead of the composed sheet",
        "file": "beantester/gui/toolbox/ping.py",
        "old": "        dialogs.help_button(bar, app.root, \"tools.ping.help_title\", help_keys(),\n",
        "new": "        dialogs.help_button(bar, app.root, \"tools.ping.help_title\", "
               "\"tools.ping.help_body\",\n",
        "test": "test_every_question_mark_opens_its_own_sheet",
    },
    {
        "label": "ping on Linux: the sheet does not say which setting lets a group ping",
        "file": "lang/en.json",
        "old": "lets your group send pings (the setting net.ipv4.ping_group_range). Where it does not",
        "new": "lets your group send pings. Where it does not",
        "test": "test_no_ping_text_linux_shows_names_windows",
    },
    {
        "label": "ping on Linux: the Result column's tip names Windows again",
        "file": "lang/en.json",
        "old": "or what the system or a router on the way said.",
        "new": "or what Windows or a router on the way said.",
        "test": "test_no_ping_text_linux_shows_names_windows",
    },
    {
        # On a Linux that will not let Ping send, the "?" lost the paragraph saying how.
        "label": "ping on Linux: the not-available tab's ? opens the bare first paragraph",
        "file": "beantester/gui/pages/toolbox.py",
        "old": "                            sheet() if sheet else f\"tools.{tool.id}.help_body\",\n",
        "new": "                            f\"tools.{tool.id}.help_body\",\n",
        "test": "test_a_tool_this_system_lacks_says_so_and_builds_nothing",
    },
    {
        # CodeRabbit on #283: a raw pinger may share the identifier, and a ping socket is
        # handed replies by it alone.
        "label": "ping on Linux: a reply from another host is taken as this request's",
        "file": "beantester/icmpsock.py",
        "old": "        if not _from_target(source, address):\n",
        "new": "        if False:\n",
        "test": "test_what_is_not_this_requests_reply_is_passed_over",
    },
    {
        "label": "ping on Linux: as root the not-available words still say to use sudo",
        "file": "beantester/icmp.py",
        "old": "    return NOT_HERE_ROOT if paths.running_as_root() else NOT_HERE_LINUX\n",
        "new": "    return NOT_HERE_LINUX\n",
        "test": "test_a_linux_without_the_right_to_ping_says_how_to_get_it",
    },
    {
        "label": "ping: the ? sheet loses its paragraph about this system",
        "file": "beantester/gui/toolbox/ping.py",
        "old": "    return (HELP_FIRST,) + tuple(ping.platform_help()) + (HELP_LAST,)\n",
        "new": "    return (HELP_FIRST, HELP_LAST)\n",
        "test": "test_a_tool_this_system_lacks_says_so_and_builds_nothing",
    },
    {
        "label": "ping on Linux: the sheet promises sudo without CAP_NET_RAW",
        "file": "lang/en.json",
        "old": "as root it sends through a raw socket, which needs the capability CAP_NET_RAW - some containers take it away.",
        "new": "as root it always sends.",
        "test": "test_no_ping_text_linux_shows_names_windows",
    },
    {
        "label": "linux capture smoke: Ping's socket kind is not judged",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "        if got.get(\"kind\") != kind:\n",
        "new": "        if False:\n",
        "test": "test_every_broken_ping_through_a_session_is_named",
    },
    # -- rows of tabs that fit: narrower sub-tabs, the narrowest window, the check -- #
    {
        # 620 px cut the Tools sub-tabs in every language but Chinese, Windows too.
        "label": "window: the minimum is narrower than the size it opens at",
        "file": "beantester/gui/scaling.py",
        "old": "    w = int(round(FIRST_RUN[0] * factor))\n",
        "new": "    w = int(round(620 * factor))\n",
        "test": "test_the_window_is_never_narrower_than_it_opens",
    },
    {
        # 1920 px at 200% opens 1520 wide; the smallest screen's cap allowed 1326.
        "label": "window: the minimum width ignores the screen it is on",
        "file": "beantester/gui/scaling.py",
        "old": "    room_w = MIN_SUPPORTED[0] if screen_w is None else int(screen_w)\n",
        "new": "    room_w = MIN_SUPPORTED[0]\n",
        "test": "test_the_window_is_never_narrower_than_it_opens",
    },
    {
        # 1280x720 at 125% opens 630 high; the smallest screen's cap is 678.
        "label": "window: the minimum height ignores a screen smaller than supported",
        "file": "beantester/gui/scaling.py",
        "old": "        room_h = min(room_h, int(screen_h))\n",
        "new": "        room_h = min(room_h, MIN_SUPPORTED[1])\n",
        "test": "test_the_window_is_never_narrower_than_it_opens",
    },
    {
        "label": "window: the main window does not say which screen its minimum is for",
        "file": "beantester/gui/app.py",
        "old": "        minimum = min_window_size(screen_w=screen_w, screen_h=screen_h)\n",
        "new": "        minimum = min_window_size()\n",
        "test": "test_the_main_window_tells_its_minimum_which_screen_it_is_on",
    },
    {
        "label": "sub-tabs: as wide as the page tabs",
        "file": "beantester/gui/theme.py",
        "old": "    sub_pad = (scaled(12), scaled(8))\n",
        "new": "    sub_pad = (scaled(18), scaled(8))\n",
        "test": "test_the_notebooks_inside_a_page_have_the_narrower_tabs",
    },
    {
        "label": "sub-tabs: the selected one falls back to the page tabs' padding",
        "file": "beantester/gui/theme.py",
        "old": '    s.map("Sub.TNotebook.Tab", padding=[("selected", sub_pad), ("active", sub_pad)])\n',
        "new": '    s.map("Sub.TNotebook.Tab", padding=[("active", sub_pad)])\n',
        "test": "test_the_notebooks_inside_a_page_have_the_narrower_tabs",
    },
    {
        "label": "sub-tabs: the Tools page keeps the page tabs' style",
        "file": "beantester/gui/pages/toolbox.py",
        "old": '        self.nb = ttk.Notebook(self.frame, style="Sub.TNotebook")\n',
        "new": "        self.nb = ttk.Notebook(self.frame)\n",
        "test": "test_the_notebooks_inside_a_page_have_the_narrower_tabs",
    },
    {
        "label": "sub-tabs: the Statistics page keeps the page tabs' style",
        "file": "beantester/gui/pages/stats.py",
        "old": '        self.nb = ttk.Notebook(self.frame, style="Sub.TNotebook")\n',
        "new": "        self.nb = ttk.Notebook(self.frame)\n",
        "test": "test_the_notebooks_inside_a_page_have_the_narrower_tabs",
    },
    {
        "label": "render check: a surface's rows of tabs are not measured",
        "file": "tools/ci_gui_render.py",
        "old": "        squeezed.extend(_squeezed_tabs(root))\n",
        "new": "        squeezed.extend([])\n",
        "test": "test_the_render_check_measures_every_row_of_tabs",
    },
    {
        "label": "render check: a squeezed row of tabs passes",
        "file": "tools/ci_gui_render.py",
        "old": "                                                          and not squeezed))",
        "new": "                                                          and True))",
        "test": "test_the_render_check_measures_every_row_of_tabs",
    },
    {
        "label": "render check: the tab check never proves it can fail",
        "file": "tools/ci_gui_render.py",
        "old": "    selftest = _tab_check_can_fail(root)\n",
        "new": "    selftest = []\n",
        "test": "test_the_render_check_measures_every_row_of_tabs",
    },
    {
        # 2026-10-27: TCP health's list was cut at 760 px and the check said OK.
        "label": "render check: a surface's tables are not measured",
        "file": "tools/ci_gui_render.py",
        "old": "        tables.extend(_cut_tables(root))\n",
        "new": "        tables.extend([])\n",
        "test": "test_the_render_check_measures_every_table_that_cannot_scroll_sideways",
    },
    {
        "label": "render check: a cut table passes",
        "file": "tools/ci_gui_render.py",
        "old": "                                                          and not tables\n",
        "new": "                                                          and True\n",
        "test": "test_the_render_check_measures_every_table_that_cannot_scroll_sideways",
    },
    {
        "label": "render check: the table check never proves it can fail",
        "file": "tools/ci_gui_render.py",
        "old": "    selftest += _table_check_can_fail(root)\n",
        "new": "    selftest += []\n",
        "test": "test_the_render_check_measures_every_table_that_cannot_scroll_sideways",
    },
    {
        "label": "render check: a surface's placed widgets are not measured",
        "file": "tools/ci_gui_render.py",
        "old": "        placed.extend(_overflowing_placed(root))\n",
        "new": "        placed.extend([])\n",
        "test": "test_the_render_check_measures_every_table_that_cannot_scroll_sideways",
    },
    {
        "label": "render check: a placed widget past its parent passes",
        "file": "tools/ci_gui_render.py",
        "old": "                                                          and not placed\n",
        "new": "                                                          and True\n",
        "test": "test_the_render_check_measures_every_table_that_cannot_scroll_sideways",
    },
    {
        "label": "render check: the placed-widget check never proves it can fail",
        "file": "tools/ci_gui_render.py",
        "old": "    selftest += _placed_check_can_fail(root)\n",
        "new": "    selftest += []\n",
        "test": "test_the_render_check_measures_every_table_that_cannot_scroll_sideways",
    },
    {
        "label": "tables: the empty note does not wrap inside its table",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "            self._empty_note.config(wraplength=int(self.tree.winfo_width() * NOTE_SHARE))\n",
        "new": "            pass\n",
        "test": "test_the_empty_note_wraps_inside_its_table",
    },
    {
        "label": "tables: a column's words do not size it",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        if need > table._natural.get(col, 0):\n",
        "new": "        if False:\n",
        "test": "test_a_column_is_born_as_wide_as_the_words_it_can_show",
    },
    {
        "label": "tables: TCP health's list declares no words",
        "file": "beantester/gui/toolbox/tcphealth.py",
        "old": "        make_room(self.table, {column: [say(w) for w in said] for column, said in WORDS.items()})\n",
        "new": "        make_room(self.table, {})\n",
        "test": "test_a_column_is_born_as_wide_as_the_words_it_can_show",
    },
    {
        "label": "tables: the adapter list declares no words",
        "file": "beantester/gui/toolbox/adapters.py",
        "old": "        make_room(self.table, {column: [say(w) for w in said] for column, said in WORDS.items()})\n",
        "new": "        make_room(self.table, {})\n",
        "test": "test_a_column_is_born_as_wide_as_the_words_it_can_show",
    },
    {
        "label": "adapters: the column words leave out the proxy row's type",
        "file": "beantester/gui/toolbox/adapters.py",
        "old": "         \"kind\": (*adapters.vocabulary(adapters.KINDS, adapters.KIND_PREFIX), PROXY_KIND)}\n",
        "new": "         \"kind\": (*adapters.vocabulary(adapters.KINDS, adapters.KIND_PREFIX),)}\n",
        "test": "test_a_column_is_born_as_wide_as_the_words_it_can_show",
    },
    {
        "label": "window: a size saved narrower is not grown here (Tk grows it rightwards)",
        "file": "beantester/gui/scaling.py",
        "old": "    if x + w > right:\n        x = max(left, right - w)\n",
        "new": "",
        "test": "test_a_saved_window_below_the_minimum_grows_on_its_own_monitor",
    },
    {
        "label": "window: the main window restores a saved size without growing it",
        "file": "beantester/gui/scaling.py",
        "old": "        grown = grown_to(saved, *minimum, screen_w, screen_h, bounds_at)\n",
        "new": "        grown = str(saved)\n",
        "test": "test_a_window_saved_narrower_than_today_grows_and_stays_on_its_monitor",
    },
    {
        "label": "sockets: a read that follows another takes the process snapshot anyway",
        "file": "beantester/nettools/sockets.py",
        "old": "    if (carry is not None and pids <= carry.names.keys()\n",
        "new": "    if (False and carry is not None and pids <= carry.names.keys()\n",
        "test": "test_a_read_that_follows_another_keeps_the_names_it_was_given",
    },
    {
        "label": "sockets: the names a read was given are trusted for ever",
        "file": "beantester/nettools/sockets.py",
        "old": "            and 0 <= monotonic - carry.named_at < NAMES_EVERY_S):\n",
        "new": "            and 0 <= monotonic - carry.named_at):\n",
        "test": "test_a_read_that_follows_another_keeps_the_names_it_was_given",
    },
    {
        "label": "sockets: a read somebody asked for keeps the old names",
        "file": "beantester/nettools/sockets.py",
        "old": "_names(rows, None if fresh_names else carry, now[1])",
        "new": "_names(rows, carry, now[1])",
        "test": "test_a_read_that_follows_another_keeps_the_names_it_was_given",
    },
    {
        "label": "sockets: a PID nobody can name costs a snapshot at every read",
        "file": "beantester/nettools/sockets.py",
        "old": "    return {pid: table.get(pid, \"\") for pid in pids}, monotonic\n",
        "new": "    return {pid: table[pid] for pid in pids if pid in table}, monotonic\n",
        "test": "test_a_pid_nobody_can_name_does_not_cost_a_snapshot_at_every_read",
    },
    {
        "label": "sockets: a process snapshot that fails wipes the names",
        "file": "beantester/nettools/sockets.py",
        "old": "    if not table and carry is not None:\n",
        "new": "    if False:\n",
        "test": "test_a_process_snapshot_that_fails_keeps_the_names_and_asks_again",
    },
    {
        "label": "sockets: a socket that appeared stays marked for ever",
        "file": "beantester/nettools/sockets.py",
        "old": "    fresh = 0 <= monotonic - at < MARK_S\n",
        "new": "    fresh = True\n",
        "test": "test_a_socket_that_appears_is_marked_with_its_time_and_only_for_a_while",
    },
    {
        # The colour went after seconds and "appeared <time>" stayed for good.
        "label": "sockets: the change's time outlives its word",
        "file": "beantester/nettools/sockets.py",
        "old": "    return socket._replace(change=NEW if fresh else \"\", at=wall if fresh else None,\n",
        "new": "    return socket._replace(change=NEW if fresh else \"\", at=wall,\n",
        "test": "test_a_socket_that_appears_is_marked_with_its_time_and_only_for_a_while",
    },
    {
        # One close read as three changes on real Tk.
        "label": "sockets: a TIME_WAIT row opens and closes like a socket",
        "file": "beantester/nettools/sockets.py",
        "old": "    return socket.proto == \"TCP\" and (socket.pid == 0 or socket.state == \"TIME_WAIT\")\n",
        "new": "    return False\n",
        "test": "test_one_close_is_one_change_and_its_time_wait_row_tells_nothing",
    },
    {
        "label": "sockets: a TIME_WAIT row counts as opened since the mark",
        "file": "beantester/nettools/sockets.py",
        "old": "        kept = [s for s in open_now if s.key not in mark.keys and not _tail(s)]\n",
        "new": "        kept = [s for s in open_now if s.key not in mark.keys]\n",
        "test": "test_one_close_is_one_change_and_its_time_wait_row_tells_nothing",
    },
    {
        "label": "sockets: the first read sets no mark",
        "file": "beantester/nettools/sockets.py",
        "old": "                           Mark(wall, frozenset(current), asked=mark))\n",
        "new": "                           Mark(wall, frozenset(current), asked=mark) if mark else None)\n",
        "test": "test_the_first_read_sets_a_mark_nobody_asked_for",
    },
    {
        "label": "sockets: a closed row forgets when it was first seen",
        "file": "beantester/nettools/sockets.py",
        "old": "    return socket._replace(change=CLOSED, at=wall, seen_at=_first(seen))\n",
        "new": "    return socket._replace(change=CLOSED, at=wall)\n",
        "test": "test_a_socket_seen_arriving_keeps_that_time_once_it_has_closed",
    },
    {
        "label": "sockets: opened sorts by the bind time only, not as it is shown",
        "file": "beantester/nettools/sockets.py",
        "old": "    \"opened\": lambda s, c: s.created if s.created is not None else s.seen_at,\n",
        "new": "    \"opened\": lambda s, c: s.created,\n",
        "test": "test_the_opened_column_falls_back_to_the_read_that_first_saw_a_socket",
    },
    {
        "label": "sockets: a closed socket stays listed for ever",
        "file": "beantester/nettools/sockets.py",
        "old": "              if monotonic - at < MARK_S and socket.key",
        "new": "              if socket.key",
        "test": "test_a_socket_that_closes_stays_listed_for_a_while_marked_closed",
    },
    {
        "label": "sockets: a socket that comes back stays listed as closed too",
        "file": "beantester/nettools/sockets.py",
        "old": " and socket.key not in current]\n",
        "new": "]\n",
        "test": "test_a_socket_that_comes_back_is_one_row_and_new",
    },
    {
        "label": "sockets: a table that did not answer closes its sockets",
        "file": "beantester/nettools/sockets.py",
        "old": "    known = current.keys() | unread.keys()\n",
        "new": "    known = current.keys()\n",
        "test": "test_a_table_that_did_not_answer_closes_nothing_and_its_return_is_not_news",
    },
    {
        "label": "sockets: a table that comes back is all news",
        "file": "beantester/nettools/sockets.py",
        "old": "    last = {**unread, **current}\n",
        "new": "    last = current\n",
        "test": "test_a_table_that_did_not_answer_closes_nothing_and_its_return_is_not_news",
    },
    {
        # CodeRabbit on PR #324: one failing table (IPv6 off) stopped every table
        # from saying what closed, and each read remembered more than the last.
        "label": "sockets: a table that did not answer keeps what closed in the others",
        "file": "beantester/nettools/sockets.py",
        "old": "              if key not in current and _table(socket) in failed}\n",
        "new": "              if key not in current and failed}\n",
        "test": "test_a_table_that_keeps_failing_lets_the_others_be_read_as_ever",
    },
    {
        "label": "sockets: a socket's table is named unlike a table that failed",
        "file": "beantester/portmap.py",
        "old": "    return f\"{proto.lower()}/v{version}\"\n",
        "new": "    return f\"{proto}/v{version}\"\n",
        "test": "test_a_table_that_did_not_answer_closes_nothing_and_its_return_is_not_news",
    },
    {
        "label": "sockets: every closed socket stays listed, however many",
        "file": "beantester/nettools/sockets.py",
        "old": "    closed = (closed + [(socket, monotonic) for socket in fresh])[-MAX_CLOSED:]\n",
        "new": "    closed = closed + [(socket, monotonic) for socket in fresh]\n",
        "test": "test_only_so_many_closed_sockets_stay_listed",
    },
    {
        "label": "sockets: a socket that got its far end is called closed",
        "file": "beantester/nettools/sockets.py",
        "old": "        if _reshaped(socket, arrived):\n",
        "new": "        if False:\n",
        "test": "test_a_socket_that_gets_its_far_end_did_not_close",
    },
    {
        "label": "sockets: a client that left is hidden by the one that arrived",
        "file": "beantester/nettools/sockets.py",
        "old": "    return bare is not None and (bare or not gone.remote_ip)\n",
        "new": "    return bare is not None\n",
        "test": "test_one_client_leaving_and_another_arriving_are_told_as_that",
    },
    {
        # The summary that made _reshaped one step (CodeRabbit on PR #324: it
        # scanned every arrival at a port for every socket that went).
        "label": "sockets: the arrivals at a place forget the one without a far end",
        "file": "beantester/nettools/sockets.py",
        "old": "        arrived[place] = arrived.get(place, False) or not socket.remote_ip\n",
        "new": "        arrived[place] = arrived.get(place, False)\n",
        "test": "test_a_socket_that_gets_its_far_end_did_not_close",
    },
    {
        "label": "sockets: another program's arrival hides a socket that closed",
        "file": "beantester/nettools/sockets.py",
        "old": "    return socket.proto, socket.local_ip, socket.local_port, socket.pid\n",
        "new": "    return socket.proto, socket.local_ip, socket.local_port\n",
        "test": "test_a_bound_socket_that_went_closed_unless_it_is_the_one_that_arrived",
    },
    {
        "label": "sockets: a closed socket is counted among those without a program",
        "file": "beantester/nettools/sockets.py",
        "old": "               if socket.pid is None and socket.change != CLOSED)\n",
        "new": "               if socket.pid is None)\n",
        "test": "test_a_closed_socket_without_a_program_is_not_counted_as_one_without",
    },
    {
        "label": "sockets: a slow read does not stretch the pace",
        "file": "beantester/nettools/sockets.py",
        "old": "    pace = max(int(chosen_s * 1000), int(last_ms) * BUSY_FACTOR)\n",
        "new": "    pace = int(chosen_s * 1000)\n",
        "test": "test_the_time_between_two_reads",
    },
    {
        "label": "sockets: failures can shorten the wait of a slow table",
        "file": "beantester/nettools/sockets.py",
        "old": "        pace = max(pace, min(pace * 2 ** failures, RETRY_CAP_MS))\n",
        "new": "        pace = min(pace * 2 ** failures, RETRY_CAP_MS)\n",
        "test": "test_the_time_between_two_reads",
    },
    {
        "label": "sockets: the change column sorts by something else",
        "file": "beantester/nettools/sockets.py",
        "old": "    \"change\": lambda s, c: s.at,\n",
        "new": "    \"change\": lambda s, c: s.local_port,\n",
        "test": "test_the_change_column_sorts_by_time_with_unchanged_rows_last_both_ways",
    },
    {
        "label": "sockets: the worker's job drops the read before it",
        "file": "beantester/nettools/sockets.py",
        "old": "        snapshot = read(previous, fresh_names, mark)\n",
        "new": "        snapshot = read()\n",
        "test": "test_the_workers_job_hands_the_read_before_it_on",
    },
    {
        "label": "portmap: an IPv4 far end is emptied by the state's name",
        "file": "beantester/portmap.py",
        "old": "    idle = not (row.dwRemoteAddr or row.dwRemotePort & 0xFFFF)\n",
        "new": "    idle = _tcp_state(row.dwState) == \"LISTEN\"\n",
        "test": "test_the_far_end_is_judged_by_itself_and_never_by_the_states_name",
    },
    {
        "label": "portmap: an IPv6 far end is emptied by the state's name",
        "file": "beantester/portmap.py",
        "old": "    idle = not (any(row.ucRemoteAddr) or row.dwRemotePort & 0xFFFF)\n",
        "new": "    idle = _tcp_state(row.dwState) == \"LISTEN\"\n",
        "test": "test_the_far_end_is_judged_by_itself_and_never_by_the_states_name",
    },
    {
        "label": "table: a refresh never keeps the row at the top of the view",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "        if keep_view and 0 < self.offset < len(self.items):\n",
        "new": "        if False:\n",
        "test": "test_a_refresh_can_keep_the_row_at_the_top_of_the_view_where_it_is",
    },
    {
        "label": "sockets panel: the table reads by itself with nobody looking",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        return bool(self.live.get()) and on_screen(self.app, self.ID)\n",
        "new": "        return bool(self.live.get())\n",
        "test": "test_the_table_reads_by_itself_only_while_it_is_looked_at",
    },
    {
        "label": "sockets panel: a wait that runs out reads without asking who looks",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        if self._watching() and not self.job.busy():\n",
        "new": "        if not self.job.busy():\n",
        "test": "test_the_table_reads_by_itself_only_while_it_is_looked_at",
    },
    {
        "label": "sockets panel: a wait is started with nobody looking",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        if self._timer is not None or self.job.busy() or not self._watching():\n",
        "new": "        if self._timer is not None or self.job.busy():\n",
        "test": "test_the_table_reads_by_itself_only_while_it_is_looked_at",
    },
    {
        "label": "sockets panel: the table's own reads name every process again",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "                                                     not by_itself, which, mark))\n",
        "new": "                                                     True, which, mark))\n",
        "test": "test_the_table_reads_by_itself_only_while_it_is_looked_at",
    },
    {
        "label": "sockets panel: the table's own reads blink the status line",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "            if not by_itself:\n",
        "new": "            if True:\n",
        "test": "test_a_read_the_table_starts_does_not_blink_the_status_line_or_the_button",
    },
    {
        "label": "sockets panel: the table's own reads blink the button",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        busy = self.job.busy() and not self._quiet\n",
        "new": "        busy = self.job.busy()\n",
        "test": "test_a_read_the_table_starts_does_not_blink_the_status_line_or_the_button",
    },
    {
        "label": "sockets panel: rows that changed are not marked",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "                             tag_of=lambda s: s.change, keep_view=keep_view)\n",
        "new": "                             tag_of=lambda s: \"\", keep_view=keep_view)\n",
        "test": "test_a_socket_that_appears_or_closes_is_marked_in_the_table",
    },
    {
        "label": "sockets panel: one slow read stretches the pace",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        return sockets.read_every_ms(self.every(), min(self._took, default=0),",
        "new": "        return sockets.read_every_ms(self.every(), max(self._took, default=0),",
        "test": "test_a_slow_read_stretches_the_pace_and_the_status_line_says_so",
    },
    {
        "label": "sockets panel: a read moves the view",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "            self._show(outcome.value, keep_view=outcome.kind == READ)\n",
        "new": "            self._show(outcome.value, keep_view=False)\n",
        "test": "test_a_read_keeps_the_view_where_it_is_and_a_new_order_does_not",
    },
    {
        "label": "sockets panel: reads that keep failing go on for ever",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "            if self._failures >= sockets.FAILURES_TO_STOP and self.live.get():\n",
        "new": "            if False:\n",
        "test": "test_reads_that_keep_failing_wait_longer_and_then_stop_with_a_note",
    },
    {
        "label": "sockets panel: a rebuild leaves the wait armed on a dead widget",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        self.debounce.cancel()\n        self._disarm()\n",
        "new": "        self.debounce.cancel()\n",
        "test": "test_the_box_and_the_pace_outlive_a_rebuild_and_the_wait_does_not",
    },
    {
        "label": "toolbox: a minimised window counts as looked at",
        "file": "beantester/gui/toolbox/base.py",
        "old": "    return tab_chosen(app, tool_id) and bool(app._visible())\n",
        "new": "    return tab_chosen(app, tool_id)\n",
        "test": "test_the_table_reads_by_itself_only_while_it_is_looked_at",
    },
    {
        "label": "toolbox: another page in front counts as looked at",
        "file": "beantester/gui/toolbox/base.py",
        "old": "    return bool(page is not None and app.current_page() is page\n",
        "new": "    return bool(page is not None\n",
        "test": "test_the_table_reads_by_itself_only_while_it_is_looked_at",
    },
    {
        "label": "sockets: Linux says Windows' words on who may see a socket's program",
        "file": "beantester/nettools/sockets.py",
        "old": "    if not (sys.platform if platform is None else platform).startswith(\"linux\"):\n",
        "new": "    if True:\n",
        "test": "test_the_note_on_sockets_without_a_program_says_who_may_see_it_here",
    },
    {
        "label": "sockets: Linux under sudo is told to use sudo",
        "file": "beantester/nettools/sockets.py",
        "old": "    return NO_OWNER_ROOT if paths.running_as_root() else NO_OWNER_LINUX\n",
        "new": "    return NO_OWNER_LINUX\n",
        "test": "test_the_note_on_sockets_without_a_program_says_who_may_see_it_here",
    },
    {
        "label": "sockets panel: the note says Windows' words on every system",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "            lines.append(T(sockets.no_owner_note(), count=unnamed))\n",
        "new": "            lines.append(T(sockets.NO_OWNER, count=unnamed))\n",
        "test": "test_the_table_says_why_it_is_empty_and_what_its_rows_are_missing",
    },
    {
        # CodeRabbit on PR #324: the button stays live during the table's own read,
        # and a press then did nothing at all.
        "label": "sockets panel: Refresh pressed during the table's own read is dropped",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        elif self._quiet:\n",
        "new": "        elif False:\n",
        "test": "test_refresh_pressed_during_the_tables_own_read_is_taken_and_follows_it",
    },
    {
        "label": "sockets panel: the Refresh taken during a read is never made",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        if self._asked and not self.job.busy():\n",
        "new": "        if False:\n",
        "test": "test_refresh_pressed_during_the_tables_own_read_is_taken_and_follows_it",
    },
    {
        # CodeRabbit on PR #324: 2.4 s rounded read "every 2 s, not every 2 s".
        "label": "sockets panel: a stretched pace is said in whole seconds",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        chosen, every = self.every(), round(self._pace_ms() / 1000, 1)\n",
        "new": "        chosen, every = self.every(), round(self._pace_ms() / 1000)\n",
        "test": "test_a_slow_read_stretches_the_pace_and_the_status_line_says_so",
    },
    {
        "label": "sockets panel: a stretch too small to show is called slow",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        slow = every > chosen\n",
        "new": "        slow = self._pace_ms() > chosen * 1000\n",
        "test": "test_a_slow_read_stretches_the_pace_and_the_status_line_says_so",
    },
    {
        # CodeRabbit on PR #324: a new watch of a closed connection is an empty
        # entry saying it ended (Windows ERROR_NOT_FOUND, Linux ENOENT).
        "label": "sockets: a closed row starts a new TCP health watch",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        return s.change != sockets.CLOSED or watching(self.app, connection_of(s))\n",
        "new": "        return True\n",
        "test": "test_a_closed_row_offers_tcp_health_only_for_a_connection_already_watched",
    },
    {
        "label": "sockets: a closed row hides the watch it has",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        return s.change != sockets.CLOSED or watching(self.app, connection_of(s))\n",
        "new": "        return s.change != sockets.CLOSED\n",
        "test": "test_a_closed_row_offers_tcp_health_only_for_a_connection_already_watched",
    },
    {
        # CodeRabbit on PR #324: the tip and the README say the latest changes come
        # first, and the first click put the oldest there.
        "label": "tables: a column that starts newest first starts oldest first",
        "file": "beantester/gui/widgets/sortable_tree.py",
        "old": "            reverse = col in self.start_reversed or self.sort.get(\"default_reverse\", False)\n",
        "new": "            reverse = self.sort.get(\"default_reverse\", False)\n",
        "test": "test_the_change_column_puts_the_latest_change_on_top_at_the_first_click",
    },
    {
        "label": "sockets panel: the change column starts oldest first",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        self.table.start_reversed = NEWEST_FIRST\n",
        "new": "        self.table.start_reversed = frozenset()\n",
        "test": "test_the_change_column_puts_the_latest_change_on_top_at_the_first_click",
    },
    {
        "label": "tcpestats: a Linux kernel without the socket list says the shared words",
        "file": "beantester/tcpestats.py",
        "old": "    return NOT_HERE_LINUX if sys.platform.startswith(\"linux\") else None\n",
        "new": "    return None\n",
        "test": "test_a_linux_kernel_without_the_socket_list_says_so_for_tcp_health",
    },
    {
        # 2026-10-27: Ubuntu 26.04 has no `python`; the copied command was not found.
        "label": "repro command: Linux is given Windows' python bean_network_tester.py",
        "file": "beantester/appinfo.py",
        "old": "        return linux_command(simulate)\n",
        "new": "        return f\"python {LAUNCHER}\"\n",
        "test": "test_the_command_follows_the_system_it_runs_on",
    },
    {
        "label": "repro command: a simulation on Linux is put under sudo",
        "file": "beantester/appinfo.py",
        "old": "    return \" \".join(([] if simulate else [\"sudo\"]) + [interpreter]\n",
        "new": "    return \" \".join([\"sudo\"] + [interpreter]\n",
        "test": "test_the_command_on_linux_is_the_one_its_readme_runs",
    },
    {
        "label": "repro command: an interpreter outside the checkout is named from it",
        "file": "beantester/appinfo.py",
        "old": "    if place == posixpath.pardir or place.startswith(posixpath.pardir + \"/\"):\n",
        "new": "    if False:\n",
        "test": "test_the_command_on_linux_is_the_one_its_readme_runs",
    },
    {
        "label": "repro command: the simulate flag does not reach the program name",
        "file": "beantester/repro.py",
        "old": "    return f\"{command_name(simulate)} \" + \" \".join(quote(a) for a in args)\n",
        "new": "    return f\"{command_name()} \" + \" \".join(quote(a) for a in args)\n",
        "test": "test_the_command_follows_the_system_it_runs_on",
    },
    {
        # 2026-10-28: a narrow window saved on a monitor since unplugged was grown onto
        # the edge of the one left and kept there, not centred as the README says.
        "label": "window: a saved geometry is grown before it is judged",
        "file": "beantester/gui/scaling.py",
        "old": "    if geometry_fits(saved, screen_w, screen_h, bounds_at):\n        grown = ",
        "new": "    if True:\n        grown = ",
        "test": "test_a_narrow_window_saved_on_an_unplugged_monitor_opens_in_the_centre",
    },
    {
        # 2026-10-28: inside double quotes bash expands $( ) and, at a prompt, the `!`
        # of `chrome,!chromedriver`.
        "label": "repro command: Linux is quoted for cmd.exe",
        "file": "beantester/repro.py",
        "old": "    quote = _quote if sys.platform == \"win32\" else shlex.quote\n",
        "new": "    quote = _quote\n",
        "test": "test_cli_expression_survives_the_repro_command",
    },
    {
        "label": "repro command: Windows is quoted for bash",
        "file": "beantester/repro.py",
        "old": "    quote = _quote if sys.platform == \"win32\" else shlex.quote\n",
        "new": "    quote = shlex.quote\n",
        "test": "test_cli_expression_survives_the_repro_command",
    },
    {
        # Linux gives a socket in TIME_WAIT no PID even under sudo, and the Sockets
        # note counted it as another account's, or as held from outside the system.
        "label": "portmap: a TIME_WAIT socket from psutil keeps an unknown owner",
        "file": "beantester/portmap.py",
        "old": "    if pid is None and state == \"TIME_WAIT\":\n",
        "new": "    if False:\n",
        "test": "test_a_socket_in_time_wait_is_owned_by_no_process_on_the_psutil_path_too",
    },
    {
        # 2026-10-27: a --changed run passed with "BROKEN: 1  caught: 351".
        "label": "mutate: an entry that does not compile passes the run",
        "file": "tools/mutate.py",
        "old": "    return 0 if counts.get(\"SURVIVED\", 0) == 0 and canary_ok and not broken else 1\n",
        "new": "    return 0 if counts.get(\"SURVIVED\", 0) == 0 and canary_ok else 1\n",
        "test": "test_an_entry_that_does_not_compile_fails_every_kind_of_run",
    },
    # -- Linux: the window asks for root through pkexec (linuxenv.py) --------- #
    {
        # Root that cannot capture (a container without CAP_BPF) starts copy after copy.
        "label": "pkexec: root asks for root again",
        "file": "beantester/linuxenv.py",
        "old": "    if (os.geteuid() if euid is None else euid) == 0:\n        return False\n",
        "new": "",
        "test": "test_the_window_asks_for_root_only_where_it_can_and_root_would_help",
    },
    {
        "label": "pkexec: asked for with no display to ask from",
        "file": "beantester/linuxenv.py",
        "old": "    if not environ.get(\"DISPLAY\"):\n        return False\n",
        "new": "",
        "test": "test_the_window_asks_for_root_only_where_it_can_and_root_would_help",
    },
    {
        "label": "pkexec: asked for with the capabilities already there",
        "file": "beantester/linuxenv.py",
        "old": "    if capture_backend.current().has_capture_rights():\n",
        "new": "    if False:\n",
        "test": "test_the_window_asks_for_root_only_where_it_can_and_root_would_help",
    },
    {
        # An automated GUI run on Linux would hang on a dialog nobody can answer.
        "label": "pkexec: BEAN_NO_ELEVATE is not read",
        "file": "beantester/linuxenv.py",
        "old": "    if not is_linux() or winenv.elevation_disabled():\n",
        "new": "    if not is_linux():\n",
        "test": "test_the_window_asks_for_root_only_where_it_can_and_root_would_help",
    },
    {
        # pkexec exits 127 before it asks anything (validate_environment_variable).
        "label": "pkexec: a locale value pkexec refuses is handed to it",
        "file": "beantester/linuxenv.py",
        "old": "            if environ.get(name) and not any(bad in environ[name] for bad in _SUSPICIOUS)}",
        "new": "            if environ.get(name)}",
        "test": "test_pkexec_is_given_only_the_locale_it_will_not_refuse",
    },
    {
        "label": "pkexec: the copy is handed the whole environment",
        "file": "beantester/linuxenv.py",
        "old": "        code = run(command, env=env).returncode\n",
        "new": "        code = run(command).returncode\n",
        "test": "test_what_pkexec_answers_decides_who_opens_the_window",
    },
    {
        # Root leaves cache folders in the person's checkout they cannot delete.
        "label": "pkexec: the copy runs without -B",
        "file": "beantester/linuxenv.py",
        "old": "        if \"-B\" not in head:\n            args = [\"-B\"] + args\n",
        "new": "",
        "test": "test_the_copy_is_started_the_way_this_program_was",
    },
    {
        # In root's home `python -m beantester` cannot import itself: no window at all.
        "label": "pkexec: python -m repeated without --keep-cwd",
        "file": "beantester/linuxenv.py",
        "old": "        if \"-m\" in head and not keep_cwd:\n            return None\n",
        "new": "",
        "test": "test_the_copy_is_started_the_way_this_program_was",
    },
    {
        # Measured in WSL: with a terminal and no agent, pkexec asks in the terminal and waits.
        "label": "pkexec: its own terminal agent is allowed",
        "file": "beantester/linuxenv.py",
        "old": "    return ([pkexec, \"--disable-internal-agent\"] + ",
        "new": "    return ([pkexec] + ",
        "test": "test_the_copy_is_started_the_way_this_program_was",
    },
    {
        "label": "pkexec: --keep-cwd is assumed, not read from its usage",
        "file": "beantester/linuxenv.py",
        "old": "    return \"--keep-cwd\" in (done.stdout or \"\") + (done.stderr or \"\")\n",
        "new": "    return True\n",
        "test": "test_an_old_pkexec_and_python_m_ask_nothing",
    },
    {
        # A dismissed dialog left the person with no window at all.
        "label": "pkexec: 126/127 taken for the copy's own exit code",
        "file": "beantester/linuxenv.py",
        "old": "    if code in NOT_STARTED:\n",
        "new": "    if False:\n",
        "test": "test_what_pkexec_answers_decides_who_opens_the_window",
    },
    {
        # The copy that could not open its window answers a code of its own; taken
        # for the copy's exit code, it leaves the person with no window at all.
        "label": "pkexec: a copy without a window leaves the person without one",
        "file": "beantester/linuxenv.py",
        "old": "    if code == NO_WINDOW:\n",
        "new": "    if False:\n",
        "test": "test_what_pkexec_answers_decides_who_opens_the_window",
    },
    {
        "label": "pkexec: a copy killed by a signal answers a negative code",
        "file": "beantester/linuxenv.py",
        "old": "    return 128 - code if code < 0 else code\n",
        "new": "    return code\n",
        "test": "test_what_pkexec_answers_decides_who_opens_the_window",
    },
    {
        # SIG_IGN is inherited through pkexec: the copy would ignore Ctrl+C for good.
        "label": "pkexec: Ctrl+C is waited through with SIG_IGN",
        "file": "beantester/linuxenv.py",
        "old": "    previous = signal.signal(signal.SIGINT, _wait_through)\n",
        "new": "    previous = signal.signal(signal.SIGINT, signal.SIG_IGN)\n",
        "test": "test_ctrl_c_while_the_copy_runs_is_waited_through",
    },
    {
        "label": "pkexec: the desktop is taken from a parent that is not the person's",
        "file": "beantester/linuxenv.py",
        "old": "    if uid is None or system.real_uid(ppid) != uid:\n",
        "new": "    if uid is None:\n",
        "test": "test_the_copy_takes_the_desktop_of_the_person_who_asked",
    },
    {
        "label": "pkexec: any DISPLAY value is taken",
        "file": "beantester/linuxenv.py",
        "old": "    if not _DISPLAY.fullmatch(display):\n",
        "new": "    if not display:\n",
        "test": "test_the_copy_takes_the_desktop_of_the_person_who_asked",
    },
    {
        "label": "pkexec: an X authority file that is not the person's is taken",
        "file": "beantester/linuxenv.py",
        "old": "        if xauthority and posixpath.isabs(xauthority) and system.owns_file(uid, xauthority):\n",
        "new": "        if xauthority and posixpath.isabs(xauthority):\n",
        "test": "test_the_copy_takes_the_desktop_of_the_person_who_asked",
    },
    {
        # An X11 session sets no XAUTHORITY; pkexec itself would look in ~/.Xauthority.
        "label": "pkexec: the ~/.Xauthority fallback is never looked at",
        "file": "beantester/linuxenv.py",
        "old": "home and posixpath.join(home, \".Xauthority\")):\n",
        "new": "None):\n",
        "test": "test_the_copy_takes_the_desktop_of_the_person_who_asked",
    },
    {
        "label": "pkexec: a pkexec that cannot be started is not recorded",
        "file": "beantester/linuxenv.py",
        "old": "        crashlog.note(exc, \"linuxenv.pkexec\")\n",
        "new": "",
        "test": "test_a_pkexec_that_cannot_be_started_is_recorded_and_said",
    },
    # -- the Linux package (.tar.gz, 2026-10-28) ------------------------------------ #
    {
        "label": "linux package: the data folder stays ~/AppData/Local",
        "file": "beantester/paths.py",
        "old": "    if sys.platform.startswith(\"linux\"):\n        return posixpath.join(config_home(), TOOL_ID)\n",
        "new": "",
        "test": "test_the_linux_package_keeps_the_files_in_the_persons_config_folder",
    },
    {
        "label": "config folder: a relative XDG_CONFIG_HOME is taken",
        "file": "beantester/paths.py",
        "old": "    if posixpath.isabs(value):\n",
        "new": "    if value:\n",
        "test": "test_the_config_folder_is_the_xdg_one_and_the_persons_under_root",
    },
    {
        "label": "config folder: root's for a person, not theirs",
        "file": "beantester/paths.py",
        "old": "            return posixpath.join(found, \".config\")\n",
        "new": "            pass\n",
        "test": "test_the_config_folder_is_the_xdg_one_and_the_persons_under_root",
    },
    {
        "label": "linux package: files beside the program are adopted",
        "file": "beantester/paths.py",
        "old": "    if not explicit and sys.platform != \"win32\":\n",
        "new": "    if False:\n",
        "test": "test_the_linux_package_adopts_nothing_beside_itself",
    },
    {
        "label": "linux package: the command starts an interpreter",
        "file": "beantester/appinfo.py",
        "old": "    if paths.is_frozen() if frozen is None else frozen:\n",
        "new": "    if False:\n",
        "test": "test_the_linux_package_names_its_own_program",
    },
    {
        "label": "linux package: outside the home the command names a path",
        "file": "beantester/appinfo.py",
        "old": "or \"./\" + LINUX_EXE_NAME",
        "new": "or executable",
        "test": "test_the_linux_package_names_its_own_program",
    },
    {
        "label": "linux package: a capture without sudo",
        "file": "beantester/appinfo.py",
        "old": "        return \" \".join(([] if simulate else [\"sudo\"]) + [program])\n",
        "new": "        return program\n",
        "test": "test_the_linux_package_names_its_own_program",
    },
    {
        "label": "linux package: the command is the .exe",
        "file": "beantester/appinfo.py",
        "old": "    if sys.platform.startswith(\"linux\"):\n        return linux_command(simulate)\n    if is_frozen():\n",
        "new": "    if is_frozen():\n        return EXE_NAME\n    if sys.platform.startswith(\"linux\"):\n        return linux_command(simulate)\n    if is_frozen():\n",
        "test": "test_the_frozen_command_follows_the_system_it_runs_on",
    },
    {
        "label": "linux package: argparse names the .exe",
        "file": "beantester/appinfo.py",
        "old": "    return exe_name() if is_frozen() else LAUNCHER",
        "new": "    return EXE_NAME if is_frozen() else LAUNCHER",
        "test": "test_the_frozen_command_follows_the_system_it_runs_on",
    },
    {
        "label": "library path: the person's own value is dropped",
        "file": "beantester/linuxenv.py",
        "old": "    if original:\n        environ[LIBRARY_PATH] = original\n    else:\n        environ.pop(LIBRARY_PATH, None)\n",
        "new": "    environ.pop(LIBRARY_PATH, None)\n",
        "test": "test_the_programs_the_package_starts_get_the_persons_library_path",
    },
    {
        "label": "library path: the bundle's is left to the programs it starts",
        "file": "beantester/linuxenv.py",
        "old": "    else:\n        environ.pop(LIBRARY_PATH, None)\n    return True\n",
        "new": "    return True\n",
        "test": "test_the_programs_the_package_starts_get_the_persons_library_path",
    },
    {
        "label": "library path: the saved copy stays behind",
        "file": "beantester/linuxenv.py",
        "old": "    original = environ.pop(LIBRARY_PATH_ORIG, \"\")\n",
        "new": "    original = environ.get(LIBRARY_PATH_ORIG, \"\")\n",
        "test": "test_the_programs_the_package_starts_get_the_persons_library_path",
    },
    {
        "label": "library path: changed from sources too",
        "file": "beantester/linuxenv.py",
        "old": "    if not (is_linux() and winenv.is_frozen()):\n        return False\n    original",
        "new": "    if not is_linux():\n        return False\n    original",
        "test": "test_from_sources_and_on_windows_the_library_path_is_left_alone",
    },
    {
        "label": "library path: not restored when the program starts",
        "file": "beantester/cli.py",
        "old": "    linuxenv.restore_library_path()           # the frozen build's: not for the programs it starts\n",
        "new": "",
        "test": "test_the_library_path_is_restored_before_the_program_does_anything",
    },
    {
        "label": "a missing library of the system is called No tkinter",
        "file": "beantester/cli.py",
        "old": "        if missing:\n",
        "new": "        if False:\n",
        "test": "test_a_library_of_the_system_tk_cannot_load_is_named",
    },
    {
        "label": "linux bundle: a bundled fontconfig passes",
        "file": "tools/linux_bundle.py",
        "old": "FROM_SYSTEM = (\"libfontconfig.so\", ",
        "new": "FROM_SYSTEM = (",
        "test": "test_a_bundle_carrying_the_systems_font_stack_fails",
    },
    {
        "label": "linux bundle: a bundle without Xft passes",
        "file": "tools/linux_bundle.py",
        "old": "MUST_CARRY = (\"libtk\", \"libXft.so\", ",
        "new": "MUST_CARRY = (\"libtk\", ",
        "test": "test_a_bundle_missing_what_it_must_carry_fails",
    },
    {
        "label": "linux bundle: the check never fails the build",
        "file": "tools/linux_bundle.py",
        "old": "    return 1 if found else 0\n",
        "new": "    return 0\n",
        "test": "test_a_bundle_carrying_the_systems_font_stack_fails",
    },
    {
        "label": "package smoke: a simulation under sudo passes",
        "file": "tools/ci_linux_package_smoke.py",
        "old": "    if program == \"sudo\":\n",
        "new": "    if False:\n",
        "test": "test_every_wrong_repro_line_is_named",
    },
    {
        "label": "package smoke: fontconfig's warnings pass",
        "file": "tools/ci_linux_package_smoke.py",
        "old": "NOISE = (\"Fontconfig\", ",
        "new": "NOISE = (",
        "test": "test_a_window_that_did_not_open_or_spoke_is_named",
    },
    {
        "label": "package smoke: any data folder passes",
        "file": "tools/ci_linux_package_smoke.py",
        "old": "    if want not in output:\n",
        "new": "    if False:\n",
        "test": "test_a_data_folder_elsewhere_is_named",
    },
    {
        "label": "capture smoke: --program is not what the sessions run",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "    if PROGRAM:\n        return [PROGRAM, *args]\n",
        "new": "",
        "test": "test_the_sessions_run_the_program_they_are_given",
    },
    {
        "label": "capture smoke: a bundle run goes on into the tools' phases",
        "file": "tools/ci_linux_capture_smoke.py",
        "old": "        if PROGRAM:\n            return _report(failures)\n",
        "new": "",
        "test": "test_a_bundle_run_stops_after_the_sessions",
    },
    # -- the Linux package's licences (legal.py, sbom.py, 2026-10-28) ---------------- #
    {
        "label": "licence: the Linux package reports the Windows list",
        "file": "beantester/legal.py",
        "old": "    return LINUX_COMPONENTS if platform.startswith(\"linux\") else WINDOWS_COMPONENTS\n",
        "new": "    return WINDOWS_COMPONENTS\n",
        "test": "test_both_builds_are_in_the_registry_and_the_notices",
    },
    {
        "label": "licence: the parts of libebpfdivert are read for another eBPFDivert",
        "file": "beantester/legal.py",
        "old": "EBPFDIVERT_READ = \"0.0.5\"\n",
        "new": "EBPFDIVERT_READ = \"0.0.6\"\n",
        "test": "test_the_parts_of_ebpfdivert_are_named_with_the_versions_read",
    },
    {
        "label": "licence: --license says bundled for the parts of libebpfdivert",
        "file": "beantester/legal.py",
        "old": "            version = EBPFDIVERT_PARTS[name]\n",
        "new": "            version = \"bundled\"\n",
        "test": "test_the_parts_of_ebpfdivert_are_named_with_the_versions_read",
    },
    {
        "label": "sbom: the two documents of a release share a namespace",
        "file": "tools/sbom.py",
        "old": "        seed += \"|linux\"\n",
        "new": "        pass\n",
        "test": "test_the_linux_package_has_an_sbom_of_its_own",
    },
    {
        "label": "sbom: the Linux document describes the Windows build",
        "file": "tools/sbom.py",
        "old": "    shipped = legal.components(platform)\n",
        "new": "    shipped = legal.components(\"win32\")\n",
        "test": "test_the_linux_package_has_an_sbom_of_its_own",
    },
    {
        "label": "sbom: the X.Org libraries' reference has no text",
        "file": "tools/sbom.py",
        "old": "    \"LicenseRef-X.Org-libraries\":\n",
        "new": "    \"LicenseRef-X.Org-libraries-text\":\n",
        "test": "test_the_linux_package_has_an_sbom_of_its_own",
    },
    # -- the Linux package's menu entry (desktop.py, 2026-10-28) -------------------- #
    {
        "label": "menu entry: Exec is not quoted",
        "file": "beantester/desktop.py",
        "old": "if c in _EXEC_ESCAPED else c for c in program)",
        "new": "if False else c for c in program)",
        "test": "test_exec_quotes_the_path_the_way_the_specification_does",
    },
    {
        # The string escape on top of the quoting (the spec's four backslashes).
        "label": "menu entry: Exec's backslashes are not doubled",
        "file": "beantester/desktop.py",
        "old": r'.replace("\\", "\\\\").replace("%", "%%")',
        "new": r'.replace("%", "%%")',
        "test": "test_exec_quotes_the_path_the_way_the_specification_does",
    },
    {
        "label": "menu entry: a percent sign reads as a field code",
        "file": "beantester/desktop.py",
        "old": '.replace("%", "%%")',
        "new": "",
        "test": "test_exec_quotes_the_path_the_way_the_specification_does",
    },
    {
        "label": "menu entry: no StartupWMClass",
        "file": "beantester/desktop.py",
        "old": "        f\"StartupWMClass={WINDOW_CLASS}\",\n",
        "new": "",
        "test": "test_the_entry_starts_the_program_itself_and_names_the_windows_class",
    },
    {
        "label": "menu entry: the class is not in Tk's form",
        "file": "beantester/desktop.py",
        "old": "WINDOW_CLASS = \"Beannetworktester\"",
        "new": "WINDOW_CLASS = \"BeanNetworkTester\"",
        "test": "test_the_class_is_written_the_way_tk_gives_it",
    },
    {
        "label": "menu entry: written under sudo",
        "file": "beantester/desktop.py",
        "old": "    if paths.running_as_root():\n",
        "new": "    if False:\n",
        "test": "test_only_the_linux_package_run_by_a_person_writes_it",
    },
    {
        "label": "menu entry: written from sources",
        "file": "beantester/desktop.py",
        "old": "    if not paths.is_frozen():\n",
        "new": "    if False:\n",
        "test": "test_only_the_linux_package_run_by_a_person_writes_it",
    },
    {
        "label": "menu entry: a control character is written into the file",
        "file": "beantester/desktop.py",
        "old": "        if _refused(path):\n",
        "new": "        if False:\n",
        "test": "test_a_path_the_entry_cannot_carry_is_refused",
    },
    {
        "label": "menu entry: a program path with '=' is written",
        "file": "beantester/desktop.py",
        "old": "    if \"=\" in program:\n",
        "new": "    if False:\n",
        "test": "test_a_path_the_entry_cannot_carry_is_refused",
    },
    {
        "label": "menu entry: two installs share one temporary file",
        "file": "beantester/paths.py",
        "old": ("        handle, tmp = tempfile.mkstemp(dir=directory, prefix=name + \".\", "
                "suffix=\".tmp\")\n"),
        "new": ("        tmp = path + \".tmp\"\n"
                "        handle = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)\n"),
        "test": "test_a_failed_write_takes_away_its_own_temporary_file_only",
    },
    {
        "label": "menu entry: a failed write leaves its temporary file",
        "file": "beantester/paths.py",
        "old": ("            with crashlog.quiet(\"paths.write_atomically\"):\n"
                "                os.remove(made[0])\n"),
        "new": "            pass\n",
        "test": "test_a_failed_write_takes_away_its_own_temporary_file_only",
    },
    {
        "label": "menu entry: the window's class is Tk's shared one",
        "file": "beantester/desktop.py",
        "old": "WINDOW_CLASS = \"Beannetworktester\"",
        "new": "WINDOW_CLASS = \"Tk\"",
        "test": "test_the_class_is_written_the_way_tk_gives_it",
    },
    {
        "label": "menu entry: remove removes nothing",
        "file": "beantester/desktop.py",
        "old": "        os.unlink(target)\n",
        "new": "        pass\n",
        "test": "test_remove_takes_only_its_own_file",
    },
    {
        "label": "window: Tk's default class, which no menu entry names",
        "file": "beantester/cli.py",
        "old": "        root = tk.Tk(className=desktop.WINDOW_CLASS)\n",
        "new": "        root = tk.Tk()\n",
        "test": "test_the_window_carries_the_class_the_entry_names",
    },
    {
        "label": "--install-desktop: a refusal answers 0",
        "file": "beantester/cli.py",
        "old": "        _fail(exitcodes.RUNTIME, reason)\n",
        "new": "        return exitcodes.OK\n",
        "test": "test_the_options_answer_with_exit_codes",
    },
    {
        "label": "--remove-desktop installs",
        "file": "beantester/cli.py",
        "old": "    path, error = desktop.install() if install else desktop.remove()\n",
        "new": "    path, error = desktop.install()\n",
        "test": "test_the_options_answer_with_exit_codes",
    },
    {
        "label": "package smoke: any window class passes",
        "file": "tools/ci_linux_package_smoke.py",
        "old": "        failures = [] if _class_of(line) == WINDOW_CLASS else [\n",
        "new": "        failures = [] if True else [\n",
        "test": "test_a_window_that_did_not_open_or_spoke_is_named",
    },
    {
        "label": "package smoke: an entry for another program passes",
        "file": "tools/ci_linux_package_smoke.py",
        "old": "    if f'Exec=\"{program}\"' not in text.splitlines():\n",
        "new": "    if False:\n",
        "test": "test_every_wrong_menu_entry_is_named",
    },
    {
        "label": "package smoke: desktop-file-validate is not heard",
        "file": "tools/ci_linux_package_smoke.py",
        "old": "    if validated:\n",
        "new": "    if False:\n",
        "test": "test_every_wrong_menu_entry_is_named",
    },
    {
        "label": "package smoke: the validator's exit code is not heard",
        "file": "tools/ci_linux_package_smoke.py",
        "old": "    if returncode != 0:\n",
        "new": "    if False:\n",
        "test": "test_the_validator_is_heard_by_its_exit_code_and_both_streams",
    },
    {
        "label": "package smoke: what the validator says on stderr is not heard",
        "file": "tools/ci_linux_package_smoke.py",
        "old": "    said = (stdout + stderr).strip()\n",
        "new": "    said = stdout.strip()\n",
        "test": "test_the_validator_is_heard_by_its_exit_code_and_both_streams",
    },
    {
        "label": "package smoke: looks for another class than the window has",
        "file": "tools/ci_linux_package_smoke.py",
        "old": "WINDOW_CLASS = \"Beannetworktester\"",
        "new": "WINDOW_CLASS = \"BeanNetworkTester\"",
        "test": "test_it_looks_for_what_the_program_writes",
    },
    {
        "label": "pkexec: a DISPLAY sudo kept is replaced",
        "file": "beantester/linuxenv.py",
        "old": "    if not started_by_pkexec(environ) or environ.get(\"DISPLAY\"):\n",
        "new": "    if not started_by_pkexec(environ):\n",
        "test": "test_only_the_copy_pkexec_started_takes_anything",
    },
    {
        "label": "pkexec: a process that is not root takes a desktop",
        "file": "beantester/linuxenv.py",
        "old": "    return is_linux() and os.geteuid() == 0 and _uid(environ.get(\"PKEXEC_UID\")) is not None\n",
        "new": "    return is_linux() and _uid(environ.get(\"PKEXEC_UID\")) is not None\n",
        "test": "test_only_the_copy_pkexec_started_takes_anything",
    },
    {
        # The effective uid of a setuid parent is not the person's.
        "label": "pkexec: the parent's effective uid read for its real one",
        "file": "beantester/linuxenv.py",
        "old": "                return _uid(fields[1])\n",
        "new": "                return _uid(fields[2])\n",
        "test": "test_the_parent_is_read_from_its_proc_entries",
    },
    {
        "label": "pkexec: a later DISPLAY in the parent's environment wins",
        "file": "beantester/linuxenv.py",
        "old": "            if sep and name not in found:\n",
        "new": "            if sep:\n",
        "test": "test_the_parent_is_read_from_its_proc_entries",
    },
    {
        # polkit 124 (24.04) and 0.105 (22.04): every file the window saved stays root's.
        "label": "paths: PKEXEC_UID does not name the person",
        "file": "beantester/paths.py",
        "old": "    except (KeyError, ValueError):\n        return _pkexec_user()\n",
        "new": "    except (KeyError, ValueError):\n        return None\n",
        "test": "test_who_ran_it_is_read_from_pkexec_where_polkit_sets_no_sudo_uid",
    },
    {
        "label": "paths: the pkexec person's group is taken to be their uid",
        "file": "beantester/paths.py",
        "old": "        return uid, pwd.getpwuid(uid).pw_gid\n",
        "new": "        return uid, uid\n",
        "test": "test_who_ran_it_is_read_from_pkexec_where_polkit_sets_no_sudo_uid",
    },
    {
        "label": "gui start: Linux never asks for root",
        "file": "beantester/cli.py",
        "old": "    elif linuxenv.wants_root():\n",
        "new": "    elif False:\n",
        "test": "test_the_window_waits_for_the_copy_and_opens_here_only_when_it_did_not_run",
    },
    {
        # A second window, without root, after the root one closed.
        "label": "gui start: the window opens again after the copy ran",
        "file": "beantester/cli.py",
        "old": "        code = linuxenv.ask_for_root(argv)\n        if code is not None:\n            return code\n",
        "new": "        code = linuxenv.ask_for_root(argv)\n",
        "test": "test_the_window_waits_for_the_copy_and_opens_here_only_when_it_did_not_run",
    },
    {
        "label": "gui start: the copy never takes the person's screen",
        "file": "beantester/cli.py",
        "old": "    linuxenv.take_desktop()                   # in the copy pkexec started: the person's screen\n",
        "new": "",
        "test": "test_the_window_waits_for_the_copy_and_opens_here_only_when_it_did_not_run",
    },
    {
        # Authenticated, and then no window anywhere.
        "label": "gui start: pkexec's copy without a screen does not hand the window back",
        "file": "beantester/cli.py",
        "old": "        if root is None and type(exc).__name__ == \"TclError\" and linuxenv.started_by_pkexec():\n",
        "new": "        if False:\n",
        "test": "test_a_copy_that_cannot_reach_the_screen_hands_the_window_back",
    },
    {
        "label": "gui start: a fault in the window itself is handed back as well",
        "file": "beantester/cli.py",
        "old": "        if root is None and type(exc).__name__ == \"TclError\" and linuxenv.started_by_pkexec():\n",
        "new": "        if type(exc).__name__ == \"TclError\" and linuxenv.started_by_pkexec():\n",
        "test": "test_a_copy_that_cannot_reach_the_screen_hands_the_window_back",
    },
    {
        # The person again reads libbpf blaming the kernel above the program's sentence.
        "label": "capture_backend: an open without the rights leaves the library loud",
        "file": "beantester/capture_backend.py",
        "old": "    if _may_open(\"/\", None):\n        return\n    try:\n        import ctypes\n",
        "new": "    if True:\n        return\n    try:\n        import ctypes\n",
        "test": "test_linux_silences_the_library_only_before_an_open_it_has_no_right_to",
    },
    {
        "label": "capture_backend: root with the rights loses the library's words too",
        "file": "beantester/capture_backend.py",
        "old": "    if _may_open(\"/\", None):\n        return\n    try:\n        import ctypes\n",
        "new": "    if False:\n        return\n    try:\n        import ctypes\n",
        "test": "test_linux_silences_the_library_only_before_an_open_it_has_no_right_to",
    },
    {
        # The open succeeds without CAP_NET_RAW, and the silence would cover the session.
        "label": "capture_backend: a process missing only CAP_NET_RAW is silenced again",
        "file": "beantester/capture_backend.py",
        "old": "_OPENS = tuple(needed & ~(1 << _CAP_NET_RAW) for needed, _names in _CAPTURE_RIGHTS)\n",
        "new": "_OPENS = tuple(needed for needed, _names in _CAPTURE_RIGHTS)\n",
        "test": "test_linux_silences_the_library_only_before_an_open_it_has_no_right_to",
    },
    {
        # What the API reference says works, and the library's code does not do.
        "label": "capture_backend: eBPFDivert is handed NULL, which puts its stderr printer back",
        "file": "beantester/capture_backend.py",
        "old": "    set_print(_SILENT_PRINT)\n",
        "new": "    set_print(None)\n",
        "test": "test_linux_silences_the_library_only_before_an_open_it_has_no_right_to",
    },
    {
        "label": "tools: a tool's status line wraps past the page margin again",
        "file": "beantester/gui/toolbox/base.py",
        "old": "        self.label = wrapping_label(parent, \"\", pad=PAGE_WRAP_PAD)\n",
        "new": "        self.label = wrapping_label(parent, \"\")\n",
        "test": "test_every_wrapping_label_wraps_inside_its_own_margins",
    },
    {
        # The Linux finding itself: the Polish note under "Clean up the driver".
        "label": "diagnostics: the cleanup note wraps past the page margin again",
        "file": "beantester/gui/toolbox/diagnostics.py",
        "old": "        self.clean_note = wrapping_label(self.frame, T(self.blocker) if self.blocker else \"\",\n"
               "                                         pad=PAGE_WRAP_PAD)\n",
        "new": "        self.clean_note = wrapping_label(self.frame, T(self.blocker) if self.blocker else \"\")\n",
        "test": "test_every_wrapping_label_wraps_inside_its_own_margins",
    },
    {
        "label": "theme: a card's wrap pad counts the card's padding on one side only",
        "file": "beantester/gui/theme.py",
        "old": "CARD_WRAP_PAD = (CARD_PADDING[0], CARD_PADDING[0], SPACE[\"tight\"])\n",
        "new": "CARD_WRAP_PAD = (CARD_PADDING[0], SPACE[\"tight\"])\n",
        "test": "test_every_wrapping_label_wraps_inside_its_own_margins",
    },
    {
        "label": "about: the prose's wrap pad forgets the window's own padding again",
        "file": "beantester/gui/panels/about.py",
        "old": "pad=(WINDOW_PADDING, 12, 12, WINDOW_PADDING, SPACE[\"tight\"]))\n",
        "new": "pad=(12, 12, 16))\n",
        "test": "test_every_wrapping_label_wraps_inside_its_own_margins",
    },
    {
        # Caught at 175 % only: 24 design px scale to 42, the margins to 18 + 18 + 7.
        "label": "labels: a pad's parts are summed before they are scaled again",
        "file": "beantester/gui/labels.py",
        "old": "        return sum(scaled(part) for part in pad)\n",
        "new": "        return scaled(sum(pad))\n",
        "test": "test_every_wrapping_label_wraps_inside_its_own_margins",
    },
    {
        # Packed only while it says something, so the margin check skipped it.
        "label": "settings: a preference's error line wraps past the card's padding again",
        "file": "beantester/gui/panels/settings.py",
        "old": "            err = wrapping_label(panel.body, \"\", style=\"Bad.TLabel\", pad=CARD_WRAP_PAD)\n",
        "new": "            err = wrapping_label(panel.body, \"\", style=\"Bad.TLabel\")\n",
        "test": "test_every_wrapping_label_wraps_inside_its_own_margins",
    },
    {
        "label": "form: a section's error line wraps past the card's padding again",
        "file": "beantester/gui/form.py",
        "old": "                err = wrapping_label(body, \"\", style=\"Bad.TLabel\", pad=CARD_WRAP_PAD)\n",
        "new": "                err = wrapping_label(body, \"\", style=\"Bad.TLabel\")\n",
        "test": "test_every_wrapping_label_wraps_inside_its_own_margins",
    },
    {
        "label": "control: the \"matches nothing\" banner wraps past the card's padding again",
        "file": "beantester/gui/pages/control.py",
        "old": "        self.app.target_warning = wrapping_label(body, \"\", style=\"Bad.TLabel\", pad=CARD_WRAP_PAD)\n",
        "new": "        self.app.target_warning = wrapping_label(body, \"\", style=\"Bad.TLabel\")\n",
        "test": "test_every_wrapping_label_wraps_inside_its_own_margins",
    },
    {
        "label": "settings: the narrowing verdict wraps past the card's padding again",
        "file": "beantester/gui/panels/settings.py",
        "old": "        self._scope_status = wrapping_label(body, \"\", style=\"Hint.TLabel\", pad=CARD_WRAP_PAD)\n",
        "new": "        self._scope_status = wrapping_label(body, \"\", style=\"Hint.TLabel\")\n",
        "test": "test_every_wrapping_label_wraps_inside_its_own_margins",
    },
    {
        "label": "cli: --simulate names WinDivert, on Linux too",
        "file": "beantester/cli.py",
        "old": "        log.info(\"SIMULATION mode (synthetic traffic, no capture driver).\")\n",
        "new": "        log.info(\"SIMULATION mode (synthetic traffic, no WinDivert).\")\n",
        "test": "test_the_words_both_systems_read_name_no_windows_driver",
    },
    {
        # No WinDivert, and no word of what the option spares either.
        "label": "cli: --simulate's help no longer says it needs no driver and no rights",
        "file": "beantester/cli.py",
        "old": "                   help=\"synthetic traffic instead of a real capture (no capture driver, \"\n"
               "                        \"no administrator or root rights)\")\n",
        "new": "                   help=\"synthetic traffic instead of a real capture\")\n",
        "test": "test_the_words_both_systems_read_name_no_windows_driver",
    },
    {
        "label": "cli: --doctor's help no longer names the rights and the driver it checks",
        "file": "beantester/cli.py",
        "old": "                    help=\"check the environment (capture rights, pydivert, the capture \"\n"
               "                         \"driver, temp leftovers, clock step) and exit\")\n",
        "new": "                    help=\"check the environment (pydivert, temp leftovers, clock step) and exit\")\n",
        "test": "test_the_words_both_systems_read_name_no_windows_driver",
    },
    # -- the ICE column (ice.py, 2026-11-04) -------------------------------- #
    {
        "label": "ice: a message without the magic cookie passes for STUN",
        "file": "beantester/ice.py",
        "old": "    if size < 20 or payload[0] & 0xC0 or payload[4:8] != COOKIE:\n",
        "new": "    if size < 20 or payload[0] & 0xC0:\n",
        "test": "test_what_is_not_stun_is_none",
    },
    {
        # A datagram longer than the message it carries is not one message.
        "label": "ice: the STUN length only has to fit the datagram",
        "file": "beantester/ice.py",
        "old": "    if size & 3 or ((payload[2] << 8) | payload[3]) + 20 != size:\n",
        "new": "    if size & 3 or ((payload[2] << 8) | payload[3]) + 20 > size:\n",
        "test": "test_what_is_not_stun_is_none",
    },
    {
        "label": "ice: the class is read from swapped bits",
        "file": "beantester/ice.py",
        "old": "    kind = ((bits & 0x0100) >> 7) | ((bits & 0x0010) >> 4)\n",
        "new": "    kind = ((bits & 0x0010) >> 3) | ((bits & 0x0100) >> 8)\n",
        "test": "test_every_class_and_turn_method_as_the_rfcs_number_them",
    },
    {
        "label": "ice: an IPv6 XOR-MAPPED-ADDRESS is XORed without the transaction ID",
        "file": "beantester/ice.py",
        "old": "        mask = int.from_bytes(payload[4:20], \"big\")\n",
        "new": "        mask = int.from_bytes(payload[4:8], \"big\") << 96\n",
        "test": "test_the_rfc_5769_answers_name_the_mapped_address",
    },
    {
        # The answer this machine sends names the PEER's address.
        "label": "ice: an answer this machine sent teaches its public address",
        "file": "beantester/ice.py",
        "old": "        if mapped is not None and kind == SUCCESS and not is_out:\n",
        "new": "        if mapped is not None and kind == SUCCESS:\n",
        "test": "test_only_an_answer_that_came_in_names_this_networks_address",
    },
    {
        "label": "ice: a public address learned late leaves the hairpin labelled WAN",
        "file": "beantester/ice.py",
        "old": "        hairpins = [k for k, f in self._wan.items() "
               "if canonical_ip(f.row[\"remote_ip\"]) == address]\n",
        "new": "        hairpins = []\n",
        "test": "test_a_public_address_learned_late_turns_wan_into_nat_even_on_a_finished_flow",
    },
    {
        # RFC 9443: 64-79 is ChannelData only to or from a TURN server, QUIC elsewhere.
        "label": "ice: ChannelData is read on a flow that never spoke TURN",
        "file": "beantester/ice.py",
        "old": "        if flow.turn and 64 <= first <= 79 and _end(raw, start) - start > 4:\n",
        "new": "        if 64 <= first <= 79 and _end(raw, start) - start > 4:\n",
        "test": "test_the_channeldata_range_is_quic_on_a_flow_without_turn",
    },
    {
        # The relay would be named the path before any data moved.
        "label": "ice: a check carried through the relay counts as media",
        "file": "beantester/ice.py",
        "old": "            first = raw[start + 4]      # ChannelData: what the relay carries\n",
        "new": "            first = 22\n",
        "test": "test_a_relay_is_turn_and_is_done_only_at_the_media_it_carries",
    },
    {
        "label": "ice: a check carried through the relay spends the budget",
        "file": "beantester/ice.py",
        "old": "            if first < 4:\n"
               "                self._signalled(row, flow)  # a check to the peer, through the relay\n"
               "                return\n",
        "new": "            pass\n",
        "test": "test_a_relay_is_turn_and_is_done_only_at_the_media_it_carries",
    },
    {
        # A relay that only carried keepalives would stop being read after ~10
        # minutes, and a call moving onto it later would never be seen.
        "label": "ice: STUN signalling spends the budget",
        "file": "beantester/ice.py",
        "old": "        self._signalled(row, flow)\n        # Only an answer that came IN",
        "new": "        self._signalled(row, flow)\n        row[\"ice_n\"] -= 1\n"
               "        # Only an answer that came IN",
        "test": "test_signalling_spends_no_budget_but_has_a_ceiling_of_its_own",
    },
    {
        # An address query makes no path, so media on its flow never ended the reading.
        "label": "ice: media on a flow that only asked a STUN server spends nothing",
        "file": "beantester/ice.py",
        "old": "            if row[\"ice\"] == STUN:\n",
        "new": "            if False:\n",
        "test": "test_media_on_a_flow_that_only_asked_a_stun_server_still_spends_budget",
    },
    {
        "label": "ice: any packet that looks like media buys the call budget",
        "file": "beantester/ice.py",
        "old": "                elif row[\"packets\"] == 1:\n"
               "                    row[\"ice_n\"] = PROBE_CALL - 1",
        "new": "                elif True:\n"
               "                    row[\"ice_n\"] = PROBE_CALL - 1",
        "test": "test_only_the_first_packet_can_buy_the_call_budget",
    },
    {
        # The full way (IPv4 with options, and anything the short way passes on).
        "label": "ice: on the full way, any packet that looks like media buys the budget",
        "file": "beantester/ice.py",
        "old": "            row[\"ice_n\"] = 0                    # nothing a call carries (0-3: not STUN)\n"
               "        elif row[\"packets\"] == 1:\n",
        "new": "            row[\"ice_n\"] = 0                    # nothing a call carries (0-3: not STUN)\n"
               "        elif True:\n",
        "test": "test_ipv4_with_options_takes_the_full_way_to_the_same_answers",
    },
    {
        "label": "ice: any ChannelData frame buys the call budget",
        "file": "beantester/ice.py",
        "old": "            row[\"ice_n\"] = 0                    # STUN's range with no STUN in it\n"
               "        elif row[\"packets\"] == 1:\n",
        "new": "            row[\"ice_n\"] = 0                    # STUN's range with no STUN in it\n"
               "        elif True:\n",
        "test": "test_only_the_first_packet_can_buy_the_call_budget",
    },
    {
        # Random UDP that opened in a media range would be read for the whole budget.
        "label": "ice: a packet no call carries only spends one",
        "file": "beantester/ice.py",
        "old": "                    row[\"ice_n\"] = 0                # nothing a call carries\n",
        "new": "                    row[\"ice_n\"] -= 1\n",
        "test": "test_a_flow_that_opened_like_a_call_is_dropped_at_its_first_packet_that_is_not",
    },
    {
        "label": "ice: on the full way, a packet no call carries only spends one",
        "file": "beantester/ice.py",
        "old": "            row[\"ice_n\"] = 0                    # nothing a call carries (0-3: not STUN)\n",
        "new": "            row[\"ice_n\"] -= 1\n",
        "test": "test_a_flow_that_opened_like_a_call_is_dropped_at_its_first_packet_that_is_not",
    },
    {
        "label": "ice: 64-79 without a frame only spends one",
        "file": "beantester/ice.py",
        "old": "            row[\"ice_n\"] = 0                    # 64-79 without a frame: QUIC, not a call\n",
        "new": "            row[\"ice_n\"] -= 1\n",
        "test": "test_ipv4_with_options_takes_the_full_way_to_the_same_answers",
    },
    {
        "label": "ice: a frame with STUN's first byte and no STUN only spends one",
        "file": "beantester/ice.py",
        "old": "            row[\"ice_n\"] = 0                    # STUN's range with no STUN in it\n",
        "new": "            row[\"ice_n\"] -= 1\n",
        "test": "test_a_frame_whose_data_only_starts_like_stun_ends_the_reading",
    },
    {
        # A relay the call was already using would never be read past its first packet.
        "label": "ice: the short way turns a ChannelData frame down",
        "file": "beantester/ice.py",
        "old": "            if first >= 4 and not framed:\n",
        "new": "            if first >= 4:\n",
        "test": "test_a_relay_the_call_was_already_using_is_turn_at_the_check_it_carries",
    },
    {
        "label": "ice: a ChannelData frame is taken whatever its length",
        "file": "beantester/ice.py",
        "old": "    if not length or (size != length + 4 and size != ((length + 3) & ~3) + 4):\n",
        "new": "    if not length:\n",
        "test": "test_a_channeldata_frame_is_read_by_its_length",
    },
    {
        "label": "ice: a padded ChannelData frame is turned down",
        "file": "beantester/ice.py",
        "old": "    if not length or (size != length + 4 and size != ((length + 3) & ~3) + 4):\n",
        "new": "    if not length or size != length + 4:\n",
        "test": "test_a_channeldata_frame_is_read_by_its_length",
    },
    {
        "label": "ice: a frame is taken whatever it carries",
        "file": "beantester/ice.py",
        "old": "    return inner < 4 or 20 <= inner <= 63 or 128 <= inner <= 191\n",
        "new": "    return True\n",
        "test": "test_a_channeldata_frame_is_read_by_its_length",
    },
    {
        # QUIC on 443 is everywhere: a frame alone would label it TURN.
        "label": "ice: a ChannelData frame alone makes a relay",
        "file": "beantester/ice.py",
        "old": "        message = stun(memoryview(raw)[start + 4:end]) if inner < 4 else None\n"
               "        if message is not None:\n",
        "new": "        message = stun(memoryview(raw)[start + 4:end]) if inner < 4 else None\n"
               "        if True:\n",
        "test": "test_a_relay_the_call_was_already_using_is_turn_at_the_check_it_carries",
    },
    {
        "label": "ice: the STUN inside a frame is taken from its first byte",
        "file": "beantester/ice.py",
        "old": "        message = stun(memoryview(raw)[start + 4:end]) if inner < 4 else None\n",
        "new": "        message = (1, 0, False, None, -1) if inner < 4 else None\n",
        "test": "test_a_frame_whose_data_only_starts_like_stun_ends_the_reading",
    },
    {
        # The answer through a relay names the RELAY's address: learned, every check
        # to that server would read NAT.
        "label": "ice: a check through the relay teaches the public address",
        "file": "beantester/ice.py",
        "old": "            flow.turn = True\n"
               "            row[\"ice_n\"] = PROBE_ICE\n",
        "new": "            flow.turn = True\n"
               "            if message[3]:\n"
               "                self._learn(message[3])\n"
               "            row[\"ice_n\"] = PROBE_ICE\n",
        "test": "test_a_check_through_the_relay_teaches_no_public_address",
    },
    {
        "label": "ice: the first STUN on a call that was going cuts its budget",
        "file": "beantester/ice.py",
        "old": "            row[\"ice_n\"] = max(row[\"ice_n\"], PROBE_ICE)\n",
        "new": "            row[\"ice_n\"] = PROBE_ICE\n",
        "test": "test_a_keepalive_on_a_call_that_was_going_leaves_it_the_time_to_its_check",
    },
    {
        "label": "ice: two IPv6 ends on one /64 are not one network",
        "file": "beantester/ice.py",
        "old": "    return len(raw) >= 40 and raw[0] >> 4 == 6 and raw[8:16] == raw[24:32]\n",
        "new": "    return False\n",
        "test": "test_ipv6_on_one_link_is_lan_even_on_global_addresses",
    },
    {
        "label": "ice: checks outrank TURN on a flow that carried both",
        "file": "beantester/ice.py",
        "old": "        if flow.turn:\n"
               "            label = TURN\n"
               "        elif flow.check:\n"
               "            label = flow.where or self._where(key, flow, raw)\n",
        "new": "        if flow.check:\n"
               "            label = flow.where or self._where(key, flow, raw)\n"
               "        elif flow.turn:\n"
               "            label = TURN\n",
        "test": "test_turn_outranks_the_checks_that_came_first",
    },
    {
        "label": "ice: forgetting a gone row's flow forgets nothing",
        "file": "beantester/ice.py",
        "old": "        gone = [key for key in self._flows if key not in rows]\n",
        "new": "        gone = []\n",
        "test": "test_prune_and_clear_forget_what_they_should",
    },
    {
        "label": "ice: the timeline switches at the first tick a path leads",
        "file": "beantester/ice.py",
        "old": "        if self._held < SWITCH_TICKS:\n            return None\n",
        "new": "",
        "test": "test_a_path_has_to_lead_twice_in_a_row",
    },
    {
        "label": "ice: the named path gives way while it still carries data",
        "file": "beantester/ice.py",
        "old": "        if best == self._active or active_bytes >= ACTIVE_BYTES:\n",
        "new": "        if best == self._active:\n",
        "test": "test_the_named_path_keeps_its_place_while_it_carries_data",
    },
    {
        # "TURN a -> TURN a" at every burst of a call's second connection to one relay.
        "label": "ice: each flow is a path of its own, not each far end",
        "file": "beantester/ice.py",
        "old": "        end = endpoint(row[\"remote_ip\"], row[\"remote_port\"])\n",
        "new": "        end = (endpoint(row[\"remote_ip\"], row[\"remote_port\"]), id(flow))\n",
        "test": "test_two_flows_to_one_relay_are_one_path",
    },
    {
        "label": "ice: the flows to one far end are not summed",
        "file": "beantester/ice.py",
        "old": "        ends[end] = (total + carried, label, most)\n",
        "new": "        ends[end] = (max(total, carried), label, most)\n",
        "test": "test_two_flows_to_one_far_end_are_summed",
    },
    {
        "label": "ice: data back on the same path reads as a new choice",
        "file": "beantester/ice.py",
        "old": "        self._was = self._active\n",
        "new": "",
        "test": "test_data_again_on_the_same_path_says_so",
    },
    {
        "label": "ice: the timeline counts offered bytes instead of delivered ones",
        "file": "beantester/ice.py",
        "old": "    history.append(flow.row[\"sent\"])\n",
        "new": "    history.append(flow.row[\"bytes\"])\n",
        "test": "test_a_path_this_session_blocks_carries_nothing",
    },
    {
        "label": "ice: data that stops is never said to have stopped",
        "file": "beantester/ice.py",
        "old": "        text = f\"ICE path: no data (was {self._shown})\"\n"
               "        self._was = self._active\n"
               "        self._active, self._shown, self._quiet_since = None, \"\", None\n"
               "        return text\n",
        "new": "        return None\n",
        "test": "test_data_that_stops_is_named_after_the_quiet_time",
    },
    {
        "label": "connlog: a trim leaves the ICE state of the rows it dropped",
        "file": "beantester/connlog.py",
        "old": "            self._ice.prune(self.rows)\n",
        "new": "",
        "test": "test_trim_and_clear_take_the_ice_state_with_the_rows",
    },
    {
        "label": "connlog: a new session keeps the last one's ICE state",
        "file": "beantester/connlog.py",
        "old": "            self.rows.clear()\n            self._ice.clear()\n",
        "new": "            self.rows.clear()\n",
        "test": "test_trim_and_clear_take_the_ice_state_with_the_rows",
    },
    {
        # The capture thread is where log() runs: a raise there ends the session.
        "label": "connlog: a probe that raises reaches the capture thread",
        "file": "beantester/connlog.py",
        "old": "                try:\n"
               "                    self._ice.observe(c, key, packet.raw, is_out)\n"
               "                except Exception as _exc:\n",
        "new": "                if True:\n"
               "                    self._ice.observe(c, key, packet.raw, is_out)\n"
               "                if False:\n",
        "test": "test_a_probe_that_raises_never_reaches_the_capture_thread",
    },
    {
        "label": "connlog: a TCP row is read by the ICE probe",
        "file": "beantester/connlog.py",
        "old": "                         ice=\"\", ice_n=PROBE_FIRST if proto == \"UDP\" else 0)\n",
        "new": "                         ice=\"\", ice_n=PROBE_FIRST)\n",
        "test": "test_a_tcp_row_is_never_read",
    },
    {
        # The order before 2026-11-04: the row was logged after the corruption, so
        # at --corrupt 100 a STUN message reached the probe with a flipped bit.
        "label": "engine: the ICE column reads the corrupted bytes",
        "file": "beantester/engine.py",
        "old": "            self._conns_log.log(key, remote_ip, remote_port, local_port, is_out,\n"
               "                                size, now, proto, scoped=dec.scoped, packet=packet)\n"
               "            # Whether this packet's BYTES were changed decides whether the\n"
               "            # injector has to recompute its checksums - see _enqueue. Corruption\n"
               "            # is the only thing in this tool that edits a captured packet\n"
               "            # (core.corrupt_packet, via the payload setter); everything else\n"
               "            # either drops it, delays it or duplicates it unchanged.\n"
               "            modified = False\n"
               "            if dec.corrupt and self.core.corrupt_packet(packet, rng):\n"
               "                self._bump(\"corrupted\")\n"
               "                modified = True\n",
        "new": "            modified = False\n"
               "            if dec.corrupt and self.core.corrupt_packet(packet, rng):\n"
               "                self._bump(\"corrupted\")\n"
               "                modified = True\n"
               "            self._conns_log.log(key, remote_ip, remote_port, local_port, is_out,\n"
               "                                size, now, proto, scoped=dec.scoped, packet=packet)\n",
        "test": "test_the_ice_column_reads_the_bytes_the_application_sent",
    },
    {
        "label": "engine: a dropped packet is not shown to the ICE probe",
        "file": "beantester/engine.py",
        "old": "                                    scoped=dec.scoped, packet=packet)\n"
               "                continue\n",
        "new": "                                    scoped=dec.scoped)\n"
               "                continue\n",
        "test": "test_a_dropped_packet_is_read_too",
    },
    {
        # Without its own try, a timeline fault kills the watchdog thread - and with
        # it the deadline and the fail-open checks.
        "label": "engine: the ICE timeline runs outside a try of its own",
        "file": "beantester/engine.py",
        "old": "            try:\n"
               "                path = self._conns_log.ice_tick(time.monotonic())\n"
               "                if path:\n"
               "                    self.log_event(\"PATH\", path)\n"
               "            except Exception as _exc:\n"
               "                crashlog.note(_exc, \"engine.ice\")\n",
        "new": "            path = self._conns_log.ice_tick(time.monotonic())\n"
               "            if path:\n"
               "                self.log_event(\"PATH\", path)\n",
        "test": "test_a_failing_timeline_leaves_the_watchdog_its_deadline",
    },
    {
        # Ping splits its results at a mark: a path change would split them for a
        # change that alters nothing the session does to traffic.
        "label": "engine: a PATH event becomes a session mark",
        "file": "beantester/engine.py",
        "old": "MARK_KINDS = frozenset({\"START\", \"CHANGE\", \"SCENARIO\", \"STOP\"})",
        "new": "MARK_KINDS = frozenset({\"START\", \"CHANGE\", \"SCENARIO\", \"STOP\", \"PATH\"})",
        "test": "test_the_watchdog_logs_the_path_as_an_event_that_is_no_session_mark",
    },
    {
        "label": "conns: a column added since the layout was saved stays hidden",
        "file": "beantester/gui/pages/conns.py",
        "old": "    return saved + [column for column in COLUMNS if column not in seen]\n",
        "new": "    return saved\n",
        "test": "test_columns_to_show_adds_only_what_the_saved_layout_never_knew",
    },
    {
        # A dict in a hand-edited ui.json is unhashable: it stopped the program from
        # starting when the table made a set of the ids.
        "label": "conns: a saved column id that is not a string reaches the table",
        "file": "beantester/gui/pages/conns.py",
        "old": "    saved = [column for column in saved if isinstance(column, str)]\n",
        "new": "",
        "test": "test_columns_to_show_adds_only_what_the_saved_layout_never_knew",
    },
    {
        "label": "conns: a list of known columns is trusted whatever it holds",
        "file": "beantester/gui/pages/conns.py",
        "old": "    if isinstance(known, list) and all(isinstance(column, str) for column in known):\n",
        "new": "    if isinstance(known, list):\n",
        "test": "test_columns_to_show_adds_only_what_the_saved_layout_never_knew",
    },
    {
        # Without the list, the next start sees ICE as new again: a column the user
        # hid would come back on every start.
        "label": "conns: the layout is saved without the columns it was chosen from",
        "file": "beantester/gui/pages/conns.py",
        "old": "        self.app.ui.set(\"conn_columns_known\", list(COLUMNS))\n",
        "new": "",
        "test": "test_a_column_added_since_the_layout_was_saved_is_shown_once",
    },
    {
        "label": "views: ice: is no search field",
        "file": "beantester/views.py",
        "old": "    \"ice\":     (KIND_PROCESS, lambda c, m: c.get(\"ice\")),\n",
        "new": "",
        "test": "test_the_ice_field_finds_a_path_and_plain_text_is_unchanged",
    },
    {
        "label": "csv: the connections export loses its ice column",
        "file": "beantester/gui/csv_export.py",
        "old": "        f\"{max(0.0, now - last):.1f}\",\n"
               "        c.get(\"ice\") or \"\", scoped_packets(c))]",
        "new": "        f\"{max(0.0, now - last):.1f}\",\n"
               "        \"\", scoped_packets(c))]",
        "test": "test_export_connections_csv_writes_the_current_view",
    },
    {
        "label": "cli: --log-conns drops the ICE token",
        "file": "beantester/cli.py",
        "old": "        ice = f\" ice={c['ice']}\" if c.get(\"ice\") else \"\"\n",
        "new": "        ice = \"\"\n",
        "test": "test_the_conns_listing_ends_an_ice_row_with_its_token",
    },
    # -- the call scope (decide() step 2 by what a packet is) --------------- #
    {
        "label": "call scope: an early 'no destination' return skips the call test",
        "file": "beantester/core.py",
        "old": "        parts = self.call_parts\n        if not parts:\n",
        "new": "        if not self.dst_active:\n            return False\n"
               "        parts = self.call_parts\n        if not parts:\n",
        "test": "test_a_call_scope_alone_spares_everything_else",
    },
    {
        "label": "call scope: TCP is parsed like UDP",
        "file": "beantester/core.py",
        "old": "        if is_tcp or raw is None:\n",
        "new": "        if raw is None:\n",
        "test": "test_only_media_asks_about_the_flow_and_tcp_is_not_even_read",
    },
    {
        "label": "call scope: a packet without its bytes goes to the parser",
        "file": "beantester/core.py",
        "old": "        if is_tcp or raw is None:\n",
        "new": "        if is_tcp:\n",
        "test": "test_a_packet_without_its_bytes_is_no_part_of_a_call",
    },
    {
        "label": "call scope: media counts without asking about the flow",
        "file": "beantester/core.py",
        "old": "            part = CALL_MEDIA if row is not None and row[\"ice\"] else 0\n",
        "new": "            part = CALL_MEDIA\n",
        "test": "test_media_counts_only_on_a_flow_that_has_carried_stun",
    },
    {
        "label": "call scope: any row in the log has carried STUN",
        "file": "beantester/core.py",
        "old": "            part = CALL_MEDIA if row is not None and row[\"ice\"] else 0\n",
        "new": "            part = CALL_MEDIA if row is not None else 0\n",
        "test": "test_through_the_engine_a_call_loses_its_media_and_keeps_its_checks",
    },
    {
        "label": "call scope: one switch on puts every part in scope",
        "file": "beantester/core.py",
        "old": "        if not part & parts:\n"
               "            return True\n",
        "new": "        if not part:\n"
               "            return True\n",
        "test": "test_each_switch_reaches_its_own_part_only",
    },
    {
        "label": "call scope: switching it on leaves the step 2 gate shut",
        "file": "beantester/core.py",
        "old": "            self.call_parts = parts\n            self._re_aim()\n",
        "new": "            self.call_parts = parts\n",
        "test": "test_a_call_scope_alone_spares_everything_else",
    },
    {
        "label": "call scope: the step 2 gate does not count it",
        "file": "beantester/core.py",
        "old": "        self._aimed = bool(self.dst_active or self.family_wanted is not None\n"
               "                           or self.call_parts or self._payload is not None)\n",
        "new": "        self._aimed = bool(self.dst_active or self.family_wanted is not None\n"
               "                           or self._payload is not None)\n",
        "test": "test_a_call_scope_alone_spares_everything_else",
    },
    {
        "label": "step 2 gate: the destination setter leaves it as it was",
        "file": "beantester/core.py",
        "old": "            self.dst_port_matcher = port_matcher\n            self._re_aim()\n",
        "new": "            self.dst_port_matcher = port_matcher\n",
        "test": "test_the_scope_gate_follows_every_setter",
    },
    {
        "label": "step 2 gate: the family setter leaves it as it was",
        "file": "beantester/core.py",
        "old": "frozenset(wanted)\n            self._re_aim()\n",
        "new": "frozenset(wanted)\n",
        "test": "test_the_scope_gate_follows_every_setter",
    },
    {
        "label": "call scope: not counted as targeting",
        "file": "beantester/core.py",
        "old": "            return bool(self.target_active or self.dst_active or self.call_parts\n"
               "                        or self._payload is not None)\n",
        "new": "            return bool(self.target_active or self.dst_active\n"
               "                        or self._payload is not None)\n",
        "test": "test_the_call_scope_counts_as_targeting",
    },
    {
        "label": "call part: TURN control reads as a check",
        "file": "beantester/ice.py",
        "old": "        if method in TURN_CONTROL:\n            return CALL_TURN_CONTROL\n",
        "new": "        if method in TURN_CONTROL:\n            return CALL_CHECKS\n",
        "test": "test_every_part_of_a_call_is_named_from_its_bytes",
    },
    {
        "label": "call part: Send and Data are not what they carry",
        "file": "beantester/ice.py",
        "old": "        if method == SEND or method == DATA:\n",
        "new": "        if False:\n",
        "test": "test_every_part_of_a_call_is_named_from_its_bytes",
    },
    {
        "label": "call part: a Send with no DATA is a check",
        "file": "beantester/ice.py",
        "old": "            return (CALL_CHECKS if 0 <= carried < 4\n",
        "new": "            return (CALL_CHECKS if carried < 4\n",
        "test": "test_every_part_of_a_call_is_named_from_its_bytes",
    },
    {
        "label": "call part: a frame with STUN's first byte and no STUN is a check",
        "file": "beantester/ice.py",
        "old": "        return CALL_CHECKS if stun(memoryview(raw)[start + 4:end]) is not None else 0\n",
        "new": "        return CALL_CHECKS\n",
        "test": "test_every_part_of_a_call_is_named_from_its_bytes",
    },
    {
        "label": "call part: media in a frame proves itself",
        "file": "beantester/ice.py",
        "old": "            return CALL_LOOKS_MEDIA     # the frame carries DTLS or RTP",
        "new": "            return CALL_MEDIA     # the frame carries DTLS or RTP",
        "test": "test_every_part_of_a_call_is_named_from_its_bytes",
    },
    {
        "label": "call part: DTLS and RTP prove themselves",
        "file": "beantester/ice.py",
        "old": "    if 20 <= first <= 63 or 128 <= first <= 191:\n        return CALL_LOOKS_MEDIA\n",
        "new": "    if 20 <= first <= 63 or 128 <= first <= 191:\n        return CALL_MEDIA\n",
        "test": "test_every_part_of_a_call_is_named_from_its_bytes",
    },
    {
        "label": "call part: 64-79 is a frame whatever its Length",
        "file": "beantester/ice.py",
        "old": "        if not _channel_framed(raw, start):\n            return 0\n"
               "        if raw[start + 4] >= 4:\n",
        "new": "        if raw[start + 4] >= 4:\n",
        "test": "test_every_part_of_a_call_is_named_from_its_bytes",
    },
    {
        "label": "engine: decide() is not given the packet's bytes",
        "file": "beantester/engine.py",
        "old": "is_synack=is_synack,\n                                   raw=raw)\n",
        "new": "is_synack=is_synack)\n",
        "test": "test_through_the_engine_a_call_loses_its_media_and_keeps_its_checks",
    },
    {
        "label": "engine: the call scope is never told which flows carried STUN",
        "file": "beantester/engine.py",
        "old": "        self.core.read_call_flows_from(self._conns_log.rows.get)\n",
        "new": "",
        "test": "test_through_the_engine_a_call_loses_its_media_and_keeps_its_checks",
    },
    {
        "label": "settings: the call switches reach the wrong parts",
        "file": "beantester/settings.py",
        "old": "        engine.set_call_parts(bool(g(\"call_checks\")), bool(g(\"call_turn_control\")),\n"
               "                              bool(g(\"call_media\")))\n",
        "new": "        engine.set_call_parts(bool(g(\"call_media\")), bool(g(\"call_turn_control\")),\n"
               "                              bool(g(\"call_checks\")))\n",
        "test": "test_through_the_engine_a_call_loses_its_media_and_keeps_its_checks",
    },
    {
        "label": "fields: the media switch bounds nothing",
        "file": "beantester/fields.py",
        "old": "          tip=\"tips.call_media\", cli=\"call-media\", narrows=True, needs=(UDP,)),\n",
        "new": "          tip=\"tips.call_media\", cli=\"call-media\", needs=(UDP,)),\n",
        "test": "test_a_call_scope_bounds_a_session",
    },
    {
        "label": "summary: each part says 'call only' again",
        "file": "beantester/summary.py",
        "old": "    return [tr(\"summary.call\", v=\", \".join(named))] if named else []\n",
        "new": "    return [tr(\"summary.call\", v=n) for n in named]\n",
        "test": "test_the_summary_names_the_parts_once",
    },
    # A split flow: the call scope puts a call's checks in scope while its media
    # pass on the same port pair (2026-11-09).
    {
        "label": "connlog: a row never counts its packets in scope",
        "file": "beantester/connlog.py",
        "old": "                c[\"scoped\"] = True\n"
               "                c[\"scoped_packets\"] += 1\n",
        "new": "                c[\"scoped\"] = True\n",
        "test": "test_a_split_call_counts_in_scope_only_the_packets_that_were",
    },
    {
        "label": "engine: every delivered byte counts as targeted traffic",
        "file": "beantester/engine.py",
        "old": "        self._conns_log.credit_delivered(key, size, is_out)\n"
               "        if not scoped:\n",
        "new": "        self._conns_log.credit_delivered(key, size, is_out)\n"
               "        if False:\n",
        "test": "test_a_split_call_counts_in_scope_only_the_packets_that_were",
    },
    {
        "label": "engine: the capture thread queues a packet without its verdict",
        "file": "beantester/engine.py",
        "old": "            queued = self._enqueue(rels[0], packet, key=key, modified=modified,\n"
               "                                   scoped=dec.scoped)\n",
        "new": "            queued = self._enqueue(rels[0], packet, key=key, modified=modified,\n"
               "                                   scoped=True)\n",
        "test": "test_a_split_call_counts_in_scope_only_the_packets_that_were",
    },
    {
        "label": "engine: the injector drops the packet's verdict",
        "file": "beantester/engine.py",
        "old": "                    self._log_delivered(key, size, is_out, scoped)\n",
        "new": "                    self._log_delivered(key, size, is_out)\n",
        "test": "test_a_split_call_counts_in_scope_only_the_packets_that_were",
    },
    {
        "label": "views: a share rounds up to 100%",
        "file": "beantester/views.py",
        "old": "    return f\"{min(99, int(percent))}%\"\n",
        "new": "    return f\"{round(percent)}%\"\n",
        "test": "test_a_share_in_scope_never_reads_like_all_or_none",
    },
    {
        "label": "views: a sliver in scope reads 0%",
        "file": "beantester/views.py",
        "old": "    if percent < 1.0:\n"
               "        return \"<1%\"\n",
        "new": "    if percent < 0.0:\n"
               "        return \"<1%\"\n",
        "test": "test_a_share_in_scope_never_reads_like_all_or_none",
    },
    {
        "label": "views: a row without the count is out of scope",
        "file": "beantester/views.py",
        "old": "        return (c.get(\"packets\") or 0) if c.get(\"scoped\") else 0\n",
        "new": "        return 0\n",
        "test": "test_a_share_in_scope_never_reads_like_all_or_none",
    },
    {
        "label": "views: the impaired column sorts by the flag, not the share",
        "file": "beantester/views.py",
        "old": "    \"scoped\": lambda c, now: scope_share(c),\n",
        "new": "    \"scoped\": lambda c, now: 1 if c.get(\"scoped\") else 0,\n",
        "test": "test_the_impaired_column_shows_the_share_of_a_split_connection",
    },
    {
        "label": "conns: the impaired cell shows the flag, not the share",
        "file": "beantester/gui/pages/conns.py",
        "old": "        share = scope_share(c)\n",
        "new": "        share = 1.0 if c.get(\"scoped\") else 0.0\n",
        "test": "test_the_impaired_column_shows_the_share_of_a_split_connection",
    },
    # A call scope that meets no call, and any targeting that catches nothing
    # (2026-11-09).
    {
        "label": "core: a call packet in scope never says so",
        "file": "beantester/core.py",
        "old": "        self.call_met = True\n"
               "        return False\n",
        "new": "        return False\n",
        "test": "test_the_core_knows_whether_a_ticked_part_has_passed",
    },
    {
        "label": "core: applying the same call parts forgets the call was met",
        "file": "beantester/core.py",
        "old": "            if parts != self.call_parts:\n"
               "                self.call_met = False\n",
        "new": "            if True:\n"
               "                self.call_met = False\n",
        "test": "test_the_core_knows_whether_a_ticked_part_has_passed",
    },
    {
        "label": "core: a new session inherits the last one's call",
        "file": "beantester/core.py",
        "old": "            # a new session has met no call yet, whatever the last one met\n"
               "            self.call_met = False\n",
        "new": "",
        "test": "test_the_core_knows_whether_a_ticked_part_has_passed",
    },
    {
        "label": "engine: no call scope still answers whether a call was met",
        "file": "beantester/engine.py",
        "old": "        if not core.call_parts:\n"
               "            return None\n"
               "        return core.call_met\n",
        "new": "        return core.call_met\n",
        "test": "test_the_engine_answers_none_without_a_call_scope",
    },
    {
        "label": "gui: the call card never says nothing ticked has passed",
        "file": "beantester/gui/pages/control.py",
        "old": "        text = T(\"fields.call_no_match\") if met is False else \"\"\n",
        "new": "        text = \"\"\n",
        "test": "test_a_call_scope_that_meets_no_call_says_so_in_its_card",
    },
    {
        "label": "gui: the Control page's refresh forgets the call card's line",
        "file": "beantester/gui/pages/control.py",
        "old": "    def refresh(self):\n"
               "        self._sync_call_note()\n",
        "new": "    def refresh(self):\n"
               "        pass\n",
        "test": "test_a_call_scope_that_meets_no_call_says_so_in_its_card",
    },
    {
        "label": "gui: the call card's line stays up once the session stops",
        "file": "beantester/gui/pages/control.py",
        "old": "        met = app.engine.call_parts_met() if app.running else None\n",
        "new": "        met = app.engine.call_parts_met()\n",
        "test": "test_a_call_scope_that_meets_no_call_says_so_in_its_card",
    },
    {
        "label": "cli: a destination that caught nothing goes unnamed",
        "file": "beantester/cli.py",
        "old": "        names.append(\"destination targeting\")\n",
        "new": "        pass\n",
        "test": "test_every_targeting_that_caught_nothing_is_called_out",
    },
    {
        "label": "cli: the family switches are no targeting",
        "file": "beantester/cli.py",
        "old": "            or g(\"ipv4_only\") or g(\"ipv6_only\")):\n",
        "new": "            ):\n",
        "test": "test_every_targeting_that_caught_nothing_is_called_out",
    },
    {
        "label": "cli: only a process target gets its share said",
        "file": "beantester/cli.py",
        "old": "    if names:\n"
               "        # Text channel only",
        "new": "    if names and names[0].startswith(\"process\"):\n"
               "        # Text channel only",
        "test": "test_every_targeting_that_caught_nothing_is_called_out",
    },
    # -- the STUN codec of the NAT and STUN tool (2026-11-09) ------------------- #
    {
        # A stale or damaged answer read as this computer's address.
        "label": "stun: a fingerprint that does not match is taken",
        "file": "beantester/stun.py",
        "old": "            if after != size or value_size != 4 or int.from_bytes(value, \"big\") != want:\n",
        "new": "            if after != size or value_size != 4:\n",
        "test": "test_a_changed_byte_or_a_cut_message_is_not_taken",
    },
    {
        "label": "stun: an attribute running past the end is read",
        "file": "beantester/stun.py",
        "old": "        if after > size:\n            return None\n",
        "new": "        if False:\n            return None\n",
        "test": "test_what_is_not_a_stun_message_is_none",
    },
    {
        "label": "stun: a message longer than the tool reads is taken",
        "file": "beantester/stun.py",
        "old": "    if size < HEADER or size > MAX_MESSAGE or data[0] & 0xC0",
        "new": "    if size < HEADER or data[0] & 0xC0",
        "test": "test_what_is_not_a_stun_message_is_none",
    },
    {
        # The IPv6 address is XORed with the cookie AND the transaction ID.
        "label": "stun: an IPv6 mapped address is unmasked with the cookie only",
        "file": "beantester/stun.py",
        "old": "                                        ^ int.from_bytes(mask, \"big\"))\n",
        "new": "                                        ^ int.from_bytes(mask[:4], \"big\"))\n",
        "test": "test_the_rfc_5769_answers_decode_to_the_addresses_the_rfc_states",
    },
    {
        # A lying or broken server would point the hairpin datagrams at port 0 or a
        # group address.
        "label": "stun: a mapped address no request can come from is taken",
        "file": "beantester/stun.py",
        "old": "    if (not port or address.is_unspecified or address.is_multicast\n",
        "new": "    if (False\n",
        "test": "test_an_address_no_request_can_come_from_is_no_answer",
    },
    # -- the NAT and STUN tool's logic (2026-11-09) ----------------------------- #
    {
        # Measured on a Windows Server VM: a datagram reaching the socket unasked
        # raises the firewall prompt (event 5031).
        "label": "nat: a pair's firewall is not told before the datagrams come",
        "file": "beantester/nettools/nat.py",
        "old": "        self._open_way(socks, public)\n",
        "new": "",
        "test": "test_the_firewall_is_told_before_anything_can_come_unasked",
    },
    {
        "label": "nat: a hairpin runs with a mapping that depends on the destination",
        "file": "beantester/nettools/nat.py",
        "old": "        if self.mapping != INDEPENDENT:\n",
        "new": "        if False:\n",
        "test": "test_a_mapping_that_depends_on_the_destination_sends_no_hairpin_at_all",
    },
    {
        "label": "nat: Stop does not stop a hairpin round",
        "file": "beantester/nettools/nat.py",
        "old": "            if not wanted():\n                return\n            a.send(",
        "new": "            a.send(",
        "test": "test_nothing_more_is_sent_after_stop_and_the_rest_says_so",
    },
    {
        "label": "nat: an answer from another address is taken",
        "file": "beantester/nettools/nat.py",
        "old": "                if source != (address, port):\n                    continue\n",
        "new": "",
        "test": "test_answers_from_another_address_or_to_another_question_are_not_taken",
    },
    {
        # Asked twice at one address, any router gives one port: "independent" unseen.
        "label": "nat: one address in both boxes is called independent",
        "file": "beantester/nettools/nat.py",
        "old": "        if _canonical(self.turn_at.address) == _canonical(self.stun_at.address):\n",
        "new": "        if False:\n",
        "test": "test_one_address_in_both_boxes_is_not_called_independent",
    },
    {
        "label": "nat: a STUN server that is not TURN is said to answer as one",
        "file": "beantester/nettools/nat.py",
        "old": "NOT_TURN_CODES = frozenset({400, 420})",
        "new": "NOT_TURN_CODES = frozenset()",
        "test": "test_each_turn_answer_says_what_it_is",
    },
    {
        "label": "nat: a relay handed out without a login is left on the server",
        "file": "beantester/nettools/nat.py",
        "old": "                    sock.send(stun.release_request(stun.transaction_id()),\n",
        "new": "                    (stun.release_request(stun.transaction_id()),\n",
        "test": "test_a_relay_handed_out_without_a_login_is_given_back",
    },
    {
        "label": "nat: a name that was not found is called blocked UDP",
        "file": "beantester/nettools/nat.py",
        "old": "        if public.detail == DETAIL_NO_STUN:\n",
        "new": "        if True:\n",
        "test": "test_names_that_are_not_found",
    },
    {
        # The hairpin datagrams go where the server says: only where its first answer said.
        "label": "nat: the pair sends to whatever address the server names",
        "file": "beantester/nettools/nat.py",
        "old": "        if any(found[0] != self.public[0] for found in public):\n",
        "new": "        if False:\n",
        "test": "test_the_pair_sends_only_to_the_public_address_the_first_answer_gave",
    },
    {
        # The TTL-1 datagrams delivered here and the lead are not the rounds.
        "label": "nat: a datagram that is not one of the rounds is counted",
        "file": "beantester/nettools/nat.py",
        "old": "        if data not in self.rounds:\n            return\n",
        "new": "",
        "test": "test_the_owners_router_two_devices_meet_only_when_they_start_together",
    },
    # -- the NAT and STUN tool after its review (2026-11-09) -------------------- #
    {
        # RFC 8489 section 5 / RFC 8656 section 7.2: with a new ID, a lost success
        # got 437 and its relay stayed on the server.
        "label": "nat: each try of a request is a new transaction",
        "file": "beantester/nettools/nat.py",
        "old": "            sock.send(request, (address, port))\n",
        "new": "            sock.send(build(stun.transaction_id()), (address, port))\n",
        "test": "test_a_try_again_is_the_same_request_so_a_lost_answer_leaves_no_relay",
    },
    {
        "label": "nat: a relay a 437 shows is left on the server",
        "file": "beantester/nettools/nat.py",
        "old": "    return message.kind == stun.SUCCESS or stun.error_code(message) == 437\n",
        "new": "    return message.kind == stun.SUCCESS\n",
        "test": "test_a_437_on_a_new_socket_is_a_relay_of_ours_and_is_given_back",
    },
    {
        "label": "nat: Stop during the first name lookup does not stop the second",
        "file": "beantester/nettools/nat.py",
        "old": "        self.stun_at = lookup(self.stun, self.net)\n        if not wanted():\n            return\n",
        "new": "        self.stun_at = lookup(self.stun, self.net)\n",
        "test": "test_stop_during_a_name_lookup_asks_and_sends_nothing_more",
    },
    {
        # int() refuses over 4300 digits with a ValueError, raised in a Tk callback.
        "label": "nat: a port of thousands of digits reaches int()",
        "file": "beantester/nettools/nat.py",
        "old": "    if (not text.isascii() or not text.isdigit() or len(text) > len(str(MAX_PORT))\n",
        "new": "    if (not text.isascii() or not text.isdigit()\n",
        "test": "test_what_is_not_one_server_is_refused_before_anything_is_sent",
    },
    {
        # A lying server would point the pair at a service of this computer.
        "label": "nat: a loopback or link-local public address is taken",
        "file": "beantester/nettools/nat.py",
        "old": "        if found is not None and found[0] != self.local and _here_only(found[0]):\n",
        "new": "        if False:\n",
        "test": "test_a_public_address_on_loopback_or_the_link_is_no_address",
    },
    {
        "label": "nat: a socket binds to every address of this computer",
        "file": "beantester/nettools/nat.py",
        "old": "            self.sock.bind((address, 0))\n",
        "new": "            self.sock.bind(('', 0))\n",
        "test": "test_the_receive_loop_takes_an_icmp_error_and_waits_on",
    },
    {
        "label": "nat: the TURN sockets take the STUN server's route",
        "file": "beantester/nettools/nat.py",
        "old": "        local = self.net.route_source(family, toward)\n",
        "new": "        local = self.local or self.net.route_source(family, toward)\n",
        "test": "test_every_socket_is_bound_to_this_computers_address_towards_its_server",
    },
    {
        # A run stopped after one failed transport said "no TURN on any transport".
        "label": "nat: no TURN is said from part of the transports",
        "file": "beantester/nettools/nat.py",
        "old": "    if _all_failed([state for found in states.values() for state in found]):\n",
        "new": "    if any(state == FAIL for found in states.values() for state in found):\n",
        "test": "test_no_turn_is_said_only_when_every_transport_was_checked",
    },
    {
        "label": "nat: a receive that always fails spins until the deadline",
        "file": "beantester/nettools/nat.py",
        "old": "                if error.errno not in PASSING_ERRORS:\n                    raise\n",
        "new": "",
        "test": "test_the_receive_loop_waits_on_only_for_errors_about_an_earlier_datagram",
    },
    {
        "label": "nat: a silent second port is called address-dependent",
        "file": "beantester/nettools/nat.py",
        "old": "        if third is None:\n            return BY_DESTINATION\n",
        "new": "",
        "test": "test_the_mapping_verdict_from_three_answers",
    },
    {
        # Nothing sent (a name not found) blamed the session's traffic filter.
        "label": "nat panel: a run with no flows is called not captured",
        "file": "beantester/gui/toolbox/nat.py",
        "old": "        if not run.flows:\n            return None\n",
        "new": "",
        "test": "test_the_session_line_says_what_the_session_does_to_these_packets",
    },
    {
        "label": "nat panel: a conclusion from part of the rows",
        "file": "beantester/gui/toolbox/nat.py",
        "old": "                if runner.finished is not None else ())\n",
        "new": "                if True else ())\n",
        "test": "test_a_run_shows_each_row_the_conclusion_and_the_time_it_took",
    },
    {
        "label": "nat panel: results are copied while the run goes on",
        "file": "beantester/gui/toolbox/nat.py",
        "old": "        if run is not None and self.runner.rows and not self.runner.running():\n",
        "new": "        if run is not None and self.runner.rows:\n",
        "test": "test_a_run_stopped_after_one_failed_turn_transport_does_not_say_no_turn",
    },
    {
        "label": "nat panel: Copy public address offered before there is one",
        "file": "beantester/gui/toolbox/nat.py",
        "old": "        popup(self.menu, {COPY_ADDRESS: nat.public_address(self.runner.rows) is not None,\n",
        "new": "        popup(self.menu, {COPY_ADDRESS: True,\n",
        "test": "test_the_row_menu_copies_the_public_address_without_logging_it",
    },
    {
        # The log is what goes with a bug report.
        "label": "nat panel: the copied public address is written to the log",
        "file": "beantester/gui/toolbox/nat.py",
        "old": "            copy_confirmed(self.app, address, T(\"tools.nat.address_logged\"), AREA)\n",
        "new": "            copy_confirmed(self.app, address, address, AREA)\n",
        "test": "test_the_row_menu_copies_the_public_address_without_logging_it",
    },
    {
        "label": "nat: the public address is taken from a row that has none",
        "file": "beantester/nettools/nat.py",
        "old": "        if row.test == \"public\" and row.result == \"tools.nat.result.address\":\n",
        "new": "        if row.result == \"tools.nat.result.address\" or row.test == \"mapping\":\n",
        "test": "test_the_public_address_is_the_public_row_s_address_alone",
    },
    {
        "label": "nat panel: closing the window does not stop the run",
        "file": "beantester/gui/toolbox/nat.py",
        "old": "    if runner is not None:\n        runner.stop()\n",
        "new": "    if runner is not None:\n        pass\n",
        "test": "test_closing_the_window_stops_the_run",
    },
    {
        "label": "ping panel: closing the window does not stop the ping",
        "file": "beantester/gui/toolbox/ping.py",
        "old": "    if runner is not None:\n        runner.stop()\n",
        "new": "    if runner is not None:\n        pass\n",
        "test": "test_closing_the_window_stops_every_tool_that_sends",
    },
    {
        "label": "toolbox: closing the window stops no tool that sends",
        "file": "beantester/gui/toolbox/__init__.py",
        "old": "        if tool.sends:\n            tool.factory.stop_window(app)\n",
        "new": "        if False:\n            tool.factory.stop_window(app)\n",
        "test": "test_closing_the_window_stops_every_tool_that_sends",
    },
    {
        "label": "app: the window closes without stopping the Tools tab's runs",
        "file": "beantester/gui/app.py",
        "old": "            toolbox.stop_sending(self)\n",
        "new": "            pass\n",
        "test": "test_closing_the_window_stops_every_tool_that_sends",
    },
    {
        "label": "nat: an address of the other IP version is taken",
        "file": "beantester/nettools/nat.py",
        "old": "        if found is not None and _family(found[0]) != sock.family:\n",
        "new": "        if False:\n",
        "test": "test_an_answer_with_no_usable_address_is_said_as_that",
    },
    {
        "label": "stun: an error class RFC 8489 does not have is a code",
        "file": "beantester/stun.py",
        "old": "    if not 3 <= hundreds <= 6 or number > 99:\n",
        "new": "    if number > 99:\n",
        "test": "test_the_error_code_is_a_number_and_a_wrong_one_is_none",
    },
    # -- TURN over TLS (PR 2, 2026-11-10) --------------------------------------- #
    {
        "label": "nat: no TURN transport over TLS",
        "file": "beantester/nettools/nat.py",
        "old": "TURN_TRANSPORTS = ((\"UDP\", 3478), (\"UDP\", 443), (\"TCP\", 3478), (\"TCP\", 80),\n                   (\"TLS\", 5349), (\"TLS\", 443))\n",
        "new": "TURN_TRANSPORTS = ((\"UDP\", 3478), (\"UDP\", 443), (\"TCP\", 3478), (\"TCP\", 80))\n",
        "test": "test_what_was_typed_becomes_a_server",
    },
    {
        "label": "nat: a typed port is not asked over TLS",
        "file": "beantester/nettools/nat.py",
        "old": "        return ((\"UDP\", server.port), (\"TCP\", server.port), (\"TLS\", server.port))\n",
        "new": "        return ((\"UDP\", server.port), (\"TCP\", server.port))\n",
        "test": "test_tls_is_asked_by_the_typed_name_and_answers_like_tcp",
    },
    {
        "label": "nat: TLS is asked for the address, not the typed name",
        "file": "beantester/nettools/nat.py",
        "old": "            what, data = self.net.tls_ask(family, self.turn_at.address, port, self.turn.host,\n",
        "new": "            what, data = self.net.tls_ask(family, self.turn_at.address, port, self.turn_at.address,\n",
        "test": "test_tls_is_asked_by_the_typed_name_and_answers_like_tcp",
    },
    {
        "label": "nat: a certificate out of date or for another name is just untrusted",
        "file": "beantester/nettools/nat.py",
        "old": "CERT_FAILURES = {9: \"date\", 10: \"date\", 62: \"name\", 64: \"name\"}\n",
        "new": "CERT_FAILURES = {}\n",
        "test": "test_a_refused_certificate_is_told_by_its_verify_code",
    },
    {
        "label": "nat: a port without TLS is said to fail the handshake",
        "file": "beantester/nettools/nat.py",
        "old": "                not_tls = isinstance(error, ssl.SSLEOFError) or error.reason in NOT_TLS_REASONS\n",
        "new": "                not_tls = False\n",
        "test": "test_the_real_tls_client_against_servers_that_do_not_speak_it",
    },
    {
        "label": "nat: a connection cut during the handshake is no answer",
        "file": "beantester/nettools/nat.py",
        "old": "            except (ConnectionResetError, ConnectionAbortedError):\n                return \"reset\", b\"\"\n",
        "new": "",
        "test": "test_the_real_tls_client_against_servers_that_do_not_speak_it",
    },
    {
        "label": "nat: no TLS library here is a failed TURN row",
        "file": "beantester/nettools/nat.py",
        "old": "        if what == \"no_tls\":\n            yield _skipped(\"turn\", \"tools.nat.detail.no_tls_here\", args)\n            return\n",
        "new": "",
        "test": "test_no_tls_library_is_not_checked_and_no_failure",
    },
    {
        "label": "nat: a TLS row that is not STUN is sent to the TLS row",
        "file": "beantester/nettools/nat.py",
        "old": "        if what == \"not_stun\" and transport == \"TCP\" and port in TLS_PORTS:\n",
        "new": "        if what == \"not_stun\" and port in TLS_PORTS:\n",
        "test": "test_each_tls_failure_says_what_it_is",
    },
    {
        "label": "nat: only TLS is said while TCP answers",
        "file": "beantester/nettools/nat.py",
        "old": "    if _all_failed(states.get(\"TCP\", [])) and OK in states.get(\"TLS\", ()):\n",
        "new": "    if OK in states.get(\"TLS\", ()):\n",
        "test": "test_the_conclusion_from_the_rows",
    },
    {
        "label": "nat: a transport not checked counts as failed",
        "file": "beantester/nettools/nat.py",
        "old": "    return bool(states) and all(state == FAIL for state in states)\n",
        "new": "    return bool(states) and all(state != OK for state in states)\n",
        "test": "test_the_conclusion_from_the_rows",
    },
    {
        "label": "nat: UDP failing with TCP answering says nothing",
        "file": "beantester/nettools/nat.py",
        "old": "    if any(OK in states.get(kind, ()) for kind in (\"TCP\", \"TLS\")):\n        return \"tools.nat.conclusion.turn_no_udp\"\n",
        "new": "",
        "test": "test_the_conclusion_from_the_rows",
    },
    {
        "label": "legal: the OpenSSL version is read from its first three numbers",
        "file": "beantester/legal.py",
        "old": "    words = ssl.OPENSSL_VERSION.split()\n    return words[1] if len(words) > 1 and words[1][:1].isdigit() else \"-\"\n",
        "new": "    return \"%d.%d.%d\" % ssl.OPENSSL_VERSION_INFO[:3]\n",
        "test": "test_the_openssl_row_names_the_version_this_python_loads",
    },
    {
        "label": "i18n: a space after a full-width stop",
        "file": "beantester/i18n.py",
        "old": "        if out and not out.endswith(WIDE_STOPS):\n",
        "new": "        if out:\n",
        "test": "test_sentences_join_with_a_space_except_after_a_full_width_stop",
    },
    {
        "label": "linux bundle: a bundled libssl passes",
        "file": "tools/linux_bundle.py",
        "old": "\"libssl.so\", \"libcrypto.so\")\n",
        "new": ")\n",
        "test": "test_the_systems_openssl_is_not_carried",
    },
    {
        "label": "linux bundle: a bundle without _ssl passes",
        "file": "tools/linux_bundle.py",
        "old": "\"libebpfdivert.so\", \"_ssl.\")\n",
        "new": "\"libebpfdivert.so\")\n",
        "test": "test_a_bundle_missing_what_it_must_carry_fails",
    },
    {
        "label": "sbom: the bundle audit stops recognising OpenSSL",
        "file": "tools/sbom.py",
        "old": "    (r\"openssl|libssl|libcrypto\", \"OpenSSL\"),\n",
        "new": "",
        "test": "test_the_bundle_guard_notices_a_component_the_registry_lacks",
    },
    {
        "label": "telemetry: an ssl import is no longer registered per file",
        "file": "tests/test_no_telemetry.py",
        "old": "REACHING_MODULES = (\"socket\", \"webbrowser\", \"subprocess\", \"ssl\")\n",
        "new": "REACHING_MODULES = (\"socket\", \"webbrowser\", \"subprocess\")\n",
        "test": "test_only_named_files_may_import_a_module_that_reaches_outside",
    },
    {
        "label": "telemetry: a call on ssl is no longer registered",
        "file": "tests/test_no_telemetry.py",
        "old": "CALLED_MODULES = (\"socket\", \"webbrowser\", \"ssl\")\n",
        "new": "CALLED_MODULES = (\"socket\", \"webbrowser\")\n",
        "test": "test_every_socket_and_browser_use_is_a_named_exception",
    },
    # -- Stop during a TCP or TLS connection (the review of the TLS change) --------- #
    {
        "label": "nat: a stream stopped while connecting still sends its request",
        "file": "beantester/nettools/nat.py",
        "old": "    if not wanted():\n        return \"stopped\", b\"\"\n    try:\n        conn.sendall(data)\n",
        "new": "    try:\n        conn.sendall(data)\n",
        "test": "test_the_real_client_stopped_once_connected_sends_nothing",
    },
    {
        "label": "nat: TLS stopped while connecting still makes the handshake",
        "file": "beantester/nettools/nat.py",
        "old": "            if not wanted():\n                return \"stopped\", b\"\"\n            raw.settimeout(",
        "new": "            raw.settimeout(",
        "test": "test_the_real_client_stopped_once_connected_sends_nothing",
    },
    {
        "label": "nat: a TURN row stopped while connecting is a failure",
        "file": "beantester/nettools/nat.py",
        "old": "        if what == \"stopped\":\n            return              # the rows of a run stopped here say \"not checked\"\n",
        "new": "",
        "test": "test_stop_while_a_connection_is_made_sends_no_request",
    },
    {
        "label": "nat: the TLS row does not hear Stop",
        "file": "beantester/nettools/nat.py",
        "old": "                                          request, TCP_S, wanted)\n",
        "new": "                                          request, TCP_S, lambda: True)\n",
        "test": "test_stop_while_a_connection_is_made_sends_no_request",
    },
    {
        "label": "nat: the TCP row does not hear Stop",
        "file": "beantester/nettools/nat.py",
        "old": "            what, data = self.net.tcp_ask(family, self.turn_at.address, port, request, TCP_S,\n                                          wanted)\n",
        "new": "            what, data = self.net.tcp_ask(family, self.turn_at.address, port, request, TCP_S,\n                                          lambda: True)\n",
        "test": "test_stop_while_a_connection_is_made_sends_no_request",
    },
    # -- payload-size scope (decide() step 2) and wire.payload_length ---------- #
    {
        "label": "payload scope: the step 2 gate does not count it",
        "file": "beantester/core.py",
        "old": "                           or self.call_parts or self._payload is not None)\n",
        "new": "                           or self.call_parts)\n",
        "test": "test_a_payload_scope_alone_spares_everything_else",
    },
    {
        "label": "payload scope: not counted as targeting",
        "file": "beantester/core.py",
        "old": "self.call_parts\n                        or self._payload is not None)\n",
        "new": "self.call_parts)\n",
        "test": "test_the_scope_gate_follows_the_payload_setter",
    },
    {
        "label": "payload scope: its setter leaves the gate as it was",
        "file": "beantester/core.py",
        "old": "                             if udp_matcher or tcp_matcher else None)\n            self._re_aim()\n",
        "new": "                             if udp_matcher or tcp_matcher else None)\n",
        "test": "test_the_scope_gate_follows_the_payload_setter",
    },
    {
        "label": "payload scope: an unreadable size is asked of the matcher",
        "file": "beantester/core.py",
        "old": "        verdict = self[size] = size >= 0 and bool(self.matcher.matches(size))\n",
        "new": "        verdict = self[size] = bool(self.matcher.matches(size))\n",
        "test": "test_what_cannot_be_read_is_never_in_scope",
    },
    {
        "label": "payload scope: a size outside the expression is in scope",
        "file": "beantester/core.py",
        "old": "            if verdicts is None or raw is None or not verdicts[payload_length(raw, is_tcp)]:\n",
        "new": "            if verdicts is None or raw is None:\n",
        "test": "test_a_payload_scope_alone_spares_everything_else",
    },
    {
        "label": "payload scope: the protocol left empty is in scope",
        "file": "beantester/core.py",
        "old": "                              _SizeVerdicts(tcp_matcher) if tcp_matcher else None)\n",
        "new": "                              _SizeVerdicts(tcp_matcher))\n",
        "test": "test_filling_in_one_protocol_leaves_the_other_alone",
    },
    {
        "label": "payload scope: each packet is asked the other protocol's expression",
        "file": "beantester/core.py",
        "old": "            verdicts = payload[is_tcp]\n",
        "new": "            verdicts = payload[not is_tcp]\n",
        "test": "test_with_both_filled_in_each_packet_is_asked_its_own_protocol",
    },
    {
        "label": "payload scope: a compiled matcher is compiled again under the lock",
        "file": "beantester/core.py",
        "old": "    return (parse_matcher(udp, KIND_INT, \"fields.payload_udp\", bounds=PAYLOAD_BOUNDS),\n",
        "new": "    return (parse_matcher(udp or \"\", KIND_INT, \"fields.payload_udp\", bounds=PAYLOAD_BOUNDS),\n",
        "test": "test_an_apply_holds_the_core_lock_over_assignments_only",
    },
    {
        "label": "wire: a fragment is read like a whole datagram",
        "file": "beantester/wire.py",
        "old": "        if head < 20 or (raw[6] & 0x3F) or raw[7]:\n",
        "new": "        if head < 20:\n",
        "test": "test_a_fragment_has_no_size_of_its_own",
    },
    {
        "label": "wire: the first fragment (more-fragments alone) is read",
        "file": "beantester/wire.py",
        "old": "(raw[6] & 0x3F)",
        "new": "(raw[6] & 0x1F)",
        "test": "test_a_fragment_has_no_size_of_its_own",
    },
    {
        "label": "wire: UDP is measured by the packet, not by its length field",
        "file": "beantester/wire.py",
        "old": "    return length - 8 if 8 <= length <= size - head else -1\n",
        "new": "    return size - head - 8\n",
        "test": "test_a_length_that_does_not_fit_is_not_believed",
    },
    {
        "label": "wire: an empty datagram is unreadable",
        "file": "beantester/wire.py",
        "old": "if 8 <= length <= size - head",
        "new": "if 8 < length <= size - head",
        "test": "test_udp_reports_what_the_datagram_carries",
    },
    {
        "label": "wire: TCP options count as data",
        "file": "beantester/wire.py",
        "old": "        data = head + (raw[head + 12] >> 4) * 4\n",
        "new": "        data = head + 20\n",
        "test": "test_tcp_reports_what_the_segment_carries",
    },
    {
        "label": "wire: a TCP data offset past the packet is believed",
        "file": "beantester/wire.py",
        "old": "if head + 20 <= data <= end else -1",
        "new": "if head + 20 <= data else -1",
        "test": "test_a_length_that_does_not_fit_is_not_believed",
    },
    {
        "label": "wire: padding after the IP packet counts as TCP data",
        "file": "beantester/wire.py",
        "old": "        end = declared if 0 < declared < size else size\n",
        "new": "        end = size\n",
        "test": "test_padding_after_the_ip_packet_is_not_tcp_data",
    },
    {
        "label": "wire: an IP length of 0 ends the packet at its first byte",
        "file": "beantester/wire.py",
        "old": "        end = declared if 0 < declared < size else size\n",
        "new": "        end = declared if declared < size else size\n",
        "test": "test_an_ip_length_that_says_nothing_leaves_the_buffer_to_end_the_packet",
    },
    {
        "label": "payload: a huge integer goes through a float and overflows",
        "file": "beantester/settings.py",
        "old": "        if isinstance(value, int):\n            return str(value)       # never through float: 10**400 would overflow it\n",
        "new": "        value = float(value)\n",
        "test": "test_a_number_too_large_for_anything_is_a_config_error",
    },
    {
        "label": "wire: whatever is not TCP is read as UDP",
        "file": "beantester/wire.py",
        "old": "    if proto != 17 or size < head + 8:\n",
        "new": "    if size < head + 8:\n",
        "test": "test_what_cannot_be_read_says_so",
    },
    {
        "label": "payload: a bad expression switches the scope off",
        "file": "beantester/settings.py",
        "old": "        log(f\"{T('log.filter_skipped')}: {e}\")\n        return None\n",
        "new": "        log(f\"{T('log.filter_skipped')}: {e}\")\n        return (\"\", \"\")\n",
        "test": "test_a_bad_expression_leaves_the_scope_as_it_was",
    },
    {
        "label": "payload: a bare zero from a config file reads as an empty field",
        "file": "beantester/settings.py",
        "old": "        if isinstance(value, int):\n            return str(value)       # never through float: 10**400 would overflow it\n        return str(int(value)) if value.is_integer() else str(value)\n",
        "new": "        return str(value or \"\").strip()\n",
        "test": "test_a_bare_zero_from_a_config_file_is_a_size_not_an_empty_field",
    },
    {
        "label": "payload: an apply never hands the scope to the engine",
        "file": "beantester/settings.py",
        "old": "        if payload is not None:\n            engine.set_payload(*payload)\n",
        "new": "",
        "test": "test_through_the_engine_only_the_sizes_asked_for_are_lost",
    },
    {
        "label": "payload: the reproduction command leaves the sizes out",
        "file": "beantester/repro.py",
        "old": "                      (\"payload_udp\", \"--payload-udp\"), (\"payload_tcp\", \"--payload-tcp\"),\n",
        "new": "",
        "test": "test_the_two_flags_reach_the_settings_and_come_back_in_the_command",
    },
    {
        "label": "payload: the summary does not name the scope",
        "file": "beantester/summary.py",
        "old": "    parts += _payload_part(g, tr)\n",
        "new": "",
        "test": "test_the_summary_names_the_scope_once",
    },
    {
        "label": "payload: a scope that caught nothing is not named at the end of a run",
        "file": "beantester/cli.py",
        "old": "        names.append(\"payload size targeting: \" + \", \".join(sizes))\n",
        "new": "        pass\n",
        "test": "test_every_targeting_that_caught_nothing_is_called_out",
    },
    # -- a link outage that holds its packets (decide() step 5, _outage) -------- #
    {
        "label": "stall: with holding off the outage holds anyway",
        "file": "beantester/core.py",
        "old": "        if not self.flap_hold:\n            return None\n",
        "new": "",
        "test": "test_with_holding_off_an_outage_drops_exactly_what_it_always_did",
    },
    {
        "label": "stall: the setter drops the switch",
        "file": "beantester/core.py",
        "old": "            self.flap_hold = bool(hold)\n",
        "new": "            self.flap_hold = False\n",
        "test": "test_a_held_packet_leaves_when_the_outage_ends",
    },
    {
        "label": "stall: the end of the outage is computed from each packet's own clock",
        "file": "beantester/core.py",
        "old": "        end = self._session_start + cycle * period + down\n",
        "new": "        end = now + (down - phase)\n",
        "test": "test_the_end_of_an_outage_does_not_depend_on_which_packet_asks",
    },
    {
        "label": "stall: latency starts at capture, so the stall hides it",
        "file": "beantester/core.py",
        "old": "            release = at + delay\n",
        "new": "            release = max(at, now + delay)\n",
        "test": "test_latency_is_added_after_the_stall",
    },
    {
        "label": "stall: the speed limit is charged from the capture time",
        "file": "beantester/core.py",
        "old": "                release = self._shape(is_outbound, size, at, rate, release)\n",
        "new": "                release = self._shape(is_outbound, size, now, rate, release)\n",
        "test": "test_a_speed_limit_carries_the_burst_at_the_links_rate",
    },
    {
        "label": "stall: the schedule is read at the capture time",
        "file": "beantester/core.py",
        "old": "            down_bps, up_bps = (self._current_rates(at) if self.schedule\n",
        "new": "            down_bps, up_bps = (self._current_rates(now) if self.schedule\n",
        "test": "test_the_schedule_is_read_at_the_moment_the_packet_reaches_the_link",
    },
    {
        "label": "stall: the duplicate is charged from the capture time",
        "file": "beantester/core.py",
        "old": "self._charge(is_outbound, size, at, rate) is not None:",
        "new": "self._charge(is_outbound, size, now, rate) is not None:",
        "test": "test_a_duplicate_of_a_held_packet_is_charged_at_the_same_moment",
    },
    {
        "label": "stall: an outage holds without limit",
        "file": "beantester/core.py",
        "old": "        if self._flap_waiting >= FLAP_HOLD_MAX:\n            self.flap_refused += 1\n            return None\n",
        "new": "",
        "test": "test_one_outage_holds_only_so_many_packets",
    },
    {
        "label": "stall: the count is not started again for the next outage",
        "file": "beantester/core.py",
        "old": "            self._flap_cycle = cycle\n            self._flap_waiting = 0\n",
        "new": "            self._flap_cycle = cycle\n",
        "test": "test_one_outage_holds_only_so_many_packets",
    },
    {
        "label": "stall: a new session inherits the count of the last outage",
        "file": "beantester/core.py",
        "old": "            self.flap_held = self.flap_refused = 0\n            self._flap_cycle = None\n",
        "new": "            self.flap_held = self.flap_refused = 0\n",
        "test": "test_one_outage_holds_only_so_many_packets",
    },
    {
        "label": "stall: held packets are not counted",
        "file": "beantester/core.py",
        "old": "        self._flap_waiting += 1\n        self.flap_held += 1\n",
        "new": "        self._flap_waiting += 1\n",
        "test": "test_a_held_packet_leaves_when_the_outage_ends",
    },
    {
        "label": "stall: the limit takes more than half of the queue",
        "file": "beantester/core.py",
        "old": "FLAP_HOLD_MAX = 10000\n",
        "new": "FLAP_HOLD_MAX = 10001\n",
        "test": "test_the_limit_leaves_half_of_the_queue_to_everything_else",
    },
    {
        "label": "stall: the engine does not pass the switch on",
        "file": "beantester/engine.py",
        "old": "        self.core.set_flap(enabled, period_s, down_pct, hold=hold)\n",
        "new": "        self.core.set_flap(enabled, period_s, down_pct)\n",
        "test": "test_the_flag_reaches_the_core_and_comes_back_in_the_command",
    },
    {
        "label": "stall: an apply never switches holding on",
        "file": "beantester/settings.py",
        "old": "                        bool(g(\"flap_hold\")))\n",
        "new": "                        False)\n",
        "test": "test_the_flag_reaches_the_core_and_comes_back_in_the_command",
    },
    {
        "label": "stall: the held count never reaches the statistics",
        "file": "beantester/engine.py",
        "old": "        s[\"flap_held\"] = self.core.flap_held\n",
        "new": "",
        "test": "test_through_the_engine_a_stalled_burst_arrives_whole_and_in_order",
    },
    {
        "label": "stall: an outage that ran out of room says nothing at stop",
        "file": "beantester/engine.py",
        "old": "        if self.core.flap_refused:\n",
        "new": "        if False:\n",
        "test": "test_the_engine_says_at_stop_when_an_outage_ran_out_of_room",
    },
    {
        "label": "stall: the reproduction command leaves the switch out",
        "file": "beantester/repro.py",
        "old": "    for key, flag in ((\"flap_hold\", \"--flap-hold\"),\n                      (\"block_reject\"",
        "new": "    for key, flag in ((\"block_reject\"",
        "test": "test_the_flag_reaches_the_core_and_comes_back_in_the_command",
    },
    {
        "label": "stall: the summary reads the same whether the outage holds or drops",
        "file": "beantester/summary.py",
        "old": "tr(\"summary.flap_hold\" if g(\"flap_hold\") else \"summary.flap\",",
        "new": "tr(\"summary.flap\",",
        "test": "test_the_summary_says_whether_the_outage_holds",
    },
    {
        "label": "sockets: listening is judged by the state's name",
        "file": "beantester/nettools/sockets.py",
        "old": "          LISTENING: lambda s: not s.remote_ip,\n",
        "new": "          LISTENING: lambda s: s.state in (\"LISTEN\", \"\"),\n",
        "test": "test_listening_and_connected_are_told_by_the_far_end_not_by_the_state",
    },
    {
        "label": "sockets: the mark shows nothing that closed",
        "file": "beantester/nettools/sockets.py",
        "old": "        kept += mark.closed\n",
        "new": "",
        "test": "test_what_closed_since_the_mark_stays_until_the_next_mark",
    },
    {
        "label": "sockets: since the mark, the total leaves out what closed",
        "file": "beantester/nettools/sockets.py",
        "old": "        return kept, len(open_now) + len(mark.closed)\n",
        "new": "        return kept, len(snapshot.sockets)\n",
        "test": "test_what_closed_since_the_mark_stays_until_the_next_mark",
    },
    {
        "label": "sockets: the mark forgets the sockets of a table that did not answer",
        "file": "beantester/nettools/sockets.py",
        "old": "    marked = (Mark(wall, frozenset(last), asked=True) if mark\n",
        "new": "    marked = (Mark(wall, frozenset(current), asked=True) if mark\n",
        "test": "test_a_table_that_did_not_answer_at_the_mark_brings_nothing_new_when_it_does",
    },
    {
        "label": "sockets: the mark never learns what closed",
        "file": "beantester/nettools/sockets.py",
        "old": "              else _still_marked(carry.mark, fresh, current))\n",
        "new": "              else carry.mark)\n",
        "test": "test_what_closed_since_the_mark_stays_until_the_next_mark",
    },
    {
        "label": "sockets: a socket open again keeps its closed entry",
        "file": "beantester/nettools/sockets.py",
        "old": "    reopened = {socket.key for socket in mark.closed if socket.key in current}\n",
        "new": "    reopened = set()\n",
        "test": "test_a_socket_that_closed_since_the_mark_and_opens_again_is_one_row_opened_since",
    },
    {
        "label": "sockets: the mark keeps every closed socket",
        "file": "beantester/nettools/sockets.py",
        "old": "    over = max(0, len(kept) - MAX_CLOSED)\n",
        "new": "    over = 0\n",
        "test": "test_the_mark_keeps_the_newest_closed_and_counts_the_ones_let_go",
    },
    {
        "label": "sockets: the closed ones let go are not counted",
        "file": "beantester/nettools/sockets.py",
        "old": "closed=tuple(kept[over:]), dropped=mark.dropped + over)\n",
        "new": "closed=tuple(kept[over:]), dropped=mark.dropped)\n",
        "test": "test_the_mark_keeps_the_newest_closed_and_counts_the_ones_let_go",
    },
    {
        "label": "sockets: a read asked to mark does not",
        "file": "beantester/nettools/sockets.py",
        "old": "    shown, carry = _changes(live, carry, frozenset(failed), now, mark)\n",
        "new": "    shown, carry = _changes(live, carry, frozenset(failed), now)\n",
        "test": "test_the_mark_is_set_on_the_read_that_asks_for_it",
    },
    {
        "label": "sockets: every program's sockets are asked for a service",
        "file": "beantester/nettools/sockets.py",
        "old": "        if name.lower() in SERVICE_HOSTS:\n",
        "new": "        if name:\n",
        "test": "test_a_service_hosts_sockets_are_named_by_their_service_once_each",
    },
    {
        "label": "sockets: a service already known is asked again",
        "file": "beantester/nettools/sockets.py",
        "old": "            service = known.get(key)\n",
        "new": "            service = None\n",
        "test": "test_a_service_hosts_sockets_are_named_by_their_service_once_each",
    },
    {
        "label": "sockets: no limit on the services asked in one read",
        "file": "beantester/nettools/sockets.py",
        "old": "            if service is None and budget:\n",
        "new": "            if service is None:\n",
        "test": "test_at_most_so_many_services_are_asked_a_read_and_the_rest_next_time",
    },
    {
        "label": "sockets: an empty answer is asked again at every read",
        "file": "beantester/nettools/sockets.py",
        "old": "            if service is not None and services is not None:\n",
        "new": "            if service and services is not None:\n",
        "test": "test_a_service_hosts_sockets_are_named_by_their_service_once_each",
    },
    {
        "label": "sockets: the process column ignores the service",
        "file": "beantester/nettools/sockets.py",
        "old": "    \"proc\": lambda s, c: (s.proc.lower(), s.service.lower()) if s.proc else None,\n",
        "new": "    \"proc\": lambda s, c: s.proc.lower() or None,\n",
        "test": "test_the_process_column_keeps_a_service_hosts_sockets_together_by_service",
    },
    {
        "label": "sockets: plain text does not find a service",
        "file": "beantester/nettools/sockets.py",
        "old": "    return (f\"{s.proc} {s.service} {s.proto} {s.state}",
        "new": "    return (f\"{s.proc} {s.proto} {s.state}",
        "test": "test_a_service_hosts_sockets_are_named_by_their_service_once_each",
    },
    {
        "label": "sockets: the opened column sorts by something else",
        "file": "beantester/nettools/sockets.py",
        "old": "    \"opened\": lambda s, c: s.created if s.created is not None else s.seen_at,\n",
        "new": "    \"opened\": lambda s, c: s.at,\n",
        "test": "test_the_opened_column_sorts_by_the_bind_time_with_unknown_last",
    },
    {
        "label": "sockets panel: a new row has no word beside its colour",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "    if s.change == sockets.NEW:\n        return T(NEW_WORD)\n",
        "new": "",
        "test": "test_a_socket_that_appears_or_closes_is_marked_in_the_table",
    },
    {
        "label": "sockets panel: Linux shows no opened time for a socket seen arriving",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        return \"\" if seen is None else T(OPENED_SEEN, time=_day_or_time(seen, now))\n",
        "new": "        return \"\"\n",
        "test": "test_a_service_hosts_socket_shows_its_service_and_a_socket_says_when_it_opened",
    },
    {
        "label": "sockets panel: the status line says Done, not Read",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        if not self.live.get():\n            self.status.label.config(",
        "new": "        if not self.live.get():\n            self.status.show(read)\n"
               "            return\n            self.status.label.config(",
        "test": "test_the_table_reads_by_itself_only_while_it_is_looked_at",
    },
    {
        "label": "sockets panel: the first read's mark reads as a click",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "            key = \"tools.sockets.note_mark\" if mark.asked else \"tools.sockets.note_since_first\"\n",
        "new": "            key = \"tools.sockets.note_mark\"\n",
        "test": "test_mark_now_reads_marks_and_shows_what_opened_and_closed_since",
    },
    {
        "label": "sockets csv: closed_at is written for a socket still open",
        "file": "beantester/gui/csv_export.py",
        "old": "_stamp(s.at if s.change == CLOSED else None))]\n",
        "new": "_stamp(s.at))]\n",
        "test": "test_a_socket_row_says_when_it_was_first_seen_and_when_it_closed",
    },
    {
        "label": "portmap: a bind time of 0 reads as 1601",
        "file": "beantester/portmap.py",
        "old": "    return filetime / 1e7 - _FILETIME_EPOCH_S if filetime > 0 else None\n",
        "new": "    return filetime / 1e7 - _FILETIME_EPOCH_S if filetime >= 0 else None\n",
        "test": "test_the_socket_table_reads_the_bind_time_and_the_port_map_keeps_its_small_rows",
    },
    {
        "label": "portmap: a FILETIME read as microseconds",
        "file": "beantester/portmap.py",
        "old": "    return filetime / 1e7 - _FILETIME_EPOCH_S if filetime > 0 else None\n",
        "new": "    return filetime / 1e6 - _FILETIME_EPOCH_S if filetime > 0 else None\n",
        "test": "test_the_socket_table_reads_the_bind_time_and_the_port_map_keeps_its_small_rows",
    },
    {
        "label": "portmap: the socket table reads the small rows",
        "file": "beantester/portmap.py",
        "old": "                fetched = self._fetch(proto, family, module=True)\n",
        "new": "                fetched = self._fetch(proto, family)\n",
        "test": "test_the_socket_table_reads_the_bind_time_and_the_port_map_keeps_its_small_rows",
    },
    {
        "label": "portmap: a walk forgets the size the table needed",
        "file": "beantester/portmap.py",
        "old": "        need = None if count is None else header + count * ctypes.sizeof(row_type)\n",
        "new": "        need = None\n",
        "test": "test_the_walk_grows_its_buffer_and_remembers_the_size",
    },
    {
        "label": "portmap: a row read with its owner data carries none",
        "file": "beantester/portmap.py",
        "old": "        rows.extend(convert(row, owners) for row in table)\n",
        "new": "        rows.extend(convert(row) for row in table)\n",
        "test": "test_a_row_read_with_its_owner_data_names_the_service_behind_it",
    },
    {
        "label": "portmap: a long service name is never asked again",
        "file": "beantester/portmap.py",
        "old": "        for _ in range(2):              # names are short: the first buffer fits\n",
        "new": "        for _ in range(1):              # names are short: the first buffer fits\n",
        "test": "test_a_row_read_with_its_owner_data_names_the_service_behind_it",
    },
    {
        "label": "portmap: a failed owner lookup leaves no trace",
        "file": "beantester/portmap.py",
        "old": "        crashlog.note(exc, \"portmap.owner_module\")\n",
        "new": "        pass\n",
        "test": "test_owner_module_off_windows_and_on_a_failure_is_no_name",
    },
    {
        "label": "sockets panel: a closed row offers a reset",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "    return bool(s and s.change != sockets.CLOSED and s.pid != 0 and s.remote_ip\n",
        "new": "    return bool(s and s.pid != 0 and s.remote_ip\n",
        "test": "test_the_row_menu_resets_an_open_connection_and_the_table_reads_once_it_ended",
    },
    {
        "label": "sockets panel: TIME_WAIT offers a reset",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "    return bool(s and s.change != sockets.CLOSED and s.pid != 0 and s.remote_ip\n",
        "new": "    return bool(s and s.change != sockets.CLOSED and s.remote_ip\n",
        "test": "test_the_row_menu_resets_an_open_connection_and_the_table_reads_once_it_ended",
    },
    {
        "label": "sockets panel: the table reads while the reset still runs",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": ("        if pending and not any(w.is_alive() for w in pending)"
                " and not self.job.busy():\n"),
        "new": "        if pending and not self.job.busy():\n",
        "test": "test_the_row_menu_resets_an_open_connection_and_the_table_reads_once_it_ended",
    },
    {
        "label": "sockets panel: after two resets the table reads once the later one ended",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": ("        if pending and not any(w.is_alive() for w in pending)"
                " and not self.job.busy():\n"),
        "new": "        if pending and not pending[-1].is_alive() and not self.job.busy():\n",
        "test": "test_after_two_resets_the_table_reads_once_both_ended_a_rebuild_between_too",
    },
    {
        "label": "sockets panel: a rebuild of the window forgets the resets that run",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "    return _RESETS.setdefault(app, [])\n",
        "new": "    return []\n",
        "test": "test_after_two_resets_the_table_reads_once_both_ended_a_rebuild_between_too",
    },
    {
        # The press taken during the table's own read greys both buttons out, so a
        # Refresh after Mark now is not taken and cannot turn the mark into a read.
        # (The old guard, `MARK if MARK in (...) else READ`, could not differ from
        # `kind`: an equivalent mutant, which survived on CI.)
        "label": "sockets panel: a Refresh after Mark now loses the mark",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "            self._asked = kind\n            self._quiet = False\n",
        "new": "            self._asked = kind\n",
        "test": "test_mark_now_pressed_during_the_tables_own_read_is_a_mark_and_follows_it",
    },
    {
        "label": "sockets panel: Mark now leaves the Show box as it was",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        self._set_which(sockets.SINCE_MARK)\n        self._take(MARK)\n",
        "new": "        self._take(MARK)\n",
        "test": "test_mark_now_reads_marks_and_shows_what_opened_and_closed_since",
    },
    {
        "label": "sockets panel: nothing opened or closed reads as a search that found nothing",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        elif view.show == sockets.SINCE_MARK and not view.query:\n",
        "new": "        elif False:\n",
        "test": "test_mark_now_reads_marks_and_shows_what_opened_and_closed_since",
    },
    {
        "label": "sockets panel: the mark's note stays on every view",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        if mark is not None and self.which() == sockets.SINCE_MARK:\n",
        "new": "        if mark is not None:\n",
        "test": "test_mark_now_reads_marks_and_shows_what_opened_and_closed_since",
    },
    {
        "label": "sockets panel: Mark now stays live while the person's read is out",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "        for button in (self.refresh_btn, self.mark_btn):\n",
        "new": "        for button in (self.refresh_btn,):\n",
        "test": "test_mark_now_pressed_during_the_tables_own_read_is_a_mark_and_follows_it",
    },
    {
        "label": "sockets panel: a socket opened today gets a date",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "    if (when.tm_year, when.tm_yday) == (today.tm_year, today.tm_yday):\n",
        "new": "    if False:\n",
        "test": "test_a_service_hosts_socket_shows_its_service_and_a_socket_says_when_it_opened",
    },
    {
        "label": "sockets panel: a process with no service gets empty brackets",
        "file": "beantester/gui/toolbox/sockets.py",
        "old": "    if s.service and s.proc:\n",
        "new": "    if s.proc:\n",
        "test": "test_a_service_hosts_socket_shows_its_service_and_a_socket_says_when_it_opened",
    },
    {
        "label": "csv: the sockets file writes raw clock numbers",
        "file": "beantester/gui/csv_export.py",
        "old": "        _stamp(s.created), _stamp(s.seen_at), _stamp(s.at if s.change == CLOSED else None))]\n",
        "new": "        s.created, s.seen_at, s.at)]\n",
        "test": "test_save_csv_writes_the_rows_on_screen_as_they_are_and_reads_nothing",
    },
    {
        "label": "csv: the sockets file writes a formula as a formula",
        "file": "beantester/gui/csv_export.py",
        "old": "    return [formula_safe(v) for v in (\n        s.proc, s.service,",
        "new": "    return [v for v in (\n        s.proc, s.service,",
        "test": "test_save_csv_writes_the_rows_on_screen_as_they_are_and_reads_nothing",
    },
    {
        "label": "csv: a failed export leaves its half-written file beside the real one",
        "file": "beantester/paths.py",
        "old": ("            with crashlog.quiet(\"paths.write_atomically\"):\n"
                "                os.remove(made[0])\n"),
        "new": "            pass\n",
        "test": "test_a_csv_is_written_under_a_name_of_its_own_and_never_through_a_link",
    },
    {
        "label": "sudo files: every atomic write's file stays root's",
        "file": "beantester/paths.py",
        "old": "        hand_back(made[0])\n        os.replace(made[0], path)\n",
        "new": "        os.replace(made[0], path)\n",
        "test": "test_every_place_that_makes_a_file_hands_it_back",
    },
    {
        # The race found in the review round of #325 (2026-11-11): handed back, then
        # opened again BY NAME - the person behind sudo could swap in a link first.
        "label": "sudo files: the temp file is reopened by name after its hand-back",
        "file": "beantester/paths.py",
        "old": ("        with (open(directory, \"wb\", opener=make_temp) if binary\n"
                "              else open(directory, \"w\", encoding=\"utf-8\", newline=newline,\n"
                "                        opener=make_temp)) as f:\n"
                "            write(f)\n"
                "        hand_back(made[0])\n"),
        "new": ("        os.close(make_temp(None, None))\n"
                "        hand_back(made[0])\n"
                "        with open(made[0], \"wb\" if binary else \"w\", encoding=None if binary "
                "else \"utf-8\", newline=None if binary else newline) as f:\n"
                "            write(f)\n"),
        "test": "test_a_link_planted_after_the_hand_back_is_never_written_through",
    },
    {
        "label": "sockets: a socket open at the mark keeps its key when it closes",
        "file": "beantester/nettools/sockets.py",
        "old": "    gone = mark.keys.intersection(socket.key for socket in fresh)\n",
        "new": "    gone = frozenset()\n",
        "test": "test_the_mark_keeps_the_newest_closed_and_counts_the_ones_let_go",
    },
    {
        "label": "sockets: a service host's own name is shown as its service",
        "file": "beantester/nettools/sockets.py",
        "old": "    return \"\" if answer.lower() == process.lower() else answer\n",
        "new": "    return answer\n",
        "test": "test_a_service_hosts_sockets_are_named_by_their_service_once_each",
    },
    {
        # Rule 16 (b), the user's network: the test helpers stop a session ONLY by
        # closing its input, and a test runner that dies relies on the same close. A
        # watch that never fires leaves the network slowed until --duration.
        "label": "stdin stop: a closed standard input does not end the session",
        "file": "beantester/clicontrol.py",
        "old": "            crashlog.note(exc, \"cli.stdin\")\n        self.closed.set()\n",
        "new": "            crashlog.note(exc, \"cli.stdin\")\n",
        "test": "test_closing_stdin_ends_the_run_at_once_as_a_normal_end",
    },
    {
        # Rule 16 (b): a session with no aim slows every connection of the machine,
        # the CI runner's own included.
        "label": "test helper: a session without an aim is let through",
        "file": "python/beannetworktester/src/beannetworktester/_aim.py",
        "old": "    if server is None and process is None and not aims and not simulate:\n",
        "new": "    if False:\n",
        "test": "test_a_session_without_an_aim_is_refused",
    },
    {
        # Rule 16 (b): a number or a name reaches far beyond the test - PID 1 on Linux
        # is every process, "node" every process whose name contains it.
        "label": "test helper: process= takes a number or a name",
        "file": "python/beannetworktester/src/beannetworktester/_aim.py",
        "old": "    if pid is None:\n",
        "new": "    if False:\n",
        "test": "test_a_process_aim_is_this_test_or_what_it_started",
    },
    {
        # Rule 16 (b), the person's permission: a hand-edited "true" or 1 would let
        # an AI assistant in that the person never allowed in the window.
        "label": "mcp gate: any truthy value turns assistant access on",
        "file": "beantester/mcp/gate.py",
        "old": "    read = data.get(ui_key(READ)) is True\n",
        "new": "    read = bool(data.get(ui_key(READ)))\n",
        "test": "test_only_a_literal_true_turns_a_switch_on",
    },
    {
        # Rule 16 (b): with "read and plan" off, every request must be refused.
        "label": "mcp server: requests are served while read and plan is off",
        "file": "beantester/mcp/server.py",
        "old": "        if not levels.read:\n            self._refuse_off(levels)\n",
        "new": "        if False:\n            self._refuse_off(levels)\n",
        "test": "test_with_read_and_plan_off_every_request_is_refused_naming_the_switch",
    },
    {
        # Rule 16 (b): a tool that runs tests or sends probes needs the second switch.
        "label": "mcp server: a level two tool runs without its switch",
        "file": "beantester/mcp/server.py",
        "old": "        if problem is None and tool.level == gate.ACT and not levels.act:\n",
        "new": "        if False:\n",
        "test": "test_a_level_two_tool_with_its_switch_off_is_an_error_result",
    },
    {
        # Rule 16 (b), the person's data: what a tool returns goes to the assistant's AI
        # service, and a hardware address identifies the computer wherever it goes.
        "label": "mcp list_adapters: the MAC address leaves the computer",
        "file": "beantester/mcp/machine.py",
        "old": "        \"mtu\": row.mtu,\n",
        "new": "        \"mtu\": row.mtu, \"mac\": row.mac,\n",
        "test": "test_the_adapters_go_out_without_their_mac_and_dns_suffix",
    },
    {
        # Rule 16 (b), the person's system: where Windows will not say whether it logs
        # every bind, a large check would push the person's Security log entries out
        # unasked - the window asks first, an assistant is refused.
        "label": "port check: an unknown audit policy counts as not logging",
        "file": "beantester/nettools/portcheck.py",
        "old": "    if audited is False:\n        return None\n",
        "new": "    if not audited:\n        return None\n",
        "test": "test_a_large_port_check_is_refused_where_windows_may_log_every_bind",
    },
    {
        # Rule 16 (b), the person's network: a test an assistant starts without a
        # target changes every connection on the computer, the person's own included.
        "label": "mcp start_session: a real test starts without a target",
        "file": "beantester/mcp/act.py",
        "old": "    return (unaimed, None) if unaimed else _self_cut(states, allow)\n",
        "new": "    return _self_cut(states, allow)\n",
        "test": "test_a_real_test_without_a_target_is_refused_and_nothing_starts",
    },
    {
        # Rule 16 (b), the person's network: a target that catches the assistant's own
        # app cuts the assistant off from the person mid-test.
        "label": "mcp start_session: a target that catches the assistant app starts",
        "file": "beantester/mcp/act.py",
        "old": "        if answer[\"assistant\"][\"caught\"] and not allow:\n",
        "new": "        if False:\n",
        "test": "test_a_target_that_would_catch_the_assistant_is_refused",
    },
    {
        # Rule 16 (b), the person's consent: "run tests" off in the window is their
        # emergency stop, and it needs nothing from the assistant to work.
        "label": "mcp sessions: turning off run tests leaves a test running",
        "file": "beantester/mcp/sessions.py",
        "old": "            elif levels.act:\n",
        "new": "            elif True:\n",
        "test": "test_turning_off_run_tests_stops_every_session",
    },
    # -- AI assistants' network checks (K5) ----------------------------------------------
    {
        # Rule 16 (b), the person's data: what a tool returns goes to the assistant's AI
        # service, and this network's public address tells where the person is.
        "label": "mcp nat_check: this network's public address leaves the computer",
        "file": "beantester/mcp/network.py",
        "old": "nat.words(hide_public(row, hidden), \"en\")",
        "new": "nat.words(row, \"en\")",
        "test": "test_the_public_address_never_reaches_the_assistant",
    },
    {
        # Rule 16 (b), the person's network and consent: a check that sends packets to
        # another computer runs only while the person allows running tests.
        "label": "mcp network tools: a check that sends needs only the read switch",
        "file": "beantester/mcp/network.py",
        "old": "output_schema=None, level=gate.ACT, handler=handler, read_only=False,",
        "new": "output_schema=None, level=gate.READ, handler=handler, read_only=False,",
        "test": "test_an_assistant_sends_only_through_the_tools_that_send",
    },
    {
        # Rule 16 (b), the person's consent: "run tests" off stops a ping or a scan an
        # assistant left running, as it stops a test.
        "label": "mcp sessions: turning off run tests leaves a network check running",
        "file": "beantester/mcp/sessions.py",
        "old": "                self.jobs.stop_level(gate.ACT, reason)\n",
        "new": "                pass\n",
        "test": "test_turning_a_switch_off_stops_the_checks_it_allowed",
    },
    # -- the window channel for AI assistants (K4): who may reach the window ----------
    {
        # The "simpler" descriptor, and why it is not: localchannel/windows.py's docstring.
        "label": "window channel: this account gets generic read and write on the pipe",
        "file": "beantester/localchannel/windows.py",
        "old": "(A;;0x{USER_RIGHTS:08x};;;{sid})",
        "new": "(A;;GRGW;;;{sid})",
        "test": "test_windows_this_account_gets_the_single_rights_and_never_a_new_instance",
    },
    {
        "label": "window channel: the client takes a pipe served by another process",
        "file": "beantester/localchannel/windows.py",
        "old": "ctypes.byref(pid)) or pid.value != server_pid:\n",
        "new": "ctypes.byref(pid)):\n",
        "test": "test_windows_a_pipe_served_by_another_process_is_refused",
    },
    {
        # The MCP server checks the target too; the window must not trust it to.
        "label": "window channel: the window starts an assistant's test without a target",
        "file": "beantester/gui/assistant_link.py",
        "old": "    where = first_unaimed(every_state(s, scen))\n    if where:\n",
        "new": "    where = first_unaimed(every_state(s, scen))\n    if False:\n",
        "test": "test_a_start_is_refused_without_a_target_rights_or_the_switch",
    },
]

# The runner's own check: a patch that cannot compile must be reported as BROKEN, not
# as "caught". Without it, a tree that fails to build looks exactly like a mutation
# the suite detected, and every other line of the report becomes worthless.
CANARY = {
    "label": "CANARY: deliberately unparsable, must report BROKEN",
    "file": "beantester/utils.py",
    "old": "def clamp01(",
    "new": "def ((( clamp01(",
    "test": "test_no_old_name_references",
}

# A mutation was run and dated by a session, but nobody wrote the patch down, so no
# machine can repeat it. This is weaker than MUTATIONS and stronger than nothing -
# and it is the honest state of most "verified by mutation" lines in the notes.
PROVEN_BY_HAND = {
    # No re-runnable patch is possible here: in a healthy tree EVERY workflow
    # script is tracked, so disabling the check has nothing left to fail on - the
    # mutant survives for the same reason the guard is quiet, which is not a fault
    # in either. Proven the only way it can be: by committing the mistake. Moving
    # tools/check_public_text.py into internal_tools/ (2026-08-04) turned the test
    # red at once, and moving it back turned it green.
    "test_every_script_the_workflows_run_is_actually_in_the_repository":
        "2026-08-04, moved a workflow script into internal_tools/ and back",
    # test_shortcut_buttons_advertise_their_key moved to MUTATIONS on 2026-08-03,
    # when Ctrl+F gave it a patch worth writing down. This list is meant to shrink.
    "test_an_overridden_field_is_visibly_disabled": "2026-07-21, removing the disabled style maps",
    "test_no_stale_pending_markers": "2026-07-25, both directions",
    # test_every_remote_endpoint_gate_fires_in_both_directions moved to MUTATIONS on
    # 2026-10-02: its hand-proven patch (the inbound branch) became an entry when the
    # packet reads moved to BeanCore.packet_meta.
    "test_a_worker_thread_exception_is_recorded": "2026-08-01, the excepthook body",
    "test_pid_for_takes_no_lock_because_the_capture_thread_calls_it": "2026-07-29, taking the lock",
    # Not in MUTATIONS because the patch would be the two enormous `log.driver_*`
    # lines pasted twice over, which is a registry entry nobody will ever read. The
    # swap was done for real, both ways, on both files.
    "test_the_language_files_stay_sorted":
        "2026-08-17, swapped two adjacent keys back out of order in both lang "
        "files (byte-level, so LF survived), saw it go red, restored it, saw green",
    # 🔴 These three cannot become MUTATIONS entries, and the reason is a property
    # of what they guard rather than laziness. Every patch to `_nesting_depth`
    # moves the measurement of the whole package, so it reddens the two ratchet
    # tests pinned to that measurement as well as the metric test being aimed at -
    # measured on 2026-08-21: making an `elif` count as a level again turned three
    # tests red at once, and rule 3 of this registry is that an entry names ONE.
    # An entry that fells a crowd proves nothing about any single guard in it.
    #
    # All three were red for real during the session that wrote them, which is
    # better evidence than usual for this list: the metric was WRONG when the tests
    # went in - it walked an `if` body without adding the level that body sits at -
    # and `test_the_depth_metric_still_counts_real_nesting` is what found it, before
    # any constant had been filled in.
    "test_an_elif_chain_is_one_level_not_one_per_branch":
        "2026-08-21, made elif count per branch again, saw red, restored, saw green",
    "test_an_except_handler_is_not_a_level_of_its_own":
        "2026-08-21, same patch run: the handler counted as its own level",
    "test_the_depth_metric_still_counts_real_nesting":
        "2026-08-21, it failed on the first draft of the metric (four nested blocks "
        "measured three) and passed once the missing level was added",
    # Bash on Linux is the shell under test, and the mutation job runs on Windows,
    # where the test skips: an entry would come back SURVIVED with nothing behind it.
    # The platform choice itself is in MUTATIONS, through a test that runs anywhere.
    "test_the_command_survives_bash_with_history_expansion_on":
        "2026-10-28, WSL Ubuntu: red on the double-quoted command (`!`, `$( )`, a "
        "backtick, `$NAME`, two backslashes), green on the single-quoted one",
    # File owners and symlinks: POSIX-only, skipped on the Windows mutation job.
    "test_an_x_authority_file_is_a_regular_file_of_the_person":
        "2026-10-28, WSL Ubuntu, four breaks of linuxenv._System each caught (any owner, "
        "a link followed, a folder, the cwd link unread), green again restored",
}

# No mutation at all. Naming them is the point: an unproven guard and a guard nobody
# looked at must not read the same. This list is allowed to grow only when a guard
# is added without its proof - and every entry is a debt.
# 🔴 These three lists are keyed by TEST NAME, so a property with no test of its
# own has no slot here and must not be given one by borrowing a neighbour's name -
# that is what "filed under exactly one state" catches. One such property exists as
# of 2026-09-03: `i18n.load_languages` publishes `_language_names` before
# `_translations` because the second is what every "loaded yet?" check reads, and
# the window is two adjacent stores, so a guard would need a reader racing a loader
# in a loop - slow, flaky, and green most of the time for the wrong reason. It is
# recorded where it can be read next to the code, in a comment at the assignment.
NOT_PROVEN = {
    "test_a_resize_after_the_label_is_gone_is_not_a_crash": "never mutated",
    "test_the_ui_rebuild_does_not_pile_up_configure_handlers_on_the_root": "never mutated",
    "test_an_injected_rst_is_always_recomputed": "never mutated",
    "test_evicting_the_connection_log_can_never_empty_it": "never mutated",
}


def _known_test_names():
    names = set()
    for path in glob.glob(os.path.join(ROOT, "tests", "test_*.py")):
        tree = ast.parse(open(path, encoding="utf-8").read(), filename=path)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("test_"):
                    names.add(node.name)
    return names


def test_every_mutation_still_points_at_code_that_exists():
    """The registry rots the moment the code it patches moves.

    A stale pattern makes the runner print SKIP - but only for whoever runs it, and
    the entry keeps LOOKING like a proof in the meantime. Checking the occurrence
    count here means the suite says it the day the code changes, which is the whole
    difference between a registry and a list of good intentions.
    """
    for entry in MUTATIONS + [CANARY]:
        path = os.path.join(ROOT, entry["file"])
        check(f"{entry['label']}: {entry['file']} exists", os.path.exists(path))
        # Read the way the RUNNER reads - bytes, then normalise - not in text mode.
        # Text mode applies universal newlines, so a pattern written with `\n` matches
        # a CRLF file here and does NOT match in a runner that works on raw bytes.
        # That happened: entries aiming at `sortable_tree.py` (600 CRLF) reported SKIP
        # while this test called them healthy. Two checks of the same fact must not
        # read it two different ways.
        with open(path, "rb") as handle:
            text = handle.read().decode("utf-8").replace("\r\n", "\n")
        found = text.count(entry["old"])
        check(f"{entry['label']}: its search pattern occurs exactly once "
              f"(a stale pattern proves nothing and reports SKIP)",
              found == 1, f"(found {found} times)")


def _mutated_source_error(entry, texts):
    """Why ``entry``'s mutated file would not compile, or "" when it would. Read the
    way the runner reads it; a file that is not Python, or a stale pattern (the test
    above reports it), is not this check's to judge."""
    path = os.path.join(ROOT, entry["file"])
    if not path.endswith(".py") or not os.path.exists(path):
        return ""
    if path not in texts:
        with open(path, "rb") as handle:
            texts[path] = handle.read().decode("utf-8").replace("\r\n", "\n")
    if texts[path].count(entry["old"]) != 1:
        return ""
    try:
        compile(texts[path].replace(entry["old"], entry["new"], 1), path, "exec",
                dont_inherit=True)
    except SyntaxError as exc:
        return f"(line {exc.lineno}: {exc.msg})"
    return ""


def test_every_mutation_still_compiles():
    """A mutation that does not compile proves nothing: every test goes red on it,
    whatever it guards, and the runner can only call it BROKEN - on CI, minutes
    later. One did (2026-10-27): an `if False:` four spaces deeper than the line it
    replaced, which a --changed run then passed as "BROKEN: 1". The suite says it
    before the push; the canary, which must not compile, proves the check can fail."""
    texts = {}
    for entry in MUTATIONS:
        error = _mutated_source_error(entry, texts)
        check(f"{entry['label']}: the mutated {entry['file']} still compiles", not error,
              error)
    check("the canary does not compile, so this check can fail",
          _mutated_source_error(CANARY, texts) != "")


def test_every_named_test_exists_and_has_exactly_one_state():
    """A guard is proven, hand-proven or unproven - never two of those, never none.

    The state being VISIBLE is the point. Two rows of another project's regression
    table said "verified by mutation" with no entry behind them, and the only reason
    anyone found out was a test exactly like this one.
    """
    known = _known_test_names()
    states = {}
    for entry in MUTATIONS:
        states.setdefault(entry["test"], set()).add("MUTATIONS")
    for name in PROVEN_BY_HAND:
        states.setdefault(name, set()).add("PROVEN_BY_HAND")
    for name in NOT_PROVEN:
        states.setdefault(name, set()).add("NOT_PROVEN")

    for name, where in sorted(states.items()):
        check(f"{name} is a real test (a registry naming a ghost is worse than "
              f"an empty registry)", name in known, f"(listed in {sorted(where)})")
        check(f"{name} is filed under exactly one state", len(where) == 1,
              f"(in {sorted(where)})")


def test_the_canary_is_not_quietly_disarmed():
    """The canary must name a real test and a real file, or the runner cannot fail.

    A runner whose canary silently stops firing reports "everything caught" for a
    run that proved nothing - which is worse than not running it, because it is
    quotable.
    """
    check("the canary names a test that exists",
          CANARY["test"] in _known_test_names(), f"({CANARY['test']})")
    check("the canary would really break the parse", "(((" in CANARY["new"])
