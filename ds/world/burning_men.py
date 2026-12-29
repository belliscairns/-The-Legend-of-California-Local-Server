"""A bandit on fire does not fight: the word "burn" of ALTA_BANDIT_TACTICS (swarm 13, 25 December 2026).
NOT SEEN in the game. Needs ALTA_BANDITS_FIGHT and the fire bomb (ALTA_THROW). No new clip, script or number.

READ, DR_AIBehavior_OnFire (reader/out, script 9239): the behaviour is chosen anew every 3 s while he burns. One time of three he burns
where he stands, else he runs: to a new place at least every 2 s, 10 to 30 m from himself and 5 to 20 m from where it began. A second
after the fire is out he chooses what to do like anybody. So he neither aims nor shoots.
SEEN (as clips, not for this): the hard flinches, which stand here for the game's clips of burning. Those have names
(CLP_CHAR_AI_HitReacts_OnFire_Loop, _Moving_Loop) but were never sent and their lengths are not known: not used.
OURS: the voice. The damage comes four times a second and each time he gave the short cry of a light hit. Now he gives the cry of a hard
one every two seconds. Which words the game itself plays for it was not found."""
from __future__ import annotations

import logging
import math

from . import hooks

log = logging.getLogger("ds.bandit_tactics")

WORD, ORDER = "burn", 52
ASKED, STANDS = 3.0, 0.33                                # READ
NEW_PLACE, FROM_HIM, FROM_START = 2.0, (1_000.0, 3_000.0), (500.0, 2_000.0)      # READ
AFTER, NEAR = 1.0, 150.0                                 # READ; OURS: so near he is there
CRIES = 2.0                                              # OURS
TRIES = 12
_now = None                                              # the Burning of the newest join


class Fire:
    def __init__(self, mind, now: float) -> None:
        self.mind, self.start = mind, tuple(mind.thing.place[:2])
        self.last, self.asks, self.stands = now, now, False
        self.goal, self.since = None, 0.0


class Burning:
    def __init__(self, fighters, rng, throwing=None) -> None:
        self.them, self.world, self.rng = fighters, fighters.world, rng
        self.throwing = throwing                         # None: the one of the newest join
        self.fires: dict = {}                            # number -> Fire
        self.cries: dict = {}                            # number -> when he may cry again

    def hang(self) -> None:
        global _now
        hooks.on(self.them, "_live", "bandits._live").add(self.live, order=ORDER, name="burning", kind="around", replace=True)
        _now = self

    def _table(self) -> dict:
        from . import throwing
        t = self.throwing or throwing._joined
        return t.burning if t is not None and t.world is self.world else {}

    def burns(self, number: int) -> bool:
        return self._table().get(number, (-math.inf,))[0] > self.world.clock

    def live(self, go, mind, dt: float, now: float, down: bool = False) -> None:
        number, fire = mind.thing.number, self.fires.get(mind.thing.number)
        if fire is not None and fire.mind is not mind:
            fire = self.fires.pop(number) and None
        if self.burns(number):
            if fire is None:
                fire = self.fires[number] = self._begins(mind, now)
            fire.last = now
        elif fire is None:
            return go(mind, dt, now, down)
        elif now - fire.last >= AFTER:
            self._ends(mind, now)
            return go(mind, dt, now, down)
        mind.may_fire = max(mind.may_fire, now + AFTER)
        frame = self.them._frame()
        if mind.thing.entity.stance.busy(frame):         # he jerks from a hit
            return None
        legs = self.them._legs(mind, frame)
        if legs is None:                                 # nobody knows how he moves: he only holds his fire
            return go(mind, dt, now, down)
        legs.step(dt, frame, self._about(fire, mind, legs, now))
        return None

    def _begins(self, mind, now: float) -> Fire:
        if not mind.alert:
            self.them.rouse(mind, "is hit")
        tactics = getattr(self.them, "tactics", None)
        if tactics is not None:
            tactics.states.pop(mind.thing.number, None)  # his cover, his charge: all forgotten
        if mind.legs is not None:
            mind.legs.acts = []
            if mind.legs.doing == "act":                 # what he was loading falls from his hands
                mind.legs._stop()
        mind.goal_since = mind.steers = None
        log.info("[BANDIT] %s (entity %d) is on fire and stops fighting", mind.name, mind.thing.number)
        return Fire(mind, now)

    def _ends(self, mind, now: float) -> None:
        self.fires.pop(mind.thing.number, None)
        mind.goal_since = mind.steers = mind.close_since = None
        mind.runs_to, mind.runs_until = math.inf, now
        mind.move_at = mind.aims_from = now
        mind.aimed = 0.0
        if mind.legs is not None:
            mind.legs.acts = mind.legs.acts[:1]
            mind.legs.halt()
        log.info("[BANDIT] %s (entity %d) does not burn any more", mind.name, mind.thing.number)

    def _about(self, fire: Fire, mind, legs, now: float) -> float:
        """What he does -> the direction for his legs."""
        if now >= fire.asks:
            fire.asks, fire.stands, fire.goal = now + ASKED, self.rng.random() < STANDS, None
        if legs.doing == "act":
            return mind.yaw
        if not fire.stands and legs.ground is not None and not mind.sniper:
            if fire.goal is None or now - fire.since >= NEW_PLACE or math.dist(mind.thing.place[:2], fire.goal) <= NEAR:
                fire.goal, fire.since = self._place(fire, mind) or fire.goal, now
                mind.goal_since = mind.steers = None
            if fire.goal is not None:
                turn = self.them._steer(mind, fire.goal, now)
                if turn is not None:
                    return self.them._run_or_turn(legs, mind, turn)
                fire.goal = None
        legs.halt()
        if legs.still:                                   # he burns where he stands
            from .combat import FLINCHES
            stance = mind.gun if mind.gun in FLINCHES else "carbine"
            clip, seconds = self.rng.choice(FLINCHES[stance][1])
            legs.act([({"clip": clip, "seconds": seconds}, seconds, 0.0)])
        return mind.yaw

    def _place(self, fire: Fire, mind) -> tuple | None:
        x, y, _ = mind.thing.place
        for _ in range(TRIES):
            far, a = self.rng.uniform(*FROM_HIM), self.rng.uniform(0.0, math.tau)
            p = x + far * math.cos(a), y + far * math.sin(a)
            if FROM_START[0] <= math.dist(p, fire.start) <= FROM_START[1] and self.them._inside(mind, p) and self.them.land.usable(*p):
                return p
        return None


def cries(world, thing, weapon: str, dead: bool) -> bool:
    """HOOK sound.struck: True when this hit is only his burning, and its cry was given here or is not due yet."""
    one = _now
    if one is None or dead or one.world is not world:
        return False
    number = getattr(thing, "number", None)
    row = one._table().get(number)
    if row is None or row[2] != weapon or number not in one.them.minds:
        return False
    if world.clock >= one.cries.get(number, -math.inf):
        from . import sound
        one.cries[number] = world.clock + CRIES
        x, y, z = thing.place
        sound.play(world, "Play_VO_Enemy_PainHeavy", (x, y, z + sound.HEAD))
    return True
