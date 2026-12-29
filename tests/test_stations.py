"""Fuel, the stations of the world's places, and digging (ds/world/stations.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_stations.py"""
import logging
import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, stations as St, trade as T  # noqa: E402
from tests.test_commands import START, at_work, step  # noqa: E402
from tests.test_crafting import bag, refused, shop_game  # noqa: E402

FIRE, STOVE = "processing_station_campfire", "processing_station_stove_lootable"
GAME = Path(__file__).resolve().parents[2] / "emulator_out" / "swarm4" / "game-side" / "reader" / "out"


class env:
    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        os.environ.update(self.values)

    def __exit__(self, *_):
        for k in self.values:
            os.environ.pop(k, None)


def press(t, button=25, yaw=0.0):
    t.feed_input([], yaw), t.feed_input([button], yaw)


def test_the_numbers_are_the_games():
    """The tables against the printed recipes of the game, where that print is there."""
    d = T.data()
    assert all(k in d["placed"] for k in St.SPECS if "lootable" in k), "every lootable station can be drawn"
    assert all(f in __import__("ds.world.inventory", fromlist=["ITEMS"]).ITEMS for f in St.FUELS)
    printed = GAME / "all_DCR.txt"
    if not printed.is_file():
        print("the numbers: the game's print is not here, only their shape was checked: OK")
        return
    lines = printed.read_text(encoding="utf-8", errors="replace").splitlines()

    def at(n, *words):
        assert all(w in lines[n - 1] for w in words), (n, lines[n - 1].strip(), words)
    at(47000, "BurnTime: 20"), at(46999, "WoodOnly]"), at(46951, "BurnTime: 15"), at(46950, "WoodOnly", "AllFuel")
    at(47242, "AddCraftingSpeedScalar: 4"), at(47173, "BurnTime: 30"), at(34032, "BurnTime: 40"), at(34034, "0.1")
    at(34054, "BurnTime: 50"), at(34055, "0.2"), at(14058, "BurnTime: 60"), at(14059, "0.2"), at(14057, "CoalOnly", "NoWood")
    at(34107, "BurnTime: 180"), at(34109, "0.25"), at(34108, "CokeOnly")
    at(39532, "TEMP_FuelSlotCount: 1"), at(39533, "WoodOnly"), at(39530, "TEMP_FuelAlwaysBurns: true"), at(39531, "0.0333")
    at(39403, "TEMP_FuelSlotCount: 2"), at(39404, "CokeOnly"), at(39656, "TEMP_FuelSlotCount: 4"), at(39821, "TEMP_FuelSlotCount: 4")
    at(39822, "WoodOnly"), at(40025, "TEMP_FuelSlotCount: 1"), at(40026, "WoodOnly"), at(40098, "TEMP_FuelSlotCount: 4")
    at(40099, "NoWood"), at(40570, "TEMP_FuelSlotCount: 2"), at(39980, "TEMP_FuelSlotCount: 2")
    assert "TEMP_RequiredFuelTypes" not in lines[39656] and "TEMP_RequiredFuelTypes" not in lines[40570]   # any fuel
    stui = (GAME / "all_STUI.txt").read_text(encoding="utf-8", errors="replace")
    for kind, (item, scalar) in St.SUBSTANCES.items():
        name = "STUI_MiningSubstance_" + {"rock": "Rock", "rock_t2": "Rock_T2", "rock_t3": "Rock_T3", "rock_t4": "Rock_T4",
                                          "pure_iron": "PureIron"}.get(kind, kind.title())
        block = stui[stui.index("#### " + name):][:700]
        assert f"MiningRemovalScalar: {scalar:g}" in block, (kind, block)
    print(f"{len(St.FUELS)} fuels, {len(St.SPECS)} stations and {len(St.SUBSTANCES)} kinds of ground as the game's files say: OK")


def test_what_fits():
    assert St.fits(FIRE, "timber_base") and St.fits("processing_station_kiln", "timber_base")
    assert not St.fits("processing_station_stove", "timber_base") and St.fits("processing_station_stove", "lumber_base")
    assert not St.fits("processing_station_industrial_furnace", "timber_base") and St.fits("processing_station_industrial_furnace", "coal")
    assert St.fits("processing_station_blast_furnace", "coke") and not St.fits("processing_station_blast_furnace", "coal")
    assert St.fits("processing_station_saw_mill", "charcoal") and not St.fits("processing_station_saw_mill", "timber_special_oak")
    assert not St.fits(FIRE, "coal") and not St.fits("processing_station_stamp_mill", "coal") and not St.fits(FIRE, "stone")
    assert St.needs_fuel(FIRE) and not St.needs_fuel("processing_station_saw_pedal_powered") and not St.needs_fuel("workbench")
    for key, word in (("processing_station_campfire_a_lootable", "campfire"), ("processing_station_blast_furnace_lootable", "blast_furnace"),
                      ("processing_station_industrial_furnace_lootable", "furnace"), ("processing_station_primitive_furnace_lootable", "furnace"),
                      ("processing_station_stamp_mill_double_lootable", "stamp_mill"), ("processing_station_saw_pedal_powered_lootable", "pedal_saw"),
                      (STOVE, "stove"), (FIRE, "campfire")):
        assert St.word(key) == word, (key, St.word(key))
    from ds.world.crafting import recipes
    made_at = {b for r in recipes().values() for b in r["by"]}
    assert {s.word for s in St.SPECS.values()} <= made_at, {s.word for s in St.SPECS.values()} - made_at
    print("wood into a campfire and not into a stove, coke into the blast furnace; the lootable stations have their word: OK")


def test_a_fire_burns():
    fire = St.Fire(St.SPECS[FIRE], 0.0)
    assert fire.work(10, 0.0) is None and fire.speed(0.0) == 0.0             # no fuel: the game's speed 0
    assert fire.put("timber_base", 5) == 5 and fire.put("timber_base", 200) == 95, "one slot, one stack of 100"
    assert fire.work(10, 0.0) == 10 and fire.count() == 99 and fire.active == "timber_base"
    fire.advance(10.0)
    assert fire.burnt == 10 and fire.work(30, 10.0) == 30                    # the half piece, one whole, and half of a third
    fire.advance(40.0)
    assert fire.count() == 98 and fire.active is None, "two pieces for 40 seconds of cooking"
    idle = St.Fire(St.SPECS[FIRE], 0.0)
    idle.put("timber_base", 2)
    idle.advance(599.0)
    assert idle.count() == 1 and idle.active == "timber_base", "a campfire that cooks nothing burns a piece in 10 minutes"
    idle.advance(601.0)
    assert idle.count() == 0 and idle.active == "timber_base" and idle.burnt < 0.1
    stove = St.Fire(St.SPECS["processing_station_stove"], 0.0)
    stove.put("coal", 1)
    stove.advance(1000.0)
    assert stove.count() == 1 and stove.active is None, "a stove burns only while something is made"
    assert stove.work(60, 1000.0) == 50.0 and stove.speed(1000.0) == 1.2     # coal: +0.2
    assert stove.work(600, 1000.0) is None
    oak = St.Fire(St.SPECS[FIRE], 0.0)
    oak.put("timber_special_oak", 1)
    assert oak.work(100, 0.0) == 20.0 and oak.speed(0.0) == 5.0              # oak: five times as fast
    mixed = St.Fire(St.SPECS["processing_station_stove"], 0.0)
    mixed.put("coke", 1), mixed.put("lumber_base", 1)
    assert sorted(mixed.slots) == [0, 1] and abs(mixed.work(240, 0.0) - (180 + 15)) < 1e-6   # 180 s of coke make 225, the lumber 15
    again = St.Fire(St.SPECS[FIRE], 0.0)
    again.load(fire.dump())
    assert again.dump() == fire.dump()
    print("fuel burns by its seconds, good fuel is faster, none is speed 0: OK")


def test_off_without_the_setting():
    with at_work():
        ds, c, t = shop_game(((FIRE, 1), ("tough_meat", 1)))
        assert St.attach(t) is None and not hasattr(t, "stations") and "_next" not in vars(t.crafting)
        refused(lambda: __import__("ds.world.storage", fromlist=["camp"]).camp(t, "fuel"), "ALTA_STATIONS=1")
        c.answer("/place campfire")
        press(t)
        step(ds.world, 60)
        assert bag(ds) == {"cooked_food_charred_meat": 1}                   # as before: no fuel is asked for
    print("without ALTA_STATIONS nothing is touched: OK")


def test_cooking_needs_wood():
    from ds.world import storage
    with at_work(), env(ALTA_STATIONS="1"):
        ds, c, t = shop_game(((FIRE, 1), ("tough_meat", 2), ("timber_base", 3), ("coal", 1)))
        made = St.attach(t)
        said = ds.panels.chat.lines
        c.answer("/place campfire")
        (fire, _), = t.placing.up.items()
        assert made.needs_fuel(fire) and made.speed(fire) == 0.0
        c.answer("/craft charred meat 2")                                    # it starts to cook, and stands still
        assert t.crafting.job is not None and any("has no fuel" in line for line in said), said
        step(ds.world, 120)
        assert "cooked_food_charred_meat" not in bag(ds) and t.crafting.job.left == 2
        refused(lambda: storage.camp(t, "fuel coal"), "does not go into")
        press(t)                                                             # F again: one piece of wood out of the backpack
        assert bag(ds)["timber_base"] == 2 and "Put 1 Wood into" in said[-1], said
        from ds.world.crafting import recipes
        seconds = t.crafting.job.seconds
        step(ds.world, seconds + 1)
        assert bag(ds).get("cooked_food_charred_meat") == 1, bag(ds)
        assert made.speed(fire) == 1.0 and "Wood burns" in storage.camp(t, "fuel")   # the same piece: 20 s for two of 10 s
        step(ds.world, seconds + 1)
        assert bag(ds).get("cooked_food_charred_meat") == 2 and t.crafting.job is None, bag(ds)
        assert "Fuel (1 slot, takes Wood" in storage.camp(t, "fuel")
        assert "Put 2 Wood" in storage.camp(t, "fuel wood 2") and "timber_base" not in bag(ds)
        t.feed_input([], 0.0), t.feed_input([84], 0.0)                       # P: not with fuel in it
        assert fire in ds.world.things and "ake the fuel out" in said[-1], said
        back = storage.camp(t, "fuel take")
        assert "Out of Campfire" in back
        step(ds.world, 1)
        assert bag(ds)["timber_base"] >= 1
        saved = made.dump()
        assert isinstance(saved["fires"], dict)
        t.feed_input([], 0.0), t.feed_input([84], 0.0)
        assert fire not in ds.world.things and "Campfire is down" in said[-1], said
    print("a campfire cooks only with wood in it; F feeds it; P only when it is empty: OK")


def test_fuel_is_kept():
    with at_work(), env(ALTA_STATIONS="1"):
        ds, c, t = shop_game(((FIRE, 1), ("timber_base", 9)))
        made = St.attach(t)
        c.answer("/place campfire")
        (fire, _), = t.placing.up.items()
        made.add_fuel(fire, "wood", 9)
        saved = made.dump()
        (where, kept), = saved["fires"].items()
        assert where.startswith(FIRE + "@") and kept["slots"] == {"0": ["timber_base", 9.0]}
        ds2, c2, t2 = shop_game(((FIRE, 1),))
        other = St.attach(t2)
        other.load(saved)
        c2.answer("/place campfire")                                         # the same spot: the same fire
        (fire2, _), = t2.placing.up.items()
        assert other.fire(fire2).count() == 9 and not other.kept
    print("the fuel of a station is kept by where it stands: OK")


def outpost(kind="Outpost_Armor", at=None, yaw=0.0, source="dealt"):
    at = at or (START[0] + 3000.0, START[1], START[2])
    return SimpleNamespace(key="armor 1", name="Armor", what="outpost", kind=kind, shop=None, tier=1, at=at, yaw=yaw,
                           reach=3000.0, source=source)


def test_the_stations_of_a_place():
    plans = St.layouts()
    if not plans:
        print("the stations of a place: the layouts file is not here, not checked: OK")
        return
    assert len(plans) > 50 and {r[0] for r in plans["Outpost_Armor"]} == {STOVE, "processing_station_stove_c_lootable"}
    assert all(k in plans for k in St.CAMPS.values()), [k for k in St.CAMPS.values() if k not in plans]
    assert St.turned((100.0, 200.0), 90.0, 10.0, 0.0) == (100.0, 210.0)
    with at_work(), env(ALTA_STATIONS="1"):               # the fuel switch alone stands nothing: nothing new is sent
        ds, c, t = shop_game()
        ds.world.outposts = SimpleNamespace(places=[outpost()])
        made = St.attach(t)
        before = set(ds.world.things)
        t.feed_input([], 0.0)
        assert made.most == 0 and set(ds.world.things) == before and not made.standing
    with at_work(), env(ALTA_STATIONS="1", ALTA_STATIONS_MOST="8"):
        ds, c, t = shop_game((("tough_meat", 1), ("lumber_base", 2)))
        ds.world.outposts = SimpleNamespace(places=[outpost()])
        made = St.attach(t)
        before = set(ds.world.things)
        t.feed_input([], 0.0)
        new = set(ds.world.things) - before
        assert len(new) == 2 and set(made.standing) == new and not t.placing.up, "they are not the player's"
        (name, numbers), = made.stood.items()
        where = {n: ds.world.things[n].place for n in new}
        lay = {r[0]: r for r in plans["Outpost_Armor"]}
        for n in new:
            key = made.standing[n][0]
            assert math.dist(where[n][:2], (outpost().at[0] + lay[key][1], outpost().at[1] + lay[key][2])) < 0.2
        stove = next(n for n in new if made.standing[n][0] == STOVE)
        x, y, z = where[stove]
        ds.world.player.position = (x - 200.0, y, z)
        assert t.placing.near() == stove and "Iron Stove" in t.placing.greeting(stove)
        assert t.crafting.stations().get("stove") == stove
        refused(lambda: t.placing.take(stove), "belongs to this place")
        said = t.placing.use(stove)
        assert "Fuel (2 slots" in said and "no fuel in it" in said, said
        assert "Put 2 Lumber" in made.add_fuel(stove, "lumber", 2)
        ds.world.player.position = (x + 30_000.0, y, z)                      # far away: they go, the fuel is remembered
        step(ds.world, 2)
        t.feed_input([], 0.0)
        assert not made.standing and not (set(ds.world.things) & new) and len(made.kept) == 1
        ds.world.player.position = (x - 200.0, y, z)
        step(ds.world, 2)
        t.feed_input([], 0.0)
        stove = next(n for n, s in made.standing.items() if s[0] == STOVE)
        assert made.fire(stove).count() == 2 and not made.kept
    with at_work(), env(ALTA_STATIONS="1", ALTA_STATIONS_MOST="1"):
        ds, c, t = shop_game()
        ds.world.outposts = SimpleNamespace(places=[outpost()])
        made = St.attach(t)
        t.feed_input([], 0.0)
        assert len(made.standing) == 1
    with at_work(), env(ALTA_STATIONS="1", ALTA_STATIONS_MOST="8"):         # a bandit camp borrows a small place of the game
        ds, c, t = shop_game()
        camp = SimpleNamespace(name="loggers", middle=(START[0] + 4000.0, START[1]), over=False)
        ds.world.life = SimpleNamespace(step=lambda *a: None, managers=[SimpleNamespace(camp=camp, stand=[camp])])
        made = St.attach(t)
        t.feed_input([], 0.0)
        assert [s[0] for s in made.standing.values()] == ["processing_station_saw_pedal_powered_lootable"]
    print("the stoves of an outpost stand where its layout says, can be used, and stay: OK")


def test_digging():
    from ds.world import storage
    with at_work(), env(ALTA_DIG="anywhere"):
        ds, c, t = shop_game((("pickaxe_t1", 1),))
        made = St.attach(t)
        dig = made.dig
        assert "_next" not in vars(t.crafting), "ALTA_DIG alone does not touch the stations"
        tools = dig.tools()
        assert tools["pickaxe_t2"] == {"strength": 3.0, "size": 0.5, "yield": 0.15, "tier": 2} and len(tools) == 4
        assert dig.box(0.0) == 32.0 and dig.box(1.0) == 128.0                # 20 x 40 x 40 of pieces 10 wide
        carved, got = dig.mined("rock", tools["pickaxe_t1"])
        assert abs(carved - 28.8) < 1e-9 and got == {} and abs(dig.rest["stone"] - 0.576) < 1e-9
        carved, got = dig.mined("rock", tools["pickaxe_t1"])
        assert got == {"stone": 1.0} and abs(dig.rest["stone"] - 0.152) < 1e-9        # the rest is kept, as in the game
        dig.rest.clear()
        assert dig.mined("rock_t4", tools["pickaxe_t1"])[0] < 1.1 < 100 < dig.mined("rock_t4", tools["pickaxe_t4"])[0]
        dig.rest.clear()
        carved, got = dig.mined("copper", tools["pickaxe_t2"])                # 72 pieces x 0.6 x 0.07 x 1.15
        assert abs(carved - 43.2) < 1e-9 and got == {"copper_ore": 3.0}
        assert dig.mined("dirt", tools["pickaxe_t4"])[1] == {}
        dig.rest.clear()
        dig.ground = lambda x, y: "rock"
        heard = []

        def hear(what, facts):
            heard.append((what, facts))
        events.listen(hear)
        try:
            first = storage.camp(t, "dig")
            assert "0.58 of the next Stone" in first, first
            assert "Dug out 1 Stone" in storage.camp(t, "dig")
        finally:
            events.forget(hear)
        step(ds.world, 1)
        assert bag(ds).get("stone") == 1, bag(ds)
        assert [(w, f["item"], f["source"], f["tool"]) for w, f in heard if w == "gather"] == [("gather", "stone", "mine", "pickaxe_t1")]
        dig.dug[dig.square(*dig.spot())][0] = St.IN_A_SQUARE
        refused(lambda: storage.camp(t, "dig"), "dug out")
        anim = SimpleNamespace(on_blow=None)
        ds2, c2, t2 = shop_game((("pickaxe_t3", 1),))
        other = St.attach(t2, anim)
        other.dig.ground = lambda x, y: "rock_t3"
        for _ in range(3):
            anim.on_blow("pickaxe_t3")
            step(ds2.world, 1)
        anim.on_blow("fists"), step(ds2.world, 1)
        assert bag(ds2).get("stone_t3", 0) >= 3, (bag(ds2), ds2.panels.chat.lines)
        kept = other.dump()["dig"]
        assert set(kept["rest"]) <= {"stone_t3"}
        ds3, c3, t3 = shop_game((("stone", 1),))
        St.attach(t3)
        refused(lambda: storage.camp(t3, "dig"), "no pickaxe")
    with at_work(), env(ALTA_DIG="1"):
        ds, c, t = shop_game((("pickaxe_t1", 1),))
        made = St.attach(t)
        t.placing.land = SimpleNamespace(at=lambda x, y: 100.0, slope=lambda x, y: 2.0)
        refused(lambda: storage.camp(t, "dig"), "soft earth")
        t.placing.land = SimpleNamespace(at=lambda x, y: 100.0, slope=lambda x, y: 30.0)
        kinds = {made.dig.ground(START[0] + i * St.SQUARE, START[1]) for i in range(200)}
        assert kinds <= {k for k in St.VEINS if made.dig._item_tier(St.SUBSTANCES[k][0]) <= 4} and "rock" in kinds
        assert made.dig.ground(*START[:2]) == made.dig.ground(*START[:2])
        assert storage.camp(t, "dig")
    with at_work():
        ds, c, t = shop_game((("pickaxe_t1", 1),))
        assert St.attach(t) is None
        refused(lambda: storage.camp(t, "dig"), "ALTA_DIG=1")
    print("digging: the game's amounts for each pickaxe and ground, the rest kept, by chat and by a swing: OK")


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
    print("ALL OK")
