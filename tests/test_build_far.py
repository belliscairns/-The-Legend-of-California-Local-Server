"""Only the pieces near the player are sent (ds/world/build_far.py). Run: PYTHONPATH=. python tests/test_build_far.py [part of a name]"""
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_far as F, building as B, local_world, spawns  # noqa: E402
from ds.world.placing import Pose  # noqa: E402
from ds.world.trade import Refused, have  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_company_ranch import Land  # noqa: E402

BASE = {"ALTA_BUILD_MENU": "1", "ALTA_CLAIM_RULES": "0", "ALTA_LAND_CLAIM": "0", "ALTA_TENT": "0", "ALTA_SPAWNS": "", "ALTA_WILDLIFE": "0", "ALTA_BANDITS": "0"}
WALL = "kit_piece_wall4m"


def walls(g, count, x0=0.0, y0=2000.0):
    s = g.server
    p, (x, y, z), out = s.trade.placing, g.home, []
    for i in range(count):
        before = set(p.up)
        p.put_up(WALL, paid=True, pose=Pose((x + x0 + 400 * (i % 12), y + y0 + 400 * (i // 12), z), 0.0, False, 9e9))
        out += set(p.up) - before
        if i % 10 == 9 and F._now is not None:
            F._now.step()
    return out


def stand(g, dx, dy):
    x, y, z = g.home
    g.server.world.player.position = (x + dx, y + dy, z)


def places(g):
    return sorted(tuple(round(v) for v in g.server.world.things[n].place) for n, k in g.up.items() if k == WALL)


def test_off_the_same():
    with Land(**BASE) as g:
        assert F._now is None and F.kits(120) == 120
        walls(g, 3)
        stand(g, 30000, 0)
        g.play(seconds=2.5)
        w = g.server.world
        assert all(w.things[n].bits > 0 and n in w.producer.entities for n in g.up)


def test_far_sleeps_near_wakes():
    with Land(ALTA_BUILD_FAR="1", ALTA_BUILD_MORE="undo", **BASE) as g:
        w, b = g.server.world, g.server.trade.placing.building
        numbers = walls(g, 5)
        door = g.server.trade.placing.put_up("kit_piece_door", paid=True, pose=Pose((g.home[0] + 9000, g.home[1], g.home[2]), 0.0, False, 9e9)) and max(g.up)
        b.menu.doors()
        w.things[door].entity.is_door = 1
        was, full = places(g), w.used_bits()
        b.menu.more.done = [(numbers[0], WALL, None, None)]
        w.player.position = (g.home[0] + 30000, *g.home[1:])
        F._now.step()
        assert set(F._now.asleep) == set(numbers) and w.used_bits() == full - 5 * 730, (F._now.asleep, full, w.used_bits())
        assert places(g) == was and w.things[door].bits > 0, "it stands where it stood; a door never sleeps"
        rows = [local_world.pose(w.things[n]) for n in numbers]
        assert len(rows) == 5, "and it is saved"
        before = have(g.server.trade.bag, "lumber_base")
        assert "is down" in g.server.trade.placing.take(numbers[4])
        g.play(seconds=2.0)
        assert have(g.server.trade.bag, "lumber_base") > before or g.server.trade.loot, "what sleeps can be taken down"
        w.player.position = g.home
        seen = b._seen
        F._now.step()
        assert not F._now.asleep and w.used_bits() >= full - 730 and len(places(g)) == 4
        assert not set(numbers) & set(g.up), "each has a new number"
        assert b.menu.more.last()[0] in g.up and all(n in b.parts for n in g.up if g.up[n] == WALL)
        assert b._seen is not seen and b._seen == frozenset((n, k) for n, k in g.up.items()), "nothing has to be made again"


def test_more_than_the_room():
    with Land(ALTA_BUILD_FAR="1", **BASE) as g:
        w = g.server.world
        walls(g, 260)
        assert len(places(g)) == 260
        F._now.step()
        assert w.used_bits() <= w.thing_room - F.ROOM_KEPT + 1, (w.used_bits(), w.thing_room)
        stand(g, 2000, 2000 + 400 * 21)
        for _ in range(12):
            t = time.perf_counter()
            F._now.step()
            took = time.perf_counter() - t
            stand(g, 2000, 2000 + 400 * 21)
        assert took < 0.05, took
        x, y = w.player.position[:2]
        away = {n: math.dist(w.things[n].place[:2], (x, y)) for n in g.up if g.up[n] == WALL}
        assert max(v for n, v in away.items() if v < 2500 and n not in F._now.asleep) and not [n for n in F._now.asleep if away[n] < 2500]
        assert len(set(places(g))) == 260 and w.used_bits() <= w.thing_room
        n = len(g.up)
        walls(g, 140, 0.0, 14000.0)
        try:
            walls(g, 1, 0.0, 20000.0)
        except Refused as ex:
            assert "400 things" in str(ex)
        else:
            raise AssertionError("no end")
        assert len(g.up) == n + 140


def test_with_room_that_waits_more_are_awake_but_not_all():
    """ALTA_ROOM_WAITS: a wall the game has costs a message nothing, so a ranch of 380 pieces stands there whole. Beside many other things the far
    ones sleep, so that a camp still finds room."""
    with Land(ALTA_BUILD_FAR="1", ALTA_WORLD_SHARE="1", ALTA_ROOM_WAITS="1", **BASE) as g:
        w = g.server.world
        w.set_room(182_784, 150_000)                     # what a full backpack leaves (MEASURED)
        for n in range(3):
            walls(g, 120, 0.0, 2000.0 + 4000 * n)
        F._now.step()
        assert len(places(g)) == 360 and not F._now.asleep and w.near_room < w.used_bits() <= F.limit(w), (len(F._now.asleep), w.used_bits())
        for n in range(100):
            w.add_thing(spawns.parse_spawns(f"stone@{-900 - 60 * (n % 9)},{300 + 90 * (n // 9)}", g.home)[0])
        for _ in range(10):
            F._now.step()
        assert F._now.asleep and w.used_bits() <= F.limit(w) - F.ROOM_KEPT, (w.used_bits(), F.limit(w))
        x, y = w.player.position[:2]
        away = {n: math.dist(w.things[n].place[:2], (x, y)) for n in g.up if g.up[n] == WALL}
        assert min(away[n] for n in F._now.asleep) + F.NEARER >= max(v for n, v in away.items() if n not in F._now.asleep), "the farthest sleep"
        assert w.thing_room - w.used_bits() >= w.thing_room // 4, "and a camp has room"
        for n in range(40):
            w.add_thing(spawns.parse_spawns(f"bandit@{900 + 100 * n},-900", g.home)[0])
        print(f"    360 pieces and 100 stones: {len(F._now.asleep)} asleep, {w.used_bits()} of {w.thing_room} bits")


def test_a_house_and_a_new_join():
    with Land(ALTA_BUILD_FAR="1", **BASE) as g:
        s, w = g.server, g.server.world
        p, b = s.trade.placing, s.trade.placing.building
        x, y, z = g.home
        p.put_up("building_storage_shed", paid=True, pose=Pose((x + 1500, y, z), 0.0, False, 9e9))
        b.tidy()
        house = max(n for n, k in g.up.items() if k == "building_storage_shed")
        was = sorted(tuple(map(round, w.things[n].place)) + (round((w.things[n].entity.rotation or (0, 0, 0))[1]),) for n in b.parts[house])
        w.player.position = (x + 40000, y, z)
        F._now.step()
        assert F._now.asleep and house not in F._now.asleep
        # the next connection of a kept world gets everything at first, and at once only what is near
        F.joined(s)
        assert F._now.asleep and all(w.things[n].bits == 0 for n in F._now.asleep)
        w.player.position = (x, y, z)
        for _ in range(5):
            F._now.step()
        now = sorted(tuple(map(round, w.things[n].place)) + (round((w.things[n].entity.rotation or (0, 0, 0))[1]),) for n in b.parts[house])
        assert now == was and not F._now.asleep
        p.take(house)
        assert not [n for n in w.things if b.is_part(n)], "the house takes them all along"


def test_what_had_no_room_in_the_save_comes():
    with Land(ALTA_BUILD_FAR="1", **BASE) as g:
        s = g.server
        x, y, z = g.home
        objects = local_world.LocalWorld({})
        objects.placing = s.trade.placing
        objects.pending["camp"] = [{"key": WALL, "place": [x + 400 * i, y + 5000, z], "yaw": 0.0} for i in range(3)]
        objects.pending["camp"] += [{"key": "no_such_thing", "place": [x, y, z], "yaw": 0.0}, {"key": "furniture_bedroll", "place": [x, y + 900, z], "yaw": 0.0},
                                    {"key": "kit_piece_door", "place": [x, y + 9000, z], "yaw": 0.0}]
        kept, s.keeper = getattr(s, "keeper", None), type("K", (), {"objects": objects})()
        try:
            F._now.step(), F._now.step()
        finally:
            s.keeper = kept
        assert [r["key"] for r in objects.pending["camp"]] == ["no_such_thing"] and len(places(g)) == 3, "what has no picture stays in the save"
        assert "furniture_bedroll" in g.up.values()
        g.server.world.player.position = (x + 40000, y, z)
        F._now.step()
        assert {g.up[n] for n in F._now.asleep} == {WALL}, "neither the door nor the bed"


if __name__ == "__main__":
    run(globals())
