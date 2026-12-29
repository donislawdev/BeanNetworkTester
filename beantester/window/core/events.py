"""The events of the session: which ones a person looks for, in what order."""
from ...i18n import current_language
from ...views import event_cells, sort_events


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
        events = self.program.session.engine.events_snapshot()
        # the language too: a search and an order by words go by what the cells say
        made_from = (len(events), events[-1] if events else None, self.query, self.sort, self.descending,
                     current_language())
        if made_from != self._from:
            self._from, self.total = made_from, len(events)
            words = self.query.casefold().split()
            found = [event for event in events if self._says(event, words)] if words else events
            self.rows = sort_events(found, self.sort, self.descending)
        return self.rows

    @staticmethod
    def _says(event, words):
        said = " ".join(map(str, event_cells(event))).casefold()
        return all(word in said for word in words)
