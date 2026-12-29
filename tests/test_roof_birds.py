"""Birds on the player's roof (ds/world/roof_birds.py). Run: PYTHONPATH=. python tests/test_roof_birds.py [part of a name]"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import birds, build_place as BP, habitat, roof_birds as RB, small_game, terrain  # noqa: E402
from ds.world.npc import FRAME_SECONDS  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_build_tools import Yard  # noqa: E402

ON = {"ALTA_ANIMALS": "wander", "ALTA_COMBAT_ANIMALS": "1", "ALTA_ANIMAL_FLEE": "1", "ALTA_ANIMAL_GROUND": "1", "ALTA_SMALL_GAME": "1", "ALTA_WILDLIFE": "1"}


class Aviary(Yard):
    def __init__(self, on="1"):
        super().__init__(**ON, ALTA_ROOF_BIRDS=on)

    def __enter__(self):
        super().__enter__()
        self.life, self.w.reports = self.w.life, 1
        assert self.life is not None
        self.mine = next((m for m in self.life.managers if isinstance(m, RB.Roofs)), None)
        self.life.managers[:] = [self.mine] if self.mine else []          # only these
        for r in list(self.life.grid):
            self.life.interest.hide_one(r)
            self.life.grid.remove(r)
        return self

    def hut(self):
        for dx in (0, 400):
            self.at("kit_piece_foundation_4m", dx, 0)
        self.at("kit_piece_roof_low_4m", 0, 0, 0.0, 400.0)
        return self.at("kit_piece_roof_low_4m", 800, -400, 180.0, 400.0)

    def wait(self, seconds):
        for _ in range(int(seconds * 5)):
            self.play(seconds=0.2)


def test_the_ridge():
    for key, run_, rise in (("kit_piece_roof_low_4m", 400, 200), ("kit_piece_roof_high_4m_half", 200, 200), ("kit_piece_roof_low_2m_half", 200, 100)):
        at, down = RB.ridge(BP.Piece(key, (0, 0, 300), 0.0))
        assert at == (run_, -(200 if "4m" in key else 100), 300 + rise) and down == (-1.0, 0.0), (key, at, down)
    at, down = RB.ridge(BP.Piece("kit_piece_roof_high_2m_half", (0, 0, 0), 0.0, flip=True))
    assert at[0] == -200 and down == (1.0, 0.0), "mirrored"
    assert RB.ridge(BP.Piece("kit_piece_wall4m", (0, 0, 0), 0.0)) is None


def test_off():
    with Aviary("") as g:
        assert g.mine is None


def test_it_comes_sees_him_and_flies():
    if terrain.land() is None:
        return print("no height map here: SKIPPED")
    with Aviary() as g:
        x, y, z = g.home
        g.go(0, 0)
        g.hut()
        g.wait(3)
        assert not g.mine.members, "nobody sees it appear"
        assert [round(p[0][2] - z) for p in g.mine.perches()] == [600, 600] and math.dist(*[p[0] for p in g.mine.perches()]) < 1, "both sides end in one ridge"
        g.go(400 - 7000, -200)
        g.wait(3)
        (one,), = [list(g.mine.members)]
        assert one.spawn.recipe in ("crow_stationary", "gull_stationary") and one in g.life.interest.numbers
        thing = g.w.things[g.life.interest.numbers[one]]
        assert math.dist(thing.place, (x + 400, y - 200, z + 600)) < 2, thing.place
        g.wait(8)
        assert list(g.mine.members) == [one] and not one.mover.flies(int(g.w.life_clock / FRAME_SECONDS)), "far away he is nobody"
        g.server.trade.yaw = 0.0
        for dx, dy in ((-1500, 0), (0, 1500), (1500, 0), (0, -1500)):    # it looks one way, he goes round the house
            if one.mover.flight is None:
                g.go(400 + dx, -200 + dy)
                g.wait(4)
        assert one.mover.flight is not None, "it has seen him"
        g.wait(2)
        assert one.mover.at(int(g.w.life_clock / FRAME_SECONDS))[0][2] > z + 700, "and flies up"
        g.wait(40)
        assert not g.mine.members and one not in g.life.interest.numbers and thing.number not in g.w.things
        g.go(400 - 7000, -200)
        g.wait(5)
        assert not g.mine.members, "the next one after 300 s"
        g.mine._rests = 0.0
        g.wait(2)
        assert len(g.mine.members) == 1
        assert not g.faults.lines, g.faults.lines


def test_its_roof_goes_and_it_is_shot():
    if terrain.land() is None:
        return print("no height map here: SKIPPED")
    with Aviary() as g:
        g.hut()
        g.go(400 - 7000, -200)
        g.wait(2)
        one, = g.mine.members
        mover, frame = one.mover, int(g.w.life_clock / FRAME_SECONDS)
        # shot where it sits: it falls beside the house, and never through the roof on its way
        other = RB.RoofBird(mover.perch, 0.0, mover.gait, 1, frame, mover.ground, mover.creature, mover.size)
        other.sits_on(mover.perch, mover.down, mover.edge)
        assert other.die(frame)
        last = other.pose(frame)[0]
        for f in range(frame, frame + int(4 / FRAME_SECONDS), 2):
            place = other.pose(f)[0]
            down = math.dist(place[:2], mover.perch[:2])
            assert down >= 395 or place[2] >= mover.perch[2] - down / 2 - 2, (down, place)
            assert math.dist(place, last) < 60, (place, last)
            last = place
        assert 420 < math.dist(last[:2], mover.perch[:2]) < 700 and abs(last[2] - mover.ground(*last[:2])) < 60, (last, mover.ground(*last[:2]))
        for n in [n for n, k in g.up.items() if "roof" in k]:
            g.placing.take(n)
        g.wait(3)
        assert mover.flight is not None, "it does not sit in the air"


def test_a_house_by_its_plan():
    with Aviary() as g:
        g.at("building_house_cabin", 600, 0)
        found = RB.perches(g.b)
        plan = [r for r in RB.drawn(g.b) if RB.ridge(r)]
        assert bool(found) == bool(plan)
        print(len(plan), "roof pieces of the cabin are drawn,", len(found), "perches")


if __name__ == "__main__":
    run(globals())
