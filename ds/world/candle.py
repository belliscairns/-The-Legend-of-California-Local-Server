"""The candle in the slot of E is put up (swarm 13, worker 8).

  ALTA_CANDLE=1    E with a candle in the auxiliary slot (ALTA_QUICK_SLOTS=1) sets it on the ground one looks at, one is used up; P takes it down
                   again. Off without it, byte for byte: E says that it cannot use it. Needs ALTA_TRADE=1 and ALTA_THROW=1. No new form: a thing
                   like a dropped sack with a picture that was SEEN (loot.placed), as placing.py and mine.py do it

READ emulator_out/swarm4/game-side/reader/out/DR_CandleEquipment.txt (352, 3128): a line of 500 units along the look; without a surface the red
line "Can't find surface"; it is placed there and the stack loses one; ready again after 7/30 s.
OURS: the picture is the lantern's, as with ALTA_MINE (ALTA_MINE and ALTA_MINE_CANDLE=1: its own mesh). The surface is the ground only: not a
wall, not a table. Its light (radius 1200) is not sent: the form of a light on a thing was never seen here.

NOT HERE, the Makeshift Shelter: its script DR_Item_MakeshiftShelter has no number in the game's dictionary, so it cannot lie in a backpack, and
no recipe of the game's list makes one. Nor the Climbing Bivouac: an actor of its own (BP_Bivouac_Entity) that this server cannot make."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.candle")

SWITCH, CANDLE = "ALTA_CANDLE", "candle"
REACH, EYES, STEP, READY = 500.0, 160.0, 10.0, 7 / 30    # READ, OURS, OURS, READ
ROW = {"base": "item", "mesh": 4181, "stand_in": "SM_Lighting_Lantern_A"}
_now: "Candle | None" = None


def row(key: str) -> dict | None:
    """HOOK placing.Placing.row: how it is drawn; None: as before."""
    if key != CANDLE or not switches.on(SWITCH):
        return None
    from . import building
    return building.data()["placed"].get(CANDLE) or ROW  # the mine's own candle


class Candle:
    def __init__(self, server) -> None:
        self.server, self.world, self.placing = server, server.world, server.trade.placing

    def here(self) -> bool:
        return _now is self and self.server.world is self.world

    def surface(self) -> tuple:
        """The first point of the ground along the look. Raises ValueError: there is none within reach."""
        from . import combat
        x, y, z = self.server.gather.feet()
        way = combat.facing(self.server.commands.pitch, self.server.commands.yaw)
        for n in range(1, int(REACH / STEP) + 1):
            at = (x + way[0] * n * STEP, y + way[1] * n * STEP, z + EYES + way[2] * n * STEP)
            ground = self.placing._ground(at[0], at[1])
            if at[2] <= ground:
                return at[0], at[1], ground
        raise ValueError("Can't find surface")

    def throw(self, go) -> str:
        """The key E (throwing.Throwing.throw): raises ValueError with what the player reads."""
        from . import quick_slots
        from .placing import Pose
        quick, throwing = quick_slots.now(), self.server.throwing
        if quick is None or self.world.player is None or not self.here():
            return go()
        if quick.key("aux") != CANDLE:
            return go()
        health = getattr(self.world, "health", None)
        if health is not None and (health.current <= 0 or getattr(health, "down", False)):
            raise ValueError("you cannot do that while you are down")
        if self.world.clock < throwing.ready_at:
            return ""
        said = self.placing.put_up(CANDLE, pose=Pose(self.surface(), self.server.commands.yaw + 180.0, rules=False))   # raises: none is used up
        quick.take("aux")
        throwing.ready_at = self.world.clock + READY
        return said


def joined(server) -> Candle | None:
    """HOOK ds/server.py, _join_windows. Never raises."""
    global _now
    _now = None
    try:
        if not switches.on(SWITCH) or getattr(server, "trade", None) is None or getattr(server, "throwing", None) is None:
            return None
        from . import hooks
        made = Candle(server)
        hooks.on(server.throwing, "throw").add(made.throw, order=50, name="candle", kind="around", replace=True)
        _now = made
        return made
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[CANDLE] left out: %s: %s", type(ex).__name__, ex)
        return None
