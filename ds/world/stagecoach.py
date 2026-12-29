"""The stagecoach: 5 dollars to an outpost you have been to, by day and by night (24 December 2026).

  ALTA_STAGECOACH=1         on (needs ALTA_OUTPOSTS=1 and ALTA_TRADE=1). Off without it. NOT SEEN in the game.

A driver stands at every outpost but the fishing trader's. F opens a page of the shop's window (ALTA_WINDOW_PAGES, ALTA_SHOP_WINDOW=buy)
with the outposts one has found, the nearest first; a right click pays and one is there. Without the window F says the list, and
/coach <number or name> does the same.

READ (reader DR_Lib_Stagecoach, DR_Stagecoach, DR_Outpost, DR_Stagecoach_Vehicle):
  - the order: already there -> the fare (5, currency Cash_Personal) -> not enough: nothing happens -> paid: the ride
  - nobody gets on from a horse's back; who is 5 m away from the driver has left him
  - only a discovered outpost is a destination, and the fishing trader's has no coach
  - the coach does 1275 units a second
  - free with the trait FreeLocalStagecoachTravel of a land claim near one of the two outposts. Only with ALTA_RANCH_MORE=bonus (ranch_more.py), else always 5.
  - no rule for the night: the driver stands there and the coach runs
OURS: not in a fight and not with a log on the shoulder; there is no ride to watch: one is there at once and the clock moves on by the ride's time, reckoned along
the straight line, since the road is not known; where the driver and the arriving stand (STANDS); that he looks like a
shopkeeper, the only form of his kind the game was SEEN to take.

Money: it is taken just before the jump and given back when the jump is refused, when the game never went there, and, through the
saved game, when the game or the server ended in between."""
from __future__ import annotations

import logging
import math
import os
from dataclasses import replace

from .trade import Refused
from .. import switches

log = logging.getLogger("ds.coach")

COST = 5.0                                               # READ: DR_Lib_Stagecoach, variable DefaultCost
SPEED = 1275.0                                           # READ: DR_Stagecoach_Vehicle, units a second
LEAVES = 500.0                                           # READ: DR_Stagecoach, so far from the driver the choosing is over
SHOW, HIDE = 12_000.0, 15_000.0                          # as townsfolk.py
RETRY, AWAY = 5.0, 1800.0                                # as townsfolk.py: no room now; the driver was killed
LIFT = 15.0                                              # as commands.OVER_THE_MAP
THERE = 2_000.0                                          # the game reports itself so near: it went there
FIGHT = 10_000.0                                         # OURS: who is after the player within 100 m
AFTER_HIM = ("warn", "threat", "strike", "hold", "chase", "stalk")        # predators.Fight.phase

# Beside the coach, from the outpost's middle: the driver (x, y, his yaw) and who arrives (x, y). MEASURED offline from the game's own picture
# of what is built (emulator_out/swarm9/worker5/coach_spots.py): the data's spot for the driver is ON the coach in five of the seven,
# there a driver of ours would stand inside the wagon. He stands 0.9 m or more from everything built, the arriving 2 m.
STANDS = {
    "Outpost_Armor": ((-148, 512, 180), (-373, 512)),
    "Outpost_Food": ((7, 599, 135), (-193, 799)),
    "Outpost_General": ((129, -1075, -170), (-146, -1125)),
    "Outpost_Horse": ((-221, 1769, 90), (-221, 1969)),
    "Outpost_Prospector": ((1125, 900, 0), (1425, 900)),
    "Outpost_Weapons": ((522, -467, 5), (797, -442)),
    "Outpost_Woodworking": ((70, 1150, 180), (-230, 1150)),
}


def _yes(name: str) -> bool:
    return switches.on(name)


def wanted() -> bool:
    return _yes("ALTA_STAGECOACH")


def of(world) -> "Coaches | None":
    return getattr(world, "coaches", None) if wanted() else None


def is_driver(world, number) -> bool:
    """He has a shopkeeper's body and is none. HOOK: shops.Shops.keeper, jobs.Jobs._is_giver."""
    coaches = getattr(world, "coaches", None)
    return coaches is not None and any(d.number == number for d in coaches.drivers.values())


class Driver:
    def __init__(self, place, at: tuple, yaw: float, arrive: tuple) -> None:
        self.place, self.at, self.yaw, self.arrive = place, at, yaw, arrive
        self.number: int | None = None
        self.not_before = 0.0


class Coaches:
    """A manager of life.Life."""

    def __init__(self, server, ground=None) -> None:
        self.server, self.world, self.ground = server, server.world, ground
        self.drivers: dict[str, Driver] = {}             # outpost key -> its driver
        self.ride: dict | None = None                    # paid, and the game has not said yet that it is there
        self.said = False
        self.map = None                                  # coach_map.CoachMap while the map is open at a driver (ALTA_COACH_MAP)
        self.use(self.world.outposts)

    def use(self, outposts) -> None:
        """The outposts of this join."""
        old, self.outposts, self.drivers = self.drivers, outposts, {}
        for place in outposts.outposts():
            stop = (outposts.kinds.get(place.kind) or {}).get("stands", {}).get("stagecoach")
            if place.kind not in STANDS or not stop:
                continue
            (x, y, yaw), (ax, ay) = STANDS[place.kind]
            at, turn = self._spot(place, x, y, stop["at"][2], yaw)
            arrive, _ = self._spot(place, ax, ay, stop["at"][2], 0.0)
            new, before = Driver(place, at, turn, arrive), old.pop(place.key, None)
            if before is not None and before.at == at:
                new.number, new.not_before = before.number, before.not_before
            elif before is not None:
                self._hide(before)
            self.drivers[place.key] = new
        for driver in old.values():
            self._hide(driver)

    def _spot(self, place, x: float, y: float, z: float, yaw: float) -> tuple:
        from .townsfolk import _turned
        at, turn = _turned(place, x, y, z, yaw)
        if place.source != "read":                       # no outpost of the game's stands there: on the bare ground
            low = self.ground(at[0], at[1]) if self.ground is not None else None
            at = (at[0], at[1], place.at[2] if low is None else low)
        return at, turn

    # -- the driver --
    def step(self, clock: float, x: float, y: float) -> None:
        self._arrival()
        from . import world_events
        for d in self.drivers.values():
            if d.number is not None:
                thing = self.world.things.get(d.number)
                if thing is None or (thing.health is not None and thing.health <= 0):
                    d.number, d.not_before = None, clock + AWAY      # combat.py takes a dead one away
            far = math.dist(d.at[:2], (x, y))
            if world_events.shut(self.world, d.place.key):   # attacked or lost (outpost_defence.py): as the shopkeepers
                self._hide(d)
                continue
            if d.number is not None and far > HIDE:
                self._hide(d)
            elif d.number is None and far <= SHOW and clock >= d.not_before:
                self._show(d, clock)

    def _show(self, d: Driver, clock: float) -> None:
        from . import people, prompts, spawns
        try:
            spawn, = spawns.parse_spawns(people.find("vendor_outpost", spawns.RECIPES) + "+")
            d.number = self.world.add_thing(replace(spawn, location=d.at, yaw=d.yaw)).number
        except Exception as ex:  # noqa: BLE001 - no room in the message, a missing data file: it is tried again
            d.not_before = clock + RETRY
            if not self.said:
                self.said = True
                log.warning("[COACH] no driver at %s: %s: %s", d.place.name, type(ex).__name__, ex)
            return
        prompts.show(self.world, d.number, "coach")
        log.info("[COACH] the driver (entity %d) is at %s", d.number, d.place.name)

    def _hide(self, d: Driver) -> None:
        number, d.number = d.number, None
        if number is not None and number in self.world.things:
            self.world.remove_thing(number)

    def near(self) -> Driver | None:
        """The driver the player stands at, or None."""
        if self.world.player is None:
            return None
        here = self.world.player.position
        rows = [(math.dist(here, d.at), d.place.key) for d in self.drivers.values() if d.number is not None]
        far, key = min(rows, default=(math.inf, None))
        return self.drivers[key] if far <= LEAVES else None

    # -- where to --
    def destinations(self, start) -> list[Driver]:
        """READ, DR_Outpost: the discovered ones with a coach. The nearest first."""
        found = set(self.outposts.found["outpost"])
        return sorted((d for d in self.drivers.values() if d.place.key in found and d.place.key != start.key),
                      key=lambda d: (math.dist(d.place.at[:2], start.at[:2]), d.place.key))

    def fare(self, start, to) -> float:
        from . import ranch_more                         # ALTA_RANCH_MORE=bonus: 0 with the trait of a ranch near one of the two
        return ranch_more.fare(self.world, start, to, COST)

    def not_you(self) -> str | None:
        """Why this player cannot get on."""
        s = self.server
        if s.trade is None:
            return "buying is switched off (ALTA_TRADE=1)"
        s.trade.awake()                                  # raises when dead or bleeding
        if self.world.health.current <= 0:
            return "you are down, get up first"
        if self.ride is not None:
            return "you are on your way already"
        if getattr(getattr(s, "riding", None), "state", "off") != "off":
            return "get off your horse first"            # READ: DR_LocationManager.FastTravelOnHorseError
        from . import lawless
        if lawless.active():
            return "the coach takes nobody who is lawless"       # READ: DR_Stagecoach.LawlessCannotRide
        if getattr(getattr(s, "timber", None), "hand", None) is not None:
            return "put the log down first"
        if self._hunted():
            return "not while you are in a fight"
        return None

    def _hunted(self) -> bool:
        here = self.world.player.position
        bandits = getattr(getattr(self.server, "combat", None), "bandits", None)
        for mind in getattr(bandits, "minds", {}).values():
            if mind.alert and math.dist(mind.thing.place, here) <= FIGHT:
                return True
        for thing in self.world.things.values():
            mind = getattr(getattr(thing.entity, "animal", None), "mind", None)
            if getattr(mind, "phase", None) in AFTER_HIM and not (thing.health is not None and thing.health <= 0) \
                    and math.dist(thing.place, here) <= FIGHT:
                return True
        return False

    # -- the ride --
    def travel(self, key: str) -> str:
        """Pays and goes. Raises Refused, and then nothing has changed."""
        driver = self.near()
        if driver is None:
            raise Refused("there is no coach driver next to you")
        if (why := self.not_you()):
            raise Refused(why)
        to = self.drivers.get(key)
        if to is None:
            raise Refused("no coach goes there")
        if key == driver.place.key:
            raise Refused("you are already there")
        if key not in self.outposts.found["outpost"]:
            raise Refused("you have not been there yet")
        tracker = getattr(self.server, "body_tracker", None)
        if tracker is not None and not tracker.place_known():
            raise Refused("stand up first and try again")
        shops, cost = self.server.trade.shops, self.fare(driver.place, to.place)
        at = (to.arrive[0], to.arrive[1], to.arrive[2] + LIFT)
        if cost > 0:
            shops._pay(cost, "cash")
        try:
            gone = self.world.move_player(at)
        except Exception as ex:  # noqa: BLE001 - the money comes back first
            log.warning("[COACH] the jump failed: %s: %s", type(ex).__name__, ex)
            gone = False
        if not gone:
            if cost > 0:
                shops._earn(cost, "cash")
            raise Refused("the coach cannot leave now, try again")
        far = math.dist(driver.place.at[:2], to.place.at[:2])
        self.ride = {"fare": cost, "at": [round(v, 1) for v in at], "name": to.place.name, "seconds": far / SPEED}
        log.info("[COACH] from %s to %s, %.0f m, %.0f dollars", driver.place.name, to.place.name, far / 100.0, cost)
        self._close()
        return f"The coach takes you to {to.place.name}" + (f" for {cost:.0f} dollars." if cost else ", free of charge.")

    def _close(self) -> None:
        from . import shop_window
        window = shop_window.current(self.server.trade)
        if isinstance(window.page, CoachPage):
            window.hide()

    def _arrival(self) -> None:
        """Did the game go there? Then the ride is over and its time has gone by; else the fare comes back."""
        ride, tracker = self.ride, getattr(self.server, "body_tracker", None)
        if ride is None or self.world.player is None or getattr(tracker, "jumping", None) is not None:
            return
        # After a jump that was given up the world still has the player over there; what the game itself reports says where they are.
        here = getattr(tracker, "camera", None) or (None if ride.get("back") and not self.world.reports else self.world.player.position)
        if here is None or tuple(here) == (0.0, 0.0, 0.0):
            return
        self.ride = None
        if math.dist(here[:2], ride["at"][:2]) > THERE:
            if ride["fare"] > 0:
                self.server.trade.shops._earn(ride["fare"], "cash")
            log.warning("[COACH] the game did not go to %s: the fare is given back", ride["name"])
            self.server.trade.say("The coach did not get there: you have your money back.")
        else:
            self.world.day_shift = getattr(self.world, "day_shift", 0.0) + ride["seconds"]
            jobs = getattr(self.server, "jobs", None)
            if jobs is not None:
                jobs.day_moved()                         # as daynight.move_to
            log.info("[COACH] arrived at %s, the ride took %.0f s of the day", ride["name"], ride["seconds"])
            self.server.trade.say(f"The coach has arrived at {ride['name']}.")
        progress = getattr(self.server, "progression", None)
        if progress is not None:
            progress.save()

    # -- the saved game: only a ride that was paid and not over --
    def dump(self) -> dict:
        return {"ride": dict(self.ride) if self.ride else None}

    def load(self, saved) -> None:
        ride = saved.get("ride") if isinstance(saved, dict) else None
        self.ride = None
        if isinstance(ride, dict):
            at, fare, seconds = [float(v) for v in ride["at"]], float(ride["fare"]), float(ride["seconds"])
            if len(at) == 3 and all(map(math.isfinite, (*at, fare, seconds))) and 0 <= fare <= COST and 0 <= seconds < 3600:
                self.ride = {"fare": fare, "at": at, "name": str(ride.get("name", ""))[:80], "seconds": seconds, "back": True}

    # -- what the player reads --
    def listing(self) -> str:
        driver = self.near()
        if driver is None:
            here = self.world.player.position
            known = [d for d in self.drivers.values() if d.place.key in self.outposts.found["outpost"]]
            if not known:
                return "Coaches stand at the outposts. You have not been to one yet: /outpost tells the way."
            d = min(known, key=lambda d: math.dist(d.at[:2], here[:2]))
            return f"There is no coach here. The nearest you know: {self.outposts.where(d.place, *here[:2])}."
        rows = self.destinations(driver.place)
        if not rows:
            return "The coach goes only to outposts you have been to, and you know no other yet."
        return "The coach goes to:\n" + "\n".join(f"{n}. {_row(driver, d)}, {self.fare(driver.place, d.place):.0f} dollars"
                                                    for n, d in enumerate(rows, 1)) + "\n/coach 1 takes you to the first."

    def command(self, rest: str) -> str:
        word = rest.strip().lower()
        if not word or word == "list":
            return self.listing()
        driver = self.near()
        if driver is None:
            raise Refused("there is no coach driver next to you, /coach tells where one is")
        rows = self.destinations(driver.place)
        if word.isdigit():
            if not 1 <= int(word) <= len(rows):
                raise Refused(f"the list has {len(rows)} places, /coach shows them")
            return self.travel(rows[int(word) - 1].place.key)
        fits = [d for d in self.drivers.values() if word in d.place.name.lower()]
        fits = [d for d in fits if d.place.name.lower() == word] or fits
        known = [d for d in fits if d in rows] or fits
        if len(known) != 1:
            raise Refused(f"{'several places are' if known else 'no coach stop is'} called that, /coach shows the list")
        return self.travel(known[0].place.key)


def _row(driver: Driver, to: Driver, letters: int = 80) -> str:
    from .outposts import far
    way = f", {far(driver.place.at, to.place.at)}"
    return to.place.name[:letters - len(way)].rstrip() + way


# --- the page ----------------------------------------------------------------------------------------------------------
class CoachPage:
    """A shop_pages.Page: made late, so that this file does not need the window."""
    hint = "Right click: pay and go there"               # over the rows

    def __init__(self, window, driver: Driver, coaches: Coaches, trade=None) -> None:
        self.window, self.trade, self.number = window, trade or window.trade, driver.number
        self.driver, self.coaches = driver, coaches

    def title(self) -> str:
        return "Stagecoach"

    def lines(self) -> list:
        from .shop_pages import LETTERS, Line
        coaches, start = self.coaches, self.driver.place
        rows = coaches.destinations(start)
        from . import ranch_more                         # ALTA_RANCH_MORE=travel: your ranch, your tent; none without it
        mine = ranch_more.coach_rows(self)
        if not rows:
            return [*mine, Line("It goes to outposts you have been to"), Line("You know no other one yet")]
        return mine + [Line(_row(self.driver, d, LETTERS), coaches.fare(start, d.place), "cash",
                     act=lambda key=d.place.key: coaches.travel(key)) for d in rows]

    def fixed(self) -> list:
        return []


def press(trade) -> bool:
    """F was pressed. -> True: it was for a driver. HOOK: trade.Trade._keys."""
    coaches = of(trade.world)
    if coaches is None:
        return False
    from .shops import REACH
    number = trade.in_front([d.number for d in coaches.drivers.values() if d.number is not None], REACH)
    if number is None:
        return False
    keeper = trade.shops.near()
    here = trade.world.player.position
    if keeper is not None and math.dist(trade.world.things[keeper].place, here) < math.dist(trade.world.things[number].place, here):
        return False
    why = coaches.not_you()
    if why:
        raise Refused(why)
    from . import coach_map, shop_pages, shop_window
    driver = next(d for d in coaches.drivers.values() if d.number == number)
    if coach_map.show(coaches, driver):                  # ALTA_COACH_MAP: the game's map in place of the page. Off: False
        return True
    if shop_window.clean():                              # no list that holds nothing but the reason: it is said, and no window opens
        from . import ranch_more
        page = CoachPage(None, driver, coaches, trade)
        if not coaches.destinations(driver.place) and not ranch_more.coach_rows(page):
            raise Refused("you know no other outpost yet, find one first")
    if shop_pages.enabled():
        window = shop_window.current(trade)
        if window.show_page(CoachPage(window, driver, coaches)):
            return True
    trade.say(coaches.listing())
    return True


def join(server) -> Coaches | None:
    """HOOK: progression.from_env, after the outposts. A kept world keeps its drivers."""
    world = server.world
    if not wanted():
        return None
    if getattr(world, "outposts", None) is None or getattr(server, "trade", None) is None or world.life is None:
        log.warning("[COACH] no stagecoach: it needs ALTA_OUTPOSTS=1 and ALTA_TRADE=1")
        return None
    from . import coach_map
    coach_map.joined(world)                              # ALTA_COACH_MAP: what the join before left open
    before = getattr(world, "coaches", None)
    if before is not None and before in world.life.managers:
        before.server = server
        before.use(world.outposts)
        return before
    from .terrain import land
    ground = land()
    made = world.coaches = Coaches(server, ground.at if ground is not None else None)
    world.life.managers.append(made)
    log.info("[COACH] %d coach stops", len(made.drivers))
    return made
