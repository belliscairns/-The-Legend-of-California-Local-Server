"""A small path mover for server-owned animals and NPCs.

It answers one question for any server frame: where is the creature, which way does it face and how fast
is it going. It is a pure function of the frame number (no state is kept between calls), so the world
loop may ask for any frame, in any order, and two calls for the same frame always agree.

What the numbers are for (emulator_out/ghidra/out/step6/g5npc/NOTES.md):
  * location and rotation go into the creature's Movement entry (bucket 1), members TransformLocation and
    TransformRotator of Alta::FNSMovementEntry, with producer.encode_movement_bucket(location=...,
    rotation=..., frame_offset=0). The rotation is an FRotator3f: (pitch, yaw, roll) in degrees.
  * the client does not simulate an entity that is not its own. It keeps the entries it gets in a history
    (53 entries an entity) and draws the entity at a read time a little behind the newest entry, blending
    the two entries around that time in a straight line. So one entry a message is enough, also at five
    messages a second: the path is drawn smoothly, corners are cut by at most one message interval.
  * velocity is not a member of the Movement entry itself. It is a member of the optional MovementState
    (Alta::FSharedMovementState.Velocity), which the server does not send yet. It is returned here so the
    caller has it when that part of the entry is written.

Units: Unreal units (centimetres), degrees, server frames of FRAME_SECONDS each (62.5 a second).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Iterator, Sequence

FRAME_SECONDS = 0.016          # one server frame (62.5 a second), the same clock the world messages use

Vec3 = tuple[float, float, float]


@dataclass(frozen=True)
class Pose:
    """One sample of a creature: what the server sends for it at `frame`."""
    frame: int
    location: Vec3
    rotation: Vec3              # (pitch, yaw, roll) in degrees, the order of FRotator3f
    velocity: Vec3              # units a second
    moving: bool

    @property
    def yaw(self) -> float:
        return self.rotation[1]

    def movement_args(self) -> dict:
        """Keyword arguments for producer.encode_movement_bucket / encode_movement_entry."""
        return {"location": self.location, "rotation": self.rotation}


def _wrap_degrees(a: float) -> float:
    """An angle in (-180, 180]."""
    a = math.fmod(a, 360.0)
    if a > 180.0:
        a -= 360.0
    elif a <= -180.0:
        a += 360.0
    return a


def _yaw_of(a: Vec3, b: Vec3, fallback: float) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return fallback
    return math.degrees(math.atan2(dy, dx))


@dataclass(frozen=True)
class _Leg:
    kind: str                   # "walk", "turn" or "wait"
    start: float                # seconds from the start of the cycle
    seconds: float
    a: Vec3
    b: Vec3
    yaw_a: float
    yaw_b: float


class PathMover:
    """Walks a list of points at a steady speed, turning on the spot at each point.

    points       two or more (x, y, z) points. One point gives a creature that stands still.
    speed        walking speed, units a second (a slow deer walk is about 120 to 180).
    turn_rate    degrees a second for the turn on the spot at a point.
    wait_seconds how long it stands at each point before it turns (the idle between walks).
    loop         "pingpong": there and back along the same points. "circle": last point back to the first.
                 "once": walk to the last point and stay there.
    start_frame  the server frame at which the creature is at points[0].
    yaw          the facing while it has never moved (one point, or before start_frame).
    height       optional ground height function (x, y) -> z. Without it z is blended along each leg.
    """

    def __init__(self, points: Sequence[Vec3], speed: float = 150.0, *, turn_rate: float = 120.0,
                 wait_seconds: float = 2.0, loop: str = "pingpong", start_frame: int = 0,
                 yaw: float = 0.0, height: Callable[[float, float], float] | None = None) -> None:
        if not points:
            raise ValueError("a path needs at least one point")
        if speed <= 0 or turn_rate <= 0:
            raise ValueError("speed and turn_rate must be above zero")
        if wait_seconds < 0:
            raise ValueError("wait_seconds cannot be negative")
        if loop not in ("pingpong", "circle", "once"):
            raise ValueError("loop must be pingpong, circle or once")
        self.points = [tuple(float(v) for v in p) for p in points]
        for p in self.points:
            if len(p) != 3:
                raise ValueError("a point is (x, y, z)")
        self.speed = float(speed)
        self.turn_rate = float(turn_rate)
        self.wait_seconds = float(wait_seconds)
        self.loop = loop
        self.start_frame = int(start_frame)
        self.height = height
        self._first_yaw = _wrap_degrees(float(yaw))
        self._legs, self._cycle = self._build()

    # --- the timetable -------------------------------------------------------
    def _route(self) -> list[Vec3]:
        pts = self.points
        if len(pts) == 1:
            return list(pts)
        if self.loop == "pingpong":
            return pts + pts[-2::-1]            # A B C B A
        if self.loop == "circle":
            return pts + [pts[0]]               # A B C A
        return list(pts)                        # once

    def _build(self) -> tuple[list[_Leg], float]:
        route = self._route()
        legs: list[_Leg] = []
        t = 0.0
        if len(route) < 2:
            return legs, 0.0
        yaw = _yaw_of(route[0], route[1], self._first_yaw)
        self._first_yaw = yaw if len(self.points) > 1 else self._first_yaw
        closed = self.loop != "once"
        for i in range(len(route) - 1):
            a, b = route[i], route[i + 1]
            leg_yaw = _yaw_of(a, b, yaw)
            dist = math.dist(a[:2], b[:2])
            if dist > 1e-6:
                legs.append(_Leg("walk", t, dist / self.speed, a, b, leg_yaw, leg_yaw))
                t += dist / self.speed
            yaw = leg_yaw
            last = i == len(route) - 2
            if last and not closed:
                break
            nxt = route[i + 2] if not last else route[1]
            next_yaw = _yaw_of(b, nxt, yaw)
            if self.wait_seconds > 0:
                legs.append(_Leg("wait", t, self.wait_seconds, b, b, yaw, yaw))
                t += self.wait_seconds
            turn = abs(_wrap_degrees(next_yaw - yaw))
            if turn > 1e-6:
                legs.append(_Leg("turn", t, turn / self.turn_rate, b, b, yaw, next_yaw))
                t += turn / self.turn_rate
            yaw = next_yaw
        return legs, t

    @property
    def cycle_seconds(self) -> float:
        """How long one full round of the path takes (0 for a creature that stands still)."""
        return self._cycle

    # --- sampling -------------------------------------------------------------
    def _z(self, x: float, y: float, blended: float) -> float:
        return float(self.height(x, y)) if self.height else blended

    def at(self, frame: int) -> Pose:
        """Where the creature is at server frame `frame`."""
        frame = int(frame)
        p0 = self.points[0]
        if not self._legs or frame <= self.start_frame:
            z = self._z(p0[0], p0[1], p0[2])
            return Pose(frame, (p0[0], p0[1], z), (0.0, self._first_yaw, 0.0), (0.0, 0.0, 0.0), False)
        t = (frame - self.start_frame) * FRAME_SECONDS
        if self.loop == "once":
            if t >= self._cycle:
                last = self._legs[-1]
                z = self._z(last.b[0], last.b[1], last.b[2])
                return Pose(frame, (last.b[0], last.b[1], z), (0.0, _wrap_degrees(last.yaw_b), 0.0),
                            (0.0, 0.0, 0.0), False)
        else:
            t = math.fmod(t, self._cycle)
        leg = self._legs[-1]
        for candidate in self._legs:
            if t < candidate.start + candidate.seconds:
                leg = candidate
                break
        k = 0.0 if leg.seconds <= 0 else min(1.0, max(0.0, (t - leg.start) / leg.seconds))
        if leg.kind == "walk":
            x = leg.a[0] + (leg.b[0] - leg.a[0]) * k
            y = leg.a[1] + (leg.b[1] - leg.a[1]) * k
            z = self._z(x, y, leg.a[2] + (leg.b[2] - leg.a[2]) * k)
            yaw_r = math.radians(leg.yaw_a)
            vz = (leg.b[2] - leg.a[2]) / leg.seconds if leg.seconds > 0 and not self.height else 0.0
            vel = (math.cos(yaw_r) * self.speed, math.sin(yaw_r) * self.speed, vz)
            return Pose(frame, (x, y, z), (0.0, _wrap_degrees(leg.yaw_a), 0.0), vel, True)
        yaw = leg.yaw_a + _wrap_degrees(leg.yaw_b - leg.yaw_a) * k       # the short way round
        z = self._z(leg.a[0], leg.a[1], leg.a[2])
        return Pose(frame, (leg.a[0], leg.a[1], z), (0.0, _wrap_degrees(yaw), 0.0), (0.0, 0.0, 0.0), False)

    def frames(self, first: int, last: int, step: int = 1) -> Iterator[Pose]:
        """The poses for frames first, first + step, ... up to and including last."""
        if step <= 0:
            raise ValueError("step must be above zero")
        for frame in range(int(first), int(last) + 1, int(step)):
            yield self.at(frame)


def standing(location: Vec3, yaw: float = 0.0) -> PathMover:
    """A creature that stands at one place and faces `yaw` degrees."""
    return PathMover([location], yaw=yaw)


def between(a: Vec3, b: Vec3, speed: float = 150.0, **kwargs) -> PathMover:
    """A creature that walks from a to b and back, for ever."""
    return PathMover([a, b], speed, loop="pingpong", **kwargs)
