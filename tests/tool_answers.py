"""Made-up answers of the network tools: what each one shows when it has worked, for the tests and for the
pictures of the window.

Made up, because a real answer shows one state, the one this computer is in right now, and carries its
addresses. A page has to be looked at in the states nobody wants to have as well: no answer, an outage, a
device that left. Addresses are from the ranges for documentation and the MAC addresses are nobody's.

A new tool gets its answers here: ``test_window_toolbox_drawn.py`` draws every one of them.
"""
import time

from beantester import makers, proxy, tcpestats
from beantester.adapters import AdapterRow, AddressRow, Reading
from beantester.gui import tool_job
from beantester.icmp import Echo
from beantester.nettools import (
    adapters,
    compare,
    devicebook,
    devices,
    diagnostics,
    loadlag,
    nat,
    ping,
    portcheck,
    portscan,
    reach,
    sockets,
    tcphealth,
    trouble,
)
from beantester.tcprow import Connection

NOW = time.mktime((2026, 12, 24, 18, 30, 0, 0, 0, -1))


def stats(*times):
    made = ping.Stats()
    for ms in times:
        reach.add(made, reach.Answer(ms))
    return made


def _ping(scenario):
    """A run of a minute. ``patchy``: a session that loses packets began in the middle of it."""
    run, session = ping.Run(ping.Target("example.com", "example.com", "192.0.2.10"), started=NOW), (1, "START", "")
    for at in range(60):
        lost = scenario == "none" or scenario == "patchy" and at % 7 in (3, 4)
        echo = Echo(11010) if lost else Echo(0, 21 + at * 7919 % 9, 57, "192.0.2.10")
        mark = session if scenario == "patchy" and at >= 30 else None
        run.add(NOW + at, echo, mark, mark)
    return run


def _nat(scenario):
    step, server = nat.Step, nat.Server
    run = nat.Run(server("stun.example.com:3478", "stun.example.com", 3478),
                  server("turn.example.com:3478", "turn.example.com", 3478), net=object())
    run.next, run.started = len(run.jobs), NOW
    if scenario == "blocked":
        run.rows = [step("public", nat.FAIL, "tools.nat.result.no_answer", nat.DETAIL_NO_STUN, (("s", "3.5"),))]
        run.rows += [step(row.test, nat.SKIPPED, row.result, "tools.nat.detail.needs_public", row.args)
                     if row.test != "turn" else step("turn", nat.FAIL, "tools.nat.result.no_answer",
                                                     "tools.nat.detail.no_answer", (*row.args, ("s", "3.5")))
                     for row in run.not_checked()]
        return run
    here = (("address", "203.0.113.7"), ("port", 50_100), ("local", "192.0.2.20"), ("local_port", 50_100))
    run.rows = [step("public", nat.OK, "tools.nat.result.address", "tools.nat.detail.port_kept", here)]
    if scenario == "stopped":
        run.stopped = True
    else:
        ends = (("first", "50100"), ("second", "50100"), ("third", "50100"), ("other", 443))
        counted = (("n", 5), ("a", 5), ("b", 5), ("of", 5))
        run.rows += [step("mapping", nat.OK, "tools.nat.result.independent", "tools.nat.detail.independent", ends),
                     step("hairpin_together", nat.OK, "tools.nat.result.works", "tools.nat.detail.hairpin_ok", counted),
                     step("hairpin_first", nat.WARN, "tools.nat.result.fails", "tools.nat.detail.hairpin_after_first",
                          counted)]
        run.rows += [step("turn", nat.OK, "tools.nat.result.answers", "tools.nat.detail.turn_answers",
                          (("transport", transport), ("port", port), ("ms", 31)))
                     for transport, port in run.transports]
    run.rows += run.not_checked()
    return run


def _portscan(scenario):
    def row(port, proto, state, last=None, code=0, reply=0):
        return portscan.Row(f"{proto}{port}", port, last or port, proto, state, code,
                            portscan.service(port, proto), reply)

    if scenario == "silent":
        rows = (row(1, "TCP", portscan.SILENT, 1024),)
    elif scenario == "stopped":
        rows = ()
    else:
        rows = (row(22, "TCP", portscan.OPEN), row(80, "TCP", portscan.OPEN), row(443, "TCP", portscan.OPEN),
                row(1, "TCP", portscan.CLOSED, 21, 10061), row(3389, "TCP", portscan.SILENT),
                row(53, "UDP", portscan.OPEN, reply=48), row(161, "UDP", portscan.UNREACHABLE, code=10051))
    plan = portscan.Plan(ping.Target("server.example.com", "server.example.com", "192.0.2.10"),
                         tuple(range(1, 1025)), ("TCP", "UDP") if scenario == "open" else ("TCP",),
                         portscan.Pace(64, 100, 1.5, False), False, scenario == "open")
    return portscan.Scan(rows, plan, 0 if scenario == "stopped" else 1024, 1024, () if scenario == "stopped" else None,
                         (), (), True, NOW, 12.4, ())


def _devices(scenario):
    net = devices.Network("Ethernet", 7, "192.0.2.20", "00-03-93-00-00-20", "192.0.2.0/24", "192.0.2.1", True)
    # (address, MAC, name in the network, ping, own name, new, here, hours since seen)
    known = [("192.0.2.1", "00-1A-2B-00-00-01", "router.example", 1, "", False, True, 0),
             ("192.0.2.14", "3C-5A-B4-00-00-14", "", 34, "TV in the living room", False, True, 0),
             ("192.0.2.20", "00-03-93-00-00-20", "desk", None, "", False, True, 0),
             ("192.0.2.31", "6E-11-22-33-44-55", "", None, "", True, True, 0),
             ("192.0.2.40", "B8-27-EB-00-00-40", "raspberrypi", 0, "", False, True, 0),
             ("192.0.2.55", "00-80-77-00-00-55", "printer", None, "", False, False, 27)]
    if scenario == "alone":
        known = [known[0], known[2]]
    names = makers.names([row[1] for row in known])
    entries, rows = [], []
    for address, mac, host, rtt, own, new, here, ago in known:
        role = {"192.0.2.1": devices.ROUTER, "192.0.2.20": devices.THIS}.get(address, "")
        device = devices.Device(address, mac, host, names.get(mac, ""), rtt, role)
        entries.append(devicebook.Entry(device, own, new, here, NOW - ago * 3600))
        if here:
            rows.append(device)
    scan = devices.Scan(net, 253, "", tuple(rows), NOW, 7.3, False)
    return devices_found(scan, devicebook.View(tuple(entries), scenario == "alone"))


def devices_found(scan, view):
    from beantester.window.core.toolbox.devices import Found
    return Found(scan, view)


def networks(answer):
    """Two of this computer, for the list of "Devices"."""
    return (answer.scan.network, answer.scan.network._replace(
        adapter="Wi-Fi", own="198.51.100.20", network="198.51.100.0/24", internet=False))


def _trouble(scenario):
    steady, jumpy = stats(*[4] * 30), stats(*[8, 60, 9, None, 75, 8] * 5)
    route = trouble.Route("Ethernet", 7, "192.0.2.20", "192.0.2.1", ("192.0.2.1",))
    ok, step = trouble.OK, trouble.Step
    steps = {trouble.ROUTER: step("router", ok, "192.0.2.1", 1, stats(*[1] * 30)),
             trouble.PROVIDER: step("provider", ok, "198.51.100.1", 6, steady),
             trouble.INTERNET: step("internet", ok, "1.1.1.1", 9, stats(*[9, 10] * 15)),
             trouble.NAMES: step("names", ok, "192.0.2.1", 12)}
    outages, word = (), trouble.FINE
    if scenario == "line":
        word = trouble.LINE_DOWN
        steps[trouble.PROVIDER] = step("provider", trouble.SILENT, "198.51.100.1", None, jumpy)
        steps[trouble.INTERNET] = step("internet", trouble.SILENT, "1.1.1.1", None, jumpy)
        steps[trouble.NAMES] = step("names", trouble.SILENT, "192.0.2.1")
        outages = (trouble.Outage(NOW - 5400, NOW - 5370, trouble.LINE_DOWN),
                   trouble.Outage(NOW - 2000, NOW - 1400, trouble.PROVIDER_DOWN),
                   trouble.Outage(NOW - 40, None, trouble.LINE_DOWN))
    elif scenario == "unsteady":
        word = trouble.UNSTEADY + trouble.ROUTER
        steps[trouble.ROUTER] = step("router", ok, "192.0.2.1", 60, jumpy)
        steps[trouble.PROVIDER] = step("provider", ok, "198.51.100.1", 64, jumpy)
        steps[trouble.INTERNET] = step("internet", ok, "1.1.1.1", 70, jumpy)
    elif scenario == "off":
        word, steps = trouble.NO_ADAPTER, {trouble.INTERNET: step("internet", trouble.SILENT, "1.1.1.1")}
        route = trouble.Route(trouble=trouble.NO_ADAPTER)
    first = step("computer", trouble.SILENT if route.trouble else ok, route.own)
    return trouble.Look(route, (first, *steps.values()), word, outages, trouble.Forgotten(), 412, NOW - 7200, NOW, False)


def _loadlag(scenario):
    quiet, loaded = stats(*[9, 10, 11, 10] * 10), stats(*[150, 210, 180, None] * 15)
    if scenario == "good":
        loaded = stats(*[14, 16, 15, 14] * 15)
    if scenario == "cut":
        loaded = stats(*[None] * 60)
    if scenario == "no_load":
        loaded = stats()
    slow, fast = loadlag.Speed(120_000, 40_000), loadlag.Speed(287_000_000, 5_100_000)
    return loadlag.Result("1.1.1.1", quiet, loaded, slow, loadlag.Speed() if scenario == "no_load" else fast,
                          False, NOW, False)


def _compare(scenario):
    def row(typed, address, numbers, how=reach.PING, port=0, problem=()):
        place = reach.parse(typed)
        return compare.Row(place._replace(target=place.target._replace(address=address)), stats(*numbers), how,
                           port, problem)

    rows = [row("eu-west.example.com", "192.0.2.10", [28, 29, 28, 30] * 5),
            row("eu-north.example.com", "192.0.2.11", [33, 35, 34, 33] * 5, reach.TCP, 443),
            row("eu-central.example.com", "192.0.2.12", [18, 60, None, 22] * 5),
            row("us-east.example.com", "198.51.100.7", [112, 113, 112, 115] * 5),
            row("gone.example.com", "198.51.100.8", [None] * 20, ""),
            row("tpyo.example.com", "", [], "", 0, ("tools.ping.refused.not_found", {"name": "tpyo.example.com"}))]
    if scenario == "none":
        rows = rows[4:]
    return compare.Comparison(compare.best_first(rows), 20, NOW, 10.1, False)


# (protocol, own address, port, other address, port, state, PID, program, service), as the system lists them
SOCKETS = (("TCP", "0.0.0.0", 8080, "", None, "LISTEN", 5120, "node.exe", ""),  # noqa: S104 - a row, nothing listens
           ("TCP", "127.0.0.1", 5432, "", None, "LISTEN", 3980, "postgres.exe", ""),
           ("TCP", "192.0.2.20", 50_100, "192.0.2.10", 443, "ESTABLISHED", 4312, "chrome.exe", ""),
           ("TCP", "192.0.2.20", 50_101, "198.51.100.7", 22, "ESTABLISHED", 9120, "backup.exe", ""),
           ("TCP", "192.0.2.20", 50_102, "192.0.2.12", 27015, "TIME_WAIT", 0, "", ""),
           ("UDP", "0.0.0.0", 5353, "", None, "", 1880, "svchost.exe", "Dnscache"),  # noqa: S104
           ("UDP", "2001:db8:abcd:12:5054:ff:fe12:3456", 51_820, "", None, "", None, "", ""))


def _sockets(scenario):
    made = [sockets.Socket(f"key{at}", proto, 6 if ":" in ip else 4, ip, port, other, far, state, pid, name,
                           created=NOW - 40 * at, service=service)
            for at, (proto, ip, port, other, far, state, pid, name, service) in enumerate(SOCKETS)]
    show, closed = sockets.ALL, ()
    if scenario == "changed":
        show = sockets.SINCE_MARK
        closed = (made[3]._replace(change=sockets.CLOSED, at=NOW - 20),)
        made[2:4] = [made[2]._replace(change=sockets.NEW, at=NOW - 5)]
    before = frozenset(one.key for one in made if not one.change)
    carry = sockets.Carry({}, 0.0, {}, {}, (), sockets.Mark(NOW - 60, before, closed, asked=True))
    found = sockets.Snapshot(() if scenario == "none" else tuple(made), ("tcp/v6",) if scenario == "changed" else (),
                             NOW, 14, carry)
    return sockets.table(found, "", *sockets.DEFAULT_SORT, show=show)


def _tcphealth(_scenario):
    """Three connections after a minute: a steady one, one that loses packets, one that has ended."""
    watched = tcphealth.Watchlist()
    base = tcpestats.Sample(28, 27, 26, 41, 3, 300, 0, 0, 0, 0, 1460, 12_000, 480_000, 40)
    for at, (process, pid, ip, port, rtt, lost, end) in enumerate((
            ("chrome.exe", 4312, "192.0.2.10", 443, 28, 0, ""), ("backup.exe", 9120, "198.51.100.7", 22, 140, 2920, ""),
            ("game.exe", 7788, "192.0.2.12", 27015, 61, 0, tcpestats.ENDED))):
        connection = Connection("192.0.2.20", 50_100 + at, ip, port)
        watch = tcphealth.Watch(connection, process, pid, NOW - 60)
        for second in range(60):
            jump = (second * 7919) % 11 - 5
            watch.take(tcpestats.Reading(tcpestats.OK, base._replace(
                smoothed_rtt=rtt + jump // 3, sample_rtt=rtt + jump * (6 if lost else 1), min_rtt=rtt - 5,
                max_rtt=rtt + 40, resent_bytes=lost * (second // 10), bytes_out=12_000 + 900 * second + lost * (second // 10),
                rtt_samples=40 + second)), NOW - 60 + second)
        if end:
            watch.take(tcpestats.Reading(end), NOW)
        watched.watches[watch.key] = watch
    watched.read_at = NOW
    return watched


def _portcheck(scenario):
    def row(port, proto, family, verdict, owners=(), listens=(), last=None, code=0):
        return portcheck.Row(f"{proto}{family}{port}", port, last or port, proto, family, verdict, code, owners, listens)

    free = [row(8080, proto, family, portcheck.FREE) for proto in portcheck.PROTOCOLS for family in portcheck.FAMILIES]
    if scenario == "free":
        rows, asked = free, "8080"
    elif scenario == "held":
        rows, asked = [row(8080, "TCP", 4, portcheck.IN_USE, ((5120, "node.exe"),), ("0.0.0.0",), code=10048),  # noqa: S104
                       *free[1:]], "8080"
    else:
        rows, asked = [row(80, "TCP", 4, portcheck.IN_USE, ((4, "System"),), ("192.0.2.20", "127.0.0.1"), code=10048),
                       row(5000, "TCP", 4, portcheck.RESERVED, last=5099, code=10013),
                       row(5432, "TCP", 6, portcheck.UNREAD, code=10048),
                       row(6000, "UDP", 4, portcheck.FAILED, code=10055),
                       row(6001, "TCP", 4, portcheck.CLOSING, code=10048),
                       row(9000, "TCP", 4, portcheck.FREE, last=9100)], "80, 5000-5099, 5432, 6000, 6001, 9000-9100"
    return portcheck.Check(tuple(rows), asked, portcheck.PROTOCOLS, portcheck.FAMILIES, scenario == "many", (), NOW, 48,
                           (("TCP", 6),) if scenario == "many" else (), 4, 4,
                           names={"192.0.2.20": (0, "Ethernet")})


def _adapters(scenario):
    def row(key, index, kind, status, name, about, *addresses, **more):
        fields = {"key": key, "if_index": index, "ipv6_index": index, "name": name, "description": about, "kind": kind,
                  "status": status, "mac": f"00-03-93-00-00-{index:02d}", "mtu": 1500, "receive_bps": 1_000_000_000,
                  "transmit_bps": 1_000_000_000, "dhcp": True, "dhcp_server": "192.0.2.1", "addresses": addresses,
                  "gateways": ("192.0.2.1",), "dns_servers": ("192.0.2.1", "1.1.1.1"), "dns_suffix": "home.example",
                  "ipv4_metric": 25, "ipv6_metric": 25}
        return AdapterRow(**{**fields, **more})

    six = AddressRow("fe80::2c1a:9bff:fe33:7f10%7", 6, 64, 2, 4, 4)
    rows = (row("eth", 7, 6, 1, "Ethernet", "Example Gigabit Network Connection", AddressRow("192.0.2.20", 4, 24, 3, 3, 4),
                six),
            row("wifi", 12, 71, 2, "Wi-Fi", "Example Wireless Adapter", receive_bps=None, transmit_bps=None, gateways=(),
                dns_servers=()),
            row("vpn", 30, 131, 1, "vEthernet (A long name that somebody gave to a virtual switch)", "Example VPN",
                AddressRow("198.51.100.20", 4, 32, 1, 1, 2), gateways=(), mac=""))
    off = scenario == "off"
    ranked = adapters.rank(Reading(rows, {4: 0, 6: 0} if off else {4: 7, 6: 0}))
    user = proxy.UserProxy(True, "", "" if off else "proxy.example.com:3128", "localhost;*.example.com")
    from beantester.window.core.toolbox.adapters import Read
    return Read(adapters.Snapshot(tuple(ranked), NOW, 3, 1),
                proxy.Reading(user, "", proxy.MachineProxy("", ""), "", (), ""))


def _diagnostics(scenario):
    check, ok, warn, fail = diagnostics.Check, diagnostics.OK, diagnostics.WARN, diagnostics.FAIL
    checks = [check("platform", ok, "Windows-11-10.0.26100-SP0"), check("python", ok, "3.15.3 (64-bit)"),
              check("clock", ok, "perf_counter, steps of 0.0001 ms"), check("administrator", ok, "elevated"),
              check("windivert driver", ok, "not loaded"), check("temp leftovers", ok, "none")]
    if scenario == "bad":
        checks[3] = check("administrator", fail, "not elevated - a real capture needs administrator rights")
        checks[4] = check("windivert driver", warn, "WinDivert1.4 is loaded by another program: " + "a long reason " * 12)
    from beantester.window.core.toolbox.diagnostics import Looked
    return Looked(diagnostics.Diagnosis(scenario != "bad", tuple(checks), "/data/BeanNetworkTester"),
                  ("the driver was asked to stop",) if scenario == "bad" else ())


def _exprtest(scenario):
    """What stands in its fields: the tool answers by itself."""
    return {"match": {"field": "dst_port", "expression": "80, 443, 9000-9100, !9050", "value": "9010"},
            "no_match": {"field": "target", "expression": "chrome, !chromedriver", "process": "chromedriver.exe"},
            "wrong": {"field": "dst_ip", "expression": "192.0.2.0/99", "value": "192.0.2.1"}}[scenario]


ANSWERS = {"ping": (_ping, ("all", "patchy", "none")), "nat": (_nat, ("open", "blocked", "stopped")),
           "portscan": (_portscan, ("open", "silent", "stopped")), "devices": (_devices, ("home", "alone")),
           "trouble": (_trouble, ("fine", "line", "unsteady", "off")),
           "loadlag": (_loadlag, ("bad", "good", "cut", "no_load")), "compare": (_compare, ("best", "none")),
           "sockets": (_sockets, ("all", "changed", "none")), "tcphealth": (_tcphealth, ("watched",)),
           "portcheck": (_portcheck, ("free", "held", "many")), "adapters": (_adapters, ("home", "off")),
           "exprtest": (_exprtest, ("match", "no_match", "wrong")), "diagnostics": (_diagnostics, ("good", "bad"))}


def made_up(tool_id, scenario):
    make, known = ANSWERS[tool_id]
    if scenario not in known:
        raise SystemExit(f"{tool_id} has no answer {scenario!r}, only: {', '.join(known)}")
    return make(scenario)


# -- into the window, as if it had just arrived --------------------------------------------------------------- #
def _arrived(state, kind, answer):
    state.job.last[kind] = tool_job.Outcome(kind, answer, "", 7300 if kind == "run" else 14, NOW)
    state.job.value[kind] = answer


def _put_ping(state, run):
    state.run = run
    state.line.clear()
    state.line.extend((at, one.echo.rtt_ms) for at, one in enumerate(run.results))


def _put_sockets(state, view):
    state.asked["show"] = view.show
    _arrived(state, "read", view)


def _put_tcphealth(state, watched):
    state.list, state.blocker = watched, ""


def _put_exprtest(state, answers):
    state.fill(**answers)
    state.go()


def _put_devices(state, answer):
    _arrived(state, "networks", networks(answer))
    _put_run(state, answer)


def _put_run(state, answer):
    """A tool with one question and one answer (``JobState``)."""
    _arrived(state, "run", answer)
    state.job.progress["run"] = state.new_progress() if state.tool.id != "nat" else answer
    state.landed(answer)


OWN = {"ping": _put_ping, "sockets": _put_sockets, "tcphealth": _put_tcphealth, "exprtest": _put_exprtest,
       "devices": _put_devices}


def put(state, scenario):
    OWN.get(state.tool.id, _put_run)(state, made_up(state.tool.id, scenario))
    state.tell()
