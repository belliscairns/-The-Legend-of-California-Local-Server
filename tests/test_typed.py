"""What is typed in the server's window (ds/typed.py): stop, initialize and the chat commands."""
import asyncio
import io
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ds import typed  # noqa: E402


def server(confirmed=True, ready=("a",)):
    calls = []
    return NS(ends_as="", world_ready=set(ready), calls=calls,
              keeper=NS(stopped="", checkpoint=lambda: calls.append("saved") or confirmed),
              commands=NS(run=lambda w, r: f"ran {w} [{r}]"))


ds = server()
assert typed.line(ds, "\n") == "" and typed.line(ds, "spawn wolf 2\n") == "ran spawn [wolf 2]" == typed.line(ds, "/spawn wolf 2")
assert "stops now" in typed.line(ds, "stop\n") and ds.ends_as == "stop" and ds.calls == ["saved"]
assert "already" in typed.line(ds, "initialize") and ds.ends_as == "stop"
ds = server()
assert "starts again" in typed.line(ds, "/Initialize") and ds.ends_as == "again"
ds = server(confirmed=False)
assert typed.line(ds, "stop").startswith("Not done") and ds.ends_as == "", "a save that fails must not end the server"
ds = server(ready=())
assert "once a game" in typed.line(ds, "spawn wolf") and "stops now" in typed.line(ds, "stop") and ds.calls == []


async def window():
    class Window(io.StringIO):
        def isatty(self):
            return True
    said, ds = [], server()
    assert typed.listen(ds, asyncio.get_running_loop(), said.append, io.StringIO("stop\n")) is None, "a pipe is not a window"
    typed.listen(ds, asyncio.get_running_loop(), said.append, Window("coords\nstop\n"))
    await asyncio.sleep(0.2)
    assert said[0] == "ran coords []" and "stops now" in said[1] and ds.ends_as == "stop", said


asyncio.run(window())


async def whole():
    """The real server ends by itself with the right code."""
    import tempfile
    from ds import play
    seen = []
    listen, typed.listen = typed.listen, lambda ds, loop, say: seen.append(ds) or loop.call_later(0.5, lambda: say(typed.line(ds, "init")))
    try:
        with tempfile.TemporaryDirectory() as t:
            code = await asyncio.wait_for(play.run(30, no_game=True, gateway=False, logs_root=Path(t) / "l", captures_root=Path(t) / "c"), 25)
    finally:
        typed.listen = listen
    assert code == typed.AGAIN and seen
if not __import__("tools.hidden_run", fromlist=["x"]).port_taken(7777):
    asyncio.run(whole())
print("typed OK")
