"""Bandits that walk about near their place while they have nothing to do (ALTA_BANDITS_WALK=1, needs ALTA_BANDITS). Off by default.

He stands 5 to 10 seconds in his guard's pose, walks 3 to 10 metres and stands again, never farther than RADIUS from where he was
put. READ: that they do so, the times, the clips and their speeds (scripts of the bandit camps and the bandits' animation graphs,
living-world-design-2026-12-22, agent 15; the clips are in data/people_walk.json, made by emulator_out/swarm4/four-steps/make_moves.py).
OURS: how wide he turns, and what he keeps clear of.

A Stroll is asked where he is at a frame, as an animal is (animals.py). people.add_pose sends what it says, and any clip that
somebody else gives him (he is hit, warned, aims, falls) ends it where he stands; bandits.py begins the next one when he is calm."""
from __future__ import annotations

import json
import logging
import math
import os
import random

from . import animals
from .npc import FRAME_SECONDS
from .. import switches

log = logging.getLogger("ds.patrol")

MOVES_FILE = animals.CREATURES_FILE.with_name("people_walk.json")
STANDS, WALKS = (5.0, 10.0), (300.0, 1_000.0)      # READ: seconds, units
RADIUS = 1_000.0                                    # READ: of a camp
BENDS = 100.0, 30.0                                 # OURS: he walks round a circle so wide, and one so narrow when that leads nowhere
TRIES = 10                                          # OURS: places he thinks of for each of them before he stays where he is
TURNS = 90.0                                        # OURS: degrees a second on the spot, when no way leads anywhere from where he looks
WIDE, CLEAR = 60.0, 120.0                           # OURS: usable ground to both sides of his way; how far from other things it goes
OFF_THE_GROUND = 50.0                               # OURS: who stands higher or lower than that is in a house or on a rock: he stays
_moves: dict = {}


def enabled() -> bool:
    return switches.on("ALTA_BANDITS_WALK")


def moves_of(stance: str | None) -> dict | None:
    """{"idle", "walk_start", "walk", "walk_stop": clips, "rate": how fast they run} for who holds this; None: he cannot walk."""
    if not _moves:
        try:
            _moves.update({word: _sendable(word, moves) for word, moves in json.loads(MOVES_FILE.read_text(encoding="utf-8")).items()})
        except (OSError, ValueError) as ex:
            log.warning("no bandit walks: %s: %s", type(ex).__name__, ex)
            _moves[""] = None
    return _moves.get(stance)


def _sendable(word: str, moves: dict) -> dict | None:
    """The same moves with every clip named the way people.py turns a name into the number that is sent, or None: he does not walk.

    Why (MEASURED 23 December 2026, the crash at the start of runs 234505 and 235940): the file names a clip as the game does,
    "/Game/.../CLP_X.CLP_X". people.clip_number wants "/Game/.../CLP_X" and adds ".CLP_X" itself, so it made the number of
    "/Game/.../CLP_X.CLP_X.CLP_X.CLP_X", which is no clip of the game. A pose with a clip that the game does not have and a time
    above 0 reads the clip's number of frames from address 0 + 0xb0 (READ, 146357440). So every clip is checked here against the
    number of its full name, and a stance with one that does not come out right stays out."""
    from . import people, producer as P
    out = {}
    for key, clip in moves.items():
        if isinstance(clip, dict) and "clip" in clip:
            full = clip["clip"]
            named = next((name for name in (full.rsplit(".", 1)[0], full) if people.clip_number(name) == P.ds_asset_id(full)), None)
            if named is None or "." not in full or full.rsplit(".", 1)[1] != full.rsplit(".", 1)[0].rsplit("/", 1)[-1]:
                log.warning("no walks for who holds a %s: the clip %r would not be sent under its own number", word, full)
                return None
            clip = dict(clip, clip=named)
        out[key] = clip
    return out


class _Stand:
    """He stands; where no way led anywhere he turns first, by `turn` degrees."""

    def __init__(self, start: float, seconds: float, clip: dict, at, yaw: float, turn: float = 0.0) -> None:
        self.start, self.seconds, self.clip, self.b, self.yaw_a, self.turn = start, seconds, clip, at, yaw, turn
        self.yaw_b = (yaw + turn + 180.0) % 360.0 - 180.0

    def pose(self, t: float) -> tuple:
        turned = min(1.0, t * TURNS / abs(self.turn)) if self.turn else 1.0
        yaw = self.yaw_b if turned >= 1.0 else (self.yaw_a + self.turn * turned + 180.0) % 360.0 - 180.0
        return self.b, yaw, self.clip, t / self.clip["seconds"] % 1.0


class _Walk:
    """The clip that sets off, some rounds of walking, the clip that stops; first round a bend, then straight."""

    def __init__(self, start: float, moves: dict, rounds: int, at, yaw: float, turn: float, size: float, bend: float = BENDS[0]) -> None:
        self.start, self.a, self.yaw_a, self.turn, self.size, self.bend = start, at, yaw, turn, size, bend
        self.parts = [(moves["walk_start"], 1), (moves["walk"], rounds), (moves["walk_stop"], 1)]
        self.rate = moves["rate"]
        self._reckon()

    def _reckon(self) -> None:
        self.seconds = sum(clip["seconds"] * n for clip, n in self.parts) / self.rate
        self.far = sum(clip["travel"] * n for clip, n in self.parts) * self.size
        self.b, self.yaw_b = self.point(self.far)

    def point(self, gone: float) -> tuple:
        return animals.bent(self.a, self.yaw_a, self.turn, self.bend, gone)

    def points(self) -> list[tuple]:
        """Places along the whole way, the last where it ends."""
        n = max(1, math.ceil(self.far / 80.0))
        return [self.point(self.far * k / n) for k in range(1, n + 1)]

    def halt(self, t: float) -> None:
        """He stops as soon as the round he is in is over. What he did until then stays the same."""
        (first, _), (walk, rounds), last = self.parts
        begun = max(0, math.ceil((t * self.rate - first["seconds"]) / walk["seconds"]))
        if begun < rounds:
            self.parts = [(first, 1), (walk, begun), last]
            self._reckon()

    def pose(self, t: float) -> tuple:
        t, gone = t * self.rate, 0.0                 # in the clips' own time
        for clip, n in self.parts:
            if t < clip["seconds"] * n or clip is self.parts[-1][0]:
                rounds = min(t / clip["seconds"], n - 1e-3)
                share = rounds % 1.0
                gone += (int(rounds) + _along(clip["way"], share)) * clip["travel"] * self.size
                return *self.point(gone), clip, share
            t, gone = t - clip["seconds"] * n, gone + clip["travel"] * n * self.size
        raise AssertionError("a walk has three parts")


def _along(way: list, share: float) -> float:
    """How much of a clip's way is behind him at this share of its time; `way` says it for every twentieth."""
    n = min(19, int(share * 20))
    return way[n] + (way[n + 1] - way[n]) * (share * 20 - n)


class Stroll:
    def __init__(self, moves: dict, home, place, yaw: float, frame: int, ground, around=None, size: float = 1.0, seed=None) -> None:
        """`home`: (x, y) that he stays near. `ground`: terrain.Terrain. `around()`: [(x, y, how far he keeps from there)]"""
        self.moves, self.home, self.ground, self.around, self.size = moves, home, ground, around or (lambda: []), size
        self.lift = place[2] - ground(place[0], place[1])             # his place is a little above the ground, or in it
        self.first, self.random = animals.own_time(frame), random.Random(seed)
        self.sent: tuple | None = None                                # what the last message said: (place, rotation)
        self.steps = [self._stand(0.0, (place[0], place[1]), yaw)]

    def _stand(self, start: float, at, yaw: float, turn: float = 0.0) -> _Stand:
        return _Stand(start, self.random.uniform(*STANDS), self.moves["idle"], at, yaw, turn)

    def _next(self) -> None:
        last = self.steps[-1]
        start, here, yaw = last.start + last.seconds, last.b, last.yaw_b
        walk = None
        if isinstance(last, _Stand):
            round_ = self.moves["walk"]["travel"] * self.size
            # Nearer than he is now to something that he stands close to he does not go; away from it he may.
            spots = [(x, y, min(clear, math.dist((x, y), here))) for x, y, clear in self.around()]
            for n in range(TRIES * len(BENDS)):
                far, turn = self.random.uniform(*WALKS), self.random.uniform(-180.0, 180.0)
                walk = _Walk(start, self.moves, max(1, round(far / round_)), here, yaw, turn, self.size, BENDS[n // TRIES])
                if self._good(walk, spots):
                    break
                walk = None
        shut_in = walk is None and isinstance(last, _Stand)
        self.steps.append(walk or self._stand(start, here, yaw, self.random.choice((-1, 1)) * self.random.uniform(60.0, 180.0) if shut_in else 0.0))
        del self.steps[:-3]                          # who asks for a moment before that gets the oldest one kept

    def _good(self, walk: _Walk, spots) -> bool:
        """Not too far from home, dry and not steep, nothing in the way."""
        if math.dist(walk.b, self.home) > max(RADIUS, math.dist(walk.a, self.home)):
            return False
        for (x, y), yaw in walk.points():
            if any(math.dist((x, y), spot[:2]) < spot[2] - 1e-6 for spot in spots):
                return False
            c, s = -math.sin(math.radians(yaw)) * WIDE, math.cos(math.radians(yaw)) * WIDE
            if not all(self.ground.usable(x + c * n, y + s * n) for n in (0, 1, -1)):
                return False
        return True

    def _seconds(self, frame: int) -> float:
        return max(0.0, (animals.own_time(frame) - self.first) * FRAME_SECONDS)

    def at(self, frame: int) -> tuple:
        """(place, direction, clip, how far into it from 0 to 1)"""
        t = self._seconds(frame)
        while t >= self.steps[-1].start + self.steps[-1].seconds:
            self._next()
        s = next((s for s in reversed(self.steps) if s.start <= t), self.steps[0])
        (x, y), yaw, clip, share = s.pose(max(0.0, t - s.start))
        return (x, y, self.ground(x, y) + self.lift), yaw, clip, share

    def soon(self, frame: int) -> tuple:
        """His place at a frame that is still to come, as far as he knows it now: after what he does now he stands."""
        s = self.steps[-1]
        t = self._seconds(frame) - s.start
        if t < 0:
            return self.at(frame)[0]
        x, y = s.pose(t)[0] if t < s.seconds else s.b
        return x, y, self.ground(x, y) + self.lift

    def way(self) -> list[tuple]:
        """The places where he is or comes by until he stands again."""
        s = self.steps[-1]
        return [s.a] + [at for at, _ in s.points()] if isinstance(s, _Walk) else [s.b]

    def give_way(self, frame: int, places) -> None:
        """He stops when somebody has stepped into his way."""
        s, t = self.steps[-1], self._seconds(frame)
        if not isinstance(s, _Walk) or t < s.start:
            return
        (x, y), yaw = s.pose(t - s.start)[:2]
        c, n = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        if any(math.dist((x, y), at[:2]) < CLEAR and (at[0] - x) * c + (at[1] - y) * n > 0 for at in places):
            s.halt(t - s.start)


def begin(world, thing, stance: str | None, home, ground, seed=None) -> Stroll | None:
    """A stroll for this bandit from where he stands now, or None when he cannot walk here."""
    moves, (x, y, z) = moves_of(stance), thing.place
    if moves is None or ground is None or not ground.usable(x, y) or abs(z - ground(x, y)) > OFF_THE_GROUND:
        return None

    return Stroll(moves, home, (x, y, z), (thing.entity.rotation or (0.0, 0.0, 0.0))[1],
                  max(1, world.producer.frame_index + 1) + getattr(world, "frames_ahead", 0), ground,
                  lambda: keeps_from(world, thing), thing.entity.stance.size, seed)


def keeps_from(world, thing) -> list[tuple]:
    """[(x, y, how far)] of all that this bandit walks round: things, the player, the ways the others are walking now, and the
    few metres round its home where an animal that was put there goes about. (Wild ones go too far about for that.)"""
    out = [(*world.player.position[:2], CLEAR)] if world.player is not None else []
    for other in world.things.values():
        if other is thing:
            continue
        stroll, animal = getattr(getattr(other.entity, "stance", None), "stroll", None), getattr(other.entity, "animal", None)
        out += [(*at, CLEAR) for at in (stroll.way() if stroll else (other.place[:2],))]
        if animal is not None and animal.roam and not animal.dead and animal.RADIUS <= animals.Animal.RADIUS:
            out.append((*animal.home, animal.RADIUS + CLEAR))
    return out
