"""NAT filtering: what comes in passes only from where this computer sent.

The core half (``BeanCore._nat_cut`` and step 0 of ``decide``) and the settings half
(``apply_settings`` switching it off for a filter that hides what goes out). The
counter's way out - samples, CSV, the Statistics tile - is held by the tests that
walk ``damage.DROP_BY_REASON``.
"""
import random

from beantester import BeanCore, BeanEngine, filters, i18n
from beantester.flow_table import FlowTable
from beantester.matchers import KIND_INT, PORT_BOUNDS, parse_matcher
from beantester.settings import DEFAULT_SETTINGS, apply_settings
from beantester.summary import settings_summary
from fakes import check
from test_ice import HOME, udp4

PEER = "203.0.113.7"                # the computer on the other side
OTHER = "198.51.100.9"              # one this computer never sent to
LOCAL = 50000
RNG = random.Random(1)


def filtering(any_port=False, timeout=0.0):
    core = BeanCore()
    core.set_nat_filter(True, any_port)
    if timeout:
        core.set_nat(timeout)
    return core


def send(core, t=0.0, local=LOCAL, remote=PEER, port=3478, tcp=False, syn=False, raw=None):
    return core.decide(100, True, local, t, RNG, remote_ip=remote, remote_port=port,
                       is_tcp=tcp, is_syn=syn, raw=raw)


def arrive(core, t=1.0, local=LOCAL, remote=PEER, port=3478, tcp=False, syn=False,
           raw=None):
    return core.decide(100, False, local, t, RNG, remote_ip=remote, remote_port=port,
                       is_tcp=tcp, is_syn=syn, raw=raw)


def verdict(decision):
    """``None`` for a packet that passed, else why it was dropped - never ``None`` for a
    dropped one, or a drop without a reason would read as an answer let in."""
    return (decision.reason or "dropped, no reason") if decision.drop else None


# After one UDP packet out, LOCAL -> PEER:3478: what may come back, per variant.
# (what arrives, its local port, its address, its port, same port only, any port)
UDP_CASES = (
    ("the answer", LOCAL, PEER, 3478, None, None),
    ("another port of that address", LOCAL, PEER, 3479, "nat_filter", None),
    ("an address it never sent to", LOCAL, OTHER, 3478, "nat_filter", "nat_filter"),
    ("the same peer, to another local port", LOCAL + 1, PEER, 3478, "nat_filter",
     "nat_filter"),
)


def test_udp_comes_in_only_from_where_this_computer_sent():
    for any_port in (False, True):
        core = filtering(any_port)
        check(f"any_port={any_port}: before anything was sent, nothing comes in",
              verdict(arrive(core, t=0.5)) == "nat_filter")
        check(f"any_port={any_port}: the packet going out passes", verdict(send(core)) is None)
        for name, local, remote, port, same_port, either in UDP_CASES:
            want = either if any_port else same_port
            got = verdict(arrive(core, local=local, remote=remote, port=port))
            check(f"any_port={any_port}: {name} -> {want}", got == want, f"(got {got})")


def test_a_tcp_connection_comes_in_only_where_this_computer_dialled():
    core = filtering()
    check("TCP: a connection coming in unasked is dropped",
          verdict(arrive(core, port=443, tcp=True, syn=True)) == "nat_filter")
    # Everything but a SYN passes: answers to our own SYN (a SYN-ACK is not
    # is_syn), and connections that were open before the switch.
    check("TCP: a packet of an open connection passes",
          verdict(arrive(core, port=443, tcp=True)) is None)
    check("TCP: a UDP packet out does not open the door to a TCP connection",
          verdict(send(core, port=443)) is None
          and verdict(arrive(core, port=443, tcp=True, syn=True)) == "nat_filter")
    check("TCP: a packet out of an open connection does not open it either",
          verdict(send(core, port=443, tcp=True)) is None
          and verdict(arrive(core, port=443, tcp=True, syn=True)) == "nat_filter")
    send(core, port=443, tcp=True, syn=True)
    check("TCP: once this computer dialled there, its SYN gets in (simultaneous open)",
          verdict(arrive(core, port=443, tcp=True, syn=True)) is None)
    check("TCP: ...and only from the port it dialled",
          verdict(arrive(core, port=444, tcp=True, syn=True)) == "nat_filter")


def test_loopback_dhcp_and_an_unreadable_address_are_never_filtered():
    core = filtering()
    for name, local, remote, port in (
            ("IPv4 loopback", LOCAL, "127.0.0.1", 3478),
            ("IPv6 loopback", LOCAL, "::1", 3478),
            ("a DHCP offer", 68, "192.168.1.1", 67),
            ("a DHCPv6 answer", 546, "fe80::1", 547),
            ("an address the classifier cannot read", LOCAL, "not-an-address", 3478)):
        check(f"spared: {name}",
              verdict(arrive(core, local=local, remote=remote, port=port)) is None)
    check("...while the same kind of packet from the internet is dropped",
          verdict(arrive(core, remote=PEER)) == "nat_filter")


def test_it_learns_from_packets_outside_the_scope():
    """With a payload scope only large packets are aimed at, so the small query going
    out is out of scope and its large answer is in it. Learnt only in scope, the
    answer would be dropped as unasked for, although the computer asked."""
    def scoped():
        core = filtering()
        core.set_payload(udp=">100")
        return core
    answer = udp4(PEER, HOME, bytes(500), 3478, LOCAL)
    control = scoped()
    check("control: the large answer alone is in scope and dropped",
          verdict(arrive(control, raw=answer)) == "nat_filter")
    core = scoped()
    query = send(core, raw=udp4(HOME, PEER, bytes(10), LOCAL, 3478))
    check("the small query is out of scope", not query.scoped)
    check("its large answer passes", verdict(arrive(core, raw=answer)) is None)


def test_an_apply_keeps_what_was_learnt_and_a_change_forgets_it():
    """Every "Apply changes" and every scenario step calls the setter with the values
    it has. Forgetting then would drop the answer to everything sent so far."""
    core = filtering()
    send(core)
    core.set_nat_filter(True, False)
    check("the same values again: the answer still passes", verdict(arrive(core)) is None)
    core.set_nat_filter(True, True)
    check("another variant: what was learnt is gone",
          verdict(arrive(core)) == "nat_filter")
    send(core)
    core.set_nat_filter(False)
    check("off: nothing is filtered", verdict(arrive(core, remote=OTHER)) is None)
    core.set_nat_filter(True, True)
    check("on again: a record from before it went off is not trusted",
          verdict(arrive(core)) == "nat_filter")
    send(core)
    core.reset_buckets(0.0)
    check("a new session starts with nothing learnt", verdict(arrive(core)) == "nat_filter")


def test_off_it_learns_nothing_and_drops_nothing():
    core = BeanCore()
    for t in range(50):
        send(core, t=float(t), port=1000 + t)
    check("off: nothing is written for the packets going out", len(core._holes) == 0,
          f"({len(core._holes)} records)")
    check("off: a packet coming in unasked passes", verdict(arrive(core, remote=OTHER)) is None)


def test_what_the_table_retires_is_handed_to_the_watchdog():
    """The table rotates on its size ceiling alone, and a retired generation is
    freed by the watchdog only if ``drain_retired`` hands it over - left out, every
    rotation under a port scan would be a leak the size of the table."""
    core = filtering()
    core._holes = FlowTable(limit=4)       # a generation every two destinations
    for port in range(1000, 1008):
        send(core, port=port)
    retired = core.drain_retired()
    check("generations the hole table retired reach the watchdog",
          any(any(len(key) == 4 and key[2] in range(1000, 1008) for key in gen)
              for gen in retired), f"({len(retired)} generations)")
    check("...and the newest holes are still there", verdict(arrive(core, port=1007)) is None)


def test_filtering_and_the_mapping_timeout_hold_together():
    core = filtering(timeout=5.0)
    send(core, t=0.0)
    check("both: the answer within the timeout passes", verdict(arrive(core, t=1.0)) is None)
    check("both: an unasked packet is filtered, not expired",
          verdict(arrive(core, t=2.0, remote=OTHER)) == "nat_filter")
    check("both: the answer after the timeout is expired",
          verdict(arrive(core, t=10.0)) == "nat")
    send(core, t=11.0)
    check("both: sending again opens it again", verdict(arrive(core, t=12.0)) is None)


def test_a_filter_that_hides_what_goes_out_switches_it_off():
    """With "Inbound only" the core would see no sending at all and drop every UDP
    answer, while the form says the setting changes nothing. So apply_settings keeps
    it off there, and on wherever the computer's own packets are seen."""
    for filt, want in (("in", False), ("both", True), ("out", True), ("udp", True),
                       ("no-loopback", True)):
        engine = BeanEngine()
        apply_settings(engine, dict(DEFAULT_SETTINGS, filter=filt, nat_filter=True,
                                    nat_filter_any_port=True), log=lambda *_: None)
        core = engine.core
        check(f"filter {filt}: NAT filtering is {'on' if want else 'off'}",
              core.nat_filter is want, f"(got {core.nat_filter})")
        if want:
            check(f"filter {filt}: the any-port variant arrives",
                  core.nat_filter_port is False)
        said = settings_summary(dict(DEFAULT_SETTINGS, filter=filt, nat_filter=True), "en")
        check(f"filter {filt}: the summary says so only when it is on",
              ("NAT filtering" in said) is want, f"({said})")


def test_a_capture_is_not_narrowed_to_a_port_that_any_port_has_to_look_past():
    """Sent to port 3479, answered from 3478: with the driver handing over 3478 alone the
    sending is never seen, and the answer the switch promises to let in is dropped."""
    port = parse_matcher("3478", KIND_INT, bounds=PORT_BOUNDS)
    for on, any_port, want in ((False, False, port), (True, False, port),
                               (False, True, port), (True, True, None)):
        check(f"NAT filtering {on}, any port {any_port}",
              filters.narrowing_port(port, on, any_port) is want)
    check("a pattern the driver cannot take narrows nothing",
          filters.can_narrow(port) and not filters.can_narrow(None) and not
          filters.can_narrow(parse_matcher("re:^34", KIND_INT, bounds=PORT_BOUNDS)))
    asked = []
    engine = BeanEngine()
    check("nothing is narrowed before a start", not engine.capture_narrowed_to_port())
    apply_settings(engine, dict(DEFAULT_SETTINGS, dst_ip=PEER, dst_port="3478",
                                nat_filter=True, nat_filter_any_port=True),
                   log=lambda *_: None)

    class Asked(Exception):
        pass

    def narrowed(base, ip, port):
        asked.append((ip, port))
        raise Asked
    before, filters.narrowed_filter = filters.narrowed_filter, narrowed
    try:
        engine.start("true", narrow=True)
    except Asked:
        pass
    finally:
        filters.narrowed_filter = before
    check("START narrows to the address and leaves the port out",
          len(asked) == 1 and asked[0][0] is not None and asked[0][1] is None, f"({asked})")


def test_any_port_switched_on_too_late_is_said_once():
    """The driver's filter is set when the capture opens: a session narrowed to a port
    cannot learn from the other ports, so the log says what the switch cannot do yet."""
    any_port = dict(DEFAULT_SETTINGS, dst_port="3478", nat_filter=True,
                    nat_filter_any_port=True)
    for running, by_port, want in ((True, True, 1), (True, False, 0), (False, True, 0)):
        said = []
        engine = BeanEngine()
        apply_settings(engine, dict(any_port, nat_filter_any_port=False), log=said.append)
        engine.is_running = lambda running=running: running
        engine._narrowed = filters.BY_PORT if by_port else filters.BY_ADDRESS
        for _ in range(2):              # the second one changes nothing: no second line
            apply_settings(engine, any_port, log=said.append)
        told = [line for line in said if i18n.T("fields.nat_filter_any_port") in line]
        check(f"running {running}, narrowed to a port {by_port}", len(told) == want,
              f"({said})")
