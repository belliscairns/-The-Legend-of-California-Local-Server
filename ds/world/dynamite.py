"""The explosion of a stick of dynamite, for throwing.py (note 37: "dynamite no explosion but does throw and work just no
explosion", 26 December 2026). OFF BY DEFAULT, NOT SEEN IN A GAME YET.

  ALTA_DYNAMITE=real    (or 1) the stick is the game's own thing: its sparks and its hiss while the fuse burns, its explosion.
                        When it cannot be made (no room in the messages) that throw is as with "burst"
  ALTA_DYNAMITE=burst   OURS: the stick stays the plain mesh it is today and the game's effect of an exploding barrel is played
                        where it goes off, by the helper that shows a fire bomb's burst. Needs ALTA_THROW with "fx". At the first
                        throw it is played once far under the ground, so that the game has it loaded (throwing._load_blast)

MEASURED (the owner's run of 26 December, 23:29:59): the stick was thrown, went off, hurt by the distance and its bang was told.
No effect was sent: throwing.py had none to send. The stick had no sparks and no hiss either.

READ (emulator_out/swarm4/game-side/reader/out/DR_DynamiteProjectile.txt). The thing that flies has a script of its own:
- while the fuse burns ([7], bit 4 is off): the stick ([8]), P_DynamiteFuseSparks on it ([9]), Play_Wpn_Dynamite_Fuse_Start ([10]);
- when it is over (bit 4 on) all three are gone and three remote actions happen at ExplodeLoc: 0 the effect P_ky_explosion, 1 the
  bang, 2 a push for loose pieces. The thing itself goes 3 s later ([11], [26]).
- The effect is of the old kind (Cascade), which the helpers of own_shot.py (DR_OutroVFX) cannot play: only this script can.

BUILT: that script on an entity with the thing's own recipe, Remote, so that the game steps nothing and is told what happens. It
has no number in the game's dictionary: it is announced (12918). Its layout was never recorded; LAYOUT is worked out from the
script's file by the rules downed.py uses, which gave the recorded one for DR_Dynamite, DR_ExplodingBarrel and DR_OutroVFX.
The bang stays with sound.py, where the game has it already; without "fx" in ALTA_THROW it is this script's action 1.
Left out: the push for loose pieces. It needs ExplosiveData, a record that was never sent, and the server has no loose pieces."""
from __future__ import annotations

import logging

from . import producer as P
from .. import switches

log = logging.getLogger("ds.throw")

RECIPE = "/Game/Alta/Gameplay/Weapons/Dynamite/DR_DynamiteProjectile.DR_DynamiteProjectile"
SCRIPT = RECIPE + ":RootScript_Compiled"             # its number: throwing.SCRIPTS
_STRUCT = "14d394fa0"
LAYOUT = {"branch_bits": 12, "branch_value": 0, "var_type": 47, "var_members": 4,
          "var_kinds": [(112, _STRUCT), (12, _STRUCT), (12, _STRUCT), (4, _STRUCT)]}
EXPLODES_AT, SCENE, SHOOTER = 1, 2, 3                # its variables; 0 is ExplosiveData, for the push alone
BURNS, OVER = 1 << 0, 1 << 0 | 1 << 4                # [0] "Implement in"; [7] the fuse's wait is over
MESH_STATE = 8                                       # the sparks and the hiss hang on what this state makes
ACTIONS, FLASH, BANG = 3, 0, 1                       # its remote actions
STAYS = 3.0                                          # READ [11]: seconds the thing is still there after it went off
TURNS = -720.0, 15.0, 15.0                           # READ, Rot: degrees a second in pitch, yaw and roll; 0 when it lies ([5], [6])
ENTITIES = range(9170, 9180)                         # kept.py marks 9000 to 9499 as used; nothing else in ds/ has these
EFFECT = "/Game/Alta/VFX/Particles/Weapon/NS_ExplodingBarrel"       # for "burst"


def word() -> str:
    """"real", "burst" or "" (off)."""
    said = switches.text("ALTA_DYNAMITE").strip().lower()
    return "real" if said in ("1", "on", "yes", "true", "real") else "burst" if said == "burst" else ""


def rests_after(path: list, step: float) -> float:
    """After how many seconds the stick lies still. `path`: where it is, every `step` seconds."""
    last = len(path) - 1
    while last > 0 and path[last - 1] == path[-1]:
        last -= 1
    return last * step


class Stick:
    """One stick that burns, goes off and is gone. `number`: the announced number of its script."""

    def __init__(self, world, number: int, entity: int, path: list, step: float, yaw: float, shooter: int) -> None:
        from . import gunfire
        from .barrel import Told
        from .inventory import EntityRef
        from .script_state import state_for
        self.world, self.producer, self.entity = world, world.producer, entity
        self.path, self.step, self.yaw, self.began = path, step, yaw, world.clock
        self.spins = rests_after(path, step)
        state = dict(state_for(P.ds_asset_id(SCRIPT), P.DS_SYNC_REMOTE) or LAYOUT, branch_value=BURNS, var_values={})
        values = {SCENE: P.NodeHandle(entity, 1, MESH_STATE)}
        if shooter:
            values[SHOOTER] = EntityRef(shooter)
        self.state, self.sent, self.bits = state, Told(), 0
        self.gun = gunfire.Gunfire(gunfire.Actions(ACTIONS, (FLASH,)), values, [{"id": 1, "script": number, "state": state}], 0)

    def where(self) -> tuple:
        t = self.world.clock - self.began
        turned = min(t, self.spins)
        pitch, yaw, roll = (rate * turned for rate in TURNS)
        return self.path[min(len(self.path) - 1, int(t / self.step))], (pitch % 360.0, self.yaw + yaw, roll)

    def thing(self, appear: int) -> P.Entity:
        e = P.Entity(entity_id=self.entity, archetype="DR_DynamiteProjectile", sync_mode=P.SYNC_REMOTE, appear_frame=appear)
        e.bucket_mask = (1 << P.REPLICATION_DESIRE_BUCKET) | (1 << P.MOVEMENT_BUCKET)
        asset = P.ds_asset_id(RECIPE)
        e.bucket_payloads[P.REPLICATION_DESIRE_BUCKET] = (
            lambda frame: P.encode_replication_desire_bucket(asset, frame_offset=max(0, frame - appear), guid=None))

        def place(frame):
            (e.position, e.rotation), e.moved_frame = self.where(), frame
            return P.encode_movement_bucket(e.position, frame_offset=0, rotation=e.rotation)
        e.bucket_payloads[P.MOVEMENT_BUCKET] = place
        e.ds_data, e.ds_lost = self.data, self.lost
        return e

    def data(self, frame: int):
        from . import spawns
        if not (self.gun.due(frame) or self.sent.due(frame)):
            return None
        self.sent.due(frame)
        return spawns.encode_ds_data(self.gun.told(frame), P.DS_SYNC_REMOTE, 0)

    def lost(self, *_alone) -> None:
        self.gun.lost()
        self.sent.changed()

    def goes_off(self, place, loud: bool) -> None:
        """The fuse is over: the stick, its sparks and its hiss end, and the explosion is shown there. `loud`: its bang too."""
        from . import gunfire, own_shot
        from .animals import Vector

        def tell():
            if self.world.producer is not self.producer:         # a new join has begun meanwhile
                return
            self.state["branch_value"] = OVER
            self.gun.values[EXPLODES_AT] = Vector(tuple(float(v) for v in place))
            self.gun.actions = gunfire.Actions(ACTIONS, (FLASH, BANG) if loud else (FLASH,))
            self.sent.changed()
            self.gun.fire(max(1, self.world.producer.frame_index + 1), 0, 0, 0.0)
            log.info("[THROW] the game is told to show the explosion (entity %d)", self.entity)
        own_shot.when_there(self.world, [self.entity], tell, "the explosion of dynamite")

    def gone(self) -> None:
        if self.world.producer is not self.producer:
            return
        self.producer.remove_entity(self.entity)
        if self.world.room_bits is not None:
            self.world.room_bits += self.bits


def put(world, number: int, path: list, step: float, yaw: float, turn: int) -> Stick:
    """A burning stick comes into the world. `turn`: the how manieth it is, so that a number that was just used waits longest.
    Raises when it cannot be made, or when the messages have no room."""
    from . import spawns
    free = [n for k in range(len(ENTITIES)) if (n := ENTITIES[(turn + k) % len(ENTITIES)]) not in world.producer.entities]
    if not free:
        raise ValueError("all its numbers are in use")
    shooter = getattr(world.player, "entity_id", 0) or 0
    appear = max(1, world.producer.frame_index + 1, getattr(world, "_last_scripted", 0) + spawns.DS_FRAME_STEP)

    def build() -> tuple:
        stick = Stick(world, number, free[0], path, step, yaw, shooter)
        return stick, stick.thing(appear)
    P.try_out([build()[1]])                                  # what is wrong with it shows here, not in a message
    if world.room_bits is not None and world.used_bits(wild=False) + world.THING_BITS > world.room_bits:
        raise ValueError("the messages have no room for it")
    stick, thing = build()
    world.producer.add_entity(thing)
    if hasattr(world, "_last_scripted"):
        world._last_scripted = appear
    if world.room_bits is not None:
        stick.bits = world.THING_BITS
        world.room_bits -= stick.bits
    return stick
