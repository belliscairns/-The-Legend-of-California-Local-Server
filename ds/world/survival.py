"""Hunger, food and what they do to the player's health: the server's side of the game's DR_Hunger.

Switch: ALTA_SURVIVAL=1. Off (the default): from_env() gives None, nothing is counted, sent or changed.
Second switch: ALTA_SURVIVAL_HUD=1 lets hud_values() / hud_chaser() hand out the values for the game's own food
bar. NOT SEEN IN THE GAME: the master tries it; without it nothing of this module goes onto the wire, and the
player learns the state from chat lines only (the chat object's lines list, SEEN working for mail and shops).

Built ON ds/world/vitals.py (Hunger, the limits, food_value): nothing of it is copied. Food rows come from
data/food.json (made by emulator_out/swarm4/gameplay-c/8/make_food.py from the game's own data).

READ (script and state number, from emulator_out/swarm4/game-side/reader/out/):
  DR_Hunger [61]      a new character starts at HungerStarting 30 (only when nothing was saved, [54])
  DR_Hunger [20]      falls by HungerRate 1/60 a second, ONLY while online, up (not downed or dead), without a meal
                      buff and not paused. Nothing else changes the rate: DR_Sprint and the fighting scripts never
                      name hunger, so activity costs no food in this build.
  DR_Hunger [1..18]   states: 0 meal buff on, 1 at or above HungerLowMax 15, 2 above 0, 3 at 0
  DR_Hunger [10][17]  HealthRegenPerSecond: 15 (start value) in states 0 and 1, 0 when hungry, -1 when starving
  DR_Hunger [24][25]  health changes only while alive and not downed and 5 s after the last hurt ([62][63]);
                      regeneration only below full health and while healthy (not wounded) unless a food bonus
                      allows it at low health ([29]); the starving loss needs none of that
  DR_Hunger [33]      HealthRegenMulti = sum of the multipliers given - their count + 1
  DR_Hunger [64]      AddHunger: min(current + amount, HungerMax 45); nothing when already above the maximum
  DR_Hunger [65][73]  EatMeal: hunger to HungerMax; again to HungerMax when the meal buff ends
  DR_Hunger [55][58]  one message when the state gets worse ("you are hungry", "you are starving")
  DR_Hunger [37]      saved: HungerCurrent and BuffFromMeal. So leaving and coming back resets nothing.
  DR_Hunger Proxy1    AddHungerOnDeath: when starving, add CONST_HungerOnResurrectIfStarving 10
                      (called by DR_HealthDeathReive_Common's proxy, state 5)
  DR_Consumable_Food_New Proxy1 [6]  eating heals by the item's HealAmount (ModifyHealth), at once
  DR_Consumable_Food_New Proxy1 [2..5]  IsMeal: EatMeal with the buff the item makes; else AddHunger(HungerRestored)
  DR_Consumable_Food(_New)  CastTime 1.5 s (item_moves.EAT_TIME holds it)
  DR_MealBuff [0]     one food buff at a time (ExclusiveCategory FoodBuff); paused while offline
  DR_Food_Bonus_RegenWhenLowHealth [0]  Harvest Stew: AllowRegenAtLowHP
  all_DCR             raw meat and raw fish are DR_Item: no Eat verb. They cannot be eaten at all, so the game has
                      no raw-food sickness. Meat becomes food only at a fire: recipe food_charred_meat
                      (tough_meat -> Charred Meat, campfire or stove, 10 s; data/trade.json).
  No food quality changes hunger: ITF_IQuality is on the item, DR_Hunger and the consumable never read it.

THE MEAL BUFF (23 December 2026; all READ, the three curves with emulator_out/swarm4/game-side/07/curve.py):
  DR_Food_New [7][8]  the meal's own stats go through STUI_StatToStatCurveMap_CookingStats (all_STUI 9923): three entries,
                      Meal_Duration -> MealBuffDuration, Meal_Intensity -> MealBuffEffectMult, Meal_Comfort -> Comfort
  DR_Food_New [9]     BuffDuration = Minutes(MealBuffDuration * (1 + CraftingDurationMult))
                      C_MealDurationToBuffDurationMinutesCurve_Linear: (0, 20) (30, 110): 20 minutes plus 3 a point
  DR_Food_New [10][11] BuffStatIntensityMult = 1 + MealBuffEffectMult; every stat of StatsIn_ModifiableByIntensity times it
                      C_MealIntensityToBuffMultiplierCurve_Linear: (0, 0) (30, 3): a tenth a point
  DR_MealBuff [2]     the buff also gives Comfort: the meal's own 10 (DCR_Item_Cooked_Meal_Base StaticStatsIn) plus
                      C_MealComfortToComfortCurve_Linear: (0, 0) (35, 140): 4 a point
  all_DCR             the points come from the ingredients: ITF_ICraftingIngredientInfo.BonusList, StatsAddedToItem
                      (INGREDIENTS below, one row a thing, with its line). A meal nobody cooked (given, bought) has
                      none: 20 minutes, its stats as written. A "for looting" meal rolls its ingredients
                      (ITF_IIngredientList.AddRandomValidIngredients, InRecipe).
  DR_HealthDeathReive_Common Proxy0 [5]  AddHungerOnDeath is called when the player is brought back (Resurrect).

OURS (the files do not hold it, each also marked where it is used):
  Which ingredients a cooked meal had: crafting.py tells it with the "craft" event (fact `used`, a hook); the newest
                      cooking of a kind counts for every meal of that kind in the backpack (the game keeps it on each
                      item). Each kind of ingredient counts once, however many pieces the recipe takes: INFERRED.
  Curves outside their ends stay at the end value: INFERRED (Unreal's default; the flag was not read).
  Which meal stats act here: see ACTS. The others are worked out by the player's own game from the buff thing
                      (DR_MealBuff 4671 on a DR_Buff with a stat manager), which this server cannot send yet: they
                      are listed by /hunger and change nothing.
  Whether starving can kill: the script takes 1 health a second while there is health (READ DR_Component_Health,
                      ModifyOverTime: "TargetRate < 0 && HealthCurrent > 0"), so it does here too;
                      ALTA_SURVIVAL_STARVE_FLOOR=1 (or any number) keeps that much health.
  The words of the chat lines (the game's own texts are string keys that were not read).
"""
from __future__ import annotations

import json
import logging
import os
import random

from . import hooks, vitals
from .. import switches

log = logging.getLogger("ds.survival")

# READ (curve.py): the keys of the three cooking curves, (points in, value out), straight lines between them
MEAL_MINUTES_CURVE = ((0.0, 20.0), (30.0, 110.0))       # C_MealDurationToBuffDurationMinutesCurve_Linear
MEAL_INTENSITY_CURVE = ((0.0, 0.0), (30.0, 3.0))        # C_MealIntensityToBuffMultiplierCurve_Linear
MEAL_COMFORT_CURVE = ((0.0, 0.0), (35.0, 140.0))        # C_MealComfortToComfortCurve_Linear
MEAL_BASE_COMFORT = 10.0        # READ: DCR_Item_Cooked_Meal_Base, StaticStatsIn Comfort 10 (all_DCR line 15538 on)
MEAL_SECONDS = 1200.0           # READ: a meal without ingredient points lasts 20 minutes (the curve at 0);
                                # ALTA_SURVIVAL_MEAL_SECONDS gives every meal one fixed length instead
# READ all_DCR.txt, ITF_ICraftingIngredientInfo.BonusList (RequiredItemTypes Meal), StatsAddedToItem:
# item: (Meal_Comfort, Meal_Intensity, Meal_Duration, the line of its recipe in all_DCR.txt)
INGREDIENTS = {
    "beans": (6, 1, 0, 38415), "butter": (0, 5, 3, 15161), "cactus_pad": (3, 2, 0, 38437),
    "cave_truffle": (6, 3, 0, 33983), "cooked_food_hearty_broth": (3, 0, 4, 15924), "corn": (3, 4, 0, 38464),
    "currants": (1, 6, 0, 38487), "fish_caviar": (3, 7, 0, 14084), "fish_roe": (2, 5, 0, 14166),
    "flour": (3, 0, 3, 14292), "flour_corn": (2, 4, 0, 15186), "flour_wheat": (5, 1, 0, 15214),
    "grapes": (5, 2, 0, 38559), "herb": (0, 1, 0, 35004), "juniper_berry": (2, 3, 0, 35217),
    "meat_bear": (0, 2, 8, 14401), "meat_bird": (2, 0, 5, 14422), "meat_bison": (0, 4, 3, 14443),
    "meat_canid": (0, 1, 3, 15243), "meat_felid": (0, 3, 5, 15264), "meat_fish_excellent": (4, 0, 7, 14464),
    "meat_fish_good": (4, 0, 4, 14485), "meat_good": (1, 0, 3, 14519), "meat_pork": (0, 2, 5, 14540),
    "meat_prime": (4, 4, 5, 14561), "meat_rabbit": (4, 0, 3, 14583), "meat_sheep": (1, 0, 6, 14604),
    "meat_unusual": (0, 5, 1, 15285), "meat_venison": (0, 3, 4, 14647), "mushroom": (3, 3, 0, 38581),
    "onion": (2, 5, 0, 38606), "orange": (1, 6, 0, 38628), "pepper": (0, 8, 0, 38650), "potato": (5, 2, 0, 38672),
    "preserves": (3, 5, 0, 14668), "prickly_pear": (5, 5, 0, 38694), "rare_egg": (6, 0, 4, 14717),
    "rare_meat_filet_mignon": (5, 0, 5, 14817), "rare_meat_pork_belly": (0, 5, 5, 14838),
    "rare_meat_tenderloin": (5, 0, 5, 14859), "salt": (0, 5, 0, 14930), "seaweed": (4, 4, 0, 38716),
    "strawberry": (3, 4, 0, 38748), "sugar": (3, 2, 0, 15076), "syrup": (3, 6, 0, 15102), "tallow": (0, 2, 3, 15130),
    "yarrow": (7, 0, 0, 35922), "yucca": (6, 1, 0, 38841),
}
# READ all_DCR line 47183: Joshua Wood burnt as fuel adds Meal_DurationMult 0.5 (FuelAsIngredient). No station burns
# fuel on this server, so it only counts when somebody names it among the things used.
DURATION_MULT = {"timber_special_joshua": 0.5}
# The meal stats that change something on this server, and where. Every other stat is the player's own game's to
# work out from a buff thing the server cannot send (see the module text).
ACTS = {
    "HealthRegenRateMulti": "health comes back faster (DR_Hunger [33])",
    "HealthRegenDelayAfterHurtMulti": "health comes back sooner after a hurt (DR_Hunger [49][63])",
    "WoundedThresholdMulti": "wounded begins lower, so health comes back for longer (this module only, INFERRED)",
    "DamageIncrease_Animals": "more damage to animals (join: combat.strike)",
    "MeleeDamageMulti": "more damage with fists, axe and spear (join: combat.blow)",
    "Weapon_HeadshotMulti": "more damage on a hit in the head (join: combat.strike, INFERRED: damage * (1 + value))",
    "DamageIncrease_FireFromHip": "more damage for a shot without aiming (join: combat.fire)",
    "ChanceToNotLoseDurability": "a use sometimes costs no wear (join: durability.use)",
}
WOUNDED_BELOW = 0.5             # the server's own share (health.WOUNDED_BELOW); WoundedThresholdMulti scales it
STARVE_PIECE = 2.0              # READ: DR_Component_Health, EachModifyBucket: Chunk = 2
STARVE_PER_SECOND = 1.0         # READ: DR_Hunger [17] HealthRegenPerSecond = -1
HURT_DELAY = vitals.HUNGER_REGEN_DELAY_SECONDS      # READ: DR_Hunger [63] Chaser(5 * HealthRegenDelayStatMulti, 1, 0)
MAX_COUNT = 100                 # OURS: the most things one on_eaten call may stand for
_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "food.json")
_TRADE = os.path.join(os.path.dirname(_DATA), "trade.json")
_STATE_NAMES = ("well fed", "fed", "hungry", "starving")
_foods: dict | None = None
_recipes: dict | None = None
_listener = None                # the "craft" listener of the join before


def _on(name: str, default: str = "0") -> bool:
    return switches.on(name, default)


def _number(name: str, default: float) -> float:
    try:
        return switches.number(name, default)
    except ValueError:
        log.warning("[SURVIVAL] %s is not a number: %g is used", name, default)
        return default


def foods() -> dict:
    """data/food.json: {"foods": {key: row}, "raw": {...}, "campfire": {...}}. Without the file: the 27 foods
    vitals knows, as plain foods with no heal (so the module still works on a bare checkout)."""
    global _foods
    if _foods is None:
        try:
            with open(_DATA, encoding="utf-8") as f:
                _foods = json.load(f)
        except (OSError, ValueError) as ex:
            log.warning("[SURVIVAL] %s cannot be read (%s): the foods of vitals.py are used", _DATA, ex)
            _foods = {"foods": {k: {"name": k, "hunger": v, "heals": 0.0, "meal": False}
                                for k, v in vitals.FOOD_HUNGER.items()}, "raw": {}, "campfire": {}}
    return _foods


class Food:
    """One edible item as the game's data gives it (all READ, see data/food.json)."""

    def __init__(self, key: str, row: dict) -> None:
        self.key = key
        self.name = row.get("name") or key
        self.meal = bool(row.get("meal"))
        hunger = row.get("hunger")
        if hunger is None:
            hunger = vitals.food_value(key)             # the same catalog number, by vitals' own table
        self.hunger = float(hunger or 0.0)
        self.heals = float(row.get("heals") or 0.0)
        self.bonus = row.get("bonus") or ""
        stats = row.get("buff_stats")
        if not stats and row.get("buff_like"):          # the "for looting" twin of a meal: the same buff
            stats = (foods()["foods"].get(row["buff_like"]) or {}).get("buff_stats")
        # an eaten plant's Meal_* numbers are what it adds to a meal as an ingredient, not a buff of its own
        self.stats = {str(s): float(v) for s, v in (stats or []) if self.meal and not str(s).startswith("Meal_")}
        self.looted = bool(row.get("buff_like"))        # READ: the "for looting" twin rolls its ingredients
        made = row.get("made_by") or (foods()["foods"].get(row.get("buff_like") or "") or {}).get("made_by")
        self.recipes = tuple(made or ())
        # Harvest Stew holds its own length (READ MealFullDuration 60; minutes INFERRED); 0: MEAL_SECONDS (OURS)
        self.meal_seconds = float(row.get("meal_full_duration") or 0.0) * 60.0


def food(key: str) -> Food | None:
    """The food with this catalog key, or None: not something the game lets anybody eat."""
    row = foods()["foods"].get(str(key or "").strip().lower())
    return Food(str(key).strip().lower(), row) if row else None


def curve(points, x: float) -> float:
    """The value of one of the game's curves at x: straight lines between its keys, the end value outside them."""
    x = float(x)
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def recipe_costs(name: str) -> list:
    """The costs of one recipe of data/trade.json: [[item or [items], count], ...]; [] when it is not there."""
    global _recipes
    if _recipes is None:
        try:
            with open(_TRADE, encoding="utf-8") as f:
                _recipes = json.load(f).get("recipes") or {}
        except (OSError, ValueError) as ex:
            log.warning("[SURVIVAL] %s cannot be read (%s): looted meals get no ingredients", _TRADE, ex)
            _recipes = {}
    return list((_recipes.get(name) or {}).get("costs") or [])


def rolled_ingredients(f: "Food", rng) -> list:
    """READ ITF_IIngredientList.AddRandomValidIngredients: one valid thing for each line of the meal's recipe."""
    out = []
    for name in f.recipes[:1]:
        for keys, _count in recipe_costs(name):
            keys = [keys] if isinstance(keys, str) else list(keys)
            able = sorted(k for k in keys if k in INGREDIENTS)
            if able:
                out.append(rng.choice(able))
    return out


class Buff:
    """What one meal gives: `seconds` it lasts, `mult` on its stats, `stats` {name: value, already multiplied},
    `comfort`, and the ingredients it was worked out from."""

    def __init__(self, seconds: float, mult: float, stats: dict, comfort: float, used: tuple, points: tuple) -> None:
        self.seconds, self.mult, self.stats, self.comfort, self.used, self.points = seconds, mult, stats, comfort, used, points


def meal_buff(f: "Food", used=None) -> Buff:
    """The buff of meal `f` cooked from the things `used` (keys; None or empty: nobody cooked it). All READ, see the
    module text; each kind of ingredient counts once (INFERRED)."""
    kinds = tuple(dict.fromkeys(str(k) for k in (used or ()) if k in INGREDIENTS or k in DURATION_MULT))
    comfort = sum(INGREDIENTS[k][0] for k in kinds if k in INGREDIENTS)
    intensity = sum(INGREDIENTS[k][1] for k in kinds if k in INGREDIENTS)
    duration = sum(INGREDIENTS[k][2] for k in kinds if k in INGREDIENTS)
    longer = 1.0 + sum(DURATION_MULT.get(k, 0.0) for k in kinds)
    if f.meal_seconds:                                   # Harvest Stew (old DR_Food): its own MealFullDuration
        return Buff(f.meal_seconds, 1.0, dict(f.stats), 0.0, kinds, (comfort, intensity, duration))
    mult = 1.0 + curve(MEAL_INTENSITY_CURVE, intensity)
    return Buff(curve(MEAL_MINUTES_CURVE, duration) * longer * 60.0, mult,
                {name: round(value * mult, 6) for name, value in f.stats.items()},
                MEAL_BASE_COMFORT + curve(MEAL_COMFORT_CURVE, comfort), kinds, (comfort, intensity, duration))


def can_eat(key: str) -> tuple[bool, str]:
    """(yes, "") or (no, why). For item_moves to ask BEFORE it starts the 1.5 s, so raw meat is never used up."""
    key = str(key or "").strip().lower()
    if key in foods()["foods"]:
        return True, ""
    if key in foods().get("raw", {}):
        return False, f"{foods()['raw'][key].get('name') or key} is raw: cook it at a campfire or a stove first"
    return False, f"{key} is not food"


def cooked_from(key: str) -> list[dict]:
    """What a campfire makes of this thing today: [{"recipe", "item", "seconds"}] (READ from data/trade.json by
    make_food.py). tough_meat -> cooked_food_charred_meat is the one for hunted meat."""
    out = []
    for name, row in foods().get("campfire", {}).items():
        if any(key == c[0] or (isinstance(c[0], list) and key in c[0]) for c in row.get("costs", [])):
            out.append({"recipe": name, "item": row["item"], "seconds": row.get("seconds")})
    return out


class Survival:
    """The player's hunger over time, eating, and what hunger does to health.

    `world`: anything with heal(amount) and apply_damage(amount) (sim.Simulation), and optionally `health`
    (health.PlayerHealth: current, maximum, wounded, down, dead). `chat`: anything with a `lines` list.
    Both may be None (a test, or before the game is there): hunger is then only counted."""

    def __init__(self, world=None, chat=None, hud: bool = False, meal_seconds: float | None = None,
                 starve_floor: float = 0.0, rng=None) -> None:
        self.world, self.chat, self.hud = world, chat, bool(hud)
        self.hunger = vitals.Hunger(current=vitals.HUNGER_STARTING)        # READ [61]: a new character has 30
        # None: the game's own length for each meal (meal_buff); a number: every meal lasts that long (the old switch)
        self.meal_seconds = None if meal_seconds is None else float(meal_seconds)
        self.starve_floor = max(0.0, float(starve_floor))
        self.rng = rng or random.Random()
        self.meal: str = ""              # key of the meal whose buff is on ("": none)
        self.meal_left = 0.0             # seconds of it left
        self.meal_stats: dict = {}       # the buff's stats, already times its intensity
        self.meal_mult, self.meal_comfort, self.meal_used = 1.0, 0.0, ()
        self.cooked: dict = {}           # meal key -> the ingredients of its newest cooking (the "craft" event)
        self._lay = False                # the body lay at 0 health at the last step
        self._attack: tuple = ("", False)                # the last attack: ("shot", aimed) or ("blow", False)
        self.online = True               # READ [20]: hunger stands still while the player is away
        self.eaten = 0                   # things eaten, ever (for the tests and the log)
        self.paid_death = False          # the starving player's 10 was given for this death
        self._hurt_wait = 0.0            # seconds until health may change again (READ [63])
        self._starve_owed = 0.0          # health that starving has still to take (the word "starving")
        self._seen_health: float | None = None
        self._told = self.hunger.state   # the last state the player was told about
        self._busy = False

    # --- what the world says about the body ----------------------------------------------------------------
    def _health(self):
        return getattr(self.world, "health", None) if self.world is not None else None

    def _up(self) -> bool:
        """READ [20] IDeath.WhileUp: not downed, not dead. At 0 health the body lies, whatever the switches."""
        return not self._lies()

    def _meal_food(self) -> Food | None:
        return food(self.meal) if self.meal else None

    def stat(self, name: str) -> float:
        """What the meal buff adds to this stat right now (0 without a meal). The names are the game's, without
        "STUI_AltaStat_": "DamageIncrease_Animals", "SprintSpeed" ..."""
        return float(self.meal_stats.get(name, 0.0)) if self.meal else 0.0

    def regen_multi(self) -> float:
        """READ [33]: sum of the multipliers - count + 1. The one giver we have: the meal's HealthRegenRateMulti
        (Stew +0.333; that this stat is what feeds [32] is INFERRED from its name)."""
        return 1.0 + self.stat("HealthRegenRateMulti")

    def hurt_delay(self) -> float:
        """READ [49][63]: 5 s * (1 + HealthRegenDelayAfterHurtMulti)."""
        return max(0.0, HURT_DELAY * (1.0 + self.stat("HealthRegenDelayAfterHurtMulti")))

    def _wounded(self, h) -> bool:
        """Wounded as the health code says it; with Empanadas' WoundedThresholdMulti the line lies lower (INFERRED:
        the threshold times 1 + the stat; DR_Component_Health holds a variable of that name)."""
        multi = self.stat("WoundedThresholdMulti")
        if not multi:
            return bool(getattr(h, "wounded", False))
        from .health import below
        return below(h.current, h.maximum * WOUNDED_BELOW * max(0.0, 1.0 + multi))

    def _lies(self) -> bool:
        """At 0 health, bleeding out or dead."""
        h = self._health()
        return h is not None and (h.current <= 0 or getattr(h, "down", False) or getattr(h, "dead", False))

    def health_rate(self) -> float:
        """Health a second that hunger gives (+) or takes (-) right now, all conditions of [24][25] applied."""
        if not self.online or not self._up() or self._hurt_wait > 0:
            return 0.0
        state = self.hunger.state
        if state == 3:
            return -STARVE_PER_SECOND                    # READ [25]: a loss needs no further condition
        if state == 2:
            return 0.0                                   # READ [10]
        h = self._health()
        if h is not None:
            if h.current >= h.maximum:
                return 0.0                               # READ [25]: HealthCurrentPercent < 1
            f = self._meal_food()
            if self._wounded(h) and not (f and f.bonus == "regen_at_low_health"):
                return 0.0                               # READ [25]: WhileHealthy || AllowRegenAtLowHP
        return self.hunger.regen_per_second * self.regen_multi()

    # --- time ----------------------------------------------------------------------------------------------
    def step(self, dt: float) -> None:
        """`dt` seconds of the world's clock have passed."""
        if dt <= 0 or not self.online:
            return
        h = self._health()
        if h is not None:                                # somebody else took health since the last step: wait 5 s
            if self._seen_health is not None and h.current < self._seen_health - 1e-6:
                self._hurt_wait = self.hurt_delay()
            self._seen_health = h.current
        lies = self._lies()
        if lies and not self._lay:                       # just fell: a starving player's 10 (once a death)
            self.on_player_died()
        elif self._lay and not lies:                     # READ Resurrect [5]: back up. Nothing is refilled.
            self.on_respawn()
        self._lay = lies
        if not self._up():                               # READ [20][24]: nothing moves while down or dead
            return
        self._hurt_wait = max(0.0, self._hurt_wait - dt)
        if self.meal:
            self.meal_left -= dt
            if self.meal_left <= 0:                      # READ [47][73]: the buff ends with a full stomach
                log.info("[SURVIVAL] the meal %s is over: hunger is full and falls again", self.meal)
                over = self._meal_food()
                self._say(f"The effect of your meal ({over.name if over else self.meal}) is over.")
                self._clear_meal()
                self.hunger.buff_from_meal = False
                self.hunger.current = self.hunger.maximum
                self.hunger.version += 1
        elif not getattr(self.world, "god", False):      # /god: hunger stands still
            self.hunger.step(dt)
        rate = self.health_rate()
        if self.hunger.state != 3:
            self._starve_owed = 0.0
        if rate > 0:
            self._heal(rate * dt)
        elif rate < 0 and h is not None:
            loss = min(self._starved(-rate * dt), max(0.0, h.current - self.starve_floor))
            from . import body_rules, game_numbers       # ALTA_BODY=starve: a whole health at a time, for less is rounded away
            if not game_numbers.on("starving"):          # the same loss, collected once and not twice
                loss = body_rules.starving(self, loss, max(0.0, h.current - self.starve_floor))
            if loss > 0:
                self.world.apply_damage(loss)
        if h is not None:
            self._seen_health = h.current                # our own change is not "being hurt"
        self._tell_state()

    def _starved(self, loss: float) -> float:
        """What starving takes in this step. A step's 1/30 is less than PlayerHealth.damage keeps (one decimal), so nothing was
        ever lost. The word "starving": collected and taken in pieces of 2, as the game does (READ DR_Component_Health,
        EachModifyBucket [2][6]: Chunk 2)."""
        from . import game_numbers
        if not game_numbers.on("starving"):
            return loss
        self._starve_owed += loss
        pieces = (self._starve_owed + 1e-6) // STARVE_PIECE * STARVE_PIECE
        self._starve_owed = max(0.0, self._starve_owed - pieces)
        return pieces

    def _clear_meal(self) -> None:
        self.meal, self.meal_left, self.meal_stats = "", 0.0, {}
        self.meal_mult, self.meal_comfort, self.meal_used = 1.0, 0.0, ()

    def _set_meal(self, f: Food, used) -> Buff:
        """One food buff at a time, the new one replaces (READ DR_MealBuff [0])."""
        buff = meal_buff(f, used)
        self.meal, self.meal_stats = f.key, dict(buff.stats)
        self.meal_mult, self.meal_comfort, self.meal_used = buff.mult, buff.comfort, tuple(buff.used)
        self.meal_left = buff.seconds if self.meal_seconds is None or f.meal_seconds else self.meal_seconds
        return buff

    def _heal(self, amount: float) -> None:
        if amount > 0 and self.world is not None and getattr(self.world, "heal", None) is not None:
            self.world.heal(amount)
            h = self._health()
            if h is not None:
                self._seen_health = h.current

    # --- eating --------------------------------------------------------------------------------------------
    def on_eaten(self, key: str, count: int = 1) -> float:
        """THE one way food reaches the player: item_moves calls it once for each thing it has really taken out
        of the backpack (after the 1.5 s; an eat that was broken off never gets here, so it gives nothing and
        uses nothing up). Each call acts exactly once. Returns the hunger added."""
        if self._busy:                                   # a listener that eats again from inside: refused
            log.warning("[SURVIVAL] on_eaten(%s) while another meal is being counted: refused", key)
            return 0.0
        if isinstance(count, bool) or not isinstance(count, (int, float)) or count != count or count < 1:
            log.warning("[SURVIVAL] on_eaten(%s, %r): not a count, nothing happens", key, count)
            return 0.0
        count = min(int(count), MAX_COUNT)
        f = food(key)
        if f is None:
            log.info("[SURVIVAL] %s: %s", key, can_eat(key)[1])
            self._say(can_eat(key)[1].capitalize() + ".")
            return 0.0
        self._busy = True
        try:
            added = 0.0
            for _ in range(count):
                added += self._eat_one(f)
            self.eaten += count
        finally:
            self._busy = False
        self._told = min(self._told, self.hunger.state)  # better now: the next worsening is told again
        log.info("[SURVIVAL] ate %d %s: hunger +%g, now %.1f of %g (%s)", count, f.key, added, self.hunger.current,
                 self.hunger.maximum, _STATE_NAMES[self.hunger.state])
        self._say(f"You ate {f.name}. {self.status()}")
        return round(added, 3)

    def _eat_one(self, f: Food) -> float:
        before = self.hunger.current
        if f.meal:                                       # READ Proxy1 [3][4], DR_Hunger [65]
            self.hunger.current = max(self.hunger.current, self.hunger.maximum)
            used = self.cooked.get(f.key)
            if not used and f.looted:                    # READ AddRandomValidIngredients
                used = rolled_ingredients(f, self.rng)
            self._set_meal(f, used)
            self.hunger.buff_from_meal = True
            self.hunger.version += 1
        else:                                            # READ Proxy1 [5], DR_Hunger [64]
            if self.hunger.current <= self.hunger.maximum:
                self.hunger.current = min(self.hunger.maximum, self.hunger.current + f.hunger)
                self.hunger.version += 1
        if f.heals > 0 and self._up():
            self._heal(f.heals)                          # READ Proxy1 [6]: ModifyHealth(HealAmount)
        return self.hunger.current - before

    # --- cooking: which ingredients a meal had ----------------------------------------------------------------
    def heard(self, what: str, facts: dict) -> None:
        """events "craft" with the fact `used` {item: how many} (crafting.py, a hook): remembered for that meal."""
        if what != "craft":
            return
        f = food(facts.get("item") or "")
        used = facts.get("used")
        if f is None or not f.meal or not isinstance(used, dict):
            return
        self.cooked[f.key] = sorted(str(k) for k in used if k in INGREDIENTS or k in DURATION_MULT)
        buff = meal_buff(f, self.cooked[f.key])
        log.info("[SURVIVAL] %s cooked from %s: %.0f min, stats times %.2f", f.key, ", ".join(self.cooked[f.key]) or "nothing known",
                 buff.seconds / 60, buff.mult)

    # --- the meal stats that reach other parts (OURS: the joins; each stat's number is the game's) --------------
    def damage_multi(self, animal: bool = False, head: bool = False) -> float:
        """What the player's damage is multiplied by for one hit, from the meal's stats and the last attack."""
        kind, aimed = self._attack
        multi = 1.0
        if animal:
            multi *= 1.0 + self.stat("DamageIncrease_Animals")           # Pemmican
        if kind == "blow":
            multi *= 1.0 + self.stat("MeleeDamageMulti")                 # Pie
        if head:
            multi *= 1.0 + self.stat("Weapon_HeadshotMulti")             # Pozole
        if kind == "shot" and not aimed:
            multi *= 1.0 + self.stat("DamageIncrease_FireFromHip")       # Omelette
        return multi

    def join(self, combat=None, durability=None) -> list:
        """Hangs the meal stats on the fighting and the wear. -> what was joined. Each thing is hooked once (hooks.py; the
        wear is still wrapped), however many joins there are; the hook asks the newest Survival. Without a meal every
        call does exactly what it did before."""
        done = []
        if combat is not None:
            shots, blows, hits = hooks.on(combat, "fire"), hooks.on(combat, "blow"), hooks.on(combat, "strike")
            if not hits.has("meal"):
                def meal_fire(key, *more, **named):
                    me = getattr(combat, "_meal_owner", None)
                    if me is not None:
                        me._attack = ("shot", bool(named.get("aiming", more[0] if more else False)))

                def meal_blow(*more, **named):
                    me = getattr(combat, "_meal_owner", None)
                    if me is not None:
                        me._attack = ("blow", False)

                def meal_strike(strike, number, damage, *more, **named):
                    me = getattr(combat, "_meal_owner", None)
                    try:
                        if me is not None and me.meal:
                            thing = combat.world.things.get(number)
                            animal = bool(thing is not None and combat._is_creature(thing))
                            damage = damage * me.damage_multi(animal, bool(named.get("head", more[0] if more else False)))
                    except Exception as ex:  # noqa: BLE001 - a meal must never stop a hit
                        log.warning("[SURVIVAL] meal stats not reckoned for a hit: %s: %s", type(ex).__name__, ex)
                    return strike(number, damage, *more, **named)
                # 10 on all three: the meal is the outermost. It must note what kind of attack this is before anybody
                # can stop it (a broken gun, gameplay.py 20), and its share of a hit's damage is reckoned first: the worn
                # stats (equipment.py, 20) and the own animal (gameplay.py, 30) get what the meal made of it.
                shots.add(meal_fire, order=10, name="meal", kind="before")
                # KEPT AS IT WAS, a fault: the weapons were given the bare blow before this list was made (combat.from_env,
                # Combat.joined), so a swing they begin does not pass here; only combat.blow asked by its name does.
                blows.add(meal_blow, order=10, name="meal", kind="before")
                hits.add(meal_strike, order=10, name="meal", kind="around")
                anim = getattr(combat, "anim", None)
                if getattr(anim, "on_shot", None) == shots.base:     # weapons.py was given the bare shot (a fight that made
                    anim.on_shot = shots                             # no list of its own: a stand-in of a test): now the list
                done.append("combat")
            combat._meal_owner = self
        if durability is not None:
            if getattr(durability, "_meal_use", None) is None:
                use = durability._meal_use = durability.use

                def meal_use(*more, **named):
                    me = getattr(durability, "_meal_owner", None)
                    chance = me.stat("ChanceToNotLoseDurability") if me is not None else 0.0     # Biscuits
                    if chance > 0 and me.rng.random() < chance:
                        entity = more[0] if more else named.get("entity")
                        is_broken = getattr(durability, "broken", None)
                        if is_broken is None or not is_broken(entity):   # a broken thing still raises Broken below
                            left = getattr(durability, "left", None)
                            return left(entity) if left is not None else None
                    return use(*more, **named)
                durability.use = meal_use
                done.append("durability")
            durability._meal_owner = self
        return done

    # --- death and coming back -----------------------------------------------------------------------------
    def on_player_died(self) -> None:
        """READ DR_Hunger Proxy1: a player who dies starving gets 10 hunger, once for each death."""
        if self.paid_death:
            return
        self.paid_death = True
        if self.hunger.state == 3:
            self.hunger.current = min(self.hunger.maximum, self.hunger.current + vitals.HUNGER_ON_RESURRECT_IF_STARVING)
            self.hunger.version += 1
            log.info("[SURVIVAL] died starving: hunger is %g when they wake up", self.hunger.current)

    def on_respawn(self) -> None:
        """Awake again. Hunger is NOT refilled (READ: nothing in the scripts does); only the 10 above, if the death
        was not reported. The next death may give it again."""
        if not self.paid_death:
            self.on_player_died()
        self.paid_death = False
        self._hurt_wait = 0.0
        h = self._health()
        self._seen_health = h.current if h is not None else None
        self._told = self.hunger.state

    def on_leave(self) -> None:
        """The player left: READ [20], hunger and the meal stand still (DR_MealBuff PauseWhileOffline)."""
        self.online = False

    def on_join(self) -> None:
        """The player is (back) in the world. Nothing is reset: what they had is what they have."""
        self.online = True
        h = self._health()
        self._seen_health = h.current if h is not None else None
        self._lay = self._lies()

    # --- telling the player --------------------------------------------------------------------------------
    def _say(self, line: str) -> None:
        lines = getattr(self.chat, "lines", None)
        if lines is not None and line:
            lines.append(line)

    def _tell_state(self) -> None:
        state = self.hunger.state
        if state > self._told and state >= 2:            # READ [7][14]: only when it got worse
            self._say("You are starving: you lose health until you eat." if state == 3 else
                      "You are hungry: your health no longer comes back.")       # OURS: the words
            log.info("[SURVIVAL] the player is %s (hunger %.1f)", _STATE_NAMES[state], self.hunger.current)
        self._told = state

    def status(self) -> str:
        """One line for the chat."""
        hg = self.hunger
        text = f"Hunger {hg.current:.0f} of {hg.maximum:.0f} ({_STATE_NAMES[hg.state]})"
        if self.meal:
            f = self._meal_food()
            extra = ", ".join(f"{s} {v:+.3g}" + ("" if s in ACTS else " (not felt here)")
                              for s, v in sorted(self.meal_stats.items()))
            text += f", meal {f.name if f else self.meal} for {max(0.0, self.meal_left) / 60:.0f} more min"
            text += f" [{extra}]" if extra else ""
            text += f", comfort {self.meal_comfort:+.0f} (not felt here)" if self.meal_comfort else ""
        rate = self.health_rate()
        text += f", health {rate:+g} a second" if rate else ""
        return text + "."

    def command(self, text: str) -> str | None:
        """"/hunger" (or "/food") answers with status(); None for any other line."""
        word = (text or "").strip().lower()
        return self.status() if word in ("/hunger", "/food") else None

    # --- saving --------------------------------------------------------------------------------------------
    def dump(self) -> dict:
        """READ [37]: HungerCurrent and BuffFromMeal are what the game saves."""
        out = {"hunger": round(self.hunger.current, 4), "meal": self.meal, "meal_left": round(self.meal_left, 2),
               "eaten": self.eaten, "paid_death": self.paid_death}
        if self.meal_used:
            out["meal_used"] = list(self.meal_used)      # OURS: the game keeps them on the eaten item
        if self.cooked:
            out["cooked"] = {k: list(v) for k, v in sorted(self.cooked.items())}
        return out

    def load(self, data: dict) -> None:
        """Takes back what dump() gave; anything unusable in it is left at what it is now."""
        data = data if isinstance(data, dict) else {}
        value = data.get("hunger")
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value == value:
            self.hunger.current = min(self.hunger.maximum, max(self.hunger.minimum, float(value)))
        meal, left = data.get("meal"), data.get("meal_left")
        if isinstance(meal, str) and meal and food(meal) is not None and food(meal).meal \
                and isinstance(left, (int, float)) and not isinstance(left, bool) and left > 0:
            used = data.get("meal_used")
            self._set_meal(food(meal), [str(k) for k in used] if isinstance(used, list) else None)
            self.meal_left = min(float(left), 24 * 3600.0)
        else:
            self._clear_meal()
        cooked = data.get("cooked")
        if isinstance(cooked, dict):
            self.cooked = {str(k): [str(i) for i in v] for k, v in cooked.items()
                           if isinstance(v, list) and food(str(k)) is not None}
        self.hunger.buff_from_meal = bool(self.meal)
        if isinstance(data.get("eaten"), int) and not isinstance(data.get("eaten"), bool):
            self.eaten = max(0, data["eaten"])
        self.paid_death = bool(data.get("paid_death", False))
        self.hunger.version += 1
        self._told = self.hunger.state

    # --- the game's own food bar: NOT SEEN IN THE GAME (ALTA_SURVIVAL_HUD) ------------------------------------
    def hud_state_number(self) -> int:
        """HungerState to send. In state 0 the bar reads the time left from the buff ENTITY (READ [23]:
        BuffFromMeal.IBuff.WhileActive.TimeRemaining); we have no such entity to send, so during a meal 1 (fed)
        goes out with a full, still value. OURS, a stand-in until a buff entity can be made."""
        return 1 if self.hunger.state == 0 else self.hunger.state

    def hud_chaser(self, frame: int):
        """HungerCurrent as chaser.Chaser (the kind producer.write_variable_scope writes by its write_delta):
        falling at HungerRate towards 0 (READ [61][64]: Chaser(value, HungerRate, 0)); still while a meal is on,
        the player is down or away (READ [20]: WithRate(0))."""
        from .chaser import Chaser
        frame = max(1, int(frame))
        moving = self.online and self._up() and not self.meal and self.hunger.current > self.hunger.minimum
        if moving:
            return Chaser.towards(frame, self.hunger.current, self.hunger.rate, self.hunger.minimum)
        return Chaser.still(frame, self.hunger.current)

    def hud_values(self, netid: int, var_members: int, mode: int, frame: int = 1) -> dict:
        """{member: value} for the DR_Hunger instance (NetId 625) on the player's body; {} unless
        ALTA_SURVIVAL_HUD is on. Simulated mode: HungerState (a number) and HungerCurrent (a chaser).
        Viewed/Remote: the chaser only (HungerState's place there is not pinned down, vitals.py)."""
        if not self.hud or netid != vitals.HUNGER_NETID:
            return {}
        out = self.hunger.send_values(netid, var_members, mode, frame, include_chaser=False)
        for member in out:                                # the one number vitals gives: HungerState
            out[member] = float(self.hud_state_number())
        if mode == vitals.SYNC_SIMULATED:
            masked = var_members == bin(vitals.HUNGER_SIM_MASK).count("1")
            if masked or var_members == vitals.HUNGER_SIM_MEMBERS:
                number = vitals.sim_wire_member if masked else vitals.sim_member
                out[number(vitals.HUNGER_VARS, "HungerCurrent")] = self.hud_chaser(frame)
        elif var_members == vitals.HUNGER_VIEWED_MEMBERS:
            out[vitals.viewed_member(vitals.HUNGER_VIEWED_ORDER, "HungerCurrent")] = self.hud_chaser(frame)
        return out

    def hud_branch_value(self) -> int:
        """The branch bits of DR_Hunger's root that follow from hunger alone (READ, the {bit n} marks):
        0 power [0]; 2 fed [3]; 3 above zero [5]; 5 starving [12]. Bit 1 (meal buff, [1]) is left 0 with the
        state stand-in above. Bits 11..13 (the HUD widget), 14..16 (regeneration) and the interface bits are the
        game's own to work out or not known: left 0. NOT SEEN IN THE GAME."""
        bits = 1
        if self.hunger.current >= self.hunger.low_max:
            bits |= 1 << 2
        elif self.hunger.current > self.hunger.minimum:
            bits |= 1 << 3
        else:
            bits |= 1 << 5
        return bits


def from_env(world=None, chat=None) -> Survival | None:
    """The Survival for this server, or None when ALTA_SURVIVAL is off."""
    if not _on("ALTA_SURVIVAL"):
        return None
    fixed = switches.text("ALTA_SURVIVAL_MEAL_SECONDS").strip()
    s = Survival(world, chat, hud=_on("ALTA_SURVIVAL_HUD"),
                 meal_seconds=_number("ALTA_SURVIVAL_MEAL_SECONDS", MEAL_SECONDS) if fixed else None,
                 starve_floor=_number("ALTA_SURVIVAL_STARVE_FLOOR", 0.0))
    global _listener
    try:                                                 # which ingredients a cooked meal had (the "craft" event)
        from . import events
        if _listener is not None:
            events.forget(_listener)
        _listener = s.heard
        events.listen(_listener, "craft")
    except Exception as ex:  # noqa: BLE001 - eating works without it
        log.warning("[SURVIVAL] cooked meals are not followed: %s: %s", type(ex).__name__, ex)
    start = switches.text("ALTA_SURVIVAL_START").strip()            # a test switch: begin at this hunger
    if start:
        s.load({"hunger": _number("ALTA_SURVIVAL_START", vitals.HUNGER_STARTING)})
    log.info("[SURVIVAL] on: %s%s", s.status(), " (food bar values on: NOT SEEN IN THE GAME)" if s.hud else "")
    return s
