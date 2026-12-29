"""The cover of the map of the key M: what uncovers it, and a command to look at it (25 December 2026, swarm 12, worker 8).

FOUND OUT FIRST. The map IS covered on this server, since 24 December 2026: map_places.py, part `fog` of ALTA_MAP_PLACES, on in
run_everything.bat. It is the game's own form and it is SEEN (hidden runs 031712, 034058, 041005). In the owner's own session of
24 December 14:16 the server sent it, and the game's log shows its cover widget at work on one found region, then on two. This
file adds what was still different from the game, and a command. It sends no new kind of thing.

  ALTA_MAP_FOG=1       all of these; or some of them, with commas (for the start file name the parts: 1 has all four):
    deep     a region opens when one stands two squares of the map (16 m) inside it, not on its first square, as in the game
    empty    the cover is there before anything is found (somebody new who stands in no region, in the sea): all is covered
    shorter  /explored may make a list of regions SHORTER on a thing the game has (the cover, an outline). Never SEEN
    anew     /explored may EMPTY such a list: the thing leaves the map and comes again under its number. Never SEEN
  Off without it: nothing here changes a byte (tests/test_map_fog.py compares with the server from before this file), and
  no command can make the server send one of the three forms that were never SEEN: it says which part it needs and changes
  nothing (WHAT THE COMMAND MAY SEND). The command needs the cover itself (ALTA_MAP=1, ALTA_OUTPOSTS=1, ALTA_MAP_PLACES with fog).
    /explored             how much of the map is uncovered, and whether the ground one stands on is. It sends nothing
    /explored all         every region is found (as the game's own cheat Zones.UnlockAllSubzones: READ, action 63 adds every
                          sub zone to DiscoveredZones). The lists only grow: the form of a region that opens. See THE 51
    /explored none        OURS: all is covered again but the region one stands in, to explore anew. It is NOT the game's
                          cheat Zones.LockAllSubzones: that one empties the whole list, also where one stands (READ: action
                          65). In no region (the sea) the regions of the places found before come back, as for a save
                          from before the regions were kept (map_places._found). Parts: shorter, anew
    /explored show 60     a TEST of the picture: the cover lists 60 regions as found, the one you stand in last. What is
                          found and saved does not change. /explored show off ends it, a new join too. See THE 51.
                          More regions than the cover lists now: no part. Fewer: shorter. `show 0`: anew and empty

HOW THE GAME DOES IT (READ, emulator_out/swarm4/game-side/reader/out)
  Who keeps it. DR_Component_MapDiscovery (857, on the player's body): DiscoveredZones, a list of sub zones, SAVED (state 19),
    only in the body's own form (member 3). Each sub zone (DR_SubZone) keeps DiscoveredByPlayers as well, SAVED.
  What uncovers. Track Zones (state 7, ZoneHysteresisTexelDepth 2) gives the sub zone one stands in, and the one that one is two
    squares inside. A new body: the sub zone it stands in, at once (states 24 and 62). After that: the one two squares inside,
    when it is not in the list (actions 57 and 58, then 37 to 43). With it come the banner, a sound by the danger and
    CRD_Discover for the challenges. No time and no radius: the whole sub zone, at the first steps into it.
  What is sent. One thing for the party, made by DR_Party state 25: DR_MapAnnotation_FogOfWar (2528). Remote members: 0
    AllRegionIds (a list of numbers, each sub zone's region number), 1 RegionIds (those anybody of the party has found), 2 Party.
    Layer FogOfWar, never placed, seen by the party. It goes out again when a list changes, and nothing in between.
    DR_MapAnnotation_UndiscoveredZones (2479, made by DR_Player_Map) is the same at opacity 0.6 for what the player alone has
    not found; with one player it shows nothing the full cover does not hide. NOT SENT here.
  The picture. WBP_MapAnnotation_FogOfWar with the material M_FogOfWar paints from the two lists. Which ground is which region
    the game makes at every start; data/map_regions.bin is that, MEASURED for world 622 (map_places.py).
  WIKI: "Discover Subzones x90", "Travel to unrevealed sections of the map": 90 sub zones, as measured.

WHAT IT COSTS (MEASURED, tests/test_map_fog.py). The cover's thing is 134 bits. Its scripts: 6,689 bits with nothing found,
6,728 with one region, about 66 more for each further one, 12,609 with all 90. They go out once at a join and once for each
region that opens; at rest the cover costs nothing (Entity.quiet). map_places.py wants 14,000 bits of room before it makes it.

THE 51 (SETTLED 25 December 2026: run 051234 showed 60 regions and then all 90, and every one was open. What follows is how it
looked before. MEASURED in the game's own log of the owner's session). Each time the map opened, the cover's widget
read its list of found regions at the places 0 to 50, whatever its length ("Attempted to access index 50 from array
'InputRegionIds' of length 1"). INFERRED: it may paint only the first 51 found regions. `/explored show 60` puts the region one
stands in at the last place: if the ground under the arrow is covered then, and open with `show 51`, that is the case. It was not:
the map paints them all.

A LIST WITH NOTHING IN IT. "Nothing found" is written by leaving member 1 out, which is the script's own start value (READ:
RegionIds = empty). An empty list in its place would be written as "this member changed, and nothing in it did": a form no
script here ever sent. map_places.MapPlaces._cover leaves it out since this file. That says "empty" only to a cover the game
does not have yet. So when the list of a cover that is on the map becomes empty (/explored none in the sea, /explored show
0), the cover leaves the world, as a mark of the map does, and a new one comes under the same number. The same for the
outline of a danger whose regions are all covered again. A list that gets SHORTER but not empty goes out as a list always
does, its length first. Neither was ever SEEN: see the hidden runs.

WHAT THE COMMAND MAY SEND. Three forms here were never SEEN in a game, and each waits behind a part of its own, off:
  shorter  a list with fewer regions than before, to a thing the game has
  anew     a thing of the map that leaves because its list is empty, and the same number coming again later
  empty    a cover without member 1
They are guarded twice. `command` works out what the next look would write (`after`, `missing`) and refuses before it
changes anything. And `told`, the hook where map_places notes a list, keeps the list a thing has when a shorter or an empty
one comes without its part: so nothing else can send them either. One hidden run can show each: shorter with `show 60`
then `show 10`; anew with `/explored all` then `/explored none` (shorter is needed too); empty with `show 0` (all three).

OURS: the cover alone when nothing is found (part `empty`; the game never has a body in no sub zone on land); the command,
and what `/explored none` leaves open."""
from __future__ import annotations

import logging
import math
import weakref
from types import SimpleNamespace

from .. import switches

log = logging.getLogger("ds.map_fog")

SWITCH, PARTS = "ALTA_MAP_FOG", ("deep", "empty", "shorter", "anew")
UNSEEN = {"shorter": "a list of regions gets shorter on a thing the game has",       # what each part lets the command send
          "anew": "the cover or an outline leaves the map with an empty list, to come again under its number",
          "empty": "a cover that lists no found region"}
DEEP = 2                                                 # READ: ZoneHysteresisTexelDepth, squares of the picture of the regions
SPARSE = 8                                               # every so many squares is looked at to find a region's middle

_shows: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()      # a join's MapPlaces -> the regions its cover lists for a test
_middles: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()    # the regions -> {number: (x, y)}
_warned: set = set()
_kept: set = set()                                       # (thing, part) that `told` held back and said so once


def parts(text: str | None = None) -> frozenset:
    """What ALTA_MAP_FOG switches on; empty = off."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    names = {n.strip() for n in text.split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true", "all"}:
        return frozenset(PARTS)
    for name in sorted(names - set(PARTS) - _warned):
        _warned.add(name)
        log.warning("%s: nothing is called %r; there are: %s, or 1 for all", SWITCH, name, ", ".join(PARTS))
    return frozenset(names & set(PARTS))


# --- the four hooks of map_places.py: each gives back what was there before when its part is off --------------------------
def here(regions, found, x: float, y: float) -> int | None:
    """The region that opens for somebody who stands at x, y; None when none does. HOOK: map_places.MapPlaces._found.
    Part `deep`: one that is not found yet opens only two squares inside it (the sea beside it does not hold it back). The
    first region of all opens where one stands (READ: states 24 and 62 of 857, for a body that was never saved)."""
    at = regions.at(x, y)
    if at is None or at in found or not found or "deep" not in parts():
        return at
    for row in range(-DEEP, DEEP + 1):
        for column in range(-DEEP, DEEP + 1):
            other = regions.at(x + column * regions.cell, y + row * regions.cell)
            if other is not None and other != at:
                return None                              # the border is too near: not yet
    return at


def cover_alone(made, number: int) -> bool:
    """The cover is made although its list of found regions is empty: part `empty` only (`/explored show 0` asks for it).
    HOOK: map_places.MapPlaces._show. Never for an outline."""
    from . import map_places
    return number == map_places.FOG_ID and "empty" in parts()


def needs(made, number: int, regions: tuple) -> str | None:
    """The part without which this list must not be noted for the cover or an outline; None: it needs none. A list that is
    as long as before or longer, and every list of a thing the game does not have, is what the server sent before this file."""
    old = made.lists.get(number) or ()
    if len(regions) >= len(old) or number not in made.world.producer.entities:
        return None
    return "shorter" if regions else "anew"


def told(made, number: int, regions: tuple) -> tuple:
    """The list that map_places notes for the cover or an outline. HOOK: map_places.MapPlaces._show, before it notes it.
    What needs no part comes back as it is: all that ever happened before this file (what is found never gets less by
    itself). A SHORTER list on a thing the game has goes through with part `shorter` only. An EMPTY one cannot be told to
    such a thing at all (left out means "as it was"): with part `anew` the thing leaves the world, and _show makes it again
    with the next region, the cover at once when cover_alone says so. Without its part the thing keeps the list it has:
    the server sends nothing. `command` refuses before it comes to that; this holds for whatever else may shorten a list."""
    need = needs(made, number, regions)
    if need is None:
        return regions
    if need not in parts():
        if (number, need) not in _kept:
            _kept.add((number, need))
            log.warning("[MAP FOG] thing %d keeps its %d regions: %d would need the part %s of %s (%s)", number,
                        len(made.lists[number]), len(regions), need, SWITCH, UNSEEN[need])
        return made.lists[number]
    if not regions and made.world.producer.remove_entity(number):
        log.info("[MAP FOG] thing %d lists no region any more: it leaves the map", number)
    return regions


def listed(made, found: tuple) -> tuple:
    """The regions the cover lists as found: those that are, or what `/explored show` asked for. HOOK: MapPlaces._cover."""
    return _shows.get(made, found)


# --- the command -----------------------------------------------------------------------------------------------------
def now(world):
    """This join's map_places.MapPlaces when it draws the cover; else None."""
    from . import map_places
    life = getattr(world, "life", None)
    for manager in getattr(life, "managers", ()) or ():
        if isinstance(manager, map_places.MapPlaces) and manager.here() and "fog" in manager.on and manager.regions is not None:
            return manager
    return None


def middles(regions) -> dict:
    """{region: (x, y)} the middle of each region's ground, from every eighth square: near enough to say which lie near."""
    known = _middles.get(regions)
    if known is None:
        sums: dict[int, list] = {}
        for row in range(SPARSE // 2, regions.height, SPARSE):
            for column in range(SPARSE // 2, regions.width, SPARSE):
                x, y = regions.x0 + (column + 0.5) * regions.cell, regions.y0 + (row + 0.5) * regions.cell
                region = regions.at(x, y)
                if region is not None:
                    one = sums.setdefault(region, [0.0, 0.0, 0])
                    one[0], one[1], one[2] = one[0] + x, one[1] + y, one[2] + 1
        known = _middles[regions] = {region: (sx / n, sy / n) for region, (sx, sy, n) in sums.items()}
    return known


def for_show(regions, count: int, x: float, y: float) -> tuple:
    """`count` regions for a test of the picture: the nearest ones, and the one that holds x, y as the LAST of them."""
    at = regions.at(x, y)
    spots = middles(regions)
    near = sorted((r for r in regions.all if r != at), key=lambda r: (math.dist(spots[r], (x, y)) if r in spots else math.inf, r))
    if at is None:
        return tuple(near[:count])
    return tuple(near[:max(0, count - 1)]) + ((at,) if count else ())


_AS_IT_IS = object()


def after(made, known, x: float, y: float, found=None, shown=_AS_IT_IS) -> dict:
    """{number: the list the next look of map_places would note} for the cover and the outlines, were `found` the regions
    that are found (None: those that are) and `shown` the test of the picture (left out: as it is, None: no test).
    Nothing is changed. A region that is just about to open is left out: a list that grows needs no part."""
    from . import map_places
    rows = tuple(known.regions)
    if found is not None:                                # map_places' own rule fills in a copy: the regions of the found places
        rows = tuple(made._found(SimpleNamespace(regions=list(found), found=known.found, by_key=known.by_key), x, y))
    shown = _shows.get(made) if shown is _AS_IT_IS else shown
    lists = {}
    if "fog" in made.on:
        lists[map_places.FOG_ID] = rows if shown is None else tuple(shown)
    if "tiers" in made.on:
        from . import map_land, subzones                 # ALTA_MAP_LAND: only lawless land. ALTA_SUBZONES=colours: more than 24. Off: as it was
        for number, _, mine in subzones.outlines(map_land.hatched(made, rows), made.regions.tiers, map_places.OUTLINED, map_places.OUTLINE_IDS):
            lists[number] = mine
    return lists


def missing(made, lists: dict, also=()) -> list:
    """The parts that are off and that these lists would need (`also`: parts needed for another reason)."""
    need = set(also) | {needs(made, number, regions) for number, regions in lists.items()}
    on = parts()
    return [part for part in PARTS if part in need and part not in on]


def allowed(made, lists: dict, also=()) -> None:
    """ValueError when the game would be sent a form that was never SEEN and whose part is off."""
    lacking = missing(made, lists, also)
    if lacking:
        raise ValueError(f"this would send what was never seen in a game ({'; '.join(UNSEEN[part] for part in lacking)}). Nothing "
                         f"was changed. It needs {' and '.join(lacking)} in {SWITCH} of the start file, beside what stands there")


def command(ds, rest: str = "") -> str:
    """/explored, /explored all, none, show 60, show off. A ValueError says in a sentence why it cannot be done; then
    nothing was changed."""
    from . import map_places, outposts
    world = ds.world
    made, known, player = now(world), outposts.of(world), getattr(world, "player", None)
    if made is None or known is None or player is None:
        raise ValueError("the map has no cover here: it needs ALTA_MAP=1, ALTA_OUTPOSTS=1, ALTA_MAP_PLACES with fog, and the world number 622")
    regions, (x, y) = made.regions, player.position[:2]
    every, at = len(regions.all), regions.at(x, y)
    words = rest.lower().split()
    if not words:
        found = [r for r in known.regions if r in regions.all]
        if at is None:
            where = "You stand in no region (the sea, or outside the map)."
        elif at in known.regions:
            where = f"The region you stand in ({at}) is uncovered."
        elif "deep" in parts():
            where = f"The region you stand in ({at}) is still covered: it opens {DEEP * regions.cell / 100:g} to 30 m inside it."
        else:
            where = f"The region you stand in ({at}) is still covered: it opens with the server's next look."
        test = f" A test shows {len(_shows[made])} regions instead: /explored show off ends it." if made in _shows else ""
        return f"The map: {len(found)} of {every} regions are uncovered. {where}{test}"
    if words == ["all"]:                                 # the lists only grow: no part
        known.regions.extend([r for r in regions.all if r not in known.regions])
        log.info("[MAP FOG] /explored all: %d regions are found now", len(known.regions))
        test = " A test of the picture is on: the cover lists its own regions until /explored show off." if made in _shows else ""
        return (f"All {every} regions are found now and the cover lists them all: the game's map opens every one of them "
                f"(SEEN). /explored none covers them again.{test}")
    if words == ["none"]:
        allowed(made, after(made, known, x, y, found=[] if at is None else [at]))
        known.regions[:] = [] if at is None else [at]
        left = len(made._found(known, x, y))             # the rules fill in what is known by itself: places found before
        log.info("[MAP FOG] /explored none: %d regions are left", left)
        if not left and not cover_alone(made, map_places.FOG_ID):
            return (f"Nothing is uncovered now: 0 of {every} regions. With nothing found the map has no cover at all, so it "
                    "looks open until you walk into a region (ALTA_MAP_FOG=empty covers it then too).")
        return f"The map is covered again: {left} of {every} regions are uncovered (where you stand, or where places you found lie)."
    if words[0] == "show" and len(words) == 2:
        if words[1] == "off":
            if made not in _shows:
                return "No test was on."
            allowed(made, after(made, known, x, y, shown=None))
            del _shows[made]
            return "The test is over: the cover shows what you found."
        try:
            count = int(words[1])
        except ValueError:
            count = -1
        if not 0 <= count <= every:
            raise ValueError(f"say how many regions, 0 to {every}, like /explored show 60")
        if map_places.FOG_ID not in world.producer.entities:
            raise ValueError("the cover is not on the map now (nothing is found, or the join is a moment old): try again on land")
        shown = for_show(regions, count, x, y)
        allowed(made, after(made, known, x, y, shown=shown), also=() if shown else ("empty",))
        _shows[made] = shown
        log.info("[MAP FOG] /explored show: the cover lists %d regions, in this order: %s", len(shown), list(shown))
        last = f", the one you stand in ({at}) last" if at is not None and count else ""
        back = after(made, known, x, y, shown=None)[map_places.FOG_ID]         # what /explored show off would put back
        need = None if len(back) >= len(shown) else "shorter" if back else "anew"
        ends = ("/explored show off ends it." if need is None or need in parts()
                else f"A new join ends it: /explored show off would need {need} in {SWITCH}.")
        return f"TEST: the cover lists {len(shown)} regions as found{last}. What you found is as it was. {ends}"
    raise ValueError("say /explored, /explored all, /explored none, /explored show 60 or /explored show off")
