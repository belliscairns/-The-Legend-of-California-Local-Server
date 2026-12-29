"""A dead animal goes down the way it was going and the way it was hit (ALTA_CARCASS_FALL=side, run or 1; off without it).

THREE STEPS, each with the one before it, so that one hidden run each can judge them (the owner's list says a dead animal
must not "stand, vanish or slide", and the last two steps MOVE one stiff body over the ground, which can look like a slide):
  ALTA_CARCASS_FALL=side   a dead animal tips to the side the hit pushes it to; =run: it also goes on as it ran; =1: the hit also pushes it away. Off without it.

- side: it lies where it died, as before. Nothing moves, so nothing can slide. A kind with a falling clip of its own
  (deer, elk) is not changed at all by this step.
- run: it also goes on the way it was running while it falls (at most MOST_FAR), slower and slower.
- 1: the killing hit also pushes it away (at most MOST_PUSHED). This is the step that glides sideways.

THE GAME'S OWN WAY, and why it is not this (READ 25 December 2026, emulator_out/swarm4/game-side/reader/out):
- A dead animal is a physics ragdoll. DR_CritterRootMotionAnimControl (script 228) states 36 to 38 hand the animation graph
  ITF_IAnim_Death: Death_Type ("Death_Impulse", "Death_Impulse_Shotgun", with an arrow "Death_Animate"), Death_Impulse,
  Death_ImpulseBone (the hit volume), Death_VelocityScale, Death_Seed. None of these variables is in the form a game is sent
  ("rem -"): the game is not asked to work the fall out. The SERVER simulates the body and sends the result in the Movement
  entry: AnimationState.Instructions with an FRagdollOutputInstruction (Ragdoll asset, BaseBodyPosition, QuatOffset,
  QuatCount) and AnimationState.RagdollQuats, one FQuat16 for every body of the ragdoll (emulator_out/ghidra/out/step6/
  types_live.txt 27248 and 9867; emulator_out/swarm4/downed/ragdoll/NOTES.md point 5).
- This server has no physics and never sent that instruction or a RagdollQuats list: both would be forms the game has never
  taken from us, and what is in them (which bodies, in which order, turned against what) is not read. So it is NOT built.
- What the push is, READ in script 228, actions 46 to 64: Death_Impulse = (30000, 30000, 20000) * (the shot's direction X, Y,
  1) * a factor. The factor: 1.35 for a hand weapon; else 0.5 for a hit in a limb, 0.7 in the head or a thigh, 1 elsewhere;
  times clamp(damage of this frame / full health * 2, 0, 1), for a shotgun clamp(damage / full health / 1.75, 0, 1.3).
  "Damage of this frame" is TotalDamage: action 50 adds every hit up, state 43 sets it back to 0 after 0.0161 s. So it is
  the KILLING hit alone (all pellets of one shell), not what the animal lost before. A bear of 900 health killed by a
  rifle's 67.5 gets 0.15 of the impulse, not all of it. Whether AmountTaken is cut down to the health that was left is
  not read (UNKNOWN); here it is the whole damage of the hit.
  Death_VelocityScale is 1: state 38, which is every kill but an arrow's, hands a fixed 1: the body keeps the speed it had.
  (Action 54 sets the variable to 0.15, but only in the branch of a hand weapon, action 51, while the animal's own
  "EnableMeleeSweep" runs, and only state 37, the arrow's, reads the variable. An arrow is no hand weapon: it never counts.
  Until the repair of 25 December this file took 0.15 for every kill of an animal in its strike: a misreading.)
- An ARROW's kill is state 37: Death_Type "Death_Animate", a death that is played, not an impulse on a ragdoll. So an
  arrow does not push here, and does not choose the side.
- DR_AIAgent state at line 364: the body is solid again once the ragdoll sleeps. DR_AIAgent_DeathMarker: where it died no
  other is born for 15 to 60 seconds.

WHAT THE SERVER DID BEFORE (animals.Animal.die, footing.py, ALTA_ANIMAL_GROUND): deer and elk play their falling clip, every
other kind tips over on its RIGHT side within 0.6 s in the first pose of its ragdoll, and lies along the slope. All of them
stop dead on the spot they were hit at, a deer in full gallop too, and all fall to the same side.

WHAT THIS ADDS, OURS, with nothing new in what is sent (the same place, turn and clip of the Movement entry as before):
- It keeps the speed it had and comes to rest while it falls (the game's Death_VelocityScale 1).
- The hit pushes it: the game's own impulse above, divided by a weight. The weight is OURS: the game's ragdoll assets were
  not read, so it is the body's own trunk (animal_moves.json "shape") as a rod of half the weight of water.
  MEASURED 25 December with the server's own guns, each animal shot until it died (tests/test_carcass.py): a bear of
  tier 2 moves 4 to 10 cm (repeater 5, powder rifle 10, a whole shell of the pump shotgun 4), a bison 2 cm, a wolf
  1.1 m, a doe the most there is (1.2 m). Only a hit of half its full health or more (or the chat's /kill) gives the
  whole impulse: then a bear goes 0.32 m. Never more than MOST_PUSHED by the hit and MOST_FAR in all.
- Who hit it (`note`): the weapon is combat.last_weapon, which every shot, blow, throw and trampling sets before its hit.
  A hand weapon (fists, a tool, a spear, also a thrown one): 1.35. A shotgun is a gun with pellets (SHOTS[...].rings), also
  when one pellet alone hits. A bow: no push (above). Trampling is no hand weapon (INFERRED: the horse is none).
  A quick melee is credited to the weapon in the hand (READ DR_QuickMelee [4], combat.blow) and counts as that weapon.
  A hit WITHOUT a direction is the chat's /kill or /damage (commands.py; every real hit names one): no weapon at all, and
  it pushes away from the player (OURS; before the repair it pushed along the world's +X, wherever the player stood).
- A kind that tips over falls to the side the push goes to, no longer always to its right.
It is ONE stiff body that moves, not a ragdoll: no limb hangs, nothing rolls downhill, nothing is stopped by a wall or a
tree on the three metres it may go. Birds are not touched (birds.py drops them already), nor a kind with a falling clip of
its own, which keeps its side."""
from __future__ import annotations

import logging
import math

from . import footing, hooks
from .npc import FRAME_SECONDS
from .. import switches

log = logging.getLogger("ds.carcass")

IMPULSE = 30_000.0                   # READ script 228 action 57: the X and Y of Vec(30000, 30000, 20000)
MELEE, LIMB, HEAD = 1.35, 0.5, 0.7   # READ actions 52, 61, 63 (a limb is never told to the server's hit: not used)
KEEPS = 1.0                          # READ state 38: Death_VelocityScale: 1 (the 0.15 of action 54 never counts, see above)
STEPS = ("side", "run")              # the words of the switch beside the on words: see the docstring
DENSITY = 0.0005                     # OURS: kg in a cubic unit (cm): half of water, for the legs and the air in a rod
LIGHTEST = 2.0                       # OURS: kg; nothing is lighter, so nothing flies off
MOST_FAR = 300.0                     # OURS: units a body goes in all after its death
MOST_PUSHED = 120.0                  # OURS: units of that from the hit alone (one stiff body must not fly as a ragdoll's limb does)
LONGEST = 1.0                        # OURS: seconds; a falling clip that is longer does not carry it longer
BACK = 5                             # frames between the two places its speed is taken from (as birds.py)
TOO_FAST = 3_000.0                   # units a second: that was no run, somebody put it elsewhere
ASIDE = 0.2                          # OURS: a push straighter along the body than this does not choose the side
ORDER, NAME = 88, "carcass"          # the place in the list of combat.strike, see `joined`


def mode() -> str:
    """"" (off), "side", "run" or "all" (an on word): how much of it is asked for."""
    word = switches.text("ALTA_CARCASS_FALL").strip().lower()
    return word if word in STEPS else "all" if switches.is_on(word) else ""


def enabled() -> bool:
    return bool(mode())


class Throw:
    """Where a body is after its death: from `origin` it goes on with (vx, vy) and stands still after `seconds`."""
    __slots__ = ("origin", "frame", "vx", "vy", "seconds")

    def __init__(self, origin, frame: int, vx: float, vy: float, seconds: float) -> None:
        self.origin, self.frame, self.vx, self.vy, self.seconds = tuple(origin), frame, vx, vy, max(0.05, seconds)

    def gone(self, t: float) -> float:
        """How much of (vx, vy) * 1 s is behind it after t seconds: it slows down evenly and stands at `seconds`."""
        t = min(max(0.0, t), self.seconds)
        return t - t * t / (2.0 * self.seconds)

    def at(self, t: float) -> tuple:
        k = self.gone(t)
        return self.origin[0] + self.vx * k, self.origin[1] + self.vy * k

    @property
    def far(self) -> float:
        return math.hypot(self.vx, self.vy) * self.seconds / 2.0


def weight(mover) -> float:
    """OURS: kg. The trunk as a rod (its balls in animal_moves.json), or a ball as high as the game says the kind is."""
    size = float(getattr(mover, "size", 1.0) or 1.0)
    trunk = ((mover.gait or {}).get("shape") or {}).get("trunk") if getattr(mover, "gait", None) else None
    if trunk:
        r = sum(row[2] for row in trunk) / len(trunk)
        volume = math.pi * r * r * (abs(trunk[-1][0] - trunk[0][0]) + 4.0 * r / 3.0)
    else:
        c = getattr(mover, "creature", None) or {}
        low, high = c.get("bounds_min") or (-20.0, -20.0, 0.0), c.get("bounds_max") or (20.0, 20.0, 30.0)
        r = max(5.0, min(high[2] - max(0.0, low[2]), high[0] - low[0], high[1] - low[1]) / 2.0)
        volume = 4.0 / 3.0 * math.pi * r ** 3
    return max(LIGHTEST, volume * size ** 3 * DENSITY)


def factor(part: float, head: bool = False, pellets: int = 1, melee: bool = False) -> float:
    """READ script 228, actions 51 to 64: how much of the impulse a hit gives. `part`: its damage by the full health."""
    first = MELEE if melee else HEAD if head else 1.0
    return first * (min(1.3, max(0.0, part / 1.75)) if pellets > 1 else min(1.0, max(0.0, part * 2.0)))


def thrown(mover, frame: int, tips):
    """animals.Animal.die asks this before the body lies, while it still knows where it was going.
    -> (Throw or None, the way it tips over: `tips` itself, or the same to the other side). Never raises."""
    if not enabled():
        return None, tips
    try:
        return _thrown(mover, frame, tips)
    except Exception:  # noqa: BLE001 - a death must stay a death
        log.exception("[CARCASS] the fall could not be reckoned; it lies where it died")
        return None, tips


def _thrown(mover, frame: int, tips):
    how = mode()
    if tips is None and not (mover.gait or {}).get("fall"):
        return None, tips                                      # it does not fall at all (no ALTA_ANIMAL_GROUND): then it must not glide
    here, yaw, clip, _ = mover.at(frame)
    vx = vy = 0.0
    if how != "side":                                          # "run" and "all": it goes on as it ran
        before = mover.at(max(1, frame - BACK))[0]
        span = (frame - max(1, frame - BACK)) * FRAME_SECONDS
        vx, vy = ((here[0] - before[0]) / span, (here[1] - before[1]) / span) if span > 0 else (0.0, 0.0)
        if math.hypot(vx, vy) > TOO_FAST:
            vx = vy = 0.0
        vx, vy = vx * KEEPS, vy * KEEPS
    fall = (mover.gait or {}).get("fall") if tips is None else tips
    seconds = min(LONGEST, float((fall or {}).get("seconds") or 0.6))
    px = py = 0.0
    hit = getattr(mover, "struck", None)
    if hit is not None and abs(hit[0] - frame) <= 2:           # the hit that kills it, not an older one
        _, (dx, dy), part, head, pellets, melee = hit
        speed = min(IMPULSE * factor(part, head, pellets, melee) / weight(mover), MOST_PUSHED * 2.0 / seconds)
        px, py = dx * speed, dy * speed
    side = (px, py)                                            # the side is the push's, also where the body itself is not moved
    if how != "all":
        px = py = 0.0
    vx, vy = vx + px, vy + py
    far = math.hypot(vx, vy) * seconds / 2.0
    if far > MOST_FAR:
        vx, vy = vx * MOST_FAR / far, vy * MOST_FAR / far
    throw = Throw(here, frame, vx, vy, seconds) if far >= 1.0 else None
    if tips and tips.get("tip") and (side[0] or side[1]):      # the side: where the push goes, as seen from the body
        a = math.radians(yaw)
        right = (-side[0] * math.sin(a) + side[1] * math.cos(a)) / math.hypot(*side)      # footing.stand: its right is (-sin, cos)
        if right < -ASIDE:                                     # footing.lie tips to the right for a tip above 0
            tips = {**tips, "tip": -abs(tips["tip"]), "lift": -abs(tips.get("lift", 0.0))}
    log.info("[CARCASS] it goes on %.0f units in %.2f s%s", throw.far if throw else 0.0, seconds,
             ", and falls on its left side" if tips and tips.get("tip", 0.0) < 0 else "")
    return throw, tips


def place(mover, frame: int, lies) -> tuple:
    """animals.Animal.at asks this for a dead one: where it is at this frame. `lies`: where it died (or was put since)."""
    throw = getattr(mover, "thrown", None)
    if throw is None or tuple(lies[:2]) != throw.origin[:2]:     # no throw, or somebody put the dead one elsewhere
        return lies
    x, y = throw.at((frame - throw.frame) * FRAME_SECONDS)
    try:
        z = footing.level(mover, x, y) if footing.enabled() else mover.ground(x, y)
    except Exception:  # noqa: BLE001 - no ground there: it stays as high as it was
        z = lies[2]
    return x, y, z


def source(combat, thing, direction, pellets: int = 1) -> tuple:
    """Who gives this hit: (its direction or None, a hand weapon?, a shotgun?, an arrow?). See the docstring."""
    from .combat import BLOWS, RUSHES, SHOTS
    from .weapons import FITS
    if direction is None:                                        # the chat's /kill and /damage name none: no weapon at all,
        player = getattr(combat.world, "player", None)           # and it is pushed away from the player (OURS)
        if player is None:
            return None, False, False, False
        return (thing.place[0] - player.position[0], thing.place[1] - player.position[1], 0.0), False, False, False
    if (getattr(combat, "kill_facts", None) or {}).get("damage_type") == "Trample":       # trampling.py sets it for its hit
        return direction, False, False, False
    weapon = getattr(combat, "last_weapon", None)
    if weapon is None:                                           # nothing was fired, swung or thrown yet in this game
        return direction, False, pellets > 1, False
    shot = SHOTS.get(weapon)
    if shot is not None:
        return direction, False, bool(shot.rings), any(str(kind).startswith("arrows") for kind in FITS.get(weapon, ()))
    return direction, weapon == "" or weapon in BLOWS or weapon in RUSHES, pellets > 1, False


def note(combat, number, damage, head=False, direction=None, pellets=1, *more, **named) -> None:
    """Before every hit (combat.strike): what hits this animal, from where and how hard. Never raises.
    `direction` None: the caller named none (combat.strike's own default is the world's +X, which is no direction of a hit)."""
    try:
        thing = combat.world.things.get(number)
        mover = getattr(getattr(thing, "entity", None), "animal", None)
        if mover is None or mover.dead:
            return
        full = combat.full_health(thing)
        mover.struck = None                                      # the newest hit counts, and this one may give no push
        if full <= 0 or damage <= 0:
            return
        direction, melee, shotgun, arrow = source(combat, thing, direction, int(pellets))
        if direction is None or arrow:                           # an arrow: READ state 37, a played death, no impulse
            return
        flat = math.hypot(direction[0], direction[1])
        if flat < 1e-6:
            return                                               # straight down or up: no push to a side
        mover.struck = (combat._next_frame(), (direction[0] / flat, direction[1] / flat), damage / full, bool(head),
                        max(2, int(pellets)) if shotgun else 1, melee)
    except Exception:  # noqa: BLE001 - a hit must stay a hit
        log.exception("[CARCASS] a hit could not be noted")


def joined(server) -> bool:
    """At every join: hears of the hits. -> whether it listens. Without the switch nothing is hung up."""
    combat = getattr(server, "combat", None)
    if not enabled() or combat is None:
        return False
    hits = hooks.on(combat, "strike")
    if not hits.has(NAME):                                       # a kept world: the fight lives on, and so does this
        # 88: behind the meal (10), the worn stats (20) and the own animal (30), which may change the damage or take
        # the hit away: this must see what really arrives, right before the hit itself. It changes nothing.
        def heard(*a, **k) -> None:
            try:
                note(combat, *a, **k)
            except Exception:  # noqa: BLE001 - a hit another part has given other words must stay a hit
                log.exception("[CARCASS] a hit could not be noted")
        hits.add(heard, order=ORDER, name=NAME, kind="before")
        log.info("[CARCASS] on: a dead animal goes down the way it was going and the way it was hit")
    return True
