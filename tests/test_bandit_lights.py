"""Lanterns and torches of bandits at night (ds/world/bandit_lights.py), over the real land. Nothing here says that the game takes it.
Run: PYTHONPATH=. python tests/test_bandit_lights.py [names]"""
import logging
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import bandit_lights as L, habitat, patrol, people, sim  # noqa: E402
from support import run, with_env  # noqa: E402,F401
from test_bandit_camps import calm_feet, camp_fight, play  # noqa: E402
from test_bandit_fight import OPEN  # noqa: E402
from test_combat import at_ease  # noqa: E402

FAR = (0.0, -15_000.0)
MEN = [("bandit_pistol_t2", 0, 0, 0), ("bandit_bow", 4000, 0, 0), ("bandit_carbine_t2", 0, 4000, 0), ("bandit_shotgunner_t2", -4000, 0, 0),
       ("bandit_sapistol_t2", 0, -4000, 0), ("bandit_breech_t2", 4000, 4000, 0)]


def holds(f, man):
    return people.table()["people"][f.them.minds[man.number].name]["stance"]


def set_night(world, dark=True):
    world.day_shift = 0.0
    while habitat.sky(habitat.now(world)).night is not dark or habitat.sky(habitat.now(world)).left < 200:
        world.day_shift += 60.0


def at_night(word, *men, camps="", dark=True):
    os.environ[L.SWITCH] = word
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    f = camp_fight(camps, *men, away=FAR)
    f.lights = L.hang(f.them, random.Random(1))
    set_night(f.world, dark)
    return f


def scripts(man):
    return [row["script"] for row in man.entity.ds_instances]


def bits(f, man):
    """What his script data weighs when all of it is sent now."""
    return whole(f, man).num_bits


def whole(f, man):
    man.entity.ds_lost(True)
    return man.entity.ds_data(f.world.producer.frame_index + 1000)


def test_the_clips_have_their_numbers():
    for gun in L.MOVES:
        assert L.moves_of(gun) is L.MOVES[gun], gun
        assert L.MOVES[gun].keys() >= {"idle", "walk_start", "walk", "walk_stop", "rate"}
        assert set(patrol.moves_of(gun)) >= set(L.MOVES[gun]), gun


def test_every_value_is_sent():
    """What does not fit its member is left out with a word in the log: there is none. And each member is one the recorded script has."""
    heard = []
    listener = logging.Handler(logging.WARNING)
    listener.emit = lambda record: heard.append(record.getMessage())
    logging.getLogger().addHandler(listener)
    try:
        with at_ease():
            f = at_night("1", *MEN)
            play(f, 60)
            assert len(f.lights.lit) >= 5
            for man in f.men:
                whole(f, man)
                if man.number in f.lights.lit:
                    state = man.entity.ds_instances[-1]["state"]
                    want = {L.PASSIVE, L.SOCKET, L.EFFECT_SOCKET, L.HANDLE, L.GRAPH, L.MESH, *((L.EFFECT, L.SOUND) if holds(f, man) == "bow" else (L.ACTIVE,))}
                    assert set(state["var_values"]) == want and state["var_members"] == L.MEMBERS
    finally:
        logging.getLogger().removeHandler(listener)
    assert not [line for line in heard if "251" in line or "LIGHT" in line], heard


def test_night_and_day():
    with at_ease():
        for word in ("mesh", "1"):
            f = at_night(word, *MEN)
            before = [bits(f, m) for m in f.men]
            was = [scripts(m) for m in f.men]
            play(f, 60)
            print(f"  {word}: {len(f.lights.lit)} of {len(f.men)} have a light")
            assert len(f.lights.lit) >= 5, f.lights.bad
            assert not f.lights.bad
            for man, had, old in zip(f.men, before, was):
                if man.number not in f.lights.lit:
                    continue
                assert scripts(man) == [*old, L.SCRIPT], "one more, behind the others"
                row = man.entity.ds_instances[-1]
                assert row["state"]["branch_value"] == L.ON and row["id"] not in [r["id"] for r in man.entity.ds_instances[:-1]]
                print(f"    {holds(f, man)}: {had} -> {bits(f, man)} bits, once")
                clips = {c["id"] for c in L.MOVES[holds(f, man)].values() if isinstance(c, dict)}
                assert f.track[man.number][-1][2] in clips, "he holds it up"
                assert calm_feet(f.track[man.number]) < 3.0
            set_night(f.world, False)
            play(f, 40)
            assert not f.lights.lit and [scripts(m) for m in f.men] == was, "by day it is gone"
            assert [bits(f, m) for m in f.men] == before
            for man in f.men:
                assert man.entity.stance.stroll.moves is not L.MOVES[holds(f, man)]


def test_by_day_nobody():
    with at_ease():
        f = at_night("1", *MEN, dark=False)
        play(f, 40)
        assert not f.lights.lit


def test_a_fight_ends_it():
    with at_ease():
        f = at_night("1", *MEN[:2])
        play(f, 60)
        number = next(iter(f.lights.lit))
        man = f.world.things[number]
        f.them.rouse(f.them.minds[number], "is hit")
        f.go(0.05)
        assert number not in f.lights.lit and L.SCRIPT not in scripts(man)
        rest = [n for n in f.lights.lit]
        for n in rest:
            thing = f.world.things[n]
            thing.health = 0.0
            f.combat._die(thing, "front")
        f.go(0.3)
        assert not f.lights.lit and all(L.SCRIPT not in scripts(m) for m in f.men)


def test_one_light_is_enough():
    with at_ease():
        f = at_night("mesh", *[("bandit_pistol_t2", 400 * n, 0, 0) for n in range(4)])
        play(f, 8)
        assert len(f.lights.lit) == 1, "30 m: he sees by the light of another"


def test_with_the_patrol():
    with at_ease():
        f = at_night("mesh", ("bandit_pistol_t2", 300, 0, 0), ("bandit_pistol_t2", -300, 200, 90), camps="patrol")
        most = 0
        for _ in range(60):
            play(f, 4)
            most = max(most, sum(getattr(f.world.things[n].entity.stance.stroll, "kind", "") == "patrol" for n in f.lights.lit))
        assert most == 1 and not f.lights.bad
        assert all(calm_feet(f.track[m.number]) < 3.0 for m in f.men)


def test_what_cannot_be_written_is_not_put_there():
    with at_ease():
        f = at_night("1", *MEN[:1])
        was, keep = scripts(f.men[0]), L.script
        try:
            L.script = lambda *a: None                   # a word the dictionary does not know
            play(f, 20)
        finally:
            L.script = keep
        assert not f.lights.lit and scripts(f.men[0]) == was


def test_off_is_as_before():
    def sent(word):
        people._made.clear()                             # the first of each kind again: the same clothes
        f = at_night(word, *MEN)
        play(f, 20)
        return [f.track[m.number] for m in f.men], [whole(f, m).to_bytes() for m in f.men], f.lights
    with at_ease():
        a, b = sent(""), sent("0")
        assert a[:2] == b[:2] and a[2] is None and b[2] is None
        assert math.isfinite(OPEN[0])


def main():
    keep = {k: os.environ.get(k) for k in (L.SWITCH, "ALTA_BANDIT_CAMPS", "ALTA_BANDITS_WALK")}
    try:
        run(globals())
    finally:
        for k, v in keep.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


if __name__ == "__main__":
    main()
