"""A swing that meets the world is shown whole (26 December 2026, the owner's note 31: "attacking things with melee that arent
attackable like the environment cvuts the animation short"). Needs ALTA_SWING=1.

  ALTA_SWING_WHOLE=world,run,sound,wood,late,dust,weak,bash     each word by itself, 1 = all; off: not a byte changes (tests/test_whole_swing.py)
      world   (ALTA_SWING_CHOP too) a pickaxe that meets the ground, a wall, a trunk or a rock it cannot work on strikes it: "AttackHit" to its end,
              as at a rock that gives ore
      run     no sprint in the arms while a tool swings and 0.75 s after the attack out of a sprint; that attack's wind-up keeps the
              sprint to its end, also when the player stops in the middle of it (the spear's too)
      sound   (with "world" and ALTA_SOUNDS) the game's sound of a tool that meets the world
      wood    the arms chop at every tree and trunk that this swing cuts (needs ALTA_TREES with "reach")
      late    what the blade meets is asked when the wind-up ends, as in the game, and not only at the click
      dust    (with "world") the effect where the pickaxe meets the world, 0.15 s after it. NEVER SENT with these numbers
      weak    a tool too weak for this tree or rock is heard, and a rock gives its dust
      bash    the quick melee (also with a gun in the hands) moves the arms: "QuickMelee1", "QuickMelee2". NEVER SENT

READ (emulator_out/swarm4/game-side/reader/out):
- DR_Component_AttackType_Tool_Pick [52] looks 250 units along the look, at the world too. What it meets decides: ground to be mined [162], and
  everything else that has no health [208], is AxeHit: the word "AttackHit" [42] [43] until 31/30 s after the click [39], the way still AttackHorizR.
  Only somebody with health [206] or nothing at all [216] gives the plain swing [45]. The sound of what cannot be mined is AAE_Imp_Axe_World [194].
- DR_Component_AttackType_Tool_Axe [43] [47] [49] look for trees and logs only and never at the world: an axe against a wall is the plain swing,
  as long as one into thin air. DR_MeleeAttack [2] (axe, pickaxe, spear) finds only what has health. So there the world shortens nothing.
- The sprint: Tool_Pick [30] and Tool_Axe [23] DisableSprint while the tool swings; [11]-[14] ForceSprint and forwards while the attack out of a
  sprint winds up; [19] [20] DisableSprint and a cooldown of 0.75 s from its attack on. DR_Component_AttackType_Melee [10] [14] [15]: the spear's too.
MEASURED in the owner's log: rocks he could work on got 1.033 s with "AttackHit" (15:26:40 to :44). His swing at the earth (15:26:55.057) was the
attack out of a sprint: he let go of W 0.11 s into it, so "Sprint" became "Stand" in the middle of the wind-up, and 0.29 s after its end the word
"Sprint" was there again. At 15:26:41.714 "Sprint" came into the middle of an "AttackHit". Digging sends nothing to the arms: it was not that.
INFERRED: that the change of the word for the legs is what cuts the arms' clip.
OURS: whether the world is there is reckoned from the height map, the known trees and rocks, settlements and what the player built: the height map
is some 10 units wrong, so a look that just misses may count as a hit and the other way round. The game's recovery of 18/30 s after such a
hit is left out, and when the blow, the digging and the gathering land is what it was: only the arms and the swing's length (1.033 for 0.833 s) change.
WOOD. MEASURED (the owner's logs of 26 December, 03:53 and 13:58): about eleven times "the first swing" (0.9 s, the blade goes through)
was followed by "axe at the tree" or "at the trunk". Cause: the gathering cuts 70 units farther and 35 beside (timber.STEP_BACK, BESIDE)
and a felled trunk along its whole length; the question which swing the arms show asked with the bare reach.
LATE. READ Tool_Axe [136], Tool_Pick [143]: the look comes with the end of the 10/30 s of wind-up. OURS: who had somebody in reach at the
click keeps the swing; when the gathering lands stays as it was reckoned at the click (0.07 s of difference).
DUST. READ Tool_Pick [192]: turned along the wall's normal, the surface's PickaxeEffect. INFERRED: which one (the table
AltaSurfaceResponse was not read): earth NS_Impact_Pickaxe_Soil, rock _Stone, everything of wood and houses NS_Impact_WoodSplinter_Axe.
The shake of the camera [189] and the sparks of bedrock [193] are not made: no form for the first, nothing here knows bedrock.
BASH. READ DR_PlayerAnimation [22] [23] and its procedure QuickMelee: the word stands 0.1 s, QuickMelee1 and 2 in turn. The dictionary has
no number for them; announced as medical.py announces "Bandage" (SEEN in run 065220).
The words of "world" are all known forms ("AttackHit" with AttackHorizR: at each rock). The body's speed is run_anim.py's, not changed here."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.combat")

SWITCH, WORDS = "ALTA_SWING_WHOLE", ("world", "run", "sound", "wood", "late", "dust", "weak", "bash")
LOOKS_FAR, STEP = 250.0, 25.0                            # READ Tool_Pick [52]; OURS
COOLDOWN = 0.75                                          # READ Tool_Pick [20], Tool_Axe [18], Melee [15]
SOUND = "AAE_Imp_Axe_World"                              # READ Tool_Pick [194]


LOG_THICK = 45.0                                         # OURS: the look passes a lying log's middle so near
BASH_NUMBERS = (21001, 21002)                            # announced, only while shown: swing.py's block 21000 to 21099
BASH_SHOWN, BASH_KEPT = 0.15, 1.0                        # READ 0.1 s; OURS: 0.15 s, as weapons.SHOT_SHOWN, so that a frame has it


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    return frozenset(WORDS) if switches.is_on(said) else frozenset(w.strip() for w in said.split(",")) & frozenset(WORDS)


# -- "world" --------------------------------------------------------------------------------------------------------------
def meets(anim) -> str:
    """What of the world is in the pickaxe's way: "ground", "trees", "logs", "rocks", "houses", "built", "doors"; "" for nothing."""
    found = _found(anim)
    return found[0] if found else ""


def _found(anim) -> tuple | None:
    """(what, the place, (pitch, yaw) of the way it faces) of the nearest of the world in the pickaxe's way. Never raises."""
    gather = getattr(anim, "swing_gather", None)
    if gather is None or gather.world.player is None:
        return None
    try:
        if gather._meets_somebody(anim.slots.get(anim.slot, "")):
            return None
        eye, ahead = gather._aim()
        near = min(_ways(gather, eye, ahead), key=lambda one: one[0], default=None)
        if near is None:
            return None
        far, what, up = near
        facing = math.degrees(math.atan2(-ahead[1], -ahead[0]))          # OURS: a wall and a trunk face the player
        return what, tuple(e + far * a for e, a in zip(eye, ahead)), (90.0, 0.0) if up else (0.0, facing)
    except Exception:  # noqa: BLE001 - then it is a plain swing
        log.exception("[SWING] whether the world is in the way could not be asked")
        return None


def _ways(gather, eye, ahead):
    """(how far from the eye, what, does it face upwards) of all that lies in the look within LOOKS_FAR."""
    from . import cover, doors, settlement_ground, true_ground

    def at(far: float) -> tuple:
        return tuple(e + far * a for e, a in zip(eye, ahead))
    end = at(LOOKS_FAR)
    land = true_ground.of(gather.land)
    inside = getattr(settlement_ground.ground(), "_inside", None)

    def stands(far: float) -> str:
        x, y, z = at(far)
        low = land.at(x, y) if land is not None else None
        if low is not None and z <= low:
            return "ground"
        there = inside(x, y) if inside is not None and low is not None and z - low < cover.ROOF else None
        return "houses" if there is not None and there[0] is not None and settlement_ground.solid(*there[:3]) else ""
    for n in range(1, math.ceil(LOOKS_FAR / STEP) + 1):
        what = stands(n * STEP)
        if what:
            free, full = (n - 1) * STEP, n * STEP
            for _ in range(4):
                half = (free + full) / 2
                free, full = (free, half) if stands(half) == what else (half, full)
            yield full, what, what == "ground"
            break
    if gather.combat is not None:
        found = (getattr(gather.combat, "cover", None) or cover.Cover(gather.combat)).meets(eye, end, frozenset(("trees", "rocks")))
        if found is not None:
            yield found[0] * LOOKS_FAR, found[1], False
    timber = getattr(gather, "timber", None)
    if timber:
        for piece in timber.logs:
            if piece.number is None or piece is timber.hand or piece.sled is not None:
                continue
            far = max(0.0, min(LOOKS_FAR, sum((p - e) * a for p, e, a in zip(piece.pos, eye, ahead))))
            if math.dist(at(far), piece.pos) <= LOG_THICK:
                yield far, "logs", True
        for key in timber.falls:
            if key in timber.trees and timber.lying(key, eye, end):
                yield next(n * STEP for n in range(1, 11) if n == 10 or timber.lying(key, eye, at(n * STEP))), "trees", True
    walls = getattr(getattr(timber, "server", None), "built_walls", None)
    met = walls.met(eye, end) if walls is not None else None
    if met is not None:
        yield met[0] * LOOKS_FAR, "built", met[1].kind != "wall"
    shut = getattr(gather.world, "doors", None)
    door = shut.blocks(eye, end, True) if shut is not None else None
    if door is not None:
        yield (doors._cross(eye, end, *door.leaf(0.0)) or 0.0) * LOOKS_FAR, "doors", False


def _tell(anim, found: tuple, after: float) -> None:
    """The pickaxe meets this of the world `after` seconds from now: the sound, and the dust 0.15 s behind it."""
    what, where, turn = found
    world = anim.swing_gather.world
    log.info("[SWING] the pickaxe strikes the world: %s", what)
    if "sound" in words():
        from . import sound
        sound.play(world, SOUND, after=after)
    if "dust" in words():
        from . import chips
        chips.strike(world, what, where, turn, after)


def struck(anim, p):
    """HOOK swing.begins: this plain swing `p`, or the one that strikes the world in its place."""
    from . import swing
    if p.tool != "Pickaxe" or p.kind not in ("first", "second") or not swing.chop_on() or "world" not in words():
        return p
    found = _found(anim)
    if not found:
        return p
    plain = swing._made("first", p.tool, p.at) if p.kind == "second" else p
    hit = swing._made("chop", p.tool, p.at)
    hit.opens, hit.lasts, hit.lands, hit.rest = plain.opens, plain.lasts, plain.lands, 0.0
    if "late" not in words():
        _tell(anim, found, hit.lands)                    # with "late" it is told when the wind-up ends
    return hit


# -- "wood" ---------------------------------------------------------------------------------------------------------------
def farther(axe: bool) -> tuple:
    """HOOK swing._stands: (how much farther than the tool's reach the arms look for wood, how far beside it): with the word what
    timber.hit and gathering._land_real work with, so what is cut is also chopped at."""
    from . import foliage, timber
    if axe and "wood" in words() and "reach" in timber.words():
        return timber.STEP_BACK, timber.BESIDE
    return 0.0, foliage.SLACK


# -- "late" ---------------------------------------------------------------------------------------------------------------
def begun(anim, p, how: str) -> None:
    """HOOK swing.begins: notes whom the click had in reach: that swing is theirs to its end (gathering.blow asks then too)."""
    if "late" in words():
        gather = getattr(anim, "swing_gather", None)
        p.busy = gather is not None and bool(gather._meets_somebody(how))


def late(anim, p, now: float):
    """HOOK swing.advance: once, when the wind-up is over: does this swing still meet what it was begun for? -> the plan from now on."""
    from . import swing
    if p.looked or p.kind not in ("first", "chop") or now < p.at + swing.WINDUP or "late" not in words():
        return p
    p.looked = True
    try:
        gather, how = getattr(anim, "swing_gather", None), anim.slots.get(anim.slot, "")
        if gather is None or p.busy or gather._meets_somebody(how):
            return p
        wood = swing._stands(anim, how) if swing.chop_on() else ""
        found = _found(anim) if not wood and p.tool == "Pickaxe" and swing.chop_on() and "world" in words() else None
        kind = "chop" if wood or found else "first"
        if kind != p.kind:
            new = swing._made(kind, p.tool, p.at)
            new.slot, new.draws, new.asked, new.winds, new.looked = p.slot, p.draws, p.asked, p.winds, True
            log.info("[SWING] %s: as the wind-up ends there is %s: now the %s swing", how, wood or (found[0] if found else "nothing"), kind)
            p.dropped = True                             # its swish is not told any more
            anim.swing_plan, p = new, new
            if kind == "first" and gather.combat is not None:
                swing.swish_of(gather.combat, how, new, max(0.0, new.at + new.windup - now))
        if kind == "chop":
            p.way = swing.way_at(p.tool, wood)
            p.rest = 0.0 if found else swing.CHOPS[p.tool][3]
        anim._attack_until = p.end + p.rest
        if found:
            _tell(anim, found, 0.0)
    except Exception:  # noqa: BLE001 - then it goes on as it began
        log.exception("[SWING] what the blade meets could not be asked")
    return p


# -- "weak" ---------------------------------------------------------------------------------------------------------------
def too_weak(gather, how: str, kind: str, thing, why: str | None) -> None:
    """HOOK gathering.work_thing: this tool is too weak for this tree or rock: nothing is won, but it is heard, and a rock gives
    its dust (READ Tool_Axe [150], [155]; Tool_Pick [211], [213])."""
    if "weak" not in words() or "not strong enough" not in (why or ""):
        return
    try:
        from . import chips, sound
        if kind == "tree":
            sound.play(gather.world, "AAE_Imp_Pickaxe_Bedrock")
        else:
            sound.worked(gather.world, "rock", str(thing.key), "rock", False)
            chips.shown(gather, how, "rock", str(thing.key), (thing.x, thing.y, thing.z))
    except Exception:  # noqa: BLE001
        log.exception("[SWING] the blow of a weak tool could not be told")


# -- "bash" ---------------------------------------------------------------------------------------------------------------
def bash(anim) -> None:
    """HOOK body_anim._quick_melee: the arms show the blow. Announced now, with the input: a message whose room is worked out
    already must not get longer (medical.py)."""
    if "bash" not in words():
        return
    from . import body_anim, producer
    number = (anim.bashes if hasattr(anim, "bashes") else 0) % 2
    anim.bashes = number + 1
    word, wanted = body_anim.BASHES[number], BASH_NUMBERS[number]
    if producer.ANNOUNCED.setdefault(wanted, word) != word:
        return
    body_anim._numbers[word] = wanted
    anim._hand = word, anim.clock() + BASH_SHOWN
    log.info("[SWING] the quick melee is shown: %s", word)


def bash_over(anim) -> None:
    """HOOK body_anim.tick: an announced text takes room in every message: away with it a while after it was shown."""
    from . import body_anim, producer
    word, until = anim._hand
    if word in body_anim.BASHES and anim.clock() >= until + BASH_KEPT:
        anim._hand = "", 0.0
        for number, one in zip(BASH_NUMBERS, body_anim.BASHES):
            if producer.ANNOUNCED.get(number) == one:
                del producer.ANNOUNCED[number]
            body_anim._numbers.pop(one, None)


# -- "run" ----------------------------------------------------------------------------------------------------------------
def _legs(anim) -> str:
    """"on": the arms show the sprint whatever the keys say; "off": they show none; "": as it is."""
    from . import swing
    if not swing.on() or "run" not in words() or anim.fallen or anim.work is not None:
        return ""
    held = anim.held
    if held is None or held.rounds:
        return ""
    since = anim.clock() - anim._swing_at
    windup, attack = anim.swing_times(held)
    p = swing.plan(anim)
    rush = p.kind == "sprint" if p is not None else held.word == "Spear" and anim._rush
    if rush:
        if 0.0 <= since < windup:
            return "on" if anim.movement in ("Stand", "Walk") else ""
        return "off" if 0.0 <= since < windup + attack + COOLDOWN else ""
    return "off" if p is not None and 0.0 <= since < windup + attack else ""


def key(anim) -> tuple:
    """HOOK weapons._key: the data goes out again when this changes."""
    legs = _legs(anim)
    return ("legs", legs) if legs else ()


def legs(anim, values: dict) -> None:
    """HOOK weapons.named_values."""
    said = _legs(anim)
    if said == "on":
        values.update(BaseMovementState="Walk", MovementState="Sprint", IsSprinting=True)
    elif said == "off" and values.get("MovementState") == "Sprint":
        values.update(MovementState=anim.movement, IsSprinting=False)
