"""Reads, once, from the owner's own RUNNING game what the server cannot know from the files: roads, zones, special places, mines,
water, sky colours, flags, pianos, signs and exclusion zones. Started by hand (read_places.bat) while you stand in the world.

It only READS (Proc of emulator_out/ghidra/overnight/dump_type.py opens the game with PROCESS_VM_READ). Nothing is written to the
game, no network, no keys. The server never does this itself. A read that fails gives nothing, never a fault in the game.

    python tools/read_places.py                 one reading, added to data/read_places.json (game data: never into Git)
    python tools/read_places.py --dry           print only
    options: --out FILE, --seed N (else the world number of the start file, 622), --more WORD,WORD (objects of other classes, as part "asked")
Walk to another place and run it again: what was read stays. Flags, pianos, signs, water and mines are most likely in the game's
memory only near you, so read once in a town, at an outpost, at a stronghold, on a road, at a lake and at a mine.

HOW, and how sure ("sure" in the file: the same way of reading has already given right answers on the running game):
  sure     the object table, names, classes, outers (action_map_peek.py, actor_peek.py)
  sure     placed levels, by poi_peek.py's way (it read the 416 places): world subsystem +0x298, manager +0xa0 -> part "places";
           here ALL of them are kept with their package, also mines and vignettes, which that tool only counted
  sure     the mesh of a mesh component (+0x5A8) and its instances (+0x648), by foliage_peek.py's way. The place of a component
           (ComponentToWorld) is voted from +0x1B0 to +0x1E0 as there; the file says what was taken and how many were sound
  UNSURE   everything under "fields": the names, kinds and places of an object's members, which the game's own class descriptions
           give (Unreal 5's UStruct and FProperty; the offsets are the ENGINE'S USUAL ones, never tried on this game). So nothing is
           believed before FOUR offsets known from the class dump come out right (CHECKS); else "fields" stay empty.
  UNKNOWN  which class holds what. Classes are chosen by words in their names (PARTS). "classes" counts every class whose
           name has one of the wide words, so that the next reading can ask for the right one with --more.
Danger tiers: the game gets them from the SERVER, so next to our server it can only show our own dealing; the part "zones" looks
for labels and tables, not for the true dealing of a seed. Texts whose name sounds like a person or an account are never written."""
from __future__ import annotations

import json
import math
import os
import re
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "alta-local-server" / "data" / "read_places.json"
PEEK = ROOT / "emulator_out" / "ghidra" / "overnight"
# known from the class dump and from tools that ran on the game
GOBJECTS, PER_CHUNK, ITEM, HEAD = 0x0F005780, 0x10000, 0x18, 0x28
SUBSYSTEM_MANAGER, PLACED, MANIFEST, PLACE = 0x298, 0xA0, 0x10, 0x20
ROOT_COMPONENT, MESH, INSTANCES, COMPONENT, MATRIX = 0x1B8, 0x5A8, 0x648, 0x660, 0x80
CTW_TRY = (0x1E0, 0x1D0, 0x1C0, 0x1B0)
CAMERA = 0x1590 + 0x10
CHECKS = (("Actor", "RootComponent", 0x1B8), ("SceneComponent", "RelativeLocation", 0x140),
          ("StaticMeshComponent", "StaticMesh", 0x5A8), ("InstancedStaticMeshComponent", "PerInstanceSMData", 0x648))
# the engine's usual ones: believed only after CHECKS
SUPER, PROPERTIES = 0x40, 0x50                           # UStruct
F_CLASS, F_OWNER, F_NEXT, F_NAME = 0x08, 0x10, 0x18, 0x20            # FField
P_DIM, P_SIZE, P_OFFSET, P_END = 0x30, 0x34, 0x44, 0x70              # FProperty; its own part (inner, struct) begins at P_END

# part -> (words in a CLASS name, words in a MESH name). All small letters.
PARTS = {
    "roads": (("roadspline", "road"), ()),
    "zones": (("subzonelabel", "zonelabel", "worldzone", "zonedata", "worldtier", "dangertier", "lawless"), ()),
    "mines": (("minespawn", "mineentrance", "vignette", "mineableregion"), ("mine_entrance", "mineentrance", "mine_door")),
    "water": (("waterbody", "waterplane", "avwater", "watersurface", "watervolume", "river", "lake", "ocean"),
              ("water", "river", "lake", "ocean")),
    "sky": (("climateregion", "skyatmosphere", "exponentialheightfog", "skycolor", "skylight"), ()),
    "flags": (("pointflag", "altaflag"), ("flag",)),
    "pianos": (("piano", "diegeticmusic"), ("piano",)),
    "exclusion": (("exclusion", "trackvolume", "blockingvolume", "killz"), ()),
    "signs": (("namesign",), ("sign_",)),
}
WIDE = ("road", "spline", "zone", "tier", "mine", "vignette", "water", "river", "lake", "ocean", "climate", "sky", "flag", "piano",
        "music", "exclusion", "volume", "sign", "poi", "region", "placement")
NOT_WORDS = ("widget", "material", "niagara", "anim", "texture", "expression", "player", "session", "account", "socialuser", "login",
             "flagstone", "examine", "determine", "assign", "design", "signific", "undermine", "signal", "render", "factory")
KINDS_OF_CLASS = ("Class", "ScriptStruct", "Enum", "Function", "Package", "DelegateFunction", "BlueprintGeneratedClass",
                  "WidgetBlueprintGeneratedClass", "SparseDelegateFunction")
PARTS_OF_ACTOR = ("spline", "boxcomponent", "spherecomponent", "capsulecomponent", "brushcomponent")
PRIVATE = ("player", "account", "user", "token", "session", "owner", "email", "password", "ticket", "login", "character")
NUMBERS = {"DoubleProperty": "<d", "FloatProperty": "<f", "IntProperty": "<i", "UInt32Property": "<I", "Int64Property": "<q",
           "UInt64Property": "<Q", "Int16Property": "<h", "UInt16Property": "<H", "ByteProperty": "<B", "EnumProperty": "<B",
           "Int8Property": "<b"}
DEEP, LONG, MOST_VALUES, MOST_ROWS, MOST_BYTES = 6, 3000, 20000, 5000, 8 << 20


def ours(text: str, words) -> bool:
    low = text.lower()
    return any(w in low for w in words) and not any(w in low for w in NOT_WORDS)


# --- small pieces, the same as in foliage_peek.py and poi_peek.py (those lie outside Git) -------------------------------------
def sound_transform(raw: bytes | None) -> tuple | None:
    if not raw or len(raw) < 0x60:
        return None
    q, t, s = struct.unpack_from("<4d", raw), struct.unpack_from("<3d", raw, 0x20), struct.unpack_from("<3d", raw, 0x40)
    if not all(map(math.isfinite, q + t + s)) or not math.isclose(sum(c * c for c in q), 1.0, abs_tol=1e-3):
        return None
    if any(abs(c) > 1e8 for c in t) or not all(1e-4 < abs(c) < 1e4 for c in s):
        return None
    return q, t, s


def world(place: tuple, v) -> list:
    """The point v of a thing that stands at `place`."""
    (x, y, z, w), t, s = place
    v = (v[0] * s[0], v[1] * s[1], v[2] * s[2])
    a, b, c = 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])
    return [round(v[0] + w * a + y * c - z * b + t[0], 1), round(v[1] + w * b + z * a - x * c + t[1], 1),
            round(v[2] + w * c + x * b - y * a + t[2], 1)]


def spot(place: tuple | None) -> list | None:
    """[x, y, z, yaw], as in data/poi_places.json."""
    if place is None:
        return None
    (x, y, z, w), t, _ = place
    return [round(c, 1) for c in t] + [round(math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))), 1)]


class Safe:
    """The game's memory, with a limit on every read: a wrong pointer or a wild count gives None."""

    def __init__(self, p) -> None:
        self.p, self.base = p, p.base

    def read(self, at: int | None, n: int) -> bytes | None:
        if not at or at < 0x10000 or at >= 1 << 47 or not 0 < n <= MOST_BYTES:
            return None
        return self.p.read(at, n)

    def q(self, at: int | None) -> int | None:
        raw = self.read(at, 8)
        return struct.unpack("<Q", raw)[0] if raw else None


class Heads:
    """Every live object: address -> (class, name index, name number, outer). Read in blocks of 64 KB."""

    def __init__(self, p: Safe, names) -> None:
        self.p, self.names, self.rows, self._class = p, names, {}, {}
        raw = p.read(p.base + GOBJECTS, 0x20)
        chunks, _, _, count, _, nchunks = struct.unpack("<QQiiii", raw) if raw else (0,) * 6
        if not (0 < count < 1 << 24 and 0 < nchunks < 1 << 12):
            raise SystemExit("the object table does not look as it should: another build of the game?")
        self.count, blocks = count, {}
        for n in range((count + PER_CHUNK - 1) // PER_CHUNK):
            block = p.read(p.q(chunks + 8 * n), min(PER_CHUNK, count - n * PER_CHUNK) * ITEM) or b""
            for i in range(len(block) // ITEM):
                at = struct.unpack_from("<Q", block, i * ITEM)[0]
                if at > 0x10000 and at % 8 == 0:
                    blocks.setdefault(at >> 16, []).append(at)
        for b, members in blocks.items():
            page = p.read(b << 16, 0x10000) if len(members) > 2 else None
            for at in members:
                off = at & 0xFFFF
                head = page[off:off + HEAD] if page and off + HEAD <= 0x10000 else p.read(at, HEAD)
                if head and len(head) == HEAD:
                    self.rows[at] = struct.unpack("<QIIQIIQ", head)[3:]

    def name(self, at: int) -> str:
        row = self.rows.get(at)
        return self.names.name(row[1], row[2]) if row else ""

    def class_name(self, at: int) -> str:
        cls = self.rows[at][0] if at in self.rows else 0
        if cls not in self._class:
            self._class[cls] = self.name(cls)
        return self._class[cls]

    def package(self, at: int) -> str:
        for _ in range(32):
            row = self.rows.get(at)
            if not row or not row[3]:
                break
            at = row[3]
        return self.name(at)

    def live(self):
        """Every object that is no class, no function and no pattern of a class."""
        for at in self.rows:
            if self.class_name(at) not in KINDS_OF_CLASS and not self.name(at).startswith("Default__"):
                yield at


# --- members by the game's own class descriptions ----------------------------------------------------------------------------
class Members:
    def __init__(self, p: Safe, heads: Heads) -> None:
        self.p, self.heads, self._fields, self._kinds, self.left = p, heads, {}, {}, 0
        self.types = {}
        for at in heads.rows:
            if heads.class_name(at) in ("Class", "ScriptStruct"):
                self.types.setdefault(heads.name(at), at)
        self.found = {f"{c}.{m}": next((f[2] for f in self.fields(self.types.get(c)) if f[0] == m), None) for c, m, _ in CHECKS}
        self.good = all(self.found[f"{c}.{m}"] == off for c, m, off in CHECKS)

    def _kind(self, field_class: int) -> str:
        if field_class not in self._kinds:
            raw = self.p.read(field_class, 8)
            self._kinds[field_class] = self.heads.names.name(*struct.unpack("<II", raw)) if raw else ""
        return self._kinds[field_class]

    def _field(self, at: int) -> tuple | None:
        """(name, kind, offset, size, how many, own address, next)."""
        raw = self.p.read(at, P_END)
        if not raw:
            return None
        cls, nxt = struct.unpack_from("<Q", raw, F_CLASS)[0], struct.unpack_from("<Q", raw, F_NEXT)[0]
        dim, size = struct.unpack_from("<2i", raw, P_DIM)
        offset = struct.unpack_from("<i", raw, P_OFFSET)[0]
        if not (0 < dim < 4096 and 0 < size < 1 << 20 and 0 <= offset < 1 << 20):
            return None
        return self.heads.names.name(*struct.unpack_from("<II", raw, F_NAME)), self._kind(cls), offset, size, dim, at, nxt

    def fields(self, struct_at: int | None) -> list:
        """Every member of a class or struct, its parents' first."""
        if struct_at not in self.heads.rows:
            return []
        if struct_at not in self._fields:
            self._fields[struct_at] = []                 # a ring of parents ends here
            out, at, seen = [], self.p.q(struct_at + PROPERTIES), set()
            while at and at not in seen and len(seen) < 4096:
                seen.add(at)
                one = self._field(at)
                if one is None:
                    break
                out.append(one[:6])
                at = one[6]
            self._fields[struct_at] = self.fields(self.p.q(struct_at + SUPER)) + out
        return self._fields[struct_at]

    def _own(self, prop: int):
        raw = self.p.read(prop + P_END, 0x20) or b""
        return [struct.unpack_from("<Q", raw, i)[0] for i in range(0, len(raw) - 7, 8)]

    def _struct_of(self, prop: int) -> int | None:
        return next((v for v in self._own(prop) if v in self.heads.rows and self.heads.class_name(v) == "ScriptStruct"), None)

    def _inner(self, prop: int) -> tuple | None:
        """The member that describes one entry of a list: it names the list's member as its owner."""
        for v in self._own(prop):
            owner = self.p.q(v + F_OWNER)
            if owner is not None and owner & ~1 == prop:
                return self._field(v)
        return None

    def value(self, field: tuple, raw: bytes, base: int, deep: int = 0):
        """The value of one member; None when it cannot be told. `raw` holds the object or struct from its start."""
        name, kind, offset, size, dim, prop = field[:6]
        if dim > 1:
            return [self.value((name, kind, offset + i * size, size, 1, prop), raw, base, deep) for i in range(min(dim, 64))]
        if self.left <= 0 or deep > DEEP or offset + size > len(raw) or any(w in name.lower() for w in PRIVATE):
            return None
        self.left -= 1
        if kind in NUMBERS:
            v = struct.unpack_from(NUMBERS[kind], raw, offset)[0]
            return v if not isinstance(v, float) else round(v, 4) if math.isfinite(v) else None
        if kind == "BoolProperty":
            own = self.p.read(prop + P_END, 4)           # size, byte, mask of the byte, mask of the field
            return bool(raw[offset + own[1]] & own[3]) if own and own[3] and offset + own[1] < len(raw) else None
        if kind == "NameProperty":
            return self.heads.names.name(*struct.unpack_from("<II", raw, offset))
        if kind == "StrProperty":
            data, count = struct.unpack_from("<Qi", raw, offset)
            text = self.p.read(data, 2 * count) if 0 < count < 512 else None
            return text.decode("utf-16le", "replace").rstrip("\0") if text else ""
        if kind in ("ObjectProperty", "ClassProperty"):
            at = struct.unpack_from("<Q", raw, offset)[0]
            return self.heads.name(at) or None
        if kind == "StructProperty":
            return self.members(self._struct_of(prop), raw[offset:offset + size], base + offset, deep + 1)
        if kind == "ArrayProperty":
            data, count, room = struct.unpack_from("<Qii", raw, offset)
            inner = self._inner(prop) if 0 < count <= room else None
            if inner is None:
                return [] if count == 0 else None
            rows, step = min(count, LONG), inner[3]
            block = self.p.read(data, rows * step)
            if block is None:
                return None
            out = [self.value((name, inner[1], 0, step, 1, inner[5]), block[i * step:(i + 1) * step], data + i * step, deep + 1)
                   for i in range(rows)]
            return out + [f"... {count - rows} more"] if count > rows else out
        return None

    def members(self, struct_at: int | None, raw: bytes, base: int, deep: int = 0):
        """{name: value}; a struct of two to four numbers (a point, a turn, a colour) as a list."""
        out = {}
        for field in self.fields(struct_at):
            v = self.value(field, raw, base, deep)
            if v is not None and v != [] and v != "":
                out[field[0]] = v
        plain = [v for v in out.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if deep and 2 <= len(out) <= 4 and len(plain) == len(out) == len(self.fields(struct_at)):
            return plain
        return out or None

    def of(self, at: int) -> dict:
        """What an object holds, without what every actor and component of the engine holds."""
        if not self.good:
            return {}
        cls = self.heads.rows[at][0]
        common = {f[5] for c in ("Object", "Actor", "ActorComponent", "SceneComponent", "PrimitiveComponent")
                  for f in self.fields(self.types.get(c))}
        mine = [f for f in self.fields(cls) if f[5] not in common]
        if not mine:
            return {}
        raw = self.p.read(at, max(f[2] + f[3] * f[4] for f in mine)) or b""
        self.left, out = MOST_VALUES, {}
        for f in mine:
            v = self.value(f, raw, at)
            if v is not None and v != [] and v != "" and v != "None":
                out[f[0]] = v
        return out


def points_of(value, place: tuple | None) -> list:
    """The first list of a spline's points in what a component holds, in the world."""
    if isinstance(value, dict):
        for key in sorted(value, key=lambda k: (k != "SplineCurves", k != "Position", k != "Points", k)):
            got = points_of(value[key], place)
            if got:
                return got
        return []
    if not isinstance(value, list) or not value or not isinstance(value[0], dict):
        return []
    rows = [v.get("OutVal") for v in value if isinstance(v, dict)]
    rows = [v for v in rows if isinstance(v, list) and len(v) == 3]
    return [world(place, v) for v in rows] if place else []


# --- the parts ---------------------------------------------------------------------------------------------------------------
def placed_levels(p: Safe, heads: Heads, say=print) -> list:
    """Every placed level: {"what", "package", "at"}."""
    out, seen = [], set()
    for at in list(heads.live()):
        if heads.class_name(at) != "AltaWorldSubsystem":
            continue
        manager = p.q(at + SUBSYSTEM_MANAGER)
        raw = p.read(manager + PLACED, 12) if manager else None
        data, count = struct.unpack("<Qi", raw) if raw else (0, 0)
        rows = p.read(data, 8 * count) if 0 < count < 100_000 else None
        say(f"  {count} placed levels")
        for level in struct.unpack(f"<{count}Q", rows) if rows else ():
            manifest, place = p.q(level + MANIFEST), sound_transform(p.read(level + PLACE, 0x60))
            package = heads.package(manifest) if manifest in heads.rows else ""
            if not package or place is None:
                continue
            row = {"what": package.split("/")[-2] if package.count("/") > 1 else package, "package": package, "at": spot(place)}
            if (package, *row["at"]) not in seen:
                seen.add((package, *row["at"]))
                out.append(row)
    return out


def camera(p: Safe, heads: Heads) -> list | None:
    for at in heads.live():
        if heads.class_name(at) == "AltaGamePlayerCameraManager":
            raw = p.read(at + CAMERA, 24)
            v = struct.unpack("<3d", raw) if raw else (0.0,) * 3
            if all(map(math.isfinite, v)) and any(abs(c) > 1 for c in v) and all(abs(c) < 1e8 for c in v):
                return [round(c, 1) for c in v]
    return None


class Reading:
    def __init__(self, p, names, say=print, more=()) -> None:
        self.p, self.say = Safe(p), say
        self.heads = Heads(self.p, names)
        say(f"{self.heads.count} objects in the table, {len(self.heads.rows)} read")
        self.members = Members(self.p, self.heads)
        say("members by the game's own descriptions: " + ("the four known offsets are right" if self.members.good else
            f"NOT USED, the known offsets come out as {self.members.found}"))
        self.words = {k: v for k, v in PARTS.items()}
        if more:
            self.words["asked"] = (tuple(w.strip().lower() for w in more if w.strip()), ())
        self.ctw, self.votes = CTW_TRY[0], ""
        self.parts = {k: [] for k in ("places", *self.words)}
        self.classes: dict[str, int] = {}

    def place(self, component: int | None) -> tuple | None:
        return sound_transform(self.p.read(component + self.ctw, 0x60)) if component in self.heads.rows else None

    def _add(self, part: str, row: dict) -> None:
        if len(self.parts[part]) < MOST_ROWS:
            self.parts[part].append(row)

    def _meshes(self) -> None:
        """Things known by their mesh: single ones and instances."""
        h, found = self.heads, []
        for at in h.live():
            if "StaticMeshComponent" in h.class_name(at):
                mesh = self.p.q(at + MESH)
                if mesh in h.rows and h.class_name(mesh) == "StaticMesh":
                    found.append((at, mesh, "Instanced" in h.class_name(at)))
        some = found[:4000]
        votes = {off: sum(1 for at, *_ in some if sound_transform(self.p.read(at + off, 0x60))) for off in CTW_TRY}
        self.ctw = max(CTW_TRY, key=lambda off: votes[off])
        self.votes = f"+0x{self.ctw:X}: {votes[self.ctw]} of {len(some)} sound"
        self.say(f"  {len(found)} mesh components; their places at {self.votes}")
        for at, mesh, many in found:
            name = h.name(mesh)
            parts = [k for k, (_, words) in self.words.items() if words and ours(name, words)]
            place = self.place(at) if parts else None
            if place is None:
                continue
            spots = [spot(place)]
            if many:
                raw = self.p.read(at + INSTANCES, 16)
                data, count, room = struct.unpack("<Qii", raw) if raw else (0, 0, 0)
                raw = self.p.read(data, count * MATRIX) if 0 < count <= room else None
                rows = [struct.unpack_from("<3d", raw, i * MATRIX + 0x60) for i in range(count)] if raw else []
                spots = [world(place, v) for v in rows if all(map(math.isfinite, v)) and all(abs(c) < 1e8 for c in v)]
            for part in parts:
                for one in spots:
                    self._add(part, {"what": name, "class": h.class_name(at), "in": h.package(at), "at": one, "by": "mesh"})

    def _objects(self) -> None:
        """Things known by their class, with what they hold; and the splines and shapes that belong to them."""
        h, chosen = self.heads, {}
        for at in h.live():
            cls = h.class_name(at)
            if ours(cls, WIDE):
                self.classes[cls] = self.classes.get(cls, 0) + 1
            for part, (words, _) in self.words.items():
                if ours(cls, words):
                    chosen.setdefault(at, part)
        for at in h.live():
            outer = h.rows[at][3]
            if at not in chosen and outer in chosen and any(w in h.class_name(at).lower() for w in PARTS_OF_ACTOR):
                chosen[at] = chosen[outer]
        actor = self.members.types.get("Actor")
        for at, part in chosen.items():
            cls, held = h.class_name(at), {}
            if len(self.parts[part]) >= MOST_ROWS:
                continue
            try:
                held = self.members.of(at)
            except (struct.error, IndexError, RecursionError):
                pass                                     # a member that is not what it seemed: the place still counts
            is_actor = self._is(h.rows[at][0], actor)
            place = self.place(self.p.q(at + ROOT_COMPONENT)) if is_actor else self.place(at) if "Component" in cls else None
            row = {"what": h.name(at), "class": cls, "in": h.package(at), "at": spot(place), "by": "class"}
            line = points_of(held, place) if "spline" in cls.lower() else []
            if line:
                row["points"] = line
            if held:
                row["fields"] = held
            self._add(part, row)

    def _is(self, cls: int, wanted: int | None) -> bool:
        if not self.members.good:                        # no parents known: an actor lies in a level
            return False
        for _ in range(64):
            if cls == wanted or cls not in self.heads.rows:
                return cls == wanted
            cls = self.p.q(cls + SUPER)
        return False

    def run(self) -> dict:
        self.parts["places"] = placed_levels(self.p, self.heads, self.say)
        for step in (self._meshes, self._objects):
            try:
                step()
            except (struct.error, MemoryError) as ex:    # one part that fails does not take the others with it
                self.say(f"  {step.__name__[1:]} not read to the end: {type(ex).__name__}: {ex}")
        return self.parts


# --- the file ----------------------------------------------------------------------------------------------------------------
def key(row: dict) -> str:
    at = row.get("at")
    where = [round(c / 10) for c in at[:3]] if at else row.get("what")
    return json.dumps([re.sub(r"_\d+$", "", row.get("what", "")), row.get("class"), row.get("package"), where])


def merge(old: dict, reading: Reading, seed: int, when: str) -> dict:
    """The old file with the new reading. The same thing at the same spot stays once, as it was read last."""
    if not isinstance(old, dict) or old.get("seed") != seed or old.get("version") != 1:
        old = {}
    out = {"version": 1, "seed": seed, "about": "Written by alta-local-server/tools/read_places.py from the running game; its text says "
           "how each part was read. Units of the world; at = [x, y, z, yaw]. 'fields' are unsure. Game data: never into Git.",
           "readings": list(old.get("readings", ())), "classes": dict(old.get("classes", {})), "parts": {}}
    out["readings"].append({"when": when, "at": camera(reading.p, reading.heads), "places_of_components": reading.votes,
                            "members_checked": reading.members.good, "offsets": reading.members.found})
    for name, count in reading.classes.items():
        out["classes"][name] = max(count, out["classes"].get(name, 0))
    before = old.get("parts", {})
    for part in {**before, **reading.parts}:
        rows = {key(r): r for r in before.get(part, {}).get("rows", ())}
        rows.update((key(r), r) for r in reading.parts.get(part, ()))
        out["parts"][part] = {"sure": SURE.get(part, SURE[""]), "rows": list(rows.values())}
    return out


SURE = {"places": "sure: read as the 416 places were",
        "": "rows by mesh: the reading is sure, that the mesh is this thing is a guess by its name. Rows by class: UNSURE",
        "zones": "UNSURE; and the danger is what our own server told the game", "asked": "UNSURE"}


def write(out: Path, made: dict) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    spare = out.with_suffix(".json.new")
    spare.write_text(json.dumps(made, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    os.replace(spare, out)


def run(p, names, out: Path, seed: int, dry: bool = False, more=(), say=print) -> int:
    """0: written (or --dry). 3: nothing found, the file is left alone."""
    reading = Reading(p, names, say, more)
    parts = reading.run()
    for part, rows in parts.items():
        lines = sum(1 for r in rows if r.get("points"))
        say(f"  {part:10s} {len(rows):5d}" + (f", {lines} with points" if lines else "") + ("" if rows else "   NOT FOUND here"))
    say("classes that sound like it: " + ", ".join(f"{k} {n}" for k, n in sorted(reading.classes.items(), key=lambda kv: -kv[1])[:40]))
    if not any(parts.values()):
        say("Nothing found: the file is left alone. Is the player in the world?")
        return 3
    try:
        old = json.loads(out.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    made = merge(old, reading, seed, time.strftime("%Y-%m-%d %H:%M:%S"))
    if dry:
        say("--dry: nothing written")
    else:
        write(out, made)
        say(f"written {out}")
    return 0


def main(argv: list) -> int:
    def option(name, default=""):
        return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default
    try:
        seed = int(option("--seed") or os.environ.get("ALTA_WORLD_SEED") or "622")
    except ValueError:
        print("--seed wants a number")
        return 2
    sys.path.insert(0, str(PEEK))
    import action_map_peek as M                          # Proc opens the game for reading only; Names is the name table
    game = M.Proc(M.find_pid())                          # "game is not running" when it is not
    return run(game, M.Names(game), Path(option("--out", str(OUT))), seed, "--dry" in argv,
               [w for w in option("--more").split(",") if w])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
