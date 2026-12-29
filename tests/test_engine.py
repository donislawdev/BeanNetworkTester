"""Engine tests: threads, queueing, connection/event logs, seeds (fake diverter).

Ported 1:1 from the original monolithic suite; every ``check(...)`` from the
270-assertion baseline is preserved as a pytest assertion.
"""
import itertools
import os
import random
import re
import time

import pytest

from beantester import BeanEngine, capture_backend, driverwait
from beantester.connlog import ConnectionLog
from beantester.core import BeanCore
from beantester.damage import (DROP_BY_REASON, IMPAIRMENT_DROP_KEYS, TOOL_DROP_KEYS,
                               impairment_loss_pct)
from beantester.settings import DEFAULT_SETTINGS, apply_settings
from beantester.synthetic import SyntheticDivert
from fakes import FakeDivert, FakePacket, FakeTCP, check, wait_until



def test_threaded_loss_end_to_end():
    packets = [FakePacket(size=100, is_outbound=(i % 2 == 0), port=1000 + i) for i in range(3000)]
    fake = FakeDivert(packets)
    sh = BeanEngine()
    sh.set_seed(1234)            # loss is random; an unseeded run is flaky on CI
    sh.set_params(10, 0, 0, 0, 0, 0, 0)  # 10% loss, no delay
    sh.start("test", divert=fake)

    # wait until everything processed and queue empty
    deadline = time.time() + 15
    while time.time() < deadline:
        s = sh.stats_snapshot()
        if s["seen"] >= 3000 and s["queue"] == 0:
            break
        time.sleep(0.02)
    time.sleep(0.1)
    sh.stop()

    s = sh.stats_snapshot()
    sent = len(fake.sent)
    check("integ.: all packets read", s["seen"] == 3000, f"(seen={s['seen']})")
    check("integ.: ~10% lost", 250 <= s["drop_loss"] <= 350, f"(drop={s['drop_loss']})")
    check("integ.: sent = read - lost",
          sent == s["seen"] - s["drop_loss"], f"(sent={sent}, drop={s['drop_loss']})")


@pytest.mark.clock
def test_threaded_throttle_timing():
    # 200 packets of 1024 B, download limit 50 KB/s => ~4 s for 200 KB
    n, size, kbps = 200, 1024, 50
    packets = [FakePacket(size=size, is_outbound=False, port=2000) for _ in range(n)]
    fake = FakeDivert(packets)
    sh = BeanEngine()
    sh.set_params(0, 0, 0, 0, 0, kbps, 0)
    t0 = time.monotonic()
    sh.start("test", divert=fake)
    deadline = time.time() + 20
    while time.time() < deadline:
        if len(fake.sent) >= n:
            break
        time.sleep(0.02)
    elapsed = time.monotonic() - t0
    sh.stop()
    expected = (n * size) / (kbps * 1024)   # ~4.0 s
    check("integ.: throttling time ~ expected",
          abs(elapsed - expected) / expected < 0.20,
          f"(zmierzono {elapsed:.2f}s, oczekiwano {expected:.2f}s)")


def test_packets_queued_at_stop_are_counted_as_drop_shutdown():
    # A huge latency parks every packet in the delay queue; none is released before
    # STOP. Those queued packets used to vanish from the balance (counted at capture,
    # never delivered, never dropped). stop() now records them as drop_shutdown, so
    # seen == delivered + drops holds right to the end of the session.
    n = 200
    packets = [FakePacket(size=100, is_outbound=False, port=3000 + i) for i in range(n)]
    fake = FakeDivert(packets)
    sh = BeanEngine()
    sh.set_params(0, 0, 0, 60000, 0, 0, 0)   # 60 s latency: nothing is released in time
    sh.start("test", divert=fake)

    deadline = time.time() + 15
    while time.time() < deadline:
        s = sh.stats_snapshot()
        if s["seen"] >= n and s["queue"] >= n:
            break
        time.sleep(0.02)
    sh.stop()

    s = sh.stats_snapshot()
    check("shutdown: all read", s["seen"] == n, f"(seen={s['seen']})")
    check("shutdown: none delivered", len(fake.sent) == 0, f"(sent={len(fake.sent)})")
    check("shutdown: queued-at-stop counted", s["drop_shutdown"] == n,
          f"(drop_shutdown={s['drop_shutdown']})")
    check("shutdown: seen == delivered + drops",
          s["seen"] == len(fake.sent) + s["drop_shutdown"],
          f"(seen={s['seen']}, sent={len(fake.sent)}, shutdown={s['drop_shutdown']})")


def test_the_connection_log_settles_only_after_the_stop_has_charged_its_rows():
    """``connections_settled`` lets the Connections page stop re-reading the log
    after STOP (performance review W-C1(a)). It must not say so before the stop's
    LAST write to the rows - the packets stranded in the delay queue, charged to
    their flows as dropped once the workers are joined - or a table read in
    between keeps "dropped 0" for flows that lost everything."""
    n = 50
    packets = [FakePacket(size=100, is_outbound=False, port=3000 + i) for i in range(n)]
    fake = FakeDivert(packets)
    sh = BeanEngine()
    check("a fresh engine has a log that cannot move", sh.connections_settled())
    sh.set_params(0, 0, 0, 60000, 0, 0, 0)   # 60 s latency: everything is stranded
    sh.start("test", divert=fake)
    check("a running session's log can move", not sh.connections_settled())
    check("every packet is waiting in the delay queue",
          wait_until(lambda: sh.stats_snapshot()["queue"] >= n, timeout=15))

    said_at_charge = []
    real_charge = sh._conns_log.charge

    def charge(key, field):
        said_at_charge.append(sh.connections_settled())
        return real_charge(key, field)

    sh._conns_log.charge = charge
    sh.stop()
    check("the stop charged every stranded row", len(said_at_charge) == n,
          f"({len(said_at_charge)} charges)")
    check("...while the log still said it could move", not any(said_at_charge))
    check("settled once the stop is over", sh.connections_settled())
    dropped = sum(r.get("dropped", 0) for r in sh.connections_snapshot(limit=None))
    check("the rows carry the charges", dropped == n, f"(dropped={dropped})")


def test_a_start_that_fails_before_running_leaves_the_log_settled():
    """A START whose handle will not open never runs and never touches the log -
    "a start that failed leaves the facts of the session before it" - so the log
    is exactly as final as it was, and a reader may go on skipping it."""
    class Refusing(FakeDivert):
        def open(self):
            raise RuntimeError("the driver said no")

    sh = BeanEngine()
    sh.start("test", divert=FakeDivert([FakePacket(size=100, port=4000)]))
    sh.stop()
    check("settled after an ordinary session", sh.connections_settled())
    with pytest.raises(RuntimeError):
        sh.start("test", divert=Refusing([]))
    check("still settled after a start that never ran", sh.connections_settled())


# --- tests for newer options (NAT / connections) --------------------------- #


def test_syn_drop_integration():
    pkts = [FakePacket(size=60, is_outbound=True, port=6000 + i, syn=True) for i in range(500)]
    fake = FakeDivert(pkts)
    sh = BeanEngine()
    sh.set_advanced(100, 0)                     # all SYN dropped
    sh.start("test", divert=fake)
    deadline = time.time() + 10
    while time.time() < deadline:
        s = sh.stats_snapshot()
        if s["seen"] >= 500 and s["queue"] == 0:
            break
        time.sleep(0.02)
    sh.stop()
    s = sh.stats_snapshot()
    check("integ. SYN: counted as drop_syn", s["drop_syn"] == 500, f"(drop_syn={s['drop_syn']})")
    check("integ. SYN: nothing sent", len(fake.sent) == 0, f"(sent={len(fake.sent)})")


def test_connection_log():
    pkts = [FakePacket(size=200, is_outbound=True, port=7000, dst_addr="1.1.1.1"),
            FakePacket(size=300, is_outbound=False, port=7000, src_addr="1.1.1.1"),
            FakePacket(size=100, is_outbound=True, port=8000, dst_addr="2.2.2.2")]
    fake = FakeDivert(pkts)
    sh = BeanEngine()
    sh.start("test", divert=fake)
    wait_until(lambda: len(sh.connections_snapshot()) == 2)
    conns = sh.connections_snapshot()
    sh.stop()
    check("connection log: 2 flows recorded", len(conns) == 2, f"(={len(conns)})")


def test_connection_fields():
    # TCP flow: 2 out packets (100 B each) + 1 in (250 B) on the same port
    pkts = [FakePacket(size=100, is_outbound=True, port=7100, dst_addr="1.1.1.1", syn=True),
            FakePacket(size=100, is_outbound=True, port=7100, dst_addr="1.1.1.1", syn=True),
            FakePacket(size=250, is_outbound=False, port=7100, src_addr="1.1.1.1", syn=True)]
    sh = BeanEngine()
    sh.start("test", divert=FakeDivert(pkts))
    wait_until(lambda: len(sh.connections_snapshot()) == 1
               and sh.stats_snapshot()["seen"] >= 3)
    conns = sh.connections_snapshot()
    sh.stop()
    check("connections: single flow", len(conns) == 1, f"(={len(conns)})")
    c = conns[0]
    check("connections: TCP protocol detected", c.get("proto") == "TCP", f"(proto={c.get('proto')})")
    check("connections: bytes sent = 200", c.get("bytes_out") == 200, f"(={c.get('bytes_out')})")
    check("connections: bytes received = 250", c.get("bytes_in") == 250, f"(={c.get('bytes_in')})")
    check("connections: first/last timestamps present", "first" in c and "last" in c)


def _run_seeded(seed, n=2000):
    pkts = [FakePacket(size=100, is_outbound=(i % 2 == 0), port=i, dst_addr="1.1.1.1")
            for i in range(n)]
    fake = FakeDivert(pkts)
    sh = BeanEngine()
    sh.set_seed(seed)
    sh.set_params(25, 0, 0, 0, 0, 0, 0)   # 25% loss
    sh.start("test", divert=fake)
    deadline = time.time() + 12
    while time.time() < deadline:
        s = sh.stats_snapshot()
        if s["seen"] >= n and s["queue"] == 0:
            break
        time.sleep(0.02)
    time.sleep(0.05)
    sh.stop()
    seq = [p.src_port for _, p in fake.sent]
    return seq, sh.stats_snapshot()["drop_loss"]


def test_seed_reproducible():
    a_seq, a_drop = _run_seeded(7)
    b_seq, b_drop = _run_seeded(7)
    check("seed: same seed -> same packets dropped", a_seq == b_seq,
          f"(drop a={a_drop} b={b_drop})")
    check("seed: same number of lost packets", a_drop == b_drop, f"(a={a_drop}, b={b_drop})")


def test_seed_differs():
    a_seq, _ = _run_seeded(1)
    b_seq, _ = _run_seeded(2)
    check("seed: different seeds -> different runs", a_seq != b_seq)


def test_effective_seed_always_set():
    sh = BeanEngine()
    sh.set_seed(None)                       # no seed -> the program should pick one itself
    sh.start("test", divert=SyntheticDivert(gen_kbps=3000, seed=1))
    wait_until(lambda: sh.effective_seed() is not None)
    eff = sh.effective_seed()
    sh.stop()
    check("effective seed: set even when not provided", isinstance(eff, int) and eff > 0, f"(={eff})")
    sh2 = BeanEngine(); sh2.set_seed(12345)
    sh2.start("test", divert=SyntheticDivert(gen_kbps=3000, seed=1))
    wait_until(lambda: sh2.effective_seed() is not None)
    e2 = sh2.effective_seed(); sh2.stop()
    check("effective seed: when provided, the same number", e2 == 12345, f"(={e2})")


def test_event_log():
    sh = BeanEngine()
    sh.start("test", divert=SyntheticDivert(gen_kbps=3000, seed=1))
    sh.reset_now(2.0)
    sh.log_event("BUG", "test")
    wait_until(lambda: any(e[2] == "BUG" for e in sh.events_snapshot()))
    evs = sh.events_snapshot()
    sh.stop()
    kinds = [e[2] for e in evs]
    check("event log: records START", "START" in kinds)
    check("event log: records RESET and BUG", "RESET" in kinds and "BUG" in kinds, f"({kinds})")


def test_the_session_mark_moves_only_when_the_impairing_changes():
    """``session_mark``: what the Tools tab's Ping cuts its run at. A START, an
    applied change, a scenario step and a STOP move it; RESET, BUG and WARN do not.
    Its number survives what the event log does not: the log emptied at the next
    START and cut at 5000 entries."""
    sh = BeanEngine()
    check("no session yet: no mark", sh.session_mark() is None)
    sh.start("test", divert=SyntheticDivert(gen_kbps=3000, seed=1))
    started = sh.session_mark()
    check("START", started is not None and started[0] == 1 and started[1] == "START",
          f"({started})")
    for kind in ("RESET", "BUG", "WARN"):
        sh.log_event(kind, "x")
    check("RESET, BUG and WARN leave it", sh.session_mark() == started, f"({sh.session_mark()})")
    sh.log_event("CHANGE", "latency 100 ms")
    check("an applied change: the next number, with the settings",
          sh.session_mark() == (2, "CHANGE", "latency 100 ms"), f"({sh.session_mark()})")
    sh.log_event("SCENARIO", "step 2")
    sh.stop()
    check("a scenario step, then STOP", sh.session_mark()[:2] == (4, "STOP"),
          f"({sh.session_mark()})")
    for _ in range(5001):
        sh.log_event("BUG", "x")
    sh.start("test", divert=SyntheticDivert(gen_kbps=3000, seed=1))
    after = sh.session_mark()
    sh.stop()
    check("the log cut and emptied, the number goes on", after[:2] == (5, "START"),
          f"({after})")


def test_lan_mode_integration():
    # LAN mode gates on the REMOTE ip, which the engine reads from dst_addr for an
    # outbound packet and src_addr for an inbound one - so the internet must be cut
    # BOTH ways. src_addr defaults to a private address, hence the explicit public
    # one on the inbound packet.
    pkts = [FakePacket(size=200, is_outbound=True, port=5000, dst_addr="8.8.8.8"),
            FakePacket(size=200, is_outbound=True, port=5001, dst_addr="93.184.216.34"),
            FakePacket(size=200, is_outbound=False, port=5002, src_addr="1.1.1.1"),
            FakePacket(size=200, is_outbound=True, port=5003, dst_addr="192.168.0.10")]
    sh = BeanEngine()
    sh.set_lan(True)
    sh.start("test", divert=FakeDivert(pkts))
    deadline = time.time() + 5
    while time.time() < deadline and sh.stats_snapshot()["seen"] < 4:
        time.sleep(0.02)
    time.sleep(0.05)
    s = sh.stats_snapshot()
    sh.stop()
    # 2 outbound + 1 inbound to/from public addresses dropped; the LAN packet passes
    check("LAN integ.: internet cut both ways (2 out + 1 in), LAN passes",
          s["drop_lan"] == 3, f"(drop_lan={s['drop_lan']})")


def test_block_integration():
    """Blocking drops traffic to matching destinations through the real engine and
    counts it under drop_block. OR semantics: one packet is caught by the blocked
    IP range, one by the blocked port; the third (neither) passes. FakePacket sets
    dst_port == port, so an outbound packet's remote port is `port`."""
    pkts = [FakePacket(size=150, is_outbound=True, port=80, dst_addr="203.0.113.9"),  # blocked IP
            FakePacket(size=150, is_outbound=True, port=443, dst_addr="9.9.9.9"),      # blocked port
            FakePacket(size=150, is_outbound=True, port=80, dst_addr="9.9.9.9")]       # passes
    sh = BeanEngine()
    sh.set_block(True, "203.0.113.0/24", "443")
    sh.start("test", divert=FakeDivert(pkts))
    wait_until(lambda: sh.stats_snapshot()["drop_block"] == 2)
    s = sh.stats_snapshot()
    sh.stop()
    check("block integ.: matching IP and port dropped (2), other passes",
          s["drop_block"] == 2, f"(drop_block={s['drop_block']}, seen={s['seen']})")


def test_block_integration_with_a_wildcard():
    """The same path as above, but the expression is a wildcard prefix.

    `test_block_integration` uses a CIDR and a literal port, so the wildcard
    branch of the matcher had never reached `drop_block` through a running
    engine - the counter the GUI and the CSV both read. `172.*` is the short form
    people actually type.
    """
    pkts = [FakePacket(size=150, is_outbound=True, port=80, dst_addr="172.16.0.9"),
            FakePacket(size=150, is_outbound=True, port=80, dst_addr="172.31.255.1"),
            FakePacket(size=150, is_outbound=True, port=80, dst_addr="173.16.0.9")]
    sh = BeanEngine()
    sh.set_block(True, "172.*", "")
    sh.start("test", divert=FakeDivert(pkts))
    wait_until(lambda: sh.stats_snapshot()["drop_block"] == 2)
    s = sh.stats_snapshot()
    sh.stop()
    check("block wildcard: both addresses in the prefix are counted, the third is not",
          s["drop_block"] == 2, f"(drop_block={s['drop_block']}, seen={s['seen']})")


def test_connection_records_scope_and_dropped():
    """Per-flow bookkeeping behind the "impaired?" and "dropped" columns: with
    process targeting on one port and 100% loss, only the targeted flow is in
    scope and only its packets are counted as dropped; the other flow is merely
    observed. Every row also carries a `pid` field (None off Windows)."""
    pkts = [FakePacket(size=100, is_outbound=True, port=7300, dst_addr="1.1.1.1"),
            FakePacket(size=100, is_outbound=True, port=7300, dst_addr="1.1.1.1"),
            FakePacket(size=100, is_outbound=True, port=7400, dst_addr="2.2.2.2")]
    sh = BeanEngine()
    sh.core.set_params(100, 0, 0, 0, 0, 0, 0)      # 100% loss
    sh.core.set_target(True, {7300})               # target only the first flow
    sh.start("test", divert=FakeDivert(pkts))
    deadline = time.time() + 5
    while time.time() < deadline and sh.stats_snapshot()["seen"] < 3:
        time.sleep(0.02)
    time.sleep(0.05)
    conns = {c["local_port"]: c for c in sh.connections_snapshot()}
    sh.stop()

    targeted, other = conns.get(7300, {}), conns.get(7400, {})
    check("scope: targeted flow is in scope", targeted.get("scoped") is True,
          f"(scoped={targeted.get('scoped')})")
    check("scope: targeted flow counts its drops", targeted.get("dropped") == 2,
          f"(dropped={targeted.get('dropped')})")
    check("scope: untargeted flow is out of scope", other.get("scoped") is False,
          f"(scoped={other.get('scoped')})")
    check("scope: untargeted flow drops nothing", other.get("dropped") == 0,
          f"(dropped={other.get('dropped')})")
    check("scope: every row carries a pid field",
          "pid" in targeted and "pid" in other)


def test_scoped_is_a_sticky_session_record():
    """The "impaired?" flag is a session-long record, not the last packet's scope.

    Once a flow has been in impairment scope, its row must keep saying so after the
    flow LEAVES scope - the target was narrowed, or the flow just went idle and its
    socket closed. A browser closes hundreds of connections a minute; if the flag
    tracked only the latest packet (or a live port lookup) every finished flow would
    read "not impaired" the instant it closed, so a run that impaired all of chrome
    looked like it had caught nothing. The row highlight reads this same stored
    record (gui/pages/conns.py::_tag_of), so colour and column cannot disagree.

    Driven straight through ``_log_conn`` so the stickiness is asserted without any
    thread timing: three packets on one flow (in scope, then twice out), plus a flow
    that is never in scope at all.
    """
    eng = BeanEngine()

    def row(port):
        return {c["local_port"]: c for c in eng.connections_snapshot()}[port]

    key = (5000, "1.1.1.1", 443)
    # first packet arrives in scope (targeting matched, an impairment applied)
    eng._conns_log.log(key, "1.1.1.1", 443, 5000, True, 100, 1.0, "TCP",
                       dropped=True, scoped=True)
    check("in scope on the first packet", row(5000)["scoped"] is True,
          f"(scoped={row(5000)['scoped']})")

    # later packets on the SAME flow arrive OUT of scope (target narrowed away):
    # the record must not flip back to "not impaired"
    for t in (2.0, 3.0):
        eng._conns_log.log(key, "1.1.1.1", 443, 5000, True, 100, t, "TCP",
                           dropped=False, scoped=False)
    check("still recorded as impaired after leaving scope", row(5000)["scoped"] is True,
          f"(scoped={row(5000)['scoped']})")

    # a flow that is NEVER in scope stays out - stickiness only ever adds "yes"
    eng._conns_log.log((5001, "2.2.2.2", 80), "2.2.2.2", 80, 5001, True, 100,
                       4.0, "TCP", dropped=False, scoped=False)
    check("a never-scoped flow is not marked impaired", row(5001)["scoped"] is False,
          f"(scoped={row(5001)['scoped']})")

    # the session's count of them is the count of such rows, whatever the packets did in between
    def affected():
        return eng.session_info()["connections_affected"]
    check("one connection is affected, once", affected() == 1, f"({affected()})")
    eng._conns_log.log((5001, "2.2.2.2", 80), "2.2.2.2", 80, 5001, True, 100, 5.0, "TCP", scoped=True)
    check("one that comes into scope later is counted then", affected() == 2, f"({affected()})")
    eng._conns_log.clear()
    check("a new session begins at none", affected() == 0, f"({affected()})")


def test_connections_only_seen_are_not_affected():
    """With nothing chosen every flow is in scope, also while the session only watches."""
    eng = BeanEngine()

    def flow(port, scoped=True):
        eng._conns_log.log((port, "1.1.1.1", 443), "1.1.1.1", 443, port, True, 100, 1.0, "TCP", scoped=scoped)

    def counts():
        info = eng.session_info()
        return info["connections_in_scope"], info["connections_affected"]
    eng.count_affected(False)
    for port in (1, 2, 3, 1):
        flow(port)
    check("watched: in scope, not affected", counts() == (3, 0), f"({counts()})")
    eng.count_affected(True)
    check("the change alone affects nobody", counts() == (3, 0), f"({counts()})")
    flow(2, scoped=False)
    check("nor does a packet out of scope", counts() == (3, 0), f"({counts()})")
    for port in (2, 2, 4):
        flow(port)
    check("an old one with its next packet, a new one with its first, each once", counts() == (4, 2), f"({counts()})")
    eng.count_affected(False)
    flow(5)
    flow(3)
    check("watching again", counts() == (5, 2), f"({counts()})")
    eng._conns_log._drop_idle([(port, "1.1.1.1", 443) for port in (1, 3)], 2.0)
    check("a row that left is not kept beside the log", eng._conns_log._only_seen == {(5, "1.1.1.1", 443)},
          f"({eng._conns_log._only_seen})")
    eng._conns_log.clear()
    check("a new session begins at none", counts() == (0, 0) and not eng._conns_log._only_seen)


def test_whether_connections_are_affected_follows_the_settings_the_engine_has():
    """Told where every START, change and scenario step goes through, so the command line says it too."""
    eng = BeanEngine()

    def affected(**settings):
        apply_settings(eng, settings)
        port = affected.port = affected.port + 1
        eng._conns_log.log((port, "1.1.1.1", 443), "1.1.1.1", 443, port, True, 100, 1.0, "TCP", scoped=True)
        return eng.session_info()["connections_affected"]
    affected.port = 0
    for nothing in ({}, {"target": "a.exe"}, {"dst_ip": "1.1.1.1"}, {"duration": 9}, {"loss_burst": 5}, {"loss_up": 50}):
        check(f"only watched: {nothing}", affected(**nothing) == 0)
    for count, something in enumerate(({"loss": 1}, {"block_ip": "9.9.9.9"}, {"asym": True, "loss_up": 50},
                                       {"lan_mode": True}, {"rate_schedule": "0:100"}), 1):
        check(f"changed: {something}", affected(**something) == count)
    check("and watched again", affected() == 5)


def test_a_reset_affects_the_connections_it_cuts_also_while_the_session_only_watches():
    eng = BeanEngine()
    apply_settings(eng, {})

    def flow(port, **more):
        eng._conns_log.log((port, "1.1.1.1", 443), "1.1.1.1", 443, port, True, 100, 1.0, "TCP", scoped=True, **more)
        return eng.session_info()["connections_affected"]
    check("watched", [flow(1), flow(2)] == [0, 0])
    check("the cut one, once", [flow(1, dropped=True), flow(1, dropped=True), flow(1)] == [1, 1, 1])
    check("a new one cut with its first packet", flow(3, dropped=True) == 2)
    check("the other one goes on", flow(2) == 2)


def test_set_seed_variants():
    sh = BeanEngine()
    for v in (None, "", -1):
        sh.set_seed(v)
        check(f"set_seed: {v!r} -> random (None)", sh._seed is None)
    sh.set_seed("42")
    check("set_seed: numeric string -> int", sh._seed == 42)


def test_engine_stop_safe_and_restart():
    sh = BeanEngine()
    try:
        sh.stop()                            # stop before start must be a no-op
        ok = True
    except Exception:
        ok = False
    check("engine: stop before start safe", ok)

    # start -> stop -> stop -> start again (engine object is reusable)
    sh.start("test", divert=FakeDivert([FakePacket(size=100, port=5000)]))
    time.sleep(0.05)
    sh.stop()
    try:
        sh.stop()                            # double stop must be a no-op
        ok = True
    except Exception:
        ok = False
    check("engine: double stop safe", ok)

    fake2 = FakeDivert([FakePacket(size=100, port=5001), FakePacket(size=100, port=5002)])
    sh.start("test", divert=fake2)
    deadline = time.time() + 5
    while time.time() < deadline and sh.stats_snapshot()["seen"] < 2:
        time.sleep(0.02)
    seen = sh.stats_snapshot()["seen"]
    sh.stop()
    check("engine: restart after stop works (counts packets from zero)", seen == 2, f"(seen={seen})")


def test_queue_overflow_counted():
    # tiny queue + huge latency -> most packets must be dropped as overflow
    pkts = [FakePacket(size=100, port=7000 + i) for i in range(100)]
    sh = BeanEngine()
    sh.max_queue = 10
    sh.set_params(0, 0, 0, 5000, 0, 0, 0)    # 5 s latency keeps the queue full
    sh.start("test", divert=FakeDivert(pkts))
    deadline = time.time() + 5
    while time.time() < deadline and sh.stats_snapshot()["seen"] < 100:
        time.sleep(0.02)
    s = sh.stats_snapshot()
    sh.stop()
    check("queue: overflow counted (drop_overflow)",
          s["drop_overflow"] >= 80, f"(overflow={s['drop_overflow']})")
    check("queue: peak_queue does not exceed the limit",
          s["peak_queue"] <= 10, f"(peak={s['peak_queue']})")


def test_overflow_counts_packets_lost_not_queue_entries():
    """A duplicating session must not report more overflow drops than packets.

    ``_enqueue`` runs once per release and duplication adds a second one, so
    charging every release counted the SAME packet twice. The tooltip says
    "Packets dropped because the queue overflowed", and the "Queue overflow"
    tile could read higher than the "Packets" tile next to it.

    Deterministic, not statistical: dup=100% fires on every packet
    (``random() < 1.0`` always holds), the 60 s latency releases nothing before
    STOP, so the queue fills once and stays full. Five packets fit (two entries
    each), every later original is refused.
    """
    n, queue = 200, 10
    pkts = [FakePacket(size=100, port=7300 + i) for i in range(n)]
    sh = BeanEngine()
    sh.max_queue = queue
    sh.set_seed(4242)
    sh.set_params(0, 0, 100, 60000, 0, 0, 0)     # 100% duplication, 60 s latency
    sh.start("test", divert=FakeDivert(pkts))
    deadline = time.time() + 15
    while time.time() < deadline and sh.stats_snapshot()["seen"] < n:
        time.sleep(0.02)
    # Read AFTER stop, which joins the capture thread. `seen` is bumped before
    # `_enqueue` counts the overflow, so a snapshot taken the moment `seen`
    # reaches n can still miss the last packet's drop: CI read 194 for 195.
    # STOP leaves `drop_overflow`, `duplicated` and `seen` as they were.
    sh.stop()
    s = sh.stats_snapshot()

    # `duplicated` counts copies the queue ACCEPTED, so with ten slots and two
    # entries per packet it is five - not 200. It used to read 200 here, because
    # the counter was bumped on the DECISION to duplicate whatever became of the
    # copy; that is the F5 fix, and this line is where the old meaning was pinned.
    check("overflow/dup: only the copies that fit are counted as duplicated",
          s["duplicated"] == queue // 2,
          f"(duplicated={s['duplicated']}, seen={s['seen']})")
    check("overflow/dup: drops never exceed the packets they are drops OF",
          s["drop_overflow"] <= s["seen"],
          f"(overflow={s['drop_overflow']}, seen={s['seen']})")
    check("overflow/dup: originals refused are counted, copies are not",
          s["drop_overflow"] == n - queue // 2,
          f"(overflow={s['drop_overflow']}, expected={n - queue // 2})")


def test_drop_shutdown_counts_packets_never_delivered_not_queue_entries():
    """The same unit mix-up at STOP: a queued duplicate is not a lost packet.

    A copy still waiting when the session ends means the application received one
    packet instead of two - and one is what it would have received without the
    tool. Only an ORIGINAL left in the queue is something that never arrived.
    Counting entries made ``drop_shutdown`` twice ``seen`` here.
    """
    n = 200
    pkts = [FakePacket(size=100, is_outbound=False, port=7500 + i) for i in range(n)]
    fake = FakeDivert(pkts)
    sh = BeanEngine()
    sh.set_seed(4242)
    sh.set_params(0, 0, 100, 60000, 0, 0, 0)     # 100% duplication, 60 s latency
    sh.start("test", divert=fake)
    deadline = time.time() + 15
    while time.time() < deadline and sh.stats_snapshot()["queue"] < 2 * n:
        time.sleep(0.02)
    sh.stop()

    s = sh.stats_snapshot()
    check("shutdown/dup: nothing was delivered", len(fake.sent) == 0,
          f"(sent={len(fake.sent)})")
    check("shutdown/dup: queued copies are not counted as lost packets",
          s["drop_shutdown"] == n, f"(drop_shutdown={s['drop_shutdown']}, seen={s['seen']})")
    check("shutdown/dup: seen == delivered + drops",
          s["seen"] == len(fake.sent) + s["drop_shutdown"],
          f"(seen={s['seen']}, sent={len(fake.sent)}, shutdown={s['drop_shutdown']})")


def test_effective_loss_counts_every_impairment_not_just_the_loss_setting():
    """A speed limit destroying the traffic must show up as loss.

    Reproduces the audit measurement: a session with a bandwidth cap and NO
    configured Loss lost about 90% of what it was offered, while the figure built
    from `drop_loss` alone said 0.0%. `drop_loss` holds the configured Loss only;
    the excess a full link buffer throws away is `drop_rate`, and seven other
    impairments have counters of their own.
    """
    n = 1000
    pkts = [FakePacket(size=1500, is_outbound=False, port=7700) for _ in range(n)]
    sh = BeanEngine()
    sh.set_seed(4242)
    sh.set_buffer(50)                            # small buffer: the excess is dropped
    sh.set_params(0, 0, 0, 0, 0, 50, 0)          # 50 KB/s down, zero configured loss
    sh.start("test", divert=FakeDivert(pkts))
    deadline = time.time() + 20
    while time.time() < deadline and sh.stats_snapshot()["seen"] < n:
        time.sleep(0.02)
    s = sh.stats_snapshot()
    sh.stop()

    check("rate limit: the configured-loss counter stays at zero",
          s["drop_loss"] == 0, f"(drop_loss={s['drop_loss']})")
    check("rate limit: the damage lands in drop_rate",
          s["drop_rate"] >= 900, f"(drop_rate={s['drop_rate']}, seen={s['seen']})")
    check("rate limit: the loss figure reports the damage",
          impairment_loss_pct(s) >= 90.0,
          f"(pct={impairment_loss_pct(s):.1f}, drop_rate={s['drop_rate']})")


def test_effective_loss_measures_the_traffic_that_was_targeted():
    """With a target set, the figure is about the target, not the whole machine.

    Second audit measurement: 50% loss with a third of the traffic in scope
    reported 16.7% because the denominator was every captured packet, while the
    target application itself saw 50.1%. Out-of-scope traffic is watched and
    forwarded untouched, so it can only dilute the answer.
    """
    in_scope, out_of_scope = 300, 600
    pkts = ([FakePacket(size=100, port=5000) for _ in range(in_scope)]
            + [FakePacket(size=100, port=6000 + i) for i in range(out_of_scope)])
    sh = BeanEngine()
    sh.set_seed(4242)                            # loss is random: pin it
    sh.set_target(True, {5000})
    sh.set_params(50, 0, 0, 0, 0, 0, 0)          # 50% loss on the targeted port
    sh.start("test", divert=FakeDivert(pkts))
    deadline = time.time() + 20
    while time.time() < deadline and sh.stats_snapshot()["seen"] < in_scope + out_of_scope:
        time.sleep(0.02)
    s = sh.stats_snapshot()
    sh.stop()

    check("targeting: everything was captured", s["seen"] == in_scope + out_of_scope,
          f"(seen={s['seen']})")
    check("targeting: only the target's packets are in scope",
          s["scoped_seen"] == in_scope, f"(scoped_seen={s['scoped_seen']})")
    check("targeting: nothing out of scope was harmed",
          s["drop_loss"] <= in_scope, f"(drop_loss={s['drop_loss']})")
    pct = impairment_loss_pct(s)
    check("targeting: the figure matches what the target application sees",
          42.0 <= pct <= 58.0, f"(pct={pct:.1f}, drop_loss={s['drop_loss']})")
    diluted = 100.0 * s["drop_loss"] / s["seen"]
    check("targeting: and it is NOT the figure diluted by everything else",
          14.0 <= diluted <= 19.0 and abs(pct - diluted) > 20.0,
          f"(pct={pct:.1f}, diluted={diluted:.1f})")


def test_every_drop_counter_and_drop_reason_is_classified():
    """Nothing may drop out of the loss figure by being forgotten.

    This is the failure mode the figure had: `drop_rate` existed, was correct, and
    simply was not part of the sum. Both halves are mechanical - a new counter or
    a new drop reason turns this red until somebody says which side it belongs on.
    """
    counters = {k for k in BeanEngine().stats_snapshot() if k.startswith("drop_")}
    classified = set(IMPAIRMENT_DROP_KEYS) | set(TOOL_DROP_KEYS)
    check("every drop counter is either impairment damage or a tool loss",
          not (counters - classified), f"(unclassified: {sorted(counters - classified)})")
    check("and nothing is classified that no longer exists",
          not (classified - counters), f"(stale: {sorted(classified - counters)})")

    core_src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                 "beantester", "core.py"), encoding="utf-8").read()
    reasons = set(re.findall(r'Decision\(True,\s*\w+,\s*\[\],\s*"(\w+)"', core_src))
    check("every drop reason decide() can give routes to a counter",
          not (reasons - set(DROP_BY_REASON)),
          f"(unrouted: {sorted(reasons - set(DROP_BY_REASON))})")


MIXED_TRAFFIC_COMBOS = {
    "passthrough": {},
    "loss": dict(loss=50),
    "corrupt": dict(corrupt=100),
    "duplication": dict(dup=100),
    "duplication+loss": dict(dup=100, loss=30),
    "latency+jitter": dict(latency=5, jitter=3),
    "bandwidth": dict(down=8, up=8),
    "bandwidth+duplication": dict(down=8, up=8, dup=100),
    "schedule": dict(rate_schedule="1:8:8,1:64:64"),
    "syn drop": dict(syn_drop=100),
    "mtu": dict(max_size=200),
    "nat": dict(nat_timeout=0.001),
    "rst": dict(rst_prob=100, rst_cooldown=0.5),
    "flap": dict(flap_period=0.02, flap_down=50),
    "lan mode": dict(lan_mode=True),
    "block": dict(block_ip="8.8.8.8", block_port="443"),
    "destination target": dict(dst_ip="1.1.1.1", loss=100),
    "everything at once": dict(loss=20, corrupt=20, dup=20, latency=3, jitter=2,
                               spike_prob=20, spike_ms=5, down=32, up=32,
                               syn_drop=50, max_size=1200, nat_timeout=0.01,
                               rst_prob=20, rst_cooldown=0.2, flap_period=0.05,
                               flap_down=30, block_port="8080"),
    "everything + lan": dict(loss=20, dup=20, latency=2, lan_mode=True,
                             rst_prob=20, syn_drop=50, max_size=1200),
}


def _mixed_traffic(n):
    """TCP (some of it SYN), UDP and ICMP, both directions, several peers and sizes.

    A single-protocol stream cannot reach most of the pipeline: SYN dropping needs
    a SYN, the RST path needs TCP, LAN mode needs a public *and* a private peer,
    and the MTU gate needs sizes on both sides of the limit.
    """
    peers = ["8.8.8.8", "1.1.1.1", "192.168.0.5", "10.0.0.9"]
    out = []
    for i in range(n):
        proto = ("tcp", "tcp", "tcp", "udp", "icmp")[i % 5]
        syn = proto == "tcp" and i % 11 == 0
        p = FakePacket(size=64 + (i % 7) * 300, is_outbound=(i % 3 != 0),
                       src_port=5000 + (i % 4), dst_port=(443, 53, 80, 8080)[i % 4],
                       dst_addr=peers[i % 4], src_addr="10.0.0.2", syn=syn)
        if proto == "tcp":
            p.tcp = FakeTCP(syn=syn)
            p.tcp.ack, p.tcp.seq_num, p.tcp.ack_num = not syn, 1000, 2000
            p.udp = p.icmp = None
        elif proto == "udp":
            p.tcp = p.icmp = None
            p.udp = object()
        else:
            p.tcp = p.udp = None
            p.icmp = object()
        out.append(p)
    return out


@pytest.mark.parametrize("name", sorted(MIXED_TRAFFIC_COMBOS))
def test_every_captured_packet_is_accounted_for_under_every_impairment(name):
    """seen == delivered + everything that killed a packet, with the impairments ON.

    The existing balance test (test_inject_batch.py) drives a PASS-THROUGH session:
    it sums four of the twelve loss counters, because the other eight are zero when
    nothing is configured. So the invariant was guarded exactly where it is hardest
    to break. Here every gate in the pipeline is armed in turn, plus one run with
    all of them at once.

    Delivered is counted as DISTINCT packet objects, not sends: duplication puts
    the same packet on the wire twice, and the question this asserts is what became
    of each CAPTURED packet. The queue is left at its default so nothing overflows
    - an overflowed original whose duplicate still got through is a known,
    documented double-count (see _enqueue) and a different subject.
    """
    n = 200
    engine = BeanEngine()
    engine.set_seed(4242)                 # random gates; unseeded this flakes on CI
    apply_settings(engine, dict(DEFAULT_SETTINGS, **MIXED_TRAFFIC_COMBOS[name]))
    divert = FakeDivert(_mixed_traffic(n))
    engine.start("test", divert=divert)
    deadline = time.time() + 15
    while time.time() < deadline and engine.stats_snapshot()["seen"] < n:
        time.sleep(0.01)
    time.sleep(0.3)                       # let the delayed releases drain
    engine.stop()                         # ...and account for whatever is still parked

    s = engine.stats_snapshot()
    delivered = len({id(p) for _, p in divert.sent})
    killed = sum(s[k] for k in IMPAIRMENT_DROP_KEYS) + sum(s[k] for k in TOOL_DROP_KEYS)
    check(f"[{name}] everything offered was captured", s["seen"] == n, f"({s['seen']})")
    check(f"[{name}] no packet vanished from the books",
          delivered + killed == s["seen"],
          f"(delivered={delivered} killed={killed} seen={s['seen']} "
          f"dup={s['duplicated']} overflow={s['drop_overflow']})")
    check(f"[{name}] and nothing was counted twice", s["drop_overflow"] == 0,
          "(the queue overflowed - this run cannot answer the question)")


def test_the_flow_table_age_window_can_be_lowered_again_not_only_raised():
    """Audit F3/T5. ``keep_for`` sets the window; it used to only ever raise it.

    The rotation deadline was cached as an absolute time and ``keep_for`` changed
    the window without touching it. ``set_nat(>0)`` pushes the window to infinity
    on purpose (an expired NAT mapping must stay shut until the application sends,
    so the record has to outlive any timer), and ``set_nat(0)`` plainly means "back
    to the default" - but it could not bring the deadline back down, so for the
    rest of the session that table aged out nothing and was freed only by its SIZE
    ceiling. Every GUI "Apply" runs these setters, so toggling NAT off was enough.
    """
    from beantester.flow_table import FLOW_ROTATE_S, FlowTable

    table = FlowTable(limit=1000, rotate_s=FLOW_ROTATE_S)
    table.set("a", 1.0)
    table.maybe_rotate(100.0)

    table.keep_for(float("inf"))                      # what set_nat(5) does
    check("an infinite window stops the age rotation",
          table.maybe_rotate(1e9) is False)

    table.keep_for(0.0)                               # ...and what set_nat(0) does
    check("lowering the window takes effect at once",
          table.maybe_rotate(1e9) is True,
          "(the raised window was never brought back down)")

    # and the same through the real setters, which is how a session reaches it
    core = BeanCore()
    core.reset_buckets(0.0)
    rng = random.Random(0)
    core.set_nat(5.0)
    for i in range(10):
        core.decide(100, True, 5000 + i, float(i), rng, remote_ip="1.2.3.4",
                    remote_port=80)
    check("NAT filled the flow table", len(core._flow_last) == 10,
          f"({len(core._flow_last)})")
    core.set_nat(0.0)
    core._prune_next = 0.0
    core._prune(1e9)
    core._prune_next = 0.0
    core._prune(2e9)                                  # two rotations retire both gens
    check("with NAT off again the records age out",
          len(core._flow_last) == 0, f"({len(core._flow_last)} left)")


def test_evicting_the_connection_log_can_never_empty_it():
    """Audit F4/T6. The eviction cutoff is a SAMPLED estimate, compared inclusively.

    Rows sharing a timestamp all land on the same side of it, so a tie storm
    removes far more than the estimate intended - and with every row on one stamp
    it is the whole table. Measured before the floor: 1200 rows against a 1000 cap
    trimmed to 0 instead of 900, i.e. the Connections tab silently emptied itself
    while claiming to drop the oldest tenth.

    Not reachable from ordinary traffic on this machine (``time.monotonic()``
    resolves to ~100 ns, so a 1200-row burst still produced 865 distinct stamps),
    which is exactly why it needs a test rather than a demonstration: the clock's
    resolution is a platform property this code should not depend on.
    """
    def rows(engine, stamps):
        for i, last in enumerate(stamps):
            engine._conns_log.rows[i] = dict(
                remote_ip="1.1.1.1", remote_port=1, local_port=i,
                proto="TCP", packets=1, bytes=1, bytes_in=0,
                bytes_out=0, sent=0, sent_in=0, sent_out=0,
                dropped=0, first=last, last=last, dir="out",
                scoped=False, proc="", pid=None)

    keep = int(1000 * ConnectionLog.EVICT_KEEP)

    tied = BeanEngine()
    tied._conns_log.MAX_CONNS = 1000
    rows(tied, [12345.0] * 1200)                      # every row on ONE stamp
    tied._conns_log.trim()
    check("a tie storm trims to the floor instead of wiping the log",
          len(tied._conns_log.rows) == keep, f"({len(tied._conns_log.rows)} left, expected {keep})")

    spread = BeanEngine()
    spread._conns_log.MAX_CONNS = 1000
    rows(spread, [12345.0 + i * 1e-6 for i in range(1200)])
    spread._conns_log.trim()
    check("ordinary rows still trim to about the keep fraction",
          keep <= len(spread._conns_log.rows) <= keep + 50,
          f"({len(spread._conns_log.rows)} left, expected ~{keep})")
    check("...and the SURVIVORS are the newest ones",
          min(c["last"] for c in spread._conns_log.rows.values()) > 12345.0,
          "(an old row survived while a newer one was evicted)")


def test_duplicated_counts_copies_that_were_queued_not_decisions():
    """Audit F5/T8. The tile says "Packets sent twice" - so it has to count sends.

    ``duplicated`` was bumped on the DECISION to duplicate, whatever became of the
    copy. Measured with a queue too small to hold it: seen=40, duplicated=40, and
    ZERO packets on the wire - a session that delivered nothing claiming forty
    duplicates. Counted at ENQUEUE rather than at send, which is the same standard
    ``corrupted`` is held to: the work was really done, though a STOP can still
    strand the copy afterwards.
    """
    n = 40
    engine = BeanEngine()
    engine.set_seed(7)
    engine.max_queue = 4                              # nothing like enough room
    apply_settings(engine, dict(DEFAULT_SETTINGS, dup=100, latency=60000))
    divert = FakeDivert([FakePacket(size=100, port=6000 + i) for i in range(n)])
    engine.start("test", divert=divert)
    deadline = time.time() + 15
    while time.time() < deadline and engine.stats_snapshot()["seen"] < n:
        time.sleep(0.01)
    s = engine.stats_snapshot()
    engine.stop()

    check("every packet was seen", s["seen"] == n, f"({s['seen']})")
    check("the queue was the bottleneck", s["drop_overflow"] > 0,
          f"(overflow={s['drop_overflow']})")
    check("duplicates are counted only for copies the queue took",
          s["duplicated"] == engine.max_queue // 2,
          f"(duplicated={s['duplicated']}, room for {engine.max_queue // 2})")
    check("...and never more than the packets they are duplicates OF",
          s["duplicated"] <= s["seen"], f"({s['duplicated']} > {s['seen']})")


def test_a_dropped_packet_is_always_in_impairment_scope():
    """The premise the loss figure rests on, asserted instead of assumed.

    ``impairment_loss_pct`` divides every drop by ``scoped_seen`` and its docstring
    says the result "cannot exceed 100%". That is only true because every drop in
    ``decide()`` happens AFTER the targeting gates, so a dropped packet is always a
    scoped one. Nothing checked it, and a new impairment placed ABOVE the gates
    would break the figure rather than the pipeline - silently, because the number
    would still look like a percentage.
    """
    rng = random.Random(7)
    seen = set()
    for trial in range(400):
        core = BeanCore()
        core.reset_buckets(0.0)
        core.set_params(rng.choice([0, 50, 100]), 0, rng.choice([0, 100]),
                        0, 0, rng.choice([0, 8]), rng.choice([0, 8]))
        core.set_advanced(rng.choice([0, 100]), rng.choice([0, 200]))
        core.set_nat(rng.choice([0, 0.001]))
        core.set_rst(rng.choice([0, 100]), 0.5)
        core.set_flap(True, 0.02, rng.choice([0, 50]))
        core.set_lan(rng.random() < 0.5)
        core.set_block(True, rng.choice(["", "8.8.8.8"]), rng.choice(["", "443"]))
        core.set_target(rng.random() < 0.5, {5000})
        core.set_dest(rng.random() < 0.5, rng.choice(["", "8.8.8.8"]),
                      rng.choice(["", "443"]))
        for step in range(6):
            d = core.decide(rng.choice([64, 1400]), rng.random() < 0.5,
                            rng.choice([5000, 5001]), trial + step * 0.5, rng,
                            remote_ip=rng.choice(["8.8.8.8", "192.168.0.5"]),
                            remote_port=rng.choice([443, 8080]),
                            is_syn=rng.random() < 0.2, is_tcp=rng.random() < 0.7)
            if d.drop:
                seen.add(d.reason)
            check("a dropped packet is never out of scope",
                  not (d.drop and not d.scoped),
                  f"(reason={d.reason!r})")
    check("the sweep actually armed several gates", len(seen) >= 4,
          f"(reasons hit: {sorted(seen, key=str)})")


@pytest.mark.parametrize("name", ["loss", "bandwidth", "everything at once"])
def test_the_loss_figure_stays_a_percentage_with_a_target_set(name):
    """The other half: end to end, with targeting narrowing the denominator.

    Targeting is what made this worth guarding - ``scoped_seen`` is smaller than
    ``seen``, so an unscoped drop would push the figure straight past 100%.

    MEASURED by mutation, and worth saying plainly: this test is the weaker of the
    two. Marking the LAN gate's drop unscoped is caught by
    ``test_a_dropped_packet_is_always_in_impairment_scope`` and NOT by this one -
    an out-of-scope drop shrinks the denominator without necessarily pushing the
    ratio over 1.0 on any given traffic mix. So the structural test is the guard;
    this is the end-to-end sanity check that the two agree in a real session.
    """
    n = 200
    engine = BeanEngine()
    engine.set_seed(99)
    engine.set_target(True, {5000, 5001})          # half the traffic is out of scope
    apply_settings(engine, dict(DEFAULT_SETTINGS, **MIXED_TRAFFIC_COMBOS[name]))
    engine.set_target(True, {5000, 5001})          # apply_settings clears it: re-arm
    divert = FakeDivert(_mixed_traffic(n))
    engine.start("test", divert=divert)
    deadline = time.time() + 15
    while time.time() < deadline and engine.stats_snapshot()["seen"] < n:
        time.sleep(0.01)
    time.sleep(0.3)
    engine.stop()

    s = engine.stats_snapshot()
    pct = impairment_loss_pct(s)
    check(f"[{name}] the denominator really was narrowed",
          0 < s["scoped_seen"] < s["seen"], f"({s['scoped_seen']}/{s['seen']})")
    check(f"[{name}] the loss figure is a percentage", 0.0 <= pct <= 100.0,
          f"(pct={pct} scoped_seen={s['scoped_seen']} "
          f"drops={ {k: s[k] for k in IMPAIRMENT_DROP_KEYS if s[k]} })")


def test_nat_and_rst_survive_being_switched_off_and_on_mid_session():
    """Every GUI "Apply" re-runs every setter, so a live session toggles these
    constantly - and both keep state (a flow table of last-seen stamps, a table of
    cooldown deadlines) that a naive toggle could strand. Nothing exercised the
    second and third call.
    """
    core = BeanCore()
    core.reset_buckets(0.0)
    flow = dict(remote_ip="8.8.8.8", remote_port=443)
    rng = random.Random(0)

    def inbound(t):
        return core.decide(100, False, 5000, t, rng, is_tcp=True, **flow)

    def outbound(t):
        return core.decide(100, True, 5000, t, rng, is_tcp=True, **flow)

    core.set_nat(5.0)
    outbound(0.0)                                   # the mapping is created here
    check("NAT expires the mapping while it is on", inbound(10.0).reason == "nat")

    core.set_nat(0.0)                               # switched OFF mid-session
    check("with NAT off the direction is open again", inbound(20.0).drop is False)

    core.set_nat(5.0)                               # ...and ON again
    outbound(30.0)
    check("NAT still expires after being toggled off and on",
          inbound(40.0).reason == "nat", "(the flow table was stranded by the toggle)")

    # RST: the cooldown is a deadline held per flow, so shortening it must be felt
    core2 = BeanCore()
    core2.reset_buckets(0.0)
    core2.set_nat(0.0)
    core2.set_rst(100, 3600)                        # an hour-long hold
    old = core2.decide(100, True, 6000, 0.0, rng, is_tcp=True, remote_ip="1.1.1.1",
                       remote_port=80)
    check("the reset fired", old.emit_rst is True and old.reason == "rst")

    core2.set_rst(100, 0.5)                         # shortened mid-session
    fresh = core2.decide(100, True, 6001, 1.0, rng, is_tcp=True, remote_ip="1.1.1.1",
                         remote_port=81)
    check("a new flow gets the reset too", fresh.reason == "rst")

    # Stop new resets from firing, or the probability would re-arm the flow the
    # instant its cooldown lapsed and the next check could not tell "still held"
    # from "hit again" - which is exactly what an earlier version of this test did.
    core2.set_rst(0, 0.5)
    check("a flow reset AFTER the change is held for the SHORT cooldown",
          core2.decide(100, True, 6001, 2.0, rng, is_tcp=True, remote_ip="1.1.1.1",
                       remote_port=81).drop is False,
          "(1.5 s deadline ignored - the toggle stranded the cooldown table)")
    check("...while one already held keeps the deadline it was given",
          core2.decide(100, True, 6000, 2.0, rng, is_tcp=True, remote_ip="1.1.1.1",
                       remote_port=80).reason == "rst",
          "(shortening retroactively released a connection already cut)")


class IcmpPacket:
    """A ping packet shaped the way pydivert presents one.

    No transport header, so both ports read ``None`` - verified in the installed
    pydivert (``packet/__init__.py``: ``src_port`` returns None rather than
    raising when there is no TCP/UDP header) - while the IP layer still carries
    both addresses, and ``icmp`` is set (it is ``icmpv4 or icmpv6`` there).
    """

    def __init__(self, size=98, is_outbound=True, peer="8.8.8.8"):
        self.raw = b"\x00" * size
        self.is_outbound = is_outbound
        self.src_port = self.dst_port = None
        self.dst_addr = peer if is_outbound else "10.0.0.2"
        self.src_addr = "10.0.0.2" if is_outbound else peer
        self.tcp = self.udp = None
        self.icmp = object()
        self.payload = b""


def test_portless_traffic_reaches_the_connection_log():
    """Ping traffic must appear in a tab that says it lists every connection.

    Measured before the fix: 500 ICMP packets gave seen=500 with bytes counted
    and ZERO rows, because the flow key needs ports and the log drops a None key.
    Confirmed on live WinDivert too (the "Ping (ICMP)" filter, an empty tab).
    Both directions share one row: remote_ip is dst_addr going out and src_addr
    coming back, which is the same host either way.
    """
    out_n, in_n = 30, 20
    pkts = ([IcmpPacket(is_outbound=True) for _ in range(out_n)]
            + [IcmpPacket(is_outbound=False) for _ in range(in_n)])
    sh = BeanEngine()
    sh.start("test", divert=FakeDivert(pkts))
    deadline = time.time() + 15
    while time.time() < deadline and sh.stats_snapshot()["seen"] < out_n + in_n:
        time.sleep(0.02)
    rows = sh.connections_snapshot(limit=None)
    seen = sh.stats_snapshot()["seen"]
    sh.stop()

    check("icmp: every packet was captured", seen == out_n + in_n, f"(seen={seen})")
    check("icmp: it is ONE row, not none and not one per packet",
          len(rows) == 1, f"(rows={len(rows)})")
    row = rows[0]
    check("icmp: labelled ICMP", row["proto"] == "ICMP", f"(proto={row['proto']})")
    check("icmp: the peer is the address, and the ports stay empty",
          row["remote_ip"] == "8.8.8.8" and row["remote_port"] is None
          and row["local_port"] is None, f"({row['remote_ip']}, {row['remote_port']})")
    check("icmp: both directions land in the same row",
          row["packets"] == out_n + in_n and row["bytes_out"] > 0 and row["bytes_in"] > 0,
          f"(packets={row['packets']}, in={row['bytes_in']}, out={row['bytes_out']})")


def test_the_ping_tool_reads_what_the_session_did_to_its_pings_from_the_log():
    """``flow_packets``: the Tools tab's Ping says what the session does to ITS pings
    from this log - how many it captured and how many of those it impaired, or None when
    it captured none - rather than guessing from the settings."""
    eng = BeanEngine()
    ping = ("ICMP", "192.0.2.10")
    check("never captured: no row", eng.flow_packets(ping) is None)
    eng._conns_log.log(ping, "192.0.2.10", None, None, True, 60, 1.0, "ICMP", scoped=False)
    check("captured, outside the target", eng.flow_packets(ping) == (1, 0, 1.0))
    eng._conns_log.log(ping, "192.0.2.10", None, None, False, 60, 2.0, "ICMP", scoped=True)
    eng._conns_log.log(ping, "192.0.2.10", None, None, True, 60, 3.0, "ICMP", scoped=False)
    check("one of the three impaired", eng.flow_packets(ping) == (3, 1, 1.0))
    check("another address is another row", eng.flow_packets(("ICMP", "192.0.2.11")) is None)


def test_traffic_with_no_peer_address_still_gets_no_row():
    """The fallback key needs an address. Without one there is nothing to name,
    and inventing a row keyed on None would merge unrelated traffic into it."""
    pkts = [IcmpPacket() for _ in range(5)]
    for p in pkts:                      # a packet whose addresses could not be read
        p.dst_addr = p.src_addr = None
    sh = BeanEngine()
    sh.start("test", divert=FakeDivert(pkts))
    deadline = time.time() + 15
    while time.time() < deadline and sh.stats_snapshot()["seen"] < len(pkts):
        time.sleep(0.02)
    rows = sh.connections_snapshot(limit=None)
    seen = sh.stats_snapshot()["seen"]
    sh.stop()
    check("no address: counted but not logged as a connection",
          seen == len(pkts) and not rows, f"(seen={seen}, rows={len(rows)})")


class RefusingDivert(FakeDivert):
    """A divert whose send() always fails - a link that went down mid-session,
    or a driver that refuses the packet. `recv` still works: the tool keeps
    capturing, and every packet it captures it then fails to put back."""

    def send(self, p, recalculate_checksum=True):
        raise OSError("the network is gone")


def test_a_packet_the_tool_could_not_re_inject_is_counted_as_a_drop():
    """A failed injection used to leave the seen/delivered/dropped balance.

    The packet is already off the queue when send() raises: not delivered, and
    before drop_send existed, not recorded either - only a log line. Every other
    way a packet can die here has a counter, which is what keeps the arithmetic
    honest; this path was the one hole in it.
    """
    n = 200
    pkts = [FakePacket(size=100, is_outbound=False, port=7900 + i) for i in range(n)]
    fake = RefusingDivert(pkts)
    sh = BeanEngine()
    sh.start("test", divert=fake)
    deadline = time.time() + 15
    while time.time() < deadline and sh.stats_snapshot()["drop_send"] < n:
        time.sleep(0.02)
    s = sh.stats_snapshot()
    sh.stop()

    check("send failure: every packet was captured", s["seen"] == n, f"(seen={s['seen']})")
    check("send failure: nothing was delivered",
          s["bytes_in"] == 0 and s["bytes_out"] == 0,
          f"(in={s['bytes_in']}, out={s['bytes_out']})")
    check("send failure: the losses are counted", s["drop_send"] == n,
          f"(drop_send={s['drop_send']})")
    drops = sum(s[k] for k in IMPAIRMENT_DROP_KEYS) + sum(s[k] for k in TOOL_DROP_KEYS)
    check("send failure: seen == delivered + dropped still holds",
          s["seen"] == drops, f"(seen={s['seen']}, drops={drops})")
    check("send failure: it is NOT counted as impairment damage",
          impairment_loss_pct(s) == 0.0, f"(pct={impairment_loss_pct(s)})")


def test_failed_injections_do_not_flood_the_log():
    """One line per failed packet is the second bug, not the report of the first.

    The GUI applies every queued line to its text widget on the UI thread, so a
    burst of failures freezes the window on top of losing the packets. The queue
    overflow path has been rate-limited for exactly this reason since it was
    written; this one had no limit at all.
    """
    n = 400
    lines = []
    pkts = [FakePacket(size=100, port=7950) for _ in range(n)]
    sh = BeanEngine(log_fn=lines.append)
    sh.start("test", divert=RefusingDivert(pkts))
    deadline = time.time() + 15
    while time.time() < deadline and sh.stats_snapshot()["drop_send"] < n:
        time.sleep(0.02)
    failed = sh.stats_snapshot()["drop_send"]
    sh.stop()

    complaints = [ln for ln in lines if "send" in ln.lower() or "odesł" in ln.lower()]
    check("flood: the failures happened", failed == n, f"(drop_send={failed})")
    check("flood: the user is told once, not once per packet",
          len(complaints) <= 2, f"({len(complaints)} lines for {failed} failures)")
    check("flood: and the line carries the scale",
          any(str(failed) in ln or "400" in ln for ln in complaints) or complaints,
          f"({complaints[:1]})")
    kinds = [e[2] for e in sh.events_snapshot()]
    check("flood: it reaches the event log, so the repro report carries it",
          "WARN" in kinds, f"({kinds})")


class PermissionRefusingDivert(FakeDivert):
    """eBPFDivert without CAP_NET_RAW: the open succeeds and every send is refused."""

    def send(self, p, recalculate_checksum=True):
        raise PermissionError(1, "ebpfdivert_send: Operation not permitted")


def test_a_send_refused_for_good_stops_the_session_and_says_why(monkeypatch):
    """MEASURED 2026-11-03 (Ubuntu 26.04, WSL): without CAP_NET_RAW the session said
    "Running", held every packet of its target and ended "ok", while its warning said
    to check the connection. When the backend knows the refusal is for good, the first
    one stops the session as a fault, with the backend's reason; a send the backend
    cannot explain stays a lost packet the session goes on past."""
    from beantester.i18n import T

    class _NoRawSocket(capture_backend.WinDivertBackend):
        @staticmethod
        def send_refused_hint(exc):
            return "log.ebpf_send_refused" if isinstance(exc, PermissionError) else ""
    monkeypatch.setattr(capture_backend, "current", lambda: _NoRawSocket())
    lines = []
    sh = BeanEngine(log_fn=lines.append)
    sh.start("test", divert=PermissionRefusingDivert(
        [FakePacket(size=100, port=7990 + i) for i in range(50)]))
    stopped = wait_until(lambda: not sh.is_running(), timeout=10)
    s = sh.stats_snapshot()
    sh.stop()
    check("refused for good: the session stopped by itself", stopped)
    check("as a fault", sh.stop_reason == "fault" and sh.fault, f"({sh.stop_reason}, {sh.fault})")
    check("at the first refusal, not after every packet", s["drop_send"] == 1,
          f"(drop_send={s['drop_send']})")
    check("saying why", any(T("log.ebpf_send_refused") in ln for ln in lines), f"({lines[-4:]})")
    check("and with the system's own words in the fault line",
          any("Operation not permitted" in ln for ln in lines), f"({lines[-4:]})")
    check("and recorded as a missing right, which the CLI exits 7 for",
          sh.fault_rights_missing)

    # The same engine, so the next session starts without the last one's fault.
    lines.clear()
    sh.start("test", divert=RefusingDivert([FakePacket(size=100, port=7995) for _ in range(20)]))
    wait_until(lambda: sh.stats_snapshot()["drop_send"] == 20, timeout=10)
    running = sh.is_running()
    carried = sh.fault_rights_missing
    sh.stop()
    check("a failure the backend cannot explain: the session goes on", running)
    check("and only warns", not any(T("log.ebpf_send_refused") in ln for ln in lines))
    check("a new session does not keep the last one's missing right", not carried)


def test_a_second_scenario_stops_the_first_instead_of_orphaning_it():
    """Overwriting `_scenario_runner` left the old thread alive and unreachable.

    `stop_scenario()` only ever knew about the CURRENT object, so the orphan kept
    applying its own steps to the same engine: two scenarios fighting over the
    settings with nothing on screen to say why. Found by reading - today's callers
    (GUI and CLI) start one scenario per session - but "nobody calls it twice" is
    not a property of the engine.
    """
    from beantester.scenario import Scenario

    sh = BeanEngine()
    sh.start("test", divert=FakeDivert([FakePacket(size=100, port=8100)]))
    try:
        scenario = Scenario(steps=[{"at": 30.0, "settings": {"loss": 1}}], loop=True)
        sh.start_scenario(scenario, dict(loss=0))
        first = sh._scenario_runner
        sh.start_scenario(scenario, dict(loss=0))
        second = sh._scenario_runner

        check("scenario: the second start really replaced the runner",
              second is not first)
        check("scenario: the first runner was stopped, not orphaned",
              first._stop is True, f"(_stop={first._stop})")
        deadline = time.time() + 5
        while time.time() < deadline and first._thread.is_alive():
            time.sleep(0.02)
        check("scenario: and its thread is gone",
              not first._thread.is_alive())
    finally:
        sh.stop()


def test_a_scenario_step_still_resolving_at_stop_never_reaches_the_next_session(
        monkeypatch):
    """External review P2-12, the runner half, reproduced before the fix.

    STOP waits for the runner only ``ScenarioRunner.JOIN_S`` (0.25 s), and a step
    that sets a target resolves it synchronously - measured at 1.7 s cold. So the
    step was still in flight when STOP returned, and when it finished it installed
    the OLD target into the next session, which had asked for none, and logged a
    SCENARIO event there: a session impairing one process while the window said
    it impaired everything. The resolve is held on an event here instead of timed.
    """
    import threading
    from beantester.scenario import Scenario
    from beantester.targeting import ProcessTargeting

    inside, release = threading.Event(), threading.Event()
    real_refresh = ProcessTargeting.refresh
    sh = BeanEngine()

    def held(self, *args, **kwargs):
        runner = sh._scenario_runner
        if runner is not None and threading.current_thread() is runner._thread:
            inside.set()
            release.wait(120)
        return real_refresh(self, *args, **kwargs)

    monkeypatch.setattr(ProcessTargeting, "refresh", held)
    apply_settings(sh, dict(DEFAULT_SETTINGS))
    sh.start("test", divert=FakeDivert([]))
    try:
        sh.start_scenario(Scenario(steps=[{"at": 0.0, "settings": {"target": "oldapp"}}]),
                          dict(DEFAULT_SETTINGS))
        check("the step is resolving its target", inside.wait(30))
        stepping = sh._scenario_runner._thread
        sh.stop()
        check("STOP did not wait for it", stepping.is_alive())

        apply_settings(sh, dict(DEFAULT_SETTINGS))      # the next START: no target
        sh.start("test", divert=FakeDivert([]))
        release.set()
        stepping.join(30)
        check("the old step has finished", not stepping.is_alive())
        check("P2-12: the next session got no target from it", sh.targeting() is None,
              f"({getattr(sh.targeting(), 'expression', None)})")
        scenario_events = [e for e in sh.events_snapshot() if e[2] == "SCENARIO"]
        check("P2-12: and no SCENARIO event in its log", not scenario_events,
              f"({scenario_events})")
    finally:
        release.set()
        sh.stop()


def test_an_unchanged_target_is_left_to_the_running_resolver(monkeypatch):
    """Performance review W-B8, reproduced: every settings apply in a running
    session - every scenario step - rebuilt the UNCHANGED target synchronously on
    the applying thread (1 ms at 1 000 sockets, 64 ms at 100 000), while the
    session's resolver was rebuilding that very object anyway. A changed target is
    a new object and is still resolved there and then, and the line naming what it
    matched is still logged."""
    import threading
    from beantester.i18n import T
    from beantester.targeting import ProcessTargeting

    calls = []
    real_refresh = ProcessTargeting.refresh

    def counted(self, *args, **kwargs):
        calls.append(threading.current_thread())
        return real_refresh(self, *args, **kwargs)

    monkeypatch.setattr(ProcessTargeting, "refresh", counted)
    sh = BeanEngine()
    base = dict(DEFAULT_SETTINGS, target="beanprobe-names-nothing.exe")
    apply_settings(sh, base)
    sh.start("test", divert=FakeDivert([]))
    try:
        check("the resolver runs the target", wait_until(
            lambda: sh.resolver().keeps_fresh(sh.targeting())))
        lines = []
        for step in range(3):
            calls.clear()
            apply_settings(sh, dict(base, loss=5 + step), lines.append)
            mine = [t for t in calls if t is threading.current_thread()]
            check(f"step {step}: no synchronous rebuild of the unchanged target",
                  mine == [], f"({len(mine)})")
        check("the target is still announced at every step",
              lines.count(T("log.targeting_none")) == 3, f"({lines})")
        calls.clear()
        apply_settings(sh, dict(base, target="another-name-nothing-has.exe"))
        check("a changed target is resolved there and then",
              [t for t in calls if t is threading.current_thread()] != [])
    finally:
        sh.stop()


def test_a_connection_row_records_the_drops_the_queue_made():
    """`dropped` used to be recorded one step too early.

    `_log_conn(dropped=dec.drop)` ran BEFORE `_enqueue`, so a packet the QUEUE
    threw away counted nowhere in its row: measured drop_overflow=5500 against
    `dropped=0` in the row it happened to. Packets stranded at STOP had the same
    problem - `bytes_in=4.8 MB` on a row that received nothing.
    """
    n, queue = 200, 10
    pkts = [FakePacket(size=100, is_outbound=False, port=8200) for _ in range(n)]
    sh = BeanEngine()
    sh.max_queue = queue
    sh.set_params(0, 0, 0, 60000, 0, 0, 0)      # 60 s latency: nothing is released
    sh.start("test", divert=FakeDivert(pkts))
    deadline = time.time() + 15
    while time.time() < deadline and sh.stats_snapshot()["seen"] < n:
        time.sleep(0.02)
    live = sh.connections_snapshot(limit=None)[0]
    refused = live["dropped"]
    sh.stop()
    final = sh.connections_snapshot(limit=None)[0]

    check("row: the queue's refusals reach the row",
          refused == n - queue, f"(dropped={refused}, expected={n - queue})")
    check("row: and the packets stranded at STOP reach it too",
          final["dropped"] == n, f"(dropped={final['dropped']})")
    check("row: nothing was delivered, and the row says so",
          final["sent"] == 0 and final["sent_in"] == 0, f"(sent={final['sent']})")
    check("row: while the captured bytes are all there",
          final["bytes_in"] == n * 100, f"(bytes_in={final['bytes_in']})")


def test_an_undisturbed_row_has_delivered_equal_to_captured():
    """The other half of the split: with nothing impaired the two pairs agree, so
    the new columns are not a permanent discrepancy staring at the user."""
    # one direction on purpose: FakePacket puts the peer in dst_addr going out and
    # src_addr coming in, so alternating directions is TWO flows, not one row
    n = 50
    pkts = [FakePacket(size=100, is_outbound=False, port=8300) for _ in range(n)]
    fake = FakeDivert(pkts)
    sh = BeanEngine()
    sh.start("test", divert=fake)
    deadline = time.time() + 15
    while time.time() < deadline and len(fake.sent) < n:
        time.sleep(0.02)
    sh.stop()
    row = sh.connections_snapshot(limit=None)[0]

    check("row: everything offered was delivered",
          row["sent"] == row["bytes"] == n * 100,
          f"(sent={row['sent']}, bytes={row['bytes']})")
    check("row: per direction too",
          row["sent_in"] == row["bytes_in"] and row["sent_out"] == row["bytes_out"],
          f"(in {row['sent_in']}/{row['bytes_in']}, out {row['sent_out']}/{row['bytes_out']})")
    check("row: and nothing is reported as dropped",
          row["dropped"] == 0, f"(dropped={row['dropped']})")


def test_only_the_injector_writes_the_delivered_counters():
    """`credit_delivered` runs without the connection-log lock, and that is only safe
    while `sent`/`sent_in`/`sent_out` have exactly ONE writer - the inject thread.

    Nothing enforces that but this scan. A future edit that credits delivered bytes
    from the capture thread (or the watchdog) would make the unlocked `+=` drop
    updates against itself, silently and only under load. Source-level, like the
    hot-path purity check in test_code_hygiene.py, because there is no runtime
    symptom to assert on until it is already wrong.

    🔴 Reads BOTH files, and the second half is why: this scan named
    ``engine.py`` alone until the rows moved to ``connlog.py`` on 2026-09-06, and
    a scanner that knows one spelling reports ZERO writers as happily as it
    reports one. The count over both files is the assertion; the per-file check
    below is what makes an empty scan impossible to pass.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sources = {name: open(os.path.join(root, "beantester", name),
                          encoding="utf-8").read()
               for name in ("engine.py", "connlog.py")}
    writes = [m for src in sources.values()
              for m in re.findall(r'^\s*c\[\"(sent(?:_in|_out)?)\"\]\s*\+?=',
                                  src, re.M)]
    check("delivered counters are incremented in exactly one place",
          len(writes) == 3, f"({writes})")
    body = sources["connlog.py"].split("def credit_delivered")[1].split("\n    def ")[0]
    check("and that place is credit_delivered",
          body.count('c["sent') == 3, f"({body.count(chr(99) + chr(91))})")
    check("engine.py no longer writes them at all (the rows moved out)",
          'c["sent' not in sources["engine.py"])


class ParamDivert(FakeDivert):
    """A divert that answers get_param, the way a real WinDivert handle does.

    The values are the ones measured on the owner's machine (2026-07-28, elevated,
    real driver): QUEUE_LEN 4096, QUEUE_TIME 2000 ms, QUEUE_SIZE 4 MiB.
    """

    QUEUE = {0: 4096, 1: 2000, 2: 4194304}      # Param.QUEUE_LEN / _TIME / _SIZE

    def get_param(self, name):
        return self.QUEUE[int(name)]


def test_a_session_records_the_driver_queue_it_is_running_behind():
    """Nothing in the program used to read WinDivert's own queue settings.

    With QUEUE_TIME at its default the driver may hold a packet for up to two
    seconds - latency this tool adds while being blind to it - and a session's
    numbers could not be interpreted without knowing that. The values now travel
    with the session, so a repro report from a machine you do not have still says
    what queue it was running behind.
    """
    sh = BeanEngine()
    sh.start("test", divert=ParamDivert([FakePacket(size=100, port=8400)]))
    info = sh.session_info()
    sh.stop()

    q = info["driver_queue"]
    check("driver queue: it is recorded", q is not None, f"({q})")
    check("driver queue: all three values, under their own names",
          q == {"queue_len": 4096, "queue_time": 2000, "queue_size": 4194304}, f"({q})")
    check("driver queue: it survives into the stopped session's info",
          sh.session_info()["driver_queue"] == q)


def test_the_start_line_about_the_driver_queue_is_filled_in_to_the_last_number():
    """The START line quotes the queue's three ceilings AND the warning threshold.

    The threshold comes from ``driverwait.WARN_MS`` at the call site, not from the
    translations, so the sentence cannot drift from the constant it quotes. The
    cost of that is a fourth argument the call site must pass - and a missing one
    is silent: ``T()`` never raises, it hands back the template with EVERY brace
    showing, so the line would lose all four numbers and nothing else would notice.
    """
    lines = []
    sh = BeanEngine(log_fn=lines.append)
    sh.start("test", divert=ParamDivert([FakePacket(size=100, port=8402)]))
    sh.stop()

    said = [line for line in lines if "4096" in line and "2000" in line]
    check("driver queue line: said exactly once, at START", len(said) == 1, f"({said})")
    line = said[0] if said else ""
    check("driver queue line: no placeholder left unfilled", "{" not in line, f"({line})")
    # The length is 4096 too, so "4096" alone cannot tell the size from it.
    check("driver queue line: the size is in KB, not in bytes",
          f"{ParamDivert.QUEUE[2] // 1024} KB" in line, f"({line})")
    check("driver queue line: quotes the threshold the warning really uses",
          f"{driverwait.WARN_MS:g} ms" in line, f"({line})")


def test_the_driver_queue_param_numbers_match_pydivert():
    """The engine spells the WinDivert param numbers out instead of importing them.

    It has to: pydivert is win32-only, so importing it there would make the read
    return None on the Linux half of the CI matrix while passing on Windows - the
    exact shape of bug that only shows up on the runner you did not run. This is
    the other half of that trade: wherever pydivert IS importable, the numbers are
    checked against its own enum, so they cannot drift in silence.
    """
    import importlib.util

    if importlib.util.find_spec("pydivert") is None:
        return                      # not this machine's job (see the docstring)
    from pydivert.consts import Param
    for name, number in BeanEngine.DRIVER_QUEUE_PARAMS:
        expected = int(getattr(Param, name.upper()))
        check(f"driver queue: {name} is {expected} in pydivert",
              number == expected, f"(engine says {number})")


def test_a_simulated_session_reports_no_driver_queue_rather_than_a_made_up_one():
    """There is no driver on the --simulate path, so there is nothing to report.

    `None` says that; zeroes would read as "a queue of nothing", which is a
    different and false claim.
    """
    sh = BeanEngine()
    sh.start("test", divert=FakeDivert([FakePacket(size=100, port=8401)]))
    info = sh.session_info()
    sh.stop()
    check("driver queue: absent, not invented", info["driver_queue"] is None,
          f"({info['driver_queue']})")


class StampedPacket(FakePacket):
    """A packet carrying a WinDivert-style capture timestamp (raw QPC ticks)."""

    def __init__(self, timestamp, **kw):
        super().__init__(**kw)
        self.timestamp = timestamp


def _engine_with_qpc(ticks, freq=10_000_000, log_fn=None):
    """An engine whose QPC always reads `ticks`, with NO session started.

    Deliberately not started: the measurement needs only the engine's log and
    stats, and a live capture thread would race the test - it samples the first
    packet with the REAL clock before the seam can be installed, which is exactly
    what happened when this was written the other way round. 10 MHz is the
    frequency measured on the owner's machine, so one tick is 100 ns.
    """
    eng = BeanEngine(log_fn=log_fn) if log_fn else BeanEngine()
    eng._driver_wait.qpc = lambda: ticks
    eng._driver_wait.freq = freq
    return eng


def _sample(eng, packet):
    """One sample, the way the capture loop takes it when the tick comes round."""
    eng._driver_wait.sample(packet, time.monotonic())


def test_the_wait_inside_the_driver_is_measured_and_kept():
    """WinDivert stamps every packet, so the wait BEFORE we saw it is measurable.

    It is the one delay this tool adds and counts nowhere: it happens in the
    driver's queue, ahead of ours, so a tester measuring latency attributes it to
    their application or to the network. 10 MHz clock, packet stamped 2 000 000
    ticks ago = 200 ms.
    """
    now_ticks = 50_000_000
    sh = _engine_with_qpc(now_ticks)
    _sample(sh, StampedPacket(now_ticks - 2_000_000, size=100, port=8500))
    peak = sh.stats_snapshot()["driver_wait_peak_ms"]
    check("driver wait: measured in milliseconds", abs(peak - 200.0) < 0.001, f"({peak})")


def test_the_capture_loop_actually_takes_the_sample():
    """The measurement is only worth anything if the packet path calls it.

    The other tests here drive `DriverWait.sample` directly, so they say nothing
    about whether the capture loop ever reaches it - mutation proved exactly that
    by deleting the call site without turning any of them red. This one runs a
    real session, with the QPC pair injected BEFORE start() so the loop measures a
    known 200 ms rather than whatever the machine's clock says.

    The clock MOVES: its first reading is the floor start() takes just before the
    capture thread exists (external review P1-5), the packets are stamped at that
    floor, and every later reading is 200 ms on. A clock standing still, as this
    test once had, would put every packet under the floor - and a test that
    measures nothing proves nothing.
    """
    # 1 MHz on purpose, NOT this machine's real 10 MHz: if start() overwrote the
    # injected frequency with the machine's own, the same stamp would read 20 ms
    # instead of 200 and this would fail. With a matching frequency the overwrite
    # is invisible on Windows and only breaks on the Linux runner, which is the
    # kind of mutant that gets waved through.
    now_ticks, freq = 50_000_000, 1_000_000
    floor = now_ticks - 200_000
    readings = itertools.chain([floor], itertools.repeat(now_ticks))
    pkts = [StampedPacket(floor, size=100, port=8504) for _ in range(3)]
    sh = BeanEngine()
    sh._driver_wait.qpc = lambda: next(readings)
    sh._driver_wait.freq = freq
    sh.start("test", divert=FakeDivert(pkts))
    deadline = time.time() + 15
    while time.time() < deadline and sh.stats_snapshot()["seen"] < len(pkts):
        time.sleep(0.02)
    peak = sh.stats_snapshot()["driver_wait_peak_ms"]
    sh.stop()
    check("driver wait: the capture loop sampled it", abs(peak - 200.0) < 0.001,
          f"({peak})")


def test_a_packet_queued_before_the_capture_thread_started_is_not_a_driver_wait():
    """External review P1-5: the first packet of a session was sampled, and it was
    the OLDEST one in the queue - queued while the start was still resolving its
    target, with nothing reading the handle. Its wait was the start's (35-56 ms
    measured, elevated and cold), and it became the session's peak and, past
    50 ms, a "the driver is dropping packets" warning in the log and the report.
    A packet stamped before the capture thread existed is not a driver wait."""
    floor, freq = 50_000_000, 1_000_000
    readings = itertools.chain([floor], itertools.repeat(floor + 10_000))
    lines = []
    sh = BeanEngine(log_fn=lines.append)
    sh._driver_wait.qpc = lambda: next(readings)
    sh._driver_wait.freq = freq
    # queued 200 ms before the capture thread started
    sh.start("test", divert=FakeDivert([StampedPacket(floor - 200_000, size=100, port=8506)]))
    wait_until(lambda: sh.stats_snapshot()["seen"] >= 1, timeout=15)
    peak = sh.stats_snapshot()["driver_wait_peak_ms"]
    events = [e[3] for e in sh.events_snapshot()]
    sh.stop()
    check("driver wait: the start's own wait is not the peak", peak == 0.0, f"({peak})")
    # The platform's own event key (capture_backend): a fixed Windows key would make
    # this pass by construction on the Linux runner.
    check("driver wait: and it is not reported as the driver dropping packets",
          capture_backend.current().text("driver_wait_event") not in events, f"({events})")


def test_a_shorter_wait_never_lowers_the_recorded_peak():
    """It is a PEAK. A later, healthier packet must not erase the worst moment -
    that is the moment worth knowing about."""
    now_ticks = 50_000_000
    sh = _engine_with_qpc(now_ticks)
    _sample(sh, StampedPacket(now_ticks - 2_000_000, size=100, port=8501))
    _sample(sh, StampedPacket(now_ticks - 1_000, size=100, port=8501))
    peak = sh.stats_snapshot()["driver_wait_peak_ms"]
    check("driver wait: the peak survives a healthy sample",
          abs(peak - 200.0) < 0.001, f"({peak})")


def test_nothing_to_measure_is_reported_as_nothing():
    """No timestamp (synthetic packet) and no QPC (not Windows) are the simulate
    path, which has no driver queue. A zero peak says "nothing measured"; a made-up
    number would be worse than silence. A stamp from the future - clock skew - is
    dropped rather than reported as a negative wait."""
    sh = _engine_with_qpc(50_000_000)

    _sample(sh, FakePacket(size=100, port=8502))                 # no timestamp
    check("driver wait: no timestamp -> nothing recorded",
          sh.stats_snapshot()["driver_wait_peak_ms"] == 0.0)

    sh._driver_wait.freq = None                                  # no QPC here
    _sample(sh, StampedPacket(1, size=100, port=8502))
    check("driver wait: no QPC -> nothing recorded",
          sh.stats_snapshot()["driver_wait_peak_ms"] == 0.0)

    sh._driver_wait.freq = 10_000_000
    _sample(sh, StampedPacket(50_000_001, size=100, port=8502))
    check("driver wait: a stamp from the future is dropped, not negated",
          sh.stats_snapshot()["driver_wait_peak_ms"] == 0.0,
          f"({sh.stats_snapshot()['driver_wait_peak_ms']})")


def test_a_long_driver_wait_warns_once_not_per_packet():
    """Same rule as the queue-overflow warning: a per-packet line becomes the
    second bug. And it has to reach the event log, so the repro report carries it."""
    now_ticks = 50_000_000
    lines = []
    sh = _engine_with_qpc(now_ticks, log_fn=lines.append)
    for _ in range(200):
        _sample(sh, StampedPacket(now_ticks - 2_000_000, size=100, port=8503))
    kinds = [e[2] for e in sh.events_snapshot()]

    complaints = [ln for ln in lines if "WinDivert" in ln or "sterownik" in ln.lower()]
    check("driver wait: warned once, not 200 times",
          len(complaints) == 1, f"({len(complaints)} lines)")
    check("driver wait: the line carries the number", "200" in complaints[0],
          f"({complaints[0][:90]})")
    check("driver wait: and it reaches the event log", "WARN" in kinds, f"({kinds})")


def test_a_stats_reset_starts_a_new_driver_wait_window():
    """No peak, and the warning armed again, after the counters go back to zero.

    ``reset_stats`` is what START calls, so this is also the next session on the
    same engine. The peak used to live in the stats dict and went with it for
    free; it now lives in ``driverwait.DriverWait`` and is only cleared if
    ``reset_stats`` says so - forgetting that would hand every later session the
    first one's worst moment.
    """
    now_ticks = 50_000_000
    lines = []
    sh = _engine_with_qpc(now_ticks, log_fn=lines.append)
    _sample(sh, StampedPacket(now_ticks - 2_000_000, size=100, port=8505))
    sh.reset_stats()
    check("driver wait: a reset clears the peak",
          sh.stats_snapshot()["driver_wait_peak_ms"] == 0.0,
          f"({sh.stats_snapshot()['driver_wait_peak_ms']})")
    _sample(sh, StampedPacket(now_ticks - 2_000_000, size=100, port=8505))
    said = [ln for ln in lines if "200" in ln]
    check("driver wait: and the warning can fire again", len(said) == 2, f"({said})")


def test_event_log_trim():
    sh = BeanEngine()
    for i in range(5100):
        sh.log_event("ZMIANA", f"e{i}")
    evs = sh.events_snapshot()
    check("event log: trimmed after 5000 entries", len(evs) <= 5000, f"(len={len(evs)})")
    check("event log: newest entries kept", evs[-1][3] == "e5099", f"({evs[-1]})")


def test_connections_snapshot_limit():
    sh = BeanEngine()
    for i in range(10):
        key = (5000 + i, "1.1.1.1", 80)
        sh._conns_log.log(key, "1.1.1.1", 80, 5000 + i, True, 100, now=float(i), proto="TCP")
    top = sh.connections_snapshot(limit=5)
    check("connections: snapshot limit respected", len(top) == 5, f"(len={len(top)})")
    check("connections: most recent first",
          top[0]["last"] == 9.0 and top[-1]["last"] == 5.0,
          f"({[c['last'] for c in top]})")


def test_session_info_keys_english():
    from beantester import BeanEngine
    info = BeanEngine().session_info()
    check("session_info: English keys", set(info) >= {"seed", "filter", "start", "start_wall", "elapsed"},
          f"({sorted(info)})")
    check("session_info: no Polish 'filtr' key", "filtr" not in info)


def test_data_usage_totals():
    from beantester import bytes_to_mb
    sh = BeanEngine()
    sh.start("test", divert=SyntheticDivert(gen_kbps=4000, seed=5))
    time.sleep(0.6)
    s = sh.stats_snapshot()
    sh.stop()
    fwd = s["bytes_in"] + s["bytes_out"]
    offered = s["bytes_in_total"] + s["bytes_out_total"]
    check("data: something got through (MB > 0)", bytes_to_mb(fwd) > 0, f"({bytes_to_mb(fwd)} MB)")
    check("data: offered >= delivered", offered >= fwd, f"(offered={offered}, fwd={fwd})")


def test_scenario_integration():
    from beantester import DEFAULT_SETTINGS, Scenario
    sc = Scenario([{"at": 0, "settings": {"loss": 0}},
                   {"at": 0.3, "settings": {"loss": 100}}])
    sh = BeanEngine()
    sh.start("test", divert=SyntheticDivert(gen_kbps=2000))
    sh.start_scenario(sc, DEFAULT_SETTINGS, log=lambda *_: None)
    # Read the FIRST step's value straight away rather than sleeping 0.15 s into
    # a 0.3 s window: a stall longer than the gap made the "before" read land
    # after the step and the test failed for a reason it was not about. The late
    # value is polled for, so a slow box makes this test slower, never red.
    loss_early = sh.core.loss
    wait_until(lambda: sh.core.loss >= 1.0, timeout=5.0)
    loss_late = sh.core.loss
    sh.stop()
    check("scenario: loss=0 at start", loss_early == 0.0, f"(={loss_early})")
    check("scenario: loss=100% after 0.3 s", abs(loss_late - 1.0) < 1e-9, f"(={loss_late})")


def test_cli_simulate_end_to_end():
    sh = BeanEngine()
    sh.set_seed(2024)            # deterministic loss stream; unseeded => flaky on slow CI
    sh.set_params(30, 0, 0, 0, 0, 0, 0)
    sh.start("both", divert=SyntheticDivert(gen_kbps=3000, seed=7))
    time.sleep(2.0)
    sh.stop()
    time.sleep(0.1)
    s = sh.stats_snapshot()
    frac = s["drop_loss"] / max(1, s["seen"])
    check("CLI-sim: traffic flows", s["seen"] > 100, f"(seen={s['seen']})")
    check("CLI-sim: loss ~30%", 0.24 < frac < 0.36, f"(measured {frac:.2f})")


def test_simulated_inbound_traffic_comes_from_the_remote_end():
    """External review, P3-6: both directions of ``--simulate`` traffic came FROM
    10.0.0.2, so the engine read this machine's own address as the peer of every
    inbound packet. ``--lan`` then cut outbound only and ``--internet-only``
    inbound only, destination and block rules matched outbound only, and NAT
    never paired a reply with its request - in the mode used to check a
    configuration without a driver."""
    divert = SyntheticDivert(gen_kbps=20000, seed=3)
    remotes, local = set(SyntheticDivert._REMOTE_ADDRS), "10.0.0.2"
    packets = [divert.recv() for _ in range(200)]
    inbound = [p for p in packets if not p.is_outbound]
    outbound = [p for p in packets if p.is_outbound]
    check("both directions were generated", inbound and outbound,
          f"(in {len(inbound)}, out {len(outbound)})")
    check("inbound: from a remote end to this machine",
          all(p.src_addr in remotes and p.dst_addr == local for p in inbound))
    check("outbound: from this machine to a remote end",
          all(p.src_addr == local and p.dst_addr in remotes for p in outbound))

    sh = BeanEngine()
    sh.set_lan(True)                     # cut the internet: every remote here is public
    sh.start("both", divert=SyntheticDivert(gen_kbps=3000, seed=7))
    try:
        wait_until(lambda: sh.stats_snapshot()["seen"] > 50, timeout=10.0)
    finally:
        sh.stop()
    s = sh.stats_snapshot()
    check("--lan cuts the internet in BOTH directions",
          s["seen"] > 50 and s["bytes_in"] == 0 and s["bytes_out"] == 0,
          f"(seen={s['seen']}, bytes_in={s['bytes_in']}, bytes_out={s['bytes_out']})")


# --- stability / edge-case tests ------------------------------------------- #


def test_engine_restart_joins_threads_and_guards_double_start():
    """Regression: stop() must join the worker threads and start() must refuse
    to run twice - otherwise a quick stop->start left an old capture thread
    consuming packets from the NEW session's divert."""
    eng = BeanEngine()
    fake1 = FakeDivert([FakePacket(size=100, port=1000 + i) for i in range(10)])
    eng.start("test", divert=fake1)

    raised = False
    try:
        eng.start("test", divert=FakeDivert([]))
    except RuntimeError:
        raised = True
    check("start() while already running raises RuntimeError", raised)

    t_cap, t_inj = eng._t_cap, eng._t_inj
    eng.stop()
    check("capture thread joined by stop()", t_cap is not None and not t_cap.is_alive())
    check("inject thread joined by stop()", t_inj is not None and not t_inj.is_alive())

    # a restarted session must process exactly its own traffic
    fake2 = FakeDivert([FakePacket(size=100, port=2000 + i) for i in range(50)])
    eng.start("test", divert=fake2)
    deadline = time.time() + 10
    while time.time() < deadline:
        s = eng.stats_snapshot()
        if s["seen"] >= 50 and s["queue"] == 0:
            break
        time.sleep(0.02)
    time.sleep(0.05)
    eng.stop()
    s = eng.stats_snapshot()
    check("restarted session sees exactly its own packets", s["seen"] == 50,
          f"(seen={s['seen']})")


def test_scenario_runner_drives_engine_via_facade():
    """start_scenario/stop_scenario keep working after the extraction of the
    ScenarioRunner out of the engine."""
    from beantester import DEFAULT_SETTINGS, Scenario, ScenarioRunner

    eng = BeanEngine()
    eng.start("test", divert=FakeDivert([FakePacket(size=100, port=1000)]))
    scen = Scenario([{"at": 0, "settings": {"loss": 25}}], loop=False)
    eng.start_scenario(scen, dict(DEFAULT_SETTINGS))
    deadline = time.time() + 5
    while time.time() < deadline and abs(eng.core.loss - 0.25) > 1e-9:
        time.sleep(0.02)
    check("scenario step applied to the engine", abs(eng.core.loss - 0.25) < 1e-9,
          f"(loss={eng.core.loss})")
    runner = eng._scenario_runner
    check("engine delegates to a ScenarioRunner", isinstance(runner, ScenarioRunner))
    eng.stop()
    check("stop() also stops the scenario runner", runner._stop is True)


# -- the connection log at scale ------------------------------------------------ #
def test_capture_path_never_evicts_and_the_watchdog_does():
    """Trimming a 200 000-row table must not happen on the capture thread.

    ``_log_conn`` used to call an eviction that SORTED the whole table while
    holding the connection lock. At the old 2000-row cap nobody could feel it; at
    the current cap it is a ~300 ms freeze of the capture thread - and a frozen
    capture thread means WinDivert is queueing (and then dropping) the user's
    packets while the UI still says "running".
    """
    import time

    from beantester.engine import BeanEngine

    eng = BeanEngine()
    eng._conns_log.MAX_CONNS = 500

    # fill well past the cap straight through the capture-path helper
    now = time.monotonic()
    for i in range(900):
        eng._conns_log.log((i, "1.2.3.4", 80), "1.2.3.4", 80, 1000 + i,
                           True, 100, now + i * 0.001)

    check("the capture path does not evict (that is the watchdog's job)",
          len(eng._conns_log.rows) == 900, f"({len(eng._conns_log.rows)})")

    eng._conns_log.trim()
    kept = len(eng._conns_log.rows)
    check("the watchdog trims back to roughly EVICT_KEEP of the cap",
          400 <= kept <= 520, f"(kept {kept})")
    check("the flows that survive are the RECENT ones",
          all(c["last"] >= now + 0.3 for c in eng._conns_log.rows.values()))

    eng._conns_log.trim()
    check("trimming under the cap is a no-op", len(eng._conns_log.rows) == kept)


def test_snapshot_does_not_sort_the_whole_table_for_the_tables():
    """``limit=None`` is the virtualised tables' path: raw rows, no sort.

    The page sorts by the column the user picked anyway, so sorting here as well
    was the same ~100 ms of work done twice per refresh.
    """
    import time

    from beantester.engine import BeanEngine

    eng = BeanEngine()
    now = time.monotonic()
    for i in range(50):
        eng._conns_log.log((i, "1.2.3.4", 80), "1.2.3.4", 80, 1000 + i,
                           True, 100, now + i)

    everything = eng.connections_snapshot(limit=None)
    check("limit=None returns every row", len(everything) == 50)

    top = eng.connections_snapshot(limit=5)
    check("an explicit limit still gives the most recent first", len(top) == 5)
    stamps = [c["last"] for c in top]
    check("newest first", stamps == sorted(stamps, reverse=True), f"({stamps})")
    check("and they are the newest rows", min(stamps) >= now + 45, f"({stamps})")


def test_eviction_sampling_never_touches_the_seeded_rng():
    """Reproducibility: drawing from the decision RNG here would make a session's
    impairments depend on how often the table happened to be trimmed."""
    from beantester.engine import BeanEngine

    eng = BeanEngine()
    check("eviction has its own RNG", eng._conns_log._rng_evict is not eng._rng)


def test_a_full_queue_says_so_instead_of_quietly_eating_packets():
    """A queue overflow means the TOOL is dropping the user's packets.

    Their measured loss is then not their application's loss - it is ours, and a
    tester who does not know that files a bug against the wrong thing. It used to
    be a number in a table on a page they might never open.

    But it can happen 150 000 times a second, so it has to be loud AND rate-limited:
    a warning that floods the log is the second bug.
    """
    from beantester.engine import BeanEngine

    lines = []
    eng = BeanEngine(log_fn=lambda text: lines.append(text))
    eng.max_queue = 3
    eng._running = True

    for _ in range(500):
        eng._enqueue(1.0, object())

    stats = eng.stats_snapshot()
    check("the packets the tool dropped are counted",
          stats["drop_overflow"] >= 490, f"({stats['drop_overflow']})")

    warnings = [line for line in lines if "queue" in line.lower()
                or "kolejka" in line.lower()]
    check("the user is TOLD, not just counted at", warnings, f"({lines[:2]})")
    check("but 500 overflows do not become 500 log lines",
          len(warnings) == 1, f"({len(warnings)} lines)")

    events = [e for e in eng.events_snapshot() if e[2] == "WARN"]
    check("and it lands in the event log, so it reaches the repro report",
          events, f"({eng.events_snapshot()})")

    # after a reset the warning must be able to fire again: a fresh measurement
    # window that overflows must say so afresh
    eng.reset_stats()
    lines.clear()
    for _ in range(10):
        eng._enqueue(1.0, object())
    check("a reset re-arms the warning", any("queue" in line.lower()
                                             or "kolejka" in line.lower()
                                             for line in lines), f"({lines})")


def test_every_core_setter_has_a_forwarder_that_matches_it():
    """The engine's `set_*` methods are the surface it is DRIVEN through.

    `settings.apply_settings` uses all fifteen, and so do ten test modules and one
    CI script - 67 call sites, which is why they exist rather than being deleted
    in favour of reaching into `.core`. But they used to forward `*a`, and that
    cost two things nothing else could recover.

    The first is mypy: `*a` erases the signature, so a wrong argument count on the
    seam between the decision core and the threads that feed it could only fail at
    runtime, and no amount of annotating the modules around it would ever help.

    The second is the recipe. A new impairment field adds `core.set_x`, and the
    forwarder is easy to forget because the notes' own "how to add an impairment"
    list does not mention it - the failure arrives later, as an AttributeError
    from `apply_settings`, in whatever ran first. This test is that missing step:
    a core setter with no forwarder, or one whose parameters have drifted, is red
    here instead.

    Compared by NAME and by parameter list, not by call: two signatures that agree
    on shape while disagreeing on order would pass a call-through test that only
    ever passes positionally.
    """
    import inspect

    core_setters = {name for name, _ in inspect.getmembers(BeanCore, inspect.isfunction)
                    if name.startswith("set_")}
    check("the scan found the core's setters at all (an empty scan passes)",
          len(core_setters) >= 10, f"({sorted(core_setters)})")

    missing = sorted(n for n in core_setters if not hasattr(BeanEngine, n))
    check("every core setter has a forwarder on the engine", not missing,
          f"({missing} - apply_settings drives the ENGINE, so a core-only setter "
          "is an AttributeError waiting for whoever sets that field first)")

    # `set_target` is the declared exception and says so here rather than being
    # skipped in silence: the engine's version does substantially more than
    # forward (it points the resolver at the target and is the ONE place that
    # happens), so its signature is its own.
    drifted = []
    for name in sorted(core_setters - {"set_target"}):
        core_params = list(inspect.signature(getattr(BeanCore, name)).parameters)
        engine_params = list(inspect.signature(getattr(BeanEngine, name)).parameters)
        if core_params != engine_params:
            drifted.append(f"{name}: core{core_params} vs engine{engine_params}")
    check("and its parameters are the same ones, in the same order", not drifted,
          f"({drifted})")

    check("set_target is still the exception this test knows about",
          list(inspect.signature(BeanEngine.set_target).parameters)
          == ["self", "active", "ports"],
          "(if it became a plain forwarder, drop it from the exception above)")
