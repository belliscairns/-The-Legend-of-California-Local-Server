"""The salvage station: a thing goes in, ten seconds later part of what it was made of comes out (24 December 2026).
NOT SEEN in the game: tested offline only. Off without its switch, and then nothing here is hooked and no byte changes.

  ALTA_SALVAGE=1          the station works: its page in the shop's window (F, needs ALTA_WINDOW_PAGES), and /salvage
  ALTA_SALVAGE_PLACES=1   (with ALTA_SALVAGE) it stands where the game has it: at machine shops, boom towns, the hill town, oil
                          works, port town, prison, rail yard and shipyard, eleven places of the map. The mesh 9221 on the
                          placed-thing form was SEEN (run 20261224-174200, one put up by the player), never at a place yet.
                          Without it: /give salvage_station
Both need ALTA_TRADE=1. The other station of the same script is research.py, which uses the class Bench of this file.

READ, emulator_out/swarm4/game-side/reader/out:
  * DCR_SalvageStation (all_DCR.txt 50584): 6 slots in, 18 out, DefaultTime 10, RecipeReturnMinPercent 10, RecipeReturnPercent 75,
    SpecialMaterialChance 0, InstalledModChance 0. It BeginPlaced and cannot be moved or picked up; nobody sells or makes it.
  * DR_Component_Salvager: one input slot at a time, the lowest first [17, 78]; a slot is a whole stack and takes one item's
    time, whatever its size [80]. Start needs something in it and nothing left over [Proxy0 2, 4]. Stop forgets the progress of
    the piece in work, which stays in its slot [Proxy1 4-6]. When a piece is done: what comes back is reckoned, THEN the thing
    leaves the input [56], then the parts go into the output [58]; what does not fit there is "overflow" [62, 63], goes in as
    soon as there is room [21, 85], and nothing new is begun until it has [79]. Not to be picked up while it holds anything [25].
  * FN_Salvage_RecipeReturns: for each ingredient of the thing's recipe
        amount = count / pieces the recipe makes * stack * (10 + 65 * condition) / 100
    the whole part comes back, and the rest is a chance for one more. FN_Salvage_Condition: (durability left + repairs left) /
    (the maxima of both); a thing without durability counts as whole. There is no tier in it and no wear of the station.
  * a slot that takes any wood gives its plain kind back (RefundItem), unless the thing remembers what it was made of.
  * FN_Salvage_IsEligible with STUI_SalvageEligibility_Salvage: it has a recipe made by hand, at a workbench, the carpenter's
    bench, the mod bench, the stables (or a salvage-only recipe: 24 things nobody can make); no ammunition, healing or bait, no
    named legendary. Worked out for every thing by emulator_out/swarm9/worker14/make_salvage.py -> data/salvage.json.
WIKI (13-wiki-reference/08-crafting.md) says the same: 75 %, at least 10 %, 10 s.
OURS:
  * the game opens a window of its own (WBP_SalvagerInterface), never sent here. The page in the shop's window and /salvage do
    the same steps: put in, start, stop, take out;
  * a thing here does not remember what it was made of, so it always gives the plain kinds, and has no quality;
  * mods on a gun are lost as in the game (InstalledModChance 0); the page says so before it goes in;
  * who takes a thing back out before its turn has it with the wear and the mods it had;
  * a place's station keeps what is in it while the player is away, and goes on working.

NOTHING IS LOST OR DOUBLED: a piece leaves the input in the same step in which its parts are in the output (or in the
overflow, which is saved too). Everything that can fail is done before that step; a fault leaves the thing where it was and
stops the station. Out of the station the backpack is filled first, and only what it took leaves the station.
Saved with the world (progress_save.world_register, part "salvage"), by "key@x,y" as upgrades.py does."""
from __future__ import annotations

import json
import logging
import math
import os
import random
from pathlib import Path

from . import inventory, item_catalog, prompts, shop_pages
from .trade import Refused, data as trade_data, find, name_of, pieces
from .. import switches

log = logging.getLogger("ds.salvage")

SWITCH, PLACES_SWITCH = "ALTA_SALVAGE", "ALTA_SALVAGE_PLACES"
DATA = Path(__file__).resolve().parents[2] / "data"
AT_HAND, REACH = 500.0, 350.0                            # as storage.py: for the commands, for F
STAND, LEAVE = 15_000.0, 19_500.0                        # as stations.py: when the station of a place comes and goes
APART = 100.0                                            # as stations.py: nearer than this it is the same station
EVERY = 1.0                                              # seconds between two looks
_data: dict | None = None


def _on(name: str) -> bool:
    return switches.on(name, other=True)


def enabled() -> bool:
    return _on(SWITCH)


def data() -> dict:
    global _data
    if _data is None:
        _data = json.loads((DATA / "salvage.json").read_text(encoding="utf-8"))
    return _data


# --- the game's arithmetic --------------------------------------------------------------------------------------------
def condition_of(keeper, key: str, now: float | None, life: float | None) -> float:
    """FN_Salvage_Condition, 0 to 1. `keeper`: durability.Durability or None; `now`, `life`: what is left (None: whole)."""
    most = keeper.most(key) if keeper is not None else 0.0
    if most <= 0 or now is None:
        return 1.0
    from .durability import LIFETIME_SCALAR, _round
    all_life = _round(most * float(keeper.items[key].get("lifetime_scalar") or LIFETIME_SCALAR))
    return min(1.0, (max(0.0, now) + max(0.0, life or 0.0)) / max(1.0, most + all_life))


def shares(key: str, count: float, condition: float, least: float, most: float) -> list[tuple[str, float]]:
    """[(thing, how many of it on average)] of FN_Salvage_RecipeReturns."""
    scale = (least + (most - least) * condition) / 100.0 if most > 0 else 0.0
    return [(back, each * max(1.0, count) * scale) for back, each in data()["items"].get(key, {}).get("salvage", ())]


def rolled(rows, rng) -> dict[str, float]:
    """Whole units, and the rest as a chance for one more."""
    out: dict[str, float] = {}
    for key, amount in rows:
        amount = round(amount, 9)                        # 0.75 * 8 must be 6 and not 5.999...
        n = math.floor(amount)
        n += rng.random() < amount - n
        if n > 0:
            out[key] = out.get(key, 0.0) + n
    return out


# --- what one station holds -------------------------------------------------------------------------------------------
class Piece:
    """A stack in the input: what it is, its wear and its mods."""

    def __init__(self, key: str, count: float, now=None, life=None, mods=()) -> None:
        self.key, self.count, self.now, self.life, self.mods = key, float(count), now, life, list(mods)

    def dump(self) -> list:
        return [self.key, self.count, self.now, self.life, self.mods]

    @classmethod
    def load(cls, row):
        key, count, now, life, mods = row
        if not isinstance(key, str) or not float(count) > 0:
            raise ValueError(f"no piece: {row!r}")
        return cls(key, float(count), None if now is None else float(now), None if life is None else float(life), [str(m) for m in mods])


class Machine:
    def __init__(self, key: str) -> None:
        from .storage import Box
        self.key, self.inputs, self.out, self.over = key, {}, Box(key), {}     # slot -> Piece; the output; {item: how many}
        self.running, self.active, self.done = False, None, 0.0    # the slot in work and its seconds so far

    def empty(self) -> bool:
        return not (self.inputs or self.out.slots or self.over)

    def dump(self) -> dict:
        return {"in": {str(s): p.dump() for s, p in self.inputs.items()}, "out": self.out.dump(), "over": dict(self.over),
                "running": self.running, "active": self.active, "done": round(self.done, 2)}

    @classmethod
    def load(cls, key: str, saved: dict):
        made = cls(key)
        made.inputs = {int(s): Piece.load(row) for s, row in saved["in"].items()}
        made.out.slots = {int(s): [str(k), float(n)] for s, (k, n) in saved["out"].items()}
        made.over = {str(k): float(n) for k, n in saved["over"].items() if float(n) > 0}
        made.active = int(saved["active"]) if saved["active"] is not None else None
        made.active = made.active if made.active in made.inputs else None
        made.running, made.done = bool(saved["running"]), max(0.0, float(saved["done"])) if made.active is not None else 0.0
        return made


class Bench:
    """All stations of one kind in a join; `trade` is trade.Trade. What the two kinds differ in stands here at the top;
    research.py has its own values. Takes over four questions of placing.py for its station and hands the others on."""
    KEY, PART, TAG = "salvage_station", "salvage", "SALVAGE"
    SLOTS_IN, SLOTS_OUT, ONE_EACH = 6, 18, False
    LEAST, MOST = 10.0, 75.0                             # RecipeReturnMinPercent, RecipeReturnPercent
    COMMAND, WORKING, START, STOP = "/salvage", "Breaking down", "Start breaking down", "Stop"
    WHAT = "takes things apart"

    def __init__(self, trade, server=None) -> None:
        self.trade, self.world, self.placing, self.server = trade, trade.world, trade.placing, server
        self.machines: dict[str, Machine] = {}           # "key@x,y" -> what it holds
        self.standing: dict[int, str] = {}               # the stations of the game's places: number -> place
        self.rng = getattr(trade, "rng", None) or random.Random()
        self._clock, self._full, self._turn = self.world.clock, False, 0
        placing = self.placing
        self._near, self._greeting, self._use, self._take = placing.near, placing.greeting, placing.use, placing.take
        placing.near, placing.greeting, placing.use, placing.take = self.near, self.greeting, self.use, self.take
        self.again()

    def again(self) -> None:
        """At every join: with a kept world (ALTA_WORLD_START) the trade stays and what a join planned goes with it (kept.py).
        The clock of the last look stays, so a station has worked on while nobody was there."""
        self._turn += 1
        turn = self._turn
        self.world.at(self.world.clock + EVERY, lambda: self._look(turn))

    # -- which one --
    def key_of(self, number) -> str | None:
        if number in self.standing:
            return self.KEY
        key = self.placing.up.get(number)
        if key is None:
            from . import stations                       # ALTA_STATIONS_MOST can stand one at a camp
            part = stations.of(self.trade)
            key = part.key_of(number) if part is not None else None
        return key

    def is_mine(self, number) -> bool:
        return number in self.world.things and self.key_of(number) == self.KEY

    def _where(self, number: int) -> str:
        x, y = self.world.things[number].place[:2]
        return f"{self.KEY}@{round(x)},{round(y)}"

    def machine(self, number: int) -> Machine:
        from . import lineup
        where = self._where(number)
        if where not in self.machines:
            self.machines[where] = Machine(self.KEY)
            if number in self.placing.up and not lineup.still(self.world.things[number]):      # OURS, as storage.py: what stood in one that is gone is in the next one
                here = {self._where(n) for n in (*self.placing.up, *self.standing) if self.is_mine(n)} | self._spots()
                left = next((w for w, m in self.machines.items() if w not in here and not m.empty()), None)
                if left is not None:
                    self.machines[where] = self.machines.pop(left)
        return self.machines[where]

    def at_hand(self) -> int:
        number = self.placing.near()
        if self.is_mine(number):
            return number
        at = self.world.player.position[:2]
        near = [(math.dist(at, self.world.things[n].place[:2]), n) for n in {*self.placing.up, *self.standing} if self.is_mine(n)]
        far, number = min(near, default=(math.inf, 0))
        if far > AT_HAND:
            raise Refused(f"no {name_of(self.KEY)} stands near you" + self._way(at))
        return number

    # -- what goes in --
    def _keeper(self):
        return getattr(self.server, "durability", None)

    @staticmethod
    def _mods():
        from . import weapon_mods
        return weapon_mods._active

    def fits(self, key: str) -> bool:
        return "salvage" in data()["items"].get(key, {})

    def seconds(self, piece: Piece) -> float:
        return 10.0                                      # DefaultTime; no thing of the game names a time of its own

    def _piece(self, entity: int, key: str, count: float) -> Piece:
        keeper, mods = self._keeper(), self._mods()
        row = keeper._row(entity, key) if keeper is not None else None
        return Piece(key, count, row and row["now"], row and row["life"], mods.on.get(entity, ()) if mods is not None else ())

    def choices(self) -> list[tuple[int, int, Piece]]:
        """[(slot, entity, piece)] of what in the backpack it takes: not what is locked or in the hand."""
        bag = self.trade.bag
        held = set(bag.in_hands()) if callable(getattr(bag, "in_hands", None)) else set()
        out = [(slot, entity, self._piece(entity, key, count)) for slot, (entity, key, count) in bag.slots.items()
               if self.fits(key) and slot not in bag.locked and entity not in held]
        return sorted(out, key=lambda row: (name_of(row[2].key).lower(), row[0]))

    def label(self, piece: Piece) -> str:
        keeper = self._keeper()
        most = keeper.most(piece.key) if keeper is not None else 0.0
        worn = f" ({round(100 * piece.now / most)}%)" if most > 0 and piece.now is not None and piece.now < most else ""
        return (pieces(piece.count, piece.key) if piece.count > 1 else name_of(piece.key)) + worn

    def condition(self, piece: Piece) -> float:
        return condition_of(self._keeper(), piece.key, piece.now, piece.life)

    def promise(self, piece: Piece) -> list[str]:
        """What the player reads before it goes in."""
        rows = shares(piece.key, piece.count, self.condition(piece), self.LEAST, self.MOST)
        return [f"- about {amount:.2g} {name_of(key)}" if amount < 10 else f"- about {round(amount)} {name_of(key)}" for key, amount in rows] \
            + (["- its mods are lost"] if piece.mods else [])

    def put(self, number: int, slot: int, entity: int) -> str:
        """A stack of the backpack into the first free slot. Raises Refused, and then nothing was moved."""
        self.trade.awake()
        machine, bag = self.machine(number), self.trade.bag
        row = next((r for r in self.choices() if r[:2] == (slot, entity)), None)
        if row is None:
            raise Refused("that is not in your backpack any more, or it is locked or in your hand")
        free = next((s for s in range(self.SLOTS_IN) if s not in machine.inputs), None)
        if free is None:
            raise Refused(f"{name_of(self.KEY)} has no room: start it, or take something out")
        from . import lawless_marks                      # ALTA_LAWLESS_ITEMS: the game's own filter of its input
        why = lawless_marks.no_use(entity, "this station")
        if why:
            raise Refused(why)
        piece, (_, key, there) = row[2], bag.slots[slot]
        if self.ONE_EACH and there > 1:
            piece.count = 1.0
            bag.slots[slot] = (entity, key, there - 1)
        else:
            del bag.slots[slot]
            self._forget(entity)
        machine.inputs[free] = piece
        self.trade.changed()
        log.info("[%s] %g %s into slot %d of %s", self.TAG, piece.count, key, free, self._where(number))
        return f"{self.label(piece)} is in the {name_of(self.KEY)}."

    def _forget(self, entity: int) -> None:
        keeper, mods = self._keeper(), self._mods()
        if keeper is not None:
            keeper.forget(entity)
        if mods is not None and entity in mods.on:
            for index in reversed(range(len(mods.on.pop(entity)))):
                try:
                    mods._unshow(entity, index)
                except Exception as ex:  # noqa: BLE001 - only the picture of the mod
                    log.warning("[%s] a mod is still shown: %s", self.TAG, ex)

    def back(self, number: int, slot: int) -> str:
        """A thing out of the input again, as it was."""
        machine = self.machine(number)
        piece = machine.inputs.get(slot)
        if piece is None:
            raise Refused("it is not in there any more")
        if machine.active == slot:
            raise Refused(f"stop first: {name_of(piece.key)} is in work")
        self._give(piece.key, piece.count)               # raises when there is no room: then it is still in the station
        del machine.inputs[slot]
        waiting = getattr(self.trade.giver, "waiting", ())
        entity = waiting[-1][0] if waiting and waiting[-1][1] == piece.key else None
        try:
            if entity is not None and self._keeper() is not None and piece.now is not None:
                self._keeper()._put(entity, piece.key, piece.now, piece.life or 0.0)
            if entity is not None and self._mods() is not None and piece.mods:
                self._mods().on[entity] = list(piece.mods)
        except Exception:  # noqa: BLE001 - the thing itself is back
            log.exception("[%s] the wear of %s could not be put back", self.TAG, piece.key)
        self.trade.changed()
        return f"{self.label(piece)} is back in your backpack."

    # -- what comes out --
    def _give(self, key: str, count: float) -> None:
        try:
            self.trade.giver.give(key, float(count))
        except Refused:
            raise
        except Exception as ex:  # noqa: BLE001 - no room, no numbers left: nothing was given
            raise Refused(f"not taken: {ex}") from None

    def _room(self, key: str) -> float:
        """How many of a thing the backpack takes, reckoned as give.Giver.give does."""
        bag, giver = self.trade.bag, self.trade.giver
        most = inventory.ITEMS[key].get("max_stack") or item_catalog.rows().get(key, {}).get("stack") or 1
        free = bag.kind["slot_count"] - len(bag.slots) - len(getattr(giver, "waiting", ()))
        return max(0, free) * most + sum(max(0.0, most - n) for _, k, n in bag.slots.values() if k == key)

    def take_out(self, number: int, item: str | None = None) -> str:
        """Parts into the backpack, one kind or all: as many as have room. What has none stays in the station."""
        machine = self.machine(number)
        there = machine.out.items()
        wanted = there if item is None else {k: n for k, n in there.items() if k == item}
        if not wanted:
            raise Refused(f"there is nothing to take out of the {name_of(self.KEY)}")
        got, why = {}, ""
        for key, count in wanted.items():
            room = min(count, math.floor(self._room(key)))
            if room < 1:
                why = why or "your backpack is full"
            while room > 0:                              # stack by stack: each is here or there, never both
                part = min(room, inventory.ITEMS[key].get("max_stack") or item_catalog.rows().get(key, {}).get("stack") or 1)
                try:
                    self._give(key, part)
                except Refused as ex:
                    why = str(ex)
                    break
                machine.out.take(key, part)
                got[key] = got.get(key, 0) + part
                room -= part
        self._settle(machine)                            # what waited outside goes in
        self.trade.changed()
        if not got:
            raise Refused(why)
        log.info("[%s] out of %s: %s", self.TAG, self._where(number), got)
        left = sum(machine.out.items().values()) if item is None else 0
        return f"Taken: {', '.join(pieces(n, k) for k, n in got.items())}." + (" The rest has no room in your backpack." if left else "")

    # -- the work --
    def start(self, number: int) -> str:
        self.trade.awake()
        machine = self.machine(number)
        self._settle(machine)
        if machine.over:
            raise Refused("the output is full: take something out first")
        if not machine.inputs:
            raise Refused("put something in first")
        machine.running = True
        return f"{self.WORKING}: {self._left_text(machine)}."

    def stop(self, number: int) -> str:
        machine = self.machine(number)
        if not machine.running and machine.active is None:
            raise Refused("it is not working")
        machine.running, machine.active, machine.done = False, None, 0.0
        return "Stopped. What was not finished is still in it."

    def left(self, machine: Machine) -> float:
        """Seconds until everything in it is done."""
        return max(0.0, sum(self.seconds(p) for p in machine.inputs.values()) - machine.done)

    def _left_text(self, machine: Machine) -> str:
        return time_text(self.left(machine))

    def results(self, piece: Piece) -> dict[str, float]:
        """What one stack gives. It may raise: nothing has changed yet then. (InstalledModChance 0: no mod comes back.)"""
        return rolled(shares(piece.key, piece.count, self.condition(piece), self.LEAST, self.MOST), self.rng)

    def _settle(self, machine: Machine) -> None:
        """The overflow into the output as far as there is room."""
        for key in list(machine.over):
            machine.over[key] -= machine.out.put(key, machine.over[key], self.SLOTS_OUT)
            if machine.over[key] <= 0:
                del machine.over[key]

    def _finish(self, machine: Machine) -> None:
        from .storage import Box
        slot = machine.active
        piece = machine.inputs[slot]
        got = self.results(piece)
        strange = [k for k in got if k not in inventory.ITEMS]
        if strange:
            raise ValueError(f"the server cannot give {strange}")
        out, over = Box(self.KEY), dict(machine.over)
        out.slots = {s: list(row) for s, row in machine.out.slots.items()}
        for key, n in got.items():
            rest = n - out.put(key, n, self.SLOTS_OUT)
            if rest > 0:
                over[key] = over.get(key, 0.0) + rest
        inputs = {s: p for s, p in machine.inputs.items() if s != slot}
        # from here on nothing can fail: the thing is gone and its parts are there in one step
        machine.inputs, machine.out, machine.over, machine.active, machine.done = inputs, out, over, None, 0.0
        log.info("[%s] %g %s (condition %.2f) gave %s", self.TAG, piece.count, piece.key, self.condition(piece), got)
        self.finished(piece, got)

    def finished(self, piece: Piece, got: dict) -> None:
        self.trade.say(f"{name_of(self.KEY)}: {self.label(piece)} gave "
                       + (", ".join(pieces(n, k) for k, n in got.items()) or "nothing usable") + ".")

    def _work(self, machine: Machine, seconds: float) -> bool:
        """`seconds` go by. -> something was finished."""
        done = False
        while machine.running:
            if machine.active is None:
                self._settle(machine)
                slot = min(machine.inputs, default=None)
                if slot is None or machine.over:         # READ [79], [83]: nothing to do, or no room: it stands still
                    machine.running = False
                    return True
                machine.active, machine.done = slot, 0.0
            need = self.seconds(machine.inputs[machine.active]) - machine.done
            if seconds < need:
                machine.done += seconds
                return done
            seconds -= need
            self._finish(machine)
            done = True
        return done

    def _look(self, turn: int) -> None:
        """Once a second: the work goes on, the stations of the places come and go."""
        if turn != self._turn:
            return                                       # a later join has its own
        self.world.at(self.world.clock + EVERY, lambda: self._look(turn))
        seconds, self._clock = max(0.0, self.world.clock - self._clock), self.world.clock
        done = False
        for where, machine in list(self.machines.items()):
            try:
                done |= self._work(machine, seconds)
            except Exception:  # noqa: BLE001 - the thing is still in its slot
                log.exception("[%s] %s stopped, nothing was taken", self.TAG, where)
                machine.running, machine.active, machine.done = False, None, 0.0
                self.trade.say(f"The {name_of(self.KEY)} stopped: what was in it is still there.")
                done = True
        if done:
            self._show_again()
        try:
            self._come_and_go()
            self._buttons()
        except Exception as ex:  # noqa: BLE001 - the player comes first
            if not self._full:
                self._full = True
                log.warning("[%s] the stations of the places: %s: %s", self.TAG, type(ex).__name__, ex)

    def _show_again(self) -> None:
        from . import shop_window
        window = shop_window._now
        if window is not None and window.trade is self.trade and window.open and getattr(window.page, "bench", None) is self:
            window.fill()

    # -- where the game has them --
    def places(self) -> list[tuple]:
        return places() if _on(PLACES_SWITCH) else []

    def _spots(self) -> set:
        return {f"{self.KEY}@{round(x)},{round(y)}" for _, x, y, _, _ in self.places()}

    def _way(self, at) -> str:
        near = min(((math.dist(at, (x, y)), x, y, name) for name, x, y, _, _ in self.places()), default=None)
        return "" if near is None else f"; the nearest is {near[0] / 100:.0f} m away ({near[3]}, {near[1]:.0f} {near[2]:.0f})"

    def _come_and_go(self) -> None:
        if self.world.player is None:
            return
        at = self.world.player.position[:2]
        for name, x, y, z, yaw in self.places():
            number, far = next((n for n, p in self.standing.items() if p == name), None), math.dist(at, (x, y))
            if number is not None and (far > LEAVE or number not in self.world.things):
                if number in self.world.things:
                    self.world.remove_thing(number)
                del self.standing[number]
            elif number is None and far <= STAND:
                from . import loot
                from .placing import picture
                if any(math.dist((x, y), t.place[:2]) < APART and self.is_mine(n) for n, t in list(self.world.things.items())):
                    continue                             # stations.py (ALTA_STATIONS_MOST) stood the same one there first
                spawn = loot._spawn(loot.BAG_CARRIER, picture(trade_data()["placed"][self.KEY]), (x, y, z), yaw)
                try:
                    number = self.world.add_thing(spawn).number
                except ValueError as ex:                 # no room in the messages now: the next look tries again
                    if not self._full:
                        self._full = True
                        log.warning("[%s] the station of %s waits: %s", self.TAG, name, ex)
                    continue
                self.standing[number] = name
                log.info("[%s] the station of %s is entity %d at %.0f,%.0f,%.0f", self.TAG, name, number, x, y, z)

    def _buttons(self) -> None:
        """The game's own "F" at the station (prompts.py, the kind its other stations have). Nothing without ALTA_PROMPTS."""
        for number in (*self.placing.up, *self.standing):
            if self.is_mine(number) and prompts.on() and prompts.shown(self.world, number) is None:
                named = prompts._file("prompt_names.json").get(name_of(self.KEY))
                prompts.show(self.world, number, "station", tuple(named) if named else None)

    # -- the hooks of placing.py --
    def near(self) -> int | None:
        return self._near() or self.trade.in_front({n: 1 for n in self.standing}, REACH)

    def greeting(self, number: int) -> str:
        return f"{name_of(self.KEY)}: F {self.WHAT}" if self.is_mine(number) else self._greeting(number)

    def use(self, number: int) -> str:
        return self.text(number) if self.is_mine(number) else self._use(number)

    def take(self, number: int) -> str:
        if number in self.standing:
            raise Refused(f"the {name_of(self.KEY)} belongs to this place: it stays")
        if not self.is_mine(number):
            return self._take(number)
        machine = self.machine(number)
        if not machine.empty():                          # READ: PickupBlockedNotEmpty
            raise Refused(f"take everything out of the {name_of(self.KEY)} first")
        where = self._where(number)
        said = self._take(number)
        self.machines.pop(where, None)
        return said

    # -- the page and the chat --
    def page(self, window, number):
        """HOOK shop_pages.also: the page of this station; None for any other thing."""
        return StationPage(window, number, self) if self.is_mine(number) else None

    def text(self, number: int) -> str:
        machine = self.machine(number)
        inside = ", ".join(self.label(p) for _, p in sorted(machine.inputs.items())) or "nothing"
        out = ", ".join(pieces(n, k) for k, n in machine.out.items().items()) or "nothing"
        return (f"{name_of(self.KEY)} ({len(machine.inputs)} of {self.SLOTS_IN} slots): {inside}. Ready to take: {out}."
                + (f" {self.WORKING}, {self._left_text(machine)} left." if machine.running else "")
                + (" The output is full." if machine.over else "") + f"\n{self.COMMAND} put axe, start, stop, take, back axe.")

    def command(self, rest: str) -> str:
        """/salvage and /research: put <thing>, start, stop, take [thing], back <thing>; alone what is in it."""
        word, _, more = rest.strip().partition(" ")
        number = self.at_hand()
        machine = self.machine(number)
        if word == "put":
            rows = self.choices()
            if not rows:
                raise Refused("you carry nothing it takes")
            key = find(more, dict.fromkeys(p.key for _, _, p in rows))
            slot, entity, _ = next(r for r in rows if r[2].key == key)
            return self.put(number, slot, entity)
        if word == "back":
            key = find(more, dict.fromkeys(p.key for p in machine.inputs.values()))
            slots = [s for s, p in machine.inputs.items() if p.key == key]
            return self.back(number, next((s for s in slots if s != machine.active), slots[0]))
        if word == "take":
            return self.take_out(number, None if more in ("", "all") else find(more, machine.out.items()))
        if word in ("start", "stop"):
            return getattr(self, word)(number)
        if word:
            raise Refused(f"{self.COMMAND} put axe, start, stop, take, back axe")
        return self.text(number)

    # -- saving --
    def dump(self) -> dict:
        return {"machines": {where: m.dump() for where, m in self.machines.items() if not m.empty()}}

    def load(self, saved) -> None:
        """What cannot be read raises: progress_save.py then leaves it in the file."""
        self.machines = {str(where): Machine.load(self.KEY, row) for where, row in saved["machines"].items()}
        self._clock = self.world.clock


def time_text(seconds: float) -> str:
    if seconds < 90:
        return f"{math.ceil(seconds)} s"
    minutes = math.ceil(seconds / 60)
    return f"{minutes} min" if minutes < 90 else f"{minutes // 60} h {minutes % 60} min"


# --- the page in the shop's window ------------------------------------------------------------------------------------
class StationPage(shop_pages.Page):
    def __init__(self, window, number: int, bench: Bench) -> None:
        super().__init__(window, number)
        self.bench, self.sure = bench, False

    def title(self) -> str:
        return name_of(self.bench.KEY)

    def lines(self) -> list:
        from .shop_pages import Line
        bench, number = self.bench, self.number
        machine, out = bench.machine(number), []
        if machine.over:
            out.append(Line("The output is full: take something out"))
        made = machine.out.items()
        if len(made) > 1:
            out.append(Line("Take everything", act=lambda: bench.take_out(number)))
        out += [Line(f"Take {pieces(n, k)}", act=lambda k=k: bench.take_out(number, k), short=f"Take {name_of(k)}") for k, n in made.items()]
        for slot, piece in sorted(machine.inputs.items()):
            if slot == machine.active:
                out.append(Line(f"{bench.WORKING}: {bench.label(piece)}", short=f"{bench.WORKING}: {name_of(piece.key)}"))
            else:
                out.append(Line(f"Take back {bench.label(piece)}", act=lambda s=slot: bench.back(number, s), short=f"Take back {name_of(piece.key)}"))
        return out or [Line("It is empty")]

    def fixed(self) -> list:
        from .shop_pages import Line
        bench, number = self.bench, self.number
        machine, out = bench.machine(number), []
        if machine.running:
            out.append(Line(f"{bench.STOP}: right click again to be sure" if self.sure else bench.STOP, act=self._stop))
        elif machine.inputs:
            out.append(Line(bench.START, act=lambda: bench.start(number)))
        if len(machine.inputs) < bench.SLOTS_IN:
            out.append(Line(f"Put something in ({len(machine.inputs)} of {bench.SLOTS_IN} used) >",
                            go=lambda: self.window.turn(PutInPage(self)), short="Put something in >"))
        return out

    def _stop(self) -> str:
        if self.bench.ONE_EACH and not self.sure:        # READ: ConfirmStop is true for research only
            self.sure = True
            raise Refused("The progress is lost. A right click again stops it.")
        self.sure = False
        return self.bench.stop(self.number)


class PutInPage(shop_pages.Page):
    def __init__(self, of: StationPage) -> None:
        super().__init__(of.window, of.number)
        self.of, self.bench, self.chosen = of, of.bench, None

    def title(self) -> str:
        return f"Into: {self.of.title()}"

    def lines(self) -> list:
        from .shop_pages import Line
        out = []
        for slot, entity, piece in self.bench.choices():
            chosen = entity == self.chosen
            out.append(Line(f"Put in {self.bench.label(piece)}", act=lambda s=slot, e=entity: self.bench.put(self.number, s, e),
                            pick=lambda e=entity: setattr(self, "chosen", e), chosen=chosen, short=f"Put in {name_of(piece.key)}"))
            if chosen:
                out += [Line(text) for text in self.bench.promise(piece)]
        return out or [Line("You carry nothing it takes")]

    def fixed(self) -> list:
        return [self.back("Back to the station", self.of)]


# --- the places -------------------------------------------------------------------------------------------------------
_places: list | None = None


def places() -> list[tuple]:
    """[(name, x, y, z, yaw)] of the game's own salvage stations. READ: the layouts of its places (emulator_out/swarm2/npcs/
    data/poi_placements.json, as stations.py) and where those places are (data/poi_places.json)."""
    global _places
    if _places is None:
        from . import stations
        points, out = json.loads((DATA / "poi_places.json").read_text(encoding="utf-8"))["points"], []
        for kind, rows in stations.layouts().items():
            for key, lx, ly, lz, turn in rows:
                for n, (px, py, pz, pyaw) in enumerate(points.get(kind, ()) if key == Bench.KEY else ()):
                    x, y = stations.turned((px, py), pyaw, lx, ly)
                    out.append((f"{kind} {n + 1}", x, y, round(pz + lz, 1), round((pyaw + turn + 180.0) % 360.0 - 180.0, 1)))
        _places = out
    return _places


# --- what the other modules call --------------------------------------------------------------------------------------
_pages: dict = {}                                        # one page function for each kind, however many joins there are


def page_of(kind: str):
    """The function shop_pages.also takes: it asks the bench of the trade the window belongs to."""
    if kind not in _pages:
        def page(window, number):
            part = getattr(window.trade, kind, None)
            return part.page(window, number) if part is not None else None
        _pages[kind] = page
    return _pages[kind]


def join(server, bench) -> Bench | None:
    """For salvage.joined and research.joined: one Bench for a trade, its page and its save."""
    trade = getattr(server, "trade", None)
    if trade is None:
        return None
    data()                                               # a file that cannot be read stops it here, before anything is hooked
    made = getattr(trade, bench.PART, None)
    first = made is None
    if first:
        made = bench(trade, server)
        setattr(trade, bench.PART, made)
        shop_pages.also(thing=page_of(bench.PART))
    else:
        made.standing = {n: p for n, p in made.standing.items() if n in trade.world.things}
        made.again()
    made.server = server
    from . import progress_save
    world = progress_save.world_register(server)
    if world is not None:
        progress_save.keep(world, bench.PART, made.dump, made.load if first else lambda saved: None)      # it lived on: newer than the file
    log.info("[%s] on%s", bench.TAG, "" if world is not None else "; what is in a station is not saved (no saved game)")
    return made


def of(trade) -> Bench | None:
    return getattr(trade, Bench.PART, None)


def joined(server) -> Bench | None:
    """For ds/server.py, by name, after "upgrades"."""
    return join(server, Bench) if enabled() else None
