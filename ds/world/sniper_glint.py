"""A glint at the sniper's scope while he aims at you (swarm 13, 25 December 2026). NEVER SENT to the game: off, and not before a hidden run.

  ALTA_SNIPER_GLINT=1       needs ALTA_BANDITS_FIGHT (his mind) and ALTA_BANDITS

READ, DR_AI_Carbine_Sniper part Proxy1 [0]-[3]: the effect NS_ScopeLens stands at his gun's socket "barrel_end" while he aims at somebody he
sees; AimTime is 2 s, 1.5 s for the man of tier 5. The server does not run his gun's own script with that part, so this is a stand-in:
a thing of its own (still_piece.py: recipe DR_OutroVFX, script 2530 as recorded, 5 bits and 5 variables) that carries the effect and stands
where the end of his barrel is taken to be (OURS: AHEAD and HIGH, from his eye towards the player). The form of the thing was SEEN; its
state "the effect goes on" (branch bits 0 and 1, fires.py) and this effect were not. The effect has no number in the game's
dictionary: 32101 is announced while a glint is there.
It comes with the warning of ALTA_FIGHT=sniper (the same rule: his next shot is at most AimTime away) and stays while that holds, also over
a shot; it goes when he loses sight of you or dies.
Up to four at once. Nothing is saved."""
from __future__ import annotations

import logging
import math

from .. import switches
from . import hooks

log = logging.getLogger("ds.bandits")

SWITCH, ORDER = "ALTA_SNIPER_GLINT", 62
ENTITIES, NUMBER = range(14441, 14445), 32101
EFFECT = "/Game/Alta/VFX/Weapons/Scope/NS_ScopeLens"
AHEAD, HIGH, LOOK, KEEPS = 95.0, -8.0, 0.1, 5.0          # OURS: units from his eye to the barrel's end; seconds


def on() -> bool:
    return switches.on(SWITCH)


class Glints:
    def __init__(self, fighters) -> None:
        self.them, self.world = fighters, fighters.world
        self.pieces, self.shows, self.looked, self.last = None, set(), -math.inf, -math.inf
        self.dead = False

    def hang(self) -> None:
        hooks.on(self.them, "step", "bandits.step").add(self.after, order=ORDER, name="sniper's glint", kind="after", replace=True)

    def after(self, *_args) -> None:
        now = self.world.clock
        if self.dead or 0 <= now - self.looked < LOOK:
            return
        self.looked = now
        try:
            self.look(now)
        except Exception as ex:  # noqa: BLE001 - the fight goes on
            log.warning("[BANDIT] no glint at a scope: %s: %s", type(ex).__name__, ex)
            self.dead = True

    def aims(self, mind, now: float) -> bool:
        """fight_more._snipers' rule."""
        from .fight_more import AIMS, AIMS_T5
        health = self.world.health
        if (not mind.sniper or not mind.alert or mind.phase != "fight" or now - mind.seen_at > 0.25 or mind.thing.number in self.them.combat.dead
                or self.world.things.get(mind.thing.number) is not mind.thing or health.current <= 0 or getattr(health, "down", False)):
            return False
        return mind.may_fire - now <= (AIMS_T5 if mind.name.endswith("t5") else AIMS)

    def look(self, now: float) -> None:
        from . import still_piece
        if self.pieces is None or not self.pieces.here():        # the game of a new join has none of them
            self.pieces, self.shows = still_piece.Pieces(self.world, ENTITIES), set()
        aiming = {n: m for n, m in self.them.minds.items() if self.aims(m, now)}
        for number in [n for n in self.shows if n not in aiming]:
            self.pieces.take(number)
            self.shows.discard(number)
            self.last = now
        for number, mind in aiming.items():
            if number not in self.shows and self.pieces.free():
                told = still_piece.announce(NUMBER, EFFECT)
                if told is not None and self.pieces.put(number, scripts(told), *self.place(mind)):
                    self.shows.add(number)
                    log.info("[BANDIT] a glint at the scope of %s (entity %d)", mind.name, number)
        if not self.shows and now - self.last >= KEEPS:
            still_piece.forget(NUMBER, EFFECT)
            self.last = math.inf

    def place(self, mind) -> tuple:
        eye, there = mind.eye(), self.them.combat.eye()
        far = math.dist(eye, there) or 1.0
        spot = tuple(e + AHEAD * (t - e) / far for e, t in zip(eye, there))
        return (spot[0], spot[1], spot[2] + HIGH), math.degrees(math.atan2(there[1] - eye[1], there[0] - eye[0]))


def scripts(number: int) -> list:
    """[(id, script, its state)]: script 2530 with the effect on, as fires.py makes its flames."""
    from . import still_piece
    from .fires import EFFECT as VFX, FLAME_ON
    from .inventory import AssetRef
    _id, _script, state = still_piece.quiet_root()
    return [(1, VFX, dict(state, branch_value=FLAME_ON, var_values={4: AssetRef(number)}))]


def join(combat) -> None:
    """combat.from_env, at its end; the bandits of a kept world keep it."""
    them = getattr(combat, "bandits", None)
    if not on() or them is None:
        return
    if not hasattr(them, "_home_now"):
        log.warning("[BANDIT] %s needs ALTA_BANDITS_FIGHT=1: no glint", SWITCH)
        return
    them.glints = Glints(them)
    them.glints.hang()
