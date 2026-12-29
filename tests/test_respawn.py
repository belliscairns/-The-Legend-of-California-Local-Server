"""Waking up after death (ds/world/respawn.py): the trail, the choice of the place, and a whole life through the server.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_respawn.py"""
import logging
import math
import os
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import health as H, respawn as R, sim, terrain  # noqa: E402
from ds.world.body_report import HeightMap  # noqa: E402


class flat_land:
    """The height map says 0 everywhere (height=None: there is no map)."""
    def __init__(self, height=0.0):
        self.map = None if height is None else SimpleNamespace(at=lambda x, y: height)

    def __enter__(self):
        self.before, terrain.land = terrain.land, lambda: self.map

    def __exit__(self, *_):
        terrain.land = self.before


def test_the_trail():
    with flat_land():
        t, now = R.Trail(), 0.0
        for n in range(4 * 600):                                   # ten minutes, 5 m/s, four reports a second
            now = n / 4
            left = t.feed((n * 125.0, 0.0, 3.0), now)
            assert not left or n >= 4 * R.FIRST
        assert len(t.points) == R.MOST and t.points[0][0] > 100_000       # the oldest are gone
        gaps = [math.dist(a, b) for a, b in zip(t.points, t.points[1:])]
        assert min(gaps) >= R.APART and max(gaps) <= R.APART + 500 * R.LOOK
        before = list(t.points)
        for n in range(200):                                       # back over the same way: nothing new beside the old points
            assert not t.feed((before[-1][0] - n * 125.0, 0.0, 3.0), now + n / 4)
        assert t.points == before


def test_no_point_in_the_air():
    with flat_land():
        t = R.Trail()
        for n in range(80):                                        # off a cliff for 20 seconds, a long fall
            assert not t.feed((n * 200.0, 0.0, 9000.0 - n * 100.0), n / 4), n
        assert t.feed((16_000.0, 0.0, 12.0), 20.25)                # the first report on the ground
        assert not t.feed((40_000.0, 0.0, -100.0), 40.0)           # half a body too low: a height that is wrong
        for n in range(3):                                         # a flat roof 4 m up: level three times
            assert t.feed((40_000.0 + n * 100, 0.0, 400.0 + n), 41.0 + n / 4) is (n == 2)
    with flat_land(None):                                          # no map: only where it is level
        t = R.Trail()
        assert [t.feed((0.0, 0.0, z), 10.0 * n) for n, z in enumerate((0.0, 90.0, 180.0, 181.0, 182.0))] == [False] * 4 + [True]


def test_down_and_moved():
    with flat_land():
        t = R.Trail()
        t.feed((0.0, 0.0, 0.0), 0.0)
        assert t.feed((0.0, 0.0, 0.0), R.FIRST)
        assert not t.feed((9000.0, 0.0, 0.0), 30.0, up=False)      # crawling leaves nothing
        assert not t.feed((9000.0, 0.0, 0.0), 40.0)                # up again: the first look is 5 s later
        assert t.feed((9000.0, 0.0, 0.0), 40.0 + R.LOOK)
        t.wait(100.0)                                              # put somewhere else
        assert not t.feed((90_000.0, 0.0, 0.0), 104.0) and t.feed((90_000.0, 0.0, 0.0), 105.0)


def test_never_in_the_ground_nor_hanging():
    with flat_land():
        t = R.Trail()
        t.feed((0.0, 0.0, 90.0), 0.0)
        assert t.feed((400.0, 0.0, -38.0), 10.0)                   # the eye dips at the landing of a jump (run 014856)
        assert t.points == [(400.0, 0.0, 0.0)]
        t.wait(20.0, (50_000.0, 0.0, 3000.0))                      # /tp with a height: hangs there until the ground is loaded
        for n in range(40):
            assert not t.feed((50_000.0, 0.0, 3000.0), 20.0 + n / 2)
        assert t.feed((50_010.0, 0.0, 2.0), 41.0)                  # and came down
        for n in range(3):                                         # a roof somewhere else counts as before
            assert t.feed((90_000.0, 0.0, 700.0), 50.0 + n) is (n == 2)


def test_crouching():
    """Through the tracker, first person: sneaking leaves a trail as well, standing up again none in the ground."""
    from ds.world.body_report import BodyTracker, CROUCH_DROP, eye_offset
    with flat_land():
        world = life("near")
        t = BodyTracker(HeightMap(os.path.join(tempfile.mkdtemp(), "h.json")))
        t.note_sent((0.0, 0.0, 0.0))
        eye = eye_offset((0.0, 0.0, 0.0))

        def report(x, now, low=0.0):
            world.clock = now
            t.feed_camera((x + eye[0], eye[1], eye[2] - low), now=now, rotation=(0.0, 0.0, 0.0))
            world.player_moved(t._body_from_camera(), t.settled())
        report(0.0, 0.0)
        t.feed_crouch(True)
        report(0.0, 0.3, low=40.0)                                 # on the way down
        for n in range(1, 1600):                                   # 400 m sneaking at 2.5 m/s
            report(n * 25.0, 0.3 + n / 10, low=2 * CROUCH_DROP)
        assert not t.place_known(), "never sent to the game while crouched"
        assert len(world.trail.points) >= 5 and all(abs(p[2]) < 0.1 for p in world.trail.points), world.trail.points
        world.trail.points = []
        for n in range(1, 60):
            report(40_000.0, 161.0 + n / 4, low=2 * CROUCH_DROP)
            world.trail.points = []
        t.feed_crouch(False)
        report(40_000.0, 176.0, low=32.0)                          # caught halfway up (run 041002)
        report(40_000.0, 182.0)
        assert [p[2] for p in world.trail.points] == [0.0], world.trail.points


def test_waking_up_is_no_fall():
    for env in ({}, {"ALTA_DOWNED": "1"}):
        for quiet in (0.3, 4.75, 5.0, 6.0, 10.0):                  # the game is silent while it loads
            for lower in (1600.0, 2000.0, 3000.0):
                world, far, now = life("near", **env), (50_000.0, 0.0, 40.0 + lower), 1000.0
                world.trail.points = [(42_000.0, 0.0, 40.0)]
                world.player_moved(far)
                p = world.health
                p.damage(100.0, "test", now=now)
                while not world.went and now < 1100.0:             # only position reports: one of them ends the time dead
                    now += 0.25
                    p.feed_location(far, now)
                assert world.went and p.current == 100.0
                for n in range(8):
                    p.feed_location(world.player.position, now + quiet + n / 4)
                assert p.current == 100.0 and not p.down, (env, quiet, lower, p.current)


def test_put_under_the_ground():
    """Put down far away they fall through the ground: put back higher until it holds, and no damage. A real fall still hurts."""
    for ground, put_back in ((1000.0, True), (-9000.0, False)):            # the second: the land itself goes down there
        with flat_land(ground):
            world = life("near")
            world.player_moved((0.0, 0.0, 1000.0))
            went = []
            world.move_body = lambda place: went.append(place) or True
            assert world.move_player((50_000.0, 0.0, 1015.0)) and len(went) == 1
            world.player_moved((50_000.0, 0.0, 1015.0))
            world.player_moved((50_000.0, 0.0, 700.0))
            assert len(went) == 1                                          # not yet
            world.player_moved((50_000.0, 0.0, 300.0))
            assert (len(went) == 2) == put_back and world.health.current == 100.0
            if put_back:
                assert went[1] == (50_000.0, 0.0, 1065.0) and world.player.position == went[1]
                world.clock += 61.0
                world.player_moved((50_000.0, 0.0, 300.0))
                assert len(went) == 2 and world._put_there is None        # only just after a move


def test_switched_off_a_fall_goes_on():
    """ALTA_DOWNED=0 and no ALTA_RESPAWN: the refill in the middle of a fall must not forget where it began."""
    p, now, z, speed = H.PlayerHealth(), 0.0, 0.0, 0.0
    assert not p.waking
    p.damage(100.0, "test", now=0.0)
    while z > -1600.0:
        now += 0.25
        if now > H.DOWN_SECONDS - 1.0:
            speed += H.GRAVITY * 0.25
            z -= speed * 0.25
        p.feed_location((0.0, 0.0, max(z, -1600.0)), now)
    for n in range(4):
        p.feed_location((0.0, 0.0, -1600.0), now + 0.25 * (n + 1))
    assert p.deaths == 2 and p.current == 0, (p.deaths, p.current)


def test_the_choice():
    at = lambda metres: (metres * 100.0, 0.0, 0.0)
    body = at(0)
    points = [at(m) for m in (400, 310, 290, 200, 80, 60)]
    assert R.choose(body, points) == (at(290), "their trail")      # the farthest between 75 and 300 m
    assert R.choose(body, [at(74), at(301)]) is None and R.choose(body, []) is None
    assert R.choose(body, [at(75), at(-300)]) == (at(-300), "their trail")       # both ends count
    assert R.choose(body, points, times=2.0) == (at(400), "their trail")         # injured: 150 to 600 m
    assert R.choose(body, points, beds=[at(20)]) == (at(20), "their bed")        # nearer than 75 m
    assert R.choose(body, points, beds=[at(900), at(150)]) == (at(150), "their bed")     # nearer than the point
    assert R.choose(body, points, beds=[at(295)]) == (at(290), "their trail")
    assert R.choose(body, [], beds=[at(100)]) is None              # READ: a bed out there does not count without a point
    assert R.choose(body, [], safe=[at(5000), at(900)]) == (at(900), "the nearest safe place")
    assert R.choose(body, points, safe=[at(1)]) == (at(290), "their trail")


def test_the_switch():
    for text, wanted in (("near", "near"), ("1", "near"), ("start", "start"), ("0", ""), ("", ""), ("nonsense", "")):
        os.environ["ALTA_RESPAWN"] = text
        assert R.mode() == wanted, text
    del os.environ["ALTA_RESPAWN"]
    assert H.PlayerHealth().waking == ""


def life(wake, **env):
    """A world with a stand-in for the game that goes where it is told."""
    os.environ.update(ALTA_RESPAWN=wake, **env)
    try:
        world = sim.Simulation(health=H.PlayerHealth())
    finally:
        for name in ("ALTA_RESPAWN", *env):
            os.environ.pop(name)
    world.start = (10.0, 20.0, 30.0)
    world.spawn_player()
    world.went = []
    world.move_body = lambda place: world.went.append(place) or True
    return world


def test_without_bleeding_out_and_the_start():
    far = (50_000.0, 0.0, 40.0)
    for wake, points, place in (("near", [(30_000.0, 0.0, 9.0)], (30_000.0, 0.0, 9.0 + R.LIFT)), ("near", [], (10.0, 20.0, 30.0)),
                                ("start", [(30_000.0, 0.0, 9.0)], (10.0, 20.0, 30.0))):
        world = life(wake)
        world.trail.points = points
        world.player_moved(far)
        world.health.damage(100, "test", now=1.0)
        world.health.feed_location(far, 1.0 + H.DOWN_SECONDS - 0.1)
        assert world.health.current == 0 and not world.went
        world.health.feed_location(far, 1.0 + H.DOWN_SECONDS)
        assert world.health.current == 100 and world.went == [place] and world.player.position == place, (wake, world.went)
        assert not world.health.down and world.respawns == 1
    world = life("near")                                           # came in at a saved place: the start is still the start
    world.come_in_at = (70_000.0, 0.0, 9.0)
    assert world.spawn_point() == world.come_in_at and world.wakes_up_at() == ((10.0, 20.0, 30.0), "the start")
    world = life("near")                                           # dead at the start itself: no jump of half a metre
    world.player_moved((60.0, 20.0, 30.0))
    world.health.damage(100, "test", now=1.0)
    world.health.feed_location((60.0, 20.0, 30.0), 10.0)
    assert world.health.current == 100 and not world.went
    world = life("near")                                           # the game cannot be moved: they get up all the same
    world.move_body = lambda place: False
    world.player_moved(far)
    world.health.damage(100, "test", now=1.0)
    world.health.feed_location(far, 10.0)
    assert world.health.current == 100 and world.player.position == far


def test_a_whole_life_through_the_server():
    from tests.test_move_player import entries_of, up
    from tests.test_rejoin import Clock, Game, new_server, play_a_while, view_call     # clears the ALTA_ settings
    from ds import normal_start
    from ds.world import downed as D, producer as P
    before = dict(os.environ)
    normal_start.apply()
    os.environ.update(ALTA_RESPAWN="near", ALTA_DOWNED="1", ALTA_BANDITS="0")
    try:
        with Clock() as clock, flat_land(14.8):
            server = new_server()
            server.body_tracker.heights = server.world.heights = HeightMap(os.path.join(tempfile.mkdtemp(), "h.json"))
            game = Game(server, 50001).join()
            world, start, frame = server.world, server.body_location, [26]
            report = lambda place, above=320.0: game.call(*view_call(*up(place, above)))

            def go(seconds, *buttons):
                play_a_while(server, game, clock, frame[0], *buttons, seconds=seconds)
                frame[0] += int(seconds * 60) + 4
            report(start)
            go(4.0)
            sent, here = entries_of(world), start
            for _ in range(20):                                    # stands for 5 seconds more
                report(here)
                go(0.25)
            assert world.trail.points == [start] or math.dist(world.trail.points[0], start) < 1, world.trail.points
            for n in range(1, 161):                                # 200 m east at 5 m/s
                here = (start[0] + n * 125.0, start[1], start[2])
                report(here)
                go(0.25)
            assert len(world.trail.points) == 3, world.trail.points          # the start, about 80 m, about 160 m
            assert not any(e and "TeleportIndex" in e[2] for e in sent)
            third = world.trail.points[2]

            def die(at):
                sent.clear()
                world.health.damage(100.0, "test")
                for _ in range(6):
                    report(at, 160.0)                              # the view is from outside now
                    go(0.5)
                go(H.GIVE_UP_SECONDS + 0.3, D.GIVE_UP)
                assert world.health.downed.phase == D.DEAD
                report(at, 160.0)
                go(H.DEAD_SECONDS - 0.8)
                assert world.health.current == 0 and not any(e and "TeleportIndex" in e[2] and e[2]["TeleportIndex"] > world.respawns
                                                             for e in sent), "not moved before the time is over"
                sent.clear()
                go(1.0)
                assert world.health.current == 100.0 and not world.health.down

            die(here)
            place = (start[0], start[1], start[2] + R.LIFT)        # 200 m away: the farthest of the three
            moved = [e[2] for e in sent if e and "TeleportIndex" in e[2]]
            assert moved and all(m["TeleportIndex"] == 1 and math.dist(m["TransformLocation"], place) < 0.1 for m in moved), moved[:1]
            assert math.dist(world.player.position, place) < 0.1 and world.respawns == 1
            report(here, 160.0)                                    # an old one still on its way
            assert math.dist(world.player.position, place) < 0.1
            report(place, 160.0)                                   # there, still seen from outside
            go(0.3)
            report(place)                                          # and through their own eyes again
            go(0.3)
            assert server.body_tracker.first_person is True and math.dist(world.player.position, place) < 0.1, world.player.position
            sent.clear()
            for _ in range(16):
                report(start)
                go(0.25)
            assert sent[-1] is None and world.health.current == 100.0        # stands there, nothing more is sent

            die(start)                                             # and once more: now the point 160 m off is the farthest
            moved = [e[2] for e in sent if e and "TeleportIndex" in e[2]]
            assert moved and moved[-1]["TeleportIndex"] == 2 and abs(moved[-1]["TransformLocation"][0] - third[0]) < 0.1
            assert world.respawns == 2 and not server.world_errors
    finally:
        os.environ.clear()
        os.environ.update(before)
        P.ANNOUNCED.clear()


def test_the_crouch_key_held_at_the_fall():
    """Seen from outside: whoever fell while crouching and lies there is not crouched any more, key or no key."""
    from tests.test_move_player import up
    from tests.test_rejoin import Clock, Game, new_server, play_a_while, view_call
    from ds.world.body_anim import CROUCH
    from ds.world.body_report import CAMERA_ABOVE_BODY, CROUCH_DROP
    before = dict(os.environ)
    os.environ.update(ALTA_RESPAWN="near", ALTA_DOWNED="1")
    try:
        with Clock() as clock, flat_land(14.8):
            server = new_server()
            game = Game(server, 50001).join()
            tracker, start, frame = server.body_tracker, server.body_location, 26
            for above, keys, seconds in ((CAMERA_ABOVE_BODY, (), 3.0), (CAMERA_ABOVE_BODY, (CROUCH,), 0.5),
                                         (CAMERA_ABOVE_BODY - CROUCH_DROP, (CROUCH,), 0.5)):
                game.call(*view_call(*up(start, above)))
                play_a_while(server, game, clock, frame, *keys, seconds=seconds)
                frame += int(seconds * 60) + 4
            assert tracker.first_person is False and tracker.crouched
            server.health.damage(100.0, "test")
            for above in (CAMERA_ABOVE_BODY - CROUCH_DROP, CAMERA_ABOVE_BODY, CAMERA_ABOVE_BODY):
                play_a_while(server, game, clock, frame, CROUCH, seconds=0.5)
                frame += 34
                game.call(*view_call(*up(start, above)))
            play_a_while(server, game, clock, frame, seconds=0.5)          # lets go
            assert not tracker.crouched and tracker.settled() and abs(server.world.player.position[2] - start[2]) < 0.1
    finally:
        os.environ.clear()
        os.environ.update(before)


def test_the_command():
    from tests.test_commands import START, at_work, game
    with at_work():
        ds, c = game()
        world = ds.world
        world.health.waking = "near"
        world.move_body = lambda place: True
        world.trail.points = [(START[0] + 10_000.0, START[1], START[2])]
        assert c.answer("/respawn") == "Full health again." and world.player.position == START
        world.health.damage(100.0, "test")
        assert c.answer("/respawn") == "Full health again, 100 m from where you fell." and world.health.current == 100


if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR)
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
    print("all respawn tests passed")
