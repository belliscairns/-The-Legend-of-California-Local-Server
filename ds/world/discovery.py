"""The game's own banner "DISCOVERED" with the name of the place, and its sound (24 December 2026).

  ALTA_DISCOVER=1       all of these; or some of them with commas:
    place   the banner for a place found the first time (a barn, a town, an outpost): WBP_DiscoverMicroMessage
    zone    the banner for an area found the first time, and for the region at a border: WBP_UIDiscoverMessage
    sound   the sound that goes with each
    names   places are called as the game calls them ("Bagley's Barn", "Dread Rock"), not "Barn of Stockton"
  Off without it: nothing here runs, nothing is announced, and every byte to the game is as before.
It needs ALTA_OUTPOSTS=1 (outposts.py finds the places and keeps in the save what was found: that is the "once"). With
ALTA_HUD_TRACK=area the calm line at the top right names the place one stands in, on every visit (hud_track.py asks place_here).

HOW THE ORIGINAL DOES IT (READ, emulator_out/swarm4/game-side/reader/out; what was seen: emulator_out/swarm5/discover/NOTES.md)
  A place: DR_DiscoveryManager (1179, on the body) looks every 5 s for places within 30 m, writes each new one down for good and puts it
    in a queue. State 22 "if DiscoveryQueue_Display" (bit 3), 23 a loop (4), 25 wait for the next frame (5), 26 the widget with
    DiscoverName = variable DiscoveryQueue_Display_CurrName, 27 a wait of 10 s. One after the other. The name is Text("", DisplayName)
    (DR_Poi state 6): a text with an empty table whose key is the name itself. The sound, on the finder's body: DR_Component_Discoverable
    part Proxy0 action 3, AAE_UI_Alert_Generic_Positive.
  An area: DR_Component_MapDiscovery (857, on the body). An area not in DiscoveredZones: banner with its name, sound by its tier (actions 46 to
    52). A known area, but another region than before (57, 60, 61): banner with the REGION's name, AAE_UI_Alert_Zone_Discover (53). Inside by
    2 squares of the map (ZoneHysteresisTexelDepth). The widget writes SubZoneName when IsSubZone, else ZoneName (READ, its bytecode).
  At a join: DiscoveredZones comes from the save, so nothing for an area one knows. A NEW character gets the banner of the area he starts
    in (states 24 and 62: "not persisted and not discovered"). The same here: only what outposts.py finds new is shown.
  A name (DR_CombatPoi 6 and 60): one of the forms whose filters the place has, filled with area, region, a first, last or nickname, and the
    word for its bandits (by its tier). Without a filter the place has one fixed name. data/place_names.json has all of it.

OURS: which form and which names (the original rolls dice once and saves; here the place itself decides, so it stays); one line for both
kinds of banner (the original has a line for places only); no banner while the picture is still black; an area's one name (hud_track.names_of).

Numbers: entity 9520 (the sound), announced 13750 to 13789 (names, first come) and 13790 to 13794 (the area sounds; the game keeps a number's meaning while it runs, so when all
are used the chat line of outposts.py is the only word)."""
from __future__ import annotations

import functools
import json
import logging
import math
import os
import random
from pathlib import Path
from types import SimpleNamespace

from . import game_numbers
from .. import switches

log = logging.getLogger("ds.discovery")

SWITCH, PARTS = "ALTA_DISCOVER", ("place", "zone", "sound", "names")
FILE = Path(__file__).resolve().parents[2] / "data" / "place_names.json"
PLACES, PLACES_MEMBERS, PLACES_BIT_COUNT = 1179, 5, 23           # DR_DiscoveryManager as Simulated
PLACE_NAME = 1                                                  # DiscoveryQueue_Display_CurrName, a Text of 40 bytes
PLACE_BITS = 1 << 3 | 1 << 4 | 1 << 5                            # there is a queue; in the loop; the next frame has come
ZONES, ZONES_MEMBERS, ZONES_BIT_COUNT = 857, 14, 29              # DR_Component_MapDiscovery as Simulated
ZONE_NAME, SUB_ZONE_NAME, TIER, IS_SUB = 1, 2, 8, 13
ZONE_BITS = 1 << 6 | 1 << 7                                      # Power state 9, Defer state 10 (over)
HUD = 279
STRUCT_KIND, TEXT_KIND, NUMBER_KIND, BOOL_KIND = "14d394fa0", "14d447aa8", "14d447968", "14d447728"
STAYS, GAP = 10.0, 1.0                                           # READ: Wait State 10, both; OURS: between two
FIRST_AFTER = 2.0                                                # OURS: seconds after the picture has opened
FIRST_NUMBER, NUMBERS, SOUND_NUMBER = 13750, 40, 13790          # names; then one for each sound the dictionary does not have
LETTERS = 60
SOUND_ENTITY = 9520
SOUND_FOLDER = "/Game/Alta/Audio/UI/Alert/AAE_UI_Alert_"
PLACE_SOUND, REGION_SOUND, AREA_SOUND = "Generic_Positive", "Zone_Discover", "Subzone_Discover_Tier%d"
SOUNDS = (REGION_SOUND, *(AREA_SOUND % tier for tier in (1, 2, 3, 4)))
ATTACH, SOUND = 1, 2                                             # variables of DR_OutroSound: attachTo, Sound
BODY_SCENE = (1, 99)                                             # instance and state of the body's mesh scene (links.py, script 976)
DEEP = 2                                                         # READ: ZoneHysteresisTexelDepth

_texts: dict[str, int] = {}                                      # name -> its number, as long as the server runs
_warned: set = set()
_now: "Discovery | None" = None                                  # of the newest join: the server has one player


def chosen(text: str | None = None) -> frozenset:
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    names = {n.strip() for n in text.split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true", "all"}:
        return frozenset(PARTS)
    for name in sorted(names - set(PARTS) - _warned):
        _warned.add(name)
        log.warning("%s: nothing is called %r; there are: %s, or 1 for all", SWITCH, name, ", ".join(PARTS))
    return frozenset(names & set(PARTS))


# --- what a place is called ------------------------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def table() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        log.warning("[DISCOVER] no %s: run emulator_out/swarm5/discover/names.py once", FILE.name)
        return {}


def reach_more(kind: str) -> float:
    """How far the place reaches from its middle; 0 when that is not known, and without the switch. HOOK: outposts.Outposts._place.
    OURS: the farthest thing in the game's list of what stands there. ALTA_GAME_NUMBERS=place_radius: the game's own radius, by the size."""
    if chosen() and game_numbers.on("place_radius"):
        from . import town_chests, townsfolk
        size = (townsfolk.layouts().get(kind) or {}).get("size")
        if size in town_chests.RADIUS:
            return town_chests.RADIUS[size]
    return 0.0 if not chosen() else float((table().get("kinds", {}).get(kind) or {}).get("radius") or 0.0)


def name_of(kind: str, x: float, y: float, area: str, region: str, tier: int, seed="622") -> str:
    """The place's name as the game makes it; "" when the kind is not in the table (then outposts.py's own words stay)."""
    row = table().get("kinds", {}).get(kind)
    if not row or not row["display"]:
        return ""
    dice = random.Random(f"{seed} name of {kind}@{round(x)},{round(y)}")
    forms = [f["form"] for f in table()["forms"] if set(f["filters"]) <= set(row["filters"])
             and (area or "{Subzone}" not in f["form"]) and (region or "{Zone}" not in f["form"])]
    if not forms:
        return row["display"]
    groups = table()["groups"]
    return dice.choice(forms).format(
        Subzone=area, Zone=region, DisplayName=row["display"], FirstName=dice.choice(table()["first"]), LastName=dice.choice(table()["last"]),
        Nickname=dice.choice(table()["nick"]), EnemyGroup=groups[min(max(tier, 1), len(groups)) - 1]).strip()


def point_name(places, kind: str, x: float, y: float) -> str:
    """HOOK: outposts.Outposts._point_name. "" without `names`."""
    if "names" not in chosen():
        return ""
    try:
        area, _, region = (places.areas.name(x, y) if places.areas is not None and places.areas.at(x, y) else "").partition(", ")
        return name_of(kind, x, y, area, region, places._tier(x, y), places.seed)
    except Exception as ex:  # noqa: BLE001 - a plain name is better than no places
        log.warning("[DISCOVER] no name for %s: %s: %s", kind, type(ex).__name__, ex)
        return ""


# --- the texts --------------------------------------------------------------------------------------------------------
def number_for(text: str) -> int | None:
    """The number the game knows this name by; None: no name, or every number is given away."""
    text = " ".join(str(text or "").split())[:LETTERS].strip()
    if not text:
        return None
    if text not in _texts:
        from . import subzones                           # ALTA_SUBZONES=names: a region's name has a number of its own. Off: None
        own = subzones.number_of(text)
        if own is not None:
            _texts[text] = own
            return own
        if _given() >= NUMBERS:
            if "full" not in _warned:
                _warned.add("full")
                log.warning("[DISCOVER] all %d numbers for names are used: further places are only named in the chat", NUMBERS)
            return None
        _texts[text] = FIRST_NUMBER + _given()
    return _texts[text]


def _given() -> int:
    """How many of this file's own numbers are given away (the regions' names of subzones.py are not among them)."""
    return sum(1 for n in _texts.values() if FIRST_NUMBER <= n < SOUND_NUMBER)


def announce(number: int | None) -> bool:
    from . import producer
    text = text_of(number)
    if text is None or producer.ANNOUNCED.setdefault(number, text) != text:
        return False
    return True


def text_of(number: int | None) -> str | None:
    return next((t for t, n in _texts.items() if n == number), None)


def in_use() -> set:
    """The numbers the banner on the screen names (hud_track.py must not take them back)."""
    return set(_now.numbers()) if _now is not None else set()


def _forget() -> None:
    """A name that is on the screen nowhere need not go out with every message."""
    from . import hud_track, producer
    track = getattr(hud_track, "_now", None)
    keep = in_use() | set(getattr(track, "numbers", ()) or ())
    for text, number in _texts.items():
        if number not in keep and producer.ANNOUNCED.get(number) == text:
            del producer.ANNOUNCED[number]


class PlainText:
    """Text("", name): a Text (Alta::FDSText) that is in none of the game's tables. Table empty, key = the name, no marks to fill in."""

    def __init__(self, number: int) -> None:
        self.number = number

    def write_delta(self, p) -> int:
        from .inventory import Asker
        from .producer import Text
        q = Asker(p)
        q.no()
        q.value(Text(self.number))
        q.no()
        return q.noes


def _shape(netid: int) -> dict:
    from . import producer, script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    if netid >= len(sim.ADIC_RECORDS):
        return {}
    return script_state.state_for(sim.ADIC_RECORDS[netid], producer.DS_SYNC_SIMULATED) or {}


def fits(part: str) -> str:
    """"" when the recorded layout is the one this file was written for; else what is different, and then nothing is sent."""
    netid, members, bits, wanted = ((PLACES, PLACES_MEMBERS, PLACES_BIT_COUNT, {PLACE_NAME: (40, STRUCT_KIND)}) if part == "place" else
                                    (ZONES, ZONES_MEMBERS, ZONES_BIT_COUNT, {ZONE_NAME: (16, TEXT_KIND), SUB_ZONE_NAME: (16, TEXT_KIND),
                                                                            TIER: (4, NUMBER_KIND), IS_SUB: (1, BOOL_KIND)}))
    state = _shape(netid)
    kinds = state.get("var_kinds") or []
    if (state.get("var_members"), state.get("branch_bits")) != (members, bits) or len(kinds) != members:
        return f"script {netid} has another layout"
    if any(tuple(kinds[m]) != kind for m, kind in wanted.items()):
        return f"a variable of script {netid} is of another kind"
    return ""


def ready() -> frozenset:
    out = set(chosen())
    for part in ("place", "zone"):
        why = fits(part) if part in out else ""
        if why:
            out.discard(part)
            if (part, why) not in _warned:
                _warned.add((part, why))
                log.warning("[DISCOVER] %s is left out: %s", part, why)
    return frozenset(out)


# --- one join ----------------------------------------------------------------------------------------------------------
class Discovery:
    """A manager of life.Life (four times a second), after outposts.Outposts. What outposts.py finds comes in through events.py."""

    def __init__(self, world, server=None, changed=None, body: int = 3, on: frozenset | None = None) -> None:
        self.world, self.server, self.changed, self.body = world, server, changed, int(body or 3)
        self.on = ready() if on is None else frozenset(on)
        self._game = getattr(world, "things", None)      # sim.new_game makes a new one: then this join is over
        self.queue: list = []                            # (part, name, region, tier, sound)
        self.banner: tuple | None = None                 # the one on the screen: (part, name's number, region's number, tier, is an area)
        self.region: str | None = None
        self._next = 0.0
        self._opened: float | None = None
        self.gun = None
        self._told: int | None = None                    # the announced number of the sound its helper names
        self.shown = 0
        self.listener = self.heard

    def here(self) -> bool:
        return getattr(self.world, "things", None) is self._game

    def numbers(self) -> list:
        return [n for n in self.banner[1:3] if n is not None] if self.banner else []

    # -- what was found --
    def heard(self, what: str, facts: dict) -> None:
        if what != "discover" or not self.here():
            return
        kind, tier = facts.get("what", facts.get("sort")), int(facts.get("tier") or 0)
        from . import subzones                           # ALTA_SUBZONES=names: the banner goes by the 90 regions, not the 56 areas
        if kind == ("area" if subzones.speaks(self.world) else "subzone"):
            return
        if kind in ("area", "subzone"):
            region, area = self._names()
            self.region = region or self.region
            if area and "zone" in self.on:
                self.queue.append(("zone", area, region, tier, AREA_SOUND % min(max(tier, 1), 4)))
        elif "place" in self.on:
            self.queue.append(("place", str(facts.get("name") or ""), "", tier, PLACE_SOUND))

    def _names(self) -> tuple:
        """(region, area) where the player stands."""
        from . import hud_track, outposts
        places, player = outposts.of(self.world), getattr(self.world, "player", None)
        if places is None or places.areas is None or player is None:
            return "", ""
        from . import subzones
        zone, sub = hud_track.names_of(places.areas, *player.position[:2])[:2]
        return zone, subzones.place_name(self.world, *player.position[:2]) or sub

    def _border(self, x: float, y: float) -> None:
        """Another region, through an area one knows. (Through a new one its own banner comes, and heard() has the region.)"""
        from . import outposts
        places = outposts.of(self.world)
        if places is None or places.areas is None:
            return
        areas, step = places.areas, DEEP * places.areas.cell
        here = areas.areas.get(areas.at(x, y))
        if here is None:
            return
        round_about = [areas.areas.get(areas.at(x + dx, y + dy)) for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step))]
        if any(a is not None and a["region"] != here["region"] for a in round_about):
            return
        region = self._names()[0]
        before, self.region = self.region, region
        if before is not None and before != region and "zone" in self.on:
            self.queue.append(("zone", "", region, places.areas.tiers.get(areas.at(x, y), 0), REGION_SOUND))

    # -- four times a second --
    def _open(self, clock: float) -> bool:
        """The picture is there (join_fade.py), and has been for a moment."""
        if self._opened is None:
            fade = getattr(self.server, "join_fade", None)
            if fade is not None and not getattr(fade, "open", True):
                return False
            self._opened = clock
        return clock >= self._opened + FIRST_AFTER

    def step(self, clock: float, x: float, y: float) -> None:
        if not self.here() or _now is not self:
            return
        if not self.on & {"place", "zone"}:              # no banner script asks live_state(): the line's old names go here
            _forget()
        self._border(x, y)
        if not self._open(clock):
            return
        if self.gun is None and "sound" in self.on:
            self._make_sound()
        if self.banner is not None and clock >= self._next:
            self.over(clock)
        elif self.banner is None and self.queue and clock >= self._next:
            self._show(clock, *self.queue.pop(0))

    def _show(self, clock: float, part: str, name: str, region: str, tier: int, sound: str) -> None:
        first, second = number_for(name), number_for(region)
        if (first or second) is None:
            return
        self.banner, self._next, self.shown = (part, first, second, float(tier), bool(name)), clock + STAYS, self.shown + 1
        for number in self.numbers():
            announce(number)
        log.info("[DISCOVER] banner %s: %s (tier %s)", part, name or region, tier or "-")
        if callable(self.changed):
            self.changed()
        self._play(sound)

    def over(self, clock: float) -> None:
        """The banner goes, and the next one comes a moment later."""
        self.banner, self._next = None, clock + GAP
        log.info("[DISCOVER] banner over, %d wait", len(self.queue))
        if callable(self.changed):
            self.changed()

    # -- the sound: one of the game's own things "a sound, once, on this" (own_shot.py, SEEN; on the body as the original has it) --
    def _make_sound(self) -> None:
        from . import gunfire, own_shot, producer
        recipe, script, members, value, _ = own_shot.PARTS["sound"]
        try:
            self.gun = own_shot.make(SimpleNamespace(world=self.world, pitch=0.0, yaw=0.0),
                                     {"sound": (recipe, script, members, value, SOUND_ENTITY)}, lambda: tuple(self.world.player.position))["sound"]
            self.gun.actions = gunfire.Actions(2, (0,))
            self.gun.values[ATTACH] = producer.NodeHandle(self.body, *BODY_SCENE)
        except Exception as ex:  # noqa: BLE001 - no sound is better than no game
            log.warning("[DISCOVER] no sound: %s: %s", type(ex).__name__, ex)
            self.on -= {"sound"}

    def _play(self, name: str) -> None:
        if self.gun is None:
            return
        from . import own_shot, producer, weapons
        path = SOUND_FOLDER + name
        number, more = weapons.asset_number(path), None
        if number is None:                               # not in the game's dictionary: it is told what the number means
            number, more = SOUND_NUMBER + SOUNDS.index(name), producer.ds_asset_id(f"{path}.AAE_UI_Alert_{name}")

        def tell() -> None:
            from .inventory import AssetRef
            if self._told is not None and self._told != number:
                producer.ANNOUNCED.pop(self._told, None)   # an announced number goes out with every message
            self._told = number if more is not None else None
            if more is not None:
                producer.ANNOUNCED[number] = more
            self.gun.values[SOUND] = AssetRef(number)
            self.gun.fire(max(1, self.world.producer.frame_index + 1), 0, 0, 0.0)
            log.info("[DISCOVER] sound: AAE_UI_Alert_%s", name)
        own_shot.when_there(self.world, [SOUND_ENTITY], tell, "the sound of a discovery")

    # -- what the body's scripts say --
    def live_state(self, netid: int, state: dict) -> dict | None:
        from .producer import Text
        members, up = state.get("var_members"), self.banner
        if (netid, members) == (PLACES, PLACES_MEMBERS) and "place" in self.on:
            values = {m: v for m, v in (state.get("var_values") or {}).items() if m != PLACE_NAME}
            branch = state.get("branch_value", 0) & ~PLACE_BITS
            if up is not None and up[0] == "place" and announce(up[1]):
                branch |= PLACE_BITS
                values[PLACE_NAME] = PlainText(up[1])
        elif (netid, members) == (ZONES, ZONES_MEMBERS) and "zone" in self.on:
            mine = (ZONE_NAME, SUB_ZONE_NAME, TIER, IS_SUB)
            values = {m: v for m, v in (state.get("var_values") or {}).items() if m not in mine}
            branch = state.get("branch_value", 0) & ~ZONE_BITS
            if up is not None and up[0] == "zone" and all(announce(n) for n in self.numbers()):
                branch |= ZONE_BITS
                values.update({TIER: up[3], IS_SUB: up[4]})
                for member, number in ((SUB_ZONE_NAME, up[1]), (ZONE_NAME, up[2])):
                    if number is not None:
                        values[member] = Text(number)
        else:
            return None
        _forget()
        return dict(state, branch_value=branch, var_values=values)


# --- for the others ------------------------------------------------------------------------------------------------------
def shows(world, what: str, name: str) -> bool:
    """This find gets a banner, so the chat need not say it. HOOK: outposts.Outposts.step."""
    from . import subzones
    if what == "area" and subzones.speaks(world):        # ALTA_SUBZONES=names: the region's banner has said where one is
        return True
    return _now is not None and _now.world is world and _now.here() and ("zone" if what == "area" else "place") in _now.on and any(
        what == "area" and q[0] == "zone" or q[1] == name for q in _now.queue) and _given() < NUMBERS


def place_here(world, x: float, y: float) -> tuple | None:
    """(name, number) of the known place the player stands in, for the line at the top right. HOOK: hud_track._Join.step.
    READ DR_Player_LocationManager, part ClientData states 7, 8 and 18: inside a place's radius its name stands there, not the area's.
    OURS: the radius (reach_more), and at least 5 m."""
    if not chosen():
        return None
    from . import outposts
    places = outposts.of(world)
    inside = [(math.dist(p.at[:2], (x, y)), p) for p in (places.places if places is not None else ())
              if math.dist(p.at[:2], (x, y)) <= max(500.0, p.reach - outposts.FOUND_WITHIN)]
    if not inside:
        return None
    name = min(inside, key=lambda one: one[0])[1].name
    number = number_for(name)
    return (name, number) if number is not None else None


# --- for the server ----------------------------------------------------------------------------------------------------------
def body_scripts(extra: str) -> str:
    """The body's scripts with 1179 and 857 at the end, when they are not there yet (ALTA_MAP_ZOOM brings 1179).
    HOOK: ds/server.py, after outpost_marks.body_scripts."""
    if not extra or not chosen() & {"place", "zone"}:
        return extra
    from . import outposts
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if not outposts.wanted() or str(HUD) not in have:
        return extra
    on = ready()
    for part, script in (("place", PLACES), ("zone", ZONES)):
        if part in on and str(script) not in have:
            extra = f"{extra},{script}"
    return extra


def live_state(netid: int, state: dict) -> dict | None:
    """HOOK: ds/server.py, state_now, after outpost_marks.live_state. None for every other script."""
    if _now is None or netid not in (PLACES, ZONES) or not _now.here():
        return None
    try:
        return _now.live_state(netid, state)
    except Exception as ex:  # noqa: BLE001 - the body's other scripts come first
        log.error("[DISCOVER] the banner could not be written: %s: %s", type(ex).__name__, ex)
        return None


def joined(server) -> Discovery | None:
    """HOOK: ds/server.py, _join_windows, once for each join, when outposts.py is made and has back what the save knew."""
    global _now
    before, _now = _now, None
    from . import events, outposts
    world = server.world
    life = getattr(world, "life", None)
    if before is not None:
        events.forget(before.listener)
        if life is not None and before in life.managers:
            life.managers.remove(before)
    if not chosen():
        return None
    if outposts.of(world) is None or life is None:
        log.warning("[DISCOVER] %s needs ALTA_OUTPOSTS=1: nothing is shown", SWITCH)
        return None
    _now = made = Discovery(world, server, getattr(getattr(server, "panels", None), "_changed", None), getattr(server, "body_entity_id", None) or 3)
    if before is not None and before.gun is not None and before.world is world and SOUND_ENTITY in world.producer.entities:
        made.gun, made._told = before.gun, before._told  # the same producer: the sound's helper is still in it
    else:                                                # a new connection: the helper is made again, its last number is not needed
        from . import producer
        for number in range(SOUND_NUMBER, SOUND_NUMBER + len(SOUNDS)):
            producer.ANNOUNCED.pop(number, None)
    events.listen(made.listener, "discover")
    life.managers.append(made)
    log.info("[DISCOVER] on: %s", ", ".join(p for p in PARTS if p in made.on))
    return made
