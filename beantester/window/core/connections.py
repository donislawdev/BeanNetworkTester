"""The list of connections: which rows, in what order. Decided on a worker, because a search through a
hundred thousand rows takes a third of a second and the window must keep answering.
"""
import time

from ...gui.model_worker import AsyncModel
from ...gui.ui_state import DEFAULTS
from ...processes import port_process_map
from ...views import filter_connections, sort_connections, sum_traffic
from .notify import Notifier

NAMES_S = 3.0                   # how often the programs behind the ports are read again
LEAST_S, MOST_S = 1.0, 15.0         # how often the rows are decided again
FIRST_SORT = {"col": "down", "reverse": True}     # a column that is on screen from the start
STILL = 5000                    # so many rows are copied, see ``_still``
SHARE = 5                       # a list that takes long to decide may take this part of the time


def _still(rows):
    """The engine goes on counting in these very rows, so a number could change between the sorting and
    the drawing, and 43.2 would stand above 43.6. Copies do not. A list a person made endless is
    left as it is: copies of all of it would cost more than they give."""
    return [dict(row) for row in rows] if len(rows) <= STILL else rows


class Connections:
    def __init__(self, program):
        self.program = program
        self.query = ""
        self.first_order()
        self.rows, self.total, self.matched, self.sums = [], 0, 0, sum_traffic(())
        self.names = {}                 # port -> program, for a row that was captured without a name
        self.now = 0.0                  # the engine's clock the rows were decided at
        self.targeting = False
        self.frozen = False
        self.changed = Notifier()       # ()
        self._model = AsyncModel(self._decide, name="connections", done=lambda: program.desk.wake())
        self._asked, self._took, self._from, self._names_at = 0.0, 0.0, None, None
        self._of, self._held = "", None         # the search behind ``rows``; what a frozen list was made of

    # -- asked by a person ------------------------------------------------------------------------- #
    def search(self, words):
        self.query = words
        self.ask()

    def first_order(self):
        """As the settings file says."""
        saved = self.program.ui.get("conn_sort")
        if saved == DEFAULTS["conn_sort"]:      # nobody has chosen yet
            saved = FIRST_SORT
        self.sort, self.descending = str(saved.get("col")), bool(saved.get("reverse"))

    def order(self, sort, descending):
        self.sort, self.descending = sort, descending
        self.program.ui.set("conn_sort", {"col": sort, "reverse": descending})
        self.ask()

    def freeze(self, on):
        """The rows stand still: nothing moves away from under the pointer. They can be searched and
        sorted, always from the rows that were there, so a search taken back brings them all back."""
        self.frozen = on
        self._held = {"rows": self.rows, "query": self._of, "matched": self.matched, "sums": self.sums,
                      "still": len(self.rows) <= STILL} if on else None
        self.ask()                      # also when it was switched on: an older question is answered no more

    def recount(self):
        """Other connections are wanted: all of them, or only the chosen ones. The rows that stand still are
        not those, so they are let go."""
        if self.frozen:
            self.freeze(False)
        else:
            self.ask()

    # -- the work ---------------------------------------------------------------------------------- #
    def tick(self):
        """While the list is looked at."""
        if self.frozen:
            return
        now = time.monotonic()
        if self._names_at is None or (self.program.session.running and now - self._names_at > NAMES_S):
            self._names_at = now
            self.names = port_process_map(refresh=False) or self.names
        made_from = self._settled()
        if made_from is None:
            due = now - self._asked >= min(MOST_S, max(LEAST_S, self._took * SHARE))
        else:                           # over: once more and at once, because nobody asks again after that
            due = made_from != self._from
        if due:
            self.ask()

    def _settled(self):
        """What the rows would be made of, when the engine adds nothing any more. None: it still does."""
        engine = self.program.session.engine
        if not engine.connections_settled():
            return None
        return (self.query, self.sort, self.descending, self.limit, self.program.samples.targeted,
                len(self.names), engine.now_ref(), engine.targeting_active())

    @property
    def limit(self):
        """The most rows a person wants to see."""
        return int(self.program.form.values["row_limit"])

    def ask(self):
        self._asked = time.monotonic()
        engine = self.program.session.engine
        self._model.request({
            "held": self._held, "engine": engine, "query": self.query,
            "sort": self.sort, "descending": self.descending, "limit": self.limit, "names": self.names,
            "now": self.now if self.frozen else engine.now_ref(), "targeted": self.program.samples.targeted,
            "from": self._settled(), "total": self.total})

    @staticmethod
    def _decide(ask):
        """On the worker."""
        began = time.perf_counter()
        held, total = ask["held"], ask["total"]
        if held is not None and not held["still"]:      # it was promised, so here copies are worth their cost
            held["rows"], held["still"] = [dict(row) for row in held["rows"]], True
        if held is None:
            rows = ask["engine"].connections_snapshot(limit=None)
            if ask["targeted"]:
                rows = [row for row in rows if row.get("scoped")]
            total = len(rows)
        found = filter_connections(rows if held is None else held["rows"], ask["query"], ask["names"])
        if held is None:
            found = _still(found)
        matched, sums = len(found), sum_traffic(found)
        if held is not None and ask["query"] == held["query"]:       # more were found than are shown
            matched, sums = held["matched"], held["sums"]
        rows = sort_connections(found, ask["sort"], ask["descending"], now=ask["now"], limit=ask["limit"])
        return {"held": held, "sums": sums, "matched": matched, "total": total, "now": ask["now"], "from": ask["from"],
                "query": ask["query"], "rows": _still(rows) if held is None and len(found) > STILL else rows,
                "targeting": ask["engine"].targeting_active(), "took": time.perf_counter() - began}

    def settle(self):
        """Takes what the worker decided. On the window's thread."""
        made = self._model.poll()
        # an answer to a question from before the freeze, or from before its end, comes too late
        if made is not None and made["held"] is self._held:
            self.rows, self.total, self.sums, self.now = made["rows"], made["total"], made["sums"], made["now"]
            self.targeting, self._from, self._took = made["targeting"], made["from"], made["took"]
            self.matched, self._of = made["matched"], made["query"]
            self.changed.emit()
