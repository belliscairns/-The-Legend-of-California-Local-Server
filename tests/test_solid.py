"""Bodies one cannot walk through (ds/world/solid.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_solid.py"""
import copy
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import people, producer as P, script_state, sim, solid, spawns as S  # noqa: E402
from ds.world.animals import Vector  # noqa: E402
from ds.world.inventory import StructOf  # noqa: E402

BANDITS = ("bandit_pistol_t2", "bandit_carbine_t3", "bandit_shotgunner_t2", "bandit_bow", "bandit_breech")
ANIMALS = ("doe", "bear_tier2", "wolf_tier1", "rabbit_base", "deer_stag_tier3", "bison_base")


def world(solid_words=None, **more):
    os.environ.update({"ALTA_PEOPLE": "live,pose", "ALTA_ANIMALS": "wander", "ALTA_GUNFIRE": "1", **more})
    os.environ.pop("ALTA_SOLID", None)
    if solid_words is not None:
        os.environ["ALTA_SOLID"] = solid_words
    people._made.clear()


def spawn(name):
    return S.parse_spawns(f"{name}+@500,0,0")[0]


def scripts(name):
    people._made.clear()                                 # the first of his kind each time: he looks the same
    return spawn(name).ds["instances"]


def branch(instances, script):
    return next(i["state"]["branch_value"] for i in instances if i["script"] == script)


def test_off_unless_asked():
    for words in (None, "", "0", "off", "dance"):
        world(words)
        for name in (*BANDITS, *ANIMALS, "horse"):
            found = scripts(name)
            assert not {12, 34, 274} & {i["script"] for i in found}, name
            assert solid.of(object(), found) is None


def test_what_is_added():
    """His health and the mover come last, on top of what was there, and only for the kinds that were asked for."""
    alive = lambda was: (was[-1][0] + 1, 34, 0b111000)
    names = {"people": BANDITS, "animals": ANIMALS, "horses": ("horse",)}
    world()
    before = {name: copy.deepcopy([(i["id"], i["script"], i["state"]["branch_value"]) for i in scripts(name)])
              for group in names.values() for name in group}
    for words in ("1", "people", "animals", "horses", "people, horses"):
        world(words)
        for kind, group in names.items():
            on = words == "1" or kind in words
            for name in group:
                found, was = [(i["id"], i["script"], i["state"]["branch_value"]) for i in scripts(name)], before[name]
                if not on:
                    assert found == was, (words, name)
                elif kind == "horses":
                    assert found == [(1, 118, was[0][2] | 1 << 5), *was[1:], alive(was)]
                elif kind == "people":
                    assert found == [(1, 31, was[0][2] | 1 << 7), *was[1:], alive(was), (was[-1][0] + 2, 12, 0b1100)], name
                else:
                    assert found == [*was, alive(was), (was[-1][0] + 2, 274, 1 << 6 | 1 << 11 | 1 << 12)], name


def test_the_player_may_bump_into_them():
    """The player's mover leaves out everybody without ITF_IHealth (his own list, RequireInterfaces), which script 34 gives."""
    world("1")
    for name in ("doe", "bandit_bow", "horse"):
        state = next(i["state"] for i in scripts(name) if i["script"] == 34)
        values = state["var_values"]
        most = values[6]
        assert most > 0 and values == {4: most, 5: 1.0, 6: most, 8: most * 0.25, 9: most * 0.5}, name
        assert values == script_state.fitting_values(state, name)             # every value fits its place
        assert state["branch_value"] >> state["branch_bits"] == 0
        # the six numbers and nothing else are where the values go
        assert [size for size, _ in state["var_kinds"]] == [112, 112, 16, 16, 4, 4, 4, 4, 4, 4, 1]
    e, = S.build_entities([spawn("doe")], appear_frame=10)
    e.ds_data(10)
    e.animal.die(20)
    dead = next(i["state"] for i in told(e.ds_data(20)) if i["script"] == 34)["var_values"]
    assert dead[4] == dead[5] == 0.0 and dead[6] == next(
        i["state"] for i in scripts("doe") if i["script"] == 34)["var_values"][6]


def test_left_alone():
    """No mover in the original (shopkeepers), one we cannot send (birds), or nobody at all; and nobody without a body."""
    world()
    names = ("vendor_stable", "vendor_outpost", "crow", "barrel")
    plain = {name: [(i["script"], i["state"]["branch_value"]) for i in scripts(name)] for name in names}
    world("1")
    assert plain == {name: [(i["script"], i["state"]["branch_value"]) for i in scripts(name)] for name in names}
    world("1", ALTA_PEOPLE="look")                       # an outfit without a pose: his root script is bare
    assert 12 not in [i["script"] for i in scripts("bandit_bow")]
    world("1", ALTA_PEOPLE="0")
    assert [i["script"] for i in scripts("bandit_bow")] == [31]


def test_the_sizes():
    """The doe's, as the game's recipe prints them (DCR_AIAgent_Deer_Base), and every value fits its place."""
    world("1")
    state = scripts("doe")[-1]["state"]
    record = state["var_values"][1]
    assert isinstance(record, StructOf) and (record.type_id, record.members, record.store) == (96, 7, 1)
    told = {k: v.xyz if isinstance(v, Vector) else v for k, v in record.values.items()}
    assert told == {0: 60.0, 1: (65.0, 0.0, 100.0), 2: (-25.0, 0.0, 100.0), 3: 35.0, 4: 35.0, 5: 0.1, 6: 150.0}
    assert state["var_values"][5] == 0.9 and state["var_values"][6] == 110.0
    names = script_state.variable_names(sim.ADIC_RECORDS[274], 0)
    assert (names[1], names[5], names[6]) == ("UseQuadrupedSettings", "BodyScale", "ChestHeight")
    for name in (*ANIMALS, *BANDITS):
        state = scripts(name)[-1]["state"]
        values = state["var_values"] or {}
        assert values.items() <= (script_state.fitting_values(state, name) or {}).items(), name
        assert state["branch_value"] >> state["branch_bits"] == 0
    assert state["var_kinds"][24][1] == script_state.BOOL_KIND        # a bandit: PlayerMover and IsForcingSurface stay false
    assert not {22, 24} & set(script_state.fitting_values(state))
    sizes = solid.sizes()
    assert len(sizes) > 90 and all(10 <= s["radius"] <= 100 and 1 <= s["push"] <= 100 and s["front"][0] > s["back"][0]
                                   for s in sizes.values())


def test_the_player_has_the_same_one():
    from ds import server
    extra = server.BODY_SCRIPT_DEFAULTS["ALTA_BODY_EXTRA_SCRIPTS"]
    assert f"{solid.PEOPLE_MOVER}:{solid.PEOPLE_MOVER_ON:x}" in extra.split(",")


def told(data):
    return data.told[2]


def test_the_dead_can_be_walked_over():
    world("1")
    for name, script, off in (("bandit_pistol_t2", 12, 0), ("bandit_bow", 12, 0), ("doe", 274, 1 << 6)):
        e, = S.build_entities([spawn(name)], appear_frame=10)
        on = branch(told(e.ds_data(10)), script)
        assert e.ds_data(11) is None and e.ds_data(12) is None
        if script == 12:
            e.stance.play(*people.clip_of(people.table()["people"][name]), frame=13)         # he flinches: nothing new
            assert e.ds_data(13) is None
            e.stance.play(*people.clip_of(people.table()["people"][name]), frame=20, stays=True)
        else:
            e.animal.die(20)
        data = e.ds_data(20)
        assert branch(told(data), script) == off != on, name
        assert [i["script"] for i in told(data)][:1] == [31] and e.ds_data(20) is not None   # asked twice for one message
        assert e.ds_data(21) is None                     # once is enough ...
        e.ds_lost()
        again = e.ds_data(25)
        assert branch(told(again), script) == off and e.ds_data(26) is None                  # ... unless it was lost


def test_a_shot_keeps_him_solid():
    world("1")
    e, = S.build_entities([spawn("bandit_pistol_t2")], appear_frame=10)
    first = e.ds_data(10)
    e.gunfire.fire(30, rounds=5, most=6, ago=1.0)
    shot = told(e.ds_data(30))
    assert branch(shot, 12) == 0b1100 and [i["script"] for i in shot] == [i["script"] for i in told(first)]
    e.gunfire.fire(40, rounds=4, most=6, ago=1.0)        # his last one, while he falls
    e.stance.play(*people.clip_of(people.table()["people"]["bandit_pistol_t2"]), frame=40, stays=True)
    both = told(e.ds_data(40))
    assert branch(both, 12) == 0 and any(i.get("actions") for i in both) and e.ds_data(41) is None


def test_one_does_not_change_another():
    world("1")
    one = spawn("doe")
    a, b = S.build_entity(one, 120, 10), S.build_entity(one, 121, 10)
    a.ds_data(10), b.ds_data(10)
    a.animal.die(20)
    assert a.ds_data(20) is not None and b.ds_data(20) is None
    assert branch(S.build_entity(one, 122, 30).ds_data(30).told[2], 274) == solid.ANIMAL_MOVER_ON


def test_messages():
    """Everybody still fits in a message, next to the player."""
    world("1")
    for name in (*BANDITS, *ANIMALS, "horse"):
        one = spawn(name)
        e, = S.build_entities([one], appear_frame=10)
        data = e.ds_data(e.appear_frame)
        assert data.num_bits < 12_000, (name, data.num_bits)
        prod = P.WorldStateProducer(controller_id=2)
        prod.add_entity(e)
        sim.try_out([S.build_entities([one], appear_frame=10)[0]])
        size = lambda message: getattr(message, "num_bits", None) or 8 * len(message)
        first, later = (size(prod.produce_frame(f)) for f in (e.appear_frame, e.appear_frame + 1))
        assert data.num_bits < first < 13_000 and later < 1_500


def test_a_horse_that_was_ridden_dies_like_any_other():
    """FOUND 25 December: what had gone out once more while it lived (saddle.py: carry) kept its death from being told."""
    kept = dict(os.environ)
    try:
        world("1")
        e, = S.build_entities([spawn("horse")], appear_frame=10)
        assert e.ds_data(10) is not None and e.ds_data(11) is None
        e.mover.carry(True)
        assert e.ds_data(20) is not None and e.ds_data(21) is None
        e.mover.carry(False)
        assert e.ds_data(30) is not None and e.ds_data(31) is None
        e.animal.die(40)
        data = e.ds_data(40)
        assert data is not None and not branch(told(data), S.solid.HORSE) & S.solid.HORSE_HAS_AN_OWNER and e.ds_data(41) is None
    finally:
        os.environ.clear()
        os.environ.update(kept)


if __name__ == "__main__":
    logging.getLogger("ds").setLevel(logging.ERROR)
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
