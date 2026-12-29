"""The body seen from outside (its shadow in first person) while the player stands, looks around or lies on the ground."""
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds import normal_start  # noqa: E402
from ds.world import body_report, downed as D, producer as P  # noqa: E402

START = (-282000.0, -89200.0)


def _tracker(first_person=True):
    t = body_report.BodyTracker(body_report.HeightMap(os.devnull + ".none"))
    t.note_sent((0.0, 0.0, 100.0))
    t.first_person = first_person
    return t


def _eye(t, now, pitch, yaw, body=(0.0, 0.0, 100.0)):
    dx, dy, dz = body_report.eye_offset((pitch, yaw, 0.0)) if t.first_person else (0.0, 0.0, body_report.CAMERA_ABOVE_BODY)
    t.feed_camera((body[0] + dx, body[1] + dy, body[2] + dz), now=now, rotation=(pitch, yaw, 0.0))


def test_looking_around_is_standing():
    t = _tracker()
    for i in range(9):
        _eye(t, 10.0 + i * 0.25, -40.0 + 5 * i, 20.0 * i)
    assert t.resting_at(0.3, 12.0) is None, "without `looking` the swinging eye is a moving body, as before"
    where = t.resting_at(0.3, 12.0, looking=True)
    assert where is not None and math.dist(where, (0.0, 0.0, 100.0)) < 0.1
    for i in range(9):                                       # a slow step sideways while looking around is no rest
        _eye(t, 12.25 + i * 0.25, 5.0 * i, 10.0 * i, body=(3.0 * i + 3.0, 0.0, 100.0))
        assert t.resting_at(0.3, 12.25 + i * 0.25, looking=True) is None
    t = _tracker(first_person=False)                         # from outside the reported point does not swing: nothing changes
    for i in range(9):
        _eye(t, 10.0 + i * 0.25, 0.0, 20.0 * i, body=(5.0 * i, 0.0, 100.0))
    assert t.resting_at(0.3, 12.0, looking=True) is None


def _session(play, **settings):
    """A stand-in game joins as a normal start sets it up. -> [(server time, place, has a pose)] of the body's entries."""
    from tests.test_rejoin import Clock, Game, new_server
    before, sent, real = dict(os.environ), [], P.encode_movement_bucket
    normal_start.apply()
    os.environ.update(settings)
    with Clock() as clock:
        def noted(where, *args, pose=None, **more):
            if "teleport_index" in more:                     # only the player's own body sends it
                sent.append((clock.now, tuple(where), pose is not None))
            return real(where, *args, pose=pose, **more)
        P.encode_movement_bucket = noted
        try:
            server = new_server()
            play(server, Game(server, 50001).join(), clock)
        finally:
            P.encode_movement_bucket = real
            os.environ.clear()
            os.environ.update(before)
            P.ANNOUNCED.clear()
    return sent


def _lies(sent_from):
    """The player walks 3 m on, stops, and falls half a second later. Notes the time of the fall, the end and the phases."""
    from tests.test_rejoin import play_a_while, view_call

    def play(server, game, clock):
        game.call(*view_call(*START, 420.0))
        play_a_while(server, game, clock, 26, seconds=2.5)
        game.call(*view_call(START[0] + 300.0, START[1], 420.0))
        play_a_while(server, game, clock, 200, seconds=0.5)
        server.health.damage(100.0, "test")
        sent_from["fell"] = clock.now
        for n in range(24):                                  # the view goes outside, and stays there
            game.call(*view_call(START[0] + 300.0, START[1], 260.0))
            play_a_while(server, game, clock, 240 + 20 * n, seconds=0.25)
        assert server.health.downed.phase == D.BLEEDING
        sent_from["end"] = clock.now
    return play


def test_no_place_while_the_player_lies_there():
    for quiet in ("0", "1"):
        when = {}
        sent = _session(_lies(when), ALTA_DOWNED="1", ALTA_POSE="1", ALTA_DOWNED_QUIET=quiet)
        down = [t - when["fell"] for t, _where, _pose in sent if when["fell"] < t <= when["end"]]
        if quiet == "0":
            assert down, "the fault: the place goes out while the body lies there"
        else:
            assert not down, down[:5]


def test_a_standing_player_gets_the_pose_in_first_person():
    from tests.test_rejoin import play_a_while, view_call

    def play(server, game, clock):
        game.call(*view_call(*START, 420.0))
        play_a_while(server, game, clock, 26, seconds=4.0)
        assert server.body_tracker.first_person
        assert server.body_anim.posing is (os.environ["ALTA_POSE"] == "1")
        if server.body_anim.posing:
            server.riding = type("Riding", (), {"path": object(), "feed": lambda *a, **k: None, "live_state": lambda s, n, st: st,
                                                "with_part": lambda s, i, b: i, "at": lambda *a: None})()
            play_a_while(server, game, clock, 300, seconds=0.2)
            assert not server.body_anim.posing, "in the saddle the body does not stand"
            server.riding = None
    assert any(pose for _t, _where, pose in _session(play, ALTA_POSE="1"))
    assert not any(pose for _t, _where, pose in _session(play, ALTA_POSE="0"))


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
