"""Tests for ds/world/npc.py (the path mover for server-owned animals and NPCs).

Run from alta-local-server:  PYTHONPATH=. .venv/Scripts/python.exe tests/test_npc.py
"""
import math
import sys

from ds.world import npc
from ds.world.npc import FRAME_SECONDS, PathMover, between, standing
from ds.world.producer import encode_movement_bucket, encode_movement_entry, read_movement_entry

A = (1000.0, 2000.0, 50.0)
B = (1600.0, 2000.0, 80.0)        # 600 units east of A, 30 higher


def close(x, y, tol=1e-3):
    return abs(x - y) <= tol


def test_standing():
    m = standing(A, yaw=135.0)
    for frame in (0, 1, 500, 100000):
        p = m.at(frame)
        assert p.location == A and p.rotation == (0.0, 135.0, 0.0)
        assert p.velocity == (0.0, 0.0, 0.0) and not p.moving
    assert m.cycle_seconds == 0.0


def test_walk_there_and_back():
    m = between(A, B, speed=150.0, wait_seconds=2.0, turn_rate=90.0)
    # 4 s walk, 2 s wait, 2 s turn (180 degrees at 90 a second), and the same back: 16 s a round
    assert close(m.cycle_seconds, 16.0)
    f = lambda seconds: round(seconds / FRAME_SECONDS)
    p = m.at(0)
    assert p.location == A and close(p.yaw, 0.0) and not p.moving
    p = m.at(f(2.0))                                    # half way out
    assert close(p.location[0], 1300.0, 2.5) and close(p.location[1], 2000.0) and close(p.location[2], 65.0, 0.2)
    assert p.moving and close(p.velocity[0], 150.0) and close(p.velocity[1], 0.0) and close(p.yaw, 0.0)
    p = m.at(f(5.0))                                    # waiting at B, still facing east
    assert p.location == B and not p.moving and close(p.yaw, 0.0)
    p = m.at(f(7.0))                                    # half way through the turn
    assert p.location == B and not p.moving and close(abs(p.yaw), 90.0, 1.5)
    p = m.at(f(10.0))                                   # half way back, facing west
    assert close(p.location[0], 1300.0, 2.5) and p.moving and close(abs(p.yaw), 180.0)
    assert close(p.velocity[0], -150.0)
    p = m.at(f(16.0) + f(2.0))                          # second round, the same place as at 2 s
    assert close(p.location[0], 1300.0, 2.5) and p.moving and close(p.yaw, 0.0)


def test_speed_is_steady_and_no_jumps():
    m = between(A, B, speed=150.0)
    prev = m.at(0)
    for p in m.frames(1, round(2 * m.cycle_seconds / FRAME_SECONDS)):
        step = math.dist(p.location[:2], prev.location[:2])     # the speed is the speed over the ground
        assert step <= 150.0 * FRAME_SECONDS * 1.01 + 1e-6, (p.frame, step)
        turn = abs(npc._wrap_degrees(p.yaw - prev.yaw))
        assert turn <= 120.0 * FRAME_SECONDS * 1.01 + 1e-6, (p.frame, turn)
        prev = p


def test_pure_function_of_the_frame():
    m = between(A, B)
    order = [900, 3, 12345, 3, 900]
    got = [m.at(f) for f in order]
    assert got[0] == got[4] and got[1] == got[3]


def test_once_stops_at_the_end():
    m = PathMover([A, B], 300.0, loop="once")
    assert close(m.cycle_seconds, 2.0)
    p = m.at(100000)
    assert p.location == B and not p.moving and close(p.yaw, 0.0)


def test_circle_and_start_frame():
    c = (1600.0, 2600.0, 80.0)
    m = PathMover([A, B, c], 300.0, loop="circle", wait_seconds=0.0, start_frame=1000)
    assert m.at(10).location == A and not m.at(10).moving        # before it starts
    assert m.at(1000).location == A
    p = m.at(1000 + round(1.0 / FRAME_SECONDS))
    assert p.moving and close(p.location[0], 1300.0, 5.0)
    # one round ends where it began
    end = m.at(1000 + round(m.cycle_seconds / FRAME_SECONDS))
    assert math.dist(end.location, A) < 300.0 * FRAME_SECONDS * 2


def test_ground_height_function():
    m = between(A, B, height=lambda x, y: x / 10.0)
    p = m.at(round(2.0 / FRAME_SECONDS))
    assert close(p.location[2], p.location[0] / 10.0)


def test_five_messages_a_second():
    """One entry a message, a message every 0.2 s (12 or 13 frames): the creature moves at most
    speed * 0.2 between two entries, so a straight blend between them stays on the path."""
    m = between(A, B, speed=150.0)
    frames = [round(i * 0.2 / FRAME_SECONDS) for i in range(0, 200)]
    prev = m.at(frames[0])
    for f in frames[1:]:
        p = m.at(f)
        assert math.dist(p.location[:2], prev.location[:2]) <= 150.0 * (f - prev.frame) * FRAME_SECONDS + 1e-6
        prev = p


def test_goes_into_a_movement_entry():
    m = between(A, B)
    p = m.at(round(2.0 / FRAME_SECONDS))
    sub = encode_movement_entry(**p.movement_args())
    bits = [(sub.to_bytes()[i >> 3] >> (i & 7)) & 1 for i in range(sub.num_bits)]
    back = read_movement_entry(bits)
    for want, got in zip(p.location, back["TransformLocation"]):
        assert close(want, got, 0.01)
    for want, got in zip(p.rotation, back["TransformRotator"]):
        assert close(want, got, 0.01)
    assert encode_movement_bucket(frame_offset=0, **p.movement_args()).num_bits > sub.num_bits


def test_bad_arguments():
    for bad in (lambda: PathMover([]), lambda: PathMover([A, B], 0.0), lambda: PathMover([A, B], loop="x"),
                lambda: PathMover([A, (1.0, 2.0)]), lambda: list(between(A, B).frames(0, 5, 0))):
        try:
            bad()
        except ValueError:
            continue
        raise AssertionError("expected ValueError")


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"{len(tests)} tests passed")
    sys.exit(0)
