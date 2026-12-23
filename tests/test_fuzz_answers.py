"""Bytes this program did not write: from the kernel, the network, the desktop, a pipe.

Each reader promises one thing for whatever arrives - its own error, or "nothing here" -
and the callers catch exactly that. Another exception goes past them: an adapter list that
ends in a traceback, a ping that stops counting.
"""
import ipaddress
import socket
import struct

import pytest
from hypothesis import given
from hypothesis import strategies as st

from beantester import icmp, icmpsock, netlink, proxy, rtnetlink, sockdiag
from beantester.localchannel import common
from beantester.nettools import Refused, ping
from fuzzing import damaged, finds, inputs, ipv4_text, ipv6_text, port
from test_rtnetlink import RECORDED

DATAGRAMS = [bytes.fromhex(answer) for case in RECORDED for answer in case["answer"]]
PAYLOADS = [payload for datagram in DATAGRAMS for _kind, _flags, payload in netlink.messages(datagram)]


@inputs(300)
@given(raw=st.binary(max_size=200) | damaged(DATAGRAMS))
def test_a_kernel_datagram_adds_up_or_is_an_os_error(raw):
    try:
        for _kind, _flags, payload in netlink.messages(raw):
            netlink.attributes(payload)
    except OSError:
        pass


def a_table_entry_is_read_or_is_an_os_error(payload):
    for read in (rtnetlink._link, rtnetlink._address, rtnetlink._routes, sockdiag._socket):
        try:
            read(payload)
        except OSError:
            pass
    sockdiag.tcp_info(payload)


ENTRIES = st.binary(max_size=120) | damaged(PAYLOADS)


@inputs(400)
@given(payload=ENTRIES)
def test_a_kernel_table_entry_is_read_or_is_an_os_error(payload):
    a_table_entry_is_read_or_is_an_os_error(payload)


def test_a_table_reader_that_trusts_the_length_is_noticed(monkeypatch):
    monkeypatch.setattr(netlink, "unpacked", lambda shape, payload, what: shape.unpack_from(payload))
    finds(a_table_entry_is_read_or_is_an_os_error, raises=struct.error, payload=ENTRIES)


# -- ping --------------------------------------------------------------------------- #
@inputs(300)
@given(raw=st.binary(max_size=64), version=st.sampled_from([4, 6]),
       kind=st.sampled_from([icmpsock.RAW, icmpsock.DGRAM]),
       extra=st.lists(st.tuples(st.sampled_from([0, 1, 41]), st.integers(0, 40), st.binary(max_size=64)),
                      max_size=3))
def test_any_answer_to_a_linux_ping_is_read_or_ignored(raw, version, kind, extra):
    icmpsock.parse_reply(raw, version, kind)
    icmpsock.received(extra)
    icmpsock.queued_error(extra)


# -- a name lookup ------------------------------------------------------------------ #
def a_name_leads_to_what_may_be_typed_or_is_refused(answers):
    """What a DNS server answers is never sent to unless a person could have typed it."""
    found = [(family, 0, 0, "", where) for family, where in answers]
    try:
        target = ping.resolve(ping.parse("some.test"), lambda _name: found)
    except Refused:
        return
    assert ping.parse(target.address).address == target.address


ANSWERS = st.lists(st.one_of(
    st.tuples(st.just(socket.AF_INET), st.tuples(ipv4_text, port)),
    st.tuples(st.just(socket.AF_INET6), st.tuples(ipv6_text, port, st.just(0), st.integers(0, 99))),
    st.tuples(st.just(1), st.tuples(st.text(max_size=5)))), max_size=5)


@inputs(300)
@given(answers=ANSWERS)
def test_a_name_leads_to_what_may_be_typed_or_is_refused(answers):
    a_name_leads_to_what_may_be_typed_or_is_refused(answers)


def test_an_answer_taken_unchecked_is_noticed(monkeypatch):
    monkeypatch.setattr(ping, "one_computer", lambda address: True)
    finds(a_name_leads_to_what_may_be_typed_or_is_refused, count=2000, raises=Refused,
          answers=st.lists(st.tuples(st.just(socket.AF_INET), st.tuples(
              st.sampled_from(["192.0.2.1", "0.0.0.0", "224.0.0.9"]), port)), max_size=2))


ROOM = icmp.reply_bytes(32)


@inputs(200)
@given(raw=st.binary(min_size=ROOM, max_size=ROOM + 40), count=st.integers(0, 2),
       error=st.integers(0, 12000), base=st.integers(0, 2 ** 48))
def test_any_answer_to_a_windows_ping_names_a_real_address_or_none(raw, count, error, base):
    for echo in (icmp.parse_v4(raw, base, count, error), icmp.parse_v6(raw, count, error)):
        if echo.reply_from:
            ipaddress.ip_address(echo.reply_from)


# -- the desktop's proxy settings ---------------------------------------------------- #
WORDS = st.text(alphabet="'\"[]@ausi ,\\uU0123456789truefalse()", max_size=24)


@inputs(300)
@given(lines=st.lists(st.tuples(st.sampled_from(["mode", "host", "port", "ignore-hosts"]), WORDS), max_size=3))
def test_what_gsettings_prints_is_a_proxy_or_a_value_error(lines):
    text = "\n".join(f"org.gnome.system.proxy {key} {value}" for key, value in lines)
    try:
        proxy.gnome_proxy(proxy.gnome_values(text))
    except ValueError:
        pass


@inputs(300)
@given(text=st.text(max_size=40) | st.text(alphabet="export http_proxy='\"=\\$#\n ", max_size=40))
def test_any_environment_file_is_read_line_by_line(text):
    proxy.assignments(text)


# -- lines over a pipe ----------------------------------------------------------------- #
def _line(size):
    return st.binary(max_size=size).map(lambda raw: raw.replace(b"\n", b"x"))


SPLITS = dict(whole=st.lists(_line(14), max_size=6), cuts=st.lists(st.integers(0, 60), max_size=8),
              limit=st.integers(1, 12), first=st.none() | st.integers(1, 16), tail=_line(14))


def reads_do_not_change_the_lines(whole, cuts, limit, first, tail):
    data = b"".join(line + b"\n" for line in whole) + tail
    reader, got, at = common.Lines(limit, first), [], 0
    for cut in [*sorted(c for c in cuts if c < len(data)), len(data)]:
        got += reader.feed(data[at:cut])
        at = cut
    want = []
    for number, line in enumerate(whole):
        allowed = first if number == 0 and first is not None else limit
        want.append(common.TOO_LONG if len(line) > allowed else line)
    allowed = first if not whole and first is not None else limit
    if len(tail) > allowed:                 # not finished yet, and already too long
        want.append(common.TOO_LONG)
    assert got == want, f"{got} instead of {want}"


@inputs(400)
@given(**SPLITS)
def test_a_line_is_the_same_however_the_reads_cut_it(whole, cuts, limit, first, tail):
    reads_do_not_change_the_lines(whole, cuts, limit, first, tail)


def test_a_splitter_that_forgets_the_rest_of_a_read_is_noticed(monkeypatch):
    class Forgets(common.Lines):
        def feed(self, chunk):
            return super().feed(chunk)[:1]
    monkeypatch.setattr(common, "Lines", Forgets)
    finds(reads_do_not_change_the_lines, **SPLITS)


def test_the_recorded_answers_are_there():
    """The damage starts from what a kernel really sent; without it only noise is tried."""
    assert len(DATAGRAMS) > 3 and len(PAYLOADS) > 10
    with pytest.raises(OSError):
        rtnetlink._link(b"")
