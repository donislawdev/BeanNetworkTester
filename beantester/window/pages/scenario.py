"""The card of the scenario: a file whose steps change the network by themselves while a session runs."""
from PySide6.QtWidgets import QGridLayout

from ...i18n import T
from ... import ladder
from ..core import files
from ..core.ladder_plan import ADDRESSES, LadderPlan
from ..widgets.base import Value, label, px, row, set_tip
from ..widgets.boxes import Banner, Card
from ..widgets.buttons import Button, CheckBox
from ..widgets.inputs import Input
from ..widgets.popup import Modal
from .fields import caption, label_column


class ScenarioCard(Card):
    def __init__(self, program):
        super().__init__(T("win.card.scenario"), T("win.card.scenario_about"))
        self.program, self.scenario = program, program.scenario
        self.name = Value("", grows=False)
        self.loop = CheckBox(T("win.scenario.loop"), T("win.scenario.loop_tip"))
        self.loop.toggled.connect(lambda on: setattr(self.scenario, "loop", on))
        self.open = Button(T("win.scenario.open"), "open", tip=T("tips.scenario"),
                           on_click=lambda: files.open_scenario(program))
        self.ladder = Button(T("buttons.path_ladder"), "list", tip=T("tips.path_ladder"), on_click=self._ladder)
        self.drop = Button(T("win.scenario.drop"), "cross", "quiet", tip=T("win.scenario.drop_tip"),
                           on_click=lambda: files.drop_scenario(program))
        grid = QGridLayout()
        grid.setHorizontalSpacing(px("space_m"))
        grid.setVerticalSpacing(px("space_s"))
        grid.setColumnMinimumWidth(0, label_column())
        grid.setColumnStretch(1, 1)
        grid.addWidget(caption(T("win.scenario.now")), 0, 0)
        grid.addWidget(self.name, 0, 1)
        grid.addWidget(self.loop, 1, 1)
        self.add(grid)
        self.add(row(self.open, self.ladder, self.drop, stretch_last=True))
        self.add(label(T("win.scenario.ladder_about"), role="caption", ink="muted", wrap=True))
        self.refresh(None)

    def refresh(self, _keys):
        there, free = self.scenario.chosen is not None, self.program.session.state == "stopped"
        self.name.put(self.scenario.name if there else T("win.scenario.none"), "text" if there else "text_muted")
        blocked = self.loop.blockSignals(True)
        self.loop.setChecked(self.scenario.loop)
        self.loop.blockSignals(blocked)
        self.loop.setEnabled(there and free)
        self.drop.setVisible(there)
        why = "" if free else T("fields.locked_running")
        for button, tip in ((self.open, "tips.scenario"), (self.ladder, "tips.path_ladder"),
                            (self.drop, "win.scenario.drop_tip")):
            button.setEnabled(free)
            set_tip(button, why or T(tip))

    def _ladder(self):
        plan = LadderPlan(self.program)
        path = LadderWindow(self.window(), plan).answer()
        if path:
            files.use_scenario(self.program, path)


class LadderWindow(Modal):
    """The addresses of the ways a call can take, the steps they give, and the file they become."""

    def __init__(self, parent, plan):
        super().__init__(parent, T("dialogs.path_ladder"))
        self.plan, self.path = plan, ""
        self.setFixedWidth(px("help_width"))
        box = self.box
        box.addWidget(label(T("ladder.intro"), ink="soft", wrap=True))
        if plan.filled:
            box.addWidget(label(T("win.ladder.filled"), ink="muted", wrap=True))
        grid = QGridLayout()
        grid.setHorizontalSpacing(px("space_m"))
        grid.setVerticalSpacing(px("space_s"))
        grid.setColumnStretch(1, 1)
        for line, (name, words) in enumerate((*ADDRESSES, ("hold", "ladder.hold"))):
            field = Input(name=T(words), number=name == "hold", width="number_width" if name == "hold" else "text_width")
            field.put(plan.typed[name])
            field.textEdited.connect(lambda text, name=name: plan.put(name, text))
            grid.addWidget(caption(T(words)), line, 0)
            grid.addWidget(field, line, 1)
        box.addLayout(grid)
        box.addWidget(label(T("ladder.addresses_hint"), role="caption", ink="muted", wrap=True))
        self.steps = label("", wrap=True)
        # room for every step there can be, so the window does not jump while an address is typed
        self.steps.setMinimumHeight(self.steps.fontMetrics().lineSpacing() * MOST_STEPS)
        box.addWidget(self.steps)
        self.warning = Banner("warn", " ")
        box.addWidget(self.warning)
        box.addWidget(label(T("ladder.takes_block"), role="caption", ink="muted", wrap=True))
        self.save = Button(T("buttons.save_and_use"), "check", "go", on_click=self._save)
        self.save.setDefault(True)
        box.addLayout(row(None, Button(T("buttons.cancel"), on_click=self.reject), self.save))
        plan.changed.connect(self._show)
        plan.look_for_routers()
        self._show()

    def _show(self):
        plan = self.plan
        self.steps.setText(plan.fault or chr(10).join([T("ladder.steps"), *plan.lines()]))
        self.save.setEnabled(plan.steps is not None)
        self.warning.words.setText(plan.warning)
        self.warning.setVisible(bool(plan.warning))

    def _save(self):
        self.path = self.plan.save()
        if self.path:
            self.accept()

    def answer(self):
        """The file, or "" when the window was closed without one."""
        self.exec()
        self.plan.changed.forget_views()
        return self.path


MOST_STEPS = 1 + len(ladder.rungs("192.0.2.1", "192.0.2.2", "192.0.2.3"))
