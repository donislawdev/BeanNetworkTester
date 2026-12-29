"""Tools tab: where is the problem? Computed in ``nettools/trouble.py``.

One button. The sentence in large letters says where the connection breaks - here, at the
router, at the provider, further out, or only the names - and the table under it shows each
step on the way. It goes on until Stop, behind other tabs too, and lists every outage with
its times: that list is what a provider asks for.
"""
import time
import tkinter as tk

from ...i18n import T
from ...nettools import reach, trouble
from ..theme import CHARS, ROWS, TROUBLE_COLORS
from ..widgets import make_room
from ..tool_job import duration_text
from .run import BAD, GOOD, WARN, RunPanel

STEP_COLUMNS = {"step": "tools.trouble.col.step", "state": "tools.trouble.col.state",
                "address": "tools.trouble.col.address", "ms": "tools.trouble.col.ms",
                "lost": "tools.trouble.col.lost", "jumps": "tools.trouble.col.jumps"}
OUTAGE_COLUMNS = {"started": "tools.trouble.col.started", "ended": "tools.trouble.col.ended",
                  "length": "tools.trouble.col.length", "what": "tools.trouble.col.what"}
STEP_TIPS = {column: f"tips.tools_trouble_col_{column}" for column in STEP_COLUMNS}
OUTAGE_TIPS = {column: f"tips.tools_trouble_col_{column}" for column in OUTAGE_COLUMNS}
STEP_CHARS = {"step": CHARS["item"], "state": CHARS["verdict"], "address": CHARS["address"],
              "ms": CHARS["ms"], "lost": CHARS["ms"], "jumps": CHARS["ms"]}
OUTAGE_CHARS = {"started": CHARS["moment"], "ended": CHARS["moment"], "length": CHARS["result"],
                "what": CHARS["outage"]}
STATES = ("on", "off", "poor", *trouble.STATES)


def state_of(step):
    """How a step is doing, as the end of an i18n key and the row's colour."""
    if step.name == trouble.COMPUTER:
        return "on" if step.state == trouble.OK else "off"
    if step.state == trouble.OK and trouble.poor(step.stats):
        return "poor"
    return step.state


def render_step(step):
    stats = step.stats
    return (T(f"tools.trouble.step.{step.name}"), T(f"tools.trouble.state.{state_of(step)}"),
            step.address, "" if step.ms is None else step.ms,
            "" if stats is None else f"{stats.lost_pct():.0f}%",
            "" if stats is None or stats.jitter() is None else stats.jitter())


def style_of(word):
    """The colour of the sentence with this verdict."""
    if word == trouble.FINE:
        return GOOD
    return WARN if trouble.works(word) else BAD


def moment(at):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(at))


def render_outage(row):
    outage, now = row
    return (moment(outage.started), moment(outage.ended) if outage.ended else T("tools.trouble.going_on"),
            duration_text(trouble.length(outage, now)), T(f"tools.trouble.short.{outage.verdict}"))


class TroublePanel(RunPanel):
    ID = "trouble"
    LABEL = "tools.trouble.tab"
    START = "tools.trouble.check"
    HELP = ("tools.trouble.help_body", "tools.trouble.help_steps", "tools.trouble.help_log",
            "tools.trouble.help_sends")

    def fields(self, bar):
        self.site = tk.StringVar(value=self.memory.get("site", ""))
        self.entry(bar, "tools.trouble.site", self.site, CHARS["host"], "tips.tools_trouble_site")

    def typed(self):
        self.memory["site"] = self.site.get()

    def tables(self):
        self._drawn = None
        self.steps = self.table("trouble_steps", STEP_COLUMNS, ROWS["steps"], expand=False,
                                min_chars=STEP_CHARS, tips=STEP_TIPS, tags=TROUBLE_COLORS,
                                numeric=frozenset({"ms", "lost", "jumps"}), empty_text="tools.trouble.empty")
        self.outages = self.table("trouble_outages", OUTAGE_COLUMNS, ROWS["details"], min_chars=OUTAGE_CHARS,
                                  tips=OUTAGE_TIPS, empty_text="tools.trouble.empty_outages")
        make_room(self.steps, {"step": [T(f"tools.trouble.step.{name}") for name in trouble.STEPS],
                               "state": [T(f"tools.trouble.state.{state}") for state in STATES]})
        make_room(self.outages, {"what": [T(f"tools.trouble.short.{word}") for word in trouble.VERDICTS
                                          if not trouble.works(word)]})

    # -- a check ----------------------------------------------------------------- #
    def new_progress(self):
        return trouble.Progress()

    def work(self):
        site = reach.parse(self.site.get()) if self.site.get().strip() else None
        return lambda progress: trouble.Check(site, progress).run()

    def running_text(self, progress):
        look = progress.look
        if look is None:
            return T("tools.common.working")
        return T("tools.trouble.running", time=time.strftime("%H:%M:%S", time.localtime(look.started)),
                 n=look.rounds)

    def show_running(self, progress):
        if progress.look is not None and progress.look is not self._drawn:
            self.show(progress.look)

    def redraw(self):
        self._drawn = None      # another order of the outages is a new picture of the same round
        super().redraw()

    def show(self, answer):
        self._drawn = answer
        notes = [(key, {}) for key in trouble.hints(answer)]
        count, down, _longest = trouble.total(answer)
        if count:
            notes.insert(0, ("tools.trouble.total", {"n": count, "time": duration_text(down)}))
        self.say([(f"tools.trouble.verdict.{answer.verdict}", {})], style_of(answer.verdict), notes)
        # In the order of the way out, whatever header was clicked: the order is the point.
        self.steps.set_model(answer.steps, render=render_step, key_of=lambda s: s.name, tag_of=state_of)
        column, reverse = self.outages.sort["col"], self.outages.sort["reverse"]
        rows = trouble.sort(answer.outages, column, reverse, answer.at)
        self.outages.set_model([(outage, answer.at) for outage in rows], render=render_outage,
                               key_of=lambda row: row[0].started, keep_view=True)

    def report(self, answer):
        return trouble.report(answer)
