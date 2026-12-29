"""What Start will do, in one glance, whichever tab of the form is open."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...i18n import T
from ...presets import SETTING_TO_PRESET
from ...settings import DEFAULT_SETTINGS, unbounded_impairment
from ..core import files, questions
from ..core.networks import shown_name
from ..core.summary import facts, would_change
from ..widgets.base import label, px, set_tip
from ..widgets.boxes import Banner, Card, Together
from ..widgets.buttons import Button
from ..widgets.facts import Fact
from ..widgets.popup import Menu
from ..widgets.scroll import FitScroll
from .networks import OwnNetworks

MANY = 9            # from here on the lines stand under the names of their tabs


class Aside(QWidget):
    """Everything is listed, however much there is, and each line can be taken back. The list scrolls by
    itself; the warning and the buttons under it stay in sight."""

    def __init__(self, program, open_tab):
        super().__init__()
        self.program, self.form, self.found = program, program.form, []
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, px("space_l"))
        box.setSpacing(px("space_m"))
        self.clear = Button(T("win.sum.clear"), look="inline", on_click=self._clear)
        self.card = Card(" ", trailing=self.clear)
        self.card.title.setWordWrap(True)       # beside the button some languages have no room for it in one line
        inside = QWidget()
        lines = QVBoxLayout(inside)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(px("space_line"))
        self.parts = [Part(self._undo, T(tab.title), lambda at=at: open_tab(at)) for at, tab in enumerate(questions.TABS)]
        for part in self.parts:
            lines.addWidget(part)
        self.list = self.card.add(FitScroll(inside, "facts_least"))
        self.note = self.card.add(label(T("win.sum.empty"), ink="muted", wrap=True))
        self.lost = self.card.add(Banner("info", " ", T("win.net.bring_back"), self.form.give_back, below=True,
                                         on_close=self.form.let_go))
        self.reach = self.card.add(Banner("warn", T("win.sum.everything"), T("win.sum.choose_program"),
                                          lambda: open_tab(questions.tab_of("target_process")), below=True))
        box.addWidget(self.card)
        box.addWidget(self._files())
        box.addStretch(1)
        self.refresh()

    def _files(self):
        self.save = Button(T("win.sum.save"), "bookmark", tip=T("win.sum.save_tip"),
                           on_click=lambda: OwnNetworks(self.program, self).save())
        file = Button(T("win.sum.file"), "down", icon_last=True, tip=T("win.sum.file_tip"))
        menu = Menu(file)
        menu.addAction(T("win.sum.to_file"), lambda: files.save_settings(self.program))
        menu.addAction(T("win.sum.from_file"), lambda: files.open_settings(self.program))
        file.setMenu(menu)
        return Together(self.save, file)

    def _title(self):
        """Whose values these are: of a start, of "Apply changes", of the next start only, of the session."""
        form = self.form
        if form.applied is None:
            return "win.sum.before"
        if form.pending():
            return "win.sum.pending"
        return "win.sum.next" if form.waiting() else "win.sum.running"

    def refresh(self):
        form, title = self.form, self._title()
        self.card.title.setText(T(title))
        self.found = facts(self.program)
        on = [fact for fact in self.found if fact.on]
        for at, part in enumerate(self.parts):
            part.put([fact for fact in self.found if fact.tab == at], len(self.found) >= MANY)
        self.list.setVisible(bool(self.found))
        self.list.inner.layout().activate()
        self.list.updateGeometry()
        running = form.applied is not None
        self._say(bool(on), title == "win.sum.running")
        back = bool(form.cleared) and not on
        self.clear.dress(text=T("win.sum.unclear" if back else "win.sum.clear"))
        set_tip(self.clear, T("win.sum.unclear_tip" if back else "win.sum.clear_tip"))
        self.clear.setVisible(len(on) > 1 or back)
        self.lost.setVisible(form.lost is not None)
        if form.lost is not None:
            self.lost.words.setText(T("win.net.replaced", name=shown_name(form.profile)))
        self.save.setEnabled(not form.faults and any(map(form.differs, SETTING_TO_PRESET)))
        # a session that does it already has the same warning above every page
        self.reach.setVisible(bool(on) and bool(unbounded_impairment(form.values))
                              and not (running and unbounded_impairment(form.applied)))

    def _say(self, on, as_running):
        """The sentence under the list, when there is something the list alone does not tell."""
        words = "" if self.found else T("win.sum.empty")
        if as_running and self.found:
            words = T("win.sum.while_running", button=T("buttons.apply"))
        elif on and not would_change(self.program):
            words = T("win.sum.not_enough")
        self.note.setText(words)
        self.note.setVisible(bool(words))

    def _undo(self, keys, back):
        if back:
            self.form.bring_back(keys)
        elif keys:
            self.form.replace({key: DEFAULT_SETTINGS[key] for key in keys})
        else:
            files.drop_scenario(self.program)

    def _clear(self):
        self.form.unclear() if self.form.cleared and self.form.nothing_differs() else self.form.clear()


class Part(QWidget):
    """The lines that come from one tab."""

    def __init__(self, undo, title, open_tab):
        super().__init__()
        self.undo, self.lines = undo, []
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(px("space_line"))
        self.head = Button(title, "right", "inline", tip=T("win.sum.open_tab"), icon_last=True, on_click=open_tab)
        # "absolute": Qt turns the side round for a button whose icon stands after the words
        self.box.addWidget(self.head, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignAbsolute)

    def put(self, found, headed):
        while len(self.lines) < len(found):         # lines are kept and refilled
            self.lines.append(Fact(self.undo))
            self.box.addWidget(self.lines[-1])
        for at, line in enumerate(self.lines):
            line.setVisible(at < len(found))
            if at < len(found):
                fact = found[at]
                line.put(fact.name, fact.value, fact.keys, fact.waits, fact.was, fact.on,
                         why=T("fields.locked_running") if fact.locked else "")
        self.head.setVisible(headed)
        self.setVisible(bool(found))
        self.box.activate()             # at once, so the list knows its new height in this very step
