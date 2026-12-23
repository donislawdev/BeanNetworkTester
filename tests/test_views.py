"""Table presentation helpers (``beantester/views.py``).

``test_summary_repro_views.py`` already covers the basic ``filter_sort_connections``
and ``sort_events`` paths. This file targets the parts that stay dark there and
that carry real risk:

* the **limit / partial-sort** branch (convention 24): when a row cap is small
  next to the input, the code switches from a full sort to a heap. The switch
  must never change the RESULT, only the cost - a silent divergence here would
  mis-order the connection table on exactly the large tables the optimisation
  exists for.
* the **derived columns** (kb / dur / idle) computed inside the sort key.
* the **split** between filtering, sorting and totalling: one pass has to answer
  what two used to, without changing a row or an order.
"""
import pytest

from beantester.views import (DERIVED, avg_packet_bytes, connection_proc,
                              filter_sort_connections, traffic_totals)
from fakes import check


def test_avg_packet_bytes_rounds_like_the_table():
    """The table cell and the CSV export must show the same mean bytes/packet.

    The table rounded (`f"{avg:.0f}"`) while the export floored (`bytes //
    packets`), so a flow at 767.5 B/pkt read 768 on screen and 767 in the file.
    Both now go through this one helper, which rounds.
    """
    check("avg: rounds to nearest (the number the table shows)",
          avg_packet_bytes({"bytes": 3070, "packets": 4}) == 768)   # 767.5 -> 768
    check("avg: exact division is unchanged",
          avg_packet_bytes({"bytes": 3072, "packets": 4}) == 768)
    check("avg: zero packets does not divide by zero",
          avg_packet_bytes({"bytes": 500, "packets": 0}) == 500)
    check("avg: missing fields count as zero", avg_packet_bytes({}) == 0)


def _conn(port, ip, proc, bin_, bout, packets=1, proto="TCP",
          sent_in=None, sent_out=None):
    """One connection row.

    ``bytes_*`` are CAPTURED and ``sent_*`` are DELIVERED. They default to equal,
    i.e. an undisturbed flow - which is what every test that does not say
    otherwise means by "a connection with this much traffic".
    """
    sent_in = bin_ if sent_in is None else sent_in
    sent_out = bout if sent_out is None else sent_out
    return dict(local_port=port, remote_ip=ip, remote_port=443, proto=proto,
                packets=packets, bytes=bin_ + bout, bytes_in=bin_, bytes_out=bout,
                sent=sent_in + sent_out, sent_in=sent_in, sent_out=sent_out,
                dir="out", proc=proc)


def test_traffic_totals_sum_filtered_bytes():
    conns = [_conn(1, "1.1.1.1", "chrome.exe", 2048, 1024),
             _conn(2, "8.8.8.8", "chrome.exe", 100, 500),
             _conn(3, "9.9.9.9", "svchost.exe", 4096, 0)]
    t = traffic_totals(conns)
    check("totals: download summed", t["down"] == 2048 + 100 + 4096, f"({t})")
    check("totals: upload summed", t["up"] == 1024 + 500 + 0, f"({t})")
    check("totals: total summed", t["total"] == t["down"] + t["up"], f"({t})")
    # the footer sum honours the search, exactly like the table it sits under
    only = traffic_totals(conns, "chrome")
    check("totals: search narrows the sum", only["down"] == 2148 and only["up"] == 1524,
          f"({only})")


def test_sort_by_every_new_numeric_column():
    """down/up are DERIVED (KB), dropped/pid are plain numeric fields - every one
    must actually order the table, or a header click would silently do nothing."""
    a = _conn(1, "1.1.1.1", "x", 800, 200)     # more download
    a["dropped"], a["pid"] = 5, 100
    b = _conn(2, "2.2.2.2", "y", 100, 900)      # more upload
    b["dropped"], b["pid"] = 1, 200

    def top(col):
        return filter_sort_connections([b, a], sort_col=col, reverse=True)[0]["local_port"]

    check("sort by down: most-downloaded first", top("down") == 1, f"({top('down')})")
    check("sort by up: most-uploaded first", top("up") == 2, f"({top('up')})")
    check("sort by down seen: most-captured first", top("down_seen") == 1,
          f"({top('down_seen')})")
    check("sort by up seen: most-captured first", top("up_seen") == 2,
          f"({top('up_seen')})")
    check("sort by dropped: most-dropped first", top("dropped") == 1, f"({top('dropped')})")
    check("sort by pid: highest pid first", top("pid") == 2, f"({top('pid')})")


def test_delivered_and_captured_are_different_columns():
    """The whole point of the split: an impaired flow shows the two apart, and
    the delivered pair is the one the footer and the session panel agree with.

    Measured before the split: a row read bytes_in = 5 122 600 B under a heading
    the session panel used for delivered, while the application received 409 600 B.
    """
    hurt = _conn(1, "1.1.1.1", "chrome.exe", 5_122_600, 0, sent_in=409_600, sent_out=0)
    clean = _conn(2, "2.2.2.2", "svchost.exe", 1000, 500)

    down = {c["local_port"]: c for c in filter_sort_connections([hurt, clean])}
    check("split: captured is what the flow offered",
          down[1]["bytes_in"] == 5_122_600)
    check("split: delivered is what it got", down[1]["sent_in"] == 409_600)
    check("split: an undisturbed flow has them equal",
          down[2]["sent_in"] == down[2]["bytes_in"] == 1000)

    totals = traffic_totals([hurt, clean])
    check("split: the footer sums DELIVERED, like the columns above it",
          totals["down"] == 409_600 + 1000, f"({totals})")

    # the cells themselves, not just their order: sorting alone cannot tell the
    # two apart when one row happens to lead on both (it did not, and the mutant
    # that put captured back under "down" went unnoticed until this was added)
    check("split: the down column reads DELIVERED",
          DERIVED["down"](hurt, 0.0) == 409_600 / 1024.0,
          f"({DERIVED['down'](hurt, 0.0)})")
    check("split: the down seen column reads CAPTURED",
          DERIVED["down_seen"](hurt, 0.0) == 5_122_600 / 1024.0,
          f"({DERIVED['down_seen'](hurt, 0.0)})")

    # and they order the table independently: this pair leads on opposite columns
    starved = _conn(3, "3.3.3.3", "a", 9_000, 0, sent_in=10)      # huge offer, nothing through
    modest = _conn(4, "4.4.4.4", "b", 1_000, 0, sent_in=1_000)    # small offer, all through
    by_down = [c["local_port"] for c in
               filter_sort_connections([starved, modest], sort_col="down", reverse=True)]
    by_seen = [c["local_port"] for c in
               filter_sort_connections([starved, modest], sort_col="down_seen", reverse=True)]
    check("split: delivered ranks the flow that actually got its data first",
          by_down[0] == 4, f"({by_down})")
    check("split: captured ranks the flow that offered the most first",
          by_seen[0] == 3, f"({by_seen})")


def test_derived_avg_and_scoped():
    a = _conn(1, "1.1.1.1", "x", 900, 100, packets=4)     # 1000 bytes / 4 packets
    a["scoped"] = True
    b = _conn(2, "2.2.2.2", "y", 300, 0, packets=3)        # 300 / 3
    b["scoped"] = False
    by_avg = filter_sort_connections([a, b], sort_col="avg", reverse=True)
    check("avg: sorts by mean packet size (250 > 100)",
          by_avg[0]["local_port"] == 1, f"({[c['local_port'] for c in by_avg]})")
    by_scope = filter_sort_connections([b, a], sort_col="scoped", reverse=True)
    check("scoped: in-scope rows sort first when reversed",
          by_scope[0]["local_port"] == 1, f"({[c['local_port'] for c in by_scope]})")


def make_conns(n):
    """n connection rows with strictly increasing, distinct sortable fields."""
    return [{
        "bytes": i * 1000, "sent": i * 1000, "packets": i,
        "remote_ip": f"10.0.0.{i % 256}",
        "remote_port": 1000 + i, "local_port": 40000 + i, "proto": "TCP",
        "dir": "out", "first": float(i), "last": float(i) + 5.0, "proc": "",
    } for i in range(n)]


# --- limit / heap-vs-sort must agree with the full sort ---------------------- #
def test_small_limit_uses_the_heap_but_matches_a_full_sort_descending():
    conns = make_conns(500)                 # 500 rows
    limit = 10                              # 10 * 10 <= 500 -> heap path taken
    heaped = filter_sort_connections(conns, sort_col="bytes", reverse=True, limit=limit)
    full = filter_sort_connections(conns, sort_col="bytes", reverse=True)[:limit]
    check("heap path returns the requested count", len(heaped) == limit, f"({len(heaped)})")
    check("heap top-N equals full-sort top-N (desc)",
          [c["bytes"] for c in heaped] == [c["bytes"] for c in full])


def test_small_limit_matches_a_full_sort_ascending():
    conns = make_conns(500)
    limit = 10
    heaped = filter_sort_connections(conns, sort_col="bytes", reverse=False, limit=limit)
    full = filter_sort_connections(conns, sort_col="bytes", reverse=False)[:limit]
    check("heap bottom-N equals full-sort bottom-N (asc)",
          [c["bytes"] for c in heaped] == [c["bytes"] for c in full])


def test_large_limit_stays_on_the_full_sort_path():
    conns = make_conns(200)
    limit = 100                             # 100 * 10 > 200 -> full sort, then [:limit]
    out = filter_sort_connections(conns, sort_col="bytes", reverse=True, limit=limit)
    expected = sorted((c["bytes"] for c in conns), reverse=True)[:limit]
    check("large limit still caps the result", len(out) == limit, f"({len(out)})")
    check("large-limit result is correctly ordered",
          [c["bytes"] for c in out] == expected)


def test_limit_zero_returns_everything():
    conns = make_conns(50)
    out = filter_sort_connections(conns, sort_col="bytes", reverse=True, limit=0)
    check("limit=0 means no cap", len(out) == 50, f"({len(out)})")


# --- derived columns --------------------------------------------------------- #
def test_sort_by_derived_kb_matches_bytes_order():
    conns = make_conns(20)
    out = filter_sort_connections(conns, sort_col="kb", reverse=True, limit=0)
    check("kb sorts by delivered/1024, i.e. by the delivered total",
          [c["sent"] for c in out] == sorted((c["sent"] for c in conns), reverse=True))


def test_sort_by_derived_idle_uses_now():
    # idle = now - last; larger 'last' -> smaller idle. With now fixed, the row
    # with the largest 'last' must be the least idle.
    conns = make_conns(20)
    now = 100.0
    out = filter_sort_connections(conns, sort_col="idle", reverse=False, now=now, limit=0)
    idles = [now - c["last"] for c in out]
    check("idle ascending is actually ascending", idles == sorted(idles), f"({idles[:3]})")


def test_sort_by_derived_dur():
    conns = make_conns(10)
    conns[3]["last"] = conns[3]["first"] + 999.0      # one very long-lived flow
    out = filter_sort_connections(conns, sort_col="dur", reverse=True, limit=0)
    check("longest-lived flow sorts first by duration",
          out[0]["last"] - out[0]["first"] == 999.0)


# --- text filter + proc_map fallback ---------------------------------------- #
def test_filter_matches_across_columns():
    conns = make_conns(30)
    out = filter_sort_connections(conns, query="10.0.0.5", limit=0)
    check("query matches the remote ip column",
          all("10.0.0.5" in c["remote_ip"] for c in out) and out)


def test_connection_proc_falls_back_to_proc_map():
    row = {"local_port": 40001, "proc": ""}
    check("proc resolved from the port map when the row has none",
          connection_proc(row, {40001: "chrome.exe"}) == "chrome.exe")
    check("an explicit proc on the row wins",
          connection_proc({"local_port": 40001, "proc": "firefox.exe"},
                          {40001: "chrome.exe"}) == "firefox.exe")


# --- field-qualified search --------------------------------------------------- #
def _search_rows():
    return [
        {"proc": "chrome.exe", "pid": 100, "proto": "TCP", "dir": "out",
         "remote_ip": "8.8.8.8", "remote_port": 53, "local_port": 50001,
         "packets": 10, "dropped": 0, "scoped": True,
         "sent": 900, "sent_in": 500, "sent_out": 400},
        {"proc": "chrome.exe", "pid": 100, "proto": "UDP", "dir": "out",
         "remote_ip": "10.1.2.3", "remote_port": 443, "local_port": 50002,
         "packets": 99, "dropped": 5, "scoped": False,
         "sent": 10, "sent_in": 5, "sent_out": 5},
        {"proc": "msedge.exe", "pid": 900, "proto": "TCP", "dir": "in",
         "remote_ip": "192.168.0.9", "remote_port": 8080, "local_port": 50003,
         "packets": 1, "dropped": 0, "scoped": False,
         "sent": 1, "sent_in": 1, "sent_out": 0},
    ]


def _found(query):
    from beantester.views import _filter_connections
    return [f"{r['proc']}:{r['remote_port']}"
            for r in _filter_connections(_search_rows(), query, None)]


def test_plain_text_search_still_works_exactly_as_before():
    """The old behaviour is the default, so no existing habit breaks."""
    check("empty query returns everything", len(_found("")) == 3)
    check("a bare word still matches the blob", _found("chrome") ==
          ["chrome.exe:53", "chrome.exe:443"], f"({_found('chrome')})")
    check("a bare word that matches nothing returns nothing", _found("zzz") == [])


def test_a_term_can_name_its_column():
    """The point of the feature: 6 of 17 columns used to be searchable at all.

    A PID is on screen and could not be searched for, and neither could "only the
    rows this session impaired" - which is the question a tester has when the
    table holds a hundred thousand flows.
    """
    check("port", _found("port:443") == ["chrome.exe:443"])
    check("pid, which plain text cannot reach", _found("pid:>500") == ["msedge.exe:8080"])
    check("scoped, which plain text cannot reach", _found("scoped:yes") == ["chrome.exe:53"])
    check("dropped with a comparison", _found("dropped:>0") == ["chrome.exe:443"])
    check("a text column", _found("dir:in") == ["msedge.exe:8080"])


def test_the_values_use_the_expression_language_the_form_fields_use():
    """Comma lists, ranges, negation and CIDR - not a second syntax of our own."""
    check("a comma list", _found("port:53,8080") == ["chrome.exe:53", "msedge.exe:8080"])
    check("a range", _found("port:8000-8100") == ["msedge.exe:8080"])
    check("CIDR", _found("ip:10.0.0.0/8") == ["chrome.exe:443"])
    check("negation with a wildcard",
          _found("ip:!192.168.*") == ["chrome.exe:53", "chrome.exe:443"])
    check("a process term takes a PID too, exactly like the target field",
          _found("proc:100") == ["chrome.exe:53", "chrome.exe:443"])


def test_a_text_column_is_matched_case_insensitively():
    """`proto:tcp` must find rows holding "TCP".

    This failed in the first implementation, and silently: a process matcher
    judges (pid, name), so passing the value positionally handed it to `pid`,
    where a name cannot be evaluated - and an unevaluable term matches nothing.
    The search looked like it worked and found zero rows.
    """
    check("lowercase query, uppercase data",
          _found("proto:tcp") == ["chrome.exe:53", "msedge.exe:8080"])
    check("uppercase query, uppercase data",
          _found("proto:TCP") == ["chrome.exe:53", "msedge.exe:8080"])
    check("the field name itself is case-insensitive",
          _found("PROC:CHROME") == ["chrome.exe:53", "chrome.exe:443"])
    check("negation on a text column",
          _found("proto:!udp") == ["chrome.exe:53", "msedge.exe:8080"])


def test_several_terms_narrow_together():
    check("two columns", _found("proc:chrome port:443") == ["chrome.exe:443"])
    check("a column and plain text", _found("chrome port:53") == ["chrome.exe:53"])
    check("three terms", _found("scoped:no dropped:>0") == ["chrome.exe:443"])


def test_a_half_typed_query_finds_nothing_instead_of_throwing():
    """The box is typed into character by character.

    `port:44` on the way to `port:443` and half of `ip:10.0.` must not raise and
    must not blank the table with a traceback in the crash log. An unknown field
    is not an error either: `http://x` is a URL someone pasted, not a field.
    """
    check("an incomplete port matches nothing", _found("port:44") == [])
    check("an incomplete address matches nothing", _found("ip:10.0.") == [])
    check("an unparsable value matches nothing", _found("port:!!!") == [])
    check("an unknown field falls back to plain text", _found("nosuchfield:x") == [])
    check("a pasted URL does not explode", _found("http://8.8.8.8") == [])
    # A lone colon is plain text, so it matches every row whose blob contains one -
    # which is all of them, since the blob joins an address to its port. Keeping
    # everything visible is the right answer while someone is halfway through
    # typing `port:`: blanking the table on the way to a valid query reads as a
    # bug. Asserted as it BEHAVES rather than as first expected.
    check("a lone colon is plain text and keeps the table populated",
          len(_found(":")) == 3, f"({_found(':')})")


def test_the_query_is_compiled_once_not_per_row():
    """Parsing per row would put the expression parser on the path of every one of
    a hundred thousand rows on every keystroke."""
    from beantester.views import compile_query
    tests = compile_query("proc:chrome port:443 dropped:>0")
    check("one predicate per term", len(tests) == 3, f"({len(tests)})")
    check("an empty query compiles to nothing to do", compile_query("   ") == [])


def test_a_pattern_that_cannot_finish_leaves_the_table_search_answering_normally():
    """The SECOND door onto the same regex, and it is not the same failure.

    The session filter puts a matcher on the capture thread inside ``core._lock``,
    so a pattern that backtracks catastrophically there takes the machine's network
    and the window with it. Here the matcher runs on the model worker, so the cost
    is milder and quieter: the table stops refreshing, ``AsyncModel.busy()`` stays
    True and the worker leaks. Both doors go through ``parse_matcher``, so both are
    closed by the same guard - this pins that the search box actually inherits it,
    rather than assuming a shared function is a shared behaviour.

    "Answering normally" means the term simply matches nothing, which is what
    ``compile_query`` already does with every value it cannot use: the box is typed
    into character by character, so half of a pattern must never throw or blank the
    table.
    """
    import time

    from beantester.views import compile_query

    # The process name is one the pattern MATCHES. A row it would miss anyway
    # cannot tell "the term was refused" from "the term ran and did not match",
    # and the first draft of this test used one - it passed with the guard removed.
    row = {"proc": "aaab", "pid": 1, "proto": "TCP", "dir": "out",
           "remote_ip": "1.1.1.1", "remote_port": 443, "local_port": 5000}
    started = time.perf_counter()
    tests = compile_query(r"proc:re:^((a*)*)*b$")
    elapsed = time.perf_counter() - started

    check("the search box does not raise on a pattern it refuses",
          isinstance(tests, list) and len(tests) == 1, f"({tests!r})")
    check("the refused term matches nothing, even a row it would have hit",
          not all(t(row, None) for t in tests))
    # Generous on purpose: the point is "bounded", not a stopwatch reading. The
    # same call without the guard did not return in 25 seconds (measured
    # 2026-09-02). With the guard the refusal costs ~83 ms on this machine.
    check("and it comes back quickly enough to keep the worker free",
          elapsed < 5.0, f"({elapsed * 1000:.0f} ms)")


# --- one filtering pass, not two ---------------------------------------------- #


def test_the_split_halves_agree_with_the_pair_they_replace():
    """`filter_connections` + `sort_connections` + `sum_traffic` == the old pair.

    The model rebuild used to filter the whole table twice - once inside
    `filter_sort_connections` and again inside `traffic_totals`, compiling the query
    a second time on the way. The split lets one pass answer both, and the ONLY
    thing that makes it safe is that it returns the same rows in the same order and
    the same totals. So that is what is asserted, rather than the number of calls.
    """
    from beantester.views import (filter_connections, filter_sort_connections,
                                  sort_connections, sum_traffic, traffic_totals)

    conns = []
    for i in range(40):
        conns.append({"proc": "chrome.exe" if i % 2 else "firefox.exe",
                      "pid": 100 + i, "proto": "TCP", "dir": "out",
                      "remote_ip": f"10.0.0.{i}", "remote_port": 443 if i % 3 else 80,
                      "local_port": 50000 + i, "packets": i, "bytes": 1000 * i,
                      "sent": 900 * i, "sent_in": 500 * i, "sent_out": 400 * i,
                      "first": 0.0, "last": float(i)})

    for query in ("", "chrome", "port:443", "nothingmatchesthis"):
        for col, rev, limit in (("bytes", True, 0), ("packets", False, 0),
                                ("proc", True, 5), ("bytes", True, 5)):
            old_rows = filter_sort_connections(conns, query, col, rev,
                                               now=99.0, proc_map=None, limit=limit)
            old_totals = traffic_totals(conns, query, None)

            kept = filter_connections(conns, query, None)
            new_totals = sum_traffic(kept)
            new_rows = sort_connections(kept, col, rev, now=99.0, limit=limit)

            where = f"({query!r}, {col}, reverse={rev}, limit={limit})"
            assert new_rows == old_rows, f"rows differ {where}"
            assert new_totals == old_totals, f"totals differ {where}"


def test_summing_before_the_sort_is_why_the_split_is_worth_making():
    """`sort_connections` may reorder in place, so the sum has to come first.

    Not a style rule - a measurement. Walking 200 000 dicts in sorted order instead
    of allocation order costs enough to turn the whole change NEGATIVE on an empty
    query (0.85x, measured 2026-09-02 with internal_tools/bench_conn_model.py).
    Summing first, 1.04-1.14x, and 1.83-2.00x with something typed in the box. This
    pins the property that makes that ordering legal: the sum does not depend on the
    order, and the rows are the SAME objects afterwards.
    """
    from beantester.views import filter_connections, sort_connections, sum_traffic

    conns = [{"proc": "a", "sent": 10, "sent_in": 6, "sent_out": 4, "bytes": 3},
             {"proc": "b", "sent": 20, "sent_in": 11, "sent_out": 9, "bytes": 1},
             {"proc": "c", "sent": 30, "sent_in": 16, "sent_out": 14, "bytes": 2}]

    kept = filter_connections(conns, "", None)
    before = sum_traffic(kept)
    rows = sort_connections(kept, "bytes", True, now=0.0, limit=0)
    after = sum_traffic(kept)

    check("the sum does not depend on the order", before == after, f"({before}, {after})")
    check("and it is the true total", before["total"] == 60, f"({before})")
    check("sorting really did reorder the list in place",
          [c["proc"] for c in kept] == ["a", "c", "b"], f"({[c['proc'] for c in kept]})")
    check("the sorted view is the same objects, not copies",
          all(any(r is k for k in kept) for r in rows))


def test_a_big_sort_goes_in_chunks_and_keeps_the_exact_order(monkeypatch):
    """Above 2 * SORT_CHUNK rows a full sort goes in chunks merged by heapq.merge,
    so no single C-level sort holds the interpreter lock for long (28-33 ms at
    200 000 rows before; performance review W-C1(b), owner decision D-4).

    The promise is the SAME rows in the SAME order, ties included - and a test of
    that is only worth something if the chunked path really runs. So the chunk is
    shrunk to 7 rows (the same code paths on small data), the chunked answer is
    compared with the plain one from the same function, and the chunked path is
    counted. Ties are most of the data: a third of the rows deliver nothing.
    """
    import itertools
    import random
    from beantester import views

    rnd = random.Random(11)

    def rows_of(n):
        return [{"_i": i, "sent": rnd.choice((0, 0, 0, 512, 1024, rnd.randrange(1, 10 ** 6))),
                 "packets": rnd.choice((1, 1, 2, rnd.randrange(1, 50))),
                 "proc": rnd.choice(("chrome.exe", "Steam.exe", "steam.exe", "")),
                 "first": 0.0, "last": rnd.choice((1.0, 2.0, 3.0))} for i in range(n)]

    def order(rows):
        return [r["_i"] for r in rows]

    chunked = []
    real = views._chunked_sort

    def counting(*a, **k):
        chunked.append(1)
        return real(*a, **k)

    def case(rows, col, reverse, limit):
        n = len(rows)
        monkeypatch.setattr(views, "SORT_CHUNK", 10 ** 9)               # plain sort
        want = order(views.sort_connections(list(rows), col, reverse, now=5.0, limit=limit))
        monkeypatch.setattr(views, "SORT_CHUNK", 7)
        before, given = len(chunked), list(rows)
        got = order(views.sort_connections(given, col, reverse, now=5.0, limit=limit))
        where = f"(n={n}, {col}, reverse={reverse}, limit={limit})"
        assert got == want, f"the chunked order differs {where}"
        heap = bool(limit and limit * views.PARTIAL_SORT_RATIO <= n)
        should_chunk = n > 14 and not heap
        assert len(chunked) == before + should_chunk, f"chunked={not should_chunk} {where}"
        if should_chunk:
            assert order(given) == order(rows), f"the input was reordered {where}"

    monkeypatch.setattr(views, "_chunked_sort", counting)
    tables = {n: rows_of(n) for n in (14, 15, 50, 203)}
    for n, col, reverse, share in itertools.product(
            tables, ("kb", "proc", "packets", "idle"), (True, False), (0, 0.5, 1, 1.1)):
        case(tables[n], col, reverse, int(n * share))


def test_events_sort_by_what_their_columns_show():
    """External review, P3-34: the Type column sorted by the stored code and the
    Description column by the language key, so in Polish neither order matched
    the words on screen (BUG < CHANGE < START under BLAD, ZMIANA, START).

    The tests run in Polish (conftest). The keys are picked so that the stored
    order and the shown order differ - otherwise this would prove nothing.
    """
    from beantester.i18n import T, event_kind_label
    from beantester.views import sort_events

    events = [(0.0, "10:00:00", "BUG", "log.applied_changes"),
              (1.0, "10:00:01", "CHANGE", "log.copied"),
              (2.0, "10:00:02", "START", "log.loaded_profile")]
    words = {2: event_kind_label, 3: T}             # what the two columns show
    for col, idx in (("type", 2), ("desc", 3)):
        by_code = [words[idx](e[idx]) for e in sorted(events, key=lambda e: e[idx])]
        shown = [words[idx](e[idx]) for e in sort_events(events, col)]
        expected = sorted(shown, key=str.lower)
        check(f"{col}: the stored order is not the shown one (the case is real)",
              by_code != expected, f"({by_code})")
        check(f"{col}: sorted by the words on screen", shown == expected, f"({shown})")
        backwards = [words[idx](e[idx]) for e in sort_events(events, col, True)]
        check(f"{col}: reversed is the same order backwards", backwards == shown[::-1],
              f"({backwards})")


def test_the_ice_field_finds_a_path_and_plain_text_is_unchanged():
    """``ice:turn`` finds the relays. The token is NOT in the plain-text blob, so a
    search typed before the ICE column existed finds what it found then: "lan" or
    "nat" would otherwise start hitting every connection of a call."""
    from beantester.views import _connection_blob
    relay = dict(_conn(50002, "1.0.0.1", "call.exe", 300, 300, proto="UDP"), ice="TURN")
    lan = dict(_conn(50001, "10.0.0.20", "call.exe", 900, 900, proto="UDP"), ice="LAN")
    plain = _conn(50003, "8.8.8.8", "dns.exe", 90, 0, proto="UDP")
    rows = [relay, lan, plain]
    found = [c["local_port"] for c in filter_sort_connections(rows, query="ice:turn")]
    check("ice:turn finds the relay only", found == [50002], f"({found})")
    found = [c["local_port"] for c in filter_sort_connections(rows, query="ice:lan,turn")]
    check("a list of tokens finds both", sorted(found) == [50001, 50002], f"({found})")
    check("the blob of a labelled row is the blob without the label",
          _connection_blob(lan) == _connection_blob(dict(lan, ice="")))
    found = filter_sort_connections(rows, query="lan")
    check("plain 'lan' matches no row it did not match before", found == [], f"({found})")


# -- the columns worked out from what a row holds anyway (2026-12-23) ------------------- #
@pytest.mark.parametrize("packets, dropped, wanted", [
    (10, 0, "0"), (10, 3, "30.0"), (10, 10, "100"), (1000, 1, "0.1"), (3, 1, "33.3"),
    (100_000, 1, "<0.1"),                       # not "nothing lost"
    (100_000, 99_999, "99.9"),                  # not "everything lost"
    (0, 0, "0"), (None, None, "0"), (0, 5, "100"), (4, 9, "100"),
])
def test_the_loss_cell_says_none_and_all_only_when_it_is_true(packets, dropped, wanted):
    from beantester.views import loss_text
    assert loss_text({"packets": packets, "dropped": dropped}) == wanted


def test_the_average_speed_is_delivered_data_over_the_time_between_packets():
    from beantester.views import average_speed
    row = {"first": 10.0, "last": 20.0, "bytes": 999_999, "sent": 20 * 1024}
    assert average_speed(row) == 2.0, "delivered, like the columns beside it"
    # two packets a millisecond apart would work out to megabytes a second
    assert average_speed(dict(row, last=10.001)) is None
    assert average_speed(dict(row, last=10.0)) is None and average_speed({}) is None
    assert average_speed(dict(row, sent=0)) == 0.0, "nothing got through: that IS a speed"


def test_a_sort_by_the_worked_out_columns_follows_what_their_cells_say():
    def row(name, **more):
        return dict({"proc": name, "packets": 10, "dropped": 0, "first": 0.0, "last": 10.0,
                     "sent": 1024, "remote_ip": "8.8.8.8"}, **more)

    rows = [row("short", last=0.01), row("silent", sent=0), row("fast", sent=99_999),
            row("lossy", dropped=9), row("home", remote_ip="192.168.1.2"),
            row("self", remote_ip="127.0.0.1"), row("tv", remote_ip="239.255.255.250"),
            row("nowhere", remote_ip=None)]

    def order(column, reverse=False):
        return [r["proc"] for r in filter_sort_connections(rows, "", column, reverse, None, 20.0, {})]

    speeds = order("speed", True)
    assert speeds[0] == "fast" and speeds[-2:] == ["silent", "short"], speeds
    assert order("loss", True)[0] == "lossy", order("loss", True)
    kinds = [name for name in order("net") if name in ("self", "home", "tv", "fast", "nowhere")]
    assert kinds == ["self", "home", "tv", "fast", "nowhere"], "from this computer outwards"


def test_where_an_address_leads_is_right_at_the_edge_of_every_reserved_block():
    """The answer is remembered for a whole /16, so one block that is not one kind of
    address from end to end would make neighbours lie about each other. Every /16 there is
    is asked at both ends and in the middle, and every range ``ipaddress`` sets apart just
    inside and just outside."""
    import ipaddress

    from beantester import views
    constants = ipaddress.IPv4Address._constants
    ranges = [*constants._private_networks, *constants._private_networks_exceptions,
              constants._public_network, constants._multicast_network, constants._loopback_network,
              constants._linklocal_network, constants._reserved_network]
    assert len(ranges) > 12, "ipaddress keeps its ranges somewhere else now"
    edges = {int(end) + by for net in ranges for end in (net[0], net[-1]) for by in (-1, 0, 1)}
    spread = {(block << 16) + at for block in range(65536) for at in (0, 0x8001, 0xFFFF)}
    # the edges asked first, and again once the whole range has filled the memory
    numbers = [n for n in edges if 0 <= n < 2 ** 32]
    for number in [*numbers, *sorted(spread), *numbers]:
        address = ipaddress.IPv4Address(number)
        kind = ("pc" if address.is_loopback else "multicast" if address.is_multicast
                else "internet" if address.is_global else "lan")
        assert views.network_of({"remote_ip": str(address)}) == kind, str(address)
    assert len(views._KNOWN_PLACES) <= views._PLACES_KEPT


def test_a_look_at_the_whole_table_leaves_the_packets_memory_alone():
    """``utils._address_class`` holds the addresses the capture thread is asking about. A
    sort by "network" that went through it would push them out, one table at a time."""
    from beantester import utils, views
    utils._address_class.cache_clear()
    for last in range(200):
        views.network_of({"remote_ip": f"198.51.7.{last}"})
    assert utils._address_class.cache_info().currsize == 0, utils._address_class.cache_info()


@pytest.mark.parametrize("ip, wanted", [
    ("::1", "pc"), ("127.0.0.53", "pc"), ("fe80::1%12", "lan"), ("192.168.0.9", "lan"),
    ("ff02::fb", "multicast"), ("224.0.0.251", "multicast"), ("2a00:1450:4001:80b::200e", "internet"),
    ("::ffff:8.8.8.8", "internet"), ("::ffff:224.0.0.251", "multicast"), ("", ""), (None, ""), ("printer.local", ""),
])
def test_an_address_of_each_kind(ip, wanted):
    from beantester.views import network_of
    assert network_of({"remote_ip": ip}) == wanted


def test_the_search_knows_the_kinds_of_address():
    assert _found("net:internet") == ["chrome.exe:53"], _found("net:internet")
    assert _found("net:lan") == ["chrome.exe:443", "msedge.exe:8080"], _found("net:lan")
    assert _found("net:!lan") == ["chrome.exe:53"] and _found("NET:LAN") == _found("net:lan")


@pytest.mark.parametrize("column, value, wanted", [
    ("proc", "chrome.exe", "proc:chrome.exe"),
    ("proc", "host.exe", "proc:re:^host\\.exe$"),       # it is inside svchost.exe
    ("proc", "a b.exe", "proc:re:^a\\sb\\.exe$"),       # a space would end the term
    ("proc", "a,b", "proc:re:^a\\,b$"),                 # a comma would begin another
    ("proc", "", ""), ("pid", 4242, "pid:4242"), ("pid", 0, ""), ("pid", None, ""),
    ("remote_ip", "fe80::1", "ip:fe80::1"), ("remote_port", 443, "port:443"),
    ("remote_port", None, ""), ("ice", "", ""), ("scoped", True, "scoped:yes"),
    ("packets", 7, ""),                                 # a counter is no question
])
def test_the_term_for_a_cell(column, value, wanted):
    from beantester.views import term_for
    row = {"proc": "x", column: value}
    assert term_for(row, column, conns=[row, {"proc": "svchost.exe"}]) == wanted


def test_a_name_is_told_apart_from_a_program_the_table_does_not_show_yet():
    """The names known from the socket table count: their rows may be the next ones."""
    from beantester.views import term_for
    row = {"proc": "host.exe"}
    assert term_for(row, "proc", conns=[row], proc_map={443: "chrome.exe"}) == "proc:host.exe"
    assert term_for(row, "proc", conns=[row], proc_map={443: "SvcHost.exe"}).startswith("proc:re:^")
    assert term_for({"proto": "TCP"}, "proto", proc_map={443: "tcpview.exe"}) == "proto:TCP"


@pytest.mark.parametrize("typed, wanted", [
    ("PROC:chrome.exe", "proc:!Chrome.exe"), ("proc:CHROME.EXE x", "x proc:!Chrome.exe"),
    ("Proc:!chrome.exe", "proc:!Chrome.exe"), ("ip:chrome.exe", "ip:chrome.exe proc:!Chrome.exe"),
])
def test_a_term_typed_in_other_letters_is_the_same_term(typed, wanted):
    """The search reads ``PROC:`` as ``proc:``. Left beside "Hide", it showed nothing."""
    from beantester.views import with_term
    assert with_term(typed, "proc:!Chrome.exe") == wanted


def test_the_letters_of_an_expression_are_not_all_the_same():
    from beantester.views import with_term
    kept = "proc:re:^a" + chr(92) + "S$"            # not a space, and "a space" is no opposite of it
    assert with_term(kept, kept.replace("S", "s")).split() == [kept, kept.replace("S", "s")]
