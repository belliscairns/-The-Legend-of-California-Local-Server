"""What flies when the player shoots: a bullet's tracer and the bow's arrow (ALTA_TRACER). Off unless it is set: NOT SEEN in the game.

  Several with a comma: beam,arrow,impact.
  ALTA_TRACER=1          both: the tracer of every gun and the arrow of the bow
  ALTA_TRACER=arrow      only the arrow (made of what was SEEN drawn before: the mesh of a thing that lies in the world)
  ALTA_TRACER=beam       only the tracer (its list of records is sent in a form that is INFERRED: try it alone)
  ALTA_TRACER=impact     only where the bullet hits: a puff of earth and the sound of it, blood on a body (see THE IMPACT)
  ALTA_TRACER=plain      the tracer effect without its two places: shows whether the effect is taken at all
Read at every shot, so it can be switched while the game runs. Called from own_shot.fired, which combat.Combat.fire calls.

How the original does it (READ, reader/out/DR_Component_BasicProjectile.txt, script 22): a bullet or an arrow is a thing of its own
that the game moves itself (Ballistic Movement State). While it flies, its state 56 shows ProjectileData.TrailVFX with the
parameters "Beam Start" (where it started) and "Beam End" (where it is now), and its mesh is ProjectileData.Visual.
NOT BUILT, and why: that thing needs script 22 with 50 branch bits, the record STU_ProjectileSettings (625, 34 members) and four
more parts (water, whizzing past, the impact, each a script part of its own) whose bits the reader could not number, and its
recipe is made by the weapon's script, which the server does not run either. Too much of it would be a guess.

THE TRACER (guns). One more DR_OutroVFX (script 2530, see own_shot.py), entity 49, stands at the barrel. A shot tells it "your
second action happened" with
  Effect        NS_Tracer, number 13 in the game's dictionary. READ: TrailVFX of all eight guns the server knows
                (reader/out/all_DCR.txt, DCR_Weapon_*).
  EffectParams  a list of two STU_EffectParameter: {Id "Beam Start", Position the barrel} and {Id "Beam End", Position where
                the shot ends}. The two names are READ from state 56; they are not in the dictionary, so they are announced
                as 12340 and 12341 (producer.ANNOUNCED; a text announced like that was SEEN to work, run 184311).
  STU_EffectParameter is type 314 with 12 members, member 0 Id, member 4 Position: READ by
  emulator_out/swarm4/game-side/overview/record_numbers.py STU_EffectParameter (the same in both lists of the running game's
  types, step6/i1items/global_types.json). Position is an optional FDSParentTransform, whose members are READ from
  step6/types_live.txt: Location, Rotation, Socket, Parent, bWorldSpaceRotation. Only Location is sent, so it is a place in
  the world.
INFERRED: how a list of records with an optional transform inside is written. Each layer by itself is how the server writes
things that were seen to work (a list of records: the bandits' clothes; an optional: the backpack's slot counts; three numbers
as a place: solid bodies), but this combination was never in a game. A wrong form makes the game misread what follows.
UNKNOWN: what NS_Tracer draws when it is started once with a fixed end, in place of an end that moves with the bullet, and
whether it goes away by itself. The original also gives it isNPC, OnImpact, LocalPlayer and Index; they are left out.

THE ARROW (bow). READ, DCR_Weapon_WoodenBow: Visual SM_Arrow_A (number 200 in the dictionary), 30 units behind the arrow's
place and turned -90 degrees; speed 6000, gravity 980; it sticks where it hits. Here it is a thing that lies in the world and
shows that mesh, made exactly like the sack of dropped things (loot.placed: script 36 on the plainest item; SEEN drawn, run
162121), and the server moves it along the flight, a step of the world at a time. Where it ends it stays for a while.
OURS: how long it stays (the original: 600 s), that one which hit somebody is taken away at once (it cannot be hung on a body),
at most four at a time, and its roll: the mesh is turned -90, so the arrow's pitch is the thing's roll (the sign is worked
out from Unreal's rule for a rotator, not seen).
UNKNOWN: how smoothly the game shows a thing that the server moves 100 units a frame.

THE IMPACT (23 December 2026). READ: a bullet's ProjectileData names ImpactWorldSound AAE_Imp_Bullet_Medium_World and
ImpactUnitSound ..._Unit (the shotguns and the bolt action have their own), and the damage of a body shows NS_Blood_Entry.
Two more helpers like those of own_shot.py (SEEN: that form gives the player's own bang and flash), entities 98 and 99. They are
put where the shot ends when it leaves the barrel and told "play where you stand" when the bullet gets there.
OURS: the effect on the ground. The game picks one by the surface it hits, which this server cannot know: earth is taken.
A miss that meets no ground makes none. A shotgun gets one, in the middle.

Where the shot ends: the middle of the aim, without the spread (the real bullets of that shot may have gone a little
elsewhere; a shotgun gets one tracer). A miss ends in the ground, or after FAR units when the ground is not known."""
from __future__ import annotations

import logging
import math
import os
import re
from dataclasses import dataclass, replace

from . import own_shot
from . import producer as P
from .. import switches

log = logging.getLogger("ds.tracer")

KNOWN = ("beam", "plain", "arrow", "impact")
_FX = "/Game/Alta/VFX/Particles/Weapon/"
BEAM_NUMBER = 49                                     # entity: used by nothing else, see own_shot.PARTS
BEAM = {"beam": (own_shot.PARTS["flash"][0], 2530, 5, 4, BEAM_NUMBER)}        # one more DR_OutroVFX
EFFECT, PARAMS = 4, 0                                # READ: its variables Effect and EffectParams in Remote form
TRACER = _FX + "NS_Tracer.NS_Tracer"                 # READ: TrailVFX of every gun
PARAMETER, PARAMETER_MEMBERS, ID, POSITION = 314, 12, 0, 4          # READ: STU_EffectParameter
WORDS = {"Beam Start": 12340, "Beam End": 12341}     # READ: the names. The numbers are free ones above the dictionary's 12,281
_ARROW = "/Game/Alta/Gameplay/Weapons/Bow/SM_Arrow_A.SM_Arrow_A"
# READ: ProjectileSettings.Visual, all_DCR.txt lines 43634 and 44797 on. bow.py takes every key here for a bow that is drawn.
ARROWS = {"wooden_bow": _ARROW, "recurve_bow": _ARROW}
ARROW_BACK, ARROW_TURN = 30.0, -90.0                 # READ: VisualRelativeLocation X=-30, VisualRelativeRotation Yaw=-90
_SFX = "AAE_Imp_Bullet_"
IMPACTS = {"hit": (own_shot.PARTS["flash"][0], 2530, 5, 4, 98), "thud": (own_shot.PARTS["sound"][0], 1174, 4, 2, 99)}
SOIL, BLOOD = 3813, 321                              # NS_Impact_Pickaxe_Soil, NS_Blood_Entry: numbers of the dictionary
THUDS = {"shotgun": (84, 14), "rifle_bolt_action": (1288, 1287)}      # (ground, body): Shotgun_World, Sniper_World / _Unit
THUD = (41, 14)                                      # Medium_World, Medium_Unit
CHIPS = {"trees": 8292, "rocks": 2896}               # NS_Tree_Sapling_BranchImpact, NS_Impact_Pickaxe_Stone
CHIPS_OF = {"cottonwood": 11362, "quaking_aspen": 10036, "blue_oak": 10098, "live_oak": 9112, "scrub_oak": 9896, "foothill_pine": 8810,
            "yellow_pine": 7176, "monterey": 9376, "juniper": 7336, "leyland": 7384, "manzanita": 7661, "redshank": 11126,
            "redwood": 10672, "fan_palm": 8156}       # NS_Tree_<kind>_BranchImpact, by a word of the mesh's name
WOOD = "AAE_Imp_Damageable_Medium_Wood"
SOONEST = 0.05                                       # OURS: the helpers are moved there first, then told
FAR = 20000.0                                        # OURS: units a miss flies at most when no ground stops it
STAYS, IN_BODY, MOST = 8.0, 0.3, 2                   # OURS: seconds an arrow stays in the ground / after a hit; how many at once


def chips(cover: tuple | None) -> int | None:
    """The effect where a shot ends in a tree or a rock (cover.py), a number of the dictionary; None: the ground's own."""
    if cover is None:
        return None
    mesh = getattr(cover[1], "mesh", "").lower()
    return next((n for word, n in CHIPS_OF.items() if word in mesh), None) or CHIPS.get(cover[0])


def parts() -> frozenset:
    """What ALTA_TRACER asks for, of KNOWN."""
    said = switches.text("ALTA_TRACER", "0").strip().lower()
    if said in ("", "0", "off", "no", "false"):
        return frozenset()
    if said in ("1", "on", "yes", "true", "all"):
        return frozenset(("beam", "arrow"))
    return frozenset(word for word in re.split(r"[,+ ]+", said) if word in KNOWN)


def on() -> bool:
    return bool(parts())


class ParentTransform:
    """A place in the world as the game's FDSParentTransform (Location, Rotation, Socket, Parent, bWorldSpaceRotation):
    only the Location is said, the other four stay as they are in a new one (no parent: the world)."""

    def __init__(self, place) -> None:
        self.place = tuple(float(v) for v in place)
        if len(self.place) != 3 or not all(math.isfinite(v) for v in self.place):
            raise P.BucketPayloadUnknown(f"{place} is not a place")

    def write_delta(self, p) -> int:
        from .animals import Vector
        from .inventory import Asker
        q = Asker(p)
        q.value(Vector(self.place))                  # Location
        q.no(4)                                      # Rotation, Socket, Parent, bWorldSpaceRotation
        return q.noes


def parameter(word: str, place):
    """One STU_EffectParameter: its name and a place."""
    from .inventory import Optional_, StructOf
    return StructOf(PARAMETER, PARAMETER_MEMBERS, {ID: P.Text(WORDS[word]), POSITION: Optional_(ParentTransform(place))})


@dataclass(frozen=True)
class Flight:
    """One shot's way: from the eye where the player looks, pulled down as combat.py reckons it. Shown from the barrel."""
    eye: tuple
    barrel: tuple
    ahead: tuple
    speed: float
    seconds: float                                   # until it hits somebody or the ground, or is FAR away
    hit: int | None                                  # whom
    cover: tuple | None = None                       # cover.stop: ("trees", "rocks", "houses", "built" or "doors", the tree or rock) that ends it

    def at(self, t: float) -> tuple:
        """Where the bullet is after `t` seconds."""
        from .combat import GRAVITY
        t = min(max(0.0, t), self.seconds)
        return (self.eye[0] + self.ahead[0] * self.speed * t, self.eye[1] + self.ahead[1] * self.speed * t,
                self.eye[2] + self.ahead[2] * self.speed * t - GRAVITY * t * t / 2)

    def shown(self, t: float) -> tuple:
        """Where it is drawn: it leaves the barrel, not the eye, and comes onto its true way as it flies."""
        t = min(max(0.0, t), self.seconds)
        left = 1.0 - t / self.seconds if self.seconds > 0 else 0.0
        return tuple(p + (b - e) * left for p, b, e in zip(self.at(t), self.barrel, self.eye))

    def turned(self, t: float) -> tuple:
        """(pitch, yaw) in degrees of the way it goes after `t` seconds."""
        from .combat import GRAVITY
        t = min(max(0.0, t), self.seconds)
        x, y, z = self.ahead[0] * self.speed, self.ahead[1] * self.speed, self.ahead[2] * self.speed - GRAVITY * t
        return math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x))


def down(way: Flight, ground, above: float, below: float) -> float:
    """The second in which it meets the ground, between one when it is above and one when it is below. A step is up to 5 m
    long: without this the puff of a shot at the ground was as far under it and behind the crosshair."""
    above = max(0.0, above)
    for _ in range(8):
        middle = (above + below) / 2
        x, y, z = way.at(middle)
        low = ground(x, y)
        if low is not None and z < low:
            below = middle
        else:
            above = middle
    return above


def flight(combat, shot) -> Flight:
    """The way of a shot fired now, down the middle of the aim. Changes nothing: no dice are thrown."""
    from .combat import STEP, facing
    eye, ahead = combat.eye(), facing(combat.pitch, combat.yaw)
    hit, _miss = combat.trace(eye, ahead, shot, combat.targets(shot))
    if hit is not None:
        return Flight(eye, own_shot.muzzle(combat), ahead, shot.speed, max(0.0, hit.after), hit.number)
    whole = Flight(eye, own_shot.muzzle(combat), ahead, shot.speed, FAR / shot.speed, None)
    seconds, step, t = whole.seconds, min(STEP, 500.0 / shot.speed), 0.0
    while combat.ground is not None and t < whole.seconds:
        t = min(whole.seconds, t + step)
        x, y, z = whole.at(t)
        low = combat.ground(x, y)
        if low is not None and z < low:
            seconds = down(whole, combat.ground, t - step, t)
            break
    from . import cover                              # a trunk, a rock, a house, a built wall or a shut door ends it before that
    stop = cover.stop(combat, eye, ahead, shot.speed, seconds)
    if stop is not None:
        return Flight(eye, whole.barrel, ahead, shot.speed, stop[0], None, stop[1:])
    return Flight(eye, whole.barrel, ahead, shot.speed, seconds, None)


class Tracer:
    """What flies for one player. `combat` knows where the eye is, where it looks and whom a shot meets."""

    def __init__(self, combat) -> None:
        self.combat, self.world = combat, combat.world
        self.gun = None                              # the Gunfire of the tracer's helper, once it is made
        self.dead = False                            # it could not be made: said once, then quiet
        self.told = 0                                # tracers the game was told of
        self.counted = False                         # the room the two names take is taken off this game's messages
        self.impacts: dict = {}                      # "hit" / "thud" -> its Gunfire
        self.no_impacts = False                      # they could not be made
        self.spot = (0.0, 0.0, 0.0)                  # where the last shot ended: there the two stand
        self.landed = 0                              # impacts the game was told of
        self.arrows: list[int] = []                  # the arrows in the world, the oldest first
        self.nocked = None                           # (key, thing number, tip) while the bow is drawn
        self.flown = 0                               # arrows that were put into the world

    def fired(self, key: str) -> None:
        """The weapon `key` went off just now."""
        from .combat import SHOTS
        shot, want = self.combat.shot_of(key), parts()
        if shot is None or not want or self.world.player is None:
            return
        if key in ARROWS:
            if "arrow" in want:
                self._arrow(key, shot)
            return
        if want & {"beam", "plain"}:
            self._beam(key, shot, "beam" in want)
        if "impact" in want:
            self._impact(key, shot)

    # -- the impact --
    def _helpers(self) -> bool:
        if self.impacts:
            return True
        try:
            self.impacts = own_shot.make(self.combat, IMPACTS, lambda: self.spot)
        except Exception as ex:  # noqa: BLE001 - no puff is better than no shot
            log.warning("[SHOT] no impacts: %s: %s", type(ex).__name__, ex)
            self.no_impacts = True
            return False
        log.info("[SHOT] the helpers for your impacts are in the world (entities 98 and 99)")
        return True

    def burst(self, spot: tuple, effect: int, what: str) -> None:
        """This effect at this place, now, without a shot (blow_shows.py)."""
        from .inventory import AssetRef
        if self.no_impacts:
            return
        self.spot = spot
        if not self._helpers():
            return

        def tell():
            if self.spot == spot:
                self.impacts["hit"].values[IMPACTS["hit"][3]] = AssetRef(effect)
                self.impacts["hit"].fire(max(1, self.world.producer.frame_index + 1), 0, 0, 0.0)
                self.landed += 1
        own_shot.when_there(self.world, [IMPACTS["hit"][4]], tell, "the blood of " + what)

    def _impact(self, key: str, shot) -> None:
        from . import barrel
        from .inventory import AssetRef
        way = flight(self.combat, shot)
        if self.no_impacts or (way.hit is None and way.seconds >= FAR / way.speed):
            return                                   # it flew off into the sky
        self.spot = way.at(way.seconds)
        if not self._helpers():
            return
        thuds = next((pair for word, pair in THUDS.items() if key.startswith(word)), THUD)
        body, spot = way.hit is not None, self.spot

        own = chips(way.cover)
        self._knock(way)

        def tell():
            if self.spot != spot:
                return                               # a later shot has moved them on already
            frame = max(1, self.world.producer.frame_index + 1)
            for what, number in (("hit", barrel._test("impact", key) or (BLOOD if body else own or SOIL)), ("thud", thuds[body])):
                self.impacts[what].values[IMPACTS[what][3]] = AssetRef(number)
                self.impacts[what].fire(frame, 0, 0, 0.0)
            self.landed += 1
        self.world.at(self.world.clock + max(SOONEST, way.seconds), lambda: own_shot.when_there(
            self.world, [row[4] for row in IMPACTS.values()], tell, "the impact of " + key))

    def _knock(self, way: Flight) -> None:
        """A shot into a trunk is heard there."""
        if way.cover is not None and way.cover[0] == "trees":
            from . import sound
            sound.play(self.world, WOOD, place=way.at(way.seconds), after=way.seconds)

    # -- the tracer --
    def _announce(self) -> bool:
        """The two names get their numbers, before the first message that uses them and the same ones for ever. Every
        message says them from then on (MEASURED: 220 bits), so that much less is left for things. False: a number is taken."""
        new = {number: word for word, number in WORDS.items() if number not in P.ANNOUNCED}
        if any(P.ANNOUNCED.get(number, word) != word for word, number in WORDS.items()):
            self.dead = True
            log.warning("[SHOT] no tracer: the numbers %s are taken by something else", sorted(WORDS.values()))
            return False
        P.ANNOUNCED.update(new)
        if not self.counted:                         # once a game: the names stay announced when the game joins again
            self.counted = True
            said = P.BitWriter()
            P.write_announced(said, dict((number, word) for word, number in WORDS.items()))
            if self.world.room_bits is not None:
                self.world.room_bits -= said.num_bits
        return True

    def _beam(self, key: str, shot, places: bool) -> None:
        from . import people
        from .inventory import AssetRef, ListOf
        effect = people.number_of(TRACER)
        from . import barrel                         # ALTA_GUN_BARREL: from the barrel of the gun in the hand
        if places and barrel.streak(self.combat, key, flight(self.combat, shot)):
            return
        if self.dead or effect is None:
            return
        if places and not self._announce():
            return
        if self.gun is None:
            try:
                self.gun = own_shot.make(self.combat, BEAM)["beam"]
            except Exception as ex:  # noqa: BLE001 - no tracer is better than no shot
                log.warning("[SHOT] no tracer: %s: %s", type(ex).__name__, ex)
                self.dead = True
                return
            log.info("[SHOT] the helper for your tracer is in the world (entity %d)", BEAM_NUMBER)
        way = flight(self.combat, shot)
        values = {EFFECT: AssetRef(effect)}
        if places:
            values[PARAMS] = ListOf(parameter("Beam Start", way.barrel), parameter("Beam End", way.at(way.seconds)))

        def tell():
            self.gun.values.pop(PARAMS, None)
            self.gun.values.update(values)
            self.gun.fire(max(1, self.world.producer.frame_index + 1), 0, 0, 0.0)
            self.told += 1
        own_shot.when_there(self.world, [BEAM_NUMBER], tell, "the tracer of " + key)

    # -- the arrow --
    def _put(self, entity, way: Flight, t: float) -> None:
        pitch, yaw = way.turned(t)
        self._pose(entity, way.shown(t), pitch, yaw)

    def _pose(self, entity, tip, pitch, yaw) -> None:
        from . import spawns
        ahead = (math.cos(math.radians(pitch)) * math.cos(math.radians(yaw)),
                 math.cos(math.radians(pitch)) * math.sin(math.radians(yaw)), math.sin(math.radians(pitch)))
        place = tuple(p - ARROW_BACK * a for p, a in zip(tip, ahead))
        spawns.put(entity, place, None, max(1, self.world.producer.frame_index + 1) + getattr(self.world, "frames_ahead", 0))
        entity.rotation = (0.0, yaw + ARROW_TURN, -pitch)            # (pitch, yaw, roll): the mesh lies across the thing

    def _away(self, number: int) -> None:
        if number in self.arrows:
            self.arrows.remove(number)
            self.world.remove_thing(number)

    def lower(self) -> None:
        if self.nocked is not None:
            self.world.remove_thing(self.nocked[1])
            self.nocked = None

    def nock(self, key: str, progress: float) -> None:
        """Move the arrow back along the player's line of aim as the string is drawn."""
        from .combat import facing
        c = self.combat
        ahead = facing(c.pitch, c.yaw)
        tip = tuple(p + a * (36.0 * (1.0 - progress)) for p, a in zip(own_shot.muzzle(c), ahead))
        thing = self.world.things.get(self.nocked[1]) if self.nocked else None
        if thing is None:
            thing = self._make_arrow(key, tip, c.yaw)
            if thing is None:
                return
        self._pose(thing.entity, tip, c.pitch, c.yaw)
        self.nocked = key, thing.number, tip

    def _make_arrow(self, key, tip, yaw):
        from . import loot, people
        mesh = people.number_of(ARROWS[key])
        if mesh is None:
            return
        try:
            return self.world.add_thing(loot._spawn(loot.BAG_CARRIER, loot.placed(mesh), tip, yaw))
        except Exception as ex:  # noqa: BLE001 - no room, or no layout: no arrow is better than no shot
            log.warning("[SHOT] no arrow to see: %s: %s", type(ex).__name__, ex)

    def _arrow(self, key: str, shot) -> None:
        way = flight(self.combat, shot)
        from . import arrows_back                        # ALTA_ARROWS_BACK: they stay until they are picked up
        while len(self.arrows) >= arrows_back.most(MOST):
            self._away(self.arrows[0])
        thing = None
        if self.nocked and self.nocked[0] == key:
            _, number, tip = self.nocked
            self.nocked = None
            thing = self.world.things.get(number)
            way = replace(way, barrel=tip)
        if thing is None:
            thing = self._make_arrow(key, way.shown(0.0), way.turned(0.0)[1])
            if thing is None:
                return
        number, began = thing.number, self.world.clock
        self.arrows.append(number)
        self.flown += 1
        self._put(thing.entity, way, 0.0)
        from . import arrow_trail                        # ALTA_ARROW_TRAIL
        arrow_trail.mine(self.combat, key, way)
        self._knock(way)

        def fly():
            there = self.world.things.get(number)
            if there is None or number not in self.arrows:
                return
            t = self.world.clock - began
            self._put(there.entity, way, t)
            if t < way.seconds:
                self.world.at(self.world.clock, fly)                 # the next step of the world
            else:
                self.world.at(self.world.clock + (arrows_back.stays(STAYS) if way.hit is None else IN_BODY), lambda: self._away(number))
        self.world.at(self.world.clock, fly)


def fired(combat, key: str) -> None:
    """Called for every shot of the player (own_shot.fired). Never raises."""
    if not on():
        return
    try:
        if getattr(combat, "tracer", None) is None:
            combat.tracer = Tracer(combat)
        combat.tracer.fired(key)
    except Exception as ex:  # noqa: BLE001
        log.error("[SHOT] what flies could not be shown: %s: %s", type(ex).__name__, ex)
