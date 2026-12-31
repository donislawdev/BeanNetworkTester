"""The events of the session: which ones a person looks for, in what order."""
import re

from ...eventlog import NOTE_LONGEST, one_line
from ...filters import CLI_FILTERS
from ...i18n import T, current_language
from ...utils import length_text
from ...views import event_cells, sort_events
from . import questions
from .notify import Notifier
from .summary import filter_name
from .times import moment

MARKED = "events.bug_marker"            # the text of a bug moment nobody wrote anything about


def note_of(event):
    """The words a person put beside a bug moment, "" = none yet."""
    return "" if event[3] == MARKED else event[3]


# what ``engine.start`` writes down
STARTED = re.compile(r"filter=(?P<filter>.*), seed=(?P<seed>-?\d+)(?:, duration=(?P<seconds>[\d.e+-]+)s)?")
TRAFFIC = {driver: name for name, driver in CLI_FILTERS.items()}


def described(event, story):
    """The last cell: a sentence. A start and a change are written down for a machine, in English and with the filter
    of the driver. Here they are said as in the form, a bug has its number, and all three name the network of that
    moment. The file of the events keeps them as they are."""
    words, kind = event_cells(event)[3], event[2]
    if kind == "BUG":
        known = story.about(event)
        return f"{story.bug(event)} · {story.network(known.stage)}" if known else words
    if kind == "CHANGE":
        stage = story.begun_at(event[0])
        return story.in_line(stage) if stage and not story.scenario else words
    start = STARTED.fullmatch(words) if kind == "START" else None
    if start is None:
        return words
    traffic = TRAFFIC.get(start["filter"])
    stage = story.stages[0] if story.told else None
    said = [story.in_line(stage), questions.whose(stage.settings)] if stage else []
    if not traffic:
        said.append(f"{T('win.fact.captured')}: {T('session.capture_narrowed')}")
    elif not stage:     # otherwise the kind of traffic is a value of its own there, and all of it is nothing to tell
        said.append(filter_name(traffic))
    said.append(f"{T('win.fact.seed')}: {start['seed']}")
    if start["seconds"]:
        said.append(f"{T('session.duration')}: {length_text(float(start['seconds']))}")
    return " · ".join(said)


def event_key(event):
    """What tells the rows apart. The words of a bug moment can change, and the row stays the one it is."""
    return tuple(event[:3]) if event[2] == "BUG" else tuple(event)


class Events:
    def __init__(self, program):
        self.program = program
        self.noted = Notifier()         # (), after the words of a bug changed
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
        made_from = log.version, self.program.story.version, self.query, self.sort, self.descending, current_language()
        if made_from != self._from:
            events = log.snapshot()
            self._from, self.total = made_from, len(events)
            words = self.query.casefold().split()
            found = [event for event in events if self._says(event, words)] if words else events
            self.rows = sort_events(found, self.sort, self.descending) if self.sort != "desc" else \
                sorted(found, key=lambda event: self.said(event).lower(), reverse=self.descending)
        return self.rows

    def mark(self):
        """A bug was seen: the moment at once, and only then the words. A bug does not wait for a sentence."""
        event = self.program.session.mark()
        if event is not None:
            self.write(event, fresh=True)

    def write(self, event, fresh=False):
        """Asks for the words of ``event`` and keeps them. ``fresh``: it was marked by the press that asks. The
        moment itself is saved before that, so closing the window loses nothing."""
        program, had = self.program, note_of(event)
        if program.story.about(event) is None:      # its row was still there when another session began
            program.desk.fault(T("win.note.lost_title"), T("win.note.lost", words="-"))
            return
        title = f"{program.story.name(event)}. {T('win.note.title')}"
        about = T("win.note.saved" if fresh else "win.note.about", time=moment(event[0]))
        words = program.desk.note(title, about, had, NOTE_LONGEST)
        if words is not None and words != had:
            if not self.note(event, words):
                program.desk.fault(T("win.note.lost_title"), T("win.note.lost", words=words or "-"))
            self.noted.emit()

    def said(self, event):
        return described(event, self.program.story)

    def note(self, event, words):
        """Puts the words beside a bug moment, "" takes them away. False = it is not in the list any more,
        because another session has begun."""
        log, story = self.program.session.engine.events, self.program.story
        said = log.annotate(event, words) or log.annotate(event, MARKED)
        bug = story.about(event)
        if said is None and bug is not None and bug.event is event:     # so many events that the log let it go
            said = (*event[:3], one_line(words) or MARKED)
        if said is not None:
            story.noted(said)
        return said is not None

    def _says(self, event, words):
        said = " ".join((*map(str, event_cells(event)[:3]), self.said(event))).casefold()
        return all(word in said for word in words)
