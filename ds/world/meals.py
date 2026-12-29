"""What each meal gives: the meal stats that did nothing on this server. Switch: ALTA_MEALS=1 (all) or words: reload, swing, quiet,
unaware, skinning, throwing, pie. Off: every number as before, and no die is thrown more. Rules only: nothing new is sent.

The stats and their numbers are the game's (READ all_DCR.txt, data/food.json); survival.py holds the meal and multiplies them by
what it was cooked from. Here is where each of them acts:
  reload    Chili, Weapon_ReloadSpeedMulti 0.1: every part of a reload takes 1 / 1.1 of its time
  swing     Flapjacks, Weapon_MeleeSwingSpeedMulti 0.15: the time from one swing of a tool to the next is 1 / 1.15 of it. The
            swing's picture and the moment it hits stay (OURS: those times are the clip's own)
  quiet     Enchiladas, FootstepVolumeMulti -0.12: animals hear the steps that much less loud
  unaware   Enchiladas, DamageIncrease_UnawareTarget 0.4: more damage to an animal or a bandit that had not noticed the player when
            the trigger was pulled or the swing began (READ DR_Lib_PlayerWeapons state 5: "does not know of the attacker")
  skinning  Pemmican, LuckyGathering_Skinning 0.08: the chance that a kind of thing off a carcass comes twice (INFERRED from the
            name and from what LuckyGathering does, rest.py)
  throwing  Pie, DamageIncrease_Throwing 0.18 and ProjectileSpeed_Throwing 0.18: tomahawk and spear; not blast and flames (OURS)
  pie       Pie, MeleeDamageMulti 0.24. THE FAULT: the weapons call the fight's blow() past the list the meal listens on, so a swing
            of the axe never counted as one. Now it is noted where every blow begins.
ACTED ALREADY, elsewhere: Biscuits, Empanadas, Pozole's head shots, Scramble, Stew, Pemmican's animals (survival.py), Fish Fry (fishing.py).
The Roast's sprint and climbing: ALTA_MOVES=gear. NOT here: Pozole's zoom (the view is the game's own; no number of it is sent).

Saved: nothing here; the meal is kept by survival.py. HOOKS: combat.blow, weapons._advance and _attack, prey._steps_heard,
harvesting.harvest, throwing.way; fire and strike of the fight through hooks.py."""
from __future__ import annotations

import dataclasses
import logging

from . import hooks
from .. import switches

log = logging.getLogger("ds.meals")

SWITCH, WORDS = "ALTA_MEALS", ("reload", "swing", "quiet", "unaware", "skinning", "throwing", "pie")
NOTES, COUNTS, NAME = 5, 12, "meal: unaware"             # places in the fight's lists: before everybody; after the meal (10),
                                                         # before fight_more.py (15)


def chosen() -> frozenset:
    said = {w for w in switches.text(SWITCH).strip().lower().replace(" ", ",").split(",") if w}
    return frozenset(WORDS) if any(switches.is_on(w) for w in said) else frozenset(said & set(WORDS))


def stat(world, word: str, name: str) -> float:
    """What the meal adds to this stat now; 0 while the word is not chosen, without a meal, or when nothing is known."""
    if word not in chosen():
        return 0.0
    survival = getattr(getattr(world, "_gameplay", None), "survival", None)
    return survival.stat(name) if survival is not None else 0.0


def _faster(times, more: float):
    return times if not more else tuple(t / max(0.1, 1.0 + more) for t in times)


# --- one line each, where it acts ------------------------------------------------------------------------------------------
def reload(anim, times):
    """HOOK weapons._advance: (intro, one round, outro, outro of an empty gun) in seconds."""
    return _faster(times, stat(getattr(anim, "meal_world", None), "reload", "Weapon_ReloadSpeedMulti"))


def swing(anim, now: float) -> None:
    """HOOK weapons._attack, when a swing with a tool has begun: the next one may come sooner."""
    more = stat(getattr(anim, "meal_world", None), "swing", "Weapon_MeleeSwingSpeedMulti")
    if not more:
        return
    whole = anim._attack_until - now
    plan = getattr(anim, "swing_plan", None)
    least = plan.end - now if plan is not None else 0.0  # the swing itself is not cut short (ALTA_SWING holds its end)
    anim._attack_until = now + max(least, whole / max(0.1, 1.0 + more))


def steps(world, noise: tuple) -> tuple:
    """HOOK prey._steps_heard: (how far, how loud)."""
    less = stat(world, "quiet", "FootstepVolumeMulti")
    return noise if not less else (noise[0], noise[1] * max(0.0, 1.0 + less))


def skinned(world, won: dict, rng) -> dict:
    """HOOK harvesting.harvest: what came off the carcass."""
    chance = stat(world, "skinning", "LuckyGathering_Skinning")
    return won if chance <= 0 else {key: n * 2 if n > 0 and rng.random() < chance else n for key, n in won.items()}


def thrown(world, row):
    """HOOK throwing.way: the thing that flies, faster and harder."""
    harder, faster = (stat(world, "throwing", n) for n in ("DamageIncrease_Throwing", "ProjectileSpeed_Throwing"))
    if not harder and not faster:
        return row
    return dataclasses.replace(row, damage=row.damage * (1.0 + harder), speed=row.speed * (1.0 + faster))


def blow(combat) -> None:
    """HOOK combat.blow, every one: the fists', the tools', the quick one."""
    words = chosen()
    if "pie" in words and getattr(combat, "_meal_owner", None) is not None:
        combat._meal_owner._attack = ("blow", False)
    if "unaware" in words:
        _look(combat)


# --- who had not noticed him ------------------------------------------------------------------------------------------------
def unaware(combat) -> frozenset:
    """The animals and the bandits that know nothing of the player now."""
    out = set()
    minds = getattr(combat.bandits, "minds", None) or {}
    out.update(number for number, mind in minds.items() if not mind.alert)
    for number, thing in combat.world.things.items():
        mover = getattr(thing.entity, "animal", None)
        if mover is not None and number not in combat.dead:
            mind = getattr(mover, "mind", None)
            if mind is None or getattr(mind, "phase", "calm") == "calm":
                out.add(number)
    return frozenset(out)


def _look(combat, *_more, **_named) -> None:
    try:
        combat._meal_unaware = unaware(combat) if stat(combat.world, "unaware", "DamageIncrease_UnawareTarget") else frozenset()
    except Exception:  # noqa: BLE001 - the shot comes first
        log.exception("[MEAL] who had noticed him is not known")
        combat._meal_unaware = frozenset()


def _strike(combat):
    def strike(go, number, damage, *more, **named):
        from . import fight_more                         # ALTA_FIGHT=unaware reckons the same 40% with the other bonuses: once only
        if not (fight_more.on("unaware") and getattr(combat, "more", None) is not None) and number in getattr(combat, "_meal_unaware", ()) and 0 < damage < 1e5:
            extra = stat(combat.world, "unaware", "DamageIncrease_UnawareTarget")
            combat._meal_unaware = combat._meal_unaware - {number}      # the next hit finds it warned
            damage *= 1.0 + extra
        return go(number, damage, *more, **named)
    return strike


def joined(server) -> None:
    """HOOK ds/server.py, by name, at every join."""
    if server.body_anim is not None:
        server.body_anim.meal_world = server.world
    words, combat = chosen(), getattr(server, "combat", None)
    if not words:
        return
    if "unaware" in words and combat is not None:
        combat._meal_unaware = frozenset()
        hooks.on(combat, "fire").add(lambda *a, **k: _look(combat), order=NOTES, name=NAME, kind="before", replace=True)
        hooks.on(combat, "strike").add(_strike(combat), order=COUNTS, name=NAME, kind="around", replace=True)
    log.info("[MEAL] on: %s", ", ".join(sorted(words)))
