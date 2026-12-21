"""The path ladder: a scenario that takes a call's ways through the network away one
at a time, then gives them all back.

A call between two computers (WebRTC and anything else that uses ICE) takes the best
way it finds: straight across the local network, then through the router to this
network's own public address and back in (STUN), then through a relay (TURN). Each
rung blocks one more of them - ``block_ip``, which drops traffic both ways - so a
session shows whether the program moves to the next way and how long it takes, and
the last rung opens everything again to show whether it comes back.

Pure: no window, no network, no file. The window (``gui/ladder_dialog.py``) and the
AI assistants' tool ``path_ladder`` (``mcp/plan.py``) build the same scenario here,
and the saved file is an ordinary scenario, so the command line runs it with
``--scenario`` like any other.

**Single addresses, never expressions.** The block field takes ``!``, ``*``, ranges
and networks, and in the block's list of alternatives ``!x`` or ``*`` means "every
address" while ``192.168.0.0/16`` takes in the router. One computer, one address, so
nothing typed here can block more than the computers it names.
"""
import ipaddress
from typing import List, NamedTuple, Sequence, Tuple

from .i18n import translate
from .ice import LAN, NAT, TURN
from .utils import canonical_ip, clock_duration

# Seconds each rung lasts. ICE gives up on a path after about 30 s without an answer
# (RFC 7675's consent freshness), and the program needs time to find the next one.
HOLD_DEFAULT = 60
HOLD_BOUNDS = (5, 3600)
# Addresses one field takes: a computer has an IPv4 address and a few IPv6 ones. Three
# full fields of the longest IPv6 addresses still make a block of fewer than 2000
# characters, the most a setting may hold in an AI assistant's call (mcp/plan.py).
MAX_ADDRESSES = 16

# The three fields, as the window labels them and the errors name them.
PEER, PUBLIC, RELAY = "ladder.peer", "ladder.public", "ladder.turn"


class LadderError(ValueError):
    """A ladder that cannot be built as asked. ``str()`` is the window's language;
    ``text(lang)`` any other (the AI assistants' tool speaks English)."""

    def __init__(self, key, field="", **args):
        self.user_key, self.field, self.user_args = key, field, args
        super().__init__(self.text(None))

    def text(self, lang):
        args = dict(self.user_args)
        if self.field:
            args["field"] = translate(self.field, lang)
        return translate(self.user_key, lang, **args)


class Rung(NamedTuple):
    """One step of the ladder: from ``at`` seconds, ``blocked`` addresses are cut.
    ``says`` (an i18n key) tells what the step does, and ``left`` (another, or "") what
    that leaves the call."""
    at: float
    blocked: Tuple[str, ...]
    says: str
    left: str = ""


def sentence(rung: Rung, lang=None) -> str:
    """What ``rung`` does and leaves, for the window (its language) or in ``lang``."""
    if not rung.left:
        return translate(rung.says, lang)
    return translate(rung.says, lang, left=translate(rung.left, lang))


# What is left of the ways past the local network: (the router's, a relay's) -> the key.
_LEFT = {(True, True): "ladder.left_both", (True, False): "ladder.left_router",
         (False, True): "ladder.left_relay", (False, False): "ladder.left_none"}


def _left(blocked, public, turn) -> str:
    """The key for what ``blocked`` leaves. By the addresses, not by the step: one
    address can be in two fields (a TURN server on the other computer, or behind this
    network's own address). A way whose field is empty is never blocked."""
    router, relay = (not way or not set(way) <= set(blocked) for way in (public, turn))
    return _LEFT[router, relay]


def addresses(text, field) -> List[str]:
    """``"192.168.1.20, fe80::1"`` -> the addresses in canonical form, duplicates
    dropped. Refuses anything that is not ONE computer: a network, a range, an
    expression, this computer itself, "any address", multicast and broadcast."""
    parts = [part.strip() for part in str(text or "").replace(";", ",").split(",")]
    parts = [part for part in parts if part]
    if len(parts) > MAX_ADDRESSES:
        raise LadderError("errors.ladder_too_many", field, limit=MAX_ADDRESSES)
    found: List[str] = []
    for part in parts:
        # A zone ("fe80::1%12") names the network card the address is reached
        # through. The block matches the address alone, so the zone goes.
        address = canonical_ip(part.split("%", 1)[0])
        if address is None:
            raise LadderError("errors.ladder_not_an_address", field, value=part)
        ip = ipaddress.ip_address(address)
        if (ip.is_loopback or ip.is_unspecified or ip.is_multicast
                or address == "255.255.255.255"):
            raise LadderError("errors.ladder_not_one_computer", field, value=part)
        if address not in found:
            found.append(address)
    return found


def hold_seconds(value) -> float:
    """How long a rung lasts, in seconds, within ``HOLD_BOUNDS``."""
    try:
        seconds = float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError):
        seconds = float("nan")
    low, high = HOLD_BOUNDS
    if not low <= seconds <= high:        # NaN fails both comparisons
        raise LadderError("errors.ladder_bad_hold", low=low, high=high)
    return seconds


def rungs(peer, public="", turn="", hold=HOLD_DEFAULT) -> List[Rung]:
    """The ladder for these addresses, one rung per ``hold`` seconds, and its end.

    A field left empty is a rung left out - the next one comes ``hold`` later, not
    after a pause - and an address already blocked by an earlier rung adds nothing,
    so a rung that would block nothing new is left out too.
    """
    seconds = hold_seconds(hold)
    others = addresses(peer, PEER)
    if not others:
        raise LadderError("errors.ladder_no_peer", PEER)
    own, relays = addresses(public, PUBLIC), addresses(turn, RELAY)
    steps = [Rung(0.0, (), "ladder.rung_open")]
    blocked: List[str] = []
    for way, says in ((others, "ladder.rung_peer"), (own, "ladder.rung_public"),
                      (relays, "ladder.rung_turn")):
        new = [a for a in way if a not in blocked]
        if new:
            blocked += new
            steps.append(Rung(seconds * len(steps), tuple(blocked), says,
                              _left(blocked, own, relays)))
    steps.append(Rung(seconds * len(steps), (), "ladder.rung_reopen"))
    # On the command line a session ends with its scenario: without a step after the
    # reopening it would be over at once, before the call could be seen coming back.
    steps.append(Rung(seconds * len(steps), (), "ladder.rung_end"))
    return steps


def scenario(steps: Sequence[Rung]) -> dict:
    """The scenario file for ``steps`` - each rung sets the block's addresses, and
    nothing else, so the block's ports and the rest of the form stay as they are."""
    return {"steps": [{"at": rung.at, "settings": {"block_ip": ", ".join(rung.blocked)}}
                      for rung in steps]}


def lines(steps: Sequence[Rung], lang=None) -> List[str]:
    """``["1:00  The other computer blocked: ..."]``, one per rung, for a preview."""
    return [f"{clock_duration(rung.at)}  {sentence(rung, lang)}" for rung in steps]


def suggestions(rows, public=None) -> Tuple[str, str, str]:
    """``(peer, public, turn)`` as text for the three fields, from what the
    Connections page saw: the addresses its calls checked on this network (LAN),
    this network's own public address (NAT) and the relays they used (TURN).
    ``public`` - the NAT and STUN tool's answer - is added to the public field.

    One pass over ``rows`` (``connections_snapshot(limit=None)``, unsorted); a field
    stops filling at ``MAX_ADDRESSES``, which the field would refuse past.
    """
    found: dict = {LAN: [], NAT: [], TURN: []}
    own = canonical_ip(public) if public else None
    if own is not None:
        found[NAT].append(own)
    for row in rows:
        bucket = found.get(row.get("ice"))
        if bucket is None or len(bucket) >= MAX_ADDRESSES:
            continue
        address = canonical_ip(row.get("remote_ip"))
        if address is not None and address not in bucket:
            bucket.append(address)
    return ", ".join(found[LAN]), ", ".join(found[NAT]), ", ".join(found[TURN])
