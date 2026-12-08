"""The read-only MCP server of the PUBLISH library: stdio, JSON-RPC 2.0, one JSON object per line.

    python3 -m publishlib.mcp [--data DIR]

stdout holds protocol only; everything else goes to stderr. No input makes it crash; it exits 0 when stdin closes.
"""

import argparse
import json
import os
import sys
import time
import traceback

from . import __version__, context, contract, describe, serve, snapshot, store
from .canon import dumps

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "examples")

MESSAGE_CAP = 1_000_000
TEXT_CAP = 60_000
ERROR_CAP = 600

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
NO_METHOD = -32601
INVALID_PARAMS = -32602
INTERNAL = -32603

SERVER = {"name": "publish", "version": __version__}
PROTOCOL = "2025-11-25"


def log(text):
    print(f"publish-mcp: {text}", file=sys.stderr, flush=True)


def clean(text, cap):
    """Text as it may be sent: printable, no control characters, no longer than cap."""
    said = "".join(c if c.isprintable() and c not in "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069" else " " for c in text[:cap + 1])
    if len(text) <= cap:
        return said
    return said[:cap]


def _one_line(text):
    """Collapse text to a single line, replacing newlines and other control chars with spaces."""
    return "".join(c if c.isprintable() and c not in "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069" else " " for c in text)


class ToolError(Exception):
    def __init__(self, code, message, nearest=()):
        super().__init__(message)
        self.code = code
        self.nearest = list(nearest)


class ProtocolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _tool(name, description, properties, required=None):
    schema = {"type": "object", "properties": properties, "additionalProperties": False}
    if required:
        schema["required"] = list(required)
    return {
        "name": name,
        "description": description,
        "inputSchema": schema,
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    }


LIMIT = {"type": "integer", "description": "at most this many results", "minimum": 1, "maximum": 200}
MARKINGS = {"type": "array", "maxItems": 200, "items": {"type": "string", "maxLength": 200},
            "description": "the marking of each input, each written <token>:<id>=WORD, for example hunt:HNT-0001=TLP:AMBER"}
TOOL_LIST = [
    _tool(
        "publish_describe",
        "What this library emits: its schemas, tools, status words and sections, as library-describe/1.",
        {},
    ),
    _tool(
        "publish_find",
        "Records matching a free-text query, ranked by keyword match.",
        {"query": {"type": "string", "description": "words to look for", "maxLength": 200}, "limit": LIMIT},
        required=["query"],
    ),
    _tool(
        "publish_gaps",
        "Records with a gap: what was missing, what they name that is not stored, a stale reference.",
        {"limit": LIMIT},
    ),
    _tool(
        "publish_get",
        "One record by ID (`<id>` the highest version, or `<id>@<version>`), or one section of it.",
        {
            "id": {"type": "string", "description": "a record ID, for example PRD-0001"},
            "section": {"type": "string", "description": "one section of the record"},
        },
        required=["id"],
    ),
    _tool(
        "publish_list",
        "Records and decisions matching every filter given.",
        {
            "kind": {"type": "string", "description": "filter by kind"},
            "state": {"type": "string", "description": "filter by state or trust word"},
            "limit": LIMIT,
        },
    ),
    _tool(
        "publish_check",
        "Whether a product is releasable, with every reason: a check of form and of a stated approval, not of truth.",
        {"id": {"type": "string", "description": "a product ID, for example PRD-0001", "maxLength": 100}, "markings": MARKINGS},
        required=["id"],
    ),
    _tool(
        "publish_render",
        "A product printed for a person to read: marking first and last; NOT RELEASABLE and its reasons first when it is not.",
        {"id": {"type": "string", "description": "a product ID, for example PRD-0001", "maxLength": 100},
         "format": {"type": "string", "enum": ["markdown", "text"]}, "markings": MARKINGS},
        required=["id"],
    ),
]
TOOL_LIST.sort(key=lambda t: t["name"])
TOOL_NAMES = {t["name"] for t in TOOL_LIST}
TOOL_ARGS = {t["name"]: set(t["inputSchema"]["properties"]) for t in TOOL_LIST}


def _validate_string(arguments, name, required=False, max_len=200):
    value = arguments.get(name)
    if value is None:
        if required:
            raise ToolError("bad-input", f"{name} is required")
        return None
    if not isinstance(value, str):
        raise ToolError("bad-input", f"{name} must be a string")
    if not value:
        raise ToolError("bad-input", f"{name} must not be empty")
    if len(value) > max_len:
        raise ToolError("bad-input", f"{name} must be at most {max_len} characters")
    return value


def _validate_limit(arguments):
    value = arguments.get("limit")
    if value is None:
        return None
    if type(value) is not int or not 1 <= value <= 200:
        raise ToolError("bad-input", "limit must be a whole number from 1 to 200")
    return value


def _check_unknown_args(name, arguments):
    unknown = set(arguments) - TOOL_ARGS[name]
    if unknown:
        raise ToolError("unknown-argument", f"unknown argument: {sorted(unknown)[0]}")


def _text_of(document):
    """The text form of an answer: the trust line first, then notes, then content. A rendered product is its own text, whole."""
    if not document.get("ok", True):
        err = document.get("error", {})
        return clean(err.get("message", "error"), ERROR_CAP)
    data = document.get("data", {})
    if document.get("command") == "render":
        return clean_text(data["text"], TEXT_CAP)
    head = document["trust"]["line"] if document.get("trust") else "status: none"
    out = [head]
    for note in document.get("notes", []):
        out.append(f"note: {note}")
    if "text" in data:
        out.append(data["text"])
    elif "items" in data:
        if document.get("command") == "gaps":
            for row in data["items"]:
                out.append(f"{row['id']}  {row['state']}  {row['title']}")
        else:
            for row in data["items"]:
                out.append(f"{row['id']}  {row['kind']}  {row['state'] or row.get('standing')}  {row['status']}  {row['title']}")
        more = data.get("more", 0)
        out.append(f"total: {data['total']}" + (f", {more} more not shown" if more else ""))
    return "\n".join(clean(line, TEXT_CAP) if "\n" not in line else clean_text(line, TEXT_CAP) for line in out)


def clean_text(text, cap):
    """Multi-line text as it may be sent: printable but for the line feed, no longer than cap."""
    return "\n".join(clean(line, cap) for line in text.split("\n"))[:cap]


RATE = 600          # calls a minute (design 12.5)
WINDOW = 60.0


class Server:
    def __init__(self, data_dir=None, clock=time.monotonic):
        self.data_dir = data_dir
        # the private folder comes from the server's environment, never from a tool's argument (design 10.2)
        self.overlay = context.load(context.resolve(None, os.environ))
        self.private = data_dir is not None or self.overlay.used
        self.clock, self.calls = clock, []

    def _library(self):
        """The library as the data folder is now (a record written by another process shows at once)."""
        return serve.Library(self.data_dir or DATA, self.private, self.overlay)

    def _limited(self):
        """Whether this call is over the rate: at most RATE calls in any WINDOW seconds."""
        now = self.clock()
        self.calls = [t for t in self.calls if now - t < WINDOW]
        if len(self.calls) >= RATE:
            return True
        self.calls.append(now)
        return False

    def answer(self, line):
        """The reply to one line, or None for what gets none."""
        try:
            message = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError, UnicodeDecodeError):
            return _error(None, PARSE_ERROR, "the line is not valid JSON")
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return _error(None, INVALID_REQUEST, "not a JSON-RPC 2.0 message")
        if "method" not in message:
            return None  # a response to something we did not ask
        number = message.get("id")
        method = message.get("method")
        if not isinstance(method, str):
            return _error(number, INVALID_REQUEST, "method must be a string")
        if "id" not in message:
            return None  # a notification is never answered
        try:
            params = message.get("params", {})
            if not isinstance(params, dict):
                raise ProtocolError(INVALID_PARAMS, "params must be an object")
            return {"jsonrpc": "2.0", "id": number, "result": self._dispatch(method, params)}
        except ProtocolError as e:
            return _error(number, e.code, str(e))
        except Exception:
            log(traceback.format_exc())
            return _error(number, INTERNAL, "internal error")

    def _dispatch(self, method, params):
        if method == "initialize":
            return self._initialize(params)
        if method == "tools/list":
            return {"tools": TOOL_LIST}
        if method == "tools/call":
            return self._call(params)
        raise ProtocolError(NO_METHOD, f"unknown method: {method}")

    def _initialize(self, params):
        return {
            "protocolVersion": PROTOCOL,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER,
        }

    def _call(self, params):
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(name, str) or name not in TOOL_NAMES:
            raise ProtocolError(INVALID_PARAMS, f"unknown tool: {_one_line(str(name))}")
        if not isinstance(arguments, dict):
            raise ProtocolError(INVALID_PARAMS, "arguments must be an object")
        try:
            _check_unknown_args(name, arguments)
            if self._limited():
                raise ToolError("rate-limited", f"more than {RATE} calls in a minute: wait and ask again")
            structured = self._run_tool(name, arguments)
            text = _text_of(structured)
            is_error = structured.get("ok", True) is False
            return {
                "content": [{"type": "text", "text": text}],
                "structuredContent": structured,
                "isError": is_error,
            }
        except ToolError as e:
            structured = contract.failure(
                _command_for(name), e.code, clean(str(e), ERROR_CAP), nearest=e.nearest, private=self.private
            )
            return {
                "content": [{"type": "text", "text": clean(str(e), ERROR_CAP)}],
                "structuredContent": structured,
                "isError": True,
            }
        except store.DataFolderError as e:
            structured = contract.failure(_command_for(name), "bad-input", clean(str(e), ERROR_CAP), private=self.private)
            return {"content": [{"type": "text", "text": clean(str(e), ERROR_CAP)}], "structuredContent": structured,
                    "isError": True}
        except Exception:
            log(traceback.format_exc())
            structured = contract.failure(_command_for(name), "internal", "an internal fault", private=self.private)
            return {"content": [{"type": "text", "text": "an internal fault"}], "structuredContent": structured,
                    "isError": True}

    def _serve(self, command, /, **arguments):
        """An answer of the library, with the snapshots and the notes of the private folder when the environment names one."""
        library = self._library()
        snaps = snapshot.load([])
        self.overlay.add_snapshots(snaps)
        document, _ = serve.run(library, command, snaps=snaps, **arguments)
        return contract.add_notes(document, self.overlay.notes) if document.get("schema") == contract.ANSWER else document

    def _run_tool(self, name, arguments):
        if name == "publish_describe":
            return describe.build()
        if name == "publish_get":
            ident = _validate_string(arguments, "id", required=True, max_len=100)
            return self._serve("get", id=ident, section=_validate_string(arguments, "section"))
        if name == "publish_list":
            return self._serve("list", kind=_validate_string(arguments, "kind"), state=_validate_string(arguments, "state"),
                               limit=_validate_limit(arguments))
        if name == "publish_find":
            query = _validate_string(arguments, "query", required=True, max_len=200)
            return self._serve("list", query=query, limit=_validate_limit(arguments))
        if name == "publish_gaps":
            return self._serve("gaps", limit=_validate_limit(arguments))
        ident = _validate_string(arguments, "id", required=True, max_len=100)
        marks = arguments.get("markings")
        if marks is not None and not (isinstance(marks, list) and len(marks) <= 200
                                      and all(isinstance(m, str) and len(m) <= 200 for m in marks)):
            raise ToolError("bad-input", "markings must be a list of at most 200 texts <token>:<id>=WORD")
        if name == "publish_check":
            return self._serve("check", id=ident, markings=marks)
        if name == "publish_render":
            fmt = _validate_string(arguments, "format", max_len=20)
            return self._serve("render", id=ident, markings=marks, format=fmt)
        raise ToolError("internal", "unknown tool")


def _command_for(name):
    mapping = {
        "publish_describe": "describe",
        "publish_get": "get",
        "publish_list": "list",
        "publish_find": "list",
        "publish_gaps": "gaps",
        "publish_check": "check",
        "publish_render": "render",
    }
    return mapping.get(name, "unknown")


def _error(number, code, message, data=None):
    error = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": number, "error": error}


def serve_loop(server, source, sink):
    """Answer each line of source on sink until source ends."""
    while True:
        line = source.readline(MESSAGE_CAP + 1)
        if not line:
            return
        if len(line) > MESSAGE_CAP:
            while not line.endswith(b"\n"):
                chunk = source.readline(1)
                if not chunk or chunk == b"\n":
                    break
            reply = _error(None, INVALID_REQUEST, f"the message is longer than {MESSAGE_CAP} bytes")
        elif not line.strip():
            continue
        else:
            reply = server.answer(line)
        if reply is not None:
            sink.write(json.dumps(reply, separators=(",", ":")).encode("ascii") + b"\n")
            sink.flush()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="publish-mcp", description="The PUBLISH library as an MCP server over stdio.")
    parser.add_argument("--data", help="a data folder other than the package's")
    args = parser.parse_args(argv)
    sys.stdout.flush()
    sink = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    sys.stdout = sys.stderr
    server = Server(args.data)
    try:
        serve_loop(server, sys.stdin.buffer, sink)
        sink.close()
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
