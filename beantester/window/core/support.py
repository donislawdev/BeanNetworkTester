"""Asking for support: once in the life of the program, and only a person who has used it on many days.

The question comes after something a person has just finished, and never when the program starts: they stopped a
session or a tool, or a file they asked for is written.

What is counted stays on this computer, in a file of its own: on how many days something was done here, and the
last of those days. Not counted: a session of an AI assistant, and anything in a window whose traffic is made up.
The command line has no window, so it counts nothing either. Once a person was asked, or went to the page by
themselves, the count is deleted and nothing is counted again.

The marker is written BEFORE the window is shown, and one program only can create it. So two open windows ask
once, and a disk that cannot be written means no question at all, instead of one after every session.
"""
import os
from datetime import date
from typing import NamedTuple

from ... import crashlog
from ...gui import assistant_link
from ...gui.links import DONATE
from ...i18n import T
from ...jsonfile import load_json, write_json
from ...paths import SUPPORT_ASKED_NAME, USAGE_NAME, create_once
from .session import STOPPED

DAYS = 14                               # different ones, today among them
MOMENT_MS = 600                         # the window says first that the work is over
MOST_DAYS = 100_000                     # above it the file was not written by us
AREA = "window.support"
NOTE = ("Bean Network Tester asks for support once. This file says that it has already asked, "
        "or that the support page was opened before that.\n")


class Used(NamedTuple):
    days: int = 0
    last: str = ""                      # the last of them, as 2026-12-29

    def after(self, today):
        """A day later than the last one is a new day. An earlier one is a clock that was set back: it counts for
        nothing, and the days go on from there."""
        return Used(self.days + (today > self.last), today)

    @property
    def enough(self):
        return self.days >= DAYS


def read(path):
    """What was counted so far. A file that is not there, is damaged or holds anything odd counts from nothing:
    the question comes later then, never too early."""
    try:
        held = load_json(path)
        days, last = held["days"], held["last"]
        date.fromisoformat(last)
    except (OSError, ValueError, KeyError, TypeError):
        return Used()
    if not isinstance(days, int) or isinstance(days, bool) or not 0 <= days <= MOST_DAYS:
        return Used()
    return Used(days, last)


class Support:
    def __init__(self, program, counts):
        """``counts``: is this real use? Not with a stand-in for the driver."""
        self.program, self.counts = program, counts
        folder = os.path.dirname(os.path.abspath(program.ui.path))
        self.usage, self.marker = os.path.join(folder, USAGE_NAME), os.path.join(folder, SUPPORT_ASKED_NAME)
        self._mine = False              # does a session go on that counts?

    @property
    def settled(self):
        """Asked already, or not needed: nothing is counted and nothing is shown."""
        return os.path.lexists(self.marker)

    def began(self):
        """A session."""
        self._mine = not assistant_link.test_running(self.program.app)

    def ended(self, by_hand):
        """The session."""
        mine, self._mine = self._mine, False
        if mine:
            self.did(by_hand)

    def did(self, by_hand):
        """Something was done: a session, the work of a tool, a file. ``by_hand``: a person has just finished it
        with a press. The other ends come while they do something else, or read what was found."""
        if not self.counts:
            return
        with crashlog.quiet(AREA):
            if self.settled:
                return
            before = read(self.usage)
            used = before.after(date.today().isoformat())
            if used != before:
                write_json(self.usage, used._asdict())      # when that fails, the question only comes later
            if by_hand and used.enough:
                self.program.desk.later(MOMENT_MS, lambda: self._ask(used.days))

    def _ask(self, days):
        """Only to a person who is here and has nothing else going on. If not, after the next thing they do."""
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
