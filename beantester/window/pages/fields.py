"""Inputs bound to the form. One class per KIND of setting, made from the registry entry, so a new
setting is one line in fields.py and no code here."""
from functools import lru_cache

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QVBoxLayout, QWidget

from ... import fields as registry
from ...filters import CLI_FILTERS
from ...i18n import T, field_name
from ...settings import DEFAULT_SETTINGS
from ..core import programs, questions
from ..core.form import FIELDS, NEEDS, read
from ..core.summary import both_ways, filter_name, said, set_in, shown
from ..look.theme import theme
from ..widgets.ask import HelpButton
from ..widgets.base import ElidedLabel, Icon, label, px, row, set_tip, text_width, tip_html
from ..widgets.boxes import Folding
from ..widgets.buttons import Button, CheckBox, Sign, Switch
from ..widgets.chips import Chips
from ..widgets.inputs import Choice, Input
from ..widgets.pick import PickNames

EXPRESSION_HELP = ("dialogs.match_help_title", "dialogs.match_help")


def help_button(field):
    """The question mark of a field, or None."""
    if field.help_body:
        return HelpButton(field.help_title, field.help_body)
    return HelpButton(*EXPRESSION_HELP) if field.kind == registry.EXPR else None


class Bound:
    """One setting on screen, tied to the form both ways."""

    def __init__(self, form, key, width=None, name="", unit=None, switch=False):
        """``switch``: a yes/no as on the Settings page, where the name stands beside it."""
        self.form, self.key, self.field = form, key, FIELDS[key]
        field = self.field
        other = registry.overriding_field(field)
        self.keys = {key, NEEDS.get(key), field.live_when, field.mirror_of, other and other.key} - {None, ""}
        self.tip, self.name = T(field.tip) if field.tip else "", name or questions.item_name(key)
        if field.kind == registry.BOOL:
            self.widget = Switch(self.name) if switch else CheckBox(self.name, self.tip)
            self.widget.clicked.connect(lambda on: form.put(key, on))
        elif field.kind == registry.CHOICE:
            self.widget = Choice([(value, filter_name(value)) for value in CLI_FILTERS], self.name, self.tip)
            self.widget.currentIndexChanged.connect(lambda _at: form.put(key, self.widget.currentData()))
        else:
            self.widget = self._input(width, unit)
        self.refresh()

    def _input(self, width, unit):
        field = self.field
        number = field.kind == registry.NUMBER and not field.length
        words = "length_width" if field.length else "text_width"
        out = Input(questions.field_unit(field)[0] if unit is None else unit,
                    width or ("number_width" if number else words), questions.example(self.key), self.name, self.tip,
                    number)
        # Checked while typing, so a mistake shows at the field and before Start.
        out.textEdited.connect(self._typed)
        out.editingFinished.connect(self.refresh)
        return out

    def _typed(self, text):
        self.form.put(self.key, self._meant(text))

    def _meant(self, text):
        return text if text.strip() else DEFAULT_SETTINGS[self.key]

    def _being_typed(self, value, fault):
        """Does a person write in it, and does it say what the form has? "1." is 1 already, and written
        anew it would lose the dot under their hands."""
        if not self.widget.hasFocus():
            return False
        text = self.widget.text()
        if fault:
            return text == self.form.typed[self.key]
        try:
            return read(self.field, self._meant(text)) == value
        except ValueError:
            return False

    def refresh(self):
        form, widget, key = self.form, self.widget, self.key
        fault = form.faults.get(key, "")
        value = self._meant_by(form.values)
        asleep, why = form.asleep(key)
        widget.setEnabled(not asleep)
        self._show(value, fault)
        waits = not fault and not asleep and form.unapplied(key)
        if not isinstance(widget, Switch):
            widget.set_waits(waits)
        if not fault:
            still = T("win.field.waits", was=said(self.field, self._meant_by(form.applied))) if waits else ""
            set_tip(widget, "\n\n".join(filter(None, (still, self.tip, T(why) if why else ""))), self.name)

    def _meant_by(self, values):
        """An upload field that is not used is the same as download, and says so."""
        same = self.field.mirror_of and self.form.dormant(self.key, values)
        return values[self.field.mirror_of if same else self.key]

    def _show(self, value, fault):
        widget, kind = self.widget, self.field.kind
        if kind == registry.BOOL:
            widget.setChecked(bool(value))      # tells nobody but the knob of a switch
            return
        blocked = widget.blockSignals(True)
        if kind == registry.CHOICE:
            widget.choose(value)
        else:
            if not self._being_typed(value, fault):
                widget.put(self.form.typed[self.key] if fault else shown(self.field, value))
            widget.set_fault(fault)
        widget.blockSignals(blocked)


class BoundOneOf:
    """Yes/no settings that exclude each other, asked as one question."""

    def __init__(self, form, item):
        self.form, self.item, self.name = form, item, questions.item_name(item)
        self.keys = set(questions.item_keys(item))
        self.widget = Choice([(key, T(words)) for key, words in questions.ONE_OF[item].choices], self.name)
        for key in self.keys:
            self.widget.setItemData(self.widget.findData(key), tip_html(T(FIELDS[key].tip)), Qt.ItemDataRole.ToolTipRole)
        self.widget.currentIndexChanged.connect(self._picked)
        self.refresh()

    def _picked(self, at):
        if at >= 0:
            self.form.put_all({key: key == self.widget.currentData() for key in self.keys})

    def refresh(self):
        on = [key for key in self.keys if self.form.values[key]]
        blocked = self.widget.blockSignals(True)
        # a file can hold two that exclude each other: both are said, and any choice ends it
        self.widget.setPlaceholderText(questions.chosen(self.item, self.form.values))
        one = on[0] if on else ""
        self.widget.setCurrentIndex(self.widget.findData(one) if len(on) < 2 else -1)
        self.widget.blockSignals(blocked)
        waits = any(self.form.unapplied(key) for key in self.keys)
        self.widget.set_waits(waits)
        still = T("win.field.waits", was=questions.chosen(self.item, self.form.applied)) if waits else ""
        tip = "\n\n".join(filter(None, (still, T(FIELDS[on[0]].tip) if on else "")))
        set_tip(self.widget, tip, self.name if tip else "")


class PickPrograms:
    """A list to tick instead of typing. What the field names already is ticked when it opens."""
    keys: frozenset = frozenset()

    def __init__(self, program, key):
        self.form, self.key = program.form, key
        self.widget = Button(T("win.pick.open"), "list", "inline", on_click=self._pick)

    def _pick(self):
        text = self.form.raw()[self.key]
        window = PickNames(self.widget.window(), T("win.pick.programs"), T("win.pick.programs_about"),
                           programs.running, T("win.pick.find_program"), lambda names: programs.named_in(text, names),
                           programs.told, T("win.pick.none"))
        picked = window.picked()
        if picked is not None:
            self.form.put(self.key, programs.choose_programs(text, picked, window.names.all))

    def refresh(self):
        """A button that opens a list: nothing in the form changes what it shows."""


class ReadyValues:
    """The values most people want. A second press takes the value back."""

    def __init__(self, program, key):
        self.form, self.key, self.keys = program.form, key, {key}
        self.widget = Chips(self._pick)
        self.widget.put([(value, shown(FIELDS[key], value)) for value in questions.READY[key]])
        self.refresh()

    def _now(self):
        """None while the field holds a mistake: the form keeps the last good value then."""
        return None if self.key in self.form.faults else self.form.values[self.key]

    def _pick(self, value):
        self.form.put(self.key, DEFAULT_SETTINGS[self.key] if self._now() == value else value)

    def refresh(self):
        self.widget.light(self._now())
        self.widget.setEnabled(not self.form.asleep(self.key)[0])


class RecentPrograms:
    """The programs of the last sessions, the newest first."""

    def __init__(self, program, key):
        self.last, self.form, self.key, self.keys = program.last_programs, program.form, key, {key}
        forget = Sign("cross", T("win.lately.forget"), self.last.forget)
        self.widget = Chips(lambda text: self.form.put(key, text), T("win.lately.title"), forget)
        self.refresh()

    def refresh(self):
        targets = self.last.targets
        self.widget.put([(text, " ".join(text.split())) for text in targets], str(self.form.raw()[self.key]).strip())
        self.widget.setVisible(bool(targets))


# Ways to fill a field without typing. They stand under it.
HELPERS = {"target": (PickPrograms, RecentPrograms), **dict.fromkeys(questions.READY, (ReadyValues,))}


@lru_cache(1)
def _names_width(_text, _letters, _size):
    names = [questions.item_name(item) for _tab, item in questions.items_by_tab()
             if item in questions.ONE_OF or FIELDS[item].kind != registry.BOOL]
    names += [field_name(name) for _down, _up, name, _about in questions.all_link_rows()]
    return max(map(text_width, names)) + 2


def label_column():
    """One line for the fields of every card, wherever the longest name of a setting ends in this
    language and in these letters. A name longer than the most it may take goes on in a second line."""
    wanted = _names_width(T("win.link.speed"), theme.active["font"], px("font_body"))
    return min(max(px("label_column"), wanted), px("label_most"))


def caption(text, tip=""):
    """The name before a field."""
    out = label(text, ink="soft", wrap=True, tip=tip)
    out.setMaximumWidth(px("label_most"))
    return out


class FaultLine:
    """Under a field: what is wrong with it. No room while nothing is."""

    def __init__(self, form, *own, keys=()):
        """``own``: the settings it speaks for. ``keys``: those whose change can end a mistake in them."""
        self.form, self.own, self.keys = form, own, {*own, *keys}
        self.widget = label("", role="caption", ink="bad", wrap=True)
        self.refresh()

    def refresh(self):
        fault = next((self.form.faults[key] for key in self.own if key in self.form.faults), "")
        self.widget.setText(fault)
        self.widget.setVisible(bool(fault))


class FormGrid(QWidget):
    """A label column and a value column, the same in every card. Rows come from the registry."""

    def __init__(self, program, items):
        super().__init__()
        self.program, self.form, self.bound = program, program.form, []
        self.around = []                # (a control, the words of its line)
        # a card of nothing but check boxes has no names to stand beside: they begin at its edge
        self.named = any(self._has_name(item) for item in items)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(px("space_m") if self.named else 0)
        self.grid.setVerticalSpacing(px("space_s"))
        self.grid.setColumnMinimumWidth(0, label_column() if self.named else 0)
        self.grid.setColumnStretch(1, 1)
        for item in items:
            self._put(item)

    @staticmethod
    def _has_name(item):
        return item in questions.ONE_OF or FIELDS[item].kind != registry.BOOL

    def _put(self, item):
        one = BoundOneOf(self.form, item) if item in questions.ONE_OF else Bound(self.form, item)
        line = self.grid.rowCount()
        named = self._has_name(item)
        name = QWidget()
        if named:
            name = caption(one.name, "" if item in questions.ONE_OF else one.tip)
            name.setBuddy(one.widget)
        self.grid.addWidget(name, line, 0)          # Qt gives no gap beside an empty column
        told, words = self._told(one.widget, item)
        self.grid.addLayout(told, line, 1)
        self.around.append((one.widget, (name, words)))
        self._dim()
        fault = FaultLine(self.form, *questions.item_keys(item), keys=one.keys)
        self.grid.addWidget(fault.widget, line + 1, 1)
        self.bound += [one, fault]
        for at, helper in enumerate(HELPERS.get(item, ()), 2):
            under = helper(self.program, item)
            chips = isinstance(under.widget, Chips)     # it needs the whole width to know how many fit
            self.grid.addWidget(under.widget, line + at, 1,
                                Qt.AlignmentFlag(0) if chips else Qt.AlignmentFlag.AlignLeft)
            self.bound.append(under)

    @staticmethod
    def _told(widget, item):
        """A control and, beside it, what it does."""
        field = FIELDS.get(item)
        said = T(questions.SAID[item]) if item in questions.SAID else ""
        if not said and field is not None and field.kind == registry.NUMBER:
            said = T(field.hint) if field.hint else questions.field_unit(field)[1]
        mark = help_button(field) if field is not None else None
        words = ElidedLabel(said, ink="muted", role="caption")
        out = row(widget, *([mark] if mark else ()), words)
        out.setStretch(out.count() - 1, 1)      # the control takes its own width, the words what is left
        return out, words

    def refresh(self, keys):
        for one in self.bound:
            if keys is None or keys & set(one.keys):
                one.refresh()
        self._dim()

    def _dim(self):
        """A control that sleeps, its name and what it does: one line, so all of it is grey."""
        for control, words in self.around:
            for one in words:
                one.setEnabled(control.isEnabled())


class Rare(Folding):
    """A part of the form that is folded away until a person needs it. It opens by itself for a mistake in it."""

    def __init__(self, program, name, words, keys, make, opened=False):
        """``name``: what it is remembered by. ``words``: its title and what is inside. ``make()``: that."""
        self.program, self.keys = program, set(keys)
        # what is said on its line changes with these too: "separate upload" decides what the upload values mean
        self.told_by = self.keys | {FIELDS[key].live_when for key in keys if key in FIELDS} - {None, ""}
        super().__init__(*words, make, lambda on: program.open_cards.put(name, on),
                         opened or program.open_cards.has(name))
        self.refresh(None)

    def refresh(self, keys):
        if self.inside is not None:
            self.inside.refresh(keys)
        if keys is None or keys & self.told_by or not keys:
            if self.keys & set(self.program.form.faults) and not self.opened:
                self.open()
            self.say(set_in(self.program, self.keys))


class LinkBlock(QWidget):
    """Rows of the link: names on the left, download and upload side by side, a word of help."""

    def __init__(self, program, rows, headed=True):
        """``headed``: with the names of the two directions above."""
        super().__init__()
        self.program, self.form, self.bound, self.speeds = program, program.form, [], None
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(px("space_m"))
        self.grid.setVerticalSpacing(px("space_row"))
        self.grid.setColumnMinimumWidth(0, label_column())
        self.grid.setColumnStretch(3, 1)
        self.same = []                  # (an upload field, the words in its place while it only repeats download)
        for column, (icon, text) in enumerate((("arrow_down", "win.link.download"), ("arrow_up", "win.link.upload")), 1):
            self.grid.setColumnMinimumWidth(column, px("number_width"))
            if headed:
                self.grid.addLayout(row(Icon(icon, "text_muted", "icon_small"),
                                        label(T(text), role="caption", ink="muted"),
                                        gap="space_xs", stretch_last=True), 0, column)
        for down, up, name, about in rows:
            self._put(down, up, field_name(name), about)
        self.refresh(None)              # an upload field and the words in its place share one cell

    def _put(self, down, up, name, about):
        line = self.grid.rowCount()
        self.grid.addWidget(caption(name, T(FIELDS[down].tip)), line, 0)
        for column, key in enumerate((down, up), 1):
            if key:
                side = T("win.link.download" if key == down else "win.link.upload")
                self.bound.append(Bound(self.form, key, name=f"{name}, {side}" if up else name))
                self.grid.addWidget(self.bound[-1].widget, line, column)
        if up and FIELDS[up].mirror_of:
            words = ElidedLabel(T("win.link.same"), ink="muted", role="caption")
            words.setFixedSize(px("number_width"), px("control_height"))
            self.grid.addWidget(words, line, 2)
            self.same.append((self.bound[-1], words))
        mark = None if up else help_button(FIELDS[down])
        if mark is not None:
            self.grid.addWidget(mark, line, 2, Qt.AlignmentFlag.AlignLeft)
        words = ElidedLabel(T(about), ink="muted", role="caption")
        self.grid.addWidget(words, line, 3)
        if down == "down":
            self.speeds = (words, T(about))
        fault = FaultLine(self.form, *filter(None, (down, up)))
        self.grid.addWidget(fault.widget, line + 1, 1, 1, 3)
        self.bound.append(fault)

    def refresh(self, keys):
        for one in self.bound:
            if keys is None or keys & set(one.keys):
                one.refresh()
        for field, words in self.same:
            alone = self.form.dormant(field.key)
            field.widget.setVisible(not alone)
            words.setVisible(alone)
        if self.speeds is not None:
            self._convert()

    def _convert(self):
        """The fields are in KB/s, the unit of the program. The same in another unit stands beside: in the one a
        person chose, or in the larger one the networks above are written in."""
        words, about = self.speeds
        prefs, values = self.program.prefs, self.form.values
        pair = values["down"], values["up"]
        said = both_ways(*map(prefs.short_speed, pair)) if prefs.factor == 1 else prefs.both(pair)
        other = prefs.factor != 1 or any(prefs.short_speed(one) != prefs.speed(one) for one in pair)
        words.setText(f"{T('fields.rate_converted', value=said)}  {about}" if other and any(pair) else about)


class LinkGrid(QWidget):
    """What the link does. ``asym`` is the box for the card's corner."""

    def __init__(self, program, opened=False):
        super().__init__()
        self.asym = Bound(program.form, "asym")
        self.first = LinkBlock(program, questions.LINK_FIRST)
        inside = ", ".join(field_name(name) for _down, _up, name, _about in questions.LINK_MORE)
        self.more = Rare(program, "link_more", (T("win.link.more"), inside),
                         questions.link_keys(questions.LINK_MORE),
                         lambda: LinkBlock(program, questions.LINK_MORE, headed=False), opened)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(px("space_s"))
        box.addWidget(self.first)
        box.addWidget(self.more)
        self.refresh(None)

    def refresh(self, keys):
        self.asym.refresh()
        self.first.refresh(keys)
        self.more.refresh(keys)
