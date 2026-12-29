"""What the window says when a START or a file is refused: the reason, and advice that fits it.

Words only, no toolkit, so whichever window is on the screen says the same.
"""
import json

from .. import capture_backend
from ..i18n import T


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
    key = capture_backend.current().open_failure_hint(err, elevated)
    key = WINDOW_ADVICE.get(key, key)
    if not key:
        return str(err)
    return f"{T(key)}\n\n{T('dialogs.technical_details')}: {err}"


def config_failure_message(err):
    """What "Load file..." says when it refuses a file. A file that is not JSON got
    the parser's own English sentence ("Expecting ',' delimiter: line 1 column 14
    (char 13)") in any language (UX audit 2026-11-13, UX-GUI-010): the person needs
    the line and the column, said in theirs."""
    if isinstance(err, json.JSONDecodeError):
        return T("dialogs.not_json", line=err.lineno, column=err.colno)
    return f"{T('dialogs.not_loaded')}: {err}"


# The window asks for the rights itself when it opens (UAC on Windows, pkexec on
# Linux - cli._run_gui), so opening it again IS the fix there, while the console's
# advice - "run it with sudo", the capability list - is the command line's way.
WINDOW_ADVICE = {"dialogs.ebpf_needs_root": "dialogs.ebpf_needs_root_window",
                 "dialogs.run_as_admin": "dialogs.run_as_admin_window"}
