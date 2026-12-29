"""Starting over: a new character in the same world, or a new world for the same character, and back (25 December 2026,
swarm 13 worker 15). Asked for with /startover (more_commands.py), done at the NEXT start of the server.

Why not at once: some thirty parts of a join hold a piece of the character (tips, challenges, the backpack, the horses, ...), and a
new one of each is made only when the server starts. A half emptied game would save the old things again.

The saved game (persistence.py) keeps all of it in one file, so there is nothing to lose between two files:
    "start_over": "character" | "world" | "character back" | "world back"      what was asked for; gone when it is done
    "aside": {"character": {...}, "world": {...}}                               the ones that were put aside, whole
Before the file is changed it is copied to <name>.before-start-over (…2, …3): that copy is never deleted by the server.

The CHARACTER is "players"/"1" and "progression" (what they have, know and have done, and where they are). The WORLD is "world" and
"local_world" (camp, chests, boxes, fires, used-up trees, shops, the time of day). Whoever begins anew comes in at the start place,
with what the start file gives a new player. A world that is new has the same map: the same seed (ALTA_WORLD_SEED).

READ: the game can begin a new character in the same world and wipe a world; how it shows that was not looked at. OURS: the rest."""
from __future__ import annotations

import json
import logging
import os
import shutil

log = logging.getLogger("ds.save")

MARK, ASIDE, COPY = "start_over", "aside", ".before-start-over"
KINDS = ("character", "world")
EMPTY = {"version": 1, "parts": {}}
# What an older file may still have among the character's parts although it is the world's (progress_save.ProgressKeeper.fallback)
WORLDS_OWN = ("gathering_sites", "stations", "storage", "harvest")


def _take_out(data: dict, kind: str) -> dict:
    """The one that is played now, out of `data`."""
    if kind == "character":
        players = dict(data.get("players") or {})
        out = {"player": players.pop("1", None), "progression": data.get("progression")}
        data["players"], data["progression"] = players, json.loads(json.dumps(EMPTY))      # not left out: an old progression.json would be read
        return out
    out = {"world": data.get("world"), "local_world": data.get("local_world")}
    data["world"], data["local_world"] = json.loads(json.dumps(EMPTY)), {}
    parts = (data.get("progression") or {}).get("parts")
    if isinstance(parts, dict):
        for name in WORLDS_OWN:
            if name in parts:                            # an old file: else the new world would begin with it
                out.setdefault("older", {})[name] = parts.pop(name)
    return out


def _put_in(data: dict, kind: str, what: dict) -> None:
    if kind == "character":
        if what.get("player") is not None:
            data["players"] = {**(data.get("players") or {}), "1": what["player"]}
        if what.get("progression") is not None:
            data["progression"] = what["progression"]
        return
    for name in ("world", "local_world"):
        if what.get(name) is not None:
            data[name] = what[name]
    world = data["world"].setdefault("parts", {})
    for name, value in (what.get("older") or {}).items():
        world.setdefault(name, value)


def changed(data: dict) -> dict | None:
    """The data as they are after what was asked for; None: nothing was, or it cannot be done. `data` itself stays."""
    kind, _, back = str(data.get(MARK) or "").partition(" ")
    if kind not in KINDS or back not in ("", "back"):
        return None
    new = json.loads(json.dumps(data))
    new.pop(MARK)
    aside = new.setdefault(ASIDE, {})
    old = aside.get(kind)
    if back and not old:
        return None
    aside[kind] = _take_out(new, kind)                   # back: the two change places, so nothing is ever thrown away
    if back:
        _put_in(new, kind, old)
    return new


def at_start(path: str, number: int, data: dict) -> tuple[int, dict]:
    """HOOK, persistence.Keeper.__init__, after the file was read. The new file is on the disk before anything goes by it.
    -> (number of the save, the data)."""
    if not data.get(MARK):
        return number, data
    new = changed(data)
    if new is None:
        log.warning("[SAVE] starting over: %r cannot be done, everything stays as it was", data[MARK])
        data.pop(MARK)
        return number, data
    from . import persistence
    try:
        n, copy = 1, path + COPY
        while os.path.exists(copy):
            n, copy = n + 1, f"{path}{COPY}{n + 1}"
        names = [name for name in (path, path + ".new") if os.path.exists(name)]
        shutil.copyfile(next((name for name in names if persistence._number(name) == number), names[0]), copy)
        persistence.write(number + 1, json.dumps(new, separators=(",", ":")).encode(), path)
    except Exception as ex:  # noqa: BLE001 - then the game goes on as it was, and it is tried at the next start
        log.error("[SAVE] starting over did not work, everything stays as it was: %s: %s", type(ex).__name__, ex)
        return number, data
    log.warning("[SAVE] STARTED OVER (%s). What was played until now is put aside in the same file; the file as it was lies there as %s",
                data[MARK], os.path.basename(copy))
    return number + 1, new


def ask(keeper, rest: str) -> str:
    """/startover ... -> the answer."""
    words, data = rest.lower().split(), keeper.data
    aside = data.get(ASIDE) or {}
    if not words:
        waits = f"\nAt the next start of the server: {data[MARK]}. /startover off calls it off." if data.get(MARK) else ""
        return ("/startover character yes: a new character, the camp and the chests stay. /startover world yes: a new world, you keep "
                "everything you carry and know. /startover character back yes (or world back yes): the one before again. Put aside now: "
                + (", ".join(kind for kind in KINDS if aside.get(kind)) or "nothing") + "." + waits)
    if words == ["off"]:
        if not data.pop(MARK, None):
            return "Nothing was asked for."
        return "Called off: everything stays as it is." if keeper.checkpoint() else "Called off, but the save is not confirmed: see the log."
    sure = words[-1] == "yes"
    what = " ".join(words[:-1] if sure else words)
    kind, _, back = what.partition(" ")
    if kind not in KINDS or back not in ("", "back"):
        raise ValueError("say /startover character yes, or /startover world yes; /startover alone explains it")
    if back and not aside.get(kind):
        raise ValueError(f"no {kind} is put aside")
    if not sure:
        return (f"Sure? {'The ' + kind + ' of before comes back and this one is put aside' if back else 'This ' + kind + ' is put aside and a new one begins'}"
                + (f". The {kind} you put aside before is then only in the copy of the file" if aside.get(kind) and not back else "")
                + f". Say /startover {what} yes.")
    before = data.get(MARK)
    data[MARK] = what
    if not keeper.checkpoint():
        data.pop(MARK) if before is None else data.update({MARK: before})
        raise ValueError("the save is not confirmed, nothing was changed; see the server's log")
    return f"Done at the next start of the server: {what}. Until then you play on as you are. /startover off calls it off."
