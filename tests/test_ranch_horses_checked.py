"""Faults that a second look found in horses, ranch and building (checker 4 of swarm 13, 25 December 2026), with the switches the owner would
set (swarm13_switches.bat on top of run_everything.bat). Run: PYTHONPATH=. python tests/test_ranch_horses_checked.py [part of a name]"""
import json
import math
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import (build_far, build_more, build_place as BP, build_solid as Z, building as B, cabinets, events, horses, placing, ranch_more as X,  # noqa: E402
                      station_work, stations, storage, upgrades)
from ds.world.horse_window import Offer  # noqa: E402
from ds.world.placing import Pose  # noqa: E402
from ds.world.trade import Refused  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_company_ranch import Land  # noqa: E402
from tests.test_horse_rules import CASH, horse, made  # noqa: E402
from tests.test_trade_play import COINS  # noqa: E402

NEW = dict(re.findall(r'^set "(\w+)=(.*)"', (Path(__file__).resolve().parents[1] / "switches/swarm13_switches.bat").read_text(encoding="utf-8"), re.M))
NEW["ALTA_BUILD_SOLID"] = "1"                         # the file has shots only; solid walls and things are in its second half and are checked here
QUIET = {**NEW, "ALTA_SPAWNS": "", "ALTA_WILDLIFE": "0", "ALTA_BANDITS": "0", "ALTA_BUILD_MENU": "1", "ALTA_LAND_CLAIM": "0", "ALTA_CLAIM_RULES": "0", "ALTA_TENT": "0"}
P = "processing_station_"


def refused(do, words):
    try:
        do()
    except Refused as ex:
        assert words in str(ex), ex
        return
    raise AssertionError("not refused: " + words)


# --- horses ---------------------------------------------------------------------------------------------------------------
def test_eight_animals_at_most():
    s, world, purse, *_ = made("several")
    for _ in range(8):
        assert "bought" in s.buy("mule")
    had, active = purse.amounts[CASH], s.animal
    assert s.full() and "full" in s.buy("mule") and purse.amounts[CASH] == had and s.animal is active and len(s.others) == 7
    assert len({o.id for o in [s.animal, *s.others]}) == 8 and len(world.things) == 1
    s.ridden = True
    assert s.make_active(s.others[0].id) == "Get off first." and s.animal is active
    s.ridden = False
    s.let_go(s.others[0].id)
    assert "bought" in s.buy("mule")


def test_a_fault_after_paying_keeps_both_horses():
    s, world, purse, *_ = made("several")
    a = horse(s)
    had, tell = purse.amounts[CASH], events.tell

    def bad(what, **facts):
        if what == "buy":
            raise RuntimeError("a listener")
        return tell(what, **facts)
    events.tell = bad
    try:
        s.buy("mule")
    finally:
        events.tell = tell
    assert s.animal.kind == "mule" and s.others == [a] and a.away and purse.amounts[CASH] == had - 50 and len(world.things) <= 1


def test_a_row_that_cannot_be_read_stays_in_the_save():
    s, *_ = made("several")
    horse(s), s.buy("mule")
    kept = json.loads(json.dumps(s.dump()))
    kept["others"].append({"id": "?", "kind": "horse"})
    s2, *_ = made("several")
    s2.load(kept)
    assert len(s2.others) == 1 and {"id": "?", "kind": "horse"} in s2.dump()["others"] and len(s2.dump()["others"]) == 2
    assert all(len(b) == 2 for o in s2.dump()["others"] for b in o.get("bags", ()))
    # saved with horse gear on: the one that becomes active has slots again
    s2.others[0].bag_slots = 0
    s2.make_active(s2.others[0].id)
    assert s2.animal.bag_slots == s2.rules["bag_slots"]


# --- solid ----------------------------------------------------------------------------------------------------------------
def on_ranch(g, coins=9000.0):
    s = g.server
    s.trade.placing.land = None                          # the ground here is not what is tested
    station_work.of(s.trade).machines.clear()            # what the test before left comes along in one run (station_work._last)
    n = g.ranch()
    s.panels.purse.amounts[COINS] = coins
    x, y, z = s.world.things[n].place

    def at(key, dx, dy, yaw=0.0, dz=0.0):
        up = s.trade.placing.up
        for k in [k for k in s.world.things if k not in up and not s.trade.placing.building.is_part(k)]:
            s.world.remove_thing(k)                      # what the world put there itself
        before = set(up)
        s.trade.placing.put_up(key, paid=True, pose=Pose((x + dx, y + dy, z + dz), yaw, False, 9000.0))
        return next(k for k in up if k not in before and up[k] == key)
    return n, (x, y, z), at


def test_what_moves_is_not_solid():
    with Land(**QUIET) as g:
        p = g.server.trade.placing
        assert not placing.picture(p.row("log_sled"))[1] & Z.BIT, "the sled that is pulled"
        assert placing.picture(p.row("storage_crate"))[1] & Z.BIT


def test_no_house_comes_up_round_the_player():
    with Land(**QUIET) as g:
        s, p = g.server, g.server.trade.placing
        n, (x, y, z), at = on_ranch(g)
        key, b = "building_trading_post", p.building
        first = b.anchor(key)
        wall = next(q for q in B.data()["plans"][B.data()["buildings"][key]["plan"]]["pieces"]
                    if q.get("kit") and BP.shape(q["kit"])[0] == "wall" and not Z.holes(q["kit"]) and abs(q["at"][2]) < 60)
        pose = Pose((x + 1500.0, y, z), first["yaw"], False, 9000.0)
        origin = (pose.at[0] - first["at"][0], pose.at[1] - first["at"][1], pose.at[2] - first["at"][2])
        piece = BP.Piece(wall["kit"], b._at(origin, 0.0, wall["at"]), wall["yaw"], bool(wall.get("flip")))
        s.world.player.position = (*piece.middle(), z)
        for k in [k for k in s.world.things if k not in p.up and not b.is_part(k)]:
            s.world.remove_thing(k)
        up = dict(p.up)
        refused(lambda: p.put_up(key, paid=True, pose=pose), "in its way")
        assert p.up == up
        s.world.player.position = (x - 1500.0, y, z)
        p.put_up(key, paid=True, pose=pose)
        assert key in p.up.values()


def test_one_wakes_up_beside_a_solid_bed():
    for solid in ("0", "1"):
        with Land(**{**QUIET, "ALTA_BUILD_SOLID": solid}) as g:
            n, (x, y, z), at = on_ranch(g)
            bed = at("furniture_bedroll", 1000, 0)
            b, thing = g.server.trade.placing.building, g.server.world.things[bed]
            spot, = b.beds()
            if solid == "0":
                assert spot == tuple(thing.place)
                continue
            assert 150 < math.dist(spot[:2], thing.place[:2]) < 180
            dx, dy = spot[0] - x, spot[1] - y            # a wall where he would stand: the other side
            at("kit_piece_wall4m", dx, dy + 200)
            other, = b.beds()
            assert other != spot and math.dist(other[:2], thing.place[:2]) > 150


# --- packing --------------------------------------------------------------------------------------------------------------
def test_a_working_ranch_moves_whole():
    with Land(**QUIET, ALTA_STATIONS="1") as g:
        s, w, p, me = g.server, g.server.world, g.server.trade.placing, X.now()
        n, (x, y, z), at = on_ranch(g)
        house = at("building_lumbermill", -2000, 0)
        p.building.tidy()
        mill = build_more.mill_of(p.building, house)
        kiln, cabinet = at(P + "kiln", 700, 400), at("storage_cabinet", 700, -400)
        ups, work, store, cabs = upgrades.of(s.trade), station_work.of(s.trade), storage.of(s.trade), cabinets._now
        fires = stations._kept["stations"]
        recipe = next(r for r in work.makes(kiln))
        load = {"queue": [[recipe, [{"clay": 2.0}, {"clay": 2.0}]]], "lanes": [], "out": {"0": ["charcoal", 3.0]}, "over": {}}
        for number, level in ((kiln, 2), (mill, 1)):
            ups.levels[number] = level
            work.machines[work._where(number)] = station_work.Machine.load(work.key_of(number), load)
        fires.fire(mill).slots = {0: ["coal", 4.0]}
        cabs.boxes[store._where(cabinet, "storage_cabinet")] = ["storage_box_common_t1"]
        store.box(cabinet).slots[55] = ["stone", 5.0]    # in the slots of the box that is in it
        bag, kinds = g.bag(), sorted(p.up.values())

        def whole():
            house = next(k for k, v in p.up.items() if v == "building_lumbermill")
            mill = build_more.mill_of(p.building, house)
            kiln, cabinet = (next(k for k, v in p.up.items() if v == key) for key in (P + "kiln", "storage_cabinet"))
            assert (ups.level(kiln), ups.level(mill)) == (2, 1) and not ups.spare, (ups.level(kiln), ups.level(mill), ups.spare)
            for number in (kiln, mill):
                m = work.machine(number)
                assert m.out.items()["charcoal"] >= 3.0 and sum(m.left().values()) == 2, (work.key_of(number), m.dump())
            assert fires.fire(mill).count() + bool(fires.fire(mill).active) == 4
            assert cabs.of(cabinet) == ["storage_box_common_t1"] and store.box(cabinet).items() == {"stone": 5.0}
            assert g.bag() == bag and sorted(p.up.values()) == kinds
        whole()
        # something refuses at the end: all is as before
        take = p.take

        def bad(number):
            if number == house:
                raise Refused("not this one")
            return take(number)
        p.take = bad
        refused(lambda: me.pack(n), "not this one")
        p.take = take
        whole()
        assert not me.packed and s.panels.purse.amounts[COINS] == 9000.0
        me.pack(n)
        assert not p.up and g.bag() == bag and not ups.spare and not work.dump()["machines"]
        me.load(json.loads(json.dumps(me.dump())))       # a restart in the middle
        p.put_up(B.RANCH, paid=True, pose=Pose((x + 9000.0, y, z), 90.0, False, 99999.0))
        new = next(k for k, v in p.up.items() if v == B.RANCH)
        row = next(r for r in me.packed if r["key"] == "storage_cabinet")
        dx, dy = BP.turned(*row["at"][:2], me.claim().yaw)
        w.player.position = (x + 9000.0 + dx, y + dy, z)
        many = len(me.packed)
        refused(lambda: me.unpack(new), "step aside")
        assert len(me.packed) == many and len(p.up) == 1
        w.player.position = (x + 9000.0, y + 200.0, z)
        me.unpack(new)
        assert not me.packed
        whole()


def test_what_finds_no_room_on_the_way_back_stays_packed():
    with Land(**QUIET) as g:
        s, p, me = g.server, g.server.trade.placing, X.now()
        n, _, at = on_ranch(g)
        chest = at("storage_crate", 700, 400)
        at("building_trading_post", -2000, 0)
        storage.of(s.trade).box(chest).put("stone", 7.0, 40)
        take, up = p.take, me._up

        def bad(number):
            if p.up[number] == "building_trading_post":
                raise Refused("not this one")
            return take(number)

        def no_room(*a):
            raise ValueError("no room")
        p.take, me._up = bad, no_room
        refused(lambda: me.pack(n), "not this one")
        p.take, me._up = take, up
        assert [r["key"] for r in me.packed] == ["storage_crate"] and s.panels.purse.amounts[COINS] == 9000.0
        me.unpack(n)
        chest = next(k for k, v in p.up.items() if v == "storage_crate")
        assert storage.of(s.trade).box(chest).items() == {"stone": 7.0} and not me.packed


def test_a_switch_turned_off_while_packed_loses_nothing():
    with Land(**QUIET) as g:
        s, p, me = g.server, g.server.trade.placing, X.now()
        n, _, at = on_ranch(g)
        rack, chest = at(P + "tanning_rack_large", 700, 400), at("storage_crate", 700, -400)
        work = station_work.of(s.trade)
        work.machines[work._where(rack)] = station_work.Machine.load(P + "tanning_rack_large", {"out": {"0": ["leather_t2", 3.0]}})
        me.pack(n)
        p.put_up(B.RANCH, paid=True, pose=Pose((g.home[0] + 9000.0, g.home[1], g.home[2]), 0.0, False, 99999.0))
        new = next(k for k, v in p.up.items() if v == B.RANCH)
        setattr(s.trade, station_work.PART, None)
        assert "still packed" in me.unpack(new) and [r["key"] for r in me.packed] == [P + "tanning_rack_large"]
        setattr(s.trade, station_work.PART, work)
        me.unpack(new)
        rack = next(k for k, v in p.up.items() if v == P + "tanning_rack_large")
        assert not me.packed and work.machine(rack).out.items() == {"leather_t2": 3.0}


def test_a_mill_put_back_keeps_its_upgrades():
    with Land(**QUIET) as g:
        p, ups = g.server.trade.placing, upgrades.of(g.server.trade)
        n, _, at = on_ranch(g)
        house = at("building_lumbermill", -2000, 0)
        p.building.tidy()
        ups.levels[build_more.mill_of(p.building, house)] = 2
        p.take(house)
        house = at("building_lumbermill", -2000, 0)
        p.building.tidy()
        assert ups.level(build_more.mill_of(p.building, house)) == 2 and not ups.spare


def test_nobody_arrives_in_a_wall():
    with Land(**QUIET) as g:
        n, (x, y, z), at = on_ranch(g)
        me = X.now()
        first = me.arrival(me.claim())
        g.server.world.player.position = (x - 3000.0, y, z)
        at("kit_piece_foundation_4m", first[0] - x - 200, first[1] - y + 200, dz=60.0)
        then = me.arrival(me.claim())
        assert then[:2] != first[:2] and me.claim().holds(*then[:2])
        assert not any(p.covers(*then[:2], 40.0) for p in BP.standing(me.b))


def test_a_big_ranch_costs_little():
    with Land(**QUIET) as g:
        s, w = g.server, g.server.world
        n, (x, y, z), at = on_ranch(g)
        w.player.position = (x - 3900.0, y - 3900.0, z)  # in a corner: what is within 30 m is always sent
        for i in range(260):
            s.trade.placing.put_up("kit_piece_wall4m", paid=True, pose=Pose((x - 3600 + 400 * (i % 18), y - 3000 + 400 * (i // 18), z), 0.0, False, 9e9))
            if i % 10 == 9:
                build_far._now.step()
        assert w.used_bits() <= w.thing_room, (w.used_bits(), w.thing_room)
        walls = s.built_walls
        start = time.perf_counter()
        for i in range(200):
            walls.met((x + i, y - 3500, z + 100), (x + 900, y + 3000, z + 100))
        look = (time.perf_counter() - start) / 200 * 1000
        start = time.perf_counter()
        for _ in range(10):
            build_far._now.step()
        far = (time.perf_counter() - start) / 10 * 1000
        start = time.perf_counter()
        X.now().pack(n)
        pack = (time.perf_counter() - start) * 1000
        print(f"one look {look:.2f} ms, far pieces {far:.1f} ms a second, packing {pack:.0f} ms, {w.used_bits()} of {w.thing_room} bits")
        assert len(X.now().packed) == 260 and look < 20


if __name__ == "__main__":
    run(globals())
