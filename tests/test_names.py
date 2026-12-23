"""``beantester/nettools/names.py`` and what its callers do with it: a name looked up beside
the worker, so Stop does not wait for a DNS server, and only to one computer's address."""
import socket
import threading
import time

import pytest

from beantester.nettools import Refused, names, nat, ping
from fakes import check


class _Held:
    """A lookup that answers when let go, as with a DNS server that does not."""

    def __init__(self):
        self.asked, self.let_go = threading.Event(), threading.Event()
        self.over = 0

    def __call__(self, *_about):
        self.asked.set()
        self.let_go.wait(120)
        self.over += 1
        return [(socket.AF_INET, 0, 0, "", ("192.0.2.10", 0))]


@pytest.fixture
def held():
    made = _Held()
    yield made
    made.let_go.set()


def test_the_answer_or_the_error_comes_through():
    for wanted in (None, lambda: True):
        check("the answer", names.look_up(lambda: ["here"], wanted) == ["here"])
        with pytest.raises(socket.gaierror):
            names.look_up(lambda: (_ for _ in ()).throw(socket.gaierror(11001, "no")), wanted)
    check("nothing is left holding a place", _free_places() == names.MOST_AT_ONCE)


def test_stop_walks_away_from_a_lookup_that_does_not_answer(held):
    began = time.monotonic()
    check("nothing comes of it",
          names.look_up(held, lambda: not held.asked.is_set()) is None)
    check("at once, with the lookup still out",
          held.over == 0 and time.monotonic() - began < 5, f"({time.monotonic() - began:.1f} s)")


def test_lookups_walked_away_from_have_a_limit_and_give_their_places_back(held):
    for _ in range(names.MOST_AT_ONCE):
        held.asked.clear()
        names.look_up(held, lambda: not held.asked.is_set())
    check("all places are taken by lookups nobody waits for", _free_places() == 0)
    asked, polls = [], []
    out = names.look_up(lambda: asked.append(1), lambda: polls.append(1) or len(polls) < 3)
    check("one more waits, is never asked, and Stop ends the wait",
          out is None and asked == [] and len(polls) == 3, f"({out}, {asked}, {polls})")
    held.let_go.set()
    check("their places come back once they answer",
          names.look_up(lambda: "answer", lambda: True) == "answer")
    deadline = time.monotonic() + 30
    while _free_places() < names.MOST_AT_ONCE and time.monotonic() < deadline:
        time.sleep(0.01)
    check("every one of them", _free_places() == names.MOST_AT_ONCE, f"({_free_places()})")


def _free_places():
    taken = 0
    while names._places.acquire(blocking=False):
        taken += 1
    for _ in range(taken):
        names._places.release()
    return taken


def _answers(*addresses):
    def lookup(_name):
        return [(socket.AF_INET6 if ":" in a else socket.AF_INET, 0, 0, "",
                 (a, 0, 0, 0) if ":" in a else (a, 0)) for a in addresses]
    return lookup


@pytest.mark.parametrize("address", ["0.0.0.0", "255.255.255.255", "224.0.0.1", "::", "ff02::1"])
@pytest.mark.parametrize("refusals", [ping.REFUSALS, "tools.portscan.refused."])
def test_a_name_that_leads_to_no_one_computer_is_refused_like_the_address(address, refusals):
    """A DNS filter answers 0.0.0.0 for a name it blocks, and Linux pings this computer for it."""
    with pytest.raises(Refused):
        ping.parse(address, refusals)
    with pytest.raises(Refused) as refused:
        ping.resolve(ping.parse("blocked.test"), _answers(address), refusals)
    check("said with the name and what it led to",
          refused.value.user_key == f"{refusals}name_not_one"
          and refused.value.user_args == {"name": "blocked.test", "address": address},
          f"({refused.value.user_key}, {refused.value.user_args})")


def test_the_first_answer_that_is_one_computer_is_taken():
    lookup = _answers("0.0.0.0", "224.0.0.1", "192.0.2.7", "192.0.2.8")
    check("ping and port scan",
          ping.resolve(ping.parse("mixed.test"), lookup).address == "192.0.2.7")

    class Net:
        def __init__(self, *addresses):
            self.lookup = lambda name, port: [
                (family, where[0]) for family, *_, where in _answers(*addresses)(name)]
    server = nat.parse_server("stun.test", "stun")
    check("NAT and STUN", nat.lookup(server, Net("0.0.0.0", "192.0.2.7")).address == "192.0.2.7")
    check("NAT and STUN: none of them", nat.lookup(server, Net("0.0.0.0", "::")) is None)


def test_each_tool_lets_go_of_its_lookup_when_stopped(held):
    wanted = lambda: not held.asked.is_set()                    # noqa: E731
    target = ping.parse("slow.test")
    check("ping: no address, nothing to send to",
          ping.resolve(target, held, wanted=wanted) == target)

    class Net:
        lookup = held
    held.asked.clear()
    check("NAT and STUN", nat.lookup(nat.parse_server("slow.test", "stun"), Net, wanted) is None)
    check("the lookups are still out", held.over == 0)
