"""Rocks stand in the way (ds/world/cover.py, animal_ways.Ways.clear, foliage.GRANITE). The owner's note 71 of 28 December 2026: "animals
can run through mineable objects like rocks".
- the large granite rocks, which only data/plant_grids.json knows, stop animals and shots, and are nothing to mine
- for an animal's way a rock is its whole box, turned as the rock is; where its turn is not known, what lies in its box however it is turned
- a way that begins in a rock leads out of it, not on through it
- a rock whose scale was not read is not taken at scale 1
- a fighting bandit does not walk into a large rock; whoever stands in a rock can be hit there
Offline, with made-up places; the last tests take the real files and the switches of run_server.bat.
Standalone: python tests/test_rock_boxes.py [part of a name]"""
import json
import math
import os
import random
import re
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.world import animal_ways as W, combat as C, cover, foliage, plant_gone, settlement_ground  # noqa: E402
from tests import support  # noqa: E402

REAL = foliage.FILE, plant_gone.FILE
MED_08, LRG_01, LI_02 = "SM_granite_rocks_med_08", "SM_granite_rocks_lrg_01", "SM_LI_granite_lrg_02"
STONE = {"kind": "rock", "recipe": "DCR_ResourceNode_Stone", "guessed": False}
MESHES = {MED_08: {**STONE, "extent": [403.8, 292.2, 289.1]},                  # as the real file's table has it
          "long_rock": {**STONE, "extent": [400.0, 100.0, 100.0]}}             # made up: four times as long as wide
ROCKS = frozenset(("rocks",))


@contextmanager
def land(places=None, grids=None, more="1"):
    """The server's two files, made up: places = {mesh: [[x, y, z, scale(, turn)]]}, grids = {mesh: [[x, y, z]]}. -> foliage.Places"""
    folder = Path(tempfile.mkdtemp())
    kept = foliage.FILE, plant_gone.FILE, os.environ.get("ALTA_PLACES_MORE")
    foliage.FILE, plant_gone.FILE = folder / "places.json", folder / "grids.json"
    foliage.FILE.write_text(json.dumps({"version": 1, "seed": 622, "areas": [[0.0, 0.0, 9e6, 1, "made up"]], "meshes": MESHES,
                                        "places": places or {}}), encoding="utf-8")
    row = {"key": [1, 1, 0, 0, 1, 1], "sums": [1, 2], "bits": 1}
    plant_gone.FILE.write_text(json.dumps({"version": 1, "seed": 622, "grids": [{**row, "mesh": mesh, "at": at}
                                                                                 for mesh, at in (grids or {}).items()]}), encoding="utf-8")
    os.environ["ALTA_PLACES_MORE"] = more
    try:
        yield foliage.load()
    finally:
        foliage.FILE, plant_gone.FILE = kept[:2]
        os.environ.pop("ALTA_PLACES_MORE", None)
        if kept[2] is not None:
            os.environ["ALTA_PLACES_MORE"] = kept[2]


def ways(combat=None):
    """The animals' Ways with the word `around`, of a world without buildings."""
    return W.Ways(NS(placing=None, clock=0.0), combat or NS(), frozenset(("around",)))


def across(x, y, far=1000.0, turn=0.0):
    """A straight way of two pieces through (x, y), `far` to each side, in the direction `turn`."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return (x - far * c, y - far * s), (x, y), (x + far * c, y + far * s)


GRIDS = {LRG_01: [[10000.0, 0.0, 0.0]], LI_02: [[20000.0, 0.0, 0.0]], "SM_granite_rocks_lrg_05": [[30000.0, 0.0, 0.0]],
         "SM_granite_rocks_cluster_sml_02": [[40000.0, 0.0, 0.0]], MED_08: [[50000.0, 0.0, 0.0], [60000.0, 0.0, 0.0]]}
FILE_ROCKS = {MED_08: [[60003.0, 0.0, 0.0, 0.25]]}       # the game's own reading of the last one: its scale is known


def test_the_large_rocks_are_known_and_nothing_to_mine():
    with land(FILE_ROCKS, GRIDS) as places:
        assert places.boulders == 2 and places.counts == {"tree": 0, "rock": 2, "pick": 0}, (places.boulders, places.counts)
        big, wide = sorted((t for t in places.things if t.kind == foliage.BOULDER), key=lambda t: t.x)
        assert (big.mesh, big.scale, big.sized, big.turned) == (LRG_01, 0.7, False, False), "the least scale its spawner gives"
        assert (wide.mesh, wide.scale) == (LI_02, 0.3) and abs(big.radius - 549.9 * 0.7) < 0.01
        assert not any(t.x in (30000.0, 40000.0) for t in places.things), "lrg_05: its scale is not known; the small heap is no rock"
        assert "1 large rocks that only stand there (the nearest 5.0 m)" in places.describe(10500.0, 0.0), places.describe(10500.0, 0.0)
        for t in (big, wide):                            # gathering.py and mine.py ask for "rock": these are none
            assert places.around(t.x, t.y, 3000.0, "rock") == [] and places.along((t.x - 900.0, t.y, 100.0), (1.0, 0.0, 0.0), 2000.0, "rock") is None
            assert not t.recipe and t.key == ""
        assert sorted(t.scale for t in places.things if t.kind == "rock") == [0.25, 1.0], "the grids' own rock stays as it was for gathering"
    with land(FILE_ROCKS, GRIDS, more="") as places:
        assert places.boulders == 0 and len(places.things) == 1, "without ALTA_PLACES_MORE: the file alone, as before"
    assert set(foliage.BOULDERS) <= set(foliage.GRANITE) and all(len(row) == 3 and row[2] > 0 for row in foliage.GRANITE.values())


class Bare(C.Combat):
    """As in test_cover.py: a Combat with nothing but its cover."""

    def __init__(self):
        self.world = type("W", (), {"player": None, "things": {}})()
        self.ground, self.bandits = (lambda x, y: 0.0), None
        from ds.world import hooks
        hooks.on(self, "fire"), hooks.on(self, "strike")
        cover.hook(self)


def test_a_large_rock_stops_a_shot_and_hides_who_is_behind_it():
    kept, ground = os.environ.get("ALTA_COVER"), settlement_ground.ground
    try:
        with land(FILE_ROCKS, GRIDS):
            c = cover.Cover(NS())
            found = c.meets((8000.0, 0.0, 100.0), (12000.0, 0.0, 100.0), ROCKS)
            solid = 549.9 * 0.7 * cover.SOLID            # OURS, as for every rock: SOLID of the longer half of its box
            assert found is not None and found[1] == "rocks" and found[2].mesh == LRG_01
            assert abs(8000.0 + 4000.0 * found[0] - (10000.0 - solid)) < 0.5, "where the stone begins"
            assert c.meets((8000.0, solid + 5.0, 100.0), (12000.0, solid + 5.0, 100.0), ROCKS) is None, "beside it"
            top = (3.3 + 524.2 * cover.SOLID) * 0.7
            assert c.meets((8000.0, 0.0, top + 5.0), (12000.0, 0.0, top + 5.0), ROCKS) is None, "over it"
            assert c.meets((8000.0, 0.0, top - 5.0), (12000.0, 0.0, top - 5.0), ROCKS) is not None
            assert c.meets((8000.0, 0.0, 100.0), (12000.0, 0.0, 100.0), frozenset(("trees",))) is None
            assert c.meets((28000.0, 0.0, 50.0), (32000.0, 0.0, 50.0), ROCKS) is None and c.meets((38000.0, 0.0, 5.0), (42000.0, 0.0, 5.0), ROCKS) is None
            # the whole of it: ALTA_COVER as the owner has it, a shot of the player's and a bandit's look
            os.environ["ALTA_COVER"] = "1"
            settlement_ground.ground = lambda land_=None: None
            fight, shot = Bare(), C.Shot(50.0, 40000.0, 1000.0, 5000.0)
            behind = [(0, (12000.0, 0.0, 0.0), (C.HEAD, C.BODY))]
            assert fight.trace((8000.0, 0.0, 110.0), (1.0, 0.0, 0.0), shot, behind)[0] is None and fight.cover.last[1] == "rocks"
            assert fight.trace((8000.0, 0.0, 110.0), (1.0, 0.0, 0.0), shot, [(0, (9000.0, 0.0, 0.0), (C.HEAD, C.BODY))])[0] is not None, "in front of it"
            mind = NS(eye=lambda: (8000.0, 0.0, 100.0))
            assert not fight.cover.sees(lambda m, f: True, mind, (12000.0, 0.0, 0.0)) and fight.cover.sees(lambda m, f: True, mind, (9000.0, 0.0, 0.0))
    finally:
        settlement_ground.ground = ground
        os.environ.pop("ALTA_COVER", None) if kept is None else os.environ.__setitem__("ALTA_COVER", kept)


def test_a_rock_whose_scale_was_not_read_is_not_taken_at_scale_1():
    """4,728 of the real file's rocks are known from the grids alone. At scale 1 the one of mesh med_08 was a ball of 2.4 m round its
    middle; the game makes it 0.2 to 0.3 of the mesh (READ, its spawner; MEASURED on the 1,201 that were read)."""
    with land(FILE_ROCKS, GRIDS):
        c, w = cover.Cover(NS()), ways()
        least = 403.8 * 0.2 * cover.SOLID
        found = c.meets((49000.0, 0.0, 30.0), (51000.0, 0.0, 30.0), ROCKS)
        assert found is not None and abs(49000.0 + 2000.0 * found[0] - (50000.0 - least)) < 0.5, "it is still there"
        assert c.meets((49000.0, 150.0, 30.0), (51000.0, 150.0, 30.0), ROCKS) is None, "1.5 m beside its middle is air"
        assert c.meets((49000.0, 0.0, 120.0), (51000.0, 0.0, 120.0), ROCKS) is None, "and so is 1.2 m above its own point"
        assert w.clear(across(50000.0, 200.0)) and not w.clear(across(50000.0, 0.0))
        known = 403.8 * 0.25 * cover.SOLID               # the one beside it was read: nothing changes for it
        found = c.meets((59000.0, 0.0, 30.0), (61000.0, 0.0, 30.0), ROCKS)
        assert found is not None and abs(59000.0 + 2000.0 * found[0] - (60003.0 - known)) < 0.5
        assert len([t for t in foliage.load().things if t.kind == "rock"]) == 2, "one rock in both files is one rock"


def test_an_animal_does_not_run_through_a_large_rock():
    with land(FILE_ROCKS, GRIDS):
        w = ways()
        # Its turn is not known, so what holds an animal is the circle that lies in the box however it is turned (and ROOM beside it).
        for x, inner in ((10000.0, min(430.1 - 0.7, 549.9 - 2.7) * 0.7), (20000.0, min(1816.4 - 102.1, 1519.5 - 24.1) * 0.3)):
            assert 300.0 < inner < 450.0
            assert not w.clear(across(x, 0.0)), "through its middle"
            for turn in (0.0, 37.0, 90.0, 200.0):
                side = turn + 90.0
                at = lambda far: (x + far * math.cos(math.radians(side)), far * math.sin(math.radians(side)))
                assert not w.clear(across(*at(inner + W.ROOM - 8.0), turn=turn)), (x, turn)
                assert w.clear(across(*at(inner + W.ROOM + 8.0), turn=turn)), (x, turn)
        assert w.clear(across(30000.0, 0.0)) and w.clear(across(40000.0, 0.0)), "not known as rocks: see foliage.GRANITE"
        assert w.clear(((8000.0, 2000.0), (12000.0, 2000.0))) and ways(NS()).words == frozenset(("around",))
        off = W.Ways(NS(placing=None, clock=0.0), NS(), frozenset(("stalk",)))
        assert off.clear(across(10000.0, 0.0)), "without the word `around`: as before"


def test_a_rock_is_its_whole_box_turned_as_it_is():
    """A rock four times as long as wide. Until 28 December 2026 it was a circle of 0.6 of its longer half: 2.4 m, so its ends (out to
    4 m) were run through, and 1 m of air on each side of it was stone."""
    for turn in (0.0, 90.0, 45.0, -120.0):
        with land({"long_rock": [[0.0, 0.0, 0.0, 1.0, turn]]}):
            w = ways()
            along = lambda far, beside=0.0: (far * math.cos(math.radians(turn)) - beside * math.sin(math.radians(turn)),
                                             far * math.sin(math.radians(turn)) + beside * math.cos(math.radians(turn)))
            assert not w.clear(across(*along(350.0), far=600.0, turn=turn + 90.0)), ("across its end, 3.5 m from its middle", turn)
            assert foliage.load().things[0].turned
            assert not w.clear(across(*along(-430.0), far=600.0, turn=turn + 90.0)), ("with ROOM beside the end", turn)
            assert w.clear(across(*along(450.0), far=600.0, turn=turn + 90.0)), ("past the end", turn)
            assert w.clear(across(*along(0.0, 150.0), far=900.0, turn=turn)), ("1.5 m beside its middle, along it", turn)
            assert w.clear(across(*along(0.0, -150.0), far=900.0, turn=turn)), turn
            assert not w.clear(across(*along(0.0, 130.0), far=900.0, turn=turn)), ("that is within ROOM of its side", turn)
            assert not w.clear(across(0.0, 0.0, turn=turn)) and not w.clear(across(0.0, 0.0, turn=turn + 90.0))
            assert not w.clear((along(-390.0, 139.0), along(-420.0, 90.0))), ("a short way at its corner", turn)
            assert w.clear((along(-450.0, 160.0), along(-500.0, 90.0))), ("and one past it", turn)
            assert not w.clear((along(-390.0, 160.0), along(-460.0, 90.0))), ("and one that cuts it", turn)
    with land({"long_rock": [[0.0, 0.0, 0.0, 0.5, 90.0]]}):
        w = ways()
        assert not w.clear(across(0.0, 180.0)) and w.clear(across(0.0, 250.0)) and w.clear(across(100.0, 0.0, turn=90.0)), "half the size"
    with land({"long_rock": [[0.0, 0.0, 0.0, 1.0]]}):   # a row without its turn: only what lies in the box at any turn
        w = ways()
        assert not foliage.load().things[0].turned
        for turn in (0.0, 90.0, 45.0):
            assert not w.clear(across(0.0, 0.0, turn=turn))
            side = (math.cos(math.radians(turn + 90.0)), math.sin(math.radians(turn + 90.0)))
            assert not w.clear(across(130.0 * side[0], 130.0 * side[1], turn=turn)) and w.clear(across(150.0 * side[0], 150.0 * side[1], turn=turn))


def test_out_of_a_rock_but_not_through_it():
    """Until 28 December 2026 a way that began in a rock was not looked at: an animal in it ran on through the rest of it."""
    with land(FILE_ROCKS, GRIDS):                        # round: the large rock at 10000, 0, a circle of 3.0 m
        w = ways()
        inside = (10100.0, 0.0)
        assert w.clear((inside, (11000.0, 0.0))), "straight out"
        assert w.clear((inside, (10100.0, 1000.0))) and w.clear((inside, (10100.0, -1000.0))), "out sideways: never nearer to the middle"
        assert not w.clear((inside, (9000.0, 0.0))), "through the middle and out on the other side"
        assert not w.clear((inside, (9500.0, 1000.0))) and not w.clear((inside, (10000.0, 0.0)))
        assert w.clear(((10000.0, 0.0), (9000.0, 0.0))) and w.clear(((10000.0, 0.0), (10000.0, 900.0))), "from the very middle any way leads out"
        assert not w.clear((inside, (11000.0, 0.0), (11000.0, 600.0), (9900.0, 30.0))), "out, round and in again"
        assert w.clear(((10330.0, 0.0), (10330.0, 700.0))) and not w.clear(((10330.0, 0.0), (9000.0, 0.0))), "beside it, within ROOM"
    with land({"long_rock": [[0.0, 0.0, 0.0, 1.0, 0.0]]}):   # a box: 4 m to each end, 1 m to each side
        w = ways()
        assert w.clear(((300.0, 0.0), (1000.0, 0.0))), "out at the near end"
        assert w.clear(((300.0, 0.0), (300.0, 600.0))) and w.clear(((300.0, 0.0), (300.0, -600.0))), "out at the side"
        assert not w.clear(((300.0, 0.0), (-1000.0, 0.0))), "along the whole rock"
        assert not w.clear(((300.0, 0.0), (0.0, 600.0))), "back towards the middle"
        assert w.clear(((0.0, 120.0), (0.0, 600.0))) and w.clear(((0.0, 120.0), (600.0, 120.0))), "beside it, within ROOM: away, or along it"
        assert not w.clear(((0.0, 120.0), (0.0, -600.0))), "not across it"
        assert not w.clear(((-600.0, 0.0), (300.0, 0.0))), "and from outside not into it"
        assert not w.clear(((-390.0, 139.0), (-420.0, 90.0))), "from beside it not into its corner, though that is farther from the middle"


def test_a_bandit_keeps_out_of_a_large_rock():
    """Shots stop at the large rocks, so a man who walked into one could not be hit, and shot out of it (the review of 28 December 2026: the
    way into 1,583 of the 1,913 was open to him). His ways in a fight, where a camp's men appear and where the bunker's crew stands."""
    from ds.world import bandit_camps, bandit_fight, bunker, patrol, settled, terrain
    kept = patrol.keeps_from, settled.wilds, terrain.land
    patrol.keeps_from = lambda *a: []
    try:
        with land(FILE_ROCKS, GRIDS):
            man = bandit_fight.Fighters.__new__(bandit_fight.Fighters)
            man.world, man.land = NS(player=None), NS(usable=lambda *a: True)
            goes = lambda x, y, turn, long: man._may_go(NS(thing=NS(place=(x, y, 0.0)), yaw=0.0, home=(x, y)), turn, long)
            for x, half in ((10000.0, 549.9 * 0.7), (20000.0, 1816.4 * 0.3)):
                assert not goes(x - 1000.0, 0.0, 0.0, 1000.0), "into its middle"
                edge = half + bandit_fight.SIDE
                assert not goes(x - edge - 410.0, 0.0, 0.0, 450.0), ("its middle is farther off than he looked before", x)
                assert goes(x - edge - 410.0, 0.0, 0.0, 390.0) and goes(x - 1000.0, edge + 20.0, 0.0, 2000.0), "up to it, and past it"
                assert goes(x - 100.0, 0.0, 180.0, 900.0) and not goes(x - 100.0, 0.0, 0.0, 900.0), "one who is in it already: out, not through"
            assert goes(59000.0, 0.0, 0.0, 500.0) and not goes(59000.0, 0.0, 0.0, 1000.0), "a rock to mine is as it was"
            camp = NS(them=man)
            roomy = lambda x, y: bandit_camps.CampLife._roomy(camp, (x, y))
            assert not roomy(10000.0, 0.0) and not roomy(20000.0, 600.0) and roomy(20000.0, 700.0)
            settled.wilds, terrain.land = (lambda land_: type("G", (), {"usable": lambda s, x, y: True, "__call__": lambda s, x, y: 0.0})()), lambda: None
            crew = bunker.Bunker.__new__(bunker.Bunker)
            crew.world, crew.rng, crew._clock = NS(outposts=None), random.Random(1), lambda: 0.0
            asked = foliage.Places.around
            seen = []
            foliage.Places.around = lambda self, x, y, far, kind=None: seen.append(far) or asked(self, x, y, far, kind)
            try:
                assert not crew._find(20000.0, 500.0, 0.0, 0.0), "the middle of the bunker's place would be in the rock"
            finally:
                foliage.Places.around = asked
            assert seen and set(seen) == {700.0}
    finally:
        patrol.keeps_from, settled.wilds, terrain.land = kept


def test_who_stands_in_a_rock_can_be_hit_there():
    """A calm bandit's walk knows no rock (patrol.py), and what the server takes for the rock is not its true shape. He sees and shoots out."""
    kept, ground = os.environ.get("ALTA_COVER"), settlement_ground.ground
    os.environ["ALTA_COVER"], settlement_ground.ground = "1", lambda land_=None: None
    try:
        with land(FILE_ROCKS, {**GRIDS, MED_08: [*GRIDS[MED_08], [9400.0, 0.0, 0.0]]}):
            shot = C.Shot(50.0, 40000.0, 1000.0, 5000.0)
            man = lambda *at: [(0, at, (C.HEAD, C.BODY))]
            hit = lambda frm, way, at: Bare().trace(frm, way, shot, man(*at))[0] is not None
            east, west = (1.0, 0.0, 0.0), (-1.0, 0.0, 0.0)
            assert hit((12000.0, 0.0, 110.0), west, (10000.0, 0.0, 0.0)), "he is in the rock's middle, and is hit"
            assert hit((10000.0, 0.0, 110.0), west, (8000.0, 0.0, 0.0)), "as he hits out of it"
            assert not hit((12000.0, 0.0, 110.0), west, (9600.0, 0.0, 0.0)), "behind it he is safe"
            assert not hit((9100.0, 0.0, 30.0), (0.9995, 0.0, 0.0316), (10000.0, 0.0, 0.0)), "another rock before his own stops the shot"
            assert not hit((8000.0, 0.0, 110.0), east, (10400.0, 0.0, 0.0))
    finally:
        settlement_ground.ground = ground
        os.environ.pop("ALTA_COVER", None) if kept is None else os.environ.__setitem__("ALTA_COVER", kept)


def test_the_rocks_are_worked_out_once_for_all_who_ask():
    """The animals and the shots each have a Cover. The first shot of a join worked out every rock once more, 26 milliseconds."""
    kept, box, asked = os.environ.get("ALTA_COVER"), cover.Cover.shape, []
    os.environ["ALTA_COVER"] = "rocks"

    def shape(self, t):
        if self._places is None or t not in self._shapes:
            asked.append(t.id)
        return box(self, t)
    cover.Cover.shape = shape
    try:
        for first in (ways, Bare):                       # whichever comes first at the join
            asked.clear()
            with land(FILE_ROCKS, GRIDS) as places:
                first()
                assert len(asked) == places.counts["rock"] + places.boulders == 4, (first, asked)
                fight = Bare()
                assert ways().cover is not fight.cover
                assert fight.cover.meets((8000.0, 0.0, 100.0), (12000.0, 0.0, 100.0), ROCKS) and not ways().clear(across(20000.0, 0.0))
                assert cover.Cover(NS()).meets((8000.0, 0.0, 100.0), (12000.0, 0.0, 100.0), ROCKS), "one made for a single look (whole_swing.py)"
                assert len(asked) == 4 and places.reach > 300.0, asked
    finally:
        cover.Cover.shape = box
        os.environ.pop("ALTA_COVER", None) if kept is None else os.environ.__setitem__("ALTA_COVER", kept)


def test_a_broken_rock_and_a_trunk_are_as_they_were():
    from ds.world.gathering import Site
    trees = {"cottonwood_med_02": {"kind": "tree", "recipe": "DCR_ResourceNode_Wood_Cottonwood", "extent": [590.5, 589.8, 923.2]}}
    MESHES.update(trees)
    try:
        with land({"long_rock": [[0.0, 0.0, 0.0, 1.0, 0.0]], "cottonwood_med_02": [[5000.0, 0.0, 0.0, 1.0]]}) as places:
            rock = next(t for t in places.things if t.kind == "rock")
            gather = NS(sites={("rock", rock.id, 0): Site("rock", [["rock", 9, []]])}, timber=None)
            w = ways(NS(gather=gather))
            assert not w.clear(across(0.0, 0.0)), "begun, but it stands"
            gather.sites[("rock", rock.id, 0)].back = 60.0
            assert w.clear(across(0.0, 0.0)), "broken: nothing stands there until it is back"
            assert not w.clear(across(5000.0, 0.0)) and w.clear(across(5000.0, 100.0)), "a trunk and ROOM beside it"
            assert w.clear(((5000.0, 0.0), (4000.0, 0.0))), "what stands at a trunk may leave any way, as before"
    finally:
        for mesh in trees:
            MESHES.pop(mesh)


# --- the real files, and the switches the owner plays with ---------------------------------------------------------------------------
def owners():
    """The settings of run_server.bat: support.start_file() and the lines of swarm17_switches.bat, which it does not read."""
    env = support.start_file()
    with open(os.path.join(support.ROOT, "switches", "swarm17_switches.bat"), encoding="utf-8", errors="replace") as f:
        env.update(re.findall(r'(?m)^\s*set "(ALTA_\w+)=(.*)"\s*$', f.read()))
    return env


def real_files() -> bool:
    foliage.FILE, plant_gone.FILE = REAL
    if not (Path(REAL[0]).is_file() and Path(REAL[1]).is_file()):
        print("   (data/foliage_places.json or data/plant_grids.json is not here: game data, this test is left out)")
        return False
    return True


def test_the_boxes_read_from_the_games_files_are_the_ones_read_from_the_game():
    """foliage.GRANITE was READ from the game's files. The reading tool took the eight medium boxes and each rock's scale from the running
    game: the two readings have to agree, or the way of reading the large ones is wrong."""
    if not real_files():
        return
    raw = json.loads(Path(REAL[0]).read_text(encoding="utf-8"))
    medium = [mesh for mesh in foliage.GRANITE if mesh not in foliage.BOULDERS]
    assert len(medium) == 8 and len(foliage.BOULDERS) == 7
    for mesh in medium:
        box, _middle, least = foliage.GRANITE[mesh]
        assert raw["meshes"][mesh]["kind"] == "rock" and all(abs(a - b) <= 0.051 for a, b in zip(box, raw["meshes"][mesh]["extent"])), mesh
        scales = sorted(row[3] for row in raw["places"][mesh])
        assert scales and least - 0.003 <= scales[0], ("a read rock is smaller than GRANITE's least scale: that is not the least", mesh, scales[0])
        assert len(scales) < 1000 or scales[0] < least + 0.01, ("of so many none is near GRANITE's least scale", mesh, least, scales[0])


def test_with_the_owners_switches_and_files():
    if not real_files():
        return

    def look():
        from ds import switches
        assert switches.on("ALTA_PLACES_MORE") and "around" in W.words() and "rocks" in cover.words(), "run_server.bat has all three on"
        places = foliage.load()
        assert places.counts["rock"] > 15000 and 1500 < places.boulders < 2100, (places.counts, places.boulders)
        assert {t.mesh for t in places.things if t.kind == foliage.BOULDER} == set(foliage.BOULDERS)
        w, c = ways(), cover.Cover(NS())
        # 38 m from where the owner stood at his note 71 (x -200907, y -193186): a large rock the server did not know
        rock = min((t for t in places.things if t.kind == foliage.BOULDER), key=lambda t: t.far(-200907.0, -193186.0))
        assert rock.mesh == "SM_LI_granite_lrg_03" and 3700.0 < rock.far(-200907.0, -193186.0) < 3900.0, (rock.mesh, rock.x, rock.y)
        assert not w.clear(across(rock.x, rock.y)) and not w.clear(across(rock.x, rock.y, turn=90.0)), "a way through the rock near the place of the note"
        assert w.clear(across(rock.x, rock.y + 1144.7 * 0.45 + 131.1 + W.ROOM + 10.0)), "past the largest it can be"
        found = c.meets((rock.x - 1500.0, rock.y, rock.z + 60.0), (rock.x + 1500.0, rock.y, rock.z + 60.0), cover.words())
        assert found is not None and found[1] == "rocks" and found[2] is rock, "and no arrow through it"
        # no rock of the server's is bigger than the game can make it, and what holds an animal lies in its box
        for t in places.things:
            if t.kind in cover.STONE:
                x, y, hx, hy, turn, _up, _hz, inner = c.shape(t)
                box, _middle, least = foliage.GRANITE[t.mesh]
                scale = t.scale if t.sized else least
                assert abs(hx - box[0] * scale) < 1e-6 and abs(hy - box[1] * scale) < 1e-6 and 0.0 < inner <= min(hx, hy), t.id
                assert t.sized or scale < 1.0, t.id
        assert 400.0 < places.reach + W.ROOM * 1.5 < cover.NEAR, "with the turns unknown no rock reaches farther than was looked before"
        # the cost: every animal asks this at every step. MEASURED 28 December 2026 on this PC, 16,000 ways with these files: 93 to 135
        # microseconds a way before (a lookup for each kind), 60 to 98 after (one lookup, the large rocks and the boxes included).
        rocks = [t for t in places.things if t.kind in cover.STONE][::9]
        some = [across(t.x + 300.0, t.y - 200.0, far=400.0, turn=7.0 * n) for n, t in enumerate(rocks)]
        began = time.perf_counter()
        free = sum(1 for way in some if w.clear(way))
        each = (time.perf_counter() - began) / len(some)
        print(f"   {len(some)} ways past real rocks: {each * 1e6:.0f} microseconds each, {free} of them clear")
        assert 0 < free < len(some) and each < 0.002, each
    support.with_env(look, **owners())


if __name__ == "__main__":
    support.run(globals(), end="ALL OK")
