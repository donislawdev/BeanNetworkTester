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
    bad address must not cost the others their answers. On a worker."""
    items = list(items)
    answers = [None] * len(items)
    waiting = iter(enumerate(items))
    lock, over, left = threading.Lock(), threading.Event(), [0]
    ends = None if within_s is None else clock() + within_s
    ended = [False]

    def run():
        while True:
            with lock:
                at, item = (None, None) if ended[0] else next(waiting, (None, None))
            if at is None:
                break
            try:
                answers[at] = work(item)
            except Exception as exc:
                crashlog.note(exc, "nettools.together")
        with lock:
            left[0] -= 1
            if not left[0]:
                over.set()

    if not items:
        return answers
    threads = [threading.Thread(target=run, name="ask", daemon=True)
               for _ in range(min(at_once, len(items)))]
    left[0] = len(threads)
    for thread in threads:
        thread.start()
    while not over.wait(POLL_S):
        if (wanted is not None and not wanted()) or (ends is not None and clock() >= ends):
            break
    with lock:
        ended[0] = True         # a thread still inside a call starts no other
        return list(answers)
