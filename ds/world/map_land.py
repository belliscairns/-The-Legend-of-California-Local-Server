"""Only lawless land is hatched on the map, when wished (25 December 2026). NOT SEEN in a game yet.

  ALTA_MAP_LAND=hatch   only LAWLESS regions are outlined, in the colour of their danger, as the game does it; common land has no
                        colour then. Needs ALTA_LAWLESS=1: without it the outlines stay as they were
Off: every byte as before. That every found region has its colour is subzones.py's work (ALTA_SUBZONES=colours).

READ (reader DR_Map states 11 and 12, DR_MapAnnotation_LawlessZones): the game makes one thing 3711 for each danger, with the lawless
regions of that danger, and nothing else on its map is hatched. The soft colours of all other land are 5536, which has no variable
that could be sent: it draws out of the game's own picture of the regions, and who fills that is not known (SEEN: all purple here).
All other scripts that outline regions (3721 for events, the job's) have one fixed colour (READ: they give the widget no Color).
So there is no form for a danger's colour WITHOUT hatching. That is why `hatch` is a word of its own, and the owner's choice."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.map_land")

SWITCH, WORDS = "ALTA_MAP_LAND", ("hatch",)
_warned: set = set()


def words(text: str | None = None) -> frozenset:
    """What ALTA_MAP_LAND switches on; empty = off."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    names = {n.strip() for n in text.split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true"}:
        names = names - {"1", "on", "yes", "true"} | {"hatch"}
    for name in sorted(names - set(WORDS) - _warned):
        _warned.add(name)
        log.warning("%s: nothing is called %r; there are: %s", SWITCH, name, ", ".join(WORDS))
    return frozenset(names & set(WORDS))


def lawless_regions() -> frozenset | None:
    """The numbers of the lawless regions of this world; None when there is no lawless land."""
    from . import lawless
    part = lawless.now()
    return frozenset(part.regions) if part is not None and part.regions else None


def hatched(made, found):
    """The found regions that are outlined. HOOK: map_places.MapPlaces._outlines, map_fog.after. Without the switch: all of them."""
    only = lawless_regions() if words() else None
    return found if only is None else tuple(r for r in found if r in only)
