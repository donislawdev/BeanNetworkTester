"""What the Live page saves as CSV: the counters, the speed over time, the events. Each to a file a person chooses.

The names of the columns and of the counters are English and never change with the language: a file is read by a
spreadsheet or a script, on another computer too.
"""
import os
import time

from ... import crashlog
from ...gui import csv_export
from ...i18n import T, translate
from ...paths import user_data_dir
from ...utils import formula_safe

STAMP = "%Y-%m-%d %H:%M:%S"


def _counters(program):
    engine = program.session.engine
    info = engine.session_info()
    yield from ((name, csv_export.session_value(key, info)) for key, name in csv_export.CSV_SESSION_COLUMNS.items())
    yield from ((csv_export.CSV_COLUMNS.get(key, key), value) for key, value in program.samples.stats.items())


def _speed(program):
    began = time.time() - time.monotonic()          # the readings are taken by a clock that is never set back
    for at, down, up in list(program.samples.history):
        yield time.strftime(STAMP, time.localtime(began + at)), f"{down:.1f}", f"{up:.1f}"


def _events(program):
    for elapsed, stamp, kind, words in program.session.engine.events.snapshot():
        yield f"{elapsed:.1f}", stamp, kind, translate(words, "en")


# id: (the name of the file, its columns, the rows)
KINDS = {
    "counters": ("bean_network_tester_counters.csv", ("counter", "value"), _counters),
    "speed": ("bean_network_tester_speed.csv", ("time", "download_kb_s", "upload_kb_s"), _speed),
    "events": ("bean_network_tester_events.csv", ("elapsed_s", "time", "type", "description"), _events),
}


def there_is(program, kind):
    """Is there anything of this kind to save yet?"""
    if kind == "speed":
        return bool(program.samples.history)
    if kind == "events":
        return bool(program.session.engine.events.snapshot())
    return bool(program.samples.stats)


def save(program, kind):
    """Asks where and writes. True = it is there."""
    name, columns, rows = KINDS[kind]
    path = csv_export.ask_path(program.app, os.path.join(user_data_dir(), name))
    if not path:
        return False
    try:
        csv_export.replace_csv(path, columns, ([formula_safe(cell) for cell in line] for line in rows(program)))
    except Exception as error:
        crashlog.note(error, "window.export")
        program.log.say(f"{T('log.csv_error')}: {error}")
        program.desk.fault(T("log.csv_error"), str(error))
        return False
    program.log.say(T("win.export.saved_to", path=path))
    program.desk.tell(T("win.export.saved"))
    return True
