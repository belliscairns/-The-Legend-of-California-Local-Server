"""The Stronghold Chest and the War Chest take five seconds to open (swarm 13, round 2, worker 5).

  ALTA_BIG_CHEST_HOLD=1     these two take 5 s to open; a hit, looking or walking off breaks it off. Needs ALTA_LOOT.
  Off: a tap opens them, as before, and nothing is hung on anything. RULES ONLY: the red line is the only thing seen of it.

READ (reader/out/DR_Lib_Loot Proxy "LootDuration", loot_window.py's docstring, the wiki): 5 s for these two, being hit breaks it off. A chest
that was opened before opens at once (READ: prompts.Aim.seconds). OURS: the words, that it ends where F's reach ends, no pose and no bar.
How it stands beside the others: ALTA_HOLD_COUNTS (swarm 14, hold_bar.py) and ALTA_F_HOLD hand F on after their 0.25 s; the 5 s begin
then. With ALTA_HOLD_COUNTS a tap is enough (prompts.Aim._goes_on, READ), else they go on only while the key is really down. The Outlaw Strongbox has the same mesh and its own five seconds (lawless_events.py): it is
told apart by its table and left alone. Nothing is saved: who leaves while it opens has not opened it.
Hooks: loot.open (5: before everything) and loot.feed_input (5)."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.big_chests")

SWITCH = "ALTA_BIG_CHEST_HOLD"
SECONDS = 5.0                                            # READ
F_KEYS = frozenset((25, 47))                             # loot.KEYS
HOLD, LET_GO, HIT = "It takes five seconds to open", "Broken off: press F again", "You were hit: begin again"


def tables() -> frozenset:
    from . import bunker, loot, town_chests
    return frozenset(((loot.boxes().get(town_chests.MAIN) or {}).get("table"), bunker.WAR_CHEST)) - {None}


def needs(server, number) -> float:
    """Seconds that this box takes after F was handed on; 0 for all others. For prompts.Aim.whole."""
    box = getattr(getattr(server, "loot", None), "boxes", {}).get(number) if switches.on(SWITCH) else None
    if box is None or box.busy or box.holds is not None or box.table not in tables() or (box.locked is not None and box.locked()):
        return 0.0
    return SECONDS


class Big:
    def __init__(self, server) -> None:
        self.server, self.world, self.loot = server, server.world, server.loot
        self.tables = tables()
        self.work: tuple | None = None                   # (number, the box, the clock at which it is open)
        self.health = 0.0

    def open(self, go, number):
        """Around loot.Loot.open."""
        box = self.loot.boxes.get(number)
        if box is None or box.busy or box.holds is not None or box.table not in self.tables or (box.locked is not None and box.locked()):
            return go(number)
        if self.work is None or self.work[1] is not box:
            self.work, self.health = (number, box, self.world.clock + SECONDS), self.world.health.current
            self._say(HOLD)
            log.info("[BIG CHEST] %s (entity %d): F is held", box.name, number)
        return None

    def feed(self, go, buttons, *more, **named):
        """Around loot.Loot.feed_input: every input command."""
        out = go(buttons, *more, **named)
        if self.work is not None:
            self._look(frozenset(buttons), bool(named.get("in_window") or (len(more) > 1 and more[1])))
        return out

    def _look(self, buttons: frozenset, in_window: bool) -> None:
        number, box, ready = self.work
        thing, me, health = self.world.things.get(number), self.world.player, self.world.health
        if self.loot.boxes.get(number) is not box or thing is None or me is None or health.down or in_window:
            self.work = None
        elif health.current < self.health:
            self._broken(HIT)
        elif not buttons & F_KEYS or not self.loot.in_reach(number):
            self._broken(LET_GO)
        elif self.world.clock >= ready:
            self.work = None
            self._through(number)
        else:
            self.health = health.current                 # what is healed meanwhile is no shield for the next hit

    def _through(self, number) -> None:
        """Through the other hooks of loot.open too, past this one."""
        held, self.tables = self.tables, frozenset()
        try:
            self.loot.open(number)
        finally:
            self.tables = held

    def _broken(self, why: str) -> None:
        self.work = None
        self._say(why)

    @staticmethod
    def _say(text: str) -> None:
        from . import red_message
        red_message.say(text)


NAME = "big chests: five seconds"


def joined(server) -> Big | None:
    """ds/server.py, by name in _join_windows, at every join."""
    loot = getattr(server, "loot", None)
    if loot is None:
        return None
    from . import hooks
    if not switches.on(SWITCH):
        for name in ("open", "feed_input"):              # a kept world: the switch was on in the join before
            if isinstance(getattr(loot, name, None), hooks.Hooks):
                getattr(loot, name).remove(NAME)
        return None
    made = Big(server)
    # 5: outermost of both. Nobody else hangs on loot.open or loot.feed_input today.
    hooks.on(loot, "open").add(made.open, order=5, name=NAME, kind="around", replace=True)
    hooks.on(loot, "feed_input").add(made.feed, order=5, name=NAME, kind="around", replace=True)
    log.info("[BIG CHEST] a Stronghold Chest and a War Chest take %g s", SECONDS)
    return made
