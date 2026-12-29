"""A shot through the head: the game's rule, and what the shooter HEARS of his hits (ALTA_HEADSHOT_SOUND). Off unless it is
set. Built 25 December 2026 (swarm 12, worker 11); proven offline only: NOT HEARD in the game.

    ALTA_HEADSHOT_SOUND=crit         a hit in the head plays the game's headshot sound to the shooter
    ALTA_HEADSHOT_SOUND=crit,hit     and every other hit that takes health plays the game's plain hit sound
    ALTA_HEADSHOT_SOUND=crit,hit,kill   and a kill with a gun or a thrown weapon plays the game's kill sound
    ...,quiet                        and a kill with an axe, a pickaxe, a bow, the spear or the bare hands its quiet kill sound
    ...,assist                       and a kill by one's own horse or by fire its "assist" kill sound
ONE WORD IS ONE SOUND, and no word ever plays another word's sound (1 = crit; all = the five). So each sound can be shown to
the game alone in one hidden run, and the start file names only the words whose run was seen: a kill whose word is not
there is silent. A word that is none of the five is left out, with a line in the log.
Needs ALTA_SOUNDS=1 (sound.py sends it). Read at every hit, so it can be taken back while the game runs; it is JOINED when
the fight is made (combat.from_env), so switching it on needs a new start of the server.

WHAT THE GAME DOES (READ, the game's scripts as text, emulator_out/swarm4/game-side/reader/out; lines of those files):
- The rule. DR_Component_Damageable.txt 115 to 119, Func_CalculateDamage:
      isCrit = override_CanCrit.Get(true) && Instigator.IPlayer && HitVolume.Get() == "Head"
      if (isCrit) amountFinal *= 2 * (critBonusMult ?? 1)
  It is the same script on a man and on an animal, so the rule is the same for both. Only a PLAYER's hit counts twice: a
  bandit's bullet in the player's head counts once.
- Which hit volume: the projectile's own flight says it (DR_Component_BasicProjectile.txt 311, OutHitVolume) and hands it on
  with Override_CanCrit = ProjectileData.CanCrit (424 to 435). Every ammunition's CanCrit is true (all_DCR.txt, 20 of 20).
  So bullets, shotgun pellets and arrows can all be headshots. critBonusMult is the weapon's HeadshotMulti = 1 + the stats
  of weapon and player (DR_Component_WeaponStats.txt 71 to 74; the rifle scope, a meal). Thrown weapons too
  (DR_WeaponComponent_Throwable.txt 100 to 109). A blow never: DR_MeleeAttack.txt 217, Override_CanCrit false.
- The mark. DR_Player_3P.txt (script 457) actions 22 to 26: a hit the player did to another that took health adds 1 to
  CritCount when it was a crit, else 1 to HitCount; the widget WBP_HitPip (state 2) follows both.
- The sound. DR_PlayerBody.txt, part "Combat Results", actions 19 to 23 (lines 971 to 987): the same hit (another, health
  lost, no breakable thing, no damage over time) plays ON THE SHOOTER'S BODY SCENE
      AAE_UI_HitIndicator_Damage_Crit      when it was a crit
      AAE_UI_HitIndicator_Damage_Default   else
  and a kill (actions 3 to 18, lines 925 to 969) plays the weapon's OverrideOnKillSound, or without one
  AAE_UI_HitIndicator_Damage_Kill. OverrideOnKillSound is AAE_UI_HitIndicator_Damage_Kill_Quiet on the axes, the pickaxes,
  both bows and the spear (all_DCR.txt 40918, 41660, 41786, 43717, 44365, 44878; the tiers and the Hartspear are "built on"
  those). Killed with the bare hands (the weapon is the player himself): Kill_Quiet. Killed by one's horse or by damage
  over time (fire): AAE_UI_HitIndicator_Damage_Kill_Assist. The killing hit plays its hit sound AND the kill sound.
- The blood. DR_Component_BasicProjectile.txt 468 to 474: a body hit in the "Head" shows NS_Blood_Headshot, else NS_Blood_Entry.

WHAT THE SERVER DID BEFORE THIS FILE (READ, combat.py; SEEN in run 174538: "white hit mark, red for the head"):
- A man has a head (combat.HEAD: 152 to 166 above the feet, radius 16, times his size), an animal has one ball for its head
  where its bones put it in the clip it plays (animals.body_shape; a flying bird the game's own volumes, birds.py). A snake
  and whatever has no bones here is one ball without a head.
- A bullet, pellet or arrow that goes through it counts twice (combat.HEAD_TIMES), times the scope's or the meal's factor;
  a thrown weapon likewise (throwing.py); a blow never. combat.strike(number, damage, head, ...) is told, and it calls
  weapons.mark_hit(head): script 457's members 10 (HitCount) and 6 (CritCount). All of that is the game's rule already.
- NOTHING was played to the shooter. That is what this file adds.

WHAT THIS FILE DOES. It joins combat.strike as a hook (hooks.py), the innermost one, and listens: when the hit took health,
it plays the sounds above with sound.play(world, name), which is "on the player": the game's own one-sound thing
DR_OutroSound hung on the player's body scene (sound.py; that form went to the owner's game 40 times in his session of
24 December, 6 of them with an announced sound; nobody has said that he heard them). Three of the sounds have no number in the game's dictionary and are announced
while a helper names them (ANNOUNCING_NUMBERS.md): 21800 Crit, 21801 Default, 21802 Kill. Quiet (5911) and Assist (7070)
are in the dictionary: they are sent as they are, nothing is announced for them. An announced number costs 84 bits in
every message; at most three are named at a time (sound.py has three helpers on the player), so never more than 252 bits.
Nothing takes a number out by time: it stays in every message until the helper that named it has played another sound.

OURS, said plainly:
- In the game the shooter's own body script plays these. Here the server asks for the same sound through a helper, because
  the server does not run that script and the game steps the scripts on its own body itself (own_shot.py, GIVEN UP).
- A shotgun's shell is one hit here (combat.py sums its pellets): one sound, the headshot's when any pellet met the head.
- The chat's /kill and /damage go through combat.strike as well: they show the hit mark, so they sound too. They name no
  weapon: what was fired or swung last counts, and before any shot that is the bare hands (the quiet kill).
- Whether the hit was "damage over time" is known only for the flames of a fire bomb (throwing._scorch).
NOT BUILT: NS_Blood_Headshot (see the note 11-headshots.md: the plain blood of ALTA_TRACER=impact is not SEEN yet)."""
from __future__ import annotations

import logging
import re

from .. import switches

log = logging.getLogger("ds.combat")

KNOWN = ("crit", "hit", "kill", "quiet", "assist")
_UI = "AAE_UI_HitIndicator_Damage_"
CRIT, DEFAULT, KILL, QUIET, ASSIST = _UI + "Crit", _UI + "Default", _UI + "Kill", _UI + "Kill_Quiet", _UI + "Kill_Assist"
# The three that the game's dictionary does not have: announced under these numbers, always the same number for the same
# sound (a number keeps its first meaning in a running game). 21800 to 21899 belong to this file; 21803 and up are free.
NUMBERS = {CRIT: 21800, DEFAULT: 21801, KILL: 21802}
SOUND_OF = {"crit": CRIT, "hit": DEFAULT, "kill": KILL, "quiet": QUIET, "assist": ASSIST}        # a word of the switch -> its sound
WORD_OF = {name: word for word, name in SOUND_OF.items()}
ORDER, NAME = 1110, "headshot"               # the place in combat.strike's hook list, see join()
# READ: the recipes whose OverrideOnKillSound is Kill_Quiet, by the first word of this server's key for them; "" is the bare
# hand. Guns, tomahawks, throwing knives, dynamite and a fire bomb's bottle name none: the plain kill sound.
QUIET_WORDS = ("axe", "pickaxe", "spear", "wooden_bow", "recurve_bow")


def _said() -> tuple:
    """(the words of KNOWN that ALTA_HEADSHOT_SOUND asks for, the words in it that are none of them)."""
    said = switches.text("ALTA_HEADSHOT_SOUND").strip().lower()
    if said in ("", *switches.OFF_WORDS):
        return frozenset(), ()
    if said in switches.ON_WORDS:
        return frozenset(("crit",)), ()
    if said == "all":
        return frozenset(KNOWN), ()
    given = [word for word in re.split(r"[,+ ]+", said) if word]
    return frozenset(word for word in given if word in KNOWN), tuple(word for word in given if word not in KNOWN)


def words() -> frozenset:
    """What ALTA_HEADSHOT_SOUND asks for, of KNOWN. Nothing when it is off or not set."""
    return _said()[0]


def unknown() -> tuple:
    """The words in ALTA_HEADSHOT_SOUND that are none of KNOWN (a slip of the pen): they are left out."""
    return _said()[1]


def on() -> bool:
    return bool(words())


def kill_sound(weapon: str, by_horse: bool = False, over_time: bool = False) -> str:
    """The sound of a kill with this weapon (this server's key; "" = the bare hands). READ, see the top."""
    if by_horse or over_time:
        return ASSIST
    if not weapon or weapon.startswith(QUIET_WORDS):
        return QUIET
    return KILL


def sounds_of(head: bool, killed: bool, weapon: str = "", by_horse: bool = False, over_time: bool = False,
              want=frozenset(KNOWN)) -> list[str]:
    """The sounds of one hit that took health, in the order they are asked for: the hit's, then the kill's. Each only
    when its own word is in `want`: a kill whose word is missing has no sound, never the sound of another word."""
    out = []
    if not over_time:                                    # READ action 20: damage over time has no hit sound
        if head and "crit" in want:
            out.append(CRIT)
        elif not head and "hit" in want:
            out.append(DEFAULT)
    if killed:
        name = kill_sound(weapon, by_horse, over_time)
        if WORD_OF[name] in want:
            out.append(name)
    return out


class Heads:
    """What one fight has told the shooter. Hangs on the Combat as `combat.headshot`; nothing of it is saved."""

    def __init__(self, combat) -> None:
        self.combat = combat
        self.heard: list[str] = []                       # the sounds that were ASKED for, the newest last (at most 50):
        self.told = 0                                    # sent or not. `told` counts those that are on their way to the game
        self.said_off = False                            # "ALTA_SOUNDS is off" is logged once

    def play(self, name: str) -> bool:
        from . import sound
        world = self.combat.world
        if not sound.on():
            if not self.said_off:
                self.said_off = True
                log.warning("[HEADSHOT] nothing is heard: ALTA_HEADSHOT_SOUND needs ALTA_SOUNDS=1")
            return False
        if name in NUMBERS:
            sound.MORE.setdefault(name, NUMBERS[name])   # its own number, before sound.py gives it one of its fifty
        self.heard = (self.heard + [name])[-50:]
        went = bool(sound.play(world, name))
        self.told += went
        return went

    def hit(self, number: int, head: bool, killed: bool, more: tuple, named: dict) -> None:
        """combat.strike took health off `number`. `more` and `named` are what the caller said after the damage."""
        want = words()
        if not want:
            return
        c = self.combat
        weapon = getattr(c, "last_weapon", "") or ""
        by_horse = bool((getattr(c, "kill_facts", None) or {}).get("mounted"))          # trampling.py
        over_time = False
        if named.get("jerks", more[3] if len(more) > 3 else True) is False and weapon:
            from . import throwing                       # the flames of a fire bomb (throwing._scorch): damage over time
            row = throwing.THROWN.get(weapon)
            over_time = row is not None and row.fire is not None
        names = sounds_of(head, killed, weapon, by_horse, over_time, want)
        for name in names:
            self.play(name)
        if names:
            log.info("[HEADSHOT] entity %d%s%s: %s", number, " in the head" if head else "", ", killed" if killed else "",
                     ", ".join(names))


def join(combat) -> bool:
    """For combat.from_env: this fight tells its shooter of his hits. Nothing is joined while the switch is off, so the
    hook list of combat.strike is then what it was. -> whether it is joined."""
    if combat is None:
        return False
    odd = unknown()
    if odd:                                              # a slip in the start file must not pass unseen (a line, no byte)
        log.warning("[HEADSHOT] ALTA_HEADSHOT_SOUND: %s is no word of it and is left out; its words are %s",
                    ", ".join(odd), ", ".join(KNOWN))
    if not on():
        return False
    from . import hooks
    hits = hooks.on(combat, "strike")
    if hits.has(NAME):
        return True
    heads = combat.headshot = Heads(combat)

    def heard_strike(strike, number, damage, *more, **named):
        was_dead = number in combat.dead
        landed = strike(number, damage, *more, **named)
        if landed:
            try:
                head = bool(named.get("head", more[0] if more else False))
                heads.hit(number, head, number in combat.dead and not was_dead, more, named)
            except Exception as ex:  # noqa: BLE001 - a sound must never undo a hit
                log.error("[HEADSHOT] the hit was not told: %s: %s", type(ex).__name__, ex)
        return landed
    # 1110: the innermost, right before the hit itself (the meal 10, the worn stats 20 and the own animal 30 are outside).
    # It changes nothing of the call; it must hear what the hit itself answers: True only when health was taken, and a
    # hit on one's own horse (30) never comes this far. The number is 1100 + 10, from "worker 11", to be nobody else's.
    hits.add(heard_strike, order=ORDER, name=NAME, kind="around")
    from . import sound
    log.info("[HEADSHOT] the shooter hears his hits: %s%s", ", ".join(w for w in KNOWN if w in words()),
             "" if sound.on() else " (but ALTA_SOUNDS is off: nothing is sent)")
    return True


def command(ds, rest: str) -> str:
    """The chat's /headshot: what the hit marks count, and one of the five sounds once, for a test run (each word of
    the switch has its sound here, so a hidden run can show every one alone before a fight sends it)."""
    from .commands import Refused
    word, want = rest.strip().lower(), words()
    combat, anim = getattr(ds, "combat", None), getattr(ds, "body_anim", None)
    if combat is None:
        raise Refused("shots hit nobody here (ALTA_COMBAT=1)")
    if not word:
        hits, heads = int(getattr(anim, "hits", 0)), int(getattr(anim, "head_hits", 0))
        state = ("its sounds: " + ", ".join(w for w in KNOWN if w in want)) if want else \
            f"its sounds are off (ALTA_HEADSHOT_SOUND={','.join(KNOWN)})"
        odd = unknown()
        if odd:
            state += f"; not understood in ALTA_HEADSHOT_SOUND and left out: {', '.join(odd)}"
        return (f"{hits + heads} of your hits took health since you joined, {heads} of them in the head. A head counts "
                f"twice for bullets, arrows and thrown weapons, never for a blow; {state}.")
    if word not in SOUND_OF:
        raise Refused(f"say which sound: {', '.join(KNOWN[:-1])} or {KNOWN[-1]}")
    heads = getattr(combat, "headshot", None)
    if word not in want or heads is None:
        raise Refused("that sound is off: start the server with ALTA_HEADSHOT_SOUND="
                      + ",".join(w for w in KNOWN if w in want or w == word))
    if not heads.play(SOUND_OF[word]):
        from . import sound
        if not sound.on():
            raise Refused("not played: ALTA_SOUNDS=1 is needed")
        if getattr(combat.world, "player", None) is None:
            raise Refused("not played: nobody is in the world yet")
        raise Refused("not played: the same sound went out a moment ago, or three sounds are on their way; try again in a second")
    return f"Played {SOUND_OF[word]} to you, once."
