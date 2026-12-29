"""Two more chests at the settlements, dealt with town_chests.py's own (swarm 13, round 2, worker 5).

  ALTA_MORE_CHESTS=ship,caches      1 is both. Needs ALTA_TOWN_CHESTS; caches also ALTA_LAWLESS. Off: the same chests at the same places as before
      ship     a Ship's Treasure in each wreck (ShipwreckA to C)
      caches   Contraband Caches that always stand in a stronghold on lawless land, outside the event too
NOT SEEN in the game: offline only (tests/test_round2_w5.py). No new form: they are drawn as a Small and as a Medium Chest.

READ (all_DCR, all_STUI, data/loot_tables.json): DCR_SPOI_ShipwreckLoot has the Small Chest's mesh, the table LootTable_Shipwreck_ChestLoot (10 to
15 gold coins, a gold bar 5 in 100 from danger 2 on) and the Medium Chest's sounds (loot_window.py has them). Looting it makes the place come anew
(TriggerPOIRespawnOnLoot): here it is back after town_chests.AGAIN as every chest. Its channel fills 4 to 6 points of the game's own wreck.
A Contraband Cache is 8 in 104 of the dice of a generic chest while the place is lawless: town_chests.py throws them already, so without this file a
lawless stronghold has some by luck, and a small one often none.
OURS: ONE treasure for a wreck, for the wrecks of this world have no such points: it takes a chest's place that is free. HOW MANY caches (CACHES).
Its own recipe has no number in the game's list, so it is sent as a Small Chest (as the strongbox is a Stronghold Chest) with its own name at the
button. Saved with the other chests of the town (town_chests.dump), by the names "ship" and "cache:N"."""
from __future__ import annotations

import logging
import math
import random

from .. import switches

log = logging.getLogger("ds.more_chests")

SWITCH, WORDS = "ALTA_MORE_CHESTS", ("ship", "caches")
SHIP, SHIP_LOOK, NAME = "spoi_shipwreck_loot", "chest_small", ("Content", "SPOI_ShipwreckLoot.Name")
WRECKS = ("ShipwreckA", "ShipwreckB", "ShipwreckC")
CACHES = {"small": 1, "medium": 2, "large": 3}           # OURS
CLEAR = 250.0                                            # OURS: units to every other chest of the place (lawless_events.py)


def words() -> frozenset:
    text = switches.text(SWITCH).strip().lower()
    if switches.is_on(text):
        return frozenset(WORDS)
    return frozenset(word.strip() for word in text.split(",")) & frozenset(WORDS)


def _lawless(place) -> bool:
    """It lies in a lawless region for good: an event that makes it so for ten minutes does not count."""
    from . import lawless
    part = lawless.now()
    return (part is not None and part.source is not None and part.source.at(*place.at[:2]) in part.regions
            and not part.safe(*place.at[:2]))


def with_more(chests, place, spots: list) -> list:
    """HOOK town_chests.TownChests.filled: its spots with ours behind them; the same list without the switch."""
    want = words()
    if not want:
        return spots
    from . import lawless, loot, town_chests
    from .townsfolk import _turned
    ship = "ship" in want and place.kind in WRECKS and SHIP in loot.boxes()
    size = chests.size[place.kind]
    many = CACHES.get(size, 0) if "caches" in want and lawless.CACHE in loot.boxes() and _lawless(place) else 0
    if not ship and not many:
        return spots
    lists = town_chests.layouts().get(place.kind) or {}
    rng = random.Random(f"{chests.seed} more chests {place.key}")        # dice of its own: the others stay where they were
    free = [_turned(place, *row) for word in ("generic", "main") for row in lists.get(word) or ()]
    rng.shuffle(free)
    out = list(spots)

    def put(key: str, sort: str, kind: str) -> None:
        for wide in (CLEAR, 120.0):                      # a wreck is small: nearer, but never in another one
            for at, yaw in free:
                if all(math.dist(at, spot.at) > wide for spot in out):
                    out.append(town_chests.Spot(key, sort, kind, at, yaw))
                    return
        log.info("[MORE CHESTS] no free place for %s at %s", kind, place.name)
    if ship:
        put("ship", "ship", SHIP)
    for n in range(many):
        put(f"cache:{n}", "cache", lawless.CACHE)
    return out


def drawn(kind: str, row: dict) -> dict:
    """HOOK loot.Loot.add_box: the row of the box this one is drawn as."""
    if kind != SHIP or not words():
        return row
    from . import loot
    return loot.boxes().get(SHIP_LOOK, row)


def shown(chests, spot) -> None:
    """HOOK town_chests._show: the button says its own name, not the Small Chest's."""
    if spot.fixed == SHIP and spot.number is not None:
        from . import prompts
        prompts.show(chests.world, spot.number, "chest", NAME)
