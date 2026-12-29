"""Swarm 13, round 2, checker 1: nothing is lost, doubled or stuck over a save, a restart and a switch that goes off and on. Offline: no game.
Standalone: python tests/test_check1_saves.py [part of a name]"""
import copy
import math
import os
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import animals_kept, away, big_chests, extra_count, loot as L, more_chests, overflow, town_chests as C, trading_stand  # noqa: E402
from tests.test_round2_w5 import POST, TOWN, Red, big, fill, go, quiet, wear  # noqa: E402
from tests.test_trade_play import F, Started  # noqa: E402

BAG = "inventory_expansion_mining_legendary"


def fresh(old):
    """The chests of the settlements as the next run of the server makes them, out of a save."""
    made = C.TownChests(old.world, old.loot, old.outposts, old.seed)
    made.server = old.server
    return made


# --- the chests of the settlements ---------------------------------------------------------------------------------------
def test_a_ships_treasure_stays_taken_while_its_switch_is_off():
    with Started(ALTA_MORE_CHESTS="ship", **TOWN) as g:
        chests = g.server.world.town_chests
        one, two = [p for p in chests.places if p.kind in more_chests.WRECKS][:2]
        for place in (one, two):
            chests._make(place, chests.clock())
        spot = lambda made, place: next((s for s in made.spots[place.key] if s.key == "ship"), None)  # noqa: E731
        spot(chests, one).emptied(chests.clock())        # taken
        left = spot(chests, two)                         # something had to stay in it
        left.box = L.Box("Ship's Treasure", "x", holds={"gold_bar": 1.0})
        left.box.kind = more_chests.SHIP
        saved = chests.dump()
        assert "ship" in saved["places"][one.key] and saved["places"][two.key]["ship"]["holds"] == {"gold_bar": 1.0}
        os.environ["ALTA_MORE_CHESTS"] = ""
        off = fresh(chests)
        off.load(copy.deepcopy(saved))
        for place in (one, two):
            off._make(place, off.clock())
            assert spot(off, place) is None
        kept = off.dump()
        os.environ["ALTA_MORE_CHESTS"] = "ship"
        on = fresh(chests)
        on.load(kept)
        for place in (one, two):
            on._make(place, on.clock())
        assert spot(on, one).n == 1 and spot(on, one).again > on.clock(), "taken is taken: it does not come at once a second time"
        assert spot(on, two).box is not None and spot(on, two).box.holds == {"gold_bar": 1.0}, "what stayed in it is not lost"
        assert on.dump()["places"][one.key]["ship"]["n"] == 1
        quiet(g)


def test_one_damaged_row_does_not_fill_every_chest_again():
    with Started(**TOWN) as g:
        chests = g.server.world.town_chests
        one, two = chests.places[:2]
        good = {"n": 2, "gone": False, "again": 300.0}
        full = {**good, "kind": "chest_small", "holds": {"stone": 3.0}, "extras": {}}
        saved = {"seed": chests.seed, "kills": {one.key: 4, two.key: "x"},
                 "places": {one.key: {"generic:0": good, "generic:1": {"n": "x"}, "generic:2": 7, "generic:3": {**good, "again": math.nan},
                                      "generic:4": {**full, "holds": {"stone": "many"}}, "generic:5": full}, two.key: 3}}
        made = fresh(chests)
        made.load(saved)
        assert made.kills == {one.key: 4}
        rows = made.dump()["places"]
        assert set(rows) == {one.key} and set(rows[one.key]) == {"generic:0", "generic:4", "generic:5"}, rows
        assert rows[one.key]["generic:0"]["n"] == 2 and rows[one.key]["generic:5"]["holds"] == {"stone": 3.0}
        assert "holds" not in rows[one.key]["generic:4"]


# --- the worn extra bag and the shop with the game's own rules -------------------------------------------------------------
def test_what_is_sold_out_of_the_extra_bag_is_paid():
    from ds.world import trade as T
    for rules in ("buy", "sell"):
        with Started(ALTA_CARRY="bag", ALTA_EQUIPMENT="1", ALTA_MONEY="5", ALTA_SHOP_WINDOW=rules) as g:
            s = g.server
            worn, bag, shops = wear(g), s.world.bag, s.trade.shops
            shops._here = lambda: 1
            shops.sold.clear()
            fill(g)
            g.say("/give clay 30", 1.0)
            bag.slots.clear()
            worn.pouch().by_hand.add("clay")
            assert extra_count.count(bag, ("clay",)) == 30 and "clay" not in g.bag()
            each = T.data()["prices"]["clay"]["sell"]
            had = s.panels.purse.amounts.get(849, 0.0)
            assert "Sold" in shops.sell("clay", 10), rules            # all of it lies in the extra bag
            bag.slots[9] = (99001, "clay", 4.0)
            assert "Sold" in shops.sell("clay", 10), rules            # some here, some there
            assert T.have(bag, "clay") == 14
            assert abs(s.panels.purse.amounts[849] - had - 20 * each) < 0.03, (rules, had, s.panels.purse.amounts, each)
            assert sum(row[1] for row in shops.sold) == 20
            quiet(g)


# --- the trading post ------------------------------------------------------------------------------------------------------------
def test_an_offer_that_has_no_place_stays_an_offer():
    with Started(**POST) as g:
        s, stand = g.server, trading_stand._now
        g.say("/clearinventory")
        g.say("/give stone 20", 1.0)
        stand.offer("stone", 20, 0)

        def full(*_a, **_k):
            raise ValueError("the backpack has no room for it")

        def crowded(*_a, **_k):
            raise ValueError("the messages have no room for one more thing")
        give, drop, stand.trade.giver.give = stand.trade.giver.give, stand.trade.loot.drop, full
        stand.trade.loot.drop = crowded
        try:
            stand.back(stand.offers[0])
        except ValueError:
            pass
        assert stand.offers == [["stone", 20, 0]], "neither in the backpack nor at the feet: it is still offered"
        stand.trade.loot.drop = drop
        assert "at your feet" in stand.back(stand.offers[0]) and not stand.offers
        stand.trade.giver.give = give


# --- scenes and animals ------------------------------------------------------------------------------------------------------------
def test_the_bones_of_a_scene_are_not_saved_until_somebody_took_of_them():
    from ds.world.local_world import LocalWorld
    from tests.test_animal_scenes import event_of, made, started
    with started("birds") as g:
        s, birds = g.server, event_of(g, "birds")
        made(g, birds, {"night": False, "zone": "north_coast", "biome": frozenset()})
        number = birds.camp.chest
        box = s.loot.boxes[number]
        keeper = LocalWorld({})
        keeper.placing, keeper.loot = None, s.loot
        named = lambda: [row for row in keeper.snapshot()["containers"] if row["name"] == "Bones"]  # noqa: E731
        assert not named(), "a heap nobody touched is the scene's: saved it would lie there for ever"
        box.holds["bone"] -= 1
        assert len(named()) == 1, "what somebody opened is kept, as the chest of a camp is"


def test_damaged_animals_stop_nothing():
    from tests.test_animals_kept import LAND, Clock, One
    with Clock() as clock:
        v = One("check1odd", clock, **LAND, ALTA_ANIMALS_KEPT="1").join(seconds=5.0)
        life = v.world.life
        good = animals_kept.dump(life)
        for bad in (None, 5, {"a": 1}, "abc"):
            life.animals_read, life.animals_to_come = False, None
            animals_kept.load(life, {**good, "animals": bad})
            v.world.at(v.world.clock, lambda: animals_kept.put_back(life))
            v.play(None, 0.5)
            assert not v.s.world_errors, (bad, v.s.world_errors)
            assert isinstance(animals_kept.dump(life)["animals"], list)


# --- the hours away --------------------------------------------------------------------------------------------------------------------
def test_an_old_absence_is_not_given_again():
    """ALTA_AWAY on, off for a visit, on again: how long the player was out before that visit is over and done with."""
    def server(age, clock):
        return SimpleNamespace(world=SimpleNamespace(clock=clock), world_ready=(), keeper=SimpleNamespace(age=age))
    one = away.Away(server(100.0, 5000.0))
    one.last = 1000.0
    saved = one.dump()
    assert saved["alone"] == 4000.0
    for age, hours in ((5100.0, 4000.0), (9000.0, 0.0)):              # at once; after a visit without the switch
        two = away.Away(server(age, 0.0))
        two.load(dict(saved))
        assert two.alone == hours, (age, two.alone)
    two.load({"alone": 50.0})
    assert two.alone == 50.0, "a file from before"
    for bad in ({"alone": "x"}, [1], 7):
        two.load(bad)
        assert two.alone == 0.0, bad


# --- the five seconds beside the others who hold F -------------------------------------------------------------------------------------
def test_the_big_chest_beside_the_other_ways_to_hold():
    """ALTA_BIG_CHEST_HOLD with ALTA_HOLD_COUNTS or ALTA_F_HOLD, with and without the loot window: a tap is not enough unless the key
    latches (ALTA_HOLD_COUNTS, READ), 5 s open it once, and a
    chest that was opened opens at once from then on."""
    window = {"ALTA_LOOT_WINDOW": "all", "ALTA_SHOP_WINDOW": "buy", "ALTA_WINDOW_PAGES": "1"}
    real = L.roll_full
    try:
        for how in ({}, {"ALTA_HOLD_COUNTS": "1"}, {"ALTA_F_HOLD": "1"}):
            for shows in ({}, window):
                _held(how, shows)
    finally:
        L.roll_full = real


def _held(how, shows):
    with Started(ALTA_BIG_CHEST_HOLD="1", ALTA_PROMPTS="1", **how, **shows) as g, Red() as red:
        s = g.server
        L.roll_full = lambda *a, **k: [{"item": "stone", "count": 7, "extras": {}}, {"item": "potato", "count": 2, "extras": {}}]
        number, box = big(g)
        look_at(g, number)
        had = g.bag()
        g.play(F, seconds=0.35 if how.get("ALTA_F_HOLD") else 0.15)
        if how.get("ALTA_HOLD_COUNTS"):
            g.play(seconds=1.0)
            assert box.holds is None and big_chests.LET_GO not in red.lines, "it goes on by itself"
            g.play(31, seconds=0.1)
        g.play(seconds=1.0)
        assert box.holds is None and big_chests.LET_GO in red.lines, (how, shows, red.lines)
        g.play(F, seconds=5.0)
        assert box.holds is None, (how, shows, "not before its time")
        g.play(F, seconds=0.5)
        assert box.holds is not None, (how, shows, red.lines)
        g.play(F, seconds=1.0)                   # still held: nothing is taken or opened a second time
        if shows:
            assert s.panels.open == "shop" and box.holds, (how, s.panels.open, box.holds, g.faults.lines)
            many = len(box.holds)
            s.loot.window.close()
            g.play(seconds=0.5)
            assert len(box.holds) == many and g.bag() == had
            red.lines.clear()
            look_at(g, number)
            g.play(F, seconds=0.4)
            assert s.panels.open == "shop" and big_chests.HOLD not in red.lines, (how, "it was opened before")
            s.loot.window.close()
        g.play(seconds=2.0)
        if not shows:
            assert g.bag() == {**had, "stone": had["stone"] + 7, "potato": had["potato"] + 2} and number not in s.loot.boxes, (how, g.bag())
        assert s.loot.open.names()[0] == big_chests.NAME
        quiet(g)


def look_at(g, number):
    from ds.world import prompts
    from tests.test_prompts import face
    s = g.server
    face(g, number)
    prompts.aim(s).target = lambda pitch, yaw: number if number in s.world.things else None      # the stand-in game always looks level
    s.loot.nearest = lambda *a, **k: number if number in s.loot.boxes else None
    g.play(seconds=0.3)


# --- all of it over restarts, with the switches off in the middle one ----------------------------------------------------------------------
def test_on_off_and_on_again_loses_and_doubles_nothing():
    from ds.world import designs, equipment, harvest_fest, land_access
    from tests.test_everything import switches
    from tests.test_round2_w5 import ALL, finish
    from tests.test_world_save import given, new_process
    from tests.test_world_start import KEPT, Clock, One
    more = {**ALL, "ALTA_LAND_ACCESS": "1", "ALTA_BUILD_TOOLS": "1", "ALTA_CARCASS_MORE": "1", "ALTA_ANIMALS_KEPT": "1", "ALTA_AWAY": "8",
            "ALTA_FLOORED": "horse,blast,limbs", "ALTA_LOGOUT_WAIT": "1", "ALTA_ANIMAL_SCENES": "1", "ALTA_UNLOCK_LIST": "1"}
    base = {**switches(), "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_SPAWNS": "", "ALTA_LOOT": "drops", "ALTA_OUTPOSTS": "1", "ALTA_TOWN_CHESTS": "1",
            "ALTA_CHALLENGES": "1", "ALTA_MAIL": "1", "ALTA_PERSONAL_REWARDS": "1", "ALTA_BUILDING": "1", "ALTA_EQUIPMENT": "1", "ALTA_LAWLESS": "1"}
    base.pop("ALTA_SAVE", None)

    def things(v):
        """Every item the player has, wherever it is."""
        out, worn = {}, equipment.now()
        for rows in (v.world.bag.slots, *(p.slots for p in worn.pouches.values())):
            for _entity, key, n in rows.values():
                out[key] = out.get(key, 0) + n
        numbers = [row[0] for rows in (v.world.bag.slots, *(p.slots for p in worn.pouches.values())) for row in rows.values()]
        assert len(numbers) == len(set(numbers)), "no two things with one number"
        return out
    for kept in ({}, KEPT):
        with Clock() as clock:
            new_process()
            v = One(f"check1_all{bool(kept)}", clock, **{**base, **more, **kept}).join()
            given(v, BAG + " 1")
            v.play(None, 1.0)
            worn = equipment.now()
            if worn.pouch() is None:
                worn.equip(next(n for n, row in v.world.bag.slots.items() if row[1] == BAG))
            given(v, "clay 30")
            given(v, "stone 40")
            v.play(None, 1.0)
            worn.stow(next(n for n, row in v.world.bag.slots.items() if row[1] == "clay"))      # by hand: it stays there
            assert extra_count.count(v.world.bag, ("clay",)) == 30, worn.pouch().slots
            trading_stand._now.offer("stone", 15, 1)
            trading_stand._now.profit = 2.5
            for c in [c for c in harvest_fest.rows(v.s.challenges) if c.key != harvest_fest.BAT][:3]:
                finish(v.s.challenges, c)
            land_access._now.open.add("ranch@5,6")
            designs._now.all.append({"name": "hut", "pieces": [{"key": "kit_piece_wall4m", "at": [0.0, 0.0, 0.0], "yaw": 0.0}]})
            before, off = things(v), {name: "" for name in more}
            for turn in ("on", "off", "off", "on"):
                v.leave()
                if v.s.world_ready:                      # ALTA_LOGOUT_WAIT
                    v.play(None, 21.0)
                parts = v.file
                clock.now += 60.0
                new_process()
                v = One(f"check1_all{bool(kept)}", clock, **{**base, **more, **kept, **(off if turn == "off" else {})}).join()
                v.play(None, 1.0)
                after = things(v)
                assert after == before, (kept, turn, {k: (before.get(k), after.get(k)) for k in {*before, *after} if before.get(k) != after.get(k)})
                assert not v.s.world_errors and not v.s.errors, (turn, v.s.world_errors, v.s.errors)
            assert parts["world"]["parts"]["land_access"] == ["ranch@5,6"], "kept in the file while it was off"
            assert trading_stand._now.offers == [["stone", 15, 1]] and trading_stand._now.profit == 2.5
            t = v.s.challenges
            assert sum(c.key in t.done for c in harvest_fest.rows(t)) == 3 and v.s.personal.unlocked.count("Emote_BlowKiss") == 1
            assert land_access._now.open == {"ranch@5,6"} and [d["name"] for d in designs._now.all] == ["hut"]
            v.leave()
            new_process()


if __name__ == "__main__":
    from tests.support import run
    run(globals())
