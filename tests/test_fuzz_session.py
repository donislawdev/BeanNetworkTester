"""A running session, with random packets in it and random hands on it.

What a person would lose is their network, so the promises here are the hard ones:

* no packet the network can carry stops the session: an exception per packet would end it
  (the engine stops rather than hold traffic back), and every packet that came in leaves or
  is counted as dropped;
* START, STOP, Apply, a scenario and a reset in any order leave no fault, no dead thread and
  no thread behind;
* a capture narrowed to a destination never leaves out a packet that destination means - the
  session would impair nothing and look as if it worked.
"""
import json
import socket
import struct
import threading
import time

import pytest
from hypothesis import given
from hypothesis import strategies as st

from beantester import DEFAULT_SETTINGS, BeanEngine, apply_settings, filters
from beantester import settings as settings_module
from beantester.matchers import (KIND_INT, KIND_IP, PORT_BOUNDS, parse_matcher,
                                 windivert_fragment)
from beantester.scenario import parse_scenario
from beantester.synthetic import SyntheticDivert
from fakes import FakeDivert
from filter_oracle import echo_body, evaluator, ipv4, ipv6, tcp_syn_body, udp_body
from fuzzing import (expression, finds, inputs, ip_term, ipv4_text, ipv6_text, octet, port,
                     port_term, some_settings)

WAIT_S = 5.0                # far past what a run needs; reached only when something is lost

# -- any packet ------------------------------------------------------------------- #
_OPTIONS = bytes([0x46]) + ipv4(17, udp_body())[1:20] + b"\x01\x01\x01\x00" + udp_body()
_HOP_BY_HOP = ipv6(0, bytes([17, 0, 1, 4, 0, 0, 0, 0]) + udp_body())
_FRAGMENT = bytearray(ipv4(17, b"z" * 40))
_FRAGMENT[6:8] = b"\x20\x05"                    # a later piece of a packet: no ports in it
GOOD = [ipv4(6, tcp_syn_body()), ipv4(17, udp_body()), ipv4(1, echo_body(8)), ipv4(47, b"gre"),
        ipv4(2, b""), ipv6(6, tcp_syn_body()), ipv6(17, udp_body()), ipv6(58, echo_body(128)),
        ipv6(44, bytes([17, 0, 0, 9, 1, 2, 3, 4]) + b"piece"), ipv6(59, b""),
        _OPTIONS, _HOP_BY_HOP, bytes(_FRAGMENT)]


@st.composite
def _packet_bytes(draw):
    data = bytearray(draw(st.sampled_from(GOOD)))
    for _ in range(draw(st.integers(0, 4))):
        data[draw(st.integers(0, len(data) - 1))] = draw(octet)
    if draw(st.booleans()):
        data = data[:draw(st.integers(1, len(data)))]
    return bytes(data + draw(st.binary(max_size=30)))


PACKETS = st.lists(st.tuples(_packet_bytes() | st.binary(min_size=1, max_size=80), st.booleans(),
                             st.booleans()), min_size=1, max_size=8)
# Left out: what makes a packet wait, so that a run lasts milliseconds.
SLOW = ("latency", "jitter", "spike_ms", "latency_up", "jitter_up", "spike_ms_up", "duration",
        "flap_period", "flap_down", "rate_schedule", "down", "up", "target")


class _Divert(FakeDivert):
    """The driver library's own packet and checksum code, without a driver under it."""

    def send(self, p, recalculate_checksum=True):
        if recalculate_checksum:
            p.recalculate_checksums()
        super().send(p, recalculate_checksum)


def _dropped(stats):
    return sum(v for k, v in stats.items() if k.startswith("drop_") and isinstance(v, int))


def a_session_outlives_any_packets(seen, wanted):
    pydivert = pytest.importorskip("pydivert")
    try:
        chosen = settings_module.settings_from_raw({k: v for k, v in wanted.items() if k not in SLOW})
    except ValueError:
        return
    engine = BeanEngine()
    apply_settings(engine, chosen, lambda *_: None)
    inbox = []
    for data, out, loopback in seen:
        way = pydivert.Direction.OUTBOUND if out else pydivert.Direction.INBOUND
        packet = pydivert.Packet(memoryview(bytearray(data)), (1, 0), way)
        packet.is_loopback = loopback
        inbox.append(packet)
    divert, until = _Divert(inbox), time.monotonic() + WAIT_S
    engine.start("true", divert=divert)
    try:
        while True:
            stats = engine.stats_snapshot()
            done = stats["seen"] == len(inbox) and len(divert.sent) + _dropped(stats) >= len(inbox)
            if done or engine.fault is not None or time.monotonic() > until:
                break
            time.sleep(0.001)
    finally:
        engine.stop()
    assert engine.fault is None, f"the session stopped: {engine.fault}"
    assert done, f"{stats['seen']} of {len(inbox)} seen, {len(divert.sent)} sent, {_dropped(stats)} dropped"


@inputs(60)
@given(seen=PACKETS, wanted=some_settings)
def test_no_packet_stops_a_session_and_none_is_lost_without_a_count(seen, wanted):
    a_session_outlives_any_packets(seen, wanted)


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")     # planted
def test_a_session_that_stops_over_a_short_packet_is_noticed(monkeypatch):
    from beantester.core import BeanCore
    pytest.importorskip("pydivert")
    real = BeanCore.decide

    def careless(self, packet, *args, **kwargs):
        _first_twenty = struct.unpack_from("20s", bytes(packet.raw))
        return real(self, packet, *args, **kwargs)
    monkeypatch.setattr(BeanCore, "decide", careless)
    finds(a_session_outlives_any_packets, count=60, seen=PACKETS, wanted=st.just({}))


# -- any order of actions ------------------------------------------------------------ #
ACTIONS = st.lists(st.one_of(
    st.tuples(st.just("start"), st.integers(0, 99)), st.tuples(st.just("stop"), st.none()),
    st.tuples(st.just("apply"), some_settings), st.tuples(st.just("reset"), st.floats(0.01, 2)),
    st.tuples(st.just("look"), st.none()), st.tuples(st.just("wait"), st.floats(0, 0.03)),
    st.tuples(st.just("clear"), st.none()),
    st.tuples(st.just("scenario"), st.lists(some_settings, min_size=1, max_size=3))),
    min_size=2, max_size=9)


class _Hands:
    """The actions of a person, on one engine."""

    def __init__(self):
        self.engine = BeanEngine()
        self.settings = dict(DEFAULT_SETTINGS)

    def start(self, seed):
        if not self.engine.is_running():
            self.engine.start("true", divert=SyntheticDivert(seed=seed))

    def stop(self, _):
        self.engine.stop()

    def apply(self, raw):
        self.settings = settings_module.settings_from_raw(dict(raw, target=""))
        if not self.engine.rebase_scenario(self.settings):
            apply_settings(self.engine, self.settings, lambda *_: None)

    def reset(self, seconds):
        self.engine.reset_now(seconds)

    def look(self, _):
        json.dumps(self.engine.stats_snapshot(), default=str)
        self.engine.connections_snapshot(limit=None)
        self.engine.events_snapshot()
        self.engine.session_info()

    def wait(self, seconds):
        time.sleep(seconds)

    def clear(self, _):
        self.engine.reset_stats()

    def scenario(self, states):
        if self.engine.is_running():
            self.engine.stop_scenario()
            steps = [{"at": number * 0.005,
                      "settings": {k: v for k, v in state.items() if k not in ("filter", "target")}}
                     for number, state in enumerate(states)]
            self.engine.start_scenario(parse_scenario(steps), self.settings)


def _threads_left(before):
    until = time.monotonic() + WAIT_S
    while True:
        left = [t.name for t in threading.enumerate() if t.ident not in before]
        if not left or time.monotonic() > until:
            return left
        time.sleep(0.005)


def any_order_of_actions_ends_clean(actions):
    before, dead = {t.ident for t in threading.enumerate()}, []
    hook, threading.excepthook = threading.excepthook, lambda a: dead.append(repr(a.exc_value))
    hands = _Hands()
    try:
        for name, argument in actions:
            try:
                getattr(hands, name)(argument)
            except ValueError:
                pass                                    # settings the program refuses
            assert hands.engine.fault is None, f"after {name}: {hands.engine.fault}"
    finally:
        hands.engine.stop()
        left = _threads_left(before)
        threading.excepthook = hook
    assert not dead, f"a thread died: {dead[:2]}"
    assert not left, f"threads left behind: {left}"
    assert hands.engine.fault is None and not hands.engine.is_running()


@inputs(30)
@given(actions=ACTIONS)
def test_any_order_of_actions_leaves_no_fault_and_no_thread(actions):
    any_order_of_actions_ends_clean(actions)


def test_a_thread_that_dies_during_a_session_is_noticed(monkeypatch):
    real = BeanEngine.reset_now

    def careless(self, seconds):
        broken = threading.Thread(target=lambda: 1 / 0)
        broken.start()
        broken.join()
        return real(self, seconds)
    monkeypatch.setattr(BeanEngine, "reset_now", careless)
    finds(any_order_of_actions_ends_clean, count=60, actions=ACTIONS)


# -- the narrowed capture --------------------------------------------------------------- #
def _udp(src, dst, sport, dport):
    body = udp_body(sport, dport)
    if ":" in src:
        return (struct.pack(">IHBB", 6 << 28, len(body), 17, 64) + socket.inet_pton(socket.AF_INET6, src)
                + socket.inet_pton(socket.AF_INET6, dst) + body)
    return (struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(body), 1, 0, 64, 17, 0,
                        socket.inet_aton(src), socket.inet_aton(dst)) + body)


def _first_address(text):
    """The first plain address of an expression, "" when it does not start with one."""
    first = text.split(",")[0].lstrip("!").split("/")[0]
    try:
        socket.inet_pton(socket.AF_INET6 if ":" in first else socket.AF_INET, first)
    except OSError:
        return ""
    return first


AIMS = dict(ip_text=st.just("") | expression(ip_term), port_text=st.just("") | expression(port_term),
            ends=st.tuples(ipv4_text, ipv4_text) | st.tuples(ipv6_text, ipv6_text), sport=port, dport=port,
            outbound=st.booleans(), near=st.booleans())


def a_narrowed_capture_leaves_out_nothing_that_is_meant(ip_text, port_text, ends, sport, dport, outbound, near):
    ip = parse_matcher(ip_text, KIND_IP) if ip_text else None
    ports = parse_matcher(port_text, KIND_INT, bounds=PORT_BOUNDS) if port_text else None
    near = _first_address(ip_text) if near else ""      # aimed, or nearly nothing would match
    src, dst = (near, near) if near else ends
    text, narrowed = filters.narrowed_filter("udp", ip, ports)
    for part in (windivert_fragment(ip), windivert_fragment(ports)):
        assert part is None or filters.filter_compiles(f"(udp) and {part}"), f"does not compile: {part}"
    address, number = (dst, dport) if outbound else (src, sport)
    meant = (ip is None or ip.matches(address)) and (ports is None or ports.matches(number))
    if narrowed and meant:
        assert evaluator()(text, _udp(src, dst, sport, dport), outbound=int(outbound)), \
            f"{ip_text!r} {port_text!r}: {address} port {number} is kept out by {text}"


@inputs(300)
@given(**AIMS)
def test_a_narrowed_capture_takes_every_packet_the_destination_means(
        ip_text, port_text, ends, sport, dport, outbound, near):
    evaluator()                                         # skips where there is none
    a_narrowed_capture_leaves_out_nothing_that_is_meant(ip_text, port_text, ends, sport, dport, outbound, near)


def test_a_filter_that_forgets_one_direction_is_noticed(monkeypatch):
    evaluator()
    real = filters.narrowed_filter

    def outgoing_only(*args):
        text, narrowed = real(*args)
        return f"({text}) and outbound", narrowed
    monkeypatch.setattr(filters, "narrowed_filter", outgoing_only)
    finds(a_narrowed_capture_leaves_out_nothing_that_is_meant, **AIMS)
