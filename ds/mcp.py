"""The direct connection for an AI assistant: a small MCP server inside the game server (http://127.0.0.1:5110/mcp).

It starts and ends with the server (ds.play) and runs in the same loop, so a command from here is carried out between two
messages to the game, exactly like one typed in the chat box (world/commands.py). ALTA_MCP=0 leaves it out; ALTA_MCP=5120
gives it another port.

Only for programs on this PC: it listens on 127.0.0.1, and it turns away what a web page in a browser could send (a page's
own Origin, another host name, anything but JSON). It can do what the chat commands can do and read this run's log, nothing
else: no files, no programs.

The protocol is MCP's "streamable HTTP" without a session: every POST holds one JSON-RPC message and gets one JSON answer."""
from __future__ import annotations

import asyncio
import json
import logging
import re
from collections import deque
from pathlib import Path

from . import switches

log = logging.getLogger("ds.mcp")

HOST, PORT = "127.0.0.1", 5110                            # 5100 is the gateway, 5101 the measuring bridge
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
LARGEST, PATIENCE = 1_000_000, 300.0                     # bytes of a request, seconds an unused connection stays
MOST_LINES = 500
SHOWN_IN_CHAT = 200
MOST_COMMANDS = 30
FAULTS = (" ERROR ", "[ERROR]", "Traceback", " WARNING ")           # play._EventHandler writes the level


class NoSuch(LookupError):
    """A method or tool this server does not have."""


class Tools:
    """What the assistant can call. `ds` is the server, `run_dir` this run's folder."""

    def __init__(self, ds, run_dir: Path | None = None) -> None:
        self.ds, self.run_dir = ds, run_dir
        self.asked = 0                                   # how far faults() has read

    def _commands(self):
        commands = getattr(self.ds, "commands", None)
        if commands is None or not getattr(self.ds, "world_ready", None):
            raise ValueError("Nobody is in the world: start the game and choose Play, Community, Local.")
        return commands

    def _chat(self, text: str, always: bool = False) -> bool:
        chat = getattr(getattr(self.ds, "panels", None), "chat", None)
        if chat is None or not text.strip():
            return False
        lines = self.ds.chat_lines(text, SHOWN_IN_CHAT)[:5]
        (chat.lines.answer if always else chat.lines.extend)(lines)
        return True

    def run_command(self, command: str) -> str:
        text = command.strip()
        said = self._commands().answer(text if text[:1] in ("/", "!") else "/" + text)
        if said is None:
            raise ValueError("That is not a command. /help lists them.")
        self._chat(f"[assistant] {text}: {said}")        # the player sees who did it, while /debuginfo is on
        if refused(said):
            raise ValueError(said)                       # the same sentence, marked as not done
        return said

    def run_commands(self, commands: list) -> str:
        """Several, one after the other, between two messages to the game. One that is refused does not keep the next ones away."""
        if not 1 <= len(commands) <= MOST_COMMANDS or not all(isinstance(c, str) for c in commands):
            raise ValueError(f"1 to {MOST_COMMANDS} commands, each a text")
        self._commands()
        out, wrong, before = [], 0, self._log_length()
        for command in commands:
            try:
                said = self.run_command(command)
            except ValueError as ex:
                said, wrong = str(ex), wrong + 1
            out.append(f"{command} -> {said}")
        out.append(f"{len(commands) - wrong} done, {wrong} refused" + (f"; the log had {before} lines before (read_log after={before})" if before else ""))
        return "\n".join(out)

    def switches(self, contains: str = "") -> str:
        return switches.report(contains, about=True)

    def faults(self, all: bool = False) -> str:  # noqa: A002 - the tool's own word
        """The errors and warnings of this run's log, equal ones once with their count: since the last time this was asked, or all."""
        path, at = self._events(), 0 if all else self.asked
        kinds: dict[str, list] = {}
        with open(path, "rb") as f:
            f.seek(at)
            for raw in f:
                if not raw.endswith(b"\n"):              # still being written: the next time
                    break
                at += len(raw)
                line = raw.decode("utf-8", "replace").rstrip()
                if any(w in line for w in FAULTS):
                    row = kinds.setdefault(re.sub(r"\d+", "#", line)[:200], [0, ""])
                    row[0], row[1] = row[0] + 1, line[:400]
        self.asked = max(self.asked, at)
        if not kinds:
            return "no error and no warning" + ("" if all else " since the last time")
        rows = sorted(kinds.values(), key=lambda r: -r[0])
        return "\n".join(f"{n} x  {line}" for n, line in rows[:40]) + (f"\nand {len(rows) - 40} more kinds" if len(rows) > 40 else "")

    def _events(self) -> Path:
        if self.run_dir is None:
            raise ValueError("this run keeps no log")
        return Path(self.run_dir) / "events.txt"

    def _log_length(self) -> int:
        try:
            with open(self._events(), "rb") as f:
                return sum(1 for _ in f)
        except (ValueError, OSError):
            return 0

    def say(self, text: str) -> str:
        self._commands()
        if not self._chat(f"[assistant] {text}", always=True):
            raise ValueError("There is no chat box in this game, or nothing to say.")
        return "It appears in the chat box within a few seconds."

    def status(self) -> str:
        ds = self.ds
        if getattr(ds, "commands", None) is None or not getattr(ds, "world_ready", None):
            stage = ds.stage() if hasattr(ds, "stage") else "running"
            return f"The server runs. Nobody is in the world. Stage: {stage}"
        c = ds.commands
        return "\n".join((c.cmd_debug(""), c.cmd_coords(""), "Nearest: " + c.cmd_nearby("")))

    def read_log(self, lines: int = 60, contains: str = "", after: int = 0) -> str:
        many = max(1, min(int(lines), MOST_LINES))
        with open(self._events(), encoding="utf-8", errors="replace") as f:
            found = deque((x.rstrip()[:400] for n, x in enumerate(f, 1) if n > after and contains.lower() in x.lower()), many)
        return "\n".join(found) or "no such line"


def refused(said: str) -> bool:
    """Is this answer of commands.Commands.run a "no"?"""
    return said.startswith(("Not done:", "Not given:", "There is no command", "Nobody is in the world")) or " failed on the server (" in said


def _tool(name: str, what: str, needed=(), reads: bool = False, **fields) -> dict:
    return {"name": name, "description": what, "annotations": {"readOnlyHint": reads, "openWorldHint": False},
            "inputSchema": {"type": "object", "properties": fields, "required": list(needed), "additionalProperties": False}}


def tool_list() -> list[dict]:
    from .world import view_test
    from .world.commands import Commands
    known = "; ".join(f"{getattr(Commands, 'cmd_' + n).usage} ({getattr(Commands, 'cmd_' + n).what})" for n in Commands.names())
    if view_test.on():                                   # a hidden test run: what only that has
        known += "; for hidden runs: " + ", ".join("/" + w for w in view_test.WORDS) + " (ds/world/view_test.py)"
    return [
        _tool("run_command", "Run a chat command in the running game, as if the player had typed it. The player sees it and its "
              "answer in the chat box. Commands: " + known, ("command",),
              command={"type": "string", "description": "for example: /spawn bandit 2"}),
        _tool("run_commands", f"Several chat commands (up to {MOST_COMMANDS}) at once, in order: to set up a test in one step. Says for each what came of "
              "it, and how long the log was before, for read_log.", ("commands",),
              commands={"type": "array", "items": {"type": "string"}, "description": 'for example: ["/testkit throw", "/go tree"]'}),
        _tool("status", "How the server is doing, where the player is and what is near.", reads=True),
        _tool("say", "Write a line in the player's chat box.", ("text",), text={"type": "string"}),
        _tool("read_log", "The newest lines of this run's server log, oldest first.", reads=True,
              lines={"type": "integer", "minimum": 1, "maximum": MOST_LINES, "default": 60},
              contains={"type": "string", "description": "only lines with this text, for example [HIT] or ERROR"},
              after={"type": "integer", "minimum": 0, "description": "only lines after this one, as run_commands told it"}),
        _tool("faults", "The errors and warnings in this run's log since you last asked, equal ones once with their count. Ask after each thing "
              "you tried.", reads=True, all={"type": "boolean", "description": "true: of the whole run"}),
        _tool("switches", "The server's ALTA_ settings that are set now. With contains: every known setting with that in its name, set or not, and "
              "what it does.", reads=True, contains={"type": "string", "description": "for example GLIDER"}),
    ]


def answer(tools: Tools, message) -> dict | None:
    """The answer to one JSON-RPC message; None for one that wants none (a notification)."""
    if not isinstance(message, dict) or not isinstance(message.get("method"), str):
        if isinstance(message, dict) and "id" in message and ("result" in message or "error" in message):
            return None                                  # an answer to something we never asked
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "not a JSON-RPC request"}}
    if "id" not in message:
        return None
    try:
        params = message.get("params")
        out = {"result": _result(tools, message["method"], params if isinstance(params, dict) else {})}
    except NoSuch as ex:
        out = {"error": {"code": -32601 if ex.args[0] == "method" else -32602, "message": f"no such {ex.args[0]}: {ex.args[1]}"}}
    except Exception as ex:  # noqa: BLE001 - whatever is asked here must not reach the game's messages
        log.exception("[MCP] %s failed", message["method"])
        out = {"error": {"code": -32603, "message": type(ex).__name__}}
    return {"jsonrpc": "2.0", "id": message["id"], **out}


def _result(tools: Tools, method: str, params: dict) -> dict:
    if method == "initialize":
        wanted = params.get("protocolVersion")
        return {"protocolVersion": wanted if wanted in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}},
                "serverInfo": {"name": "alta-local-server", "version": "1"},
                "instructions": "The owner's own local game server. run_command changes the running game; status, read_log, faults and "
                                "switches only look. The game has to be joined first (Play, Community, Local)."}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": tool_list()}
    if method != "tools/call":
        raise NoSuch("method", method)
    name, given = params.get("name"), params.get("arguments") or {}
    tool = next((t for t in tool_list() if t["name"] == name), None)
    if tool is None:
        raise NoSuch("tool", name)
    try:
        schema = tool["inputSchema"]
        if not isinstance(given, dict) or set(given) - set(schema["properties"]) or set(schema["required"]) - set(given):
            raise ValueError(f"{name} takes: {', '.join(schema['properties']) or 'nothing'}")
        for key, value in given.items():
            kind = {"string": str, "integer": int, "boolean": bool, "array": list}[schema["properties"][key]["type"]]
            if not isinstance(value, kind) or isinstance(value, bool) and kind is not bool:
                raise ValueError(f"{key} has to be a {schema['properties'][key]['type']}")
        text, wrong = getattr(tools, name)(**given), False
    except (ValueError, OSError) as ex:
        text, wrong = str(ex), True
    log.info("[MCP] %s%s", name, " (refused)" if wrong else "")
    return {"content": [{"type": "text", "text": text}], "isError": wrong}


# --- HTTP -------------------------------------------------------------------------------
def _refusal(method: str, path: str, head: dict, port: int) -> tuple[int, str] | None:
    """Why a request is turned away, None when it is not."""
    ours = {f"{name}:{port}" for name in ("127.0.0.1", "localhost")}
    if head.get("host", "").lower() not in ours:
        return 403, "only for programs on this PC"
    if "origin" in head and head["origin"].lower() not in {"http://" + o for o in ours}:
        return 403, "not for web pages"
    if path.partition("?")[0].rstrip("/") != "/mcp":
        return 404, "the address is /mcp"
    if method != "POST":
        return 405, "POST only"
    if head.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        return 415, "JSON only"
    if "transfer-encoding" in head or not head.get("content-length", "").isdecimal():
        return 411, "say how long it is"
    if int(head["content-length"]) > LARGEST:
        return 413, "too long"
    return None


def _reply(status: int, body: bytes = b"", stay: bool = True) -> bytes:
    words = {200: "OK", 202: "Accepted", 400: "Bad Request", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
             411: "Length Required", 413: "Content Too Large", 415: "Unsupported Media Type"}
    head = [f"HTTP/1.1 {status} {words[status]}", f"Content-Length: {len(body)}", "Cache-Control: no-store",
            f"Connection: {'keep-alive' if stay else 'close'}"]
    if body:
        head.append("Content-Type: application/json")
    if status == 405:
        head.append("Allow: POST")
    return ("\r\n".join(head) + "\r\n\r\n").encode() + body


async def _serve(tools: Tools, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    port = writer.get_extra_info("sockname")[1]
    try:
        while True:
            raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), PATIENCE)
            first, *rest = raw.decode("latin-1").split("\r\n")
            method, path, _ = (first.split(" ") + ["", ""])[:3]
            head = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in rest if line)}
            why = _refusal(method, path, head, port)
            if why:
                writer.write(_reply(why[0], json.dumps({"error": why[1]}).encode(), stay=False))
                await writer.drain()
                return
            body = await asyncio.wait_for(reader.readexactly(int(head["content-length"])), PATIENCE)
            try:
                message = json.loads(body)
            except ValueError:
                message = None
            if isinstance(message, list):                # an older client may send several at once
                out = [a for a in (answer(tools, m) for m in message[:50]) if a] or None
            else:
                out = answer(tools, message)
            writer.write(_reply(202) if out is None else _reply(200, json.dumps(out).encode()))
            await writer.drain()
            if head.get("connection", "").lower() == "close":
                return
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError, ConnectionError):
        pass                                             # it has gone, or it is no HTTP
    finally:
        writer.close()


def port_from_env() -> int | None:
    text = switches.text("ALTA_MCP", "1").strip().lower()
    if text in ("0", "off", "no", "false"):
        return None
    return int(text) if text.isdecimal() and 1024 <= int(text) <= 65535 else PORT


async def start(ds, run_dir: Path | None = None, port: int | None = None) -> asyncio.Server | None:
    """Open the connection. None when it is switched off or the port is taken: the game server goes on without it."""
    port = port_from_env() if port is None else port
    if port is None:
        return None
    tools = Tools(ds, run_dir)
    try:
        server = await asyncio.start_server(lambda r, w: _serve(tools, r, w), HOST, port)
    except OSError as ex:
        log.warning("[MCP] no direct connection for an assistant, port %d is taken: %s", port, ex)
        return None
    log.info("[MCP] an assistant on this PC can connect at http://%s:%d/mcp", HOST, server.sockets[0].getsockname()[1])
    return server
