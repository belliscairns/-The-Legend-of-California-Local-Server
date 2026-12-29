"""The player's health, kept by the server, and fall damage worked out from the positions the game reports.

The game reports its camera about every 0.25 s of ITS time (ServerSetSpectatorLocation). When the machine is
busy several reports arrive together, so a report never counts as less than REPORT_SECONDS. SEEN in run
20261222-013652: a fall speeds up by about 98 units per report, which is a gravity of about 1570 units/s2.

What is known and what is not:
- 100 base health, wounded below 50 %, critical below 25 %: community figures passed on by the owner.
- Fall damage is the game's own curve, READ from its asset C_FallDamage: landing speed in, share of the health out.
  The movement script (DR_CharacterMover, states 76 to 79) samples it with LandingSpeed and deals the result as damage.
  That the result is a share of the maximum (1 = all) and not health points is INFERRED: the damage call has an
  "Amount (Percent)" input, and as points a deadly fall would cost 1 health.
- At 0 health goes back to full after DOWN_SECONDS. With ALTA_DOWNED=1 the player bleeds out instead, see downed.py.
- Where they come back: with ALTA_RESPAWN (respawn.py) `on_respawn` is called when the time dead is over
  (sim.Simulation.respawn: full health, at another place); without it they get up where they lie.
- With ALTA_PLAYER_DEATH=1 there is no refill: at 0 the player is dead (`dead`, `down`), `on_died` is called once, and
  RESPAWN_SECONDS later `on_respawn`, at the start place unless ALTA_RESPAWN says otherwise. With
  ALTA_DOWNED=1 as well, the bleeding and the time dead of downed.py come first and end in the same respawn.
"""
from __future__ import annotations

import logging
import os
import time

from .. import switches

log = logging.getLogger("ds.health")

MAX_HEALTH = 100.0
WOUNDED_BELOW = 0.50
CRITICAL_BELOW = 0.25
REPORT_SECONDS = 0.25
GRAVITY = 1568.0             # units/s2: 1.6 times the engine's 980, fits every recorded fall
SPEED_UP = (75.0, 125.0)     # units a step grows per report in free fall (98 is exact); a slope does not keep that up
FALL_DAMAGE = ((0.0, 0.0), (1000.0, 0.0), (1800.0, 0.5), (2100.0, 1.0), (2600.0, 2.0), (5000.0, 10.0))
MAX_STEP = 400.0             # sideways units in one report: more is the view being moved, not the player
DOWN_SECONDS = 5.0
# READ from DR_IReviveDefault (bar 30 s, Give Up held 3 s) and DR_HealthDeathReive_Common (the way back opens 5 s after).
BLEED_SECONDS, GIVE_UP_SECONDS, DEAD_SECONDS = 30.0, 3.0, 5.0
RESPAWN_SECONDS = DEAD_SECONDS       # ALTA_PLAYER_DEATH: dead for the same 5 s (READ, see above) before the way back


def death_enabled() -> bool:
    return switches.on("ALTA_PLAYER_DEATH")


def fall_damage(speed: float, maximum: float = MAX_HEALTH) -> float:
    """Health lost by landing at this speed (units/s): the game's curve, straight lines between its points."""
    for (x0, y0), (x1, y1) in zip(FALL_DAMAGE, FALL_DAMAGE[1:]):
        if speed <= x1:
            return round(min(1.0, y0 + (y1 - y0) * (speed - x0) / (x1 - x0)) * maximum, 1)
    return maximum


class FallWatch:
    """feed(location, now) returns the landing speed (units/s) when the player lands after a free fall, else None.

    The reports are too far apart to see the landing speed itself, and 0.23 to 0.33 s apart in game time, so a step is
    only used to tell a fall from a slope. The speed comes from the height: v^2 = v0^2 + 2 g (top - ground), with v0
    the speed down (a slope) before the player began to speed up. SEEN run 022845: a drop of 700 gives 1500."""

    def __init__(self) -> None:
        self._last: tuple | None = None
        self._reset()

    def _reset(self, z: float = 0.0) -> None:
        self._down = 0.0                     # the last step down
        self._top, self._before = z, 0.0     # height and speed down where the speeding up began
        self._falling = False
        self._ended: float | None = None     # height at the end of a step that may have been the landing

    def feed(self, location, now: float) -> float | None:
        x, y, z = location
        last, self._last = self._last, (x, y, z, now)
        if last is None or (x, y, z) == (0.0, 0.0, 0.0) or last[:3] == (0.0, 0.0, 0.0):
            self._reset(z)
            return None
        reports = max(round((now - last[3]) / REPORT_SECONDS), 1)        # they arrive unevenly: whole reports only
        if ((x - last[0]) ** 2 + (y - last[1]) ** 2) ** 0.5 > MAX_STEP * reports:
            self._reset(z)
            return None
        down = (last[2] - z) / reports
        before, self._down = self._down, down
        faster = down - before
        if not self._falling and (faster < 15.0 or before <= 0.0):       # not speeding up yet: a fall can only start here
            self._top, self._before = last[2], max(before, 0.0) / REPORT_SECONDS
        if SPEED_UP[0] <= faster <= SPEED_UP[1] and down > 0.0:
            self._falling, self._ended = True, None
            return None
        if not self._falling:
            return None
        if faster > 0.0 and self._ended is None:     # landed late in this step, or an uneven report: the next one tells
            self._ended = z
            return None
        ground = min(z, last[2]) if self._ended is None else self._ended
        speed = (self._before ** 2 + 2 * GRAVITY * max(self._top - ground, 0.0)) ** 0.5
        self._falling, self._ended = False, None
        return speed


def below(current: float, line: float) -> bool:
    """Is this health under the line of "wounded" or "badly hurt"? In the game the line itself counts (READ
    DR_Component_Health [11][12]: <=), and component_branch below has always said so: the word "wounded_edge"."""
    from . import game_numbers
    return current <= line if game_numbers.on("wounded_edge") else current < line


class PlayerHealth:
    def __init__(self, maximum: float = MAX_HEALTH, current: float | None = None) -> None:
        self.maximum = float(maximum)
        self.current = self.maximum if current is None else float(current)
        self.starting = self.current         # what a new join begins with
        self.deaths = 0
        self.version = 0                     # goes up with every change: the server sends when it moved
        self.rises = 0                       # how many of those were only health that came back (see waits)
        self.hits = 0                        # how often damage took health (hurt_door.py); starving is no damage
        self.falls = FallWatch()
        self._down_at: float | None = None
        self.death = death_enabled()         # ALTA_PLAYER_DEATH: dead at 0 and a respawn, in place of the refill
        self._dead_at: float | None = None
        self.on_died = None                  # called once for each death (sim.Simulation sets both)
        self.on_respawn = None               # called when the time dead is over; None: full health where they are
        self.door = None                     # the world's one door for hurting (sim.Simulation.hurt); None: no world
        from . import downed, respawn
        from . import death
        self.injury = death.Injury()         # ALTA_INJURY; and the seconds enemies leave somebody alone who woke up
        self.waking = respawn.mode() or (respawn.START if self.death else "")      # where they come back; "": where they lie
        self.downed = downed.Downed(downed.bleed_seconds(BLEED_SECONDS), GIVE_UP_SECONDS, DEAD_SECONDS) if downed.enabled() else None
        # Test switch: ALTA_HEALTH_HIT="60@14" takes 60 health 14 s after the first real position report;
        # "60@14,40@17" also 40 more 3 s later.
        hits = [h.partition("@") for h in switches.text("ALTA_HEALTH_HIT").split(",") if h.strip()]
        self._hits_wanted = sorted((float(after or 10), float(hit)) for hit, _, after in hits)
        self._test_hits = list(self._hits_wanted)
        self._test_from: float | None = None

    def new_join(self) -> None:
        """The next player: the health a join begins with, and the test switch's hits all still to come."""
        self.restore(self.starting)
        if self.downed:
            self.downed.getting_up = False   # the last player left while lying there: this one does not get up
            if self.downed.screen is not None:
                self.downed.screen.forget()
        self.injury.__init__()
        self._test_hits, self._test_from = list(self._hits_wanted), None

    @property
    def wounded(self) -> bool:
        from . import body_rules                                     # ALTA_BODY=edge: exactly on the line too, as `below` can say
        return below(self.current, self.maximum * WOUNDED_BELOW) or body_rules.at_edge(self.current, self.maximum * WOUNDED_BELOW)

    @property
    def critical(self) -> bool:
        from . import body_rules
        return below(self.current, self.maximum * CRITICAL_BELOW) or body_rules.at_edge(self.current, self.maximum * CRITICAL_BELOW)

    @property
    def down(self) -> bool:
        """Bleeding out or dead (ALTA_DOWNED): the hands do nothing. False as long as that is switched off."""
        return (self.downed is not None and self.downed.down) or self._dead_at is not None

    @property
    def dead(self) -> bool:
        """At 0 and waiting for the respawn (ALTA_PLAYER_DEATH). False as long as that is switched off."""
        return self._dead_at is not None

    def damage(self, amount: float, why: str, now: float | None = None) -> None:
        if amount <= 0 or self.current <= 0:
            from . import finish_off                     # ALTA_FINISH_OFF: who is down can be finished off
            finish_off.hurt(self, amount, why, now)
            return
        self.current = max(0.0, round(self.current - amount, 1))
        self.version += 1
        if self.current == 0:
            self.deaths += 1
            now = time.monotonic() if now is None else now
            injured = self.injury.fell(now)
            if self.downed:
                self.downed.fall(now)
                if injured:
                    self.downed.die(now, "injured before")
            elif self.death:
                self._dead_at = now
            else:
                self._down_at = now
            if self.death and self.on_died is not None:
                try:
                    self.on_died()
                except Exception as ex:  # noqa: BLE001 - whoever listens must not stop the health
                    log.error("[HEALTH] a listener to the death failed: %s: %s", type(ex).__name__, ex)
        log.info("[HEALTH] -%g (%s): %g of %g%s", amount, why, self.current, self.maximum,
                 " (down)" if not self.current else " (critical)" if self.critical
                 else " (wounded)" if self.wounded else "")

    def _hurt(self, amount: float, why: str, kind: str, now: float | None = None) -> None:
        """What this file itself takes (a fall, the test switch): through the world's door when there is a world."""
        if self.door is not None:
            self.door(amount, why, kind, now)
        else:
            self.damage(amount, why, now)

    def heal(self, amount: float) -> None:
        after = min(self.maximum, self.current + amount)
        if amount > 0 and self.current > 0 and after != self.current:
            self.current = after
            self.version += 1
            self.rises += 1

    # ALTA_HEAL_EVERY=0.25 (off unless set): seconds between two messages that say only that more health came back. 0 = every step of it.
    # MEASURED in run 20261226-232043: 15 health a second in steps of half a one, each of them with all data of the player (170,000 bits).
    def waits(self, told: tuple, frames: int) -> bool:
        """`told`: (version, rises) when the game heard of it last, so many frames ago. Has nothing happened since then but that some health came
        back? That can wait a little. Not when it is full now, and never a hit."""
        try:
            every = switches.number("ALTA_HEAL_EVERY", 0)
        except ValueError:                   # a typing mistake: as if it were not set
            every = 0.0
        return (0 < self.version - told[0] == self.rises - told[1] and self.current < self.maximum and frames < every * 62.5)

    def restore(self, current: float | None = None) -> None:
        """Back on their feet: full health, or the given number."""
        self.current, self._down_at = self.maximum if current is None else float(current), None
        self._dead_at = None
        self.falls = FallWatch()
        self.version += 1
        if self.downed and self.current > 0:
            self.downed.stand()

    def feed_input(self, buttons, now: float | None = None) -> None:
        """The held button bits of one input command: Give Up, while bleeding out."""
        if self.downed:
            before = self.downed.version
            self.downed.feed_input(buttons, now)
            self.version += self.downed.version != before
            self.tick(now)

    def tick(self, now: float | None = None) -> None:
        """Ends the bleeding, and the time dead, when they are over."""
        if self.downed and self.downed.recovering and self.downed.rules.up(self.downed, time.monotonic() if now is None else now):
            return                                                   # ALTA_BODY=wolf: up again by themselves
        if self.downed:
            before = self.downed.version
            if self.downed.tick(now):
                self._back()
            else:
                self.version += self.downed.version != before
        if self._dead_at is not None:
            now = time.monotonic() if now is None else now
            if now - self._dead_at >= RESPAWN_SECONDS:
                self._back()

    def _back(self) -> None:
        """The time down or dead is over: they wake up somewhere else (`waking`), or have full health where they are."""
        if self.waking and self.on_respawn is not None:
            self.on_respawn()
            log.info("[HEALTH] respawned with %g", self.current)
        else:
            self.restore()

    def feed_location(self, location, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        falls = self.falls
        self.tick(now)
        if self._down_at is not None and now - self._down_at >= DOWN_SECONDS:
            if self.waking and self.on_respawn is not None:
                self._back()
            else:
                self._down_at, self.current = None, self.maximum
                self.version += 1
            log.info("[HEALTH] back to %g", self.current)
        if self.waking and self.falls is not falls:
            return                           # they woke up somewhere else just now: this is still the old place
        if self._test_hits and tuple(location) != (0.0, 0.0, 0.0):
            self._test_from = now if self._test_from is None else self._test_from
            if now - self._test_from >= self._test_hits[0][0]:
                self._hurt(self._test_hits.pop(0)[1], "ALTA_HEALTH_HIT", "test", now)
        from . import glider                                         # ALTA_GLIDER: who glides lands softly
        speed = glider.seen(self, location, self.falls.feed(location, now))
        from . import ladders                                        # ALTA_LADDER_SLIDE: on a ladder a slide is no fall
        speed = ladders.seen(self, location, speed, now)
        from . import swimming                                       # ALTA_SWIM: a leap into the sea is no fall; the breath
        speed = swimming.seen(self, location, speed)
        if speed is not None and speed >= 700.0:                     # less is a hop: nothing to tell
            fell = speed * speed / (2 * GRAVITY) / 100.0
            log.info("[HEALTH] landed at %.0f units/s, a fall of about %.1f m", speed, fell)
            from . import saddle                                     # ALTA_RIDE: the horse takes its part
            self._hurt(saddle.fallen(self, fall_damage(speed, self.maximum)), f"fell {fell:.1f} m", "fall", now)

    def hud_values(self) -> dict:
        """{member: value} for the HUD script (279, Simulated type, 42 members)."""
        from .vitals import HUD_HEALTH_SIM as m
        return {m["HealthBase"]: self.maximum, m["HealthCurrent"]: self.current, m["HealthMax"]: self.maximum,
                m["isGravelyWounded"]: self.critical, m["isWounded"]: self.wounded}


def live_values(netid: int, state: dict, health: PlayerHealth) -> dict:
    """{member: value} that change with health, for one of the body's script instances; {} for the others."""
    from . import vitals
    members = state.get("var_members", 0)
    if netid == vitals.HUD_NETID and members == vitals.HUD_SIM_MEMBERS:
        return health.hud_values()
    if netid == vitals.HEALTH_NETID:
        return vitals.health_var_values(members, health.current)
    if netid == vitals.COMPONENT_HEALTH_NETID:
        return component_values(members, health)
    return {}


def component_values(members: int, health: PlayerHealth) -> dict:
    """DR_Component_Health (34), Simulated mode. This is what the health bar follows (READ, HUD states 43, 44 and
    54 to 56): the HUD script asks the body for ITF_IHealth and overwrites its own copies with the answer."""
    from . import vitals
    table = vitals.COMPONENT_HEALTH_VARS
    if members == sum(1 for v in table if v[2] & 4):
        number = vitals.sim_wire_member
    elif members == len(table):
        number = vitals.sim_member
    else:
        return {}
    named = {"HealthCurrent": health.current, "HealthCurrentPercent": health.current / health.maximum,
             "HealthMax": health.maximum, "HealthMaxFinal": health.maximum, "HealthMaxFinalPrev": health.maximum,
             "Threshold_Critical": health.maximum * CRITICAL_BELOW, "Threshold_CriticalPercent": CRITICAL_BELOW,
             "Threshold_Wounded": health.maximum * WOUNDED_BELOW, "Threshold_WoundedPercent": WOUNDED_BELOW,
             "Initialized": True}
    return {number(table, name): value for name, value in named.items()}


def component_branch(health: PlayerHealth) -> int:
    """Branch bits of DR_Component_Health (34; READ from its runtime, emulator_out/ghidra/out/step6/h3healthcomp):
    bit 4 = Condition 7, Initialized: opens the states that publish health as ITF_IHealth; bit 6 = Condition 10,
    above the wounded threshold; bit 7 = Condition 11, at or below it; bit 8 = Condition 12, at or below the
    critical one. The last three switch the interface's links 1, 2 and 3 on (state 9)."""
    bits = 1 << 4
    bits |= 1 << 6 if health.current > health.maximum * WOUNDED_BELOW else 1 << 7
    if health.current <= health.maximum * CRITICAL_BELOW:
        bits |= 1 << 8
    return bits


def live_state(netid: int, state: dict, health: PlayerHealth) -> dict | None:
    """The script instance's state with the present health in it (variables, and 34's branch bits); None when
    this script has nothing to do with health."""
    from . import vitals
    values = live_values(netid, state, health)
    if not values:
        return None
    new = dict(state, var_values={**(state.get("var_values") or {}), **values})
    if netid == vitals.COMPONENT_HEALTH_NETID:
        new["branch_value"] = component_branch(health)
    return new
