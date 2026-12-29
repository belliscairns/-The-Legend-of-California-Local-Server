"""What the player's body is doing (standing, walking, sprinting, crouching, jumping, punching), kept by the server
from the player's own input and sent as variables of the body's animation script, DR_PlayerAnimation (NetId 9).

READ 22 December 2026 from that script's running copy (emulator_out/ghidra/out/step6/p1playeranim: s9_tree.txt,
s9_exprs.txt, s9_text.txt):
- State 1 (Anim) hands the variables below to the character's animation graphs, third person and first person alike.
- State 87, PlayerLocomotionAnimController, moves the legs. It sits under state 86 (branch bit 72), whose rule is:
  BaseMovementState is one of Stand, Walk, Crouch, Fall, Jump, Climb, Slide, Mantle, MantleDown, Ragdoll.
- HandState: "Idle", unless BaseHandState is "Attack" and the right hand holds no axe or pickaxe; then it is
  "Shoot1" when AttackCounter is even and "Shoot2" when it is odd (states 18 and 19).
- Character_State is "Locomotion" when nothing special goes on (state 70, the last "else").
In Simulated mode the game takes these from the server, so unsent they are empty texts: no legs, no fists.

A text travels as its number in the game's dictionary, data/Alta.adic (producer.Text).

INFERRED: the times below. ATTACK_SECONDS is a constant of the fist script (DR_Unarmed, 0.8); the jump time is a guess.
The first-person punch clips (CLP_CHAR_P1P_Unarmed_Attack_L and _R) last 0.733 s (READ from the game's files, 22 December
2026). A game that is still told "punching" at that moment plays the whole clip once more: one click, two punches (SEEN,
filmed in run 140234: told for 0.80 s two punches, told for 0.71 s one). A clip that has begun plays to its end, also after
Idle (SEEN there). So SHOWN_SECONDS only has to be over before the clip is: the server's word comes up to 0.1 s late.
The next punch of a button held down still starts after ATTACK_SECONDS.
Not done: falling, climbing, swimming, held items, and the fist script's own damage.

The legs of a body that stands still (third person, 22 December 2026). READ and SEEN: the leg inputs of the animation
graph (Locomotion_State and others) come from a leg controller, and this client has none (its table of them is empty,
run 030849): the real server works the legs out and sends the finished pose. Without those inputs the graph runs on
the spot. So while the body stands still the server sends the pose itself (pose(), in the Movement entry) and points
the hit boxes at the body's own graph (looks.with_pose), which makes the game show the sent pose. While it moves, the
game's own legs do. An entry also carries the place, and the game replays from it, so a pose is sent only where the
body truly rests (body_report.resting_at).
"""
from __future__ import annotations

import logging
import os
import time

from .. import switches

log = logging.getLogger("ds.body_anim")

ANIMATION_NETID = 9
SIM_MEMBERS = 67
# Branch bits sent for script 9: 8 = state 1, the hand-over to the animation graphs; 72 = state 86, see above.
BRANCH = 1 << 8 | 1 << 72
VAR = {"BaseHandState": 2, "BaseMovementState": 3, "Character_State": 5, "FinalRightHandItem": 7, "HandState": 9,
       "LeftHandItem": 12, "MovementState": 14, "PreviousRightHandItem": 16, "RightHandItem": 18, "AttackCounter": 31,
       "AttackDuration": 32, "AttackPermutation": 33, "DrawSpeedScale": 36, "IsSprinting": 58}
MORE_VAR = {"FidgetPermutation": 38, "IsLooting": 56}    # sent only by body_words.py
FIRE, SPRINT, CROUCH, JUMP = 0, 18, 19, 20          # button bits, ds/world/input_actions.json
# Quick Melee, the mouse's thumb button (IA_Melee, bit 50). READ emulator_out/swarm4/game-side/reader/out/DR_QuickMelee.txt [1][2][4]:
# not while a weapon is drawn or stowed; the swing lasts 2/30 s and its recovery 18/30 s, then a cooldown of .5 s. Whom it hits is
# combat.BLOWS[QUICK_MELEE]. The arm words "QuickMelee1" / "QuickMelee2" (script 9 [22][23]) have no number in the
# game's dictionary: they are shown only with ALTA_SWING_WHOLE=bash, which announces them. SEEN: the key arrives (5 presses in the recorded runs of 21 December). NOT SEEN in the game since.
MELEE, QUICK_MELEE = 50, "quick_melee"
MELEE_SECONDS, MELEE_COOLDOWN = 20 / 30, 0.5
BASHES = ("QuickMelee1", "QuickMelee2")
ATTACK_SECONDS = 0.8
SHOWN_SECONDS = 0.6
JUMP_SECONDS = 0.7
_UNARMED = "/Game/Alta/Animations/3P/Weapons/Shared_1H/Unarmed/CLP_CHAR_C3P_Human_"
# Clips for a body standing still: asset and length in seconds (SEEN in the running game, clip_peek.py, run 032256).
CLIPS = {"stand": (_UNARMED + "S1H_Unarmed_NC_Idle", 2.0),
         "crouch": (_UNARMED + "S1H_Unarmed_Crouch_Idle", 1.0),
         "Shoot1": (_UNARMED + "Unarmed_Jab_Left", 0.967),
         "Shoot2": (_UNARMED + "Unarmed_Jab_Right", 0.967)}


class BodyAnimation:
    def __init__(self, clock=None) -> None:
        self.clock = clock or time.monotonic
        self.version = 0                             # goes up with every change: the server sends when it moved
        self.movement, self.sprinting = "Stand", False
        self.attacks = 0
        self.on_blow = None                          # called with "fists", or the tool, when a swing begins (combat.py)
        self._held: frozenset = frozenset()
        self._window_press = False                   # the button that is down belongs to a window, see feed_input
        self._moving = False
        self._attack_until = self._jump_until = self._melee_until = 0.0
        self._hand: tuple[str, float] = ("", 0.0)    # a word for the arms and until when, see hand()
        self.posing = False                          # the server is sending the pose (see the top of this file)
        self.work = None                             # skinning.Work while the hands are busy with a dead animal
        self.fallen = None                           # while the player is down: a function that gives the pose instead
        self.more_words = None                       # body_words.More: ALTA_FIDGET, ALTA_LOOTING_BODY
        self._shown = self._key()

    @property
    def attacking(self) -> bool:
        """The game is to show a punch now."""
        return self.clock() < self._attack_until - ATTACK_SECONDS + SHOWN_SECONDS

    def feed_input(self, buttons, throttle_x: int, throttle_y: int, in_window: bool = False) -> None:
        """One input command: the held button bits and the walking throttle. in_window: a window like the inventory is
        open. The second press of a double click there reaches us as the punch button (SEEN, run 141223), so a press that
        was down in a window throws no punch until it is let go, also when the window shuts first."""
        now, held = self.clock(), frozenset(buttons)
        self._window_press = FIRE in held and (in_window or self._window_press)
        if self._window_press:
            held -= {FIRE}
        if JUMP in held and JUMP not in self._held:
            self._jump_until = now + JUMP_SECONDS
        if FIRE in held and FIRE not in self._held and now >= self._attack_until:
            self._attack(now)
        if MELEE in held and MELEE not in self._held and not in_window:
            self._quick_melee(now)
        self._held, self._moving = held, bool(throttle_x or throttle_y)
        self.tick()

    def _attack(self, now: float) -> None:
        self.attacks += 1
        self._attack_until = now + ATTACK_SECONDS
        if self.on_blow:
            self.on_blow("fists")

    def end_hands(self) -> None:
        """The player fell (downed.hands_end): no button is held for the hands any more, and a punch or a jump that goes on is over."""
        self._held, self._window_press, self._hand = frozenset(), False, ("", 0.0)
        self._attack_until = self._jump_until = 0.0

    def _quick_melee(self, now: float) -> None:
        """The Quick Melee key went down (see MELEE). One blow, whatever is in the hand; nothing while the hands are busy."""
        if (now < self._melee_until or now < self._attack_until or not getattr(self, "ready", True)
                or self.work is not None or self.fallen):
            return
        self._melee_until = now + MELEE_SECONDS + MELEE_COOLDOWN
        from . import whole_swing                        # ALTA_SWING_WHOLE=bash: the arms show it
        whole_swing.bash(self)
        if self.on_blow:
            self.on_blow(QUICK_MELEE)

    @property
    def hands_free(self) -> bool:
        """Nothing in the hands and nothing going on in them: the arms can show a word of their own."""
        return not self.attacking and self.work is None and not self.fallen

    def hand(self, word: str, seconds: float) -> bool:
        """The arms show `word` (a HandState of script 9, such as "Whistle") for so long. -> False when the hands are not free:
        then nothing is shown. The word goes out as "Shoot1" does, so it has to be in the game's dictionary."""
        if not self.hands_free:
            return False
        self._hand = word, self.clock() + seconds
        self.tick()
        return True

    @property
    def hand_word(self) -> str:
        return self._hand[0] if self.clock() < self._hand[1] else ""

    def tick(self) -> None:
        """Called every frame: ends a punch or a jump, starts the next punch while the button stays down."""
        now = self.clock()
        if FIRE in self._held and now >= self._attack_until:
            self._attack(now)
        from . import whole_swing
        whole_swing.bash_over(self)
        self.sprinting = self._moving and SPRINT in self._held and CROUCH not in self._held
        self.movement = ("Jump" if now < self._jump_until else "Crouch" if CROUCH in self._held
                         else "Walk" if self._moving else "Stand")
        from . import ladders                            # ALTA_LADDER_ANIM: "Climb" while the body is on a ladder
        self.movement = ladders.word(self, self.movement)
        if self.more_words is not None:
            self.more_words.step()
        key = self._key() if self.more_words is None else (self._key(), self.more_words.key())
        if key != self._shown:
            self._shown = key
            self.version += 1

    def _key(self) -> tuple:
        return self.movement, self.sprinting, self.attacks, self.attacking, self.posing, self.work is not None, self.hand_word

    @property
    def still(self) -> bool:
        return self.movement in ("Stand", "Crouch") and not self._moving

    def pose(self) -> tuple[int, float]:
        """(asset id, how far into the clip from 0 to 1) for a body standing still."""
        from .producer import ds_asset_id
        if self.fallen:
            return self.fallen()
        if self.work:
            return self.work.pose()
        now = self.clock()
        punch = "Shoot2" if self.attacks % 2 else "Shoot1"
        since = now - (self._attack_until - ATTACK_SECONDS)
        if self.attacks and 0.0 <= since < CLIPS[punch][1]:      # to the end of the clip, also after the attack itself
            name = punch
        else:
            name, since = "crouch" if self.movement == "Crouch" else "stand", now
        path, seconds = CLIPS[name]
        return ds_asset_id(path + "." + path.rsplit("/", 1)[1]), since / seconds % 1.0

    def named_values(self) -> dict:
        """{variable name: text, number or bool}."""
        base = "Attack" if self.attacking else "Idle"
        return {"BaseHandState": base, "BaseMovementState": self.movement, "Character_State": "Climb" if self.movement == "Climb" else "Locomotion",
                "FinalRightHandItem": "Empty", "LeftHandItem": "Empty", "PreviousRightHandItem": "Empty",
                "RightHandItem": "Empty",
                "HandState": ("Shoot2" if self.attacks % 2 else "Shoot1") if self.attacking else self.hand_word or "Idle",
                "MovementState": "Sprint" if self.sprinting else self.movement,
                "AttackCounter": float(self.attacks), "AttackDuration": ATTACK_SECONDS,
                "AttackPermutation": float(self.attacks % 2), "DrawSpeedScale": 1.0, "IsSprinting": self.sprinting}

    def live_state(self, netid: int, state: dict, text_number=None) -> dict | None:
        """The script instance's state with the present animation in it; None for the other scripts.
        `text_number` turns a text into its dictionary number (default: the loaded Alta.adic)."""
        if netid != ANIMATION_NETID or state.get("var_members") != SIM_MEMBERS:
            return None
        from .producer import Text
        find = text_number or dictionary_number
        values = {}
        for name, value in {**self.named_values(), **(self.work.words if self.work else {}),
                            **(self.more_words.values() if self.more_words is not None else {})}.items():
            if isinstance(value, str):
                number = find(value)
                if number is None:
                    log.warning("the text %r is not in the game's dictionary: %s not sent", value, name)
                    continue
                value = Text(number)
            values[VAR[name] if name in VAR else MORE_VAR[name]] = value
        return dict(state, var_values={**(state.get("var_values") or {}), **values},
                    branch_value=state.get("branch_value", 0) | BRANCH)

    def __str__(self) -> str:
        return ("sprinting" if self.sprinting else self.movement) + (
            f", punch {self.attacks}" if self.attacking else "") + (", pose from the server" if self.posing else "")


class PosePlace:
    """The place sent along with the pose while the body stands still: one fixed place, not each new report. A report
    is up to a quarter second old and the game replays from what it is sent, so sending every report back made the
    body swing 6 cm up and down for the first four seconds (SEEN, run 040745; 1 cm without the pose, run 040219)."""
    SETTLE = 4.0                                     # cm around the place in which the body still counts as there
    BACK = 4                                         # frames the entry is dated back: it stood still then too

    def __init__(self, at=None) -> None:
        self.at, self.since = at, None               # `at` starts as the spawn: the height the body comes to rest at

    def update(self, frame: int, near, settled):
        """near: where the body is now, settled: where it has rested for a moment (None: moving, or not known).
        Returns the place to send, or None."""
        if near is None or self.at is None or sum((a - b) ** 2 for a, b in zip(near, self.at)) >= self.SETTLE ** 2:
            self.at = settled
        if self.at is None:
            self.since = None
        elif self.since is None:
            self.since = frame
        return self.at

    def shown(self, frame: int) -> bool:
        """The game is switched over to the pose only once it has been sent for a few frames."""
        return self.since is not None and frame - self.since > self.BACK


_numbers: dict = {}


def dictionary_number(text: str) -> int | None:
    from . import sim
    if text not in _numbers and sim.ADIC_RECORDS:
        _numbers.update({r: i for i, r in reversed(list(enumerate(sim.ADIC_RECORDS))) if isinstance(r, str)})
    return _numbers.get(text)


def enabled() -> bool:
    return switches.on("ALTA_ANIM", True, other=True, empty=True)
