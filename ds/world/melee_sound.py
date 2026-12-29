"""The sound of a swing and of a blow that lands (ALTA_MELEE_SOUND=1). Off unless it is set.

READ (24 December 2026): the spear's recipe has Sounds.FiringWeapon AAE_Wpn_Spear_Swing, SprintAttackSoundWeapon and
ImpactUnitSound AAE_Imp_Spear_Unit (DCR_Weapon_Spear); axe and pickaxe share AAE_Wpn_Axe_Swing_R2L / _L2R by turns
(DR_Component_AttackType_Tool_Axe, _Pick) and AAE_Imp_Axe_Unit; bare hands have only the impact, AAE_Imp_Fist_Unit
(DR_Unarmed). In the original the weapon's own scripts play them; here it is done as the bang of a gun is (own_shot.py): two
things of the game's kind "a sound, once, where I stand" (DR_OutroSound), one for the swing and one for the hit.

OURS: both stand at the eye's right hand, also the hit's (it is at most two metres on). Left out: the player's own grunt
(AAE_VO_Player_AttackLight) and the axe's wind-up.
Six of these sounds have no number in the game's dictionary and are announced (ANNOUNCING_NUMBERS.md): 13350 to 13355."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.combat")

_W, _I = "/Game/Alta/Audio/Weapons/", "/Game/Alta/Audio/Impact/"
NEW = {_W + "Axe/AAE_Wpn_Axe_Swing_R2L": 13350, _W + "Axe/AAE_Wpn_Axe_Swing_L2R": 13351, _I + "AAE_Imp_Fist_Unit": 13352,
       _W + "Spear/AAE_Wpn_Spear_Hartspear_Swing": 13353, _I + "AAE_Imp_Saber_Unit": 13354,
       _W + "Spear/AAE_Wpn_Spear_Hartspear_Swing_Sprint": 13355}
# {weapon: (its swing, or two by turns; out of a sprint; the hit)}; "" = none
_TOOL = ((_W + "Axe/AAE_Wpn_Axe_Swing_R2L", _W + "Axe/AAE_Wpn_Axe_Swing_L2R"), "", _I + "AAE_Imp_Axe_Unit")
_SPEAR = ((_W + "Spear/AAE_Wpn_Spear_Swing",), _W + "Spear/AAE_Wpn_Spear_Swing_Sprint", _I + "AAE_Imp_Spear_Unit")
SOUNDS = {"fists": ((), "", _I + "AAE_Imp_Fist_Unit"), "axe": _TOOL, "pickaxe": _TOOL, "spear": _SPEAR,
          "quick_melee": ((), "", _I + "AAE_Imp_Fist_Unit"),         # READ DR_QuickMelee [4]: ImpactUnitSound
          "spear_white_stag_unique": ((_W + "Spear/AAE_Wpn_Spear_Hartspear_Swing",),
                                      _W + "Spear/AAE_Wpn_Spear_Hartspear_Swing_Sprint", _I + "AAE_Imp_Saber_Unit")}
ENTITIES = {"swing": 9200, "hit": 9201}


def on() -> bool:
    return switches.on("ALTA_MELEE_SOUND")


def number_of(path: str) -> int | None:
    """The sound's number: the dictionary's, else one of ours, which is announced from now on."""
    from . import producer, weapons
    number = weapons.asset_number(path)
    if number is None and path in NEW:
        thing = producer.ds_asset_id(path + "." + path.rsplit("/", 1)[1])
        if producer.ANNOUNCED.setdefault(NEW[path], thing) == thing:
            number = NEW[path]
    return number


def row_of(how: str) -> tuple | None:
    return SOUNDS.get(how) or (SOUNDS["pickaxe" if how.startswith("pick") else "axe"] if "axe" in how else None)


class MeleeSound:
    def __init__(self, combat) -> None:
        self.combat, self.guns, self.dead, self.turn, self.told = combat, {}, False, 0, 0

    def play(self, which: str, path: str) -> None:
        from . import own_shot
        from .inventory import AssetRef
        number = number_of(path) if path and not self.dead else None
        if number is None:
            return
        if not self.guns:
            recipe, script, members, value, _ = own_shot.PARTS["sound"]
            kept = getattr(self.combat.world, "_numbers", set())
            try:
                kept.difference_update(ENTITIES.values())             # kept.py holds all of 9000 to 9499 back for the player's own
                self.guns = own_shot.make(self.combat, {w: (recipe, script, members, value, n) for w, n in ENTITIES.items()})
            except Exception as ex:  # noqa: BLE001 - no sound is better than no blow
                log.warning("[BLOW] no sound of your own blows: %s: %s", type(ex).__name__, ex)
                self.dead = True
                return
            finally:
                kept.update(ENTITIES.values())
        world = self.combat.world

        def tell() -> None:
            gun = self.guns[which]
            gun.values[own_shot.PARTS["sound"][3]] = AssetRef(number)
            gun.fire(max(1, world.producer.frame_index + 1), 0, 0, 0.0)
            self.told += 1
            log.info("[BLOW] sound: %s", path.rsplit("/", 1)[1])
        own_shot.when_there(world, list(ENTITIES.values()), tell, "the sound of a blow")


def _of(combat) -> MeleeSound:
    # by the weapons of this game: a kept world's Combat lives on over a join, its helpers do not (combat.joined)
    got = getattr(combat, "melee_sound", None)
    if got is None or got[0] is not combat.anim:
        got = combat.melee_sound = (combat.anim, MeleeSound(combat))
    return got[1]


def swings(combat, how: str, rush: bool = False) -> None:
    """A swing begins. Never raises."""
    row = row_of(how) if on() else None
    if row is None:
        return
    try:
        from . import swing                                           # ALTA_SWING: the swish in the game's moment of this swing
        if swing.swish(combat, how):
            return
        me = _of(combat)
        me.turn += 1
        path = row[1] if rush and row[1] else row[0][(me.turn - 1) % len(row[0])] if row[0] else ""
        opens = 0.0 if "axe" not in how else 10 / 30                  # READ: an axe is heard when it comes down
        combat.world.at(combat.world.clock + opens, lambda: _swung(me, path))
    except Exception as ex:  # noqa: BLE001
        log.error("[BLOW] the swing could not be heard: %s: %s", type(ex).__name__, ex)


def hits(combat, how: str) -> None:
    """The blow landed on somebody. Never raises. With ALTA_SOUNDS sound.struck plays it where the blow lands: not twice."""
    from . import sound
    row = row_of(how) if on() and not sound.on() else None
    if row is not None:
        _safely(_of(combat), "hit", row[2])


def _swung(me: MeleeSound, path: str) -> None:
    """The moment of the swish has come. ALTA_DOWNED_HANDS: not when he fell in the middle of the swing."""
    from . import downed
    if not downed.hands_over(me.combat.world):
        _safely(me, "swing", path)


def _safely(me: MeleeSound, which: str, path: str) -> None:
    try:
        me.play(which, path)
    except Exception as ex:  # noqa: BLE001
        log.error("[BLOW] a sound could not be told: %s: %s", type(ex).__name__, ex)
