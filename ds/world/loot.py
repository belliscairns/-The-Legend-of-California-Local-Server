"""Loot: chests, crates, piles and dropped things that lie in the world, what is in them, and picking it up.

  ALTA_LOOT=1                      the smallest test: one small chest 4.5 m in front of the start
  ALTA_LOOT="chest_small@450,0|bag:stone*5+potato*2@450,200"
                                   boxes and dropped things at forward,right[,up[,yaw]] from the start (100 = 1 m)
  ALTA_LOOT=drops                  nothing is placed; what is dropped, left by the dead or made by /spawn and /test works
  ALTA_LOOT=around                 up to six chests and piles round the start, chosen by the game's own spawn rules
  ALTA_LOOT_SEED=7                 the same loot in every run        ALTA_LOOT_TIER=1    1 to 5, how good it is
  ALTA_LOOT_REACH=250              how near the player has to be     ALTA_LOOT_DRAW=468  see bag_data
  ALTA_LOOT="stove_lootable@450,0" a stove, fire or furnace as the game leaves them at camps, with something in it
Off without ALTA_LOOT.

Since 23 December 2026 (logic only, nothing new is sent):
  - Without ALTA_LOOT_TIER a box is as good as the area it stands in (zones.py, as the shopkeepers; READ: the game's
    chests take the tier of their place), not always 1. With ALTA_LOOT_TIER it is that number everywhere, as before.
  - Money in a box goes into the purse and takes no slot (purse.take_in; READ ICurrencyManager.AddCurrency). Without a
    purse (no ALTA_MONEY) it is a thing in a slot as before.
  - roll_full() gives each thing with what its entry in the table says about it ("extras" in the data file, the game's
    DataPickerPayloads): how worn it is, its quality, whether it has mods. A worn thing really is worn when durability
    is on (ALTA_DURABILITY=1); quality and mods are only written down (box.extras) until something can use them.
  - A box or an enemy can have stats ("Enemy_LegionSangre": 1): the lines of a table that ask for one count then.
    enemy_stats() says which enemy has which (READ from its recipe); Box.stats is for a camp's chest.
  - The stations the game leaves at camps (14 of them, data "stations") can be put down like a chest. They are drawn as
    placing.py draws a campfire (script 36 with the station's mesh, SEEN for the campfire, run 231544), hold what their
    input, output and fuel tables give, and stay when they are empty.

How it works in the real game (READ, DR_LootContainer): a chest makes its loot the first time it is used, from its own
table; that first time everything goes straight to the player, and a chest that is empty disappears. Here the same: the key
Interact (F) or PickUp near a chest puts what it holds into the backpack (give.Giver) and takes the chest away; what has no
room stays in it. The game's own "press F" line is not sent yet (NOTES.md), so the chat says what is near.

The tables are game data in data/loot_tables.json, made by emulator_out/swarm2/loot/tools/make_loot_data.py; never in Git."""
from __future__ import annotations

import json
import logging
import math
import os
import random
from pathlib import Path

from . import events, prompts, spawns
from .inventory import AssetRef, StructOf
from .. import switches

log = logging.getLogger("ds.loot")

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "loot_tables.json"
KEYS = frozenset((25, 47))                               # button bits of IA_Interact (F) and IA_PickUp
REACH, IN_VIEW = 250.0, 75.0                             # units; degrees to each side of where the player looks
TOO_HIGH = 300.0                                         # units above or below: another floor
FREE = 200.0                                             # a box stands no nearer than this to what is there already
BETWEEN_GIFTS = 0.3                                      # seconds after the last thing until the empty box goes (once: between two things)
DEEPEST = 12                                             # a table may name tables; the game's own go 9 deep

# --- what the game needs to draw them (READ from the scripts' own rules; both SEEN drawn, run 162121 of 22 December) ---
# Script 468 (DR_Component_LootContainer), Remote mode: with branch bit 11 off its state 20 draws member 1's mesh.
CHEST_LOOKS, CHEST_MESH, CHEST_SCENE = 468, 1, 3
MESH_PARAMS, MESH_PARAMS_MEMBERS = 225, 3                # STU_ContainerMeshParams; member 0 is the mesh
CHEST_DRAWS = spawns.OwnState(20)
# Script 36 (DR_Component_Placeable), Remote mode: bit 34 "it is placed"; the bits that stay off choose a prefab, a physics
# body or a moving mesh, so state 52 draws the mesh in member 1. Bit 47 "it has collision" stays off too: the game's own sack has
# DisableCollision (READ, DR_DropStorage state 5), and a dropped one lies at the player's feet, where a solid one could be in the way.
PLACEABLE, PLACED_BITS = 36, 1 << 34
PLACED_MESH, PLACED_SCENE, IS_PLACED = 1, 15, 36
PLACE_PARAMS, PLACE_PARAMS_MEMBERS = 672, 16             # STU_StaticMeshParams; member 0 is the mesh
PLACED_DRAWS = spawns.OwnState(52)
BAG_MESH = 3804                                          # SM_Gameplay_DeathBagGround_B, what the game shows for dropped things
BAG_CARRIER = "stone"                                    # DR_Item, the plainest item: its layout is known and it stood in the
#                                                          world before without a crash; what is really inside only we know
_data: dict | None = None


def data() -> dict:
    """The file with the tables; empty parts when it is not there."""
    global _data
    if _data is None:
        _data = {k: {} for k in ("tables", "containers", "points", "channels")}
        try:
            _data.update(json.loads(DATA_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError) as ex:
            log.warning("no loot tables (%s): make them with emulator_out/swarm2/loot/tools/make_loot_data.py",
                        type(ex).__name__)
    return _data


# --- rolling a table ---------------------------------------------------------------
_COMPARE = {">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b,
            ">": lambda a, b: a > b, "<": lambda a, b: a < b}


def _value(rule: dict, stats: dict) -> float:
    values = [stats.get(name, 0) for name in rule.get("stats", ())] or [0]
    return max(values) if rule.get("how") == "Largest" else sum(values)


def allowed(node: dict, tier: int, stats: dict) -> bool:
    """Whether a table or one of its entries counts for this tier and these stats ("PvP_Active": 1). A stat that is not
    given is 0, as for a player without it."""
    return (all(_COMPARE[how](tier, than) for how, than in node.get("tier", ()))
            and all(r["min"] <= _value(r, stats) <= r["max"] for r in node.get("needs", ()))
            and not any(r["min"] <= _value(r, stats) <= r["max"] for r in node.get("not", ())))


def _picks(table: str, rng: random.Random, tier: int, stats: dict, deep: int, carried: tuple, out: list) -> None:
    """The dice of roll(): [(item, how many, names of the extras)] is added to `out`. A table can have extras of its own
    (READ: Payloads of the STU_DataPicker, 26 tables) besides those of an entry. The extras of an entry that names a
    table go on to everything that table gives (INFERRED: the game hands a payload down with the pick)."""
    from . import game_numbers, rest
    node = data()["tables"].get(table)
    if node is None:
        raise KeyError(f"no loot table {table!r}")
    if deep > DEEPEST:
        raise ValueError(f"the loot table {table!r} names itself")
    if not allowed(node, tier, stats):
        return
    picked = [e for e in node.get("all", ()) if allowed(e, tier, stats) and rng.random() * 100 < e["chance"]]
    choice = [e for e in node.get("one", ()) if allowed(e, tier, stats) and e["chance"] > 0]
    if choice:
        picked += rng.choices(choice, [e["chance"] for e in choice])
    for e in picked:
        low, high = sorted((round(e["min"]), round(e["max"])))
        count = rng.randint(low, high) * rest.lucky(e, stats, rng)      # ALTA_REST; 1 and no dice without it
        if e.get("count_mods"):
            count = round(count * game_numbers.by_tier(e["count_mods"], tier))      # ALTA_GAME_NUMBERS=tier_money; 1 without it
        extras = tuple(e.get("extras") or ()) + tuple(node.get("extras") or ()) + carried    # the nearest first
        if "item" in e:
            if count > 0:
                out.append((e["item"], count, extras))
        elif "table" in e:
            times, each = (1, count) if e.get("scales") else (count, 1)
            for _ in range(times):
                inner: list = []
                _picks(e["table"], rng, tier, stats, deep + 1, extras, inner)
                out += [(key, n * each, x) for key, n, x in inner if n * each > 0]
        # else: an entry may be "nothing"


def roll(table: str, rng: random.Random, tier: int = 1, stats: dict | None = None, _deep: int = 0) -> dict[str, int]:
    """{item: how many} out of one table of the game. Every entry of "all" comes with its own chance in percent; of "one"
    exactly one comes, the chances being weights (READ: the entry's own help text). An entry that names a table rolls
    it as often as its count says, or once with everything times the count ("scales").
    Left out: what better stats add to chances and counts (money by the danger: ALTA_GAME_NUMBERS=tier_money). The extras (worn, better quality, mods): roll_full()."""
    picks, out = [], {}
    _picks(table, rng, tier, stats or {}, _deep, (), picks)
    for key, n, _ in picks:
        out[key] = out.get(key, 0) + n
    return out


# --- what an entry says about the thing it gives (the game's DataPickerPayloads) -----------------------------------------
QUALITIES = ("Common", "Uncommon", "Rare", "Epic", "Legendary")


def extras_of(names, rng: random.Random, tier: int = 1) -> dict:
    """What the payloads `names` (the nearest first) make of a thing:
        "worn"        the share of its durability it starts with (READ StartingDurabilityScalar: MakeWorn 0.35 to 0.9,
                      MakeSlightlyUsed 0.6 to 0.95; all_DCR.txt lines 12775 to 12800)
        "repairable"  the share of its repair store it starts with (StartingRepairabilityScalar; only MakeSlightlyUsed
                      names numbers, 0.4 to 0.6; MakeWorn sets it without a number: UNKNOWN, left out)
        "quality"     "Common" to "Legendary": named (SetQuality_*) or rolled from the payload's own table by the tier
        "mods"        the curve that says how many random mods it has ("default" for the plain payload); not rolled here
        "ingredients" the chance in percent that it is made of random ingredients; not rolled here
    Only one payload of a group counts (READ ExclusiveGroups); that the nearest one wins is INFERRED. Empty when the
    data file has no "payloads" (emulator_out/swarm4/trade/make_trade.py --loot writes them)."""
    known, out, seen = data().get("payloads") or {}, {}, set()
    for name in names:
        p = known.get(name)
        if p is None or p.get("group") in seen:
            continue
        if p.get("group"):
            seen.add(p["group"])
        if "durability" in p:
            out["worn"] = round(rng.uniform(*p["durability"]), 3)
        if "repairability" in p:
            out["repairable"] = round(rng.uniform(*p["repairability"]), 3)
        if "quality" in p:
            out["quality"] = p["quality"]
        elif p.get("quality_table") in data()["tables"]:
            got = roll(p["quality_table"], rng, tier)
            out["quality"] = next((k.removeprefix("STUI_EQuality_") for k in got), "Common")
        if "mods" in p:
            out["mods"] = p["mods"]
        if "ingredients" in p:
            out["ingredients"] = p["ingredients"]
    return out


def roll_full(table: str, rng: random.Random, tier: int = 1, stats: dict | None = None) -> list[dict]:
    """[{"item", "count", "extras": {...}}]: what roll() gives with the same dice (the counts added up are roll()'s, and
    `rng` is left exactly as roll() leaves it), each pick with what extras_of() makes of its payloads. The dice for the
    extras are their own, started from where `rng` stood, so a seed gives the same extras every time."""
    picks: list = []
    state = rng.getstate()[1]                            # the last number is how far the dice are: the first four alone
    side = random.Random(f"{table}:{tier}:{state[-1]}:{state[:4]}")    # stay the same for 624 throws
    _picks(table, rng, tier, stats or {}, 0, (), picks)
    return [{"item": key, "count": n, "extras": extras_of(names, side, tier) if names else {}} for key, n, names in picks]


def merged(gifts: list) -> tuple[dict, dict]:
    """roll_full()'s list as ({item: how many}, {item: extras}). Two picks of one item are one heap; the extras of the
    first pick that has some stand for the heap (things with extras are guns and tools, one to a slot)."""
    holds, extras = {}, {}
    for g in gifts:
        holds[g["item"]] = holds.get(g["item"], 0) + g["count"]
        if g["extras"]:
            extras.setdefault(g["item"], g["extras"])
    return holds, extras


def enemy_stats(name: str | None) -> dict:
    """The stats an enemy's own recipe gives it ("DCR_AIAgent_Pistol_Tier4" or its path -> {"Enemy_LegionSangre": 1.0}):
    the lines of a table that ask for such a stat count for what he drops (READ all_DCR.txt lines 9804, 10026, 10379,
    10460: the four tier 4 men; LootTable_Shared_Armor_T4OrLegionSangre). {} for everybody else."""
    asset = (name or "").rsplit("/", 1)[-1].rsplit(".", 1)[-1]
    return dict(((data().get("enemy_stats") or {}).get(asset) or {}).get("stats") or {})


def stats_of(key: str) -> dict:
    """enemy_stats() for a thing of the spawn table ("pistol_tier4"); {} for what is no person of people.json."""
    try:
        from . import people
        person = people.table()["by_guid"].get(spawns.RECIPES[key].guid)
    except Exception:  # noqa: BLE001 - not in the table, no people file
        return {}
    return enemy_stats(person.get("dcr")) if person else {}


def wear_keeper(world):
    """gameplay.py's durability.Durability of this world, None when ALTA_DURABILITY is off."""
    return getattr(getattr(world, "_gameplay", None), "durability", None)


def apply_extras(world, entities, key: str, extras: dict) -> int:
    """Makes the new item things `entities` as worn as `extras` says. -> how many were changed. Nothing is sent: the
    wear is the server's own count (durability.py), the same number /repair mends."""
    wear = wear_keeper(world)
    if wear is None or not extras or ("worn" not in extras and "repairable" not in extras):
        return 0
    done = 0
    for entity in entities:
        wear.track(entity, key)
        row = wear.state.get(entity)
        if row is None:                                  # a thing without durability
            continue
        if "worn" in extras:
            row["now"] = max(1.0, float(round(wear.most(key) * extras["worn"])))
        if "repairable" in extras:
            row["life"] = float(round(row["life"] * extras["repairable"]))
        done += 1
        log.info("[LOOT] %s (entity %d) is worn: %g of %g left", key, entity, row["now"], wear.most(key))
    return done


def give_with(world, giver, key: str, count: float, extras: dict | None = None) -> str:
    """giver.give(), and what it made is as worn as `extras` says. For chests, sacks and shops."""
    before = len(getattr(giver, "waiting", ()))
    said = giver.give(key, count)
    if extras:
        apply_extras(world, [row[0] for row in list(getattr(giver, "waiting", ()))[before:]], key, extras)
    return said


# --- the boxes -----------------------------------------------------------------------
def _snake(name: str) -> str:
    return "".join("_" + c.lower() if c.isupper() and i and not name[i - 1].isupper() and name[i - 1] != "_" else c.lower()
                   for i, c in enumerate(name))


def boxes() -> dict[str, dict]:
    """{"chest_small": its row} of every container that has a table and a mesh the game has a number for."""
    out = {}
    for asset, row in data()["containers"].items():
        if row.get("mesh_id") and row.get("table"):
            out[_snake(asset.removeprefix("DCR_").removeprefix("LootContainer_").removeprefix("LootCOntainer_"))] = row
    return out


def stations() -> dict[str, dict]:
    """{"stove_lootable": its row} of the stations the game leaves at camps: key (the item), name, mesh_id, station (what
    can be made at it), tables {"input", "output", "fuel"} (READ ITF_IAutoCrafter_SpawnItems of its recipe)."""
    return {name: row for name, row in (data().get("stations") or {}).items() if row.get("mesh_id") and row.get("tables")}


def _recipe(row: dict) -> str:
    """The key of the container in spawns.RECIPES; added there when the list of all things did not bring it."""
    have = next((k for k, r in spawns.RECIPES.items() if r.guid == row["guid"]), None)
    if have is None:
        have = row["key"]
        root = f"/Game/Alta/Gameplay/Core/Items/Loot/{row['root']}.{row['root']}"
        spawns.RECIPES[have] = spawns.Recipe(have, "prop", row["path"], root, row["guid"])
    return have


def looks_like(mesh: int) -> tuple:
    """Script 468 showing one mesh."""
    return (CHEST_LOOKS, 0, {CHEST_MESH: StructOf(MESH_PARAMS, MESH_PARAMS_MEMBERS, {0: AssetRef(mesh)}),
                             CHEST_SCENE: CHEST_DRAWS})


def placed(mesh: int) -> tuple:
    """Script 36 showing one mesh."""
    return (PLACEABLE, PLACED_BITS, {PLACED_MESH: StructOf(PLACE_PARAMS, PLACE_PARAMS_MEMBERS, {0: AssetRef(mesh)}),
                                     PLACED_SCENE: PLACED_DRAWS, IS_PLACED: True})


def _spawn(recipe: str, part: tuple, place, yaw: float) -> spawns.Spawn:
    ds = spawns.script_data(spawns.RECIPES[recipe], (part,))
    if ds is None:
        raise ValueError(f"no recorded layout for {recipe} or script {part[0]} (data/script_state.json)")
    return spawns.Spawn(recipe, tuple(place), yaw=yaw, ds=ds)


def box_spawn(row: dict, place, yaw: float = 0.0) -> spawns.Spawn:
    return _spawn(_recipe(row), looks_like(row["mesh_id"]), place, yaw)


def bag_spawn(place, yaw: float = 0.0) -> spawns.Spawn:
    """The sack that lies on the ground for things that were dropped. ALTA_LOOT_DRAW=468 draws it with the chests' script
    in place of the items' own (36): for the case that a test shows the chest and not the sack."""
    if switches.text("ALTA_LOOT_DRAW").strip() == str(CHEST_LOOKS):
        return _spawn(_recipe(boxes()["chest_small"]), looks_like(BAG_MESH), place, yaw)
    return _spawn(BAG_CARRIER, placed(BAG_MESH), place, yaw)


class Box:
    """One chest or sack in the world. `holds` is None until it is used the first time."""

    def __init__(self, name: str, table: str | None = None, holds: dict | None = None, stays: bool = False,
                 tables: tuple = ()) -> None:
        self.name, self.table, self.holds, self.stays = name, table, holds, stays
        self.tables = tuple(tables) or ((table,) if table else ())    # a found station has three
        self.busy = False                                # its things are on their way to the backpack
        self.tier: int | None = None                     # how good it is, when not as good as all others (encounters.py)
        self.stats: dict = {}                            # {"POI_Enemy_Bandit": 1}: what the place it stands at says
        self.extras: dict = {}                           # item -> extras_of(): worn, quality, mods
        self.ident: str | None = None                    # what a challenge knows it by; None: what it is and where it stands
        self.locked = None                               # locked() -> why it cannot be opened yet, or ""


def _shown(contents: dict) -> str:
    from . import inventory
    names = {}
    try:
        from . import item_catalog                       # the item list's module; without it the keys are shown
        names = {k: item_catalog.rows().get(k, {}).get("name") for k in contents}
    except ImportError:
        pass
    return ", ".join(f"{n:g} {names.get(k) or k.replace('_', ' ')}" + ("" if k in inventory.ITEMS else " (cannot be given)")
                     for k, n in contents.items()) or "nothing"


def _land():
    try:
        from .terrain import land                        # the world's own module; a server without it uses walked heights
    except ImportError:
        return None
    return land()


class Loot:
    """One for each join. `giver` is give.Giver (None: nothing can be put into the backpack), `say` shows a line in the chat."""
    window = None                                        # loot_window.LootWindow (ALTA_LOOT_WINDOW, ALTA_LOOT_SOUNDS)
    took = False                                         # the last input was a press that is for a box here (progression.py asks, as of beach.py)
    _waits = None                                        # (box, the clock when it opens): a press with no button at the box, see _asks

    def __init__(self, world, giver=None, say=None, rng: random.Random | None = None, tier: int = 1,
                 reach: float = REACH, by_area: bool = False) -> None:
        self.world, self.giver, self.say = world, giver, say or (lambda text: None)
        self.rng, self.tier, self.reach = rng or random.Random(), tier, reach
        self.by_area, self._zones = by_area, None        # a box is as good as its area; `tier` where no area is known
        self.boxes: dict[int, Box] = {}                  # number of the thing in the world -> Box
        self._held: frozenset = frozenset(KEYS)          # a key that is down at the join was not pressed for this
        self.land = _land()
        self._told: set[int] = set()                     # the boxes the chat has spoken of: once each is enough

    def joined(self, giver=None, chat=None) -> None:
        """A kept world (ALTA_WORLD_START, ds/world/kept.py): this Loot lives on and the next game is in. Its giver, its
        chat and its keys; the boxes and what is in them stay. Never called without the switch."""
        lines = getattr(chat, "lines", None)
        self.giver, self.say = giver, lines.append if lines is not None else (lambda text: None)
        self._held = frozenset(KEYS)                     # a key that is down at the join was not pressed for this
        self._told, self._waits = set(), None

    # -- placing --
    def ground(self, x: float, y: float) -> float:
        """From the game's own height map when it was extracted (terrain.py), else what the player walked on."""
        known = self.land.at(x, y) if self.land else None
        return self.world.approximate_ground_height(x, y) if known is None else known

    def tier_at(self, place) -> int:
        """How good a box at this place is: the area's tier (zones.py, 1 to 4) when by_area is on and the area is known,
        else the one tier of this join."""
        if not self.by_area:
            return self.tier
        if self._zones is None:
            try:
                from . import zones
                start = self.world.start or (self.world.player.position if self.world.player else spawns.COAST_SPAWN)
                self._zones = zones.Zones.load(start) or ()
            except Exception as ex:  # noqa: BLE001 - no area files: every box is as good as the join's tier
                log.warning("[LOOT] the areas are not known (%s: %s): tier %d everywhere", type(ex).__name__, ex, self.tier)
                self._zones = ()
        area = self._zones.facts(place[0], place[1]) if self._zones else {}
        return min(5, max(1, int(area.get("tier") or self.tier)))

    def add_station(self, kind: str, place, yaw: float = 0.0) -> int:
        """A stove, fire or furnace as the game leaves it at a camp: it holds what its tables give and stays."""
        row = stations().get(kind)
        if row is None:
            raise KeyError(f"no such station {kind!r}; known: {', '.join(sorted(stations()))}")
        box = Box(row.get("name") or kind, tables=tuple(row["tables"].values()), stays=True)
        box.kind, box.thing, box.station = kind, row["key"], row.get("station")
        return self._add(_spawn(BAG_CARRIER, placed(row["mesh_id"]), place, yaw), box)

    def add_box(self, kind: str, place, yaw: float = 0.0) -> int:
        if kind not in boxes() and kind in stations():
            return self.add_station(kind, place, yaw)
        row = boxes().get(kind)
        if row is None:
            raise KeyError(f"no such box {kind!r}; known: {', '.join(sorted(boxes()))}; stations: {', '.join(sorted(stations()))}")
        box = Box(row.get("name") or kind, row["table"], stays=bool(row.get("stays")))
        box.kind = kind
        box.thing = row["path"]                          # for the "open" event
        from . import lawless                            # ALTA_LAWLESS: a Contraband Cache looks like a Medium Chest; else the row itself
        from . import more_chests                        # a Ship's Treasure looks like a Small Chest; else the row itself
        return self._add(box_spawn(more_chests.drawn(kind, lawless.drawn(kind, row)), place, yaw), box)

    def drop(self, contents: dict, place, yaw: float = 0.0, name: str = "Dropped items") -> int:
        """A sack with these things on the ground: also for what a dead enemy leaves (drop(roll(table, rng), place))."""
        if not contents:
            raise ValueError("a sack with nothing in it")
        return self._add(bag_spawn(place, yaw), Box(name, holds=dict(contents)))

    def _add(self, spawn, box: Box) -> int:
        number = self.world.add_thing(spawn).number
        self.boxes[number] = box
        log.info("[LOOT] %s is entity %d at %.0f,%.0f,%.0f (table %s)", box.name, number, *spawn.location,
                 box.table or ", ".join(box.tables) or None)
        return number

    def place(self, text: str, origin) -> int:
        """What ALTA_LOOT asks for; one wrong item is left out. -> how many were placed."""
        text, before = text.strip(), len(self.boxes)
        if text.lower() == "drops":
            return 0
        if text.lower() == "around":
            jobs = [lambda k=kind, at=at: self.add_box(k, at, self.rng.uniform(-180, 180))
                    for kind, at in zip(self.choose(), self.spots(origin))]
        else:
            jobs = [lambda item=item: self._place_one(item, origin)
                    for item in spawns.split_spawns("chest_small@450,0" if text == "1" else text)]
        for job in jobs:
            try:
                job()
            except Exception as ex:  # noqa: BLE001 - a wrong name, a missing data file, no room: the player still gets in
                log.warning("[LOOT] one is left out: %s: %s", type(ex).__name__, ex)
        return len(self.boxes) - before

    def _place_one(self, item: str, origin) -> None:
        name, _, where = item.partition("@")
        numbers = [float(v) for v in where.split(",") if v.strip()]
        if not all(math.isfinite(v) for v in numbers):
            raise ValueError(f"{where} is not a place")
        forward, right, up, yaw = (numbers + [450.0, 0.0, 0.0, 180.0][len(numbers):])[:4]
        x, y, _ = spawns.in_front(origin, forward, right)
        at = (x, y, round(self.ground(x, y) + up, 1))
        kind, _, what = name.strip().partition(":")
        if kind != "bag":
            self.add_box(kind, at, yaw)
            return
        contents = {}
        for part in what.split("+"):
            key, _, count = part.strip().partition("*")
            contents[self._item(key)] = int(count or 1)
        self.drop(contents, at, yaw)

    @staticmethod
    def _item(name: str) -> str:
        from . import inventory
        try:
            from . import item_catalog
            key = item_catalog.find(name, inventory.ITEMS)
        except ImportError:
            key = name if name in inventory.ITEMS else None
        if key is None:
            raise KeyError(f"no such item {name!r}")
        return key

    def choose(self) -> list[str]:
        """Kinds of boxes as the game chooses them: three on its channel for chests, three on the one for piles and crates
        (READ: the channels GenericChests and FlavorChests fill at most 3 points of a place each)."""
        d, by_key = data(), {row["key"]: kind for kind, row in boxes().items() if row.get("key")}
        by_asset = {row["path"].rsplit(".", 1)[-1]: kind for kind, row in boxes().items()}
        out = []
        for channel in ("GenericChests", "FlavorChests"):
            infos = [s for p in d["points"].values() if p["kind"] == "map" for s in p["spawns"] if s["channel"] == channel]
            for _ in range(d["channels"].get(channel, {}).get("most", [0, 0])[1] if infos else 0):
                info = self.rng.choice(infos)
                kind = by_asset.get(info.get("container")) or next(
                    (by_key[k] for k in (roll(info["picker"], self.rng, self.tier) if "picker" in info else {}) if k in by_key), None)
                if kind:
                    out.append(kind)
        return out

    def spots(self, origin, nearest: float = 350.0, farthest: float = 3000.0, apart: float = 300.0) -> list[tuple]:
        """Places round the start where the ground's height is known: a chest anywhere else would float or be buried. The
        game's maps have no fixed loot places near a start (NOTES.md)."""
        from . import animals
        flat = lambda at: math.dist(at[:2], origin[:2])                          # noqa: E731
        walks = lambda t: animals.way() == "wander" and t.key in spawns.RECIPES and animals.creature_of(spawns.RECIPES[t.key])  # noqa: E731
        if self.land:
            cells = []
            for _ in range(200):
                far, way = self.rng.uniform(nearest, farthest), self.rng.uniform(0, math.tau)
                x, y = round(origin[0] + far * math.cos(way), 1), round(origin[1] + far * math.sin(way), 1)
                if self.land.usable(x, y):               # not in the sea and not on a cliff
                    cells.append((x, y, round(self.land.at(x, y), 1)))
        else:
            from .body_report import HEIGHT_CELL
            cells = [((ix + .5) * HEIGHT_CELL, (iy + .5) * HEIGHT_CELL, z)
                     for (ix, iy), z in (self.world.heights.cells if self.world.heights else {}).items()]
            # 40 units: heights noted in a jump or a fall are left out
            cells = [c for c in cells if nearest <= flat(c) <= farthest and abs(c[2] - origin[2]) <= 40]
            self.rng.shuffle(cells)
        out: list = []
        there = [(t.place[:2], FREE + (animals.Animal.RADIUS if walks(t) else 0.0)) for t in self.world.things.values()]
        if self.world.come_in_at:                                                # a saved place can be anywhere near the start
            there.append((self.world.come_in_at[:2], FREE))
        for c in sorted(cells, key=lambda at: flat(at) // 1000):                 # the nearest ten metres first
            if (all(math.dist(c[:2], o[:2]) >= apart for o in out)
                    and all(math.dist(c[:2], place) >= free for place, free in there)):
                out.append(c)
        return out

    # -- using --
    def nearest(self, yaw: float | None = None) -> int | None:
        """The box in reach that the player looks at (yaw in degrees; None: whichever is nearest)."""
        x, y, z = self.world.player.position
        best = None
        for number, box in self.boxes.items():
            thing = self.world.things.get(number)
            if thing is None or box.busy or prompts.skips(self.world, number):
                continue
            bx, by, bz = thing.place
            far = math.dist((x, y), (bx, by))
            if abs(bz - z) > TOO_HIGH:
                continue
            his = prompts.has_it(self.world, number)     # ALTA_PROMPTS: the one he looks at, up to 300 from the head. MEASURED 28 December
            #                                              2026 (events.txt 15:54:30.310): it was 260 off on the map, and the one beside it opened
            if far > self.reach and not his:
                continue
            if yaw is not None and far > 60 and not his:      # one stands in it otherwise
                off = (math.degrees(math.atan2(by - y, bx - x)) - yaw + 180) % 360 - 180
                if abs(off) > IN_VIEW:
                    continue
            if best is None or far < best[0]:
                best = (far, number)
        return best and best[1]

    def feed_input(self, buttons, yaw: float | None = None, in_window: bool = False) -> None:
        """Every input command of the game: the keys that are down, where the player looks."""
        held = frozenset(buttons) & KEYS
        pressed, self._held = held - self._held, held
        self.took = False
        if in_window and pressed and self.window is not None:
            self.window.key()
        if in_window or not self.boxes or self.world.player is None:
            self._waits = None
            return
        if self._waits is not None:                      # a press that has to wait for the seconds of the box's button (_asks)
            number, until = self._waits
            if held and not pressed and self.world.clock < until:
                return
            self._waits = None
            if not pressed:                              # the time is over, or the key came up: a tap is enough where hold_bar.tap says so
                from . import hold_bar
                if (self.world.clock >= until or hold_bar.counts()) and number in self.boxes and self.in_reach(number):
                    self.open(number)
                return
        number = self.nearest(yaw)
        if pressed and number is not None:
            # A box that is handed over at once (a body) is busy from here on and nearest() leaves it out: who asked nearest()
            # after this whether the key was taken heard "no" (MEASURED 28 December 2026, events.txt 16:09:25.510 and .517:
            # the body was searched and the same press went on to the gathering). So the press says it itself.
            self.took = True
            wait = self._asks(number)
            if wait > 0.0:
                self._waits = (number, self.world.clock + wait)
                log.info("[LOOT] the key is down near %s (entity %d), which shows no button: it opens when the key comes up, or after %.2g s",
                         self.boxes[number].name, number, wait)
            else:
                self.open(number)
        elif pressed:
            log.info("[LOOT] the key was pressed with no sack or chest in reach")
        elif number is not None and number not in self._told and not prompts.on():      # the game shows the button itself
            self.say(f"{self.boxes[number].name}: press F")
        self._told.add(number)

    def _asks(self, number: int) -> float:
        """Seconds the key has to be down before this box opens, when it is taken as "the nearest" with no button at it (ALTA_PROMPTS
        with ALTA_HOLD_COUNTS or ALTA_F_HOLD): what its button asks (prompts.KINDS: a body 0.5, a chest 0.25, a sack none). With its
        button shown prompts.Aim has counted them already, and the key comes here when they are over: 0. MEASURED 28 December 2026
        (events.txt 16:09:25.510): a body was searched in the very input of the press, although its button says half a second."""
        if getattr(self.world, "aiming", None) is None or getattr(self.world, "aimed", None) == number:
            return 0.0
        button = prompts.shown(self.world, number)
        if button is None or not button.live or (button.kind == "chest" and self.boxes[number].holds is not None):
            return 0.0                                   # the last: READ, a chest that was opened before opens at once (Aim.seconds)
        return prompts.hold_of(button.kind)

    def in_reach(self, number: int) -> bool:
        """For what takes its seconds: may it still be opened? As nearest() asks it (big_chests.py asks this too)."""
        thing = self.world.things.get(number)
        return thing is not None and (math.dist(self.world.player.position[:2], thing.place[:2]) <= self.reach
                                      or prompts.has_it(self.world, number))

    def open(self, number: int) -> None:
        box = self.boxes[number]
        if box.busy:
            return
        why = box.locked() if box.holds is None and box.locked is not None else ""
        if why:                                          # town_chests.py: a Stronghold Chest whose guards still stand
            log.info("[LOOT] %s (entity %d) stays locked: %s", box.name, number, why)
            self.say(f"{box.name}: {why}")
            return
        first = box.holds is None or not box.tables      # for loot_window.py
        if box.holds is None:
            thing = self.world.things.get(number)
            tier = box.tier or (self.tier_at(thing.place) if thing is not None else self.tier)
            from . import lawless, lineup, rest          # ALTA_LAWLESS: contraband in the chests of lawless land; {} without it
            more = lawless.stats(thing.place) if thing is not None else {}
            for _ in range(50 if getattr(box, "sure", False) else 1):      # sure: /test chests, never empty
                gifts = [g for table in box.tables for g in roll_full(table, self.rng, tier, rest.with_comfort({**box.stats, **more}))]
                if gifts:
                    break
            box.holds, box.extras = merged(gifts)
            box.rolled_at = tier
            if not lineup.still(thing):                  # /test chests: no challenge counts it
                events.tell("open", thing=getattr(box, "thing", ""), id=box.ident or number, tier=tier, **({"place": tuple(thing.place)} if thing is not None else {}))
        log.info("[LOOT] %s (entity %d) is opened: %s", box.name, number,
                 ", ".join(f"{k}*{n:g}" for k, n in box.holds.items()) or "nothing")
        from . import pickup
        if not box.holds or self.giver is None or not pickup.tells(self.world):    # ALTA_PICKUP: a notice for each thing
            self.say(f"{box.name}: {_shown(box.holds)}")
        if self.giver is None:
            log.warning("[LOOT] nothing can be put into the backpack: give.py of the item list is not there")
            return
        if self.window is not None and self.window.opened(number, box, first):
            return
        box.busy = True
        self._hand_over(number, list(box.holds))

    def _take(self, box: Box, key: str) -> None:
        """All of this thing into the backpack; raises when it has no room, and then it stays in the box."""
        from . import pickup, purse
        count = float(box.holds[key])
        paid = purse.take_in(getattr(self.giver, "panels", None), key, count)    # money: the purse, no slot
        if paid is None:
            give_with(self.world, self.giver, key, count, box.extras.get(key))
        elif not pickup.tells(self.world):
            self.say(f"{box.name}: {paid}.")
        del box.holds[key]
        if box.tables or getattr(box, "found", False):   # not a sack the player dropped himself
            events.tell("loot", item=key, count=count, source="chest" if box.tables else "body")

    def _hand_over(self, number: int, keys: list) -> None:
        """Everything into the backpack at once, as the game does it (READ: ReceiveContainer moves all rows in one action), and a moment later
        the empty box goes. It was one kind each 0.3 s, for each new item is an entity with script data: thirty kinds took nine seconds
        (MEASURED, 26 December). How many at once the game takes: the first message of that join brought 51 entities and the game took it (SEEN);
        while the game runs at most 15 tiles and their container were there at once (MEASURED, frame 9188), more NOT SEEN. No limit here: what is
        too much for one message waits for the next (producer.py), and Giver refuses what the room does not hold."""
        box = self.boxes.get(number)
        if box is None:                                  # gone meanwhile: with its camp, or /despawn
            return
        if self.giver is None:                           # the player left meanwhile: what he did not get stays in it
            box.busy = False
            return
        for key in keys:
            try:
                (self._take if self.window is None else self.window.take)(box, key)
            except Exception as ex:  # noqa: BLE001 - no room, no recorded layout: it stays in the box
                log.warning("[LOOT] %s stays in %s: %s", key, box.name, ex)
                box.why = str(ex)
        if keys:
            self.world.at(self.world.clock + BETWEEN_GIFTS, lambda: self._hand_over(number, []))
            return
        box.busy = False
        from . import body_loot
        if self.window is not None and self.window.ended(box):       # it told the player what stays
            return
        if box.holds:
            self.say(f"{box.name}: {_shown(box.holds)} stays in it, {box.why}")
        elif body_loot.emptied(self, number):            # ALTA_BODY_LOOT: he is gone
            return
        elif not box.stays:
            del self.boxes[number]
            self.world.remove_thing(number)
            log.info("[LOOT] %s (entity %d) is empty and gone", box.name, number)


def from_env(world, giver=None, chat=None, *, populate=True) -> Loot | None:
    """The loot of this join, or None without ALTA_LOOT. Whatever is wrong with it must not keep the player out."""
    text = switches.text("ALTA_LOOT").strip()
    if text.lower() in ("", "0", "off", "no", "false"):
        return None
    try:
        seed = switches.text("ALTA_LOOT_SEED").strip()
        asked = switches.text("ALTA_LOOT_TIER").strip()
        tier = min(5, max(1, int(asked or 1)))
        reach = switches.number("ALTA_LOOT_REACH", REACH)
        lines = getattr(chat, "lines", None)
        loot = Loot(world, giver, lines.append if lines is not None else None, random.Random(seed or None), tier, reach,
                    by_area=not asked)                   # no tier asked for: each box is as good as its area
        if not populate:
            return loot  # An empty saved container list means the player already took everything.
        origin = world.start or (world.player.position if world.player else spawns.COAST_SPAWN)
        log.info("[LOOT] %d box(es) placed, tier %d%s", loot.place(text, origin), tier, f", seed {seed}" if seed else "")
        return loot
    except Exception as ex:  # noqa: BLE001 - a number that is none, a missing file
        log.warning("[LOOT] there is no loot: %s: %s", type(ex).__name__, ex)
        return None
