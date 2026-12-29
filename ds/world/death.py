"""What the game is told about living and dying: script 45, DR_HealthDeathReive_Common, and the black picture, script 1168.

WHY SCRIPT 45 HAS TO BE THERE ALL THE TIME (24 December 2026). It is the only one that answers the game's question "is this player
alive?" (ITF_IDeath: WhileAlive, WhileUp, WhileDowned, WhileDead). It was never sent, so the answer was "no" from the first second on.
READ: DR_Component_CraftingManager, part Proxy6, state 37 asks `IDeath.WhileAlive == false` and writes "Incapacitated" beside every
recipe the materials are missing for. The same question stands in the scripts of the footsteps (DR_Footsteps), trading
(DR_Component_Trader), putting things up (DR_Component_Placeable), hunger (DR_Hunger), the weapon bench and more.
The owner met it after dying because they opened the crafting window for the first time after dying (run 011759, 01:21:50).

THE DEATH SCREEN (READ, the same script; seconds from being dead, not from falling down):
    1.5 the window "Rest in Peace"    3.0 the picture goes black, in 1 s    5.0 its button Respawn lights up    the click: up again
In the game the body is moved at 4.6 s behind the black. OURS: it is moved at the click, together with standing up (one message, as
sim.respawn does it), and the black stays until the game reports itself at the new place, so nobody sees the way.
OURS: nobody is stuck there. Interact pressed anew does what the button does, and after WAITS seconds it goes on by itself.
OURS: HiddenForRespawn stays off (the body lies there behind the black instead of being taken away).

Numbers: states and members READ in emulator_out/swarm4/game-side/reader/out/, layouts MEASURED in data/script_state.json, the bits
of each moment worked out in emulator_out/swarm4/respawn/code-flow.md, part 9. A bit that stands for a link is never set: without its
record that crashes the game (SEEN run 153701).

THE INJURY and THE TEN SECONDS (READ DCR_Buff_MinorInjury 300 s, DCR_Buff_RecentlyResurrected 10 s; the rules live in health.py):
who falls while injured is dead at once and wakes up twice as far away. Kept by the server; the game's own signs for the two are not sent.

Switches: ALTA_LIFE_SCRIPT=1 script 45 (needs ALTA_DOWNED). ALTA_DEATH_SCREEN=1 the window and the black (needs both).
ALTA_DEATH_WAIT=<seconds> in place of WAITS, for a test run. ALTA_INJURY=1 the injury."""
from __future__ import annotations

import logging
import os
import time

from .chaser import Chaser
from .. import switches

log = logging.getLogger("ds.death")

LIFE, LIFE_MEMBERS, LIFE_BITS = 45, 34, 93               # Simulated
CURTAIN, CURTAIN_MEMBERS, CURTAIN_BITS = 1168, 8, 5      # DR_HUD_Utils, Simulated
STATE, HEALTH, AWAITING, FALLING, ALIVE, CAN_WAKE = 13, 14, 17, 18, 26, 32
UP_BITS = sum(1 << b for b in (4, 5, 6, 7, 26, 56))
DOWN_BITS = sum(1 << b for b in (4, 5, 8, 31, 56, 81, 83, 84))
DEAD_BITS = sum(1 << b for b in (9, 44, 46, 73, 81, 85, 86))
WINDOW_BIT, BLACK_BIT = 74, 77                           # "the wait is over"
WINDOW_AT, BLACK_AT, BUTTON_AT = 1.5, 3.0, 5.0
FADE, FADE_MEMBER, FADING, SHOWN_BIT = 1.0, 2, 7, 2      # of script 1168
WAITS = 30.0                                             # OURS: so long after the button it goes on by itself
CLEAR, DARKER, BLACK, LIGHTER = "clear", "getting darker", "black", "getting lighter"
ARRIVES, SETTLES = 10.0, 0.7                             # the black stays so long at most, and so long at least (OURS)
INJURY_SECONDS, UNSEEN_SECONDS, INJURED_FARTHER = 300.0, 10.0, 2.0


def _on(name: str) -> bool:
    return switches.on(name)


def life_on() -> bool:
    from . import downed
    return _on("ALTA_LIFE_SCRIPT") and downed.enabled()


def screen_on() -> bool:
    return life_on() and _on("ALTA_DEATH_SCREEN")


def injury_on() -> bool:
    return _on("ALTA_INJURY")


def downed_key() -> int:
    from . import downed
    return downed.GIVE_UP


def waits() -> float:
    try:
        return min(600.0, max(0.0, float(switches.text("ALTA_DEATH_WAIT"))))
    except ValueError:
        return WAITS


class Screen:
    """The death screen of one server: which of its moments has come. downed.Downed asks it while the player is dead."""

    def __init__(self) -> None:
        self.arrived = lambda: True                      # is the game at the new place? (the server sets it)
        self.forget()

    def forget(self) -> None:
        """A new player: no black, no window."""
        self.moment = 0                                  # 0 dead, 1 the window, 2 the black, 3 the button
        self.clicked = self._held = self._still = False
        self.picture, self.since = CLEAR, 0.0            # and since when
        self.fade: Chaser | None = None                  # what the game was told of it, in its own frames

    def begin(self) -> None:
        self.forget()
        self._held = True                                # Interact is still down from giving up

    def tick(self, gone: float) -> bool:
        """`gone` seconds dead. -> True when the next moment has come."""
        moment = sum(gone >= at for at in (WINDOW_AT, BLACK_AT, BUTTON_AT))
        if moment == self.moment:
            return False
        self.moment = moment
        if moment >= 2 and self.picture != DARKER:
            self.picture, self.fade = DARKER, None
        return True

    def over(self, gone: float) -> bool:
        return self.moment >= 3 and (self.clicked or gone >= BUTTON_AT + waits())

    def key(self, held: bool) -> None:
        if self.moment >= 3 and held and not self._held:
            self.clicked = True
        self._held = held

    def fresh(self, buttons):
        """The held buttons of somebody who is up, without the press of Interact that woke them up: it counts as a new one
        only after it was let go (else the same press opens, takes or mounts what is near)."""
        self._still = self._still and downed_key() in buttons
        return tuple(b for b in buttons if b != downed_key()) if self._still else buttons

    def awake(self, now: float) -> None:
        """Up again: the picture is black until the game is there, also when somebody was got up before it was."""
        self.moment, self.clicked, self._still, self._held = 0, False, self._held, False
        self.picture, self.since, self.fade = BLACK, now, None

    def light(self, now: float) -> bool:
        """After waking up. -> True when the picture has to open now, or is open."""
        gone = now - self.since
        if self.picture == BLACK and gone >= SETTLES and (self.arrived() or gone >= ARRIVES):
            log.info("[DEATH] the picture opens %.1f s after waking up", gone)
            self.picture, self.since, self.fade = LIGHTER, now, None
            return True
        if self.picture == LIGHTER and gone >= FADE + 0.2:
            self.picture, self.fade = CLEAR, None
            return True
        return False


def body_scripts(extra: str) -> str:
    """The body's script list with 45 and 1168 at its end, so that the numbers of the others stay."""
    if not life_on() or not extra:
        return extra
    from . import producer, script_state, sim
    there = {x.partition(":")[0].strip() for x in extra.split(",")}
    for number, members, bits, on, wanted in ((LIFE, LIFE_MEMBERS, LIFE_BITS, UP_BITS, True),
                                              (CURTAIN, CURTAIN_MEMBERS, CURTAIN_BITS, 0, screen_on())):
        if not wanted or str(number) in there:
            continue
        asset = sim.asset_of(number)
        shape = script_state.state_for(asset, producer.DS_SYNC_SIMULATED) if asset is not None else None
        if not shape or (shape.get("var_members"), shape.get("branch_bits")) != (members, bits):
            log.warning("[DEATH] script %d has another layout: it is left out", number)
            continue
        extra = f"{extra},{number}:{on:x}"
    return extra


def _life(state: dict, health) -> dict:
    from . import downed as d
    phase, screen = health.downed.phase, health.downed.screen
    moment = screen.moment if screen is not None and phase == d.DEAD else 0
    if phase == d.DEAD:
        bits = DEAD_BITS | (1 << WINDOW_BIT if moment >= 1 else 0) | (1 << BLACK_BIT if moment >= 2 else 0)
        if screen is None:
            bits &= ~(1 << 73)                           # nobody waits for a click: no window
    else:
        bits = DOWN_BITS if phase == d.BLEEDING else UP_BITS
    values = {**(state.get("var_values") or {}), STATE: {d.UP: 0.0, d.BLEEDING: 1.0, d.DEAD: 2.0}[phase], HEALTH: health.current,
              ALIVE: phase != d.DEAD, AWAITING: phase == d.DEAD and screen is not None, FALLING: moment >= 2, CAN_WAKE: moment >= 3}
    return dict(state, branch_value=bits, var_values=values)


def _curtain(state: dict, screen: Screen, frame: int) -> dict:
    frame = max(1, frame)
    if screen.fade is None:
        screen.fade = {CLEAR: lambda: Chaser.still(1, 0.0), DARKER: lambda: Chaser.towards(frame, 0.0, 1 / FADE, 1.0),
                       BLACK: lambda: Chaser.still(frame, 1.0),
                       LIGHTER: lambda: Chaser.towards(frame, 1.0, 1 / FADE, 0.0)}[screen.picture]()
    # The bit is the outcome of "fadeChaser > 0", so it goes off once the picture is clear.
    return dict(state, branch_value=0 if screen.picture == CLEAR else 1 << SHOWN_BIT,
                var_values={**(state.get("var_values") or {}), FADE_MEMBER: screen.fade, FADING: screen.picture in (DARKER, BLACK)})


def with_screen(health, instances: list, frame: int) -> list:
    """The body's scripts [(number, script, state)] for this frame, with 45 and 1168 as they are now. The last word on both."""
    if health.downed is None:
        return instances
    out = []
    for number, net, state in instances:
        if net == LIFE and state.get("var_members") == LIFE_MEMBERS:
            state = _life(state, health)
        elif net == CURTAIN and state.get("var_members") == CURTAIN_MEMBERS and health.downed.screen is not None:
            state = _curtain(state, health.downed.screen, frame)
        out.append((number, net, state))
    return out


def feed_click(health, body: int, instance_of, click: dict) -> bool:
    """A click in one of the game's windows: the button of the death screen? `instance_of` is the number script 45 was sent
    with. The window has one button, so its state (73) and event (OnResurrectClicked, READ) are only written down."""
    at, screen = click["NodeId"]["Data"], health.downed.screen if health.downed else None
    if screen is None or instance_of is None or (at["EntityId"], at["InstanceId"]) != (body, instance_of):
        return False
    log.info("[DEATH] the button of the death screen: state %s, %s", at.get("NodeIndex"), click.get("PulseName"))
    if screen.moment >= 3:
        screen.clicked = True
    return True


class Injury:
    """For how long the player is injured, and unseen by enemies. Times are those of health.py (time.monotonic)."""

    def __init__(self) -> None:
        self.until = self.unseen_until = 0.0
        self.farther = 1.0                               # how much farther away this death wakes them up

    def left(self, now: float | None = None) -> float:
        return max(0.0, self.until - (time.monotonic() if now is None else now))

    def fell(self, now: float) -> bool:
        """At 0 health. -> True when they were injured before: dead at once. Asked before the new injury is given."""
        if not injury_on():
            return False
        before = self.left(now) > 0
        self.farther = INJURED_FARTHER if before else 1.0
        self.until = now + INJURY_SECONDS
        return before

    def woke(self, now: float) -> None:
        self.farther, self.unseen_until = 1.0, now + UNSEEN_SECONDS

    def attacked(self) -> None:
        self.unseen_until = 0.0

    def unseen(self, now: float | None = None) -> bool:
        return (time.monotonic() if now is None else now) < self.unseen_until

    def heal(self) -> None:
        self.until = 0.0
