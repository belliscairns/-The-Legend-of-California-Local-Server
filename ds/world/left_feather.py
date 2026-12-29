"""A bird that sat and was scared off may leave a feather (swarm 13, round 2, worker 5).

  ALTA_LEFT_FEATHER=1     needs ALTA_SMALL_GAME (birds.py), ALTA_GATHER (its tables and hand) and ALTA_LOOT. Off: nothing is rolled or sent
NOT SEEN in the game: offline only (tests/test_round2_w5.py). Form: a mesh laid down as the finds of the shore are (beach.py), with a button.

READ (DR_CreateConsolationLoot; all_DCR, ConsolationProbability): 50 in 100 for a bird that sits alone, 25 once for a flock of crows or gulls on the
ground, whose own birds then leave none; only where there is ground within a metre; it lies 90 s. A crow leaves the black feather, the birds of prey
one that is sometimes a raptor's. What it gives: the tables of data/gathering.json. SM_Gameplay_Feather_B and _C are 4799 and 11358 (the
game's dictionary; the world's own feathers are drawn with the first).
INFERRED: that it falls when the bird flees (the script asks at the power's start). OURS: birds of one kind within 15 m that fly within 3 s are a flock.
Not saved: it lies 90 s. A dead or circling bird leaves none."""
from __future__ import annotations

import logging
import math
import random

from .. import switches

log = logging.getLogger("ds.left_feather")

SWITCH = "ALTA_LEFT_FEATHER"
ALONE, FLOCK, LASTS = 50.0, 25.0, 90.0                   # READ
NEAR, TOGETHER = 1_500.0, 3.0                            # OURS
MOST = 6                                                 # OURS: lying at once
GREY, BLACK = 4799, 11358
KINDS = {"crow": ("ConsolationFeather_Crow", BLACK), "gull": ("ConsolationFeather", GREY)}
RAPTOR = ("ConsolationFeather_Raptor", GREY)             # condor, eagle, hawk, vulture
NAME = ("Content", "ResourceNode_ConsolationFeather.Name")
HOOK = "left feather: picked up"

_now: "Feathers | None" = None


class Feathers:
    def __init__(self, server, rng: random.Random | None = None) -> None:
        self.server, self.world, self.loot = server, server.world, server.loot
        self.rng = rng or random.Random()
        self.lie: dict[int, str] = {}                    # number of the thing -> its kind in gathering.json
        self.flown: list = []                            # (clock, kind, place): what flew off a moment ago

    def left(self, key: str, place, others: list) -> int | None:
        """A bird of this kind flew off from here. `others`: where more of its kind still sit. -> the feather's number."""
        now, bird = self.world.clock, key.partition("_")[0]
        self.flown = [row for row in self.flown if now - row[0] <= TOGETHER]
        before = any(kind == bird and math.dist(at, place) <= NEAR for _, kind, at in self.flown)
        self.flown.append((now, bird, tuple(place)))
        if before:                                       # its flock had its throw
            return None
        many = any(math.dist(at, place) <= NEAR for at in others)
        if self.rng.uniform(0.0, 100.0) >= (FLOCK if many else ALONE) or len(self.lie) >= MOST:
            return None
        kind, mesh = KINDS.get(bird, RAPTOR)
        from . import gathering, loot, prompts
        if not (gathering.data().get("picks", {}).get(kind) or {}).get("table"):
            return None
        number = self.world.add_thing(loot._spawn(loot.BAG_CARRIER, loot.placed(mesh), place, self.rng.uniform(-180.0, 180.0))).number
        box = self.loot.boxes[number] = loot.Box("Feather")
        box.of_town = True                               # local_world.py: not a sack to be saved
        self.lie[number] = kind
        prompts.show(self.world, number, "pick", NAME)
        self.world.at(now + LASTS, lambda: self._gone(number, box))
        log.info("[FEATHER] the %s left one (entity %d)", bird, number)
        return number

    def _gone(self, number: int, box) -> None:
        if self.loot.boxes.get(number) is box:
            del self.loot.boxes[number]
            self.lie.pop(number, None)
            self.world.remove_thing(number)

    def open(self, go, number):
        """Around loot.Loot.open: F at a feather."""
        kind = self.lie.get(number)
        if kind is None:
            return go(number)
        gather = getattr(self.server, "gather", None)
        if gather is None or gather.giver is None:
            return None
        from . import gathering
        won = gathering.roll(gathering.data()["picks"][kind]["table"], self.rng, self.loot.tier_at(self.world.things[number].place))
        self._gone(number, self.loot.boxes[number])
        gather._win(won, "", "ground")
        return None


def left(shy, thing, place) -> None:
    """HOOK birds.Shy._live: this bird has just taken off. Never raises."""
    part = _now
    if part is None or not switches.on(SWITCH) or part.world is not shy.world:
        return
    try:
        from .birds import Bird
        me, kind = part.world.producer.frame_index, thing.key.partition("_")[0]
        others = [t.place for t in part.world.things.values() if t is not thing and t.key.partition("_")[0] == kind
                  and isinstance(getattr(t.entity, "animal", None), Bird) and not t.entity.animal.flies(me) and not t.entity.animal.dead]
        part.left(thing.key, tuple(place), others)
    except Exception as ex:  # noqa: BLE001 - no room in the message, no data: then no feather
        log.info("[FEATHER] none lies there: %s: %s", type(ex).__name__, ex)


def joined(server) -> Feathers | None:
    """ds/server.py, by name in _join_windows, at every join."""
    global _now
    from . import hooks
    loot, before, _now = getattr(server, "loot", None), _now, None
    if loot is None:
        return None
    if not switches.on(SWITCH):
        if isinstance(loot.open, hooks.Hooks):
            loot.open.remove(HOOK)
        return None
    _now = made = Feathers(server)
    if before is not None and before.loot is loot:       # a kept world: what lies there still lies there
        made.lie = before.lie
    # 20: after the five seconds of the big chests (5), before nothing else
    hooks.on(loot, "open").add(made.open, order=20, name=HOOK, kind="around", replace=True)
    log.info("[FEATHER] a bird that flies off may leave a feather")
    return made
