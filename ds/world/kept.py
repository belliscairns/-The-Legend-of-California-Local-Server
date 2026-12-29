"""A world that is started once and kept over the joins (ALTA_WORLD_START=1; world start split, stage 2, 23 December 2026).

Nothing in this file runs without the switch: ds/server.py makes a `World` in place of sim.Simulation, and a `Producer`
in place of producer.WorldStateProducer, only when it is on. NOT SEEN in the game yet: a second connection that is sent
things of the connection before. Proven offline only (tests/test_world_start.py, the K tests).

What is different in a kept world:

  two clocks      `clock` is the world's and never goes back: fires burn, trees grow, plans run by it, also with nobody
                  in. `watched` counts only the seconds somebody was in: what lives (life.py, the animals' walks) hangs
                  on it, so a creature stands still while nobody looks and goes on from there. `watched` is for the run
                  only and is never saved (PLAN break 1).

  two kinds of    A connection counts its frames from 1. A thing that lives through several connections cannot date
  frames          itself in any one of them, so every thing of the world dates itself in the WORLD's frames:
                  the connection's frame + `frames_ahead`, where frames_ahead is `watched` in frames when the join began
                  (0 in the first join of a run: then both are the same number, and every byte is as without the
                  switch). `Producer` gives each thing of the world the world's frame when it asks it for its bits;
                  whoever stores "now" on a thing of the world adds `world.frames_ahead` (sim.move_thing here, and the
                  places in bandits, combat, prey, patrol, tracer, throwing, commands). The player's own entities (body,
                  backpack, windows, given things) stay in the connection's frames and are not touched.

  what a join     `planning_for` is set while a join is being built: a plan made then (and what such a plan plans) and a
  brought         thing made then belong to that join, and end_join() takes them out. A plan or a thing made by the
                  world itself (start_world, a step of the world) stays.

  shown again     show_again(prod) hands every kept thing to the next connection's producer: a new first frame (in the
                  order of their numbers, those with script data 4 frames apart, as a new world would give them), the
                  place dated at that frame, the script data due again.
"""
from __future__ import annotations

import heapq
import logging

from .npc import FRAME_SECONDS
from .producer import BitWriter, WorldStateProducer, append_bits, encode_bucket_payload
from .sim import Simulation

log = logging.getLogger("ds.kept")

REPLICATION_DESIRE_BUCKET = 0                # which recipe: dated at the frame the thing first came, in every message


class _Ahead:
    """The connection's producer as a thing of the world dates itself: `ahead` frames further. Only for the time of one
    Simulation.add_thing, so that the thing is built in the world's frames by the very lines that build it otherwise."""

    def __init__(self, real, ahead: int) -> None:
        self._real, self._ahead = real, ahead

    frame_index = property(lambda self: self._real.frame_index + self._ahead)

    def __getattr__(self, name):
        return getattr(self._real, name)


class World(Simulation):
    kept = True

    # --- the two halves -----------------------------------------------------------
    def new_world(self) -> None:
        super().new_world()
        self.watched = 0.0                                     # seconds of `clock` in which somebody was in. Never saved
        self.visited = False                                   # somebody was in, in this run: only then it steps alone
        self.someone_in = False                                # a game is in the world now (from world ready to the leave)
        self.frames_ahead = 0                                  # the world's frame less the connection's, for this join
        self.planning_for = None                               # the mark of the join that is being built, see at()
        self.joined_at = 0.0                                   # `clock` when the game that is in came in
        # Numbers the player's own entities take later in a join (worn things 9000-9099 and 9400-9499, letters 9100-9399:
        # gameplay.py WORN_IDS, mail_window.py LETTER_IDS). A world that is rebuilt at every join never counts that far;
        # one that is kept gives every thing a number no thing had before, and must step over them (review of stage 2).
        self._numbers.update(range(9000, 9500))

    def new_player(self) -> None:
        """The player's half, and the world as the next connection finds it. A new dict with the same things: nine windows
        know "this join is over" by `things` being another object (PLAN section 2, checked)."""
        super().new_player()
        self.things = dict(self.things)
        self.someone_in = False
        self.frames_ahead = round(self.watched / FRAME_SECONDS)

    life_clock = property(lambda self: self.watched)

    join_clock = property(lambda self: self.clock - self.joined_at)

    def arrived(self) -> None:
        """The game is in the world (world ready): the join is built, from here on the world plans for itself again."""
        self.someone_in = self.visited = True
        self.joined_at, self.planning_for = self.clock, None

    # --- plans and things know which join made them ---------------------------------
    def at(self, when: float, do) -> None:
        self._planned += 1
        heapq.heappush(self._plans, (when, self._planned, do, self.planning_for))

    def step(self, dt: float) -> None:
        """As Simulation.step, and: `watched` goes on only with somebody in, a plan runs under the mark it was made with
        (what it plans inherits the mark), and what lives is looked after only with somebody in."""
        dt = max(0.0, dt)
        self.tick += 1
        self.clock += dt
        if self.someone_in:
            self.watched += dt
        due = []
        while self._plans and self._plans[0][0] <= self.clock:
            due.append(heapq.heappop(self._plans))
        mark = self.planning_for
        for _when, _order, do, made_for in due:
            self.planning_for = made_for
            try:
                do()
            except Exception as ex:  # noqa: BLE001 - whatever is wrong with one plan
                log.error("[WORLD] something planned for %.1f s could not be done: %s: %s", self.clock,
                          type(ex).__name__, ex)
        self.planning_for = mark
        if self.life is not None and self.someone_in:
            self.life.step()

    def add_thing(self, spawn, *, amount: int = 1, health: float | None = None):
        ahead = self.frames_ahead
        if not ahead:                                          # the first join of a run: both kinds of frames are one
            thing = super().add_thing(spawn, amount=amount, health=health)
            thing.entity.w_appear = thing.entity.appear_frame
        else:
            real = self.producer
            self.producer, self._last_scripted = _Ahead(real, ahead), self._last_scripted + ahead
            try:
                thing = super().add_thing(spawn, amount=amount, health=health)
            finally:
                self.producer, self._last_scripted = real, self._last_scripted - ahead
            entity = thing.entity
            entity.w_appear = entity.appear_frame              # the frame its own bits count from, in the world's frames
            entity.appear_frame -= ahead                       # and the connection's frame it first goes out in
            entity.kept_shift = (ahead, ahead)
        thing.join = self.planning_for
        return thing

    def move_thing(self, number: int, place, yaw: float | None = None) -> None:
        from . import spawns
        spawns.put(self.things[number].entity, place, yaw, max(1, self.producer.frame_index + 1) + self.frames_ahead)

    # --- a join ends, the next one begins -------------------------------------------
    def end_join(self) -> int:
        """The game that was in is gone: what its join planned and put into the world goes with it, and the player's half
        is new. -> how many things were taken out. Call it only after the player was noted for the save."""
        mine = [number for number, thing in self.things.items() if getattr(thing, "join", None) is not None]
        for number in mine:
            self.remove_thing(number)
        kept = [plan for plan in self._plans if plan[3] is None]
        dropped = len(self._plans) - len(kept)
        if dropped:
            self._plans = kept
            heapq.heapify(self._plans)
        if mine or dropped:
            log.info("[WORLD] the join is over: %d of its things and %d of its plans are gone, %d things and %d plans stay",
                     len(mine), dropped, len(self.things), len(self._plans))
        self.planning_for = None
        # The connection is over and its frames with it: `watched` holds them all now (new_player below works frames_ahead
        # out from it). A thing that comes or is moved with nobody in must be dated at THIS moment of the world, not
        # at the old connection's last frame on top of it (review of stage 2: it was dated a whole visit in the future).
        self.producer, self._last_scripted = WorldStateProducer(), 0
        self.new_player()
        return len(mine)

    def forget_plans(self, codes) -> int:
        """Take out everything that was planned by one of these pieces of code (the `__code__` of what was planned).
        -> how many. For what a part of the world planned for the player who was in and must not happen to the next one
        (bandits.Bandits.joined: a bullet that is still in the air)."""
        kept = [plan for plan in self._plans if getattr(plan[2], "__code__", None) not in codes]
        dropped = len(self._plans) - len(kept)
        if dropped:
            self._plans = kept
            heapq.heapify(self._plans)
        return dropped

    def show_again(self, prod) -> int:
        """Every thing of the world into the producer of the connection that has just come. -> how many.
        Before the first visit of a run they go as they were made (the connection is their first one). After it each one
        gets a new first frame as a world built now would give it, its place dated at that frame, and its script data is
        due again; `kept_shift` tells `Producer` how its bits are dated: (for everything, for the recipe)."""
        from .spawns import DS_FRAME_STEP
        ahead, again, last = self.frames_ahead, self.visited, 0
        for number in sorted(self.things):
            entity = self.things[number].entity
            if again:
                appear = 1
                if entity.ds_data is not None:                 # two things with script data come a few frames apart
                    appear = last = max(1, last) + DS_FRAME_STEP
                born = getattr(entity, "w_appear", entity.appear_frame)
                entity.appear_frame, entity.moved_frame = appear, appear + ahead
                entity.kept_shift = (ahead, born - appear)
                entity.leaving = False
                if callable(entity.ds_lost):
                    entity.ds_lost(True)                       # nothing of it has reached THIS game
            prod.add_entity(entity)
        if again:
            self._last_scripted = last
        return len(self.things)


class Producer(WorldStateProducer):
    """The producer of one connection to a kept world. A thing that carries `kept_shift` (set by World) is asked for its
    bits in the world's frames; everything else, and everything in the first join of a run, exactly as before."""

    @staticmethod
    def build_record(ent, frame: int):
        shift = getattr(ent, "kept_shift", None)
        if shift is None or ent.leaving:
            return WorldStateProducer.build_record(ent, frame)
        b = BitWriter()
        b.write_bit(1)                           # MoreEntities
        b.write_bits(ent.entity_id & 0xFFFFFFFF, 32)
        b.write_bit(0)                           # not leaving
        b.write_bits(ent.bucket_mask & 0x7, 3)
        for bucket in range(3):
            if (ent.bucket_mask >> bucket) & 1:
                append_bits(b, encode_bucket_payload(ent, bucket, frame + shift[bucket == REPLICATION_DESIRE_BUCKET]))
        return b

    @staticmethod
    def script_data(ent, frame: int):
        shift = getattr(ent, "kept_shift", None)
        return WorldStateProducer.script_data(ent, frame + shift[0] if shift is not None else frame)


def _no_button(world, changed=None):
    """What craft_window.joined gives when the switch for the button is off: a button that does nothing."""
    from . import craft_window
    made = craft_window.Button.__new__(craft_window.Button)
    made.world, made.changed, made.level, made.armed, made.slot, made.why_not = world, changed, "", False, None, "nobody is in yet"
    made.provider = False
    made._again, made._back, made._game = None, 0, None
    return made


def trade_without_a_player(world, loot):
    """trade.from_env for a world that is started before anybody is there: crafting, shops and what was put up, with no
    giver, no window and no backpack. The button of the game's own crafting window belongs to a join (craft_window.py
    makes it from the player's body and backpack): it is not made here, trade.Trade.joined makes it with every join."""
    from . import craft_window, trade
    real = craft_window.joined
    craft_window.joined = _no_button
    try:
        return trade.from_env(world, None, None, loot, None)
    finally:
        craft_window.joined = real
