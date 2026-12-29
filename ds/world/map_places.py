"""What is drawn ON the map of the key M, as the game itself draws it (24 December 2026).

  ALTA_MAP_PLACES=1        all of it. Or some of these, with commas:
      fog      the regions the player has not been in lie under parchment, with the game's own borders
      tiers    the open regions are outlined in the colour of their danger
      places   the marks: "?" for a place that is not found yet, a diamond in the colour of its danger for a stronghold,
               the shop's icon for an outpost, each with its name and its kind on the card
  ALTA_MAP_PLACES_MOST=24  so many marks at once, 1 to 25
Off without the switch: nothing here runs and every byte to the game is as before. It needs ALTA_MAP=1, ALTA_MAP_ZOOM=1 and
ALTA_OUTPOSTS=1. With `places` it takes over from ALTA_OUTPOST_MARKS=marks: an outpost gets one mark, not two.
Notes and pictures: emulator_out/swarm5/map/NOTES.md. "reader" = emulator_out/swarm4/game-side/reader/out.

HOW THE GAME DOES IT (READ). The picture of the map holds the coast, the hills and the big names. All else are things of their
own ("map annotations") that hand themselves to the player's map: scripts 137 (which layer) and 159 (who sees it), as the arrow
of worldmap.py. The layers from below: Underlay 0, Unexplored 10, FogOfWar 20, ZoneAnnotations 30, AnnotationsDefault 40, High 50.
  2528 DR_MapAnnotation_FogOfWar           a full cover over what nobody of the party has been in. It takes two lists of region
       numbers, all of them and the ones found. (2479 UndiscoveredZones, a thin cover for what the player alone has not seen,
       lies under it: with one player nobody could see it, so it is not sent.)
  3711 DR_MapAnnotation_LawlessZones       outlines regions in the colour of one danger; at most 24 regions
  5536 DR_MapAnnotation_WorldTier          the original's colours. It takes them from the game's picture of the regions, where the
       real server's zones have written them. Ours are not there: SEEN run 025123, all purple. So 3711 stands in for it.
  461  DR_NavigationMarker_Discoverable    the "?". SEEN run 025123: it draws nothing in the two forms this server can send, so
       the "?" is a 1656 with the game's own "?" icon and the title "Undiscovered"
       (its card then says "Outpost" below that: ALTA_MAP_CARDS sends 461 as Simulated instead, map_cards.py)
  434  DR_NavigationMarker_CombatPoi       the diamond; its size and colour come from a thing of their own, 149 DR_CombatPoiInfo.
       The smallest places (micro) show only when zoomed in (READ: OPTIONS_START of worldmap.py, MicroZoomThreshold 3)
  1656 DR_NavigationMarker_Outpost         the round icon
A "?" is there only for places in a region that was found, and goes when the place is found (READ). The first outpost has its mark
from the start (reader DR_PlayerBody.txt states 146 to 151).

THE REGIONS are not the 56 areas of zones.py. The game makes 90 of them at every start ("Generating Zones took"), and no file holds
them. data/map_regions.bin is that picture, MEASURED with a test tool in run 030454, for the world number 622; that it changes with
the world's number is INFERRED, so with another number fog and tiers stay off. Which ones were found is kept beside the outposts
(outposts.py state, "regions"). OURS: a region has the danger that most of its ground has in zones.py.

WHAT IT COSTS. A mark takes about 370 bits in every message as other things do. These stand still, so they have `quiet` set
(producer.Entity): once the game has confirmed a mark it is left out of the messages, and it stays on the map (the rule of
ALTA_WORLD_SKIP=still, SEEN in run 20261224-001028). A text is announced only until the mark that names it has arrived.

THE NUMBERS. Things 9440 to 9479: 9440 the cover, 9441 to 9444 the outlines, 9445 to 9452 the sizes and dangers, 9453 and up the
marks. A number is used again only when the game confirmed that the old thing left, and the one free for longest first.
Announced: 13650 to 13653 the four sizes, 13654 the icon "?", 13655 its title, 13656 to 13699 names, first come. When the names are
used up a mark comes without one."""
from __future__ import annotations

import logging
import math
import os
import struct
import unicodedata
import zlib
from collections import Counter, deque

from .. import switches

log = logging.getLogger("ds.map_places")

SWITCH, MOST_SWITCH = "ALTA_MAP_PLACES", "ALTA_MAP_PLACES_MOST"
STEPS = ("fog", "tiers", "places")
NAVIGATION = "/Game/Alta/Gameplay/Core/Navigation/"
FOG, OUTLINE, STRONGHOLD, OUTPOST, INFO = 2528, 3711, 434, 1656, 149
RECIPES = {FOG: NAVIGATION + "Map/Annotations/DR_MapAnnotation_FogOfWar.DR_MapAnnotation_FogOfWar",
           OUTLINE: NAVIGATION + "Map/Annotations/DR_MapAnnotation_LawlessZones.DR_MapAnnotation_LawlessZones",
           STRONGHOLD: NAVIGATION + "NavigationMarkers/CombatPoi/DR_NavigationMarker_CombatPoi.DR_NavigationMarker_CombatPoi",
           OUTPOST: NAVIGATION + "NavigationMarkers/Outpost/DR_NavigationMarker_Outpost.DR_NavigationMarker_Outpost",
           INFO: "/Game/Alta/Gameplay/WorldObjects/POI/DR_CombatPoiInfo.DR_CombatPoiInfo"}
ANNOTATION, SEEN_BY = 137, 159
UNDERLAY, LAYER_FOG, LAYER_MARKS = 3989, 6884, 722   # STUI_EMapLayer_...
# (members, branch bits, {member: kind}) of the Remote form of each script this file fills in (data/script_state.json)
NUMBERS, TEXT, ENTITY_OR_ASSET = "14d3fbcf0", "14d447aa8", "14d394fa0"
SHAPES = {FOG: (3, 3, {0: NUMBERS, 1: NUMBERS}),
          OUTLINE: (2, 3, {0: NUMBERS, 1: ENTITY_OR_ASSET}), STRONGHOLD: (5, 5, {1: TEXT, 4: ENTITY_OR_ASSET}),
          OUTPOST: (8, 4, {1: TEXT, 2: ENTITY_OR_ASSET}), INFO: (4, 3, {1: ENTITY_OR_ASSET, 2: ENTITY_OR_ASSET}),
          ANNOTATION: (2, 10, {0: ENTITY_OR_ASSET}), SEEN_BY: (1, 2, {})}
USED = {"fog": (FOG,), "tiers": (OUTLINE,), "places": (STRONGHOLD, OUTPOST, INFO)}
INFO_BITS = 1 << 0 | 1 << 1                              # 149 takes ITF_ICombatPoiInfo, and gives its size and tier
TIERS = {1: 178, 2: 107, 3: 227, 4: 344}                 # STUI_ETier_1 to 4
SIZES = ("large", "medium", "small", "micro")
SIZE_NUMBER = {name: 13650 + n for n, name in enumerate(SIZES)}
SIZE_PATH = "/Game/Alta/Gameplay/Core/PoI/STUI_EPoISize_{0}.STUI_EPoISize_{0}"         # PoI: the id is made of the exact letters
NEW_ICON_NUMBER, NEW_TITLE_NUMBER, NEW_TITLE = 13654, 13655, "Undiscovered"
NEW_ICON = "/Game/Alta/UI/Icons/Navigation/MSDF_Undiscovered_Icon.MSDF_Undiscovered_Icon"
ICON_OF_GENERAL = 4819
TEXT_FIRST, TEXT_LAST, TEXT_LETTERS = 13656, 13699, 40

FOG_ID, OUTLINE_IDS = 9440, {tier: 9440 + tier for tier in TIERS}
INFO_IDS, MARK_IDS = tuple(range(9445, 9453)), tuple(range(9453, 9480))
MOST, MOST_LIMIT = 24, 25
SLACK = 5                                                # so many places farther than wanted a mark may be before it goes; and
                                                         # so many of the last wanted ones wait for a free number, the nearer never
OUTLINED = 24                                            # M_PvpZones has room for so many regions
FIRST_BITS, OUTLINE_BITS, FOG_BITS = 2000, 2600, 14_000                  # room asked for in the message that brings a mark, the cover (MEASURED: the test)
REGIONS_FILE, REGIONS_SEED, NO_REGION = "map_regions.bin", "622", 255
FRAMES_HOLD = 30
TEXT_SECONDS = 5.0                                       # a text is announced for so long after the mark that names it went out
WEIGHT = {"outpost": 0.5, "large": 0.6, "medium": 0.7, "small": 0.85}      # OURS: a big place counts as nearer than a hut

_texts: dict[str, int] = {}                              # text -> its announced number, for as long as the server runs
_warned: set = set()


def _once(key, text: str, *args) -> None:
    if key not in _warned:
        _warned.add(key)
        log.warning(text, *args)


def steps(text: str | None = None) -> frozenset:
    """What ALTA_MAP_PLACES switches on; empty = off."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    names = {n.strip() for n in text.split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true", "all"}:
        return frozenset(STEPS)
    for name in sorted(names - set(STEPS)):
        _once(name, "%s: nothing is called %r; there are: %s, or 1 for all", SWITCH, name, ", ".join(STEPS))
    return frozenset(names & set(STEPS))


def most() -> int:
    try:
        return max(1, min(MOST_LIMIT, int(switches.text(MOST_SWITCH).strip() or MOST)))
    except ValueError:
        return MOST


def _shape(netid: int) -> dict | None:
    from . import outpost_marks, producer
    return outpost_marks._shape(netid, producer.DS_SYNC_REMOTE)


def misfit(step: str) -> str:
    """"" when the game's recorded layouts are the ones this file was written for, else what is different."""
    for netid in (*USED[step], ANNOTATION, SEEN_BY):
        shape, (members, bits, kinds) = _shape(netid), SHAPES[netid]
        if not shape:
            return f"the layout of script {netid} is not recorded"
        if (shape.get("var_members"), shape.get("branch_bits")) != (members, bits):
            return f"script {netid} has another layout"
        if any(shape["var_kinds"][m][1] != kind for m, kind in kinds.items()):
            return f"a variable of script {netid} is of another kind"
    return ""


def kind_sizes() -> dict:
    """The game's name of a place -> its size ("large" to "micro"), from data/settlements.json (READ from the level's name)."""
    import json
    from .outposts import FILE
    try:
        rows = json.loads((FILE.parent / "settlements.json").read_text(encoding="utf-8"))["places"]
        return {kind: row["size"] for kind, row in rows.items() if row.get("size") in SIZES}
    except (OSError, KeyError, ValueError) as ex:
        _once("sizes", "[MAP PLACES] no sizes of places: %s", ex)
        return {}


class Regions:
    """The game's own regions: which one a place lies in, and how dangerous each is."""

    def __init__(self, blob: bytes, areas=None) -> None:
        from . import zones
        magic, self.width, self.height, self.x0, self.y0, self.cell = struct.unpack_from(zones.HEADER, blob)
        self._cells = zlib.decompress(blob[struct.calcsize(zones.HEADER):])
        if magic != zones.MAGIC or len(self._cells) != self.width * self.height:
            raise ValueError("this is not a map of the regions")
        self.all = tuple(sorted(set(self._cells) - {NO_REGION}))
        votes: dict[int, Counter] = {}
        for row in range(8, self.height, 16):
            for column in range(8, self.width, 16):
                region = self._cells[row * self.width + column]
                if region != NO_REGION and areas is not None:
                    area = areas.at(self.x0 + column * self.cell, self.y0 + row * self.cell)
                    if area:
                        votes.setdefault(region, Counter())[areas.tiers[area]] += 1
        self.tiers = {region: count.most_common(1)[0][0] for region, count in votes.items()}

    def at(self, x: float, y: float) -> int | None:
        column, row = int((x - self.x0) // self.cell), int((y - self.y0) // self.cell)
        if not (0 <= column < self.width and 0 <= row < self.height):
            return None
        region = self._cells[row * self.width + column]
        return None if region == NO_REGION else region


def load_regions(known) -> Regions | None:
    """None for another world than the one that was measured."""
    from .outposts import FILE
    if str(known.seed) != REGIONS_SEED:
        log.warning("[MAP PLACES] the regions of world %s are not known, only those of %s: no fog, no outlines", known.seed, REGIONS_SEED)
        return None
    try:
        return Regions((FILE.parent / REGIONS_FILE).read_bytes(), known.areas)
    except (OSError, ValueError, zlib.error, struct.error) as ex:
        log.warning("[MAP PLACES] no regions, so no fog and no outlines: %s", ex)
        return None


class MapPlaces:
    """One for each join. A manager of life.Life, after outposts.Outposts: four times a second it looks at what was found."""

    def __init__(self, world, body: int = 3, on=frozenset(STEPS), regions: Regions | None = None) -> None:
        self.world, self.body, self.on, self.regions = world, int(body or 3), frozenset(on), regions
        self._game = getattr(world, "things", None)      # a new game has other things: then this join is over
        self.sizes = kind_sizes()
        self.marks: dict[str, tuple] = {}                # place key -> (its number, "new" or "found", which info it names)
        self.infos: dict[tuple, int] = {}                # (size, tier) -> the number of the thing that says so
        self._free, self._free_infos = deque(MARK_IDS), deque(INFO_IDS)
        self.lists: dict[int, tuple] = {}                # the cover and the outlines: the regions each has to show now
        self._due: set = set()                           # those whose list changed and was not written since
        self._texts: dict[int, float] = {}               # announced number -> until when it is needed
        self._clock = 0.0

    # -- making things --
    def _thing(self, number: int, script: int, instances, texts=(), at=None, again=None):
        """A thing that stands still. `instances()` gives its scripts; `again()` True: they have to go out once more."""
        from . import map_cards, producer, spawns
        prod = self.world.producer
        recipe, mode = RECIPES.get(script) or map_cards.RECIPES[script], map_cards.mode(script)      # ALTA_MAP_CARDS. Off: as it was
        appear, asset = max(1, prod.frame_index + 1), producer.ds_asset_id(recipe)
        e = producer.Entity(entity_id=number, archetype=recipe.rsplit(".", 1)[-1], sync_mode=mode, appear_frame=appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
            asset, frame_offset=max(0, frame - appear), guid=None)
        if at is not None:
            e.bucket_mask |= 1 << producer.MOVEMENT_BUCKET
            spawns.put(e, tuple(at), 0.0, appear)
            e.bucket_payloads[producer.MOVEMENT_BUCKET] = lambda frame: producer.encode_movement_bucket(
                e.position, frame_offset=max(0, frame - e.moved_frame - FRAMES_HOLD), rotation=e.rotation)
        sent = producer.SentOnce()

        def ds_data(frame):
            if not sent.due(frame) and not (again and again()):
                return None
            self._announce(texts)                        # an unknown number crashes the game: never without its announcement
            sent.note(frame)
            return spawns.encode_ds_data(instances(), mode)

        def lost(alone=False):
            sent.first = sent.last = None                # an update that got lost goes out again too: nothing carries it for us
            if self.here():                              # now, not first while the message is filled: its room is counted before
                self._announce(texts)
        e.ds_data, e.ds_lost, e.quiet = ds_data, lost, True
        return e

    def _script(self, number: int, netid: int, values: dict, bits: int = 0) -> dict:
        return {"id": number, "script": netid, "state": dict(_shape(netid), branch_value=bits, var_values=values)}

    def _drawn(self, script: int, values: dict, layer: int) -> list:
        """The three scripts of something that is drawn on the map."""
        from . import map_cards, waymarks
        from .inventory import AssetRef, EntityRef, ListOf
        own = map_cards.drawn(script, values, layer, self.body)              # ALTA_MAP_CARDS. Off: None
        return own if own is not None else [
                self._script(1, script, values), self._script(2, ANNOTATION, {0: AssetRef(layer)}),
                self._script(3, SEEN_BY, {0: ListOf(EntityRef(self.body))}),
                *(waymarks.on_compass(self.body) if layer == LAYER_MARKS else ())]           # ALTA_COMPASS

    def _put(self, make, bits: int, what: str) -> bool:
        """`make()` gives the thing: tried out first, so that what is wrong with it shows here and not in a message."""
        from . import producer
        world, prod = self.world, self.world.producer
        room = getattr(world, "room_bits", None)
        if room is not None and world.used_bits(wild=False) + bits > room:
            _once("room", "[MAP PLACES] the messages have no room for %s now: it waits", what)
            return False
        producer.try_out([make()])
        prod.add_entity(make())
        return True

    # -- texts --
    def _announce(self, numbers) -> None:
        from . import producer
        for number, thing in dict(numbers).items():
            if producer.ANNOUNCED.setdefault(number, thing) != thing:
                raise ValueError(f"the announced number {number} belongs to something else")
            self._texts[number] = self._clock + TEXT_SECONDS

    def _forget_texts(self) -> None:
        """Every announced text is in every message: out with those the game has by now (it keeps them)."""
        from . import producer
        for number in [n for n, until in self._texts.items() if self._clock > until]:
            del self._texts[number]
            producer.ANNOUNCED.pop(number, None)

    @staticmethod
    def _text(words: str) -> int | None:
        from .outpost_marks import plain
        words = plain(unicodedata.normalize("NFKD", words))[:TEXT_LETTERS].strip()       # "La Cañada" -> "La Canada"
        if words and words not in _texts:
            number = TEXT_FIRST + len(_texts)
            if number > TEXT_LAST:
                _once("texts", "[MAP PLACES] all numbers for names are used: more places come without a name")
                return None
            _texts[words] = number
        return _texts.get(words)

    # -- the cover and the outlines --
    def _found(self, known, x: float, y: float) -> list:
        """The regions that were found, in order; the one the player is in comes to it. Kept by outposts.py."""
        found = known.regions
        if not found:                                    # a new game, or a save from before this was kept: what the places tell
            keys = known.found["outpost"] + known.found["poi"]
            found.extend(dict.fromkeys(r for r in (self.regions.at(*known.by_key[k].at[:2]) for k in keys) if r is not None))
        from . import map_fog                            # ALTA_MAP_FOG=deep: two squares inside, as the game. Off: as it was
        here = map_fog.here(self.regions, found, x, y)
        if here is not None and here not in found:
            found.append(here)
            log.info("[MAP PLACES] region %d is open now, %d of %d", here, len(found), len(self.regions.all))
        return found

    def _area(self, number: int, script: int, values, layer: int):
        """`values(regions)` gives the script's variables; they go out again when the list of this thing changed."""
        def instances():
            self._due.discard(number)
            return self._drawn(script, values(self.lists[number]), layer)
        return self._thing(number, script, instances, again=lambda: number in self._due)

    def _show(self, number: int, regions: tuple, script: int, values, layer: int, bits: int, what: str) -> bool:
        """-> True when it made the thing: one new thing in a look."""
        from . import map_fog                            # ALTA_MAP_FOG=empty: the cover before anything is found. Off: as it was
        regions = map_fog.told(self, number, regions)    # a shorter or an empty list (/explored) only with its part. Off: as it was
        if self.lists.get(number) != regions:
            self.lists[number] = regions
            self._due.add(number)
        if number in self.world.producer.entities or not (regions or map_fog.cover_alone(self, number)):
            return False
        made = self._put(lambda: self._area(number, script, values, layer), bits, what)
        self._due.add(number)                            # trying it out counted as writing it
        return made

    def _cover(self, known, x: float, y: float) -> bool:
        from . import map_fog                            # /explored show: a test of the picture. Nothing found: member 1 is left out
        from .inventory import ListOf
        every = ListOf(*map(float, self.regions.all))
        return self._show(FOG_ID, map_fog.listed(self, tuple(self._found(known, x, y))), FOG,
                          lambda found: {0: every, **({1: ListOf(*map(float, found))} if found else {})}, LAYER_FOG,
                          FOG_BITS, "the map's cover")

    def _outlines(self, known, x: float, y: float) -> bool:
        from .inventory import AssetRef, ListOf
        from . import subzones                           # ALTA_SUBZONES=colours: more than 24 of one danger. Off: as it was
        found = self._found(known, x, y)
        from . import map_land                           # ALTA_MAP_LAND: only lawless land has its colour. Off: as it was
        for number, tier, mine in subzones.outlines(map_land.hatched(self, found), self.regions.tiers, OUTLINED, OUTLINE_IDS):
            if self._show(number, mine, OUTLINE, lambda rows, tier=tier: {0: ListOf(*map(float, rows)), 1: AssetRef(TIERS[tier])}, UNDERLAY,
                          OUTLINE_BITS, "an outline"):
                return True
        return False

    # -- the marks --
    def wanted(self, known, x: float, y: float) -> list:
        """[(place, "new" or "found")]: what may have a mark now, the most useful first."""
        from . import waymarks
        found, first, ticks = known.found, known.starter(), waymarks.ticks()     # ALTA_MAP_TICKS: "cleared", a "found" with a tick
        if self.regions is not None:
            opened, where = set(self._found(known, x, y)), self.regions.at
        else:
            opened, where = set(found["area"]), known.areas.at if known.areas is not None else lambda *_: None
        rows = []
        for place in known.places:
            if place.key in found[place.what] or (first is not None and place.key == first.key):
                state = "cleared" if ticks and place.what != "outpost" and waymarks.cleared(self.world, place.key) else "found"
            elif where(*place.at[:2]) in opened:
                state = "new"
            else:
                continue
            weight = WEIGHT.get("outpost" if place.what == "outpost" else self.sizes.get(place.kind), 1.0)
            rows.append((0.0 if first is not None and place.key == first.key else weight * math.dist(place.at[:2], (x, y)),
                         place.key, place, state))
        return [(place, state) for _, _, place, state in sorted(rows, key=lambda row: row[:2])]

    def _info(self, key: tuple) -> tuple[int | None, bool]:
        """(the thing that says this size and danger, whether it was made only now)"""
        from . import producer
        from .inventory import AssetRef
        if key in self.infos:                            # the mark names it: only when the game has confirmed it
            return self.infos[key], self.infos[key] not in self.world.producer._known
        if not self._free_infos:                         # one that no mark names any more makes room
            idle = next((k for k in self.infos if k not in {mark[2] for mark in self.marks.values()}), None)
            if idle is None:
                _once("infos", "[MAP PLACES] more kinds of strongholds at once than there are numbers for: some come without a colour")
                return None, False
            self._free_infos.append(self.infos.pop(idle))
            self.world.producer.remove_entity(self._free_infos[-1])
        size, tier = key
        number = next((n for n in self._free_infos if n not in self.world.producer.entities), None)
        if number is None:
            return None, True                            # it is still leaving: with a later look
        texts = {SIZE_NUMBER[size]: producer.ds_asset_id(SIZE_PATH.format(size.capitalize()))}
        self._announce(texts)
        values = {1: AssetRef(SIZE_NUMBER[size]), 2: AssetRef(TIERS[tier])}
        if not self._put(lambda: self._thing(number, INFO, lambda: [self._script(1, INFO, values, INFO_BITS)], texts), FIRST_BITS,
                         "a stronghold's size"):
            return None, True
        self._free_infos.remove(number)
        self.infos[key] = number
        return number, True

    def _mark(self, known, place, state: str) -> bool:
        """Makes the mark, or what it needs first. -> True when something was made."""
        from . import map_cards, producer
        from .inventory import AssetRef, EntityRef
        key, texts, values = None, {}, {}
        if state == "new":
            texts = {NEW_ICON_NUMBER: producer.ds_asset_id(NEW_ICON), NEW_TITLE_NUMBER: NEW_TITLE}
            script, values = map_cards.card("unknown", NEW_TITLE_NUMBER, NEW_ICON_NUMBER)      # ALTA_MAP_CARDS. Off: an outpost's
            if script != OUTPOST:
                texts = {}                               # the game has its words and its icon itself
        else:
            name = self._text(place.name)
            if name is not None:
                texts, values = {name: next(t for t, n in _texts.items() if n == name)}, {1: producer.Text(name)}
            if place.what == "outpost":
                script = OUTPOST
                values[2] = AssetRef(int((known.kinds.get(place.kind) or {}).get("icon_number") or ICON_OF_GENERAL))
            else:
                script = STRONGHOLD
                from . import outlanders                 # ALTA_OUTLANDER_MAP: their own places in the colour of danger 1; else place.tier
                tier = outlanders.map_tier(place)
                key = (self.sizes.get(place.kind, "micro"), tier if tier in TIERS else 1)
                info, made = self._info(key)
                if made:
                    return True                          # the mark itself with the next look, when the game has heard of this
                if info is not None:
                    values[4] = EntityRef(info)
                if state == "cleared":
                    from . import waymarks
                    values.update(waymarks.looted_by(self.body))
        number = next((n for n in self._free if n not in self.world.producer.entities), None)
        if number is None:
            return False                                 # all are still leaving
        self._announce(texts)
        if not self._put(lambda: self._thing(number, script, lambda: self._drawn(script, values, LAYER_MARKS), texts, place.at),
                         FIRST_BITS, "a mark"):
            return False
        self._free.remove(number)
        self.marks[place.key] = (number, state, key)
        log.info("[MAP PLACES] + %d %s %s (danger %d)", number, "?" if state == "new" else "found", place.name, place.tier)
        return True

    def _remove(self, key: str) -> None:
        number = self.marks.pop(key)[0]
        self.world.producer.remove_entity(number)
        self._free.append(number)                        # the last in the row: used again as late as can be

    def _choose(self, known, x: float, y: float) -> None:
        rows, limit = self.wanted(known, x, y), most()
        near = {place.key: state for place, state in rows[:limit + SLACK]}
        for key, (_, state, _) in list(self.marks.items()):
            if near.get(key) != state:                   # too far now, or it was found
                self._remove(key)
        for rank, (place, state) in enumerate(rows[:limit]):
            if place.key not in self.marks and len(self.marks) >= limit:
                if rank >= max(1, limit - SLACK):
                    return
                order = {one.key: n for n, (one, _) in enumerate(rows[:limit + SLACK])}
                self._remove(max(self.marks, key=order.__getitem__))         # the farthest gives its place to a nearer one
            if place.key not in self.marks and self._mark(known, place, state):
                return                                   # one in a look: its scripts take room in a message

    # -- four times a second --
    def here(self) -> bool:
        return bool(steps()) and getattr(self.world, "things", None) is self._game

    def step(self, clock: float, x: float, y: float) -> None:
        from . import outposts
        self._clock = clock
        self._forget_texts()
        known = outposts.of(self.world)
        if known is None or getattr(self.world, "producer", None) is None or not self.here():
            return
        for step, work in (("fog", lambda: self._cover(known, x, y)), ("tiers", lambda: self._outlines(known, x, y)),
                           ("places", lambda: self._choose(known, x, y))):
            if step not in self.on:
                continue
            try:
                if work():
                    return
            except Exception as ex:  # noqa: BLE001 - the map without it is better than a step that fails four times a second
                self.on -= {step}
                log.warning("[MAP PLACES] %s is switched off: %s: %s", step, type(ex).__name__, ex)


def joined(ds) -> MapPlaces | None:
    """For ds/server.py, once for each join, after outpost_marks.from_env. None without the switch, and then nothing was touched."""
    from . import outpost_marks, outposts, worldmap
    world, life = ds.world, getattr(ds.world, "life", None)
    for before in [m for m in getattr(life, "managers", ()) if isinstance(m, MapPlaces)]:
        life.managers.remove(before)                     # the join before
    on = steps()
    if not on:
        return None
    if outposts.of(world) is None or life is None or not worldmap.wanted()[0]:
        log.warning("[MAP PLACES] %s needs ALTA_MAP=1 and ALTA_OUTPOSTS=1: nothing is drawn", SWITCH)
        return None
    for step in sorted(on):
        why = misfit(step)
        if why:
            on -= {step}
            log.warning("[MAP PLACES] %s is left out: %s", step, why)
    from . import producer
    for number in range(13650, TEXT_LAST + 1):           # what the join before announced and had no time to take back
        producer.ANNOUNCED.pop(number, None)
    known = outposts.of(world)
    regions = load_regions(known)
    if regions is None:
        on -= {"fog", "tiers"}
    marks = outpost_marks.of_now()
    if "places" in on and marks is not None:
        marks.on = marks.on - {"marks", "name", "compass"}       # one mark for an outpost, not two
    made = MapPlaces(world, ds.body_entity_id or 3, on, regions)
    life.managers.append(made)
    log.info("[MAP PLACES] on: %s; at most %d marks", ", ".join(s for s in STEPS if s in on), most())
    return made
