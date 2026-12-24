"""Asking many addresses at once, without being held by a slow one - no tkinter.

A ping of an address that does not answer takes its whole wait, and a name lookup over a dead
DNS server 10 to 20 seconds. One after another, ten devices would take minutes. So the calls
run beside each other on threads of their own, and the one who asked walks away when a person
presses Stop or the time given is up: what a thread learns after that goes nowhere.
"""
import threading
import time

from .. import crashlog

POLL_S = 0.05               # how soon a Stop is noticed


def together(work, items, at_once=16, wanted=None, within_s=None, clock=time.monotonic):
    """``[work(item), ...]`` in the order of ``items``, ``at_once`` calls at a time.

    ``None`` stands for an item whose call was not made or not over when ``wanted()`` said
    no or ``within_s`` passed, and for one whose call raised (noted in the crash log): one
    bad address must not cost the others their answers. No call starts after a Stop, but one
    under way goes on: work that sends more than once asks ``wanted`` itself. On a worker."""
    ends = None if within_s is None else clock() + within_s

    def go_on():
        return (wanted is None or wanted()) and (ends is None or clock() < ends)
    return _Calls(work, list(items), go_on).answers(at_once)


class _Calls:
    """The calls of one ``together``, and the threads that make them."""

    def __init__(self, work, items, go_on):
        self._work, self._go_on = work, go_on
        self._answers = [None] * len(items)
        self._waiting = iter(enumerate(items))
        self._lock, self._over = threading.Lock(), threading.Event()
        self._working, self._ended = 0, False

    def _next(self):
        """The next ``(number, item)``, or None when there is no other or it is over."""
        if not self._go_on():
            return None
        with self._lock:
            return None if self._ended else next(self._waiting, None)

    def _make(self):
        while (one := self._next()) is not None:
            number, item = one
            try:
                self._answers[number] = self._work(item)
            except Exception as exc:
                crashlog.note(exc, "nettools.together")
        with self._lock:
            self._working -= 1
            if not self._working:
                self._over.set()

    def answers(self, at_once):
        self._working = min(at_once, len(self._answers))
        threads = [threading.Thread(target=self._make, name="ask", daemon=True)
                   for _ in range(self._working)]
        for thread in threads:
            thread.start()
        while threads and not self._over.wait(POLL_S):
            if not self._go_on():
                break
        with self._lock:
            self._ended = True      # a thread still inside a call starts no other
            return list(self._answers)
