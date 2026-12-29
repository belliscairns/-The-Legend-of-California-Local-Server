"""A felled tree falls smoothly (26 December 2026, the owner's note 28: "trees fall laggy when being chopped").

  ALTA_TREE_SMOOTH=1     off: not a byte changes (tests/test_tree_smooth.py). Needs a tree that falls (ALTA_TIMBER, ALTA_TREES=fall)

THE CAUSE, MEASURED in the owner's session (sent.11, 15:18:45): messages go out every 0.032 s, but timber.tick asked for its next turn
0.033 s later, so it was nearly always just missed and the tree got a new direction only in EVERY SECOND message: 15 a second, in steps
of up to 6 degrees, and two in a row or none for two messages where a step was longer. The room was not short: 7,800 of the usual bytes a
message, the tree was put off in none. And the direction was worked out for the moment of the step but dated with the frame after the
last message; steps are 1 to 3 frames long, so the turn ran unevenly by up to 2 frames.

WHAT IS DONE. The timber takes a turn in every step of the world (so do the carried log, the sled and the falling log), and how far
something has fallen follows from the FRAME its entry is dated with, not from the clock. A new direction in every message is what cured
the doors (doors.py, ALTA_DOOR_SWING=smooth, SEEN). No new form: the same entry, more often.
THE COURSE. READ DR_HarvestableTree_Felled: the trunk is a rigid body [8] that is pushed over once ([101] Rigid Body Pivot Velocity,
50 units a second times 1 to 4) and then falls by its weight: the game's physics, no curve and no clip. So the course here is that of a
rod that tips about its foot (angle'' = sin(angle)). OURS: PUSH, how hard the first push is, and how long the fall takes: 1.8 s as
before for a tree up to 12 m, a tall one longer, as the root of its height, at most 2.8 s. By its weight alone a tree of 20 m would need
more than 5 s. NOT DONE: the bounce, branches that break off, a trunk that lies along a slope."""
from __future__ import annotations

import math

from .. import switches
from .npc import FRAME_SECONDS

SWITCH = "ALTA_TREE_SMOOTH"
APART = 0.1                                              # OURS: frames and clock are never taken to be farther apart than this
PUSH = 0.25                                              # OURS
LOW, LONGEST = 1200.0, 2.8                               # OURS: units, seconds
KEPT = 64


def on() -> bool:
    return switches.on(SWITCH)


def _course(parts: int = 128, step: float = 0.0001) -> tuple:
    """The angle of the rod, 0 to 1 of the way down, at `parts` + 1 even moments of its fall."""
    angle, speed, way = 0.0, PUSH, [0.0]
    while angle < math.pi / 2:
        speed += math.sin(angle) * step
        angle += speed * step
        way.append(angle / (math.pi / 2))
    return tuple(way[i * (len(way) - 1) // parts] / way[-1] for i in range(parts + 1))


_WAY = _course()


def share(t: float) -> float:
    """How far down it is, 0 to 1, when `t` (0 to 1) of its time is over."""
    at = min(1.0, max(0.0, t)) * (len(_WAY) - 1)
    i = min(int(at), len(_WAY) - 2)
    return _WAY[i] + (_WAY[i + 1] - _WAY[i]) * (at - i)


def angle(t: float, whole: float) -> float:
    """The pitch then; `whole`: when it lies. Off: as before, half of an even pull."""
    return whole if t >= 1.0 else whole * share(t) if on() else whole * t * t


def seconds(tree, usual: float) -> float:
    """How long this tree falls."""
    if not on():
        return usual
    return min(LONGEST, usual * math.sqrt(max(1.0, tree.height / LOW)))


def wait(usual: float) -> float:
    """Until the timber's next turn: none, so it comes with the next step of the world."""
    return 0.0 if on() else usual


def since(timber, what, began: float) -> float:
    """Seconds since `began` (a time of the world's clock), at the frame an entry made now is dated with (timber.move)."""
    world = timber.w
    passed = world.clock - began
    if not on():
        return passed
    frame = (max(1, world.producer.frame_index + 1) + getattr(world, "frames_ahead", 0)) * FRAME_SECONDS
    rows = timber.__dict__.setdefault("beats", {})
    row = rows.get(what)
    if row is None or row[0] != began:
        rows.pop(what, None)
        rows[what] = row = began, frame - passed
        if len(rows) > KEPT:
            rows.pop(next(iter(rows)))
    return min(passed + APART, max(passed - APART, frame - row[1]))
