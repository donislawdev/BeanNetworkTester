"""Dark, in-app replacements for ``tkinter.messagebox`` / ``simpledialog``.

On Windows those two call the native ``MessageBox()``, which means the dialog
is a white system window that no ttk style can reach - and, worse, its buttons
come from the OS, so an English UI still asked "Tak / Nie" on a Polish Windows.
These dialogs are ordinary Toplevels: themed like the rest of the app and with
their labels translated through ``T()`` like everything else.

File pickers stay native on purpose (``tkinter.filedialog``): a file browser
should look like the system's, not like us.
"""
import tkinter as tk
from collections.abc import Iterable
from tkinter import ttk

from ..i18n import T
from .scaling import scaled
from .theme import ACC, BG, CAUTION, CHARS, FONT, WARN, apply_dark_titlebar
from .tooltip import add_tooltip
from .. import crashlog

WRAP = 380
_result: dict = {}    # per-dialog result, keyed by the toplevel
# Both Enter keys: Tk names the keypad one KP_Enter, and its own entry and text
# bindings list it apart from Return.
ENTER_KEYS = ("<Return>", "<KP_Enter>")


def _center(win, parent, focus=None):
    """Place the dialog over its parent and only THEN show it.

    ``focus`` is the widget the keyboard should land on. It has to be given HERE
    rather than set by the caller beforehand, for two reasons that stack: the
    dialog is built withdrawn (see ``_shell``), where focus does not stick, and
    ``focus_force`` below moves it to the window and would discard it anyway.
    That is why "Save profile..." opened with the cursor nowhere and the name
    field had to be clicked.
    """
    try:
        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        x = px + max(0, (pw - w) // 2)
        y = py + max(0, (ph - h) // 3)
        win.geometry(f"+{int(x)}+{int(y)}")
    except Exception as _exc:
        crashlog.note(_exc, "gui.dialogs")
    try:
        win.deiconify()
        win.lift()
        win.focus_force()
        if focus is not None:
            focus.focus_set()
    except Exception as _exc:
        crashlog.note(_exc, "gui.dialogs")


def _close(win, value):
    _result[str(win)] = value
    try:
        win.grab_release()
    except Exception as _exc:
        crashlog.note(_exc, "gui.dialogs")
    try:
        win.destroy()
    except Exception as _exc:
        crashlog.note(_exc, "gui.dialogs")


def _enter_presses(win, buttons, default):
    """Enter presses the button the keyboard is on, and ``default`` from anywhere else.

    It used to press the first button whatever held the focus (external review,
    P2-19): Tab to "No" and Enter answered "Yes" - on closing the window during a
    session, on unloading the driver. Space already pressed the focused button
    (ttk's own binding), so the two keys disagreed about the same highlighted
    button. From a text field, or with the focus nowhere, Enter still means the
    default: that is what typing a name and pressing Enter is for.
    """
    def press(_event=None):
        focused = win.focus_get()
        (focused if focused in buttons else default).invoke()

    for key in ENTER_KEYS:
        win.bind(key, press)


def _shell(parent, title):
    win = tk.Toplevel(parent)
    try:
        win.withdraw()          # built hidden: no white flash, no jump into place
    except Exception as _exc:
        crashlog.note(_exc, "gui.dialogs")
    win.title(title)
    win.configure(bg=BG)
    try:
        win.transient(parent)
        win.resizable(False, False)
    except Exception as _exc:
        crashlog.note(_exc, "gui.dialogs")
    apply_dark_titlebar(win)    # must happen before the window is first shown
    body = ttk.Frame(win, padding=scaled(18))
    body.pack(fill="both", expand=True)
    return win, body


def _run(win, default=None):
    _result.setdefault(str(win), default)
    try:
        win.grab_set()
        win.wait_window()
    except Exception as _exc:
        crashlog.note(_exc, "gui.dialogs")
    return _result.pop(str(win), default)


def _message(parent, title, message, accent, buttons, default=None, focus=0):
    """A message dialog. ``buttons`` is a list of (i18n key, value, style); the
    keyboard starts on ``buttons[focus]``."""
    win, body = _shell(parent, title)
    row = ttk.Frame(body)
    row.pack(fill="x")
    ttk.Label(row, text="\u25cf", foreground=accent, background=BG,
              font=(FONT, 14, "bold")).pack(side="left", padx=(0, scaled(10)),
                                            anchor="n")
    ttk.Label(row, text=message, wraplength=scaled(WRAP), justify="left").pack(
        side="left", anchor="w")

    bar = ttk.Frame(body)
    bar.pack(fill="x", pady=(scaled(18), 0))
    made = []
    for key, value, style in reversed(buttons):
        button = ttk.Button(bar, text=T(key), style=style,
                            command=lambda v=value: _close(win, v))
        button.pack(side="right", padx=(scaled(8), 0))
        made.append(button)
    # buttons[0] is built last (the row packs from the right), so buttons[i] is
    # made[-1 - i]
    first = made[-1 - focus]
    win.protocol("WM_DELETE_WINDOW", lambda: _close(win, default))
    win.bind("<Escape>", lambda e: _close(win, default))
    _enter_presses(win, made, first)
    # The keyboard starts on the default button, so its ring shows what Enter
    # will press before anyone presses it (owner decision D-2, 2026-09-29).
    _center(win, parent, focus=first)
    return _run(win, default)


def show_info(parent, title, message):
    return _message(parent, title, message, ACC,
                    [("buttons.ok", True, "Accent.TButton")], default=True)


def show_warning(parent, title, message):
    return _message(parent, title, message, CAUTION,
                    [("buttons.ok", True, "Accent.TButton")], default=True)


def start_failure_message(err, elevated):
    """What the start-failed dialog says: the error, plus advice that FITS it.

    Here rather than in ``App`` because it is dialog CONTENT, and because the
    advice comes from the table the command line reads too - the platform's
    backend's (``capture_backend``: WinDivert's in ``driver.py``, eBPFDivert's in
    its own) - so the window and the console never hold two opinions about the
    same error. Asked of ``driver`` directly, a Linux window showed a refusal of
    the kernel with no advice at all, while the console said "run it with sudo"
    (measured 2026-10-20). The elevation hint is one entry in that table, not the
    answer to everything: it used to be appended to every failure, including to a
    window that was already elevated (WinError 433, which is about the driver).

    The advice comes FIRST and the error under it, named as what it is: the dialog
    used to open on "[Errno 1] ebpfdivert_open: Operation not permitted", a line
    for whoever reads a bug report, with the sentence a person can act on below it
    (UX audit 2026-11-13, UX-GUI-019). Where the window's way out differs from the
    console's, the window says its own (``WINDOW_ADVICE``).
    """
    from ..capture_backend import current
    key = current().open_failure_hint(err, elevated)
    key = WINDOW_ADVICE.get(key, key)
    if not key:
        return str(err)
    return f"{T(key)}\n\n{T('dialogs.technical_details')}: {err}"


def config_failure_message(err):
    """What "Load file..." says when it refuses a file. A file that is not JSON got
    the parser's own English sentence ("Expecting ',' delimiter: line 1 column 14
    (char 13)") in any language (UX audit 2026-11-13, UX-GUI-010): the person needs
    the line and the column, said in theirs."""
    import json
    if isinstance(err, json.JSONDecodeError):
        return T("dialogs.not_json", line=err.lineno, column=err.colno)
    return f"{T('dialogs.not_loaded')}: {err}"


# The window asks for the rights itself when it opens (UAC on Windows, pkexec on
# Linux - cli._run_gui), so opening it again IS the fix there, while the console's
# advice - "run it with sudo", the capability list - is the command line's way.
WINDOW_ADVICE = {"dialogs.ebpf_needs_root": "dialogs.ebpf_needs_root_window",
                 "dialogs.run_as_admin": "dialogs.run_as_admin_window"}


def show_start_failure(parent, err, elevated):
    """The dialog for a START that failed: a missing pydivert is its own case (the
    fix is an install, not a driver or a right), anything else gets the advice
    that fits it (``start_failure_message``)."""
    if isinstance(err, ImportError):
        return show_error(parent, T("dialogs.missing_library"), T("dialogs.install_pydivert"))
    return show_error(parent, T("dialogs.start_failed"), start_failure_message(err, elevated))


def show_error(parent, title, message):
    return _message(parent, title, message, WARN,
                    [("buttons.ok", True, "Accent.TButton")], default=True)


def ask_yes_no(parent, title, message, careful=False):
    """Yes -> True. ``careful`` is for a Yes that loses the user's data: the
    keyboard starts on No, so Enter pressed out of habit keeps it."""
    return bool(_message(parent, title, message, CAUTION if careful else ACC,
                         [("buttons.yes", True, "Accent.TButton"),
                          ("buttons.no", False, "TButton")], default=False,
                         focus=1 if careful else 0))


def show_help(parent, title, text):
    """A read-only help sheet (the "?" next to a filter-expression field).

    A tooltip cannot be this: it disappears the moment you click, and you cannot
    read a syntax cheat-sheet that runs away from the pointer. The "?" used to be
    a LABEL with a hand cursor - it looked like a button, and clicking it did the
    one thing you did not want (hid the tooltip).
    """
    win, body = _shell(parent, title)
    ttk.Label(body, text=text, wraplength=scaled(WRAP + 120), justify="left").pack(
        anchor="w")
    bar = ttk.Frame(body)
    bar.pack(fill="x", pady=(scaled(18), 0))
    ok = ttk.Button(bar, text=T("buttons.ok"), style="Accent.TButton",
                    command=lambda: _close(win, True))
    ok.pack(side="right")
    win.protocol("WM_DELETE_WINDOW", lambda: _close(win, True))
    win.bind("<Escape>", lambda e: _close(win, True))
    _enter_presses(win, [ok], ok)
    _center(win, parent, focus=ok)
    return _run(win, True)


def sheet_text(body_key: str | Iterable[str]) -> str:
    """A help sheet's text: one key's, or several keys' joined by a blank line."""
    if isinstance(body_key, str):
        return T(body_key)
    return "\n\n".join(T(key) for key in body_key)


def help_button(parent, root, title_key, body_key, tip_key):
    """The "?" that opens a help sheet - the one way this window offers one.

    Hover shows the short tip, a click opens the full sheet through ``show_help``.
    It lives next to the sheet because it was built by hand four times (twice on
    the Control form, the connection search, the Tools tab), and a copy is how
    one of them ends up a different width or opening another field's sheet.
    Placing it stays with the caller: every row packs its "?" its own way.

    ``body_key`` is one key, or several - the sheet's paragraphs, in order - for a
    sheet whose parts depend on the system (Diagnostics: Windows' rows or Linux's).
    """
    button = ttk.Button(parent, text=T("fields.match_help"), style="Help.TButton",
                        width=CHARS["help_button"],
                        command=lambda: show_help(root, T(title_key), sheet_text(body_key)))
    add_tooltip(button, tip_key)
    return button


def ask_string(parent, title, prompt):
    """Returns the typed text, or None when cancelled."""
    win, body = _shell(parent, title)
    ttk.Label(body, text=prompt, wraplength=scaled(WRAP), justify="left").pack(anchor="w")
    var = tk.StringVar(value="")
    entry = ttk.Entry(body, textvariable=var, width=32)
    entry.pack(fill="x", pady=(scaled(10), 0))

    def accept():
        _close(win, var.get())

    bar = ttk.Frame(body)
    bar.pack(fill="x", pady=(scaled(18), 0))
    cancel = ttk.Button(bar, text=T("buttons.cancel"), command=lambda: _close(win, None))
    cancel.pack(side="right")
    ok = ttk.Button(bar, text=T("buttons.ok"), style="Accent.TButton", command=accept)
    ok.pack(side="right", padx=(0, scaled(8)))
    win.protocol("WM_DELETE_WINDOW", lambda: _close(win, None))
    win.bind("<Escape>", lambda e: _close(win, None))
    _enter_presses(win, [cancel, ok], ok)
    _center(win, parent, focus=entry)      # type straight away, no click needed
    return _run(win, None)


def modal(parent, title, build):
    """A dialog in this module's shell whose BODY is built elsewhere: the path ladder
    (``gui/ladder_dialog.py``) has fields, a live preview and a file to save, too much
    for this file and too little to justify a window of its own.

    ``build(win, body, close)`` fills ``body`` and returns ``(buttons, default,
    focus)``: Enter presses the button the keyboard is on and ``default`` from
    anywhere else, and the keyboard starts on ``focus``. The answer is what
    ``close(value)`` was handed; None when the person closed or cancelled.
    """
    win, body = _shell(parent, title)
    buttons, default, focus = build(win, body, lambda value: _close(win, value))
    win.protocol("WM_DELETE_WINDOW", lambda: _close(win, None))
    win.bind("<Escape>", lambda e: _close(win, None))
    _enter_presses(win, buttons, default)
    _center(win, parent, focus=focus)
    return _run(win, None)


def choose_columns(parent, title, prompt, columns, visible):
    """Tick which columns a table shows. Returns the chosen ids, or None if cancelled.

    ``columns`` is ``[(id, label)]`` in table order and ``visible`` the ids ticked
    on entry. A small modal rather than an entry in the window registry: it is
    opened, answered and closed, so remembered geometry and raise-instead-of-open
    would be machinery for nobody. It is also not a menu of checkbuttons - with
    eighteen columns that is a list you scroll past, and the tkinter double this
    project tests GUIs on knows only ``add_command``, so a menu version would ship
    with nothing checking it.

    **The OK button goes disabled when nothing is ticked.** Hiding every column
    leaves a table that shows nothing and offers no way back, since the header the
    user would right-click is gone too. Refusing the empty answer at the point of
    the click is kinder than accepting it and silently keeping one column.
    """
    win, body = _shell(parent, title)
    ttk.Label(body, text=prompt, wraplength=scaled(WRAP), justify="left").pack(anchor="w")

    chosen = set(visible)
    vars_by_id = {}
    grid = ttk.Frame(body)
    grid.pack(fill="both", expand=True, pady=(scaled(10), 0))
    # Two columns of checkboxes: eighteen in one strip is taller than the minimum
    # supported window (convention: 1366x768) and would need its own scrollbar.
    per_column = (len(columns) + 1) // 2
    ok_holder = {}

    def refresh_ok():
        button = ok_holder.get("button")
        if button is not None:
            with crashlog.quiet("gui.dialogs"):
                button.config(state=("normal" if chosen else "disabled"))

    def toggle(col_id, var):
        if var.get():
            chosen.add(col_id)
        else:
            chosen.discard(col_id)
        refresh_ok()

    for index, (col_id, label) in enumerate(columns):
        var = tk.BooleanVar(value=col_id in chosen)
        vars_by_id[col_id] = var
        box = ttk.Checkbutton(grid, text=label, variable=var,
                              command=lambda c=col_id, v=var: toggle(c, v))
        box.grid(row=index % per_column, column=index // per_column,
                 sticky="w", padx=(0, scaled(18)), pady=scaled(2))

    def select_all():
        for col_id, var in vars_by_id.items():
            var.set(True)
            chosen.add(col_id)
        refresh_ok()

    bar = ttk.Frame(body)
    bar.pack(fill="x", pady=(scaled(18), 0))
    ttk.Button(bar, text=T("buttons.cancel"),
               command=lambda: _close(win, None)).pack(side="right")
    ok = ttk.Button(bar, text=T("buttons.ok"), style="Accent.TButton",
                    command=lambda: _close(win, sorted(chosen, key=[c for c, _ in columns].index)))
    ok.pack(side="right", padx=(0, scaled(8)))
    ok_holder["button"] = ok
    ttk.Button(bar, text=T("buttons.select_all_columns"),
               command=select_all).pack(side="left")
    refresh_ok()

    win.protocol("WM_DELETE_WINDOW", lambda: _close(win, None))
    win.bind("<Escape>", lambda e: _close(win, None))
    _center(win, parent)
    return _run(win, None)
