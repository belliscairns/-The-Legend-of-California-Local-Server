"""Where the ground really is, for things that must neither float nor sink (26 December 2026, the owner's notes 4, 12 and 62).

The height map (terrain.py) is the wild land. MEASURED on 437 places where the game itself said the player's feet were (27 December 2026,
data/terrain_heights.json and the logs): half of them within 1 unit of it, and wrong by up to 400 where the game shapes the land anew for a
settlement or an outpost. Three things are laid over each other here, and all are known without asking the game anything new:
- the ground of the settlements (settlement_ground.py) and the levelled one of the outposts (outpost_defence.py), which the server has already.
  Until note 62 it was not asked here: near Frontier Lumber Co. the player stood 52 under the wild map, and a stone 1.7 m from him was moved
  down by the same 52, though the land there lies only 38 under that map: it went 17 into the floor (MEASURED, tests/test_ground_finds.py);
- where the player's own feet are, as the game itself reports them. Only when three reports agree: landing from a jump the eye dips by up to
  55 (MEASURED, respawn.py), and with "the lowest counts" one such dip pulled everything round it down for good;
- how far one known place helps. MEASURED, each of the 437 places told from the others: where the ground is known it fades out over HELPS (nine
  of ten within 19; carried on over 8 m as before 20, without any 22). Where it is NOT known (33 kinds of settlement, a stand-in's land) it is
  carried on over FAR: off by 32 instead of 53 at the median.
The drawn plants are no longer asked: a tree's or plant's own height is where its model is sunk into the ground, not where the ground is
(MEASURED at 76 places: off by 0.9 without them, by 2.4 with them; next to some places by 14 to 46).
Used by beach.py (ALTA_GROUND_FINDS), log_moves.py (ALTA_LOG_FALL), and with ALTA_TRUE_GROUND=1 by throwing.py: a thrown spear lay where
the map says the ground is, under or over the real one, and there it could neither be seen nor taken (note 2). Sends nothing."""
from __future__ import annotations

import logging
import math
from types import SimpleNamespace

from .. import switches

log = logging.getLogger("ds.true_ground")

SWITCH = "ALTA_TRUE_GROUND"
CELL, FAR, MOST_OFF = 100.0, 800.0, 260.0               # a step of the player; how far a known height helps; more than this is a roof or a jump
HELPS = 400.0                                            # MEASURED (above): the same, where the ground is known without him
SMOOTH = 60.0                                            # so near all count alike
KEPT = 4000                                              # places the player walked over
REPORTS, STEADY = 3, 15.0                                # OURS: so many reports of the game must agree, to within so much


class Ground:
    def __init__(self, land) -> None:
        self.land = land
        self.walked: dict = {}                           # square -> (x, y, how much the real ground is above `low` there, is that sure)
        self._reports: list = []                         # (x, y, off) of the last reports of the game
        self._posts: tuple = (None, {})                  # (the land they lie in, square of settlement_ground.GRID -> [outpost_defence.Ground])

    # -- what the server knows without the player --
    def _shaped(self):
        """The land with the settlements in it. A land that is not the game's own map is taken as it is."""
        from . import settlement_ground, terrain
        return settlement_ground.ground(self.land) if isinstance(self.land, terrain.Terrain) else None

    def _post(self, shaped, x: float, y: float):
        """The outpost whose levelled ground reaches there, or None."""
        from . import outpost_defence, outposts, settlement_ground as S
        if self._posts[0] is not shaped:
            squares: dict = {}
            data = S._places(outposts) if shaped is not self.land else {}            # another world seed: the bare land
            for kind, places in (data.get("outposts") or {}).items():
                if kind not in outpost_defence.grounds():
                    continue
                for px, py, pz, yaw, *_ in places:
                    post = outpost_defence.Ground(shaped, SimpleNamespace(kind=kind, at=(px, py, pz), yaw=yaw))
                    reach = max(post.cols, post.rows) * 50.0 * 1.42
                    for i in range(math.floor((px - reach) / S.GRID), math.floor((px + reach) / S.GRID) + 1):
                        for j in range(math.floor((py - reach) / S.GRID), math.floor((py + reach) / S.GRID) + 1):
                            squares.setdefault((i, j), []).append(post)
            self._posts = shaped, squares
        for post in self._posts[1].get((math.floor(x / S.GRID), math.floor(y / S.GRID)), ()):
            if post._share(x, y):
                return post
        return None

    def low(self, x: float, y: float) -> float | None:
        """The ground there as the server knows it without the player: the map, the settlements, the outposts."""
        shaped = self._shaped()
        if shaped is None:
            return self.land.at(x, y)
        post = self._post(shaped, x, y)
        return post.at(x, y) if post is not None else shaped.at(x, y)

    def sure(self, x: float, y: float) -> bool:
        """`low` is the game's own ground there: no settlement whose ground is not known."""
        shaped = self._shaped()
        if shaped is None:
            return False
        there = shaped._inside(x, y) if hasattr(shaped, "_inside") else None
        return there is None or there[0] is not None and not hasattr(there[0], "partial")

    def built(self, x: float, y: float) -> bool:
        """A house or a wall is known to stand there."""
        from . import settlement_ground
        shaped = self._shaped()
        if shaped is None:
            return False
        post = self._post(shaped, x, y)
        there = shaped._inside(x, y) if hasattr(shaped, "_inside") else None
        return post is not None and post.house(x, y) or there is not None and there[0] is not None and settlement_ground.solid(*there[:3])

    # -- what his feet say --
    def report(self, feet: tuple) -> None:
        """The game says where his feet are, two or three times a second. Taken once REPORTS of them agree: he walks or stands."""
        x, y, z = feet
        low = self.low(x, y)
        if low is None:
            return self.lost()
        self._reports = (self._reports + [(x, y, z - low)])[-REPORTS:]
        offs = [off for _, _, off in self._reports]
        if len(offs) == REPORTS and max(offs) - min(offs) <= STEADY:
            self._learn(*self._reports[REPORTS // 2], True)

    def lost(self) -> None:
        """What he stands on is not known just now: in the saddle, crouched, put somewhere else."""
        self._reports.clear()

    def walk(self, feet: tuple) -> None:
        """The player is here now, perhaps in the air. Only for a place of which no steady report is known."""
        x, y, z = feet
        low, i, j = self.low(x, y), math.floor(x / CELL), math.floor(y / CELL)
        if low is not None and not any(self.walked.get((i + a, j + b), (0, 0, 0, False))[3] for a in (-1, 0, 1) for b in (-1, 0, 1)):
            self._learn(x, y, z - low, False)

    def _learn(self, x: float, y: float, off: float, steady: bool) -> None:
        if abs(off) > MOST_OFF:
            return
        square = math.floor(x / CELL), math.floor(y / CELL)
        old = self.walked.get(square)
        if old is None or steady and not old[3] or steady == old[3] and off < old[2]:       # the lowest: he may stand on something
            self.walked.pop(square, None)
            self.walked[square] = (x, y, off, steady)
            if len(self.walked) > KEPT:
                self.walked.pop(next(iter(self.walked)))

    def off(self, x: float, y: float) -> float:
        """How much the ground there is above `low` (less than 0: that is too high)."""
        if not self.walked:
            return 0.0
        fades = self.sure(x, y)
        far = HELPS if fades else FAR
        found, reach = [], math.ceil(far / CELL)
        i, j = math.floor(x / CELL), math.floor(y / CELL)
        for a in range(i - reach, i + reach + 1):
            for b in range(j - reach, j + reach + 1):
                row = self.walked.get((a, b))
                if row is not None and (away := math.dist((x, y), row[:2])) < far:
                    found.append((1.0 / (away + SMOOTH) ** 2, row[2], 1.0 - away / far if fades else 1.0))
        whole = sum(weight for weight, _, _ in found)
        return sum(weight * off for weight, off, _ in found) / whole * max(share for *_, share in found) if whole else 0.0

    def at(self, x: float, y: float) -> float | None:
        low = self.low(x, y)
        return None if low is None else low + self.off(x, y)

    def lie(self, x: float, y: float, yaw: float, half: float = 60.0) -> tuple:
        """(pitch, roll) in degrees of something flat that lies there."""
        a = math.radians(yaw)

        def rise(dx: float, dy: float) -> float:
            up, down = self.low(x + half * dx, y + half * dy), self.low(x - half * dx, y - half * dy)
            return 0.0 if None in (up, down) else math.degrees(math.atan2(up - down, 2 * half))
        return rise(math.cos(a), math.sin(a)), -rise(-math.sin(a), math.cos(a))


def on() -> bool:
    return switches.on(SWITCH)


_now: tuple = (None, None)                               # (the land it is for, Ground)


def of(land) -> Ground | None:
    """One for the server's run: what was walked over stays known."""
    global _now
    if land is None:
        return None
    if _now[0] is not land:
        _now = land, Ground(land)
    return _now[1]


def heard(server, feet: tuple) -> None:
    """HOOK server.py, with every report of the game: where the player's feet are. Nothing while nobody uses this ground. Never raises."""
    try:
        if not (on() or switches.on("ALTA_GROUND_FINDS") or switches.on("ALTA_LOG_FALL")):
            return
        from . import terrain
        ground = of(terrain.land())
        if ground is None:
            return
        riding, health = getattr(server, "riding", None), getattr(server.world, "health", None)
        if not server.body_tracker.place_known() or getattr(riding, "mounted", False) or getattr(health, "down", False):
            return ground.lost()
        ground.report(feet)
    except Exception:  # noqa: BLE001 - in the middle of the server's reading of a message
        log.exception("[GROUND] where the player stands could not be learned")
