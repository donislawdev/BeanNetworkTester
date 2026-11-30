# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""A session: the program started on an aim, waited for, and stopped with its summary.

The program writes one JSON object per line (``--format json``). The session waits
for its ``start`` object before it hands control back, so the traffic a test sends
next is already slowed, and stops it by closing its standard input
(``--stop-on-stdin-close``): a normal end, with a summary. If the test process dies,
its end of that pipe closes with it and the program stops at once, and ``duration``
stops it in any case.
"""

from __future__ import annotations

import atexit
import collections
import contextlib
import json
import signal
import subprocess
import sys
import threading
import warnings

from ._aim import session_flags
from ._lock import MachineLock
from ._program import BadNetworkError, program_command, rights_prefix, shipped_scenarios

DEFAULT_DURATION = 300.0
MAX_DURATION = 86400.0
END_GRACE_S = 5.0
_EXIT_MEANING = {
    2: "the program refused the command line",
    3: "the program refused the settings",
    4: "the program could not read the scenario",
    5: "the program could not write a file it was asked to write",
    7: "the program has no right to capture",
}
# Every started session that has not been stopped, for the exit handler below. A session
# nobody keeps in a variable still runs: its reader threads hold it (measured: a
# collection with only a weak reference left did not end it).
_LIVE: "set[BadNetwork]" = set()


def _end(proc: subprocess.Popen) -> None:
    """End the program when closing its input did not: asked to first, then forced.

    Asked first because a forced end on Linux leaves the aim's packets with nowhere to go
    for about 3 s (2.8 s measured 2026-10-20), while an asked one lets them through at
    once and writes the summary. Under sudo the request reaches the program through sudo.
    On Windows both are TerminateProcess, and the traffic comes back at once.
    """
    proc.terminate()
    try:
        proc.wait(timeout=END_GRACE_S)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def _how_it_ended(code) -> str:
    """``exit code N``, or the signal that ended the program.

    A program a signal ended has no exit code: ``Popen`` gives the signal as a negative
    number then (never on Windows, whose codes are not negative), and "-9" would read
    as a code of the program's own.
    """
    if isinstance(code, int) and code < 0:
        try:
            name = signal.Signals(-code).name
        except ValueError:
            name = str(-code)
        return f"stopped by signal {name}"
    return f"exit code {code}"


def _close(stream) -> None:
    if stream is None:
        return
    try:
        stream.close()
    except OSError:
        pass                        # the program ended first and took its end along


class BadNetworkWarning(UserWarning):
    """A session ran, but not the way a test would want: it slowed nothing, say."""


class BadNetwork:
    """One session. ``bad_network(...)`` makes one and starts it."""

    def __init__(self, *, server=None, process=None, duration: float = DEFAULT_DURATION,
                 simulate: bool = False, wait: float = 600.0, start_timeout: float = 60.0,
                 **settings):
        try:
            seconds = float(duration)
        except (TypeError, ValueError):
            seconds = -1.0
        if not 0 < seconds <= MAX_DURATION:
            raise BadNetworkError(
                f"duration={duration!r}: give the most seconds the session may run, above 0 "
                f"and at most {MAX_DURATION:g}. It is the safety net if nothing else stops it.")
        self.server, self.process, self.simulate = server, process, bool(simulate)
        self.duration, self.wait, self.start_timeout = seconds, wait, start_timeout
        self.settings = dict(settings)
        self.command: list[str] = []
        self.start_record: dict | None = None
        self.summary: dict | None = None
        self.stderr: collections.deque[str] = collections.deque(maxlen=60)
        self._proc: subprocess.Popen | None = None
        self._lock = MachineLock()
        self._started = threading.Event()
        self._stopped = False
        self._readers: list[threading.Thread] = []

    # -- life ------------------------------------------------------------------ #

    def start(self) -> "BadNetwork":
        if self._proc is not None:
            raise BadNetworkError("this session has already been started; make a new one")
        if _LIVE:
            # It would wait for the lock this process holds itself, until `wait` ran out.
            raise BadNetworkError(
                "A session started in this process has not been stopped yet, and two at once "
                "would add up. Stop it first (session.stop(), or the end of its with block), "
                "or change the conditions over time with one session and scenario=.")
        program = program_command()
        tail = ["--format", "json", "--stop-on-stdin-close", "--duration", f"{self.duration:g}"]
        if self.simulate:
            tail.append("--simulate")

        def command() -> list[str]:
            flags = session_flags(server=self.server, process=self.process,
                                  simulate=self.simulate, settings=self.settings,
                                  shipped_scenarios=shipped_scenarios(program))
            return rights_prefix(simulate=self.simulate) + program + flags + tail

        self.command = command()               # a wrong option fails before any wait
        self._lock.acquire(self.wait)
        try:
            # Again once the lock is ours: the wait may have lasted minutes, in which a
            # process aim may have ended and its number gone to another process, or a
            # server's address may have changed.
            self.command = command()
            self._launch()
            self._wait_for_start()
        except BaseException:
            self._abandon()
            raise
        _LIVE.add(self)
        return self

    def stop(self, timeout: float = 30.0) -> dict | None:
        """End the session and return its summary (the program's ``summary`` object)."""
        proc = self._proc
        if proc is None or self._stopped:
            return self.summary
        self._stopped = True
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except OSError:
            pass                       # the program already ended: its pipe went with it
        try:
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                _end(proc)
            except BaseException:
                # Interrupted in the wait (Ctrl+C, a test timeout): the program must not
                # outlive the stop, and the interruption goes on to the caller.
                if proc.poll() is None:
                    _end(proc)
                raise
        finally:
            self._finish()
        if self.summary is None:
            raise BadNetworkError(self._ended_without_summary(proc.returncode))
        self._warn_about(self.summary)
        return self.summary

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def __enter__(self) -> "BadNetwork":
        return self if self._proc is not None else self.start()

    def __exit__(self, *exc) -> None:
        self.stop()

    # -- inside ---------------------------------------------------------------- #

    def _launch(self) -> None:
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
        try:
            # Bytes, decoded by the readers: the program writes ASCII JSON, and its log
            # may hold a path in any encoding, which must not stop the reading.
            self._proc = subprocess.Popen(  # noqa: S603 - the program, from this package
                self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, creationflags=flags)
        except OSError as exc:
            raise BadNetworkError(f"the program could not be started: {exc}") from exc
        self._readers = [
            threading.Thread(target=self._read_out, args=(self._proc.stdout,), daemon=True),
            threading.Thread(target=self._read_err, args=(self._proc.stderr,), daemon=True)]
        for reader in self._readers:
            reader.start()

    def _read_out(self, stream) -> None:
        for raw in stream:
            try:
                record = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            if record.get("event") == "start":
                self.start_record = record
                self._started.set()
            elif record.get("event") == "summary":
                self.summary = record
        self._started.set()             # wakes a waiter whose program ended first

    def _read_err(self, stream) -> None:
        for raw in stream:
            self.stderr.append(raw.decode("utf-8", "replace").rstrip("\r\n"))

    def _wait_for_start(self) -> None:
        if not self._started.wait(self.start_timeout):
            raise BadNetworkError(f"the program did not start capturing within "
                                  f"{self.start_timeout:g} s.{self._stderr_tail()}")
        if self.start_record is None and self._proc is not None:
            code = self._proc.wait()
            for reader in self._readers:
                reader.join(timeout=5)
            raise BadNetworkError(self._ended_without_summary(code, starting=True))

    def _finish(self) -> None:
        for reader in self._readers:
            reader.join(timeout=5)
        proc = self._proc
        if proc is not None:
            _close(proc.stdin)
            # An output pipe is closed only once its reader is done with it: closing one
            # under a reader still in it would fail in that thread.
            # Not strict: a start that failed before its readers began has none.
            for stream, reader in zip((proc.stdout, proc.stderr), self._readers, strict=False):
                if not reader.is_alive():
                    _close(stream)
        self._lock.release()
        _LIVE.discard(self)

    def _abandon(self) -> None:
        self._stopped = True
        proc = self._proc
        if proc is not None and proc.poll() is None:
            _end(proc)
        self._finish()

    def _stderr_tail(self) -> str:
        lines = [line for line in self.stderr if line.strip()][-8:]
        return ("\nThe program said:\n  " + "\n  ".join(lines)) if lines else ""

    def _ended_without_summary(self, code, starting: bool = False) -> str:
        when = "before it started capturing" if starting else "without a summary"
        meaning = _EXIT_MEANING.get(code, "")
        return (f"the program ended {when}, {_how_it_ended(code)}"
                + (f" ({meaning})" if meaning else "") + "." + self._stderr_tail())

    def _warn_about(self, summary: dict) -> None:
        if summary.get("stop_reason") == "duration":
            warnings.warn(BadNetworkWarning(
                f"the session ended by its duration ({self.duration:g} s) before it was stopped, "
                "so the rest of the test ran on a normal network. Give a longer duration="),
                stacklevel=3)
        counters = summary.get("counters") or {}
        if not self.simulate and counters.get("seen") and not counters.get("scoped_seen"):
            warnings.warn(BadNetworkWarning(
                f"the session slowed nothing: none of the {counters.get('seen')} packets it saw "
                "matched its aim. Check server= or process=."), stacklevel=3)


def bad_network(**options) -> BadNetwork:
    """Start a session and return it. ``with bad_network(...):`` stops it at the end."""
    return BadNetwork(**options).start()


@atexit.register
def _stop_the_rest() -> None:
    for session in list(_LIVE):
        # Leaving anyway: a session that cannot say how it ended still ends when this
        # process's end of its pipe closes.
        with contextlib.suppress(BadNetworkError, OSError):
            session.stop(timeout=10)
