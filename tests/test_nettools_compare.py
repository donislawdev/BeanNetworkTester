"""The Compare servers tool and the measuring under it (``beantester/nettools/compare.py``,
``reach.py``): what may be typed, who is asked and how, and which server is called best."""
import socket
import threading

import pytest
from hypothesis import given
from hypothesis import strategies as st

from beantester import icmp
from beantester.nettools import Refused, compare, order, ping, reach
from fakes import check
from fuzzing import inputs, ip_term


# -- what was typed ------------------------------------------------------------------------ #
@pytest.mark.parametrize("typed, name, address, port", [
    ("192.0.2.1", "", "192.0.2.1", 0), ("example.com:443", "example.com", "", 443), ("192.0.2.1:80", "", "192.0.2.1", 80),
    ("2001:db8::1", "", "2001:db8::1", 0), ("[2001:db8::1]", "", "2001:db8::1", 0),
    ("[2001:db8::1]:25565", "", "2001:db8::1", 25565)])
def test_an_address_a_name_and_a_port(typed, name, address, port):
    place = reach.parse(typed)
    check("read", (place.target.name, place.address, place.port) == (name, address, port), f"({place})")


@pytest.mark.parametrize("typed", ["example.com:", "example.com:0", "example.com:65536", "example.com:abc",
                                   "example.com:-1", "[2001:db8::1]:", "[2001:db8::1]x", "example.com:٣", "999.1.1.1", "[]", "a b"])
def test_what_is_not_one_is_refused_with_a_sentence(typed):
    with pytest.raises(Refused):
        reach.parse(typed)


@inputs(400)
@given(text=st.text(max_size=20) | st.text(alphabet="[]:.0129af, ", max_size=20) | ip_term)
def test_any_text_is_a_place_or_a_sentence(text):
    try:
        place = reach.parse(text)
    except Refused as refused:
        assert refused.user_key.startswith("tools.")
    else:
        assert 0 <= place.port < 65536 and bool(place.address) != bool(place.target.name)


@inputs(200)
@given(text=st.text(alphabet="[]:.,; ab019", max_size=60) | st.lists(ip_term, max_size=25).map(" ".join))
def test_any_list_is_a_few_places_or_a_sentence(text):
    try:
        places = compare.parse(text)
    except Refused as refused:
        check("said by a text of the program", refused.user_key.startswith("tools."), f"({refused.user_key})")
        return
    check("between one and the most", 1 <= len(places) <= compare.MOST, f"({len(places)})")
    check("each once", len({(p.target.name or p.address, p.port) for p in places}) == len(places), f"({places})")


def test_a_list_is_read_once_each_in_its_order():
    places = compare.parse(" 192.0.2.1, example.com;192.0.2.1\nexample.com:80  EXAMPLE.com ")
    check("three", [p.typed for p in places] == ["192.0.2.1", "example.com", "example.com:80"],
          f"({[p.typed for p in places]})")
    for text, key in (("  ,; ", "tools.compare.refused_none"),
                      (" ".join(f"192.0.2.{n}" for n in range(21)), "tools.compare.refused_many")):
        with pytest.raises(Refused) as refused:
            compare.parse(text)
        check(key, refused.value.user_key == key)


# -- one question ----------------------------------------------------------------------------- #
@pytest.fixture
def pings(monkeypatch):
    """``icmp.echo`` answering from a list of statuses; the calls are kept."""
    calls, answers = [], []

    def echo(address, timeout_ms):
        calls.append((str(address), timeout_ms))
        return answers.pop(0) if answers else icmp.Echo(icmp.IP_REQ_TIMED_OUT)
    monkeypatch.setattr(reach.icmp, "echo", echo)
    echo.calls, echo.answers = calls, answers
    return echo


def test_a_ping_first_and_tcp_where_pings_are_dropped(monkeypatch, pings):
    tried = []

    def by_tcp(address, port, _wait_s):
        tried.append(port)
        return reach.Answer(20 if port == 80 else None, reach.TCP, port)
    monkeypatch.setattr(reach, "by_tcp", by_tcp)
    pings.answers.append(icmp.Echo(icmp.IP_SUCCESS, 12))
    check("a ping is enough", reach.measure(reach.at("192.0.2.1")) == reach.Answer(12) and not tried)
    check("443, then 80", reach.measure(reach.at("192.0.2.1")) == reach.Answer(20, reach.TCP, 80)
          and tried == [443, 80], f"({tried})")
    check("known to answer pings: a lost one is a lost one",
          reach.measure(reach.at("192.0.2.1"), how=reach.PING).ms is None and tried == [443, 80])
    reach.measure(reach.at("192.0.2.1"), how=reach.TCP, port=80)
    reach.measure(reach.parse("192.0.2.1:25565"))
    check("the way that worked, and the port that was typed", tried[2:] == [80, 25565], f"({tried})")
    check("no connection is begun after Stop", reach.measure(reach.at("192.0.2.1"), wanted=lambda: False).ms is None
          and len(tried) == 4, f"({tried})")


def test_only_an_answer_from_the_place_itself_counts(pings):
    pings.answers += [icmp.Echo(icmp.IP_TTL_EXPIRED_TRANSIT, None, None, "198.51.100.1"),
                      icmp.Echo(icmp.IP_SUCCESS, 0)]
    check("a router on the way is not it", reach.by_ping("192.0.2.1", 0.5) == reach.Answer(), f"({pings.calls})")
    check("under a millisecond is an answer", reach.by_ping("192.0.2.1") == reach.Answer(0))
    check("the wait in ms", pings.calls == [("192.0.2.1", 500), ("192.0.2.1", 1000)], f"({pings.calls})")


def test_a_tcp_connection_open_refused_and_nobody_there():
    with socket.socket() as listening:
        listening.bind(("127.0.0.1", 0))
        listening.listen(1)
        port = listening.getsockname()[1]
        check("open", reach.by_tcp("127.0.0.1", port).ms is not None)
    # Windows by itself tries for two seconds more: a server that refuses would be silent.
    refused = reach.by_tcp("127.0.0.1", port, 1.0)
    check("a refusal came from there, at once", refused.ms is not None and refused.ms < 500, f"({refused})")


# -- the comparison ----------------------------------------------------------------------------- #
class Net:
    """Servers with the times they answer in; a clock that moves only by sleeping."""

    def __init__(self, **times):
        self.times, self.t, self.asked = {k: list(v) for k, v in times.items()}, 0.0, []
        self.lock = threading.Lock()

    def clock(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds

    def ask(self, place, _wait_s, how, port, _wanted=None):
        with self.lock:
            self.asked.append((place.typed, how, port))
            times = self.times[place.typed]
            ms = times[0] if len(times) == 1 else times.pop(0)
        return reach.Answer(ms, reach.TCP if place.port else reach.PING, place.port)

    @staticmethod
    def resolve(place, _wanted=None):
        if place.typed == "gone":
            raise Refused("tools.ping.not_found", name="gone")
        return place._replace(target=place.target._replace(address="192.0.2.1"))

    def run(self, rounds, progress=None):
        return compare.compare([reach.parse(typed) for typed in self.times], rounds, progress,
                               self.ask, self.resolve, self.clock, self.sleep)


def test_the_steadier_server_beats_the_nearer_one():
    net = Net(near=[10, 90], steady=[40], lossy=[5, 5, 5, 5, None], silent=[None], gone=[1])
    result = net.run(10)
    order = [(row.place.typed, row.score) for row in result.rows]
    check("best first, the ones without an answer last, as typed",
          [name for name, _score in order] == ["steady", "near", "lossy", "silent", "gone"], f"({order})")
    check("the ones that never answered have no number", dict(order)["silent"] is None and dict(order)["gone"] is None)
    check("why one was not asked", {r.place.typed: r.problem[:1] for r in result.rows}["gone"] == ("tools.ping.not_found",))
    check("all of them in every round", sum(typed == "steady" for typed, *_ in net.asked) == 10 == result.rounds)
    check("half a second apart", 4.4 < result.elapsed_s < 4.7, f"({result.elapsed_s})")


def test_a_silent_place_is_asked_every_way_only_once():
    net = Net(silent=[None], good=[5])
    net.run(3)
    check("then with a ping alone, which waits a second and not three",
          [how for typed, how, _port in net.asked if typed == "silent"] == ["", reach.PING, reach.PING], f"({net.asked})")


def test_stop_ends_the_rounds_and_keeps_them():
    progress = compare.Progress()
    net = Net(a=[5], b=[9])
    ask = net.ask

    def stopping(*args):
        if len(net.asked) >= 3:
            progress.stop()
        return ask(*args)
    net.ask = stopping
    result = net.run(100, progress)
    check("what was made", result.stopped and result.rounds <= 3 and len(result.rows) == 2, f"({result.rounds})")
    check("the window saw the rows on the way", len(progress.rows) == 2)


def test_stopped_before_every_place_was_asked_it_says_nothing():
    """"None of these servers answered" would be said of servers nobody had asked yet."""
    progress = compare.Progress()
    net = Net(a=[5], b=[9])
    ask = net.ask

    def stopping(*args):
        progress.stop()
        return ask(*args)
    net.ask = stopping
    check("in the first round", net.run(100, progress) is None and not progress.rows, f"({progress.rows})")

    def looked_up(place, _wanted=None):
        progress.stop()
        return place
    progress = compare.Progress()
    check("while the names were looked up", compare.compare(
        compare.parse("a.example b.example"), 5, progress, ask=ask, resolve=looked_up,
        clock=net.clock, sleep=net.sleep) is None)


def _row(typed, *times):
    row = compare.Row(reach.at(typed), ping.Stats(), reach.PING)
    for ms in times:
        reach.add(row.stats, reach.Answer(ms))
    return row


@pytest.mark.parametrize("rows, key", [
    ([_row("192.0.2.1", 10), _row("192.0.2.2", 30)], "best"), ([_row("192.0.2.1", 10), _row("192.0.2.2", 12)], "close"),
    ([_row("192.0.2.1", 10), _row("192.0.2.2", None)], "one_answered"), ([_row("192.0.2.2", None)], "none_answered"),
    ([_row("192.0.2.1", 10)], "one")])
def test_the_sentence_at_the_end(rows, key):
    said, args = compare.conclusion(compare.Comparison(compare.best_first(rows), 1, 0.0, 1.0, False))
    check("names the best one when there is one", said == f"tools.compare.{key}"
          and args.get("place", "192.0.2.1") == "192.0.2.1", f"({said}, {args})")


@pytest.mark.parametrize("column, up, down", [
    ("score", "near far lossy silent", "lossy far near silent"),
    ("average", "near lossy far silent", "far lossy near silent"),
    ("jumps", "far lossy near silent", "near far lossy silent"),        # far and lossy: none
    ("lost", "near far lossy silent", "lossy near far silent"),         # near and far: none
    ("how", "lossy near far silent", "near far lossy silent"),          # near and far: both TCP
    ("address", "near silent far lossy", "lossy far silent near"),
    ("place", "far lossy near silent", "silent near lossy far"),
    ("a column nobody has", "near far lossy silent", "lossy far near silent")])
def test_every_column_sorts_and_a_silent_server_is_last_both_ways(column, up, down):
    """By address and by place too the silent one is an ordinary row: it has both. Two that
    are equal stay in the order of the best first, whichever way the arrow points."""
    def row(typed, address, how, *times):
        made = _row(address, *times)
        return made._replace(place=made.place._replace(typed=typed), how=how, port=443 if how == reach.TCP else 0)
    rows = [row("silent", "192.0.2.9", "", None), row("lossy", "192.0.2.110", reach.PING, 20, None, 20),
            row("near", "192.0.2.2", reach.TCP, 9, 11), row("far", "192.0.2.100", reach.TCP, 40, 40)]
    for reverse, wanted in ((False, up), (True, down)):
        names = [r.place.typed for r in compare.sort(rows, column, reverse=reverse)]
        check(f"by {column}, reverse={reverse}", names == wanted.split(), f"({names})")


def test_a_row_that_changes_while_it_is_sorted_is_neither_lost_nor_doubled():
    """The rows are those of a run that goes on. Read once for "has it a value" and once for
    "has it none", a server that answered in between was in neither half."""
    reads = {"first answer now": iter([None, 5, 5]), "steady": iter([1, 1, 1]), "gone": iter([7, None, None])}
    listed = order.by(list(reads), lambda row: next(reads[row]))
    check("all three, once", listed == ["steady", "gone", "first answer now"], f"({listed})")


def test_lost_answers_count_ten_ms_a_percent():
    check("average, jumps and loss", _row("192.0.2.1", 10, 20, 10, None).score == 273,
          f"({_row('192.0.2.1', 10, 20, 10, None).score})")


def test_the_report_has_every_row():
    net = Net(good=[5], silent=[None], gone=[1])
    text = compare.report(net.run(4))
    for part in ("4 rounds", " 1. good (192.0.2.1): average 5 ms (lowest 5, highest 5), jitter 0 ms, lost 0%, by ping",
                 "silent (192.0.2.1): no answer", "gone: name not found"):
        check(f"it says {part!r}", part in text, f"({text})")
