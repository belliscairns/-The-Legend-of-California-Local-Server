"""The bang and the flash of the player's own shot (ALTA_GUNFIRE_OWN=1). Off unless it is set: NOT SEEN in the game.

How the original does it (READ, DR_PlayerWeapon_Firearm): the weapon's script runs a part on the player (script 97) that watches
ShotCounter and plays the flash at the barrel and the weapon's sound. That part reads some thirty things of the weapon's own
entity (its sounds, its sights, its statistics), so the weapon's whole script has to run first. Not built.

GIVEN UP (22 December 2026): a copy of the bandits' gun script (138) on the player's own body, to be told "the sound and the flash
happened". READ: the game steps the scripts on its own body itself, whatever the server says of their states, and that script
starts with a bandit's animation and a mesh whose graph would be empty. Hidden run 234505 had it and crashed, but run 235940
without it crashed at the same place, so it is NOT shown that this was the cause. It stays out because of what was read.
RULE: do not hang a script that was made for somebody else on the player's body.

BUILT: the game has two small things of its own for "a sound, once, at a place" and "an effect, once, at a place":
DR_OutroSound (script 1174) and DR_OutroVFX (2530). Each has the action "play it where I stand" as the second of its two remote
actions, and the game runs a remote action when it is told that it happened: that is what was SEEN for the bandits' guns
(gunfire.py). They are things of their own, not on the body, and the game does not step them (Remote). One of each is made at the
first shot and from then on stands where the barrel is; every shot tells each of them once, with the weapon's sound and flash
as the value that goes with it.

A shot is told only when a message before this one has carried the helper with its script data (23 December 2026; before, the
first shot waited a fixed 0.2 s and a quick second one did not wait at all). INFERRED: an action in the very message that makes
the thing is not safe to rely on, the bandits' guns were always there long before they fired. A shot whose helpers do not
come within a second is not told.

With ALTA_GUN_BARREL=1 barrel.py does this at the real barrel and these two are not made (the bow, or a gun without a mesh: still these).
OURS: where the barrel is taken to be (MUZZLE, from the eye). The original uses the socket "barrel_end" of the weapon in the hand.
UNKNOWN until a run: whether a thing made of a bare recipe (no configured recipe, no Guid) is taken by the game.
What flies (ALTA_TRACER): tracer.py, called from here."""
from __future__ import annotations

import logging
import os

from . import gunfire
from . import producer as P
from .. import switches

log = logging.getLogger("ds.own_shot")

_CORE = "/Game/Alta/Gameplay/Core/Entities/"
# (recipe, root script, its variables in Remote form, which of them is the sound or the effect, entity number).
# READ, reader/out/DR_OutroSound.txt and DR_OutroVFX.txt: Socket, attachTo, Sound, ConsiderThirdPersonLocal; and
# EffectParams, OverrideRotation, OverrideScale, attachTo, Effect. The numbers 47 and 48 are used by nothing else
# (41 to 46 the weapons, 49 tracer.py, 50 and 51 the map, 52 to 57 craft_window.py, 59 and up the backpack).
PARTS = {"sound": (_CORE + "DR_OutroSound.DR_OutroSound", 1174, 4, 2, 47),
         "flash": (_CORE + "DR_OutroVFX.DR_OutroVFX", 2530, 5, 4, 48)}
HERE = gunfire.Actions(2, (1,))                      # of the two remote actions the second: "where I stand"
MUZZLE = (75.0, 14.0, -13.0)                         # OURS: units ahead of the eye, to the right of it, above it
WAITS = 1.0                                          # OURS: seconds a shot waits for its helpers to be in the game


def on() -> bool:
    return switches.on("ALTA_GUNFIRE_OWN")


def muzzle(combat) -> tuple:
    """Where the barrel ends, for a player who looks where `combat` says."""
    from .combat import _cross, _unit, facing
    ahead = facing(combat.pitch, combat.yaw)
    left = _unit(_cross(ahead, (0.0, 0.0, 1.0)))
    up = _unit(_cross(left, ahead))
    return tuple(e + a * MUZZLE[0] - l * MUZZLE[1] + u * MUZZLE[2] for e, a, l, u in zip(combat.eye(), ahead, left, up))


def helper(combat, recipe: str, script: int, members: int, number: int, appear: int, where=None):
    """(entity, its Gunfire) of a thing of its own that stands at the barrel and can be told that its second remote action
    happened. `where()` gives another place than the barrel. Raises when it cannot be made: no recorded layout, or the number is taken."""
    from . import script_state, sim, spawns, weapons
    world, shape = combat.world, None
    if weapons.recorded(script) is not None:                          # this also loads the game's dictionary
        shape = script_state.state_for(sim.ADIC_RECORDS[script], P.DS_SYNC_REMOTE)
    if shape is None or shape.get("var_members") != members:
        raise ValueError(f"no recorded shape with {members} variables for script {script}")
    if number in world.producer.entities or number in getattr(world, "_numbers", ()):
        raise ValueError(f"entity {number} is taken")
    asset = P.ds_asset_id(recipe)
    e = P.Entity(entity_id=number, archetype=recipe.rsplit(".", 1)[-1], sync_mode=P.SYNC_REMOTE, appear_frame=appear)
    e.bucket_mask = (1 << P.REPLICATION_DESIRE_BUCKET) | (1 << P.MOVEMENT_BUCKET)
    e.bucket_payloads[P.REPLICATION_DESIRE_BUCKET] = (
        lambda frame: P.encode_replication_desire_bucket(asset, frame_offset=max(0, frame - appear), guid=None))

    def place(frame):
        back = P.record_moved(e, (tuple(where() if where else muzzle(combat)), (combat.pitch, combat.yaw, 0.0)), frame)
        return P.encode_movement_bucket(e.position, frame_offset=back, rotation=e.rotation)
    e.bucket_payloads[P.MOVEMENT_BUCKET] = place
    gun = gunfire.Gunfire(HERE, {}, [{"id": 1, "script": script, "state": dict(shape, branch_value=0, var_values={})}], 0)
    sent = P.SentOnce()

    def ds_data(frame):
        if not sent.due(frame) and not gun.due(frame):
            return None
        sent.note(frame)
        return spawns.encode_ds_data(gun.told(frame), P.DS_SYNC_REMOTE, 0)

    def ds_lost(alone=False):
        gun.lost()
        sent.lost(True)
    e.ds_data, e.ds_lost = ds_data, ds_lost
    return e, gun


def make(combat, parts: dict, where=None) -> dict:
    """Puts helpers into the world, a few frames apart: {name: (recipe, script, members, its value, number)} ->
    {name: its Gunfire}. Raises when one of them cannot be made; then none is."""
    from . import spawns
    world, bits = combat.world, len(parts) * combat.world.THING_BITS
    if world.room_bits is not None and world.used_bits(wild=False) + bits > world.room_bits:
        raise ValueError(f"the messages have no room for {len(parts)} more things")
    # Not in the frame of another thing that brings script data, and the next thing not in theirs (sim.add_thing's rule).
    frame, made = max(1, world.producer.frame_index + 1, getattr(world, "_last_scripted", 0)), {}
    for step, (what, (recipe, script, members, _value, number)) in enumerate(parts.items(), 1):
        appear = frame + step * spawns.DS_FRAME_STEP
        P.try_out([helper(combat, recipe, script, members, number, appear, where)[0]])   # what is wrong with it shows here
        made[what] = helper(combat, recipe, script, members, number, appear, where)
    for entity, _gun in made.values():
        world.producer.add_entity(entity)
    if made and hasattr(world, "_last_scripted"):
        world._last_scripted = frame + len(made) * spawns.DS_FRAME_STEP
    if world.room_bits is not None:
        world.room_bits -= bits
    return {what: gun for what, (_entity, gun) in made.items()}


def there(world, numbers) -> bool:
    """A message before the next one has carried each of these things with its script data."""
    p = world.producer
    carried = getattr(p, "_data_frame", {})
    return all(n in p.entities and not p.entities[n].leaving and carried.get(n) is not None and carried[n] <= p.frame_index
               for n in numbers)


def when_there(world, numbers, do, what: str) -> None:
    """Does `do` as soon as the game has these helpers, at once when it has them already; never when they do not come."""
    until = world.clock + WAITS

    def look():
        if there(world, numbers):
            do()
        elif world.clock >= until:
            log.warning("[SHOT] %s is not told: its helpers did not reach the game within %.1f s", what, WAITS)
        else:
            world.at(world.clock, look)                               # the next step of the world
    look()


class OwnShot:
    """The two helpers of one player. `combat` knows where the eye is and where it looks."""

    def __init__(self, combat) -> None:
        self.combat, self.world = combat, combat.world
        self.guns: dict = {}                         # "sound" / "flash" -> its Gunfire
        self.dead = False                            # they could not be made: said once, then quiet
        self.told = 0                                # shots the game was told of

    def muzzle(self) -> tuple:
        return muzzle(self.combat)

    def _make(self) -> bool:
        """Both helpers come into the world, a few frames apart. False: they cannot be made."""
        try:
            self.guns = make(self.combat, PARTS)
        except Exception as ex:  # noqa: BLE001 - no bang is better than no shot
            log.warning("[SHOT] no bang and no flash of your own: %s: %s", type(ex).__name__, ex)
            self.dead = True
            return False
        log.info("[SHOT] the helpers for your own bang and flash are in the world (entities %s)",
                 ", ".join(str(PARTS[w][4]) for w in self.guns))
        return True

    def fired(self, key: str) -> None:
        """The weapon `key` went off just now."""
        from . import weapons
        from .inventory import AssetRef
        numbers = weapons.own_fire(key, getattr(getattr(self.combat, "anim", None), "pull", 1.0))
        if numbers is None or self.dead:
            return
        if not self.guns and not self._make():
            return

        def tell():
            frame = max(1, self.world.producer.frame_index + 1)
            for what, number in zip(("sound", "flash"), numbers):
                if number is not None:
                    gun = self.guns[what]
                    gun.values[PARTS[what][3]] = AssetRef(number)
                    gun.fire(frame, 0, 0, 0.0)
            self.told += 1
        when_there(self.world, [PARTS[what][4] for what in self.guns], tell, "the bang of " + key)


def fired(combat, key: str) -> None:
    """Called for every shot of the player (combat.Combat.fire). Never raises."""
    from . import barrel                             # ALTA_GUN_BARREL: at the barrel of the gun in the hand
    if not barrel.shoot(combat, key) and on():
        try:
            if getattr(combat, "own_shot", None) is None:
                combat.own_shot = OwnShot(combat)
            combat.own_shot.fired(key)
        except Exception as ex:  # noqa: BLE001
            log.error("[SHOT] the bang could not be told: %s: %s", type(ex).__name__, ex)
    from . import tracer
    tracer.fired(combat, key)                        # ALTA_TRACER: what flies. Reads its own switch, never raises
    from . import bullet_holes
    bullet_holes.fired(combat, key)                  # ALTA_BULLET_HOLES: the mark on the wall. Never raises
