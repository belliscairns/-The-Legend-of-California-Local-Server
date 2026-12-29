"""Two events for the lawless, the Outlaw Strongbox and the Contraband Caches, and the words of the switch for all three of the new events.

  ALTA_EVENTS=strongbox,caches,wagon     which of the world's events come: these two, and the wagon train (wagon_train.py); 1 is all three
  ALTA_EVENT_LOOKS=blast,wagon           forms that were NEVER SENT, so off: the bang of dynamite when the strongbox goes off, the wagons' meshes

NOT SEEN in the game yet: offline only (tests/test_lawless_events.py). They need ALTA_LAWLESS=1, ALTA_TOWN_CHESTS=1 and ALTA_LOOT. No new
form: boxes that the game was sent before, the events' banner, their mark on the map.

READ (reader/out: DR_WorldEventManager, DR_Component_WorldEvent_PVPCrate, DR_WorldEvent_PVPChests, STUI_LootTable_WorldEvent_PvP_Crate):
  both         have a clock of their own, 30 to 70 minutes; they take turns, and the pause begins when the one before is gone
  strongbox    at a settlement in lawless land of danger 2 or more, told at once. One lights its fuse; after ten minutes it goes off (420, all of it
               within 2 m, a tenth at 8 m) and can be looted, which takes 5 seconds. It goes 60 s after it was looted, or after four hours when
               nobody was within 100 m for 60 s
  caches       at a medium or large settlement of danger 2 or more, told 15 minutes before; then the place is lawless for ten minutes and
               caches of 1 to 3 contraband stand in it
OURS: the settlement is at most 6 km from the player; where in it things stand (the game's own points are not in our data: here the free ones of
the other chests' places); how many caches; the red line ten seconds before it goes off; the strongbox looks like a Stronghold Chest (its own
mesh has no number that is known). Not made: that the blast throws one down; its sound without the word blast.
SAVED with the world, as seconds left: the fuse burns on only while the player is in."""
from __future__ import annotations

import logging
import math
from types import SimpleNamespace

from . import lawless, loot as loot_, town_chests
from .world_events import Event
from .. import switches

log = logging.getLogger("ds.events.lawless")

SWITCH, LOOKS = "ALTA_EVENTS", "ALTA_EVENT_LOOKS"
KINDS = "strongbox", "caches", "wagon"
PAUSE = 1_800.0, 4_200.0                                 # READ
REACH = 600_000.0                                        # OURS
NEAR = 10_000.0                                          # READ
ICON = 5938
# the strongbox
FUSE, OPENS, LOOTED, LIVES, LONELY = 600.0, 5.0, 60.0, 14_400.0, 60.0         # READ, seconds
BLAST = SimpleNamespace(damage=420.0, inner=200.0, outer=800.0, at_outer=0.1)  # READ
STAYS = 350.0                                            # OURS: who opens it does not go farther (as bunker.py)
BOX, LOOK, TABLE = "Outlaw Strongbox", "poi_main_chest", "LootTable_WorldEvent_PvP_Crate"
SHOW, HIDE, RETRY = 7_000.0, 9_000.0, 5.0                # OURS
FOUND, PRESS = "An Outlaw Strongbox was found: open your map", "Outlaw Strongbox: press F to light its fuse"
LIT, LAST = "The fuse burns: ten minutes until it goes off", "The fuse is nearly through: get away from it"
OPEN, STAY = "The Outlaw Strongbox is open: loot it", "Stay close to it until it is done"
# the caches
SOON, ACTIVE = 900.0, 600.0                              # READ
MANY = {"medium": 8, "large": 12}                        # OURS
APART, SHOWN, SPARE = 1_200.0, 4, 3_000                  # OURS: units; at once in the game; bits kept free of animals
RADIUS = {"medium": 12_000.0, "large": 18_000.0}         # OURS: 1.5 times town_chests.RADIUS, so that every cache lies in it
COMING, UNDERWAY = "Contraband Caches are coming soon: open your map", "Contraband Caches: loot them within ten minutes"
MINUTE, GONE = "Contraband Caches: one more minute", "The Contraband Caches are gone"


def words() -> set:
    """What ALTA_EVENTS asks for. A word nobody knows is left out."""
    text = switches.text(SWITCH).strip().lower()
    if switches.is_on(text):
        return set(KINDS)
    return {word.strip() for word in text.split(",")} & set(KINDS)


def looks() -> set:
    """ALTA_EVENT_LOOKS: forms that were never sent. Only the words count, 1 is nothing."""
    return {word.strip() for word in switches.text(LOOKS).lower().split(",")} & {"blast", "wagon"}


class Turns(Event):
    """What the two have in common."""
    exclusive, pause = False, PAUSE

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self.place = None                                # SimpleNamespace(key, name, tier, at, yaw)

    chests = property(lambda self: getattr(self.world, "town_chests", None))
    loot = property(lambda self: getattr(self.hub.server, "loot", None))
    at_key = property(lambda self: self.place.key if self.place is not None else "")
    combat = property(lambda self: getattr(self.hub.server, "combat", None))

    def missing(self) -> str:
        if lawless.now() is None:
            return f"{self.name} needs ALTA_LAWLESS=1"
        return "" if self.chests is not None and self.loot is not None else f"{self.name} needs ALTA_TOWN_CHESTS=1 and ALTA_LOOT"

    def _other(self):
        return next((e for e in self.hub.events if isinstance(e, Turns) and e is not self), None)

    def _due(self, dt: float) -> bool:
        """The clock of whose turn it is runs."""
        other = self._other()
        if other is not None and (other.phase or getattr(self.hub, "turn", "") == other.word):
            return False
        self.wait -= dt
        return self.wait <= 0 and self.hub.settled(60.0) and self.hub.standing()

    def _next_turn(self) -> None:
        other = self._other()
        self.hub.turn = other.word if other is not None else self.word
        for one in (self, other) if other is not None else (self,):
            one.wait = self.rng.uniform(*self.pause)

    def _free(self) -> list:
        """The settlements where nothing else goes on."""
        busy = {getattr(e, "at_key", "") for e in self.hub.events if e.phase}
        return [p for p in self.chests.places if (p.tier or 1) > 1 and p.key not in busy and p.what != "outpost"]

    def _spots(self, place) -> list:
        """[(at, yaw)] of places for a chest there that no chest of the settlement has."""
        from .townsfolk import _turned
        lists, tc = town_chests.layouts().get(place.kind) or {}, self.chests
        used = [s.at for s in tc.spots.get(place.key) or tc.filled(place)]
        rows = [_turned(place, *spot) for word in ("main", "generic") for spot in lists.get(word) or ()]
        return [row for row in rows if all(math.dist(row[0], at) > 250.0 for at in used)]

    def _marked(self, title: str) -> None:
        self.hub.marks.wanted[self.word] = tuple(self.place.at), ICON, title

    def _where(self, x: float, y: float) -> str:
        from .outposts import far, way
        return f"{far((x, y), self.place.at)} to the {way((x, y), self.place.at)}"

    def _seed(self) -> str:
        return str(getattr(getattr(self.world, "outposts", None), "seed", ""))

    def _place_row(self) -> dict:
        p = self.place
        return {"seed": self._seed(), "key": p.key, "name": p.name, "tier": p.tier, "at": [round(v, 1) for v in p.at], "yaw": round(p.yaw, 1)}

    def _read_place(self, row: dict):
        if row["seed"] != self._seed():
            raise ValueError("it is of another world")
        at = tuple(float(v) for v in row["at"])
        if len(at) != 3 or not all(math.isfinite(v) for v in at):
            raise ValueError("it has no place")
        return SimpleNamespace(key=str(row["key"]), name=str(row["name"]), tier=int(row["tier"]), at=at, yaw=float(row["yaw"]),
                               kind="Cache", what="cache", source="own")

    def dump(self) -> dict:
        return {**super().dump(), "turn": getattr(self.hub, "turn", "") == self.word}

    def load(self, saved: dict) -> None:
        super().load(saved)
        if saved.get("turn"):
            self.hub.turn = self.word


class Strongbox(Turns):
    name, word = "outlaw strongbox", "strongbox"

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self._clear()

    def _clear(self) -> None:
        self.phase, self.place = "", None                # "waits", "burns", "ready"
        self.left = self.age = self.lonely = 0.0
        self.work: float | None = None                   # seconds until it is open
        self.box = self.number = self._of = None         # loot.Box, its thing, and the loot.Loot that has it
        self.not_before = 0.0
        self.told: set = set()
        self.empty: float | None = None                  # seconds since there is nothing left in it

    def joined(self) -> None:
        self._hide()
        self.work, self.told = None, self.told & {"found", "last"}

    # -- four times a second --
    def step(self, dt: float, x: float, y: float) -> None:
        if not self.phase:
            if self._due(dt):
                rows = [p for p in self._rows() if math.dist(p.at[:2], (x, y)) <= REACH]
                if not rows or not self._begin(self.rng.choice(rows)):
                    self.wait = 300.0
            return
        if "found" not in self.told and self.hub.settled(20.0):
            self.told.add("found")                       # also in the next join
            self.hub.tell(FOUND, loud=True)
        self.age += dt
        far = math.dist(self.world.player.position, self.place.at)
        self.lonely = self.lonely + dt if far > NEAR else 0.0
        if self.phase == "burns":
            self.left -= dt
            if self.left <= 10.0 and far <= 1_500.0 and "last" not in self.told:
                self.told.add("last")
                self._red(LAST)
            if self.left <= 0:
                self._goes_off()
        self._working(dt, far)
        if self.box is not None and self.box.holds is not None and not self.box.holds and not self.box.busy:
            self.empty = (self.empty or 0.0) + dt
            if self.empty >= LOOTED:
                return self.stop()
        if self.age >= LIVES and self.lonely >= LONELY:
            return self.stop()
        if far > HIDE:
            self._hide()
        elif far <= SHOW:
            self._show(far)
            if self.phase == "waits" and far <= 1_000.0:
                self._once(PRESS)

    def _rows(self) -> list:
        land = lawless.now()
        return [p for p in self._free() if land.land_at(*p.at[:2])]

    def _begin(self, place) -> bool:
        spots = self._spots(place)
        if not spots:
            return False
        at, yaw = self.rng.choice(spots)
        self._clear()
        self.place = SimpleNamespace(key=place.key, name=place.name, tier=place.tier or 1, at=tuple(at), yaw=yaw)
        self.phase = "waits"
        self._marked(BOX)
        log.info("[STRONGBOX] at %s (danger %d), %.0f,%.0f,%.0f", place.name, self.place.tier, *at)
        return True

    @staticmethod
    def _red(text: str) -> None:
        from . import red_message
        red_message.say(text, 5.0)

    def _once(self, text: str) -> None:
        if text not in self.told:
            self.told.add(text)
            self.hub.tell(text)

    # -- the box --
    def _show(self, far: float) -> None:
        loot = self.loot
        if self.number is not None and self.number in self.world.things and self._of is loot:
            return
        self._hide()
        if far < 150.0 or self.world.clock < self.not_before:            # it is solid: none comes where the player stands
            return
        try:
            number = loot.add_box(LOOK, self.place.at, self.place.yaw)
        except Exception as ex:  # noqa: BLE001 - no room in the message: tried again
            self.not_before = self.world.clock + RETRY
            log.info("[STRONGBOX] cannot be there yet: %s: %s", type(ex).__name__, ex)
            return
        box, row = loot.boxes[number], loot_.data()["containers"].get("DCR_LootContainer_WorldEvent_PVPCrate") or {}
        box.name, box.table, box.tables, box.tier, box.stays = BOX, TABLE, (TABLE,), self.place.tier, True
        box.thing, box.ident = row.get("path") or box.thing, f"strongbox {self.place.at[0]:.0f},{self.place.at[1]:.0f}"
        box.locked, box.of_town = self._press, True      # of_town: local_world.py does not save it, this file does
        if self.box is not None:                         # opened before: what was left in it
            box.holds, box.extras = self.box.holds, self.box.extras
        self.box, self.number, self._of = box, number, loot

    def _hide(self) -> None:
        if self.number is not None:
            getattr(self._of, "boxes", {}).pop(self.number, None)
            self.world.remove_thing(self.number)
            if self.box is not None:
                self.box.busy = False
        self.number = self._of = None

    def _press(self) -> str:
        """HOOK loot.Loot.open: "" opens it, a sentence says why not."""
        if self.phase == "waits":
            self.phase, self.left = "burns", FUSE
            self.hub.tell(LIT, loud=True)
            log.info("[STRONGBOX] the fuse burns")
            return "the fuse burns, it goes off in 10 minutes"
        if self.phase == "burns":
            return f"it goes off in {max(1, math.ceil(self.left / 60.0))} minutes" if self.left > 60 else f"it goes off in {math.ceil(self.left)} seconds"
        if self.work is None:
            self.work = OPENS
            self.hub.tell(STAY)
        return "" if self.work <= 0 else f"stay here for {math.ceil(self.work)} seconds"

    def _working(self, dt: float, far: float) -> None:
        if self.work is None or self.box is None or self.box.holds is not None:
            return
        if far > STAYS or not self.hub.standing():
            self.work = None
            return
        self.work -= dt
        if self.work <= 0 and self.number in getattr(self._of, "boxes", {}):
            self._of.open(self.number)
            if self.box.holds is None:                   # it could not be rolled: the next press begins anew
                self.work = None

    def _goes_off(self) -> None:
        from . import people, throwing
        self.phase, self.left = "ready", 0.0
        log.info("[STRONGBOX] it goes off")
        at, c = self.place.at, self.combat
        if "blast" in looks():
            from . import sound
            sound.play(self.world, throwing.BANG, at)
        if c is not None:
            for number, thing in list(self.world.things.items()):
                damage = throwing.blast_damage(BLAST, math.dist(thing.place, at)) if number not in c.dead else 0.0
                if damage > 0 and c.full_health(thing) > 0:
                    away = tuple(q - p for p, q in zip(at, thing.place))
                    size = math.dist(at, thing.place) or 1.0
                    c.strike(number, c._felt(number, damage), False, tuple(v / size for v in away))
                    log.info("[STRONGBOX] it hits %s", people.name_of(thing.key))
            c._alarm("shot", at, None)                   # everybody hears it
            if getattr(c, "bandits", None):
                c.bandits.heard(at)
        own = throwing.blast_damage(BLAST, math.dist(self.world.player.position, at))
        if own > 0 and self.hub.standing():
            self.world.hurt(own, "the strongbox went off", "blast")
        self.hub.tell(OPEN, loud=True)

    def stop(self) -> None:
        self._hide()
        self.hub.marks.wanted.pop(self.word, None)
        self._clear()
        self._next_turn()

    # -- the command --
    def start(self, x: float, y: float) -> str:
        rows = sorted(self._rows(), key=lambda p: math.dist(p.at[:2], (x, y)))
        if not any(self._begin(p) for p in rows[:20]):
            raise ValueError("no settlement in lawless land has a place for the strongbox")
        return f"The Outlaw Strongbox stands at {self.place.name}, {self._where(x, y)}. Its fuse burns ten minutes."

    def says(self) -> str:
        if not self.phase:
            return f"Outlaw strongbox: after {max(0.0, self.wait) / 60:.0f} more minutes of play, when it is its turn."
        return f"Outlaw strongbox: at {self.place.name}, " + {
            "waits": "its fuse is not lit.", "burns": f"it goes off in {self.left:.0f} seconds.", "ready": "it is open."}[self.phase]

    # -- saving --
    def dump(self) -> dict:
        out = super().dump()
        if self.phase:
            out["now"] = {**self._place_row(), "phase": self.phase, "left": round(self.left, 1), "age": round(self.age, 1)}
            if self.box is not None and self.box.holds is not None:
                out["now"].update(holds=dict(self.box.holds), extras={key: dict(v) for key, v in self.box.extras.items()})
        return out

    def load(self, saved: dict) -> None:
        super().load(saved)
        now = saved.get("now")
        if not isinstance(now, dict):
            return
        place = self._read_place(now)
        if now["phase"] not in ("waits", "burns", "ready"):
            raise ValueError(f"{now['phase']!r} is no state of it")
        left, age = min(max(0.0, float(now["left"])), FUSE), max(0.0, float(now["age"]))
        self._clear()
        self.place, self.phase, self.left, self.age = place, now["phase"], left, age
        if isinstance(now.get("holds"), dict):
            self.box = loot_.Box(BOX, TABLE, holds={str(key): float(n) for key, n in now["holds"].items()})
            self.box.extras = dict(now.get("extras") or {})
        self._marked(BOX)


class Chests(town_chests.TownChests):
    """The caches of the event: one settlement with these places."""

    def __init__(self, world, loot, outposts, seed: str, place, spots: list) -> None:
        self.its = [tuple(spot) for spot in spots]
        self.rows = [place]
        super().__init__(world, loot, outposts, seed)
        self.size = {"Cache": "large"}                   # how far round the middle they may lie

    def use(self, outposts) -> None:
        self.outposts, self.places = outposts, self.rows

    def most(self) -> int:
        return SHOWN

    def filled(self, place) -> list:
        return [town_chests.Spot(f"cache:{n}", "cache", lawless.CACHE, tuple(at), yaw, once=True) for n, (at, yaw) in enumerate(self.its)]


class Caches(Turns):
    name, word = "contraband caches", "caches"

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self.left, self.radius = 0.0, 0.0                # seconds
        self.its: Chests | None = None
        self.count, self._spare, self._untold, self._minute = 0, False, False, False

    def missing(self) -> str:
        return super().missing() or ("" if lawless.CACHE in loot_.boxes() else "contraband caches need data/loot_tables.json")

    def joined(self) -> None:
        if self.its is not None:                         # the next game has its own Loot
            place, spots, saved = self.place, self.its.its, self.its.dump()
            self._put_away()
            self._chests(place, spots)
            self.its.load(saved)
        self._untold = bool(self.phase)

    def _chests(self, place, spots: list) -> None:
        self.its = Chests(self.world, self.loot, self.world.outposts, self._seed(), place, spots)
        self.count = len(spots)

    # -- four times a second --
    def step(self, dt: float, x: float, y: float) -> None:
        if not self.phase:
            if self._due(dt):
                rows = [p for p in self._rows() if math.dist(p.at[:2], (x, y)) <= REACH]
                if not rows or not self._announce(self.rng.choice(rows), SOON):
                    self.wait = 300.0
            return
        if self._untold and self.hub.settled(25.0):
            self._untold = False
            self.hub.tell(COMING if self.phase == "soon" else UNDERWAY, loud=True)
        self.left -= dt
        if self.phase == "soon":
            if self.left <= 0:
                self._open()
            return
        lawless.force(self.word, self.place.at, self.radius)             # again in each look: a join clears it
        self.its.step(self.its.clock(), x, y)
        if self.left <= 60.0 and not self._minute:
            self._minute = True
            self.hub.tell(MINUTE)
        if self.left <= 0:
            self.hub.tell(GONE, loud=True)
            self.stop()

    def _rows(self) -> list:
        return [p for p in self._free() if self.chests.size[p.kind] in MANY]

    def _announce(self, place, seconds: float) -> bool:
        size = self.chests.size[place.kind]
        rows = [(n, None, at, yaw) for n, (at, yaw) in enumerate(self._spots(place))]
        spots = [(row[2], row[3]) for row in town_chests._spaced(rows, MANY[size], APART, self.rng)]
        if not spots:
            return False
        made = SimpleNamespace(key=f"caches {place.key}", name=place.name, tier=place.tier or 1, at=tuple(place.at), yaw=place.yaw,
                               kind="Cache", what="cache", source="own")
        self.place, self.phase, self.left, self.radius, self._minute = made, "soon", seconds, RADIUS[size], False
        self._chests(made, spots)
        self._marked("Contraband Caches")
        self.hub.tell(COMING, loud=True)
        self._untold = False
        log.info("[CACHES] %d come to %s (danger %d) in %.0f s", len(spots), place.name, made.tier, seconds)
        return True

    at_key = property(lambda self: self.place.key.removeprefix("caches ") if self.place is not None else "")

    def _open(self) -> None:
        self.phase, self.left = "on", ACTIVE
        self._room(True)
        self.hub.tell(UNDERWAY, loud=True)
        log.info("[CACHES] %s is lawless for %.0f s", self.place.name, ACTIVE)

    def _room(self, wanted: bool) -> None:
        life = getattr(self.world, "life", None)
        if life is not None and wanted != self._spare:
            life.interest.spare_bits += SPARE if wanted else -SPARE
            self._spare = wanted

    def _put_away(self) -> None:
        for spots in self.its.spots.values() if self.its is not None else ():
            for spot in spots:
                if spot.number is not None:
                    self.its._hide(spot)
        self.its = None

    def full(self) -> int:
        """How many still have something in them."""
        rows = [spot for spots in self.its.spots.values() for spot in spots] if self.its is not None else []
        return self.count - sum(spot.gone or (spot.opened() and not spot.box.holds) for spot in rows)

    def stop(self) -> None:
        lawless.unforce(self.word)
        self._put_away()
        self._room(False)
        self.hub.marks.wanted.pop(self.word, None)
        self.phase, self.place, self.left = "", None, 0.0
        self._next_turn()

    # -- the command --
    def start(self, x: float, y: float) -> str:
        rows = sorted(self._rows(), key=lambda p: math.dist(p.at[:2], (x, y)))
        if not any(self._announce(p, 15.0) for p in rows[:20]):
            raise ValueError("no medium or large settlement has places for them")
        return f"Contraband Caches open at {self.place.name} in 15 seconds, {self._where(x, y)}."

    def says(self) -> str:
        if not self.phase:
            return f"Contraband caches: after {max(0.0, self.wait) / 60:.0f} more minutes of play, when it is their turn."
        if self.phase == "soon":
            return f"Contraband caches: at {self.place.name} in {self.left:.0f} seconds."
        return f"Contraband caches: {self.full()} of {self.count} are full at {self.place.name}, for {self.left:.0f} more seconds."

    # -- saving --
    def dump(self) -> dict:
        out = super().dump()
        if self.phase:
            out["now"] = {**self._place_row(), "phase": self.phase, "left": round(self.left, 1), "radius": self.radius,
                          "spots": [[[round(v, 1) for v in at], round(yaw, 1)] for at, yaw in self.its.its], "chests": self.its.dump()}
        return out

    def load(self, saved: dict) -> None:
        super().load(saved)
        now = saved.get("now")
        if not isinstance(now, dict) or self.missing():
            return
        place, phase = self._read_place(now), now["phase"]
        spots = [(tuple(float(v) for v in at), float(yaw)) for at, yaw in now["spots"]]
        if phase not in ("soon", "on") or not spots or any(len(at) != 3 for at, _ in spots):
            raise ValueError("it is not whole")
        self._chests(place, spots)
        self.its.load(now["chests"])
        self.place, self.phase, self.radius = place, phase, min(float(now["radius"]), max(RADIUS.values()))
        self.left, self._minute = min(max(0.0, float(now["left"])), SOON if phase == "soon" else ACTIVE), False
        self._room(phase == "on")
        self._marked("Contraband Caches")
        self._untold = True
