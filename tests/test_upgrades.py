"""Upgrades of the stations (ds/world/upgrades.py) and the events nobody told before 24 December 2026.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_upgrades.py"""
import json
import logging
import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import challenges, crafting as C, events, inventory as inv, trade as T, upgrades as U  # noqa: E402
from ds.world.progress_save import ProgressKeeper, keep  # noqa: E402
from tests.test_commands import at_work, step  # noqa: E402
from tests.test_crafting import bag, refused, shop_game  # noqa: E402

RACK, KILN, FURNACE = ("processing_station_" + k for k in ("tanning_rack_large", "kiln", "industrial_furnace"))


class env:
    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        os.environ.update(self.values)

    def __exit__(self, *_):
        for k in self.values:
            os.environ.pop(k, None)


def test_the_data():
    d = U.data()
    assert len(d) == 8 and sum(map(len, d.values())) == 50
    assert all(k in T.data()["placed"] for k in d) and all(r in C.recipes() for rows in d.values() for u in rows for r in u["recipes"])
    assert all(i in inv.ITEMS and n > 0 for rows in d.values() for u in rows for i, n in u["costs"])
    assert all(u["title"] and u["costs"] and (u["stats"] or u["recipes"]) for rows in d.values() for u in rows)
    assert d[KILN][0]["costs"] == [["iron_bar", 12.0], ["component_building_common", 5.0]] and d[KILN][0]["stats"] == {"lanes": 1.0}
    print("8 stations, 50 upgrades, every cost is a thing the server has: OK")


def test_off():
    os.environ.pop(U.SWITCH, None)
    with at_work():
        ds, c, t = shop_game((("stone", 1),))
        use = t.placing.use
        assert U.joined(ds) is None and U.of(t) is None and t.placing.use == use
        assert U.piece(t, SimpleNamespace(seconds=7.0)) == 7.0
        assert "ALTA_UPGRADES" in c.answer("/upgrade")
    print("off: nothing is hooked, the command says so: OK")


def test_buying_and_what_it_does():
    told, lines = [], []
    with at_work(), env(ALTA_UPGRADES="1"):
        ds, c, t = shop_game((("iron_bar", 40), ("component_building_common", 20), ("timber_base", 60), (KILN, 1), ("leather_t3", 10)))
        events.forget()
        events.listen(lambda what, facts: told.append((what, facts)), "upgrade", "craft")
        made = U.joined(ds)
        assert made is U.joined(ds), "asked twice: the same one, hooked once"
        assert "no station" in c.answer("/upgrade").lower()
        assert "is up" in c.answer("/place kiln"), t
        number = next(iter(t.placing.up))
        said = c.answer("/upgrade")
        assert "1 of 6" in said and "Iron Heating Hoppers" in said and "/upgrade buy" in said and len(said) < 300, said
        assert "Upgrades: 0 of 6" in t.placing.use(number)
        # one lane: pieces one after the other
        t.crafting.start("fire_charcoal", 2)
        assert t.crafting.job.seconds == 25.0
        step(ds.world, 25.5), step(ds.world, 0.2)
        assert bag(ds).get("charcoal") == 1.0
        step(ds.world, 25.0), step(ds.world, 0.2)
        assert bag(ds)["charcoal"] == 2.0
        before = bag(ds)
        assert "1 of 6" in c.answer("/upgrade buy")
        assert before["iron_bar"] - bag(ds)["iron_bar"] == 12 and before["component_building_common"] - bag(ds)["component_building_common"] == 5
        ups = [f for w, f in told if w == "upgrade"]
        assert len(ups) == 1 and (ups[0]["item"], ups[0]["level"]) == (KILN, 1)
        # two lanes: three pieces take two rounds
        said = t.crafting.start("fire_charcoal", 3)
        assert "50 seconds" in said, said
        step(ds.world, 25.2), step(ds.world, 0.2), step(ds.world, 0.2)
        assert bag(ds)["charcoal"] == 4.0, bag(ds)
        step(ds.world, 25.2), step(ds.world, 0.2)
        assert bag(ds)["charcoal"] == 5.0
        # the next one lacks something: nothing is taken, nothing told
        held = bag(ds)
        assert "still need" in c.answer("/upgrade buy") and bag(ds) == held and len([1 for w, _ in told if w == "upgrade"]) == 1
        assert "0 of 6" not in t.placing.use(number)
        # taken down and put up again it keeps its level
        gone = t.placing.take(number)
        step(ds.world, 1.0)                              # a new stack is in the bag a moment later
        assert KILN in bag(ds), (gone, bag(ds))
        assert made.dump() == {"levels": {}, "spare": {KILN: [1]}}
        said = c.answer("/place kiln")
        assert "still has its 1 upgrade" in said, said
        assert made.level(next(iter(t.placing.up))) == 1 and not made.spare
    events.forget()
    print("an upgrade is paid once, told once, adds a lane, and stays with the station: OK")


def test_speed():
    with at_work(), env(ALTA_UPGRADES="1"):
        ds, c, t = shop_game(((RACK, 1), ("rare_fur", 3), ("lumber_base", 75), ("component_building_common", 20), ("sinew", 9)))
        made = U.joined(ds)
        c.answer("/place tanning rack")
        assert "1 of 7" in c.answer("/upgrade buy"), bag(ds)
        t.crafting.start("tanning_leather_strap", 1)
        step(ds.world, 24.5), step(ds.world, 0.1)
        assert not bag(ds).get("leather_strap")
        step(ds.world, 1.0), step(ds.world, 0.1)                     # 30 s / 1.2 = 25 s
        assert bag(ds).get("leather_strap") == 2.0, bag(ds)       # one sinew gives two
        number = next(iter(t.placing.up))
        made.levels[number] = 7
        assert "all 7" in c.answer("/upgrade") and "all 7" in c.answer("/upgrade buy").lower()
        assert abs(made.total(number, "speed") - 1.0) < 1e-9 and made.total(number, "lanes") == 2
    print("+20% speed: a strap in 25 seconds and not 30: OK")


def test_saving(tmp=None):
    with at_work(), env(ALTA_UPGRADES="1"):
        ds, c, t = shop_game(((KILN, 1), ("iron_bar", 12), ("component_building_common", 5)))
        made = U.joined(ds)
        c.answer("/place kiln"), c.answer("/upgrade buy")
        number, saved = next(iter(t.placing.up)), json.loads(json.dumps(made.dump()))
        place = ds.world.things[number].place
        assert list(saved["levels"].values()) == [1]
        ds2, c2, t2 = shop_game((("stone", 1),))
        again = U.joined(ds2)
        again.load(saved)
        assert again.dump() == saved, "a station that is not back yet keeps its level in the save"
        from ds.world import loot, placing
        spawn = loot._spawn(loot.BAG_CARRIER, placing.picture(t2.placing.row(KILN)), place, 0.0)      # as local_world.py puts it back
        back = ds2.world.add_thing(spawn).number
        t2.placing.up[back] = KILN
        assert again.level(back) == 1 and again.dump() == saved
        for bad in ([], {"levels": 3}, {"levels": {"a": "x"}}):
            try:
                again.load(bad)
            except (ValueError, TypeError):
                continue
            raise AssertionError(bad)
        assert again.level(back) == 1, "a save that cannot be read changes nothing"
    print("the level comes back with the station at its place: OK")


def test_what_the_challenges_count():
    events.forget()
    lines = []
    t = challenges.Challenges(say=lines.append)
    events.listen(t.on_event)

    def n(title, text, tier=2):
        c = next(c for c in t.company(tier) if c.title == title)
        return t.progress(next(o for o in c.objectives if text in o.text))
    for _ in range(2):
        events.tell("upgrade", item=FURNACE, level=1)
    events.tell("upgrade", item=KILN, level=1), events.tell("upgrade", item=RACK, level=1)
    assert (n("Production Begins", "Industrial"), n("Production Begins", "Kiln"), n("Leather Expertise", "Upgrade")) == (2, 1, 1)
    events.tell("consume", item="horse_food_basic", count=1), events.tell("mount_level", type="mule", level=2)
    assert (n("Giddy Up", "Feed"), n("Giddy Up", "Bond")) == (1, 0)
    events.tell("mount_level", type="mule", level=3)
    assert n("Giddy Up", "Bond") == 1
    events.tell("fell", what="tree", tool="axe_t2", id="a"), events.tell("fell", what="tree", tool="axe_t2", id="b", object_type="Tree_Special")
    assert (n("The Lumberjack", "Fell trees"), n("The Lumberjack", "Ancient")) == (2, 1)
    events.tell("harvest", what="DCR_ResourceNode_Yarrow", id="1"), events.tell("harvest", what="DCR_ResourceNode_Rock", id="2")
    assert n("The Cook", "Harvest") == 1
    events.tell("place", item="land_claim_main_base")
    assert n("The Rancher's Life", "Found") == 1
    events.tell("cast", tool="fishing_pole_t1", bait="", distance=1500.0, spot=False)
    assert n("The Angler", "Perfect", 1) == 0
    events.tell("cast", tool="fishing_pole_t1", bait="", distance=1500.0, spot=True)
    assert n("The Angler", "Perfect", 1) == 1
    for rarity in ("Common", "Uncommon", "Rare"):
        events.tell("fish", item="fish_albacore_tuna", count=1, rarity=rarity, spot=False, bait="", zone_tier=2)
    assert (n("The Angler", "Catch Fish", 1), n("The Angler", "Uncommon", 1), n("The Angler", "Tier 2")) == (3, 2, 3)
    supplies, stash = "DCR_LootContainer_CampSupplies", "DCR_LootContainer_Chest_HideoutStash"
    events.tell("open", thing=stash, id=1), events.tell("open", thing=stash, id=2, tier=1), events.tell("open", thing=supplies, id=3, tier=2)
    assert (n("Treasure Hunter", "Hideout", 1), n("Treasure Hunter", "Supplies", 1), n("Treasure Hunter", "Hideout"), n("Treasure Hunter", "Supplies")) == (1, 1, 0, 1)
    events.tell("eat", item="cooked_food_jerky", count=1)
    assert any(t.progress(o) == 1 for c in t.challenges.values() for o in c.objectives if o.text == "Eat Jerky")
    # a broken rock is no tree (READ: only DR_HarvestableTree tells CRD_Fell), and an ancient tree is of its kind too (tier 4)
    before = n("The Lumberjack", "Fell trees")
    events.tell("fell", what="rock", tool="pickaxe", id="c")
    assert n("The Lumberjack", "Fell trees") == before
    events.tell("fell", what="tree", tool="axe_t2", id="d", object_type=["Tree_Special", "Tree_Cypress"])
    kinds = [o for o in next(c for c in t.company(4) if c.title == "The Lumberjack").objectives if "Tree_Cypress" in str(o.conditions)]
    assert kinds and [t.progress(o) for o in kinds] == [1] * len(kinds)
    parts = {"ALTA_BUILDING": "1", "ALTA_FISHING": "chat", "ALTA_LEARN": "1", "ALTA_UPGRADES": "1", "ALTA_HORSES": "1"}
    fresh = challenges.Challenges()
    kiln = next(o for c in fresh.company(2) for o in c.objectives if o.text == "Upgrade the Kiln")
    assert "ALTA_UPGRADES is off" in fresh.missing(kiln), "without its switch the listing promises nothing"
    with env(**parts):
        assert fresh.missing(kiln) == ""
        listed = {(c.title, o.text): t.missing(o) for tier in (1, 2) for c in t.company(tier) for o in c.objectives}
    # this tracker has no zones; on the server they say the zone_tier (from_env)
    assert not {k: why for k, why in listed.items() if why and k[0] not in ("The Prospector", "Into The Red") and not why.endswith(": zone_tier")}
    assert "mine_level" in next(why for (_, text), why in listed.items() if "Unlock Level 3" in text)
    assert "pvp" in listed["Into The Red", "Eliminate Animals in a PvP Area"]
    events.forget()
    print("upgrades, horses, ancient trees, plants, the ranch, casts, rare fish and tiers of chests count: OK")


def test_what_comes_out_of_a_log_is_told():
    told = []
    with at_work():
        ds, c, t = shop_game((("log", 2),), )
        events.forget()
        events.listen(lambda what, facts: told.append(facts), "craft")
        t.crafting.start("manual_processed_lumber_log", 1, near=False)
        step(ds.world, 15.5), step(ds.world, 0.1)
    events.forget()
    got = {f["item"]: f["count"] for f in told}
    assert got.get("lumber_base", 0) > 0 and not any(k.startswith("dummy") for k in got), got
    print("sawing a log tells the lumber that came out:", got, "OK")


def test_a_stable_out_of_logs_on_the_ground():
    told = []
    with at_work(), env(ALTA_BUILDING="1", ALTA_PLACE_PAINTED="0"):
        ds, c, t = shop_game((("leather", 75), ("component_building_common", 10), ("component_building_rare_t2_t3", 1), ("stone", 20), ("timber_base", 80)))
        x, y, z = ds.world.player.position
        logs = [SimpleNamespace(pos=(x + 100 * i, y, z), step=["log", 10, []]) for i in range(14)]
        logs += [SimpleNamespace(pos=(x + 9000, y, z), step=["log", 10, []])]
        hidden = []
        t.placing.timber = SimpleNamespace(logs=logs, hand=logs[0], tow=None, hide=hidden.append, load_of=lambda n: [])
        events.forget()
        events.listen(lambda what, facts: told.append(facts), "build")
        assert "you lack" in c.answer("/build stables"), "without the switch as before"
        with env(ALTA_BUILD_LOGS="1"):
            held = bag(ds)
            del logs[12:14]
            said = c.answer("/build stables")
            assert "you lack 1 of" in said and "11 logs lie ready" in said and bag(ds) == held and not hidden, said
            logs.insert(1, SimpleNamespace(pos=(x, y + 50, z), step=["log", 10, []]))
            said = c.answer("/build stables")
        assert "12 logs went into it" in said, said
        assert len(hidden) == 12 and len(logs) == 2 and not bag(ds), (len(hidden), bag(ds))
        assert [(f["type"]) for f in told] == ["Stable"]
        # a building that is taken down gives its logs into the backpack, and a saw takes them there
        tracker = challenges.Challenges()
        events.listen(tracker.on_event, "craft")
        t.placing.take(next(iter(t.placing.up)))
        step(ds.world, 1.0)
        assert bag(ds)["log"] == 12.0
        ds.giver.give("processing_station_saw_pedal_powered", 1)
        step(ds.world, 1.0)
        assert "is up" in c.answer("/place pedal powered saw")
        t.crafting.start("manual_processed_lumber_log", 2)
        for _ in range(40):
            step(ds.world, 1.0)
        lumber = next(o for x in tracker.company(2) for o in x.objectives if o.text == "Produce Lumber")
        assert bag(ds)["log"] == 10.0 and tracker.complete(lumber), tracker.progress(lumber)
        # with the switch it takes felled logs that lie near first, each once; without it none
        t.placing.timber = SimpleNamespace(logs=logs, hand=None, hide=hidden.append)
        with env(ALTA_BUILD_LOGS="1"):
            was, lay = len(hidden), sum(1 for p in logs if p.step[0] == "log" and math.dist(p.pos[:2], (x, y)) <= 2000)
            assert lay >= 1, lay
            t.crafting.start("manual_processed_lumber_log", lay + 1)
            assert len(hidden) == was + lay and bag(ds)["log"] == 9.0, (lay, bag(ds))
            assert not [p for p in logs if p.step[0] == "log" and math.dist(p.pos[:2], (x, y)) <= 2000]
            t.crafting.stop()
            step(ds.world, 1.0)
            assert bag(ds)["log"] == 10.0 + lay, bag(ds)          # stopped: every log comes back, none twice
        logs.append(SimpleNamespace(pos=(x, y, z), step=["log", 10, []]))
        t.crafting.start("manual_processed_lumber_log", 1)
        assert logs and bag(ds)["log"] == 9.0 + lay, "without the switch only the backpack's"
        t.crafting.stop()
    events.forget()
    print("a stable is paid with logs that lie near, once, and never with half of it: OK")


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("ALL OK")
