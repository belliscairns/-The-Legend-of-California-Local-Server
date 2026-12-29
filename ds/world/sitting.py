"""Sitting by the fire and on benches. Switch: ALTA_SIT=1. Off: no key means anything more and nothing is sent.

READ DR_Campfire (emulator_out/swarm4/game-side/reader/out): the other key at a burning campfire (Z, IA_AlternateInteract; the text SitAtFire)
sits down with the emote Sit Down and, pressed again, ends it; walking, a hurt, falling down end it too. "Cozy Fire" has no time
while one is within 4 m of the fire (buffs.py has that). Sitting banks time for the way: the first second makes it 61 s, each
second after it adds 10, 20 minutes at most. Away from the fire it runs down, and it stands still while the player is away.
Its comfort (20) counts as long (rest.py).

THE BODY sits only where the game's emotes are on (ALTA_EMOTES=play, a form that was NEVER SENT: a switch and a hidden run of its own).
Without them the rule holds, a red line says "You sit by the fire", and the body stands. READ: a bench is another form (the seat
of a horse, DR_Component_MountableObject 1075, never sent for furniture). In its place F at a bench plays the same emote, on
the spot: OURS. Without the emotes a bench says what it said before.
OURS: the red lines, and that Z stays the horse's when a horse is in reach, or a stable keeper who sells one.
Saved with the character: the banked time. HOOKS: server.py joins it by name and calls feed_input; building.use asks seat()."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.sitting")

SWITCH = "ALTA_SIT"
KEY, FIRE, AIM, JUMP = 26, 0, 1, 20                      # button bits, input_actions.json
AT_FIRST, A_SECOND, MOST = 61.0, 10.0, 1200.0            # READ
LOOK, HINT_AGAIN = 0.5, 120.0                            # OURS, seconds
EMOTE = "SitDown"


def enabled() -> bool:
    return switches.on(SWITCH)


class Sitter:
    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self._game = getattr(self.world, "things", None)
        self.since: float | None = None                  # sits by a fire since then (the world's clock)
        self.left = 0.0                                  # banked seconds of Cozy Fire
        self._health, self._last, self._hinted = 0.0, self.world.clock, -HINT_AGAIN
        self._held: frozenset = frozenset()
        from . import buffs
        self.near = buffs.Buffs(server)                  # only asked whether a burning fire is near: shows nothing
        self._told = False                               # the sign on the screen is ours

    def here(self) -> bool:
        return getattr(self.server, "sitter", None) is self and self._game is getattr(self.world, "things", None)

    def _camps(self):
        """fires.py's list of the camps' fire places (ALTA_SCENERY_LIFE=1); None without the switch."""
        from . import fires
        return getattr(fires._now, "life", None) if fires._now is not None and fires._now.here() else None

    def by_fire(self) -> bool:
        camps = self._camps()
        return self.near.by_fire() or (camps is not None and camps.near())

    def _horse(self) -> bool:
        """Z is the horse's: one is ridden, in reach, or for sale here."""
        ride = getattr(self.server, "riding", None)
        if ride is None:
            return False
        if getattr(ride, "state", "off") != "off":
            return True
        stable = ride.stable
        if stable.animal is None:
            game = getattr(self.server, "gameplay", None)
            return game is not None and getattr(self.server, "trade", None) is not None and game.stable_here() is not None
        return stable.number is not None and bool(stable._in_reach(ride.rules["mount_reach"]))

    # -- the keys --
    def feed_input(self, buttons, walks: bool, blocked: bool) -> None:
        held = frozenset(buttons)
        pressed, self._held = held - self._held, held
        if self.since is not None and (walks or blocked or pressed & {KEY, FIRE, AIM, JUMP}):
            self.stand("a key")
        elif KEY in pressed and not blocked and not walks and self.world.player is not None and not self._horse() and self.by_fire():
            self.sit()

    def sit(self) -> None:
        from . import red_message
        self.since, self._health = self.world.clock, self.world.health.current
        if not _emote():
            red_message.say("You sit by the fire")
        log.info("[SIT] by the fire, %.0f s banked", self.left)

    def stand(self, why: str) -> None:
        self.since = None
        from . import emotes
        playing = emotes._live()
        if playing is not None and playing.playing == EMOTE:
            playing.stop(why)
        log.info("[SIT] gets up (%s), %.0f s banked", why, self.left)

    # -- the time --
    def look(self) -> None:
        if not self.here():
            return
        now = self.world.clock
        gone, self._last = max(0.0, now - self._last), now
        self.world.at(now + LOOK, self.look)
        fire, health = self.by_fire(), self.world.health
        if self.since is not None and (not fire or health.down or health.current < self._health - 1e-6):
            self.stand("no fire" if not fire else "hurt")
        if self.since is not None:
            self._health = health.current
            sat = now - self.since
            if sat >= 1.0 - 1e-6:
                self.left = max(self.left, AT_FIRST) if sat - gone < 1.0 - 1e-6 else min(MOST, self.left + A_SECOND * gone)
        elif fire:
            self._hint(now)
        elif self.left > 0:
            self.left = max(0.0, self.left - gone)
        self._tell()

    def _tell(self) -> None:
        """The sign on the HUD and the comfort: while the fire is near both have it without a time already."""
        from . import buffs, rest
        camps = self._camps()
        if camps is not None:                            # its sign has no time while the fire is near, and it is not ours to take away
            near = camps.near()
            keep, mine = near or self.left > 0, self._told
            self._told = keep
            for there in (buffs._now, rest._now.body if rest._now is not None else None):
                if there is not None and keep:
                    there.give("fire", 0.0 if near else self.left)
                elif there is not None and mine:
                    there.take("fire")
            return
        for there in (buffs._now, rest._now.body if rest._now is not None else None):
            if there is not None and self.left > 0:
                there.give("fire", self.left)
            elif there is not None:
                there.take("fire")

    def _hint(self, now: float) -> None:
        if now - self._hinted >= HINT_AGAIN and not self._horse() and not self.world.health.down:
            self._hinted = now
            from . import red_message
            red_message.say("Z: sit by the fire")

    # -- saving --
    def dump(self) -> dict:
        return {"fire": round(self.left, 1)}

    def load(self, saved) -> None:
        left = float(saved.get("fire") or 0.0) if isinstance(saved, dict) else 0.0
        self.left = min(MOST, max(0.0, left)) if math.isfinite(left) else 0.0


def _emote() -> bool:
    from . import emotes
    there = emotes._live()
    if there is None:
        return False
    there.play(EMOTE)
    return there.playing == EMOTE


# --- the hooks ------------------------------------------------------------------------------------------------------------
def joined(server) -> Sitter | None:
    """HOOK ds/server.py, by name, after "buffs", "rest" and "emotes"."""
    server.sitter = None
    if not enabled():
        return None
    from . import progress_save
    me = server.sitter = Sitter(server)
    progress_save.keep(progress_save.character_register(server), "sitting", me.dump, me.load)
    server.world.at(server.world.clock + LOOK, me.look)
    log.info("[SIT] on")
    return me


def feed_input(server, buttons, walks: bool, blocked: bool) -> None:
    """HOOK ds/server.py, with every input command. Never raises."""
    me = getattr(server, "sitter", None)
    if me is not None:
        try:
            me.feed_input(buttons, walks, blocked)
        except Exception:  # noqa: BLE001 - the player's other keys come first
            log.exception("[SIT] a key could not be answered")


def seat(name: str) -> str | None:
    """HOOK building.use: F at a chair or a bench. None: as before."""
    return f"{name}: you sit down." if enabled() and _emote() else None
