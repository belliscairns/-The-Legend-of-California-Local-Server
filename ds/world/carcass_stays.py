"""How long a dead animal lies: as long as somebody is near, as in the game (ALTA_CARCASS_STAYS=1, off without it).

THE GAME'S OWN RULE (READ 25 December 2026, emulator_out/swarm4/game-side/reader/out):
- DR_AIDeath state 4: once the body can be looted it gets a DR_Component_DespawnManager, with EnableGlobalTimeout true and
  no time of its own.
- DR_Component_DespawnManager (script 4585; every state of it is server only, so nothing of this is ever sent to a game):
    state 2      DespawnDelayFinal = DespawnDelay ?? Minutes(5)
    action 13    the first 30 seconds nothing is counted (InitialDelay ?? Seconds(30))
    state 4      it watches a circle round the body (DR_Component_TrackInvokedArea): 150 m (15000), and 50 m (5000) from
                 the first time the body was left alone
    action 19    while somebody is in the circle the count is 0 and stands
    action 15    with nobody in it the count runs
    16 to 18     the first time to 5 minutes, every later time to 1 minute (DespawnDelayFinal / 5)
    states 8, 9  after one hour it goes, whoever stands there
    state 5 on   at the end the entity is destroyed
  So a body does NOT go while a player stands by it. It goes 5 minutes after he left, or 1 minute after he left again.
  UNKNOWN: whether making the circle smaller at the first leaving starts the count anew (then the first wait would be
  1 minute too). Taken as written above.
- DR_AIDeath state 10, "Wait Minutes(3)": this is NOT the body's time. Until then only the killer's party may skin it
  (ValidHarvesters), after it anybody may. The server has one player, so it means nothing here.
- DR_Component_Harvestable action 37: a skinned body is destroyed at once. gathering.skin does that already.

WHAT THE SERVER DID AND STILL DOES WITHOUT THE SWITCH (combat._die): a fallen animal is taken away 60 s after its death
(combat.BODY_STAYS, OURS), 180 s with ALTA_GATHER (the start file has it), wherever the player is. The 180 was meant as
"the game's 3 minutes", which is the misreading above. data/harvest.json has the game's 5 minutes ("despawn": 300.0);
nothing read it for a body.

WHAT THIS DOES (rules on the server only; nothing new is sent, a body is the same entity a little longer):
- combat._die asks `time()`. It hands back the game's last moment (30 s and one hour) for the old timer, and a look every
  LOOK seconds applies the rule above with the player's place.
- OURS, because a message has little room: a lying body takes as much of every message as a living animal. MEASURED
  25 December with the start file's settings and 24 packets (w12/scratch/room.py): 1030 bits each; the things of the
  world have 23,059 to 25,949 bits in all, of which about 12,000 were free at the start place with three wild animals
  shown, and every stack in the backpack takes about 1,290 more. So at most MOST bodies lie longer than they did before
  (60 or 180 s); when one more would, the oldest goes. Without this cap a hunter who stays in one place would soon see
  no living animal any more (interest.py shows the nearest first, and the bodies are the nearest).

ALTA_CARCASS_MORE=hidden,least   (words; 1 = both; nothing without it; needs ALTA_CARCASS_STAYS; 25 December 2026, NOT SEEN in the game)
  hidden   a dead wild animal that is left more than 180 m behind (interest.HIDE) is taken out of the message, but it lies on in the grid for
           the game's 5 minutes (1 minute at a later leaving) and is there again, not skinned yet, when the player comes back in time.
           It comes back as a new entity that lies there dead from its first message: as a body of a kept world is sent to the next game
           (not with ALTA_HARVESTING, which keeps its own carcasses)
  least    when more than MOST lie longer than they did, the one with the LEAST to skin goes first, the oldest of equals (OURS). What there is
           to skin is what its skinning table gives on average, counted in pieces

WHAT IT CANNOT DO (the first without `hidden`):
- An animal of the wild (wildlife.py, life.py) is in the game only within 180 m of the player (interest.HIDE). A dead one
  he leaves farther behind is taken out at once and does not come back, with or without this switch. So for those the
  game's 5 minutes end at 180 m. Only what was placed (/spawn, ALTA_SPAWNS, a camp) waits them out.
- interest.py may also hide a far body when the room is short. That is as before.
- A body is not saved: after a restart of the server none lies, as before. In a kept world it lies on, as before.
- How the body goes is as before: from one message to the next. What the game shows then was not read."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.carcass_stays")

FIRST_SECONDS = 30.0                 # READ action 13: InitialDelay ?? Seconds(30)
ALONE, ALONE_AGAIN = 300.0, 60.0     # READ state 2 and action 17: Minutes(5), and a fifth of it at every later leaving
AT_LAST = 3600.0                     # READ state 9: Hours(1)
NEAR, NEAR_AGAIN = 15_000.0, 5_000.0  # READ state 4: InvokerRadius, FirstAbandon ? 5000 : 15000
LOOK = 2.0                           # OURS: seconds between two looks
MOST = 3                             # OURS: so many bodies may lie longer than they did before; see the docstring


def enabled() -> bool:
    return switches.on("ALTA_CARCASS_STAYS")


MORE, WORDS = "ALTA_CARCASS_MORE", ("hidden", "least")


def more(word: str) -> bool:
    named = [w.strip() for w in switches.text(MORE).lower().split(",")]
    return word in named or any(switches.is_on(w) for w in named)


_worth: dict = {}


def worth(thing) -> float:
    """So many pieces its skinning table gives on average; 0 for one that has none. Never raises."""
    if thing.key not in _worth:
        try:
            import random
            from . import gathering, spawns
            from types import SimpleNamespace
            row = gathering.Gathering._animal(SimpleNamespace(world=SimpleNamespace(things={thing.number: thing})), thing.number)
            dice = random.Random(1)
            _worth[thing.key] = sum(sum(gathering.roll(row[1], dice, row[2]).values()) for _ in range(40)) / 40 if row else 0.0
        except Exception as ex:  # noqa: BLE001
            log.warning("[CARCASS] what %s gives is not known: %s: %s", thing.key, type(ex).__name__, ex)
            _worth[thing.key] = 0.0
    return _worth[thing.key]


class Body:
    """One that lies. `before`: seconds it would have lain without the switch; `alone`: since when nobody is near (None:
    somebody is); `left`: it was left alone once already."""
    __slots__ = ("thing", "died", "before", "alone", "left", "wait")

    def __init__(self, thing, died: float, before: float) -> None:
        self.thing, self.died, self.before = thing, died, before
        self.alone, self.left, self.wait = None, False, ALONE


class Keeper:
    """One for a world (it lives on with a kept world, as the bodies do)."""

    def __init__(self, world) -> None:
        self.world, self.bodies, self._looks = world, {}, False
        self.combat = None
        self.hidden: dict = {}                                       # resident -> its Body, while the game does not have it (`hidden`)

    def keep(self, thing, before: float) -> float:
        now = self.world.clock
        self.bodies[thing.number] = Body(thing, now, before)
        if not self._looks:
            self._looks = True
            self.world.at(now + LOOK, self.look)
        return FIRST_SECONDS + AT_LAST

    def _take(self, number: int, why: str) -> None:
        body = self.bodies.pop(number, None)
        if body is not None and self.world.things.get(number) is body.thing:
            log.info("[CARCASS] %s (entity %d) is taken away after %.0f s: %s", body.thing.key, number,
                     self.world.clock - body.died, why)
            self.world.remove_thing(number)

    def look(self) -> None:
        self._looks = False
        try:
            self._look()
        except Exception:  # noqa: BLE001 - the old timer still takes every body away at the last
            log.exception("[CARCASS] the lying bodies could not be looked at")
        self._go_on()

    def _go_on(self) -> None:
        if (self.bodies or self.hidden) and not self._looks:
            self._looks = True
            self.world.at(self.world.clock + LOOK, self.look)

    def _over(self, body, place, now: float) -> bool:
        """The game's rule for one body: is its time over?"""
        player = self.world.player
        if now - body.died < FIRST_SECONDS:                          # READ action 13
            return False
        reach = NEAR_AGAIN if body.left else NEAR
        if player is not None and math.dist(player.position[:2], place[:2]) <= reach:
            body.alone = None                                        # READ action 19: the count is 0 and stands
            return now - body.died >= FIRST_SECONDS + AT_LAST
        if body.alone is None:                                       # READ actions 15 to 18: it runs, to 5 minutes or to 1
            body.alone, body.wait, body.left = now, ALONE_AGAIN if body.left else ALONE, True
        return now - body.alone >= body.wait or now - body.died >= FIRST_SECONDS + AT_LAST

    # -- a dead animal of the wild that is out of sight (interest.py) --
    def hide(self, resident, number: int) -> bool:
        body = self.bodies.pop(number, None)
        if body is None or not more("hidden") or getattr(self.world, "harvest", None) is not None or self._over(body, resident.where(self._life_clock())[0], self.world.clock):
            return False
        self.hidden[resident] = body
        log.info("[CARCASS] %s (entity %d) is out of sight and lies on", body.thing.key, number)
        self._go_on()
        return True

    def show(self, resident, thing) -> None:
        body = self.hidden.pop(resident, None)
        if body is None:
            body = Body(thing, self.world.clock, 0.0)
        body.thing, thing.health = thing, 0.0
        self.bodies[thing.number] = body
        self._go_on()

    def _life_clock(self) -> float:
        return getattr(self.world, "life_clock", self.world.clock)

    def _hidden_ones(self) -> None:
        life, now = getattr(self.world, "life", None), self.world.clock
        for resident, body in list(self.hidden.items()):
            place = resident.where(self._life_clock())[0]
            if life is None or self._over(body, place, now):
                del self.hidden[resident]
                if life is not None:
                    life.grid.remove(resident)
                log.info("[CARCASS] %s that was left behind is gone", body.thing.key)
            elif resident not in life.grid:                          # population.py forgot it: the land is not its business any more
                life.grid.put(resident, *place[:2])

    def _look(self) -> None:
        now, player = self.world.clock, self.world.player
        if self.hidden:
            self._hidden_ones()
        for number, body in list(self.bodies.items()):
            thing = self.world.things.get(number)
            if thing is not body.thing:                              # skinned, hidden by the wild, or gone with its hour
                del self.bodies[number]
                continue
            if now - body.died < FIRST_SECONDS:                      # READ action 13
                continue
            if now - body.died >= FIRST_SECONDS + AT_LAST:           # one that came back has no timer of combat.py any more
                self._take(number, "its hour is over")
                continue
            reach = NEAR_AGAIN if body.left else NEAR
            if player is not None and math.dist(player.position[:2], thing.place[:2]) <= reach:
                body.alone = None                                    # READ action 19: the count is 0 and stands
                continue
            if body.alone is None:                                   # READ actions 15 to 18: it runs, to 5 minutes or to 1
                body.alone, body.wait, body.left = now, ALONE_AGAIN if body.left else ALONE, True
            if now - body.alone >= body.wait:
                self._take(number, f"nobody was within {reach / 100:.0f} m for {body.wait:.0f} s")
        late = sorted((b.died, n) for n, b in self.bodies.items() if now - b.died > b.before)
        why = "the oldest"
        if len(late) > MOST and more("least"):
            late, why = sorted(late, key=lambda one: (worth(self.bodies[one[1]].thing), *one)), "the one with the least to skin"
        for _, number in late[:max(0, len(late) - MOST)]:            # OURS: the room of a message
            self._take(number, f"more than {MOST} lie longer than they did before, and it is {why}")


def time(combat, thing, before: float) -> float:
    """combat._die asks this for an animal that fell: after so many seconds its timer takes the body away. `before`: what
    that was until now, and what it still is without the switch. Never raises."""
    if not enabled():
        return before
    try:
        world = combat.world
        keeper = getattr(world, "carcass_keeper", None)
        if keeper is None:
            keeper = world.carcass_keeper = Keeper(world)
        keeper.combat = combat
        return max(before, keeper.keep(thing, before))
    except Exception:  # noqa: BLE001 - a death must stay a death
        log.exception("[CARCASS] the body's time could not be set: it stays as long as before")
        return before


def hidden(world, resident, number: int) -> bool:
    """HOOK interest.hide_one, for a dead one: True, it lies on in the grid (`hidden`); False: it is gone, as before. Never raises."""
    keeper = getattr(world, "carcass_keeper", None)
    try:
        return keeper is not None and keeper.hide(resident, number)
    except Exception:  # noqa: BLE001
        log.exception("[CARCASS] a body out of sight could not be kept")
        return False


def shown(world, resident, thing) -> None:
    """HOOK interest._show_one: a body that lay out of sight is in the game again, under a new number."""
    keeper = world.carcass_keeper
    if keeper.combat is not None:
        keeper.combat.dead.add(thing.number)
    resident.mover._same = None                                      # it has to be told from the beginning
    keeper.show(resident, thing)
