"""What a full delay queue refuses, and what one connection row is.

Three promises to the person running a session (old review R04, R08, R09, R10):

- a target impaired hard enough to fill the queue costs the OTHER programs nothing;
- the queue is bounded in memory, not only in packets;
- TCP and UDP on the same ports and address are two rows, and trimming a full log neither
  drops a connection that is still talking nor holds the capture thread.
"""
import threading
import time

import pytest

from beantester import BeanEngine
from beantester.connlog import ConnectionLog
from fakes import FakeDivert, FakePacket, FakeTCP, check, wait_until

FAR = 1e9           # a release time nothing here reaches


def _engine(max_queue=10, max_bytes=None):
    eng = BeanEngine()
    eng.max_queue = max_queue
    if max_bytes is not None:
        eng.MAX_QUEUE_BYTES = max_bytes
    return eng


# --- the queue --------------------------------------------------------------- #

def test_a_full_queue_still_takes_what_the_session_does_not_touch():
    eng = _engine(max_queue=10)
    taken = [eng._enqueue(FAR, FakePacket(), scoped=True, size=100) for _ in range(30)]
    check("the target fills its share and is refused past it",
          taken == [True] * 10 + [False] * 20, f"({taken})")

    beside = [eng._enqueue(0.0, FakePacket(), scoped=False, size=100) for _ in range(30)]
    check("the others have as much room again, and a limit of their own",
          beside == [True] * 10 + [False] * 20, f"({beside})")
    check("every refusal is counted", eng.stats_snapshot()["drop_overflow"] == 40,
          f"({eng.stats_snapshot()['drop_overflow']})")


def test_the_queue_is_bounded_in_bytes():
    eng = _engine(max_queue=1000, max_bytes=10_000)
    taken = [eng._enqueue(FAR, FakePacket(), scoped=True, size=4000) for _ in range(6)]
    check("refused once the limit is reached, not before", taken == [True] * 3 + [False] * 3,
          f"({taken})")
    check("the others may still queue", eng._enqueue(0.0, FakePacket(), size=4000))

    one = _engine(max_queue=1000, max_bytes=10_000)
    check("one packet larger than the limit goes through an empty queue",
          one._enqueue(FAR, FakePacket(), scoped=True, size=60_000))


def _session(eng, packets):
    divert = FakeDivert(packets)
    eng.start("test", divert=divert)
    wait_until(lambda: eng.stats_snapshot()["seen"] >= len(packets), timeout=10)
    return divert


def test_a_bystander_gets_through_a_session_whose_target_filled_the_queue():
    """The whole path: the target's packets wait 60 s, the queue is full of them."""
    eng = _engine(max_queue=20)
    eng.set_params(0, 0, 0, 60000, 0, 0, 0)
    eng.set_dest(True, "8.8.8.8", "")
    target = [FakePacket(port=7000 + i) for i in range(60)]
    beside = [FakePacket(port=8000 + i, dst_addr="1.1.1.1") for i in range(5)]
    divert = _session(eng, target + beside)
    try:
        arrived = wait_until(lambda: len(divert.sent) >= 5, timeout=5)
        sent = [packet for _, packet in divert.sent]
        check("the target really filled the queue",
              eng.stats_snapshot()["drop_overflow"] == 40, f"({eng.stats_snapshot()})")
        check("all five of the others were delivered", arrived and sent == beside,
              f"({len(sent)} sent)")
    finally:
        eng.stop()


def test_the_queue_forgets_the_bytes_it_let_go():
    """Counted wrong it only ever grows, and a healthy session ends up refusing everything."""
    eng = _engine(max_queue=1000)
    packets = [FakePacket(size=500, port=7000 + i) for i in range(50)]
    divert = _session(eng, packets)
    try:
        check("all delivered", wait_until(lambda: len(divert.sent) == 50, timeout=5))
        check("nothing is held any more", eng._queued_bytes == 0, f"({eng._queued_bytes})")
    finally:
        eng.stop()

    eng.set_params(0, 0, 0, 60000, 0, 0, 0)
    _session(eng, [FakePacket(size=500, port=7000 + i) for i in range(50)])
    # A packet is counted as seen before it is queued.
    wait_until(lambda: eng._queued_bytes == 25_000, timeout=5)
    held = eng._queued_bytes
    eng.stop()
    check("the case is real: STOP found packets waiting", held == 25_000, f"({held})")
    check("and forgot their bytes with them", eng._queued_bytes == 0, f"({eng._queued_bytes})")


# --- one row per protocol ----------------------------------------------------- #

def _tcp(**about):
    packet = FakePacket(**about)
    packet.tcp = FakeTCP()
    return packet


def _udp(**about):
    packet = FakePacket(**about)
    packet.udp = object()
    return packet


def test_tcp_and_udp_on_the_same_ports_are_two_connections():
    eng = BeanEngine()
    same = dict(port=50000, dst_port=443, dst_addr="9.9.9.9")
    _session(eng, [_tcp(size=1000, **same), _udp(size=100, **same), _udp(size=100, **same)])
    try:
        # A packet is counted as seen before it is logged.
        wait_until(lambda: sum(row["packets"] for row in eng.connections_snapshot()) == 3, timeout=5)
        rows = {row["proto"]: row for row in eng.connections_snapshot()}
        check("a row each", sorted(rows) == ["TCP", "UDP"], f"({sorted(rows)})")
        check("with their own counts",
              (rows["TCP"]["packets"], rows["TCP"]["bytes"]) == (1, 1000)
              and (rows["UDP"]["packets"], rows["UDP"]["bytes"]) == (2, 200), f"({rows})")
        check("and the tools ask for the one they mean",
              eng.flow_packets((50000, "9.9.9.9", 443, "UDP"))[0] == 2
              and eng.flow_packets((50000, "9.9.9.9", 443)) is None)
    finally:
        eng.stop()


# --- trimming ----------------------------------------------------------------- #

def _full_log(rows=3000, cap=2000):
    log = ConnectionLog(lambda port: "", lambda port: None)
    log.MAX_CONNS = cap
    for n in range(rows):
        log.log((n, "1.1.1.1", 443, "TCP"), "1.1.1.1", 443, n, True, 80, float(n), "TCP")
    return log


def test_a_connection_that_speaks_while_the_log_is_trimmed_keeps_its_row(monkeypatch):
    """The rows to go are found without the lock, so each is asked again under it."""
    log = _full_log()
    oldest = (0, "1.1.1.1", 443, "TCP")
    real = log._drop_idle

    def talks_first(keys, cutoff):
        if oldest in keys:
            log.rows[oldest]["last"] = 1e6
        return real(keys, cutoff)

    monkeypatch.setattr(log, "_drop_idle", talks_first)
    log.trim()
    check("the log was trimmed", len(log.rows) < 2000, f"({len(log.rows)})")
    check("the row that spoke is still there", oldest in log.rows)
    check("its silent neighbour is not", (1, "1.1.1.1", 443, "TCP") not in log.rows)


def test_trimming_lets_the_capture_thread_in_between_portions(monkeypatch):
    log = _full_log()
    log.EVICT_CHUNK = 100
    portions, between = [], []
    real = log._drop_idle
    monkeypatch.setattr(log, "_drop_idle",
                        lambda keys, cutoff: (portions.append(len(keys)), real(keys, cutoff))[1])
    slept = time.sleep

    def pause(seconds):
        # What the capture thread does: takes the lock from another thread, now.
        got = []
        other = threading.Thread(target=lambda: got.append(log._lock.acquire(timeout=1)))
        other.start()
        other.join()
        if got == [True]:
            log._lock.release()
        between.append(got == [True] and seconds > 0)
        slept(0)

    monkeypatch.setattr("beantester.connlog.time.sleep", pause)
    log.trim()
    check("in portions no larger than asked for",
          len(portions) >= 10 and max(portions) <= 100, f"({portions})")
    check("the lock is free after every one of them",
          len(between) == len(portions) and all(between), f"({between})")


@pytest.mark.parametrize("rows", [2000, 2001, 5000])
def test_trimming_lands_near_the_floor_whatever_the_excess(rows):
    log = _full_log(rows=rows)
    log.trim()
    floor = int(2000 * log.EVICT_KEEP)
    check("at or under the cap, never under the floor", floor <= len(log.rows) <= 2000,
          f"({len(log.rows)}, floor {floor})")
