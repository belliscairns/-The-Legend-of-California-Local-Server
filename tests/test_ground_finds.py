"""Finds that lie on the real ground and do not come before the player's eyes (ds/world/beach.py ALTA_GROUND_FINDS, true_ground.py), and
the things more that the server knows of (ALTA_PLACES_MORE)."""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import beach as B, body_report, foliage, plant_gone, terrain, true_ground as G      # noqa: E402
from tests.test_beach import faults, shown                                           # noqa: E402
from tests.support import with_env                                                   # noqa: E402
from tests.test_trade_play import Started                                            # noqa: E402

ON = {"ALTA_BEACH": "24", "ALTA_STICKS": "1", "ALTA_GROUND_FINDS": "1"}


class Flat:
    """A map that is 40 too high, on a slope of 45 degrees to the east."""

    def at(self, x, y):
        return x + 40.0


def test_the_ground_is_learned():
    g = G.Ground(Flat())
    assert g.at(0, 0) == 40.0
    g.walk((0.0, 0.0, 0.0))
    g.walk((10.0, 0.0, 110.0))                           # a jump
    assert abs(g.at(100.0, 0.0) - 100.0) < 0.01 and g.at(5000.0, 0.0) == 5040.0
    g.walk((3000.0, 0.0, 9000.0))                        # on a roof: no ground
    assert g.at(3000.0, 0.0) == 3040.0
    assert [round(v) for v in g.lie(0, 0, 0.0)] == [45, 0] and [round(v) for v in g.lie(0, 0, 90.0)] == [0, 45]
    assert [round(v) for v in g.lie(0, 0, 180.0)] == [-45, 0]


# the owner's note 62, 27 December 2026: "when stuff goes to proper map height it goes too far into floor"
HERE = {"ALTA_GROUND_SPOTS": "1", "ALTA_PLACE_GROUND": "1"}
STONE, STOOD = (-319_196.0, -242_873.0), (-319_122.1, -243_024.5, 7808.0)        # READ in the log: stone 1688, and [BODY] standing still
LAND = 7803.7                                            # what the game's own picture of the lumber yard's land says at the stone


def test_what_lies_beside_him_does_not_sink_into_the_floor():
    def look():
        land = terrain.land()
        g = G.Ground(land)
        rim = 0.0 if type(land) is terrain.Terrain else -4.0        # at the rim of the picture the wild land counts too: to the metre it lies 6 lower
        assert abs(g.at(*STONE) - LAND - rim) < 1.0 and land.coarse(*STONE) - LAND > 35.0, "the wild map is 38 too high in the lumber yard"
        for _ in range(G.REPORTS):
            g.report(STOOD)
        assert abs(g.at(*STOOD[:2]) - STOOD[2]) < 1.0, "under his feet it is what the game says"
        z = g.at(*STONE) - B.SUNK
        assert LAND + rim - 5.0 < z < LAND + rim + 5.0, f"{z:.0f}: it was put 17 into the floor"
        # where nobody has walked: the feet of the owner in the town of the note 43 and in the wild (heights of the game's own reports)
        for x, y, feet in ((-313_702, -131_488, 2396.0), (-313_525, -131_463, 2397.0), (-271_581, -164_191, 4798.0), (-331_375, -125_770, 4999.0)):
            assert abs(g.at(x, y) - feet) < 20.0, (x, y, g.at(x, y))
        # 5 m off a place on a stair or a rock the ground is as it was
        g.report(tuple(a + b for a, b in zip((x + 1000.0, y, land.at(x + 1000.0, y)), (0, 0, 80.0))))
        assert g.at(x + 1500.0, y) == land.at(x + 1500.0, y)
    for word in ("0", "1"):
        with_env(look, **HERE, ALTA_FINE_GROUND=word)


def test_a_landing_is_no_ground():
    """The eye dips by up to 55 as he lands: one such report pulled everything round it down for good."""
    g = G.Ground(Flat())
    for z in (0.0, 0.0, 0.0, 95.0, 120.0, -55.0, 0.0, 0.0):          # stands, jumps, lands
        g.report((0.0, 0.0, 40.0 + z))
    assert g.at(100.0, 0.0) == 140.0
    g.walk((0.0, 0.0, -15.0))                            # a throw in the middle of a jump
    assert g.at(100.0, 0.0) == 140.0, "a steady place is not forgotten for one that may be in the air"


def test_the_games_reports_teach_it():
    from tests.test_rejoin import view_call
    with Started(**ON, **HERE) as g:
        G._now = (None, None)
        w, body = g.server.world, g.server.body_tracker
        x, y, _ = w.player.position
        low = terrain.land().at(x, y)
        known, above = G.of(terrain.land()), body_report.CAMERA_ABOVE_BODY
        known.walked.clear()

        def tell(z, times=G.REPORTS):
            for _ in range(times):
                g.game.call(*view_call(x, y, z + above))
                g.play()
        body.first_person = False
        tell(low + 12.0, 2)
        assert not known.walked
        tell(low + 12.0, 1)
        assert len(known.walked) == 1 and abs(known.at(x, y) - low - 12.0) < 1.0, (known.walked, w.player.position, low)
        known.walked.clear()
        g.server.riding = type("Rides", (), {"mounted": True})()
        kept, body.place_known = body.place_known, lambda: True
        G.heard(g.server, (x, y, low)), G.heard(g.server, (x, y, low)), G.heard(g.server, (x, y, low))
        assert not known.walked, "a saddle is no ground"
        g.server.riding, body.place_known = None, lambda: False
        for _ in range(4):
            G.heard(g.server, (x, y, low - 100.0))
        assert not known.walked, "crouched the height is not known"
        body.place_known = kept
        assert not faults(g), g.faults.lines


def test_nothing_comes_or_goes_in_view():
    with Started(**ON) as g:
        b, w = g.server.beach, g.server.world
        z = terrain.land().at
        x, y = -300_000.0, -130_800.0
        w.player_moved((x, y, z(x, y)))
        b.yaw = 180.0
        g.play(seconds=10.0)
        there = {f.square: f.number for f in shown(b)}
        assert len(there) >= 15
        late, turn = 0, b.yaw
        real = b._ground().at
        b._ground().at = lambda x, y: real(x, y)
        for _ in range(40):                              # 200 m to the west, looking there
            x -= 500.0
            w.player_moved((x, y, z(x, y) - 30.0))
            before = {id(f): f for f in shown(b)}
            b.yaw = turn
            b.look()
            now = {id(f): f for f in shown(b)}
            for key in set(before) ^ set(now):
                f = before.get(key) or now[key]
                off = (math.degrees(math.atan2(f.place[1] - y, f.place[0] - x)) - turn + 180) % 360 - 180
                assert b._far(f) > B.UNSEEN or (abs(off) >= B.VIEW and b._far(f) >= B.CLOSE * 3), (b._far(f), off)
                late += 1
        assert late >= 10 and len(shown(b)) >= 12, (late, len(shown(b)))
        near = [f for f in shown(b) if b._far(f) < B.SETTLES]
        b._ground().walk(b.feet())
        b.look()
        for f in near:
            if b._far(f) < 500:
                assert f.place[2] < z(*f.place[:2]) - 15, "the map is 30 too high here: it lies lower"
        assert any(w.things[f.number].entity.rotation[0] for f in shown(b)), "along the slope"
        assert not faults(g), g.faults.lines


def test_the_grids_know_more():
    folder = Path(tempfile.mkdtemp())
    kept = foliage.FILE, plant_gone.FILE, os.environ.get("ALTA_PLACES_MORE")
    foliage.FILE, plant_gone.FILE = folder / "places.json", folder / "grids.json"
    feather = {"kind": "pick", "recipe": "DCR_ResourceNode_Feather", "guessed": False, "extent": [25, 10, 6]}
    foliage.FILE.write_text(json.dumps({"version": 1, "seed": 622, "areas": [], "meshes": {"Feather": feather, "Grass": {"kind": ""}},
                                        "places": {"Feather": [[0.0, 0.0, 0.0, 0.8]]}}))
    row = {"key": [1, 1, -1, 5, 1, 1], "sums": [1, 2], "bits": 3}
    plant_gone.FILE.write_text(json.dumps({"version": 1, "seed": 622, "grids": [
        {**row, "mesh": "Feather", "at": [[1.0, 0.0, 0.0], [5000.0, 0.0, 7.0], [1e30, 0.0, 0.0]]},
        {**row, "mesh": "Grass", "at": [[900.0, 0.0, 0.0]]}, {**row, "mesh": "Unknown", "at": [[900.0, 0.0, 0.0]]}]}))
    try:
        os.environ.pop("ALTA_PLACES_MORE", None)
        assert len(foliage.load().things) == 1
        os.environ["ALTA_PLACES_MORE"] = "1"
        places = foliage.load()
        assert sorted((t.x, t.scale) for t in places.things) == [(0.0, 0.8), (5000.0, 1.0)]
        assert places.nearest(5100.0, 0.0, 0.0, 250.0, "pick").mesh == "Feather"
    finally:
        foliage.FILE, plant_gone.FILE = kept[:2]
        os.environ.pop("ALTA_PLACES_MORE", None)
        if kept[2] is not None:
            os.environ["ALTA_PLACES_MORE"] = kept[2]


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
