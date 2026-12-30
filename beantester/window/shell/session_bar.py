"""What is happening to the network right now, and the one big button that changes it."""
from PySide6.QtWidgets import QFrame, QVBoxLayout

from ...i18n import T
from ..core import questions, summary
from ..core.keys import chord
from ..core.pages import LISTED, place_of
from ..core.session import RUNNING, STARTING, STOPPED, STOPPING
from ..widgets.base import ElidedLabel, Icon, Value, px, row, set_ink, set_tip, text_width
from ..widgets.buttons import Button

_STATES = {RUNNING: ("win.bar.running", "good", "dot"), STARTING: ("win.bar.starting", "accent_text", "clock"),
           STOPPING: ("win.bar.stopping", "accent_text", "clock"), STOPPED: ("win.bar.stopped", "text", "dot")}
DISCARD = "win.bar.discard"


def with_keys(words, keys):
    return f"{words}  ({keys})" if keys else words


class SessionBar(QFrame):
    def __init__(self, program):
        super().__init__()
        self.setObjectName("session")
        self.setFixedHeight(px("session_bar"))
        self.program, self.session, self.form = program, program.session, program.form
        self.quiet = False          # a page with a button of its own is open: that one is the loud one
        self.tools = False          # a page of the tools is open
        self.icon = Icon("dot", "text_muted", "icon")
        self.state = Value("", bold=True, grows=False)
        self.what = ElidedLabel("", ink="muted")
        self.apply = Button(T("buttons.apply"), "check", "primary", on_click=self.session.apply)
        self.back = Button(T(DISCARD), look="quiet", on_click=self.form.take_back)
        set_tip(self.back, T("win.bar.discard_tip"), T(DISCARD))      # its words can go, see _fit
        self.back.setAccessibleName(T(DISCARD))
        self.main = Button(T("win.bar.start"), "play", "start", on_click=self.session.toggle)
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
        self.room, self.signs = {}, {self.apply: "check", self.main: "play"}    # its width when whole, its icon
        self._measure()                 # at once: a bar made while a session runs is told the time first
        self.name_keys()
        self.refresh()

    def on_page(self, page):
        """What the page in front changes about the bar."""
        before = self.quiet, self.tools
        self.quiet, self.tools = not page.changes_traffic, place_of(page.id) == LISTED
        if before != (self.quiet, self.tools):
            self.refresh()

    def name_keys(self):
        """The tips say the keys, and a person can change those."""
        set_tip(self.apply, with_keys(T("win.bar.apply_tip"), chord(self.program, "apply")))
        set_tip(self.main, with_keys(T("win.bar.main_tip"), chord(self.program, "start_stop")))

    def _in_words(self, live, idle, pending):
        of_session = summary.NOT_YET if idle else summary.NOW
        if pending:
            return summary.not_applied(self.program, of_session)
        values = self.form.applied if live and self.form.applied else self.form.values
        return summary.in_words(self.program, values, of_session if live else summary.BEFORE)

    def clock(self):
        """On every tick: the time, and how many connections the session has changed so far."""
        said, idle, affected = self.session.clock(), self.program.warnings.idle, self.program.samples.affected
        if said and not self.form.faults:
            title = T("win.bar.running_for", clock=said)
            whole = f"{title} · {T('win.bar.affected', n=f'{affected:,}')}" if affected and not idle else title
            self.state.put(whole, "warn" if idle else "good", (title, said, self.session.clock(bare=True)))
            self._fit()

    def refresh(self):
        """After a change of the form or of the session, never on the clock."""
        state, faults = self.session.state, self.form.faults
        live = state in (RUNNING, STOPPING)
        pending = self.form.pending() if live else ()       # while it opens there is nothing to hand it to
        idle = live and self.program.warnings.idle
        title, ink, icon = self._heading(state, idle)
        # somebody who came for a tool would take the big button for the one that starts it
        text = T("win.bar.tools_alone") if self.tools and state == STOPPED and not self.session.fault \
            else self._in_words(live, idle, pending)
        if faults:
            text = T("win.bar.faults", n=len(faults), first=next(iter(faults.values())))
            title, ink, icon = title if live else T("win.bar.waits"), "bad", "alert"
        elif live and not pending and self.form.waiting():
            text = T("win.bar.next_start", names=questions.few(questions.names_of(self.form.waiting()), 4))
        loud = pending or live and self.program.warnings.everything
        set_ink(self.what, "warn" if loud and not faults else "muted")
        self.state.put(title, ink)
        self.clock()
        self.icon.show_icon(icon, "text_muted" if ink == "text" else ink)
        self.what.setText(text)
        self._buttons(live, bool(faults), bool(pending))

    def _heading(self, state, idle):
        """(words, their ink, the icon) of a state, before anybody asks for mistakes in the form."""
        if state == STOPPED and self.session.fault:
            return T("win.bar.failed"), "bad", "alert"
        title, ink, icon = _STATES[state]
        # green would say that the test works
        return (T(title), "warn", "alert") if idle else (T(title), ink, icon)

    def _measure(self):
        """The room of every button with its words and its icon. Once per state, `_fit` only counts with it."""
        self.back.dress(icon="", text=T(DISCARD))
        for one, sign in self.signs.items():
            one.dress(icon=sign)
        for one in (self.back, *self.signs):
            one.ensurePolished()        # before that its size knows nothing of the look
            self.room[one] = max(one.sizeHint().width(), one.minimumWidth())

    def _fit(self):
        """Without the time nobody sees that a session runs. The way back gives up its words for it, and when
        that is not enough, the other buttons give up their icons."""
        shown = [one for one in self.signs if not one.isHidden()]
        gaps = (len(shown) + 2) * px("space_m") + 2 * px("space_xl")
        room = self.width() - gaps - self.icon.width() - sum(self.room[one] for one in shown)
        words, bare = self.state.shorter[1:] or (self.state.text, "")
        short = room - text_width(words, bold=True) < self.room[self.back]
        self.back.dress(icon="back" if short else "", text="" if short else T(DISCARD))
        tight = short and room - text_width(bare, bold=True) < self.back.sizeHint().width()
        for one, sign in self.signs.items():
            one.dress(icon="" if tight else sign)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _buttons(self, live, faults, pending):
        self.apply.setVisible(pending and not faults)
        self.back.setVisible(pending or (live and faults))
        if live:
            self.main.dress("danger", text=T("win.bar.stop"))
        else:       # quiet only where another button is the one of the page, or a field needs a correction first
            self.main.dress("big" if self.quiet or faults else "start", text=T("win.bar.start"))
        self.main.setEnabled(self.session.running or (self.session.state == STOPPED and not faults))
        self.signs[self.main] = "stop" if live else "play"
        self._measure()
        self._fit()
