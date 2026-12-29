"""Where a shot is SHOWN to end: at a wall the player built and at a shut door too, not only at trees, rocks and the houses of a settlement
(ds/world/cover.py stop, for tracer.py, barrel.py, outlanders.py and throwing.py). Part of bug 55 of 26 December 2026.
Standalone: python tests/test_shot_ends.py [part of a name]"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_place as BP, bullet_holes, cover, tracer, true_walls  # noqa: E402
from tests.support import env, run  # noqa: E402
from tests import test_doors as TD  # noqa: E402
from tests.test_build_menu import Built, on_land, put  # noqa: E402
from tests.test_build_solid import level  # noqa: E402

COVERS = dict(ALTA_COVER="1", ALTA_PLACE_WALLS="1")


def ahead_of(way):
    return math.dist(way.eye, way.at(way.seconds))


def test_a_wall_the_player_built():
    for words, more, stops in (("1", COVERS, True), ("shots", {}, True), ("things,pieces", COVERS, False)):
        with Built(ALTA_BUILD_SOLID=words, **more) as g:
            level(g)
            on_land(g)
            c = g.server.combat
            g.give(timber_base=100, stone=100)
            put(g, "kit_piece_foundation_4m", 500, 0)
            wall, n = put(g, "kit_piece_wall4m_window", 300, 0)
            g.menu.stop()
            w = BP.Piece("kit_piece_wall4m_window", wall.place, BP.yaw_of(wall))
            eye = c.eye()

            def aim(v, up):
                """At this spot of the wall; how far away it is."""
                x, y = BP.turned(0.0, v, w.yaw)
                to = w.at[0] + x, w.at[1] + y, w.at[2] + up
                flat = math.dist(eye[:2], to[:2])
                c.pitch, c.yaw = math.degrees(math.atan2(to[2] - eye[2], flat)), math.degrees(math.atan2(to[1] - eye[1], to[0] - eye[0]))
                return math.dist(eye, to)
            for key in ("rifle_lever_action", "wooden_bow"):
                shot = c.shot_of(key)
                far = aim(-50.0, 150.0)
                way = tracer.flight(c, shot)
                assert way.hit is None and (abs(ahead_of(way) - far) < 5.0) is stops, (words, key, far, ahead_of(way))
                assert (way.cover == ("built", None)) is stops, way.cover
                if stops:
                    end = bullet_holes.meets(c, way)
                    assert end[1] == "wood" and abs(math.dist(eye, way.at(end[0])) - far) < 5.0, "the hole is where the streak ends"
                far = aim(-200.0, 150.0)
                assert ahead_of(tracer.flight(c, shot)) > far + 50.0, "through the window it flies on"
            if stops:
                aim(-50.0, 150.0)
                g.menu.take(n, w.key)
                assert tracer.flight(c, c.shot_of("rifle_lever_action")).cover is None, "a wall that is gone ends nothing"
            g.ok()


def test_a_shut_door():
    for shots in ("1", "0"):
        with TD.Started(ALTA_DOOR_SHOTS=shots, **TD.ON) as g:
            c, w = g.server.combat, g.server.world
            door = TD.a_door(g)
            shot, eye = c.shot_of("rifle_lever_action"), c.eye()
            c.pitch, c.yaw = 0.0, 0.0
            far = abs(door.middle(0.0)[0] - eye[0])
            way = tracer.flight(c, shot)
            assert (way.cover == ("doors", None)) is (shots == "1"), way.cover
            if shots == "1":
                assert abs(ahead_of(way) - far) < 25.0, (far, ahead_of(way))
                # the nearest of two, whichever the list names first
                mine, w.doors.all = w.doors.all, lambda: iter([behind, door])
                behind = type(door)("b", door.kind, door.row, (door.at[0] + 300.0, *door.at[1:]), door.shut)
                behind.number, behind.thing = door.number, door.thing
                assert abs(ahead_of(tracer.flight(c, shot)) - ahead_of(way)) < 1.0
                w.doors.all = mine
            assert g.say("/door use") == "The door is open."
            assert tracer.flight(c, shot).cover is None, "open: it flies through"


def test_a_blow_ends_at_a_real_wall_too():
    """With "walls" in ALTA_FIGHT (the owner's start file: all) a blow asks the same cover: not through a wall, but through an open doorway."""
    from ds.world import fight_more
    from tests import test_true_walls as TW
    (x, y, z), (u, v) = TW.doorway(TW.DOORS["WesternHouseD"][1])
    with env(**TW.ON, ALTA_FIGHT="all"):
        for aside, free in ((0.0, True), (420.0, False)):
            me = TW.Bare()
            eye, foot = [TW.there("WesternHouseD", x + u * d - v * aside, y + v * d + u * aside, z + up) for d, up in ((90, 160), (-90, 0))]
            me.eye, me.world.things = lambda eye=eye: eye, {700: type("T", (), {"place": foot})()}
            fight = fight_more.Fight.__new__(fight_more.Fight)
            fight.combat, fight.world = me, me.world
            assert (fight._reach(lambda b, ahead: [700], None, None) == [700]) is free, aside


def test_the_guesses_are_not_asked_where_the_walls_are_known():
    """true_walls.whole: only when both ends lie in the same known place, and then every spot between them does."""
    from tests import test_true_walls as TW
    with env(**TW.ON):
        a, b = TW.there("WesternHouseD", -500, 0, 150), TW.there("WesternHouseD", 500, 200, 150)
        out = a[0] + 60_000.0, a[1], a[2]
        assert true_walls.whole(a, b) and not true_walls.whole(a, out) and not true_walls.whole(out, a)
        assert all(true_walls.covers(*(p + (q - p) * n / 20 for p, q in zip(a[:2], b[:2]))) for n in range(21))
    with env(**{**TW.ON, "ALTA_PLACE_WALLS": "0"}):
        assert not true_walls.whole(a, b)


if __name__ == "__main__":
    run(globals())
