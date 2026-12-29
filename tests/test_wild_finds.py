"""More small scenes with loot in the wild (ds/world/wild_finds.py), with the whole server and the settings of run_everything.bat.
Standalone: python tests/test_wild_finds.py"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import camp_chests as C, encounters as E, events, loot, wild_finds as F  # noqa: E402
from tests.test_camp_chests import MID, one  # noqa: E402
from tests.test_camps import LAND, camps, go, started  # noqa: E402

os.environ.pop(F.SWITCH, None)


def test_off_is_the_same_object():
    rows = C.layouts()["overturned wagon"]
    assert F.words() == () and F.kinds() == {} and F.more("overturned wagon", rows) is rows and F.more("makeshift shelter", None) is None
    os.environ["ALTA_CAMP_CHESTS"] = "stands"
    try:
        plain = [C.choose(name, random.Random(n), lambda box: tuple(box["at"])) for name in C.layouts() for n in range(40)]
        os.environ[F.SWITCH] = "shelter,nonsense"
        assert F.words() == ("shelter",)
        assert plain == [C.choose(name, random.Random(n), lambda box: tuple(box["at"])) for name in C.layouts() for n in range(40)]
        os.environ[F.SWITCH] = "1"
        assert F.words() == F.WORDS and "kaboom" not in F.words(), "1 means what it meant"
        os.environ[F.SWITCH] = "1,kaboom"
        assert F.words() == (*F.WORDS, "kaboom")
        rows = F.more("overturned wagon", C.layouts()["overturned wagon"])
        kaboom = rows[-1]
        assert kaboom["layout"] == "OverturnedWagon_Kaboom" and not any("barrel" in box["kind"].lower() for box in kaboom["boxes"])
        dice = [C.choose("overturned wagon", random.Random(n), lambda box: tuple(box["at"])) for n in range(200)]
        assert any(row["at"] == kaboom["boxes"][0]["at"] for one_ in dice for row in one_)
        for word, (name, layouts) in F.LAYOUTS.items():
            for layout in layouts:
                assert all(box["kind"] == "generic" or box["kind"] in {**loot.boxes(), **loot.stations()} for box in layout["boxes"]), word
    finally:
        os.environ.pop(F.SWITCH, None)
        del os.environ["ALTA_CAMP_CHESTS"]


def test_each_scene_and_its_boxes():
    with started(ALTA_BANDITS="0", ALTA_FINDS="1") as g:
        w, c = g.server.world, camps(g)
        kinds = C.kinds(c.land, E.CAMPS, *MID)
        assert {"makeshift shelter", "haystacks"} <= set(kinds) and kinds["makeshift shelter"] == (2, 3)
        for name, least, most in (("makeshift shelter", 1, 2), ("haystacks", 1, 6), ("overturned wagon", 1, 7)):
            camp = one(g, name)
            boxes = [w.things[n] for n in camp.boxes]
            assert camp.name == name and least <= len(boxes) <= most and len(camp.men) == 2, (name, len(boxes))
            assert all(abs(t.place[2] - LAND(*t.place[:2])) < 12.0 for t in boxes)
            box, told = g.server.loot.boxes[camp.boxes[0]], []
            events.listen(lambda what, facts: told.append(facts), "loot")
            g.server.loot.open(camp.boxes[0])
            g.play(seconds=6.0)
            assert box.holds is not None and told, name      # money goes into the purse, the rest into the backpack
            numbers = [*camp.men, *camp.boxes]
            go(g, (MID[0] - 60_000), MID[1], 3.0)
            assert not any(n in w.things for n in numbers)
            c.quiet_until = 0.0
        assert not g.faults.lines or all("[PARTY]" in line for line in g.faults.lines), g.faults.lines


def test_the_wreck_on_the_shore():
    with started(ALTA_BANDITS="0", ALTA_FINDS="debris", ALTA_ZONE_CAMPS="1") as g:
        shore = g.server.world.shore_chests
        found = {}
        for i in range(-16, 0):
            for j in range(-8, 1):
                place = shore._find(i, j)
                if place is not None:
                    found[place.key] = len(shore.filled(place))
        assert found and max(found.values()) <= 3
        wrecks = F.LAYOUTS["debris"][1][0]["boxes"]
        rows = [C.choose("beach", random.Random(n), lambda box: tuple(box["at"])) for n in range(200)]
        assert any(any(row["at"] == wrecks[0]["at"] for row in one_) for one_ in rows) and "beach" not in F.kinds()


if __name__ == "__main__":
    want = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not want or name in want):
            test()
            print("ok", name, flush=True)
