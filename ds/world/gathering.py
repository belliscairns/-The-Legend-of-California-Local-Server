"""Gathering: wood from trees, stone from rocks, plants picked up, dead animals skinned (ALTA_GATHER=1, off without it).

How the game does it (READ 23 December 2026 in emulator_out/swarm4/game-side/reader/out, the scripts named):
- Trees and rocks are NOT things the server sends. They are instances of the generated world ("foliage"): the axe's own
  ray (DR_Component_AttackType_Tool_Axe states 43 and 47, RequireInterfaces IHarvestableTree) finds either an entity or a
  "queryable" of a foliage instance, and the instance is turned into an entity (DR_HarvestableTree with
  DR_Component_VirtualizedEntity, WasEntitySpawnedByFoliage) that goes back into the drawn world when nobody is near.
  The game sends no message for it: with a pickaxe swung 137 times (MEASURED, logs/respond-20261222-231544) the only
  messages were inputs, the place of the camera and drags in the backpack. So the server has to know where every tree
  stands, and it does not: that is the terrain spawner's work, which nobody has read yet.
- A tree's health is (diameter * 1.2) ^ 1.2 between 20 and 5000; an axe takes 30, 50, 75 or 100 a chop by its tier (half
  beside the cut). Felled, a thin one (20 and less) gives its wood at once; a thicker one falls, its trunk breaks into logs
  (DR_HarvestableTree_Felled) and each log (health 60) gives one roll of its table: 5 Wood. The stump has three quarters of
  the tree's health and gives the log's table ceil(diameter / 25 * 1.5) times, and its own. Back after 12 to 48 hours.
- A rock (DR_HarvestableMiningNode) has a health of 3 to 8 hits and gives its table when it breaks; the pickaxe must be of
  the rock's tier. Back after half an hour. Digging the ground itself gives minerals for every piece dug (not made here).
- Plants, branches, loose stones: F for 0.3 seconds (DR_ResourceNode_Base), one roll of the table, back after 4 to 20 minutes.
- A dead animal: F held for 5 seconds with a skinning knife (DR_AIDeath, DR_Component_Harvestable), its skinning table.
- Nothing comes back while a player is within 50 m (trees 100 m). On the first beach (tier 1 by the sea) branches, loose
  stones and rocks are back after 1 to 10 seconds (DR_Component_HarvestableRespawnManager).

What this module does (since 23 December 2026, the owner: "trees and rocks are just random every step, so stupid"):
THE REAL TREES AND ROCKS. A tool reads once, from the running game, where every tree, rock and loose thing is drawn
(emulator_out/swarm4/on-screen/real-trees/foliage_peek.py writes data/foliage_places.json; foliage.py loads it; the server
itself never reads the game's memory). Where that was read:
- a swing of the axe counts only when the aim (the eye, the look, the tool's reach) really meets a tree that stands there,
  a swing of the pickaxe only a rock; a swing at the air gives nothing and says so;
- each tree and rock is its own: its thickness (the mesh and the instance's scale) decides its health, logs and Wood by the
  game's own numbers, it is used up once and is back after the game's own time; nothing is rolled by where one stands;
- F picks up the loose thing (branch, stone, plant) that really lies within reach, if the tool could read those.
Where it was NOT read, nothing is gathered and the chat says once how to read it. The old invisible squares of 10 m (one
tree, one rock, one thing each, by the kind of land) are only behind ALTA_GATHER_SQUARES=1.
F held 5 seconds at a dead animal skins it (untouched). What is won goes into the backpack (give.Giver), is told in the
chat and to events.py as "gather". The tree the player looks at does not fall: the game owns the drawn instance and
nothing new is sent to it (what that would take: project-status/swarm-findings/on-screen-2026-12-23/real-trees.md).

  ALTA_GATHER=1            on                         ALTA_GATHER_SEED=7     the same rolls (and squares) in every run
  ALTA_GATHER_KNIFE=0      skinning without a knife   ALTA_GATHER_BODIES=0   no skinning (combat.py leaves its sack)
  ALTA_GATHER_SQUARES=1    the old squares where the trees were not read (off by default)

The numbers are in data/gathering.json, made from the reader's printed recipes by `python -m ds.world.gathering --make`
(game data, never in Git). To be saved: Gathering.state() and Gathering.restore(dict)."""
from __future__ import annotations

import json
import logging
import math
import os
import random
import re
import zlib
from pathlib import Path

from . import events, foliage, game_numbers, hooks, named_wood, plant_gone, prompts
from . import equipment
from .. import switches

log = logging.getLogger("ds.gather")

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "gathering.json"
KEYS = frozenset((25, 47))                               # button bits of IA_Interact (F) and IA_PickUp, as loot.py
SPECIAL = "Tree_Special"                                 # READ: SpecialTreeObjectInfo of the nine ancient trees (all_DCR.txt); FN_
                                                         # CriteriaCondition_WorldObject_Make adds it to the types of their kind (Tree_Oak)
SITE = 1000.0                                            # OURS: units to a side of a square, one tree, rock and plant each
REACH = 250.0                                            # OURS: so near a body has to be (loot.py's own reach)
BETWEEN_GIFTS = 0.3                                      # seconds between two kinds of thing into the backpack (loot.py)
TEND = 5.0                                               # OURS: seconds between two looks at what may be back
TICKS = 62.5                                             # READ reader/dslib.py:225: a Time is counted in these a second
TOOLS = ("axe", "pickaxe", "axe_t2", "axe_t3", "axe_t4", "axe_legendary_one_shot",
         "pickaxe_t2", "pickaxe_t3", "pickaxe_t4", "pickaxe_legendary_thrown")
EYE_UP = 60.0                                            # OURS: the eye above the kept place when there is no combat to ask
MISS_SAID = 8.0                                          # OURS: seconds before "meets no tree" is said again
_data: dict | None = None


def enabled() -> bool:
    return switches.on("ALTA_GATHER")


def skins() -> bool:
    """Dead animals are skinned here, so combat.py need not leave a sack beside them."""
    return enabled() and not _off("ALTA_GATHER_BODIES")


def squares() -> bool:
    """The old invisible squares stand in where the game's trees were not read (ALTA_GATHER_SQUARES=1; off by default)."""
    return switches.on("ALTA_GATHER_SQUARES")


def _off(name: str) -> bool:
    return not switches.on(name, True, other=True, empty=True)


def data() -> dict:
    """data/gathering.json; nearly empty when it was never made, and then nothing can be gathered."""
    global _data
    if _data is None:
        _data = {"tools": {}, "tree": {}, "nodes": {}, "picks": {}, "skinning": {"creatures": {}}, "ours": {}}
        try:
            _data.update(json.loads(DATA_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError) as ex:
            log.warning("[GATHER] no gathering.json (%s): python -m ds.world.gathering --make", type(ex).__name__)
    return _data


# --- rolling a table, with what a stat does to chance and number -------------------------------------------------------------
def _stat(rule: dict, stats: dict) -> float:
    values = [stats.get(name, 0) for name in rule.get("stats", ())] or [0]
    return max(values) if rule.get("how") == "Largest" else sum(values)


def _times(mods, stats: dict, tier: int | None = None) -> float:
    """What the entry's modifiers make of a chance or a number: each is stat * Scalar + FlatAdd, a value the asset leaves
    out being 0 (INFERRED from their names and values: "WoodYield, 1, 1" is 1 for a player without the stat,
    "DropsRareWood, 1" is 0, so Heartwood comes only with that stat, which the axes of tier 2 and up carry, READ in their
    recipes). One that reads a curve is left at 1: not read;
    those of skinning that go by the danger count with ALTA_GAME_NUMBERS=tier_skins."""
    out = 1.0 if tier is None else game_numbers.by_tier(mods, tier)
    for m in mods or ():
        if "curve" not in m:
            out *= _stat(m, stats) * m.get("scalar", 0) + m.get("add", 0)
    return out


def roll(table: str, rng: random.Random, tier: int = 1, stats: dict | None = None, times: int = 1, _deep: int = 0) -> dict:
    """{item: how many} out of a table of data/loot_tables.json, rolled `times` times (READ DR_Lib_Loot: OverrideCount is
    TimesToRepeat). As loot.roll, and with the modifiers; half a piece is one piece every second time (INFERRED: so the
    game's own script deals with a broken number of logs)."""
    from . import loot, rest
    node, stats, out = loot.data()["tables"].get(table), stats or {}, {}
    if node is None:
        raise KeyError(f"no loot table {table!r}")
    if _deep > loot.DEEPEST:
        raise ValueError(f"the loot table {table!r} names itself")
    for _ in range(max(0, int(times))):
        if not loot.allowed(node, tier, stats):
            break
        picked = [e for e in node.get("all", ()) if loot.allowed(e, tier, stats)
                  and rng.random() * 100 < e["chance"] * _times(e.get("chance_mods"), stats, tier)]
        choice = [e for e in node.get("one", ()) if loot.allowed(e, tier, stats)
                  and e["chance"] * _times(e.get("chance_mods"), stats, tier) > 0]
        if choice:
            picked += rng.choices(choice, [e["chance"] * _times(e.get("chance_mods"), stats, tier) for e in choice])
        for e in picked:
            low, high = sorted((e["min"], e["max"]))
            base = rng.randint(int(low), int(high)) if low == int(low) and high == int(high) else rng.uniform(low, high)
            amount = base * _times(e.get("count_mods"), stats, tier)
            count = int(amount) + (rng.random() < amount - int(amount))
            count *= rest.lucky(e, stats, rng)           # ALTA_REST: Lucky Gathering; 1 and no dice without it
            if count <= 0:
                continue
            if "item" in e:
                got = {e["item"]: count}
            elif "table" in e:
                got = ({k: n * count for k, n in roll(e["table"], rng, tier, stats, 1, _deep + 1).items()} if e.get("scales")
                       else roll(e["table"], rng, tier, stats, count, _deep + 1))
            else:
                got = {}
            for key, n in got.items():
                out[key] = out.get(key, 0) + n
    return out


UNREAD = "This land is not known to the server yet. Run read_land.bat in test tools."


# --- what stands in a square ---------------------------------------------------------------------------------------------------
def tree_steps(diameter: float, scalar: float = 1.0) -> list:
    """What there is to chop at a tree this thick (units): [[what, health, [[table, times, stats], ...]], ...], READ from
    DR_HarvestableTree and DR_HarvestableTree_Felled. Simpler than the game in one thing: the trunk is one piece, where the
    game's breaks into as many as its mesh has segments (not known here)."""
    t = data()["tree"]
    health = min(t["health_most"], max(t["health_least"], (diameter * t["health_scalar"]) ** t["health_exponent"]))
    wood = [t["log_table"], 1, {}]
    if diameter <= t["thin"]:                            # no falling, no logs: the wood at once. Whether so thin a one
        return [["tree", health, [wood]]]                # leaves a stump is not known, so none
    logs = 1.0
    if diameter >= t["two_logs_from"]:
        logs = max(t["logs_least"], min(t["logs_most"], max(t["logs_least"], math.ceil(t["logs_scalar"] * diameter))) * scalar)
    stump = math.ceil(min(10.0, max(1.0, diameter / t["size_divisor"])) * t["stump_loot"] * scalar)
    return ([["tree", health, []], ["trunk", (diameter * t["segment_scalar"]) ** t["segment_exponent"], []]]
            + [["log", t["log_health"], [wood]] for _ in range(int(logs))]
            + [["stump", health * t["stump_health"],
                [[t["log_table"], stump, {}], [t["stump_table"], 1, {"Lumberjacking_StumpSizeLootScalar": stump}]]]])


def lying_steps(thick: float, scalar: float, blow: float) -> list:
    """ALTA_GAME_NUMBERS=lying_trunk: a trunk that lies from the start. READ DR_HarvestableTree action 80: it has a tree's health
    first, with the scalar 1 and not 1.2; action 90 and DR_HarvestableTree_Felled Proxy4 action 8: the blow that ends it goes on
    into the trunk at once, whole, and what it had too much for the tree is lost (`blow`: the first tool's, so with another tool it may
    be one chop more or less). Made one step here, for nothing falls. Whether a stump is left is not known, so none."""
    t = data()["tree"]
    whole = min(t["health_most"], max(t["health_least"], thick ** t["health_exponent"]))
    steps = tree_steps(thick, scalar)
    if len(steps) == 1:
        return [["tree", whole, steps[0][2]]]
    return [["trunk", math.ceil(whole / blow) * blow + max(0.0, steps[1][1] - blow), []], *steps[2:-1]]


class Site:
    """One tree, rock or plant: a real one of the game (`at` is where it stands, `again` its own [least, most seconds until
    it is back, is it quick on the first beach]) or the one of a square."""

    def __init__(self, what: str, steps: list, name: str = "", back: float | None = None, at=None, again=None) -> None:
        self.what, self.steps, self.name, self.back = what, steps, name or what, back
        self.of, self.at, self.again = len(steps), at, again
        self.notch = None                                # tree_notch.py: [health at first, chops to the middle, [angles]]
        self.special = ""                                # an ancient tree: its kind, "Oak" (READ: its LogTypes; ITF_ISpecialHarvestable)

    def plain(self, clock: float) -> dict:
        steps = [[s[0], s[1], [list(t) for t in s[2]]] for s in self.steps]      # its own: what was saved does not change
        out = {"what": self.what, "name": self.name, "steps": steps, "of": self.of,
               "back_in": None if self.back is None else max(0.0, self.back - clock)}
        if self.at is not None:
            out["at"], out["again"] = list(self.at), None if self.again is None else list(self.again)
        if self.special:
            out["special"] = self.special
        if self.notch:
            out["notch"] = [self.notch[0], self.notch[1], list(self.notch[2])]
        return out


class Gathering:
    """One for each join. `giver` is give.Giver, `say` shows a line in the chat, `combat` is combat.Combat (who is hit by a
    swing, where the player stands and looks, who lies dead), `land`, `marks` and `areas` are terrain.Terrain,
    habitat.Marks and zones.Zones; each may be None. `places` is foliage.Places (where the game's trees stand), a function
    that gives it (foliage.load: it reads the file again when the tool wrote a new one) or None."""

    def __init__(self, world, giver=None, say=None, combat=None, rng: random.Random | None = None, seed: str = "",
                 land=None, marks=None, areas=None, places=None) -> None:
        self.world, self.giver, self.say, self.combat = world, giver, say or (lambda text: None), combat
        self.places = places
        self._unread_said, self._missed_at = False, -math.inf
        self._unread_f: list = []                        # where the player was told that this land was not read
        self._left_at: tuple | None = None               # what was last said to have nothing left (_used_up)
        self.rng, self.seed = rng or random.Random(seed or None), seed or "0"
        self.land, self.marks, self.areas = land, marks, areas
        self.sites: dict[tuple, Site] = {}               # (kind, i, j) -> what was begun or is used up there
        self.counts: dict[str, int] = {}                 # item -> how many were gathered in all
        self.skinned: set[int] = set()
        self._held: frozenset = frozenset(KEYS)          # a key that is down at the join was not pressed for this
        self._skin: tuple | None = None                  # (number of the body, the clock when F went down)
        self._gifts: list = []                           # (item, count, tool, source) still to hand over
        self._giving = self._tending = self._explained = False
        self._told: set = set()

    # -- the place --
    def feet(self) -> tuple:
        return self.combat.feet() if self.combat is not None else self.world.player.position

    def _places(self):
        """Where the game's trees stand, or None when nobody read them."""
        try:
            return self.places() if callable(self.places) else self.places
        except Exception:  # noqa: BLE001 - a broken file is no file
            log.exception("[GATHER] the places of the trees could not be read")
            return None

    def _aim(self) -> tuple:
        """(the eye, the look as a vector of length 1): what the swing is aimed with."""
        c = self.combat
        try:
            eye = c.eye()
        except Exception:  # noqa: BLE001 - no combat, or one that knows no eye
            x, y, z = self.feet()
            eye = (x, y, z + EYE_UP)
        return eye, foliage.facing(getattr(c, "pitch", 0.0), getattr(c, "yaw", 0.0))

    def _reach(self, how: str) -> float:
        try:
            from .combat import BLOWS
            return BLOWS[how].reach
        except Exception:  # noqa: BLE001 - a server without combat
            return 150.0

    def facts(self, x: float, y: float) -> dict:
        """What is known of the place: "height", "biome", "waterside", "tier" (each only when known)."""
        out = {}
        if self.land is not None:
            out["height"] = self.land.at(x, y)
        if self.marks is not None:
            out.update(self.marks.facts(x, y))
        if self.areas is not None:
            out.update(self.areas.facts(x, y))
        return {k: v for k, v in out.items() if v is not None}

    def _dry(self, facts: dict) -> bool:
        from .terrain import LOWEST_GROUND
        return facts.get("height", 0.0) >= LOWEST_GROUND and facts.get("water") is not True

    def _first_beach(self, facts: dict) -> bool:
        """READ DR_Component_HarvestableRespawnManager action 16: the zone is tier 1 and the place has the salt water mark."""
        return facts.get("tier", 1) == 1 and facts.get("waterside") == "sea"

    @staticmethod
    def cell(x: float, y: float) -> tuple[int, int]:
        return math.floor(x / SITE), math.floor(y / SITE)

    def _dice(self, kind: str, cell: tuple) -> random.Random:
        """The same for a square in every run with the same seed: what stands there does not change when one comes back."""
        return random.Random(zlib.crc32(f"{self.seed}:{kind}:{cell[0]}:{cell[1]}".encode()))

    # -- what a square holds --
    def _new(self, kind: str, cell: tuple, facts: dict, tier: int) -> Site | None:
        ours, dice, biome = data()["ours"], self._dice(kind, cell), facts.get("biome", frozenset())
        if not self._dry(facts) or not all(k in ours for k in ("trees", "rocks", "picks")) or not data()["tree"]:
            return None                                  # the sea, or gathering.json was never made
        if kind == "tree":
            woods = next((ours["trees"][b] for b in ("forest", "wetlands") if b in biome), None)
            low, high = woods or ours["trees"]["open"]
            return Site("tree" if woods else "bush", tree_steps(dice.uniform(low, high)),
                        "tree" if woods else "small tree")
        if kind == "rock":
            names = [n for n in ours["rocks"]["any"] + [n for b in sorted(biome) for n in ours["rocks"].get(b, ())]
                     if n in data()["nodes"] and data()["nodes"][n]["tier"] <= min(tier, facts.get("tier", 1))
                     and data()["nodes"][n].get("table")]
            if not names:
                return None
            node = data()["nodes"][name := dice.choice(names)]
            return Site(name, [["rock", node["health"], [[node["table"], 1, {}]]]], node.get("name") or "rock")
        names = [n for n in ours["picks"]["any"] + [n for b in sorted(biome) for n in ours["picks"].get(b, ())]
                 if data()["picks"].get(n, {}).get("table")]
        return Site(name := dice.choice(names), [["pick", 0, [[data()["picks"][name]["table"], 1, {}]]]],
                    data()["picks"][name].get("name") or name) if names else None

    def _again(self, site: Site, facts: dict) -> float:
        """Seconds until what was used up is there again, by the game's own ranges."""
        if site.again is not None:                       # a real one: its own recipe's time
            low, high, fast = site.again
            if fast and self._first_beach(facts):
                low, high = data()["ours"].get("fast_back", (1.0, 10.0))
        elif site.what in ("tree", "bush"):
            low, high = data()["tree"]["back"]
        else:
            row = data()["nodes"].get(site.what) or data()["picks"].get(site.what) or {}
            low, high = row.get("back") or (300.0, 300.0)             # READ CONST_DefaultRespawnTime
            if row.get("fast") and self._first_beach(facts):
                low, high = data()["ours"].get("fast_back", (1.0, 10.0))
        return self.rng.uniform(low, high)

    def _keep_away(self, kind: str) -> float:
        return data()["tree"].get("players_away", 10000.0) if kind == "tree" else 5000.0   # READ: nobody this near

    def tend(self) -> None:
        """What is due and far enough from the player stands again (READ: the respawn manager looks for players first)."""
        x, y, _ = self.feet()
        for key, site in list(self.sites.items()):
            middle = tuple(site.at[:2]) if site.at is not None else ((key[1] + 0.5) * SITE, (key[2] + 0.5) * SITE)
            if site.back is not None and self.world.clock >= site.back and math.dist((x, y), middle) > self._keep_away(key[0]):
                del self.sites[key]
        self._told &= set(self.sites)

    def _tend_on(self) -> None:
        self._tending = False
        if self.world.player is not None:
            self.tend()
        self._watch()

    def _watch(self) -> None:
        plant_gone.look(self)                            # ALTA_PLANT_GONE: what is used up goes from the picture, or comes back
        if not self._tending and any(s.back is not None for s in self.sites.values()):
            self._tending = True
            self.world.at(self.world.clock + TEND, self._tend_on)

    def _used_up(self, key: tuple, site: Site) -> None:
        """Something with nothing left is asked for again. The sentence comes once for each thing, as before. OURS since 28 December 2026 (the
        owner's note 69: a rock that broke in the server's books stayed drawn, and three more swings at it said nothing): a tree or a rock
        that is still DRAWN says so under the compass at every hit (red_message.py: "Nothing is left here"; while those words stand no new
        line comes); one the game was told to hide says it once, as before. Another tree or rock than the last one gets its own line, also
        while the first one's same words still stand."""
        left = max(0.0, site.back - self.world.clock)
        first, hit = key not in self._told, key[0] in ("tree", "rock")
        gone = getattr(self, "gone", None)               # ALTA_PLANT_GONE
        if not first and (not hit or gone is not None and gone.hidden(site.at)):
            return
        when = f"{left / 3600:.0f} h" if left >= 5400 else f"{left / 60:.0f} min" if left >= 90 else f"{left:.0f} s"
        words = (f"Nothing is left of this {site.name} (back in {when}, once you are away). Try another one." if site.at is not None else
                 f"Nothing is left of the {site.name} here (back in {when}, once you are away). Try {SITE / 100:.0f} m on.")
        from . import red_message
        if hit and self._left_at not in (None, key):
            red_message.anew(words)
        self._left_at = key
        if first:
            self._told.add(key)
            self.say(words)
        else:
            red_message.heard(words)                     # not into the chat again

    # -- the swing --
    def blow(self, how: str) -> None:
        """A swing begins (weapons: on_blow). With an axe or a pickaxe it works on the square when it meets nobody."""
        from . import weapons
        tool = data()["tools"].get(how) or weapons.tool_row(how)
        if how not in TOOLS or tool is None or self.world.player is None:
            return
        met = self._meets_somebody(how)                  # now too: whom this swing kills is gone when it lands
        self.world.at(self.world.clock + self._opens(how), lambda: None if met else self._land(how, tool))

    def _opens(self, how: str) -> float:
        from . import swing                                  # ALTA_SWING: when this swing meets the wood or the rock
        lands = swing.lands(self.combat, how)
        if lands is not None:
            return lands
        try:
            from .combat import BLOWS
            return BLOWS[how].opens
        except Exception:  # noqa: BLE001 - a server without combat
            return 13 / 30

    def _meets_somebody(self, how: str) -> bool:
        if self.combat is None:
            return False
        try:
            from .combat import BLOWS, facing
            return bool(self.combat.in_reach(BLOWS[how], facing(self.combat.pitch, self.combat.yaw)))
        except Exception:  # noqa: BLE001 - then the swing is for the tree
            log.exception("[GATHER] who stands in front could not be asked")
            return False

    def _land(self, how: str, tool: dict) -> None:
        health = getattr(self.world, "health", None)
        if self.world.player is None or getattr(health, "down", False) or getattr(health, "current", 1) <= 0:
            return
        if self._meets_somebody(how):
            return
        if getattr(self, "timber", None) and self.timber.hit(how, tool):
            return
        if getattr(self, "mine", None) and self.mine.hit(how):       # ALTA_MINE: the ore rocks at the mine entrance
            return
        kind = "tree" if how.startswith("axe") else "rock"
        x, y, _ = self.feet()
        places = self._places()
        if places is not None and places.known(x, y):
            return self._land_real(places, how, tool, kind)
        if not squares():
            return self._not_read()
        cell, facts = self.cell(x, y), self.facts(x, y)
        key = (kind, *cell)
        site = self.sites.get(key)
        if site is None:
            site = self._new(kind, cell, facts, tool["tier"])
            if site is None:
                if key not in self._told:
                    self._told.add(key)
                    self.say("There is nothing to chop here." if kind == "tree" else "There is nothing to mine here.")
                return
            self.sites[key] = site
            self._explain()
            hits = sum(math.ceil(step[1] / tool["damage"]) for step in site.steps)
            self.say(f"You work on a {site.name}: about {hits} {'chops' if kind == 'tree' else 'hits'} in all.")
        self._work(key, site, how, tool, facts, kind, f"{cell}")

    def _not_read(self) -> None:
        """Outside mapped terrain, give no invisible resources. Keep diagnostic commands in describe()."""
        if not self._unread_said:
            self._unread_said = True
            self.say("Tree cutting and mining are unavailable here. Look for loose sticks and rocks and press F.")

    def _real(self, thing, tool: dict) -> tuple:
        """(the Site of a real tree or rock, None) or (None, why it cannot be worked on)."""
        d = data()
        if thing.kind == "tree":
            if not d["tree"]:
                return None, ""                          # gathering.json was never made
            row = d.get("trees", {}).get(thing.key) or self._tree_by_mesh(thing.mesh)
            if row.get("special") and tool["tier"] < 2:  # READ DR_HarvestableTree states 63, 65: a special tree is tier 2
                from . import hud_track                 # the game's own words (the owner's picture): on the HUD if it can
                hud_track.say_warning(hud_track.WEAK_AXE)
                return None, "Axe not strong enough: this tree needs an axe of tier 2."
            steps = tree_steps(thing.thick, row.get("log_scalar") or 1.0)
            # thing.thick is height / 40, for a tree that stands. 240 and more: its box was not read (foliage.Thing)
            if row.get("fallen") and game_numbers.on("lying_trunk") and thing.height < 240.0:
                steps = lying_steps(thing.height, row.get("log_scalar") or 1.0, tool["damage"])
            elif row.get("fallen") and len(steps) > 2:   # one that lies already: no felling and no stump (INFERRED)
                steps = steps[1:-1]
            name = re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", (row.get("key") or thing.key).removeprefix("Wood_")).lower().strip()
            name = "tree" if name in ("", "base") else name if name.endswith(("tree", "palm", "sapling")) else name + " tree"
            again = [*(row.get("back") or d["tree"]["back"]), False]
            made = Site("tree", steps, name, None, (thing.x, thing.y, thing.z), again)
            if row.get("fallen") and game_numbers.on("lying_trunk") and thing.height < 240.0:
                made.thick = thing.height                # for the line the player reads
            made.special = str(row.get("logs") or "") if row.get("special") else ""
            if made.special:
                from . import ancient_trees             # ALTA_ANCIENT_TREES: its logs are ancient ones
                ancient_trees.dress(made, row)
            named_wood.dress(made, row)                  # ALTA_NAMED_WOOD
            return made, None
        node = d["nodes"].get(thing.key) or d["nodes"].get("Stone")
        if not node or not node.get("table"):
            return None, "There is nothing to be mined from this."
        if node["tier"] > tool["tier"]:                  # READ DR_HarvestableMiningNode Proxy0 action 6
            from . import hud_track
            hud_track.say_warning("Pickaxe not strong enough")
            return None, f"Pickaxe not strong enough: this needs a pickaxe of tier {node['tier']}."
        again = [*(node.get("back") or (1800.0, 1800.0)), bool(node.get("fast"))]
        return Site(thing.key if thing.key in d["nodes"] else "Stone", [["rock", node["health"], [[node["table"], 1, {}]]]],
                    node.get("name") or "rock", None, (thing.x, thing.y, thing.z), again), None

    @staticmethod
    def _tree_by_mesh(mesh: str) -> dict:
        """The tree recipe whose own mesh is of the same kind of tree ("yellow_pine_med_01" and "yellow_pine_lrg_02"), for a
        tree the tool could only guess by its name; {} when none is (then the plain numbers). Never a special one."""
        stem = re.sub(r"_(sap|sml|med|lrg|sapling)(_\d+)?$|_\d+$", "", mesh.lower().removeprefix("sm_"))
        for key, row in sorted(data().get("trees", {}).items()):
            own = re.sub(r"_(sap|sml|med|lrg|sapling)(_\d+)?$|_\d+$", "", str(row.get("mesh") or "").lower())
            if own and own == stem and not row.get("special") and not row.get("fallen"):
                return {**row, "key": key}
        return {}

    def _land_real(self, places, how: str, tool: dict, kind: str) -> None:
        """The swing where the game's trees are known: it counts only when the aim meets one that stands there."""
        eye, ahead = self._aim()
        from . import timber
        more = timber.STEP_BACK if kind == "tree" and "reach" in timber.words() else 0.0      # ALTA_TREES=reach
        thing = places.along(eye, ahead, self._reach(how) + more, kind)
        if thing is None:
            if self.world.clock - self._missed_at >= MISS_SAID:
                self._missed_at = self.world.clock
                near = places.around(eye[0], eye[1], 3000.0, kind)
                from . import weapons
                called = how if how in weapons.ITEM_OF else weapons._name(how)      # "Rugged Axe", not axe_t2
                self.say(f"Your {called} meets no {kind}. " + (f"The nearest one is {near[0].far(eye[0], eye[1]) / 100:.1f} m away: "
                                                            "walk up to it and look at it." if near else
                                                            f"No {kind} stands within 30 m."))
            return
        self.work_thing(thing, how, tool, kind)

    def work_thing(self, thing, how, tool, kind):
        key = (kind, thing.id, 0)
        site = self.sites.get(key)
        if site is None:
            site, why = self._real(thing, tool)
            if site is None:
                from . import whole_swing                 # ALTA_SWING_WHOLE=weak: it is heard and seen all the same
                whole_swing.too_weak(self, how, kind, thing, why)
                if why and key not in self._told:
                    self._told.add(key)
                    self.say(why)
                return
            self.sites[key] = site
            hits = sum(math.ceil(step[1] / tool["damage"]) for step in site.steps)
            self.say(f"You work on a {site.name}{' (' + format(getattr(site, 'thick', thing.thick), '.0f') + ' cm thick)' if kind == 'tree' else ''}: "
                     f"about {hits} {'chops' if kind == 'tree' else 'hits'} in all.")
        self._work(key, site, how, tool, self.facts(thing.x, thing.y), kind, thing.id)

    def _work(self, key: tuple, site: Site, how: str, tool: dict, facts: dict, kind: str, ident: str) -> None:
        """One chop or hit at a site that is begun, and what it wins."""
        if site.back is None and not site.steps:         # a saved one with nothing left to do: used up from now
            site.back = self.world.clock + self._again(site, facts)
            self._watch()
        if site.back is not None:
            return self._used_up(key, site)
        step = site.steps[0]
        step[1] -= tool["damage"]
        log.info("[GATHER] %s at the %s of %s %s: %.0f left", how, step[0], site.name, ident, max(0.0, step[1]))
        from . import chips, sound, tree_notch               # ALTA_SOUNDS
        sound.worked(self.world, kind, site.name, step[0], step[1] <= 0)
        chips.hit(self, how, kind, f"{site.what} {site.name}", site.at)      # ALTA_CHIPS
        if step[1] > 0:
            tree_notch.chopped(self, key, site, tool["damage"])      # ALTA_TREE_NOTCH
            return
        site.steps.pop(0)
        # a site that begins with the trunk is one that lay already; READ: it counts as a felled tree (NotATree is not set)
        lying = step[0] == "trunk" and site.of == len(site.steps) + 1 and game_numbers.on("lying_trunk")
        named_wood.felled(site, step, tool)              # ALTA_NAMED_WOOD
        if getattr(self, "timber", None) and kind == "tree":
            self.timber.cut(key, site, step[0])
            tree_notch.felled(self, key, site)           # the falling one takes its place
            plant_gone.look(self)                        # ALTA_TREES=fall: the real one goes as the stand-in begins to fall
        if step[0] in ("tree", "rock") or lying:
            events.tell("fell", what="tree" if lying else step[0], tool=how, id=ident,
                        **({"object_type": [SPECIAL, "Tree_" + site.special]} if site.special else {}))
        self.deliver_step(step, tool, how, kind)
        said = {"tree": "The tree is down." if site.steps else "The small tree is cut.", "trunk": "The trunk is in logs.",
                "log": "A log is split.", "stump": "The stump is out.", "rock": f"The {site.name} breaks."}[step[0]]
        if site.steps and step[0] in ("tree", "trunk") and not getattr(self, "timber", None):
            said += f" {sum(1 for s in site.steps if s[0] == 'log')} log(s){'' if lying else ' and the stump'} are left."
        self.say(said)
        if not site.steps:
            site.back = self.world.clock + self._again(site, facts)
            self._watch()

    def deliver_step(self, step, tool, how, kind):
        from . import gear, rest
        won: dict = {}
        for table, times, stats in step[2]:
            try:
                for item, n in roll(table, self.rng, 1, rest.with_comfort(equipment.with_worn(gear.yields({**tool.get("stats", {}), **stats}, how))), times).items():
                    won[item] = won.get(item, 0) + n
            except Exception as ex:  # noqa: BLE001 - a table that is not there
                log.warning("[GATHER] %s could not be rolled: %s: %s", table, type(ex).__name__, ex)
        self._win(won, how, "tree" if kind == "tree" else "rock")

    def _explain(self) -> None:
        if not self._explained:
            self._explained = True
            self.say("Gathering: the server cannot see the game's own trees and rocks yet. Each 10 m of land counts as one "
                     "tree, one rock and one thing to pick up (F); what you see stays standing.")

    # -- F: a dead animal, or what lies about --
    def feed_input(self, buttons, yaw: float | None = None, in_window: bool = False, taken: bool = False) -> None:
        """Every input command of the game. `taken`: something else is in reach that the key is for (a chest, a shop).
        Never raises: this is called in the middle of the server's own reading of the input."""
        try:
            self._feed(buttons, in_window, taken)
            from . import skinning
            skinning.follow(self)                        # ALTA_SKINNING: the body kneels, the knife is heard
        except Exception:  # noqa: BLE001 - a fault in the gathering must not stop the input
            self._skin = None
            log.exception("[GATHER] a key could not be reckoned")

    def _feed(self, buttons, in_window: bool, taken: bool) -> None:
        held = frozenset(buttons) & KEYS
        pressed, self._held = held - self._held, held
        health = getattr(self.world, "health", None)
        if in_window or taken or self.world.player is None or getattr(health, "down", False):
            self._skin = None
            return
        body = self.body() if held or self._skin else None
        if self._skin is not None and (not held or body != self._skin[0]):
            self._skin = None                            # READ ResetOnRelease: let go, and it begins anew
        if body is not None and held:
            if self._skin is None and pressed:
                if self.knife() is None:
                    return self.say("You need a skinning knife in the backpack to skin it (/recipes: Crude Skinning Knife).")
                if self._knife_broken():                 # READ: no knife of his is whole: the game's red line, and nothing begins
                    return
                seconds = data()["skinning"].get("seconds", 5.0)
                self._skin = (body, self.world.clock)
                from . import hint_rules
                if not hint_rules.has_button(self.world, body):          # ALTA_HINT_RULES=carcass
                    self.say(f"Skinning the {self._animal(body)[0]}: keep F held for {seconds:g} seconds.")
            elif self._skin is not None and self.world.clock - self._skin[1] >= data()["skinning"].get("seconds", 5.0):
                self._skin = None
                self.skin(body)
        elif pressed and body is None:                   # ALTA_PROMPTS: F is for what has the button, one of the game's own things too
            own = prompts.own_thing(self.world)
            if own is not None or getattr(self.world, "aimed", None) is None:
                self.pick(own)

    def body(self) -> int | None:
        """The nearest dead animal in reach that was not skinned."""
        if self.combat is None or _off("ALTA_GATHER_BODIES"):
            return None
        x, y, z = self.feet()
        best = None
        for number in getattr(self.combat, "dead", ()):
            thing = self.world.things.get(number)
            if thing is None or number in self.skinned or self._animal(number) is None or prompts.skips(self.world, number):
                continue
            far = math.dist((x, y), thing.place[:2])
            if far <= REACH and abs(thing.place[2] - z) <= 300.0 and (best is None or far < best[0]):
                best = (far, number)
        return best and best[1]

    def _animal(self, number: int) -> tuple | None:
        """(its name, its skinning table, its tier), or None: this is no animal with a table."""
        thing = self.world.things.get(number)
        try:
            from . import animals
            from .spawns import RECIPES
            c = animals.creature_of(RECIPES[thing.key])
        except Exception:  # noqa: BLE001
            c = None
        if c is None:
            return None
        table = data()["skinning"]["creatures"].get(str(c.get("dcr", "")).rsplit(".", 1)[-1])
        if table is None:                                # the pose recipes of the server's animals are not the game's own:
            try:                                         # then by the word in its name, as combat.py does for its sack
                from .combat import CREATURE_LOOT
                words = (thing.key + " " + str(c.get("name") or "")).lower()
                table = next((t for word, t in CREATURE_LOOT.items() if word in words), None)
            except Exception:  # noqa: BLE001
                table = None
        name = str(c.get("name") or thing.key).split(" (")[0].lower()       # "Doe (Tier 1)"
        name = re.sub(r"_(flock_member|kettle|stationary|poiperch|regional_color_variant)|_(tier\d|base|new)\b| <abstract>", "", name).replace("_", " ")       # "wolf_tier1"
        return (name, table, int(c.get("tier") or 1)) if table else None

    def _knives(self) -> list:
        """[(the thing, its kind)] of every skinning knife he has: the one in its place first (ALTA_KNIFE_PLACE: the character window),
        then the backpack's, slot by slot."""
        from . import quick_slots
        q, bag = quick_slots.now(), getattr(self.world, "bag", None)
        row = q.held.get("knife") if q is not None else None
        return ([(row[0], str(row[1]))] if row is not None else []) + [
            (row[0], str(row[1])) for _slot, row in sorted(bag.slots.items() if bag is not None else ())
            if str(row[1]).startswith("skinning_knife_t")]

    def _knife(self) -> tuple | None:
        """(its kind, the thing, whether it is whole) of the skinning knife that is used now; None: he has none.
        READ DR_IInteractableDefault, part RootScript_EachInteractorRaw, states [3] to [7]: the things in his equipment places of the
        harvest's EquipType count (ValidItems), and one of them that is not broken (DurabilityCurrent > 0) is enough. OURS, as before:
        a knife anywhere in the backpack counts as one in its place, and of several the better kind is used. OURS, new on 28 December
        2026: a whole one before a broken one, and of two alike the one in its place, then the lower slot. MEASURED that day: the
        owner's knife broke at 16:08:29 and skinned three more animals, because nobody asked it."""
        whole = getattr(getattr(self.world, "_gameplay", None), "whole", None)       # gameplay.py; without it nothing wears
        rows = [(whole is None or bool(whole(thing, key)), key, -n, thing) for n, (thing, key) in enumerate(self._knives())]
        if not rows:
            return None
        good, key, _n, thing = max(rows)
        return key, thing, good

    def knife(self) -> str | None:
        """The skinning knife that is used: the best whole one he has, a broken one when he has no other ("" when none is asked
        for, None when there is none). READ STUI_EHarvestingType_Skinning: RequiresEquippedItem with EquipType Tool_Skin. The server
        keeps no equipment slots apart, so a knife anywhere in the backpack counts."""
        best = self._knife()
        if _off("ALTA_GATHER_KNIFE"):                    # none is asked for: a broken one is as good as none
            return best[0] if best is not None and best[2] else ""
        return best[0] if best is not None else None

    def _knife_broken(self) -> bool:
        """F at a dead animal while no knife of his is whole: the game's own red line, and True: nothing is skinned.
        READ the same part, states [5], [6], [11] and [14] and action 19: when ALL of them are broken the interaction is not begun
        (HasValidItem stays false), and PlaySystemMessage says DR_IInteractableDefault.IsBroken with the name of the first broken one,
        type Error_PlayerInput. READ Content.utf8.csv (the game's own texts): "{0} is broken". The key has a place for the name, so
        the words go as text in the line's form (red_texts.py says why): nothing new is sent. OURS: the chat's sentence without the
        red lines, in the words chat.HINTS and red_texts.py know."""
        best = self._knife()
        if best is None or best[2] or _off("ALTA_GATHER_KNIFE"):
            return False
        thing, key = self._knives()[0]
        from . import red_message
        from .trade import name_of
        log.info("[GATHER] %s (entity %d) is broken: nothing is skinned", key, thing)
        if not red_message.on() or not red_message.say(f"{name_of(key)} is broken"):
            self.say(f"Your {name_of(key)} is broken.")
        return True

    def skin(self, number: int) -> None:
        if self._knife_broken():                         # also for who comes here without the key (_feed asks before the 5 seconds)
            return
        name, table, tier = self._animal(number)
        best, knife = self._knife(), self.knife() or ""
        # gameplay.heard: the very thing that wears by what it gives now (READ DR_Component_Harvestable 19 to 21: Tool, -1 * NumLooted)
        self.cut_with = (best[1], knife) if best is not None and knife else None
        self.skinned.add(number)
        prompts.hide(self.world, number)                      # ALTA_PROMPTS: no button on it any more
        try:                                             # the knife's own stats: from tier 2 on the kind's own meat and parts
            from . import rest
            won = roll(table, self.rng, tier, rest.with_comfort(
                data()["tools"].get(knife.replace("skinning_knife_t1", "knife").replace("skinning_", ""), {}).get("stats")))
        except Exception as ex:  # noqa: BLE001
            log.warning("[GATHER] %s could not be rolled: %s: %s", table, type(ex).__name__, ex)
            won = {}
        log.info("[GATHER] the %s (entity %d) is skinned: %s", name, number, won or "nothing")
        self.say(f"The {name} is skinned.")
        from . import skinning
        skinning.skinned(self, number, name, tier, knife)
        self._win(won, knife, "body")
        self.world.remove_thing(number)                  # READ: a harvested body is destroyed (PreventDestroyOnHarvest is off)

    def pick(self, own=None) -> None:
        """F with nothing else in reach: the loose thing or plant that really lies here (or, with the old squares, the
        square's). `own`: this very one (foliage.Thing)."""
        x, y, z = self.feet()
        places = self._places()
        if places is not None and places.known(x, y):
            return self._pick_real(places, x, y, z, own)
        if not squares():
            return self._f_unread(x, y)                  # not read here: F is for many things, so nothing else is said
        cell, facts = self.cell(x, y), self.facts(x, y)
        key = ("pick", *cell)
        site = self.sites.get(key)
        if site is None:
            site = self._new("pick", cell, facts, 1)
            if site is None:
                return
            self.sites[key] = site
            self._explain()
        if site.back is None and not site.steps:         # a saved square with nothing left to do: used up from now
            site.back = self.world.clock + self._again(site, facts)
            self._watch()
        if site.back is not None:
            return self._used_up(key, site)
        step = site.steps.pop(0)
        try:
            from . import rest
            won = roll(step[2][0][0], self.rng, facts.get("tier", 1), rest.with_comfort(None))
        except Exception as ex:  # noqa: BLE001
            log.warning("[GATHER] %s could not be rolled: %s: %s", step[2][0][0], type(ex).__name__, ex)
            won = {}
        self.say(f"You pick up: {site.name}.")
        if site.what.startswith("Debris"):                # one per pile, for the tutorial's first tip
            events.tell("gather", item="", count=0, tool="", source="debris")
        plant = data()["picks"].get(site.what, {}).get("plant")
        if plant:
            events.tell("harvest", what="DCR_ResourceNode_" + site.what, id=f"{cell}", place=(x, y, z))
        self._win(won, "", "bush" if plant else "ground")
        site.back = self.world.clock + self._again(site, facts)
        self._watch()

    def _f_unread(self, x: float, y: float) -> None:
        """ALTA_UNREAD_SAID=1: F here does nothing at the game's own stones and plants, and the player is told why (25 December
        2026: "f doesn't work on lots of different items"). Again only in another part of the land, 100 m on.
        Only when the press was for a plant or a stone (28 December 2026): not when he looks at a thing that has a button from
        too far for it (prompts.meant: the big sled, events.txt 16:19:36.751); and a press that another part used does not
        come here at all (progression.feed_input: the body of 16:09:25.510)."""
        said = switches.on("ALTA_UNREAD_SAID")           # without it only the log knows, for whoever looks for the cause
        other = prompts.meant(self.world)                # ALTA_PROMPTS; None without the buttons
        if other is not None and not isinstance(other, tuple):
            log.info("[GATHER] F in land that was not read, but he looks at entity %d: the press was for that, nothing is said", other)
            return
        if all(math.dist((x, y), at) > 10_000.0 for at in self._unread_f[-1:]):
            self._unread_f.append((x, y))
            log.info("[GATHER] F in land that was not read (%.0f, %.0f)", x, y)
            from . import red_message
            if said and (not red_message.on() or not red_message.say(UNREAD)):
                self.say(UNREAD)

    def _pick_real(self, places, x: float, y: float, z: float, own=None) -> None:
        used = {key[1] for key, site in self.sites.items() if key[0] == "pick" and site.back is not None}
        near = [own] if own is not None else places.around(x, y, REACH, "pick")
        from . import seedlings                          # ALTA_SEEDLING...: each of its three answers is the old one while off
        near = seedlings.near(self, places, near, own)
        thing = next((t for t in near if abs(t.z - z) <= 300.0 and t.id not in used
                      and data()["picks"].get(t.key, {}).get("table")), None)
        if thing is None:
            gone = next((t for t in near if t.id in used), None)
            if gone is not None and not seedlings.spent(self, gone):
                self._used_up(("pick", gone.id, 0), self.sites[("pick", gone.id, 0)])
            return
        row, facts = data()["picks"][thing.key], self.facts(thing.x, thing.y)
        try:
            from . import rest
            won = roll(row["table"], self.rng, facts.get("tier", 1), rest.with_comfort(None))
        except Exception as ex:  # noqa: BLE001
            log.warning("[GATHER] %s could not be rolled: %s: %s", row["table"], type(ex).__name__, ex)
            won = {}
        site = Site(thing.key, [], row.get("name") or thing.key, None, (thing.x, thing.y, thing.z),
                    [*(row.get("back") or (300.0, 300.0)), bool(row.get("fast"))])
        site.of = 1
        self.sites[("pick", thing.id, 0)] = site
        self.say(f"You pick up: {site.name}.")
        if thing.key.startswith("Debris"):               # one per pile, for the tutorial's first tip
            events.tell("gather", item="", count=0, tool="", source="debris")
        if row.get("plant"):                             # READ DR_Component_Harvestable [25] [42]: CRD_Interact with the plant
            events.tell("harvest", what="DCR_ResourceNode_" + thing.key, id=thing.id, place=(thing.x, thing.y, thing.z))
        self._win(won, "", "bush" if row.get("plant") else "ground")
        site.back = self.world.clock + self._again(site, facts)
        seedlings.harvested(self, thing, site)
        self._watch()

    # -- into the backpack --
    def _win(self, won: dict, tool: str, source: str) -> None:
        self._gifts += [(item, int(n), tool, source) for item, n in won.items() if n > 0]
        if not self._giving and self._gifts:
            self._giving = True
            self._hand_over()

    def _hand_over(self) -> None:
        if not self._gifts:
            self._giving = False
            return
        item, count, tool, source = self._gifts.pop(0)
        try:
            if self.giver is None:
                raise ValueError("there is no backpack to put it in")
            said = self.giver.give(item, float(count))
        except Exception as ex:  # noqa: BLE001 - no room, no recorded layout: it is lost, and said so
            from . import carcass_sack                   # ALTA_CARCASS_SACK: what a body gave lies in a sack. False without it
            if carcass_sack.left(self, item, count, tool, source, ex):
                return self.world.at(self.world.clock + BETWEEN_GIFTS, self._hand_over)
            log.warning("[GATHER] %g %s is lost: %s", count, item, ex)
            from .trade import name_of
            self.say(f"{count} {name_of(item)} is lost: {ex}")
        else:
            self.counts[item] = self.counts.get(item, 0) + count
            from . import pickup
            if not pickup.tells(self.world):             # ALTA_PICKUP: the game's own notice says it
                self.say("+" + str(said).removeprefix("Given: "))
            events.tell("gather", item=item, count=count, tool=tool, source=source)
        self.world.at(self.world.clock + BETWEEN_GIFTS, self._hand_over)

    # -- for the chat and for saving --
    def describe(self) -> str:
        """One line for the chat command /outpost land (trade_commands.py): what stands here and what was gathered so far."""
        if self.world.player is None:
            return "Nobody is in the world."
        x, y, _ = self.feet()
        total = ", ".join(f"{n} {k}" for k, n in sorted(self.counts.items())) or "nothing yet"
        places = self._places()
        if places is not None and places.known(x, y):
            begun = sum(1 for key, s in self.sites.items() if s.at is not None and s.back is None)
            spent = sum(1 for key, s in self.sites.items() if s.at is not None and s.back is not None)
            return (f"The game's own trees and rocks, {places.describe(x, y)}. Begun: {begun}, used up: {spent}. "
                    f"Gathered: {total}.")
        if not squares():
            return (f"The trees and rocks here are not read yet: nothing can be gathered (run {foliage.TOOL} with the game "
                    f"open). Gathered: {total}.")
        cell, facts, parts = self.cell(x, y), self.facts(x, y), []
        for kind, word in (("tree", "axe"), ("rock", "pickaxe"), ("pick", "F")):
            site = self.sites.get((kind, *cell)) or self._new(kind, cell, facts, data()["tools"].get(word, {}).get("tier", 1))
            if site is None:
                continue
            state = "used up" if site.back is not None else f"{len(site.steps)} of {site.of} left" if site.of > 1 else "there"
            parts.append(f"{site.name} ({word}, {state})")
        land = ", ".join(sorted(facts.get("biome", ()))) or "open land"
        return f"Here ({land}): {'; '.join(parts) or 'nothing'}. Gathered: {total}."

    def state(self) -> dict:
        """Plain values for a save file: what was gathered, and the squares that are begun or used up."""
        clock = self.world.clock
        return {"version": 1, "counts": dict(self.counts),
                "sites": [[key[0], key[1], key[2], site.plain(clock)]       # a real one's key holds a text, a square's a
                          for key, site in sorted(self.sites.items(), key=lambda kv: (kv[0][0], str(kv[0][1]), kv[0][2]))]}

    def restore(self, saved: dict | None) -> None:
        """Takes state() back. Time that went by while the server was off does not count: the clock starts anew."""
        saved = saved if isinstance(saved, dict) else {}
        self.counts, self.sites = {}, {}
        counts, sites = saved.get("counts"), saved.get("sites")
        for k, n in (counts.items() if isinstance(counts, dict) else ()):
            try:
                self.counts[str(k)] = int(n)
            except (TypeError, ValueError):
                log.warning("[GATHER] a saved count is not a number: %r", k)
        for entry in (sites if isinstance(sites, list) else ()):
            try:                                         # one square that cannot be read does not lose the others
                kind, i, j, row = entry
                at, again = row.get("at"), row.get("again")
                site = Site(str(row["what"]), [[str(s[0]), float(s[1]), [list(t) for t in s[2]]] for s in row["steps"]],
                            row.get("name", ""), None if row.get("back_in") is None else self.world.clock + float(row["back_in"]),
                            None if at is None else tuple(float(v) for v in at),
                            None if again is None else [float(again[0]), float(again[1]), bool(again[2])])
                site.of, site.special = int(row.get("of") or len(site.steps)), str(row.get("special") or "")
                cut = row.get("notch")
                site.notch = [float(cut[0]), int(cut[1]), [float(a) for a in cut[2]]] if cut else None
                self.sites[(str(kind), i if isinstance(i, str) else int(i), int(j))] = site
            except (TypeError, ValueError, KeyError, IndexError, AttributeError) as ex:
                log.warning("[GATHER] a saved square is left out: %s: %s", type(ex).__name__, ex)
        self._watch()


def from_env(world, giver=None, chat=None, combat=None, anim=None) -> Gathering | None:
    """The gathering of this join, or None without ALTA_GATHER. `anim` is the weapons' animation: what stands in its on_blow
    stays and is called first (a hook after it, hooks.py), so a swing still hits whom it hit before. Whatever is wrong here
    must not keep the player out."""
    if not enabled():
        return None
    try:
        from . import habitat, terrain, zones
        seed = switches.text("ALTA_GATHER_SEED").strip()
        lines = getattr(chat, "lines", None)
        start = world.start or (world.player.position if world.player else None)
        gather = Gathering(world, giver, lines.append if lines is not None else None, combat, None, seed, terrain.land(),
                           habitat.Marks.load(zones.DATA / "habitat_map.bin"), zones.Zones.load(start) if start else None,
                           foliage.load)
        if combat is not None:
            combat.gather = gather                       # cover.py asks which trees are felled
        places = foliage.load()
        log.info("[GATHER] the game's own trees: %s; where they are not read: %s",
                 "no data/foliage_places.json (run " + foliage.TOOL + ")" if places is None else
                 f"{places.counts['tree']} trees, {places.counts['rock']} rocks, {places.counts['pick']} loose things in "
                 f"{len(places.areas)} read circle(s)", "the old squares (ALTA_GATHER_SQUARES)" if squares() else "nothing is given")
        from . import swing                              # ALTA_SWING_CHOP: the swing asks whether a tree stands in it
        swing.wood_of(anim, gather)
        if anim is not None and hasattr(anim, "on_blow"):
            def on_blow(how):
                try:
                    gather.blow(how)
                except Exception:  # noqa: BLE001 - a fault in the counting must not stop the swing
                    log.exception("[GATHER] a swing could not be reckoned")
            # 30, after: the innermost, right behind the blow itself (combat.py), which hits a person or an animal first;
            # inside the throwing (throwing.py, 20), for a spear that is thrown is no swing at a tree.
            hooks.on(anim, "on_blow").add(on_blow, order=30, name="gathering", kind="after", replace=True)
        log.info("[GATHER] on: %d kinds of rock, %d things to pick up, %d animals to skin", len(data()["nodes"]),
                 len(data()["picks"]), len(data()["skinning"]["creatures"]))
        return gather
    except Exception as ex:  # noqa: BLE001
        log.warning("[GATHER] there is no gathering: %s: %s", type(ex).__name__, ex)
        return None


# --- making data/gathering.json from the reader's printed recipes ------------------------------------------------------------
OURS = {  # not the game's: what the fallback puts where, until the game's own trees are known. Thickness in units.
    "about": "OURS, not read: which thing stands in which kind of land, and how thick a tree is",
    "trees": {"forest": [30, 80], "wetlands": [25, 50], "open": [8, 20]},
    "rocks": {"any": ["Stone"], "mountain": ["Stone", "Coal", "Iron_Generic_Ore"]},
    "picks": {"any": ["Branch", "Rock", "Branch", "Rock", "Herb", "Feather"],
              "forest": ["Mushroom", "MushroomCluster", "Currants", "Strawberry", "Yarrow", "Branch", "DebrisWood"],
              "arid": ["Yucca", "PricklyPear", "Bone", "Rock"], "wetlands": ["Herb", "Yarrow"],
              "mountain": ["Rock", "Bone", "CliffPepper"], "snow": ["Rock", "Branch"]},
    "fast_back": [1, 10]}                                # READ: Min 1 s, Max 10 s on the first beach


def _blocks(path: Path) -> dict:
    return {m[1]: b for b in re.split(r"(?m)^(?=#### )", path.read_text(encoding="utf-8", errors="replace"))
            if (m := re.match(r"#### (\S+)", b))}


def _short(text: str | None) -> str | None:
    """'STUI_LootTable_X' or a quoted path to it -> 'LootTable_X', the name in data/loot_tables.json."""
    return text and text.strip("\"'").rsplit(".", 1)[-1].removeprefix("STUI_")


def make(reader: Path, trade_file: Path | None = None) -> dict:
    """Reads emulator_out/swarm4/game-side/reader/out (all_DCR.txt, all_STUI.txt) and data/loot_tables.json, trade.json."""
    from . import item_catalog, loot
    dcr, stui = _blocks(reader / "all_DCR.txt"), _blocks(reader / "all_STUI.txt")

    def chain(name: str) -> list:
        m = re.search(r"built on: (.*?); script at the root: (\S+?);", dcr[name])
        return [name] + [b.strip() for b in m[1].split("->") if b.strip() in dcr]

    def root(name: str) -> str:
        return re.search(r"script at the root: (\S+?);", dcr[name])[1]

    def find(name: str, pattern: str):
        return next((m for n in chain(name) if (m := re.search(pattern, dcr[n]))), None)

    def number(name: str, field: str, default=None):
        m = find(name, rf"(?m)^\s+(?:start )?{field}: (?:TOptional\{{Value=)?([-\d.]+)")
        return float(m[1]) if m else default

    def seconds(name: str) -> list | None:
        m = find(name, r"RespawnTimeRange: STU_TimeRange\s*\n\s+(?:Max|Min): \{Frames=(\d+)\}\s*\n\s+(?:Max|Min): \{Frames=(\d+)\}")
        return sorted(int(v) / TICKS for v in m.groups()) if m else None

    def tier(name: str) -> int:
        m = find(name, r"InTier: STUI_ETier_(\d)")
        return int(m[1]) if m else 1

    def netid(name: str):
        m = re.match(r"#### \S+\s+\S+\s+NetId (\d+)", dcr[name])
        return int(m[1]) if m else None

    def fixed(script: str, name: str) -> float:
        text = (reader / f"{script}.txt").read_text(encoding="utf-8", errors="replace")
        return float(re.search(rf"fixed {name}: Number = ([-\d.]+)", text)[1])

    out = {"about": "What gathering gives, READ from the game's own recipes and scripts as printed in emulator_out/swarm4/"
                    "game-side/reader/out (all_DCR.txt, all_STUI.txt, DR_HarvestableTree*.txt). Made by "
                    "`python -m ds.world.gathering --make`. Game data: never into Git. Times in seconds (a Time of the game "
                    "is 62.5 ticks a second). The part \"ours\" is not the game's.", "ours": OURS}
    tools = {}
    for kind, pattern in (("axe", "DCR_Tool_Axe_T%d"), ("pickaxe", "DCR_Tool_Pickaxe_T%d"), ("knife", "DCR_Tool_SkinningKnife_T%d")):
        for t in range(1, 5):
            name = pattern % t
            damage = number(name, "HarvestingDamage", 1.0)
            if kind == "axe":                            # READ Tool_Axe state 2: HarvestingDamage times the tool's own stat
                damage *= float(find(name, r"Lumberjacking_HarvestingDamageMult, Value=([\d.]+)")[1])
            stats = next((dict(re.findall(r"Stat=STUI_AltaStat_(\w+), Value=([\d.]+)", dcr[n]))
                          or {k: v for v, k in re.findall(r"Value=([\d.]+), Stat=STUI_AltaStat_(\w+)", dcr[n])}
                          for n in chain(name) if "StatsIn: list" in dcr[n]), {})
            row = {"dcr": name, "tier": t, "netid": netid(name), "stats": {k: float(v) for k, v in stats.items()}}
            if kind != "knife":
                row["damage"] = damage
            tools[kind if t == 1 else f"{kind}_t{t}"] = row
    out["tools"] = tools
    log_dcr = "DCR_Log"
    back = seconds("DCR_ResourceNode_Wood_Base")
    out["tree"] = {
        "source": "DR_HarvestableTree, DR_HarvestableTree_Felled, DR_Component_LogLogic, DCR_Log, DCR_ResourceNode_Wood_Base",
        "health_scalar": fixed("DR_HarvestableTree", "CONST_DiameterToHealthScalar"),
        "health_exponent": fixed("DR_HarvestableTree", "CONST_DiameterToHealthExponent"),
        "health_least": 20.0, "health_most": 5000.0,     # READ action 80: Clamp(healthM, 20, 5000)
        "thin": 20.0,                                    # READ action 86: if TreeSize > 20 it falls and leaves logs
        "size_divisor": fixed("DR_HarvestableTree", "CONST_TreeSizeDivisor"),
        "stump_health": fixed("DR_HarvestableTree", "CONST_StumpHealthPercentOfMaxHealth"),
        "stump_loot": fixed("DR_HarvestableTree", "CONST_StumpLootMult"),
        "segment_scalar": fixed("DR_HarvestableTree_Felled", "CONST_SegmentDiameterHealthScalar"),
        "segment_exponent": fixed("DR_HarvestableTree_Felled", "CONST_SegmentDiameterHealthExp"),
        "two_logs_from": fixed("DR_HarvestableTree_Felled", "CONST_TwoLogThreshold"),
        "logs_scalar": fixed("DR_HarvestableTree_Felled", "CONST_DiameterToLogsCreatedScalar"),
        "logs_least": fixed("DR_HarvestableTree_Felled", "CONST_MinLogsCreated"),
        "logs_most": fixed("DR_HarvestableTree_Felled", "CONST_MaxLogsCreated"),
        "log_health": number(log_dcr, "Health"), "log_table": _short(find(log_dcr, r"LootTable: (\S+)")[1]),
        "stump_table": _short(re.search(r"StumpTreasureTable: Asset = (\S+)",
                                        (reader / "DR_HarvestableTree.txt").read_text(encoding="utf-8", errors="replace"))[1]),
        "back": back, "players_away": number("DCR_ResourceNode_Wood_Base", "CheckForPlayersRadiusOverride", 5000.0)}
    types = {name.removeprefix("STUI_LogTypes_"): dict(re.findall(r"(\w+Log)=(\w+)", text))
             for name, text in stui.items() if name.startswith("STUI_LogTypes_")}
    out["log_types"] = types
    out["logs"] = {name: {"table": _short(find(name, r"LootTable: (\S+)")[1]), "health": number(name, "Health")}
                   for name in sorted(dcr) if name.startswith("DCR_Log") and find(name, r"ITF_ILog\n\s+LootTable")}
    trees, nodes, picks = {}, {}, {}
    for name in sorted(dcr):
        if not name.startswith(("DCR_ResourceNode_", "DCR_cavern_", "DCR_BreakableStone")):
            continue
        short, script = name.removeprefix("DCR_ResourceNode_").removeprefix("DCR_"), root(chain(name)[-1])
        table = find(name, r"(?m)^\s+(?:start )?LootTable: (\S+)")
        if script == "DR_HarvestableTree":
            logs, mesh = find(name, r"LogTypes: STUI_LogTypes_(\w+)"), find(name, r"FallbackVisuals: STU_StaticMeshParams\{StaticMesh=(\w+)")
            trees[short] = {"netid": netid(name), "logs": logs[1] if logs else None, "log_scalar": number(name, "NumLogScalar", 1.0),
                            "back": seconds(name), "mesh": mesh and mesh[1],
                            "fallen": bool(find(name, r"isPreFelled: true")), "special": "ITF_ISpecialHarvestable" in dcr[name]}
        elif script == "DR_HarvestableMiningNode":
            nodes[short] = {"netid": netid(name), "health": number(name, "Health"), "tier": tier(name),
                            "table": _short(table[1]) if table else None, "back": seconds(name) or [number(name, "RespawnTime", 300.0)] * 2,
                            "fast": bool(find(name, r"FastRespawnInStarterZone: true")),
                            "name": {"Stone": "rock", "Coal": "coal seam", "Coal_Large": "coal seam", "Iron_Generic_Ore": "iron ore rock"}.get(short, "rock")}
        elif script == "DR_ResourceNode_Base" and table:
            kind = find(name, r"HarvestingType: STUI_EHarvestingType_(\w+)")
            picks[short] = {"netid": netid(name), "table": _short(table[1]), "seconds": number(name, "Duration", 0.3),
                            "back": seconds(name), "fast": bool(find(name, r"FastRespawnInStarterZone: true")),
                            "plant": "DCR_ResourceNode_Gatherable_Plant_Base" in chain(name),
                            "how": kind[1] if kind else None, "name": re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", short).lower()}
    out["trees"], out["nodes"], out["picks"] = trees, nodes, picks
    assets = {str(row.get("asset", "")).rsplit(".", 1)[-1]: key for key, row in item_catalog.rows().items()}
    out["digging"] = {
        "about": "READ DR_Component_PlayerMining: pieces of ground dug times AmountPerVoxel is what the miner gets. Not made here: "
                 "the server does not know what the ground is made of where the pickaxe lands",
        "per_piece": {assets.get(name, name): float(m[1]) for name, text in sorted(dcr.items())
                      if (m := re.search(r"ITF_IMineable\n\s+(?:start )?AmountPerVoxel: ([\d.]+)", text))}}
    out["skinning"] = {
        "source": "DR_AIDeath state 9, DR_Component_Harvestable, STUI_EHarvestingType_Skinning", "seconds": 5.0, "knife": True,
        "creatures": {name: _short(m[1]) for name in sorted(dcr) if name.startswith("DCR_AIAgent")
                      and (m := find(name, r"LootTable: (STUI_LootTable_Skinning\w+)"))}}
    out["materials"] = _materials(out, loot.data(), json.loads((trade_file or DATA_FILE.with_name("trade.json")).read_text(encoding="utf-8")))
    return out


def _materials(made: dict, tables: dict, trade: dict) -> dict:
    """Every thing a recipe needs that no recipe makes, and where the game's data says it comes from."""
    def items(table: str, seen: set | None = None, plain: bool = False) -> set:
        """What a table can give; `plain`: to a player without any stat of a perk or a better tool."""
        seen, out = seen if seen is not None else set(), set()
        node = tables["tables"].get(table)
        if node is None or table in seen:
            return out
        seen.add(table)
        for e in node.get("all", []) + node.get("one", []):
            if plain and (any(r["min"] > 0 for r in e.get("needs", ())) or not _times(e.get("count_mods"), {})
                          or not e["chance"] * _times(e.get("chance_mods"), {})):
                continue
            out |= {e["item"]} if "item" in e else items(e["table"], seen, plain) if "table" in e else set()
        return out

    def keys(cost) -> list:
        return cost[0] if isinstance(cost[0], list) else [cost[0]]

    makes = {r["item"] for r in trade["recipes"].values()}
    needed: dict = {}
    for name, r in trade["recipes"].items():
        for cost in r["costs"]:
            for key in keys(cost):
                needed[key] = needed.get(key, 0) + 1
    where: dict = {}

    def add(found: set, word: str) -> None:
        for key in found:
            where.setdefault(key, [])
            if word not in where[key]:
                where[key].append(word)

    add(items(made["tree"]["log_table"]) | items(made["tree"]["stump_table"]), "tree")
    for row in made["logs"].values():
        add(items(row["table"]) - items(made["tree"]["log_table"]), "special tree")
    for name, row in made["nodes"].items():
        add(items(row["table"]) if row["table"] else set(), f"rock (pickaxe tier {row['tier']})")
    add(set(made["digging"]["per_piece"]), "digging")
    for name, row in made["picks"].items():
        add(items(row["table"]), "plant" if row["plant"] else "picked up")
    for name, table in made["skinning"]["creatures"].items():
        add(items(table), "animal")
    for shop in trade.get("shops", {}).values():
        for group in shop.get("groups", ()):
            for table in group.get("tables", ()):
                add(items(table), "shop")
    for row in tables.get("containers", {}).values():
        add(items(row.get("table") or ""), "loot")
    used = set(made["tree"]["log_table"].split()) | {r["table"] for r in made["logs"].values()}
    add({k for t in tables["tables"] if t not in used and t.startswith(("LootTable_LootContainer", "LootTable_Shared", "LootTable_POI"))
         for k in items(t)}, "loot")
    add({k for t in tables["tables"] if t.startswith("LootTable_Skinning") for k in items(t) if "animal" not in where.get(k, ())},
        "a skinning table that no animal's recipe names")
    now = items(made["tree"]["log_table"], None, True) | {k for n in OURS["rocks"]["any"] for k in items(made["nodes"][n]["table"], None, True)}
    now |= {k for names in OURS["picks"].values() for n in names for k in items(made["picks"][n]["table"], None, True)}
    skins = {k for table in made["skinning"]["creatures"].values() for k in items(table, None, True)}
    out = {}
    for key in sorted(k for k in needed if k not in makes):
        frm = where.get(key) or (["fishing"] if key.startswith(("fish_", "meat_fish", "shark", "seaweed")) else
                                 ["sawmill or a felled tree, carried"] if key.startswith(("log", "lumber")) else [])
        out[key] = {"recipes": needed[key], "from": frm,
                    "here": "yes" if key in now else "by skinning" if key in skins else "no"}
    return out


if __name__ == "__main__":
    import sys
    if "--make" in sys.argv:
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        place = Path(__file__).resolve().parents[3] / "emulator_out" / "swarm4" / "game-side" / "reader" / "out"
        made = make(place)
        DATA_FILE.write_text(json.dumps(made, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"{DATA_FILE.name}: {len(made['trees'])} trees, {len(made['nodes'])} rocks, {len(made['picks'])} things to pick up, "
              f"{len(made['skinning']['creatures'])} animals, {len(made['materials'])} raw materials")
    else:
        print(__doc__)
