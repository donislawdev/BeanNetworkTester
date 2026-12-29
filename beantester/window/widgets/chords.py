"""Between the program's own names of keys (``hotkeys.py``: "Ctrl+Shift+E") and the keys of Qt, and the
box a person presses a shortcut in."""
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence

from ...hotkeys import MODIFIERS, NAMED_KEYS, Chord, ChordError
from ...i18n import T
from .inputs import Input

_SPELT = {"PageUp": "PgUp", "PageDown": "PgDown", "Delete": "Del", "Insert": "Ins", "Escape": "Esc"}
# one name of a person's key, several keys of Qt: the Enter beside the numbers is another one
_ALSO = {"Enter": ("Return", "Enter"), "Tab": ("Tab", "Backtab")}
_KEYS = {getattr(Qt.Key, "Key_" + spelt): name for name in NAMED_KEYS if len(name) > 1
         for spelt in _ALSO.get(name, (name,))}
_KEYS.update({Qt.Key.Key_Comma: ",", Qt.Key.Key_Period: ".", Qt.Key.Key_Minus: "-"})
_HELD = {"Ctrl": Qt.KeyboardModifier.ControlModifier, "Alt": Qt.KeyboardModifier.AltModifier,
         "Shift": Qt.KeyboardModifier.ShiftModifier, "Win": Qt.KeyboardModifier.MetaModifier}
_ALONE = {Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_AltGr, Qt.Key.Key_Shift, Qt.Key.Key_Meta,
          Qt.Key.Key_CapsLock, Qt.Key.Key_NumLock, Qt.Key.Key_ScrollLock, Qt.Key.Key_Super_L, Qt.Key.Key_Super_R}


def sequences(text):
    """What the window listens for, for keys written as "Ctrl+Enter". [] = no shortcut."""
    if not text:
        return []
    *held, key = text.split("+") if not text.endswith("+") else [*text[:-2].split("+"), "+"]
    return [QKeySequence("+".join([*held, spelt])) for spelt in _ALSO.get(key, (_SPELT.get(key, key),))]


def chord_of(event):
    """The keys a person holds, or None while they only hold Ctrl, Alt or Shift.

    ``ChordError`` for a key the program has no name for, such as a letter typed with AltGr."""
    key = event.key()
    if key in _ALONE:
        return None
    name = _KEYS.get(key)
    if name is None and (0x30 <= key <= 0x39 or 0x41 <= key <= 0x5A):
        name = chr(key)
    if name is None and Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24:
        name = f"F{key - Qt.Key.Key_F1 + 1}"
    if name is None:
        raise ChordError("unknown_key", name=event.text().strip() or "?")
    return Chord(tuple(mod for mod in MODIFIERS if event.modifiers() & _HELD[mod]), name)


class KeyBox(Input):
    """Shows the keys of an action, and takes other ones: click, then press them.

    ``take(chord)`` keeps them (None = none any more) or raises ``ChordError``, which goes to ``refused``."""

    def __init__(self, name, tip, take, refused):
        super().__init__("", "keys_width", T("prefs.shortcut_none"), name, tip)
        self.take, self.refused, self.text_kept = take, refused, ""
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setDragEnabled(False)
        self.setAcceptDrops(False)

    def put(self, text):
        self.text_kept = text
        if not self.hasFocus():
            super().put(self.text_kept)

    def event(self, event):
        """While the box waits for keys, they are not a shortcut of the window."""
        if event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        return super().event(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.setText("")
        self.setPlaceholderText(T("prefs.shortcut_press"))

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.setPlaceholderText(T("prefs.shortcut_none"))
        super().put(self.text_kept)

    def inputMethodEvent(self, event):
        event.ignore()                  # a letter composed of several keys is not a shortcut

    def keyPressEvent(self, event):
        try:
            keys = chord_of(event)
            if keys is None:            # only Ctrl, Alt or Shift so far
                return
            if keys.mods or keys.key != "Escape":
                self.take(None if not keys.mods and keys.key in ("Backspace", "Delete") else keys)
        except ChordError as error:
            self.refused(error)
            return
        self.clearFocus()
