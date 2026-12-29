"""Where the crafting parts of swarm 13 meet, with all its switches on as the owner sets them (swarm13_switches.bat on top of
run_everything.bat): logs in a station's queue, quality and pelts at the workbench, a Workshop, fuel and upgrades, selling.
`python tests/test_stations_joined.py [part of a name]`"""
import json
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_more, building, crafting as C, gear, named_wood as N, stations, station_work as S, timber as T, upgrades as U  # noqa: E402
from ds.world.trade import name_of  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_gear import one, pay  # noqa: E402
from tests.test_log_holder import WOOD, Yard  # noqa: E402

BAT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switches/swarm13_switches.bat")
P = "processing_station_"
SAW, KILN = P + "saw_mill", P + "kiln"
OAK = {"CraftingOutput_Log_IsOak": 1.0, N.NAMED: 1.0}


def new() -> dict:
    return dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', open(BAT, encoding="utf-8").read(), re.M))


class All(Yard):
    def __init__(self, **more):
        quiet = {k: "0" for k in ("ALTA_POSSE", "ALTA_EVENTS", "ALTA_INVASION", "ALTA_FINDS", "ALTA_ANIMAL_LANDS", "ALTA_BANDIT_CAMPS",
                                  "ALTA_WANDERERS", "ALTA_BANDITS")}
        super().__init__(**{**new(), **quiet, "ALTA_SAVE": "0", **more})

    def __enter__(self):
        from ds.world import gameplay
        gameplay._last = None
        gameplay._kept.clear()
        S._last = None
        super().__enter__()
        self.trade = self.server.trade
        self.work = S.of(self.trade)
        assert self.work is not None and S.has("queue")
        return self


def test_named_logs_keep_their_kind_in_the_queue():
    with All(ALTA_LEARN="0") as g:
        n, part, t = g.put(SAW, 200, 0), g.work, g.trade
        for stats in (OAK, OAK, {}):
            g.log(stats=stats)
        special = T.Piece(g.t.logs[0].pos, 0.0, ["log", 60.0, [[WOOD + "_Special_YellowPine", 1, {}]]])
        g.t.logs.append(special)
        t.crafting.start("processed_lumber_log", 4)      # as the chat and the pages do
        machine = part.machine(n)
        used = [lane.used for lane in machine.lanes] + [u for _, each in machine.queue for u in each]
        assert not g.t.logs and sorted(k for u in used for k in u) == ["log", "log_named_oak", "log_named_oak", "log_special_yellow_pine"], used
        again = S.Machine.load(SAW, json.loads(json.dumps(machine.dump())))
        assert again.dump() == machine.dump(), "saved"
        g.trade.rng = random.Random(3)
        U.of(t).levels[n] = 7                            # +40 % named wood, +25 % yield
        lane = next(x for x in (*machine.lanes, *(S.Lane("processed_lumber_log", u) for u in used)) if "log_named_oak" in x.used)
        rolls = [part.result(n, lane) for _ in range(200)]
        assert {r["lumber_base"] for r in rolls} == {100.0}, "80 x 1.25, once"
        assert 2.2 < sum(r.get("timber_special_oak", 0) for r in rolls) / 200 < 3.4, "2 % x 1.4 of 100"
        part.stop(n, "processed_lumber_log")
        g.play(seconds=1.0)
        bag = g.bag()
        assert (bag["log"], bag["log_named_oak"], bag["log_special_yellow_pine"]) == (1, 2, 1) and machine.empty(), bag
        t.crafting.start("processed_lumber_log", 4)      # and in again, now out of the backpack
        g.play(seconds=0.5)
        assert not [k for k in g.bag() if k.startswith("log")]
        assert not g.faults.lines, g.faults.lines


def test_an_ancient_log_is_legendary_at_the_saw():
    stats = S.log_stats("log_special_oak")
    assert stats == {N.NAMED: 1.0, "CraftingOutput_Log_IsOak": 1.0, N.LEGENDARY: 1.0} and N.LEGENDARY not in S.log_stats("log_named_oak")
    table = "LootTable_CraftingRecipe_ProcessedLumber_Log_Top"
    got = S.rolled(table, 20000, random.Random(1), 1, stats)
    assert 1300 < got["timber_special_oak"] < 1700, got  # READ: 7.5 % and not 2 %
    os.environ["ALTA_NAMED_WOOD"] = "1"
    try:
        assert N.stats_of({"log_special_oak": 1}) == stats and N.stats_of({"log": 1}) is None
        steps = [["log", 1, [[WOOD + "_Special_Oak", 1, {}]]]]
        assert N.key_of(steps[0]) == "log_special_oak" and N.words(steps) == "1 logs" and N.key_of(["log", 1, []]) == "log"
    finally:
        del os.environ["ALTA_NAMED_WOOD"]


def test_the_sawmill_works_one_lane_at_a_time():
    with All(ALTA_LEARN="0") as g:
        n, part = g.put(SAW, 200, 0), g.work
        g.give("log", 1), g.give("log", 1), g.give("log", 1)
        part.start(n, "processed_lumber_log", 3)
        machine = part.machine(n)
        assert len(machine.lanes) == 2 and part.seconds_left(machine, n) == 3600.0
        part._run(machine, n, 1000.0)
        assert [lane.done for lane in machine.lanes] == [1000.0, 0.0]
        part._run(machine, n, 300.0)
        assert [lane.done for lane in machine.lanes] == [100.0, 0.0] and machine.out.items()["lumber_base"] == 80


def test_fuel_and_upgrades_add_up():
    fire = stations.Fire(stations.SPECS[KILN], 0.0)
    fire.slots = {0: ["timber_special_oak", 9.0]}
    assert abs(fire.work(52.0, 0.0, 0.2) - 10.0) < 1e-6, "oak and +20 %: 5.2 times"
    for work in ("0", "1"):                              # crafted by hand at the station, and by the station itself: the same sum
        with All(ALTA_LEARN="0", ALTA_STATIONS="1", ALTA_STATION_WORK=work, ALTA_BUILD_MORE="0") if work == "1" else Old() as g:
            n, t = g.put(KILN, 200, 0), g.server.trade
            U.of(t).levels[n] = 2                        # +25 %
            fire = stations.of(t).fire(n)
            fire.slots = {0: ["timber_special_oak", 9.0]}
            recipe = next(k for k, r in C.recipes().items() if r["by"] == ["kiln"])
            seconds = C.recipes()[recipe]["seconds"]
            if work == "0":
                took = stations.of(t).piece(t.crafting, C.Job(recipe, 1, seconds))
                assert abs(took - seconds / 5.25) < 1e-6, (took, seconds)
            else:
                assert abs(g.work.speed(n) + stations.FUELS["timber_special_oak"].faster - 5.25) < 1e-9
                assert abs(g.work.burns(n) - 0.5) < 1e-9, "READ: a kiln burns half as fast"


class Old(Yard):
    """run_everything.bat with fuel, without swarm 13."""

    def __init__(self):
        super().__init__(ALTA_STATIONS="1", ALTA_LEARN="0")


def test_a_workshop_counts_once():
    with All(ALTA_LEARN="0") as g:
        n, t = g.put(KILN, 200, 0), g.trade
        b = t.placing.building
        b.claims = lambda: [building.Claim("ranch", g.server.world.things[n].place, 0.0, None)]
        b.building_at = lambda *a, **k: ["Workshop"]
        b.on_claim = lambda claim: [(1, "building_workshop")]
        assert build_more.ingenuity(g.server.world, n)
        assert g.work.speed(n) == 1.2 and abs(g.work.burns(n) - 0.45) < 1e-9
        recipe = next(k for k, r in C.recipes().items() if r["by"] == ["kiln"])
        pay(g, recipe)
        t.crafting.start(recipe)
        assert t.crafting.job is None and g.work.machine(n).lanes, "the queue makes it, build_more's own sum is not asked"
        # the other way to craft: added to the upgrades, not multiplied
        U.of(t).levels[n] = 2
        assert abs(build_more.speed(t, C.Job(recipe, 1, 12.5), 12.5 / 1.25) - 12.5 / 1.45) < 1e-9


def test_quality_and_a_pelt_at_the_same_bench():
    with All(ALTA_LEARN="0", ALTA_DURABILITY="1") as g:
        s, bench = g.server, g.put("workbench", 200, 0)
        pay(g, "coat_t4_rare", ["bear_pelt"])
        g.go(bench), g.tap()
        rows = g.rows()
        assert "Make things here >" in rows and "Make a piece with a pelt >" in rows and "Repair your gear >" in rows, rows
        g.click("Make things here")
        assert any(r.startswith("Rare " + name_of("coat_t4")) for r in g.rows()), g.rows()
        said = g.trade.crafting.start("coat_t4_rare", 1, picked=["bear_pelt"])
        assert "Making" in said, said
        g.play(seconds=25.0)
        coat = one(g, "coat_t4")
        assert s.gear.record(coat, "coat_t4") == {"q": 2, "m": ["bear_pelt", "Coat"]} and "bear_pelt" not in g.bag()


def test_a_pelt_in_the_cabinet():
    from ds.world import gear_page, materials, storage
    with All(ALTA_LEARN="0") as g:
        bench, box = g.put("workbench", 200, 0), g.put("storage_crate", 200, 300)
        g.server.world.player.position = g.home
        storage.of(g.trade).box(box).put("bear_pelt", 1, 40)
        assert materials.have(g.trade, "bear_pelt") == 1 and "bear_pelt" not in g.bag()
        g.go(bench), g.tap()
        page = gear_page._page_class()["pelts"](g.window, bench, None)
        line = next(x for x in page.lines() if x.name.startswith(name_of("coat_t4")))
        line.go()
        assert g.window.page.lines()[0].name == "With " + name_of("bear_pelt"), [x.name for x in g.window.page.lines()]


def test_the_price_in_the_words_is_what_is_paid():
    from ds.world.purse import CURRENCY
    with All(ALTA_LEARN="0", ALTA_DURABILITY="1") as g:
        s, coins = g.server, CURRENCY["coins"]
        g.give("coat_t4"), g.give("coat_t4")
        s.gear.put(one(g, "coat_t4"), "coat_t4", {"q": 2, "w": [150.0, 300.0]})
        g.go(g.keeper), g.tap(), g.click("Sell your things")
        name = next(r for r in g.rows() if name_of("coat_t4") in r)
        said = float(re.search(r"for ([\d,.]+) coins", name).group(1).replace(",", ""))
        before = s.panels.purse.amounts.get(coins, 0.0)
        g.click(name)
        paid = s.panels.purse.amounts[coins] - before
        assert abs(paid - said) < 0.006 and "coat_t4" not in g.bag(), (name, paid)
        s.trade.shops.buyback()
        g.play(seconds=1.0)
        assert abs(s.panels.purse.amounts[coins] - before) < 0.006
        assert sorted(s.gear.quality(r[0]) for r in s.world.bag.slots.values() if r[1] == "coat_t4") == [0, 2]


def test_a_long_name_does_not_hide_the_price():
    from ds.world import trading
    from ds.world.shop_pages import LETTERS
    os.environ["ALTA_SHOP_RULES"] = "1"
    try:
        long, price = trading.sell_words("1 Recipe: Lever Action Rifle Long Ammo Tube", 1234.5)
        assert long.endswith("..,  for 1,234.50 coins".replace("  ", " ")) and long.startswith("1 Recipe") and len(long) <= LETTERS and price == 0.0, long
        assert trading.sell_words("20 Wood", 2.0)[0] == "20 Wood, for 2.00 coins"
    finally:
        del os.environ["ALTA_SHOP_RULES"]


if __name__ == "__main__":
    run(globals())
