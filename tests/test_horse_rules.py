"""ALTA_HORSE_RULES and ALTA_HORSE_PAGES (ds/world/horse_rules.py, stable_list.py): the rules by themselves, then in the whole server with
the switches of run_everything.bat. Offline. `python tests/test_horse_rules.py [name]`."""
import json
import math
import os
import random
import sys
from contextlib import contextmanager
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import downed, horse_rules as H, horse_window as HW, horses, mounts, saddle, stable_list  # noqa: E402
from ds.world.horse_window import Offer  # noqa: E402
from tests.test_company_ranch import Land  # noqa: E402
from tests.test_horses import CASH, Pack, World  # noqa: E402
from tests.test_saddle import SHIFT, Rider, Z  # noqa: E402

Y, H_KEY = 51, 17
ALL = ",".join(H.WORDS)


@contextmanager
def env(**more):
    old = {k: os.environ.get(k) for k in more}
    os.environ.update(more)
    try:
        yield
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def made(words=ALL, cash=5000.0, gear=False, **items):
    """A stable as horses.from_env makes it, in the little world of test_horses.py."""
    world, pack, lines = World(), Pack(**items), []
    purse = SimpleNamespace(amounts={CASH: cash})
    with env(ALTA_HORSES="1", ALTA_HORSE_RULES=words, ALTA_HORSE_GEAR="1" if gear else "0"):
        s = horses.from_env(world, lambda: purse, take_item=pack.take, give_item=pack.give, say=lines.append,
                            make_spawn=lambda kind, place, yaw: {"kind": kind, "place": place}, rules=horses.load_rules(os.devnull))
    s.dice = random.Random(4)
    return s, world, purse, pack, lines


def horse(s, *traits, **stats):
    s.buy("horse", offer=Offer("horse", {k: stats.get(k, 1) for k in horses.STATS}, 100.0, "", traits), place=(200.0, 0.0, 0.0))
    assert s.animal is not None and s.number is not None
    return s.animal


def rider(s):
    with env(ALTA_HORSE_RULES=",".join(s.words)):
        return H.rider_class(saddle.Saddle)(s)


def go(s, seconds, dt=0.1):
    for _ in range(round(seconds / dt)):
        s.world.clock += dt
        s.step(dt)


def test_off():
    for words in ("", "0", "nonsense"):
        with env(ALTA_HORSES="1", ALTA_HORSE_RULES=words, ALTA_HORSE_PAGES="0", ALTA_BIG_SLED="0"):
            assert type(horses.from_env(World(), lambda: None)) is horses.Stable
            assert H.rider_class(saddle.Saddle) is saddle.Saddle and H.rider_class(mounts.Riding) is mounts.Riding
            assert HW.texts() == HW.TEXTS, "no text more is announced"
            assert stable_list.rows(None, horses.Stable(World(), lambda: None)) == []
    s = horses.Stable(World(), lambda: SimpleNamespace(amounts={CASH: 100.0}), make_spawn=lambda k, p, y: {"kind": k, "place": p})
    s.buy("mule")
    assert "others" not in s.dump() and "extra" not in s.dump()["animal"], "the save is as it was"
    assert s.fall_share() == 1.0 and s.death_costs() == (20.0, 300.0)
    assert saddle.Saddle.stage_at is saddle.STAGE_AT and saddle.Path.turns == saddle.TURNS


def test_death_and_bond_traits():
    for traits, loss, back in (((), 20, 300), (("LoseMoreBondOnDeath", "SlowRecovery"), 30, 450), (("LessBondExpLost",), 10, 300)):
        s, *_rest, lines = made("traits")
        a = horse(s, *traits)
        a.bond = 300.0
        s.hurt(9999)
        assert (a.bond, a.dead_for) == (300 - loss, back) and f"{back} seconds" in lines[-1], (traits, a.bond, a.dead_for)
        a.dead_for = 0.0
        a.bond, a.health = 205.0, 50.0
        s.hurt(9999)
        assert a.bond >= 200.0, "never under the start of its level"


def test_health_and_regen():
    for traits, rate in (((), 5.0), (("FasterHealthRegen",), 10.0), (("SlowerHealthRegen",), 2.5)):
        s, *_ = made("traits,health")
        a = horse(s, *traits, health=3)
        go(s, 0.1)
        assert a.max_health == 400.0 == a.health
        s.hurt(200)
        go(s, 4.8)
        assert a.health == 200.0, "not in the first five seconds"
        go(s, 2.2)
        assert abs(a.health - 200.0 - 2 * rate) <= rate * 0.11 + 1e-6, (traits, a.health)
        go(s, 100)
        assert a.health == 400.0
    s, *_ = made("health")
    s.buy("mule")
    go(s, 0.1)
    assert s.animal.max_health == 200.0


def test_speeds_and_agility():
    s, world, *_ = made("traits,stats")
    a = horse(s, "CanterSpeed", "NightSpeed", "SoftHooves", speed=5, agility=5)
    ride = rider(s)
    s._night = lambda: False
    assert ride.speeds() == (750 * 1.2, 950 * 1.2 * 0.95), ride.speeds()
    s._night = lambda: True
    assert abs(ride.speeds()[1] - 950 * 1.2 * 1.10) < 1e-6
    assert s.agility() == 2.0
    a.traits = ("Warhorse",)
    s.warhorse_until = world.clock + 30
    assert abs(ride.speeds()[1] - 950 * 1.2 * 1.15) < 1e-6 and abs(s.agility() - 2.3) < 1e-9
    world.clock += 31
    assert s.agility() == 2.0
    s, *_ = made("traits")
    horse(s, speed=5)
    assert rider(s).speeds() == (750 * 1.2, 950 * 1.2), "without `stats` the star counts as before"


def test_falls():
    for traits, share in (((), 1.0), (("MoreFallingDamage",), 1.5), (("LessFallingDamage",), 0.5)):
        s, *_ = made("traits")
        horse(s, *traits)
        assert s.fall_share() == share


def test_shots_drive_it_off():
    s, world, *_ = made("traits")
    a = horse(s, "ReactiveToShooting")
    at = a.place
    s.heard("shot", (2000.0, 0.0, 0.0))
    go(s, 1)
    assert a.place == at, "1800 away: too far"
    s.ridden = True
    s.heard("shot", (0.0, 0.0, 0.0))
    s.ridden = False
    go(s, 1)
    assert a.place == at, "not while somebody rides it"
    s.heard("hit", (0.0, 0.0, 0.0)), s.heard("shot", (0.0, 0.0, 0.0))
    go(s, 5)
    assert 1900 < math.dist(a.place, (0, 0, 0)) <= 2001 and s._run is None, a.place
    s, *_ = made("traits")
    a = horse(s)
    s.heard("shot", (0.0, 0.0, 0.0))
    go(s, 1)
    assert a.place == (200.0, 0.0, 0.0), "a calm one stays"


def test_a_wanderer():
    s, *_ = made("traits")
    a = horse(s, "Wanders")
    places = []
    for _ in range(60):
        go(s, 2)
        places.append(a.place)
    assert len(set(places)) > 10 and max(math.dist(p, (200, 0, 0)) for p in places) <= H.WANDER_FAR + 1
    s.follow(True)
    s._stroll = None
    at = a.place
    s.world.player.position = tuple(at)
    go(s, 20)
    assert a.place == at, "who follows does not wander"


def test_its_voice():
    from ds.world import sound
    counts, real = {}, sound.play
    for traits in ((), ("MakesNoise",)):
        s, *_ = made("traits")
        horse(s, *traits)
        heard = []
        sound.play = lambda world, name, place=None, after=0.0: heard.append(name) or True
        try:
            go(s, 600, 0.5)
        finally:
            sound.play = real
        counts[traits] = len(heard)
        assert ("Play_Npc_Animal_Horse_Vox_Neigh_Medium" in heard) == bool(traits), set(heard)
        assert all(name in open(os.path.join(os.path.dirname(HW.DATA), "sounds.json")).read() for name in set(heard))
    assert 28 <= counts[()] <= 48 and 42 <= counts[("MakesNoise",)] <= 62, counts


def test_several():
    s, world, purse, pack, _ = made("several", wood=5)
    a = horse(s)
    a.bags, a.fed_day = [["wood", 3.0]], s._day()
    assert "costs" in s.buy("horse", offer=Offer("horse", {}, 99999.0)) and s.animal is a and s.number in world.things, "no money: as before"
    had = purse.amounts[CASH]
    said = s.buy("mule")
    b = s.animal
    assert "bought" in said and b.kind == "mule" and purse.amounts[CASH] == had - 50 and s.others == [a] and a.away and a.id != b.id
    assert len(world.things) == 1 and s.number in world.things, "only the active one stands in the world"
    a.dead_for = 1.0
    go(s, 2)
    assert a.alive and a.health == a.max_health, "it gets well in the stables"
    kept = json.loads(json.dumps(s.dump()))
    assert kept["others"][0]["fed_days_ago"] == 0
    s2, world2, *_ = made("several")
    s2.load(kept)
    s2.step(0.1)
    assert [o.name for o in s2.others] == ["Horse"] and s2.others[0].bags == [["wood", 3.0]] and s2.others[0].fed_day == s2._day()
    s2.ridden = True
    assert s2.make_active(a.id) == "Get off first." and s2.animal.id == b.id
    s2.ridden = False
    assert "active" in s2.make_active(a.id, (0.0, 100.0, 0.0)) and s2.animal.id == a.id and not s2.animal.away and len(world2.things) == 1
    assert "carries" in s2.let_go(a.id) and "gone" in s2.let_go(b.id) and not s2.others and "no such" in s2.let_go(b.id)
    # the switch off: the other one is not lost
    old = horses.Stable(World(), lambda: None)
    old.load(kept)
    s3, *_ = made("several")
    s3.load(json.loads(json.dumps(old.dump())))
    assert [o.id for o in s3.others] == [a.id] and s3._next_id == 3
    one, *_ = made("several")
    horse(one)
    assert "gone" in one.let_go(1) and one.animal is None and one.dump()["animal"] is None


def test_what_the_bond_gives():
    s, *_ = made("level,traits")
    a = horse(s, "Wild", "SlowerHealthRegen", health=5)
    assert "level 2" in s.answer("/horse name Buck") and a.name == "Horse" and s.stars_to_give() == 0
    a.bond = 400.0
    assert s.answer("/horse name Buck") == "It is called Buck now." and s.stars_to_give() == 1
    assert "five" in s.answer("/horse star health") and "Stars:" in s.answer("/horse star nose")
    assert "2 of 5" in s.answer("/horse star speed") and a.stats["speed"] == 2 and "no star" in s.answer("/horse star speed")
    a.bond = 1999.99
    s.gain_bond(1)
    go(s, 0.2)
    assert "Wild" not in a.traits and len(a.traits) == 2 and a.extra["eighth"] == a.traits[1] and s.stars_to_give() == 3
    new = a.traits[1]
    assert new not in H.BOND_ONLY + H.NO_USE and new != "FasterHealthRegen" and not HW.looks_file()["traits"][new].get("bad")
    go(s, 1)
    assert len(a.traits) == 2, "once"
    s2, *_ = made("level,traits")
    s2.load(json.loads(json.dumps(s.dump())))
    go(s2, 0.2)
    assert s2.animal.traits == a.traits and s2.stars_to_give() == 3 and s2.animal.stats == a.stats
    mule, *_ = made("level")
    mule.buy("mule")
    mule.animal.bond = 400.0
    assert "2 of 5" in mule.give_star("health") and mule.animal.max_health == 150.0


def test_needs_stables():
    s, _w, purse, *_ = made("needstables")
    claim = SimpleNamespace(number=1)
    here = []
    building = SimpleNamespace(claims=lambda: [claim], on_claim=lambda c: here)
    s.server = SimpleNamespace(trade=SimpleNamespace(placing=SimpleNamespace(building=building)))
    assert "Stables on your land" in s.buy("horse 1") and s.animal is None and purse.amounts[CASH] == 5000.0
    here.append((5, H.STABLES))
    s._night = lambda: False
    assert "bought" in s.buy("horse 1")
    s, *_ = made("needstables")
    s.server = SimpleNamespace(trade=SimpleNamespace(placing=SimpleNamespace(building=SimpleNamespace(claims=list))))
    assert "bought" in s.buy("mule"), "a mule needs none"
    with env(ALTA_HORSE_RULES="needstables"):
        assert HW.texts() == (*HW.TEXTS, H.NEED_STABLES)


def test_tack_keeps_its_wear():
    from ds.world.durability import Durability
    s, world, _p, pack, _ = made("tack,stats", gear=True)
    a = horse(s, strength=2)
    a.bond = 2000.0
    a.extra["eighth"] = ""
    key = "horse_equipment_saddle_tier2"
    bag = world.bag = SimpleNamespace(slots={0: (11, key, 1.0), 1: (12, key, 1.0), 2: (13, "leather", 50.0), 3: (14, "horse_equipment_bags_tier3", 1.0)}, locked=set())
    number = iter(range(50, 99))

    def take(k, n):
        for slot, (e, there, c) in sorted(bag.slots.items()):
            if there == k and c >= n:
                bag.slots[slot] = (e, k, c - n)
                if c == n:
                    del bag.slots[slot]
                return True
        return False

    def give(k, n):
        bag.slots[max(bag.slots, default=0) + 1] = (next(number), k, n)
        return True
    s.take_item, s.give_item = take, give
    book = Durability()
    s.server = SimpleNamespace(gameplay=SimpleNamespace(durability=book))
    book._put(11, key, 60.0, 200.0)
    assert "wears" in s.wear(key) and a.gear["saddle"]["now"] == 60.0 and a.gear["saddle"]["life"] == 200.0 and 11 not in book.state
    s.gear_moved("gallop", 100.0)
    left = a.gear["saddle"]["now"]
    assert left < 60.0
    assert "is off" in s.strip("saddle")
    back = next(e for e, k, _ in bag.slots.values() if k == key and e != 12)
    assert book.state[back]["now"] == left, "as worn as it was"
    assert "wears" in s.wear(key) and a.gear["saddle"]["now"] == 150.0, "the lower slot is the whole one"
    a.gear["saddle"]["now"] = 75.0
    assert "mended" in s.mend("saddle") and a.gear["saddle"]["now"] == 150.0 and a.gear["saddle"]["life"] == 225.0
    assert next(c for _, k, c in bag.slots.values() if k == "leather") == 30.0
    a.gear["saddle"]["now"] = 0.0
    assert "It takes 40" in s.mend("saddle") and a.gear["saddle"]["now"] == 0.0
    assert "not strong enough" in s.wear("horse_equipment_bags_tier3")
    a.stats["strength"] = 3
    assert "wears" in s.wear("horse_equipment_bags_tier3") and a.bag_slots == 12


def test_bags_hold_stacks():
    s, _w, _p, pack, _ = made("tack", timber_base=10000)
    a = horse(s)
    from ds.world.storage import _stack
    most = _stack("timber_base")
    assert most > 1
    for _ in range(a.bag_slots):
        assert "into the bags" in s.stow("timber_base", most)
    assert s.stow("timber_base", 1) == "The bags are full." and pack.items["timber_base"] == 10000 - most * a.bag_slots


# --- in the whole server --------------------------------------------------------------------------------------------------
def own(g, *traits, **stats):
    """A horse of these traits for the Rider of test_saddle.py."""
    s = g.server
    s.panels.purse.amounts[CASH] = 9000.0
    x, y, z = s.world.player.position
    s.stable.dice = random.Random(4)
    said = s.stable.buy("horse", offer=Offer("horse", {k: stats.get(k, 1) for k in horses.STATS}, 100.0, HW.random_look(), traits),
                        place=(x + 200.0, y, z))
    assert "bought" in said, said
    g.go(0.5)
    return s.stable.animal


def on_it(g):
    g.go(0.14, Z)
    g.go(1.5)
    assert g.server.riding.state == "Ride", g.server.riding.state


def test_a_ride_with_the_rules():
    with Rider(ALTA_HORSE_RULES="traits,stats") as g:
        r = g.server.riding
        assert isinstance(r, saddle.Saddle) and isinstance(r, H.Rider)
        own(g, "CanterSpeed", agility=5, speed=3)
        on_it(g)
        g.go(1.0, keys=(127, 0))
        assert r.gait == "canter" and abs(r.pace - 750 * 1.2) < 1e-6, (r.gait, r.pace, "sooner than the 1.5 s of one star")
        assert r.path.turns == 480.0
        g.go(25.0, SHIFT)
        assert r.gait == "gallop" and abs(r.pace - 950 * 1.1) < 1e-6, (r.gait, r.pace, r.state)
        assert not g.faults.lines, g.faults.lines


def test_a_wild_one():
    with Rider(ALTA_HORSE_RULES="traits") as g:
        r, s = g.server.riding, g.server.stable
        a = own(g, "Wild")
        s.dice.random = lambda: 0.01
        g.go(0.14, Z)
        g.go(3.0)
        assert r.state == "off" and not s.ridden, r.state
        g.go(2.0)
        assert 400 < math.dist(a.place[:2], g.body[:2]) < 1100, math.dist(a.place[:2], g.body[:2])
        s.dice.random = lambda: 0.5
        a.place = (g.body[0] + 150.0, *g.body[1:])
        s._put(a.place)
        g.go(0.3)
        on_it(g)
        assert not g.faults.lines, g.faults.lines


def test_the_medic():
    with Rider(ALTA_HORSE_RULES="medic", ALTA_DOWNED="1") as g:
        s, health = g.server, g.server.health
        clock = health.downed.clock
        assert callable(clock)
        for hurt_it in (True, False):
            a = own(g, "Medic") if s.stable.animal is None else s.stable.animal
            health.injury.heal()
            health.restore()
            a.place = (g.body[0] + 5000.0, *g.body[1:])
            s.world.hurt(9999.0, "a test", "test")
            assert health.downed.phase == downed.BLEEDING
            g.go(1.0, H_KEY)
            assert not s.stable.medic.called, "not in the first three seconds"
            g.go(2.5)
            g.go(0.14, H_KEY)
            assert s.stable.medic.called
            g.go(2.0)
            assert math.dist(a.place[:2], g.body[:2]) < 300 and health.down
            if hurt_it:
                s.stable.hurt(1.0)
            g.go(4.0)
            assert health.down == hurt_it, (hurt_it, health.downed.phase)
        assert health.current == health.maximum * H.HELP_HEALTH and s.stable.medic is None
        assert not g.faults.lines, g.faults.lines


def test_the_gatherer():
    with Rider(ALTA_HORSE_RULES="gatherer") as g:
        s = g.server
        own(g, "Gatherer")
        gather, picked = s.gather, []
        from ds.world.gathering import data
        plant = next(k for k, row in data()["picks"].items() if row.get("plant") and row.get("table"))
        stone = next(k for k, row in data()["picks"].items() if not row.get("plant") and row.get("table"))
        x, y, z = g.body
        things = [SimpleNamespace(key=k, id=f"{k}{n}", x=x + 150.0 * n, y=y, z=z, height=20.0) for n, k in ((0, plant), (0, stone), (1, plant), (9, plant))]
        places = SimpleNamespace(known=lambda x, y: True, around=lambda x, y, r, kind: sorted(
            (t for t in things if math.dist((t.x, t.y), (x, y)) <= r), key=lambda t: math.dist((t.x, t.y), (x, y))))
        gather.places = places
        real = gather._pick_real
        gather._pick_real = lambda places, x, y, z, own=None: (picked.append(own.id), real(places, x, y, z, own))
        g.go(1.0)
        assert not picked, "on foot he picks himself"
        on_it(g)
        g.go(1.0)
        assert picked == [f"{plant}0", f"{plant}1"], picked
        assert gather.counts, "it is in the backpack"
        assert not g.faults.lines, g.faults.lines


def test_the_pages():
    with Land(ALTA_HORSE_RULES="several,level,traits,tack", ALTA_HORSE_PAGES="1", ALTA_HORSE_GEAR="0") as g:
        s = g.server
        stable = s.stable
        s.panels.purse.amounts[CASH] = 9000.0
        stable.near_keeper = None
        stable.load({})                                  # those of the test before come along in one run (gameplay._last)
        x, y, z = s.world.player.position
        assert "bought" in stable.buy("horse", offer=Offer("horse", {k: 1 for k in horses.STATS}, 100.0, HW.random_look(), ("Medic",)), place=(x + 250.0, y, z))
        a = stable.animal
        a.bond = 400.0
        g.give(timber_base=30)
        g.play(seconds=0.5)
        g.tap(Y)
        assert g.window.open and g.title() == "Manage Stables" and stable._whistle is None, "Y beside it opens its page"
        g.click("Saddlebags")
        assert g.names()[0] == "They are empty", g.names()
        g.click("Put something in")
        g.click("30 ")
        assert dict(a.bags) == {"timber_base": 30.0} and "timber_base" not in g.bag(), a.bags
        g.click("< Back"), g.click("30 ")
        g.play(seconds=1.0)
        assert not a.bags and g.bag()["timber_base"] == 30, g.bag()
        from types import SimpleNamespace as Of
        from ds.world.stable_list import _storable
        bag = Of(slots={0: (1, "axe", 1), 1: (2, "axe2", 1), 2: (3, "gun", 1), 3: (4, "gun2", 1), 4: (5, "wood", 9), 5: (6, "ore", 3), 6: (7, "ore", 3),
                        7: (8, "mended", 1)}, locked=set(), in_hands=lambda: {7})
        book = Of(state={1: {"now": 5.0, "life": 200.0}, 2: {"now": 100.0, "life": 200.0}, 8: {"now": 100.0, "life": 120.0}}, most=lambda key: 100.0,
                  items={"axe": {}, "axe2": {}, "mended": {}})
        assert _storable(Of(gameplay=Of(durability=book), weapon_mods=Of(on={3: ["sight"]}), body_anim=Of(put_away={4: 6})), bag) == {
            "axe2": 1, "wood": 9}, "what the bags would forget stays with the player"
        g.click("< Back"), g.click("Give a star >"), g.click("Speed: 1 of 5")
        assert a.stats["speed"] == 2 and stable.stars_to_give() == 0
        g.click("< Back")
        assert not any(n.startswith("My animals") for n in g.names()), "that is for the table"
        g.tap(Y)
        s.world.player.position = (x + 3000.0, y, z)
        g.play(seconds=2.5)
        assert not g.window.open
        s.world.player.position = (x, y, z)
        g.play(seconds=0.3)
        table = g.put("player_stables_controller", 1500)
        assert "bought" in stable.buy("mule")
        g.open(table)
        g.click("My animals: 2")
        assert g.names()[:2] == ["Mule, mule: ACTIVE >", "Horse, horse: INACTIVE >"], g.names()
        g.click("Horse, horse"), g.click("Make Active")
        assert stable.animal is a and not a.away and stable.number is not None, "it stands beside him"
        g.click("< Back"), g.click("Mule, mule"), g.click("Remove"), g.click("No, keep it")
        assert len(stable.others) == 1
        g.click("Remove"), g.click("Yes, let Mule go")
        assert not stable.others and g.title() == "My Stable" and g.names()[0] == "Horse, horse: ACTIVE >"
        g.fine()


def test_y_far_away_still_calls():
    with Rider(ALTA_HORSE_RULES="", ALTA_HORSE_PAGES="1") as g:
        a = own(g)
        a.place = (g.body[0] + 1500.0, *g.body[1:])
        g.server.stable._put(a.place)
        g.go(0.14, Y)
        assert g.server.stable._whistle is not None
        assert not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    wanted = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not wanted or any(w in name for w in wanted)):
            test()
            print("ok", name)
    print("all passed")
