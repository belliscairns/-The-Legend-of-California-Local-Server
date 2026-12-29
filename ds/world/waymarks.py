"""The player's own marks on the map and the marks on the compass (24 December 2026). NOT SEEN in a game: offline only.

  ALTA_MAP_MARKS=1           marks on the map of the key M. Or some of these, with commas:
      waypoint  a click on the map sets the waypoint, a click beside it (100 m) takes it away; /waypoint does the same
      job       where the job you took is
      gear      the box with what your last death cost (lost_gear.py)
      home      your ranch and your tent (building.py)
      picture   (not in 1) the waypoint with the game's own waypoint picture in place of the diamond
  ALTA_MAP_TICKS=1           a stronghold whose own chest was opened gets the game's tick
  ALTA_COMPASS=empty         TRY ALONE, 1st: the compass's script on the body, with nothing to show
  ALTA_COMPASS=one           2nd: and one mark on it, the first of the row below
  ALTA_COMPASS=1             3rd: up to 8: waypoint, job, lost box, ranch, tent at any distance; events, outposts, black market
                             and strongholds within 500 m
  ALTA_COMPASS_BITS=0        for a test: the branch bits (hex) of script 155 on each mark. 7 CLOSED THE GAME (run 20261224-184850)
Each is off without its switch, and then every byte to the game is as before. All need ALTA_MAP=1 and ALTA_MAP_ZOOM=1; the
outposts and strongholds need ALTA_MAP_PLACES. "reader" = emulator_out/swarm4/game-side/reader/out.
Note: project-status/swarm-findings/swarm10-2026-12-24/1-map-and-compass.md

THE MARKS ON THE MAP are made by map_places.py's hands in the one form that was SEEN there: 1656 DR_NavigationMarker_Outpost with an
icon and a title, 137 and 159. The game has a thing of its own for each (3968 waypoint, 1757 land claim, the job's). Not used: READ,
their picture is made in a part "Predicting Client Only", as that of 461, and 461 was SEEN to draw nothing when it is sent as Remote
or Viewed. So the card under the mouse says "Outpost" below the title; ALTA_MAP_CARDS (map_cards.py) takes the game's
own things. The icons are announced by their path, as the "?" (SEEN).

THE CLICK. MEASURED in the owner's run 20261223-145133: DR_Map leaves by its exit 0 with STU_Map_ClientRequest_Waypoint, {Player,
Location}, and Location is three plain floats in world units (Z was 0). Which button makes it is UNKNOWN. READ DR_Player_Map: a second
request moves the waypoint; it goes away by a click on it, which the 1656 form has no signal for. So taking it away by a click
beside it is OURS. It is not taken away on arrival (READ: nothing does that) and it is saved with the character (READ: MapWaypoint).

THE COMPASS. READ DR_Compass (756, on the body): for each thing in ValidTargets that has ITF_ICompassAnnotation it asks the thing for
the same picture as the map does and writes the distance under it. A thing without that interface gets an empty mark. 155
DR_Component_CompassAnnotation gives it, and it does so WITHOUT any branch bit, as the map's own 137 and 159 do: the game works its
"Implement" states out itself. With bits 0 to 2 set (7) the game closed at once, reading address 8 in its script runner (148ef242e),
the same place as in run 153701 with all of the body's bits. SEEN, run 20261224-185737: diamond "199 M", "?" "479 M". That 155 fills
ValidTargets itself is a part of the real server's; here the list is written. The 500 m are READ (VisibleRange 50000 of 434, 461,
1656, 3721); the Remote form of 155 has no room for them, so they are kept here. A thing is named only when the game has confirmed it.

WHAT IT COSTS. The marks are `quiet`: 0 bits once confirmed. A change of the compass's list sends the body's scripts again, as each
change of the HUD does: at most one a second, and none while the list stays the same."""
from __future__ import annotations

import logging
import math
import os
from collections import deque

from . import map_places
from .. import switches

log = logging.getLogger("ds.waymarks")

SWITCH, TICKS, COMPASS_SWITCH, BITS_SWITCH = "ALTA_MAP_MARKS", "ALTA_MAP_TICKS", "ALTA_COMPASS", "ALTA_COMPASS_BITS"
KINDS = ("waypoint", "job", "gear", "home")
MARK_IDS = tuple(range(9940, 9960))
NAVIGATION = "/Game/Alta/UI/Icons/Navigation/{0}.{0}"
ICON_NUMBERS = {"waypoint": (19800, "MSDF_NavigationBackground_Diamond"), "job": (19801, "MSDF_Job_Icon"),
                "gear": (19802, "MSDF_Death_Icon"), "picture": (19803, "T_PlayerWaypointSelf_Icon_20")}
ICONS = {"ranch": 3183, "tent": 4047}                    # MSDF_Ranch_Icon, MSDF_Tent_Icon: in the game's own list
TITLES = {"waypoint": (19805, "Waypoint"), "job": (19806, "Current Job"), "gear": (19807, "Lost Gear"),
          "ranch": (19808, "Ranch"), "tent": (19809, "Tent")}
JOB_FIRST, LAST = 19810, 19899                           # titles of jobs, first come; when they are used up: "Current Job"

COMPASS, ON_COMPASS, LIST_KIND = 756, 155, "14d3f93d0"
COMPASS_BITS, ON_COMPASS_BITS = 1 << 0 | 1 << 1, 0     # 155 with 7 closes the game, with 0 it draws (SEEN)
HUD = 279
MOST = 8                                                 # OURS: so many marks on the compass at once
RANGE, RANGE_OUT = 50_000.0, 55_000.0                    # READ 500 m; and it stays until 550 m, so that the edge does not flicker
PACE = 1.0                                               # OURS: seconds between two changes of the list
BESIDE = 10_000.0                                        # OURS: a click so near the waypoint takes it away (his own clicks lay 137 m apart)
TWICE = 0.5                                              # OURS: a second click so soon is the same one (a double click)
WORLD_EDGE = 1_000_000.0                                 # farther out is no place of this map
FIRST = {"waypoint": 0, "job": 1, "gear": 2, "ranch": 3, "tent": 4}      # who comes first when there are more than MOST
EVENT, OUTPOST, OTHER = 5, 6, 7

_job_titles: dict[str, int] = {}                         # for as long as the server runs
_warned: set = set()
_now: "Waymarks | None" = None


def _words(name: str) -> set:
    return {w.strip() for w in switches.text(name).lower().split(",")} - {"", "0", "off", "no", "false"}


def _on(words: set) -> bool:
    return bool(words & {"1", "on", "yes", "true", "all"})


def _once(key, text: str, *args) -> None:
    if key not in _warned:
        _warned.add(key)
        log.warning(text, *args)


def kinds() -> frozenset:
    """What ALTA_MAP_MARKS switches on; empty = off."""
    words = _words(SWITCH)
    for word in sorted(words - set(KINDS) - {"picture", "1", "on", "yes", "true", "all"}):
        _once(word, "%s: nothing is called %r; there are: %s, picture, or 1", SWITCH, word, ", ".join(KINDS))
    return frozenset(KINDS if _on(words) else words & set(KINDS))


def _layout(netid: int, mode: int, members: int, bits: int, lists: tuple) -> bool:
    """The recorded layout is the one this file was written for. A wrong member crashes the game: it shows here."""
    from . import outpost_marks
    shape = outpost_marks._shape(netid, mode)
    fits = bool(shape) and (shape.get("var_members"), shape.get("branch_bits")) == (members, bits) and all(
        outpost_marks._kind(shape, member) == LIST_KIND for member in lists)
    if not fits:
        _once(("layout", netid), "[WAYMARKS] script %d has another layout: it is not sent", netid)
    return fits


def compass() -> str:
    """"" (off), "empty", "one" or "all"."""
    from . import producer, worldmap
    words = _words(COMPASS_SWITCH)
    word = "all" if _on(words) else next((w for w in ("one", "empty") if w in words), "")
    if not word:
        if words:
            _once("compass", "%s: there are: empty, one, 1", COMPASS_SWITCH)
        return ""
    if not worldmap.wanted()[0]:
        return ""
    fits = _layout(COMPASS, producer.DS_SYNC_SIMULATED, 1, 2, (0,)) and _layout(ON_COMPASS, producer.DS_SYNC_REMOTE, 1, 6, (0,))
    return word if fits else ""


# --- the tick of a stronghold --------------------------------------------------------------------------------------------
def ticks() -> bool:
    from . import producer
    return _on(_words(TICKS)) and _layout(map_places.STRONGHOLD, producer.DS_SYNC_REMOTE, 5, 5, (0,))


def cleared(world, key: str) -> bool:
    """The place's own chest ("main", or the "stash" of a hideout) was opened by the player, whatever he left in it. READ
    DR_Individual_LootContainer, RootScript_Proxy3 [2] to [6]: LootedBy takes him at the opening, when his loot is made."""
    chests = getattr(world, "town_chests", None)
    if chests is None:
        return False
    for spot in chests.spots.get(key) or ():
        if spot.once and (spot.gone or spot.opened()):
            return True
    rows = chests.saved.get(key) or {}                   # nobody came near it in this run; any other chest can be "gone" too
    mine = [rows.get(name) or {} for name in ("main", "stash")]
    return any(row.get("gone") or row.get("holds") for row in mine)      # "holds": opened, and something was left in it


def looted_by(body: int) -> dict:
    """The variable of 434 that draws the tick (READ, its part Proxy1 state 1: LootedBy.Contains(GetViewTarget()))."""
    from .inventory import EntityRef, ListOf
    return {0: ListOf(EntityRef(body))}


# --- what goes on each mark of the map while the compass is on ----------------------------------------------------------------
def on_compass(body: int) -> list:
    """For map_places._drawn: script 155, [] without the switch and for the step "empty"."""
    if compass() not in ("one", "all"):
        return []
    from . import outpost_marks, producer
    from .inventory import EntityRef, ListOf
    try:
        bits = int(switches.text(BITS_SWITCH).strip() or f"{ON_COMPASS_BITS:x}", 16) & 63
    except ValueError:
        bits = ON_COMPASS_BITS
    return [{"id": 4, "script": ON_COMPASS, "state": dict(outpost_marks._shape(ON_COMPASS, producer.DS_SYNC_REMOTE), branch_value=bits,
                                                          var_values={0: ListOf(EntityRef(body))})}]


class Hand(map_places.MapPlaces):
    """map_places.py's way to make a mark, with numbers of its own and without its switch."""

    def __init__(self, world, body: int) -> None:
        super().__init__(world, body, frozenset(), None)
        self._free = deque(MARK_IDS)

    def here(self) -> bool:
        return getattr(self.world, "things", None) is self._game

    def show(self, clock: float, wanted: dict) -> None:
        """`wanted`: {name: (icon, {number: text or asset}, title number, place)}. One new mark in a look."""
        from . import map_cards
        self._clock = clock
        self._forget_texts()
        entities = self.world.producer.entities
        for name in [n for n, mark in self.marks.items() if wanted.get(n) != mark[1] or mark[0] not in entities]:
            self._remove(name)
        for name, what in wanted.items():
            if name in self.marks:
                continue
            number = next((n for n in self._free if n not in entities), None)
            if number is None:
                return                                   # all are still leaving: with a later look
            icon, texts, title, place = what
            script, values = map_cards.card(name, title, icon)               # ALTA_MAP_CARDS. Off: an outpost's
            self._announce(texts)
            if self._put(lambda: self._thing(number, script, lambda: self._drawn(script, values,
                                             map_places.LAYER_MARKS), texts, place), map_places.FIRST_BITS, "a mark of yours"):
                self._free.remove(number)
                self.marks[name] = (number, what, None)
                log.info("[WAYMARKS] + %d %s at %.0f, %.0f", number, name, *place[:2])
            return


class Waymarks:
    """One for each join, the last of life.Life's managers: four times a second it looks at what should be marked."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.body, self.on, self.step_ = int(server.body_entity_id or 3), kinds(), compass()
        self.hand = Hand(self.world, self.body)
        self.waypoint: tuple | None = None               # x, y, z
        self.named: tuple = ()                           # the marks the compass was last told
        self._next, self._clicked, self.failed = 0.0, -math.inf, False

    # -- the waypoint --
    def dump(self) -> dict:
        return {"waypoint": [round(v, 1) for v in self.waypoint]} if self.waypoint else {}

    def load(self, saved) -> None:
        at = (saved or {}).get("waypoint")
        self.waypoint = self._place(*map(float, at[:2])) if at else None

    def _place(self, x: float, y: float) -> tuple:
        from . import terrain
        if not (abs(x) <= WORLD_EDGE and abs(y) <= WORLD_EDGE):          # also what is no number
            raise ValueError("that place is not on the map")
        land = terrain.land()
        height = land.at(x, y) if land is not None else None
        return x, y, float(height if height is not None else self.world.player.position[2])

    def set(self, x: float, y: float) -> tuple:
        self.waypoint = self._place(x, y)
        log.info("[WAYMARKS] the waypoint is at %.0f, %.0f", x, y)
        return self.waypoint

    def clear(self) -> bool:
        had, self.waypoint = self.waypoint is not None, None
        if had:
            log.info("[WAYMARKS] the waypoint is gone")
        return had

    def click(self, x: float, y: float) -> None:
        """A click on the map: sets the waypoint, moves it, or takes it away when it is beside it."""
        beside = self.waypoint is not None and math.dist(self.waypoint[:2], (x, y)) <= BESIDE
        before, self._clicked = self._clicked, self.world.clock
        if beside and self._clicked - before < TWICE:
            return
        if beside:
            self.clear()
        else:
            self.set(x, y)

    # -- what the map should show --
    def _ground(self, x: float, y: float) -> tuple | None:
        """Asked at every look, so it may not hang on where the player is: the mark was then made anew four times a second."""
        from . import terrain
        if not (abs(x) <= WORLD_EDGE and abs(y) <= WORLD_EDGE):
            return None
        land = terrain.land()
        return float(x), float(y), float((land.at(x, y) if land is not None else None) or 0.0)

    @staticmethod
    def _title(kind: str, words: str = "") -> tuple[int, str]:
        from .outpost_marks import plain
        words = plain(words)
        if kind != "job" or not words:
            return TITLES[kind]
        if words not in _job_titles:
            if JOB_FIRST + len(_job_titles) > LAST:
                return TITLES[kind]
            _job_titles[words] = JOB_FIRST + len(_job_titles)
        return _job_titles[words], words

    def _row(self, kind: str, place, words: str = "") -> tuple:
        from . import producer
        title, text = self._title(kind, words)
        if kind in ICONS:
            return ICONS[kind], {title: text}, title, tuple(place)
        number, name = ICON_NUMBERS["picture" if kind == "waypoint" and "picture" in _words(SWITCH) else kind]
        return number, {title: text, number: producer.ds_asset_id(NAVIGATION.format(name))}, title, tuple(place)

    def wanted(self) -> dict:
        """{name: what Hand.show takes}, the most important first."""
        server, out = self.server, {}
        if "waypoint" in self.on and self.waypoint is not None:
            out["waypoint"] = self._row("waypoint", self.waypoint)
        job = getattr(getattr(server, "jobs", None), "current", None)
        if "job" in self.on and job is not None:
            place = self._ground(*job.middle[:2])
            if place is not None:
                out["job"] = self._row("job", place, job.title)
        lost = getattr(server, "lost_gear", None)
        fresh = getattr(lost, "fresh", None)             # the one of this very death still follows the body: marked when it lies
        box = next((row for row in reversed(getattr(lost, "rows", None) or ()) if row is not fresh and not row.get("abandoned")), None)
        if "gear" in self.on and box is not None:
            out["gear"] = self._row("gear", box["place"])                # the newest lies last
            for name, place in getattr(lost, "more_marks", lambda first: ())(box):       # coffin.py: the older ones too
                out[name] = self._row("gear", place)
        building = getattr(getattr(getattr(server, "trade", None), "placing", None), "building", None)
        if "home" in self.on and building is not None:
            for claim in building.claims():
                if claim.kind in ICONS and claim.kind not in out:
                    out[claim.kind] = self._row(claim.kind, claim.place)
        from . import build_tools                        # ALTA_BUILD_TOOLS=mark: the sack of a building that was taken down. Off: {}
        out.update(build_tools.marks(self))
        from . import land_alert                         # ALTA_LAND_ALERT=way: the way out of land that is too hard. Off: {}
        out.update(land_alert.mark(self))
        from . import arrow_marks                        # ALTA_ARROW_MARKS: arrows and thrown weapons to pick up. Off: {}
        out.update(arrow_marks.marks(self))
        return out

    # -- what the compass should show --
    def _rows(self, x: float, y: float):
        """(who comes first, how far, its number, whether only near ones count) of every mark there is."""
        from . import arrow_marks, lawless, outposts
        world, entities = self.world, self.world.producer.entities

        def row(rank, number, near):
            thing = entities.get(number)
            return None if thing is None else (rank, math.dist(thing.position[:2], (x, y)), number, near)
        for name, mark in self.hand.marks.items():
            rank = OTHER if name.startswith(arrow_marks.NAME) else FIRST.get(name, FIRST["gear"])
            yield row(rank, mark[0], False)              # "gear2": another box of lost gear (coffin.py)
        events = getattr(getattr(world, "world_events", None), "marks", None)
        for number, _ in getattr(events, "shown", {}).values():
            yield row(EVENT, number, True)
        from . import vendor_mark                        # ALTA_VENDOR_MARK. Off: []
        for number in vendor_mark.numbers():
            yield row(EVENT, number, True)
        known = outposts.of(world)
        for made in getattr(getattr(world, "life", None), "managers", ()):
            if isinstance(made, map_places.MapPlaces) and known is not None:
                for key, mark in made.marks.items():
                    place = known.by_key.get(key)
                    outpost = mark[1] == "found" and getattr(place, "what", "") == "outpost"
                    yield row(OUTPOST if outpost else OTHER, mark[0], True)
        land = lawless.now()
        for key, mark in getattr(getattr(land, "marks", None), "marks", {}).items():
            if mark[1][0] == "market":                   # the names of the regions are no places to walk to
                yield row(OUTPOST, mark[0], True)

    def targets(self, x: float, y: float) -> tuple:
        """The marks the compass should have now, as their numbers in order."""
        if self.step_ not in ("one", "all"):
            return ()
        prod, rows = self.world.producer, []
        for one in self._rows(x, y):
            if one is None:
                continue
            rank, far, number, near = one
            if prod.entities[number].leaving or (number not in prod._known and number not in self.named):
                continue                                 # the game has not confirmed it yet, or it is on its way out
            if near and far > (RANGE_OUT if number in self.named else RANGE):
                continue
            rows.append((rank, far, number))
        return tuple(sorted(number for *_, number in sorted(rows)[:1 if self.step_ == "one" else MOST]))

    def _there(self) -> tuple:
        entities = self.world.producer.entities
        return tuple(n for n in self.named if n in entities and not entities[n].leaving)

    # -- four times a second --
    def here(self) -> bool:
        return _now is self and self.hand.here()

    def step(self, clock: float, x: float, y: float) -> None:
        if not self.here() or getattr(self.world, "producer", None) is None:
            return
        from . import arrow_marks
        if self.on or arrow_marks.on() and not self.failed:
            try:
                self.hand.show(clock, self.wanted())
            except Exception as ex:  # noqa: BLE001 - the map without them is better than a step that fails four times a second
                self.on, self.failed = frozenset(), True
                log.warning("[WAYMARKS] no marks of yours on the map in this join: %s: %s", type(ex).__name__, ex)
        if self.step_ in ("one", "all"):
            try:
                want = self.targets(x, y)
                if want != self.named and (clock >= self._next or self._there() != self.named):      # one that left goes at once
                    self.named, self._next = want, clock + PACE
                    log.info("[WAYMARKS] on the compass: %s", ", ".join(map(str, want)) or "nothing")
                    self.server.panels._changed()        # the body's scripts go out again
            except Exception as ex:  # noqa: BLE001 - as above
                self.step_, self.named = "empty", ()
                log.warning("[WAYMARKS] no marks on the compass in this join: %s: %s", type(ex).__name__, ex)


# --- for ds/server.py ----------------------------------------------------------------------------------------------------------
def body_scripts(extra: str) -> str:
    """The body's list of scripts with the compass's at its end; as it was without the switch or without the HUD."""
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if str(HUD) not in have or str(COMPASS) in have or not compass():
        return extra
    return f"{extra},{COMPASS}:{COMPASS_BITS:x}"


def live_state(netid: int, state: dict) -> dict | None:
    """The compass's script with its list as it is now; None for every other one and without the switch."""
    if netid != COMPASS or _now is None or not _now.step_ or not _now.here() or state.get("var_members") != 1:
        return None
    from .inventory import EntityRef, ListOf
    named = _now._there()
    return dict(state, branch_value=COMPASS_BITS, var_values={0: ListOf(*map(EntityRef, named))} if named else {})


def feed_exit(entity: int, value: dict | None) -> bool:
    """The game's map says where it was clicked. -> it was that."""
    from . import window_actions, worldmap
    if _now is None or not _now.here() or "waypoint" not in _now.on or entity != worldmap.MAP_ID:
        return False
    if window_actions.exit_of(value) != ("DR_Map", 0, 0):
        return False
    name, members = window_actions.content(value) or ("", {})
    if name != "Map_ClientRequest_Waypoint":
        return False
    try:
        _now.click(float(members["Location"]["X"]), float(members["Location"]["Y"]))
    except Exception as ex:  # noqa: BLE001 - this is the path of the player's input, and nobody above it catches
        log.warning("[WAYMARKS] a click on the map that says no place: %s: %s", type(ex).__name__, ex)
    return True


def command(rest: str, position) -> str:
    """/waypoint: tells, sets or takes away."""
    if _now is None or "waypoint" not in _now.on:
        raise ValueError(f"waypoints are off ({SWITCH}=1)")
    words = rest.lower().replace(",", " ").split()
    if words == ["off"]:
        return "The waypoint is gone." if _now.clear() else "There is no waypoint."
    if words == ["here"]:
        _now.set(*position[:2])
    elif words:
        try:
            x, y = map(float, words)
        except ValueError:
            raise ValueError("say /waypoint x y, /waypoint here or /waypoint off") from None
        _now.set(x, y)
    if _now.waypoint is None:
        return "There is no waypoint. Click on the map, or /waypoint x y."
    far = math.dist(_now.waypoint[:2], position[:2]) / 100
    return f"The waypoint is at {_now.waypoint[0]:.0f}, {_now.waypoint[1]:.0f}, {far:.0f} m from you."


def joined(server) -> Waymarks | None:
    """Once for each join, after map_places.joined. None without a switch, and then nothing was touched."""
    global _now
    from . import producer, progress_save, worldmap
    life = getattr(server.world, "life", None)
    for before in [m for m in getattr(life, "managers", ()) if isinstance(m, Waymarks)]:
        life.managers.remove(before)
    _now = None
    if not kinds() and not compass():
        return None
    if life is None or not worldmap.wanted()[0]:
        log.warning("[WAYMARKS] %s and %s need ALTA_MAP=1: nothing is marked", SWITCH, COMPASS_SWITCH)
        return None
    for number in range(19800, LAST + 1):                # what the join before announced and had no time to take back
        producer.ANNOUNCED.pop(number, None)
    made = Waymarks(server)
    from . import arrow_marks
    if made.on or arrow_marks.on():
        server.world._numbers.update(MARK_IDS)           # no thing of the world takes a mark's number
    if "waypoint" in made.on:
        progress_save.keep(progress_save.character_register(server), "waypoint", made.dump, made.load)
    life.managers.append(made)                           # the last: it sees what the others made and took away in the same look
    _now = made
    log.info("[WAYMARKS] on the map: %s; the compass: %s", ", ".join(k for k in KINDS if k in made.on) or "nothing", made.step_ or "off")
    return made
