"""The system's neighbour table: which addresses of a network answer, and with which MAC.

What ``arp -a`` and ``ip neigh`` show. The system fills it by itself whenever something is
sent to an address of the same network, and a device answers that question even when it
drops pings - it could not be reached at all otherwise. This module only READS the table;
who sends, and to what, is ``nettools/devices.py``'s.

What a state is worth (measured 2026-12-24, Windows 11 and Ubuntu):

* ``MET``: the device answered moments ago (reachable), or the entry is fixed (permanent);
* ``KNOWN``: it answered once, and the system has not asked again yet. A device that had left
  still read this for 7.8 s after a datagram, one that was there became ``MET`` after 5.1 s,
  so this is NOT a proof that it is there now;
* ``ABSENT``: asked, and nothing came back (about 3 s for an address never seen).
"""
import ctypes
import ipaddress
import struct
import sys
from typing import Dict, NamedTuple

from . import netlink, rtnetlink

MET, KNOWN, ABSENT = "met", "known", "absent"
MAX_ROWS = 65536                # a table bigger than this is not one: the read went wrong
MAC_BYTES = 6                   # Ethernet's and Wi-Fi's; other links' addresses name no maker


class Neighbour(NamedTuple):
    state: str
    mac: str = ""               # "AA-BB-CC-DD-EE-FF", as Adapters shows it; "" for none


def mac_text(raw):
    """A hardware address as the whole program writes it, "" for one of another length or
    one of only zeros (what a tunnel has)."""
    raw = bytes(raw)
    return raw.hex("-").upper() if len(raw) == MAC_BYTES and any(raw) else ""


# -- Windows ------------------------------------------------------------------------- #
AF_INET = 2
# NL_NEIGHBOR_STATE (Learn): unreachable, incomplete, probe, delay, stale, reachable, permanent.
WINDOWS_STATES = {0: ABSENT, 1: ABSENT, 2: KNOWN, 3: KNOWN, 4: KNOWN, 5: MET, 6: MET}


class _Row(ctypes.Structure):
    """MIB_IPNET_ROW2 (Learn): 88 bytes, a SOCKADDR_INET first."""
    _fields_ = [("address", ctypes.c_ubyte * 28), ("index", ctypes.c_uint32),
                ("luid", ctypes.c_uint64), ("mac", ctypes.c_ubyte * 32),
                ("mac_length", ctypes.c_uint32), ("state", ctypes.c_uint32),
                ("flags", ctypes.c_uint32), ("reachable_ms", ctypes.c_uint32)]


_FIRST_ROW = 8                  # MIB_IPNET_TABLE2: a ULONG count, then rows on 8 bytes


def _iphlpapi():
    """iphlpapi with prototypes for the two calls made here; None off Windows. Both take
    pointers, which ctypes would pass as 32-bit ints (``tests/test_native_prototypes.py``)."""
    if not sys.platform.startswith("win"):
        return None
    return _declared(ctypes.WinDLL("iphlpapi.dll"))  # pragma: no cover - Windows only (the DLL)


def _declared(lib):
    lib.GetIpNetTable2.argtypes = [ctypes.c_ushort, ctypes.POINTER(ctypes.c_void_p)]
    lib.GetIpNetTable2.restype = ctypes.c_uint32
    lib.FreeMibTable.argtypes = [ctypes.c_void_p]
    lib.FreeMibTable.restype = None
    return lib


class _Windows:
    """The table through iphlpapi, which is injectable: the walk runs in tests anywhere."""

    def __init__(self, iphlpapi=None):
        self.iphlpapi = iphlpapi if iphlpapi is not None else _iphlpapi()

    def rows(self):
        """``(adapter index, address, Neighbour)`` of every IPv4 neighbour."""
        table = ctypes.c_void_p()
        code = self.iphlpapi.GetIpNetTable2(AF_INET, ctypes.byref(table))
        if code or not table.value:
            raise OSError(code or -1, "GetIpNetTable2 gave no table")
        try:
            count = ctypes.c_uint32.from_address(table.value).value
            if count > MAX_ROWS:
                raise OSError(-1, f"GetIpNetTable2 counted {count} rows")
            # Copied out row by row before the table is freed: it is the system's memory.
            rows = (_Row * count).from_address(table.value + _FIRST_ROW)
            return [(int(row.index), str(ipaddress.IPv4Address(bytes(row.address[4:8]))),
                     Neighbour(WINDOWS_STATES.get(row.state, ABSENT),
                               mac_text(row.mac[:min(row.mac_length, len(row.mac))])))
                    for row in rows]
        finally:
            self.iphlpapi.FreeMibTable(table)


# -- Linux --------------------------------------------------------------------------- #
RTM_GETNEIGH = 30
_NEIGHBOUR = struct.Struct("=BBHiHBB")   # ndmsg: family, two pads, adapter, state, flags, type
NDA_DST, NDA_LLADDR = 1, 2
# NUD_* (linux/neighbour.h): incomplete, reachable, stale, delay, probe, failed, noarp, permanent.
LINUX_STATES = {0x01: ABSENT, 0x02: MET, 0x04: KNOWN, 0x08: KNOWN, 0x10: KNOWN, 0x20: ABSENT,
                0x40: MET, 0x80: MET}


class _Linux:
    """The table through rtnetlink, as ``ip neigh`` reads it."""

    def __init__(self, talk=rtnetlink.exchange):
        self.talk = talk

    def rows(self):
        body = _NEIGHBOUR.pack(rtnetlink.LINUX_AF_INET, 0, 0, 0, 0, 0, 0)
        out = []
        for payload in rtnetlink.dump(RTM_GETNEIGH, body, self.talk, "neighbours")[0]:
            family, _a, _b, index, state, _flags, _type = netlink.unpacked(
                _NEIGHBOUR, payload, "a neighbour")
            found = {a.kind: a.value for a in netlink.attributes(payload, _NEIGHBOUR.size)}
            address = found.get(NDA_DST, b"")
            if family == rtnetlink.LINUX_AF_INET and len(address) == 4:
                out.append((index, str(ipaddress.IPv4Address(address)),
                            Neighbour(LINUX_STATES.get(state, ABSENT),
                                      mac_text(found.get(NDA_LLADDR, b"")))))
        return out


# -- what the tools ask ----------------------------------------------------------------- #
def supported():
    return sys.platform.startswith(("win", "linux"))


def _system():
    return _Linux() if sys.platform.startswith("linux") else _Windows()


def read(index, system=None) -> Dict[str, Neighbour]:
    """``{address: Neighbour}`` of the adapter numbered ``index`` (IPv4). Any program may
    ask, no administrator rights. Raises ``OSError`` when the system gives no table."""
    return {address: neighbour for at, address, neighbour in (system or _system()).rows()
            if at == index}
