"""``tools/ci_windows_package_smoke.py``: its verdict names every way a build's window can fail, and a real
program without a window is not taken for one that opened. The real run is CI's, on the build it made."""
import os
import sys

import pytest
from fakes import ROOT

sys.path.insert(0, os.path.join(ROOT, "tools"))

import ci_windows_package_smoke as smoke  # noqa: E402

GOOD = {"opened": True, "answers": True, "code": 0, "printed": "", "reports": []}


def test_a_window_that_opened_and_closed_passes():
    assert smoke.judge(**GOOD) == []


@pytest.mark.parametrize("wrong, said", [
    ({"opened": False, "code": 1}, "no window"),
    ({"answers": False}, "does not answer"),
    ({"code": None}, "did not end"),
    ({"code": 1}, "ended with 1"),
    ({"printed": "all is well\nqt.qpa.window: something is off\n"}, "qt.qpa.window"),
    ({"printed": "Traceback (most recent call last):\n"}, "Traceback"),
    ({"reports": ["crash-1.txt"]}, "crash-1.txt")])
def test_every_way_to_fail_is_named_alone(wrong, said):
    found = smoke.judge(**{**GOOD, **wrong})
    assert len(found) == 1 and said in found[0], found


@pytest.mark.skipif(sys.platform != "win32", reason="the windows of Windows")
def test_a_program_that_opens_no_window_fails(tmp_path, monkeypatch, capfd):
    """The canary: a real program that starts, says something and ends."""
    monkeypatch.setattr(smoke, "WAIT_S", 5)
    program = os.path.join(os.environ["SystemRoot"], "System32", "whoami.exe")
    assert smoke.main([program]) == 1
    assert "no window" in capfd.readouterr().out


class _NoSuchWindow:
    """What Windows answers about a window that is gone: not hung, and nobody to send a message to."""

    @staticmethod
    def IsHungAppWindow(_window):
        return 0

    @staticmethod
    def PostMessageW(*_message):
        return 0


def test_a_window_that_closed_itself_does_not_pass(tmp_path, monkeypatch):
    """Found in a review: the program ended by itself with 0 while it was given time, and that was a pass."""
    monkeypatch.setattr(smoke, "SETTLE_S", 0)
    monkeypatch.setattr(smoke, "_user32", lambda: (_NoSuchWindow, None))
    ends = {}

    def seen_and_gone(pid):
        ends["child"].wait(120)
        return pid

    class Popen(smoke.subprocess.Popen):
        def __init__(self, _program, **how):
            super().__init__([sys.executable, "-c", "pass"], **how)
            ends["child"] = self

    monkeypatch.setattr(smoke, "window_of", seen_and_gone)
    monkeypatch.setattr(smoke.subprocess, "Popen", Popen)
    opened, answers, code, printed, reports = smoke.start("any", str(tmp_path))
    assert (opened, code, printed, reports) == (True, 0, "", []) and not answers


def test_a_wrong_command_line_is_refused(capsys):
    assert smoke.main([]) == 2 and "usage" in capsys.readouterr().err
