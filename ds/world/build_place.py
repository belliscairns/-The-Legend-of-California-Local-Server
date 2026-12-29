"""Seeing a thing before it is put up, and pieces of a house that fit together (ALTA_BUILD_MENU, see build_menu.py).

WHAT THE PLAYER SEES. The game has a ghost of its own (script 36, member 29; script 36 bits 54, 71, 72). For houses it needs the scripts
DR_Placeable_OverridePlacementLogic_*, which have no number in the game's list, and it was never sent. So the thing itself is
shown where it would stand, in the form every placed thing has (loot.placed, SEEN), and moved with the player's look the way
timber.py moves a carried log (SEEN). It belongs to nobody until F: not in placing.up, never saved, gone with the join.

READ in the game's files: a turn is 15 degrees a step, raising 100 units a step up to 300; things from the hands are placed up to
300 units ahead, tents and buildings 300 to 2,500 (note game-side-2026-12-22/10-building-and-land.md).
MEASURED over the 28 house plans of data/building.json (emulator_out/swarm9/worker2/look_shapes.py, tests/test_build_menu.py):
  a floor or foundation has its zero point in a corner and goes to +X and -Y: of 25,724 pairs on one level 11 overlap; 537 of
  539 walls on the ground level stand on such a floor. A wall begins at its zero point and goes to -Y. A door stands at -270 of
  a 4 m doorway wall (or at -130, turned round), at -170 of a 2 m one (-30 turned round); windows sit in the middle.
OURS: which spot is chosen (the nearest that fits to where the player looks), that a second wall goes on top of the first, that a
floor may not lie under the ground, the reach of 1,200 units for pieces. Pieces have no bodies in the game: one walks through
walls, and an upper floor carries nobody. A floor's zero height is taken as the height one stands on (INFERRED: walls stand there)."""
from __future__ import annotations

import logging
import math
import re

from . import building, ghost
from .trade import Refused

log = logging.getLogger("ds.build_place")

EYE, LEVEL, STOREY, GRID = 160.0, 100.0, 400.0, 200.0
TURN, KIT_TURN, HIGHEST = 15.0, 90.0, 300.0
REACH = {"hand": (100.0, 300.0), "kit": (100.0, 1200.0), "house": (300.0, 2500.0)}
UNEVEN = 150.0                                           # OURS: how much the ground under a house may rise and fall more than its foundation


def turned(x: float, y: float, yaw: float) -> tuple[float, float]:
    way = math.radians(yaw)
    return x * math.cos(way) - y * math.sin(way), x * math.sin(way) + y * math.cos(way)


# --- what the pieces are like ---------------------------------------------------------------------------------
FLOORS = ((r"foundation_4m|floor_ceiling$|floor_ceiling_triangle$", (400.0, 400.0)), (r"foundation_2m|floor_ceiling_2x2", (200.0, 200.0)),
          (r"floor_ceiling_half|floor_ceiling_triangle_half|floor_2x4", (200.0, 400.0)), (r"floor_ceiling_1x4", (100.0, 400.0)))
# a piece that belongs into a wall: its name, the walls it fits into, (how far along the wall, its turn against the wall)
FITS = ((r"^door$", r"^wall4m_door(_side)?$", ((-270.0, 0.0), (-130.0, 180.0))), (r"^door$", r"^wall2m_door$", ((-170.0, 0.0), (-30.0, 180.0))),
        (r"^door_frame_4m$", r"^wall4m_door$", ((-200.0, 0.0), (-200.0, 180.0))),
        (r"^door_double$", r"^wall4m_door_double$", ((-400.0, 0.0),)),
        (r"^window_", r"^wall4m_.*window(?!_double)", ((-200.0, 0.0), (-200.0, 180.0))),
        (r"^window_", r"^wall2m_.*window", ((-100.0, 0.0), (-100.0, 180.0))))


def short(key: str) -> str:
    return key.replace("kit_piece_", "", 1)


def shape(key: str) -> tuple[str, float, float, float]:
    """("floor", x, y, 0) or ("wall", 0, length, height) or ("roof", x, y, 0) or ("in", 0, 0, 0) or ("other", 0, 0, 0)."""
    name = short(key)
    for pattern, (x, y) in FLOORS:
        if re.match(pattern, name):
            return "floor", x, y, 0.0
    if found := re.match(r"wall(\d)m", name):
        return "wall", 0.0, 100.0 * int(found[1]), 200.0 if "_half" in name else 100.0 if "_quarter" in name else 400.0
    if any(re.match(pattern, name) for pattern, _, _ in FITS):
        return "in", 0.0, 0.0, 0.0
    if name.startswith("roof_"):
        return "roof", 400.0, 200.0 if "_2m" in name else 400.0, 0.0
    return "other", 0.0, 0.0, 0.0


class Piece:
    """One kit piece as it stands (or would): its key, its zero point, its turn."""

    def __init__(self, key: str, at, yaw: float, flip: bool = False, number: int | None = None) -> None:
        self.key, self.at, self.yaw, self.flip, self.number = key, tuple(at), yaw % 360.0, flip, number
        self.kind, self.x, self.y, self.high = shape(key)

    def spot(self, u: float, v: float) -> tuple[float, float]:
        dx, dy = turned(-u if self.flip else u, v, self.yaw)
        return self.at[0] + dx, self.at[1] + dy

    def middle(self) -> tuple[float, float]:
        return self.spot(self.x / 2, -self.y / 2)

    def corners(self) -> list[tuple[float, float]]:
        return [self.spot(u, v) for u in {0.0, self.x} for v in {0.0, -self.y}]

    def covers(self, x: float, y: float, slack: float = 5.0) -> bool:
        u, v = turned(x - self.at[0], y - self.at[1], -self.yaw)
        u = -u if self.flip else u
        return -slack <= u <= self.x + slack and -self.y - slack <= v <= slack

    def clashes(self, other: "Piece") -> bool:
        """The same kind of piece fills the same place."""
        dz = other.at[2] - self.at[2]
        if self.kind == other.kind == "floor":
            return abs(dz) < 50 and self._over(other)
        if self.kind == other.kind == "wall":
            if not (dz < self.high - 5 and -dz < other.high - 5):
                return False
            ends = [turned(x - self.at[0], y - self.at[1], -self.yaw) for x, y in other.corners()]
            return all(abs(u) < 10 for u, _ in ends) and min(v for _, v in ends) < -10 and max(v for _, v in ends) > -self.y + 10
        return self.key == other.key and abs(dz) < 10 and math.dist(self.middle(), other.middle()) < 10 \
            and (self.kind in ("in",) or abs((self.yaw - other.yaw + 180) % 360 - 180) < 5)

    def _over(self, other: "Piece") -> bool:
        """Two rectangles share ground: asked by a net of points of the smaller one, 50 units from its edge (all stand on one grid)."""
        small, big = sorted((self, other), key=lambda p: p.x * p.y)
        steps = lambda size: [size * i / 4 for i in range(5)][1:4]  # noqa: E731
        return any(big.covers(*small.spot(u, -v), slack=-5.0) for u in steps(small.x) for v in steps(small.y))


def standing(b: "building.Building") -> list[Piece]:
    """Every kit piece that stands: single ones, and those of the houses by their plan (also what could not be drawn)."""
    out, kits = [], building.data()["kit"]
    for number, key in b.placing.up.items():
        thing = b.world.things.get(number)
        if thing is None:
            continue
        if key in kits:
            from .build_more import home                 # a double door's leaf hangs beside its zero point
            out.append(Piece(key, home(thing), yaw_of(thing), number=number))
        elif (building.data()["buildings"].get(key) or {}).get("plan"):
            origin, yaw = b.origin(key, thing)
            for p in building.data()["plans"][building.data()["buildings"][key]["plan"]]["pieces"]:
                if p.get("kit") and "tilt" not in p:
                    out.append(Piece(p["kit"], b._at(origin, yaw, p["at"]), yaw + p["yaw"], bool(p.get("flip"))))
    return out


def yaw_of(thing) -> float:
    """How it is turned; an open door as if it were shut."""
    shut = getattr(thing.entity, "shut_yaw", None)
    return shut if shut is not None else (thing.entity.rotation or (0.0, 0.0, 0.0))[1]


# --- where the player looks -----------------------------------------------------------------------------------
def looks_at(ground, feet, pitch: float, yaw: float, near: float, far: float) -> tuple[float, float]:
    """The spot of the ground in the middle of the picture, no nearer than `near`, no farther than `far`."""
    pitch = (pitch + 180.0) % 360.0 - 180.0
    dx, dy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    down = math.tan(math.radians(max(-89.0, min(89.0, pitch))))
    away = near
    while away < far:
        if feet[2] + EYE + away * down <= ground(feet[0] + away * dx, feet[1] + away * dy):
            break
        away += 20.0
    away = min(away, far)
    return feet[0] + away * dx, feet[1] + away * dy


def floor_at(pieces: list[Piece], x: float, y: float, below: float) -> float | None:
    """The highest floor over this spot that is not higher than `below`."""
    return max((p.at[2] for p in pieces if p.kind == "floor" and p.at[2] <= below and p.covers(x, y)), default=None)


# --- where a thing goes ----------------------------------------------------------------------------------------
class Spot:
    """Where the thing would stand now. `why`: what keeps it from standing there ("": nothing that the shapes know of)."""

    def __init__(self, at, yaw: float, why: str = "", marks=()) -> None:
        self.at, self.yaw, self.why, self.marks = tuple(round(float(v), 1) for v in at), round(yaw % 360.0, 1), why, list(marks)


def kit_spot(b, key: str, look, feet, facing: float, turns: int, lift: int) -> Spot:
    """A kit piece at the spot `look`: on the grid of what stands on this claim already, else free."""
    ground, there = b.placing._ground, standing(b)
    claim = b.claim_at(*feet[:2])
    mine = [p for p in there if claim is None or claim.holds(*p.at[:2])]
    kind, wide, long_, _ = shape(key)
    if kind == "in":
        return _into_a_wall(key, mine, look, turns)
    if not mine:                                         # the first one: anywhere, turned in steps of 15 degrees
        yaw = TURN * round(facing / TURN) + TURN * turns
        dx, dy = turned(wide / 2, -long_ / 2, yaw)
        piece = Piece(key, (look[0] - dx, look[1] - dy, 0.0), yaw)
        z = max(ground(*c) for c in (*piece.corners(), piece.middle()))
        return Spot((*piece.at[:2], z + LEVEL * lift), yaw)
    ref = min(mine, key=lambda p: math.dist(p.at[:2], look))
    yaw = ref.yaw + KIT_TURN * (round((facing - ref.yaw) / KIT_TURN) + turns)
    dx, dy = turned(wide / 2, -long_ / 2, yaw)
    u, v = turned(look[0] - dx - ref.at[0], look[1] - dy - ref.at[1], -ref.yaw)
    best = None
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            x, y = turned(GRID * (round(u / GRID) + i), GRID * (round(v / GRID) + j), ref.yaw)
            piece = Piece(key, (ref.at[0] + x, ref.at[1] + y, ref.at[2]), yaw)
            score = math.dist(piece.middle(), look)
            if kind == "wall":                           # on a floor's edge rather than half beside it or across it
                score += 150.0 * sum(_of_floor(mine, *piece.spot(0.0, v_), piece.yaw) for v_ in (-50.0, -long_ + 50.0))
            if best is None or score < best[0]:
                best = (score, piece)
    piece = best[1]
    under = floor_at(mine, *piece.middle(), feet[2] + STOREY / 2)
    land = max(ground(*c) for c in (*piece.corners(), piece.middle()))
    base = under if under is not None else ref.at[2] + LEVEL * round((min(land, feet[2] + 300) - ref.at[2]) / LEVEL)
    if kind == "floor":                                  # beside the floor that is there: at its height
        beside = [p for p in mine if p.kind == "floor" and p.at[2] <= feet[2] + STOREY / 2]
        base = min(beside, key=lambda p: (round(math.dist(p.middle(), piece.middle()) / 50), abs(p.at[2] - feet[2]))).at[2] if beside else base
        while any(p.kind == "floor" and p.clashes(Piece(key, (*piece.at[:2], base), yaw)) for p in mine):
            base += STOREY                               # a floor is there: this one is the ceiling
    elif kind == "wall":
        while (hit := next((p for p in mine if p.kind == "wall" and p.clashes(Piece(key, (*piece.at[:2], base), yaw))), None)) is not None:
            base = hit.at[2] + hit.high
    elif kind == "roof":                                 # on the walls under it; without any, where they would end
        tops = [p.at[2] + p.high for p in mine if p.kind == "wall" and p.at[2] >= base - 5 and any(piece.covers(*c) for c in p.corners())]
        base = max(tops, default=base + STOREY)
    piece = Piece(key, (*piece.at[:2], base + LEVEL * lift), yaw)
    why = ""
    if any(piece.clashes(p) for p in mine):
        why = "a piece like that stands there already"
    elif kind == "floor" and land > piece.at[2] + 60:
        why = "the ground is higher than that floor: E raises it"
    return Spot(piece.at, yaw, why)


def _of_floor(pieces: list[Piece], x: float, y: float, yaw: float) -> int:
    """For a wall that runs through this spot: 0 on the edge of the floors, 1 across one, 2 on no floor."""
    dx, dy = turned(20.0, 0.0, yaw)
    sides = [any(p.kind == "floor" and p.covers(x + s * dx, y + s * dy, 0.0) for p in pieces) for s in (1, -1)]
    return 0 if sum(sides) == 1 else 1 if all(sides) else 2


def _into_a_wall(key: str, mine: list[Piece], look, turns: int) -> Spot:
    """A door or a window goes into the nearest wall that has the hole for it; a turn puts it in the other way round."""
    name, fits = short(key), []
    for pattern, walls, places in FITS:
        if re.match(pattern, name):
            for wall in mine:
                if wall.kind == "wall" and re.match(walls, short(wall.key)):
                    along, turn = places[turns % len(places)]
                    fits.append(Piece(key, (*wall.spot(0.0, along), wall.at[2]), wall.yaw + turn))
    if not fits:
        return Spot((*look, 0.0), 0.0, f"a {'door' if 'door' in name else 'window'} needs a wall with a hole for it")
    free = [p for p in fits if not any(p.clashes(q) for q in mine)]
    best = min(free or fits, key=lambda p: math.dist(p.at[:2], look))
    return Spot(best.at, best.yaw, "" if free else "every such wall has one already")


def house_spot(b, key: str, look, facing: float, turns: int, lift: int) -> Spot:
    """A whole house, its middle at `look` and its front to the player; its thing in the world is its first piece."""
    ground, plan = b.placing._ground, building.data()["plans"][building.data()["buildings"][key]["plan"]]
    x0, y0, x1, y1 = plan["box"]
    yaw = TURN * round(facing / TURN) + 180.0 + TURN * turns
    dx, dy = turned((x0 + x1) / 2, (y0 + y1) / 2, yaw)
    origin = (look[0] - dx, look[1] - dy)
    corners = [(origin[0] + u, origin[1] + v) for u, v in (turned(cx, cy, yaw) for cx, cy in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)))]
    heights = [ground(*c) for c in (*corners, look)]
    z = max(heights) + LEVEL * lift
    first = b.anchor(key)
    at = b._at((*origin, z), yaw, first["at"])
    deep = -min(p["at"][2] for p in plan["pieces"])
    why = ""
    if max(heights) - min(heights) > UNEVEN + deep:
        why = "the ground is too uneven there"
    claim = b.claim_at(*look)
    if claim is not None and not all(claim.holds(*c) for c in corners):
        why = why or "it would stand over the edge of your land"
    new = _Box(origin, yaw, plan["box"])
    if any(new.touches(_Box((x, y), turn, box)) for _, x, y, turn, box in b.footprints()) \
            or any(new.holds(*p.middle()) for p in standing(b) if p.number is not None):
        why = why or "another building stands there"
    return Spot(at, yaw + first["yaw"], why, [(*c, ground(*c)) for c in corners])


class _Box:
    """The ground a house stands on."""

    def __init__(self, origin, yaw: float, box) -> None:
        self.origin, self.yaw, self.box = origin, yaw, box

    def holds(self, x: float, y: float) -> bool:
        u, v = turned(x - self.origin[0], y - self.origin[1], -self.yaw)
        return self.box[0] < u < self.box[2] and self.box[1] < v < self.box[3]

    def corners(self) -> list:
        x0, y0, x1, y1 = self.box
        return [(self.origin[0] + u, self.origin[1] + v) for u, v in (turned(*c, self.yaw) for c in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)))]

    def touches(self, other: "_Box") -> bool:
        """The separating-axis rule, as building.Claim.overlaps."""
        for one, two in ((self, other), (other, self)):
            there = [turned(x - one.origin[0], y - one.origin[1], -one.yaw) for x, y in two.corners()]
            if min(u for u, _ in there) >= one.box[2] or max(u for u, _ in there) <= one.box[0] \
                    or min(v for _, v in there) >= one.box[3] or max(v for _, v in there) <= one.box[1]:
                return False
        return True


def thing_spot(b, key: str, look, feet, facing: float, turns: int, lift: int) -> Spot:
    """Anything else, its front to the player: on the ground, or on the floor of a house."""
    from . import furnish                                # ALTA_FURNISH=props: what hangs on a wall
    if (hung := furnish.wall_spot(b, key, look, feet, turns, lift)) is not None:
        return hung
    yaw = facing + 180.0 + TURN * turns
    floor = floor_at(standing(b), *look, feet[2] + 100.0)
    land = b.placing._ground(*look)
    return Spot((*look, (land if floor is None else max(land, floor)) + LEVEL * lift), yaw)


# --- the thing that is shown -----------------------------------------------------------------------------------
class Preview:
    """What the player holds in front of them until F. `key`: what it is; `do(pose)` puts it up and takes what it costs (raises
    Refused, and then nothing was taken); `again`: another one may follow at once (kit pieces)."""

    def __init__(self, b, key: str, do, again: bool = False) -> None:
        self.b, self.world, self.key, self.do, self.again = b, b.world, key, do, again
        self.house = bool((building.data()["buildings"].get(key) or {}).get("plan"))
        self.kit = key in building.data()["kit"]
        self.far = REACH["kit" if self.kit else "house" if self.house or key == building.RANCH or key in building.data()["claims_land"] else "hand"]
        self.turns = self.lift = 0
        self.spot: Spot | None = None
        self.numbers: list[int] = []                     # the thing, then the posts at a house's or a design's corners (OURS; none for a claim)
        self.moved = -math.inf

    def look(self, feet, pitch: float, yaw: float) -> None:
        """The player moved or looked elsewhere: at most 30 times a second."""
        if self.world.clock - self.moved < 0.033:
            return
        self.moved = self.world.clock
        facing = TURN * round(yaw / TURN) if not self.kit else yaw
        near, far = self.far
        if self.house:                                   # nobody is walled in by the house that comes up
            x0, y0, x1, y1 = building.data()["plans"][building.data()["buildings"][self.key]["plan"]]["box"]
            near = math.hypot(x1 - x0, y1 - y0) / 2 + 200.0
        at = looks_at(self.b.placing._ground, feet, pitch, yaw, near, max(near, far))
        if self.kit:
            spot = kit_spot(self.b, self.key, at, feet, facing, self.turns, self.lift)
        elif self.house:
            spot = house_spot(self.b, self.key, at, facing, self.turns, self.lift)
        else:
            spot = thing_spot(self.b, self.key, at, feet, facing, self.turns, self.lift)
        self._show(spot)

    def _show(self, spot: Spot) -> None:
        old, self.spot = self.spot, spot
        if not self.numbers:
            self._bring()
        elif old is None or (old.at, old.yaw) != (spot.at, spot.yaw):
            for number, (at, yaw) in zip(self.numbers, self._things()):
                if number in self.world.things:
                    self.world.move_thing(number, at, yaw)
        ghost.look(self)                                 # ALTA_GHOST: green or red

    def _things(self) -> list:
        return [(self.spot.at, self.spot.yaw), *((tuple(round(v, 1) for v in m), self.spot.yaw) for m in self.spot.marks)]

    def _bring(self) -> None:
        from . import build_more, build_solid, loot, placing, prompts
        row = build_more.shown_row(self.b.placing.row(self.key))
        for k, (at, yaw) in enumerate(self._things()):
            thing = ghost.bring(self, row, at, yaw) if not k else None       # ALTA_GHOST; None: the plain picture
            part = loot.placed(building.POST) if k or ("own" in row and "mesh" not in row) else placing.picture(row)
            part = (part[0], part[1] & ~placing.SOLID, part[2])      # only shown: it moves with the look and must push nobody
            try:
                thing = thing or self.world.add_thing(loot._spawn(loot.BAG_CARRIER, build_solid.shown(part), at, yaw))
            except ValueError as ex:                     # no room: a post less; without the thing itself nothing is shown
                if k:
                    break
                raise Refused(str(ex)) from None
            thing.join = True                            # it goes with the join (kept.py)
            prompts.hide(self.world, thing.number)
            self.numbers.append(thing.number)
            self.b.ghosts.add(thing.number)

    def gone(self) -> bool:
        """The world took it away: a new join."""
        return bool(self.numbers) and self.numbers[0] not in self.world.things

    def turn(self, steps: int) -> None:
        self.turns, self.moved = self.turns + steps, -math.inf

    def raise_(self, steps: int) -> None:
        low = -int(HIGHEST / LEVEL) if self.kit else 0
        self.lift, self.moved = max(low, min(int(HIGHEST / LEVEL), self.lift + steps)), -math.inf

    def put(self) -> str:
        """F. -> what the player reads. Raises Refused: then nothing stands and nothing was taken."""
        if self.spot is None:
            raise Refused("look where it should stand")
        if self.spot.why:
            raise Refused(self.spot.why)
        from .placing import Pose                        # here: placing.py is still being read when building.py needs this file
        return self.do(Pose(self.spot.at, self.spot.yaw, True, self.reach()))

    def reach(self) -> float:
        return self.far[1] + (1600.0 if self.house else 600.0 if self.kit else 0.0)

    def end(self) -> None:
        ghost.end(self)
        for number in self.numbers:
            self.world.remove_thing(number)
            self.b.ghosts.discard(number)
        self.numbers, self.spot = [], None
