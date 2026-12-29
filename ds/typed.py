"""What the owner types in the server's own window: every chat command, with or without the slash, and two that are about
the server itself. The chat box and the direct connection (ds/mcp.py) have both as well.

  stop         saves, puts the game back at its menu, saves the world and ends the server
  initialize   the same, and then the server starts again from nothing in the same window: new code, new settings, the
               saved character. The start file (run_server.bat) starts it again when it ends with AGAIN."""
from __future__ import annotations

import logging
import sys
import threading

log = logging.getLogger("ds.typed")

AGAIN = 75                                               # the program's exit code that asks the start file for another start
OWN = {"stop": "stop", "exit": "stop", "quit": "stop", "initialize": "again", "init": "again", "restart": "again"}


def ask(ds, how: str) -> str:
    """The server ends soon: `how` is "stop" or "again". -> the sentence for who asked. Refused (RuntimeError) while the
    player cannot be saved: then nothing ends."""
    if getattr(ds, "ends_as", ""):
        return "The server is ending already."
    keeper = getattr(ds, "keeper", None)
    if keeper is not None and getattr(ds, "world_ready", None) and not keeper.checkpoint():
        raise RuntimeError("the save is not confirmed, so the server goes on. Look at the log; Ctrl+C ends it anyway")
    ds.ends_as = how
    log.info("[STOP] the server %s", "ends: asked for" if how == "stop" else "starts again: asked for")
    saved = "Saved. " if keeper is not None and not keeper.stopped else "Saving is off in this run. "
    return saved + ("The server stops now." if how == "stop" else
                    "The server starts again now. Join again in a moment: Play, Community, Local.")


def line(ds, text: str) -> str:
    """One typed line -> the answer; "" for an empty one."""
    word, _, rest = text.strip().lstrip("/!").partition(" ")
    if not word:
        return ""
    if word.lower() in OWN:
        try:
            return ask(ds, OWN[word.lower()])
        except RuntimeError as ex:
            return f"Not done: {ex}"
    if word.lower() == "help":
        first = "stop: save and end the server. initialize: save and start the server again. "
    else:
        first = ""
    commands = getattr(ds, "commands", None)
    if commands is None or not getattr(ds, "world_ready", None):
        return first + "The other commands work once a game is in the world."
    return first + commands.run(word, rest)


def listen(ds, loop, say=print, source=None) -> threading.Thread | None:
    """Reads the window's lines in a thread of its own and answers them in the server's loop. None when nobody can type."""
    source = source or sys.stdin
    try:
        if source is None or not source.isatty():
            return None
    except (OSError, ValueError):
        return None

    def told(text: str) -> None:
        try:
            said = line(ds, text)
        except Exception as ex:  # noqa: BLE001 - a typed line must not end the server
            log.exception("[TYPED] a typed line failed")
            said = f"That failed ({type(ex).__name__}); the log has the details."
        if said:
            say(said)

    def read() -> None:
        try:
            for text in iter(source.readline, ""):
                loop.call_soon_threadsafe(told, text)
        except (OSError, RuntimeError, ValueError, KeyboardInterrupt):
            pass                                         # the window or the server is gone
    thread = threading.Thread(target=read, name="typed lines", daemon=True)
    thread.start()
    return thread
