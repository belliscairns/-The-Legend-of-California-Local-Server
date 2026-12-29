"""Thrown off their feet (ds/world/floored.py). Run: PYTHONPATH=. python tests/test_floored.py [names]"""
import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import combat as C, floored as F, people, producer as P, solid, throwing, trampling, weapon_mods  # noqa: E402
from support import run  # noqa: E402
from test_bandit_fight import FRAME, OPEN, Fight  # noqa: E402
from test_combat import at_ease  # noqa: E402

FALL, UP = people.clip_number(F.FALL[0]), F.GETS_UP[2]


def fight(words, *men, seed=1):
    os.environ[F.SWITCH] = words
    f = Fight(OPEN, *(men or (("bandit_pistol_t2", 1200, 0, 180),)), seed=seed)
    f.world.health.current = f.world.health.maximum = 1e6
    F.join(f.combat)
    return f


def shown(f, seconds, n=0):
    """The clips and shares of the next seconds."""
    rows = f.track[f.men[n].number]
    begin = len(rows)
    f.go(seconds)
    return [(row[2], row[3], row[0]) for row in rows[begin:]]


def test_he_lies_and_gets_up():
    with at_ease():
        f = fight("horse")
        f.go(4)
        shots = f.them.shots
        assert shots or f.mind().alert, "he fights"
        assert F.knock(f.combat, f.men[0], "horse") and F.knock(f.combat, f.men[0], "horse"), "a second time changes nothing"
        rows = shown(f, 1.4)
        assert {c for c, _, _ in rows} == {FALL} and all(b[1] >= a[1] for a, b in zip(rows, rows[1:])) and rows[-1][1] > 0.85
        assert len({p for _, _, p in rows}) == 1, "he goes nowhere"
        fired = f.them.shots
        f.combat._play(f.men[0], C.FLINCHES["pistol"][1][0])
        up = shown(f, 2.5)
        assert {c for c, _, _ in up} == {FALL} and up[len(up) // 2][1] < rows[-1][1] and up[-1][1] < 0.1, "the same clip backwards"
        assert f.them.shots == fired and f.mind().alert
        after = shown(f, 10)
        assert FALL not in {c for c, _, _ in after[10:]} and f.them.shots > fired and not f.combat.floored.down, "then he fights on"
        print(f"  down for {F.LIES:g} s, up in {F.RISES:g} s, {f.them.shots - fired} shots afterwards")


def test_with_the_clip_of_getting_up():
    with at_ease():
        assert people.clip_number(F.GETS_UP[0]) == P.ds_asset_id(F.GETS_UP[0] + "." + F.GETS_UP[0].rsplit("/", 1)[1]) == F.GETS_UP[2]
        f = fight("horse,clips")
        f.go(1)
        F.knock(f.combat, f.men[0], "horse")
        rows = shown(f, F.LIES + F.RISES - 0.05)
        order = [c for n, (c, _, _) in enumerate(rows) if not n or rows[n - 1][0] != c]
        assert order == [FALL, UP] and rows[-1][1] > 0.95, order


def test_a_lying_man_is_hit_low_and_stays_when_he_dies():
    with at_ease():
        f = fight("horse")
        man = f.men[0]
        f.go(1)
        F.knock(f.combat, man, "horse")
        f.go(0.8)
        assert len([t for t in f.combat.targets() if t[0] == man.number]) == len(F.BALLS)
        eye = (man.place[0] + 100.0, man.place[1] - 600.0, man.place[2] + 150.0)
        shot = C.SHOTS["pistol_single_action"]

        yaw = math.radians(man.entity.rotation[1])

        def aim(back, high):
            """At a place so far behind his feet and so high."""
            d = [p - e for p, e in zip((man.place[0] - back * math.cos(yaw), man.place[1] - back * math.sin(yaw), man.place[2] + high), eye)]
            size = math.hypot(*d)
            return f.combat.trace(eye, tuple(v / size for v in d), shot, f.combat.targets(shot))[0]
        assert aim(0.0, 130.0) is None, "over him, where he stood"
        assert aim(75.0, 20.0).head is False and aim(160.0, 18.0).head is True
        assert f.combat.strike(man.number, 5.0) and f.combat.strike(man.number, 1e6)
        rows = shown(f, 3)
        assert {c for c, _, _ in rows} == {FALL} and rows[-1][1] > 0.99 and solid.lies_dead(man.entity)
        assert not F.knock(f.combat, man, "horse"), "no dead man falls"
        f = fight("horse")
        F.knock(f.combat, f.men[0], "horse")
        f.go(3.0)
        f.combat.strike(f.men[0].number, 1e6)            # half on his feet
        f.go(3.0)
        assert solid.lies_dead(f.men[0].entity)


def test_dynamite_and_the_horse():
    with at_ease():
        f = fight("horse,blast", ("bandit_pistol_t2", 1200, 0, 180), ("bandit_pistol_t2", 1550, 0, 180), ("bandit_pistol_t2", 2600, 0, 180),
                  ("bandit_pistol_t2", 1700, 0, 180))
        t = throwing.Throwing(f.world, f.combat)
        key = next(k for k, row in throwing.THROWN.items() if row.blast)
        spot = f.men[0].place[0] + 20.0, f.men[0].place[1], f.men[0].place[2] + 10.0
        t._explode(key, throwing.THROWN[key], spot, None)
        assert f.combat.dead == {f.men[0].number}, "with their own health: beside it he is dead"
        assert set(f.combat.floored.down) == {f.men[1].number}, "3.3 m away he lives and lies, 4.8 m away he is only hurt"
        assert 0 < f.men[1].health < f.men[3].health and f.men[2].health is None
        rider = SimpleNamespace(server=None, world=f.world)
        trampling.Trampling._down(rider, f.men[2], (1.0, 0.0, 0.0), f.combat)
        assert f.men[2].number in f.combat.floored.down
        f = fight("blast")
        trampling.Trampling._down(rider, f.men[0], (1.0, 0.0, 0.0), f.combat)
        assert not f.combat.floored.down and f.men[0].entity.stance._plays[0] != FALL, "without its word: the hard flinch"
        os.environ[trampling.CLIPS] = "1"
        try:
            f = fight("horse")
            trampling.Trampling._down(rider, f.men[0], (1.0, 0.0, 0.0), f.combat)
            assert not f.combat.floored.down, "ALTA_TRAMPLING_CLIPS=1 keeps its meaning"
        finally:
            del os.environ[trampling.CLIPS]


def test_heavy_limbs():
    was = F._mods
    with at_ease():
        try:
            for mods, pull, falls in (((F.LIMBS,), 1.0, True), ((F.LIMBS,), 0.6, False), ((), 1.0, False)):
                f = fight("limbs", ("bandit_pistol_t2", 900, 0, 180))
                f.men[0].health = 5_000.0
                F._mods = lambda key, mods=mods: mods
                f.combat.anim.pull = pull
                dx, dy = f.men[0].place[0] - f.me[0], f.men[0].place[1] - f.me[1]
                eye = f.combat.eye()
                far = math.hypot(dx, dy)
                pitch = math.degrees(math.atan2(f.men[0].place[2] + 100.0 - eye[2] + 7.0, far))
                f.combat.pitch, f.combat.yaw = pitch, math.degrees(math.atan2(dy, dx))
                f.combat.fire(F.BOW, aiming=True)
                f.world.step(0.3)
                assert f.men[0].health < 5_000.0, "the arrow hit"
                assert bool(f.combat.floored.down) is falls, (mods, pull)
        finally:
            F._mods = was
    os.environ[F.SWITCH] = "horse"
    assert "not counted here: the push" in weapon_mods.effect_text(F.LIMBS)
    os.environ[F.SWITCH] = "limbs"
    assert "the push" not in weapon_mods.effect_text(F.LIMBS)


def test_a_join_finds_him_on_his_feet():
    with at_ease():
        f = fight("horse")
        F.knock(f.combat, f.men[0], "horse")
        F.join(f.combat)
        stance = f.men[0].entity.stance
        assert not f.combat.floored.down and stance._plays is None and stance.stroll is None


def test_off_nothing_is_hung():
    def track(words):
        f = fight(words)
        assert hasattr(f.combat, "floored") == (words == "1")
        assert words == "1" or not any("floored" in getattr(getattr(f.combat, n), "names", list)() for n in ("_play", "targets", "_fire", "strike"))
        f.go(3)
        assert F.knock(f.combat, f.men[0], "horse") == (words == "1")
        F.blast(f.combat, f.men[0].place)
        f.go(6)
        return f.track[f.men[0].number]
    with at_ease():
        assert track("") == track("0") == track("clips") != track("1")


if __name__ == "__main__":
    try:
        run(globals())
    finally:
        os.environ.pop(F.SWITCH, None)
