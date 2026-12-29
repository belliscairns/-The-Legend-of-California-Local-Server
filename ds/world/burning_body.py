"""Flame and light on the burning player's body (25 December 2026). NEW FORM: never sent to the game.

  ALTA_BURNING_BODY=flame,light,loop     1 is all three; one word at a time in a hidden run. Off: nothing is sent
Needs ALTA_THROWING (throwing.py is what sets the player on fire). The sign on the HUD is burning_sign.py's.

READ, reader/out/DR_BuffScript_Burning.txt: while the buff lasts, at the socket "Chest" of the body [4] the effect NS_Flame_Single and [5] a point
light: Intensity 22000, 2500 K, radius 800, MaxDrawDistance 8000, fade 6000, source radius 1; [2] the sound AAE_Sts_Burning_Lp.
That script has no number and was never recorded, so it cannot be sent. BUILT: a helper of its own (still_looks.py: script 2530 [5], 132 + 113),
as fires.py has beside a fire, which goes where the player goes.
OURS: the helper is moved with every message and is not fastened to the body, so it can be a step behind a running player; CHEST above the feet; it
stays a moment (AFTER) so that it does not go on and off between two looks of the fire. The light does not flicker (its function was never sent).
Numbers: entity 14656; announced 32614 and 32615."""
from __future__ import annotations

import logging

from . import still_looks
from .. import switches

log = logging.getLogger("ds.throwing")

SWITCH, WORDS = "ALTA_BURNING_BODY", ("flame", "light", "loop")
NUMBER, FIRST = 14656, 32614
FLAME = "/Game/3rdParty/sA_Megapack_v1/sA_StylizedAttacksPack/FX/NiagaraSystems/NS_Flame_Single"
LOOP = "/Game/Alta/Audio/Status/AAE_Sts_Burning_Lp"
CHEST, AFTER, LOOK = 115.0, 0.5, 0.25                    # OURS


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    if switches.is_on(said):
        return frozenset(WORDS)
    return frozenset(w.strip() for w in said.replace("+", ",").split(",")) & frozenset(WORDS)


class Flames:
    def __init__(self, world) -> None:
        self.world, self.producer, self.shows = world, world.producer, words()
        self.numbers = still_looks.Numbers(FIRST, (FLAME, LOOP))
        self.until, self.up, self.failed = 0.0, False, False

    def chest(self) -> tuple:
        x, y, z = self.world.player.position
        return x, y, z + CHEST

    def _entity(self, scripts: list, made: int):
        from . import own_shot, producer as P
        asset = P.ds_asset_id(own_shot.PARTS["flash"][0])
        e = P.Entity(entity_id=NUMBER, archetype="DR_OutroVFX", sync_mode=P.SYNC_REMOTE, appear_frame=made)
        e.bucket_mask = (1 << P.REPLICATION_DESIRE_BUCKET) | (1 << P.MOVEMENT_BUCKET)
        e.bucket_payloads[P.REPLICATION_DESIRE_BUCKET] = lambda frame: P.encode_replication_desire_bucket(
            asset, frame_offset=max(0, frame - made), guid=None)

        def place(frame):
            back = P.record_moved(e, (self.chest(), (0.0, 0.0, 0.0)), frame)
            return P.encode_movement_bucket(e.position, frame_offset=back, rotation=e.rotation)
        e.position, e.rotation, e.moved_frame = self.chest(), (0.0, 0.0, 0.0), made
        e.bucket_payloads[P.MOVEMENT_BUCKET] = place
        sent = P.SentOnce()

        def ds_data(frame):
            if not sent.due(frame):
                return None
            sent.note(frame)
            return P.encode_ds_data(scripts, P.DS_SYNC_REMOTE)
        e.ds_data, e.ds_lost = ds_data, lambda alone=False: sent.lost(True)
        return e

    def light_up(self) -> None:
        from . import producer as P, spawns
        world = self.world
        if NUMBER in self.producer.entities:             # the last one is still leaving
            return
        if world.room_bits is not None and world.used_bits(wild=False) + world.THING_BITS > world.room_bits:
            return
        paths = [p for word, p in (("flame", FLAME), ("loop", LOOP)) if word in self.shows]
        got = self.numbers.take("body", *paths)
        if got is None:
            raise ValueError("a number of ours means something else")
        try:
            lamp = still_looks.lamp(intensity=22000.0, radius=800.0, source=1.0, draw=8000.0, fade=6000.0) if "light" in self.shows else None
            scripts = still_looks.parts(got.get(FLAME), lamp, got.get(LOOP))
            made = max(1, self.producer.frame_index + 1, getattr(world, "_last_scripted", 0) + spawns.DS_FRAME_STEP)
            P.try_out([self._entity(scripts, made)])     # what is wrong with it shows here, not in a message
            self.producer.add_entity(self._entity(scripts, made))
        except Exception:
            self.numbers.give_back("body")
            raise
        if hasattr(world, "_last_scripted"):
            world._last_scripted = made
        if world.room_bits is not None:
            world.room_bits -= world.THING_BITS
        self.up = True

    def put_out(self) -> None:
        if self.up:
            self.up = False
            self.producer.remove_entity(NUMBER)
            if self.world.room_bits is not None:
                self.world.room_bits += self.world.THING_BITS
        self.numbers.give_back("body")

    def look(self) -> None:
        if _now is not self or self.world.producer is not self.producer or not self.up:
            return
        if self.world.clock >= self.until or self.world.health.current <= 0:
            self.put_out()
            return
        self.world.at(self.world.clock + LOOK, self.look)


_now: Flames | None = None


def burns(world, seconds: float) -> None:
    """HOOK throwing._scorch: the player lost health to flames, and burns for so long still."""
    me = _now
    if me is None or me.failed or world is not me.world or world.producer is not me.producer or world.health.current <= 0:
        return
    me.until = max(me.until, world.clock + max(0.0, seconds) + AFTER)
    if me.up:
        return
    try:
        me.light_up()
    except Exception as ex:  # noqa: BLE001 - the fire hurts all the same
        me.failed = True
        log.warning("[FIRE] no flame on the player: %s: %s", type(ex).__name__, ex)
        return
    if me.up:
        world.at(world.clock + LOOK, me.look)


def joined(server) -> Flames | None:
    """HOOK ds/server.py _join_windows, by name."""
    global _now
    if _now is not None:
        _now.numbers.clear()                             # of the join before
    _now = Flames(server.world) if words() else None
    return _now
