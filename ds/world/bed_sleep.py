"""Falling asleep as in the game: 2 seconds from F on, and it gets dark (swarm 14, worker 7; 25 December 2026). OFF BY DEFAULT.

  ALTA_SLEEP_HOLD=1    F at your own bed: 2 s later you sleep, also when F was let go before that. A step away, a wound or Escape in that
                       time: you do not, and the HUD says why. A short tap goes on to rest.py when the key comes up: its two seconds,
                       without the dark. Rules only, nothing new is sent. Needs ALTA_REST=1.
  ALTA_SLEEP_DARK=1    while that goes on the picture goes black within half a second, and comes back within half a second, however it ends.
                       The call is the one that opens the picture at a join (ds/join_fade.py; drawn, run 152026). Needs ALTA_JOIN_FADE.
  ALTA_SLEEP_SOUND=1   the yawn of waking up. One more sound of sound.py's kind; this one was never sent.
Off: the same bytes.

READ DR_PlayerBody_Interact.txt, states 0, 43 and 45: the key is latched ("to handle duration-interacts that you don't have to hold"), so
letting go breaks nothing off; Escape (43) and a wound (action 98) do. Until 28 December 2026 F let go after half a second did nothing here.
READ DR_Bed.txt, state 11: at a bed that is one's own Duration 2, ResetOnRelease; 12 and 13: while that goes on the procedure Sleep
runs, which has a FadeWhile with FadeTime 0.5 and the loop AAE_Bed_Sleep_Cloth_Lp; when it is complete: full health, the buff, and
AAE_VO_Player_ReactYawn. A bed that is nobody's is claimed with a press (Duration 0): that is rest.py's (no page since 28 December 2026).
OURS: the first SHORT seconds are not dark yet, because a tap is handed on. NOT HERE: the ring that fills round the key, the loop (sound.py plays
no loops), the words "Sleeping"."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.bed_sleep")

HOLD, DARK, SOUND = "ALTA_SLEEP_HOLD", "ALTA_SLEEP_DARK", "ALTA_SLEEP_SOUND"
USE = frozenset((25, 47))                                # F, as trade.py
SECONDS, FADE = 2.0, 0.5                                 # READ
SHORT = 0.3                                              # OURS: a key that was down for less was a tap (a finger's tap is 0.11 to 0.19 s)
ESCAPE = 31                                              # IA_Cancel, as prompts.py
STEP = 60.0                                              # OURS, units: so far one may drift and still sleep
YAWN = "AAE_VO_Player_ReactYawn"


class Sleeper:
    """One for each world of a server."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.down = True                                 # a key that is down at the join was not pressed for this
        self.bed = self.since = self.at = self.going = None
        self.mine = False                                # this press is ours until the key comes up
        self.black = False

    def bed_for(self) -> int | None:
        """The own bed F is for, by the order in which trade.py asks: a chest, a shopkeeper, then what the player put up."""
        from . import rest
        me, trade = rest.now(), getattr(self.server, "trade", None)
        if me is None or trade is None or me.going is not None:
            return None
        loot = getattr(self.server, "loot", None)
        if loot is not None and loot.nearest(trade.yaw) is not None or trade.shops.near() is not None:
            return None
        number, aimed = trade.placing.near(), getattr(self.world, "aimed", None)
        if aimed is not None and aimed != number or not me.is_bed(number) or not me.mine(number):
            return None
        return number

    def feed(self, buttons, yaw: float, blocked: bool):
        was, self.down = self.down, bool(USE.intersection(buttons))
        rest_of = [b for b in buttons if b not in USE]
        if self.bed is not None:
            if blocked or self.world.player is None:
                self.stop()
                return buttons
            if not self.down and self.going is None and self.world.clock - self.since < SHORT:     # a tap goes on to the others now
                self.stop()
                self.mine = False
                return [*rest_of, 25]
            self.mine = self.down                        # let go later than that: it goes on by itself (READ, "Latched")
            self.held(ESCAPE in buttons)
            return rest_of
        if not self.down:
            self.mine = False
            return buttons
        if self.mine:
            return rest_of
        if was or blocked or self.world.player is None:
            return buttons
        trade = getattr(self.server, "trade", None)
        if trade is not None:
            trade.yaw = yaw                              # it is told after this one; the bed is looked for where he looks now
        bed = self.bed_for()
        if bed is None:
            return buttons
        self.bed, self.since, self.at, self.mine = bed, self.world.clock, tuple(self.world.player.position), True
        return rest_of

    def held(self, escape: bool = False) -> None:
        """F is still down at the bed, or was let go and what it began goes on."""
        from . import red_message, rest
        me, clock, health = rest.now(), self.world.clock, getattr(self.world, "health", None)
        if self.going is None:
            if clock - self.since < SHORT:
                return
            self.going = {"bed": self.bed, "health": getattr(health, "current", 0.0)}
            if me is None:
                self.stop()
                return
            me.going = self.going
            self.dark(True)
            if not self.black:                           # nothing else would show that it began
                red_message.say(rest.LIE_DOWN, calm=True)
            self.world.at(self.since + SECONDS + 1.0, lambda going=self.going: self.stop() if self.going is going else None)
        hurt = health is not None and health.current < self.going["health"] - 1e-6
        there = me is not None and me.is_bed(self.bed)
        if escape or hurt or not there or math.dist(self.at, self.world.player.position) > STEP:
            self.stop()
            if me is not None and not escape:            # Escape was his own wish
                me.not_slept("you were hurt" if hurt else "you left the bed" if there else "this bed is not there any more")
        elif clock - self.since >= SECONDS - 1e-6:
            going, before = self.going, me.left
            me._slept(going)                             # rest.py: the health, Well Rested and the words for it, or why not
            self.going = None
            self.stop()
            if me.left > 0 and me.left != before:
                if switches.on(SOUND):
                    from . import sound
                    sound.play(self.world, YAWN)

    def stop(self) -> None:
        """It ended, however: nobody lies there and the picture is back."""
        from . import rest
        if self.going is not None and rest._now is not None and rest._now.going is self.going:
            rest._now.going = None
        self.bed = self.going = None
        self.dark(False)

    def dark(self, black: bool) -> None:
        if black == self.black or black and not switches.on(DARK):
            return
        fade = getattr(self.server, "join_fade", None)
        if fade is None or not fade.open:                # no picture of a join that is open: there is no call to send
            self.black = False
            return
        self.black = True                                # also when the sending fails halfway: then the light is sent once more
        try:
            fade._send(0.0 if black else 1.0, 1.0 if black else 0.0, FADE, black)
            self.black = black
        except Exception as ex:  # noqa: BLE001 - asleep without the dark
            log.warning("[SLEEP] no %s: %s: %s", "dark" if black else "light", type(ex).__name__, ex)
            if not black:                                # nobody stays in the dark
                self.world.at(self.world.clock + FADE, lambda: self.dark(False) if self.going is None else None)


def feed_input(server, buttons, yaw: float, blocked: bool):
    """HOOK: ds/server.py, after prompts.aim. The very same buttons without ALTA_SLEEP_HOLD. Never raises."""
    if not switches.on(HOLD) or getattr(server, "world", None) is None:
        return buttons
    me = server.__dict__.get("_sleeper")
    try:
        if me is None or me.world is not server.world or me.things is not server.world.things:
            if me is not None:
                me.stop()                                # another world: what the one before made dark is light again
            me = server._sleeper = Sleeper(server)
            me.things = server.world.things
        return me.feed(buttons, (yaw + 180.0) % 360.0 - 180.0, blocked)
    except Exception:  # noqa: BLE001 - the player's keys come first, and nobody stays in the dark
        log.exception("[SLEEP] an input could not be read")
        if me is not None:
            me.stop()
        return buttons
