"""Lag under load: how much longer does an answer take while somebody downloads?

The tool downloads nothing. It says when to start a big download, and sees it by the traffic of this computer.
"""
from typing import NamedTuple, Optional

from ....i18n import T
from ....nettools import loadlag, ping
from ..specs import Move, Table
from .base import JobState, column

LOOKS = {loadlag.GOOD: "good", loadlag.NOTICED: "warn", loadlag.BAD: "bad", loadlag.CUT: "bad",
         loadlag.NO_ANSWER: "bad"}


class Part(NamedTuple):
    name: str                       # loadlag.QUIET or LOADED
    stats: ping.Stats
    speed: Optional[loadlag.Speed]  # None while it is still being measured


def _speed(read):
    return lambda part: "" if part.speed is None or not part.stats.sent else str(loadlag.mbps(read(part.speed)))


def _time(read):
    return lambda part: str(read(part.stats)) if part.stats.replies else ""


class State(JobState):
    GO, FILLS = "tools.loadlag.start", True
    MOVES = (Move("busy", "tools.loadlag.busy_now", "tips.tools_loadlag_busy_now"),)

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.tables = (Table(
            tool.id, tool.title, (
                column(tool.id, "part", lambda part: T(f"tools.loadlag.part.{part.name}"), 160),
                column(tool.id, "usual", _time(lambda stats: stats.percentile(0.5)), 120, True),
                column(tool.id, "worst", _time(lambda stats: stats.p95()), 120, True),
                column(tool.id, "lost", lambda part: f"{part.stats.lost_pct():.0f}%" if part.stats.sent else "", 90,
                       True),
                column(tool.id, "down", _speed(lambda speed: speed.down), 160, True),
                column(tool.id, "up", _speed(lambda speed: speed.up), 160, True)),
            row_key=lambda part: part.name, fills="part", most=2, sorts=False,
            empty_title="win.tool.empty", empty_text="tools.loadlag.empty"),)

    def new_progress(self):
        return loadlag.Progress()

    def work(self):
        return loadlag.measure

    def can(self, _key):
        return self.working and not self.stopping and self.progress.phase == loadlag.WAITING

    def move(self, _key):
        """Another device downloads, and this computer cannot see that."""
        self.progress.say_busy()
        self.tell()

    def share(self):
        progress = self.progress
        return progress.share if progress is not None and progress.phase != loadlag.WAITING else None

    def doing(self, progress):
        speed, percent = loadlag.mbps(progress.speed.most), round(progress.share * 100)
        if progress.phase == loadlag.WAITING:
            return T("tools.loadlag.waiting", speed=speed)
        if progress.phase == loadlag.LOADED:
            return T("tools.loadlag.idle" if progress.idle else "tools.loadlag.loaded", percent=percent, speed=speed)
        return T("tools.loadlag.quiet", percent=percent)

    def rows(self, _table_id):
        if self.working:
            return Part(loadlag.QUIET, self.progress.quiet, None), Part(loadlag.LOADED, self.progress.loaded, None)
        found = self.result
        return () if found is None else (Part(loadlag.QUIET, found.quiet, found.quiet_speed),
                                         Part(loadlag.LOADED, found.loaded, found.loaded_speed))

    def outcome(self):
        if not self.done:
            return None
        word = loadlag.verdict(self.result)
        return LOOKS.get(word, "info"), T(f"tools.loadlag.verdict.{word}", ms=self.result.extra_ms,
                                          lost=f"{self.result.loaded.lost_pct():.0f}%")

    def says(self):
        found, said = self.result, []
        if self.done and loadlag.was_busy_before(found):
            said.append(T("tools.loadlag.busy_before", speed=loadlag.mbps(found.quiet_speed.most)))
        if self.done and loadlag.verdict(found) in loadlag.LAGS:
            said.append(T("tools.loadlag.advice"))
        return said

    def report(self):
        return loadlag.report(self.result)

    def help(self):
        return "tools.loadlag.help_body", "tools.loadlag.help_result", "tools.loadlag.help_sends"
