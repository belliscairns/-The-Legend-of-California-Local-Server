"""Saving: the player comes back as they left. Kept in one file: progression, the place, the backpack with its slots and locks, the
weapons with their rounds, the health, the money, and the way they walked (for waking up, respawn.py).

  ALTA_SAVE=1          on, the file is data/saved_game.json (never in Git). ALTA_SAVE=<file> takes another one. Off without it:
                       then nothing here runs and every byte to the game is as before
  ALTA_SAVE_PLACE=start   everything is kept, but they come in at the start and not where they left

To begin anew: /startover (start_over.py), or stop the server and delete the file. ALTA_BAG, ALTA_WEAPON and ALTA_MONEY are only for somebody who is not in it.
Saved when the game leaves, every 10 seconds, and when the server ends: with Ctrl+C or by closing its window. No name, no
account and no address is written. Only ds/play.py switches it on: a tool that makes a server of its own never saves.

With ALTA_SAVE_WORLD=1 the camp, containers and dropped loot return in place. Otherwise placed items are refunded.
Materials for unfinished crafting are returned to the backpack in either mode.
Whoever leaves while bleeding out or dead has died: they come back with full health where they would have woken up.

Since 23 December 2026 the file has a part of the WORLD beside the player's: "world": {"version", "parts": {...}}, a register
of its own (Keeper.world_parts, a progress_save.ProgressKeeper with the key "world"). What is the world's and not the
character's registers there: the world's age ("time"), used-up trees and rocks ("gathering_sites"). It is noted fresh at
every save, also when the player's part is the older copy of a game that fell quiet. A file from before that is read as it
is, and once copied to <name>.before-world-split before the first save of the new form.

Two kinds of version number stand in the file, on purpose: "alta-world" (VERSION here) is the form of the whole file, checked before
anything is read; "version" in "world" and in "progression" (progress_save.VERSION) is the form of that register alone, so that one of
the two can change its form and the rest stays readable. A higher number than this server knows stops the saving in each of them.

What is wrong here must not keep the player out or cost what is in the file: a file that is damaged is put aside and the one
before it is taken; one that cannot be read, or things that cannot be given back, end the saving for this run and leave the file
alone. The form of the file is that of the design of 22 December 2026 (living-world-design-2026-12-22, agent 18), whose module for
the whole world can read it later."""
from __future__ import annotations

import json
import logging
import math
import os
import shutil
import stat
import threading
import time
import zlib
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.save")

FILE = Path(__file__).resolve().parents[2] / "data" / "saved_game.json"
VERSION, PLAYER = 1, "1"                                 # of the file's form; the one player there is
EVERY = 10.0                                             # seconds of the world from one save to the next
QUIET = 1.0                                              # so long nothing from the game: it may have crashed. They are noted as they are now,
SILENT = 5.0                                             # and after this long that is what counts: no bandit hurts a player who is gone
STILL = 0.5                                              # the game reports the body unchanged for so long: its exact place is known
NEAR = 50.0                                              # and that place is good until they are this far from it, units
EYES = 150.0                                             # so far off the height can be while they crouch or change the view (body_report.py)
ROUGH = 1.0                                              # OURS, only with the ground to the metre (ALTA_FINE_GROUND): so far under its height a body still
#                                                          stands on it. The two are 0.03 apart at the middle, now over, now under (MEASURED, ground_check.py)
LIFT = 5.0                                               # above the map when the height under a moving player cannot be right (respawn.LIFT)
TRIES, WAIT = 10, 0.05                                   # a virus scanner or a backup may hold the file for a moment;
TRIES_AT_START, AGAIN, AT_THE_END = 200, 1.0, 3.0        # at the start 10 s; a save that failed is tried again every second, and so long at the end
FAR = 1e7                                                # no place in the world is so far out, units
BEFORE_SPLIT = ".before-world-split"                     # the copy of a file that has no world part yet; never deleted


class Damaged(ValueError):
    """The file is not as it was written."""


class Newer(ValueError):
    """A newer server wrote it."""


# --- the file: a line {"alta-world": version, "save": its number, "bytes": length, "check": crc32}, then the data as JSON ------
def _check(version, number, body: bytes) -> int:
    return zlib.crc32(body, zlib.crc32(f"{version}/{number}/".encode()))


def _again(do, *what, tries: int = 0):
    """Windows says "in use" for a moment after somebody looked at the file."""
    tries = tries or TRIES
    for n in range(tries):
        try:
            return do(*what)
        except PermissionError:
            if n == tries - 1:
                raise
            time.sleep(WAIT)


def _take_place(name: str, of: str) -> None:
    if os.path.exists(of) and not os.access(of, os.W_OK):
        os.chmod(of, stat.S_IREAD | stat.S_IWRITE)       # marked read-only: Windows would not let it go
    os.replace(name, of)


def write(number: int, body: bytes, path) -> None:
    """Written as .part; complete on the disk it becomes .new, and from here on it is saved (load takes the newest). Then the
    file makes room for it and stays as .before."""
    path = os.fspath(path)
    head = {"alta-world": VERSION, "save": number, "bytes": len(body), "check": _check(VERSION, number, body)}
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with _again(open, path + ".part", "wb") as f:
        f.write(json.dumps(head).encode() + b"\n" + body)
        f.flush()
        os.fsync(f.fileno())
    _again(_take_place, path + ".part", path + ".new")
    try:
        if os.path.exists(path):
            _again(_take_place, path, path + ".before")
        _again(_take_place, path + ".new", path)
    except PermissionError as ex:                        # somebody has the file open. The next save puts it right
        log.debug("[SAVE] save %d stays in %s.new for now: %s", number, os.path.basename(path), ex)


def _bytes(path) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def read(path, tries: int = 0) -> tuple[int, dict]:
    """(number of the save, the data). FileNotFoundError, OSError, Damaged, Newer."""
    head, _, body = _again(_bytes, path, tries=tries).partition(b"\n")
    try:
        h = json.loads(head)
        version, number = h["alta-world"], h["save"]
        if h["bytes"] != len(body) or h["check"] != _check(version, number, body):
            raise ValueError("its check number does not fit")
        data = json.loads(body) if version <= VERSION else None
    except (ValueError, KeyError, TypeError) as ex:
        raise Damaged(f"{type(ex).__name__}: {ex}") from None
    if data is None:
        raise Newer(f"form {version}, this server knows {VERSION}")
    return number, data


def _number(name: str) -> int | None:
    """Of the save in this file; None when it cannot be read."""
    try:
        return read(name)[0]
    except Exception:  # noqa: BLE001
        return None


def _put_aside(name: str, end: str) -> str:
    """Out of the way, never deleted. -> its name now"""
    n, aside = 1, name + end
    while os.path.exists(aside):
        n, aside = n + 1, f"{name}{end}{n + 1}"
    _again(os.replace, name, aside)
    return os.path.basename(aside)


def load(path) -> tuple[int, dict] | None:
    """The newest good save, None when there is none. A damaged file is put aside. OSError: a file is there and cannot be
    read. Newer: it is left alone."""
    path = os.fspath(path)
    good, damaged = [], False
    for name in (path, path + ".new", path + ".before"):
        if name.endswith(".before") and (good or not damaged):
            break                                        # only needed when the others are damaged
        try:
            good.append(read(name, TRIES_AT_START))
        except FileNotFoundError:
            continue
        except Damaged as ex:
            damaged = True
            log.warning("[SAVE] the file %s is damaged (%s). It lies there as %s now", os.path.basename(name), ex, _put_aside(name, ".damaged"))
    if not good and not damaged and os.path.exists(path + ".before"):
        log.warning("[SAVE] there is no %s: the player begins anew. The save before it lies there as %s", os.path.basename(path),
                    _put_aside(path + ".before", ".old"))
    return max(good, key=lambda save: save[0], default=None)


# --- what is kept of the player -----------------------------------------------------------------------------------------
def _phase(health) -> str:
    down = getattr(health, "downed", None)
    return down.phase if down and down.down else "up" if health.current > 0 else "dead"


def _put_in(rows: list, room: int, key: str, count: float, rounds=None) -> None:
    """More of an item into the rows [slot, item, count, locked, rounds]: onto its stacks, into free slots, else without a slot."""
    from .item_moves import most
    full = most(key)
    for row in rows:
        if row[1] == key and rounds is None and row[4] is None and row[2] < full and count > 0:
            add = min(count, full - row[2])
            row[2], count = row[2] + add, count - add
    while count > 0:
        taken = {row[0] for row in rows}
        rows.append([next((n for n in range(room) if n not in taken), None), key, min(count, full), False, rounds])
        count -= rows[-1][2]


def _bag_rows(bag, hands, outside) -> list:
    """`outside`: [(entity or None, item, count)] that is the player's and in no slot."""
    away = getattr(hands, "put_away", {})                # weapons in the backpack: the rounds in them,
    kinds = getattr(hands, "_kind_away", {})             # and of which kind they are (ALTA_AMMO): a 6th value, only then
    rows = [[n, key, count, n in bag.locked, away.get(entity), *([kinds[entity]] if kinds.get(entity) else [])]
            for n, (entity, key, count) in sorted(bag.slots.items())]
    for entity, key, count in outside:
        _put_in(rows, bag.kind["slot_count"], key, count, away.get(entity))
    return rows


def _can_be_sent(bag, key: str, count, seen: dict) -> bool:
    """Does this server know the item, and can the game be told of it? What is wrong with one item must not stop the rest."""
    from . import inventory, producer
    if key not in seen:
        try:
            producer.try_out([bag._entity(bag.backpack_id + 1, key, 1)])
            seen[key] = key in inventory.ITEMS
        except Exception as ex:  # noqa: BLE001 - no such item, or the shape of its script was never recorded
            log.warning("[SAVE] %s stays in the file, this server cannot show it: %s: %s", key, type(ex).__name__, ex)
            seen[key] = False
    return seen[key] and 0 < count <= 1e6


def _bag_back(bag, rows: list) -> tuple[dict, set, dict, list, dict]:
    """(slots, locked, rounds of the weapons in it, rows that did not go in, the kind of those rounds)."""
    room, seen = bag.kind["slot_count"], {}
    slots, locked, away, out, kinds = {}, set(), {}, [], {}
    named = {row[0] for row in rows}
    for row in rows:
        slot = row[0]
        if slot is None or not 0 <= slot < room or slot in slots:
            slot = next((n for n in range(room) if n not in slots and n not in named), None)
        if slot is None or not _can_be_sent(bag, row[1], row[2], seen):
            out.append([None, *row[1:]])
            continue
        entity = bag.backpack_id + 1 + len(slots)
        slots[slot] = (entity, row[1], row[2])
        if row[3]:
            locked.add(slot)
        if row[4] is not None:
            away[entity] = row[4]
            if len(row) > 5 and isinstance(row[5], str) and row[5]:
                kinds[entity] = row[5]
    return slots, locked, away, out, kinds


def _place(value) -> tuple | None:
    try:
        x, y, z = (float(v) for v in value)
    except (TypeError, ValueError):
        return None
    return (x, y, z) if all(abs(v) < FAR for v in (x, y, z)) and (x, y, z) != (0.0, 0.0, 0.0) else None


def _places(value) -> list[tuple]:
    """The good ones of a list of places in the file."""
    return [at for p in value if (at := _place(p)) is not None] if isinstance(value, list) else []


class Keeper:
    """The saving of one server. server.py calls, and nothing in here may raise there:
      before_join, at_join   a game connects: who was there is noted; where the next one comes in
      came_in                their backpack was just made: what was noted goes into their hands
      look                   after every step of the world
      left, close            the game has left; the server ends"""

    def __init__(self, server, path, every: float = EVERY) -> None:
        self.server, self.world, self.path, self.every = server, server.world, os.fspath(path), every
        self.home = server.body_location                 # the start place; None: the body is sent without a place
        self.stopped = ""                                # why nothing is saved in this run
        self.number = self.first = 0                     # of the last save; of the one in the file at the start
        self.data: dict = {}                             # the rest of the file, as it was read
        self.noted: dict | None = None                   # the player as last noted; None: there was none yet
        self.here = self.gave_bag = False                # the player is in the world: the server's own objects count; with their backpack
        self.rest: dict = {}                             # of what was noted: the parts that are switched off now, and the items left out
        self.old: tuple = ()                             # the giver and the trade of the game before this one
        self.stood: tuple | None = None                  # where they last stood still, or came in
        self.sure: tuple | None = None                   # the last place whose height was certain
        self.before: tuple | None = None                 # player and progression when the connection fell quiet
        self.progress = None                            # active ProgressKeeper, attached when the world starts
        self.requested = False
        self.objects = None
        self.silent = self.changed = False
        self.last, self.error = 0.0, ""                  # when the last save was asked for, world clock; why the last one failed
        self.job: tuple | None = None                    # (number, text of the file, what to say then): the newest save, not on the disk yet
        self.lock, self.thread, self.busy, self.ending = threading.Lock(), None, False, False
        self.said, self.told = "", None
        self.world_parts = None                          # progress_save.ProgressKeeper, key "world": what is the world's
        self.own_parts = {"time"}                        # the world parts of the Keeper itself: they live as long as it does
        self.age = 0.0                                   # seconds the world had run before this game (its clock starts at 0)
        self.unsplit = False                             # the file read has no world part: it is copied once, before the first save
        self.unnoted: set = set()                        # "progression", "local_world": could not be noted at the last save
        try:
            if (found := load(self.path)) is not None:
                from . import start_over
                self.number, self.data = start_over.at_start(self.path, *found)      # /startover: what was asked for in the run before
                self.first = self.number
                self.noted = self.data.get("players", {}).get(PLAYER)
                world = self.data.get("world")
                self.unsplit = not (isinstance(world, dict) and isinstance(world.get("parts"), dict))
        except Newer as ex:
            self.stop(f"a newer server wrote the file ({ex})")
        except Exception as ex:  # noqa: BLE001 - a new file would hide the old one: then rather none
            self.stop(f"the file cannot be read ({type(ex).__name__}: {ex})")
        if not self.stopped:
            self._open_world_parts()

    # -- the world's part of the file --
    def _open_world_parts(self) -> None:
        """The register of what is the world's, read ONCE here. A part whose object is made later (at a join) registers then
        and takes its piece with load_part(name). No "world" in the file, or an empty one: a new world, not an error."""
        try:
            from . import progress_save
            parts = self.world_parts = progress_save.ProgressKeeper(self.path, self, key="world", fallback="progression")
            parts.add("time", self._time, self._set_time)
            parts.load()                                 # a world part of a newer form stops the saving, as a newer file does
        except Exception as ex:  # noqa: BLE001 - the player's part comes first
            self.world_parts = None
            log.warning("[SAVE] the world's part of the file is left as it is in this run: %s: %s", type(ex).__name__, ex)

    def _time(self) -> dict:
        """Seconds the world has run, over all games and runs of the server; and when this was written (the time of day of
        the computer, for a later server that wants to know how long it was off). Never a time of the world's clock."""
        return {"age": round(self.age + float(self.world.clock), 1), "saved_at": round(time.time(), 1)}

    def _set_time(self, saved) -> None:
        age = float(saved.get("age", 0.0))
        self.age = age if 0.0 <= age < float("inf") else 0.0
        self.saved_at = saved.get("saved_at")            # away.py (ALTA_AWAY)

    def _note_world(self) -> None:
        """The world's parts as they are NOW into what is written next. Never from `before`: the world went on while the
        connection was quiet. What goes wrong here costs the world's part its newest values and nothing else."""
        from . import lineup                             # /test stations: nothing of them is saved
        parts = self.world_parts
        if parts is None or parts.stopped:
            return
        try:
            now = lineup.scrub(self.world, json.loads(json.dumps(parts.snapshot())))
        except Exception as ex:  # noqa: BLE001 - the player's part comes first
            log.warning("[SAVE] the world's part was not noted this time, its last values stay: %s: %s", type(ex).__name__, ex)
            return
        old = self.data.get("world")
        self.data["world"] = {**(old if isinstance(old, dict) else {}), **now}      # a key this server does not know stays

    def _keep_old_file(self) -> None:
        """Once, before the first save of a run that read a file without a world part: a copy of that file, never deleted."""
        if not self.unsplit:
            return
        self.unsplit = False
        try:
            names = [n for n in (self.path, self.path + ".new", self.path + ".before") if os.path.exists(n)]
            name = next((n for n in names if _number(n) == self.first), names[0] if names else None)
            if name is None:
                return
            n, aside = 1, self.path + BEFORE_SPLIT
            while os.path.exists(aside):
                n, aside = n + 1, f"{self.path}{BEFORE_SPLIT}{n + 1}"
            _again(shutil.copyfile, name, aside)
            log.info("[SAVE] the file gets a part for the world now. As it was, it lies there as %s", os.path.basename(aside))
        except Exception as ex:  # noqa: BLE001 - the save itself still leaves the file before it as .before
            log.warning("[SAVE] no copy of the file as it was (%s: %s)", type(ex).__name__, ex)

    def __str__(self) -> str:
        if self.stopped:
            return f"NOTHING IS SAVED in this run: {self.stopped}"
        return f"on, {self.path}, " + ("the player in it comes back" if self.noted else "nobody is in it yet")

    def stop(self, why: str) -> None:
        self.stopped = self.stopped or why
        log.error("[SAVE] nothing is saved in this run: %s. The file stays as it is: %s", why, self.path)

    def _guarded(self, what: str, do) -> None:
        if self.stopped:
            return
        try:
            do()
        except Exception as ex:  # noqa: BLE001 - the player comes first, and then the file
            self.stop(f"{what} went wrong ({type(ex).__name__}: {ex})")
            if note := getattr(self.server, "note_error", None):
                note("the saving, " + what, ex)          # with the place in the code

    # -- a game comes --
    def before_join(self) -> None:
        def ends():
            self._note_and_let_go()
            if self.changed and self.noted is not None:  # the game before went without a goodbye, and the next one loads for a while
                self._save()
            # The clock goes back to 0 with the new game (Simulation.new_world). With a world that is KEPT over a join (PLAN
            # step 6) the clock is not reset, and then this line must not run.
            self.age += float(self.world.clock)
        self._guarded("noting the player before", ends)

    def at_join(self) -> None:
        self.progress, self.requested = None, False
        self.objects = None
        if self.world_parts is not None:                 # the world is built anew at every join: what the join before
            for name in [n for n in self.world_parts._parts if n not in self.own_parts]:      # registered is gone with it;
                self.world_parts.drop(name)              # its last value stays. (A kept world, PLAN step 6, keeps its parts.)
        if not self.stopped and switches.on("ALTA_SAVE_WORLD"):
            from .local_world import LocalWorld
            self.objects = LocalWorld(self.data.get("local_world", {}))
        self.world.come_in_at = None
        if self.home is not None:
            self.server.body_location = self.home
            self._guarded("choosing the place", self._choose_place)

    # -- a world that is kept over the joins (ALTA_WORLD_START=1; ds/server.py start_world, ds/world/kept.py) --
    # None of these is called without the switch, and `kept` stays False.
    kept = False                                         # the server keeps its world: it is saved whatever ALTA_SAVE_WORLD says
    WORLD_EVERY = 60.0                                   # seconds of the world's clock between two saves with nobody in
    world_last, world_was = 0.0, None                    # when the world alone was last looked at; what was written of it then

    def open_world(self) -> None:
        """Once, when the world is started: the camp and the chests of the file, for start_world to put back. A kept world
        is always saved: what stands in it is never given back into the saved backpack as well (PLAN break 3)."""
        self.kept = True
        if self.objects is None and not self.stopped:
            from .local_world import LocalWorld
            self.objects = LocalWorld(self.data.get("local_world", {}))
            if not switches.on("ALTA_SAVE_WORLD"):
                log.info("[SAVE] the world is kept over the joins, so it is saved too, whatever ALTA_SAVE_WORLD says")

    def before_join_kept(self) -> None:
        """before_join for a kept world: its clock is not set back, so nothing is added to the world's age here."""
        def ends():
            self._note_and_let_go()
            if self.changed and self.noted is not None:  # the game before went without a goodbye
                self._save()
        self._guarded("noting the player before", ends)

    def at_join_kept(self) -> None:
        """at_join for a kept world: the camp, the chests and the world's parts stay. Only where the player comes in."""
        self.progress, self.requested = None, False
        self.world.come_in_at = None
        if self.home is not None:
            self.server.body_location = self.home
            self._guarded("choosing the place", self._choose_place)

    def join_begins(self) -> None:
        """First in a join into a world that stands: the world's parts are noted as they are NOW. The objects that every
        join makes anew (carcasses, used-up trees and rocks) and the ones that register again (boxes, fires) then take
        the piece of this moment, not the one of the last save: their seconds left go on from here."""
        self._guarded("noting the world for the join", self._note_world)

    def kept_join(self) -> None:
        """In a join, after came_in. The trade is the world's own and lives on: it is never "the trade of the game before"
        (PLAN break 2: the materials of its craft job would never be counted again)."""
        old = self.old + (None, None, None)
        self.old = (old[0], None, old[2])

    def look_world(self) -> None:
        """With nobody in, after a step of the kept world: every WORLD_EVERY seconds of its clock the world's part alone
        goes to the file, when it is another one than was written last. The player in the file stays as they left."""
        clock = float(self.world.clock)
        if self.stopped or self.here or 0.0 <= clock - self.world_last < self.WORLD_EVERY:
            return
        self.world_last = clock
        self._guarded("saving the world with nobody in", lambda: self._world_alone() and self._save())

    def _world_alone(self) -> bool:
        """The world's parts, the camp and the chests into what is written next. -> something of it is another than at the
        last such look (the world's age and the time of the save are not asked: they always are)."""
        self._note_world()
        if self.objects is not None:
            try:
                self.data["local_world"] = json.loads(json.dumps(self.objects.snapshot()))
            except Exception as ex:  # noqa: BLE001 - its last values stay in the file
                log.warning("[SAVE] camp and chests were not noted this time, their last values stay: %s: %s",
                            type(ex).__name__, ex)
        was, self.world_was = self.world_was, self._world_text()
        return self.world_was != was

    def _world_text(self) -> str:
        """What is noted of the world, to see whether it is another than before. Without its age and the time of day."""
        world = self.data.get("world")
        parts = world.get("parts") if isinstance(world, dict) else None
        return json.dumps([{k: v for k, v in parts.items() if k not in ("time", "daytime", "weather", "away")} if isinstance(parts, dict) else None,
                           self.data.get("local_world")], sort_keys=True, default=str)

    def _choose_place(self) -> None:
        place = self.stood = self._comes_in_at()
        self.sure = None
        if place is not None:
            self.server.body_location = self.world.come_in_at = place

    def _comes_in_at(self) -> tuple | None:
        """None: the start."""
        at = _place((self.noted or {}).get("place"))
        if at is None or switches.text("ALTA_SAVE_PLACE").strip().lower() == "start":
            return None
        waking = getattr(self.world.health, "waking", "")
        if self.noted.get("health", {}).get("phase", "up") == "up" or not waking:
            return at
        from . import respawn
        enemies = []                                     # those of a world that was kept (SEEN run 031835: came in 11 m from two bandits)
        try:
            enemies = respawn.dangers(self.world)
        except Exception as ex:  # noqa: BLE001 - coming in must not fail on them
            log.warning("[SAVE] the enemies could not be looked for: %s: %s", type(ex).__name__, ex)
        found = respawn.choose(at, _places(self.noted.get("trail")), safe=_places(self.noted.get("safe_places")), enemies=enemies,
                               start=self.world.start_place()) if waking == respawn.NEAR else None
        return None if found is None else (*found[0][:2], found[0][2] + respawn.LIFT)

    def came_in(self) -> None:
        self._guarded("giving the player back what was saved", self._give_back)

    def _give_back(self) -> None:
        from . import inventory, purse as purses, weapons
        server, world = self.server, self.world
        known, rest = self.noted is not None, json.loads(json.dumps(self.noted or {}))
        bag, hands, purse, health = world.bag, server.body_anim, getattr(server.panels, "purse", None), world.health
        do = []                                          # first everything is worked out, then it is done
        if (h := rest.pop("health", None)) is not None:
            up = h.get("phase", "up") == "up" and h["now"] > 0
            do.append(lambda: health.restore(min(float(h["now"]), health.maximum) if up else None))
            from . import death
            injured = h.get("injured")                   # without ALTA_INJURY nobody is injured, whatever the file says
            if type(injured) in (int, float) and injured > 0 and death.injury_on():
                do.append(lambda: setattr(health.injury, "until", time.monotonic() + min(death.INJURY_SECONDS, float(injured))))
            if not up:                                   # their place counts again when their game has told one
                rest.pop("place", None)
                if world.come_in_at is not None:
                    rest["place"] = list(world.come_in_at)
        left_out, away, kinds = rest.pop("lost", []), {}, {}
        h_, good = None, []
        if bag is not None:
            from . import use_items                      # ALTA_USE_ITEMS: a bigger backpack, before its rows go in
            use_items.size_back(bag, rest)
        if hasattr(hands, "slots") and "hands" in rest:
            h_ = rest.pop("hands")
            good = [row for row in h_["slots"] if type(row[0]) is int and row[0] in weapons.WeaponAnimation.BY_SLOT
                    and row[1] in weapons.WEAPONS and not weapons.why_not(row[1])]
            item_of = {weapons.weapon_of(k): k for k in inventory.ITEMS if weapons.weapon_of(k)}      # as weapons.equipper
            said = h_.get("loaded") if isinstance(h_.get("loaded"), dict) else {}
            # What cannot be held in this visit (its switch is off) lies in the backpack at once, with its rounds and their kind.
            left_out += [[None, item_of.get(row[1], row[1]), 1.0, False, row[2], *([said[str(row[0])]] if said.get(str(row[0])) else [])]
                         for row in h_["slots"] if row not in good]
        if bag is not None and "bag" in rest:
            slots, locked, away, left_out, kinds = _bag_back(bag, rest.pop("bag") + [[None, *row[1:]] for row in left_out])
            do.append(lambda: (setattr(bag, "slots", slots), setattr(bag, "locked", locked)))
        if h_ is not None:
            do.append(lambda: self._arm(hands, good, away, h_.get("held", 0)))
            do.append(lambda: self._ammo_kinds(hands, h_, kinds))
        elif hands is not None and away:                 # no weapons in this visit: the guns in the backpack keep their rounds
            do.append(lambda: setattr(hands, "put_away", away))
        if left_out:
            rest["lost"] = left_out
            log.warning("[SAVE] %d thing(s) did not go into the backpack; they stay in the file for the next time: %s", len(left_out),
                        ", ".join(f"{row[2]:g} {row[1]}" for row in left_out[:8]))
        if purse is not None and "money" in rest:
            money = rest.pop("money")
            do.append(lambda: setattr(purse, "amounts", {purses.CURRENCY[k]: float(v) for k, v in money.items() if k in purses.CURRENCY}))
            if other := {k: v for k, v in money.items() if k not in purses.CURRENCY}:
                rest["money"] = other
        if (trail := rest.pop("trail", None)) and hasattr(world, "trail"):
            points = [tuple(float(v) for v in p) for p in trail if _place(p)]
            do.append(lambda: setattr(world.trail, "points", points))
        if (safe := rest.pop("safe_places", None)) and hasattr(world, "trail"):
            good_places = _places(safe)
            do.append(lambda: setattr(world.trail, "safe", good_places))
        for step in do:
            step()
        self.rest, self.here, self.before, self.silent, self.changed, self.last = rest, True, None, False, True, world.clock
        self.old = getattr(server, "giver", None), getattr(server, "trade", None), getattr(server, "throwing", None)
        self.gave_bag = bag is not None
        if known:
            log.info("[SAVE] the player is back as they left: %d things in the backpack, health %.0f, %s", len(bag.slots) if bag else 0,
                     health.current, "at the start" if world.come_in_at is None else "where they were")
        else:
            log.info("[SAVE] nobody was saved yet: the player begins with the usual things, and is saved from now on")

    @staticmethod
    def _arm(hands, rows: list, away: dict, held: int) -> None:
        """The weapons into their slots, as weapons.WeaponAnimation.__init__ does it."""
        slots, rounds = {n: key for n, key, _ in rows}, {n: float(left) if left % 1 else int(left) for n, _, left in rows}
        hands.slots, hands.rounds = slots, rounds
        hands.entity = {n: hands.FIRST_ITEM + n for n in hands.slots}
        hands.put_away = away
        hands.slot = hands.wanted = held if held in hands.slots else 0
        hands._last = hands.slot or next(iter(hands.slots), 0)

    def _ammo_kinds(self, hands, saved: dict, kinds: dict) -> None:
        """_ammo_back, and whatever is wrong with the kinds in the file never ends the saving: the guns then hold their
        usual kind, as with a file from before."""
        try:
            self._ammo_back(hands, saved, kinds)
        except Exception as ex:  # noqa: BLE001 - the player comes first
            log.warning("[SAVE] the kinds of the loaded rounds are not back, every gun has its usual kind: %s: %s",
                        type(ex).__name__, ex)

    @staticmethod
    def _ammo_back(hands, saved: dict, kinds: dict) -> None:
        """ALTA_AMMO: of which kind the rounds in each gun are, and the kind the player asked for (/ammo use). A file from
        before has neither: then every gun holds its usual kind, as it did. What does not fit the gun is left out."""
        from . import weapons
        if not getattr(hands, "ammo", False) or not hasattr(hands, "loaded"):
            return
        said = saved.get("loaded") if isinstance(saved.get("loaded"), dict) else {}
        hands.loaded = {}
        for n, key in hands.slots.items():
            fits = weapons.FITS.get(key, ())
            if fits:
                kind = said.get(str(n))
                hands.loaded[n] = kind if kind in fits else fits[0]
        hands._kind_away = {entity: kind for entity, kind in kinds.items() if entity in hands.put_away}
        choice = saved.get("ammo_choice") if isinstance(saved.get("ammo_choice"), dict) else {}
        hands.ammo_choice = {str(k): str(v) for k, v in choice.items() if v in weapons.FITS.get(k, ())}

    # -- what they have now --
    def _outside(self) -> list:
        """[(entity or None, item, count)]: given, but in no slot yet; materials of what is being made; what they put up;
        thrown things of theirs that lie in the world (throwing.py: the world is new at the next join)."""
        giver, trade = getattr(self.server, "giver", None), getattr(self.server, "trade", None)
        out = list(giver.waiting) if giver is not None and giver is not self.old[0] else []
        thrown = getattr(self.server, "throwing", None)
        if thrown is not None and thrown is not (self.old + (None, None, None))[2] and hasattr(thrown, "outside"):
            try:
                out += [(None, key, float(n)) for key, n in thrown.outside().items()]
            except Exception as ex:  # noqa: BLE001 - a thrown thing that cannot be counted must not stop the player's save
                log.warning("[SAVE] what was thrown and lies in the world is not counted this time: %s: %s", type(ex).__name__, ex)
        from . import arrows_back                   # ALTA_ARROWS_BACK: their arrows that can still be picked up
        out += arrows_back.outside(self.server)
        quick = getattr(self.server, "quick_slots", None)
        if quick is not None and quick.here():      # ALTA_QUICK_SLOTS: only what has no place of its own in the file
            out += quick.outside()
        if trade is not None and trade is not self.old[1]:
            refund = self.objects is None or self.objects.placing is not trade.placing
            out += [(None, key, float(n)) for key, n in trade.outside(refund_placed=refund).items()]
        return out

    def _where(self) -> tuple | None:
        """Where the player is, with a height they can be put down at. None: their game has not said it yet."""
        from . import terrain
        world = self.world
        if world.player is None or not world.reports:
            return None
        tracker, at = self.server.body_tracker, tuple(world.player.position)
        self._follow()                                   # while the server moves them they are there already, for the world
        from . import ladders                            # ALTA_LADDER: on a ladder: where the climb began, not a place in the air
        if (foot := ladders.began(self.server)) is not None:
            return self._firm(foot)
        if self.stood is not None and math.dist(self.stood[:2], at[:2]) < NEAR and abs(self.stood[2] - at[2]) < EYES:
            return self.stood                            # exact, also in a cave or on a roof
        if tracker.place_known():
            return self._firm(at)
        # Crouched in first person, or a crouch or a change of view is under way: the height can be too low, and a body in the ground
        # is thrown out sideways (body_report.py: never measured crouched and looking up or down).
        land = terrain.land()
        ground = land.at(at[0], at[1]) if land else None
        if ground is not None and abs(at[2] - ground) < EYES:
            return at[0], at[1], ground + LIFT
        return self.sure                                 # on a roof, in a cave: the last place that was certain

    def _firm(self, at: tuple) -> tuple:
        """Never under the ground: under it is who falls through it, who is on a rough spot of the map, and who is in a cave.
        Only the last one has stood still down there, and comes back to that spot."""
        from . import terrain
        deep = lambda p: (ground := land.at(p[0], p[1])) is not None and p[2] < ground - EYES     # noqa: E731
        land = terrain.land()
        ground = land.at(at[0], at[1]) if land else None
        if ground is None or at[2] >= ground - (ROUGH if hasattr(land, "metre") else 0.0):
            return at
        return self.stood if self.stood is not None and deep(at) and deep(self.stood) else (at[0], at[1], ground + LIFT)

    def _follow(self) -> None:
        """After every step: where they last stood, and the last place whose height was certain."""
        tracker = self.server.body_tracker
        if not self.world.reports or tracker.jumping is not None:
            return
        # As of the last word of the game: one that was killed in the middle of a fall does not stand still.
        if (rest := tracker.resting_at(STILL, self.server.heard_at)) is not None:
            self.stood = tuple(rest)
        if tracker.place_known():
            self.sure = self._firm(tuple(self.world.player.position))

    def _as_now(self) -> dict:
        from . import purse as purses
        server, world = self.server, self.world
        bag, hands, purse, health = world.bag, server.body_anim, getattr(server.panels, "purse", None), world.health
        if bag is None and self.gave_bag:
            raise RuntimeError("the backpack is gone")   # it broke after it was given back: the file still has it
        d = dict(self.rest)
        if (at := self._where()) is not None:
            d["place"] = [round(float(v), 2) for v in at]
        d["health"] = {"now": health.current, "phase": _phase(health)}
        healing = getattr(getattr(server, "item_moves", None), "__dict__", {}).get("healing")
        if healing is not None and d["health"]["phase"] == "up" and (owed := healing.owed_now()) > 0:
            d["health"]["now"] = min(health.maximum, round(health.current + owed, 1))      # the bandage is used up already
        if (injured := health.injury.left()) > 0:            # it stands still while they are away; in steps, not to save all the time
            d["health"]["injured"] = math.ceil(injured / 15.0) * 15.0
        if bag is not None:
            d["bag"] = _bag_rows(bag, hands, self._outside())
            from . import use_items
            d.update(use_items.size_to_save(bag, d))
        if hasattr(hands, "slots"):
            d["hands"] = {"slots": [[n, key, hands.rounds.get(n, 0)] for n, key in sorted(hands.slots.items())], "held": hands.wanted}
            if loaded := {str(n): kind for n, kind in sorted(getattr(hands, "loaded", {}).items()) if kind and n in hands.slots}:
                d["hands"]["loaded"] = loaded            # ALTA_AMMO: the kind of the rounds in each gun,
            if choice := getattr(hands, "ammo_choice", None):
                d["hands"]["ammo_choice"] = dict(choice)  # and the kind the player asked for
        if purse is not None:
            names = {number: name for name, number in purses.CURRENCY.items()}
            d["money"] = {**self.rest.get("money", {}), **{names[k]: v for k, v in purse.amounts.items() if k in names}}
        if hasattr(world, "trail"):
            d["trail"] = [[round(float(v), 1) for v in p] for p in world.trail.points]
            if world.trail.safe:
                d["safe_places"] = [[round(float(v), 1) for v in p] for p in world.trail.safe]
        return json.loads(json.dumps(d))                 # a copy: the player goes on

    # -- noting and saving --
    def _quiet(self) -> float:
        return time.monotonic() - self.server.heard_at

    def _snapshot(self) -> tuple:
        # No live references may travel to the writer or survive a lost connection.
        # One part that fails keeps its last value in the file and never stops the player's own save (review, 23 December
        # 2026: a camp or a register that could not be noted ended ALL saving of the run).
        from . import lineup                             # /test stations: nothing of them is saved
        extra = {}
        for name, part in (("progression", self.progress), ("local_world", self.objects)):
            if part is None or getattr(part, "stopped", ""):
                continue
            try:
                extra[name] = lineup.scrub(self.world, json.loads(json.dumps(part.snapshot())))
                self.unnoted.discard(name)
            except Exception as ex:  # noqa: BLE001 - the player's part comes first
                (log.debug if name in self.unnoted else log.error)(
                    "[SAVE] %s was NOT noted this time, its last values stay in the file; the player is saved: %s: %s",
                    name, type(ex).__name__, ex)
                self.unnoted.add(name)
        return self._as_now(), extra

    def _note(self) -> None:
        if self.here:
            gone = self.before is not None and self._quiet() > QUIET
            self.noted, extra = self.before if gone else self._snapshot()
            self.data.update(extra)
            self._note_world()                           # fresh, also beside the older copy of a player who fell quiet
            self.changed = True

    def _note_and_let_go(self) -> None:
        self._note()
        self.here, self.before = False, None

    def look(self) -> None:
        if self.here:
            self._guarded("saving", self._look)

    def _look(self) -> None:
        quiet = self._quiet()
        if quiet <= QUIET:
            self.before, self.silent = None, False
        elif self.before is None:
            self.before = self._snapshot()
        if quiet > SILENT:
            if not self.silent:
                self._note()
                self.silent = True
                self._save()
            return
        self._follow()
        if self.requested or not 0.0 <= self.world.clock - self.last < self.every:
            self._note()
            self._save()

    def checkpoint(self) -> bool:
        """Explicit save. Only acknowledge the player after the file is durable."""
        if not self.here or self.stopped:
            return False

        def commit():
            self._note()
            self._save()
            self.thread.join(AT_THE_END)

        self._guarded("saving on request", commit)
        return not self.stopped and not self.busy and not self.error

    def left(self) -> None:
        def leaves():
            if self.here:
                self._note_and_let_go()
                if self.kept:                            # the world as it is written with the player who leaves
                    self.world_last, self.world_was = float(self.world.clock), self._world_text()
                self._save(f"the player is saved: {len(self.noted.get('bag', ()))} things in the backpack, "
                           f"health {self.noted['health']['now']:.0f}")
        self._guarded("saving the player who leaves", leaves)

    def _save(self, then_say: str = "") -> None:
        """What was noted goes to the disk, in a thread of its own: the game never waits for it."""
        self.requested = False
        self._keep_old_file()
        self.number, self.last, self.changed = self.number + 1, self.world.clock, False
        players = dict(self.data.get("players", {}))
        if self.noted is not None:                       # nobody was noted yet: no "1": null beside a world that is saved
            players[PLAYER] = self.noted
        body = json.dumps({"world": {}, "clock": 0.0, "loads": 0, "placed": [], **self.data, "players": players},
                          separators=(",", ":")).encode()
        with self.lock:
            self.job = self.number, body, then_say       # one that is still waiting is older: nobody needs it
            if not self.busy:
                self.busy = True
                self.thread = threading.Thread(target=self._work, name="save", daemon=True)
                self.thread.start()

    def _work(self) -> None:
        while True:
            job = self.job
            try:
                write(*job[:2], self.path)
            except Exception as ex:  # noqa: BLE001 - the disk is full, somebody has the file open
                if not self.error:
                    log.error("[SAVE] the player could not be saved, it is tried again every second: %s", ex)
                self.error = f"{type(ex).__name__}: {ex}"
                if self.ending:
                    self.busy = False
                    return
                time.sleep(AGAIN)
                continue
            if self.error:
                log.warning("[SAVE] saving works again")
            self.error = ""
            if job[2]:
                log.info("[SAVE] %s", job[2])
            with self.lock:
                if self.job is job:
                    self.job, self.busy = None, False
                    return

    def close(self) -> bool:
        """The server ends. -> True: somebody was in the world in this run, and is saved."""
        def ends():
            here = self.here
            self._note_and_let_go()
            if not here:
                self._note_world()                       # written with the player, when there is one to write
            if self.kept and not here and self.world.clock != self.last and self._world_alone():
                self.changed = True                      # a kept world went on with nobody in: it is written as it is
            if self.changed and self.noted is not None:
                self._save()
            if self.thread:
                self.thread.join(AT_THE_END)
                self.ending = True                       # it does not try for ever
        self._guarded("saving at the end", ends)
        return self.number > self.first and not self.stopped and not self.error and not self.busy

    def last_words(self) -> str:
        """close(), and the sentence for the console; "" when it was said or nobody was there."""
        saved, was = self.close(), self.said
        self.said = ("The player is saved." if saved else
                     f"THE PLAYER IS NOT SAVED: {self.stopped or self.error or 'the disk takes too long'}"
                     if self.stopped or self.number > self.first else "")
        return self.said if self.said != was else ""

    def when_the_window_closes(self, loop) -> None:
        """Windows ends a program 5 s after its window was closed with the X, and nothing else of it runs any more: neither
        Ctrl+C's way out nor any `finally`. So Windows is asked to tell us (SetConsoleCtrlHandler)."""
        if os.name != "nt":
            return
        import ctypes
        from ctypes import wintypes
        done = threading.Event()

        def save():
            try:
                self.close()
            finally:
                done.set()

        def told(kind: int) -> bool:
            if kind in (2, 5, 6):                        # the window closes, the user logs off, the computer shuts down
                try:
                    loop.call_soon_threadsafe(save)
                    done.wait(AT_THE_END + 1.0)
                except RuntimeError:                     # the server has ended already, and saved
                    pass
            return False                                 # and then as always
        self.told = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)(told)      # kept: Windows calls it later
        if not ctypes.windll.kernel32.SetConsoleCtrlHandler(self.told, True):
            log.debug("[SAVE] closing the window will not save: no console")


def from_env(server) -> Keeper | None:
    """None without ALTA_SAVE."""
    text = switches.text("ALTA_SAVE").strip().strip('"').strip()
    if text.lower() in ("", "0", "off", "no", "false"):
        return None
    keeper = Keeper(server, FILE if text.lower() in ("1", "on", "yes", "true") else text)
    if not keeper.stopped:
        log.info("[SAVE] saving is %s", keeper)
    return keeper
