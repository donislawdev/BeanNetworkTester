"""Small dependency-free helpers shared across the engine, GUI and CLI.

Annotated on purpose, and one of only three modules mypy is strict about
(`[[tool.mypy.overrides]]` in pyproject.toml). The list is a ratchet: it may
grow, and `tests/test_code_shape.py` refuses to let it shrink. This module is
in it because it is pure, small and read by every layer - the cheapest place to
start, and the place where a wrong type travels furthest.
"""
import functools
import math
from typing import Any, Optional


def clamp01(x: float) -> float:
    """Clamp a number into the ``[0.0, 1.0]`` range."""
    return max(0.0, min(1.0, x))


def to_number(value: Any) -> float:
    """Lenient float conversion: ``None`` / garbage -> ``0.0``.

    A whole number too long for a float is garbage too (OverflowError, not ValueError).
    """
    try:
        return float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0


def number_string(value: Any) -> str:
    """Compact string for a number: ``5.0`` -> ``'5'``, ``2.5`` -> ``'2.5'``.

    Infinity and NaN come back as ``'inf'`` / ``'nan'`` rather than raising. This
    only DISPLAYS a number, and ``int()`` of either raised out of the preview
    strip and out of a table's row action halfway through (external review
    NOWE-3-3) - a display helper is the wrong place for input to be refused.
    """
    f = to_number(value)
    if not math.isfinite(f):
        return str(f)
    return str(int(f)) if f == int(f) else str(f)


def bytes_to_mb(n: Any) -> float:
    """Bytes -> megabytes (MB = 1024*1024 B), rounded to 2 decimals."""
    return round(to_number(n) / (1024.0 * 1024.0), 2)


# 1024-based, and spelled the way the rest of the tool already spells it ("KB",
# not "KiB"): the presets, the chart axis, the speed fields and both READMEs
# have meant 1024 B by "KB" since the first version, and one tool speaking two
# spellings of one unit is worse than either spelling on its own.
BYTE_UNITS = ("B", "KB", "MB", "GB", "TB", "PB")


def _byte_decimals(value: float, index: int) -> int:
    """How many decimals ``value`` gets in unit ``index``: three significant
    digits, except that whole bytes are never fractional."""
    if index == 0:
        return 0                        # "947 B" - a third of a byte is not a thing
    if value < 10:
        return 2
    return 1 if value < 100 else 0


def human_bytes(n: Any) -> str:
    """Bytes as a string a person reads at a glance: ``5.24 GB``, ``90 B``.

    The connection table used to render every traffic column as ``bytes / 1024``
    with one decimal, so a 5 GB flow read ``5242880.0`` - nine digits with no
    grouping - and a 40-byte ICMP row read ``0.0``, which says "nothing
    happened" on a row that exists because something did. The unit therefore
    follows the VALUE and not the column, which is also the only answer that
    serves a user whose traffic is megabytes and one whose traffic is
    kilobytes without asking either of them to set anything.

    Three significant digits keep the width constant - ``1023 MB`` is the widest
    this gets - which is what lets the column stay right-aligned and readable
    down the page. The ``avg`` column deliberately does NOT use this: a packet
    size lives between 40 and 65535 B, and ``1.43 KB`` is a worse answer there
    than ``1460``.
    """
    value = to_number(n)
    sign = "-" if value < 0 else ""
    value = abs(value)
    index = 0
    while value >= 1024.0 and index < len(BYTE_UNITS) - 1:
        value /= 1024.0
        index += 1
    # Rounding can push a value back OVER the band it was just picked for:
    # 1023.7 B rounds to "1024 B", and that unit ends at 1023.
    if (index < len(BYTE_UNITS) - 1
            and round(value, _byte_decimals(value, index)) >= 1024.0):
        value /= 1024.0
        index += 1
    return f"{sign}{value:.{_byte_decimals(value, index)}f} {BYTE_UNITS[index]}"


def nice_ceiling(v: Any) -> float:
    """Round up to a 'nice' axis value (1/2/2.5/5 x 10^k)."""
    v = to_number(v)
    if v <= 0:
        return 1.0
    exp = math.floor(math.log10(v))
    base = 10 ** exp
    for m in (1, 2, 2.5, 5, 10):
        if v <= m * base:
            return round(m * base, 6)
    return 10 * base


def canonical_ip(ip: Any) -> Optional[str]:
    """Canonical text form of an IPv4/IPv6 address, or ``None`` if invalid.

    Used to validate user-entered destination IPs and to compare them against
    packet addresses regardless of formatting (IPv6 shorthand, leading zeros).
    """
    try:
        import ipaddress
        return str(ipaddress.ip_address(str(ip).strip()))
    except (ValueError, TypeError):
        return None


def address_class(text: str) -> str:
    """``"global"``, ``"loopback"``, ``"lan"`` or ``"invalid"`` - the one reading of
    an address, for the packet predicates below and for the connections table.

    Only ``ValueError`` is caught: it is what ``ip_address`` raises for text that is
    not an address. Anything else reaches the public wrapper, whose answer for "cannot
    classify" is the same as it always was, and is not remembered.
    """
    import ipaddress
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return "invalid"
    if address.is_global:
        return "global"
    return "loopback" if address.is_loopback else "lan"


@functools.lru_cache(maxsize=4096)
def _address_class(text: str) -> str:
    """``address_class`` for PACKETS: what ``is_local_ip``, ``is_lan_ip`` and
    ``is_loopback_ip`` answer from.

    REMEMBERED, because LAN mode and "Internet only" ask it for every packet and
    ``ipaddress`` parses the text and walks its private-network list each time
    (performance review 2026-09-26, W-A2). MEASURED 2026-10-02 (CPython 3.14.7, 64
    rotating addresses): ``is_lan_ip`` 3.17 us -> 81 ns; ``decide()`` with LAN mode
    5.39 -> 2.50 us (IPv4) and 7.66 -> 2.50 us (IPv6), every decision identical. An
    address never seen before costs what it did (measured equal).

    ``lru_cache`` is the standard library's bounded memory and it fits here: a
    module function, nothing to hold on to, thread-safe, and evicting the oldest
    entry instead of clearing all of them. 4096 entries is at most ~0.5 MB.
    ``matchers._ValueMatcher`` says why a matcher, an object, keeps a dict instead.
    For the packet path ALONE: a caller that walks a whole table keeps its own memory
    (``views._network``), or it would empty this one of the addresses in use.
    """
    return address_class(text)


def is_local_ip(ip: Any) -> bool:
    """True for local addresses (RFC1918, loopback, link-local, CGNAT...).

    Public (internet) addresses return False. Missing/error = treated as local.

    🔴 This one COUNTS LOOPBACK as local; ``is_lan_ip`` below does not, and the
    difference is deliberate - see its docstring before assuming one of them is
    a typo for the other.

    Answered from ``_address_class``; the key is always plain text, so a value that
    merely compares equal to another can never borrow its answer.
    """
    if not ip:
        return True
    try:
        return _address_class(ip if ip.__class__ is str else str(ip)) != "global"
    except Exception:
        return True


def is_loopback_ip(ip: Any) -> bool:
    """True for this computer talking to itself (127.0.0.0/8, ::1).

    For a caller that SPARES loopback (NAT filtering), so an address this cannot
    read counts as loopback too: whatever cannot be classified is left alone - the
    safe direction ``is_lan_ip`` takes below, from the other side.

    Answered from ``_address_class``, like the two predicates around it.
    """
    if not ip:
        return True
    return _address_class(ip if ip.__class__ is str else str(ip)) in ("loopback", "invalid")


def is_lan_ip(ip: Any) -> bool:
    """True for the local network, with LOOPBACK carved out.

    What "Internet only" cuts (``core.decide`` step 2b). It is deliberately NOT
    the mirror of ``is_local_ip``: a machine talking to itself on 127.x is not
    "the local network" in any sense a tester means, and cutting it would take
    down local development servers and any tool using loopback for IPC - on the
    same machine the person is running this from. Owner's decision, 2026-08-19.

    Everything the other predicate calls local IS local here (RFC1918,
    link-local, CGNAT, and the TEST-NET documentation ranges, which are local
    because they are not globally routable). MEASURED, because it is the
    surprising half: IPv4 MULTICAST is NOT - ``ipaddress`` reports 224.0.0.251
    as globally routable, so mDNS and SSDP sit on the internet side of both
    switches, and LAN mode is the one that cuts them.

    Errors and missing values return False: an address this cannot classify is
    an address this must not damage, which is the same safe direction
    ``is_local_ip`` takes by answering "local" (there, "local" means "do not
    cut"; here it is "not LAN" that means it).
    """
    if not ip:
        return False
    try:
        return _address_class(ip if ip.__class__ is str else str(ip)) == "lan"
    except Exception:
        return False


# Where "the internet" is, for a route lookup. The Session panel's own address
# (``host_identity``) and the adapter the Tools tab marks as the way out
# (``adapters._Native.best_interface``) ask the routing table about the same two,
# so they can never disagree. Public DNS resolvers, never contacted. Kept here and
# not in ``adapters``: that module loads ctypes, and on Linux importing ctypes alone
# opens a library, which ``tests/test_no_telemetry.py`` sees in this function's run.
INTERNET_PROBES = {4: "8.8.8.8", 6: "2001:4860:4860::8888"}


def _route_source_ip(family: int, probe: str) -> str:
    """The local address the OS would use to reach ``probe`` - no packet is sent.

    A connected UDP socket only records a default peer, so this asks the routing
    table which interface would be picked without putting anything on the wire
    (it does not disturb capture). ``"-"`` when that family has no route (e.g. a
    box with no IPv6 connectivity).
    """
    import socket
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.connect((probe, 80))
            return sock.getsockname()[0] or "-"
    except OSError:
        return "-"


def host_identity() -> tuple[str, str, str]:
    """Hostname and this machine's private IPv4 / IPv6 addresses.

    The addresses belong to the adapter that would route to the internet, found
    via ``_route_source_ip`` (no traffic, so it never disturbs capture) - which
    also avoids ``gethostbyname(gethostname())`` handing back ``127.0.0.1`` or
    the wrong interface. Returns ``(hostname, ipv4, ipv6)``; anything
    unavailable degrades to ``"-"``.
    """
    import socket
    try:
        host = socket.gethostname() or "-"
    except OSError:
        host = "-"
    ipv4 = _route_source_ip(socket.AF_INET, INTERNET_PROBES[4])
    if ipv4 == "-":
        try:
            ipv4 = socket.gethostbyname(socket.gethostname()) or "-"
        except OSError:
            ipv4 = "-"
    ipv6 = _route_source_ip(socket.AF_INET6, INTERNET_PROBES[6])
    return host, ipv4, ipv6


# Backward-compatible alias kept for the original monolith's private name.
_num = to_number


def human_duration(seconds: Any) -> str:
    """A session length a human can read, at any length.

    It used to be ``f"{minutes}m {seconds}s"``, which is fine for the ten-minute
    runs everybody tested with and turns into ``4320m 0s`` after a long weekend -
    and long weekends are exactly what this tool gets left running over.
    """
    seconds = max(0, int(seconds or 0))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    if days:
        return f"{days}d {hours}h {minutes}m"
    if hours:
        return f"{hours}h {minutes}m {secs}s"
    return f"{minutes}m {secs}s"


def length_text(seconds: Any) -> str:
    """A length of time as a person sets one: ``30 min``, ``1 h 30 min``, ``0 s``.

    Only the parts there are, unlike ``human_duration``, and nothing is rounded away: a time
    that is not whole seconds is written in seconds. ``validators.seconds_from`` reads it back.
    """
    value = max(0.0, to_number(seconds))
    if not value.is_integer():
        return f"{number_string(value)} s"
    minutes, secs = divmod(int(value), 60)
    hours, minutes = divmod(minutes, 60)
    parts = [f"{amount} {unit}" for amount, unit in ((hours, "h"), (minutes, "min"), (secs, "s")) if amount]
    return " ".join(parts) or "0 s"


def clock_duration(seconds: Any, round_up: bool = False) -> str:
    """A running clock's face: ``4:32``, ``1:02:03`` (hours keep counting past 24).

    Unlike ``human_duration`` it keeps the same shape from one second to the next,
    which is what a number that changes every second needs. ``round_up`` is for a
    countdown: with 0.4 s left it says ``0:01``, so ``0:00`` means the time is up.
    """
    value = max(0.0, float(seconds or 0))
    whole = int(math.ceil(value)) if round_up else int(value)
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


# A cell a spreadsheet would run instead of showing. Excel and LibreOffice treat a
# cell starting with one of these as a FORMULA, and this program writes strings it
# did not choose: a process name comes from the filesystem, and `=cmd.exe` or
# `=HYPERLINK("http://...")` are legal Windows file names. A CSV and a copied table are
# made to be shared - they go into bug reports and measurements - so the person who opens
# them is usually not the person whose machine produced them. CWE-1236.
_FORMULA_LEAD = ("=", "+", "-", "@", "\t", "\r")


def formula_safe(value: Any) -> Any:
    """One data cell, with a leading apostrophe when a spreadsheet would run it.

    Only strings are touched, which is what keeps the numeric columns numeric: the
    CSV writers pass ints and floats as ints and floats, so a negative NUMBER
    never reaches this and never turns into text. Header rows are deliberately not
    passed through here either - the stats file compares the header it finds on
    disk against the one it would write, and quoting one side of that comparison
    would rotate the file on every append.
    """
    if isinstance(value, str) and value.startswith(_FORMULA_LEAD):
        return "'" + value
    return value
