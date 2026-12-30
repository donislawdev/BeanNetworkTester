#!/usr/bin/env python3
"""The Windows build opens its window, answers, and closes when a person closes it.

    python tools/ci_windows_package_smoke.py dist/BeanNetworkTester/BeanNetworkTester.exe

Run by CI on the build it just made, and by hand: it needs a desktop, asks for no
administrator rights and touches no settings of the person (a folder of its own). The
command line of the same build is checked beside it, in the workflow. The Linux package
has ``ci_linux_package_smoke.py``.

Why the window has a check of its own: its pages, its look and its toolkit are files a
build can lose while ``--version`` still answers 0. ``window_bundle.py`` compares names,
this opens it.
"""
import ctypes
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ci_linux_package_smoke import NOISE, WINDOW_TITLE                      # noqa: E402

WAIT_S = 60             # a cold disk and a virus scanner reading a new program for the first time
SETTLE_S = 3            # what can wait is done after the window is there
CLOSE_S = 30
WM_CLOSE = 0x10


def judge(opened, answers, code, printed, reports):
    """What is wrong with one start. ``code``: the exit code, None when it did not close.
    ``reports``: the crash reports it left."""
    if not opened:
        return [f"no window named {WINDOW_TITLE!r} in {WAIT_S} s (the program answered {code})"]
    failures = []
    if not answers:
        failures.append("the window does not answer")
    if code is None:
        failures.append(f"the program did not end within {CLOSE_S} s of closing its window")
    elif code != 0:
        failures.append(f"the program ended with {code}, not 0")
    noisy = [line for line in printed.splitlines() if any(word in line for word in NOISE)]
    if noisy:
        failures.append(f"the program printed {len(noisy)} line(s) like {noisy[0]!r}")
    failures += [f"a crash report was written: {name}" for name in reports]
    return failures


def _user32():
    from ctypes import wintypes
    user = ctypes.WinDLL("user32", use_last_error=True)
    each = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = (each, wintypes.LPARAM)
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user.IsWindowVisible.argtypes = user.IsHungAppWindow.argtypes = (wintypes.HWND,)
    user.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    return user, each


def window_of(pid):
    """The visible window of ``pid`` with the program's title, or None."""
    from ctypes import wintypes
    user, each = _user32()
    found = []

    def look(window, _more):
        owner, title = wintypes.DWORD(), ctypes.create_unicode_buffer(200)
        user.GetWindowThreadProcessId(window, ctypes.byref(owner))
        user.GetWindowTextW(window, title, 200)
        if owner.value == pid and user.IsWindowVisible(window) and title.value.startswith(WINDOW_TITLE):
            found.append(window)
        return True

    user.EnumWindows(each(look), 0)
    return found[0] if found else None


def start(program, folder):
    """One start of ``program`` with its files in ``folder``: what ``judge`` wants to know."""
    env = {**os.environ, "BEAN_NO_ELEVATE": "1", "BEAN_DATA_DIR": folder}
    child = subprocess.Popen([program], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace")
    began, window, answers = time.monotonic(), None, False
    while window is None and child.poll() is None and time.monotonic() - began < WAIT_S:
        time.sleep(0.05)
        window = window_of(child.pid)
    if window is not None:
        print(f"a window after {time.monotonic() - began:.1f} s", flush=True)
        time.sleep(SETTLE_S)
        user, _each = _user32()
        # a window that is gone does not count as hung, so the program is asked too
        answers = child.poll() is None and not user.IsHungAppWindow(window)
        user.PostMessageW(window, WM_CLOSE, 0, 0)
    try:
        printed, _ = child.communicate(timeout=CLOSE_S if window is not None else 1)
        code = child.returncode
    except subprocess.TimeoutExpired:
        child.kill()
        printed, _ = child.communicate()
        code = None
    reports = [name for _base, _dirs, files in os.walk(folder) for name in files if "crash" in name.lower()]
    return window is not None, answers, code, printed or "", reports


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: ci_windows_package_smoke.py <the build's executable>", file=sys.stderr)
        return 2
    if sys.platform != "win32":
        print("FAIL: needs Windows")
        return 1
    with tempfile.TemporaryDirectory(prefix="bnt-window-", ignore_cleanup_errors=True) as folder:
        failures = judge(*start(os.path.abspath(argv[0]), folder))
    for failure in failures:
        print("FAIL:", failure)
    print("OK" if not failures else f"{len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
