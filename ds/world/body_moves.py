"""How gear, food and wounds change the way the player moves. Switch: ALTA_MOVES=1 (all of it) or words: gear, tired, carry,
autorun. Off: every number and every byte as before. NOT SEEN in the game. The sprint itself is ALTA_RUN (run_anim.py):
without it gear, carry and autorun have no sprint to change.

READ (emulator_out/swarm4/game-side/reader/out: DR_Sprint 58, DR_CharacterMover 12):
  gear     sprint = 1 + 0.5 x (1 + SprintSpeed) of the walking pace; climbing = max(0.1, 1 + ClimbingSpeed) x 75; the stat WalkSpeed
           counts while not sprinting, CrouchSpeed while crouching. Who gives them in this build: the Roast (sprint 0.2, climbing
           0.2), the raccoon hat (climbing 0.15), bobcat and rabbit pelts in boots (sprint 0.1, 0.15). Nothing gives the other two.
           The stats add up over the meal, what is worn, and the pelts in it.
  tired    who is critical does not sprint, unless the stat CanSprintWhileInjured says so (those pelts). On the press of
           Shift the game shows a red line, once for each press (its key Script_Sprint_TooWoundedError; the words are OURS).
  carry    who sprints with a load in the arms drops it after 0.25 s, unless a fox pelt in the boots lets one run with it; then the
           sprint's gain is less by its SprintSpeedMulti (-50, -100 per cent). A log is the one load there is (timber.py).
  autorun  WHILE the key for it (backslash, the mouse's upper thumb button) is down, who goes forward sprints without Shift, and
           Shift then walks. It does not walk by itself: that is what the game's script says. READ DR_Sprint [1] [2]: DesireAutoRun is
           a stack variable under the input's Down, as SprintDown [5] is under Shift's: it is over when the key is let go.
           REPAIRED 26 December 2026 (the owner's note 30, "sprint always on and always off"): one press switched it on for good here,
           until the next one. SEEN in his session (run 135852): the key was down from 15:24:39 to 15:24:45, and until the end of the
           session he sprinted without Shift and walked with it.
NOT here: the slide. It is the game's own and asks for the mover's IsSprinting: ALTA_RUN=scalar,flag sends that.

What goes out: the mover's members 12, 17, 21, 24 that are sent already (ladders.py, hud_scripts.py, run_anim.py), with other
numbers in them. Nothing new in form. Nothing is saved: gear and meal are, by their own modules.
HOOKS: server.py joins it by name and calls feed_input, fed and mover_state; run_anim.allowed asks may_run."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.body_moves")

SWITCH, WORDS = "ALTA_MOVES", ("gear", "tired", "carry", "autorun")
SPRINT, CROUCH, AUTORUN = 18, 19, 22                     # button bits, input_actions.json
MOVER, MEMBERS = 12, 38                                  # DR_CharacterMover, Simulated
CLIMBING, CROUCHING, SCALAR, WALKING = 12, 17, 21, 24    # ClimbingMaxSpeed, CrouchingSpeedStatMult, MovementScalarFinal, WalkingSpeedStatMult
CLIMBS, SLOWEST = 75.0, 0.1                              # READ [65]
GAIN = 0.5                                               # READ DR_Sprint [29]
DROPS_AFTER = 0.25                                       # READ
LOOK = 0.5                                               # OURS: seconds between two looks at what is worn and eaten
STATS = ("SprintSpeed", "ClimbingSpeed", "WalkSpeed", "CrouchSpeed")


def chosen() -> frozenset:
    said = {w for w in switches.text(SWITCH).strip().lower().replace(" ", ",").split(",") if w}
    return frozenset(WORDS) if any(switches.is_on(w) for w in said) else frozenset(said & set(WORDS))


def worn_rows(game) -> list:
    """What pelt_bonuses.py asks for: (entity, slot, whole) of each worn piece."""
    worn = getattr(game, "equipment", None)
    return [(entity, slot, worn._whole(entity)) for slot, (entity, _key) in worn.worn.items()] if worn is not None else []


def stat(server, name: str) -> float:
    """One of the player's stats: the meal's, the worn pieces' and the pelts' in them, added up. 0 without any."""
    game, total = getattr(server, "gameplay", None), 0.0
    if game is None:
        return total
    if game.survival is not None:
        total += game.survival.stat(name)
    if game.equipment is not None:
        total += float(game.equipment.stat(name))
        if game.pelts is not None and game.equipment.more is None:      # gear.py adds them to the worn stats itself: once only
            total += float(game.pelts.wearer_stats(worn_rows(game)).get(name, 0.0))
    return total


class Moves:
    def __init__(self, server) -> None:
        self.server, self.world, self.anim, self.words = server, server.world, server.body_anim, chosen()
        self._game = getattr(self.world, "things", None)
        self.auto = False                                # the auto-run key is down
        self.stats = dict.fromkeys(STATS, 0.0)
        self.sent: float | None = None                   # the factor of member 21 that went out last
        self._told = False                               # this press of Shift was answered with the red line
        self._loaded: float | None = None                # since when he sprints with a load

    def here(self) -> bool:
        return getattr(self.server, "body_moves", None) is self and self._game is getattr(self.world, "things", None)

    # -- the stats --
    def look(self) -> None:
        if not self.here():
            return
        self.reckon()
        self.world.at(self.world.clock + LOOK, self.look)

    def reckon(self) -> None:
        try:
            now = {name: round(stat(self.server, name), 4) for name in STATS}
        except Exception:  # noqa: BLE001 - the player walks on as before
            log.exception("[MOVES] the stats could not be read")
            return
        if now != self.stats:
            self.stats = now
            self.anim.version += 1                       # the body's data goes out again, the mover with it
            log.info("[MOVES] %s", ", ".join(f"{k} {v:+g}" for k, v in now.items() if v) or "nothing changes how the body moves")

    def _carries(self) -> bool:
        return getattr(getattr(self.server, "timber", None), "hand", None) is not None

    def _pelt_run(self) -> float | None:
        """The per cent a fox pelt takes off the sprint with a load; None: no such pelt."""
        game = getattr(self.server, "gameplay", None)
        pelts = getattr(game, "pelts", None)
        return pelts.carry_sprint(worn_rows(game)) if pelts is not None else None

    def factor(self) -> float:
        """What the pace is multiplied by in a sprint."""
        more = 1.0 + (self.stats["SprintSpeed"] if "gear" in self.words else 0.0)
        if "carry" in self.words and self._carries():
            more += (self._pelt_run() or 0.0) / 100.0
        return round(1.0 + GAIN * max(0.0, more), 4)

    # -- the keys --
    def feed_input(self, buttons, throttle_x: int, in_window: bool):
        """Before the body's own reading of the keys. -> the keys as they count: with auto-run Shift is the other way round."""
        held = frozenset(buttons)
        if "autorun" not in self.words:
            return buttons
        auto = AUTORUN in held and not in_window
        if auto != self.auto:
            self.auto = auto
            log.info("[MOVES] auto-run %s", "on" if auto else "off")
        if not self.auto or throttle_x <= 0 or CROUCH in held or in_window or self.server.health.down:
            return buttons
        return held ^ {SPRINT}                           # READ: AutoRun XOR Shift

    def fed(self, throttle_x: int) -> None:
        """After run_anim.feed: does he sprint, and if not, why?"""
        from . import red_message, run_anim
        run = run_anim.of(self.server)
        hurt = run is not None and run.why == "badly hurt" if run_anim.shows() else (
            self.anim.sprinting and throttle_x > 0 and self.server.health.critical and not may_run(self.server))
        if not self.anim.sprinting:
            self._told = False
        elif "tired" in self.words and hurt and not self._told:
            self._told = True
            red_message.say("You are too wounded to sprint")
        if "carry" not in self.words:
            return
        if run is None or not run.on or not self._carries() or self._pelt_run() is not None:
            self._loaded = None
        elif self._loaded is None:
            self._loaded = self.world.clock
        elif self.world.clock - self._loaded >= DROPS_AFTER:
            self._loaded = None
            self.server.timber.put(None)
            log.info("[MOVES] the load falls: one does not sprint with it")

    # -- what the game is told --
    def mover(self, state: dict) -> dict:
        from . import ladders, run_anim
        old = state.get("var_values") or {}
        values, run = dict(old), run_anim.of(self.server)
        if run is not None and run.on and values.get(SCALAR) == run_anim.FACTOR:
            self.sent = values[SCALAR] = self.factor()
        elif self.sent is not None and values.get(SCALAR) == self.sent:      # the state is the one sent last
            on = run is not None and run.on and not self.server.health.down
            self.sent = values[SCALAR] = self.factor() if on else 1.0
        if "gear" in self.words and WALKING in values:
            values[WALKING] = max(0.0, 1.0 + (0.0 if run is not None and run.on else self.stats["WalkSpeed"]))
            values[CROUCHING] = max(0.0, 1.0 + self.stats["CrouchSpeed"])
            base = ladders.climbing_speed() if ladders.enabled() else 0.0
            if base or self.stats["ClimbingSpeed"] or CLIMBING in values:
                values[CLIMBING] = max(SLOWEST, 1.0 + self.stats["ClimbingSpeed"]) * (base or CLIMBS)
        return dict(state, var_values=values) if values != old else state


# --- the hooks ------------------------------------------------------------------------------------------------------------
def of(server) -> Moves | None:
    me = getattr(server, "body_moves", None)
    return me if me is not None and me.anim is server.body_anim else None


def joined(server) -> Moves | None:
    """HOOK ds/server.py, by name, at every join."""
    server.body_moves = None
    if chosen() and server.body_anim is not None:
        me = server.body_moves = Moves(server)
        if "gear" in me.words:
            me.reckon()
            server.world.at(server.world.clock + LOOK, me.look)
        log.info("[MOVES] on: %s", ", ".join(sorted(me.words)))
    return server.body_moves


def feed_input(server, buttons, throttle_x: int, in_window: bool):
    """HOOK ds/server.py, before body_anim.feed_input."""
    me = of(server)
    return buttons if me is None else me.feed_input(buttons, throttle_x, in_window)


def fed(server, throttle_x: int) -> None:
    """HOOK ds/server.py, after run_anim.feed. Never raises."""
    me = of(server)
    if me is not None:
        try:
            me.fed(throttle_x)
        except Exception:  # noqa: BLE001 - the player's other keys come first
            log.exception("[MOVES] a key could not be followed")


def may_run(server) -> bool:
    """HOOK run_anim.allowed: may he sprint although he is critical?"""
    me = of(server)
    return me is not None and "gear" in me.words and stat(server, "CanSprintWhileInjured") >= 1.0


def mover_state(server, net: int, state: dict) -> dict:
    """HOOK ds/server.py state_now, after run_anim.live_state."""
    me = of(server)
    return state if me is None or net != MOVER or state.get("var_members") != MEMBERS else me.mover(state)
