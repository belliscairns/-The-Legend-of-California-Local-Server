"""Makes and checks data/clothing_look.json (worker 13, swarm 12; for ds/world/clothing_look.py): the mesh objects, colour
tags and tile pictures of garments that have NO number in the game's dictionary (data/Alta.adic), each with the announced
number it gets for good.

Read from: data/equipment.json (which mesh object a garment names), the game's file list
(<project>/emulator_out/swarm4/game-side/05/names.txt: the folder of each file) and the names inside each mesh object
(<project>/emulator_out/swarm5/windows/mmo_names.txt: the picture it names). <project> is the first folder above this
file that has those two. From anywhere:
    python tools/make_clothing_look.py [--check]
--check writes nothing and says what would change. A number, once given, is never given to another file: an existing
data/clothing_look.json keeps its numbers, new names get the next free ones. It reads no setting and starts nothing."""
import json
import re
import sys
from pathlib import Path

TREE = Path(__file__).resolve().parents[1]                 # the folder with ds/, data/ and tools/
sys.path.insert(0, str(TREE))
from ds.world import sim  # noqa: E402

LIST, IN_THEM = "emulator_out/swarm4/game-side/05/names.txt", "emulator_out/swarm5/windows/mmo_names.txt"
P = next((folder for folder in TREE.parents if (folder / LIST).is_file() and (folder / IN_THEM).is_file()), None)
if P is None:
    raise SystemExit(f"no folder above {TREE} has {LIST} and {IN_THEM}: the numbers cannot be made or checked without them")
NAMES, INSIDE = P / LIST, P / IN_THEM
OUT = TREE / "data" / "clothing_look.json"
MESH_FIRST, MESH_LAST = 22000, 22019                     # mesh objects and colour tags
PICTURE_FIRST, PICTURE_LAST = 22020, 22049               # tile pictures

sim.load_adic(sim.DEFAULT_ADIC_PATH)
paths: dict[str, list[str]] = {}
for line in NAMES.read_text(encoding="utf-8", errors="replace").splitlines():
    line = line.strip()
    if line.endswith(".uasset") and "Content/" in line:
        stem = line[:-7]
        short = stem.rsplit("/", 1)[1]
        paths.setdefault(short, []).append("/Game/" + stem.split("Content/", 1)[1] + "." + short)

inside: dict[str, list[str]] = {}
now = None
for line in INSIDE.read_text(encoding="utf-8", errors="replace").splitlines():
    if line.startswith("== "):
        now = inside.setdefault(line[3:].split(".uasset")[0].rsplit("/", 1)[1], [])
    elif now is not None and line.strip():
        now.append(line.strip())


def one_path(short: str) -> str:
    found = paths.get(short) or []
    if len(found) != 1:
        raise SystemExit(f"{short}: {len(found)} files of that name in the game's list")
    return found[0]


def in_the_files(path: str) -> str | None:
    """The asset path as the game's file list has it. A name that ends in _<number> is kept in a file's name table
    without that end (the engine splits it off), so "ICO_x_Gunslinger" may stand for the file ICO_x_Gunslinger_14."""
    short = path.rsplit("/", 1)[1]
    if path + "." + short in paths.get(short, ()):
        return path + "." + short
    longer = [full for name, found in paths.items() if re.fullmatch(re.escape(short) + r"_[1-9]\d*", name) for full in found
              if full.startswith(path + "_")]
    return longer[0] if len(longer) == 1 else None


def picture_of(mesh: str) -> str | None:
    """The man's picture a mesh object names: the one whose name has no _F part (the woman's). None when it is not
    exactly one, or when the game's file list has no such file."""
    icons = [n for n in inside.get(mesh, ()) if n.startswith("/Game/") and "/ICO_" in n]
    men = [n for n in icons if not re.search(r"_F(_|$)", n.rsplit("/", 1)[1])]
    return in_the_files(men[0]) if len(men) == 1 else None


items = json.loads((TREE / "data" / "equipment.json").read_text(encoding="utf-8"))["items"]
known = json.loads((TREE / "data" / "clothing_icons.json").read_text(encoding="utf-8"))["icons"]
clothing = {k: v for k, v in sorted(items.items()) if any(t.startswith("Apparel_") for t in v.get("types", ()))}

# 1. the rule for the path is checked against every name that HAS a number: the path must hash to that number
checked = 0
for key, row in clothing.items():
    for field in ("mesh_3p", "mesh_1p"):
        if row.get(field) and row.get(field + "_number") is not None:
            assert sim.name_to_netid(one_path(row[field])) == row[field + "_number"], (key, field)
            checked += 1
    for tag, number in zip(row.get("mesh_tags") or (), row.get("mesh_tag_numbers") or ()):
        assert sim.name_to_netid(one_path(tag)) == number, (key, tag)
        checked += 1
# 2. the rule for the picture is checked against every picture the server sends today
agree = 0
for key, path in known.items():
    assert picture_of(clothing[key]["mesh_3p"]) == path, (key, picture_of(clothing[key]["mesh_3p"]), path)
    assert sim.name_to_netid(path) is not None
    agree += 1

old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"meshes": {}, "pictures": {}}
meshes = {name: dict(row) for name, row in old["meshes"].items()}
pictures = {key: dict(row) for key, row in old["pictures"].items()}


def next_free(taken, first, last):
    number = next(n for n in range(first, last + 1) if n not in taken)
    taken.add(number)
    return number


taken = {row["number"] for row in meshes.values()}
for key, row in clothing.items():
    wanted = [row[f] for f in ("mesh_3p", "mesh_1p") if row.get(f) and row.get(f + "_number") is None]
    wanted += [t for t in row.get("mesh_tags") or () if len(row.get("mesh_tag_numbers") or ()) != len(row.get("mesh_tags") or ())]
    for short in wanted:
        path = one_path(short)
        if sim.name_to_netid(path) is not None:
            raise SystemExit(f"{short} has a number in the dictionary after all: repair data/equipment.json")
        if short not in meshes:
            meshes[short] = {"number": next_free(taken, MESH_FIRST, MESH_LAST), "path": path}
        assert meshes[short]["path"] == path, short
taken = {row["number"] for row in pictures.values() if "number" in row}
none = []
for key, row in clothing.items():
    if key in known or not row.get("mesh_3p"):
        continue
    path = picture_of(row["mesh_3p"])
    if path is None:
        none.append(key)
        continue
    number = sim.name_to_netid(path)
    if key not in pictures:
        pictures[key] = {"path": path} if number is not None else {"number": next_free(taken, PICTURE_FIRST, PICTURE_LAST), "path": path}
    assert pictures[key]["path"] == path, key

out = {"about": ("Garments whose mesh object, colour tag or tile picture has no number in the game's dictionary (data/Alta.adic), "
                 "and the number the server announces for each (22000 to 22049, worker 13 of swarm 12; a number never changes "
                 "its file). meshes: {the name data/equipment.json uses: number, asset path}. pictures: {item key: number, asset "
                 "path}; a row without a number has one in the dictionary and was only missing in data/clothing_icons.json. "
                 "READ 25 December 2026 by tools/make_clothing_look.py, which makes and checks this file: the folder of each file from the "
                 f"game's file list; the picture from the names inside the mesh object, the man's one. MEASURED there: the same "
                 f"rule gives the dictionary's own number for all {checked} mesh objects and tags that have one, and the same "
                 f"picture for all {agree} garments of data/clothing_icons.json."),
       "meshes": dict(sorted(meshes.items(), key=lambda kv: kv[1]["number"])),
       "pictures": dict(sorted(pictures.items(), key=lambda kv: (kv[1].get("number", 0), kv[0])))}
text = json.dumps(out, indent=1) + "\n"
print(f"{checked} paths and {agree} pictures agree with the dictionary; {len(meshes)} meshes and tags, {len(pictures)} pictures; "
      f"no picture found for: {none}")
if "--check" in sys.argv:
    print("same as the file" if OUT.exists() and OUT.read_text(encoding="utf-8") == text else "the file would change")
else:
    OUT.write_text(text, encoding="utf-8")
    print("written:", OUT)
