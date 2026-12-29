"""Saving progression: the tips, challenges, jobs, rewards, mail and company tier come back as the player left them.

For a live player, the character keeper commits these parts in the same atomic file as the backpack.
The separate file described below is used for standalone tools and importing older saves.

The game itself keeps this kind of thing: DR_TutorialTips has a "Save to Persistence State" that saves CompletedTips
(READ: DR_TutorialTips RootScript state 12), and DR_Component_ChallengeManager has one too (READ: state 9). So the
progression a player earns is meant to last between visits, just as the backpack and health do in persistence.py.

This keeper is a small register. Each progression module (tutorial, challenges, jobs, rewards, mail, tiers) calls
add(name, dump_function, load_function) once; then the lead calls load() when the game joins and save() at the usual
save moments (and after a tier or a reward). The parts are written into one JSON file that sits BESIDE the saved game,
in the same data/ folder, under its own name (progression.json). That folder is never in Git (root .gitignore line
`alta-local-server/data/`), so no progression record is ever committed.

Safety is persistence.py's, reused rather than copied: the bytes are written to a .part file, fsync'd, then put in
place atomically; a check number guards them; a damaged file is put aside and treated as empty; and a file written by a
newer server (a higher form number here) is left untouched and nothing is loaded, so a newer save is never clobbered by
this older one. A part that will not dump, or will not load, is logged and skipped: one broken part never stops the
others and never stops the save. A part left in the file by a module that is not registered this time is kept, not
dropped, so turning a switch off for one run does not throw its progress away.

  ALTA_SAVE   the same switch persistence.py uses. Off without it: from_env returns None and nothing here runs or is
              written. On (1/on/yes/true): the file is data/progression.json. ALTA_SAVE=<file>: beside that file.

VERSION and the file's shape are OURS (the progression swarm of 23 December 2026). Nothing here is sent to the game."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from . import persistence
from .. import switches

log = logging.getLogger("ds.progress")

NAME = "progression.json"                                # beside the saved game, in the same (never-in-Git) data/ folder
VERSION = 1                                              # of this file's form (OURS); a file from a newer server is left alone


class ProgressKeeper:
    """A register of named progression parts, saved together in one small file. Nothing here may raise into server.py:
    load() and save() swallow their own trouble so the player and the rest of the save come first."""

    def __init__(self, path, owner=None, key: str = "progression", fallback: str | None = None) -> None:
        """`key`: under which name of the owner's file these parts lie ("progression": the character's; "world": the
        world's, persistence.Keeper.world_parts). `fallback`: the key of another register in the same file where a part
        of this one may still lie, from a file written before the part moved here (world start split, 23 December 2026)."""
        self.path = os.fspath(path)
        self.owner = owner
        self.key, self.fallback = key, fallback
        self.failed_loads = set()
        self.failed_dumps = set()                        # parts whose dump raised at the last save: their last value stays
        self._parts: dict[str, tuple] = {}               # name -> (dump_function, load_function)
        self._stored: dict = {}                          # name -> its last value; parts not registered this run stay here too
        self.number = 0                                  # of the last save, for persistence.write's header
        self.stopped = ""                                # why nothing is saved this run (a newer file); "" means on

    def add(self, name: str, dump_function, load_function) -> None:
        """Register a part. dump_function() -> a JSON-able value; load_function(value) puts it back. Call before load(),
        or after it and then load_part(name)."""
        self._parts[name] = (dump_function, load_function)

    def drop(self, name: str) -> None:
        """The part's object is gone (it belonged to a join that is over). Its last value stays, in here and in the file."""
        self._parts.pop(name, None)

    def _from_fallback(self, name: str) -> None:
        """A registered part that this register has no value for may still lie in the other register of the same file."""
        if name in self._stored or not self.fallback or self.owner is None:
            return
        other = getattr(self.owner, "data", {}).get(self.fallback)
        parts = other.get("parts") if isinstance(other, dict) else None
        if isinstance(parts, dict) and name in parts:
            self._stored[name] = json.loads(json.dumps(parts[name]))
            log.info("[PROGRESS] %r is read from %r of an older file; from the next save on it lies under %r",
                     name, self.fallback, self.key)

    def _load_one(self, name: str) -> bool:
        self._from_fallback(name)
        if name not in self._parts or name not in self._stored:
            return False
        try:
            self._parts[name][1](self._stored[name])
        except Exception as ex:  # noqa: BLE001 - one part that will not load must not stop the others; it stays in the file
            self.failed_loads.add(name)
            log.warning("[PROGRESS] %r was not restored, it stays in the file for next time: %s: %s",
                        name, type(ex).__name__, ex)
            return False
        self.failed_loads.discard(name)                  # a new object under the same name took what was stored
        return True

    def load_part(self, name: str) -> bool:
        """One part again, from what was read or last noted: for an object that is made anew at every join and holds a
        piece of what this register keeps. Nothing happens when there is no value for it. -> it was restored."""
        if self.stopped:
            return False
        return self._load_one(name)

    def stop(self, why: str) -> None:
        self.stopped = self.stopped or why
        if self.owner is not None:
            self.owner.stop(why)
        log.error("[PROGRESS] nothing is saved in this run: %s. The file stays as it is: %s", why, self.path)

    def load(self) -> list:
        """Restore every registered part present in the file. -> the names restored. [] when there is no file, the file is
        damaged (put aside, treated as empty), or it is from a newer server (left untouched)."""
        try:
            if self.owner is not None and self.key in self.owner.data:
                found = self.owner.number, self.owner.data[self.key]
            elif self.owner is not None and self.key != "progression":
                found = self.owner.number, {}            # the file beside the saved game is the character's, never this one's
            else:
                found = persistence.load(self.path)
        except persistence.Newer as ex:
            self.stop(f"a newer server wrote the file ({ex})")
            return []
        except Exception as ex:  # noqa: BLE001 - a file is there and cannot be read: rather load nothing than lose it
            self.stop(f"the file cannot be read ({type(ex).__name__}: {ex})")
            return []
        if found is None:
            return []
        number, data = found
        if not isinstance(data, dict):
            log.warning("[PROGRESS] the file holds no object, nothing is restored: %s", self.path)
            return []
        if data.get("version", VERSION) > VERSION:
            self.stop(f"the file is form {data.get('version')}, this server knows {VERSION}")
            return []
        self.number = number
        stored = data.get("parts")
        self._stored = json.loads(json.dumps(stored)) if isinstance(stored, dict) else {}
        restored = [name for name in list(self._parts) if self._load_one(name)]
        if restored:
            log.info("[PROGRESS] progression is back: %s", ", ".join(sorted(restored)))
        return restored

    def snapshot(self) -> dict:
        """Collect all active parts on the game thread, retaining disabled modules' data."""
        if self.stopped:
            raise RuntimeError(self.stopped)
        for name, (dump_function, _load) in self._parts.items():
            if name in self.failed_loads:
                continue
            try:
                value = dump_function()
                json.dumps(value)                        # must stand on its own as JSON, or this part keeps its last value
            except Exception as ex:  # noqa: BLE001 - one part that will not dump must not stop the save or the other parts
                # Until the review of 23 December 2026 the character's register raised here, and the Keeper then stopped
                # ALL saving of the run: one broken part cost the backpack, the place and every other part (MEASURED).
                # Now the part keeps its last value and everything else is saved. Said loudly once, then quietly.
                said = log.debug if name in self.failed_dumps else log.error
                self.failed_dumps.add(name)
                said("[PROGRESS] %r was NOT saved this time, its last value stays in the file; everything else is saved: "
                     "%s: %s", name, type(ex).__name__, ex)
                continue
            self.failed_dumps.discard(name)
            self._stored[name] = value
        return {"version": VERSION, "parts": self._stored}

    def save(self) -> None:
        if self.stopped:
            return
        if self.owner is not None:
            # Reward handlers can call us in the middle of changing the inventory.
            # Wait for the end of this world step before snapshotting either half.
            if self.owner.progress is self or getattr(self.owner, "world_parts", None) is self:
                self.owner.requested = True
            return
        state = self.snapshot()
        self.number += 1
        body = json.dumps(state, separators=(",", ":")).encode()
        persistence.write(self.number, body, self.path)


def _save_path() -> Path | None:
    """The saved game's file, read from ALTA_SAVE exactly as persistence.from_env does; None when saving is off.
    (persistence.py offers no path-only helper, so the three-line switch is read here rather than importing one.)"""
    text = switches.text("ALTA_SAVE").strip().strip('"').strip()
    if text.lower() in ("", "0", "off", "no", "false"):
        return None
    return persistence.FILE if text.lower() in ("1", "on", "yes", "true") else Path(text)


def from_env(server=None) -> ProgressKeeper | None:
    """None without ALTA_SAVE. The file sits beside the saved game, under its own name."""
    save = _save_path()
    if save is None:
        return None
    owner = getattr(server, "keeper", None)
    if isinstance(owner, persistence.Keeper):
        if owner.stopped:
            return None
        keeper = ProgressKeeper(Path(save).with_name(NAME), owner)
        owner.progress = keeper
        log.info("[PROGRESS] saving with the player in %s", owner.path)
        return keeper
    keeper = ProgressKeeper(Path(save).with_name(NAME))
    log.info("[PROGRESS] progression is saved to %s", keeper.path)
    return keeper


# --- "everything saves" (world start split, step 5): who registers where ------------------------------------------------
def world_register(server) -> ProgressKeeper | None:
    """The register of what is the WORLD's (persistence.Keeper.world_parts). None without a saved game, or when it saves
    nothing in this run: then a part keeps the path it had before."""
    parts = getattr(getattr(server, "keeper", None), "world_parts", None)
    return None if parts is None or parts.stopped else parts


def character_register(server) -> ProgressKeeper | None:
    """The register of what is the CHARACTER's, for this join: the one progression.py or gameplay.py made; else, with a
    saved game, one is made here and read, so that a part of the player is saved also when neither of the two is on.
    Call it only after gameplay.from_env ran (it makes its own when it finds none on the server). None: nothing is saved."""
    for name in ("progression", "gameplay"):
        keeper = getattr(getattr(server, name, None), "keeper", None)
        if keeper is not None and hasattr(keeper, "add"):
            return keeper
    owner = getattr(server, "keeper", None)
    if not isinstance(owner, persistence.Keeper) or owner.stopped:
        return None
    if owner.progress is None:
        made = ProgressKeeper(Path(owner.path).with_name(NAME), owner)
        made.load()
        if made.stopped:
            return None
        owner.progress = made
    return owner.progress


def keep(register, name: str, dump_function, load_function) -> bool:
    """Register a part whose object was made at this join, and give it what the register holds for it. Never raises.
    -> it is registered (False: no register, so nothing of it is saved)."""
    if register is None:
        return False

    def dump_or_last():
        """The character's register stops ALL saving of the run when one of its dumps raises (snapshot, on purpose for the
        parts that pay out: all of it or none of it). A part that is kept through here must never be that one: when its
        dump fails, its last value stays and the rest is saved."""
        try:
            value = dump_function()
            json.dumps(value)
            return value
        except Exception as ex:  # noqa: BLE001 - one part must not stop the others or the player's own save
            log.warning("[PROGRESS] %r was not saved this time, its last value stays: %s: %s", name, type(ex).__name__, ex)
            return register._stored.get(name)
    try:
        register.add(name, dump_or_last, load_function)
        register.load_part(name)
        return True
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[PROGRESS] %r is not saved in this join: %s: %s", name, type(ex).__name__, ex)
        return False


def moved(character, world, name: str) -> None:
    """A part that was the character's in an older file and that the world's register has taken: the character's register
    lets go of it, so that the file does not carry it twice. Not when the world's could not read it: then it stays."""
    if character is None or world is None or character is world:
        return
    if name in world._stored and name not in world.failed_loads and name not in character._parts:
        character._stored.pop(name, None)
