"""Where the game draws its trees, rocks and loose things: data/foliage_places.json, for ds/world/gathering.py.

Trees and rocks are not entities. The game draws them itself as instances of the generated world, and the server cannot
work out where they stand. So a tool reads them once from the running game:
    python emulator_out/swarm4/on-screen/real-trees/foliage_peek.py        (repository root, the player in the world)
and writes data/foliage_places.json (game data, never into Git). THIS module only reads that file: the server never
reads the game's memory. Nothing here sends anything to the game.

The file: {"version": 1, "seed": 622, "areas": [[x, y, radius, instances, when], ...],
           "meshes": {mesh: {"kind": "tree" | "rock" | "pick" | "boulder" | "", "recipe", "stui", "spawner", "guessed", "extent"}},
           "places": {mesh: [[x, y, z, scale], ...]}}         units (centimetres), the world's own axes.
"areas" are the circles that were read: inside one the server knows every tree, outside it knows nothing.

How big a thing is (what the aim has to meet):
- a tree is an upright trunk. Its thickness in the game is GetCompositeMeshDiameter(mesh) times the instance's scale
  (READ DR_HarvestableTree action 80); that function is native and was not read, and the file has only the mesh's box.
  OURS until it is read: thickness = the tree's height / 40 (a pine of 16 m: 40 cm), at least 6 and at most 250; without
  a box by the word in the mesh's name (sapling 8, sml 20, med 40, lrg 70) times the scale.
- a rock is as wide as its mesh's box (READ from the mesh: ExtendedBounds) times the scale, 80 without a box.
- a "boulder" is a large rock of the scenery (GRANITE below): it stands in the way of animals and shots (cover.py, animal_ways.py),
  gives nothing and cannot be mined. The reading tool leaves these meshes out, so they come from data/plant_grids.json (with_grids).
- a loose thing is picked up from near by, no aim needed (gathering.REACH)."""
from __future__ import annotations

import json
import logging
import math
import os
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.foliage")

FILE = Path(__file__).resolve().parents[2] / "data" / "foliage_places.json"
TOOL = "emulator_out/swarm4/on-screen/real-trees/foliage_peek.py"
CELL = 1000.0                                            # units to a side of a square of the lookup
SLACK = 25.0                                             # OURS: so far beside the trunk a swing still counts
SIZES = (("sap", 8.0), ("seedling", 6.0), ("sml", 20.0), ("small", 20.0), ("med", 40.0), ("lrg", 70.0), ("large", 70.0))
KINDS = ("tree", "rock", "pick")
BOULDER = "boulder"                                      # a kind of its own: nobody who asks for a tree, a rock or a pick gets one
# The game's granite, for whatever runs or flies into it (28 December 2026, the owner's note 71: "animals can run through rocks").
#     mesh: (half sizes of its box, the middle of the box seen from the mesh's own point, the least scale its spawner gives it)
# READ from the game's own files, the IoStore container read with emulator_out/recovered/tools/utoc_read.py; the reading is repeated by
# emulator_out/swarm18/rock_boxes/read_rock_boxes.py:
# - the box is the mesh's saved ExtendedBounds (7 doubles before the render data in the cooked StaticMesh). For the eight medium rocks
#   it is to 0.1 unit the box the reading tool took from the running game (the "extent" of the file's own table), so the way of
#   reading is MEASURED right on eight meshes; the tool never kept the middle.
# - the scale is the ScaleSettings (least, most) of the mesh's foliage nodes: VTS_Gameplay_Rocks for the medium ones (0.2 to 0.3 for
#   med_08: the file's 1,201 read ones go from 0.200 to 0.300, MEASURED), VTS_T_P_Rocks_Lrg_01 for the large ones (lrg_01 to 04:
#   0.7 to 1.2; LI_lrg_01: 0.3 to 0.5, 02: to 0.35, 03: to 0.45). The game ships collision meshes for every mesh here.
#   UNSURE: lrg_01 to 04 also stand in VTS_Coastal_SIE_Base_02_Large, there with no scale of their own (see below); by the numbers of
#   places about one in twenty-five of them comes from there.
#   The least is what cover.py takes for a rock whose scale no file has (OURS: never bigger than the game's). MEASURED on the 11,600
#   medium rocks whose scale was read: half of them are at most 1.25 times that least, one in ten of med_01 to 04 is 1.6 to 2.1 times it.
# NOT here, and so no rock for the server: SM_granite_rocks_lrg_05, 07 and 08 (8 places in plant_grids.json: their nodes in
# VTS_Coastal_SIE_Base_02_Large name no scale, so it is the class's own, which is not in the data files), lrg_06 (no place) and
# SM_granite_rocks_cluster_sml_02 (57 places: a flat heap 18 units high at scale 1, with no collision mesh among the game's files).
GRANITE = {
    "SM_granite_rocks_med_01": ((233.1, 255.2, 151.9), (-11.0, -5.6, 16.1), 0.3),
    "SM_granite_rocks_med_02": ((172.6, 195.3, 156.9), (9.3, 11.1, -2.7), 0.3),
    "SM_granite_rocks_med_03": ((173.1, 178.8, 126.3), (5.9, -12.5, 10.3), 0.4),
    "SM_granite_rocks_med_04": ((116.1, 148.3, 99.2), (-2.4, -10.8, 2.6), 0.5),
    "SM_granite_rocks_med_05": ((85.0, 155.0, 82.4), (-6.7, -1.4, -2.5), 0.5),
    "SM_granite_rocks_med_06": ((279.7, 262.3, 173.4), (17.4, 12.0, -1.7), 0.3),
    "SM_granite_rocks_med_07": ((248.1, 198.7, 134.0), (0.5, -8.7, 25.3), 0.3),
    "SM_granite_rocks_med_08": ((403.8, 292.2, 289.1), (-3.4, -7.1, 36.1), 0.2),
    "SM_granite_rocks_lrg_01": ((430.1, 549.9, 524.2), (0.7, -2.7, 3.3), 0.7),
    "SM_granite_rocks_lrg_02": ((394.9, 401.1, 497.7), (6.6, -33.1, 53.5), 0.7),
    "SM_granite_rocks_lrg_03": ((579.2, 437.1, 584.9), (-0.3, -0.6, -3.3), 0.7),
    "SM_granite_rocks_lrg_04": ((542.0, 649.0, 441.3), (4.4, 41.5, -29.9), 0.7),
    "SM_LI_granite_lrg_01": ((1031.2, 1055.3, 952.2), (-66.9, -34.3, 401.9), 0.3),
    "SM_LI_granite_lrg_02": ((1816.4, 1519.5, 1098.6), (102.1, -24.1, 190.6), 0.3),
    "SM_LI_granite_lrg_03": ((1566.4, 1144.7, 719.6), (131.1, -162.4, -124.0), 0.3),
}
BOULDERS = tuple(mesh for mesh in GRANITE if "_lrg_" in mesh)       # the large ones: the game's data gives them no recipe


def facing(pitch: float, yaw: float) -> tuple:
    """The look as a vector of length 1 (as combat.facing: degrees, pitch up)."""
    p, y = math.radians(pitch), math.radians(yaw)
    return math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), math.sin(p)


def thickness(mesh: str, extent, scale: float) -> float:
    """A tree's trunk in units. OURS, see the head of this file."""
    if extent and extent[2] > 0:
        return min(250.0, max(6.0, 2.0 * extent[2] * scale / 40.0))
    low = mesh.lower()
    return min(250.0, max(6.0, next((size for word, size in SIZES if word in low), 30.0) * scale))


class Thing:
    """One drawn instance."""
    __slots__ = ("id", "mesh", "kind", "recipe", "guessed", "x", "y", "z", "scale", "radius", "height", "thick", "yaw", "sized", "turned")

    def __init__(self, mesh: str, row: dict, place) -> None:
        self.mesh, self.kind, self.recipe, self.guessed = mesh, row["kind"], row.get("recipe") or "", bool(row.get("guessed"))
        self.x, self.y, self.z, self.scale = float(place[0]), float(place[1]), float(place[2]), float(place[3])
        turn = place[4] if len(place) > 4 else 0.0       # rows read before 26 December 2026 have no turn
        self.yaw, self.sized = float(turn or 0.0), turn is not None      # None: with_grids, its scale is not known
        self.turned = len(place) > 4 and turn is not None                # the row names its turn: for cover.py, a rock's box is not round
        self.id = f"{mesh}@{round(self.x)},{round(self.y)},{round(self.z)}"       # the same in every run and after a new read
        extent = row.get("extent")
        if self.kind == "tree":
            self.thick = thickness(mesh, extent, self.scale)
            self.radius = self.thick / 2
            self.height = 2.0 * extent[2] * self.scale if extent and extent[2] > 0 else 40.0 * self.thick
        else:
            self.thick = 0.0
            self.radius = max(extent[0], extent[1]) * self.scale if extent and max(extent[:2]) > 0 else 80.0
            self.height = 2.0 * extent[2] * self.scale if extent and extent[2] > 0 else 2.0 * self.radius
            if self.kind == "rock":
                self.radius = min(self.radius, 600.0)    # a cliff's box is not a thing to stand 6 m from and hit

    @property
    def key(self) -> str:
        """The recipe as data/gathering.json names it: "Wood_YellowPine", "Stone", "Branch"; "" when only guessed."""
        return self.recipe.rsplit(".", 1)[-1].removeprefix("DCR_ResourceNode_").removeprefix("DCR_")

    def far(self, x: float, y: float) -> float:
        return math.hypot(self.x - x, self.y - y)


def _to_upright(a, b, thing: Thing) -> tuple[float, float]:
    """(how near the path a-b comes to the thing's upright middle line, how far along a-b that is: 0 to 1)."""
    low, high = thing.z - 50.0, thing.z + max(thing.height, 100.0)

    def gap(t: float) -> float:
        px, py, pz = (a[i] + (b[i] - a[i]) * t for i in range(3))
        dz = low - pz if pz < low else pz - high if pz > high else 0.0
        return math.sqrt((px - thing.x) ** 2 + (py - thing.y) ** 2 + dz * dz)

    lo, hi = 0.0, 1.0                                    # the gap to a straight line has one lowest place
    for _ in range(40):
        one, two = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        if gap(one) <= gap(two):
            hi = two
        else:
            lo = one
    t = (lo + hi) / 2
    return gap(t), t


class Places:
    """The file in a lookup by squares of 10 m."""

    def __init__(self, raw: dict) -> None:
        if not isinstance(raw, dict) or raw.get("version") != 1 or not isinstance(raw.get("places"), dict):
            raise ValueError("not a foliage_places.json of version 1")
        self.seed = raw.get("seed")
        self.areas = [(float(a[0]), float(a[1]), float(a[2])) for a in raw.get("areas", ()) if len(a) >= 3]
        self.things: list[Thing] = []
        self.left_out = self.doubles = 0
        chosen: dict[tuple, Thing] = {}
        self._grid: dict[tuple, list] = {}
        self.widest = 0.0
        self.shapes, self.reach = {}, None               # cover.py's: how each rock stands, how far the widest reaches; one for all who ask
        meshes = raw.get("meshes") or {}
        # For cover.py: mesh -> (half sizes of its box as the file says, the box's middle and the least scale as GRANITE says).
        self.boxes = {mesh: (row.get("extent"), *GRANITE.get(mesh, (None, (0.0, 0.0, 0.0), None))[1:])
                      for mesh, row in meshes.items() if isinstance(row, dict)}
        for mesh, rows in raw["places"].items():
            row = meshes.get(mesh)
            if not isinstance(row, dict) or row.get("kind") not in (*KINDS, BOULDER):
                continue                                 # --everything of the tool: grass and fences are nothing to gather
            for place in rows:
                try:
                    thing = Thing(mesh, row, place)
                    if not all(map(math.isfinite, (thing.x, thing.y, thing.z, thing.scale))):
                        raise ValueError("a number is not finite")
                except (TypeError, ValueError, IndexError):
                    self.left_out += 1
                    continue
                spot = (thing.kind, round(thing.x), round(thing.y), round(thing.z))
                other = chosen.get(spot)                 # the game may draw one instance with two meshes (a lesser mesh, a
                if other is not None:                    # trunk and its crown): one place is one thing, the named one first
                    self.doubles += 1
                    if not (other.guessed and not thing.guessed):
                        continue
                chosen[spot] = thing
        for thing in chosen.values():
            self.things.append(thing)
            self._grid.setdefault(self.cell(thing.x, thing.y), []).append(thing)
            self.widest = max(self.widest, thing.radius)
        self.counts = {k: sum(1 for t in self.things if t.kind == k) for k in KINDS}
        self.boulders = sum(1 for t in self.things if t.kind == BOULDER)

    @staticmethod
    def cell(x: float, y: float) -> tuple[int, int]:
        return math.floor(x / CELL), math.floor(y / CELL)

    def known(self, x: float, y: float) -> bool:
        """Was this spot read? Only then "no tree here" is true."""
        return any(math.hypot(x - ax, y - ay) <= r for ax, ay, r in self.areas)

    def around(self, x: float, y: float, far: float, kind: str | None = None) -> list[Thing]:
        """Every thing whose middle is within `far` of the spot (flat), the nearest first."""
        (i0, j0), (i1, j1) = self.cell(x - far, y - far), self.cell(x + far, y + far)
        out = [t for i in range(i0, i1 + 1) for j in range(j0, j1 + 1) for t in self._grid.get((i, j), ())
               if (kind is None or t.kind == kind) and t.far(x, y) <= far]
        return sorted(out, key=lambda t: t.far(x, y))

    def along(self, eye, ahead, reach: float, kind: str) -> Thing | None:
        """The first tree or rock the aim meets: the look from the eye, `reach` units long, passes its trunk (its box for a
        rock) no further beside than SLACK. A swing from inside a rock's box counts too."""
        end = tuple(e + reach * a for e, a in zip(eye, ahead))
        best = None
        for t in self.around(eye[0], eye[1], reach + min(self.widest, 600.0) + SLACK, kind):
            beside, along = _to_upright(eye, end, t)
            if beside <= t.radius + SLACK and (best is None or along < best[0]):
                best = (along, t)
        return best and best[1]

    def nearest(self, x: float, y: float, z: float, reach: float, kind: str, skip=()) -> Thing | None:
        """The nearest thing of a kind within reach of the feet (no more than 3 m above or below), not one of `skip`."""
        return next((t for t in self.around(x, y, reach, kind) if abs(t.z - z) <= 300.0 and t.id not in skip), None)

    def describe(self, x: float, y: float) -> str:
        if not self.known(x, y):
            return f"not read here ({len(self.things)} things known elsewhere)"
        near = self.around(x, y, 2000.0)
        parts = []
        for kind, word in (("tree", "trees"), ("rock", "rocks"), ("pick", "things to pick up"), (BOULDER, "large rocks that only stand there")):
            of = [t for t in near if t.kind == kind]
            if of:
                parts.append(f"{len(of)} {word} (the nearest {of[0].far(x, y) / 100:.1f} m)")
        return "within 20 m: " + (", ".join(parts) or "nothing")


_loaded: tuple | None = None                             # (path, its time and size, Places or None)


def world_seed() -> int | None:
    try:
        return switches.number("ALTA_WORLD_SEED", "622", int)
    except ValueError:
        return None


def with_grids(raw: dict) -> dict:
    """ALTA_PLACES_MORE=1: the file and what data/plant_grids.json knows besides (26 December 2026, the owner's notes 9 and 11: a small stone
    and a feather that could not be taken). That file has the same instances of the game, read for hiding a felled tree (plant_gone.py),
    also from land the first reading had not loaded; both things stood in it, 1 m from the player. It has no scale: 1 is taken.
    Only kinds the file's own table knows, and nothing where a thing of the kind is known already.
    Not what that file read wrong (28 December 2026, MEASURED in the owner's files, see plant_gone.py): a place on its square's corner line
    was read as zero, and a grid of one plant that plant_gone.lone finds drawn elsewhere is that plant, known already. Both made trees,
    rocks and plants where the game draws nothing: 3,248 of the 16,773 more things, a second sugar pine 10 m beside the real one among them.
    And the large rocks (BOULDERS): the file's table does not name them, so they were left out here and no animal and no shot met them
    (28 December 2026). Their box is GRANITE's; their scale is not in that file either: the least their spawner gives is taken."""
    if not switches.on("ALTA_PLACES_MORE"):
        return raw
    try:
        from . import plant_gone
        grids = json.loads(Path(plant_gone.FILE).read_text(encoding="utf-8"))
        if grids.get("seed") != raw.get("seed"):
            return raw
        meshes, places = dict(raw["meshes"]), {mesh: list(rows) for mesh, rows in raw["places"].items()}
        for mesh in BOULDERS:
            if (meshes.get(mesh) or {}).get("kind") not in (*KINDS, BOULDER):      # a table that names one with a kind keeps it
                meshes[mesh] = {"kind": BOULDER, "recipe": "", "guessed": False, "extent": list(GRANITE[mesh][0])}
        there: dict = {}
        for mesh, rows in places.items():
            for row in rows:
                there.setdefault((meshes.get(mesh, {}).get("kind"), round(row[0] / 100), round(row[1] / 100)), []).append(row)
        more = half = same = 0
        elsewhere = plant_gone.lone(grids["grids"], raw["places"], raw.get("areas"))
        for n, grid in enumerate(grids["grids"]):
            kind = meshes.get(grid["mesh"], {}).get("kind")
            if kind not in (*KINDS, BOULDER):
                continue
            if n in elsewhere:
                same += 1                                # its one plant is drawn elsewhere and is known: no second one here
                continue
            for x, y, z in grid["at"]:
                if not all(math.isfinite(v) and abs(v) < 2e6 for v in (x, y, z)):
                    continue                             # 34 of 10,546 rows are no places (MEASURED)
                if plant_gone.not_read(grid["key"], (x, y, z)):
                    half += 1                            # read as zero: nothing is drawn on the corner line
                    continue
                i, j = round(x / 100), round(y / 100)
                if any(math.dist(row[:2], (x, y)) < 60.0 for a in (-1, 0, 1) for b in (-1, 0, 1) for row in there.get((kind, i + a, j + b), ())):
                    continue
                row = [x, y, z, GRANITE[grid["mesh"]][2] if kind == BOULDER and grid["mesh"] in GRANITE else 1.0, None]
                places.setdefault(grid["mesh"], []).append(row)
                there.setdefault((kind, i, j), []).append(row)
                more += 1
        log.info("[FOLIAGE] %d more things are known from %s%s", more, plant_gone.FILE,
                 f" ({half} places on a corner line and {same} grids whose one plant is drawn elsewhere are left out)" if half or same else "")
        return dict(raw, places=places, meshes=meshes)
    except Exception as ex:  # noqa: BLE001 - then only what the file itself says
        log.warning("[FOLIAGE] nothing more is known: %s: %s", type(ex).__name__, ex)
        return raw


def load(path: Path | None = None) -> Places | None:
    """The places, or None when the file is not there, cannot be read or is of another world. Read again only when the file
    changed (the tool may be run while the server is up). Never raises."""
    global _loaded
    path = Path(path or FILE)
    try:
        stat = path.stat()
        stamp = (stat.st_mtime_ns, stat.st_size, switches.on("ALTA_PLACES_MORE"))
    except OSError:
        _loaded = None
        return None
    if _loaded is not None and _loaded[0] == path and _loaded[1] == stamp:
        return _loaded[2]
    places = None
    try:
        places = Places(with_grids(json.loads(path.read_text(encoding="utf-8"))))
        if places.seed is not None and world_seed() is not None and places.seed != world_seed():
            log.warning("[FOLIAGE] %s is of the world %s, this one is %s: not used", path.name, places.seed, world_seed())
            places = None
        else:
            log.info("[FOLIAGE] %s: %d trees, %d rocks, %d things to pick up in %d read circle(s)%s", path.name,
                     places.counts["tree"], places.counts["rock"], places.counts["pick"], len(places.areas),
                     (f", {places.boulders} large rocks that only stand in the way" if places.boulders else "")
                     + (f", {places.left_out} rows left out" if places.left_out else "")
                     + (f", {places.doubles} drawn twice at one place counted once" if places.doubles else ""))
    except (OSError, ValueError, TypeError, KeyError, IndexError) as ex:
        log.warning("[FOLIAGE] %s cannot be read: %s: %s", path.name, type(ex).__name__, ex)
        places = None
    _loaded = (path, stamp, places)
    return places
