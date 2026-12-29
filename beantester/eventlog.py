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


class EventLog:
    def __init__(self):
        self._lock = threading.Lock()
        self._rows = []
        self._cut = 0               # events cut off the front: what numbers each one from START
        self._mark = None           # (number, kind, text) of the last event of MARK_KINDS
        self._noted = []            # events with a person's words, in the order those were written
        self.version = 0            # moves with every change, so a reader can tell that there is one

    def clear(self):
        """A new session. The mark goes on counting: a reader compares it across sessions."""
        with self._lock:
            self._rows, self._cut, self._noted = [], 0, []
            self.version += 1

    def add(self, elapsed, kind, text):
        """Returns the event, which is also what ``annotate`` takes."""
        event = (round(elapsed, 2), time.strftime("%Y-%m-%d %H:%M:%S"), kind, text)
        with self._lock:
            self._rows.append(event)
            if len(self._rows) > MOST:
                self._cut += len(self._rows) - KEPT
                del self._rows[:-KEPT]
            if kind in MARK_KINDS:
                self._mark = ((self._mark[0] + 1) if self._mark else 1, kind, text)
            self.version += 1
        return event

    def annotate(self, event, words):
        """Puts ``words`` in place of the event's text and returns the new event, or None when it is not in
        the log any more. One line of at most ``NOTE_LONGEST`` signs: it stands in a table and in a report.

        Told by the very tuple, not by its number: numbers begin anew with every session, and a note written
        slowly must not land on an event of the next one."""
        kept = "".join(sign for sign in str(words) if sign.isprintable() or sign.isspace())
        said = " ".join(kept.split())[:NOTE_LONGEST].rstrip()
        if not said:
            return None
        with self._lock:
            for at in range(len(self._rows) - 1, -1, -1):
                if self._rows[at] is event:
                    self._rows[at] = (*event[:3], said)
                    self._noted.append(self._rows[at])
                    self.version += 1
                    return self._rows[at]
        return None

    def snapshot(self):
        with self._lock:
            return list(self._rows)

    def after(self, since, limit):
        """``(events, newest)``: up to ``limit`` events numbered after ``since``, as
        ``(number, event)``, and the number of the newest one.

        Numbered from 1 at START and never renumbered, so a reader that comes back
        for what is new (an AI assistant, through the window) gets each event once
        even after the log is cut - its position in the list would shift by what
        was cut off its front."""
        with self._lock:
            first = self._cut + 1
            skip = max(0, since + 1 - first)
            return ([(first + i, event) for i, event in enumerate(self._rows[skip:skip + limit], skip)],
                    self._cut + len(self._rows))

    def noted_after(self, since):
        """``[(number, event)]``: the words written beside events after note number ``since``. An event
        keeps its number, so for whoever has read it already ``after`` never brings them."""
        with self._lock:
            return list(enumerate(self._noted[since:], since + 1))

    def mark(self):
        """``(number, kind, text)`` of the last event that changed what the session does
        to traffic (``MARK_KINDS``), or None before the first one - for a reader that
        splits what it measured at those moments (the Tools tab's Ping).

        The number counts every such event for the life of this log: the log itself is
        emptied at START and cut at ``MOST`` events, and its times are whole seconds, so
        neither its length nor a time tells two moments apart."""
        with self._lock:
            return self._mark
