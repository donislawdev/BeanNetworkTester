"""Compare servers: which of these answers best from here?"""
from ....i18n import T
from ....nettools import compare, reach
from ..specs import Ask, Table
from .base import AN_IPV4, JobState, column

LOOKS = {"tools.compare.best": "good", "tools.compare.none_answered": "bad"}
MOST_PROBLEMS = 3               # sentences about names without an address


def _how(row):
    """How the server was asked, or why there is no time for it."""
    if row.problem:
        return T("tools.compare.no_address")
    if not row.how:
        return T("tools.compare.silent")
    return T("tools.compare.by_ping") if row.how == reach.PING else T("tools.compare.by_tcp", port=row.port)


def _number(read):
    """What ``read(row)`` says, and nothing for a server that never answered."""
    return lambda row: "" if row.score is None else str(read(row))


class State(JobState):
    GO, FILLS = "tools.compare.start", True
    ASKS = (
        Ask("places", "tools.compare.places", tip="tips.tools_compare_places", hint="win.tool.places_hint",
            width="long_text_width"),
        Ask("rounds", "tools.compare.rounds", compare.DEFAULT_ROUNDS, lambda: [(n, str(n)) for n in compare.ROUNDS],
            "tips.tools_compare_rounds", width="number_width", extra=True))

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.tables = (Table(
            tool.id, tool.title, (
                column(tool.id, "place", lambda row: row.place.typed, 200),
                column(tool.id, "score", _number(lambda row: row.score), 80, True),
                column(tool.id, "average", _number(lambda row: round(row.stats.average())), 110, True),
                column(tool.id, "jumps", _number(lambda row: row.stats.jitter() or 0), 110, True),
                column(tool.id, "lost", _number(lambda row: f"{row.stats.lost_pct():.0f}%"), 80, True),
                column(tool.id, "how", _how, 140, says=("tools.compare.no_address", "tools.compare.silent")),
                column(tool.id, "address", lambda row: row.place.address, 160, says=AN_IPV4)),
            row_key=lambda row: row.place.typed, sort="score", descending=False,
            ink=lambda row: "text_muted" if row.score is None else "", fills="place",
            empty_title="win.tool.empty", empty_text="tools.compare.empty"),)

    def new_progress(self):
        return compare.Progress()

    def work(self):
        places, rounds = self.read("places", compare.parse), self.asked["rounds"]
        return lambda progress: compare.compare(places, rounds, progress)

    def doing(self, progress):
        if not progress.made:
            return super().doing(progress)
        return T("tools.compare.progress", made=progress.made, planned=progress.planned)

    def rows(self, table_id):
        found = self.progress if self.working else self.result
        return compare.sort(found.rows if found else (), *self.order_of(table_id))

    def outcome(self):
        if not self.done:
            return None
        key, args = compare.conclusion(self.result)
        return LOOKS.get(key, "info"), T(key, **args)

    def says(self):
        rows = self.result.rows if self.done else ()
        problems = [T(key, **args) for key, args in [row.problem for row in rows if row.problem][:MOST_PROBLEMS]]
        several = sum(row.score is not None for row in rows) > 1
        return [*([T("win.compare.score")] if several else ()), *problems]

    def report(self):
        return compare.report(self.result)

    def help(self):
        return "tools.compare.help_body", "tools.compare.help_score", "tools.compare.help_sends"
