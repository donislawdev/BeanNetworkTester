"""Filter tester: would this expression catch this value, and which part of it decides?

It answers while a person types, a moment after the last letter: half of an expression is not worth a complaint.
"""
from ....fields import FIELDS, expression_fields
from ....gui import field_actions
from ....i18n import T
from ....matchers import KIND_PROCESS
from ....nettools import exprtest
from ..specs import Ask, Move
from .base import Said, ToolState

AFTER_MS = 250
LOOKS = {exprtest.MATCH: ("good", "tools.exprtest.match"), exprtest.NO_MATCH: ("info", "tools.exprtest.no_match")}
WRONG = (exprtest.BAD_EXPRESSION, exprtest.BAD_VALUE)


def _name(key):
    return T(f"tools.exprtest.field.{key}")


def _fields():
    return [(field.key, _name(field.key)) for field in expression_fields()]


class State(ToolState):
    COPY = ""                       # the answer is one sentence
    ASKS = (Ask("field", "tools.exprtest.field_label", next(iter(expression_fields())).key, _fields,
                "tips.tools_exprtest_field", width="choice_width"),
            Ask("expression", "tools.exprtest.expression", tip="tips.tools_exprtest_expression",
                hint="win.exprtest.hint"),
            Ask("value", "tools.exprtest.value", tip="tips.tools_exprtest_value", width="choice_width"),
            Ask("process", "tools.exprtest.value_process", tip="tips.tools_exprtest_value", width="choice_width"),
            Ask("pid", "tools.exprtest.pid", tip="tips.tools_exprtest_pid", width="number_width"))
    MOVES = (Move("use", "tools.exprtest.use", "tips.tools_exprtest_use"),)

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.found = None               # ``exprtest.Verdict`` of what stood in the fields last
        self.typed = 0                  # which letter it was: only the last one is answered

    @property
    def field(self):
        return FIELDS[self.asked["field"]]

    def _of_process(self):
        return self.field.expr_kind == KIND_PROCESS

    def hidden(self):
        return ("value",) if self._of_process() else ("process", "pid")

    def answer(self, key, value):
        super().answer(key, value)
        self.typed += 1
        now = self.typed
        if key == "field":              # another question is asked: the old answer says nothing about it
            self.go()
        else:
            self.program.desk.later(AFTER_MS, lambda: self.go() if now == self.typed else None)

    def begin(self):
        """A complaint stands beside the field it is about."""
        expression = self.asked["expression"]
        found = self.found = exprtest.evaluate(
            self.asked["field"], expression, self.asked["process" if self._of_process() else "value"], self.asked["pid"])
        if found.state == exprtest.BAD_EXPRESSION:
            self.wrong["expression"] = Said("", {"text": found.problem})
        elif found.state == exprtest.BAD_VALUE:
            about = "process" if self._of_process() else "value"
            if found.problem_key == "tools.exprtest.bad_pid":
                about = "pid"
            self.wrong[about] = Said(found.problem_key, dict(found.problem_args))

    # -- what it says ------------------------------------------------------------------------------------------ #
    def outcome(self):
        if self.found is None or self.found.state not in LOOKS:
            return None
        look, key = LOOKS[self.found.state]
        return look, T(key)

    def status(self):
        return T("tools.exprtest.no_value") if self.found is None or self.found.state == exprtest.NO_VALUE else ""

    def says(self):
        found = self.found
        return () if found is None or found.state in WRONG else [*self._why(found), *self._besides(found)]

    @staticmethod
    def _why(found):
        """Which part of the expression decided."""
        said = []
        if found.selected_by:
            said.append(T("tools.exprtest.selected_by", terms=", ".join(found.selected_by)))
        if found.excluded_by:
            said.append(T("tools.exprtest.excluded_by", terms=", ".join(found.excluded_by)))
        if found.state == exprtest.NO_MATCH and not found.excluded_by and not found.takes_no_part:
            said.append(T("tools.exprtest.no_term"))
        if found.state == exprtest.MATCH and not found.everything and not found.selected_by:
            said.append(T("tools.exprtest.not_excluded"))
        if found.canonical:
            said.append(T("tools.exprtest.read_as", expression=found.canonical))
        return said

    def _besides(self, found):
        """What a session does that this one expression does not show."""
        said = [T(f"tools.exprtest.note_{name}") for name, so in (
            ("takes_no_part", found.takes_no_part), ("everything", found.everything and not found.takes_no_part),
            ("bounds_nothing", found.bounds_nothing and not found.everything and not found.takes_no_part)) if so]
        if self._of_process():
            said.append(T("tools.exprtest.note_process_tree"))
        if self.field.section == "payload":
            said.append(T("tools.exprtest.note_payload"))
        return said

    # -- into the settings ---------------------------------------------------------------------------------------- #
    def can(self, _key):
        ready = self.found is not None and self.found.state != exprtest.BAD_EXPRESSION
        return bool(ready and self.asked["expression"].strip()) and not self.program.form.locked(self.asked["field"])

    def move(self, _key):
        self.go()                       # what stands there now, not at the last pause
        if self.can("use"):
            key = self.asked["field"]
            field_actions.fill_field(self.program.app, key, self.asked["expression"].strip(), "log.tools_exprtest_filled",
                                     field=_name(key))
