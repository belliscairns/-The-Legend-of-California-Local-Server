"""The second key of a thing is told: "P picks up", "P folds it", "Z sits", "Y opens its page" (swarm 13, second round). NOT SEEN in a game.

  ALTA_SECOND_KEY=1   looking at such a thing for half a second says it as a line under the compass (red_message.say, SEEN). Off without it.

READ: the game writes a second row under "[F]" (IA_AlternateInteract Z, IA_PickUp P). The button here is script 10, whose recorded form has one
word only, and a name on it is a key of the game's own tables: words of ours cannot stand there. So it is a line of the HUD, which was SEEN.
When P is told: only while P really works. The part that owns the thing says so in its greeting ("P takes it down"), and a full box, a found
station or a chest in front say it not. Z at a fire: ALTA_SIT; then this line has both keys, and sitting.py's own hint ("Z: sit by the fire",
from 4 m) stays as it is. Y: at your own animal with the pages of horse_rules.py. Z of an animal stands on its button already ("Mount").
OURS: the words, the half second, and that one line comes again after two minutes at the soonest."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.second_key")

SWITCH = "ALTA_SECOND_KEY"
LOOKS, AGAIN = 0.5, 120.0                                # OURS, seconds

_now: "SecondKey | None" = None


def on() -> bool:
    return switches.on(SWITCH)


class SecondKey:
    """One for each join; life.Life calls step four times a second."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self._game = getattr(self.world, "things", None)
        self.seen: tuple | None = None                   # (what is in front, since when)
        self.told: dict[str, float] = {}                 # the words -> when

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    def _busy(self) -> bool:
        from . import build_menu
        s, menu = self.server, build_menu._of(self.world)
        ride = getattr(s, "riding", None)
        return bool(self.world.health.down or getattr(self.world.health.downed, "reeling", False) or getattr(s.panels, "open", None)
                    or getattr(menu, "shown", None) is not None or getattr(ride, "state", "off") != "off")

    def _placed(self) -> tuple | None:
        """(its number, what the keys do) of the placed thing in front."""
        from . import tent
        trade = getattr(self.server, "trade", None)
        if trade is None or trade.shops.near() is not None or trade.loot is not None and trade.loot.nearest(trade.yaw) is not None:
            return None                                  # the keys are for these: as trade.Trade._keys
        number = trade.placing.near()
        if number is None:
            return None
        key, words = trade.placing.up.get(number, ""), []
        if "P takes it down" in trade.placing.greeting(number):
            words.append("P folds it" if key == tent.TENT and tent.enabled() else "P picks up")
        sitter = getattr(self.server, "sitter", None)
        if sitter is not None and "campfire" in key and sitter.since is None and not sitter._horse() and sitter.near.by_fire():
            words.append("Z sits")
        return (number, ", ".join(words)) if words else None

    def _animal(self) -> tuple | None:
        from . import horse_rules, prompts
        aim, ride = getattr(self.server, "_aim", None), getattr(self.server, "riding", None)
        at = aim.sign.at[0] if aim is not None and aim.world is self.world and aim.sign.at else None
        if at is None or ride is None or ride.stable.number != at or not horse_rules.pages() or prompts.shown(self.world, at) is None:
            return None
        return (at, "Y opens its page") if ride.stable._in_reach(ride.rules["mount_reach"]) else None

    def step(self, clock: float, x: float, y: float) -> None:
        if not self.here():
            return
        what = None if self._busy() else self._animal() or self._placed()
        if what is None:
            self.seen = None
            return
        if self.seen is None or self.seen[0] != what:
            self.seen = (what, clock)
        if clock - self.seen[1] < LOOKS - 1e-6 or clock - self.told.get(what[1], -AGAIN) < AGAIN - 1e-6:
            return
        from . import red_message
        if red_message.say(what[1]):
            self.told[what[1]] = clock


def joined(server) -> "SecondKey | None":
    """HOOK: ds/server.py _join_windows, by name."""
    global _now
    before, _now = _now, None
    life = getattr(server.world, "life", None)
    if before is not None and life is not None and before in life.managers:
        life.managers.remove(before)
    if not on() or life is None:
        return None
    _now = SecondKey(server)
    life.managers.append(_now)
    return _now
