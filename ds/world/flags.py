"""The flags of the outposts (swarm 13, worker 13, 25 December 2026). ALTA_FLAGS=1, with ALTA_OUTPOSTS=1. NEW FORM, never sent: try
it in a hidden run. Off: tests/test_flags.py.

READ: DR_Flag.txt (2437): the mesh and the material are its two variables, state [2] draws them, turned by -90, while it is not
hidden (bit 2 off). data/outposts.json "stands" "flag": where the flag of each of the six kinds of outpost hangs and which recipe it is
(DCR_Flag_Outpost_Clothing and so on: mesh SK_Generic_Flag_A_base, material MI_Outpost_Flag_...). MEASURED: the mesh has the number
4929 in the game's dictionary, the six materials have theirs too. State [3], the sound Play_Amb_Emitter_Flag_Lp, belongs to the
script itself and names no variable: the game plays it as soon as the script runs, so nothing of it is sent here.
INFERRED: the pole is part of the outpost's own buildings, which the game draws. OURS: the script hangs on the helper thing of
still_piece.py, not on the flag's own recipe. Only for places that were READ from a running game: where the server deals its own
places no building stands, and a flag would hang in the air.
NOT BUILT: the flags of the gangs (outlander, desperado, syndicate have numbers) and of lawless towns: where they hang is not known.
Numbers: entities 13315 to 13317."""
from __future__ import annotations

import logging
import math

from . import still_piece
from .. import switches

log = logging.getLogger("ds.outposts")

NUMBERS = range(13315, 13318)
FLAG = 2437
MESH = "/Game/Alta/Environments/PropsReference/Generic/Flag/SK_Generic_Flag_A_base"
_CLOTH = "/Game/Alta/Environments/MaterialLibrary/Props/Generic/Flags/MI_Outpost_Flag_"
CLOTHS = {"DCR_Flag_Outpost_" + name: _CLOTH + cloth for name, cloth in (
    ("Clothing", "Clothing"), ("Food", "Food"), ("General", "General"), ("Prospecting", "Prospecting"), ("Weapons", "Weapons"),
    ("Woodworking", "WoodWorking"))}
SEEN, GONE, LOOK = 15000.0, 17000.0, 1.0                 # OURS: how near they come, how far they go; seconds between two looks


def on() -> bool:
    return switches.on("ALTA_FLAGS")


def scripts(recipe: str) -> list | None:
    """What is sent for this flag; None when the game's dictionary lacks one of its two numbers."""
    from . import weapons
    from .inventory import AssetRef
    if recipe not in CLOTHS:
        return None
    mesh, cloth = weapons.asset_number(MESH), weapons.asset_number(CLOTHS[recipe])
    if mesh is None or cloth is None:
        return None
    return [still_piece.quiet_root(), (2, FLAG, dict(still_piece.shape(FLAG, 3, 2), branch_value=1 << 0,
                                                     var_values={0: AssetRef(cloth), 1: AssetRef(mesh)}))]


class Flags:
    def __init__(self, world, outposts) -> None:
        self.world, self.outposts = world, outposts
        self.pieces = still_piece.Pieces(world, NUMBERS)
        self.warned: set = set()

    def flags(self) -> list:
        """[(place, its flag)] of every outpost whose flag is known."""
        rows = []
        for place in self.outposts.places:
            flag = ((self.outposts.kinds.get(place.kind) or {}).get("stands") or {}).get("flag")
            if isinstance(flag, dict) and flag.get("recipe") in CLOTHS:
                rows.append((place, flag))
        return rows

    def show(self) -> None:
        from . import outpost_ruin
        from .townsfolk import _turned
        me, near = self.world.player.position, {}
        for place, flag in self.flags():
            far = math.dist(place.at[:2], me[:2])
            if far <= (GONE if place.key in self.pieces.up else SEEN) and not outpost_ruin.hides_flag(place.key):      # ALTA_OUTPOST_RUIN
                near[place.key] = (far, place, flag)
        for key in [k for k in self.pieces.up if k not in near]:
            self.pieces.take(key)
        for _far, place, flag in sorted(near.values(), key=lambda row: row[0]):
            if place.key in self.pieces.up:
                continue
            parts = scripts(flag["recipe"])
            if parts is not None and self.pieces.put(place.key, parts, *_turned(place, *flag["at"])):
                log.info("[OUTPOST] the flag of %s hangs", place.name)

    def look(self) -> None:
        if _now is not self or not self.pieces.here():
            return
        try:
            self.show()
        except Exception as ex:  # noqa: BLE001 - said once: a town without its flag is still a town
            if str(ex) not in self.warned:
                self.warned.add(str(ex))
                log.warning("[OUTPOST] no flags: %s: %s", type(ex).__name__, ex)
        self.world.at(self.world.clock + LOOK, self.look)


_now: Flags | None = None


def joined(server) -> Flags | None:
    """HOOK ds/server.py _join_windows, by name. None without the switch, or where no outpost was read from a running game."""
    global _now
    _now = None
    world = getattr(server, "world", None)
    outposts = getattr(world, "outposts", None)
    if not on() or outposts is None:
        return None
    if outposts.source != "read":
        log.info("[OUTPOST] no flags: the places are the server's own, no buildings stand there")
        return None
    _now = Flags(world, outposts)
    world.at(world.clock + LOOK, _now.look)
    return _now
