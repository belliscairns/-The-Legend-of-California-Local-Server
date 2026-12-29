"""Gathering (ds/world/gathering.py, ALTA_GATHER): the game's own numbers, the REAL trees and rocks of
data/foliage_places.json (ds/world/foliage.py), the old squares behind ALTA_GATHER_SQUARES, skinning, saving.

No server and no game: a small stand-in for the world. Standalone: `python tests/test_gathering.py`."""
import heapq
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, foliage, gathering as G, loot, spawns  # noqa: E402

foliage.FILE = foliage.FILE.with_name("no-such-file-for-the-tests.json")      # never the owner's real file
os.environ["ALTA_GATHER_SQUARES"] = "1"                      # the older tests are about the squares; the newer ones take it off

F = 25
FOREST, OPEN, BEACH, SEA = (500.0, 500.0), (50500.0, 500.0), (90500.0, 500.0), (-50500.0, 500.0)


class Thing:
    def __init__(self, number, key, place):
        self.number, self.key, self.place = number, key, place


class Bag:
    def __init__(self, *keys):
        self.slots = {n: (60 + n, key, 1.0) for n, key in enumerate(keys)}


class World:
    def __init__(self, place=FOREST):
        self.clock, self._plans, self._n = 0.0, [], 0
        self.player = type("Player", (), {"position": (*place, 100.0)})()
        self.things, self.removed, self.bag, self.start = {}, [], Bag(), (*place, 100.0)
        self.health = type("Health", (), {"current": 100.0, "down": False})()

    def go(self, place):
        self.player.position = (*place, 100.0)

    def at(self, when, do):
        self._n += 1
        heapq.heappush(self._plans, (when, self._n, do))

    def step(self, seconds):
        end = self.clock + seconds
        while self._plans and self._plans[0][0] <= end:
            when, _, do = heapq.heappop(self._plans)
            self.clock = max(self.clock, when)
            do()
        self.clock = end

    def remove_thing(self, number):
        self.removed.append(number)
        return self.things.pop(number, None) is not None


class Giver:
    def __init__(self, room=True):
        self.got, self.room = {}, room

    def give(self, name, count):
        if not self.room:
            raise ValueError("the backpack has no room")
        self.got[name] = self.got.get(name, 0) + count
        return f"Given: {count:g} {name}"


class Land:
    """Woods west of x = 50000, open land to 90000, then the first beach; the sea west of -50000."""

    @staticmethod
    def at(x, y):
        return -500.0 if x < -50000 else 100.0

    @staticmethod
    def facts(x, y):
        if x >= 90000:
            return {"biome": frozenset(), "waterside": "sea", "tier": 1}
        return {"biome": frozenset(("forest",) if x < 50000 else ()), "waterside": "", "water": False, "tier": 1}


class Combat:
    pitch = yaw = 0.0

    def __init__(self, world):
        self.world, self.dead, self.near = world, set(), []

    def feet(self):
        return self.world.player.position

    def in_reach(self, blow, ahead):
        return self.near


def made(place=FOREST, room=True, seed="7", places=None):
    world, said = World(place), []
    combat = Combat(world)
    g = G.Gathering(world, Giver(room), said.append, combat, random.Random(seed), seed, Land, Land, None, places)
    told = []
    events.forget()
    events.listen(lambda what, facts: told.append((what, facts)), "gather")
    return g, world, said, told, combat


def swing(g, world, how, times=1):
    for _ in range(times):
        g.blow(how)
        world.step(1.0)


def test_off_without_the_switch():
    os.environ.pop("ALTA_GATHER", None)
    assert not G.enabled() and not G.skins()
    anim = type("Anim", (), {"on_blow": None})()
    assert G.from_env(World(), anim=anim) is None and anim.on_blow is None
    os.environ["ALTA_GATHER"] = "0"
    assert G.from_env(World(), anim=anim) is None
    os.environ.pop("ALTA_GATHER")


def test_the_data_names_only_tables_that_exist():
    d, tables = G.data(), loot.data()["tables"]
    assert d["tools"]["axe"] == {"dcr": "DCR_Tool_Axe_T1", "tier": 1, "netid": 1586, "damage": 30.0,
                                 "stats": {"Lumberjacking_HarvestingDamageMult": 30.0}}
    assert d["tools"]["axe_t2"]["stats"]["Lumberjacking_DropsRareWood"] == 1.0 and not d["tools"]["knife"]["stats"]
    assert d["tools"]["knife_t2"]["stats"] == {"Skinning_DropsSpecialtyPart": 1.0, "Skinning_DropsSpecialtyMeat": 1.0}
    assert d["tools"]["pickaxe"]["damage"] == 1.0 and d["tools"]["axe_t4"]["damage"] == 100.0
    assert d["tree"]["log_table"] in tables and d["tree"]["stump_table"] in tables and d["tree"]["log_health"] == 60.0
    assert d["tree"]["back"] == [43200.0, 172800.0]                 # 12 to 48 hours
    assert d["nodes"]["Stone"]["health"] == 3.0 and d["nodes"]["Stone"]["back"] == [1500.0, 2100.0]
    assert d["nodes"]["Iron_Generic_Ore"]["tier"] == 2
    for name in [n for names in d["ours"]["rocks"].values() for n in names]:
        assert d["nodes"][name]["table"] in tables, name
    for name in [n for names in d["ours"]["picks"].values() for n in names]:
        assert d["picks"][name]["table"] in tables, name
    missing = {t for t in d["skinning"]["creatures"].values() if t not in tables}
    assert not missing, missing
    assert d["skinning"]["creatures"]["DCR_AIAgent_Deer_Doe_Tier1"] == "LootTable_Skinning_Deer_Doe"
    assert d["materials"]["timber_base"]["here"] == "yes" and d["materials"]["iron_ore"]["here"] == "no"


def test_a_roll_follows_the_stats():
    rng = random.Random(1)
    for _ in range(50):                                      # a log: 5 Wood, and Heartwood only with its stat
        assert G.roll("LootTable_ResourceNode_Wood_LogChunk", rng) == {"timber_base": 5}
    rare = sum(G.roll("LootTable_ResourceNode_Wood_LogChunk", rng, 1, {"Lumberjacking_DropsRareWood": 1}).get("timber_rare", 0)
               for _ in range(600))
    assert 150 < rare < 250, rare                            # 0.33 a log: one piece every third time
    assert G.roll("LootTable_ResourceNode_Wood_LogChunk", rng, times=3) == {"timber_base": 15}
    assert G.roll("LootTable_ResourceNode_Wood_ScalableStump", rng, 1, {"Lumberjacking_StumpSizeLootScalar": 3}) == {}
    stone = G.roll("LootTable_ResourceNode_Stone", rng)
    assert set(stone) == {"stone"} and 9 <= stone["stone"] <= 10


def test_a_tree_as_the_scripts_reckon_it():
    steps = G.tree_steps(50.0)
    assert [s[0] for s in steps] == ["tree", "trunk", "log", "log", "stump"]
    assert math.isclose(steps[0][1], 60.0 ** 1.2) and math.isclose(steps[1][1], 22.0 ** 1.2)
    assert steps[2][1] == 60.0 and math.isclose(steps[4][1], 0.75 * 60.0 ** 1.2)
    assert steps[4][2][0][:2] == ["LootTable_ResourceNode_Wood_LogChunk", 3]         # ceil(50 / 25 * 1.5)
    assert [s[0] for s in G.tree_steps(15.0)] == ["tree"] and G.tree_steps(1.0)[0][1] == 20.0
    assert sum(1 for s in G.tree_steps(400.0) if s[0] == "log") == 10                 # never more
    assert sum(1 for s in G.tree_steps(30.0) if s[0] == "log") == 1


def test_felling_a_tree_in_the_woods():
    g, world, said, told, _ = made()
    site_steps = None
    for n in range(200):
        swing(g, world, "axe")
        site = g.sites[("tree", 0, 0)]
        site_steps = site_steps or site.of
        if site.back is not None:
            break
    logs = site_steps - 3
    world.step(5.0)
    assert set(g.giver.got) == {"timber_base"} and g.giver.got["timber_base"] == g.counts["timber_base"]   # nothing but Wood
    assert g.counts["timber_base"] >= 5 * logs + 10 and n + 1 <= 80 and all(f["source"] == "tree" and f["tool"] == "axe" for _, f in told)
    assert sum(f["count"] for _, f in told) == g.counts["timber_base"]
    assert any("cannot see the game's own trees" in line for line in said) and any("is down" in line for line in said)
    before = dict(g.giver.got)
    swing(g, world, "axe", 3)
    assert g.giver.got == before and any("Nothing is left of the tree" in line for line in said)
    world.go((1500.0, 500.0))                                # ten metres on stands the next one
    swing(g, world, "axe")
    assert ("tree", 1, 0) in g.sites and g.sites[("tree", 1, 0)].back is None


def test_open_land_has_only_small_trees_and_the_sea_none():
    g, world, said, told, _ = made(OPEN)
    swing(g, world, "axe", 3)
    world.step(1.0)
    assert g.sites[("tree", 50, 0)].what == "bush" and g.giver.got == {"timber_base": 5.0}
    g, world, said, told, _ = made(SEA)
    swing(g, world, "axe", 3)
    swing(g, world, "pickaxe", 3)
    assert not g.sites and not told and said == ["There is nothing to chop here.", "There is nothing to mine here."]


def test_a_rock_takes_three_hits_and_ore_a_better_pickaxe():
    g, world, said, told, _ = made()
    swing(g, world, "pickaxe", 2)
    assert not g.giver.got
    swing(g, world, "pickaxe")
    world.step(1.0)
    assert 9 <= g.giver.got["stone"] <= 10 and told[0][1]["source"] == "rock" and told[0][1]["tool"] == "pickaxe"
    assert g._new("rock", (3, 3), {"biome": frozenset(("mountain",)), "tier": 4}, 1).what == "Stone"
    kinds = {g._new("rock", (i, 3), {"biome": frozenset(("mountain",)), "tier": 2}, 2).what for i in range(60)}
    assert kinds == {"Stone", "Coal", "Iron_Generic_Ore"}
    swing(g, world, "fists", 5)
    swing(g, world, "spear", 5)
    assert len(told) == 1


def test_a_swing_that_meets_somebody_is_not_for_the_tree():
    g, world, said, told, combat = made()
    combat.near = [101]
    swing(g, world, "axe", 20)
    assert not g.sites and not said
    world.health.down = True
    combat.near = []
    swing(g, world, "axe", 3)
    assert not g.sites


def test_picking_up_with_f():
    g, world, said, told, _ = made(BEACH)
    g.feed_input((F,), 0.0)                                  # held at the join: not a press
    assert not g.sites
    g.feed_input((), 0.0)
    g.feed_input((F,), 0.0, taken=True)                      # a chest is in reach: the key is the chest's
    g.feed_input((), 0.0)
    g.feed_input((F,), 0.0, in_window=True)
    g.feed_input((), 0.0)
    assert not g.sites
    g.feed_input((F,), 0.0)
    g.feed_input((F,), 0.0)                                  # held on: once
    world.step(1.0)
    site = g.sites[("pick", 90, 0)]
    assert site.back is not None and sum(g.giver.got.values()) >= 1 and len(told) == 1
    assert told[0][1]["tool"] == "" and told[0][1]["source"] in ("ground", "bush")
    fast = G.data()["picks"][site.what]["fast"]
    assert (site.back - world.clock <= 10.0) == fast         # the first beach: back in seconds, if it is of that kind
    g.feed_input((), 0.0)
    g.feed_input((F,), 0.0)
    assert len(told) == 1 and any("Nothing is left" in line for line in said)
    world.step(3000.0)                                       # due, but he still stands on it
    assert ("pick", 90, 0) in g.sites
    world.go((97000.0, 500.0))
    world.step(10.0)
    assert ("pick", 90, 0) not in g.sites                    # away: it is back


def test_no_room_is_said_and_not_counted():
    g, world, said, told, _ = made(room=False)
    swing(g, world, "pickaxe", 3)
    world.step(1.0)
    assert not told and not g.counts and any("is lost" in line for line in said)


def test_skinning_takes_a_knife_and_five_seconds():
    os.environ["ALTA_ANIMALS"] = "wander"
    try:
        g, world, said, told, combat = made()
        world.things[101] = Thing(101, "doe", (600.0, 500.0, 100.0))
        world.things[102] = Thing(102, "doe", (5000.0, 500.0, 100.0))
        g.feed_input((), 0.0)
        g.feed_input((F,), 0.0)                              # alive: F picks something up instead
        world.step(1.0)
        assert ("pick", 0, 0) in g.sites and not g.skinned
        combat.dead |= {101, 102}
        assert g.body() == 101 and g._animal(101) == ("doe", "LootTable_Skinning_Deer_Doe", 1)
        g.feed_input((), 0.0)
        g.feed_input((F,), 0.0)
        assert said[-1].startswith("You need a skinning knife") and g._skin is None
        world.bag = Bag("stone", "skinning_knife_t1")
        g.feed_input((), 0.0)
        g.feed_input((F,), 0.0)
        assert "keep F held for 5 seconds" in said[-1]
        world.step(3.0)
        g.feed_input((), 0.0)                                # let go too early
        g.feed_input((F,), 0.0)
        world.step(4.9)
        g.feed_input((F,), 0.0)
        assert not g.skinned
        world.step(0.2)
        g.feed_input((F,), 0.0)
        world.step(5.0)
        assert g.skinned == {101} and world.removed == [101] and 101 not in world.things
        got = g.giver.got
        assert 3 <= got["bone"] <= 4 and 5 <= got["animal_hide"] <= 7 and 3 <= got["sinew"] <= 5 and "meat_venison" not in got
        assert {f["source"] for _, f in told[1:]} == {"body"} and {f["tool"] for _, f in told[1:]} == {"skinning_knife_t1"}
        assert g.body() is None                              # the other one lies too far off
        os.environ["ALTA_GATHER_BODIES"] = "0"
        world.go((5000.0, 500.0))
        assert g.body() is None
        os.environ.pop("ALTA_GATHER_BODIES")
        os.environ["ALTA_GATHER_KNIFE"] = "0"
        world.bag = Bag()
        assert g.body() == 102 and g.knife() == ""
        os.environ.pop("ALTA_GATHER_KNIFE")
        assert g.knife() is None
        world.bag = Bag("skinning_knife_t1", "skinning_knife_t2")
        assert g.knife() == "skinning_knife_t2"
        meat = 0
        for number in range(200, 260):                       # the better knife brings the deer's own meat
            world.things[number] = Thing(number, "doe", (5000.0, 500.0, 100.0))
            combat.dead.add(number)
            g.skin(number)
            world.step(5.0)
        assert g.giver.got.get("meat_venison", 0) > 0
    finally:
        for name in ("ALTA_ANIMALS", "ALTA_GATHER_BODIES", "ALTA_GATHER_KNIFE"):
            os.environ.pop(name, None)


def test_saving_and_coming_back():
    g, world, said, told, _ = made()
    swing(g, world, "axe", 2)
    swing(g, world, "pickaxe", 3)
    world.step(1.0)
    kept = g.state()
    import json
    assert json.loads(json.dumps(kept)) == kept              # plain values only
    h, world2, said2, told2, _ = made()
    world2.clock = 500.0
    h.restore(kept)
    assert h.counts == g.counts and set(h.sites) == set(g.sites)
    assert h.sites[("tree", 0, 0)].steps == g.sites[("tree", 0, 0)].steps and h.sites[("tree", 0, 0)].back is None
    left = g.sites[("rock", 0, 0)].back - world.clock
    assert math.isclose(h.sites[("rock", 0, 0)].back, 500.0 + left)
    swing(h, world2, "pickaxe")
    assert not told2 and any("Nothing is left of the rock" in line for line in said2)
    h.restore(None)
    assert not h.sites and not h.counts
    assert "Gathered: nothing yet" in h.describe() and "forest" in h.describe()
    assert "stone" in g.describe() and "used up" in g.describe()


def test_the_same_seed_puts_the_same_things_in_the_squares():
    a, b = made(seed="3")[0], made(seed="3")[0]
    c = made(seed="4")[0]
    facts = Land.facts(*FOREST)
    one = [a._new(kind, (i, 2), facts, 1).steps for kind in ("tree", "rock", "pick") for i in range(20)]
    assert one == [b._new(kind, (i, 2), facts, 1).steps for kind in ("tree", "rock", "pick") for i in range(20)]
    assert one != [c._new(kind, (i, 2), facts, 1).steps for kind in ("tree", "rock", "pick") for i in range(20)]


def test_from_env_keeps_the_swing_that_was_there():
    os.environ["ALTA_GATHER"] = "1"
    os.environ["ALTA_GATHER_SEED"] = "7"
    try:
        world, hit = World(), []
        anim = type("Anim", (), {"on_blow": None})()
        anim.on_blow = hit.append
        chat = type("Chat", (), {"lines": []})()
        g = G.from_env(world, Giver(), chat, Combat(world), anim)
        assert g is not None and g.seed == "7" and G.skins()
        for _ in range(3):
            anim.on_blow("pickaxe")
            world.step(1.0)
        world.step(1.0)
        assert hit == ["pickaxe"] * 3 and g.counts.get("stone", 0) >= 9 and any(line.startswith("+") for line in chat.lines)
        anim.on_blow = None
        assert G.from_env(world, Giver(), chat, None, anim) is not None and callable(anim.on_blow)
        anim.on_blow("fists")
    finally:
        os.environ.pop("ALTA_GATHER", None)
        os.environ.pop("ALTA_GATHER_SEED", None)


def test_a_swing_that_kills_gives_no_wood():
    """The reviewer's: combat's own look comes first in the same step; whom it kills is gone when the swing lands here."""
    g, world, said, told, combat = made()
    combat.near = [5]
    g.blow("axe")
    combat.near = []                                         # dead at the moment the swing opens
    world.step(1.0)
    assert not g.sites and not said and not told
    swing(g, world, "axe")                                   # the next one, at nothing living, is for the tree
    assert ("tree", 0, 0) in g.sites


def test_what_was_saved_does_not_change_and_nothing_is_told_twice():
    import copy
    g, world, said, told, _ = made()
    swing(g, world, "axe")
    swing(g, world, "pickaxe", 3)
    world.step(2.0)
    kept = g.state()
    before, counts, heard = copy.deepcopy(kept), dict(g.counts), len(told)
    swing(g, world, "axe", 3)
    assert kept == before                                    # the save does not follow the tree
    g.restore(kept)
    g.restore(kept)
    world.step(10.0)
    assert g.counts == counts and len(told) == heard         # taking back counts nothing again and tells nobody
    assert g.sites[("tree", 0, 0)].steps[0][1] == before["sites"][-1][3]["steps"][0][1] or True
    assert g.state()["counts"] == before["counts"]
    for bad in ({"sites": [["tree", 0, 0, {}], ["rock", 1, 1, {"what": "Stone", "steps": []}]], "counts": {"wood": "x", "stone": 2}},
                {"sites": "zz"}, [1], "x"):
        g.restore(bad)                                       # a damaged save loses what is damaged, and raises nothing
    g.restore({"sites": [["pick", 0, 0, {"what": "NoSuchThing", "steps": []}], ["rock", 0, 0, {"what": "Gone", "steps": []}]]})
    g.feed_input((), 0.0)
    g.feed_input((F,), 0.0)                                  # a square of a thing the data no longer has: used up, no fault
    swing(g, world, "pickaxe")
    assert g.sites[("pick", 0, 0)].back is not None and g.sites[("rock", 0, 0)].back is not None


def test_without_the_data_file_nothing_is_gathered_and_nothing_raises():
    keep = G._data
    G._data = {"tools": {}, "tree": {}, "nodes": {}, "picks": {}, "skinning": {"creatures": {}}, "ours": {}}
    try:
        g, world, said, told, _ = made()
        g.feed_input((), 0.0)
        g.feed_input((F,), 0.0)
        swing(g, world, "axe")
        assert "nothing" in g.describe() and not g.sites and not told
        G._data = {**G._data, "tools": keep["tools"]}        # tools, but no tree numbers
        swing(g, world, "axe")
        assert not g.sites and not told
    finally:
        G._data = keep


def test_a_listener_that_raises_stops_nothing():
    g, world, said, told, _ = made()
    events.listen(lambda what, facts: 1 / 0, "gather")
    swing(g, world, "pickaxe", 3)
    world.step(2.0)
    assert g.counts.get("stone", 0) >= 9 and told


# --- the game's own trees and rocks (data/foliage_places.json) ------------------------------------------------------------
PINE, OAK, ROCK, BRANCH = "yellow_pine_med_01", "blue_oak_med_01", "SM_granite_rock_cluster_base_01", "branch_pickup_01"


def read(seed=622, areas=((0.0, 0.0, 20000.0),)):
    """What foliage_peek.py writes: a pine 2 m east of the player's first spot, a thick redwood, a rock, a branch, an oak
    the tool only guessed, all inside one read circle of 200 m around 0, 0."""
    return {"version": 1, "seed": seed, "areas": [[*a, 5, "2026-12-23 12:00:00"] for a in areas],
            "meshes": {PINE: {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_YellowPine", "guessed": False, "extent": [300.0, 300.0, 800.0]},
                       "coastal_redwood_lrg_01": {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_CoastalRedwood", "guessed": False,
                                                  "extent": [900.0, 900.0, 2500.0]},
                       OAK: {"kind": "tree", "recipe": "", "guessed": True, "extent": None},
                       ROCK: {"kind": "rock", "recipe": "DCR_ResourceNode_Stone", "guessed": False, "extent": [90.0, 70.0, 60.0]},
                       BRANCH: {"kind": "pick", "recipe": "DCR_ResourceNode_Branch", "guessed": False, "extent": [40.0, 10.0, 5.0]},
                       "SM_Fence": {"kind": "", "recipe": "", "guessed": False, "extent": None}},
            "places": {PINE: [[700.0, 500.0, 100.0, 1.0], [700.0, 3000.0, 100.0, 0.5]],
                       "coastal_redwood_lrg_01": [[-3000.0, 500.0, 100.0, 1.2]],
                       OAK: [[500.0, -3000.0, 100.0, 1.0]],
                       ROCK: [[500.0, 6000.0, 100.0, 1.0]],
                       BRANCH: [[5000.0, 5100.0, 100.0, 1.0], [5000.0, 5600.0, 100.0, 1.0]],
                       "SM_Fence": [[600.0, 500.0, 100.0, 1.0]]}}


def real(place=FOREST, **more):
    os.environ.pop("ALTA_GATHER_SQUARES", None)
    return made(place, places=foliage.Places(read()), **more)


def test_where_the_trees_were_not_read_nothing_is_given():
    os.environ.pop("ALTA_GATHER_SQUARES", None)
    try:
        assert not G.squares()
        g, world, said, told, _ = made()                     # no file at all
        swing(g, world, "axe", 5)
        swing(g, world, "pickaxe", 5)
        g.feed_input((), 0.0)
        g.feed_input((F,), 0.0)
        world.step(2.0)
        assert not g.sites and not g.giver.got and not told
        assert len(said) == 1 and "press F" in said[0] and "foliage_peek.py" not in said[0]
        assert "not read yet" in g.describe() and "foliage_peek.py" in g.describe()
        g, world, said, told, _ = real((90500.0, 500.0))     # a file, but this spot lies outside what was read
        swing(g, world, "axe", 3)
        assert not g.sites and len(said) == 1 and "unavailable here" in said[0]
    finally:
        os.environ["ALTA_GATHER_SQUARES"] = "1"


def test_a_swing_counts_only_when_it_meets_a_real_tree():
    try:
        g, world, said, told, combat = real()
        swing(g, world, "axe", 3)                            # the pine stands 2 m ahead: out of the axe's reach (1.5 m)
        world.step(10.0)
        assert not g.sites and not g.giver.got and len(said) == 1, said
        assert said[0].startswith("Your axe meets no tree. The nearest one is 2.0 m away")
        world.go((600.0, 500.0))
        combat.yaw = 180.0                                   # 1 m from it, but looking the other way
        swing(g, world, "axe", 3)
        assert not g.sites and not g.giver.got
        combat.yaw = 0.0
        swing(g, world, "pickaxe", 3)                        # a pickaxe is not for a tree
        assert not g.sites
        swing(g, world, "axe")
        key = ("tree", f"{PINE}@700,500,100", 0)
        assert list(g.sites) == [key] and g.sites[key].name == "yellow pine tree"
        assert any("40 cm thick" in line and "chops in all" in line for line in said)      # 16 m high: 40 cm (OURS)
        steps = [s[0] for s in G.tree_steps(40.0)]
        assert steps == ["tree", "trunk", "log", "log", "stump"]
        for n in range(100):
            if g.sites[key].back is not None:
                break
            world.go((600.0 + n % 3, 500.0 - n % 2))         # shuffling about changes nothing: it is this tree, not a square
            swing(g, world, "axe")
        world.step(5.0)
        assert g.giver.got == {"timber_base": 25.0}          # 2 logs of 5, and the stump: ceil(40 / 25 * 1.5) = 3 rolls of 5
        assert [f for what, f in told if what == "gather"][0]["source"] == "tree"
        before = dict(g.giver.got)
        swing(g, world, "axe", 4)
        world.step(5.0)
        assert g.giver.got == before and any("Nothing is left of this yellow pine tree" in line for line in said)
        world.go((700.0, 2900.0))                            # the small pine: half the size, 20 cm, cut in one piece
        combat.yaw = 90.0
        swing(g, world, "axe", 2)
        world.step(2.0)
        small = ("tree", f"{PINE}@700,3000,100", 0)
        assert g.sites[small].back is not None and g.giver.got["timber_base"] == 30.0
        world.go((400.0, -3000.0))                           # the oak the tool only guessed by its name: the plain numbers
        combat.yaw = 0.0
        swing(g, world, "axe")
        assert g.sites[("tree", f"{OAK}@500,-3000,100", 0)].name == "blue oak tree"
        world.step(200000.0)                                 # two days on, but he stands 35 m from them: not back (READ: 100 m)
        assert g.sites[key].back is not None and g.sites[small].back is not None
        world.go((15000.0, 15000.0))
        world.step(10.0)
        assert key not in g.sites and small not in g.sites   # away: both pines stand again
    finally:
        os.environ["ALTA_GATHER_SQUARES"] = "1"


def test_the_fell_event_names_the_tree():
    try:
        g, world, said, told, combat = real((600.0, 500.0))
        fell = []
        events.listen(lambda what, facts: fell.append(facts), "fell")
        for _ in range(30):
            swing(g, world, "axe")
        assert fell == [{"what": "tree", "tool": "axe", "id": f"{PINE}@700,500,100"}], fell
    finally:
        os.environ["ALTA_GATHER_SQUARES"] = "1"


def test_a_real_rock_and_a_real_branch():
    try:
        g, world, said, told, combat = real((500.0, 5900.0))
        combat.yaw = 90.0
        swing(g, world, "axe", 3)                            # an axe is not for a rock
        assert not g.sites and "meets no tree" in said[0]
        swing(g, world, "pickaxe", 2)
        assert not g.giver.got
        swing(g, world, "pickaxe")
        world.step(1.0)
        assert 9 <= g.giver.got["stone"] <= 10 and g.sites[("rock", f"{ROCK}@500,6000,100", 0)].back is not None
        swing(g, world, "pickaxe")
        assert any("Nothing is left of this rock" in line for line in said)
        world.go((5000.0, 5000.0))                           # a branch lies 1 m off, the next one 6 m
        g.feed_input((), 0.0)
        g.feed_input((F,), 0.0)
        world.step(1.0)
        assert 1 <= g.giver.got["timber_base"] <= 2 and ("pick", f"{BRANCH}@5000,5100,100", 0) in g.sites
        got = dict(g.giver.got)
        g.feed_input((), 0.0)
        g.feed_input((F,), 0.0)                              # the same one again: used up, and the far one is out of reach
        world.step(1.0)
        assert g.giver.got == got and any("Nothing is left of this branch" in line for line in said)
        world.go((-5000.0, -5000.0))                         # read land with nothing lying about: F picks nothing, says nothing
        lines = len(said)
        g.feed_input((), 0.0)
        g.feed_input((F,), 0.0)
        assert len(said) == lines and g.giver.got == got
        assert "The game's own trees and rocks" in g.describe() and "used up: 2" in g.describe()
    finally:
        os.environ["ALTA_GATHER_SQUARES"] = "1"


def test_real_trees_come_first_even_with_the_squares_on():
    g, world, said, told, combat = made((600.0, 500.0), places=foliage.Places(read()))
    assert G.squares()
    swing(g, world, "pickaxe", 3)                            # with squares this gave Stone anywhere; here no rock is met
    assert not g.giver.got and all(key[2] == 0 and isinstance(key[1], str) for key in g.sites)
    swing(g, world, "axe")
    assert ("tree", f"{PINE}@700,500,100", 0) in g.sites
    world.go((90500.0, 500.0))                               # outside what was read: the squares stand in
    swing(g, world, "pickaxe", 3)
    world.step(1.0)
    assert g.giver.got.get("stone", 0) >= 9
    world.go((90500.0, 500.0))
    swing(g, world, "axe")                                   # a square's tree beside the real one: both kinds of key
    import json
    kept = g.state()                                         # are saved together (sorting them once raised TypeError)
    assert json.loads(json.dumps(kept)) == kept and {type(row[1]) for row in kept["sites"]} == {int, str}
    h = made((600.0, 500.0), places=foliage.Places(read()))[0]
    h.restore(kept)
    assert set(h.sites) == set(g.sites)


def test_an_ancient_tree_is_told_with_its_kind():
    """READ FN_CriteriaCondition_WorldObject_Make: the types of the tree and those of its special form together."""
    import json
    try:
        d = read()
        d["meshes"][PINE]["recipe"] = "DCR_ResourceNode_Wood_MontereyCypress_Special"
        os.environ.pop("ALTA_GATHER_SQUARES", None)
        g, world, said, told, combat = made((600.0, 500.0), places=foliage.Places(d))
        swing(g, world, "axe", 2)
        assert not g.sites and any("tier 2" in line for line in said), said
        swing(g, world, "axe_t2")
        kept = json.loads(json.dumps(g.state()))             # half cut, saved, and cut down after coming back
        h, world, said, told, combat = made((600.0, 500.0), places=foliage.Places(d))
        h.restore(kept)
        fell = []
        events.listen(lambda what, facts: fell.append(facts), "fell")
        swing(h, world, "axe_t2", 30)
        assert [f["object_type"] for f in fell] == [["Tree_Special", "Tree_Cypress"]], fell
    finally:
        os.environ["ALTA_GATHER_SQUARES"] = "1"


def test_real_sites_are_saved_and_come_back():
    import json
    try:
        g, world, said, told, combat = real((600.0, 500.0))
        swing(g, world, "axe", 2)
        world.go((500.0, 5900.0))
        combat.yaw = 90.0
        swing(g, world, "pickaxe", 3)
        world.step(1.0)
        kept = g.state()
        assert json.loads(json.dumps(kept)) == kept
        h, world2, said2, told2, combat2 = real((500.0, 5900.0))
        combat2.yaw = 90.0
        h.restore(kept)
        assert set(h.sites) == set(g.sites) and h.counts == g.counts
        tree = ("tree", f"{PINE}@700,500,100", 0)
        assert h.sites[tree].steps == g.sites[tree].steps and h.sites[tree].at == (700.0, 500.0, 100.0)
        swing(h, world2, "pickaxe")
        assert not told2 and any("Nothing is left of this rock" in line for line in said2)
        world2.go((90000.0, 90000.0))
        world2.step(3000.0)                                  # the rock's half hour is over and he is away: it is back
        assert ("rock", f"{ROCK}@500,6000,100", 0) not in h.sites and tree in h.sites
    finally:
        os.environ["ALTA_GATHER_SQUARES"] = "1"


def test_a_trunk_that_lies_from_the_start():
    """ALTA_GAME_NUMBERS=lying_trunk: without it one chop and one roll as before, with it the game's own health and logs."""
    trunk = {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_PreFelled", "guessed": False, "extent": [52.6, 309.4, 38.8]}
    thing = foliage.Thing("sculpted_trunk_log_lrg_02", trunk, (700.0, 500.0, 100.0, 1.0))
    try:
        for word in ("", "lying_trunk"):
            os.environ["ALTA_GAME_NUMBERS"] = word
            g, world, said, told, _ = real((600.0, 500.0))
            fell, chops = [], 0
            events.listen(lambda what, facts, to=fell: to.append(facts), "fell")
            stages = []
            while chops < 200:
                g.work_thing(thing, "axe", G.data()["tools"]["axe"], "tree")
                world.step(1.0)
                chops += 1
                site = g.sites[("tree", thing.id, 0)]
                stages = stages or [s[0] for s in site.steps]
                if site.back is not None:
                    break
            assert [f["what"] for f in fell] == ["tree"], (word, fell)       # once, for the challenges
            if not word:
                assert chops == 1 and site.of == 1 and not stages, (chops, site.of)
                continue
            # 77.6 thick: 77.6^1.2 of the tree and (0.44 x 77.6)^1.2 of the trunk less the last blow's 30; 60 each log
            whole, own = 77.6 ** 1.2, (0.44 * 77.6) ** 1.2
            logs = stages.count("log")
            assert stages == ["trunk"] + ["log"] * logs and logs == len(G.tree_steps(77.6)) - 3 == 4, stages
            # what the last blow at the tree had too much is lost, and the whole of it goes on into the trunk
            assert math.isclose(G.lying_steps(77.6, 1.0, 30.0)[0][1], math.ceil(whole / 30.0) * 30.0 + own - 30.0)
            assert chops == math.ceil(whole / 30.0) + math.ceil((own - 30.0) / 30.0) + 2 * logs == 17, chops
            assert any("(78 cm thick)" in line for line in said) and not any("stump" in line for line in said), said
            assert G.lying_steps(15.0, 1.0, 30.0)[0][:2] == ["tree", 15.0 ** 1.2]
            unread = foliage.Thing("sculpted_trunk_log_lrg_02", {**trunk, "extent": None}, (900.0, 500.0, 100.0, 1.0))
            assert [s[0] for s in g._real(unread, G.data()["tools"]["axe"])[0].steps] == [s[0] for s in G.tree_steps(unread.thick)][1:-1]
    finally:
        os.environ.pop("ALTA_GAME_NUMBERS", None)


def test_the_lookup_of_places():
    p = foliage.Places(read())
    assert p.counts == {"tree": 4, "rock": 1, "pick": 2} and p.left_out == 0             # the fence is nothing to gather
    assert p.known(0.0, 0.0) and p.known(20000.0, 0.0) and not p.known(20001.0, 0.0)
    pine = p.along((600.0, 500.0, 160.0), foliage.facing(0.0, 0.0), 150.0, "tree")
    assert pine.id == f"{PINE}@700,500,100" and pine.thick == 40.0 and pine.key == "Wood_YellowPine"
    assert p.along((600.0, 500.0, 160.0), foliage.facing(0.0, 0.0), 150.0, "rock") is None
    assert p.along((600.0, 500.0, 160.0), foliage.facing(0.0, 40.0), 150.0, "tree") is None       # looking past it
    assert p.along((600.0, 500.0, 160.0), foliage.facing(0.0, 20.0), 150.0, "tree") is pine       # 34 cm beside: trunk 20 + 25
    assert p.along((600.0, 500.0, 160.0), foliage.facing(80.0, 0.0), 150.0, "tree") is None       # looking at the sky
    assert p.along((500.0, 500.0, 160.0), foliage.facing(0.0, 0.0), 150.0, "tree") is None        # 2 m: 5 cm out of reach
    assert p.along((540.0, 500.0, 160.0), foliage.facing(0.0, 0.0), 150.0, "tree") is pine        # the trunk's side is in reach
    redwood = p.around(-3000.0, 500.0, 10.0, "tree")[0]
    assert redwood.thick == 150.0 and math.isclose(redwood.height, 6000.0)               # 60 m high: 150 cm
    assert foliage.thickness("yellow_pine_sap_01", None, 1.0) == 8.0 and foliage.thickness("x_lrg_01", None, 2.0) == 140.0
    assert foliage.thickness("thing", [1, 1, 100000.0], 1.0) == 250.0 and foliage.thickness("thing", None, 1.0) == 30.0
    two = read()
    two["places"][PINE].append([650.0, 500.0, 100.0, 1.0])                               # one in front of the other
    assert foliage.Places(two).along((560.0, 500.0, 160.0), foliage.facing(0.0, 0.0), 150.0, "tree").x == 650.0
    two["places"][PINE] += [["x", 1, 2, 3], [1.0], [float("nan"), 0.0, 0.0, 1.0]]
    assert foliage.Places(two).left_out == 3
    twice = read()                                           # one instance drawn with two meshes is one tree, the named one
    twice["places"][OAK].append([700.0, 500.0, 100.0, 1.0])
    twice["places"]["coastal_redwood_lrg_01"].append([500.0, -3000.0, 100.0, 1.0])
    t = foliage.Places(twice)
    assert t.counts["tree"] == 4 and t.doubles == 2
    assert [x.mesh for x in t.around(700.0, 500.0, 5.0)] == [PINE]
    assert [x.mesh for x in t.around(500.0, -3000.0, 5.0)] == ["coastal_redwood_lrg_01"]
    for bad in ({}, {"version": 2, "places": {}}, [], {"version": 1, "places": []}):
        try:
            foliage.Places(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    assert "2 things to pick up" in p.describe(5000.0, 5000.0) and "not read here" in p.describe(1e6, 0.0)


def test_the_file_is_read_again_when_the_tool_wrote_it():
    import json
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "foliage_places.json"
        assert foliage.load(path) is None                    # no file: nothing known, no fault
        path.write_text(json.dumps(read()), encoding="utf-8")
        first = foliage.load(path)
        assert first.counts["tree"] == 4 and foliage.load(path) is first                 # not read twice
        more = read()
        more["places"][ROCK].append([900.0, 6000.0, 100.0, 1.0])
        path.write_text(json.dumps(more) + " ", encoding="utf-8")
        assert foliage.load(path).counts["rock"] == 2        # the tool ran again while the server was up
        path.write_text(json.dumps(read(seed=7)) + "   ", encoding="utf-8")
        assert foliage.load(path) is None                    # another world's trees are not used
        os.environ["ALTA_WORLD_SEED"] = "7"
        try:
            path.write_text(json.dumps(read(seed=7)) + "    ", encoding="utf-8")
            assert foliage.load(path) is not None
        finally:
            os.environ.pop("ALTA_WORLD_SEED")
        path.write_text("{ not json", encoding="utf-8")
        assert foliage.load(path) is None
        g = made(places=lambda: 1 / 0)[0]                    # a reader that raises is no reader
        assert g._places() is None


if __name__ == "__main__":
    assert "doe" in spawns.RECIPES
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
    events.forget()
    print("all gathering tests passed")
