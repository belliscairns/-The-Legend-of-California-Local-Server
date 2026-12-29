"""How a log falls when it is put down, and how it breaks under the axe (26 December 2026, the owner's note 5 "logs dropped seems to not
fall properly", and "should damage the logs and split them visually on the ground").

  ALTA_LOG_FALL=1    a dropped log falls out of the arms and lies along the slope, on the ground the player stands on
  ALTA_LOG_SPLIT=1   a log that is chopped through breaks into pieces that fly apart and lie there for a moment

READ (reader/out/DR_Component_LogLogic.txt, RootScript_Proxy0; all_DCR.txt DCR_WoodChunk_Debris): at health 0 the game makes five
DCR_WoodChunk_Debris, up to 10 units beside, 60 along and 10 above the log's middle, turned any way round, tilted by up to 5 degrees; the mesh
is lumberjacking_log_broken_02; they are gone after 1 second, and the log itself after half a second.
OURS: how they fly (the game's own physics does it there), and LIE: they lie longer, so that one sees them. How long a log falls.
KNOWN FORM: script 36 with an announced mesh, as the stick of beach.py. This mesh was NEVER SEEN. All off: nothing changes."""
from __future__ import annotations

import logging
import math
import random

from .. import switches

log = logging.getLogger("ds.timber")

FALL, SPLIT = "ALTA_LOG_FALL", "ALTA_LOG_SPLIT"
NUMBER = 33500                                           # announced
CHUNK = ("/Game/Alta/Environments/Biomes/_Gameplay/Lumberjacking/lumberjacking_logs_01/"
         "lumberjacking_log_broken_02.lumberjacking_log_broken_02")
CHUNKS, ALONG, BESIDE = 5, 60.0, 10.0
FLY, LIE = 0.45, 2.0                                     # OURS: seconds
GRAVITY = 980.0
HALF = 70.0                                              # half a log, as timber.render draws it
THICK = 16.0                                             # its middle lies so high
STEEPEST = 35.0


def falls() -> bool:
    return switches.on(FALL)


def splits() -> bool:
    return switches.on(SPLIT)


def ground(timber, x: float, y: float) -> float | None:
    """The ground there, better known than from the map alone (true_ground.py)."""
    from . import true_ground
    known = true_ground.of(timber.g.land)
    return known.at(x, y) if known is not None else None


def lies(timber, x: float, y: float, yaw: float, z: float) -> tuple:
    """((x, y, z) of its middle, how much its front end is up in degrees) for a log on the ground there."""
    a = math.radians(yaw)
    ends = [ground(timber, x + s * HALF * math.cos(a), y + s * HALF * math.sin(a)) for s in (-1, 1)]
    mid = ground(timber, x, y)
    if None in ends or mid is None:
        return (x, y, z), 0.0
    tilt = max(-STEEPEST, min(STEEPEST, math.degrees(math.atan2(ends[1] - ends[0], 2 * HALF))))
    return (x, y, max(sum(ends) / 2, mid - 10.0) + THICK), tilt


def let_go(timber, piece) -> None:
    """HOOK timber.put: `piece` was in the arms and has its new place and turn already."""
    if not falls():
        return
    from . import timber as T, true_ground
    if (known := true_ground.of(timber.g.land)) is not None:
        known.walk(timber.g.feet())
    start = T.offset(timber.g.feet(), timber.yaw, 86, 12, 125)            # where render draws it in the arms
    piece.pos, piece.tilt = lies(timber, *piece.pos[:2], piece.yaw, piece.pos[2])
    piece.fall = timber.w.clock, start


def place(timber, piece) -> tuple:
    """(middle, tilt) of a log on the ground as it is now; the end of its fall is noted."""
    if falls() and not hasattr(piece, "tilt"):           # one of a felled tree, or of the saved world
        piece.pos, piece.tilt = lies(timber, *piece.pos[:2], piece.yaw, piece.pos[2])
    fall, tilt = getattr(piece, "fall", None), getattr(piece, "tilt", 0.0)
    if fall is None:
        return piece.pos, tilt
    began, start = fall
    drop = max(1.0, start[2] - piece.pos[2])
    whole = math.sqrt(2 * drop / GRAVITY)
    from . import tree_smooth                            # ALTA_TREE_SMOOTH: by the frame, not by the clock
    t = min(1.0, max(0.0, tree_smooth.since(timber, id(piece), began) / whole))
    if t >= 1.0:
        piece.fall = None
        return piece.pos, tilt
    return (start[0] + (piece.pos[0] - start[0]) * t, start[1] + (piece.pos[1] - start[1]) * t, start[2] - drop * t * t), tilt * t


def falling(timber) -> list:
    return [piece for piece in timber.logs if getattr(piece, "fall", None) is not None]


def turned(mid: tuple, yaw: float, tilt: float) -> tuple:
    """(the mesh's own place, its pitch): the mesh stands on its end and goes up along local Z."""
    a, up = math.radians(yaw), math.radians(tilt)
    flat = HALF * math.cos(up)
    return (mid[0] - flat * math.cos(a), mid[1] - flat * math.sin(a), mid[2] - HALF * math.sin(up)), tilt - 90.0


# --- the pieces of one that is chopped through ------------------------------------------------------------------------
class Chunks:
    def __init__(self, timber, piece, rng) -> None:
        self.timber, self.began, self.rows = timber, timber.w.clock, []
        a = math.radians(piece.yaw)
        for k in range(CHUNKS):
            along, side = (k - (CHUNKS - 1) / 2) * 2 * ALONG / CHUNKS + rng.uniform(-10, 10), rng.uniform(-BESIDE, BESIDE)
            x, y = piece.pos[0] + along * math.cos(a) - side * math.sin(a), piece.pos[1] + along * math.sin(a) + side * math.cos(a)
            out, far = rng.uniform(0, 2 * math.pi), rng.uniform(25, 65)
            to = x + far * math.cos(out), y + far * math.sin(out)
            low = ground(timber, *to)
            begin, end = (x, y, piece.pos[2] + rng.uniform(0, BESIDE)), (*to, (piece.pos[2] - THICK if low is None else low) + 6.0)
            yaw, turn = rng.uniform(-180, 180), rng.uniform(-120, 120)
            number = timber.spawn(NUMBER, begin, yaw)
            if number is not None:
                self.rows.append((number, begin, end, yaw, turn, rng.uniform(25, 60)))

    def step(self) -> bool:
        """-> they are still there."""
        from . import timber as T, tree_smooth
        world, over = self.timber.w, tree_smooth.since(self.timber, id(self), self.began)
        self.rows = [row for row in self.rows if row[0] in world.things]
        if over >= FLY + LIE:
            for row in self.rows:
                world.remove_thing(row[0])
            return False
        if over <= FLY + 0.1:
            t = min(1.0, over / FLY)
            for number, begin, end, yaw, turn, up in self.rows:
                x, y, z = (a + (b - a) * t for a, b in zip(begin, end))
                T.move(world, number, (x, y, z + 4 * up * t * (1 - t)), yaw + turn * t, 360.0 * t * (1 if turn > 0 else -1) % 360.0)
        return bool(self.rows)


def chopped(timber, piece) -> None:
    """HOOK timber.hit: it is chopped through."""
    if not splits():
        return
    try:
        from . import producer
        asset = producer.ds_asset_id(CHUNK)
        if producer.ANNOUNCED.setdefault(NUMBER, asset) != asset:
            log.error("[TIMBER] the number %d is taken: no pieces", NUMBER)
            return
        timber.chunks = getattr(timber, "chunks", []) + [Chunks(timber, piece, random.Random())]
    except Exception as ex:  # noqa: BLE001 - the wood is won all the same
        log.warning("[TIMBER] no pieces: %s: %s", type(ex).__name__, ex)


def step(timber) -> None:
    """HOOK timber.tick."""
    for piece in falling(timber):
        timber.render(piece)
    if getattr(timber, "chunks", None):
        timber.chunks = [c for c in timber.chunks if c.step()]
