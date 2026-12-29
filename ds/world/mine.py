"""The mine of the ranch as rules: digging its levels, the ore of the open levels, mining in enemy mines (ALTA_MINE=1).

  ALTA_MINE=1         needs ALTA_BUILDING and ALTA_TRADE; its page needs ALTA_WINDOW_PAGES. Without it nothing here runs.
  ALTA_MINE_ORE=1     the ore rocks with the game's own ore mesh (announced as 18401) instead of the loose rock that has a
                      number, drawn large. NOT SEEN: off unless asked for
  ALTA_MINE_CANDLE=1  a candle that is put up with its own mesh instead of the lantern. NOT SEEN: off. The mesh is READ in
                      DCR_Item_Candle and has a number in the game's dictionary (653); 18400 is announced only without one

There is NO cave under the ground: what it would need is in project-status/swarm-findings/swarm9-2026-12-24/4-mine.md.

AN ENEMY'S MINE (28 December 2026, the owner's note 77 at Fish Creek Mine). READ what it is in the game:
  the point     each of the seven kinds of place in ENEMY has one DCR_POIMine_<kind> in its layout (data/poi_placements.json): the
                recipe of DR_Mine_POI_Spawner. Awake, it makes an entity with DR_Component_POIMine_Dungeon [16], and that one
                "Create Hub and Spoke Mineable Region State" round its own place [7]: rooms cut out of the ground from a seed, with
                the ore of AMDT_POI_T1 to T4 by the place's tier, loot points in the rooms, and more men
                (DR_Component_MineSpawnControl). Made anew 30 real minutes or 2 game days after it was made, once the place
                sleeps (DR_Mine_POI_Spawner [3], [7]-[9]).
  the lift      AbandonedMine, GhostTown and Quarry have DCR_Mining_Elevator_20m_A 20 m above that point: the lift ends at the mine.
  who is in it  DR_Component_MineBase [1]: the players inside the region's own shape, "in XY... and Z".
MEASURED (log respond-20261228-154851): the game has the place's own caves and the lift's shaft by itself, with nothing from this
server: the player fell 19.9 m down the shaft (16:14:55) and stood at height -889.3; the layout puts the mine's point at -897.7,
6.9 m from there. He climbed out by a ladder of the game's, 1753 units (16:15:31). What he saw down there is in no log.
NOT HERE, and why: the region with its rooms, the ore one sees, the carved rock, the lift itself (DR_ElevatorSpawner), the loot
and the men in the rooms. All of it hangs on the mineable region and the lift, which this server has never sent (their forms are
UNKNOWN), and on floors and walls under the ground, which it does not know. So the shaft is open and deep enough to kill; what
the game shows at its foot without the region was NOT SEEN.

READ (emulator_out/swarm4/game-side/reader/out):
  the levels    all_STUI.txt:51997-52180, STUI_ElandClaimType_MainBase.MineInfo: 10 floors. The recipe on a floor opens the next
                one: floors 1-3 MiningFloor_T2, 4-6 T3, 7-9 T4 (costs: 65722-65775). One mine for a ranch (BuildingSlotConfigs).
  the event     DR_Component_RanchMine_Dungeon.txt [59]-[60]: CRD_MineLevelUnlocked once for each new level, the first one too;
                the high watermark is saved, and moving the entrance does not take levels away.
  the ore       each floor's MineralDistributionTable (AMDT_Tier2 to 5): the minerals of TABLES below with their OccupancyValue
                (emulator_out/swarm9/worker4/minerals.txt); the game's enemy mines have AMDT_POI_T1 to T4.
  a hit         stations.Digging: the pickaxe's strength, size and yield against the kind of ground. A weak pickaxe takes little
                out of hard ground; it is not refused.
INFERRED: a larger OccupancyValue is a rarer mineral (gold 150, iron 20); FloorTierFlood is the tier of the plain rock.
OURS:
  * the ore of the open levels stands as rocks behind the entrance, one for each mineral, and is mined with the pickaxe. How much
    is in a rock: PIECES pieces of ground (as in a 20 m square of stations.py) for each open level that has the mineral, less for
    a rare one. A rock that is mined out is gone and is back BACK seconds after the first hit;
  * the materials of a level come out of the backpack at once (the game: a stockpile in the cave, filled by hand);
  * "in the mine" for a candle is: in the entrance building or within IN_MINE units of it;
  * "in an enemy mine" is: within stations.NEAR_A_MINE of the mine's own point (READ; the size of the region is not in its
    recipe) and down in the ground as the point is: more than stations.UNDER below the height map, and under a lift no more
    than LEVEL above the point. So a town's street and a battlefield's grass are not the mine under them. MEASURED (layouts and the
    ground the server knows): the point lies 4 to 36 m under the ground at six of the seven kinds. Only the MiningComplex has it
    at the height of the place's own ground: there any height counts. A spot whose height is not known counts too.
Saved with the world (part "mine"): the level, the highest level that was told, what is mined out. The level belongs to the ranch and
not to the entrance: taken down and put up again it is the same."""
from __future__ import annotations

import functools
import json
import logging
import math
import os

from . import events
from .trade import Refused, have, missing, name_of, plan, take_out
from .. import switches

log = logging.getLogger("ds.mine")

SWITCH = "ALTA_MINE"
PLAN, TYPE = "StarterMine", "Mine"
CANDLE, CANDLE_MESH, LANTERN, ORE_MESH, ROCK_MESH = "candle", 18400, 4181, 18401, 4970
OWN = {CANDLE_MESH: "/Game/Alta/Environments/Props/Lighting/SM_Lighting_Candle_A3.SM_Lighting_Candle_A3",
       ORE_MESH: "/Game/Alta/Environments/Biomes/_Rocks/Mining/_General_Meshes/SM_ore_med_01.SM_ore_med_01"}
LEVELS = 10
_T2 = [["gunpowder", 15.0], ["iron_bar", 20.0], ["lumber_base", 50.0], ["component_building_common", 10.0]]
_T3 = [["gunpowder", 25.0], ["iron_bar", 30.0], ["lumber_base", 75.0], ["component_building_common", 15.0]]
_T4 = [["dynamite", 5.0], ["iron_bar", 50.0], ["lumber_base", 100.0], ["component_building_common", 25.0]]
# kind of ground (stations.SUBSTANCES) -> OccupancyValue on the surface (READ); the plain rock has none, OURS: as common as iron
_A = {"rock_t2": 20, "iron": 20, "lead": 24, "gold": 150}
_B = {"rock_t3": 20, "iron": 34, "lead": 24, "copper": 20, "gold": 105, "salt": 34}
_C = {"rock_t4": 20, "iron": 34, "lead": 24, "pure_iron": 30, "copper": 20, "gold": 105, "salt": 34}
_D = {**_C, "pure_iron": 25}
TABLES = {1: _A, 2: _A, 3: _A, 4: _B, 5: _B, 6: _B, 7: _C, 8: _C, 9: _C, 10: _D}
ENEMY_TABLES = {1: {"rock": 20, "iron": 9, "sulfur": 12},                                      # AMDT_POI_T1 to T4
                2: {"rock_t2": 20, "iron": 11, "sulfur": 12, "silver": 35},
                3: {"rock_t3": 20, "iron": 17, "sulfur": 14, "tin": 24, "quartz": 24, "gold": 45, "silver": 35},
                4: {"rock_t4": 20, "iron": 17, "sulfur": 14, "tin": 24, "quartz": 24, "gold": 45, "silver": 35}}
# READ: the places the challenge "Eureka" sends to for ore out of an enemy mine; and those that are mines by their name
ENEMY = ("AbandonedMine", "MiningComplex", "Quarry", "PrimitiveMiningCamp", "WesternTown", "Battlefield", "GhostTown")
PIECES, COMMON, BACK = 4000.0, 20.0, 1800.0
IN_MINE = 500.0
POINT, LIFT, LIFT_DROP = "DCR_POIMine_", "DCR_Mining_Elevator_20m_A", 2000.0             # READ: the layouts; the lift goes down 20 m
LEVEL = 1000.0                                           # OURS: half the lift: nearer to the mine's level than to the cave above
SHOW, FORGET, REACH, LOOK = 6000.0, 8000.0, 350.0, 1.0
SPOTS = [(-750.0, v) for v in (0.0, -400.0, 400.0, -800.0, 800.0, -1200.0, 1200.0, -1600.0, 1600.0)]      # behind the porch
SCALE, EXTENT = 6.0, (16.4, 18.1, 10.9)                  # of the loose rock; its half size is MEASURED (foliage_places.json)
ORE_EXTENT = (70.0, 70.0, 60.0)                          # OURS: the size of the ore mesh was not read
NAMES = {"rock_t2": "Item_Stone_T2", "rock_t3": "Item_Stone_T3", "rock_t4": "Item_Stone_T4", "iron": "Item_Iron_Ore",
         "lead": "Item_Lead_Ore", "copper": "Item_Copper_Ore", "gold": "Item_GoldNugget", "salt": "Item_Salt",
         "pure_iron": "Item_IronPure_Ore"}               # READ all_DCR.txt: the keys of the game's own names


def on(name: str = SWITCH) -> bool:
    return switches.on(name, other=True)


def cost(level: int) -> list:
    """What opening this level takes (level 2 to 10)."""
    return _T2 if level <= 4 else _T3 if level <= 7 else _T4


def item_of(kind: str) -> str:
    from .stations import SUBSTANCES
    return SUBSTANCES[kind][0]


def full(level: int) -> dict[str, float]:
    """{kind of ground: pieces in its rock} with so many levels open."""
    out: dict[str, float] = {}
    for floor in range(1, level + 1):
        for kind, rare in TABLES[floor].items():
            out[kind] = out.get(kind, 0.0) + PIECES * COMMON / rare
    return out


# --- what building.py asks when it reads its file ---------------------------------------------------------------------
def prepare(data: dict) -> None:
    """HOOK building.data(), once, before anything is put up (a saved mine too). The pieces of the mine's plan name no mesh of
    their own, so none could be drawn and the mine could not be built at all; each kit piece has one of its own (READ), which
    is what the other houses' pieces show too. The pieces one sees come first: only ALTA_BUILD_PIECES are drawn. And a
    candle gets a row to be put up by."""
    if not on():
        return
    plan_ = data["plans"].get(PLAN)
    if plan_:
        for piece in plan_["pieces"]:
            if piece.get("n") is None:
                piece["n"] = data["kit"].get(piece["kit"], {}).get("mesh")
        first = next((p for p in plan_["pieces"] if p.get("n") is not None and "tilt" not in p), None)

        def order(piece) -> tuple:
            word, under = piece["kit"], piece["at"][2] < 0
            rank = next((i for i, w in enumerate(("wall4m", "roof", "wall2m", "foundation_4m", "floor", "post", "wall")) if w in word), 9)
            return piece is not first, under, rank
        plan_["pieces"].sort(key=order)
        plan_["with_number"] = sum(p.get("n") is not None for p in plan_["pieces"])
    mesh = _announced(CANDLE_MESH) if on("ALTA_MINE_CANDLE") else None
    data["placed"][CANDLE] = {"base": "item", "mesh": mesh or LANTERN, "stand_in": "SM_Lighting_Lantern_A"}


def _announced(number: int) -> int | None:
    """The number of one of OWN: the game's own when its dictionary has one, else ours, announced."""
    from . import producer, weapons
    if (known := weapons.asset_number(OWN[number].rsplit(".", 1)[0])) is not None:
        return known
    asset = producer.ds_asset_id(OWN[number])
    return number if producer.ANNOUNCED.setdefault(number, asset) == asset else None


# --- where something happens: more facts for the events ----------------------------------------------------------------
@functools.cache
def points() -> dict:
    """{kind of place: (x, y, z, a lift ends at its level)}: the mine's own point under each kind of place in ENEMY, in the
    place's own measure. READ: the layouts of the game's places (stations.LAYOUTS). {} when that file was never made: then a
    mine counts round its place's middle, at any height, as it did."""
    from .stations import LAYOUTS
    found: dict = {}
    path = next((p for p in LAYOUTS if p.is_file()), None)
    try:
        layouts = json.loads(path.read_text(encoding="utf-8")) if path is not None else {}
        for kind in ENEMY:
            rows = [(str(r[0]).rsplit(".", 1)[-1], *(float(v) for v in r[1:4])) for r in layouts.get(kind, ())
                    if isinstance(r, list) and len(r) >= 5]
            at = next((r[1:] for r in rows if r[0] == POINT + kind), None)
            if at is not None:
                found[kind] = (*at, any(r[0] == LIFT and abs(r[3] - LIFT_DROP - at[2]) <= 10.0 for r in rows))
    except (OSError, ValueError, TypeError) as ex:
        log.warning("[MINE] the layouts cannot be read: %s: %s", type(ex).__name__, ex)
        found = {}
    if not found:
        log.info("[MINE] where the enemy's mines lie under their places is not known: each counts round its place's middle")
    return found


def _down(level: float, lift: bool, middle: tuple, x: float, y: float, z: float) -> bool:
    """Whether the spot lies down in the ground as the mine does whose point is at `middle` and `level` (OURS, see the module's
    text). A point that does not lie under the ground, as the MiningComplex's, asks for no depth."""
    from . import terrain
    from .stations import cut_off
    if lift and z > level + LEVEL:
        return False                                     # up in the place's caves, not down in its mine
    land = terrain.land()
    return not cut_off(land, (*middle, level)) or cut_off(land, (x, y, z))


def _enemy(world, x: float, y: float, z: float | None = None):
    """The kind of the place in whose mine this spot lies, or None. `z` None: its height is not known, any counts."""
    from .stations import NEAR_A_MINE, turned
    best = (math.inf, None)
    for p in getattr(getattr(world, "outposts", None), "places", ()) or ():
        if p.kind not in ENEMY:
            continue
        point = points().get(p.kind)
        middle = turned(p.at, getattr(p, "yaw", 0.0), *point[:2]) if point else p.at[:2]
        far = math.dist((x, y), middle)
        if far > NEAR_A_MINE or z is not None and point and not _down(p.at[2] + point[2], point[3], middle, x, y, z):
            continue
        best = min(best, (far, p.kind))
    return best[1]


def dig_facts(world, x: float, y: float, z: float | None = None) -> dict:
    """HOOK stations.Digging.hit: which mine the ore came out of. {} without the switch and away from the enemy's mines."""
    kind = _enemy(world, x, y, z) if on() else None
    return {"mine": "Enemy", "poi_type": "Combat_" + kind} if kind else {}


def ground(dig, x: float, y: float, z: float | None = None) -> str | None:
    """HOOK stations.Digging.ground: at an enemy mine the ground is dealt by the game's table for it. None: as always."""
    if not on() or _enemy(dig.world, x, y, z) is None:
        return None
    import random
    table = ENEMY_TABLES[max(1, min(4, dig._tier(x, y)))]
    return random.Random(f"{dig.seed} enemy mine {dig.square(x, y)}").choices(list(table), [1.0 / n for n in table.values()])[0]


def place_facts(placing, place) -> dict:
    """HOOK placing.put_up: whether that thing stands in the ranch's mine."""
    mine = getattr(placing.trade, "mine", None) if on() else None
    try:
        return {"mine": "Ranch"} if mine is not None and mine.inside(*place[:2]) else {}
    except Exception:  # noqa: BLE001 - it stands already; a missing fact must not undo that
        log.exception("[MINE] is it in the mine?")
        return {}


# --- the mine ----------------------------------------------------------------------------------------------------------
class Mine:
    def __init__(self, trade) -> None:
        self.trade, self.world, self.placing = trade, trade.world, trade.placing
        self.level, self.told = 1, 0                     # levels that are open; the highest one the challenges heard of
        self.gone: dict[str, list] = {}                  # kind of ground -> [pieces mined, the clock when it is full again]
        self.rocks: dict[int, tuple] = {}                # thing in the world -> (kind, foliage.Thing)
        self.entrance: int | None = None                 # the entrance whose rocks are drawn
        self.gather = None
        self._watch = 0
        self._own_dig = None
        self._keys, trade._keys = trade._keys, self.keys

    # -- the entrance --
    def _is(self, number: int) -> bool:
        from . import building
        key = self.placing.up.get(number)
        return number in self.world.things and building.data()["buildings"].get(key, {}).get("type") == TYPE

    def entrances(self) -> list[int]:
        return [n for n in list(self.placing.up) if self._is(n)]

    def origin(self, number: int):
        return self.placing.building.origin(self.placing.up[number], self.world.things[number])

    def inside(self, x: float, y: float) -> bool:
        from . import building
        x0, y0, x1, y1 = building.data()["plans"][PLAN]["box"]
        for number in self.entrances():
            (ox, oy, _), yaw = self.origin(number)
            way, dx, dy = math.radians(yaw), x - ox, y - oy
            u, v = dx * math.cos(way) + dy * math.sin(way), -dx * math.sin(way) + dy * math.cos(way)
            if x0 - IN_MINE <= u <= x1 + IN_MINE and y0 - IN_MINE <= v <= y1 + IN_MINE:
                return True
        return False

    # -- levels --
    def _tell(self) -> None:
        """Once for each new level, never twice (READ: the high watermark)."""
        while self.told < self.level:
            self.told += 1
            log.info("[MINE] level %d is open", self.told)
            events.tell("mine_level", level=self.told, mine="Ranch")

    def dig(self) -> str:
        """Opens the next level, paid out of the backpack. Raises Refused; then nothing was taken."""
        if not self.entrances():
            raise Refused("you have no mine: build a Mine Entrance on your ranch first")
        if self.level >= LEVELS:
            raise Refused(f"all {LEVELS} levels are open")
        from . import mine_stockpile
        if mine_stockpile.on():                          # ALTA_MINE_STOCKPILE: a full stockpile opens it
            return mine_stockpile.complete(self)
        self.trade.awake()
        take, short = plan(self.trade.bag, cost(self.level + 1))
        if short:
            raise Refused(f"you lack {missing(short)}")
        take_out(self.trade.bag, take)
        self.level += 1
        self.trade.changed()
        self._tell()
        return f"Level {self.level} of your mine is open."

    # -- the ore --
    def left(self, kind: str) -> float:
        gone = self.gone.get(kind)
        if gone is not None and self.world.clock >= gone[1]:
            del self.gone[kind]
            gone = None
        return max(0.0, full(self.level).get(kind, 0.0) - (gone[0] if gone else 0.0))

    def digging(self):
        from . import stations
        dig = getattr(stations.of(self.trade), "dig", None)
        if dig is None:                                  # ALTA_DIG is off: the same reckoning, without its hook on the swings
            if self._own_dig is None:
                from types import SimpleNamespace
                self._own_dig = stations.Digging(SimpleNamespace(trade=self.trade, world=self.world, anim=None))
            dig = self._own_dig
        return dig

    def hit(self, how: str) -> bool:
        """HOOK gathering._land: a swing lands. -> it was for one of these rocks."""
        if not self.rocks:
            return False
        from . import foliage, sound
        dig = self.digging()
        key = dig.tool(how)
        if key is None:
            return False
        eye, ahead = self.gather._aim()
        end = tuple(e + self.gather._reach(how) * a for e, a in zip(eye, ahead))
        for number, (kind, rock) in sorted(self.rocks.items(), key=lambda r: r[1][1].far(*eye[:2])):
            if number not in self.world.things or foliage._to_upright(eye, end, rock)[0] > rock.radius + foliage.SLACK:
                continue
            dig.worked_at = self.world.clock             # stations.py does not dig in the ground with the same swing
            left = self.left(kind)
            carved, got = dig.mined(kind, dig.tools()[key], left)
            gone = self.gone.setdefault(kind, [0.0, self.world.clock + BACK])
            gone[0] += carved
            sound.worked(self.world, "rock", name_of(item_of(kind)), "rock", left - carved < 0.01)
            from . import chips                          # ALTA_CHIPS
            chips.hit(self.gather, how, "rock", name_of(item_of(kind)), (rock.x, rock.y, rock.z), rock.radius)
            if left - carved < 0.01:
                gone[0] = max(gone[0], full(self.level)[kind])
                self._hide(number)
            for item, count in got.items():
                self.trade.hand_over({item: count})
                log.info("[MINE] %g %s with %s, %.0f pieces left", count, item, key, left - carved)
                events.tell("gather", item=item, count=count, tool=key, source="vein", mine="Ranch")
            return True
        return False

    def _hide(self, number: int) -> None:
        self.rocks.pop(number, None)
        if number in self.world.things:
            self.world.remove_thing(number)

    def tend(self) -> None:
        """What stands where: once a second, and it is cheap when nobody is near."""
        for number in [n for n in self.rocks if n not in self.world.things]:
            del self.rocks[number]
        mines = self.entrances()
        if mines:
            self._tell()                                 # the first level comes with the entrance
        if self.world.player is None:
            return
        here = self.world.player.position[:2]
        far, near = min(((math.dist(here, self.world.things[n].place[:2]), n) for n in mines), default=(math.inf, None))
        if far > (FORGET if near == self.entrance else SHOW):
            near = None
        if near != self.entrance:
            for number in list(self.rocks):
                self._hide(number)
            self.entrance = near
        if near is None:
            return
        self._button(near, "mine", "Building_MineEntrance")
        standing = {kind for kind, _ in self.rocks.values()}
        for (u, v), kind in zip(SPOTS, full(self.level)):
            if kind not in standing and self.left(kind) > 0.01:
                self._stand(near, kind, u, v)

    def _stand(self, entrance: int, kind: str, u: float, v: float) -> None:
        from . import foliage, loot
        from .terrain import LOWEST_GROUND
        origin, yaw = self.origin(entrance)
        for along in (u, 1750.0):                        # water behind the entrance: then on its other side
            x, y, _ = self.placing.building._at(origin, yaw, (along, v, 0.0))
            z = round(self.placing._ground(x, y), 1)
            if z >= LOWEST_GROUND:
                break
        else:
            return
        ore = _announced(ORE_MESH) if on("ALTA_MINE_ORE") else None
        scale, extent = (1.0, ORE_EXTENT) if ore else (SCALE, EXTENT)
        spawn = loot._spawn(loot.BAG_CARRIER, loot.placed(ore or ROCK_MESH), (x, y, z), round((yaw + v) % 360.0, 1))
        spawn.scale = (scale,) * 3
        try:
            number = self.world.add_thing(spawn).number
        except ValueError as ex:                         # no room in the messages now: the next look tries again
            log.debug("[MINE] no rock of %s: %s", kind, ex)
            return
        self.rocks[number] = kind, foliage.Thing("mine_" + kind, {"kind": "rock", "extent": extent}, (x, y, z, scale))
        self._button(number, "vein", NAMES[kind])

    def _button(self, number: int, kind: str, name: str) -> None:
        """The game's button for F, as other things have it (prompts.py). The loose rock's own says that F picks it up."""
        from . import prompts
        if not prompts.on():
            return
        word = (prompts.GAME, "DR_LogSled.InteractPrompt")                  # "Interact"
        prompts.KINDS.setdefault("mine", prompts.Kind(word, dot=(0.0, 0.0, 140.0)))         # the floor is 100 above the ground
        prompts.KINDS.setdefault("vein", prompts.Kind(word, dot=(0.0, 0.0, 80.0)))
        entity = self.world.things[number].entity
        if getattr(getattr(entity, "prompt", None), "kind", None) != kind:
            entity.prompt = prompts.Shown(entity, kind, (prompts.CONTENT, name + ".Name"))

    # -- F --
    def keys(self, pressed) -> None:
        """Before trade.Trade._keys: F at one of the rocks opens the mine's page."""
        from .trade import USE
        if pressed & USE and self.rocks:
            number = self.trade.in_front(self.rocks, REACH)
            if number is not None and (getattr(self.world, "aimed", None) == number or not self._other()):
                from . import shop_pages
                if shop_pages.at_thing(self.trade, number):
                    return
        self._keys(pressed)

    def _other(self) -> bool:
        trade = self.trade
        return (trade.loot is not None and trade.loot.nearest(trade.yaw) is not None or trade.shops.near() is not None
                or self.placing.near() is not None)

    def candle(self) -> str:
        """The candle of the challenge: one out of the backpack, in front of the player."""
        if not have(self.trade.bag, CANDLE):
            raise Refused("you have no Candle: a workbench makes them out of tallow")
        said = self.placing.put_up(CANDLE)               # raises Refused: then nothing was taken
        self.placing._take_one(CANDLE)
        return said

    # -- chat --
    def text(self) -> str:
        if not self.entrances():
            return "You have no mine. /build mine entrance puts one up; /build cost mine entrance tells what it takes."
        ore = ", ".join(f"{name_of(item_of(k))} {100 * self.left(k) / n:.0f}%" for k, n in full(self.level).items())
        from . import mine_stockpile
        more = mine_stockpile.text(self) if mine_stockpile.on() else "" if self.level >= LEVELS else f" Level {self.level + 1} takes {missing([([k], n) for k, n in cost(self.level + 1)])}: /mine dig."
        return f"Your mine: level {self.level} of {LEVELS} is open. The rocks behind the entrance: {ore}.{more}"

    def at_entrance(self) -> bool:
        return any(math.dist(self.world.player.position[:2], self.world.things[n].place[:2]) <= 2 * REACH for n in self.entrances())

    def command(self, rest: str) -> str:
        from . import mine_stockpile
        if mine_stockpile.on():
            return mine_stockpile.command(self, rest)
        word = rest.strip().lower()
        if word not in ("", "dig"):
            raise Refused("/mine tells how your mine stands, /mine dig opens the next level")
        if word and not self.at_entrance():
            raise Refused("you have to stand at your mine entrance")
        return self.dig() if word else self.text()

    # -- saving --
    def dump(self) -> dict:
        from . import mine_stockpile
        now = self.world.clock
        return {"level": self.level, "told": self.told,
                "gone": {k: [round(n, 1), round(back - now, 1)] for k, (n, back) in self.gone.items() if back > now},
                **mine_stockpile.saved(self)}

    def load(self, saved) -> None:
        if not isinstance(saved, dict) or not isinstance(saved.get("gone") or {}, dict):
            raise ValueError("no mine")
        level, told = (int(saved.get(k, d)) for k, d in (("level", 1), ("told", 0)))
        gone = {str(k): [max(0.0, float(n)), self.world.clock + min(BACK, max(0.0, float(back)))]
                for k, (n, back) in (saved.get("gone") or {}).items() if k in NAMES}
        from . import mine_stockpile
        self.stock = mine_stockpile.read(saved.get("stock"))
        self.level, self.told, self.gone = max(1, min(LEVELS, level)), max(0, min(LEVELS, told)), gone

    # -- a join --
    def joined(self, gather) -> None:
        """Every join: the swings of this join's gathering, and a look every second that ends with the join."""
        self.gather = gather
        if gather is not None:
            gather.mine = self
        for number in list(self.rocks):
            self._hide(number)
        self.entrance = None
        self._watch += 1
        self._look(self._watch)

    def _look(self, watch: int) -> None:
        if watch != self._watch:
            return
        self.world.at(self.world.clock + LOOK, lambda: self._look(watch))
        try:
            self.tend()
        except Exception:  # noqa: BLE001 - the next look tries again
            log.exception("[MINE] the look round the mine failed")


# --- the page in the game's list window ---------------------------------------------------------------------------------
def page(window, number: int):
    """For shop_pages.also: F at the entrance or at one of its rocks."""
    from .shop_pages import Line, Page
    mine = getattr(window.trade, "mine", None)
    if mine is None or not (number in mine.rocks or mine._is(number)):
        return None

    class MinePage(Page):
        hint = "Right click: do it"

        def title(self) -> str:
            return "Mine Entrance"

        def lines(self) -> list:
            from . import mine_stockpile
            out = [Line(f"Level {mine.level} of {LEVELS} is open")]
            if mine_stockpile.on():
                out += mine_stockpile.lines(self, mine) if mine.level < LEVELS else []
            elif mine.level < LEVELS:
                out += [Line(f"Dig level {mine.level + 1}", act=lambda level=mine.level: self._dig(level)), Line("- It takes:")]
                for key, n in cost(mine.level + 1):
                    there = have(self.trade.bag, key)
                    out.append(Line(f"- {n:g} {name_of(key)} (you have {there:g})", item=(key, n), iconed=f"- {name_of(key)} (you have {there:g})",
                                    short=f"- {n:g} {name_of(key)} " + ("(you have it)" if there >= n else "(you lack some)")))
            if not any(key == CANDLE for key in mine.placing.up.values()):
                out.append(Line(f"Put up a Candle (you have {have(self.trade.bag, CANDLE):g})", act=mine.candle, short="Put up a Candle"))
            out.append(Line("Rocks behind it, for your pickaxe:"))
            for kind, most in full(mine.level).items():
                left = mine.left(kind)
                back = mine.gone.get(kind)
                out.append(Line(f"- {name_of(item_of(kind))}: " + (f"{100 * left / most:.0f}% left" if left > 0.01 else
                                f"back in {max(1, math.ceil((back[1] - mine.world.clock) / 60))} min"),
                                short=f"- {name_of(item_of(kind))}" + ("" if left > 0.01 else ": mined out")))
            return out

        def _dig(self, level: int) -> str:
            if mine.level != level:                      # /mine dig was quicker: this row named another level
                raise Refused("look again: this level is open already")
            return mine.dig()
    return MinePage(window, number)


# --- what the other modules call ----------------------------------------------------------------------------------------
def of(trade) -> Mine | None:
    return getattr(trade, "mine", None)


def joined(server) -> Mine | None:
    """For ds/server.py, by name, after "stations" and "upgrades". Nothing without the switch."""
    trade = getattr(server, "trade", None)
    if trade is None or not on():
        return None
    from . import building, progress_save, shop_pages
    if not building.on() or trade.placing.building is None:
        log.warning("[MINE] off: a mine needs ALTA_BUILDING=1")
        return None
    if of(trade) is None:                                # asked again in a kept world: the same one
        trade.mine = Mine(trade)
        world = progress_save.world_register(server)
        if world is not None:
            progress_save.keep(world, "mine", trade.mine.dump, trade.mine.load)
    shop_pages.also(thing=page)
    trade.mine.joined(getattr(server, "gather", None))
    log.info("[MINE] on: level %d, told %d", trade.mine.level, trade.mine.told)
    return trade.mine
