"""Stations that work by themselves, and the rules round them (25 December 2026). NOT SEEN in the game: tested offline only.

  ALTA_STATION_WORK=1     or some of these words, each a part of its own (1 = all). Off: nothing changes.
    queue       a furnace, kiln, stove, campfire, tanning rack, stamp mill, mill or saw has a queue of its own. F opens its page: give it
                work, walk away, collect at the station. Yield, speed, lanes and fuel use of its upgrades act, and what stands
                round it (sun, workshop, kitchen). Fuel is asked for when ALTA_STATIONS=1: then the page has a row to put it in
    bench       F at a workbench opens the list of what it makes; F at the Woodworking Table opens the furniture list
    boxes       materials also come out of the storage cabinet or crate of the claim one stands on (materials.py)
    learn       recipes that only a station's upgrade or a piece of kitchen furniture brings are locked until it is there
    blueprints  six buildings and the furniture with a scroll need their scroll read first
    scrolls     a scroll that a shop or a chest gives as Uncommon, Rare or Epic teaches the recipe of that quality
Needs ALTA_TRADE=1; the pages need ALTA_WINDOW_PAGES=1 and ALTA_SHOP_WINDOW=buy (without them "queue" and "bench" stay off, for
nobody could collect). Nothing new goes to the game: the pages are the list window that was SEEN, the notices the banner that was SEEN.

READ, emulator_out/swarm4/game-side/reader/out:
  * DR_Component_AutoCrafter.txt: a station crafts by itself into an output container of OutputStorageSlotCount slots [4]; what has no room is
    Overflow [37, 39], pushed in as soon as there is room [6, 40], and nothing new is begun before [1, BlockCraftBegin]. It cannot be
    picked up while anything is in input, output or fuel (lines 932 to 941). A hand-driven one stands still without a crafter [28, 29].
  * DR_CraftingSlot.txt: one piece after the other [35, 36]; its result is made when it is done, with the ingredients it was made of [39];
    ResultCount * (1 + AddProcessingYieldScalar), rounded up [27]; a table is rolled that many times [32, DR_Lib_Loot line 51]. The
    fuel is an ingredient when it says so [39]: Joshua wood. Stopping gives all materials back [58, 59].
  * DR_Component_CraftingManager.txt state [10]: lanes = the station's own + upgrades; state [12]: speed = 1 + the SUM of all that
    makes it faster (fuel, upgrades, buffs). (upgrades.py and stations.py reckon the same sum.)
  * DR_Component_AutoCrafter.txt line 351 to 354: fuel burns at 1 + ModFuelConsumption.
  * DR_Worker_UpgradeableLearnCraftingRecipes.txt: an upgrade teaches ITS station, not the company ("we now store the recipe on the
    processing station").
  * DR_Component_ProcessingStation_TanningRack.txt [0], [13]: by day, with no building piece above it: DCR_Buff_TanningRack_Outside, +0.3 speed.
  * DCR_Building_Workshop: DCR_Buff_WorkshopBuff, +0.2 speed and -0.1 fuel for things of type Industrial that stand in it (INDUSTRIAL).
  * DR_Component_ProcessingStation_Stove.txt [3], [5]: KitchenCraft gives each meal one point of strength and one of comfort a level, ten at
    most (DCR_Item_HiddenIngredient_KitchenCraft_1 to _10); FurnitureBonus_CookingSpeed adds to the speed. Who gives them: KITCHEN (all_DCR.txt),
    to the stoves in the same House, and within 600 units and 200 up or down; the Dutch oven and the skillet when they stand ON the stove.
    "Unique": two sinks count once. The cabinets have no such word: each counts.
  * no recipe of the game has the crafting type Carpentry (all_STUI.txt, MEASURED: 0 of 564), so the Woodworking Table makes NOTHING in this build;
    232 recipes are of type Furnish, the build mode's.
  * the shops' tables name the quality of a scroll (data/loot_tables.json, extras SetQuality_*); DR_CraftingRecipeItem teaches the recipe of
    the scroll's own quality (learning.py). OURS: the server's things carry no quality of their own for a scroll, so the character's save
    keeps "a Rare one of these was got", and the best that is new is read first.
OURS: the page; one queue for all lanes, each lane takes the next piece of it; ENTRIES kinds and crafting.MOST pieces at most; the pedal saw works while
the player is within reach; "on the stove" is within ON_STOVE; a roof is the floor plan of a house (building.building_at); a station that is gone keeps what
is in it for the next one of its kind; time passes only while the server runs; that a character of an older save, who knows
every recipe (learning.old_save), is not locked out of anything here either; the kind of wood of a special log (INFERRED from its name).

NOTHING IS LOST OR DOUBLED: materials are taken once, when the work is given; each piece keeps its own until it is done. A piece's result is worked
out first; then, in one step, the piece leaves its lane and the result is in the output. When it cannot be made, its materials go there instead.
Saved with the world (part "station_work"), by "key@x,y" as salvage.py does."""
from __future__ import annotations

import logging
import math

from . import events, inventory
from .trade import Refused, data, name_of, pieces
from .. import switches

log = logging.getLogger("ds.station_work")

SWITCH, PART = "ALTA_STATION_WORK", "station_work"
WORDS = ("queue", "bench", "boxes", "learn", "blueprints", "scrolls")
AUTO = ("furnace", "blast_furnace", "kiln", "stove", "campfire", "tanning_rack", "stamp_mill", "kitchen_mill", "pedal_saw", "sawmill")
BENCHES = ("workbench", "makeshift_workbench", "weapon_mod_bench")
CARPENTER = "carpenter_bench"
EVERY, EPS = 1.0, 1e-6
ENTRIES = 6                                              # OURS: kinds of work that wait at one station
REACH, ON_STOVE = 350.0, 200.0                           # placing.REACH; OURS
TEXT_FIRST, TEXT_LAST = 23000, 23049                     # announced: the notices of this file
SUN = ("Direct Sunlight", 0.3, 0.0)                      # READ all_DCR.txt line 23190
WORKSHOP = ("Workshop Ingenuity", 0.2, -0.1)             # READ line 23202
INDUSTRIAL = ("processing_station_blast_furnace", "processing_station_industrial_furnace", "processing_station_kiln",
              "processing_station_stamp_mill")           # READ: STU_TItemType_Industrial (the double mill is not one)
NEAR, UP_DOWN = 600.0, 200.0                             # READ: ValidDistance, MaxVerticalOffset
# thing -> (KitchenCraft, cooking speed, counts once, only on the stove). READ all_DCR.txt
KITCHEN = {
    "furniture_cabinet_sink": (1, 0.0, True, False), "furniture_icebox": (2, 0.0, True, False), "furniture_cookbook": (2, 0.0, True, False),
    "furniture_dutch_oven": (1, 0.0, True, True), "furniture_molcajete": (1, 0.0, True, False), "furniture_pastry_board": (1, 0.0, True, False),
    "furniture_skillet": (1, 0.0, True, True), "storage_cabinet_remote_pantry": (1, 0.0, True, False),
    "furniture_cabinet": (0, 0.1, False, False), "furniture_cabinet_corner": (0, 0.1, False, False), "furniture_cabinet_double": (0, 0.15, False, False),
}
MOST_CRAFT = 10
PROVIDES = {"furniture_dutch_oven": ("animal_fat", "ingredient_syrup"), "furniture_molcajete": ("food_preserves",)}      # learning.PROVIDED
# building -> its recipe. READ all_STUI.txt: UnlockedByOtherMeans
BLUEPRINTS = {"building_lumbermill": "building_lumber_mill", "building_mine_entrance_tier3": "building_mine_entrance",
              "building_stables": "building_stables", "building_storage_shed": "building_storage_shed",
              "building_trading_post": "building_trading_post", "building_workshop": "building_workshop"}
# furniture -> its recipe, the ones whose scroll a shop has (MEASURED). The trophies, the plaques and the props have no scroll that
# anything gives, or none at all: they stay open (OURS, as learning.NO_SOURCE).
FURNITURE = {"furniture_armchair": "armchair", "furniture_bed_double": "bed_double", "furniture_bed_poster": "bed_poster", "furniture_couch": "couch",
             "furniture_cabinet_sink": "furniture_cabinet_sink", "furniture_icebox": "furniture_icebox",
             "storage_cabinet_remote_pantry": "pantry", "furniture_rug_bear": "rug_bear", "furniture_wardrobe": "wardrobe"}
# READ all_DCR.txt: ModFuelConsumptionBase of a station (39817, 40095), multiplied with 1 + ModFuelConsumption (DR_Component_AutoCrafter 354);
# OnlyOneLaneCraftsAtATime (40103; DR_Component_CraftingManager 358: every lane but the first active one has speed 0)
FUEL_BASE = {"processing_station_kiln": -0.5, "processing_station_saw_mill": -0.25}
ONE_LANE = ("processing_station_saw_mill",)
YIELD, FUEL, NAMED = "Crafting_AddProcessingYieldScalar", "ModFuelConsumption", "Crafting_NamedWoodChanceMult"
LOG_STATS = {"yellow_pine": "IsPine", "finewood": "IsFineWood"}      # the others: Is + the name
_warned: set = set()


def words() -> frozenset:
    said = {w.strip().lower() for w in switches.text(SWITCH).replace(" ", ",").split(",")} - {"", "0", "off", "no", "false"}
    if said & {"1", "on", "yes", "true"}:
        said = said - {"1", "on", "yes", "true"} | set(WORDS)
    for word in sorted(said - set(WORDS) - _warned):
        _warned.add(word)
        log.warning("%s: nothing is called %r; there are: %s", SWITCH, word, ", ".join(WORDS))
    return frozenset(said & set(WORDS))


def _pages() -> bool:
    from . import shop_pages, shop_window
    return shop_pages.enabled() and shop_window.has("buy")


def has(word: str) -> bool:
    return word in words() and (word not in ("queue", "bench") or _pages())


# --- the sums ---------------------------------------------------------------------------------------------------------
def log_stats(key: str) -> dict:
    """What a log says of itself to the table of the saw: {} for a plain one."""
    for start in ("log_named_", "log_special_"):
        if key.startswith(start):
            kind = key[len(start):]
            return {"CraftingOutput_Log_IsNamed": 1.0, "CraftingOutput_Log_" + LOG_STATS.get(kind, "Is" + kind.capitalize()): 1.0,
                    **({"CraftingOutput_Log_IsLegendary": 1.0} if start == "log_special_" else {})}      # READ DCR_Log_Special_*
    return {}


def _held(entry: dict, stats: dict) -> bool:
    def there(need) -> bool:
        return need.get("min", -math.inf) <= sum(stats.get(s, 0.0) for s in need["stats"]) <= need.get("max", math.inf)
    return all(there(n) for n in entry.get("needs", ())) and not any(there(n) for n in entry.get("not", ()))


def rolled(table: str, times: int, rng, tier: int, stats: dict) -> dict[str, float]:
    """A recipe's table, `times` times. Its "all" tables (the saw's) with what the stats add to their chances, which loot.roll leaves out
    (READ: chance * (add + scalar * the stat)); every other one as loot.roll does it."""
    from . import loot
    out: dict[str, float] = {}

    def add(got: dict) -> None:
        for key, n in got.items():
            out[key] = out.get(key, 0) + n

    def once(name: str, deep: int) -> None:
        row = loot.data()["tables"].get(name) or {}
        if "one" in row or not any(e.get("chance_mods") or e.get("table") for e in row.get("all", ())):
            add(loot.roll(name, rng, tier, stats))
            return
        for entry in row["all"]:
            if not _held(entry, stats):
                continue
            chance = float(entry.get("chance", 100))
            for mod in entry.get("chance_mods", ()):
                chance *= mod.get("add", 0) + mod.get("scalar", 1) * sum(stats.get(s, 0.0) for s in mod["stats"])
            if rng.random() * 100.0 >= chance:
                continue
            if "table" in entry and deep < 5:
                once(entry["table"], deep + 1)
            elif "item" in entry:
                add({entry["item"]: rng.randint(int(entry.get("min", 1)), int(entry.get("max", 1)))})
    for _ in range(times):
        once(table, 0)
    return {k: float(n) for k, n in out.items() if n > 0}


def recipe_name(recipe: str) -> str:
    """"Rugged Axe", "Rare Rugged Axe" for a recipe of a better quality."""
    from .learning import QUALITIES, QUALITY, OTHER_NAME
    row = data()["recipes"].get(recipe)
    what = name_of(row["item"]) if row else recipe.replace("_", " ").capitalize()
    word = recipe.rsplit("_", 1)[-1]
    if word in QUALITIES[1:4] and recipe[:-len(word) - 1] in {OTHER_NAME.get(k, k) for k in QUALITY}:
        return f"{word.capitalize()} {what}"
    return what


# --- what one station holds ---------------------------------------------------------------------------------------------
class Lane:
    """One piece in work."""

    def __init__(self, recipe: str, used: dict, done: float = 0.0) -> None:
        self.recipe, self.used, self.done = recipe, used, done


def _items(saved) -> dict[str, float]:
    return {str(k): float(n) for k, n in dict(saved).items() if float(n) > 0}


class Machine:
    def __init__(self, key: str) -> None:
        from .storage import Box
        self.key, self.queue, self.lanes = key, [], []   # queue: [[recipe, [what each piece is made of]]]
        self.out, self.over = Box(key), {}               # what is ready; what had no room there
        self.told = None                                 # the state the player was told last

    def empty(self) -> bool:
        return not (self.queue or self.lanes or self.out.slots or self.over)

    def left(self) -> dict[str, int]:
        """{recipe: pieces still to make}, the one in work first."""
        out: dict[str, int] = {}
        for lane in self.lanes:
            out[lane.recipe] = out.get(lane.recipe, 0) + 1
        for recipe, each in self.queue:
            out[recipe] = out.get(recipe, 0) + len(each)
        return out

    def settle(self, size: int) -> None:
        for key in list(self.over):
            self.over[key] -= self.out.put(key, self.over[key], size)
            if self.over[key] <= EPS:
                del self.over[key]

    def dump(self) -> dict:
        return {"queue": [[recipe, [dict(u) for u in each]] for recipe, each in self.queue],
                "lanes": [[lane.recipe, dict(lane.used), round(lane.done, 2)] for lane in self.lanes],
                "out": self.out.dump(), "over": dict(self.over)}

    @classmethod
    def load(cls, key: str, saved: dict) -> "Machine":
        from .crafting import recipes
        made = cls(key)
        made.over = _items(saved.get("over") or {})
        for slot, held in (saved.get("out") or {}).items():
            if str(slot).isdigit() and float(held[1]) > 0:   # a box may keep other things beside its slots
                made.out.slots[int(slot)] = [str(held[0]), float(held[1])]

        def back(used: dict) -> None:                    # a recipe this server does not know (any more): its materials are ready to take
            for item, n in used.items():
                made.over[item] = made.over.get(item, 0.0) + n
        for recipe, used, done in saved.get("lanes") or ():
            if recipe in recipes():
                made.lanes.append(Lane(str(recipe), _items(used), max(0.0, float(done))))
            else:
                back(_items(used))
        for recipe, each in saved.get("queue") or ():
            each = [_items(u) for u in each]
            if recipe in recipes():
                if each:
                    made.queue.append([str(recipe), each])
            else:
                for used in each:
                    back(used)
        return made


class Work:
    """All stations of a trade. Made once for each trade.Trade; again() at every join."""

    def __init__(self, trade) -> None:
        self.trade, self.world, self.placing = trade, trade.world, trade.placing
        self.machines: dict[str, Machine] = {}           # "key@x,y" -> what it holds
        self._clock, self._turn = self.world.clock, 0
        placing = self.placing
        self._greeting, self._use, self._take = placing.greeting, placing.use, placing.take
        placing.greeting, placing.use, placing.take = self.greeting, self.use, self.take
        self.again()

    def again(self) -> None:
        """At every join. What a join planned goes with it (kept.py); the clock of the last look stays: in a kept world (ALTA_WORLD_START)
        the stations have worked on while nobody was there."""
        self._turn += 1
        turn = self._turn
        self.world.at(self.world.clock + EVERY, lambda: self._look(turn))

    # -- which one --
    def _standing(self) -> dict:
        from . import stations
        part = stations.of(self.trade)
        return {n: row[0] for n, row in part.standing.items()} if part is not None else {}

    def key_of(self, number) -> str | None:
        return (self.placing.up.get(number) or self._standing().get(number)) if number in self.world.things else None

    def word(self, number) -> str | None:
        from . import stations
        key = self.key_of(number)
        return stations.word(key) if key else None

    def is_auto(self, number) -> bool:
        return has("queue") and self.word(number) in AUTO

    def spec(self, number):
        from .stations import SPECS, Spec
        return SPECS.get(self.key_of(number)) or Spec(self.word(number), out=4)

    def _where(self, number: int) -> str:
        x, y = self.world.things[number].place[:2]
        return f"{self.key_of(number)}@{round(x)},{round(y)}"

    def numbers(self) -> list[int]:
        return [n for n in (*self.placing.up, *self._standing()) if n in self.world.things and self.word(n) in AUTO]

    def machine(self, number: int) -> Machine:
        from . import lineup
        where, key = self._where(number), self.key_of(number)
        if where not in self.machines:
            self.machines[where] = Machine(key)
            if number in self.placing.up and not lineup.still(self.world.things[number]):      # OURS, as storage.py: what was in one that is gone is in the next one
                here = {self._where(n) for n in self.numbers()}
                gone = next((w for w, m in self.machines.items() if w not in here and m.key == key and not m.empty()), None)
                if gone is not None:
                    self.machines[where] = self.machines.pop(gone)
        return self.machines[where]

    def near(self, words) -> list[int]:
        """The stations of these kinds within reach of the crafting, the nearest first."""
        from .crafting import REACH as reach
        at = self.world.player.position[:2]
        found = sorted((math.dist(at, self.world.things[n].place[:2]), n) for n in self.numbers() if self.word(n) in words)
        return [n for far, n in found if far <= reach]

    def attended(self, number: int) -> bool:
        """Somebody works the pedals (OURS: within reach of it and on his feet)."""
        player, health = self.world.player, getattr(self.world, "health", None)
        return player is not None and not getattr(health, "down", False) \
            and math.dist(player.position[:2], self.world.things[number].place[:2]) <= REACH

    # -- what makes it better --
    def _upgrades(self, number: int, stat: str) -> float:
        from . import upgrades
        part = upgrades.of(self.trade)
        return part.total(number, stat) if part is not None and number in self.placing.up else 0.0

    def _houses(self, place) -> list[str]:
        building = self.placing.building
        return building.building_at(*place[:2]) if building is not None else []

    def kitchen(self, number: int) -> tuple[int, float, set]:
        """(KitchenCraft, cooking speed, the things that stand with this stove)."""
        if self.word(number) != "stove":
            return 0, 0.0, set()
        x, y, z = self.world.things[number].place
        craft, speed, seen = 0, 0.0, set()
        for other, key in self.placing.up.items():
            if key not in KITCHEN or other not in self.world.things:
                continue
            level, faster, once, on_it = KITCHEN[key]
            place = self.world.things[other].place
            near = math.dist((x, y), place[:2]) <= (ON_STOVE if on_it else NEAR) and abs(place[2] - z) <= UP_DOWN
            if not (near or self._same_house((x, y), place[:2])) or once and key in seen:
                continue
            seen.add(key)
            craft += level
            speed += faster
        return min(MOST_CRAFT, craft), speed, seen

    def _same_house(self, one, other) -> bool:
        building = self.placing.building
        if building is None:
            return False
        for kind, bx, by, yaw, (x0, y0, x1, y1) in building.footprints():
            if kind != "House":
                continue
            way = math.radians(yaw)

            def inside(at) -> bool:
                dx, dy = at[0] - bx, at[1] - by
                return x0 <= dx * math.cos(way) + dy * math.sin(way) <= x1 and y0 <= -dx * math.sin(way) + dy * math.cos(way) <= y1
            if inside(one) and inside(other):
                return True
        return False

    def buffs(self, number: int) -> list[tuple]:
        """[(name, faster, more fuel)] of what stands round the station now."""
        from . import habitat
        place, word, out = self.world.things[number].place, self.word(number), []
        if word == "tanning_rack" and not self._houses(place) and not habitat.sky(habitat.now(self.world)).night:
            out.append(SUN)
        if self.key_of(number) in INDUSTRIAL and "Workshop" in self._houses(place):
            out.append(WORKSHOP)
        craft, speed, _ = self.kitchen(number)
        if speed:
            out.append(("Kitchen Cabinets", speed, 0.0))
        return out

    def lanes(self, number: int) -> int:
        return max(1, self.spec(number).lanes + int(self._upgrades(number, "lanes")))

    def _busy(self, machine: Machine, number: int) -> list:
        """The lanes that go on now: all, at the sawmill the first alone."""
        return machine.lanes[:1] if self.key_of(number) in ONE_LANE else machine.lanes

    def speed(self, number: int) -> float:
        """Without what the fuel adds."""
        return 1.0 + self._upgrades(number, "speed") + sum(b[1] for b in self.buffs(number))

    def burns(self, number: int) -> float:
        """How fast the fuel goes."""
        return max(0.05, (1.0 + self._upgrades(number, FUEL) + sum(b[2] for b in self.buffs(number)))
                   * (1.0 + FUEL_BASE.get(self.key_of(number), 0.0)))

    def fire(self, number: int):
        """The fuel of a station that needs some; None: it needs none here (ALTA_STATIONS is off)."""
        from . import stations
        part = stations.of(self.trade)
        return part.fire(number) if part is not None and stations.wanted() else None

    # -- what it can make --
    def locked(self, recipe: str, number: int) -> str:
        """Why this very station cannot make it: "" when it can. The words follow the thing's name."""
        from . import learning, upgrades
        part = learning.now()
        if not has("learn") or part is None or part.is_open("") or recipe in part.book(""):
            return ""
        ups = upgrades.of(self.trade)
        if ups is not None and (taught := _taught().get(recipe)):
            if any(recipe in u["recipes"] for u in (ups.bought(number) if number in self.placing.up else ())):
                return ""
            title = next((u["title"] for u in upgrades.data().get(self.key_of(number), ()) if recipe in u["recipes"]), None)
            return f"needs the upgrade {title.partition(' (')[0]}" if title else f"needs an upgraded {name_of(taught)}"
        giver = next((k for k, rs in PROVIDES.items() if recipe in rs), None)
        if giver is not None and self.word(number) == "stove" and giver not in self.kitchen(number)[2]:
            return f"needs a {name_of(giver)} at the stove"
        return ""

    def makes(self, number: int) -> dict[str, str]:
        """{recipe: "" or why it cannot be made} of this station, by name."""
        from . import learning
        from .crafting import recipes
        word, part, out = self.word(number), learning.now(), {}
        for recipe, row in recipes().items():
            if word in row["by"]:
                out[recipe] = self.locked(recipe, number) or (part.missing(recipe) if part is not None and recipe not in _bound() else "")
        return dict(sorted(out.items(), key=lambda kv: recipe_name(kv[0]).lower()))

    # -- giving it work --
    def start(self, number: int, recipe: str, times: int = 1, picked=()) -> str:
        """All materials are taken now, one lot for each piece. Raises Refused, and then nothing was taken."""
        from . import learning, materials
        from .crafting import MOST, narrowed, recipes
        from .trade import missing
        row, what = recipes().get(recipe), recipe_name(recipe)
        if row is None or self.word(number) not in row["by"]:
            raise Refused(f"{what} is not made here")
        if not row.get("table") and row["item"] not in inventory.ITEMS:
            raise Refused(f"the server cannot make {what} yet")
        why = self.locked(recipe, number)
        if why:
            raise Refused(f"{what} {why}")
        if recipe not in _bound():
            learning.refuse(recipe)
        self.trade.awake()
        machine = self.machine(number)
        there = sum(machine.left().values())
        if times != int(times) or not 1 <= times <= MOST - there:
            raise Refused(f"{name_of(machine.key)} has {there} to make already; {MOST} is the most" if there else f"{times:g} is not a number from 1 to {MOST}")
        times = int(times)
        if len(machine.queue) >= ENTRIES and machine.queue[-1][0] != recipe:
            raise Refused(f"{name_of(machine.key)} has enough work waiting")
        costs = narrowed(row["costs"], picked) if picked else row["costs"]
        logs = [] if picked else self.trade.crafting._logs(costs, times)
        rest = times - len(logs)
        short = materials.plan(self.trade, costs, rest)[1] if rest else []
        if short:
            raise Refused(f"you still need {missing(short)}")
        used = [{"log": float(len(lot))} for lot in logs]
        for _ in range(rest):
            take, lack = materials.plan(self.trade, costs)
            if lack:                                     # the whole was enough and one by one is not: all of it back
                back: dict[str, float] = {}
                for piece in used[len(logs):]:
                    for key, n in piece.items():
                        back[key] = back.get(key, 0.0) + n
                self.trade.hand_over(back)
                raise Refused(f"you still need {missing(lack)}")
            used.append(materials.take_out(self.trade, take))
        from . import named_wood
        named_wood.paid(used, logs)                      # ALTA_NAMED_WOOD: which logs these were, as crafting.start
        for piece in (p for lot in logs for p in lot):
            self.placing.timber.logs.remove(piece)
            self.placing.timber.hide(piece)
        if machine.queue and machine.queue[-1][0] == recipe:
            machine.queue[-1][1].extend(used)
        else:
            machine.queue.append([recipe, used])
        fire = self.fire(number)
        if fire is not None:
            fire.advance(self.world.clock)               # what burnt while it had no work
        self.trade.changed()
        self._run(machine, number, 0.0)                  # the first piece is in work at once, and what is missing is known
        log.info("[WORK] %s: %d times %s", self._where(number), times, recipe)
        state = self.state(machine, number)
        machine.told = state
        return f"{name_of(machine.key)} makes {pieces(times * row['count'], row['item'])}" + (
            f", but {STATES[state]}." if state in ("fuel", "full") else f": {self.time_left(machine, number)}.")

    def stop(self, number: int, recipe: str) -> str:
        """What is not made yet of one recipe is taken back: all its materials (READ: ClearQueue)."""
        machine, back = self.machine(number), {}
        if recipe not in machine.left():
            raise Refused("it is not being made any more")
        for used in [lane.used for lane in machine.lanes if lane.recipe == recipe] + [u for r, each in machine.queue if r == recipe for u in each]:
            for key, n in used.items():
                back[key] = back.get(key, 0.0) + n
        machine.lanes = [lane for lane in machine.lanes if lane.recipe != recipe]
        machine.queue = [q for q in machine.queue if q[0] != recipe]
        machine.told = self.state(machine, number)
        said = self.trade.hand_over(back)
        self.trade.changed()
        return f"Stopped. Back: {', '.join(pieces(n, k) for k, n in back.items())}." + (f" {said}" if said else "")

    # -- the work --
    def state(self, machine: Machine, number: int) -> str:
        """"idle", "work", "fuel" (it has none), "full" (no room for what is ready) or "hand" (nobody works it)."""
        if not machine.lanes:
            return "full" if machine.over and machine.queue else "work" if machine.queue else "idle"
        if self.spec(number).by_hand and not self.attended(number):
            return "hand"
        fire = self.fire(number)
        return "fuel" if fire is not None and fire.active is None and fire.empty() else "work"

    def seconds_left(self, machine: Machine, number: int) -> float:
        from .stations import FUELS
        fire, speed = self.fire(number), self.speed(number)
        if fire is not None and (fire.active or fire.slots):
            speed += FUELS[fire.active or fire.slots[min(fire.slots)][0]].faster
        whole = sum(data()["recipes"][r]["seconds"] * n for r, n in machine.left().items()) - sum(lane.done for lane in machine.lanes)
        longest = max((data()["recipes"][lane.recipe]["seconds"] - lane.done for lane in machine.lanes), default=0.0)
        return max(whole / (1 if self.key_of(number) in ONE_LANE else self.lanes(number)), longest) / speed

    def time_left(self, machine: Machine, number: int) -> str:
        from .salvage import time_text
        return time_text(self.seconds_left(machine, number))

    def _fill(self, machine: Machine, number: int) -> None:
        machine.settle(self.spec(number).out or 4)
        while machine.queue and not machine.over and len(machine.lanes) < self.lanes(number):
            recipe, each = machine.queue[0]
            machine.lanes.append(Lane(recipe, each.pop(0)))
            if not each:
                machine.queue.pop(0)

    def _run(self, machine: Machine, number: int, seconds: float) -> bool:
        """`seconds` go by. -> something was finished."""
        from .stations import FUELS
        fire, plain, burns, finished = self.fire(number), self.speed(number), self.burns(number), False
        self._fill(machine, number)
        while seconds > EPS and machine.lanes:
            if self.spec(number).by_hand and not self.attended(number):
                break
            speed, step = plain, seconds
            if fire is not None:
                if fire.active is None and not fire._light():
                    break                                # READ: the speed is 0
                fuel = FUELS[fire.active]
                speed += fuel.faster
                step = min(step, (fuel.burn - fire.burnt) / burns)
            step = max(EPS, min(step, *(max(0.0, data()["recipes"][lane.recipe]["seconds"] - lane.done) / speed for lane in self._busy(machine, number))))
            seconds -= step
            burning = fire.active if fire is not None else None
            if fire is not None:
                fire.burnt += step * burns
                if fire.burnt >= FUELS[fire.active].burn - EPS:
                    fire.active, fire.burnt = None, 0.0
            for lane in self._busy(machine, number):
                lane.done += step * speed
            for lane in [n for n in machine.lanes if n.done >= data()["recipes"][n.recipe]["seconds"] - 1e-4]:
                self._finish(machine, number, lane, burning)
                finished = True
            self._fill(machine, number)
        if fire is not None and machine.lanes:
            fire.seen = max(fire.seen, self.world.clock)     # its burning is counted here; stations.py must not count it again
        return finished

    def result(self, number: int, lane: Lane) -> dict[str, float]:
        """What one piece gives. It may raise: nothing has changed yet then."""
        row = data()["recipes"][lane.recipe]
        count = math.ceil(row["count"] * (1.0 + self._upgrades(number, YIELD)) - 1e-9)
        if not row.get("table"):
            return {row["item"]: float(count)}
        stats = {NAMED: self._upgrades(number, NAMED)}
        for key in lane.used:
            stats.update(log_stats(key))
        tier = getattr(self.trade.loot, "tier", 1)
        return rolled(row["table"], count, self.trade.rng, tier if isinstance(tier, int) else 1, stats)

    def _finish(self, machine: Machine, number: int, lane: Lane, burning: str | None = None) -> None:
        used = dict(lane.used)
        try:
            got = self.result(number, lane)
            strange = [k for k in got if k not in inventory.ITEMS]
            if strange:
                raise ValueError(f"the server cannot give {strange}")
        except Exception:  # noqa: BLE001 - its materials are ready to take instead
            log.exception("[WORK] %s could not be made", lane.recipe)
            got, used = dict(lane.used), None
        over = dict(machine.over)
        for key, n in got.items():
            over[key] = over.get(key, 0.0) + n
        machine.lanes, machine.over = [n for n in machine.lanes if n is not lane], over      # one step: the piece is gone, its result is there
        machine.settle(self.spec(number).out or 4)
        if used is None:
            return
        log.info("[WORK] %s made %s", self._where(number), got)
        craft = self.kitchen(number)[0]
        if craft:                                        # READ: hidden ingredients, survival.INGREDIENTS (attach)
            used[f"kitchen_craft_{craft}"] = 1.0
        if burning in _fuel_ingredients():
            used[burning] = used.get(burning, 0.0) + 1.0
        for key, n in got.items():                       # READ DR_Component_CraftingManager [37]: one CRD_Craft for each thing that came out
            try:
                events.tell("craft", item=key, count=n, used=dict(used))
            except Exception:  # noqa: BLE001 - only the counting
                log.exception("[WORK] a finished %s was not counted", key)

    def _look(self, turn: int) -> None:
        """Once a second."""
        if turn != self._turn:
            return                                       # a later join has its own
        self.world.at(self.world.clock + EVERY, lambda: self._look(turn))
        seconds, self._clock = max(0.0, self.world.clock - self._clock), self.world.clock
        if not has("queue"):
            return
        done = False
        for number in self.numbers():
            try:
                machine = self.machines.get(self._where(number))
                if machine is None or machine.empty():
                    continue
                done |= self._run(machine, number, seconds)
                self._notice(machine, number)
            except Exception:  # noqa: BLE001 - the others go on
                log.exception("[WORK] a station could not go on")
        if done:
            self.show_again()

    def _notice(self, machine: Machine, number: int) -> None:
        """What the player must know, once each time it changes."""
        state, before = self.state(machine, number), machine.told
        machine.told = state
        if before is None or state == before or state in ("work", "hand"):
            return
        if state == "idle" and not machine.out.slots:
            return                                       # stopped, or everything was taken
        text = f"{name_of(machine.key)}: {STATES[state]}"
        self.trade.say(text + ".")
        banner(text)

    def went_on(self, number: int) -> None:
        """Fuel went in or out."""
        machine = self.machine(number)
        self._run(machine, number, 0.0)
        machine.told = self.state(machine, number)

    def show_again(self) -> None:
        from . import shop_window
        window = shop_window._now
        if window is not None and window.trade is self.trade and window.open and getattr(window.page, "work", None) is self:
            window.fill()

    # -- collecting --
    def _room(self, key: str) -> float:
        """How many of a thing the backpack takes, reckoned as give.Giver.give does."""
        bag, giver, most = self.trade.bag, self.trade.giver, _most(key)
        free = min(inventory.MOST_ITEMS, bag.kind["slot_count"]) - len(bag.slots) - len(getattr(giver, "waiting", ()))
        return max(0, free) * most + sum(max(0.0, most - n) for _, k, n in bag.slots.values() if k == key)

    def collect(self, number: int, item: str | None = None) -> str:
        """What is ready into the backpack, as much as has room. The rest stays."""
        machine = self.machine(number)
        got, why = {}, ""
        for _ in range(100):                             # what waited outside goes into the free slots, and is taken too
            there = {k: n for k, n in machine.out.items().items() if item in (None, k)}
            before = sum(got.values())
            for key, count in there.items():
                room = min(count, math.floor(self._room(key)))
                while room >= 1:                         # stack by stack: each is here or there, never both
                    part = min(room, _most(key))
                    try:
                        self.trade.giver.give(key, float(part))
                    except Exception as ex:  # noqa: BLE001 - no room, no numbers left: nothing was given
                        why = str(ex)
                        break
                    machine.out.take(key, part)
                    got[key] = got.get(key, 0.0) + part
                    room -= part
            machine.settle(self.spec(number).out or 4)
            if sum(got.values()) == before:
                break
        if not got:
            raise Refused(why or ("your backpack is full" if machine.out.slots else "nothing is ready here"))
        self._run(machine, number, 0.0)                  # room again: the next piece is begun
        machine.told = self.state(machine, number)
        self.trade.changed()
        log.info("[WORK] out of %s: %s", self._where(number), got)
        return f"Taken: {', '.join(pieces(n, k) for k, n in got.items())}." + (
            " The rest has no room in your backpack." if any(item in (None, k) for k in machine.out.items()) else "")

    # -- the hooks of placing.py --
    def greeting(self, number: int) -> str:
        if not self.is_auto(number):
            return self._greeting(number)
        machine = self.machine(number)
        return f"{name_of(machine.key)}: " + ("F, something is ready" if machine.out.slots else "F gives it work") + (
            ", P takes it down" if number in self.placing.up and machine.empty() else "")

    def use(self, number: int) -> str:
        if not self.is_auto(number):
            return self._use(number)
        machine = self.machine(number)                   # F opens the page; this line is for when it cannot
        left = ", ".join(f"{n} {recipe_name(r)}" for r, n in machine.left().items()) or "nothing"
        return f"{name_of(machine.key)}: to make {left}; ready {', '.join(pieces(n, k) for k, n in machine.out.items().items()) or 'nothing'}."

    def take(self, number: int) -> str:
        if number not in self.placing.up or self.word(number) not in AUTO:
            return self._take(number)
        where, fire = self._where(number), self.fire(number)
        machine = self.machines.get(where)
        if machine is not None and not machine.empty():  # READ: PickupBlockedNotEmpty; also with the switch off, so that nothing stays behind
            raise Refused(f"{name_of(machine.key)} is not empty: F, then take everything out")
        if fire is not None and not fire.empty() and has("queue"):
            raise Refused(f"take the fuel out of {name_of(self.key_of(number))} first: F, then Fuel")
        said = self._take(number)
        self.machines.pop(where, None)
        return said

    # -- saving --
    def dump(self) -> dict:
        return {"machines": {w: m.dump() for w, m in self.machines.items() if not m.empty()}}

    def load(self, saved) -> None:
        if not isinstance(saved, dict) or not isinstance(saved.get("machines"), dict):
            raise ValueError("no stations")
        self.machines = {str(w): Machine.load(str(w).rsplit("@", 1)[0], m) for w, m in saved["machines"].items()}


STATES = {"fuel": "no fuel in it", "full": "no room, take something out", "idle": "finished", "work": "at work", "hand": "stay near it"}


def _most(key: str) -> float:
    from . import item_catalog
    return inventory.ITEMS[key].get("max_stack") or item_catalog.rows().get(key, {}).get("stack") or 1


def _fuel_ingredients() -> dict:
    from .survival import DURATION_MULT
    return DURATION_MULT


def _taught() -> dict[str, str]:
    """{recipe: a station whose upgrade teaches it}."""
    from . import upgrades
    return {r: key for key, rows in upgrades.data().items() for u in rows for r in u["recipes"]}


def _bound() -> set:
    """The recipes that belong to a station and not to the company."""
    from . import upgrades
    return ({*_taught()} if upgrades.enabled() else set()) | {r for rs in PROVIDES.values() for r in rs}


# --- the notices ----------------------------------------------------------------------------------------------------------
def banner(text: str) -> bool:
    """The big text in the middle of the screen, as learning.banner, with numbers of our own. Never raises."""
    try:
        from . import hud_status, producer
        part = hud_status._now
        if part is None:
            return False
        text, numbers = hud_status.plain(text), hud_status._numbers
        if text not in numbers:
            free = next((n for n in range(TEXT_FIRST, TEXT_LAST + 1) if n not in producer.ANNOUNCED and n not in numbers.values()), None)
            if free is None:
                return False
            numbers[text] = free
        return bool(part.say(text))
    except Exception as ex:  # noqa: BLE001 - the page says it too
        log.warning("[WORK] no banner: %s: %s", type(ex).__name__, ex)
        return False


# --- what the other modules ask -------------------------------------------------------------------------------------------
_now: Work | None = None


def of(trade) -> Work | None:
    return getattr(trade, PART, None)


def instead(trade, recipe: str, times: int, picked=()) -> str | None:
    """HOOK crafting.Crafting.start: /craft of a thing that only a station makes goes into that station's queue. None: craft it as before."""
    from .crafting import recipes
    part, by = of(trade), recipes()[recipe]["by"]
    if part is None or not has("queue") or not set(by) & set(AUTO) or "hand" in by:
        return None
    near = part.near(by)
    if not near:
        return None
    return part.start(next((n for n in near if not part.locked(recipe, n)), near[0]), recipe, times, picked)


def why_locked(recipe: str) -> str:
    """HOOK learning.Learning.missing, for a recipe no scroll teaches: "" when a station near the player can make it, or while off."""
    part = _now
    if part is None or not has("learn") or part.world.player is None or recipe not in _bound():
        return ""
    from .crafting import recipes
    near = part.near(recipes()[recipe]["by"])
    whys = [part.locked(recipe, n) for n in near]
    if near:
        return next((w for w in whys if not w), None) is None and whys[0] or ""
    giver = next((k for k, rs in PROVIDES.items() if recipe in rs), None)
    if giver is None and _taught().get(recipe) is None:
        return ""
    return f"needs a {name_of(giver)} at the stove" if giver else f"needs an upgraded {name_of(_taught()[recipe])}"


def acts(stat: str) -> bool:
    """HOOK upgrades.Upgrades.note: this stat of an upgrade does something here."""
    return has("queue") and stat in (YIELD, FUEL, NAMED)


def teaches() -> bool:
    """HOOK upgrades.Upgrades.note: the recipe of an upgrade is locked before it."""
    from . import learning
    part = learning.now()
    return has("learn") and part is not None and not part.is_open("")


def no_blueprint(key: str) -> str:
    """HOOK building.raise_house, build_menu: why this building or piece of furniture cannot be made yet; ""."""
    from . import learning
    part, recipe = learning.now(), BLUEPRINTS.get(key) or FURNITURE.get(key)
    if recipe is None or not has("blueprints") or part is None or part.is_open("") or recipe in part.book(""):
        return ""
    by = part.taught_by(recipe)
    return f"read its {'blueprint' if key in BLUEPRINTS else 'pattern'} first: {part.name(by[0])}, sold by traders" if by else ""


def locked_rows(why: str) -> list:
    """The reason as rows of a page: one row shows 44 letters."""
    import textwrap

    from .shop_pages import Line
    return [Line("Locked:")] + [Line(f"- {part}") for part in textwrap.wrap(why, 40)]


def ask_blueprint(key: str) -> None:
    """HOOK, raises Refused."""
    if why := no_blueprint(key):
        raise Refused(f"{name_of(key)}: {why}")


# --- scrolls of a better quality ---------------------------------------------------------------------------------------------
class Scrolls:
    """{scroll: [the quality of each better one that was got]}, 1 to 3. The character's."""

    def __init__(self) -> None:
        self.got: dict[str, list[int]] = {}

    def __eq__(self, other) -> bool:
        return isinstance(other, Scrolls) and self.got == other.got

    def dump(self) -> dict:
        return {k: list(v) for k, v in self.got.items() if v}

    def load(self, saved) -> None:
        if not isinstance(saved, dict):
            raise ValueError("no scrolls")
        self.got = {str(k): [int(q) for q in v if 1 <= int(q) <= 3] for k, v in saved.items()}


_scrolls = Scrolls()


def grade(key: str, extras) -> int:
    """1 to 3 for a scroll that can be better and is; else 0."""
    from .learning import QUALITIES, QUALITY, SCROLL
    word = str((extras or {}).get("quality") or "").lower()
    if not has("scrolls") or word not in QUALITIES or not key.startswith(SCROLL) or key[len(SCROLL):] not in QUALITY:
        return 0
    return min(3, QUALITIES.index(word))


def _came(entities, key: str, extras) -> None:
    from .learning import QUALITIES
    quality = grade(key, extras)
    if quality and entities:
        _scrolls.got.setdefault(key, []).extend([quality] * len(entities))
        if _now is not None:
            _now.trade.say(f"This recipe is {QUALITIES[quality].capitalize()}: read, it teaches how to make a better one.")


def _hear_of_scrolls() -> None:
    """Every way out of a shop or a chest goes through loot.apply_extras. A hook of its list: a function put around that list anew at every
    join made each of the others (gear.py, fight_more.py) hear twice of one thing after a rejoin."""
    from . import hooks, loot

    def heard(_world, entities, key: str, extras: dict) -> None:
        try:
            _came(entities, key, extras)
        except Exception:  # noqa: BLE001 - the thing itself comes first
            log.exception("[WORK] the quality of a scroll was not noted")
    hooks.on(loot, "apply_extras").add(heard, order=5, name="scrolls", kind="before", replace=True)


def scroll_quality(item: str, bag, book: dict) -> int:
    """HOOK learning.Learning.learn: the best of these that teaches something new; 0: a common one, or while off."""
    from .learning import teacher
    if bag is None or not has("scrolls"):
        return 0
    return next((q for q in sorted(_scrolls.got.get(item, ()), reverse=True) if teacher(item, q)[0][0] not in book), 0)


def scroll_read(item: str, quality) -> None:
    if has("scrolls") and quality in _scrolls.got.get(item, ()):
        _scrolls.got[item].remove(quality)


# --- the join ---------------------------------------------------------------------------------------------------------------
def attach(trade) -> Work | None:
    """None, and nothing touched, without the switch. Asked twice (a kept world): the same one."""
    global _now
    if trade is None or not words():
        _now = None
        return None
    first = of(trade) is None
    if first:
        from . import shop_pages, station_list, survival
        setattr(trade, PART, Work(trade))
        shop_pages.also(thing=station_list.page)
        survival.INGREDIENTS.update({f"kitchen_craft_{n}": (n, n, 0) for n in range(1, MOST_CRAFT + 1)})     # comfort, intensity, duration
    else:
        of(trade).again()
    _now = of(trade)
    if has("scrolls"):
        _hear_of_scrolls()
    return _now


_last: Work | None = None                                # of the join before, in this run


def joined(server) -> Work | None:
    """For ds/server.py, by name, after "stations", "upgrades" and "storage"."""
    global _last, _scrolls
    trade = getattr(server, "trade", None)
    lived = of(trade) is not None if trade is not None else False
    made = attach(trade)
    if made is None:
        return None
    from . import progress_save
    world, character = progress_save.world_register(server), progress_save.character_register(server)
    register, load = world or character, (lambda saved: None) if lived else made.load      # one that lived on is newer than the file
    if character is not None:
        _scrolls = Scrolls()                             # another character may have come in
        progress_save.keep(character, "scroll_quality", _scrolls.dump, _scrolls.load)
    if register is not None:
        progress_save.keep(register, PART, made.dump, load)
        progress_save.moved(character, world, PART)
    elif not lived and _last is not None:
        made.load(_last.dump())
    _last = made
    missing = sorted(w for w in words() if not has(w))
    log.info("[WORK] %s%s%s", ", ".join(sorted(words())), f"; {', '.join(missing)} need ALTA_WINDOW_PAGES=1 and ALTA_SHOP_WINDOW=buy" if missing else "",
             "" if register is not None else "; not saved (no saved game)")
    return made
