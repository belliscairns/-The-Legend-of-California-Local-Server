"""The direct connection for an assistant (ds/mcp.py), over a real port of this PC.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_mcp.py"""
import asyncio
import json
import logging
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds import mcp  # noqa: E402
from ds.world import chat as chat_mod  # noqa: E402
from ds.server import DSProtocol  # noqa: E402
from tests.test_commands import at_work, game  # noqa: E402


def new_ds():
    ds, c = game()
    ds.commands, ds.world_ready, ds.chat_lines = c, {"addr": 1}, DSProtocol.chat_lines
    ds.panels.chat = SimpleNamespace(lines=chat_mod.Lines())
    return ds


async def ask(port, body, method="POST", path="/mcp", raw=None, **head):
    """-> (status, answer) of one request on a connection of its own."""
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    data = raw if raw is not None else json.dumps(body).encode()
    lines = {"Host": f"127.0.0.1:{port}", "Content-Type": "application/json", "Content-Length": str(len(data)), "Connection": "close",
             **{k.replace("_", "-"): v for k, v in head.items()}}
    writer.write((f"{method} {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in lines.items() if v is not None) + "\r\n").encode() + data)
    got = await asyncio.wait_for(reader.read(), 5)
    writer.close()
    top, _, rest = got.partition(b"\r\n\r\n")
    return int(top.split()[1]), json.loads(rest) if rest else None


def call(name, **given):
    return {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": name, "arguments": given}}


def over_a_port(test):
    async def run():
        with at_work(), tempfile.TemporaryDirectory() as folder:
            Path(folder, "events.txt").write_text("".join(f"line {n} [HIT]\n" if n % 2 else f"line {n}\n" for n in range(900)))
            ds = new_ds()
            global tools_dir
            tools_dir = Path(folder)
            server = await mcp.start(ds, Path(folder), port=0)
            try:
                await test(ds, server.sockets[0].getsockname()[1])
            finally:
                server.close()
    asyncio.run(run())


def test_a_client_gets_in():
    async def it(ds, port):
        status, hello = await ask(port, {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
        assert status == 200 and hello["result"]["protocolVersion"] == "2025-03-26" and hello["id"] == 0
        assert (await ask(port, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2099-01-01"}}))[1][
            "result"]["protocolVersion"] == mcp.VERSIONS[0]
        assert await ask(port, {"jsonrpc": "2.0", "method": "notifications/initialized"}) == (202, None)
        tools = (await ask(port, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}))[1]["result"]["tools"]
        assert [t["name"] for t in tools] == ["run_command", "run_commands", "status", "say", "read_log", "faults", "switches"] and "/spawn bandit" in tools[0]["description"]
        assert (await ask(port, {"jsonrpc": "2.0", "id": 3, "method": "ping"}))[1]["result"] == {}
        assert (await ask(port, {"jsonrpc": "2.0", "id": 4, "method": "resources/list"}))[1]["error"]["code"] == -32601
    over_a_port(it)
    print("an assistant gets in and sees the seven tools: OK")


def test_no_command_is_out_of_step():
    """What the assistant is told is what the chat has: each command with its words. And no sentence of the server names a command
    that does not exist (until 24 December 2026 three told the player to type /learn)."""
    import ast
    import re
    from ds.world.commands import Commands, NOT_YET
    told, names = mcp.tool_list()[0]["description"], Commands.names()
    for name in names:
        method = getattr(Commands, "cmd_" + name)
        assert f"{method.usage} ({method.what})" in told and method.usage.startswith("/" + name), name
    # the words that open something of their own, by the code that reads them
    for name, words in {"mail": "open close test take", "shop": "open close more", "job": "list take abandon reset open close",
                        "recipes": "learn learned locked", "ammo": "what use", "challenges": "show done tier pin unpin personal",
                        "craft": "stop", "fish": "cast pull reel auto bait gut here stop spot rain", "tip": "off on skip reset all",
                        "camp": "put take ship fuel stations dig finds logs", "test": "off", "tp": "back start", "throw": "list use spear",
                        "build": "cost ranch claim piece furnish", "outpost": "new list land",
                        "mod": "list add remove", "horse": "buy call follow stay feed bags put take name mount dismount gait wear strip gear",
                        "gear": "off bag put take stats look glide launch"}.items():
        usage = set(re.findall(r"[a-z]+", getattr(Commands, "cmd_" + name).usage))
        assert set(words.split()) <= usage, (name, set(words.split()) - usage)
    wrong, known = [], {*names, *NOT_YET, "bug", "feedback"}            # the last two: the original game's own
    for file in (Path(mcp.__file__).parent / "world").glob("*.py"):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        notes = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                 and n.body and isinstance(n.body[0], ast.Expr)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in notes and " " in node.value:
                wrong += [(file.name, node.lineno, w) for w in re.findall(r"(?:^|[ (,;])/([a-z]{2,})\b(?![/.])", node.value) if w not in known]
    assert not wrong, wrong
    print(f"{len(names)} commands, the same in the chat and for an assistant: OK")


def test_the_tools():
    async def it(ds, port):
        async def use(name, **given):
            result = (await ask(port, call(name, **given)))[1]["result"]
            return result["isError"], result["content"][0]["text"]
        assert await use("run_command", command="/damage 30") == (False, "Health: 70 of 100") and ds.world.health.current == 70
        assert ds.panels.chat.lines[-1] == "[assistant] /damage 30: Health: 70 of 100"
        assert (await use("run_command", command="spawn deer"))[1].startswith("There is now 1 doe") and len(ds.world.things) == 1
        wrong, said = await use("status")
        assert not wrong and "health 70 of 100" in said and "8 m ahead" in said, said
        assert not (await use("say", text="hello"))[0] and ds.panels.chat.lines[-1] == "[assistant] hello"
        wrong, said = await use("read_log", lines=3, contains="[hit]")
        assert said.split("\n") == ["line 895 [HIT]", "line 897 [HIT]", "line 899 [HIT]"]
        assert len((await use("read_log", lines=9999))[1].split("\n")) == mcp.MOST_LINES
        wrong, said = await use("run_commands", commands=["/heal", "nonsense", "/money 5"])
        assert not wrong and said.split("\n")[0] == "/heal -> Health: 100 of 100" and "2 done, 1 refused; the log had 900 lines" in said, said
        assert (await use("run_command", command="/spawn nobody"))[0], "a refusal is marked as one"
        with open(tools_dir / "events.txt", "a") as f:
            f.write("12:00 ds.x: WARNING no room 5\n12:01 ds.x: WARNING no room 6\n12:02 ds.y: ERROR broken\n")
        assert (await use("faults"))[1].split("\n") == ["2 x  12:01 ds.x: WARNING no room 6", "1 x  12:02 ds.y: ERROR broken"]
        assert "no error" in (await use("faults"))[1] and "broken" in (await use("faults", all=True))[1]
        assert (await use("read_log", after=902))[1] == "12:02 ds.y: ERROR broken"
        os.environ["ALTA_GLIDER"] = "1"
        try:
            assert "ALTA_GLIDER=1: " in (await use("switches", contains="glider"))[1] and "ALTA_GLIDER_BITS not set" in (await use("switches", contains="glider"))[1]
        finally:
            del os.environ["ALTA_GLIDER"]
        for name, given in (("run_commands", {"commands": []}), ("run_commands", {"commands": [5]}), ("faults", {"all": 1}), ("run_command", {}), ("run_command", {"command": 5}), ("say", {"text": " ", "x": 1}), ("read_log", {"lines": True})):
            assert (await use(name, **given))[0], (name, given)
        assert (await ask(port, call("delete_everything")))[1]["error"]["code"] == -32602
        ds.world_ready = {}
        assert await use("run_command", command="/heal") == (True, "Nobody is in the world: start the game and choose Play, Community, Local.")
        assert "Nobody is in the world" in (await use("status"))[1]
    over_a_port(it)
    print("commands, status, chat and log work from outside: OK")


def test_who_is_turned_away():
    async def it(ds, port):
        heal = call("run_command", command="/damage 30")
        for want, more in ((403, dict(Host="evil.example")), (403, dict(Origin="https://evil.example")), (403, dict(Origin="null")),
                           (404, dict(path="/")), (405, dict(method="GET")), (405, dict(method="DELETE")),
                           (415, dict(Content_Type="text/plain")), (411, dict(Content_Length=None)), (413, dict(Content_Length="9999999"))):
            status, _ = await ask(port, heal, **more)
            assert status == want, (more, status)
        assert ds.world.health.current == 100
        assert (await ask(port, None, raw=b"{no json"))[1]["error"]["code"] == -32600
        assert (await ask(port, heal, Origin=f"http://localhost:{port}"))[0] == 200 and ds.world.health.current == 70
    over_a_port(it)
    print("web pages, other hosts and other formats are turned away: OK")


def test_one_connection_many_requests():
    async def it(ds, port):
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        body = json.dumps(call("run_command", command="/damage 10")).encode()
        one = f"POST /mcp HTTP/1.1\r\nHost: localhost:{port}\r\ncontent-type: application/json; charset=utf-8\r\ncontent-length: {len(body)}\r\n\r\n".encode() + body
        writer.write(one * 3)
        got = b""
        while got.count(b"HTTP/1.1 200") < 3 or not got.endswith(b"}"):
            got += await asyncio.wait_for(reader.read(65536), 5)
        assert ds.world.health.current == 70
        writer.close()
    over_a_port(it)
    print("one connection takes many requests: OK")


def test_switches():
    async def it():
        before = os.environ.get("ALTA_MCP")
        try:
            os.environ["ALTA_MCP"] = "0"
            assert mcp.port_from_env() is None and await mcp.start(None) is None
            os.environ["ALTA_MCP"] = "5120"
            assert mcp.port_from_env() == 5120
            os.environ["ALTA_MCP"] = "80"
            assert mcp.port_from_env() == mcp.PORT
            first = await mcp.start(None, port=0)
            assert first.sockets[0].getsockname()[0] == "127.0.0.1"
            logging.disable(logging.CRITICAL)
            assert await mcp.start(None, port=first.sockets[0].getsockname()[1]) is None      # taken: the server goes on
            logging.disable(logging.NOTSET)
            first.close()
        finally:
            os.environ.pop("ALTA_MCP", None) if before is None else os.environ.__setitem__("ALTA_MCP", before)
    asyncio.run(it())
    print("it can be switched off, and a taken port is no trouble: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR)
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("all direct connection tests passed")
