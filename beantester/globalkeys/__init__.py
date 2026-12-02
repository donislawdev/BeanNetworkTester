"""Shortcuts that work while another program - a game - is in front (issue #311).

One shape on every platform. ``backend()`` hands out an object with:

* ``bind(table)`` - ``table`` is ``[(action id, hotkeys.Chord)]``; it REPLACES what
  was bound before (an empty table lets every chord go) and returns one
  ``Registration`` per row, in order;
* ``fired`` - a ``queue.Queue`` of action ids, one per press, filled from the
  backend's own thread: the window drains it on its own (``gui/global_shortcuts.py``),
  because Tk may only be touched from the thread that runs it;
* ``close()`` - lets every chord go and ends the thread.

``None`` where the platform has no backend. The window owns the policy (which
actions, which chords, whether at all); a backend only registers and reports.
"""
import sys

from .common import FAILED, OK, TAKEN, Registration

__all__ = ["FAILED", "OK", "TAKEN", "Registration", "backend"]


def backend(platform=None):
    """The backend for this platform, or ``None``."""
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        from .windows import WindowsHotkeys
        return WindowsHotkeys()
    return None
