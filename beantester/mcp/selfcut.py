"""The assistant's own app among the running programs, and what a test would catch of it.

An assistant runs on the computer it tests. A test that catches the app it runs
in - or that app's connection to its AI service - cuts the person off from the
assistant mid-sentence, and all the person sees is that it stopped answering.
So before a test, the tools find that app (``find``) and say which of its
connections the test would catch (``caught``): ``preview_target`` shows it, and
starting a test refuses on the same answer.

The app is found by climbing from this process through its parents. An app
starts this server directly or through a shell or a package runner (``SHIMS``),
and the climb goes past those to the first program that is neither one of them
nor one of the processes that start a person's programs (``ROOTS``: the desktop,
a terminal, the session and service managers). Several processes of the same
name in a row are one app - Electron apps and VS Code start their helpers under
their main process - so the topmost of them is the app, and everything it
started belongs to it: Electron apps talk to the network from a sibling of the
process that started us.

Best effort, and said so wherever it is shown: a parent id is only the number
the parent had, an app may hand its network to a process it did not start, and
a name list cannot know every app. It finds the apps people use with assistants
today; for the rest a test still needs a target, which keeps it narrow.
"""
from typing import Dict, FrozenSet, List, NamedTuple, Optional, Tuple

# Programs that start another program for someone else: a shell, a console, a
# package runner, the Python launcher. The climb goes past them. Names as
# ``_bare`` writes them: lower case, without ".exe".
SHIMS = frozenset({
    "cmd", "powershell", "pwsh", "conhost", "py", "uv", "uvx", "npx", "env",
    "sh", "bash", "dash", "zsh", "fish",
})

# Where the climb ends: what starts a person's programs rather than belonging to
# one of them - the desktop, a terminal window, the session and service managers,
# a remote login. Found above the shims, it means no app was found.
ROOTS = frozenset({
    "explorer", "windowsterminal", "openconsole", "svchost", "services", "wininit",
    "winlogon", "userinit", "sihost", "system", "sshd", "systemd", "init", "launchd",
    "login", "gnome-shell", "gnome-session-binary", "plasmashell", "kwin_wayland",
    "kwin_x11", "xfce4-session", "gnome-terminal-server", "konsole", "xterm",
    "tmux: server", "screen",
})

# How far the climb and the walk down go. Deeper than any app's own tree; a
# bound only so a table that loops cannot keep them going.
MAX_DEPTH = 16
MAX_MEMBERS = 2000

# Two start times closer than this describe the same moment (``PortTable``'s rule).
_SAME_START_S = 0.001

Table = Dict[int, Tuple[str, Optional[int], Optional[float]]]


class Family(NamedTuple):
    """The assistant's app, as far as it could be found."""
    app: Optional[Tuple[int, str]]     # its topmost process; None when none was found
    chain: Tuple[Tuple[int, str], ...]  # this process's parents, nearest first
    pids: FrozenSet[int]               # this process, its parents up to the app or the
                                       # first root, and everything under the app


def _started_after(table: Table, parent: int, child: int) -> bool:
    """Did ``parent`` start after ``child``? Then it is a newer process that took
    the number of the real parent, which has ended."""
    born = table.get(child, ("", None, None))[2]
    parent_born = table.get(parent, ("", None, None))[2]
    return born is not None and parent_born is not None and parent_born - born >= _SAME_START_S


def _parents(table: Table, me: int) -> list:
    """``[(pid, name), ...]`` from ``me``'s parent upwards."""
    chain: List[Tuple[int, str]] = []
    seen, pid = {me}, me
    while len(chain) < MAX_DEPTH:
        parent = table.get(pid, ("", None, None))[1]
        if not parent or parent in seen or parent not in table:
            break
        if _started_after(table, parent, pid):
            break
        seen.add(parent)
        chain.append((parent, table[parent][0]))
        pid = parent
    return chain


def _bare(name: str) -> str:
    """A process name as the two lists write it: lower case, without ".exe" - so
    Git's ``bash.exe`` on Windows is the shell ``bash`` is on Linux."""
    low = name.lower()
    return low[:-len(".exe")] if low.endswith(".exe") else low


def _app_index(chain: list) -> Tuple[Optional[int], int]:
    """``(app, end)``: where the app is in ``chain`` - the first process that is
    neither a shim nor a root, then up through the processes of the same name above
    it - or None when there is none; and where the climb ends, past the app or at
    the first root. What lies above ``end`` is not the assistant's."""
    for index, (_pid, name) in enumerate(chain):
        bare = _bare(name)
        if bare in ROOTS:
            return None, index
        if bare in SHIMS:
            continue
        while index + 1 < len(chain) and _bare(chain[index + 1][1]) == bare:
            index += 1
        return index, index + 1
    return None, len(chain)


def _tree(table: Table, top: int) -> set:
    """``top`` and every process under it, as far as ``MAX_MEMBERS``."""
    children: Dict[int, list] = {}
    for pid, (_name, parent, _born) in table.items():
        if parent and parent != pid and not _started_after(table, parent, pid):
            children.setdefault(parent, []).append(pid)
    found, waiting = {top}, [top]
    while waiting and len(found) < MAX_MEMBERS:
        for child in children.get(waiting.pop(), ()):
            if child not in found:
                found.add(child)
                waiting.append(child)
    return found


def find(table: Table, me: int) -> Family:
    """The app ``me`` - this process - runs for, from one process table
    (``portmap.process_table``)."""
    chain = _parents(table, me)
    index, end = _app_index(chain)
    below = {me} | {pid for pid, _ in chain[:end]}
    if index is None:
        return Family(None, tuple(chain), frozenset(below))
    app = chain[index]
    return Family(app, tuple(chain), frozenset(_tree(table, app[0]) | below))


def in_scope(socket, matchers: dict, target_ports: Optional[set]) -> bool:
    """Would a session with these target ports and destination expressions catch
    ``socket`` (a ``nettools.sockets.Socket``)?

    The same two questions ``BeanCore.decide`` asks first: is the local port one of
    the target's (``target_ports``; None = no target, every program), and does the
    far end match the destination expressions. A socket that only listens has no
    far end yet: with a destination set, what it will take is not known, so it is
    not counted as caught.
    """
    if target_ports is not None and socket.local_port not in target_ports:
        return False
    ip, port = matchers.get("dst_ip"), matchers.get("dst_port")
    aimed = bool(ip) or bool(port)
    if not aimed:
        return True
    if not socket.remote_ip:
        return False
    # A packet's address carries no IPv6 zone; the socket table's may ("fe80::1%12").
    return ((not ip or ip.matches(socket.remote_ip.split("%")[0]))
            and (not port or port.matches(socket.remote_port)))
