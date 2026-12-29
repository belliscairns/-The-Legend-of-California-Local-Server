"""What was harvested, felled or broken goes from the picture, and comes back when it has grown back.

    ALTA_PLANT_GONE=seedling,pick,tree,rock   (words; 1 = seedling; nothing without it, and nothing without data/plant_grids.json)

Until this the server took a harvested plant out of its own list only: the Wood came, the plant stayed drawn (the player's report,
25 December). The game draws plants, trees and rocks in small groups, a grid for each kind in each square of 32 m, and it has a
list of true/false for each grid: which of them stand. READ 148c72410 and 148c707f0: a thing of the server's can carry a new
list for one grid in the third part of its record (bucket 2, TerrainSpawnInstancing). The game then takes the list as it is,
only notes when the two checksums are not its own, and keeps it for a grid that is not loaded yet.

Which grid a plant stands in, and which number it has there, only the running game knows: emulator_out/swarm12/seedling_hide/
read_grids.py reads it once and writes data/plant_grids.json (game data, never into Git). A plant that is not in it stays drawn.

One thing for each grid that lacks something. It holds the whole list, so a second harvest in the same grid changes the same
thing, and when everything stands again it says so and stays. It stands still and is quiet (producer.Entity.quiet): the game
confirms it once, then it takes no room. What is gone is asked of gathering.py's sites, the one place that knows it: so it is
right after a leave and a join, and after a new start of the server.

The save holds no row number of the file: a site has the plant's kind and place (foliage.Thing.id, Site.at), and the grid is looked up by
the place. The row numbers live in PlantGone.made only, and go over to the new rows when the file is read anew (_read_anew).

ROWS THE TOOL READ WRONG (28 December 2026, the owner's notes 68 and 69: a felled sugar pine and a broken rock stayed drawn, the logs and the
stone came). MEASURED in his data/plant_grids.json, 44,326 grids with 70,155 places (74 of them without a number):
- 2,529 places in 2,142 grids lie on the corner line of their grid's square: the tool read x or y as zero. Of the 1,873 of them in land that was
  read, not one is where the game draws a plant of that mesh (data/foliage_places.json, the other tool's reading of the same plants). The pine's
  grid said (-224000, -167711, 1536): y and z are the pine's, x is the bare corner; the pine is drawn at -222966. Such a place is no place
  (not_read): nothing is looked up by it, and foliage.with_grids makes no thing of it.
- other rows hold a place inside the square that is no plant's: the rock's grid said (-223262, -170688, 59), the rock is drawn at
  (-222196, -170078, 1642). 10,988 of the 59,948 drawn trees, rocks and plants have no place of their mesh within SAME.
What the server does about it (lone, OURS): a grid of ONE plant whose place no drawn plant of its mesh has, and ONE drawn plant of that mesh in
the grid's square that no grid has, are the same plant, when no other grid of that mesh in the square lacks a plant too and all of that
square was read (elsewhere "no plant is drawn there" is not known). That finds 2,575 of
them, the pine and the rock among them; 8,398 are left without a grid (the aspen of note 68 too: its grid of two has only zeros, and which
of the two it is nobody knows). MEASURED on the 315 of these grids whose y and z are those of exactly one drawn plant (x read as zero):
all 315 are that plant. It cannot be right every time: 8 of 100 plants stand a little outside their grid's square (MEASURED: up to 0.22
of a square), so a wrong pair would hide the neighbour of the same mesh. A new reading by the tool (tools/read_land.py reads known land
again where a plant has no grid) is the real repair."""
from __future__ import annotations

import json
import logging
import math
from pathlib import Path

from .. import switches
from . import timber

log = logging.getLogger("ds.plants")

SWITCH = "ALTA_PLANT_GONE"
WORDS = ("seedling", "pick", "tree", "rock")
FILE = Path(__file__).resolve().parents[2] / "data" / "plant_grids.json"
NUMBERS = range(10800, 11056)                            # the things' entities, one for each grid that lacks something
SAME = 6.0                                               # OURS: units between the two files' places for the same plant
SQUARE, SHIFT = 3200.0, 816000.0                         # MEASURED (the tool, read_grids.py): a grid's first two numbers are its square:
#                                                          (place + SHIFT) / SQUARE, rounded down; its places are the corner plus their own
AT_ONCE, AGAIN = 6, 0.25                                 # OURS: so many new lists in one go, the others so many seconds later


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    if switches.is_on(said):
        return frozenset({"seedling"})
    if said in ("", *switches.OFF_WORDS):
        return frozenset()
    asked = {w.strip() for w in said.split(",") if w.strip()}
    for wrong in sorted(asked - set(WORDS)):
        log.warning("[PLANT] %s knows no word %r (it knows %s)", SWITCH, wrong, ", ".join(WORDS))
    return frozenset(asked & set(WORDS))


def not_read(key, place) -> bool:
    """Does this place of a grid lie on the corner line of the grid's square? Then the tool read its x or its y as zero, and it is no place
    (MEASURED, see the top). The file's numbers have one decimal."""
    return abs(place[0] + SHIFT - key[0] * SQUARE) < 0.05 or abs(place[1] + SHIFT - key[1] * SQUARE) < 0.05


def lone(grids: list, drawn: dict, areas=None) -> dict:
    """{which row of the file's list: (x, y, z) where its one plant is drawn}, for grids of one plant whose place the tool read wrong.
    `grids`: the file's own rows; `drawn`: {mesh: [[x, y, z, ...], ...]}, the "places" of data/foliage_places.json. OURS, see the top: only
    where one grid and one drawn plant of the same mesh are left over in the same square, and nothing else of that mesh is.
    `areas`: the file's read circles [[x, y, radius, ...], ...]. Outside them nothing is drawn in the file, so there a grid whose plant is
    missing may be quite right: the square has to lie in them with all four corners, and so has the place the grid says. None: not asked."""
    def read(x: float, y: float) -> bool:
        return areas is None or any(math.hypot(x - a[0], y - a[1]) <= a[2] for a in areas)

    def seen(g: dict) -> bool:
        (a, b), (x, y, z) = g["key"][:2], g["at"][0]
        return (all(read((a + i) * SQUARE - SHIFT, (b + j) * SQUARE - SHIFT) for i in (0, 1) for j in (0, 1))
                and (not all(map(math.isfinite, (x, y, z))) or not_read(g["key"], (x, y, z)) or read(x, y)))

    def near(index: dict, mesh: str, x: float, y: float, z: float) -> bool:
        return any(math.dist(p, (x, y, z)) <= SAME for a in range(math.floor((x - SAME) / 100), math.floor((x + SAME) / 100) + 1)
                   for b in range(math.floor((y - SAME) / 100), math.floor((y + SAME) / 100) + 1) for p in index.get((mesh, a, b), ()))

    things, places, free, alone = {}, {}, {}, {}
    for mesh in {g["mesh"] for g in grids} & set(drawn):
        for row in drawn[mesh]:
            x, y, z = float(row[0]), float(row[1]), float(row[2])
            if all(map(math.isfinite, (x, y, z))):
                things.setdefault((mesh, math.floor(x / 100), math.floor(y / 100)), []).append((x, y, z))
    for n, g in enumerate(grids):
        mesh, key, lacks = g["mesh"], g["key"], False
        if mesh not in drawn:
            continue
        for x, y, z in g["at"]:
            if all(map(math.isfinite, (x, y, z))) and not not_read(key, (x, y, z)):
                places.setdefault((mesh, math.floor(x / 100), math.floor(y / 100)), []).append((x, y, z))
                if near(things, mesh, x, y, z):
                    continue
            lacks = True                                 # nothing of its mesh is drawn where this row says
        if lacks:
            free.setdefault((mesh, int(key[0]), int(key[1])), []).append(n)
    for (mesh, _a, _b), spots in things.items():
        for x, y, z in spots:
            where = (mesh, math.floor((x + SHIFT) / SQUARE), math.floor((y + SHIFT) / SQUARE))
            if where in free and not near(places, mesh, x, y, z):
                alone.setdefault(where, []).append((x, y, z))
    return {rows[0]: alone[where][0] for where, rows in free.items()
            if len(rows) == 1 and len(grids[rows[0]]["at"]) == 1 and len(alone.get(where, ())) == 1 and seen(grids[rows[0]])}


class Grids:
    """data/plant_grids.json in a lookup by place. `drawn` and `areas`: the places of data/foliage_places.json by mesh and its read circles,
    for the rows that were read wrong (lone); without them only what the file itself says. `half`: places left out because they were not
    read (not_read); `found`: grids of one plant that are looked up where that plant is drawn."""

    def __init__(self, raw: dict, drawn: dict | None = None, areas=None) -> None:
        if not isinstance(raw, dict) or raw.get("version") != 1:
            raise ValueError("not a plant_grids.json of version 1")
        self.seed, self.rows, self.spots, self._at = raw.get("seed"), [], [], {}
        self.half, moved = 0, {}
        if drawn:
            try:
                moved = lone(raw["grids"], drawn, areas)
            except Exception as ex:  # noqa: BLE001 - then only what the file itself says, as before
                log.warning("[PLANT] the rows that were read wrong stay as they are: %s: %s", type(ex).__name__, ex)
        self.found = len(moved)
        for n, g in enumerate(raw["grids"]):
            key, sums, spots, bits = tuple(map(int, g["key"])), tuple(map(int, g["sums"])), g["at"], int(g["bits"])
            if len(key) != 6 or len(sums) != 2 or not 0 < len(spots) < 4096 or not 0 <= bits < 1 << len(spots):
                raise ValueError(f"grid {key} is not whole")
            self.rows.append((key, sums, len(spots), bits))
            self.spots.append(tuple(moved.get(n) or spots[0]))
            for i, (x, y, z) in enumerate(spots):
                if n in moved:
                    x, y, z = moved[n]                   # its one plant, where the game draws it
                elif not all(map(math.isfinite, (x, y, z))):
                    continue                             # MEASURED: the game has a few without a place
                elif not_read(key, (x, y, z)):
                    self.half += 1
                    continue
                self._at.setdefault((math.floor(x / 100), math.floor(y / 100)), []).append((x, y, z, len(self.rows) - 1, i))

    def find(self, at) -> list:
        """[(which grid, which number in it)] of all that is drawn at this place: a tree may be a trunk and a crown."""
        x, y, z = at
        return [(row, i) for a in range(math.floor((x - SAME) / 100), math.floor((x + SAME) / 100) + 1)
                for b in range(math.floor((y - SAME) / 100), math.floor((y + SAME) / 100) + 1)
                for px, py, pz, row, i in self._at.get((a, b), ()) if math.dist((px, py, pz), (x, y, z)) <= SAME]


_loaded: tuple | None = None


def _drawn(path: Path, seed) -> tuple:
    """({mesh: its drawn places}, the read circles) of data/foliage_places.json; () when it cannot be read or is of another world. Never raises."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return (raw["places"], raw.get("areas") or []) if raw.get("seed") == seed and isinstance(raw.get("places"), dict) else ()
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return ()


def load() -> Grids | None:
    """The grids, or None when nobody read them or they are of another world. Never raises."""
    global _loaded
    from . import foliage
    try:
        stat = FILE.stat()
    except OSError:
        return None
    places = Path(foliage.FILE)                          # the other reading of the same plants: for the rows that were read wrong
    try:
        other = places.stat()
        other = (places, other.st_mtime_ns, other.st_size)
    except OSError:
        other = None
    stamp = (FILE, stat.st_mtime_ns, stat.st_size, other)
    if _loaded is None or _loaded[0] != stamp:
        grids = None
        try:
            raw = json.loads(FILE.read_text(encoding="utf-8"))
            grids = Grids(raw, *(_drawn(places, raw.get("seed")) if other and isinstance(raw, dict) else ()))
            log.info("[PLANT] %s: %d grids%s%s", FILE.name, len(grids.rows),
                     f"; {grids.half} places were not read (on their square's corner line): not used" if grids.half else "",
                     f"; {grids.found} grids of one plant are looked up where {places.name} draws it" if grids.found else "")
        except (OSError, ValueError, TypeError, KeyError) as ex:
            log.warning("[PLANT] %s cannot be read: %s: %s", FILE.name, type(ex).__name__, ex)
        _loaded = (stamp, grids)
    grids = _loaded[1]
    if grids is not None and None not in (grids.seed, foliage.world_seed()) and grids.seed != foliage.world_seed():
        return None
    return grids


class PlantGone:
    """One for each join. gathering.Gathering calls `look` whenever something is used up or stands again."""

    def __init__(self, world, gather, on: frozenset) -> None:
        self.world, self.gather, self.on = world, gather, on
        self.made: dict[int, tuple] = {}                 # which grid -> (its thing, the list it says; None: it has to say it anew)
        self._of: Grids | None = None                    # the reading of the file that these row numbers belong to
        self._away: dict[tuple, tuple] = {}              # the same by the game's own name of the grid: it is not in the file now
        from . import subzones                           # none of ours may be one of ALTA_SUBZONES=colours
        self._free = iter([n for n in NUMBERS if not subzones.holds(n)])
        self._waits = False
        self.unknown: set = set()                        # what was used up and is in no grid that was read

    def _wanted(self, key: tuple, site) -> bool:
        kind = key[0]
        if (kind == "tree" and kind in self.on and site.at is not None and site.back is None and site.steps
                and site.of > len(site.steps) and site.steps[0][0] != "tree" and "fall" in timber.words()):
            return True                                  # ALTA_TREES=fall: it lies already, timber.py shows what is left of it
        if kind == "tree" and key in getattr(getattr(self.gather, "timber", None), "notches", ()):
            return True                                  # ALTA_TREE_NOTCH: tree_notch.py shows it, with the notch
        return site.back is not None and site.at is not None and (
            kind in self.on or (kind == "pick" and "seedling" in self.on and site.what == "Seedling"))

    def lists(self, grids: Grids) -> dict:
        """{which grid: its list now}, for every grid that lacks something or has lacked it before."""
        out = {row: grids.rows[row][3] for row in self.made}
        for key, site in self.gather.sites.items():
            if not self._wanted(key, site):
                continue
            found = grids.find(site.at)
            if not found and key[1] not in self.unknown:
                self.unknown.add(key[1])
                log.info("[PLANT] %s is in no grid that was read: it stays drawn", key[1])
            for row, i in found:
                out[row] = out.get(row, grids.rows[row][3]) & ~(1 << i)
        return out

    def _read_anew(self, grids: Grids) -> None:
        """The file was read again while somebody plays (read_land.bat): its rows may be in another order, and a row number means another
        grid. The game's own name of a grid (its key: square, kind, place in the square) is the same in every reading."""
        old, self._of = self._of, grids
        if old is None:
            return
        rows = {grid[0]: row for row, grid in enumerate(grids.rows)}
        said = {**self._away, **{old.rows[row][0]: (*told, old.rows[row]) for row, told in self.made.items()}}
        self.made, self._away = {}, {}
        for key, (thing, bits, grid) in said.items():
            row = rows.get(key)
            if row is None:
                self._away[key] = thing, bits, grid      # it goes on saying what it said
            else:
                self.made[row] = thing, bits if grids.rows[row] == grid else None
        self.unknown.clear()                             # perhaps they are known now

    def hidden(self, at) -> bool:
        """Was the game told to take what is drawn at this place from the picture, all of it?"""
        found = self._of.find(at) if self._of is not None and at is not None else ()
        said = [(self.made.get(row, (None, None))[1], i) for row, i in found]
        return bool(said) and all(bits is not None and not bits >> i & 1 for bits, i in said)

    def look(self) -> None:
        grids = load()
        if grids is None or getattr(self.world, "producer", None) is None:
            return
        if grids is not self._of:
            self._read_anew(grids)
        new = 0
        for row, bits in self.lists(grids).items():
            before = self.made.get(row)
            if before is not None and before[1] == bits:
                continue
            if new >= AT_ONCE:
                if not self._waits:
                    self._waits = True
                    self.world.at(self.world.clock + AGAIN, self._go_on)
                break
            new += 1
            self._tell(row, grids.rows[row], bits, before, grids.spots[row])

    def _go_on(self) -> None:
        self._waits = False
        self.look()

    def _tell(self, row: int, grid: tuple, bits: int, before, spot: tuple) -> None:
        from . import producer
        prod = self.world.producer
        frame = max(1, prod.frame_index + 1)
        if before is None:
            number = next(self._free, None)
            if number is None:
                if row not in self.unknown:
                    self.unknown.add(row)
                    log.warning("[PLANT] all %d things are taken: what is gone in more grids stays drawn", len(NUMBERS))
                return
            # MEASURED 25 Dec, run 112534: a thing without a recipe is none for the game: it keeps the list and waits. So it is
            # made as the effect helpers of seedlings.py are, which show nothing until they are told to.
            from types import SimpleNamespace
            from . import own_shot, seedlings, spawns
            frame = max(frame, getattr(self.world, "_last_scripted", 0) + spawns.DS_FRAME_STEP)
            looks = SimpleNamespace(world=self.world, pitch=0.0, yaw=0.0)
            e, _gun = own_shot.helper(looks, own_shot.PARTS["flash"][0], seedlings.VFX_SCRIPT, seedlings.VFX_MEMBERS, number,
                                      frame, lambda: spot)
            if hasattr(self.world, "_last_scripted"):
                self.world._last_scripted = frame
            e.quiet = True
            e.bucket_mask |= 1 << producer.TERRAIN_SPAWN_INSTANCING_BUCKET
            made = frame                                 # it stands still: one place with one date, so that it can rest
            e.position, e.rotation = tuple(spot), (0.0, 0.0, 0.0)
            e.bucket_payloads[producer.MOVEMENT_BUCKET] = lambda now: producer.encode_movement_bucket(
                e.position, frame_offset=max(0, now - made), rotation=e.rotation)
        else:
            e = before[0]
        key, sums, count, _all = grid
        entry = producer.encode_spawn_grid_entry(key, count, bits, sums)
        # the game takes a list only when its frame is newer than the last one's: it is the frame of the change, not the message's
        e.bucket_payloads[producer.TERRAIN_SPAWN_INSTANCING_BUCKET] = lambda now: producer.encode_spawn_grid_bucket(
            entry, frame_offset=max(0, now - frame))
        e.moved_frame = frame                            # quiet again only when the game confirmed a message from here on
        if before is None:
            prod.add_entity(e)
        self.made[row] = (e, bits)
        log.info("[PLANT] grid %s: %d of %d stand", key[:4], bits.bit_count(), count)

    def describe(self) -> str:
        return f"{len(self.made)} groups of plants were told, {len(self.unknown)} are in no group that was read"


def joined(server) -> PlantGone | None:
    """HOOK ds/server.py _join_windows, after the gathering is made and restored. None without the switch."""
    gather, world = getattr(server, "gather", None), getattr(server, "world", None)
    on = words()
    if gather is None:
        return None
    gather.gone = None
    if not on or world is None:
        return None
    if load() is None:
        log.info("[PLANT] what is harvested stays drawn: there is no %s of this world", FILE.name)
    kept = getattr(world, "_plant_gone", None)           # a kept world has the things already, with their numbers
    for thing, *_ in ((*kept.made.values(), *kept._away.values()) if kept is not None else ()):
        world.producer.remove_entity(thing.entity_id) if world.producer.entities.get(thing.entity_id) is thing else None
    part = gather.gone = world._plant_gone = PlantGone(world, gather, on)
    part.look()
    return part


def look(gather) -> None:
    """HOOK gathering.py: something is used up, or stands again. Never raises."""
    part = getattr(gather, "gone", None)
    if part is None:
        return
    try:
        part.look()
    except Exception:  # noqa: BLE001 - what was won is given already
        log.exception("[PLANT] what is gone could not be told")
