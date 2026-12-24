"""The bottom strip of the window: START/STOP and the other buttons, and the message log.

It is packed BEFORE the notebook, against the bottom edge, so the notebook can never take its
space. It used to share a ttk.PanedWindow with the notebook: whenever a page changed its
requested height (switching tabs, expanding a section) the sash was pushed down and the bottom
pane collapsed to zero - START, "Apply changes" and the log simply vanished. ttk.Panedwindow
has no per-pane minsize, so there is no safe way to hold it back.
"""
import tkinter as tk
from tkinter import ttk

from ..i18n import T
from . import session_feedback
from .theme import size, space, style_text_box
from .tooltip import add_tooltip

LOG_LINES = 6                      # height of the log strip, in text lines
# ...and in a low window (``theme.SIZE``, "low_window"). The page above gets the difference:
# at 1000x678 with Linux fonts a table of the Tools tab had one row or none (measured
# 2026-12-24).
SHORT_LOG_LINES = 3


def log_lines(app):
    """How many lines the log shows at the window's height."""
    height = app.root.winfo_height()
    return SHORT_LOG_LINES if size("unlaid") < height < size("low_window") else LOG_LINES


def fit(app):
    """Follow the window's height (the root's own <Configure> handler calls it). A log
    that showed its last line goes on showing it."""
    box, lines = app.log_box, log_lines(app)
    if box is not None and str(box.cget("height")) != str(lines):
        at_the_end = box.yview()[1] >= 1.0
        box.config(height=lines)
        if at_the_end:
            box.see("end")


def build(app):
    """The strip of a fresh build. Returns the log's Text widget, which the App hands to
    its ``LogView`` once everything else stands."""
    bottom = ttk.Frame(app.root)
    bottom.pack(side="bottom", fill="x", padx=space("window"), pady=(0, space("page")))

    bar = ttk.Frame(bottom)
    bar.pack(side="top", fill="x", pady=space("button"))
    app.btn_start = ttk.Button(bar, text=T("buttons.start"), style="Accent.TButton",
                               command=app.toggle)
    app.btn_start.pack(side="left")
    add_tooltip(app.btn_start, "tips.start")
    app.btn_apply = ttk.Button(bar, text=T("buttons.apply"),
                               command=lambda: app.apply_if_running(announce=True))
    app.btn_apply.pack(side="left", padx=space("inline"))
    add_tooltip(app.btn_apply, "tips.apply")
    session_feedback.build(app, bar)      # the clock, beside the two buttons
    # Kept on the App (like btn_start/btn_apply): keymap.ADVERTISED words their
    # tooltips with the person's chord, and the convention-40 guard reads them.
    app.btn_load = ttk.Button(bar, text=T("buttons.load_file"),
                              command=app.load_config_file)
    app.btn_load.pack(side="right")
    app.btn_save = ttk.Button(bar, text=T("buttons.save_file"),
                              command=app.save_config_file)
    app.btn_save.pack(side="right", padx=space("button"))
    add_tooltip(app.btn_load, "tips.load_config")
    add_tooltip(app.btn_save, "tips.save_config")
    # "About" lives HERE, not in the header. The header is where the donate
    # button already gets clipped at 1366x768 (see gui/header.py), and the one
    # window carrying our LGPL notice may not be the one that falls off the
    # edge of a small screen.
    about = ttk.Button(bar, text=T("buttons.about"),
                       command=lambda: app.open_window("about"))
    about.pack(side="right", padx=(0, space("button")))
    add_tooltip(about, "tips.about")

    app.log_wrap = ttk.Frame(bottom)
    app.log_wrap.pack(side="top", fill="x")
    log_sb = ttk.Scrollbar(app.log_wrap, orient="vertical")
    log_sb.pack(side="right", fill="y")
    log_box = tk.Text(app.log_wrap, height=log_lines(app), state="disabled", wrap="word",
                      yscrollcommand=log_sb.set)
    style_text_box(log_box)
    log_box.pack(side="left", fill="both", expand=True)
    log_sb.config(command=log_box.yview)
    return log_box
