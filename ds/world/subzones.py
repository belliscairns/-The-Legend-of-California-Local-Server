"""The game's 90 sub zones as the unit of what a player discovers (25 December 2026, swarm 13).

  ALTA_SUBZONES=count,names,colours      some of these with commas, or 1 for all; off without it, and then nothing here runs
    count     the challenges "Discover Subzones" (3 to 90) count the 90 regions of the game's map, not our 56 areas
    names     each region has a name of its own: the DISCOVERED banner and the second line at the top right say it
    colours   every open region keeps its danger colour on the map; without it only the newest 24 of one danger do
It needs ALTA_OUTPOSTS=1 and the world number 622 (map_places.py: only that picture of the regions was measured). `names` shows itself
through ALTA_DISCOVER (zone) and ALTA_HUD_TRACK (area), `colours` through ALTA_MAP_PLACES (tiers).

THE GAME (READ, emulator_out/swarm4/game-side/reader/out). DR_Component_MapDiscovery (857) keeps DiscoveredZones; one that is new fires
  CRD_Discover with the types Zone and Zone_Sub and the sub zone as its id, so each counts once in a life, and shows its name.
  data/challenges.json: the trackers of "Discover Subzones" have the condition Zone_Sub, with steps up to 80 (company) and 90
  (personal). With 56 areas those could not be reached.
OURS, for want of the real thing: a region's NAME is the place name (data/areas.json) nearest to its middle, of those that lie in it, no
  name twice; the real server's names of the 90 are in no file. Danger is still zones.py's. A region counts when map_fog.here says it
  opens (part `deep` of ALTA_MAP_FOG: two squares inside, as the game).
WHAT IS KEPT. The regions one has BEEN in, a list of its own beside the character ("subzones"): `/explored all` opens the map and must
  not finish a challenge. A save without it takes over the regions its map has open; if ALL are open (that command), only those in
  which it found a place. A count that is already higher (from the 56 areas) stays, and nothing counts twice: the count is
  brought up to the number of regions, never added to.
FORMS. None new. `colours` sends 3711 as map_places.py does, on further things 13320 to 13327, 24 regions each. The 90 names are announced
as 23900 to 23989, each only while it is on the screen (discovery.py's own rule)."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.subzones")

SWITCH, PARTS = "ALTA_SUBZONES", ("count", "names", "colours")
KEPT = "subzones"                                        # its name in the character's register
FIRST_NAME = 23900                                       # + the region's number, 0 to 89
FIRST_OUTLINE, CHUNKS = 13320, 3                         # two more things for each danger: 72 regions of one danger (36 is the most)

_now: "SubZones | None" = None
_warned: set = set()


def parts(text: str | None = None) -> frozenset:
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    names = {n.strip() for n in text.split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true", "all"}:
        return frozenset(PARTS)
    for name in sorted(names - set(PARTS) - _warned):
        _warned.add(name)
        log.warning("%s: nothing is called %r; there are: %s, or 1 for all", SWITCH, name, ", ".join(PARTS))
    return frozenset(names & set(PARTS))


def name_regions(regions, areas) -> dict:
    """{region: its name}: the place name nearest to its middle of those that lie in it, the regions with few names first."""
    from .hud_track import plain
    from .map_fog import middles
    spots = middles(regions)
    lying: dict[int, list] = {r: [] for r in regions.all}
    for area in areas.areas.values():
        for name, x, y in area.get("names") or ():
            region = regions.at(x, y)
            if region in lying and plain(name):
                lying[region].append((math.dist((x, y), spots.get(region, (x, y))), plain(name)))
    out, used = {}, set()
    for region in sorted(lying, key=lambda r: (len({n for _, n in lying[r]}), r)):
        name = next((n for _, n in sorted(lying[region]) if n.lower() not in used), None)
        if name:
            used.add(name.lower())
            out[region] = name
    return out


class SubZones:
    """One for each join; a manager of life.Life (four times a second)."""

    def __init__(self, server, known, regions, on: frozenset) -> None:
        self.server, self.world, self.known, self.regions, self.on = server, server.world, known, regions, on
        self._game = getattr(self.world, "things", None)
        self.names = name_regions(regions, known.areas) if known.areas is not None else {}
        self.by_text = {name: FIRST_NAME + region for region, name in self.names.items() if 0 <= region < 90}
        self.been: list[int] = []                        # the regions the player has been in, in order
        self._from_save = False
        self._synced = False

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    # -- kept with the character --
    def dump(self) -> dict:
        return {"version": 1, "seed": str(self.known.seed), "been": list(self.been)}

    def load(self, saved) -> None:
        if not isinstance(saved, dict) or str(saved.get("seed")) != str(self.known.seed) or not isinstance(saved.get("been"), list):
            return
        every = set(self.regions.all)
        self.been = list(dict.fromkeys(r for r in saved["been"] if type(r) is int and r in every))
        self._from_save = True

    def take_over(self) -> None:
        """A character from before this was kept: what its map has open, but not what /explored all opened."""
        if self._from_save:
            return
        self._from_save = True
        known, every = self.known, set(self.regions.all)
        rows = [r for r in known.regions if r in every]
        if not rows or len(set(rows)) == len(every):
            places = [known.by_key[k] for k in (*known.found["outpost"], *known.found["poi"]) if k in known.by_key]
            rows = [self.regions.at(*p.at[:2]) for p in places]
        self.been = [r for r in dict.fromkeys(rows) if r is not None]
        if self.been:
            log.info("[SUB ZONES] taken over from the save: %d regions", len(self.been))

    # -- four times a second --
    def step(self, clock: float, x: float, y: float) -> None:
        if not self.here():
            return
        from . import map_fog
        self.take_over()
        if not self._synced:
            self._synced = True
            self._recount()
        region = map_fog.here(self.regions, self.been, x, y)
        if region is None or region in self.been:
            return
        self.been.append(region)
        name = self.names.get(region, "")
        log.info("[SUB ZONES] region %d (%s): %d of %d", region, name or "no name", len(self.been), len(self.regions.all))
        from . import events
        areas = self.known.areas
        tier = areas.tiers.get(areas.at(x, y), 0) if areas is not None else 0
        events.tell("discover", what="subzone", name=name or f"Region {region}", id=region, tier=tier, place=(x, y))

    def _recount(self) -> None:
        """The counts of a character whose save knew other units."""
        from . import challenges
        tracker = challenges.current
        if "count" in self.on and self.been and tracker is not None:
            tracker.on_event("discover", {"what": "subzone", "id": self.been[-1], "name": "", "place": None})


# --- the hooks: each gives back what was there before when its part is off ---------------------------------------------
def _with(part: str) -> "SubZones | None":
    return _now if _now is not None and part in _now.on and _now.here() else None


def adds(conditions, facts: dict, count: float) -> float | None:
    """How much a discovery adds to an objective that asks for sub zones; None: not one of these. HOOK: challenges._adds."""
    me = _with("count")
    if me is None or facts.get("what") not in ("area", "subzone"):
        return None
    if not any(c.get("kind") == "Discover" and any(str(t).rsplit("TDiscoveryType_", 1)[-1] == "Zone_Sub" for t in (c.get("values") or {}).get("Types") or ())
               for c in conditions):
        return None
    return 0 if facts["what"] == "area" else max(0, len(me.been) - count)


def place_name(world, x: float, y: float) -> str:
    """The name of the region at x, y; "" without the part. HOOKS: hud_track._Join.step, discovery.Discovery._names."""
    me = _with("names")
    return me.names.get(me.regions.at(x, y), "") if me is not None and me.world is world else ""


def speaks(world) -> bool:
    """The banner goes by these regions, not by the 56 areas. HOOK: discovery.Discovery.heard."""
    me = _with("names")
    return me is not None and me.world is world and bool(me.names)


def number_of(text: str) -> int | None:
    """The announced number that belongs to a region's name. HOOK: discovery.number_for."""
    me = _with("names")
    return me.by_text.get(text) if me is not None else None


def is_own(number: int) -> bool:
    return FIRST_NAME <= number < FIRST_NAME + 90


def holds(number: int) -> bool:
    """This entity is one of the further outlines. HOOK: plant_gone.py."""
    return "colours" in parts() and FIRST_OUTLINE <= number < FIRST_OUTLINE + 4 * (CHUNKS - 1)


def outlines(found, tiers: dict, most: int, ids: dict) -> list:
    """[(the thing's number, the danger, its regions)] for the danger colours. HOOKS: map_places._outlines, map_fog.after.
    Off: the newest `most` of each danger on its one thing. On: all of them, `most` to a thing, in the order they were found,
    so a list only grows. An empty further thing is listed too: _show makes none for it, and takes one away that is there."""
    out = []
    for tier, number in ids.items():
        mine = tuple(r for r in found if tiers.get(r) == tier)
        if _with("colours") is None:
            out.append((number, tier, mine[-most:]))
            continue
        for chunk in range(CHUNKS):
            more = FIRST_OUTLINE + (tier - 1) * (CHUNKS - 1) + chunk - 1
            out.append((more if chunk else number, tier, mine[chunk * most:(chunk + 1) * most]))
    return out


def joined(server) -> "SubZones | None":
    """HOOK: ds/server.py _join_windows, before discovery and hud_track. None without the switch."""
    global _now
    before, _now = _now, None
    life = getattr(server.world, "life", None)
    if before is not None and life is not None and before in life.managers:
        life.managers.remove(before)
    on = parts()
    if not on:
        return None
    from . import map_places, outposts, progress_save
    known = outposts.of(server.world)
    regions = map_places.load_regions(known) if known is not None and life is not None else None
    if regions is None:
        log.warning("[SUB ZONES] %s needs ALTA_OUTPOSTS=1 and the world 622: the 56 areas stay the unit", SWITCH)
        return None
    _now = made = SubZones(server, known, regions, on)
    progress_save.keep(progress_save.character_register(server), KEPT, made.dump, made.load)
    life.managers.append(made)
    log.info("[SUB ZONES] on: %s; %d regions, %d with a name", ", ".join(sorted(on)), len(regions.all), len(made.names))
    return made
