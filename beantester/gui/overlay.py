"""The small always-on-top window shown while a session runs (issue #311).

For a person whose eyes are on another program - a game, the browser under test -
and who still has to know that the network is being impaired, and for how much
longer. Off by design (preference ``countdown_window``, owner's decision): a window
that floats over every program is something a person turns on in Settings, not
something they are given. Even then it exists only while a session runs - it is
built at START and destroyed at STOP, so nothing is left on the screen of someone
who has stopped testing. A borderless window above every other one, dragged by any
part of it, opened where it was left (``ui.json`` key ``overlay.pos``).

What it can do is deliberately one-sided: STOP. There is no START here - a start one
click away from a game's crosshair is a start by accident.

It cannot float over a game in exclusive full screen: nothing can, the game owns the
display then. A borderless full-screen window is covered.
"""
import tkinter as tk
from tkinter import ttk

from .. import crashlog
from ..i18n import T
from .scaling import pinned_position
from .theme import space
from .tooltip import _bounds_for

POS_KEY = "overlay.pos"


class Overlay:
    """One window, built hidden and shown once it knows its size."""

    def __init__(self, app):
        self.app = app
        win = tk.Toplevel(app.root)
        win.withdraw()
        with crashlog.quiet("gui.overlay"):
            win.wm_overrideredirect(True)
            win.attributes("-topmost", True)
        self.win = win
        frame = ttk.Frame(win, style="Overlay.TFrame", padding=space("inline"))
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=T("app.status.running"),
                  style="Overlay.Good.TLabel").pack(side="left")
        self.clock = ttk.Label(frame, style="Overlay.Clock.TLabel")
        self.clock.pack(side="left", padx=(space("inline"), 0))
        self.stop = ttk.Button(frame, text=T("buttons.stop"), style="Stop.TButton",
                               command=self._stop)
        self.stop.pack(side="left", padx=(space("inline"), 0))
        # On the window, so a press anywhere on it drags it: its children carry the
        # window in their bindtags.
        win.bind("<ButtonPress-1>", self._press, add="+")
        win.bind("<B1-Motion>", self._drag, add="+")
        win.bind("<ButtonRelease-1>", self._release, add="+")
        self._grip = None
        self._placed = False
        self._shown = None
        self._at = (0, 0)

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def show(self, clock):
        """Show ``clock`` (the bar's text), and be on screen.

        Called four times a second while a session runs; it touches the widget
        only when the words change."""
        if self._placed and self._shown == clock:
            return
        self._shown = clock
        self.clock.config(text=clock)
        if not self._placed:
            self._place()
            self.win.deiconify()
            self._placed = True

    def close(self):
        with crashlog.quiet("gui.overlay"):
            self.win.destroy()

    def _place(self):
        win = self.win
        win.update_idletasks()
        width, height = win.winfo_reqwidth(), win.winfo_reqheight()
        saved = self.app.ui.get(POS_KEY)
        try:
            corner = (int(saved[0]), int(saved[1]))
        except (TypeError, ValueError, IndexError, KeyError, OverflowError):  # Infinity in ui.json
            # no saved place: the monitor the main window is on
            root = self.app.root
            corner = (root.winfo_rootx(), root.winfo_rooty())
        self._move(*pinned_position(saved, width, height, _bounds_for(win, *corner)))

    def _move(self, x, y):
        # Tracked here rather than read back with winfo_x: the window's corner is
        # whatever this module last put it at, and nothing else moves it.
        self._at = (int(x), int(y))
        self.win.geometry(f"+{self._at[0]}+{self._at[1]}")

    def _stop(self):
        if self.app.running:
            self.app.toggle()

    def _press(self, event):
        if event.widget is self.stop:
            return
        self._grip = (event.x_root - self._at[0], event.y_root - self._at[1])

    def _drag(self, event):
        if self._grip is None:
            return
        self._move(event.x_root - self._grip[0], event.y_root - self._grip[1])

    def _release(self, _event):
        if self._grip is None:
            return
        self._grip = None
        self.app.ui.set(POS_KEY, list(self._at))
