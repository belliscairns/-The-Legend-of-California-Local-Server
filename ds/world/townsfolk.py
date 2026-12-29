"""The people of the settlements: they are in the game while the player is near, and only then (23 December 2026).

  ALTA_TOWNSFOLK=1     on (needs ALTA_OUTPOSTS=1, which knows where the settlements are). Off without it. NOT SEEN in the game.

Why it is needed: a message has room for some 20 to 30 things, so the people of 38 outposts cannot all be in the world at once.
Four times a second (life.Life) this looks which settlement the player is near, puts its people there, and takes them out again
when the player has left. Who is dead stays away for a while.

What is the game's own (READ, data/people.json "posts" and data/settlements.json, from the game's lists of what stands in each
settlement): the shopkeeper of each kind of outpost and his spot, the horses' places at the stables, the sniper and guard posts
of the towns and forts, and the places of their chests. An outpost has one shopkeeper there and no other people.
READ too (23 December): WHO lives in a stronghold follows from the danger of its area: 1 Outlanders with bows, 2 Desperados with
pistol or breech rifle, 3 the Syndicate and 4 the Legion Sangre with pistol, carbine or shotgun (STUI_DataPicker_POI_AISpawn); snipers
stand at the sniper posts only from danger 4 (STUI_DataPicker_Tiered_Sniper). HOW MANY follows from its size (LIVE, below), and a dead
one comes back after about 1800 seconds.
What is OURS: how many are in the game at once (a message has no room for 50), the distances, which of the game's spots are taken.

The real places of world 622 were read from the running game on 23 December (run respond-20261223-233153: 416 places, all 38
outposts). They belong to that world's number only. For another number poi_peek.py must be run again; until then only the shopkeepers of the server's own outposts come, on bare ground: no building of the game stands there."""
from __future__ import annotations

import json
import logging
import math
import os
import random
from dataclasses import replace
from pathlib import Path

from . import game_numbers, habitat
from .. import switches

log = logging.getLogger("ds.townsfolk")

FILE = Path(__file__).resolve().parents[2] / "data" / "settlements.json"
SHOW, HIDE = 12_000.0, 15_000.0                          # units from the spot itself: he comes, he goes
GUARDS, HORSES = 8, 3                                    # of one settlement in the game at once, the nearest
LIVE = {"large": 50, "medium": 25, "small": 12, "micro": 3}                       # READ: DCR_POI_LRG/MED/SML_Bandit, DCR_POIM_*
VISITORS = {"large": 20, "medium": 20, "small": 6, "micro": 3}                   # READ: the _Visitor ones. With ALTA_HIDEOUTS place_men.py counts
AWAY = 1800.0                                            # READ 1750 to 1850: seconds until somebody new stands where one was killed
REFILL, LEFT, NEAR_AGAIN = (60.0, 120.0), 10_500.0, 7_500.0      # READ (ALTA_GAME_NUMBERS=place_refill): seconds; units past its radius
# READ emulator_out/swarm6/chests/creation.txt lines 33 to 38, OverridePoIFullRespawnTime: the small Primitive camps have their own seconds.
# The six Discovery places there (1800 to 14400 s) are no settlements of ours. The other rows name none: then DR_NavGraph action 173 says 60 to 120.
REFILL_OWN = dict.fromkeys(("PrimitiveCaveCamp", "PrimitiveFishingCamp", "PrimitiveMiningCamp", "PrimitiveTrainingCamp", "PrimitiveTrapperCamp"),
                           (20.0, 40.0))
RETRY = 5.0                                              # seconds until one for whom there was no room is tried again
_data: dict | None = None


def wanted() -> bool:
    return switches.on("ALTA_TOWNSFOLK")


def layouts() -> dict:
    global _data
    if _data is None:
        try:
            _data = json.loads(FILE.read_text(encoding="utf-8"))["places"]
        except (OSError, ValueError, KeyError) as ex:
            log.warning("[TOWN] no %s (%s): only shopkeepers", FILE.name, type(ex).__name__)
            _data = {}
    return _data


class Post:
    """One spot and who belongs there."""

    def __init__(self, what: str, key: str, at: tuple, yaw: float) -> None:
        self.what, self.key, self.at, self.yaw = what, key, at, yaw
        self.number: int | None = None
        self.not_before = 0.0
        self.gone = 0                                    # how many who stood here were sold or killed


def _turned(place, x: float, y: float, z: float, yaw: float) -> tuple:
    c, s = math.cos(math.radians(place.yaw)), math.sin(math.radians(place.yaw))
    return ((place.at[0] + x * c - y * s, place.at[1] + x * s + y * c, place.at[2] + z),
            (place.yaw + yaw + 180.0) % 360.0 - 180.0)


def posts_of(place, ground=None) -> list[Post]:
    """Everybody who belongs to this outpost or town, each time as new posts."""
    from . import posts_kept                             # ALTA_POSTS_KEPT: worked out beforehand
    known = posts_kept.of(place)
    return _worked_out(place, ground) if known is None else [Post(*row) for row in known]


def _worked_out(place, ground=None) -> list[Post]:
    from . import people
    from .encounters import MEN
    out, own = [], place.source != "read"

    def add(what, key, at, yaw):
        if own:                                          # no building stands there: on the ground
            z = ground(at[0], at[1]) if ground is not None else None
            at = (at[0], at[1], place.at[2] if z is None else z)
        out.append(Post(what, key, at, yaw))
    if place.what == "outpost":
        for key, at, yaw in people.shopkeepers({place.kind: [[*place.at, place.yaw]]}):
            add("keeper", key, at, yaw)
    row = layouts().get(place.kind) or {}
    from . import horse_window
    spots = row.get("horses", ())                        # READ: DR_HorseSpawner state 6: a mule at stables, and at a store of tier 1 only
    if horse_window.on() and place.kind == "Outpost_General" and (place.tier or 1) > 1:
        spots = ()
    for n, spot in enumerate(spots, 1):                  # OURS: the stables' mule has the last spot, the one outside the stalls
        mule = horse_window.on() and n == len(spots)
        add("horse", "mule" if mule else "horse", *_turned(place, *spot))
    if place.what != "outpost" and not own:
        from . import outlanders                         # ALTA_OUTLANDER_PLACES: their own places are theirs; else place.tier
        tier = min(max(outlanders.tier(place) or 1, 1), max(MEN))
        # The heights are the game's own (MEASURED in run 233856: the player stands on a shop's floor at the height its list gives the
        # shopkeeper). The server's land is of no use here: the game shapes the land anew round a stronghold.
        spots = [spot for what in ("posts", "nodes", "patrol") for spot in row.get(what, ())]
        rows = [_turned(place, *spot) for spot in spots]
        from . import hideouts, place_men                # ALTA_HIDEOUTS: as many men as the game has there
        size, high = row.get("size", "micro"), list(row.get("snipers", ())) if tier >= 4 else []
        most = (VISITORS if tier == 1 else LIVE)[size]
        if hideouts.wanted():
            seen = place_men.snipers(place, size, len(high))
            high = [high[n * len(high) // seen] for n in range(seen)]           # OURS: spread over the game's own list of their spots
            most = hideouts.many(place, size) - seen
        for n, (at, yaw) in enumerate(rows[:most]):
            add("guard", MEN[tier][n % len(MEN[tier])], _outside(at, out, row), yaw)
        for spot in high:
            add("guard", "bandit_sniper_t4", *_turned(place, *spot))
        for n, (at, yaw) in enumerate(hideouts.more(place, row, [post.at for post in out if post.what == "guard"]), len(rows)):
            add("guard", MEN[tier][n % len(MEN[tier])], at, yaw)
    return out


def _outside(at: tuple, others, row: dict) -> tuple:
    """ALTA_BANDITS_FIGHT: a guard whose spot is in a house stands before it instead, where he can walk; else his spot."""
    from . import bandit_fight, settlement_ground
    if not bandit_fight.enabled():
        return at
    ground = settlement_ground.ground()
    if not hasattr(ground, "way_out"):
        return at
    high = 600.0 if row.get("size", "micro") == "micro" else 250.0      # OURS: from the upper floor of a small house he comes down as well
    taken = [post.at for post in others]
    from . import guards_down                            # ALTA_GUARDS_DOWN: from the floors above as well. Nothing without it
    return ground.way_out(at, taken, high=high) or guards_down.spot(ground, at, taken) or at


class Townsfolk:
    """A manager of life.Life."""

    def __init__(self, world, outposts, ground=None) -> None:
        self.world, self.outposts, self.ground = world, outposts, ground
        self.posts: dict[str, list[Post]] = {}           # place key -> its posts, made when the player first comes near
        self.said: set = set()
        self.refills: dict[str, list] = {}               # place key -> [seconds left until all are back, the clock then, has he left]

    def step(self, clock: float, x: float, y: float) -> None:
        from . import hideouts
        self._forget_the_gone(clock)
        if game_numbers.on("place_refill"):
            self._refill(clock, x, y)
        for place in self.outposts.places:
            far = math.dist(place.at[:2], (x, y))
            if far > HIDE + place.reach + 5_000.0:
                for post in self.posts.get(place.key, ()):
                    self._hide(post)
                continue
            if place.key not in self.posts:
                self.posts[place.key] = posts_of(place, self.ground)
                hideouts.note(self, place.key, clock)
            self._look(place, clock, x, y)

    def _refill(self, clock: float, x: float, y: float) -> None:
        """READ DR_NavGraph states 52 to 57, actions 168 and 173: a place with dead men is full again 60 to 120 s (five camps: 20 to 40 s) after the one who fought
        there went farther than its radius + 105 m. Nearer the seconds stand still; once gone he counts as there again from 75 m."""
        from . import town_chests
        for place in self.outposts.places:
            radius = town_chests.RADIUS.get((layouts().get(place.kind) or {}).get("size"))
            dead = [p for p in self.posts.get(place.key, ()) if p.what == "guard" and p.number is None and p.gone and p.not_before > clock]
            if radius is None or not dead:
                self.refills.pop(place.key, None)
                continue
            row = self.refills.setdefault(place.key, [random.uniform(*REFILL_OWN.get(place.kind, REFILL)), clock, False])
            row[2] = math.dist(place.at[:2], (x, y)) > radius + (NEAR_AGAIN if row[2] else LEFT)
            if row[2]:
                row[0] -= max(0.0, clock - row[1])
            row[1] = clock
            if row[0] <= 0.0:
                for post in dead:
                    post.not_before = clock
                del self.refills[place.key]
                log.info("[TOWN] %s is full again: %d came back", place.name, len(dead))

    def _day(self) -> int:
        from . import horses
        return int((habitat.now(self.world) + habitat.FIRST) // horses.load_rules()["day_seconds"])

    def _away(self, post: Post) -> bool:
        """By night the shopkeepers and the horses for sale are gone (READ: DR_WorldVendor state 4, DR_HorseSpawner state 6)."""
        return post.what in ("keeper", "horse") and post.key != "mule" and habitat.sky(habitat.now(self.world)).night

    def _look(self, place, clock: float, x: float, y: float) -> None:
        from . import hideouts, world_events
        shut = world_events.shut(self.world, place.key)  # ALTA_OUTPOST_DEFENCE: under attack or lost, nobody serves there
        for what, most in (("keeper", 2), ("horse", HORSES), ("guard", GUARDS)):
            rows = sorted((p for p in self.posts[place.key] if p.what == what),
                          key=lambda p: (p.key != "mule", math.dist(p.at[:2], (x, y))))     # the one mule is always there
            shown = [p for p in rows if p.number is not None]
            for p in list(shown):
                if math.dist(p.at[:2], (x, y)) > HIDE or self._away(p) or shut and what != "guard":
                    self._hide(p)
                    shown.remove(p)
            if what == "guard":
                from . import guards_near                # ALTA_GUARDS_NEAR: more of them where there is room
                most = guards_near.most(self.world, most, len(shown))
            for p in rows:
                if len(shown) >= most or self._away(p) or shut and what != "guard":
                    break
                if p.number is None and clock >= p.not_before and math.dist(p.at[:2], (x, y)) <= SHOW and not hideouts.waits(p, x, y):
                    if not self._show(p, place, clock):
                        break
                    shown.append(p)

    def _show(self, post: Post, place, clock: float) -> bool:
        from . import people, spawns
        try:
            key = post.key if post.what == "horse" else people.find(post.key, spawns.RECIPES)
            spawn, = spawns.parse_spawns(key + "+")
            offer = None
            if post.what == "horse":
                from . import horse_window
                if horse_window.on():                    # the same horse all day, until it is sold
                    offer = horse_window.roll(post.key, (self._day(), place.key, post.at, post.gone))
            thing = self.world.add_thing(replace(spawn, location=post.at, yaw=post.yaw, offer=offer))
        except Exception as ex:  # noqa: BLE001 - no room in the message, a missing data file: it is tried again
            post.not_before = clock + RETRY
            if place.key not in self.said:
                self.said.add(place.key)
                log.warning("[TOWN] not everybody of %s can be there: %s: %s", place.name, type(ex).__name__, ex)
            return False
        animal = getattr(thing.entity, "animal", None)
        if animal is not None:                           # tied up: it does not walk through the stable's walls
            animal.roam, animal.heights = False, lambda _x, _y, z=post.at[2]: z
            animal._settle(post.at, post.yaw, thing.entity.appear_frame)
        post.number = thing.number
        log.info("[TOWN] %s (entity %d) is at %s", post.key, thing.number, place.name)
        return True

    def _hide(self, post: Post) -> None:
        number, post.number = post.number, None
        if number is not None:
            self.world.remove_thing(number)

    def _forget_the_gone(self, clock: float) -> None:
        from . import hideouts
        for post in (p for rows in self.posts.values() for p in rows if p.number is not None):
            thing = self.world.things.get(post.number)
            if thing is None or (thing.health is not None and thing.health <= 0):
                post.number, post.not_before, post.gone = None, clock + hideouts.seconds(AWAY), post.gone + 1    # combat.py takes a dead one away
                hideouts.killed(self, post, clock)


def join(world, outposts) -> Townsfolk | None:
    """Called by outposts.from_env at every join. A kept world keeps its people: only where the places come from is set again."""
    if not wanted():
        return None
    before = getattr(world, "townsfolk", None)
    if before is not None and before in world.life.managers:
        if [p.key for p in before.outposts.places] == [p.key for p in outposts.places]:
            before.outposts = outposts
            return before
        for rows in before.posts.values():
            for post in rows:
                before._hide(post)
        world.life.managers.remove(before)
    from .terrain import land
    ground = land()
    made = world.townsfolk = Townsfolk(world, outposts, ground.at if ground is not None else None)
    world.life.managers.append(made)
    log.info("[TOWN] people come to %d settlements when the player is near (%s)", len(outposts.places),
             "read from the game" if outposts.source == "read" else "the server's own outposts: no buildings there")
    return made
