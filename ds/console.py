"""Plain-English console for the responder (ds.play).

The technical log lines still go to logs/<run>/events.txt in full. The console
shows one short sentence per milestone instead, from two sources:

- the server's own log lines (ds.server, ds.login, ds.sim, gateway), and
- the game's own log (client.log), read as it grows.

Each sentence is printed once for every game that connects. Problems (warnings and errors) are always shown.
Usage: see ds/play.py (FriendlyConsole, GameLogTail, status_line).
"""
from __future__ import annotations

import datetime as _dt
import logging
import os
import re
from pathlib import Path

from . import switches

# The calls the game makes to the server, by name.
CALLS = {
    "ServerBegunPlay": "The game has started play in the world",
    "ServerPlayerWorldReady": "The game says the world around the player has loaded",
    "ServerSetSpectatorLocation": "The game is sending its camera position",
    "ServerScriptSlashCommandExec": "The player typed a command in the chat box",
    "ServerShortTimeout": "The game asked for a short timeout (normal while it loads)",
}

# The actors the server creates in the game, by the short name the log uses.
SPAWNS = {"gamestate": "game state (the match's shared state)", "pc": "player controller (the player's connection in the world)"}

# (pattern on the server's log message, sentence). A sentence may use the
# pattern's groups as {0}, {1}... None means "say nothing".
SERVER_LINES: list[tuple[str, str | None]] = [
    (r"^\[M1\] handshake: InitialPacket", "The game is knocking on the door (first handshake packet)"),
    (r"^\[M1\] handshake: valid Response", "Handshake done: the game and the server are connected"),
    (r"^\[M1\] handshake: repeated Response", None),
    (r"^\[M1\] the connection before it", "The game that was connected before is gone; the new one takes its place"),
    (r"^\[M1\] the game has left", "The game has left. The server is ready for the next join"),
    (r"^\[M1\] packet framing: AESGCM marker byte absent", "The game is talking in plain text, as asked"),
    (r"^\[M1\] packet framing: AESGCM marker byte present", "The game wants encryption, which this server cannot do"),
    (r"^\[M2\] Hello from", "The game said hello"),
    (r"^\[M2\] -> EncryptionAck", None),
    (r"^\[M2\] Hello OK", None),
    (r"^\[M2\] Hello incompatible", "The game's version does not match; it was asked to upgrade"),
    (r"^\[M2\] Login from", "Login accepted: telling the game to load the California map"),
    (r"^\[M2\] login_request", "The login service accepted the game's login request"),
    (r"^\[M3\] Join from .* -> JOINED: health (\d+) of (\d+)", "The game joined: the player is in the world with {0} of {1} health"),
    (r"^\[M1\] nothing heard from the game for (\d+) s", "The game has not answered for {0} seconds: it has probably crashed or was closed"),
    (r"^\[BAG\] backpack is entity \d+; (.*)", "In the backpack: {0}"),
    (r"^\[SAVE\] (nobody|the player is|saving is|saving works) (.*)", "Saving: {0} {1}"),
    (r"^\[PANEL\] (\w+ opened|closed)\b", "The player's window: {0}"),
    (r"^\[CHAT\] the player opened the chat", "The player opened the chat box"),
    (r"^\[HEALTH\] (-\d.*)", "The player was hurt: {0}"),
    (r"^\[HEALTH\] back to", "The player has full health again"),
    (r"^\[M4\] -> spawn (\S+)", "@spawn"),
    (r"^\[M4\] client began play: .*\((matches Alta\.adic)\)", "The game began play (its data files match the server's)"),
    (r"^\[M4\] client began play: .*\(UNEXPECTED\)", "The game began play, but its data files do not match the server's"),
    (r"^\[M5\] -> ClientSendGameParams .*world seed (\d+)", "Sent the world settings (world seed {0}); the game now builds the land"),
    (r"^\[M5\] points of interest limited", None),
    (r"^\[M5\] -> spawn location ([-\d]+),([-\d]+),([-\d]+)", "Moved the game's camera to {0}, {1}, {2}"),
    (r"^\[M6\] world ready -> .*entities: player body (\d+) .*?(controller (\d+))?(, synced)?$",
     "The world is ready: the server is now sending world updates with the player's body"),
    (r"^\[M6\] -> first channel-3 world state", "First world update sent"),
    (r"^\[M6\] client channel-3 data started", "The game has started sending its player input"),
    (r"^\[M4\] client call on channel \d+: (\w+)", "@call"),
    (r"^\[M4\] loaded Alta\.adic: (\d+)", "Loaded the game's name list ({0} names)"),
    (r"^\[M4\] seated", None),
    (r"^\[M4\] player \d+ died", "The player died"),
    # Every single thing that comes and goes: only in events.txt, it filled the window (the owner, 29 December 2026).
    (r"^\[WORLD\] [+-] \S+ \(entity \d+\)", None),
    (r"^\[WORLD\] the game has been told that entity \d+", None),
    (r"^\[WORLD\] the message of frame", None),
    (r"^\[UNKNOWN\] (?:\d+ times now: )?(.*)",
     "The game sent something the server cannot read yet: {0}. It is saved, and the server goes on"),
    (r"^\[ERROR\] (?:\d+ times now: )?(.*)", "The server had an {0}. It is saved, and the server goes on"),
    (r"^ws-proto gateway on", "Gateway (server list service) is up"),
    (r"^client connected on", "The game connected to the gateway"),
    (r"^login authority up", None),
    # Technical start-up lines: nothing to say.
    (r"^(active DS on|handshake framing|packet framing|wire log|advertising server|\[M1\] ids|"
     r"\[M3\] EntitySync baseline|bunch on channel|control msg|non-handshake packet|"
     r"stray handshake|recv |gateway auth|\[M4\] sim loop|\[M4\] tick)", None),
]

# (pattern on a client.log line, sentence) for the game's side.
GAME_LINES: list[tuple[str, str]] = [
    (r"LogNet: Browse: (\S+)", "Game: connecting to the server"),
    (r"LogNet: Welcomed by server", "Game: the server welcomed us"),
    (r"LogLoad: LoadMap: .*AltaCalifornia", "Game: loading the California map"),
    (r"TravelCompleted|LogLoad: Took [\d.]+ seconds to LoadMap.*AltaCalifornia", "Game: the map has loaded"),
    (r"Created voxel runtime", "Game: the terrain system has started"),
    (r"Initial Connect Diagnostics: Sent '(\d+)' packets .* no packets received yet",
     "Game: it sent {0} packets and heard nothing back yet"),
    (r"UNetConnection::Tick: Connection TIMED OUT", "Game: the connection timed out"),
    (r"LogNet: NetworkFailure: (\w+)", "Game: network failure ({0})"),
    (r"LogNet: UNetConnection::Close", "Game: it closed the connection"),
    (r"LogWindows: Error: |Fatal error|=== Critical error ===", "Game: it crashed (see client.log)"),
    (r"LogExit: Exiting", "Game: it is shutting down"),
]


def now() -> str:
    return _dt.datetime.now().strftime("%H:%M:%S")


def say(text: str) -> None:
    print(f"{now()}  {text}", flush=True)


def describe_server(message: str) -> str | None:
    """The sentence for one server log message, '' to stay quiet, None if unknown."""
    for pattern, text in SERVER_LINES:
        m = re.search(pattern, message)
        if not m:
            continue
        if text is None:
            return ""
        if text == "@spawn":
            name = m.group(1).split("@")[0].lower()
            return "Sent the game its " + SPAWNS.get(name, name)
        if text == "@call":
            name = m.group(1)
            return CALLS.get(name, f"The game called the server: {name}")
        return text.format(*[g or "" for g in m.groups()])
    return None


def shorten(text: str, limit: int = 140) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


class FriendlyConsole(logging.Handler):
    """Print each known milestone once per join, in plain words. Problems are always printed.
    Lines it does not know are left to events.txt."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self._said: set[str] = set()
        self._keys = ""                       # the keys and the walking of the last input line

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = record.getMessage()
            if message.startswith("[INPUT] decoded: "):
                # The game's input, decoded (ds/world/input_decode.py): every change is shown, not just once. Lines in
                # which only the view turned stay in the log (ALTA_CONSOLE_LOOK=1 shows them too).
                keys = re.sub(r"^frame \d+, |, look .*$", "", message[len("[INPUT] decoded: "):])
                if keys != self._keys or switches.on("ALTA_CONSOLE_LOOK"):
                    self._keys = keys
                    say("(decoded) game input: " + message[len("[INPUT] decoded: "):])
                return
            if message.startswith("[CLICK] "):
                say("(decoded) click in the game: " + message[len("[CLICK] "):])
                return
            if message.startswith("[M1] handshake: valid Response"):
                self._said.clear()               # a new join: tell its steps again
            text = describe_server(message)
            if record.levelno >= logging.WARNING and not text:
                text = "Problem: " + shorten(re.sub(r"^\[\w+\]\s*", "", message))
            if text and (text not in self._said or message.startswith("[SAVE]")):      # whether it is saved: every time
                self._said.add(text)
                say(text)
        except Exception:  # noqa: BLE001 - the console must never stop the server
            pass


class GameLogTail:
    """Read the game's client.log as it grows and print its milestones once each per join."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._pos = 0
        self._partial = ""
        self._said: set[str] = set()

    def poll(self) -> None:
        try:
            if not self.path.is_file():
                return
            with self.path.open(encoding="utf-8", errors="replace") as f:
                f.seek(self._pos)
                chunk = f.read()
                self._pos = f.tell()
        except OSError:
            return
        lines = (self._partial + chunk).split("\n")
        self._partial = lines.pop()
        for line in lines:
            if re.search(r"LogNet: Browse: [\d.]+:\d+", line):
                self._said.clear()               # the game starts a new join: tell its steps again
            for pattern, text in GAME_LINES:
                m = re.search(pattern, line)
                if m:
                    sentence = text.format(*[g or "" for g in m.groups()])
                    if sentence not in self._said:
                        self._said.add(sentence)
                        say(sentence)
                    break


def status_line(ds, elapsed: float) -> str:
    """One plain line on where the run is, for the regular update."""
    minutes, seconds = divmod(int(elapsed), 60)
    if ds.joins and not ds.hs_done:
        where = "The game has left; ready for the next join"
    elif ds.begun_play is not None:
        where = "The game is in the world"
    elif ds.calls_seen:
        where = "The game has joined and is loading"
    elif any(s.state == "joined" for s in ds.sessions.values()):
        where = "The game has joined"
    elif ds.sessions:
        where = "The game is connected and logging in"
    elif ds.rx:
        where = "The game is trying to connect"
    else:
        where = "Waiting for the game"
    parts = [where]
    if ds.heartbeats_sent:
        parts.append(f"{ds.heartbeats_sent:,} world updates sent")
    tracker = ds.input_tracker                   # of the present game, or of the one that just left
    if tracker is not None:
        parts.append(f"{tracker.decoded + tracker.partly + tracker.failed:,} input messages from the game")
        text = f"{tracker.decoded:,} decoded, input frame {tracker.last_frame}"
        if tracker.partly:
            text += f", {tracker.partly:,} decoded in part"
        if tracker.failed:
            text += f", {tracker.failed:,} did not decode"
        parts.append(text)
    parts.append("no errors" if not ds.errors else f"{ds.errors} errors (see events.txt)")
    return f"--- {minutes}:{seconds:02d}  " + "; ".join(parts) + "."
