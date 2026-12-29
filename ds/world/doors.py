"""Doors that open and shut with F: those of the settlements, outposts and strongholds, and the game's rules for the doors a
player builds (swarm 12, worker 16, 25 December 2026). NOTHING of it was in a game yet.

  ALTA_DOORS=1          the doors of the settlements stand where the game stands them, while the player is near, with the button
                        "[F] Open" / "[F] Close"; F swings the leaf. Needs ALTA_OUTPOSTS=1 (where the settlements are) and, for
                        the button, ALTA_PROMPTS=1. =stand: they only stand (no button, no F): the first step for a hidden run.
                        =button: they stand and show the button, F does nothing yet: the second step (this button has no name)
  ALTA_DOORS_SHOWN=8    how many are in the game at once, the nearest ones (730 bits of every message each); 1 to 40
  ALTA_DOOR_SWING=1     the leaf turns at the game's speed, 360 degrees a second, in steps of 0.05 s; without it at once
  ALTA_DOOR_SWING=smooth  OURS (the owner's bug 16 of 26 December, "door laggy animation"): the five steps of 18 degrees were seen one by
                        one. Now the leaf has a new direction in every message, starts and stops softly, and needs SOFT seconds
  ALTA_DOOR_SOUNDS=1    the door's own sounds at its hinge (needs ALTA_SOUNDS=1)
  ALTA_DOOR_SOLID=1     who walks through a shut door is put back (the server's rule: the mesh as it is sent stops no body in
                        the game). Not who was put there by the server (/tp, waking up), and not who lies down
  ALTA_DOOR_COLLIDES=1  the door's mesh is sent with the game's own collision, bit 47 of script 36 (READ; NEVER SENT by this
                        server): then the game's own body should stop at it. A hidden run of its own
                        Not a saloon's leaves: F does not open those, they would shut the place (since 25 December)
  ALTA_DOOR_NAME=1      the button has a name, the game's own word for its doors in the build menu: without one the game draws only a
                        ring and no "[F] Open" (SEEN, run 073341)
  ALTA_DOOR_AIM=1       F and the button work wherever the look meets the leaf within reach, not only within 15 degrees of the dot in
                        its middle. OURS: the owner's own F of run 110030 came while he looked past the dot. What lies nearer to the
                        middle of the picture still comes first
  ALTA_DOOR_SHOTS=1     a shut door stops the player's shots and blows, the bandits' shots, and what a bandit sees
  ALTA_DOOR_FOLK=1      a shut door opens for the people of the place who come to it and shuts behind them
  ALTA_DOOR_NOISE=1     who is on the bandits' list within 10 m hears a door the player opens or shuts: bandits, and the
                        armed people of a settlement as well
  ALTA_DOOR_SALOON=1    the saloon's two leaves swing away from a player within 3.5 m and fall back
  ALTA_DOOR_BUILT=1     the single doors a player builds (build_menu.py) swing by these rules too: always to the same side, with
                        sound, steps, body and shots. Without it build_menu.py turns them as before

WHAT THE GAME DOES (READ, emulator_out/swarm4/game-side/reader/out):
  The houses are the map's own (MEASURED: the game's log of the owner's session names the settlements' "Resident_Client_Level"),
  the doors are not: each is a thing of the server, listed with place and direction in the settlement's own list (1,587 doors in
  84 kinds of places; data/settlement_doors.json, emulator_out/swarm12/w16/make_doors.py). No door was ever sent by this server.
  DR_Door.txt (script 23, its body 29): the leaf is a body of its own that hangs on a hinge at the mesh's zero point (socket
    Phys_Hinge at 0, 0, 125 on every door mesh, READ in the meshes) and reaches to +Y (socket UI_Interact at 0.1, 67.8, 122.9: the
    middle of the leaf, so it is 135.6 wide, INFERRED). A motor turns it at 360 degrees a second between 0 and OpenMaxAngle (90) times
    DirectionSign: +1 for a door of a settlement, -1 for a kit piece that is not mirrored (OpenCounterClockwise). It always opens
    to the same side; who stands in its way is pushed aside. F ("Open" / "Close", the game's texts 452 and 874) flips DesireOpen,
    not more often than every 0.33 s. Sounds: OpenSound when it leaves the frame, PushSound when it is told to shut, CloseSound when
    it is shut. For 0.5 s after it leaves or reaches the frame within 2 s of an F, the AI hears it within 1,000 units of the head of
    who pressed. An agent who needs to pass opens it (AutoOpened) and it shuts behind him; when he died it stays open. Nothing of a
    door is saved, and the doors of a place start shut when the place wakes (state 39).
  DR_PlayerBody_Interact.txt states 35 to 39: F asks the target's ITF_IPermissions. A door's body carries none, so IN THE GAME ANY
    PLAYER OPENS ANY DOOR, a built one too. DR_CompanyOnlyDoor (a wall of a dungeon that lets one company through, no key) has no
    number in the game's dictionary and its mesh has none either: it cannot be sent, and nothing here stands for it.
  DR_SwingDoor.txt (the saloon, 10 leaves in 5 places): no key. While a player is within 350 units a motor turns the leaf away from
    him, up to 120 degrees; a spring brings it back. It stops no body of a building and no shot (CollideWithStatic false).

WHAT IS SENT: no new script, member or number. A door is a thing that shows one mesh (script 36 on the plain item recipe, SEEN for
tents, camp fires and what a player puts up); the meshes, the two texts and the sounds have numbers in the game's dictionary,
nothing is announced. It is turned as a carried log is moved (world.move_thing, SEEN). The button is prompts.py's one entity, as a
chest has it, BUT WITHOUT A NAME: script 6 goes out with its three bits and no member, where a chest's carries the name's text.
READ: the game's own door has no name either (DR_Door makes a DR_IInteractableDefault and no DR_Component_WorldObject), and its
dictionary has no text for one. prompts.py makes the same nameless button for an animal without a name text (its UNNAMED) and
for a put-up thing without one; that one of them was in a game is NOT on record. So the button has a step of its own:
ALTA_DOORS=button.
THE MESH STOPS NO BODY IN THE GAME (READ, loot.py: script 36 is sent with bit 34 only; bit 47 "it has collision" leads to the
state Static Mesh Collision, DR_Component_Placeable 258 to 259, and stays off). With ALTA_DOOR_COLLIDES=1 the bit is sent, as
ALTA_PLACE_SOLID does it for what a player puts up, and the shut door stops the body (SEEN, run 110948). UNKNOWN: whether the collision turns with the leaf.
NOT the game's own form: DR_Door needs a second entity (DR_Void, no number in the dictionary), a NodeHandle of a physics body and
four remote actions that were never sent by this server; whether the game takes them is UNKNOWN, so they are not guessed here.

OURS: how many doors are in the game and from how far; that the leaf is drawn in steps; that a door is solid for the server only
at its shut place (the open leaf is in nobody's way); that bars (the jail door) stop a body and no shot or look; when a place
"sleeps" (the player farther than its radius for 10 s: its doors are shut again, the game ties that to the place's AI); that people open a
door they come within 1.5 m of (the game: the one in their path).
Nothing is saved: after a start of the server every door is shut, as in the game. In a kept world (ALTA_WORLD_START=1) the doors
live on over a leave and a join as they stand, WHEN the player comes in at the place (a saved player, ALTA_SAVE) or is back
within 10 s. A player who is not saved comes in at the world's start: the place sleeps, and its doors are shut when he arrives.
Commands for a test, all for the nearest door with a key and without bars (/door saloon ..., /door bars ...: the nearest of those):
  /door          where it is, how it stands, where to stand and where its button is from there
  /door go       puts the player there, as /tp does: 0.9 m before the leaf, on the side it does not swing to. From that one place the
                 button of the shut leaf and of the open leaf are both within the game's reach
  /door look     turns the view to its button, /door through level and straight through the doorway (both need ALTA_TEST_VIEW=1)
  /door use      as F at it
  /door bandit   a bandit 2.5 m behind it, on its floor (/spawn puts him on the land under a settlement's floor)"""
from __future__ import annotations

import json
import logging
import math
from functools import lru_cache
from pathlib import Path

from . import hooks, prompts
from .. import switches

log = logging.getLogger("ds.doors")

SWITCH, SHOWN, SWING, SOUNDS, SOLID, SHOTS = "ALTA_DOORS", "ALTA_DOORS_SHOWN", "ALTA_DOOR_SWING", "ALTA_DOOR_SOUNDS", "ALTA_DOOR_SOLID", "ALTA_DOOR_SHOTS"
FOLK, NOISE, SALOON, BUILT = "ALTA_DOOR_FOLK", "ALTA_DOOR_NOISE", "ALTA_DOOR_SALOON", "ALTA_DOOR_BUILT"
NAME, AIM = "ALTA_DOOR_NAME", "ALTA_DOOR_AIM"
CALLED = (prompts.CONTENT, "STUI_EKitPiece_Category_Doors.Name")      # READ: the build menu's heading of the doors
EDGE = 3.0                                               # OURS: the met place stays so far inside the leaf's edges
COLLIDES, HAS_COLLISION = "ALTA_DOOR_COLLIDES", 1 << 47  # READ: DR_Component_Placeable, state 47 "if !params.DisableCollision"
FILE = Path(__file__).resolve().parents[2] / "data" / "settlement_doors.json"
F = 25                                                   # IA_Interact
WIDTH, HEIGHT, HINGE_UP = 135.6, 250.0, 125.0            # READ in the meshes: twice UI_Interact's 67.8; twice Phys_Hinge's 125 (INFERRED)
DOT = (0.1, 67.8, 122.9)                                 # READ: the socket UI_Interact of every door mesh
LEAF = 70.0                                              # MEASURED: the saloon's two hinges are 140 to 142 apart in all five places
SOFT = 0.5                                               # OURS: seconds for the whole way (the game: 0.25)
TURNS, STEP = 360.0, 0.05                                # READ: MotorSpeed, degrees a second. OURS: seconds between two steps
AGAIN = 0.33                                             # READ, body state 21: F counts when the last one is that old
HEARD, HEAD = 1_000.0, 160.0                             # READ: AI Audio Stimulus Radius, from the head of who pressed
SWINGS_FOR = 350.0                                       # READ: DR_Component_TriggerVolume, Radius
FOLK_NEAR, FOLK_GONE = 150.0, 1.0                        # OURS: units from the middle of the leaf; READ: IdleTimeoutChaser, seconds
MOST, SHOW, HIDE, NEARER, AT_ONCE, RETRY = 8, 3_000.0, 4_000.0, 300.0, 3, 5.0      # OURS, as town_chests.py has them
CLEAR = 45.0                                             # OURS: no leaf comes into a player who stands in the doorway
BODY, BELOW, JUMP = 90.0, 20.0, 1_500.0                  # OURS: the middle of a body above its feet; slack under the leaf; a put, not a walk
SLEEPS_AFTER = 10.0                                      # OURS: seconds the player is away before a place's doors are forgotten (a join
#                                                          begins at the world's start for a moment: that is no leaving)
TAKES = 0.4                                              # OURS: seconds the game gets to take a put back before it is looked at again
STAND, LIFT = 90.0, 10.0                                 # OURS: /door: so far before the shut leaf, and so far above its floor
BEYOND, GUEST = 250.0, "bandit_pistol_t2"                # OURS: /door bandit: so far behind the leaf; SEEN in the game (commands.BANDITS)
SORTS = ("key", "saloon", "bars")                        # /door: F opens it and it is solid; a saloon's leaf; a door of bars
RADIUS = {"micro": 2_000.0, "small": 4_000.0, "medium": 8_000.0, "large": 12_000.0}        # READ: ITF_IPoi InRadius (town_chests.py)
OUTPOST = 5_000.0                                        # READ: DR_Outpost (settled.py)
SHUT, OPEN = "house_door", "house_door_open"             # the two buttons

prompts.KINDS.setdefault(SHUT, prompts.Kind((prompts.GAME, "DR_Door.InteractPrompt.Open"), 0.0, dot=DOT))
prompts.KINDS.setdefault(OPEN, prompts.Kind((prompts.GAME, "DR_Door.InteractPrompt.Close"), 0.0, dot=DOT))


def level() -> str:
    """"" off, "all", "stand" (they only stand) or "button" (they stand with the button; F is not heard)."""
    word = switches.text(SWITCH).strip().lower()
    return word if word in ("stand", "button") else "all" if word in ("1", "on", "yes", "true") else ""


@lru_cache(maxsize=1)
def layouts() -> dict:
    """{"kinds": {key: row}, "places": {kind of place: [[key, x, y, z, yaw]]}}; empty when the file is not there. Read once:
    the game's own data, the same for every player."""
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        return {"kinds": dict(data["kinds"]), "places": dict(data["places"])}
    except (OSError, ValueError, KeyError, TypeError) as ex:
        log.warning("[DOOR] no %s (%s): no doors in the settlements", FILE.name, type(ex).__name__)
        return {"kinds": {}, "places": {}}


def mesh_of(row: dict) -> int | None:
    """The mesh's number in the game's dictionary; None: it has none, so the door cannot be shown."""
    if "mesh_id" not in row:
        from . import weapons
        row["mesh_id"] = weapons.asset_number(row["mesh"])
    return row["mesh_id"]


def _norm(yaw: float) -> float:
    return (yaw + 180.0) % 360.0 - 180.0


def _cross(a, b, p, q) -> float | None:
    """Where on the way from a to b (0 to 1) it crosses the line from p to q; None: it does not."""
    rx, ry, sx, sy = b[0] - a[0], b[1] - a[1], q[0] - p[0], q[1] - p[1]
    den = rx * sy - ry * sx
    if abs(den) < 1e-9:
        return None                                      # along it: beside the leaf, not through it
    t = ((p[0] - a[0]) * sy - (p[1] - a[1]) * sx) / den
    u = ((p[0] - a[0]) * ry - (p[1] - a[1]) * rx) / den
    return t if 0.0 <= t <= 1.0 and 0.0 <= u <= 1.0 else None


def _beside(point, p, q) -> float:
    """How far a place is from the line p to q, on the ground plan."""
    sx, sy = q[0] - p[0], q[1] - p[1]
    long = sx * sx + sy * sy
    u = 0.0 if long <= 0 else max(0.0, min(1.0, ((point[0] - p[0]) * sx + (point[1] - p[1]) * sy) / long))
    return math.dist(point[:2], (p[0] + u * sx, p[1] + u * sy))


class Door:
    """One door: where its hinge is, how it stands shut, and how far it is open now (`part`: 0 shut, 1 open; a saloon's leaf
    -1 to 1)."""

    def __init__(self, key: str, kind: str, row: dict, at, yaw: float, sign: float = 1.0, built: bool = False) -> None:
        self.key, self.kind, self.row, self.built = key, kind, row, built
        self.at, self.shut = tuple(float(v) for v in at), _norm(float(yaw))
        self.sign, self.angle = sign, float(row.get("angle") or 90.0)
        self.swings = row.get("sort") == "swing"         # the saloon's: no key
        self.bars = kind == "jail"                       # one sees and shoots through it
        self.width = LEAF if self.swings else WIDTH
        self.along = -1.0 if kind == "saloon_a" else 1.0   # MEASURED: leaf A hangs at the +Y end of the doorway and reaches back
        self.open = self.auto = False                    # auto: somebody of the place opened it, it shuts behind him
        self.part = 0.0
        self.number: int | None = None                   # the thing's number, while the game has it
        self.thing = None                                # and the thing itself: a number may be another thing's in a later game
        self.used, self.alone, self.turn = -math.inf, 0.0, 0

    def yaw_at(self, part: float) -> float:
        return _norm(self.shut + self.sign * self.angle * part)

    def leaf(self, part: float = 0.0) -> tuple:
        """(hinge, free end) on the ground plan. READ: the leaf reaches from the mesh's zero point to +Y."""
        yaw = math.radians(self.yaw_at(part))
        reach = self.width * self.along
        return (self.at[0], self.at[1]), (self.at[0] - reach * math.sin(yaw), self.at[1] + reach * math.cos(yaw))

    def middle(self, part: float = 0.0) -> tuple:
        (hx, hy), (ex, ey) = self.leaf(part)
        return (hx + ex) / 2, (hy + ey) / 2, self.at[2] + HINGE_UP

    def stands_shut(self) -> bool:
        return not self.swings and self.part < 0.5

    def words(self) -> str:
        return ("swings by itself" if self.swings else "open" if self.open else "shut") + ("" if self.number is not None else ", not in the game now")


class Doors:
    """Every door the server knows. A manager of life.Life: `step` brings the doors of the place the player is in."""

    def __init__(self, world) -> None:
        self.world, self.server, self.managed = world, None, False
        self.rows: dict[str, list[Door]] = {}            # key of a place -> its doors, while the place is awake
        self.by_number: dict[int, Door] = {}             # the thing's number -> the door, while the game has it
        self.built: dict[int, Door] = {}                 # the same for the doors the player built (ALTA_DOOR_BUILT)
        self.places: list = []
        self.size: dict = {}
        self.left: dict[str, float] = {}                 # key of a place -> since when the player is away from it
        self._down, self._mine = True, False             # a key that is down at the join was not pressed for this
        self._was: tuple | None = None                   # where the player's feet were at the last input
        self._held = -math.inf                           # until then the game may still report the place before a put back
        self._walks: dict = {}                           # the people of the place, for _folk
        self._index = None                               # the TeleportIndex at the last input: see _puts
        self._looked = -math.inf                         # without life.Life: when the built doors were last counted
        self.not_before, self.said, self._told = 0.0, False, -math.inf
        self.stopped = self.shots_stopped = 0            # for the log and the tests

    # -- which --
    def use_places(self, outposts) -> None:
        self.places = []
        if outposts is None or not level():
            return
        try:
            from .townsfolk import layouts as sizes
            self.size = {kind: row.get("size", "micro") for kind, row in sizes().items()}
        except Exception as ex:  # noqa: BLE001 - then every place counts as a middle one
            log.info("[DOOR] the sizes of the settlements are not known (%s)", type(ex).__name__)
        known = layouts()["places"]
        self.places = [p for p in outposts.places if p.source == "read" and p.kind in known]

    def most(self) -> int:
        word = switches.text(SHOWN).strip()
        return min(max(int(word), 1), 40) if word.isdigit() else MOST

    def _far(self, place) -> float:
        """Farther from its middle than this the place sleeps."""
        size = self.size.get(place.kind)
        radius = OUTPOST if place.what == "outpost" else RADIUS.get(size, RADIUS["medium"])
        return HIDE + 1.5 * radius + 3_000.0

    def _make(self, place, quiet: bool = False) -> list[Door]:
        from .townsfolk import _turned
        data, out = layouts(), []
        for n, (kind, x, y, z, yaw) in enumerate(data["places"][place.kind]):
            row = data["kinds"].get(kind)
            if row is None or mesh_of(row) is None:
                continue
            at, turned = _turned(place, x, y, z, yaw)
            out.append(Door(f"{place.key}/{n}", kind, row, at, turned))
        if not quiet:
            log.info("[DOOR] %s: %d doors", place.name, len(out))
        return out

    def all(self):
        """Every door the game has now."""
        yield from self.by_number.values()
        yield from self.built.values()

    def there(self, door: Door) -> bool:
        """The thing this door put up is still in the world."""
        return door.number is not None and self.world.things.get(door.number) is door.thing

    # -- coming and going --
    def step(self, clock: float, x: float, y: float) -> None:
        world = self.world
        me, near = world.player.position, []
        for place in self.places:
            if math.dist(place.at[:2], (x, y)) > self._far(place):
                if place.key in self.rows and clock - self.left.setdefault(place.key, clock) >= SLEEPS_AFTER:
                    del self.left[place.key]
                    for door in self.rows.pop(place.key):         # READ: a place that wakes again has its doors shut
                        self._hide(door)
                elif place.key in self.rows:
                    for door in self.rows[place.key]:
                        self._hide(door)
                continue
            self.left.pop(place.key, None)
            rows = self.rows.get(place.key)
            if rows is None:
                rows = self.rows[place.key] = self._make(place)
            for door in rows:
                if door.number is not None and not self.there(door):      # somebody took it away (/despawn)
                    self._forget(door)
                far = math.dist(door.at, me)
                if door.number is not None and far > HIDE:
                    self._hide(door)
                if door.number is not None or far <= SHOW:
                    near.append((far, door.key, door))
        near.sort(key=lambda row: row[:2])
        shown, come = [row for row in near if row[2].number is not None], 0
        for row in near:
            far, _, door = row
            if door.number is not None:
                continue
            if come >= AT_ONCE or clock < self.not_before:
                break
            if len(shown) >= self.most():                # the farthest one makes room, when this one is clearly nearer
                last = shown[-1]
                if last[0] < far + NEARER:
                    break
                self._hide(last[2])
                shown.pop()
            if abs(me[2] - door.at[2]) < HEIGHT and _beside(me, *door.leaf(door.part)) < CLEAR:
                continue                                 # not into the player
            if not self._show(door, clock):
                break
            come += 1
            shown.append(row)
            shown.sort(key=lambda r: r[:2])
        if switches.on(BUILT):
            self._find_built()
        if switches.on(FOLK):
            self._folk()
        if switches.on(SALOON):
            self._saloon(me)

    def _show(self, door: Door, clock: float) -> bool:
        from . import loot
        door.part = 0.0 if door.swings else 1.0 if door.open else 0.0
        door.wants = 0.0                                 # a saloon's leaf comes back shut: _saloon turns it again when somebody is near
        script, bits, values = loot.placed(mesh_of(door.row))
        if switches.on(COLLIDES) and not door.swings:                        # READ: the game's own collision of a placed mesh; never sent
            bits |= HAS_COLLISION
        try:
            thing = self.world.add_thing(loot._spawn(loot.BAG_CARRIER, (script, bits, values), door.at, door.yaw_at(door.part)))
        except Exception as ex:  # noqa: BLE001 - no room in the message, a missing layout: it is tried again
            self.not_before = clock + RETRY
            if not self.said:
                self.said = True
                log.info("[DOOR] not every door can be there: %s: %s", type(ex).__name__, ex)
            return False
        door.number, door.thing = thing.number, thing
        self.by_number[thing.number] = door
        self._dress(door)
        return True

    def _forget(self, door: Door) -> None:
        if self.by_number.get(door.number) is door:
            del self.by_number[door.number]
        door.number, door.thing, door.turn = None, None, door.turn + 1

    def _hide(self, door: Door) -> None:
        number, mine = door.number, self.there(door)
        if number is None:
            return
        self._forget(door)
        if door.auto:                                    # whoever opened it is not looked after any more
            door.open = door.auto = False
        if mine:
            self.world.remove_thing(number)

    def _dress(self, door: Door) -> None:
        """The button, with the word for how it stands. None for a saloon's leaf, or with ALTA_DOORS=stand."""
        if door.number is None or door.swings or door.built or level() not in ("button", "all"):
            return
        prompts.show(self.world, door.number, OPEN if door.open else SHUT, CALLED if switches.on(NAME) else None)
        button = prompts.shown(self.world, door.number)
        if button is not None:
            button.face = (lambda eye, ahead: self.met(door, eye, ahead)) if switches.on(AIM) else None

    def met(self, door: Door, eye, ahead) -> tuple | None:
        """Where a look meets the leaf as it stands now; None: it goes past it, or away from it."""
        (hx, hy), (ex, ey) = door.leaf(door.part)
        far = prompts.REACH + 50.0
        t = _cross(eye, (eye[0] + ahead[0] * far, eye[1] + ahead[1] * far), (hx, hy), (ex, ey))
        if t is None:
            return None
        x, y, z = (e + a * far * t for e, a in zip(eye, ahead))
        if not door.at[2] + EDGE <= z <= door.at[2] + HEIGHT - EDGE:
            return None
        return x, y, z

    # -- swinging --
    def smooth(self) -> bool:
        return switches.on(SWING) or switches.text(SWING).strip().lower() == "smooth"

    def _put(self, door: Door, part: float) -> None:
        door.part = part
        if self.there(door):
            self.world.move_thing(door.number, door.at, door.yaw_at(part))

    def _turn_to(self, door: Door, target: float, speed: float = TURNS) -> None:
        """The leaf goes there: at once, or with ALTA_DOOR_SWING at the game's speed."""
        door.turn += 1
        turn = door.turn
        if not self.smooth() or not self.there(door):
            self._put(door, target)
            return
        if switches.text(SWING).strip().lower() == "smooth":
            self._softly(door, target, turn, speed)
            return
        share = STEP * speed / door.angle                # of the whole way, in one step

        def step() -> None:
            if door.turn != turn or not self.there(door):
                return
            part = min(target, door.part + share) if target > door.part else max(target, door.part - share)
            self._put(door, part)
            if part != target:
                self.world.at(self.world.clock + STEP, step)
        step()

    def _softly(self, door: Door, target: float, turn: int, speed: float) -> None:
        """ALTA_DOOR_SWING=smooth: where the leaf is follows from the clock, so a late step makes no jump."""
        begin, since = door.part, self.world.clock
        whole = max(STEP, SOFT * abs(target - begin) * TURNS / speed)

        def step() -> None:
            if door.turn != turn or not self.there(door):
                return
            t = min(1.0, (self.world.clock - since) / whole)
            self._put(door, target if t >= 1.0 else begin + (target - begin) * t * t * (3.0 - 2.0 * t))
            if t < 1.0:
                self.world.at(self.world.clock, step)                # the next step of the world
        step()

    def swing(self, door: Door, opened: bool, by_player: bool = False, auto: bool = False) -> None:
        """It opens or shuts. `by_player`: with F; `auto`: for one of the place's people."""
        way = door.part if not opened else 1.0 - door.part              # how far the leaf has to go
        was_shut = door.part <= 0.0
        door.open, door.auto = opened, bool(auto and opened)
        self._turn_to(door, 1.0 if opened else 0.0)
        if door.built and self.there(door):                              # local_world.py keeps an open door as a shut one
            door.thing.entity.shut_yaw = door.shut if opened else None
        self._dress(door)
        if switches.on(SOUNDS):
            self._sounds(door, opened, was_shut, way * door.angle / TURNS, door.turn)
        if by_player and switches.on(NOISE):
            self._noise()
        log.info("[DOOR] %s %s%s", door.key, "opens" if opened else "shuts", " for somebody of the place" if auto else " (F)" if by_player else "")

    def _sounds(self, door: Door, opened: bool, was_shut: bool, seconds: float, turn: int) -> None:
        """READ DR_Door actions 60 to 77: OpenSound when it leaves the frame; PushSound when it is told to shut, or told to open
        while it is not in the frame; CloseSound when it is back in the frame."""
        from . import sound
        place = (door.at[0], door.at[1], door.at[2] + HINGE_UP)          # the socket Phys_Hinge
        if opened:
            sound.play(self.world, door.row.get("open" if was_shut else "push"), place)
            return
        sound.play(self.world, door.row.get("push"), place)

        def shut() -> None:
            if door.turn == turn and not door.open:      # nobody opened it again on its way
                sound.play(self.world, door.row.get("close"), place)
        self.world.at(self.world.clock + max(seconds, STEP), shut)

    def _noise(self) -> None:
        """READ DR_Door states 28 to 30: the AI hears it within 1,000 units of the head of who pressed F."""
        bandits = getattr(getattr(self.server, "combat", None), "bandits", None)
        player = self.world.player
        if bandits is None or player is None:
            return
        head = (player.position[0], player.position[1], player.position[2] + HEAD)
        try:
            bandits._count()
            for mind in list(bandits.minds.values()):
                if not mind.alert and math.dist(mind.thing.place, head) <= HEARD:
                    if hasattr(mind, "there"):           # bandit_fight.py: where he looks for the player
                        mind.there = tuple(player.position)
                    bandits.rouse(mind, "hears a door")
        except Exception as ex:  # noqa: BLE001 - a door must open whatever the bandits do
            log.warning("[DOOR] nobody heard it: %s: %s", type(ex).__name__, ex)

    def use(self, door: Door) -> str:
        """F at it. -> what happened, in a sentence."""
        now = self.world.clock
        if door.swings:
            return "It swings by itself."
        if not self.there(door) or level() != "all" and not door.built:
            return "That door does not open now."
        if now - door.used < AGAIN:
            return "Not so fast."
        door.used = now
        self.swing(door, not door.open, by_player=True)
        return "The door is open." if door.open else "The door is shut."

    # -- the player's key --
    def in_front(self, yaw: float, reach: float = prompts.REACH) -> Door | None:
        """The door with a key that F is for: the one that shows the button; without ALTA_PROMPTS the nearest in front."""
        world = self.world
        if prompts.on():
            aimed = getattr(world, "aimed", None)
            return self.by_number.get(aimed) if isinstance(aimed, int) else None
        if world.player is None:
            return None
        x, y, z = world.player.position
        best = None
        for door in self.by_number.values():
            if door.swings or level() != "all":
                continue
            mx, my, mz = door.middle(door.part)
            far = math.dist((x, y), (mx, my))
            off = (math.degrees(math.atan2(my - y, mx - x)) - yaw + 180.0) % 360.0 - 180.0
            if far <= reach and abs(off) <= 30.0 and abs(mz - z - HINGE_UP) < HEIGHT and (best is None or far < best[0]):
                best = (far, door)
        return best and best[1]

    def feed_input(self, buttons, yaw: float, blocked: bool):
        """Every input. -> the buttons the others get: without the F that was for a door."""
        self._walked()
        if not self.managed and switches.on(BUILT) and self.world.clock - self._looked >= 0.25:
            self._looked = self.world.clock              # no life.Life in this world (ALTA_OUTPOSTS off): nobody calls step
            self._find_built()
        was, self._down = self._down, F in buttons
        if not self._down:
            self._mine = False
            return buttons
        if not was and not blocked and self.world.player is not None and level() == "all":
            door = self.in_front(yaw)
            if door is not None:
                self._mine = True
                self.use(door)
        return [b for b in buttons if b != F] if self._mine else buttons

    # -- solid --
    def blocks(self, a, b, bars: bool = False) -> Door | None:
        """The shut door between two places (x, y, z). `bars`: a door of bars counts too (for a body, not for a look)."""
        reach = math.dist(a[:2], b[:2]) + WIDTH
        for door in self.all():
            if not door.stands_shut() or (door.bars and not bars) or not self.there(door):
                continue
            if abs(door.at[0] - a[0]) > reach or abs(door.at[1] - a[1]) > reach:
                continue
            t = _cross(a, b, *door.leaf(0.0))
            if t is not None and door.at[2] - BELOW <= a[2] + (b[2] - a[2]) * t <= door.at[2] + HEIGHT:
                return door
        return None

    def _puts(self) -> int | None:
        """The TeleportIndex of this join. It goes up each time the SERVER puts the body somewhere: world.move_player has no
        other way than body_report.BodyTracker.jump (/tp, waking up at a bed, the coach, out of the ground, the put back
        below). A change of place that comes with a new one is no walk."""
        return getattr(getattr(self.server, "body_tracker", None), "teleports", None)

    def _lies(self) -> bool:
        """He is down. A body that falls and slides is no walker, and nothing moves it: /tp refuses it too. UNKNOWN: what the
        game does with a lying body that gets a new TeleportIndex."""
        health = getattr(self.world, "health", None)
        return bool(getattr(getattr(self.server, "health", None), "down", False)) or (health is not None and health.current <= 0)

    def _walked(self) -> None:
        """ALTA_DOOR_SOLID: the player's last step went through a shut door: back to where he was."""
        player = self.world.player
        now = tuple(player.position) if player is not None else None
        puts = self._puts()
        if puts != self._index or self._lies():          # put there by the server itself, or lying: from here he walks on
            self._index, self._was, self._held = puts, now, -math.inf
            return
        if self.world.clock < self._held and self._was is not None:
            return                                       # the game has not taken the put back yet: `_was` stays where he was put
        was, self._was = self._was, now
        if was is None or now is None or now == was or not switches.on(SOLID) or math.dist(was, now) > JUMP:
            return
        door = self.blocks((was[0], was[1], was[2] + BODY), (now[0], now[1], now[2] + BODY), bars=True)
        if door is None:
            return
        self._was = was                                  # he is not through for the server, whatever comes of the put back:
        if self.world.move_player(was):                  # (False: the game is still on its way from the last one. Asked again then)
            self._index = self._puts()                   # this new TeleportIndex is the door's own
            self.stopped, self._held = self.stopped + 1, self.world.clock + TAKES
            if self.world.clock - self._told >= 1.0:
                self._told = self.world.clock
                log.info("[DOOR] %s is shut: the player is put back to %.0f, %.0f, %.0f", door.key, *was)

    # -- shots, blows and looks (hooks.py) --
    def trace(self, go, start, direction, shot, targets):
        """Around combat.trace (the player's shot, what he throws, a bandit's shot): what would hit behind a shut door hits
        nobody."""
        found = go(start, direction, shot, targets)
        try:
            hit = found[0]
            if hit is None or not switches.on(SHOTS):
                return found
            from .combat import GRAVITY
            t = hit.after
            end = tuple(s + d * shot.speed * t for s, d in zip(start, direction))
            door = self.blocks(start, (end[0], end[1], end[2] - GRAVITY * t * t / 2))
            if door is None:
                return found
            self.shots_stopped += 1
            log.info("[DOOR] a shot stops at %s, which is shut", door.key)
            return None, found[1]
        except Exception as ex:  # noqa: BLE001 - a shot must never fail for a door
            log.warning("[DOOR] a shot was not looked at: %s: %s", type(ex).__name__, ex)
            return found

    def in_reach(self, go, b, ahead):
        """Around combat.in_reach: nobody is hit with a fist or a tool through a shut door."""
        numbers = go(b, ahead)
        try:
            if not numbers or not switches.on(SHOTS):
                return numbers
            eye, things = self.server.combat.eye(), self.world.things
            return [n for n in numbers if n not in things
                    or self.blocks(eye, (things[n].place[0], things[n].place[1], things[n].place[2] + BODY)) is None]
        except Exception as ex:  # noqa: BLE001
            log.warning("[DOOR] a blow was not looked at: %s: %s", type(ex).__name__, ex)
            return numbers

    def sees(self, go, mind, feet):
        """Around bandits.sees: he does not see through a shut door (through bars he does)."""
        seen = go(mind, feet)
        try:
            if seen and switches.on(SHOTS) and self.blocks(mind.eye(), (feet[0], feet[1], feet[2] + HEAD)) is not None:
                return False
        except Exception as ex:  # noqa: BLE001
            log.warning("[DOOR] a look was not looked at: %s: %s", type(ex).__name__, ex)
        return seen

    def hook(self, server) -> None:
        """The three lists, once for each combat and each band of bandits (a kept world has the same ones at every join).
        Order 70: behind everybody who changes what a shot is (meal 10, wear 20, own animal 30), so the door judges the shot
        that is really fired; nobody else stands in these three lists today."""
        combat = getattr(server, "combat", None)
        if combat is None or not switches.on(SHOTS):
            return
        for owner, name, fn in ((combat, "trace", self.trace), (combat, "in_reach", self.in_reach),
                                (getattr(combat, "bandits", None), "sees", self.sees)):
            if owner is None:
                continue
            try:
                hooks.on(owner, name).add(fn, order=70, name="doors", kind="around", replace=True)
            except hooks.HookClash as ex:
                log.warning("[DOOR] shut doors do not count for %s: %s", name, ex)

    # -- the people of the place --
    def _folk(self) -> None:
        """READ DR_Door states 5 to 13 and actions 49 to 58: it opens for an agent and shuts behind him; for one who died there it
        stays open. OURS: "comes within 1.5 m of the middle of the leaf" stands for "has it in his path". Who only stands there
        does not open it (MEASURED: 27 of the 2,411 doors have a guard's post before them, and the player could never shut those)."""
        world, now = self.world, self.world.clock
        dead = getattr(getattr(self.server, "combat", None), "dead", ())
        folk = [(n, t) for n, t in world.things.items() if t.kind == "npc"]
        was, self._walks = self._walks, {}
        for n, t in folk:                                # number -> (where he was at the last look, when he went last)
            at, went = was.get(n, (t.place, -math.inf))
            self._walks[n] = t.place, now if math.dist(at, t.place) > 5.0 else went
        for door in list(self.by_number.values()):
            if door.swings or level() != "all" or not (folk or door.auto):
                continue
            mx, my, mz = door.middle(0.0)
            near = [n for n, t in folk if math.dist(t.place[:2], (mx, my)) <= FOLK_NEAR and abs(t.place[2] + BODY - mz) < HEIGHT]
            alive = [n for n in near if n not in dead]
            if door.auto and len(alive) < len(near):     # he died in the doorway: it stays open
                door.auto = False
            if not door.open and any(now - self._walks[n][1] < FOLK_GONE for n in alive):
                self.swing(door, True, auto=True)
            if alive or not door.auto:
                door.alone = now
            elif now - door.alone >= FOLK_GONE:
                self.swing(door, False)

    def _saloon(self, me) -> None:
        """READ DR_SwingDoor states 10 to 14: away from the player who is within 350 units, back when he is gone."""
        for door in self.by_number.values():
            if not door.swings:
                continue
            want = 0.0
            if math.dist(door.at, me) <= SWINGS_FOR:
                turn = math.radians(door.shut)
                front = (me[0] - door.at[0]) * math.cos(turn) + (me[1] - door.at[1]) * math.sin(turn) > 0
                want = float(door.row.get("direction") or 1.0) * (1.0 if front else -1.0)
            if getattr(door, "wants", 0.0) != want:
                door.wants = want
                if switches.on(SOUNDS) and want:         # READ actions 15 and 16: SwingSound when it begins to turn
                    from . import sound
                    sound.play(self.world, door.row.get("open"), (door.at[0], door.at[1], door.at[2] + HINGE_UP))
                self._turn_to(door, want, 344.0)         # READ: Speed 6; INFERRED: radians a second

    # -- the doors a player builds (ALTA_DOOR_BUILT) --
    def _find_built(self) -> None:
        from . import build_menu
        menu = build_menu._of(self.world)
        standing = set(menu.doors()) if menu is not None else set()
        for number in [n for n, door in self.built.items() if n not in standing or not self.there(door)]:
            del self.built[number]
        for number in standing - set(self.built):
            self.of_built(number)

    def of_built(self, number: int) -> Door | None:
        """The door of a kit piece that stands. READ: OpenCounterClockwise is true for DCR_KitPiece_Door, so it opens to the
        other side than a settlement's door, and to this side when the piece is mirrored."""
        door = self.built.get(number)
        thing = self.world.things.get(number)
        if door is not None and door.thing is thing or thing is None:
            return door if thing is not None else None
        entity = thing.entity
        now = (entity.rotation or (0.0, 0.0, 0.0))[1]
        shut = getattr(entity, "shut_yaw", None)
        sign = 1.0 if getattr(entity, "is_door", 0) == -1 else -1.0
        door = Door(f"built/{number}", "built", {"sort": "door", "angle": 90.0, "open": "Play_Obj_Door_Wood_Knob_Open",
                                                 "push": "Play_Obj_Door_Wood_Knob_Push", "close": "Play_Obj_Door_Wood_Knob_Close"},
                    thing.place, now if shut is None else shut, sign, built=True)
        if shut is not None:                             # build_menu.py opened it before, to whichever side
            door.sign = 1.0 if _norm(now - shut) > 0 else -1.0
            door.open, door.part = True, 1.0
        door.number, door.thing = number, thing
        self.built[number] = door
        return door

    # -- /door --
    @staticmethod
    def sort_of(door: Door) -> str:
        return "saloon" if door.swings else "bars" if door.bars else "key"

    def nearest(self, sort: str = "key") -> tuple | None:
        """(how far the middle of its leaf is, the door, None) of the nearest door of that sort in a place that is awake, or a
        built one. With none there: the same for the nearest place that has one, as it will stand when he comes, and that place."""
        if self.world.player is None:
            return None
        me = self.world.player.position

        def far(door: Door) -> float:
            return math.dist((*door.middle(0.0)[:2], door.at[2]), me)
        rows = [door for rows in self.rows.values() for door in rows] + list(self.built.values())
        found = min(((far(door), door.key, door, None) for door in rows if self.sort_of(door) == sort), default=None)
        if found is None:
            for place in sorted((p for p in self.places if p.key not in self.rows), key=lambda p: math.dist(p.at[:2], me[:2])):
                found = min(((far(door), door.key, door, place) for door in self._make(place, quiet=True) if self.sort_of(door) == sort),
                            default=None)
                if found is not None:
                    break
        return found and (found[0], found[2], found[3])

    def dot(self, door: Door) -> tuple:
        """Where the button's dot is as the leaf stands now (the sum of prompts.Shown.place); the middle of a leaf without one."""
        if door.swings or door.built:
            return door.middle(door.part)
        turn, (a, b, up) = math.radians(door.yaw_at(door.part)), DOT
        return door.at[0] + a * math.cos(turn) - b * math.sin(turn), door.at[1] + a * math.sin(turn) + b * math.cos(turn), door.at[2] + up

    def stand(self, door: Door, far: float = STAND) -> tuple:
        """The feet of who stands before it, on the side it does not swing to (it swings to its own -X times sign). `far`
        below 0: behind it. From STAND both dots are within prompts.REACH of the head: the shut leaf's 97 units, the open
        leaf's 176 (MEASURED, tests/test_doors.py)."""
        mx, my, _ = door.middle(0.0)
        turn = math.radians(door.shut)
        return mx + door.sign * far * math.cos(turn), my + door.sign * far * math.sin(turn), door.at[2]

    def looks(self, door: Door, feet, through: bool = False) -> tuple:
        """(pitch, yaw) from the head of who stands at `feet` to the button; `through`: level, to the middle of the doorway."""
        tx, ty, tz = door.middle(0.0) if through else self.dot(door)
        ex, ey, ez = feet[0], feet[1], feet[2] + prompts.HEAD
        pitch = 0.0 if through else math.degrees(math.atan2(tz - ez, math.hypot(tx - ex, ty - ey)))
        return pitch, _norm(math.degrees(math.atan2(ty - ey, tx - ex)))

    def _go(self, door: Door) -> str:
        """/door go. By /tp itself: its refusals, its sentence, and /tp back knows the way."""
        commands = getattr(self.server, "commands", None)
        if commands is None:
            raise ValueError("the world is not ready yet")
        x, y, z = self.stand(door)
        return commands.cmd_tp(f"{x:.0f} {y:.0f} {z + LIFT:.0f}")

    def _turn(self, door: Door, far: float, through: bool) -> str:
        """/door look, /door through."""
        if far > 400.0:
            raise ValueError(f"the door is {far / 100:.0f} m away: go within 4 m (/door go)")
        from . import view_test

        def towards() -> tuple:
            return tuple(round(v, 1) for v in self.looks(door, self.world.player.position, through))
        pitch, yaw = towards()
        if not view_test.on():
            return (f"Its {'doorway' if through else 'button'} is at pitch {pitch:.0f}, yaw {yaw:.0f} from here (below 0 is down). Only a "
                    f"test run turns the view there by itself (ALTA_TEST_VIEW=1).")
        return view_test.turn(self.server, pitch, yaw, towards, lambda: door.built or self.there(door))

    def _guest(self, door: Door, far: float) -> str:
        """/door bandit: he stands behind it on its own floor and looks at it. /spawn asks the height map, and a settlement's
        floor can lie metres above that (SEEN 043941, commands._on_the_ground): its bandit stands under the house."""
        if far > 1_000.0:
            raise ValueError(f"the door is {far / 100:.0f} m away: go within 10 m (/door go)")
        from dataclasses import replace
        from . import people, spawns
        try:
            one, = spawns.parse_spawns(people.find(GUEST, spawns.RECIPES) + "+")
        except KeyError as ex:
            raise ValueError(f"{GUEST} cannot be shown yet: {ex.args[0] if ex.args else ex}") from None
        here, there = self.stand(door), self.stand(door, -BEYOND)
        spawn = replace(one, location=there, yaw=round(_norm(math.degrees(math.atan2(here[1] - there[1], here[0] - there[0]))), 1))
        commands = getattr(self.server, "commands", None)
        if commands is not None:
            commands._make_room(self.world.bits_of(spawn))
        number = self.world.add_thing(spawn).number
        if commands is not None:
            commands._note(number)                       # /despawn last takes him away
        return f"A bandit stands {BEYOND / 100:.1f} m behind the door, on its floor (number {number})."

    def answer(self, rest: str) -> str:
        words = rest.lower().split()
        sort = next((w for w in words if w in SORTS[1:]), SORTS[0])
        words = [w for w in words if w not in SORTS[1:]]
        if len(words) > 1 or words and words[0] not in ("use", "go", "look", "through", "bandit"):
            raise ValueError("say /door, /door go, /door look, /door through, /door use or /door bandit; saloon or bars before it for those doors")
        what = {"key": "door with a key", "saloon": "leaf of a saloon", "bars": "door of bars"}[sort]
        found = self.nearest(sort)
        if found is None:
            return (f"There is no {what} in the places of this world. Doors stand in the settlements whose place is read from the "
                    f"game (ALTA_OUTPOSTS=1).")
        far, door, place = found
        do = words[0] if words else ""
        if do == "go":
            return f"To the {what} ({door.kind}){f' of {place.name}' if place is not None else ''}: " + self._go(door)
        if do == "use":
            if far > 400.0:
                raise ValueError(f"the nearest {what} is {far / 100:.0f} m away: go within 4 m (/door go)")
            return self.use(door)
        if do in ("look", "through"):
            return self._turn(door, far, do == "through")
        if do == "bandit":
            return self._guest(door, far)
        x, y, z = self.stand(door)
        pitch, yaw = self.looks(door, (x, y, z))
        where = f" (its place, {place.name}, sleeps until you are there)" if place is not None else ""
        return (f"The nearest {what} ({door.kind}) is {far / 100:.1f} m away and {door.words()}{where}. Its hinge is at {door.at[0]:.0f} "
                f"{door.at[1]:.0f} {door.at[2]:.0f}; to stand before it: /tp {x:.0f} {y:.0f} {z + LIFT:.0f}, looking to {yaw:.0f} degrees and "
                f"{-pitch:.0f} down (/door go and /door look do both; the same place serves open and shut). "
                f"{len(self.by_number)} doors are in the game.")


# --- the hooks of the server ------------------------------------------------------------------------------------
def wanted() -> bool:
    return bool(level()) or switches.on(BUILT)


def joined(server) -> Doors | None:
    """HOOK: ds/server.py _join_windows, at every join. A kept world keeps its doors as they stand. Never raises."""
    try:
        return _join(server)
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[DOOR] no doors: %s: %s", type(ex).__name__, ex)
        return None


def _join(server) -> Doors | None:
    world = getattr(server, "world", None)
    if world is None:
        return None
    life, before = getattr(world, "life", None), getattr(world, "doors", None)
    managers = life.managers if life is not None else []
    if not wanted():
        if before is not None:                           # switched off between two joins of a kept world
            if before in managers:
                managers.remove(before)
            for door in list(before.by_number.values()):
                before._hide(door)
            world.doors = None
        return None
    kept = before is not None and before.world is world and bool(getattr(world, "kept", False))
    made = before if kept else Doors(world)              # a world that is not kept begins again: so do its doors
    if before is not None and before is not made and before in managers:
        managers.remove(before)
    world.doors = made
    made.use_places(getattr(world, "outposts", None))
    if life is not None and made not in managers:
        managers.append(made)
    made.server, made.managed = server, life is not None
    made._down, made._mine, made._was, made._held, made._index = True, False, None, -math.inf, None
    made.hook(server)
    log.info("[DOOR] doors come to %d places when the player is near%s", len(made.places),
             "" if made.places or not level() else " (the places are not read from the game in this world, or ALTA_OUTPOSTS is off)")
    return made


def feed_input(server, buttons, yaw: float, blocked: bool):
    """HOOK: ds/server.py, behind prompts.aim and before the chests, so that this F is for nobody else."""
    made = getattr(getattr(server, "world", None), "doors", None)
    if made is None:
        return buttons
    try:
        return made.feed_input(buttons, (yaw + 180.0) % 360.0 - 180.0, blocked)
    except Exception:  # noqa: BLE001 - a fault here must not stop the player's keys
        log.exception("[DOOR] a key could not be answered")
        return buttons


def swing_built(menu, number: int) -> str | None:
    """HOOK: build_menu.Menu.swing. None: ALTA_DOOR_BUILT is off, build_menu.py turns it as it always did."""
    if not switches.on(BUILT):
        return None
    made = getattr(menu.world, "doors", None)
    door = made.of_built(number) if made is not None else None
    if door is None:
        return None
    said = made.use(door)
    if prompts.shown(menu.world, number) is not None:
        prompts.show(menu.world, number, "door_open" if door.open else "door")
    return said


def command(server, rest: str) -> str:
    """/door"""
    made = getattr(getattr(server, "world", None), "doors", None)
    if made is None:
        raise ValueError("doors are off (ALTA_DOORS=1 with ALTA_OUTPOSTS=1)")
    return made.answer(rest)
