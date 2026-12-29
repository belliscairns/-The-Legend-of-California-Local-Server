"""Where the player wakes up after dying: the game's own rule (READ from its script DR_Player_LocationManager, 713: the
parts BreadCrumb, Proxy2 and Proxy4). Note: project-status/swarm-findings/living-world-2026-12-22/respawning.md.

    trail     a point every 75 m the player walks, 20 at most, none within 75 m of another
    choice    the farthest point between 75 and 300 m from the body; the player's own bed when it is nearer than that
              point, or nearer than 75 m; when nothing fits the nearest safe place, else where they first came in

The nearest safe place is where the player stood when they found an outpost (Trail.safe; READ: the outpost's graveyard, whose
place is not known here). An injured player wakes up twice as far away (death.Injury).
OURS: a point with a living bandit or a beast of prey within CLEAR_OF is left out as long as another place will do.

Not done: the double distance after a hit by another player, and the places where no point may be left (mines,
somebody's land, places of interest).

Switch: ALTA_RESPAWN. near = this rule; start = always the start place; off (the default) = they get up where they lie."""
from __future__ import annotations

import math
import os
from collections import deque

from . import terrain
from .. import switches

NEAR, START = "near", "start"
RANGE = 7_500.0, 30_000.0            # RespawnRange, units
APART, MOST = 7_500.0, 20            # BreadcrumbSeparation, MaxBreadcrumbs
LOOK, FIRST = 5.0, 8.0               # seconds from one look to the next; until the very first point (5 + 3)
OFF_THE_MAP = 60.0                   # the body stands on the ground when it is this near the height map. MEASURED, 12 runs on foot:
#                                      half of all heights within 7 units, a jump 80, falls up to 1000
HANGING = 100.0                      # where a body was put it may hang in the air until the ground there is loaded: this near to
#                                      that place only the height map counts, and "level" (the next line) does not
LEVEL = 5.0                          # or, higher up (a roof, a bridge), when three reports in a row are this level
LIFT = 5.0                           # put down this far above the noted height: a body in the ground is thrown out sideways
SAME_PLACE = 200.0                   # nearer than this there is nothing to move


CLEAR_OF = 6_000.0                   # OURS: 60 m; a calm bandit sees 30 m (bandits.SEES_CALM)
MOST_SAFE = 40


def mode() -> str:
    """ALTA_RESPAWN: near, start, or "" for off."""
    wanted = switches.text("ALTA_RESPAWN").strip().lower()
    return {"near": NEAR, "1": NEAR, "on": NEAR, "yes": NEAR, "true": NEAR, "start": START}.get(wanted, "")


class Trail:
    """The points the player left behind while walking, oldest first."""

    def __init__(self) -> None:
        self.points: list[tuple[float, float, float]] = []
        self.safe: list[tuple[float, float, float]] = []     # where they stood when they found an outpost
        self.note_safe = False                       # an outpost was found: the next good place to stand counts
        self._due: float | None = None               # when to look next; None: the player was not up
        self._heights: deque = deque(maxlen=3)
        self._put_at: tuple | None = None            # where the server last put the body

    def wait(self, now: float, put_at=None) -> None:
        """The height is not known just now: a crouch or a change of view is under way, or the player was put
        somewhere else (`put_at`). The next look is a whole wait later."""
        self._due = now + LOOK
        self._heights.clear()
        if put_at is not None:
            self._put_at = tuple(put_at)

    def feed(self, place, now: float, up: bool = True) -> bool:
        """Where the body is, each time the game says so. -> True when a point was left there."""
        if not up:
            self._due = None
            self._heights.clear()
            return False
        self._heights.append(place[2])
        if self._due is None:
            self._due = now + (LOOK if self.points else FIRST)
        if now < self._due:
            return False
        land = terrain.land()
        ground = land.at(place[0], place[1]) if land else None
        if not self._on_the_ground(place, ground):
            return False
        self._due = now + LOOK
        if ground is not None:                       # landing from a jump the eye dips up to 55 units (MEASURED)
            place = (place[0], place[1], max(place[2], ground))
        if self.note_safe:
            self.note_safe = False
            self.safe = (self.safe + [tuple(place)])[-MOST_SAFE:]
        if any(math.dist(p, place) < APART for p in self.points):
            return False
        self.points = (self.points + [tuple(place)])[-MOST:]
        return True

    def _on_the_ground(self, place, ground) -> bool:
        if ground is not None and place[2] < ground + OFF_THE_MAP:
            return place[2] > ground - OFF_THE_MAP       # deeper: a hole or a cave, or a height that is wrong
        if self._put_at is not None and math.dist(place[:2], self._put_at[:2]) < HANGING:
            return False
        return len(self._heights) == 3 and max(self._heights) - min(self._heights) <= LEVEL


def nearest(body, places):
    return min(places, key=lambda p: math.dist(p, body), default=None)


def dangers(world) -> list[tuple]:
    """Where living bandits and beasts of prey are."""
    from . import bandits, people, predators
    out = []
    for thing in list(world.things.values()):
        beast = getattr(thing.entity, "animal", None)
        if thing.health is not None and thing.health <= 0:
            continue
        if (predators.nature_of(beast.creature) is not None and not beast.dead) if beast is not None else (
                getattr(thing.entity, "stance", None) is not None and people.name_of(thing.key) in bandits.table()):
            out.append(tuple(thing.place))
    return out


def clear_of(points, enemies) -> list:
    """The points with no enemy near."""
    return [p for p in points if all(math.dist(p[:2], e[:2]) >= CLEAR_OF for e in enemies)]


def choose(body, points, beds=(), safe=(), times: float = 1.0, enemies=(), start=None):
    """(place, what it is) for a body lying there, None when nothing fits: then it is the start place (`start`, if known)."""
    least, most = (times * r for r in RANGE)
    away = lambda p: math.dist(p, body)
    bed = nearest(body, beds)
    if bed is not None and away(bed) < least:
        return bed, "their bed"
    fits = [p for p in points if least <= away(p) <= most]
    point = max(clear_of(fits, enemies), key=away, default=None)
    if point is None and times > 1:                  # OURS: injured, but no quiet place that far away: a nearer quiet one
        point = max(clear_of([p for p in points if RANGE[0] <= away(p) <= least], enemies), key=away, default=None)
    if point is None and fits:                       # OURS: rather the next quiet point of their way than the start, kilometres off
        point = nearest(body, clear_of([p for p in points if away(p) > most], enemies))
    if point is None and fits and not clear_of([p for p in [*safe, *([start] if start else [])] if away(p) >= least], enemies):
        # Rather a quiet place near where they fell than one beside an enemy; enemies everywhere: then as the game does it.
        point = max(clear_of([*points, *([start] if start else [])], enemies) or fits, key=away)
    if point is not None:
        return (bed, "their bed") if bed is not None and away(bed) < away(point) else (point, "their trail")
    place = nearest(body, clear_of([p for p in safe if away(p) >= least], enemies))
    if place is None and start is None:
        place = nearest(body, safe)
    return None if place is None else (place, "the nearest safe place")
