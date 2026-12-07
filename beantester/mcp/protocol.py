"""JSON-RPC 2.0 as MCP uses it, and the protocol versions this server speaks.

MCP has two eras, and an assistant may speak either (specification 2026-07-28,
"Versioning and Compatibility"):

* modern (2026-07-28): no handshake. Every request carries its protocol version
  and the client's capabilities in ``params._meta`` and is answered on its own.
* legacy (2025-11-25, 2025-06-18): an ``initialize`` request agrees on a version,
  and it holds for the rest of the process.

This server speaks both, which the specification calls dual-era: a request with
the modern metadata is served by the modern rules whatever came before it, and
``initialize`` puts the process into the legacy version it agreed on. Every
version table and every error code is here and nowhere else.
"""
from typing import Any, NamedTuple, Optional, TypeGuard, Union

MODERN = ("2026-07-28",)
# Newest first: an ``initialize`` asking for a version we do not know is answered
# with the first one, as the legacy lifecycle asks.
LEGACY = ("2025-11-25", "2025-06-18")
SUPPORTED = MODERN + LEGACY
# The versions whose schema makes ``id`` REQUIRED on an error answer (2025-06-18:
# ``JSONRPCError.id: RequestId``). For a message whose id could not be read, JSON-RPC
# 2.0 itself says ``"id": null``. From 2025-11-25 on the schema makes ``id`` optional
# and keeps ``null`` out of ``RequestId``, so there it is left out (read 2026-12-07).
NULL_ID_VERSIONS = ("2025-06-18",)

# JSON-RPC 2.0.
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
# Defined by MCP.
UNSUPPORTED_VERSION = -32022
# This program's own. The specification asks for new codes outside the whole
# JSON-RPC range (-32768 to -32000), so neither can be mistaken for one of its codes.
TURNED_OFF = -31001      # the person has not allowed assistants (gate.py)
BUSY = -31002            # too many requests at once, or too fast

META = "_meta"
META_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
META_CLIENT = "io.modelcontextprotocol/clientInfo"
META_SERVER = "io.modelcontextprotocol/serverInfo"

# How long a client may keep the answer to ``server/discover`` and ``tools/list``
# (modern only, where both fields are required). Neither answer changes while
# the process runs - the tool list is fixed (tools.py) - so this only bounds how
# long a client that caches across restarts can show an older list after an
# update. "private": it is this person's server, not one a shared cache may serve.
CACHE_MS = 5 * 60 * 1000
CACHE_SCOPE = "private"

# A version string a client sends is echoed back in -32022's data. It comes from
# the other side, so it is cut to a length no real version comes near.
_ECHO_LIMIT = 64

RequestId = Union[int, str]

REQUEST = "request"
NOTIFICATION = "notification"
RESPONSE = "response"      # a client answering a request; this server never sends one


class RpcError(Exception):
    """An error answer: JSON-RPC's ``code``, ``message`` and optional ``data``."""

    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data

    def body(self) -> dict:
        error: dict = {"code": self.code, "message": self.message}
        if self.data is not None:
            error["data"] = self.data
        return error


class BadMessage(RpcError):
    """A line that is not a message this server can serve.

    ``request_id`` is the id when one could still be read, so the error answer
    reaches the request it belongs to; otherwise the answer carries no id, as
    MCP's error response allows for exactly this case.
    """

    def __init__(self, code: int, message: str, request_id: Optional[RequestId] = None):
        super().__init__(code, message)
        self.request_id = request_id


class Message(NamedTuple):
    kind: str                       # REQUEST, NOTIFICATION or RESPONSE
    id: Optional[RequestId]         # None for a notification
    method: str
    params: dict


def is_id(value: Any) -> TypeGuard[RequestId]:
    """MCP ids are strings or whole numbers. Never null, never ``true`` (a bool is an int to Python)."""
    if isinstance(value, bool):
        return False
    return isinstance(value, (int, str))


def classify(value: Any) -> Message:
    """Check one decoded message's shape; ``BadMessage`` when it cannot be served."""
    if isinstance(value, list):
        # Batching was removed from MCP in 2025-06-18; one message per line.
        raise BadMessage(INVALID_REQUEST, "a list of messages is not part of MCP: "
                         "send one message per line")
    if not isinstance(value, dict):
        raise BadMessage(INVALID_REQUEST, "a message must be a JSON object")
    has_id = "id" in value
    request_id = value["id"] if has_id and is_id(value["id"]) else None
    if value.get("jsonrpc") != "2.0":
        raise BadMessage(INVALID_REQUEST, 'a message must carry "jsonrpc": "2.0"', request_id)
    if "method" not in value:
        if has_id and ("result" in value or "error" in value):
            return Message(RESPONSE, request_id, "", {})
        raise BadMessage(INVALID_REQUEST, "a message must carry a method", request_id)
    method = value["method"]
    if not isinstance(method, str):
        raise BadMessage(INVALID_REQUEST, "the method must be a string", request_id)
    if has_id and request_id is None:
        raise BadMessage(INVALID_REQUEST, "a request id must be a string or a whole "
                         "number, never null")
    params = value.get("params", {})
    if not isinstance(params, dict):
        raise BadMessage(INVALID_PARAMS, "params must be a JSON object", request_id)
    return Message(REQUEST if has_id else NOTIFICATION, request_id, method, params)


def wants_modern(params: dict) -> bool:
    """The request carries modern metadata: it says which version it speaks."""
    meta = params.get(META)
    return isinstance(meta, dict) and META_VERSION in meta


def check_modern(params: dict) -> str:
    """The version a modern request speaks, after the checks the specification requires.

    A version this server does not serve is -32022 with the versions it does;
    a request without the required metadata is malformed, -32602. A request
    that is neither ``initialize`` nor modern lands here too, so the answer to a
    client that sent no metadata at all says what was missing.
    """
    meta = params.get(META)
    if not isinstance(meta, dict):
        raise RpcError(INVALID_PARAMS, f"params.{META} is missing: a request must carry "
                       f"{META_VERSION} and {META_CAPABILITIES} (or open with initialize)")
    version = meta.get(META_VERSION)
    if not isinstance(version, str):
        raise RpcError(INVALID_PARAMS, f"params.{META} must carry {META_VERSION} as a string")
    if version not in MODERN:
        raise RpcError(UNSUPPORTED_VERSION, "this protocol version is not supported: "
                       "retry with one of the versions in error.data.supported",
                       {"supported": list(SUPPORTED), "requested": version[:_ECHO_LIMIT]})
    if not isinstance(meta.get(META_CAPABILITIES), dict):
        raise RpcError(INVALID_PARAMS, f"params.{META} must carry {META_CAPABILITIES} "
                       "as an object")
    return version


def legacy_version(params: dict) -> str:
    """The legacy version ``initialize`` settles on: the client's, or our newest."""
    requested = params.get("protocolVersion")
    if not isinstance(requested, str):
        raise RpcError(INVALID_PARAMS, "initialize must carry protocolVersion as a string")
    return requested if requested in LEGACY else LEGACY[0]


def complete(result: dict, version: str, server_info: dict, cacheable: bool = False) -> dict:
    """``result`` as the version requires it.

    Modern results name their type and the server that sent them; the two
    cacheable answers also say how long they keep. Legacy results go out as
    they are: those versions define none of these fields.
    """
    if version not in MODERN:
        return result
    out = dict(result)
    out["resultType"] = "complete"
    if cacheable:
        out["ttlMs"] = CACHE_MS
        out["cacheScope"] = CACHE_SCOPE
    meta = dict(out.get(META) or {})
    meta[META_SERVER] = server_info
    out[META] = meta
    return out


def answer(request_id: RequestId, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def error_answer(request_id: Optional[RequestId], error: RpcError, version: str = "") -> dict:
    """An error answer. ``version`` decides what an id that could not be read becomes."""
    message: dict = {"jsonrpc": "2.0", "error": error.body()}
    if request_id is not None:
        message["id"] = request_id
    elif version in NULL_ID_VERSIONS:
        message["id"] = None
    return message
