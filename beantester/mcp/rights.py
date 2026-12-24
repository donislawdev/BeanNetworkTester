"""What does not work here without administrator rights (Windows) or root (Linux).

An assistant app usually runs with the person's own rights, and so does this
server, which it starts. Several things of this program need more: a real test
in the background, a ping on a Linux that lets no person send one, a closed UDP
port on Windows, watching a connection's round trip on Windows, the names of
other accounts' programs, and unloading the capture driver. A model that learns
this only from a refusal tries, fails and guesses; told first, it plans around
it - or tells the person what to change.

``LIMITS`` lists them in ONE place. ``get_status`` says which hold here, now, and
what the person can do instead (``limited_here``); the server's instructions tell
the model to look there; each tool a limit names says so in its own description
(``tests/test_mcp_coverage.py`` holds the descriptions to this table); and each
tool, when called, refuses or answers with the same reason.
"""
import sys
from typing import Callable, List, NamedTuple, Tuple

from .. import capabilities, paths, winenv
from ..nettools import tcphealth
from . import sessions
from .tools import english

WINDOWS = sys.platform == "win32"

CLEANUP_NEEDS_ADMIN = (
    "Not cleaned up: unloading the capture driver needs administrator rights, and this "
    "assistant app was not started as administrator. The person can do it in the Bean "
    "Network Tester window (Tools > Diagnostics > Clean up the driver), which asks them "
    "first, or run 'BeanNetworkTester --cleanup-driver' as administrator.")


class Limit(NamedTuple):
    feature: str                    # the name the model reads
    tools: Tuple[str, ...]          # the tools it limits
    why: Callable[[], str]          # "" when nothing is lacking here now; else what and how


def _elevated() -> bool:
    return winenv.is_admin() if WINDOWS else paths.running_as_root()


def _background_tests() -> str:
    where = sessions.rights(False, probe_sudo=False)
    return "" if where.how == sessions.DIRECT else where.why


def _ping() -> str:
    lacking = capabilities.why_not("ping")
    return english(lacking) if lacking else ""


def _udp_closed() -> str:
    if not WINDOWS or _elevated():
        return ""
    return ("A port scan cannot see a closed UDP port: without administrator rights the "
            "Windows firewall keeps that answer from every program, so such a port reads "
            "'no answer'. TCP is not affected.")


def _tcp_health() -> str:
    if not tcphealth.blocker():
        return ""
    return ("tcp_health cannot watch connections: Windows turns on the counting it reads "
            "only for administrators.")


def _owners() -> str:
    if _elevated():
        return ""
    who = "administrator" if WINDOWS else "root"
    return ("Programs of other accounts and of the system show without a name in "
            "list_sockets, list_processes and preview_target, because the system names "
            f"them only to {who}. A check of whether a target catches such a program, or "
            "you, is therefore incomplete.")


def _cleanup() -> str:
    return "" if not WINDOWS or _elevated() else CLEANUP_NEEDS_ADMIN


LIMITS: Tuple[Limit, ...] = (
    Limit("real tests in the background", ("start_session",), _background_tests),
    Limit("ping", ("ping", "find_problem", "compare_servers", "lag_under_load"), _ping),
    Limit("closed UDP ports", ("port_scan",), _udp_closed),
    Limit("TCP health", ("tcp_health",), _tcp_health),
    Limit("names of other accounts' programs",
          ("list_sockets", "list_processes", "preview_target"), _owners),
    Limit("driver cleanup", ("clean_up_driver",), _cleanup),
)

# What the person can do about every limit at once: said once, not in every row.
WAYS_AROUND = (
    "Ways around: tests run in the Bean Network Tester window while it is open, with its "
    "rights (start_session with place: window); a simulated test needs no rights; or the "
    "person starts the assistant app as administrator (Windows) or root (Linux).")


def limited_here() -> List[dict]:
    """The limits that hold for this process now, each with its reason."""
    out = []
    for limit in LIMITS:
        why = limit.why()
        if why:
            out.append({"feature": limit.feature, "tools": list(limit.tools), "why": why})
    return out


def summary() -> dict:
    """``get_status``'s ``rights``: whether this process is elevated, and what it lacks."""
    limited = limited_here()
    out: dict = {"elevated": _elevated(),
                 "as": "administrator" if WINDOWS else "root"}
    out["limited_here"] = limited
    if limited:
        out["ways_around"] = WAYS_AROUND
    return out
