"""ALTA_COVER (ds/world/cover.py): trunks, rocks and houses stop shots; ALTA_HEAD_FAIR (combat.py): the head of an animal counts for
a shot at the head. Offline, with made-up trees. Standalone: python tests/test_cover.py [part of a name]"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.world import combat as C, cover, foliage, settlement_ground, tracer  # noqa: E402

FILE = Path(tempfile.mkdtemp()) / "places.json"
FILE.write_text(json.dumps({
    "version": 1, "seed": 622, "areas": [[0, 0, 9000.0, 7, "made up"]],
    "meshes": {"cottonwood_med_02": {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_Cottonwood", "extent": [590.5, 589.8, 923.2]},
               "rock_a": {"kind": "rock", "recipe": "DCR_ResourceNode_Stone", "extent": [200.0, 200.0, 200.0]}},
    "places": {"cottonwood_med_02": [[1000.0, 0.0, 0.0, 1.0]], "rock_a": [[1000.0, 2000.0, 0.0, 1.0]]}}), encoding="utf-8")
SHOT = C.Shot(50.0, 40000.0, 1000.0, 5000.0)
EYE = (0.0, 0.0, 160.0)


class Bare(C.Combat):
    def __init__(self):
        self.world = type("W", (), {"player": None, "things": {}})()
        self.ground, self.bandits = (lambda x, y: 0.0), None
        from ds.world import hooks
        hooks.on(self, "fire"), hooks.on(self, "strike")
        cover.hook(self)


def shoot(c, frm, to, targets=None):
    way = [b - a for a, b in zip(frm, to)]
    size = math.sqrt(sum(v * v for v in way))
    return c.trace(frm, tuple(v / size for v in way), SHOT, targets or [(0, (to[0], to[1], 0.0), (C.HEAD, C.BODY))])[0]


def setup(word):
    os.environ["ALTA_COVER"] = word
    foliage.FILE = FILE
    settlement_ground.ground = lambda land=None: None
    return Bare()


def test_a_trunk_stops_a_shot_and_beside_it_goes_by():
    c = setup("1")
    assert shoot(c, EYE, (3000.0, 0.0, 110.0)) is None and c.cover.last[1] == "trees"
    assert 0.02 < c.cover.last[0] < 0.026, "it ends at the bark"
    assert shoot(c, (0.0, 300.0, 160.0), (3000.0, 300.0, 110.0)) is not None
    assert shoot(c, EYE, (900.0, 0.0, 110.0)) is not None, "in front of the tree"
    assert shoot(setup(""), EYE, (3000.0, 0.0, 110.0)) is not None, "off: as before"
    assert shoot(setup("rocks"), EYE, (3000.0, 0.0, 110.0)) is not None


def test_a_felled_one_is_no_cover():
    from ds.world.gathering import Site
    c = setup("1")
    c.gather = type("G", (), {"sites": {}, "timber": None})()
    key = ("tree", "cottonwood_med_02@1000,0,0", 0)
    c.gather.sites[key] = Site("tree", [["tree", 9, []], ["trunk", 9, []]])
    assert shoot(c, EYE, (3000.0, 0.0, 110.0)) is None, "begun, but it stands"
    c.gather.sites[key].steps.pop(0)
    assert shoot(c, EYE, (3000.0, 0.0, 110.0)) is not None


def test_who_sees_whom():
    c = setup("1")
    mind = type("M", (), {"eye": lambda self: (0.0, self.y, 100.0)})()
    saw = lambda y, z=0.0: c.cover.sees(lambda m, f: True, mind, (3000.0, y, z - cover_eye()))
    cover_eye = lambda: 60.0
    mind.y = 2000.0
    assert not saw(2000.0), "a rock hides him"
    mind.y = 0.0
    assert saw(0.0), "a trunk does not"
    assert not c.cover.sees(lambda m, f: False, mind, (3000.0, 0.0, 0.0))


def test_a_house_in_between():
    c = setup("1")

    class Kind:
        def free(self, x, y):
            return not (1000.0 <= x <= 1800.0 and abs(y) < 500.0)
    land = type("L", (), {"_inside": lambda self, x, y: (Kind(), x, y, 0.0), "at": lambda self, x, y: 0.0})()
    settlement_ground.ground = lambda land_=None: land
    assert shoot(c, (0.0, 200.0, 160.0), (3000.0, 200.0, 110.0)) is None and c.cover.last[1] == "houses"
    assert shoot(c, (0.0, 200.0, 160.0), (1500.0, 200.0, 110.0)) is not None, "he stands in the house"
    assert shoot(c, (1500.0, 200.0, 160.0), (3000.0, 200.0, 110.0)) is not None, "from the house"
    assert shoot(c, (900.0, 200.0, 160.0), (3000.0, 200.0, 110.0)) is not None, "right beside its wall: a window, a door"
    assert shoot(c, (0.0, 700.0, 160.0), (3000.0, 700.0, 110.0)) is not None, "past it"


def test_where_a_shot_is_shown_to_end():
    c = setup("1")
    c.pitch = c.yaw = 0.0
    c.eye, c.targets = lambda: EYE, lambda shot=None: []
    tracer.own_shot.muzzle = lambda combat: EYE
    way = tracer.flight(c, SHOT)
    assert way.cover[0] == "trees" and way.hit is None and 900 < way.at(way.seconds)[0] < 1000
    assert tracer.chips(way.cover) == 11362 and tracer.chips(None) is None and tracer.chips(("rocks", None)) == 2896
    os.environ["ALTA_COVER"] = ""
    assert tracer.flight(c, SHOT).cover is None


def boar(yaw):
    """The balls of a boar at (2000, 0, 0) that looks this way, as _animal_balls makes them."""
    from ds.world import animals
    shape = animals.body_shape(animals.table()["creatures"]["boar_tier1"])
    a = math.radians(yaw)
    return [(7, (2000.0 + ahead * math.cos(a), ahead * math.sin(a), 0.0),
             ((low, high, r), None) if head else (None, (low, high, r)), (0.0, 0.0, 0.0)) for head, ahead, low, high, r in shape]


def test_the_head_only_for_a_shot_at_the_head():
    c = setup("")
    facing_him, aside = boar(180.0), boar(90.0)
    at = lambda z, y=0.0: (1940.0, y, z)
    os.environ["ALTA_HEAD_FAIR"] = "0"
    assert shoot(c, EYE, at(74.0), facing_him).head, "before: the head is in front"
    os.environ["ALTA_HEAD_FAIR"] = "1"
    assert not shoot(c, EYE, at(74.0), facing_him).head, "between the two, nearer the middle of the trunk"
    assert not shoot(c, EYE, at(62.0), facing_him).head
    assert shoot(c, EYE, at(84.0), facing_him).head and shoot(c, EYE, at(90.0), facing_him).head
    assert shoot(c, EYE, (2000.0, 66.0, 84.0), aside).head, "from the side, at the head"
    assert not shoot(c, EYE, (2000.0, 0.0, 64.0), aside).head
    person = [(7, (2000.0, 0.0, 0.0), (C.HEAD, C.BODY))]
    assert shoot(c, EYE, (2000.0, 0.0, sum(C.HEAD[:2]) / 2), person).head, "a person is as before"


if __name__ == "__main__":
    part = (sys.argv[1:] or [""])[0]
    for name, test in list(globals().items()):
        if name.startswith("test_") and part in name:
            test()
            print("ok", name)
    print("ALL OK")
