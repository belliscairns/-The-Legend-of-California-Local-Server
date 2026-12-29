"""The one-time reader of places (tools/read_places.py) on made-up memory: no game, no real files. It says nothing about the offsets in the real
game. Standalone: `python tests/test_read_places.py [part of a name]`."""
import importlib.util
import json
import math
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_spec = importlib.util.spec_from_file_location("read_places", ROOT / "tools" / "read_places.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)


class Names:
    def __init__(self):
        self.texts = ["None"]

    def add(self, text):
        if text not in self.texts:
            self.texts.append(text)
        return self.texts.index(text)

    def name(self, idx, number=0):
        return (self.texts[idx] if idx < len(self.texts) else "?") + (f"_{number - 1}" if number else "")


def transform(yaw, x, y, z, scale=1.0):
    half = math.radians(yaw) / 2
    return struct.pack("<12d", 0, 0, math.sin(half), math.cos(half), x, y, z, 0, scale, scale, scale, 0)


class Game:
    """A small made-up game: only `read` and `base`, as Proc has them. Every read is noted, and nothing can be written."""
    base = 0x140000000

    def __init__(self, shift=0):
        self.parts, self.names, self.objects, self.next, self.reads = {}, Names(), [], 0x1000000, 0
        self.shift, self.types, self.kinds = shift, {}, {}
        for name in ("Class", "ScriptStruct", "Package", "Level"):
            self.types[name] = self.room(0x60)
        for name in ("Class", "ScriptStruct", "Package", "Level"):
            self.object("Class", name, at=self.types[name], body=bytearray(0x60))

    def read(self, at, n):
        self.reads += 1
        for start, raw in self.parts.items():
            if start <= at and at + n <= start + len(raw):
                return bytes(raw[at - start:at - start + n])
        return None

    def room(self, size):
        at = self.next
        self.next += (size + 0x1F) & ~0xF
        return at

    def put(self, raw):
        at = self.room(len(raw))
        self.parts[at] = raw
        return at

    def object(self, cls, name, outer=0, size=0x60, number=0, at=None, body=None):
        body = bytearray(size) if body is None else body
        at = at or self.room(len(body))
        struct.pack_into("<QIIQIIQ", body, 0, 1, 0, 0, self.types[cls], self.names.add(name), number, outer)
        self.parts[at] = body
        self.objects.append(at)
        return at

    def field(self, name, kind, offset, size, owner, dim=1, own=b""):
        if kind not in self.kinds:
            self.kinds[kind] = self.put(bytearray(struct.pack("<II", self.names.add(kind), 0)))
        raw = bytearray(R.P_END + 0x20)
        struct.pack_into("<QQQII", raw, R.F_CLASS, self.kinds[kind], owner, 0, self.names.add(name), 0)
        struct.pack_into("<2i", raw, R.P_DIM, dim, size)
        struct.pack_into("<i", raw, R.P_OFFSET, offset)
        raw[R.P_END:R.P_END + len(own)] = own
        return self.put(raw)

    def type(self, name, fields, parent=None, meta="Class"):
        """fields: (name, kind, offset, size[, struct or (inner name, kind, size[, struct])])"""
        at = self.types[name] = self.object(meta, name)
        last = 0
        for f in fields:
            own = b""
            if f[1] == "StructProperty":
                own = struct.pack("<Q", self.types[f[4]])
            elif f[1] == "BoolProperty":
                own = bytes((1, 0, f[4], f[4]))
            prop = self.field(*f[:2], f[2] + self.shift, f[3], at | 1, own=own)
            if f[1] == "ArrayProperty":
                kind, size = f[4][:2]
                inner = self.field(f[0], kind, 0, size, prop, own=struct.pack("<Q", self.types[f[4][2]]) if len(f[4]) > 2 else b"")
                struct.pack_into("<QQ", self.parts[prop], R.P_END, 2, inner)                 # flags first, then the inner member
            struct.pack_into("<Q", self.parts[last] if last else self.parts[at], R.F_NEXT if last else R.PROPERTIES, prop)
            last = prop
        struct.pack_into("<Q", self.parts[at], R.SUPER, self.types.get(parent, 0))
        return at

    def done(self):
        table = b"".join(struct.pack("<QQQ", at, 0, 0) for at in self.objects)
        chunk = self.put(bytearray(struct.pack("<Q", self.put(bytearray(table)))))
        self.parts[self.base + R.GOBJECTS] = struct.pack("<QQiiii", chunk, 0, 0, len(self.objects), 0, 1)
        return self


def made(shift=0):
    g = Game(shift)
    # types
    g.type("Vector", [("X", "DoubleProperty", 0, 8), ("Y", "DoubleProperty", 8, 8), ("Z", "DoubleProperty", 16, 8)], meta="ScriptStruct")
    g.type("Point", [("InVal", "FloatProperty", 0, 4), ("OutVal", "StructProperty", 8, 24, "Vector")], meta="ScriptStruct")
    g.type("Curve", [("Points", "ArrayProperty", 0, 16, ("StructProperty", 0x20, "Point"))], meta="ScriptStruct")
    g.type("Curves", [("Position", "StructProperty", 0, 16, "Curve")], meta="ScriptStruct")
    g.shift, shift = 0, g.shift
    g.type("Object", [])
    g.shift = shift
    g.type("Actor", [("RootComponent", "ObjectProperty", 0x1B8, 8)], "Object")
    g.type("SceneComponent", [("RelativeLocation", "StructProperty", 0x140, 24, "Vector")], "Object")
    g.type("StaticMeshComponent", [("StaticMesh", "ObjectProperty", 0x5A8, 8)], "SceneComponent")
    g.type("InstancedStaticMeshComponent", [("PerInstanceSMData", "ArrayProperty", 0x648, 16, ("IntProperty", 4))], "StaticMeshComponent")
    g.type("SplineComponent", [("SplineCurves", "StructProperty", 0x300, 16, "Curves")], "SceneComponent")
    g.type("AltaRoadSplineActor", [("Width", "FloatProperty", 0x300, 4), ("bPaved", "BoolProperty", 0x304, 1, 4),
                                   ("PlayerName", "StrProperty", 0x308, 16)], "Actor")
    g.type("AltaExclusionVolume", [("Label", "NameProperty", 0x300, 8)], "Actor")
    g.type("AltaClimateRegions", [("Names", "ArrayProperty", 0x40, 16, ("NameProperty", 8))], "Object")
    for name in ("StaticMesh", "AltaWorldSubsystem", "AltaGamePlayerCameraManager", "WaterWidget", "Manifest"):
        g.type(name, [], "Object")
    level = g.object("Level", "PersistentLevel", g.object("Package", "/Game/World"))

    def actor(cls, name, place, component="SceneComponent"):
        at = g.object(cls, name, level, 0x340, 3)
        root = g.object(component, "Root", at, 0x700)
        g.parts[root][0x1E0:0x240] = place
        struct.pack_into("<Q", g.parts[at], 0x1B8, root)
        return at, root

    # a road: the actor, and its spline of three points
    road, _ = actor("AltaRoadSplineActor", "Road", transform(0, 0, 0, 0))
    struct.pack_into("<fB", g.parts[road], 0x300, 450.0, 4)
    struct.pack_into("<Qii", g.parts[road], 0x308, g.put(bytearray("Test Rider\0".encode("utf-16le"))), 11, 11)
    spline = g.object("SplineComponent", "Spline", road, 0x700)
    g.parts[spline][0x1E0:0x240] = transform(90, 1000, 2000, 30)
    rows = b"".join(struct.pack("<fi3d", i, 0, *v) for i, v in enumerate(((0, 0, 0), (100, 0, 0), (100, 50, 5))))
    struct.pack_into("<Qii", g.parts[spline], 0x300, g.put(bytearray(rows)), 3, 4)
    # an exclusion zone, a sky table, a thing whose name only sounds like water
    zone, _ = actor("AltaExclusionVolume", "Zone", transform(0, 5, 6, 7))
    struct.pack_into("<II", g.parts[zone], 0x300, g.names.add("KeepOut"), 0)
    sky = g.object("AltaClimateRegions", "Climates", 0, 0x60)
    struct.pack_into("<Qii", g.parts[sky], 0x40, g.put(bytearray(struct.pack("<4I", g.names.add("Klamath"), 0, g.names.add("Mojave"), 0))), 2, 2)
    g.object("WaterWidget", "W")
    # meshes: a piano, two flags as instances, a wild count
    def mesh(name, cls="StaticMeshComponent", place=transform(0, 0, 0, 0)):
        at = g.object(cls, cls, level, 0x700)
        struct.pack_into("<Q", g.parts[at], 0x5A8, g.object("StaticMesh", name))
        g.parts[at][0x1E0:0x240] = place
        return at
    mesh("SM_Saloon_Piano_A", place=transform(45, 10, 20, 30))
    many = mesh("SM_Flag_Pole", "InstancedStaticMeshComponent", transform(0, 100, 0, 0, 2.0))
    data = b"".join(struct.pack("<16d", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, 1, 2, 1) for x in (10, 20))
    struct.pack_into("<Qii", g.parts[many], 0x648, g.put(bytearray(data)), 2, 2)
    wild = mesh("SM_Flag_Bad", "InstancedStaticMeshComponent")
    struct.pack_into("<Qii", g.parts[wild], 0x648, 0xDEAD0000, 2_000_000_000, 2_000_000_000)
    mesh("SM_Flagstone_Floor")
    # placed levels: a mine room, a special place, one that is no transform
    levels = []
    for package, place in (("/Game/Alta/Levels/Mines/Room_01/Room_01_Root", transform(0, 1, 2, 3)),
                           ("/Game/Alta/Levels/POISpecial/LevelData/Shipwreck_A/POIS_Root", transform(90, 4, 5, 6)),
                           ("/Game/Alta/Levels/X/Y", bytes(0x60))):
        manifest = g.object("Manifest", "Root", g.object("Package", package))
        levels.append(g.put(bytearray(struct.pack("<4Q", 0, 0, manifest, 0) + place)))
    manager = bytearray(0xB0)
    struct.pack_into("<Qii", manager, R.PLACED, g.put(bytearray(struct.pack("<3Q", *levels))), 3, 3)
    system = g.object("AltaWorldSubsystem", "System", size=0x300)
    struct.pack_into("<Q", g.parts[system], R.SUBSYSTEM_MANAGER, g.put(manager))
    cam = g.object("AltaGamePlayerCameraManager", "Cam", size=0x1600)
    struct.pack_into("<3d", g.parts[cam], R.CAMERA, 10.0, 20.0, 300.0)
    return g.done()


def quiet(*_):
    pass


def test_the_whole_reading():
    g = made()
    before = {k: bytes(v) for k, v in g.parts.items()}
    r = R.Reading(g, g.names, quiet)
    parts = r.run()
    assert r.members.good, r.members.found
    assert [(p["what"], p["at"]) for p in parts["places"]] == [("Room_01", [1, 2, 3, 0]), ("Shipwreck_A", [4, 5, 6, 90])], parts["places"]
    road, line = sorted(parts["roads"], key=lambda x: x["class"])
    assert road["fields"] == {"Width": 450.0, "bPaved": True}, road
    assert line["points"] == [[1000, 2000, 30], [1000, 2100, 30], [950, 2100, 35]], line
    assert parts["exclusion"][0]["at"] == [5, 6, 7, 0] and parts["exclusion"][0]["fields"] == {"Label": "KeepOut"}
    assert parts["sky"][0]["fields"] == {"Names": ["Klamath", "Mojave"]}
    assert [p["at"] for p in parts["pianos"]] == [[10, 20, 30, 45]]
    assert [p["at"] for p in parts["flags"]] == [[120, 2, 4], [140, 2, 4]], parts["flags"]
    assert parts["water"] == [] and "WaterWidget" not in r.classes and r.classes["AltaRoadSplineActor"] == 1
    assert "Test Rider" not in json.dumps(parts), "no name of a person"
    assert before == {k: bytes(v) for k, v in g.parts.items()}


def test_other_offsets_are_not_believed():
    g = made(shift=8)
    r = R.Reading(g, g.names, quiet)
    parts = r.run()
    assert not r.members.good
    assert parts["roads"] and not any("fields" in row or "points" in row for rows in parts.values() for row in rows)
    assert len(parts["places"]) == 2 and len(parts["pianos"]) == 1, "what is known by itself is still read"


def test_the_file():
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "read_places.json"
        g = made()
        assert R.run(g, g.names, out, 622, dry=True, say=quiet) == 0 and not out.exists()
        assert R.run(g, g.names, out, 622, say=quiet) == 0
        first = json.loads(out.read_text(encoding="utf-8"))
        assert first["readings"][0]["at"] == [10, 20, 300] and first["parts"]["places"]["sure"].startswith("sure")
        assert "UNSURE" in first["parts"]["roads"]["sure"]
        assert R.run(g, g.names, out, 622, say=quiet) == 0
        again = json.loads(out.read_text(encoding="utf-8"))
        assert again["parts"] == first["parts"] and len(again["readings"]) == 2, "nothing twice"
        assert R.run(g, g.names, out, 7, say=quiet) == 0
        assert len(json.loads(out.read_text(encoding="utf-8"))["readings"]) == 1, "another world begins anew"
        kept = out.read_bytes()
        empty = Game().done()
        assert R.run(empty, empty.names, out, 7, say=quiet) == 3 and out.read_bytes() == kept


def test_more_words():
    g = made()
    assert R.Reading(g, g.names, quiet, ["manifest"]).run()["asked"][0]["class"] == "Manifest"


def test_broken_memory():
    """Any piece of the memory gone or filled with nonsense: an answer or a plain end, never a fault."""
    import random
    dice = random.Random(5)
    for n in range(250):
        g = made()
        for at in dice.sample([a for a in g.parts if a != g.base + R.GOBJECTS], 6):
            if n % 2:
                del g.parts[at]
            else:
                raw = bytearray(g.parts[at])
                for _ in range(12):
                    raw[dice.randrange(len(raw))] = dice.choice((0, 1, 0x7F, 0xFF, dice.randrange(256)))
                g.parts[at] = raw
        json.dumps(R.Reading(g, g.names, quiet).run())
        assert g.reads < 60_000, g.reads


def test_it_only_reads():
    text = (ROOT / "tools" / "read_places.py").read_text(encoding="utf-8")
    assert not [w for w in ("WriteProcessMemory", "VirtualAlloc", "CreateRemoteThread", "socket", "urllib", "PROCESS_ALL") if w in text]


if __name__ == "__main__":
    from tests import support
    support.run(globals())
