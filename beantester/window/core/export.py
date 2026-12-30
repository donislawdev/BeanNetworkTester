"""What the Live page saves as CSV: the counters, the speed over time, the events. Each to a file a person chooses.

The names of the columns and of the counters are English and never change with the language: a file is read by a
spreadsheet or a script, on another computer too.
"""
import os
import time

from ...gui import csv_export
from ...i18n import T, translate
from ...paths import user_data_dir
from ...utils import formula_safe

STAMP = "%Y-%m-%d %H:%M:%S"
HOUR_S = 3600
# what ``session_info`` calls a detail: its name in the file
SESSION = {"start": "session_start", "stop": "session_stop", "elapsed": "session_elapsed_s", "seed": "seed",
           "filter": "capture_filter", **csv_export.CSV_SESSION_COLUMNS, "connections_affected": "connections_affected"}


def _counters(program):
    info = program.session.engine.session_info()
    for key, name in SESSION.items():
        value = csv_export.session_value(key, info)
        yield name, "" if value is None else value          # a session that runs has no end yet
    yield from ((csv_export.CSV_COLUMNS.get(key, key), value) for key, value in program.samples.stats.items())


def _speed(program):
    began = time.time() - time.monotonic()          # the readings are taken by a clock that is never set back
    # a copy: this runs beside the window, which goes on adding to it
    readings = list(program.samples.history)
    for at, down, up in readings:
        if readings[-1][0] - at <= HOUR_S:      # a window that is out of sight reads half as often: two hours of them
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
    """Asks where, and has it written aside. Returns the worker, or None when the person changed their mind."""
    name, columns, rows = KINDS[kind]
    path = csv_export.ask_path(program.app, os.path.join(user_data_dir(), name))
    if not path:
        return None
    # taken here: the session goes on, and what it adds must not get into the middle of the list
    lines = [[formula_safe(cell) for cell in line] for line in rows(program)]
    return csv_export.write_aside(program.app, path, columns, lines, T("win.export.saved_to", path=path))
