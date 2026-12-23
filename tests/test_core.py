"""Decision-core tests: the full BeanCore.decide() pipeline and its edge cases.

Ported 1:1 from the original monolithic suite; every ``check(...)`` from the
270-assertion baseline is preserved as a pytest assertion.
"""
import random
import struct
import time

import pytest

from beantester import BeanCore, Decision
from beantester.flow_table import MAX_FLOWS
from fakes import FakePacket, check



def test_loss():
    core = BeanCore(); core.set_params(20, 0, 0, 0, 0, 0, 0)
    rng = random.Random(1)
    n = 20000
    drops = sum(core.decide(100, False, None, 0.0, rng).drop for _ in range(n))
    frac = drops / n
    check("loss ~20%", 0.18 < frac < 0.22, f"(zmierzono {frac:.3f})")


def test_latency_exact():
    core = BeanCore(); core.set_params(0, 0, 0, 100, 0, 0, 0)  # 100 ms, no jitter
    rng = random.Random(1)
    d = core.decide(100, False, None, 5.0, rng)
    rel = d.releases[0] - 5.0
    check("latency = 100 ms", abs(rel - 0.1) < 1e-9, f"(rel={rel:.4f}s)")


def test_jitter_bounds():
    core = BeanCore(); core.set_params(0, 0, 0, 100, 50, 0, 0)
    rng = random.Random(3)
    ok = True
    for _ in range(5000):
        rel = core.decide(100, False, None, 0.0, rng).releases[0]
        if not (0.05 - 1e-9 <= rel <= 0.15 + 1e-9):
            ok = False; break
    check("jitter within 50-150 ms", ok)


def test_throttle_rate():
    # 100 KB/s => 102400 B/s; 1500 B packets
    kbps = 100
    core = BeanCore(); core.set_params(0, 0, 0, 0, 0, kbps, 0)  # download only
    core.reset_buckets(0.0)
    rng = random.Random(1)
    size, n = 1500, 400
    now = 0.0
    last = 0.0
    for _ in range(n):
        rel = core.decide(size, False, None, now, rng).releases[0]
        last = rel
        now = rel  # next packet available as the previous one leaves
    measured = (n * size) / last  # B/s
    target = kbps * 1024
    err = abs(measured - target) / target
    check("throttling ~100 KB/s", err < 0.05, f"(measured {measured/1024:.1f} KB/s)")


def test_throttle_direction_independent():
    core = BeanCore(); core.set_params(0, 0, 0, 0, 0, 50, 0)  # limit download only
    core.reset_buckets(0.0)
    rng = random.Random(1)
    up = core.decide(1500, True, None, 0.0, rng).releases[0]   # upload unlimited
    check("upload unlimited when only download is limited", abs(up - 0.0) < 1e-9, f"(rel={up})")


def test_corrupt_flag_and_mutation():
    core = BeanCore(); core.set_params(0, 100, 0, 0, 0, 0, 0)  # 100% corruption
    rng = random.Random(1)
    d = core.decide(100, False, None, 0.0, rng)
    check("corruption flag set at 100%", d.corrupt is True)
    pkt = FakePacket(payload=b"AAAAAAAA")
    before = pkt.payload
    changed = BeanCore.corrupt_packet(pkt)
    check("payload actually mutated", changed and pkt.payload != before,
          f"(before={before}, after={pkt.payload})")


def test_duplication():
    core = BeanCore(); core.set_params(0, 0, 100, 0, 0, 0, 0)  # 100% duplication
    rng = random.Random(1)
    d = core.decide(100, False, None, 0.0, rng)
    check("duplication yields 2 copies", len(d.releases) == 2, f"(copies={len(d.releases)})")


def test_targeting_gate():
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)   # 100% loss...
    core.set_target(True, {80})              # ...but only for port 80
    rng = random.Random(1)
    # off-target packet -> passed despite 100% loss
    d_other = core.decide(100, True, 1234, 0.0, rng)
    check("off-target packet passed", d_other.drop is False and d_other.releases == [0.0])
    # target packet -> dropped
    d_target = core.decide(100, True, 80, 0.0, rng)
    check("target packet subject to loss", d_target.drop is True)


def test_flapping():
    core = BeanCore()
    core.set_flap(True, 10.0, 30)   # period 10 s, first 30% down (0-3 s)
    rng = random.Random(1)
    down = core.decide(100, False, None, 1.0, rng).drop   # t=1s inside the down window
    up = core.decide(100, False, None, 6.0, rng).drop     # t=6s link works
    check("flapping: dropped inside the outage window", down is True)
    check("flapping: works outside the outage window", up is False)


# --- threaded integration test with a fake diverter ------------------------ #


def test_dest_ip_targeting():
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)      # 100% loss...
    core.set_dest(True, ip="1.2.3.4")           # ...but only to IP 1.2.3.4
    rng = random.Random(1)
    other = core.decide(100, True, 5000, 0.0, rng, remote_ip="9.9.9.9", remote_port=80)
    hit = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.2.3.4", remote_port=80)
    check("dest IP: other host passed", other.drop is False and other.releases == [0.0])
    check("dest IP: target host impaired", hit.drop is True)


def test_dest_port_targeting():
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)
    core.set_dest(True, port=443)
    rng = random.Random(1)
    p80 = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.1.1.1", remote_port=80)
    p443 = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.1.1.1", remote_port=443)
    check("dest port: port 80 passed", p80.drop is False)
    check("dest port: port 443 impaired", p443.drop is True)


def _family_verdicts(core):
    """(IPv4 verdict, IPv6 verdict) for the same 100%-loss settings."""
    rng = random.Random(1)
    v4 = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.2.3.4", remote_port=80)
    v6 = core.decide(100, True, 5000, 0.0, rng, remote_ip="2001:db8::1", remote_port=80)
    return v4, v6


def test_address_family_targeting():
    """One family in scope leaves the other ALONE - not blocked, not slowed.

    That distinction is the whole point of the switch and the thing its label has
    to survive being misread about: an out-of-family packet takes the same exit as
    a packet outside the destination target, which is "pass it through untouched".
    """
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)      # 100% loss for anything in scope
    v4, v6 = _family_verdicts(core)
    check("default: both families are impaired", v4.drop is True and v6.drop is True)

    core.set_ip_family(ipv4_only=True)
    v4, v6 = _family_verdicts(core)
    check("IPv4 only: IPv4 impaired", v4.drop is True)
    check("IPv4 only: IPv6 passes untouched and out of scope",
          v6.drop is False and v6.scoped is False and v6.releases == [0.0])

    core.set_ip_family(ipv6_only=True)
    v4, v6 = _family_verdicts(core)
    check("IPv6 only: IPv6 impaired", v6.drop is True)
    check("IPv6 only: IPv4 passes untouched", v4.drop is False and v4.scoped is False)

    core.set_ip_family()                        # back to the default
    v4, v6 = _family_verdicts(core)
    check("cleared: both families impaired again",
          v4.drop is True and v6.drop is True)


def test_both_families_only_means_nothing_qualifies():
    """Two mutually exclusive "only" switches leave an empty set, and the engine
    says so by impairing nothing - the same shape as LAN mode plus Internet only.
    The warning that this is probably a mistake is `apply_settings`' job, not
    this one: refusing it here would break a run somebody meant."""
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)
    core.set_ip_family(ipv4_only=True, ipv6_only=True)
    v4, v6 = _family_verdicts(core)
    check("both 'only' switches: nothing is impaired",
          v4.drop is False and v6.drop is False)
    check("and nothing is in scope either",
          v4.scoped is False and v6.scoped is False)


def test_an_address_the_family_gate_cannot_read_is_left_alone():
    """A packet with no remote address (ICMP, an unparsed frame) has no family.

    It goes out of scope while a family is chosen, which is the direction
    `utils.is_lan_ip` already takes with an address it cannot classify: what
    cannot be identified must not be damaged. With no family chosen it is left to
    the destination matchers, exactly as before the gate existed.
    """
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)
    rng = random.Random(1)
    check("no family chosen: an address-less packet is still impaired",
          core.decide(100, True, 5000, 0.0, rng,
                      remote_ip=None, remote_port=None).drop is True)
    core.set_ip_family(ipv4_only=True)
    check("family chosen: an address-less packet is left alone",
          core.decide(100, True, 5000, 0.0, rng,
                      remote_ip=None, remote_port=None).drop is False)


def test_an_ipv4_mapped_address_counts_as_the_family_it_is_on_the_wire():
    """`::ffff:1.2.3.4` is an IPv6 packet carrying an IPv4 address, and the gate
    reads the packet rather than the intent behind the notation."""
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)
    rng = random.Random(1)
    core.set_ip_family(ipv6_only=True)
    check("IPv6 only: a mapped address is IPv6",
          core.decide(100, True, 5000, 0.0, rng,
                      remote_ip="::ffff:1.2.3.4", remote_port=80).drop is True)
    core.set_ip_family(ipv4_only=True)
    check("IPv4 only: a mapped address is not IPv4",
          core.decide(100, True, 5000, 0.0, rng,
                      remote_ip="::ffff:1.2.3.4", remote_port=80).drop is False)


def test_the_family_gate_and_the_destination_target_both_have_to_pass():
    """Two halves of one question, and the fold that put them in one branch may
    not have turned an AND into an OR."""
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)
    core.set_dest(True, ip="1.2.3.4")
    core.set_ip_family(ipv4_only=True)
    rng = random.Random(1)
    check("right family, right address: impaired",
          core.decide(100, True, 5000, 0.0, rng,
                      remote_ip="1.2.3.4", remote_port=80).drop is True)
    check("right family, wrong address: passed",
          core.decide(100, True, 5000, 0.0, rng,
                      remote_ip="9.9.9.9", remote_port=80).drop is False)
    core.set_ip_family(ipv6_only=True)
    check("wrong family, address the target would accept: passed",
          core.decide(100, True, 5000, 0.0, rng,
                      remote_ip="1.2.3.4", remote_port=80).drop is False)


def test_syn_drop():
    core = BeanCore()
    core.set_advanced(100, 0)                   # 100% dropped SYN
    rng = random.Random(1)
    syn = core.decide(60, True, 5000, 0.0, rng, is_syn=True)
    data = core.decide(1400, True, 5000, 0.0, rng, is_syn=False)
    check("SYN drop: SYN dropped (reason=syn)", syn.drop is True and syn.reason == "syn")
    check("SYN drop: regular packet passes", data.drop is False)


def test_mtu_blackhole():
    core = BeanCore()
    core.set_advanced(0, 1000)                  # drop packets > 1000 B
    rng = random.Random(1)
    big = core.decide(1500, False, None, 0.0, rng)
    small = core.decide(500, False, None, 0.0, rng)
    check("MTU: big packet dropped (reason=mtu)", big.drop is True and big.reason == "mtu")
    check("MTU: small packet passes", small.drop is False)


def test_latency_spike():
    core = BeanCore()
    core.set_params(0, 0, 0, 100, 0, 0, 0)   # base 100 ms
    core.set_spike(100, 500)                 # 100% chance of +500 ms
    rng = random.Random(1)
    rel = core.decide(100, False, None, 0.0, rng).releases[0]
    check("latency spike: 100+500 ms", abs(rel - 0.6) < 1e-9, f"(rel={rel:.3f}s)")


def test_nat_expiry():
    core = BeanCore()
    core.set_nat(1.0)                        # mapping expires after 1 s
    rng = random.Random(1)
    # outbound creates the mapping
    core.decide(100, True, 5000, 0.0, rng, remote_ip="1.2.3.4", remote_port=443, is_tcp=True)
    # inbound after 0.5 s - OK
    d_ok = core.decide(100, False, 5000, 0.5, rng, remote_ip="1.2.3.4", remote_port=443, is_tcp=True)
    # inbound after 3 s idle - mapping expired -> drop
    d_exp = core.decide(100, False, 5000, 3.5, rng, remote_ip="1.2.3.4", remote_port=443, is_tcp=True)
    check("NAT: fresh traffic passes", d_ok.drop is False)
    check("NAT: inbound after idle dropped", d_exp.drop is True and d_exp.reason == "nat")


def test_rst_injection_decision():
    core = BeanCore()
    core.set_rst(100, 3.0)                   # every TCP resets its own flow
    rng = random.Random(1)
    first = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.2.3.4", remote_port=80, is_tcp=True)
    second = core.decide(100, True, 5000, 0.1, rng, remote_ip="1.2.3.4", remote_port=80, is_tcp=True)
    check("RST: first packet emits RST", first.drop and first.reason == "rst" and first.emit_rst)
    check("RST: subsequent flow packets keep dying (cooldown)",
          second.drop and second.reason == "rst" and not second.emit_rst)


def test_reset_now():
    core = BeanCore()
    core.reset_now(2.0, now=0.0)             # reset everything for 2 s
    rng = random.Random(1)
    d = core.decide(100, True, 6000, 0.5, rng, remote_ip="9.9.9.9", remote_port=443, is_tcp=True)
    check("Reset now: manual reset emits RST", d.drop and d.reason == "rst" and d.emit_rst)


def test_build_rst_fields():
    class T:  # minimal TCP header
        seq_num = 111; ack_num = 222
    class P:
        is_outbound = True; tcp = T()
        src_addr = "10.0.0.2"; dst_addr = "8.8.8.8"
        src_port = 5000; dst_port = 443
    f = BeanCore.build_rst_fields(P())
    ok = (f["direction_inbound"] and f["src_ip"] == "8.8.8.8" and f["dst_ip"] == "10.0.0.2"
          and f["src_port"] == 443 and f["dst_port"] == 5000 and f["seq_num"] == 222)
    check("RST fields: correctly aimed at the local end", ok, f"({f})")


def test_rate_schedule():
    core = BeanCore()
    core.set_schedule([(1.0, 100, 0), (1.0, 400, 0)])   # 1s@100, 1s@400, loop
    core.reset_buckets(0.0)
    r0 = core._current_rates(0.5)     # in the first window
    r1 = core._current_rates(1.5)     # in the second window
    r2 = core._current_rates(2.5)     # first again (loop)
    check("schedule: window 1 = 100 KB/s", r0[0] == 100 * 1024, f"(={r0[0]})")
    check("schedule: window 2 = 400 KB/s", r1[0] == 400 * 1024, f"(={r1[0]})")
    check("schedule: loop returns to 100", r2[0] == 100 * 1024, f"(={r2[0]})")


def test_seed_decision_sequence_identical():
    """Same seed -> identical decision sequence for the same packet sequence."""
    from beantester import BeanCore

    def run(seed):
        core = BeanCore()
        core.set_params(20, 10, 10, 100, 50, 0, 0)   # loss/corrupt/dup + latency/jitter
        rng = random.Random(seed)
        out = []
        for i in range(60):
            d = core.decide(200 + i, i % 2 == 0, 5000 + (i % 3), i * 0.01, rng,
                            remote_ip="93.184.216.34", remote_port=443, is_tcp=True)
            out.append((d.drop, d.corrupt, tuple(round(r, 4) for r in d.releases)))
        return out

    a, b, c = run(777), run(777), run(778)
    check("seed: identical seed => identical decisions", a == b)
    check("seed: different seed => different decisions", a != c)


def test_is_local_ip():
    from beantester import is_local_ip
    check("LAN: 192.168.x local", is_local_ip("192.168.1.10"))
    check("LAN: 10.x local", is_local_ip("10.0.0.5"))
    check("LAN: 172.16-31.x local", is_local_ip("172.20.1.1"))
    check("LAN: loopback local", is_local_ip("127.0.0.1"))
    check("LAN: 8.8.8.8 public", not is_local_ip("8.8.8.8"))
    check("LAN: 1.1.1.1 public", not is_local_ip("1.1.1.1"))
    check("LAN: missing IP treated as local (safe)", is_local_ip(None))


def test_host_identity():
    from beantester.utils import host_identity
    host, ipv4, ipv6 = host_identity()
    check("host_identity: hostname is a non-empty string",
          isinstance(host, str) and bool(host))
    check("host_identity: IPv4 is a non-empty string",
          isinstance(ipv4, str) and bool(ipv4))
    check("host_identity: IPv6 is a non-empty string",
          isinstance(ipv6, str) and bool(ipv6))


def test_lan_mode_gate():
    core = BeanCore()
    core.set_lan(True)
    rng = random.Random(1)
    pub = core.decide(200, True, 5000, 0.0, rng, remote_ip="8.8.8.8", remote_port=443)
    loc = core.decide(200, True, 5000, 0.0, rng, remote_ip="192.168.1.5", remote_port=443)
    check("LAN: internet traffic dropped", pub.drop and pub.reason == "lan",
          f"(drop={pub.drop}, reason={pub.reason})")
    check("LAN: local traffic passes", not loc.drop, f"(drop={loc.drop})")
    core.set_lan(False)
    off = core.decide(200, True, 5000, 0.0, rng, remote_ip="8.8.8.8", remote_port=443)
    check("LAN: disabled = internet passes", not off.drop, f"(drop={off.drop})")


def test_is_lan_ip_carves_out_loopback():
    """The predicate behind "Internet only", and the two answers that surprise.

    LOOPBACK is not the local network here (owner's decision, 2026-08-19): a
    machine talking to itself is not what a tester means by "the LAN", and
    cutting it would take down local development servers on the very machine the
    tool runs on. MULTICAST is not either, and that one is measured rather than
    chosen - ``ipaddress`` reports 224.0.0.251 as globally routable, so mDNS and
    SSDP sit on the internet side of both switches.
    """
    from beantester.utils import is_lan_ip
    for ip in ("192.168.1.10", "10.0.0.5", "172.20.1.1", "169.254.3.4",
               "100.64.0.1", "203.0.113.9", "fe80::1", "::ffff:192.168.1.1"):
        check(f"lan: {ip} is the local network", is_lan_ip(ip))
    for ip in ("127.0.0.1", "127.9.9.9", "::1", "::ffff:127.0.0.1"):
        check(f"lan: {ip} is loopback, not the local network", not is_lan_ip(ip))
    for ip in ("8.8.8.8", "1.1.1.1", "224.0.0.251"):
        check(f"lan: {ip} is not the local network", not is_lan_ip(ip))
    # Anything unclassifiable must not be damaged - the same safe direction
    # is_local_ip takes by answering "local".
    for bad in (None, "", "not-an-ip", "999.1.1.1"):
        check(f"lan: {bad!r} is not treated as the local network", not is_lan_ip(bad))


def test_internet_only_gate():
    """The mirror of LAN mode: cut the local network, keep the internet."""
    core = BeanCore()
    core.set_internet_only(True)
    rng = random.Random(1)
    loc = core.decide(200, True, 5000, 0.0, rng, remote_ip="192.168.1.5", remote_port=443)
    pub = core.decide(200, True, 5000, 0.0, rng, remote_ip="8.8.8.8", remote_port=443)
    back = core.decide(200, True, 5000, 0.0, rng, remote_ip="127.0.0.1", remote_port=443)
    none = core.decide(200, True, 5000, 0.0, rng, remote_ip=None, remote_port=443)
    six = core.decide(200, True, 5000, 0.0, rng, remote_ip="fe80::5", remote_port=443)
    check("internet only: local traffic dropped",
          loc.drop and loc.reason == "internet_only",
          f"(drop={loc.drop}, reason={loc.reason})")
    check("internet only: internet passes", not pub.drop, f"(drop={pub.drop})")
    check("internet only: LOOPBACK passes", not back.drop, f"(drop={back.drop})")
    check("internet only: a packet with no remote address passes", not none.drop)
    check("internet only: IPv6 link-local is the local network too",
          six.drop and six.reason == "internet_only", f"(reason={six.reason})")
    core.set_internet_only(False)
    off = core.decide(200, True, 5000, 0.0, rng, remote_ip="192.168.1.5", remote_port=443)
    check("internet only: disabled = local passes", not off.drop, f"(drop={off.drop})")


def test_both_lan_switches_split_the_traffic_instead_of_one_swallowing_it():
    """Both on is legal - the union of two impairments - and each names its half.

    They judge the same packet from opposite sides, so they can never both fire
    on one packet. That is why nothing but loopback survives and why the two
    counters stay meaningful: one says how much internet was cut, the other how
    much local network was.
    """
    core = BeanCore()
    core.set_lan(True)
    core.set_internet_only(True)
    rng = random.Random(1)
    pub = core.decide(200, True, 5000, 0.0, rng, remote_ip="8.8.8.8", remote_port=443)
    loc = core.decide(200, True, 5000, 0.0, rng, remote_ip="192.168.1.5", remote_port=443)
    back = core.decide(200, True, 5000, 0.0, rng, remote_ip="127.0.0.1", remote_port=443)
    check("both: the internet half is named by LAN mode",
          pub.drop and pub.reason == "lan", f"(reason={pub.reason})")
    check("both: the local half is named by Internet only",
          loc.drop and loc.reason == "internet_only", f"(reason={loc.reason})")
    check("both: loopback still gets through", not back.drop, f"(drop={back.drop})")


class _FakePorts:
    """A live port container the way ``ProcessTargeting`` presents itself.

    ``ports`` is what the asynchronous rebuild has caught up with; ``owners`` is
    what the live socket map knows RIGHT NOW; ``pids`` is the set the last rebuild
    concluded. A brand-new socket is in ``owners`` but not yet in ``ports`` - the
    exact state every fresh connection is judged in.
    """

    def __init__(self, ports=(), owners=None, pids=(), with_pid_for=True):
        self._ports = set(ports)
        self.owners = dict(owners or {})
        self.pids = set(pids)
        self.misses = 0
        if not with_pid_for:                 # a table that predates owner_targeted
            del self.__dict__["owners"]

    def __contains__(self, port):
        if port in self._ports:
            return True
        self.misses += 1
        return False

    def owner_targeted(self, port):
        owners = getattr(self, "owners", None)
        if owners is None:
            return False
        pid = owners.get(port)
        return pid is not None and pid in self.pids


def test_a_syn_from_a_fresh_socket_of_a_targeted_process_is_in_scope():
    """The first packet of a fresh connection used to walk past targeting.

    ``__contains__`` answers from a set rebuilt on another thread, so a socket
    opened microseconds ago is unknown there even when the live SOCKET map already
    has its owner. MEASURED end to end 2026-07-28: 20 fresh connections against a
    process target with ``--syn-drop 100`` produced 20 established connections and
    ``drop_syn`` 0. The SYN - and only the SYN - now asks that map.
    """
    core = BeanCore()
    rng = random.Random(0)
    # port 5000 is a brand new socket of pid 42, which IS the target; the rebuilt
    # port set has not caught up with it yet
    ports = _FakePorts(ports={4000}, owners={5000: 42, 6000: 99}, pids={42})
    core.set_target(True, ports)

    kw = dict(remote_ip="1.1.1.1", remote_port=80, is_tcp=True)
    syn = core.decide(100, True, 5000, 0.0, rng, is_syn=True, **kw)
    check("fresh SYN of the target is in scope", syn.scoped is True,
          f"(scoped={syn.scoped})")

    other = core.decide(100, True, 6000, 0.0, rng, is_syn=True, **kw)
    check("a SYN of ANOTHER process stays out of scope", other.scoped is False,
          f"(scoped={other.scoped})")

    data = core.decide(100, True, 5000, 0.0, rng, is_syn=False, **kw)
    check("a non-SYN on the same unknown port is unchanged - still out of scope",
          data.scoped is False, f"(scoped={data.scoped})")

    known = core.decide(100, True, 4000, 0.0, rng, is_syn=False, **kw)
    check("a port the rebuild already knows needs none of this",
          known.scoped is True, f"(scoped={known.scoped})")

    check("the miss still wakes the resolver, as before", ports.misses >= 3,
          f"(misses={ports.misses})")


def test_a_fresh_udp_flow_of_a_targeted_process_is_in_scope():
    """UDP has no SYN, so it was not covered at all - and that is where it hurts.

    A TCP connection has exactly one SYN, so before this at most one packet per
    connection escaped and the next rebuild adopted the rest. UDP has no such
    marker, and the traffic that matters takes a FRESH ephemeral port per
    exchange: a DNS query, a QUIC connection. Every one of them was judged
    against a port set that had never seen the port, so every one of them walked
    past the target untouched.

    This also pins the SHAPE of the fix, which was chosen by measurement rather
    than taste: ask for a SYN or for anything that is not TCP - never for
    ordinary TCP data. Asking on every miss costs +209 to +266 ns per packet on a
    TCP-heavy mix (~26% of ``decide()``, measured across three mixes and three map
    sizes), while this form is free there, and it would widen the recycled-PID
    window from one SYN to every packet. The last assertion here is what keeps
    somebody from "simplifying" it into the expensive form.
    """
    core = BeanCore()
    rng = random.Random(0)
    # 5000 is a brand-new UDP socket of pid 42 (the target); 6000 belongs to
    # somebody else; 4000 is what the last rebuild already knew about.
    ports = _FakePorts(ports={4000}, owners={5000: 42, 6000: 99, 7000: 42},
                       pids={42})
    core.set_target(True, ports)
    kw = dict(remote_ip="8.8.8.8", remote_port=53)

    fresh = core.decide(100, True, 5000, 0.0, rng, is_tcp=False, **kw)
    check("a fresh UDP flow of the target is in scope", fresh.scoped is True,
          f"(scoped={fresh.scoped})")

    stranger = core.decide(100, True, 6000, 0.0, rng, is_tcp=False, **kw)
    check("a fresh UDP flow of ANOTHER process stays out",
          stranger.scoped is False, f"(scoped={stranger.scoped})")

    # This one pins DECIDE's half only - that it hands a missing port through
    # without crashing. The `port is None` guard inside the real
    # ProcessTargeting is guarded separately, because _FakePorts has its own
    # implementation and a mutation of the real one sails past here (checked).
    # See test_targeting_socketwatch.py::test_owner_targeted_says_no_for_portless_traffic.
    portless = core.decide(100, True, None, 0.0, rng, is_tcp=False,
                           remote_ip="8.8.8.8", remote_port=None)
    check("portless traffic (ICMP) neither crashes nor lands in scope",
          portless.scoped is False, f"(scoped={portless.scoped})")

    # The measured half of the decision: ordinary TCP data is NOT asked about.
    tcp_data = core.decide(100, True, 7000, 0.0, rng, is_tcp=True, is_syn=False,
                           **kw)
    check("ordinary TCP data on an unknown port is still not asked about",
          tcp_data.scoped is False, f"(scoped={tcp_data.scoped})")


def test_a_port_container_without_pid_for_does_not_break_the_packet_path():
    """``set_table`` accepts anything with the read surface, and ``pid_for`` was
    not part of it until now. A container that cannot answer must fall back to the
    old behaviour, not raise AttributeError on the CAPTURE THREAD."""
    core = BeanCore()
    rng = random.Random(0)
    core.set_target(True, _FakePorts(ports={4000}, pids={42}, with_pid_for=False))
    d = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.1.1.1", remote_port=80,
                    is_tcp=True, is_syn=True)
    check("no owner map -> out of scope, and no exception", d.scoped is False)


def test_a_plain_port_set_keeps_the_behaviour_it_always_had():
    """`set_target(True, {9999})` - tests and one-shot resolution - hands over a
    plain set, which cannot answer for a fresh socket. The SYN check must simply
    not exist for it."""
    core = BeanCore()
    rng = random.Random(0)
    core.set_target(True, {9999})
    d = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.1.1.1", remote_port=80,
                    is_tcp=True, is_syn=True)
    check("plain set: a SYN on an unknown port is out of scope", d.scoped is False)
    check("and the fast path was not even bound", core._owner_targeted is None)


def test_a_reset_is_never_armed_from_a_syn():
    """The RST forged from a SYN copies its ack_num as the sequence - and a SYN has
    none, so it goes out with seq=0 and no ACK, which SYN_SENT is entitled to
    ignore (RFC 793). MEASURED 2026-07-28: it left the client hanging until its own
    timeout instead of resetting it. Unreachable until a SYN could be in targeting
    scope; now it would be the FIRST packet a reset fires on."""
    core = BeanCore()
    rng = random.Random(0)
    core.set_rst(100, 5.0)          # every eligible packet arms a reset
    kw = dict(remote_ip="1.1.1.1", remote_port=80, is_tcp=True)

    syn = core.decide(100, True, 5000, 0.0, rng, is_syn=True, **kw)
    check("a SYN does not arm a reset", not (syn.drop and syn.reason == "rst"),
          f"(drop={syn.drop}, reason={syn.reason})")
    synack = core.decide(100, False, 5000, 0.0, rng, is_synack=True, **kw)
    check("nor does the SYN-ACK that answers it", not (synack.drop and synack.reason == "rst"),
          f"(drop={synack.drop}, reason={synack.reason})")

    data = core.decide(100, True, 5001, 0.0, rng, is_syn=False, **kw)
    check("an ordinary packet still does",
          data.drop and data.reason == "rst" and data.emit_rst is True,
          f"(drop={data.drop}, reason={data.reason}, emit={data.emit_rst})")

    # ...and a SYN retransmitted into an ALREADY armed cooldown stays held down
    held = core.decide(100, True, 5001, 1.0, rng, is_syn=True, **kw)
    check("a SYN inside an existing cooldown is still dropped",
          held.drop and held.reason == "rst" and held.emit_rst is False,
          f"(drop={held.drop}, reason={held.reason})")


def test_decision_scoped_reflects_targeting():
    """`scoped` says whether a packet passed the targeting gate (steps 1-2), i.e.
    whether the flow is in scope for impairment - the signal behind the "impaired?"
    column. Only process/destination targeting turns it off; every impairment path
    leaves it on."""
    core = BeanCore()
    rng = random.Random(0)

    # no targeting at all: every flow is in scope
    d = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.1.1.1", remote_port=80)
    check("scoped: no targeting -> in scope", d.scoped is True, f"(scoped={d.scoped})")

    # process targeting: excluded port is out of scope, matching port is in
    core.set_target(True, {9999})
    miss = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.1.1.1", remote_port=80)
    check("scoped: process targeting excludes -> out of scope",
          miss.scoped is False and miss.drop is False, f"(scoped={miss.scoped})")
    hit = core.decide(100, True, 9999, 0.0, rng, remote_ip="1.1.1.1", remote_port=80)
    check("scoped: matching process -> in scope", hit.scoped is True)
    core.set_target(False)

    # destination targeting: non-matching IP is out of scope, matching IP is in
    core.set_dest(True, ip="10.0.0.0/8")
    dmiss = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.1.1.1", remote_port=80)
    check("scoped: dest targeting excludes -> out of scope", dmiss.scoped is False)
    dhit = core.decide(100, True, 5000, 0.0, rng, remote_ip="10.1.2.3", remote_port=80)
    check("scoped: matching dest -> in scope", dhit.scoped is True)
    core.set_dest(False)

    # an impairment drop is still IN scope: it is being impaired, not merely seen
    core.set_lan(True)
    lan = core.decide(100, True, 5000, 0.0, rng, remote_ip="8.8.8.8", remote_port=80)
    check("scoped: an impairment drop stays in scope",
          lan.drop is True and lan.scoped is True, f"(drop={lan.drop}, scoped={lan.scoped})")


def test_is_local_ip_ipv6():
    from beantester import is_local_ip
    check("IPv6: ::1 loopback local", is_local_ip("::1"))
    check("IPv6: fe80:: link-local is local", is_local_ip("fe80::1"))
    check("IPv6: fc00::/7 unique-local is local", is_local_ip("fc00::1234"))
    check("IPv6: 2001:4860:4860::8888 public", not is_local_ip("2001:4860:4860::8888"))
    check("IPv6: garbage address treated as local (safe)", is_local_ip("nie-adres"))


def test_clamp01_and_num():
    from beantester import clamp01, _num
    check("clamp01: below range -> 0", clamp01(-5) == 0.0)
    check("clamp01: above range -> 1", clamp01(7) == 1.0)
    check("clamp01: in range unchanged", clamp01(0.5) == 0.5)
    check("_num: None -> 0", _num(None) == 0.0)
    check("_num: garbage -> 0", _num("abc") == 0.0)
    check("_num: numeric string parsed", _num("3.5") == 3.5)


def test_corrupt_packet_edge_cases():
    # empty payload -> nothing to flip, must return False (no exception)
    p_empty = FakePacket(payload=b"")
    check("corrupt: empty payload -> False", BeanCore.corrupt_packet(p_empty) is False)

    # object without a payload attribute -> handled, returns False
    class NoPayload:
        pass
    check("corrupt: missing payload -> False (no exception)",
          BeanCore.corrupt_packet(NoPayload()) is False)

    # exactly one bit flipped (payload length preserved, hamming distance == 1)
    p = FakePacket(payload=b"\x00" * 16)
    BeanCore.corrupt_packet(p, random.Random(5))
    diff_bits = sum(bin(a ^ b).count("1")
                    for a, b in zip(b"\x00" * 16, p.payload, strict=True))
    check("corrupt: exactly 1 bit flipped", diff_bits == 1 and len(p.payload) == 16,
          f"(bits={diff_bits}, len={len(p.payload)})")


def test_build_rst_fields_inbound_and_non_tcp():
    class T:  # minimal TCP header
        seq_num = 111; ack_num = 222
    class PIn:
        is_outbound = False; tcp = T()
        src_addr = "8.8.8.8"; dst_addr = "10.0.0.2"
        src_port = 443; dst_port = 5000
    f = BeanCore.build_rst_fields(PIn())
    ok = (f["direction_inbound"] and f["src_ip"] == "8.8.8.8" and f["dst_ip"] == "10.0.0.2"
          and f["src_port"] == 443 and f["dst_port"] == 5000 and f["seq_num"] == 111)
    check("RST fields: inbound packet uses seq_num", ok, f"({f})")

    class PNoTcp:
        is_outbound = True; tcp = None
        src_addr = "10.0.0.2"; dst_addr = "8.8.8.8"
        src_port = 5000; dst_port = 443
    check("RST fields: no TCP -> None", BeanCore.build_rst_fields(PNoTcp()) is None)


def test_rst_cooldown_expiry():
    core = BeanCore()
    core.set_rst(100, 1.0)                   # every TCP resets its flow, 1 s cooldown
    rng = random.Random(1)
    kw = dict(remote_ip="1.2.3.4", remote_port=80, is_tcp=True)
    first = core.decide(100, True, 5000, 0.0, rng, **kw)
    during = core.decide(100, True, 5000, 0.5, rng, **kw)
    after = core.decide(100, True, 5000, 2.0, rng, **kw)   # cooldown expired -> new RST
    check("RST cooldown: inside the window drop without another RST",
          during.drop and during.reason == "rst" and not during.emit_rst)
    check("RST cooldown: after expiry a new reset emits RST",
          first.emit_rst and after.drop and after.reason == "rst" and after.emit_rst)


def test_reset_now_expiry_and_scope():
    core = BeanCore()
    core.reset_now(1.0, now=0.0)             # manual reset window: 0-1 s
    rng = random.Random(1)
    # non-TCP traffic is not affected by RST logic even inside the window
    udp = core.decide(100, True, 6000, 0.5, rng, remote_ip="9.9.9.9", remote_port=53,
                      is_tcp=False)
    check("Reset now: does not touch non-TCP traffic", udp.drop is False)
    # a fresh TCP flow after the window passes normally
    late = core.decide(100, True, 6001, 2.0, rng, remote_ip="9.9.9.9", remote_port=443,
                       is_tcp=True)
    check("Reset now: TCP passes after the window expires", late.drop is False)


def test_nat_outbound_refreshes():
    core = BeanCore()
    core.set_nat(1.0)                        # mapping expires after 1 s idle
    rng = random.Random(1)
    kw = dict(remote_ip="1.2.3.4", remote_port=443, is_tcp=True)
    core.decide(100, True, 5000, 0.0, rng, **kw)             # create mapping
    # long idle, but the next packet is OUTBOUND -> never dropped, refreshes mapping
    out = core.decide(100, True, 5000, 5.0, rng, **kw)
    inn = core.decide(100, False, 5000, 5.2, rng, **kw)      # fresh again -> passes
    check("NAT: outbound after idle is not dropped", out.drop is False)
    check("NAT: outbound refreshes the mapping (inbound passes)", inn.drop is False)


def test_a_dropped_packet_does_not_revive_an_expired_nat_mapping():
    """An expired mapping stays expired until the application sends something.

    The drop used to write the activity stamp itself (one `touch()` did the read
    and the write), so the packet rejected for "the mapping is gone" reopened it:
    the direction lost exactly ONE packet per timeout and then carried traffic
    again, with nothing outbound in between. A keep-alive test that cannot fail is
    worse than no test, because it reads as a pass.
    """
    core = BeanCore()
    core.set_nat(5.0)
    rng = random.Random(1)
    kw = dict(remote_ip="1.2.3.4", remote_port=443, is_tcp=True)
    core.decide(100, True, 5000, 0.0, rng, **kw)                  # mapping created
    # inbound only from here on - nothing may reopen the mapping
    verdicts = [core.decide(100, False, 5000, t, rng, **kw).drop
                for t in (10.0, 11.0, 12.0, 13.0)]
    check("NAT: every inbound packet after expiry is dropped, not just the first",
          all(verdicts), f"(drops={verdicts})")
    # ...and an OUTBOUND packet is what brings it back
    out = core.decide(100, True, 5000, 14.0, rng, **kw)
    back = core.decide(100, False, 5000, 14.5, rng, **kw)
    check("NAT: outbound reopens the mapping", out.drop is False)
    check("NAT: inbound flows again once the app has sent", back.drop is False)


def test_switching_nat_back_on_does_not_judge_a_busy_flow_by_old_stamps():
    """External review, P3-2: the table is written only while NAT is on, so its
    stamps stop moving when NAT goes off. Switched on again, a flow that was busy
    the whole time read as silent since then, and inbound packets were dropped as
    "nat" until the application next sent - 11 of 11 in the reproduction."""
    core = BeanCore()
    core.reset_buckets(0.0)
    rng = random.Random(1)
    kw = dict(remote_ip="1.2.3.4", remote_port=443, is_tcp=False)
    core.set_nat(5.0)
    core.decide(100, True, 5000, 0.0, rng, **kw)        # outbound opens the mapping
    core.set_nat(0)                                     # off for 20 s, the flow stays busy
    for t in range(1, 21):
        core.decide(100, False, 5000, float(t), rng, **kw)
        core.decide(100, True, 5000, t + 0.5, rng, **kw)
    core.set_nat(5.0)                                   # on again
    verdicts = [core.decide(100, False, 5000, 21.0 + i * 0.1, rng, **kw).drop
                for i in range(5)]
    check("NAT switched back on: a flow busy all along keeps flowing",
          not any(verdicts), f"(drops={verdicts})")


def test_applying_the_same_nat_timeout_again_keeps_an_expired_mapping_shut():
    """The other half: every Apply and every scenario step calls ``set_nat`` with
    the value it already has. Forgetting the stamps THEN would end every blackhole
    the next time anything at all was applied."""
    core = BeanCore()
    core.reset_buckets(0.0)
    rng = random.Random(1)
    kw = dict(remote_ip="1.2.3.4", remote_port=443, is_tcp=True)
    core.set_nat(5.0)
    core.decide(100, True, 5000, 0.0, rng, **kw)
    core.set_nat(5.0)                                   # an Apply with NAT unchanged
    d = core.decide(100, False, 5000, 10.0, rng, **kw)
    check("NAT: an Apply that changes nothing keeps the expired mapping shut",
          d.drop and d.reason == "nat", f"(drop={d.drop}, reason={d.reason})")


def test_a_udp_flow_does_not_keep_a_tcp_mapping_alive():
    """External review, P3-8: the flow key had no protocol, so a TCP and a UDP flow
    on the same ports and peer shared one NAT mapping. UDP traffic every second
    kept a TCP mapping that had been silent for 20 s open. (The reset cooldown
    shares the key too, but only TCP ever reads it.)"""
    core = BeanCore()
    core.reset_buckets(0.0)
    core.set_nat(5.0)
    rng = random.Random(1)
    kw = dict(remote_ip="1.2.3.4", remote_port=443)
    core.decide(100, True, 5000, 0.0, rng, is_tcp=True, **kw)
    for t in range(1, 20):
        core.decide(100, False, 5000, float(t), rng, is_tcp=False, **kw)
    d = core.decide(100, False, 5000, 20.0, rng, is_tcp=True, **kw)
    check("NAT: the silent TCP mapping expired, whatever UDP did on the same ports",
          d.drop and d.reason == "nat", f"(drop={d.drop}, reason={d.reason})")


def test_a_long_rst_cooldown_is_honoured_not_truncated_by_the_flow_table():
    """The cooldown deadline lives in a table that used to retire records on a
    30 s timer, so any cooldown longer than that quietly became ~30-60 s.

    The field accepts up to 3600 s. Measured before the fix, a 120 s cooldown reset
    the same flow after 30.3, then 60.8, then 60.8 s - a scenario written as "the
    connection is down for two minutes" simply did not happen, and nothing said so.
    """
    cooldown = 120.0
    core = BeanCore()
    core.set_rst(100, cooldown)              # every TCP flow resets on its first packet
    core.reset_buckets(0.0)
    rng = random.Random(1)
    resets, now = [], 0.0
    while now < 400.0:
        d = core.decide(500, True, 4321, now, rng, remote_ip="9.9.9.9",
                        remote_port=443, is_tcp=True)
        if d.emit_rst:
            resets.append(now)
        now += 0.05
    gaps = [round(b - a, 1) for a, b in zip(resets, resets[1:], strict=False)]
    check("RST: the cooldown between resets is the one that was configured",
          gaps and all(abs(g - cooldown) < 0.5 for g in gaps),
          f"(cooldown={cooldown}, gaps={gaps})")


def test_an_expired_nat_mapping_stays_shut_until_the_application_sends():
    """The blackhole must outlive the table that implements it.

    A retired flow record reads back as "never seen", so the next inbound packet
    reopens the mapping with nothing sent. While NAT is on the age rotation is off
    for this table, which is what makes the impairment last as long as it says.
    Measured before: a 5 s timeout blackholed for 20 s and then let traffic through;
    a 30 s and a 120 s timeout dropped ZERO packets, because the record died at the
    rotation just before the first inbound packet arrived.
    """
    core = BeanCore()
    core.set_nat(30.0)
    core.reset_buckets(0.0)
    rng = random.Random(1)
    flow = dict(remote_ip="1.2.3.4", remote_port=80)
    core.decide(100, True, 5000, 0.0, rng, **flow)          # mapping created
    # a long silence, then the peer keeps sending. Other traffic drives _prune(),
    # exactly as it does in a real session.
    now, drops, passed = 40.0, 0, 0
    while now < 400.0:
        core.decide(100, True, 6000, now, rng, remote_ip="9.9.9.9", remote_port=80)
        if core.decide(100, False, 5000, now, rng, **flow).drop:
            drops += 1
        else:
            passed += 1
        now += 0.5
    check("NAT: an expired mapping does not reopen by itself", passed == 0,
          f"(dropped={drops}, passed={passed})")
    # ...and the application sending is what brings it back
    out = core.decide(100, True, 5000, 401.0, rng, **flow)
    back = core.decide(100, False, 5000, 401.5, rng, **flow)
    check("NAT: an outbound packet reopens the mapping", out.drop is False)
    check("NAT: inbound flows again afterwards", back.drop is False)


def test_the_size_ceiling_holds_even_with_the_age_rotation_switched_off():
    """The safety property behind the two tests above.

    Keeping records for longer is only safe because the SIZE ceiling is enforced on
    every write, independently of the age window. This drives the table through the
    REAL setter (``set_nat``), which is what switches ageing off - the existing churn
    test assigns ``nat_timeout_s`` directly and so never exercises this path.
    """
    core = BeanCore()
    core.set_nat(3600.0)                     # ageing off for the whole run
    core.reset_buckets(0.0)
    rng = random.Random(2)
    now, peak = 0.0, 0
    for i in range(250_000):
        now += 0.000002
        core.decide(100, True, 1024 + (i % 60000), now, rng,
                    remote_ip=f"10.{i // 65536 % 256}.{i // 256 % 256}.{i % 256}",
                    remote_port=443)
        if i % 10000 == 0:
            peak = max(peak, len(core._flow_last))
    peak = max(peak, len(core._flow_last))
    check("the size ceiling still bounds the table with no age rotation",
          peak <= MAX_FLOWS, f"(peak={peak:,} vs ceiling {MAX_FLOWS:,})")


def test_reset_buckets_clears_flow_state():
    core = BeanCore()
    core.set_rst(100, 30.0)                  # long cooldown to make state persistent
    rng = random.Random(1)
    kw = dict(remote_ip="4.4.4.4", remote_port=80, is_tcp=True)
    core.decide(100, True, 5000, 0.0, rng, **kw)             # flow enters reset state
    core.set_rst(0, 3.0)                                     # disable further RST
    still = core.decide(100, True, 5000, 1.0, rng, **kw)     # cooldown still active
    core.reset_buckets(2.0)                                  # clears buckets + flow state
    freed = core.decide(100, True, 5000, 2.5, rng, **kw)
    check("reset_buckets: before the reset the flow stays cut",
          still.drop and still.reason == "rst")
    check("reset_buckets: clears flow state (traffic resumes)", freed.drop is False)


def test_flow_table_is_bounded_in_size_not_only_in_age():
    """The flow table must have a CEILING, and must never rebuild in the hot path.

    It used to prune by AGE only (drop anything idle for 60 s), so its steady state
    was ``(new flows per second) x 60`` with no upper bound: measured at 3.2 million
    entries / 779 MB under a 50 000 flows/s churn. Worse, the prune REBUILT the dict
    from inside ``decide()`` under the lock - 1001 ms at that size, every 5 seconds,
    with the capture thread frozen the whole time.
    """
    from beantester.flow_table import FlowTable

    table = FlowTable(limit=1000, rotate_s=30.0)
    for i in range(5000):
        table.set((i, "1.1.1.1", 80), float(i))
        table.maybe_rotate(0.0)

    check("the table never exceeds its ceiling", len(table) <= 1000,
          f"(len={len(table)})")
    check("recent flows are still there", table.get((4999, "1.1.1.1", 80)) == 4999.0)

    # rotation is a generation swap, not a rebuild: what falls out reads back as
    # None, which the NAT check treats as "never seen" - so the packet PASSES.
    # Eviction can cost a missed impairment; it can never invent one.
    check("an evicted flow reads back as unseen (fail-open)",
          table.get((0, "1.1.1.1", 80)) is None)

    table.clear()
    check("clear() empties both generations", len(table) == 0)


def test_no_flow_tracking_at_all_when_nat_is_off():
    """NAT is the table's ONLY reader, and NAT is off by default.

    Every packet used to write an entry that nothing would ever look at: 50 000
    packets left 50 000 entries behind, for nothing.
    """
    core = BeanCore()
    core.reset_buckets(0.0)
    core.set_nat(0.0)                           # the default
    rng = random.Random(0)
    for i in range(2000):
        core.decide(500, True, 1024 + i, 1.0, rng,
                    remote_ip=f"10.0.0.{i % 256}", remote_port=443, is_tcp=False)
    check("NAT off: nothing is tracked", len(core._flow_last) == 0,
          f"(len={len(core._flow_last)})")

    # ...but with NAT on it IS tracked, and it still works
    core.set_nat(30.0)
    core.decide(500, True, 5000, 100.0, rng,
                remote_ip="8.8.8.8", remote_port=443, is_tcp=False)
    check("NAT on: the flow is remembered", len(core._flow_last) == 1)

    # the same flow, seen again after the mapping has expired, inbound -> dropped
    d = core.decide(500, False, 5000, 100.0 + 31.0, rng,
                    remote_ip="8.8.8.8", remote_port=443, is_tcp=False)
    check("an expired NAT mapping drops the inbound packet",
          d.drop and d.reason == "nat", f"({d.reason})")


def test_flap_zero_period_safe():
    core = BeanCore()
    core.set_flap(True, 0.0, 50)             # enabled but period 0 -> must be a no-op
    rng = random.Random(1)
    try:
        d = core.decide(100, False, None, 1.0, rng)
        ok = d.drop is False
    except ZeroDivisionError:
        ok = False
    check("flapping: period 0 neither drops nor divides by zero", ok)


def test_schedule_zero_window_unlimited():
    core = BeanCore()
    core.set_schedule([(1.0, 0, 0), (1.0, 100, 0)])   # window 1: unlimited
    core.reset_buckets(0.0)
    rng = random.Random(1)
    d = core.decide(150000, False, None, 0.5, rng)    # big packet inside window 1
    check("schedule: window with 0 = unlimited (release=now)",
          abs(d.releases[0] - 0.5) < 1e-9, f"(rel={d.releases[0]})")


def test_set_schedule_clamps_invalid():
    core = BeanCore()
    core.set_schedule([(-1.0, -100, -5)])    # nonsense input must be sanitized
    dur, dn, up = core.schedule[0]
    check("schedule: negative values clamped (dur>0, rate>=0)",
          dur >= 0.01 and dn == 0 and up == 0, f"({core.schedule})")


def test_duplicate_release_order():
    core = BeanCore(); core.set_params(0, 0, 100, 50, 0, 0, 0)   # dup 100%, 50 ms latency
    rng = random.Random(1)
    d = core.decide(100, False, None, 0.0, rng)
    check("duplication: copy never precedes the original",
          len(d.releases) == 2 and d.releases[1] >= d.releases[0], f"({d.releases})")


def test_decision_defaults_and_flowkey():
    d = Decision(False, False, [0.0])
    check("Decision: defaults reason=None, emit_rst=False",
          d.reason is None and d.emit_rst is False)
    check("flowkey: missing component -> None",
          BeanCore._flowkey(None, "1.1.1.1", 80) is None
          and BeanCore._flowkey(5000, None, 80) is None
          and BeanCore._flowkey(5000, "1.1.1.1", None) is None)
    check("flowkey: complete data -> tuple",
          BeanCore._flowkey(5000, "1.1.1.1", 80) == (5000, "1.1.1.1", 80))
    check("flowkey: core's own tables add the protocol",
          BeanCore._flowkey(5000, "1.1.1.1", 80, True) == (5000, "1.1.1.1", 80, True))


def test_corrupt_uses_rng():
    p1 = FakePacket(payload=b"AAAAAAAAAAAAAAAA")
    p2 = FakePacket(payload=b"AAAAAAAAAAAAAAAA")
    BeanCore.corrupt_packet(p1, random.Random(99))
    BeanCore.corrupt_packet(p2, random.Random(99))
    check("seed: corruption with the same rng is identical", p1.payload == p2.payload,
          f"({p1.payload} vs {p2.payload})")


def test_is_local_ip_garbage():
    from beantester import is_local_ip
    check("LAN: unparsable address treated as local (safe)",
          is_local_ip("not-an-ip") and is_local_ip("999.999.1.1"))


# --- destination targeting with filter expressions ------------------------- #


def test_dest_ip_list_and_exclusion():
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)              # 100% loss...
    core.set_dest(True, ip="1.2.3.4, 5.6.7.8, !5.6.7.8")  # ...for 1.2.3.4 only
    rng = random.Random(1)
    hit = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.2.3.4", remote_port=80)
    excluded = core.decide(100, True, 5000, 0.0, rng, remote_ip="5.6.7.8", remote_port=80)
    other = core.decide(100, True, 5000, 0.0, rng, remote_ip="9.9.9.9", remote_port=80)
    check("dest IP list: listed host impaired", hit.drop is True)
    check("dest IP list: excluded host passed", excluded.drop is False)
    check("dest IP list: unlisted host passed", other.drop is False)


def test_dest_ip_range_and_cidr():
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)
    core.set_dest(True, ip="10.0.0.1-10.0.0.50")
    rng = random.Random(1)
    inside = core.decide(100, True, 5000, 0.0, rng, remote_ip="10.0.0.25", remote_port=80)
    outside = core.decide(100, True, 5000, 0.0, rng, remote_ip="10.0.0.51", remote_port=80)
    check("dest IP range: inside impaired", inside.drop is True)
    check("dest IP range: outside passed", outside.drop is False)
    core.set_dest(True, ip="192.168.1.0/24")
    inside = core.decide(100, True, 5000, 0.0, rng, remote_ip="192.168.1.9", remote_port=80)
    outside = core.decide(100, True, 5000, 0.0, rng, remote_ip="192.168.2.9", remote_port=80)
    check("dest IP CIDR: inside impaired", inside.drop is True)
    check("dest IP CIDR: outside passed", outside.drop is False)


def test_dest_ipv6_expression():
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)
    core.set_dest(True, ip="2001:db8::/32")
    rng = random.Random(1)
    v6_hit = core.decide(100, True, 5000, 0.0, rng, remote_ip="2001:db8::1", remote_port=443)
    v6_miss = core.decide(100, True, 5000, 0.0, rng, remote_ip="2001:dead::1", remote_port=443)
    v4 = core.decide(100, True, 5000, 0.0, rng, remote_ip="10.0.0.1", remote_port=443)
    check("dest IPv6 CIDR: inside impaired", v6_hit.drop is True)
    check("dest IPv6 CIDR: outside passed", v6_miss.drop is False)
    check("dest IPv6 rule never matches IPv4", v4.drop is False)


def test_dest_port_list_range_and_comparison():
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)
    core.set_dest(True, port="80,443,8000-8100")
    rng = random.Random(1)
    kw = dict(remote_ip="1.1.1.1")
    for port in (80, 443, 8000, 8100):
        d = core.decide(100, True, 5000, 0.0, rng, remote_port=port, **kw)
        check(f"dest port list/range: {port} impaired", d.drop is True)
    for port in (22, 8101):
        d = core.decide(100, True, 5000, 0.0, rng, remote_port=port, **kw)
        check(f"dest port list/range: {port} passed", d.drop is False)
    core.set_dest(True, port=">1024")
    high = core.decide(100, True, 5000, 0.0, rng, remote_port=5000, **kw)
    low = core.decide(100, True, 5000, 0.0, rng, remote_port=80, **kw)
    check("dest port >1024: high port impaired", high.drop is True)
    check("dest port >1024: low port passed", low.drop is False)


def test_dest_port_exclusion_only():
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)
    core.set_dest(True, port="!53")
    rng = random.Random(1)
    kw = dict(remote_ip="1.1.1.1")
    dns = core.decide(100, True, 5000, 0.0, rng, remote_port=53, **kw)
    web = core.decide(100, True, 5000, 0.0, rng, remote_port=443, **kw)
    check("dest port !53: DNS passed", dns.drop is False)
    check("dest port !53: everything else impaired", web.drop is True)


def test_dest_ip_and_port_are_combined_with_and():
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)
    core.set_dest(True, ip="10.0.0.0/8", port="443")
    rng = random.Random(1)
    both = core.decide(100, True, 5000, 0.0, rng, remote_ip="10.1.2.3", remote_port=443)
    ip_only = core.decide(100, True, 5000, 0.0, rng, remote_ip="10.1.2.3", remote_port=80)
    port_only = core.decide(100, True, 5000, 0.0, rng, remote_ip="8.8.8.8", remote_port=443)
    check("dest: IP and port must both match", both.drop is True)
    check("dest: right IP, wrong port passes", ip_only.drop is False)
    check("dest: right port, wrong IP passes", port_only.drop is False)


def test_dest_legacy_single_values_still_work():
    """Old configs/scenarios pass a plain IP and an int port - keep working."""
    core = BeanCore()
    core.set_params(100, 0, 0, 0, 0, 0, 0)
    core.set_dest(True, ip="1.2.3.4", port=443)
    rng = random.Random(1)
    hit = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.2.3.4", remote_port=443)
    miss = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.2.3.4", remote_port=80)
    check("legacy dest: exact IP+port impaired", hit.drop is True)
    check("legacy dest: other port passed", miss.drop is False)
    check("legacy dest: port 0 means 'any port'",
          BeanCore().set_dest(True, ip="1.2.3.4", port=0) is None)


def test_dest_bad_expression_raises():
    import pytest
    core = BeanCore()
    with pytest.raises(ValueError):
        core.set_dest(True, ip="999.1.1.1")
    with pytest.raises(ValueError):
        core.set_dest(True, port="2000-1000")


# --------------------------------------------------------------------------- #
# Blocking (firewall): pipeline step 2c
# --------------------------------------------------------------------------- #
def test_block_by_ip_drops_matching_only():
    core = BeanCore()                       # no other impairment: the drop is the block
    core.set_block(True, ip="1.2.3.4")
    rng = random.Random(1)
    hit = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.2.3.4", remote_port=80)
    other = core.decide(100, True, 5000, 0.0, rng, remote_ip="9.9.9.9", remote_port=80)
    check("block IP: matching dropped", hit.drop is True and hit.reason == "block")
    check("block IP: drop counts as impairment (scoped)", hit.scoped is True)
    check("block IP: other traffic passes", other.drop is False)


def test_block_by_port_ignores_empty_ip_field():
    """block_port alone blocks that port to ANY ip - the empty IP field must NOT
    turn into 'match everything' (the OR skip-empty rule)."""
    core = BeanCore()
    core.set_block(True, port="443")
    rng = random.Random(1)
    kw = dict(remote_ip="1.2.3.4")
    p443 = core.decide(100, True, 5000, 0.0, rng, remote_port=443, **kw)
    p80 = core.decide(100, True, 5000, 0.0, rng, remote_port=80, **kw)
    check("block port 443: matching dropped", p443.drop is True and p443.reason == "block")
    check("block port 443: other port passes (empty IP field ignored)", p80.drop is False)


def test_block_ip_and_port_combine_with_or():
    """Unlike destination targeting (AND), blocking is a firewall list: OR."""
    core = BeanCore()
    core.set_block(True, ip="10.0.0.0/8", port="443")
    rng = random.Random(1)
    ip_only = core.decide(100, True, 5000, 0.0, rng, remote_ip="10.1.2.3", remote_port=80)
    port_only = core.decide(100, True, 5000, 0.0, rng, remote_ip="8.8.8.8", remote_port=443)
    neither = core.decide(100, True, 5000, 0.0, rng, remote_ip="8.8.8.8", remote_port=80)
    check("block OR: blocked IP alone drops", ip_only.drop is True)
    check("block OR: blocked port alone drops", port_only.drop is True)
    check("block OR: neither passes", neither.drop is False)


def test_block_by_wildcard_drops_the_prefix_and_nothing_else():
    """A wildcard in a BLOCK expression, which nothing covered until 2026-08-10.

    Wildcards were tested in `test_matchers.py` and blocking was tested with
    literals and CIDRs, and the two were never tested together - at any layer,
    including the real-driver rig. That is a gap between two green areas, which
    is where they hide.

    `172.*` is deliberately the short form. People write a one-octet prefix and
    expect it to mean the whole /8; the parser has to agree, and `172.16.0.1`
    matching while `173.16.0.1` does not is the whole claim.
    """
    core = BeanCore()
    core.set_block(True, ip="172.*")
    rng = random.Random(1)
    inside = core.decide(100, True, 5000, 0.0, rng, remote_ip="172.16.0.1", remote_port=80)
    edge = core.decide(100, True, 5000, 0.0, rng, remote_ip="172.255.255.254", remote_port=80)
    outside = core.decide(100, True, 5000, 0.0, rng, remote_ip="173.16.0.1", remote_port=80)
    check("block 172.*: an address in the prefix is dropped",
          inside.drop is True and inside.reason == "block")
    check("block 172.*: the far end of the same prefix is dropped too", edge.drop is True)
    check("block 172.*: the next prefix passes", outside.drop is False)

    core = BeanCore()
    core.set_block(True, port="44*")
    rng = random.Random(1)
    kw = dict(remote_ip="8.8.8.8")
    p443 = core.decide(100, True, 5000, 0.0, rng, remote_port=443, **kw)
    p4400 = core.decide(100, True, 5000, 0.0, rng, remote_port=4400, **kw)
    p80 = core.decide(100, True, 5000, 0.0, rng, remote_port=80, **kw)
    check("block 44*: 443 dropped", p443.drop is True and p443.reason == "block")
    check("block 44*: 4400 dropped", p4400.drop is True)
    check("block 44*: 80 passes", p80.drop is False)


def test_block_respects_process_targeting():
    """Block sits after the targeting gate: a process target scopes it, so a flow
    that is not the target passes even when its destination is on the block list."""
    core = BeanCore()
    core.set_target(True, {5000})           # only local port 5000 is in scope
    core.set_block(True, ip="1.2.3.4")
    rng = random.Random(1)
    targeted = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.2.3.4", remote_port=80)
    other = core.decide(100, True, 6001, 0.0, rng, remote_ip="1.2.3.4", remote_port=80)
    check("block within target: dropped", targeted.drop is True and targeted.reason == "block")
    check("block outside target: passed untouched", other.drop is False)


def test_block_inactive_passes_everything():
    core = BeanCore()
    core.set_block(False)
    rng = random.Random(1)
    d = core.decide(100, True, 5000, 0.0, rng, remote_ip="1.2.3.4", remote_port=443)
    check("block off: nothing dropped", d.drop is False and d.reason is None)


def test_block_bad_expression_raises():
    import pytest
    core = BeanCore()
    with pytest.raises(ValueError):
        core.set_block(True, ip="999.1.1.1")
    with pytest.raises(ValueError):
        core.set_block(True, port="2000-1000")


# -- the flow table: one ceiling, guarded in ONE place ----------------------- #
# Moved here from test_audit_fixes.py (2026-08-01). The flow table had guards in
# three files because two of them are named after the EPISODE that produced them
# rather than the subject they cover, so a reader looking for "what protects the
# flow table" had to know the project's history to find them. Nothing referenced
# these four by name, so the move costs nothing.


def test_flow_tables_bounded_without_rst():
    """With RST and NAT disabled the flow tables must not grow without bound."""
    core = BeanCore()                       # rst_prob = 0, nat_timeout = 0
    rng = random.Random(1)
    for i in range(12000):                  # 12000 distinct flows
        core.decide(100, True, 1000 + i, float(i), rng,
                    remote_ip="8.8.8.8", remote_port=80, is_tcp=True)
    # the prune is throttled (runs at most every few seconds), so the table
    # may briefly exceed the threshold by one throttle window of new flows
    check("flow_last stays bounded", len(core._flow_last) <= 4100,
          f"(size={len(core._flow_last)})")


def test_flow_table_stays_bounded_under_heavy_churn():
    """Regression, twice over.

    First: the O(n) table rebuild used to run for EVERY packet, then (after the
    first fix) once every 5 s - but it was still a REBUILD, and at 3.2 million
    entries that is a 1001 ms freeze of the capture thread. It is now a generation
    swap: O(1).

    Second: the table was bounded by AGE only, so under churn it had no ceiling at
    all. It now has one, and a session that opens flows as fast as it can must not
    push past it.
    """
    from beantester.flow_table import MAX_FLOWS

    core = BeanCore()
    core.reset_buckets(0.0)
    core.set_nat(30.0)                      # the only thing that makes it track
    rng = random.Random(1)

    # 500 000 brand-new flows inside ONE simulated second. This is the case that
    # matters: the size check used to live in _prune(), which is throttled to once
    # a second, so a whole second of churn could land between two checks. Measured
    # at 150 000 flows/s the table peaked at 299 999 against a 200 000 ceiling -
    # and the old version of this test never noticed, because it only ever pushed
    # 60 000 flows through, which cannot reach the ceiling however it is enforced.
    now = 1000.0
    peak = 0
    for i in range(500_000):
        now += 0.000002                     # ~2 us apart: 500k flows in ~1 second
        core.decide(100, True, 1024 + (i % 60000), now, rng,
                    remote_ip=f"10.{i // 65536 % 256}.{i // 256 % 256}.{i % 256}",
                    remote_port=443)
        if i % 5000 == 0:
            peak = max(peak, len(core._flow_last))
    peak = max(peak, len(core._flow_last))

    check("the flows were really tracked (an empty table respects any ceiling)",
          peak > MAX_FLOWS // 4, f"(peak={peak:,})")
    check("the flow table has a ceiling and respects it EVEN inside one second",
          peak <= MAX_FLOWS, f"(peak={peak:,} vs ceiling {MAX_FLOWS:,})")
    check("and it is a FlowTable, not a bare dict that rebuilds itself",
          not isinstance(core._flow_last, dict))


@pytest.mark.clock
def test_rotation_is_o1_not_a_rebuild():
    """The whole point: no O(n) work may happen inside decide()'s lock.

    "Swap the dict instead of rebuilding it" was only *most* of the answer. Moving
    the reference is O(1), but DROPPING the last reference to a 200 000-entry dict
    is O(n) in CPython's teardown: ~7 ms here, up to 22 ms measured in the engine.
    That is still a stall in the packet path, in a tool whose entire job is to
    inject a precise amount of latency. So a retired generation is handed to the
    watchdog (``drain_retired``) and freed there.
    """
    import time

    from beantester.flow_table import FlowTable

    table = FlowTable(limit=400_000, rotate_s=1.0)
    for i in range(200_000):
        table.set((i, "1.1.1.1", 80), 1.0)

    # the ceiling rotated it on the way in, so a full generation is already retired
    t0 = time.perf_counter()
    table.maybe_rotate(10.0)
    elapsed_ms = (time.perf_counter() - t0) * 1000

    check("retiring a generation is O(1) - nothing is freed on this thread",
          elapsed_ms < 1.0,
          f"({elapsed_ms:.2f} ms - a rebuild of this table used to cost ~30 ms, "
          f"and freeing it inline cost ~7 ms)")
    check("the new generation starts empty", len(table._new) == 0)

    # and the retired dicts are waiting for whoever is not the capture thread
    retired = table.drain_retired()
    check("the retired generations are handed over, not dropped", retired,
          f"({len(retired)} generation(s))")
    check("draining twice gives nothing the second time", table.drain_retired() == [])


def test_the_size_ceiling_holds_inside_a_single_second():
    """The ceiling used to be checked only from the throttled prune (once a second),
    so a whole second of churn could land between two checks."""
    from beantester.flow_table import FlowTable

    table = FlowTable(limit=1000, rotate_s=30.0)
    peak = 0
    for i in range(50_000):                 # 50x the ceiling, no time passing at all
        table.set((i, "1.1.1.1", 80), 1.0)
        peak = max(peak, len(table))
    check("the table never passes its ceiling, whatever the clock does",
          peak <= 1000, f"(peak={peak})")


# --------------------------------------------------------------------------- #
# Asymmetry: separate values for download and upload
# --------------------------------------------------------------------------- #
def _delay(core, outbound, rng=None):
    """The delay one direction adds, with no jitter and no spike in the way."""
    rng = rng or random.Random(1)
    return core.decide(100, outbound, None, 5.0, rng).releases[0] - 5.0


def test_with_the_switch_off_both_directions_get_the_same_values():
    """Values for the upload direction are STORED but unread until the switch.

    This is what every profile, preset and repro command written before
    asymmetry existed decodes to, so it is the behaviour that must not move.
    """
    core = BeanCore()
    core.set_params(0, 0, 0, 100, 0, 0, 0)
    core.set_asymmetry(False, 0, 0, 0, 20, 0, 0, 0)     # upload values, unused
    check("download unchanged", abs(_delay(core, False) - 0.1) < 1e-9,
          f"({_delay(core, False)})")
    check("upload gets the same value, not the stored one",
          abs(_delay(core, True) - 0.1) < 1e-9, f"({_delay(core, True)})")


def test_the_switch_makes_the_two_directions_differ():
    core = BeanCore()
    core.set_params(0, 0, 0, 200, 0, 0, 0)
    core.set_asymmetry(True, 0, 0, 0, 30, 0, 0, 0)
    check("download keeps the base value", abs(_delay(core, False) - 0.2) < 1e-9,
          f"({_delay(core, False)})")
    check("upload uses its own", abs(_delay(core, True) - 0.03) < 1e-9,
          f"({_delay(core, True)})")


def test_an_upload_that_impairs_nothing_is_a_legal_link():
    """"Fast up, slow down" is the shape of most consumer links, so a row of
    zeros for the upload must be reachable - which is why the switch is stored
    rather than inferred from the values."""
    core = BeanCore()
    core.set_params(100, 0, 0, 500, 0, 0, 0)            # 100% loss downward
    core.set_asymmetry(True, 0, 0, 0, 0, 0, 0, 0)
    rng = random.Random(5)
    down = [core.decide(100, False, None, 0.0, rng).drop for _ in range(200)]
    up = [core.decide(100, True, None, 0.0, rng).drop for _ in range(200)]
    check("every download packet is dropped", all(down), f"({sum(down)}/200)")
    check("and no upload packet is", not any(up), f"({sum(up)}/200)")
    check("while the upload adds no delay", abs(_delay(core, True)) < 1e-9,
          f"({_delay(core, True)})")


def test_every_impairment_can_differ_by_direction():
    """The accounting test: each value the switch covers must actually be read
    per direction. A field wired into the registry but not into the value set
    would impair BOTH directions with the download number, and the only symptom
    would be a number quietly ignored."""
    core = BeanCore()
    core.set_params(10, 20, 30, 100, 40, 0, 0)
    core.set_spike(50, 60)
    core.set_asymmetry(True, 1, 2, 3, 4, 5, 6, 7)
    down, up = core._dir[False], core._dir[True]
    for name, expected_down, expected_up in (
            ("loss", 0.10, 0.01), ("corrupt", 0.20, 0.02), ("dup", 0.30, 0.03),
            ("latency_s", 0.100, 0.004), ("jitter_s", 0.040, 0.005),
            ("spike_prob", 0.50, 0.06), ("spike_s", 0.060, 0.007)):
        check(f"{name} is per direction",
              abs(getattr(down, name) - expected_down) < 1e-9
              and abs(getattr(up, name) - expected_up) < 1e-9,
              f"(down={getattr(down, name)}, up={getattr(up, name)})")


def test_the_same_schedule_applied_again_keeps_its_cycle():
    """External review P2-1: every "Apply changes" restarted the schedule's cycle.

    ``apply_settings`` passes the schedule on every Apply and every scenario step,
    and ``set_schedule`` restarted the cycle each time - so `10:100:100,
    10:1000:1000` under a scenario stepping every 5 s never left step 1, and the
    "link recovers" half never came. Only a CHANGED schedule starts over, the rule
    ``_recompute`` already follows for the loss chains. Through the real
    ``apply_settings``, with only the latency changing, as the report had it.
    """
    from beantester import BeanEngine, DEFAULT_SETTINGS, apply_settings
    engine = BeanEngine()
    core = engine.core
    settings = dict(DEFAULT_SETTINGS, rate_schedule="10:100:100,10:1000:1000")
    apply_settings(engine, settings)
    core._sched_start -= 12.0                     # 12 s in: the second step
    started = core._sched_start
    apply_settings(engine, dict(settings, latency=50))
    check("another setting applied: the cycle stays where it was",
          core._sched_start == started, f"({core._sched_start - started:+.3f} s)")
    before = time.monotonic()
    apply_settings(engine, dict(settings, rate_schedule="10:100:100,5:1000:1000"))
    check("a changed schedule starts over", core._sched_start >= before,
          f"({core._sched_start - before:+.3f} s)")
    # The step lengths are what tell the two schedules apart: restarting the
    # clock while keeping the old steps would pass the check above.
    check("...and the changed schedule is the one installed",
          [step[0] for step in core.schedule] == [10.0, 5.0], f"({core.schedule})")


def test_a_reset_still_running_does_not_carry_into_the_next_session():
    """External review P3-3: the reset window outlived its session.

    ``reset_buckets`` starts every other clock of a session afresh, and left the
    manual / scenario reset deadline standing - a 600 s ``reset_tcp`` or the 3 s
    button just before STOP cut the next session's connections too.
    """
    import time
    core = BeanCore()
    now = time.monotonic()
    core.reset_now(600.0, now=now)
    core.reset_buckets(now + 1.0)
    check("the next session starts with no reset running",
          core._reset_now_deadline == 0.0, f"({core._reset_now_deadline})")


def test_a_later_fragment_of_a_tcp_segment_carries_no_ports():
    """A non-first IP fragment has no transport header: its first bytes are payload.

    Up to pydivert 4.0.0 a later fragment was read as if a TCP header followed the
    IP header, so what the engine took for its ports was payload - a made-up
    connection in the table, and a port filter or a target judged on noise.
    MEASURED 2026-10-26 on both wheels with the packet built here: for payload bytes BE EF 1F 90, 4.0.0 gave TCP with ports 48879 and 8080, 4.0.1
    gives IP with none - the reading WinDivert's own filter language has. It needs
    the real pydivert, so it is skipped where pydivert is not installed.
    """
    pydivert = pytest.importorskip("pydivert")
    payload = struct.pack("!HH", 0xBEEF, 0x1F90) + bytes(28)

    def fragment(offset_units):
        ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), 0x1234, offset_units,
                         64, 6, 0, bytes([192, 0, 2, 1]), bytes([198, 51, 100, 7]))
        return pydivert.Packet(ip + payload, (1, 0), pydivert.Direction.OUTBOUND)

    # (is_out, local_port, remote_port, remote_ip, proto, is_syn, is_tcp, is_synack)
    first = BeanCore.packet_meta(fragment(0))
    later = BeanCore.packet_meta(fragment(185))
    check("the first fragment is TCP with its ports",
          (first[1], first[2], first[4]) == (48879, 8080, "TCP"), f"({first})")
    check("a later fragment is IP with no ports",
          (later[1], later[2], later[4], later[6]) == (None, None, "IP", False), f"({later})")
