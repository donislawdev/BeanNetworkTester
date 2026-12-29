"""Asking for support: once, and only a person who has used the program a lot.

What is counted stays on this computer, in a file of its own: on how many days there was a session, the last of
those days, and how long they ran together. Not counted: a session of an AI assistant and one without the
driver. The command line has no window, so it counts nothing either. Once a person was asked, or went to the
page by themselves, the count is deleted and nothing is counted again.

The marker is written BEFORE the window is shown, and one program only can create it. So two open windows ask
once, and a disk that cannot be written means no question at all, instead of one after every session.
"""
import os
import time
from datetime import date
from typing import NamedTuple

from ... import crashlog
from ...gui import assistant_link
from ...gui.links import DONATE
from ...i18n import T
from ...jsonfile import load_json, write_json
from ...paths import SUPPORT_ASKED_NAME, USAGE_NAME, create_once
from .session import STOPPED

DAYS, SECONDS = 15, 5 * 3600.0          # both: a session left on for a night is not a person who uses it a lot
MOMENT_MS = 600                         # after Stop: the window says first that the session is over
MOST_DAYS, MOST_SECONDS = 100_000, 1e10     # above it the file was not written by us
AREA = "window.support"
NOTE = ("Bean Network Tester asks for support once. This file says that it has already asked, "
        "or that the support page was opened before that.\n")


class Used(NamedTuple):
    days: int = 0
    last: str = ""                      # the last day with a session, as 2026-12-29
    seconds: float = 0.0

    def after(self, seconds, today):
        """A day later than the last one is a new day. An earlier one is a clock that was set back: it counts for
        nothing, and the days go on from there."""
        return Used(self.days + (today > self.last), today, self.seconds + max(seconds, 0.0))

    @property
    def enough(self):
        return self.days >= DAYS and self.seconds >= SECONDS


def _number(value, most):
    """Neither what is infinite nor what is no number at all lies between the two."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= most


def read(path):
    """What was counted so far. A file that is not there, is damaged or holds anything odd counts from nothing:
    the question comes later then, never too early."""
    try:
        held = load_json(path)
        days, last, seconds = held["days"], held["last"], held["seconds"]
        date.fromisoformat(last)
    except (OSError, ValueError, KeyError, TypeError):
        return Used()
    if not (isinstance(days, int) and _number(days, MOST_DAYS) and _number(seconds, MOST_SECONDS)):
        return Used()
    return Used(days, last, float(seconds))


class Support:
    def __init__(self, program, counts):
        """``counts``: are these real sessions? Not with a stand-in for the driver."""
        self.program, self.counts = program, counts
        folder = os.path.dirname(os.path.abspath(program.ui.path))
        self.usage, self.marker = os.path.join(folder, USAGE_NAME), os.path.join(folder, SUPPORT_ASKED_NAME)
        self._since = None              # when the session that counts began

    @property
    def settled(self):
        """Asked already, or not needed: nothing is counted and nothing is shown."""
        return os.path.lexists(self.marker)

    def began(self):
        mine = self.counts and not assistant_link.test_running(self.program.app)
        self._since = time.monotonic() if mine else None

    def ended(self, by_hand):
        """``by_hand``: a person has just pressed Stop. The other ends come while they do something else."""
        if self._since is None:
            return
        seconds, self._since = time.monotonic() - self._since, None
        with crashlog.quiet(AREA):
            if self.settled:
                return
            used = read(self.usage).after(seconds, date.today().isoformat())
            write_json(self.usage, used._asdict())      # when that fails, the question only comes later
            if by_hand and used.enough:
                self.program.desk.later(MOMENT_MS, lambda: self._ask(used.days))

    def _ask(self, days):
        """Only to a person who is here and has nothing else going on. If not, after another session."""
        program = self.program
        if program.session.state != STOPPED or program.tools.working or not program.desk.free():
            return
        if self.done():
            program.desk.offer(
                T("win.support.title"), T("win.support.text", days=days),
                (T(DONATE.label), T(DONATE.tip), lambda: program.follow(DONATE)),
                T("win.support.after", donate=T(DONATE.label)))

    def done(self):
        """From now on nobody is asked. True = nobody was before, and this is kept."""
        first = False
        with crashlog.quiet(AREA):
            first = create_once(self.marker, NOTE)
        with crashlog.quiet(AREA):          # of its own: a virus scanner may hold the count it saw written
            if self.settled and os.path.exists(self.usage):     # no marker, so the count goes on
                os.remove(self.usage)
        return first
