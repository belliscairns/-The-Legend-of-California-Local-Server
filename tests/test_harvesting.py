"""Carcasses and skinning (ds/world/harvesting.py). No game, no port: a small stand-in for the world.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_harvesting.py"""
import logging
import os
import random
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, harvesting as H  # noqa: E402

F = 25                                                   # the button bit of IA_Interact
DOE, PLACE = "deer_doe_tier1", (1000.0, 2000.0, 50.0)
FIXED = {"animal_hide": 6, "bone": 3, "tough_meat": 2}


def with_env(do, **env):
    names = set(env) | {"ALTA_HARVESTING", "ALTA_GATHER", "ALTA_GATHER_BODIES", "ALTA_HARVESTING_KNIFE",
                        "ALTA_HARVESTING_SECONDS", "ALTA_HARVESTING_LIFE", "ALTA_HARVESTING_SEED", "ALTA_HARVESTING_SKIN"}
    before = {k: os.environ.get(k) for k in names}
    for k in names:
        os.environ.pop(k, None)
    os.environ.update(env)
    try:
        return do()
    finally:
        for k, v in before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


class Giver:
    """The part of give.Giver that is used: all of one kind or nothing. `room`: how many kinds still fit."""
    def __init__(self, room=99):
        self.room, self.given = room, {}

    def give(self, key, count):
        if self.room <= 0:
            raise ValueError("the backpack has no room")
        self.room -= 1
        self.given[key] = self.given.get(key, 0) + count
        return "Given"


class World:
    """Clock, player, backpack, things and the plan of sim.Simulation, as far as harvesting.py uses them."""
    def __init__(self, knife="skinning_knife_t1"):
        self.clock, self.plan, self.removed = 0.0, [], []
        self.player = SimpleNamespace(position=PLACE)
        self.bag = SimpleNamespace(slots={0: (900, knife, 1)} if knife else {})
        self.things = {}
        self.health = SimpleNamespace(down=False)

    def at(self, when, do):
        self.plan.append((when, do))

    def remove_thing(self, number):
        self.removed.append(number)
        return self.things.pop(number, None) is not None

    def run(self, seconds, harvester=None, buttons=None, step=0.1):
        """The world goes on; each step is one input command with these keys down."""
        until = self.clock + seconds
        while self.clock < until - 1e-9:
            self.clock = round(self.clock + step, 6)
            due = [p for p in self.plan if p[0] <= self.clock]
            self.plan = [p for p in self.plan if p[0] > self.clock]
            for _, do in due:
                do()
            if harvester is not None:
                if buttons is not None:
                    harvester.feed_input(buttons)
                harvester.step(self.clock)


def body(world, number=7, key="deer_doe_tier1", place=PLACE, **more):
    thing = SimpleNamespace(number=number, key=key, place=place, **more)
    world.things[number] = thing
    return thing


def make(knife="skinning_knife_t1", room=99, roll=None, **more):
    world, giver, said = World(knife), Giver(room), []
    h = H.Harvester(world, giver, said.append, random.Random(3), roll=roll or (lambda table, rng, tier, stats: dict(FIXED)), **more)
    h.feed_input(())                                     # the first command: no key is down
    return world, giver, said, h


def skin(world, h):
    """F held for as long as it takes, then let go, and the things arrive."""
    world.run(h.seconds + 0.3, h, (F,))
    world.run(2.0, h, ())


def heard(*kinds):
    got = []
    events.forget()
    events.listen(lambda what, facts: got.append((what, facts)), *kinds)
    return got


# --- the data ---------------------------------------------------------------------------
def test_the_tables_by_species_are_the_games_own():
    rows = H.data()["creatures"]
    assert rows[DOE]["table"] == "LootTable_Skinning_Deer_Doe" and rows[DOE]["tier"] == 1
    assert rows["deer_stag_tier2"]["table"] == "LootTable_Skinning_Deer_Buck" and rows["deer_stag_tier2"]["tier"] == 2
    assert rows["rabbit_base"]["table"] == "LootTable_Skinning_Rabbit"
    assert rows["boar_giant_boar_rare_spawn"]["table"] == "LootTable_Skinning_Boar_GiantBoar"
    assert all(r["type"] == "EHarvestingType_Skinning" and r["known_table"] for r in rows.values())
    assert H.data()["seconds"] == 5.0 and "skinning_knife_t1" in H.data()["knives"]
    assert H.row_of("horse") is None and H.row_of({"dcr": "/x/DCR_None.DCR_None", "name": "Chair"}) is None
    assert H.row_of({"dcr": "/Game/DCR_AIAgent_Deer_Doe_Tier3.DCR_AIAgent_Deer_Doe_Tier3", "tier": 3}) == {
        "table": "LootTable_Skinning_Deer_Doe", "tier": 3, "types": rows["deer_doe_tier3"]["types"],
        "dcr": "DCR_AIAgent_Deer_Doe_Tier3"}


def test_a_doe_gives_hide_bone_sinew_and_fat_from_the_real_table():
    from ds.world import loot
    if "LootTable_Skinning_Deer_Doe" not in loot.data()["tables"]:
        print("   (data/loot_tables.json is not there: left out)")
        return
    for seed in range(20):
        world, giver, said, h = make(roll=loot.roll)
        h.rng = random.Random(seed)
        h.on_animal_died(body(world), DOE, PLACE, 0.0)
        skin(world, h)
        got = giver.given
        assert 3 <= got["bone"] <= 4 and 5 <= got["animal_hide"] <= 7 and 3 <= got["sinew"] <= 5, got
        assert 1 <= got["animal_fat"] <= 3, got
        assert set(got) <= {"bone", "animal_hide", "sinew", "animal_fat", "tough_meat"}, got      # tier 1, crude knife
        assert "animal_hide_pristine" not in got


def test_a_tier_three_animal_gives_pristine_hide():
    from ds.world import loot
    if "LootTable_Skinning_Deer_Doe" not in loot.data()["tables"]:
        return
    world, giver, said, h = make(roll=loot.roll)
    h.on_animal_died(body(world, key="deer_doe_tier3"), "deer_doe_tier3", PLACE, 0.0)
    skin(world, h)
    assert "animal_hide_pristine" in giver.given and "animal_hide" not in giver.given


# --- the loop ---------------------------------------------------------------------------
def test_hunt_approach_hold_f_and_get_meat_and_hide():
    got = heard("gather", "loot", "skin")
    world, giver, said, h = make()
    c = h.on_animal_died(body(world), DOE, PLACE, 0.0)
    assert c is not None and not c.skinned and h.near() is c
    world.run(1.0, h, ())
    assert any("hold F" in line for line in said) and not giver.given
    skin(world, h)
    assert giver.given == FIXED
    assert sorted((w, f["item"], f["count"]) for w, f in got) == sorted(
        [("gather", k, n) for k, n in FIXED.items()] + [("loot", k, n) for k, n in FIXED.items()])
    assert all(f["source"] == "body" for _, f in got)
    assert all(f["tool"] == "skinning_knife_t1" for w, f in got if w == "gather")
    assert not h.carcasses and world.removed == [7]              # empty: the body is taken away (READ: destroyed)
    events.forget()


def test_letting_go_begins_anew():
    world, giver, said, h = make()
    h.on_animal_died(body(world), DOE, PLACE, 0.0)
    world.run(4.0, h, (F,))
    world.run(0.5, h, ())                                         # let go after 4 of 5 seconds
    world.run(4.0, h, (F,))
    assert not giver.given
    world.run(1.5, h, (F,))
    world.run(2.0, h, ())
    assert giver.given == FIXED


def test_a_key_that_was_down_before_does_not_skin():
    world, giver, said = World(), Giver(), []
    h = H.Harvester(world, giver, said.append, roll=lambda *a: dict(FIXED))
    h.on_animal_died(body(world), DOE, PLACE, 0.0)
    world.run(8.0, h, (F,))                                       # held since before the join
    assert not giver.given


def test_too_far_or_in_a_window_or_down_does_nothing():
    world, giver, said, h = make()
    h.on_animal_died(body(world), DOE, PLACE, 0.0)
    world.player.position = (PLACE[0] + H.REACH + 50, PLACE[1], PLACE[2])
    world.run(7.0, h, (F,))
    assert not giver.given and h.near() is None
    world.player.position = PLACE
    world.run(0.2, h, ())
    world.clock += 0.1
    for _ in range(80):
        world.clock += 0.1
        h.feed_input((F,), in_window=True)
        h.step(world.clock)
    assert not giver.given
    h.feed_input(())
    world.health.down = True
    world.run(7.0, h, (F,))
    assert not giver.given


# --- the knife --------------------------------------------------------------------------
def test_no_knife_no_skinning():
    world, giver, said, h = make(knife=None)
    c = h.on_animal_died(body(world), DOE, PLACE, 0.0)
    world.run(7.0, h, (F,))
    assert not giver.given and not c.skinned and any("skinning knife" in line for line in said)
    assert h.harvest(c) == {} and not c.skinned                   # not by the back door either
    world.run(0.3, h, ())
    world.bag.slots[0] = (900, "skinning_knife_t2", 1)            # now there is one
    skin(world, h)
    assert giver.given == FIXED


def test_the_knife_can_be_switched_off():
    world, giver, said, h = make(knife=None, needs_knife=False)
    h.on_animal_died(body(world), DOE, PLACE, 0.0)
    skin(world, h)
    assert giver.given == FIXED


def test_the_best_knife_is_named_in_the_events():
    got = heard("gather")
    world, giver, said, h = make()
    world.bag.slots[1] = (901, "skinning_knife_t3", 1)
    h.on_animal_died(body(world), DOE, PLACE, 0.0)
    skin(world, h)
    assert {f["tool"] for _, f in got} == {"skinning_knife_t3"}
    events.forget()


# --- exactly once -----------------------------------------------------------------------
def test_a_carcass_yields_exactly_once():
    rolls = []

    def roll(table, rng, tier, stats):
        rolls.append(table)
        return dict(FIXED)
    world, giver, said, h = make(roll=roll)
    c = h.on_animal_died(body(world), DOE, PLACE, 0.0)
    skin(world, h)
    assert h.harvest(c) == {}                                     # the carcass object kept by somebody
    h.take(c)
    skin(world, h)                                                # F again at the same place
    skin(world, h)
    assert rolls == ["LootTable_Skinning_Deer_Doe"] and giver.given == FIXED


def test_the_same_animal_is_no_second_carcass():
    world, giver, said, h = make()
    thing = body(world)
    assert h.on_animal_died(thing, DOE, PLACE, 0.0) is not None
    assert h.on_animal_died(thing, DOE, PLACE, 0.0) is None       # told twice
    skin(world, h)
    assert h.on_animal_died(body(world, number=31), DOE, PLACE, world.clock) is None   # back in view with a new number
    skin(world, h)
    assert giver.given == FIXED
    world.clock += H.SPENT_KEPT + 1
    h.step(world.clock)
    assert h.on_animal_died(body(world, number=32), DOE, PLACE, world.clock) is not None   # an hour later: a new animal


def test_the_spawners_own_name_is_the_identity():
    world, giver, said, h = make()
    c = h.on_animal_died(body(world, lasting="herd3:doe2"), DOE, PLACE, 0.0)
    assert c.identity == "herd3:doe2"
    far = (PLACE[0] + 5000, PLACE[1], PLACE[2])
    assert h.on_animal_died(body(world, number=8, lasting="herd3:doe2"), DOE, far, 1.0) is None
    assert h.on_animal_died(body(world, number=9, lasting="herd3:doe4"), DOE, PLACE, 1.0) is not None


def test_leaving_and_returning_does_not_refill():
    world, giver, said, h = make(room=1)
    c = h.on_animal_died(body(world), DOE, PLACE, 0.0)
    skin(world, h)
    left = dict(c.holds)
    assert len(giver.given) == 1 and len(left) == 2
    world.things.pop(7)                                           # out of view: the entity is gone
    h.seen_again(c.identity, None)
    world.player.position = (PLACE[0] + 9000, PLACE[1], PLACE[2])
    world.run(20.0, h, ())
    world.player.position = PLACE                                 # back, the body has a new number
    body(world, number=44)
    h.seen_again(c.identity, 44)
    world.run(1.0, h, ())
    assert h.carcasses[c.identity].holds == left and c.skinned


# --- a full backpack ----------------------------------------------------------------------
def test_a_full_backpack_keeps_the_rest_for_later():
    got = heard("gather")
    world, giver, said, h = make(room=1)
    c = h.on_animal_died(body(world), DOE, PLACE, 0.0)
    skin(world, h)
    assert sum(giver.given.values()) + sum(c.holds.values()) == sum(FIXED.values())      # nothing lost, nothing made
    assert len(giver.given) == 1 and any("Still on the" in line for line in said)
    assert [f["item"] for _, f in got] == list(giver.given)       # only what arrived was told
    world.run(1.0, h, (F,))                                       # still no room
    world.run(1.0, h, ())
    assert len(giver.given) == 1 and c.identity in h.carcasses
    giver.room = 99
    world.run(0.2, h, (F,))                                       # one press, no holding: it is skinned already
    world.run(2.0, h, ())
    assert giver.given == FIXED and not h.carcasses
    assert sorted(f["item"] for _, f in got) == sorted(FIXED)     # each told once
    events.forget()


def test_without_a_giver_nothing_is_lost():
    world, said = World(), []
    h = H.Harvester(world, None, said.append, roll=lambda *a: dict(FIXED))
    h.feed_input(())
    c = h.on_animal_died(body(world), DOE, PLACE, 0.0)
    skin(world, h)
    assert c.holds == FIXED and c.identity in h.carcasses


def test_a_giver_that_fails_half_way_takes_nothing_off():
    class Breaks(Giver):
        def give(self, key, count):
            if key == "bone":
                raise RuntimeError("no recorded layout")
            return super().give(key, count)
    world, said = World(), []
    giver = Breaks()
    h = H.Harvester(world, giver, said.append, roll=lambda *a: dict(FIXED))
    h.feed_input(())
    c = h.on_animal_died(body(world), DOE, PLACE, 0.0)
    skin(world, h)
    assert c.holds == {"bone": 3} and "bone" not in giver.given and len(giver.given) == 2


# --- its time ----------------------------------------------------------------------------
def test_a_carcass_ends_after_its_time():
    world, giver, said, h = make(life=30.0)
    c = h.on_animal_died(body(world), DOE, PLACE, 0.0)
    world.run(29.0, h, ())
    assert c.identity in h.carcasses and not world.removed
    world.run(2.0, h, ())
    assert not h.carcasses and world.removed == [7]
    skin(world, h)
    assert not giver.given
    assert h.on_animal_died(body(world, number=8), DOE, PLACE, world.clock) is None       # and it is no new one


def test_the_time_is_the_games_default_of_five_minutes():
    assert H.LIFE == 300.0 and H.SECONDS == 5.0
    world, giver, said, h = make()
    c = h.on_animal_died(body(world), DOE, PLACE, 10.0)
    assert c.ends == 310.0


# --- saving ------------------------------------------------------------------------------
def test_dump_and_load_keep_what_is_left_and_who_is_spent():
    world, giver, said, h = make(room=1, life=100.0)
    c = h.on_animal_died(body(world), DOE, PLACE, 0.0)
    fresh = h.on_animal_died(body(world, number=8, lasting="b"), "rabbit_base", (PLACE[0] + 5000, PLACE[1], PLACE[2]), 0.0)
    gone = h.on_animal_died(body(world, number=9, lasting="c"), DOE, (PLACE[0], PLACE[1] + 5000, PLACE[2]), 0.0)
    h._end(gone.identity, world.clock)
    skin(world, h)
    saved = h.dump()
    import json
    saved = json.loads(json.dumps(saved))                         # it is plain data

    world2, giver2, said2, h2 = make()                            # a new session: the clock starts at 0
    h2.load(saved)
    back = h2.carcasses[c.identity]
    assert back.skinned and back.holds == c.holds and back.tool == "skinning_knife_t1" and back.number is None
    assert not h2.carcasses["b"].skinned and h2.carcasses["b"].table == fresh.table
    assert abs(back.ends - (100.0 - world.clock)) < 0.5           # the time left counts on, it does not begin anew
    assert h2.on_animal_died(body(world2, number=3, lasting="c"), DOE, PLACE, 0.0) is None    # spent stays spent
    assert h2.on_animal_died(body(world2), DOE, PLACE, 0.0) is None                          # and a carcass stays one
    world2.run(0.3, h2, (F,))
    world2.run(2.0, h2, ())
    assert sum(giver.given.values()) + sum(giver2.given.values()) == sum(FIXED.values())     # over both sessions: once
    assert c.identity not in h2.carcasses


def test_loading_twice_or_rubbish_gives_nothing_extra():
    world, giver, said, h = make()
    h.on_animal_died(body(world), DOE, PLACE, 0.0)
    saved = h.dump()
    h.load(saved)
    h.load(saved)
    assert len(h.carcasses) == 1
    h.load({"carcasses": [{"no": "identity"}, {"identity": "x", "table": "T", "place": [0, 0, 0], "holds": {"bone": -4}}],
            "spent": {"y": "soon"}})
    assert list(h.carcasses) == ["x"] and h.carcasses["x"].holds == {} and not h.spent
    h.load(None)
    assert not h.carcasses


# --- the switch, and combat's sack ----------------------------------------------------------
def test_off_without_the_switch():
    world = World()
    assert with_env(lambda: H.from_env(world, Giver())) is None
    assert with_env(lambda: H.owns_bodies()) is False
    assert with_env(lambda: H.from_env(world, Giver()), ALTA_HARVESTING="0") is None
    assert not world.plan and not world.things


def test_on_with_the_switch_and_its_numbers():
    world, chat = World(), SimpleNamespace(lines=[])
    h = with_env(lambda: H.from_env(world, Giver(), chat), ALTA_HARVESTING="1")
    assert h is not None and h.seconds == 5.0 and h.life == 300.0 and h.needs_knife and not h.tell_skin
    h = with_env(lambda: H.from_env(world, Giver(), chat), ALTA_HARVESTING="1", ALTA_HARVESTING_KNIFE="0",
                 ALTA_HARVESTING_SECONDS="2", ALTA_HARVESTING_LIFE="60", ALTA_HARVESTING_SKIN="1")
    assert (h.seconds, h.life, h.needs_knife, h.tell_skin) == (2.0, 60.0, False, True)
    assert with_env(lambda: H.from_env(world, Giver()), ALTA_HARVESTING="1", ALTA_HARVESTING_LIFE="soon") is None
    h.on_animal_died(body(world), DOE, PLACE, 0.0)
    h.feed_input(())
    assert chat.lines and "skin" in chat.lines[0]


def test_never_together_with_gatherings_own_skinning():
    world = World()
    assert with_env(lambda: H.owns_bodies(), ALTA_HARVESTING="1") is True
    assert with_env(lambda: H.owns_bodies(), ALTA_HARVESTING="1", ALTA_GATHER="1") is False
    assert with_env(lambda: H.from_env(world, Giver()), ALTA_HARVESTING="1", ALTA_GATHER="1") is None
    assert with_env(lambda: H.owns_bodies(), ALTA_HARVESTING="1", ALTA_GATHER="1", ALTA_GATHER_BODIES="0") is True


def test_no_double_pay_with_combats_sack():
    """The line the master puts into combat._leave_loot is `if self._is_creature(thing) and harvesting.owns_bodies(): return`.
    Here the same rule on a stand-in: one death pays through exactly one of the two."""
    def death(world, loot_drops, harvester):
        thing = body(world)
        if harvester is not None:
            harvester.on_animal_died(thing, DOE, PLACE, world.clock)
        if not H.owns_bodies():                                   # combat's own drop, as today
            loot_drops.append(dict(FIXED))

    def both():
        world, giver, said, h = make()
        drops = []
        death(world, drops, h)
        skin(world, h)
        return drops, giver.given
    drops, given = with_env(both, ALTA_HARVESTING="1")
    assert drops == [] and given == FIXED                         # skinned, no sack
    drops = []
    with_env(lambda: death(World(), drops, None))                 # the switch off: the sack as before, no carcass
    assert drops == [FIXED]


def test_the_skin_event_only_when_asked():
    got = heard()
    world, giver, said, h = make()
    h.on_animal_died(body(world), DOE, PLACE, 0.0)
    skin(world, h)
    assert "skin" not in [w for w, _ in got]
    got = heard()
    world, giver, said, h = make(tell_skin=True)
    h.on_animal_died(body(world, key="deer_doe_tier2"), "deer_doe_tier2", PLACE, 0.0)
    skin(world, h)
    skins = [f for w, f in got if w == "skin"]
    assert len(skins) == 1 and skins[0]["who"] == "deer_doe_tier2" and skins[0]["tier"] == 2
    assert skins[0]["tool"] == "skinning_knife_t1" and "Deer" in skins[0]["types"]
    events.forget()


def test_an_animal_without_a_table_is_no_carcass():
    world, giver, said, h = make()
    assert h.on_animal_died(body(world, key="horse"), "horse", PLACE, 0.0) is None and not h.carcasses


def test_a_table_that_cannot_be_rolled_gives_nothing_once():
    def roll(*a):
        raise KeyError("no such table")
    world, giver, said, h = make(roll=roll)
    c = h.on_animal_died(body(world), DOE, PLACE, 0.0)
    skin(world, h)
    assert not giver.given and c.identity not in h.carcasses and c.identity in h.spent


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
    print("all passed")
