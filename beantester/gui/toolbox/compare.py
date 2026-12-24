"""Tools tab: which of these servers answers best from here? Computed in ``nettools/compare.py``.

Type the addresses, press Compare. The table fills while the rounds run, best first; a click
on a header puts it in another order, and Copy keeps the numbers as text.
"""
import tkinter as tk

from ...i18n import T
from ...nettools import compare, reach
from ..labels import first_gives_way
from ..theme import CHARS, COMPARE_COLORS, ROWS
from .base import choice
from .run import BAD, GOOD, PLAIN, RunPanel

COLUMNS = {"place": "tools.compare.col.place", "score": "tools.compare.col.score",
           "average": "tools.compare.col.average", "jumps": "tools.compare.col.jumps",
           "lost": "tools.compare.col.lost", "how": "tools.compare.col.how",
           "address": "tools.compare.col.address"}
TIPS = {column: f"tips.tools_compare_col_{column}" for column in COLUMNS}
NUMERIC = frozenset({"average", "jumps", "lost", "score"})
MIN_CHARS = {"place": CHARS["place"], "address": CHARS["address"], "average": CHARS["ms"],
             "jumps": CHARS["ms"], "lost": CHARS["ms"], "how": CHARS["asked_by"], "score": CHARS["ms"]}
MOST_PROBLEMS = 3               # sentences of names without an address, above the table


def how_text(row):
    """How the server was asked - or why there is no time for it."""
    if row.problem:
        return T("tools.compare.no_address")
    if not row.how:
        return T("tools.compare.silent")
    return T("tools.compare.by_ping") if row.how == reach.PING else T("tools.compare.by_tcp", port=row.port)


def render(row):
    stats = row.stats
    if row.score is None:
        return row.place.typed, "", "", "", "", how_text(row), row.place.address
    return (row.place.typed, row.score, round(stats.average()), stats.jitter() or 0,
            f"{stats.lost_pct():.0f}%", how_text(row), row.place.address)


class ComparePanel(RunPanel):
    ID = "compare"
    LABEL = "tools.compare.tab"
    START = "tools.compare.start"
    HELP = ("tools.compare.help_body", "tools.compare.help_score", "tools.compare.help_sends")

    def fields(self, bar):
        self.places = tk.StringVar(value=self.memory.get("places", ""))
        servers, rounds = first_gives_way(bar)
        self.entry(servers, "tools.compare.places", self.places, CHARS["places"], "tips.tools_compare_places")
        self.rounds, box = choice(rounds, self.memory, "tools.compare.rounds", compare.ROUNDS, "rounds",
                                  compare.DEFAULT_ROUNDS, "tips.tools_compare_rounds", str)
        self.choices.append(box)

    def typed(self):
        self.memory["places"] = self.places.get()
        self.sync()

    def tables(self):
        self.list = self.table("compare", COLUMNS, ROWS["table"], min_chars=MIN_CHARS, tips=TIPS,
                               tags=COMPARE_COLORS, numeric=NUMERIC, empty_text="tools.compare.empty")

    # -- a comparison -------------------------------------------------------------- #
    def may_run(self):
        return bool(self.places.get().strip())

    def new_progress(self):
        return compare.Progress()

    def work(self):
        places, rounds = compare.parse(self.places.get()), self.rounds()
        return lambda progress: compare.compare(places, rounds, progress)

    def running_text(self, progress):
        if not progress.made:
            return T("tools.common.working")
        return T("tools.compare.progress", made=progress.made, planned=progress.planned)

    def show_running(self, progress):
        if progress.rows:
            self.say([])
            self._draw(progress.rows)

    def show(self, answer):
        key, args = compare.conclusion(answer)
        good = {"tools.compare.best": GOOD, "tools.compare.none_answered": BAD}
        # Why a name led nowhere, in the words Ping has for it: the cell has no room.
        problems = [row.problem for row in answer.rows if row.problem]
        self.say([(key, args)], good.get(key, PLAIN), problems[:MOST_PROBLEMS])
        self._draw(answer.rows)

    def _draw(self, rows):
        column = self.list.sort["col"]
        if column:
            rows = compare.sort(rows, column, self.list.sort["reverse"])
        self.list.set_model(rows, render=render, key_of=lambda r: r.place.typed,
                            tag_of=lambda r: "silent" if r.score is None else "", keep_view=True)

    def report(self, answer):
        return compare.report(answer)
