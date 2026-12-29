"""Chests, dropped things and what is in them (ds/world/loot.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_loot.py"""
import collections
import logging
import math
import os
import random
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter  # noqa: E402
from ds.world import inventory as inv, loot as L, producer as P, script_state, sim, spawns as S  # noqa: E402
from ds.world.sim import Simulation  # noqa: E402
from tests.test_looks import Asker, read_handle  # noqa: E402

START = S.COAST_SPAWN
SMALL = "LootTable_LootContainer_Chest_Small"


def with_env(do, **env):
    before = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        return do()
    finally:
        for k, v in before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


class Giver:
    """The part of give.Giver that is used here. `room`: how many kinds of things still fit."""
    def __init__(self, room=99):
        self.room, self.given = room, {}

    def give(self, key, count):
        if self.room <= 0:
            raise ValueError("the backpack has no room")
        self.room -= 1
        self.given[key] = self.given.get(key, 0) + count


def world_at_start():
    world = Simulation()
    world.start = START
    world.player = SimpleNamespace(position=START)
    return world


def new_loot(giver=None, seed=1, **more):
    said = []
    loot = L.Loot(world_at_start(), giver, said.append, random.Random(seed), **more)
    return loot, said


def step(world, seconds):
    for _ in range(round(seconds * 10)):
        world.step(0.1)


# --- tables ---
def test_rolls_are_seeded_and_of_things_that_exist():
    assert L.roll(SMALL, random.Random(5)) == L.roll(SMALL, random.Random(5))
    from_chests = set()
    for kind, row in L.boxes().items():
        for seed in range(60):
            for tier in (1, 5):
                got = L.roll(row["table"], random.Random(seed), tier)
                assert all(isinstance(n, int) and n > 0 for n in got.values()), (kind, got)
                from_chests |= set(got)
    assert len(from_chests) > 100
    unknown = sorted(k for k in from_chests if k not in inv.ITEMS)
    print("   ", len(from_chests), "different things came out;", len(unknown), "are not in inventory.ITEMS")


def test_chances():
    """The small chest (READ from its table): 20, 3 and 10 percent beside one of two that weigh 3 and 1.5."""
    n, rng, gold = 4000, random.Random(3), 0
    for _ in range(n):
        got = L.roll(SMALL, rng)
        assert got
        gold += 6 <= got.get("coins_gold", 0)
    assert abs(gold / n - 2 / 3) < .06, gold / n


def test_rules_of_a_table():
    before, L._data = L.data(), {"tables": {
        "top": {"all": [{"chance": 100, "min": 2, "max": 2, "table": "sub"}, {"chance": 0, "min": 1, "max": 1, "item": "never"},
                        {"chance": 100, "min": 3, "max": 3, "table": "one", "scales": True},
                        {"chance": 100, "min": 1, "max": 1, "item": "high", "tier": [[">=", 3]]},
                        {"chance": 100, "min": 1, "max": 1, "item": "pvp",
                         "needs": [{"stats": ["PvP_Active"], "how": "Largest", "min": 1, "max": 1}]},
                        {"chance": 100, "min": 1, "max": 1, "item": "peace",
                         "not": [{"stats": ["PvP_Active"], "min": 1, "max": 1}]}]},
        "sub": {"one": [{"chance": 1, "min": 1, "max": 1, "item": "a"}, {"chance": 1, "min": 1, "max": 1, "item": "b"}]},
        "one": {"one": [{"chance": 7, "min": 2, "max": 2, "item": "c"}]},
        "loop": {"all": [{"chance": 100, "min": 1, "max": 1, "table": "loop"}]}}}
    try:
        seen = collections.Counter()
        for seed in range(200):
            got = L.roll("top", random.Random(seed))
            assert got.pop("c") == 6 and got.pop("peace") == 1 and got.get("a", 0) + got.get("b", 0) == 2 == sum(got.values())
            seen.update(got)
        assert 140 < seen["a"] < 260
        got = L.roll("top", random.Random(1), 3, {"PvP_Active": 1})
        assert got["high"] == got["pvp"] == 1 and "peace" not in got
        for wrong, error in (("loop", ValueError), ("not there", KeyError)):
            try:
                L.roll(wrong, random.Random(1))
                raise AssertionError(wrong)
            except error:
                pass
    finally:
        L._data = before


# --- what goes to the game ---
def read_scope(state, script):
    """The client's walk over the variables of one instance: {member: value}; a struct with its mesh as (type, NetId)."""
    w = BitWriter()
    P.write_variable_scope(w, state["var_type"], state["var_members"], values=script_state.fitting_values(state, script))
    r = BitReader(w.to_bytes(), w.num_bits)
    q, out = Asker(r), {}

    assert r.read_bit() and q.ask() and q.ask() and q.ask() and q.ask()
    assert r.read_bits(32) == P.TAG_DSTC and [r.read_bit() for _ in range(3)] == [1, 1, 1]      # the script's own type store
    wide = r.read_bit()
    assert not (wide and r.read_bit()) and not r.read_bit() and r.read_bits(16 if wide else 8) == state["var_type"]
    for i in range(state["var_members"]):
        if not q.ask():
            continue
        value = state["var_values"][i]
        if isinstance(value, bool):
            assert r.read_bits(32) == P.TAG_PRIM
            out[i] = bool(r.read_bit())
        elif isinstance(value, P.NodeHandle):
            out[i] = read_handle(r, q)
        else:                                            # a struct of the game's type store 1 with a mesh as member 0
            assert q.ask() and q.ask() and r.read_bits(32) == P.TAG_DSTC
            assert [r.read_bit() for _ in range(3)] == [0, 0, 1]
            wide = r.read_bit()
            assert not (wide and r.read_bit()) and not r.read_bit()
            type_id = r.read_bits(16 if wide else 8)
            assert q.ask() and q.ask() and r.read_bits(32) == P.TAG_DSAS
            out[i] = (type_id, P.read_netid(r))
            assert not any(q.ask() for _ in range(value.members - 1))
    assert q.ask() and r._pos == w.num_bits, (r._pos, w.num_bits)
    return out


def test_a_chest_and_a_sack_on_the_wire():
    sim.load_adic(sim.DEFAULT_ADIC_PATH) if not sim.ADIC_RECORDS else None
    chest = L.box_spawn(L.boxes()["chest_small"], START)
    sack = L.bag_spawn(START)
    want = {"chest": (chest, [456, 468], 0, {1: (225, 834), 3: (100, 2, 20)}),
            "sack": (sack, [402, 36], 0x400000000, {1: (672, 3804), 15: (100, 2, 52), 36: True})}
    for name, (spawn, scripts, branch, values) in want.items():
        assert spawn.ds["mode"] == 0 and [i["script"] for i in spawn.ds["instances"]] == scripts, name
        assert spawn.ds["guid_count"] > spawn.ds["guid_index"] >= 0
        part = S.with_links(spawn.ds["instances"], 100)[1]
        assert part["state"]["branch_value"] == branch and read_scope(part["state"], scripts[1]) == values, name
        P.try_out([S.build_entity(spawn, 100)])
    # the numbers above are those of the game's own meshes
    for netid, path in ((834, L.boxes()["chest_small"]["mesh"]),
                        (3804, "/Game/Alta/Gameplay/WorldObjects/DeathBag/SM_Gameplay_DeathBagGround_B.SM_Gameplay_DeathBagGround_B")):
        assert sim.ADIC_RECORDS[netid] == P.ds_asset_id(path), path


def test_every_box_and_both_ways_to_draw_a_sack():
    world = world_at_start()
    for kind, row in L.boxes().items():
        P.try_out([S.build_entity(L.box_spawn(row, START), 100)])
    sack = with_env(lambda: L.bag_spawn(START), ALTA_LOOT_DRAW="468")
    assert [i["script"] for i in sack.ds["instances"]] == [456, 468] and world is not None
    assert len(L.boxes()) == 23, sorted(L.boxes())


# --- in the world ---
def test_open_a_chest():
    giver = Giver()
    loot, said = new_loot(giver)
    world = loot.world
    assert loot.place("1", START) == 1
    (number, box), = loot.boxes.items()
    assert math.dist(world.things[number].place, (START[0] + 450, START[1], START[2])) < 15
    loot.feed_input([], 0.0)
    loot.feed_input([25], 0.0)                           # too far away: 4.5 m
    assert not giver.given and not said and box.holds is None
    world.player.position = (START[0] + 250, START[1], START[2])
    loot.feed_input([25], 0.0)                           # the key is still down from before: no new press
    assert not giver.given and said == ["Small Chest: press F"]
    loot.feed_input([], 180.0)
    loot.feed_input([25], 180.0)                         # looks the other way
    loot.feed_input([], 0.0)
    loot.feed_input([25], 0.0, in_window=True)           # a window is open
    loot.feed_input([], 0.0)
    assert box.holds is None and len(said) == 1
    loot.feed_input([25], 20.0)
    holds = L.roll(SMALL, random.Random(1))              # what this seed gives
    assert holds and said[1].startswith("Small Chest: ") and number in world.things
    loot.feed_input([], 0.0)
    loot.feed_input([25], 0.0)                           # a second press while it is being emptied
    step(world, 3)
    assert giver.given == holds and number not in world.things and not loot.boxes


def test_boxes_keep_clear():
    """No crate inside a shopkeeper or the barrel, and none where an animal walks."""
    from ds.world import animals
    loot, _said = new_loot(Giver())
    barrel = loot.world.add_thing(S.parse_spawns("barrel@450,-200,0")[0])
    os.environ["ALTA_ANIMALS"] = "wander"
    try:
        doe = loot.world.add_thing(S.parse_spawns("doe@900,300,0")[0])
        for seed in range(40):
            loot.rng = random.Random(seed)
            for at in loot.spots(S.COAST_SPAWN)[:6]:
                assert math.dist(at[:2], barrel.place[:2]) >= L.FREE, (seed, at)
                assert math.dist(at[:2], doe.place[:2]) >= L.FREE + animals.Animal.RADIUS, (seed, at)
    finally:
        del os.environ["ALTA_ANIMALS"]


def test_no_room_and_no_giver():
    loot, said = new_loot(Giver(room=1))
    number = loot.drop({"stone": 5, "potato": 2}, START)
    loot.open(number)
    step(loot.world, 2)
    assert loot.giver.given == {"stone": 5} and loot.boxes[number].holds == {"potato": 2} and "2 " in said[-1] and "stays in it, " in said[-1]
    loot.giver.room = 1
    loot.open(number)
    step(loot.world, 2)
    assert loot.giver.given == {"stone": 5, "potato": 2} and number not in loot.world.things
    loot, said = new_loot(None)
    number = loot.drop({"stone": 5}, START)
    loot.open(number)
    step(loot.world, 1)
    assert said and loot.boxes[number].holds == {"stone": 5}


def test_a_box_that_goes_while_it_is_emptied():
    loot, _said = new_loot(Giver())
    number = loot.drop({"stone": 5, "potato": 2}, START)
    loot.open(number)
    del loot.boxes[number]                               # /despawn
    step(loot.world, 1)                                  # what was planned for 0.3 s later: no fault
    loot._hand_over(number, ["potato"])
    assert loot.giver.given == {"stone": 5, "potato": 2}, "all of it came at once"


def test_what_the_setting_asks_for():
    loot, _ = new_loot()
    assert loot.place("chest_small@450,0|bag:stone*5+potato*2@450,200,10,90|nonsense@1,1|bag:nonsense@1,1|chest_medium@a", START) == 2
    chest, sack = loot.boxes.values()
    assert chest.name == "Small Chest" and sack.holds == {"stone": 5, "potato": 2}
    x, y, z = loot.world.things[list(loot.boxes)[1]].place
    assert (x, y) == (START[0] + 450, START[1] + 200) and abs(z - loot.ground(x, y) - 10) < .2
    for text in ("", "0", "off"):
        assert with_env(lambda: L.from_env(world_at_start()), ALTA_LOOT=text) is None
    chat = SimpleNamespace(lines=[])
    loot = with_env(lambda: L.from_env(world_at_start(), None, chat), ALTA_LOOT="1", ALTA_LOOT_SEED="7", ALTA_LOOT_TIER="9")
    assert len(loot.boxes) == 1 and loot.tier == 5
    loot.say("hello")
    assert chat.lines == ["hello"]
    assert with_env(lambda: L.from_env(world_at_start()), ALTA_LOOT="1", ALTA_LOOT_REACH="far") is None


def test_what_is_dropped_can_be_picked_up_again():
    """item_moves.py (only in servers that have it, with its edit in hooks_live_drop.json) puts a dropped item in a sack."""
    try:
        from ds.world import item_moves
    except ImportError:
        print("    (no item_moves.py here: not checked)")
        return
    if "put_down" not in open(item_moves.__file__, encoding="utf-8").read():
        print("    (hooks_live_drop.json is not in: not checked)")
        return
    loot, said = new_loot(Giver())
    world = loot.world
    world.bag = inv.Bag((("stone", 5), ("potato", 2)))
    moves = with_env(lambda: item_moves.ItemMoves(world, lambda: None, 3), ALTA_ITEM_DROP="1")
    moves.put_down = loot.drop
    moves.drop(world.bag, 1)
    (number, sack), = loot.boxes.items()
    assert sack.holds == {"potato": 2} and 1 not in world.bag.slots and world.things[number].place == START
    loot.feed_input([], 0.0)
    loot.feed_input([25], 0.0)
    step(world, 1)
    assert loot.giver.given == {"potato": 2} and not loot.boxes and not world.things


def test_around():
    """The game's own channels choose the kinds; they stand where the player has walked before, 3 m or more apart."""
    from ds.world.body_report import HeightMap
    loot, _ = new_loot(seed=4)
    if loot.land:                                        # the game's height map is there: anywhere on land will do
        assert loot.place("around", START) == 6
        for n in loot.boxes:
            x, y, z = loot.world.things[n].place
            assert abs(z - loot.land.at(x, y)) < .2 and 350 <= math.dist((x, y), START[:2]) <= 3000
        loot, _ = new_loot(seed=4)
        loot.land = None
    assert loot.place("around", START) == 0              # no heights are known: nothing floats, nothing is buried
    loot.world.heights = HeightMap()
    if len(loot.world.heights.cells) < 50:
        print("    (no walked heights on this machine: places not checked)")
        return
    placed = loot.place("around", START)
    places = [loot.world.things[n].place for n in loot.boxes]
    print("   ", placed, "boxes:", ", ".join(b.name for b in loot.boxes.values()))
    assert 4 <= placed <= 6
    for i, a in enumerate(places):
        assert 350 <= math.dist(a[:2], START[:2]) <= 3000 and abs(a[2] - START[2]) <= 40
        assert all(math.dist(a[:2], b[:2]) >= 300 for b in places[:i])


def test_in_a_whole_join():
    """The real server and the stand-in game: the chest stands there, F puts what it holds into the backpack."""
    from ds import hud
    from tests.test_rejoin import Clock, Game, new_server, play_a_while, prod_of, view_call
    try:
        from ds.world import give
    except ImportError:
        give = None
    lines, build = [], hud.build_chat_message
    hud.build_chat_message = lambda **line: (lines.append(line["message"]), build(**line))[1]

    def play():
        with Clock() as clock:
            server = new_server()
            g = Game(server, 50001).join()
            prod = prod_of(server, g)
            (number, box), = server.loot.boxes.items()
            before = {s: v[1:] for s, v in server.world.bag.slots.items()}
            play_a_while(server, g, clock, 300)
            assert number in prod.entities and box.holds is None
            play_a_while(server, g, clock, 425, 25)
            holds = L.roll(SMALL, random.Random("7"))        # what this seed gives
            assert holds and box.holds is not None
            for n in range(2, 12):
                play_a_while(server, g, clock, 300 + 125 * n)
                g.call(*view_call(START[0], START[1], START[2] + 145))     # the chat's clock
            assert not server.world_errors
            assert any(line == "Small Chest: press F" for line in lines), lines
            after = {s: v[1:] for s, v in server.world.bag.slots.items()}
            if give is None:
                assert after == before and number in prod.entities
                return
            assert not server.loot.boxes and number not in server.world.things
            assert number not in prod.entities or prod.entities[number].leaving      # until the game has said it knows
            got = collections.Counter()
            for key, count in after.values():
                got[key] += count
            for key, count in before.values():
                got[key] -= count
            assert {k: n for k, n in got.items() if n} == holds, (got, holds)
    try:
        with_env(play, ALTA_LOOT="chest_small@200,0", ALTA_LOOT_SEED="7", ALTA_CHAT="1")
        with_env(lambda: _joined_without(), ALTA_LOOT="")
    finally:
        hud.build_chat_message = build


def _joined_without():
    from tests.test_rejoin import Clock, Game, new_server, play_a_while
    with Clock() as clock:
        server = new_server()
        g = Game(server, 50001).join()
        play_a_while(server, g, clock, 300, 25)
        assert server.loot is None and not server.world.things and not server.world_errors


# --- 23 December 2026: extras, the area's tier, enemy stats, money to the purse, found stations --------------------------
def test_roll_full_is_roll_with_the_extras():
    tables = L.data()["tables"]
    for table in list(tables)[::7]:
        for seed in range(6):
            for tier in (1, 4):
                one, two = random.Random(seed), random.Random(seed)
                plain, full = L.roll(table, one, tier), L.roll_full(table, two, tier)
                assert L.merged(full)[0] == plain and one.getstate() == two.getstate(), table     # the same dice, left alike
                assert full == L.roll_full(table, random.Random(seed), tier), table               # the extras are seeded too
    p = L.data()["payloads"]                                         # the game's numbers (all_DCR.txt lines 12775 to 12800)
    assert p["AdjustDurability_MakeWorn"]["durability"] == [0.35, 0.9] and "repairability" not in p["AdjustDurability_MakeWorn"]
    assert p["AdjustDurability_MakeSlightlyUsed"]["durability"] == [0.6, 0.95]
    assert p["AdjustDurability_MakeSlightlyUsed"]["repairability"] == [0.4, 0.6]
    used = {x for t in tables.values() if "/Developers/" not in t["path"]
            for e in t.get("all", []) + t.get("one", []) for x in e.get("extras", ())}
    assert used - set(p) <= {"__DREFL-DEFAULT__"}, used - set(p)     # every extra a table names is known (that one: "none")
    rng = random.Random(4)
    for _ in range(50):
        worn = L.extras_of(["AdjustDurability_MakeWorn"], rng)
        assert set(worn) == {"worn"} and 0.35 <= worn["worn"] <= 0.9
        used = L.extras_of(["AdjustDurability_MakeSlightlyUsed", "CreateRandomMods_50Percent", "AddIngredients_33Percent"], rng)
        assert 0.6 <= used["worn"] <= 0.95 and 0.4 <= used["repairable"] <= 0.6 and "mods" in used and "ingredients" in used
        both = L.extras_of(["AdjustDurability_FullDurability", "AdjustDurability_MakeWorn"], rng)
        assert both.get("worn", 1.0) == 1.0                           # one of a group: the nearest
        assert L.extras_of(["SetQuality_Rare", "AutoQuality_ByTier"], rng, 4)["quality"] == "Rare"
        assert L.extras_of(["AutoQuality_AlwaysQ_ByTier"], rng, 4)["quality"] in L.QUALITIES
    assert L.extras_of(["NoSuchPayload"], rng) == {}
    guns = [g for seed in range(40) for g in L.roll_full("VendorPicker_PvP_Dynamic_Guns", random.Random(seed), 3)]
    assert guns and all(0.6 <= g["extras"]["worn"] <= 0.95 for g in guns)        # handed down to what the inner table gives


def tables_with_extras():
    return [t["extras"] for t in L.data()["tables"].values() if t.get("extras") and "/Developers/" not in t["path"]]


def test_legion_sangre_lines_count_with_the_stat():
    table = "LootTable_Shared_Armor_T4OrLegionSangre"
    node = L.data()["tables"][table]
    rows = node.get("all", []) + node.get("one", [])
    assert any("Enemy_LegionSangre" in str(e.get("stats") or e) for e in rows), rows[:2]
    assert L.enemy_stats("DCR_AIAgent_Pistol_Tier4") == {"Enemy_LegionSangre": 1.0}
    assert L.enemy_stats("/Game/Alta/x/DCR_AIAgent_Sniper_Tier4.DCR_AIAgent_Sniper_Tier4") == {"Enemy_LegionSangre": 1.0}
    assert L.enemy_stats("DCR_AIAgent_Pistol_Tier1") == {} and L.enemy_stats(None) == {} and L.stats_of("barrel") == {}
    assert sorted(L.data()["enemy_stats"]) == ["DCR_AIAgent_Carbine_Tier4", "DCR_AIAgent_Pistol_Tier4",
                                               "DCR_AIAgent_Shotgunner_Tier4", "DCR_AIAgent_Sniper_Tier4"]
    without = [L.roll(table, random.Random(seed), 1) for seed in range(80)]
    having = [L.roll(table, random.Random(seed), 1, L.enemy_stats("DCR_AIAgent_Pistol_Tier4")) for seed in range(80)]
    camp = [L.roll(table, random.Random(seed), 1, {"POI_Enemy_Bandit": 1}) for seed in range(80)]
    legion = lambda rolls: sum(any("legion_sangre" in k for k in got) for got in rolls)      # noqa: E731
    # READ all_STUI.txt lines 75131 to 75158: without the stat tier 4 armour; a Legion man only his own; a bandit camp both, 2 to 1
    assert legion(without) == 0 and all(without) and legion(having) == 80 and 10 < legion(camp) < 45, (legion(without), legion(having), legion(camp))
    used = {x for t in tables_with_extras() for x in t}
    assert used <= set(L.data()["payloads"])
    plus = L.roll_full("LootTable_Shared_Armor_T5+", random.Random(1), 5)                  # the table's own extras
    assert plus and all(g["extras"].get("quality") in L.QUALITIES for g in plus), plus
    loot, _ = new_loot(Giver(), seed=3)                              # a chest with the camp's stat rolls with it
    number = loot.add_box("chest_small", (START[0] + 200, START[1], START[2]))
    box = loot.boxes[number]
    box.table, box.tables, box.stats, box.stays = table, (table,), {"POI_Enemy_Bandit": 1}, True
    for seed in range(40):
        loot.rng, box.holds, box.busy = random.Random(seed), None, False
        loot.open(number)
        step(loot.world, 2)
    assert any("legion_sangre" in k for k in loot.giver.given), loot.giver.given         # a camp's chest can hold his armour


def test_a_chest_is_as_good_as_its_area():
    from ds.world import zones
    areas = zones.Zones.load(START)
    assert areas, "no area files"
    spots = {}
    for dx in range(-400000, 400001, 20000):                         # looks for a place of each tier
        for dy in range(-400000, 400001, 20000):
            tier = areas.facts(START[0] + dx, START[1] + dy).get("tier")
            if tier:
                spots.setdefault(int(tier), (START[0] + dx, START[1] + dy, START[2]))
    assert len(spots) >= 2, spots
    high = max(spots)
    loot, _ = new_loot(Giver(), by_area=True)
    assert all(loot.tier_at(place) == tier for tier, place in spots.items())
    number = loot.add_box("chest_small", spots[high])
    loot.world.player.position = spots[high]
    loot.open(number)
    assert loot.boxes[number].rolled_at == high and high > 1
    plain, _ = new_loot(Giver(), tier=2)                             # ALTA_LOOT_TIER named: that tier everywhere
    assert plain.tier_at(spots[high]) == 2
    made = with_env(lambda: L.from_env(world_at_start(), Giver()), ALTA_LOOT="chest_small@200,0", ALTA_LOOT_TIER="3")
    assert made.tier == 3 and not made.by_area
    made = with_env(lambda: L.from_env(world_at_start(), Giver()), ALTA_LOOT="chest_small@200,0", ALTA_LOOT_TIER="")
    assert made.tier == 1 and made.by_area
    box = made.boxes[next(iter(made.boxes))]
    box.tier = 4                                                     # encounters.py's own tier for its chest still wins
    made.world.player.position = made.world.things[next(iter(made.boxes))].place
    made.open(next(iter(made.boxes)))
    assert box.rolled_at == 4


def test_money_goes_to_the_purse():
    from ds.world import purse
    panels = SimpleNamespace(purse=purse.Purse({"cash": 5.0}), version=0)
    giver = Giver()
    giver.panels = panels
    loot, said = new_loot(giver)
    number = loot.drop({"currency_cash_dollars": 12, "currency_cash_cents": 50, "coins_silver": 250, "stone": 3}, START)
    loot.open(number)
    step(loot.world, 3)
    assert giver.given == {"stone": 3}, giver.given                  # the money took no slot
    assert panels.purse.amounts == {771: 17.5, 849: 2.5} and panels.version == 3
    assert sum("into the purse" in line for line in said) == 3, said
    for off in ({"purse": None}, {"env": "slot"}):                   # no purse, or the switch: a thing in a slot, as before
        panels = SimpleNamespace(purse=None if "purse" in off else purse.Purse({"cash": 5.0}), version=0)
        giver = Giver()
        giver.panels = panels
        loot, said = new_loot(giver)
        number = loot.drop({"coins_gold": 4}, START)

        def take():
            loot.open(number)
            step(loot.world, 3)
        with_env(take, ALTA_MONEY_ITEMS=off.get("env", ""))
        assert giver.given == {"coins_gold": 4} and panels.version == 0
    bare, _ = new_loot(Giver())                                      # a giver without panels (the old tests): as before
    number = bare.drop({"coins_gold": 4}, START)
    bare.open(number)
    step(bare.world, 3)
    assert bare.giver.given == {"coins_gold": 4}


def test_worn_things_are_worn():
    from ds.world import durability
    wear = durability.Durability()
    key = next(k for k in ("pickaxe_base", "pickaxe", "axe_base", "axe") if wear.most(k) > 0)
    world = world_at_start()
    world._gameplay = SimpleNamespace(durability=wear)

    class Waiting(Giver):
        def __init__(self):
            super().__init__()
            self.waiting, self.next = [], 9000

        def give(self, key, count):
            super().give(key, count)
            self.next += 1
            self.waiting.append((self.next, key, float(count)))

    giver = Waiting()
    assert L.give_with(world, giver, key, 1, {"worn": 0.5, "repairable": 0.5}) is None
    row = wear.state[9001]
    assert row["now"] == round(wear.most(key) * 0.5) and row["life"] < durability.Durability()._row(1, key)["life"]
    L.give_with(world, giver, key, 1, {"quality": "Rare"})           # nothing about wear: left as new
    L.give_with(world, giver, key, 1)
    assert 9002 not in wear.state and 9003 not in wear.state
    assert L.apply_extras(world, [9005], "stone", {"worn": 0.5}) == 0        # a thing without durability
    world._gameplay = None
    assert L.apply_extras(world, [9004], key, {"worn": 0.5}) == 0            # durability is off: nothing


def test_found_stations():
    found = L.stations()
    assert len(found) == 14 and all(k.endswith("_lootable") for k in found), sorted(found)
    assert found["stove_lootable"]["tables"] == {"input": "LootTable_Stove_Lootable_Input_Default",
                                                 "output": "LootTable_Stove_Lootable_Output_Default",
                                                 "fuel": "LootTable_Stove_Lootable_Fuel_Default"}
    assert found["campfire_lootable"]["mesh_id"] == 3641 and found["campfire_lootable"]["station"] == "campfire"
    assert all(t in L.data()["tables"] for row in found.values() for t in row["tables"].values())
    assert not set(found) & set(L.boxes())
    sim.load_adic(sim.DEFAULT_ADIC_PATH) if not sim.ADIC_RECORDS else None
    for kind, row in found.items():
        spawn = L._spawn(L.BAG_CARRIER, L.placed(row["mesh_id"]), START, 0.0)        # drawn as the sack and a put-up campfire are
        assert [i["script"] for i in spawn.ds["instances"]] == [402, 36], kind
        part = S.with_links(spawn.ds["instances"], 100)[1]
        assert read_scope(part["state"], 36) == {1: (672, row["mesh_id"]), 15: (100, 2, 52), 36: True}, kind
        P.try_out([S.build_entity(spawn, 100)])
        some = set()
        for seed in range(30):
            giver = Giver()
            loot, said = new_loot(giver, seed=seed)
            number = loot.add_box(kind, (START[0] + 200, START[1], START[2]))
            assert loot.world.things[number].key == L.BAG_CARRIER, kind
            box = loot.boxes[number]
            assert box.stays and box.name == row["name"] and len(box.tables) == len(row["tables"])
            loot.open(number)
            step(loot.world, 4)
            assert number in loot.world.things and number in loot.boxes         # it stays when it is empty
            some |= set(giver.given)
        assert some and all(k in inv.ITEMS for k in some), (kind, some)
    refusal = None
    try:
        new_loot()[0].add_box("no_such_thing", START)
    except KeyError as ex:
        refusal = str(ex)
    assert refusal and "stove_lootable" in refusal
    made = with_env(lambda: L.from_env(world_at_start(), Giver()), ALTA_LOOT="stove_lootable@450,0")
    assert [b.name for b in made.boxes.values()] == ["Iron Stove"]


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
