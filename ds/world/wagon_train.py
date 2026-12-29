"""Wagon Train Defense: bandits attack a wagon train in the wild (ALTA_EVENTS=wagon; the word is one of lawless_events.words()).
NOT SEEN in the game yet: offline only (tests/test_wagon_train.py). It needs ALTA_ZONES=1 with its camps and ALTA_BANDITS_FIGHT=1.

READ (reader/out: DR_Component_WorldEvent_CaravanDefense, DR_WorldEventManager; APM_Vignette_Event_PvE_AmbushedCaravan):
  * it is the fight of outpost_defence.py, which runs it here too: told 900 s before, held for 300 s, the same waves, circle and ways to lose it
  * it shares the clock of the outposts' event, and none of the two comes twice in a row
  * anywhere in danger 1 to 4, 250 m or more from the player, in up to 40 tries
  * won: a letter "Caravan defense rewards" of "The Ambushed Caravan", with one roll of its own table at the area's danger, for whoever hit one
  * five to eight chests stand among the wagons, wood and Camp Supplies
OURS: at most 3 km away; the chests stay shut until the attack is beaten off, and go when it is lost; they are there 15 minutes more; those that
stand on a wagon or a crate in the layout stand on the ground, for those are not drawn; the title and lines are ours.
ALTA_EVENT_LOOKS=wagon draws four of its wagons: these meshes have no number that is known and are announced, NEVER SENT, so off.
THE NUMBERS. Announced: 22940 to 22942 the wagons' meshes."""
from __future__ import annotations

import logging
import math
from types import SimpleNamespace

from . import lawless_events, loot as loot_, outpost_defence, town_chests
from .outpost_defence import ICON, PAYS, REACH, SPARE, WARNING, OutpostDefence
from .world_events import Event

log = logging.getLogger("ds.events.wagon")

NAME, TABLE = "The Ambushed Caravan", "LootTable_Event_Reward_CaravanDefense"
FAR_OFF, TRIES = 25_000.0, 40                            # READ
ROOM, WAYS = 1_100.0, 5                                  # OURS: level ground so far round; of 12 ways to it that must be free
UNEVEN = 400.0                                           # OURS
SHOW = 9_000.0                                           # OURS
STAYS, LEFT = 900.0, 15_000.0                            # OURS: seconds after it was won; units
BOX_BITS = 5_000                                         # OURS: kept free of animals beside outpost_defence.SPARE
# READ: x, y, direction from the middle; the last word: what it is
BOXES = ((-236.0, 167.0, 39.1, "generic"), (76.7, -175.3, -147.7, "generic"), (-72.0, -1311.0, 105.0, "generic"), (1055.0, -417.0, 0.0, "generic"),
         (-389.0, -139.0, -85.0, "generic"), (417.0, 393.0, 165.0, "generic"), (-385.0, 411.0, 0.0, "flavor_wood_pile"),
         (461.6, -304.7, 53.5, "camp_supplies"))
_P = "/Game/Alta/"
MESHES = (_P + "Environments/Props/Generic/SM_Generic_Wagon_A1.SM_Generic_Wagon_A1",
          _P + "Environments/Props/Generic/SM_Generic_Wagon_C.SM_Generic_Wagon_C",
          _P + "Gameplay/Vehicles/SM_Gameplay_WagonFastTravel_A.SM_Gameplay_WagonFastTravel_A")
MESH_FIRST = 22940
WAGONS = ((0, 550.0, -450.0, 45.0), (1, 700.0, 450.0, 70.4), (2, -566.5, 916.8, 45.0), (2, -716.4, 83.0, 136.5))      # READ: those that stand upright


def wanted() -> bool:
    return "wagon" in lawless_events.words()


def _turned(place, x: float, y: float) -> tuple:
    c, s = math.cos(math.radians(place.yaw)), math.sin(math.radians(place.yaw))
    return place.at[0] + x * c - y * s, place.at[1] + x * s + y * c


def _angle(yaw: float) -> float:
    return round((yaw + 180.0) % 360.0 - 180.0, 1)


class WagonTrain(OutpostDefence):
    name, word = "wagon train", "wagon"
    words = {"soon": "A wagon train calls for help: open your map", "begins": "Bandits attack the wagon train: hold it for five minutes",
             "taking": "They are taking the wagon train: get back to its middle", "minute": "One more minute: hold the wagon train",
             "won": "The wagon train is defended", "thanks": "The wagon train is defended: a reward comes by mail",
             "lost": "The wagon train is overrun"}
    title = "Wagon Train"
    letter = "Caravan defense rewards", "Amazing work, you really saved us back there."
    tier = property(lambda self: min(max(self.place.tier or 1, 1), 4))

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self.boxes: list[int] = []
        self.wagons: list[int] = []
        self.free = False                                # the attack is beaten off: the chests open
        self.stays, self._more, self._of = 0.0, False, None
        self._tried = 0.0                                # the world's clock when they had no room
        self._last, self._other_wait = "", 0.0           # which of the two events was the last one

    # -- what it needs --
    def _camps(self):
        return next(iter(self.hub.camps()), None)

    def missing(self) -> str:
        if self._camps() is None:
            return "the wagon train needs ALTA_ZONES=1 and its camps"
        if getattr(self.bandits, "land", None) is None or not hasattr(self.bandits, "_home_now"):
            return "the wagon train needs ALTA_BANDITS_FIGHT=1"
        return ""

    def shut(self, key: str) -> bool:
        return False

    def joined(self) -> None:
        self._put_away()
        super().joined()

    def step(self, dt: float, x: float, y: float) -> None:
        self._turns()
        super().step(dt, x, y)
        self._look_after(dt, x, y)

    def _turns(self) -> None:
        """None of the two comes twice in a row: the clock of the last one waits for the other's. One that found no place had its turn."""
        other = next((e for e in self.hub.events if type(e) is OutpostDefence), None)
        if other is None or other.missing():
            return
        if self.phase or other.phase:
            self._last = self.word if self.phase else other.word
        elif self._last == other.word:
            other.wait = max(other.wait, self.wait + 60.0)
        elif self._last == self.word:
            if other.wait > self._other_wait + 1.0:
                self._last = ""
            else:
                self.wait = max(self.wait, other.wait + 60.0)
        self._other_wait = other.wait

    # -- where --
    def middle_of(self, place) -> tuple:
        return place.at

    def _choose(self, x: float, y: float, near: float = FAR_OFF, far: float = REACH, tries: int = TRIES):
        camps = self._camps()
        for _ in range(tries):
            a, r = self.rng.uniform(0.0, math.tau), math.sqrt(self.rng.uniform(near * near, far * far))
            px, py = round(x + r * math.cos(a), 1), round(y + r * math.sin(a), 1)
            if camps._why_not(px, py) or not self._fits(camps, px, py):
                continue
            return SimpleNamespace(key=f"wagon {px:.0f},{py:.0f}", name=NAME, kind="Caravan", what="event", source="own",
                                   tier=camps.land.tier(px, py), at=(px, py, round(camps.land.ground(px, py), 1)),
                                   yaw=round(self.rng.uniform(-180.0, 180.0), 1))
        return None

    def _fits(self, camps, x: float, y: float) -> bool:
        """Level round the middle, and bandits can come from enough sides."""
        ground, z = self.bandits.land, camps.land.ground(x, y)
        ring = [(x + r * math.cos(b), y + r * math.sin(b)) for r in (ROOM / 2, ROOM) for b in (math.tau * n / 8 for n in range(8))]
        if sum(camps._good(*p) and abs(camps.land.ground(*p) - z) <= UNEVEN for p in ring) < 0.8 * len(ring):
            return False
        free = 0
        for n in range(12):
            a = math.tau * n / 12
            way = [ground.usable(x + r * math.cos(a), y + r * math.sin(a)) for r in range(2_000, 6_001, 500)]
            free += sum(way) >= 0.9 * len(way)
        return free >= WAYS

    def _announce(self, place, seconds: float, now: bool = True) -> None:
        self._put_away()                                 # what is left of the one before
        self.free = False
        super()._announce(place, seconds, now)

    # -- the fight: outpost_defence.py's, on the land as it is --
    def _lay(self) -> None:
        self._ground, self._laid = self.bandits.land, []
        self.world.life.interest.spare_bits += SPARE
        self._spare = True

    def _win(self) -> None:
        super()._win()
        self.free, self.stays = True, STAYS

    def _lose(self, why: str) -> None:
        log.info("[WAGON] overrun: %s", why)
        self.hub.tell(self.words["lost"], loud=True)
        self._over()

    def _reward(self) -> dict:
        items = loot_.roll(TABLE, self.rng, self.tier)
        cash = items.pop(outpost_defence.CASH, 0)
        return {**({"money": {"cash": cash}} if cash else {}), "items": [[key, n] for key, n in items.items()]}

    def stop(self) -> None:
        won = self.free
        super().stop()
        if not won:
            self._put_away()

    # -- its chests --
    def _look_after(self, dt: float, x: float, y: float) -> None:
        if self.phase:
            if not self.boxes and not self.free and math.dist(self.place.at[:2], (x, y)) <= SHOW and self.world.clock >= self._tried:
                self._put_up(x, y)
            return
        if self.boxes or self.wagons:
            self.stays -= dt
            here = [self.world.things[n].place for n in (*self.boxes, *self.wagons) if n in self.world.things]
            if self.stays <= 0 or all(math.dist(p[:2], (x, y)) > LEFT for p in here):
                self._put_away()

    def _put_up(self, x: float, y: float) -> None:
        from . import camp_chests, lawless
        loot, land = getattr(self.hub.server, "loot", None), self._camps().land
        if loot is None:
            self._tried = math.inf
            return
        self._room(True)
        self._of = loot
        for n, (bx, by, yaw, kind) in enumerate(BOXES):
            at = _turned(self.place, bx, by)
            if not self._camps()._good(*at) or math.dist(at, (x, y)) < town_chests.CLEAR:
                continue
            if kind == "camp_supplies" and camp_chests.level() not in ("kinds", "benches", "stands"):
                continue                                 # never sent without that word
            place = (*at, land.ground(*at))
            if kind == "generic":
                kind = town_chests._generic(self.rng, self.tier, lawless.stats(place)) or "chest_small"
            try:
                number = loot.add_box(kind, place, _angle(yaw + self.place.yaw))
            except Exception as ex:  # noqa: BLE001 - no room in the message: what stands there is enough
                log.info("[WAGON] room for %d of its chests: %s: %s", len(self.boxes), type(ex).__name__, ex)
                break
            box = loot.boxes[number]
            box.tier, box.of_camp, box.locked = self.tier, True, self._locked
            box.ident = f"{self.place.key}/{n}"
            self.boxes.append(number)
        if "wagon" in lawless_events.looks():
            self._draw(land.ground)
        if not self.boxes:
            self._tried = self.world.clock + 5.0
            self._room(False)

    def _locked(self) -> str:
        return "" if self.free else "hold the wagon train first"

    def _draw(self, ground) -> None:
        for mesh, wx, wy, yaw in WAGONS:
            at = _turned(self.place, wx, wy)
            number = self._mesh(mesh)
            if number is None or not self._camps()._good(*at):
                continue
            try:
                self.wagons.append(self.world.add_thing(loot_._spawn(loot_.BAG_CARRIER, loot_.placed(number), (*at, ground(*at)),
                                                                     _angle(yaw + self.place.yaw))).number)
            except Exception as ex:  # noqa: BLE001 - it is there without them
                log.info("[WAGON] %d wagons: %s: %s", len(self.wagons), type(ex).__name__, ex)
                return

    def _mesh(self, n: int) -> int | None:
        """The announced number of a wagon's mesh, always the same one (camp_chests._number)."""
        from . import producer
        number, thing, world = MESH_FIRST + n, producer.ds_asset_id(MESHES[n]), self.world
        if producer.ANNOUNCED.setdefault(number, thing) != thing:
            return None
        counted = world.__dict__.setdefault("_wagon_meshes", set())
        if number not in counted and world.room_bits is not None:       # every message says it from now on
            said = producer.BitWriter()
            producer.write_announced(said, {number: thing})
            world.room_bits -= said.num_bits
        counted.add(number)
        return number

    def _room(self, wanted: bool) -> None:
        life = getattr(self.world, "life", None)
        if life is not None and wanted != self._more:
            life.interest.spare_bits += BOX_BITS if wanted else -BOX_BITS
            self._more = wanted

    def _put_away(self) -> None:
        for number in self.boxes:
            getattr(self._of, "boxes", {}).pop(number, None)
            self.world.remove_thing(number)
        for number in self.wagons:
            self.world.remove_thing(number)
        self.boxes, self.wagons, self._of, self._tried = [], [], None, 0.0
        self._room(False)

    # -- the command --
    def start(self, x: float, y: float) -> str:
        place = self._choose(x, y, 8_000.0, 25_000.0, 200)
        if place is None:
            raise ValueError("there is no level ground for a wagon train near you")
        self._announce(place, 15.0)
        from .outposts import far, way
        return f"A wagon train is attacked in 15 seconds: {far((x, y), place.at)} to the {way((x, y), place.at)}. Be within 100 m of it a minute later."

    def says(self) -> str:
        if not self.phase:
            return f"Wagon train: after {max(0.0, self.wait) / 60:.0f} more minutes of play." + (" Its chests are open." if self.boxes else "")
        if self.phase == "soon":
            return f"Wagon train: it is attacked in {self.left:.0f} seconds."
        if self.phase == "won":
            return "Wagon train: it is defended."
        return f"Wagon train: hold it for {self.left:.0f} more seconds, {len(self.men)} bandits there, {100 * self.taken:.0f}% taken."

    # -- saving --
    def dump(self) -> dict:
        out = super().dump()
        if self.phase == "soon":
            out["soon"] = [*self.place.at, self.place.yaw, self.place.tier, round(self.left, 1)]
        if self._last:
            out["last"] = self._last
        return out

    def load(self, saved: dict) -> None:
        Event.load(self, saved)
        self._last = str(saved.get("last") or "")
        owed = saved.get("owed")
        if isinstance(owed, dict) and isinstance(owed.get("reward"), dict):
            self.owed = {"left": min(float(owed.get("left", PAYS)), PAYS), "reward": owed["reward"], "name": NAME}
        if saved.get("soon") and not self.missing():
            x, y, z, yaw, tier, left = (float(v) for v in saved["soon"])
            if all(math.isfinite(v) for v in (x, y, z, yaw, left)):
                place = SimpleNamespace(key=f"wagon {x:.0f},{y:.0f}", name=NAME, kind="Caravan", what="event", source="own", tier=int(tier),
                                        at=(x, y, z), yaw=yaw)
                self._announce(place, max(120.0, min(left, WARNING)), now=False)
