"""Animals stand on the ground, alive and dead (ds/world/footing.py). It measures how far hind and front feet are from the ground.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_footing.py"""
import contextlib
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import animals as A, footing as F, producer as P  # noqa: E402
from ds.world.terrain import land  # noqa: E402


@contextlib.contextmanager
def switches(**env):
    old = {k: os.environ.get(k) for k in env}
    os.environ.update({k: v for k, v in env.items() if v is not None})
    for k in [k for k, v in env.items() if v is None]:
        os.environ.pop(k, None)
    try:
        yield
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


ON = {"ALTA_ANIMALS": "wander", "ALTA_ANIMAL_GROUND": "1"}


class Slope:
    """Endless ground that rises this much ahead (x) and to the right (y)."""
    def __init__(self, x=0.0, y=0.0):
        self.x, self.y = x, y

    def __call__(self, x, y):
        return 500.0 + self.x * x + self.y * y

    def distance(self, x, y):
        return 0.0


def kinds():
    """One creature of every animation graph that has a body here."""
    out = {}
    for key, c in A.table()["creatures"].items():
        if A.body_of(c) and "Biped" not in str(c.get("graph")) and "idle" in A.gait_of(c):
            out.setdefault(c.get("graph") or "horse", (key, c))
    return sorted(out.values(), key=lambda kc: kc[0])


def mover_of(c, ground, home=(0.0, 0.0), yaw=0.0, roam=False, size=None):
    return A.Animal((*home, ground(*home)), yaw, A.gait_of(c), 5, 1, roam, ground, c, size or float(c.get("scale") or 1.0))


def sent(mover, frame):
    """(place, rotation) as the game gets them: read back from the message."""
    e = mover.__dict__.setdefault("told_as", P.Entity(9360, "x"))       # one and the same in every message
    out = mover.movement(e, frame, None, True)
    assert out.num_bits > 100
    return e.position, e.rotation


def gaps(mover, ground, place, turn):
    """How far (hind feet, front feet) are above the ground."""
    ahead, _, _ = F.axes(turn)
    return [place[2] + d * ahead[2] - ground(place[0] + d * ahead[0], place[1] + d * ahead[1]) for d in F._feet(mover)]


def test_every_kind_stands_on_a_slope_with_all_feet():
    for rise in (0.0, 0.27, -0.27, 0.57):                     # 0, 15 and 30 degrees
        for key, c in kinds():
            for yaw in (0.0, 60.0, 180.0, -100.0):
                ground = Slope(rise, 0.1)
                m = mover_of(c, ground, yaw=yaw)
                with switches(**ON):
                    place, turn = sent(m, 10)
                worst = max(map(abs, gaps(m, ground, place, turn)))
                assert worst < 1.0, (key, rise, yaw, worst)
                with switches(**dict(ON, ALTA_ANIMAL_GROUND=None)):
                    m = mover_of(c, ground, yaw=yaw)
                    place, turn = sent(m, 10)
                    assert turn == (0.0, yaw, 0.0)            # off: as it was


def test_it_leans_the_right_way():
    _, doe = next(k for k in kinds() if "Deer" in k[1]["graph"])
    with switches(**ON):
        assert sent(mover_of(doe, Slope(0.27)), 10)[1][0] > 10.0                  # uphill: its nose is up
        assert sent(mover_of(doe, Slope(-0.27)), 10)[1][0] < -10.0
        roll = sent(mover_of(doe, Slope(0.0, 0.27)), 10)[1][2]                    # the ground rises to its right
    assert F.axes((0.0, 0.0, roll))[1][2] > 0.1                                   # and so does its right side


def ledge(ground, x, y):
    """Within the length of its body the ground rises by more than a metre on a metre: the 8 m map knows no such steps (MEASURED 29 December
    2026: one deer of 40 meets one, 2.2 m up over 1.6 m, and goes up it by 50 units in one message)."""
    here = ground.at(x, y)
    return any(abs(ground.at(x + a, y + b) - here) > 100.0 for a, b in ((100, 0), (-100, 0), (0, 100), (0, -100)))


def test_on_the_real_land_walking_and_running():
    for word in ("0", "1"):                                   # the 8 m map and the ground to the metre (terrain.FineTerrain)
        with switches(ALTA_FINE_GROUND=word):
            ground = land()
        walks_and_runs(ground, word)


def walks_and_runs(ground, word):
    if ground is None:
        return print("  (no height map here)")
    rng, before, now, jumps = random.Random(3), [], [], []
    _, doe = next(k for k in kinds() if "Deer" in k[1]["graph"])
    n = ledges = 0
    while n < 40:
        x, y = rng.uniform(-500_000, 500_000), rng.uniform(-500_000, 500_000)
        if not ground.usable(x, y) or not 8 < ground.slope(x, y) < 28:
            continue
        n += 1
        truth = lambda a, b: F.fine(ground, a, b)             # noqa: E731
        with switches(**ON):
            m = mover_of(doe, ground, (x, y), 0.0, roam=True)
            if n % 2:
                m.run(200, m.plan_run(200, rng.uniform(-180, 180), 3000.0))
            last = None
            for frame in range(5, 1500, 2):
                place, turn = sent(m, frame)
                if max(ground.slope(place[0] + a, place[1] + b) or 90 for a in (-400, 400) for b in (-400, 400)) > 33:
                    last = None                               # this test's run leads over a cliff; prey.py lets none run there
                    continue
                if word == "1" and ledge(ground, *place[:2]):
                    last, ledges = None, ledges + 1           # it climbs it as the ground is; prey.py goes by the 8 m cells and does not see it
                    continue
                now.append(max(map(abs, gaps(m, truth, place, turn))))
                before.append(max(abs(ground(place[0], place[1]) - truth(place[0] + d * math.cos(math.radians(turn[1])),
                                                                         place[1] + d * math.sin(math.radians(turn[1])))) for d in F._feet(m)))
                if last:
                    jumps.append(abs(place[2] - last[2]) - math.dist(place[:2], last[:2]))
                last = place
    now.sort(), before.sort()
    pick = lambda v, q: round(v[int(q * len(v))], 1)          # noqa: E731
    print(f"  ALTA_FINE_GROUND={word}: {len(now)} messages, {ledges} on a ledge of the ground itself")
    print(f"  feet off the ground, half / nine of ten / worst: level {pick(before, .5)} / {pick(before, .9)} / {before[-1]:.0f}, "
          f"with the slope {pick(now, .5)} / {pick(now, .9)} / {now[-1]:.1f}")
    assert pick(now, .9) < 1.0 < pick(before, .5)
    assert ledges < len(now) / 100
    assert max(jumps) < 3.0                                   # it does not hop from one message to the next


def test_every_kind_lies_on_its_side_when_dead():
    ground = Slope(0.2, -0.3)
    up = F._unit((-0.2, 0.3, 1.0))
    with switches(**ON):
        for key, c in kinds():
            if "Temp" in str(c.get("graph")) or "Poses" in str(c.get("graph")):
                continue
            m = mover_of(c, ground, yaw=30.0)
            assert m.die(100), key                            # none that can be skinned is taken away at once any more
            place, turn = sent(m, 400)
            ahead, right, over = F.axes(turn)
            slope = sum(a * b for a, b in zip(ahead, up))
            assert abs(slope) < 0.02, (key, slope)            # it lies along the ground
            if m.tips and m.tips["tip"]:
                assert sum(a * b for a, b in zip(right, up)) < -0.99, key          # its right side is under it
                high = sum((a - b) * n for a, b, n in zip(place, (place[0], place[1], ground(*place[:2])), up))
                assert abs(high - m.tips["lift"] * m.size) < 1.5, (key, high)      # by its own thickness above the ground
            else:
                assert sum(a * b for a, b in zip(over, up)) > 0.99, key
            assert sent(m, 900) == (place, turn)              # and stays there
            assert m.at(150)[2]["clip"]


def test_it_falls_and_does_not_flip():
    _, wolf = next(k for k in kinds() if k[1]["graph"].endswith("Quadruped_Wolf"))
    with switches(**ON):
        m = mover_of(wolf, Slope(0.1))
        before = sent(m, 99)[1]
        m.die(100)
        rolls = [sent(m, f)[1][2] for f in range(100, 145, 5)]
    assert abs(rolls[0] - before[2]) < 1.0 and all(b >= a - 1e-6 for a, b in zip(rolls, rolls[1:])) and abs(rolls[-1] - 90.0) < 6.0, rolls


def test_a_told_height_counts_where_a_settlement_was_built():
    _, horse = next(k for k in kinds() if A.body_of(k[1]) == "horse")
    flat = Slope()
    with switches(**ON):
        m = A.Animal((0.0, 0.0, 580.0), 0.0, A.gait_of(horse), 1, 1, False, flat, horse, 1.0)
        e = P.Entity(9361, "x")
        m.movement(e, 5)
        assert abs(e.position[2] - 580.0) < 0.1               # the ground is 80 higher than the map says
        e.position = (3000.0, 0.0, 420.0)                     # it is put somewhere else (move_thing)
        m.movement(e, 6)
        assert abs(e.position[2] - 420.0) < 0.1
        assert abs(F.level(m, 6000.0, 0.0) - 500.0) < 0.1     # far from there the map is right again
        assert A.Animal((0.0, 0.0, 5000.0), 0.0, A.gait_of(horse), 1, 1, False, flat, horse, 1.0).lift is None
        assert m.die(50)
    assert mover_of(horse, flat).lift is None


def test_wild_ones_stay_out_of_settlements():
    from ds.world.settled import Settled, Wilds

    class Dry(Slope):
        def usable(self, x, y):
            return True
    wilds = Wilds(Dry(), Settled([(0.0, 0.0, 3000.0)]))
    with switches(**ON):
        assert wilds.distance(0.0, 0.0) == math.inf and wilds.distance(9000.0, 0.0) == 0.0
    with switches(ALTA_ANIMAL_GROUND=None):
        assert wilds.distance(0.0, 0.0) == 0.0


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            print(name)
            test()
    print("ALL PASS")
