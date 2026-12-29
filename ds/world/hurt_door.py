"""The one door for hurting the player (24 December 2026, code review item 2).

Everything in ds/ that takes health off the player calls `world.hurt(amount, why, kind)` (sim.Simulation.hurt), which is
`through` below. `kind` says what kind of damage it is; KINDS says for each kind whether clothing counts. The clothing
step (wear, Defense, the day and night reductions, the pelt bonuses) is in here and nowhere else.
`world.apply_damage(amount)` still works for old callers: it is this door with the kind "world".

Nothing is sent from here and nothing about lying down, dying, lost gear or sounds is decided here: at the end stands
the one `PlayerHealth.damage` as before. Only how much health goes is reckoned.

Switch: ALTA_HURT_OLD=1 (default off = repaired) gives the numbers of before this file: clothing counts only against
what came through `world.apply_damage` (an animal's bite, and old callers), and against nothing else.

READ in the game's files (emulator_out/swarm4/game-side/reader/out):
  - DR_Component_Damageable, Func_CalculateDamage: every DealDamage is lowered by the wearer's DamageReduction and by
    the multiplicative reductions, whatever its DamageTypes, UNLESS the caller sets IgnoreDamageReduction. A
    multiplicative reduction with DamageInfoTags counts only against those types (the wolf pelt: Melee).
  - Who sets IgnoreDamageReduction: the fall (DR_CharacterMover action 79, DR_Horse 203 and 204), the horse's own harm
    from trampling (DR_Horse) and the console's kill (DR_Player_ConsoleCommands). Nobody else.
  - DR_Component_Health, part EachModifyBucket: health that goes over time WITH a DamageInfo (flames, a burning or
    other damage buff) is dealt as DealDamage of the type DoT (action 15): clothing counts. WITHOUT one (DR_Hunger
    state 26, starving) it is ModifyHealth (action 16): no damage at all, clothing does not count.
  - DR_Equipable_Clothing actions 8 to 10: a worn piece wears by min(4, 0.02 x the raw Amount of the frame's
    DealDamage). A fall gives its amount as a share ("Amount (Percent)"), so its raw Amount is 0: no wear.
WIKI (project-status/13-wiki-reference/06 and 10): Defense is one per cent figure for a piece and names no kind of
damage; "Melee Damage Reduction" (wolf pelt) is the only one that names a kind.
"""
from __future__ import annotations

import logging
import os
from typing import NamedTuple

from .. import switches

log = logging.getLogger("ds.hurt")


class Rule(NamedTuple):
    clothing: bool      # Defense and the reductions lower it, and the worn pieces wear
    melee: bool         # the game's type Melee: the reductions that hold "only against Melee" count as well
    old: bool           # clothing counted before this door (ALTA_HURT_OLD=1): it came through world.apply_damage
    how: str            # READ, WIKI, INFERRED or OURS, and where


KINDS: dict[str, Rule] = {
    # the game deals these with DealDamage and does not set IgnoreDamageReduction: clothing counts
    "bullet": Rule(True, False, False, "READ DR_Component_BasicProjectile action 94: type Projectile"),
    "arrow": Rule(True, False, False, "READ the same action: an arrow is a projectile with its own ProjDamageInfo"),
    "blade": Rule(True, True, False, "READ DR_MeleeAttack: type Melee. Nobody in ds cuts the player yet"),
    "blow": Rule(True, True, False, "READ DR_AIBehavior_IC_PointBlank action 1: a man's blow with the gun, type Melee"),
    "bite": Rule(True, True, True, "READ DR_AIBehavior_IC_SimpleMelee, ICChargeMelee, IC_SnakeCombat: type Melee"),
    "blast": Rule(True, False, False, "READ DR_DynamiteProjectile action 10: type Explosion, Override_CanDamageSelf"),
    "fire": Rule(True, False, False, "READ DR_Component_DamagingFlames state 1 with a DamageInfo: DealDamage, type DoT"),
    # the game sets IgnoreDamageReduction, or deals no damage at all: clothing never counts
    "fall": Rule(False, False, False, "READ DR_CharacterMover action 79: IgnoreDamageReduction, and a share: no wear"),
    "hunger": Rule(False, False, False, "READ DR_Hunger state 26: ModifyOverTime without a DamageInfo = ModifyHealth"),
    "command": Rule(False, False, False, "READ DR_Player_ConsoleCommands: the kill ignores it; /damage is OURS"),
    # the owner's order (review item 2): never lowered. What the game does is said for each.
    "drowning": Rule(False, False, False, "OURS. READ DR_CharacterMover action 87: 10 a second as DealDamage, type DoT, "
                     "NOT ignoring the reduction, so the game would let clothing count. Who drowns: swimming.py, ALTA_SWIM"),
    "bleeding": Rule(False, False, False, "OURS. Bleeding out is a time (downed.py), not health. medical.py bleeds health with "
                     "ALTA_MEDICAL=bleed (READ DR_Buff_DamageOverTime state 5: a DoT with a DamageInfo, so the game would let clothing count)"),
    "cold": Rule(False, False, False, "OURS. No cold was found in the game's scripts. Nobody in ds does it"),
    "test": Rule(False, False, False, "OURS: the test switch ALTA_HEALTH_HIT"),
    # callers of the old door that name no kind
    "world": Rule(True, False, True, "OURS: world.apply_damage(amount), as it always was"),
}
OLD_CALLER = "world"


def old() -> bool:
    """ALTA_HURT_OLD: the numbers of before the door."""
    return switches.on("ALTA_HURT_OLD")


def rule_of(kind: str) -> Rule:
    rule = KINDS.get(kind)
    if rule is None:
        log.warning("[HURT] nobody knows the kind of damage %r: counted as %r", kind, OLD_CALLER)
        rule = KINDS[OLD_CALLER]
    return rule


def counts(kind: str) -> bool:
    """Does clothing count against this kind, as the switch stands now?"""
    rule = rule_of(kind)
    return rule.old if old() else rule.clothing


def after_clothing(world, amount: float, kind: str) -> float:
    """What is left of `amount` when the worn clothing has taken its share; the pieces wear by the hit as it came.

    damage x (1 - Defense / 100) x (1 - (day or night reductions + pelt reductions) / 100), READ (see the top).
    The pelt part only when gameplay.py holds a pelt_bonuses.PeltBonuses (`pelts`, ALTA_PELT_BONUSES): its reductions
    go into the same sum as the day and night ones, and "only against Melee" holds for the kinds marked melee."""
    me = getattr(world, "_gameplay", None)
    worn = getattr(me, "equipment", None)
    if worn is None or not amount > 0:
        return amount
    wear = getattr(me, "durability", None)
    if wear is not None:
        wear.hit(worn.clothing(), amount)
    pelts = getattr(me, "pelts", None)
    if pelts is None:
        return worn.damage_after(amount)
    health = world.health
    pieces = [(entity, slot, worn._whole(entity)) for slot, (entity, _key) in worn.worn.items()]
    return pelts.damage_after(float(amount) * (1.0 - worn.protection() / 100.0), pieces,
                              health.current / max(1.0, health.maximum), health.wounded, rule_of(kind).melee,
                              worn.typed_reduction())


def through(world, amount: float, why: str, kind: str = OLD_CALLER, now: float | None = None) -> float:
    """Takes `amount` health off the player, less what the clothing keeps away. -> the health that is left.

    `why` goes into the log ("shot by ...", "fell 3.2 m"); `kind` is a key of KINDS; `now` only for the fall, whose
    clock is the game's own. A hit that takes nothing (nothing asked, or the player lies there already) wears nothing."""
    health = world.health
    from . import god
    if god.keeps(world, kind):                           # /god
        return health.current
    from . import logout_wait
    if logout_wait.keeps(world, kind):                   # ALTA_LOGOUT_GOODBYE: saved, and his game is leaving
        return health.current
    from . import finish_off                             # ALTA_FINISH_OFF: who is down can be hurt, and wears their clothing
    if counts(kind) and amount > 0 and (health.current > 0 or finish_off.takes(health, now)):
        try:
            amount = after_clothing(world, amount, kind)
        except Exception as ex:  # noqa: BLE001 - the hit comes first
            log.warning("[HURT] clothing not reckoned: %s: %s", type(ex).__name__, ex)
    before = health.current
    if now is None:
        health.damage(amount, why)
    else:
        health.damage(amount, why, now)
    if kind != "hunger" and health.current < before:         # READ DR_Hunger 26: starving is no damage. healing.py asks
        health.hits = getattr(health, "hits", 0) + 1
    from . import body_rules                                         # ALTA_BODY=killer: the line that says who did it
    body_rules.struck(world, why, kind, before)
    return health.current
