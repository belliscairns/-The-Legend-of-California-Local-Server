"""The lamp on the miner's hat shines in the mine (swarm 13, 25 December 2026). NEVER SENT to the game: off, and not before a hidden run.

  ALTA_MINER_LIGHT=1       needs ALTA_EQUIPMENT (the hat) and ALTA_MINE (the mine on your own land)

READ, DR_Component_MiningCap (the hat hat_mining_hat_01 carries it): while its wearer is in a mine, two spot lights shine at the socket
"headLamp" of the body, a near one (5000, radius 1000) and the one that is seen from afar (Intensity 65, Temperature 8500, radius
2250, shadows, falloff 8, drawn to 3000, 48 degrees wide). There is no key for it: it is on in the mine and off outside.
UNKNOWN: that script was never recorded, and the word "headLamp" has no number in the game's dictionary. So here (OURS): a thing of
its own at the player's eye that goes with them in every message and carries the scripts of a lamp, 132 and 113, as fires.py does for a
lantern (their form as recorded: 19 bits and 4 variables, 2 bits and 1 variable; SEEN on the body with torch and lantern, never on a
thing that moves). READ part 113 [1], [2]: it makes a point light, not a cone. So the light is on all sides, a little before the
forehead (AT), with the numbers of the far one, without its shadows.
It comes and goes within half a second. Nothing is saved: hat and place say it. Not known here: mines and caves of the wild land."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.fires")

SWITCH, HAT, ENTITY = "ALTA_MINER_LIGHT", "hat_mining_hat_01", 14445
LOOK, AT, EYE = 0.5, (45.0, 0.0, 12.0), 160.0            # OURS: seconds; units ahead of the eye and above it; MEASURED: the eye (combat.py)
_now = None


def on() -> bool:
    return switches.on(SWITCH)


def light():
    """STU_LightSource with the hat's own numbers."""
    from . import torch as T, torch_more as M
    from .animals import Vector
    from .inventory import Optional_, StructOf
    from .party_frame import Color
    return StructOf(*T.LIGHT_SOURCE, {M.PLACE: Vector(AT), M.INTENSITY: 65.0, M.COLOUR: Color(255, 255, 255), M.RADIUS: 2250.0, M.DRAW: 3000.0,
                                      M.FADE: 2500.0, M.TEMPERATURE: 8500.0, M.EXPONENT: Optional_(8.0)})


def scripts() -> list:
    from . import still_piece
    from .fires import LIGHT, LIGHT_ON, LIGHT_PART
    return [still_piece.quiet_root(), (2, LIGHT, dict(still_piece.shape(LIGHT, 19, 4), branch_value=LIGHT_ON, var_values={})),
            (3, LIGHT_PART, dict(still_piece.shape(LIGHT_PART, 2, 1), parent=2, branch_value=1, var_values={0: light()}))]


class MinerLight:
    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.producer = server.world.producer
        self.shines = False

    def wanted(self) -> bool:
        from . import equipment, mine
        worn, mines, player = equipment.now(), mine.of(getattr(self.server, "trade", None)), self.world.player
        if worn is None or mines is None or player is None or self.world.health.current <= 0:
            return False
        return any(key == HAT for _entity, key in worn.worn.values()) and mines.inside(*player.position[:2])

    def look(self) -> None:
        if _now is not self or self.world.producer is not self.producer:
            return                                       # a later join has its own
        try:
            want = self.wanted()
            if want != self.shines:
                if want:
                    self.put()
                else:
                    self.take()
        except Exception as ex:  # noqa: BLE001 - said once, then it stays dark
            log.warning("[MINE] the hat's lamp stays dark: %s: %s", type(ex).__name__, ex)
            return
        self.world.at(self.world.clock + LOOK, self.look)

    def _head(self) -> tuple:
        """(the eye, (pitch, yaw, 0))"""
        combat = getattr(self.server, "combat", None)
        if combat is not None:
            return combat.eye(), (combat.pitch, combat.yaw, 0.0)
        x, y, z = self.world.player.position
        return (x, y, z + EYE), (0.0, 0.0, 0.0)

    def put(self) -> None:
        from . import own_shot, producer as P, spawns
        world, p = self.world, self.producer
        if ENTITY in p.entities or world.room_bits is not None and world.used_bits(wild=False) + world.THING_BITS > world.room_bits:
            return                                       # it is still leaving, or there is no room: the next look tries again
        recipe, instances = own_shot.PARTS["flash"][0], scripts()
        asset = P.ds_asset_id(recipe)
        made = max(1, p.frame_index + 1, getattr(world, "_last_scripted", 0) + spawns.DS_FRAME_STEP)

        def build():
            e = P.Entity(entity_id=ENTITY, archetype="DR_OutroVFX", sync_mode=P.SYNC_REMOTE, appear_frame=made)
            e.bucket_mask = (1 << P.REPLICATION_DESIRE_BUCKET) | (1 << P.MOVEMENT_BUCKET)
            e.bucket_payloads[P.REPLICATION_DESIRE_BUCKET] = lambda frame: P.encode_replication_desire_bucket(
                asset, frame_offset=max(0, frame - made), guid=None)

            def place(frame):
                back = P.record_moved(e, self._head(), frame)
                return P.encode_movement_bucket(e.position, frame_offset=back, rotation=e.rotation)
            e.bucket_payloads[P.MOVEMENT_BUCKET] = place
            sent = P.SentOnce()

            def ds_data(frame):
                if not sent.due(frame):
                    return None
                sent.note(frame)
                return P.encode_ds_data(instances, P.DS_SYNC_REMOTE)
            e.ds_data, e.ds_lost = ds_data, lambda alone=False: sent.lost(True)
            return e
        P.try_out([build()])
        p.add_entity(build())
        if hasattr(world, "_last_scripted"):
            world._last_scripted = made
        if world.room_bits is not None:
            world.room_bits -= world.THING_BITS
        self.shines = True
        log.info("[MINE] the lamp on the hat shines")

    def take(self) -> None:
        self.producer.remove_entity(ENTITY)
        if self.world.room_bits is not None:
            self.world.room_bits += self.world.THING_BITS
        self.shines = False
        log.info("[MINE] the lamp on the hat is out")


def joined(server) -> MinerLight | None:
    """HOOK ds/server.py _join_windows, by name, after "mine"."""
    global _now
    _now = None
    if not on():
        return None
    _now = MinerLight(server)
    server.world.at(server.world.clock + LOOK, _now.look)
    return _now
