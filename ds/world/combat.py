"""Shots that hit people: where a bullet goes, what it does to the one it meets, and how that is shown (ALTA_COMBAT=1).

The game sends no message for a bullet or a hit, only its buttons and where it looks: damage is the server's work
(READ 22 December 2026 from DR_Component_BasicProjectile, DR_Component_Damageable and the attack types; the printed sources are
in emulator_out/swarm2/combat/src). What those scripts do and this module does the same way:
- A bullet starts at the shooter's head and flies where he looks, at the weapon's own speed, pulled down by 980 a second squared.
- Spread: up to Spread/360 of the way to each side, times 0 when aiming, 1 standing and 2 in the air. A shotgun's pellets
  sit in rings of fixed angles instead, half as wide when aiming.
- The damage is the AMMO's, times the weapon's own factor, and for a shotgun shared out over the pellets. Ammo has no kinds here
  yet, so it is always the cheapest one. From `near` on it falls, to half of it at `far`.
- A hit in the head counts twice.
How it is shown: the one who is hit plays one of the game's own flinching clips, and one of its falling clips when his health is
gone, both through the pose the server sends anyway (people.Stance). The mark on the crosshair is the player's own script 457
(weapons.py): it counts the hits, and the game shows the mark when the number goes up.

MEASURED: the eye is 160 above the body looking level (run 173137, a picture with four bandits, two shopkeepers and a barrel at
known places; it also gives the field of view, 90 degrees). A walking body goes 600 units a second exactly where the keys say
(runs 163636, 163808, 172647), which fills the quarter of a second between two reports of its place.

The bandits' own shots are in bandits.py.

Animals that are hit (ALTA_COMBAT_ANIMALS=1, off by default): a creature is a target with the health of data/creatures.json. Its
body is the game's own hit volumes (animals.hit_shape: the capsules of its HV_* file on the bones of the clip it plays, READ; since
28 December 2026, ALTA_ANIMAL_HITS=0 turns that off). A kind without them, and every kind before that day, is a row of balls along the
trunk, one for the neck, one for the head and two rods for the legs (animals.body_shape). It jerks away from the shot and falls on its
side where the game has a clip for that (deer and elk); other kinds are taken away. It leaves a sack with what skinning would give.
A shot is reckoned against the place where the player SAW the animal: each input says how old his picture is (RewindSeconds, READ,
0.15 to 0.45 seconds in recorded play), and while the bullet flies the animal runs on.

Blows (ALTA_BLOWS=1, off by default): a click with bare hands or a tool hits everybody in front and near, once a swing (BLOWS).
Tiers (ALTA_TIERS=1, off by default): people of tier 2 and up shrug off a part of every hit and blow (LESS), archers nothing.

For another system to react to shots (prey.py, bandits.py): Combat.on_alarm(callback). The callback is called with
(kind, place, number): kind "shot" when a gun goes off (place is the muzzle, number None) and "hit" when an entity is
struck (place is where it stands, number is the entity). Faults in a callback are logged, not raised.

Not done: blood, holes in walls, bullets one can see, a body that slides or rolls downhill, skinning instead of a sack. What
stands in the way of a bullet is in cover.py, true_walls.py, doors.py and build_solid.py. The last two stop a blow too, and with the word
"walls" of ALTA_FIGHT so does all that cover.py knows, the real walls of the settlements among it (fight_more.py).

ADDED 23 December 2026 (holes-weapons-ammo-tools.md):
- Kinds of ammunition (ALTA_AMMO=1, weapons.py): the damage of a shot is the damage of the round that left times the gun's
  factor (MULTI), shared out over a shotgun's pellets. Without the switch it is the cheapest kind, as before.
- The bow's pull (ALTA_BOW_PULL=1, weapons.py): damage and speed of the arrow times how far the bow was drawn.
  Combat.shot_of(key) is the shot as it really left, for whoever shows it (tracer.py).
- Blows wear the weapon (ALTA_DURABILITY=1, durability.py): one for every body a blow hits, and a broken weapon hits nobody."""
from __future__ import annotations

import logging
import math
import os
import random
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from . import events, game_numbers, hooks, people, prompts
from .body_report import CAMERA_ABOVE_BODY, CROUCH_DROP, eye_offset
from .npc import FRAME_SECONDS
from .. import switches

log = logging.getLogger("ds.combat")

GRAVITY = 980.0
AT_FAR = 0.5                                 # what is left of the damage at `far` (FalloffDamageMultiplierAtEnd, all weapons)
HEAD_TIMES = 2.0
HEAD_SURE = 5 / 6                            # OURS (ALTA_HEAD_FAIR): so far out from the middle of an animal's head, in its radius, a hit in the
                                             # game's own head volume is a head hit whatever lies behind; only the rim is asked about
AIR_AIM_WIDE = 1.5                           # READ BasicProjectile [7], Shotgun [12]: aimed in the air (ALTA_GAME_NUMBERS=air_aim)
WALK_SPEED = 600.0                           # units a second (ALTA_WALK_SPEED)
INPUTS_A_SECOND = 62.5
STEP, LONGEST_FLIGHT, REACH = 0.02, 20.0, 100000.0     # seconds, seconds, units (the script's own limits)
NEAR = 100.0                                 # so near a bullet has to come to somebody to be called a miss
MANY = 8                                     # parts: who has more (an animal with the game's volumes) is first asked as a whole
GROUND_GIVES = 40.0                          # the height map is that wrong at worst in open country, so a bullet may go this deep


@dataclass(frozen=True)
class Shot:
    """What leaves the barrel. `damage` is one bullet's or one pellet's."""
    damage: float
    speed: float
    near: float
    far: float
    spread: float = 0.0
    rings: tuple = ()                        # ((how many pellets, degrees), ...)
    at_far: float = AT_FAR


# READ: the ammo's Damage (pistol 50, rifle 75, powder 110, shotgun shell 300, arrow 40: the cheapest that there are) times WeaponData.DamageMulti.
SHOTS = {
    "pistol_single_action": Shot(50.0, 13000.0, 2500.0, 5000.0, 15.0),
    "pistol_double_action": Shot(50.0 * 1.2, 15000.0, 2500.0, 5000.0, 15.0),
    "rifle_lever_action": Shot(75.0, 35000.0, 6000.0, 10000.0, 10.0),
    "rifle_repeater": Shot(75.0 * 0.9, 25000.0, 5000.0, 9000.0, 10.0),
    "rifle_bolt_action": Shot(75.0 * 1.6, 60000.0, 10000.0, 14000.0),
    "rifle_breech_loader": Shot(110.0 * 0.7, 16000.0, 4500.0, 8500.0, 10.0),
    "shotgun_pump": Shot(300.0 * 0.6 / 9, 35000.0, 2000.0, 4000.0, rings=((1, 0.0), (8, 1.7))),
    "shotgun_double_barrel": Shot(300.0 / 15, 35000.0, 1000.0, 3000.0, rings=((1, 0.0), (6, 2.0), (8, 4.0))),
    "wooden_bow": Shot(40.0, 6000.0, 6000.0, 8000.0),
    # The rows of 23 December (READ all_DCR.txt: lines 43634, 43310, 43411, 44901). Speed, FalloffRangeStart and End are each
    # recipe's own; a recipe that names no Spread has none. The Iron Bison is the double action revolver with factor 1.75.
    "recurve_bow": Shot(40.0 * 1.1, 10000.0, 7500.0, 10000.0),
    "powder_pistol": Shot(110.0, 10000.0, 2500.0, 5000.0),
    "powder_rifle": Shot(110.0 * 1.25, 12000.0, 4500.0, 8500.0),
    "pistol_great_bison_unique": Shot(50.0 * 1.75, 15000.0, 2500.0, 5000.0, 15.0),
}
# READ: WeaponData.DamageMulti of each gun, and into how many pellets a shotgun's shell is shared (the rings above).
# damage of a shot = the loaded ammunition's Damage (weapons.AMMO) x this factor / pellets
# (DR_Component_AttackType_BasicProjectile, action 14, and DR_PlayerWeapon_Firearm state 69, the tooltip's "Damage").
MULTI = {"pistol_single_action": (1.0, 1), "pistol_double_action": (1.2, 1), "rifle_lever_action": (1.0, 1),
         "rifle_repeater": (0.9, 1), "rifle_bolt_action": (1.6, 1), "rifle_breech_loader": (0.7, 1),
         "shotgun_pump": (0.6, 9), "shotgun_double_barrel": (1.0, 15), "wooden_bow": (1.0, 1), "recurve_bow": (1.1, 1),
         "powder_pistol": (1.0, 1), "powder_rifle": (1.25, 1), "pistol_great_bison_unique": (1.75, 1)}


def shot_with(key: str, ammo: str = "", pull: float = 1.0) -> Shot | None:
    """The shot of this gun with a round of this kind in it, from a bow drawn this far (0 to 1).
    READ BasicProjectile actions 13 and 14: ChargeMulti is the bow's ChargeProgress, 1 when that is 0, and both the
    damage and the projectile's speed are multiplied by it. No kind and a full pull: the row of SHOTS itself."""
    shot = SHOTS.get(key)
    if shot is None:
        return None
    from dataclasses import replace
    from .weapons import AMMO
    if ammo in AMMO and key in MULTI:
        factor, pellets = MULTI[key]
        shot = replace(shot, damage=AMMO[ammo] * factor / pellets)
    if 0.0 < pull < 1.0:
        shot = replace(shot, damage=shot.damage * pull, speed=shot.speed * pull)
    return shot

# A person's hit boxes hang on the bones (HV_Player); here an upright one: (lowest, highest, radius) above the feet.
BODY, HEAD = (22.0, 138.0, 22.0), (152.0, 166.0, 16.0)

_AI = "/Game/Alta/Animations/AI/"
_P, _R, _B = (_AI + f"{k}/HitReacts/CLP_CHAR_AI_{k}_HitReact_" for k in ("Pistol", "Rifle", "Bow"))
# Clip and its seconds (emulator_out/swarm2/animals/tools/clip_len.py): (hit lightly, hit hard, hit from behind).
FLINCHES = {
    "pistol": (((_P + "Light_Front_01", 1.333), (_P + "Light_Front_04", 1.967)),
               ((_P + "Heavy_Front_02", 1.5), (_P + "Heavy_Front_03", 1.5)), ((_P + "Heavy_Back", 1.5),)),
    "carbine": (((_R + "Light_Front_02", 1.4), (_R + "Light_Front_04", 1.133), (_R + "Light_Front_05", 1.133)),
                ((_R + "Heavy_Front_01", 1.5), (_R + "Heavy_Front_02", 1.5), (_R + "Heavy_Front_03", 1.5)),
                ((_R + "Light_Back", 1.5),)),
    "bow": (((_B + "Light_Front_02", 1.4), (_B + "Light_Front_04", 1.133)),
            ((_B + "Heavy_Front_01", 1.5), (_B + "Heavy_Front_02", 1.5), (_B + "Heavy_Front_03", 1.5)), ((_B + "Heavy_Back", 1.5),)),
}
FLINCHES["shotgun"] = FLINCHES[None] = FLINCHES["carbine"]
_F = _AI + "Bow/Death/CLP_CHAR_AI_Bow_Death_"
# SEEN lying at the end: Chest_Front_02 and Head_Front_03 (runs 174538, 175857). Chest_Front_03 (1.5 s) is no whole fall: he
# stays upright with bent knees (SEEN, 175857). Chest_Back and Head_Front_01 have the length of whole ones, not seen yet.
FALLS = {"front": ((_F + "Chest_Front_02", 5.1),), "back": ((_F + "Chest_Back", 3.867),),
         "head": ((_F + "Head_Front_01", 3.867), (_F + "Head_Front_03", 2.533))}
HARD = 0.4                                   # a hit that takes this part of the full health is a hard one

LOOT_TABLES = {"pistol": "LootTable_PistolEnemy", "carbine": "LootTable_CarbineEnemy", "shotgun": "LootTable_ShotgunEnemy",
               "bow": "LootTable_BowEnemy"}


@dataclass(frozen=True)
class Blow:
    """A swing with the fists or a tool (ALTA_BLOWS)."""
    damage: float
    reach: float                             # units from the eye to the body
    half: float                              # degrees to each side of the look
    opens: float                             # seconds from the click until it can hit
    lasts: float                             # seconds it can hit, everybody once
    jerks: bool                              # he jerks, though not again within STEADY


# READ: DR_Unarmed (365), DCR_Tool_Axe_T1 and DCR_Tool_Pickaxe_T1 with DR_Component_AttackType_Tool_*. An axe does not make him
# jerk (its record keeps the default DoNotStagger), it only hurts five times as much.
_TOOL = Blow(50.0, 150.0, 30.0, 13 / 30, 6 / 30, False)
# The spear (READ DCR_Weapon_Spear, MeleeData): 30, 2 m, 10 degrees to each side, after 0.1 s for 0.2 s.
# Quick Melee (READ DR_QuickMelee [4], MeleeSettings): 20, radius 150, 20 degrees to each side, at once (IntroDuration 0) for 2/30 s;
# DoNotStagger false, so he jerks. The key and its times are body_anim.MELEE.
QUICK_MELEE = "quick_melee"
BLOWS = {"fists": Blow(10.0, 150.0, 15.0, 0.0, 20 / 30, True), "axe": _TOOL, "pickaxe": _TOOL,
         QUICK_MELEE: Blow(20.0, 150.0, 20.0, 0.0, 2 / 30, True),
         "spear": Blow(30.0, 200.0, 10.0, 0.1, 0.2, False)}
# 24 December 2026: a spear makes nobody jerk either. READ: neither spear's MeleeData names DoNotStagger, and STU_MeleeSettings
# starts it as true. No blow counts twice in the head (READ DR_MeleeAttack action 10: Override_CanCrit is false).
# The rows of 23 December (READ all_DCR.txt, MeleeData of each recipe; the lines are in weapons.py): the same swing as the
# tier 1 tool with more damage, 75, 100 and 200; Fellstrike is the tier 4 axe, Berg's pick has 200; the Hartspear is the
# wood spear's stab with 250.
def _tool(damage: float) -> Blow:
    return Blow(damage, _TOOL.reach, _TOOL.half, _TOOL.opens, _TOOL.lasts, _TOOL.jerks)


BLOWS.update({f"{tool}_t{tier}": _tool(damage) for tool in ("axe", "pickaxe")
              for tier, damage in ((2, 75.0), (3, 100.0), (4, 200.0))})
BLOWS.update(axe_legendary_one_shot=_tool(200.0), pickaxe_legendary_thrown=_tool(200.0),
             spear_white_stag_unique=Blow(250.0, 200.0, 10.0, 0.1, 0.2, False))
# The attack out of a sprint (READ SprintMeleeData of both: IntroDuration 0.4 and DamageVolumeDelay 0.1, SwingDuration 0.366667;
# lines 44340 and 45016). weapons.RUSH shows it; only with ALTA_SPEAR_STAB.
RUSHES = {"spear": Blow(36.0, 200.0, 10.0, 0.5, 0.366667, False),
          "spear_white_stag_unique": Blow(375.0, 200.0, 10.0, 0.5, 0.366667, False)}
CHECK, STEADY = 0.05, 3.0                    # OURS: seconds between two looks during a swing. READ: no second jerk before that
LESS = (0.0, 0.0, 0.3, 0.5, 0.75, 0.9)       # READ: what a person of tier 1 to 5 shrugs off of every hit; archers nothing (ALTA_TIERS)
LOOT_AFTER, BODY_STAYS = 3.0, 60.0           # seconds after the last hit

# What a killed animal leaves. These are the game's own SKINNING tables (data/loot_tables.json, LootTable_Skinning_*):
# in the game you skin the carcass for them (harvest, cc-6's area); round 1 drops them as a sack on death, like a bandit.
# Keyed by the first word that is found in the spawn key or the creature's name (lower case); the doe is the first target.
CREATURE_LOOT = {
    "doe": "LootTable_Skinning_Deer_Doe", "buck": "LootTable_Skinning_Deer_Buck", "stag": "LootTable_Skinning_Deer_WhiteStag",
    "deer": "LootTable_Skinning_Deer_General", "elk": "LootTable_Skinning_Elk_General", "antelope": "LootTable_Skinning_Antelope",
    "bison": "LootTable_Skinning_Bison", "boar": "LootTable_Skinning_Boar", "bear": "LootTable_Skinning_Bear",
    "wolf": "LootTable_Skinning_DireWolf", "coyote": "LootTable_Skinning_Coyote", "cougar": "LootTable_Skinning_Cougar",
    "bobcat": "LootTable_Skinning_Bobcat",
}

LATEST = 0.75                                # seconds: farther back than this no shot is reckoned (the game's own limit, READ)


def enabled() -> bool:
    return switches.on("ALTA_COMBAT")


def _on(name: str) -> bool:
    return switches.on(name)


def animals_on() -> bool:
    """Animals can be shot (ALTA_COMBAT_ANIMALS). Off unless set; a plain start is people only, as before."""
    return _on("ALTA_COMBAT_ANIMALS")


# --- geometry ----------------------------------------------------------------------------
def _cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _unit(v):
    size = math.sqrt(sum(c * c for c in v)) or 1.0
    return v[0] / size, v[1] / size, v[2] / size


def facing(pitch: float, yaw: float) -> tuple:
    p, y = math.radians(pitch), math.radians(yaw)
    return math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), math.sin(p)


def closest(a, b, foot, low: float, high: float) -> tuple[float, float]:
    """(distance, how far along from a to b) of the bit of path a-b that comes nearest to an upright line above `foot`."""
    d = [q - p for p, q in zip(a, b)]
    rx, ry = a[0] - foot[0], a[1] - foot[1]
    flat = d[0] * d[0] + d[1] * d[1]
    s = min(1.0, max(0.0, -(rx * d[0] + ry * d[1]) / flat)) if flat else 0.0
    best = None
    for _ in range(3):                       # the point on the line, then the one on the path, by turns: settles at once
        z = min(foot[2] + high, max(foot[2] + low, a[2] + s * d[2]))
        size = flat + d[2] * d[2]
        s = min(1.0, max(0.0, -(rx * d[0] + ry * d[1] + (a[2] - z) * d[2]) / size)) if size else 0.0
        at = (rx + s * d[0], ry + s * d[1], a[2] + s * d[2] - min(foot[2] + high, max(foot[2] + low, a[2] + s * d[2])))
        best = math.sqrt(sum(c * c for c in at)), s
    return best


def _speed(a, b, frames: int) -> tuple:
    """Units a second, from one place to another in so many frames."""
    return tuple((q - p) / (frames * FRAME_SECONDS) for p, q in zip(a, b))


def side_hit(yaw: float, direction) -> str:
    """On which side a body that looks this way is hit by what flies in this direction."""
    a = (math.degrees(math.atan2(-direction[1], -direction[0])) - yaw + 180.0) % 360.0 - 180.0
    return "front" if abs(a) <= 45.0 else "back" if abs(a) >= 135.0 else "right" if a > 0 else "left"


def damage_at(shot: Shot, travelled: float) -> float:
    if travelled <= shot.near:
        return shot.damage
    part = min(1.0, (travelled - shot.near) / (shot.far - shot.near))
    return shot.damage * (1.0 - (1.0 - shot.at_far) * part)


@dataclass
class Hit:
    number: int                              # which thing
    head: bool
    damage: float
    after: float                             # seconds of flight
    direction: tuple
    far: float = 0.0                         # units from the barrel to where it struck, and
    radius: float = 0.0                      # how thick the part is that it struck, and
    fast: float = 0.0                        # how fast the one it struck went, units a second: all three only for the log


class Combat:
    """The player's shots in one game. `anim` is the weapons.WeaponAnimation: it calls `fire` and keeps the hit marks."""

    sounds_as: str | None = None                                     # set for one strike: what it sounds like instead of last_weapon

    def __init__(self, world, anim, loot=None, ground=None, rng: random.Random | None = None) -> None:
        self.world, self.anim, self.loot, self.ground = world, anim, loot, ground
        self.rng = rng or random.Random()
        self.pitch = self.yaw = 0.0
        self.looked = False                                # True from the first input of this game on: till then the look is not known
        self.dead: set[int] = set()
        self.kills = 0
        self.bandits = None                                # bandits.Bandits when they shoot back (ALTA_BANDITS)
        self._ahead, self._report = [0.0, 0.0], None       # walked since the last report of the body's place
        self.speed = switches.number("ALTA_WALK_SPEED", WALK_SPEED)
        self.pace = 1.0                                    # times that: sprint, crouch ... (run_anim.true_pace)
        self._alarms: list = []                            # on_alarm callbacks (cc-5 fleeing)
        self.stance_name = "stand"                         # P1.7: "stand" or "crouch", for the eye's height
        self._steady: dict[int, float] = {}                # who does not jerk at a blow until when
        self.late = 0.0                                    # how old the picture is that the player aims at, seconds
        self.keeper = None                                 # durability.Durability, for a test; else gameplay.py's is asked
        # Who steps into a shot or a hit adds himself to these two lists with a number (hooks.py: gameplay.py, equipment.py,
        # survival.py). Nobody replaces `fire` or `strike` any more; the weapons are given the list (from_env, joined).
        hooks.on(self, "fire", "combat.fire")
        hooks.on(self, "strike", "combat.strike")

    def joined(self, anim) -> None:
        """A kept world (ALTA_WORLD_START, ds/world/kept.py): this Combat lives on and the next game is in. The lines of
        from_env that wire it to the weapons, for this game's weapons; who is dead and what was killed stay. What a join
        hangs on it for itself (the bang and what flies, own_shot.py and tracer.py) is made anew at the first shot, and
        the hooks of gameplay.py, equipment.py and survival.py stay: each asks the newest join. Never called without
        the switch."""
        from . import weapons
        world = self.world
        self.anim = anim
        self.pitch = self.yaw = 0.0
        self.looked = False
        self._ahead, self._report, self.stance_name, self.late = [0.0, 0.0], None, "stand", 0.0
        self.own_shot = self.tracer = self.barrel = None
        if hasattr(anim, "on_shot"):
            anim.on_shot = self.fire
            from . import sound                              # ALTA_SOUNDS
            sound.wire(anim, world)

            def say(line: str) -> None:                      # a chat line where gameplay.py has a chat to say it in
                game = getattr(world, "_gameplay", None)
                if game is not None and hasattr(game, "say"):
                    game.say(line)
            weapons.wire(anim, getattr(world, "bag", None), say)
            if _on("ALTA_BLOWS"):                            # the plain blow, as from_env gives it at a first join
                hooks.under(anim, "on_blow", type(self).blow.__get__(self))
        if self.bandits is not None:
            self.bandits.joined()
        _join_part(self, "fight_more")                       # ALTA_FIGHT
        _join_part(self, "arrows_back")                      # ALTA_ARROWS_BACK
        _join_part(self, "floored")                          # ALTA_FLOORED
        _join_part(self, "spent_cases")                      # ALTA_SPENT_CASES

    # -- for other systems to listen to the fight (cc-5) --
    def on_alarm(self, callback) -> None:
        """Hear every shot and hit. `callback(kind, place, number)`: kind "shot" (a gun went off at `place`, number
        None) or "hit" (entity `number` was struck at `place`). A fault in a callback is logged, never raised."""
        self._alarms.append(callback)

    def _alarm(self, kind: str, place, number) -> None:
        self.world.health.injury.attacked()                           # death.py: who attacks is no longer left alone
        for callback in self._alarms:
            try:
                callback(kind, place, number)
            except Exception as ex:  # noqa: BLE001
                log.warning("[ALARM] a %s listener failed: %s: %s", kind, type(ex).__name__, ex)

    def feed_crouch(self, held: bool) -> None:
        """P1.7: the player's stance for the shot. Crouching lowers the eye by CROUCH_DROP. Off (standing) by default,
        so a plain start is unchanged. The lead wires this from the crouch button (see body_report.feed_crouch)."""
        self.stance_name = "crouch" if held else "stand"

    # -- where the player is and looks --
    def feed_input(self, pitch: float, yaw: float, throttle_x: float = 0.0, throttle_y: float = 0.0,
                   late: float = 0.0) -> None:
        """One input command: the look in degrees, the walking throttle (-127 to 127) and how old the picture was that the
        player saw then (its RewindSeconds, 0.15 to 0.45 in real play: a doe at a gallop is two metres on by then)."""
        self.late = min(LATEST, max(0.0, late))
        self.pitch, self.yaw, self.looked = (pitch + 180.0) % 360.0 - 180.0, yaw, True
        if self._report != self.world.reports:
            self._report, self._ahead = self.world.reports, [0.0, 0.0]
        x, y = throttle_x / 127.0, throttle_y / 127.0
        size = max(1.0, math.hypot(x, y)) * INPUTS_A_SECOND / (self.speed * self.pace) if self.speed > 0 and self.pace > 0 else math.inf
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        self._ahead[0] += (x * c - y * s) / size
        self._ahead[1] += (x * s + y * c) / size
        from . import barrel                                         # ALTA_GUN_BARREL: its helpers are ready before a shot
        barrel.look(self)
        from . import arrow_trail                                    # ALTA_ARROW_TRAIL: the same for the trail of an arrow
        arrow_trail.look(self)

    def feet(self) -> tuple[float, float, float]:
        """Where the player stands now: the last report of his place and what he walked since."""
        x, y, z = self.world.player.position
        return x + self._ahead[0], y + self._ahead[1], z

    def eye(self) -> tuple[float, float, float]:
        """The player's eye. The place kept for the body has the eye's own height taken off, see body_report.eye_offset."""
        x, y, z = self.feet()
        dx, dy, dz = eye_offset((self.pitch, self.yaw))
        drop = CROUCH_DROP if self.stance_name == "crouch" else 0.0        # P1.7: a crouched eye is CROUCH_DROP lower
        return x + dx, y + dy, z + dz - CAMERA_ABOVE_BODY - drop

    # -- the shot --
    def directions(self, shot: Shot, wide: float) -> list[tuple]:
        ahead = facing(self.pitch, self.yaw)
        left = _unit(_cross(ahead, (0.0, 0.0, 1.0)))
        up = _unit(_cross(left, ahead))
        out = []
        for count, degrees in shot.rings or ((1, None),):
            turn = self.rng.uniform(0.0, 360.0)
            for n in range(count):
                if degrees is None:
                    size = shot.spread / 360.0 * wide
                    a, b = size * self.rng.uniform(-1, 1), size * self.rng.uniform(-1, 1)
                else:
                    size, angle = math.tan(math.radians(degrees * wide)), math.radians(360.0 / count * n + turn)
                    a, b = size * math.cos(angle), size * math.sin(angle)
                out.append(_unit(tuple(f + l * a + u * b for f, l, u in zip(ahead, left, up))))
        return out

    def targets(self, shot: Shot | None = None) -> list[tuple]:
        """[(number, feet, (head, body))] of everybody (and, with ALTA_COMBAT_ANIMALS, every animal) who can be hit now.
        Each of head and body is a hit box (lowest, highest, radius) above the feet, already scaled to the thing, or None.
        Who moves is where the player saw him, and has a fourth part: how fast he goes (x, y, z) while this shot is on its way.
        An animal is several entries, one for each part of its body."""
        out = []
        for number, thing in self.world.things.items():
            if number in self.dead:
                continue
            got = self._target_of(thing)
            if not got or got[0] <= 0:
                continue
            if not got[1]:
                out += self._animal_balls(thing, shot)
                continue
            stroll = getattr(getattr(thing.entity, "stance", None), "stroll", None)
            if stroll is None:
                out.append((number, thing.place, got[1]))
            else:                                                     # patrol.py
                seen, frames = self._when(thing, shot)
                place = stroll.at(seen)[0]
                out.append((number, place, got[1], _speed(place, stroll.soon(seen + frames), frames)))
        return out

    def _when(self, thing, shot: Shot | None) -> tuple[int, int]:
        """(the frame the player saw when he pulled the trigger, how many frames the bullet needs to get there)"""
        far = math.dist(self.world.player.position, thing.place) if shot and self.world.player else 0.0
        frames = round(far / shot.speed / FRAME_SECONDS) if far else 10
        return (max(1, self.world.producer.frame_index - round(self.late / FRAME_SECONDS)) + getattr(self.world, "frames_ahead", 0),
                min(125, max(1, frames)))

    def _animal_balls(self, thing, shot: Shot | None = None) -> list[tuple]:
        """The body of an animal for `trace`: [(number, under this part, (head, body), (speed x, y, z))]."""
        from . import animals
        from .spawns import RECIPES
        mover = getattr(thing.entity, "animal", None)
        if mover is None:                                             # one that nobody moves
            place, yaw, clip, share, v = thing.place, (thing.entity.rotation or (0.0, 0.0, 0.0))[1], None, 0.0, (0.0, 0.0, 0.0)
        else:
            seen, frames = self._when(thing, shot)
            place, yaw, clip, share = mover.at(seen)
            v = _speed(place, mover.at(seen + frames)[0], frames)     # up and down hill too: that is a metre a second soon
            if hasattr(mover, "balls"):                               # birds.py: in the air, with the game's own hit volumes
                return [(thing.number, middle, ((0.0, 0.0, r), None) if head else (None, (0.0, 0.0, r)), v) for head, middle, r in mover.balls(seen)]
        from . import footing
        up = pitch = roll = 0.0                                       # on a slope the head is higher or lower than the feet
        if mover is not None and footing.enabled() and not mover.dead:
            place, (pitch, _, roll) = footing.stand(mover, place[0], place[1], yaw)
            up = math.tan(math.radians(pitch))
        c, s, size, out = math.cos(math.radians(yaw)), math.sin(math.radians(yaw)), getattr(mover, "size", 1.0), []
        creature = animals.creature_of(RECIPES[thing.key])
        # 28 December 2026 (the owner's note 76): the game's OWN hit volumes where they are known (animals.hit_shape, READ from its
        # HV_* files), in the clip and at the moment of it that the game was told to show, and tilted as the body is drawn. Each ball
        # is one part; "under this part" stays at the height of the animal's feet, as with the row of balls (trampling.py asks it).
        volumes = animals.hit_shape(creature, clip, share or 0.0)
        if volumes is not None:
            ways = footing.axes((pitch, yaw, roll))
            for head, ahead, right, high, radius in volumes:
                x, y, z = (size * (ahead * ways[0][n] + right * ways[1][n] + high * ways[2][n]) for n in range(3))
                box = (z, z, radius * size)
                out.append((thing.number, (place[0] + x, place[1] + y, place[2]), (box, None) if head else (None, box), v))
            return out
        for head, ahead, low, high, radius in animals.body_shape(creature, clip):
            box = (low * size, high * size, radius * size)
            foot = (place[0] + ahead * size * c, place[1] + ahead * size * s, place[2] + ahead * size * up)
            out.append((thing.number, foot, (box, None) if head else (None, box), v))
        return out

    def _target_of(self, thing) -> tuple | None:
        """(full health, (head box, body box)) for a thing that can be shot, else None. A person always; an animal, with None
        for its boxes (see _animal_balls), only when ALTA_COMBAT_ANIMALS is on and animals.py knows its body."""
        if thing is None:
            return None
        from .spawns import RECIPES
        recipe = RECIPES[thing.key]
        person = people.person_of(recipe)
        if person and person["kind"] == "npc":
            size = getattr(getattr(thing.entity, "stance", None), "size", 1.0)
            boxes = (tuple(v * size for v in HEAD), tuple(v * size for v in BODY))
            return float(person["health"] or 100.0), boxes
        if animals_on():
            from . import animals
            c = animals.creature_of(recipe)
            if c is not None:
                return float(c.get("health") or 100.0), None
        return None

    def _is_creature(self, thing) -> bool:
        """This thing is a huntable animal (not a person)."""
        if not animals_on() or thing is None:
            return False
        from .spawns import RECIPES
        recipe = RECIPES[thing.key]
        person = people.person_of(recipe)
        if person and person["kind"] == "npc":
            return False
        from . import animals
        return animals.creature_of(recipe) is not None

    def trace(self, start, direction, shot: Shot, targets) -> tuple[Hit | None, tuple | None]:
        """(who is hit, or None; the nearest miss as (distance, number, ...), of those it came near). What follows the number is for
        the log alone: the radius of the part it passed, whether that is the head, how far from the barrel, how fast that one went."""
        from . import weapon_mods                                     # ALTA_WEAPON_MODS: the scope's headshot bonus
        if targets:
            from . import saddle                                      # ALTA_RIDE: nobody shoots the horse he sits on
            own = saddle.sat_on(self.world)
            targets = targets if own is None else [t for t in targets if t[0] != own]
        if not targets:
            return None, None
        whole = self._whole(targets)
        away = [math.dist(start, middle) + size for _, middle, _, _, _, size in whole]
        farthest, fastest = max(away) + 300.0, max(fast for *_, fast, _ in whole)
        speed, at, t, miss = [c * shot.speed for c in direction], tuple(start), 0.0, None
        step = min(STEP, 500.0 / shot.speed)
        while t < LONGEST_FLIGHT and math.dist(start, at) < min(REACH, farthest + fastest * t):
            then = t + step
            to = (start[0] + speed[0] * then, start[1] + speed[1] * then, start[2] + speed[2] * then - GRAVITY * then * then / 2)
            first, way = None, math.dist(at, to)
            for number, middle, those, v, fast, size in whole:
                a, b = at, to
                if v:                                                 # it goes on while the bullet flies: seen from the animal
                    a = at[0] - v[0] * t, at[1] - v[1] * t, at[2] - v[2] * t
                    b = to[0] - v[0] * then, to[1] - v[1] * then, to[2] - v[2] * then
                x, y, z, near = a[0] - middle[0], a[1] - middle[1], a[2] - middle[2], way + fast * step + size + NEAR
                if x * x + y * y + z * z > near * near:               # not there yet, or long past it
                    continue
                if miss is not None and len(those) > MANY and closest(a, b, middle, 0.0, 0.0)[0] - size > miss[0]:
                    continue                                          # all of it is farther from this bit of the way than the nearest
                                                                      # miss so far: none of its many parts can be met or be nearer
                for foot, (head_box, body_box), _ in those:
                    for head, box in ((True, head_box), (False, body_box)):
                        if box is None:
                            continue
                        low, high, radius = box
                        beside, s = closest(a, b, foot, low, high)
                        beside -= radius
                        # Which part it meets FIRST is where it goes into it, not where it is nearest to its middle: the game's
                        # volumes lie into each other (an elk's neck reaches up to the middle of its head), and its trace takes
                        # the first one on the way (READ DR_Component_Damageable 115 asks that one's name).
                        into = s - math.sqrt(max(0.0, -beside * (beside + 2 * radius))) / way if beside <= 0 and way else s
                        if beside <= 0 and (first is None or into < first[0]):
                            first = into, number, head, radius, s
                        elif beside > 0 and (miss is None or beside < miss[0]):
                            # for the log (_said): how thick the part is that it passed, whether that is the head, how far away
                            miss = beside, number, radius, head, math.dist(start, tuple(p + s * (q - p) for p, q in zip(at, to))), fast
                        if beside <= 0 and head:
                            break                                     # the head counts first: it stands on the body
            if first:
                _, number, head, radius, s = first
                if head and _on("ALTA_HEAD_FAIR"):
                    head = self._meant_the_head(at, to, t, then, next(those for n, _, those, *_ in whole if n == number))
                point = tuple(p + s * (q - p) for p, q in zip(at, to))
                hurt = damage_at(shot, math.dist(start, point)) * (HEAD_TIMES * weapon_mods.head(self) if head else 1.0)
                fast = next(fast for n, *_, fast, _ in whole if n == number)
                return Hit(number, head, hurt, t + s * step, direction, math.dist(start, point), radius, fast), miss
            low = self.ground(to[0], to[1]) if self.ground else None
            if low is not None and to[2] < low - GROUND_GIVES:
                break
            at, t = to, then
        return None, miss

    def _whole(self, targets) -> list:
        """Each of them once: (number, a place in it, its parts, speed or None, how fast, how far its parts are from that place).
        The pellets of one shot ask with the same list one after the other: it is worked out for the first (an animal is some
        seventy parts since it has the game's own volumes)."""
        kept = getattr(self, "_sorted", None)
        if kept is not None and kept[0] is targets and len(targets) == len(kept[1]) and all(a is b for a, b in zip(targets, kept[1])):
            return kept[2]
        parts: dict[int, list] = {}
        for number, foot, boxes, *moves in targets:
            parts.setdefault(number, []).append((foot, boxes, moves[0] if moves else None))
        whole = []
        for number, those in parts.items():
            middle, _, v = those[0]
            size = max(math.dist(middle, foot) + max(box[1], -box[0]) + box[2] for foot, boxes, _ in those for box in boxes if box)
            whole.append((number, middle, those, v, math.hypot(*v) if v else 0.0, size))
        self._sorted = (targets, tuple(targets), whole)
        return whole

    @staticmethod
    def _meant_the_head(at, to, t: float, then: float, those: list) -> bool:
        """ALTA_HEAD_FAIR=1 (25 December 2026, the owner: "headshotted a boar not aiming for head"). OURS. An animal that comes at
        the player carries its head in front of its trunk: every shot at its middle met the ball of the head first. So of all the
        parts on the bullet's way through it the one counts whose middle it passes nearest, measured in that part's own size:
        the head only for a shot at the head. People have the head on top and stay as they are.

        29 December 2026: that rule was made for the row of balls (body_shape). The game's own trunk is so thick (a boar's 30, a bear's
        70, right behind the head of one that comes at him) that it nearly always won: MEASURED, of shots at the inside of the head of a
        boar 17 m off that looks at him only 11 in 100 still counted for the head. In the game the first volume on the way counts (READ
        DR_Component_Damageable 115), and the head was that, or nobody asks here. So with the game's volumes a bullet that passes within
        HEAD_SURE of the head's radius hit the head; the rule above speaks only for the rim, where a shot at the shoulder grazes it."""
        if not any(head_box is None for _, (head_box, _body), _ in those):
            return True
        volumes = all(low == high for _, boxes, _ in those for low, high, _ in filter(None, boxes))      # body_shape has rods for legs
        size = math.dist(at, to) or 1.0
        far = 1.0 + 300.0 / size                             # through the whole animal
        best = None
        for foot, boxes, v in those:
            a, b = at, tuple(p + far * (q - p) for p, q in zip(at, to))
            if v:
                a = tuple(p - m * t for p, m in zip(at, v))
                step = tuple((q - m * then) - (p - m * t) for p, q, m in zip(at, to, v))
                b = tuple(p + far * d for p, d in zip(a, step))
            for head, box in zip((True, False), boxes):
                if box is not None:
                    low, high, radius = box
                    beside = closest(a, b, foot, low, high)[0] / max(1.0, radius)
                    if head and volumes and beside <= HEAD_SURE:
                        return True
                    if best is None or beside < best[0]:
                        best = beside, head
        return best[1]

    def fire(self, key: str, aiming: bool = False, in_air: bool = False) -> None:
        """The weapon `key` goes off. Never raises: a fault here must not stop the player's input."""
        try:
            self._fire(key, aiming, in_air)
        except Exception as ex:  # noqa: BLE001
            log.error("[SHOT] the shot could not be worked out: %s: %s", type(ex).__name__, ex)
        from . import own_shot
        own_shot.fired(self, key)                                    # ALTA_GUNFIRE_OWN: the bang and the flash

    def shot_of(self, key: str) -> Shot | None:
        """The shot of this weapon as its last one left: with the kind of round that was in it (ALTA_AMMO) and as far as
        the bow was drawn (ALTA_BOW_PULL). With both off it is SHOTS[key] itself."""
        return shot_with(key, getattr(self.anim, "fired_ammo", "") or "", getattr(self.anim, "pull", 1.0))

    def _fire(self, key: str, aiming: bool, in_air: bool) -> None:
        shot = self.shot_of(key)
        from . import weapon_mods                                     # ALTA_WEAPON_MODS
        shot = weapon_mods.shot(self, key, shot, aiming, in_air)
        if shot is None or self.world.player is None:
            return
        self.last_weapon = key                                       # for the "kill" event
        wide = 2.0 if in_air else (0.5 if shot.rings else 0.0) if aiming else 1.0
        from . import game_numbers
        if in_air and aiming and game_numbers.on("air_aim"):
            wide = AIR_AIM_WIDE
        start, targets, near, all_hits = self.eye(), self.targets(shot), None, {}
        how = ("aimed in the air" if aiming else "in the air") if in_air else "aimed" if aiming else "from the hip"
        ways = self.directions(shot, wide)
        for direction in ways:
            hit, miss = self.trace(start, direction, shot, targets)
            if hit:
                all_hits.setdefault(hit.number, []).append(hit)
            elif miss and (near is None or miss[0] < near[0]):
                near = (*miss, direction)
        for number, hits in all_hits.items():
            when = min(h.after for h in hits)
            self.world.at(self.world.clock + when, lambda n=number, hits=hits: self.strike(
                n, self._felt(n, sum(h.damage for h in hits)), any(h.head for h in hits), hits[0].direction, len(hits)))
            first = min(hits, key=lambda h: h.after)
            log.info("[SHOT] %s: meets %s (entity %d)%s; %s", key, people.name_of(self.world.things[number].key), number,
                     " %d times" % len(hits) if len(hits) > 1 else "",
                     self._said(how, first.direction, first.far, first.radius, first.head, first.fast))
        if not all_hits:
            # 28 December 2026 (the server's own log, S6: 51 of 129 shots said "nobody hit", six of them "0.0 m past"): a miss says
            # what is needed to judge it. The first words stay as they were (tools/run_plans.py looks for "nobody hit").
            if near is None:
                log.info("[SHOT] %s: nobody hit; %s", key, self._said(how, ways[0]))
            else:
                beside, number, radius, head, far, fast, direction = near
                log.info("[SHOT] %s: nobody hit, %.1f m past %s (entity %d); %s, %.0f cm outside it", key, beside / 100,
                         people.name_of(self.world.things[number].key), number, self._said(how, direction, far, radius, head, fast), beside)
        self._alarm("shot", start, None)
        if self.bandits:
            self.bandits.heard(start)

    def _said(self, how: str, direction, far: float | None = None, radius: float = 0.0, head: bool = False, fast: float = 0.0) -> str:
        """The facts of one bullet for the log: how it was shot, how far the game's own spread turned it from the middle of the picture
        (READ DR_Component_BasicProjectile; aimed it is 0), and, when it came near somebody: how far away, what that turn makes there,
        how thick the part of him is that it met or passed, how fast he went and how old the picture was that the player aimed by."""
        dot = sum(a * b for a, b in zip(direction, facing(self.pitch, self.yaw)))
        turn = math.acos(max(-1.0, min(1.0, dot)))
        if far is None:
            return "%s, the spread turned the bullet %.2f degrees" % (how, math.degrees(turn))
        return "%s, %.1f m away, the spread moved the bullet %.0f cm there (%.2f degrees), the %s part there is %.0f cm thick%s" % (
            how, far / 100, far * math.tan(turn), math.degrees(turn), "head" if head else "body", 2 * radius,
            ", it went %.1f m a second and is taken where the game showed it %.2f s before" % (fast / 100, self.late) if fast > 1.0 else "")

    # -- the blow --
    def blow(self, how: str) -> None:
        """A swing begins with the fists or this tool. Whoever is in front while it lasts is hit, each once."""
        rush = bool(getattr(self.anim, "rushing", False)) and how in RUSHES
        b, clock = RUSHES[how] if rush else BLOWS.get(how), self.world.clock
        from . import swing                                           # ALTA_SWING: when this swing of a tool can hit, by the game's times
        b, rush = swing.blow(self, how, b, rush)
        if b is None or self.world.player is None:
            return
        from . import meals                                           # ALTA_MEALS=pie,unaware
        meals.blow(self)
        if not self._wear(how, None):                                 # READ: CheckDurability; a broken weapon does not go on
            return
        if how == QUICK_MELEE:                                        # READ [4]: CreditWeapon is the weapon in the hand
            self.last_weapon = getattr(self.anim, "slots", {}).get(getattr(self.anim, "slot", 0), "")
        else:
            self.last_weapon = "" if how == "fists" else how
        from . import sound                                           # ALTA_SOUNDS
        sound.swing(self.world, how)
        done: set[int] = set()
        from . import melee_sound                                     # ALTA_MELEE_SOUND
        melee_sound.swings(self, how, rush)

        def look() -> None:
            if self.world.health.current <= 0 or getattr(self.world.health, "down", False):
                return                                                # he fell in the middle of it
            ahead = facing(self.pitch, self.yaw)
            for number in self.in_reach(b, ahead):
                if number not in done:
                    done.add(number)
                    log.info("[BLOW] %s: hits entity %d", how, number)
                    self.sounds_as = "" if how == QUICK_MELEE else None      # READ [4]: it lands with the sound of a fist
                    try:
                        landed = self.strike(number, self._felt(number, b.damage), direction=ahead,
                                             jerks=b.jerks and self._may_jerk(number))
                    finally:
                        self.sounds_as = None
                    if landed:
                        from . import blow_shows                     # ALTA_BLOW_SHOWS: blood and a jerk where it landed
                        blow_shows.hit(self, how, number, self.world.things.get(number), ahead)
                        swing.met(self.anim)                         # ALTA_SWING_FREEZE
                        self._wear(how, "pick" if "pick" in how else "axe" if "axe" in how else "melee")
                        melee_sound.hits(self, how)
            if self.world.clock + CHECK <= clock + b.opens + b.lasts:
                self.world.at(self.world.clock + CHECK, look)
            elif not done:
                log.info("[BLOW] %s%s: meets nobody", how, " out of a sprint" if rush else "")
        self.world.at(clock + b.opens, look)

    def _wear(self, how: str, kind: str | None) -> bool:
        """ALTA_DURABILITY: one use of the weapon in the hand (`kind` a word of durability.COSTS), or with None only the
        question whether it can still be used. -> False when it is broken. READ: a blow that hits costs 1
        (DR_Component_AttackType_Melee action 37, Tool_Axe 116 and 172, Tool_Pick 124 and 201). The keeper is
        gameplay.py's, with the same number for the thing as its shots and /repair use. Without one, and for the
        fists, it is always True and nothing is counted."""
        if how in ("fists", QUICK_MELEE):                             # READ: DR_QuickMelee has no durability step
            return True
        game = getattr(self.world, "_gameplay", None)
        keeper = self.keeper or getattr(game, "durability", None)
        if keeper is None:
            return True
        from . import durability, weapons
        item = weapons.item_of(how)
        try:
            if game is not None and hasattr(game, "entity_of"):
                number = game.entity_of(item)
            else:                                                     # a number of its own for each kind, as gameplay.py's
                import zlib
                number = -(zlib.crc32(item.encode()) & 0x7FFFFFFF) - 1
            if kind is None:
                if keeper.usable(number, item):
                    return True
                raise durability.Broken(f"{item} is broken")
            keeper.use(number, item, kind)
            return True
        except durability.Broken:
            say = getattr(game, "say", None)
            if say:
                say(f"Your {item} is broken. /repair {item}")
            from . import gear
            gear.broken(item)
            log.info("[BLOW] %s is broken: it hits nobody", item)
            return False
        except Exception as ex:  # noqa: BLE001 - wear must never stop a blow
            log.warning("[BLOW] wear of %s not counted: %s: %s", how, type(ex).__name__, ex)
            return True

    def in_reach(self, b: Blow, ahead) -> list[int]:
        """Who is near enough and in front, the nearest first."""
        eye, wide, out = self.eye(), math.tan(math.radians(b.half)), {}
        end = tuple(e + b.reach * a for e, a in zip(eye, ahead))
        from . import saddle                                          # ALTA_RIDE: nor beats it
        own = saddle.sat_on(self.world)
        for number, foot, boxes, *_ in self.targets():
            if number == own or math.dist(eye[:2], foot[:2]) > b.reach + 200.0:
                continue
            for low, high, radius in (box for box in boxes if box):
                far = closest(eye, eye, foot, low, high)[0] - radius
                beside, along = closest(eye, end, foot, low, high)
                if far <= b.reach and beside - radius <= wide * along * b.reach:
                    out[number] = min(far, out.get(number, math.inf))
        return sorted(out, key=out.get)

    def _may_jerk(self, number: int) -> bool:
        if self.world.clock < self._steady.get(number, -math.inf):
            return False
        self._steady[number] = self.world.clock + STEADY
        return True

    # -- what it does --
    def _felt(self, number: int, damage: float) -> float:
        """What is left of a hit when a tough one shrugs off his part of it (ALTA_TIERS)."""
        thing = self.world.things.get(number)
        if thing is None or not _on("ALTA_TIERS"):
            return damage
        from .spawns import RECIPES
        person = people.person_of(RECIPES[thing.key])
        if not person or person["kind"] != "npc" or person["stance"] == "bow":
            return damage
        tier = re.search(r"Tier(\d)", person["dcr"])
        from . import invasion                           # ALTA_INVASION: who stands for one of the Sangre Elite; the same without it
        return damage * (1.0 - LESS[min(5, invasion.tier_of(self.world, thing, int(tier[1])))] if tier else 1.0)

    def full_health(self, thing) -> float:
        got = self._target_of(thing) if thing is not None else None
        return got[0] if got else 0.0

    def strike(self, number: int, damage: float, head: bool = False, direction=(1.0, 0.0, 0.0), pellets: int = 1,
               jerks: bool = True) -> bool:
        """Take health off somebody. -> False when there is nobody (any more) to hurt. `jerks`: a person shows it."""
        thing = self.world.things.get(number)
        full = self.full_health(thing) if thing and number not in self.dead else 0.0
        if full <= 0 or damage <= 0:
            return False
        left = max(0.0, (full if thing.health is None else thing.health) - damage)
        thing.health = left
        mark = getattr(self.anim, "mark_hit", None)
        if mark:
            mark(head)
        yaw = math.radians((thing.entity.rotation or (0.0, 0.0, 0.0))[1])
        behind = direction[0] * math.cos(yaw) + direction[1] * math.sin(yaw) > 0
        log.info("[HIT] %s (entity %d): %.0f damage%s%s, %.0f of %.0f health left", people.name_of(thing.key), number, damage,
                 " in the head" if head else "", f" from {pellets} pellets" if pellets > 1 else "", left, full)
        self._alarm("hit", thing.place, number)
        from . import sound                                           # ALTA_SOUNDS: the hit and the voice
        sound.struck(self.world, thing, getattr(self, "last_weapon", "") if self.sounds_as is None else self.sounds_as,
                     damage / full, left <= 0)
        from . import stagger                                         # ALTA_STAGGER: who flinches, how hard and how long, by the game's rules
        if left <= 0:
            self._die(thing, "head" if head else "back" if behind else "front")
        elif stagger.takes(self, thing, damage, full, direction, jerks):
            pass
        elif self._is_creature(thing):
            mover = getattr(thing.entity, "animal", None)
            if mover:
                mover.flinch(self._next_frame(), side_hit((thing.entity.rotation or (0.0, 0.0, 0.0))[1], direction), damage / full)
        else:
            from .spawns import RECIPES
            light, hard, back = FLINCHES[people.person_of(RECIPES[thing.key])["stance"]]
            clip = self.rng.choice(back if behind else hard if damage >= HARD * full else light) if jerks else None
            if clip:
                self._play(thing, clip)
            if self.bandits:
                self.bandits.hurt(number, clip[1] if clip else 0.0)
        return True

    def _play(self, thing, clip: tuple, stays: bool = False) -> None:
        stance = getattr(thing.entity, "stance", None)
        if stance:                                                    # none without ALTA_PEOPLE=pose
            stance.play(*clip, self._next_frame(), stays)

    def _next_frame(self) -> int:
        return max(1, self.world.producer.frame_index + 1) + getattr(self.world, "frames_ahead", 0)

    def _die(self, thing, where: str, mine: bool = True) -> None:
        """`mine`: False when it was not the player who killed it (animal_hunt.py)."""
        from . import lineup
        mine = mine and not lineup.still(thing)                       # /test npcs: counts for nothing that is saved
        self.dead.add(thing.number)
        self.kills += mine
        self.beasts = getattr(self, "beasts", 0) + bool(self._is_creature(thing))      # how many of them were animals (/debug)
        died = getattr(self.world, "thing_died", None)                # sim.py: one that ALTA_SPAWNS placed stays dead for a while
        if died is not None:
            died(thing.number)
        from .spawns import RECIPES                                  # the one and only "kill": jobs, challenges, tips count it
        if mine:
            from . import invasion                                       # ALTA_INVASION: his own key without it
            events.tell("kill", who=invasion.known_as(self.world, thing), weapon=getattr(self, "last_weapon", ""), head=where == "head",
                        kind="animal" if self._is_creature(thing) else "person" if people.person_of(RECIPES.get(thing.key)) else "thing",
                        place=tuple(thing.place), number=thing.number, **(getattr(self, "kill_facts", None) or {}))    # trampling.py
        stays = BODY_STAYS
        if self._is_creature(thing):
            mover = getattr(thing.entity, "animal", None)
            falls = bool(mover and mover.die(self._next_frame()))
            stays = BODY_STAYS if falls else LOOT_AFTER + 0.1
            from . import gathering
            if falls and gathering.skins():                           # ALTA_GATHER: time to skin it (the game's 3 minutes)
                stays = max(stays, 180.0)
            if falls:                                                 # ALTA_CARCASS_STAYS: as long as the game keeps it. The same without it
                from . import carcass_stays
                stays = carcass_stays.time(self, thing, stays)
            harvester = getattr(self.world, "harvest", None)          # ALTA_HARVESTING (gameplay.py): a carcass to skin
            if harvester is not None and falls:
                try:
                    from . import animals
                    if harvester.on_animal_died(thing, animals.creature_of(RECIPES[thing.key]), thing.place, self.world.clock):
                        stays = max(stays, harvester.life)            # the harvester takes the body away when it is empty
                except Exception as ex:  # noqa: BLE001 - a death must stay a death
                    log.warning("[HARVEST] no carcass: %s: %s", type(ex).__name__, ex)
            log.info("[HIT] %s (entity %d) is dead%s", people.name_of(thing.key), thing.number,
                     " and falls" if falls else "; its kind has no falling clip, so it is taken away soon")
        else:
            clip = self.rng.choice(FALLS[where])
            self._play(thing, clip, stays=True)
            log.info("[HIT] %s (entity %d) is dead, fall %s", people.name_of(thing.key), thing.number,
                     clip[0].rsplit("_Death_", 1)[1])
        now = self.world.clock
        self.world.at(now + LOOT_AFTER, lambda: self._leave_loot(thing))
        from . import body_loot                                       # ALTA_BODY_LOOT: a body with something on it lies longer
        self.world.at(now + stays, lambda: body_loot.take_away(self, thing))

    def _table_for(self, thing) -> tuple:
        """(loot table name or None, tier) for what this dead thing leaves: a bandit's gun table, or a creature's
        skinning table (CREATURE_LOOT, matched on the first known word of the spawn key or the creature's name)."""
        from .spawns import RECIPES
        recipe = RECIPES[thing.key]
        person = people.person_of(recipe)
        if person and person["kind"] == "npc":
            tier = re.search(r"Tier(\d)", person["dcr"])
            from . import invasion                                   # ALTA_INVASION: danger 5 for the Sangre Elite
            tier = invasion.tier_of(self.world, thing, int(tier[1])) if tier else 1
            if "Sniper" in person["dcr"] and game_numbers.on("sniper_body"):
                return "LootTable_SniperEnemy", tier
            return LOOT_TABLES.get(person["gun"]) or LOOT_TABLES.get(person["stance"]), tier
        if animals_on():
            from . import animals
            c = animals.creature_of(recipe)
            if c is not None:
                words = (thing.key + " " + str(c.get("name") or "")).lower()
                for word, table in CREATURE_LOOT.items():
                    if word in words:
                        return table, int(c.get("tier") or 1)
        return None, 1

    def _leave_loot(self, thing) -> None:
        """What is left beside the body: a bandit's own sack, or what skinning the animal would give. Often nothing."""
        from . import gathering, lineup, loot, rest, skinning
        if self.loot is None or thing.number not in self.world.things or lineup.still(thing):
            return
        if (gathering.skins() or skinning.enabled()) and self._is_creature(thing):
            return                                                   # it is skinned instead (gathering.py), not both
        if getattr(self.world, "harvest", None) is not None and self._is_creature(thing):
            return                                                   # it is skinned instead (harvesting.py), not both
        table, tier = self._table_for(thing)
        if table is None:
            return
        try:
            from . import invasion, lawless                          # ALTA_LAWLESS: some carry contraband there; {} without it
            stats = {**loot.stats_of(invasion.known_as(self.world, thing)), **lawless.stats(thing.place)}
            contents, extras = loot.merged(loot.roll_full(table, self.rng, tier, rest.with_comfort(stats)))
        except Exception as ex:  # noqa: BLE001
            log.warning("[HIT] %s could not be rolled: %s: %s", table, type(ex).__name__, ex)
            return
        if not contents:
            log.info("[HIT] %s (entity %d) had nothing on it", people.name_of(thing.key), thing.number)
            return
        x, y, z = thing.place
        turn = math.radians((thing.entity.rotation or (0.0, 0.0, 0.0))[1])
        self._put_loot(thing, contents, extras, (x + 80.0 * math.cos(turn), y + 80.0 * math.sin(turn), z))

    def _put_loot(self, thing, contents: dict, extras, place, tries: int = 40) -> None:
        """`tries`: with the switches that bring more men (an invasion's chest asks for 50 dead) a message can be full: his sack comes then
        when there is room, at the latest when the bodies are taken away (BODY_STAYS)."""
        from . import body_loot
        if not self._is_creature(thing) and body_loot.put(self, thing, contents, extras):
            return
        try:
            left = self.loot.drop(contents, place, name="From the animal" if self._is_creature(thing) else "What he had on him")
        except ValueError as ex:                                      # no room for one more thing
            if tries and (switches.on("ALTA_INVASION", other=True) or switches.on("ALTA_EVENTS", other=True)
                          or switches.on("ALTA_POSSE", other=True) or switches.on("ALTA_BANDIT_CAMPS", other=True)):
                self.world.at(self.world.clock + 2.0, lambda: self._put_loot(thing, contents, extras, place, tries - 1))
                return
            log.warning("[HIT] nothing is left behind: %s", ex)
            return
        if left in getattr(self.loot, "boxes", {}):
            if not self._is_creature(thing):
                prompts.show(self.world, left, "body")                   # ALTA_PROMPTS: "Loot", not "Open"
            self.loot.boxes[left].found = True                       # taking it counts as loot; a sack the player dropped does not
            self.loot.boxes[left].extras = extras


if TYPE_CHECKING:                                        # who _join_part brings, for tools/tests_for.py; nothing of it is done in a run
    from . import arrows_back, bandit_camps, bandit_lights, bandit_tactics, cover, fight_more, floored, place_walls, sniper_glint, spent_cases  # noqa: F401


def _join_part(to, name: str, how: str = "join") -> None:
    """One part of the fight that has a switch of its own. One that fails (a HookClash, a file that is not there) is left out with a
    warning: the player gets a world and the other parts."""
    try:
        import importlib
        getattr(importlib.import_module(f".{name}", __package__), how)(to)
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[HIT] %s is left out: %s: %s", name, type(ex).__name__, ex)


def from_env(world, anim, loot=None) -> Combat | None:
    """The combat of this join, wired to the weapons; None without ALTA_COMBAT or without weapons."""
    if not enabled() or not hasattr(anim, "on_shot"):
        return None
    from .terrain import land
    ground = land()
    combat = Combat(world, anim, loot, ground.at if ground else None)
    from . import headshot                               # ALTA_HEADSHOT_SOUND: the shooter hears his hits; joins the hit's hooks
    headshot.join(combat)
    anim.on_shot = combat.fire
    from . import sound                                  # ALTA_SOUNDS
    sound.wire(anim, world)
    from . import weapons                                # ALTA_AMMO: the rounds come out of this backpack

    def say(line: str) -> None:                          # a chat line where gameplay.py has a chat to say it in
        game = getattr(world, "_gameplay", None)
        if game is not None and hasattr(game, "say"):
            game.say(line)
    weapons.wire(anim, getattr(world, "bag", None), say)
    if _on("ALTA_BLOWS"):                                # the swing itself: who hangs on a swing (hooks.py) stands before it
        hooks.under(anim, "on_blow", combat.blow)
    log.info("[HIT] shots can hit the %d people here", len(combat.targets()))
    from . import bandits
    combat.bandits = bandits.from_env(combat)
    _join_part(combat, "cover", "hook")                  # ALTA_COVER: trees, rocks and houses stop shots
    _join_part(combat, "place_walls", "hook")            # ALTA_PLACE_WALLS: nor through the walls of a wreck or a house one is in
    _join_part(combat, "fight_more")                     # ALTA_FIGHT: rules of a fight that were missing
    _join_part(combat, "arrows_back")                    # ALTA_ARROWS_BACK: an arrow that was shot can be had again
    for name in ("bandit_camps", "bandit_lights", "bandit_tactics"):       # ALTA_BANDIT_CAMPS, _LIGHTS, _TACTICS: nothing is hung without
        _join_part(combat.bandits, name, "hang")
    _join_part(combat, "floored")                        # ALTA_FLOORED: who is thrown off his feet lies there and gets up
    _join_part(combat, "spent_cases")                    # ALTA_SPENT_CASES
    _join_part(combat, "sniper_glint")                   # ALTA_SNIPER_GLINT
    return combat
