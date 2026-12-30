"""How long something takes, as the window says it."""
import math

from ...i18n import T
from ...utils import clock_duration

MINUTE, HOUR, DAY = 60, 3600, 86400


def face(seconds, round_up=False):
    """A running clock: ``4:32``, ``1:02:03``, and from a day on ``3 d 2:12:05``: nobody wants to divide 74
    hours by 24. ``round_up`` is for a countdown, as in ``utils.clock_duration``."""
    value = max(0.0, float(seconds or 0))
    whole = math.ceil(value) if round_up else int(value)
    if whole < DAY:
        return clock_duration(whole)
    days, rest = divmod(whole, DAY)
    hours, rest = divmod(rest, HOUR)
    return T("win.time.days", days=days, time=f"{hours}:{rest // MINUTE:02d}:{rest % MINUTE:02d}")


def moment(seconds):
    """When an event was, on a clock. As the list of events rounds it: what is 12.0 there is 0:12 here."""
    return face(round(seconds, 1))


def lasted(seconds):
    """How long it took. Below a minute with a tenth: "0:00" would say that nothing happened."""
    value = max(0.0, float(seconds or 0))
    if value >= MINUTE:
        return face(value)
    tenths = math.floor(value * 10 + 1e-6) / 10     # 59.96 is not yet a minute
    return f"{tenths:.1f} s" if tenths else "< 0.1 s"
