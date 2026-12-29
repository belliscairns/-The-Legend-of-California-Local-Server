"""Sounds the server starts itself: "play this, once, there" and "play this, once, on the player" (ALTA_SOUNDS=1).

    from . import sound
    sound.play(world, "Play_Npc_Animal_Doe_Vox_Death", place=(x, y, z))      # at a place in the world
    sound.play(world, "AAE_Consumable_Bandage_Use")                          # on the player, as the player hears it
    sound.play(world, "AAE_Wpn_Axe_Swing_R2L", after=0.33)                   # a moment later

The names are the game's own (data/sounds.json, all 1985 of them, made by tools/make_sounds.py). play() never raises and does nothing
while the switch is off or nobody plays. True: it is on its way to the game.

WHY THIS EXISTS. Most sounds of a fight, of a weapon change, of eating or chopping are started in the original by scripts on the
weapon, the animal or the bandit. This server decides those things itself and does not send those scripts, so nothing started them.

HOW (READ DR_OutroSound.txt, SEEN for the player's own shot, own_shot.py): DR_OutroSound (script 1174) is the game's own small
thing for one sound. It has two remote actions: 0 "at attachTo" and 1 "where I stand". A few of them wait in the world and are used
in turn; to play one, the message carries its script data with the sound's number and the action. Two kinds:
  world   4 of them, action 1. Moved to the place first; when that is far from where it stood, the sound waits MOVES seconds.
  player  3 of them, action 0, attached to the player's body scene, as the original does it.
The difference matters: many events (GetHit, eating) have only a first-person version, and the game says of those (SEEN in its log)
"Worldspace PlayEvent ..._1P will never play exclusively from first person perspective". On the body it plays that version.

A sound without a number in the game's dictionary is announced (13250 to 13299, then 32700 to 32799) while a helper's data names it.
Endless sounds (_Lp) are refused: nothing here could stop them."""
from __future__ import annotations

import functools
import json
import logging
import math
import os
from pathlib import Path
from types import SimpleNamespace

from . import gunfire, own_shot
from . import producer as P
from .. import switches

log = logging.getLogger("ds.sound")

RECIPE, SCRIPT, MEMBERS = own_shot.PARTS["sound"][:3]
ATTACH, SOUND = 1, 2                                 # its variables: attachTo, Sound
ON_BODY, IN_WORLD = gunfire.Actions(2, (0,)), gunfire.Actions(2, (1,))
FIRST_ENTITY, OF_WORLD, OF_PLAYER = 9120, 4, 3
FIRST_NUMBER, NUMBERS = 13250, 50
MORE_FIRST, MORE_NUMBERS = 32700, 100                # and then these: more than 80 of the sounds this server plays have no number
BODY_SCENE = (1, 99)                                 # instance and state of the body's mesh scene (links.py, script 976)
MOVES, FAR = 0.15, 300.0                             # OURS: a helper that comes from farther than FAR is moved so long before
BUSY = 0.12                                          # OURS: a helper is not used again before the game had its message
HEARD = 9_000.0                                      # OURS: farther from the player nothing is told
SAME = 0.05                                          # the same sound twice within this is one
ENDLESS = {"AAE_Consumable_Food_Eat", "AAE_Consumable_Drink"}          # their events are Play_..._Lp (READ, the event list)
HEAD = 150.0                                         # a voice comes from about there


def on() -> bool:
    return switches.on("ALTA_SOUNDS")


@functools.lru_cache(maxsize=1)
def table() -> dict:
    return json.loads((Path(__file__).resolve().parents[2] / "data" / "sounds.json").read_text(encoding="ascii"))


_numbers: dict[str, int] = {}                        # name -> the number it is announced by; kept for good
MORE: dict[str, int] = {}                            # the same for names with a fixed number of their module (loot_window.py)


def number_of(name: str) -> tuple[int, int | None] | None:
    """(its number, what has to be announced or None). None: there is no such sound, or it never ends."""
    path = table()["names"].get(name)
    if path is None or "_Lp" in name or name in ENDLESS:
        return None
    from . import weapons
    number = weapons.asset_number(path)
    if number is not None:
        return number, None
    if name in MORE:
        return MORE[name], P.ds_asset_id(path + "." + name)
    if name not in _numbers:
        so_many = len(_numbers)
        if so_many >= NUMBERS + MORE_NUMBERS:
            return None
        _numbers[name] = FIRST_NUMBER + so_many if so_many < NUMBERS else MORE_FIRST + so_many - NUMBERS
    return _numbers[name], P.ds_asset_id(path + "." + name)


class _Helper:
    def __init__(self, number: int, of_player: bool) -> None:
        self.number, self.of_player = number, of_player
        self.place, self.free_at, self.gun, self.announced = (0.0, 0.0, 0.0), 0.0, None, None


class Speaker:
    """The helpers of one world. Made at its first sound."""

    def __init__(self, world) -> None:
        self.world, self.told, self.helpers, self.failed = world, 0, [], False
        self.producer = world.producer               # the connection it speaks to; the next one gets a Speaker of its own
        self._last: dict = {}

    def over(self) -> None:
        """Another game came in: the helpers went with the last one, and nothing names their numbers any more."""
        for h in self.helpers:
            if h.announced is not None:
                P.ANNOUNCED.pop(h.announced, None)
        self.helpers = []

    def _make(self) -> bool:
        """The helpers come into the world, a few frames apart (own_shot.make's rules)."""
        from . import spawns
        world, count = self.world, OF_WORLD + OF_PLAYER
        bits = count * world.THING_BITS
        try:
            if world.room_bits is not None and world.used_bits(wild=False) + bits > world.room_bits:
                raise ValueError(f"the messages have no room for {count} more things")
            feet = tuple(world.player.position)
            helpers = [_Helper(FIRST_ENTITY + n, n >= OF_WORLD) for n in range(count)]
            frame = max(1, world.producer.frame_index + 1, getattr(world, "_last_scripted", 0))
            # Without the world's own list of taken numbers: a kept world marks all of 9000 to 9499 as the player's (kept.py), and
            # mail_window.LETTER_IDS leaves ours out.
            looks, made = SimpleNamespace(world=SimpleNamespace(producer=world.producer), pitch=0.0, yaw=0.0), []
            for step, h in enumerate(helpers, 1):
                h.place, appear = feet, frame + step * spawns.DS_FRAME_STEP

                def build(h=h, appear=appear):
                    entity, gun = own_shot.helper(looks, RECIPE, SCRIPT, MEMBERS, h.number, appear, lambda: self._stands(h))
                    if h.of_player:
                        gun.actions = ON_BODY
                        gun.values[ATTACH] = P.NodeHandle(world.player.entity_id, *BODY_SCENE)
                    return entity, gun
                P.try_out([build()[0]])              # what is wrong with it shows here
                entity, h.gun = build()
                made.append(entity)
        except Exception as ex:  # noqa: BLE001 - no sound is better than no game
            log.warning("[SOUND] none of the server's own: %s: %s", type(ex).__name__, ex)
            self.failed = True
            return False
        for entity in made:
            world.producer.add_entity(entity)
        world._last_scripted = frame + count * spawns.DS_FRAME_STEP
        if world.room_bits is not None:
            world.room_bits -= bits
        self.helpers = helpers
        log.info("[SOUND] %d helpers are in the world (entities %d to %d)", count, FIRST_ENTITY, FIRST_ENTITY + count - 1)
        return True

    def _stands(self, h: _Helper) -> tuple:
        if h.of_player and self.world.player is not None:
            return tuple(self.world.player.position)
        return h.place

    def _announce(self, h: _Helper, number: int, thing: int | None) -> None:
        """The number is told as long as a helper's data names it: an announced number is in EVERY message."""
        old, h.announced = h.announced, number if thing is not None else None
        if thing is not None:
            P.ANNOUNCED[number] = thing
        if old is not None and all(o.announced != old for o in self.helpers):
            P.ANNOUNCED.pop(old, None)

    def play(self, name: str, place=None) -> bool:
        world, now = self.world, self.world.clock
        player = world.player
        if player is None or self.failed:
            return False
        if place is not None:
            place = tuple(float(v) for v in place)
            if math.dist(place, player.position) > HEARD:
                return False
        found = number_of(name)
        if found is None:
            log.warning("[SOUND] %s is not played: no such sound, an endless one, or no number is left", name)
            return False
        key = name, place is None
        if now - self._last.get(key, -1.0) < SAME:
            return False
        if not self.helpers and not self._make():
            return False
        free = [h for h in self.helpers if h.of_player == (place is None) and h.free_at <= now]
        if not free:
            log.info("[SOUND] %s is left out: too many at once", name)
            return False
        h = min(free, key=lambda h: (0.0, h.free_at) if place is None else (math.dist(h.place, place), h.free_at))
        self._last[key] = now
        wait = MOVES if place is not None and math.dist(h.place, place) > FAR else 0.0
        h.free_at = now + wait + own_shot.WAITS      # until it was told, see below
        if place is not None:
            h.place = place

        def tell() -> None:
            from .inventory import AssetRef
            if self.producer is not world.producer:
                return                               # a plan of the join before
            self._announce(h, *found)
            h.gun.values[SOUND] = AssetRef(found[0])
            h.gun.fire(max(1, world.producer.frame_index + 1), 0, 0, 0.0)
            h.free_at = world.clock + BUSY
            self.told += 1
            log.info("[SOUND] %s %s", name, "on the player" if place is None else "at %.0f, %.0f, %.0f" % place)

        def go() -> None:
            own_shot.when_there(world, [h.number], tell, name)
        world.at(now + wait, go) if wait else go()
        return True


def play(world, name: str | None, place=None, after: float = 0.0) -> bool:
    """See the top. `place` None: on the player."""
    if not on() or not name or world is None:
        return False
    try:
        if after > 0:
            from . import downed                     # ALTA_DOWNED_HANDS: who fell meanwhile does not go on swinging or eating
            world.at(world.clock + after, lambda: None if place is None and downed.hands_over(world) else play(world, name, place))
            return True
        speaker = getattr(world, "_speaker", None)
        if speaker is None or speaker.producer is not world.producer:
            if speaker is not None:                  # its clock may have begun again too (sim.new_world)
                speaker.over()
            speaker = world._speaker = Speaker(world)
        return speaker.play(name, place)
    except Exception as ex:  # noqa: BLE001 - a sound must never stop what made it
        log.error("[SOUND] %s could not be told: %s: %s", name, type(ex).__name__, ex)
        return False


# --- which sound belongs to what (READ: data/sounds.json has each recipe's own; the scripts named have the rest) ------------
def _short(path: str) -> str:
    return path.rsplit("/", 1)[-1].partition(".")[0]


def of_weapon(key: str, what: str) -> str | None:
    """The sound the weapon's recipe names: "Equip", "DryFire", "FiringWeapon" ..."""
    from . import weapons
    w = weapons.WEAPONS.get(key)
    return table()["weapons"].get(_short(w.asset), {}).get(what) if w else None


def of_creature(world, thing, what: str) -> str | None:
    """The sound the animal's recipe names: "Death", "Pain", "CombatStart", "AggroStart", "AlertStart", "FleeScream"."""
    from . import animals, spawns
    c = animals.creature_of(spawns.RECIPES[thing.key])
    from . import animal_voice                       # ALTA_ANIMAL_VOICE, "kin": a recipe without a row of its own; None without it
    return (table()["creatures"].get(_short(c["dcr"]), {}).get(what) or animal_voice.of_kin(c, what)) if c else None


# One swing: (when, sound), seconds from the click. READ DR_Component_AttackType_Tool_Axe (110, 112), ..._Tool_Pick (120, 121),
# DR_Component_AttackType_Melee (35, 36: the recipe's FiringWeapon and FiringPlayer). The fists' own script (365) is on the body.
def swing(world, key: str) -> None:
    from . import weapons
    w = weapons.WEAPONS.get(key)
    if not on() or w is None:
        return
    from . import swing as game_swing            # ALTA_SWING: the game's own sounds of this swing, in its moments
    if game_swing.sounds(world, key):
        return
    from . import melee_sound                    # ALTA_MELEE_SOUND plays the swing itself (by turns, out of a sprint): not twice
    also = not (melee_sound.on() and melee_sound.row_of(key))
    if key.startswith("axe") or key.startswith("pickaxe"):
        play(world, "AAE_Wpn_Axe_WindUp" if key.startswith("axe") else "AAE_Wpn_Pickaxe_WindUp")
        if also:
            play(world, "AAE_Wpn_Axe_Swing_R2L", after=w.windup or 0.33)
    else:
        if also:
            play(world, of_weapon(key, "FiringWeapon"))
        play(world, of_weapon(key, "FiringPlayer"))


def _lands(weapon: str) -> str:
    """What a hit with it sounds like on a body (READ, the names and the recipes' ImpactUnitSound)."""
    if not weapon:
        return "AAE_Imp_Fist_Unit"
    if "axe" in weapon:
        return "AAE_Imp_Axe_Unit"
    return "AAE_Imp_Spear_Unit" if "spear" in weapon else "AAE_Imp_Bow_Arrow_Unit" if "bow" in weapon else "AAE_Imp_Bullet_Medium_Unit"


def struck(world, thing, weapon: str, share: float, dead: bool) -> None:
    """Somebody was hit for `share` of the full health: the hit, and the voice (READ DR_AIAgentCombat 74, 86, 88)."""
    if not on():
        return
    try:
        from . import burning_men                    # ALTA_BANDIT_TACTICS=burn: his cries while he burns; False without it
        if burning_men.cries(world, thing, weapon, dead):
            return
        x, y, z = thing.place
        from . import animals, spawns
        creature = animals.creature_of(spawns.RECIPES[thing.key])
        from . import animal_voice                   # ALTA_ANIMAL_VOICE, "kin": a horse is no person; False without it
        beast = creature is not None and ("Fauna" in creature.get("dcr", "") or animal_voice.beast(creature))
        mouth = x, y, z + (60.0 if beast else HEAD)
        play(world, _lands(weapon), mouth)
        if beast:
            play(world, of_creature(world, thing, "Death" if dead else "Pain"), mouth)
            if dead:
                small = max(abs(v) for v in creature.get("bounds_max") or (100.0,)) < 60.0
                play(world, "AAE_Npc_Animal_BodyFall_" + ("Small" if small else "Medium"), (x, y, z), after=0.7)
        else:
            play(world, "Play_VO_NPC_Death_Short" if dead else "Play_VO_Enemy_Pain" + (
                "Heavy" if share > 0.5 else "Medium" if share > 0.25 else "Light"), mouth)
            if dead:
                play(world, "Play_Foley_Player_BodyFall_3P", (x, y, z), after=0.8)
    except Exception as ex:  # noqa: BLE001
        log.error("[SOUND] a hit could not be told: %s: %s", type(ex).__name__, ex)


def cry(world, thing, what: str) -> None:
    """An animal says something: the first of these its recipe has."""
    if not on():
        return
    try:
        x, y, z = thing.place
        for word in {"CombatStart": ("CombatStart", "AggroStart"), "AggroStart": ("AggroStart", "CombatStart"),
                     "FleeScream": ("FleeScream", "AlertStart")}.get(what, (what,)):
            name = of_creature(world, thing, word)
            if name:
                play(world, name, (x, y, z + 60.0))
                return
    except Exception as ex:  # noqa: BLE001
        log.error("[SOUND] a cry could not be told: %s: %s", type(ex).__name__, ex)


def hurt(world, by: str) -> None:
    """The player was hurt: by "bullet", "arrow", "bite" ... (READ: DR_Player_Reactions 38 has the voice, the hits have the first).
    ALTA_BLOW_HEARD=1: a man's blow ("blow") is heard to land as well. READ DR_AIBehavior_IC_PointBlank, RootScript_Proxy2 [2]: AAE_Imp_GetHit_Fist
    for whoever is hit, whatever the man holds: the bowman's 50 of run 20261226-203120 was a cry and nothing else. Off: the voice alone."""
    if by == "blow" and switches.on("ALTA_BLOW_HEARD"):
        play(world, "AAE_Imp_GetHit_Fist")
    play(world, {"bullet": "AAE_Imp_GetHit_Bullet_Medium", "arrow": "AAE_Imp_GetHit_Bow_Arrow", "bite": "AAE_Imp_GetHit_Animal_Bite"}.get(by))
    play(world, "AAE_VO_Player_PainMedium")


STONE = ("coal", "iron", "gold", "salt", "sulfur", "quartz")


def worked(world, kind: str, name: str, step: str, done: bool, at=None) -> None:
    """A chop at a tree or a hit at a rock (`kind`), and the moment it falls (READ the names; DR_HarvestableTree 72, 74, 75)."""
    if not on():
        return
    if kind == "tree":
        play(world, "AAE_Imp_Axe_Tree_Chop")
        if done:
            play(world, {"tree": "AAE_Imp_Axe_Tree_Destroy", "log": "Play_Imp_Log_Destroy"}.get(step, "AAE_Imp_Axe_Tree_Destroy_Small"), at)
        return
    ore = next((o for o in STONE if o in name.lower()), "stone").capitalize()
    play(world, "AAE_Imp_Pickaxe_" + ore)
    if done:
        play(world, "AAE_Imp_Pickaxe_Stone_Destroy_Mine", at)


EAT = 1.0                                            # item_moves.EAT_TIME is passed in; this is only for a caller without one


def eating(world, seconds: float = EAT) -> None:
    """READ DR_Component_Consumable: start, a loop, finish. The loop is left out: nothing could stop it."""
    play(world, "AAE_Consumable_Food_Eat_Start")
    play(world, "AAE_Consumable_Food_Eat_End", after=seconds)


def wire(anim, world) -> None:
    """The weapons tell of a change of weapon and of an empty gun. HOOK: combat.from_env and Combat.joined."""
    if on() and hasattr(anim, "on_noise"):
        anim.on_noise = lambda what, key, after=0.0: play(world, of_weapon(key, what), after=after)
