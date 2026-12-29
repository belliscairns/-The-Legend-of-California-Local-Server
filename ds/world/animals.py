"""Animals that are drawn, stand on the ground and walk about.

ALTA_ANIMALS switches it on for every creature that is put in the world with its script data (ALTA_SPAWNS="doe+@600"):
  (not set)  nothing here is used, everything stays as it was; with ALTA_WILDLIFE (wildlife.py) it is wander
  stand      the body only; the game's own animation graph is left to move it
  pose       as stand, and the server says which clip it plays (the idle), as it does for the player's body at rest
  wander     as pose, and the animal eats, turns and walks to places near where it was put

data/creatures.json holds all 185 creatures of the game with mesh, graph, clips and speeds. It is read from the game's
own files by emulator_out/swarm2/animals/tools/make_creatures.py; NOTES.md in that folder has the evidence.

What makes a creature visible (READ, live dump of the scripts, 22 December 2026). The scripts run in Remote mode: the
game decides nothing itself, each branch bit and each variable comes from here.
  DR_AIAgent (31)  bits 51, 52 (alive and wanted), 68 (Visible, the "initial hiding for teleports" is this one) and 80
                   (0 = has a mesh of its own). Below them: 83 the mesh, 88 the hit boxes. Bits 7 and 8: fixed bounds.
  DR_Horse (118)   bits 0 and 1 (Summoned): 34 the mesh, 3 the bounds. Bit 46 (HoldReins) leaves the loose reins away.
                   Mesh and graph are constants of the script.
  DR_HorseAnimControl (357) bit 1: 2 the horse's hit boxes. A mesh takes the pose the server sends only when its entity
                   has hit boxes with the same animation graph; the deer's root script has them, the horse's has not.
Bits that belong to a CreateComponent state stay 0: one without a record behind it crashes the game (SEEN, run 153701).

What an animal does is a list of steps, each a clip and a way, so it can be asked where it is at any frame, also a past one.
Others change what comes next: `flinch` and `die` (combat.py, ALTA_COMBAT_ANIMALS), `look`, `run` and `graze` (prey.py,
ALTA_ANIMAL_FLEE; predators.py, ALTA_ANIMAL_ATTACK), `strike` (predators.py; its clips: data/animal_strikes.json). The clips for that, the speeds of a run and the shape of the body are in data/animal_moves.json, read from the
game's own clips by emulator_out/swarm4/four-steps/make_moves.py.

  ALTA_ANIMAL_HITS=0   a shot or a blow meets an animal's row of balls again (body_shape), as until 28 December 2026. Without a word it
                       meets the game's own hit volumes (hit_shape, data/animal_hits.json). Nothing of it is sent to the game.
"""
from __future__ import annotations

import json
import logging
import math
import os
import random
from pathlib import Path

from . import footing
from . import carcass
from . import producer as P
from .npc import FRAME_SECONDS, _wrap_degrees
from .. import switches

log = logging.getLogger("ds.animals")

CREATURES_FILE = Path(__file__).resolve().parents[2] / "data" / "creatures.json"
MOVES_FILE = CREATURES_FILE.with_name("animal_moves.json")
STRIKES_FILE = CREATURES_FILE.with_name("animal_strikes.json")
AGENT, HORSE, HORSE_ANIMATION = 31, 118, 357         # NetIds of the root scripts and of the horse's animation script
AGENT_BRANCH = 1 << 0 | 1 << 7 | 1 << 51 | 1 << 52 | 1 << 68
AGENT_FIXED_BOUNDS = 1 << 8
AGENT_MESH, HORSE_MESH = 83, 34                      # the states that draw the body
HORSE_BRANCH = 1 << 0 | 1 << 1 | 1 << 46
HORSE_POSED = 1 << 1
# Member numbers of the variables (READ by name from the running game's types, tools/members.py)
BODY_SCENE, BOUNDS_MAX, BOUNDS_MIN, GRAPH, MESH, HIT_VOLUMES, RIM, SCALE = 13, 14, 15, 16, 17, 18, 20, 23
HORSE_SCENE, IS_MULE = 21, 55
POSE_BITS = 300                                      # a pose adds 289 bits to a turned thing's place (measured)

_table: dict = {}
_gaits: dict = {}                                   # animation graph -> gait_of
_told: set = set()                                  # what the log has said already


def is_prey(c: dict | None) -> bool:
    """A creature that flees: its DCR chain carries DCR_AIAgent_Quadruped_Prey and not _Predator (READ,
    creatures.json chain). Horses are mounts (DR_Horse), not AIAgents, so script 316 does not drive them."""
    if not c:
        return False
    chain = " ".join([c.get("dcr", "")] + list(c.get("chain") or ()))
    return "Prey" in chain and "Predator" not in chain


def table() -> dict:
    """data/creatures.json; empty when it is missing."""
    if not _table:
        try:
            _table.update(json.loads(CREATURES_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError) as ex:
            log.warning("no creatures: %s: %s", type(ex).__name__, ex)
            _table.update(creatures={}, graphs={})
        _table["by_guid"] = {c["guid"]: c for c in _table["creatures"].values()}
    return _table


def way() -> str:
    """off, stand, pose or wander."""
    text = switches.text("ALTA_ANIMALS").strip().lower()
    if not text and switches.on("ALTA_WILDLIFE", other=True):
        return "wander"
    if text in ("", "0", "off", "no", "false"):
        return "off"
    if text in ("1", "on", "yes", "true"):
        return "wander"
    if text not in ("stand", "pose", "wander"):
        if text not in _told:
            log.warning("ALTA_ANIMALS=%r is not stand, pose or wander: animals stay off", text)
        _told.add(text)
        return "off"
    return text


def recipes(taken, make) -> dict:
    """{key: recipe} of every creature the spawn table (`taken`) does not have yet; make(key, kind, dcr, root, guid,
    parents, needs) builds one. A name an item has already ("bow") gets "npc_" in front."""
    known, out = {r.guid for r in taken.values()}, {}
    for key, c in table()["creatures"].items():
        if c["guid"] in known:
            continue                                 # doe, horse, bandit
        known.add(c["guid"])
        people = "look" in c or "biped" in key or "Humanoid" in c["dcr"]
        out["npc_" + key if key in taken else key] = make(
            key, "npc" if people else "animal", c["dcr"], c["root"], c["guid"], tuple(c.get("chain") or ()),
            "a body: ds/world/animals.py" if body_of(c) else "its body is not worked out here")
    return out


def body_of(c: dict | None) -> str | None:
    """Which way this creature gets its body: "agent", "horse", or None."""
    if c is None:
        return None
    if c["root"].endswith(".DR_Horse"):
        return "horse"
    return "agent" if c.get("mesh") and c.get("graph") else None


def gait_of(c: dict) -> dict:
    """What it can do. Clips, each {"clip", "seconds"}: idle, eat, walk, and where the game has them alert, trot, run, trot_hurt,
    fall and hurt[side]. walk_speed, trot_speed, run_speed in units a second. shape: see `body_shape`."""
    graph = "horse" if body_of(c) == "horse" else c.get("graph")
    if graph not in _gaits:
        if "moves" not in _table:
            try:
                table()["moves"] = json.loads(MOVES_FILE.read_text(encoding="utf-8"))
            except (OSError, ValueError) as ex:
                log.warning("no animal runs or falls: %s: %s", type(ex).__name__, ex)
                table()["moves"] = {}
        _gaits[graph] = {**table()["graphs"].get(graph, {}), **_table["moves"].get(graph, {})}
    from . import birds                              # ALTA_SMALL_GAME: the body of the tortoise. None for all others
    if (shape := birds.shape_of(graph)) is None:
        return _gaits[graph]
    return _gaits.setdefault((graph, "shape"), {**_gaits[graph], "shape": shape})


# READ, SpeedScalar of STUI_AIGait_Bear_Gallop, _Fox_Gallop and _Deer_Gallop_WhiteStag; every other gait has none
GALLOPS = {"AGV_AI_Quadruped_Bear": 0.8, "AGV_AI_Quadruped_Fox": 0.6}
WHITE_STAG = 1.15


def gallop_of(c: dict | None) -> float:
    """So many times the speed of its clip it gallops (ALTA_GAME_NUMBERS=animal_gallop; 1 without)."""
    from . import game_numbers
    if not c or not game_numbers.on("animal_gallop"):
        return 1.0
    return WHITE_STAG if "_WhiteStag" in c["dcr"] else GALLOPS.get(str(c.get("graph")).rsplit(".", 1)[-1], 1.0)


def strikes_of(c: dict | None) -> dict | None:
    """How it threatens and strikes: "menace", "threat", "near", "far", perhaps "charge", and "damage" of one strike. None: it never does."""
    if "strikes" not in _table:
        try:
            table()["strikes"] = json.loads(STRIKES_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError) as ex:
            log.warning("no animal strikes: %s: %s", type(ex).__name__, ex)
            table()["strikes"] = {}
    rows, c = _table["strikes"], c or {}
    row, damage = rows.get(c.get("graph")), rows.get("damage", {}).get(_key_of(c))
    return {**row, "damage": float(damage)} if row and damage else None


def _key_of(c: dict) -> str | None:
    """Its name in data/creatures.json."""
    if "keys" not in _table:
        table()["keys"] = {one["guid"]: key for key, one in table()["creatures"].items()}
    return _table["keys"].get(c.get("guid"))


def size_of(c: dict, spawn) -> float:
    return float(c.get("scale") or 1.0) * (spawn.scale[2] if spawn.scale else 1.0)


def body_shape(c: dict, clip: dict | None = None) -> list[tuple]:
    """Its body as balls and, for the legs, upright rods: (is it the head, how far ahead of its place, from how low, to how high,
    radius), in units of a body of scale 1. The trunk and the head's place in each clip are read from the bones: one that eats has
    its head near the ground. The legs are OURS: under both ends of the trunk, not where they are in the clip."""
    gait = gait_of(c)
    shape = gait.get("shape")
    if shape is None:                                # a bird, a snake: one ball as high as the game says it is
        low, high = c.get("bounds_min") or (-20.0, -20.0, 0.0), c.get("bounds_max") or (20.0, 20.0, 30.0)
        r = max(5.0, min(high[2] - max(0.0, low[2]), high[0] - low[0], high[1] - low[1]) / 2)
        return [(False, 0.0, r, r, r)]
    word = next((w for w in shape["heads"] if clip is not None and gait.get(w) is clip), "idle")
    (neck, head), chest = shape["heads"][word], shape["trunk"][-1]
    n = max(1, math.ceil(1.3 * math.dist(neck[:2], chest[:2]) / (neck[2] + chest[2])))       # no hole between the trunk and the neck
    throat = [[c + (v - c) * k / n for c, v in zip(chest, neck)] for k in range(1, n)]
    out = [(n == 0, ahead, up, up, r) for n, (ahead, up, r) in enumerate((head, neck, *throat, *shape["trunk"]))]
    return out + [(False, ahead, 0.4 * r, up, 0.4 * r) for ahead, up, r in (shape["trunk"][0], shape["trunk"][-1])]


# The game's own hit volumes (28 December 2026, the owner's note 76: "hit box of elk with pistol seemed to be off").
# READ, emulator_out/swarm18/animals/make_animal_hits.py: each HV_* file is a list of capsules that hang on the bones (an elk has 16:
# head, neck, two for the trunk of radius 43, twelve on the legs). The row of balls of body_shape was MADE from the bones: an elk's trunk
# was a tube of radius 25 from 86 to 137 units above the ground, where the game's reaches from 82 to 174, and its legs two thin rods.
HITS_FILE = CREATURES_FILE.with_name("animal_hits.json")
HITS_SWITCH = "ALTA_ANIMAL_HITS"                     # on by itself; 0: the row of balls of body_shape, as until 28 December
DENT = 1.5                                           # OURS: a capsule is a chain of balls, so near to each other that its side is nowhere
                                                     # more than this many units thinner than the game's, and never farther apart than
                                                     # their radius (a thin leg: 13 % of it at the most)
HORSE_HITS = "HV_Horse"                              # READ DR_HorseAnimControl line 42; creatures.json names none for a horse


def hit_shape(c: dict, clip: dict | None = None, share: float = 0.0) -> list[tuple] | None:
    """Its body as the game's own hit volumes, in the clip it plays and so far into it (0 to 1): balls as
    [(is it the head, how far ahead of its place, how far to its right, how high, radius)], units of a body of scale 1, the head first.
    A clip the file does not know (a fall) counts as standing still. None: no volumes are known for it, or ALTA_ANIMAL_HITS=0."""
    if not c or not switches.on(HITS_SWITCH, True):
        return None
    if "hits" not in _table:
        try:
            table()["hits"] = json.loads(HITS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError) as ex:
            log.warning("no hit volumes of the animals, their bodies are rows of balls: %s: %s", type(ex).__name__, ex)
            table()["hits"] = {}
    horse = body_of(c) == "horse"
    row = _table["hits"].get("horse" if horse else c.get("graph"))
    if not row or (HORSE_HITS if horse else str(c.get("hit_volumes")).rsplit(".", 1)[-1]) != row["hv"]:
        return None
    name = lambda one: str((one or {}).get("clip")).rsplit(".", 1)[-1]
    moments = row["clips"].get(name(clip)) or row["clips"].get(name(gait_of(c).get("idle")))
    if not moments:
        return None
    at = min(1.0, max(0.0, share)) * (len(moments) - 1)
    first = min(int(at), max(0, len(moments) - 2))
    a, b, part = moments[first], moments[min(first + 1, len(moments) - 1)], at - first
    out = []
    for (head, radius), u, v in zip(row["parts"], a, b):
        ends = [p + (q - p) * part for p, q in zip(u, v)]
        apart = min(radius, 2.0 * math.sqrt(max(0.0, 2.0 * radius * DENT - DENT * DENT))) or radius
        n = max(1, math.ceil(math.dist(ends[:3], ends[3:]) / apart))
        out += [(head, *(p + (q - p) * k / n for p, q in zip(ends[:3], ends[3:])), radius) for k in range(n + 1)]
    return sorted(out, key=lambda ball: not ball[0])


def creature_of(recipe) -> dict | None:
    """The creature a spawn recipe stands for when animals are on and its body is known, else None."""
    c = table()["by_guid"].get(recipe.guid) if way() != "off" else None
    return c if body_of(c) else None


def posed(recipe) -> bool:
    """The server sends this creature's pose."""
    c = creature_of(recipe)
    return c is not None and way() != "stand" and "idle" in gait_of(c)


class Vector:
    """A place or size as a script variable (FVector3f: three bare numbers, the form of the Movement entry's place)."""

    def __init__(self, xyz) -> None:
        self.xyz = tuple(float(v) for v in xyz)

    def write_delta(self, p) -> int:
        from .inventory import Asker
        q = Asker(p)
        for v in self.xyz:
            q.value(v)
        return q.noes


def scripts(recipe) -> list | None:
    """The script instances a creature is sent with, [(NetId, branch value, {member: value})], the root script first;
    None when this module has nothing to say about it."""
    from . import animal_bodies, sim
    from .inventory import AssetRef
    from .spawns import OwnState, root_script_netid
    c = creature_of(recipe)
    if c is None or root_script_netid(recipe) is None:           # (this loads the dictionary)
        return None
    if body_of(c) == "horse":
        values = {HORSE_SCENE: OwnState(HORSE_MESH)}
        if c["dcr"].endswith("DCR_Mule"):
            values[IS_MULE] = True
        return [(HORSE, HORSE_BRANCH, values)] + ([(HORSE_ANIMATION, HORSE_POSED)] if posed(recipe) else [])

    values = {BODY_SCENE: OwnState(AGENT_MESH), SCALE: float(c.get("scale") or 1.0)}
    wanted = {GRAPH: c["graph"], MESH: c["mesh"], RIM: c.get("rim")}
    if posed(recipe):
        wanted[HIT_VOLUMES] = c.get("hit_volumes")
    for member, path in wanted.items():
        number = sim.name_to_netid(path) if path else None
        if number is None:
            number = animal_bodies.number(path)       # ALTA_RARE_BODIES: a number of our own; None without it
        if number is not None:
            values[member] = AssetRef(number)
        elif member in (GRAPH, MESH):
            if path not in _told:
                log.warning("%s is not in the game's dictionary: %s gets no body", path, recipe.key)
            _told.add(path)
            return None
    values.update(animal_bodies.skin(c))             # ALTA_RARE_BODIES=skin; nothing without it
    branch = AGENT_BRANCH
    if c.get("static_bounds") and c.get("bounds_min") and c.get("bounds_max"):
        branch |= AGENT_FIXED_BOUNDS
        values[BOUNDS_MIN], values[BOUNDS_MAX] = Vector(c["bounds_min"]), Vector(c["bounds_max"])
    return [(AGENT, branch, values)]


# --- the ground -------------------------------------------------------------------
class Ground:
    """Heights the player has walked on (data/terrain_heights.json), smoothed: a body that walks over the 50-unit cells
    must not jump at their edges. Far from all of them the ground is as high as `level`."""
    REACH = 400.0

    def __init__(self, cells: dict, level: float) -> None:
        from .body_report import HEIGHT_CELL as size
        self.points = [((ix + 0.5) * size, (iy + 0.5) * size, z) for (ix, iy), z in cells.items()]
        self.level = level

    def __call__(self, x: float, y: float) -> float:
        total = weights = 0.0
        for px, py, z in self.points:
            d2 = (px - x) ** 2 + (py - y) ** 2
            if d2 < self.REACH ** 2:
                w = (1.0 - math.sqrt(d2) / self.REACH) ** 2 / (d2 + 100.0)
                total, weights = total + w * z, weights + w
        # The last bit of `level` keeps the height from jumping where the known ground begins.
        return (total + self.level * 1e-9) / (weights + 1e-9) if weights else self.level

    def distance(self, x: float, y: float) -> float:
        """How far the nearest known height is."""
        return min((math.hypot(px - x, py - y) for px, py, _ in self.points), default=math.inf)


def known_heights() -> dict:
    from .body_report import HeightMap
    return HeightMap().cells


# --- what it does -----------------------------------------------------------------
class Pause:
    """The animals' own time, in frames: it stands still while they are frozen (/freezeai, commands.py) and goes on from
    there afterwards. Without that it is the game's time."""

    def __init__(self) -> None:
        self.since: int | None = None                # the frame they were frozen at
        self.lost = 0                                # frames they have stood still before

    def freeze(self, frame: int) -> None:
        self.since = frame if self.since is None else self.since

    def go_on(self, frame: int) -> None:
        if self.since is not None:
            self.lost, self.since = self.lost + max(0, frame - self.since), None

    def __call__(self, frame: int) -> int:
        return (frame if self.since is None else min(frame, self.since)) - self.lost


own_time = Pause()


class _Step:
    """One thing it does: a clip from `start` for `seconds`, turning from one direction to another first, then going."""

    def __init__(self, start, clip, seconds, a, b, yaw_a, yaw_b, turning=0.0) -> None:
        self.start, self.clip, self.seconds, self.turning = start, clip, seconds, turning
        self.a, self.b, self.yaw_a, self.yaw_b = a, b, yaw_a, yaw_b

    def pose(self, t: float) -> tuple:
        """((x, y), direction, how far into the clip from 0 to 1) after t seconds of it."""
        turned = min(1.0, t / self.turning) if self.turning > 0 else 1.0
        yaw = _wrap_degrees(self.yaw_a + _wrap_degrees(self.yaw_b - self.yaw_a) * turned)
        gone = max(0.0, t - self.turning) / (self.seconds - self.turning) if self.a != self.b else 0.0
        return (tuple(a + (b - a) * gone for a, b in zip(self.a, self.b)), yaw,
                t / self.clip["seconds"] % 1.0 if self.clip else 0.0)

    def cut(self, t: float) -> "_Step":
        """The same, ended after t seconds."""
        here, yaw, _ = self.pose(t)
        return _Step(self.start, self.clip, t, self.a, here, self.yaw_a, yaw, min(self.turning, t))


class _Carried:
    """A clip that carries the body itself: "path" in data/animal_moves.json. `bend`: so many degrees farther round than the
    clip turns by itself. `size`: how big the body is drawn."""

    def __init__(self, start, clip, a, yaw, size=1.0, bend=0.0) -> None:
        self.start, self.clip, self.seconds, self.a, self.yaw_a, self.size, self.bend = start, clip, clip["seconds"], a, yaw, size, bend
        self.path = clip.get("path")
        if self.path and bend:                       # every piece of the way goes where the body looks by then, so it does not slide
            x = y = 0.0
            rows = [(x, y, self.path[0][2])]
            for k, (p, q) in enumerate(zip(self.path, self.path[1:])):
                c, s = math.cos(math.radians(bend * (k + 0.5) / 20)), math.sin(math.radians(bend * (k + 0.5) / 20))
                x, y = x + (q[0] - p[0]) * c - (q[1] - p[1]) * s, y + (q[0] - p[0]) * s + (q[1] - p[1]) * c
                rows.append((x, y, q[2]))
            self.path = rows
        self.b, self.yaw_b = self.place(1.0)

    def place(self, share: float) -> tuple:
        path = self.path
        if not path:
            return self.a, _wrap_degrees(self.yaw_a + self.bend * share)
        n = min(19, int(share * 20))
        ahead, right, turn = (v + (w - v) * (share * 20 - n) for v, w in zip(path[n], path[n + 1]))
        a, x, y = math.radians(self.yaw_a), ahead * self.size, right * self.size
        return ((self.a[0] + x * math.cos(a) - y * math.sin(a), self.a[1] + x * math.sin(a) + y * math.cos(a)),
                _wrap_degrees(self.yaw_a + turn + self.bend * share))

    def pose(self, t: float) -> tuple:
        share = min(1.0, t / self.clip["seconds"])
        return *self.place(share), min(Animal.HELD_AT, share)

    def cut(self, t: float) -> "_Carried":
        self.b, self.yaw_b = self.place(min(1.0, t / self.clip["seconds"]))
        self.seconds = t
        return self


class _Lunge:
    """A strike: it turns to this direction while the clip begins and goes `far` that way, as fast and as slow as the clip itself goes
    ahead, and is there when its jaws have closed (the end of "hits"). The game bends its strikes to the one they are meant for as well (READ, PuTrackingWarpEvent in the clips)."""
    TURNING = 0.2                                    # seconds. OURS

    def __init__(self, start, clip, a, yaw_a, yaw_b, far) -> None:
        self.start, self.clip, self.seconds, self.a, self.yaw_a, self.to = start, clip, clip["seconds"], a, yaw_a, yaw_b
        way = [row[0] for row in clip.get("path") or ()]
        self.there = min(1.0, (clip.get("hits") or (0.0, self.seconds))[1] / self.seconds)       # the share of the clip at which it is there
        self.way = way if way and way[-1] > 1.0 else None
        self.far = far if self.way else 0.0
        self.whole = self.seconds
        (self.b, self.yaw_b, _) = self.pose(self.seconds)

    def pose(self, t: float) -> tuple:
        share = min(1.0, t / self.clip["seconds"])
        gone = self.far * self._way(min(share, self.there)) / self._way(self.there) if self.way else 0.0
        a = math.radians(self.to)
        return ((self.a[0] + gone * math.cos(a), self.a[1] + gone * math.sin(a)),
                _wrap_degrees(self.yaw_a + _wrap_degrees(self.to - self.yaw_a) * min(1.0, t / self.TURNING)), min(Animal.HELD_AT, share))

    def _way(self, share: float) -> float:
        n = min(19, int(share * 20))
        return self.way[n] + (self.way[n + 1] - self.way[n]) * (share * 20 - n)

    def cut(self, t: float) -> "_Lunge":
        self.b, self.yaw_b, _ = self.pose(t)
        self.seconds = t
        return self


def bent(a, yaw: float, turn: float, radius: float, gone: float) -> tuple:
    """((x, y), direction) after so many units from `a`: round a circle of this radius until it has turned `turn` degrees, then
    straight on."""
    (x, y), side, a, bend = a, math.copysign(1.0, turn), math.radians(yaw), math.radians(abs(turn)) * radius
    b = min(gone, bend) / radius                     # turned so far, in radians
    x += radius * side * (math.sin(a + side * b) - math.sin(a))
    y -= radius * side * (math.cos(a + side * b) - math.cos(a))
    rest, a = max(0.0, gone - bend), a + side * b
    return (x + rest * math.cos(a), y + rest * math.sin(a)), _wrap_degrees(math.degrees(a))


class _Run:
    """A run: along a bend of this radius, then straight on, `turn` degrees round in all. The clip follows the way that is behind
    it, not the time, so the feet stay where they are put. `stride`: the way of one round of the clip, `first`: how far into a
    round it begins."""
    RAMP = 0.5                                       # seconds between standing and full speed, where no clip does that

    def __init__(self, start, a, yaw, turn, far, speed, clip, stride, radius, first=0.0, v0=0.0, v1=0.0) -> None:
        self.start, self.a, self.yaw_a, self.turn, self.speed, self.clip = start, a, yaw, turn, speed, clip
        self.stride, self.radius, self.first, self.v0, self.v1 = stride, radius, first, v0, v1
        self.bend = math.radians(abs(turn)) * radius
        far = max(1, math.ceil((max(far, self.bend) + first) / stride)) * stride - first       # it ends where the next clip begins
        self.up, self.down = (self.RAMP if v < speed else 0.0 for v in (v0, v1))
        slow = (v0 + speed) / 2 * self.up + (speed + v1) / 2 * self.down
        if slow > far:                               # too short for that: quicker up and down
            self.up, self.down, slow = self.up * far / slow, self.down * far / slow, far
        self.whole = self.seconds = self.up + self.down + (far - slow) / speed
        self.b, self.yaw_b = self.point(far)

    def gone(self, t: float) -> float:
        t = min(t, self.whole)
        first, last = min(t, self.up), max(0.0, t - (self.whole - self.down))
        way = self.speed * (t - first - last)
        if self.up:
            way += self.v0 * first + (self.speed - self.v0) * first * first / (2 * self.up)
        if self.down:
            way += self.speed * last - (self.speed - self.v1) * last * last / (2 * self.down)
        return way

    def point(self, way: float) -> tuple:
        """((x, y), direction) after so many units."""
        return bent(self.a, self.yaw_a, self.turn, self.radius, way)

    def pose(self, t: float) -> tuple:
        way = self.gone(t)
        return *self.point(way), (self.first + way) / self.stride % 1.0

    def cut(self, t: float) -> "_Run":
        self.b, self.yaw_b = self.point(self.gone(t))
        self.seconds = t
        return self


def points_of(steps, apart: float = 300.0) -> list[tuple]:
    """Places along the way of these steps, the first where they begin and the last where they end."""
    out = [steps[0].a]
    for s in steps:
        n = max(1, math.ceil(math.dist(s.a, s.b) / apart))
        out += [s.pose(s.seconds * k / n)[0] for k in range(1, n)] + [s.b]
    return out


class Animal:
    """Where one animal is, which way it looks and what it plays, at any frame: the same answer each time it is asked,
    because everything it will ever do follows from its number (`seed`), until somebody disturbs it. It stands or eats, turns
    towards a place near its home at its own turning speed and walks there at the speed of its walking clip."""
    FIRST_STAND = 3.0                                # seconds; short, so that a short look at the game shows the walk
    RADIUS = 600.0                                   # how far from home it goes: 6 metres
    HELD_AT = 0.999                                  # the end of a clip; 1.0 would be its beginning again

    def __init__(self, home, yaw: float, gait: dict, seed: int = 0, start_frame: int = 1, roam: bool = False,
                 heights=None, creature: dict | None = None, size: float = 1.0) -> None:
        """`heights`: the known ones, or a whole ground (terrain.Terrain). `creature`: its row of creatures.json, `size`: how
        big it is drawn; for being hit and for running."""
        self.gait, self.seed, self.heights = gait, seed, heights or {}
        self.roam = roam and "walk" in gait and gait.get("walk_speed", 0) > 0
        self.creature, self.size = creature, size
        self.mind = None                             # prey.py keeps there what it is afraid of
        self.herd = None                             # the same for all that were born together (wildlife.py)
        self._fallen: tuple | None = None            # (from which frame, place, direction, clip, share or None while it falls)
        self._bar = self._bar_at = 0.0               # what a hit has to take, on top of its own bar, to make it jerk again
        self._settle(home, yaw, start_frame)

    def _settle(self, home, yaw, start_frame) -> None:
        """This is its home from here on."""
        self.ground = self.heights if callable(self.heights) else Ground(self.heights, home[2])
        self.home = (home[0], home[1])
        self.lift = footing.lift_of(self.ground, home) if footing.enabled() else None
        self.start_frame, self.random = own_time(start_frame), random.Random(self.seed)
        idle = self.gait.get("idle")
        self.steps = [_Step(0.0, idle, self.FIRST_STAND if self.roam else math.inf, self.home, self.home, yaw, yaw)]
        self.until = 0.0                             # its own time at which a jerk, or setting off, is over
        self.run_ends = 0.0                          # its own time at which it stands again
        self.sent = self.mind = None
        if self._fallen:                             # a dead one that was moved
            self._fallen = (self._fallen[0], tuple(home), yaw, *self._fallen[3:])

    def _next(self) -> None:
        last = self.steps[-1]
        start, here, yaw = last.start + last.seconds, last.b, last.yaw_b
        if not self.roam:                            # it was disturbed, and stands again
            self.steps.append(_Step(start, self.gait.get("idle"), math.inf, here, here, yaw, yaw))
            return
        walk, speed = self.gait["walk"], self.gait["walk_speed"]
        if last.clip is walk:                        # it got there: one round of eating or looking about
            clip = self.random.choice([self.gait[k] for k in ("idle", "eat", "eat") if k in self.gait])
            self.steps.append(_Step(start, clip, clip["seconds"], here, here, yaw, yaw))
            return
        # Of a dozen places the one with the best known ground on the way. Without any known ground: the first. A steep way
        # (a rock or a roof the player stood on) only when there is no other, and one through the sea or over a cliff
        # (its distance to usable ground is endless) only when all are.
        from . import animal_ways
        ways = []
        for n in range(12):
            angle, far = self.random.uniform(0.0, math.tau), self.RADIUS * math.sqrt(self.random.random())
            x, y = self.home[0] + far * math.cos(angle), self.home[1] + far * math.sin(angle)
            to = math.degrees(math.atan2(y - here[1], x - here[0]))
            turning = abs(_wrap_degrees(to - yaw)) / self.gait.get("turn_rate", 90.0)
            # Whole rounds of the walking clip, so that it ends with the feet where the next clip has them.
            rounds = max(1, round((turning + math.hypot(x - here[0], y - here[1]) / speed) / walk["seconds"]))
            while rounds * walk["seconds"] - turning < 1.0:
                rounds += 1
            far = (rounds * walk["seconds"] - turning) * speed
            x, y = here[0] + far * math.cos(math.radians(to)), here[1] + far * math.sin(math.radians(to))
            on_the_way = [(here[0] + (x - here[0]) * k / 4, here[1] + (y - here[1]) * k / 4) for k in range(5)]
            heights = [self.ground(*p) for p in on_the_way]
            steep = max(abs(a - b) for a, b in zip(heights, heights[1:])) > 0.2 * far / 4
            unknown = max(self.ground.distance(*p) for p in on_the_way)
            steep = steep or animal_ways.blocked(here, (x, y))       # ALTA_ANIMAL_WAYS: a trunk or a rock in the way; False without it
            ways.append((unknown == math.inf, steep, unknown, n, (x, y), to, turning, rounds))
        *_, there, to, turning, rounds = min(ways)
        self.steps.append(_Step(start, walk, rounds * walk["seconds"], here, there, yaw, to, turning))

    def own_seconds(self, frame: int) -> float:
        """Its own time: seconds since it began, without those it was frozen."""
        return max(0.0, (own_time(frame) - self.start_frame) * FRAME_SECONDS)

    def at(self, frame: int) -> tuple:
        """(place, direction in degrees, clip or None, how far into the clip from 0 to 1)."""
        if self._fallen and frame >= self._fallen[0]:
            since, place, yaw, clip, share = self._fallen
            if share is None:
                share = min(self.HELD_AT, (frame - since) * FRAME_SECONDS / clip["seconds"])
            return (carcass.place(self, frame, place) if self.thrown else place), yaw, clip, share
        t = self.own_seconds(frame)
        while t >= self.steps[-1].start + self.steps[-1].seconds:
            self._next()
        s = next(s for s in reversed(self.steps) if s.start <= t)
        (x, y), yaw, share = s.pose(t - s.start)
        return (x, y, footing.level(self, x, y) if footing.enabled() else self.ground(x, y)), yaw, s.clip, share

    # -- what others make it do. `frame`: from which one on --
    def now(self, frame: int):
        """What it does at this frame."""
        self.at(frame)                               # makes the steps reach this moment
        t = self.own_seconds(frame)
        return next(s for s in reversed(self.steps) if s.start <= t)

    def _stop(self, frame: int) -> tuple:
        """It leaves off what it does. -> (its own time, (x, y), direction)"""
        step, t = self.now(frame), self.own_seconds(frame)
        done = step.cut(t - step.start)
        self.steps[self.steps.index(step):] = [done]
        self.run_ends = min(self.run_ends, t)
        return t, done.b, done.yaw_b

    def _turned(self, t: float, here, yaw: float, to: float) -> float:
        """It turns on the spot. -> when it is done"""
        turn, spots = _wrap_degrees(to - yaw), self.gait.get("spot")
        if spots:
            side = min(spots, key=lambda k: abs(float(k) - turn))
            step = _Carried(t, spots[side], here, yaw, self.size, turn - float(side))
        else:                                        # no clip for it: it steps round
            seconds = abs(turn) / self.gait.get("turn_rate", 90.0)
            step = _Step(t, self.gait.get("walk") or self.gait.get("idle"), seconds, here, here, yaw, to, seconds)
        self.steps.append(step)
        return t + step.seconds

    @property
    def dead(self) -> bool:
        return self._fallen is not None

    def can_act(self, frame: int) -> bool:
        """Not dead, not frozen (/freezeai), and not in the middle of a jerk or of setting off."""
        return not self.dead and own_time(frame) < own_time(frame + 1) and self.own_seconds(frame) >= self.until

    def look(self, frame: int, to: float, seconds: float = 40.0, clip: dict | None = None, first: dict | None = None) -> None:
        """It stops, turns this way when that is more than 20 degrees round, lifts its head and looks. `clip`: what it plays instead,
        `first`: once before that."""
        t, here, yaw = self._stop(frame)
        if abs(_wrap_degrees(to - yaw)) > 20.0:
            t = self._turned(t, here, yaw, to)
            yaw = to
        if first:
            step = _Carried(t, first, here, yaw, self.size)
            self.steps.append(step)
            t, here, yaw = t + step.seconds, step.b, step.yaw_b
        self.steps.append(_Step(t, clip or self.gait.get("alert") or self.gait.get("idle"), seconds, here, here, yaw, yaw))

    def strike(self, frame: int, clip: dict, to: float, far: float, then: dict | None = None):
        """It strikes this way and goes `far` with it, then stands there and plays `then`. -> the step of the strike: one that was
        cut short (it was hit and jerked, or fell) is shorter than its `whole`."""
        t, here, yaw = self._stop(frame)
        step = _Lunge(t, clip, here, yaw, to, far)
        self.steps += [step, _Step(t + step.seconds, then or self.gait.get("idle"), 40.0, step.b, step.b, step.yaw_b, step.yaw_b)]
        return step

    def plan_run(self, frame: int, to: float, far: float, hurt: bool = False, charge: dict | None = None) -> list:
        """The steps of a run in this direction, about so far: the clip that sets off, the run, and the clip that stops. One that
        runs already goes over into the new way. Nothing is changed yet, see `run`. []: this kind has no run. `charge`: another clip with
        its own speed instead of the run."""
        word = next((w for w in (("trot_hurt",) if hurt else ()) + ("run", "trot") if w in self.gait), None)
        if word is None:
            return []
        clip, speed = self.gait[word], self.gait["trot_speed" if word == "trot_hurt" else word + "_speed"]
        if charge and not hurt:
            clip, speed = charge, charge["speed"]
        stride, before, t, steps = speed * clip["seconds"] * self.size, self.now(frame), self.own_seconds(frame), []
        if word == "run" and clip is self.gait["run"]:
            speed *= gallop_of(self.creature)        # its legs go slower or faster with it: `stride` stays the clip's
        here, yaw, _ = before.pose(t - before.start)
        turn, v, first = _wrap_degrees(to - yaw), 0.0, 0.0
        if isinstance(before, _Run):
            v, first = speed, (before.first + before.gone(t - before.start)) % stride if before.clip is clip else 0.0
        elif word == "run" and "start" in self.gait:
            starts = self.gait["start"]
            side = min(starts, key=lambda k: abs(float(k) - turn))
            steps.append(_Carried(t, starts[side], here, yaw, self.size, turn - float(side)))
            far -= math.dist(here, steps[0].b)
            t, here, yaw, turn, v = t + steps[0].seconds, steps[0].b, steps[0].yaw_b, 0.0, speed
        stop = self.gait.get("stop") if word == "run" else None
        radius = speed / math.radians(self.gait.get("turn_rate", 90.0))
        steps.append(_Run(t, here, yaw, turn, far, speed, clip, stride, radius, first, v, speed if stop else 0.0))
        if stop:
            steps.append(_Carried(t + steps[-1].seconds, stop, steps[-1].b, steps[-1].yaw_b, self.size))
        return steps

    def run(self, frame: int, steps: list) -> None:
        """It does what `plan_run` worked out for this frame, and lives where that ends."""
        self._stop(frame)
        self.steps += steps
        self.home, self.run_ends = steps[-1].b, steps[-1].start + steps[-1].seconds
        if not isinstance(steps[0], _Run):
            self.until = steps[0].start + steps[0].seconds

    def run_left(self, frame: int) -> float:
        """Seconds until it slows down; 0 when it does not run."""
        step, t = self.now(frame), self.own_seconds(frame)
        if t < self.until:                           # it is setting off
            step = next((s for s in self.steps if s.start > step.start and isinstance(s, _Run)), step)
        return max(0.0, step.start + step.seconds - step.down - t) if isinstance(step, _Run) else 0.0

    def graze(self, frame: int) -> None:
        """It calms down, and lives here from now on."""
        t, here, yaw = self._stop(frame)
        self.home = here
        clip = self.gait.get("eat") or self.gait.get("idle")
        self.steps.append(_Step(t, clip, clip["seconds"] if clip and self.roam else math.inf, here, here, yaw, yaw))

    def flinch(self, frame: int, side: str, part: float) -> bool:
        """It was hit on this side ("front", "back", "left", "right") and lost this part of its full health. One that stands
        or walks jerks with the whole body; one that runs goes on. READ, DR_AIAgent_Quadruped_HitReact: a doe jerks at any hit, the
        others when it takes more than 0.067; after each the bar is 0.25 higher and sinks again by 0.25 in 6 seconds."""
        clip, now = (self.gait.get("hurt") or {}).get(side), frame * FRAME_SECONDS
        bar = max(0.0, self._bar - (now - self._bar_at) * 0.25 / 6.0)
        own = 0.0 if "_Doe" in str((self.creature or {}).get("dcr")) else 0.067
        if clip is None or not self.can_act(frame) or part <= own + bar or self.own_seconds(frame) < self.run_ends:
            return False
        self._bar, self._bar_at = min(0.75, bar + 0.25), now
        t, here, yaw = self._stop(frame)
        self.steps.append(_Carried(t, clip, here, yaw, self.size))
        self.until = t + clip["seconds"]
        return True

    def die(self, frame: int) -> bool:
        """It falls and stays down. False: this kind has no falling clip, it only stops where it is."""
        place, yaw, clip, share = self.at(frame)
        fall = self.gait.get("fall")
        self.tips = None if fall else footing.fall_of(self.creature)
        self.thrown, self.tips = carcass.thrown(self, frame, self.tips)      # ALTA_CARCASS_FALL: (None, the same) without it
        if self.tips and self.tips.get("plays"):     # a bird: the game has a clip that lays it down
            fall, self.tips = self.tips, None
        if self.tips:                                # footing.py tips it over in this pose
            self._fallen = (frame, place, yaw, self.tips, 0.0)
            return True
        self._fallen = (frame, place, yaw, fall, None) if fall else (frame, place, yaw, clip, share)
        return bool(fall)

    TOLD_NEW = 125                                   # frames a place is told as new, as spawns.py does for placed things
    tips = None                                      # how it tips over: footing.fall_of
    thrown = None                                    # where it goes while it falls: carcass.Throw (ALTA_CARCASS_FALL)
    struck = None                                    # the newest hit, for that: carcass.note
    _same = None                                     # what the newest Movement entry said

    def movement(self, entity, frame: int, scale=None, with_pose: bool = True):
        """The Movement payload of a world message, and the entity put there. Someone else who moved the entity since
        the last message (Simulation.move_thing) gave it a new home."""
        if self.sent is not None and entity.position != self.sent:
            self._settle(entity.position, (entity.rotation or (0.0, 0.0, 0.0))[1], frame)
        place, yaw, clip, phase = self.at(frame)
        turn = (0.0, yaw, 0.0)
        if footing.enabled():
            place, turn = footing.of(self, place, yaw, frame)
        now, offset = (place, turn, clip and clip["clip"], phase), 0
        if P.world_share() and now == self._same:            # dead or frozen: it keeps its date, so it need not be told again
            offset = max(0, frame - entity.moved_frame - self.TOLD_NEW)
        else:
            entity.moved_frame = frame
        entity.position, entity.rotation, self._same = place, turn, now
        self.sent = place
        pose = (P.ds_asset_id(clip["clip"]), phase) if with_pose and clip else None
        return P.encode_movement_bucket(place, frame_offset=offset, rotation=entity.rotation, scale=scale, pose=pose)


def payload(spawn, recipe, entity, appear: int):
    """What build_entity puts in the Movement bucket of a creature: a function of the frame. None: not one of ours."""
    c = creature_of(recipe)
    if c is None or not spawn.ds:
        return None
    from . import birds
    from .terrain import land
    animal = entity.animal = (birds.maker(c) or Animal)(spawn.location, spawn.yaw, gait_of(c), entity.entity_id, appear, way() == "wander",
                                    land() or known_heights(), c, size_of(c, spawn))
    with_pose = posed(recipe)
    return lambda frame: animal.movement(entity, frame, spawn.scale, with_pose)
