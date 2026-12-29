"""What crafting, stations and upgrades may take their materials from: the backpack, and the storage cabinet of the claim.

Off (ALTA_STATION_WORK without the word "boxes") every function here is trade.plan / trade.take_out on the backpack alone.

READ, emulator_out/swarm4/game-side/reader/out:
  * DR_Component_CraftingManager.txt lines 305, 1016, 1596: what is counted and taken is Crafter.IStorageAccess.All;
  * DR_StorageCabinet.txt state [10]: a storage CABINET (its script is on DCR_StorageCabinet and DCR_StorageCrate) gives access to all
    players who stand on its land claim, however far off they are on it. DR_StorageBox.txt has no such part: a plain storage box and
    the shipping bin are NOT counted. A remote cabinet (pantry, icebox ...) keeps its things in the main one, so they count.
OURS:
  * a cabinet that stands on no claim (the server lets things stand anywhere) gives access within OFF_CLAIM;
  * the backpack pays first;
  * the game's own crafting window (K) still counts the backpack only: it counts by itself, and the cabinet is no thing of the game's there."""
from __future__ import annotations

import math

from . import trade as _trade

OFF_CLAIM = 2000.0


class Take:
    """What plan() found: `bag` {slot: how many}, `boxes` [(the box, item, how many)]."""

    def __init__(self, bag: dict, boxes: list) -> None:
        self.bag, self.boxes = bag, boxes


def boxes(trade) -> list:
    """The storage.Box of every cabinet the player may take from now; [] while it is off."""
    from . import station_work
    if not station_work.has("boxes"):
        return []
    from . import storage
    store, player = storage.of(trade), getattr(trade.world, "player", None)
    if store is None or player is None or not storage.wanted():
        return []
    at, building, out = player.position[:2], trade.placing.building, []
    claims = building.claims() if building is not None else []
    for number, key in sorted(trade.placing.up.items()):
        thing = trade.world.things.get(number)
        if key not in storage.MAIN or thing is None:
            continue
        x, y = thing.place[:2]
        mine = [c for c in claims if c.holds(x, y)]
        if any(c.holds(*at) for c in mine) if mine else math.dist(at, (x, y)) <= OFF_CLAIM:
            out.append(store.box(number))
    return [b for b in out if b is not None]


def have(trade, keys) -> float:
    """How many of these (one item or a list of which any will do) the player can use."""
    named = [keys] if isinstance(keys, str) else keys
    return _trade.have(trade.bag, keys) + sum(box.count(k) for box in boxes(trade) for k in named)


def plan(trade, costs, times: float = 1) -> tuple[Take, list]:
    """trade.plan over all of it: (what to take, [(items, how many are missing)])."""
    take, short = _trade.plan(trade.bag, costs, times)
    out, left = Take(take, []), []
    there = [(box, box.items()) for box in boxes(trade)] if short else []
    for keys, count in short:
        for box, items in there:
            for key in keys:
                n = min(count, items.get(key, 0.0))
                if n > 0:
                    items[key] -= n
                    count -= n
                    out.boxes.append((box, key, n))
        if count > 0:
            left.append((keys, count))
    return out, left


def take_out(trade, take: Take) -> dict[str, float]:
    """Takes what plan() found. -> {item: how many}."""
    out = _trade.take_out(trade.bag, take.bag)
    for box, key, n in take.boxes:
        got = box.take(key, n)
        out[key] = out.get(key, 0) + got
    return out
