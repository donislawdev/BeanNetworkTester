"""Convention 36 says the shipped program sends nothing on its own, and nothing checked it.

Several places SAY it - `THIRD-PARTY-NOTICES.md`, the READMEs, `SECURITY.md`,
`--license` and the About window - and two tests guard those sentences
(`test_license_surface.py`, `test_windows.py`). Every one of them checks that we
CLAIM it. This file is the first thing that looks at the code, which matters more
here than usual: this tool intercepts the user's network traffic, so "it sends
nothing on its own" is the one promise where being wrong is not a bug but a
betrayal. Since 2026-10-19 the promise names its one exception - the Tools tab's
Ping, which sends echo requests to the address the person typed, from Ping to
Stop - and every way that tool sends is a named entry below (WIRE_ALLOWED,
ALLOWED_CALLS, TOOLS_TAB_SENDING), so nothing else can send under its cover.

Two layers, and neither contains the other
------------------------------------------
* **Static (AST).** Reads every shipped module. Sees code that no test ever
  executes - and this package has such code: ``utils.host_identity`` has a
  ``gethostbyname`` fallback that MEASURED runs on no ordinary path, because
  ``_route_source_ip`` answers first.
  🔴 It resolves ALIASES, and that was not free knowledge. An outside review
  pointed at the shape and measurement confirmed it: the first version matched
  ``socket.x(...)`` literally, so ``import socket as s`` and ``from socket import
  create_connection`` both walked through, as did ``import subprocess as sp`` and
  ``os.popen`` (which was simply missing from the list). The fix has two halves,
  and the second is the one that matters: local names are resolved against what
  was imported, AND the IMPORT itself is registered per file - because a statement
  names its module whatever the local name becomes, so a module reaching for one
  of these fails before anything has to work out what it did with the name.
* **Runtime (audit hook, PEP 578).** Runs the CLI for real and watches what the
  interpreter reports. Sees what is not written down literally, which is exactly
  where a static scan is blind. MEASURED 2026-09-03 on CPython 3.14.7:
  ``ctypes.dlopen`` carries the library name even when it was computed,
  ``socket.connect`` carries the DESTINATION, and the ``import`` event caught
  ``__import__("url" + "lib.request")``, which no AST can see.

So the static half answers "was it written", the runtime half answers "what
actually happened", and dropping either one leaves a shape of bypass wide open.

What this CANNOT prove, said plainly
------------------------------------
* A **C extension** calling WinSock directly raises no ``socket`` event. ``psutil``
  is such an extension. ``pydivert`` reaches its driver through ``ctypes``, so it
  does show up as ``ctypes.dlopen`` - but the distinction is real and must not be
  smoothed over: the audit hook covers third-party PYTHON, not third-party C.
* The runtime layer only sees what it runs. It drives the CLI, not the GUI - the
  GUI's one network primitive is ``webbrowser`` behind a click (``gui/links.py``),
  which the GUI tests click only with ``webbrowser`` replaced, and the static
  layer holds that instead.
* Data can leave a machine without a socket (a file written into a synced
  folder). Nothing here looks at that.
* 🔴 **The one gap BOTH layers share, found by mutating rather than by thinking:**
  a computed import (``__import__("url" + "lib")``) inside a function nothing
  calls. The static layer cannot read the string, the runtime layer never reaches
  the line. Move that same call onto a path the CLI executes and the runtime
  layer catches it at once - MEASURED, it reported
  ``['http', 'http.client', 'ssl', 'urllib']``. So the hole is narrower than it
  sounds (dead code that becomes live gets caught the moment it runs), but it is
  a hole and it is written down rather than discovered later.

This is therefore not a proof of "no telemetry". It is a LOCK on the surface:
nobody adds a way out by accident, and adding one deliberately means editing a
registry below and writing down why.

The canary at the bottom is not decoration
------------------------------------------
``tests/test_public_text_guard.py`` earned that lesson for this project - the
leak scanner had reported "clean" for months, and the first time anybody fed it
something known-bad it let a LAN address straight through. A guard nobody has
watched fail is indistinguishable from a guard that reads nothing, so every check
here is pointed at code it must reject.
"""
import ast
import os
import subprocess
import sys

from fakes import ROOT, check
from source_imports import internal_imports, package_modules

# --------------------------------------------------------------------------- #
# Scope: convention 36's own scope - everything that goes into the release.
# `tools/` is deliberately OUT. `tools/downloads.py` calls the GitHub API and is
# a maintenance script that never reaches a user's machine, which the convention
# says in as many words: do not report it as a violation.
# --------------------------------------------------------------------------- #
PACKAGE = os.path.join(ROOT, "beantester")
LAUNCHER = os.path.join(ROOT, "bean_network_tester.py")

# Clients that exist to talk to a network. An import is enough to fail: there is
# no legitimate reason for one of these to be in a tool that promises silence.
FORBIDDEN_MODULES = {
    "urllib", "urllib2", "urllib3", "http", "httplib", "requests", "httpx",
    "aiohttp", "websockets", "websocket", "ftplib", "smtplib", "poplib",
    "imaplib", "nntplib", "telnetlib", "xmlrpc", "socketserver", "smtpd",
    "wsgiref", "asyncio", "boto3", "paramiko", "pycurl",
}

# `ssl` was in the list above until 2026-11-10 (the owner's decision: TURN over TLS in
# the NAT and STUN tool). It is now policed like `socket`: ONE file may import it and
# make ONE call on it, `create_default_context` (ALLOWED_IMPORTS / ALLOWED_CALLS), and
# nothing in the package may weaken what that context checks (TLS_WEAKENING). The CLI
# never does TLS, so the runtime layer below still treats an import of it as forbidden.
RUNTIME_FORBIDDEN = FORBIDDEN_MODULES | {"ssl"}

# Modules whose USE is policed rather than banned. Naming them here is what makes
# the scan alias-proof: `import socket as s` still carries the name `socket` in
# the import statement, so resolving local names against this set catches
# `s.create_connection(...)` and `from socket import create_connection` alike.
# Measured 2026-09-03 - before this existed, all three of those shapes walked
# straight through, and so did `import subprocess as sp; sp.run(...)`.
WATCHED_MODULES = {"socket", "webbrowser", "subprocess", "os", "ctypes", "ssl"}

# The watched modules whose IMPORT is registered per file (ALLOWED_IMPORTS), and the
# ones whose CALLS are (ALLOWED_CALLS).
REACHING_MODULES = ("socket", "webbrowser", "subprocess", "ssl")
CALLED_MODULES = ("socket", "webbrowser", "ssl")

# Every name that makes a TLS context check less than `ssl.create_default_context()`
# does (a certificate, its name, TLS 1.2 at least), or that makes a context some other
# way. Matched as an attribute, a bare name or a string anywhere in the package, with
# no exception: the one TLS context the program makes is the default one. Docstrings
# are prose, as for URLs.
# The ssl module's protocol and option constants are listed by name rather than by
# prefix: "PROTOCOL_" alone matched the Port check's own PROTOCOL_NAMES.
TLS_WEAKENING = frozenset({
    "CERT_NONE", "CERT_OPTIONAL", "check_hostname", "verify_mode", "verify_flags",
    "SSLContext", "_create_unverified_context", "_create_stdlib_context",
    "_create_default_https_context", "minimum_version", "maximum_version",
    "set_ciphers", "load_verify_locations", "load_cert_chain",
    "PROTOCOL_TLS", "PROTOCOL_TLS_CLIENT", "PROTOCOL_TLS_SERVER", "PROTOCOL_SSLv23",
    "PROTOCOL_SSLv2", "PROTOCOL_SSLv3", "PROTOCOL_TLSv1", "PROTOCOL_TLSv1_1",
    "PROTOCOL_TLSv1_2", "OP_NO_TLSv1_2", "OP_NO_TLSv1_3", "OP_LEGACY_SERVER_CONNECT",
    "OP_IGNORE_UNEXPECTED_EOF",
})

# Which files may import the three that can reach outside this process at all.
# This is the stronger half of the alias answer: an import names its module
# whatever it calls it locally, so a new module reaching for `socket` fails here
# before anything has to work out what it did with it.
ALLOWED_IMPORTS = {
    ("beantester/utils.py", "socket"):
        "the route probe and the machine's own name",
    ("beantester/settings.py", "socket"):
        "the machine's own services file, for port labels",
    ("beantester/nettools/portcheck.py", "socket"):
        "the port check: bind on a loopback address and close, nothing sent",
    ("beantester/nettools/ping.py", "socket"):
        "Ping's name lookup (getaddrinfo, below) and the address family constants",
    ("beantester/nettools/nat.py", "socket"):
        "the NAT and STUN tool's sockets and its two name lookups (below)",
    ("beantester/nettools/nat.py", "ssl"):
        "the NAT and STUN tool's TURN over TLS: the default context, below, imported in "
        "the one function that makes the TLS connection",
    ("beantester/nettools/portscan.py", "socket"):
        "the Port scan's sockets (below) and the address family constants",
    ("beantester/nettools/reach.py", "socket"):
        "one place asked for its answer time: a TCP connection where a ping gets no answer, "
        "and a name the system resolver is asked for (below)",
    ("beantester/nettools/devices.py", "socket"):
        "the Devices tool: the empty datagrams that make the system ask who has an address, "
        "and the names of the devices found (below)",
    ("beantester/dnsquery.py", "socket"):
        "Where is the problem?: one question to this computer's own DNS server (below)",
    ("beantester/legal.py", "ssl"):
        "the version of the OpenSSL the Windows zip ships, for --license, the About "
        "window and the SBOM: ssl.OPENSSL_VERSION_INFO, read when asked. No call, no "
        "context, no connection",
    ("beantester/icmpsock.py", "socket"):
        "Ping on Linux: the ICMP socket an echo request goes through (below)",
    ("beantester/netlink.py", "socket"):
        "Linux: the netlink socket to this machine's kernel - sock_diag and rtnetlink (below)",
    ("beantester/localchannel/linux.py", "socket"):
        "Linux: the open window's channel for AI assistant apps, a unix socket (below)",
    ("beantester/gui/links.py", "webbrowser"):
        "the page buttons (support page, GitHub page), opened on a click",
    ("beantester/winenv.py", "subprocess"):
        "list2cmdline, a pure string helper - nothing here spawns anything",
    ("beantester/proxy.py", "subprocess"):
        "Linux: gsettings, which reads the desktop's proxy settings (below)",
    ("beantester/linuxenv.py", "subprocess"):
        "Linux: pkexec, which asks for root and starts the window again (below)",
    ("beantester/person_helper.py", "subprocess"):
        "Linux: this same program as the person beside a root window, and the "
        "system's sound player for the tones (below)",
    ("beantester/mcp/sessions.py", "subprocess"):
        "the tests an AI assistant starts: this same program as a command-line "
        "session, and Linux's `sudo -n true` (below)",
}

# The exceptions, each with the reason it exists. A call on one of these modules
# that is not listed here fails, and an entry naming code that is gone fails too -
# the registry is exact in BOTH directions, like the probe inventory in
# `internal_tools/baseline.py`. Stale permission is how an allowlist rots into a
# blindfold.
#
# 🔴 Instance methods are deliberately NOT chased. ``s.send(...)`` on a socket
# object is invisible here, and it does not need to be: a socket cannot exist
# without passing through ``socket.socket`` or ``socket.create_connection``,
# which are gated above. The gate sits at CREATION, which is one place instead of
# every method a socket has. Verified rather than assumed - both
# ``socket.socket(); s.send(...)`` and the ``sendto`` form are caught by the
# canary below, at the constructor.
ALLOWED_CALLS = {
    ("beantester/utils.py", "socket", "socket"):
        "the connected-UDP route probe: it records a default peer to ask the "
        "routing table which interface would be used, and sends nothing",
    ("beantester/utils.py", "socket", "gethostname"):
        "the machine's own name, for the session panel and the repro report",
    ("beantester/utils.py", "socket", "gethostbyname"):
        "fallback for host_identity when the route probe finds no address. "
        "Owner's decision 2026-09-03: kept as an exception, to be measured later - "
        "a name resolution CAN put a query on the wire, and nobody has checked "
        "whether this one does",
    ("beantester/settings.py", "socket", "getservbyport"):
        "reads the machine's own services file to label a well-known port",
    ("beantester/nettools/portcheck.py", "socket", "socket"):
        "the port check's probe: a socket bound to 127.0.0.1 or ::1 and closed at once, "
        "to see whether the system hands the port out. No listen, no connect, no send - "
        "test_nettools_portcheck.py::test_a_port_check_only_creates_and_binds_sockets_"
        "on_loopback runs it under an audit hook",
    ("beantester/nettools/ping.py", "socket", "getaddrinfo"):
        "the Tools tab's Ping: a NAME the person typed, looked up once when they press "
        "Start, by the system's own resolver (on Windows the hosts file, its cache, then "
        "its DNS servers) - the lookup any program makes for a name. A text that is not "
        "plainly an address or a host name is refused before it (nettools/ping.py::parse), "
        "so nothing else reaches the resolver",
    ("beantester/nettools/nat.py", "socket", "getaddrinfo"):
        "the Tools tab's NAT and STUN: the two server NAMES the person typed, looked up "
        "once when they press Ping, by the system's own resolver. A text that is not an "
        "address or a host name with an optional port is refused before it "
        "(nettools/nat.py::parse_server, which uses Ping's reading of a name)",
    ("beantester/nettools/nat.py", "socket", "socket"):
        "the Tools tab's NAT and STUN, only after Check: UDP sockets that send STUN Binding "
        "requests and TURN Allocates to the two typed servers and a few dozen test "
        "datagrams to this network's own public address (the one the STUN server's first "
        "answer gave), a TCP connection for one Allocate per TCP or TLS transport, and the "
        "route probe - a connected UDP socket that asks the routing table and sends "
        "nothing. tests/test_nettools_nat.py runs every job against a router held in memory",
    ("beantester/nettools/portscan.py", "socket", "socket"):
        "the Tools tab's Port scan, only after Scan: a TCP connection or a UDP datagram "
        "to each port the person chose, on the ONE address they typed (a name looked up "
        "by Ping's resolve), closed at once - a TCP one with a reset, nothing sent on it. "
        "tests/test_nettools_portscan.py::test_a_scan_connects_only_to_the_address_typed "
        "runs a scan under an audit hook",
    ("beantester/nettools/reach.py", "socket", "socket"):
        "Where is the problem?, Lag under load and Compare servers, only after their button: "
        "a TCP connection, closed at once with nothing sent on it, to a server the person "
        "typed with a port, or to port 443 or 80 of a typed server, 1.1.1.1 or 8.8.8.8 when "
        "it answers no ping",
    ("beantester/nettools/reach.py", "socket", "getaddrinfo"):
        "Where is the problem?, only after Check and only where the DNS server never answers "
        "a direct question: the system's own resolver is asked for one.one.one.one or "
        "dns.google, to tell whether names work",
    ("beantester/nettools/devices.py", "socket", "socket"):
        "the Tools tab's Devices, only after Scan: one empty UDP datagram (port 9) to each "
        "address of the ONE network of this computer the person chose, which makes the "
        "system ask who has it",
    ("beantester/nettools/devices.py", "socket", "getnameinfo"):
        "the Tools tab's Devices: the name of each device found, asked of the system's own "
        "resolver (at home the router answers)",
    ("beantester/nettools/devices.py", "socket", "gethostname"):
        "this computer's own name for its own row: read from the system, nothing sent",
    ("beantester/dnsquery.py", "socket", "socket"):
        "Where is the problem?, only after Check: one UDP question for one.one.one.one or "
        "dns.google to the DNS server this computer is set to use, a round. The socket is "
        "connected, so it takes an answer from that server alone",
    ("beantester/nettools/nat.py", "ssl", "create_default_context"):
        "the Tools tab's NAT and STUN, its TLS transports only: the TLS context every TURN "
        "over TLS row is made with - the server's certificate checked against this "
        "computer's trusted roots and against the typed name, TLS 1.2 at least. Nothing "
        "may make a context check less (TLS_WEAKENING, below)",
    ("beantester/icmpsock.py", "socket", "socket"):
        "the Tools tab's Ping on Linux: the ICMP socket ONE echo request to the typed "
        "address goes through - the system's ping socket, or a raw one under sudo - "
        "opened for that request and closed before echo() returns. kind() opens one and "
        "closes it at once to ask whether Ping is here, and sends nothing",
    ("beantester/icmpsock.py", "socket", "if_nametoindex"):
        "the number of a named interface, for an IPv6 zone typed as a name "
        "(fe80::1%eth0): a lookup in this machine's own interface list, nothing sent",
    ("beantester/netlink.py", "socket", "socket"):
        "a netlink socket (AF_NETLINK): it talks to this machine's kernel and to nothing "
        "else. sock_diag: the list of TCP sockets, and for tcpreset the one SOCK_DESTROY "
        "a reset is - what a destroy makes the kernel send is SOCK_DESTROY's entry in "
        "WIRE_FUNCTIONS. rtnetlink: the lists of adapters, addresses and routes, and a "
        "route lookup (what `ip route get` asks), all answered from the kernel's tables. "
        "Opened per request and closed before it returns",
    ("beantester/localchannel/linux.py", "socket", "socket"):
        "Linux: the open window's channel for AI assistant apps - a unix socket "
        "(AF_UNIX) in a folder of this machine, which reaches no network; the kernel "
        "names the process at its other end (SO_PEERCRED)",
    ("beantester/localchannel/linux.py", "socket", "socketpair"):
        "Linux: the window channel's wake-up pair, a unix socket pair inside this one "
        "process",
    ("beantester/gui/links.py", "webbrowser", "open_new_tab"):
        "opens the support page or the project's GitHub page in the user's browser, "
        "only when they click its button (header or About window)",
}

# Every library the package loads through ctypes. All eleven are local Windows APIs.
# This is the check that closes the hole a module-name scan cannot see -
# `windll.wininet` needs no import statement.
#
# `winhttp` (2026-10-14, the owner's choice for the Adapters tool's proxy row) IS an
# HTTP client library, and is here for two of its READS only:
# WinHttpGetIEProxyConfigForCurrentUser and WinHttpGetDefaultProxyConfiguration
# (`beantester/proxy.py`). Measured on a VM with Windows Filtering Platform
# auditing: 1000 reads with automatic detection, a setup script and a manual proxy
# set raised no event from the reading program, while a control datagram did. Its
# sending functions are in WIRE_FUNCTIONS, so the library is allowed and the
# requests are not - the same arrangement as iphlpapi.
#
# 🔴 This used to say "none of them speaks a network protocol", and that was
# false for `iphlpapi`: the socket-table reader (`portmap.py`) needs it, and the
# SAME DLL exports `IcmpSendEcho2`, `SendARP` and the DHCP renew calls - functions
# that put a packet on the wire. Found 2026-09-21 while sizing a "ping" feature:
# a ping written through iphlpapi would have passed this guard without one red
# line. A library name is therefore not enough for that one library; the
# FUNCTIONS are watched too, in WIRE_FUNCTIONS below.
ALLOWED_LIBRARIES = {
    "advapi32", "dwmapi", "iphlpapi", "kernel32", "ntdll", "shcore", "shell32",
    "user32", "uxtheme", "winhttp", "winmm",
}

# A library that IS a network library, allowed in ONE module and nowhere else:
# library -> (the module, why). `ws2_32` is Winsock itself (2026-11-12, the Port scan):
# Python's own sockets go through it already, and the scan reaches it by ctypes for one
# call Python's `socket.ioctl` does not know, WSAIoctl(SIO_TCP_INITIAL_RTO) - how a
# connection attempt is retried, which sends nothing itself. Its sending exports with
# a name of their own are in WIRE_FUNCTIONS below; its plain `send`, `sendto` and
# `connect` share their names with every Python socket's methods and cannot be
# matched that way - so the library is held to the one module, which is already a
# tool the Tools tab's promise names as sending.
PLACED_LIBRARIES = {
    "ws2_32": ("beantester/nettools/portscan.py",
               "WSAIoctl(SIO_TCP_INITIAL_RTO) for the Port scan and for reach.by_tcp: a refused "
               "port answers at once instead of after Windows tries again"),
}

# Exports of an ALLOWED library that send something. Each name with what it puts
# on the wire, from Microsoft Learn (read 2026-09-21): the ICMP echo family
# ("IcmpSendEcho function ... sends an IPv4 ICMP echo request"), the ARP pair
# ("SendARP ... sends an Address Resolution Protocol request", "ResolveIpNetEntry2
# ... by sending ARP requests ... or neighbor solicitation requests") and the DHCP
# pair ("IpRenewAddress ... renews a lease ... IpReleaseAddress ... releases").
# All exported by Iphlpapi.dll (Requirements tables).
#
# Matched by NAME wherever it appears - as an attribute (`lib.IcmpSendEcho2`, which
# is how `portmap._Native` spells its own calls, off a handle a static scan cannot
# trace) and as a string (`getattr(lib, "IcmpSendEcho2")`, `lib["IcmpSendEcho2"]`).
# The names are specific enough that a match is a use, not a coincidence; prose in
# a docstring is exempt the same way a URL in a docstring is.
#
# Not claimed complete: iphlpapi has hundreds of exports and this lists the ones
# the documentation says transmit. Adding one here is a decision, removing one is
# a hole. A use arrives with an entry in WIRE_ALLOWED below and its reason.
#
# SetTcpEntry is here by MEASUREMENT, not by Learn's words (Learn says only that it
# "sets the state of a TCP connection"): 2026-10-14, deleting an open connection's
# TCB made Windows send a RST to the far end - seen there 1 ms later over a real
# adapter, and over loopback.
#
# SOCK_DESTROY is Linux's, and a number in a netlink request rather than a function
# (``include/uapi/linux/sock_diag.h``) - matched as a NAME too, which is how a module
# spells a constant of the kernel's. MEASURED 2026-10-26 on Ubuntu 26.04: destroying an
# open connection's socket made the kernel send a RST to the far end (ECONNRESET there).
# A module that writes the bare number 21 walks past this, as a module that writes an
# ordinal past ``iphlpapi`` would: a name list is a floor, not a proof.
#
# winhttp's, from Microsoft Learn (read 2026-10-14): WinHttpSendRequest "sends the
# specified request to the HTTP server", WinHttpWriteData "writes request data to
# an HTTP server", the WebSocket send, shutdown ("sends a close frame") and close;
# and the proxy discovery calls - WinHttpGetProxyForUrl(Ex) "downloads a Proxy
# Auto-Configuration (PAC) file" and can find it, like
# WinHttpDetectAutoProxyConfigUrl, "using DHCP and DNS". The two READS
# `beantester/proxy.py` makes are none of these.
WIRE_FUNCTIONS = {
    "IcmpSendEcho": "an IPv4 ICMP echo request (a ping)",
    "IcmpSendEcho2": "the same, asynchronous form",
    "IcmpSendEcho2Ex": "the same, with a chosen source address",
    "Icmp6SendEcho2": "an IPv6 ICMP echo request",
    "SendARP": "an ARP request",
    "ResolveIpNetEntry2": "an ARP request or an IPv6 neighbour solicitation",
    "IpRenewAddress": "a DHCP renewal",
    "IpReleaseAddress": "a DHCP release",
    "WinHttpSendRequest": "an HTTP request",
    "WinHttpWriteData": "an HTTP request's body",
    "WinHttpWebSocketSend": "WebSocket data",
    "WinHttpWebSocketShutdown": "a WebSocket close frame",
    "WinHttpWebSocketClose": "a WebSocket close",
    "WinHttpGetProxyForUrl": "proxy discovery (DHCP, DNS) and a PAC download",
    "WinHttpGetProxyForUrlEx": "the same, asynchronous form",
    "WinHttpDetectAutoProxyConfigUrl": "proxy discovery over DHCP and DNS",
    "SetTcpEntry": "a TCP reset to the far end of the connection it deletes",
    "SOCK_DESTROY": "on Linux, a TCP reset to the far end of the connection whose socket it destroys",
    # ws2_32's, from Microsoft Learn (read 2026-11-12): the sending calls with names of
    # their own. The library is held to one module (PLACED_LIBRARIES above).
    "WSASend": "data on a connected socket",
    "WSASendTo": "a datagram to an address",
    "WSASendMsg": "data or a datagram, with control information",
    "WSAConnect": "a connection to an address",
    "WSAConnectByNameW": "a name looked up and connected to",
    "WSAConnectByNameA": "the same, ANSI form",
    "WSAConnectByList": "a connection to one of a list of addresses",
    "TransmitFile": "a file over a connected socket",
    "TransmitPackets": "data or files over a connected socket",
}

# The one place each sending function may be named, with why that is the product
# working as promised rather than a way out. Exact in both directions, like the
# registries above: an entry nothing matches any more fails.
#
# SetTcpEntry (2026-10-14, the owner's decision for "Reset this connection" on the
# Connections page): the tester picks one of THEIR connections and asks for it to
# break; the reset goes to the far end of that connection and nowhere else - the
# same thing the engine's own RST impairment does on that page. The module is not
# imported by the Tools tab, whose promise stays (test below).
#
# The ICMP echo pair (2026-10-19, the owner's decision for the Tools tab's Ping, with
# the promise reworded to say so): an echo request to the address the person typed,
# one at a time, from Ping to Stop - what `ping.exe` sends. `icmp.py` is the one
# module allowed to make it, and the Tools tab's promise names the tool (below).
WIRE_ALLOWED = {
    ("beantester/tcpreset.py", "SetTcpEntry"):
        "resets the one connection the tester chose in the Connections row menu",
    ("beantester/tcpreset.py", "SOCK_DESTROY"):
        "the same reset on Linux (2026-10-26): that one connection's socket, by its id",
    ("beantester/icmp.py", "IcmpSendEcho2"):
        "Ping on the Tools tab: an IPv4 echo request to the typed address, Ping to Stop",
    ("beantester/icmp.py", "Icmp6SendEcho2"):
        "the same request for an IPv6 address",
}

# A process is the other way out of a sandbox: `curl`, `powershell -c Invoke-
# WebRequest`, `bitsadmin`. MEASURED: the shipped package spawns NOTHING today,
# so this is a floor rather than a budget. `winenv.py` imports subprocess for
# `list2cmdline`, a pure string helper, which is why the import is not the test.
# 🔴 `popen` was missing until 2026-09-03 and `os.popen("curl ...")` walked
# through - the plainest spelling of the thing this check exists to stop. The
# lesson is not "add popen": it is that a list of names is only as good as the
# person who wrote it, so the canary below carries a case for each family rather
# than trusting the list to be complete.
SPAWN_CALLS = {"run", "Popen", "call", "check_call", "check_output", "system",
               "popen", "startfile", "posix_spawn", "posix_spawnp",
               "spawnl", "spawnle", "spawnlp", "spawnv", "spawnve", "spawnvp",
               "execl", "execle", "execlp", "execv", "execve", "execvp",
               "execvpe", "fork", "forkpty"}

# An endpoint appears in the code as a string before anything calls it, so a URL
# outside these two files is an early warning. The rule is the PLACE, not a list
# of addresses, so adding a third-party component (convention 35 requires its
# source URL) does not have to touch this test.
URL_HOMES = {"beantester/appinfo.py", "beantester/legal.py"}


def _shipped():
    """Every Python file that goes into the release, repo-relative."""
    out = [LAUNCHER]
    for base, dirs, files in os.walk(PACKAGE):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        out += [os.path.join(base, f) for f in files if f.endswith(".py")]
    return sorted((os.path.relpath(p, ROOT).replace("\\", "/"), p) for p in out)


def _docstring_nodes(tree):
    """The string constants that are docstrings, by identity.

    Prose is not an endpoint. ``views.py`` explains its search syntax with
    ``http://x`` in a docstring, and a scan that cannot tell that from a
    hard-coded address would be a scan people learn to ignore.
    """
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                    and isinstance(first.value.value, str)):
                out.add(id(first.value))
    return out


LOADERS = ("windll", "cdll", "oledll")


def _library_name(node):
    """The ctypes library a node names, or None. Handles every loader form.

    Three spellings reach the same place and all three are read: the attribute
    chain ``ctypes.windll.kernel32``, the same chain after ``from ctypes import
    windll`` (where the base is a bare name), and the explicit
    ``ctypes.WinDLL("iphlpapi.dll")``. An alias on ``ctypes`` itself needs no
    special case - the loader attribute is what is matched, not the module name.
    """
    if isinstance(node, ast.Attribute):
        base = node.value
        if isinstance(base, ast.Attribute) and base.attr in LOADERS:
            return node.attr
        if isinstance(base, ast.Name) and base.id in LOADERS:
            return node.attr
    if isinstance(node, ast.Call):
        name = getattr(node.func, "attr", "") or getattr(node.func, "id", "")
        if name in ("WinDLL", "CDLL", "OleDLL", "LoadLibrary") and node.args:
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                return first.value
    return None


def _local_names(tree):
    """What the local names in this module actually refer to.

    Returns ``(modules, symbols)``: ``modules`` maps a local name to the watched
    module it stands for (``import socket as s`` -> ``{"s": "socket"}``), and
    ``symbols`` maps a bare name to the ``(module, attribute)`` it was imported
    from (``from subprocess import run`` -> ``{"run": ("subprocess", "run")}``).

    Without this the scan only sees one spelling out of three, which is exactly
    how it looked until somebody fed it the other two.
    """
    modules, symbols = {}, {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top in WATCHED_MODULES:
                    modules[alias.asname or alias.name] = top
        elif isinstance(node, ast.ImportFrom):
            top = (node.module or "").split(".")[0]
            if top in WATCHED_MODULES:
                for alias in node.names:
                    symbols[alias.asname or alias.name] = (top, alias.name)
    return modules, symbols


def _url_scheme(text):
    """The scheme of a URL literal, or ``''``. Never raises.

    🔴 The first version did ``split("://")[0].rsplit(None, 1)[-1]`` and a string
    that is exactly ``"://"`` made it raise ``IndexError`` - so a module carrying
    that literal would have taken the whole guard down instead of reporting
    anything. A scanner that crashes is worse than one that misses: the miss is
    silent, the crash is a red build nobody can read.
    """
    head = text.split("://")[0].strip()
    if not head:
        return ""
    return head.rsplit(None, 1)[-1].lower()


def _folded_string(node):
    """The string a literal expression spells, or None.

    A constant, or ``+`` over constants: ``"Icmp" + "SendEcho2"`` is the plainest
    way to keep a name out of a text search, and the interpreter folds it before
    anything runs, so the scan folds it too. What this does NOT fold, said
    plainly: a name assembled from a variable, ``"".join(...)``, a format - those
    are the runtime layer's to catch, and only where a Windows DLL loads.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _folded_string(node.left), _folded_string(node.right)
        if left is not None and right is not None:
            return left + right
    return None


def _string_findings(node, docstrings):
    """What one string expression gives away: an endpoint, or a sending function
    named by its string (``getattr(lib, "IcmpSendEcho2")``, ``lib["..."]`` - the
    string IS the lookup, whatever surrounds it). Docstrings are prose, not code.

    Split out of ``findings`` for the complexity ratchet (`tests/test_code_shape.py`):
    the wire check pushed that function into the crowd band, and the ratchet's
    answer is a smaller function, not a bigger number.
    """
    if id(node) in docstrings:
        return []
    text = _folded_string(node)
    if text is None:
        return []
    out = []
    if "://" in text and _url_scheme(text) in ("http", "https", "ftp", "ws", "wss"):
        out.append(("url", text[:60], node.lineno))
    if text in WIRE_FUNCTIONS:
        out.append(("wire", text, node.lineno))
    return out


def _wire_name(node):
    """The sending name ``node`` spells, if any. A function reached as an attribute, off
    whatever holds the library - a loader chain or a handle stored in an instance;
    matching the attribute alone is what covers the handle case, which no static scan
    can trace. Or a plain name: a constant a module holds of the kernel's, the way
    Linux's SOCK_DESTROY is held."""
    if isinstance(node, ast.Attribute):
        name = node.attr
    elif isinstance(node, ast.Name):
        name = node.id
    else:
        return None
    return name if name in WIRE_FUNCTIONS else None


def _tls_weakening(node, docstrings):
    """The TLS_WEAKENING name ``node`` spells - as an attribute, a bare name or a
    string that is not a docstring - or None."""
    if isinstance(node, ast.Attribute):
        name = node.attr
    elif isinstance(node, ast.Name):
        name = node.id
    elif isinstance(node, ast.alias):
        name = node.name
    elif id(node) not in docstrings:
        name = _folded_string(node)
    else:
        name = None
    return name if name in TLS_WEAKENING else None


def findings(source, rel):
    """Every network finding in one module: a list of ``(kind, detail, line)``.

    One function rather than five scattered loops, because the canary at the
    bottom has to be able to point the SAME code at something known-bad. A
    scanner that can only be run against the tree it was written for cannot be
    shown to work.
    """
    found = []
    tree = ast.parse(source)
    docstrings = _docstring_nodes(tree)
    modules, symbols = _local_names(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top in FORBIDDEN_MODULES:
                    found.append(("import", alias.name, node.lineno))
                elif top in REACHING_MODULES:
                    # Reported whether or not it is registered - the test decides.
                    # An import states its module whatever the local name becomes,
                    # so this is the check an alias cannot walk around.
                    found.append(("watched-import", (rel, top), node.lineno))
        elif isinstance(node, ast.ImportFrom):
            top = (node.module or "").split(".")[0]
            if top in FORBIDDEN_MODULES:
                found.append(("import", node.module, node.lineno))
            elif top in REACHING_MODULES:
                found.append(("watched-import", (rel, top), node.lineno))
        elif isinstance(node, ast.Call):
            func = node.func
            owner = name = None
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                owner, name = modules.get(func.value.id), func.attr
            elif isinstance(func, ast.Name) and func.id in symbols:
                owner, name = symbols[func.id]
            if owner in CALLED_MODULES:
                found.append(("call", (rel, owner, name), node.lineno))
            if owner in ("subprocess", "os") and name in SPAWN_CALLS:
                found.append(("spawn", "%s.%s" % (owner, name), node.lineno))
        weakening = _tls_weakening(node, docstrings)
        if weakening:
            found.append(("tls", weakening, getattr(node, "lineno", 0)))
        found.extend(_string_findings(node, docstrings))
        wire = _wire_name(node)
        if wire:
            found.append(("wire", wire, node.lineno))
        library = _library_name(node)
        if library:
            found.append(("library", library.lower().removesuffix(".dll"),
                          getattr(node, "lineno", 0)))
    return found


def _scan():
    """Every finding across the shipped package, keyed by kind."""
    out = {}
    for rel, path in _shipped():
        with open(path, encoding="utf-8") as handle:
            for kind, detail, line in findings(handle.read(), rel):
                out.setdefault(kind, []).append((rel, detail, line))
    return out


# -- layer A: what the code SAYS --------------------------------------------- #
def test_the_shipped_package_imports_no_network_client():
    """Not one of the modules that exist to talk to a network is imported."""
    bad = ["%s:%d imports %s" % (rel, line, detail)
           for rel, detail, line in _scan().get("import", [])]
    check("no network client is imported by the shipped package", not bad, f"({bad})")


def test_every_socket_and_browser_use_is_a_named_exception():
    """The two modules that CAN reach out are allowed only where it is written down.

    Exact in both directions. A call with no entry fails, and an entry whose code
    has moved fails too - a permission nobody can point at any more is how an
    allowlist quietly becomes a blindfold.
    """
    used = {detail for _rel, detail, _line in _scan().get("call", [])}
    unlisted = sorted(c for c in used if c not in ALLOWED_CALLS)
    check("every socket/webbrowser call is a named exception", not unlisted,
          f"(add it to ALLOWED_CALLS with the reason, or remove it: {unlisted})")
    stale = sorted(entry for entry in ALLOWED_CALLS if entry not in used)
    check("no exception is listed for code that is gone", not stale,
          f"(remove it from ALLOWED_CALLS: {stale})")


def test_only_named_files_may_import_a_module_that_reaches_outside():
    """The alias-proof half: an import names its module whatever it calls it.

    ``import socket as s`` and ``from socket import create_connection`` both
    carry the word ``socket`` in the statement, so registering the IMPORT catches
    a new module reaching for one of these before anything has to work out what
    it did with the name afterwards. Exact in both directions, like the calls.
    """
    used = {detail for _rel, detail, _line in _scan().get("watched-import", [])}
    unlisted = sorted(i for i in used if i not in ALLOWED_IMPORTS)
    check("only named files import socket, webbrowser or subprocess", not unlisted,
          f"(add it to ALLOWED_IMPORTS with the reason: {unlisted})")
    stale = sorted(entry for entry in ALLOWED_IMPORTS if entry not in used)
    check("no import permission outlives the import", not stale,
          f"(remove it from ALLOWED_IMPORTS: {stale})")


def test_no_shipped_code_weakens_tls():
    """The one TLS context the program makes is ``ssl.create_default_context()``: the
    server's certificate checked against this computer's roots and against the name,
    TLS 1.2 at least. Nothing in the package may turn any of that down or make a
    context another way - no exception, no registry."""
    bad = ["%s:%d %s" % (rel, line, detail) for rel, detail, line in _scan().get("tls", [])]
    check("no shipped code weakens TLS or makes its own context", not bad, f"({bad})")


def test_the_default_context_checks_what_security_md_says():
    """What the guard above keeps in place, on the Python the packages are built with:
    a certificate required, for the name asked, TLS 1.2 at least (the default since
    Python 3.10). A scanner that models older Pythons reads the default context as
    allowing TLS 1.0 and 1.1; this is the measured answer."""
    import ssl
    context = ssl.create_default_context()
    check("a certificate is required", context.verify_mode == ssl.CERT_REQUIRED)
    check("for the name asked", context.check_hostname)
    check("TLS 1.2 at least", context.minimum_version >= ssl.TLSVersion.TLSv1_2,
          f"({context.minimum_version!r})")


def test_the_tls_guard_rejects_each_way_to_weaken_it():
    """The canary for the check above, and for the one allowed call."""
    weak = {
        "no certificate check": "import ssl\nc = ssl.create_default_context()\n"
                                "c.check_hostname = False\nc.verify_mode = ssl.CERT_NONE\n",
        "the unverified context": "import ssl\nssl._create_unverified_context()\n",
        "a context of its own": "from ssl import SSLContext, PROTOCOL_TLS_CLIENT\n"
                                "SSLContext(PROTOCOL_TLS_CLIENT)\n",
        "an older TLS allowed": "import ssl\nc = ssl.create_default_context()\n"
                                "c.minimum_version = ssl.TLSVersion.TLSv1\n",
        "an attribute by its string": "import ssl\nsetattr(c, 'check_hostname', False)\n",
        "roots of its own": "import ssl\nc = ssl.create_default_context()\n"
                            "c.load_verify_locations('roots.pem')\n",
    }
    for name, source in weak.items():
        caught = [d for kind, d, _l in findings(source, "beantester/x.py") if kind == "tls"]
        check(f"{name} is caught", caught, "(the TLS guard read nothing)")
    allowed = ("def ask(raw, name):\n    import ssl\n"
               "    return ssl.create_default_context().wrap_socket(raw, server_hostname=name)\n")
    found = findings(allowed, "beantester/nettools/nat.py")
    check("the default context is not a weakening", not [f for f in found if f[0] == "tls"],
          f"({found})")
    calls = {detail for kind, detail, _line in found if kind == "call"}
    check("and its one call is seen, so ALLOWED_CALLS holds it",
          calls == {("beantester/nettools/nat.py", "ssl", "create_default_context")},
          f"({calls})")
    other = findings("import ssl as s\ns.wrap_socket(raw)\n", "beantester/nettools/nat.py")
    check("any other call on ssl is a call the registry must name",
          ("beantester/nettools/nat.py", "ssl", "wrap_socket")
          in {detail for kind, detail, _line in other if kind == "call"}, f"({other})")


def test_opening_the_nat_panel_loads_no_tls_library():
    """OpenSSL loads with the first TLS row, not with the window: the panel and the
    tool's module import no ``ssl`` (measured in a fresh interpreter, because this
    one may have loaded it for another test)."""
    script = ("import sys\nsys.path.insert(0, %r)\n"
              "import beantester.gui.toolbox.nat, beantester.nettools.nat\n"
              "print('LOADED' if 'ssl' in sys.modules or '_ssl' in sys.modules else 'CLEAN')\n"
              % ROOT)
    proc = subprocess.run([sys.executable, "-c", script], cwd=ROOT, timeout=120,
                          capture_output=True, text=True, check=False)
    check("the panel imported at all", proc.returncode == 0, f"({proc.stderr[-800:]})")
    check("and loaded no TLS library", proc.stdout.strip().endswith("CLEAN"),
          f"({proc.stdout[-200:]})")


def test_ctypes_opens_only_local_windows_libraries():
    """No network library reaches the driver layer through ctypes.

    This is the check a module-name scan cannot do: ``windll.wininet`` needs no
    import statement, so nothing about its spelling looks like networking.
    """
    seen = {(rel, detail) for rel, detail, _line in _scan().get("library", [])}
    bad = sorted(placed_or_unallowed(seen))
    check("ctypes opens only local Windows libraries", not bad,
          f"(a library that can speak a protocol has no business here: {bad})")
    stale = sorted(library for library, (rel, _why) in PLACED_LIBRARIES.items()
                   if (rel, library) not in seen)
    check("every placed library is still loaded where it is placed", not stale, f"({stale})")


def placed_or_unallowed(seen):
    """The ``(module, library)`` pairs that are neither allowed everywhere nor loaded
    in the one module their PLACED_LIBRARIES entry names."""
    return [(rel, library) for rel, library in seen if library not in ALLOWED_LIBRARIES
            and PLACED_LIBRARIES.get(library, ("",))[0] != rel]


def test_a_placed_library_is_allowed_in_its_module_only():
    """The canary for PLACED_LIBRARIES: Winsock in the scan's module passes, the same
    load anywhere else is caught, and a library with no entry is caught everywhere."""
    check("ws2_32 where it is placed", not placed_or_unallowed(
        {("beantester/nettools/portscan.py", "ws2_32")}))
    check("ws2_32 anywhere else", placed_or_unallowed(
        {("beantester/nettools/ping.py", "ws2_32")}) == [("beantester/nettools/ping.py",
                                                          "ws2_32")])
    check("a library with no entry", placed_or_unallowed(
        {("beantester/nettools/portscan.py", "wininet")}) != [])


def unallowed_wire(wire):
    """The ``(rel, detail, line)`` wire findings WIRE_ALLOWED does not name."""
    return [(rel, detail, line) for rel, detail, line in wire
            if (rel, detail) not in WIRE_ALLOWED]


def test_no_allowed_library_is_used_to_send_a_packet():
    """The function-level half of the library check, for the libraries that can
    do both. `iphlpapi` reads the socket table for us and would ping for anybody:
    the name on the allowlist says nothing about which. A sending feature arrives
    with a WIRE_ALLOWED entry and a reason, not by passing this in silence."""
    wire = _scan().get("wire", [])
    bad = ["%s:%d %s (%s)" % (rel, line, detail, WIRE_FUNCTIONS[detail])
           for rel, detail, line in unallowed_wire(wire)]
    check("no shipped module reaches for a function that sends", not bad,
          f"(a function that puts a packet on the wire, through an allowed library: {bad})")
    seen = {(rel, detail) for rel, detail, _line in wire}
    stale = sorted(str(key) for key in WIRE_ALLOWED if key not in seen)
    check("every allowed sending function is still used where it is allowed", not stale,
          f"({stale})")


def test_the_wire_allowlist_names_a_place_not_a_function():
    """The canary for WIRE_ALLOWED: the allowed function anywhere ELSE is still
    caught, and the allowed place is not let off for a different function."""
    reset = "import ctypes\nlib = ctypes.WinDLL('iphlpapi.dll')\nlib.SetTcpEntry(row)\n"
    ping = "import ctypes\nctypes.windll.iphlpapi.IcmpSendEcho2(h, 0, 0, 0, 0, 0, 0, 0, 0, 0)\n"
    # Linux's reset: a constant of the kernel's, named where it is set and where it is used.
    destroy = "SOCK_DESTROY = 21\nrequest(SOCK_DESTROY, 5, 2, sid)\n"
    cases = {"the allowed call in its own module": (reset, "beantester/tcpreset.py", False),
             "the same call in any other module": (reset, "beantester/gui/pages/conns.py", True),
             "a ping in the allowed module": (ping, "beantester/tcpreset.py", True),
             "Linux's destroy in its own module": (destroy, "beantester/tcpreset.py", False),
             "the destroy anywhere else": (destroy, "beantester/sockdiag.py", True)}
    for name, (source, rel, caught) in cases.items():
        wire = [(rel, detail, line) for kind, detail, line in findings(source, rel)
                if kind == "wire"]
        check(name, bool(unallowed_wire(wire)) == caught, f"({wire})")


# The one child process the package may start, by its place - the arrangement of
# WIRE_ALLOWED: the call anywhere else is still caught, and an entry naming code that
# is gone fails. 2026-10-27, the owner's decision for the Adapters tool's proxy row on
# Linux: the desktop's proxy settings are read the way GNOME reads them, by gsettings,
# as the person whose desktop it is (as root it reads root's - measured).
SPAWN_ALLOWED = {
    ("beantester/proxy.py", "subprocess.run"):
        "Linux: gsettings list-recursively org.gnome.system.proxy, started through "
        "setpriv as the person who typed sudo; a fixed argv found on PATH, an "
        "environment of HOME, PATH and LC_ALL only, no terminal, a 2 s limit. Traced "
        "2026-10-27 (strace -f -e connect,socket,execve, Ubuntu 26.04): its only "
        "sockets were AF_UNIX ones to the system's account database, no D-Bus, no "
        "AF_INET or AF_INET6",
    ("beantester/linuxenv.py", "subprocess.run"):
        "Linux: pkexec from PATH, twice at most per start of the window - `pkexec "
        "--help` (10 s limit) to see whether it takes --keep-cwd, then pkexec running "
        "this same program as root, waited for while it runs. A fixed argv, an "
        "environment of the locale variables only, no shell. pkexec itself talks to "
        "polkitd over the system D-Bus (AF_UNIX); nothing here opens AF_INET or AF_INET6",
    ("beantester/person_helper.py", "subprocess.Popen"):
        "Linux, once per window: THIS program with --person-helper, as the person who "
        "asked for root (the window's own user otherwise). A fixed argv, stdin and "
        "stdout pipes to the window, an environment of PATH, HOME and the desktop "
        "session's addresses only. It talks to the person's session D-Bus (AF_UNIX: "
        "the desktop's portal) or X server, never AF_INET or AF_INET6",
    ("beantester/person_helper.py", "subprocess.run"):
        "Linux, when tones are on: pw-play, paplay or aplay from PATH (the first one "
        "found) with one WAV file the helper just wrote, a 5 s limit, no shell",
    ("beantester/mcp/sessions.py", "subprocess.Popen"):
        "once per test an AI assistant starts, with both switches on in Settings: THIS "
        "program with --mcp-session (and --simulate), directly, or on Linux through "
        "`sudo -n` or pkexec. A fixed argv - the assistant's settings arrive on the "
        "child's stdin, never as arguments - three pipes to the server, no shell. The "
        "child is the command-line session a person can start; it opens no connection",
    ("beantester/mcp/sessions.py", "subprocess.run"):
        "Linux, before a real test the server cannot run as root: `sudo -n true` from "
        "PATH - may sudo start this program without a password? A fixed argv, every "
        "stream to nothing, a 10 s limit, no shell; sudo reads its own policy files",
}


def unallowed_spawns(found):
    return [(rel, detail, line) for rel, detail, line in found
            if (rel, detail) not in SPAWN_ALLOWED]


def test_the_shipped_package_spawns_only_the_named_processes():
    """No child process but the ones named above (gsettings, pkexec), so no shelling
    out to curl, bitsadmin or PowerShell."""
    found = _scan().get("spawn", [])
    bad = ["%s:%d %s" % (rel, line, detail) for rel, detail, line in unallowed_spawns(found)]
    check("the shipped package spawns no process but the named ones", not bad, f"({bad})")
    seen = {(rel, detail) for rel, detail, _line in found}
    stale = sorted(str(key) for key in SPAWN_ALLOWED if key not in seen)
    check("every allowed process is still started where it is allowed", not stale, f"({stale})")


def test_the_spawn_allowlist_names_a_place_not_a_call():
    """The canary for SPAWN_ALLOWED: the allowed call in any other module is caught,
    and so is another way of starting a program in the allowed one."""
    run = "import subprocess\nsubprocess.run(['gsettings'])\n"
    popen = "import subprocess\nsubprocess.Popen(['curl', 'x'])\n"
    cases = {"the allowed call in its own module": (run, "beantester/proxy.py", False),
             "the same call anywhere else": (run, "beantester/adapters.py", True),
             "another spawn in the allowed module": (popen, "beantester/proxy.py", True)}
    for name, (source, rel, caught) in cases.items():
        found = [(rel, detail, line) for kind, detail, line in findings(source, rel)
                 if kind == "spawn"]
        check(name, bool(unallowed_spawns(found)) == caught, f"({found})")


def test_a_url_literal_lives_only_where_the_licence_needs_one():
    """An address in the code is an endpoint waiting for a caller.

    Allowed in exactly two files: ``appinfo.py`` holds the pages the
    buttons open (support, GitHub, the guides), and ``legal.py`` holds the component source URLs that
    convention 35 obliges us to publish. Docstrings are exempt - prose about a
    URL is not a URL.
    """
    bad = ["%s:%d %s" % (rel, line, detail)
           for rel, detail, line in _scan().get("url", []) if rel not in URL_HOMES]
    check("a URL literal lives only in appinfo.py or legal.py", not bad, f"({bad})")


# -- layer B: what the code DOES --------------------------------------------- #
# The hook is installed BEFORE beantester is imported, so module-level work is
# covered too. It runs in a subprocess because `sys.addaudithook` has no removal
# API: installed in the pytest interpreter it would slow every later test and
# leak into all of them. `tests/gui_harness.py` runs subprocesses for the same
# class of reason.
# What it costs, so nobody has to wonder: MEASURED 2026-09-03 on a bench that
# refuses a verdict when the difference is inside the noise
# (`internal_tools/bench_audit_hook.py`, two full runs). An installed hook charges
# **~235-310 ns per audit event** - the RATIO repeated at 4.66x and 4.76x, the
# absolute did not, so the range is the honest form. This run raises 2010 events,
# about half a millisecond, and the bench REFUSED a conclusion on this workload in
# both runs: against a 1.2 s run whose own spread is 50-200 ms it cannot be seen.
# The second that `--duration 1` waits out is what this test costs, not the hook.
AUDIT_SCRIPT = """
import io, json, sys
sys.path.insert(0, {root!r})

NET = ("socket.", "urllib.", "ftplib.", "smtplib.", "imaplib.", "poplib.",
       "http.", "ssl.", "webbrowser.", "subprocess.", "os.system", "os.exec",
       "os.spawn", "os.startfile")
FORBIDDEN = {forbidden!r}
WIRE = {wire!r}
seen, libraries, imports, wire, canary = [], set(), set(), set(), set()
phase = ["run"]

def hook(event, args):
    if event.startswith(NET):
        seen.append([event, repr(args)[:120]])
    elif event == "ctypes.dlopen":
        libraries.add(str(args[0]).lower().removesuffix(".dll"))
    elif event == "ctypes.dlsym":
        # (library, name) - the name is carried whether the lookup was an
        # attribute, getattr() or lib[...]; MEASURED 2026-09-21 on 3.14.7.
        if str(args[1]) in WIRE:
            (wire if phase[0] == "run" else canary).add(str(args[1]))
    elif event == "import":
        top = str(args[0]).split(".")[0]
        if top in FORBIDDEN:
            imports.add(str(args[0]))

sys.addaudithook(hook)

# A real run with impairment armed, through the real entry point.
from beantester.cli import run_cli
out, err = io.StringIO(), io.StringIO()
try:
    code = run_cli(["--simulate", "--loss", "10", "--latency", "50",
                    "--duration", "1"], out=out, err=err)
except SystemExit as exc:
    code = exc.code

# The one documented network primitive, exercised on purpose so the test can
# assert WHERE it goes rather than merely that it exists.
from beantester.utils import host_identity
host_identity()

# The run is over. Now the hook is shown the thing it exists to see - a LOOKUP
# of a sending function (never a call: dlsym resolves the symbol and sends
# nothing) - and it must report it, or every empty "wire" above was an empty
# hook, not a clean run. Windows only: there is no iphlpapi anywhere else.
phase[0] = "canary"
if sys.platform == "win32":
    import ctypes
    ctypes.WinDLL("iphlpapi.dll").IcmpSendEcho2

print("BEGIN_JSON" + json.dumps({{"exit": code, "events": seen,
                                 "libraries": sorted(libraries),
                                 "imports": sorted(imports),
                                 "wire": sorted(wire),
                                 "canary": sorted(canary),
                                 "platform": sys.platform}}))
"""

# What a healthy run is allowed to raise. MEASURED 2026-09-03: the CLI run on its
# own raises NOTHING, and every entry below comes from `host_identity`. The
# addresses are asserted, not just the event names - "a socket happened" would
# pass for a socket that shipped the user's traffic somewhere.
ALLOWED_EVENTS = {
    "socket.gethostname": "the machine's own name",
    "socket.__new__": "the two route probes, both SOCK_DGRAM",
    "socket.connect": "the route probes, to 8.8.8.8:80 and 2001:4860:4860::8888:80",
    "socket.gethostbyname": "the documented fallback when no route is found",
}
PROBE_ADDRESSES = ("8.8.8.8", "2001:4860:4860::8888")


def _audit_run():
    script = AUDIT_SCRIPT.format(root=ROOT, forbidden=sorted(RUNTIME_FORBIDDEN),
                                 wire=sorted(WIRE_FUNCTIONS))
    proc = subprocess.run([sys.executable, "-c", script], cwd=ROOT, timeout=180,
                          capture_output=True, text=True, check=False)
    marker = proc.stdout.find("BEGIN_JSON")
    assert marker >= 0, (
        "the audited run produced no result\n--- stdout ---\n%s\n--- stderr ---\n%s"
        % (proc.stdout[-1500:], proc.stderr[-1500:]))
    import json
    return json.loads(proc.stdout[marker + len("BEGIN_JSON"):])


def test_a_real_run_raises_no_network_audit_event():
    """Run the CLI for real and let the interpreter report what happened.

    This is the half that sees through a computed name, a dynamic import and a
    third-party Python library, none of which the AST above can read.

    🔴 The library check is VACUOUS on the Linux leg and that is worth saying,
    because a green run there would otherwise read as proof it does not give.
    MEASURED 2026-09-03 in WSL: the same five socket events fire with the same
    destinations, so the connection half is real on both runners, but `dlopen`
    comes back EMPTY - nothing loads a Windows library on Linux. The static
    ``test_ctypes_opens_only_local_windows_libraries`` above reads source, so it
    is the half that covers this everywhere.
    """
    result = _audit_run()
    check("the audited CLI run succeeded", result["exit"] == 0, f"({result['exit']})")
    unexpected = [e for e in result["events"] if e[0] not in ALLOWED_EVENTS]
    check("no unexpected network event was raised", not unexpected, f"({unexpected})")
    check("no forbidden module was imported at runtime", not result["imports"],
          f"({result['imports']})")
    bad = sorted(set(result["libraries"]) - ALLOWED_LIBRARIES)
    check("ctypes loaded only local Windows libraries", not bad, f"({bad})")
    # Same vacuity note as the libraries: `dlsym` fires only where a Windows DLL
    # is loaded, so on the Linux leg this list is empty for the wrong reason and
    # the static `test_no_allowed_library_is_used_to_send_a_packet` is the one
    # that counts there.
    check("no function that sends was looked up at runtime", not result["wire"],
          f"({result['wire']})")
    # The positive half, so the line above cannot pass on an empty hook: after the
    # run the script looks `IcmpSendEcho2` up (no call) and the hook must have
    # seen it. Off Windows there is nothing to look up and the check says so
    # instead of passing vacuously.
    if result["platform"] == "win32":
        check("the dlsym hook reports a sending function when shown one",
              "IcmpSendEcho2" in result["canary"], f"({result['canary']})")
    else:
        check("off Windows the canary has nothing to look up and reports nothing",
              not result["canary"], f"({result['canary']})")


def test_the_only_connection_goes_to_the_documented_route_probe():
    """Every ``connect`` names one of the two probe addresses, and nothing else.

    The event carries its destination, so this can say WHERE rather than "a
    socket was created" - the difference between a route lookup and an upload.
    """
    connects = [e[1] for e in _audit_run()["events"] if e[0] == "socket.connect"]
    check("something connected at all, or this test proves nothing", connects,
          "(host_identity did not run - the check would pass vacuously)")
    stray = [c for c in connects if not any(a in c for a in PROBE_ADDRESSES)]
    check("every connection goes to a documented route probe", not stray, f"({stray})")


# -- the Tools tab's own promise ------------------------------------------------ #
# README ("The window", the Tools chapter) says in as many words which tools on that
# page send anything over the network - and so that the others do not. Every tool it
# was planned to hold would be easiest to write with a socket - a port check, a
# ping, a DNS query - and the analysis of the tab split them into a basket that
# sends and one that does not. The registries above would let such a tool in with
# ONE entry and a reason, and the README sentence would go on saying the opposite:
# prose nothing checks.
#
# So the sentence stands only while every way out in the tab's files is either
# proved quiet (TOOLS_TAB_QUIET_EXCEPTIONS, with how) or belongs to a tool the
# sentence names (TOOLS_TAB_SENDING, with where it goes), found by the same
# `findings` the rest of this file uses (one scanner, canary-tested at the bottom).
# The sentence names the sending tools in bold, by their English tab names, and
# the tools in TOOLS_TAB_SENDING are exactly those with `sends` in the tab's own
# registry (`beantester/tool_registry.py`; the page of each one shows its sentence).
# A tool that starts to send therefore changes FOUR things or goes red: its code,
# this registry, its `sends` and the promise - and rewording the promise means
# editing TOOLS_TAB_PROMISE, because the README must carry this exact sentence:
# the promise cannot be edited away from its check by a README change alone.
#
# 2026-10-19, the owner's decision: Ping, the first tool that sends (basket B), and
# the promise reworded with it - before it the sentence was "Nothing on this tab
# sends anything over the network." 2026-11-09, the owner's decision: NAT and STUN,
# the second, named beside Ping. 2026-11-12, the owner's decision (2026-11-11): Port
# scan, the third. 2026-12-24, the owner's decision: Devices, Where is the problem?, Lag
# under load and Compare servers. Two of them ask addresses nobody typed, 1.1.1.1 and
# 8.8.8.8, which is why the promise names those with their owners. Port scan's UDP half on
# Windows may also open a WinDivert handle with SNIFF |
# RECV_ONLY for the ICMP the scanned address sends back - a copy of what arrives, which
# cannot send, drop or change anything (the shape of socketwatch's handle).
TOOLS_TAB_FILES = ("beantester/nettools/", "beantester/gui/toolbox/", "beantester/gui/pages/toolbox.py",
                   "beantester/gui/tool_job.py", "beantester/tool_registry.py",
                   "beantester/window/core/toolbox/", "beantester/window/pages/toolbox/",
                   "beantester/window/pages/tools.py")
TOOLS_TAB_PROMISE = ("Only **Ping**, **NAT and STUN**, **Port scan**, **Devices**, **Where is the "
                     "problem?**, **Lag under load** and **Compare servers** send "
                     "anything over the network, each only after you press its button. "
                     "**Ping** sends echo requests to the address you type, from Ping to Stop. "
                     "**NAT and STUN** sends a few requests to the two servers you type and small test "
                     "packets to this network's own public address, when you press Check. "
                     "**Port scan** connects to the ports you choose on the address you type, "
                     "from Scan to the end or Stop. **Devices** asks every address of the network you choose "
                     "whether a device is there, then pings the ones it finds and looks up "
                     "their names, from Scan to the end or Stop. **Where is the "
                     "problem?** asks your router, your provider's network, 1.1.1.1 (Cloudflare), 8.8.8.8 "
                     "(Google), your DNS server and the server you type, from Check to Stop. "
                     "**Lag under load** pings 1.1.1.1 or 8.8.8.8, from Measure to the end or Stop. "
                     "**Compare servers** asks the servers you type, from Compare to the end or "
                     "Stop.")

# What the tools named in the promise send, keyed exactly as TOOLS_TAB_QUIET_EXCEPTIONS:
# finding -> (the tool's id, or the ids of the tools that share the code, where it goes).
# Exact in both directions.
ASKERS = ("trouble", "loadlag", "compare")      # nettools/reach.py's tools (2026-12-24)
TOOLS_TAB_SENDING = {
    ("beantester/icmp.py", "wire", "IcmpSendEcho2"):
        (("ping", "devices", *ASKERS),
         "an IPv4 echo request: Ping's to the typed address, Devices' to the ones it found, "
         "the others' to a typed server, the router, 1.1.1.1 or 8.8.8.8 - from the tool's "
         "button to its end or Stop"),
    ("beantester/icmp.py", "wire", "Icmp6SendEcho2"):
        (("ping", *ASKERS), "the same request for an IPv6 address"),
    ("beantester/nettools/ping.py", "socket"):
        (("ping", "trouble", "compare"), "import for the name lookup below"),
    ("beantester/nettools/ping.py", "socket", "getaddrinfo"):
        (("ping", "trouble", "compare"),
         "a typed NAME, looked up once by the system's own resolver when the tool starts"),
    ("beantester/nettools/reach.py", "socket"):
        (ASKERS, "import for the connection and the lookup below"),
    ("beantester/nettools/reach.py", "socket", "socket"):
        (ASKERS, "a TCP connection, closed at once, to a typed server, 1.1.1.1 or 8.8.8.8 "
                 "that answers no ping"),
    ("beantester/nettools/reach.py", "socket", "getaddrinfo"):
        ("trouble", "one.one.one.one or dns.google, asked of the system's resolver where the "
                    "DNS server answers no direct question"),
    ("beantester/dnsquery.py", "socket"):
        ("trouble", "import for the question below"),
    ("beantester/dnsquery.py", "socket", "socket"):
        ("trouble", "one question a round to this computer's own DNS server, Check to Stop"),
    ("beantester/nettools/devices.py", "socket"):
        ("devices", "import for the datagrams and the names below"),
    ("beantester/nettools/devices.py", "socket", "socket"):
        ("devices", "one empty datagram to each address of the chosen network, after Scan"),
    ("beantester/nettools/devices.py", "socket", "getnameinfo"):
        ("devices", "the name of each device found, asked of the system's resolver"),
    ("beantester/icmpsock.py", "socket"):
        (("ping", "devices", *ASKERS), "import for the ICMP socket below"),
    ("beantester/icmpsock.py", "socket", "socket"):
        (("ping", "devices", *ASKERS),
         "on Linux, the same echo requests as IcmpSendEcho2 above, one socket each"),
    ("beantester/nettools/nat.py", "socket"):
        ("nat", "import for the sockets and the name lookup below"),
    ("beantester/nettools/nat.py", "socket", "getaddrinfo"):
        ("nat", "the two typed server NAMES, looked up once at Check by the system's resolver"),
    ("beantester/nettools/nat.py", "socket", "socket"):
        ("nat", "STUN and TURN requests to the two typed servers and test datagrams to this "
                "network's own public address, after Check"),
    ("beantester/nettools/nat.py", "ssl"):
        ("nat", "import for the TLS context below"),
    ("beantester/nettools/nat.py", "ssl", "create_default_context"):
        ("nat", "the TLS of the TURN server's TLS transports, after Check"),
    ("beantester/nettools/portscan.py", "socket"):
        ("portscan", "import for the sockets below"),
    ("beantester/nettools/portscan.py", "socket", "socket"):
        ("portscan", "a TCP connection or a UDP datagram to each chosen port of the typed "
                     "address, from Scan to the end or Stop"),
    ("beantester/nettools/portscan.py", "library", "ws2_32"):
        ("portscan", "WSAIoctl(SIO_TCP_INITIAL_RTO) on the scan's own TCP sockets: how a "
                     "refused connection is retried; it sends nothing itself"),
}

# Findings in a Tools-tab file that were checked NOT to send, each with how - keyed
# exactly as ALLOWED_IMPORTS / ALLOWED_CALLS are. Exact in both directions: an
# entry nothing matches any more fails, like the registries above.
TOOLS_TAB_QUIET_EXCEPTIONS: dict = {
    ("beantester/appinfo.py", "url", "https://donislawdev.com/support/"):
        "a constant. The diagnostics import appinfo for the version line of the "
        "report; the address is the Donate button's page (gui/links.py), opened in "
        "the browser on a click in the header or the About window, and nothing on "
        "this tab reads it.",
    ("beantester/appinfo.py", "url", "https://github.com/donislawdev/BeanNetworkTester"):
        "a constant, in the same module for the same reason: the GitHub button's "
        "page (gui/links.py), opened in the browser on a click in the header or the "
        "About window. Nothing on this tab reads it.",
    ("beantester/appinfo.py", "url", "https://beannetworktester.donislawdev.com"):
        "a constant, in the same module for the same reason: the website's guides, "
        "opened in the browser on a click in the help of a page (F1). Nothing on this "
        "tab reads it.",
    # The port check. How it was checked that it sends nothing, three ways: the
    # probe is bind + close on a LOOPBACK address (`nettools/portcheck.py::probe`,
    # read in full); an audit hook in a subprocess sees only
    # `socket.__new__` and `socket.bind`, every bind on 127.0.0.1 or ::1, with a
    # canary proving the same hook reports a connect
    # (`test_nettools_portcheck.py::test_a_port_check_only_creates_and_binds_sockets_
    # on_loopback`); and MEASURED 2026-09-24 on a Windows Server 2025 VM with firewall
    # prompts and WFP auditing on: a loopback bind raised only event 5158 (bind
    # permitted) and created no firewall rule, where a listen on 0.0.0.0 raised 5031
    # and made Windows add two inbound block rules for the program.
    ("beantester/nettools/portcheck.py", "socket"):
        "import for the loopback probe below",
    ("beantester/nettools/portcheck.py", "socket", "socket"):
        "bind on 127.0.0.1 or ::1 and close - checked three ways, see the comment above",
    # The port check asks winenv whether Windows logs every bind (`binds_audited`:
    # advapi32's AuditQuerySystemPolicy, a read of this machine's audit policy).
    # winenv's one `subprocess` import is in `_relaunch_params`, for
    # `subprocess.list2cmdline` - read in the stdlib: it quotes arguments into one
    # string and starts nothing.
    ("beantester/nettools/devices.py", "socket", "gethostname"):
        "this computer's own name for its own row: gethostname(2) reads it from the system",
    ("beantester/winenv.py", "subprocess"):
        "import for list2cmdline, a string function that starts nothing - see the comment above",
    # Ping on Linux takes an IPv6 zone typed as a name (fe80::1%eth0): if_nametoindex
    # asks this machine's own interface list for its number (an ioctl, SIOCGIFINDEX,
    # read in glibc and the kernel) - nothing goes on the wire.
    ("beantester/icmpsock.py", "socket", "if_nametoindex"):
        "a named interface's number, from this machine's own list - see the comment above",
    # The Adapters tool's proxy row on Linux asks gsettings for the desktop's proxy
    # settings. How it was checked that this sends nothing: strace -f -e
    # connect,socket,execve on the very command (setpriv to the person, then gsettings
    # list-recursively org.gnome.system.proxy), 2026-10-27 on Ubuntu 26.04 - its only
    # sockets were AF_UNIX ones to /run/systemd/userdb (the account database
    # --init-groups reads), no D-Bus, no AF_INET or AF_INET6. Reading a GSettings key
    # is a file read in dconf; only a write goes to a service.
    ("beantester/proxy.py", "subprocess"):
        "import for the gsettings run below",
    ("beantester/proxy.py", "spawn", "subprocess.run"):
        "gsettings reads the desktop's proxy settings, nothing sent - see the comment above",
}

# The ctypes libraries a Tools-tab file may load while the promise stands: today's
# ALLOWED_LIBRARIES, written out on purpose instead of referenced. Adding `dnsapi`
# to the package allowlist for a DNS tool must not quietly extend it to this tab.
# `iphlpapi` is here because its sending functions are watched one by one
# (WIRE_FUNCTIONS) - it reads the socket table and the adapters for the tab - and
# `winhttp` for the same reason: two reads of the proxy settings for the Adapters
# tool, its requests and discovery watched by name (2026-10-14).
TOOLS_TAB_QUIET_LIBRARIES = frozenset({
    "advapi32", "dwmapi", "iphlpapi", "kernel32", "ntdll", "shcore", "shell32",
    "user32", "uxtheme", "winhttp", "winmm",
})


def senders(registry):
    """The ids of every tool an entry of ``TOOLS_TAB_SENDING`` names, one or several."""
    named = set()
    for tools, _where in registry.values():
        named |= {tools} if isinstance(tools, str) else set(tools)
    return named


def _tab_key(rel, kind, detail):
    """A finding's key in the tab's two registries (the package registries' keys)."""
    return detail if kind in ("watched-import", "call") else (rel, kind, detail)


def tools_tab_reach(source, rel):
    """What in one Tools-tab file could put something on the network, beyond what
    is proved quiet and what the promise says the sending tools send."""
    out = []
    for kind, detail, line in findings(source, rel):
        if kind == "library" and detail in TOOLS_TAB_QUIET_LIBRARIES:
            continue
        key = _tab_key(rel, kind, detail)
        if key not in TOOLS_TAB_QUIET_EXCEPTIONS and key not in TOOLS_TAB_SENDING:
            out.append((kind, detail, line))
    return out


def tools_tab_files():
    """``(own, reached)``: the tab's files, and the package modules they import directly.

    A tool's work often lives outside the tab - the diagnostics run
    ``driver.doctor()`` - so a promise that read only the tab's own files would
    go on holding while that work learned to send. ONE level, measured: the whole
    import graph of the tab is 25 modules and reaches ``utils`` (the route probe
    behind the Session panel's addresses), code the tab imports without ever
    calling - and a guard that is red for code nobody on the tab runs is a guard
    people learn to list their way past. Derived, so the next tool's module is
    read the day it is imported.
    """
    own = [(rel, path) for rel, path in _shipped() if rel.startswith(TOOLS_TAB_FILES)]
    modules = package_modules()
    names = set()
    for _rel, path in own:
        eager, lazy = internal_imports(path)
        names |= eager | lazy
    own_rels = {rel for rel, _path in own}
    reached = sorted({(os.path.relpath(modules[name], ROOT).replace("\\", "/"), modules[name])
                      for name in names if name in modules})
    return own, [(rel, path) for rel, path in reached if rel not in own_rels]


def test_the_tools_tab_promise_holds_for_everything_its_code_can_send():
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    # Whitespace folded: the README wraps its lines, and a sentence across two of
    # them is still the sentence.
    check("README carries the exact promise this test guards",
          " ".join(readme.split()).count(TOOLS_TAB_PROMISE) == 1,
          "(reworded? change TOOLS_TAB_PROMISE with it - and decide what it now promises)")
    own, reached = tools_tab_files()
    check("the Tools tab's files were found", len(own) >= 5, f"({[r for r, _ in own]})")
    lost = [name for name in TOOLS_TAB_FILES if not any(rel.startswith(name) for rel, _path in own)]
    check("every place named above still has a file", not lost, f"({lost})")
    # The canary for the second half: the module a tool does its work in must be
    # among what is read, or a resolver that finds nothing passes everything.
    check("the modules the tab reaches into were found, the driver among them",
          "beantester/driver.py" in {rel for rel, _path in reached},
          f"({[r for r, _ in reached]})")
    reach, seen = {}, set()
    for rel, path in own + reached:
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        for kind, detail, _line in findings(source, rel):
            seen.add(_tab_key(rel, kind, detail))
        found = tools_tab_reach(source, rel)
        if found:
            reach[rel] = found
    check("nothing on the Tools tab reaches the network beyond what README says",
          not reach, f"(prove each sends nothing and list it, or name its tool in the "
                     f"promise: {reach})")
    stale = sorted(str(k) for k in TOOLS_TAB_QUIET_EXCEPTIONS if k not in seen)
    check("every quiet exception still matches code", not stale, f"({stale})")
    stale = sorted(str(k) for k in TOOLS_TAB_SENDING if k not in seen)
    check("every sending entry still matches code the tab reaches", not stale, f"({stale})")
    check("the tab may load only libraries the package may load at all",
          TOOLS_TAB_QUIET_LIBRARIES <= ALLOWED_LIBRARIES,
          f"({sorted(TOOLS_TAB_QUIET_LIBRARIES - ALLOWED_LIBRARIES)})")


def test_the_promise_names_exactly_the_tools_that_send():
    """The bold names in the promise, the tools of TOOLS_TAB_SENDING and the tools with
    ``sends`` in the tab's registry are one set - so a tool cannot start sending while
    the README goes on naming only the others, nor be named after it stopped."""
    import json
    import re
    from beantester.gui.toolbox import TOOLS
    english = json.load(open(os.path.join(ROOT, "lang", "en.json"), encoding="utf-8"))
    flagged = {tool.id for tool in TOOLS if tool.sends}
    sending = senders(TOOLS_TAB_SENDING)
    check("an entry may name one tool or several",
          senders({1: ("ping", ""), 2: (("nat", "ping"), "")}) == {"ping", "nat"})
    check("the tools whose code sends are the tools marked as sending",
          sending == flagged, f"(code: {sorted(sending)}, registry: {sorted(flagged)})")
    check("a tool sends at all, or this test proves nothing", flagged, "(none marked)")
    named = sorted(re.findall(r"\*\*(.+?)\*\*", TOOLS_TAB_PROMISE))
    # Each of them twice: in the list, and where it says what the tool sends.
    labels = sorted(2 * [english[tool.label] for tool in TOOLS if tool.sends])
    check("the promise names each sending tool by its tab name, and no other",
          named == labels, f"(named {named}, sending {labels})")
    for tool in TOOLS:
        if tool.sends:
            check(f"{tool.id} says above it what it sends",
                  bool(english.get(f"tools.{tool.id}.sends")), "(tools.<id>.sends missing)")


# What an AI assistant can make send (``--mcp``): the same tools, no other way out.
# The MCP modules open no socket of their own - the scanner above covers them like
# every shipped file - so an assistant's ping, port scan or NAT check is the Tools
# tab's code, reached through these tools. Each sends only with the stronger switch
# on (run_tests, ``gate.ACT``), and each says so to the client (``openWorldHint``).
# MCP tool -> the Tools tab tool whose code it runs.
MCP_SENDING = {"ping": "ping", "port_scan": "portscan", "nat_check": "nat",
               "network_devices": "devices", "find_problem": "trouble",
               "lag_under_load": "loadlag", "compare_servers": "compare"}


def test_an_assistant_sends_only_through_the_tools_that_send():
    from beantester.gui.toolbox import TOOLS
    from beantester.mcp import catalogue, gate
    marked = {tool.name for tool in catalogue.TOOLS if tool.open_world}
    check("the MCP tools marked as reaching the network are exactly the sending ones",
          marked == set(MCP_SENDING), f"(marked {sorted(marked)})")
    sending = {tool.id for tool in TOOLS if tool.sends}
    check("they are the Tools tab's sending tools, all of them and no other",
          set(MCP_SENDING.values()) == sending,
          f"(MCP {sorted(MCP_SENDING.values())}, tab {sorted(sending)})")
    for name in MCP_SENDING:
        tool = catalogue.BY_NAME[name]
        check(f"{name} needs run_tests, the stronger switch", tool.level == gate.ACT,
              f"({tool.level})")
        check(f"{name} is not read-only to the client", not tool.read_only)


# Every OTHER sentence that says what leaves the computer. #321 reworded the promise
# above and SECURITY.md for NAT and STUN, and five places went on naming Ping alone -
# the README's privacy section said "Two things go out" while there were three (found
# 2026-11-10, before a release carried it). Each of them must name every tool that
# sends, by the name its reader sees: the tab's name in the language the text is in,
# from the file of the same code in lang/. Simplified Chinese is "zh" there.
README_NAME_LANGUAGE = {"README.md": "en", "README.zh-Hans.md": "zh"}


def _readme_language(name):
    """The lang/ code whose names the README called ``name`` uses."""
    return README_NAME_LANGUAGE.get(name) or name[len("README."):-len(".md")]


def _languages():
    import json
    folder = os.path.join(ROOT, "lang")
    return {name[:-5]: json.load(open(os.path.join(folder, name), encoding="utf-8"))
            for name in sorted(os.listdir(folder)) if name.endswith(".json")}


def _chapter(lines, index):
    """The words of the chapter whose heading is at ``index``, without what is folded away in it."""
    out, folded = [], False
    for line in lines[index + 1:]:
        if line.startswith("#"):
            break
        folded = folded or line.startswith("<details>")
        if not folded:
            out.append(line)
        folded = folded and not line.startswith("</details>")
    return "\n".join(out)


def _readme_parts(lines, tools_name):
    """The README's two places that say what goes out: the chapter about the Tools page
    (``tools_name``, the page as that README names it) and the section just above the
    SmartScreen one. The Tools entry joined on 2026-11-12: seven translations went on
    saying only Ping and NAT and STUN send after Port scan came, and nothing read that
    entry. The feature list's "No telemetry" bullet names no tool: it says only that
    nothing is sent on its own, and these two places say what is sent when asked."""
    parts = []
    tools = next((i for i, line in enumerate(lines)
                  if line == f"### {tools_name}"), None)
    if tools is not None:
        # its own sentences only: the folded part about one tool names that tool anyway
        parts.append(("Tools entry", _chapter(lines, tools)))
    smart = next((i for i, line in enumerate(lines)
                  if line.startswith("## ") and "SmartScreen" in line), None)
    if smart is not None:
        start = max(i for i in range(smart) if lines[i].startswith("## "))
        parts.append(("privacy section", "\n".join(lines[start:smart])))
    return parts


def what_goes_out():
    """``(where, text, language)`` of every sentence that lists what leaves the computer."""
    from beantester import legal
    languages = _languages()
    found = []
    for name in sorted(os.listdir(ROOT)):
        if name.startswith("README") and name.endswith(".md"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
                lines = handle.read().splitlines()
            language = _readme_language(name)
            found += [(f"{name}, {part}", text, language)
                      for part, text in _readme_parts(lines,
                                                      languages[language]["app.tabs.tools"])]
    # SECURITY.md joined on 2026-12-08: its Scope went on naming two tools and a Start
    # button for a month after Port scan came and NAT and STUN's button became Check.
    for name, heading in (("THIRD-PARTY-NOTICES.md", "## Telemetry"),
                          ("SECURITY.md", "## Scope")):
        with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
            text = handle.read()
        at = text.find(heading)
        if at >= 0:
            end = text.find("\n## ", at + 1)
            found.append((f"{name}, {heading[3:]}", text[at:end if end > 0 else None], "en"))
    report = legal.cli_report()
    found.append(("--license", report[report.find("Telemetry:"):], "en"))
    for code, strings in languages.items():
        found.append((f"lang/{code}.json, about.no_telemetry",
                      strings.get("about.no_telemetry", ""), code))
    return found


def unnamed(text, names):
    """The tools of ``names`` (id -> name) that ``text`` does not name. Line breaks and
    no-break spaces count as spaces: the READMEs wrap their sentences, and a French name
    holds a no-break space before its question mark."""
    def folded(said):
        return " ".join(said.split())
    return sorted(tool for tool, name in names.items() if folded(name) not in folded(text))


def test_every_sentence_about_what_goes_out_names_every_tool_that_sends():
    from beantester.gui.toolbox import TOOLS
    languages = _languages()
    sending = [tool for tool in TOOLS if tool.sends]
    found = what_goes_out()
    readmes = [name for name in os.listdir(ROOT)
               if name.startswith("README") and name.endswith(".md")]
    # Two per README, the notices, SECURITY.md, --license and one per window language:
    # fewer means a sentence was not found, and a check over nothing passes everything.
    check("every sentence about what goes out was found",
          len(found) == 2 * len(readmes) + 3 + len(languages) and all(t for _w, t, _l in found),
          f"({[(where, len(text)) for where, text, _l in found]})")
    missing = {}
    for where, text, language in found:
        names = {tool.id: languages[language][tool.label] for tool in sending}
        if unnamed(text, names):
            missing[where] = unnamed(text, names)
    check("each of them names every tool that sends", not missing,
          f"(name the tool there, the way the Tools tab's promise does: {missing})")


def test_a_sentence_that_leaves_a_sending_tool_out_is_caught():
    """The canary for the check above: the sentence #321 left behind."""
    names = {"ping": "Ping", "nat": "NAT and STUN"}
    check("Ping alone is caught",
          unnamed("Its Ping tool pings only the address you type.", names) == ["nat"])
    check("a name wrapped across two lines still counts",
          unnamed("Ping, and the NAT and\n  STUN tool", names) == [])
    readme = ["- **No telemetry** - Ping and NAT and STUN send.",
              "### Tools", "Helpers.",
              "<details>", "<summary><b>NAT and STUN</b> - its own part</summary>", "It asks.", "</details>",
              "Only **Ping** sends anything.",
              "## Privacy", "Ping and NAT and STUN.", "## SmartScreen"]
    parts = dict(_readme_parts(readme, "Tools"))
    check("a README's Tools chapter is read, without the parts folded in it",
          parts.get("Tools entry") == "Helpers.\nOnly **Ping** sends anything.", f"({parts})")
    check("and a Tools entry that names Ping alone is caught",
          unnamed(parts.get("Tools entry", ""), names) == ["nat"])


def names_the_assistant(text, strings):
    """Whether ``text`` names the way out through an AI assistant app: by the Settings
    group the person turns it on in (``prefs.group_assistants``) and by the switch
    that opens it (``prefs.mcp_read``), in the language of ``strings``. The switch by
    name, because the first one alone already lets the assistant read: "turn on its
    switches" read as "both, or nothing goes out" (review of K6, 2026-12-09). Line
    breaks count as spaces, as in ``unnamed``."""
    folded = " ".join(text.split())
    return strings["prefs.group_assistants"] in folded and strings["prefs.mcp_read"] in folded


def test_every_sentence_about_what_goes_out_names_the_assistant_path():
    """An AI assistant app the person adds is a way out too: what this program tells it
    goes to the AI service it uses, and the checks it asks for go where it asks (K6,
    2026-12-08). Every place that lists what leaves the computer says so, or it promises
    less than the program does. The README's Tools entry is left out: it is about that
    tab, and the assistant has its own section."""
    languages = _languages()
    silent = [where for where, text, language in what_goes_out()
              if not where.endswith("Tools entry")
              and not names_the_assistant(text, languages[language])]
    check("each of them names the AI assistant path", not silent,
          f"(say there what goes to an assistant app, and name the Settings group: {silent})")


def test_a_sentence_that_leaves_the_assistant_out_is_caught():
    """The canary for the check above: the promise as it stood before K6."""
    english = _languages()["en"]
    check("the four-thing promise is caught",
          not names_the_assistant("Four things go out: a page, Ping, NAT and STUN and "
                                  "Port scan.", english))
    check("the promise that said only 'its switches' is caught",
          not names_the_assistant("turn on its switches in Settings > AI assistants", english))
    check("the switch and the Settings group wrapped across lines still count",
          names_the_assistant("turn on Allow AI assistants to read\n  and plan in Settings > AI\n"
                              "  assistants", english))
    check("an English promise does not pass for a Polish one",
          not names_the_assistant("Settings > AI assistants", _languages()["pl"]))


def test_the_tools_tab_check_sees_each_way_out():
    """The canary for the check above: each shape a network tool would take."""
    rel = "beantester/nettools/probe.py"
    ways_out = {
        "a socket": "import socket\nsocket.create_connection(('192.0.2.1', 80))\n",
        "a DNS library": "import ctypes\nctypes.WinDLL('dnsapi.dll')\n",
        "a ping through iphlpapi": "import ctypes\nctypes.WinDLL('iphlpapi.dll').IcmpSendEcho2\n",
        "a network client": "import urllib.request\n",
    }
    blind = [name for name, code in ways_out.items() if not tools_tab_reach(code, rel)]
    check("each way out is seen", not blind, f"({blind})")
    quiet = "import ctypes\nctypes.WinDLL('iphlpapi.dll').GetAdaptersAddresses\n"
    check("reading the adapters is not a way out", tools_tab_reach(quiet, rel) == [],
          f"({tools_tab_reach(quiet, rel)})")
    proxy = "import ctypes\nctypes.WinDLL('winhttp.dll').WinHttpGetIEProxyConfigForCurrentUser\n"
    check("reading the proxy settings is not a way out", tools_tab_reach(proxy, rel) == [],
          f"({tools_tab_reach(proxy, rel)})")
    request = "import ctypes\nctypes.WinDLL('winhttp.dll').WinHttpSendRequest\n"
    check("a request through the same library is", tools_tab_reach(request, rel) != [],
          f"({tools_tab_reach(request, rel)})")
    # The sending entries name a PLACE: Ping's echo in its own module is what the
    # promise says, the same echo anywhere else on the tab is a way out.
    echo = "import ctypes\nlib = ctypes.WinDLL('iphlpapi.dll')\nlib.IcmpSendEcho2(h)\n"
    check("Ping's echo in its own module is what the promise names",
          tools_tab_reach(echo, "beantester/icmp.py") == [],
          f"({tools_tab_reach(echo, 'beantester/icmp.py')})")
    check("the same echo in another tool is still a way out",
          tools_tab_reach(echo, "beantester/nettools/adapters.py") != [])
    lookup = "import socket\nsocket.getaddrinfo('example.com', None)\n"
    check("a name lookup outside Ping's module is a way out",
          tools_tab_reach(lookup, "beantester/nettools/sockets.py") != [])


# -- the canary: the guard has to be shown able to fail ---------------------- #
# 🔴 Every ALIAS shape below was measured walking straight through on
# 2026-09-03, which is why they are here one by one rather than as a single
# representative case: the scan read exactly one spelling out of three, and a
# canary that only ever tries the spelling the author had in mind proves nothing
# about the two they did not.
BAD_CODE = (
    ("a plain import of a network client", "import urllib.request\n", "import"),
    ("a from-import of one", "from http.client import HTTPConnection\n", "import"),
    ("a network library through ctypes",
     "import ctypes\nctypes.windll.wininet.InternetOpenW(0, 0, 0, 0, 0)\n", "library"),
    # wininet, not winhttp: winhttp is allowed since 2026-10-14 for two reads, and
    # this canary would have gone quiet with it - its requests are canaries below.
    ("the same one loaded by string",
     "import ctypes\nctypes.WinDLL('wininet')\n", "library"),
    ("the same one after from-importing the loader",
     "from ctypes import windll\nwindll.wininet.InternetOpenW(0)\n", "library"),
    ("shelling out to curl",
     "import subprocess\nsubprocess.run(['curl', 'https://x.example'])\n", "spawn"),
    ("shelling out under an alias",
     "import subprocess as sp\nsp.run(['curl', 'https://x.example'])\n", "spawn"),
    ("shelling out through a from-import",
     "from subprocess import Popen\nPopen(['curl'])\n", "spawn"),
    ("os.popen, the plainest spelling of all",
     "import os\nos.popen('curl https://x.example')\n", "spawn"),
    ("the exec family", "import os\nos.execl('/bin/sh', 'sh')\n", "spawn"),
    ("posix_spawn", "import os\nos.posix_spawn('/bin/sh', [], {})\n", "spawn"),
    ("an endpoint written into the code", "ENDPOINT = 'https://telemetry.example/v1'\n",
     "url"),
    ("a socket call in a module with no permission",
     "import socket\nsocket.create_connection(('x.example', 443))\n", "call"),
    ("the same call under an alias",
     "import socket as s\ns.create_connection(('x.example', 443))\n", "call"),
    ("the same call through a from-import",
     "from socket import create_connection\ncreate_connection(('x.example', 443))\n",
     "call"),
    ("a socket built to send with",
     "import socket\ns = socket.socket()\ns.send(b'secret')\n", "call"),
    ("and the datagram form",
     "import socket\ns = socket.socket()\ns.sendto(b'secret', ('h', 1))\n", "call"),
    ("an unregistered module importing socket at all",
     "import socket as s\n", "watched-import"),
    # 🔴 The four below go through a library the allowlist PERMITS. Every one of
    # them passed the guard as it stood on 2026-09-21 - the library check saw
    # "iphlpapi" and stopped looking.
    ("a ping through the allowed iphlpapi, off the loader chain",
     "import ctypes\nctypes.windll.iphlpapi.IcmpSendEcho2(h, 0, 0, 0, 0, 0, 0, 0, 0, 0)\n",
     "wire"),
    ("the same one off a handle kept in a variable, the way portmap spells its calls",
     "import ctypes\nlib = ctypes.WinDLL('iphlpapi.dll')\nlib.Icmp6SendEcho2(0)\n",
     "wire"),
    ("the same one looked up by string, which no attribute scan can see",
     "import ctypes\nlib = ctypes.WinDLL('iphlpapi.dll')\ngetattr(lib, 'IcmpSendEcho2Ex')(0)\n",
     "wire"),
    ("an ARP request - not ICMP, same library, same silence",
     "import ctypes\nctypes.windll.iphlpapi.SendARP(1, 0, buf, n)\n", "wire"),
    ("a TCP reset, which makes Windows send a RST (measured 2026-10-14)",
     "import ctypes\nctypes.windll.iphlpapi.SetTcpEntry(row)\n", "wire"),
    ("the name split across two literals, which a text search never joins",
     "import ctypes\nlib = ctypes.WinDLL('iphlpapi.dll')\n"
     "getattr(lib, 'Icmp' + 'SendEcho2')(0)\n", "wire"),
    # winhttp is allowed for two reads (2026-10-14); a request through it is not.
    ("an HTTP request through the allowed winhttp",
     "import ctypes\nlib = ctypes.WinDLL('winhttp.dll')\nlib.WinHttpSendRequest(h, 0, 0)\n",
     "wire"),
    ("proxy discovery through winhttp - DHCP and DNS on the wire",
     "import ctypes\nctypes.windll.winhttp.WinHttpDetectAutoProxyConfigUrl(3, p)\n", "wire"),
)


def test_the_static_guard_rejects_code_it_must_reject():
    """Point the scanner at each shape it exists to catch, and require a finding.

    Every case is something this project would genuinely be sorry to ship. A
    guard that has only ever seen clean code has been shown to run, not to look
    (see ``tests/test_public_text_guard.py`` for where that lesson was paid for).
    """
    missed = []
    for label, source, kind in BAD_CODE:
        kinds = {k for k, _detail, _line in findings(source, "beantester/fake.py")}
        if kind not in kinds:
            missed.append("%s -> saw %s, wanted %s" % (label, sorted(kinds) or "nothing",
                                                       kind))
    check("the scanner catches every shape it exists to catch", not missed,
          f"({missed})")


def test_the_canary_does_not_pass_by_accident():
    """Clean code produces no finding, or the case above proves nothing.

    A scanner that flags everything would satisfy the canary and be useless, so
    the negative half is part of the same claim.
    """
    clean = ("import os\n"
             "def f(path):\n"
             '    """Read a file. Not http://example.invalid, just prose."""\n'
             "    with open(path) as handle:\n"
             "        return handle.read()\n")
    found = findings(clean, "beantester/fake.py")
    check("ordinary code raises no finding", not found, f"({found})")
    # The allowed library used the way the package really uses it: a table read
    # off a stored handle, with the sending function named only in PROSE. The
    # function check must see a use, not a word - or `portmap.py` and this very
    # docstring would be the first two false alarms.
    table = ("import ctypes\n"
             "class R:\n"
             '    """Reads the socket table. Never IcmpSendEcho2 - that would ping."""\n'
             "    def __init__(self):\n"
             "        self.lib = ctypes.WinDLL('iphlpapi.dll')\n"
             "    def rows(self, buf, size):\n"
             "        return self.lib.GetExtendedTcpTable(buf, size, False, 2, 5, 0)\n")
    kinds = {k for k, _detail, _line in findings(table, "beantester/fake.py")}
    check("a read through the allowed library is only a library finding",
          kinds == {"library"}, f"({sorted(kinds)})")
