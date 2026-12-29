"""A value that moves by itself (Alta::FDSChaser, 16 bytes), as the game counts it. The server sends it once, when it
changes; the game works out every moment in between.

READ 22 December 2026 from the program (emulator_out/ghidra/out/step6/chaser/): value 149e09e30, target time 149e09ac0,
the three ways to make one 149e07fb0 / 149e07fd0 / 149e07ff0, With... 149e0ad40, 149e0ae00, 149e0ae40, 149e0aea0.
Four members: StartTime.Frames (int), StartValue, Rate (a second), TargetValue. The sign of Frames says which kind it is:
  Frames > 0:  moves from StartValue to TargetValue and stops there. Rate has no sign: the target gives the direction.
  Frames <= 0: has no target, never stops; the start frame is -Frames and the sign of Rate gives the direction.
A frame is 0.016 s (double at 14c0c8718). Frames are the numbers of the game's fixed steps, the ones our messages carry.
"""
from __future__ import annotations

from dataclasses import dataclass

SECONDS_PER_FRAME = 0.016


@dataclass(frozen=True)
class Chaser:
    frames: int
    start: float
    rate: float = 0.0
    target: float = 0.0

    @classmethod
    def still(cls, now: int, value: float) -> "Chaser":
        """The script's Chaser(value)."""
        return cls(-int(now), value)

    @classmethod
    def running(cls, now: int, value: float, rate: float) -> "Chaser":
        """The script's Chaser(value, rate): goes on for ever."""
        return cls(-int(now), value, rate)

    @classmethod
    def towards(cls, now: int, value: float, rate: float, target: float) -> "Chaser":
        """The script's Chaser(value, rate, target): `rate` a second, stops at the target."""
        if now < 1:
            raise ValueError("a chaser with a target needs a start frame of 1 or more: 0 means 'no target'")
        return cls(int(now), value, rate, target)

    def value(self, frame: int) -> float:
        step = self.rate * SECONDS_PER_FRAME
        if self.frames < 1:
            return step * (self.frames + frame) + self.start
        if self.start == self.target:
            return self.target
        moved = (frame - self.frames) * step
        if self.target <= self.start:
            return max(self.start - moved, self.target)
        return min(self.start + moved, self.target)

    def at_target(self, frame: int) -> bool:
        return self.frames > 0 and self.value(frame) == self.target

    # For inventory.Asker and producer.write_variable_scope: a value with write_delta() writes itself.
    empty = False

    def write_delta(self, p) -> int:
        """After the yes that the variable changed at all. A struct has no tag; each member is one question. StartTime is
        a struct inside it, with one member of its own (Frames), so it takes one yes more."""
        from .inventory import Asker
        from .producer import TAG_PRIM, _write_float, _write_int_delta
        q = Asker(p)
        if self.frames:
            q.yes()
            q.yes(TAG_PRIM)
            _write_int_delta(p, self.frames)
        else:
            q.no()                                       # StartTime unchanged: its member is not asked for
        for number in (self.start, self.rate, self.target):
            if number:
                q.yes(TAG_PRIM)
                _write_float(p, float(number))
            else:
                q.no()
        return q.noes
