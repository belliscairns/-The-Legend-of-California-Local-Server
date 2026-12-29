"""Floors from the known spots of a settlement (ds/world/settlement_floors.py, ALTA_GROUND_SPOTS). Offline.
`python tests/test_settlement_floors.py [part of a name]`"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import settlement_floors as F, settlement_ground as G  # noqa: E402
from tests.support import env, run  # noqa: E402

NONE = ["ConstructionHouseA", "CottageA", "Discovery_GangSafehouse", "OilWell", "PrimitiveCaveCamp", "PrimitiveLandingA", "ShipwreckA",
        "ShipwreckB", "ShipwreckC"]


class Land:
    """Wild land at 5000, everywhere usable."""

    def at(self, x, y):
        return 5000.0

    def usable(self, x, y):
        return True


def test_which_kinds():
    good, none = F.missing()
    assert len(good) == 24 and sorted(none) == NONE, (good, none)
    yards = [n for n in good if any(F.fitted(F.spots(n)).free(x, y) for x, y, _z, _w in F.spots(n))]
    print(f"{len(good)} kinds have a floor, {len(yards)} of them open ground: {', '.join(yards)}")


def test_the_rule_on_the_known_kinds():
    """Where the game's own picture says "free, and all of it the settlement's", the floors have its height."""
    off = []
    for name in G.kinds():
        real, made = G.kind(name), F.fitted(F.spots(name))
        for x, y, _z, _w in (r for floor in made.floors for r in floor) if made else ():
            for dx, dy in ((0, 0), (150, 0), (-150, 0), (0, 150), (0, -150)):
                p = x + dx, y + dy
                if made.free(*p) and real.free(*p) and real.share(*p) > 0.98:
                    off.append(abs(made.at(*p) - real.at(*p)))
    good = sum(e <= 50.0 for e in off) / len(off)
    print(f"{len(off)} spots, {100 * good:.0f}% within 50 of the game's ground, the middle one {sorted(off)[len(off) // 2]:.0f} off")
    assert len(off) > 200 and good >= 0.9


def test_a_farmhouse_in_the_land():
    with env(ALTA_GROUND_SPOTS="1"):
        ground = G.Ground(Land(), {"Farmhouse": [[10_000.0, 20_000.0, 700.0, 90.0]]})
        turned = lambda x, y: (10_000.0 - y, 20_000.0 + x)
        fire, storey, nowhere = turned(-1058.2, 1450.7), turned(14.8, 63.0), turned(1900.0, -1900.0)
        assert abs(ground.at(*fire) - 800.0) < 1.0 and ground.usable(*fire) and abs(ground.bullet(*fire) - 800.0) < 1.0
        assert ground.at(*storey) != 5000.0 and not ground.usable(*storey) and ground.bullet(*storey) is None
        assert ground.at(*nowhere) == 5000.0 and not ground.usable(*nowhere) and ground.bullet(*nowhere) is None
        rim = [x for x in range(0, 400, 25) if ground.usable(fire[0] + x, fire[1])]
        assert max(rim) <= F.REACH, "nobody walks off the known floor"


def test_off_is_as_before():
    with env(ALTA_GROUND_SPOTS="0"):
        assert G.kind("Farmhouse") is None and F.kind("Farmhouse") is None
        ground = G.Ground(Land(), {"Farmhouse": [[0.0, 0.0, 700.0, 0.0]]})
        assert ground.at(-1058.2, 1450.7) == 5000.0 and not ground.usable(-1058.2, 1450.7) and ground.bullet(-1058.2, 1450.7) is None
    known = next(iter(G.kinds()))
    with env(ALTA_GROUND_SPOTS="1"):
        assert isinstance(G.kind(known), G.Kind), "a picture of the game's own is never replaced"
        assert G.kind("no such kind") is None


if __name__ == "__main__":
    run(globals())
