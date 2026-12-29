"""What the game's own rules say of an owned horse and horses.py, mounts.py and saddle.py did not do yet (swarm 13, worker 10,
25 December 2026). Rules only: nothing here is a new form on the wire. NOT SEEN in the game. Off by default.

  ALTA_HORSE_RULES=traits,stats,health,medic,gatherer,level,several,needstables,tack     each word by itself:
      traits       every trait that changes something the server decides (the table below)
      stats        the stars of agility (it reaches its pace sooner, turns and stops faster) and strength (which bags it can carry);
                   the star of speed counts at a gallop only
      health       200 health times the star, for a mule too, and 5 a second come back once nothing hurt it for 5 s
      medic        a horse with the trait Medic comes when its owner lies bleeding and calls it (H), and helps him up
      gatherer     a horse with the trait Gatherer picks the plants beside its rider, at every pace but a gallop
      level        what the bond gives: a star at levels 3, 5 and 7, a trait at level 8, a name from level 2 on; Wild becomes Tamed
      several      more than one animal: one is active, the others stand in the stables
      needstables  a horse (not a mule) is sold only to somebody with Stables on his land
      tack         a worn saddle or shoe comes off as worn as it is and goes on again so, can be mended on the horse, and a slot of
                   the bags holds one stack
Without a word the classes of horses.py, mounts.py and saddle.py are used as they are.

READ (emulator_out/swarm4/game-side/reader/out, DR_Horse.txt, DR_HorseTrait_*.txt, DR_HorseAnimControl.txt, DR_HorseOwner.txt, all_STUI.txt)
  gallop       sprint speed x the star x (1 + shoes + NightSpeed .15 at night + Warhorse .15 for 30 s after a trample - SoftHooves
               .05 without shoes); the normal pace x (1 + CanterSpeed .2) x what it pulls
  health       MaxHealth_Base 200; 5 a second x (1 + HealthRegenMulti), not in the 5 s after a hit
  down         bond - 20 x (1 + BondExpLostMulti), back after 300 s x (1 + RecoveryMulti)
  a fall       x (1 + FallingDamageMulti)
  Wild         1 in 20 mounts: the rider is thrown off and the horse keeps Rand(500, 1000) away
  shots        ReactiveToShooting: the player's own shots within 400 x (1 + 3) drive it off while nobody rides it
  noise        MakesNoise: every 8 to 17 s, else every 8 to 25 s; which sound, see _voice
  Medic        CallDelay 3.008 s after the fall; it stands still .512 s within 400; hurt meanwhile: spent for this time
  Gatherer     every .25 s the plants within 250 of the rider
  level        BondRewards of levels 2 to 8. The trait of level 8 is a good one, of no group it has a trait of, never one that only
               speaks of the bond
WIKI (13-wiki-reference/01-animals.md): agility 1, 1.25, 1.5, 1.75, 2; pulling .8, .85, .9, .95, 1.
OURS: how long and how fast it runs off; where a wanderer goes; how long the horse needs to help him up and with how much health he
stands; that the new animal is the active one; that who still carries something cannot be let go.

THE 26 TRAITS. Done before: MoreBondExpGain (mounts.py, saddle.py), MoreTrampleDamage (trampling.py). Here: LoseMoreBondOnDeath, LessBondExpLost,
MakesNoise, MoreFallingDamage, LessFallingDamage, ReactiveToShooting, SlowRecovery, SlowerHealthRegen and FasterHealthRegen (with
`health`), SoftHooves, Wanders, Wild, CanterSpeed, NightSpeed, Warhorse, Gatherer, Medic, Tamed (with `level`).
NOT: ClimbHills (the slope a body can climb is the game's own mover; a value for it was never sent), RoadSpeed (where the roads run is not read),
QuickRecovery (the server has no wait between two journeys), HighJump (no script reads it), ComfortWhileRiding and
ComfortReductionWhileRiding (they have no number, so no horse for sale has them)."""
from __future__ import annotations

import logging
import math
import random

from . import game_numbers, horses
from .. import switches

log = logging.getLogger("ds.horse_rules")

SWITCH, PAGES = "ALTA_HORSE_RULES", "ALTA_HORSE_PAGES"
WORDS = ("traits", "stats", "health", "medic", "gatherer", "level", "several", "needstables", "tack")
FULL = "Your stables are full"
NEED_STABLES = "DR_HorseOwner.PreventPurchase.NeedStables"      # the game's own text, for horse_window.py
STABLES = "building_stables"
AGILITY, PULL = (1.0, 1.25, 1.5, 1.75, 2.0), (0.8, 0.85, 0.9, 0.95, 1.0)      # WIKI
FULL_HEALTH, REGEN, REGEN_AFTER = 200.0, 5.0, 5.0        # READ
WARHORSE_SECONDS, REFUSED_FAR = 30.0, (500.0, 1000.0)    # READ
HEARS, NOISY, QUIET = 400.0, (8.0, 17.0), (8.0, 25.0)    # READ
RUN_SPEED, SHY_FAR, SHY_REST = 750.0, 2000.0, 6.0        # OURS: away from a shot; how far; not again within so many seconds
WANDER_FAR, WANDER_REST, WANDER_SPEED = 900.0, (6.0, 14.0), 113.5      # OURS; the walking clip's own speed
CALL_DELAY, SETTLES, COMES_NEAR = 3.008, 0.512, 400.0    # READ, Medic
HELP_SECONDS, HELP_HEALTH = 3.0, 0.25                    # OURS: how long it takes, the share of the full health he stands up with
PICK_EVERY, PICK_REACH = 0.25, 250.0                     # READ, Gatherer
STAR_LEVELS, TRAIT_LEVEL, NAME_LEVEL = (3, 5, 7), 8, 2   # READ
REWARDS = {2: "a saddle, and a name", 3: "a star to give", 4: "horseshoes", 5: "a star to give", 6: "saddlebags",
           7: "a star to give", 8: "a new trait"}
BOND_ONLY = ("LessBondExpLost", "MoreBondExpGain")       # READ: ExcludeAtMaxBond
NO_USE = ("ClimbHills", "RoadSpeed", "QuickRecovery")    # OURS: a gift that does nothing here is none
NEEDS_STRENGTH = {"horse_equipment_bags_tier2": 2, "horse_equipment_bags_tier3": 3, "horse_equipment_bags_tier4": 4}      # READ
SHORE = -40.0                                            # as saddle.py: no horse walks into the sea
MOST = 8                                                 # OURS; stable_panel.py has as many rows
CALL = frozenset((17, 51))                               # H and Y, as mounts.py
OVERVIEW = 51                                            # READ: Y is the game's "Horse Overview"
VOICE = "Play_Npc_Animal_Horse_Vox_"
_now = None                                              # the server of the newest join


def words() -> frozenset:
    return frozenset(w.strip() for w in switches.text(SWITCH).lower().split(",")) & frozenset(WORDS)


def has(word: str) -> bool:
    return word in words()


def pages() -> bool:
    return switches.on(PAGES)


def _any() -> bool:
    from . import big_sled
    return bool(words()) or pages() or big_sled.on()


def stable_class():
    """HOOK: horses.from_env."""
    return MoreStable if _any() else horses.Stable


def rider_class(base):
    """HOOK: mounts.from_env and saddle.make."""
    return type("More" + base.__name__, (Rider, base), {}) if _any() else base


def full(stable) -> bool:
    return has("several") and stable.animal is not None and 1 + len(getattr(stable, "others", ())) >= MOST


def owned(stable) -> list:
    """Every animal of the player, the active one too, in the order they were bought. For stable_panel.py."""
    return sorted([a for a in (stable.animal, *getattr(stable, "others", ())) if a is not None], key=lambda a: a.id)


def tell(text: str) -> None:
    """On the HUD: the short banner (SEEN), else the red line."""
    from . import hud_status, red_message
    if hud_status._now is None or not hud_status._now.say(text):
        red_message.say(text)


def star(animal, stat: str) -> int:
    return min(5, max(1, int(animal.stats.get(stat, 1)))) if animal is not None else 1


class MoreStable(horses.Stable):
    """horses.Stable with the words that are on. `others`: the animals that are not the active one."""

    def __init__(self, *args, **more) -> None:
        self.others: list = []
        self._unread: list = []                          # rows of the save that could not be read
        super().__init__(*args, **more)
        self.words, self.dice = words(), random.Random()
        self.server = None                               # joined()
        self.pull_share, self.hitched = 1.0, False       # big_sled.py
        self.warhorse_until = -math.inf
        self._hurt_at = -math.inf
        self._run = None                                 # (x, y, speed): it runs there
        self._shy_at = -math.inf
        self._noise_at = self._stroll_at = None
        self._home = self._stroll = None
        self.medic = None                                # Helper, while its owner lies there

    clock = property(lambda self: float(getattr(self.world, "clock", 0.0)))

    # --- traits ----------------------------------------------------------------
    def trait_names(self) -> set:
        """What it was born with or was given, and the unique saddle's while it is worn and whole."""
        a = self.animal
        if a is None:
            return set()
        out, saddle = set(a.traits), a.gear.get("saddle")
        if self.gear_on and self.saddle_trait and saddle and "extra_trait" in saddle["key"] and (saddle.get("now") is None or saddle["now"] > 0):
            out.add(self.saddle_trait)
        return out

    def _stat(self, name: str) -> float:
        return self.gear_stat("HorseTrait_" + name) if "traits" in self.words else 0.0

    def _shod(self) -> bool:
        row = self.animal.gear.get("shoes") if self.gear_on else None
        return row is not None and (row.get("now") is None or row["now"] > 0)

    def gallop_more(self) -> float:
        """What the traits add to 1 at a gallop; the shoes and stats that count always are saddle.py's."""
        if self.animal is None or "traits" not in self.words:
            return 0.0
        more = self._stat("NightSpeedMulti") if self._night() else 0.0
        if not self._shod():
            more += self._stat("UnshodGallopSpeedMulti")
        if self.clock < self.warhorse_until:
            more += self._stat("WarhorseBuff")
        return more

    def agility(self) -> float:
        """How many times as fast it starts and turns."""
        out = AGILITY[star(self.animal, "agility") - 1] if "stats" in self.words else 1.0
        return out * (1.0 + (self._stat("WarhorseBuff") if self.clock < self.warhorse_until else 0.0))

    def fall_share(self) -> float:
        return max(0.0, 1.0 + self._stat("FallingDamageMulti"))

    def death_costs(self) -> tuple[float, float]:
        loss, away_for = super().death_costs()
        return loss * max(0.0, 1.0 + self._stat("BondExpLostMulti")), away_for * max(0.1, 1.0 + self._stat("RecoveryMulti"))

    # --- the step ----------------------------------------------------------------
    def step(self, dt: float) -> None:
        self._fit_health()
        super().step(dt)
        for other in self.others:
            if not other.alive:
                other.dead_for = max(0.0, other.dead_for - dt)
                if other.alive:
                    other.health = other.max_health
        a = self.animal
        if a is None or dt <= 0.0:
            return
        if "level" in self.words:
            self._top_level()
        self._heal(dt)
        if self.medic is not None:
            self.medic.step(dt)
        if not a.alive or a.away or self.number is None or self.ridden or self.hitched:
            self._run = self._stroll = self._home = None
        elif self._run is not None:
            self._runs(dt)
        elif "traits" in self.words and self._stat("IsWanderer") > 0 and not a.following and self._whistle is None and self.medic is None:
            self._wanders(dt)
        if "traits" in self.words:
            self._voice()

    # --- health --------------------------------------------------------------------
    def _fit_health(self) -> None:
        """The full health of the active animal by its star; what it has of it keeps its share."""
        a = self.animal
        if a is None or not self.words & {"health", "level"}:
            return
        base = FULL_HEALTH if "health" in self.words or game_numbers.on("horse_health") else float(self.rules["health"].get(a.kind, 100.0))
        full = base * horses.HEALTH[star(a, "health") - 1]
        if abs(full - a.max_health) > 1e-6:
            a.health = a.health * full / max(1.0, a.max_health)
            a.max_health = full

    def _heal(self, dt: float) -> None:
        a = self.animal
        if "health" in self.words and a.alive and a.health < a.max_health and self.clock - self._hurt_at >= REGEN_AFTER:
            a.health = min(a.max_health, a.health + REGEN * max(0.0, 1.0 + self._stat("HealthRegenMulti")) * dt)

    def hurt(self, amount: float, whole: bool = False) -> float:
        a = self.animal
        before = a.health if a is not None and a.alive else None
        left = super().hurt(amount, whole)
        if before is not None and left < before:
            self._hurt_at = self.clock
            if self.medic is not None:
                self.medic.spoiled()
        return left

    # --- where it goes by itself -------------------------------------------------------
    def _walk_to(self, x: float, y: float, speed: float, dt: float) -> bool:
        """A step towards a place. -> it is there, or cannot go on."""
        from . import footing
        from .terrain import land
        a = self.animal
        dx, dy = x - a.place[0], y - a.place[1]
        far = math.hypot(dx, dy)
        if far < 1.0:
            return True
        go = min(far, speed * dt)
        to = a.place[0] + dx / far * go, a.place[1] + dy / far * go
        ground = land()
        height = ground.at(*to) if ground is not None else None
        if height is not None and height < SHORE:
            return True
        self._put(footing.beside(a.place, *to), math.degrees(math.atan2(dy, dx)))
        return go >= far

    def run_off(self, from_, far: float, speed: float = RUN_SPEED) -> None:
        a = self.animal
        if a is None or not a.alive or a.away or self.number is None:
            return
        angle = math.atan2(a.place[1] - from_[1], a.place[0] - from_[0]) if self._far(a.place, from_) > 1.0 else self.dice.uniform(-math.pi, math.pi)
        a.following = False
        self._run = from_[0] + math.cos(angle) * far, from_[1] + math.sin(angle) * far, speed

    def _runs(self, dt: float) -> None:
        x, y, speed = self._run
        if self._walk_to(x, y, speed, dt):
            self._run = None

    def _wanders(self, dt: float) -> None:
        a = self.animal
        if self._home is None or self._far(self._home, a.place) > WANDER_FAR + 200.0:
            self._home, self._stroll_at = tuple(a.place), self.clock + self.dice.uniform(*WANDER_REST)
        if self._stroll is None:
            if self.clock < self._stroll_at:
                return
            angle, far = self.dice.uniform(-math.pi, math.pi), self.dice.uniform(0.3, 1.0) * WANDER_FAR
            self._stroll = self._home[0] + math.cos(angle) * far, self._home[1] + math.sin(angle) * far
        if self._walk_to(*self._stroll, WANDER_SPEED, dt):
            self._stroll, self._stroll_at = None, self.clock + self.dice.uniform(*WANDER_REST)

    def heard(self, kind: str, place) -> None:
        """combat.on_alarm. READ: the player's own shots only with the trait; nobody rides it."""
        a = self.animal
        if (kind != "shot" or "traits" not in self.words or a is None or self.ridden or self.hitched or self.number is None or self._stat("ReactToPlayerProjectiles") <= 0
                or self.clock - self._shy_at < SHY_REST or self._far(a.place, place) > HEARS * (1.0 + self._stat("WhizbyDetectionRadiusMulti"))):
            return
        self._shy_at = self.clock
        self._sound("Neigh_Loud_Scared")
        self.run_off(place, SHY_FAR)

    # --- its voice -------------------------------------------------------------------------
    def _sound(self, name: str) -> None:
        from . import sound
        sound.play(self.world, VOICE + name, tuple(self.animal.place) if not self.ridden else None)

    def _voice(self) -> None:
        """READ DR_Horse: a horse nickers or snorts now and then, one with MakesNoise oftener and also neighs; a mule does not."""
        a, noisy = self.animal, self._stat("MakesNoise") > 0
        riding = getattr(self.server, "riding", None)
        if a.kind == "mule" or not a.alive or a.away or self.number is None or getattr(riding, "gait", "") == "gallop":
            self._noise_at = None
            return
        if self._noise_at is None or self.clock >= self._noise_at:
            if self._noise_at is not None:
                roll = self.dice.random
                if noisy:
                    name = "Nicker_Medium" if roll() < 0.7 else "Neigh_Medium" if roll() < 0.15 else "Snort_Medium" if roll() < 0.6 else "Snort_Short"
                else:
                    name = "Nicker_Medium" if roll() < 0.5 else "Snort_Medium" if roll() < 0.5 else "Snort_Short"
                self._sound(name)
            self._noise_at = self.clock + self.dice.uniform(*(NOISY if noisy else QUIET))

    # --- the bond ----------------------------------------------------------------------------
    def gain_bond(self, amount: float) -> None:
        before = horses.level_of(self.animal.bond)
        super().gain_bond(amount)
        level = horses.level_of(self.animal.bond)
        if "level" in self.words and level > before:
            tell(f"Bond level {level}: {REWARDS[level]}")

    def stars_to_give(self) -> int:
        a = self.animal
        if a is None or "level" not in self.words:
            return 0
        level = horses.level_of(a.bond)
        earned = sum(level >= n for n in STAR_LEVELS) + bool(a.extra.get("tamed"))
        return max(0, earned - int(a.extra.get("stars", 0)))

    def give_star(self, stat: str) -> str:
        a = self.animal
        if a is None or stat not in horses.STATS:
            return "Stars: " + ", ".join(horses.STATS) + "."
        if self.stars_to_give() < 1:
            return "There is no star to give. Bond levels 3, 5 and 7 bring one."
        if star(a, stat) >= 5:
            return f"{a.name} has five stars there already."
        a.stats = {**{k: 1 for k in horses.STATS}, **a.stats}
        a.stats[stat] += 1
        a.extra["stars"] = int(a.extra.get("stars", 0)) + 1
        self._fit_health()
        return f"{a.name}: {stat} {a.stats[stat]} of 5."

    def _top_level(self) -> None:
        """Level 8, once: Wild becomes Tamed, and it gets one more good trait."""
        a = self.animal
        if a.extra.get("eighth") is not None or horses.level_of(a.bond) < TRAIT_LEVEL:
            return
        from .horse_window import looks_file
        table = looks_file()["traits"]
        if "Wild" in a.traits:
            a.traits = tuple(t for t in a.traits if t != "Wild")
            a.extra["tamed"] = True
            tell(f"{a.name} is tame now: a star to give")
        groups = {table.get(t, {}).get("one_of") for t in a.traits} - {None}
        free = sorted(t for t, row in table.items() if not row.get("bad") and t not in a.traits and t not in BOND_ONLY and t not in NO_USE
                      and row.get("one_of") not in groups)
        new = self.dice.choice(free) if free else ""
        a.extra["eighth"] = new
        if new:
            a.traits = (*a.traits, new)
            self.say(f"{a.name} has a new trait: {spoken(new)}.")
            log.info("[HORSE] level 8: %s", new)

    # --- several ---------------------------------------------------------------------------------
    def buy(self, kind: str, offer=None, place=None, yaw: float = 0.0) -> str:
        no = self.needs_stables((kind.strip().lower() or "mule").split(" ")[0])
        if no:
            return no
        if self.animal is None or "several" not in self.words:
            return super().buy(kind, offer=offer, place=place, yaw=yaw)
        if self.ridden:
            return "Get off first."
        if self.full():
            tell(FULL)
            return FULL + "."
        old, number = self.animal, self.number
        self.animal = self.number = None                 # the purchase itself knows one animal only
        try:
            said = super().buy(kind, offer=offer, place=place, yaw=yaw)
        except Exception:                                # after it was paid: the new one is there, and the old one must not be lost
            if self.animal is None:
                raise
            log.exception("[HORSE] a purchase went on after a fault")
            said = f"You bought a {self.animal.kind}."
        finally:
            if self.animal is None:                      # nothing was bought: as before
                self.animal, self.number = old, number
        if self.animal is not old:
            if number is not None:
                self.world.remove_thing(number)
            old.away, old.following = True, False
            self.others.append(old)
            self._changed_animal()
            said += f" {old.name} is in the stables."
        return said

    def full(self) -> bool:
        """No room in the stables for one more."""
        return "several" in self.words and self.animal is not None and 1 + len(self.others) >= MOST

    def _changed_animal(self) -> None:
        self._whistle = self._run = self._stroll = self._home = self._noise_at = self.medic = None
        self.warhorse_until = self._hurt_at = -math.inf

    def make_active(self, ident: int, place=None) -> str:
        """Another of one's animals is the active one; `place`: it stands there at once (the table), else it comes when called."""
        new = next((o for o in self.others if o.id == ident), None)
        if new is None or "several" not in self.words:
            return "You own no such animal."
        if self.ridden:
            return "Get off first."
        old = self.animal
        self._hide()
        self.others = [o for o in self.others if o is not new]
        if old is not None:
            old.away, old.following = True, False
            self.others.append(old)
        new.away = True
        self.animal = new
        if not self.gear_on and new.bag_slots <= 0:      # as horses.load: it was saved while ALTA_HORSE_GEAR was on
            new.bag_slots = int(self.rules["bag_slots"])
        self._fit_bags()
        self._changed_animal()
        self._fit_health()
        if place is not None and new.alive:
            self.take_out(place)
        return f"{new.name} is the active one now."

    def let_go(self, ident: int) -> str:
        """READ: "Remove" takes the horse away for good. OURS: not while it carries or wears something."""
        one = next((o for o in [self.animal, *self.others] if o is not None and o.id == ident), None)
        if one is None or "several" not in self.words:
            return "You own no such animal."
        if one is self.animal and self.ridden:
            return "Get off first."
        if one.bags or one.gear:
            return f"{one.name} still carries things of yours."
        if one is self.animal:
            self._hide()
            self.animal = self.others.pop(0) if self.others else None
            self._changed_animal()
        else:
            self.others = [o for o in self.others if o is not one]
        log.info("[HORSE] %s was let go", one.name)
        return f"{one.name} is gone."

    # --- stables -----------------------------------------------------------------------------------
    def needs_stables(self, kind: str) -> str:
        """READ DR_HorseOwner: NeedStables, for all but a mule. "" when it is no matter, or when this server knows no land."""
        if "needstables" not in self.words or kind == "mule":
            return ""
        building = getattr(getattr(getattr(self.server, "trade", None), "placing", None), "building", None)
        if building is None or any(key == STABLES for claim in building.claims() for _, key in building.on_claim(claim)):
            return ""
        return "A horse needs Stables on your land first."

    # --- tack ------------------------------------------------------------------------------------------
    def _book(self):
        """durability.Durability: how worn each thing in the backpack is."""
        return getattr(getattr(self.server, "gameplay", None), "durability", None) if "tack" in self.words else None

    def _pieces(self, key: str) -> set:
        bag = getattr(self.world, "bag", None)
        giver = getattr(self.server, "giver", None)
        return ({row[0] for row in bag.slots.values() if row[1] == key} if bag is not None else set()) | {
            row[0] for row in getattr(giver, "waiting", ()) if row[1] == key}

    def _life(self, row: dict) -> float:
        """How much of it can still be mended in all: a piece nobody mended yet has all of it."""
        from .durability import LIFETIME_SCALAR
        item = self._gear_data()[0].get(row["key"], {})
        return float(row.get("life", float(item.get("max") or 0.0) * float(item.get("lifetime_scalar") or LIFETIME_SCALAR)))

    def _came_off(self, row: dict, before: set) -> None:
        """The piece that lies in the backpack now is as worn as the one the horse had on."""
        book, new = self._book(), self._pieces(row["key"]) - before
        if book is None or row.get("now") is None or len(new) != 1:
            return
        book._put(new.pop(), row["key"], float(row["now"]), self._life(row))

    def _keeps_wear(self) -> bool:
        return self._book() is not None or super()._keeps_wear()

    def strip(self, slot: str) -> str:
        row = dict(self.animal.gear.get(slot) or {}) if self.animal is not None else {}
        before = self._pieces(row["key"]) if row else set()
        said = super().strip(slot)
        if row and slot not in self.animal.gear:
            self._came_off(row, before)
        return said

    def wear(self, key: str) -> str:
        a, slot = self.animal, self.slot_for(key)
        need = NEEDS_STRENGTH.get(key, 1) if "stats" in self.words else 1
        if a is not None and star(a, "strength") < need:
            return f"{a.name} is not strong enough for these bags: {need} stars."
        old = dict(a.gear.get(slot) or {}) if a is not None and slot else {}
        mine, others = self._pieces(key), self._pieces(old["key"]) if old else set()
        was = a.gear.get(slot) if a is not None and slot else None
        said, book = super().wear(key), self._book()
        if a is None or slot is None or a.gear.get(slot) is was or book is None:
            return said
        gone = mine - self._pieces(key)
        row = book.state.pop(gone.pop(), None) if len(gone) == 1 else None
        if row is not None and a.gear[slot].get("now") is not None:
            a.gear[slot].update(now=row["now"], life=row["life"])
        if old:
            self._came_off(old, others)
        return said

    def mending(self, slot: str) -> dict | None:
        """{"amount", "materials"} to make the piece on the horse whole again; None: it is whole, or nothing mends it (READ: the
        repair recipes of data/equipment.json)."""
        from .durability import Durability
        row = self.animal.gear.get(slot) if self.animal is not None else None
        if "tack" not in self.words or row is None or row.get("now") is None:
            return None
        d, life = Durability(self._gear_data()[0]), self._life(row)
        d.state[1] = {"key": row["key"], "now": float(row["now"]), "life": life}
        cost = d.repair_cost(1)
        return dict(cost, life=life) if cost and cost["materials"] else None

    def mend(self, slot: str) -> str:
        from .trade import name_of
        cost = self.mending(slot)
        if cost is None:
            return "There is nothing to mend."
        if not self._in_reach(self.rules["bag_reach"]):
            return "Your horse is not nearby."
        taken = []
        for key, count in cost["materials"].items():
            if self.take_item is None or not self.take_item(key, count):
                for back in taken:
                    self.give_item(*back)
                return f"It takes {count:g} {name_of(key)}."
            taken.append((key, count))
        row = self.animal.gear[slot]
        row["now"], row["life"] = row["now"] + cost["amount"], cost["life"] - cost["amount"]
        return f"The {slot} is mended."

    def slots_used(self) -> int:
        from .storage import _stack
        a = self.animal
        return sum(math.ceil(count / _stack(key) - 1e-9) for key, count, *_ in a.bags) if "tack" in self.words else len(a.bags)

    def stow(self, key: str, count: float = 1) -> str:
        a = self.animal
        if a is not None and "tack" in self.words and count > 0:
            from .storage import _stack
            there = sum(row[1] for row in a.bags if row[0] == key)
            more = math.ceil((there + count) / _stack(key) - 1e-9) - math.ceil(there / _stack(key) - 1e-9)
            if self.slots_used() + more > a.bag_slots and (not self.gear_on or "back" in a.gear):
                return "The bags are full."
        return super().stow(key, count)

    # --- chat --------------------------------------------------------------------------------------------
    def answer(self, text: str) -> str | None:
        said = text.strip().split()
        if len(said) < 2 or said[0].lower() != "/horse":
            return super().answer(text)
        verb, rest = said[1].lower(), said[2:]
        number = int(rest[0]) if rest and rest[0].isdecimal() else 0
        if verb == "name" and "level" in self.words and self.animal is not None and horses.level_of(self.animal.bond) < NAME_LEVEL:
            return f"It can be named from bond level {NAME_LEVEL} on."
        if verb == "star" and "level" in self.words:
            return self.give_star(rest[0].lower() if rest else "")
        if verb == "mend" and "tack" in self.words:
            return self.mend(rest[0].lower() if rest else "saddle")
        if "several" in self.words and verb == "all":
            return "\n".join(f"{o.id}. {o.name}, {o.kind}{': active' if o is self.animal else ''}" for o in [self.animal, *self.others] if o) or "You own no animal."
        if "several" in self.words and verb == "active":
            return self.make_active(number)
        return super().answer(text)

    # --- saving ----------------------------------------------------------------------------------------------
    def dump(self) -> dict:
        """The others with "fed_days_ago" in place of "fed_day", as gameplay.py keeps the active one."""
        if "several" in self.words:
            self.kept_others = [dict(row) for row in self._unread]
            for one in self.others:
                row = one.dump()
                day = row.pop("fed_day")
                self.kept_others.append({**row, "fed_days_ago": None if day < 0 else max(0, self._day() - day)})
        return super().dump()

    def load(self, saved: dict) -> None:
        super().load(saved)
        self.others, self._unread = [], []
        self._changed_animal()
        if "several" not in self.words:
            return                                       # they wait in kept_others and are saved again
        for row0 in self.kept_others:
            try:
                row = dict(row0)
                ago = row.pop("fed_days_ago", None)
                one = horses.Animal.load({**row, "fed_day": -1 if ago is None else self._day() - int(ago)})
            except (KeyError, TypeError, ValueError) as ex:
                log.warning("[HORSE] one of the other animals cannot be read: %s: %s", type(ex).__name__, ex)
                self._unread.append(row0)                # it stays in the save as it was
                continue
            one.away = True
            if not self.gear_on and one.bag_slots <= 0:
                one.bag_slots = int(self.rules["bag_slots"])     # saved with ALTA_HORSE_GEAR on: the slots it had before
            self.others.append(one)
            self._next_id = max(self._next_id, one.id + 1)
        if self.animal is None and self.others:
            self.animal = self.others.pop(0)


SPOKEN = {"LoseMoreBondOnDeath": "Spiteful", "MakesNoise": "Vocal", "MoreFallingDamage": "Weak Knees", "ReactiveToShooting": "Skittish",
          "SlowRecovery": "Slow Recovery", "SlowerHealthRegen": "Slow Healer", "SoftHooves": "Soft Hooves", "Wanders": "Wanderer",
          "CanterSpeed": "Nimble", "ClimbHills": "Mountaineer", "FasterHealthRegen": "Fast Healer", "LessBondExpLost": "Resilient",
          "LessFallingDamage": "Strong Knees", "MoreBondExpGain": "Loyal", "MoreTrampleDamage": "Brute", "NightSpeed": "Nocturnal",
          "QuickRecovery": "Quick Recovery", "RoadSpeed": "Road Runner"}      # WIKI; the others are called as they are


def spoken(trait: str) -> str:
    return SPOKEN.get(trait, trait)


class Helper:
    """One fall of the owner: may his horse still help him, and how far is it?"""

    def __init__(self, stable: MoreStable, health) -> None:
        self.stable, self.health, self.fall = stable, health, health.downed.falls
        self.since = stable.clock
        self.told = self.called = self.spent = False
        self.at, self.still, self.helping = None, 0.0, 0.0

    def ready(self) -> bool:
        a = self.stable.animal
        return not self.spent and a is not None and a.alive and self.stable.clock - self.since >= CALL_DELAY

    def spoiled(self) -> None:
        if self.called and not self.spent:
            self.spent = True
            tell("Your horse was hurt: it cannot help you now")

    def call(self) -> None:
        if not self.ready() or self.called:
            return
        s = self.stable
        s.call()
        if s._whistle is not None:
            self.called = True
            from . import sound
            sound.play(s.world, "AAE_VO_Player_WhistleCall")

    def step(self, dt: float) -> None:
        s, a = self.stable, self.stable.animal
        if self.ready() and not self.told:
            self.told = True
            tell(f"H: call {a.name} to help you up")
        owner = s._owner()
        if not self.called or self.spent or s._whistle is not None or a is None or not a.alive or owner is None:
            return
        self.still = self.still + dt if self.at == a.place and s._far(a.place, owner) <= COMES_NEAR else 0.0
        self.at = a.place
        if self.still < SETTLES:
            return
        if self.helping <= 0.0:
            tell(f"{a.name} helps you up")
            s._sound("Nicker_Medium")
        self.helping += dt
        if self.helping >= HELP_SECONDS:
            s.medic, self.spent = None, True
            self.health.restore(self.health.maximum * HELP_HEALTH)
            log.info("[HORSE] %s helped its owner up", a.name)


def look(server) -> None:
    """Is the owner of a Medic down? Asked with every step of the stable's riding part and with his keys."""
    stable, health = getattr(server, "stable", None), getattr(server, "health", None)
    if not isinstance(stable, MoreStable) or "medic" not in stable.words:
        return
    downed = getattr(health, "downed", None)
    if downed is None or downed.phase != "bleeding" or "Medic" not in stable.trait_names():
        stable.medic = None
        return
    if stable.medic is None or stable.medic.fall != downed.falls or stable.medic.health is not health:
        stable.medic = Helper(stable, health)


def downed_keys(server, buttons) -> None:
    """HOOK: server._on_client_input. H or Y while he bleeds out. Never raises."""
    health = getattr(server, "health", None)
    if health is None or not health.down or not has("medic"):
        return
    try:
        look(server)
        helper = getattr(getattr(server, "stable", None), "medic", None)
        if helper is not None and CALL.intersection(buttons):
            helper.call()
    except Exception:  # noqa: BLE001 - the player comes first
        log.exception("[HORSE] the call could not be answered")


class Rider:
    """In front of mounts.Riding or saddle.Saddle: what the words change for who sits on the horse."""
    _refuses = False
    _picked_at = -math.inf
    _y_mine = False
    _trampled = 0

    def _words(self) -> frozenset:
        return getattr(self.stable, "words", frozenset())

    def speeds(self) -> tuple[float, float]:             # saddle.Saddle
        from . import saddle
        s, a = self.stable, self.stable.animal
        normal, fast = saddle.SPEEDS.get(a.kind if a else "horse", saddle.SPEEDS["horse"])
        by_star = horses.SPEED[star(a, "speed") - 1]
        gallop = 1.0 + self._gear("HorseTrait_GallopSpeedMulti") + s.gallop_more()
        normal *= (1.0 if "stats" in s.words else by_star) * (1.0 + s._stat("CanterSpeedMulti")) * s.pull_share
        return min(saddle.FASTEST, normal), min(saddle.FASTEST, max(normal, fast * by_star * gallop))

    def controls(self, buttons, moving, blocked, keeper=None):
        if OVERVIEW not in buttons:
            self._y_mine = False
        elif self._y_mine or (not blocked and self.state == "off" and OVERVIEW not in self._held and self._overview()):
            self._y_mine = True
            buttons = [b for b in buttons if b != OVERVIEW]
        return super().controls(buttons, moving, blocked, keeper)

    def _overview(self) -> bool:
        """READ: Y is the game's "Horse Overview". Beside the horse it opens the list window; farther off Y calls, as before."""
        s = self.stable
        if not pages() or s.animal is None or s.number is None or not s._in_reach(self.rules["mount_reach"]):
            return False
        from . import stable_list
        return stable_list.open_overview(self.server, s)

    def mount(self) -> str:
        was = self.state
        said = super().mount()
        s = self.stable
        if was == "off" and self.state == "Mount":
            s._run = None
            self._refuses = "traits" in s.words and s.dice.random() < s._stat("MountRefusalChance")
        return said

    def step(self, dt: float) -> None:
        s = self.stable
        look(self.server)
        path = getattr(self, "path", None)
        if path is not None:
            quick = s.agility()
            from . import saddle
            if quick != 1.0 or self.stage_at is not saddle.STAGE_AT:
                self.stage_at, path.turns = tuple(t / quick for t in saddle.STAGE_AT), saddle.TURNS * quick
        self._warhorse()
        super().step(dt)
        if self._refuses and self.state == "Ride":
            self._refuses = False
            self._throw_off = True
            self.dismount()
            s._sound("Whinny_3P")
            tell(f"{s.animal.name} throws you off")
        if getattr(self, "_throw_off", False) and self.state == "off":
            self._throw_off = False
            owner = s._owner()
            if owner is not None:
                s.run_off(owner, s.dice.uniform(*REFUSED_FAR))
        if self.state == "off":
            self._refuses = False
        if self.state == "Ride" and self.gait != "gallop" and "gatherer" in s.words and "Gatherer" in s.trait_names() \
                and s.clock - self._picked_at >= PICK_EVERY:
            self._picked_at = s.clock
            self._gather()

    def _warhorse(self) -> None:
        from . import trampling
        count = getattr(trampling._now, "count", 0)
        if count > self._trampled and self.state == "Ride" and self.stable._stat("WarhorseBuff") > 0:
            self.stable.warhorse_until = self.stable.clock + WARHORSE_SECONDS
        self._trampled = count

    def _gather(self) -> None:
        """One plant beside the rider goes into his backpack, as if he had pressed F at it."""
        gather = getattr(self.server, "gather", None)
        places = gather._places() if gather is not None else None
        bag = getattr(self.stable.world, "bag", None)
        if places is None or bag is None:
            return
        from . import inventory
        from .gathering import data
        if len(bag.slots) + len(getattr(gather.giver, "waiting", ())) + len(gather._gifts) + 1 >= min(inventory.MOST_ITEMS, bag.kind["slot_count"]):
            return                                       # OURS: no room, so the plant stays where it is
        x, y, z = gather.feet()
        picks = data()["picks"]
        used = {key[1] for key, site in gather.sites.items() if key[0] == "pick" and site.back is not None}
        plant = next((t for t in places.around(x, y, PICK_REACH, "pick") if picks.get(t.key, {}).get("plant") and picks[t.key].get("table")
                      and t.id not in used and abs(t.z - z) <= 300.0), None)
        if plant is not None:
            gather._pick_real(places, x, y, z, plant)


def joined(server) -> None:
    """HOOK: ds/server.py, by name. The stable learns of the rest of the server; the shots of this fight are heard."""
    global _now
    _now = server
    stable = getattr(server, "stable", None)
    if not isinstance(stable, MoreStable):
        return
    stable.server = server
    log.info("[HORSE] more rules: %s%s", ", ".join(sorted(stable.words)) or "none", "; its page is on Y" if pages() else "")
    combat = getattr(server, "combat", None)
    if combat is not None and not getattr(combat, "_horse_hears", False):      # a kept world has the same fight in later joins
        combat._horse_hears = True

        def heard(kind, place, number) -> None:
            now = getattr(_now, "stable", None)
            if isinstance(now, MoreStable) and now.world is combat.world:
                now.heard(kind, place)
        combat.on_alarm(heard)
