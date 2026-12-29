"""Diagnostics: can a session start here, and what should a bug report say about this computer?

The report is made to be public, so the parts with addresses are in it only after a person ticked them.
"""
from typing import NamedTuple

from .... import capabilities, capture_backend
from ....i18n import T
from ....nettools import diagnostics
from ..specs import Ask, Move
from .base import JobState, on_linux

LOOKS = {diagnostics.OK: "good", diagnostics.WARN: "warn", diagnostics.FAIL: "bad"}
RIGHTS = ("administrator", "privileges")    # the check of the rights, by the name each system gives it
SECTIONS = ("adapters", "proxy")        # of the report; each is named like what reads it (``capabilities.py``)


class Looked(NamedTuple):
    diagnosis: diagnostics.Diagnosis
    cleaned: tuple = ()             # what unloading the driver did, line by line


class Checked(NamedTuple):
    """One line of the list, in words."""
    look: str                       # the kind of a message: good, warn, bad
    state: str
    name: str
    detail: str


def _line(check):
    key, words = diagnostics.check_key(check.name), diagnostics.detail_words(check)
    if check.name in RIGHTS and check.state == diagnostics.FAIL:
        words = capture_backend.current().rights_banner(), {}       # what to do about it, as at the top of the window
    name = T(key)
    return Checked(LOOKS.get(check.state, "warn"), T(f"tools.diagnostics.state.{check.state}"),
                   check.name if name == key else name, T(words[0], **words[1]) if words else check.detail)


class State(JobState):
    GO, STOP, READS, VIEW = "tools.diagnostics.check_again", "", True, "diagnostics"
    COPY, COPY_TIP = "tools.diagnostics.copy_report", "tips.tools_diagnostics_copy"
    MOVES = (Move("clean", "tools.diagnostics.clean", diagnostics.cleanup_tip()),)
    ASKS = (Ask("adapters", "tools.diagnostics.with_adapters", False, tip="tips.tools_diagnostics_adapters", extra=True,
                view=True),
            Ask("proxy", "tools.diagnostics.with_proxy", False, extra=True, view=True,
                tip="tips.tools_diagnostics_proxy_linux" if on_linux() else "tips.tools_diagnostics_proxy"))

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.blocker = diagnostics.cleanup_blocker()        # a key: why the driver cannot be unloaded here

    def hidden(self):
        return tuple(name for name in SECTIONS if not capabilities.available(name))

    def work(self):
        return lambda _progress: Looked(diagnostics.diagnose())

    def landed(self, result):
        for line in result.cleaned:
            self.program.log.say(f"{T('log.driver')}: {line}")

    # -- the driver -------------------------------------------------------------------------------------------- #
    def can(self, _key):
        """Not under a session, which works through that driver."""
        return not self.blocker and self.program.session.state == "stopped" and not self.working

    def move(self, _key):
        asked = self.program.desk.sure(T("tools.diagnostics.clean_title"), T("tools.diagnostics.clean_confirm"),
                                       T("tools.diagnostics.clean"), False)
        if not asked or not self.can("clean"):      # a session may have begun while the question stood there
            return
        opened = diagnostics.opens_so_far()
        self.wrong, self.broken = {}, None
        # looked at again in the same go: what was found before says nothing about the driver any more
        self.start(lambda _progress: Looked(cleaned=tuple(diagnostics.clean_up(opened)),
                                            diagnosis=diagnostics.diagnose()))
        self.tell()

    # -- what it says -------------------------------------------------------------------------------------------- #
    def checks(self):
        return [_line(check) for check in self.result.diagnosis.checks] if self.result else []

    def folder(self):
        return T("about.data_dir", path=self.result.diagnosis.data_dir) if self.result else ""

    def outcome(self):
        if not self.done:
            return None
        return (("good", T("tools.diagnostics.verdict_ok")) if self.result.diagnosis.ok else
                ("bad", T("tools.diagnostics.verdict_fail")))

    def says(self):
        return [*(self.result.cleaned if self.done else ()), *([T(self.blocker)] if self.blocker else ())]

    def report(self):
        ticked = tuple(name for name in SECTIONS if self.asked[name] and name not in self.hidden())
        return diagnostics.report(self.result.diagnosis, include=ticked)

    def help(self):
        return ("tools.diagnostics.help_body", *diagnostics.platform_help(), "tools.diagnostics.help_copy",
                *(f"tools.diagnostics.help_{name}" for name in SECTIONS if name not in self.hidden()))
