"""The swing of an axe or a pickaxe by the game's own times (swarm 12, 24 December 2026). Off unless set.

  ALTA_SWING=1         the two swings of the game and their times; the hit lands in the game's moment of each
  ALTA_SWING_CHOP=1    at a tree, a log or a rock the arms show the chop ("AttackHit") at the game's pace (needs ALTA_SWING)
  ALTA_SWING_CHOP=vertical  the same, and the axe at a lying log, a stump or a tree that lay from the start comes from above ("Vertical")
  ALTA_SWING_CHOP=vertical,ring  and at a tree that stands the way is "HorizontalChopRegion" (see THE RING). NEVER SENT
  ALTA_SWING_SPRINT=1  a click at a sprint is the tool's attack out of a sprint (needs ALTA_SWING)
  ALTA_SWING_SECOND=windup | idle  the second swing is drawn too (needs ALTA_SWING; swarm 13, see THE SECOND SWING)
  ALTA_SWING_FREEZE=1  a swing that hits somebody stays 0.1 s longer (needs ALTA_SWING; see THE STOP)
  ALTA_SWING_VOICE=1   the player's own grunt with each swing (needs ALTA_SWING and ALTA_SOUNDS)
  ALTA_SWING_SPEED=1   the arms swing an axe or a pickaxe at full speed (see THE SPEED). SENT in one hidden run: the swing is drawn, its look not judged

WHAT THE SERVER DID (weapons.py, combat.py): every click was "AttackWindup" 10/30 s, then "Attack" 13/30 s, the way of the
swing AttackHorizR and AttackHorizL by turns, the hit from 13/30 s for 6/30 s, the next swing after 23/30 s.

WHAT THE GAME DOES (READ: DR_Component_AttackType_Tool_Axe, _Tool_Pick, DR_Lib_PlayerWeapons procedure MeleeSwing, and the
MeleeData and SprintMeleeData of the tools' recipes in all_DCR.txt):
  first swing   "AttackWindup" 10/30 s (the axe 0.034 s more: it looks for a tree first), then "Attack" 16/30 s with
                AttackHorizR. It can hit from 3/30 s into the attack, for 6/30 s; the last 7/30 s are the recovery.
  second swing  only when the fire button is down at some moment of that recovery (CanContinueSwing). No wind-up word:
                "Attack" for 25/30 s with AttackHorizL, the hit from 15/30 s for 3/30 s, again 7/30 s of recovery; a
                button that is down in it brings the first swing again. So a held button gives R, L, R, L.
                The pickaxe's is 1/30 s shorter and hits from 14/30 s: its script writes the 1/30 s of delay into the
                record (MeleeData.DamageVolumeDelay, [92]) but hands MeleeSwing its own variable, which is 0 there.
  a button that only stays down begins nothing by itself (AutomaticFire is set by no recipe): after a swing that was
                not continued the next one needs a new press. A press before the recovery is lost.
  at a tree     (axe) the wind-up 10/30 s; the tree is looked for as it ends, and the moment it is found the word is
                "AttackHit" ([157], [161], [54]-[56]) until 39/30 s after the click, with the way "Horizontal" at a tree
                that stands and "Vertical" at a lying log, a stump or a tree that lay from the start ([158]-[163]). The
                tree is hurt 2/30 s after the hit word ([58]): 0.4 s after the click. (The 0.05 s of [46] belong to the
                sound of the chop.) A button that is down after that queues the next chop at once, else 19/30 s of
                recovery follow in which no swing begins. The wind-up of a queued chop has the way "Vertical" when the
                chop before it came from above ([134]), else AttackHorizR.
  at a rock     (pickaxe) the wind-up, then "AttackHit" until 31/30 s after the click, the way still AttackHorizR (its
                script never changes it: AttackRightAnims is ["AttackHorizR"], [105], [144]); the rock is hurt the
                moment the pick meets it ([208]-[209], [162], [57]: as the wind-up ends); a button down from 7/30 s
                into it queues the next, else 18/30 s of recovery. Its dust comes 0.15 s after the pick meets the rock.
  at a sprint   "AttackWindup" 0.4 s, then "Attack" 0.366667 s, the way "SprintAttack"; it can hit from 0.4 s for
                0.366667 s, 30 degrees to each side as the plain swing (SearchHalfAngleInDegrees of every axe's and
                pickaxe's SprintMeleeData), with 1.2 times the damage (60 for 50, 90 for 75 ...). The recipes name
                0.1 s of delay before the hit too, but the tools' scripts hand MeleeSwing their own variable instead
                (Tool_Axe [7], Tool_Pick [9]: DamageVolumeDelay, 0 outside the plain swing). The spear's script does
                hand on the recipe's 0.1 s (DR_Component_AttackType_Melee); the spear is not swung here.
  sounds        the wind-up sound with every wind-up (the pickaxe has none at a sprint); the swish R2L when the first
                attack begins, L2R 0.3 s into the second; the grunt AAE_VO_Player_AttackLight with the first,
                _AttackMedium 0.3 s into the second; at a sprint the axe's _AttackHeavy at the click ([111]) and the
                pickaxe's _AttackMedium with the attack, 0.4 s after it ([120]).

THE SECOND SWING (25 December 2026). SEEN (runs 034307, 034939): it hit and was not drawn. The cause: the word stays "Attack"
from the first swing into the second, and the body starts a clip only when the word for the hand changes. READ, what the
game does there: AnimAttack is a stack variable of the swing's state; "Continue Action" leaves that state and a raycast
state comes before it is set again, so AnimHandStateOverride is empty for a moment and the word falls to "Idle".
  =windup  the second swing begins with "AttackWindup" and turns to "Attack" 3/30 s before it can hit, both from the left.
           Words, order and that time are SEEN drawn (run 035359, as the server swung before this file). The game itself
           has no wind-up from the left: the look is OURS, the times of the blow stay the game's.
  =idle    the first swing's "Attack" ends 3/30 s early in "Idle", as the game's word falls. "Attack" then "Idle" after 13/30 s
           is SEEN; "Idle" for 3/30 s and then "Attack" with no wind-up was NEVER SENT: a hidden run first.

THE SPEED (27 December 2026, the owner's note 38: "swing kinda laggy on axe and pickaxe"). The arms' graph of both tools
(AGV_Melee2H_Player_Default_M and _F, READ) plays all its "Attack" clips at the speed clamp(MeleeAttackSpeedScale, 0.01, 1). The player's
graph (AGV_Player_1P) hands its own number down, and that begins at 0. READ who sets it: the weapon's part on the player,
DR_PlayerWeapon_Simple RootScript_Proxy3 (script 120) state [11], 1 as long as nobody slows the arms; the server never sent that part.
So the arms go a little way into the sweep and as good as stand there for the rest of the "Attack". MEASURED in the pictures of run 034939
(emulator_out/swarm12/verify3/r2_a.png): from 0.66 to 0.94 s after the click they do not move, before it they do. MEASURED again in run
respond-20261228-043923: they stand between pictures 2 and 3 of the game's clip Attack_R2L_Swing (0.08 to 0.09 s into it) and creep on. From
axe-00.6 to axe-01.0 (0.3 s) the right hand goes 14 points to the left and 8 down, the left one 26 and 14; the clip at a hundredth of its speed gives
12 and 7, 26 and 17. So the speed they have is the 0.01 of that clamp, as with a number that is 0. NOT KNOWN: why they get those first 0.08 s
at a faster pace and do not stand in the clip's first picture (there the hands are not in the view yet). The wind-up, the chop at a tree
or a rock and the recovery are not under that speed. No other weapon's arms ask for it (READ: the inputs of all 93 graphs under
1P; the fists' clips are in AGV_Player_1P itself, not under it either). The same tools' graph for the view from outside (AGV_Melee2H_3P_Biped)
has the same clamp; whether this part reaches that one too is UNKNOWN.
With the switch the part stands on the body while such a tool is in the hand, with only that state and the two it hangs under on (SPEED_PARTS),
as gun_arms.py does for the guns.
It repairs the second swing too: the graph itself goes over to the clip from the left when the way changes, and that clip's first picture
is empty hands, which is what was taken for "not drawn" above. Its clip (0.8 s) has the preparation in it, so the extra wind-up of
ALTA_SWING_SECOND would show the blow 0.4 s too late: with ALTA_SWING_SPEED=1 that switch does nothing and the word stays "Attack", as in the game.
SENT 28 December 2026: hidden run respond-20261228-043751 with the switch, -043923 without. The note of that day, "with it the arms and the
tool are GONE during every swing", was read from pictures 0.3 s apart and is not what they show (swarm 18, finding 67):
- MEASURED, the pictures of -043751: with the part on the body the arms and the tool ARE drawn inside the swings. Both hands and the handle
  in the sweep from the right (axe-00.6, axe-02.3, berg-02.3), the left forearm of the wind-up across the picture (axe-02.1, held-02.3), a
  forearm coming up at the left for the swing from the left (axe-01.2, berg-01.5, held-02.9), the pickaxe coming back after "Idle"
  (one-00.9). The game stayed open, its log names no fault, no message was lost. Both parts went out (120 and, for Berg's pick, 2798).
- MEASURED, the game's own clips (skeleton ASK_Male_1P, 30 pictures a second; the joints of both hands and of the tool against the view,
  which was taken from the picture of the idle pose, so rough at its edges): they are out of the view most of the time.
    Attack_WindUp               hands and tool are gone to the right shoulder after 7/30 s; the left forearm stays, across the picture
    Attack_R2L_Swing (14/30 s)  in the view in pictures 1 to 4 only (0.03 to 0.13 s); it ends with the hands under the view, and so they
                                stay to the end of the "Attack" (16/30 s)
    Attack_L2R_Swing (25/30 s)  begins under the view; the right arm comes up at the left from picture 7, hands and tool cross in
                                pictures 11 to 14 (0.37 to 0.47 s), then out to the right until its end
    .._R2L_Swing_Recovery       ("Idle" after a swing) brings the tool up from below; in its place again after 0.4 to 0.5 s
  So of a held button's two swings (1.7 s with the wind-up) hands or tool are in the view for about a third of the time, and of pictures
  0.3 s apart most are empty. Without the switch the arms stop inside the sweep, in the view (-043923, see above): that is why they "were
  there" without it.
- The form is the script's own and has no second reading: the part's other numbers are 0 in the game too (READ: the root hands it
  AttackDuration = Number() and so on, [28]), and the arms' graph (AGV_Melee2H_Player_Default_M, its 16 inputs) has none named AttackDuration.
- INFERRED, not seen: that the real game looks like this. Clips, words, times and the speed 1 are the game's own; no film of the real game
  with these tools is here. NOT PROVEN picture by picture either: a picture's file is 0.1 to 0.3 s behind what it shows (axe-01.5 is empty
  0.1 s beside the crossing from the left). Many filmed swings in a hidden run, or the owner's eye, settle it.

EVERY WORD SENT HERE is in the game's dictionary (MEASURED, data/Alta.adic): AttackWindup 197, Attack 922, AttackHit 235,
AttackHorizR 866, AttackHorizL 1443, Horizontal 2664, Vertical 1987, SprintAttack 3610. The server sent AttackWindup,
Attack, the two ways and (for the spear) SprintAttack before. "AttackHit" and "Horizontal" were never sent:
ALTA_SWING_CHOP=1 is their switch. "Vertical" was never sent either: only ALTA_SWING_CHOP=vertical sends it.

OURS / INFERRED, said plainly:
- Whether a tree or a rock is in front is asked at the click (the game asks when the wind-up ends), with the same look the
  gathering lands its blow with; a person in reach comes first, as in combat.py (in the game a chop has no hit on people).
  So a chop is shown and works nothing when the wood went, or the player turned away, in the 0.4 s between.
  The words "wood" and "late" of ALTA_SWING_WHOLE (whole_swing.py) repair both.
- With ALTA_SWING_CHOP=1 the axe's chop is "Horizontal" at a log and a stump too, where the game's comes from above.
  With =vertical it is "Vertical" there. So it is at a felled trunk that still lies whole (26 December 2026). READ DR_HarvestableTree
  [87], [88], DR_HarvestableTree_Felled [86]: it is made with ITF_ILog, never with ITF_IHarvestableTree, which the looks [43] and
  [47] ask for; only the third, [49], finds it, and what that one finds is chopped from above ([50], [158]).
- The axe's attack out of a sprint goes on into a first swing when the button is down as it ends (READ: its script asks
  that in the recovery, which is 0 s long; UNKNOWN whether the game ever sees it). The pickaxe's does not.
THE RING. READ Tool_Axe [164], [55]: a chop whose height lies between ChopRegionMinZ and MaxZ of the tree's mesh has the way
"HorizontalChopRegion" (number 2773) from the first moment of the hit; it does the whole damage, sounds AAE_Imp_Axe_Tree_Chop and throws
NS_Impact_WoodSplinter_Axe ([170], [152], [188]). Beside the ring: "Horizontal", half the damage, .._Chop_Weak and no chips. The two
heights are in the crowns' files (ACM_), which nobody has read, so the ring CANNOT be known here. But this server gives every chop the
ring's damage, sound and chips. The word "ring" gives it the ring's way too (INFERRED: the one that fits the rest). NOT SEEN.
THE STOP. READ Tool_Axe [27]-[29], [116]-[117], Tool_Pick [26]-[28], [124]-[125]: when the swing meets somebody (HitTarget of MeleeSwing;
a tree or a rock is met by another way and has none) the arms go on at .02 of their speed for .1 s. That number travels in scripts 116
and 120 and from there to the picture (MeleeAttackSpeedScale); this server sends no such number, so the arms are not slowed.
ALTA_SWING_FREEZE=1 does what is left (OURS): the word "Attack" stays .1 s longer, once in a swing, and so the next swing comes .1 s
later. In the game the swing's own times do not change. Whether one sees anything of it is UNKNOWN.
NOT DONE, and why: half walking speed and no sprint while swinging are the game's own movement.

Nothing here is saved: a swing does not outlive a join. Each function below is called from one line in weapons.py,
combat.py, gathering.py, sound.py or melee_sound.py and gives back what was there while ALTA_SWING is off."""
from __future__ import annotations

import logging
from dataclasses import dataclass, replace

from .. import switches

log = logging.getLogger("ds.combat")

FIRE = 0                                                  # body_anim.FIRE
TOOLS = ("Axe", "Pickaxe")                                # weapons.SWINGS: the hand words of the tools
WINDUP = 10 / 30                                          # READ Tool_Axe [136], Tool_Pick [143]: WindupDuration
LOOKS = {"Axe": 0.034, "Pickaxe": 0.0}                    # READ Tool_Axe [52]: no tree, and 0.034 s later it is a plain swing
FIRST = (0.0, 3 / 30, 6 / 30, 7 / 30)                     # READ Tool_Axe [69]-[72]: intro, delay, the hit lasts, recovery
# READ Tool_Axe [80]-[83]: the variable DamageVolumeDelay = 1/30. Tool_Pick [89]-[92] sets MeleeData.DamageVolumeDelay, which
# MeleeSwing does not read ([6] waits for its own input), and hands on the variable: 0 in its second swing.
SECOND = {"Axe": (14 / 30, 1 / 30, 3 / 30, 7 / 30), "Pickaxe": (14 / 30, 0.0, 3 / 30, 7 / 30)}
# READ SprintMeleeData of every axe and pickaxe: IntroDuration 0.4, SwingDuration 0.366667, no recovery. The delay is 0:
# Tool_Axe [7] and Tool_Pick [9] hand MeleeSwing their variable DamageVolumeDelay, not the recipe's 0.1.
SPRINT = (0.4, 0.0, 0.366667)
SPRINT_MORE, SPRINT_HALF = 1.2, 30.0                      # READ: 60 for 50, 90 for 75, 120, 240; SearchHalfAngleInDegrees 30 in each
SPRINT_ASKS = {"Axe": 1 / 30, "Pickaxe": 0.0}             # OURS: see the top
# (the hit word after the wind-up, the work lands after the wind-up, the swing's main part, the recovery when not queued,
#  a button down from here into the main part queues the next)
CHOPS = {"Axe": (0.0, 2 / 30, 29 / 30, 19 / 30, 2 / 30),                      # READ Tool_Axe [157]+[161]+[54], [58], [41], [75], [66]
         "Pickaxe": (0.0, 0.0, 21 / 30, 18 / 30, 7 / 30)}                     # READ Tool_Pick [42], [208]-[209], [39], [84], [40]
# The way of the chop's hit. READ Tool_Axe [163]: "Horizontal" at a tree that stands. Tool_Pick sets none: AttackHorizR stays.
CHOP_WAYS = {"Axe": "Horizontal", "Pickaxe": "AttackHorizR"}
FROM_ABOVE = ("log", "stump", "lying", "trunk")           # READ Tool_Axe [158]-[160]: ILog, IsStump, isPreFelled -> "Vertical"
RING = "HorizontalChopRegion"                             # READ Tool_Axe [55]
SECOND_SOUND = 0.3                                        # READ Tool_Axe [84], Tool_Pick [93]
SHOWN_BEFORE = 3 / 30                                     # SEEN (035359): "Attack" from the left so long before its hit; the first swing's too
FALLS_IDLE = 3 / 30                                       # OURS: so long "Idle" stands between the two swings (a message each 1/30 s)
SLACK = 0.25                                              # OURS: a swing asked for begins within this of the last one's end
STOPS = 0.1                                               # READ Tool_Axe [28], Tool_Pick [27]
JUST = 0.05                                               # OURS: "the swing that began now" for the calls of the same click
_A = "AAE_Wpn_Axe_"
# ALTA_SWING_SPEED. READ: the weapon's root script -> (its part on the player, that part's branch bits and members as recorded in the game,
# the bits that are on, the member that names the weapon). Both parts are built alike, and the same three states are on in both:
#   116 DR_PlayerWeapon_Simple, its part 120:      [36] bit 4,  [0] bit 5,  [11] bit 12
#   2806 DR_PlayerWeapon_Throwable, its part 2798: [62] bit 20, [0] bit 21, [16] bit 29   (Berg's Mighty Pick)
# The first ties the part to its weapon (ProxyImplementInState: it takes src, LinkUsageMask=1); the second, "this is the weapon in the
# hand" (ActiveWeapon == src), hangs under it; the third, under the second, hands the arms MeleeAttackSpeedScale. The first has no
# condition of its own and all that comes from the weapon hangs under it, so INFERRED it is on as long as the part is there at all:
# it is on here for both. (Until 28 December 2026 bit 20 was left off for 2798, for no reason of the script's.)
# What the game has been given of this kind so far: gun_arms.py and bow.py send the like-built part 97 of the guns and the bow WITH its
# tying bit (28), and the owner SAW the bow's arms load and shoot (note 45 of 27 December). gun_arms.py sends this very part 2798 for a
# raised spear WITHOUT bit 20 (SPEAR_ON): the game stayed open and the spear came up (SEEN, run 20261224-021017), but the arms get the
# aim from script 9 too, so that run does not tell whether [16] works with [62] off. NOT KNOWN which of the two the game needs. The
# arms' speed has no second way, so the script's own form is taken. SENT 28 December 2026, both parts, each with its tying bit (run
# respond-20261228-043751: an axe, a pickaxe, Berg's Mighty Pick): the game stayed open and the arms swung through with each (see THE SPEED).
# So part 2798 goes out in two forms, for two weapons, never both at once: a raised spear (gun_arms.py: instance 1902, bits 21, 29,
# 30) and Berg's Mighty Pick in the hand (here: instance 1909, bits 20, 21, 29). The pick is never raised: gun_arms.py raises only
# what has the hand word Spear (weapons.raises), the pick's is Pickaxe, and a spear is no tool here (TOOLS).
SPEED_PARTS = {116: (120, (27, 7), 1 << 4 | 1 << 5 | 1 << 12, 5), 2806: (2798, (47, 8), 1 << 20 | 1 << 21 | 1 << 29, 5)}
# OURS, the part's instance number on the body. Until swarm 18 it was 1908, which is the fishing rod's part's too (fishing_cast.py): never
# both in one message, a rod is no tool, but two things had one place. saddle.py has 1907, the party 1910 and 1911.
SPEED_INSTANCE = 1909
# The grunt without a number in the game's dictionary (MEASURED: AAE_VO_Player_AttackLight has 7963, _AttackHeavy 5369):
# announced by this one, as sound.py announces its own (sound.MORE), only with ALTA_SWING_VOICE and only while one of
# its helpers names the sound.
VOICES = {"AAE_VO_Player_AttackMedium": 21000}


def on() -> bool:
    return switches.on("ALTA_SWING")


def chop_on() -> bool:
    return on() and (switches.on("ALTA_SWING_CHOP") or bool(_chop_words()))


def _chop_words() -> frozenset:
    return frozenset(w.strip() for w in switches.text("ALTA_SWING_CHOP").lower().split(",")) & {"vertical", "ring"}


def from_above_on() -> bool:
    """ALTA_SWING_CHOP=vertical: the chop, and "Vertical" where the game's axe comes from above."""
    return "vertical" in _chop_words()


def sprint_on() -> bool:
    return on() and switches.on("ALTA_SWING_SPRINT")


def second_as() -> str:
    """ALTA_SWING_SECOND: "windup", "idle", or "" for the second swing as it was (hits, not drawn). Not beside ALTA_SWING_SPEED,
    which has it drawn by the game's own word."""
    said = switches.text("ALTA_SWING_SECOND").strip().lower() if on() and not speed_on() else ""
    return said if said in ("windup", "idle") else ""


def freeze_on() -> bool:
    return on() and switches.on("ALTA_SWING_FREEZE")


def speed_on() -> bool:
    return switches.on("ALTA_SWING_SPEED")


def voice_on() -> bool:
    return on() and switches.on("ALTA_SWING_VOICE")


@dataclass
class Plan:
    """One swing, by the clock of the weapons (weapons.WeaponAnimation.clock)."""
    kind: str                # "first", "second", "sprint", "chop"
    tool: str                # "Axe" or "Pickaxe"
    at: float                # when it began
    windup: float            # seconds of "AttackWindup"
    attack: float            # seconds of the attack word after it
    opens: float             # from `at`: it can hit somebody from here
    lasts: float             # for so long
    asks: float              # from `at`: a button that is down from here on asks for the next swing
    way: str                 # MeleeSwingDirection
    word: str = "Attack"     # the hand word of the attack part
    lands: float = 0.0       # from `at`: the tree or the rock is worked
    rest: float = 0.0        # seconds after the end in which no swing begins, unless the next was asked for
    slot: int = 0
    draws: int = 0
    asked: bool = False
    over: bool = False
    stopped: bool = False    # ALTA_SWING_FREEZE: it has met somebody
    winds: str = "AttackHorizR"   # the way during the wind-up of a first swing or a chop
    busy: bool = False       # whole_swing.py: somebody was in reach at the click
    looked: bool = False     # whole_swing.py: the look at the end of the wind-up is done
    dropped: bool = False    # whole_swing.py: another plan took its place in the middle

    @property
    def end(self) -> float:
        return self.at + self.windup + self.attack


def _made(kind: str, tool: str, at: float) -> Plan:
    if kind == "sprint":
        intro, delay, lasts = SPRINT
        return Plan(kind, tool, at, intro, delay + lasts, intro + delay, lasts, intro + delay + lasts - SPRINT_ASKS[tool],
                    "SprintAttack", lands=intro + delay)
    if kind == "second":
        intro, delay, lasts, recovery = SECOND[tool]
        winds = intro + delay - SHOWN_BEFORE if second_as() == "windup" else 0.0
        return Plan(kind, tool, at, winds, intro + delay + lasts + recovery - winds, intro + delay, lasts, intro + delay + lasts,
                    "AttackHorizL", lands=intro + delay)
    windup = WINDUP + LOOKS[tool]
    if kind == "chop":
        word_at, lands, main, rest, asks = CHOPS[tool]
        return Plan(kind, tool, at, WINDUP + word_at, main - word_at, WINDUP + lands, 0.0, WINDUP + asks, CHOP_WAYS[tool],
                    "AttackHit", WINDUP + lands, rest)
    intro, delay, lasts, recovery = FIRST
    return Plan("first", tool, at, windup, intro + delay + lasts + recovery, windup + intro + delay, lasts,
                windup + intro + delay + lasts, "AttackHorizR", lands=windup + intro + delay)


def _kept(anim):
    return getattr(anim, "swing_plan", None) if anim is not None else None


def _or(back):
    """A fault in here must stop no swing, no frame and no sound: it is written in the log, and `back(the same arguments)`
    is given instead: what the caller had before this file (OURS)."""
    def wrap(fn):
        def safely(*args, **named):
            try:
                return fn(*args, **named)
            except Exception:  # noqa: BLE001 - then as it was before
                log.exception("[SWING] %s failed: here it is as without ALTA_SWING", fn.__name__)
                return back(*args, **named)
        safely.__name__, safely.__doc__ = fn.__name__, fn.__doc__
        return safely
    return wrap


def way_at(tool: str, wood: str) -> str:
    """The way of a chop at this ("tree", "log" ...): READ Tool_Axe [55], [158]-[163]; the pickaxe's never changes."""
    if tool == "Axe" and from_above_on() and wood in FROM_ABOVE:
        return "Vertical"
    return RING if tool == "Axe" and "ring" in _chop_words() and wood == "tree" else CHOP_WAYS[tool]


def _none(anim, *_more) -> None:
    """After a fault in the middle: no swing of this file is under way."""
    try:
        anim.swing_plan = None
    except Exception:  # noqa: BLE001
        pass


def plan(anim):
    """The swing that is shown now, or None: the switch is off, or another weapon came since."""
    p = _kept(anim)
    return p if p is not None and p.at == getattr(anim, "_swing_at", None) and on() else None


def _goes_on(anim, prev, now: float) -> bool:
    return bool(prev is not None and prev.asked and prev.slot == anim.slot and prev.draws == anim.draws
                and -1e-6 <= now - prev.end <= SLACK)


# -- weapons.py -----------------------------------------------------------------------------------------------------------
@_or(lambda anim, w, now: False)
def refuses(anim, w, now: float) -> bool:
    """weapons._attack, before a swing with a tool begins. True: the button only stayed down and the last swing did not ask
    for another (READ: AutomaticFire is never set, so the game begins a swing at a press or as a continued one)."""
    if not on() or w.word not in TOOLS:
        return False
    return FIRE in getattr(anim, "_held", ()) and not _goes_on(anim, _kept(anim), now)


@_or(_none)
def begins(anim, w, now: float):
    """weapons._attack, when a swing with a tool has begun: which of the game's swings it is, and until when it lasts."""
    prev, anim.swing_plan = _kept(anim), None
    if not on() or w.word not in TOOLS:
        return None
    key = anim.slots.get(anim.slot, "")
    more = _goes_on(anim, prev, now)
    wood = ""
    if not more and sprint_on() and anim.sprinting:
        kind = "sprint"
    elif chop_on() and (wood := _stands(anim, key)):
        kind = "chop"                                     # READ Tool_Axe [78], [207]: with a tree in front the second is a chop too
    else:
        kind = "second" if more and prev.kind == "first" else "first"
    from . import whole_swing
    p = whole_swing.struck(anim, _made(kind, w.word, now))      # ALTA_SWING_WHOLE=world: the pickaxe strikes what it cannot work on
    if from_above_on() and w.word == "Axe" and kind in ("chop", "first"):
        if more and prev.kind == "chop" and prev.way == "Vertical":
            p.winds = "Vertical"                          # READ Tool_Axe [134]: Overhead is still set from the chop before
    if kind == "chop":
        p.way = way_at(w.word, wood)
    whole_swing.begun(anim, p, key)                       # ALTA_SWING_WHOLE=late: is somebody in reach now
    anim.swing_plan = p
    p.slot, p.draws = anim.slot, anim.draws
    anim._attack_until = p.end + p.rest
    log.info("[SWING] %s: the %s swing, %.3f s; it can hit from %.3f s for %.3f s", key, p.kind, p.end - p.at, p.opens, p.lasts)
    return p


@_or(_none)
def advance(anim, now: float) -> None:
    """weapons._advance, every frame and with every input: notes the button that asks for the next swing, and begins that one
    when this one is over, also when the button is up again by then (READ MeleeSwing [15], [28]: ContinuedSwing stays)."""
    p = _kept(anim)
    if p is None or p.over:
        return
    if p.at != anim._swing_at or not on():                # another weapon, or it went away
        p.over = True
        return
    from . import whole_swing
    p = whole_swing.late(anim, p, now)                    # ALTA_SWING_WHOLE=late: what the blade meets as the wind-up ends
    if FIRE in anim._held and now >= p.at + p.asks and p.asks < p.end - p.at - 1e-9:
        p.asked = True
    if now >= p.end:
        p.over = True
        if p.asked and anim.fallen is None and anim.work is None and not getattr(anim, "swing_in_window", False):
            anim._attack(now)                             # OURS: nor with a window open, as no press begins one there


@_or(lambda anim, said: said)
def word(anim, said: str) -> str:
    """weapons._hand_state: "AttackHit" in the place of "Attack" while the tool is in the wood or the rock."""
    p = plan(anim)
    if p is None or said != "Attack":
        return said
    if p.kind == "first" and anim.clock() >= p.end - FALLS_IDLE and second_as() == "idle":
        return "Idle"                                     # the word falls between the swings, so the second one's is a new one
    return p.word


@_or(lambda anim, before: before)
def way(anim, before: str) -> str:
    """weapons.more_values: the way of the swing (MeleeSwingDirection)."""
    p = _kept(anim)
    if p is None or not on() or p.slot != anim.slot or p.draws != anim.draws:
        return before
    if p.kind == "sprint" and anim.clock() >= p.end:      # READ Tool_Axe [214]: back to AttackHorizR when it is over
        return "AttackHorizR"
    if p.kind in ("chop", "first") and anim.clock() < p.at + p.windup:
        return p.winds                                    # READ Tool_Axe [134], [55]: the wind-up's own way; "Horizontal" with the hit
    return p.way


@_or(lambda anim, before: before)
def clip(anim, before: int) -> int:
    """weapons.pose: which of weapons.TOOL_CLIPS the body seen from outside swings with: 0 from the right, 1 from the left."""
    p = plan(anim)
    return before if p is None else 1 if p.way == "AttackHorizL" else 0


def with_speed(server, instances: list, body: int) -> list:
    """HOOK ds/server.py wire_instances, after gun_arms and recoil: the part of the axe or the pickaxe in the hand that lets the arms
    swing (ALTA_SWING_SPEED, see THE SPEED). The same list when off or with anything else in the hand. Never raises."""
    anim = getattr(server, "body_anim", None)
    if not speed_on() or anim is None or not hasattr(anim, "slots"):
        return instances
    try:
        return _with_speed(anim, instances, body)
    except Exception:  # noqa: BLE001 - the body comes first
        log.exception("[SWING] the arms' speed is left out")
        return instances


def _with_speed(anim, instances: list, body: int) -> list:
    from .inventory import EntityRef
    from .weapons import asset_script, recorded
    w = anim.held
    if w is None or w.word not in TOOLS or anim.fallen or not anim.items:
        return instances
    weapon, known = anim.entity.get(anim.slot), SPEED_PARTS.get(asset_script(w.recipe))
    if not weapon or known is None:
        return instances
    part, form, bits, names = known
    shape = recorded(part)
    if shape is None or (shape.get("branch_bits"), shape.get("var_members")) != form:
        return instances                                  # a script sent in the wrong shape closes the game
    if any(net == part or i == SPEED_INSTANCE for i, net, _s in instances):     # the part is there already, or something stands in its
        return instances                                  # place: never twice. gun_arms.py sends 2798 for a raised spear only, so with a
                                                          # tool in the hand this cannot be as the code stands
    source = weapon, 1
    row = SPEED_INSTANCE, part, dict(shape, link=(body, source, source), branch_value=bits, var_values={names: EntityRef(weapon)})
    return sorted([*instances, row], key=lambda one: one[0])


# -- combat.py, sound.py, melee_sound.py -----------------------------------------------------------------------------------
@_or(lambda combat, how, b, rush: (b, rush))
def blow(combat, how: str, b, rush: bool):
    """combat.blow: (the blow with the times of the swing that began now, is it the attack out of a sprint). It also leaves
    word for sound.swing and melee_sound.swings, which combat.blow calls next, that this swing has sounds of its own."""
    anim = getattr(combat, "anim", None)
    p = plan(anim)
    if p is None or b is None or abs(anim.clock() - p.at) > JUST:
        return b, rush
    combat.world.swing_now = [combat.world.clock, how, p, combat, {"sound", "swish"}]
    if p.kind == "sprint":
        return replace(b, damage=b.damage * SPRINT_MORE, half=SPRINT_HALF, opens=p.opens, lasts=p.lasts), True
    return replace(b, opens=p.opens, lasts=p.lasts), False


@_or(_none)
def met(anim) -> None:
    """combat.blow, somebody was hit: the swing that goes on now stays STOPS longer (ALTA_SWING_FREEZE)."""
    p = plan(anim)
    if p is None or p.stopped or p.over or not freeze_on() or p.at != anim._swing_at or anim.clock() >= p.end:
        return
    p.stopped = True
    p.attack += STOPS
    anim._attack_until += STOPS


def _now(world, how: str, who: str):
    """(the plan, the combat) of the swing combat.blow is telling right now, once for each of the two who ask; else None."""
    got = getattr(world, "swing_now", None)
    if not got or got[0] != world.clock or got[1] != how or who not in got[4] or not on():
        return None
    got[4].discard(who)
    return got[2], got[3]


def _swish(p: Plan) -> tuple:
    """(the swish, seconds after the click): R2L when the first attack begins, L2R 0.3 s into the second, none in a chop."""
    return ("", 0.0) if p.kind == "chop" else (_A + "Swing_L2R", SECOND_SOUND) if p.kind == "second" else (_A + "Swing_R2L", p.windup)


@_or(lambda world, how: False)
def sounds(world, how: str) -> bool:
    """sound.swing (ALTA_SOUNDS is on). True: the wind-up, the swish and the grunt of this swing were told here."""
    got = _now(world, how, "sound")
    if got is None:
        return False
    p = got[0]
    from . import melee_sound, sound
    if p.kind != "second" and not (p.kind == "sprint" and p.tool == "Pickaxe"):      # READ Tool_Pick [15]: none at its sprint
        sound.play(world, (_A + "WindUp") if p.tool == "Axe" else "AAE_Wpn_Pickaxe_WindUp")
    name, after = _swish(p)
    if name and not (melee_sound.on() and melee_sound.row_of(how)):       # else melee_sound plays it itself: not twice
        sound.play(world, name, after=after)
    if voice_on() and p.kind != "chop":
        voice = ("AAE_VO_Player_AttackMedium" if p.kind == "second" or (p.tool == "Pickaxe" and p.kind == "sprint") else
                 "AAE_VO_Player_AttackHeavy" if p.kind == "sprint" else "AAE_VO_Player_AttackLight")
        for known, number in VOICES.items():
            sound.MORE.setdefault(known, number)
        # READ: the axe's grunt at a sprint comes with the click (Tool_Axe [111]), the pickaxe's with its attack (Tool_Pick [120])
        sound.play(world, voice, after=SECOND_SOUND if p.kind == "second" else
                   0.0 if p.kind == "sprint" and p.tool == "Axe" else p.windup)
    return True


@_or(lambda combat, how: False)
def swish(combat, how: str) -> bool:
    """melee_sound.swings (ALTA_MELEE_SOUND is on). True: this swing's swish was told here, in the game's moment."""
    got = _now(combat.world, how, "swish")
    if got is None:
        return False
    p = got[0]
    swish_of(combat, how, p, _swish(p)[1])
    return True


def swish_of(combat, how: str, p: Plan, after: float) -> None:
    """The swish of this plan `after` seconds from now, unless another plan has taken its place by then."""
    from . import melee_sound
    row, name = melee_sound.row_of(how) if melee_sound.on() else None, _swish(p)[0]
    path = next((x for x in (row[0] if row else ()) if x.endswith(name)), "") if name else ""
    if path:
        me, world = melee_sound._of(combat), combat.world
        me.turn += 1
        world.at(world.clock + after, lambda: None if p.dropped else melee_sound._swung(me, path))


# -- gathering.py ---------------------------------------------------------------------------------------------------------
def wood_of(anim, gather) -> None:
    """gathering.from_env: this join's gathering, for the question whether a tree or a rock stands in the swing."""
    if anim is not None:
        anim.swing_gather = gather


@_or(lambda combat, how: None)
def lands(combat, how: str):
    """gathering._opens: seconds from the click until the tree or the rock is worked, or None for what it was."""
    anim = getattr(combat, "anim", None)
    p = plan(anim)
    return None if p is None or abs(anim.clock() - p.at) > JUST else p.lands


def _stage(gather, kind: str, thing) -> str:
    """What of this tree or rock the next blow works: "tree", "trunk", "log", "stump", "rock"; "lying" for a tree that lay
    from the start (the recipe's isPreFelled: gathering.json says "fallen")."""
    from . import gathering
    site = gather.sites.get((kind, thing.id, 0))
    stage = str(site.steps[0][0]) if site is not None and site.steps else kind
    if kind == "tree" and stage in ("tree", "trunk") and (gathering.data().get("trees", {}).get(thing.key) or {}).get("fallen"):
        return "lying"
    return stage


def _stands(anim, how: str) -> str:
    """Would the gathering work on a tree, a log or a rock with this swing? The questions of gathering._land, asked now.
    -> "" for no, else what it is: "tree", "trunk", "log", "stump", "lying", "rock"."""
    gather = getattr(anim, "swing_gather", None)
    if gather is None:
        return ""
    try:
        from . import foliage, gathering, weapons
        tool = gathering.data()["tools"].get(how) or weapons.tool_row(how)
        if how not in gathering.TOOLS or tool is None or gather.world.player is None or gather._meets_somebody(how):
            return ""
        axe = how.startswith("axe")
        eye, ahead = gather._aim()
        from . import whole_swing
        more, slack = whole_swing.farther(axe)            # ALTA_SWING_WHOLE=wood: as far as the blow; else 0 and SLACK
        reach = gather._reach(how) + more
        end = tuple(e + reach * a for e, a in zip(eye, ahead))

        def met(thing) -> bool:
            return foliage._to_upright(eye, end, thing)[0] <= thing.radius + slack
        timber = getattr(gather, "timber", None)
        if timber and axe:
            if timber.nearest_log(260):                   # timber.hit: a log comes before a tree
                return "log"
            for tree_key, (tree, _n) in sorted(timber.trees.items(), key=lambda item: item[1][0].far(*eye[:2])):
                if met(tree) or more and timber.lying(tree_key, eye, end):
                    return _stage(gather, "tree", tree)
        mine = getattr(gather, "mine", None)
        if mine and not axe and mine.rocks and mine.digging().tool(how) is not None and any(
                n in gather.world.things and met(rock) for n, (_kind, rock) in mine.rocks.items()):
            return "rock"
        kind = "tree" if axe else "rock"
        x, y, _z = gather.feet()
        places = gather._places()
        if places is None or not places.known(x, y):
            return ""
        thing = places.along(eye, ahead, reach, kind)
        site = gather.sites.get((kind, thing.id, 0)) if thing is not None else None
        if thing is None or (site is not None and site.back is not None):
            return ""
        return _stage(gather, kind, thing)
    except Exception:  # noqa: BLE001 - then it is a plain swing
        log.exception("[SWING] whether a tree stands in front could not be asked")
        return ""
