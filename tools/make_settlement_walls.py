"""Writes data/settlement_walls.bin: the walls that stop a shot in every kind of settlement, from the game's own files (ds/world/true_walls.py).

    python tools/make_settlement_walls.py [the folder with emulator_out/]        reads only; needs the game's files and emulator_out/swarm2/npcs/tools

READ: Alta/Content/Alta/Levels/POI/LevelData/<kind>/*_Collision.uasset, class AltaCompoundCollision: the shapes that the game itself tests
against, round the origin of the place. No field of it is named in the class dump. How it is laid out was worked out from the bytes and
CHECKED by them: every offset lands on its table, every table ends where the next begins, every corner of a hull lies on its planes, and
the last part ends with the file.
  the file    which fields are written, version 2, three lists of 8-byte masks (simple, mixed, complex), then for each mask a compound
  a compound  a tree, materials (40 bytes, the surface at +24), capsules (32), hulls (36: place, turn, where, material), meshes (52: place, turn,
              scale, where, materials), balls (20), then what several of them share: the hulls' planes, the meshes' corners and triangles
INFERRED: "simple" and "mixed" together are what a normal question meets, "mixed" and "complex" what one for the fine shape meets: the same
piece of a house lies in the first and the third at the same place. The projectile's script does not ask for the fine shape. The bits
0x20 0x40 0x80 0x100 of a mask are the four of FAltaCollisionFlags in their order: characters, bodies, PROJECTILES, debris. So a compound without 0x80
is left out here.
THE FILE is a zip archive: reach.txt (how far each kind reaches from its origin), hulls.bin and meshes.bin (each shape once), and for each kind its pieces and which of them reach into each square of CELL units. All
numbers little-endian, see `pack`."""
from __future__ import annotations

import math
import re
import struct
import sys
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "settlement_walls.bin"
NAME = re.compile(r"/Levels/POI[^/]*/LevelData/([^/]+)/[^/]*_Collision\.uasset$")
VERSION, HULL = bytes.fromhex("f5e788fb07b4fe5f"), bytes.fromhex("f3257ca8d4391e6b")
PROJECTILE = 0x80
CELL = 400.0                                             # OURS
HEAD = ("height", "nodes", "node_count", "materials", "material_count", "capsules", "capsule_count", "hulls", "hull_count", "hull_shapes",
        "meshes", "mesh_count", "mesh_shapes", "balls", "ball_count")


def compounds(data: bytes) -> list:
    """[("simple" / "mixed" / "complex", mask, where it begins, how long)] of one file."""
    o = 0
    while not data[o + 1] & 1:                           # which fields are written: two bytes each, the last one says so
        o += 2
    version, = struct.unpack_from("<i", data, o + 2)
    if version != 2:
        raise ValueError(f"version {version}")
    o, kinds = o + 6, []
    for word in ("simple", "mixed", "complex"):
        n, = struct.unpack_from("<i", data, o)
        if not 0 <= n < 64:
            raise ValueError("no list of masks")
        kinds += [(word, mask) for mask in struct.unpack_from("<%dQ" % n, data, o + 4)]
        o += 4 + 8 * n
    o, out = o + 4, []
    for word, mask in kinds:
        size, = struct.unpack_from("<i", data, o)
        o += 4
        if size:
            if data[o:o + 8] != VERSION:
                raise ValueError("no compound")
            out.append((word, mask, o, size))
            o += size
    if o != len(data):
        raise ValueError(f"{len(data) - o} bytes left")
    return out


def _box(points) -> bytes:
    """The lowest and the highest of x, y, z."""
    rows = list(zip(*points))
    return struct.pack("<6f", *map(min, rows), *map(max, rows))


def _hull(data: bytes, a: int) -> bytes:
    """Its box (6 floats) and its planes: 4 floats each, the way out and how far from its middle."""
    if data[a:a + 8] != HULL:
        raise ValueError("no hull")
    corners, _, points, _, _, faces, planes = struct.unpack_from("<7i", data, a + 100)
    out = data[a + planes:a + planes + 16 * faces]
    rows = list(struct.iter_unpack("<4f", out))
    corners = list(struct.iter_unpack("<3f", data[a + points:a + points + 12 * corners]))
    for p in corners:
        beyond = max(n[0] * p[0] + n[1] * p[1] + n[2] * p[2] - n[3] for n in rows)
        if abs(beyond) > 0.05 + 0.002 * max(map(abs, p)):
            raise ValueError(f"a corner {beyond} from the planes")
    return _box(corners) + out


def _mesh(data: bytes, a: int) -> bytes:
    """Its box (6 floats), how many corners and triangles, the corners (3 floats), the triangles (3 numbers)."""
    corners_at, corners, faces_at, faces = struct.unpack_from("<4i", data, a + 64)
    if not 0 <= faces_at - corners_at - 12 * corners < 8:
        raise ValueError("no mesh")
    rows = struct.unpack_from("<%di" % (3 * faces), data, a + faces_at)
    if rows and not 0 <= min(rows) <= max(rows) < corners:
        raise ValueError("a triangle without a corner")
    points = data[a + corners_at:a + corners_at + 12 * corners]
    return _box(struct.iter_unpack("<3f", points)) + struct.pack("<2i", corners, faces) + points + struct.pack("<%di" % len(rows), *rows)


class Shapes:
    """Each shape once, whatever kind it is in."""

    def __init__(self) -> None:
        self.at, self.data = {}, bytearray()

    def add(self, shape: bytes) -> int:
        if shape not in self.at:
            self.at[shape] = len(self.data)
            self.data += struct.pack("<i", len(shape)) + shape
        return self.at[shape]


def turned(q, p) -> tuple:
    """p turned by q (x, y, z, w)."""
    x, y, z, w = q
    a, b, c = 2 * (y * p[2] - z * p[1]), 2 * (z * p[0] - x * p[2]), 2 * (x * p[1] - y * p[0])
    return p[0] + w * a + y * c - z * b, p[1] + w * b + z * a - x * c, p[2] + w * c + x * b - y * a


def _reaches(row, shapes: Shapes | None, balls: bool) -> tuple:
    """(lowest x y z, highest x y z) of one piece in the place."""
    if shapes is None:
        ends, thick = (row[:3], row[:3] if balls else row[3:6]), row[-1]
        return [min(e[n] for e in ends) - thick for n in range(3)], [max(e[n] for e in ends) + thick for n in range(3)]
    low, high = struct.unpack_from("<3f3f", shapes.data, row[-1] + 4)[:3], struct.unpack_from("<3f", shapes.data, row[-1] + 16)
    size = row[7:10] if len(row) > 8 else (1.0, 1.0, 1.0)
    corners = [turned(row[3:7], (x * size[0], y * size[1], z * size[2])) for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])]
    return [row[n] + min(c[n] for c in corners) for n in range(3)], [row[n] + max(c[n] for c in corners) for n in range(3)]


def pack(data: bytes, hulls: Shapes, meshes: Shapes) -> tuple:
    """(the pieces of one kind, how many): four counts and how many squares, then how far from the origin anything reaches; capsules (7 floats: two
    ends, how thick), balls (4 floats), hulls (7 floats: place and turn x y z w; where in hulls.bin), meshes (10 floats: and the scale; where in
    meshes.bin); one byte for the surface of each; the lowest and highest z of each (2 short numbers); the squares (x, y, how many pieces); the
    pieces of each square."""
    rows, faces = ([], [], [], []), ([], [], [], [])
    for word, mask, o, _size in compounds(data):
        if word == "complex" or not mask & PROJECTILE:
            continue
        h = dict(zip(HEAD, struct.unpack_from("<15i", data, o + 36)))
        surface = lambda n: struct.unpack_from("<Q", data, o + h["materials"] + 40 * n + 24)[0] & 0xff
        for n in range(h["capsule_count"]):
            *row, m = struct.unpack_from("<7fi", data, o + h["capsules"] + 32 * n)
            rows[0].append(row), faces[0].append(surface(m))
        for n in range(h["ball_count"]):
            *row, m = struct.unpack_from("<4fi", data, o + h["balls"] + 20 * n)
            rows[1].append(row), faces[1].append(surface(m))
        for n in range(h["hull_count"]):
            *row, where, m = struct.unpack_from("<7f2i", data, o + h["hulls"] + 36 * n)
            rows[2].append((*row, hulls.add(_hull(data, o + where)))), faces[2].append(surface(m))
        for n in range(h["mesh_count"]):
            *row, where, m, _many = struct.unpack_from("<10f3i", data, o + h["meshes"] + 52 * n)
            first, = struct.unpack_from("<H", data, o + m)       # OURS: of a mesh with several surfaces the first
            rows[3].append((*row, meshes.add(_mesh(data, o + where)))), faces[3].append(surface(first))
    heights, squares, far, number = [], {}, 0.0, 0
    for some, shapes, balls in zip(rows, (None, None, hulls, meshes), (False, True, False, False)):
        for row in some:
            low, high = _reaches(row, shapes, balls)
            far = max(far, *(math.hypot(x, y) for x in (low[0], high[0]) for y in (low[1], high[1])))
            heights += [max(-32_768, math.floor(low[2])), min(32_767, math.ceil(high[2]))]
            for i in range(math.floor(low[0] / CELL), math.floor(high[0] / CELL) + 1):
                for j in range(math.floor(low[1] / CELL), math.floor(high[1] / CELL) + 1):
                    squares.setdefault((i, j), []).append(number)
            number += 1
    out = [struct.pack("<5if", *map(len, rows), len(squares), far)]
    out += [struct.pack(form, *row) for form, some in zip(("<7f", "<4f", "<7fi", "<10fi"), rows) for row in some]
    out += [bytes(b for f in faces for b in f), struct.pack("<%dh" % len(heights), *heights)]
    out += [struct.pack("<2hi", *at, len(squares[at])) for at in sorted(squares)]
    out += [struct.pack("<%dH" % len(squares[at]), *squares[at]) for at in sorted(squares)]
    return b"".join(out), [len(r) for r in rows]


def assets(root: Path):
    """(kind, bytes) of every settlement in the game's files."""
    sys.path.insert(0, str(root / "emulator_out" / "swarm2" / "npcs" / "tools"))
    import script_asset
    c = script_asset.container()
    for f in sorted(c.files):
        found = NAME.search(f)
        if found:
            for export in script_asset.Package(c.read(c.files[f])).exports:
                yield found[1], export["data"]


def write(rows, out: Path) -> dict:
    hulls, meshes, kinds, many = Shapes(), Shapes(), {}, {}
    for kind, data in rows:
        try:
            kinds[kind], many[kind] = pack(data, hulls, meshes)
        except (ValueError, struct.error) as ex:
            print(f"  {kind}: left out: {ex}")
    reach = "".join(f"{kind} {math.ceil(struct.unpack_from('<f', data, 20)[0])}\n" for kind, data in sorted(kinds.items())).encode()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in (("reach.txt", reach), ("hulls.bin", bytes(hulls.data)), ("meshes.bin", bytes(meshes.data)), *sorted(kinds.items())):
            z.writestr(zipfile.ZipInfo(name, (2026, 12, 27, 0, 0, 0)), data, zipfile.ZIP_DEFLATED, 9)
    return many


if __name__ == "__main__":
    if len(sys.argv) > 2 or "-h" in sys.argv or "--help" in sys.argv:
        raise SystemExit(__doc__)
    made = write(assets(Path(sys.argv[1]) if len(sys.argv) == 2 else OUT.parents[2]), OUT)
    print(f"written: {OUT}, {len(made)} kinds, {sum(map(sum, made.values()))} pieces, {OUT.stat().st_size / 1e6:.1f} MB; the most in one: "
          f"{max((sum(n), k) for k, n in made.items())}")
