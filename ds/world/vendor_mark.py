"""The wandering vendor on the map and on the compass (swarm 13, round 2, worker 5).

  ALTA_VENDOR_MARK=1      while Salvador Rojas (or the prospector, by day) stands at an outpost the player has found, a mark of his own is there.
                          Needs ALTA_WANDERERS, ALTA_MAP, ALTA_MAP_ZOOM; on the compass within 500 m, with ALTA_COMPASS. Off: the same bytes

The form is the one of the player's own marks (waymarks.Hand: 1656, 137, 159, and 155 with the compass), which is the outposts' mark, SEEN.
READ (all_DCR.txt, DCR_WorldEvent_WanderingVendor): the game's event has the picture T_WorldEvent_Icon_WanderingVendor and says no word when he comes.
OURS: that picture has no number in the game's dictionary, so the round icon of the general store stands for it; the outpost's own mark is a few
metres beside it, so on the far map one lies over the other; only at outposts the player has found, as the red line of wanderers.py."""
from __future__ import annotations

import logging
from collections import deque

from . import habitat, map_places, waymarks, worldmap
from .. import switches

log = logging.getLogger("ds.vendor_mark")

SWITCH = "ALTA_VENDOR_MARK"
IDS = tuple(range(14560, 14568))                         # one that leaves keeps its number for a while
ICON = 4819                                              # the black market's (lawless.ICONS): in the game's own list, SEEN on outposts' marks
TITLES = {"vendor": (32400, "Wandering Vendor"), "prospector": (32401, "Prospector")}
_now: "VendorMark | None" = None


class VendorMark:
    """One for each join, a manager of life.Life."""

    def __init__(self, server) -> None:
        self.server, self.world, self.off = server, server.world, False
        self.hand = waymarks.Hand(self.world, int(server.body_entity_id or 3))
        self.hand._free = deque(IDS)

    def wanted(self) -> dict:
        from . import world_events
        men = getattr(self.world, "wanderers", None)
        if men is None:
            return {}
        out, stops, night = {}, men.stops(), habitat.sky(habitat.now(self.world)).night
        for name, man in men.men.items():
            place = stops.get(man.stop)
            if place is None or place.key not in men.outposts.found["outpost"] or (night and name != "vendor") \
                    or world_events.shut(self.world, place.key):
                continue
            number, words = TITLES[name]
            out[name] = ICON, {number: words}, number, tuple(men.spot(place, name)[0])
        return out

    def step(self, clock: float, x: float, y: float) -> None:
        if self.off or _now is not self or not self.hand.here() or getattr(self.world, "producer", None) is None:
            return
        try:
            self.hand.show(clock, self.wanted())
        except Exception as ex:  # noqa: BLE001 - the trader without his mark is better than a step that fails four times a second
            self.off = True
            log.warning("[VENDOR MARK] none in this join: %s: %s", type(ex).__name__, ex)


def numbers() -> list:
    """HOOK waymarks.Waymarks._rows: the marks there are, for the compass."""
    return [mark[0] for mark in _now.hand.marks.values()] if _now is not None and _now.hand.here() else []


def joined(server) -> VendorMark | None:
    """HOOK ds/server.py: one of the parts by name."""
    global _now
    life = getattr(server.world, "life", None)
    for before in [m for m in getattr(life, "managers", ()) if isinstance(m, VendorMark)]:
        life.managers.remove(before)
    _now = None
    if not switches.on(SWITCH):
        return None
    if life is None or getattr(server.world, "wanderers", None) is None or not worldmap.wanted()[0]:
        log.warning("[VENDOR MARK] %s needs ALTA_WANDERERS and ALTA_MAP=1: nothing is marked", SWITCH)
        return None
    if why := map_places.misfit("places"):
        log.warning("[VENDOR MARK] left out: %s", why)
        return None
    from . import producer
    for number, _ in TITLES.values():
        producer.ANNOUNCED.pop(number, None)             # what the join before had no time to take back
    server.world._numbers.update(IDS)                    # no thing of the world takes a mark's number
    _now = made = VendorMark(server)
    life.managers.append(made)
    return made
