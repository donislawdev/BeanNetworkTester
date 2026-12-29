"""What is happening to the network right now, and the one big button that changes it."""
from PySide6.QtWidgets import QFrame, QVBoxLayout

from ...i18n import T
from ..core import questions, summary
from ..core.keys import chord
from ..core.session import RUNNING, STARTING, STOPPED, STOPPING
from ..widgets.base import ElidedLabel, Icon, Value, px, row, set_ink, set_tip
from ..widgets.buttons import Button

_STATES = {RUNNING: ("win.bar.running", "good", "dot"), STARTING: ("win.bar.starting", "accent_text", "clock"),
           STOPPING: ("win.bar.stopping", "accent_text", "clock"), STOPPED: ("win.bar.stopped", "text", "dot")}


def with_keys(words, keys):
    return f"{words}  ({keys})" if keys else words


class SessionBar(QFrame):
    def __init__(self, program):
        super().__init__()
        self.setObjectName("session")
        self.setFixedHeight(px("session_bar"))
        self.program, self.session, self.form = program, program.session, program.form
        self.quiet = False          # a page with a button of its own is open: that one is the loud one
        self.icon = Icon("dot", "text_muted", "icon")
        self.state = Value("", bold=True, grows=False)
        self.what = ElidedLabel("", ink="muted")
        self.apply = Button(T("buttons.apply"), "check", "primary", on_click=self.session.apply)
        self.back = Button(T("win.bar.discard"), look="quiet", on_click=self.form.take_back,
                           tip=T("win.bar.discard_tip"))
        self.main = Button(T("win.bar.start"), "play", "primary", on_click=self.session.toggle)
        self.main.setMinimumWidth(px("big_button"))
        words = QVBoxLayout()
        words.setSpacing(px("space_line"))
        words.addStretch(1)
        words.addWidget(self.state)
        words.addWidget(self.what)
        words.addStretch(1)
        box = row(self.icon, words, self.back, self.apply, self.main, gap="space_m")
        box.setStretch(1, 1)
        box.setContentsMargins(px("space_xl"), 0, px("space_xl"), 0)
        self.setLayout(box)
        self.name_keys()
        self.refresh()

    def name_keys(self):
        """The tips say the keys, and a person can change those."""
        set_tip(self.apply, with_keys(T("win.bar.apply_tip"), chord(self.program, "apply")))
        set_tip(self.main, with_keys(T("win.bar.main_tip"), chord(self.program, "start_stop")))

    def _in_words(self, live, idle):
        values = self.form.applied if live and self.form.applied else self.form.values
        of_session = summary.NOT_YET if idle else summary.NOW
        return summary.in_words(self.program, values, of_session if live else summary.BEFORE)

    def clock(self):
        """On every tick: the time, and how many connections the session has changed so far."""
        said, idle, affected = self.session.clock(), self.program.warnings.idle, self.program.samples.affected
        if said and not self.form.faults:
            title = T("win.bar.running_for", clock=said)
            if affected and not idle:
                title += " · " + T("win.bar.affected", n=f"{affected:,}")
            self.state.put(title, "warn" if idle else "good")

    def refresh(self):
        """After a change of the form or of the session, never on the clock."""
        state, faults, pending = self.session.state, self.form.faults, self.form.pending()
        live = state in (RUNNING, STOPPING)
        title, ink, icon = _STATES[state]
        title = T(title)
        if state == STOPPED and self.session.fault:
            title, ink, icon = T("win.bar.failed"), "bad", "alert"
        idle = live and self.program.warnings.idle
        if idle:                # green would say that the test works
            ink, icon = "warn", "alert"
        text = self._in_words(live, idle)
        if faults:
            text = T("win.bar.faults", n=len(faults), first=next(iter(faults.values())))
            title, ink, icon = title if live else T("win.bar.waits"), "bad", "alert"
        elif pending:
            text = T("win.bar.pending", names=questions.few(questions.names_of(pending), 4))
        elif live and self.form.waiting():
            text = T("win.bar.next_start", names=questions.few(questions.names_of(self.form.waiting()), 4))
        set_ink(self.what, "warn" if pending and not faults else "muted")
        self.state.put(title, ink)
        self.clock()
        self.icon.show_icon(icon, "text_muted" if ink == "text" else ink)
        self.what.setText(text)
        self._buttons(live, bool(faults), bool(pending))

    def _buttons(self, live, faults, pending):
        self.apply.setVisible(pending and not faults)
        self.back.setVisible(pending or (live and faults))
        if live:
            self.main.dress("danger", "stop", T("win.bar.stop"))
        else:                   # quiet only when a page has a button of its own, or a field needs a correction
            self.main.dress("big" if self.quiet or faults else "primary", "play", T("win.bar.start"))
        self.main.setEnabled(self.session.running or (self.session.state == STOPPED and not faults))
