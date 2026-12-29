"""ds/world/place_walls.py: bandits outside a wreck, and no shot through its walls or a house's (bug 1 of 26 December 2026)."""
import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import bandits, hideouts, hooks, outposts, place_walls as W, settlement_ground, townsfolk, true_walls      # noqa: E402
from tests.support import env, run                                                                          # noqa: E402

true_walls.FILE = Path("no such file.bin")                # the guesses are tried here; with the real walls nobody asks for them (test_true_walls.py)
ON = dict(ALTA_PLACE_WALLS="1", ALTA_HIDEOUTS="1", ALTA_TOWNSFOLK="1", ALTA_OUTPOSTS="1", ALTA_GROUND_SPOTS="1", ALTA_BANDITS="1",
          ALTA_BANDITS_FIGHT="1", ALTA_TRUE_GROUND="1")
ORIGIN, TURN = (-292292.7, -92759.7), -57.0              # the wreck of the bug note


def at(x, y, z=300.0):
    c, s = math.cos(math.radians(TURN)), math.sin(math.radians(TURN))
    return ORIGIN[0] + x * c - y * s, ORIGIN[1] + x * s + y * c, z


def wrecks():
    from types import SimpleNamespace as N
    rows = outposts.table()["points"]
    return [N(kind=k, key=f"{k}@{int(x)},{int(y)}/0", name=k, at=(x, y, z), yaw=yaw, source="read", what="town", tier=1, reach=0.0)
            for k in ("ShipwreckA", "ShipwreckB", "ShipwreckC") for x, y, z, yaw, *_ in rows.get(k, ())]


def test_where_they_stand():
    places, moved = wrecks(), 0
    assert places
    for place in places:
        with env(**{**ON, "ALTA_PLACE_WALLS": "0"}):
            before = [p for p in townsfolk.posts_of(place) if p.what == "guard"]
        with env(**ON):
            now, land = [p for p in townsfolk.posts_of(place) if p.what == "guard"], settlement_ground.ground()
            assert len(now) == hideouts.many(place) == len(before), (place.key, len(now), len(before))
            assert now[0].at == before[0].at, "the game's own spot is kept"
            out = [p for p in now[1:] if math.dist(p.at[:2], place.at[:2]) >= W.RING[0] - 1]
            moved += len(out)
            for p in out:
                assert land.usable(*p.at[:2]), "he can walk there"
                assert all(math.dist(p.at[:2], q.at[:2]) >= 250 for q in now if q is not p)
    print(f"  {len(places)} wrecks: {moved} men stand outside now")
    assert moved >= len(places) / 2


def test_the_wreck_stops_them():
    with env(**ON):
        assert W.between(at(-700, 700), at(2200, 700)), "right through it"
        assert not W.between(at(-700, 700), at(-900, 3000)), "past it"
        assert W.between((-290433, -93003, 310 + 160), (-291800, -91700, 110)), "the man on the shelf, the player 19 m off outside"
        assert not W.between(at(1000, 1000, 400), at(1300, 1200, 420)), "both in it, near"
        assert W.between(at(1000, 1000, 20), at(1300, 1200, 420)), "both in it, on another floor"
        assert not W.between(at(90, -164, 160), at(-300, -1500, 160)), "he stands at its edge and the player before it"


def test_a_known_house():
    with env(**ON):
        land = settlement_ground.ground()
        x, y, z, yaw, *_ = outposts.table()["points"]["Boomtown"][0]
        kind = settlement_ground.kind("Boomtown")
        n = kind.cells
        rows = [(i, j) for i in range(n) for j in range(kind.rows) if kind.built[j * n + i]]
        i, j = max(rows, key=lambda p: sum(abs(p[0] - q[0]) <= 4 and abs(p[1] - q[1]) <= 4 for q in rows))
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        spot = lambda a, b: (x + a * c - b * s, y + a * s + b * c)
        lx, ly = (i + .5 - n / 2) * 100, (j + .5 - kind.rows / 2) * 100
        deep = (*spot(lx, ly), land.at(*spot(lx, ly)) + 100)
        far = (*spot(lx + 6000, ly), land.at(*spot(lx + 6000, ly)) + 100)
        assert W.between(far, deep) and W.between(deep, far), "from outside into the middle of a house"
        near = (*spot(lx + 100, ly), deep[2])
        assert not W.between(near, deep), "both in it"


def test_the_hooks():
    hit = SimpleNamespace(after=0.1)
    combat = SimpleNamespace(trace=lambda *a: (hit, None), bandits=SimpleNamespace(sees=lambda mind, feet: True))
    old = combat.trace, combat.bandits.sees
    with env(ALTA_PLACE_WALLS="0"):
        W.hook(combat)
        assert (combat.trace, combat.bandits.sees) == old and not isinstance(combat.trace, hooks.Hooks), "off: nothing is hung"
    with env(**ON):
        W.hook(combat)
        man = SimpleNamespace(eye=lambda: at(2200, 700, 460))
        feet, past = at(-700, 700), at(2200, 3000)
        assert not combat.bandits.sees(man, feet) and combat.bandits.sees(man, past)
        assert combat.trace(man.eye(), (1, 0, 0), None, [(0, feet, ())])[0] is None
        assert combat.trace(man.eye(), (1, 0, 0), None, [(0, past, ())])[0] is hit
        assert combat.trace(at(2200, 700), (1, 0, 0), None, [(108, feet, ())])[0] is hit, "the player's own shot is left alone"
        assert bandits.EYE


if __name__ == "__main__":
    run(globals())
