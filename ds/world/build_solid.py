"""What the player builds is solid: things, walls, floors, stairs, houses; and a wall stops shots (ALTA_BUILD_SOLID, off without it).

  ALTA_BUILD_SOLID=things     furniture, stations and boxes the player puts up
                   pieces     walls, floors, roofs, stairs and doors one builds, and every piece of a house
                   shots      a built wall, floor or shut door-less wall stops shots, blows and what a bandit sees; through the hole of
                              a door or a window they go. Rules of the server only: nothing of it is sent
  (a list with commas; 1: all three)
  ALTA_TENT_SOLID=1   the tent's canvas stops the body: its two sides and its back; one goes in and out at the open front. Needs none of the
                      words above. The bit is the one that was SEEN on doors, but the tent's mesh was never sent with it: NOT SEEN yet
  ALTA_SLED_SOLID=1   a log sled that stands (the small one and the big one) stops the body; while it is pulled by hand or hitched to a
                      horse it does not. Needs none of the words above. NOT SEEN: the sled's mesh was never sent with the bit, and the
                      bit was never changed on a thing that already stands. Off without it: the sleds are as they were

THE FORM. Bit 47 of script 36, "it has collision" (READ DR_Component_Placeable state 47: if !params.DisableCollision). SEEN in run
073115: a settlement's door with the same script, the same values and the same bit stopped the body. A placed thing with
ALTA_PLACE_SOLID sends exactly those bytes (MEASURED, tests/test_build_solid.py), but ALTA_PLACE_SOLID left out the pieces of a
house, and it made the thing that is only SHOWN before it stands solid too: the player pushed against his own ghost. Here the shown
one is never solid. How well a mesh stops a body is the mesh's own matter (its collision shape): UNKNOWN for each, so look in a run.
NOT SOLID: what the game's own recipes say has no collision (candles, the ranch's claim: READ DisableCollision), rugs and hanging
lamps (OURS), and without its own switch the tent. THE TENT: here it said that its true picture is another one, and that was wrong.
READ DCR_Building_Tent: StaticMeshCustomized SMC_Tent and no DisableCollision, so the game's tent has collision. MEASURED in the game's
files: the one mesh of SMC_Tent is SM_Gameplay_PlayerTent_B, the one sent here, profile BlockAll, and its shape is its own triangles:
canvas on three sides, hollow, open at the front. So the bit makes the canvas solid and one still walks into it.
The game itself keeps the body out of a solid thing, so nothing may come up where the player stands: put_up() refuses that (OURS).
THE SLEDS (28 December 2026, the owner's note 79: "log sled no hitbox"). They were in the list of what is never solid, with the reason
"they move: a solid thing drawn after the player would push him". READ all_DCR.txt 47405 DCR_LogSled and 47438 DCR_LogSled_Big: no
DisableCollision in either recipe, so by the rule above (state 47) the game's sleds have collision; the small one's RigidBodyParams also
say CollideWithPlayer=true (the big one's list does not name it: what its rigid body does to a player is UNKNOWN). With ALTA_SLED_SOLID
the bit is on while the sled stands and off while it moves (Sleds.step), so the reason of old still holds. OURS: a sled comes up without
the bit, however it comes (put up, out of a save, unpacked), and gets it at the next look, a quarter of a second later; and it gets it only
while the player is off the sled (SLED_CLEAR), so none turns solid round the body. A join begins in the same way: the sled of a kept world
that he comes in on loses the bit until he has stepped off. So a sled that comes up beside him is never refused as in his way.

SHOTS. A wall is the plane of its mesh, 4 m or 2 m long (build_place.shape, the measures of the game's own plans). OURS: the holes: a
door's 140 wide and 250 high at the place the door goes into (build_place.FITS), a window's 60 each way of its middle from 90 to 230.
Only what is drawn counts: a house's piece without a picture stops nothing."""
from __future__ import annotations

import logging
import math

from .. import switches
from . import hooks
from .trade import Refused

log = logging.getLogger("ds.build_solid")

SWITCH = "ALTA_BUILD_SOLID"
WORDS = ("things", "pieces", "shots")
TENT_SWITCH = "ALTA_TENT_SOLID"
BIT = 1 << 47                                            # placing.SOLID, doors.HAS_COLLISION
TENTS = ("building_tent", "temp_player_tent_customizable")       # both are SM_Gameplay_PlayerTent_B
SLED_SWITCH = "ALTA_SLED_SOLID"
SLEDS = ("log_sled", "log_sled_big")                     # they move: a solid thing drawn after the player would push him. The bit: Sleds.step alone
SLED_LOOK, SLED_CLEAR = 0.25, 150.0                      # OURS: seconds between two looks; so far from its middle he is off it (times its scale)
SOFT = ("land_claim_main_base", "furniture_rug_bear")
SOFT_WORDS = ("candle", "sconce", "wall_light", "picture_frame", "_rug")
CLOSED_DOUBLE = (1891, 8235)                             # both leaves in one mesh: nobody can open it (without ALTA_BUILD_MORE=double), so one walks through
BODY, HEAD = 90.0, 160.0                                 # as doors.py: the middle of a body above its feet; a head
STEP_UP, TALL = 45.0, 190.0                              # OURS: so high one steps; so high a body is
WIDE = 45.0                                              # OURS: a body's half width and a little
BESIDE = 170.0
# the tent's canvas, (from x, to x, from y, to y) round its middle, its front at +y: MEASURED, the 474 triangles of its collision shape cut
# every 10 from 30 to 190 high: the sides, the back, and the two halves of the front, which come closest to each other at head height
CANVAS = ((-260.0, -222.0, -195.0, 170.0), (222.0, 260.0, -195.0, 170.0), (-260.0, 260.0, -195.0, -175.0),
          (-260.0, -126.0, 150.0, 170.0), (126.0, 260.0, 150.0, 170.0))
DOOR_WIDE, DOOR_HIGH = 140.0, 250.0
WINDOW_HALF, WINDOW_LOW, WINDOW_HIGH = 60.0, 90.0, 230.0


def on(word: str) -> bool:
    if not switches.on(SWITCH, other=True):
        return False
    said = switches.text(SWITCH).strip().lower()
    return said in switches.ON_WORDS or word in {w.strip() for w in said.split(",")}


def tent_on() -> bool:
    return switches.on(TENT_SWITCH)


def sled_on() -> bool:
    return switches.on(SLED_SWITCH)


def soft(key: str) -> bool:
    return key in SOFT or key in SLEDS or key in TENTS and not tent_on() or any(w in key for w in SOFT_WORDS)


def picture(part: tuple, row: dict) -> tuple:
    """HOOK placing.picture: the script of a thing that stands, with the bit when its kind is solid."""
    word = "pieces" if row.get("kit") or row.get("plan") else "things"
    if not (on(word) or row.get("canvas")) or row.get("soft") or row.get("mesh") in CLOSED_DOUBLE:
        return part
    script, bits, values = part
    return script, bits | BIT, values


def piece(part: tuple, mesh: int) -> tuple:
    """HOOK building._stand: a piece of a house, the mailbox, a table."""
    return (part[0], part[1] | BIT, part[2]) if on("pieces") and mesh not in CLOSED_DOUBLE else part


def shown(part: tuple) -> tuple:
    """HOOK build_place.Preview._bring: what is only shown is never solid."""
    return (part[0], part[1] & ~BIT, part[2]) if on("things") or on("pieces") or tent_on() else part


def mark(row: dict | None, key: str) -> dict | None:
    """HOOK placing.row: picture() is asked with the row alone, so the row says that its thing is not solid, or
    that it is a tent whose canvas is."""
    if row is not None and key in TENTS and tent_on():
        return {**row, "canvas": True}
    return {**row, "soft": True} if row is not None and (on("things") or on("pieces")) and soft(key) else row


# --- nobody is walled in ----------------------------------------------------------------------------------------------
def in_the_way(b, key: str, pose) -> bool:
    """The body stands where this would come up."""
    from . import build_place, building
    if pose is None or b.world.player is None or soft(key):
        return False
    x, y, z = b.world.player.position
    if key in TENTS:
        return in_canvas(pose.at, pose.yaw, x, y, z)
    if key in building.data()["kit"]:
        if not on("pieces"):
            return False
        return _meets(build_place.Piece(key, pose.at, pose.yaw), x, y, z)
    house = building.data()["buildings"].get(key)
    if house is not None:                                # one that is shown comes up well in front of him; one of a building site, one
        if not on("pieces") or not house.get("plan") or b.anchor(key) is None:      # put back or unpacked comes up where it was marked
            return False
        first = b.anchor(key)
        yaw = pose.yaw - first["yaw"]
        dx, dy = build_place.turned(*first["at"][:2], yaw)
        origin = (pose.at[0] - dx, pose.at[1] - dy, pose.at[2] - first["at"][2])
        return any(_meets(build_place.Piece(p["kit"], b._at(origin, yaw, p["at"]), yaw + p["yaw"], bool(p.get("flip"))), x, y, z)
                   for p in building.data()["plans"][house["plan"]]["pieces"] if p.get("kit") and "tilt" not in p)
    return on("things") and math.dist((x, y), pose.at[:2]) < WIDE + 15.0 and -TALL < pose.at[2] - z < TALL


def in_canvas(at, yaw: float, x: float, y: float, z: float) -> bool:
    """A body with its feet there would be in a side of the tent that stands at `at`. In its middle and at its front there is room."""
    from . import build_place
    u, v = build_place.turned(x - at[0], y - at[1], -yaw)
    return -TALL < at[2] - z < TALL and any(x0 - WIDE < u < x1 + WIDE and y0 - WIDE < v < y1 + WIDE for x0, x1, y0, y1 in CANVAS)


def _meets(new, x: float, y: float, z: float) -> bool:
    """A body with its feet there would be in this wall or floor."""
    from . import build_place
    up = new.at[2] - z                                   # how high the piece's zero point is above the feet
    if new.kind == "floor":
        return STEP_UP < up < TALL and new.covers(x, y, WIDE)
    if new.kind == "wall":
        u, v = build_place.turned(x - new.at[0], y - new.at[1], -new.yaw)
        if abs(u) >= WIDE or not -new.y - WIDE < v < WIDE or not -new.high < up < TALL:
            return False
        return not any(low + WIDE / 2 < v < high - WIDE / 2 and bottom <= 0 for low, high, bottom, _top in holes(new.key))
    return False                                         # a door swings away from him, a roof is over him


def beside(b, number: int) -> tuple:
    """HOOK building.beds: where one wakes up at this bed. Its own place without the word; else a free spot next to it, for one would
    come to stand inside a solid thing. OURS: 170 from its middle, on the same floor, with no wall between."""
    from . import build_place
    thing = b.world.things[number]
    if not on("things"):
        return tuple(thing.place)
    x, y, z = thing.place
    pieces, yaw = build_place.standing(b), build_place.yaw_of(thing)
    floor = build_place.floor_at(pieces, x, y, z + 50.0)
    for turn in (90.0, -90.0, 0.0, 180.0, 45.0, -45.0, 135.0, -135.0):
        dx, dy = build_place.turned(BESIDE, 0.0, yaw + turn)
        at = x + dx, y + dy
        if build_place.floor_at(pieces, *at, z + 50.0) != floor:
            continue
        if any(_meets(p, x + dx * part, y + dy * part, z) for p in pieces for part in (0.5, 0.75, 1.0)):
            continue
        if any(n != number and not b.is_part(n) and b.placing.up.get(n) not in b_kit() and t.kind != "animal" and math.dist(t.place[:2], at) < WIDE + 45.0
               and abs(t.place[2] - z) < TALL for n, t in b.world.things.items()):
            continue
        if tent_on() and any(k in TENTS and n in b.world.things and in_canvas(
                b.world.things[n].place, build_place.yaw_of(b.world.things[n]), *at, z) for n, k in b.placing.up.items()):
            continue
        return round(at[0], 1), round(at[1], 1), z
    return tuple(thing.place)


def b_kit() -> dict:
    from . import building
    return building.data()["kit"]


def _hook_placing(placing) -> None:
    if getattr(placing, "_solid_hooked", False):
        return
    placing._solid_hooked, put_up = True, placing.put_up

    def solid_put_up(key: str, *args, **kw) -> str:
        if placing.building is not None and in_the_way(placing.building, key, kw.get("pose")):
            raise Refused("you stand in its way: take a step back")
        return put_up(key, *args, **kw)
    placing.put_up = solid_put_up


# --- the sleds: solid while they stand, not while they move (ALTA_SLED_SOLID) ---------------------------------------------
def set_bit(thing, solid: bool) -> bool:
    """The collision bit of script 36 on a placed thing that stands already. -> it was changed. Its whole script data goes once more
    with the new value (as treasure.hush, ghost.tell, bandit_lights._put: written once and thrown away first, so what cannot be
    written is never put there, and then raises). NOT SEEN in the game for this bit."""
    from . import loot, spawns
    entity = thing.entity
    rows = getattr(entity, "ds_instances", None)
    if not rows or not callable(getattr(entity, "ds_lost", None)):
        return False
    at = next((n for n, inst in enumerate(rows) if inst.get("script") == loot.PLACEABLE), None)
    if at is None:
        return False
    state = rows[at]["state"]
    now = int(state.get("branch_value") or 0)
    want = now | BIT if solid else now & ~BIT
    if want == now:
        return False
    row = dict(rows[at], state=dict(state, branch_value=want))               # a new row: the old one may be another thing's too
    form = entity.ds_form
    spawns.encode_ds_data([*rows[:at], row, *rows[at + 1:]], form.get("mode", spawns.SYNC_REMOTE), 0, form.get("guid_index"), form.get("guid_count"))
    rows[at] = row
    entity.ds_lost(True)
    return True


class Sleds:
    """One for each join, only with ALTA_SLED_SOLID. Every SLED_LOOK seconds: a sled that is pulled by hand (timber.tow) or hitched to
    a horse (timber.hitched, big_sled.py) loses the bit, one that stands has it. timber.py and big_sled.py are not asked to tell: this
    reads what they keep."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self._game, self.warned = self.world.things, set()

    def here(self) -> bool:
        return _sleds is self and self.world.things is self._game and sled_on()

    def moves(self, number: int) -> bool:
        timber = getattr(self.server, "timber", None)
        hitched = getattr(timber, "hitched", None)
        return timber is not None and (getattr(timber, "tow", None) == number or hitched is not None and hitched[0] == number)

    def standing(self) -> list[tuple]:
        """[(number, thing, the player is on it or right beside it)] of the sleds that are up."""
        placing, player, out = getattr(self.world, "placing", None), self.world.player, []
        for number, key in list(getattr(placing, "up", {}).items()):
            thing = self.world.things.get(number)
            if key not in SLEDS or thing is None:
                continue
            near = False
            if player is not None:
                x, y, z = player.position
                wide = SLED_CLEAR * float((placing.row(key) or {}).get("scale") or 1.0)
                near = math.dist((x, y), thing.place[:2]) < wide and -TALL < thing.place[2] - z < TALL
            out.append((number, thing, near))
        return out

    def begin(self) -> None:
        """At the join, before the game is told of anything: in a kept world (ALTA_WORLD_START) a sled still has its bit, and he may
        come in on it."""
        for number, thing, near in self.standing():
            if near and set_bit(thing, False):
                log.info("[BUILD] the sled (entity %d) stands where he comes in: solid when he has stepped off", number)

    def step(self) -> None:
        for number, thing, near in self.standing():
            solid = not self.moves(number)
            if solid and near:                           # OURS: it came up beside him, or he let it go there: it waits until he has stepped off
                continue
            if set_bit(thing, solid):
                log.info("[BUILD] the sled (entity %d) %s", number, "stands: it stops the body" if solid else "moves: one walks through it")

    def look(self, first: bool = False) -> None:
        if not self.here():
            return
        try:
            self.begin() if first else self.step()
        except Exception as ex:  # noqa: BLE001 - said once: a sled one walks through is no loss
            if repr(ex) not in self.warned:
                self.warned.add(repr(ex))
                log.warning("[BUILD] the sleds were not looked at: %s: %s", type(ex).__name__, ex)
        self.world.at(self.world.clock + SLED_LOOK, self.look)


_sleds: "Sleds | None" = None                            # the one of the newest join


# --- shots ------------------------------------------------------------------------------------------------------------
def holes(key: str) -> list[tuple[float, float, float, float]]:
    """[(from, to along the wall (0 to minus its length), bottom, top)] of a wall's holes."""
    name = key.replace("kit_piece_", "", 1)
    if "opening_arched" in name:
        return [(-170.0, -30.0, 0.0, DOOR_HIGH)]
    if name == "wall4m_door_double":
        return [(-340.0, -60.0, 0.0, DOOR_HIGH)]
    if "_door" in name:
        return [(-270.0, -130.0, 0.0, DOOR_HIGH)] if name.startswith("wall4m") else [(-170.0, -30.0, 0.0, DOOR_HIGH)]
    if "_window" not in name:
        return []
    if name.startswith("wall2m"):
        return [(-100.0 - WINDOW_HALF, -100.0 + WINDOW_HALF, WINDOW_LOW, WINDOW_HIGH)]
    half = 2 * WINDOW_HALF if "double" in name else WINDOW_HALF
    return [(-200.0 - half, -200.0 + half, WINDOW_LOW, WINDOW_HIGH)]


class Walls:
    """The walls and floors that stand and are drawn. Asked for every shot, so the list is made again only when something changed."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self._of, self._pieces, self.stopped = None, [], 0

    def _building(self):
        return getattr(getattr(self.world, "placing", None), "building", None)

    def pieces(self) -> list:
        from . import build_place
        b = self._building()
        if b is None:
            return []
        now = (id(b), b._seen, len(b.placing.up), sum(map(len, b.parts.values())))
        if now != self._of:
            drawn = {tuple(round(v) for v in b.world.things[n].place) for parts in b.parts.values() for n in parts if n in b.world.things}
            drawn |= {tuple(round(v) for v in b.world.things[n].place) for n in b.parts if n in b.world.things}
            self._pieces = [p for p in build_place.standing(b) if p.kind in ("wall", "floor")
                            and (p.number is not None or tuple(round(v) for v in p.at) in drawn)]
            self._of = now
        return self._pieces

    def met(self, a, b) -> tuple | None:
        """(how far along the way from a to b, 0 to 1, the piece) of the first one that is hit; None: the way is free."""
        from .build_place import turned
        best, reach = None, math.dist(a[:2], b[:2]) + 600.0
        for p in self.pieces():
            if abs(p.at[0] - a[0]) > reach or abs(p.at[1] - a[1]) > reach:
                continue
            (u0, v0), (u1, v1) = (turned(q[0] - p.at[0], q[1] - p.at[1], -p.yaw) for q in (a, b))
            w0, w1 = a[2] - p.at[2], b[2] - p.at[2]
            if p.kind == "wall":
                if (u0 > 0) == (u1 > 0):
                    continue
                t = u0 / (u0 - u1)
                v, w = v0 + (v1 - v0) * t, w0 + (w1 - w0) * t
                hit = -p.y <= v <= 0.0 and 0.0 <= w <= p.high and not (
                    any(low < v < high and bottom < w < top or low < v < high and bottom <= 0 and w < top for low, high, bottom, top in holes(p.key)))
            else:
                if (w0 > 0) == (w1 > 0):
                    continue
                t = w0 / (w0 - w1)
                hit = p.covers(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, 0.0)
            if hit and (best is None or t < best[0]):
                best = (t, p)
        return best

    # around the same three calls as doors.py, one place further in
    def trace(self, go, start, direction, shot, targets):
        found = go(start, direction, shot, targets)
        try:
            hit = found[0]
            if hit is None or not on("shots"):
                return found
            from .combat import GRAVITY
            t = hit.after
            end = [s + d * shot.speed * t for s, d in zip(start, direction)]
            end[2] -= GRAVITY * t * t / 2
            if self.met(start, end) is None:
                return found
            self.stopped += 1
            log.info("[BUILD] a shot stops at a built wall")
            return None, found[1]
        except Exception as ex:  # noqa: BLE001 - a shot must never fail for a wall
            log.warning("[BUILD] a shot was not looked at: %s: %s", type(ex).__name__, ex)
            return found

    def in_reach(self, go, b, ahead):
        numbers = go(b, ahead)
        try:
            if not numbers or not on("shots"):
                return numbers
            eye, things = self.server.combat.eye(), self.world.things
            return [n for n in numbers if n not in things or self.met(eye, (*things[n].place[:2], things[n].place[2] + BODY)) is None]
        except Exception as ex:  # noqa: BLE001
            log.warning("[BUILD] a blow was not looked at: %s: %s", type(ex).__name__, ex)
            return numbers

    def sees(self, go, mind, feet):
        seen = go(mind, feet)
        try:
            if seen and on("shots") and self.met(mind.eye(), (feet[0], feet[1], feet[2] + HEAD)) is not None:
                return False
        except Exception as ex:  # noqa: BLE001
            log.warning("[BUILD] a look was not looked at: %s: %s", type(ex).__name__, ex)
        return seen

    def hook(self) -> None:
        combat = getattr(self.server, "combat", None)
        if combat is None or not on("shots"):
            return
        combat.built_walls = self                        # cover.stop: where a shot is shown to end
        for owner, name, fn in ((combat, "trace", self.trace), (combat, "in_reach", self.in_reach),
                                (getattr(combat, "bandits", None), "sees", self.sees)):
            if owner is None:
                continue
            try:                                         # 72: just behind doors.py's 70, for the same reason
                hooks.on(owner, name).add(fn, order=72, name="walls", kind="around", replace=True)
            except hooks.HookClash as ex:
                log.warning("[BUILD] built walls do not count for %s: %s", name, ex)


def joined(server) -> None:
    """HOOK: ds/server.py, by name. Raises nothing that the caller does not log."""
    global _sleds
    server.built_walls, _sleds = None, None
    placing = getattr(getattr(server, "trade", None), "placing", None)
    if placing is None or not (switches.on(SWITCH, other=True) or tent_on() or sled_on()):
        return
    _hook_placing(placing)
    if sled_on():
        _sleds = Sleds(server)
        _sleds.look(first=True)
    if not switches.on(SWITCH, other=True):              # the tent alone
        return
    server.built_walls = Walls(server)
    server.built_walls.hook()
