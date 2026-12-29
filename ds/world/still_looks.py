"""Effect, light and endless sound of a thing that stands beside another one (still_piece.py): one recipe for station_looks.py,
outpost_ruin.py and burning_body.py. No switch of its own: nobody calls it while those are off. The layout is fires.py's: script
2530 [5] shows an effect that stays, 132 + 113 a light, 132 [14] a sound. NEVER SENT to the game: each user has its own switch."""
from __future__ import annotations

from . import still_piece

EFFECT, LIGHT, LIGHT_PART = 2530, 132, 113


class Numbers:
    """The announced numbers of one module. Each is told to the game only while something of the module names it."""

    def __init__(self, first: int, paths) -> None:
        self.own = {path: first + n for n, path in enumerate(paths)}
        self.used: dict = {}                             # name -> the paths it names

    def take(self, name, *paths) -> dict | None:
        """{path: number}, or None when one of them has none: then nothing was announced."""
        from . import weapons
        out = {}
        for path in paths:
            number = still_piece.announce(self.own[path], path) if path in self.own else weapons.asset_number(path)
            if number is None:
                self._drop(out)
                return None
            out[path] = number
        self.used[name] = set(paths)
        return out

    def _drop(self, paths) -> None:
        still = set().union(*self.used.values()) if self.used else set()
        for path in set(paths) - still:
            if path in self.own:
                still_piece.forget(self.own[path], path)

    def give_back(self, name) -> None:
        self._drop(self.used.pop(name, ()))

    def clear(self) -> None:
        for name in list(self.used):
            self.give_back(name)


def lamp(at=(0.0, 0.0, 0.0), intensity: float = 10000.0, radius: float = 800.0, source: float = 6.0, temperature: float = 2500.0,
         draw: float = 10000.0, fade: float = 8000.0):
    """STU_LightSource with the members of the lights that were SEEN (torch.py)."""
    from . import torch as T, torch_more as M
    from .animals import Vector
    from .inventory import StructOf
    from .party_frame import Color
    return StructOf(*T.LIGHT_SOURCE, {M.PLACE: Vector(tuple(float(v) for v in at)), M.INTENSITY: intensity, M.COLOUR: Color(255, 255, 255),
                                      M.RADIUS: radius, M.DRAW: draw, M.FADE: fade, M.SOURCE: source, M.TEMPERATURE: temperature})


def parts(effect: int | None = None, light=None, loop: int | None = None) -> list:
    """The scripts of one helper; [] when it would show nothing."""
    from .fires import FLAME_ON, LIGHT_ON, SOUND_ON
    from .inventory import AssetRef
    if effect is None and light is None and loop is None:
        return []
    root = still_piece.quiet_root()
    if effect is not None:
        root = (1, EFFECT, dict(root[2], branch_value=FLAME_ON, var_values={4: AssetRef(effect)}))
    out, bits, values = [root], 0, {}
    if light is not None:
        bits |= LIGHT_ON
    if loop is not None:
        bits, values = bits | SOUND_ON, {2: AssetRef(loop)}
    if bits:
        out.append((2, LIGHT, dict(still_piece.shape(LIGHT, 19, 4), branch_value=bits, var_values=values)))
    if light is not None:
        out.append((3, LIGHT_PART, dict(still_piece.shape(LIGHT_PART, 2, 1), parent=2, branch_value=1, var_values={0: light})))
    return out


def turned(place, yaw: float, dx: float, dy: float, dz: float) -> tuple:
    """`place` and an offset in the frame of a thing that is turned by `yaw` degrees."""
    import math
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return place[0] + dx * c - dy * s, place[1] + dx * s + dy * c, place[2] + dz


def yaw_of(thing) -> float:
    turn = getattr(getattr(thing, "entity", None), "rotation", None)
    return float(turn[1]) if turn else 0.0
