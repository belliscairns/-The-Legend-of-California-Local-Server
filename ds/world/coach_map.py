"""The stagecoach's map: F at a coach driver opens the game's own map with a mark for every outpost the coach goes to, and a click
on one pays and goes there (25 December 2026). NOT SEEN in a game yet: offline only.

  ALTA_COACH_MAP=click   the map of the key M, with marks "Name (5 dollars)" of a form that was SEEN; a click within 500 m of one
                         travels, any other click is the waypoint's as ever (also 1)
  ALTA_COACH_MAP=call    click, and the body carries the two calls that open the map for a coach in the real game (7610, 4600)
  ALTA_COACH_MAP=mode    call, and the part that tells the map which coach one stands at (7620)
  ALTA_COACH_MAP=node    mode, and every mark is a coach stop (1727): it can be chosen, and its card has the button that travels.
                         A click beside a mark does nothing then
  ALTA_COACH_MAP=fare    node, and the library that reckons the fare on the card (4909)
TRY THEM IN THIS ORDER, one run for each. Off, or while the map was not opened at a driver: every byte as before.
Needs ALTA_STAGECOACH=1, ALTA_MAP=1, ALTA_MAP_ZOOM=1 and the map among ALTA_WINDOWS. Whatever is missing (also: no room in the messages, night,
no other outpost found): the page of stagecoach.py. Paying, going and every refusal are stagecoach.Coaches.travel's.

NOT DR_TravelMap: it has no NetId here, neither the file nor a part (MEASURED), so it cannot be named to the game; and READ: it
chooses a place for a ranch and is not the coach's.

READ, what the coach's own map is (reader DR_Lib_Stagecoach, DR_Player_Map, DR_Component_StagecoachNode, DR_NavigationMarker_Outpost):
  7610 RequestTravel on the player {Invoker, the coach, SourceGraphNode, ..., Complete}; its state 3 calls ShowMap = 4600 on the player,
  under it, while the map is open, 7620; that one starts a part only the game runs, which gives the player ITF_IMapInterop_Stagecoach. A
  mark 1656 whose StagecoachNode has another GraphNode than the coach can be selected, and shows that node's card with the price and the
  button; the button leaves the game as exit 0 of DR_Lib_Stagecoach part 2, with the node (window_actions.json).
SEEN before: 1656 + 137 + 159 as a mark; more scripts on a mark (155); parts of a library called on the body, started by another script's
  instance ("parent"), with the bit of the call and of its named link (the shop window, 3800; PLAYED).
INFERRED, so a run must show it: that 7610 runs under the map's script 611; that a mark can be its own coach stop (in the real game
  the stop is the outpost's, a thing this server has not); GraphNode is only compared with the coach's, so the driver and the mark stand
  for the two nodes of a road network that is not here. The bits "Implement" stay 0, as everywhere (155 with them closed the game).
UNKNOWN: whether a click exactly on a mark of step `click` reaches the map below it. Beside the mark it does, 500 m is wide enough.
OURS: the fare in the title; 500 m; the marks at once and not only for the coach's own towns.

Numbers: texts 26900 to 26999 (one for each name and fare, for the whole run), things 12360 + 4 to 12399 (the first four are map_land.py's),
script instances on the body 21180 to 21182, on the library 21183."""
from __future__ import annotations

import logging
import math
from collections import deque

from . import map_places
from .. import switches

log = logging.getLogger("ds.coach_map")

SWITCH, STEPS = "ALTA_COACH_MAP", ("click", "call", "mode", "node", "fare")
REQUEST, SHOW, TARGET, NODE, FARE = 7610, 4600, 7620, 1727, 4909
WINDOW, PANEL = 611, "map"
IDS = tuple(range(12364, 12400))
TEXT_FIRST, TEXT_LAST = 26900, 26999
I_REQUEST, I_SHOW, I_TARGET, I_FARE = 21180, 21181, 21182, 21183
REQUEST_BITS = 1 << 0 | 1 << 3 | 1 << 4                  # it was called; the call of ShowMap, and its named link
SHOW_BITS = 1 << 0 | 1 << 2                              # it was called; the map is open
TARGET_BITS = 1 << 0
NEAR = 50_000.0                                          # OURS: so far from a mark a click still means it
CALM = 0.5                                               # OURS: a click so soon after the opening is not meant for a mark
AT_ONCE = 3                                              # OURS: new marks in one look
PART_BITS = 1000                                         # what its parts take of the body's message (MEASURED: 583, 845 with 7620)

_texts: dict[str, int] = {}                              # for as long as the server runs
_warned: set = set()


def _once(key, text: str, *args) -> None:
    if key not in _warned:
        _warned.add(key)
        log.warning(text, *args)


def level() -> int:
    """0 off, 1 `click`, ... 5 `fare`."""
    word = switches.text(SWITCH).strip().lower()
    if word in ("", "0", "off", "no", "false"):
        return 0
    if word in ("1", "on", "yes", "true"):
        return 1
    if word not in STEPS:
        _once(word, "%s: nothing is called %r; there are: %s", SWITCH, word, ", ".join(STEPS))
        return 0
    return STEPS.index(word) + 1


def _fits(step: int) -> bool:
    """The recorded layouts are those this file was written for."""
    from . import producer
    from .waymarks import _layout
    sim, remote = producer.DS_SYNC_SIMULATED, producer.DS_SYNC_REMOTE
    needs = [(2, REQUEST, sim, 7, 6), (2, SHOW, sim, 1, 3), (3, TARGET, sim, 2, 2), (4, NODE, remote, 1, 6), (5, FARE, sim, 0, 2)]
    return not map_places.misfit("places") and all(_layout(n, mode, members, bits, ()) for at, n, mode, members, bits in needs if step >= at)


def _sim_shape(netid: int) -> dict:
    from . import outpost_marks, producer
    return outpost_marks._shape(netid, producer.DS_SYNC_SIMULATED)


class Hand(map_places.MapPlaces):
    """map_places.py's way to make a mark, with numbers of its own and without its switch (as waymarks.Hand)."""

    def __init__(self, world, body: int) -> None:
        super().__init__(world, body, frozenset(), None)
        self._free = deque(IDS)

    def here(self) -> bool:
        return getattr(self.world, "things", None) is self._game


class CoachMap:
    """One opening of the map at one driver. A manager of life.Life while it lasts; `coaches.map` is the one that is open."""

    def __init__(self, coaches, driver, step: int) -> None:
        self.coaches, self.driver, self.step_ = coaches, driver, step
        self.server, self.world = coaches.server, coaches.world
        self.panels, self.producer, self.number = self.server.panels, self.world.producer, driver.number
        self.body = int(self.server.body_entity_id or 3)
        self.hand, self.since, self.over = Hand(self.world, self.body), self.world.clock, False
        self.stops = coaches.destinations(driver.place)[:len(IDS)]
        self._room = 0
        for old in _others(self.world):                  # their texts are the same numbers: taken back by this one, when nobody needs them
            for number, until in old.hand._texts.items():
                self.hand._texts[number] = max(until, self.hand._texts.get(number, 0.0))
            old._leave()

    # -- opening --
    def open(self) -> bool:
        room = getattr(self.world, "room_bits", None)
        if self.step_ >= 2 and room is not None:
            if self.world.used_bits(wild=False) + PART_BITS > room:
                return False
            self.world.room_bits, self._room = room - PART_BITS, PART_BITS
        self.world._numbers.update(IDS)                  # no thing of the world takes a mark's number
        try:
            made = self._mark(self.stops[0])             # the nearest: when not even that one goes, the page is better
        except Exception as ex:  # noqa: BLE001 - what cannot be written shows here, before anything went out
            log.warning("[COACH MAP] no map: %s: %s", type(ex).__name__, ex)
            made = False
        if not made:
            self.finish()
            return False
        if self.step_ >= 5 and getattr(self.world, "bag", None) is not None:
            self.world.bag.library_more = lambda world=self.world: library(world)
        self.world.life.managers.append(self)
        self.panels._show(PANEL)
        log.info("[COACH MAP] open at %s: %d places, step %s", self.driver.place.name, len(self.stops), STEPS[self.step_ - 1])
        return True

    @property
    def shown(self) -> bool:
        """The map is open, in this join."""
        return not self.over and self.coaches.map is self and self._join() and PANEL in self.panels.shown

    def _join(self) -> bool:
        return self.coaches.server is self.server and self.server.panels is self.panels and self.world.producer is self.producer \
            and self.server.world is self.world and self.hand.here()

    def _title(self, to) -> tuple[int, str] | None:
        from .outpost_marks import plain
        import unicodedata
        fare = f" ({self.coaches.fare(self.driver.place, to.place):.0f} dollars)"
        name = plain(unicodedata.normalize("NFKD", to.place.name))[:map_places.TEXT_LETTERS - len(fare)].strip()
        words = name + fare
        if words not in _texts:
            if TEXT_FIRST + len(_texts) > TEXT_LAST:
                _once("texts", "[COACH MAP] all numbers for names are used: more places come without a name")
                return None
            _texts[words] = TEXT_FIRST + len(_texts)
        return _texts[words], words

    def _mark(self, to) -> bool:
        from . import producer
        from .inventory import AssetRef, EntityRef
        from .worldmap import LAYER_HIGH
        hand, script = self.hand, map_places.OUTPOST
        number = next((n for n in hand._free if n not in self.producer.entities), None)
        if number is None:
            return False                                 # all are still leaving from the opening before
        kind = self.coaches.outposts.kinds.get(to.place.kind) or {}
        texts, values = {}, {2: AssetRef(int(kind.get("icon_number") or map_places.ICON_OF_GENERAL))}
        title = self._title(to)
        if title is not None:
            texts, values[1] = {title[0]: title[1]}, producer.Text(title[0])
        stop = self.step_ >= 4
        if stop:
            values[5] = EntityRef(number)

        def scripts() -> list:
            return hand._drawn(script, values, LAYER_HIGH) + ([hand._script(4, NODE, {0: EntityRef(number)})] if stop else [])
        hand._announce(texts)
        if not hand._put(lambda: hand._thing(number, script, scripts, texts, to.place.at),
                         AT_ONCE * map_places.FIRST_BITS, "a coach stop"):
            return False
        hand._free.remove(number)
        hand.marks[to.place.key] = (number, "coach", None)
        return True

    # -- four times a second --
    def step(self, clock: float, x: float, y: float) -> None:
        self.hand._clock = clock
        self.hand._forget_texts()
        if self.over:
            if not self.hand._texts:                     # the last text was taken back: nothing is left of it
                self.world.at(clock, self._leave)        # not now: life.Life is walking through its managers
            return
        if not self.shown:
            self.finish()
            return
        near = self.coaches.near()
        if near is not self.driver or near.number != self.number:        # READ: 5 m away the choosing is over
            self.close()
            return
        try:
            for to in [d for d in self.stops if d.place.key not in self.hand.marks][:AT_ONCE]:
                if not self._mark(to):
                    return                               # no room now: with a later look
        except Exception as ex:  # noqa: BLE001 - the list says all of them, a click on a mark still goes
            log.warning("[COACH MAP] no more marks: %s: %s", type(ex).__name__, ex)
            self.stops = [d for d in self.stops if d.place.key in self.hand.marks]

    # -- closing --
    def close(self) -> None:
        if self.shown:
            self.panels.close(PANEL)
        self.finish()

    def finish(self) -> None:
        """The marks go, and the room comes back. The texts follow in step(): the game has to have read them."""
        if self.over:
            return
        self.over = True
        if self.coaches.map is self:
            self.coaches.map = None
        if self._join():                                 # in a new join nothing of this is there any more
            for key in list(self.hand.marks):
                self.hand._remove(key)
            if self._room and self.world.room_bits is not None:
                self.world.room_bits += self._room
        self._room = 0

    def _leave(self) -> None:
        if self in self.world.life.managers:
            self.world.life.managers.remove(self)

    # -- choosing --
    def click(self, x: float, y: float) -> bool:
        """A click on the map. -> True: it was for a coach stop."""
        rows = [(math.dist(to.place.at[:2], (x, y)), to.place.key) for to in self.stops if to.place.key in self.hand.marks]
        far, key = min(rows, default=(math.inf, None))
        if not far <= NEAR:
            return False
        if self.world.clock - self.since >= CALM:
            self.go(key)
        return True

    def chosen(self, number: int) -> None:
        """The button on a mark's card."""
        key = next((key for key, mark in self.hand.marks.items() if mark[0] == number), None)
        if key is not None:
            self.go(key)

    def go(self, key: str) -> None:
        from . import red_message
        self.close()                                     # first: whatever comes, a second click finds nothing to pay for
        trade = self.server.trade
        try:
            trade.say(self.coaches.travel(key))
        except ValueError as ex:                         # trade.Refused: nothing was changed
            words = str(ex)
            if not red_message.refused(words):
                trade.say(words[:1].upper() + words[1:] + ".")

    # -- what the body says --
    def parts(self, entity: int, instances: list) -> list:
        """The calls that are under way while the map is open."""
        from .inventory import EntityRef
        under = next((row[0] for row in instances if row[1] == WINDOW), None)
        if self.step_ < 2 or under is None or {I_REQUEST, I_SHOW, I_TARGET} & {row[0] for row in instances}:
            return []
        coach = EntityRef(self.number)
        out = [(I_REQUEST, REQUEST, dict(_sim_shape(REQUEST), parent=under, branch_value=REQUEST_BITS,
                                         var_values={0: EntityRef(entity), 1: coach, 2: coach})),
               # 4600 reads ^Modes and ^ShowMap, the variables of the map's script 611 that defines it: its other end has to be 611
               # and not 7610, which has no such members (mailbox.md, the two ends of a procedure's part; mail_window.write_link)
               (I_SHOW, SHOW, dict(_sim_shape(SHOW), parent=I_REQUEST, link=(entity, (entity, I_REQUEST), (entity, under)),
                                   branch_value=SHOW_BITS, var_values={}))]
        if self.step_ >= 3:
            out.append((I_TARGET, TARGET, dict(_sim_shape(TARGET), parent=I_REQUEST, branch_value=TARGET_BITS,
                                               var_values={1: EntityRef(entity)})))
        return out


def _others(world) -> list:
    return [m for m in getattr(getattr(world, "life", None), "managers", ()) if isinstance(m, CoachMap)]


def joined(world) -> None:
    """HOOK stagecoach.join: nothing of the join before is left."""
    from . import producer
    for old in _others(world):
        old.finish()
        old._leave()
    for number in range(TEXT_FIRST, TEXT_LAST + 1):
        producer.ANNOUNCED.pop(number, None)


def _open(server) -> CoachMap | None:
    made = getattr(getattr(getattr(server, "world", None), "coaches", None), "map", None)
    return made if made is not None and made.server is server and made.shown else None


# --- the hooks ----------------------------------------------------------------------------------------------------------
def show(coaches, driver) -> bool:
    """HOOK stagecoach.press, after every refusal. -> True: the map is open. False: nothing was done, the page may come."""
    step = level()
    if not step:
        return False
    from . import worldmap
    server, before = coaches.server, coaches.map
    if before is not None:
        if before.shown and before.driver is driver:
            return True                                  # F again: it is open already
        before.close()
    panels = getattr(server, "panels", None)
    if panels is None or PANEL not in panels.windows or not all(worldmap.wanted()[:1]) or not switches.on("ALTA_MAP_ZOOM"):
        _once("needs", "[COACH MAP] %s needs ALTA_MAP=1, ALTA_MAP_ZOOM=1 and the map among ALTA_WINDOWS: the list instead", SWITCH)
        return False
    if not coaches.destinations(driver.place) or not _fits(step):
        return False
    made = coaches.map = CoachMap(coaches, driver, step)
    if made.open():
        return True
    coaches.map = None
    return False


def with_parts(server, instances: list, entity: int) -> list:
    """HOOK ds/server.py, wire_instances: the same list while the coach's map is not open. Never raises."""
    made = _open(server)
    if made is None:
        return instances
    try:
        parts = made.parts(entity, instances)
        return sorted([*instances, *parts], key=lambda row: row[0]) if parts else instances
    except Exception as ex:  # noqa: BLE001
        log.error("[COACH MAP] the call could not be written: %s: %s", type(ex).__name__, ex)
        return instances


def library(world) -> list:
    """HOOK inventory.Bag._library: the script that reckons the fare, while the map is open with step `fare`; else nothing."""
    made = getattr(getattr(world, "coaches", None), "map", None)
    if made is None or made.step_ < 5 or not made.shown:
        return []
    return [(I_FARE, FARE, dict(_sim_shape(FARE), branch_value=0))]


def feed_exit(server, entity: int, value: dict | None) -> bool:
    """HOOK ds/server.py, before the waypoint's: a click on the map, or the button of a card. -> True: it was for the coach."""
    made = _open(server)
    if made is None:
        return False
    from . import window_actions, worldmap
    try:
        where = window_actions.exit_of(value)
        name, members = window_actions.content(value) or ("", {})
        if where == ("DR_Map", 0, 0) and entity == worldmap.MAP_ID and made.step_ < 4 and name == "Map_ClientRequest_Waypoint":
            return made.click(float(members["Location"]["X"]), float(members["Location"]["Y"]))
        if where in (("DR_Lib_Stagecoach", 1, 0), ("DR_Lib_Stagecoach", 2, 0)) and entity == made.body and made.step_ >= 4:
            made.chosen(int(_node(value)))
            return True
    except Exception as ex:  # noqa: BLE001 - this is the path of the player's input, and nobody above it catches
        log.warning("[COACH MAP] a click that says nothing: %s: %s", type(ex).__name__, ex)
    return False


def _node(value: dict) -> int:
    """The stop that the button names: the exit's own member."""
    node = (value.get("Value") or {})["DestStageCoachNode"]
    return node["Id"] if isinstance(node, dict) else node
