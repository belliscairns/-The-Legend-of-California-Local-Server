"""Moving the player's own body to another place (BodyTracker.jump, Simulation.move_player, /tp).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_move_player.py"""
import logging
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import body_report as R, terrain  # noqa: E402
from ds.world.body_report import BodyTracker, HeightMap  # noqa: E402

OLD, NEW = (-282000.0, -89200.0, 15.0), (-267000.0, -89200.0, 900.0)
EYE = R.EYE_PIVOT_ABOVE_BODY + R.EYE_ARM                  # 320: a level look


def up(place, by=EYE):
    return place[0], place[1], place[2] + by


def standing(first_person=True):
    """A tracker whose body has stood at OLD for long enough to be sent."""
    t = BodyTracker(HeightMap(os.path.join(tempfile.mkdtemp(), "h.json")))
    t.note_sent(OLD)
    for i in range(12):
        t.feed_camera(up(OLD, EYE if first_person else R.CAMERA_ABOVE_BODY), now=10.0 + i * 0.4, rotation=(0.0, 0.0, 0.0))
    assert t.first_person is first_person
    t.linked_frame = 5
    return t


def test_the_old_place_is_forgotten():
    t = standing()
    assert t.jump(NEW, now=15.0) and t.teleports == 1 and t.linked_frame is None
    assert not t.jump(OLD, now=15.1) and t.teleports == 1              # one at a time
    for i in range(20):                                                # reports from before the jump, for 8 seconds
        now = 15.2 + i * 0.4
        assert t.feed_camera(up(OLD), now=now, rotation=(0.0, 0.0, 0.0)) is False
        assert t.to_send(now=now) is None and t.resting_at(0.0, now=now) is None and not t.view_at_body()
    assert t.feed_camera(up(NEW), now=24.0, rotation=(0.0, 0.0, 0.0)) is True
    assert t.view_at_body() and t.jumping is None and t.first_person is True
    assert max(abs(a - b) for a, b in zip(t._body_from_camera(), NEW)) < 0.01
    t.linked_frame = 900
    assert t.to_send(now=30.0) is None                                 # it rests where the game was told
    t.feed_camera(up((NEW[0] + 400.0, *NEW[1:])), now=31.0, rotation=(0.0, 0.0, 0.0))
    assert t.to_send(now=34.0) == (NEW[0] + 400.0, *NEW[1:])           # and is followed from there as ever


def test_heights_in_the_air_are_not_kept():
    t = standing()
    t.jump(NEW, now=15.0)
    t.feed_camera(up((NEW[0], NEW[1], NEW[2] + 30.0)), now=16.0, rotation=(0.0, 0.0, 0.0))
    assert t.to_send(now=19.0) is not None and t.heights.at(*NEW[:2]) is None


def test_a_short_jump_and_one_that_never_comes():
    t = standing()
    near = (OLD[0] + 500.0, *OLD[1:])
    t.jump(near, now=15.0)
    assert t.feed_camera(up(OLD), now=15.2) is False                   # 5 m away, but it is the old place
    assert t.feed_camera(up(near), now=15.6) is True
    t = standing()
    t.jump(NEW, now=15.0)
    assert t.feed_camera(up(OLD), now=15.0 + R.JUMP_SECONDS) is False
    assert t.feed_camera(up(OLD), now=15.1 + R.JUMP_SECONDS) is True and t.linked_frame == 0
    assert t.to_send(now=20.0 + R.JUMP_SECONDS) == OLD                 # where it really stands


def test_a_change_of_view_or_a_crouch_on_the_way():
    t = standing(first_person=False)
    t.jump(NEW, now=15.0)
    t.feed_view(True, now=15.5)                                        # as when somebody gets up over there
    t.feed_camera(up(NEW, R.CAMERA_ABOVE_BODY), now=16.0, rotation=(0.0, 0.0, 0.0))
    assert t.first_person is False and t.resting_at(0.0, now=16.0) is None
    t.feed_camera(up(NEW), now=16.4, rotation=(0.0, 0.0, 0.0))
    assert t.first_person is True and abs(t._body_from_camera()[2] - NEW[2]) < 0.01
    t = standing(first_person=False)
    t.jump(NEW, now=15.0)
    t.feed_crouch(True)
    t.feed_camera(up(NEW, R.CAMERA_ABOVE_BODY - R.CROUCH_DROP), now=16.0)
    assert t.crouched and abs(t._body_from_camera()[2] - NEW[2]) < 0.01


def test_a_new_join_begins_at_zero():
    t = standing()
    t.jump(NEW, now=15.0)
    t.new_join()
    assert (t.teleports, t.put_at, t.jumping) == (0, None, None) and t.jump(NEW) is False


def entries_of(world):
    """Every Movement entry of the body from now on, read back: (frame, date, members) or None for "nothing new"."""
    from ds.unreal.bitio import BitReader
    from ds.world import producer as P
    out, make = [], world.player.bucket_payloads[P.MOVEMENT_BUCKET]

    def noted(frame):
        w = make(frame)
        r = BitReader(w.to_bytes(), w.num_bits)
        if not r.read_bit():
            out.append(None)
            return w
        back = P.read_packed_u32(r)
        size = r.read_bits(8 * (r.read_bit() + 1))
        out.append((frame, back, P.read_movement_entry([r.read_bit() for _ in range(size)])))
        return w
    world.player.bucket_payloads[P.MOVEMENT_BUCKET] = noted
    return out


def test_through_the_whole_server():
    from tests.test_rejoin import Clock, Game, new_server, play_a_while, view_call     # clears the ALTA_ settings
    from ds import normal_start
    from ds.world import producer as P
    before = dict(os.environ)
    normal_start.apply()
    try:
        with Clock() as clock:
            server = new_server()
            server.body_tracker.heights = server.world.heights = HeightMap(os.path.join(tempfile.mkdtemp(), "h.json"))
            game = Game(server, 50001).join()
            commands, start = server.commands, server.body_location
            assert "right now" in commands.run("tp", "start")                  # not in the world yet
            sent = entries_of(server.world)
            report = lambda place: game.call(*view_call(*up(place)))
            report(start)
            play_a_while(server, game, clock, 26, seconds=4.0)
            assert sent[0] and all("TeleportIndex" not in e[2] for e in sent if e)      # as before, until somebody is moved
            assert sent[-1] is None

            sent.clear()
            place = (start[0] + 15000.0, start[1], 700.0)
            said = commands.run("tp", "%f %f %f" % place)
            assert said.startswith("You are moved 150 m"), said
            assert server.world.player.position == place and server.health.current == 100.0
            report(start)                                                      # still on its way
            play_a_while(server, game, clock, 300, seconds=2.0)
            assert server.world.player.position == place                       # the old report did not count
            assert len(sent) == 60 and all(sent), "the new place goes out in every message until the game is there"
            for _frame, back, entry in sent:
                assert back == 0 and entry["TeleportIndex"] == 1 and entry["ControllerId"] == server.controller_id
                assert math.dist(entry["TransformLocation"], place) < 0.1
            sent.clear()
            report(place)
            play_a_while(server, game, clock, 500, seconds=4.0)
            told = [e for e in sent if e]
            assert 14 <= len(told) <= 17 and sent[-1] is None, len(told)       # 30 frames more (two a message), then nothing
            assert server.health.current == 100.0                              # no fall

            sent.clear()                                                       # walks on and stands: told with the same number
            walked = (place[0] + 300.0, place[1], place[2])
            report(walked)
            play_a_while(server, game, clock, 800, seconds=3.0)
            told = [e for e in sent if e]
            assert told and all(e[2]["TeleportIndex"] == 1 and math.dist(e[2]["TransformLocation"], walked) < 0.1 for e in told)

            sent.clear()
            assert "You are moved 153 m" in commands.run("tp", "back")
            play_a_while(server, game, clock, 1000, seconds=0.5)
            assert all(e[2]["TeleportIndex"] == 2 and math.dist(e[2]["TransformLocation"], start) < 0.1 for e in sent)
            report(start)
            play_a_while(server, game, clock, 1100, seconds=3.0)
            assert sent[-1] is None

            sent.clear()                                                       # with W held: let go as soon as he is there
            assert "You are moved" in commands.run("tp", "%f %f %f" % place)
            feed = server.body_anim.feed_input
            server.body_anim.feed_input = lambda keys, x, y, in_window=False: feed(keys, 1.0, 0.0, in_window)
            play_a_while(server, game, clock, 1400, seconds=0.5)
            assert all(sent), "until the game is there it is sent all the same"
            report(place)
            sent.clear()
            play_a_while(server, game, clock, 1500, seconds=1.0)
            assert 2 <= sum(map(bool, sent)) <= 4 and sent[-1] is None, sum(map(bool, sent))
            assert P.MOVEMENT_BUCKET in server.world.player.bucket_payloads and not server.world_errors
    finally:
        os.environ.clear()
        os.environ.update(before)
        P.ANNOUNCED.clear()


def test_the_command():
    from tests.test_commands import START, at_work, game
    from ds.world.commands import OVER_THE_MAP
    with at_work():
        ds, c = game()
        went = []
        assert "right now" in c.answer("/tp 100")                              # no game to tell
        ds.world.move_body = lambda place: went.append(place) or True
        assert "not moved yet" in c.answer("/tp back") and "metres ahead" in c.answer("/tp") and not went
        ground = terrain.land()
        if ground is not None:
            yaw = next(y for y in range(0, 360, 15) if ground.usable(START[0] + 15000 * math.cos(math.radians(y)),
                                                                     START[1] + 15000 * math.sin(math.radians(y))))
            c.look(0.0, yaw)
            assert "moved 150 m" in c.answer("/tp 150") or abs(went[-1][2] - START[2]) > 1000
            assert abs(math.dist(went[-1][:2], START[:2]) - 15000) < 1
            assert abs(went[-1][2] - ground.at(*went[-1][:2]) - OVER_THE_MAP) < 0.01
            assert "moved" in c.answer("/tp back") and went[-1] == START
            wet = next(y for y in range(0, 360, 5) if not ground.usable(START[0] + 60000 * math.cos(math.radians(y)),
                                                                        START[1] + 60000 * math.sin(math.radians(y))))
            c.look(0.0, wet)
            count = len(went)
            assert "water" in c.answer("/tp 600") and len(went) == count
        ds.world.health.damage(100.0, "test")
        assert "get up first" in c.answer("/tp start")
    print("/tp: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR)
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
    print("all move tests passed")
