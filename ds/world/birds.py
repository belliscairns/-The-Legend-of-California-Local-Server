"""Birds that sit, take off, circle and fall (ALTA_SMALL_GAME=1, off without it).

READ, the game's own scripts of its birds (emulator_out/swarm4/game-side/reader/out):
- One on the ground (DR_StationaryBird, DR_AIBehavior_StationaryBird_Flee_New) sits with its idle clip. When it has noticed somebody it waits 0.33 s,
  takes off the way it looks, flies 45 degrees up (steeper by 5 degrees at a time while something is in the way, at most 85) and is gone after 30 s.
- One in the air (DR_AIBehavior_BirdKettle_New) glides in a circle of 20 m, 10 to 40 m above the place it was born at: 8 to 15 s sinking by 50
  a second, 3 to 7 s rising by 300, a beat of the wings (WingBuffet) every 6 to 12 s. It notices nobody. After 300 s it flies off, gone after 10 s.
- What it sees and hears: STUI_AISightSettings_Bird, STUI_AIHearingSettings_Bird. One of a flock tells the others 0.25 s later.
- Clips, how a takeoff carries the body, speeds and hit volumes: data/bird_moves.json (emulator_out/swarm6/smallgame/make_bird_moves.py).
OURS: it banks as a body that fast has to on that circle, it flies level while it climbs, and a shot one falls as a stone would, folds its wings with
its death clip and lies on its side. In the game the body is a ragdoll, which the server cannot send. Not here: the flock that flies
together for 20 s before it scatters, the feathers it may leave, birds on roofs and branches, in the hand or in a cage."""
from __future__ import annotations

import json
import logging
import math
import os
import random
from pathlib import Path

from . import animals, footing, prey
from .npc import FRAME_SECONDS
from .. import switches

log = logging.getLogger("ds.birds")

MOVES_FILE = Path(__file__).resolve().parents[2] / "data" / "bird_moves.json"
WAITS, GONE = 0.33, 30.0                  # READ: seconds before it takes off, and until it is taken away
CLIMB, STEEPER, STEEPEST = 45, 5, 85      # READ: degrees
AHEAD = 1_500.0                           # READ: so far ahead something is in the way
CIRCLE, LOW, HIGH = 2_000.0, 1_000.0, 4_000.0        # READ: the circle, and how high above the ground it may be
STARTS = 0.5, 0.9                         # READ: where between the two it begins
GLIDES, RISES, SINK, RISE = (8.0, 15.0), (3.0, 7.0), 50.0, 300.0          # READ: seconds, units a second
BUFFET = 6.0, 12.0                        # READ: seconds between two
CIRCLES, FLIES_OFF = 300.0, 10.0          # READ: seconds
FALL, DRAG = 980.0, 0.7                   # OURS: a stone's fall; how fast it loses its way ahead
EYES = (4_000.0, 25.0, 75.0, 1.0, 0.25), (7_000.0, 35.0, 75.0, 1.0, 0.25)            # READ, as prey.CALM_EYE and KEEN_EYE
EARS = 2_000.0, 0.75                      # READ
_moves: dict | None = None


def enabled() -> bool:
    return switches.on("ALTA_SMALL_GAME")


def _row(graph) -> dict:
    global _moves
    if _moves is None:
        try:
            _moves = json.loads(MOVES_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError) as ex:
            log.warning("[BIRD] no birds that fly: %s: %s", type(ex).__name__, ex)
            _moves = {}
    return _moves.get(graph) or {}


def moves_of(creature: dict | None) -> dict | None:
    """The clips and speeds of this bird. None: no bird, not known, or switched off."""
    row = _row(creature.get("graph")) if creature and enabled() else {}
    return row if "takeoff" in row else None


def shape_of(graph: str | None) -> dict | None:
    """animals.body_shape of one that is no bird and has none in data/animal_moves.json: the tortoise. It turns a body with the ground as well
    (footing.py), so without the switch it is not there: every byte stays as it was."""
    return _row(graph).get("shape") if enabled() else None


def circles(creature: dict) -> bool:
    """It is one that is born in the air."""
    return creature["dcr"].endswith("_Kettle")


class _Kettle:
    """Its circle in the air, from its own second 0 on."""

    def __init__(self, middle, bottom: float, moves: dict, rng: random.Random) -> None:
        self.middle, self.bottom, self.moves, self.rng = middle, bottom, moves, rng
        self.round = moves["speed"] / CIRCLE * rng.choice((-1.0, 1.0))          # radians a second; above 0 is to its right
        self.first = rng.uniform(0.0, math.tau)
        self.heights = [(0.0, LOW + (HIGH - LOW) * rng.uniform(*STARTS), 0.0)]           # (from when, how high, how fast it rises)
        self.beats = [0.0]                           # when it has beaten its wings

    def height(self, t: float) -> float:
        while t >= self.heights[-1][0]:
            since, z, rise = self.heights[-1]
            down = rise >= 0.0
            seconds, rise = self.rng.uniform(*(GLIDES if down else RISES)), -SINK if down else RISE
            self.heights[-1] = (since, z, rise)
            self.heights.append((since + seconds, min(HIGH, max(LOW, z + rise * seconds)), rise))
        since, z, rise = next(h for h in reversed(self.heights) if h[0] <= t)
        return self.bottom + min(HIGH, max(LOW, z + rise * (t - since)))

    def pose(self, t: float) -> tuple:
        a, side = self.first + self.round * t, math.copysign(1.0, self.round)
        place = self.middle[0] + CIRCLE * math.cos(a), self.middle[1] + CIRCLE * math.sin(a), self.height(t)
        yaw = (math.degrees(a) + 90.0 * side + 180.0) % 360.0 - 180.0
        bank = side * math.degrees(math.atan(self.moves["speed"] ** 2 / CIRCLE / 980.0))
        buffet = self.moves.get("buffet")
        while buffet and t >= self.beats[-1]:
            self.beats.append(self.beats[-1] + self.rng.uniform(*BUFFET))
        since = t - next((b for b in reversed(self.beats[1:]) if b <= t), -math.inf)
        clip = buffet if buffet and since < buffet["seconds"] else self.moves["glide"]
        return place, yaw, clip, (since if clip is buffet else t) / clip["seconds"] % 1.0, 0.0, bank


class _Flight:
    """It flies off: the takeoff clip when it sat, then straight on and up."""

    def __init__(self, start: float, place, yaw: float, moves: dict, size: float, sat: bool, lasts: float, ground) -> None:
        self.start, self.place, self.yaw, self.moves, self.size, self.ends = start, place, yaw, moves, size, start + lasts
        self.rises = moves["takeoff"] if sat else None
        self.angle = self._way(ground)

    def _way(self, ground) -> float:
        a = math.radians(self.yaw)
        ahead = [(d, ground(self.place[0] + d * math.cos(a), self.place[1] + d * math.sin(a))) for d in (300.0, 600.0, 900.0, 1_200.0, AHEAD)]
        return next((c for c in range(CLIMB, STEEPEST, STEEPER)
                     if all(self.place[2] + d * math.tan(math.radians(c)) > z + 100.0 for d, z in ahead)), STEEPEST)

    def pose(self, t: float) -> tuple:
        t, ahead, up, first = t - self.start, 0.0, 0.0, 0.0
        clip, share = self.moves["flap"], None
        if self.rises:
            path, first = self.rises["rise"], self.rises["seconds"]
            k = min(19.999, max(0.0, t / first * 20))
            n = int(k)
            ahead, up = ((p + (q - p) * (k - n)) * self.size for p, q in zip(path[n], path[n + 1]))
            if t < first:
                clip, share = self.rises, max(0.0, t / first)
        if share is None:
            far, share = self.moves["speed"] * (t - first), (t - first) / clip["seconds"] % 1.0
            ahead, up = ahead + far * math.cos(math.radians(self.angle)), up + far * math.sin(math.radians(self.angle))
        a = math.radians(self.yaw)
        return (self.place[0] + ahead * math.cos(a), self.place[1] + ahead * math.sin(a), self.place[2] + up), self.yaw, clip, share, 0.0, 0.0


class _Drop:
    """A shot one comes down."""

    def __init__(self, frame: int, pose: tuple, v, bird, lies: float) -> None:
        (self.x, self.y, self.z), self.yaw = pose[0], pose[1]
        self.frame, self.v, self.roll = frame, v, pose[5]
        self.clip, t = bird.moves["death"], 0.0
        while t < 20.0:
            x, y, z = self.place(t)
            if z <= bird.under(x, y) + lies:
                break
            t += FRAME_SECONDS
        self.seconds, self.low = t, bird.under(x, y) + lies

    def place(self, t: float) -> tuple:
        far = (1.0 - math.exp(-DRAG * t)) / DRAG
        return self.x + self.v[0] * far, self.y + self.v[1] * far, self.z + self.v[2] * t - FALL * t * t / 2

    def pose(self, t: float, tip: float) -> tuple:
        share = min(1.0, t / max(0.3, self.seconds))
        x, y, z = self.place(t)
        return ((x, y, max(z, self.low)), self.yaw, self.clip, min(animals.Animal.HELD_AT, t / self.clip["seconds"]), -50.0 * math.sin(math.pi * share),
                self.roll + (tip - self.roll) * share)


class Bird(animals.Animal):
    """An animals.Animal for everybody who asks where it is or lets it die. It does not walk."""
    kettle = flight = drop = leaves_at = None

    def __init__(self, home, yaw: float, gait: dict, seed: int, start_frame: int, heights, creature: dict, size: float) -> None:
        self.moves = moves_of(creature)
        super().__init__(home, yaw, {**gait, "idle": self.moves["idle"]}, seed, start_frame, False, heights, creature, size)

    def _settle(self, home, yaw, start_frame) -> None:
        super()._settle(home, yaw, start_frame)
        self.flight = self.drop = self.leaves_at = self.kettle = None
        if circles(self.creature):
            round_it = [self.ground(home[0] + CIRCLE * math.cos(a), home[1] + CIRCLE * math.sin(a)) for a in (0.0, 0.8, 1.6, 2.4, 3.2, 4.0, 4.8, 5.6)]
            self.kettle = _Kettle(self.home, max(0.0, self.ground(*self.home), max(round_it) - LOW / 2), self.moves, random.Random(self.seed))

    def under(self, x: float, y: float) -> float:
        """The ground there, or the sea."""
        return max(0.0, footing.level(self, x, y) if footing.enabled() else self.ground(x, y))

    def flies(self, frame: int) -> bool:
        return self.kettle is not None or self.flight is not None and self.own_seconds(frame) >= self.flight.start

    def over(self, frame: int) -> bool:
        """It has flown away: there is nothing left of it."""
        t = self.own_seconds(frame)
        if self.kettle and self.leaves_at is not None:
            return not self.dead and t >= self.leaves_at + FLIES_OFF
        return not self.dead and self.flight is not None and t >= self.flight.ends

    def pose(self, frame: int) -> tuple:
        """(place, direction, clip, how far into it, pitch, roll)"""
        if self._fallen and frame >= self._fallen[0]:
            since, place, yaw, clip, _ = self._fallen
            if self.drop and (frame - self.drop.frame) * FRAME_SECONDS < self.drop.seconds:
                return self.drop.pose((frame - self.drop.frame) * FRAME_SECONDS, clip["tip"])
            place, (pitch, yaw, roll) = footing.lie(self, place[0], place[1], yaw, clip["tip"], clip["lift"],
                                                    1.0 if self.drop else min(1.0, (frame - since) * FRAME_SECONDS / clip["seconds"]) ** 2)
            return (*place[:2], max(place[2], 0.0)), yaw, clip, 0.0, pitch, roll
        t = self.own_seconds(frame)
        if self.kettle and self.leaves_at is not None and t >= self.leaves_at and self.flight is None:
            at = self.kettle.pose(self.leaves_at)
            self.flight = _Flight(self.leaves_at, at[0], at[1], self.moves, self.size, False, FLIES_OFF, self.ground)
        if self.flight and t >= self.flight.start:
            return self.flight.pose(t)
        if self.kettle:
            return self.kettle.pose(t)
        clip, yaw = self.moves["idle"], self.steps[0].yaw_a
        if "fidget" in self.moves and random.Random(self.seed + int(t / clip["seconds"])).random() < 0.25:       # OURS: how often
            clip = self.moves["fidget"]                  # as long as the other
        return (*self.home, self.under(*self.home)), yaw, clip, t / clip["seconds"] % 1.0, 0.0, 0.0

    def at(self, frame: int) -> tuple:
        return self.pose(frame)[:4]

    def take_off(self, frame: int) -> bool:
        """It has seen enough."""
        if self.dead or self.kettle or self.flight:
            return False
        place, yaw, *_ = self.pose(frame)
        self.flight = _Flight(self.own_seconds(frame) + WAITS, place, yaw, self.moves, self.size, True, GONE, self.ground)
        return True

    def flinch(self, frame: int, side: str, part: float) -> bool:
        return False

    def die(self, frame: int) -> bool:
        tips = footing.fall_of(self.creature) or {**self.moves["death"], "tip": 90.0, "lift": 10.0}
        pose, before = self.pose(frame), self.pose(max(1, frame - 5))
        if self.flies(frame):
            v = [(a - b) / (5 * FRAME_SECONDS) for a, b in zip(pose[0], before[0])]
            self.drop = _Drop(frame, pose, v, self, tips["lift"] * self.size)
            x, y, _ = self.drop.place(self.drop.seconds)
            self._fallen = (frame, (x, y, self.under(x, y)), pose[1], tips, 0.0)
        else:
            self._fallen = (frame, pose[0], pose[1], tips, 0.0)
        return True

    def balls(self, frame: int) -> list[tuple]:
        """The game's own hit volumes of it as balls: [(is it the head, middle, radius)]."""
        place, yaw, _, _, pitch, roll = self.pose(frame)
        ways = footing.axes((pitch, yaw, roll))
        return [(head, tuple(p + self.size * sum(far * way[n] for far, way in zip(where, ways)) for n, p in enumerate(place)), r * self.size)
                for head, *where, r in self.moves["flies" if self.flies(frame) else "sits"]]

    def movement(self, entity, frame: int, scale=None, with_pose: bool = True):
        if self.sent is not None and entity.position != self.sent:
            self._settle(entity.position, (entity.rotation or (0.0, 0.0, 0.0))[1], frame)
        if self.kettle and self.leaves_at is None:           # the game makes them when somebody comes: from now on it counts
            self.leaves_at = self.own_seconds(frame) + CIRCLES + random.Random(self.seed).uniform(0.0, 3.0)
        place, yaw, clip, share, pitch, roll = self.pose(frame)
        P, now, offset = animals.P, (place, yaw, pitch, roll, clip["clip"], share), 0
        if P.world_share() and now == self._same:            # it lies there: as in animals.Animal
            offset = max(0, frame - entity.moved_frame - self.TOLD_NEW)
        else:
            entity.moved_frame = frame
        entity.position, entity.rotation, self._same = place, (pitch, yaw, roll), now
        self.sent = place
        return P.encode_movement_bucket(place, frame_offset=offset, rotation=entity.rotation, scale=scale,
                                        pose=(P.ds_asset_id(clip["clip"]), share) if with_pose else None)


def maker(creature: dict):
    """What animals.payload makes of this creature with Animal's own arguments: a Bird, or None."""
    if moves_of(creature) is None or animals.way() == "stand":
        return None
    return lambda home, yaw, gait, seed, start, _roam, heights, c, size: Bird(home, yaw, gait, seed, start, heights, c, size)


class Shy(prey.Prey):
    """Birds on the ground notice the player with the senses of prey.py and their own eyes and ears, and fly away."""
    TAG = "[BIRD]"
    nature_of = staticmethod(lambda creature: (0.0, 0.0) if moves_of(creature) else None)

    def _mind(self, mover, nature, now: float):
        mind = super()._mind(mover, nature, now)
        mind.eyes, mind.ears = EYES, EARS
        return mind

    def _live(self, one, those, frame: int, now: float) -> None:
        thing, mover, mind, _, place, _ = one
        if not isinstance(mover, Bird):
            return
        if mover.over(frame):
            self.world.remove_thing(thing.number)
        elif mind.at is not None and mover.can_act(frame) and mover.take_off(frame):
            self.flights += 1
            from . import sound                              # ALTA_SOUNDS
            sound.cry(self.world, thing, "FleeScream")
            from . import left_feather                           # ALTA_LEFT_FEATHER: it may leave a feather. Nothing without it
            left_feather.left(self, thing, place)
            log.info("[BIRD] %s (entity %d) flies away (%s), you are %.0f m away", mover.creature.get("name") or thing.key, thing.number, mind.how,
                     math.dist(place[:2], mind.there) / 100)


def from_env(world, combat=None) -> Shy | None:
    if not enabled() or animals.way() != "wander":
        return None
    log.info("[BIRD] birds fly away from you")
    return Shy(world, combat)
