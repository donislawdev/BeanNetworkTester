"""Everything a person saves to a file or opens from one, and what is said about it.

Every file may be damaged, huge or not ours: reading one either works or ends in a sentence above the
page. It never changes the form half-way.
"""
import os

from ... import crashlog
from ...gui import csv_export, session_repro
from ...gui.advice import config_failure_message
from ...i18n import T
from ...paths import user_data_dir
from ...settings import DEFAULT_SETTINGS, load_config_file, save_config_file

JSON = ".json"
STATS_FILE = os.path.basename(csv_export.CSV_FILE)


def _failed(program, words):
    program.log.say(f"{T('log.error')}: {' '.join(words.split())}")
    program.desk.fault(T("log.error"), words)


def open_own_folder(program):
    """The folder with the person's networks, settings and logs. On Windows it lies where the system hides folders."""
    path = str(user_data_dir())
    if not program.desk.open_folder(path):
        _failed(program, T("win.about.folder_failed", path=path))


def open_settings(program):
    path = program.desk.open_path(T("dialogs.load_config"))
    if path:
        try:
            program.form.replace({**DEFAULT_SETTINGS, **load_config_file(path)})
        except (OSError, ValueError) as error:
            _failed(program, config_failure_message(error))
            return
        program.log.say(f"{T('log.config_loaded_from')} {os.path.basename(path)}")
        program.say_not_applied()


def save_settings(program):
    try:
        settings = program.form.settings()
    except ValueError as error:                 # before the question where: there is nothing to save yet
        _failed(program, f"{T('dialogs.not_saved')}: {error}")
        return
    path = program.desk.save_path(T("dialogs.save_config"), "", "", JSON)
    if path:
        try:
            save_config_file(path, settings)
        except (OSError, ValueError) as error:
            _failed(program, f"{T('dialogs.not_saved')}: {error}")
            return
        program.log.say(f"{T('log.config_saved_to')} {os.path.basename(path)}")


def save_report(program):
    """The report of the session: what it was told to do, what it did, the command that repeats it."""
    if program.session.engine.effective_seed() is None:
        program.log.say(T("log.start_first"))
        return
    path = program.desk.save_path(T("dialogs.save_repro"), "", "", JSON)
    problem = session_repro.write_report(program.app, path) if path else ""
    if problem:
        _failed(program, problem)


def copy_command(program):
    session_repro.copy_command(program.app)


def add_counters(program):
    """One more line in the one file that grows, for a sheet that compares moments."""
    if csv_export.export_stats(program.app):
        program.desk.tell(T("win.export.added"))


def save_connections(program):
    csv_export.export_connections(program.app)


def open_scenario(program):
    path = program.desk.open_path(T("dialogs.load_scenario"), program.scenario.folder())
    if path:
        use_scenario(program, path)


def use_scenario(program, path):
    try:
        session_repro.adopt_scenario(program.app, path)
    except Exception as error:
        crashlog.note(error, "window.files")
        _failed(program, f"{T('dialogs.scenario_not_loaded')}: {error}")


def drop_scenario(program):
    """Not while a session runs: it plays on, and the page would name none."""
    if program.session.state != "stopped":
        program.log.say(f"{T('win.card.scenario')}: {T('fields.locked_running')}")
        return
    program.scenario.use(None, "")
    program.log.say(T("log.scenario_cleared"))
