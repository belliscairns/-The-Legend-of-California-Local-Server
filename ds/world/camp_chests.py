"""The boxes of the small camps in the wild, where the game itself has them (24 December 2026).

  ALTA_CAMP_CHESTS=1         every camp of bandits (encounters.py) has the boxes of its own layout in place of one chest in the middle:
                             those that lie on the GROUND. On the shore small finds lie about, chest and toolbox, with nobody there
                            (the kinds of box a game has taken before, MEASURED in the logs of all runs)
  ALTA_CAMP_CHESTS=kinds     also Camp Supplies, the lootable fire and the Ore Bucket: no log has one that was sent, so NEVER SENT
  ALTA_CAMP_CHESTS=benches   also those on a bench or a bundle; the bench comes with them (its mesh is in the game's list, NEVER SENT)
  ALTA_CAMP_CHESTS=stands    also those on a barrel, a table or a crate, as in the owner's picture of the Ammo Box: these meshes have no
                             number and are announced (20100 to 20119), NEVER SENT
  ALTA_CHESTS_SHOWN=12       how many chests of settlements are in the game at once (town_chests.py, 8 without it)
Off without them: the same bytes as before. Needs ALTA_ZONES (the camps) and ALTA_LOOT.

READ (data/camp_chests.json from the layouts APM_Vignette_*; tools/make_camp_chests.py):
  - where each box lies in its camp, which way it is turned, how high, and on what;
  - what it is: a generic place throws the dice of its own table (small, ammo, medium, supply box); the others are made for one box:
    ammo, food, medicine, tools, butcher's crate, wood, lumber. Camp Supplies lie at camps and nowhere else;
  - how many are filled: 2 generic ones (DCR_LootChannel_VignetteGeneric), 0 to 2 of the others, 1 Camp Supplies; the fire always;
  - prospectors and fishermen camp only within 50 m of water, the finds lie by the sea.
ONLY THE REAL SERVER KNEW WHERE A CAMP STANDS: it made them 110 to 150 m ahead of a traveller, turned by dice (encounters.py does that).
No file holds a place. The same goes for the shore: which spots are OURS, the same in every run; their layout is READ.
OURS: a box on a wagon or in a pile is left out, for the wagon is not drawn; a wagon by the wayside comes anywhere (the game: within
30 m of a road, and this server knows no roads); what was found on the shore is there again after 900 s, as in a settlement."""
from __future__ import annotations

import json
import logging
import math
import os
import random
from pathlib import Path
from types import SimpleNamespace

from . import game_numbers, loot as loot_, town_chests, wild_finds
from .. import switches

log = logging.getLogger("ds.camp_chests")

SWITCH, PART = "ALTA_CAMP_CHESTS", "shore_chests"
FILE = Path(__file__).resolve().parents[2] / "data" / "camp_chests.json"
FIRST_NUMBER, LAST_NUMBER = 20100, 20119                 # announced meshes of the stands
MORE = {"fish camp": (2, 3), "prospectors": (2, 3), "overturned wagon": (2, 3)}      # READ: how many men
BY_WATER = ("fish camp", "prospectors")
WATER = 5_000.0                                          # READ: 50 m
GENERIC, OTHERS, SUPPLIES = (2, 2), (0, 2), 1            # READ: MaxUp of the three channels
TARGETS, AT_TARGETS, NEARER = "target practice", (0, 1), 500.0      # READ: see game_numbers.WORDS (ALTA_GAME_NUMBERS)
FIRE = "campfire_b_lootable"
NEVER_SENT = frozenset(("camp_supplies", FIRE, "flavor_mine_bucket"))
CLEAR_OF_MEN = 120.0                                     # OURS: units between a box and where a man stands
SQUARE, HALF_FULL = 25_000.0, 0.5                        # OURS: one find in every second square of 250 m that has a shore
LOW, HIGH, FLAT = 25.0, 250.0, 9.0                       # OURS: the sand: heights in units, the steepest slope in degrees
SHORE_MOST = 4                                           # OURS: of these in the game at once
NOT_AT_HOME = 4_000.0                                    # OURS: from what the player has put up
NOT_AT_START = 6_000.0                                   # OURS
_data: dict | None = None


def level() -> str:
    """"" off, "ground", "kinds", "benches" or "stands"."""
    word = switches.text(SWITCH).strip().lower()
    return word if word in ("kinds", "benches", "stands") else "ground" if word in ("1", "on", "yes", "true", "ground") else ""


def layouts() -> dict:
    global _data
    if _data is None:
        try:
            _data = json.loads(FILE.read_text(encoding="utf-8"))["camps"]
        except (OSError, ValueError, KeyError) as ex:
            log.warning("[CAMP] no %s (%s): camps have their one chest", FILE.name, type(ex).__name__)
            _data = {}
    return _data


# --- the camps of encounters.py -------------------------------------------------------------------------------------------
def by_water(marks, x: float, y: float, what: tuple) -> bool:
    return marks is not None and any(marks.facts(x + far * math.cos(way), y + far * math.sin(way)).get("waterside") in what
                                     for far in (WATER / 2, WATER) for way in (math.tau * n / 8 for n in range(8)))


def kinds(land, camps: dict, x: float, y: float) -> dict:
    """HOOK Camps._make: {kind of camp: how many men} that may stand here. The same dict without the switch."""
    if not level() or not layouts():
        return camps
    wet = by_water(land.marks, x, y, ("river", "lake"))
    return {**camps, **{name: men for name, men in MORE.items() if wet or name not in BY_WATER}, **wild_finds.kinds()}      # ALTA_FINDS


def every_kind(camps: dict) -> dict:
    """HOOK ALTA_CAMP_HERE: any of them may be asked for."""
    return {**camps, **MORE, **wild_finds.kinds()} if level() else camps


def _wanted(box: dict) -> bool:
    if box["kind"] in NEVER_SENT and level() == "ground":
        return False
    if "on" not in box:
        return True
    return box["on"] is not None and (level() == "stands" or level() == "benches" and box["on"]["number"] is not None)


def _number(mesh: str, world) -> int | None:
    """The announced number of a stand's mesh, the same one for the same mesh in every run."""
    from . import producer
    names = sorted({box["on"]["mesh"] for rows in layouts().values() for one in rows for box in one["boxes"]
                    if box.get("on") and box["on"]["number"] is None})
    number, thing = FIRST_NUMBER + names.index(mesh), producer.ds_asset_id(mesh)
    if number > LAST_NUMBER or producer.ANNOUNCED.setdefault(number, thing) != thing:
        return None
    counted = world.__dict__.setdefault("_camp_stands", set())
    if number not in counted and world.room_bits is not None:       # every message says it from now on
        said = producer.BitWriter()
        producer.write_announced(said, {number: thing})
        world.room_bits -= said.num_bits
    counted.add(number)
    return number


def _few(name: str) -> bool:
    """ALTA_GAME_NUMBERS=target_practice_chest: this camp has one generic chest or none."""
    return name == TARGETS and game_numbers.on("target_practice_chest")


def choose(name: str, rng: random.Random, fits, with_fire: bool = True) -> list[dict]:
    """The filled places of one camp of this kind, by the game's counts. fits(box) -> where it would lie, or None."""
    rows = rng.choice(wild_finds.more(name, layouts().get(name)) or [{"boxes": []}])["boxes"]
    places = [(n, box, at) for n, box in enumerate(rows) if _wanted(box) and (at := fits(box)) is not None]
    out = [row for row in places if row[1]["kind"] == FIRE][:1] if with_fire else []
    sorts = ((lambda k: k == "generic", AT_TARGETS if _few(name) else GENERIC, town_chests.APART["generic"]), (lambda k: k == "camp_supplies", (SUPPLIES, SUPPLIES), 0.0),
             (lambda k: k not in ("generic", "camp_supplies", FIRE), OTHERS,
              NEARER if game_numbers.on("camp_box_distance") else town_chests.APART["other"]))
    for mine, (low, high), apart in sorts:
        out += town_chests._spaced([(n, box, at) for n, box, at in places if mine(box["kind"])], rng.randint(low, high), apart, rng)
    return [{**box, "n": n, "place": at} for n, box, at in out]


def build(camps, name: str, middle: tuple, turn: float, tier: int, men: list) -> tuple[list, list] | None:
    """HOOK Camps._build, after the men are there. -> (numbers of the boxes, numbers of what they stand on). None: off, or
    no room for one box: the camp gets its one chest as before, or does not come. Never raises."""
    if not level() or camps.loot is None or not wild_finds.more(name, layouts().get(name)):
        return None
    try:
        return _build(camps, name, middle, turn, tier, men)
    except Exception as ex:  # noqa: BLE001 - the camp stands without them
        log.warning("[CAMP] %s without its own boxes: %s: %s", name, type(ex).__name__, ex)
        return None


def _build(camps, name, middle, turn, tier, men):
    from . import camp_scenery, encounters, lawless
    from .stations import turned
    world, ground, loot = camps.world, camps.land.ground, camps.loot
    middle_height, rng = ground(*middle[:2]), random.Random(f"{middle} boxes")
    me = world.player.position if world.player is not None else (math.inf, math.inf, 0.0)

    def fits(box):
        x, y = turned(middle, turn, *box["at"][:2])
        if not camps._good(x, y) or abs(ground(x, y) - middle_height) > camp_scenery.STEEP or math.dist((x, y), me[:2]) < town_chests.CLEAR \
                or any(math.dist((x, y), place[:2]) < CLEAR_OF_MEN for place, _ in men):
            return None
        level_ = ground(x, y)                            # a thing on a stand is as high over the foot of the stand as in the layout
        if box.get("on"):
            level_ = ground(*turned(middle, turn, *box["on"]["at"][:2]))
        return x, y, round(level_ + box["at"][2], 1)
    rows = sorted(choose(name, rng, fits, with_fire=not camp_scenery.wanted()),   # its fires are drawn there already
                  key=lambda row: row["kind"] != "generic")
    if _few(name):
        if not rows:
            return [], []                                # it has none this time, and that is no fault
    elif not rows or rows[0]["kind"] != "generic":       # none of its chests lies where one can be shown: the one in the middle, as before
        x, y = camp_scenery.chest_at(middle, turn)
        rows.insert(0, {"kind": encounters.CHEST, "n": "middle", "yaw": rng.uniform(-180.0, 180.0), "place": (x, y, ground(x, y))})
    boxes, stands, there = [], [], set()
    for row in rows:                                     # the chests first: they are what one comes for
        place, on = row["place"], row.get("on")
        kind = row["kind"] if row["kind"] != "generic" else town_chests._generic(rng, tier, lawless.stats(place)) or encounters.CHEST
        try:
            if on and tuple(on["at"]) not in there:
                mesh = on["number"] or _number(on["mesh"], world)
                if mesh is None:
                    continue
                x, y = turned(middle, turn, *on["at"][:2])
                stands.append(world.add_thing(loot_._spawn(loot_.BAG_CARRIER, loot_.placed(mesh), (x, y, round(ground(x, y) + on["at"][2], 1)),
                                                           _angle(on["yaw"] + turn))).number)
                there.add(tuple(on["at"]))
            number = loot.add_box(kind, place, _angle(row["yaw"] + turn))
        except Exception as ex:  # noqa: BLE001 - no room in the messages: what stands there is enough
            log.info("[CAMP] %s has room for %d of its boxes: %s: %s", name, len(boxes), type(ex).__name__, ex)
            break
        box = loot.boxes[number]
        box.tier, box.stats, box.of_camp = tier, {"POI_Enemy_Bandit": 1.0}, True
        box.ident = f"camp:{round(middle[0])},{round(middle[1])}/{row['n']}"      # the Treasure Hunter counts every box once
        box.of_town = row["kind"] == FIRE or bool(on)    # local_world.py: not saved as one of the world (it would hang in the air)
        boxes.append(number)
    if not boxes:
        for number in stands:
            world.remove_thing(number)
        return None
    log.info("[CAMP] %s has %d boxes at the places of its layout: %s", name, len(boxes), ", ".join(loot.boxes[n].name for n in boxes))
    return boxes, stands


def _angle(yaw: float) -> float:
    return round((yaw + 180.0) % 360.0 - 180.0, 1)


# --- the finds on the shore -----------------------------------------------------------------------------------------------
class Shore(town_chests.TownChests):
    """Every find is a "settlement" of its own with two or three boxes. The squares are looked at when the player comes near."""
    def __init__(self, world, loot, land, seed: str) -> None:
        self.land, self.squares = land, {}
        super().__init__(world, loot, None, seed)
        self.size = {"Beach": "micro"}
        self.home = tuple((world.start or (math.inf, math.inf))[:2])

    def use(self, outposts) -> None:
        self.outposts, self.places = outposts, []

    def most(self) -> int:
        return SHORE_MOST

    def step(self, clock: float, x: float, y: float) -> None:
        a, b = math.floor(x / SQUARE), math.floor(y / SQUARE)
        for key in ((i, j) for i in range(a - 1, a + 2) for j in range(b - 1, b + 2)):
            if key not in self.squares:                  # one in a look: the ground of a square is asked some forty times
                found = self.squares[key] = self._find(*key)
                if found is not None:
                    self.places.append(found)
                break
        super().step(clock, x, y)

    def _stands_on(self, spot, me: tuple) -> bool:
        """None comes where the player stands, nor where he has put something up (his ranch by the sea)."""
        things = self.world.things
        up = getattr(getattr(self.world, "placing", None), "up", None) or ()
        return super()._stands_on(spot, me) or any(math.dist(spot.at[:2], things[n].place[:2]) < NOT_AT_HOME for n in up if n in things)

    def sandy(self, x: float, y: float) -> bool:
        ground, marks = self.land.ground, self.land.marks
        if not ground.usable(x, y) or not LOW <= ground(x, y) <= HIGH or (ground.slope(x, y) or 0.0) > FLAT:
            return False
        if marks is not None and marks.facts(x, y).get("waterside") in ("river", "lake"):
            return False
        settled = getattr(ground, "settled", None)
        if settled is not None and settled.no_camp(x, y):
            return False
        from . import encounters, foliage
        known = foliage.load()
        return known is None or not any(one.kind != "pick" and one.far(x, y) < one.radius + encounters.TREE
                                        for one in known.around(x, y, 600.0 + encounters.TREE))

    def _find(self, i: int, j: int):
        rng = random.Random(f"{self.seed} shore {i} {j}")
        if rng.random() >= HALF_FULL:
            return None
        for _ in range(40):
            x, y = round((i + rng.random()) * SQUARE, 1), round((j + rng.random()) * SQUARE, 1)
            if self.sandy(x, y) and by_water(self.land.marks, x, y, ("sea",)) and math.dist((x, y), self.home) > NOT_AT_START:
                return SimpleNamespace(key=f"shore:{i},{j}", name="the shore", kind="Beach", what="shore", tier=self.land.tier(x, y),
                                       at=(x, y, self.land.ground(x, y)), yaw=round(rng.uniform(-180.0, 180.0), 1), source="own")
        return None

    def filled(self, place) -> list:
        from .stations import turned
        ground = self.land.ground

        def fits(box):
            x, y = turned(place.at, place.yaw, *box["at"][:2])
            return (x, y, round(ground(x, y), 1)) if self.sandy(x, y) else None
        rng = random.Random(f"{self.seed} {place.key} boxes")
        return [town_chests.Spot(f"{row['kind']}:{row['n']}", "generic" if row["kind"] == "generic" else "other",
                                 None if row["kind"] == "generic" else row["kind"], row["place"], _angle(row["yaw"] + place.yaw))
                for row in choose("beach", rng, fits)]


def joined(server) -> Shore | None:
    """Once for each join (ds/server.py, the list of parts joined by name). A kept world keeps its shore. None without the switch."""
    from . import encounters, progress_save
    world = server.world
    loot, life = getattr(server, "loot", None), getattr(world, "life", None)
    if not level() or loot is None or life is None or not layouts().get("beach"):
        return None
    camps = next((one for one in life.managers if isinstance(one, encounters.Camps)), None)
    if camps is None or camps.land.marks is None:
        log.info("[CAMP] no finds on the shore: ALTA_ZONES with its camps and the map of the shores are needed")
        return None
    seed, before = switches.text("ALTA_WORLD_SEED") or "622", getattr(world, "shore_chests", None)
    if before is not None and before in life.managers and before.loot is loot and before.seed == seed:
        made = before
    else:
        if before is not None and before in life.managers:
            life.managers.remove(before)
        made = world.shore_chests = Shore(world, loot, camps.land, seed)
        life.managers.append(made)
    made.server = server
    progress_save.keep(progress_save.world_register(server), PART, made.dump, made.load)
    log.info("[CAMP] camps have the boxes of their layouts (%s), finds lie on the shore", level())
    return made
