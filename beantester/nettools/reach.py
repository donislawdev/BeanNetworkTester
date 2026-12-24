"""One place on the network and how long it takes to answer - no tkinter.

What "Where is the problem?", "Compare servers" and "Lag under load" ask with. A place is an
address or a name, with a port when the person gave one. It is asked with a ping, and where
that is not answered with the opening of a TCP connection, which is closed at once: many
servers and whole company networks drop pings and work. Both take one trip there and back,
so their times can stand in one table.
"""
import ipaddress
import re
import socket
import time
from typing import NamedTuple, Optional

from .. import icmp
from . import Refused, names, ping, portscan

PING, TCP = "ping", "tcp"
WEB_PORTS = (443, 80)           # asked when a place does not answer ping and has no port
_PORT = re.compile(r"\d{1,5}\Z", re.ASCII)
REFUSALS = "tools.reach."


class Place(NamedTuple):
    typed: str                  # as the person wrote it
    target: ping.Target         # the address or the name of it
    port: int = 0               # 0: ping, or whatever answers

    @property
    def address(self):
        return self.target.address


class Answer(NamedTuple):
    ms: Optional[int] = None    # None: it did not answer
    how: str = PING
    port: int = 0


def parse(text):
    """What was typed as a Place, or ``Refused``: ``host``, ``host:port`` or ``[v6]:port``."""
    typed = (text or "").strip()
    host, port = typed, ""
    if typed.startswith("[") and "]" in typed:
        host, _bracket, rest = typed[1:].partition("]")
        port = rest[1:] if rest.startswith(":") else rest
        if rest and not port:
            raise Refused(REFUSALS + "bad_port", typed=typed)
    elif typed.count(":") == 1:
        host, _colon, port = typed.partition(":")
        if not port:
            raise Refused(REFUSALS + "bad_port", typed=typed)
    if port and (not _PORT.match(port) or not 0 < int(port) < 65536):
        raise Refused(REFUSALS + "bad_port", typed=typed)
    return Place(typed, ping.parse(host), int(port or 0))


def at(address):
    """The Place at an address this program knows itself, asked by whatever answers."""
    return Place(address, ping.Target(address, "", address))


def resolve(place, wanted=None):
    """The Place with its address: a name is looked up once. On a worker; ``Refused`` for a
    name nobody knows, and without an address when ``wanted()`` said no meanwhile."""
    return place._replace(target=ping.resolve(place.target, wanted=wanted))


def by_ping(address, wait_s=1.0):
    echo = icmp.echo(ipaddress.ip_address(address), int(wait_s * 1000))
    return Answer(echo.rtt_ms or 0) if echo.status == icmp.IP_SUCCESS else Answer()


def by_tcp(address, port, wait_s=1.0):
    """One TCP connection, opened and closed. A refusal is an answer: it came from there,
    and took the same trip - once Windows is told not to try again for two seconds, which
    would make such a server a silent one."""
    where = portscan.sockaddr(address, port)
    try:
        with socket.socket(socket.AF_INET if len(where) == 2 else socket.AF_INET6,
                           socket.SOCK_STREAM) as sock:
            sock.settimeout(wait_s)
            portscan.answer_refusals_at_once(sock, wait_s)
            started = time.perf_counter()
            code = sock.connect_ex(where)
            took = time.perf_counter() - started
    except OSError:                 # no socket at all
        return Answer(None, TCP, port)
    answered = portscan.classify(code).state in (portscan.OPEN, portscan.CLOSED)
    return Answer(round(took * 1000) if answered else None, TCP, port)


def measure(place, wait_s=1.0, how="", port=0, wanted=None):
    """Ask a Place once, the way that worked before (``how``, ``port``) or, the first time,
    with a ping and then with TCP - which is not begun once ``wanted()`` says no."""
    if place.port or how == TCP:
        return by_tcp(place.address, place.port or port, wait_s)
    answer = by_ping(place.address, wait_s)
    if answer.ms is not None or how == PING:
        return answer
    for web in WEB_PORTS:
        if wanted is not None and not wanted():
            break
        tried = by_tcp(place.address, web, wait_s)
        if tried.ms is not None:
            return tried
    return answer


def add(stats, answer):
    """Count an Answer in a ``ping.Stats``."""
    stats.add(icmp.Echo(icmp.IP_REQ_TIMED_OUT) if answer.ms is None
              else icmp.Echo(icmp.IP_SUCCESS, answer.ms))


def host_of(address, wanted=None):
    """The addresses a name has now, by the system's own lookup - or () when it finds none."""
    try:
        found = names.look_up(lambda: socket.getaddrinfo(address, None), wanted)
    except (OSError, UnicodeError):
        return ()
    return tuple(dict.fromkeys(where[0] for *_kind, where in found or ()))
