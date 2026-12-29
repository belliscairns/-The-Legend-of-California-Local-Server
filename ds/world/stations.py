"""Stations that burn fuel, the stations that stand at places of the world, and digging (23 December 2026).
NOT SEEN in the game: tested offline only. Everything here is off without its switch, and then no byte to the game changes.

  ALTA_STATIONS=1        fuel: a campfire, furnace, kiln, stove or sawmill makes nothing without fuel in it, and good fuel makes
                         it faster. Server logic and chat lines only: by itself it sends nothing new to the game.
  ALTA_STATIONS_MOST=8   (with ALTA_STATIONS; 0 when it is not set) so many of the stations the game stands at outposts and
                         places ("lootable" ones) stand there, and one can craft at them. THIS sends something new: mesh
                         numbers that were never drawn, on the placed-thing form. Each is in every message.
  ALTA_DIG=1             digging with a pickaxe: "/camp dig", or a swing when gathering.py is off. ALTA_DIG=anywhere: also on
                         flat ground (for a test)
  ALTA_DIG_PIECE=10      the edge of one piece of ground, units (OURS: the game's own size is UNKNOWN)
Both need ALTA_TRADE=1. ds/server.py starts them with `joined(server)` (the hook is in the note holes-storage-stations.md).

FUEL, READ in the game's script DR_Component_AutoCrafter, part RootScript_0_TEMP_Fuel (reader/out/DR_Component_AutoCrafter.txt
lines 305 to 396), and the recipes in reader/out/all_DCR.txt (line numbers beside each table below):
  * a station has TEMP_FuelSlotCount slots for fuel. What fits: every type in TEMP_RequiredFuelTypes, or "any fuel"
    (STUI_TFuelType_TEMP_AllFuel) when the station names none [line 319];
  * it wants fuel while something is being made at it, a campfire always (TEMP_FuelAlwaysBurns) [339-343];
  * with no fuel burning it takes ONE piece out of the lowest slot [384-391]; with none there the crafting speed is 0 [374-381];
  * the piece burns for its BurnTime seconds; in a campfire that makes nothing at 1/30 of that speed
    (TEMP_FuelNotActiveConsumptionMult) [332-337, 351-362];
  * while it burns the station is faster by the fuel's AddCraftingSpeedScalar [348-349]: the speed is 1 + that
    (DR_Component_CraftingManager.txt line 92-97), a piece is done when its progress is over the recipe's seconds
    (DR_CraftingSlot.txt line 90). Oak is +4: five times as fast. Coke +0.25, coal and dense charcoal +0.2, charcoal +0.1;
  * a station with something in its fuel slots cannot be picked up (line 941, "PickupBlockedNotEmpty").
  A quirk of the game's own data, kept: plain Wood (timber_base) has only the type "wood" and not "any fuel" (all_DCR.txt
  line 46999), so it fits a campfire, a kiln and a primitive furnace, and NOT a stove or an industrial furnace; Lumber fits.
OURS, because the game's station window cannot be opened yet: the fuel comes from the backpack by a chat line
("/camp fuel wood 5") or by F at a station that waits for fuel. What is made still comes out of, and goes into, the
backpack: the station's own input and output slots (the counts are in SPECS, for the day they are built) are not made, and one
player makes one thing at a time (crafting.py). Not made either: the upgrades of a station (+20 % speed, one more lane), the
speed stats of things near it, and the glow of the fire (script 1190, never sent with a fire).

WHERE THE WORLD'S STATIONS STAND. READ: data/loot_tables.json "points" names 15 spawn points of the channel
ProcessingStations and the station each makes; the channel fills up to 100 points of a place, so all of them. Which place
has which point, and where in it, is in the game's own layouts of its places, read into
emulator_out/swarm2/npcs/data/poi_placements.json (331 station points in 80 kinds of places, MEASURED; copy it to
data/poi_placements.json to keep it with the server). Game data: never into Git, so it is read and not written here.
  * at every place the server knows (outposts.py: its outposts, and the other points once they are read from a game) the
    stations of that kind of place stand where the layout says, turned with the place;
  * OURS: the server's bandit camps (encounters.py) are no places of the game, so each kind of camp borrows the stations of
    one small place of the game (CAMPS below).
They are drawn like everything that is put up (loot.placed on the plain item: SEEN for the campfire and the sack), with
their own mesh number. They belong to the place: P does not take them, they are not saved as the player's.

DIGGING, READ in DR_Component_AttackType_Tool_Pick.txt (lines 356-470) and DR_Component_PlayerMining.txt (the part
GetMinedAmount): a pickaxe hit that meets nobody looks 250 ahead and asks the ground whether it can be mined; it carves a box
20 deep and 40 x 40 wide and high, wider by the pickaxe's MiningSize; what it carved comes back as minerals and amounts, and
the miner gets  floor(rest + pieces * AmountPerVoxel * (1 + MiningYield))  of each, the rest kept for the next hit.
The 18 kinds of ground and the mineral of each are the STUI_MiningSubstance_* assets (reader/out/all_STUI.txt 65809-65995).
INFERRED: how much of the box one hit removes is min(1, MiningStrength * MiningRemovalScalar): the four kinds of rock have
0.9, 0.3, 0.1, 0.033 and the four pickaxes 1, 3, 9, 27, so each pickaxe takes 0.9 of its own rock; the engine's own
formula was not read. UNKNOWN, so OURS: how large a piece of ground is (ALTA_DIG_PIECE), and WHAT THE GROUND IS MADE OF at a
spot: the game reads it from its ground data, which the server does not have. Here every 20 m square has one kind, dealt from
the world's number; a mineral lies only where the area's danger is at least the mineral's own tier; one can dig at a slope or
near a mine, not on flat land. No hole is seen in the game: how changed ground is sent is UNKNOWN.
WHERE THE PICKAXE DIGS (28 December 2026, the owner's note 77). READ Tool_Pick [52]: a ray of 250 from the head along the look;
only what it meets is asked whether it can be mined [53], and a look that meets nothing digs nothing [216]. MEASURED before this
(log respond-20261228-154851, 16:15:00 to :16): 14 swings gave ore, also with the look level (pitch -1.6) and up into the
air (+35.4), because the spot was 250 ahead of the body in x and y whatever the look was. Now Digging.aim() follows the look
and the swing digs where it meets ground; a look that meets none, or a house, a tree, a rock or a door first, digs nothing.
(With gathering.py on a swing digs too, when it worked on no rock: so it was in that log.)
OURS: what "ground" is. The server has the height map and where the game says the player's feet are, and no walls or
ceilings: so it is the map, carried down to his feet where he stands lower than it; and where he stands more than UNDER below
it (a shaft or a cave that the game draws itself: he stood 27.8 m under the map at the foot of Fish Creek Mine's lift) or
outside the map, only the level floor he stands on. A wall or a ceiling down there gives nothing (in the game a mine's wall can
be mined), and the chat says so once. The look is this join's
gathering's (its eye and aim), or combat's own when gathering.py is off. A server without combat knows no look: there the
spot is 250 ahead of the body, as it was."""
from __future__ import annotations

import copy
import json
import logging
import math
import os
import random
from dataclasses import dataclass
from pathlib import Path

from . import events, hooks
from .trade import Refused, data, find, name_of, pieces, plan, take_out
from .. import switches

log = logging.getLogger("ds.stations")

SWITCH, DIG_SWITCH = "ALTA_STATIONS", "ALTA_DIG"
WOOD, ANY, NO_WOOD, COAL, COKE = "wood", "any", "no_wood", "coal", "coke"      # STUI_TFuelType_WoodOnly, _TEMP_AllFuel, ...


@dataclass(frozen=True)
class Fuel:
    burn: float                              # ITF_IFuel.BurnTime, seconds
    faster: float                            # ITF_IFuel.AddCraftingSpeedScalar
    types: tuple                             # ITF_IFuel.FuelTypes


_SPECIAL = (WOOD, ANY)
FUELS = {                                    # READ all_DCR.txt, the line of BurnTime
    "timber_base": Fuel(20.0, 0.0, (WOOD,)),                       # 47000; its types are line 46999: wood only
    "timber_rare": Fuel(20.0, 0.0, _SPECIAL),                      # built on timber_abstract, 46971-46972
    "lumber_base": Fuel(15.0, 0.0, _SPECIAL),                      # 46951
    "timber_special_cypress": Fuel(20.0, 0.0, _SPECIAL), "timber_special_eucalyptus": Fuel(20.0, 0.0, _SPECIAL),
    "timber_special_finewood": Fuel(20.0, 0.0, _SPECIAL), "timber_special_hemlock": Fuel(20.0, 0.0, _SPECIAL),
    "timber_special_juniper": Fuel(20.0, 0.0, _SPECIAL), "timber_special_redwood": Fuel(20.0, 0.0, _SPECIAL),
    "timber_special_yellow_pine": Fuel(20.0, 0.0, _SPECIAL),
    "timber_special_joshua": Fuel(30.0, 0.0, _SPECIAL),            # 47173
    "timber_special_oak": Fuel(20.0, 4.0, _SPECIAL),               # 47242-47243
    "charcoal": Fuel(40.0, 0.1, (NO_WOOD, ANY)),                   # 34032-34034
    "charcoal_improved": Fuel(50.0, 0.2, (NO_WOOD, ANY)),          # 34054-34055
    "coal": Fuel(60.0, 0.2, (COAL, NO_WOOD, ANY)),                 # 14057-14059
    "coke": Fuel(180.0, 0.25, (COKE, NO_WOOD, ANY)),               # 34107-34109
}


@dataclass(frozen=True)
class Spec:
    """One kind of station (ITF_IAutoCrafter and ITF_ICraftingManager of its recipe)."""
    word: str                                # the crafting type, as data/trade.json names it in a recipe's "by"
    fuel: int = 0                            # TEMP_FuelSlotCount
    needs: tuple = ()                        # TEMP_RequiredFuelTypes; () with fuel slots: any fuel
    always: bool = False                     # TEMP_FuelAlwaysBurns
    idle: float = 1.0                        # TEMP_FuelNotActiveConsumptionMult
    out: int = 0                             # OutputStorageSlotCount (not made: see the module's text)
    lanes: int = 1                           # BaseCraftingSlotCount (not made)
    by_hand: bool = False                    # TEMP_ManuallyPowered: it stands still unless somebody works it
    logs: bool = False                       # TEMP_TakesLogs


_CAMPFIRE = Spec("campfire", 1, (WOOD,), True, 1 / 30, 2)              # all_DCR.txt 39529-39537
_PRIMITIVE = Spec("furnace", 1, (WOOD,), out=2)                        # 40024-40028
_INDUSTRIAL = Spec("furnace", 4, out=4, lanes=2)                       # 39655-39658
_BLAST = Spec("blast_furnace", 2, (COKE,), out=3)                      # 39402-39406
_STOVE = Spec("stove", 2, out=4)                                       # 40569-40572 (kitchen stove 39979-39982)
_PEDAL = Spec("pedal_saw", out=3, by_hand=True, logs=True)             # 40208-40212
_STAMP, _STAMP_2 = Spec("stamp_mill", out=12), Spec("stamp_mill", out=10, lanes=2)       # 40423-40425, 40497-40499
_RACK = Spec("tanning_rack", out=4)                                    # the lootable racks: 40796, 40820, 40841
SPECS = {
    "processing_station_campfire": _CAMPFIRE, "processing_station_campfire_lootable": _CAMPFIRE,
    "processing_station_campfire_a_lootable": _CAMPFIRE, "processing_station_campfire_b_lootable": _CAMPFIRE,
    "processing_station_primitive_furnace": _PRIMITIVE, "processing_station_primitive_furnace_lootable": _PRIMITIVE,
    "processing_station_industrial_furnace": _INDUSTRIAL, "processing_station_industrial_furnace_lootable": _INDUSTRIAL,
    "processing_station_blast_furnace": _BLAST, "processing_station_blast_furnace_lootable": _BLAST,
    "processing_station_kiln": Spec("kiln", 4, (WOOD,), out=4),        # 39820-39824
    "processing_station_kitchen_stove": _STOVE, "processing_station_stove": _STOVE,
    "processing_station_stove_lootable": _STOVE, "processing_station_stove_c_lootable": _STOVE,
    "processing_station_saw_mill": Spec("sawmill", 4, (NO_WOOD,), out=5, lanes=2, logs=True),          # 40097-40102
    "processing_station_saw_pedal_powered": _PEDAL, "processing_station_saw_pedal_powered_lootable": _PEDAL,
    "processing_station_saw_pedal_powered_old_automatic": Spec("sawmill", out=5, logs=True),           # 40272-40275
    "processing_station_stamp_mill": _STAMP, "processing_station_stamp_mill_lootable": _STAMP,
    "processing_station_stamp_mill_double": _STAMP_2, "processing_station_stamp_mill_double_lootable": _STAMP_2,
    "processing_station_kitchen_mill": Spec("kitchen_mill", out=4),    # 39925-39927
    "processing_station_tanning_rack_large": Spec("tanning_rack", out=4, lanes=2),                    # 40644-40646
    "processing_station_tanning_rack_primitive": Spec("tanning_rack", out=2),                         # 40766-40768
    "processing_station_tanning_rack_lootable": _RACK, "processing_station_tanning_rack_spanish_lootable": _RACK,
    "processing_station_tanning_rack_spanish_wall_lootable": _RACK,
}
REACH, AT_HAND = 350.0, 500.0                # placing.REACH: F and P; crafting.REACH: how near a station has to be
STAND, LEAVE = 15_000.0, 19_500.0            # OURS: a place's stations come at 150 m and go at 195 m (as a camp goes)
SLACK = 0.5                                  # seconds of work a fire may be short of: the steps of the server's clock
LOOK = 1.0                                   # seconds between two looks at which places are near
APART = 100.0                                # a station of the world stands no nearer than this to what is there
# OURS: which small place of the game a bandit camp of encounters.py borrows its stations from (the stations and where
# they stand in it are READ: the layouts file).
CAMPS = {"camp site": "PrimitiveLandingA", "trappers": "PrimitiveTrapperCamp", "moonshiners": "MoonshineShack",
         "loggers": "Stockpile", "target practice": "PrimitiveTrainingCamp"}
CHANNEL = "ProcessingStations"
LAYOUTS = (Path(__file__).resolve().parents[2] / "data" / "poi_placements.json",
           Path(__file__).resolve().parents[3] / "emulator_out" / "swarm2" / "npcs" / "data" / "poi_placements.json")

# --- digging ---
# The kinds of ground: (the mineral, MiningRemovalScalar). READ reader/out/all_STUI.txt, the line of each asset.
SUBSTANCES = {
    "dirt": (None, 1.0),                     # 65839: no mineral, and the pickaxe does not wear (IgnoreDurabilityLoss)
    "rock": ("stone", 0.9),                  # 65904 (and STUI_MiningSubstance_Stone 65967, the same numbers)
    "rock_t2": ("stone_t2", 0.3),            # 65915
    "rock_t3": ("stone_t3", 0.1),            # 65926
    "rock_t4": ("stone_t4", 0.033),          # 65937
    "clay": ("clay", 0.6),                   # 65809
    "coal": ("coal", 0.21),                  # 65819
    "copper": ("copper_ore", 0.2),           # 65829
    "gold": ("gold_nugget", 0.2),            # 65849
    "iron": ("iron_ore", 0.15),              # 65859
    "lead": ("lead_ore", 0.2),               # 65869
    "pure_iron": ("iron_pure_ore", 0.016),   # 65885
    "quartz": ("quartz", 0.022),             # 65895
    "salt": ("salt", 0.15),                  # 65948
    "silver": ("silver_ore", 0.2),           # 65958
    "sulfur": ("sulfur_ore", 0.45),          # 65976
    "tin": ("tin_ore", 0.07),                # 65986
}
# OURS: how often each kind is dealt to a 20 m square, among those the area's danger allows.
VEINS = {"dirt": 30, "rock": 30, "clay": 8, "iron": 6, "sulfur": 4, "rock_t2": 12, "copper": 5, "lead": 4, "silver": 3,
         "gold": 2, "rock_t3": 10, "coal": 6, "quartz": 4, "salt": 4, "tin": 4, "rock_t4": 8, "pure_iron": 2}
BOX = (20.0, 40.0, 40.0)                     # READ: the hit box 20 x 20 x 20, carved from -1 to +1 of it across and up
AHEAD = 250.0                                # READ: the hit looks so far ahead
LOOK_STEP = 25.0                             # OURS: the look is asked for ground every so far, then halved four times
UNDER = 260.0                                # OURS: feet so far under the map stand in a place the game cut itself (as true_ground.MOST_OFF)
SQUARE = 2000.0                              # OURS: one kind of ground for each 20 m square
IN_A_SQUARE, BACK = 4000.0, 1800.0           # OURS: pieces in a square before it is dug out; seconds until it is back
SLOPE, NEAR_A_MINE = 12.0, 6000.0            # OURS: degrees from which the ground counts as rock; units round a mine
MINES = ("mine", "mining", "quarry", "coalcave", "prospector")       # words in the game's names of its places
SWING = 13 / 30                              # seconds from the start of a swing to the hit (combat.BLOWS, as gathering.py)


def _on(name: str) -> bool:
    return switches.on(name, other=True)


def wanted() -> bool:
    return _on(SWITCH)


def dig_wanted() -> bool:
    return _on(DIG_SWITCH)


def needs_fuel(key: str) -> bool:
    """This kind of station makes nothing without fuel (its key in data/trade.json "placed")."""
    spec = SPECS.get(key)
    return bool(spec and spec.fuel)


def word(key: str) -> str | None:
    """The crafting type of a thing that stands: what data/trade.json says, else what the game's recipe is built on (the 9
    lootable campfires, furnaces, stamp mills and the pedal saw have no word there: make_trade.py reads only their own values)."""
    said = (data()["placed"].get(key) or {}).get("station")
    return said or (SPECS[key].word if key in SPECS else None)


def fits(key: str, fuel: str) -> bool:
    """READ: every type the station asks for must be among the fuel's; a station that asks for none takes "any fuel"."""
    spec, f = SPECS.get(key), FUELS.get(fuel)
    return bool(spec and spec.fuel and f and all(t in f.types for t in (spec.needs or (ANY,))))


def _stack(key: str) -> float:
    from .item_moves import most
    try:
        return float(most(key))
    except Exception:  # noqa: BLE001 - an item the server cannot give
        return 1.0


class Fire:
    """The fuel of one station that stands. Time is the world's clock; nothing runs between two questions."""

    def __init__(self, spec: Spec, now: float) -> None:
        self.spec, self.seen, self.where = spec, now, ""  # where: "station@x,y", the name it is saved by
        self.slots: dict[int, list] = {}                 # slot -> [fuel, how many]
        self.active: str | None = None                   # the piece that burns
        self.burnt = 0.0                                 # seconds of it that are gone
        self.busy_until = now                            # something is being made at it until then

    # -- what is in it --
    def count(self) -> float:
        return sum(n for _, n in self.slots.values())

    def empty(self) -> bool:
        return not self.slots

    def put(self, fuel: str, count: float) -> float:
        """Into the slots, onto a stack of the same first. -> how many went in."""
        left, high = float(count), _stack(fuel)
        for slot in sorted(self.slots):
            if self.slots[slot][0] == fuel and left > 0:
                more = min(left, high - self.slots[slot][1])
                if more > 0:
                    self.slots[slot][1] += more
                    left -= more
        for slot in range(self.spec.fuel):
            if slot not in self.slots and left > 0:
                self.slots[slot] = [fuel, min(left, high)]
                left -= self.slots[slot][1]
        return count - left

    def take_all(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for fuel, n in self.slots.values():
            out[fuel] = out.get(fuel, 0.0) + n
        self.slots.clear()
        return out

    def _light(self) -> bool:
        """One piece out of the lowest slot begins to burn (READ: Ledger.Keys().Min(), ModifyStackCount -1)."""
        if not self.slots:
            return False
        slot = min(self.slots)
        self.active, self.burnt = self.slots[slot][0], 0.0
        self.slots[slot][1] -= 1
        if self.slots[slot][1] <= 0:
            del self.slots[slot]
        return True

    # -- time --
    def advance(self, now: float) -> None:
        """Burn what burnt since the last look."""
        t = self.seen
        while t < now - 1e-9:
            busy = t < self.busy_until - 1e-9
            until = min(now, self.busy_until) if busy else now
            if self.active is None and not ((busy or self.spec.always) and self._light()):
                t = until                                # it wants none, or there is none: nothing burns
                continue
            rate = 1.0 if busy or not self.spec.always else self.spec.idle
            step = min(until - t, (FUELS[self.active].burn - self.burnt) / rate)
            self.burnt += step * rate
            t += step
            if self.burnt >= FUELS[self.active].burn - 1e-9:
                self.active, self.burnt = None, 0.0
        self.seen = max(self.seen, now)

    def work(self, seconds: float, now: float, faster: float = 0.0) -> float | None:
        """Something that takes `seconds` at speed 1 begins now; `faster`: what upgrades add to the speed. -> how long it takes with the fuel that is here, and the
        station is busy that long; None, and nothing begun, when the fuel does not last (the game's speed 0)."""
        self.advance(now)
        ahead = copy.deepcopy(self)
        took, left = 0.0, float(seconds)
        while left > 1e-9:
            if ahead.active is None and not ahead._light():
                if left <= SLACK:                        # OURS: the world's clock goes in steps; the game's does not
                    break
                return None
            fuel = FUELS[ahead.active]
            speed = 1.0 + fuel.faster + faster           # READ DR_Component_CraftingManager 12: a sum, never a product
            step = min(left / speed, fuel.burn - ahead.burnt)
            left -= step * speed
            ahead.burnt += step
            took += step
            if ahead.burnt >= fuel.burn - 1e-9:
                ahead.active, ahead.burnt = None, 0.0
        if self.active is None:
            self._light()                                # the first piece is taken now
        self.busy_until = now + took
        return took

    def speed(self, now: float) -> float:
        """The crafting speed now: 0 without fuel, else 1 + what the burning piece adds."""
        self.advance(now)
        fuel = self.active or (self.slots[min(self.slots)][0] if self.slots else None)
        return 1.0 + FUELS[fuel].faster if fuel else 0.0

    def busy(self, now: float) -> bool:
        return now < self.busy_until - 1e-9

    # -- saving --
    def dump(self) -> dict:
        return {"slots": {str(s): list(v) for s, v in self.slots.items()}, "active": self.active, "burnt": round(self.burnt, 2)}

    def load(self, saved: dict) -> None:
        self.slots = {int(s): [str(v[0]), float(v[1])] for s, v in (saved.get("slots") or {}).items()
                      if v[0] in FUELS and int(s) < self.spec.fuel and float(v[1]) > 0}
        active = saved.get("active")
        self.active, self.burnt = (active, float(saved.get("burnt") or 0.0)) if active in FUELS else (None, 0.0)


# --- the layouts of the game's places ---------------------------------------------------------------------------------
_layouts: dict[str, dict] = {}


def points(channel: str = CHANNEL) -> dict[str, str]:
    """{"DCR_LootSpawnPoint_Stove": "processing_station_stove_lootable"}: the game's spawn points of one channel and what
    stands at each (READ: data/loot_tables.json "points"; storage.py asks for the channel LegacyCollectible)."""
    from . import item_catalog, loot
    by_asset = {row.get("asset", "").rsplit(".", 1)[-1]: key for key, row in item_catalog.rows().items()}
    out = {}
    for name, point in loot.data()["points"].items():
        for spawn in point.get("spawns", ()):
            key = by_asset.get(spawn.get("container"))
            if spawn.get("channel") == channel and key:
                out[name] = key
    return out


def layouts(channel: str = CHANNEL) -> dict[str, list]:
    """{kind of place: [(what stands, x, y, z, yaw)]} in the place's own measure; {} when the file was never made."""
    if channel not in _layouts:
        found = _layouts[channel] = {}
        path = next((p for p in LAYOUTS if p.is_file()), None)
        if path is None:
            log.warning("[STATION] no layouts of the game's places (%s): nothing of %s stands at a place", LAYOUTS[0].name, channel)
            return found
        try:
            known = points(channel)
            for kind, rows in json.loads(path.read_text(encoding="utf-8")).items():
                here = [(known[r[0].rsplit(".", 1)[-1]], *(float(v) for v in r[1:5])) for r in rows
                        if isinstance(r, list) and len(r) >= 5 and r[0].rsplit(".", 1)[-1] in known]
                if here:
                    found[kind] = here
        except (OSError, ValueError, TypeError) as ex:
            log.warning("[STATION] the layouts cannot be read: %s: %s", type(ex).__name__, ex)
    return _layouts[channel]


def turned(at, yaw: float, x: float, y: float) -> tuple[float, float]:
    """A spot of a place's own measure in the world: turned by the place's yaw, then moved to where it stands."""
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return round(at[0] + x * c - y * s, 1), round(at[1] + x * s + y * c, 1)


# --- one join ---------------------------------------------------------------------------------------------------------
class Stations:
    """One for each join; `trade` is trade.Trade. It takes over four questions of placing.py and one of crafting.py for the
    things it knows, and hands every other on as it was."""

    def __init__(self, trade, anim=None, gather=None) -> None:
        self.trade, self.world, self.anim = trade, trade.world, anim
        self.fires: dict[int, Fire] = {}                 # number of the thing -> its fuel
        self.standing: dict[int, tuple] = {}             # the world's own stations: number -> (station, place, where)
        self.stood: dict[str, list] = {}                 # place -> the numbers that stand for it
        self.kept: dict[str, dict] = {}                  # "station@x,y" -> the fuel of one that is not in the world now
        self.waiting: dict[int, tuple] = {}              # number -> (crafting, job) that stands still for want of fuel
        self.jobs: dict[int, tuple] = {}                 # id of a job -> (the job, the station it is made at)
        self.most = self._number("ALTA_STATIONS_MOST", 0)   # 0: nothing of a place stands, nothing new is sent
        self._next_look, self._full = 0.0, False
        self.dig = Digging(self) if dig_wanted() else None
        if wanted():
            self._take_over()
        if self.dig is not None and anim is not None and hasattr(anim, "on_blow"):
            self.dig.gather = gather
            work = getattr(gather, "_work", None)
            if callable(work):                           # gathering.py is on: a swing that works on a rock or a tree is its

                def worked(*a, **k):
                    self.dig.worked_at = self.world.clock
                    return work(*a, **k)
                gather._work = worked

            def on_blow(how):
                try:
                    from . import fight_more             # ALTA_FIGHT=throw: what was thrown does not dig
                    if fight_more.threw(self.world, how):
                        return
                    self.dig.blow(how)
                except Exception:  # noqa: BLE001 - a fault here must not stop the swing
                    log.exception("[DIG] a swing could not be reckoned")
            # 10, after: the outermost and so the last to act. It hears of every swing when all the others are done,
            # also of one the throwing (throwing.py, 20) ended: so it was when this was hung on last, at the join's end.
            hooks.on(anim, "on_blow").add(on_blow, order=10, name="digging", kind="after", replace=True)

    def joined(self, anim=None, gather=None) -> None:
        """A kept world (ALTA_WORLD_START, ds/world/kept.py): these Stations live on with their Trade, and the next game is
        in. Fuel, fires and what was dug stay; the digging hangs on this join's swings and this join's gathering, as
        __init__ hangs it on the first join's. Nothing happens in the join that made them. Never called without the
        switch."""
        if anim is self.anim:
            return
        self.anim = anim
        if self.dig is not None and anim is not None and hasattr(anim, "on_blow"):
            self.dig.gather = gather
            work = getattr(gather, "_work", None)
            if callable(work):

                def worked(*a, **k):
                    self.dig.worked_at = self.world.clock
                    return work(*a, **k)
                gather._work = worked

            def on_blow(how):
                try:
                    from . import fight_more             # ALTA_FIGHT=throw: what was thrown does not dig
                    if fight_more.threw(self.world, how):
                        return
                    self.dig.blow(how)
                except Exception:  # noqa: BLE001 - a fault here must not stop the swing
                    log.exception("[DIG] a swing could not be reckoned")
            # 10, after: the outermost and so the last to act. It hears of every swing when all the others are done,
            # also of one the throwing (throwing.py, 20) ended: so it was when this was hung on last, at the join's end.
            hooks.on(anim, "on_blow").add(on_blow, order=10, name="digging", kind="after", replace=True)

    @staticmethod
    def _number(name: str, normal: int) -> int:
        try:
            return max(0, switches.number(name, normal, int))
        except ValueError:
            return normal

    def _take_over(self) -> None:
        placing, crafting, trade = self.trade.placing, self.trade.crafting, self.trade
        self._near, self._greeting, self._use, self._take = placing.near, placing.greeting, placing.use, placing.take
        self._stations, feed = crafting.stations, trade.feed_input
        placing.near, placing.greeting, placing.use, placing.take = self.near, self.greeting, self.use, self.take
        crafting.stations = self.stations

        def _next(job):                                  # crafting.Crafting._next: the next piece, by the fuel
            try:
                seconds = self.piece(crafting, job)
            except Exception:  # noqa: BLE001 - a fault in the fuel must not stop the crafting
                log.exception("[STATION] the fuel could not be reckoned")
                seconds = job.seconds
            crafting.begun(job, seconds)                 # ALTA_CRAFT_BAR
            if seconds is not None:                      # None: it waits; _go_on calls this again when fuel is put in
                self.world.at(self.world.clock + seconds, lambda: crafting._made(job))
        crafting._next = _next

        def feed_input(buttons, yaw, in_window=False):
            feed(buttons, yaw, in_window)
            self.look()
        trade.feed_input = feed_input

    # -- which thing --
    def key_of(self, number: int) -> str | None:
        if number in self.standing:
            return self.standing[number][0]
        return self.trade.placing.up.get(number)

    def _where(self, number: int, key: str) -> str:
        x, y, _ = self.world.things[number].place
        return f"{key}@{round(x)},{round(y)}"

    def fire(self, number: int) -> Fire | None:
        """The fuel of a station that stands; None for a thing that burns none."""
        key = self.key_of(number)
        if key is None or number not in self.world.things or not needs_fuel(key):
            return None
        fire = self.fires.get(number)
        if fire is None:
            fire = self.fires[number] = Fire(SPECS[key], self.world.clock)
            fire.where = self._where(number, key)
            saved = self.kept.pop(fire.where, None)
            if saved:
                try:
                    fire.load(saved)
                except Exception as ex:  # noqa: BLE001 - a saved fire that cannot be read is an empty one
                    log.warning("[STATION] the saved fuel of %s cannot be read: %s: %s", fire.where, type(ex).__name__, ex)
        return fire

    def tidy(self) -> None:
        for number in [n for n in self.fires if n not in self.world.things]:
            fire = self.fires.pop(number)
            if fire.where and (fire.slots or fire.active):   # the world was made anew under it: its fuel waits
                self.kept[fire.where] = fire.dump()
            self.waiting.pop(number, None)
        for number in [n for n in self.standing if n not in self.world.things]:
            del self.standing[number]

    def stations(self) -> dict[str, int]:
        """crafting.Crafting.stations, with the lootable stations the player put up and the world's own: the nearest of a kind."""
        out, things = dict(self._stations()), self.world.things
        x, y = self.world.player.position[:2]
        far = {w: math.dist((x, y), things[n].place[:2]) for w, n in out.items()}
        mine = [(n, key) for n, key in self.trade.placing.up.items() if not (data()["placed"].get(key) or {}).get("station")]
        for number, key in [*mine, *((n, s[0]) for n, s in self.standing.items())]:
            w = word(key)
            if w is None or number not in things:
                continue
            away = math.dist((x, y), things[number].place[:2])
            if away <= AT_HAND and away < far.get(w, math.inf):
                out[w], far[w] = number, away
        return out

    def station_for(self, recipe: str) -> int | None:
        """The thing a recipe is made at: None by hand (a recipe for the hand is made by hand even beside a station)."""
        from .crafting import recipes
        r = recipes().get(recipe) or {}
        if "hand" in r.get("by", ()):
            return None
        near = self.trade.crafting.stations()
        return next((near[w] for w in r.get("by", ()) if w in near), None)

    def at_hand(self) -> int:
        """The station the player means: the one looked at, else the nearest. Refused: none is near."""
        self.tidy()
        number = self.trade.placing.near()
        if number is not None and self.key_of(number) in SPECS:
            return number
        things, (x, y) = self.world.things, self.world.player.position[:2]
        near = [(math.dist((x, y), things[n].place[:2]), n) for n in (*self.trade.placing.up, *self.standing)
                if n in things and self.key_of(n) in SPECS]
        near = [(far, n) for far, n in near if far <= AT_HAND]
        if not near:
            raise Refused("no station stands near you")
        return min(near)[1]

    # -- what crafting.py asks --
    def needs_fuel(self, number: int) -> bool:
        return self.fire(number) is not None

    def speed(self, number: int) -> float:
        """How fast this station works now: 1 for one that burns nothing, 0 for one that is out of fuel."""
        fire = self.fire(number)
        return 1.0 if fire is None else fire.speed(self.world.clock)

    def take_fuel(self, number: int, seconds: float, faster: float = 0.0) -> float | None:
        """A piece that takes `seconds` (at speed 1; `faster`: what upgrades add to it) begins at this station. -> how long it takes there; None: not enough fuel."""
        fire = self.fire(number)
        return float(seconds) / (1.0 + faster) if fire is None else fire.work(seconds, self.world.clock, faster) if faster else fire.work(seconds, self.world.clock)

    def piece(self, crafting, job) -> float | None:
        """crafting.Crafting._next: the seconds of the next piece, or None when it has to wait for fuel."""
        known = self.jobs.get(id(job))
        if known is not None and known[0] is job and known[1] in self.world.things:
            number = known[1]
        else:
            number = self.station_for(job.recipe)
        if len(self.jobs) > 50:
            self.jobs.clear()
        from . import upgrades                           # ALTA_UPGRADES: job.seconds while it is off
        beside = getattr(job, "together", 0) > 0         # of another lane: ready with the first, no work of its own
        plain = upgrades.piece(self.trade, job)
        if number is None:
            return plain
        self.jobs[id(job)] = (job, number)
        seconds = self.take_fuel(number, plain) if beside or plain >= job.seconds else self.take_fuel(number, job.seconds, job.seconds / plain - 1.0)
        if seconds is not None:
            return seconds
        job.together = 0                                 # it waits for fuel: the lanes begin again with it
        self.waiting[number] = (crafting, job)
        key = self.key_of(number)
        self.trade.say(f"{name_of(key)} has no fuel: {job.left:g} to make wait for it. F at it puts in one piece out of your "
                       f"backpack, /camp fuel wood 5 more. It takes {self.takes(key)}.")
        return None

    def _go_on(self, number: int) -> None:
        crafting, job = self.waiting.get(number, (None, None))
        if job is None:
            return
        del self.waiting[number]
        if crafting.job is job:                          # else it was stopped meanwhile
            crafting._next(job)

    # -- fuel by hand --
    def takes(self, key: str) -> str:
        names = list(dict.fromkeys(name_of(f) for f in sorted(FUELS, key=lambda f: ("special" in f, f != "timber_base"))
                                   if fits(key, f)))       # the plain ones first
        return ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")

    def fuel_text(self, number: int) -> str:
        fire, key = self.fire(number), self.key_of(number)
        if fire is None:
            return f"{name_of(key)} burns no fuel."
        now = self.world.clock
        fire.advance(now)
        parts = [pieces(n, f) for _, (f, n) in sorted(fire.slots.items())]
        burning = ""
        if fire.active:
            left = FUELS[fire.active].burn - fire.burnt
            burning = f"{name_of(fire.active)} burns, {left:.0f} s left" + (f", {1 + FUELS[fire.active].faster:g} times as fast" if FUELS[fire.active].faster else "")
        said = "; ".join(s for s in (burning, ("in it: " + ", ".join(parts)) if parts else "") if s) or "no fuel in it"
        return f"Fuel ({fire.spec.fuel} slot{'s' if fire.spec.fuel > 1 else ''}, takes {self.takes(key)}): {said}."

    def add_fuel(self, number: int, text: str = "", count: float | None = None) -> str:
        """Fuel out of the backpack into a station. `text` "": the plainest that fits. Raises Refused."""
        fire, key, bag = self.fire(number), self.key_of(number), self.trade.bag
        if fire is None:
            raise Refused(f"{name_of(key)} burns no fuel")
        have = {k for _, k, _ in bag.slots.values() if k in FUELS}
        good = sorted((k for k in have if fits(key, k)), key=lambda k: (FUELS[k].faster, FUELS[k].burn, k))
        if text.strip():
            fuel = find(text, sorted(FUELS))
            if not fits(key, fuel):
                raise Refused(f"{name_of(fuel)} does not go into {name_of(key)}: it takes {self.takes(key)}")
            if fuel not in have:
                raise Refused(f"you have no {name_of(fuel)}")
        elif good:
            fuel = good[0]
        else:
            raise Refused(f"you carry no fuel for {name_of(key)}: it takes {self.takes(key)}")
        there = sum(n for _, k, n in bag.slots.values() if k == fuel)
        from . import lawless_marks                      # ALTA_LAWLESS_ITEMS, READ: a private station takes no lawless fuel
        own = number in self.trade.placing.up
        if own and (left := lawless_marks.clean(fuel, there)) != there:
            if left < 1:
                raise Refused(lawless_marks.refused("Lawless fuel does not go into your own station"))
            there = left
        want = min(there, 1.0 if count is None else count)
        if want < 1 or want != int(want):
            raise Refused("say a whole number")
        fire.advance(self.world.clock)
        went = fire.put(fuel, want)
        if went <= 0:
            raise Refused(f"the fuel slots of {name_of(key)} are full")
        take_out(bag, plan(bag, [[fuel, went]])[0])
        if own:
            lawless_marks.clean_went()
        self.trade.changed()
        log.info("[STATION] %g %s into %s (entity %d)", went, fuel, key, number)
        self._go_on(number)
        return f"Put {pieces(went, fuel)} into {name_of(key)}." + ("" if went == want else " It is full now.")

    def empty_fuel(self, number: int) -> str:
        fire, key = self.fire(number), self.key_of(number)
        if fire is None or fire.empty():
            raise Refused(f"there is no fuel in {name_of(key)}" + (" (the piece that burns stays)" if fire and fire.active else ""))
        if fire.busy(self.world.clock):
            raise Refused(f"something is being made at {name_of(key)}: wait for it, or /craft stop")
        fire.advance(self.world.clock)
        back = fire.take_all()
        said = self.trade.hand_over(back)
        return f"Out of {name_of(key)}: {', '.join(pieces(n, k) for k, n in back.items())}." + (f" {said}" if said else "")

    # -- F and P --
    def near(self) -> int | None:
        self.tidy()
        return self._near() or self.trade.in_front(self.standing, REACH)

    def greeting(self, number: int) -> str:
        if number not in self.standing:
            return self._greeting(number)
        key = self.standing[number][0]
        return f"{name_of(key)}: " + ("F shows what you can make at it" if word(key) else "it stands here")

    def _makes(self, key: str, station: str) -> str:
        """What placing.Placing.use says of a station, for one that data/trade.json gives no station word."""
        from .crafting import recipes
        crafting = self.trade.crafting
        now = {recipes()[k]["item"]: k for k, r in recipes().items() if station in r["by"] and crafting.most(k)}
        if station == "campfire" and len(now) == 1:
            return crafting.start(*now.values()) + " F again adds one."
        makes = sorted({name_of(r["item"]) for r in recipes().values() if station in r["by"]})
        if now:
            return (f"{name_of(key)}, you have what it takes for: " + ", ".join(sorted(map(name_of, now))[:20])
                    + ".\n/craft and the name makes it.")
        return (f"{name_of(key)}: {', '.join(makes[:30])}" + (f" and {len(makes) - 30} more" if len(makes) > 30 else "")
                + ".\n/recipes and a name tells what it costs, /craft makes it.")

    def use(self, number: int) -> str:
        key = self.key_of(number)
        if number in self.waiting and self.waiting[number][0].job is not self.waiting[number][1]:
            del self.waiting[number]                     # what waited was stopped (/craft stop): F is F again
        if number in self.waiting:                       # OURS: F feeds a station that stands still for want of fuel
            return self.add_fuel(number)
        station = word(key) if key else None
        if number in self.standing or (station and not (data()["placed"].get(key) or {}).get("station")):
            said = self._makes(key, station) if station else f"{name_of(key)}: there is nothing to do with it yet."
        else:
            said = self._use(number)
        return said + ("\n" + self.fuel_text(number) if self.fire(number) is not None else "")

    def take(self, number: int) -> str:
        if number in self.standing:
            raise Refused(f"{name_of(self.standing[number][0])} belongs to this place: it stays")
        fire = self.fire(number)
        if fire is not None:
            fire.advance(self.world.clock)
            if not fire.empty():                         # READ: PickupBlockedNotEmpty
                raise Refused(f"take the fuel out of {name_of(self.key_of(number))} first: /camp fuel take")
        said = self._take(number)
        self.fires.pop(number, None)                     # the piece that burnt goes out with it
        self.tidy()
        return said

    # -- the world's own stations --
    def places(self) -> list[tuple]:
        """(name of the place, kind of layout, (x, y, z), yaw, read from the game or not) of every place the server knows."""
        out = []
        for p in getattr(getattr(self.world, "outposts", None), "places", ()) or ():
            out.append((p.key, p.kind, tuple(p.at), float(p.yaw), p.source == "read"))
        for manager in getattr(getattr(self.world, "life", None), "managers", ()) or ():
            for camp in getattr(manager, "stand", ()) if hasattr(manager, "camp") else ():
                kind = CAMPS.get(getattr(camp, "name", ""))
                if kind:
                    x, y = camp.middle[:2]
                    name = f"camp {camp.name}@{round(x)},{round(y)}"
                    out.append((name, kind, (x, y, None), random.Random(name).uniform(-180.0, 180.0), False))
        return out

    def look(self) -> None:
        """Called with every input of the game: once a second the stations of the places near the player come and go."""
        now = self.world.clock
        if now < self._next_look or self.world.player is None:
            return
        self._next_look = now + LOOK
        try:
            self._come_and_go()
        except Exception:  # noqa: BLE001 - the player comes first
            log.exception("[STATION] the stations of the places could not be looked after")
            self._next_look = now + 30.0

    def _come_and_go(self) -> None:
        self.tidy()
        x, y = self.world.player.position[:2]
        known, plans = {}, layouts()
        for name, kind, at, yaw, read in self.places():
            if kind in plans:
                known[name] = (kind, at, yaw, read, math.dist((x, y), at[:2]))
        for name in [n for n in self.stood if n not in known or known[n][4] > LEAVE]:
            for number in self.stood.pop(name):
                self.leave(number)
        for name, (kind, at, yaw, read, far) in sorted(known.items(), key=lambda kv: kv[1][4]):
            if far <= STAND and name not in self.stood:
                self.stood[name] = self._stand(name, plans[kind], at, yaw, read)

    def leave(self, number: int) -> None:
        """One of the world's own goes; the fuel in it is kept for when the player comes back."""
        if number in self.standing and number in self.world.things:
            fire = self.fires.pop(number, None)
            if fire is not None and (fire.slots or fire.active):
                fire.advance(self.world.clock)
                self.kept[self._where(number, self.standing[number][0])] = fire.dump()
            self.waiting.pop(number, None)
            self.world.remove_thing(number)
        self.standing.pop(number, None)

    def _ground(self, x: float, y: float) -> float:
        land = self.trade.placing.land
        known = land.at(x, y) if land else None
        return self.world.approximate_ground_height(x, y) if known is None else known

    def _stand(self, name: str, rows: list, at, yaw: float, read: bool) -> list[int]:
        from . import loot
        from .placing import picture
        out = []
        for key, lx, ly, lz, turn in rows:
            row = data()["placed"].get(key)
            if row is None or len(self.standing) >= self.most:
                continue
            x, y = turned(at, yaw, lx, ly)
            # a place read from the game has its houses there: the layout's own height. Else the ground, wherever that is.
            z = round(at[2] + lz, 1) if read and at[2] is not None else round(self._ground(x, y), 1)
            if any(t.kind != "animal" and math.dist((x, y), t.place[:2]) < APART for t in self.world.things.values()):
                continue
            try:
                spawn = loot._spawn(loot.BAG_CARRIER, picture(row), (x, y, z), round((yaw + turn + 180.0) % 360.0 - 180.0, 1))
                number = self.world.add_thing(spawn).number
            except Refused:
                continue                                 # a picture that was never tried
            except Exception as ex:  # noqa: BLE001 - no room in the messages, or it cannot be made: the others stay known
                if not self._full:
                    self._full = True
                    log.warning("[STATION] no more stations of the places: %s: %s", type(ex).__name__, ex)
                break
            self.standing[number] = (key, name, f"{key}@{round(x)},{round(y)}")
            out.append(number)
            log.info("[STATION] %s of %s is entity %d at %.0f,%.0f,%.0f", key, name, number, x, y, z)
        return out

    # -- the chat --
    def command(self, rest: str) -> str:
        """/camp fuel ..., /camp dig, /camp stations."""
        first, _, more = rest.strip().partition(" ")
        first, more = first.lower(), more.strip()
        if first == "dig":
            if self.dig is None:
                raise Refused("digging is switched off (ALTA_DIG=1)")
            return self.dig.by_chat()
        if not wanted():
            raise Refused("the fuel of stations is switched off (ALTA_STATIONS=1)")
        if first == "stations":
            self.tidy()
            there = sorted({name_of(s[0]) for s in self.standing.values()})
            return ("Stations of this place: " + ", ".join(there) + "." if there else "No station of a place stands near you.") + \
                (f" {len(layouts())} kinds of places have stations." if layouts() else " The layouts of the game's places are not there.")
        number = self.at_hand()
        if first != "fuel" or not more:
            return self.fuel_text(number)
        if more.lower() in ("take", "out", "back"):
            return self.empty_fuel(number)
        words = more.split()
        count = 1.0
        if len(words) > 1 and words[-1].replace(".", "", 1).isdigit():
            count, words = float(words[-1]), words[:-1]
        elif words[-1].lower() == "all":
            count, words = 1e6, words[:-1]
        return self.add_fuel(number, " ".join(words), count)

    # -- saving --
    def dump(self) -> dict:
        self.tidy()
        fires = dict(self.kept)
        for number, fire in self.fires.items():
            key = self.key_of(number)
            if key and number in self.world.things and (fire.slots or fire.active):
                fire.advance(self.world.clock)
                if fire.slots or fire.active:
                    fires[fire.where or self._where(number, key)] = fire.dump()
        return {"fires": fires, "dig": self.dig.dump() if self.dig is not None else self._dig_kept}

    _dig_kept: dict = {}

    def load(self, saved: dict | None) -> None:
        saved = saved if isinstance(saved, dict) else {}
        self.kept = {str(k): v for k, v in (saved.get("fires") or {}).items() if isinstance(v, dict)}
        self._dig_kept = saved.get("dig") if isinstance(saved.get("dig"), dict) else {}
        if self.dig is not None:
            self.dig.load(self._dig_kept)


def cut_off(land, feet: tuple) -> bool:
    """Whether he stands where the height map does not help: more than UNDER below it, or where there is no map (OURS)."""
    from . import terrain, true_ground
    known = true_ground.of(land) if isinstance(land, terrain.Terrain) else land          # a land of a test is taken as it is
    here = known.at(*feet[:2]) if known is not None else None
    return here is None or feet[2] < here - UNDER


def floor_of(land, feet: tuple):
    """The ground round the player as the server knows it: a function (x, y) -> its height, None where it knows none.
    `land` is terrain.Terrain or None, `feet` where the game says he stands. OURS, see the module's text: the map, carried
    down to his feet; only the level floor under his feet where he stands more than UNDER below the map, or where there is
    no map."""
    from . import terrain, true_ground
    x, y, z = feet
    if cut_off(land, feet):
        return lambda x, y: z
    known = true_ground.of(land) if isinstance(land, terrain.Terrain) else land
    lower = min(0.0, z - known.at(x, y))

    def at(x: float, y: float) -> float | None:
        high = known.at(x, y)
        return None if high is None else high + lower
    return at


class Digging:
    """Digging with a pickaxe. See the module's text for what is the game's and what is ours."""

    def __init__(self, stations: Stations) -> None:
        self.stations, self.trade, self.world = stations, stations.trade, stations.world
        self.rest: dict[str, float] = {}                 # READ: MineralRemainders, what was dug but is not a whole piece yet
        self.dug: dict[tuple, list] = {}                 # square -> [pieces gone, when it is back]
        self.seed = switches.text("ALTA_WORLD_SEED") or "622"
        self.anywhere = switches.text(DIG_SWITCH).strip().lower() == "anywhere"
        self._zones, self._zones_read = None, False
        self.gather, self.worked_at = None, -1.0         # gathering.py of this join, and when it last worked on something
        self.combat = None                               # combat.py of this join (joined): the look, when gathering.py is off
        self._told: set = set()
        try:
            self.piece = max(1.0, switches.number("ALTA_DIG_PIECE", 10.0))
        except ValueError:
            self.piece = 10.0

    # -- which tool --
    @staticmethod
    def tools() -> dict[str, dict]:
        """{"pickaxe_t1": {"strength": 1, "size": 0, "yield": 0, "tier": 1}} of the game's four pickaxes (READ: the stats of
        their recipes, in data/gathering.json "tools"). With ALTA_WEAPON_MORE also Berg's Mighty Pick, which that file lacks."""
        from . import gathering, weapons
        out, rows, berg = {}, gathering.data().get("tools", {}), "pickaxe_legendary_thrown"
        if weapons._on("ALTA_WEAPON_MORE", "0"):
            rows = {**rows, berg: weapons.tool_row(berg)}
        for key, row in rows.items():
            stats = row.get("stats") or {}
            if "MiningStrength" in stats:
                out["pickaxe_t1" if key == "pickaxe" else key] = {
                    "strength": float(stats["MiningStrength"]), "size": float(stats.get("MiningSize", 0.0)),
                    "yield": float(stats.get("MiningYield", 0.0)), "tier": int(row.get("tier", 1))}
        return out

    def tool(self, how: str | None = None) -> str | None:
        """The pickaxe of this swing: `how` as weapons.py names what is in the hand ("pickaxe", "pickaxe_t3"), else what the
        hand holds; with no hands to ask, the best one in the backpack (OURS, for a server without ALTA_WEAPON)."""
        tools = self.tools()
        named = {"pickaxe": "pickaxe_t1"}.get(how, how) if how else None
        if named:
            return named if named in tools else None
        anim = self.stations.anim
        if anim is not None and hasattr(anim, "slots"):
            held = anim.slots.get(getattr(anim, "slot", 0)) if getattr(anim, "slot", 0) else None
            held = {"pickaxe": "pickaxe_t1"}.get(held, held)
            return held if held in tools else None
        bag = self.world.bag
        mine = [k for _, k, _ in bag.slots.values() if k in tools] if bag is not None else []
        return max(mine, key=lambda k: tools[k]["strength"]) if mine else None

    # -- what the ground is --
    def _tier(self, x: float, y: float) -> int:
        if not self._zones_read:
            self._zones_read = True
            try:
                from . import zones
                start = self.world.start or self.world.player.position
                self._zones = zones.Zones.load(start)
            except Exception as ex:  # noqa: BLE001 - then every area is of danger 1
                log.info("[DIG] the areas are not known (%s): only what lies in danger 1 is dealt", type(ex).__name__)
        facts = self._zones.facts(x, y) if self._zones is not None else {}
        return int(facts.get("tier", 1))

    @staticmethod
    def _item_tier(item: str | None) -> int:
        from . import item_catalog
        try:
            return int(item_catalog.rows().get(item, {}).get("tier") or 1) if item else 1
        except ValueError:
            return 1

    def square(self, x: float, y: float) -> tuple[int, int]:
        return math.floor(x / SQUARE), math.floor(y / SQUARE)

    def ground(self, x: float, y: float, z: float | None = None) -> str:
        """The kind of ground of the square there (OURS: dealt, the same in every run of one world). `z`: how high the spot
        lies, when that is known: an enemy's mine is a mine only down in the ground (mine.py)."""
        from . import mine                               # ALTA_MINE: the game's own table at an enemy mine
        if (dealt := mine.ground(self, x, y, z)) is not None:
            return dealt
        tier = self._tier(x, y)
        kinds = [k for k in VEINS if self._item_tier(SUBSTANCES[k][0]) <= tier]
        return random.Random(f"{self.seed} ground {self.square(x, y)}").choices(kinds, [VEINS[k] for k in kinds])[0]

    def why_not(self, x: float, y: float, z: float | None = None) -> str:
        """"" when the ground there can be dug."""
        land = self.trade.placing.land
        if land is not None:
            from .terrain import LOWEST_GROUND
            height = land.at(x, y)
            if height is not None and height < LOWEST_GROUND:
                return "that is under water"
        if self.anywhere or land is None:
            return ""
        from . import mine                               # ALTA_MINE: down in an enemy's mine all the ground is rock (not over it)
        if z is not None and cut_off(land, (x, y, z)) and mine.dig_facts(self.world, x, y, z):
            return ""
        slope = land.slope(x, y)
        if slope is None or slope >= SLOPE:
            return ""
        for p in getattr(getattr(self.world, "outposts", None), "places", ()) or ():
            if any(w in p.kind.lower().replace("_", "") for w in MINES) and math.dist((x, y), p.at[:2]) <= NEAR_A_MINE:
                return ""
        return "the ground here is soft earth with nothing in it: dig at a slope, a cliff or a mine"

    # -- a hit --
    def box(self, size: float) -> float:
        """How many pieces of ground lie in the box one hit carves (READ: the box; OURS: the size of a piece)."""
        return BOX[0] * (BOX[1] * (1.0 + size)) * (BOX[2] * (1.0 + size)) / self.piece ** 3

    def mined(self, kind: str, tool: dict, most: float = math.inf) -> tuple[float, dict[str, float]]:
        """One hit into this kind of ground. -> (pieces carved, {mineral: how many whole ones}); the rest is kept."""
        item, removal = SUBSTANCES[kind]
        carved = min(most, self.box(tool["size"]) * min(1.0, tool["strength"] * removal))
        if item is None or carved <= 0:
            return carved, {}
        from . import gathering
        each = float(gathering.data().get("digging", {}).get("per_piece", {}).get(item, 0.0))
        total = self.rest.get(item, 0.0) + carved * each * (1.0 + tool["yield"])
        whole = math.floor(total + 1e-9)
        self.rest[item] = total - whole
        return carved, ({item: float(whole)} if whole else {})

    def spot(self) -> tuple[float, float]:
        """The spot AHEAD of the body in x and y, whatever the look is: only for a server that knows no look (see aim)."""
        x, y, _ = self.world.player.position
        way = math.radians(self.trade.yaw)
        return x + AHEAD * math.cos(way), y + AHEAD * math.sin(way)

    def _look(self) -> tuple | None:
        """(the eye, the look as a vector of length 1, the feet) of this join's player; None when the server knows no look."""
        gather, combat = self.gather, self.combat
        if getattr(gather, "combat", None) is not None and callable(getattr(gather, "_aim", None)):
            eye, ahead = gather._aim()
            return tuple(eye), tuple(ahead), tuple(gather.feet())
        if combat is None:
            return None
        from . import foliage                            # gathering.py is off: the same eye and look, asked of combat itself
        return tuple(combat.eye()), foliage.facing(combat.pitch, combat.yaw), tuple(combat.feet())

    def aim(self) -> tuple | None:
        """Where this hit digs: (x, y, z) of the ground the pickaxe's look meets within AHEAD of the eye (READ Tool_Pick [52]).
        None when the look meets no ground, or something that is not ground before it: then nothing is dug (READ [53], [216]).
        (x, y, None) of the spot ahead of the body when the server knows no look."""
        look = self._look()
        if look is None:
            return (*self.spot(), None)
        eye, ahead, feet = look
        floor = floor_of(self.trade.placing.land, feet)
        pitch = math.degrees(math.asin(max(-1.0, min(1.0, ahead[2]))))

        def at(far: float) -> tuple:
            return tuple(e + far * a for e, a in zip(eye, ahead))

        def under(far: float) -> bool:
            x, y, z = at(far)
            high = floor(x, y)
            return high is not None and z <= high
        far = next((n * LOOK_STEP for n in range(1, math.ceil(AHEAD / LOOK_STEP) + 1) if under(n * LOOK_STEP)), None)
        if far is None:
            log.info("[DIG] the pickaxe's look (pitch %+.1f) meets no ground within %g units of the eye: nothing is dug", pitch, AHEAD)
            return None
        free = far - LOOK_STEP
        for _ in range(4):
            half = (free + far) / 2
            free, far = (free, half) if under(half) else (half, far)
        first = self._in_the_way(eye, ahead, far)
        if first:
            log.info("[DIG] the pickaxe's look (pitch %+.1f) meets %s before the ground: nothing is dug", pitch, first)
            return None
        return at(far)

    @staticmethod
    def _in_a_house(at: tuple) -> bool:
        """Does this spot lie in a cell that settlement_ground.py calls solid?"""
        from . import settlement_ground
        inside = getattr(settlement_ground.ground(), "_inside", None)
        there = inside(at[0], at[1]) if inside is not None else None
        return there is not None and there[0] is not None and bool(settlement_ground.solid(*there[:3]))

    def _in_the_way(self, eye: tuple, ahead: tuple, far: float) -> str:
        """What the look meets nearer than the ground `far` along it: "houses", "trees", "rocks", "logs", "built", "doors"
        (whole_swing._ways, the arms' own question); "" for nothing, and without gathering.py, which knows them. Never
        raises: then nothing is in the way."""
        if self.gather is None:
            return ""
        try:
            from . import whole_swing
            # The solid parts of a settlement are known in coarse cells: the yard of Fish Creek Mine lies in some of them and nothing
            # stands there. Who stands in such a cell himself is not behind a wall, so the cells do not count for him (29 December 2026)
            within = any(self._in_a_house(at) for at in (eye, self.gather.feet()))
            near = min((one for one in whole_swing._ways(self.gather, eye, ahead)
                        if one[1] != "ground" and one[0] < far and not (within and one[1] == "houses")),
                       key=lambda one: one[0], default=None)
            return near[1] if near else ""
        except Exception:  # noqa: BLE001 - the digging goes on without that question
            log.exception("[DIG] what stands in the pickaxe's way could not be asked")
            return ""

    def hit(self, key: str, at: tuple | None = None) -> str | None:
        """One hit of this pickaxe into the ground its look meets: `at` as aim() gives it, asked here when it is not given.
        -> what the chat says, or None: also when the look meets no ground. Raises Refused."""
        tool = self.tools()[key]
        self.trade.awake()
        if at is None:
            at = self.aim()
            if at is None:
                return None
        x, y, z = at
        why = self.why_not(x, y, z)
        if why:
            raise Refused(why)
        square, now = self.square(x, y), self.world.clock
        gone = self.dug.get(square)
        if gone is not None and now >= gone[1]:
            gone = None
        left = IN_A_SQUARE - (gone[0] if gone else 0.0)
        if left <= 0:
            raise Refused(f"this spot is dug out (back in {max(0.0, gone[1] - now) / 60:.0f} min): try 20 m on")
        kind = self.ground(x, y) if z is None else self.ground(x, y, z)
        carved, got = self.mined(kind, tool, left)
        self.dug[square] = [(gone[0] if gone else 0.0) + carved, gone[1] if gone else now + BACK]
        item = SUBSTANCES[kind][0]
        first = square not in self._told
        self._told.add(square)
        if item is None:
            return "Loose dirt: nothing is in it. Try 20 m on." if first else None
        said = self.trade.hand_over(got) if got else ""
        from . import mine                               # ALTA_MINE: whether it came out of an enemy mine
        for mineral, count in got.items():
            events.tell("gather", item=mineral, count=count, tool=key, source="mine", **mine.dig_facts(self.world, x, y, z))
            log.info("[DIG] %g %s out of %s with %s", count, mineral, kind, key)
        if got:
            return f"Dug out {', '.join(pieces(n, k) for k, n in got.items())}." + (f" {said}" if said else "")
        if first:
            share = min(1.0, tool["strength"] * SUBSTANCES[kind][1])
            return (f"You dig into {name_of(item)}" + ("" if share >= 0.5 else f": hard ground for {name_of(key)}, a better pickaxe takes more")
                    + ". Keep going.")
        return None

    def blow(self, how: str) -> None:
        """A swing begins (weapons: on_blow). With a pickaxe it digs when it lands."""
        key = self.tool(how)
        if key is None or self.world.player is None:
            return
        meets = getattr(self.gather, "_meets_somebody", None)
        try:
            if callable(meets) and meets(how):           # the swing is for the man in front
                return
        except Exception:  # noqa: BLE001
            pass
        opens = getattr(self.gather, "_opens", None)
        try:
            wait = float(opens(how)) if callable(opens) else SWING
        except Exception:  # noqa: BLE001
            wait = SWING
        self.world.at(self.world.clock + wait + 0.05, lambda: self._land(key))       # just after gathering.py's own

    def _land(self, key: str) -> None:
        health = getattr(self.world, "health", None)
        if self.world.player is None or getattr(health, "down", False) or getattr(health, "current", 1) <= 0:
            return
        if self.world.clock - self.worked_at < 0.2:      # this swing worked on a rock that stands there
            return
        at = self.aim()
        if at is None:                                   # into the air, or at a wall: nothing is dug
            look = self._look()
            if look is not None and "floor" not in self._told and cut_off(self.trade.placing.land, look[2]):
                self._told.add("floor")                  # OURS: once a join. The arms may well show a hit there
                self.trade.say(f"Down here only the floor can be dug: look at it, {AHEAD / 100:g} m from your eye at most.")
            return
        try:
            said = self.hit(key, at)
        except Refused as ex:
            said, mark = str(ex)[:1].upper() + str(ex)[1:] + ".", ("no", self.square(*at[:2]))
            if mark in self._told:                       # once for each square is enough
                return
            self._told.add(mark)
        if said:
            self.trade.say(said)

    def by_chat(self) -> str:
        """/camp dig: one hit without a swing."""
        key = self.tool()
        if key is None:
            raise Refused("take a pickaxe in your hand first" if self.stations.anim is not None and hasattr(self.stations.anim, "slots")
                          else "you have no pickaxe")
        at = self.aim()
        if at is None:
            raise Refused(f"look at the ground: the pickaxe digs where you look, {AHEAD / 100:g} m from your eye at most")
        x, y, z = at
        kind = self.ground(x, y) if z is None else self.ground(x, y, z)
        said = self.hit(key, at)
        item = SUBSTANCES[kind][0]
        rest = f" ({self.rest.get(item, 0.0):.2f} of the next {name_of(item)})" if item else ""
        return (said or f"A hit with {name_of(key)} into {kind.replace('_', ' ')}.") + rest

    def dump(self) -> dict:
        return {"rest": {k: round(v, 4) for k, v in self.rest.items() if v > 0}}

    def load(self, saved: dict | None) -> None:
        rest = (saved or {}).get("rest") if isinstance(saved, dict) else None
        self.rest = {str(k): float(v) for k, v in (rest or {}).items() if 0 <= float(v) < 1}


# --- what the other modules call ---------------------------------------------------------------------------------------
def of(trade) -> Stations | None:
    return getattr(trade, "stations", None)


def attach(trade, anim=None, gather=None) -> Stations | None:
    """The stations of this join; None, and nothing touched, without ALTA_STATIONS and ALTA_DIG."""
    if trade is None or not (wanted() or dig_wanted()):
        return None
    if of(trade) is not None:                            # asked twice: the same one
        return of(trade)
    made = Stations(trade, anim, gather)
    trade.stations = made
    return made


def _keeper(server):
    for name in ("progression", "gameplay"):
        keeper = getattr(getattr(server, name, None), "keeper", None)
        if keeper is not None:
            return keeper
    return None


_kept: dict = {}                             # within one run of the server: the stations of the join before


def _back(keeper, name: str, made, before) -> None:
    """What was saved goes into `made`. The newest is: the file when the keeper writes with the player's save (its `owner`,
    as gameplay.py reads it), else the part of the join before in this run, else the file. A part that cannot be read stays
    in the file: the keeper is told not to write over it."""
    stored = (getattr(keeper, "_stored", {}) or {}).get(name) if keeper is not None else None
    saved = stored
    if before is not None and before is not made and getattr(keeper, "owner", None) is None:
        try:
            saved = before.dump()
        except Exception as ex:  # noqa: BLE001 - then the file's
            log.warning("[%s] the join before cannot be asked: %s: %s", name.upper(), type(ex).__name__, ex)
    if not saved:
        return
    try:
        made.load(saved)
    except Exception as ex:  # noqa: BLE001
        failed = getattr(keeper, "failed_loads", None)
        if isinstance(failed, set):
            failed.add(name)
        log.warning("[%s] what was saved is not back, it stays in the file: %s: %s", name.upper(), type(ex).__name__, ex)


def joined(server) -> Stations | None:
    """For ds/server.py, once for each join, after the trade, the progression and the gameplay are made. Never raises."""
    try:
        made = attach(getattr(server, "trade", None), getattr(server, "body_anim", None), getattr(server, "gather", None))
        if made is None:
            return None
        if made.dig is not None:                         # this join's look, for where the pickaxe digs (Digging.aim)
            made.dig.combat = getattr(server, "combat", None)
        from . import progress_save
        keeper, world = _keeper(server), progress_save.world_register(server)
        if world is not None:                            # a saved game: fuel, fires and what was dug are the WORLD's
            def back(saved) -> None:                     # what cannot be read stays in the file, and is not written over
                if not isinstance(saved, dict) or not isinstance(saved.get("fires") or {}, dict):
                    raise ValueError("no fires")
                made.load(saved)
            progress_save.keep(world, "stations", made.dump, back)
            progress_save.moved(progress_save.character_register(server), world, "stations")
            keeper = world
        else:
            if keeper is not None:
                keeper.add("stations", made.dump, made.load)
            _back(keeper, "stations", made, _kept.get("stations"))
        _kept["stations"] = made
        log.info("[STATION] fuel %s, digging %s, at most %d stations of places stand (%d kinds of places have some)%s",
                 "on" if wanted() else "off", "on" if made.dig is not None else "off", made.most if wanted() else 0,
                 len(layouts()) if wanted() and made.most else 0,
                 "" if keeper is not None else "; nothing of it is saved to the disk (no keeper: ALTA_SAVE with the progression)")
        return made
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[STATION] left out: %s: %s", type(ex).__name__, ex)
        return None
