"""One question to one DNS server, over UDP - what tells a dead DNS server from a dead line.

The system's own lookup cannot: it answers from its cache for minutes after the server has
gone, and says "no such name" both for a name that does not exist and for a server that
never spoke. So this asks the server itself, and says what came back: an answer (with
addresses or without), a refusal, or silence.

Only what the caller needs is read out of the answer: whose answer it is, its code, and the
IPv4 addresses in it. The bytes come from the network, so every length is checked before it
is followed, and a compressed name is skipped, never expanded (RFC 1035, 4.1).
"""
import ipaddress
import secrets
import socket
import struct
import time
from typing import NamedTuple, Optional, Tuple

PORT = 53
TYPE_A, CLASS_IN = 1, 1
NO_ERROR, NO_SUCH_NAME = 0, 3
_HEAD = struct.Struct("!HHHHHH")        # id, flags, questions, answers, authorities, additional
_RECORD = struct.Struct("!HHIH")        # type, class, time to live, length
_ANSWER, _RECURSION = 0x8000, 0x0100
BIGGEST = 4096
LONGEST_LABEL = 63
LONGEST_NAME = 253


class Reply(NamedTuple):
    """What a server said. ``code`` None: nothing came back in time (or ``error`` says why)."""
    code: Optional[int] = None
    addresses: Tuple[str, ...] = ()
    took_ms: int = 0
    error: str = ""

    @property
    def works(self):
        """The server does its job: it found the name, or knows that there is none."""
        return self.code in (NO_ERROR, NO_SUCH_NAME)


def question(name, number, kind=TYPE_A):
    """The bytes that ask for ``name``. ``ValueError`` for what is not a name."""
    labels = name.rstrip(".").encode("ascii").split(b".")
    if not name or len(name) > LONGEST_NAME or not all(0 < len(x) <= LONGEST_LABEL for x in labels):
        raise ValueError(f"not a host name: {name!r}")
    asked = b"".join(bytes([len(label)]) + label for label in labels) + b"\0"
    return _HEAD.pack(number, _RECURSION, 1, 0, 0, 0) + asked + struct.pack("!HH", kind, CLASS_IN)


def _after_name(data, at):
    """Where a name that starts at ``at`` ends. ``ValueError`` when it runs out of the data."""
    while at < len(data):
        length = data[at]
        if length & 0xC0 == 0xC0:       # a pointer to a name written before: two bytes, the end
            return at + 2
        at += 1 + length
        if not length:
            return at
    raise ValueError("a name runs past the end")


def read(data, number):
    """``(code, IPv4 addresses)`` of the answer to question ``number``, or None when these
    bytes are not that answer - another question's, a question, or damaged."""
    try:
        got, flags, questions, answers, _authorities, _additional = _HEAD.unpack_from(data)
        if got != number or not flags & _ANSWER:
            return None
        at, found = _HEAD.size, []
        for _ in range(questions):
            at = _after_name(data, at) + 4
        if at > len(data):
            return None                 # cut inside the question: it answers nothing
        for _ in range(answers):
            at = _after_name(data, at)
            kind, family, _ttl, length = _RECORD.unpack_from(data, at)
            at += _RECORD.size
            if at + length > len(data):
                break                   # cut on the way (a long answer over UDP): what is whole
            if (kind, family, length) == (TYPE_A, CLASS_IN, 4):
                found.append(str(ipaddress.IPv4Address(data[at:at + 4])))
            at += length
        return flags & 0xF, tuple(found)
    except (struct.error, ValueError):
        return None


def _connected(address):
    """A UDP socket that takes datagrams from this server alone."""
    sock = socket.socket(socket.AF_INET6 if address.version == 6 else socket.AF_INET,
                         socket.SOCK_DGRAM)
    try:
        sock.connect((str(address), PORT))
    except OSError:
        sock.close()
        raise
    return sock


def _answer(sock, number, ends, clock):
    """The answer to question ``number``, past any that is another question's.
    ``TimeoutError`` at ``ends``."""
    while (left := ends - clock()) > 0:
        sock.settimeout(left)
        answer = read(sock.recv(BIGGEST), number)
        if answer is not None:
            return answer
    raise TimeoutError


def ask(server, name, timeout_s=2.0, clock=time.monotonic):
    """Ask ``server`` (an address) for ``name`` once. On a worker; never raises for what
    the network does. Only the server's own answer to this question counts: the socket is
    connected to it, and the number is random."""
    number = secrets.randbelow(1 << 16)
    packet = question(name, number)
    address = ipaddress.ip_address(server)
    started = clock()

    def took():
        return round((clock() - started) * 1000)

    try:
        with _connected(address) as sock:
            sock.send(packet)
            code, found = _answer(sock, number, started + timeout_s, clock)
    except TimeoutError:
        return Reply(took_ms=took())
    except OSError as exc:
        return Reply(took_ms=took(), error=str(exc))
    return Reply(code, found, took())
