"""Local port -> owning process, fast enough for the packet hot path.

WinDivert gives us a packet, never a PID: everything the tool knows about
"which process does this packet belong to" comes from mapping the packet's
LOCAL port onto the socket table. That mapping is a moving target - a browser
opens and closes sockets continuously - so it has to be rebuilt often, which
means it has to be *cheap*.

Two implementations, picked at runtime:

* **Windows (default)** - ``iphlpapi.GetExtendedTcpTable`` /
  ``GetExtendedUdpTable`` through ctypes, for IPv4 **and** IPv6. One syscall per
  table, a few hundred microseconds, no per-process work at all.
* **fallback** - ``psutil.net_connections()``; correct everywhere, but it
  enumerates every socket in the system and is an order of magnitude slower.
  Used off Windows, in the tests, and whenever the native call fails.

Process names (and parent PIDs, needed to follow a process TREE - see
``targeting.py``) are resolved lazily and only for the PIDs that actually own a
socket, then cached: that is a few dozen processes instead of the several
hundred ``psutil.process_iter()`` would walk on every refresh.

Nothing here raises: a lookup that cannot be answered returns ``None`` /
``""``, because the callers sit in the capture loop.

The one exception is :func:`socket_rows`, the WHOLE socket table for the Tools
tab: every row, listeners and closing sockets included, read on a click by a
worker thread and never by the packet path. It raises
:class:`SocketTableUnavailable` when nothing can be read at all, because the
person looking at an empty table must be told it is not an empty machine.
"""
import contextlib
import ipaddress
import sys
import threading
import time
from typing import NamedTuple

from . import crashlog

REFRESH_S = 0.30          # a routine rebuild of the port table
MISS_REFRESH_S = 0.05     # a rebuild forced by an unknown port (rate limited)
INFO_TTL_S = 30.0         # how long a pid -> (name, ppid) entry survives unused

_AF_INET = 2
_AF_INET6 = 23            # AF_INET6 on Windows (NOT the POSIX 10)
_TCP_TABLE_OWNER_PID_ALL = 5
_UDP_TABLE_OWNER_PID = 1
# The same tables with each socket's bind time and owner data (``socket_rows``).
_TCP_TABLE_OWNER_MODULE_ALL = 8
_UDP_TABLE_OWNER_MODULE = 2
_MODULE_SIZE = 16           # TCPIP_OWNING_MODULE_SIZE: OwningModuleInfo's ULONGLONGs
_TCPIP_OWNER_MODULE_INFO_BASIC = 0
# FILETIME counts 100 ns steps from 1601-01-01; Unix time starts this much later.
_FILETIME_EPOCH_S = 11_644_473_600
_ERROR_INSUFFICIENT_BUFFER = 122


def _put(out, owners, port, pid):
    """Install one socket row into the flat map, remembering the owner it evicts.

    The flat ``port -> pid`` map keeps the LAST row (see ``port_pid_map``), and
    ``owners`` collects the losers so that collapse can be reported instead of
    happening in silence. ONE function, called by both the native walk and the
    psutil fallback: written inline in both, the rule would drift the first time
    somebody edited one of them - and the two would then disagree about which
    ports are shared depending on which path the machine took.

    Nothing is allocated unless a port really has two owners, so the common row
    costs one extra ``dict.get``.
    """
    if owners is not None:
        previous = out.get(port)
        if previous is not None and previous != pid:
            owners.setdefault(port, {previous}).add(pid)
    out[port] = pid


def _swap16(value):
    """The socket tables store ports in network byte order inside a DWORD."""
    return ((value & 0xFF) << 8) | ((value >> 8) & 0xFF)


# -- the whole socket table (the Tools tab) ------------------------------------ #
class SocketRow(NamedTuple):
    """One socket, as the Tools tab shows it. Built on a worker, never on the packet path."""
    proto: str                  # "TCP" / "UDP"
    family: int                 # 4 / 6
    local_ip: str
    local_port: int
    remote_ip: str              # "" for UDP and for no far end (see _tcp4_row)
    remote_port: int | None
    state: str                  # a TCP_STATES name; "" for UDP
    pid: int | None             # 0: owned by no process (TIME_WAIT); None: the OS would not say
    created: float | None = None    # time.time() of the bind; None where the system
                                    # does not say (Linux: no such field) or says 0
    owner: bytes | None = None  # the system's own row, for ``owner_module`` - only
                                # when ``socket_rows(owners=True)`` asked for it


def table_of(proto, version):
    """The name of the socket table a row is read from - "tcp/v4", "tcp/v6", "udp/v4"
    or "udp/v6" - which is how ``socket_rows`` names a table that failed. ``proto`` in
    either case ("TCP" is a ``SocketRow``'s), ``version`` 4 or 6."""
    return f"{proto.lower()}/v{version}"


_IP_VERSION = {_AF_INET: 4, _AF_INET6: 6}


class SocketTableUnavailable(Exception):
    """No socket table could be read at all. ``reason``: "denied" or "missing"."""

    def __init__(self, reason, detail=""):
        super().__init__(detail or reason)
        self.reason = reason


# MIB_TCP_STATE (tcpmib.h), numbered as Microsoft Learn documents it for
# MIB_TCPROW_OWNER_PID and MIB_TCP6ROW_OWNER_PID, named the way RFC 793 and
# Windows' own netstat spell them. psutil spells four of them its own way
# (_PSUTIL_STATES), so both paths end in the same words and one search finds both.
TCP_STATES = {1: "CLOSED", 2: "LISTEN", 3: "SYN_SENT", 4: "SYN_RECEIVED",
              5: "ESTABLISHED", 6: "FIN_WAIT_1", 7: "FIN_WAIT_2", 8: "CLOSE_WAIT",
              9: "CLOSING", 10: "LAST_ACK", 11: "TIME_WAIT", 12: "DELETE_TCB"}
_PSUTIL_STATES = {"SYN_RECV": "SYN_RECEIVED", "FIN_WAIT1": "FIN_WAIT_1",
                  "FIN_WAIT2": "FIN_WAIT_2", "CLOSE": "CLOSED"}


def _tcp_state(number):
    """A state's name; a number Learn does not list is shown as the number itself."""
    number = int(number)
    return TCP_STATES.get(number, str(number))


def _ipv4(value):
    """A DWORD holding an ``in_addr``: the first octet is the LOW byte."""
    return f"{value & 0xFF}.{(value >> 8) & 0xFF}.{(value >> 16) & 0xFF}.{(value >> 24) & 0xFF}"


def _ipv6(raw, scope):
    """16 bytes in network order, plus the scope for a link-local address.

    The scope id is taken AS IT IS. Learn says it is in network byte order; it is
    not - MEASURED 2026-09-23 (Win11): a UDP socket bound to fe80::...%12 has
    12 in its row, and the byte-swapped value would be 201326592.
    """
    text = str(ipaddress.IPv6Address(bytes(raw)))
    return f"{text}%{int(scope)}" if scope else text


# A far end of all zeros is no far end: nobody is at 0.0.0.0:0. That is a listener,
# or a socket bound and not connected yet, and its remote half is left empty rather
# than shown as the zeros the row holds.
#
# 🔴 Decided by the far end ITSELF, not by the state's name. Until 2026-11-10 it was
# "empty when the state is LISTEN", after Learn's "the remote half of a listener has
# no meaning" (MIB_TCPROW_OWNER_PID). Two measurements moved it:
#
# * a healthy Windows (Server 2025, build 26100): LISTEN in 1400 rows of 1400 held
#   zeros there, and no other state did - so on such a machine the two rules give
#   the same rows;
# * a Windows 11 Insider build (26300.9818): every way of asking for the table, and
#   the system's own netstat, gave the state column wrong on most calls - listeners
#   up for days as 0, CLOSED or FIN_WAIT_1, connected sockets as LISTEN. By the
#   state's name the same socket then had a far end on one read and none on the
#   next: two different rows to a table that says what changed
#   (``nettools/sockets.py``), and a connection shown without its far end.
#
# The state column still says what the system said. Probes: ``internal_tools``
# ``2026-11-10-sockets-monitor``.
def _created(filetime):
    """``time.time()`` of a row's ``liCreateTimestamp`` (a FILETIME of the bind,
    Learn: MIB_TCPROW_OWNER_MODULE); None for 0, which the system gives when it does
    not say. MEASURED 2026-11-11: a listener read 0.2 ms from its bind, one row in
    182 held 0 (``internal_tools`` probes ``2026-11-11-sockets-slice2``)."""
    return filetime / 1e7 - _FILETIME_EPOCH_S if filetime > 0 else None


def _tcp4_row(row, owners=False):
    idle = not (row.dwRemoteAddr or row.dwRemotePort & 0xFFFF)
    return SocketRow("TCP", 4, _ipv4(row.dwLocalAddr), _swap16(row.dwLocalPort & 0xFFFF),
                     "" if idle else _ipv4(row.dwRemoteAddr),
                     None if idle else _swap16(row.dwRemotePort & 0xFFFF),
                     _tcp_state(row.dwState), int(row.dwOwningPid),
                     _created(row.liCreateTimestamp), bytes(row) if owners else None)


def _tcp6_row(row, owners=False):
    idle = not (any(row.ucRemoteAddr) or row.dwRemotePort & 0xFFFF)
    return SocketRow("TCP", 6, _ipv6(row.ucLocalAddr, row.dwLocalScopeId),
                     _swap16(row.dwLocalPort & 0xFFFF),
                     "" if idle else _ipv6(row.ucRemoteAddr, row.dwRemoteScopeId),
                     None if idle else _swap16(row.dwRemotePort & 0xFFFF),
                     _tcp_state(row.dwState), int(row.dwOwningPid),
                     _created(row.liCreateTimestamp), bytes(row) if owners else None)


def _udp4_row(row, owners=False):
    return SocketRow("UDP", 4, _ipv4(row.dwLocalAddr), _swap16(row.dwLocalPort & 0xFFFF),
                     "", None, "", int(row.dwOwningPid),
                     _created(row.liCreateTimestamp), bytes(row) if owners else None)


def _udp6_row(row, owners=False):
    return SocketRow("UDP", 6, _ipv6(row.ucLocalAddr, row.dwLocalScopeId),
                     _swap16(row.dwLocalPort & 0xFFFF), "", None, "",
                     int(row.dwOwningPid),
                     _created(row.liCreateTimestamp), bytes(row) if owners else None)


_ROW_CONVERTERS = {("tcp", _AF_INET): _tcp4_row, ("tcp", _AF_INET6): _tcp6_row,
                   ("udp", _AF_INET): _udp4_row, ("udp", _AF_INET6): _udp6_row}


def _module_row(pid_row):
    """The OWNER_MODULE row of a table, built from its OWNER_PID row (Learn,
    ``MIB_TCPROW_OWNER_MODULE`` and its three siblings): the same fields, then the
    bind time, for UDP a flags word, then the owner data ``owner_module`` hands
    back to the system. Windows x64 sizes: 160, 192, 160 and 176 bytes."""
    import ctypes

    names = [name for name, _type in pid_row._fields_]
    tail = [("liCreateTimestamp", ctypes.c_longlong)]
    if "dwState" not in names:
        tail.append(("dwFlags", ctypes.c_int))      # UDP: SpecificPortBind, unused here
    tail.append(("OwningModuleInfo", ctypes.c_ulonglong * _MODULE_SIZE))
    return type(pid_row.__name__.replace("_PID", "_MODULE"), (ctypes.Structure,),
                {"_fields_": list(pid_row._fields_) + tail})


# -- native (Windows) --------------------------------------------------------- #
class _Native:
    """ctypes bindings for the two extended socket tables. Windows only.

    ``iphlpapi`` is injectable so the buffer walk can be tested on any platform:
    ``ctypes.wintypes`` imports on Linux too (MEASURED on CPython 3.14, where its
    DWORD is 8 bytes), and a fake that writes the table with these same structures
    reads back consistently. The layout itself is what Windows proves.
    """

    def __init__(self, iphlpapi=None):
        import ctypes
        from ctypes import wintypes

        self.ctypes = ctypes
        self.iphlpapi = iphlpapi if iphlpapi is not None else ctypes.WinDLL("iphlpapi.dll")

        class MIB_TCPROW_OWNER_PID(ctypes.Structure):
            _fields_ = [("dwState", wintypes.DWORD),
                        ("dwLocalAddr", wintypes.DWORD),
                        ("dwLocalPort", wintypes.DWORD),
                        ("dwRemoteAddr", wintypes.DWORD),
                        ("dwRemotePort", wintypes.DWORD),
                        ("dwOwningPid", wintypes.DWORD)]

        class MIB_TCP6ROW_OWNER_PID(ctypes.Structure):
            _fields_ = [("ucLocalAddr", ctypes.c_ubyte * 16),
                        ("dwLocalScopeId", wintypes.DWORD),
                        ("dwLocalPort", wintypes.DWORD),
                        ("ucRemoteAddr", ctypes.c_ubyte * 16),
                        ("dwRemoteScopeId", wintypes.DWORD),
                        ("dwRemotePort", wintypes.DWORD),
                        ("dwState", wintypes.DWORD),
                        ("dwOwningPid", wintypes.DWORD)]

        class MIB_UDPROW_OWNER_PID(ctypes.Structure):
            _fields_ = [("dwLocalAddr", wintypes.DWORD),
                        ("dwLocalPort", wintypes.DWORD),
                        ("dwOwningPid", wintypes.DWORD)]

        class MIB_UDP6ROW_OWNER_PID(ctypes.Structure):
            _fields_ = [("ucLocalAddr", ctypes.c_ubyte * 16),
                        ("dwLocalScopeId", wintypes.DWORD),
                        ("dwLocalPort", wintypes.DWORD),
                        ("dwOwningPid", wintypes.DWORD)]

        self.rows = {
            ("tcp", _AF_INET): MIB_TCPROW_OWNER_PID,
            ("tcp", _AF_INET6): MIB_TCP6ROW_OWNER_PID,
            ("udp", _AF_INET): MIB_UDPROW_OWNER_PID,
            ("udp", _AF_INET6): MIB_UDP6ROW_OWNER_PID,
        }
        self.module_rows = {key: _module_row(row) for key, row in self.rows.items()}
        self._counts = {}           # (proto, family) -> rows the table held last time

    def _table(self, proto, family, out, owners=None):
        """Append ``(port, pid)`` pairs of one table to ``out``.

        ``owners`` (optional) collects ``port -> {pid, ...}`` for the ports where
        more than one row claims the same number, which ``out`` cannot represent.
        """
        fetched = self._fetch(proto, family)
        if fetched is None:
            return False
        _buffer, rows = fetched             # held while the rows are read (see _fetch)
        for row in rows:
            port = _swap16(row.dwLocalPort & 0xFFFF)
            pid = int(row.dwOwningPid)
            if port and pid:
                # LAST ROW WINS, and that is unchanged - see port_pid_map for what
                # it costs and _put for how the discarded owner is remembered.
                _put(out, owners, port, pid)
        return True

    def _fetch(self, proto, family, module=False):
        """One table as ``(buffer, rows)``, or ``None`` when it would not answer.

        Shared by the capture-side map (``_table``) and the Tools tab's full table
        (``socket_rows``): one buffer walk, so a fix to it reaches both. ``module``
        asks for the OWNER_MODULE table (``socket_rows``): the same sockets, each
        with its bind time and owner data, 160-192 bytes a row instead of 24-56.
        MEASURED 2026-11-11: the same cost to read (0.36 against 0.33 ms for 94
        rows, 30 against 27 ms for 10 091). The capture side keeps the small one.

        🔴 The BUFFER comes back with the rows, and a caller keeps it referenced for
        as long as it reads them. ``rows`` is a ctypes VIEW over the buffer's
        memory; while this code lived inside one function the buffer was a local
        beside it and the question never came up. Handed out alone, the view would
        keep its memory alive only through ctypes' internal ``_objects`` chain -
        and a view over freed memory is a crash in the module the packet path
        leans on. An explicit reference costs nothing and depends on nothing.
        """
        import ctypes
        from ctypes import wintypes

        row_type = (self.module_rows if module else self.rows)[(proto, family)]
        call = (self.iphlpapi.GetExtendedTcpTable if proto == "tcp"
                else self.iphlpapi.GetExtendedUdpTable)
        if module:
            table_class = (_TCP_TABLE_OWNER_MODULE_ALL if proto == "tcp"
                           else _UDP_TABLE_OWNER_MODULE)
        else:
            table_class = (_TCP_TABLE_OWNER_PID_ALL if proto == "tcp"
                           else _UDP_TABLE_OWNER_PID)
        header = self._header(row_type)

        # Start from the size this table needed last time, with room to grow
        # (_roomy). The socket table is queried several times per second and its
        # size barely moves, so the first attempt normally fits and we skip the
        # grow-and-retry round trip.
        #
        # The BUFFER is deliberately not reused. A previous version stored it and
        # claimed to reuse it, but allocated a fresh one on every call anyway and
        # never read the stored one back - so the cache only pinned memory. Real
        # reuse was considered and rejected: it saves four allocations a few times
        # a second and buys aliasing between calls in ctypes code, which is a poor
        # trade in the module the packet path leans on.
        #
        # Remembered as a COUNT of rows, not bytes: the two kinds of row differ
        # sevenfold in size, and the same table is read with either.
        count = self._counts.get((proto, family))
        need = None if count is None else header + count * ctypes.sizeof(row_type)
        size = wintypes.DWORD(self._roomy(need, row_type) if need else 8192)
        for _ in range(6):                       # the table can grow between calls
            buffer = ctypes.create_string_buffer(size.value)
            rc = call(buffer, ctypes.byref(size), False, family, table_class, 0)
            if rc == 0:
                break
            if rc != _ERROR_INSUFFICIENT_BUFFER:
                return None
            size.value = self._roomy(size.value, row_type)
        else:
            return None

        count = ctypes.cast(buffer, ctypes.POINTER(wintypes.DWORD))[0]
        # What the table NEEDED, from its rows. Not the buffer: its headroom would
        # be padded again on every call. Not ``size`` either: on success Windows
        # writes the table's own size there - measured, but not documented.
        self._counts[(proto, family)] = count
        if not count:
            return buffer, ()
        rows = ctypes.cast(
            ctypes.byref(buffer, header),
            ctypes.POINTER(row_type * count)).contents
        return buffer, rows

    # Room on EVERY attempt, the first one included (external review P2-11). The
    # table can grow between the call that reports its size and the call that
    # fills it, and a buffer of exactly that size then fails again. MEASURED on
    # loopback with ~11 000 rows a second added: two walks of the table per read
    # with the exact size, one with this - and a walk that fails costs what one
    # that succeeds does (4.9 ms at 6 000 rows).
    HEADROOM_ROWS = 64

    def _roomy(self, size, row_type):
        """``size`` bytes plus a quarter and HEADROOM_ROWS rows more."""
        return size + size // 4 + self.HEADROOM_ROWS * self.ctypes.sizeof(row_type)

    def _header(self, row_type):
        """Where the rows start: after the DWORD count, padded to the row's own
        alignment - 8 for the OWNER_MODULE rows, whose LARGE_INTEGER the compiler
        aligns, so their first row is at 8 and not at 4 (C layout of
        ``MIB_TCPTABLE_OWNER_MODULE``)."""
        from ctypes import wintypes
        return max(self.ctypes.sizeof(wintypes.DWORD), self.ctypes.alignment(row_type))

    FAMILY_NAMES = {_AF_INET: "v4", _AF_INET6: "v6"}

    def socket_rows(self, owners=False):
        """Every row of the four tables as ``SocketRow``, and the tables that failed.

        Unlike ``port_pid_map`` nothing is dropped: the row with PID 0 is a socket
        in TIME_WAIT, which no process owns any more (measured on a loopback
        connection closed a moment earlier), and a port several processes hold is
        several rows. The capture side skips those because it needs one owner per
        port; a person asking "who holds 8080?" needs all of them.

        Read from the OWNER_MODULE tables, so each row says when it was bound.
        ``owners`` keeps each row's own bytes too (``SocketRow.owner``), copied out
        of the buffer - it is freed when this returns - for ``owner_module``.
        """
        rows, failed = [], []
        for proto in ("tcp", "udp"):
            for family in (_AF_INET, _AF_INET6):
                fetched = self._fetch(proto, family, module=True)
                if fetched is None:
                    failed.append(table_of(proto, _IP_VERSION[family]))
                    continue
                _buffer, table = fetched        # held while the rows are read
                convert = _ROW_CONVERTERS[(proto, family)]
                rows.extend(convert(row, owners) for row in table)
        return rows, failed

    def owner_module(self, row):
        """The module that bound ``row``'s socket, as the system names it (Learn,
        ``GetOwnerModuleFromTcpEntry`` and its three siblings): a service's name
        for a socket of svchost.exe, else mostly the program's own. "" when the
        row carries no owner data or the system will not say - it answers an
        empty name for a protected program to a process without administrator
        rights, and ERROR_NOT_FOUND for PID 0."""
        ctypes = self.ctypes
        if not row.owner:
            return ""
        key = (row.proto.lower(), _AF_INET if row.family == 4 else _AF_INET6)
        entry = self.module_rows[key].from_buffer_copy(row.owner)
        call = getattr(self.iphlpapi, _OWNER_CALLS[key])
        size = ctypes.c_uint32(_OWNER_BUFFER)
        for _ in range(2):              # names are short: the first buffer fits
            buffer = ctypes.create_string_buffer(size.value)
            code = call(ctypes.byref(entry), _TCPIP_OWNER_MODULE_INFO_BASIC, buffer,
                        ctypes.byref(size))
            if code != _ERROR_INSUFFICIENT_BUFFER:
                break
        if code != 0:
            return ""
        # TCPIP_OWNER_MODULE_BASIC_INFO: two pointers to strings inside ``buffer``.
        name = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_wchar_p))[0]
        return (name or "").strip()

    def port_pid_map(self, owners=None):
        """``{local port: pid}`` from all four socket tables, or ``None``.

        🔴 **The key is the port NUMBER ALONE, and that loses information.** The
        four tables (tcp/v4, tcp/v6, udp/v4, udp/v6) are merged into one flat dict
        in that order, so a port claimed by several rows keeps only the LAST one:
        UDP overwrites TCP, v6 overwrites v4, and within one table the winner is
        whatever order ``iphlpapi`` returned. This is not a corner case on a real
        machine - MEASURED 2026-07-30 (Win11, 50 samples): **4 of 127 port numbers
        had conflicting owners**, and udp/v4:5353 (mDNS) had FIVE at once -
        svchost, Spotify, adb and msedge twice. Also 68 (DHCP), 1900 (SSDP) and
        49664, where TCP lsass and UDP svchost collide across protocols.

        Most of that is NOT fixable by a richer key: three of the four are genuine
        ``SO_REUSEADDR`` sharing inside ONE table, where the local port simply does
        not identify the owner. See the ADR in PROJECT_NOTES ("Zachowania
        ZAMIERZONE") for the options measured and rejected.

        So the collapse stays, and ``owners`` (optional) is how it stops being
        SILENT: pass a dict and it collects ``port -> {pid, ...}`` for exactly the
        ports where a winner had to be picked. Callers turn that into the warning a
        user can act on (see ``targeting.ports_shared_with_others``).

        A PARTIAL result is still returned. Dropping to psutil because one table
        of four stopped answering would trade a possible gap for a certain
        slowdown, and the native path is what makes live targeting affordable at
        all - so the gap is the better risk.

        What it must not be is SILENT. A table that stops answering means sockets
        this tool can no longer see, and a socket it cannot see is traffic the user
        asked to impair sailing through untouched - which looks exactly like "the
        application coped". The key carries WHICH tables failed. Recorded EVERY
        time, and the crash log counts repeats: ``once()`` kept the first per
        PROCESS, so a later session's failure left no trace - and this is not the
        packet path, ``PortTable.refresh`` runs on the resolver, the watchdog and at
        START (external review P2-11). When NONE answers the caller stops asking
        for the rest of the program, which used to happen without a word.
        """
        out = {}
        failed = []
        for proto in ("tcp", "udp"):
            for family in (_AF_INET, _AF_INET6):
                if not self._table(proto, family, out, owners):
                    failed.append(f"{proto}/{self.FAMILY_NAMES[family]}")
        if failed:
            error = RuntimeError(
                "socket table(s) did not answer: " + ", ".join(failed)
                + ("; none did, psutil answers from now on" if len(failed) == 4
                   else "; the port map may be incomplete"))
            crashlog.note(error, "portmap.native." + ".".join(failed))
        if len(failed) == 4:
            return None                  # nothing answered at all: let psutil try
        return out


def _make_native():
    if not sys.platform.startswith("win"):
        return None
    try:
        return _Native()
    except Exception:                                    # pragma: no cover
        return None


# The call that names a row's owner, per table (Learn), and the first buffer it is
# given: the structure plus a name and a path, which for a service is its name too.
_OWNER_CALLS = {("tcp", _AF_INET): "GetOwnerModuleFromTcpEntry",
                ("tcp", _AF_INET6): "GetOwnerModuleFromTcp6Entry",
                ("udp", _AF_INET): "GetOwnerModuleFromUdpEntry",
                ("udp", _AF_INET6): "GetOwnerModuleFromUdp6Entry"}
_OWNER_BUFFER = 1024
# The one _Native that names owners, made when first asked (None off Windows).
_OWNER_API: list[_Native | None] = []


def owner_module(row):
    """The module that bound ``row`` (a ``SocketRow`` read with ``owners=True``):
    for a socket of svchost.exe, the service it belongs to ("Dnscache"). "" for a
    row without owner data - any row off Windows - and when the system will not
    say. Runs on a worker. Its own ``_Native``, never the capture side's.

    A failure is the program's or the binding's, not the person's, and a missing
    service name is not worth a failed read: it goes to the crash log, and the row
    shows its process alone.
    """
    if not row.owner:
        return ""
    try:
        if not _OWNER_API:
            _OWNER_API.append(_make_native())
        native = _OWNER_API[0]
        return native.owner_module(row) if native is not None else ""
    except Exception as exc:
        crashlog.note(exc, "portmap.owner_module")
        return ""


# -- fallback (psutil) --------------------------------------------------------- #
def _psutil_port_pid_map(owners=None):
    """Same shape - and the same collapse - as the native path. See port_pid_map."""
    try:
        import psutil
    except ImportError:
        return None          # a supported state, not a fault: nothing to record
    try:
        out = {}
        for conn in psutil.net_connections(kind="inet"):
            laddr, pid = conn.laddr, conn.pid
            if not laddr or not pid:
                continue
            port = laddr.port if hasattr(laddr, "port") else laddr[1]
            if port:
                _put(out, owners, int(port), int(pid))
        return out
    except Exception as _exc:
        # The LAST resort for the whole port map. Silence here is
        # indistinguishable from a machine with no sockets open, and what reads
        # it is the targeting gate - so a failure looked exactly like "the
        # process you targeted owns nothing". note(), not once(): this is the
        # refresh path, not the packet path (convention 30).
        crashlog.note(_exc, "portmap.psutil.ports")
        return None


def _psutil_row(proto, conn):
    """One psutil connection as a ``SocketRow``, in the native path's words."""
    laddr = conn.laddr or ("", 0)
    raddr = conn.raddr or ()
    state = _PSUTIL_STATES.get(conn.status, conn.status) if proto == "TCP" else ""
    blank = state == "LISTEN" or not raddr
    local_ip = str(laddr[0])
    pid = conn.pid
    # Linux keeps no file for a socket in TIME_WAIT, so psutil names no process for
    # it, even to root (measured 2026-10-28, WSL, as a user and as root). No process
    # owns it any more, which the native path says with PID 0 - and so does the help.
    if pid is None and state == "TIME_WAIT":
        pid = 0
    return SocketRow(proto, 6 if ":" in local_ip else 4, local_ip, int(laddr[1]),
                     "" if blank else str(raddr[0]), None if blank else int(raddr[1]),
                     state, None if pid is None else int(pid))


def _psutil_socket_rows():
    """Every TCP and UDP socket through psutil (off Windows, or the native path failed).

    Raises instead of answering empty: see :func:`socket_rows`. Another account's
    socket may carry no PID - psutil leaves ``pid`` as None when the OS will not
    say, which on Linux is any socket that is not ours unless we run as root, and one
    that no process holds any more, as a closing connection (``_psutil_row`` makes
    TIME_WAIT's PID 0).
    """
    try:
        import psutil
    except ImportError:
        raise SocketTableUnavailable(
            "missing", "there is no socket table to read here: psutil is not installed"
        ) from None
    try:
        found = [("TCP", conn) for conn in psutil.net_connections(kind="tcp")]
        found += [("UDP", conn) for conn in psutil.net_connections(kind="udp")]
    except psutil.AccessDenied as exc:
        raise SocketTableUnavailable(
            "denied", "the system refused to list its sockets - reading them may need "
                      f"administrator rights ({exc})") from exc
    return [_psutil_row(proto, conn) for proto, conn in found]


def socket_rows(owners=False):
    """``(rows, failed)``: every TCP and UDP socket on this machine, one row each.

    ``owners``: each native row also carries its own bytes, for ``owner_module``
    (the Sockets tool; TCP health and a reset do not ask). psutil has none.

    For the Tools tab, read on a click by a worker; the packet path never comes
    here (``tests/test_hot_path.py`` watches both routes). A NEW ``_Native`` per
    call, never ``default_table()``'s: nothing is shared with the capture side -
    not the size hints, and not the switch that retires a broken native path for
    the rest of a session.

    ``failed`` names the tables that would not answer when the others did; the
    rows are still the rows. When none answers, psutil is asked; when that cannot
    answer either, :class:`SocketTableUnavailable` - an empty list would read as
    "no sockets", which is a claim about the machine this code cannot make.
    """
    native = _make_native()
    if native is not None:
        rows, failed = native.socket_rows(owners)
        if len(failed) < len(_ROW_CONVERTERS):
            return rows, failed
    return _psutil_socket_rows(), []


def process_names():
    """``{pid: name}`` for every process, from ONE snapshot, touching no cache.

    The Tools tab names its rows this way and not through ``PortTable.info``:
    writing into that cache would change what targeting reads (entries from a
    snapshot carry no start time, so they are checked by age instead). The
    snapshot names every process WITHOUT opening it - MEASURED 2026-09-23 without
    administrator rights: all 38 PIDs owning a socket named, ``System`` included.
    """
    return {pid: entry[0] for pid, entry in _process_table().items()}


def process_table():
    """``{pid: (name, ppid, created)}`` for every process, from ONE snapshot,
    touching no cache.

    ``process_names`` with each process's parent: the running programs as an
    assistant is shown them (``mcp/machine.py``), and the tree it finds its own
    app in (``mcp/selfcut.py``). A ppid is only the number the parent had, and a
    freed number may belong to a newer process by now: ``created`` (seconds since
    the epoch, None where the fast snapshot carries none) lets a reader see a
    "parent" that started after its child, as ``PortTable.ancestors`` does.
    """
    return dict(_process_table())


def _psutil_process_table():
    """``{pid: (name, ppid, created)}`` for every process (the slow, portable path)."""
    try:
        import psutil
    except ImportError:
        return {}            # a supported state, not a fault: nothing to record
    try:
        table = {}
        for proc in psutil.process_iter(["pid", "name", "ppid", "create_time"]):
            info = getattr(proc, "info", None) or {}
            pid = info.get("pid")
            if pid is None:
                continue
            table[int(pid)] = (str(info.get("name") or ""), info.get("ppid"),
                               info.get("create_time"))
        return table
    except Exception as _exc:
        # The whole process table, so silence turns every row's process into "?"
        # - the symptom this module exists to prevent, reported as if no name
        # could be resolved rather than as a failure to resolve them.
        crashlog.note(_exc, "portmap.psutil.processes")
        return {}


# Off on non-Windows and in tests (which fake psutil); the fixtures flip it.
_ALLOW_NATIVE_PROCESSES = sys.platform.startswith("win")


def _toolhelp_process_table():
    """``{pid: (name, ppid, None)}`` from a CreateToolhelp32Snapshot, or ``None``.

    This reads the name and parent PID of EVERY process in one call WITHOUT opening
    any of them. That is the whole point: it is fast (~6 ms for 350 processes,
    measured, against ~2.6 s for ``psutil.process_iter``) AND it names HARDENED
    processes - Chrome's network service, some services - that refuse the OpenProcess
    a per-PID ``psutil.Process(pid)`` needs, and so had NO name at all before. That
    gap is why targeting ``chrome`` by NAME resolved to nothing while targeting its
    PID worked: PID matching needs no name, name matching does. It gives no start
    time: the first full ``PortTable.info`` of such an entry reads one through the
    process's own handle (``_stamped``), and one that will not open falls back to the
    TTL, the unverifiable-env path.

    The WIDE entry points, so a name is the name the file has. The ANSI pair this
    used to call converts it to the system code page first: a character that page
    lacks came back as ``?`` (an ``Ω`` under code page 1252), and under the UTF-8
    code page a long non-ASCII name overran the 260-byte field and came back cut
    off (measured: 129 characters, 279 bytes, no ``.exe`` left; external review
    NOWE-4-5). Targeting by name then missed the process, and the snapshot
    overwrote the right name the handle read had cached (``_snapshot_entries``).
    """
    if not _ALLOW_NATIVE_PROCESSES:
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                        ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                        ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                        ("th32ParentProcessID", wintypes.DWORD),
                        ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                        ("szExeFile", ctypes.c_wchar * 260)]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        # restype/argtypes MATTER: the snapshot is a HANDLE (pointer-sized), and the
        # default c_int return truncates it on 64-bit.
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k32.Process32FirstW.restype = wintypes.BOOL
        k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32NextW.restype = wintypes.BOOL
        k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]

        snap = k32.CreateToolhelp32Snapshot(0x2, 0)            # TH32CS_SNAPPROCESS
        if not snap or snap == wintypes.HANDLE(-1).value:
            return None
        try:
            out = {}
            entry = PROCESSENTRY32W()
            # The size of the WIDE structure, or the first call fails outright.
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = k32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                out[int(entry.th32ProcessID)] = (
                    entry.szExeFile, int(entry.th32ParentProcessID), None)
                ok = k32.Process32NextW(snap, ctypes.byref(entry))
            return out or None
        finally:
            k32.CloseHandle(snap)
    except Exception as _exc:
        # Same shape as the psutil table below it, one layer down: the native
        # snapshot failing wholesale is a fact worth having when the names are
        # missing.
        crashlog.note(_exc, "portmap.toolhelp")
        return None


def _process_table():
    """Every process as ``{pid: (name, ppid, created)}``: the fast native snapshot
    when available, the psutil scan otherwise (and in tests, which disable native)."""
    native = _toolhelp_process_table()
    return native if native is not None else _psutil_process_table()


# Two start times closer than this describe the same moment (see _looks_recycled).
_SAME_START_S = 0.001


def _looks_recycled(current, cached):
    """True only when we can PROVE the PID now belongs to a different process.

    "Cannot tell" is not "recycled". If either start time is missing - psutil has
    no ``Process`` here, the platform will not say, a bulk scan wrote the entry
    without one - the honest answer is that the entry is unverifiable, and the
    cache falls back to its TTL exactly as it did before. Treating unverifiable as
    recycled looked tempting ("fail safe") and was in fact a way to destroy the
    cache wholesale on every fallback path: every lookup would evict, re-resolve,
    fail to stamp, and evict again, so process names came back empty. Hardening
    must not degrade the environments it cannot harden.

    The tolerance absorbs the last-bit difference between ``process_iter`` and
    ``Process.create_time`` for the same process.
    """
    if current is None or cached is None:
        return False
    return abs(current - cached) >= _SAME_START_S


def _snapshot_entries(cached, snapshot, now):
    """What a whole-system snapshot may write into ``PortTable._info``.

    Every pid the cache lacks, and every entry it holds WITHOUT a start time. An
    entry that carries one was verified (read through the process's own handle)
    and stays, its age untouched, unless the snapshot shows a DIFFERENT process
    under that number: another name, or a start time that proves it.

    Overwriting used to strip the very fact the recycle check runs on: the
    toolhelp snapshot carries no start time, so a verified ``chrome.exe`` became
    unverifiable and got another 30 s, and once its number was recycled
    ``name_of`` kept answering ``chrome.exe`` (external review P2-9). The name test
    is what still catches a recycle onto a process that cannot be opened.
    """
    fresh = {}
    for pid, (name, ppid, created) in snapshot.items():
        old = cached.get(pid)
        if (old is None or old[2] is None or old[0].lower() != name.lower()
                or _looks_recycled(created, old[2])):
            fresh[pid] = (name, ppid, created, now)
    return fresh


# -- one process, read through ONE handle --------------------------------------- #
# psutil has no cheap per-process parent lookup on Windows. ``Process.ppid()`` is
# ``ppid_map()`` - a snapshot of EVERY process, taken afresh on every call, because
# the C extension exports only ``ppid_map`` and no ``proc_ppid`` (checked, psutil
# 7.2.2). MEASURED 2026-08-01, elevated, 33 socket-owning PIDs: **9.36 ms per PID,
# 308.9 ms for the set** - which ``warm_names()`` paid on the WATCHDOG thread, so
# the capture thread was starved and the driver's queue backed up to 508 ms.
#
# OpenProcess answers the same three questions for **0.03 ms per PID** (1.0 ms for
# the set), and answers them BETTER: the handle pins the identity, so the name, the
# parent and the creation stamp all describe the one process the kernel handed us.
#
# A cached ``{pid: ppid}`` table was measured (0.31 ms per PID) and REJECTED: its
# staleness window lets one process's name meet another process's parent once a PID
# is recycled, which is the very mixture ``_looks_recycled`` exists to prevent.
# Speed was not the reason to prefer the handle; that was.
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_LONGEST_PATH = 32768           # signs: what Windows itself allows
_STATUS_SUCCESS = 0
_FILETIME_EPOCH_DELTA = 11644473600.0     # 1601-01-01 -> unix epoch, in seconds
_ERROR_INVALID_PARAMETER = 87

# "No process holds this number right now" - the one failure of a lookup that is
# an ANSWER rather than a refusal. ``_native_process_info`` returns it, ``info``
# acts on it, and nothing else ever sees it.
_GONE = object()


def _open_failure(pid, error):
    """What a refused ``OpenProcess`` means: ``_GONE`` or ``None`` ("cannot tell").

    ``ERROR_INVALID_PARAMETER`` is the kernel saying no process has this id - MEASURED
    2026-10-02, elevated: every one of 9 exited pids, and none of 400 live processes,
    ``Secure System`` and ``Registry`` included. A process that exists and refuses
    answers ``ERROR_ACCESS_DENIED`` instead, and that one still goes to psutil and the
    snapshot, which is how a hardened process gets its name. PID 0 is the exception:
    the idle process exists and answers 87 too, so it is never called gone.

    A function of its own so the rule can be tested on any platform: the error comes
    from ``ctypes.get_last_error``, which only Windows has.
    """
    return _GONE if pid > 0 and error == _ERROR_INVALID_PARAMETER else None

# ``(ctypes, wintypes, kernel32, ntdll, PROCESS_BASIC_INFORMATION)``, bound once;
# ``False`` once it is known to be unavailable. Deliberately NOT rebuilt per call,
# unlike the structure ``_toolhelp_process_table`` declares inline: that one is
# throttled to a snapshot a second and can afford it, this one runs once per PID.
#
# This caches ABILITY, never POLICY. ``_ALLOW_NATIVE_PROCESSES`` is checked per call
# in ``_native_process_info`` instead, and the first version of this got that wrong:
# gating the BINDING meant the flag was read once, so a test flipping it afterwards
# was silently ignored - ``test_a_target_restarting_onto_a_recycled_pid_is_still_
# impaired`` asked its fake world for pid 5000 and got ``wslhost.exe`` off the real
# machine. Caching a policy decision breaks in both directions, too: bound while a
# test had it off, the native route would then stay off for the whole process.
_NATIVE_INFO_API = [None]

# Taken only while BINDING, never per lookup. Without it the bind is not just racy in
# theory: the first arrival used to publish its "in progress" marker before loading
# the DLLs, so every other thread read it as "unavailable" and silently took the
# psutil path for the whole window. MEASURED with 8 threads from cold, 3 trials of 3:
# exactly 200 of 1600 calls got the native route and 1400 fell back - the seven
# threads that lost the race ran their entire loop inside one DLL load. Harmless for
# correctness, but it lands at SESSION START, which is the moment this whole change
# exists to make cheap. A leaf lock: nothing else is held while it is taken (``info``
# calls ``_process_info`` outside ``self._lock``), and it is uncontended after the
# first bind because the fast path never reaches it.
_NATIVE_INFO_LOCK = threading.Lock()


def _native_info_api():
    """Bind the entry points and the result structure once. ``None`` if unavailable."""
    api = _NATIVE_INFO_API[0]
    if api is not None:
        return api or None
    with _NATIVE_INFO_LOCK:
        if _NATIVE_INFO_API[0] is not None:      # somebody bound it while we waited
            return _NATIVE_INFO_API[0] or None
        # Nothing is published until the binding has an ANSWER. An "in progress"
        # marker here defeats the lock without appearing to: the fast path reads
        # this slot unlocked, and ``False is not None``, so every other thread took
        # it as "known unavailable" and returned without ever queueing. That is the
        # bug the lock was supposed to fix, surviving the lock - measured unchanged
        # at 200 of 1600 calls, and only the state trace showed why.
        try:
            import ctypes
            from ctypes import wintypes

            class PROCESS_BASIC_INFORMATION(ctypes.Structure):
                _fields_ = [("ExitStatus", ctypes.c_long),
                            ("PebBaseAddress", ctypes.c_void_p),
                            ("AffinityMask", ctypes.c_size_t),
                            ("BasePriority", ctypes.c_long),
                            ("UniqueProcessId", ctypes.c_size_t),
                            ("InheritedFromUniqueProcessId", ctypes.c_size_t)]

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            ntdll = ctypes.WinDLL("ntdll", use_last_error=True)
            # restype/argtypes MATTER here for the same reason they do in
            # _toolhelp_process_table: the handle is pointer-sized and the default
            # c_int return truncates it on 64-bit.
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            k32.GetProcessTimes.argtypes = (
                [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4)
            k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
            k32.QueryFullProcessImageNameW.argtypes = [
                wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                ctypes.POINTER(wintypes.DWORD)]
            ntdll.NtQueryInformationProcess.argtypes = [
                wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                wintypes.ULONG, ctypes.POINTER(wintypes.ULONG)]
            _NATIVE_INFO_API[0] = (ctypes, wintypes, k32, ntdll,
                                   PROCESS_BASIC_INFORMATION)
        except Exception as _exc:
            # This disables the fast per-PID route for the whole session, and it
            # runs once, so the record costs nothing and explains why every later
            # lookup took the slow path.
            crashlog.note(_exc, "portmap.native_info_api")
            _NATIVE_INFO_API[0] = False
    return _NATIVE_INFO_API[0] or None


def program_path(pid):
    """The file a process runs from, or "" when the system will not say (a protected process, not Windows)."""
    api = _native_info_api() if _ALLOW_NATIVE_PROCESSES else None
    if api is None:
        return ""
    ctypes, wintypes, k32, _ntdll, _basic = api
    handle = k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(_LONGEST_PATH)
        text = ctypes.create_unicode_buffer(_LONGEST_PATH)
        return text.value if k32.QueryFullProcessImageNameW(handle, 0, text, ctypes.byref(size)) else ""
    finally:
        k32.CloseHandle(handle)


def _native_process_info(pid):
    """``(name, ppid, created)`` for one pid through a single handle, or ``None``.

    ``None`` means "not resolved" and hands the question to the caller's existing
    fallbacks; it is never an error worth reporting. Three ways to get there, and
    the third was found by measurement rather than reasoning:

    * ``OpenProcess`` refuses - not elevated, or the process is protected. The
      snapshot path names those without opening them, which is what it is for.
    * the process is gone between the socket table naming it and this call. Normal
      under churn: 11-18 of ~2100 lookups in a 25 s churn test.
    * **the process has just exited and answers only PARTLY.**
      ``NtQueryInformationProcess`` and ``GetProcessTimes`` still succeed on it
      while ``QueryFullProcessImageNameW`` returns an EMPTY name (caught in that
      same test: pid 45336, identical ppid and creation stamp across two reads,
      name ``'cmd.exe'`` then ``''``). Caching that empty string would blank the
      connection log's process column, so it counts as unresolved. PID 4
      (``System``) answers the same way, permanently.

    ``NtQueryInformationProcess`` is documented as subject to change, so every
    failure mode above lands on the same ``None``: if a future Windows withdraws it,
    this degrades to the psutil path that used to run - to today's behaviour and
    today's cost, not to a broken tool.

    ``_GONE`` is the one exception, and it is not a failure: ``OpenProcess`` saying
    that NO process has this number (``_open_failure``). Asking psutil and then
    snapshotting the whole system cannot name a process the kernel says does not
    exist - and that snapshot was the costly part: a dead ancestor sits at the top of
    nearly every process tree, so with a target set it ran once a second for the
    whole session (9.7 ms each, measured 2026-10-02) and filled the cache with
    entries that carry no start time (performance review NOWE-1).
    """
    if not _ALLOW_NATIVE_PROCESSES:
        return None
    api = _native_info_api()
    if api is None:
        return None
    ctypes, wintypes, k32, ntdll, PROCESS_BASIC_INFORMATION = api
    try:
        handle = k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    except Exception:
        return None
    if not handle:
        # Read at once: ``use_last_error`` keeps the code from THIS call only until
        # the next foreign call on this thread.
        return _open_failure(int(pid), ctypes.get_last_error())
    try:
        basic = PROCESS_BASIC_INFORMATION()
        written = wintypes.ULONG()
        status = ntdll.NtQueryInformationProcess(      # 0 = ProcessBasicInformation
            handle, 0, ctypes.byref(basic), ctypes.sizeof(basic), ctypes.byref(written))
        if status != _STATUS_SUCCESS:
            # Also the guard for a structure that does not match this architecture
            # (WOW64): the query fails rather than returning nonsense.
            return None
        ppid = int(basic.InheritedFromUniqueProcessId)

        created_ft, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
        if not k32.GetProcessTimes(handle, ctypes.byref(created_ft), ctypes.byref(exited),
                                   ctypes.byref(kernel), ctypes.byref(user)):
            return None
        ticks = (created_ft.dwHighDateTime << 32) | created_ft.dwLowDateTime
        created = ticks / 10_000_000.0 - _FILETIME_EPOCH_DELTA

        size = wintypes.DWORD(512)
        buffer = ctypes.create_unicode_buffer(512)
        if not k32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return None
        name = (buffer.value or "").rsplit("\\", 1)[-1]
        if not name:
            return None
        return (name, ppid, created)
    except Exception:
        return None
    finally:
        # The handle must go back whatever happened above - this runs once per PID,
        # so leaking here would leak steadily for the life of the session.
        with crashlog.quiet("portmap.close_handle"):
            k32.CloseHandle(handle)


def _psutil_created(pid):
    """Start time of ``pid`` right now - the identity stamp. ``None`` if unknown.

    This is what tells a recycled PID from the process that used to own it, and it
    is the reason the cache can be trusted at all. Deliberately its OWN call rather
    than part of the full lookup: it is the cheapest identity probe there is. Its
    cost is decided by one thing - whether ``OpenProcess`` succeeds. MEASURED
    2026-07-24 (Win11, CPython 3.14): ~0.005 ms per PID when the handle opens,
    ~5.7 ms when it is DENIED, because psutil then falls back to a full-system scan
    for that single PID. Whether it opens is an ELEVATION question, not a "hardened
    process" one - see ``PortTable.info`` for what that means per refresh, and why
    it is cheap in every real session.
    """
    try:
        import psutil
        return psutil.Process(int(pid)).create_time()
    except Exception:
        return None


def _psutil_process_info(pid):
    """``(name, ppid, created)`` for one pid, or ``None`` when it cannot be resolved.

    The portable path, and the fallback whenever ``_native_process_info`` cannot
    answer - see ``_process_info``. Kept as the fallback rather than replaced: it
    resolves whatever the handle route cannot, at the cost the tool used to pay
    anyway, so no environment loses an answer it has today.
    """
    try:
        import psutil
        process = psutil.Process(int(pid))
        return str(process.name() or ""), process.ppid(), process.create_time()
    except Exception:
        return None


def _process_info(pid):
    """``(name, ppid, created)`` for one pid: the handle first, psutil behind it.

    The one route ``PortTable.info`` takes to resolve a PID it has not cached.
    Both halves are module-level functions so the hot-path guard can count trips to
    the OS by replacing them (``tests/test_hot_path.py``).

    ``_GONE`` passes straight through: psutil would only fail to find it too.
    MEASURED 2026-10-02: a dead pid cost 1.1 us at the handle and another ~5 us in
    psutil, and the targeting walk asked for 9 of them 34 times per rebuild.
    """
    resolved = _native_process_info(pid)
    return resolved if resolved is not None else _psutil_process_info(pid)


# -- the table ----------------------------------------------------------------- #
class PortTable:
    """Cached ``local port -> pid`` map plus a lazy ``pid -> (name, ppid)`` cache.

    ``refresh`` is rate limited by ``interval``; a caller that misses a port may
    ask for an earlier rebuild (``miss_interval``), which is what closes the gap
    between "the app just opened a socket" and "the tool impairs it".
    """

    def __init__(self, interval=REFRESH_S, miss_interval=MISS_REFRESH_S,
                 clock=time.monotonic):
        self.interval = float(interval)
        self.miss_interval = float(miss_interval)
        self.clock = clock
        self._lock = threading.RLock()
        self._ports = {}                 # port -> pid
        # port -> frozenset(pids), ONLY for the ports where _ports had to pick a
        # winner. Diagnostics, never a decision input - see port_pid_map.
        self._shared = {}
        self._info = {}                  # pid -> (name, ppid, created, written_at)
        self._bulk_at = 0.0              # last full process_iter (fallback path)
        self._last = 0.0                 # last successful refresh
        # ...and the last ATTEMPT, which is what paces the next one. One stamp
        # served both, so a refresh that failed stamped the OLD map as freshly
        # collected, and collected() handed it to SocketWatcher.reconcile as
        # newer than the events it then undid (external review P3-19).
        self._tried = 0.0
        # Generation counter for concurrent refreshes: a collection takes a number
        # before it starts and installs only if nothing NEWER landed meanwhile. See
        # refresh() for why this is a counter and not a timestamp.
        self._gen = 0
        self._installed_gen = 0
        self._native = _make_native()
        self.native = self._native is not None
        # Per THREAD, on purpose: ``one_lookup_per_pid`` gives the walk on the
        # resolver thread one answer per pid, and the watchdog, the GUI and the
        # capture thread asking at the same moment must not read that walk's memo.
        self._pass = threading.local()
        # The map ``warm_names`` last went through (by identity, see there).
        self._warmed = None

    # -- port table ------------------------------------------------------------ #
    def refresh(self, now=None, force=False):
        """Rebuild the port map. Returns True when THIS call installed a new map.

        The COLLECTION - four ``iphlpapi`` calls (or the psutil walk) plus building
        the ``port -> pid`` dict - runs OUTSIDE ``_lock``, and so does the departed-pid
        diff. Only the reference swap and the name-cache pruning are taken under it.

        That split matters because the CAPTURE THREAD holds this same lock, through
        ``name_of(cheap=True)`` -> ``info()`` in ``PortOwners.process_for``: whatever this
        method holds the lock for, the packet path can be made to wait for, and a
        stalled capture thread means WinDivert is queueing the user's packets into a
        void (convention 20). MEASURED 2026-07-25 (Win11, CPython 3.14, elevated) with
        the whole body under the lock: **0.495 ms median hold at 119 sockets**, and the
        Python-side work alone scales linearly - 0.303 ms at 10 000 sockets and
        **3.555 ms at 100 000** (syscalls excluded, so that last figure is a floor).
        With the collection and the diff moved out, the hold is **FLAT at ~0.018 ms**
        whatever the table size - 188x shorter at the top of that range, and no longer
        a function of n at all. The whole CALL still costs the same; the work did not
        vanish, it left the lock.

        Worth being straight about the motive: at 119 sockets the effect on the capture
        thread was NOT measurable above noise (median, p95 and p99 of the capture
        thread's own lookup were identical with and without a refresher hammering
        alongside). The top of the range is why this changed anyway, because a network
        tester is precisely the thing that gets pointed at 100 000 connections.

        Concurrency, and why this is NOT "last writer wins": two threads can now
        collect at once (the watchdog, and on the poller fallback the resolver). Each
        call takes a GENERATION under the lock before it starts and installs only if
        no newer generation has landed meanwhile, so an older collection that happens
        to finish late is DISCARDED rather than overwriting a fresher map. A counter
        and not a timestamp on purpose: ``time.monotonic()`` has ~15 ms granularity on
        Windows, so two refreshes inside one tick would compare equal and both install.

        The contract callers rely on is unchanged: when this returns, the map is at
        least as new as the moment the call started - either because this call
        installed it, or because a newer one already had.
        """
        now = self.clock() if now is None else now
        with self._lock:
            if not force and (now - self._tried) < self.interval and self._ports:
                return False
            self._gen += 1
            gen = self._gen
            native = self._native
            previous = self._ports          # O(1); the diff is computed below, unlocked

        # ---- outside the lock: everything that is O(number of sockets) ---------- #
        ports = None
        native_broke = False
        # Collected alongside the map, from the same walk, so the two can never
        # describe different moments. Empty on any ordinary machine minute - it only
        # gains an entry where a port number really has two owners (see
        # port_pid_map), so this costs nothing until there is something to say.
        owners = {}
        if native is not None:
            try:
                ports = native.port_pid_map(owners)
            except Exception as _exc:                # pragma: no cover
                # `native_broke` below retires the native path for the rest of
                # the PROGRAM (this table is shared by every session). That is the
                # right behaviour and it used to happen without a word: the session
                # silently changed how it resolves every port and nothing said why.
                crashlog.note(_exc, "portmap.native.port_pid_map")
                ports = None
            if ports is None:
                # it stopped answering - a None was recorded by port_pid_map itself
                native_broke = True
        if ports is None:
            owners.clear()                           # belongs to the walk that failed
            ports = _psutil_port_pid_map(owners)
        # A PID that has just lost every socket is a PID whose process is probably
        # gone - and a PID can only be handed to somebody else AFTER its owner exits.
        # So this is the moment to forget its name, before the OS can hand the number
        # to a process with a different one. It closes the dangerous window (impairing
        # a process the user never targeted) from "the rest of the session" down to one
        # refresh interval.
        #
        # Two set builds and a difference: 2.5 us at 119 sockets, but O(n), which is
        # why it moved out here with the collection. The TTL still backstops PIDs that
        # never owned a socket - ancestors, and whatever a bulk scan swept in - which
        # cannot be caught this way.
        departed = () if ports is None else set(previous.values()) - set(ports.values())

        with self._lock:
            if native_broke and self._native is native:
                self._native = None                  # stop using the broken path
                self.native = False
            if ports is None:
                self._tried = now                    # do not hammer a broken lookup
                return False
            if gen < self._installed_gen:
                # A newer collection already landed, so ours describes an older world.
                # Installing it would move the map BACKWARDS.
                return False
            self._installed_gen = gen
            self._ports = ports
            # Installed with the map it belongs to, under the same lock and the same
            # generation guard: a shared-port list from an older walk beside a newer
            # map would name processes that no longer own anything.
            self._shared = {port: frozenset(pids) for port, pids in owners.items()}
            self._last = self._tried = now
            for pid in departed:
                self._info.pop(pid, None)
            self._expire_info(now)
            return True

    def refresh_if_stale(self, now=None, miss=False):
        """Refresh when the last attempt is older than the (miss) interval.

        **Reads ``_tried`` and ``_ports`` WITHOUT ``_lock``, deliberately** - every
        neighbour here takes it (``snapshot``, ``shared_ports``, ``collected``),
        and the one other exception, ``pid_for``, carries its reason in writing.
        This one had none, which is the silence this project treats as a defect in
        its own right. Three things make it safe, and they are the reason rather
        than a rationalisation for one that was missing:

        * **Nothing here can be read half-written.** ``_ports`` is only ever
          REPLACED (one assignment in ``refresh``, under the lock), never mutated
          in place, and every write to ``_tried`` is under the lock too. A reader
          without the lock therefore sees the old value or the new one, never a
          torn one.
        * **The answer is ADVISORY.** All it decides is whether to ASK for a
          refresh; ``refresh`` itself re-decides under the lock, behind the
          generation guard that discards an older collection. Being wrong here
          costs one extra collection, or one cycle's delay - never a wrong map.
        * **The capture thread walks this path.** ``process_for_port`` calls it for
          every unknown port. Taking the lock here would put an acquire back on the
          path that the measurement in ``refresh`` (0.495 ms -> 0.018 ms, by moving
          work OUT from under the lock) exists to keep clear.
        """
        now = self.clock() if now is None else now
        limit = self.miss_interval if miss else self.interval
        if (now - self._tried) >= limit or not self._ports:
            return self.refresh(now, force=True)
        return False

    def snapshot(self):
        with self._lock:
            return dict(self._ports)

    def shared_ports(self):
        """``{port: frozenset(pids)}`` for the ports ``snapshot()`` had to collapse.

        Empty on most machines and most minutes. When it is not, it names exactly
        what the flat map threw away, so the tool can warn instead of silently
        attributing a shared port to one of its owners. Diagnostics only: nothing
        in the decision pipeline reads this, and adding it changed no behaviour.
        """
        with self._lock:
            return dict(self._shared)

    def collected(self):
        """The port map AND the moment its data was collected, from ONE lock hold.

        ``snapshot()`` answers "what does the table say". This answers "what did it
        say, and how old is that" - which is a different question, asked by exactly
        one caller: :meth:`beantester.socketwatch.SocketWatcher.reconcile` uses the
        stamp to decide whether this data is allowed to overwrite something it
        learned from a live SOCKET event.

        The two values MUST come from one lock hold. Taking the map and then asking
        for the timestamp separately lets a refresh land in between, which stamps
        OLD data with a NEW time - and given what the caller does with the stamp,
        that is the one error direction that silently reintroduces the bug.

        ``_last`` is the moment the collection STARTED, not the moment it was
        installed: ``refresh()`` reads ``now`` before the ``iphlpapi`` calls and
        only assigns it at the end. So this UNDER-states how fresh the map is
        rather than over-stating it, which is the safe direction here - a tie, or
        a doubt, resolves in favour of the live event stream.

        The map is the table's OWN, not a copy: read it, never change it. That is
        safe because ``refresh`` only ever REPLACES ``_ports`` (see
        ``refresh_if_stale``), so the dict handed out here describes one collection
        for as long as anybody holds it. The copy it used to be was O(n) under the
        lock the capture thread takes (0.84 ms at 50 000 ports, performance review
        W-B4) - for a caller that only reads it.
        """
        with self._lock:
            return self._ports, self._last

    def pid_for(self, port):
        if port is None:
            return None
        return self._ports.get(int(port))

    # -- process info ----------------------------------------------------------- #
    def _expire_info(self, now):
        """Drop entries older than ``INFO_TTL_S``, counted from when they were WRITTEN.

        There used to be a ``len(self._info) < 512`` early return, and on a normal
        machine the cache holds 26-343 entries - so this never ran at all. Combined
        with ``info()`` bumping the timestamp on every cache HIT, an entry that was
        being read constantly could not expire by any route. A PID whose process had
        died therefore kept the dead process's name for the life of the session.

        That is not a cosmetic problem. Windows reuses PIDs, and the name is what
        targeting matches on, so a stale entry means either the target restarting
        onto a recycled PID is NOT impaired, or an innocent process that inherits
        the target's old PID IS. Both were reproduced against the real table.

        Measured cost of sweeping unconditionally: 2.2 us. There was never anything
        to buy with that threshold.
        """
        cutoff = now - INFO_TTL_S
        self._info = {pid: entry for pid, entry in self._info.items()
                      if entry[3] > cutoff}

    def info(self, pid, cheap=False):
        """``(name, ppid)`` for a pid - cached, verified, never raises.

        ``cheap=True`` means **never touch the OS from here**: answer from the cache
        or not at all. That is the mode the CAPTURE THREAD uses, and it is not an
        optimisation - it is the boundary the previous chunk established. Both the
        identity check and the fall-back resolve are psutil calls, so leaving either
        reachable from the packet path puts back exactly what was taken out of it.
        The cost of being cheap is a connection-log row that may show a stale or
        empty process name; ``_log_conn`` retries while packets keep coming, and the
        name is display, not a decision. Targeting - which IS a decision - always
        runs on the resolver thread and always verifies.

        Every cache hit is checked against the process's START TIME. A PID is only
        a number the OS hands out; the same number can belong to a different
        process a second later, and targeting matches on the NAME, so trusting a
        cached name means either the target restarting onto a recycled PID is not
        impaired, or an innocent process that inherits the old PID is. Both were
        reproduced against the real table before this check existed.

        Verifying is cheaper than a full resolve, but its cost turns entirely on
        whether ``OpenProcess`` succeeds - and that is an ELEVATION question, not the
        "hardened process" one an earlier version of this note assumed. MEASURED
        2026-07-24 (Win11, CPython 3.14, Chrome open): ``create_time()`` is ~0.005 ms
        per PID when the handle opens and ~5.7 ms when it is DENIED (psutil then
        scans the whole system for that one PID). An ADMIN opens every socket-owning
        PID - 0 of 27 denied here - so a warm refresh's recycle check is ~0.16 ms; a
        NON-admin is denied on system / other-user PIDs (16 of 27) and it climbs to
        ~90-180 ms. Real impairment ALWAYS runs elevated (WinDivert will not open
        without admin), so this is cheap in every real session; the slow figure
        appears only on the one non-elevated path that runs the resolver at all,
        ``--simulate`` (synthetic packets, and the cost sits on the RESOLVER thread,
        never the capture one). Batching the denied PIDs in one
        ``NtQuerySystemInformation`` was measured and REJECTED (2026-07-24): it
        speeds only the non-elevated warm check - a demo mode - and does nothing for
        the elevated hot path.

        The cold RESOLVE behind a cache miss is no longer psutil's - see
        ``_process_info``. This note used to put it at ~36 ms elevated and blame NAME
        resolution; both halves were wrong. MEASURED 2026-08-01: the PARENT lookup
        was 9.36 ms of a 9.4 ms per-PID resolve while the name cost 0.02-0.06 ms, so
        33 PIDs came to 308.9 ms. Read through one handle, the same set costs 1.0 ms.

        An entry WITHOUT a start time - a whole-system snapshot wrote it - gets one
        here, through the same single handle (``_stamped``). Until 2026-10-02 the
        check above ran on it anyway and its answer was thrown away
        (``_looks_recycled`` cannot compare with nothing), and nothing ever stamped
        it: with a target set, 413 of 419 entries had no start time, so the P2-9
        check in ``ancestors`` could run on 18 of 84 links (performance review W-B2
        and NOWE-1, measured on a real table).

        Inside ``one_lookup_per_pid`` the full answer is computed once per pid and
        then repeated for the rest of that block, on that thread only.
        """
        if pid is None:
            return ("", None)
        pid = int(pid)
        if cheap:
            # Never the OS, and never the memo: the cache as it stands, or nothing.
            # "" is the honest answer; the resolver will have filled the cache by
            # the time this row is looked at again.
            with self._lock:
                entry = self._info.get(pid)
            return (entry[0], entry[1]) if entry else ("", None)
        memo = getattr(self._pass, "memo", None)
        if memo is None:
            return self._lookup(pid)
        answer = memo.get(pid)
        if answer is None:
            answer = memo[pid] = self._lookup(pid)
        return answer

    def _lookup(self, pid):
        """``info`` for one pid, verified, stamped or resolved - may ask the OS."""
        now = self.clock()
        with self._lock:
            entry = self._info.get(pid)
        if entry is not None:
            if entry[2] is None:
                return self._stamped(pid, entry, now)
            if not _looks_recycled(_psutil_created(pid), entry[2]):
                # The timestamp is NOT bumped here. It marks when the entry was
                # written, so the TTL means "this answer is at most N seconds old"
                # rather than "nobody has asked lately". Bumping it made the entry
                # of a busily-read PID immortal - which is exactly the entry most
                # worth re-checking, because it is the one decisions rest on.
                return (entry[0], entry[1])
            # Same number, PROVABLY a different process: the cached name is about
            # somebody else. Drop it and resolve afresh.
            with self._lock:
                if self._info.get(pid) is entry:
                    del self._info[pid]
        resolved = _process_info(pid)
        if resolved is None or resolved is _GONE:
            return self._unresolved(pid, now, scan=resolved is None)
        with self._lock:
            self._info[pid] = (resolved[0], resolved[1], resolved[2], now)
        return (resolved[0], resolved[1])

    def _stamped(self, pid, entry, now):
        """An entry with no start time, read again through ONE handle.

        The handle answers name, parent and start time for the one process it pins
        (the ADR of 2026-08-01), so the entry is REPLACED by that answer rather
        than given a stamp on its own: if the number has changed hands since the
        snapshot, the snapshot's name and parent are about somebody else.

        Not through psutil, and with no memory of the pids that refused. A refused
        handle costs 1.1-1.4 us (measured 2026-10-02) - less than the identity check
        that used to be wasted here - while psutil behind it pays a whole-system
        scan for the parent of a process it may not open (~9 ms). A pid that will
        not open keeps its entry exactly as before: "cannot tell" is not "another
        process" (see ``_looks_recycled``). Off Windows there is nothing to stamp -
        the psutil snapshot carries start times.
        """
        read = _native_process_info(pid)
        if read is None or read is _GONE:
            return (entry[0], entry[1])
        with self._lock:
            self._info[pid] = (read[0], read[1], read[2], now)
        return (read[0], read[1])

    def _unresolved(self, pid, now, scan):
        """What the cache can say about a pid the OS did not resolve.

        ``scan``: the process may exist and refuse (it is HARDENED - Chrome's network
        service, some services - or denied). A whole-system snapshot names it
        WITHOUT opening it. This used to be ``psutil.process_iter`` at ~2.6 s; it
        is now a native toolhelp snapshot at ~6 ms (see _process_table), so it is
        affordable on the SYNCHRONOUS start/apply resolve too - which is what makes
        targeting a hardened app like chrome BY NAME work fast. Throttled so a
        burst of misses shares one snapshot.

        No scan when the kernel said nobody holds the number (``_GONE``): a snapshot
        cannot name a process that does not exist, and those were nearly all of
        them - dead ancestors, asked on every rebuild.
        """
        if scan:
            with self._lock:
                stale = (now - self._bulk_at) > 1.0
            if stale:
                table = _process_table()
                with self._lock:
                    self._bulk_at = now
                    self._info.update(_snapshot_entries(self._info, table, now))
        with self._lock:
            entry = self._info.get(pid)
        return (entry[0], entry[1]) if entry else ("", None)

    @contextlib.contextmanager
    def one_lookup_per_pid(self):
        """Within this block, on this thread, each pid is asked of the OS ONCE.

        A targeting walk asks about the same pids over and over: the owner's name,
        then the owner again at the foot of its ancestor chain, then every ancestor
        once per child - wininit 18 times and services 17 times per rebuild,
        119.5 identity checks for 41 distinct pids, and 34 failed lookups for 9
        (measured 2026-10-02, performance review W-B1). Inside this block the first
        answer stands, so the walk also sees ONE picture of each process instead of
        one that may change between two of its own questions.

        Per thread and per block, never a cache across walks: the next walk asks
        again, so a recycled number is seen at the next rebuild exactly as before.
        A nested block keeps the outer one's answers.
        """
        local = self._pass
        if getattr(local, "memo", None) is not None:
            yield
            return
        local.memo = {}
        try:
            yield
        finally:
            local.memo = None

    def name_of(self, pid, cheap=False):
        return self.info(pid, cheap=cheap)[0]

    def _stamp(self, pid):
        """The start time the cache holds for ``pid``. Never asks the OS."""
        if pid is None:
            return None
        with self._lock:
            entry = self._info.get(int(pid))
        return entry[2] if entry else None

    def created_of(self, pid):
        """When the process holding ``pid`` NOW started (epoch seconds), or ``None``.

        Verified first (``info``), so an entry about the previous holder of a
        recycled number is dropped, not answered. Targeting asks it only for a pid
        the user typed as a number (``ProcessTargeting._as_named``), on the
        resolver thread - never the capture one. ``None`` is "cannot tell": the
        process will not open and psutil cannot say either.
        """
        if pid is None:
            return None
        self.info(pid)
        created = self._stamp(pid)
        return created if created is not None else _psutil_created(pid)

    def warm_names(self):
        """Resolve (and verify) the name of every PID that currently owns a socket.

        Somebody on a background thread has to do this, because the capture thread
        reads names CHEAPLY - cache or nothing - and would otherwise show an empty
        process column. The resolver fills the cache for the PIDs it matches, but
        only while a target is set; most sessions have none, and the connection
        log's process column exists precisely so a tester can see who the traffic
        belongs to before deciding what to target.

        Cheap in the steady state: the names are already cached, so this is one
        identity check per PID (measured 0.2-0.4 ms for the 33 this desktop has).

        A COLD pass is NOT a one-off, and the sentence that used to say it was hid a
        real fault for as long as it stood. Entries expire ``INFO_TTL_S`` after they
        were WRITTEN and a cache hit deliberately does not renew that stamp (see
        ``_expire_info``), while every newly started process arrives uncached - so
        cold passes recur for the whole life of a session: every 30 s on an idle
        machine, and on nearly every watchdog tick while processes churn. When the
        resolve behind them cost 9.4 ms per PID this starved the CAPTURE thread,
        backing the driver's queue up to 508 ms and printing 7 spurious "the driver
        is dropping packets" warnings in 95 s (measured 2026-08-01 - the whole reason
        ``_process_info`` exists). At ~1 ms the recurrence is harmless, but it is
        still a recurrence, not a first pass.

        A map this already went through is skipped. The watchdog ticks every 0.20 s
        and the table refreshes every 0.30 s, so every other tick handed over the
        SAME map (performance review W-B4) - and nothing a pass does can be due
        again before the map changes: entries expire and departed pids are
        forgotten only inside ``refresh``, which installs a NEW dict every time,
        and a number can change hands only after its owner exits. Compared by
        identity, so two collections that happen to look alike are still two. The
        mark is set after the pass, so a pass that raised is not skipped next time.
        Read without the lock, for the reasons in ``refresh_if_stale``.
        """
        ports = self._ports
        if ports is self._warmed:
            return
        for pid in set(ports.values()):
            self.info(pid)
        self._warmed = ports

    def ancestors(self, pid, depth=8):
        """``[(pid, name), ...]`` from the parent upwards (bounded, cycle-safe).

        Stops at a "parent" that started AFTER its child. A ppid is only the number
        the parent had, and Windows hands a freed number to a new process: a
        launcher long gone, its number taken by a new ``chrome.exe``, made a target
        of ``chrome`` impair the launcher's children (external review P2-9).

        Only when BOTH start times are in the cache already, which ``info`` has
        just filled: this walk runs for every socket owner the expression does not
        name, and a stamp asked of the OS costs ~5.7 ms a pid where ``OpenProcess``
        is denied. An unknown time never breaks the chain - Chrome's hardened
        children resolve only through the snapshot, which carries none.
        """
        chain, seen = [], {int(pid)} if pid is not None else set()
        current = self.info(pid)[1] if pid is not None else None
        born = self._stamp(pid)
        while current and len(chain) < depth:
            current = int(current)
            if current in seen or current <= 0:
                break
            seen.add(current)
            name, parent = self.info(current)
            parent_born = self._stamp(current)
            if (parent_born is not None and born is not None
                    and parent_born - born >= _SAME_START_S):
                break
            chain.append((current, name))
            current, born = parent, parent_born
        return chain

    def process_for_port(self, port, now=None, allow_refresh=True):
        """Best-effort process name for a local port (``""`` when unknown)."""
        pid = self.pid_for(port)
        if pid is None and allow_refresh:
            self.refresh_if_stale(now, miss=True)
            pid = self.pid_for(port)
        # allow_refresh=False means "do not touch the OS", and that has to cover the
        # NAME lookup too - not just the socket-table rebuild. Resolving a name and
        # verifying an identity are both psutil calls; gating only one of them left
        # the packet path making the other.
        return self.name_of(pid, cheap=not allow_refresh) if pid else ""


def lookup_scope(table):
    """``table.one_lookup_per_pid()``, or a block that changes nothing.

    One helper for the two places that open such a block on a table they did not
    choose - the targeting walk and the socket watcher delegating to its name cache
    - because both accept anything with the read surface (``set_table``), test
    doubles included, and a double without it must cost a walk nothing but speed.
    """
    scope = getattr(table, "one_lookup_per_pid", None)
    return scope() if scope is not None else contextlib.nullcontext()


_DEFAULT = None
_DEFAULT_LOCK = threading.Lock()


def default_table():
    """The process-wide port table (engine, GUI and targeting share one cache)."""
    global _DEFAULT
    with _DEFAULT_LOCK:
        if _DEFAULT is None:
            _DEFAULT = PortTable()
        return _DEFAULT


def reset_default_table():
    """Drop the shared table (tests)."""
    global _DEFAULT
    with _DEFAULT_LOCK:
        _DEFAULT = None
