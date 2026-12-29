"""Stations that work by themselves, and the rules round them (ds/world/station_work.py, station_list.py, materials.py). Offline.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_station_work.py"""
import json
import logging
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import (build_menu, building, crafting as C, events, habitat, inventory as inv, learning, materials, shop_pages, shop_window as W,  # noqa: E402
                      stations, station_list as L, station_work as S, storage, survival, trade as T, upgrades as U)
from tests.test_commands import at_work, step  # noqa: E402
from tests.test_crafting import bag, refused, shop_game  # noqa: E402


class env:
    """The switches of a while; what was set before is set again after it."""

    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        self.was = {k: os.environ.get(k) for k in self.values}
        os.environ.update(self.values)

    def __exit__(self, *_):
        for k, v in self.was.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


P = "processing_station_"
RACK, KILN, FURNACE, SAW, STOVE, MILL = P + "tanning_rack_large", P + "kiln", P + "industrial_furnace", P + "saw_mill", P + "stove", P + "stamp_mill"
PEDAL, CABINET = P + "saw_pedal_powered", "storage_cabinet"
BOX = next(k for k in storage.BOXES if k not in (*storage.MAIN, storage.BIN) and k in inv.ITEMS)
ON = dict(ALTA_STATION_WORK="queue,bench", ALTA_WINDOW_PAGES="1", ALTA_SHOP_WINDOW="buy")


def put_up(t, key):
    before = set(t.placing.up)
    said = t.placing.put_up(key)
    assert "is up" in said, said
    return next(n for n in t.placing.up if n not in before)


def standing(*items, key=FURNACE, fuel=False, ups=False, store=False):
    """-> (server, commands, trade, the work, the station's number)"""
    ds, c, t = shop_game(((key, 1), *items))
    if store:
        storage.joined(ds)
    if fuel:
        ds.stations = t.stations = stations.Stations(t)
    if ups:
        U.joined(ds)
    part = S.joined(ds)
    return ds, c, t, part, put_up(t, key)


def fresh():
    """Each test is a run of its own: nothing is left of the join before."""
    S._last = S._now = None
    S._scrolls = S.Scrolls()
    events.forget()


def go(ds, seconds):
    for _ in range(math.ceil(seconds)):
        step(ds.world, 1.0)


def everything(ds, part):
    out = bag(ds)
    for _, key, n in getattr(ds.giver, "waiting", ()):
        out[key] = out.get(key, 0) + n
    for m in part.machines.values():
        for rows in (m.out.items(), m.over, *(lane.used for lane in m.lanes), *(u for _, each in m.queue for u in each)):
            for key, n in rows.items():
                out[key] = out.get(key, 0) + n
    return out


def test_off():
    with at_work():
        ds, c, t = shop_game(((FURNACE, 1), ("iron_ore", 20)))
        use, take, greet = t.placing.use, t.placing.take, t.placing.greeting
        assert S.joined(ds) is None and S.of(t) is None and (t.placing.use, t.placing.take, t.placing.greeting) == (use, take, greet)
        assert L.page not in shop_pages.THINGS or L.page(type("w", (), {"trade": t}), 1) is None
        costs = C.recipes()["metal_iron_bar"]["costs"]
        take_, short = materials.plan(t, costs, 3)
        assert (take_.bag, short) == T.plan(t.bag, costs, 3) and not take_.boxes and materials.have(t, "iron_ore") == T.have(t.bag, "iron_ore")
        assert S.instead(t, "metal_iron_bar", 1) is None and S.why_locked("metal_gold_bar") == "" and not S.acts(S.YIELD) and not S.teaches()
        assert S.no_blueprint("building_workshop") == ""
    with at_work(), env(ALTA_STATION_WORK="1"):          # no window pages: nobody could collect, so there is no queue
        ds, c, t = shop_game(((FURNACE, 1),))
        part = S.joined(ds)
        assert not S.has("queue") and not S.has("bench") and S.has("boxes") and not part.is_auto(put_up(t, FURNACE))


def test_the_queue():
    told = []
    with at_work(), env(**ON):
        ds, c, t, part, n = standing(("iron_ore", 40), ("timber_base", 5))
        events.forget()
        events.listen(lambda what, facts: told.append(facts), "craft")
        assert S.joined(ds) is part, "asked twice: the same one"
        r = C.recipes()["metal_iron_bar"]
        ore = r["costs"][0][1]
        before = everything(ds, part)
        said = part.start(n, "metal_iron_bar", 3)
        assert "makes 3 Iron Bar" in said, said
        assert bag(ds)["iron_ore"] == 40 - 3 * ore and everything(ds, part) == before, "all materials are taken at once and none is lost"
        assert t.crafting.job is None, "the player's own hands are free"
        ds.world.player.position = (ds.world.player.position[0] + 50000, *ds.world.player.position[1:])
        go(ds, 3 * r["seconds"] + 3)
        machine = part.machine(n)
        assert machine.out.items() == {"iron_bar": 3} and not machine.lanes and not machine.queue, "it went on while the player was away"
        assert [f["count"] for f in told] == [1, 1, 1] and told[0]["used"] == {"iron_ore": ore}, told
        assert part.collect(n).startswith("Taken: 3 Iron Bar") and machine.empty()
        go(ds, 1)
        assert bag(ds)["iron_bar"] == 3
        refused(lambda: part.collect(n), "nothing is ready")
        refused(lambda: part.start(n, "metal_iron_bar", 100), "you still need")
        refused(lambda: part.start(n, "axe_t2"), "not made here")
        refused(lambda: part.start(n, "metal_iron_bar", 101), "from 1 to 100")
        assert bag(ds)["iron_ore"] == 40 - 3 * ore, "a refusal takes nothing"
        events.forget()


def test_stop_and_pick_up():
    with at_work(), env(**ON):
        ds, c, t, part, n = standing(("iron_ore", 40))
        before = everything(ds, part)
        part.start(n, "metal_iron_bar", 4)
        go(ds, C.recipes()["metal_iron_bar"]["seconds"] / 2)
        refused(lambda: t.placing.take(n), "is not empty")
        assert "Stopped" in part.stop(n, "metal_iron_bar") and everything(ds, part) == before == bag(ds), "all of it back"
        refused(lambda: part.stop(n, "metal_iron_bar"), "not being made")
        t.placing.take(n)
        assert n not in t.placing.up and not part.machines


def test_full():
    """What has no room waits outside, and nothing new begins until something is taken (READ: Overflow, BlockCraftBegin)."""
    with at_work(), env(**ON):
        ds, c, t, part, n = standing(("iron_ore", 40))
        machine = part.machine(n)
        size = part.spec(n).out
        for slot in range(size):
            machine.out.slots[slot] = ["stone", 1.0]
        part.start(n, "metal_iron_bar", 3)
        go(ds, 5 * C.recipes()["metal_iron_bar"]["seconds"])
        lanes = part.lanes(n)
        assert machine.over == {"iron_bar": lanes} and part.state(machine, n) == "full" and sum(machine.left().values()) == 3 - lanes, machine.dump()
        part.collect(n, "stone")
        go(ds, 5 * C.recipes()["metal_iron_bar"]["seconds"])
        assert machine.out.items() == {"iron_bar": 3} and not machine.over


def test_no_room_in_the_backpack():
    with at_work(), env(**ON):
        ds, c, t, part, n = standing(("iron_ore", 40))
        part.machine(n).out.slots[0] = ["iron_bar", 5.0]
        filler, used = [k for k in inv.ITEMS if k not in ("iron_bar",)], 0
        while part._room("iron_bar") > 0:
            try:
                ds.giver.give(filler[used], S._most(filler[used]))
            except Exception:  # noqa: BLE001 - this one cannot be given
                pass
            used += 1
        before = everything(ds, part)
        refused(lambda: part.collect(n), "full")
        assert everything(ds, part) == before


def test_a_fault():
    with at_work(), env(**ON):
        ds, c, t, part, n = standing(("iron_ore", 40))
        before = everything(ds, part)
        part.result = lambda *a: 1 / 0
        logging.disable(logging.CRITICAL)
        part.start(n, "metal_iron_bar", 2)
        go(ds, 3 * C.recipes()["metal_iron_bar"]["seconds"])
        logging.disable(logging.NOTSET)
        assert everything(ds, part) == before and not part.machine(n).lanes, "its materials are ready to take instead"


def test_yield_speed_and_lanes():
    with at_work(), env(ALTA_UPGRADES="1", **ON):
        ds, c, t, part, n = standing(("log", 30), key=SAW, ups=True)
        ups = U.of(t)
        plain = part.speed(n), part.lanes(n)
        assert part.result(n, S.Lane("processed_lumber", {"log": 1.0}))["lumber_base"] == 80 if "processed_lumber" in C.recipes() else True
        ups.levels[n] = len(U.data()[SAW])
        assert part.speed(n) == plain[0] + 2.0 and part.lanes(n) == plain[1] + 2
        recipe = next(r for r, row in C.recipes().items() if "sawmill" in row["by"])
        got = part.result(n, S.Lane(recipe, {"log": 1.0}))
        base = C.recipes()[recipe]["count"]
        assert got["lumber_base"] == math.ceil(base * 1.25), (got, base)
        assert ups.note({"stats": {S.YIELD: 0.25}, "recipes": []}) == "", "it is not told that it does nothing"
        ups.levels[n] = 0
        assert part.result(n, S.Lane(recipe, {"log": 1.0}))["lumber_base"] == base
        rng = t.rng = random.Random(5)
        named = lambda: sum(sum(v for k, v in part.result(n, S.Lane(recipe, {"log_named_redwood": 1.0})).items() if k != "lumber_base") for _ in range(60))  # noqa: E731
        few = named()
        ups.levels[n] = 5                                # +15% and +25%
        many = named()
        assert few > 0 and 1.2 < many / few < 1.65, (few, many, rng)
        ups.levels[n] = 0


def test_named_chances():
    """The tables of the saw as the game reads them, against loot.roll, which has no chance_mods."""
    table = next(row["table"] for row in C.recipes().values() if "sawmill" in row["by"])
    assert S.rolled(table, 80, random.Random(1), 1, {}) == {"lumber_base": 80.0}
    assert S.log_stats("log") == {} and S.log_stats("log_named_finewood")["CraftingOutput_Log_IsFineWood"] == 1.0
    assert S.log_stats("log_named_yellow_pine")["CraftingOutput_Log_IsPine"] == 1.0
    for key in ("log_named_redwood", "log_named_finewood", "log_named_yellow_pine"):
        stats = S.log_stats(key)
        got = S.rolled(table, 4000, random.Random(1), 1, stats)
        assert got["lumber_base"] == 4000 and len(got) > 1 and all(k in inv.ITEMS for k in got), (key, got)
        more = S.rolled(table, 4000, random.Random(1), 1, {**stats, S.NAMED: 1.0})
        extra = [sum(n for k, n in g.items() if k != "lumber_base") for g in (got, more)]
        assert 1.6 < extra[1] / extra[0] < 2.4, (key, extra)


def test_fuel():
    with at_work(), env(ALTA_STATIONS="1", ALTA_UPGRADES="1", **ON):
        ds, c, t = shop_game(((FURNACE, 1), ("iron_ore", 60), ("coal", 30)))
        stations_ = stations.from_env(t) if hasattr(stations, "from_env") else stations.joined(ds)
        U.joined(ds)
        part = S.joined(ds)
        assert part is not None and stations.of(t) is not None, stations_
        n = put_up(t, FURNACE)
        fire = part.fire(n)
        assert fire is not None
        said = part.start(n, "metal_iron_bar", 4)
        machine = part.machine(n)
        go(ds, 30)
        assert "no fuel" in said and machine.lanes[0].done == 0 and part.state(machine, n) == "fuel"
        window = W.current(t)
        page = L.page(window, n)
        fuel = next(line for line in page.fixed() if line.name.startswith("Fuel"))
        assert "none" in fuel.name
        page = L.FuelPage(page)
        put = [line for line in page.lines() if line.name.startswith("Put in")]
        assert [line.name for line in put] == ["Put in 10 Coal", "Put in 30 Coal"], [line.name for line in page.lines()]
        put[0].act()
        assert (bag(ds)["coal"], fire.active, fire.count()) == (20, None, 10), (bag(ds), fire.dump())
        assert part.state(machine, n) == "work"
        go(ds, 1)
        assert (fire.active, fire.count()) == ("coal", 9)
        go(ds, 4 * C.recipes()["metal_iron_bar"]["seconds"] + 3)
        assert machine.out.items() == {"iron_bar": 4}, machine.dump()
        # the fuel goes slower with the upgrade: a second of work takes 0.8 of one
        U.of(t).levels[n] = 5
        assert abs(part.burns(n) - 0.8) < 1e-9
        fire.active, fire.burnt = "coal", 0.0
        part._run(machine, n, 0.0)
        part.start(n, "metal_iron_bar", 6)
        fire.active, fire.burnt = "coal", 0.0
        part._run(machine, n, 5.0)
        assert abs(fire.burnt - 4.0) < 1e-6, fire.burnt
        part.stop(n, "metal_iron_bar"), part.collect(n)
        refused(lambda: t.placing.take(n), "fuel")
        out = next(line for line in page.fixed() if "out" in line.name)
        assert "Coal" in out.act() and fire.empty()
        t.placing.take(n)


def test_by_hand():
    """The pedal saw works only while somebody is at it."""
    with at_work(), env(**ON):
        ds, c, t, part, n = standing(("log", 5), key=PEDAL)
        recipe = next(r for r, row in C.recipes().items() if "pedal_saw" in row["by"])
        part.start(n, recipe, 2)
        machine, home = part.machine(n), ds.world.player.position
        ds.world.player.position = (home[0] + 3000, *home[1:])
        go(ds, 20)
        assert machine.lanes[0].done == 0 and part.state(machine, n) == "hand"
        ds.world.player.position = home
        go(ds, 2)
        assert machine.lanes[0].done > 0


def test_what_stands_round_it():
    with at_work(), env(ALTA_BUILDING="1", **ON):
        ds, c, t, part, n = standing(key=RACK)
        sky = habitat.sky(habitat.now(ds.world))
        assert (S.SUN in part.buffs(n)) == (not sky.night) and part.speed(n) == (1.0 if sky.night else 1.3)
        stove = put_up_at(t, STOVE)
        assert part.kitchen(stove)[:2] == (0, 0.0)
        x, y, z = ds.world.things[stove].place
        for i, key in enumerate(S.KITCHEN):              # what stands there, and where; how it got there is building.py's
            number = 900000 + i
            t.placing.up[number] = key
            ds.world.things[number] = type("T", (), {"place": (x + 150.0, y, z), "key": key})()
        craft, speed, seen = part.kitchen(stove)
        assert craft == S.MOST_CRAFT and abs(speed - 0.35) < 1e-9 and seen == set(S.KITCHEN)
        t.placing.up[900100], ds.world.things[900100] = "furniture_icebox", ds.world.things[900001]
        assert part.kitchen(stove)[0] == S.MOST_CRAFT
        for i, key in enumerate(S.KITCHEN):
            ds.world.things[900000 + i].place = (x + 400.0, y, z)
        ds.world.things[900100].place = (x + 400.0, y, z)
        craft, speed, seen = part.kitchen(stove)
        assert craft == 8 and not seen & {"furniture_dutch_oven", "furniture_skillet"}, "those two only on the stove"
        for i in [*range(len(S.KITCHEN)), 100]:
            ds.world.things[900000 + i].place = (x + 700.0, y, z)
        assert part.kitchen(stove)[0] == 0
        for i in [*range(len(S.KITCHEN)), 100]:
            t.placing.up.pop(900000 + i), ds.world.things.pop(900000 + i)
        assert [k for k in S.KITCHEN if k not in inv.ITEMS] == [] and survival.INGREDIENTS["kitchen_craft_3"] == (3, 3, 0)


def put_up_at(t, key):
    """Beside the others, on ground that lets it."""
    x, y, z = t.world.player.position
    for far in range(400, 4000, 300):
        for way in range(0, 360, 45):
            t.world.player.position = (x + far * math.cos(math.radians(way)), y + far * math.sin(math.radians(way)), z)
            try:
                return put_up(t, key)
            except T.Refused as ex:
                why = ex
    raise why


def test_a_better_meal():
    told = []
    with at_work(), env(**ON):
        ds, c, t = shop_game(((STOVE, 1), ("tough_meat", 5)))
        part = S.joined(ds)
        n = put_up(t, STOVE)
        part.kitchen = lambda number: (4, 0.0, set())
        events.forget()
        events.listen(lambda what, facts: told.append(facts), "craft")
        recipe = next(r for r, row in C.recipes().items() if row["by"] == ["stove"] and not T.plan(t.bag, row["costs"])[1])
        part.start(n, recipe)
        go(ds, C.recipes()[recipe]["seconds"] + 2)
        assert told and told[0]["used"]["kitchen_craft_4"] == 1.0
        events.forget()


def test_boxes():
    with at_work(), env(ALTA_STATION_WORK="queue,boxes", ALTA_STORAGE="1", ALTA_WINDOW_PAGES="1", ALTA_SHOP_WINDOW="buy"):
        ds, c, t = shop_game(((FURNACE, 1), (CABINET, 1), (BOX, 1), ("iron_ore", 3)))
        storage.joined(ds)
        part = S.joined(ds)
        n = put_up(t, FURNACE)
        cabinet = put_up_at(t, CABINET)
        plain = put_up_at(t, BOX)
        box = storage.of(t).box(cabinet)
        box.put("iron_ore", 30, 20)
        ore = C.recipes()["metal_iron_bar"]["costs"][0][1]
        if plain:
            storage.of(t).box(plain).put("iron_ore", 30, 5)
        assert materials.have(t, "iron_ore") == 33, "the cabinet counts, the plain box does not"
        times = int(33 // ore)
        assert part.start(n, "metal_iron_bar", times)
        assert bag(ds).get("iron_ore", 0) + box.count("iron_ore") == 33 - times * ore and bag(ds).get("iron_ore", 0) == 0, "the backpack pays first"
        x, y, z = ds.world.player.position
        ds.world.player.position = (x + 90000, y, z)
        assert materials.have(t, "iron_ore") == 0, "far from the cabinet"
        with env(ALTA_STATION_WORK="queue"):
            ds.world.player.position = (x, y, z)
            assert materials.boxes(t) == []


def test_upgrades_teach():
    with at_work(), env(ALTA_UPGRADES="1", ALTA_LEARN="1", ALTA_STATION_WORK="queue,learn", ALTA_WINDOW_PAGES="1", ALTA_SHOP_WINDOW="buy"):
        ds, c, t, part, n = standing(("silver_ore", 40), ups=True)
        learning.from_env(t)
        book = learning.now()
        assert book is not None and "Iron Studded Muffle Sleeve" in part.locked("metal_silver_bar", n)
        refused(lambda: part.start(n, "metal_silver_bar"), "needs the upgrade")
        assert "needs the upgrade" in book.missing("metal_silver_bar") and "Silver Bar needs" in book.why_not("metal_silver_bar")
        assert U.of(t).note(U.data()[FURNACE][1]) == ""
        U.of(t).levels[n] = 2
        assert part.locked("metal_silver_bar", n) == "" and book.missing("metal_silver_bar") == ""
        if C.recipes()["metal_silver_bar"]["costs"][0][0] == "silver_ore":
            assert "makes 1 Silver Bar" in part.start(n, "metal_silver_bar")
        assert part.locked("metal_bronze", n), "that one is a later upgrade"
        book.open.add("")                                # an old save keeps all it could make
        assert part.locked("metal_bronze", n) == "" and book.missing("metal_bronze") == ""
        book.open.clear()
        stove = put_up_at(t, STOVE)
        assert "Dutch Oven" in part.locked("animal_fat", stove), part.locked("animal_fat", stove)
        part.kitchen = lambda number: (1, 0.0, {"furniture_dutch_oven"})
        assert part.locked("animal_fat", stove) == ""
        with env(ALTA_STATION_WORK="queue"):
            assert part.locked("metal_bronze", n) == "" and book.missing("metal_bronze") == ""
        learning._now = None


def test_blueprints():
    with at_work(), env(ALTA_LEARN="1", ALTA_BUILDING="1", ALTA_STATION_WORK="blueprints"):
        ds, c, t = shop_game((("crafting_recipe_workshop", 1),))
        S.joined(ds)
        learning.from_env(t)
        book, b = learning.now(), t.placing.building
        for key, recipe in {**S.BLUEPRINTS, **S.FURNITURE}.items():
            assert key in building.data()["buildings"] or key in inv.ITEMS or key in building.data()["asks"], key
            assert book.taught_by(recipe), key
            assert S.no_blueprint(key), key
        assert S.no_blueprint("furniture_piano") == "" and S.no_blueprint("furniture_chair") == ""
        refused(lambda: b.raise_house("building_workshop"), "read its blueprint first")
        rows = S.locked_rows(S.no_blueprint("building_workshop"))
        assert all(len(r.name) <= 44 for r in rows) and "blueprint" in rows[1].name
        book.learn("crafting_recipe_workshop", t.bag)
        assert S.no_blueprint("building_workshop") == ""
        with env(ALTA_STATION_WORK="queue"):
            assert S.no_blueprint("building_stables") == ""
        learning._now = None


def test_scrolls_of_a_quality():
    """A Rare scroll off a shelf teaches the Rare recipe, a common one the common, and what was got is saved with the character."""
    from ds.world import loot
    from ds.world.shops import Row
    scroll = "crafting_recipe_axe_t4"
    with at_work(), env(ALTA_LEARN="1", ALTA_STATION_WORK="scrolls"):
        ds, c, t = shop_game((("stone", 1),))
        S.joined(ds)
        learning.from_env(t)
        book = learning.now()
        loot.give_with(ds.world, ds.giver, scroll, 1, {"quality": "Rare"})
        loot.give_with(ds.world, ds.giver, scroll, 1)
        loot.give_with(ds.world, ds.giver, "iron_bar", 1, {"quality": "Rare"})
        go(ds, 1)
        assert S._scrolls.dump() == {scroll: [2]}
        kept = json.loads(json.dumps(S._scrolls.dump()))
        S._scrolls = S.Scrolls()
        S._scrolls.load(kept)
        assert "(rare)" in book.learn(scroll, t.bag) and "axe_t4_rare" in book.book() and "axe_t4" not in book.book()
        assert not S._scrolls.dump() and "(rare)" not in book.learn(scroll, t.bag) and "axe_t4" in book.book()
        row = Row(scroll, 1.0, (), {"quality": "Rare"})
        assert W.row_name(row).startswith("Rare Recipe: ") and S.recipe_name("axe_t4_rare").startswith("Rare ")
        assert not W.row_name(Row("iron_bar", 1.0, (), {"quality": "Rare"})).startswith("Rare")
        with env(ALTA_STATION_WORK="queue"):
            assert W.row_name(row).startswith("Recipe: ") and S.scroll_quality(scroll, t.bag, {}) == 0
            loot.give_with(ds.world, ds.giver, scroll, 1, {"quality": "Epic"})
            assert not S._scrolls.dump()
        learning._now = None


def test_save_and_restart():
    with at_work(), env(**ON):
        ds, c, t, part, n = standing(("iron_ore", 40))
        part.start(n, "metal_iron_bar", 5)
        go(ds, 1.5 * C.recipes()["metal_iron_bar"]["seconds"])
        saved = json.loads(json.dumps(part.dump()))
        ds2, c2, t2 = shop_game(((FURNACE, 1),))
        t2.world.player.position = ds.world.player.position
        part2 = S.joined(ds2)
        part2.load(saved)
        assert part2.dump() == saved
        n2 = put_up(t2, FURNACE)
        go(ds2, 5 * C.recipes()["metal_iron_bar"]["seconds"])
        assert part2.machine(n2).out.items() == {"iron_bar": 5} and len(part2.machines) == 1, "it goes on after a restart"
        for bad in (None, [], {}, {"machines": 3}):
            try:
                part2.load(bad)
            except ValueError:
                continue
            raise AssertionError(f"loaded {bad}")
        assert part2.machine(n2).out.items() == {"iron_bar": 5}, "a bad file changes nothing"
        gone = json.loads(json.dumps(saved))
        next(iter(gone["machines"].values()))["queue"][0][0] = "no_such_recipe"
        part2.load(gone)
        machine = next(iter(part2.machines.values()))
        assert sum(machine.over.values()) > 0 and not machine.queue, "materials of a recipe that is gone are ready to take"


def test_a_rejoin():
    """The same trade again (ALTA_WORLD_START), and a new one in the same run without a saved game."""
    with at_work(), env(**ON):
        ds, c, t, part, n = standing(("iron_ore", 40))
        part.start(n, "metal_iron_bar", 3)
        ds.world._plans.clear()                          # kept.World does it at the leave
        ds.world.clock += 3 * C.recipes()["metal_iron_bar"]["seconds"] + 5
        assert S.joined(ds) is part
        go(ds, 2)
        assert part.machine(n).out.items() == {"iron_bar": 3}, "it worked on meanwhile"
        S.joined(ds), S.joined(ds)
        go(ds, 3)
        assert len([p for p in ds.world._plans if "_look" in getattr(p[2], "__qualname__", "")]) <= 2
        ds3, c3, t3 = shop_game(((FURNACE, 1),))
        part3 = S.joined(ds3)
        assert part3 is not part and part3.dump() == part.dump()


def test_the_pages():
    with at_work(), env(ALTA_UPGRADES="1", **ON):
        ds, c, t, part, n = standing(("iron_ore", 40), ("workbench", 1), ("timber_base", 40), ("stone", 40), ups=True)
        window = W.current(t)
        page = L.page(window, n)
        names = [line.name for line in page.lines()]
        assert page.title() == T.name_of(FURNACE) and "Iron Bar >" in names and names == sorted(names, key=str.lower), names
        assert [line.name for line in page.fixed()] == ["Upgrades: 0 of 11 >"]
        next(line for line in page.lines() if line.name == "Iron Bar >").go()
        recipe = window.page
        rows = {line.name: line for line in recipe.lines()}
        assert "Make 1" in rows and "Make 5" in rows and any("all you can" in k for k in rows), list(rows)
        assert "makes 5 Iron Bar" in rows["Make 5"].act()
        names = [line.name for line in page.lines()]
        assert names[0] == "Working: 5 to make >", names
        page.lines()[0].go()
        assert "Stopped" in window.page.lines()[0].act() and [line.name for line in window.page.lines()] == ["Nothing is left to make"]
        part.machine(n).out.put("iron_bar", 2, 4), part.machine(n).out.put("coal", 1, 4)
        assert [line.name for line in page.lines()][:3] == ["Take everything", "Take 2 Iron Bar", "Take 1 Coal"]
        page.lines()[1].act()
        go(ds, 1)
        assert bag(ds)["iron_bar"] == 2
        page.fixed()[-1].go()
        assert window.page.fixed()[-1].name == "< Back"
        bench = put_up_at(t, "workbench")
        page = L.page(window, bench)
        assert isinstance(page, L.BenchPage) and page.fixed()[-1].name.startswith("Everything of tier")
        for line in page.fixed():
            line.go()
            assert window.page.lines() and window.page.title().startswith("Workbench")
            window.page.lines()[0].go()
            assert window.page.lines()
        assert all(isinstance(x, shop_pages.Line) for x in page.lines())
        assert L.page(window, 10 ** 9) is None


def test_choosing_what_goes_in():
    with at_work(), env(**ON):
        ds, c, t = shop_game(((STOVE, 1), ("tough_meat", 5)))
        part, n = S.joined(ds), None
        n = put_up(t, STOVE)
        window = W.current(t)
        found = None
        for recipe, row in C.recipes().items():
            if "stove" in row["by"] and len(row["costs"]) and any(not isinstance(k, str) and len(k) > 1 for k, _ in row["costs"]):
                found = recipe
                break
        i, (keys, need) = next((i, c_) for i, c_ in enumerate(C.recipes()[found]["costs"]) if not isinstance(c_[0], str) and len(c_[0]) > 1)
        for k in keys[:2]:
            ds.giver.give(k, 10.0)
        go(ds, 1)
        page = L.RecipePage(L.StationPage(window, n, part), found, "X")
        kind = L.KindPage(page, i)
        names = [line.name for line in kind.lines()]
        assert names[0] == "Any of them" and len(names) >= 3, names
        kind._pick(keys[1])
        assert page.costs()[i][0] == keys[1] and window.page is page
        kind._pick(None)
        assert page.costs()[i][0] == keys


def test_craft_goes_into_the_queue():
    with at_work(), env(**ON):
        ds, c, t, part, n = standing(("iron_ore", 40), ("timber_base", 40))
        said = t.crafting.start("metal_iron_bar", 2)
        assert "Industrial Furnace makes" in said and t.crafting.job is None and sum(part.machine(n).left().values()) == 2, said
        hand = next(r for r, row in t.crafting.open_here().items() if "hand" in row["by"] and t.crafting.most(r))
        t.crafting.start(hand)
        assert t.crafting.job is not None and "queue" not in t.placing.use(n)


def test_the_cost():
    import time
    with at_work(), env(ALTA_STORAGE="1", ALTA_STATION_WORK="1", ALTA_WINDOW_PAGES="1", ALTA_SHOP_WINDOW="buy"):
        ds, c, t = shop_game(((FURNACE, 12), ("iron_ore", 200), ("workbench", 1), (CABINET, 1)))
        storage.joined(ds)
        part = S.joined(ds)
        put_up_at(t, CABINET)
        for _ in range(12):
            part.start(put_up_at(t, FURNACE), "metal_iron_bar", 2)
        begun = time.perf_counter()
        for _ in range(100):
            for n in part.numbers():
                part._run(part.machine(n), n, 0.01)
        look = (time.perf_counter() - begun) * 10
        bench = put_up_at(t, "workbench")
        begun = time.perf_counter()
        L.page(W.current(t), bench).lines()
        page = (time.perf_counter() - begun) * 1000
        print(f"one look at 12 stations {look:.2f} ms a second of the game, a workbench's page {page:.1f} ms")
        assert look < 12 and page < 250


def test_the_whole_server():
    """A real join: put up, F, a row of the page, the queue, and the world saved with it."""
    from tests.test_trade_play import Started
    more = dict(ALTA_STATION_WORK="1", ALTA_WINDOW_PAGES="1", ALTA_SHOP_WINDOW="buy", ALTA_UPGRADES="1", ALTA_STORAGE="1", ALTA_LEARN="1")
    with Started(**more) as g:
        server = g.server
        t = server.trade
        part = S.of(t)
        assert part is not None
        for key, count in ((FURNACE, 1), ("iron_ore", 20)):
            server.giver.give(key, count) if hasattr(server, "giver") else t.giver.give(key, count)
        g.play(seconds=1.0)
        n = put_up(t, FURNACE)
        g.play(seconds=1.0)
        assert shop_pages.at_thing(t, n), "the page is open"
        g.play(seconds=1.0)
        window = W.current(t)
        assert window.open and isinstance(window.page, L.StationPage)
        assert "makes 2 Iron Bar" in part.start(n, "metal_iron_bar", 2)
        g.play(seconds=2 * C.recipes()["metal_iron_bar"]["seconds"] + 5)
        assert part.machine(n).out.items() == {"iron_bar": 2}, (part.machine(n).dump(), part.speed(n), g.faults.lines)
        part.collect(n)
        g.play(seconds=1.0)
        assert not [x for x in g.faults.lines if "failed" in x or "WORK" in x or "PAGES" in x or "left out" in x or "refused" in x], g.faults.lines


def test_the_file():
    """Leave, come again into the kept world, and start the server anew with its file: the work is where it was, and nothing is doubled."""
    import copy

    from tests.test_world_start import KEPT, Clock, One
    was = dict(os.environ)
    more = {**KEPT, "ALTA_TRADE": "1", **ON}
    try:
        with Clock() as clock:
            v = One("station_work", clock, **more).join()
            t = v.s.trade
            for key, count in ((FURNACE, 1), ("iron_ore", 40)):
                t.giver.give(key, count)
            v.play(None, 1.0)
            n = put_up(t, FURNACE)
            part = S.of(t)
            ore, seconds = C.recipes()["metal_iron_bar"]["costs"][0][1], C.recipes()["metal_iron_bar"]["seconds"]
            part.start(n, "metal_iron_bar", 6)
            v.play(None, seconds + 2)
            v.leave()
            v.join(None)
            v.play(None, 2.0)
            part = S.of(v.s.trade)

            def there(part):
                m = next(iter(part.machines.values()))
                return m.out.count("iron_bar") + sum(m.left().values()), bag(v.s).get("iron_ore", 0)
            assert there(part) == (6, 40 - 6 * ore), (there(part), part.dump())
            v.leave()
            saved = copy.deepcopy(v.file["world"]["parts"][S.PART])
            assert len(saved["machines"]) == 1, saved
            building._data = None
            S._last = S._now = None                      # the server is started anew
            v = One("station_work", clock, **more).join(None)
            v.play(None, 2.0)
            part = S.of(v.s.trade)
            assert there(part) == (6, 40 - 6 * ore), (there(part), part.dump())
            v.play(None, 6 * seconds)
            (n,) = v.s.trade.placing.up
            assert part.machine(n).out.items() == {"iron_bar": 6} and len(part.machines) == 1, part.dump()
            v.leave()
    finally:
        os.environ.clear()
        os.environ.update(was)


# --- the switch off: the same bytes -------------------------------------------------------------------------------------------
def visit(how: str) -> str:
    """Craft by hand, a furnace and its upgrade page, a smelting at it, a cabinet: a check of every byte sent. "bare": the hooks in the other
    files answer what stood there before them, and nothing of this module is joined."""
    import hashlib

    from tests.test_trade_play import Started
    if how == "bare":
        S.joined = S.attach = lambda *a: None
        S.instead = lambda *a: None
        S.why_locked = S.no_blueprint = S.ask_blueprint = lambda *a: ""
        S.acts, S.teaches = lambda *a: False, lambda: False
        materials.plan = lambda t, costs, times=1: T.plan(t.bag, costs, times)
        materials.take_out = lambda t, take: T.take_out(t.bag, take)
        materials.have = lambda t, keys: T.have(t.bag, keys)
    more = {"ALTA_STATION_WORK": "1"} if how == "on" else {}
    with Started(ALTA_WINDOW_PAGES="1", ALTA_SHOP_WINDOW="buy", ALTA_UPGRADES="1", ALTA_STORAGE="1", ALTA_LEARN="1", ALTA_SPAWNS="", ALTA_LIFE="0", **more) as g:
        t = g.server.trade
        for key, count in ((FURNACE, 1), ("iron_ore", 20), ("timber_base", 30), ("stone", 30)):
            t.giver.give(key, count)
        g.play(seconds=1.0)
        n = put_up(t, FURNACE)
        g.play(seconds=1.0)
        t.crafting.start("metal_iron_bar", 2)
        g.play(seconds=2 * C.recipes()["metal_iron_bar"]["seconds"] + 2)
        shop_pages.at_thing(t, n)
        g.play(seconds=2.0)
        sent, check = [b["payload"] for b in g.game.bunches()], hashlib.sha256()
        for data in sent:
            check.update(len(data).to_bytes(4, "little") + data)
        return f"{len(sent)} {sum(map(len, sent))} {check.hexdigest()[:24]}"


def test_off_sends_the_same_bytes():
    import subprocess
    out = {}
    for how in ("bare", "bare", "off", "on"):
        done = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), "--bytes", how], capture_output=True, text=True, timeout=100,
                              env={**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_") or k == "ALTA_WORLD_PACKETS"}, "PYTHONHASHSEED": "0"})
        found = [line for line in done.stdout.splitlines() if line.startswith("SENT")]
        assert found, (how, done.stdout[-400:], done.stderr[-1200:])
        out.setdefault(how, []).append(found[0])
    assert out["bare"][0] == out["bare"][1], "the visit itself is the same every time"
    assert out["off"][0] == out["bare"][0], out
    assert out["on"][0] != out["off"][0], "with it on the page is another one, so the check sees a difference"
    print(out["off"][0])


if __name__ == "__main__" and "--bytes" in sys.argv:
    logging.disable(logging.CRITICAL)
    print("SENT", visit(sys.argv[-1]))
elif __name__ == "__main__":
    chosen = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not chosen or name in chosen):
            try:
                fresh()
                test()
            except Exception:
                import traceback
                traceback.print_exc(limit=-3)
                print("FAILED", name)
                continue
            print("ok", name)
