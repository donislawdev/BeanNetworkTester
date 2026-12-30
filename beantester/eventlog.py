"""The session's event log: what happened when, and the words a person put beside a bug.

An event is a tuple ``(seconds since START, time of day, kind, text)``, where the text is a language key or
plain words. Written by whatever thread sees something happen, read by the window, the report and an AI
assistant, so everything goes through one lock. Nothing here is on the per-packet path.
"""
import threading
import time

# The event kinds after which the session impairs differently (``EventLog.mark``): it started, its settings
# were applied (the GUI's "Apply changes"), a scenario stepped, it stopped. Not RESET - a cut of two seconds,
# then the same settings again, so what it lost belongs to the part it happened in - nor BUG or WARN, which
# change nothing.
MARK_KINDS = frozenset({"START", "CHANGE", "SCENARIO", "STOP"})
MOST, KEPT = 5000, 4000             # past MOST events the oldest go, down to KEPT
NOTE_LONGEST = 500                  # signs of a person's note


def one_line(words):
    """A person's note as it is kept: one line of at most ``NOTE_LONGEST`` signs. It stands in a table and in a
    report."""
    kept = "".join(sign for sign in str(words) if sign.isprintable() or sign.isspace())
    return " ".join(kept.split())[:NOTE_LONGEST].rstrip()


class SessionEvents:
    """The events of one session. Whoever reads for an ended session keeps this one, so what a person still
    writes beside its events arrives, and what the next session does never can."""

    def __init__(self, number=0):
        self.number = number        # which session of this log it is
        self.rows = []
        self.cut = 0                # events cut off the front: what numbers each one from START
        self.noted = {}             # number of an event -> number of the last words written beside it
        self.words = 0              # how many times words were written

    def copy(self):
        out = SessionEvents(self.number)
        out.rows, out.cut, out.noted, out.words = list(self.rows), self.cut, dict(self.noted), self.words
        return out


class EventLog:
    def __init__(self):
        self._lock = threading.Lock()
        self._of = SessionEvents()
        self._mark = None           # (number, kind, text) of the last event of MARK_KINDS
        self.version = 0            # moves with every change, so a reader can tell that there is one

    def clear(self):
        """A new session. The mark goes on counting: a reader compares it across sessions."""
        with self._lock:
            self._of = SessionEvents(self._of.number + 1)
            self.version += 1

    def session(self, frozen=False):
        """What ``after`` takes to read this session also when it is over. ``frozen``: as it is now, for a reader
        whom nothing that comes later concerns."""
        with self._lock:
            return self._of.copy() if frozen else self._of

    def add(self, elapsed, kind, text):
        """Returns the event, which is also what ``annotate`` takes."""
        event = (round(elapsed, 2), time.strftime("%Y-%m-%d %H:%M:%S"), kind, text)
        with self._lock:
            of = self._of
            of.rows.append(event)
            if len(of.rows) > MOST:
                of.cut += len(of.rows) - KEPT
                del of.rows[:-KEPT]
                of.noted = {number: words for number, words in of.noted.items() if number > of.cut}
            if kind in MARK_KINDS:
                self._mark = ((self._mark[0] + 1) if self._mark else 1, kind, text)
            self.version += 1
        return event

    def annotate(self, event, words):
        """Puts ``words`` (as ``one_line``) in place of the event's text and returns the new event, or None when it
        is not in the log any more.

        Told by the very tuple, not by its number: numbers begin anew with every session, and a note written
        slowly must not land on an event of the next one."""
        said = one_line(words)
        if not said:
            return None
        with self._lock:
            of = self._of
            for at in range(len(of.rows) - 1, -1, -1):
                if of.rows[at] is event:
                    of.rows[at] = (*event[:3], said)
                    of.words += 1
                    of.noted[of.cut + at + 1] = of.words
                    self.version += 1
                    return of.rows[at]
        return None

    def snapshot(self):
        with self._lock:
            return list(self._of.rows)

    def after(self, since, limit, noted_since=0, session=None):
        """``(events, newest, noted)``: up to ``limit`` events numbered after ``since``, as
        ``(number, event)``, the number of the newest one, and the events a person wrote beside after note
        number ``noted_since``, as ``(number of the note, number of the event, event)``.

        Numbered from 1 at START and never renumbered, so a reader that comes back
        for what is new (an AI assistant, through the window) gets each event once
        even after the log is cut - its position in the list would shift by what
        was cut off its front.

        An event keeps its number when words are written beside it, so for whoever has read it already
        only ``noted`` brings them: the last ones, never an older draft. All of it is one reading, or a
        note written between two would come with its event and once more after it.
        ``session``: one that ``session()`` gave, the present one when None."""
        with self._lock:
            of = session or self._of
            first = of.cut + 1
            skip = max(0, since + 1 - first)
            noted = sorted((words, number) for number, words in of.noted.items() if words > noted_since)
            return ([(first + i, event) for i, event in enumerate(of.rows[skip:skip + limit], skip)],
                    of.cut + len(of.rows),
                    [(words, number, of.rows[number - first]) for words, number in noted])

    def mark(self):
        """``(number, kind, text)`` of the last event that changed what the session does
        to traffic (``MARK_KINDS``), or None before the first one - for a reader that
        splits what it measured at those moments (the Tools tab's Ping).

        The number counts every such event for the life of this log: the log itself is
        emptied at START and cut at ``MOST`` events, and its times are whole seconds, so
        neither its length nor a time tells two moments apart."""
        with self._lock:
            return self._mark
