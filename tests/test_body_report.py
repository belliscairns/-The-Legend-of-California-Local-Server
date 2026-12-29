"""Body tracker (ds/world/body_report.py): the camera call is decoded, and a rest position is sent once."""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.unreal.bitio import BitWriter
from ds.world.body_report import BodyTracker, HeightMap, read_spectator_location, REPEAT_MESSAGES, CAMERA_ABOVE_BODY


def _heights():
    import tempfile
    return HeightMap(os.path.join(tempfile.mkdtemp(), "h.json"))      # never the real record


def test_spectator_location_is_three_doubles_after_one_bit():
    w = BitWriter()
    w.write_bit(1)
    for b in struct.pack("<3d", -282037.5, -89212.25, 174.5):
        w.write_bits(b, 8)
    w.write_bit(1); w.write_bits(0, 3)
    assert w.num_bits == 197
    assert read_spectator_location(w.to_bytes(), w.num_bits) == (-282037.5, -89212.25, 174.5)
    assert read_spectator_location(b"\x00" * 25, 197) is None        # "was sent" bit clear
    assert read_spectator_location(b"\x01", 8) is None               # too short


def test_rest_position_is_sent_once_after_standing_still():
    t = BodyTracker(_heights())
    t.note_sent((0.0, 0.0, 300.0))
    rest = {"x": 500.0, "y": 0.0, "z": 15.0, "vx": 0.0, "vy": 0.0, "vz": 0.0, "mode": 9}
    t.feed(dict(rest, vx=600.0), now=10.0)
    assert t.to_send(now=10.1) is None                # moving: nothing
    t.feed(rest, now=11.0)
    assert t.to_send(now=11.5) is None                # not still for long enough
    t.feed(rest, now=13.1)
    got = [t.to_send(now=13.1 + i * 0.016) for i in range(REPEAT_MESSAGES + 2)]
    assert got[:REPEAT_MESSAGES] == [(500.0, 0.0, 15.0)] * REPEAT_MESSAGES, got
    assert got[REPEAT_MESSAGES:] == [None, None], got  # then quiet: the game already has it
    t.feed(rest, now=14.0)
    assert t.to_send(now=14.0) is None


def test_falling_or_stale_reports_send_nothing():
    t = BodyTracker(_heights())
    t.feed({"x": 1.0, "y": 2.0, "z": 3.0, "mode": 3}, now=0.0)       # Falling
    assert t.to_send(now=5.0) is None
    t.feed({"x": 1.0, "y": 2.0, "z": 3.0, "mode": 9}, now=6.0)
    assert t.to_send(now=20.0) is None                # the bridge went quiet: do not act on old data


def test_walking_reports_become_ground_heights_and_are_kept():
    import tempfile
    path = os.path.join(tempfile.mkdtemp(), "h.json")
    h = HeightMap(path)
    t = BodyTracker(h)
    t.feed({"x": 120.0, "y": -30.0, "z": 15.2, "vx": 600.0, "mode": 9}, now=1.0)     # walking: a sample
    t.feed({"x": 900.0, "y": -30.0, "z": 400.0, "vz": -300.0, "mode": 3}, now=1.1)    # falling: not one
    assert h.at(120.0, -30.0) == 15.2 and h.at(130.0, -20.0) == 15.2
    assert h.at(900.0, -30.0) is None
    h.save()
    assert HeightMap(path).at(120.0, -30.0) == 15.2           # read back in the next run


def test_the_games_own_report_stands_in_without_the_bridge():
    import tempfile
    t = BodyTracker(HeightMap(os.path.join(tempfile.mkdtemp(), "h.json")))
    t.note_sent((0.0, 0.0, 300.0))
    t.feed_camera((0.0, 0.0, 0.0), now=0.0)                    # before the world is up: ignored
    assert t.latest is None
    for i in range(8):                                         # 2.5 reports a second from the same place
        t.feed_camera((500.0, 40.0, 175.0), now=10.0 + i * 0.4)
    assert t.to_send(now=12.9) == (500.0, 40.0, 175.0 - CAMERA_ABOVE_BODY)
    assert t.heights.at(500.0, 40.0) == 15.0                   # and that place is now a known ground height
    t.feed_camera((900.0, 40.0, 175.0), now=13.2)              # moved: nothing until it settles again
    for _ in range(REPEAT_MESSAGES):
        t.to_send(now=13.2)
    assert t.to_send(now=13.3) is None
    assert t.to_send(now=15.3) == (900.0, 40.0, 175.0 - CAMERA_ABOVE_BODY)   # silence counts as standing still


def test_the_first_person_eye_is_turned_back_into_the_body():
    # SEEN, run 013128, before any step was taken: start place, then (location, look) pairs the game reported.
    start = (-282037.5, -89212.25, 14.8)
    t = BodyTracker(_heights())
    t.note_sent(start)
    t.feed_camera((-282037.5, -89212.2, 334.7), now=1.0, rotation=(0.0, 0.0, 0.0))
    assert t.first_person is True
    t.feed_camera((-282066.2, -89203.6, 327.8), now=1.4, rotation=(25.27, 343.43, 0.0))      # looking up
    body = t._body_from_camera()
    assert max(abs(a - b) for a, b in zip(body, start)) < 0.8, body
    # the older view point, 160 above the body, whatever the look
    t = BodyTracker(_heights())
    t.note_sent(start)
    t.feed_camera((-282037.5, -89212.2, 174.7), now=1.0, rotation=(-20.0, 90.0, 0.0))
    assert t.first_person is False and abs(t._body_from_camera()[2] - 14.7) < 0.01


def test_looking_around_on_the_spot_sends_nothing():
    from ds.world.body_report import eye_offset
    body = (500.0, 40.0, 15.0)
    t = BodyTracker(_heights())
    t.note_sent(body)
    for i, look in enumerate([(0.0, 0.0, 0.0), (-30.0, 120.0, 0.0), (40.0, 250.0, 0.0)]):
        eye = tuple(b + o for b, o in zip(body, eye_offset(look)))
        t.feed_camera(eye, now=10.0 + 5 * i, rotation=look)
        assert t.to_send(now=13.0 + 5 * i) is None, look       # the body is where the game already has it


def test_a_crouched_body_stays_on_the_ground():
    import tempfile
    t = BodyTracker(HeightMap(os.path.join(tempfile.mkdtemp(), "h.json")))
    t.note_sent((-281076.3, -89207.3, 23.1))
    at = lambda z, now: t.feed_camera((-281076.3, -89207.3, z), now=now)      # the heights of run 040431
    near = lambda got: got is not None and abs(got[2] - 23.1) < 0.05
    at(183.1, 1.0)
    at(183.1, 1.3)
    assert near(t.resting_at(0.3, now=1.31))
    t.feed_crouch(True)
    assert t.resting_at(0.0, now=1.4) is None                  # the key is down, the report still shows it standing
    at(134.8, 1.6)
    assert t.resting_at(0.3, now=1.7) is None                  # on its way down
    at(133.1, 1.85)
    at(133.1, 2.2)
    assert near(t.resting_at(0.3, now=2.2))                    # was 50 lower: underground
    assert t.to_send(now=4.5) is None                          # and still the place the game was already told
    t.feed_crouch(False)
    assert t.resting_at(0.0, now=4.6) is None
    at(180.1, 4.7)
    at(183.1, 5.0)
    assert near(t.resting_at(0.3, now=5.4))
    t.feed_crouch(True)                                        # a tap shorter than the time between two reports
    t.feed_crouch(False)
    assert near(t.resting_at(0.3, now=5.6))


def test_a_place_that_does_not_hold_is_not_sent_for_ever():
    t = BodyTracker(_heights())
    t.note_sent((0.0, 0.0, 15.0))
    t.feed_camera((0.0, 0.0, 175.0), now=0.0)
    sent, x = 0, 500.0
    for i in range(12):                                        # 48 s; the body slides 20 units after a correction
        now = 10.0 + 4 * i
        t.feed_camera((x, 0.0, 175.0), now=now)
        if t.to_send(now=now + 2.5) is not None:
            sent, x = sent + 1, x + 20.0
        for k in range(REPEAT_MESSAGES):
            t.to_send(now=now + 2.6 + k * 0.2)
    assert 2 <= sent <= 4, sent                                # two per half minute; it was all 12 before


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
