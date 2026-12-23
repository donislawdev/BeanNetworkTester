"""CLI output: human logs on stderr, machine-readable data on stdout.

Two channels, deliberately separated so a pipeline can do

    BeanNetworkTester.exe --simulate --format json --duration 30 > run.ndjson

and still see the log on the console (and in the job output):

  * LOG   -> stderr, prefixed ``[bean]`` (convention 1), filtered by level,
  * DATA  -> stdout, either the classic text line or one JSON object per line
             (NDJSON: periodic ``sample`` records plus a final ``summary``).

Levels: ``--quiet`` = errors only (and no periodic samples), the default is
``info`` (what the old CLI printed), ``-v`` adds ``debug`` (what the tool is
actually doing: effective settings, compiled matchers, resolved process ports,
scenario steps, driver open/close).

WHILE A SESSION RUNS the lines are written by a thread of their own (``in_background``).
A console paused by a text selection, or a pipe nobody reads, blocks whoever writes to it,
and the engine speaks from the threads that carry the packets and from START, which holds
the lock every stop needs: MEASURED 2026-12-23, a run of ``--duration 0.05`` with a paused
console was still impairing the network 1.5 s later. One thread for both channels and the
log file, so the order on the screen stays the order in which things were said.
"""
import collections
import contextlib
import json
import sys
import threading
import time
from . import crashlog
from .paths import hand_back

LOG_PREFIX = "[bean]"

ERROR, WARN, INFO, DEBUG = 0, 1, 2, 3
LEVEL_NAMES = {"error": ERROR, "warn": WARN, "info": INFO, "debug": DEBUG}
LEVEL_LABELS = {ERROR: "error", WARN: "warn", INFO: "info", DEBUG: "debug"}

TEXT, JSON = "text", "json"

# Lines waiting for a console that does not take them. A log line beyond it is dropped and
# counted; a data record waits for room instead, because a record is what the run is FOR.
ROOM = 5000


def _write(stream, text):
    """Write a line to a stream that may not exist (windowed exe) or be closed."""
    if stream is None:
        return
    try:
        stream.write(text + "\n")
        stream.flush()
    except UnicodeEncodeError:
        # A character the stream's code page has no place for: stdout redirected
        # to a file on Windows is the ANSI code page with errors="strict". This
        # WAS the ValueError below, so the whole line - a data record included -
        # vanished and the run still ended 0 (external review P1-6). The line goes
        # out again with that character as a backslash escape, and nothing else
        # about it changes.
        _write_escaped(stream, text)
    except (OSError, ValueError, AttributeError) as _exc:
        crashlog.note(_exc, "clilog")


def _write_escaped(stream, text):
    encoding = getattr(stream, "encoding", None) or "ascii"
    try:
        stream.write(text.encode(encoding, "backslashreplace").decode(encoding) + "\n")
        stream.flush()
    except (OSError, ValueError, AttributeError, LookupError) as _exc:
        crashlog.note(_exc, "clilog")


class _Background:
    """Delivers a run's lines on a thread of its own, in the order they were said."""

    def __init__(self, deliver, lost_line):
        self._deliver = deliver
        self._lost_line = lost_line     # (count) -> what to deliver in their place, or None
        self._cv = threading.Condition()
        self._waiting = collections.deque()
        self._lost = 0
        self._open = True
        self._writing = False           # a line is out of the queue and not yet written
        self._thread = threading.Thread(target=self._run, name="bean-clilog", daemon=True)
        self._thread.start()

    def put(self, job, must=False):
        """Take ``job`` over; False once finished, and then the caller delivers it.

        ``must``: wait for room rather than drop it."""
        with self._cv:
            while must and self._open and len(self._waiting) >= ROOM:
                self._cv.wait()
            if not self._open:
                return False
            if len(self._waiting) >= ROOM:
                self._lost += 1
                return True
            self._say_lost()
            self._waiting.append(job)
            self._cv.notify_all()
            return True

    def _say_lost(self):
        """Where lines are missing, say so in their place. Under the lock."""
        lost, self._lost = self._lost, 0
        job = self._lost_line(lost) if lost else None
        if job is not None:
            self._waiting.append(job)
            self._cv.notify_all()

    def _run(self):
        while True:
            with self._cv:
                while self._open and not self._waiting:
                    self._cv.wait()
                if not self._waiting:
                    return
                job = self._waiting.popleft()
                self._writing = True
                self._cv.notify_all()
            try:
                with crashlog.quiet("clilog"):      # one bad line must not end the others
                    self._deliver(*job)
            finally:
                with self._cv:
                    self._writing = False
                    self._cv.notify_all()

    def finish(self):
        """Every line taken so far is out when this returns, however long that takes: the
        network is free by now, and the end of a run's output is the part that matters.

        Lines are taken until the last one is written: one refused before that is written
        by its caller at once, ahead of older ones."""
        with self._cv:
            self._say_lost()
            while (self._waiting or self._writing) and self._thread.is_alive():
                self._cv.wait(1.0)      # looked at again: a writer that died wakes nobody
                self._say_lost()
            self._open = False
            self._cv.notify_all()
        self._thread.join()


class CliLog:
    """Log/data sink for one CLI run."""

    def __init__(self, level=INFO, fmt=TEXT, log_file=None, samples=True,
                 out=None, err=None):
        self.level = level
        self.fmt = fmt
        self.samples = samples
        self._out = sys.stdout if out is None else out
        self._err = sys.stderr if err is None else err
        self._file = None
        self._background = None         # in_background()
        self.log_path = log_file
        if log_file:
            try:
                self._file = open(log_file, "a", encoding="utf-8")
                hand_back(log_file)                    # a run under sudo: still theirs
            except OSError as e:                       # never kill a run over a log file
                _write(self._err, f"{LOG_PREFIX} cannot open log file "
                                  f"{log_file!r}: {e}")

    # -- who writes ----------------------------------------------------------- #
    @contextlib.contextmanager
    def in_background(self):
        """While this lasts nobody waits for the console, the pipe or the log file."""
        self._background = _Background(self._deliver, lambda n: self._log_job(
            WARN, f"{n} log line(s) are missing here: the output was not being read"))
        try:
            yield
        finally:
            self._finish_background()

    def _finish_background(self):
        background = self._background
        if background is not None:
            # Taken off only once it is empty: a line said after that is refused by it and
            # written directly, and a Ctrl+C in this wait leaves it for close().
            background.finish()
            self._background = None

    def _send(self, job, must=False):
        background = self._background
        if job is not None and (background is None or not background.put(job, must)):
            self._deliver(*job)

    def _deliver(self, stream, line, file_line):
        if line is not None:
            _write(stream, line)
        self._to_file(file_line)

    # -- log channel (stderr) ------------------------------------------------ #
    def _log_job(self, level, msg):
        """``(stream, line, file line)`` for ``_deliver``, or None when nobody would see it."""
        shown = f"{LOG_PREFIX} {msg}" if level <= self.level else None
        if self._file is None:
            return None if shown is None else (self._err, shown, None)
        return (self._err, shown, f"{time.strftime('%Y-%m-%d %H:%M:%S')} "
                                  f"{LEVEL_LABELS.get(level, '?'):<5} {msg}")

    def log(self, level, msg):
        self._send(self._log_job(level, msg))

    def error(self, msg):
        self.log(ERROR, msg)

    def warn(self, msg):
        self.log(WARN, msg)

    def info(self, msg):
        self.log(INFO, msg)

    def debug(self, msg):
        self.log(DEBUG, msg)

    # -- data channel (stdout) ----------------------------------------------- #
    def data(self, record, text):
        """Emit one data record: JSON object (``--format json``) or text line.

        ``ensure_ascii``: a record is ASCII on the wire whatever it carries, so no
        code page can refuse it, and ``json.loads`` gives back the same text. The
        escape fallback in ``_write`` is not enough here: a character outside the
        BMP comes out as ``\\U0001f600``, which is not JSON (external review P1-6).
        """
        self._send((self._out, json.dumps(record, ensure_ascii=True)
                    if self.fmt == JSON else text, text), must=True)

    def sample(self, record, text):
        """A periodic data record; suppressed by ``--quiet``."""
        if self.samples:
            self.data(record, text)

    def _to_file(self, text):
        if text and self._file is not None:
            try:
                self._file.write(text + "\n")
                self._file.flush()
            except (OSError, ValueError) as _exc:
                crashlog.note(_exc, "clilog")

    def close(self):
        self._finish_background()
        if self._file is not None:
            try:
                self._file.close()
            except OSError as _exc:
                crashlog.note(_exc, "clilog")
            self._file = None


def level_from_args(quiet=False, verbose=0, log_level=None):
    """Resolve the log level from ``-q`` / ``-v`` / ``--log-level``.

    ``--log-level`` is explicit and wins; otherwise ``-q`` beats ``-v`` (a
    pipeline that asks for silence gets silence).
    """
    if log_level:
        return LEVEL_NAMES[str(log_level).lower()]
    if quiet:
        return ERROR
    if verbose:
        return DEBUG
    return INFO
