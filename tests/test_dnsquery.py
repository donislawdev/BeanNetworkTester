"""``beantester/dnsquery.py``: one question to one DNS server. The answers here are bytes a
server could send, whole and damaged; the live half asks a server of this test's own."""
import socket
import struct
import threading

import pytest
from hypothesis import given
from hypothesis import strategies as st

from beantester import dnsquery
from fakes import check
from fuzzing import damaged, finds, inputs

NUMBER = 0x1234
QUESTION = dnsquery.question("example.com", NUMBER)


def answer(*addresses, number=NUMBER, code=0, flags=0x8180, extra=b""):
    """A server's answer to QUESTION: each address a record whose name points back at it."""
    records = b"".join(b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 60, 4) + socket.inet_aton(a)
                       for a in addresses)
    head = struct.pack("!HHHHHH", number, flags | code, 1, len(addresses) + bool(extra), 0, 0)
    return head + QUESTION[12:] + extra + records


# A CNAME before the address: its data is a name, which is stepped over by its length.
ALIAS = b"\xc0\x0c" + struct.pack("!HHIH", 5, 1, 60, 6) + b"\x03www\xc0\x0c"


def test_the_question_is_the_one_a_server_reads():
    check("the bytes", QUESTION == bytes.fromhex("1234 0100 0001 0000 0000 0000 07") + b"example\x03com\0"
          + bytes.fromhex("0001 0001"), f"({QUESTION.hex()})")


@pytest.mark.parametrize("name", ["", ".", "a..b", "x" * 64 + ".com", "a." * 127 + "ab", "zażółć.pl"])
def test_what_is_not_a_name_is_not_asked(name):
    with pytest.raises(ValueError):
        dnsquery.question(name, 1)


def test_an_answer_is_its_code_and_its_addresses():
    check("two addresses", dnsquery.read(answer("192.0.2.1", "192.0.2.2"), NUMBER)
          == (0, ("192.0.2.1", "192.0.2.2")))
    check("past an alias", dnsquery.read(answer("192.0.2.1", extra=ALIAS), NUMBER) == (0, ("192.0.2.1",)))
    check("no such name", dnsquery.read(answer(code=3), NUMBER) == (3, ()))
    check("one cut on the way keeps the whole records",
          dnsquery.read(answer("192.0.2.1", "192.0.2.2")[:-2], NUMBER) == (0, ("192.0.2.1",)))


def test_what_is_not_the_answer_is_not_believed():
    check("another question's", dnsquery.read(answer("192.0.2.1", number=1), NUMBER) is None)
    check("the question itself, sent back", dnsquery.read(QUESTION, NUMBER) is None)
    check("nothing", dnsquery.read(b"", NUMBER) is None)
    for end in range(13, len(QUESTION)):
        check(f"cut inside the question, at {end}", dnsquery.read(answer()[:end], NUMBER) is None)
    check("whole, and empty", dnsquery.read(answer(), NUMBER) == (0, ()))


def any_bytes_are_an_answer_or_not(raw):
    got = dnsquery.read(raw, NUMBER)
    assert got is None or (0 <= got[0] <= 15 and all(len(a.split(".")) == 4 for a in got[1]))


RAW = st.binary(max_size=80) | damaged([answer("192.0.2.1", "192.0.2.2"), answer("192.0.2.1", extra=ALIAS)])


@inputs(400)
@given(raw=RAW)
def test_any_bytes_are_an_answer_or_not(raw):
    any_bytes_are_an_answer_or_not(raw)


def test_a_reader_that_trusts_a_length_is_noticed(monkeypatch):
    monkeypatch.setattr(dnsquery, "_after_name", lambda data, at: at + 1 + data[at])
    finds(any_bytes_are_an_answer_or_not, raises=IndexError, raw=RAW)


# -- over a real socket ------------------------------------------------------------------ #
class Server:
    """A DNS server on 127.0.0.1 that sends each question the datagrams it was given: with
    the question's own number, or with another one for a reply not numbered ``NUMBER``."""

    def __init__(self, *replies):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind(("127.0.0.1", 0))
        self.replies, self.asked = replies, []
        self.thread = threading.Thread(target=self._serve, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_exc):
        self.socket.close()

    def _serve(self):
        try:
            data, who = self.socket.recvfrom(512)
        except OSError:
            return
        self.asked.append(data)
        for reply in self.replies:
            asked = data[:2] if reply[:2] == b"\x12\x34" else bytes(b ^ 0xFF for b in data[:2])
            self.socket.sendto(asked + reply[2:], who)


def _ask(monkeypatch, server, timeout_s=2.0):
    monkeypatch.setattr(dnsquery, "PORT", server.socket.getsockname()[1])
    return dnsquery.ask("127.0.0.1", "example.com", timeout_s)


def test_a_server_that_answers(monkeypatch):
    with Server(answer("192.0.2.9", number=7), answer("192.0.2.1")) as server:
        reply = _ask(monkeypatch, server)
    check("its answer, past one to another question", reply.works and reply.addresses == ("192.0.2.1",),
          f"({reply})")


def test_a_server_that_refuses_does_not_work(monkeypatch):
    with Server(answer(code=5)) as server:
        reply = _ask(monkeypatch, server)
    check("refused", reply.code == 5 and not reply.works, f"({reply})")


def test_silence_is_no_answer_in_time(monkeypatch):
    with Server() as server:
        reply = _ask(monkeypatch, server, 0.2)
    check("nothing, after the wait", reply.code is None and not reply.works and reply.took_ms >= 150,
          f"({reply})")


def test_the_socket_is_closed_when_the_server_cannot_be_asked(monkeypatch):
    closed = []

    class Refusing:
        def connect(self, _where):
            raise OSError(101, "Network is unreachable")

        def close(self):
            closed.append(True)

    monkeypatch.setattr(dnsquery.socket, "socket", lambda *_a: Refusing())
    reply = dnsquery.ask("192.0.2.53", "example.com")
    check("an answer that says why, not an exception", reply.code is None and "unreachable" in reply.error)
    check("and nothing left open", closed == [True])
