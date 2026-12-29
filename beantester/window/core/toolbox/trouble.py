"""Where is the problem? The way from this computer to the internet, asked step by step until a person stops it.

What it says is true at the moment, so the verdict stands there during the work already.
"""
from ....gui.tool_job import duration_text
from ....i18n import T
from ....nettools import reach, trouble
from ..specs import Ask, Table
from .base import A_MOMENT, JobState, clock, column, moment

STEP_INKS = {"off": "bad", trouble.SILENT: "bad", "poor": "warn", trouble.UNKNOWN: "text_muted"}
STEPS, OUTAGES = "trouble_steps", "trouble_outages"


def state_of(step):
    """How a step is doing: the end of a key, and what its colour is found by."""
    if step.name == trouble.COMPUTER:
        return "on" if step.state == trouble.OK else "off"
    if step.state == trouble.OK and trouble.poor(step.stats):
        return "poor"
    return step.state


def _jumps(step):
    jitter = step.stats.jitter() if step.stats else None
    return "" if jitter is None else str(jitter)


class State(JobState):
    GO, FILLS = "tools.trouble.check", True
    ASKS = (Ask("site", "tools.trouble.site", tip="tips.tools_trouble_site", hint="win.tool.address_hint"),)

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.tables = (
            Table(STEPS, tool.title, (
                column(tool.id, "step", lambda step: T(f"tools.trouble.step.{step.name}"), 190,
                       says=tuple(f"tools.trouble.step.{name}" for name in trouble.STEPS)),
                column(tool.id, "state", lambda step: T(f"tools.trouble.state.{state_of(step)}"), 150,
                       ink=lambda step: STEP_INKS.get(state_of(step), ""),
                       says=tuple(f"tools.trouble.state.{one}" for one in ("on", "off", "poor", *trouble.STATES))),
                column(tool.id, "address", lambda step: step.address, 200),
                column(tool.id, "ms", lambda step: "" if step.ms is None else str(step.ms), 100, True),
                column(tool.id, "lost", lambda step: f"{step.stats.lost_pct():.0f}%" if step.stats else "", 80, True),
                column(tool.id, "jumps", _jumps, 110, True)),
                row_key=lambda step: step.name, fills="address", most=len(trouble.STEPS), sorts=False,
                empty_title="win.tool.empty", empty_text="tools.trouble.empty"),
            Table(OUTAGES, "win.tool.outages", (
                column(tool.id, "started", lambda one: moment(one.started), 170, says=A_MOMENT),
                column(tool.id, "ended", lambda one: moment(one.ended) if one.ended else T("tools.trouble.going_on"),
                       170, says=("tools.trouble.going_on", *A_MOMENT)),
                column(tool.id, "length", lambda one: duration_text(trouble.length(one, self.look.at)), 110, True),
                column(tool.id, "what", lambda one: T(f"tools.trouble.short.{one.verdict}"), 260)),
                row_key=lambda one: one.started, sort="started", fills="what",
                empty_title="win.tool.no_outage", empty_text="tools.trouble.empty_outages", icon="check"))

    def new_progress(self):
        return trouble.Progress()

    def work(self):
        site = self.read("site", reach.parse) if self.asked["site"].strip() else None
        return lambda progress: trouble.Check(site, progress).run()

    @property
    def look(self):
        """The last round: of the work, or of the one that ended."""
        return self.progress.look if self.working else self.result

    @property
    def done(self):
        """A round is an answer: a person does not have to stop the watch to send it to somebody."""
        return self.look is not None

    def doing(self, progress):
        look = progress.look
        if look is None:
            return super().doing(progress)
        return T("tools.trouble.running", time=clock(look.started), n=look.rounds)

    def rows(self, table_id):
        look = self.look
        if look is None:
            return ()
        return look.steps if table_id == STEPS else trouble.sort(look.outages, *self.order_of(table_id), look.at)

    def why_empty(self, table_id):
        return super().why_empty(table_id) if table_id == STEPS else None

    def outcome(self):
        if self.look is None:
            return None
        word = self.look.verdict
        poor = "warn" if trouble.works(word) else "bad"
        return "good" if word == trouble.FINE else poor, T(f"tools.trouble.verdict.{word}")

    def says(self):
        if self.look is None:
            return ()
        count, down, _longest = trouble.total(self.look)
        return ([T("tools.trouble.total", n=count, time=duration_text(down))] if count else []) + [
            T(key) for key in trouble.hints(self.look)]

    def report(self):
        return trouble.report(self.look)

    def help(self):
        return ("tools.trouble.help_body", "tools.trouble.help_steps", "tools.trouble.help_log",
                "tools.trouble.help_sends")
