"""Looking a name up without being held by it - no tkinter.

The system's lookup has no timeout and cannot be cut short: with a DNS server that does not
answer it is 10 to 20 seconds. Ping, the NAT and STUN tool and the Port scan each have one
worker, so a Stop pressed meanwhile did nothing, and the next Start waited behind the name
nobody wanted any more.

So the lookup runs beside the worker and Stop walks away from it. What it answers later goes
nowhere: only the call that asked could take it, and that call is over.
"""
import threading

POLL_S = 0.05               # how soon a Stop is noticed
MOST_AT_ONCE = 8            # lookups running, the ones walked away from included

_places = threading.BoundedSemaphore(MOST_AT_ONCE)


def look_up(ask, wanted=None):
    """``ask()``: its answer, or the exception it ended with - or None as soon as
    ``wanted()`` says no. Without ``wanted`` there is nobody to stop it: asked here.

    On a worker. Past ``MOST_AT_ONCE`` a lookup waits for a place, and Stop ends that
    wait too: pressing Start and Stop over a dead DNS server cannot pile threads up."""
    if wanted is None:
        return ask()
    while not _places.acquire(timeout=POLL_S):
        if not wanted():
            return None
    answer, over = [], threading.Event()

    def run():
        try:
            answer.append((ask(), None))
        except BaseException as exc:        # carried to the caller, whatever it is
            answer.append((None, exc))
        finally:
            _places.release()
            over.set()

    try:
        threading.Thread(target=run, name="name-lookup", daemon=True).start()
    except BaseException:
        _places.release()                   # no thread, so nobody else would
        raise
    while not over.wait(POLL_S):
        if not wanted():
            return None
    found, error = answer[0]
    if error is not None:
        raise error
    return found
