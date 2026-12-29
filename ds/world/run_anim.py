"""Running fast with Shift: the body's mover is told, as the game's own sprint script tells it (24 December 2026). NOT SEEN.

  ALTA_RUN=scalar,flag     each part by itself, all off by default (1 = scalar; all = scalar and flag)
      scalar  while sprinting the mover's speed factor is 1.5 (member 21, MovementScalarFinal): the body is faster
      speed   in its place, if the factor shows nothing: the mover's top speed itself times 1.5 (member 22, StandingMaxSpeed)
      flag    the mover's own IsSprinting (member 35) is true meanwhile: the game's graphs and footsteps ask the mover for it
      anydir  for a hidden test run only: without the rule "forwards" (such a run holds Shift on the server's side and cannot
              press W in the game: tools/hidden_run.py --keys)
  With any of them the body sprints only where the game lets it: forwards, not crouched, not down, not badly hurt, not riding.
  The log says how fast the body was: "[RUN] sprinted 3.1 s, 2790 units: about 900 a second", and "ran ..." for two seconds
  or more forwards without Shift
  (from the places the game reports, so only about right).

BEFORE (body_anim.py): Shift while moving sent the word "Sprint" and IsSprinting to script 9 (the animation) and nothing to the
mover. The speed stayed what it was, in every direction. MEASURED in the owner's session of 24 December (14:16): Shift was held
in none of 14,473 inputs; in about 20 of the 488 recorded runs it was, so the key arrives. What the game showed was never looked
at (project-status/03-player: "Sprint, crouch, jump and strafing were not tested").

READ, the game's own way (emulator_out/swarm4/game-side/reader/out):
- DR_Sprint (script 58, on the body): IA_Sprint; [0] not crouching, moving forward, not downed; [8] not while health is critical;
  [9] not while carrying. Then [12] it invokes ITF_ICharacterMoverData.IsSprinting and [29] ITF_IMovement.ScaleMovementSpeed with
  1 + 0.5 * SpeedMulti: 1.5.
- DR_CharacterMover (script 12, 38 members when Simulated): member 35 IsSprinting (true or false), member 21 MovementScalarFinal,
  member 22 StandingMaxSpeed (425 in the script; this server sends ALTA_WALK_SPEED, 600). Speed = 22 * 21 * the stat factor.
  It hands IsSprinting on to whoever asks (state 26) and MaxSpeed to the graphs (state 37); it allows the slide only then.
- DR_PlayerAnimation [9] IsSprinting = the mover's; [119] MovementState "Sprint". DR_Footsteps: a step every 0.32 s, not 0.4.
- The clips are there: CLP_CHAR_P1P_Unarmed_Sprint and one for each weapon (first person), Unarmed_Run_F, _B, _L, _R (third).
So the game's speeds are 425 running and 637 sprinting; this server's are 600 and, with "scalar", 900.

WHAT IS SENT. Member 21 as a number: SEEN as 1.0 at every join, sent as 0.25 by downed.py. Member 22 as a number: MEASURED, the
body walks at what is sent there (about 550 to 600 a second in the recorded runs, not 425). Member 35 as true: NEVER sent; its two
neighbours 36 and 37 go out as true at every join (the same kind, READ in data/script_state.json). The words of script 9 are
the ones body_anim.py sends already; where the rules say no, "Walk" and false stand in the place of "Sprint" and true.
INFERRED: that the game takes a factor that changes while it runs (it takes the one sent at the join). UNKNOWN: whether its own
replay of the body's scripts keeps a factor it did not work out itself; the hidden run says.
NOT done: the game's own script 58 on the body (never sent, 25 branch bits, it asks interfaces nobody gives here).
NOT done either: DR_Sprint [10] makes sprinting a primary action of priority 2, and only while it has the highest priority
does it tell the mover ([12] [13]); when it ends, action [34] forbids the weapon to fire for 0.25 s. Here a sprint goes on
while the player fires or aims (the 1.5 and IsSprinting stay), and nothing holds a shot back after a sprint. Which priority
a shot or the aim has in the game was not read, so no rule is built on a guess.

OURS: "badly hurt" is health.critical (below a quarter, the figure the owner passed on). A log in the arms (timber.py) ends
the sprint with the word "log_no_sprint" of ALTA_GAME_NUMBERS.

THE ORDINARY RUN (W without Shift) IS NOT CHANGED BY THIS FILE. The owner held Shift in none of his inputs, so the run he
named as wrong is this one. What it is today, and what is known of it:
- The words. BaseMovementState and MovementState "Walk", IsSprinting false (body_anim.py). They are the game's own: there is
  no word "Run" (READ DR_PlayerAnimation [10] the mover's state, [86] the list of states, [123] MovementState = BaseMovementState).
- Third person. A pose can only go with a place, and the game replays from the place, so the server sends one only where
  the body rests (body_anim.py). While it moves the game's own graph has the legs, without the inputs of a leg controller,
  which this client has not: it plays the FORWARD run in every direction, also sideways and backwards (SEEN 22 December,
  project-status/03-player/STANDING_POSE_FISTS_CROUCH_2026-12-22.md). The game has the other clips (names.txt:
  CLP_CHAR_C3P_Human_Unarmed_Run_B, _L, _R, _F_L_45, _F_R_45, Run_Start_*, Run_Stop_*); nothing here makes it play them.
  NOT BUILT, and not possible without a guess: it needs the leg controller's inputs, which nobody has found a way to send,
  or a pose with every place of a body that moves, which would pull the body back to where it was a moment ago.
- First person. With empty hands the arms are drawn only for a punch (same note). With a weapon the game has a run clip for
  each kind (names.txt: CLP_CHAR_P1P_..._RunForward and _Sprint). Whether they play from the words was never looked at.
- The pace. Member 22 goes out as ALTA_WALK_SPEED, 600: "a guess" of 21 December (project-status/03-player/
  KEYBINDS_WASD_HUD_2026-12-21.md); the script's own is 425 (READ DR_CharacterMover v22). INFERRED: the run clips are made for 425, so at 600 the feet of
  the forward run slide and the steps come too seldom for the ground covered. `ALTA_WALK_SPEED=425` is the game's pace,
  and with "scalar" the sprint is then 637, the game's. It changes how fast the owner walks: his to decide.
A LOOK WITHOUT A FINGER ON W (tools/hidden_run.py --keys --set ALTA_QA_AIM=1, the step "press Sprint 3"): Shift is held on
the server's side and the body's animation is told that it runs forward, while the game's own input stands still. With
ALTA_RUN=flag the rule "forwards" says no, and what goes out are exactly the words of the ordinary run (Walk, not sprinting);
with ALTA_RUN=scalar,flag,anydir the words of the sprint. No pose is sent meanwhile, so in third person the game's graph
shows its legs on the spot, and in first person the arms with a weapon show what they make of the word. The body does not
cover ground in such a run: how the legs fit the pace only the owner's own run shows (tests: test_the_hidden_look_...).

HOOKS: ds/server.py calls feed() after body_anim.feed_input and live_state() last of all on the body's scripts (after downed.py,
whose crawl and death keep their factor). Nothing is saved: Shift is held or not."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.run_anim")

SWITCH, KNOWN = "ALTA_RUN", ("scalar", "speed", "flag", "anydir")
LEG_SECONDS = {"sprint": 1.0, "walk": 2.0}           # a stretch shorter than this is not measured: a report is up to 0.9 s old
MOVER, MOVER_MEMBERS = 12, 38                        # DR_CharacterMover, Simulated
SCALAR, MAX_SPEED, IS_SPRINTING = 21, 22, 35         # MovementScalarFinal, StandingMaxSpeed, IsSprinting
ANIMATION, ANIMATION_MEMBERS = 9, 67                 # DR_PlayerAnimation, Simulated
MOVEMENT_STATE, ANIM_SPRINTING = 14, 58
CROUCHES = 215.0                                     # READ DR_CharacterMover: CrouchingMaxSpeed
FACTOR = 1.5                                         # READ DR_Sprint [29]: 1 + (0.5 * SpeedMulti)


def shows() -> frozenset:
    said = [w for w in switches.text(SWITCH).strip().lower().replace("+", ",").replace(" ", ",").split(",") if w]
    found = {w for w in said if w in KNOWN}
    if "all" in said:
        found |= {"scalar", "flag"}
    elif not found - {"anydir"} and any(switches.is_on(w) for w in said):
        found.add("scalar")                          # ALTA_RUN=1
    if not found - {"anydir"}:
        return frozenset()                           # "anydir" alone switches nothing on
    return frozenset(found - {"speed"} if "scalar" in found else found)    # one of the two: 2.25 times is nobody's speed


class Run:
    def __init__(self, anim) -> None:
        self.anim = anim                             # a new join has a new one: then this is over too
        self.on = False                              # the body sprints now, by the game's rules
        self.why = ""                                # why not, while Shift is held
        self.walk = None                             # member 22 as it goes out without a sprint ("speed")
        self.times = 0
        self.leg = None                              # (kind, place, when): the stretch being measured
        self.measured: list = []                     # (kind, seconds, units a second), the newest last


def of(server):
    run = server.__dict__.get("run_anim") if server is not None else None
    return run if run is not None and run.anim is server.body_anim else None


def allowed(server, throttle_x: int) -> str:
    """Why the body does not sprint although Shift is held while it moves; "" when it does. READ DR_Sprint [0] [8] [9]."""
    health = server.health
    if health is not None and health.down:
        return "down"
    if throttle_x <= 0 and "anydir" not in shows():
        return "not forwards"
    from . import body_moves
    if health is not None and health.critical and not body_moves.may_run(server):     # ALTA_MOVES=gear: a pelt that lets one
        return "badly hurt"
    from . import saddle
    if saddle.sat_on(server.world) is not None:
        return "in the saddle"
    if getattr(getattr(server, "timber", None), "hand", None):       # timber.py: a log in the arms
        from . import game_numbers
        if game_numbers.on("log_no_sprint"):                         # READ DR_Sprint [9]. The game also drops the log after 0.25 s
            return "carries a log"
    return ""


def feed(server, throttle_x: int) -> None:
    """HOOK: ds/server.py, for every input command, after body_anim.feed_input (which knows Shift, Ctrl and moving)."""
    if shows():
        _feed(server, throttle_x)
    combat = getattr(server, "combat", None)
    if combat is not None:
        combat.pace = true_pace(server, combat.speed)


def true_pace(server, walk: float) -> float:
    """The word "true_pace": how many times the walking speed the body really goes now. combat.py reckons with it where the
    player stands between two reports of the place. 1.0 without the word, and on a horse (saddle.py sets that speed)."""
    from . import game_numbers, medical, saddle
    if not game_numbers.on("true_pace") or not walk > 0 or saddle.sat_on(server.world) is not None:
        return 1.0
    if getattr(server.health, "down", False):
        from .downed import CRAWL_SPEED
        return CRAWL_SPEED
    anim, run = server.body_anim, of(server)
    if getattr(anim, "movement", "") == "Crouch":
        return CROUCHES / walk * medical.slowed(server)
    if run is not None and run.on and shows() & {"scalar", "speed"}:
        from . import body_moves
        moves = body_moves.of(server)                    # ALTA_MOVES: a roast, a pelt or a load changes the sprint (body_moves.mover)
        return moves.factor() if moves is not None else FACTOR     # live_state writes it over the bandage's (and Shift ends a bandage)
    return medical.slowed(server)


def _feed(server, throttle_x: int) -> None:
    anim, run = server.body_anim, of(server)
    if anim is None:
        return
    if run is None:
        run = server.run_anim = Run(anim)
        log.info("[RUN] on: %s", ", ".join(sorted(shows())))
    why = allowed(server, throttle_x) if anim.sprinting else "no Shift"
    if (not why) != run.on:
        run.on = not why
        run.times += run.on
        anim.version += 1                            # the body's data goes out again, the mover with it
        log.info("[RUN] sprint %s", "begins (%d)" % run.times if run.on else "ends: " + why)
    run.why = why
    _measure(server, run, "sprint" if run.on else "walk" if anim.movement == "Walk" and throttle_x > 0 and not anim.sprinting
             else None)


def _measure(server, run, kind) -> None:
    """How fast the body was on the stretch that ends now, from the places the game reports. Never raises."""
    if run.leg is not None and run.leg[0] == kind:
        return
    try:
        latest = getattr(getattr(server, "body_tracker", None), "latest", None) or {}
        place, when = latest.get("pos"), latest.get("at")
        if run.leg is not None and place is not None and when is not None:
            was, start, since = run.leg
            took = when - since
            if took >= LEG_SECONDS[was]:
                far = ((place[0] - start[0]) ** 2 + (place[1] - start[1]) ** 2) ** 0.5
                run.measured = run.measured[-19:] + [(was, took, far / took)]
                log.info("[RUN] %s %.1f s, %.0f units: about %.0f a second", "sprinted" if was == "sprint" else "ran", took, far, far / took)
        run.leg = (kind, tuple(place), when) if kind and place is not None and when is not None else None
    except Exception:  # noqa: BLE001 - a measurement must not stop an input
        log.exception("[RUN] the speed could not be measured")
        run.leg = None


def live_state(server, net: int, state: dict) -> dict:
    """HOOK: ds/server.py state_now, last. The state it gets is the one sent last, so everything is set back here too."""
    ways = shows()
    if not ways or net not in (MOVER, ANIMATION):
        return state
    run, anim = of(server), server.body_anim
    if run is None or anim is None:
        return state
    values = dict(state.get("var_values") or {})
    on = run.on and not getattr(server.health, "down", False)        # shot down between two inputs: at once
    if net == MOVER and state.get("var_members") == MOVER_MEMBERS:
        if "scalar" in ways:
            if on:
                values[SCALAR] = FACTOR              # never while down (allowed): downed.py's 0.25 and 0 stay
            elif values.get(SCALAR) == FACTOR:
                values[SCALAR] = 1.0
        elif "speed" in ways:
            fast = None if run.walk is None else run.walk * FACTOR
            if values.get(MAX_SPEED) not in (None, fast):
                run.walk = values[MAX_SPEED]         # what the server sends without a sprint (ALTA_WALK_SPEED, a horse's pace)
                fast = run.walk * FACTOR
            if fast is not None:
                values[MAX_SPEED] = fast if on else run.walk
        if "flag" in ways and (on or values.get(IS_SPRINTING)):
            values[IS_SPRINTING] = on
        return dict(state, var_values=values) if values != (state.get("var_values") or {}) else state
    if net == ANIMATION and state.get("var_members") == ANIMATION_MEMBERS and anim.sprinting and not on:
        from .body_anim import dictionary_number     # the rules say no: the words of a body that walks
        from .producer import Text
        number, sprint = dictionary_number(anim.movement), dictionary_number("Sprint")
        # Only where body_anim.py's own "Sprint" stands: a rider's word, the word of somebody who lies there are left alone.
        if number is not None and sprint is not None and getattr(values.get(MOVEMENT_STATE), "number", None) == sprint:
            values[MOVEMENT_STATE], values[ANIM_SPRINTING] = Text(number), False
            return dict(state, var_values=values)
    return state
