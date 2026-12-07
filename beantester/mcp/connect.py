"""What a person adds to an assistant app so it can start this program.

An assistant app starts its MCP servers itself, from a command in its own
settings, in whatever folder it likes - so the command has to be absolute: the
full path of this executable, or of the interpreter and the launcher script when
running from sources (``python -m beantester`` would depend on the folder it is
started in). That is why the shareable commands in ``appinfo`` do not fit here:
they leave this machine's paths out on purpose, and this one cannot.

Kept free of tkinter: the Settings card shows what these functions build.
"""
import json
import os
import shlex
import sys
from typing import List, NamedTuple, Optional, Sequence

from .. import appinfo, paths
from . import FLAG

# The server's name in every app's settings; the same name everywhere, so the
# person can find it in any of them.
NAME = "bean-network-tester"

CLAUDE_DESKTOP = "claude_desktop"
CLAUDE_CODE = "claude_code"
VS_CODE = "vs_code"
OTHER = "other"


class Client(NamedTuple):
    id: str
    name: str      # a product name, the same in every language; "" = ``OTHER``'s i18n label
    where: str     # i18n key: where the snippet goes and what to do after


CLIENTS = (
    Client(CLAUDE_DESKTOP, "Claude Desktop", "prefs.mcp_where_claude_desktop"),
    Client(CLAUDE_CODE, "Claude Code", "prefs.mcp_where_claude_code"),
    Client(VS_CODE, "VS Code", "prefs.mcp_where_vs_code"),
    Client(OTHER, "", "prefs.mcp_where_other"),
)
BY_ID = {client.id: client for client in CLIENTS}


def server_argv(frozen: Optional[bool] = None, executable: Optional[str] = None,
                root: Optional[str] = None) -> List[str]:
    """The absolute command that starts this program as an MCP server."""
    frozen = paths.is_frozen() if frozen is None else frozen
    executable = os.path.abspath(sys.executable if executable is None else executable)
    if frozen:
        return [executable, FLAG]
    root = paths.PROJECT_ROOT if root is None else root
    return [executable, os.path.abspath(os.path.join(root, appinfo.LAUNCHER)), FLAG]


# Characters a Windows terminal reads as something other than part of a path.
_WINDOWS_PLAIN = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
                           "0123456789:\\/._-")


def _windows_word(word: str) -> str:
    """One word for PowerShell (Windows' default terminal) and cmd alike.

    Double quotes work in both. Inside them PowerShell still expands ``$`` and
    the backtick, so a word carrying either goes in single quotes, which
    PowerShell takes literally (cmd does not, and PowerShell is the default).
    """
    if word and all(ch in _WINDOWS_PLAIN for ch in word):
        return word
    if "$" in word or "`" in word:
        return "'" + word.replace("'", "''") + "'"
    return '"' + word + '"'


def command_line(argv: Sequence[str], platform: str = sys.platform) -> str:
    """``argv`` as one line a terminal on ``platform`` runs as it is."""
    if platform == "win32":
        return " ".join(_windows_word(word) for word in argv)
    return shlex.join(argv)


def snippet(client_id: str, argv: Sequence[str], platform: str = sys.platform) -> str:
    """What to paste into ``client_id``'s settings to start ``argv``."""
    command, args = argv[0], list(argv[1:])
    if client_id == CLAUDE_DESKTOP:
        entry = {"command": command, "args": args}
        return json.dumps({"mcpServers": {NAME: entry}}, indent=2)
    if client_id == VS_CODE:
        entry = {"type": "stdio", "command": command, "args": args}
        return json.dumps({"mcpServers": {NAME: entry}}, indent=2)
    if client_id == CLAUDE_CODE:
        return command_line(["claude", "mcp", "add", "--transport", "stdio", "--scope", "user",
                             NAME, "--"], platform) + " " + command_line(argv, platform)
    if client_id == OTHER:
        # The two fields nearly every app's form asks for, by the names they use.
        return f"command: {command}\nargs: {command_line(args, platform)}"
    raise ValueError(f"unknown assistant app {client_id!r}")
