"""Where a pickaxe digs, and where an enemy's mine is (the owner's note 77 of 28 December 2026: at the foot of Fish Creek Mine's lift
every swing gave ore, also one into the air). ds/world/stations.py Digging.aim and floor_of, ds/world/mine.py points and _enemy.
Whole server, offline; the first test with every switch the owner plays with (all the files run_server.bat calls, swarm17 too).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_dig_aim.py [test_name ...]"""
import logging
import math
import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, foliage, mine, stations, terrain, true_ground     # noqa: E402
from tests import support                                             # noqa: E402
from tests.test_everything import switches                            # noqa: E402,F401  (the size of a message comes with it)
from tests.test_swing import FIRE, ON, pickaxe_out, tree_ahead        # noqa: E402
from tests.test_trade_play import Started                             # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LAST = dict(re.findall(r'(?m)^\s*set "(ALTA_\w+)=([^"]*)"', (ROOT / "switches" / "swarm17_switches.bat").read_text(encoding="utf-8")))
QUIET = {"ALTA_SPAWNS": "", "ALTA_WILDLIFE": "0"}                     # nobody in reach of the pickaxe: this is about the ground
SMALL = dict(ON, ALTA_GATHER="1", ALTA_TRADE="1", ALTA_SWING_CHOP="1", ALTA_SPAWNS="", ALTA_SWING_WHOLE="1", ALTA_MINE="0")
# MEASURED, log respond-20261228-154851: where the game said he stood at the foot of the lift (16:15:18.892), and the looks of five of
# his fourteen swings there (16:15:00.391, :02.674, :03.002, :04.083, :05.525). Every one of them gave ore.
FOOT = (-165915.7, -72240.8, -889.3)
LOOKS = ((-56.4, 106.1), (-49.5, 106.4), (-29.2, 107.6), (-1.6, 108.4), (35.4, 115.3))
FISH_CREEK = SimpleNamespace(kind="AbandonedMine", at=(-165041.0, -72596.5, 1902.3), yaw=0.6)


class Heard(logging.Handler):
    """The lines about digging in the server's log, as the owner's notes carry them."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.lines = []

    def emit(self, record):
        if record.name == "ds.stations" and "[DIG]" in record.getMessage():
            self.lines.append(record.getMessage())

    def __enter__(self):
        self.level_was = logging.getLogger("ds.stations").level
        logging.getLogger("ds.stations").setLevel(logging.INFO)
        logging.getLogger("ds.stations").addHandler(self)
        return self

    def __exit__(self, *_):
        logging.getLogger("ds.stations").removeHandler(self)
        logging.getLogger("ds.stations").setLevel(self.level_was)


class Told(list):
    def __enter__(self):
        self.f = lambda what, facts: self.append(dict(facts)) if what == "gather" else None
        events.listen(self.f)
        return self

    def __exit__(self, *_):
        events.forget(self.f)


def look(g, pitch, yaw=0.0):
    """The player looks there (as tests/test_whole_swing.py: the stand-in for the game sends its own look with every message)."""
    g.server.gather._aim = lambda: (g.server.combat.eye(), foliage.facing(pitch, yaw))


def chat_of(g) -> list:
    """What the server says to the player from now on (the chat takes its lines away as it shows them)."""
    said, say = [], g.server.trade.say
    g.server.trade.say = lambda text: (said.append(text), say(text))[1]
    return said


def swing(g):
    """One click of the pickaxe, and the time until it has landed."""
    for i in range(40):
        g.play(*((FIRE,) if i < 3 else ()), seconds=1 / 30)
    g.play(seconds=0.6)


def rugged_pickaxe(g):
    """The pickaxe of that afternoon in the hands."""
    s = g.server
    assert s._command("/give pickaxe_t2 1").startswith("Given")
    g.play(seconds=1.0)
    s._command("/equip pickaxe_t2")
    g.play(seconds=2.0)
    a = s.body_anim
    assert a.slots.get(a.slot) == "pickaxe_t2" and a.ready, (a.slot, a.slots)


def test_the_swings_of_note_77():
    """The owner's place and looks, with his switches: ore only where the pickaxe's look meets the floor within 2.5 m of the eye."""
    play = {**support.start_file(), **LAST, **QUIET}
    assert play["ALTA_DIG"] == "1" and play["ALTA_MINE"] == "1" and play["ALTA_GATHER"] == "1" and "world" in play["ALTA_SWING_WHOLE"]
    with Started(**play) as g, Heard() as heard, Told() as told:
        s = g.server
        dig = stations.of(s.trade).dig
        assert dig is not None and dig.gather is s.gather and s.gather.combat is s.combat
        assert any(p.kind == "AbandonedMine" and math.dist(p.at, FISH_CREEK.at) < 1.0 for p in s.world.outposts.places), "Fish Creek Mine"
        rugged_pickaxe(g)
        chat = chat_of(g)
        s.world.player.position = FOOT
        g.play(seconds=0.5)
        got = {}
        for pitch, yaw in LOOKS:
            look(g, pitch, yaw)
            before, lines, bag = len(told), len(heard.lines), g.bag()
            swing(g)
            got[pitch] = told[before:]
            if not got[pitch]:
                assert g.bag() == bag, (pitch, "nothing may come into the backpack")
                assert any("meets no ground" in line and f"pitch {pitch:+.1f}" in line for line in heard.lines[lines:]), heard.lines[lines:]
        assert [pitch for pitch, facts in got.items() if facts] == [-56.4, -49.5], {p: len(f) for p, f in got.items()}
        # the floor he stood on lies at the level of the mine the game has there: what comes out of it is an enemy mine's
        for facts in got[-56.4] + got[-49.5]:
            assert facts["count"] >= 1 and facts["tool"] == "pickaxe_t2" and facts["source"] == "mine", facts
            assert facts["mine"] == "Enemy" and facts["poi_type"] == "Combat_AbandonedMine", facts
            assert facts["item"] in {stations.SUBSTANCES[k][0] for k in mine.ENEMY_TABLES[2]}, facts
        assert sum(g.bag().get(f["item"], 0) for f in got[-56.4][:1]) >= 1
        assert not [x for x in g.faults.lines if "DIG" in x or "MINE" in x or "could not" in x], g.faults.lines
        # the arms may show a hit there all the same: the chat says once what can be dug
        assert len(floor := [x for x in chat if "only the floor can be dug" in x]) == 1, chat
        # /camp dig is the same hit without a swing: it digs where he looks too
        look(g, 35.4, 115.3)
        assert "look at the ground" in s._command("/camp dig"), "into the air"
        look(g, -56.4, 106.1)
        assert "look at the ground" not in s._command("/camp dig")
    print("the looks of note 77 at the foot of the lift: the two at the floor dig, the three past it and into the air give nothing: OK")


def test_an_enemys_mine_is_down_at_its_level():
    """READ, the layouts of the game's places: where the mine lies under each kind of place; MEASURED: he stood at its level."""
    mine.points.cache_clear()
    points = mine.points()
    assert set(points) == set(mine.ENEMY), "each of the seven kinds has its DCR_POIMine_<kind>"
    assert points["AbandonedMine"] == (-200.0, 200.0, -2800.0, True) and points["MiningComplex"] == (2100.0, 6300.0, 700.0, False)
    assert {k for k, p in points.items() if p[3]} == {"AbandonedMine", "GhostTown", "Quarry"}, "a 20 m lift ends at these mines"
    x, y = stations.turned(FISH_CREEK.at, FISH_CREEK.yaw, *points["AbandonedMine"][:2])
    level = FISH_CREEK.at[2] + points["AbandonedMine"][2]
    assert math.dist((x, y), (-165243.1, -72398.6)) < 0.2 and abs(level + 897.7) < 0.05
    assert 680 < math.dist(FOOT[:2], (x, y)) < 700 and abs(FOOT[2] - level) < 10, "the foot of the lift is at the mine's level"
    world = SimpleNamespace(outposts=SimpleNamespace(places=[FISH_CREEK]))
    kept, land = os.environ.get("ALTA_MINE"), list(terrain._land)
    os.environ["ALTA_MINE"] = "1"
    try:
        down = {"mine": "Enemy", "poi_type": "Combat_AbandonedMine"}
        assert mine.dig_facts(world, *FOOT) == down
        assert mine.dig_facts(world, FOOT[0], FOOT[1], level + mine.LEVEL) == down
        assert mine.dig_facts(world, FOOT[0], FOOT[1], level + mine.LEVEL + 1.0) == {}, "half the lift up: the place's cave"
        assert mine.dig_facts(world, FOOT[0], FOOT[1], FISH_CREEK.at[2] - 800.0) == {}, "where the lift begins"
        assert mine.dig_facts(world, *FISH_CREEK.at) == {}, "up at the place"
        assert mine.dig_facts(world, x + stations.NEAR_A_MINE + 1.0, y, level) == {}, "too far from the mine's point"
        assert mine.dig_facts(world, *FISH_CREEK.at[:2]) == down, "a spot whose height is not known counts, as it did"
        # without the height map only the lift's level can be asked: a mine with no lift counts at any height
        terrain._land[:] = [None]
        camp = SimpleNamespace(kind="MiningComplex", at=(0.0, 0.0, 500.0), yaw=90.0)
        world.outposts.places = [camp]
        assert mine.dig_facts(world, -6300.0, 2100.0, 3000.0)["poi_type"] == "Combat_MiningComplex", "turned with the place"
        assert mine.dig_facts(world, 0.0, 0.0, 500.0) == {}, "66 m from its mine: the place's middle is not the mine"
        os.environ["ALTA_MINE"] = "0"
        assert mine.dig_facts(world, -6300.0, 2100.0, 3000.0) == {}
    finally:
        terrain._land[:] = land
        os.environ.pop("ALTA_MINE") if kept is None else os.environ.__setitem__("ALTA_MINE", kept)
    print("the enemy's mine: round its own point of the layout, and under a lift only down at its level: OK")


def test_the_ground_over_a_mine_is_not_the_mine():
    """A town's street and a battlefield's grass lie over the mine of the place: soft earth as anywhere else, and never "an enemy's
    mine". Down at the mine's own point the ground can be dug and counts. With the owner's switches, at the real places."""
    with Started(**{**support.start_file(), **LAST, **QUIET}) as g, Told() as told:
        s = g.server
        dig = stations.of(s.trade).dig
        land = s.trade.placing.land
        rugged_pickaxe(g)
        flat = {}
        for p in s.world.outposts.places:
            if p.kind not in mine.ENEMY:
                continue
            px, py, pz = mine.points()[p.kind][:3]
            x, y = stations.turned(p.at, p.yaw, px, py)
            down = (x, y, p.at[2] + pz)
            assert mine.dig_facts(s.world, *down) == {"mine": "Enemy", "poi_type": "Combat_" + p.kind}, p.kind
            if p.kind == "MiningComplex":                # its point lies at the height of the place's ground: any height counts
                assert mine.dig_facts(s.world, x, y, true_ground.of(land).at(x, y)), p.kind
                continue
            assert dig.why_not(*down) == "", p.kind
            for i in range(-5, 6):
                for j in range(-5, 6):
                    a, b = p.at[0] + 1000.0 * i, p.at[1] + 1000.0 * j
                    top, slope = true_ground.of(land).at(a, b), land.slope(a, b)
                    if math.hypot(i, j) > 5 or top is None or slope is None:
                        continue
                    assert mine.dig_facts(s.world, a, b, top) == {}, (p.kind, a, b, "the ground over the mine")
                    if slope < stations.SLOPE and not any(w in p.kind.lower() for w in stations.MINES):
                        assert "soft earth" in dig.why_not(a, b, top), (p.kind, a, b, slope)
                        flat.setdefault(p.kind, []).append((a, b, top))
        assert {"WesternTown", "Battlefield"} <= set(flat) and min(map(len, flat.values())) >= 5, {k: len(v) for k, v in flat.items()}
        # a real swing at the street, straight down
        street = None
        for at in flat["WesternTown"]:                   # the first of them where no house stands in the look
            s.world.player.position = at
            g.play(seconds=0.5)
            look(g, -60.0)
            if (spot := dig.aim()) is not None and land.slope(*spot[:2]) < stations.SLOPE:
                street = spot
                break
        assert street is not None
        before, bag, chat = len(told), g.bag(), chat_of(g)
        swing(g)
        assert told[before:] == [] and g.bag() == bag, told[before:]
        assert any("soft earth" in x for x in chat), chat
    print("over the mines of a town and a battlefield the flat ground is soft earth, down at their points it is the mine:", {k: len(v) for k, v in flat.items()}, "OK")


def test_on_open_land():
    """The ground is the height map there: a look at the earth or at a cliff in front digs, one over it or into the sky does not."""
    with Started(**{**SMALL, "ALTA_DIG": "anywhere"}) as g, Heard() as heard:
        s = g.server
        dig = stations.of(s.trade).dig
        pickaxe_out(g)
        x0, y0, z0 = s.world.player.position
        load = foliage.load
        s.gather.places = foliage.Places({"version": 1, "seed": 1, "areas": [[x0, y0, 20000.0, 5, "2026-12-24 12:00:00"]],
                                         "meshes": {}, "places": {}})          # no tree and no rock of the game's near him
        foliage.load = lambda *_: s.gather.places
        try:
            # level ground, and a cliff of 60 degrees that begins 1 m to the east
            flat = SimpleNamespace(at=lambda x, y: z0 + max(0.0, x - x0 - 100.0) * math.tan(math.radians(60.0)), slope=lambda x, y: 0.0)
            s.trade.placing.land = flat
            want = {(-60.0, 0.0): True, (-60.0, 180.0): True, (-30.0, 180.0): False, (0.0, 180.0): False, (35.0, 180.0): False,
                    (0.0, 0.0): True, (35.0, 0.0): False, (89.0, 0.0): False}
            for (pitch, yaw), digs in want.items():
                look(g, pitch, yaw)
                at = dig.aim()
                assert (at is not None) == digs, (pitch, yaw, at)
                if at is not None:
                    assert math.dist(at, s.combat.eye()) <= stations.AHEAD + 1e-6 and abs(at[2] - flat.at(*at[:2])) < 3.0, (pitch, yaw, at)
            look(g, 0.0, 0.0)
            assert dig.aim()[0] > x0 + 150.0 and dig.aim()[2] > z0 + 100.0, "the level look meets the cliff, at the height of the eye"
            # he stands a little under the map (it is some units wrong, and more where the game shaped the land): the eye is
            # never inside the ground for that, the map is carried down to his feet
            s.trade.placing.land = SimpleNamespace(at=lambda x, y: z0 + 200.0, slope=lambda x, y: 0.0)
            look(g, 0.0, 0.0)
            assert dig.aim() is None, "200 under the map: a level look still meets nothing"
            look(g, -60.0, 0.0)
            assert abs(dig.aim()[2] - z0) < 3.0, "and one at the floor meets it at his feet"
            # far under it he is in a place the game cut itself: only the level floor under his feet is known
            s.trade.placing.land = SimpleNamespace(at=lambda x, y: z0 + 2800.0 + (x - x0), slope=lambda x, y: 45.0)
            for pitch, digs in ((-60.0, True), (-30.0, False), (0.0, False), (35.0, False)):
                look(g, pitch, 0.0)
                assert (dig.aim() is not None) == digs, pitch
            # the swing itself: ore for the look at the earth, nothing for the one into the sky
            s.trade.placing.land = flat
            dig.ground = lambda x, y, z=None: "rock"
            look(g, 35.0, 180.0)
            had, lines = g.bag().get("stone", 0), len(heard.lines)
            swing(g), swing(g), swing(g)
            assert g.bag().get("stone", 0) == had and len([x for x in heard.lines[lines:] if "meets no ground" in x]) == 3, heard.lines[lines:]
            look(g, -60.0, 180.0)
            swing(g), swing(g), swing(g)
            assert g.bag().get("stone", 0) > had, (g.bag(), heard.lines)
            # a tree of the game's between the eye and the ground: the pickaxe meets the tree (READ Tool_Pick [53]: not mineable)
            tree_ahead(g, 120.0)
            foliage.load = lambda *_: s.gather.places
            look(g, -35.0, 0.0)
            before, lines = g.bag().get("stone", 0), len(heard.lines)
            assert dig.aim() is None and any("meets trees before the ground" in x for x in heard.lines[lines:]), heard.lines[lines:]
            swing(g)
            assert g.bag().get("stone", 0) == before
            look(g, -45.0, 180.0)
            assert dig.aim() is not None, "behind him nothing stands"
        finally:
            foliage.load = load
        assert not [x for x in g.faults.lines if "DIG" in x or "could not" in x], g.faults.lines
    print("open land: the earth and a cliff in the look dig, the sky and a tree in the way do not; under the map the floor at his feet: OK")


def test_the_yard_of_a_mine_in_a_settlement():
    """The solid parts of a settlement are coarse cells, and the yard of Fish Creek Mine lies in some: 29% of its spots gave no ore
    (found at the merge, 29 December 2026). Who stands in such a cell digs; a cell between him and the ground is still a wall."""
    from ds.world import whole_swing
    feet = (-167430.0, -74506.0, 2002.0)
    assert stations.Digging._in_a_house(feet), "the spot this is about"
    ways, dig = whole_swing._ways, stations.Digging(SimpleNamespace(trade=SimpleNamespace(yaw=0.0), world=SimpleNamespace(), anim=None))
    whole_swing._ways = lambda gather, eye, ahead: iter([(60.0, "houses", False), (150.0, "ground", True)])
    try:
        dig.gather = SimpleNamespace(feet=lambda: feet)
        eye, down = (feet[0], feet[1], feet[2] + 160.0), (0.34, 0.0, -0.94)
        assert dig._in_the_way(eye, down, 150.0) == "", "he stands in the cell himself"
        out = (0.0, 0.0, 0.0)
        assert not stations.Digging._in_a_house(out)
        dig.gather = SimpleNamespace(feet=lambda: out)
        assert dig._in_the_way((0.0, 0.0, 160.0), down, 150.0) == "houses", "a wall before him is one"
        whole_swing._ways = lambda gather, eye, ahead: iter([(60.0, "rocks", False)])
        dig.gather = SimpleNamespace(feet=lambda: feet)
        assert dig._in_the_way(eye, down, 150.0) == "rocks", "all else still stands in the way"
    finally:
        whole_swing._ways = ways
    print("a settlement's coarse cell he stands in himself does not stop the pickaxe: OK")


def test_a_server_that_knows_no_look():
    """Without combat there is no look to ask: the spot 250 ahead of the body, as before (tests/test_stations.py digs so)."""
    trade = SimpleNamespace(yaw=90.0, placing=SimpleNamespace(land=None))
    world = SimpleNamespace(player=SimpleNamespace(position=(100.0, 200.0, 300.0)), start=None)
    dig = stations.Digging(SimpleNamespace(trade=trade, world=world, anim=None))
    assert dig.aim() == (*dig.spot(), None) and math.dist(dig.spot(), (100.0, 450.0)) < 1e-6
    dig.gather = SimpleNamespace(combat=None, _aim=lambda: 1 / 0)
    assert dig.aim() == (*dig.spot(), None)
    # gathering.py off, combat on: the look is combat's own. No map here: the level floor under his feet
    dig.gather = None
    dig.combat = SimpleNamespace(eye=lambda: (100.0, 200.0, 460.0), feet=lambda: (100.0, 200.0, 300.0), pitch=-60.0, yaw=90.0)
    at = dig.aim()
    assert abs(at[0] - 100.0) < 1e-6 and abs(at[1] - (200.0 + 160.0 / math.tan(math.radians(60.0)))) < 3.0 and abs(at[2] - 300.0) < 3.0, at
    dig.combat.pitch = 35.0
    assert dig.aim() is None, "into the air"
    print("no look known: the spot ahead of the body, as it was; with combat alone its look: OK")


if __name__ == "__main__":
    os.environ.setdefault("ALTA_WORLD_PACKETS", "24")
    for name in sys.argv[1:] or [n for n in list(globals()) if n.startswith("test_")]:
        globals()[name]()
        print("ok", name)
