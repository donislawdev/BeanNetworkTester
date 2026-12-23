"""The warnings about packets this tool lost itself (``beantester/ownloss.py``).

They have two ways to fail a person: a line per packet, which freezes the window that shows
the log, and silence about the rarer of two losses because the common one spoke first.
"""
import pytest

from beantester import ownloss
from beantester.i18n import T
from fakes import check

STATS = {"drop_overflow": 7, "drop_send": 3}


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now


@pytest.fixture
def loss(monkeypatch):
    """An ``OwnLoss`` with its clock, its log lines and its events in reach."""
    clock, lines, events = _Clock(), [], []
    monkeypatch.setattr(ownloss, "time", clock)
    made = ownloss.OwnLoss(lines.append, lambda kind, text: events.append((kind, text)))
    made.clock, made.lines, made.events = clock, lines, events
    return made


def _say(loss, kind):
    {"overflow": lambda: loss.overflow(STATS, 20000, 29 * 1048576),
     "send": lambda: loss.send_failed(STATS, OSError("busy")),
     "reset": lambda: loss.reset_failed(OSError("busy"))}[kind]()


@pytest.mark.parametrize("kind", ["overflow", "send", "reset"])
def test_each_kind_speaks_once_per_interval(loss, kind):
    for _ in range(100):
        _say(loss, kind)
    check(f"{kind}: a hundred packets make one line", len(loss.lines) == 1, f"({loss.lines})")

    loss.clock.now += ownloss.WARN_S - 0.1
    _say(loss, kind)
    check(f"{kind}: still quiet just before the interval is over", len(loss.lines) == 1, "")

    loss.clock.now += 0.2
    _say(loss, kind)
    check(f"{kind}: and it speaks again after it", len(loss.lines) == 2, f"({loss.lines})")


def test_a_burst_of_one_kind_does_not_silence_another(loss):
    for _ in range(50):
        _say(loss, "send")
    _say(loss, "reset")
    _say(loss, "overflow")
    check("all three were said", len(loss.lines) == 3, f"({loss.lines})")


def test_the_line_carries_the_count_and_only_the_first_reaches_the_report(loss):
    _say(loss, "overflow")
    loss.clock.now += ownloss.WARN_S + 1
    _say(loss, "overflow")
    check("the line says how many and how long the queue is",
          loss.lines[0] == T("log.queue_overflow", n=7, q=20000, mb=29), f"({loss.lines[0]!r})")
    check("one event for the report, not one per line",
          loss.events == [("WARN", "events.queue_overflow")], f"({loss.events})")


def test_a_new_session_may_speak_at_once(loss):
    _say(loss, "send")
    loss.reset()
    _say(loss, "send")
    check("the second session said it too", len(loss.lines) == 2, f"({loss.lines})")
    check("and its own report carries it", len(loss.events) == 2, f"({loss.events})")
