"""The crash logger: it is the safety net, so it needs one of its own.

A crash logger has an unusual contract. It runs at the exact moment the program is
already failing, so:

* **it must never raise.** A logger that throws while recording turns one bug into
  two, and hides the first.
* **it must not flood.** A fault in the tick loop fires 1.4 times a second, and a
  fault in the packet path 150 000 times a second. Writing a file per occurrence
  fills the user's disk and buries the interesting failures.
* **it must catch what nothing else does.** A worker thread's exception is printed
  to a stderr that does not exist in a windowed build; a segfault in the WinDivert
  driver produces no Python traceback at all.
* **it must make the crash reproducible.** A stack trace with no seed and no
  settings tells you what broke, not how to break it again.

This tests all four.
"""
import datetime
import faulthandler
import json
import os
import sys
import threading
import time
import types

import pytest

from beantester import crashlog


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Point the logger at a temp dir; never touch the real crash folder."""
    monkeypatch.setattr(crashlog, "user_data_dir", lambda: str(tmp_path))
    crashlog.reset()
    crashlog.set_enabled(True)
    crashlog.set_context_provider(None)
    yield tmp_path
    crashlog.reset()


def _boom(message="boom"):
    """A real exception, with a real traceback attached."""
    try:
        raise ValueError(message)
    except ValueError as exc:
        return exc


def _entries(tmp_path):
    path = os.path.join(str(tmp_path), crashlog.CRASH_DIR_NAME, crashlog.LOG_NAME)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# -- 1) it records, with enough context to reproduce ------------------------- #
def test_a_crash_is_recorded_with_the_state_needed_to_reproduce_it(isolated):
    crashlog.set_context_provider(lambda: {"seed": 4242, "settings": {"loss": 10},
                                           "page": "connections"})
    entry = crashlog.record(_boom("kaboom"), source="test")

    assert entry is not None
    assert entry["type"] == "ValueError"
    assert entry["message"] == "kaboom"
    assert "ValueError: kaboom" in entry["traceback"]

    context = entry["context"]
    assert context["version"], "a crash without a version cannot be triaged"
    # the seed and the settings are what turn a stack trace into a repro
    assert context["seed"] == 4242
    assert context["settings"] == {"loss": 10}

    written = _entries(isolated)
    assert len(written) == 1
    assert written[0]["fingerprint"] == entry["fingerprint"]


# -- 2) a repeating fault costs one line, not one per occurrence -------------- #
def test_a_repeating_fault_is_counted_not_re_written(isolated):
    """A crash inside the tick loop fires 1.4x a second, forever."""
    for _ in range(500):
        entry = crashlog.record(_boom("same place every time"), source="tick")

    assert entry["count"] == 500
    written = _entries(isolated)
    assert len(written) == 1, f"{len(written)} disk writes for one repeating fault"


def test_different_faults_get_different_fingerprints(isolated):
    crashlog.record(_boom("one"), source="test")

    def other():
        try:
            raise KeyError("two")
        except KeyError as exc:
            crashlog.record(exc, source="test")

    other()
    prints = {e["fingerprint"] for e in _entries(isolated)}
    assert len(prints) == 2, "two different bugs must not be merged into one"
    # The id is printed in the record a user may paste into a report, so its
    # SHAPE is the part worth pinning: twelve hex characters, whatever hash is
    # behind it. (It moved from sha1 to sha256 in August 2026 - not for strength,
    # this is a dedup key and not a signature, but because "sha1" in a source
    # file is a finding in every scanner that looks.)
    for one in prints:
        assert len(one) == 12 and all(c in "0123456789abcdef" for c in one), one


# -- 3) it never raises, whatever it is handed ------------------------------- #
@pytest.mark.parametrize("value", [
    None, "not an exception", 42, Exception(), ValueError("no traceback"),
])
def test_recording_never_raises(isolated, value):
    """It runs while the program is already failing. It cannot add a second bug."""
    crashlog.record(value, source="test")           # must not raise
    crashlog.note(value, "subsystem")
    crashlog.once("hot-path-subsystem", value)


def test_a_context_provider_that_raises_cannot_turn_one_crash_into_two(isolated):
    def broken():
        raise RuntimeError("the context provider is itself broken")

    crashlog.set_context_provider(broken)
    entry = crashlog.record(_boom(), source="test")
    assert entry is not None, "a broken context provider must not lose the crash"


# -- 3b) the lock is never held while the App's code runs -------------------- #
# The context provider is the App's code, and it used to run INSIDE the logger's
# only lock. Two deadlocks followed from that, both reproduced on 2026-09-28: the
# GUI's provider recorded an invalid form field into the lock its caller held, and
# its Tk read from a worker waited for a main loop that was waiting on the lock.
# Every test here swaps in a private lock first, so a regression wedges that lock
# and fails the test instead of hanging every test after it.
def _fault(kind, message):
    """A real exception of ``kind``; the type alone gives it its own fingerprint."""
    try:
        raise kind(message)
    except kind as exc:
        return exc


def _record_on_a_thread(exc, box, key):
    thread = threading.Thread(
        target=lambda: box.update({key: crashlog.record(exc, source="test")}),
        daemon=True)
    thread.start()
    return thread


def test_a_provider_that_records_a_fault_of_its_own_does_not_wedge_the_logger(
        isolated, monkeypatch):
    """What the GUI's provider did on an invalid field: ValueError -> note()."""
    monkeypatch.setattr(crashlog, "_lock", threading.Lock())

    def provider():
        crashlog.note(_fault(ValueError, "the provider's own fault"), "provider")
        return {"seed": 7}

    crashlog.set_context_provider(provider)
    box = {}
    worker = _record_on_a_thread(_fault(KeyError, "the real crash"), box, "entry")
    worker.join(5.0)
    assert not worker.is_alive(), "recording a fault deadlocked on the logger's own lock"
    assert box["entry"]["context"]["seed"] == 7, "the real crash lost its context"
    # The provider's own fault is recorded too - once, and WITHOUT asking the
    # provider again: that would run the same failing code, record, ask again.
    inner = [e for e in _entries(isolated) if e["message"] == "the provider's own fault"]
    assert len(inner) == 1, inner
    assert inner[0]["context"].get("context_provider_skipped") == "re-entered", inner[0]
    assert inner[0]["count"] == 1, "the provider was asked again from inside itself"


def test_two_threads_can_build_their_context_at_the_same_time(isolated, monkeypatch):
    """The context is built OUTSIDE the lock, so a slow provider stalls only its caller.

    Both threads must be inside the provider at once to pass the barrier. With the
    context built under the lock the second thread waits for the first, the
    barrier times out, and the provider reports it.
    """
    monkeypatch.setattr(crashlog, "_lock", threading.Lock())
    barrier = threading.Barrier(2, timeout=5.0)
    met = []

    def provider():
        try:
            barrier.wait()
            met.append(True)
        except threading.BrokenBarrierError:
            met.append(False)
        return {}

    crashlog.set_context_provider(provider)
    box = {}
    threads = [_record_on_a_thread(_fault(KeyError, "one"), box, "one"),
               _record_on_a_thread(_fault(IndexError, "two"), box, "two")]
    for thread in threads:
        thread.join(10.0)
    assert not any(t.is_alive() for t in threads), "a thread never got out of the logger"
    assert met == [True, True], "one thread built its context while holding the lock"


def test_the_same_new_fault_from_two_threads_at_once_is_one_record(isolated, monkeypatch):
    """Both threads saw the fault as NEW, both built a context - the second merges."""
    monkeypatch.setattr(crashlog, "_lock", threading.Lock())
    barrier = threading.Barrier(2, timeout=5.0)
    crashlog.set_context_provider(lambda: barrier.wait() and {})
    box = {}
    threads = [_record_on_a_thread(_fault(KeyError, "same"), box, key)
               for key in ("a", "b")]
    for thread in threads:
        thread.join(10.0)
    assert not any(t.is_alive() for t in threads)
    written = _entries(isolated)
    assert len(written) == 1, f"{len(written)} disk records for one fault"
    assert box["a"] is box["b"] and box["a"]["count"] == 2, box


def test_a_gui_crash_report_never_reads_tk_off_the_main_thread(isolated):
    """The wiring: a worker's report on the real App, with an invalid field.

    The main thread copies the form on its tick; a report written on a worker reads
    that copy. Before, the worker read the Tk variables itself - and with an invalid
    field it then deadlocked on the logger (the report's P0-1, reproduced).
    """
    from gui_harness import run_gui

    out = run_gui("""
        import threading
        from beantester import crashlog

        app.vars["loss"].set("abc")          # what a user mid-typing leaves in the box
        on_main = []
        real = app._raw_settings

        def spy(*args, **kwargs):
            on_main.append(threading.current_thread() is threading.main_thread())
            return real(*args, **kwargs)

        app._raw_settings = spy
        app._tick()                          # the main thread copies the form
        box = {}

        def work():
            try:
                raise RuntimeError("probe fault from a worker")
            except RuntimeError as exc:
                box["entry"] = crashlog.record(exc, source="probe")

        worker = threading.Thread(target=work, daemon=True)
        worker.start()
        worker.join(10.0)
        assert not worker.is_alive(), "a worker's crash report deadlocked"
        context = box["entry"]["context"]
        assert on_main and all(on_main), f"the form was read off the main thread: {on_main}"
        assert "Loss" in context["settings_error"], context
        assert context["form"]["loss"] == "abc", context
        assert "repro_command" not in context, context
        print("CONTEXT_OK")
    """, lang="en", allow_faults=("probe fault from a worker",))
    assert "CONTEXT_OK" in out, out


def test_a_gui_crash_report_repeats_the_session_not_the_form(isolated):
    """A crash report is one step from a repro - of the SESSION its seed describes.

    Its command came from the form, so an edit nobody applied was reported as
    what the session ran with, and an invalid field left no command at all
    (external review, P2-15). With a session recorded, the command is the
    session's; the form is still reported beside it, as the user left it.
    """
    from gui_harness import run_gui

    out = run_gui("""
        from beantester.gui import crash as gui_crash
        from beantester.synthetic import SyntheticDivert

        app.vars["loss"].set("5")
        app.session.starting_with = app._settings_from_widgets()
        app.engine.start("test", divert=SyntheticDivert(gen_kbps=300, seed=3))
        try:
            app.session._finish_start(None)
            app.vars["loss"].set("abc")          # an edit, invalid, never applied
            app._tick()                          # the main thread copies the form
            context = gui_crash.context(app)
        finally:
            app.engine.stop()
        assert "--loss 5 " in context["repro_command"], context.get("repro_command")
        assert context["session_settings"]["loss"] == 5, context["session_settings"]
        assert context["form"]["loss"] == "abc", context
        print("SESSION_OK")
    """, lang="en")
    assert "SESSION_OK" in out, out


# -- 4) it catches what nothing else does ------------------------------------ #
def test_a_worker_thread_exception_is_recorded(isolated):
    """Previously recorded NOWHERE: threads print to a stderr a windowed build
    does not have, and then die quietly."""
    crashlog.install(native=False)
    try:
        def explode():
            raise RuntimeError("worker died")

        t = threading.Thread(target=explode, name="worker")
        t.start()
        t.join(timeout=5)

        written = _entries(isolated)
        assert any(e["type"] == "RuntimeError" and "worker died" in e["message"]
                   for e in written), written
    finally:
        crashlog.reset()


def test_an_unhandled_main_thread_exception_is_recorded(isolated):
    """``install()`` claims to take over EVERY failure path; only the worker one
    was guarded. Mutation-checked 2026-08-01: gutting this hook left 106 tests
    green, so the main thread - where a CLI run and the Tk mainloop both live -
    could die without leaving a single line behind.

    The previous ``sys.excepthook`` must still run: we record, we do not swallow.
    """
    crashlog.install(native=False)
    chained = []
    try:
        exc = _boom("main thread died")
        sys.excepthook(type(exc), exc, exc.__traceback__)

        written = _entries(isolated)
        assert any(e["type"] == "ValueError" and "main thread died" in e["message"]
                   and e.get("source") == "main-thread" for e in written), written

        # the hook is a wrapper, not a replacement
        crashlog.reset()
        sys.excepthook = lambda *a: chained.append(a)
        crashlog.install(native=False)
        exc2 = _boom("still chained")
        sys.excepthook(type(exc2), exc2, exc2.__traceback__)
        assert chained, "install() must call the excepthook it replaced"
    finally:
        sys.excepthook = sys.__excepthook__
        crashlog.reset()


def test_a_tk_callback_crash_is_recorded(isolated):
    """Widget callbacks are the third failure path, and the one a user actually
    triggers by clicking. Tk swallows them into its own reporter, so without this
    hook a crash inside a button handler reached nobody. Mutation-checked with
    the main-thread hook above: gutting it changed nothing in the suite."""
    class _Root:
        report_callback_exception = None

    root = _Root()
    handler = crashlog.install_tk(root)
    assert root.report_callback_exception is handler, "the hook must be attached"

    exc = _boom("clicked something fatal")
    handler(type(exc), exc, exc.__traceback__)

    written = _entries(isolated)
    assert any(e["type"] == "ValueError" and "clicked something fatal" in e["message"]
               and e.get("source") == "tk-callback" for e in written), written


def test_attaching_the_tk_hook_to_a_hostile_root_is_not_a_crash(isolated):
    """``install_tk`` runs during startup; a root that refuses the attribute must
    not take the app down with it."""
    class _Hostile:
        def __setattr__(self, name, value):
            raise RuntimeError("no attributes here")

    handler = crashlog.install_tk(_Hostile())
    assert callable(handler), "it still hands back a usable handler"


def test_install_is_idempotent(isolated):
    crashlog.install(native=False)
    first = threading.excepthook
    crashlog.install(native=False)
    assert threading.excepthook is first, "installing twice must not stack hooks"


# -- 5) quiet(): swallow for the user, record for us ------------------------- #
def test_quiet_swallows_the_error_but_does_not_hide_it(isolated):
    """The replacement for the ~100 `except Exception: pass` sites."""
    with crashlog.quiet("gui.tooltip"):
        raise RuntimeError("a tooltip would not draw")

    # the user's session carried on...
    written = _entries(isolated)
    # ...but the failure is on the record
    assert len(written) == 1
    assert written[0]["severity"] == crashlog.DEBUG
    assert written[0]["subsystem"] == "gui.tooltip"


def test_quiet_lets_the_program_continue(isolated):
    reached = []
    for i in range(3):
        with crashlog.quiet("gui.test"):
            if i == 1:
                raise ValueError("only the middle one fails")
        reached.append(i)
    assert reached == [0, 1, 2], "quiet() must not break the loop it wraps"


def test_once_records_the_first_occurrence_only(isolated):
    """The packet path runs 150 000 times a second: it cannot afford a traceback."""
    for _ in range(10_000):
        crashlog.once("engine.packet", _boom("malformed packet"))
    written = _entries(isolated)
    assert len(written) == 1, f"{len(written)} writes from the hot path"


# -- 6) it is bounded ---------------------------------------------------------- #
def _distinct_fault(i):
    """A fault with a fingerprint of its OWN: raised from its own generated line.

    The fingerprint is the exception type plus the top frames, so a loop raising
    the same ValueError over and over produces one record however many times it
    runs. Loading the table needs faults that differ, and this is the cheapest way
    to make them differ the way real ones do.
    """
    namespace = {}
    exec(f"def f{i}():\n    raise ValueError('distinct fault {i}')", namespace)
    try:
        namespace[f"f{i}"]()
    except ValueError as exc:
        return exc
    return None


def test_the_in_memory_table_is_bounded(isolated):
    """A program with thousands of DISTINCT faults must not be memory-bombed by the
    thing that is supposed to be diagnosing it.

    Distinct fingerprints are the point: the same fault repeated is already handled
    by the counter. Each exception below is raised from its own generated line, so
    each gets its own fingerprint - which is what actually loads the table.
    """
    for i in range(crashlog.MAX_RECORDS + 200):
        crashlog.record(_distinct_fault(i), source="test")

    prints = {e["fingerprint"] for e in _entries(isolated)}
    assert len(prints) > 100, f"the faults were not distinct ({len(prints)})"
    assert len(crashlog._seen) <= crashlog.MAX_RECORDS, (
        f"the crash table grew to {len(crashlog._seen)} "
        f"(ceiling {crashlog.MAX_RECORDS})")


def test_a_repeating_fault_is_still_deduplicated_when_the_table_is_full(isolated,
                                                                       monkeypatch):
    """The ceiling used to be a cliff, and it fell exactly where it hurts.

    Past MAX_RECORDS the table REFUSED new fingerprints, so a fault that started
    after the table filled never got a slot - every occurrence looked new, built a
    full context and wrote to disk again. MEASURED before the fix, the same
    repeating fault: 137 us and zero writes with a slot, 1926 us and a write per
    occurrence without one. The de-duplication this module is built around
    switched itself off for whatever broke last.

    MAX_RECORDS is lowered here rather than filled for real: the true 2000 takes
    about three seconds to load, and the behaviour under test is the same at four.
    """
    monkeypatch.setattr(crashlog, "MAX_RECORDS", 4)
    for i in range(4):
        crashlog.record(_distinct_fault(i), source="fill")

    late = _boom("a fault that started after the table was full")
    crashlog.record(late, source="late")            # one record, one disk write
    written = len(_entries(isolated))
    for _ in range(20):
        crashlog.record(late, source="late")

    assert len(_entries(isolated)) == written, (
        "a repeating fault wrote to disk again on every occurrence once the "
        f"table was full ({len(_entries(isolated)) - written} extra writes)")
    assert len(crashlog._seen) <= 4, (
        f"the table grew past its own ceiling ({len(crashlog._seen)})")
    busiest = crashlog.recent(1)[0]
    assert busiest["count"] == 21, (
        f"the repeating fault lost its counter (counted {busiest['count']} of 21)")


def test_the_table_makes_room_by_dropping_the_coldest_fault_not_the_busiest(
        isolated, monkeypatch):
    """Which end the table drops is the whole design, so it gets its own guard.

    A bounded table that evicts by ARRIVAL would throw out the fault that is
    firing right now to make room for four one-off ones - and the fault firing
    right now is the one whose de-duplication is worth having. Every occurrence
    moves its record to the fresh end, so eviction always takes the fault nobody
    has seen for longest.
    """
    monkeypatch.setattr(crashlog, "MAX_RECORDS", 4)
    for i in range(4):
        crashlog.record(_distinct_fault(i), source="fill")

    busy = _boom("the fault that keeps firing")
    crashlog.record(busy, source="busy")
    for i in range(100, 103):                       # newcomers arrive
        crashlog.record(_distinct_fault(i), source="fill")
    crashlog.record(busy, source="busy")            # it fires again: freshest now
    written = len(_entries(isolated))
    for i in range(200, 203):                       # three more push it back
        crashlog.record(_distinct_fault(i), source="fill")

    crashlog.record(busy, source="busy")
    assert len(_entries(isolated)) == written + 3, (
        "the busiest fault was evicted by faults seen once each, so it wrote to "
        f"disk again ({len(_entries(isolated)) - written} writes, expected 3)")


def test_disabled_records_nothing(isolated):
    crashlog.set_enabled(False)
    assert crashlog.record(_boom(), source="test") is None
    assert _entries(isolated) == []


# -- 7) the human-readable report --------------------------------------------- #
def test_format_report_is_readable_and_carries_the_repro(isolated):
    crashlog.set_context_provider(lambda: {"seed": 99})
    entry = crashlog.record(_boom("readable"), source="test")
    text = crashlog.format_report(entry)

    assert "ValueError" in text
    assert "readable" in text
    assert "99" in text, "the report must carry the seed - it is the repro"
    assert isinstance(text, str) and len(text) > 50


# -- 5) the on-disk log rotates instead of growing without bound ------------- #
def test_the_log_rotates_when_it_grows_past_the_limit(isolated, monkeypatch):
    """A fault in the packet path fires 150k/s; the ndjson log must not grow
    forever. When it passes the size limit it is rolled to ``.1``."""
    monkeypatch.setattr(crashlog, "MAX_LOG_BYTES", 200)     # tiny, for the test
    directory = crashlog.crash_dir()
    os.makedirs(directory, exist_ok=True)
    log_path = os.path.join(directory, crashlog.LOG_NAME)
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("x" * 500 + "\n")                           # already over the limit

    crashlog.record(_boom("after rotation"), source="test")

    assert os.path.exists(log_path + ".1"), "the oversized log was not rotated aside"
    assert "x" * 500 in open(log_path + ".1", encoding="utf-8").read(), \
        "the rotated file must keep the old content"
    fresh = open(log_path, encoding="utf-8").read()
    assert "after rotation" in fresh, "the new crash goes into a fresh log"
    assert "x" * 500 not in fresh, "the fresh log must not contain the old content"


# -- 6) reading the table back for the UI ----------------------------------- #
def _fault(exc_type, message="x"):
    """A real exception of a chosen type. The fingerprint keys on the exception
    TYPE (and stack frame), so different types are different faults - which is how
    these tests create distinct entries without needing distinct call sites."""
    try:
        raise exc_type(message)
    except exc_type as exc:
        return exc


def test_recent_returns_faults_most_frequent_first(isolated):
    crashlog.record(_fault(KeyError), source="a")           # rare: count 1
    crashlog.record(_fault(ValueError), source="b")         # common: count 2
    crashlog.record(_fault(ValueError), source="b")

    entries = crashlog.recent()
    assert len(entries) == 2, f"two distinct faults expected (got {len(entries)})"
    assert entries[0]["count"] == 2, f"most frequent first (got {entries[0]['count']})"
    assert entries[0]["count"] >= entries[-1]["count"], "ordering must be by count desc"


def test_recent_respects_its_limit(isolated):
    for exc_type in (ValueError, KeyError, IndexError, TypeError, RuntimeError):
        crashlog.record(_fault(exc_type), source="s")       # 5 distinct fingerprints
    assert len(crashlog.recent(limit=3)) == 3, "recent(limit=) must cap the list"


def test_summary_counts_errors_swallowed_and_distinct(isolated):
    crashlog.record(_fault(ValueError), source="a", severity=crashlog.ERROR)
    crashlog.record(_fault(KeyError), source="b", severity=crashlog.DEBUG)
    crashlog.record(_fault(KeyError), source="b", severity=crashlog.DEBUG)

    s = crashlog.summary()
    assert s["errors"] == 1, f"one error-severity fault (got {s['errors']})"
    assert s["swallowed"] == 2, f"debug fault counted by occurrence (got {s['swallowed']})"
    assert s["distinct"] == 2, f"two distinct fingerprints (got {s['distinct']})"


def test_summary_is_empty_when_nothing_has_gone_wrong(isolated):
    s = crashlog.summary()
    assert s == {"errors": 0, "swallowed": 0, "distinct": 0}, f"(got {s})"


# -- 8) crashes/ is not created until it can actually be needed -------------- #
def test_launch_creates_no_crash_folder_until_a_capture_arms_it(isolated):
    """Importing the package must NOT leave a crashes/ folder - that looked to users
    like something had crashed. Native capture is requested at install() and armed
    later, at the two points a hard crash becomes possible: a real capture starting
    (engine.start) and the GUI starting (cli._run_gui)."""
    crashlog._arm_wanted[0] = True          # what install(native=True) records
    crashlog._armed[0] = False
    assert not os.path.isdir(crashlog.crash_dir()), "crashes/ appeared before arming"

    crashlog.arm_native()                   # a real capture started (engine.start)
    path = os.path.join(crashlog.crash_dir(), crashlog.NATIVE_NAME)
    try:
        assert os.path.exists(path), "arming did not open the native-crash file"
    finally:
        crashlog._cleanup_native()          # close the faulthandler stream


def test_arm_native_is_a_noop_when_native_was_not_requested(isolated):
    """--simulate / no-native builds never open the file."""
    crashlog._arm_wanted[0] = False
    crashlog.arm_native()
    assert not os.path.isdir(crashlog.crash_dir())


def test_cleanup_removes_the_empty_native_file_and_dir(isolated):
    """A healthy exit must not leave the empty native-crash file (nor an empty
    crashes/ dir) behind."""
    directory = crashlog.crash_dir()
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, crashlog.NATIVE_NAME)
    open(path, "w").close()                              # the empty file, as created
    crashlog._native_path = path
    crashlog._native_stream = None

    crashlog._cleanup_native()

    assert not os.path.exists(path), "the empty native-crash file was left behind"
    assert not os.path.isdir(directory), "the now-empty crashes dir was left behind"


def test_the_diverts_are_closed_while_the_native_handler_is_still_armed(isolated):
    """The order of two atexit handlers, and the reason the whole module exists.

    `atexit` is LIFO. `engine.py` registers `_stop_live_engines` at IMPORT and
    `install()` registers `_cleanup_native` later, so the cleanup runs FIRST - and
    it used to disable faulthandler while a ctypes call into the WinDivert kernel
    driver was still to come. A segfault inside `divert.close()` at exit would then
    have left nothing at all: no Python traceback, because there is none for a hard
    crash, and no native report, because the handler that writes one was already
    off.

    A stand-in engine in `_LIVE_ENGINES` answers the question directly, and it is
    the only half that can be answered without a real segfault: was the handler
    still armed at the moment the divert was closed?
    """
    from beantester import engine

    armed = []

    class StandInEngine:
        """Holds no divert; only reports what the handler state was when asked."""

        def stop(self, reason=""):
            armed.append(faulthandler.is_enabled())

    held = StandInEngine()                  # a strong reference: _LIVE_ENGINES is weak
    engine._LIVE_ENGINES.add(held)
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    try:
        crashlog._cleanup_native()
    finally:
        engine._LIVE_ENGINES.discard(held)

    assert armed == [True], (
        "the divert was closed with the native crash handler already off, so a "
        f"hard crash in it would have gone unrecorded (saw {armed})")


def test_cleanup_keeps_a_non_empty_native_file(isolated):
    """A run that actually segfaulted wrote to the file - that must be preserved."""
    directory = crashlog.crash_dir()
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, crashlog.NATIVE_NAME)
    with open(path, "w", encoding="utf-8") as f:
        f.write("Fatal Python error: Segmentation fault\n")
    crashlog._native_path = path
    crashlog._native_stream = None

    crashlog._cleanup_native()

    assert os.path.exists(path), "a native crash report must survive a clean exit"


# -- 9) the GUI arms too, and leaves a breadcrumb the C stack cannot carry ---- #
def test_the_gui_arms_native_capture_without_ever_starting_a_capture(isolated, monkeypatch):
    """The reported crash: ``access violation`` in ``tkinter mainloop``, no Python
    frame above it, no session running.

    It was recorded ONLY because that process had started a capture earlier in its
    life (arm_native never disarms). A GUI that never starts a session would have
    left nothing at all, which is the hole this closes.

    Driven with tkinter made un-importable on purpose, so the test asserts the same
    thing on the Linux runner as on this machine - see the comment in cli._run_gui.
    Reaching a real Tk root here would make it a Windows-only guard pretending to
    be a general one.
    """
    from beantester import cli, exitcodes, linuxenv, winenv

    monkeypatch.setattr(winenv, "is_windows", lambda: False)   # skip the elevation dance
    monkeypatch.setattr(linuxenv, "wants_root", lambda: False)  # and pkexec's on Linux
    monkeypatch.setattr(cli, "is_frozen", lambda: False)
    monkeypatch.setitem(sys.modules, "tkinter", None)          # import tkinter -> ImportError
    crashlog._arm_wanted[0] = True                             # what install(native=True) records

    try:
        code = cli._run_gui([])
        assert code == exitcodes.RUNTIME, "a GUI with no tkinter still reports RUNTIME"
        assert crashlog._armed[0], (
            "the GUI entry point must arm native capture; without this a hard crash "
            "in a process that never ran a capture is recorded NOWHERE")
        assert os.path.exists(os.path.join(crashlog.crash_dir(), crashlog.NATIVE_NAME)), (
            "arming must actually open the native-crash file - faulthandler cannot "
            "create it after the crash")
    finally:
        crashlog._cleanup_native()


def test_a_breadcrumb_records_what_a_native_crash_report_cannot(isolated):
    """faulthandler writes STACKS. Which page was open is nowhere in one."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    try:
        assert crashlog.breadcrumb(page="stats", running=True, windows=["help"])
        path = os.path.join(crashlog.crash_dir(), crashlog.breadcrumb_name())
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        assert data["page"] == "stats", f"the open page must be in it (got {data!r})"
        assert data["running"] is True, "whether a session was running must be in it"
        assert data["windows"] == ["help"], "the open windows must be in it"
        assert data["threads"], "the thread names are what say 'no session was running'"
    finally:
        crashlog._cleanup_native()


def test_an_unchanged_breadcrumb_costs_no_disk_write(isolated):
    """The GUI calls this from its TICK, so the de-duplication is what stops it
    being 1.4 disk writes a second for the life of the process - the unbounded-disk
    failure this module's own docstring names."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    try:
        assert crashlog.breadcrumb(page="control", running=False, windows=[])
        assert not crashlog.breadcrumb(page="control", running=False, windows=[]), (
            "an unchanged state must not be rewritten")
        assert crashlog.breadcrumb(page="conns", running=False, windows=[]), (
            "a CHANGED state must still be written")
    finally:
        crashlog._cleanup_native()


def test_an_unchanged_breadcrumb_is_written_again_before_a_sweep_takes_it(isolated):
    """A clean exit takes any breadcrumb older than ``BREADCRUMB_KEEP_S``, and a GUI
    whose state did not change wrote nothing for that long - so a GUI left on one
    page for a month lost its own breadcrumb to the next ``--doctor``, and a crash
    after that had no state on disk (CodeRabbit on PR #247). An unchanged state is
    written again once ``BREADCRUMB_REFRESH_S`` has passed, well inside the keep."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    try:
        assert crashlog.breadcrumb(page="control", running=False, windows=[])
        assert not crashlog.breadcrumb(page="control", running=False, windows=[])
        assert crashlog.BREADCRUMB_REFRESH_S < crashlog.BREADCRUMB_KEEP_S
        crashlog._breadcrumb_written_at = time.time() - crashlog.BREADCRUMB_REFRESH_S - 1
        path = os.path.join(crashlog.crash_dir(), crashlog.breadcrumb_name())
        long_ago = time.time() - crashlog.BREADCRUMB_KEEP_S + 60
        os.utime(path, (long_ago, long_ago))
        assert crashlog.breadcrumb(page="control", running=False, windows=[]), (
            "an unchanged state a day old was not written again")
        assert time.time() - os.path.getmtime(path) < 60, "the file was not renewed"
        assert not crashlog.breadcrumb(page="control", running=False, windows=[]), (
            "a renewed state is written again on every tick")
    finally:
        crashlog._cleanup_native()


def test_no_breadcrumb_before_anything_is_armed(isolated):
    """Same rule as the native file: nothing appears until a hard crash is possible,
    or a plain `import beantester` leaves a crashes/ folder behind again."""
    crashlog._arm_wanted[0] = False
    crashlog._armed[0] = False
    assert not crashlog.breadcrumb(page="control", running=False, windows=[])
    assert not os.path.isdir(crashlog.crash_dir()), "crashes/ appeared before arming"


def test_a_breadcrumb_that_cannot_be_serialised_is_swallowed(isolated):
    """The state comes from the UI. A value json cannot write must not take the
    process down ON THE WAY TO DESCRIBING A CRASH - and must not leave the half
    written temp file behind either, because a stray .tmp keeps the directory from
    ever being cleaned up again.

    The leftover is looked for by SCANNING, not by name: the temp file is unique
    per writer now (``paths.write_atomically``), so a check for one known name would
    pass without looking at anything - green, and blind to the very leftover it
    was written to catch.
    """
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    try:
        assert not crashlog.breadcrumb(page=object(), running=False, windows=[])
        left = [n for n in os.listdir(crashlog.crash_dir()) if n.endswith(".tmp")]
        assert not left, f"a failed write left its temp file behind: {left}"
    finally:
        crashlog._cleanup_native()


def test_two_breadcrumb_writers_do_not_share_one_temp_file(isolated, monkeypatch):
    """Two copies of the GUI both leave a breadcrumb, through one temp file.

    Worse odds than any other writer in the program: this one is written from the
    TICK, so "both at the same moment" is not a corner case, it is 1.4 chances a
    second for as long as two windows are open. The interleaving is forced at the
    instant that matters (see the same test in test_jsonfile.py for why it is
    forced rather than raced).
    """
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    real_replace = os.replace
    second = []

    def let_the_other_writer_in(src, dst):
        if not second:                          # guard first: the second writer
            second.append("did not finish")     # publishes through here as well
            second[0] = crashlog.breadcrumb(page="second", running=False, windows=[])
        return real_replace(src, dst)

    try:
        monkeypatch.setattr(os, "replace", let_the_other_writer_in)
        first = crashlog.breadcrumb(page="first", running=True, windows=[])
        # NOT monkeypatch.undo(): one monkeypatch object serves the whole test,
        # `isolated` included, so undoing here would also put `user_data_dir` back
        # and point the cleanup below at the user's REAL crashes folder. Teardown
        # restores os.replace anyway, and the patch is a pass-through from here.

        assert second == [True], f"the second writer failed ({second})"
        assert first is True, ("the first writer failed - it tried to publish a temp "
                               "file the second had already taken")
        with open(os.path.join(crashlog.crash_dir(), crashlog.breadcrumb_name()),
                  encoding="utf-8") as f:
            data = json.load(f)
        assert data["page"] in ("first", "second"), f"a mix of two writers: {data}"
        left = [n for n in os.listdir(crashlog.crash_dir()) if n.endswith(".tmp")]
        assert not left, f"a temp breadcrumb survived both writers: {left}"
    finally:
        crashlog._cleanup_native()


def test_a_temp_breadcrumb_left_by_a_kill_is_swept_on_the_next_clean_exit(isolated):
    """The leftover a unique name cannot heal on its own.

    The old ``breadcrumb.json.tmp`` was reused by the next write, so an orphan
    fixed itself. A unique one does not, and an orphan HERE does more than sit
    there: ``crashes/`` is removed only when it is EMPTY, so a single stray temp
    file would make every healthy run leave a folder behind for ever. Both name
    shapes are swept - the one this version writes and the fixed one a version
    before it could have left.

    Rewritten 2026-10-01 (external review, P3-41): the files are made OLD first.
    The sweep used to take every temp file at once, including the one another
    running copy was writing at that moment; a kill's leftover is the old one.
    """
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    directory = crashlog.crash_dir()
    long_ago = time.time() - crashlog.STALE_TEMP_S - 5
    for name in (crashlog.BREADCRUMB_NAME + ".tmp",             # pre-2026-09-03
                 crashlog.BREADCRUMB_NAME + ".9kz1ab.tmp",      # one name, unique temp
                 crashlog.breadcrumb_name() + ".4hq8zz.tmp"):   # one file per process
        path = os.path.join(directory, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write("{half writ")
        os.utime(path, (long_ago, long_ago))

    crashlog._cleanup_native()

    assert not os.path.isdir(directory), (
        "a stray temp breadcrumb kept the folder alive: "
        f"{sorted(os.listdir(directory))}")


def test_the_running_gui_actually_leaves_one(isolated):
    """The wiring, not just the mechanism.

    Everything above proves ``breadcrumb()`` works if somebody calls it. This is
    the half that rots: the App calls it from ``_tick``, and a tick that stopped
    doing so would leave every test above green and every real crash unexplained.
    """
    from gui_harness import run_gui

    out = run_gui("""
        import json, os
        from beantester import crashlog
        crashlog._arm_wanted[0] = True
        crashlog.arm_native()

        app.select_page("statistics")     # the page the reported crash happened on
        app._tick()

        path = os.path.join(crashlog.crash_dir(), crashlog.breadcrumb_name())
        assert os.path.exists(path), "a tick left no breadcrumb"
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        assert data["page"] == "statistics", data
        assert data["running"] is False, data
        print("BREADCRUMB_OK", data["page"])
        crashlog._cleanup_native()
    """)
    assert "BREADCRUMB_OK statistics" in out, out


def test_a_clean_exit_takes_the_breadcrumb_with_it(isolated):
    """It describes the state a crash happened IN. No crash, nobody wants it - and
    the 'a healthy run leaves nothing behind' promise stays true for both files."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    crashlog.breadcrumb(page="stats", running=True, windows=[])
    path = os.path.join(crashlog.crash_dir(), crashlog.breadcrumb_name())
    assert os.path.exists(path)

    crashlog._cleanup_native()

    assert not os.path.exists(path), "the breadcrumb outlived a clean exit"
    assert not os.path.isdir(crashlog.crash_dir()), "the now-empty crashes dir was left"


# -- 10) a clean exit takes only what is its own (external review, P3-41) ---- #
def _breadcrumb_of_another_copy(pid_offset=1, start=(2026, 10, 1, 12), age_s=0.0):
    """What another copy of the program - running, or dead - has on disk, under the
    name the program gives it: a test that made the name up itself would stay green
    when the program goes back to one name for every copy."""
    started = datetime.datetime(*start, tzinfo=datetime.timezone.utc)
    name = crashlog._breadcrumb_file_name(started, os.getpid() + pid_offset)
    path = os.path.join(crashlog.crash_dir(), name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"page": "stats", "running": True, "windows": [],
                   "pid": os.getpid() + pid_offset}, f)
    if age_s:
        then = time.time() - age_s
        os.utime(path, (then, then))
    return path


def test_a_clean_exit_leaves_the_breadcrumb_of_a_copy_still_running(isolated):
    """Every run installs the exit handler - a ``--doctor``, a ``--version``, a
    second GUI - and each one deleted whatever breadcrumb was there. The GUI that
    wrote it never wrote it again (its state had not changed), so its next native
    crash had no state on disk. Reproduced 2026-10-01 on two real processes."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    path = _breadcrumb_of_another_copy()

    crashlog._cleanup_native()

    assert os.path.exists(path), "a clean exit took another copy's breadcrumb"


def test_a_restart_after_a_crash_keeps_the_crashed_copys_breadcrumb(isolated):
    """External review NOWE-5b-3: one name for every copy, so the copy started after
    a native crash replaced the dead one's state on its first tick and deleted it on
    its clean exit - only the stack in native-crash.txt was left. Each process now
    writes its own file, and the restart leaves the crashed one's as it found it."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    crashed = _breadcrumb_of_another_copy()
    with open(crashed, encoding="utf-8") as f:
        evidence = f.read()

    assert crashlog.breadcrumb(page="control", running=False, windows=[])
    ours = os.path.join(crashlog.crash_dir(), crashlog.breadcrumb_name())
    assert ours != crashed and os.path.exists(ours), "the restart wrote no breadcrumb of its own"
    crashlog._cleanup_native()

    assert not os.path.exists(ours), "a clean exit left its own breadcrumb behind"
    with open(crashed, encoding="utf-8") as f:
        assert f.read() == evidence, "the crashed copy's breadcrumb was changed"


def test_a_clean_exit_leaves_a_crashed_copys_breadcrumb_that_had_our_pid(isolated):
    """Windows hands a pid out again within seconds (measured 19-36 s for the
    external review, P2-9). A GUI that crashed natively leaves a breadcrumb named
    with its pid; a process given that pid later has its own start in its name,
    and must not take the crash's evidence with it on the way out."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    path = _breadcrumb_of_another_copy(pid_offset=0)    # this pid, a dead copy's start
    assert crashlog.breadcrumb(page="stats", running=False, windows=[])
    assert os.path.join(crashlog.crash_dir(), crashlog.breadcrumb_name()) != path

    crashlog._cleanup_native()

    assert os.path.exists(path), "a process with the same pid took a crashed copy's breadcrumb"


def test_a_breadcrumb_nobody_took_goes_after_a_month(isolated):
    """A breadcrumb nobody took belongs to a copy that crashed or was killed, and
    nothing here guesses which, or whether that pid is someone else's now: it is
    kept for ``BREADCRUMB_KEEP_S``, by when nobody will send it anywhere, so
    ``crashes/`` does not fill with them. The one name of the versions before goes
    the same way."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    month = crashlog.BREADCRUMB_KEEP_S
    old = _breadcrumb_of_another_copy(start=(2026, 8, 1, 12), age_s=month + 60)
    recent = _breadcrumb_of_another_copy(pid_offset=2, age_s=month - 3600)
    legacy = os.path.join(crashlog.crash_dir(), crashlog.BREADCRUMB_NAME)
    with open(legacy, "w", encoding="utf-8") as f:
        f.write("{}")
    then = time.time() - month - 60
    os.utime(legacy, (then, then))

    crashlog._cleanup_native()

    assert not os.path.exists(old), "a breadcrumb older than a month was kept"
    assert not os.path.exists(legacy), "an old version's breadcrumb older than a month was kept"
    assert os.path.exists(recent), "a breadcrumb younger than a month was taken"


def test_a_temp_breadcrumb_another_copy_is_writing_survives_a_clean_exit(isolated):
    """A temp file lives for milliseconds between its create and its replace. The
    sweep took it anyway, and the other copy's replace then failed."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    path = os.path.join(crashlog.crash_dir(), crashlog.BREADCRUMB_NAME + ".x7q2kd.tmp")
    with open(path, "w", encoding="utf-8") as f:
        f.write("{being writ")

    crashlog._cleanup_native()

    assert os.path.exists(path), "a clean exit swept a temp file another copy was writing"


def test_a_breadcrumb_write_that_failed_is_tried_again(isolated, monkeypatch):
    """External review, NOWE-5b-2: the state was remembered BEFORE the write, so a
    write that failed once (a replace that lost to another writer, a temp file
    swept from under it) compared equal on every later tick and was never tried
    again."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    real_replace = os.replace
    failures = []

    def fail_once(src, dst):
        if not failures:
            failures.append(src)
            raise PermissionError(13, "the target is being replaced by another writer")
        return real_replace(src, dst)

    try:
        # A state already on disk first: right after it, the daily rewrite of an
        # unchanged state is far off, so only the retry can bring "conns" back.
        # Without it the never-written process rewrote anyway and hid the bug.
        assert crashlog.breadcrumb(page="control", running=False, windows=[])
        monkeypatch.setattr(os, "replace", fail_once)
        assert not crashlog.breadcrumb(page="conns", running=False, windows=[])
        assert failures, "the stand-in never ran - this proves nothing"
        crashlog._breadcrumb_retry_at = 0.0             # the wait after it is over
        assert crashlog.breadcrumb(page="conns", running=False, windows=[]), (
            "the same state after a failed write must be written, not skipped")
        with open(os.path.join(crashlog.crash_dir(), crashlog.breadcrumb_name()),
                  encoding="utf-8") as f:
            assert json.load(f)["page"] == "conns"
    finally:
        crashlog._cleanup_native()


def _counting_temp_files(monkeypatch):
    """Every temp file a breadcrumb write creates, in a list."""
    created = []
    real_write = crashlog.write_atomically

    def counting(path, *args, **kwargs):
        created.append(path)                    # one temp file per atomic write
        return real_write(path, *args, **kwargs)

    monkeypatch.setattr(crashlog, "write_atomically", counting)
    return created


def test_a_state_json_cannot_hold_never_creates_a_file(isolated, monkeypatch):
    """A failed write is tried again once its wait is over, so one that can never
    work must cost no disk: the text is built before any temp file exists."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    created = _counting_temp_files(monkeypatch)
    try:
        for _ in range(3):
            crashlog._breadcrumb_retry_at = 0.0         # every call really tries
            assert not crashlog.breadcrumb(page=object(), running=False, windows=[])
        assert created == [], f"an unserialisable state created temp files: {created}"
    finally:
        crashlog._cleanup_native()


def test_a_breadcrumb_write_that_keeps_failing_waits_longer_each_time(isolated, monkeypatch):
    """CodeRabbit on PR #242: a failed write was tried again on every tick.
    MEASURED with a read-only breadcrumb: about 2 ms of the UI thread per try and
    one temp file created, written and deleted, 1.4 times a second for good."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    created = _counting_temp_files(monkeypatch)
    real_replace = os.replace

    def refuse(src, dst):
        raise PermissionError(13, "the breadcrumb is read-only")

    def tick():
        return crashlog.breadcrumb(page="conns", running=False, windows=[])

    try:
        monkeypatch.setattr(os, "replace", refuse)
        for _ in range(20):                             # 14 s of ticks, at once
            assert not tick()
        assert len(created) == 1, f"one failure, then {len(created) - 1} more tries at once"
        waits = []
        for _ in range(8):
            crashlog._breadcrumb_retry_at = 0.0         # the wait is over
            before = time.monotonic()
            assert not tick()
            waits.append(round(crashlog._breadcrumb_retry_at - before))
        assert waits == [2, 4, 8, 16, 32, 60, 60, 60], f"waits after each failure: {waits}"

        monkeypatch.setattr(os, "replace", real_replace)
        crashlog._breadcrumb_retry_at = 0.0
        assert tick(), "a write that works again must be written"
        monkeypatch.setattr(os, "replace", refuse)
        before = time.monotonic()
        assert not crashlog.breadcrumb(page="stats", running=False, windows=[])
        assert round(crashlog._breadcrumb_retry_at - before) == 1, (
            "a write that worked must start the waits over")
    finally:
        monkeypatch.setattr(os, "replace", real_replace)
        crashlog._cleanup_native()


def test_a_breadcrumb_no_parser_can_read_does_not_stop_the_exit_cleanup(isolated):
    """CodeRabbit on PR #242: the exit read the breadcrumb with ``json.load``, and
    deep nesting answers that with ``RecursionError`` - past the handler, out of
    ``_cleanup_native``, with the native-crash file still open."""
    crashlog._arm_wanted[0] = True
    crashlog.arm_native()
    assert crashlog.breadcrumb(page="control", running=False, windows=[])
    path = os.path.join(crashlog.crash_dir(), crashlog.breadcrumb_name())
    with open(path, "w", encoding="utf-8") as f:
        f.write("[" * 100_000)

    crashlog._cleanup_native()

    assert crashlog._native_stream is None, "the exit cleanup stopped before the native file"
    assert os.path.exists(path), "a file this process did not write was taken"


# -- 11) a window that does not open says why (external review, P3-40) ------- #
class _BrokenGui(types.ModuleType):
    """``beantester.gui`` with a bug in it: any name looked up raises."""

    def __getattr__(self, name):
        raise NameError(f"name 'undefined_helper' is not defined (while loading {name})")


def _gui_start(monkeypatch, frozen=False, gui=None, tkinter=None):
    """Drive cli._run_gui to the point the window would open, with nothing real.

    The real tkinter is replaced either way, so the test asserts the same thing
    on a runner without Tk as on this machine. ``detach_console`` is ALWAYS
    replaced: the real one would cut this test process off its console.
    """
    from beantester import cli, linuxenv, winenv

    shown = []
    monkeypatch.setattr(winenv, "is_windows", lambda: False)   # skip the elevation dance
    monkeypatch.setattr(linuxenv, "wants_root", lambda: False)  # and pkexec's on Linux
    monkeypatch.setattr(winenv, "detach_console", lambda: True)
    monkeypatch.setattr(winenv, "show_error", lambda title, text: shown.append((title, text)))
    monkeypatch.setattr(cli, "is_frozen", lambda: frozen)
    monkeypatch.setitem(sys.modules, "tkinter", tkinter)
    if gui is not None:
        monkeypatch.setitem(sys.modules, "beantester.gui", gui)
    return cli, shown


def _sources(entries):
    return [e["source"] for e in entries]


def test_a_broken_gui_package_is_not_called_a_missing_tkinter(isolated, monkeypatch, capsys):
    """Any exception at the import used to read "No tkinter" and reach no crash
    log - a bug in the GUI package looked like a Python without Tk."""
    from beantester import exitcodes

    cli, shown = _gui_start(monkeypatch, tkinter=types.ModuleType("tkinter"),
                            gui=_BrokenGui("beantester.gui"))
    try:
        code = cli._run_gui([])
    finally:
        crashlog._cleanup_native()
    err = capsys.readouterr().err

    assert code == exitcodes.RUNTIME
    assert "No tkinter" not in err, f"a bug was called a missing tkinter: {err!r}"
    assert "could not open" in err and "NameError" in err, err
    assert _sources(_entries(isolated)) == ["gui-start"], (
        f"the bug must be in the crash log (got {_entries(isolated)})")
    assert shown == [], "a run from sources has a console - no box"


def test_a_tk_that_cannot_start_is_said_and_recorded(isolated, monkeypatch, capsys):
    """The root window is the same kind of failure as the import: no window. It
    left a traceback on a stderr the frozen build had already thrown away."""
    from beantester import exitcodes

    def no_display(**_options):
        raise RuntimeError("no display name and no $DISPLAY environment variable")

    fake_tk = types.ModuleType("tkinter")
    fake_tk.Tk = no_display                     # type: ignore[attr-defined]
    fake_gui = types.ModuleType("beantester.gui")
    fake_gui.App = lambda root: None            # type: ignore[attr-defined]
    cli, _ = _gui_start(monkeypatch, tkinter=fake_tk, gui=fake_gui)
    try:
        code = cli._run_gui([])
    finally:
        crashlog._cleanup_native()

    assert code == exitcodes.RUNTIME
    assert "RuntimeError" in capsys.readouterr().err
    assert _sources(_entries(isolated)) == ["gui-start"]


def test_the_frozen_build_shows_why_its_window_did_not_open(isolated, monkeypatch, capsys):
    """The exe has no console once the GUI starts (``detach_console``): the line on
    stderr reached a null sink and a double-clicked exe vanished with exit 1."""
    from beantester import appinfo

    cli, shown = _gui_start(monkeypatch, frozen=True, tkinter=types.ModuleType("tkinter"),
                            gui=_BrokenGui("beantester.gui"))
    try:
        cli._run_gui([])
    finally:
        crashlog._cleanup_native()

    assert len(shown) == 1, f"the frozen build must show one box (showed {shown})"
    title, text = shown[0]
    assert title == appinfo.APP_NAME
    assert "could not open" in text and "NameError" in text, text
    assert text in capsys.readouterr().err, "the box and stderr say the same thing"


def test_the_error_box_carries_the_text_under_the_program_name(monkeypatch):
    """``winenv.show_error`` against a stand-in user32: the real box is modal and
    would wait for a click that never comes."""
    from beantester import winenv

    calls = []

    class FakeUser32:
        @staticmethod
        def MessageBoxW(hwnd, text, caption, flags):   # noqa: N802 - the Windows name
            calls.append((hwnd, text, caption, flags))
            return 1                                    # IDOK

    monkeypatch.setattr(winenv, "user32", lambda: FakeUser32)
    assert winenv.show_error("Bean Network Tester", "The window could not open") is True
    assert calls == [(None, "The window could not open", "Bean Network Tester",
                      winenv._MB_ICONERROR | winenv._MB_SETFOREGROUND)], calls

    monkeypatch.setattr(winenv, "user32", lambda: None)  # off Windows
    assert winenv.show_error("t", "x") is False


def test_a_missing_tkinter_is_not_a_crash(isolated, monkeypatch, capsys):
    """The one failure that IS "No tkinter": a Python without Tk is the machine's
    business, not a bug to record - and the frozen build still shows it."""
    cli, shown = _gui_start(monkeypatch, frozen=True, tkinter=None)
    try:
        cli._run_gui([])
    finally:
        crashlog._cleanup_native()

    assert "No tkinter" in capsys.readouterr().err
    assert _entries(isolated) == [], "a missing tkinter was recorded as a crash"
    assert len(shown) == 1 and "No tkinter" in shown[0][1], shown


def test_a_library_of_the_system_tk_cannot_load_is_named(isolated, monkeypatch, capsys):
    """Measured 2026-10-28: the Linux package on a system without libXft said "No
    tkinter" - tkinter was there, a library of the system was not. The line names it,
    and still offers the command line; it is the machine's business, not a crash."""
    cli, shown = _gui_start(monkeypatch, frozen=True)
    missing = ImportError("libXft.so.2: cannot open shared object file: No such file or "
                          "directory", name="_tkinter")
    cli._window_did_not_open(missing)
    err = capsys.readouterr().err
    assert "libXft.so.2" in err and "No tkinter" not in err, err
    assert "--simulate" in err, err
    assert _entries(isolated) == [], "a missing library was recorded as a crash"
    assert len(shown) == 1 and "libXft.so.2" in shown[0][1], shown


# -- what a repeat and a first record cost (performance review 2026-09-26) ----- #
def _boom_elsewhere():
    """A second fault from a different place than ``_boom``."""
    try:
        raise KeyError("elsewhere")
    except KeyError as exc:
        return exc


def test_a_repeated_fault_is_counted_without_reading_its_traceback_again(isolated, monkeypatch):
    """W-D2: ``extract_tb`` once per FAULT, not once per occurrence.

    It stats every frame's file through ``linecache``: MEASURED 2026-10-02 a repeat
    cost 198-380 us that way and 3.9-6.9 us through ``_quick_key``.
    """
    import traceback
    walks = []
    real = traceback.extract_tb

    def counting(tb, *args, **kwargs):
        walks.append(1)
        return real(tb, *args, **kwargs)

    monkeypatch.setattr(traceback, "extract_tb", counting)
    exc = _boom("the same fault, again and again")
    for _ in range(200):
        entry = crashlog.record(exc, source="tick")
    assert entry["count"] == 200, entry["count"]
    assert len(walks) == 1, f"the traceback was read {len(walks)} times for one fault"
    assert len(_entries(isolated)) == 1


def test_the_shortcut_never_merges_two_faults_and_survives_being_cleared(isolated, monkeypatch):
    """Cleared at its ceiling, the shortcut still counts each fault as itself."""
    monkeypatch.setattr(crashlog, "_QUICK_MAX", 1)
    first, second = _boom("one"), _boom_elsewhere()
    for _ in range(3):
        crashlog.record(first, source="test")
        crashlog.record(second, source="test")
    counts = sorted(e["count"] for e in crashlog.recent())
    assert counts == [3, 3], counts
    assert len(_entries(isolated)) == 2, "a cleared shortcut wrote a fault a second time"
    assert len(crashlog._quick) <= 1, f"the shortcut outgrew its ceiling: {len(crashlog._quick)}"


def test_the_fixed_context_is_built_once_per_process(isolated, monkeypatch):
    """W-D3: ``platform.platform()`` is 58-151 ms of WMI on Windows, the first time."""
    asked = []
    monkeypatch.setattr(crashlog.platform, "platform",
                        lambda *a, **k: asked.append(1) or "TestOS-1")
    crashlog.record(_boom("one"), source="test")
    crashlog.record(_boom_elsewhere(), source="test")
    assert asked == [1], f"platform asked {len(asked)} times for two records"
    assert {e["context"]["platform"] for e in _entries(isolated)} == {"TestOS-1"}


def test_a_real_capture_start_leaves_no_context_to_build_on_a_worker(isolated, monkeypatch):
    """``arm_for_capture`` builds it; a fault on another thread then asks nothing."""
    asked = []
    monkeypatch.setattr(crashlog.platform, "platform",
                        lambda *a, **k: asked.append(threading.current_thread().name)
                        or "TestOS-1")
    crashlog.arm_for_capture()
    assert len(asked) == 1, asked
    worker = threading.Thread(target=lambda: crashlog.note(_boom(), "engine.packet"),
                              name="bean-capture")
    worker.start()
    worker.join(5)
    assert len(asked) == 1, f"the worker built the context again: {asked}"
    assert _entries(isolated)[0]["context"]["platform"] == "TestOS-1"


def test_a_platform_lookup_that_fails_still_leaves_the_record(isolated, monkeypatch):
    """A broken WMI raised inside the context, and that cost the whole record."""
    def broken(*args, **kwargs):
        raise OSError("WMI is not answering")

    monkeypatch.setattr(crashlog.platform, "platform", broken)
    crashlog.record(_boom(), source="test")
    written = _entries(isolated)
    assert len(written) == 1, "the record was lost with the platform name"
    assert "OSError" in written[0]["context"]["platform"], written[0]["context"]


def test_a_crash_report_never_imports_a_module(isolated, monkeypatch):
    """W-D3: importing pydivert from here was ~97 ms on the thread that failed."""
    (isolated / "beanprobe_never_imported.py").write_text(
        "raise RuntimeError('a crash report imported this')\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(isolated))
    assert crashlog._module_version("beanprobe_never_imported") == "not loaded"
    assert "beanprobe_never_imported" not in sys.modules
    loaded = types.ModuleType("beanprobe_loaded")
    loaded.__version__ = "9.9"
    monkeypatch.setitem(sys.modules, "beanprobe_loaded", loaded)
    assert crashlog._module_version("beanprobe_loaded") == "9.9"


def test_a_real_capture_start_builds_the_crash_context_before_the_handle_opens():
    """The wiring, read from the engine's source: only the real-driver branch can
    run it (a test cannot open WinDivert), and the behaviour above is tested on
    ``arm_for_capture`` itself."""
    import ast
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "beantester", "engine.py")
    tree = ast.parse(open(path, encoding="utf-8").read())

    def calls(node, attr):
        return [n.lineno for n in ast.walk(node)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and n.func.attr == attr]

    starts = [f for f in ast.walk(tree)
              if isinstance(f, ast.FunctionDef) and calls(f, "arm_for_capture")]
    assert len(starts) == 1, "engine.py must arm the crash log for a capture exactly once"
    real_branch = [n for n in ast.walk(starts[0]) if isinstance(n, ast.If)
                   and ast.unparse(n.test) == "divert is None"]
    # The branch's BODY only: walking the If node would read its `else` too, where
    # the call would not run for a real driver at all (review of PR #248).
    assert real_branch and any(calls(statement, "arm_for_capture")
                               for statement in real_branch[0].body), (
        "arm_for_capture must run on the real-driver branch")
    opens = calls(starts[0], "_open_with_retry")
    assert opens and min(calls(starts[0], "arm_for_capture")) < min(opens), (
        "the context must be built BEFORE the handle opens")
    assert not calls(tree, "arm_native"), (
        "engine.py arms with arm_native: the capture thread builds the context again")
