"""A look every so often for the small parts of the economy (journal.py, post.py, wanderers.py ...), with or without life.Life.

    regular.every(world, "post", 1.0, look)      look(clock, x, y) from now on; the same name again (a new join) replaces it
    regular.stop(world, "post")

The clock is world.life_clock: the seconds somebody was in the world. A look that fails is logged once and tried again."""
from __future__ import annotations

import logging

log = logging.getLogger("ds.regular")


def every(world, name: str, seconds: float, look) -> None:
    looks = world.__dict__.setdefault("_regular", {})
    looks[name] = look
    said = []

    def go() -> None:
        if looks.get(name) is not look or world.__dict__.get("_regular") is not looks:
            return                                       # another join has its own
        world.at(world.clock + seconds, go)
        player = getattr(world, "player", None)
        if player is None:
            return
        try:
            look(getattr(world, "life_clock", world.clock), *player.position[:2])
        except Exception as ex:  # noqa: BLE001 - the player comes first
            if not said:
                said.append(1)
                log.exception("[REGULAR] %s failed and is tried again: %s", name, ex)
    world.at(world.clock + seconds, go)


def stop(world, name: str) -> None:
    world.__dict__.get("_regular", {}).pop(name, None)
