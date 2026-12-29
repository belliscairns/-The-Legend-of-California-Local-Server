"""Who flinches when he is hit, how hard, for how long, and what that does to his next shot: the game's own rules
(ALTA_STAGGER=1, swarm 12, 24 December 2026). Off unless set: then combat.strike does what it did.

WHAT THE SERVER DID (combat.strike): a hit person played one of the game's hit clips (combat.FLINCHES) at the clip's own
length (1.133 to 1.967 s): a hard one from 0.4 of his full health, the one "from behind" whenever the hit came from the
rear half, and he could not fire for the clip's length. Fists made him jerk at most every 3 s, tools and spears never.
A hit animal jerked with its whole body by its own bar (animals.Animal.flinch), whatever hit it.

WHAT THE GAME DOES. People, READ DR_AIAgentCombat (script 638), DR_MeleeAttack, STU_MeleeSettings, DR_AI_Pistol:
- A hit staggers only when it may (Info.Stagger). Tools and spears may not (DoNotStagger starts as true and no recipe
  of theirs changes it); fists and the quick blow may, and name 3 s of immunity after it (PostStaggerImmunityTime).
- After a stagger he is immune for max(the hit's own time, his own): his own is 1 to 3 s for the four tier 5 recipes
  (MinPostStaggerImmunity), nothing for the others; a hit that names none starts 2 s when none is running. While it runs,
  a hit that names a time does not stagger him, and nothing staggers a tier 5 man. A bullet names none: on everybody
  below tier 5 each bullet staggers.
- It is the heavy reaction when the hit took Rand(0.3, 0.5) of his full health or more and he is not staggering already,
  else the light one. The stagger lasts 1.5 s (heavy) or 1.1 s (light), and its clip is moved along by that time
  (Progress of ITF_Anim_HitReaction_Heavy is the stagger's own chaser).
- "Back" only when the hit travels within 45 degrees of where he looks (dot >= 0.707), else "Front".
- He fires only while his aim is ready, and 0.15 to 0.35 s after anything blocked it (DR_AI_Pistol: BlockFiring).
Animals, READ DR_AIAgent_Quadruped_HitReact (action 27): no reaction at all to a hit that may not stagger, nor within
0.4 s of the last reaction of the whole body (staggerLockoutSeconds). The script also asks for an immunity after a hit
that names a time, but nothing ever starts that timer (StaggerImmunityChaser: "never set by this script"), so an animal
has none: fists and the quick blow make it react every time, 0.4 s apart. The rest (the bar that rises) is
animals.Animal.flinch.

WHAT THIS DOES WITH THE SWITCH ON: exactly those rules. The clips and the form they are sent in are the ones the server
sent before (SEEN, run 174538: a bandit flinches): the Movement entry with the clip and how far into it.
INFERRED: the reaction blocks his fire for its whole length (the scripts block it by animation events of the clip,
"BlockAiming" and "BlockFiring", whose lengths are UNKNOWN), then the game's 0.15 to 0.35 s.
OURS: which of two or three clips of a kind is played is drawn by the server's own dice (the game draws by a seed and a
parity inside its graph). A hit "by hand" is known by combat.last_weapon and combat.sounds_as.
NOT DONE: the reaction while he walks ("MoveReact", no such word in the dictionary), the small jerk of an animal that
is laid over its walk ("Flinch"), the "Trample" kind, the pain voice by the game's three strengths (sound.py has its own
thresholds), the knock-down. Each would be a form never sent.

Nothing is saved: an immunity lasts three seconds at most. The times hang on the Combat (kept over a join in a kept
world) and are dropped when the world's clock is behind them."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from .. import switches

log = logging.getLogger("ds.combat")

LIGHT, HEAVY = 1.1, 1.5                      # READ DR_AIAgentCombat: lightHitReactDuration, heavyHitReactDuration
HEAVY_FROM = (0.3, 0.5)                      # READ: the part of the full health, drawn anew for each hit
BACK = 0.707                                 # READ: dot(where he looks, where the hit travels)
AFTER = 2.0                                  # READ: the immunity a stagger starts when the hit names none
TIER5 = (1.0, 3.0)                           # READ all_DCR.txt: MinPostStaggerImmunity of the four tier 5 recipes
BY_HAND = 3.0                                # READ DR_Unarmed, DR_QuickMelee: PostStaggerImmunityTime
LOCKOUT = 0.4                                # READ DR_AIAgent_Quadruped_HitReact: staggerLockoutSeconds
FIRES_AFTER = (0.15, 0.35)                   # READ DR_AI_Pistol and the other guns: after BlockFiring
_TIER5 = re.compile(r"DCR_AIAgent_(Carbine|Pistol|Shotgunner|Sniper)_Tier5\b")


def on() -> bool:
    return switches.on("ALTA_STAGGER")


@dataclass
class State:
    at: float = 0.0                          # the world's clock when it was last written
    until: float = 0.0                       # he staggers until then
    immune: float = 0.0                      # the immunity runs until then
    locked: float = 0.0                      # an animal: no reaction before
    parity: bool = False
    count: int = 0                           # how often it staggered (for the tests and the log)


def state(combat, number: int) -> State:
    """What is known of this one's last stagger. A new one when the clock is behind it (another world, or it began again)."""
    all_ = combat.__dict__.setdefault("staggers", {})
    st = all_.get(number)
    if st is None or combat.world.clock < st.at:
        st = all_[number] = State()
    return st


def staggering(combat, number: int) -> bool:
    """Is he in a stagger now? (The game's IStagger: who asks may not let him strike or step aside meanwhile.)"""
    st = getattr(combat, "staggers", {}).get(number)
    return bool(on() and st is not None and st.at <= combat.world.clock < st.until)


def takes(combat, thing, damage: float, full: float, direction, jerks: bool) -> bool:
    """combat.strike, for somebody who is hit and lives. True: done here by the game's rules. False: the switch is off (or
    something failed) and combat.strike goes on as before."""
    if not on():
        return False
    try:
        if combat._is_creature(thing):
            _animal(combat, thing, damage, full, direction, jerks)
        else:
            _person(combat, thing, damage, full, direction, jerks)
        return True
    except Exception:  # noqa: BLE001 - then the old way
        log.exception("[STAGGER] the hit on entity %s could not be reckoned", getattr(thing, "number", "?"))
        return False


def _by_hand(combat) -> bool:
    """The fists or the quick blow (combat.blow sets both before it strikes). A hit before any weapon was used, as of a
    command, is none of the two: it counts as a bullet does."""
    return getattr(combat, "sounds_as", None) == "" or getattr(combat, "last_weapon", None) == ""


def _dot(thing, direction) -> float:
    import math
    yaw = math.radians((thing.entity.rotation or (0.0, 0.0, 0.0))[1])
    return direction[0] * math.cos(yaw) + direction[1] * math.sin(yaw)


def _person(combat, thing, damage: float, full: float, direction, jerks: bool) -> None:
    from . import people
    from .combat import FLINCHES
    from .spawns import RECIPES
    person = people.person_of(RECIPES[thing.key])
    light, hard, back = FLINCHES[person["stance"]]
    clock, st = combat.world.clock, state(combat, thing.number)
    named = BY_HAND if _by_hand(combat) else 0.0
    own = bool(_TIER5.search(str(person.get("dcr") or "")))
    blocked = 0.0
    if jerks and not ((named > 0 or own) and clock < st.immune):
        if named > 0 or own:
            st.immune = clock + max(named, combat.rng.uniform(*TIER5) if own else 0.0)
        elif clock >= st.immune:
            st.immune = clock + AFTER
        heavy = damage / full >= combat.rng.uniform(*HEAVY_FROM) and clock >= st.until
        seconds = HEAVY if heavy else LIGHT
        path = combat.rng.choice(back if _dot(thing, direction) >= BACK else hard if heavy else light)[0]
        st.at, st.until, st.parity, st.count = clock, clock + seconds, not st.parity, st.count + 1
        combat._play(thing, (path, seconds))
        blocked = seconds + combat.rng.uniform(*FIRES_AFTER)
        log.info("[STAGGER] %s (entity %d): %s, %.1f s; fires again after %.2f s, immune for %.1f s",
                 people.name_of(thing.key), thing.number, "heavy" if heavy else "light", seconds, blocked, st.immune - clock)
    else:
        st.at = clock
        if jerks and named > 0:                                       # the game starts no 3 s for a blow that did not stagger him
            getattr(combat, "_steady", {}).pop(thing.number, None)
        log.info("[STAGGER] %s (entity %d): no stagger (%s)", people.name_of(thing.key), thing.number,
                 "this hit may not" if not jerks and not (named > 0 and clock < st.immune) else f"immune for {st.immune - clock:.1f} s more")
    if combat.bandits:
        combat.bandits.hurt(thing.number, blocked)


def _animal(combat, thing, damage: float, full: float, direction, jerks: bool) -> None:
    from .combat import BLOWS, side_hit
    mover = getattr(thing.entity, "animal", None)
    if not mover:
        return
    clock, st = combat.world.clock, state(combat, thing.number)
    weapon, hand = getattr(combat, "last_weapon", ""), _by_hand(combat)
    trample = (getattr(combat, "kill_facts", None) or {}).get("damage_type") == "Trample"
    # READ action 27: only Info.Stagger and the 0.4 s count. The fists and the quick blow may stagger (DoNotStagger false);
    # `jerks` is False for them only inside combat's own 3 s, which is a person's immunity and not an animal's.
    if not jerks and not trample and not hand and weapon in BLOWS:    # a tool or a spear: a blow that may not stagger
        why = "this blow may not"
    elif clock < st.locked:
        why = "within 0.4 s of the last"
    else:
        why = ""
    if why:
        st.at = clock
        log.info("[STAGGER] entity %d: no reaction (%s)", thing.number, why)
        return
    if mover.flinch(combat._next_frame(), side_hit((thing.entity.rotation or (0.0, 0.0, 0.0))[1], direction), damage / full):
        st.at, st.locked, st.count = clock, clock + LOCKOUT, st.count + 1
