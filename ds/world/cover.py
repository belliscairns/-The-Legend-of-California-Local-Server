"""What a shot does not go through: the trunks of trees, rocks and houses (25 December 2026, the owner's playtest: "bandits shoot
through things", "projectiles don't affect trees"). NOT SEEN in the game yet.

    ALTA_COVER=trees,rocks,houses   (words; 1 = all three; nothing without it)

Until this a bullet, an arrow and a thrown thing met people, animals and the ground, nothing else. Doors have their own (doors.py).

  trees   the trunk of each of the game's own trees that foliage.py knows, as thick as the server chops it, and the server's own trees.
          One that is felled is no cover. A trunk stops shots; it does not hide anybody, for it is thinner than a man
  rocks   the middle of each known rock (OURS: SOLID of its box, for a box is always bigger than the rock in it). It hides whoever is
          behind it, so a bandit does not shoot there either. The rocks to mine and the large ones that only stand there (foliage.BOULDER;
          28 December 2026: until then no shot and no animal met a large one). How big one is: `shape`
  houses  with ALTA_PLACE_WALLS the real walls of every settlement, with their doorways and windows (true_walls.py): nothing is guessed. Where
          they are not known: settlement_ground.py knows for each square metre of a settlement whether something is built on it, not how high that is.
          So only what is surely a house counts: at least THROUGH metres of it in one piece, with neither the one who shoots nor the
          one who is shot at in or right beside it. Fences, carts and the inside of houses stay open
Where the trees were not read (foliage.py) none of them is known there: shots go through, as before.

Animals ask too, whatever ALTA_COVER says (animal_ways.Ways.clear, through `rocks`): for their ways a rock's whole box is solid, turned as
the rock is, not SOLID of it, but only where the file's row names its turn. No row does today (28 December 2026): so far every rock is for
them the circle that lies in its box at any turn, and its ends and corners are still run through.

Whoever stands IN a rock is not hidden by it (OURS): he sees and shoots out of it (_round), so he can be hit there. Until 28 December 2026
he could not, and a bandit's calm walk (patrol.py) knows no rock at all.

Who asks: combat.trace (the player's shots, thrown things, the bandits), bandits.sees, and whatever shows where a shot ends
(tracer.py, throwing.py, outlanders.py, barrel.py) through `stop`. That one also knows the walls the player built (build_solid.py) and shut
doors (doors.py): those two only said that nobody behind them is hit, and the streak, the puff and the arrow went on through them (MEASURED
28 December 2026: 48 m on, the wall 3.5 m away)."""
from __future__ import annotations

import logging
import math

from .. import switches
from . import foliage, hooks, true_walls

log = logging.getLogger("ds.cover")

SWITCH, WORDS = "ALTA_COVER", ("trees", "rocks", "houses")
SOLID = 0.6                                              # OURS: of a rock's box, to each side and upwards
STONE = ("rock", foliage.BOULDER)                        # foliage's kinds that are rock: one to mine, one that only stands there
NEAR = 600.0                                             # so far beside a way things are looked for; for an animal more where a box reaches farther
TRUNK = 1_200.0                                          # OURS: so high up a trunk stops something; above it are twigs
THROUGH, BESIDE, ROOF = 300.0, 150.0, 450.0              # OURS: units of house in the way; near the ends; how high a house is taken
FAR = 20_000.0                                           # as tracer.FAR
PIECE = 1_000.0                                          # the way is looked at in pieces this long: it bends
BENDS = 0.1                                              # OURS: seconds; so long it is taken as straight for a wall (1.2 cm beside the true way)


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    if switches.is_on(said):
        return frozenset(WORDS)
    return frozenset(w.strip() for w in said.split(",")) & frozenset(WORDS)


def _round(a, b, x: float, y: float, radius: float, low: float, high: float) -> float | None:
    """How far along a-b (0 to 1) it runs into an upright round thing; None: past it. One that begins inside is not stopped."""
    dx, dy, ox, oy = b[0] - a[0], b[1] - a[1], a[0] - x, a[1] - y
    c = ox * ox + oy * oy - radius * radius
    size, half = dx * dx + dy * dy, ox * dx + oy * dy
    if c <= 0 or not size or half * half - size * c < 0:
        return None
    t = (-half - math.sqrt(half * half - size * c)) / size
    return t if 0 <= t <= 1 and low <= a[2] + (b[2] - a[2]) * t <= high else None


class Cover:
    """One for each Combat (combat.from_env). `combat.gather` is the gathering of the newest join, for what was felled."""

    def __init__(self, combat) -> None:
        self.combat, self.stopped, self.last = combat, 0, None
        self._places, self._shapes = None, {}            # the places read last, and each rock's shape: foliage.Places.shapes, one for every Cover

    # -- what stands there --
    def shape(self, t) -> tuple:
        """A rock as it stands: (x, y of the middle of its box, half the box along its own x, along its own y, its turn in degrees or None,
        how high the box's middle is above the rock's own point, half the box's height, `inner`). The box is its mesh's box times its scale
        (READ: foliage.GRANITE, and the file's own table), turned as the rock is.
        - Its scale: as read. One that only data/plant_grids.json knows has none (foliage.with_grids takes 1): for that one the least its
          spawner gives (READ, foliage.GRANITE), so that the server's rock is never bigger than the game's. MEASURED 28 December 2026: 4,728
          of the 16,328 rocks to mine were taken at scale 1 here, 1.4 to 5 times their size, and stopped shots in the air beside them.
        - Its turn: where the file's row names it (land read after 26 December 2026). Where not, it is None, the middle is the rock's own
          point, and `inner` is the radius of the largest circle round that point that lies in the box however the box is turned (OURS:
          nothing beside the box is taken for rock). No row of the file of 28 December names a turn, and plant_grids.json never does."""
        if self._places is None:
            self._read()
        kept = isinstance(t, foliage.Thing)              # the file's own: worked out once
        known = self._shapes.get(t) if kept else None
        if known is not None:
            return known
        extent, middle, least = getattr(self._places, "boxes", {}).get(t.mesh) or (None, (0.0, 0.0, 0.0), None)
        if extent and min(extent) > 0:
            scale = t.scale if getattr(t, "sized", True) or not least else least
            hx, hy, hz = (v * scale for v in extent)
            mx, my, mz = (v * scale for v in middle)
        else:                                            # no box: as foliage.Thing has it, round
            hx = hy = t.radius
            hz, mx, my, mz = t.height / 2, 0.0, 0.0, 0.0
        inner = max(0.0, min(hx - abs(mx), hy - abs(my)))
        if getattr(t, "turned", False):
            c, s = math.cos(math.radians(t.yaw)), math.sin(math.radians(t.yaw))
            known = (t.x + mx * c - my * s, t.y + mx * s + my * c, hx, hy, t.yaw, mz, hz, inner)
        else:
            known = (t.x, t.y, hx, hy, None, mz, hz, inner)
        if kept:
            self._shapes[t] = known
        return known

    def _read(self):
        """The places; what was worked out for the ones before is forgotten when they were read anew (read_land.bat). It is kept with the
        places, not here: the animals and the shots each have a Cover, and the first shot of a join worked it all out once more
        (MEASURED 28 December 2026: 26 milliseconds in the middle of the game)."""
        places = foliage.load()
        if places is not self._places:
            kept = getattr(places, "shapes", None)
            self._places, self._shapes = places, {} if kept is None else kept
        return places

    def near(self, a, b, more: float = 0.0) -> list:
        """Every tree and rock that may reach the way a-b, in ONE look for all kinds: every animal asks at every step (MEASURED 28 December
        2026 with the real files, 16,000 ways: 93 to 135 microseconds a way with a look for each kind, 60 to 98 with one, the large
        rocks and the boxes included). For `_standing` and `rocks`.
        `more`: the room the one who asks keeps beside a rock."""
        places = self._read()
        if places is None:
            return []
        reach = getattr(places, "reach", None)
        if reach is None:                                # once for the places: how far from its own point the widest rock reaches
            reach = 0.0
            for t in places.things:
                if t.kind in STONE:
                    x, y, hx, hy, turn, *_, inner = self.shape(t)
                    reach = max(reach, inner if turn is None else math.dist((x, y), (t.x, t.y)) + math.hypot(hx, hy))
            places.reach = reach
        middle, half = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.dist(a[:2], b[:2]) / 2
        return [t for t in places.around(*middle, half + max(NEAR, reach + more)) if t.kind != "pick"]

    def _standing(self, kind: str, a, b, near=None):
        """(a tree or a rock, radius, lowest, highest) near the way a-b. `kind`: "tree", or one of STONE. For a rock the radius is SOLID
        of the longer half of its box round the rock's own point (OURS, as before: what stops a shot), and never more than NEAR.
        `near`: what `near` found for this way; without it the places are asked for this kind alone, as before."""
        gather = getattr(self.combat, "gather", None)
        sites = getattr(gather, "sites", {})
        if near is None:
            places = self._read()
            middle, half = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.dist(a[:2], b[:2]) / 2
            near = places.around(*middle, half + NEAR, kind) if places is not None else ()
        else:
            near = [t for t in near if t.kind == kind]
        for t in near:
            site = sites.get((kind, t.id, 0))
            if site is not None and (site.back is not None or not site.steps or site.steps[0][0] != kind):
                continue                                 # felled, broken, or one that lay there from the beginning
            if kind == "tree":
                yield t, t.radius, t.z - 50.0, t.z + min(t.height, TRUNK)
            else:
                _x, _y, hx, hy, _turn, up, hz, _inner = self.shape(t)
                yield t, min(max(hx, hy) * SOLID, NEAR), t.z - 50.0, t.z + up + hz * SOLID
        timber = getattr(gather, "timber", None)
        if kind == "tree" and timber is not None:
            for key, (t, _n) in list(timber.trees.items()):
                site = sites.get(key)
                if key not in timber.falls and (site is None or site.steps and site.steps[0][0] == "tree"):
                    yield t, t.radius, t.z - 50.0, t.z + min(t.height, TRUNK)

    def rocks(self, a, b, near=None):
        """For an animal's way (animal_ways.Ways.clear): (the rock, x, y, half x, half y, turn) of every rock near a-b that stands. With a
        turn it is the rock's whole box, turned by so many degrees round (x, y). With None the turn is not known: then both halves are
        the radius of a circle round (x, y), the part that lies in its box however it is turned (`shape`)."""
        near = self.near(a, b) if near is None else near
        for kind in STONE:
            for t, *_ in self._standing(kind, a, b, near):
                x, y, hx, hy, turn, _up, _hz, inner = self.shape(t)
                yield (t, x, y, hx, hy, turn) if turn is not None else (t, x, y, inner, inner, None)

    def _house(self, a, b) -> float | None:
        """Where on the whole way a-b a house begins that lies in between."""
        from . import settlement_ground
        land = settlement_ground.ground()
        inside = getattr(land, "_inside", None)
        size = math.dist(a, b)
        if inside is None or not size or true_walls.whole(a, b):
            return None
        since = None
        for n in range(int(size / 50.0) + 1):
            s = n * 50.0 / size
            x, y, z = (p + (q - p) * s for p, q in zip(a, b))
            there = inside(x, y)
            built = (there is not None and there[0] is not None and not getattr(there[0], "fresh", False) and settlement_ground.solid(*there[:3])
                     and z - (land.at(x, y) or z) < ROOF and not true_walls.covers(x, y))
            along = n * 50.0
            if built:
                since = along if since is None else since
            elif since is not None:                      # through: a real house, and neither of the two in it or right beside it
                if along - since >= THROUGH and since > BESIDE and size - along > BESIDE:
                    return since / size
                since = None
        return None

    def meets(self, a, b, kinds: frozenset, foot=None) -> tuple | None:
        """(how far along a-b, 0 to 1, "trees" / "rocks" / "houses", the tree or rock or None) of the first cover on the straight way.
        `foot`: where the one stands who is shot at; a rock he stands in does not count."""
        best = None
        asked = [(word, kind) for word, kind in (("trees", "tree"), *(("rocks", kind) for kind in STONE)) if word in kinds]
        # One look for all of them, so that the large rocks cost a shot nothing more (MEASURED 28 December 2026 with the real files and all
        # the words, a look of 15 / 50 / 200 m: 119 / 251 / 730 microseconds before, 110 / 149 / 557 now). A stand-in of a test is asked
        # kind by kind, as before.
        near = self.near(a, b) if asked and isinstance(self._read(), foliage.Places) else None
        for word, kind in asked:
            for t, radius, low, high in self._standing(kind, a, b, near):
                if foot is not None and word == "rocks" and low <= foot[2] <= high and math.dist(foot[:2], (t.x, t.y)) < radius:
                    continue
                s = _round(a, b, t.x, t.y, radius, low, high)
                if s is not None and (best is None or s < best[0]):
                    best = s, word, t
        if "houses" in kinds:
            wall = true_walls.meets(a, b)
            for s in (self._house(a, b), wall and wall[0]):
                if s is not None and (best is None or s < best[0]):
                    best = s, "houses", None
        return best

    def ends(self, start, direction, speed: float, seconds: float, foot=None) -> tuple | None:
        """(after how many seconds, what kind of cover, the tree or rock) stops this shot before `seconds` are over. `foot`: as for `meets`."""
        from .combat import GRAVITY
        kinds = words()
        if not kinds or speed <= 0:
            return None

        def at(t):
            return (start[0] + direction[0] * speed * t, start[1] + direction[1] * speed * t,
                    start[2] + direction[2] * speed * t - GRAVITY * t * t / 2)
        seconds = min(seconds, FAR / speed)
        ground, pieces = self.combat.ground, max(1, math.ceil(seconds * speed / PIECE))
        for n in range(pieces):
            t0, t1 = seconds * n / pieces, seconds * (n + 1) / pieces
            a, b = at(t0), at(t1)
            found = self.meets(a, b, kinds - {"houses"}, foot)
            found = found and (t0 + (t1 - t0) * found[0], *found[1:])
            if "houses" in kinds:
                many = max(1, math.ceil((t1 - t0) / BENDS))
                for m in range(many):                    # a slow thing bends more in one piece than a wall is thick
                    since, until = t0 + (t1 - t0) * m / many, t0 + (t1 - t0) * (m + 1) / many
                    wall = true_walls.meets(at(since), at(until))
                    if wall is not None:
                        when = since + (until - since) * wall[0]
                        found = (when, "houses", None) if found is None or when < found[0] else found
                        break
            if found is not None:
                return found
            low = ground(b[0], b[1]) if ground else None
            if low is not None and b[2] < low - 300.0:   # deep under the ground: it ended there long ago
                seconds = t1
                break
        if "houses" in kinds:                            # in one piece: a house may lie across two of them
            found = self._house(at(0.0), at(seconds))
            if found is not None:
                return seconds * found, "houses", None
        return None

    # -- hooks --
    def trace(self, go, start, direction, shot, targets):
        """Around combat.trace: whoever stands behind the cover is not hit."""
        found = go(start, direction, shot, targets)
        try:
            hit = found[0]
            if hit is None or not words():
                return found
            foot = next((t[1] for t in targets if t[0] == hit.number), None)
            stop = self.ends(start, direction, shot.speed, hit.after, foot)
            if stop is None:
                return found
            self.stopped, self.last = self.stopped + 1, stop
            log.info("[COVER] a shot stops at one of the %s, %.0f m on", stop[1], stop[0] * shot.speed / 100)
            return None, found[1]
        except Exception as ex:  # noqa: BLE001 - a shot must never fail for a tree
            log.warning("[COVER] a shot was not looked at: %s: %s", type(ex).__name__, ex)
            return found

    def sees(self, go, mind, feet):
        """Around bandits.sees: nobody sees through a rock or a house."""
        seen = go(mind, feet)
        try:
            kinds = words() - {"trees"}
            if seen and kinds:
                from .bandits import EYE
                return self.meets(mind.eye(), (feet[0], feet[1], feet[2] + EYE), kinds) is None
        except Exception as ex:  # noqa: BLE001
            log.warning("[COVER] a look was not looked at: %s: %s", type(ex).__name__, ex)
        return seen


def hook(combat) -> None:
    """HOOK combat.from_env, when the bandits are there. Order 75: behind the doors (70)."""
    if not words():                                      # off: nothing is hung on anything
        return
    combat.cover = cover = Cover(combat)
    if "rocks" in words():                               # how big each rock is: now, at the join, not at the first shot
        cover.near((0.0, 0.0), (0.0, 0.0))
    for owner, name, fn in ((combat, "trace", cover.trace), (getattr(combat, "bandits", None), "sees", cover.sees)):
        if owner is not None:
            hooks.on(owner, name).add(fn, order=75, name="cover", kind="around", replace=True)


def stop(combat, start, direction, speed: float, seconds: float) -> tuple | None:
    """For whatever shows a shot: (seconds, kind, tree or rock) where it ends, or None. The kind is one of WORDS, "built" or "doors". Never
    raises."""
    cover, found = getattr(combat, "cover", None), None
    try:
        found = cover.ends(start, direction, speed, seconds) if cover is not None else None
    except Exception as ex:  # noqa: BLE001
        log.warning("[COVER] the end of a shot is not known: %s: %s", type(ex).__name__, ex)
    try:
        return _put_up(combat, start, direction, speed, found[0] if found else seconds) or found
    except Exception as ex:  # noqa: BLE001
        log.warning("[COVER] a built wall or a door was not looked at: %s: %s", type(ex).__name__, ex)
        return found


def _put_up(combat, start, direction, speed: float, seconds: float) -> tuple | None:
    """(seconds, "built" or "doors", None) of the first wall the player built or shut door on the way, by the rules of build_solid.py and doors.py."""
    from . import build_solid, doors
    from .combat import GRAVITY
    walls = getattr(combat, "built_walls", None) if build_solid.on("shots") else None
    leaves = getattr(getattr(combat, "world", None), "doors", None) if switches.on("ALTA_DOOR_SHOTS") else None
    if walls is None and leaves is None or speed <= 0:
        return None

    def at(t):
        return (start[0] + direction[0] * speed * t, start[1] + direction[1] * speed * t, start[2] + direction[2] * speed * t - GRAVITY * t * t / 2)
    seconds = min(seconds, FAR / speed)
    pieces = max(1, math.ceil(seconds / min(BENDS, PIECE / speed)))
    for n in range(pieces):
        a, b, best = at(seconds * n / pieces), at(seconds * (n + 1) / pieces), None
        met = walls.met(a, b) if walls is not None else None
        if met is not None:
            best = met[0], "built"
        far = 1.0
        while leaves is not None:                        # doors.blocks names any shut door on the way: is there one before it?
            to = tuple(p + (q - p) * far for p, q in zip(a, b))
            door = leaves.blocks(a, to)
            part = doors._cross(a, to, *door.leaf(0.0)) if door is not None else None
            if part is None:
                break
            far *= part
            best = (far, "doors") if best is None or far < best[0] else best
            far *= 1.0 - 1e-6
        if best is not None:
            return seconds * (n + best[0]) / pieces, best[1], None
    return None
