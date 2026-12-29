"""Where everything is: a grid over the map, so that "what is near this place" does not have to look at the whole world."""
from __future__ import annotations

import math


class Grid:
    """Anything that can be a dictionary key, each at one place (x, y). `cell`: the side of a square, in units."""

    def __init__(self, cell: float = 5_000.0) -> None:
        self.cell = float(cell)
        self._places: dict = {}                                # item -> (x, y)
        self._cells: dict[tuple[int, int], dict] = {}          # square -> the items in it (a dict keeps their order)

    def _square(self, x: float, y: float) -> tuple[int, int]:
        return math.floor(x / self.cell), math.floor(y / self.cell)

    def put(self, item, x: float, y: float) -> None:
        """The item is here now, whether or not it was somewhere else before."""
        new, old = self._square(x, y), self._places.get(item)
        if old is not None and self._square(*old) != new:
            self.remove(item)
        self._places[item] = (x, y)
        self._cells.setdefault(new, {})[item] = None

    def remove(self, item) -> bool:
        place = self._places.pop(item, None)
        if place is None:
            return False
        square = self._square(*place)
        del self._cells[square][item]
        if not self._cells[square]:
            del self._cells[square]
        return True

    def near(self, x: float, y: float, radius: float) -> list[tuple[float, object]]:
        """(distance, item) of everything within `radius`, nearest first."""
        (i0, j0), (i1, j1) = self._square(x - radius, y - radius), self._square(x + radius, y + radius)
        found = []
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                for item in self._cells.get((i, j), ()):
                    px, py = self._places[item]
                    distance = math.hypot(px - x, py - y)
                    if distance <= radius:
                        found.append((distance, item))
        found.sort(key=lambda one: one[0])
        return found

    def __contains__(self, item) -> bool:
        return item in self._places

    def __iter__(self):
        return iter(list(self._places))                        # a copy: the caller may move or remove while it goes

    def __len__(self) -> int:
        return len(self._places)
