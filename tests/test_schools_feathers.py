"""The mark of a school of fish (fish_schools.py, ALTA_SCHOOLS) and a shot bird's feathers (feathers.py, ALTA_BIRD_FEATHERS), in the
whole server, every message built for real. Nothing here is the game. Standalone: `python tests/test_schools_feathers.py [part]`."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_fishing_play import SHORE, Play  # noqa: E402 - sets the message size too
from ds.world import feathers as F, fish_schools as S, producer, spawns  # noqa: E402

AT = (SHORE[0] - 2500.0, SHORE[1])
NEW = {27320, 27321, 27322}


def things(p):
    return [n for n, t in p.world.things.items() if t.key == S.KEY]


def well(p):
    bad = [x for x in p.g.faults.lines if "[WILD]" not in x]
    assert not bad, bad


def test_off_nothing_changes():
    with Play() as p:
        many = set(p.world.producer.entities)
        p.f.add_spot(AT, 4)
        p.g.play(seconds=3.0)
        assert p.s.fish_schools is None and p.s.feathers is None and not things(p) and not NEW & set(producer.ANNOUNCED)
        assert not {12520, 12521, 12522, 12523} & (set(p.world.producer.entities) | many)
        well(p)


def test_splashes_where_the_school_is():
    with Play(ALTA_SCHOOLS="1") as p:
        assert not {12522, 12523} & set(p.world.producer.entities) and 27322 not in producer.ANNOUNCED, "nothing at the join"
        spot = p.f.add_spot(AT, 4)
        p.g.play(seconds=9.0)
        effect = p.s.fish_schools.effects[0]
        assert 2 <= effect.told <= 5 and 12522 in p.world.producer.entities, effect.told
        assert math.dist(effect.spot[:2], AT) <= S.WITHIN + 1 and effect.spot[2] == 0.0, "on the sea"
        assert producer.ANNOUNCED[27322] == producer.ds_asset_id(S.SPLASH + ".NS_Fishing_Buoy_Entry")
        two = p.f.add_spot((AT[0], AT[1] + 1500.0), 3)
        p.g.play(seconds=5.0)
        assert p.s.fish_schools.effects[1].told and 12523 in p.world.producer.entities
        p.f.spots.remove(spot)
        p.f.spots.remove(two)
        p.g.play(seconds=0.5)
        told = effect.told
        p.g.play(seconds=6.0)
        assert effect.told == told and not p.s.fish_schools.marks, "the school is gone"
        assert not things(p)
        S.joined(p.s)
        assert 27322 not in producer.ANNOUNCED, "another join starts with nothing"
        well(p)


def test_the_games_own_spot():
    with Play(ALTA_SCHOOLS="spot") as p:
        assert not things(p)
        spot = p.f.add_spot(AT, 4)
        p.g.play(seconds=1.0)
        (number,) = things(p)
        thing = p.world.things[number]
        assert thing.place == (*AT, 0.0)
        ds = S.spot_spawn((*AT, 0.0), 4).ds
        assert ds["guid_count"] == 11179 and len(ds["instances"]) == 1 and ds["instances"][0]["interfaces"] == 1
        assert ds["instances"][0]["script"] == 3695 and ds["instances"][0]["state"]["var_values"][1] == 4.0
        p.f.spots.remove(spot)                           # fished empty, or left behind
        p.g.play(seconds=0.5)
        assert not things(p)
        p.f.add_spot(AT, 4)
        p.g.play(seconds=0.5)
        assert len(things(p)) == 1
        S.joined(p.s)
        assert not things(p), "the world is kept, the mark is not"
        well(p)


def test_no_room_no_mark_and_the_school_is_there():
    with Play(ALTA_SCHOOLS="spot") as p:
        kept, p.world.room_bits = p.world.room_bits, 0
        p.f.add_spot(AT, 4)
        p.g.play(seconds=1.0)
        p.world.room_bits = kept
        assert not things(p) and p.s.fish_schools.failed and p.f.spots
    with Play(ALTA_SCHOOLS="splash") as p:
        kept, p.world.room_bits = p.world.room_bits, 0
        p.f.add_spot(AT, 4)
        p.g.play(seconds=1.0)
        p.world.room_bits = kept
        assert p.s.fish_schools.effects[0].failed and p.f.spots and 27322 not in producer.ANNOUNCED


def shoot(p, key, up=0.0):
    x, y, z = p.world.player.position
    thing = p.world.add_thing(spawns.Spawn(key, (x + 800.0, y, z + up)))
    p.g.play(seconds=0.5)
    place = thing.place
    p.s.combat._die(thing, "front")
    p.g.play(seconds=0.6)
    return place


def test_feathers_where_a_bird_was_shot():
    with Play(ALTA_BIRD_FEATHERS="1") as p:
        assert not NEW & set(producer.ANNOUNCED) and not {12520, 12521} & set(p.world.producer.entities), "nothing at the join"
        shoot(p, "rabbit_base")
        assert 12520 not in p.world.producer.entities, "a rabbit has none"
        place = shoot(p, "crow_stationary")
        effect = p.s.feathers.effects[False]
        assert effect.told == 1 and math.dist(effect.spot, place) < 5.0 and 12520 in p.world.producer.entities
        assert producer.ANNOUNCED[27320] == producer.ds_asset_id(F.FEATHERS[0] + ".NS_Bird_Feathers")
        shoot(p, "gull_stationary")
        assert effect.told == 2
        p.g.play(seconds=2.0)
        assert effect.told == 2, "once for each"
        assert not p.s.feathers.effects[True].told
        old = p.s.feathers
        new = F.joined(p.s)
        assert new is not old and not NEW & set(producer.ANNOUNCED)
        well(p)


def test_no_room_no_feathers_and_the_bird_dies():
    with Play(ALTA_BIRD_FEATHERS="1") as p:
        x, y, z = p.world.player.position
        thing = p.world.add_thing(spawns.Spawn("crow_stationary", (x + 800.0, y, z)))
        p.g.play(seconds=0.3)
        kept, p.world.room_bits = p.world.room_bits, 0
        p.s.combat._die(thing, "front")
        p.world.room_bits = kept
        p.g.play(seconds=0.5)
        assert thing.number in p.s.combat.dead and p.s.feathers.effects[False].failed and 27320 not in producer.ANNOUNCED


if __name__ == "__main__":
    import traceback
    part, wrong = (sys.argv[1:] or [""])[0], 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and part in name:
            try:
                test()
                print("ok  ", name)
            except Exception:  # noqa: BLE001
                wrong += 1
                print("FAIL", name)
                traceback.print_exc()
    sys.exit(1 if wrong else 0)
