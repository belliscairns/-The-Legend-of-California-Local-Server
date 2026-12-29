"""What lives in the world by itself: where each one is, whether or not the game is told about it.

    managers (population.py; later the camps)  ->  grid (grid.py)  ->  interest (interest.py)  ->  Simulation.things  ->  game

A manager only puts residents in the grid and takes them out again. Interest alone decides which of them the game has."""
from __future__ import annotations

from .grid import Grid
from .interest import SPARE_BITS, Interest
from .npc import FRAME_SECONDS
from .producer import MOVEMENT_BUCKET

LOOK_SECONDS = 0.25                      # how often the grid, the managers and the interest are brought up to date
START_SECONDS = 3.0                      # of the world: the player and what they carry go to the game first


class Resident:
    """One creature. `spawn` says what it is (spawns.Spawn; its place and direction are not used), `mover` where it is and what
    it plays at any time (animals.Animal). It costs next to nothing while nobody looks."""

    def __init__(self, spawn, mover, health: float | None = None, posed: bool = False) -> None:
        self.spawn, self.mover, self.health, self.posed = spawn, mover, health, posed

    def where(self, clock: float) -> tuple[tuple, float]:
        """(place, direction in degrees)"""
        return self.mover.at(int(clock / FRAME_SECONDS))[:2]

    def drive(self, entity) -> None:
        """The game has it now, as this entity: every message says where the mover is at that moment."""
        self.mover.sent = None                                 # it goes on from where it is, this is not a new home
        entity.animal = self.mover
        entity.bucket_payloads[MOVEMENT_BUCKET] = (
            lambda frame: self.mover.movement(entity, frame, self.spawn.scale, self.posed))


class Life:
    def __init__(self, world, spare_bits: int = SPARE_BITS) -> None:
        self.world, self.grid, self.managers = world, Grid(), []
        self.interest = Interest(world, self.grid, spare_bits=spare_bits)
        self._next_look = START_SECONDS

    def step(self) -> None:
        """Once in every game step (Simulation.step)."""
        clock, player = getattr(self.world, "life_clock", self.world.clock), self.world.player     # kept.py: seconds somebody was in
        if player is None or clock < self._next_look:
            return
        self._next_look, trouble = clock + LOOK_SECONDS, []
        for resident in self.grid:
            try:
                self.grid.put(resident, *resident.where(clock)[0][:2])
            except Exception as ex:  # noqa: BLE001 - this one is given up, the others live on
                trouble.append(ex)
                self.interest.hide_one(resident)
                self.grid.remove(resident)
        x, y = player.position[:2]
        for manager in self.managers:
            try:
                manager.step(clock, x, y)
            except Exception as ex:  # noqa: BLE001 - it is tried again at the next look
                trouble.append(ex)
        trouble += self.interest.update(x, y)
        if trouble:
            raise trouble[0]                                   # the server counts it and names it once
