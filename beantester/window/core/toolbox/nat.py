"""NAT and STUN: what does the router do with a call? One run of ``nettools.nat.Run`` is its own progress."""
from functools import partial

from ....i18n import T
from ....nettools import nat
from ..specs import Ask, Move, Table
from .base import JobState, clock, column

INKS = {nat.WARN: "warn", nat.FAIL: "bad", nat.SKIPPED: "text_muted"}
# What an answer means for a call to this computer. Any other one is neither good nor bad.
LOOKS = {f"tools.nat.conclusion.{name}": look for look, names in {
    "good": ("no_nat", "independent", "hairpin", "together"),
    "warn": ("dependent", "no_stun", "no_turn", "turn_no_udp", "turn_tls_only")}.items() for name in names}
LONG_RESULTS = ("tools.nat.result.independent", "tools.nat.result.certificate", *nat.DEPENDENT_RESULTS.values())


def _run(run):
    """WORKER. Everything a run asks, and for what Stop left out a row that says so."""
    while not run.done():
        run.step()
    if run.stopped:
        run.rows.extend(run.not_checked())
    return run


class State(JobState):
    GO, STOP, FILLS = "tools.nat.start", "tools.nat.stop", True
    ASKS = (Ask("stun", "win.nat.stun", nat.DEFAULT_STUN, tip="tips.tools_nat_stun"),
            Ask("turn", "win.nat.turn", nat.DEFAULT_TURN, tip="tips.tools_nat_turn"))
    MOVES = (Move("address", "tools.nat.copy_address", "win.nat.address_tip", "copy"),)

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.next_run = None
        self.tables = (Table(
            tool.id, tool.title, (
                column(tool.id, "test", lambda one: nat.words(one[1])[0], 300),
                column(tool.id, "result", lambda one: nat.words(one[1])[1], 200, says=LONG_RESULTS,
                       ink=lambda one: INKS.get(one[1].state, "")),
                column(tool.id, "details", lambda one: nat.words(one[1])[2], 480)),
            row_key=lambda one: one[0], fills="details", sort="", descending=False,
            empty_title="win.tool.empty", empty_text="tools.nat.empty"),)

    def work(self):
        stun = self.read("stun", partial(nat.parse_server, which="stun"))
        turn = self.read("turn", partial(nat.parse_server, which="turn"))
        if self.wrong:
            return None
        self.next_run = nat.Run(stun, turn)
        return _run

    def new_progress(self):
        return self.next_run

    @property
    def run(self):
        """The one that goes on, or the last one."""
        return self.progress if self.working else self.result

    def share(self):
        return self.progress.next / len(self.progress.jobs) if self.working else None

    def doing(self, progress):
        return T("tools.nat.status_running", time=clock(progress.started))

    def flows(self, result):
        return sorted(result.flows)

    def was_stopped(self, result):
        return result.stopped

    # -- what it says ------------------------------------------------------------------------------------- #
    def rows(self, table_id):
        """In the order they were asked, until a person wants another one."""
        found = list(enumerate(self.run.rows)) if self.run else []
        keys = {name: (lambda one, at=at: nat.words(one[1])[at].casefold())
                for at, name in enumerate(("test", "result", "details"))}
        return self.ordered(table_id, found, keys)

    def outcome(self):
        said = nat.conclusion(self.result.rows, self.result.transports) if self.done else ()
        return (LOOKS.get(said[0], "info"), T(said[0])) if said else None

    def says(self):
        return [T(key) for key in nat.conclusion(self.result.rows, self.result.transports)[1:]] if self.done else ()

    def _address(self):
        return nat.public_address(self.run.rows) if self.run else None

    def can(self, _key):
        return self._address() is not None

    def move(self, _key):
        self.program.copy(self._address(), T("tools.nat.address_logged"))

    def report(self):
        return nat.report(self.result, self.result.rows)

    def help(self):
        return "tools.nat.help_body", "tools.nat.help_rows", "tools.nat.help_limits"
