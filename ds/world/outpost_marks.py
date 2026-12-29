"""Outposts on the game's own map and compass, and the "discovered" banner (23 December 2026). NOT SEEN in a game: offline only.

  ALTA_OUTPOST_MARKS=marks     a mark on the map (key M) for the first outpost and for each outpost the player has found:
                               a thing of its own in the world, the game's DR_NavigationMarker_Outpost, with the shop's icon
  ALTA_OUTPOST_MARKS=name      marks, and the outpost's name as the mark's title (a text the server announces)
  ALTA_OUTPOST_MARKS=compass   marks, and the same marks on the compass at the top of the HUD (two scripts more)
  ALTA_OUTPOST_MARKS=banner    the game's banner "area discovered" for a new area and for a found outpost; no marks
  ALTA_OUTPOST_MARKS=1         all four. Several with commas: marks,banner
  ALTA_OUTPOST_MARKS_MOST=4    how many marks are in the world at once (1 to 8): the nearest ones
  ALTA_OUTPOST_BANNER_BITS=c0  for a test: the branch bits (hex) of script 857 while the banner is up
Off without ALTA_OUTPOST_MARKS: nothing here runs, nothing is announced, every byte to the game is as before. It needs
ALTA_OUTPOSTS=1 (outposts.py knows the outposts and what was found), ALTA_MAP=1 for the map, and it wants ALTA_MAP_ZOOM=1 (see
"the size" below). TRY EACH STEP ALONE FIRST, in the order above.

Marks on every claim: READ = in a file on this disk, MEASURED = by tests/test_outpost_marks.py, SEEN = in a recorded game run,
INFERRED = reasoned, UNKNOWN. "reader" = emulator_out/swarm4/game-side/reader/out. Note with all of it:
project-status/swarm-findings/on-screen-2026-12-23/outpost-marks.md

THE MARK (step marks). It is built the way worldmap.py builds the player's arrow, and the arrow was SEEN drawn on the map (run
respond-20261223-003449): a thing made of a bare script recipe, Remote, with a place, and three scripts on it.
  1656 DR_NavigationMarker_Outpost, Remote: 4 bits, 8 variables (READ reader DR_NavigationMarker_Outpost.txt; MEASURED the same
       in data/script_state.json). Sent: variable 2 Icon = the shop type's icon (READ data/outposts.json "icon_number", an asset
       of the game's fixed list, as the arrow's layer is), with `name` variable 1 Name. Not sent: variable 4 Outpost (the outpost
       is no thing of this server), the stagecoach, destroyed, under attack. Branch bits 0: the script has no condition
       (READ), and the arrow was drawn with none of its "make a part" bits set (SEEN).
  137  DR_Component_MapAnnotation, Remote, 2 variables: 0 DefaultLayer = 722 STUI_EMapLayer_AnnotationsDefault (READ: state 10
       of 1656 names that layer; the arrow has 1828, the High one).
  159  DR_Component_MapAnnotation_SpatiallyRelevant, Remote, 1 variable: AllViewers = [the body]. READ: its part that only the
       game runs asks "is the one who looks in AllViewers" and then hands the mark to the map (ITF_IPlayer_Map_Client).
INFERRED, a run has to show it:
  * that the game leaves the icon the server sent alone. READ: states 1 to 7 of 1656 copy icon and name FROM the outpost. They
    hang under state 0 (bit 0, not set). If the game runs them anyway the icon is wiped and the mark is an empty frame.
  * the size. READ (1656, the part that draws, state 2): TEMP_Size = Self().IDiscoveryManager.TEMP_DevOptions.OutpostSize of the
    one who looks. That is script 1179 on the body, which only ALTA_MAP_ZOOM=1 sends (worldmap.py, OutpostSize 32; NOT SEEN).
    Without it the size is 0 and the mark may be there and not be seen.
  * the place. Until poi_peek.py has read the real places, the outposts are the server's own dealing (outposts.py, "own"): the
    mark stands where /outpost leads, not where the game draws its buildings.
Which outposts: READ (reader DR_PlayerBody.txt states 146 to 151) a new player is shown the tier 1 outpost nearest to the first
place until they have been there: that is the first mark, at the join. Then every found outpost (READ DR_NavigationMarker_Outpost
states 9 to 11: seen by who found it). At most ALTA_OUTPOST_MARKS_MOST at once, the nearest; one more comes when found. A mark
that is not among the nearest any more leaves only to make room for a nearer one, and its number is not used again in this join.

THE NAME (step name). Variable 1 of 1656 is a text of the kind the server writes (16 bytes, kind 14d447aa8, MEASURED; the same
kind downed.py writes, SEEN run 184311). An outpost's name is no word of the game's list, so it is announced
(producer.ANNOUNCED; numbers 12650 to 12699, ANNOUNCING_NUMBERS.md). READ (the part that draws, state 3): the map shows it as
the title when the mark is pointed at, over the subtitle "Outpost".

THE COMPASS (step compass). Why it shows no marks today, READ:
  * reader DR_PlayerBody_HUD.txt state 17: the HUD makes DR_Compass (756) on the body. The server never sent 756, so nobody
    takes ITF_ICompass, and the compass has no list of things to draw.
  * reader DR_Component_CompassAnnotation.txt (155): a thing gets on the compass by carrying 155; its state 5 hands the thing
    to every viewer's compass. Nothing the server sends carries 155. The player's own arrow would not show either: its state 4
    takes the player out of the viewers (".Except(Player)").
  * reader DR_Compass.txt: 756 keeps the things in ValidTargets, its one variable when Simulated (MEASURED), and its part that
    only the game runs draws one WBP_CompassPOIMarkerWidget for each, asking the thing for its widget as the map does.
So two things are sent: script 155 on each mark (Remote, 1 variable: AllViewers = [the body]) and script 756 on the body
(Simulated, bits 0 and 1, ValidTargets = the marks that are in the world). INFERRED: that the server has to fill ValidTargets
itself (the body's scripts are stepped by the game, but it takes their variables from the server, as with the windows);
that bits 0 ("takes ITF_ICompass") and 1 ("the game's own part runs") are what it needs; that range 0 means "always" (READ
DR_Compass, state 14: the range is only watched when it is above 0; the real mark has 500 m, which the server cannot send in
the Remote form). A mark is named to the compass only after a message has carried it.

THE BANNER (step banner). READ reader DR_Component_MapDiscovery.txt: script 857 on the body (the HUD makes it, state 18) draws
WBP_UIDiscoverMessage in the HUD's banner slot from four of its own variables: 1 CurrentGlobalZoneString, 2 CurrentSubZoneString
(both texts of the kind the server writes, MEASURED), 8 CurSubZoneTier, 13 IsSubZoneDiscovery. The widget (state 13) hangs under
Power state 9 (bit 6) and Defer state 10 (bit 7); a Wait of 10 seconds (state 14) ends it. So for 10 seconds the server sends
bits 6 and 7 and the four values, then the bits off. The texts are announced like the names. A new area: its name and its
region. A found outpost: the outpost's name with the area's name above it. That second use is OURS: the game's own banner for a
place (DR_DiscoveryManager state 26) takes its name from a thing in the world and as a 40-byte Text the server cannot write.
INFERRED: which bit of Power and Defer means "on" (the first, each has one); that the game draws the widget when the server
says so although it steps the body's scripts itself; no sound (the game's sounds are actions the server does not send).

The numbers of the marks are 20 to 23 and then 19 down to 4 (20 in all). READ: 1 to 3 the player, 24 to 39 the challenge
sets (challenge_list.py, written the same day: the first form of this file took 20 to 39 and ran into them), 41 to 48 weapons
and the own shot, 50 and 51 the map, 52 to 57 the crafting slot, 59 and up the backpack, 90 to 99 named things, 100 and up
the world's things. INFERRED: that the game takes any free number (spawns.py says so; 4 to 23 were never in a game).

REVIEWED 23 December 2026 (offline): every script number, member number, bit count and kind above was read again in
reader/out and data/script_state.json and fits. The branch bits of 857 are the reader's (DR_Component_MapDiscovery.txt:
Power state 9 = bit 6, Defer state 10 = bit 7); the same reader's bits are the ones the map window (bits 3 and 16) and the
character window (bit 12) were SEEN to open with, and those windows drew with their "Widget State" bit left off, so bit 8
is not sent here either."""
from __future__ import annotations

import logging
import math
import os

from .. import switches

log = logging.getLogger("ds.outpost_marks")

SWITCH, MOST_SWITCH, BITS_SWITCH = "ALTA_OUTPOST_MARKS", "ALTA_OUTPOST_MARKS_MOST", "ALTA_OUTPOST_BANNER_BITS"
STEPS = ("marks", "name", "compass", "banner")
NEEDS_MARKS = ("name", "compass")

FOLDER = "/Game/Alta/Gameplay/Core/Navigation/NavigationMarkers/Outpost/"
MARK_RECIPE = FOLDER + "DR_NavigationMarker_Outpost.DR_NavigationMarker_Outpost"
MARK, MARK_MEMBERS, MARK_BIT_COUNT, MARK_NAME, MARK_ICON = 1656, 8, 4, 1, 2     # Remote
ANNOTATION, ANNOTATION_MEMBERS, LAYER, LAYER_DEFAULT = 137, 2, 0, 722             # Remote; STUI_EMapLayer_AnnotationsDefault
SEEN_BY, SEEN_BY_MEMBERS = 159, 1                                                 # Remote; variable 0: who sees it
ON_COMPASS, ON_COMPASS_MEMBERS = 155, 1                                           # Remote; variable 0: who sees it
COMPASS, COMPASS_MEMBERS, COMPASS_BIT_COUNT, COMPASS_TARGETS = 756, 1, 2, 0       # on the body, Simulated
COMPASS_BITS = 1 << 0 | 1 << 1                           # [0] takes ITF_ICompass, [1] the part only the game runs
BANNER, BANNER_MEMBERS, BANNER_BIT_COUNT = 857, 14, 29   # on the body, Simulated
BANNER_ZONE, BANNER_SUBZONE, BANNER_TIER, BANNER_IS_SUB = 1, 2, 8, 13
BANNER_BITS = 1 << 6 | 1 << 7                            # Power state 9, Defer state 10 (READ: reader DR_Component_MapDiscovery.txt)
BANNER_SECONDS, BANNER_GAP = 10.0, 1.0                   # READ: Wait State 10; the gap between two is OURS
HUD = 279
TEXT_KIND, NUMBER_KIND, BOOL_KIND = "14d447aa8", "14d447968", "14d447728"
ICON_OF_GENERAL = 4819                                   # MSDF_Outpost_GeneralStore_Icon, when a kind has no icon in the file

MARK_IDS = (20, 21, 22, 23) + tuple(range(19, 3, -1))    # each used once in a join; 24 to 39 are challenge_list.py's
MOST, MOST_LIMIT = 4, 8
MARK_ROOM = 400                                          # bits a mark takes in every message: 359, rounded up (MEASURED: the test)
MARK_FIRST = 1600                                        # and in the one message that brings its scripts: 1181 to about 1550
LOOK_EVERY = 2.0                                         # seconds between two choosings of the marks
NEARER_BY = 30_000.0                                     # units a new outpost must be nearer than the farthest mark to replace it
TEXT_FIRST, TEXT_COUNT = 12650, 50                       # the announced numbers of this module
TEXT_LETTERS = 60
FRAMES_HOLD = 30                                         # frames a place is told as new (as worldmap.py)

_texts: dict[str, int] = {}                              # text -> its announced number; kept for as long as the server runs
_warned: set = set()
_now: "Marks | None" = None                              # of the newest join: the server has one player


def steps(text: str | None = None) -> frozenset:
    """What ALTA_OUTPOST_MARKS switches on, read each time: names out of STEPS. Empty = off. `name` and `compass` bring
    `marks` with them."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    names = {n.strip() for n in text.split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true", "all"}:
        names = names - {"1", "on", "yes", "true", "all"} | set(STEPS)
    for name in sorted(names - set(STEPS) - _warned):
        _warned.add(name)
        log.warning("%s: nothing is called %r; there are: %s, or 1 for all", SWITCH, name, ", ".join(STEPS))
    names &= set(STEPS)
    if names & set(NEEDS_MARKS):
        names.add("marks")
    return frozenset(names)


def most() -> int:
    try:
        return max(1, min(MOST_LIMIT, int(switches.text(MOST_SWITCH).strip() or MOST)))
    except ValueError:
        return MOST


def banner_bits() -> int:
    """The branch bits of 857 while the banner is up; ALTA_OUTPOST_BANNER_BITS (hex) for a test."""
    try:
        text = switches.text(BITS_SWITCH).strip()
        return (int(text, 16) if text else BANNER_BITS) & ((1 << BANNER_BIT_COUNT) - 1)
    except ValueError:
        return BANNER_BITS


def _shape(netid: int, mode: int) -> dict | None:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    if not 0 <= netid < len(sim.ADIC_RECORDS):
        return None
    return script_state.state_for(sim.ADIC_RECORDS[netid], mode)


def _kind(shape: dict, member: int) -> str:
    kinds = shape.get("var_kinds") or []
    return kinds[member][1] if 0 <= member < len(kinds) else ""


def kinds_fit(step: str) -> str:
    """"" when the game's recorded layouts are what this file was written for; else what is different. A wrong member
    number shows here and not as a crash."""
    from . import producer
    remote, simulated = producer.DS_SYNC_REMOTE, producer.DS_SYNC_SIMULATED

    def check(netid, mode, members, bit_count=None, kinds=()):
        shape = _shape(netid, mode)
        if not shape:
            return f"the layout of script {netid} is not recorded (data/script_state.json)"
        if shape.get("var_members") != members or (bit_count is not None and shape.get("branch_bits") != bit_count):
            return f"script {netid} has another layout"
        for member, kind in kinds:
            if _kind(shape, member) != kind:
                return f"variable {member} of script {netid} is of another kind"
        return ""
    if step == "marks":
        return (check(MARK, remote, MARK_MEMBERS, MARK_BIT_COUNT) or check(ANNOTATION, remote, ANNOTATION_MEMBERS)
                or check(SEEN_BY, remote, SEEN_BY_MEMBERS))
    if step == "name":
        return check(MARK, remote, MARK_MEMBERS, MARK_BIT_COUNT, [(MARK_NAME, TEXT_KIND)])
    if step == "compass":
        return check(ON_COMPASS, remote, ON_COMPASS_MEMBERS) or check(COMPASS, simulated, COMPASS_MEMBERS, COMPASS_BIT_COUNT)
    if step == "banner":
        return check(BANNER, simulated, BANNER_MEMBERS, BANNER_BIT_COUNT, [
            (BANNER_ZONE, TEXT_KIND), (BANNER_SUBZONE, TEXT_KIND), (BANNER_TIER, NUMBER_KIND), (BANNER_IS_SUB, BOOL_KIND)])
    return f"there is no step {step!r}"


def ready() -> frozenset:
    """The steps that are switched on AND whose layouts fit. What does not fit is named in the log once and left out."""
    out = set()
    for step in steps():
        why = kinds_fit(step)
        if not why:
            out.add(step)
        elif (step, why) not in _warned:
            _warned.add((step, why))
            log.warning("[MARKS] %s=%s is left out: %s", SWITCH, step, why)
    if "marks" not in out:
        out -= set(NEEDS_MARKS)
    return frozenset(out)


# --- texts the game does not have ------------------------------------------------------------
def plain(text) -> str:
    """A text as it can be announced: plain letters only (producer.write_announced sends a byte for each)."""
    return "".join(c for c in str(text or "") if " " <= c <= "~").strip()[:TEXT_LETTERS].strip()


def text_number(text) -> int | None:
    """The number the game is told this text by, announced from the next message on. None: no text, or no number left.
    Only ever called with a step switched on: nothing is announced otherwise."""
    from . import producer
    words = plain(text)
    if not words:
        return None
    if words not in _texts:
        if len(_texts) >= TEXT_COUNT:
            if "full" not in _warned:
                _warned.add("full")
                log.warning("[MARKS] all %d announced numbers are used: new names and banners are left out", TEXT_COUNT)
            return None
        _texts[words] = TEXT_FIRST + len(_texts)
    number = _texts[words]
    if producer.ANNOUNCED.setdefault(number, words) != words:
        log.error("[MARKS] the number %d is taken by something else: the text is not sent", number)
        return None
    return number


def _text(text):
    """producer.Text of an announced text, or None."""
    from . import producer
    number = text_number(text)
    return producer.Text(number) if number is not None else None


# --- one join ---------------------------------------------------------------------------------
class Marks:
    """One for each join. A manager of life.Life, after outposts.Outposts: four times a second it looks at what was found."""

    def __init__(self, world, body: int = 3, changed=None, on: frozenset | None = None) -> None:
        self.world, self.body, self.changed = world, int(body or 3), changed
        self.on = ready() if on is None else frozenset(on)
        self._game = getattr(world, "things", None)      # sim.new_game makes a new one: then this join is over
        self.marks: dict[str, int] = {}                  # outpost key -> the number of its mark in the world
        self._ids = list(MARK_IDS)                       # numbers not used in this join yet
        self._next_look = 0.0
        self._known: dict | None = None                  # how much of each found list was looked at; None: not yet
        self._named: tuple = ()                          # the marks the compass was last told
        self._banners: list = []                         # waiting: (zone text, sub-zone text, tier, is a sub-zone)
        self.banner: tuple | None = None                 # the one that is up
        self._banner_until = 0.0
        self._full = False

    # -- which outposts --
    def _outposts(self):
        from . import outposts
        return outposts.of(self.world)

    def wanted(self, known, x: float, y: float) -> list:
        """The outposts that should have a mark now, the nearest first: every found one and, until it is found, the first
        outpost (READ: the starter outpost is shown from the start). At most most()."""
        found = set(known.found["outpost"])
        rows = [p for p in known.outposts() if p.key in found]
        first = known.starter()
        if first is not None and first.key not in found:
            rows.append(first)
        return sorted(rows, key=lambda p: math.dist(p.at[:2], (x, y)))[:most()]

    # -- the mark's scripts and entity --
    def mark_scripts(self, place) -> list:
        from . import producer
        from .inventory import AssetRef, EntityRef, ListOf
        remote = producer.DS_SYNC_REMOTE
        icon = int((self._outposts().kinds.get(place.kind) or {}).get("icon_number") or ICON_OF_GENERAL)
        values = {MARK_ICON: AssetRef(icon)}
        if "name" in self.on:
            name = _text(place.name)
            if name is not None:
                values[MARK_NAME] = name
        viewers = ListOf(EntityRef(self.body))
        out = [{"id": 1, "script": MARK, "state": dict(_shape(MARK, remote), branch_value=0, var_values=values)},
               {"id": 2, "script": ANNOTATION, "state": dict(_shape(ANNOTATION, remote), var_values={LAYER: AssetRef(LAYER_DEFAULT)})},
               {"id": 3, "script": SEEN_BY, "state": dict(_shape(SEEN_BY, remote), var_values={0: viewers})}]
        if "compass" in self.on:
            out.append({"id": 4, "script": ON_COMPASS, "state": dict(_shape(ON_COMPASS, remote), var_values={0: viewers})})
        return out

    def mark_entity(self, number: int, place, appear: int):
        """The mark: a thing with a place and no body, as the player's arrow (worldmap.WorldMap.arrow_entity)."""
        from . import producer, spawns
        asset, instances = producer.ds_asset_id(MARK_RECIPE), self.mark_scripts(place)
        e = producer.Entity(entity_id=number, archetype="DR_NavigationMarker_Outpost", sync_mode=producer.DS_SYNC_REMOTE,
                            appear_frame=appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET | 1 << producer.MOVEMENT_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
            asset, frame_offset=max(0, frame - appear), guid=None)
        spawns.put(e, place.at, 0.0, appear)
        e.bucket_payloads[producer.MOVEMENT_BUCKET] = lambda frame: producer.encode_movement_bucket(
            e.position, frame_offset=max(0, frame - e.moved_frame - FRAMES_HOLD), rotation=e.rotation)
        sent = producer.SentOnce()

        def ds_data(frame):
            if not sent.due(frame):
                return None
            sent.note(frame)
            return spawns.encode_ds_data(instances, producer.DS_SYNC_REMOTE)
        e.ds_data, e.ds_lost = ds_data, sent.lost
        return e

    def _add(self, place) -> bool:
        from . import producer
        world, prod = self.world, getattr(self.world, "producer", None)
        if prod is None:
            return False
        number = next((n for n in self._ids if n not in prod.entities), None)
        if number is None:
            if not self._full:
                self._full = True
                log.warning("[MARKS] every number for a mark was used in this join: no more marks come")
            return False
        room = getattr(world, "room_bits", None)
        if room is not None and world.used_bits(wild=False) + MARK_FIRST > room:
            if "room" not in _warned:
                _warned.add("room")
                log.warning("[MARKS] the messages have no room for one more mark")
            return False
        appear = max(1, prod.frame_index + 1)
        producer.try_out([self.mark_entity(number, place, appear)])      # what is wrong with it shows here, not in a message
        prod.add_entity(self.mark_entity(number, place, appear))
        self._ids.remove(number)
        if room is not None:
            world.room_bits -= MARK_ROOM
        self.marks[place.key] = number
        log.info("[MARKS] + mark %d for %s (%s) at %.0f, %.0f", number, place.name, place.shop or place.kind, *place.at[:2])
        return True

    def _remove(self, key: str) -> None:
        number = self.marks.pop(key, None)
        prod = getattr(self.world, "producer", None)
        if number is None or prod is None:
            return
        if prod.remove_entity(number) and getattr(self.world, "room_bits", None) is not None:
            self.world.room_bits += MARK_ROOM
        log.info("[MARKS] - mark %d (%s)", number, key)

    def _choose(self, known, x: float, y: float) -> None:
        want = self.wanted(known, x, y)
        keys = {p.key for p in want}
        limit = most()
        for place in want:
            if place.key in self.marks:
                continue
            if len(self.marks) >= limit:
                # full: the farthest mark that is not wanted any more makes room, when the new one is clearly nearer
                spare = [k for k in self.marks if k not in keys and k in known.by_key]
                gone = [k for k in self.marks if k not in known.by_key]
                far = gone[0] if gone else max(spare, key=lambda k: math.dist(known.by_key[k].at[:2], (x, y)), default=None)
                if far is None:
                    break
                if not gone and math.dist(known.by_key[far].at[:2], (x, y)) - math.dist(place.at[:2], (x, y)) < NEARER_BY:
                    continue
                self._remove(far)
            try:
                self._add(place)
                break                                    # one in a look: its scripts take room in one message
            except Exception as ex:  # noqa: BLE001 - a mark less is better than a step that fails four times a second
                if ("add", type(ex).__name__) not in _warned:
                    _warned.add(("add", type(ex).__name__))
                    log.warning("[MARKS] no mark for %s: %s: %s", place.name, type(ex).__name__, ex)
                break

    # -- the compass --
    def shown(self) -> tuple:
        """The numbers of the marks the game has been sent and that are not leaving, in order."""
        prod = getattr(self.world, "producer", None)
        entities, sent = getattr(prod, "entities", {}), getattr(prod, "_shown", None)
        out = []
        for number in sorted(self.marks.values()):
            entity = entities.get(number)
            if entity is not None and not entity.leaving and entity.archetype == "DR_NavigationMarker_Outpost" and (
                    sent is None or number in sent):
                out.append(number)
        return tuple(out)

    # -- the banner --
    def _look_found(self, known, x: float, y: float) -> None:
        """What was found since the last look goes into the banner's queue. The first look takes everything as known: what
        came back from the saved file, and the area the player stands in at the join (outposts.py does not speak of it
        either)."""
        counts = {what: len(known.found[what]) for what in ("outpost", "area")}
        before, self._known = self._known, counts
        if before is None or "banner" not in self.on:
            return
        area_name = known.areas.name(x, y) if known.areas is not None else ""
        sub, _, region = area_name.partition(", ")
        for key in known.found["outpost"][before["outpost"]:]:
            place = known.by_key.get(key)
            if place is not None:                        # OURS: the outpost's name where the game writes the sub-zone's
                self._banners.append((sub if area_name != "the sea" else "", place.name, place.tier, True))
        came = counts["outpost"] > before["outpost"]      # an outpost's banner names the area already: one banner, not two
        for area in known.found["area"][before["area"]:]:
            if came or known.areas is None or area != known.areas.at(x, y) or not sub:
                continue                                 # its name is only known while the player stands in it
            self._banners.append((region, sub, known.areas.tiers.get(area, 0), bool(region)))

    def _banner_step(self, clock: float) -> bool:
        """-> True when what the body's script says has changed."""
        if self.banner is not None and clock >= self._banner_until:
            self.banner, self._banner_until = None, clock + BANNER_GAP
            return True
        if self.banner is None and self._banners and clock >= self._banner_until:
            zone, sub, tier, is_sub = self._banners.pop(0)
            texts = (_text(zone) if zone else None, _text(sub))
            if texts[1] is None or (zone and texts[0] is None):
                return False                             # no number left for it: outposts.py's chat line stays the only word
            self.banner, self._banner_until = (texts[0], texts[1], float(tier or 0), bool(is_sub)), clock + BANNER_SECONDS
            log.info("[MARKS] banner: %s%s, tier %d", f"{zone} / " if zone else "", sub, tier or 0)
            return True
        return False

    # -- four times a second --
    def here(self) -> bool:
        """Still the join this was made for, and the switch still says so."""
        return bool(steps()) and getattr(self.world, "things", None) is self._game

    def step(self, clock: float, x: float, y: float) -> None:
        known = self._outposts()
        if known is None or not self.on or not self.here():
            return
        moved = False
        self._look_found(known, x, y)
        if "banner" in self.on:
            moved = self._banner_step(clock)
        if "marks" in self.on and clock >= self._next_look:
            self._next_look = clock + LOOK_EVERY
            self._choose(known, x, y)
        if "compass" in self.on and self.shown() != self._named:
            self._named, moved = self.shown(), True
        if moved and callable(self.changed):
            self.changed()                               # the body's scripts go out again

    # -- what the body's scripts say --
    def live_state(self, netid: int, state: dict) -> dict | None:
        from .inventory import EntityRef, ListOf
        if not self.on or not self.here():
            return None
        members = state.get("var_members")
        if "compass" in self.on and (netid, members) == (COMPASS, COMPASS_MEMBERS):
            values = {m: v for m, v in (state.get("var_values") or {}).items() if m != COMPASS_TARGETS}
            named = self.shown()
            if named:
                values[COMPASS_TARGETS] = ListOf(*(EntityRef(n) for n in named))
            return dict(state, branch_value=state.get("branch_value", 0) | COMPASS_BITS, var_values=values)
        if "banner" in self.on and (netid, members) == (BANNER, BANNER_MEMBERS):
            mine = (BANNER_ZONE, BANNER_SUBZONE, BANNER_TIER, BANNER_IS_SUB)
            values = {m: v for m, v in (state.get("var_values") or {}).items() if m not in mine}
            branch = state.get("branch_value", 0) & ~(BANNER_BITS | banner_bits())
            if self.banner is not None:
                zone, sub, tier, is_sub = self.banner
                branch |= banner_bits()
                values.update({BANNER_SUBZONE: sub, BANNER_TIER: tier, BANNER_IS_SUB: is_sub})
                if zone is not None:
                    values[BANNER_ZONE] = zone
            return dict(state, branch_value=branch, var_values=values)
        return None


# --- for the server (the hooks are in the note) ---------------------------------------------------
def body_scripts(extra: str) -> str:
    """The body's list of scripts ("12:c,225:...") with the compass's and the banner's at its end, so that the numbers of
    the others stay. Unchanged without the switch, without the HUD script, and for a layout that is not the recorded one.
    HOOK: ds/server.py, where weapons.body_scripts is called."""
    if not steps() or not extra:
        return extra
    from . import outposts
    if not outposts.wanted():                            # from_env will make nothing: no never-sent script for nothing
        return extra
    on = ready()
    if not on:
        return extra
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if str(HUD) not in have:
        return extra
    for step, script in (("compass", COMPASS), ("banner", BANNER)):
        if step in on and str(script) not in have:
            extra = f"{extra},{script}"
    return extra


def live_state(netid: int, state: dict) -> dict | None:
    """One of the body's script states with the compass's list or the banner in it; None for every other script, and always
    without the switch. HOOK: ds/server.py, state_now."""
    if _now is None or not _now.on:
        return None
    try:
        return _now.live_state(netid, state)
    except Exception as ex:  # noqa: BLE001 - the body's other scripts come first
        log.error("[MARKS] the body's part could not be written: %s: %s", type(ex).__name__, ex)
        return None


def from_env(world, body: int = 3, changed=None) -> Marks | None:
    """For ds/server.py, once for each join, AFTER progression.from_env (which makes world.outposts). `changed()` makes the
    body's scripts go out again (panels.HudPanels._changed). Never raises; None without the switch, and then nothing was
    touched."""
    global _now
    before, _now = _now, None
    try:
        life = getattr(world, "life", None)
        if before is not None and life is not None and before in life.managers:
            life.managers.remove(before)                 # a second join in one run: the marks of the game before are not this one's
        if not steps():
            return None
        from . import outposts
        if outposts.of(world) is None:
            log.warning("[MARKS] %s needs ALTA_OUTPOSTS=1: nothing is marked", SWITCH)
            return None
        on = ready()
        if not on:
            return None
        made = Marks(world, body, changed, on)
        if life is None:
            log.warning("[MARKS] this world has nobody who looks four times a second: nothing is marked")
            return None
        life.managers.append(made)                       # after outposts.Outposts: it finds, this one shows
        _now = made
        if "marks" in on:
            from . import worldmap
            if not worldmap.wanted()[0]:
                log.warning("[MARKS] without ALTA_MAP=1 there is no map to draw the marks on")
            elif not worldmap.zoom_wanted():
                log.warning("[MARKS] without ALTA_MAP_ZOOM=1 the game has no size for the marks: they may not be seen")
        log.info("[MARKS] on: %s; at most %d marks, numbers %d to %d", ", ".join(s for s in STEPS if s in on), most(),
                 min(MARK_IDS), max(MARK_IDS))
        return made
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[MARKS] no marks: %s: %s", type(ex).__name__, ex)
        _now = None
        return None


def of_now() -> Marks | None:
    return _now
