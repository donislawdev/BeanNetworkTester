"""The bytes on the pipe of ``--mcp`` (beantester/mcp/wire.py).

What these guard: a message is one line and nothing else ever reaches the
assistant's stream - not a stray print, not a raw write to descriptor 1, not a
program the server starts - and nothing the server starts can read the
assistant's requests. The stream tests run in a child process, because taking
the standard streams is a whole-process act.
"""
import io
import json
import os
import subprocess
import sys
import textwrap

import pytest

from beantester.mcp import wire
from fakes import ROOT, check


def test_a_message_is_one_ascii_line_whatever_it_carries():
    line = wire.encode({"text": "two\nlines\r and żółw", "n": 1})
    check("ends with exactly one line feed", line.endswith(b"\n") and line.count(b"\n") == 1,
          f"({line!r})")
    check("ASCII only", line.isascii(), f"({line!r})")
    check("reads back as the same value", wire.decode(line[:-1])["text"].startswith("two\n"))


def test_encode_refuses_what_json_cannot_say():
    with pytest.raises(ValueError):
        wire.encode({"n": float("nan")})


REFUSED = [
    (b"\xff\xfe{\x00}\x00", "UTF-16 with a byte order mark"),
    (b'{"a": "\xc3"}', "a broken UTF-8 sequence"),
    (b'{"a": 1, "a": 2}', "a key given twice"),
    (b'{"a": NaN}', "NaN"),
    # RecursionError on Windows, parsed without a word on Linux (CI, 2026-12-07):
    # refused either way only because of MAX_DEPTH.
    (b"[" * 100000 + b"]" * 100000, "nesting deep enough to exhaust the parser"),
    (b"not json", "not JSON"),
]


# Named by the reason: the name goes into an environment variable, and Windows
# takes no more than 32767 characters there.
@pytest.mark.parametrize("raw, why", REFUSED, ids=[why for _, why in REFUSED])
def test_decode_refuses_with_value_error_only(raw, why):
    with pytest.raises(ValueError):
        wire.decode(raw)


@pytest.mark.parametrize("opener, closer", [(b"[", b"]"), (b'{"a":', b"}")])
def test_nesting_is_read_to_max_depth_and_refused_one_level_deeper(opener, closer):
    def nested(depth):
        return opener * depth + b"1" + closer * depth
    check("MAX_DEPTH levels are read", wire.decode(nested(wire.MAX_DEPTH)) is not None)
    with pytest.raises(ValueError, match="nested deeper"):
        wire.decode(nested(wire.MAX_DEPTH + 1))
    check("a wide message is not a deep one",
          len(wire.decode(b"[" + b",".join([b"[1]"] * 5000) + b"]")) == 5000)


def test_decode_takes_a_plain_message():
    check("a message decodes", wire.decode(b'{"jsonrpc": "2.0", "id": 1}') == {
        "jsonrpc": "2.0", "id": 1})


def test_lines_are_read_one_by_one_and_an_oversize_one_is_skipped_whole():
    data = b'{"a": 1}\r\n' + b"x" * 50 + b"\n" + b'{"b": 2}\n' + b'{"c": 3}'
    link = wire.Wire(io.BytesIO(data), io.BytesIO(), limit=20)
    check("CRLF is taken off", link.read_line() == b'{"a": 1}')
    with pytest.raises(wire.Oversize):
        link.read_line()
    check("the line after an oversize one is read whole", link.read_line() == b'{"b": 2}')
    check("a last line without a line feed is read", link.read_line() == b'{"c": 3}')
    check("end of input is None", link.read_line() is None)


def test_a_line_of_exactly_the_limit_is_read():
    link = wire.Wire(io.BytesIO(b"y" * 20 + b"\n"), io.BytesIO(), limit=20)
    check("20 bytes with a limit of 20", link.read_line() == b"y" * 20)


class _Broken(io.BytesIO):
    def write(self, data):
        raise BrokenPipeError("the reader went away")


def test_send_says_false_once_the_other_end_is_gone():
    link = wire.Wire(io.BytesIO(), _Broken())
    check("the first send fails softly", link.send({"a": 1}) is False)
    check("the link knows it is closed", link.closed)
    check("and stays closed", link.send({"a": 2}) is False)


# -- the standard streams, in a child process ------------------------------- #

_CHILD = textwrap.dedent("""
    import os, subprocess, sys
    sys.path.insert(0, {root!r})
    from beantester.mcp import wire
    claim = sys.argv[1] == "claim"
    if claim:
        reader, writer = wire.claim_streams()
    print("stray print")
    sys.stdout.flush()
    os.write(1, b"raw write to descriptor 1\\n")
    # A program started with default streams, like any the server may start.
    subprocess.run([sys.executable, "-c",
                    "import sys; print('child out'); sys.stdout.flush(); "
                    "print('child read: ' + repr(sys.stdin.read()), file=sys.stderr)"],
                   check=True)
    if claim:
        request = reader.readline()
        writer.write(wire.encode({{"echo": request.decode().strip()}}))
        writer.flush()
""")


def _run_child(mode):
    code = _CHILD.format(root=ROOT)
    proc = subprocess.run([sys.executable, "-c", code, mode], input=b"the request\n",
                          capture_output=True, timeout=60)
    return proc.returncode, proc.stdout, proc.stderr.decode("utf-8", "replace")


def test_nothing_but_messages_reaches_standard_output_after_claim_streams():
    code, out, err = _run_child("claim")
    check("the child ran", code == 0, f"(exit {code}, stderr {err!r})")
    lines = out.splitlines()
    check("standard output carries exactly one line", len(lines) == 1, f"({out!r})")
    check("and that line is the message", json.loads(lines[0]) == {"echo": "the request"},
          f"({lines!r})")
    for text in ("stray print", "raw write to descriptor 1", "child out"):
        check(f"{text!r} went to standard error", text in err, f"({err!r})")
    check("the started program read nothing of the requests", "child read: ''" in err,
          f"({err!r})")


def test_canary_without_claim_streams_the_same_child_breaks_the_stream():
    """The check above can fail: the same child, without the claim, pollutes stdout."""
    code, out, err = _run_child("leave")
    check("the child ran", code == 0, f"(exit {code}, stderr {err!r})")
    for text in (b"stray print", b"raw write to descriptor 1", b"child out"):
        check(f"{text!r} lands on standard output", text in out, f"({out!r})")
    check("the started program read the request", "the request" in err, f"({err!r})")


@pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "bean_network_tester.py")),
                    reason="needs the source tree")
def test_the_launcher_takes_the_mcp_flag_before_anything_prints():
    """The first byte the real program writes to stdout is a message, not a banner."""
    import tempfile
    data_dir = tempfile.mkdtemp(prefix="bnt-mcp-")
    try:
        env = dict(os.environ, BEAN_DATA_DIR=data_dir, BEAN_NO_ELEVATE="1")
        request = {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {
            "_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                      "io.modelcontextprotocol/clientCapabilities": {}}}}
        proc = subprocess.run(
            [sys.executable, os.path.join(ROOT, "bean_network_tester.py"), "--mcp"],
            input=json.dumps(request).encode() + b"\n", capture_output=True, timeout=60,
            env=env, cwd=data_dir)
    finally:
        import shutil
        shutil.rmtree(data_dir, ignore_errors=True)
    err = proc.stderr.decode("utf-8", "replace")
    check("ends with exit code 0 at the end of input", proc.returncode == 0,
          f"({proc.returncode}, {err!r})")
    lines = proc.stdout.splitlines()
    check("one line on standard output", len(lines) == 1, f"({proc.stdout!r})")
    answer = json.loads(lines[0])
    # No settings file in the data folder: off, and the answer says which switch.
    check("off when the person has not allowed it", answer["error"]["code"] == -31001,
          f"({answer!r})")
    check("the log is on standard error", "bean-mcp" in err, f"({err!r})")
