"""The flash, the bang and the streak of a shot at the barrel of the gun one sees (ALTA_GUN_BARREL). Off unless it is set.

  ALTA_GUN_BARREL=1             both          ALTA_GUN_BARREL=flash | streak          only one of them

Why they were in the wrong place: own_shot.py plays the effects at a place in the WORLD that the server reckons from the eye
(MUZZLE, our own numbers). The gun in the hands is drawn by the game, hangs on the arms, sways, kicks and is aimed; the server
knows none of that, and its place is late by the way there and back as well.

How the original does it (READ, emulator_out/swarm4/game-side/reader/out):
- Flash and bang: DR_PlayerWeapon_Firearm, part RootScript_Proxy11 ("client-only firing details"), actions 4 and 16: the effect
  VFX.MuzzleFlash and the sound hang on ^^MeshHandle, the weapon's mesh in the hand, at its socket "barrel_end" (a gun with
  MuzzleFlashFromDifferentBarrels, the double barrelled shotgun: "barrel_end_0", "barrel_end_1" by the rounds left), and
  "can mimic": the first-person copy of the gun gets them too.
- Streak: DR_Component_BasicProjectile (script 22), state 56: TrailVFX from "Beam Start", which is where the socket of the
  weapon's mesh is when the effect begins (InitialSceneHandle, InitialSceneSocket), to "Beam End", the flying thing itself.
  A second after it hit something it is gone (DurationAfterImpact).

BUILT: those two scripts themselves, on helpers of their own (entities 9160 to 9164), Remote, so the game does not step them and
the server says what they do. The part Proxy11 has no number in the game's dictionary: it is announced as 13300. The mesh in the
hand is named by a node handle, as the drawn bow's arrow does (bow.py, SEEN): the GAME finds the barrel, in every view, every frame.
own_shot.py and tracer.py keep what this does not do (the bow, a gun without a mesh in the hand) and take over when it cannot be made.

SEEN (runs 015338, 015855, 022202, 023120): the flash at the muzzle of revolver, repeater, lever and bolt rifle, both shotguns; from the
hip, aimed, looking down; it stays on the gun that kicks. The streak is a thin pale trail of smoke, hardly to be seen in daylight.
A fifth helper (9164) plays every effect once under the ground beforehand: an effect is loaded when it is first shown, and the
first flash of a game was over before that.

OURS: three streaks at a time; a shotgun has one, down the middle (the original: one for each pellet)."""
from __future__ import annotations

import logging
import math
import os
import re

from . import own_shot
from . import producer as P
from .. import switches

log = logging.getLogger("ds.barrel")

PART = "/Game/Alta/Gameplay/Weapons/DR_PlayerWeapon_Firearm.DR_PlayerWeapon_Firearm:RootScript_Proxy11_Compiled"
PART_NUMBER = 13300                                  # announced, ANNOUNCING_NUMBERS.md
PART_SHAPE = 3, 9                                    # branch bits, variables in Remote form (recorded in the game)
LOADED, VFX, MESH, SOUND, MOST, AIMS = 0, 1, 3, 4, 5, 8       # AmmoLoadedStack, VFX, MeshHandle, FiringWeaponSoundOverride, AmmoMax, ads
ACTIONS, FLASH_ACTION, BANG_ACTION = 6, 0, 5         # its remote actions: how many, the flash, the weapon's sound
WEAPON_VFX, WEAPON_VFX_MEMBERS = 762, 6              # STU_WeaponVFX: 0 MuzzleFlash, 1 MuzzleFlashFromDifferentBarrels
MANY_BARRELS = ("shotgun_double_barrel",)            # READ: the one recipe with MuzzleFlashFromDifferentBarrels
FLASH_NUMBER = 9160

BULLET, BULLET_SHAPE = 22, (50, 17)
DATA, SOCKET, FROM, HANDLE, SHOOTER, HIT = 0, 2, 7, 8, 15, 16           # ProjectileData ... AnyImpact, Remote form
PROJECTILE, PROJECTILE_MEMBERS, TRAIL = 625, 34, 9   # STU_ProjectileSettings, TrailVFX
FLIES = 1 << 0 | 1 << 1 | 1 << 34                    # power, implemented, state 55: the trail shows
LANDED = FLIES | 1 << 33                             # state 54: AnyImpact
STREAK_NUMBERS = (9161, 9162, 9163)
WARM_NUMBER, WARM_SCRIPT, WARM_SHAPE, WARM_EFFECT = 9164, 2530, (5, 5), 4      # DR_OutroVFX as own_shot.py uses it (SEEN)
WARM_BELOW, WARM_FIRST, WARM_GAP = 3000.0, 1.0, 0.6  # OURS: units under the player; seconds until the first, between two
LINGERS = 1.0                                        # READ: DurationAfterImpact of the guns
RECIPE = own_shot.PARTS["flash"][0]                  # DR_OutroVFX: a small thing without a body, SEEN to be taken


def parts() -> frozenset:
    said = switches.text("ALTA_GUN_BARREL").strip().lower()
    if said in ("1", "on", "yes", "true", "all"):
        return frozenset(("flash", "streak"))
    return frozenset(w for w in re.split(r"[,+ ]+", said) if w in ("flash", "streak"))


def announce() -> bool:
    asset = P.ds_asset_id(PART)
    return P.ANNOUNCED.setdefault(PART_NUMBER, asset) == asset


def shape_of(asset: int, want: tuple) -> dict:
    """The recorded Remote shape of a script; raises when it is not the one this was written for."""
    from .script_state import state_for
    shape = state_for(asset, P.DS_SYNC_REMOTE)
    if shape is None or (shape["branch_bits"], shape["var_members"]) != want:
        raise ValueError(f"no recorded shape {want} for script {asset:016x}")
    return shape


def thing(number: int, appear: int, where, data, lost) -> P.Entity:
    """A small thing of its own that stands `where()` = (place, (pitch, yaw, roll)) says."""
    e = P.Entity(entity_id=number, archetype="DR_OutroVFX", sync_mode=P.SYNC_REMOTE, appear_frame=appear)
    e.bucket_mask = (1 << P.REPLICATION_DESIRE_BUCKET) | (1 << P.MOVEMENT_BUCKET)
    asset = P.ds_asset_id(RECIPE)
    e.bucket_payloads[P.REPLICATION_DESIRE_BUCKET] = (
        lambda frame: P.encode_replication_desire_bucket(asset, frame_offset=max(0, frame - appear), guid=None))

    def place(frame):
        back = P.record_moved(e, tuple(where()), frame)
        return P.encode_movement_bucket(e.position, frame_offset=back, rotation=e.rotation)
    e.bucket_payloads[P.MOVEMENT_BUCKET] = place
    e.ds_data, e.ds_lost = data, lost
    return e


class Told:
    """Script data that goes out again after every change, and when the newest of it was lost."""

    def __init__(self) -> None:
        self.frame: int | None = None                # the message that carries the newest; None: still to be sent

    def changed(self, *_lost) -> None:
        self.frame = None

    def due(self, frame: int) -> bool:
        if self.frame not in (None, frame):
            return False
        self.frame = frame
        return True


class Flash:
    """The helper with the weapon's own part for a shot."""

    def __init__(self) -> None:
        from . import gunfire
        self._gun(PART_NUMBER, shape_of(P.ds_asset_id(PART), PART_SHAPE),
                  gunfire.Actions(ACTIONS, (FLASH_ACTION, BANG_ACTION)))

    def _gun(self, script: int, shape: dict, actions) -> None:
        from . import gunfire
        self.gun = gunfire.Gunfire(actions, {}, [{"id": 1, "script": script, "state": dict(shape, branch_value=0, var_values={})}], 0)
        self.sent = Told()

    def data(self, frame: int):
        from . import spawns
        if not (self.gun.due(frame) or self.sent.due(frame)):
            return None
        self.sent.due(frame)
        return spawns.encode_ds_data(self.gun.told(frame), P.DS_SYNC_REMOTE, 0)

    def lost(self, *_alone) -> None:
        self.gun.lost()
        self.sent.changed()


class Warm(Flash):
    """Plays each effect once deep under the player, where nobody sees it. The game loads an effect when it is first shown and
    a flash is over by then: the first shot of a game had none (SEEN, run 015338)."""

    def __init__(self, combat) -> None:
        from . import sim
        self._gun(WARM_SCRIPT, shape_of(sim.ADIC_RECORDS[WARM_SCRIPT], WARM_SHAPE), own_shot.HERE)
        self.combat = combat

    def place(self) -> tuple:
        x, y, z = self.combat.eye()
        return (x, y, z - WARM_BELOW), (0.0, 0.0, 0.0)


class Streak:
    """One bullet that flies, or waits at the barrel for the next shot."""

    def __init__(self, world) -> None:
        from . import sim
        self.world, self.sent = world, Told()
        self.shape = shape_of(sim.ADIC_RECORDS[BULLET], BULLET_SHAPE)
        self.way, self.began, self.bits, self.values, self.turn = None, 0.0, 0, {}, 0

    def place(self) -> tuple | None:
        """(place, turned) while it flies or lies where it hit; None: nothing to do."""
        if self.way is None:
            return None
        t = self.world.clock - self.began
        return self.way.shown(t), (*self.way.turned(t), 0.0)

    def fly(self, way, values: dict) -> None:
        self.turn += 1
        turn, self.way, self.began = self.turn, way, self.world.clock
        if self.bits:                                # still busy with an older shot: the trail begins anew only when its
            self._say(0, {})                         # state was off in between (READ: the socket's place is taken once)

        def up() -> None:
            if self.turn != turn or self.bits:
                return
            if self.sent.frame is None:              # no message has carried "off" yet
                self.world.at(self.world.clock, up)
            else:
                self._say(FLIES, values)
        up()

        def then(after: float, do) -> None:
            self.world.at(self.began + after, lambda: do() if self.turn == turn else None)
        then(max(0.05, way.seconds), lambda: self._say(LANDED, {**values, HIT: True}))
        then(max(0.05, way.seconds) + LINGERS, self.rest)

    def rest(self) -> None:
        self.way = None
        self._say(0, {})

    def _say(self, bits: int, values: dict) -> None:
        self.bits, self.values = bits, values
        self.sent.changed()

    def data(self, frame: int):
        from . import spawns
        if not self.sent.due(frame):
            return None
        state = dict(self.shape, branch_value=self.bits, var_values=dict(self.values))
        return spawns.encode_ds_data([{"id": 1, "script": BULLET, "state": state}], P.DS_SYNC_REMOTE, 0)


class Barrel:
    """The helpers of one player's shots. `combat` knows the weapon in the hand, the eye and the look."""

    def __init__(self, combat) -> None:
        self.combat, self.world = combat, combat.world
        self.flash: Flash | None = None
        self.streaks: list[Streak] = []
        self.dead: set = set()                       # what could not be made: said once, then the old way
        self.warm: Warm | None = None
        self.warmed: set = set()                     # effects the game has shown once, or will in a moment
        self.warm_at = 0.0                           # when the next one may be played
        self.shown = None                            # the weapon whose flash and bang the game was told already
        self.ready = None                            # (weapon, switches) for which look() has nothing left to do

    def _idle(self) -> tuple:
        return own_shot.muzzle(self.combat), (self.combat.pitch, self.combat.yaw, 0.0)

    def body(self) -> int:
        return getattr(self.combat.anim, "mesh_owner", 0)

    def mesh(self):
        """The node of the weapon's mesh in the hand; None when there is none."""
        from .weapons import MESH_STATE
        number, owner = getattr(self.combat.anim, "mesh_instance", 0), self.body()
        return P.NodeHandle(owner, number, MESH_STATE) if number and owner else None

    # -- into the world --
    def make(self, what: str) -> bool:
        """The helpers for the flash or for the streaks come into the world, some frames apart."""
        if what in self.dead:
            return False
        if {"flash": self.flash, "streak": self.streaks, "warm": self.warm}[what]:
            return True
        try:
            if what == "flash" and not announce():
                raise ValueError(f"number {PART_NUMBER} is taken by something else")
            self._add(what)
        except Exception as ex:  # noqa: BLE001 - the old way is better than no shot
            log.warning("[SHOT] no %s at the barrel: %s: %s", what, type(ex).__name__, ex)
            self.dead.add(what)
            return False
        log.info("[SHOT] the helpers for the shots (%s) are in the world", what)
        return True

    def _add(self, what: str) -> None:
        from . import spawns, weapons
        weapons.recorded(BULLET)                     # loads the game's dictionary
        weapons.recorded(WARM_SCRIPT)
        world, numbers = self.world, {"flash": (FLASH_NUMBER,), "streak": STREAK_NUMBERS, "warm": (WARM_NUMBER,)}[what]
        taken = [n for n in numbers if n in world.producer.entities]          # (kept.py marks 9000 to 9499 as used in any case)
        if taken:
            raise ValueError(f"the numbers {taken} are taken")
        bits = len(numbers) * world.THING_BITS + (100 if what == "flash" else 0)      # 100: the announced number
        if world.room_bits is not None and world.used_bits(wild=False) + bits > world.room_bits:
            raise ValueError("the messages have no room for them")
        frame = max(1, world.producer.frame_index + 1, getattr(world, "_last_scripted", 0))

        def build():
            helpers = ([Flash()] if what == "flash" else [Warm(self.combat)] if what == "warm" else
                       [Streak(world) for _ in numbers])
            made = [thing(n, frame + step * spawns.DS_FRAME_STEP,
                          (lambda h=h: getattr(h, "place", lambda: None)() or self._idle()), h.data,
                          getattr(h, "lost", None) or h.sent.changed)
                    for step, (n, h) in enumerate(zip(numbers, helpers), 1)]
            return helpers, made
        P.try_out(build()[1])                        # what is wrong with them shows here
        helpers, made = build()
        for entity in made:
            world.producer.add_entity(entity)
        if hasattr(world, "_last_scripted"):
            world._last_scripted = frame + len(numbers) * spawns.DS_FRAME_STEP
        if world.room_bits is not None:
            world.room_bits -= bits
        if what == "flash":
            self.flash, self.shown = helpers[0], None
        elif what == "warm":
            self.warm, self.warm_at = helpers[0], world.clock + WARM_FIRST
        else:
            self.streaks = helpers

    def _loads(self, key: str) -> dict | None:
        """The values that do not change from shot to shot: this weapon's flash and bang. None: it has none of its own."""
        from . import weapons
        from .inventory import AssetRef, StructOf
        numbers = weapons.own_fire(key)
        if numbers is None or numbers[1] is None:
            return None
        flash = _test("flash", key) or numbers[1]
        vfx = {0: AssetRef(flash), 1: key in MANY_BARRELS}
        return {VFX: StructOf(WEAPON_VFX, WEAPON_VFX_MEMBERS, vfx), SOUND: AssetRef(numbers[0]),
                MOST: float(weapons.WEAPONS[key].rounds)}

    def look(self) -> None:
        """With a gun in the hand the helpers are made ready, so that the first shot does not wait for them, and the game
        knows (and can load) its flash and its bang before they are needed."""
        anim = self.combat.anim
        key = getattr(anim, "slots", {}).get(getattr(anim, "slot", 0))
        if not key or self.mesh() is None or self.world.player is None:
            return
        from . import tracer
        want = parts()
        now = key, want, tracer.parts()
        if self.ready == now:                        # every input of the player comes here: the names are looked up only once
            return
        values = self._loads(key)
        if values is None:
            self.ready = now
            return
        if "flash" in want and self.make("flash") and self.shown != key:
            self.shown = key
            self.flash.gun.values = values
            self.flash.sent.changed()
        if "streak" in want:
            self.make("streak")
        if self._warm_up(values[VFX].values[0].netid, want):
            self.ready = now

    def _warm_up(self, flash: int, want: frozenset) -> bool:
        """The effects a shot of this gun will need, one after the other, see Warm. -> True: nothing is left to do."""
        from . import people, tracer
        from .inventory import AssetRef
        effects = [flash] if "flash" in want else []
        if "streak" in want:
            effects.append(people.number_of(tracer.TRACER))
        if "impact" in tracer.parts():
            effects += [tracer.SOIL, tracer.BLOOD]
        cold = [e for e in effects if e and e not in self.warmed]
        if not cold or not self.make("warm"):
            return True
        if self.world.clock < self.warm_at or not own_shot.there(self.world, [WARM_NUMBER]):
            return False
        self.warmed.add(cold[0])
        self.warm_at = self.world.clock + WARM_GAP
        self.warm.gun.values = {WARM_EFFECT: AssetRef(cold[0])}
        self.warm.gun.fire(max(1, self.world.producer.frame_index + 1), 0, 0, 0.0)
        return False

    # -- a shot --
    def shoot(self, key: str) -> bool:
        """The flash and the bang. -> False: not told, the old way has to do it."""
        from .inventory import Optional_, item_stack
        values, mesh = self._loads(key), self.mesh()
        if values is None or mesh is None or not self.make("flash"):
            return False
        anim, gun = self.combat.anim, self.flash.gun
        values[MESH], values[AIMS] = mesh, bool(anim.aiming)
        left = anim.rounds.get(anim.slot, 0)
        if left:
            values[LOADED] = Optional_(item_stack(0, left, picked_up=False))

        def tell():
            gun.values, self.shown = values, key
            gun.fire(max(1, self.world.producer.frame_index + 1), 0, 0, 0.0)
        own_shot.when_there(self.world, [FLASH_NUMBER], tell, "the bang of " + key)
        return True

    def streak(self, way, handle, shooter: int, what: str) -> bool:
        """A streak from the barrel of `handle` along `way` (tracer.Flight). -> False: not told."""
        from . import people, tracer
        from .animals import Vector
        from .inventory import AssetRef, EntityRef, StructOf
        effect, socket = people.number_of(tracer.TRACER), _word("barrel_end")
        if handle is None or effect is None or socket is None or not self.make("streak"):
            return False
        # The one that waits longest; when all are busy, the oldest shot gives way.
        one = min(self.streaks, key=lambda s: (s.way is not None, s.began))
        number = STREAK_NUMBERS[self.streaks.index(one)]
        effect = _test("streak", what) or effect
        if _test("shooter", what):
            shooter = _test("shooter", what)
        if _test("slow", what):
            way = tracer.Flight(way.eye, way.barrel, way.ahead, float(_test("slow", what)), 1.0, None)
        values = {DATA: StructOf(PROJECTILE, PROJECTILE_MEMBERS, {TRAIL: AssetRef(effect)}), SOCKET: P.Text(socket),
                  FROM: Vector(way.barrel), HANDLE: handle, SHOOTER: EntityRef(shooter)}
        own_shot.when_there(self.world, [number], lambda: one.fly(way, values), "the streak of " + what)
        return True


def _test(what: str, key: str) -> int:
    """Only for test runs: ALTA_GUN_BARREL_TEST="streak:pistol_double_action:1603,flash:rifle_bolt_action:1603" plays another
    effect (dictionary number; 1603 is a torch's fire, which lasts) with that gun. 0: nothing asked."""
    for one in switches.text("ALTA_GUN_BARREL_TEST").split(","):
        said = one.strip().split(":")
        if len(said) == 3 and said[:2] == [what, key]:
            return int(said[2])
    return 0


def _word(text: str) -> int | None:
    from .body_anim import dictionary_number
    return dictionary_number(text)


def of(combat) -> Barrel:
    if getattr(combat, "barrel", None) is None:
        combat.barrel = Barrel(combat)
    return combat.barrel


def look(combat) -> None:
    """Called with every input of the player (combat.Combat.feed_input). Never raises."""
    if not parts():
        return
    try:
        of(combat).look()
    except Exception as ex:  # noqa: BLE001
        log.error("[SHOT] the barrel could not be made ready: %s: %s", type(ex).__name__, ex)


def shoot(combat, key: str) -> bool:
    """own_shot.fired asks: does this do the flash and the bang of the shot? Never raises."""
    try:
        return "flash" in parts() and of(combat).shoot(key)
    except Exception as ex:  # noqa: BLE001
        log.error("[SHOT] no flash at the barrel: %s: %s", type(ex).__name__, ex)
        return False


def streak(combat, key: str, way) -> bool:
    """tracer.Tracer._beam asks: does this show the streak of the player's shot? Never raises."""
    try:
        return "streak" in parts() and of(combat).streak(way, of(combat).mesh(), of(combat).body(), key)
    except Exception as ex:  # noqa: BLE001
        log.error("[SHOT] no streak from the barrel: %s: %s", type(ex).__name__, ex)
        return False


def gun_of(gun):
    """The node of the mesh in a bandit's hands: his gun script (gunfire.Gunfire) names it itself. None for a bow."""
    if gun.actions.flash is None:
        return None
    values = gun.instances[gun.at]["state"].get("var_values") or {}
    return next((v for v in values.values() if isinstance(v, P.NodeHandle)), None)


def bandit(combat, number: int, gun, start, ahead, speed: float, hit) -> None:
    """A bandit's bullet (bandits.Bandits.fire): from the gun in his hands (`gun`: his gunfire.Gunfire). `hit`: combat.Hit
    or None. Never raises."""
    if "streak" not in parts():
        return
    try:
        from . import tracer
        handle, seconds = gun_of(gun), hit.after if hit else None
        if handle is None:                           # a bow has no streak
            return
        if seconds is None:                          # until the ground, or out of sight
            step = min(0.05, 500.0 / speed)
            far, seconds, t = tracer.Flight(start, start, ahead, speed, tracer.FAR / speed, None), tracer.FAR / speed, 0.0
            while combat.ground is not None and t < far.seconds:
                t += step
                x, y, z = far.at(t)
                low = combat.ground(x, y)
                if low is not None and z < low:
                    seconds = tracer.down(far, combat.ground, t - step, t)
                    break
            from . import cover                      # ALTA_COVER
            stop = cover.stop(combat, start, ahead, speed, seconds)
            seconds = stop[0] if stop else seconds
        of(combat).streak(tracer.Flight(start, start, ahead, speed, max(0.0, seconds), None), handle, number, "a bandit")
    except Exception as ex:  # noqa: BLE001
        log.error("[SHOT] no streak of a bandit: %s: %s", type(ex).__name__, ex)
