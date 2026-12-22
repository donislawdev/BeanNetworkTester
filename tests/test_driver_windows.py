"""Windows driver-lifecycle safety, verified without a real Service Manager.

The bug this guards against was a hard interpreter crash on the Windows CI:

    Windows fatal exception: access violation
      driver.service_state -> installed_drivers -> cleanup_driver -> release_on_exit

Its cause was ctypes calling advapi32 with default (32-bit int) prototypes on
64-bit Windows, which truncated the pointer-sized service-control HANDLEs and made
QueryServiceStatus write through a garbage pointer. The fix is to declare full
argtypes/restype on every advapi32 function used. These tests check the two
properties that keep it fixed and keep it safe off Windows.
"""
import builtins
import ctypes
import importlib.util
import os
import subprocess
import sys
import threading
import types

import pytest

from beantester import driver
from fakes import LANGS, ROOT, check, forget_the_driver_state


def test_advapi_declares_pointer_sized_prototypes():
    """Every advapi32 function used must declare argtypes/restype.

    Without this the calls crash the interpreter on Win64. We build the prototypes
    on any platform (ctypes.windll is Windows-only, so we only assert the intent
    on Windows and assert the code path is reachable/guarded elsewhere).
    """
    if not hasattr(ctypes, "windll"):
        # Not Windows: the whole native path is guarded by is_windows() and never
        # runs. Assert that guard is really there, which is the off-Windows safety.
        check("service_state is a no-op off Windows", driver.service_state("x") is None)
        # ...in the words of this platform's backend (Linux: the kernel cleans up).
        from beantester import capture_backend
        check("cleanup is a no-op off Windows",
              driver.cleanup_driver() == [capture_backend.current().CLEANUP_LINE])
        return

    lib = driver._advapi()                      # pragma: no cover - Windows only
    handle = ctypes.wintypes.HANDLE
    for name in ("OpenSCManagerW", "OpenServiceW", "QueryServiceStatus",
                 "ControlService", "DeleteService", "CloseServiceHandle"):
        fn = getattr(lib, name)
        check(f"{name} declares argtypes", fn.argtypes is not None)
    # There used to be a `fn.restype is not None` beside that line, and it could
    # NEVER fail: ctypes defaults restype to c_long, and on Windows
    # `c_long is c_int is wintypes.BOOL`, so a truncated handle and a correctly
    # declared BOOL are the same object. Half of this test's headline property was
    # therefore unguarded from the day the access violation was fixed. The width of
    # a result is checkable, and that is what the two lines below do; the general
    # form of the rule now lives in tests/test_native_prototypes.py.
    check("handle-returning calls return a pointer-sized HANDLE",
          lib.OpenSCManagerW.restype is handle)
    check("...and so does the other one", lib.OpenServiceW.restype is handle)


def test_reading_a_service_state_asks_only_for_the_right_to_read():
    """The regression guard for the access-mask bug.

    ``SERVICE_ALL_ACCESS`` is denied on hardened Windows services even to an
    Administrator, so opening a service with it and treating the failure as
    "not installed" turned a protected service into a missing one. Measured on
    Windows 11 from an elevated shell: ``Schedule`` and ``Dnscache`` both returned
    error 5 with ALL_ACCESS and their real state with ``SERVICE_QUERY_STATUS``.

    Go back to the wide mask and this goes red on the Windows runner.
    """
    if not hasattr(ctypes, "windll"):
        check("service_state is a no-op off Windows", driver.service_state("x") is None)
        return

    probes = ("Schedule", "Dnscache", "EventLog")     # core services, always present
    states = {name: driver.service_state(name) for name in probes}
    readable = [n for n, s in states.items()
                if s is not None and s != driver.NO_ACCESS]
    check("a real Windows service reports its state instead of reading as absent",
          readable, f"({states})")
    check("a service that truly does not exist is still None",
          driver.service_state("BeanNetworkTesterNoSuchService") is None)


def test_advapi_and_status_type_are_built_once():
    """``installed_drivers()`` asks about three names; rebuilding the binding and
    re-assigning six sets of prototypes each time is pure waste."""
    if not hasattr(ctypes, "windll"):
        return
    check("the advapi32 binding is cached", driver._advapi() is driver._advapi())
    check("the SERVICE_STATUS type is cached",
          driver._status_type() is driver._status_type())


def test_doctor_says_it_could_not_look_rather_than_not_loaded(monkeypatch):
    """"I was not allowed to check" must never print as a clean bill of health."""
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "installed_drivers",
                        lambda: {"WinDivert": driver.NO_ACCESS})
    _, checks = driver.doctor()
    row = next(c for c in checks if c[0] == "windivert driver")
    check("doctor: an unreadable service is a warning", row[1] == "warn", f"({row})")
    check("doctor: it says the state could not be read",
          "would not report" in row[2], f"({row})")


def test_doctor_does_not_call_a_machine_healthy_while_nothing_can_start(monkeypatch):
    """"stop pending" was the one state that read as "ok".

    It is also the state in which every WinDivertOpen on the machine fails with 433
    (measured 2026-08-04), i.e. the exact moment somebody runs --doctor to find out
    why nothing starts. Reporting "ok" there sent them looking somewhere else.
    """
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "installed_drivers", lambda: {"WinDivert": "stop pending"})
    _, checks = driver.doctor()
    row = next(c for c in checks if c[0] == "windivert driver")
    check("doctor: a driver mid-unload is a warning", row[1] == "warn", f"({row})")
    check("doctor: and it names the failure the user is about to hit",
          "433" in row[2], f"({row})")


def test_doctor_still_calls_a_clean_machine_not_loaded(monkeypatch):
    """The other direction: no driver must not start warning people for nothing."""
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "installed_drivers", lambda: {})
    _, checks = driver.doctor()
    row = next(c for c in checks if c[0] == "windivert driver")
    check("doctor: nothing installed stays a clean 'ok'",
          row[1] == "ok" and "not loaded" in row[2], f"({row})")


def test_release_on_exit_never_raises_and_is_a_noop_without_a_driver():
    """release_on_exit must be crash-proof: it runs on the way out of every CLI
    run, and a fault there (the access violation) would take the process down
    AFTER a successful session. With no driver marked used, it does nothing.
    """
    driver._DRIVER_USED[0] = False
    result = driver.release_on_exit(log=lambda *_: None)
    check("release_on_exit is a no-op when no driver was used", result == [])


def test_release_on_exit_swallows_a_cleanup_fault(monkeypatch):
    """Even if cleanup blows up, exit must not crash (crashlog.quiet catches it).

    ``_drop_use_marker`` is faked out, and that is not tidiness: it opens a REAL
    process-wide named mutex, so with any BeanNetworkTester session live anywhere
    on the machine this test took the stand-down path and never reached the fault
    it exists to exercise. It failed for that reason on this machine, on a commit
    that predates the change being tested - a test that reads global state is a
    test that answers a different question depending on the day.
    """
    driver._DRIVER_USED[0] = True
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "_drop_use_marker", lambda: False)

    def boom(**_kwargs):
        raise RuntimeError("SCM exploded")

    monkeypatch.setattr(driver, "cleanup_driver", boom)
    # Must return without raising; the fault is recorded, not propagated.
    result = driver.release_on_exit(log=lambda *_: None)
    check("a cleanup fault does not crash the exit path", result == [])
    check("the driver-used flag is cleared even on fault",
          driver._DRIVER_USED[0] is False)


# --- stop_and_remove: the STOP + DELETE path, driven through a fake advapi ---- #
#
# stop_and_remove runs on the way out of every real-capture session
# (release_on_exit) and it STOPS and DELETES a Windows service, so it must never be
# exercised for the first time on a user's machine. It is pure Service-Manager glue,
# so a fake advapi covers every branch here - no admin, no real driver, and
# identically on the Linux CI (is_windows is forced True). The one thing the fake
# cannot stand in for - the 64-bit HANDLE prototypes - is what
# test_advapi_declares_pointer_sized_prototypes pins on the real thing.


class _FakeStatus(ctypes.Structure):
    # A real ctypes.Structure (not wintypes, so it also builds on Linux) so that
    # ``ctypes.byref(status)`` inside stop_and_remove has something valid to point at.
    _fields_ = [("dwCurrentState", ctypes.c_uint)]


class _FakeAdvapi:
    """Records the Service-Manager calls stop_and_remove makes, and returns whatever
    handles / results the test asked for. A 0 handle means the OS refused."""

    def __init__(self, scm=1, service=1, deleted=True, stop_state=1, stop_error=None,
                 delete_error=None):
        self.scm = scm
        self.service = service
        self.deleted = deleted
        # What ControlService(STOP) writes into the status (1 = stopped), and the
        # error it fails with (None = it succeeds). Windows fills the status on
        # success and for 1061 / 1062 only.
        self.stop_state, self.stop_error = stop_state, stop_error
        self.delete_error = delete_error
        self.last_error = 0             # what ctypes.get_last_error answers (_fake_scm)
        self.calls = []

    def OpenSCManagerW(self, machine, database, access):
        self.calls.append(("OpenSCManagerW", access))
        return self.scm

    def OpenServiceW(self, manager, name, access):
        self.calls.append(("OpenServiceW", name, access))
        return self.service

    def QueryServiceStatus(self, handle, buf):
        return True

    def ControlService(self, handle, control, buf):
        self.calls.append(("ControlService", control))
        if self.stop_error in (None, 1061, 1062):
            buf._obj.dwCurrentState = self.stop_state
        if self.stop_error is None:
            return True
        self.last_error = self.stop_error
        return False

    def DeleteService(self, handle):
        self.calls.append(("DeleteService",))
        if not self.deleted and self.delete_error is not None:
            self.last_error = self.delete_error
        return self.deleted

    def CloseServiceHandle(self, handle):
        self.calls.append(("CloseServiceHandle",))
        return True


def _fake_scm(monkeypatch, fake, last_error=0):
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "_advapi", lambda: fake)
    monkeypatch.setattr(driver, "_status_type", lambda: _FakeStatus)
    # ctypes.get_last_error is Windows-only (POSIX ctypes has get_errno instead), so
    # on the Linux CI the attribute does not exist to replace. raising=False CREATES
    # it for the duration of the test - which is exactly right, since we are forcing
    # the Windows-only stop_and_remove path to run on every platform. monkeypatch
    # removes it again on teardown.
    fake.last_error = last_error
    monkeypatch.setattr(ctypes, "get_last_error", lambda: fake.last_error, raising=False)


def test_stop_and_remove_stops_then_deletes_and_closes_every_handle(monkeypatch):
    fake = _FakeAdvapi(scm=1, service=42, deleted=True)
    _fake_scm(monkeypatch, fake)
    result = driver.stop_and_remove("WinDivert")
    check("a service that stops and deletes reports both",
          result == "WinDivert: stopped and removed", f"({result})")
    ops = [c[0] for c in fake.calls]
    check("it issues a STOP before the DELETE",
          "ControlService" in ops and "DeleteService" in ops
          and ops.index("ControlService") < ops.index("DeleteService"), f"({ops})")
    check("both the service and the manager handle are closed",
          ops.count("CloseServiceHandle") == 2, f"({ops})")


def test_stop_and_remove_reports_a_removal_that_would_not_take(monkeypatch):
    fake = _FakeAdvapi(scm=1, service=42, deleted=False)
    _fake_scm(monkeypatch, fake, last_error=1234)
    result = driver.stop_and_remove("WinDivert")
    check("a service that stops but will not delete says so, with the code",
          "stopped (removal failed, Windows error 1234)" in result, f"({result})")


def test_a_removal_windivert_already_scheduled_is_not_reported_as_a_failure(monkeypatch):
    """1072 is what a HEALTHY single-instance exit returns.

    WinDivert marks its own service for deletion when it installs it, so ours can
    only ever come second - MEASURED 2026-08-04: DeleteService returns 1072 three
    times running while the service goes on to disappear by itself. The line the
    user sees on every close therefore called a success "removal failed - it may be
    in use", which is also the sentence they would search for when a start later
    failed for a completely different reason.
    """
    fake = _FakeAdvapi(scm=1, service=42, deleted=False)
    _fake_scm(monkeypatch, fake, last_error=driver._ERROR_SERVICE_MARKED_FOR_DELETE)
    result = driver.stop_and_remove("WinDivert")
    check("an already-scheduled removal reads as the normal path",
          result == "WinDivert: stopped (removal was already scheduled)", f"({result})")
    check("and it does not say anything failed", "fail" not in result, f"({result})")


def test_stop_and_remove_without_a_manager_asks_for_administrator(monkeypatch):
    fake = _FakeAdvapi(scm=0)
    _fake_scm(monkeypatch, fake)
    result = driver.stop_and_remove("WinDivert")
    check("no Service-Manager handle points at the admin requirement",
          "Administrator required" in result, f"({result})")


def test_stop_and_remove_explains_access_denied(monkeypatch):
    fake = _FakeAdvapi(scm=1, service=0)
    _fake_scm(monkeypatch, fake, last_error=driver._ERROR_ACCESS_DENIED)
    result = driver.stop_and_remove("WinDivert")
    check("access denied is explained, not disguised as 'not installed'",
          "access denied" in result, f"({result})")


def test_stop_and_remove_reads_a_missing_service_as_not_installed(monkeypatch):
    fake = _FakeAdvapi(scm=1, service=0)
    _fake_scm(monkeypatch, fake, last_error=driver._ERROR_SERVICE_DOES_NOT_EXIST)
    result = driver.stop_and_remove("WinDivert")
    check("a genuinely absent service reads as not installed",
          result == "WinDivert: not installed", f"({result})")


def test_stop_and_remove_surfaces_an_unexpected_open_error(monkeypatch):
    fake = _FakeAdvapi(scm=1, service=0)
    _fake_scm(monkeypatch, fake, last_error=1234)
    result = driver.stop_and_remove("WinDivert")
    check("an unexpected Windows error is surfaced with its code",
          "Windows error 1234" in result, f"({result})")


def test_a_stop_that_did_not_happen_is_not_reported_as_stopped(monkeypatch):
    """External review P2-22, reproduced: the result of ControlService was thrown
    away, and every line began "stopped" - also for a driver still unloading, whose
    stop Windows refused with 1061, and for an access denied. MEASURED 2026-10-01 on
    a real machine: `--cleanup-driver` while another instance held the driver said
    "WinDivert: stopped (removal was already scheduled)" and `sc query WinDivert`
    said STOP_PENDING. The line now says what the service did, read back from the
    status ControlService fills in (on success and for 1061 / 1062 only)."""
    pending = "stop pending, it unloads when the last program using it closes"
    cases = [
        # (stop_error, stop_state, deleted, delete_error, expected line)
        (None, 3, False, 1072, f"WinDivert: {pending} (removal was already scheduled)"),
        (1061, 3, False, 1072, f"WinDivert: {pending} (removal was already scheduled)"),
        (1061, 3, True, None, f"WinDivert: {pending} (marked for removal)"),
        (1062, 1, True, None, "WinDivert: was not running (removed)"),
        (1061, 1, False, 1072, "WinDivert: was not running (removal was already scheduled)"),
        (5, 0, False, 5, "WinDivert: NOT stopped, access denied "
                         "(removal failed, Windows error 5)"),
        (1051, 0, False, 1072, "WinDivert: NOT stopped, Windows error 1051 "
                               "(removal was already scheduled)"),
        (None, 4, True, None, "WinDivert: NOT stopped, the service is running "
                              "(marked for removal)"),
    ]
    for stop_error, stop_state, deleted, delete_error, want in cases:
        fake = _FakeAdvapi(scm=1, service=42, deleted=deleted, stop_state=stop_state,
                           stop_error=stop_error, delete_error=delete_error)
        _fake_scm(monkeypatch, fake)
        result = driver.stop_and_remove("WinDivert")
        check(f"STOP error {stop_error}, state {stop_state}: said as it happened",
              result == want, f"({result!r})")


def test_stop_and_remove_is_a_noop_off_windows(monkeypatch):
    monkeypatch.setattr(driver, "is_windows", lambda: False)
    result = driver.stop_and_remove("WinDivert")
    check("off Windows there is nothing to remove",
          result == "WinDivert: not Windows, nothing to do", f"({result})")


# --- cleanup_driver: the --cleanup-driver / release_on_exit orchestration ----- #
def test_cleanup_driver_stops_every_installed_service(monkeypatch):
    """Same real-mutex trap as test_release_on_exit_swallows_a_cleanup_fault: with
    a session live anywhere on the machine, cleanup prepends its "another instance
    is using the driver" warning and the per-service assertion fails on a machine
    state that has nothing to do with the code."""
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "is_admin", lambda: True)
    monkeypatch.setattr(driver, "_another_instance_holds_the_driver", lambda: False)
    monkeypatch.setattr(driver, "installed_drivers",
                        lambda: {"WinDivert": "running", "WinDivert1.4": "stopped"})
    visited = []
    monkeypatch.setattr(driver, "stop_and_remove",
                        lambda name: (visited.append(name),
                                      f"{name}: stopped and removed")[1])
    monkeypatch.setattr(driver, "stale_temp_dirs", lambda: [])
    lines = driver.cleanup_driver()
    check("cleanup visits every installed service",
          visited == ["WinDivert", "WinDivert1.4"], f"({visited})")
    check("cleanup reports a line per service",
          [l for l in lines if "stopped and removed" in l] == lines, f"({lines})")


def test_cleanup_driver_surfaces_stale_temp_directories(monkeypatch):
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "is_admin", lambda: True)
    monkeypatch.setattr(driver, "installed_drivers", lambda: {"WinDivert": "running"})
    monkeypatch.setattr(driver, "stop_and_remove",
                        lambda name: f"{name}: stopped and removed")
    monkeypatch.setattr(driver, "stale_temp_dirs", lambda: [r"C:\Temp\_MEI123"])
    lines = driver.cleanup_driver()
    check("a leftover onefile temp dir is surfaced",
          any("_MEI123" in l for l in lines), f"({lines})")


def test_cleanup_driver_refuses_without_administrator(monkeypatch):
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "is_admin", lambda: False)
    lines = driver.cleanup_driver()
    check("cleanup without admin explains why it cannot",
          any("Administrator" in l for l in lines), f"({lines})")


def test_cleanup_driver_with_nothing_installed_says_so(monkeypatch):
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "is_admin", lambda: True)
    monkeypatch.setattr(driver, "installed_drivers", lambda: {})
    lines = driver.cleanup_driver()
    check("nothing installed reports nothing to clean up",
          any("nothing to clean up" in l for l in lines), f"({lines})")


# --- the exit path must not stop a driver somebody else is using -------------- #
def test_the_exit_path_stands_down_when_another_instance_is_using_the_driver(monkeypatch):
    """The bug: our own cleanup broke our own other window.

    The WinDivert service is machine-wide. MEASURED 2026-08-04 (two processes, the
    filter `false`): with instance A holding a handle, instance B exiting left the
    service in "stop pending" and every open on the machine failed with 433 until A
    closed. Standing down costs nothing - A's handle keeps the driver loaded, so
    the stop could not have freed the .sys file anyway.
    """
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "_drop_use_marker", lambda: True)
    cleaned = []
    monkeypatch.setattr(driver, "cleanup_driver", lambda: cleaned.append(1) or [])
    driver.mark_driver_used()
    lines = driver.release_on_exit()
    check("the driver is left alone for the other instance", not cleaned, f"({cleaned})")
    check("...and the log says why, instead of going quiet",
          any("still using" in line for line in lines), f"({lines})")


def test_the_last_instance_out_still_unloads_the_driver(monkeypatch):
    """The other half, and the one convention 22 is about: nobody else is left, so
    the .sys file has to be released or the program's own folder stays undeletable."""
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "_drop_use_marker", lambda: False)
    asked = []
    monkeypatch.setattr(driver, "cleanup_driver",
                        lambda **kw: asked.append(kw) or ["WinDivert: stopped and removed"])
    driver.mark_driver_used()
    lines = driver.release_on_exit()
    check("the last one out unloads the driver",
          lines == ["WinDivert: stopped and removed"], f"({lines})")
    check("as the exit path, not as a cleanup somebody asked for",
          asked == [{"on_exit": True}], f"({asked})")


def _exit_path_stand_ins(monkeypatch, installed, other=False):
    """``release_on_exit`` down to ``stop_and_remove``; returns the names it stopped."""
    stopped = []
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "is_admin", lambda: True)
    monkeypatch.setattr(driver, "_drop_use_marker", lambda: False)
    monkeypatch.setattr(driver, "_another_instance_holds_the_driver", lambda: other)
    monkeypatch.setattr(driver, "installed_drivers", lambda: dict(installed))
    monkeypatch.setattr(driver, "stale_temp_dirs", lambda: [])
    monkeypatch.setattr(driver, "stop_and_remove",
                        lambda name: stopped.append(name) or f"{name}: stopped and removed")
    driver.mark_driver_used()
    return stopped


def test_the_exit_path_leaves_another_programs_windivert_service_alone(monkeypatch):
    """External review P2-23, reproduced: every exit stopped and removed every
    WinDivert service it knew by name. This build ships WinDivert 2.2, whose service
    is "WinDivert", so a running WinDivert1.4 or 1.1 belongs to another program -
    and closing this tool stopped it. The exit path touches its own service only;
    ``--cleanup-driver`` and the Tools tab still clean up every name."""
    stopped = _exit_path_stand_ins(monkeypatch, {"WinDivert1.4": "running"})
    lines = driver.release_on_exit()
    check("another program's service is not stopped", stopped == [], f"({stopped})")
    check("and the line does not claim that none is installed",
          lines == ["The WinDivert service is not installed - nothing to unload."],
          f"({lines})")

    stopped = _exit_path_stand_ins(
        monkeypatch, {"WinDivert": "running", "WinDivert1.1": "running"})
    driver.release_on_exit()
    check("its own service is still unloaded", stopped == ["WinDivert"], f"({stopped})")


def test_the_exit_path_stands_down_for_an_instance_that_started_meanwhile(monkeypatch):
    """External review P2-23, reproduced: ``release_on_exit`` asks whether another
    instance is using the driver, and the cleanup asks again a few service-manager
    calls later. An instance that started in between was found by the second look
    and got a WARNING in a log nobody reads - and its driver stopped under it, which
    fails every open on the machine with 433 until it closes. Nobody asked for this
    cleanup, so it stands down; the explicit ones still warn and go on."""
    stopped = _exit_path_stand_ins(monkeypatch, {"WinDivert": "running"}, other=True)
    lines = driver.release_on_exit()
    check("the new instance keeps its driver", stopped == [], f"({stopped})")
    check("and the log says why", lines == [driver._STAND_DOWN], f"({lines})")

    lines = driver.cleanup_driver()
    check("--cleanup-driver still warns and goes on",
          "WARNING" in lines[0] and "WinDivert" in stopped, f"({lines}, {stopped})")
    check("and the run no longer claims to hold a driver",
          driver.driver_used() is False)


def test_an_assistants_cleanup_stands_down_for_another_instance(monkeypatch):
    """An AI assistant's clean_up_driver (``yield_to_others``) is asked by a model, not
    by the person at the keyboard who can see what else runs: an instance that took
    the driver after its first look keeps it, as on the way out."""
    stopped = _exit_path_stand_ins(monkeypatch, {"WinDivert": "running"}, other=True)
    lines = driver.cleanup_driver(yield_to_others=True)
    check("the other instance keeps its driver", stopped == [], f"({stopped})")
    check("and the answer says why", lines == [driver._STAND_DOWN], f"({lines})")

    stopped = _exit_path_stand_ins(monkeypatch, {"WinDivert": "running"})
    lines = driver.cleanup_driver(yield_to_others=True)
    check("canary: with nobody else on it, it cleans up", stopped == ["WinDivert"],
          f"({lines}, {stopped})")


class _MarkerKernel:
    """kernel32's mutex calls. ``others`` are the marker names another process
    holds right now; ``open`` is every handle handed out and not closed yet."""

    def __init__(self):
        self.others = set()
        self.open = set()
        self._next = 100

    def _handle(self):
        self._next += 1
        self.open.add(self._next)
        return self._next

    def CreateMutexW(self, _attributes, _owned, _name):
        return self._handle()

    def OpenMutexW(self, _access, _inherit, name):
        return self._handle() if name in self.others else 0

    def CloseHandle(self, handle):
        self.open.discard(handle)
        return 1


def test_an_instance_on_the_session_local_marker_is_seen_too(monkeypatch):
    """Review of #238, reproduced: the marker falls back to a session-local name
    when the global one is refused, and the two live in separate namespaces. The
    second look on the way out asked for the global name only, so an instance that
    started in between with the other name had its driver stopped under it, and
    ``--cleanup-driver`` did not warn about it."""
    kernel, stopped = _MarkerKernel(), []
    session_local = driver._USE_MARKER_NAMES[1]
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "is_admin", lambda: True)
    monkeypatch.setattr(driver, "_kernel32", lambda: kernel)
    monkeypatch.setattr(driver, "_USE_MARKER", [None])
    monkeypatch.setattr(driver, "stale_temp_dirs", lambda: [])
    monkeypatch.setattr(driver, "stop_and_remove",
                        lambda name: stopped.append(name) or f"{name}: stopped and removed")

    def another_copy_starts_meanwhile():         # between the first look and the second
        kernel.others.add(session_local)
        return {"WinDivert": "running"}

    monkeypatch.setattr(driver, "installed_drivers", another_copy_starts_meanwhile)
    driver.mark_driver_used()
    lines = driver.release_on_exit()
    check("the exit path leaves the new instance its driver", stopped == [], f"({stopped})")
    check("and says why", lines == [driver._STAND_DOWN], f"({lines})")
    check("every probe handle is closed again, ours too", kernel.open == set(),
          f"({kernel.open})")

    lines = driver.cleanup_driver()
    check("--cleanup-driver warns about it", "WARNING" in lines[0], f"({lines})")

    driver._take_use_marker()
    check("and the first look sees it as well, whichever name ours has",
          driver._drop_use_marker() is True)
    check("still nothing left open", kernel.open == set(), f"({kernel.open})")


def test_a_driver_that_could_not_be_stopped_comes_with_what_to_do(monkeypatch):
    """Review of #238: "NOT stopped, access denied" said what happened and left the
    person there. One more line says the thing that is left to do and true of
    every such case. A cleanup where every STOP happened does not get it."""
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "is_admin", lambda: True)
    monkeypatch.setattr(driver, "_another_instance_holds_the_driver", lambda: False)
    monkeypatch.setattr(driver, "installed_drivers",
                        lambda: {"WinDivert": "running", "WinDivert1.4": "stopped"})
    monkeypatch.setattr(driver, "stale_temp_dirs", lambda: [])
    results = {"WinDivert": "WinDivert: NOT stopped, access denied (removal failed, "
                            "Windows error 5)",
               "WinDivert1.4": "WinDivert1.4: was not running (removed)"}
    monkeypatch.setattr(driver, "stop_and_remove", lambda name: results[name])
    lines = driver.cleanup_driver()
    check("the lines per service, then what to do",
          lines == [results["WinDivert"], results["WinDivert1.4"],
                    driver._UNLOADED_AT_RESTART], f"({lines})")

    results["WinDivert"] = "WinDivert: stopped and removed"
    lines = driver.cleanup_driver()
    check("nothing to do when every service stopped",
          driver._UNLOADED_AT_RESTART not in lines, f"({lines})")


def test_cleanup_driver_warns_before_interrupting_another_instance(monkeypatch):
    """`--cleanup-driver` is typed on purpose, so it still runs - but the person
    typing it deserves to know whose session they are about to end."""
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "is_admin", lambda: True)
    monkeypatch.setattr(driver, "installed_drivers", lambda: {"WinDivert": "running"})
    monkeypatch.setattr(driver, "stop_and_remove", lambda name: f"{name}: stopped and removed")
    monkeypatch.setattr(driver, "stale_temp_dirs", lambda: [])
    monkeypatch.setattr(driver, "_another_instance_holds_the_driver", lambda: True)
    lines = driver.cleanup_driver()
    check("the warning comes first, before the work it describes",
          "WARNING" in lines[0], f"({lines})")
    check("and the cleanup still happens, because it was asked for",
          any("stopped and removed" in line for line in lines), f"({lines})")


def test_a_window_lets_its_own_marker_go_before_asking_about_others(monkeypatch):
    """The Tools tab cleans up from a process that may hold the marker since its
    last session. `_another_instance_holds_the_driver` answers False for such a
    process whoever else is there, so the warning above would never fire from a
    window: `release_own` drops ours and asks the question the way
    `release_on_exit` does."""
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "is_admin", lambda: True)
    monkeypatch.setattr(driver, "installed_drivers", lambda: {"WinDivert": "running"})
    monkeypatch.setattr(driver, "stop_and_remove", lambda name: f"{name}: stopped and removed")
    monkeypatch.setattr(driver, "stale_temp_dirs", lambda: [])

    def read_only_question():
        raise AssertionError("the read-only question is blind from a process holding a marker")

    monkeypatch.setattr(driver, "_another_instance_holds_the_driver", read_only_question)
    dropped = []
    monkeypatch.setattr(driver, "_drop_use_marker", lambda: dropped.append(1) or True)
    lines = driver.cleanup_driver(release_own=True)
    check("our marker is let go first", dropped == [1], f"({dropped})")
    check("and another instance is warned about", "WARNING" in lines[0], f"({lines})")

    monkeypatch.setattr(driver, "_drop_use_marker", lambda: False)
    lines = driver.cleanup_driver(release_own=True)
    check("nobody else: no warning", not any("WARNING" in line for line in lines),
          f"({lines})")


def test_the_use_marker_is_a_noop_off_windows(monkeypatch):
    """Linux CI runs every one of these paths; none of them may reach for ctypes."""
    monkeypatch.setattr(driver, "is_windows", lambda: False)
    driver._USE_MARKER[0] = None
    driver._take_use_marker()
    check("nothing is taken off Windows", driver._USE_MARKER[0] is None)
    check("and nobody is reported as holding it", driver._drop_use_marker() is False)
    check("...including the read-only question",
          driver._another_instance_holds_the_driver() is False)


# --- the claim: a window's cleanup and a START never interleave ----------------- #
def _claim_is_held():
    """Can ANOTHER thread take the driver claim right now? Asked from a second thread
    because an RLock always lets its own holder in - asked from the caller's thread,
    the answer would be yes whatever the code under test did."""
    taken = []

    def attempt():
        got = driver._CLAIM.acquire(blocking=False)
        if got:
            driver._CLAIM.release()
        taken.append(got)

    probe = threading.Thread(target=attempt)
    probe.start()
    probe.join()
    return not taken[0]


def _cleanup_stand_ins(monkeypatch, stopped):
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "is_admin", lambda: True)
    monkeypatch.setattr(driver, "installed_drivers", lambda: {"WinDivert": "running"})
    monkeypatch.setattr(driver, "stale_temp_dirs", lambda: [])
    monkeypatch.setattr(driver, "stop_and_remove",
                        lambda name: stopped.append((name, _claim_is_held()))
                        or f"{name}: stopped and removed")


def test_a_window_cleanup_and_a_start_hold_one_claim(monkeypatch):
    """The Tools tab cleans up on a worker while START opens the driver on another.
    A cleanup that ran between a start's marker and its handle would stop the
    driver under the new session and take its marker away - so the cleanup, the
    start's count-and-marker, and each marker step hold the same claim."""
    stopped = []
    _cleanup_stand_ins(monkeypatch, stopped)
    monkeypatch.setattr(driver, "_drop_use_marker", lambda: False)
    driver.cleanup_driver(release_own=True, opens_seen=driver.opens())
    check("the cleanup holds the claim while it stops the driver",
          stopped == [("WinDivert", True)], f"({stopped})")

    # a start: counted and marked under the claim, BEFORE its handle opens
    marked = []
    monkeypatch.setattr(driver, "_take_use_marker", lambda: marked.append(_claim_is_held()))
    before = driver.opens()
    driver.mark_driver_used()
    check("a start takes its marker under the claim", marked == [True], f"({marked})")
    check("and is counted", driver.opens() == before + 1, f"({driver.opens()}, {before})")


def test_no_test_hands_its_driver_state_to_the_next(monkeypatch):
    """The test above, and every other one that calls ``mark_driver_used``, adds to
    a count and raises a flag the whole process shares. Left behind, both reach the
    next test: one expecting a count of its own is green alone and red after a
    neighbour. conftest resets them after every test through this call."""
    monkeypatch.setattr(driver, "_USE_MARKER", [None])
    monkeypatch.setattr(driver, "_DRIVER_USED", [True])
    monkeypatch.setattr(driver, "_OPENS", [3])
    forget_the_driver_state()
    check("the open count starts from nothing again", driver.opens() == 0,
          f"({driver.opens()})")
    check("and no driver is claimed any more", driver.driver_used() is False)


def test_each_marker_step_is_one_step(monkeypatch):
    """Taking and dropping the marker are each a read and a write. Two threads can
    drop it - a window's cleanup and the exit path - and if both read the handle
    before either cleared it, the second CloseHandle would close whatever Windows
    has handed that number to since."""
    class Api:
        def __init__(self):
            self.held = []

        def CreateMutexW(self, *_args):
            self.held.append(("create", _claim_is_held()))
            return 7

        def CloseHandle(self, _handle):
            self.held.append(("close", _claim_is_held()))
            return 1

        def OpenMutexW(self, *_args):
            return 0

    api = Api()
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "_kernel32", lambda: api)
    monkeypatch.setattr(driver, "_USE_MARKER", [None])
    driver._take_use_marker()
    check("taken", driver._USE_MARKER[0] == (7, driver._USE_MARKER_NAMES[0]),
          f"({driver._USE_MARKER[0]})")
    check("nobody else is holding it", driver._drop_use_marker() is False)
    check("both steps ran under the claim",
          api.held == [("create", True), ("close", True)], f"({api.held})")
    check("and ours is gone", driver._USE_MARKER[0] is None)


def test_a_cleanup_asked_for_before_a_start_stands_down_for_it(monkeypatch):
    """The yes is on the UI thread, the work runs later on a worker, and a START
    pressed in between can reach the claim first. The count read at the yes tells:
    a divert opened since then is a session this cleanup would stop."""
    stopped, dropped = [], []
    _cleanup_stand_ins(monkeypatch, stopped)
    monkeypatch.setattr(driver, "_drop_use_marker", lambda: dropped.append(1) or False)
    monkeypatch.setattr(driver, "_OPENS", [4])
    lines = driver.cleanup_driver(release_own=True, opens_seen=3)
    check("nothing is stopped under the new session", stopped == [], f"({stopped})")
    check("its marker stays where it is", dropped == [], f"({dropped})")
    check("and the person is told why and what to do",
          len(lines) == 1 and "nothing was unloaded" in lines[0]
          and "Clean up again" in lines[0], f"({lines})")

    lines = driver.cleanup_driver(release_own=True, opens_seen=4)
    check("nothing opened since the yes: the cleanup runs",
          [name for name, _held in stopped] == ["WinDivert"] and dropped == [1], f"({lines})")
    # the command line asks nothing of the kind, whatever the count says
    monkeypatch.setattr(driver, "_another_instance_holds_the_driver", lambda: False)
    lines = driver.cleanup_driver()
    check("--cleanup-driver is not held to a count",
          any("stopped and removed" in line for line in lines), f"({lines})")


# --- a start right after another session ended (WinError 1058) ------------------ #
class _StoppingAdvapi(_FakeAdvapi):
    """The driver answers the STOP with "stop pending" and stops a few reads later."""

    def __init__(self, reads):
        super().__init__(service=42, deleted=False, delete_error=1072, stop_state=3)
        self.reads = reads

    def QueryServiceStatus(self, handle, buf):
        self.calls.append(("QueryServiceStatus",))
        self.reads -= 1
        buf._obj.dwCurrentState = 1 if self.reads <= 0 else 3
        return True


def test_an_exit_keeps_its_handle_until_the_driver_stopped(monkeypatch):
    """MEASURED 2026-12-22 (Server 2025): every start that failed with 1058 came after an
    exit that closed the service handle on "stop pending". Nobody else held the driver, it
    was milliseconds away from stopping, and the record left behind blocked the next start."""
    fake = _StoppingAdvapi(reads=3)
    _fake_scm(monkeypatch, fake)
    result = driver.stop_and_remove("WinDivert")
    ops = [call[0] for call in fake.calls]
    check("the line says the driver stopped, not that another program holds it",
          result == "WinDivert: stopped (removal was already scheduled)", f"({result})")
    check("the state was read until it stopped, before any handle was closed",
          ops.count("QueryServiceStatus") == 3
          and "CloseServiceHandle" not in ops[:ops.index("QueryServiceStatus") + 3], f"({ops})")


def test_an_exit_does_not_wait_for_a_driver_another_program_holds(monkeypatch):
    fake = _StoppingAdvapi(reads=10 ** 9)
    _fake_scm(monkeypatch, fake)
    monkeypatch.setattr(driver, "_STOP_WAIT_S", 0.02)
    result = driver.stop_and_remove("WinDivert")
    check("it gives up and says what is true", "stop pending" in result, f"({result})")


def test_which_failed_opens_are_worth_another_try(monkeypatch):
    """1058 is two things: a record nobody cleared yet, which one read of the state
    clears, and a service somebody turned off, which no waiting starts."""
    cases = [
        # (error, what the reads answer, worth another try, reads made)
        (433, [], True, 0),
        (1058, ["stopped", None], True, 2),
        (1072, ["stopped", None], True, 2),
        (1058, ["stop pending", "stop pending"], True, 2),
        (1058, ["stopped", "stopped"], False, 2),
        (5, [], False, 0),
        (87, [], False, 0),
        (None, [], False, 0),
    ]
    for code, answers, want, reads in cases:
        left = list(answers)
        monkeypatch.setattr(driver, "service_state", lambda _name, left=left: left.pop(0))
        got = driver.still_unloading(_OpenError(code))
        check(f"{code} with {answers}", got is want and len(answers) - len(left) == reads,
              f"({got}, {len(answers) - len(left)} reads)")


# --- open_failure_hint: the advice has to fit the failure --------------------- #
class _OpenError(OSError):
    """An OSError carrying a winerror, exactly as pydivert lets one through."""

    def __init__(self, winerror):
        super().__init__("open failed")
        self.winerror = winerror


def test_a_driver_error_is_never_answered_with_the_elevation_advice(monkeypatch):
    """433 from an ELEVATED process is the report this exists for.

    A second instance exiting leaves the shared WinDivert service in "stop
    pending", and every open then fails with 433 until the first handle closes.
    Answering that with "Run as Administrator" - which is what every start failure
    used to get - sends the one user who did everything right to check the one
    thing that was already true.
    """
    monkeypatch.setattr(driver, "is_admin", lambda: True)
    check("433 explains the driver, not the rights",
          driver.open_failure_hint(_OpenError(433), elevated=True)
          == "dialogs.driver_busy")
    check("the elevation advice is kept for the error that means it",
          driver.open_failure_hint(_OpenError(5), elevated=True)
          == "dialogs.run_as_admin")
    check("a rejected filter points at the filter",
          driver.open_failure_hint(_OpenError(87), elevated=True)
          == "dialogs.filter_refused")


def test_a_disabled_service_is_answered_with_the_button_that_clears_it():
    """1058 that outlived the retries: the service is disabled, and START never works again
    in that window until the clean-up. The advice has to name the button as the screen
    does, in every language - a renamed button would send the reader looking."""
    import json
    import os

    key = driver.open_failure_hint(_OpenError(1058), elevated=True)
    check("1058 has advice of its own", key == "dialogs.driver_disabled", f"({key!r})")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for code in LANGS:
        with open(os.path.join(root, "lang", f"{code}.json"), encoding="utf-8") as f:
            texts = json.load(f)
        for name in ("tools.diagnostics.clean", "tools.diagnostics.tab", "app.tabs.tools",
                     "buttons.start"):
            check(f"{code}: the advice names {name} as the screen does",
                  texts[name] in texts[key], f"({texts[name]!r} not in {texts[key]!r})")


def test_an_unrecognised_failure_only_suggests_elevation_when_it_could_help():
    """The fallback is a guess, so it must not be made against the facts."""
    unknown = _OpenError(1234567)
    check("elevated: no advice beats false advice",
          driver.open_failure_hint(unknown, elevated=True) == "")
    check("not elevated: elevation is worth suggesting",
          driver.open_failure_hint(unknown, elevated=False) == "dialogs.run_as_admin")
    check("an exception with no winerror at all is handled",
          driver.open_failure_hint(RuntimeError("boom"), elevated=True) == "")


def test_every_open_failure_hint_is_a_key_both_languages_define():
    """A hint is an i18n KEY. A key only English defines is a Polish window
    showing an English sentence, which is what the shared table exists to stop."""
    import json
    import os

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for code in LANGS:
        with open(os.path.join(root, "lang", f"{code}.json"), encoding="utf-8") as f:
            texts = json.load(f)
        missing = sorted(k for k in driver.OPEN_ERROR_HINTS.values() if k not in texts)
        check(f"lang/{code}.json defines every open-failure hint", not missing,
              f"({missing})")


def test_doctor_says_when_anything_running_as_you_could_replace_the_driver(monkeypatch):
    """The program elevates itself and THEN loads WinDivert.dll from its own folder.

    A folder that can be written without administrator rights therefore turns "code
    as the user" into "code as Administrator", while the UAC prompt shows a signed,
    trusted executable. Measured 2026-08-26: that is the DEFAULT WinGet install for
    this package (portable, user scope, under %LOCALAPPDATA%) and any archive
    unpacked in the profile - not a corner case somebody has to arrange.

    Three answers, and the third is the one worth having a test for: "I could not
    check" must not print as a clean bill of health.
    """
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "is_frozen", lambda: True)
    monkeypatch.setattr(driver, "installed_drivers", lambda: {})
    monkeypatch.setattr(driver, "executable_dir", lambda: "C:" + chr(92) + "somewhere")

    def row_when(admin, writable):
        monkeypatch.setattr(driver, "is_admin", lambda: admin)
        monkeypatch.setattr(driver, "directory_is_writable", lambda _p: writable)
        _, checks = driver.doctor()
        return next(c for c in checks if c[0] == "program folder")

    warn = row_when(admin=False, writable=True)
    check("doctor: a writable program folder is a warning", warn[1] == "warn", f"({warn})")
    check("doctor: and it says what to do about it",
          "--scope machine" in warn[2], f"({warn})")

    fine = row_when(admin=False, writable=False)
    check("doctor: a protected folder passes", fine[1] == "ok", f"({fine})")

    unknown = row_when(admin=False, writable=None)
    check("doctor: a folder that could not be probed is not a pass either",
          unknown[1] == "warn", f"({unknown})")

    elevated = row_when(admin=True, writable=True)
    check("doctor: 'checked while elevated' is not a pass", elevated[1] == "warn",
          f"({elevated})")
    check("doctor: and it says how to get the real answer",
          "WITHOUT administrator" in elevated[2], f"({elevated})")


def test_doctor_does_not_ask_the_question_from_a_source_checkout(monkeypatch):
    """From sources the folder is a checkout its owner writes by definition, and the
    driver comes out of site-packages rather than from next to an exe. A row that is
    trivially true teaches people to skim the report."""
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "is_frozen", lambda: False)
    monkeypatch.setattr(driver, "installed_drivers", lambda: {})
    _, checks = driver.doctor()
    check("doctor: no program-folder row when running from sources",
          not [c for c in checks if c[0] == "program folder"],
          f"({[c[0] for c in checks]})")


def test_doctor_says_when_the_session_clock_is_too_coarse_to_time_an_impairment(monkeypatch):
    """Every packet is stamped and released by ``time.monotonic()``. On Windows,
    CPython before 3.13 read it from a clock that moves in 15.6 ms steps, so a 5 ms
    latency or a fine speed limit came out in whole steps and nothing said so
    (external review P3-10). The row reads what the clock reports, through the same
    call the session's clock answers to."""
    import time
    from types import SimpleNamespace

    def doctor_with(implementation, resolution):
        monkeypatch.setattr(time, "get_clock_info",
                            lambda name: SimpleNamespace(implementation=implementation,
                                                         resolution=resolution))
        _, checks = driver.doctor()
        return next(c for c in checks if c[0] == "clock")

    coarse = doctor_with("GetTickCount64()", 0.015625)
    check("a clock stepping 15.6 ms is a warning", coarse[1] == "warn", f"({coarse})")
    check("that names the step and the way out",
          "15.6 ms" in coarse[2] and "3.13" in coarse[2], f"({coarse[2]!r})")
    fine = doctor_with("QueryPerformanceCounter()", 1e-07)
    check("a microsecond clock is fine", fine[1] == "ok", f"({fine})")
    at_the_line = doctor_with("clock_gettime(CLOCK_MONOTONIC)", driver.CLOCK_FINE_S)
    check("one millisecond is still fine", at_the_line[1] == "ok", f"({at_the_line})")
    monkeypatch.undo()
    real = next(c for c in driver.doctor()[1] if c[0] == "clock")
    check("and this machine's own clock is asked", real[2].startswith(
        time.get_clock_info("monotonic").implementation), f"({real})")


# -- "is pydivert there?" without paying its import (performance review W-D5) -- #
def test_pydivert_available_can_answer_without_importing_it(monkeypatch):
    """``load=False`` is the GUI's startup question: the import was ~97 ms there."""
    imported = []
    real_import, real_find = builtins.__import__, importlib.util.find_spec

    def no_pydivert_import(name, *args, **kwargs):
        if name == "pydivert" or name.startswith("pydivert."):
            imported.append(name)
            raise AssertionError("pydivert was imported")
        return real_import(name, *args, **kwargs)

    monkeypatch.delitem(sys.modules, "pydivert", raising=False)
    monkeypatch.setattr(builtins, "__import__", no_pydivert_import)
    monkeypatch.setattr(importlib.util, "find_spec",
                        lambda name, *a: object() if name == "pydivert" else real_find(name, *a))
    check("installed, and nothing imported", driver.pydivert_available(load=False) is True
          and not imported, f"(imported={imported})")
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None)
    check("not installed", driver.pydivert_available(load=False) is False)
    monkeypatch.setitem(sys.modules, "pydivert", None)
    check("an import blocked on purpose is not there", driver.pydivert_available(load=False) is False)
    monkeypatch.setitem(sys.modules, "pydivert", types.ModuleType("pydivert"))
    check("a module already loaded is there, spec or not",
          driver.pydivert_available(load=False) is True)
    check("and still nothing imported", not imported, f"(imported={imported})")


def test_the_gui_startup_line_does_not_import_pydivert(monkeypatch):
    """The wiring: App's startup check asks ``load=False``, and says what it heard."""
    pytest.importorskip("tkinter")
    from beantester.gui import app as app_module
    from beantester.i18n import T
    asked, lines = [], []
    answer = [True]
    monkeypatch.setattr(app_module.driver, "pydivert_available",
                        lambda load=True: asked.append(load) or answer[0])
    stub = types.SimpleNamespace(log=lines.append, _is_admin=True,
                                 _report_storage_problems=lambda: None)
    app_module.App._check_environment(stub)
    check("asked whether it is installed, not whether it imports", asked == [False],
          f"(asked={asked})")
    check("and said it is ready", T("log.ready") in lines, f"({lines})")
    answer[0] = False
    lines.clear()
    app_module.App._check_environment(stub)
    check("a missing pydivert is still said", T("log.no_pydivert") in lines, f"({lines})")


# -- pydivert 4.0.0 loads a library named by an environment variable ---------- #
# pydivert's name for it, spelled here rather than read from `driver`, so taking
# the line out of driver.py fails these tests on what they measure.
PYDIVERT_LIBRARY_VARIABLE = "PYDIVERT_EBPFDIVERT_LIB"

_DROP_PROBE = """
import os, subprocess, sys
name = sys.argv[1]
print("BEFORE", os.environ.get(name))
import beantester  # noqa: F401
child = subprocess.run([sys.executable, "-c",
                        "import os, sys; print(os.environ.get(sys.argv[1]))", name],
                       capture_output=True, text=True, check=False).stdout.strip()
print("AFTER", os.environ.get(name), child)
"""

_LOAD_PROBE = """
import ctypes, os, sys
dll = sys.argv[1]
kernel32 = ctypes.WinDLL("kernel32")
kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
kernel32.GetModuleHandleW.restype = ctypes.c_void_p
def loaded():
    return bool(kernel32.GetModuleHandleW(os.path.basename(dll)))
before = loaded()
import beantester  # noqa: F401
import pydivert  # noqa: F401
print("LOADED", before, loaded())
"""


def _probe(code, *args, env_value):
    env = dict(os.environ)
    env[PYDIVERT_LIBRARY_VARIABLE] = env_value
    proc = subprocess.run([sys.executable, "-c", code, *args], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=120, check=False)
    return proc.stdout, proc.stderr


def test_importing_the_package_drops_the_variable_pydivert_loads_a_library_from():
    """Gone before anything can import pydivert, and from the process too.

    pydivert 4.0.0 hands ``ctypes.CDLL`` the path this variable names, at import,
    in what is here an elevated process - and a program running as the same user
    without elevation can set it. The child half is what says the variable left
    the PROCESS environment, not just Python's copy of it: a relaunch or any other
    child would otherwise still carry it.
    """
    value = os.path.join(ROOT, "not-a-library.dll")
    out, err = _probe(_DROP_PROBE, PYDIVERT_LIBRARY_VARIABLE, env_value=value)
    check("the probe ran", "AFTER" in out, f"({out[-400:]} {err[-400:]})")
    check("the variable was there before the import (or this proves nothing)",
          f"BEFORE {value}" in out, f"({out!r})")
    check("importing the package dropped it, for this process and its children",
          "AFTER None None" in out, f"({out!r})")


def test_pydivert_imported_after_the_package_loads_no_library_the_variable_names():
    """The end-to-end half: the import pydivert really does, with a real DLL named.

    A harmless Windows DLL that a plain Python process never loads stands in for a
    planted one. MEASURED 2026-10-20 without the line in driver.py: pydivert 4.0.0
    loaded it, 3.1.3 did not.
    """
    if not hasattr(ctypes, "windll"):
        pytest.skip("Windows only: GetModuleHandleW and pydivert")
    pytest.importorskip("pydivert")
    dll = os.path.join(os.environ.get("SystemRoot", ""), "System32", "msvfw32.dll")
    if not os.path.isfile(dll):
        pytest.skip("no msvfw32.dll on this machine to name")
    out, err = _probe(_LOAD_PROBE, dll, env_value=dll)
    check("the probe ran", "LOADED" in out, f"({out[-400:]} {err[-400:]})")
    before, after = (out.split("LOADED", 1)[1].split() + ["?", "?"])[:2]
    check("the DLL was not loaded before the import (or this proves nothing)",
          before == "False", f"({out!r})")
    check("importing pydivert after the package loaded nothing the variable names",
          after == "False", f"({out!r})")
