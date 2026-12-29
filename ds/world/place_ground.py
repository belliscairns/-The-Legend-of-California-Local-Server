"""The walls and the ground of every kind of settlement, from the game's own pictures (26 December 2026, the owner's note 1: "bandits spawning
stuck and shooting through all walls and objects"). NOT SEEN in the game: offline tests only. No byte of a new form is sent.

  ALTA_PLACE_GROUND=kinds,out,thin     (words; 1 = all three; nothing without it: as before)

  kinds   data/place_ground.json, when it is there, says what stands in EVERY kind of settlement, also in the 33 that settlement_ground.json
          lacks. A kind that it lacks as well, or no such file: today's rules (settlement_ground.py, settlement_floors.py, place_walls.py)
  out     nobody is put where he can walk, but not get out: a free corner of less than POCKET square metres between walls. He stands at the
          nearest open ground instead; when there is none he stays. Works without the file too, in the 65 kinds that are known. With it, who
          stands in a house of a place whose walls alone are known goes out to the open land as well, up to OUT, where the height map holds
  thin    needs the file and ALTA_PLACE_WALLS: a bandit's look and shot also end at something thin or low, by its real height: a fence, a
          palisade, a boulder, the wall of a hut. Over a low wall he sees and shoots. Without the word only 3 to 4 m of house count

READ, LHCD_<name>.uasset of each kind (emulator_out/swarm16/make_place_ground.py): how high the highest thing is in each metre (from the origin of the
place: no guess in it), how much of the wild land the place replaces, and a picture of its own land in shares of a height that is not
named. FITTED: that height. Where no fit was good enough the file says "walk": false. Then the walls are known and the ground is not: people
walk there where they do today (settlement_floors.py, and from 20 m of the middle on), but no longer into a wall.
The pictures look from above: what is under a roof is not known, and a gate with a beam over it counts as shut for a bandit's shot (INFERRED).
Small things (the stones of a graveyard, crates, barrels) are not in the pictures at all (MEASURED: 11 cells in the whole graveyard of kind A).
OURS: all the distances. The player's own shots are not touched by `thin`: a server that guesses must not eat the player's bullets.
SINCE 27 DECEMBER 2026 `thin` is asked only where the real walls are not known: true_walls.py has them, with doorways and windows, for everybody's shots."""
from __future__ import annotations

import base64
import json
import logging
import math
import struct
import zlib
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.settlement_ground")

SWITCH, WORDS = "ALTA_PLACE_GROUND", ("kinds", "out", "thin")
FILE = Path(__file__).resolve().parents[2] / "data" / "place_ground.json"
METRE, NOTHING = 100.0, -32_768                          # NOTHING: in the picture of the tops, nothing stands there
POCKET = 150                                             # OURS: square metres. MEASURED: 31 guards of 1,164 in known places stood in less
OUT = 4_000.0                                            # OURS: how far one goes who stands in a place whose walls alone are known
WILD = 0.02                                              # as settlement_ground.Ground.usable
STEP, PIECE = 45.0, 25.0                                 # as settlement_ground.STEP; OURS: how finely a look is followed
NEAR, FLOOR = 700.0, 200.0                               # as place_walls.py: two in one house see each other
THICK, BESIDE = 75.0, 150.0                              # OURS: so much of it in the way counts; what is so near to one of the two does not
_file: dict = {}
_made: dict = {}
_net: dict = {}
KEPT = 50_000


_said: dict = {}


def words() -> frozenset:
    said = switches.text(SWITCH)
    if said not in _said:                                # asked for every metre somebody walks
        low = said.strip().lower()
        _said[said] = frozenset(WORDS) if switches.is_on(low) else frozenset(w.strip() for w in low.split(",")) & frozenset(WORDS)
    return _said[said]


def _rows() -> dict:
    """{name: row} of the file, read again when it is another file; {} without one."""
    try:
        now = FILE.stat()
        key = str(FILE), now.st_mtime_ns, now.st_size
    except OSError:
        key = str(FILE), 0, 0
    if _file.get("key") != key:
        rows = {}
        if key[1]:
            try:
                rows = json.loads(FILE.read_text(encoding="utf-8"))["kinds"]
            except (OSError, ValueError, KeyError) as ex:
                log.warning("data/%s cannot be read, the walls of the settlements stay as they were: %s: %s", FILE.name, type(ex).__name__, ex)
        _made.clear()
        _file.update(key=key, rows=rows)
    return _file["rows"]


def key() -> tuple:
    """What the Ground of settlement_ground.py was made with: another switch or file makes another one."""
    said = "kinds" in words()
    if said:
        _rows()
    return said, _file.get("key") if said else None, switches.on("ALTA_GROUND_SPOTS")


class Tops:
    """What stands there, by its height. Mixed into a kind of settlement. `fresh`: today's file does not know it. There the player's own
    shots go on as they did: neither these walls nor this ground stop them (cover.py, settlement_ground.Ground.bullet)."""
    fresh = False

    def _tops(self, row: dict) -> None:
        self.tops = struct.unpack("<%dh" % (self.cells * self.rows), zlib.decompress(base64.b64decode(row["top"])))

    def top(self, x: float, y: float) -> float | None:
        """How high above the origin of the place the highest thing is there; None: nothing stands there."""
        i, j = math.floor(x / METRE + self.cells / 2), math.floor(y / METRE + self.rows / 2)
        if not (0 <= i < self.cells and 0 <= j < self.rows):
            return None
        top = self.tops[j * self.cells + i]
        return None if top == NOTHING else float(top)


def _classes():
    from . import settlement_floors, settlement_ground

    class Known(Tops, settlement_ground.Kind):
        """Its ground and its walls."""

        def __init__(self, row: dict) -> None:
            super().__init__(row)
            self._tops(row)

    class Walls(Tops, settlement_ground.Kind):
        """Its walls only. The ground is today's: what settlement_floors.py makes of the known spots, and the wild land at the rim and farther
        than UNKNOWN from the middle, less what is built there."""
        partial = True

        def __init__(self, row: dict, name: str) -> None:
            super().__init__({**row, "height": row["top"]})      # `height` is not used here
            self._tops(row)
            self.floors = settlement_floors.kind(name)           # None without ALTA_GROUND_SPOTS

        def _rim(self, x: float, y: float) -> bool:
            return max(abs(x), abs(y)) >= settlement_ground.UNKNOWN or (self._between(self.land, x, y) or 0.0) / 255.0 < WILD

        def sure(self, x: float, y: float) -> bool:
            """The height map is nearly right there: the place changes the land by less than a tenth."""
            return (self._between(self.land, x, y) or 0.0) / 255.0 < 0.1

        def share(self, x: float, y: float) -> float:
            return self.floors.share(x, y) if self.floors is not None and not self._rim(x, y) else 0.0

        def at(self, x: float, y: float) -> float:
            return self.floors.at(x, y) if self.floors is not None else 0.0

        def free(self, x: float, y: float) -> bool:
            if self.solid(x, y):
                return False
            return self._rim(x, y) or self.floors is not None and self.floors.free(x, y)

        def solid(self, x: float, y: float) -> bool:
            return not settlement_ground.Kind.free(self, x, y)
    return Known, Walls


def kind(name: str):
    """HOOK settlement_ground.kind, asked first. None: that file's own answer."""
    if "kinds" not in words():
        return None
    row = (_file["rows"] if _file else _rows()).get(name)   # key() looks whether the file is another one
    if row is None:
        return None
    from . import settlement_ground
    known = settlement_ground.kinds().get(name)
    if known is not None and not row.get("walk"):
        return None                                      # a ground that is known already is not given away for walls alone
    at = name, switches.on("ALTA_GROUND_SPOTS")
    if at not in _made:
        try:
            Known, Walls = _classes()
            _made[at] = made = Known(row) if row.get("walk") else Walls(row, name)
            made.fresh = known is None
        except (KeyError, ValueError, TypeError, zlib.error, struct.error) as ex:
            log.warning("the walls of %s are damaged in data/%s: %s: %s", name, FILE.name, type(ex).__name__, ex)
            _made[at] = None
    return _made[at]


# --- who is shut in ---
def shut_in(ground, x: float, y: float) -> bool:
    """He can walk there, and cannot get out: fewer than POCKET points of a net of one metre are to be reached. False without `out`."""
    if "out" not in words() or not ground.usable(x, y):
        return False
    if _net.get("of") is not ground or len(_net["shut"]) > KEPT:
        _net.update(of=ground, shut={})                  # point -> is it shut in; the walls do not move
    known, i, j = _net["shut"], math.floor(x / METRE), math.floor(y / METRE)
    todo = [p for p in ((i, j), (i + 1, j), (i, j + 1), (i + 1, j + 1)) if p in known or ground.usable(p[0] * METRE, p[1] * METRE)]
    if any(p in known for p in todo):
        return all(known.get(p, True) for p in todo)
    seen, shut = set(todo), True
    while todo and shut:
        i, j = todo.pop()
        for one in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if one not in seen and ground.usable(one[0] * METRE, one[1] * METRE):
                seen.add(one)
                todo.append(one)
                shut = shut and len(seen) < POCKET and known.get(one, True)
    known.update(dict.fromkeys(seen, shut))
    return shut


# --- what stops a look and a shot ---
def _one_roof(land, a, b) -> bool:
    """Both are in one house, near each other and on one floor. The pictures show its roof and nothing under it: the whole house was a wall, so a
    man in it did not see who stood 4 m before him (bug 58, MEASURED offline 27 December 2026). OURS, as place_walls.py: then nothing is
    in the way."""
    from . import settlement_ground
    steps = max(1, math.ceil(math.dist(a, b) / PIECE))
    for n in range(steps + 1):
        x, y, z = (p + (q - p) * n / steps for p, q in zip(a, b))
        there = land._inside(x, y)
        top = there[0].top(there[1], there[2]) if there is not None and isinstance(there[0], Tops) else None
        if top is None or z >= there[3] + top or not settlement_ground.solid(*there[:3]):
            return False
    return True


def between(land, a, b) -> bool:
    """HOOK place_walls.between: something thin or low is in the way of a-b, by its real height."""
    from . import settlement_ground, true_walls
    if "thin" not in words() or not hasattr(land, "_inside") or true_walls.whole(a, b):
        return False
    size = math.dist(a, b)
    if size <= NEAR and abs(a[2] - b[2]) <= FLOOR and _one_roof(land, a, b):
        return False
    steps, run = max(1, math.ceil(size / PIECE)), 0.0
    for n in range(steps + 1):
        s = n / steps
        x, y, z = (p + (q - p) * s for p, q in zip(a, b))
        there = land._inside(x, y)
        top = there[0].top(there[1], there[2]) if there is not None and isinstance(there[0], Tops) else None
        if top is None or z >= there[3] + top or not BESIDE < s * size < size - BESIDE or not settlement_ground.solid(*there[:3]) or true_walls.covers(x, y):
            run = 0.0
            continue
        run += size / steps
        if run >= THICK:
            return True
    return False
