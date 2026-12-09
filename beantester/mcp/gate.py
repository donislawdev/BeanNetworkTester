"""The two switches an assistant needs, read where the window keeps them.

Both live in the window's state file (``paths.UI_STATE_FILE``) as preferences
(``gui/prefs.py``), so the only way to turn one on is the Settings window - or
an edit to that file, which needs the same account that could run this program
directly anyway. They are read again for every request: turning a switch off
takes effect at the next call, with no restart and nothing to signal.

Everything here fails closed. A missing file, one that cannot be read, one that
is not a JSON object, and a value that is anything but ``true`` all mean off.
The file is read with ``jsonfile.load_json`` and never ``read_json``: that one
moves a broken file aside, and this process must never change the window's
files, least of all because of a problem it is only reporting.
"""
from typing import NamedTuple, Optional

from .. import jsonfile, paths

READ = "mcp_read"     # read and plan: status, presets, what a test would do
ACT = "mcp_act"       # run tests and send network probes; needs READ as well


class Levels(NamedTuple):
    read: bool
    act: bool
    problem: str        # why the file could not be read; "" when it could (or is absent)
    language: str       # the window's language for messages to the person; "" = detect


def reason(exc: Exception) -> str:
    """Why a file could not be read, without the file's path.

    An ``OSError`` names its file, and the path to the person's files holds their
    account name - which would reach the AI service with the answer. The system's
    own words for the error say what went wrong without it. ``jsonfile.load_json``
    raises ``ValueError`` about the content only, never the path.
    """
    if isinstance(exc, OSError):
        return exc.strerror or type(exc).__name__
    return str(exc)


def read_levels(path: Optional[str] = None) -> Levels:
    """What the person allows right now. Every doubt is "off"."""
    # Imported here: the key format belongs to the preference registry, and the
    # registry is not needed until the first request.
    from ..gui.prefs import ui_key

    try:
        data = jsonfile.load_json(path or paths.UI_STATE_FILE)
    except FileNotFoundError:
        return Levels(False, False, "", "")
    except (OSError, ValueError) as exc:
        return Levels(False, False, f"the settings file could not be read: {reason(exc)}", "")
    if not isinstance(data, dict):
        return Levels(False, False, "the settings file does not hold an object", "")
    read = data.get(ui_key(READ)) is True
    act = read and data.get(ui_key(ACT)) is True
    language = data.get("language")
    return Levels(read, act, "", language if isinstance(language, str) else "")


def label_key(switch: str) -> str:
    """The i18n key of a switch's label in Settings: the preference registry's own."""
    from ..gui.prefs import PREFS_BY_KEY
    return PREFS_BY_KEY[switch].label


def person_language(levels: Levels) -> str:
    """The language words for the PERSON are said in: the window's, or the system's
    when the window has stored none. Never the process's own: ``server.serve``
    makes that English, for the words the model reads."""
    from .. import i18n
    return levels.language or i18n.detect_language()


def refusal(levels: Levels, switch: str) -> str:
    """The sentence that names the switch to turn on, in the person's language.

    For the person as much as for the model: a client shows it when it cannot
    connect, and a model passes it on.
    """
    from .. import i18n
    lang = person_language(levels)
    return i18n.translate("prefs.mcp_read_off" if switch == READ else "prefs.mcp_act_off", lang,
                          switch=i18n.translate(label_key(switch), lang),
                          where=i18n.translate("prefs.mcp_where_switches", lang))
