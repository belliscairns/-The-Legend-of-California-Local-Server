"""What the world's events have in common (24 December 2026). Nothing runs without the switch of an event; NOT SEEN in the game yet.

  ALTA_ANCIENT_TREES=1       ancient_trees.py     by night ancient trees stand in one place, and hunters round them
  ALTA_LONE_ANCIENT=1        ancient_trees.py     one ancient tree by the way, on any day           not `exclusive`
  ALTA_OUTPOST_DEFENCE=1     outpost_defence.py   bandits attack an outpost the player has found
  ALTA_EVENTS=wagon          wagon_train.py       bandits attack a wagon train in the wild
  ALTA_EVENTS=strongbox,caches   lawless_events.py    the Outlaw Strongbox, the Contraband Caches            not `exclusive`: beside the others
  ALTA_POSSE=1               posse.py             a posse and its named leader, in the place of a camp       not `exclusive`
  ALTA_ANIMAL_SCENES=...     animal_scenes.py    beasts at a carcass, birds at bones, the trappers' catch         not `exclusive`
  ALTA_INVASION=1            invasion.py          the Sangre Elite hold a stronghold                         not `exclusive`

One manager of life.Life (four times a second) looks after all of them:
  one at a time       while one is announced or runs the other one waits, and no bandit camp of encounters.py is made (Camps.quiet_until, next_try)
  when                each has its own time until the next, counted in seconds of play and saved; none in the first SETTLES seconds after a join,
                      while the player lies there, or over a camp that stands
  told by             a short banner (hud_status.py, SEEN), the game's own sound for it, and a mark on the map (map_places.py's form of an
                      outpost's mark, SEEN: script 1656 with an icon and a title). READ DR_WorldEventManager: the original has a line of its own
                      (script 659) and a mark of its own (3721); neither was ever sent, so neither is used
  leaving the game    the world's things of a kept world live on; what an event does then says the event (`joined`)
  saved               with the world (progress_save.world_register, part "world_events"): seconds left, never a time of the clock

/event tells how it stands; /event ancient, /event defence start one now; /event stop ends it.

READ (reader/out/DR_WorldEventManager.txt, DR_WorldEvent.txt): the pauses, the warning of 900 s, that night events are told at 17:00, that only
one of a group is there at a time. OURS: that the two groups wait for each other too.

THE NUMBERS. Things 9720 to 9739: the marks. Announced: 18600 to 18609 the marks' titles, 18610 to 18699 the banners' words."""
from __future__ import annotations

import logging
import math
import random
from collections import deque

log = logging.getLogger("ds.events.world")

PART = "world_events"
SETTLES = 60.0                                           # OURS: seconds of play after a join before anything begins
MARK_IDS = tuple(range(9720, 9740))
TITLE_FIRST, TITLE_LAST = 18600, 18609
WORDS_FIRST, WORDS_LAST = 18610, 18699
TOLD = "AAE_UI_Alert_WorldEvent_Start"                   # READ: the sound of the original's own line
_titles: dict[str, int] = {}


# --- what an event is ---------------------------------------------------------------------------------------------
class Event:
    """One kind of event. `phase` "" while there is none; every other word means that it is announced, runs or ends."""
    name = word = ""                                     # in the save and in the log; what /event calls it
    pause = 7_200.0, 14_400.0                            # seconds of play between two
    exclusive = True                                     # nothing else of that sort goes on beside it, and no camp comes

    def __init__(self, hub: "WorldEvents") -> None:
        self.hub, self.world, self.rng = hub, hub.world, hub.rng
        self.phase = ""
        self.wait = self.rng.uniform(*self.pause)

    def missing(self) -> str:
        """"" or what it needs and does not have in this join."""
        return ""

    def joined(self) -> None:
        """A new join of the same world: what belonged to the join before is gone."""

    def step(self, dt: float, x: float, y: float) -> None:
        raise NotImplementedError

    def start(self, x: float, y: float) -> str:
        """/event: begin now. -> a sentence; ValueError says why not."""
        raise NotImplementedError

    def stop(self) -> None:
        """Take everything of it out of the world, now. It must not raise and may be called at any time."""

    def says(self) -> str:
        return ""

    def dump(self) -> dict:
        return {"wait": round(max(0.0, self.wait), 1)}

    def load(self, saved: dict) -> None:
        self.wait = min(max(0.0, float(saved.get("wait", self.wait))), self.pause[1])


# --- the marks on the map -----------------------------------------------------------------------------------------
class Marks:
    """The events' marks. `wanted` says what should be there; the thing itself is made by map_places.py's own hands."""

    def __init__(self, world) -> None:
        self.world, self.wanted, self.shown = world, {}, {}      # name -> (place, icon, title); name -> (number, the same)
        self._free = deque(MARK_IDS)
        self.fault = ""

    def joined(self) -> None:
        self.shown.clear()                               # they went with the connection
        self.fault = ""

    def _map(self):
        from .map_places import MapPlaces
        life = getattr(self.world, "life", None)
        made = next((m for m in getattr(life, "managers", ()) if isinstance(m, MapPlaces)), None)
        return made if made is not None and "places" in made.on and made.here() else None

    def step(self) -> None:
        for name, (number, what) in list(self.shown.items()):
            if self.wanted.get(name) != what:
                self.world.producer.remove_entity(number)
                del self.shown[name]
        for name, what in self.wanted.items():
            if name not in self.shown and not self.fault:
                made = self._map()
                if made is not None:
                    try:
                        self._make(made, name, what)
                    except Exception as ex:  # noqa: BLE001 - the event goes on without its mark
                        self.fault = f"{type(ex).__name__}: {ex}"
                        log.warning("[EVENT] no mark on the map in this join: %s", self.fault)
                return                                   # one in a look: its scripts take room in a message

    def _make(self, made, name: str, what: tuple) -> None:
        from . import map_cards, map_places as M
        place, icon, title = what
        if title not in _titles:
            if TITLE_FIRST + len(_titles) > TITLE_LAST:
                raise ValueError("all numbers for titles are used")
            _titles[title] = TITLE_FIRST + len(_titles)
        texts = {_titles[title]: title}
        script, values = map_cards.card("event", _titles[title], int(icon))       # ALTA_MAP_CARDS. Off: an outpost's
        number = next((n for n in self._free if n not in self.world.producer.entities), None)
        if number is None:
            return                                       # all are still leaving: with a later look
        made._announce(texts)
        if made._put(lambda: made._thing(number, script, lambda: made._drawn(script, values, M.LAYER_MARKS), texts, place),
                     M.FIRST_BITS, "an event's mark"):
            self._free.remove(number)
            self._free.append(number)                    # the last in the row: used again as late as can be
            self.shown[name] = number, what
            log.info("[EVENT] mark %d on the map: %s", number, title)


# --- both of them ----------------------------------------------------------------------------------------------------
class WorldEvents:
    """A manager of life.Life, one for each world."""

    def __init__(self, server, kinds, rng=None) -> None:
        self.server, self.world, self.rng = server, server.world, rng or random.Random()
        self.marks = Marks(self.world)
        self.events: list[Event] = [kind(self) for kind in kinds]
        self._clock: float | None = None
        self._played = 0.0                               # seconds of this join
        self._told: set = set()

    def joined(self, server) -> None:
        self.server, self._clock, self._played = server, None, 0.0
        self.marks.joined()
        for event in self.events:
            event.joined()
            why = event.missing()
            if why:
                log.warning("[EVENT] no %s in this join: %s", event.name, why)

    # -- what the events ask --
    def ready(self) -> bool:
        """May something begin now?"""
        health = self.world.health
        return (self._played >= SETTLES and health.current > 0 and not getattr(health, "down", False)
                and not any(event.phase and event.exclusive for event in self.events))

    def settled(self, seconds: float) -> bool:
        """The player has been in for so long: loading is over."""
        return self._played >= seconds

    def camps(self) -> list:
        from .encounters import Camps
        life = getattr(self.world, "life", None)
        return [m for m in getattr(life, "managers", ()) if isinstance(m, Camps)]

    def clear_of_camps(self, x: float, y: float, far: float) -> bool:
        return all(math.dist(camp.middle[:2], (x, y)) > far for camps in self.camps() for camp in camps.stand)

    def standing(self) -> bool:
        """The player is up and well enough to count for something."""
        health = self.world.health
        return self.world.player is not None and health.current > 0 and not getattr(health, "down", False)

    def tell(self, text: str, loud: bool = False) -> bool:
        """A banner. Its number is one of this file's own, so the pool of hud_status.py stays for the others."""
        from . import hud_status, sound
        plain = hud_status.plain(text)
        numbers = hud_status._numbers
        if plain not in numbers:
            number = next((n for n in range(WORDS_FIRST, WORDS_LAST + 1) if n not in numbers.values()), None)
            if number is not None:
                numbers[plain] = number
        log.info("[EVENT] told: %s", plain)
        if loud:
            sound.play(self.world, TOLD)
        hud = hud_status._now
        if hud is not None and hud.say(plain):
            return True
        chat = getattr(getattr(self.server, "panels", None), "chat", None)
        if chat is not None:
            chat.lines.append(text)
        return False

    # -- four times a second --
    def step(self, clock: float, x: float, y: float) -> None:
        dt = 0.0 if self._clock is None else min(1.0, max(0.0, clock - self._clock))
        self._clock = clock
        if self.world.player is None or not self.world.reports:
            return
        self._played += dt
        for event in self.events:
            if event.missing():
                continue
            try:
                event.step(dt, x, y)
            except Exception as ex:  # noqa: BLE001 - this one ends, the game and the other one go on
                if repr(ex) not in self._told:
                    self._told.add(repr(ex))
                    log.exception("[EVENT] %s ends, a step failed", event.name)
                event.stop()
        if any(event.phase and event.exclusive for event in self.events):
            for camps in self.camps():
                camps.quiet_until = max(camps.quiet_until, clock + 5.0)
                camps.next_try = max(camps.next_try, clock + 5.0)     # a bounty's camp does not wait for the quiet
        self.marks.step()

    # -- the command --
    def answer(self, rest: str) -> str:
        word = rest.strip().lower()
        if word in ("", "status"):
            return " ".join(event.says() for event in self.events)
        if word in ("stop", "off"):
            going = [event for event in self.events if event.phase]
            for event in going:
                event.stop()
            self.marks.step()
            return f"{going[0].name.capitalize()}: ended." if going else "There is no event now."
        event = next((e for e in self.events if word == e.word or word in e.name.split()), None)
        if event is None:
            raise ValueError("say /event, /event stop, or " + " or ".join(f"/event {e.word}" for e in self.events))
        if event.missing():
            raise ValueError(event.missing())
        other = next((e for e in self.events if e.phase and (e is event or e.exclusive and event.exclusive)), None)
        if other is not None:
            raise ValueError(f"there is one already: {other.says()} /event stop ends it")
        return event.start(*self.world.player.position[:2])

    # -- saving --
    def dump(self) -> dict:
        return {event.word: event.dump() for event in self.events}

    def load(self, saved) -> None:
        for event in self.events:
            if isinstance(saved, dict) and isinstance(saved.get(event.word), dict):
                try:
                    event.load(saved[event.word])
                except (TypeError, ValueError, KeyError, IndexError) as ex:
                    log.warning("[EVENT] %s begins anew, its save is not readable: %s: %s", event.name, type(ex).__name__, ex)
                    event.stop()


def of(world) -> WorldEvents | None:
    return getattr(world, "world_events", None)


def shut(world, key: str) -> bool:
    """For townsfolk.py and whoever does business at an outpost: it is under attack or was lost, nobody serves there."""
    made = of(world)
    return made is not None and any(event.shut(key) for event in made.events if hasattr(event, "shut"))


def answer(server, rest: str) -> str:
    """/event"""
    made = of(server.world)
    if made is None:
        raise ValueError("the world's events are off (ALTA_ANCIENT_TREES=1, ALTA_OUTPOST_DEFENCE=1, ALTA_EVENTS=1, ALTA_POSSE=1, ALTA_INVASION=1)")
    return made.answer(rest)


def joined(server) -> WorldEvents | None:
    """For ds/server.py, once for each join, before map_places. None without a switch, and then nothing was touched."""
    from . import ancient_trees, animal_scenes, invasion, lawless_events, outpost_defence, posse, progress_save, wagon_train
    world = server.world
    kinds = [kind for on, kind in ((ancient_trees.wanted(), ancient_trees.AncientTrees),
                                   (ancient_trees.lone_wanted(), ancient_trees.LoneTrees),
                                   (outpost_defence.wanted(), outpost_defence.OutpostDefence),
                                   (wagon_train.wanted(), wagon_train.WagonTrain),
                                   (posse.wanted(), posse.Posse),
                                   ("strongbox" in lawless_events.words(), lawless_events.Strongbox),
                                   ("caches" in lawless_events.words(), lawless_events.Caches),
                                   (invasion.wanted(), invasion.Invasion), *animal_scenes.kinds()) if on]
    if not kinds:
        return None
    life, made = getattr(world, "life", None), of(world)
    if life is None:
        log.warning("[EVENT] nothing lives in this world (ALTA_OUTPOSTS=1 or ALTA_WILDLIFE=1): no events")
        return None
    if made is not None and made in life.managers:       # a kept world: the same events, another join
        made.joined(server)
    else:
        made = world.world_events = WorldEvents(server, kinds)
        life.managers.append(made)
        progress_save.keep(progress_save.world_register(server), PART, made.dump, made.load)
        made.joined(server)
    log.info("[EVENT] on: %s", "; ".join(event.says() for event in made.events))
    return made
