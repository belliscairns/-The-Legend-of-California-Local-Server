"""Outpost defence: bandits attack an outpost that the player has found (ALTA_OUTPOST_DEFENCE=1, off without it).
NOT SEEN in the game yet: offline only (tests/test_outpost_defence.py). It needs ALTA_OUTPOSTS=1 and ALTA_BANDITS_FIGHT=1.

READ (reader/out: DR_WorldEvent_OutpostDefense, DR_WorldEvent, DR_WorldEventManager, STUI_* of the outposts; data/outposts.json "defence_middle"):
  * every 30 to 75 minutes of play, never in an area of danger 1; told 900 s before. Fishing docks and stables have no middle: they are left alone
  * held for 300 s it is won. Within 2000 units of the middle the standing are counted: more bandits than players and it is being taken (a tenth in
    a second, times .15 when they are one more, .4 two, 1 three or more), more players and it recovers by a fifth in a second, equal: nothing
  * a wave every 35 to 40 s, about 60 m out and away from the players, while there is room for it; nobody within 100 m for 60 s: lost
  * won: the bandits run, and are gone after some seconds; a letter with one roll of LootTable_Event_Reward_OutpostDefense_<kind> at the area's
    tier for whoever hit one of them, 60 s later. Lost: nobody is there for an hour
OURS:
  * 3 or 4 men in a wave and 6 or 8 at once; the game has 6 to 8 and 18 to 20, for more players and with more room in a message
  * because one player stands against them, it is taken SLOWLY times as fast
  * shopkeepers and horses are hidden while it lasts; in the game they stay but do not trade
  * leaving the game in the middle calls it off: neither won nor lost
  * currency_cash_dollars is paid as the table's count; ALTA_GAME_NUMBERS=tier_money: more in a higher danger (WIKI)
The ground: the game levels the land round an outpost, so data/outpost_ground.json (made by emulator_out/swarm9/worker6/make_outpost_ground.py) is laid
over the server's own land for as long as the fight lasts; else they would walk through houses and shoot into hills that are not there."""
from __future__ import annotations

import base64
import json
import logging
import math
import os
import zlib
from dataclasses import replace
from pathlib import Path

from . import game_numbers
from .world_events import Event
from .. import switches

log = logging.getLogger("ds.events.defence")

SWITCH = "ALTA_OUTPOST_DEFENCE"
GROUND_FILE = Path(__file__).resolve().parents[2] / "data" / "outpost_ground.json"
WARNING, HOLD = 900.0, 300.0                             # READ
CIRCLE, NEAR, ALONE = 2_000.0, 10_000.0, 60.0            # READ
TAKES = {1: 0.15, 2: 0.4, 3: 1.0}                        # READ, of a tenth in a second
SLOWLY = 0.4                                             # OURS
WAVE = 35.0, 40.0                                        # READ
MEN_IN = {1: 3, 2: 3, 3: 4, 4: 4}                        # OURS; danger 1 is for wagon_train.py alone
AT_ONCE = {1: 6, 2: 6, 3: 8, 4: 8}                       # OURS
COMES_FROM, FROM_HIM = (5_000.0, 6_500.0), 4_000.0       # READ about 60 m; OURS
TELLS = 5.0                                              # READ: so often they hear where the player is
STUCK = 45.0                                             # OURS: who has not arrived by then has found no way
RUNS = 8.0                                               # READ 5 to 10 s
PAYS = 60.0                                              # READ
SHUT = 3_600.0                                           # READ
REACH = 300_000.0                                        # OURS: 3 km, so that the warning is long enough to get there
FROM_START = 30_000.0                                    # OURS
FROM_CAMP = 12_000.0                                     # OURS
SPARE = 4_000                                            # OURS: bits of every message kept free of animals, besides encounters.CAMP_BITS
REWARD = "LootTable_Event_Reward_OutpostDefense_"
REWARDS = {"Outpost_Armor": "Clothing", "Outpost_Food": "Food", "Outpost_General": "General", "Outpost_Weapons": "Gun",
           "Outpost_Prospector": "Mining", "Outpost_Woodworking": "Wood"}
CASH = "currency_cash_dollars"
ICON = 5938                                              # the round icon of the gun shop, as the outposts' marks have it
SOON, BEGINS = "Bandits will attack an outpost soon: open your map", "The attack begins: hold the outpost for five minutes"
TAKING, MINUTE = "They are taking the outpost: get back to its middle", "One more minute: hold the outpost"
WON, THANKS = "The outpost is saved", "The outpost is saved: a reward comes by mail"
LOST, CLOSED = "The outpost is lost: nobody trades there for an hour", "This outpost was lost to bandits: nobody trades here now"


def wanted() -> bool:
    return switches.on(SWITCH)


# --- the ground ------------------------------------------------------------------------------------------------------
_grounds: dict | None = None


def grounds() -> dict:
    """{kind: (cols, rows, height, land, built)}; {} when the file is not there."""
    global _grounds
    if _grounds is None:
        try:
            rows = json.loads(GROUND_FILE.read_text(encoding="utf-8"))["kinds"]
            out = lambda text: zlib.decompress(base64.b64decode(text))
            _grounds = {name: (r["cols"], r["rows"], float(r["height"]), out(r["land"]), out(r["built"])) for name, r in rows.items()}
        except (OSError, ValueError, KeyError, zlib.error) as ex:
            log.warning("[DEFENCE] the ground of the outposts is not known: %s: %s", type(ex).__name__, ex)
            _grounds = {}
    return _grounds


class Ground:
    """The land with one outpost in it: what bandit_fight.py and combat.py ask of settlement_ground.Ground."""

    def __init__(self, land, place) -> None:
        self._land, self.place = land, place
        self.cols, self.rows, self.high, self.own, self.built = grounds()[place.kind]
        self._c, self._s = math.cos(math.radians(place.yaw)), math.sin(math.radians(place.yaw))

    def __getattr__(self, name):
        return getattr(self._land, name)

    def _cell(self, x: float, y: float) -> tuple[float, float]:
        dx, dy = x - self.place.at[0], y - self.place.at[1]
        return (dx * self._c + dy * self._s) / 100.0 + self.cols / 2, (dy * self._c - dx * self._s) / 100.0 + self.rows / 2

    def _share(self, x: float, y: float) -> float:
        u, v = self._cell(x, y)
        u, v = u - 0.5, v - 0.5
        i, j = math.floor(u), math.floor(v)
        if not (0 <= i < self.cols - 1 and 0 <= j < self.rows - 1):
            return 0.0
        u, v, k, n, a = u - i, v - j, j * self.cols + i, self.cols, self.own
        return ((a[k] * (1 - u) + a[k + 1] * u) * (1 - v) + (a[k + n] * (1 - u) + a[k + n + 1] * u) * v) / 255.0

    def house(self, x: float, y: float) -> bool:
        i, j = (math.floor(v) for v in self._cell(x, y))
        return 0 <= i < self.cols and 0 <= j < self.rows and bool(self.built[j * self.cols + i])

    def at(self, x: float, y: float) -> float | None:
        return self._over(self._land.at(x, y), x, y)

    def coarse(self, x: float, y: float) -> float | None:
        """at() with the 8 m map under the pad, whatever the land knows (terrain.Terrain.coarse)."""
        return self._over(getattr(self._land, "coarse", self._land.at)(x, y), x, y)

    def _over(self, z: float | None, x: float, y: float) -> float | None:
        share = self._share(x, y)
        return z if z is None or not share else z + (self.place.at[2] + self.high - z) * share

    def __call__(self, x: float, y: float) -> float:
        return self.at(x, y) or 0.0

    def bullet(self, x: float, y: float) -> float | None:
        if self._share(x, y):
            return self.at(x, y)
        return self._land.bullet(x, y) if hasattr(self._land, "bullet") else self._land.at(x, y)

    def usable(self, x: float, y: float) -> bool:
        if self.house(x, y):
            return False
        if self._share(x, y) < 0.02:
            return self._land.usable(x, y)
        flat = lambda x, y: self.coarse(x, y) or 0.0     # where one may stand is the same with ALTA_FINE_GROUND (terrain.py)   # noqa: E731
        z = flat(x, y)                                   # 45 on a metre: settlement_ground.STEP
        return z >= 0.0 and all(abs(flat(x + dx, y + dy) - z) <= 45.0 for dx, dy in ((100, 0), (-100, 0), (0, 100), (0, -100)))

    def distance(self, x: float, y: float) -> float:
        return 0.0 if self.usable(x, y) else math.inf


# --- the event ----------------------------------------------------------------------------------------------------------
class Man:
    def __init__(self, number: int, hunts: bool, home: tuple) -> None:
        self.number, self.hunts, self.home = number, hunts, home
        self.late = 0.0                                  # seconds that he is on his way
        self.sent = False


class OutpostDefence(Event):
    name, word = "outpost defence", "defence"
    pause = 1_800.0, 4_500.0                             # READ
    words = {"soon": SOON, "begins": BEGINS, "taking": TAKING, "minute": MINUTE, "won": WON, "thanks": THANKS, "lost": LOST}
    title = "Under attack"
    letter = "Thanks for the help!", "You drove the bandits away from our outpost."

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self.place = None                                # outposts.Place
        self.middle: tuple = (0.0, 0.0, 0.0)
        self.left = 0.0                                  # seconds of the warning, of the fight, of their flight
        self.men: list[Man] = []
        self.taken = self.alone = 0.0
        self.trend = 0.0, 0                              # for world_plaque.py: how fast it is taken, a second; how many stand there
        self.next_wave = self.next_word = 0.0
        self.waves = self.came = 0
        self.helped = False                              # the player has hit one of them
        self.lost: dict[str, float] = {}                 # place key -> seconds until somebody is there again
        self.owed: dict | None = None                    # {"left", "reward", "name"}: a letter on its way
        self._warned: set = set()
        self._at_shut: str | None = None
        self._ground: Ground | None = None
        self._laid: list = []                            # (object, attribute, what was there, what we put there)
        self._heard_on = None
        self._spare = self._untold = False

    combat = property(lambda self: getattr(self.hub.server, "combat", None))
    bandits = property(lambda self: getattr(self.combat, "bandits", None))

    def missing(self) -> str:
        if self._outposts() is None:
            return "outpost defence needs ALTA_OUTPOSTS=1"
        if getattr(self.bandits, "land", None) is None or not hasattr(self.bandits, "_home_now"):
            return "outpost defence needs ALTA_BANDITS_FIGHT=1"
        return "" if grounds() else "outpost defence needs data/outpost_ground.json"

    def _outposts(self):
        from . import outposts
        return outposts.of(self.world)

    def shut(self, key: str) -> bool:
        return key in self.lost or self.phase in ("on", "won") and self.place is not None and self.place.key == key

    def joined(self) -> None:
        self._at_shut = None
        combat = self.combat
        if combat is not None and combat is not self._heard_on:
            combat.on_alarm(self._heard)
            self._heard_on = combat
        if self.phase in ("on", "won"):
            log.info("[DEFENCE] the player left in the middle of it: called off")
            self.stop()
        elif self.phase == "soon":
            self.left = max(self.left, 120.0)            # time to load and to look at the map
            self._untold = True

    def _heard(self, kind: str, place, number) -> None:
        if kind == "hit" and any(man.number == number for man in self.men):
            self.helped = True

    # -- four times a second --
    def step(self, dt: float, x: float, y: float) -> None:
        self._pay(dt)
        for key in list(self.lost):
            self.lost[key] -= dt
            if self.lost[key] <= 0:
                del self.lost[key]
        self._at_a_shut_one(x, y)
        if not self.phase:
            self.wait -= dt
            if self.wait <= 0 and self.hub.ready():
                place = self._choose(x, y)
                if place is None:
                    self.wait = 300.0
                else:
                    self._announce(place, WARNING)
            return
        self.left -= dt
        if self.phase == "soon":
            if self._untold and self.hub.settled(30.0):
                self._untold = False
                self.hub.tell(self.words["soon"], loud=True)
            if self.left <= 0:
                self._begin()
        elif self.phase == "on":
            self._fight(dt, x, y)
        elif self.left <= 0:
            self._over()
        else:
            self._send(run=True)

    # -- which one --
    def middle_of(self, place) -> tuple | None:
        """READ: the point that is held. None: this kind has none."""
        from .townsfolk import _turned
        row = ((self._outposts().kinds.get(place.kind) or {}).get("stands") or {}).get("defence_middle")
        return _turned(place, *row["at"])[0] if row and place.kind in grounds() else None

    def _can_be(self, place) -> bool:
        return (place.source == "read" and place.key not in self.lost and self.middle_of(place) is not None
                and self.hub.clear_of_camps(*place.at[:2], FROM_CAMP))

    def _choose(self, x: float, y: float):
        found = self._outposts().found["outpost"]
        start = self.world.start_place()
        rows = [p for p in self._outposts().outposts() if p.key in found and (p.tier or 1) > 1 and self._can_be(p)
                and math.dist(p.at[:2], (x, y)) <= REACH and math.dist(p.at[:2], start[:2]) >= FROM_START]
        return self.rng.choice(rows) if rows else None

    def _announce(self, place, seconds: float, now: bool = True) -> None:
        """`now` False: a save is being read, nobody can see or hear it yet; it is told when he is in."""
        self.place, self.middle, self.phase, self.left = place, self.middle_of(place), "soon", seconds
        self.hub.marks.wanted[self.word] = place.at, ICON, self.title
        self._untold = not now
        if now:
            self.hub.tell(self.words["soon"], loud=True)
        log.info("[DEFENCE] %s (%s, danger %d) will be attacked in %.0f s", place.name, place.kind, place.tier, seconds)

    # -- the fight --
    tier = property(lambda self: min(max(self.place.tier or 1, 2), 4))

    def _begin(self) -> None:
        self.phase, self.left = "on", HOLD
        self.taken = self.alone = self.next_wave = self.next_word = 0.0
        self.waves = self.came = 0
        self.helped, self.men, self._warned = False, [], set()
        self.trend = 0.0, 0
        self._lay()
        self.hub.tell(self.words["begins"], loud=True)
        log.info("[DEFENCE] the attack on %s begins", self.place.name)

    def _lay(self) -> None:
        """The outpost's own ground, for them and for every shot; and room in the messages."""
        bandits, combat = self.bandits, self.combat
        self._ground = Ground(bandits.land, self.place)
        self._laid = [(bandits, "land", bandits.land, self._ground)]
        if combat.ground is not None:
            self._laid.append((combat, "ground", combat.ground, self._ground.bullet))
        for thing, word, _, new in self._laid:
            setattr(thing, word, new)
        self.world.life.interest.spare_bits += SPARE
        self._spare = True

    def _lift(self) -> None:
        for thing, word, old, new in self._laid:
            if getattr(thing, word) == new:              # somebody else's is left alone
                setattr(thing, word, old)
        self._laid, self._ground = [], None
        if self._spare and self.world.life is not None:
            self.world.life.interest.spare_bits -= SPARE
        self._spare = False

    def _alive(self) -> list[Man]:
        things, dead = self.world.things, self.combat.dead
        self.men = [man for man in self.men if man.number in things and man.number not in dead]
        return self.men

    def _fight(self, dt: float, x: float, y: float) -> None:
        men, far = self._alive(), math.dist((x, y), self.middle[:2])
        self.alone = self.alone + dt if far > NEAR else 0.0
        inside = sum(math.dist(self.world.things[man.number].place[:2], self.middle[:2]) <= CIRCLE for man in men)
        more = inside - (1 if far <= CIRCLE and self.hub.standing() else 0)
        self.trend = 0.1 * TAKES[min(more, 3)] * SLOWLY if more > 0 else -0.2 if more < 0 else 0.0, inside
        if more > 0:
            self.taken += dt * 0.1 * TAKES[min(inside if game_numbers.on("defence_taking") else more, 3)] * SLOWLY
        elif more < 0:
            self.taken = max(0.0, self.taken - dt * 0.2)
        if self.taken >= 0.3:
            self._word(self.words["taking"], "taking")
        elif self.taken <= 0.05:
            self._warned.discard("taking")               # it recovered: he is told again when it begins anew
        if self.taken >= 1.0 or self.alone >= ALONE:
            return self._lose("taken" if self.taken >= 1.0 else "nobody defended it")
        if self.left <= 0:
            return self._win()
        if self.left <= 60.0:
            self._word(self.words["minute"], "minute")
        self.next_wave -= dt
        if self.next_wave <= 0 and far <= NEAR and self.left > 20.0:
            self._wave(x, y)
        self._late(dt, x, y)
        self._send()
        self.next_word -= dt
        if self.next_word <= 0:
            self.next_word = TELLS
            self._tell_them(far)

    def _word(self, text: str, once: str) -> None:
        if once not in self._warned:
            self._warned.add(once)
            self.hub.tell(text)

    def _wave(self, x: float, y: float) -> None:
        count = MEN_IN[self.tier]
        if len(self.men) + count > AT_ONCE[self.tier]:
            self.next_wave = 2.0                         # as soon as there is room
            return
        self.next_wave = self.rng.uniform(*WAVE)
        spots = self._spots(count, x, y)
        made = sum(self._man(spot, n) for n, spot in enumerate(spots))
        if not made:
            self.next_wave = 10.0
            return
        self.waves += 1
        self.came += made
        log.info("[DEFENCE] wave %d: %d men, %d alive, %.0f s left, taken %.0f%%", self.waves, made, len(self.men), self.left, 100 * self.taken)

    def _spots(self, count: int, x: float, y: float) -> list[tuple]:
        """Beside each other, on one side of the outpost from which there is a way, and not next to the player."""
        ground, (mx, my) = self._ground, self.middle[:2]
        for _ in range(30):
            a, out = self.rng.uniform(0.0, math.tau), []
            for n in range(count * 3):
                if len(out) == count:
                    break
                b, r = a + self.rng.uniform(-0.25, 0.25), self.rng.uniform(*COMES_FROM)
                p = mx + r * math.cos(b), my + r * math.sin(b)
                if (math.dist(p, (x, y)) >= FROM_HIM and ground.usable(*p) and all(math.dist(p, q) > 200.0 for q in out)
                        and all(math.dist(p, t.place[:2]) > 200.0 for t in self.world.things.values())):
                    out.append(p)
            way = [(mx + r * math.cos(a), my + r * math.sin(a)) for r in range(2_000, 6_001, 250)]
            if len(out) == count and sum(ground.usable(*p) for p in way) >= 0.8 * len(way):
                return [(*p, ground(*p)) for p in out]
        return []

    def _man(self, spot: tuple, n: int) -> bool:
        from . import people, spawns
        from .encounters import MEN
        key = people.find(self.rng.choice(MEN[self.tier]), spawns.RECIPES)
        spawn, = spawns.parse_spawns(key + "+")
        yaw = math.degrees(math.atan2(self.middle[1] - spot[1], self.middle[0] - spot[0]))
        try:
            number = self.world.add_thing(replace(spawn, location=spot, yaw=yaw)).number
        except ValueError as ex:
            if "no room" not in str(ex):
                raise
            log.info("[DEFENCE] no room in a message for one more")
            return False
        self.men.append(Man(number, n % 2 == 0, self._post()))
        return True

    def _post(self) -> tuple:
        """Where he goes: free ground near the middle, so that he stands in the circle."""
        mx, my = self.middle[:2]
        for _ in range(40):
            a, r = self.rng.uniform(0.0, math.tau), self.rng.uniform(300.0, 950.0)
            p = mx + r * math.cos(a), my + r * math.sin(a)
            if self._ground.usable(*p):
                return p
        return mx, my

    def _send(self, run: bool = False) -> None:
        """Whoever is new goes to the outpost; `run`: all of them away from it."""
        for man in self._alive():
            mind = self.bandits.minds.get(man.number)
            if mind is None or man.sent:
                continue                                 # bandit_fight.py has not counted him yet
            if run:
                x, y, _ = self.world.things[man.number].place
                a = math.atan2(y - self.middle[1], x - self.middle[0])
                man.home = x + 6_000.0 * math.cos(a), y + 6_000.0 * math.sin(a)
            mind.home = man.home
            self._goes(mind, "home")
            man.sent = True

    def _goes(self, mind, phase: str, there=None) -> None:
        """He sets off: bandit_fight.py's own running, home or to where the player is said to be."""
        now = self.world.clock
        if not mind.alert:
            mind.there = there or self.middle
            self.bandits.rouse(mind, "was sent")
        mind.phase, mind.until, mind.noticed = phase, 0.0, 0.0
        mind.goal_since = mind.close_since = mind.steers = None
        if there is not None:
            mind.there, mind.seen_at = there, now

    def _tell_them(self, far: float) -> None:
        """READ: they hear where the players are. Every second one goes there, the others hold the middle."""
        if not self.hub.standing():
            return
        feet = self.combat.feet()
        for man in self.men:
            mind = self.bandits.minds.get(man.number)
            if mind is None or not man.sent or mind.phase in ("fight", "search", "look"):
                continue
            mind.home = man.home                         # who found no way had given it up
            if man.hunts and far <= CIRCLE + 1_500.0:
                self._goes(mind, "search", feet)
            elif not mind.alert and math.dist(mind.thing.place[:2], man.home) > 1_100.0:
                self._goes(mind, "home")

    def _late(self, dt: float, x: float, y: float) -> None:
        """Who does not get there is taken away, out of the player's sight; the next wave has his place."""
        for man in list(self.men):
            place = self.world.things[man.number].place
            mind = self.bandits.minds.get(man.number)
            if math.dist(place[:2], self.middle[:2]) <= CIRCLE + 500.0 or mind is not None and mind.phase == "fight":
                man.late = 0.0
                continue
            man.late += dt
            if man.late > STUCK and math.dist(place[:2], (x, y)) > 3_000.0:
                log.info("[DEFENCE] entity %d finds no way to the outpost: gone", man.number)
                self.world.remove_thing(man.number)
                self.men.remove(man)

    # -- how it ends --
    def _win(self) -> None:
        log.info("[DEFENCE] %s is saved: %d waves, %d men, the player %s", self.place.name, self.waves, self.came,
                 "fought" if self.helped else "hit none of them")
        self.phase, self.left = "won", RUNS
        self.hub.marks.wanted.pop(self.word, None)
        if self.helped and self.owed is None:
            self.owed = {"left": PAYS, "reward": self._reward(), "name": self.place.name}
        self.hub.tell(self.words["thanks" if self.helped else "won"], loud=True)
        for man in self.men:
            man.sent = False

    def _lose(self, why: str) -> None:
        log.info("[DEFENCE] %s is lost: %s", self.place.name, why)
        self.lost[self.place.key] = SHUT
        self._at_shut = self.place.key                   # he has just been told
        self.hub.tell(self.words["lost"], loud=True)
        self._over()

    def _reward(self) -> dict:
        from . import loot
        items = loot.roll(REWARD + REWARDS.get(self.place.kind, "General"), self.rng, self.tier)
        cash = items.pop(CASH, 0)
        return {**({"money": {"cash": cash}} if cash else {}), "items": [[key, n] for key, n in items.items()]}

    def _pay(self, dt: float) -> None:
        owed = self.owed
        if owed is None:
            return
        owed["left"] -= dt
        if owed["left"] > 0:
            return
        self.owed = None                                 # first: the letter saves the character at once, and it must not be owed as well
        try:
            mail = getattr(self.hub.server, "mail", None)
            if mail is not None:
                mail.send(owed["name"], self.letter[0], owed["reward"], self.letter[1])
            else:
                self.hub.server.rewards.grant(owed["reward"], self.name)
        except Exception as ex:  # noqa: BLE001 - it is owed still
            log.warning("[DEFENCE] the reward could not be sent, again in a minute: %s: %s", type(ex).__name__, ex)
            owed["left"] = PAYS
            self.owed = owed

    def _over(self) -> None:
        self.stop()

    def stop(self) -> None:
        self.hub.marks.wanted.pop(self.word, None)
        dead = getattr(self.combat, "dead", ())
        for man in self.men:
            if man.number in self.world.things and man.number not in dead:      # the dead lie their minute, as everywhere
                self.world.remove_thing(man.number)
        self.men = []
        self._lift()
        self.phase, self.place, self.left = "", None, 0.0
        self.wait = self.rng.uniform(*self.pause)

    def _at_a_shut_one(self, x: float, y: float) -> None:
        if not self.lost:
            self._at_shut = None
            return
        near = next((p.key for p in self._outposts().outposts() if p.key in self.lost and math.dist(p.at[:2], (x, y)) < 3_500.0), None)
        if near is not None and near != self._at_shut:
            self.hub.tell(CLOSED)
        self._at_shut = near

    # -- the command --
    def start(self, x: float, y: float) -> str:
        """The nearest that can be attacked at all, found or not: /event is for a test."""
        rows = [p for p in self._outposts().outposts() if self._can_be(p)]
        if not rows:
            raise ValueError("there is no outpost that can be attacked, or a camp stands beside it")
        place = min(rows, key=lambda p: math.dist(p.at[:2], (x, y)))
        self._announce(place, 15.0)
        from .outposts import far, way
        return f"{place.name} will be attacked in 15 seconds: {far((x, y), place.at)} to the {way((x, y), place.at)}. Be within 100 m of it a minute later."

    def says(self) -> str:
        shut = f" {len(self.lost)} lost, shut for up to {max(self.lost.values()) / 60:.0f} minutes." if self.lost else ""
        if not self.phase:
            return f"Outpost defence: after {max(0.0, self.wait) / 60:.0f} more minutes of play.{shut}"
        if self.phase == "soon":
            return f"Outpost defence: {self.place.name} is attacked in {self.left:.0f} seconds.{shut}"
        if self.phase == "won":
            return f"Outpost defence: {self.place.name} is saved.{shut}"
        return (f"Outpost defence: hold {self.place.name} for {self.left:.0f} more seconds, {len(self.men)} bandits there, "
                f"{100 * self.taken:.0f}% taken.{shut}")

    # -- saving --
    def dump(self) -> dict:
        out = super().dump()
        if self.phase == "on":                           # leaving calls it off: a new pause, not the same fight again
            out["wait"] = self.pause[0]
        if self.phase == "soon":
            out["soon"] = [self.place.key, round(self.left, 1)]
        if self.lost:
            out["lost"] = {key: round(left, 1) for key, left in self.lost.items()}
        if self.owed is not None:
            out["owed"] = dict(self.owed)
        return out

    def load(self, saved: dict) -> None:
        super().load(saved)
        places = self._outposts()
        known = {p.key: p for p in places.outposts()} if places is not None else {}
        self.lost = {key: min(float(left), SHUT) for key, left in (saved.get("lost") or {}).items() if key in known}
        owed = saved.get("owed")
        if isinstance(owed, dict) and isinstance(owed.get("reward"), dict):
            self.owed = {"left": min(float(owed.get("left", PAYS)), PAYS), "reward": owed["reward"], "name": str(owed.get("name") or "The outpost")}
        key, left = saved.get("soon") or (None, 0.0)
        if key in known and not self.missing() and self._can_be(known[key]):
            self._announce(known[key], max(120.0, min(float(left), WARNING)), now=False)
