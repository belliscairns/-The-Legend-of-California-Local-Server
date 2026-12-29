"""What the game is told about. The world can hold far more than one message has room for (every message lists everything
the game has), so of all that lives in the grid only what is near the player becomes a thing of Simulation.things."""
from __future__ import annotations

import logging
import math
from dataclasses import replace

from . import carcass_stays
from .grid import Grid

log = logging.getLogger("ds.interest")

SHOW, HIDE = 15_000.0, 18_000.0          # 150 m: it appears; 180 m: it goes again. Between them it stays as it is
SPARE_BITS = 5_000                       # of every message, left free for what else may come (/give, a dropped item)


class Interest:
    """For one player. `grid` holds residents (life.Resident)."""

    def __init__(self, world, grid: Grid, show: float = SHOW, hide: float = HIDE, spare_bits: int = SPARE_BITS) -> None:
        if not 0 < show <= hide:
            raise ValueError("something has to go farther away than where it appears")
        self.world, self.grid, self.show, self.hide, self.spare_bits = world, grid, show, hide, spare_bits
        self.numbers: dict = {}                                # resident -> its entity number while the game has it
        self._warned = False
        self._thrower: tuple = (None, 0, 0)                    # at the last look: world.throwing, its keys, what left its hand
        self._in_hand, self._hand_until = 0, -math.inf         # throws between the key and the hand; world.clock: none is later

    def room(self) -> float:
        """How many bits of a message the residents may take together."""
        return self.world.free_for_life(but=self.numbers.values()) - self.spare_bits

    def update(self, x: float, y: float) -> list:
        """Choose again for a player at this place: nearest first, as many as there is room for. One that cannot be shown
        is taken out of the world; the errors come back."""
        trouble = []
        self._forget_the_gone()
        # When there is not room for all, two at about the same distance would take each other's place all the time:
        # the one that is shown counts as nearer than it is.
        lead = self.hide - self.show
        near = [(d - lead * (r in self.numbers), r) for d, r in self.grid.near(x, y, self.hide)
                if d <= self.show or r in self.numbers]
        near.sort(key=lambda one: one[0])
        room, wanted = self.room(), {}
        # OURS: whom something is thrown at stays until it has landed, whatever the room and however far away, and his bits
        # are counted first: when there is not room for all, the farthest of the OTHERS goes. He is in the messages already, so
        # nothing new is told. FOUND by the reviews of swarm 17, offline with a stand-in for the game: whom a throw hits is
        # worked out when it leaves the hand (throwing.py), and a look that hid him while it flew left it nobody to hurt. The
        # tomahawk's own 814 bits were enough for that when the animals filled the messages up to the spare bits.
        for resident in self.thrown_at():
            wanted[resident] = None
            room -= self.world.bits_of(resident.spawn)
        # OURS: and while a throw is between the key and the hand, nobody the game has goes for room: the spare bits pay.
        # Whom it will hit is only worked out when it leaves the hand, 0.23 s after the key (throwing.py, RAISE and the
        # weapon's delay), so nobody can be named before that. FOUND by the last review of swarm 17, offline with a stand-in
        # for the game: with the part "arm" of ALTA_THROW the key itself takes 86 bits (the word Throw1 or Throw2), and a
        # look in those 0.23 s hid the farthest animal for them when less than that was free beyond the spare bits: the one
        # aimed at, in 36 of 168 throws. Only the spare bits are lent: when even they are not enough for all the game has,
        # the nearest stay, as always. No new one is shown for them, and nothing new is told.
        if self.raising():
            lent = room + self.spare_bits
            for _, resident in near:
                if resident in self.numbers and resident not in wanted:
                    bits = self.world.bits_of(resident.spawn)
                    if bits > lent:
                        break
                    wanted[resident] = None
                    lent, room = lent - bits, room - bits
        for _, resident in near:
            if resident in wanted:
                continue
            room -= self.world.bits_of(resident.spawn)
            if room < 0:
                break
            wanted[resident] = None
        if near and not wanted and not self._warned:
            self._warned = True
            # The advice first: the console cuts a line at 140 characters.
            log.warning("[WILD] no room for even one animal: raise ALTA_WORLD_PACKETS or place fewer things (%d are near the "
                        "player, %d things are in the world)", len(near), len(self.world.things) - len(self.numbers))
        for resident in [r for r in self.numbers if r not in wanted]:
            self.hide_one(resident)
        for resident in wanted:
            if resident not in self.numbers:
                try:
                    self._show_one(resident)
                except Exception as ex:  # noqa: BLE001 - the others are shown all the same
                    trouble.append(ex)
                    self.hide_one(resident)
                    self.grid.remove(resident)
        return trouble

    def thrown_at(self) -> list:
        """The residents the game has that something is thrown at now, from the hand until it has hit (throwing.py,
        Throwing.aimed, of the newest join). Empty without thrown weapons."""
        aimed = getattr(getattr(self.world, "throwing", None), "aimed", None)        # a test's stand-in has none
        aimed = aimed() if aimed is not None else ()
        return [resident for resident, number in self.numbers.items() if number in aimed] if aimed else []

    def raising(self) -> bool:
        """A throw of the auxiliary slot (the key E) is between the key and the hand: update lends the spare bits to the
        animals the game has until it has left. Asked once at every look. OURS, from what Throwing counts: `started` the
        keys, `throws` what left a hand. A look that finds more keys than the look before knows of a throw in the hand, and
        the look that finds as many more throws knows it has left; Simulation.step does what is planned before the animals
        look, so whom it is thrown at is named by then (thrown_at). At the latest it ends after the longest time a thing
        stays in the hand (RAISE and the weapon's delay, 0.23 s), also when a throw failed and was never counted.
        Not exact in one case: a spear is thrown out of the hand (Throwing.throw_held) and counts as a throw without a
        key. When that falls into the same quarter of a second as the key E, this may say no while the other is in the hand."""
        throwing = getattr(self.world, "throwing", None)
        keys, left = getattr(throwing, "started", None), getattr(throwing, "throws", None)
        if keys is None or left is None:                                # a test's stand-in has none
            return False
        _, keys_before, left_before = self._thrower if self._thrower[0] is throwing else (None, 0, 0)     # a new join's counts from 0
        self._thrower, now = (throwing, keys, left), self.world.clock
        if keys > keys_before:
            from . import throwing as T
            self._hand_until = now + T.RAISE + max(row.delay for row in T.THROWN.values() if not row.held)
        self._in_hand = max(0, self._in_hand + (keys - keys_before) - (left - left_before)) if now < self._hand_until else 0
        return self._in_hand > 0

    def _show_one(self, resident) -> None:
        place, yaw = resident.where(getattr(self.world, "life_clock", self.world.clock))
        dead = resident.health is not None and resident.health <= 0          # only with ALTA_CARCASS_MORE=hidden
        thing = self.world.add_thing(replace(resident.spawn, location=place, yaw=yaw), health=None if dead else resident.health)
        self.numbers[resident] = thing.number
        resident.drive(thing.entity)
        if dead:
            carcass_stays.shown(self.world, resident, thing)

    def hide_one(self, resident) -> None:
        """The game forgets it; it lives on in the grid, and comes back under a new number. A dead one does not
        (carcass_stays.py: but for a while)."""
        number = self.numbers.pop(resident, None)
        if number in self.world.things:
            resident.health = self.world.things[number].health
            self.world.remove_thing(number)
            if resident.health is not None and resident.health <= 0 and not carcass_stays.hidden(self.world, resident, number):
                self.grid.remove(resident)

    def _forget_the_gone(self) -> None:
        """What someone else took out of the world (killed, picked up) is gone for good."""
        for resident in [r for r, number in self.numbers.items() if number not in self.world.things]:
            del self.numbers[resident]
            self.grid.remove(resident)
