"""Presentation helpers: sorting/filtering for the event and connection tables.

These run over the WHOLE model (which may hold hundreds of thousands of flows),
so they never copy a row and never materialise a derived column: the tables are
virtualised and format only what is on screen.
"""
import functools
import heapq
import ipaddress
import itertools
import re
import time
from typing import Any, Callable, Dict

from .i18n import T, event_kind_label
from .matchers import KIND_INT, KIND_IP, KIND_PROCESS, PORT_BOUNDS, parse_matcher
from .utils import address_class

PARTIAL_SORT_RATIO = 10     # use a heap only when the limit is this much smaller
# The most rows one list.sort() may take before the sort goes in chunks. Measured,
# not chosen: see _chunked_sort.
SORT_CHUNK = 16384

# -- field-qualified search ----------------------------------------------------- #
#
# The plain search matches one substring against a blob of process, protocol,
# direction, addresses and ports. That is 6 of the table's columns: a PID is on
# screen and cannot be searched for, and neither can "only the impaired rows" or
# "only rows that dropped something" - which are the questions a tester actually
# has when the table holds a hundred thousand flows.
#
# So a term may name its column: `port:443`, `ip:10.0.0.0/8`, `pid:>4000`. The
# VALUE is parsed by `matchers.py`, i.e. the same mini-language as the form fields
# (comma lists, ranges, `!`, `>` `<`, wildcards, `re:`, CIDR). Nothing new to learn
# and, more to the point, nothing new to maintain: a second syntax for the same job
# would drift from the first one on its first edit (convention 10).
#
# Bare text keeps working exactly as before, so no existing habit breaks.
#
# `kind` is what the value is parsed as; `get` pulls the comparable value off a row.
# PROCESS is the text kind here: it is the one that understands wildcards, `re:` and
# `!` on names, which is what "search a text column" means.
SEARCH_FIELDS = {
    "proc":    (KIND_PROCESS, None),        # special: matched with (pid, name)
    "pid":     (KIND_INT, lambda c, m: c.get("pid")),
    "proto":   (KIND_PROCESS, lambda c, m: c.get("proto")),
    # Its own field and NOT part of the plain-text blob: "lan" or "nat" typed as
    # plain text would start matching rows it never matched before.
    "ice":     (KIND_PROCESS, lambda c, m: c.get("ice")),
    "dir":     (KIND_PROCESS, lambda c, m: c.get("dir")),
    "ip":      (KIND_IP, lambda c, m: c.get("remote_ip")),
    "net":     (KIND_PROCESS, lambda c, m: network_of(c)),
    "port":    (KIND_INT, lambda c, m: c.get("remote_port")),
    "lport":   (KIND_INT, lambda c, m: c.get("local_port")),
    "packets": (KIND_INT, lambda c, m: c.get("packets")),
    "dropped": (KIND_INT, lambda c, m: c.get("dropped")),
    "down":    (KIND_INT, lambda c, m: c.get("sent_in")),
    "up":      (KIND_INT, lambda c, m: c.get("sent_out")),
    "bytes":   (KIND_INT, lambda c, m: c.get("sent")),
}

# The one genuine boolean on a row. It gets words rather than an expression because
# `scoped:yes` reads like a question and `scoped:1` reads like a bug report about the
# search box. "Has drops" needs no boolean of its own - that is `dropped:>0`.
BOOL_FIELDS = {"scoped"}
TRUE_WORDS = {"yes", "y", "true", "1", "tak"}
FALSE_WORDS = {"no", "n", "false", "0", "nie"}

_BOUNDS = {"port": PORT_BOUNDS, "lport": PORT_BOUNDS}


def event_cells(event):
    """The four cells an event row SHOWS: elapsed seconds, time, type, description.

    One place for both event tables (the Statistics page and the event log
    window) and for what their sort and search compare, because a table that
    sorts or finds by anything but what it shows reads as broken (external
    review, P3-34 and NOWE-6-1): the type is a code (``CHANGE``) under a
    translated label (``ZMIANA``), the description a language key under its text.
    """
    return (f"{event[0]:.1f}", event[1], event_kind_label(event[2]), T(event[3]))


# What the two text columns show for a raw value. Time is shown as stored.
_SHOWN: Dict[str, Callable[[Any], Any]] = {"type": event_kind_label, "desc": T}


def sort_events(events, sort_col="t", reverse=False):
    """Sort events (tuples: t, iso, type, description) by the chosen column.

    By what the column SHOWS (see ``event_cells``), not by the stored code or key.
    Each distinct value is translated once per sort: the log holds a few
    thousand events but a handful of types and descriptions repeat in them.
    """
    idx = {"t": 0, "time": 1, "type": 2, "desc": 3}.get(sort_col, 0)
    numeric = sort_col == "t"
    shown = _SHOWN.get(sort_col, str)
    texts = {}

    def text(v):
        if not isinstance(v, str):          # a malformed row: nothing to remember
            return str(shown(v)).lower()
        if v not in texts:
            texts[v] = str(shown(v)).lower()
        return texts[v]

    def key(e):
        v = e[idx] if len(e) > idx else ""
        if numeric:
            try:
                return float(v)
            except (TypeError, ValueError):
                return 0.0
        return text(v)

    return sorted(events, key=key, reverse=reverse)


def connection_proc(c, proc_map=None):
    """Process name for a connection row ("" when it could not be resolved)."""
    name = c.get("proc") or ""
    if not name and proc_map:
        name = proc_map.get(c.get("local_port"), "")
    return name


def avg_packet_bytes(c):
    """Mean bytes per packet for a connection row, as a rounded integer.

    Shared by the on-screen table cell and the CSV export so the two can never
    disagree: the table used to round (``f"{avg:.0f}"``) while the export floored
    (``bytes // packets``), so a flow at 767.5 B/pkt showed 768 on screen and 767
    in the file. One helper, one number.
    """
    packets = c.get("packets") or 0
    return round(c.get("bytes", 0) / max(1, packets))


def scoped_packets(c):
    """How many of a connection row's packets were in impairment scope.

    A row without the count (one made by hand, as tests do) answers from its flag:
    all of its packets or none.
    """
    n = c.get("scoped_packets")
    if n is None:
        return (c.get("packets") or 0) if c.get("scoped") else 0
    return n


def scope_share(c):
    """The share of a connection's packets that were in impairment scope, 0.0 to 1.0.

    One number for the "impaired?" cell and its sort, so the order is the order of
    what is shown. Neither 0 nor 1 when targeting left some of a flow's packets out:
    a call scope splits one flow (a call's checks and its media share a port pair),
    and a target set mid-session leaves the packets before it out.
    """
    packets = c.get("packets") or 0
    if packets <= 0:
        return 1.0 if c.get("scoped") else 0.0
    return scoped_packets(c) / packets


def share_text(share):
    """A share strictly between none and all, as the "impaired?" cell shows it.

    Whole percent rounded DOWN and never above 99: 3 999 of 4 000 packets must not
    read "100%", which says what "yes" says. Below one percent it is "<1%" rather
    than "0%", which would say what "no" says - a call's checks are well under one
    percent of its packets.
    """
    percent = share * 100.0
    if percent < 1.0:
        return "<1%"
    return f"{min(99, int(percent))}%"


def loss_share(c):
    """The share of a connection's packets that were dropped, 0.0 to 1.0."""
    return min(1.0, (c.get("dropped") or 0) / max(1, c.get("packets") or 0))


def loss_text(c):
    """The "loss[%]" cell. "0" and "100" are said only of none and of all: one packet of
    a hundred thousand must not read as nothing lost, nor all but one as everything."""
    percent = loss_share(c) * 100.0
    if percent <= 0.0:
        return "0"
    if percent < 0.1:
        return "<0.1"
    return "100" if percent >= 100.0 else f"{min(99.9, percent):.1f}"


# A connection this short has no speed worth a number: two packets a millisecond apart
# work out to megabytes a second, and a table sorted by speed would begin with them.
SPEED_LEAST_S = 0.5


def average_speed(c):
    """Delivered KB/s from a connection's first packet to its last, or ``None`` for one
    too short to say. Delivered, like "down", "up" and "total"."""
    seconds = (c.get("last") or 0.0) - (c.get("first") or 0.0)
    return None if seconds < SPEED_LEAST_S else (c.get("sent") or 0) / 1024.0 / seconds


# What kind of address a connection leads to. The words are the search's (``net:lan``)
# and stand in what a person types, so they are the same in every language; the cell has
# its own (gui/pages/conns.py). In sort order: from this computer outwards.
NETWORKS = ("pc", "lan", "multicast", "internet")
_NETWORK_ORDER = {name: place for place, name in enumerate(NETWORKS)}


def network_of(c):
    """One of ``NETWORKS`` for a connection row, "" where the address cannot be read.

    Remembered by the part of the address that settles the answer (``_neighbourhood``),
    because a sort by this column asks about every row: with 50 000 rows to as many
    addresses it took 33 times what a sort by packet size did, reading each address
    anew. And remembered HERE, not in the memory ``utils.is_lan_ip`` answers packets
    from: walking a whole table through that one would push out the addresses the
    capture thread is asking about.
    """
    ip = c.get("remote_ip")
    if not ip:
        return ""
    ip = ip if ip.__class__ is str else str(ip)
    place = _neighbourhood(ip)
    known = _KNOWN_PLACES.get(place)
    if known is None:
        known = _network(ip)
        if known:                       # text that is no address settles nothing
            if len(_KNOWN_PLACES) >= _PLACES_KEPT:
                _KNOWN_PLACES.clear()
            _KNOWN_PLACES[place] = known
    return known


_KNOWN_PLACES: Dict[str, str] = {}
_PLACES_KEPT = 70_000                   # every IPv4 /16 there is, and some room
# The /16 blocks that hold a reserved /24 (the documentation ranges and 192.0.0.0/24)
# among public ones. Every other block is one kind of address from end to end; the test
# compares the answers with ``ipaddress`` at the edges of every block it reserves.
_MIXED = frozenset({"192.0", "198.51", "203.0"})


def _neighbourhood(ip):
    """The start of an address its whole block answers for: an IPv4 /16, an IPv6 /48 of
    the public range - or the address itself where no such block is safe to name."""
    if ":" not in ip:
        first, _dot, rest = ip.partition(".")
        block = f"{first}.{rest.partition('.')[0]}"
        return ip if block in _MIXED else block
    groups = ip.split(":", 3)
    if (len(groups) == 4 and all(groups[:3]) and len(groups[0]) == 4
            and groups[0][0] == "2" and groups[0] not in ("2001", "2002")):
        return ":".join(groups[:3])
    return ip


def _network(ip):
    kind = address_class(ip)
    if kind == "invalid":
        return ""
    # ``ipaddress`` calls IPv4 multicast globally routable, so the discovery traffic
    # of printers and TVs would read "internet" while it never leaves the room.
    if kind != "loopback" and _is_multicast(ip):
        return "multicast"
    return {"loopback": "pc", "lan": "lan"}.get(kind, "internet")


def _is_multicast(ip):
    # The first two characters rule out nearly every address before it is parsed again.
    # "::" is how an IPv4 address written as IPv6 starts (::ffff:224.0.0.251).
    return ip[:2].lower() in ("22", "23", "ff", "::") and ipaddress.ip_address(ip).is_multicast


def day_or_time(at, now=None):
    """The time of day of a moment today, the date and time of an older one, and "" for
    one no calendar holds (a computer whose clock is set to nonsense).

    Remembered per second and per day, because a table writes the same few dozen moments
    again on every repaint and every notch of the wheel, and spelling them out was most
    of what writing a row cost.
    """
    try:
        return _day_or_time(int(at), _day_of(int(time.time() if now is None else now) // 60))
    except (OverflowError, OSError, ValueError):
        return ""


@functools.lru_cache(maxsize=4)
def _day_of(minute):
    """The local date a minute belongs to: a day begins on a whole minute everywhere."""
    return time.localtime(minute * 60)[:3]


@functools.lru_cache(maxsize=4096)
def _day_or_time(second, today):
    when = time.localtime(second)
    return time.strftime("%H:%M:%S" if when[:3] == today else "%Y-%m-%d %H:%M", when)


# Columns the table shows but the engine does not store: they are DERIVED from
# the raw row. They used to be materialised into a copy of every connection
# before sorting - which is fine for 400 rows and hundreds of milliseconds of
# pointless work at 200 000. Now they are computed inside the sort key, i.e.
# once per row per sort, and rendered only for the rows actually on screen.
DERIVED = {
    # down/up/kb are DELIVERED - what the application actually got, the same
    # quantity the session panel and the repro report call "Downloaded". They used
    # to be the CAPTURED bytes under those headings, which is a different number
    # whenever the tool is doing its job: measured 5 122 600 B in a row whose
    # application received 409 600 B. Captured is still here, as down_seen/up_seen.
    "down": lambda c, now: c.get("sent_in", 0) / 1024.0,
    "up": lambda c, now: c.get("sent_out", 0) / 1024.0,
    "kb": lambda c, now: c.get("sent", 0) / 1024.0,
    "down_seen": lambda c, now: c.get("bytes_in", 0) / 1024.0,
    "up_seen": lambda c, now: c.get("bytes_out", 0) / 1024.0,
    "avg": lambda c, now: c.get("bytes", 0) / max(1, c.get("packets", 0)),
    "scoped": lambda c, now: scope_share(c),
    "dur": lambda c, now: max(0.0, c.get("last", now) - c.get("first", now)),
    "idle": lambda c, now: max(0.0, now - c.get("last", now)),
    "proc": lambda c, now: str(c.get("proc") or "").lower(),
    "loss": lambda c, now: loss_share(c),
    # one too short to have a speed goes under one that delivered nothing
    "speed": lambda c, now: -1.0 if (kbps := average_speed(c)) is None else kbps,
    "net": lambda c, now: _NETWORK_ORDER.get(network_of(c), len(NETWORKS)),
}


def _connection_blob(c, proc_map=None):
    """The lowercase text a search matches against - one place, so the table filter
    and the footer totals agree on what "matches" means."""
    # `or ''` rather than a dict default: a portless row (ICMP) HAS the port keys,
    # they just hold None, so the default never fires and the blob would read
    # "8.8.8.8:none" - making every ping row a hit for the search term "none".
    return (f"{connection_proc(c, proc_map)} {c.get('proto') or ''} {c.get('dir') or ''} "
            f"{c.get('remote_ip') or ''}:{c.get('remote_port') or ''} "
            f"{c.get('local_port') or ''}").lower()


def compile_query(query, fields=None, blob=None, bools=None):
    """Turn a search string into a list of predicates, ONCE per query.

    The connection table's by default. ``fields``, ``blob`` and ``bools`` make it
    any table's: the socket table on the Tools tab (``nettools/sockets.py``) passes
    its own columns and gets the same language, the same parser and the same
    tolerance of half-typed terms - one search syntax in the window, not two
    (convention 10). ``fields`` maps a qualifier to ``(kind, getter)``, where the
    getter of ``proc`` returns ``(pid, name)``, which the process kind judges
    together; ``None`` there is the connection table's own reading of a row.

    Compiling per row would put the expression parser on the path of every one of
    a hundred thousand rows on every search, so parse here and return closures.
    The row loop then only calls them.

    🔴 The row text itself is built fresh every time and deliberately NOT cached.
    A cache was written for exactly that (``SearchIndex``, removed 2026-09-02) and
    it cannot be correct here: ``_connection_blob`` reads ``dir`` and ``proto``,
    and ``engine._log_conn`` rewrites BOTH on every packet of a flow - ``dir``
    holds the direction of the last one, so it flips continuously on anything
    two-way. A cache keyed on the process name, which is what that class was built
    around, would serve a stale direction and quietly return the wrong rows. Keyed
    on everything that moves, it missed 7 of 12 active flows per second (measured
    2026-09-02), and a miss costs more than not caching at all. See the ADR.

    A term is either ``field:value`` or bare text. Terms are ANDed, because that is
    what narrowing means and what every search box a tester has used does.

    An unparsable value is NOT an error: the box is typed into character by
    character, so `port:44` is a valid search on the way to `port:443` and half of
    `ip:10.0.` must not throw or blank the table. Such a term simply matches
    nothing until it becomes valid, and a term naming an unknown field falls back
    to plain text - `http://x` is a URL someone pasted, not a field called `http`.
    """
    fields = SEARCH_FIELDS if fields is None else fields
    blob = _connection_blob if blob is None else blob
    bools = BOOL_FIELDS if bools is None else bools
    tests = []
    for raw in str(query or "").split():
        field, sep, value = raw.partition(":")
        field = field.lower()
        if not sep or (field not in fields and field not in bools):
            text = raw.lower()
            tests.append(lambda c, m, t=text, b=blob: t in b(c, m))
            continue
        if field in bools:
            want = value.strip().lower()
            if want in TRUE_WORDS:
                tests.append(lambda c, m, k=field: bool(c.get(k)))
            elif want in FALSE_WORDS:
                tests.append(lambda c, m, k=field: not c.get(k))
            else:                                   # half-typed: match nothing yet
                tests.append(lambda c, m: False)
            continue
        kind, getter = fields[field]
        try:
            matcher = parse_matcher(value, kind, f"fields.{field}",
                                    bounds=_BOUNDS.get(field))
        except ValueError:
            tests.append(lambda c, m: False)
            continue
        if not matcher:                             # `port:` with nothing after it
            continue
        if field == "proc" and getter is not None:
            tests.append(lambda c, m, x=matcher, g=getter: x.matches(*g(c, m)))
        elif field == "proc":
            # The process kind judges (pid, name) together, exactly as the target
            # field does - so `proc:1234` and `proc:chrome` both work here for the
            # same reason they both work there.
            tests.append(lambda c, m, x=matcher: x.matches(c.get("pid"),
                                                           connection_proc(c, m)))
        elif kind == KIND_PROCESS:
            # A text column is a process matcher with no pid: the value goes in the
            # NAME position. Passing it positionally instead gives it to `pid`,
            # where a name cannot be evaluated - and an unevaluable term quietly
            # matches nothing, so `proto:tcp` found zero rows while looking correct.
            tests.append(lambda c, m, x=matcher, g=getter: x.matches(None, g(c, m)))
        else:
            tests.append(lambda c, m, x=matcher, g=getter: x.matches(g(c, m)))
    return tests


# The columns whose value a search can name, and the field that names it: what a row's
# menu offers as "Show only" and "Hide" (gui/pages/conns.py). The counters are not
# here - "only the rows with 5 242 880 bytes" is nobody's question.
TERM_FIELDS = {"proc": "proc", "pid": "pid", "proto": "proto", "ice": "ice",
               "remote_ip": "ip", "remote_port": "port", "local_port": "lport",
               "scoped": "scoped", "net": "net"}
# A name that means itself in the search language: a letter first, so it is no number,
# range, comparison or "!", and nothing after it that splits, matches or escapes.
_PLAIN_NAME = re.compile(r"[^\W\d][\w.-]*")


def term_for(c, column, hide=False, conns=(), proc_map=None):
    """The search term for "only rows with what this row has in ``column``" - or, with
    ``hide``, "all but those". ``""`` where the row has nothing there to search for.

    Made from the row's own value, not from the words in its cell, and TRIED on the row
    before it is handed out: a term that does not find the row it was made from is no
    answer. ``conns`` are the rows a name has to be told apart in - ALL of them, because a
    plain name is found inside longer ones (``host.exe`` in ``svchost.exe``), and then it is
    asked for exactly. The programs ``proc_map`` knows count too: they may be the next rows.
    """
    field = TERM_FIELDS.get(column)
    if field in BOOL_FIELDS:
        return f"{field}:{'yes' if bool(c.get(field)) != hide else 'no'}"
    if field is None:
        return ""
    kind, getter = SEARCH_FIELDS[field]

    def value_of(row):
        return connection_proc(row, proc_map) if getter is None else getter(row, proc_map)

    value = value_of(c)
    if value is None or value == "" or (field == "pid" and not value):
        return ""
    text = str(value)
    if kind == KIND_PROCESS:
        text = _told_apart(text, _names_in_use(field, value_of, conns, proc_map))
    found = compile_query(f"{field}:{text}")
    if len(found) != 1 or not found[0](c, proc_map):
        return ""
    return f"{field}:{'!' if hide else ''}{text}"


def _names_in_use(field, value_of, conns, proc_map):
    """Every name ``conns`` hold in ``field``, in small letters - and for a process also the
    programs the session knows of and no row shows yet."""
    names = {value_of(row) for row in conns}        # few names in many rows: told apart once
    if field == "proc":
        names.update((proc_map or {}).values())
    return {str(name or "").lower() for name in names}


def _told_apart(text, others):
    """``text`` as the search has to be asked for it: as it is, or exactly - when it would
    also be found inside one of the ``others``, or means something else to the search."""
    name = text.lower()
    if _PLAIN_NAME.fullmatch(text) and not any(name in other and name != other for other in others):
        return text
    return "re:^" + "".join(_exactly(ch) for ch in name) + "$"


def _exactly(ch):
    """One character inside an exact search term. A space would end the term and a comma
    would begin another value, so neither is written as it is."""
    if ch.isspace():
        return r"\s"
    return r"\," if ch == "," else re.escape(ch)


def with_term(query, term):
    """``query`` narrowed by ``term``: added once, and in place of what says the opposite -
    "only this" and "all but this" together would show nothing."""
    field, _colon, value = term.partition(":")
    against = f"{field}:{value[1:]}" if value.startswith("!") else f"{field}:!{value}"
    replaced = {_spelt(term), _spelt(against)}
    kept = [t for t in str(query or "").split() if _spelt(t) not in replaced
            and not (field in BOOL_FIELDS and t.lower().startswith(field + ":"))]
    return " ".join([*kept, term])


def _spelt(term):
    """``term`` in the one spelling the search reads it in: ``PROC:Chrome.exe`` typed by hand
    is ``proc:chrome.exe``. A regular expression keeps its letters - they mean things."""
    field, colon, value = term.partition(":")
    return field.lower() + colon + (value if "re:" in value.lower() else value.lower())


def _filter_connections(conns, query, proc_map):
    tests = compile_query(query)
    if not tests:
        return list(conns)
    return [c for c in conns if all(t(c, proc_map) for t in tests)]


def filter_connections(conns, query="", proc_map=None):
    """The rows a query selects, unsorted, as a NEW list.

    The filtering half on its own, so a caller that needs both the sorted view and
    a total over the whole match can pay for the pass once. ``filter_sort_connections``
    and ``traffic_totals`` are this plus their own half, and both keep their
    signatures - they are the surface the facade exports and the tests pin.
    """
    return _filter_connections(conns, query, proc_map)


def sum_traffic(rows):
    """Summed download / upload / total DELIVERED bytes over rows already chosen."""
    down = up = total = 0
    for c in rows:
        # DELIVERED, because the footer uses the same three words as the columns
        # above it ("down / up / total") and those are delivered now. A footer
        # summing captured under headings that mean delivered is the same mismatch
        # this split exists to remove, one row lower down.
        down += c.get("sent_in", 0)
        up += c.get("sent_out", 0)
        total += c.get("sent", 0)
    return {"down": down, "up": up, "total": total}


def traffic_totals(conns, query="", proc_map=None):
    """Summed download / upload / total BYTES over the FILTERED rows.

    Feeds the connection table's footer. It sums every matching flow, not only the
    rows that fit under the display limit, so the footer is a true total of what the
    search selects - which is exactly the number the display cap hides."""
    return sum_traffic(_filter_connections(conns, query, proc_map))


def filter_sort_connections(conns, query="", sort_col="bytes", reverse=True,
                            now=None, proc_map=None, limit=0):
    """Filter connections by text (process/IP/port/proto) and sort by a column.

    Returns the SAME row objects, filtered and ordered - no copies, so this stays
    cheap on a table that may hold hundreds of thousands of flows.

    ``limit`` (0 = none) caps the result AND is used to pick the cheaper strategy:
    a partial selection (``heapq``) beats a full sort only when the limit is small
    next to the input. Hence the ratio test rather than "always use the heap".

    Re-measured 2026-07-21 (Win11 AMD64, CPython 3.14.6, 200 000 synthetic rows with
    well-spread keys, median of 7):

    ======  ==========  ==============
    top N   nlargest    sort + slice
    ======  ==========  ==============
       400  12.6 ms     27.7 ms
     5 000  23.4 ms     26.7 ms
    50 000  130.6 ms    28.0 ms
    ======  ==========  ==============

    The crossover is what this function encodes; the absolute figures move with the
    machine and the Python build, so compare the two COLUMNS, never a number here
    against a number you measured. (A previous revision quoted 28/107 and 371/123 ms
    with no conditions attached - same shape, roughly 2-4x slower hardware. Beware
    also of benchmarking this with keys drawn from a tiny range: Timsort exploits
    the resulting runs and the sort column comes out artificially fast.)
    """
    return sort_connections(_filter_connections(conns, query, proc_map),
                            sort_col, reverse, now, limit)


def sort_connections(out, sort_col="bytes", reverse=True, now=None, limit=0):
    """The sorting half of :func:`filter_sort_connections`, on rows already chosen.

    🔴 MAY REORDER ``out`` IN PLACE. That is deliberate and it is what makes the
    split worth making: the caller that needs both a sorted view and a total over
    the whole match hands the same list to this and to ``sum_traffic``, and pays
    for neither a second filtering pass nor a second copy of two hundred thousand
    rows. Order does not matter to a sum. Every caller today owns the list it
    passes, because it came out of ``filter_connections``.

    See ``filter_sort_connections`` above for what ``limit`` buys and the
    measurement behind the crossover. A full sort of more than ``2 * SORT_CHUNK``
    rows goes in chunks (``_chunked_sort``) and leaves ``out`` as it was.
    """
    numeric = sort_col in ("remote_port", "local_port", "packets", "bytes",
                           "bytes_in", "bytes_out", "sent", "sent_in", "sent_out",
                           "down", "up", "kb", "down_seen", "up_seen", "avg",
                           "dropped", "pid", "dur", "idle", "first", "last")
    derived = DERIVED.get(sort_col)
    clock = now if now is not None else 0.0

    def key(c):
        if derived is not None:
            return derived(c, clock)
        v = c.get(sort_col, "")
        if numeric:
            try:
                return float(v)
            except (TypeError, ValueError):
                return 0.0
        return str(v).lower()

    if limit and limit * PARTIAL_SORT_RATIO <= len(out):
        picker = heapq.nlargest if reverse else heapq.nsmallest
        return picker(limit, out, key=key)
    if len(out) > 2 * SORT_CHUNK:
        return _chunked_sort(out, key, reverse, limit)
    out.sort(key=key, reverse=reverse)
    return out[:limit] if limit else out


def _chunked_sort(out, key, reverse, limit):
    """``sorted(out, key=key, reverse=reverse)[:limit]``, without one long sort.

    The comparison phase of ``list.sort`` is C that never lets go of the
    interpreter lock, and this runs on a worker beside the CAPTURE thread: at
    200 000 rows one sort held the lock for 28-33 ms, so packets waiting out a
    precise delay waited that much longer, once per table rebuild (performance
    review W-C1, owner decision D-4). Sorted ``SORT_CHUNK`` rows at a time and
    merged by ``heapq.merge`` - a Python generator, so the lock changes hands
    between rows - the longest hold measured 1.9-4.4 ms. The price is the
    worker's time: 114 -> 138 ms at the default 50 000-row limit, 2.1x with no
    limit (2026-10-03, CPython 3.14.7, paired runs).

    The ORDER is identical, ties included, and that rests on two facts the tests
    pin: ``list.sort`` is stable in both directions, and on a tie ``heapq.merge``
    hands out the earlier chunk first (its heap entries carry the chunk's index,
    negated with ``reverse`` - CPython since 3.5). Each chunk is a contiguous
    slice in the original order, so an earlier chunk holds the earlier rows.
    """
    parts = []
    for start in range(0, len(out), SORT_CHUNK):
        part = out[start:start + SORT_CHUNK]
        part.sort(key=key, reverse=reverse)
        parts.append(part)
    merged = heapq.merge(*parts, key=key, reverse=reverse)
    return list(itertools.islice(merged, limit or None))
