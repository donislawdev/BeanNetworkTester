"""The machinery every tool shares: the record, the argument check, the results.

What an assistant may call is listed in ``catalogue.py``; the tools themselves
live in ``plan.py`` (settings, presets, scenarios, filters, profiles) and
``machine.py`` (this computer: setup, sockets, adapters, ports, processes).

Arguments are checked twice. ``check`` holds them to the tool's schema - a
subset of JSON Schema, and a test refuses any keyword this checker does not
implement, so a schema can never promise a check that does not happen. The
schema only guides the model, though: the product's own validators decide
again, the same ones the command line uses.

Text that comes from other programs or the network - process names, host
names, banners - goes back only ever as a field of the result, never as part of
a sentence the model could read as an instruction. ``ok`` passes every string
of a result through ``clean_text`` on the way out, so no tool can forget to.
"""
import difflib
import json
import threading
import unicodedata
from typing import Any, Callable, Dict, NamedTuple, Optional

from .. import i18n
from . import gate

# The language of everything a tool says to the model: the command line's
# (convention 3). ``server.serve`` makes it the process's language too, for the
# product messages that read it from there (an expression the parser refuses).
LANGUAGE = "en"

# The keywords ``check`` implements. ``tests/test_mcp_server.py`` refuses a schema
# that uses any other one.
SCHEMA_KEYWORDS = frozenset({
    "type", "properties", "required", "additionalProperties", "enum",
    "minimum", "maximum", "minLength", "maxLength", "items", "minItems", "maxItems",
    "description", "title",
})

NO_ARGUMENTS = {"type": "object", "properties": {}, "additionalProperties": False}

_TYPE_WORDS = {
    "object": "an object", "array": "a list", "string": "text",
    "integer": "a whole number", "number": "a number", "boolean": "true or false",
}

# Kept: tab and line feed. Dropped: other control characters (Cc), invisible
# format characters (Cf - bidirectional overrides and zero-width characters,
# which can make text read differently from what it is), lone surrogates (Cs)
# and private-use characters (Co), which carry no meaning another program can
# vouch for.
_DROPPED = frozenset({"Cc", "Cf", "Cs", "Co"})
_KEPT = frozenset("\t\n")


def clean_text(value: Any, limit: int = 200) -> str:
    """``value`` as text that is safe to hand to a model: no control or invisible
    characters, and at most ``limit`` characters, the cut marked with "..."."""
    text = value if isinstance(value, str) else str(value)
    # Cut first, so a hostile multi-megabyte name is not walked character by character.
    text = text[:limit * 2]
    text = "".join(ch for ch in text if ch in _KEPT or unicodedata.category(ch) not in _DROPPED)
    if len(text) > limit:
        text = text[:max(0, limit - 3)] + "..."
    return text


def no_progress(done: float, total: Optional[float] = None, message: str = "") -> None:
    """The progress reporter of a request that asked for none."""


Progress = Callable[..., None]


class Call(NamedTuple):
    """What a running tool knows about the request it serves."""
    levels: gate.Levels
    cancelled: threading.Event     # set when the client cancels the request
    client: str                    # the client's name as it reports it, cleaned
    # ``progress(done, total=None, message="")``: tells the client how far a long
    # call is, when it asked to be told (``server._Progress``); otherwise does nothing.
    progress: Progress = no_progress
    # The connection's tests (``sessions.Registry``): what the Level 2 tools start,
    # watch and stop. None outside a server (a test that calls a handler alone).
    sessions: Any = None


Handler = Callable[[Dict[str, Any], Call], dict]


class Tool(NamedTuple):
    name: str
    title: str
    description: str
    input_schema: dict
    output_schema: Optional[dict]
    level: str                     # gate.READ or gate.ACT
    handler: Handler
    # Hints for the client (annotations). The specification calls them untrusted,
    # and nothing here relies on them: the switches and the checks are the rules.
    read_only: bool = True
    destructive: bool = False
    idempotent: bool = True
    open_world: bool = False


# The longest text one field of a result may carry. The longest the product
# itself writes is a command line with every setting in it, each expression at the
# length the schemas allow, quoted for this system's shell (measured 2026-12-09:
# 16 777 characters, 27 449 when every expression is full of quotes on Windows;
# ``test_mcp_plan`` builds it). Cut, it is a command that runs something else. A
# process name or a banner is cut far shorter by the tool that reads it.
FIELD_LIMIT = 32000


def cleaned(value: Any) -> Any:
    """``value`` with every string in it - keys too - passed through ``clean_text``."""
    if isinstance(value, str):
        return clean_text(value, FIELD_LIMIT)
    if isinstance(value, dict):
        return {clean_text(key, FIELD_LIMIT): cleaned(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [cleaned(item) for item in value]
    return value


def ok(data: dict) -> dict:
    """A successful call: ``structuredContent`` plus the same JSON as text, which
    is what clients that predate structured results show the model. Every string
    in it has been through ``clean_text``, whichever tool built it."""
    data = cleaned(data)
    return {
        "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
        "structuredContent": data,
    }


def failed(message: str) -> dict:
    """A call that did not do what was asked, said so the model can correct it."""
    return {"content": [{"type": "text", "text": message}], "isError": True}


def _matches_type(value: Any, kind: str) -> bool:
    if kind == "object":
        return isinstance(value, dict)
    if kind == "array":
        return isinstance(value, list)
    if kind == "string":
        return isinstance(value, str)
    if kind == "boolean":
        return isinstance(value, bool)
    if isinstance(value, bool):        # JSON true is not a number, Python's True is
        return False
    if kind == "integer":
        return isinstance(value, int) or (isinstance(value, float) and value.is_integer())
    if kind == "number":
        return isinstance(value, (int, float))
    return False


def check(schema: dict, value: Any, where: str = "arguments") -> Optional[str]:
    """The first way ``value`` breaks ``schema``, as a sentence; ``None`` when it fits.

    ``type`` may be a list of types, any of which fits: a port expression is text,
    and a model sends ``443`` for it as often as ``"443"``.
    """
    kind = schema.get("type")
    kinds = kind if isinstance(kind, list) else [kind] if kind is not None else []
    if kinds and not any(_matches_type(value, one) for one in kinds):
        return f"{where} must be " + " or ".join(_TYPE_WORDS.get(str(one), str(one))
                                                for one in kinds)
    if "enum" in schema and value not in schema["enum"]:
        return f"{where} must be one of: {', '.join(str(v) for v in schema['enum'])}"
    if isinstance(value, str):
        return _check_text(schema, value, where)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return _check_number(schema, value, where)
    if isinstance(value, list):
        return _check_list(schema, value, where)
    if isinstance(value, dict):
        return _check_object(schema, value, where)
    return None


def whole_numbers(schema: dict, value: Any) -> Any:
    """``value``, which ``check`` has passed, with every number the schema takes as
    a whole number made an ``int``. JSON's ``5.0`` is a whole number to the checker,
    as JSON Schema has it, but a handler that cuts a list with it or writes it into
    a port expression needs ``5``."""
    kind = schema.get("type")
    kinds = kind if isinstance(kind, list) else [kind]
    if isinstance(value, float) and "integer" in kinds and value.is_integer():
        return int(value)
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        return [whole_numbers(schema["items"], item) for item in value]
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        return {key: whole_numbers(properties[key], item) if key in properties else item
                for key, item in value.items()}
    return value


def _check_text(schema: dict, value: str, where: str) -> Optional[str]:
    if len(value) < schema.get("minLength", 0):
        return f"{where} is too short"
    if "maxLength" in schema and len(value) > schema["maxLength"]:
        return f"{where} is longer than {schema['maxLength']} characters"
    return None


def _check_number(schema: dict, value: float, where: str) -> Optional[str]:
    if "minimum" in schema and value < schema["minimum"]:
        return f"{where} must be at least {schema['minimum']}"
    if "maximum" in schema and value > schema["maximum"]:
        return f"{where} must be at most {schema['maximum']}"
    return None


def _first_problem(checks) -> Optional[str]:
    """The first non-empty answer of a series of ``check`` calls (a generator)."""
    return next((problem for problem in checks if problem), None)


def _check_list(schema: dict, value: list, where: str) -> Optional[str]:
    if len(value) < schema.get("minItems", 0):
        return f"{where} needs at least {schema['minItems']} items"
    if "maxItems" in schema and len(value) > schema["maxItems"]:
        return f"{where} takes at most {schema['maxItems']} items"
    item_schema = schema.get("items")
    if item_schema is None:
        return None
    return _first_problem(check(item_schema, item, f"{where}[{index}]")
                          for index, item in enumerate(value))


def _check_object(schema: dict, value: dict, where: str) -> Optional[str]:
    properties = schema.get("properties", {})
    missing = [name for name in schema.get("required", ()) if name not in value]
    if missing:
        return f"{where}.{missing[0]} is missing"
    if schema.get("additionalProperties") is False:
        unknown = sorted(str(name) for name in value if name not in properties)
        if unknown:
            # The config file answers a misspelled key the same way.
            near = difflib.get_close_matches(unknown[0], list(properties), n=1, cutoff=0.6)
            hint = f"; did you mean {near[0]!r}?" if near else ""
            return f"{where} has no field {clean_text(unknown[0], 60)!r}{hint}"
    return _first_problem(check(sub, value[name], f"{where}.{name}")
                          for name, sub in properties.items() if name in value)


def describe(tool: Tool) -> dict:
    """The tool as ``tools/list`` sends it."""
    out = {
        "name": tool.name,
        "title": tool.title,
        "description": tool.description,
        "inputSchema": tool.input_schema,
        "annotations": {
            "title": tool.title,
            "readOnlyHint": tool.read_only,
            "destructiveHint": tool.destructive,
            "idempotentHint": tool.idempotent,
            "openWorldHint": tool.open_world,
        },
    }
    if tool.output_schema is not None:
        out["outputSchema"] = tool.output_schema
    return out


def english(key: str, **args: Any) -> str:
    """An i18n text in the language tools speak (``LANGUAGE``)."""
    return i18n.translate(key, LANGUAGE, **args)


def problem_text(exc: Exception) -> str:
    """A product refusal as the model reads it: its own sentence, or, for one that
    carries an i18n key (``nettools.Refused``, an ``Unreadable`` table), that key's
    English words."""
    key = getattr(exc, "user_key", "")
    if key:
        return english(key, **getattr(exc, "user_args", {}))
    return str(exc)
