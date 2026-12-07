"""``--mcp``'s protocol and server (beantester/mcp/protocol.py, server.py, tools.py).

Driven in memory: a ``Wire`` over byte buffers, the switches handed in instead
of read from a file (``tests/test_mcp_gate.py`` covers the file). The end of
input ends the run, and the server waits up to ``DRAIN_SECONDS`` for running
calls first, so every answer is in the buffer when ``exchange`` returns.
"""
import hashlib
import io
import json
import threading
import time

import pytest

from beantester.mcp import gate, protocol, server, tools, wire
from fakes import check

MODERN = {protocol.META_VERSION: "2026-07-28", protocol.META_CAPABILITIES: {},
          protocol.META_CLIENT: {"name": "test-client", "version": "1"}}
READ_ONLY = gate.Levels(True, False, "", "en")
EVERYTHING = gate.Levels(True, True, "", "en")
OFF = gate.Levels(False, False, "", "en")


def request(rid, method, params=None, modern=True):
    params = dict(params or {})
    if modern:
        params["_meta"] = dict(MODERN)
    return {"jsonrpc": "2.0", "id": rid, "method": method, "params": params}


def exchange(messages, levels=READ_ONLY, clock=None, hooks=()):
    """Feed ``messages`` (dicts, or raw bytes for a line) and return ``(answers, log)``."""
    data = b"".join(m if isinstance(m, bytes) else wire.encode(m) for m in messages)
    out, log = io.BytesIO(), []
    kwargs = {"clock": clock} if clock else {}
    srv = server.Server(wire.Wire(io.BytesIO(data), out), read_levels=lambda: levels,
                        log=log.append, **kwargs)
    srv.on_close.extend(hooks)
    check("the run ends with exit code 0", srv.run() == 0)
    return [json.loads(line) for line in out.getvalue().splitlines()], log


def by_id(answers):
    return {a.get("id"): a for a in answers}


# -- the two eras ------------------------------------------------------------ #

def test_modern_discover_says_what_the_specification_requires():
    answer = by_id(exchange([request(1, "server/discover")])[0])[1]["result"]
    check("supported versions", answer["supportedVersions"] == list(protocol.SUPPORTED))
    check("resultType", answer["resultType"] == "complete")
    check("cache fields", answer["ttlMs"] == protocol.CACHE_MS
          and answer["cacheScope"] == "private")
    check("tools capability, never changing", answer["capabilities"] == {
        "tools": {"listChanged": False}})
    check("instructions", answer["instructions"] == tools.INSTRUCTIONS)
    info = answer["_meta"][protocol.META_SERVER]
    check("server info", info["name"] == "BeanNetworkTester" and info["version"], f"({info})")


@pytest.mark.parametrize("asked, agreed", [
    ("2025-06-18", "2025-06-18"),
    ("2025-11-25", "2025-11-25"),
    ("2099-01-01", "2025-11-25"),
    ("2026-07-28", "2025-11-25"),
])
def test_initialize_agrees_on_a_legacy_version(asked, agreed):
    answers, _ = exchange([
        request(1, "initialize", {"protocolVersion": asked, "capabilities": {},
                                  "clientInfo": {"name": "old", "version": "0"}}, modern=False),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        request(2, "tools/list", modern=False),
    ])
    found = by_id(answers)
    result = found[1]["result"]
    check("the agreed version", result["protocolVersion"] == agreed, f"({result})")
    check("server info and instructions", result["serverInfo"]["name"] == "BeanNetworkTester"
          and result["instructions"] == tools.INSTRUCTIONS)
    check("a legacy result has no resultType", "resultType" not in result)
    listed = found[2]["result"]
    check("after initialize, requests need no metadata", "tools" in listed, f"({found[2]})")
    check("legacy tools/list carries no modern fields",
          not {"resultType", "ttlMs", "cacheScope"} & set(listed))
    check("a notification gets no answer", len(answers) == 2, f"({answers})")


def test_both_eras_at_once_each_answered_by_its_own_rules():
    answers, _ = exchange([
        request(1, "initialize", {"protocolVersion": "2025-06-18"}, modern=False),
        request(2, "tools/list"),
        request(3, "tools/list", modern=False),
    ])
    found = by_id(answers)
    check("modern request after initialize: modern answer",
          found[2]["result"].get("resultType") == "complete")
    check("legacy request: legacy answer", "resultType" not in found[3]["result"])


def test_a_request_without_metadata_or_initialize_is_invalid_params():
    found = by_id(exchange([request(1, "tools/list", modern=False)])[0])
    check("-32602", found[1]["error"]["code"] == protocol.INVALID_PARAMS, f"({found})")
    check("it names what is missing", protocol.META_VERSION in found[1]["error"]["message"])


def test_capabilities_are_required_on_every_modern_request():
    message = request(1, "tools/list")
    del message["params"]["_meta"][protocol.META_CAPABILITIES]
    found = by_id(exchange([message])[0])
    check("-32602 without clientCapabilities",
          found[1]["error"]["code"] == protocol.INVALID_PARAMS, f"({found})")


def test_an_unsupported_version_lists_the_supported_ones():
    message = request(1, "tools/list")
    message["params"]["_meta"][protocol.META_VERSION] = "1900-01-01"
    error = by_id(exchange([message])[0])[1]["error"]
    check("-32022", error["code"] == protocol.UNSUPPORTED_VERSION, f"({error})")
    check("supported and requested", error["data"] == {
        "supported": list(protocol.SUPPORTED), "requested": "1900-01-01"}, f"({error})")


# -- the switches ------------------------------------------------------------ #

@pytest.mark.parametrize("message", [
    request(1, "server/discover"),
    request(1, "tools/list"),
    request(1, "tools/call", {"name": "get_status", "arguments": {}}),
    request(1, "initialize", {"protocolVersion": "2025-11-25"}, modern=False),
], ids=["discover", "list", "call", "initialize"])
def test_with_read_and_plan_off_every_request_is_refused_naming_the_switch(message):
    error = by_id(exchange([message], levels=OFF)[0])[1]["error"]
    check("TURNED_OFF", error["code"] == protocol.TURNED_OFF, f"({error})")
    check("the data names the switch", error["data"]["switch"] == gate.READ, f"({error})")
    check("the message names the label the person sees",
          "Allow AI assistants to read and plan" in error["message"], f"({error})")


def test_canary_the_same_requests_are_answered_with_the_switch_on():
    found = by_id(exchange([request(1, "tools/list")], levels=READ_ONLY)[0])
    check("answered", "result" in found[1], f"({found})")


def test_ping_is_answered_even_when_off_and_before_initialize():
    found = by_id(exchange([request(1, "ping", modern=False)], levels=OFF)[0])
    check("an empty result", found[1].get("result") == {}, f"({found})")


def test_a_problem_reading_the_switches_reaches_the_answer():
    levels = gate.Levels(False, False, "the settings file could not be read: bad", "")
    error = by_id(exchange([request(1, "tools/list")], levels=levels)[0])[1]["error"]
    check("the problem is in data", "could not be read" in error["data"]["problem"],
          f"({error})")


@pytest.fixture
def act_tool(monkeypatch):
    """A Level 2 tool, so the second switch can be tested before K3 brings real ones."""
    ran = []

    def handler(arguments, call):
        ran.append(arguments)
        return tools.ok({"done": True})
    tool = tools.Tool(name="test_act", title="t", description="d",
                      input_schema={"type": "object", "properties": {},
                                    "additionalProperties": False},
                      output_schema=None, level=gate.ACT, handler=handler,
                      read_only=False, destructive=True, idempotent=False)
    monkeypatch.setitem(tools.BY_NAME, tool.name, tool)
    return ran


def test_a_level_two_tool_with_its_switch_off_is_an_error_result(act_tool):
    found = by_id(exchange([request(1, "tools/call", {"name": "test_act"})],
                           levels=READ_ONLY)[0])
    result = found[1]["result"]
    check("an error result, not a protocol error", result.get("isError") is True, f"({found})")
    check("it names the second switch", "Also allow them to run tests" in
          result["content"][0]["text"], f"({result})")
    check("the tool did not run", act_tool == [])


def test_canary_the_level_two_tool_runs_with_both_switches_on(act_tool):
    found = by_id(exchange([request(1, "tools/call", {"name": "test_act"})],
                           levels=EVERYTHING)[0])
    check("it ran", act_tool == [{}] and found[1]["result"]["structuredContent"] == {
        "done": True}, f"({found})")


# -- tool calls -------------------------------------------------------------- #

def test_get_status_reports_the_switches_with_their_labels():
    found = by_id(exchange([request(1, "tools/call", {"name": "get_status"})],
                           levels=READ_ONLY)[0])
    result = found[1]["result"]
    data = result["structuredContent"]
    check("structured and text agree", json.loads(result["content"][0]["text"]) == data)
    check("read on, act off", data["switches"]["read_and_plan"]["on"] is True
          and data["switches"]["run_tests"]["on"] is False, f"({data})")
    check("the label as the person sees it",
          data["switches"]["run_tests"]["label"] == "Also allow them to run tests and "
          "network checks", f"({data})")
    check("a modern result", result["resultType"] == "complete")
    check("the output fits its own schema",
          tools.check(tools.BY_NAME["get_status"].output_schema, data, "result") is None)


def test_arguments_outside_the_schema_are_an_error_result_the_model_can_fix():
    found = by_id(exchange([request(1, "tools/call", {"name": "get_status",
                                                      "arguments": {"verbose": True}})])[0])
    result = found[1]["result"]
    check("isError", result.get("isError") is True, f"({found})")
    check("names the field", "verbose" in result["content"][0]["text"], f"({result})")


@pytest.mark.parametrize("params, code", [
    ({"name": "no_such_tool"}, protocol.INVALID_PARAMS),
    ({"name": 5}, protocol.INVALID_PARAMS),
    ({}, protocol.INVALID_PARAMS),
])
def test_an_unknown_tool_is_a_protocol_error(params, code):
    error = by_id(exchange([request(1, "tools/call", params)])[0])[1]["error"]
    check("the code", error["code"] == code, f"({error})")


def test_an_unknown_method_is_method_not_found():
    error = by_id(exchange([request(1, "resources/list")])[0])[1]["error"]
    check("-32601", error["code"] == protocol.METHOD_NOT_FOUND, f"({error})")


def test_a_cursor_on_tools_list_is_refused():
    error = by_id(exchange([request(1, "tools/list", {"cursor": "x"})])[0])[1]["error"]
    check("-32602", error["code"] == protocol.INVALID_PARAMS, f"({error})")


# -- message shapes ---------------------------------------------------------- #

@pytest.mark.parametrize("line, code, has_id", [
    (b"not json\n", protocol.PARSE_ERROR, False),
    (b"[1, 2]\n", protocol.INVALID_REQUEST, False),
    (b"42\n", protocol.INVALID_REQUEST, False),
    (b'{"jsonrpc": "2.0", "id": null, "method": "tools/list"}\n', protocol.INVALID_REQUEST, False),
    (b'{"jsonrpc": "2.0", "id": true, "method": "tools/list"}\n', protocol.INVALID_REQUEST, False),
    (b'{"jsonrpc": "2.0", "id": 1.5, "method": "tools/list"}\n', protocol.INVALID_REQUEST, False),
    (b'{"jsonrpc": "1.0", "id": 3, "method": "tools/list"}\n', protocol.INVALID_REQUEST, True),
    (b'{"jsonrpc": "2.0", "id": 3}\n', protocol.INVALID_REQUEST, True),
    (b'{"jsonrpc": "2.0", "id": 3, "method": 7}\n', protocol.INVALID_REQUEST, True),
    (b'{"jsonrpc": "2.0", "id": 3, "method": "ping", "params": [1]}\n',
     protocol.INVALID_PARAMS, True),
])
def test_a_bad_message_is_answered_with_the_right_code(line, code, has_id):
    answers, _ = exchange([line])
    check("one answer", len(answers) == 1, f"({answers})")
    check("the code", answers[0]["error"]["code"] == code, f"({answers})")
    check("an id only when one could be read", ("id" in answers[0]) == has_id, f"({answers})")


@pytest.mark.parametrize("agreed, null_id", [("2025-06-18", True), ("2025-11-25", False)])
def test_an_unreadable_id_is_null_only_where_the_schema_requires_an_id(agreed, null_id):
    """2025-06-18 requires ``id`` on an error, so JSON-RPC's ``null``; later versions omit it."""
    answers, _ = exchange([
        request(1, "initialize", {"protocolVersion": agreed}, modern=False),
        b"not json\n",
    ])
    refusal = answers[-1]
    check("the parse error", refusal["error"]["code"] == protocol.PARSE_ERROR, f"({answers})")
    check(f"{agreed}: id null={null_id}", ("id" in refusal) == null_id
          and refusal.get("id") is None, f"({refusal})")


def test_a_string_id_is_echoed_and_an_answer_from_the_client_is_ignored():
    answers, log = exchange([
        {"jsonrpc": "2.0", "id": 9, "result": {}},
        request("abc", "tools/list"),
    ])
    check("only the request is answered", [a["id"] for a in answers] == ["abc"], f"({answers})")
    check("the stray answer is logged", any("never sent" in line for line in log), f"({log})")


def test_an_oversize_line_is_refused_and_the_next_one_still_read(monkeypatch):
    monkeypatch.setattr(wire, "MAX_LINE", 400)       # the request after it is ~250 bytes
    data = b"{" + b" " * 500 + b"}\n" + wire.encode(request(2, "tools/list"))
    out, log = io.BytesIO(), []
    srv = server.Server(wire.Wire(io.BytesIO(data), out, limit=400),
                        read_levels=lambda: READ_ONLY, log=log.append)
    srv.run()
    answers = [json.loads(line) for line in out.getvalue().splitlines()]
    check("refused, then answered", [a.get("id") for a in answers] == [None, 2], f"({answers})")


# -- workers, cancelling, limits --------------------------------------------- #

@pytest.fixture
def slow_tool(monkeypatch):
    """A read-only tool that waits until the test (or a cancel) lets it go."""
    release = threading.Event()
    started = []

    def handler(arguments, call):
        started.append(call)
        while not (release.is_set() or call.cancelled.is_set()):
            release.wait(0.01)
        return tools.ok({"cancelled": call.cancelled.is_set()})
    tool = tools.Tool(name="test_slow", title="t", description="d",
                      input_schema={"type": "object"}, output_schema=None,
                      level=gate.READ, handler=handler)
    monkeypatch.setitem(tools.BY_NAME, tool.name, tool)
    return release, started


def test_a_cancelled_call_gets_no_answer(slow_tool):
    answers, log = exchange([
        request(7, "tools/call", {"name": "test_slow"}),
        {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 7}},
        request(8, "tools/list"),
    ])
    check("the cancelled request is never answered", 7 not in by_id(answers), f"({answers})")
    check("the next request is", 8 in by_id(answers), f"({answers})")
    check("the log says so", any("cancelled" in line for line in log), f"({log})")


def test_canary_an_uncancelled_slow_call_is_answered(slow_tool):
    release, _ = slow_tool
    threading.Timer(0.1, release.set).start()
    answers, _ = exchange([request(7, "tools/call", {"name": "test_slow"})])
    check("answered within the drain", 7 in by_id(answers), f"({answers})")


@pytest.fixture
def short_drain(monkeypatch):
    """The slow calls below are held until the run is over, so the drain only waits."""
    monkeypatch.setattr(server, "DRAIN_SECONDS", 0.05)


def test_an_id_still_in_use_is_refused(slow_tool, short_drain):
    release, _ = slow_tool
    try:
        answers, _ = exchange([
            request(5, "tools/call", {"name": "test_slow"}),
            request(5, "tools/list"),
        ])
    finally:
        release.set()
    refused = [a for a in answers if "error" in a]
    check("the second use of id 5 is refused",
          len(refused) == 1 and refused[0]["error"]["code"] == protocol.INVALID_REQUEST,
          f"({answers})")


def test_at_most_max_calls_run_at_once(slow_tool, short_drain):
    release, _ = slow_tool
    calls = [request(i, "tools/call", {"name": "test_slow"})
             for i in range(server.MAX_CALLS + 1)]
    try:
        answers, _ = exchange(calls)
    finally:
        release.set()
    busy = [a for a in answers if a.get("error", {}).get("code") == protocol.BUSY]
    check("one call over the limit is BUSY", len(busy) == 1, f"({answers})")


class SlowOut(io.BytesIO):
    """Standard output of a client that reads slowly: every write takes a while."""

    def write(self, data):
        time.sleep(0.2)
        return super().write(data)


def test_the_drain_waits_until_the_answer_is_written():
    """The id is released after the WRITE: released after the result, the process
    could end between the two and the answer of the last call was lost."""
    data = wire.encode(request(1, "tools/call", {"name": "get_status"}))
    out = SlowOut()
    srv = server.Server(wire.Wire(io.BytesIO(data), out),
                        read_levels=lambda: READ_ONLY, log=lambda line: None)
    srv.run()
    answers = [json.loads(line) for line in out.getvalue().splitlines()]
    check("the answer is out when run() returns", [a.get("id") for a in answers] == [1],
          f"({answers})")


def test_the_audit_log_never_waits_for_a_client_that_stopped_reading():
    stuck, written = threading.Event(), []

    def write(text):
        stuck.wait()                    # the pipe is full: every write waits
        written.append(text)
    log = server.AuditLog(write, size=3)
    logged = threading.Event()

    def ten_lines():
        for number in range(10):
            log(f"line {number}")
        logged.set()
    threading.Thread(target=ten_lines, daemon=True).start()
    check("ten lines logged while the stream is stuck", logged.wait(5.0))
    check("flush gives up instead of waiting for ever", log.flush(0.05) is False)
    stuck.set()
    check("everything queued is written once the stream moves", log.flush(5.0))
    kept = [text for text in written if "line " in text]
    dropped = [text for text in written if "were dropped" in text]
    count = int(dropped[0].split(": ", 1)[1].split()[0]) if dropped else 0
    numbers = [int(text.rsplit(" ", 1)[1]) for text in kept]
    check("the lines kept are in order, the first among them", numbers == sorted(numbers)
          and numbers[:1] == [0], f"({written})")
    check("every line is written or counted as dropped", len(kept) + count == 10,
          f"({written})")


class FrozenClock:
    def __call__(self):
        return 100.0


def test_a_burst_over_the_budget_is_refused_busy():
    count = int(server.BURST) + 3
    answers, log = exchange([request(i, "tools/list") for i in range(count)],
                            clock=FrozenClock())
    busy = [a for a in answers if a.get("error", {}).get("code") == protocol.BUSY]
    check("the budget's burst is answered, the rest refused", len(busy) == 3,
          f"({len(busy)} busy of {count})")
    check("said once in the log", sum("too many requests" in line for line in log) == 1,
          f"({log})")


def test_close_hooks_run_once_each_even_when_one_fails():
    ran = []

    def boom():
        raise RuntimeError("hook failed")
    exchange([], hooks=[lambda: ran.append("first"), boom, lambda: ran.append("last")])
    check("every hook ran, newest first", ran == ["last", "first"], f"({ran})")


def test_a_tool_that_raises_is_an_internal_error_without_the_details(monkeypatch):
    def handler(arguments, call):
        raise RuntimeError("secret detail C:\\path")
    tool = tools.Tool(name="test_raises", title="t", description="d",
                      input_schema={"type": "object"}, output_schema=None,
                      level=gate.READ, handler=handler)
    monkeypatch.setitem(tools.BY_NAME, tool.name, tool)
    monkeypatch.setattr(server.crashlog, "note", lambda *a, **k: None)
    answers, log = exchange([request(1, "tools/call", {"name": "test_raises"})])
    error = by_id(answers)[1]["error"]
    check("-32603", error["code"] == protocol.INTERNAL_ERROR, f"({error})")
    check("the model is not handed the details", "secret" not in error["message"])
    check("the log has them", any("secret detail" in line for line in log), f"({log})")


# -- what the model reads ---------------------------------------------------- #

# A digest of everything a model reads from this server: the instructions and the
# whole tool list. Tool text is an instruction to a model (tool poisoning, "rug
# pull"), so it changes only on purpose: update this digest in the same change and
# say in the review what the model now reads differently.
CATALOGUE_SHA256 = "5ffe84868c845f683e33722e9ac9fc0fa01426194b603f498052ad67fcca4e58"


def _catalogue():
    text = json.dumps({"instructions": tools.INSTRUCTIONS, "tools": tools.listing()},
                      sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def test_the_catalogue_changes_only_on_purpose():
    check("tools and instructions are the reviewed ones", _catalogue() == CATALOGUE_SHA256,
          f"(now {_catalogue()}: if the change is intended, put this digest in "
          "CATALOGUE_SHA256)")


def _schemas(schema):
    yield schema
    for sub in schema.get("properties", {}).values():
        yield from _schemas(sub)
    if isinstance(schema.get("items"), dict):
        yield from _schemas(schema["items"])


def test_every_schema_uses_only_keywords_the_checker_implements():
    for tool in tools.TOOLS:
        for schema in (tool.input_schema, tool.output_schema or {}):
            for part in _schemas(schema):
                unknown = set(part) - tools.SCHEMA_KEYWORDS
                check(f"{tool.name}: keywords the checker knows", not unknown, f"({unknown})")


def test_every_input_schema_is_closed_and_bounded():
    for tool in tools.TOOLS:
        check(f"{tool.name}: input is an object", tool.input_schema.get("type") == "object")
        for part in _schemas(tool.input_schema):
            if part.get("type") == "object":
                check(f"{tool.name}: no fields beyond the listed ones",
                      part.get("additionalProperties") is False, f"({part})")
            if part.get("type") == "string" and "enum" not in part:
                check(f"{tool.name}: text has a length limit", "maxLength" in part, f"({part})")
            if part.get("type") == "array":
                check(f"{tool.name}: a list has a size limit", "maxItems" in part, f"({part})")


def test_every_tool_names_a_switch_and_has_a_title():
    for tool in tools.TOOLS:
        check(f"{tool.name}: level", tool.level in (gate.READ, gate.ACT))
        check(f"{tool.name}: title and description", tool.title and tool.description)


_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["target"],
           "properties": {
               "target": {"type": "string", "minLength": 1, "maxLength": 10},
               "seconds": {"type": "integer", "minimum": 1, "maximum": 60},
               "mode": {"type": "string", "enum": ["a", "b"]},
               "ports": {"type": "array", "maxItems": 2,
                         "items": {"type": "integer", "minimum": 1, "maximum": 65535}},
           }}


@pytest.mark.parametrize("value, problem", [
    ({"target": "app"}, None),
    ({"target": "app", "seconds": 5.0, "ports": [80], "mode": "a"}, None),
    ([], "arguments must be an object"),
    ({}, "arguments.target is missing"),
    ({"target": ""}, "arguments.target is too short"),
    ({"target": "x" * 11}, "arguments.target is longer than 10 characters"),
    ({"target": "app", "extra": 1}, "arguments has no field 'extra'"),
    ({"target": "app", "seconds": True}, "arguments.seconds must be a whole number"),
    ({"target": "app", "seconds": 1.5}, "arguments.seconds must be a whole number"),
    ({"target": "app", "seconds": 0}, "arguments.seconds must be at least 1"),
    ({"target": "app", "seconds": 61}, "arguments.seconds must be at most 60"),
    ({"target": "app", "mode": "c"}, "arguments.mode must be one of: a, b"),
    ({"target": "app", "ports": [1, 2, 3]}, "arguments.ports takes at most 2 items"),
    ({"target": "app", "ports": [70000]}, "arguments.ports[0] must be at most 65535"),
])
def test_the_schema_checker(value, problem):
    check(f"check({value!r})", tools.check(_SCHEMA, value) == problem,
          f"(got {tools.check(_SCHEMA, value)!r})")


@pytest.mark.parametrize("raw, cleaned", [
    ("plain name.exe", "plain name.exe"),
    ("tab\tand\nline", "tab\tand\nline"),
    ("esc\x1b[31m red", "esc[31m red"),
    ("bidi\u202eexe.txt", "bidiexe.txt"),
    ("zero\u200bwidth", "zerowidth"),
    ("carriage\rreturn", "carriagereturn"),
    ("x" * 30, "x" * 17 + "..."),
])
def test_clean_text_drops_what_could_hide_or_steer(raw, cleaned):
    check(f"clean_text({raw!r})", tools.clean_text(raw, 20) == cleaned,
          f"(got {tools.clean_text(raw, 20)!r})")
