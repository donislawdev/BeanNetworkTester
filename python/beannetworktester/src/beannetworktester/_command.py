# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""``beannetworktester`` on the command line: the program this package installs.

With no arguments it opens the program's window. ``beannetworktester --mcp`` serves
an AI assistant app over stdio, and any other arguments are the program's own
(``beannetworktester --help``). The arguments reach the program unchanged, and so do
its input, its output and its exit code: an assistant app talks to the program, not
to this file.
"""

from __future__ import annotations

import os
import subprocess
import sys

from ._program import BadNetworkError, program_command


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    try:
        command = program_command()
    except BadNetworkError as problem:
        print(f"beannetworktester: {problem}", file=sys.stderr)
        return 1
    full = [*command, *args]
    if os.name == "posix":
        # The program takes this process's place: same process id, its signals and
        # its exit status reach whoever started the command directly.
        os.execv(full[0], full)  # noqa: S606 - the program this package installed
    return _run(full)


def _run(full: list[str]) -> int:
    """Windows has no exec: start the program, with this process's input, output and
    console, and wait for it. Ctrl+C reaches the program as well, and it decides how
    to stop, so the wait goes on until it has."""
    child = subprocess.Popen(full)  # noqa: S603 - the program this package installed
    while True:
        try:
            return child.wait()
        except KeyboardInterrupt:
            continue
