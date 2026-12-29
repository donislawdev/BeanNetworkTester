"""AI assistant apps: what they may do here, and the text that tells one about this program."""
from ...i18n import T
from ...mcp import gate
from ..core import assistants
from ..core.prefs import KNOWN
from ..widgets.ask import HelpButton
from ..widgets.base import label, row, rule
from ..widgets.boxes import Banner, Card
from ..widgets.buttons import Button, Switch
from ..widgets.inputs import Choice
from ..widgets.setting import Code, Setting

ABOUT = {gate.READ: "win.ai.read_about", gate.ACT: "win.ai.act_about"}


class PermissionsCard(Card):
    def __init__(self, program):
        super().__init__(T("win.ai.allow"), T("win.ai.allow_about"))
        self.program, self.switches = program, {}
        for key in assistants.LEVELS:
            pref = KNOWN[key]
            self.switches[key] = Switch(T(pref.label), program.prefs[key], lambda on, key=key: self._allow(key, on))
            self.add(rule())
            self.add(Setting(T(pref.label), T(ABOUT[key]), self.switches[key], mark=HelpButton(pref.label, pref.tip)))
        self.unsaved = self.add(Banner("bad"))
        self.reach = self.add(Banner("info"))
        self.unsaved.hide()
        program.prefs.changed.connect(lambda key: key in self.switches and self.refresh())
        self.refresh()

    def _allow(self, key, on):
        problem = assistants.allow(self.program, key, on)
        self.unsaved.words.setText(problem)
        self.unsaved.setVisible(bool(problem))
        self.refresh()

    def refresh(self):
        for key, switch in self.switches.items():
            switch.setChecked(self.program.prefs[key])
        self.switches[gate.ACT].setEnabled(self.program.prefs[gate.READ])
        reach = assistants.reach(self.program)
        self.reach.words.setText(reach)
        self.reach.setVisible(bool(reach))

    tick = refresh


class AppsCard(Card):
    def __init__(self, program):
        super().__init__(T("win.ai.add"), T("win.ai.add_about"))
        self.program = program
        self.app = Choice(assistants.apps(), T("prefs.mcp_client"), "", "choice_width")
        self.app.currentIndexChanged.connect(lambda _at: self.refresh())
        self.add(row(self.app, Button(T("prefs.mcp_copy"), "copy", tip=T("tips.mcp_copy"), on_click=self._copy),
                     stretch_last=True))
        self.code = self.add(Code(T("win.ai.add")))
        self.where = self.add(label("", ink="soft", wrap=True))
        self.refresh()

    def _copy(self):
        text, _where = assistants.how_to_add(self.app.currentData())
        self.program.copy(text, T("prefs.mcp_copied", app=self.app.currentText()))

    def refresh(self):
        text, where = assistants.how_to_add(self.app.currentData())
        self.code.put(text)
        self.where.setText(where)
