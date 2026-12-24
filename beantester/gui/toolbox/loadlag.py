"""Tools tab: does everything get slower while somebody downloads? Computed in
``nettools/loadlag.py``.

Three steps, each said in the status line: ten seconds of quiet, then the PERSON starts a
download (this program starts none), then fifteen seconds under load. The answer is how much
longer the same place took to reply, and what that means for a game or a call.
"""
from typing import NamedTuple

from ...i18n import T
from ...nettools import loadlag, ping
from ..theme import CHARS, ROWS
from .run import BAD, GOOD, PLAIN, WARN, RunPanel

COLUMNS = {"part": "tools.loadlag.col.part", "usual": "tools.loadlag.col.usual",
           "worst": "tools.loadlag.col.worst", "lost": "tools.loadlag.col.lost",
           "down": "tools.loadlag.col.down", "up": "tools.loadlag.col.up"}
TIPS = {column: f"tips.tools_loadlag_col_{column}" for column in COLUMNS}
MIN_CHARS = {"part": CHARS["item"], "usual": CHARS["ms"], "worst": CHARS["ms"], "lost": CHARS["ms"],
             "down": CHARS["ms"], "up": CHARS["ms"]}
STYLES = {loadlag.GOOD: GOOD, loadlag.NOTICED: WARN, loadlag.BAD: BAD, loadlag.NO_ANSWER: BAD}


class Part(NamedTuple):
    name: str                   # loadlag.QUIET or LOADED
    stats: ping.Stats
    speed: loadlag.Speed | None     # None while it is still being measured


def render(part):
    stats = part.stats
    speed = ("", "") if part.speed is None or not stats.sent else (
        loadlag.mbps(part.speed.down), loadlag.mbps(part.speed.up))
    if not stats.replies:
        return (T(f"tools.loadlag.part.{part.name}"), "", "", f"{stats.lost_pct():.0f}%" if stats.sent else "",
                *speed)
    return (T(f"tools.loadlag.part.{part.name}"), stats.percentile(0.5), stats.p95(),
            f"{stats.lost_pct():.0f}%", *speed)


class LoadLagPanel(RunPanel):
    ID = "loadlag"
    LABEL = "tools.loadlag.tab"
    START = "tools.loadlag.start"
    HELP = ("tools.loadlag.help_body", "tools.loadlag.help_result", "tools.loadlag.help_sends")

    def more(self, bar):
        # "The line is busy now": open only while the tool waits for a download.
        self.busy_btn = self.button(bar, "tools.loadlag.busy_now", "tips.tools_loadlag_busy_now", self.say_busy)

    def tables(self):
        self.parts = self.table("loadlag", COLUMNS, ROWS["parts"], expand=False, min_chars=MIN_CHARS,
                                tips=TIPS, numeric=frozenset(COLUMNS) - {"part"},
                                empty_text="tools.loadlag.empty")

    # -- a measurement --------------------------------------------------------------- #
    def new_progress(self):
        return loadlag.Progress()

    def work(self):
        return loadlag.measure

    def say_busy(self):
        progress = self.running()
        if progress is not None:
            progress.say_busy()
            self.refresh()

    def running_text(self, progress):
        speed = loadlag.mbps(progress.speed.most)
        if progress.phase == loadlag.WAITING:
            return T("tools.loadlag.waiting", speed=speed)
        if progress.phase == loadlag.LOADED:
            key = "tools.loadlag.idle" if progress.idle else "tools.loadlag.loaded"
            return T(key, percent=round(progress.share * 100), speed=speed)
        return T("tools.loadlag.quiet", percent=round(progress.share * 100))

    def show_running(self, progress):
        self.say([])
        self._draw(Part(loadlag.QUIET, progress.quiet, None), Part(loadlag.LOADED, progress.loaded, None))

    def show(self, answer):
        word = loadlag.verdict(answer)
        notes = []
        if answer.extra_ms is not None:
            if loadlag.was_busy_before(answer):
                notes.append(("tools.loadlag.busy_before", {"speed": loadlag.mbps(answer.quiet_speed.most)}))
            if word in (loadlag.NOTICED, loadlag.BAD):
                notes.append(("tools.loadlag.advice", {}))
        lost = f"{answer.loaded.lost_pct():.0f}%"
        self.say([(f"tools.loadlag.verdict.{word}", {"ms": answer.extra_ms, "lost": lost})], STYLES.get(word, PLAIN), notes)
        self._draw(Part(loadlag.QUIET, answer.quiet, answer.quiet_speed),
                   Part(loadlag.LOADED, answer.loaded, answer.loaded_speed))

    def _draw(self, *parts):
        self.parts.set_model(parts, render=render, key_of=lambda p: p.name)

    def sync(self):
        super().sync()
        progress = self.running()
        waiting = progress is not None and progress.phase == loadlag.WAITING and not progress.stopped
        self.busy_btn.state(["!disabled"] if waiting else ["disabled"])

    def report(self, answer):
        return loadlag.report(answer)
