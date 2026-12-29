"""The crack that a pickaxe leaves in a rock (swarm 13 round 2, 25 December 2026). ALTA_ROCK_CRACKS=1. OFF BY DEFAULT, NEW FORM,
NEVER SENT.

READ (emulator_out/swarm4/game-side/reader/out): DR_Lib_Mining [9]: a blow that does not break the piece makes a thing
DR_PartialMiningHit at the hit, turned along the blow and then 90 degrees up, with HP = the substance's HP - 1; the next blow within
its radius takes from that HP. DR_PartialMiningHit, script 2311: [1] after 0.12 s [3] its part for the player's game shows the
decal M_Crack_Decal_01, 20 units big, 40 with HP 2, 60 with HP 1 or less; [6] after 8 s the thing goes, [5] a broken one after 6 s.
MEASURED (data/script_state.json, Remote form): 8 branch bits, 1 variable, HP, a number; the server says bits 0, 1, 2, 6, 7.
SENT: bits 0 (made), 1 (the 0.12 s are over), 2 (the player's part). NOT 6 and 7: they call the mining library, which is not
running here. INFERRED: the decal shows without them.
It hangs on the helper of still_piece.py as the flags do, not on the script's own recipe. A crack that grows is a new thing in place
of the old one.
OURS: three blows from the first crack to the biggest, for the server's rocks have another measure than the game's caves; and where
the blow meets the rock (chips.spot). UNKNOWN: whether a decal shows on every kind of rock.
Numbers: entities 14483 to 14486. HOOK: chips.hit, for every blow at a rock or a vein."""
from __future__ import annotations

import logging
import math

from . import still_piece
from .. import switches

log = logging.getLogger("ds.cracks")

SWITCH = "ALTA_ROCK_CRACKS"
NUMBERS = range(14483, 14487)
SCRIPT, BITS, MEMBERS, HP = 2311, 8, 1, 0
SHOWN = 1 << 0 | 1 << 1 | 1 << 2
FIRST_HP, LASTS, NEAR, MOST = 3, 8.0, 60.0, 3            # HP of the first crack; seconds (READ); OURS: units; how many at once


def scripts(hp: int) -> list:
    return [still_piece.quiet_root(), (2, SCRIPT, dict(still_piece.shape(SCRIPT, BITS, MEMBERS), branch_value=SHOWN,
                                                       var_values={HP: float(hp)}))]


class Cracks:
    def __init__(self, world) -> None:
        self.world, self.pieces = world, still_piece.Pieces(world, NUMBERS)
        self.up: dict = {}                               # name -> (where, hp)
        self.count, self.failed = 0, False

    def _go(self, name) -> None:
        if self.up.pop(name, None) is not None and self.pieces.here():
            self.pieces.take(name)

    def blow(self, where: tuple, pitch: float, yaw: float) -> None:
        if self.failed or not self.pieces.here():
            return
        old = next((n for n, (at, _hp) in self.up.items() if math.dist(at, where) <= NEAR), None)
        hp = FIRST_HP
        if old is not None:                              # the same spot: it grows where it is
            where, hp = self.up[old][0], max(1, self.up[old][1] - 1)
            if hp == self.up[old][1]:
                return
            self._go(old)
        while len(self.up) >= MOST:
            self._go(next(iter(self.up)))
        self.count += 1
        name = self.count
        try:
            if not self.pieces.put(name, scripts(hp), where, yaw, pitch + 90.0):
                return
        except Exception as ex:  # noqa: BLE001 - a blow without a crack is still a blow
            log.warning("[CRACKS] none: %s: %s", type(ex).__name__, ex)
            self.failed = True
            return
        self.up[name] = where, hp
        self.world.at(self.world.clock + LASTS, lambda: self._go(name))


_now: Cracks | None = None


def hit(gather, how: str, kind: str, at=None, thick: float | None = None) -> None:
    """HOOK chips.hit. Never raises."""
    me = _now
    if me is None or kind != "rock" or me.world is not gather.world:
        return
    try:
        from .chips import spot
        _eye, ahead = gather._aim()
        me.blow(spot(gather, how, at, thick, kind), math.degrees(math.asin(max(-1.0, min(1.0, ahead[2])))),
                math.degrees(math.atan2(ahead[1], ahead[0])))
    except Exception as ex:  # noqa: BLE001
        log.warning("[CRACKS] %s: %s", type(ex).__name__, ex)


def joined(server) -> Cracks | None:
    """HOOK ds/server.py _join_windows, by name. None without the switch."""
    global _now
    _now = Cracks(server.world) if switches.on(SWITCH) and getattr(server, "world", None) is not None else None
    return _now
