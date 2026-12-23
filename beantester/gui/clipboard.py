"""Copying to the clipboard - and saying so only when it worked.

One road for every "Copy" button that puts a whole text on the clipboard (the
Statistics panels, the Tools tab's report): ``App.copy_to_clipboard`` writes, and
the clipboard is then READ BACK before the log says "copied". That method logs its
own failure and returns nothing, so a success line printed blindly next to it
would contradict the error the user just read - the read-back is what makes the
confirmation true.

The connection table and the event log copy their selected ROWS through the table
widget itself (``gui/widgets/row_copy.py``): a selection, a keyboard shortcut
and no App to log to - a different job, not a copy of this one. What the two share is the
order: many rows take a while to write out, and what was copied LAST has to be what is pasted.
"""
import itertools

from ..i18n import T
from .. import crashlog

_numbers = itertools.count(1)
_latest = 0


def take_turn():
    """Say that something is being copied now. Whatever was being copied before is out of
    date from here on - see ``is_latest``."""
    global _latest
    _latest = next(_numbers)
    return _latest


def is_latest(turn):
    """Whether nothing has been copied since ``turn`` was taken."""
    return turn == _latest


def put(app, text):
    """Replace the clipboard with ``text``. ``App.copy_to_clipboard`` is this.

    An empty text leaves the clipboard alone. Writing it emptied the clipboard,
    so "Copy" in the event log with no row selected threw away whatever another
    program had put there (external review, P3-31). Every other caller already
    checked first; this is the one place that cannot forget to.

    A failure is said in the log and returns False.
    """
    if not text:
        return False
    take_turn()
    try:
        app.root.clipboard_clear()
        app.root.clipboard_append(text)
    except Exception as e:
        crashlog.note(e, "gui.clipboard")
        app.log(f"{T('log.not_copied')}: {e}")
        return False
    return True


def copy_confirmed(app, text, logged, area="gui.clipboard"):
    """Put ``text`` on the clipboard; log ``copied: <logged>`` once it is there.

    Returns True when the read-back matched. ``logged`` is what the log line
    names - the text itself for a single value, a short description for a
    report that would flood the log.
    """
    if not text:
        return False
    app.copy_to_clipboard(text)
    with crashlog.quiet(area):
        if app.root.clipboard_get() == text:
            app.log("%s: %s" % (T("log.copied"), logged))
            return True
    return False
