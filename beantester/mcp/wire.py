"""Bytes on the pipe: one JSON-RPC message per line, and nothing else on stdout.

The stdio binding of MCP: the server reads messages from standard input and writes
them to standard output, one per line, with no newline inside a message, and MUST
NOT write anything to standard output that is not a message. Standard error is
free for logging.

That last rule is the fragile one in a program of this size. Any module that
prints, and any program it starts, would write into the stream the assistant is
parsing - one stray line and the client drops the connection. So ``claim_streams``
takes the real standard output away from everyone else at the level of file
descriptors: the protocol keeps a private copy, and descriptor 1 (``print``,
``sys.stdout``, and what a child process inherits) points at standard error from
then on. Standard input gets the same treatment, pointed at the null device: a
child process that reads its input would otherwise eat the assistant's requests.
"""
import json
import os
import sys
import threading
from typing import Any, BinaryIO, Optional, Tuple

from .. import jsonfile

# The longest message read. Requests are small - the largest is a scenario carried
# inline, and the scenario format's own cap (``scenario.MAX_STEPS``) keeps that far
# below this - so the limit is only ever met by a hostile or broken client.
MAX_LINE = jsonfile.MAX_BYTES
# The deepest nesting read: a request is a few levels deep, an inline scenario a few
# more. Measured 2026-12-07: whether ``json`` refuses deep nesting by itself depends on
# the platform's stack - 100 000 levels raise RecursionError on Windows and parse
# without a word on Linux (Python 3.15, CI). Parsed, such a value would reach this
# server's own recursive code (the schema checker). The limit makes the answer the
# same everywhere and keeps every reader of a message far from the recursion limit.
MAX_DEPTH = 64
_SKIP_CHUNK = 64 * 1024


class Oversize(Exception):
    """A line longer than ``MAX_LINE``. The rest of it has been read and dropped."""


def decode(line: bytes) -> Any:
    """One line -> one JSON value. ``ValueError`` for anything that is not one.

    UTF-8 strictly, as the binding requires: ``json`` would otherwise guess UTF-16
    from the bytes, and a message two readers could decode differently is not one
    we act on. Repeated keys, ``NaN`` and runaway nesting are refused by
    ``jsonfile.parse``, the program's one parser for JSON it did not write.
    """
    try:
        text = line.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("the message is not UTF-8") from exc
    value = jsonfile.parse(text, unique_keys=True)
    if _deeper_than(value, MAX_DEPTH):
        raise ValueError(f"the message is nested deeper than {MAX_DEPTH} levels")
    return value


def _deeper_than(value: Any, limit: int) -> bool:
    """Whether arrays and objects nest more than ``limit`` levels. Not recursive, on purpose."""
    pending = [(value, 1)]
    while pending:
        item, depth = pending.pop()
        if isinstance(item, dict):
            children: Any = item.values()
        elif isinstance(item, list):
            children = item
        else:
            continue
        if depth > limit:
            return True
        pending.extend((child, depth + 1) for child in children)
    return False


def encode(message: Any) -> bytes:
    """One message -> one line. ASCII only, so no byte of it can be a newline."""
    text = json.dumps(message, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return text.encode("ascii") + b"\n"


class Wire:
    """Reads lines from one binary stream and writes messages to another.

    Writes come from the reader thread and from the workers, so they are
    serialised: two messages interleaved byte by byte would be two broken lines.
    """

    def __init__(self, reader: BinaryIO, writer: BinaryIO, limit: int = MAX_LINE):
        self._reader = reader
        self._writer = writer
        self._limit = limit
        self._lock = threading.Lock()
        self.closed = False          # the other end stopped reading

    def read_line(self) -> Optional[bytes]:
        """The next line without its line break; ``None`` at the end of input."""
        line = self._reader.readline(self._limit + 1)
        if not line:
            return None
        if len(line) > self._limit and not line.endswith(b"\n"):
            self._skip_rest()
            raise Oversize
        return line.rstrip(b"\r\n")

    def _skip_rest(self) -> None:
        while True:
            chunk = self._reader.readline(_SKIP_CHUNK)
            if not chunk or chunk.endswith(b"\n"):
                return

    def send(self, message: Any) -> bool:
        """Write one message. False once the other end has gone away."""
        data = encode(message)
        with self._lock:
            if self.closed:
                return False
            try:
                self._writer.write(data)
                self._writer.flush()
            except (OSError, ValueError):
                self.closed = True
                return False
        return True


def claim_streams() -> Tuple[BinaryIO, BinaryIO]:
    """Take standard input and output for the protocol; ``(reader, writer)``.

    Afterwards descriptor 1 is standard error and descriptor 0 is the null device,
    for this process and every process it starts. On Windows a child inherits the
    process's standard HANDLES rather than descriptors, and ``dup2`` onto 0, 1 or
    2 moves those too: the C runtime does it for a console program, which this one
    is (``BeanNetworkTester.spec``, console=True). MEASURED 2026-12-07 with an
    explicit ``SetStdHandle`` taken out: a started program still wrote to standard
    error and read nothing. ``tests/test_mcp_wire.py`` holds that, with a canary.
    """
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.flush()
    reader = os.fdopen(os.dup(0), "rb")
    writer = os.fdopen(os.dup(1), "wb")
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    os.close(null)
    os.dup2(2, 1)
    return reader, writer
