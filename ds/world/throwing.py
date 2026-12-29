"""Thrown weapons: four tomahawks, the kunai, two fire bombs, dynamite, and the throw of both spears (ALTA_THROW).

  ALTA_THROW=1            the logic, with chat lines. A tomahawk or spear that can be taken again lies there as the sack of
                          dropped things (the form that was SEEN drawn, run 162121). Nothing else new is sent.
  ALTA_THROW=mesh         also the thing itself, flying and lying, with its own mesh. The meshes have no number in the game's
                          dictionary, so each is announced (producer.ANNOUNCED, 12900 to 12906). An announced mesh in this
                          form (script 36) was SEEN for the coffin (run 051044); these seven were not.
  ALTA_THROW=fx           also the bang of dynamite, and the burst and the sound of a fire bomb, by two helpers of the kind
                          the player's own shot uses (own_shot.py, SEEN, run 012614). Their assets are announced too.
  ALTA_THROW=hand         also the tomahawk in the left hand until it leaves it: a second copy of script 450 (weapons.py).
  ALTA_THROW=arm          also the arm that throws: the words Throw1 and Throw2, by turns, as HandState of script 9 for 0.1 s
                          (READ DR_PlayerAnimation 20, 21, 158, 159). Announced (12916, 12917), as "Bandage" was (SEEN, run 065220).
  ALTA_THROW=all          all of them; parts go together with commas: ALTA_THROW=mesh,fx
The explosion of dynamite as it is seen, and its burning fuse, have a switch and a file of their own: ALTA_DYNAMITE, dynamite.py.
Off unless it is set. Needs ALTA_COMBAT=1 (the damage is combat.Combat.strike). Whether it is on at all is read at the join
(from_env); which parts are on is read at each use.

READ 23 December 2026 from the game's printed scripts (emulator_out/swarm4/game-side/reader/out):
- WHICH KEY. DR_Thrower (script 185, on the player's body) state 7: Logical Input IA_DamageItem. That is bit 15 of the buttons
  and the key E (input_actions.json). It throws what is in the AUXILIARY weapon slot (state 2), when the player is alive,
  carries nobody, and the slot's cooldown is over (states 5 and 6).
- THE GAME SENDS NOTHING ELSE: no message for a throw, only that button and where the player looks, as for a shot.
- TIMES. From the key: 4/30 s, then the item is told "Throw" (action 33); it waits its DelayBeforeProjectileFires and flies
  (DR_WeaponComponent_Throwable states 4, 5, 13 to 15). At 7/30 s the slot gets its cooldown: the item's Cooldown times
  (1 + the stat ThrownWeaponCDMult), states 22, 26, 34. One of the stack is taken (Throwable part "Throw", action 3).
- THE FLIGHT is the game's ordinary projectile (DR_Component_BasicProjectile): from the thrower's head, where he looks, at
  the item's Speed, pulled down by its Gravity (980 for all). Damage: ProjectileSettings.Damage, times the falloff between
  FalloffRangeStart and FalloffRangeEnd (6000 and 8000 when the item names none: action 92), damage type "Thrown".
  The head: CritMultiBonus = 1 + the stats HeadshotMulti and HeadshotMulti_Thrown of item and thrower (state 15).
- STICKING AND TAKING AGAIN. It sticks (StickToTarget) and stays DurationAfterImpact seconds. 0.5 s after the impact
  (state 16) and 0.1 s more (state 19) it gets DR_Component_AutoPickup: only the thrower, coming within 75 units (state 9, looked at every 0.2 s),
  gets it back without a key (action 43, ReceiveStacks with AutoEquip). Not the kunai (DisablePickup) and not what breaks
  (the fire bomb: LingerHiddenAfterImpact). A spear loses 1 durability when that begins (action 39).
- A SPEAR (DR_PlayerWeapon_Throwable, part "Attack"): with the aim button held (^ADS) a click throws it in place of a stab,
  and it leaves its weapon slot (actions 2 to 5).
- DYNAMITE (DR_Dynamite, DR_DynamiteProjectile): no impact damage; it bounces (the speed mirrored at what it hit, times
  0.35: action 24) and after FuseDuration 3 s hurts everything with health within RadiusOuter 500: 100 inside RadiusInner 200,
  falling in a straight line to 100 x 0.2 at 500 (part Proxy0, action 9). It hurts its thrower too (Override_CanDamageSelf).
- FIRE BOMB (DR_Molotov_Trigger, DR_Molotov_Projectile, DR_Component_DamagingFlames): the bottle hurts whom it hits (15 / 30).
  Where it breaks, 28 flames fly out: 1 straight along the surface's normal and 9 rings of 3, tilted 10 to 90 degrees, at
  speed 500 with gravity. Each burns DurationAfterImpact (4 s / 6 s) after it lands. Within 50 units of a flame (looked at
  every 0.25 s) an enemy of the thrower, or the thrower, loses DamagePerSecond (15 / 30) and gets the buff
  DCR_Buff_Molotov_DoT (30 / 60 a second for 3 s, renewed every 0.5 s in the flames).
The numbers of each item are in THROWN, with the line of all_DCR.txt they were read from.

OURS, where the server has to decide (it runs none of those scripts and knows no walls):
- the auxiliary slot is kept here, not in the game: a right click on a thrown weapon in the backpack, or the first throw,
  puts it there; the items stay in the backpack. The slot's own wire form is not read (see the note holes-throwing.md).
- what hits a person lies at his feet (it cannot be hung on a body); the ground's normal is straight up; dynamite flies
  through people; nothing needs a line of sight (with the word "throw_walls" of ALTA_GAME_NUMBERS dynamite bounces off
  trunks, rocks and shut doors, its blast needs a free line, and what is thrown stops at a shut door); a thing that comes
  back goes into the backpack, not into the hand.
- INFERRED: a head hit is combat's twice, times CritMultiBonus (how Func_CalculateDamage uses the bonus is not read);
  flames and buff add up (45 / 90 a second while standing in them)."""
from __future__ import annotations

import logging
import math
import os
import random
import re
from dataclasses import dataclass

from . import dynamite, events, game_numbers, hooks
from . import producer as P
from .. import switches

log = logging.getLogger("ds.throw")

KNOWN = ("mesh", "fx", "hand", "arm")
THROW, AIM = 15, 1                           # READ: IA_DamageItem (E) and IA_SecondaryFire, input_actions.json
RAISE, COOL_AT = 4 / 30, 7 / 30              # READ, DR_Thrower states 18 and 21: seconds from the key to "Throw", to the cooldown
STICKS_BEFORE_PICKUP = 0.5 + 0.1             # READ, DR_WeaponComponent_Throwable states 16 (Wait .5) and 19 (Wait 0.1)
SHOW_AGAIN = 1.0                             # OURS: seconds until a lying thing that found no room is tried again
PICKUP, PICKUP_LOOK = 75.0, 0.2              # READ, DR_Component_AutoPickup state 9: units, seconds between two looks
FLAME_LOOK, BUFF_SECONDS = 0.25, 3.0         # READ, DR_Component_DamagingFlames state 1; DCR_Buff_Molotov_DoT_Base InDurationSeconds
FLAME_SPEED = 500.0                          # READ, ITF_IMolotov ProjectileSettings.Speed
# READ, ITF_IMolotov Rings: (how many flames, degrees away from the normal)
RINGS = ((1, 0.0),) + tuple((3, float(d)) for d in range(10, 100, 10))
BOUNCE = 0.35                                # READ, DR_DynamiteProjectile action 24
LONGEST = 10.0                               # OURS: seconds a thing flies at most when no ground stops it
MOST = 6                                     # OURS: things of this module in the world at once (each takes room in every message)
RESTS_BELOW = 60.0                           # OURS: dynamite that bounces up slower than this lies still
BODY_LOW, BODY_HIGH = -100.0, 250.0          # OURS: how far below and above the feet a lying thing can be and still be reached
FLAME_HIGH = 150.0                           # OURS: so far above or below a flame nobody burns

_T, _S, _W = "/Game/Alta/Gameplay/Weapons/Tomahawk/", "/Game/Alta/Gameplay/Weapons/Spear/", "/Game/Alta/WwiseAudio/Events/Default_Work_Unit/Weapon/"
BOTTLE = "/Game/Alta/Environments/PropsReference/Generic/Container/SM_Container_Bottle_A"
STICK = "/Game/Alta/Gameplay/Weapons/Dynamite/SM_Dynamite"
# What has no number in the game's dictionary gets one here (READ: the paths are the game's own, asset_low48.json and the
# recipes; the numbers are free ones, project-status/05-entity-sync/ANNOUNCING_NUMBERS.md ends at 12899). A number keeps its
# meaning for ever.
NUMBERS = {_T + "SM_BoneTomahawk_A": 12900, _T + "SM_IronTomahawk_A": 12901, _T + "SM_Weapon_Legendary_Throwingknife_A": 12902,
           BOTTLE: 12903, STICK: 12904, _S + "SM_SpearWood_A": 12905, _S + "SM_HartSpear_A": 12906,
           _W + "Dynamite/Play_Wpn_Dynamite_Explosion": 12910, _W + "Molotov/Play_Wpn_Molotov_Explosion": 12911,
           "/Game/Alta/VFX/Particles/Weapon/NS_Molotov_Impact": 12912,
           "/Game/Alta/Animations/1P/Weapons/Thrown/AGV_Tomahawk_Weapon_Default": 12913,
           _T + "SK_Legendary_Throwingknife": 12915, dynamite.EFFECT: 12919}
SCRIPTS = {dynamite.SCRIPT: 12918}
WORDS = {"attach_ik_l_socket": 12914,        # READ, DR_Thrower state 10: the socket of the left hand
         "Throw1": 12916, "Throw2": 12917}   # READ, DR_PlayerAnimation state 21: the arm that throws
HAND_GRAPH = "/Game/Alta/Animations/1P/Weapons/Thrown/AGV_Tomahawk_Weapon_Default"     # READ: GraphVariation, state 10
BANG, BURST_SOUND, BURST = (_W + "Dynamite/Play_Wpn_Dynamite_Explosion", _W + "Molotov/Play_Wpn_Molotov_Explosion",
                            "/Game/Alta/VFX/Particles/Weapon/NS_Molotov_Impact")
HELPERS = {"sound": 96, "effect": 97}        # entity numbers that nothing else uses (own_shot 47 and 48, tracer 49)
ARM_SHOWN = 0.1                              # READ, DR_PlayerAnimation action 158: ThrowTimer = Chaser(0.1, 1, 0)
ARM_LATE = 0.6                               # OURS: a word that no message took by then is not told
HAND_ABOVE = 500                             # OURS: the hand copy's instance number is this far above the body's others


@dataclass(frozen=True)
class Fire:
    """What a fire bomb leaves."""
    second: float                            # DamagePerSecond of a flame
    buff: float                              # DamagePerSecond of the buff it gives
    burns: float                             # seconds a flame burns after it landed
    radius: float = 50.0


@dataclass(frozen=True)
class Blast:
    damage: float = 100.0
    inner: float = 200.0
    outer: float = 500.0
    at_outer: float = 0.2
    fuse: float = 3.0


@dataclass(frozen=True)
class Thrown:
    """One thrown weapon, as its recipe says it (the line is that of all_DCR.txt)."""
    name: str
    line: int
    damage: float                            # ProjectileSettings.Damage: what a direct hit takes
    speed: float
    cooldown: float = 0.0                    # of the auxiliary slot; a spear has none
    delay: float = 0.1                       # DelayBeforeProjectileFires
    outro: float = 0.5
    stays: float = 600.0                     # DurationAfterImpact
    near: float = 6000.0                     # FalloffRangeStart, or the script's own 6000
    far: float = 8000.0
    at_far: float = 1.0                      # FalloffDamageMultiplierAtEnd
    head: float = 0.0                        # the item's own Weapon_HeadshotMulti_Thrown
    back: bool = True                        # the thrower gets it back by walking to it
    held: bool = False                       # a spear: thrown out of the hand, with the aim button held
    mesh: str = ""                           # ProjectileSettings.Visual
    behind: float = 0.0                      # units the mesh sits behind the thing's place (VisualRelativeLocation X)
    turn: float = -90.0                      # VisualRelativeRotation Yaw (270 is -90)
    tilt: float = 0.0                        # VisualRelativeRotation Pitch
    spin: float = -720.0                     # Rotation Pitch, degrees a second
    hand: str = ""                           # MeshInHand
    fire: Fire | None = None
    blast: Blast | None = None


def _hawk(name, line, damage, mesh, outro=0.5):
    return Thrown(name, line, damage, 3000.0, 3.0, 0.1, outro, mesh=_T + mesh, hand=_T + "SK_BoneTomahawk_A")


# READ, all_DCR.txt. What a recipe does not say comes from the one it is built on (the tomahawks: line 44378; the fire
# bombs: 30683, which names no delay, so the script's own 0; the Hartspear: the spear).
THROWN = {
    "tomahawk_t1": _hawk("Bone Tomahawk", 44508, 50.0, "SM_BoneTomahawk_A", 0.1),
    "tomahawk_t2": _hawk("Iron Tomahawk", 44554, 75.0, "SM_IronTomahawk_A"),
    "tomahawk_t3": _hawk("Bronze Tomahawk", 44605, 115.0, "SM_IronTomahawk_A"),
    "tomahawk_t4": _hawk("Steel Tomahawk", 44656, 200.0, "SM_IronTomahawk_A"),
    "tomahawk_legendary_throwing_knives": Thrown(
        "Urami no Kunai", 44449, 300.0, 5000.0, 0.5, 0.1, 0.2, 30.0, head=0.5, back=False,
        mesh=_T + "SM_Weapon_Legendary_Throwingknife_A", turn=0.0, tilt=-80.0, spin=-1080.0,
        hand=_T + "SK_Legendary_Throwingknife"),
    "molotov_t3": Thrown("Fire Bomb", 30777, 15.0, 3000.0, 3.0, 0.0, 0.1, back=False, mesh=BOTTLE, fire=Fire(15.0, 30.0, 4.0)),
    "molotov_t4": Thrown("Volatile Fire Bomb", 30827, 30.0, 3000.0, 3.0, 0.0, 0.1, back=False, mesh=BOTTLE,
                         fire=Fire(30.0, 60.0, 6.0)),
    # ProjectileSettings.Damage is 5, but DR_DynamiteProjectile deals no damage on impact (READ: it has no DealDamage there).
    "dynamite": Thrown("Dynamite", 42931, 0.0, 1600.0, 1.0, 0.0, 0.1, back=False, mesh=STICK, blast=Blast()),
    "spear": Thrown("Wood Spear", 44268, 50.0, 5000.0, 0.0, 0.1, 0.666667, far=10000.0, at_far=0.5, held=True,
                    mesh=_S + "SM_SpearWood_A", behind=190.0, spin=0.0),
    # Its ProjectileSettings.Damage is 200 (line 44985); the 250 of the audit's table is its stab.
    "spear_white_stag_unique": Thrown("Hartspear", 44953, 200.0, 7500.0, 0.0, 0.1, 0.666667, near=8000.0, far=13333.0,
                                      at_far=0.5, head=0.5, held=True, mesh=_S + "SM_HartSpear_A", behind=190.0, spin=0.0),
}


def parts() -> frozenset | None:
    """What ALTA_THROW asks for beyond the logic, of KNOWN. None: it is off."""
    said = switches.text("ALTA_THROW", "0").strip().lower()
    if said in ("", "0", "off", "no", "false"):
        return None
    if said == "all":
        return frozenset(KNOWN)
    return frozenset(word for word in re.split(r"[,+ ]+", said) if word in KNOWN)


def enabled() -> bool:
    return parts() is not None


def blast_damage(b: Blast, far: float) -> float:
    """READ, DR_DynamiteProjectile part Proxy0 action 9. 0 beyond the outer radius: nobody is found there (state 13)."""
    if far > b.outer:
        return 0.0
    if far <= b.inner:
        return b.damage
    least = b.damage * b.at_outer
    return min(1.0, max(0.0, 1.0 - (far - b.inner) / (b.outer - b.inner))) * (b.damage - least) + least


def flame_spots(place, rng: random.Random) -> list[tuple]:
    """[(where a flame lands, seconds after the bottle broke)] on level ground, the normal straight up. A flame leaves at
    FLAME_SPEED, tilted by its ring's degrees: it comes down v*v*sin(2a)/g away, after 2*v*cos(a)/g seconds."""
    from .combat import GRAVITY
    out = []
    for count, degrees in RINGS:
        a, first = math.radians(degrees), rng.uniform(0.0, 360.0)
        reach, after = FLAME_SPEED ** 2 * math.sin(2 * a) / GRAVITY, 2 * FLAME_SPEED * math.cos(a) / GRAVITY
        for n in range(count):
            round_ = math.radians(360.0 / count * n + first)
            out.append(((place[0] + reach * math.cos(round_), place[1] + reach * math.sin(round_), place[2]), max(0.0, after)))
    return out


@dataclass
class Lying:
    """A thrown thing that lies in the world."""
    key: str
    place: tuple
    number: int | None                       # its thing in the world; None: nothing is shown
    since: float
    until: float
    owner: bool = True                       # it goes back to the thrower who walks to it
    show: object = None                      # makes its thing in the world -> its number, or None
    again: float = 0.0                       # when that is tried next, while nothing is shown
    whom: int | None = None                  # whom it hit: it lies at his feet, and he makes no way for it (_make_way)


class NoRoom(ValueError):
    """The messages are full now; a little later they may not be."""


class Throwing:
    """One for each join. `combat` is combat.Combat; `giver` give.Giver (None: nothing can come back into the backpack);
    `say` shows a line in the chat; `changed` has the backpack sent again."""

    def __init__(self, world, combat, anim=None, giver=None, say=None, changed=None, rng: random.Random | None = None) -> None:
        self.world, self.combat, self.anim, self.giver = world, combat, anim, giver
        self.say, self.changed = say or (lambda text: None), changed or (lambda: None)
        self.rng = rng or random.Random()
        self.aux: str | None = None                     # what is in the auxiliary slot
        self.ready_at = 0.0                             # the slot's cooldown is over then
        self.throws = self.hits = self.kills = self.back = 0
        self.lying: list[Lying] = []
        self.flying: set[int] = set()                   # things on their way
        self._air: list[str] = []                       # what comes back to the thrower, from the key until it lies there
        self.fires: list = []                           # (Fire, [(place, from, until)], key)
        self.burning: dict = {}                         # entity number, or "you" -> (until, a second, key)
        self._held: frozenset = frozenset((THROW,))     # a key that is down at the join was not pressed for this
        self._looking = self._ticking = False
        self._users: dict[int, int] = {}                # announced number -> how many things use it now
        self._freed: dict[int, int] = {}                # announced number -> the how manieth time a user of it has gone
        self._aimed: list = []                          # whom something is thrown at now: they make no way for it (_make_way, aimed)
        self._helpers: dict = {}
        self._helpers_dead = False
        self._hand: tuple | None = None                 # (key, until, which throw, its numbers) while the item is still in the left hand
        self._told: set = set()                         # what the chat has said once
        self._prev_blow = None
        self._spear: tuple = (None, None)               # (key, its item's number) of the spear that was thrown last
        self._sticks = 0                                # sticks of dynamite that were the game's own thing (dynamite.py)
        self._shown: dict[int, int | None] = {}         # thing -> the announced number of its mesh
        self._fx_place: list = [(0.0, 0.0, 0.0)]
        self._fx_told: dict[str, int] = {}              # helper -> the how manieth telling its value is from
        self._fx_turn = 0
        self._loaded = False                            # the game was made to load the explosion of dynamite
        self._arm: list | None = None                   # [the word's number, until (None: not told yet)] while the arm throws
        self.started = 0                                # throws that began (the item may still be in the hand)
        self.stale = False                              # a newer join has its own: this one throws nothing any more
        world.throwing = self                           # animal_more.py asks who burns

    # -- for the save -------------------------------------------------------------------
    def outside(self) -> dict[str, float]:
        """{thrown weapon: how many} of the thrower's own that lie in the world now and would come back to him: at a leave
        they are in the saved backpack again (persistence.Keeper._outside), as the materials of a craft job are."""
        out: dict[str, float] = {}
        if self.stale or self.giver is None:
            return out
        for one in self.lying:
            if one.owner and self.world.clock < one.until:
                out[one.key] = out.get(one.key, 0.0) + 1.0
        for key in self._air if game_numbers.on("throw_leave") else ():      # it left the backpack and does not lie yet
            out[key] = out.get(key, 0.0) + 1.0
        return out

    def dump(self) -> dict:
        return {"aux": self.aux}

    def load(self, saved) -> None:
        aux = saved.get("aux") if isinstance(saved, dict) else None
        self.aux = aux if aux in THROWN and not THROWN[aux].held else None

    # -- the auxiliary slot ---------------------------------------------------------------
    def carried(self) -> dict[str, float]:
        """{thrown weapon: how many} in the backpack, without the spears (they are thrown out of the hand)."""
        bag, out = self.world.bag, {}
        for _entity, key, count in (bag.slots.values() if bag is not None else ()):
            if key in THROWN and not THROWN[key].held:
                out[key] = out.get(key, 0.0) + count
        from . import quick_slots                       # ALTA_QUICK_SLOTS: what is in the slot is not in the backpack
        quick = quick_slots.now()
        if quick is not None and quick.key("aux") in THROWN:
            out[quick.key("aux")] = out.get(quick.key("aux"), 0.0) + quick.count("aux")
        return out

    def use(self, name: str) -> str:
        """Puts a thrown weapon of the backpack into the auxiliary slot. Raises ValueError with what is wrong."""
        have, word = self.carried(), name.strip().lower().replace(" ", "_")
        key = next((k for k in THROWN if not THROWN[k].held and (k == word or THROWN[k].name.lower().replace(" ", "_") == word)), None)
        key = key or next((k for k in have if word and word in k), None) or next(
            (k for k in THROWN if word and not THROWN[k].held and word in k), None)
        if key is None:
            raise ValueError(f"{name!r} is no thrown weapon; known: {', '.join(k for k in THROWN if not THROWN[k].held)}")
        if not have.get(key):
            raise ValueError(f"you carry no {THROWN[key].name} ({key})")
        from . import quick_slots
        quick = quick_slots.now()
        if quick is not None and quick.key("aux") != key:       # out of the backpack into the slot
            quick.put(next(at for at, row in sorted(quick.bag.slots.items()) if row[1] == key))
            quick.changed()
        self.aux = key
        log.info("[THROW] auxiliary slot: %s", key)
        return f"Auxiliary slot: {THROWN[key].name}, {have[key]:g} left. E throws it."

    def equipper(self, other=None):
        """For ItemMoves.on_equip: a right click on a thrown weapon puts it into the auxiliary slot; all else goes to
        `other` (equipment.py, weapons.equipper). The item stays where it is in the backpack."""
        def on_equip(key: str, entity: int, at: int) -> bool:
            row = THROWN.get(key)
            if row is None or row.held or not enabled():
                if other is None:
                    from .item_moves import Refused
                    raise Refused(f"{key} cannot be put on or taken in the hand yet")
                return other(key, entity, at)
            try:
                self.say(self.use(key))
            except ValueError as ex:                    # item_moves tells the player a Refused
                from .item_moves import Refused
                raise Refused(str(ex)) from None
            return False                                # nothing moved in the backpack
        on_equip.throwing_other = other
        return on_equip

    def _take_one(self, key: str) -> bool:
        from . import quick_slots
        if (quick := quick_slots.now()) is not None:
            return quick.key("aux") == key and quick.take("aux")
        bag = self.world.bag
        if bag is None:
            return False
        slots = sorted((slot in bag.locked, count, slot) for slot, (_e, k, count) in bag.slots.items() if k == key)
        if not slots:
            return False
        slot = slots[0][2]
        entity, _key, there = bag.slots[slot]
        if there > 1:
            bag.slots[slot] = (entity, key, there - 1)
        else:
            del bag.slots[slot]                         # the empty stack leaves the game by itself (give.Giver._tidy)
            bag.locked.discard(slot)
        self._changed()
        return True

    def _changed(self) -> None:
        try:
            self.changed()
        except Exception as ex:  # noqa: BLE001
            log.warning("[THROW] the backpack was not sent again: %s: %s", type(ex).__name__, ex)

    # -- the player's keys ----------------------------------------------------------------
    def feed_input(self, buttons, in_window: bool = False) -> None:
        """Every input command, before the weapons get it: the keys that are down. Never raises."""
        held = frozenset(buttons) & {THROW, AIM}
        pressed, self._held = held - self._held, held
        if THROW not in pressed or in_window or not enabled():
            return
        try:
            said = self.throw()
        except ValueError as ex:
            said = str(ex)
            from . import quick_slots
            quick_slots.refuse(said)                    # on the screen, at every press
            if said in self._told:                      # the key repeats: each reason once
                return
            self._told.add(said)
        except Exception as ex:  # noqa: BLE001 - a fault here must not stop the player's input
            log.error("[THROW] the throw could not be worked out: %s: %s", type(ex).__name__, ex)
            return
        if said:
            self.say(said)

    def throw(self) -> str:
        """The key E: what is in the auxiliary slot is thrown. -> a line for the chat, "" when there is nothing to say.
        Raises ValueError when it cannot be thrown."""
        now = self.world.clock
        if self.world.player is None:
            raise ValueError("you are not in the world yet")
        health = getattr(self.world, "health", None)
        if health is not None and (health.current <= 0 or getattr(health, "down", False)):
            raise ValueError("you cannot throw while you are down")
        if now < self.ready_at:
            log.info("[THROW] not yet: the slot is ready in %.1f s", self.ready_at - now)
            return ""
        from . import quick_slots
        quick = quick_slots.now()
        if quick is not None:                           # ALTA_QUICK_SLOTS: what is in the slot of E is what is thrown
            quick.before_throw(self)
        have, said = self.carried(), ""
        if self.aux is None or not have.get(self.aux):
            if not have:
                raise ValueError("You carry nothing to throw (a tomahawk, a fire bomb, dynamite).")
            was, self.aux = self.aux, next(iter(have))
            said = (f"No {THROWN[was].name} is left. " if was else "") + f"Auxiliary slot: {THROWN[self.aux].name}."
        key = self.aux
        row = THROWN[key]
        if not self._take_one(key):
            raise ValueError(f"you carry no {row.name}")
        self.ready_at = now + COOL_AT + max(row.cooldown, row.outro)
        if quick is not None:
            quick.thrown(self.ready_at - now)
        if row.back:
            self._air.append(key)
        self.started += 1
        self._told.clear()
        log.info("[THROW] %s: leaves the hand in %.2f s, the slot is ready again in %.2f s", key, RAISE + row.delay,
                 self.ready_at - now)
        self._in_hand(key, now + RAISE + row.delay)
        self._swing_arm()
        self.world.at(now + RAISE + row.delay, lambda: self._safely(self._release, key))
        return said

    def throw_held(self, key: str) -> bool:
        """The spear in the hand is thrown (aim held, click). -> False when this weapon is not one to throw."""
        row, anim = THROWN.get(key), self.anim
        if row is None or not row.held or not enabled() or self.world.player is None:
            return False
        slot = getattr(anim, "slot", 0)
        if anim is not None and slot and anim.slots.get(slot) == key:
            # It leaves the weapon slot (READ, part "Attack" action 5); its item leaves the game by itself (Giver._tidy).
            self._spear = (key, anim.entity.get(slot))
            anim.select(0)
            anim.slot, anim._stow_until = 0, 0.0
            anim._swing_at = float("-inf")              # no stab is shown for it
            anim._attack_until = anim.clock() + row.outro      # and the empty hand throws no punch on the same click
            anim.slots.pop(slot, None)
            anim.rounds.pop(slot, None)
            if hasattr(anim, "threw"):
                anim.threw(row.outro)                    # ALTA_SPEAR_AIM: the arm finishes the throw
            anim.version += 1
            self._changed()
        if row.back:
            self._air.append(key)
        log.info("[THROW] %s: thrown out of the hand, it flies in %.2f s", key, row.delay)
        self.world.at(self.world.clock + row.delay, lambda: self._safely(self._release, key))
        return True

    def _blow(self, how: str, go=None) -> None:
        """Stands before combat's blow (BodyAnimation.on_blow): a spear with the aim button held is thrown, and the swing
        ends here. `go` is what stands behind it in the hook list (hooks.py); without one it is `_prev_blow`, for whoever
        puts this in on_blow by hand."""
        if (not self.stale and AIM in self._held and how in THROWN and THROWN[how].held and enabled()
                and self.throw_held(how)):
            return
        if go is None:
            go = self._prev_blow
        if go is not None:
            go(how)
    _blow.throwing = True

    def _safely(self, do, *args) -> None:
        try:
            do(*args)
        except Exception as ex:  # noqa: BLE001 - one throw that fails must not stop the world
            log.error("[THROW] %s failed: %s: %s", getattr(do, "__name__", "a step"), type(ex).__name__, ex)

    # -- the flight -----------------------------------------------------------------------
    def ground(self, x: float, y: float) -> float:
        """The height map, else a height the player walked on, else the height he stands at now."""
        from . import terrain, true_ground
        if true_ground.on() and (known := true_ground.of(terrain.land())) is not None and (low := known.at(x, y)) is not None:
            return low
        for source in (self.combat.ground, getattr(getattr(self.world, "heights", None), "at", None)):
            low = source(x, y) if source else None
            if low is not None:
                return low
        return self.combat.feet()[2]

    def way(self, row: Thrown):
        """(tracer.Flight of a throw made now, the combat.Hit it ends in or None, whether anything stops it at all).
        Changes nothing: no dice are thrown. When nothing stops it the flight is LONGEST seconds long."""
        from . import gear, own_shot, tracer
        from .combat import STEP, Shot, facing
        c = self.combat
        from . import meals                                  # ALTA_MEALS=throwing
        row = meals.thrown(self.world, row)
        eye, ahead = c.eye(), facing(c.pitch, c.yaw)
        shot = gear.thrown(Shot(row.damage, row.speed, row.near, row.far, at_far=row.at_far))
        barrel = own_shot.muzzle(c)
        whole = tracer.Flight(eye, barrel, ahead, row.speed, LONGEST, None)
        lands, step, t, above = None, min(STEP, 500.0 / row.speed), 0.0, eye[2] - self.ground(eye[0], eye[1])
        while t < LONGEST:
            then = min(LONGEST, t + step)
            x, y, z = whole.at(then)
            over = z - self.ground(x, y)
            if over < 0:
                lands = t + (then - t) * (above / (above - over) if above > over else 1.0)
                break
            t, above = then, over
        from . import cover                                  # ALTA_COVER: it sticks in a trunk or at a rock
        stop = cover.stop(c, eye, ahead, row.speed, LONGEST if lands is None else lands)
        lands = stop[0] if stop is not None else lands
        shut = self._door_on(whole.at, LONGEST if lands is None else lands, step)
        lands = shut if shut is not None else lands
        hit, _miss = c.trace(eye, ahead, shot, c.targets(shot))
        if hit is not None and (lands is None or hit.after <= lands):
            return tracer.Flight(eye, barrel, ahead, row.speed, max(0.0, hit.after), hit.number), hit, True
        return tracer.Flight(eye, barrel, ahead, row.speed, LONGEST if lands is None else lands, None), None, lands is not None

    # -- what stands in its way (the word "throw_walls" of ALTA_GAME_NUMBERS) ---------------
    def _doors(self):
        return getattr(self.world, "doors", None) if switches.on("ALTA_DOOR_SHOTS") else None

    def _door_on(self, at, seconds: float, step: float) -> float | None:
        """After how many seconds a shut door ends a flight. doors.trace only says that nobody behind it is hit."""
        doors, t = self._doors(), 0.0
        if doors is None or not game_numbers.on("throw_walls"):
            return None
        while t < seconds:
            then = min(seconds, t + step)
            found = self._leaf(doors, at(t), at(then))
            if found is not None:
                return t + (then - t) * found[0]
            t = then
        return None

    @staticmethod
    def _leaf(doors, a, b) -> tuple | None:
        """(how far along a-b, 0 to 1, which way the leaf looks) of the shut door between them."""
        from .doors import _cross
        door = doors.blocks(a, b)
        part = _cross(a, b, *door.leaf(0.0)) if door is not None else None
        if part is None:
            return None
        (px, py), (qx, qy) = door.leaf(0.0)
        size = math.dist((px, py), (qx, qy)) or 1.0
        nx, ny = (qy - py) / size, (px - qx) / size
        side = 1.0 if (a[0] - px) * nx + (a[1] - py) * ny >= 0 else -1.0
        return part, (nx * side, ny * side)

    def _wall(self, a, b) -> tuple | None:
        """(how far along a-b, 0 to 1, which way it throws a thing back) of the first trunk, rock or shut door on a short way."""
        from . import cover
        best, held, doors = None, getattr(self.combat, "cover", None), self._doors()
        found = held.meets(a, b, cover.words() - {"houses"}) if held is not None else None
        if found is not None:
            x, y = (a[i] + (b[i] - a[i]) * found[0] for i in (0, 1))
            size = math.dist((x, y), (found[2].x, found[2].y)) or 1.0
            best = found[0], ((x - found[2].x) / size, (y - found[2].y) / size)
        leaf = self._leaf(doors, a, b) if doors is not None else None
        return leaf if leaf is not None and (best is None or leaf[0] < best[0]) else best

    def _sheltered(self, place, foot) -> bool:
        """READ, DR_DynamiteProjectile state 13: RequireLineOfSight, from 10 above the stick to 10 above whoever it finds."""
        if not game_numbers.on("throw_walls"):
            return False
        from . import cover
        a, b = (place[0], place[1], place[2] + 10.0), (foot[0], foot[1], foot[2] + 10.0)
        held, doors = getattr(self.combat, "cover", None), self._doors()
        return bool((held is not None and held.meets(a, b, cover.words()) is not None)
                    or (doors is not None and doors.blocks(a, b) is not None))

    def _release(self, key: str) -> None:
        """The thing leaves the hand."""
        from . import terrain, true_ground
        if true_ground.on() and (known := true_ground.of(terrain.land())) is not None:
            known.walk(self.combat.feet())               # he stands there now: near him the ground is known
        if self.stale and game_numbers.on("throw_leave"):
            return                                                    # it is in the saved backpack (outside)
        row = THROWN[key]
        self.throws += 1
        events.tell("throw", item=key, held=row.held)
        if row.fire or (row.blast and not self._speaks()):
            self._ensure_helpers()
        if row.blast:
            return self._dynamite(key, row)
        way, hit, lands = self.way(row)
        whom = hit.number if hit is not None else None
        self._aimed.append(whom)                         # until it has hit him: see _make_way
        try:
            number = self._fly(key, row, way)
        except Exception:
            self._aimed.remove(whom)
            raise
        log.info("[THROW] %s flies %.2f s: %s", key, way.seconds, "it meets entity %d" % hit.number if hit else
                 "it lands" if lands else "nothing stops it")

        def impact():
            try:
                self._impact(key, way, hit, lands, number)
            finally:
                self._aimed.remove(whom)
        self.world.at(self.world.clock + way.seconds, lambda: self._safely(impact))

    def _impact(self, key: str, way, hit, lands: bool, number: int | None) -> None:
        from . import people
        if self.stale and game_numbers.on("throw_leave"):
            return
        if key in self._air:
            self._air.remove(key)
        row, c = THROWN[key], self.combat
        place, who = way.at(way.seconds), ""
        self.flying.discard(number)
        if hit is not None:
            target = self.world.things.get(hit.number)
            damage = hit.damage * ((1.0 + row.head) if hit.head else 1.0)
            was_dead = hit.number in c.dead
            c.last_weapon = key                                       # for the "kill" event
            struck = damage > 0 and c.strike(hit.number, c._felt(hit.number, damage), hit.head, hit.direction)
            if target is not None:
                who, place = people.name_of(target.key), tuple(target.place)
            if struck:
                self.hits += 1
                dead = hit.number in c.dead and not was_dead
                self.kills += dead
                far = math.dist(way.eye, way.at(way.seconds))
                events.tell("throw_hit", item=key, who=target.key if target else "", number=hit.number, far=far,
                            head=hit.head, dead=dead)
                self.say(f"{row.name}: {damage:.0f} to {who or 'it'}{' in the head' if hit.head else ''}, from {far / 100:.0f} m"
                         + (", dead" if dead else ""))
        if not lands and hit is None:
            self._away(number)
            self.say(f"{row.name}: gone, nothing stopped it.")
            return
        if row.fire:
            self._away(number)
            return self._break(key, row, (place[0], place[1], self.ground(place[0], place[1])))
        if hit is None:
            self.say(f"{row.name}: missed, it {'lies' if row.back else 'sticks'} {math.dist(self.combat.feet(), place) / 100:.0f} m from you"
                     + ("." if row.back else f" for {row.stays:g} s."))
        self._lie(key, row, place, number, hit is not None, way, hit.number if hit is not None else None)
        from . import pick_throw                                      # ALTA_THROW_PICK: Berg's Mighty Pick bursts where it lies
        pick_throw.landed(self, key, place)

    # -- what lies there ------------------------------------------------------------------
    def _lie(self, key: str, row: Thrown, place, number: int | None, at_feet: bool, way=None, whom: int | None = None) -> None:
        now = self.world.clock

        def show():
            """The thing as it lies there: with "mesh" itself, else (or when that cannot be made) the sack that was seen drawn."""
            if way is not None:
                pitch, yaw = way.turned(way.seconds)
                if (made := self._add_mesh(row, place, yaw)) is not None:
                    self._put(self.world.things[made].entity, row,
                              tuple(place) if at_feet else self._behind(row, way.shown(way.seconds), pitch, yaw), pitch, yaw, way.seconds)
                    return made
            from . import loot
            return self._add(loot.bag_spawn(place, self.rng.uniform(-180.0, 180.0)), None)
        if number is not None and at_feet and number in self.world.things:
            from . import spawns
            entity = self.world.things[number].entity
            spawns.put(entity, place, None, max(1, self.world.producer.frame_index + 1) + getattr(self.world, "frames_ahead", 0))
        if number is None and row.back:
            number = show()
        one = Lying(key, tuple(place), number, now, now + row.stays, row.back, show, now + SHOW_AGAIN, whom)
        self.lying.append(one)
        while len([x for x in self.lying if x.number is not None]) > MOST:
            self._gone(next(x for x in self.lying if x.number is not None), "the server shows only %d at a time" % MOST)
        self.world.at(one.until, lambda: self._safely(self._gone, one, "its time is over"))
        if not self._looking:
            self._looking = True
            self.world.at(now + PICKUP_LOOK, self._look)

    def _gone(self, one: Lying, why: str) -> None:
        if one not in self.lying:
            return
        if one.owner and self.world.clock < one.until:               # ours, not the game's: he does not lose it for that
            if self._give_back(one):
                return
        self.lying.remove(one)
        self._away(one.number)
        log.info("[THROW] %s is taken away: %s", one.key, why)

    def _give_back(self, one: Lying) -> bool:
        """Into the backpack (the game: into the slot it came from). False: it stays where it is."""
        row = THROWN[one.key]
        if self.giver is not None:
            said = self.giver.try_give(one.key, 1)
            if said.startswith("Not given"):
                if ("full", one.key) not in self._told:
                    self._told.add(("full", one.key))
                    self.say(f"{row.name} stays there: {said[len('Not given: '):]}")
                return False
        elif row.held and self.anim is not None and self._spear[0] == one.key and self._spear[1] is not None:
            self.anim.equip(one.key, self._spear[1])                 # no backpack: back into the hand it left
        else:
            return False
        self.lying.remove(one)
        self._away(one.number)
        self.back += 1
        from . import quick_slots
        if (quick := quick_slots.now()) is not None and not row.held:
            quick.came_back(one.key)
        self._told.discard(("full", one.key))
        # Not "loot": his own weapon coming back must not count for "an item enters the inventory" (challenges.py) or
        # for the tutorial's looting step, else throwing and picking up again fills them.
        events.tell("throw_back", item=one.key, count=1.0)
        self.say(f"Picked up: {row.name}" + (" (it is in the backpack: right click takes it in the hand)" if row.held and self.giver else ""))
        log.info("[THROW] %s is picked up again", one.key)
        return True

    def _look(self) -> None:
        """READ: every 0.2 s, who threw it and stands within 75 units gets it, from 0.6 s after the impact on."""
        now = self.world.clock
        mine = [one for one in self.lying if one.owner]
        if not mine:
            self._looking = False
            return
        self.world.at(now + PICKUP_LOOK, self._look)
        if self.world.player is None:
            return
        from . import true_ground
        x, y, z = self.combat.feet()
        for one in mine:
            px, py, pz = one.place
            if (now >= one.since + STICKS_BEFORE_PICKUP and math.hypot(px - x, py - y) <= PICKUP
                    and (BODY_LOW <= pz - z <= BODY_HIGH or true_ground.on() and abs(pz - z) <= true_ground.MOST_OFF)):
                self._safely(self._give_back, one)
            elif one.number is None and now >= one.again:             # MEASURED (26 December 2026, 23:55:33): a tomahawk that
                one.again = now + SHOW_AGAIN                          # found no room lay there unseen for its ten minutes
                self._aimed.append(one.whom)                          # at whose feet it lies makes no way for it
                try:
                    if self._has_room() and sum(x.number is not None for x in self.lying) < MOST:
                        one.number = one.show()
                        if one.number is not None:
                            log.info("[THROW] there is room now: the %s that lies there is shown (entity %d)", one.key, one.number)
                finally:
                    self._aimed.remove(one.whom)

    # -- dynamite -------------------------------------------------------------------------
    def bounces(self, start, velocity, seconds: float) -> list[tuple]:
        """Where dynamite is, every combat.STEP seconds: it falls, and what it meets throws it back at 0.35 of its speed."""
        from .combat import GRAVITY, STEP
        p, v, t, out, rests = list(start), list(velocity), 0.0, [tuple(start)], False
        walls = game_numbers.on("throw_walls")
        while t < seconds - 1e-9:
            dt = min(STEP, seconds - t)
            t += dt
            if not rests:
                v[2] -= GRAVITY * dt
                was, p = p, [p[i] + v[i] * dt for i in range(3)]
                wall = self._wall(was, p) if walls else None
                if wall is not None:                     # READ, action 24: the speed mirrored at what it met, times 0.35
                    part, (nx, ny) = wall
                    p = [was[i] + (p[i] - was[i]) * part for i in range(3)]
                    p[0], p[1] = p[0] + nx, p[1] + ny    # OURS: a unit off it, or the next step would begin inside
                    into = v[0] * nx + v[1] * ny
                    v = [(v[0] - 2 * into * nx) * BOUNCE, (v[1] - 2 * into * ny) * BOUNCE, v[2] * BOUNCE]
                low = self.ground(p[0], p[1])
                if p[2] <= low:
                    p[2], v = low, [v[0] * BOUNCE, v[1] * BOUNCE, -v[2] * BOUNCE]
                    rests = v[2] < RESTS_BELOW
            out.append(tuple(p))
        return out

    def _dynamite(self, key: str, row: Thrown) -> None:
        from . import own_shot
        from .combat import STEP, facing
        c, b = self.combat, row.blast
        eye, ahead = c.eye(), facing(c.pitch, c.yaw)
        path = self.bounces(eye, [a * row.speed for a in ahead], b.fuse)
        began, barrel, yaw = self.world.clock, own_shot.muzzle(c), c.yaw
        stick = self._stick(path, STEP, yaw) if dynamite.word() == "real" else None
        number = self._add_mesh(row, barrel, yaw) if stick is None else None
        if stick is None and dynamite.word():
            self._load_blast(path[-1], b.fuse)           # now, so that helper and effect are there when it goes off
        still = dynamite.rests_after(path, STEP)
        self.say(f"{row.name}: {b.fuse:g} seconds.")
        log.info("[THROW] dynamite: it will lie at %.0f,%.0f,%.0f when it goes off", *path[-1])

        def move():
            thing = self.world.things.get(number)
            if thing is None or number not in self.flying:
                return
            t = self.world.clock - began
            at = path[min(len(path) - 1, int(t / STEP))]
            self._put(thing.entity, row, at, 0.0, yaw, min(t, still))   # READ, states 5 and 6: it turns no more when it lies
            if t < b.fuse:
                self.world.at(self.world.clock, move)
        if number is not None:
            self.flying.add(number)
            self.world.at(self.world.clock, move)
        self.world.at(began + b.fuse, lambda: self._safely(self._explode, key, row, path[-1], number, stick))

    def _stick(self, path: list, step: float, yaw: float):
        """ALTA_DYNAMITE=real: the game's own burning stick (dynamite.Stick). None: it cannot be made now, the mesh flies."""
        number = self._announce(dynamite.SCRIPT, P.ds_asset_id(dynamite.SCRIPT))
        if number is None:
            return None
        try:
            self._make_way(self.world.THING_BITS)
            stick = dynamite.put(self.world, number, path, step, yaw, self._sticks)
        except Exception as ex:  # noqa: BLE001 - a throw without its sparks is better than none
            log.warning("[THROW] not the game's own stick: %s: %s", type(ex).__name__, ex)
            self._release_number(number)
            return None
        self._sticks += 1
        log.info("[THROW] dynamite: the game's own stick with its fuse (entity %d)", stick.entity)
        return stick

    def _load_blast(self, ends, fuse: float) -> None:
        """The helper comes into the world, and plays the explosion once deep under the player, as barrel.Warm does (OURS): the
        game loads an effect when it is first shown, and the first flash of a game was over before that (SEEN, run 015338).
        Whether this effect needs it was not seen. A second before the fuse is over the helper waits where the stick lies."""
        if not self._ensure_helpers() or self._loaded:
            return
        from .barrel import WARM_BELOW
        self._loaded = True
        x, y, z = self.combat.eye()
        self._fx((x, y, z - WARM_BELOW), effect=dynamite.EFFECT)
        turn = self._fx_turn

        def back():
            if self._fx_turn == turn:                    # nothing else (a fire bomb) needed the helper meanwhile
                self._fx_place[:] = [tuple(ends)]
        self.world.at(self.world.clock + fuse - 1.0, back)

    def bodies(self) -> dict[int, tuple]:
        """{entity: where it stands} of everybody combat can hurt now (an animal: the part of it that comes first)."""
        out: dict[int, tuple] = {}
        for number, foot, *_ in self.combat.targets():
            out.setdefault(number, tuple(foot))
        return out

    def _show_blast(self, place, stick) -> None:
        """The explosion as it is seen (ALTA_DYNAMITE), and the bang."""
        if stick is None:
            return self._fx(place, sound=BANG, effect=dynamite.EFFECT if dynamite.word() else None)
        stick.goes_off(place, loud="fx" not in (parts() or ()))
        self._fx(place, sound=BANG)

        def gone():
            stick.gone()
            self._release_number(SCRIPTS[dynamite.SCRIPT])
        self.world.at(self.world.clock + dynamite.STAYS, lambda: self._safely(gone))

    def _explode(self, key: str, row: Thrown, place, number: int | None, stick=None) -> None:
        from . import people
        c, b, told = self.combat, row.blast, []
        self.flying.discard(number)
        self._away(number)
        self._safely(self._show_blast, place, stick)
        c.last_weapon = key
        for n, foot in self.bodies().items():
            far = math.dist(foot, place)
            damage = blast_damage(b, far)
            if damage <= 0 or self._sheltered(place, foot):
                continue
            away = tuple(q - p for p, q in zip(place, foot))
            size = math.sqrt(sum(v * v for v in away)) or 1.0
            was_dead, thing = n in c.dead, self.world.things.get(n)
            if c.strike(n, c._felt(n, damage), False, tuple(v / size for v in away)):
                dead = n in c.dead and not was_dead
                self.hits, self.kills = self.hits + 1, self.kills + dead
                events.tell("throw_hit", item=key, who=thing.key if thing else "", number=n, far=far, head=False, dead=dead)
                told.append(f"{damage:.0f} to {people.name_of(thing.key) if thing else 'it'}" + (" (dead)" if dead else ""))
        from . import floored                                         # ALTA_FLOORED=blast: who is near and lives goes down
        floored.blast(c, place)
        own = blast_damage(b, math.dist(c.feet(), place)) if self.world.player is not None else 0.0
        if own > 0 and self._sheltered(place, c.feet()):
            own = 0.0
        if own > 0:                                                   # READ: Override_CanDamageSelf
            self.world.hurt(own, "your own dynamite", "blast")
            told.append(f"{own:.0f} to you")
        c._alarm("shot", place, None)                                 # everybody hears it (prey.py, bandits.py)
        if c.bandits:
            c.bandits.heard(place)
        self.say(f"{row.name} goes off: " + (", ".join(told) or "nobody is near enough (5 m)"))
        log.info("[THROW] dynamite went off at %.0f,%.0f,%.0f: %s", *place, ", ".join(told) or "nobody near")

    # -- the fire bomb --------------------------------------------------------------------
    def _break(self, key: str, row: Thrown, place) -> None:
        now = self.world.clock
        flames = [(spot[:2] + (self.ground(spot[0], spot[1]),), now + after, now + after + row.fire.burns)
                  for spot, after in flame_spots(place, self.rng)]
        self.fires.append((row.fire, flames, key))
        self._fx(place, sound=BURST_SOUND, effect=BURST)
        self.say(f"{row.name}: it burns for {row.fire.burns:g} s, 3 m round where it broke.")
        log.info("[THROW] %s broke at %.0f,%.0f,%.0f: %d flames", key, *place, len(flames))
        if not self._ticking:
            self._ticking = True
            self.world.at(now + FLAME_LOOK, self._burn)

    def in_flames(self, place, now: float) -> tuple | None:
        """(Fire, key) of the hottest flame that burns now within its radius of this place, or None."""
        best = None
        for fire, flames, key in self.fires:
            for spot, since, until in flames:
                if (since <= now < until and math.hypot(spot[0] - place[0], spot[1] - place[1]) <= fire.radius
                        and abs(spot[2] - place[2]) <= FLAME_HIGH and (best is None or fire.second > best[0].second)):
                    best = fire, key
        return best

    def _burn(self) -> None:
        """Every 0.25 s: who stands in a flame loses its DamagePerSecond and burns on for 3 s with the buff's."""
        now, c = self.world.clock, self.combat
        self.fires = [f for f in self.fires if any(until > now for _, _, until in f[1])]
        bodies = self.bodies()
        if self.world.player is not None:
            bodies["you"] = c.feet()
        for who, foot in bodies.items():
            got = self.in_flames(foot, now)
            if got:
                fire, key = got
                self.burning[who] = (now + BUFF_SECONDS, fire.buff, key)
                self._scorch(who, fire.second * FLAME_LOOK, key)
        for who, (until, second, key) in list(self.burning.items()):
            if now >= until or (who != "you" and who not in bodies):
                del self.burning[who]
            else:
                self._scorch(who, second * FLAME_LOOK, key)
        if self.fires or self.burning:
            self.world.at(now + FLAME_LOOK, self._burn)
        else:
            self._ticking = False

    def _scorch(self, who, damage: float, key: str) -> None:
        c = self.combat
        if who == "you":
            self.world.hurt(damage, "fire", "fire")
            from . import burning_sign                       # ALTA_BURNING_SIGN
            burning_sign.burns(self.world, self.burning.get("you", (0.0,))[0] - self.world.clock)
            from . import burning_body                       # ALTA_BURNING_BODY
            burning_body.burns(self.world, self.burning.get("you", (0.0,))[0] - self.world.clock)
            return
        was_dead, weapon = who in c.dead, getattr(c, "last_weapon", "")
        c.last_weapon = key
        struck = c.strike(who, c._felt(who, damage), False, (0.0, 0.0, 1.0), jerks=False)
        c.last_weapon = weapon                          # a bullet that is still on its way keeps its own name for the "kill"
        if struck and who in c.dead and not was_dead:
            from . import people
            thing = self.world.things.get(who)
            self.kills += 1
            events.tell("throw_hit", item=key, who=thing.key if thing else "", number=who, far=0.0, head=False, dead=True)
            self.say(f"{THROWN[key].name}: {people.name_of(thing.key) if thing else 'it'} burned to death")

    # -- what the game is shown -----------------------------------------------------------
    def _announce(self, name: str, what=None) -> int | None:
        """The number of an asset (or, with `what`, of a text) the dictionary has none for: announced from now on, and
        counted as used once more. None: its number is taken by something else.
        Its bits are taken off the messages' room when it becomes announced, not at every first user: a number whose last
        user went less than 5 s ago is still announced, and drop() gives the bits back only once (FOUND by the recheck of
        swarm 17: seven sticks of dynamite about 4 s apart lost 420 bits of room until the next join)."""
        number = NUMBERS[name] if what is None else {**WORDS, **SCRIPTS}[name]
        thing = P.ds_asset_id(name + "." + name.rsplit("/", 1)[1]) if what is None else what
        new = number not in P.ANNOUNCED
        if P.ANNOUNCED.setdefault(number, thing) != thing:
            log.warning("[THROW] the number %d is taken by something else: %s is not shown", number, name)
            return None
        if new:
            self._room(-self._bits(number, thing))
        self._users[number] = self._users.get(number, 0) + 1
        return number

    def _release_number(self, number: int) -> None:
        """One user less. A number nobody uses is not announced any more 5 s after its LAST user went (every message
        carries each of them). Each user that goes starts a timer, and only the newest one counts: FOUND by the recheck of
        swarm 17, with two sticks of dynamite thrown 2.0 s apart: the timer of the effect's first use took the number away
        while its third use was being told, because that use was over at once too and the count of users was 0."""
        self._users[number] = max(0, self._users.get(number, 0) - 1)
        self._freed[number] = turn = self._freed.get(number, 0) + 1

        def drop():
            if self.stale:                                       # the next join's Throwing may have announced it again
                return
            if self._freed.get(number) != turn:                  # a user went after this one: that one's 5 s count
                return
            if not self._users.get(number) and number in P.ANNOUNCED:
                self._room(self._bits(number, P.ANNOUNCED.pop(number)))
                self._users.pop(number, None)
        self.world.at(self.world.clock + 5.0, drop)

    @staticmethod
    def _bits(number: int, thing) -> int:
        said = P.BitWriter()
        P.write_announced(said, {number: thing})
        return said.num_bits - 1

    def _room(self, bits: int) -> None:
        if self.world.room_bits is not None:
            self.world.room_bits += bits

    def _make_way(self, bits: int) -> None:
        """The wild animals fill what is free in the messages: the farthest of them make way for what the player threw, as they
        do for what a chat command puts there (commands._make_room).
        OURS, after the recheck of swarm 17 FOUND a tomahawk that took its own target out of the world and so hurt nobody
        (whom it hits is worked out when it leaves the hand): an animal something is thrown at makes no way (_aimed), and
        nobody goes when even all the others together would not make room enough.
        The animals' own look (interest.Interest.update, every 0.25 s by life.py) spares him too, since 28 December 2026:
        - From the hand until the hit it asks aimed() and counts his bits first, so the farthest of the others goes.
          Before, the tomahawk's own 814 bits were enough for the next look to take him whenever less than that was free
          beyond the look's 5000 spare bits; no room had to be made here for that.
        - From the key until the hand (0.23 s) nobody is named yet. With the part "arm" of ALTA_THROW the key takes 86 bits
          at once (_swing_arm), with "hand" 266 more (_in_hand), and a look in that time took the farthest animal for
          them when less than that was free beyond the spare bits. Now the look takes nobody away for room while a throw
          is in the hand: its spare bits pay (Interest.raising, from the counts `started` and `throws` here).
        MEASURED offline on 28 December 2026 with the real life.Life and a stand-in for the game, not seen in a game, with
        the room counted both ways (ALTA_ROOM_WAITS off and on): all throws of tests/test_throwing.py hurt, the 30 of
        test_thrown_at_while_the_animals_look (ALTA_THROW=mesh, 3 and 17 m, no look before the hand) and the 37 of
        test_thrown_from_the_key_while_the_animals_look (mesh,arm and once mesh,hand,arm, 5 and 17 m, a look 0.03 to
        0.21 s after the key). The last review's probe with every switch of the start files (mesh,fx,arm; the room at
        the spare bits and 0 to 2000 more, a look 0.03 to 0.45 s after the key): 36 of 168 throws hurt nobody before
        the second step, none after it.
        What is still so:
        - After the hit he is an animal like the others. When the room is still short at the next look, the farthest
          animal the game has goes, and that is he when he is the farthest and no look came while it flew (a look in
          the air sends one of the others, and then there is room). So he goes when he is the only one, and from a few
          metres also with others around. He lives on with the health he has left and comes back when there is room.
        - Two others hide the farthest animal whoever it is, and ask neither aimed() nor whether a throw is in the hand:
          a chat command that puts a thing there (commands._make_room) and an outlander's arrow (outlanders._makes_way).
          From the key until the hit either can still take the target.
        - Only the look's spare bits are lent while it is in the hand. If something took more than them in that quarter
          of a second, the farthest would go as before.
        - A spear is thrown out of the hand without the key E and is counted as a throw. Thrown in the same quarter of a
          second as that key, it can make the look miss that the other thing is still in the hand.
        - aimed() and the two counts are of the newest join's Throwing only (world.throwing)."""
        world, life = self.world, getattr(self.world, "life", None)
        if world.room_bits is None or life is None or world.player is None:
            return
        if world.used_bits(wild=False) + self._kept() + bits > world.thing_room:
            return
        here, now = world.player.position[:2], getattr(world, "life_clock", world.clock)
        for resident in sorted(life.interest.numbers, key=lambda r: -math.dist(r.where(now)[0][:2], here)):
            if world.used_bits() + bits <= world.thing_room:
                return
            if life.interest.numbers.get(resident) not in self._aimed:
                life.interest.hide_one(resident)

    def aimed(self) -> frozenset:
        """The numbers of the things something of this join is thrown at now, from the hand until it has hit.
        For whoever chooses what the game is told about: _make_way here, and the animals' look
        (interest.Interest.thrown_at)."""
        return frozenset(number for number in self._aimed if number is not None)

    def _kept(self) -> int:
        """The bits of the wild animals that make no way now: those something is thrown at (_aimed), and for the moment
        of Throwing._look the one at whose feet a tomahawk lies unseen. So room that only they could give is not counted
        (_make_way, _has_room)."""
        world, life = self.world, getattr(self.world, "life", None)
        shown = set(life.interest.numbers.values()) if life is not None else ()
        return sum(world.things[n].bits for n in set(self._aimed) if n in shown and n in world.things)

    def _has_room(self) -> bool:
        """For one more thing and the announced number of its mesh, with the animals out of the way that make way."""
        world = self.world
        return world.room_bits is None or world.used_bits(wild=False) + self._kept() + 2 * world.THING_BITS <= world.thing_room

    def _asset(self, path: str) -> int | None:
        from . import people
        known = people.number_of(path + "." + path.rsplit("/", 1)[1])
        return known if known is not None else self._announce(path)

    def _add(self, spawn, announced: int | None) -> int | None:
        try:
            self._make_way(self.world.bits_of(spawn))
            number = self.world.add_thing(spawn).number
        except Exception as ex:  # noqa: BLE001 - no room, no layout: the throw still counts
            log.warning("[THROW] nothing to see: %s: %s", type(ex).__name__, ex)
            if announced is not None:
                self._release_number(announced)
            return None
        self._shown[number] = announced
        return number

    def _add_mesh(self, row: Thrown, place, yaw: float) -> int | None:
        """The thing with its own mesh, when ALTA_THROW has "mesh". Made like the arrow of the bow (tracer.py): script 36
        on the plainest item."""
        if "mesh" not in (parts() or ()) or not row.mesh:
            return None
        from . import loot
        mesh = self._asset(row.mesh)
        if mesh is None:
            return None
        announced = mesh if mesh in NUMBERS.values() else None
        try:
            spawn = loot._spawn(loot.BAG_CARRIER, loot.placed(mesh), place, yaw)
        except Exception as ex:  # noqa: BLE001
            log.warning("[THROW] nothing to see: %s: %s", type(ex).__name__, ex)
            if announced is not None:
                self._release_number(announced)
            return None
        return self._add(spawn, announced)

    def _away(self, number: int | None) -> None:
        if number is None:
            return
        self.flying.discard(number)
        self.world.remove_thing(number)
        announced = self._shown.pop(number, None)
        if announced is not None:
            self._release_number(announced)

    def _put(self, entity, row: Thrown, place, pitch: float, yaw: float, t: float) -> None:
        """The thing at this place of its flight, turned as its mesh sits on it (READ: VisualRelativeRotation; a mesh that
        lies across the thing, yaw -90, shows the flight's pitch as the thing's roll, as tracer.py reckons it)."""
        from . import spawns
        spawns.put(entity, place, None, max(1, self.world.producer.frame_index + 1) + getattr(self.world, "frames_ahead", 0))
        round_ = pitch + row.spin * t
        if abs(abs(row.turn) - 90.0) < 1.0:
            entity.rotation = (0.0, yaw + row.turn, -round_ % 360.0)
        else:
            entity.rotation = ((round_ + row.tilt) % 360.0, yaw + row.turn, 0.0)

    @staticmethod
    def _behind(row: Thrown, place, pitch: float, yaw: float) -> tuple:
        """Where the thing is when what flies (its tip) is at `place`: a spear's mesh sits behind it."""
        flat = math.cos(math.radians(pitch))
        ahead = flat * math.cos(math.radians(yaw)), flat * math.sin(math.radians(yaw)), math.sin(math.radians(pitch))
        return tuple(p - row.behind * a for p, a in zip(place, ahead))

    def _fly(self, key: str, row: Thrown, way) -> int | None:
        """Puts the thing into the world and moves it along its way, a step of the world at a time. -> its number."""
        number = self._add_mesh(row, way.shown(0.0), way.turned(0.0)[1])
        if number is None:
            return None
        began = self.world.clock
        self.flying.add(number)

        def move():
            thing = self.world.things.get(number)
            if thing is None or number not in self.flying:
                return
            t = min(way.seconds, self.world.clock - began)
            pitch, yaw = way.turned(t)
            self._put(thing.entity, row, self._behind(row, way.shown(t), pitch, yaw), pitch, yaw, t)
            if t < way.seconds:
                self.world.at(self.world.clock, move)                # the next step of the world
        move()
        return number

    def _fx(self, place, sound: str | None = None, effect: str | None = None) -> None:
        """ALTA_THROW=fx: a sound and an effect at a place, told to two helpers like the player's own bang and flash. With
        ALTA_SOUNDS the sound goes to the helpers of sound.py, which the game has taken many times."""
        if "fx" not in (parts() or ()):
            return
        if sound and self._speaks():
            from . import sound as sounds
            sounds.play(self.world, sound.rsplit("/", 1)[1], place)
            sound = None
        if not (sound or effect) or not self._ensure_helpers():
            return
        from . import own_shot
        from .inventory import AssetRef
        numbers = {"sound": self._asset(sound) if sound else None, "effect": self._asset(effect) if effect else None}
        self._fx_turn = turn = self._fx_turn + 1
        self._fx_told.update((what, turn) for what, number in numbers.items() if number is not None)
        member = {"sound": own_shot.PARTS["sound"][3], "effect": own_shot.PARTS["flash"][3]}
        place = tuple(float(v) for v in place)
        from .sound import FAR, MOVES                       # as there: a helper that comes from afar is moved first, then told
        wait = MOVES if math.dist(place, self._fx_place[0]) > FAR else 0.0
        self._fx_place[:] = [place]

        def tell():
            frame = max(1, self.world.producer.frame_index + 1)
            for what, number in numbers.items():
                if number is not None and what in self._helpers:
                    gun = self._helpers[what]
                    gun.values[member[what]] = AssetRef(number)
                    gun.fire(frame, 0, 0, 0.0)

        def forget():
            # A helper must not name a number that is not announced any more, should its data ever go out again.
            for what, number in numbers.items():
                if (self._fx_told.get(what) == turn and what in self._helpers           # not what was told since then
                        and self._helpers[what].values.get(member[what]) == AssetRef(number)):
                    del self._helpers[what].values[member[what]]

        def go():
            own_shot.when_there(self.world, [HELPERS[what] for what in self._helpers], tell, "the sound of a thrown thing")
        self.world.at(self.world.clock + wait, go) if wait else go()
        self.world.at(self.world.clock + 4.0, forget)
        for number in filter(None, numbers.values()):
            if number in NUMBERS.values():
                self._release_number(number)                         # stays announced 5 s after its last use: long enough to be told

    @staticmethod
    def _speaks() -> bool:
        from . import sound
        return sound.on()

    def _ensure_helpers(self) -> bool:
        """The two helpers are in the world, or come now (at the throw, so that they are there when it goes off)."""
        if "fx" not in (parts() or ()) or self._helpers_dead or self.stale:
            return False                                 # stale: a fuse of the last join is over. What it announced in this one
                                                         # stayed announced (drop), and its helpers would take the new ones' numbers
        if not self._helpers:
            try:
                self._helpers = self._make_helpers()
            except Exception as ex:  # noqa: BLE001 - no bang is better than no throw
                log.warning("[THROW] no sound and no effect: %s: %s", type(ex).__name__, ex)
                self._helpers_dead = not isinstance(ex, NoRoom)       # full messages: the next throw tries it again
                return False
        return True

    def _make_helpers(self) -> dict:
        """own_shot.helper twice (once when sound.py has the sounds), standing where the last thing went off in place of at
        the barrel."""
        from . import own_shot, spawns
        world = self.world
        self._fx_place = [self.combat.feet()]
        wanted = (("effect", "flash"),) if self._speaks() else (("sound", "sound"), ("effect", "flash"))
        bits = len(wanted) * world.THING_BITS
        if world.room_bits is not None and world.used_bits(wild=False) + bits > world.room_bits:
            raise NoRoom(f"the messages have no room for {len(wanted)} more things")
        frame, made = max(1, world.producer.frame_index + 1, getattr(world, "_last_scripted", 0)), {}
        for step, (what, part) in enumerate(wanted, 1):
            recipe, script, members, _value, _number = own_shot.PARTS[part]
            appear = frame + step * spawns.DS_FRAME_STEP

            def build(recipe=recipe, script=script, members=members, what=what, appear=appear):
                e, gun = own_shot.helper(self.combat, recipe, script, members, HELPERS[what], appear)

                def place(frame, e=e):
                    back = P.record_moved(e, (tuple(self._fx_place[0]), (0.0, 0.0, 0.0)), frame)
                    return P.encode_movement_bucket(e.position, frame_offset=back, rotation=e.rotation)
                e.bucket_payloads[P.MOVEMENT_BUCKET] = place
                return e, gun
            P.try_out([build()[0]])
            made[what] = build()
        for entity, _gun in made.values():
            world.producer.add_entity(entity)
        if hasattr(world, "_last_scripted"):
            world._last_scripted = frame + len(made) * spawns.DS_FRAME_STEP
        self._room(-bits)
        log.info("[THROW] the helpers for sound and effect are in the world (entities %s)", ", ".join(str(HELPERS[what]) for what in made))
        return {what: gun for what, (_entity, gun) in made.items()}

    # -- the item in the left hand (ALTA_THROW=hand) --------------------------------------
    def _in_hand(self, key: str, until: float) -> None:
        if "hand" not in (parts() or ()) or not THROWN[key].hand or self.anim is None:
            return
        # Announced here and not in hand(): a message must not get longer after the room in it was worked out (medical.py).
        numbers = (self._announce("attach_ik_l_socket", "attach_ik_l_socket"), self._asset(HAND_GRAPH), self._asset(THROWN[key].hand))
        self._hand = (key, until, self.started, numbers)
        self.anim.version += 1                                        # the body's scripts go out again

        def out():
            for number in numbers:
                if number in NUMBERS.values() or number in WORDS.values():
                    self._release_number(number)
            if self._hand and self._hand[1] <= self.world.clock + 1e-6:
                self._hand = None
                self.anim.version += 1
        self.world.at(until, out)

    def hand(self, instances: list, entity: int) -> list:
        """The body's script instances with one more copy of script 450: the item's MeshInHand on the left hand's socket,
        as DR_Thrower's state 10 shows it. Called after weapons.with_hand, which takes every copy of 450 out first."""
        if not self._hand or "hand" not in (parts() or ()):
            return instances
        from . import weapons
        from .inventory import AssetRef
        _key, _until, count, (socket, graph, mesh) = self._hand
        body = next((n for n, net, _ in instances if net == weapons.BODY_SCRIPT), None)
        shape = weapons.recorded(weapons.MESH_SCRIPT)
        if body is None or shape is None or shape.get("var_members") != weapons.MESH_MEMBERS:
            return instances
        if None in (socket, graph, mesh):
            return instances
        number = max(n for n, _, _ in instances) + HAND_ABOVE + count
        values = {1: P.Text(socket), 4: P.NodeHandle(entity, body, weapons.BODY_SCENE_STATE),
                  5: P.NodeHandle(entity, number, weapons.MESH_STATE), 7: AssetRef(graph), 9: AssetRef(mesh)}
        return instances + [(number, weapons.MESH_SCRIPT, dict(shape, var_values=values, branch_value=0))]

    def _swing_arm(self) -> None:
        """ALTA_THROW=arm. READ DR_PlayerAnimation, actions 158 and 159: from the key on, 0.1 s, the other word each time. A key
        makes the body's message wait some frames (server.update_frame), often longer than that (MEASURED: two throws of four
        were never told), so the 0.1 s begin with the message that carries the word."""
        if "arm" not in (parts() or ()) or self.anim is None:
            return
        number = self._announce(*(("Throw1",) * 2 if self.started % 2 else ("Throw2",) * 2))
        if number is None:
            return
        arm = self._arm = [number, None]
        self.anim.version += 1
        self.world.at(self.world.clock + ARM_LATE, lambda: self._arm_down(arm))

    def _arm_down(self, arm: list) -> None:
        if arm[0] is None:
            return
        self._release_number(arm[0])
        arm[0] = None
        if self._arm is arm:
            self._arm = None
        self.anim.version += 1

    def arm(self, net: int, state: dict) -> dict:
        """The body's state with the throw as HandState, while the arm throws. A shot goes before it (READ, states 16 to 20)."""
        from .body_anim import ANIMATION_NETID, SIM_MEMBERS, VAR
        arm = self._arm
        if net != ANIMATION_NETID or state.get("var_members") != SIM_MEMBERS or arm is None:
            return state
        word = getattr(self.anim, "_hand_state", lambda: ("", ""))()[1]
        if word.startswith("Shoot"):
            return state
        if arm[1] is None:                                            # the first message that carries it: its 0.1 s begin now
            arm[1] = self.world.clock + ARM_SHOWN
            self.world.at(arm[1], lambda: self._arm_down(arm))
        return dict(state, var_values={**(state.get("var_values") or {}), VAR["HandState"]: P.Text(arm[0])})

    # -- the chat -------------------------------------------------------------------------
    def command(self, rest: str) -> str:
        """/throw, /throw list, /throw use dynamite, /throw spear. Raises ValueError with what is wrong."""
        word, _, more = rest.strip().partition(" ")
        word = word.lower()
        if word in ("list", "status"):
            have = self.carried()
            wait = max(0.0, self.ready_at - self.world.clock)
            lines = [f"{THROWN[k].name} x{n:g}" + (" (in the slot)" if k == self.aux else "") for k, n in have.items()]
            return ("You carry: " + (", ".join(lines) or "nothing to throw") + f". {self.throws} thrown, {self.hits} hits, "
                    f"{self.kills} kills, {len([x for x in self.lying if x.owner])} to pick up"
                    + (f", ready in {wait:.1f} s." if wait else "."))
        if word == "use":
            return self.use(more)
        if word == "spear":
            anim = self.anim
            key = anim.slots.get(getattr(anim, "slot", 0)) if anim is not None and getattr(anim, "slot", 0) else None
            if key not in THROWN or not THROWN[key].held:
                raise ValueError("no spear is in your hand")
            self.throw_held(key)
            return f"{THROWN[key].name}: thrown."
        if word:
            self.use(rest)
        before = self.started
        said = self.throw()
        if self.started == before:
            return f"Not yet: the slot is ready in {max(0.0, self.ready_at - self.world.clock):.1f} s."
        return (said + " " if said else "") + f"{THROWN[self.aux].name}: thrown where you look."

    def __str__(self) -> str:
        return (f"throwing: slot {self.aux or 'empty'}, {self.throws} thrown, {self.hits} hits, {len(self.lying)} lying, "
                f"{len(self.fires)} fires")


# --- what ds/server.py calls; each does nothing without ALTA_THROW -----------------------------------------------------
_joined: Throwing | None = None                                      # the one of the newest join

def from_env(server) -> Throwing | None:
    """The thrown weapons of this join; None without ALTA_THROW or without combat. Never raises."""
    if not enabled():
        return None
    try:
        from . import pick_throw                                      # ALTA_THROW_PICK: one more row of THROWN, or none
        pick_throw.install()
        combat = getattr(server, "combat", None)
        if combat is None:
            log.warning("[THROW] off: it needs shots that hit (ALTA_COMBAT=1) and the weapons' animation")
            return None
        panels = getattr(server, "panels", None)
        lines = getattr(getattr(panels, "chat", None), "lines", None)
        anim = getattr(server, "body_anim", None)
        ours = {number: P.ds_asset_id(path + "." + path.rsplit("/", 1)[1]) for path, number in NUMBERS.items()}
        ours.update((number, word) for word, number in WORDS.items())
        ours.update((number, P.ds_asset_id(path)) for path, number in SCRIPTS.items())
        for number, thing in ours.items():                            # what an older join left announced: its things are gone
            if P.ANNOUNCED.get(number) == thing:
                del P.ANNOUNCED[number]
        t = Throwing(server.world, combat, anim if hasattr(anim, "slots") else None, getattr(server, "giver", None),
                     lines.append if lines is not None else None, getattr(panels, "_changed", None))
        global _joined
        if _joined is not None:
            _joined.stale = True
        _joined = t
        items = getattr(server, "item_moves", None)
        if items is not None:
            # 10: the outermost of a right click. A thrown weapon goes to the auxiliary slot and nobody else is asked;
            # everything else goes on to the clothing (gameplay.py, 20) and then to the weapons. A Throwing of an older
            # join on the same backpack gives way to this one.
            hooks.on(items, "on_equip").add(lambda go, key, entity, at: t.equipper(go if go.more else None)(key, entity, at),
                                            order=10, name="throwing", kind="around", replace=True)
        if anim is not None and hasattr(anim, "on_blow"):
            blows = hooks.on(anim, "on_blow")                         # behind it: combat.blow (ALTA_BLOWS)
            while getattr(blows.base, "throwing", False):             # a Throwing that was put there by hand: what it had behind it
                blows.base = blows.base.__self__._prev_blow
            # 20, around: a thrown spear ends the swing before the blow (combat.py) and the gathering (gathering.py, 30);
            # the digging (stations.py, 10) stands outside and still hears of it. A Throwing of an older join gives way.
            blows.add(lambda go, how: t._blow(how, go), order=20, name="throwing", kind="around", replace=True)
        log.info("[THROW] on%s: E throws what is in the auxiliary slot; %d thrown weapons are known",
                 "".join(f", {p}" for p in sorted(parts() or ())), len(THROWN))
        return t
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[THROW] nothing can be thrown: %s: %s", type(ex).__name__, ex)
        return None


def with_hand(throwing, instances: list, entity: int, mode: int) -> list:
    """After weapons.with_hand: the thrown weapon in the left hand, with ALTA_THROW=hand. Never raises."""
    if throwing is None or mode != 2:
        return instances
    try:
        return throwing.hand(instances, entity)
    except Exception as ex:  # noqa: BLE001
        log.warning("[THROW] nothing in the left hand: %s: %s", type(ex).__name__, ex)
        return instances


def body_state(throwing, net: int, state: dict) -> dict:
    """HOOK ds/server.py state_now, after the arms' own words: the arm that throws, with ALTA_THROW=arm. Never raises."""
    if throwing is None or throwing._arm is None:
        return state
    try:
        return throwing.arm(net, state)
    except Exception as ex:  # noqa: BLE001
        log.warning("[THROW] the arm does not throw: %s: %s", type(ex).__name__, ex)
        return state
