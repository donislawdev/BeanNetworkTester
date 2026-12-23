"""Random messages to the AI assistants' server (``--mcp``), over its real line protocol.

The other end is a program written by somebody else, driven by a model that makes things up.
Two promises: every request gets exactly one answer, and nothing sent ends the server or
comes back as an internal error. The arguments are drawn from each tool's own schema, so a
new tool is covered the day it is added.

Only the tools that read and plan are called: what tests and probes send belongs to tests of
their own.
"""
import json

from hypothesis import given
from hypothesis import strategies as st

from beantester import jsonfile
from beantester.mcp import catalogue, plan, protocol
from fuzzing import expression, finds, inputs, ip_term, json_values, name_term, port_term
from test_mcp_server import exchange, request

INTERNAL_ERROR = -32603                     # JSON-RPC's own number for it
TOOLS = {tool.name: tool for tool in plan.TOOLS}


def _object(schema):
    needed = set(schema.get("required", ()))
    values = {key: _allowed_by(value) for key, value in schema.get("properties", {}).items()}
    return st.fixed_dictionaries({k: v for k, v in values.items() if k in needed},
                                 optional={k: v for k, v in values.items() if k not in needed})


def _array(schema):
    return st.lists(_allowed_by(schema.get("items", {})), min_size=schema.get("minItems", 0),
                    max_size=min(schema.get("maxItems", 4), 4))


def _string(schema):
    longest = min(schema.get("maxLength", 20), 20)
    return st.one_of(st.text(max_size=longest), *(
        expression(term).map(lambda text: text[:longest]) for term in (port_term, ip_term, name_term)))


BY_TYPE = {
    "object": _object, "array": _array, "string": _string,
    "integer": lambda s: st.integers(s.get("minimum", -10), s.get("maximum", 10 ** 6)),
    "number": lambda s: st.floats(s.get("minimum", -1e6), s.get("maximum", 1e6)),
    "boolean": lambda s: st.booleans(), "null": lambda s: st.none(),
}


def _allowed_by(schema):
    """Values one of our JSON schemas allows."""
    if "enum" in schema:
        return st.sampled_from(schema["enum"])
    kind = schema.get("type")
    if isinstance(kind, list):
        return st.one_of([_allowed_by(dict(schema, type=one)) for one in kind])
    return BY_TYPE[kind](schema) if kind in BY_TYPE else json_values


CALLS = st.lists(st.sampled_from(sorted(TOOLS)).flatmap(
    lambda name: st.tuples(st.just(name), _allowed_by(TOOLS[name].input_schema))), min_size=1, max_size=3)


def every_allowed_call_gets_one_answer(calls):
    answers, _log = exchange([request(number, "tools/call", {"name": name, "arguments": arguments})
                              for number, (name, arguments) in enumerate(calls)])
    assert sorted(a.get("id") for a in answers) == list(range(len(calls))), answers
    for answer in answers:
        code = (answer.get("error") or {}).get("code")
        assert code in (None, protocol.BUSY), f"{calls[answer['id']]}: {answer['error']}"
        assert "Traceback" not in json.dumps(answer), f"{calls[answer['id']]}: {answer}"


@inputs(50)
@given(calls=CALLS)
def test_a_call_its_schema_allows_is_answered_never_an_internal_error(calls):
    every_allowed_call_gets_one_answer(calls)


# No infinity: JSON has no such number, and it is this test's own encoder that refuses it.
IDS = (st.integers() | st.text(max_size=5) | st.none() | st.booleans()
       | st.floats(allow_nan=False, allow_infinity=False))
METHODS = st.sampled_from(["tools/list", "ping", "initialize", "server/discover", "prompts/list",
                           "prompts/get", "notifications/cancelled", "x"]) | st.text(max_size=6)
NEARLY = st.fixed_dictionaries({"name": st.sampled_from([*sorted(TOOLS), "nope", ""]),
                                "arguments": json_values})


def _message(rid, method, params, modern):
    if modern and isinstance(params, dict):
        return request(rid, method, dict(params))
    return {"jsonrpc": "2.0", "id": rid, "method": method, "params": params}


LINES = st.lists(st.one_of(
    st.binary(max_size=40).map(lambda raw: raw.replace(b"\n", b" ") + b"\n"),
    json_values.map(lambda value: json.dumps(value).encode() + b"\n"),
    st.builds(_message, IDS, METHODS, json_values, st.booleans()),
    st.builds(_message, IDS, st.just("tools/call"), NEARLY, st.just(True))), min_size=1, max_size=5)


def the_server_outlives(lines):
    answers, _log = exchange([*lines, request("last", "ping")])
    assert any(a.get("id") == "last" for a in answers), f"nothing after {lines}: {answers}"
    for answer in answers:
        assert (answer.get("error") or {}).get("code") != INTERNAL_ERROR, f"{lines}: {answer}"


@inputs(80)
@given(lines=LINES)
def test_the_server_answers_the_next_request_after_any_lines(lines):
    the_server_outlives(lines)


def test_a_tool_that_raises_is_noticed(monkeypatch):
    def careless(*_args, **_kwargs):
        raise KeyError("planted")
    name = "explain_settings"
    monkeypatch.setitem(catalogue.BY_NAME, name, TOOLS[name]._replace(handler=careless))
    finds(every_allowed_call_gets_one_answer, count=5, calls=st.just([(name, {"settings": {}})]))


def test_a_server_that_dies_on_a_line_is_noticed(monkeypatch):
    monkeypatch.setattr(jsonfile, "parse", lambda data, unique_keys=False: json.loads(data)["method"])
    finds(the_server_outlives, count=60, raises=Exception, lines=LINES)
