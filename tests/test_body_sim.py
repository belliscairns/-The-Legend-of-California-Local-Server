"""Standalone tests for ds.world.body_sim (no pytest; run as a script).

    PYTHONPATH=. .venv/Scripts/python.exe tests/test_body_sim.py
"""
from __future__ import annotations

import glob
import math
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ds.world.body_sim import (  # noqa: E402
    BodySim, InputCommand, load_commands, replay, yaw_counts_to_deg,
)

# Coast start (brief): the body lands here at z ~= 14.8.
START = (-282038.0, -89212.0, 14.8)
YAW90_RAW = 16384   # 90 deg in 16-bit angle counts (65536 == 360)

_checks = 0


def ok(cond, msg):
    global _checks
    _checks += 1
    if not cond:
        print(f"  FAIL: {msg}")
        raise AssertionError(msg)
    print(f"  ok: {msg}")


def _cmd(frame, tx=0, ty=0, yaw=0):
    return InputCommand(frame=frame, throttle_x=tx, throttle_y=ty, yaw_raw=yaw)


def test_units():
    ok(abs(yaw_counts_to_deg(YAW90_RAW) - 90.0) < 1e-6, "16384 counts == 90 deg")
    ok(abs(yaw_counts_to_deg(-YAW90_RAW) + 90.0) < 1e-6, "-16384 counts == -90 deg")


def test_parse_nested_jsonl():
    obj = {"Frame": {"Value": 42},
           "Input": {"Buttons": [2048, 0, 256], "RotationYaw": 16384,
                     "RotationPitch": 100, "ThrottleX": 127, "ThrottleY": 0,
                     "ThrottleZ": 0}}
    c = InputCommand.from_jsonl(obj)
    ok(c.frame == 42, "frame parsed from Frame.Value")
    ok(c.throttle_x == 127 and c.buttons == (2048, 0, 256), "throttle/buttons parsed")
    ok(c.yaw_raw == 16384, "yaw parsed from nested Input")


def test_standing_still_does_not_move():
    sim = BodySim()
    sim.reset(*START)
    for f in range(1, 50):
        sim.feed(_cmd(f))               # all zero input
    s = sim.state()
    ok(abs(s.x - START[0]) < 1e-9 and abs(s.y - START[1]) < 1e-9,
       "zero input => no position change (no bounce)")
    ok(abs(s.z - START[2]) < 1e-9, "zero input => z held at landed height")


def test_walk_forward_increases_x():
    sim = BodySim(walk_speed_cms=600.0)
    sim.reset(*START, yaw_deg=0.0)
    for f in range(1, 21):
        sim.feed(_cmd(f, tx=127, yaw=0))
    s = sim.state()
    ok(s.x > START[0] + 1.0, "W with yaw 0 moves +X")
    ok(abs(s.y - START[1]) < 1e-6, "W with yaw 0 keeps Y")


def test_yaw_steers_direction():
    sim = BodySim(walk_speed_cms=600.0)
    sim.reset(*START, yaw_deg=0.0)
    for f in range(1, 21):
        sim.feed(_cmd(f, tx=127, yaw=YAW90_RAW))   # face +90 deg, walk forward
    s = sim.state()
    ok(s.y > START[1] + 1.0, "W facing 90deg moves +Y")
    ok(abs(s.x - START[0]) < 1e-3, "W facing 90deg keeps X")


def test_strafe_moves_sideways():
    sim = BodySim(walk_speed_cms=600.0)
    sim.reset(*START, yaw_deg=0.0)
    for f in range(1, 21):
        sim.feed(_cmd(f, ty=127, yaw=0))
    s = sim.state()
    ok(s.y > START[1] + 1.0, "strafe (ThrottleY) with yaw 0 moves +Y")
    ok(abs(s.x - START[0]) < 1e-6, "strafe keeps X")


def test_ground_height_hook():
    sim = BodySim(ground_height=lambda x, y: 123.5)
    sim.reset(*START)
    s = sim.feed(_cmd(1, tx=127))
    ok(abs(s.z - 123.5) < 1e-9, "z comes from the injected ground sampler")


def test_state_for_frame_snapshot():
    sim = BodySim()
    sim.reset(*START)
    sim.feed(_cmd(5, tx=127))
    sim.feed(_cmd(9, tx=127))
    s5 = sim.state_for_frame(5)
    s7 = sim.state_for_frame(7)   # nearest <= 7 is frame 5
    ok(s5.frame == 5, "snapshot at frame 5")
    ok(s7.frame == 5, "frame 7 falls back to nearest recorded (5)")


def _find_run():
    here = os.path.dirname(__file__)
    pref = os.path.join(here, "..", "logs", "respond-20261221-202727", "client_inputs.jsonl")
    if os.path.isfile(pref):
        return os.path.abspath(pref)
    hits = sorted(glob.glob(os.path.join(here, "..", "logs", "*", "client_inputs.jsonl")))
    return os.path.abspath(hits[-1]) if hits else None


def test_recorded_run_replays_and_moves():
    path = _find_run()
    ok(path is not None, "a client_inputs.jsonl run folder exists")
    cmds = load_commands(path)
    ok(len(cmds) > 0, f"loaded {len(cmds)} recorded commands")
    final = replay(cmds, START)
    # A real run holds W for some frames, so the body must have left the start.
    moved = math.hypot(final.x - START[0], final.y - START[1])
    pressed = any(c.throttle_x or c.throttle_y for c in cmds)
    if pressed:
        ok(moved > 1.0, f"body moved {moved:.1f} cm over the recorded run")
    else:
        ok(moved < 1e-6, "no throttle in this run => body stayed put")


TESTS = [
    test_units, test_parse_nested_jsonl, test_standing_still_does_not_move,
    test_walk_forward_increases_x, test_yaw_steers_direction,
    test_strafe_moves_sideways, test_ground_height_hook,
    test_state_for_frame_snapshot, test_recorded_run_replays_and_moves,
]

if __name__ == "__main__":
    failed = 0
    for t in TESTS:
        print(t.__name__)
        try:
            t()
        except AssertionError:
            failed += 1
        except Exception as e:  # noqa: BLE001
            print(f"  ERROR: {e}")
            failed += 1
    print(f"\n{_checks} checks, {failed} failing test(s)")
    if failed:
        sys.exit(1)
    print("all body_sim tests passed")
