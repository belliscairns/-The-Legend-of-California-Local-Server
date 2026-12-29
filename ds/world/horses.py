"""An owned horse or mule: bought once, kept for good, shown when its owner is near.

Switch: ALTA_HORSES=1 (from_env returns None without it: nothing is sent and nothing changes).

READ (the game's own scripts, emulator_out/swarm4/game-side/reader/out):
  DR_HorseOwner (903)   v3 ActiveHorse is ONE entity and is saved: a player has one active horse.
                        State 7: the whistle takes 35/30 seconds, then the horse is summoned near the owner
                        (states 16 to 21, a place on walkable ground). State 44: not inside a mine.
  DR_Horse (118)        saved (state 96): Name, Stats, BondExperience, OwnerEntity, Summoned, WasFedToday,
                        RespawnTimer, TraitsPermanent, MaterialOverride. v85 IsMule. v68 RespawnTimerMax = 300.
                        Action 277: WasFedToday = false at the start of a day. BondExperienceMax = 2000 and the
                        level table (action 241): 0, 10, 20, 30, 40, 65, 80, 100 per cent of it.
                        Action 232: a death costs 20 bond points, never below the start of the level.
                        Slots (state 73): saddle, shoes, back; the back slot takes the bags (state 11).
  DR_Consumable_HorseFood (5706)  the owner's horse must be within 100 units, and it eats once a day (states 2 to 7).
  DR_Component_HorseBags (4126)   the bags are a grid container of NumSlots slots, worn in the back slot.
OURS (not in the files that were read; every such number sits in data/horses.json under "ours"):
  the price, the length of a day, the distances at which the animal is shown and put away, how fast it follows,
  how much health it has, how many slots the bags have until the recipe's NumSlots is read.

HORSE GEAR (23 December 2026). Sub-switch ALTA_HORSE_GEAR=1 (default off: the animal keeps the 6 bag slots it had,
nothing below happens). NOT SEEN IN THE GAME; nothing new is sent: it is rules, the record and chat lines.
ALTA_HORSE_GEAR=tack: saddle and shoes only; the animal keeps its 6 bag slots without bags and without bond level 6 (OURS).
  READ DR_Horse action 240 and 242: three slots, Saddle, Shoes, Back; a slot opens at bond level 2, 4, 6. The game
       has a bridle recipe, but the horse makes no slot for it: a bridle cannot be worn.
  READ DR_Component_HorseBags (4126): the bags worn in the back slot ARE the container, NumSlots slots (6, 9, 12, 18,
       36 by tier), and they cannot be taken off while they hold something ("BagNotEmpty").
  READ DR_Component_HorseEquipment (902): a worn piece loses 1 durability each time a chaser reaches 1; the chaser
       runs at speed scalar x the piece's DurabilityLossWhileMovingScalar (saddle 0.5, shoes 1.0); the speed scalar
       is .025 galloping, .01 cantering, 0 otherwise. A piece with LosesDurabilityWhenMountDamaged (the saddles)
       loses min(4, damage x 0.02) when the horse is hit. A broken piece gives nothing (DR_IEquipableDefault).
  READ the stats: saddles DamageReduction 20, 30, 50, 70; horseshoes HorseTrait_GallopSpeedMulti 0.1; the unique
       saddle 70, HorseTrait_BondExpMulti 0.2 and one good trait picked at random once and kept
       (DR_Component_GrantRandomHorseTrait; the 16 good traits are in data/equipment.json "horse_traits").
  INFERRED: that the horse's DamageReduction lowers a hit as the player's does (x (1 - min(100, sum) / 100)): the
       horse has the same DR_Component_Damageable, its own numbers were not read.
  OURS: a piece put on from the backpack starts whole: the backpack's give and take know an item by its name only, so
       the wear of one piece cannot follow it there. A whole piece taken off goes back into the backpack. One that has
       wear stays with the tack (`spare`, saved) and is put on again from there as worn as it was, so taking it off
       repairs nothing; a broken one is thrown away. (Until 25 December 2026 a scratched piece could not be taken off at
       all: one hit and no better saddle could ever be put on, and a broken one held its slot for good.)
  MISSING to see it in the game: the horse's slot entities (DR_Horse v70 SaddleSlot, v71 ShoesSlot, v36 BackSlot,
       each an entity with scripts 312 and 106), the gear items as entities (902, 4126) and the horse window
       (DCR_UI_HorseInventory); none was ever recorded from a real server, so their start values are UNKNOWN.

How the game is reached: only by Simulation.add_thing / move_thing / remove_thing (SEEN for a horse body), the
purse and chat lines. The owned animal is NOT a resident of wildlife, population, interest or life: it is added
here with add_thing and its number is known only to this module, so those managers, which take away only the
numbers they keep themselves, never touch it. Should it vanish from world.things anyway, step() puts it back.
"""
from __future__ import annotations

import json
import logging
import math
import os
import random
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import events, footing, game_numbers, horse_name, prompts
from .habitat import FIRST, minutes_left, now, sky
from .. import switches

log = logging.getLogger("ds.horses")

DATA = Path(__file__).resolve().parents[2] / "data" / "horses.json"
BOND_MAX = 2000.0                                        # READ: DR_Horse fixed BondExperienceMax
LEVEL_SHARES = (0.0, 0.1, 0.2, 0.3, 0.4, 0.65, 0.8, 1.0)   # READ: DR_Horse action 241
DEATH_BOND_LOSS = 20.0                                   # READ: DR_Horse action 232
RESPAWN_SECONDS = 300.0                                  # READ: DR_Horse v68 RespawnTimerMax
WHISTLE_SECONDS = 35.0 / 30.0                            # READ: DR_HorseOwner state 7
FEED_REACH = 200.0                                       # READ is a search radius of 100 (DR_Consumable_HorseFood state 2). OURS: 200, because
                                                         # here it is measured to the middle of the animal: SEEN run 121447, close
                                                         # against its flank 100 still said "not nearby"
GEAR_SLOTS = {"saddle": "Horse_Saddle", "shoes": "Horse_Shoes", "back": "Horse_Back"}   # READ: DR_Horse action 240
SLOT_LEVEL = {"saddle": 2, "shoes": 4, "back": 6}        # READ: DR_Horse action 242, BondRewards
WEAR_RATE = {"gallop": 0.025, "canter": 0.01}            # READ: DR_Component_HorseEquipment, the speed scalar
HIT_WEAR_SHARE, HIT_WEAR_MOST = 0.02, 4.0                # READ: the same script, when the mount is damaged

# READ: what a horse for sale can do, 1 to 5 horseshoes for each. C_HorseStats: so likely; C_HorseStatCostsScalar: so much of the
# bare price more; C_HorseStat_Speed and _Health: so many times the speed and the health. Agility and strength do nothing here yet.
STATS = ("speed", "agility", "strength", "health")
ODDS, COSTS = (50, 20, 15, 10, 5), (0.0, 0.5, 1.1, 1.8, 2.6)
SPEED, HEALTH = (1.0, 1.05, 1.1, 1.15, 1.2), (1.0, 1.5, 2.0, 2.5, 3.0)
BARE_HEALTH = 200.0                                      # READ: DR_Horse state 58, MaxHealth_Base (ALTA_GAME_NUMBERS=horse_health)
FOR_SALE = 3                                             # OURS: so many horses a stable has each day

_DEFAULTS = {                                            # OURS, used when data/horses.json is not there
    "price": {"mule": [50.0, "cash"], "horse": [100.0, "cash"]},      # READ: DR_Horse_Neutral; a horse: at least, see `sale`
    "health": {"mule": 100.0, "horse": 100.0},
    "bag_slots": 6,                                      # READ: NumSlots of the tier 1 bags; which bags it wears is ours
    "mount_reach": 300.0, "mount_seconds": 1.0, "dismount_seconds": 1.0,
    "speed": {"walk": 113.5, "trot": 400.0, "gallop": 900.0},
    "day_seconds": 3600.0, "show_within": 6000.0, "hide_beyond": 9000.0,
    "follow_speed": 400.0, "follow_stop": 300.0, "summon_side": 200.0, "bag_reach": 400.0,
    "food": {"horse_food_basic": 100.0}, "recipe": {"mule": "horse", "horse": "horse"},
}


def _on(value: str) -> bool:
    return switches.is_on(value)


def load_rules(path: Path | None = None) -> dict:
    rules = json.loads(json.dumps(_DEFAULTS))
    try:
        rules.update(json.loads(Path(path or DATA).read_text(encoding="utf-8")).get("ours", {}))
    except (OSError, ValueError):
        log.info("[HORSE] no data/horses.json: the built-in numbers (ours) are used")
    return rules


def quick_buy() -> bool:
    """Z at the keeper buys only where the game's own window (ALTA_HORSE_WINDOW: F at the animal) is off, or there would be no
    way to buy one. With it a horse is bought in the window alone, as in the game. /horse buy is a command for tests."""
    from . import horse_window
    return not horse_window.on()


def level_of(bond: float) -> int:
    """READ: the level is the last entry of the table that the experience has reached (1 to 8)."""
    return max(1, sum(1 for share in LEVEL_SHARES if bond >= share * BOND_MAX))


def _bag_row(row, worn=None) -> list:
    """[item, count], and behind them how worn it is when that was written down (box_wear.py). `worn`: that, out of the save's "bag_wear"."""
    from . import box_wear
    extras = box_wear.clean(row[2] if len(row) > 2 else worn)
    return [str(row[0]), float(row[1]), *([extras] if extras else [])]


@dataclass
class Animal:
    """The lasting record. The thing in the world comes and goes; this stays."""
    id: int
    kind: str                                # "mule" or "horse"
    name: str
    place: tuple
    yaw: float = 0.0
    health: float = 100.0
    max_health: float = 100.0
    bags: list = field(default_factory=list)   # [[item key, count], ...], one entry a slot
    bag_slots: int = 8
    bond: float = 0.0
    fed_day: int = -1                        # the day it last ate; READ: once a day
    dead_for: float = 0.0                    # seconds until it is back; 0: alive
    following: bool = False
    gear: dict = field(default_factory=dict)   # slot -> {"key", "now" (durability left, None: has none), "chaser"}
    stats: dict = field(default_factory=dict)  # of STATS -> 1 to 5; empty: a mule, or bought before there were any
    look: str = ""                           # its coat and its traits, names of data/horse_looks.json (ALTA_HORSE_WINDOW)
    traits: tuple = ()
    away: bool = False                       # put into the stables (ranch.py): owned, not in the world
    extra: dict = field(default_factory=dict)   # what horse_rules.py keeps of it (stars given, the trait of level 8)

    alive = property(lambda self: self.dead_for <= 0.0)

    def dump(self) -> dict:
        return {"id": self.id, "kind": self.kind, "name": self.name, "place": list(self.place), "yaw": self.yaw,
                "health": self.health, "max_health": self.max_health, "bags": [list(b[:2]) for b in self.bags],
                "bag_slots": self.bag_slots, "bond": self.bond, "fed_day": self.fed_day, "dead_for": self.dead_for,
                "following": self.following, "gear": {slot: dict(row) for slot, row in self.gear.items()},
                **({"stats": dict(self.stats)} if self.stats else {}), **({"look": self.look} if self.look else {}),
                **({"traits": list(self.traits)} if self.traits else {}), **({"away": True} if self.away else {}),
                **({"extra": dict(self.extra)} if self.extra else {}),
                # Beside the rows, not in them: a server from before box_wear.py reads only pairs and would lose the whole animal.
                **({"bag_wear": worn} if (worn := {str(n): dict(b[2]) for n, b in enumerate(self.bags) if len(b) > 2}) else {})}

    @classmethod
    def load(cls, d: dict) -> "Animal":
        return cls(int(d["id"]), str(d["kind"]), str(d["name"]), tuple(d["place"]), float(d.get("yaw", 0.0)),
                   float(d["health"]), float(d["max_health"]), [_bag_row(row, (d.get("bag_wear") or {}).get(str(n))) for n, row in enumerate(d.get("bags", []))],
                   int(d.get("bag_slots", 8)), float(d.get("bond", 0.0)), int(d.get("fed_day", -1)),
                   float(d.get("dead_for", 0.0)), bool(d.get("following", False)),
                   {str(slot): dict(row) for slot, row in (d.get("gear") or {}).items()
                    if slot in GEAR_SLOTS and isinstance(row, dict) and row.get("key")},
                   {k: min(5, max(1, int(v))) for k, v in (d.get("stats") or {}).items() if k in STATS},
                   str(d.get("look") or ""), tuple(str(t) for t in d.get("traits") or ()),
                   bool(d.get("away", False)), dict(d.get("extra") or {}))


class Stable:
    """Buying, keeping, showing, calling, feeding and the bags of the one animal a player owns.

    world       Simulation (player.position, clock, add_thing, move_thing, remove_thing, things)
    purse_of    function() -> purse.Purse (as trade.purse); may raise when there is none
    take_item   function(key, count) -> bool: takes exactly that from the backpack or takes nothing
    give_item   function(key, count) -> bool: puts exactly that into the backpack or puts nothing
    near_keeper function() -> bool: the stable keeper is in reach (None: not asked)
    make_spawn  function(kind, place, yaw) -> spawns.Spawn (None: the bare recipe of data "recipe")
    """

    def __init__(self, world, purse_of, *, take_item=None, give_item=None, near_keeper=None, make_spawn=None,
                 say=None, rules: dict | None = None, gear: bool | None = None, items: dict | None = None,
                 traits: dict | None = None, rng=None) -> None:
        self.world, self.purse_of = world, purse_of
        self.take_item, self.give_item, self.near_keeper = take_item, give_item, near_keeper
        self.make_spawn, self.say = make_spawn or self._bare_spawn, say or (lambda line: None)
        self.rules = rules or load_rules()
        self.animal: Animal | None = None
        self.kept_others: list = []              # the animals that are not the active one, as saved (horse_rules.py, "several")
        self.number: int | None = None           # its thing in the world, None while it is put away
        self.ridden = False                      # mounts.py sets it: a ridden animal is never put away or led
        self._next_id = 1
        self._whistle: float | None = None       # seconds left of the whistle
        self.tack_only = gear is None and switches.text("ALTA_HORSE_GEAR").strip().lower() == "tack"      # no bags of its own
        self.gear_on = self.tack_only or (_on(switches.text("ALTA_HORSE_GEAR")) if gear is None else bool(gear))
        self.spare: list[dict] = []              # worn-down pieces that were taken off: rows as in Animal.gear
        self._items, self._traits = items, traits         # data/equipment.json, read when first asked for
        self.rng = rng
        self.saddle_trait = ""                   # the unique saddle's random trait: picked once, saved
        self.rules.setdefault("slot_level", dict(SLOT_LEVEL))
        self.rules.setdefault("wear_rate", dict(WEAR_RATE))

    # --- places ----------------------------------------------------------------
    def _owner(self) -> tuple | None:
        body = getattr(self.world, "player", None)
        return tuple(body.position) if body is not None else None

    @staticmethod
    def _far(a, b) -> float:
        return math.hypot(a[0] - b[0], a[1] - b[1])

    def _bare_spawn(self, kind: str, place, yaw: float):
        from . import horse_window, spawns
        if horse_window.on() and self.animal is not None:        # with its coat, and a mule is a mule
            spawn, = spawns.parse_spawns(kind + "+")
            return replace(spawn, location=tuple(place), yaw=yaw,
                           offer=horse_window.Offer(kind, look=self.animal.look, owned=True))
        return spawns.Spawn(self.rules["recipe"].get(kind, "horse"), tuple(place), yaw=yaw)

    def _day(self) -> int:
        """The number of the day; it begins at sunrise."""
        return int((now(self.world) + FIRST) // self.rules["day_seconds"])

    def _night(self) -> bool:
        return sky(now(self.world)).night

    # --- buying ----------------------------------------------------------------
    def price(self, kind: str):
        """What "/horse buy <kind>" takes; of the horses, the cheapest of today."""
        if kind == "horse":
            return self.sale()[0][1], self.rules["price"]["horse"][1]
        return tuple(self.rules["price"][kind]) if kind in self.rules["price"] else None

    def sale(self) -> list:
        """[({stat: 1 to 5}, price)] of today's horses, the cheapest first. The same all day, also after joining again."""
        rng, out = random.Random(f"horses for sale {self._day()}"), []
        for _ in range(FOR_SALE):
            stats = {k: rng.choices((1, 2, 3, 4, 5), ODDS)[0] for k in STATS}
            out.append((stats, round(self.rules["price"]["horse"][0] * (1.0 + sum(COSTS[v - 1] for v in stats.values())), 2)))
        return sorted(out, key=lambda one: one[1])

    def sale_text(self) -> str:
        if self._night():
            return f"By night only the mule is for sale: {self.price('mule')[0]:g} cash. Horses are sold by day."
        return (f"For sale: mule {self.price('mule')[0]:g} cash; "
                + "; ".join(f"horse {n} {price:g} cash ({', '.join(f'{k} {v}' for k, v in stats.items())})"
                            for n, (stats, price) in enumerate(self.sale(), 1))
                + ". /horse buy horse 2, or /horse buy mule. 5 is best.")

    def buy(self, kind: str, offer=None, place=None, yaw: float = 0.0) -> str:
        """`offer` (horse_window.Offer): the very animal that stands at `place`, with its own price."""
        from .purse import CURRENCY
        kind, _, which = (kind.strip().lower() or "mule").partition(" ")
        cost, stats = self.price(kind), {}
        if cost is None:
            return "The stable sells: " + ", ".join(sorted(self.rules["price"])) + ". /horse sale shows them."
        if offer is not None:
            stats, cost = dict(offer.stats) if kind == "horse" else {}, (offer.price, cost[1])
        elif kind == "horse":
            which = which.strip() or "1"
            if not which.isdecimal() or not 1 <= int(which) <= FOR_SALE:
                return f"There are horses 1 to {FOR_SALE}. /horse sale shows them."
            stats, amount = self.sale()[int(which) - 1]
            cost = amount, cost[1]
        if self.animal is not None:              # READ: one ActiveHorse; so a second sale can never be paid
            return f"You already own {self.animal.name}."
        if offer is None and self.near_keeper is not None and not self.near_keeper():
            return "The stable keeper is not here."
        if offer is None and stats and self._night():              # READ: DR_HorseSpawner state 6
            return f"Horses are sold by day. The sun rises in {minutes_left(now(self.world))}."
        owner = self._owner()
        if owner is None:
            return "You are not in the world yet."
        amount, money = cost
        try:
            purse = self.purse_of()
        except Exception:  # noqa: BLE001 - no purse: no sale
            return "You have no purse."
        there = purse.amounts.get(CURRENCY[money], 0.0)
        if there + 1e-9 < amount:
            return f"A {kind} costs {amount:g} {money}; you have {there:g}."
        if place is None:
            place = owner[0] + self.rules["summon_side"], owner[1], owner[2]
        bare = BARE_HEALTH if game_numbers.on("horse_health") else float(self.rules["health"].get(kind, 100.0))
        health = bare * (HEALTH[stats["health"] - 1] if stats else 1.0)
        animal = Animal(self._next_id, kind, kind.capitalize(), tuple(place), yaw,
                        health=health, max_health=health,
                        bag_slots=0 if self.gear_on and not self.tack_only else int(self.rules["bag_slots"]), stats=stats,
                        look=offer.look if offer else "", traits=tuple(offer.traits) if offer else ())
        purse.amounts[CURRENCY[money]] = round(there - amount, 2)       # FOUND 24 Dec: paid only when the animal is there, and once
        self.animal = animal
        self._next_id += 1
        log.info("[HORSE] bought a %s for %g %s", kind, amount, money)
        events.tell("buy", item=kind, count=1, price=amount)
        self.step(0.0)
        return f"You bought a {kind} for {amount:g} {money}. /horse shows what it can do."

    # --- the thing in the world ------------------------------------------------
    def _show(self) -> None:
        a = self.animal
        try:
            self.number = self.world.add_thing(self.make_spawn(a.kind, a.place, a.yaw)).number
            prompts.show(self.world, self.number, "own_" + a.kind)       # ALTA_PROMPTS: "Mount", not "Inspect"
        except Exception as error:  # noqa: BLE001 - no room now: it stays owned and comes with a later step
            log.info("[HORSE] %s cannot be shown yet: %s", a.name, error)
            self.number = None

    def _hide(self) -> None:
        if self.number is not None:
            self.world.remove_thing(self.number)
            self.number = None

    def _put(self, place, yaw: float | None = None) -> None:
        a = self.animal
        a.place = tuple(place)
        if yaw is not None:
            a.yaw = yaw
        if self.number is not None and self.number in self.world.things:
            self.world.move_thing(self.number, a.place, yaw)

    def step(self, dt: float) -> None:
        a, owner = self.animal, self._owner()
        if a is None:
            return
        if not a.alive:
            a.dead_for = max(0.0, a.dead_for - dt)
            if a.alive:                          # READ: DR_Horse state 64, the timer has run out
                a.health = a.max_health
                self.say(f"{a.name} is back on its feet.")
            return
        if owner is None:
            return
        if self.number is not None and self.number not in self.world.things:
            self.number = None                   # somebody took the thing away: the animal itself is not lost
        if self._whistle is not None:
            self._whistle -= dt
            if self._whistle <= 0.0:
                self._whistle, a.away = None, False
                self._put(footing.beside(owner, owner[0] + self.rules["summon_side"], owner[1]))
                self.say(f"{a.name} comes to you.")
        if a.away:                               # in the stables, until it is called or taken out
            self._hide()
            return
        far = self._far(a.place, owner)
        if self.number is None and far <= self.rules["show_within"]:
            self._show()
        elif self.number is not None and far > self.rules["hide_beyond"] and not self.ridden:
            self._hide()
        if a.following and not self.ridden and far > self.rules["follow_stop"] and dt > 0.0:
            step = min(self.rules["follow_speed"] * dt, far - self.rules["follow_stop"])
            dx, dy = owner[0] - a.place[0], owner[1] - a.place[1]
            self._put(footing.beside(owner, a.place[0] + dx / far * step, a.place[1] + dy / far * step),
                      math.degrees(math.atan2(dy, dx)))

    # --- calling, following ----------------------------------------------------
    def call(self) -> str:
        a = self.animal
        if a is None:
            return "You own no animal."
        if not a.alive:                          # READ: DR_Horse line "RespawnTimer > 0" refuses the summon
            return f"{a.name} is hurt and needs {a.dead_for:.0f} more seconds."
        if self.ridden:
            return "You are riding it."
        self._whistle = WHISTLE_SECONDS         # out of the stables only when it comes: not first where it was put away
        return f"You whistle for {a.name}."

    def follow(self, yes: bool) -> str:
        if self.animal is None:
            return "You own no animal."
        self.animal.following = yes
        return f"{self.animal.name} {'follows you' if yes else 'stays'}."

    def put_away(self) -> str:
        """Into the stables: it is still owned, with all it wears and carries, and saved so."""
        a = self.animal
        if a is None:
            return "You own no animal."
        if self.ridden:
            return "Get off first."
        if not a.alive:
            return f"{a.name} is hurt and needs {a.dead_for:.0f} more seconds."
        a.away, a.following, self._whistle = True, False, None
        self._hide()
        return f"{a.name} is in the stables."

    def take_out(self, place) -> str:
        """Out of the stables again, at `place`."""
        a = self.animal
        if a is None or not a.away:
            raise ValueError("it is not in the stables")
        a.away = False
        self._put(place)
        self.step(0.0)
        return f"{a.name} is out."

    def _in_reach(self, reach: float) -> bool:
        owner = self._owner()
        return self.animal is not None and self.animal.alive and not self.animal.away and owner is not None \
            and self._far(self.animal.place, owner) <= reach

    # --- feeding ---------------------------------------------------------------
    def feed(self, item: str = "") -> str:
        a = self.animal
        item = item.strip() or next(iter(self.rules["food"]))
        if a is None or not self._in_reach(FEED_REACH):
            return "Your horse is not nearby."           # READ: DR_Consumable_HorseFood.HorseNotNearby
        if item not in self.rules["food"]:
            return "It does not eat that."
        if a.fed_day == self._day():
            return f"{a.name} was already fed today."    # READ: DR_Consumable_HorseFood.AlreadyFedToday
        if self.take_item is None or not self.take_item(item, 1):
            return f"You have no {item}."
        a.fed_day = self._day()
        events.tell("consume", item=item, count=1)       # READ: DR_Component_Consumable [9] tells CRD_Consume, before it acts
        self.gain_bond(float(self.rules["food"][item]))
        return f"{a.name} eats. Bond level {level_of(a.bond)}."

    def gain_bond(self, amount: float) -> None:
        """Feeding and riding. READ DR_Horse [270][271]: CRD_Mount_LevelUp with the kind and the new level, only upwards."""
        a = self.animal
        before = level_of(a.bond)
        a.bond = min(BOND_MAX, a.bond + amount)
        level = level_of(a.bond)
        if level > before:
            self.say(f"{a.name} trusts you more: bond level {level}.")
            events.tell("mount_level", type=a.kind, level=level)

    # --- bags ------------------------------------------------------------------
    def bags_text(self) -> str:
        a = self.animal
        if a is None:
            return "You own no animal."
        rows = [f"{n}. {key} x{count:g}" for n, (key, count, *_) in enumerate(a.bags, 1)]
        return f"{a.name}'s bags ({len(a.bags)}/{a.bag_slots}):\n" + ("\n".join(rows) or "empty")

    def stow(self, key: str, count: float = 1) -> str:
        a = self.animal
        if a is None or not self._in_reach(self.rules["bag_reach"]):
            return "Your horse is not nearby."
        if count <= 0 or self.take_item is None:
            return "Nothing to put in."
        from . import box_wear                           # ALTA_BOX_WEAR: a tool gets a slot of its own and stays as worn as it is
        alone = box_wear.alone(key)
        row = None if alone else next((b for b in a.bags if b[0] == key), None)
        if self.gear_on and not self.tack_only and "back" not in a.gear:
            return f"{a.name} wears no bags. /horse wear horse_equipment_bags_tier1 (bond level 6)."
        if row is None and len(a.bags) >= a.bag_slots:
            return "The bags are full."                  # asked before anything is taken: nothing is lost
        from . import lawless_marks                      # ALTA_LAWLESS_ITEMS: the game's own filter of these bags
        why = lawless_marks.no_bag(key, count)
        if why:
            return why + "."
        if alone:
            return box_wear.stow(self.world, a, key, count, self.take_item) or f"{count:g} {key} into the bags."
        if not self.take_item(key, count):
            return f"You do not have {count:g} {key}."
        lawless_marks.clean_went()
        if row is None:
            a.bags.append([key, float(count)])
        else:
            row[1] += float(count)
        return f"{count:g} {key} into the bags."

    def unstow(self, key: str, count: float | None = None) -> str:
        a = self.animal
        if a is None or not self._in_reach(self.rules["bag_reach"]):
            return "Your horse is not nearby."
        row = next((b for b in a.bags if b[0] == key), None)
        if row is None or self.give_item is None:
            return f"There is no {key} in the bags."
        from . import box_wear
        if box_wear.bag_has(a, key):                     # each in its own condition, row by row
            return box_wear.unstow(self.world, a, key, count)
        count = row[1] if count is None else float(count)
        if count <= 0 or count > row[1] + 1e-9:
            return f"There are only {row[1]:g} {key} in the bags."
        if not self.give_item(key, count):               # the backpack is full: the bags still hold everything
            return "Your backpack has no room for that."
        row[1] -= count
        if row[1] <= 1e-9:
            a.bags.remove(row)
        return f"{count:g} {key} out of the bags."

    # --- gear: saddle, shoes, bags (ALTA_HORSE_GEAR) ---------------------------------
    def _gear_data(self) -> tuple[dict, dict]:
        if self._items is None or self._traits is None:
            items, traits, slot_level, rate = {}, {}, {}, {}
            try:
                from . import equipment
                data = json.loads(Path(equipment.DATA_FILE).read_text(encoding="utf-8"))
                items, traits = data.get("items", {}), data.get("horse_traits", {})
                slot_level = (data.get("rules") or {}).get("horse_slots_open_at_bond_level") or {}
                rate = (data.get("rules") or {}).get("horse_wear_rate") or {}
            except (OSError, ValueError) as ex:
                log.warning("[HORSE] data/equipment.json cannot be read (%s): no gear can be worn", ex)
            self._items = items if self._items is None else self._items
            self._traits = traits if self._traits is None else self._traits
            self.rules["slot_level"] = {**self.rules["slot_level"], **slot_level}
            self.rules["wear_rate"] = {**self.rules["wear_rate"], **rate}
        return self._items, self._traits

    def slot_for(self, key: str) -> str | None:
        """The slot of the horse this thing goes into, None when it is no horse gear the horse can wear."""
        types = self._gear_data()[0].get(key, {}).get("types", ())
        return next((slot for slot, word in self.gear_slots().items() if word in types), None)

    def gear_slots(self) -> dict:
        """GEAR_SLOTS; without the back while ALTA_HORSE_GEAR=tack (what is worn there already stays to be taken off)."""
        kept = self.animal.gear if self.animal is not None else ()
        return {slot: word for slot, word in GEAR_SLOTS.items() if not self.tack_only or slot != "back" or slot in kept}

    def open_slots(self) -> list[str]:
        """READ: a slot is open from its bond level on."""
        if self.animal is None:
            return []
        self._gear_data()
        level, table = level_of(self.animal.bond), self.rules.get("slot_level", SLOT_LEVEL)
        return [slot for slot in self.gear_slots() if level >= int(table.get(slot, SLOT_LEVEL[slot]))]

    def _fit_bags(self) -> None:
        """READ: the worn bags are the container. Without bags the animal carries nothing."""
        a = self.animal
        if a is None or not self.gear_on:
            return
        row = a.gear.get("back")
        if self.tack_only and not row:
            a.bag_slots = int(self.rules["bag_slots"])
            return
        a.bag_slots = int(self._gear_data()[0].get(row["key"], {}).get("horse_slots") or 0) if row else 0

    def wear(self, key: str) -> str:
        """Puts a saddle, horseshoes or bags from the backpack on the animal. What was in the slot comes back."""
        a = self.animal
        if not self.gear_on:
            return "Horse gear is off (ALTA_HORSE_GEAR=1)."
        if a is None or not self._in_reach(self.rules["bag_reach"]):
            return "Your horse is not nearby."
        items, _traits = self._gear_data()
        slot = self.slot_for(key)
        if slot is None:
            return ("A horse has no slot for a bridle." if "Horse_Bridle" in items.get(key, {}).get("types", ())
                    else f"{key} is nothing a horse wears.")
        if slot not in self.open_slots():
            return (f"The {slot} slot opens at bond level {self.rules['slot_level'][slot]}; {a.name} is at level "
                    f"{level_of(a.bond)}.")
        from . import gear                               # quality, lining and wear stay with the piece
        bag = getattr(self.world, "bag", None)
        giver, rec = getattr(getattr(self.give_item, "__self__", None), "server", None), gear.off_the_bag(bag, key)
        giver = getattr(giver, "giver", None)
        old = a.gear.get(slot)
        if old is not None and old["key"] == key and not rec and not old.get("gear"):
            return f"{a.name} wears that already."
        if old is not None:
            refused = self._cannot_strip(slot)
            if refused:
                return refused
        piece = None                                     # out of the backpack first, then the best of the spare ones
        if self.take_item is None or not self.take_item(key, 1):
            piece = max((row for row in self.spare if row["key"] == key), key=lambda row: row["now"], default=None)
            if piece is None:
                return f"You have no {key}."
            self.spare.remove(piece)
        first = len(getattr(giver, "waiting", ()))
        if old is not None and not self._put_off(slot, giver):
            if piece is not None:                        # nothing is lost: the new piece goes back
                self.spare.append(piece)
            elif self.give_item is not None:
                self.give_item(key, 1)
                gear.give_back(giver, first, [[key, rec]] if rec else [])
            return "Your backpack has no room for the piece it wears now."
        most = items.get(key, {}).get("max")
        a.gear[slot] = piece or {"key": key, "now": float(most) if most else None, "chaser": 0.0}
        if piece is None:
            gear.on_horse(a.gear[slot], rec)
        if "extra_trait" in key and not self.saddle_trait and self._traits:
            import random
            self.saddle_trait = (self.rng or random).choice(sorted(self._traits))       # READ: one, once, kept
        self._fit_bags()
        log.info("[HORSE] %s wears %s in the %s slot", a.name, key, slot)
        events.tell("equip", item=key, slot=f"horse {slot}")
        return f"{a.name} wears the {key}." + (f" The bags have {a.bag_slots} slots." if slot == "back" else "")

    def _cannot_strip(self, slot: str) -> str:
        a = self.animal
        if slot == "back" and a.bags:
            return "The bags are not empty."             # READ: DR_Component_HorseBags, BagNotEmpty
        return ""

    def _keeps_wear(self) -> bool:
        """A piece in the backpack is as worn as it was on the horse, so it need not stay with the tack."""
        from . import gear
        return gear.keeps_wear()

    def _put_off(self, slot: str, giver=None) -> bool:
        """The piece leaves its slot. Whole: into the backpack (False: no room), and worn too when things keep their wear
        (ALTA_DURABILITY, gear.py). With wear and without that switch: `spare`. Broken: away (OURS)."""
        from . import gear
        row = self.animal.gear[slot]
        most = self._gear_data()[0].get(row["key"], {}).get("max")
        if self._keeps_wear() or not most or row.get("now") is None or row["now"] >= float(most):
            first = len(getattr(giver, "waiting", ()))
            if self.give_item is None or not self.give_item(row["key"], 1):
                return False
            gear.off_horse(giver, first, row, most)
            return True
        if row["now"] > 0.0:
            self.spare.append(dict(row))
        return True

    def strip(self, slot: str) -> str:
        a = self.animal
        if not self.gear_on:
            return "Horse gear is off (ALTA_HORSE_GEAR=1)."
        if a is None or not self._in_reach(self.rules["bag_reach"]):
            return "Your horse is not nearby."
        if slot not in a.gear:
            return f"{a.name} wears nothing in the {slot} slot." if slot in GEAR_SLOTS else "Slots: saddle, shoes, back."
        refused = self._cannot_strip(slot)
        if refused:
            return refused
        giver = getattr(getattr(getattr(self.give_item, "__self__", None), "server", None), "giver", None)
        kept = len(self.spare)
        if not self._put_off(slot, giver):
            return "Your backpack has no room for that."
        row = a.gear.pop(slot)
        self._fit_bags()
        return f"The {row['key']} is off {a.name}" + (
            f"; it has {row['now']:g} left and stays with the tack." if len(self.spare) > kept
            else "; it was broken and is thrown away." if row.get("now") == 0.0 and not self._keeps_wear() else ".")

    def gear_stats(self) -> dict[str, float]:
        """The stats of the worn, unbroken pieces and of the unique saddle's trait, added up."""
        a, total = self.animal, {}
        if a is not None and a.traits:
            from .horse_window import looks_file
            for name in a.traits:
                for stat, value in looks_file()["traits"].get(name, {}).get("effects", {}).items():
                    total[stat] = total.get(stat, 0.0) + float(value)
        if a is None or not self.gear_on:
            return total
        items, traits = self._gear_data()
        for row in a.gear.values():
            if row.get("now") is not None and row["now"] <= 0.0:
                continue                                 # READ: broken gives nothing
            for stat, value in items.get(row["key"], {}).get("stats", {}).items():
                total[stat] = total.get(stat, 0.0) + float(value)
            if row.get("gear"):                          # its quality and its lining
                from . import gear
                for stat, value in gear.saddle_stats(row).items():
                    total[stat] = total.get(stat, 0.0) + float(value)
            if "extra_trait" in row["key"]:
                for stat, value in traits.get(self.saddle_trait, {}).items():
                    total[stat] = total.get(stat, 0.0) + float(value)
        return total

    def gear_stat(self, name: str) -> float:
        return self.gear_stats().get(name, 0.0)

    def fall_share(self) -> float:
        """How much of a fall reaches it, by its traits (horse_rules.py)."""
        return 1.0

    def _wear_down(self, slot: str, amount: float) -> None:
        row = self.animal.gear[slot]
        if row.get("now") is None or row["now"] <= 0.0 or amount <= 0.0:
            return
        row["now"] = max(0.0, row["now"] - amount)
        if row["now"] <= 0.0:
            self.say(f"The {row['key']} of {self.animal.name} is broken.")

    def gear_moved(self, gait: str, dt: float) -> None:
        """Called by mounts.py for each step ridden. READ: the chaser of each piece runs at rate x its scalar and
        takes 1 durability each time it reaches 1; only gallop (.025) and canter (.01) wear."""
        a = self.animal
        if a is None or not self.gear_on or dt <= 0.0:
            return
        items, _t = self._gear_data()
        rate = float(self.rules.get("wear_rate", WEAR_RATE).get(gait, 0.0))
        for slot, row in a.gear.items():
            scalar = float((items.get(row["key"], {}).get("horse_wear") or {}).get("moving") or 0.0)
            if not rate or not scalar or row.get("now") is None:
                continue
            row["chaser"] = float(row.get("chaser", 0.0)) + rate * scalar * dt
            while row["chaser"] >= 1.0:
                row["chaser"] -= 1.0
                self._wear_down(slot, 1.0)

    def gear_text(self) -> str:
        a = self.animal
        if a is None:
            return "You own no animal."
        if not self.gear_on:
            return "Horse gear is off (ALTA_HORSE_GEAR=1)."
        self._gear_data()
        open_now, rows = self.open_slots(), []
        for slot in self.gear_slots():
            row = a.gear.get(slot)
            if row is not None:
                rows.append(f"{slot}: {row['key']}" + (f" {row['now']:g}" if row.get("now") is not None else ""))
            else:
                rows.append(f"{slot}: " + ("empty" if slot in open_now else f"opens at bond level {self.rules['slot_level'][slot]}"))
        stats = ", ".join(f"{k} {v:g}" for k, v in sorted(self.gear_stats().items()))
        return (f"{a.name} (bond level {level_of(a.bond)}): " + "; ".join(rows) + "." + (f" {stats}." if stats else "")
                + (f" Trait: {self.saddle_trait}." if self.saddle_trait and "extra_trait" in a.gear.get("saddle", {}).get("key", "") else "")
                + (" Taken off: " + ", ".join(f"{row['key']} {row['now']:g}" for row in self.spare) + "." if self.spare else "")
                + " /horse wear <item>, /horse strip <slot>")

    # --- health ----------------------------------------------------------------
    def death_costs(self) -> tuple[float, float]:
        """(bond points, seconds until it is back)"""
        return DEATH_BOND_LOSS, RESPAWN_SECONDS

    def hurt(self, amount: float, whole: bool = False) -> float:
        """`whole`: no saddle lessens it (READ: IgnoreDamageReduction; trampling.py)."""
        a = self.animal
        if a is None or not a.alive or amount <= 0:
            return a.health if a is not None else 0.0
        if self.gear_on and a.gear:
            raw = float(amount)
            amount = raw if whole else raw * (1.0 - min(100.0, max(0.0, self.gear_stat("DamageReduction"))) / 100.0)   # INFERRED, see top
            items, _t = self._gear_data()
            for slot, row in list(a.gear.items()):
                if (items.get(row["key"], {}).get("horse_wear") or {}).get("when_hit"):
                    self._wear_down(slot, min(HIT_WEAR_MOST, raw * HIT_WEAR_SHARE))          # READ
        a.health = max(0.0, a.health - amount)
        if a.health <= 0.0:
            floor = LEVEL_SHARES[level_of(a.bond) - 1] * BOND_MAX
            loss, away_for = self.death_costs()
            a.bond = max(a.bond - loss, floor)
            a.dead_for, a.following = away_for, False
            self._whistle = None
            self._hide()
            self.say(f"{a.name} is down. It will be back in {away_for:.0f} seconds; the bags are kept.")
            log.info("[HORSE] %s went down", a.name)
        return a.health

    # --- chat ------------------------------------------------------------------
    def answer(self, text: str) -> str | None:
        """`/horse ...` -> a line for the chat; None: not for this module."""
        words = text.strip().split()
        if not words or words[0].lower() != "/horse":
            return None
        verb, rest = (words[1].lower() if len(words) > 1 else "status"), words[2:]
        number = float(rest[1]) if len(rest) > 1 and rest[1].replace(".", "", 1).isdigit() else None
        if verb == "buy":
            return self.buy(" ".join(rest[:2]) or "mule")
        if verb == "window":                     # test runs: what F and the click on BUY do
            from . import horse_window
            return horse_window.command(" ".join(rest))
        if verb == "sale":
            return self.sale_text()
        if verb == "call":
            return self.call()
        if verb in ("follow", "stay"):
            return self.follow(verb == "follow")
        if verb == "feed":
            return self.feed(rest[0] if rest else "")
        if verb == "bags":
            return self.bags_text()
        if verb == "gear":
            return self.gear_text()
        if verb == "wear" and rest:
            return self.wear(rest[0].lower())
        if verb == "strip" and rest:
            return self.strip(rest[0].lower())
        if verb == "put" and rest:
            return self.stow(rest[0], number or 1)
        if verb == "take" and rest:
            return self.unstow(rest[0], number)
        if verb == "name" and rest and self.animal is not None:
            if horse_name.level():               # ALTA_HORSE_NAMING: the game's own rule
                return horse_name.said(self.animal, " ".join(rest))
            self.animal.name = " ".join(rest)[:24]
            return f"It is called {self.animal.name} now."
        a = self.animal
        if a is None:
            return "You own no animal. /horse sale shows what the stable has; /horse buy mule at the stable keeper."
        return (f"{a.name} the {a.kind}: health {a.health:g}/{a.max_health:g}, bond level {level_of(a.bond)}, "
                + "".join(f"{k} {v}, " for k, v in a.stats.items() if k != "health") +
                f"{'down' if not a.alive else 'in the stables' if a.away else 'here' if self.number is not None else 'far away'}. "
                "/horse call, follow, stay, feed, bags, put <item> [n], take <item> [n], name <name>"
                + (", gear, wear <item>, strip <slot>" if self.gear_on else ""))

    # --- saving ----------------------------------------------------------------
    def dump(self) -> dict:
        out = {"animal": self.animal.dump() if self.animal is not None else None, "next_id": self._next_id}
        if self.saddle_trait:
            out["saddle_trait"] = self.saddle_trait
        if self.spare:
            out["spare"] = [dict(row) for row in self.spare]
        if self.kept_others:                     # also while ALTA_HORSE_RULES is off: nobody's horse is lost by a setting
            out["others"] = [dict(row) for row in self.kept_others]
        return out

    def load(self, saved: dict) -> None:
        """The same animal at the same place with the same bags. Its thing is shown again by the next step."""
        self._hide()
        saved = saved or {}
        self.animal = Animal.load(saved["animal"]) if saved.get("animal") else None
        self._next_id = int(saved.get("next_id", 1 if self.animal is None else self.animal.id + 1))
        self._whistle, self.ridden = None, False
        self.saddle_trait = str(saved.get("saddle_trait", ""))
        self.spare = [dict(row) for row in saved.get("spare") or () if isinstance(row, dict) and row.get("key") and row.get("now")]
        self.kept_others = [dict(row) for row in saved.get("others") or () if isinstance(row, dict)]
        if not self.gear_on and self.animal is not None and self.animal.bag_slots <= 0:
            self.animal.bag_slots = int(self.rules["bag_slots"])     # saved with ALTA_HORSE_GEAR on: the slots it had before
        self._fit_bags()


def from_env(world, purse_of, **more) -> Stable | None:
    if not _on(switches.text("ALTA_HORSES")):
        return None
    log.info("[HORSE] owned animals are on (ALTA_HORSES)")
    from . import horse_rules                    # ALTA_HORSE_RULES, ALTA_HORSE_PAGES: Stable itself without them
    return horse_rules.stable_class()(world, purse_of, **more)
