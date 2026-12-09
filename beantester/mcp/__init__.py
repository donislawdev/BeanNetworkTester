"""AI assistants over MCP, the Model Context Protocol: ``BeanNetworkTester --mcp``.

An assistant (Claude Desktop, Claude Code, VS Code and others) starts this program
with ``--mcp`` as a child process and talks to it over its standard input and
output. Nothing listens on the network: the only party that can send a request is
the process that started this one.

Off by design. Two switches in the window's Settings decide what an assistant may
do, and both are off until a person turns them on (``gate.py``): "read and plan",
without which ``--mcp`` answers nothing but a refusal that names the switch, and
"run tests and send network probes". They are read again for every request, so
turning one off takes effect at the next call, with no restart.

Why a server of our own and not the official SDK (owner's decision, 2026-12-07):
the SDK brings about fifteen packages, two of them native, into the signed
executable - an HTTP stack, a JWT library and a web framework for a program that
speaks only stdio. What stdio MCP needs is small and fully specified, and every
byte of it is ours to test. Interoperability is proven against the official client
in the tests instead of being inherited from it.

* ``wire.py``     - bytes on the pipe: one message per line, and nothing else on
  standard output, whatever else in the process prints.
* ``protocol.py`` - JSON-RPC 2.0 as MCP uses it, and the two eras: per-request
  metadata (2026-07-28) and the ``initialize`` handshake (2025-11-25, 2025-06-18).
* ``server.py``   - which request goes where, the workers, cancelling, the rate limit.
* ``gate.py``     - the two switches, read from the person's window state.
* ``catalogue.py`` - what an assistant may call, and every word the model reads:
  the instructions, the tools, the prompt templates.
* ``tools.py``    - the machinery every tool shares: the record, the argument
  check, the results.
* ``plan.py``     - read and plan: settings, presets, scenarios, profiles, filters.
* ``machine.py``  - read and plan: this computer's setup, sockets, adapters,
  ports and programs.
* ``selfcut.py``  - the assistant's own app among the programs, so a test does
  not cut the assistant off.
* ``act.py``      - run tests: start, watch, change and stop one, and the rules
  checked before each start and change (a target; not the assistant's own app).
* ``sessions.py`` - the tests themselves: each one this program again as a
  command-line session (``clicontrol.py``), with its settings on standard input,
  stopped when the connection ends or the person turns "run tests" off.
"""

FLAG = "--mcp"


def main() -> int:
    """Serve the assistant that started us until it closes our standard input."""
    from .server import serve
    return serve()
