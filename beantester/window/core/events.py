"""The events of the session: which ones a person looks for, in what order."""
import re

from ...filters import CLI_FILTERS
from ...i18n import T, current_language
from ...utils import length_text
from ...views import event_cells, sort_events
from .summary import filter_name

MARKED = "events.bug_marker"            # the text of a bug moment nobody wrote anything about


def note_of(event):
    """The words a person put beside a bug moment, "" = none yet."""
    return "" if event[3] == MARKED else event[3]


# what ``engine.start`` writes down
STARTED = re.compile(r"filter=(?P<filter>.*), seed=(?P<seed>-?\d+)(?:, duration=(?P<seconds>[\d.e+-]+)s)?")
TRAFFIC = {driver: name for name, driver in CLI_FILTERS.items()}


def described(event):
    """The last cell: a sentence. A start is written down for a machine, with the filter of the driver. Here it is
    said as in the form, and the file of the events keeps it as it is."""
    words = event_cells(event)[3]
    start = STARTED.fullmatch(words) if event[2] == "START" else None
    if start is None:
        return words
    traffic = TRAFFIC.get(start["filter"])
    said = [filter_name(traffic) if traffic else f"{T('win.fact.captured')}: {T('session.capture_narrowed')}",
            f"{T('win.fact.seed')}: {start['seed']}"]
    if start["seconds"]:
        said.append(f"{T('session.duration')}: {length_text(float(start['seconds']))}")
    return " · ".join(said)


def event_key(event):
    """What tells the rows apart. The words of a bug moment can change, and the row stays the one it is."""
    return tuple(event[:3]) if event[2] == "BUG" else tuple(event)


class Events:
    def __init__(self, program):
        self.program = program
        self.query, self.rows, self.total = "", [], 0
        self._from = None
        self.first_order()

    def first_order(self):
        """As the settings file says; one without a word about it gives the newest first."""
        saved = self.program.ui.get("event_sort")
        self.sort, self.descending = str(saved.get("col")), bool(saved.get("reverse"))

    def order(self, sort, descending):
        self.sort, self.descending = sort, descending
        self.program.ui.set("event_sort", {"col": sort, "reverse": descending})

    def look(self):
        """The rows now. Decided again only when there is a new event, or something else was asked for."""
        log = self.program.session.engine.events
        # the language too: a search and an order by words go by what the cells say
        made_from = log.version, self.query, self.sort, self.descending, current_language()
        if made_from != self._from:
            events = log.snapshot()
            self._from, self.total = made_from, len(events)
            words = self.query.casefold().split()
            found = [event for event in events if self._says(event, words)] if words else events
            self.rows = sort_events(found, self.sort, self.descending) if self.sort != "desc" else \
                sorted(found, key=lambda event: described(event).lower(), reverse=self.descending)
        return self.rows

    def note(self, event, words):
        """Puts the words beside a bug moment, "" takes them away. False = it is not in the list any more,
        because another session has begun."""
        log = self.program.session.engine.events
        return bool(log.annotate(event, words) or log.annotate(event, MARKED))

    @staticmethod
    def _says(event, words):
        said = " ".join((*map(str, event_cells(event)[:3]), described(event))).casefold()
        return all(word in said for word in words)
