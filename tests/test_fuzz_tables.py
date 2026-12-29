"""Random input through what a person can do to a table: a layout, a drag, a search made
from a cell, an address of any kind.

Each promise is a function first, so its canary can run it on a planted fault
(``fuzzing.finds``).
"""
import functools
import ipaddress
import json
import re

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from beantester import matchers, views
from beantester.gui.widgets import columns
from beantester.window.core import programs
from fuzzing import finds, inputs, json_values

pytestmark = pytest.mark.hypothesis         # what the weekly run selects its tests by

NAMES = tuple("abcdefg")
OFFS = st.frozensets(st.sampled_from(NAMES), max_size=len(NAMES) - 1)
some_names = st.lists(st.sampled_from([*NAMES, "gone", ""]) | json_values, max_size=9)
ENTRIES = json_values | st.fixed_dictionaries({}, optional={
    "order": some_names | json_values, "hidden": some_names | json_values,
    "shown": some_names | json_values,
    "widths": st.dictionaries(st.sampled_from([*NAMES, "gone"]), json_values, max_size=5) | json_values,
    "from a later version": json_values})


# -- a layout out of ui.json --------------------------------------------------------------- #
def a_layout_is_whole_whatever_the_entry_holds(entry, off):
    layout = columns.read_layout(entry, NAMES, off)
    assert sorted(layout.order) == sorted(NAMES), f"a column lost or doubled: {layout.order}"
    assert layout.hidden < set(NAMES), "nothing is left to show"
    assert all(type(w) is int and 1 <= w <= columns.WIDEST for w in layout.widths.values())
    # and what the program writes of it is read back as the same thing, through a file
    saved = json.loads(json.dumps(columns.as_saved(layout, NAMES, off), allow_nan=False))
    assert columns.read_layout(saved, NAMES, off) == layout, saved


@inputs(400)
@given(entry=ENTRIES, off=OFFS)
def test_a_layout_is_whole_whatever_the_file_holds(entry, off):
    a_layout_is_whole_whatever_the_entry_holds(entry, off)


def test_a_layout_that_may_hide_everything_is_noticed(monkeypatch):
    real = columns.read_layout

    def trusting(entry, names, off=frozenset()):
        layout, hidden = real(entry, names, off), entry.get("hidden") if isinstance(entry, dict) else None
        every = isinstance(hidden, list) and set(names) <= {h for h in hidden if isinstance(h, str)}
        return layout._replace(hidden=frozenset(names)) if every else layout
    monkeypatch.setattr(columns, "read_layout", trusting)
    everything = st.permutations(NAMES).map(lambda names: {"hidden": list(names)})
    finds(a_layout_is_whole_whatever_the_entry_holds, entry=ENTRIES | everything, off=OFFS)


# -- moving and dragging ---------------------------------------------------------------------- #
def a_drop_lands_where_its_line_stood(order, hidden, carried, x, widths):
    """What the marker promised is what the person gets: the column ends up right before
    the one the line stood in front of, and with no line nothing moves."""
    shown = [c for c in order if c not in hidden]
    edges, left = [], -40
    for column, width in zip(shown, widths, strict=False):
        edges.append((column, left, width))
        left += width
    place = columns.drop_place(edges, carried, x)
    if place is None:
        return
    before, line = place
    after = columns.moved(order, carried, before)
    assert sorted(after) == sorted(order)
    now = [c for c in after if c not in hidden]
    assert now != shown, "a line was drawn where nothing moves"
    at = now.index(carried)
    assert (now[at + 1] if at + 1 < len(now) else None) == before, (shown, carried, place, now)
    assert line == next((start for name, start, _width in edges if name == before), left)


DROPS = {"order": st.permutations(NAMES).map(tuple), "hidden": OFFS, "carried": st.sampled_from(NAMES),
         "x": st.integers(-200, 900), "widths": st.lists(st.integers(1, 200), min_size=7, max_size=7)}


@inputs(400)
@given(**DROPS)
def test_a_drop_lands_where_its_line_stood(order, hidden, carried, x, widths):
    a_drop_lands_where_its_line_stood(order, hidden, carried, x, widths)


def test_a_drop_one_place_off_is_noticed(monkeypatch):
    real = columns.moved
    monkeypatch.setattr(columns, "moved", lambda order, column, before: real(
        order, column, None if before is None else order[min(order.index(before) + 1, len(order) - 1)]))
    finds(a_drop_lands_where_its_line_stood, **DROPS)


@inputs(300)
@given(order=DROPS["order"], hidden=OFFS, column=st.sampled_from(NAMES), step=st.sampled_from([-1, 1]))
def test_a_step_there_and_back_is_no_change_on_screen(order, hidden, column, step):
    def seen(names):
        return [c for c in names if c not in hidden]

    there = columns.stepped(order, hidden, column, step)
    assert sorted(there) == sorted(order)
    if there != order:
        assert abs(seen(there).index(column) - seen(order).index(column)) == 1
        assert seen(columns.stepped(there, hidden, column, -step)) == seen(order)


# -- "Show only" and "Hide" ---------------------------------------------------------------------- #
PROCS = (st.sampled_from(["host.exe", "svchost.exe", "Chrome.EXE", "a b.exe", "a,b", "!x", "re:[", "c++",
                          "1234", "80-90", ">5", "x*", "?", "-", "\u0105\u0119.exe", "tab\there", "a:b", "\\d+"])
         | st.text(max_size=8))
ADDRESSES = st.ip_addresses().map(str) | st.sampled_from(
    ["10.0.0.1", "8.8.8.8", "::1", "fe80::1%12", "2001:4860:4860::8888", "", None])


def _rows(procs):
    return st.lists(st.fixed_dictionaries({
        "proc": procs, "pid": st.sampled_from([None, 0, 4, 1234]), "proto": st.sampled_from(["TCP", "UDP", "ICMP"]),
        "ice": st.sampled_from([None, "", "TURN", "STUN"]), "remote_ip": ADDRESSES,
        "remote_port": st.sampled_from([None, 0, 443, 50000]), "local_port": st.sampled_from([None, 80, 51000]),
        "scoped": st.booleans()}), min_size=1, max_size=6)


ROWS = _rows(PROCS)
COLUMNS = st.sampled_from(sorted(views.TERM_FIELDS))


def _says(row, column):
    value = views.network_of(row) if column == "net" else row[column]
    return value.lower() if column == "proc" else value


def a_term_finds_the_rows_that_say_the_same(rows, column, typed):
    """Every row with the value of the clicked one, and no other; with "Hide", all but
    those. A row that offers no term has nothing in that cell to ask for."""
    row = rows[0]
    alike = [r for r in rows if _says(r, column) == _says(row, column)]
    only, hide = (views.term_for(row, column, hide, rows) for hide in (False, True))
    if not only:
        assert not hide and (not _says(row, column) or column in ("proc", "remote_ip")), (row, column)
        return
    assert views.filter_connections(rows, only) == alike, (only, rows)
    assert views.filter_connections(rows, hide) == [r for r in rows if r not in alike], (hide, rows)
    for first, then in ((only, hide), (hide, only)):
        query = views.with_term(views.with_term(typed, first), then)
        assert query.split()[-1] == then and first not in query.split(), "both at once show nothing"
        assert views.with_term(query, then) == query, "asked twice, written once"


@inputs(500)
@given(rows=ROWS, column=COLUMNS, typed=st.sampled_from(["", "  ", "chrome port:443", "scoped:yes net:!lan"]))
def test_a_search_made_from_a_cell_finds_the_rows_that_say_the_same(rows, column, typed):
    a_term_finds_the_rows_that_say_the_same(rows, column, typed)


def test_a_name_searched_for_as_it_stands_is_noticed(monkeypatch):
    """The plain ``host.exe`` finds ``svchost.exe`` too - hiding one would hide the other."""
    monkeypatch.setattr(matchers, "_PLAIN_NAME", re.compile(".*", re.DOTALL))
    monkeypatch.setattr(views, "term_for", functools.partial(
        lambda real, row, column, hide, _rows: real(row, column, hide, ()), views.term_for))
    finds(a_term_finds_the_rows_that_say_the_same, rows=_rows(st.sampled_from(["host.exe", "svchost.exe"])),
          column=st.just("proc"), typed=st.just(""))


# -- the target made from a row ------------------------------------------------------------------- #
# What a system calls its programs, and what the target field reads as something else.
RAISED = "\N{SUPERSCRIPT TWO}"
PROGRAMS = st.one_of(
    st.sampled_from(["host.exe", "svchost.exe", "code.exe", "vscode.exe", "1234", "10-20", ">5", "re:.*", "!x.exe",
                     "render,worker", "render", "a[1].exe", "what?.exe", "Web Content", "(sd-pam)", "kworker/0:1",
                     "7zFM.exe", "C:\\a\\b.exe", "caf\u00e9.exe", "\u0130stanbul.exe", "stra\u00dfe"]),
    st.text(alphabet=st.characters(blacklist_categories=("Cs", "Cc")), min_size=1, max_size=15).map(str.strip)
    .filter(bool),
    st.text(alphabet="ab.,\\!*?-:1 ", min_size=1, max_size=6).map(str.strip).filter(bool))


def a_target_means_the_program_it_was_taken_from(name, others, typed):
    """Its own name and no other - as the target, and as an exception added to one."""
    running = {other.lower() for other in others}
    term = matchers.name_term(name, running)
    target = matchers.parse_matcher(matchers.add_term("", term), matchers.KIND_PROCESS)
    assert target.matches(7, name), (name, term)
    wrong = [other for other in others if other.lower() != name.lower() and target.matches(7, other)]
    assert not wrong, (name, term, wrong)
    field = matchers.add_term(typed, "!" + term)
    assert matchers.add_term(field, "!" + term) == field, "asked twice, written once"
    spared = matchers.parse_matcher(field, matchers.KIND_PROCESS)
    assert not spared.matches(7, name), (field, name)
    before = matchers.parse_matcher(typed, matchers.KIND_PROCESS)
    for other in others:
        if other.lower() != name.lower():
            assert spared.matches(7, other) == (before is None or before.matches(7, other)), (field, other)


@inputs(400)
@given(name=PROGRAMS, others=st.lists(PROGRAMS, max_size=6), typed=st.sampled_from(["", "re:^.{1,40}$", "!zoom.exe"]))
@example(name=RAISED, others=[], typed="")              # the weekly run found it, 2026-12-28
def test_a_target_taken_from_a_row_means_that_program_only(name, others, typed):
    a_target_means_the_program_it_was_taken_from(name, others, typed)


@pytest.mark.parametrize("text", ["{}", ">{}", "1-{}", "{}-3", "!{}", "80,{}", "8{}"])
@pytest.mark.parametrize("kind", [matchers.KIND_INT, matchers.KIND_PROCESS])
def test_a_digit_that_is_no_number_is_a_name_or_a_mistake(kind, text):
    """A raised two is a digit to Python, and ``int`` does not take it."""
    try:
        found = matchers.parse_matcher(text.format(RAISED), kind)
    except ValueError as error:
        assert RAISED in str(error) and "int()" not in str(error)
    else:
        assert kind == matchers.KIND_PROCESS and found is not None


def test_a_target_written_as_the_bare_name_is_noticed(monkeypatch):
    monkeypatch.setattr(matchers, "name_term", lambda name, others=(), spaces=True: name)
    finds(a_target_means_the_program_it_was_taken_from, name=PROGRAMS, others=st.lists(PROGRAMS, max_size=6),
          typed=st.just(""))


def the_list_and_the_field_say_the_same(everybody, picks, typed):
    """What is ticked on the list of running programs is what the field names, and the other way round."""
    wanted = {everybody[at % len(everybody)] for at in picks}
    by_hand = [name.upper() for name in everybody[:2] if matchers.name_term(name) == name]
    text = matchers.add_term(typed, *by_hand)
    field = programs.choose_programs(text, wanted, everybody)
    assert set(programs.named_in(field, everybody)) == wanted, (text, field)
    assert programs.choose_programs(field, wanted, everybody) == field, "nothing was changed on the list"
    chosen = {term for terms in programs.named_in(typed, everybody).values() for term in terms}
    kept = [term for term in matchers.split_terms(typed) if term not in chosen]
    assert [term for term in matchers.split_terms(field) if term in kept] == kept, "it took more than the programs"
    if wanted:
        target = matchers.parse_matcher(programs.choose_programs("", wanted, everybody), matchers.KIND_PROCESS)
        assert {name for name in everybody if target.matches(7, name)} == wanted
        if not typed:
            named = matchers.parse_matcher(field, matchers.KIND_PROCESS)
            assert {name for name in everybody if named.matches(7, name)} == wanted, "a name typed before reaches further"
    assert not programs.named_in(programs.choose_programs(field, set(), everybody), everybody)


RUNNING = st.lists(PROGRAMS, min_size=1, max_size=6, unique_by=str.lower)
PICKS = st.lists(st.integers(0, 5), max_size=4)


@inputs(400)
@given(everybody=RUNNING, picks=PICKS,
       typed=st.sampled_from(["", "!zoom.exe", "re:^.{1,40}$,1234", "chrome, msedge", "a.exe,A.EXE,!a.exe"]))
@example(everybody=["chrome"], picks=[], typed="chrome, msedge")
@example(everybody=["host.exe", "svchost.exe", "other.exe"], picks=[0, 2], typed="")
def test_the_list_of_programs_and_the_field_say_the_same(everybody, picks, typed):
    the_list_and_the_field_say_the_same(everybody, picks, typed)


def test_a_list_that_only_ever_adds_is_noticed(monkeypatch):
    monkeypatch.setattr(programs, "drop_terms", lambda text, *_terms: text)
    finds(the_list_and_the_field_say_the_same, everybody=RUNNING, picks=PICKS, typed=st.just(""))


# -- where an address leads ------------------------------------------------------------------------ #
def _by_the_book(ip):
    address = ipaddress.ip_address(ip)
    return ("pc" if address.is_loopback else "multicast" if address.is_multicast
            else "internet" if address.is_global else "lan")


def an_address_is_what_the_book_says(ips):
    """In the order they come, because an answer is remembered for a whole block."""
    for ip in ips:
        assert views.network_of({"remote_ip": ip}) == _by_the_book(ip), ip


# Addresses that share a block with a different kind of address, not only random ones.
NEAR = st.sampled_from(["192.0.0.", "192.0.1.", "192.0.2.", "198.51.99.", "198.51.100.", "203.0.113.", "203.0.0.",
                        "100.64.0.", "100.63.0.", "172.15.0.", "172.16.0.", "192.88.99.", "169.254.1.", "224.0.0.",
                        "239.9.9.", "240.0.0.", "255.255.255."]).flatmap(
    lambda start: st.integers(0, 255).map(lambda last: f"{start}{last}"))
NEAR_V6 = st.sampled_from(["2001:db8", "2001:4860", "2002:a00", "2a00:1450", "2606:4700", "fe80:0", "fc00:1", "ff02:0",
                           "3fff:0", "64:ff9b", "0:0"]).flatmap(
    lambda start: st.integers(0, 0xFFFF).map(lambda n: str(ipaddress.ip_address(f"{start}:{n:x}:0:1:2:3:4"))))
MAPPED = NEAR.map(lambda ip: str(ipaddress.ip_address(f"::ffff:{ip}")))     # IPv4 written as IPv6
IPS = st.lists(st.ip_addresses().map(str) | NEAR | NEAR_V6 | MAPPED, min_size=1, max_size=12)


@inputs(400)
@given(ips=IPS)
def test_an_address_is_what_the_book_says(ips):
    an_address_is_what_the_book_says(ips)


def test_a_block_remembered_as_one_kind_when_it_is_two_is_noticed(monkeypatch):
    monkeypatch.setattr(views, "_KNOWN_PLACES", {})
    monkeypatch.setattr(views, "_MIXED", frozenset())
    finds(an_address_is_what_the_book_says, ips=IPS)


@inputs(300)
@given(value=st.text(max_size=20) | json_values)
def test_text_that_is_no_address_is_no_error(value):
    assert views.network_of({"remote_ip": value}) in ("", *views.NETWORKS)
