"""Pure input validators shared by the GUI, the CLI and the config loader.

The rule mirrors ``matchers.py``: parsing/validation lives in exactly one
place, raises a *translated* ``ValueError`` (keys ``errors.*``) and never
depends on tkinter. The GUI shows the message under the field, the CLI turns
it into ``error: ...`` and the config loader into ``errors.bad_config_value``.
"""
import math
import re
from typing import Optional

from .i18n import field_name, translate
from .utils import length_text, number_string


def finite_number(value: object) -> Optional[float]:
    """A finite number read from user text or a JSON value, decimal comma included - or None.

    The one place the comma rule lives (owner decision D-3): ``"2,5"`` is 2.5 and
    ``"10,000"`` is ten, because the comma is a decimal separator and thousands
    are never grouped. ``parse_number`` refuses on None, ``number_or_zero`` reads
    it as zero; two copies of the rule is how the preview strip came to read a
    value the engine accepted as no value at all (external review P1-7).

    Through the TEXT for a JSON value too: ``float()`` of a whole number too long for
    one raises OverflowError, which no caller expects, and of its digits is infinity.
    """
    try:
        text = str("" if value is None else value).strip().replace(",", ".")
        number = float(text)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def number_or_zero(value: object) -> float:
    """``value`` read exactly as ``parse_number`` reads it, or 0.0 where it refuses.

    For text that DESCRIBES the form instead of validating it - the preview
    strip - which has to say what the engine will get. A field it refuses is 0
    here, and the field itself is the one that says why.
    """
    number = finite_number(value)
    return 0.0 if number is None else number


# A length of time as people write one: ``1:30`` and ``1:30:00`` like the clock of a session, or
# ``1h 30m`` with each unit at most once and the longest first.
_CLOCK = re.compile(r"(?:(\d+):([0-5]\d)|(\d+)):([0-5]\d)", re.ASCII)
_AMOUNT = r"(\d+(?:[.,]\d+)?(?:e-?\d+)?)\s*"      # 1e-05 is how a tiny number is written
_UNITS = re.compile(
    rf"(?:{_AMOUNT}h(?:ours?|rs?)?)?\s*(?:{_AMOUNT}m(?:in(?:ute)?s?)?)?\s*(?:{_AMOUNT}s(?:ec(?:ond)?s?)?)?",
    re.ASCII | re.IGNORECASE)
_LONGEST_LENGTH = 40            # signs; longer than anything a person writes for a time


def seconds_from(value: object) -> Optional[float]:
    """A length of time in seconds, or None: a plain number is seconds, as everywhere in the program.

    ``1:30`` is a minute and a half, because the program's own clocks read that way
    (``utils.clock_duration``). ``utils.length_text`` writes what this reads.
    """
    number = finite_number(value)
    if number is not None:
        return number
    text = str("" if value is None else value).strip()
    if not text or len(text) > _LONGEST_LENGTH:
        return None
    clock = _CLOCK.fullmatch(text)
    if clock:
        hours, minutes, alone, seconds = clock.groups()
        return float(int(hours or 0) * 3600 + int(minutes or alone) * 60 + int(seconds))
    units = _UNITS.fullmatch(text)
    if units is None:
        return None
    seconds = sum(float((amount or "0").replace(",", ".")) * size
                  for amount, size in zip(units.groups(), (3600, 60, 1), strict=True))
    return seconds if math.isfinite(seconds) else None      # 0 would mean "no limit"


def parse_length(value, field_key=None, bounds=None, lang=None):
    """:func:`parse_number` for a setting that is a length of time (``Field.length``)."""
    name = field_name(field_key, lang) if field_key else ""
    seconds = seconds_from(value)
    if seconds is None:
        raise ValueError(translate("errors.field_length", lang, name=name))
    return _within(seconds, bounds, name, lang, length_text)


def parse_number(value, field_key=None, bounds=None, lang=None):
    """Parse a user-entered number and check it against ``bounds``.

    ``field_key`` is an i18n key used to name the field in the error message;
    ``bounds`` is an inclusive ``(min, max)`` pair (either side may be None).
    Returns a ``float``. Raises a translated ``ValueError``.
    """
    # The label carries a colon for the form ("Latency:"); a sentence naming the
    # field must not (`Field 'Latency:' must be...`). One place strips it.
    name = field_name(field_key, lang) if field_key else ""
    number = finite_number(value)
    if number is None:                  # not a number, or NaN / infinity
        raise ValueError(translate("errors.field_number", lang, name=name))
    return _within(number, bounds, name, lang, number_string)


def _within(number, bounds, name, lang, said):
    """``number`` when it is inside ``bounds``, else the error, with its ends as ``said`` writes them."""
    if bounds:
        low, high = bounds
        if (low is not None and number < low) or (high is not None and number > high):
            raise ValueError(translate(
                "errors.field_range", lang, name=name,
                min=said(low) if low is not None else "-",
                max=said(high) if high is not None else "-"))
    return number


# Past this a float no longer holds every whole number exactly, so a seed written
# as one would not repeat the run it came from.
_EXACT_FLOAT_INT = 2 ** 53


def parse_seed(value, lang=None):
    """Parse the reproducibility seed as an int: empty, None and -1 mean "random" (-1).

    A whole number written as a float - ``42.0``, which ``--save-config`` used to
    write - is that number (owner decision D-22). A fraction, a bool, or a float
    too large to be exact is refused: ``1.9`` used to become 1 in silence, and a
    config file's ``42`` came back as ``42.0``, which this very function then
    refused in the form, so START stayed blocked (external review P2-5).
    """
    error = ValueError(translate("errors.seed_integer", lang))
    if isinstance(value, bool):
        raise error
    if isinstance(value, float):
        if not value.is_integer() or abs(value) > _EXACT_FLOAT_INT:   # also NaN, inf
            raise error
        return int(value)
    if isinstance(value, int):
        return value
    text = str("" if value is None else value).strip()
    if not text or text == "-1":
        return -1
    try:
        return int(text)
    except (TypeError, ValueError) as exc:
        raise error from exc


def parse_bool(value, field_key=None, lang=None):
    """A switch: ``true`` / ``false``, or the numbers 0 and 1 (owner decision D-21).

    A string is refused, ``"false"`` included. ``bool("false")`` is True, which is
    how ``"lan_mode": "false"`` in a config file TURNED ON the mode that cuts all
    public traffic while ``--dry-run`` called the file valid (external review P1-2).
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    name = field_name(field_key, lang) if field_key else ""
    raise ValueError(translate("errors.field_bool", lang, name=name))


def parse_choice(value, choices, field_key=None, lang=None):
    """One of ``choices``, exactly (surrounding spaces aside) - anything else refused.

    The traffic filter took any text: ``"tcpp"`` passed ``--dry-run`` and failed at
    the driver, ``null`` became the text ``"None"``, and ``"outbound"`` went to
    WinDivert as a raw filter nobody documented (external review P2-4).
    """
    text = value.strip() if isinstance(value, str) else None
    if text in choices:
        return text
    name = field_name(field_key, lang) if field_key else ""
    raise ValueError(translate("errors.field_choice", lang, name=name,
                               choices=", ".join(choices)))
