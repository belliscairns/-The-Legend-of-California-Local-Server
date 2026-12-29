"""Learning recipes: a schematic or pattern is read once, and only then its recipe can be made (ALTA_LEARN=1; off without it).

Off (the default) nothing here does anything: every hook function below gives back what it was given, no recipe is locked,
a right click on a scroll says what it said before, no byte to the game changes.
SEEN with ALTA_LEARN=1 and ALTA_LEARN_WINDOW=known in hidden runs 20261224-121039, 121315, 121639: the scroll goes, the chat line and the
banner say it, the crafting window lists the recipe as NEW, and it is known after leaving and joining again.

The rules are the game's own. "reader" = emulator_out/swarm4/game-side/reader/out/.

READ, reader/DR_Component_CraftingManager.txt, RootScript action [44] Func_IsRecipeUnlocked (and [45], [29], Proxy [5]):
    if recipe.Unlock.UnlockedByOtherMeans:
        known = recipe in crafter.IProgression.Data.CraftingManager.IRecipeManager.UnlockedRecipes
                or in one of the station's own recipe managers, or one of the player's unlocks names it
    else:
        known = crafter.IProgression.Data.Tier >= recipe.Unlock.Tier
  A craft of a recipe that is not known is refused by the server too (InvalidRecipe). data/trade.json has both facts for
  each recipe: "learned" (UnlockedByOtherMeans) and "tier" (emulator_out/swarm4/trade/make_trade.py, line 80).
READ, reader/DR_Component_ProgressionRedirector_Player.txt line 16: for a player CraftingManager is the PARTY entity (the
  company). DR_Party.txt state [8] gives the party a DR_Component_RecipeManager. So a recipe is learned for the company.
READ, reader/DR_Component_RecipeManager.txt: script 1489, variable 0 UnlockedRecipes = {recipe: {quality: true}}, SAVED
  (state [2]). UnlockRecipes (Proxy0) adds what is new, "teaches all lower qualities" of that recipe, and for each new one
  tells the trigger CRD_Learn with the item the recipe makes, unless the recipe says SuppressLearnCredit.
READ, reader/DR_CraftingRecipeItem.txt and DR_Component_CraftingRecipeItem.txt: a scroll (171 items, kind "recipe scroll")
  is one to a slot and has the game's ITF_IUsable with the verb "Learn". Its Use (Proxy0):
    [1]  the recipe = the one of its AdditionalQualityRecipes whose quality is the scroll's own, else its Recipe
    [6]  it is known already: the player reads "already known" and the scroll stays
    [14] else the scroll is taken out of its slot (not when DoNotConsumeOnUse), then
    [13] UnlockRecipes(that recipe + AdditionalRecipesUnlocked), [3] the player reads the learn message
  How the click reaches it: a right click is ItemContainer_RequestPrimaryAction {Instigator, Slot} (item_moves.py answers
  it), the container runs the player's first command for that item (DR_Component_ItemContainer [38]); "use" is the
  command with priority 60 after equip 40 and place 50 (DR_Component_PlayerCommands, RootScript_UseGenerator).
READ, emulator_out/ghidra/out/step6/r0catalog/catalog.json (ITF_ICraftingRecipeItem of each scroll): which recipe a scroll
  teaches. 115 of 171 are named like their recipe; the other 56 are OTHER_NAME. 20 have three quality recipes (QUALITY),
  one teaches a second recipe (ALSO). MEASURED: 208 of the 232 recipes they teach are in data/trade.json; the other 24
  are furniture and buildings this server has no recipe for (they are learned and kept all the same).
READ, reader/all_DCR.txt: six things that are no scrolls teach a recipe when "examined" and are NOT used up (EXAMINE; their
  part is DCR_CraftingRecipeItem_ExamineToLern, DoNotConsumeOnUse true).
READ, the other ways the game unlocks a recipe, none of which this server has: a station's upgrade teaches the station
  (DR_Worker_UpgradeableLearnCraftingRecipes; STATION_TEACHES), a piece of kitchen furniture in the house provides
  recipes to the stove (ITF_IRecipeProvider, all_DCR.txt lines 18444 and 18499: the Dutch oven two, the molcajete
  food_preserves; PROVIDED), and a company with a land claim gets workbench_cabin (DR_Party [43]).

OURS:
  * a recipe marked "learned" that NO item teaches (22 in data/trade.json: the thirteen of the station upgrades, the two
    of the Dutch oven, workbench_cabin and six whose source was not found) stays open, as before. Else switching this
    on would lock them for good. For the same reason food_preserves stays open: the game gives it to a stove with a
    molcajete in the house, which this server has not, and its scroll is in no shop, chest or reward (PROVIDED);
  * four recipes (NO_SOURCE) have a scroll that is in no table, shop or reward of the game's data (MEASURED: the test looks):
    ladder, kitchen_mill, the repelling bait and the glider with the vertical boost. They are open from their own tier on
    (2, 3, 4, 4), else nobody could ever make them. Reading one that /give brought still counts;
  * AN OLD SAVE KEEPS EVERYTHING. A character that was saved before recipes had to be learned could make every recipe, and
    the save does not say what he made. So he keeps them all (`open`, saved with the rest); what he reads from then on
    still uses up the scroll and counts for Higher Learning. "/recipes learn forget" takes that away. See old_save();
  * ALTA_LEARN=open is that for everybody: scrolls are read, used up, counted and kept, and nothing is locked. What was
    played that way stays open when the switch goes to 1 later, for the same reason;
  * every shop has on its fixed shelves also the plans that its own table has for the first and the second tier. READ: the
    general store sells the crude fishing pole's plan at the first tier only (shops.py raises every shop to the second), and
    gun, clothing and general stores and stables sell their second-tier plans at the second tier only. MEASURED over 291 of
    the map's player starts: 136 have no general store in a first-tier area, 21 no gun store and 22 no clothing store below
    the third tier; the coast, where the server starts, has them all;
  * a recipe counts for the challenges once, also when "/recipes learn forget" took it away and it is read again (`counted`);
  * a recipe that is open by tier (not "learned") is never opened by reading: the game asks only the tier for it
    ([44], the last line). Four scrolls teach such a recipe (stew, roast, flapjacks, empanadas);
  * with no tier keeper (ALTA_PROGRESSION off) the tier rule is not applied; with one it is the game's rule;
  * the lines the player reads (the game's own texts are in a string table that was not read);
  * the server has one company, so one set of known recipes, kept under the name "" (`who`). It is saved with the other
    progression (progress_save.py, part "learning") and never holds a player's name;
  * items have no quality on this server, so a scroll is read as "common" and the uncommon, rare and epic recipes of the
    twenty QUALITY scrolls stay locked ("/learn all" opens them, as the game's own console command does).

  ALTA_LEARN=1          on: what is not known cannot be made
  ALTA_LEARN=open       scrolls can be read and count, nothing is locked
  ALTA_LEARN_WINDOW=1   also leave what is not known out of the list the game's own crafting window is sent (window_state)
  ALTA_LEARN_WINDOW=known   tell the game itself what is known and the company's tier: it marks the rest as locked
                        (learn_window.py)
  ALTA_LEARN_SOUND=1    the game's own sound when a recipe is learned (AAE_UI_Alert_Generic_Positive, with the "Learned" text). Needs
                        ALTA_SOUNDS=1. NEVER SENT at this moment; the sound and its helper are those of a place found (discovery.py, SEEN)

Events: tells "learn" (item, recipe, quality, source, count 1) once for each recipe that is new, for challenges.py
(CRD_Learn). Listens to "reward" for recipes a reward names. What is learned is said in the chat and on the big banner in
the middle of the screen, where hud_status.py shows it (ALTA_HUD_STATUS=banner); its texts are the numbers 14000 to 14049."""
from __future__ import annotations

import logging
import os

from . import events
from .. import switches

log = logging.getLogger("ds.learning")

SWITCH, WINDOW_SWITCH, SOUND_SWITCH = "ALTA_LEARN", "ALTA_LEARN_WINDOW", "ALTA_LEARN_SOUND"
# READ, reader/DR_Component_CraftingRecipeItem.txt part Proxy0 action [3]: the learn message has StyleOverride SoundInitial
# Play_UI_Alert_Generic_Positive. That event's sound in data/sounds.json is this one (number 3679 of the dictionary).
LEARN_SOUND = "AAE_UI_Alert_Generic_Positive"
PART = "learning"                                        # its name in progress_save.py and progression.py
VERSION = 1                                              # of what dump() gives (OURS)
SCROLL = "crafting_recipe_"                              # how the keys of the 171 scrolls begin (data/item_catalog.json)
QUALITIES = ("common", "uncommon", "rare", "epic", "legendary")      # READ: STUI_EQuality_*, Value 0 to 4
MANAGER, VALID_RECIPES = 356, 11                         # DR_Component_CraftingManager, its variable ValidRecipes (Simulated)

# A scroll's name without SCROLL -> the recipe it teaches, where the two differ. READ: catalog.json, see above.
OTHER_NAME = {
    "ammo_fishing_bait_basic": "fishing_bait_basic", "ammo_fishing_bait_improved": "fishing_bait_improved",
    "ammo_fishing_bait_premium": "fishing_bait_premium", "ammo_fishing_bait_signature_custom": "fishing_bait_signature_custom",
    "ammo_fishing_bait_signature_repelling": "fishing_bait_signature_repelling", "backpack_large": "backpack_upgrade_t3",
    "bolt_action_rifle": "bolt_rifle", "bone_tomahawk": "tomahawk_t1", "bow_recurve": "recurve_bow",
    "da_revolver": "darevolver", "double_barrel_shotgun": "shotgun", "hat_mining_hat": "hat_mining_cap_t3",
    "iron_tomahawk": "tomahawk_t2", "lantern_placed": "lantern", "lever_action_rifle": "rifle",
    "lumber_mill": "building_lumber_mill", "mine": "building_mine_entrance", "sa_pistol": "pistol",
    "stables": "building_stables", "stamp_mill": "processing_stations_stamp_mill", "storage_shed": "building_storage_shed",
    "trading_post": "building_trading_post", "workshop": "building_workshop",
    "weapon_mod_bolt_action_rifle_greased_bolt": "weapon_mod_rifle_bolt_greased_bolt",
    "weapon_mod_bolt_action_rifle_light_scope": "weapon_mod_rifle_bolt_light_scope",
    "weapon_mod_bolt_action_rifle_light_stock": "weapon_mod_rifle_bolt_light_stock",
    "weapon_mod_bolt_action_rifle_long_ammo_tube": "weapon_mod_rifle_bolt_large_ammo_tube",
    "weapon_mod_bolt_action_rifle_power_stock": "weapon_mod_rifle_bolt_power_stock",
    "weapon_mod_da_pistol_counterweight": "weapon_mod_dapistol_counterweight",
    "weapon_mod_da_pistol_large_caliber": "weapon_mod_dapistol_large_caliber",
    "weapon_mod_da_pistol_light_stock": "weapon_mod_dapistol_light_stock",
    "weapon_mod_da_pistol_long_barrel": "weapon_mod_dapistol_long_barrel",
    "weapon_mod_da_pistol_speed_loader": "weapon_mod_dapistol_speed_loader",
    "weapon_mod_db_shotgun_choke": "weapon_mod_shotgun_choke",
    "weapon_mod_db_shotgun_custom_grip": "weapon_mod_shotgun_custom_grip",
    "weapon_mod_db_shotgun_light_stock": "weapon_mod_shotgun_light_stock",
    "weapon_mod_db_shotgun_linked_hammers": "weapon_mod_shotgun_linked_hammers",
    "weapon_mod_db_shotgun_sawed_off": "weapon_mod_shotgun_sawed_off",
    "weapon_mod_db_shotgun_shell_ejector": "weapon_mod_shotgun_shell_ejector",
    "weapon_mod_lever_action_rifle_fast_lever": "weapon_mod_rifle_fast_lever",
    "weapon_mod_lever_action_rifle_light_stock": "weapon_mod_rifle_light_stock",
    "weapon_mod_lever_action_rifle_long_ammo_tube": "weapon_mod_rifle_long_ammo_tube",
    "weapon_mod_lever_action_rifle_long_barrel": "weapon_mod_rifle_long_barrel",
    "weapon_mod_lever_action_rifle_scope": "weapon_mod_rifle_scope",
    "weapon_mod_lever_action_rifle_speed_loader": "weapon_mod_rifle_speed_loader",
    "weapon_mod_lever_action_rifle_spring_lever": "weapon_mod_rifle_spring_lever",
    "weapon_mod_pump_shotgun_choke": "weapon_mod_shotgun_pump_choke",
    "weapon_mod_pump_shotgun_light_stock": "weapon_mod_shotgun_pump_light_stock",
    "weapon_mod_pump_shotgun_long_ammo_tube": "weapon_mod_shotgun_pump_large_ammo_tube",
    "weapon_mod_pump_shotgun_slugs": "weapon_mod_shotgun_pump_slugs",
    "weapon_mod_pump_shotgun_snap_port": "weapon_mod_shotgun_pump_snap_port",
    "weapon_mod_sa_pistol_large_cylinder": "weapon_mod_sapistol_large_cylinder",
    "weapon_mod_sa_pistol_long_barrel": "weapon_mod_sapistol_long_barrel",
    "weapon_mod_sa_pistol_polished_cylinder": "weapon_mod_sapistol_polished_cylinder",
    "weapon_mod_sa_pistol_quick_draw_grip": "weapon_mod_sapistol_quick_draw_grip",
    "weapon_mod_sa_pistol_quick_hammer": "weapon_mod_sapistol_quick_hammer",
}
# Scrolls with AdditionalQualityRecipes: the recipe's name + "_uncommon", "_rare", "_epic" (MEASURED: so for all twenty).
QUALITY = frozenset({"axe_t4", "bolt_action_rifle", "boots_t4", "bow_recurve", "carbine_repeater", "coat_t4", "da_revolver",
                     "double_barrel_shotgun", "fishing_pole_t4", "glider_t4", "gloves_t4", "hat_t4", "lever_action_rifle",
                     "pants_t4", "pickaxe_t4", "pump_shotgun", "sa_pistol", "saddle_t4", "shirt_t4", "skinning_knife_t4"})
ALSO = {"piano": ("piano_bench",)}                       # AdditionalRecipesUnlocked: the one scroll that has it
# Things that teach when examined and stay (item key -> recipe). READ: all_DCR.txt, the six parts built on ...ExamineToLern.
EXAMINE = {"horn_great_bison": "great_bison_revolver", "albino_bear_hide": "coat_albino_bear",
           "black_panther_hide": "shirt_black_panther", "nightfang_hide": "coat_dire_wolf",
           "white_stag_hide": "white_stag_spear", "trophy_head_brown_bear": "hat_bear_hat"}
# What a station's upgrades teach the station itself (READ: all_DCR.txt, CraftingRecipesToLearn). Not used for locking: the
# server has no station upgrades, see OURS. Whoever builds them can call learn_recipes(STATION_TEACHES[...], source="station").
STATION_TEACHES = {
    "industrial_furnace": ("metal_silver_bar", "metal_gold_bar", "metal_tin_bar", "metal_bronze"),
    "kiln": ("glass_glass_fragment", "fire_coke"),
    "stamp_mill": ("crush_stone_t2", "crush_stone_t3", "crush_pure_iron_ore", "crush_stone_t4"),
    "tanning_rack_large": ("tanning_leather_t3", "tanning_leather_t4", "tanning_condition_leather_t4"),
}
# What a piece of kitchen furniture gives the stove it stands with (READ: all_DCR.txt, ITF_IRecipeProvider RecipesIn of
# DCR_Furniture_DutchOven and DCR_Furniture_Molcajete). The server has no such thing, so these stay open, see OURS.
PROVIDED = {"dutch_oven": ("animal_fat", "ingredient_syrup"), "molcajete": ("food_preserves",)}
_PROVIDED = frozenset(r for rs in PROVIDED.values() for r in rs)
# A scroll exists and nothing in the game's data gives it: no loot table, no shop, no reward (MEASURED 24 December 2026).
NO_SOURCE = frozenset({"fishing_bait_signature_repelling", "glider_legendary_vertical_boost", "kitchen_mill", "ladder"})
NO_CREDIT = frozenset({"workbench_cabin", "sign_01"})   # Unlock.SuppressLearnCredit (READ: all_STUI.txt): no CRD_Learn


class Refused(ValueError):
    """It cannot be done, and nothing was changed. The sentence is for the player."""


def _refused(text: str) -> Exception:
    """trade.Refused when that module is there (crafting.py and the chat commands catch that one), else our own."""
    try:
        from .trade import Refused as other
    except Exception:  # noqa: BLE001 - a test without the trade lists
        other = Refused
    return other(text)


def _on(text: str) -> bool:
    return switches.is_on(text)


def locks_nothing() -> bool:
    """ALTA_LEARN=open: scrolls are read and count, and everything can be made all the same."""
    return switches.text(SWITCH).strip().lower() == "open"


def enabled() -> bool:
    """Scrolls can be read: ALTA_LEARN=1 or =open."""
    return _on(switches.text(SWITCH)) or locks_nothing()


# --- the banner: what the player notices --------------------------------------------------------------------------
TEXT_FIRST, TEXT_LAST = 14000, 14049                     # project-status/05-entity-sync/ANNOUNCING_NUMBERS.md
LEARNED = "New recipe learned"                           # the text of TEXT_FIRST, for when no number is left


def _small_line() -> bool:
    """The texts of the big message are small lines under the compass (red_message.small). Never raises."""
    try:
        from . import red_message
        return bool(red_message.small())
    except Exception:  # noqa: BLE001 - then it is the banner, which waits for the windows
        return False


def banner(text: str) -> bool:
    """The big text in the middle of the screen (hud_status.py). -> it will be shown. Each text has its own number for as
    long as the server runs, out of our own fifty, so that the banner's other texts do not run out of theirs."""
    try:
        from . import hud_status, producer
        part = hud_status._now
        if part is None:
            return False
        text, numbers = hud_status.plain(text), hud_status._numbers
        if text not in numbers:
            ours = range(TEXT_FIRST, TEXT_LAST + 1)
            if LEARNED not in numbers and TEXT_FIRST not in producer.ANNOUNCED:
                numbers[LEARNED] = TEXT_FIRST
            free = next((n for n in ours if n != TEXT_FIRST and n not in producer.ANNOUNCED and n not in numbers.values()), None)
            if free is None:
                text = LEARNED
            else:
                numbers[text] = free
        return text in numbers and bool(part.say(text))
    except Exception as ex:  # noqa: BLE001 - it is learned all the same, and the chat says so
        log.warning("[LEARN] no banner: %s: %s", type(ex).__name__, ex)
        return False


def quality_number(quality) -> int:
    """0 to 4 for "common" to "legendary", a number, or STUI_EQuality_Rare. Raises ValueError for anything else."""
    if isinstance(quality, bool):
        raise ValueError(f"{quality!r} is no quality")
    if isinstance(quality, (int, float)) and quality == int(quality) and 0 <= quality < len(QUALITIES):
        return int(quality)
    word = str(quality or "common").rsplit("_", 1)[-1].strip().lower()
    if word not in QUALITIES:
        raise ValueError(f"{quality!r} is no quality; there are {', '.join(QUALITIES)}")
    return QUALITIES.index(word)


def teacher(key: str, quality=0) -> tuple[tuple, bool] | None:
    """What reading this item teaches: ((the recipe, then the additional ones), is the item used up); None: it teaches
    nothing. The recipe of a QUALITY scroll is the one of the scroll's own quality when there is one (READ: Use [1])."""
    if key in EXAMINE:
        return (EXAMINE[key],), False
    if not isinstance(key, str) or not key.startswith(SCROLL) or len(key) == len(SCROLL):
        return None
    short = key[len(SCROLL):]
    recipe, q = OTHER_NAME.get(short, short), quality_number(quality)
    if short in QUALITY and 1 <= q <= 3:                 # there is no legendary recipe: FirstOrDefault falls back to Recipe
        recipe = f"{recipe}_{QUALITIES[q]}"
    return (recipe, *ALSO.get(short, ())), True


class Learning:
    """One for each join. `recipes` {key: row of data/trade.json}, `scrolls` the keys of all teaching items and `name`
    (key -> the name in the game) are read from the server's lists when they are not given (a test gives them).
    `say(text)` puts a line in the chat; `tier()` gives the company's tier or None; `changed()` sends the backpack again."""

    def __init__(self, say=None, tier=None, changed=None, recipes: dict | None = None, scrolls=None, name=None) -> None:
        self._say, self._tier, self.changed = say, tier, changed
        self._recipes, self._scrolls, self._name = recipes, scrolls, name
        self.books: dict[str, dict[str, int]] = {}       # who -> {recipe: the highest quality learned, 0 to 4}
        self.counted: dict[str, dict[str, int]] = {}     # who -> {recipe: the highest quality that was told as "learn"}
        self.open: set[str] = set()                      # who can make everything: an old save, or played with "open"
        self.not_ours = None                             # a saved form this server cannot read: it goes back as it was
        self.panels = self.world = None                  # set by from_env: the banner waits until the windows are closed
        self._taught_by: dict[str, list] | None = None   # recipe -> the items that teach it

    # -- the lists --
    def recipes(self) -> dict:
        if self._recipes is None:
            from .trade import data
            self._recipes = data()["recipes"]
        return self._recipes

    def scrolls(self) -> list:
        """Every item that teaches something: the scrolls of the item list, and the six that are examined."""
        if self._scrolls is None:
            try:
                from . import item_catalog
                rows = item_catalog.rows()
            except Exception as ex:  # noqa: BLE001 - without the list nothing can be given either
                log.warning("[LEARN] the item list cannot be read (%s): no recipe is locked", type(ex).__name__)
                rows = {}
            self._scrolls = sorted(k for k, r in rows.items() if k.startswith(SCROLL) and r.get("kind") == "recipe scroll"
                                   or k in EXAMINE)
        return list(self._scrolls)

    def name(self, key: str) -> str:
        """The name in the game. A scroll has none in the item list (the game makes it from what the recipe makes, READ:
        DR_CraftingRecipeItem [2] GetCraftingRecipeItemDisplayInfo; the words were not read): "Recipe: Rugged Axe", OURS."""
        if self._name is not None:
            return self._name(key)
        try:
            from . import item_catalog
            from .trade import name_of
            if key.startswith(SCROLL) and not item_catalog.rows().get(key, {}).get("name") and teacher(key):
                return "Recipe: " + self.made_by(teacher(key)[0][0])
            return name_of(key)
        except Exception:  # noqa: BLE001
            return key.replace("_", " ")

    def made_by(self, recipe: str) -> str:
        """The name of what the recipe makes; of the recipe itself when the server has no such recipe."""
        row = self.recipes().get(recipe)
        return self.name(row["item"]) if row and row.get("item") else recipe.replace("_", " ").capitalize()

    def taught_by(self, recipe: str) -> list:
        """The items that teach this recipe; [] when none does."""
        if self._taught_by is None:
            found: dict[str, list] = {}
            for key in self.scrolls():
                for q in range(4):
                    for r in (teacher(key, q) or ((), False))[0]:
                        if key not in found.setdefault(r, []):
                            found[r].append(key)
            self._taught_by = found
        return list(self._taught_by.get(recipe, ()))

    def tier(self) -> int | None:
        try:
            value = self._tier() if callable(self._tier) else getattr(self._tier, "tier", None)
            return None if value is None else int(value)
        except Exception:  # noqa: BLE001 - a keeper that cannot answer locks nothing
            return None

    # -- what is known --
    def book(self, who: str = "") -> dict:
        return self.books.setdefault(who, {})

    def is_open(self, who: str = "") -> bool:
        """Nothing is locked for this one: an old save, or ALTA_LEARN=open."""
        return who in self.open or locks_nothing()

    def needs_scroll(self, recipe: str) -> bool:
        """The game marks it "unlocked by other means" AND an item teaches it. See OURS for the ones nothing teaches."""
        row = self.recipes().get(recipe)
        return bool(row and row.get("learned") and recipe not in _PROVIDED | NO_SOURCE and self.taught_by(recipe))

    def missing(self, recipe: str, who: str = "") -> str:
        """"" when the recipe can be made by this player's company; else what is missing, in a few words."""
        row = self.recipes().get(recipe)
        if row is None or self.is_open(who):
            return ""                                    # no recipe of ours: crafting.py says so itself
        if row.get("learned"):
            if recipe in self.book(who):
                return ""                                # learned: the game asks nothing more (READ: [44], the first branch)
            from . import station_work                   # ALTA_STATION_WORK=learn: what an upgrade or the kitchen brings; "" without it
            if why := station_work.why_locked(recipe):
                return why
            by = self.taught_by(recipe)
            if not by or recipe in _PROVIDED:
                return ""                                # OURS: nothing teaches it here, so it stays open
            if recipe not in NO_SOURCE:                  # OURS: a scroll nobody can find, so the recipe goes by the tier
                return ("examine " if by[0] in EXAMINE else "read ") + self.name(by[0])
        tier, need = self.tier(), int(row.get("tier") or 0)
        return f"a company of tier {need} (yours is tier {tier})" if tier is not None and tier < need else ""

    def why_not(self, recipe: str, who: str = "") -> str:
        """"" when it can be made; else the reason as a sentence for the player."""
        what = self.missing(recipe, who)
        if not what:
            return ""
        if what.startswith("needs "):
            return f"{self.made_by(recipe)} {what}"
        if what.startswith("a company"):
            return f"{self.made_by(recipe)} needs {what}"
        return (f"you have not learned to make {self.made_by(recipe)}: {what}"
                + (" (/recipes learn does it)" if what.startswith("examine") else " (a trader, a chest or a reward has it; /recipes learn reads it)"))

    def known(self, recipe: str, who: str = "") -> bool:
        return not self.why_not(recipe, who)

    def filter(self, recipes: dict, who: str = "") -> dict:
        """The ones of {key: row} that are known. What the crafting list and /craft show."""
        return {k: r for k, r in recipes.items() if self.known(k, who)}

    def check(self, recipe: str, who: str = "") -> None:
        why = self.why_not(recipe, who)
        if why:
            raise _refused(why)

    # -- learning --
    def learn_recipes(self, keys, quality=0, source: str = "", who: str = "", credit: bool = True) -> list:
        """The game's UnlockRecipes: -> the ones that are new (at this quality). Each new one is told as "learn"."""
        q, book, new = quality_number(quality), self.book(who), []
        for key in keys:
            if not isinstance(key, str) or not key or book.get(key, -1) >= q:
                continue
            first = key not in book
            book[key] = q                                # "teach all lower qualities": the highest stands for them
            new.append(key)
            log.info("[LEARN] %s is learned (%s%s)", key, QUALITIES[q], f", from {source}" if source else "")
            counted = self.counted.setdefault(who, {})
            if credit and key not in NO_CREDIT and counted.get(key, -1) < q:       # after "forget" it does not count again
                counted[key] = q
                row = self.recipes().get(key) or {}
                events.tell("learn", item=row.get("item", ""), recipe=key, quality=QUALITIES[q], source=source, count=1,
                            first=first)
        if new and credit:
            self.show("Learned: " + ", ".join(dict.fromkeys(self.made_by(k) for k in new)))
        if new and callable(self.changed):               # the backpack lost a scroll, and the window's list may be longer now
            try:
                self.changed()
            except Exception as ex:  # noqa: BLE001 - it is learned all the same
                log.warning("[LEARN] the game was not told again: %s: %s", type(ex).__name__, ex)
        return new

    def learn(self, item: str, bag=None, slot: int | None = None, quality=0, who: str = "") -> str:
        """Reads one teaching item: -> the line for the player. With `bag` the item has to be in it (in `slot`, or in the
        first slot that has it) and a scroll is used up. Raises Refused and changes nothing."""
        from . import station_work                       # ALTA_STATION_WORK=scrolls: a Rare scroll teaches the Rare recipe; 0 without it
        quality = quality or station_work.scroll_quality(item, bag, self.book(who))
        found, scrolls = teacher(item, quality), self.scrolls()
        if found is None or (scrolls and item not in scrolls):       # no item list at all: the name alone decides
            raise _refused(f"{self.name(item)} teaches nothing")
        keys, used_up = found
        if bag is not None:
            if slot is None:
                slot = next((n for n, stack in sorted(bag.slots.items()) if stack[1] == item), None)
            if slot is None or slot not in bag.slots or bag.slots[slot][1] != item:
                raise _refused(f"you have no {self.name(item)}")
        if keys[0] in self.book(who):                    # READ [6]: only the scroll's own recipe is asked, at any quality
            raise _refused(f"you know how to make {self.made_by(keys[0])} already" + (": the recipe stays in your backpack"
                                                                                      if used_up and bag is not None else ""))
        from . import lawless_marks                      # ALTA_LAWLESS_ITEMS, READ action 9: "NoLearnInPvP"
        if bag is not None and (why := lawless_marks.no_learning(bag.slots[slot][0])):
            raise _refused(why)
        if bag is not None and used_up:                  # READ [14] then [13]: first out of the slot, then learned
            entity, key, there = bag.slots[slot]
            if there > 1:
                bag.slots[slot] = (entity, key, there - 1)
            else:
                del bag.slots[slot]
                getattr(bag, "locked", set()).discard(slot)
            station_work.scroll_read(item, quality)
        new = self.learn_recipes(keys, quality, source=item, who=who)
        q = quality_number(quality)
        what = " and ".join(self.made_by(k) for k in (new or keys[:1]))
        return f"You learned to make {what}{f' ({QUALITIES[q]})' if q else ''}." + self._where(keys[0])

    def _where(self, recipe: str) -> str:
        row = self.recipes().get(recipe)
        if row is None:
            return " This server has no recipe for it yet."
        try:
            from .crafting import TESTS, station_name
            at = [("by hand" if b == "hand" else "at " + station_name(b)) for b in row.get("by", ()) if not b.startswith(TESTS)]
        except Exception:  # noqa: BLE001 - a test without the trade lists
            at = [("by hand" if b == "hand" else "at " + b.replace("_", " ")) for b in row.get("by", ())]
        return f" Made {' or '.join(dict.fromkeys(at))}." if at else ""

    def say(self, text: str) -> None:
        if callable(self._say):
            try:
                self._say(text)
            except Exception as ex:  # noqa: BLE001 - a line that cannot be said must not undo what was learned
                log.warning("[LEARN] not said (%s: %s): %s", type(ex).__name__, ex, text)
        else:
            log.info("[LEARN] %s", text)

    def show(self, text: str, tries: int = 240) -> None:
        """The banner. It lies BEHIND the open windows (SEEN, run 20261224-121039), and a scroll is read with the backpack open: so
        it comes when they are closed, within two minutes. The chat line and the crafting window's NEW come at once.
        The SMALL LINE (ALTA_SMALL_LINES with ALTA_RED_LINE=own) does not wait: it is no banner but the game's system message, and that
        is what the game itself plays at the moment a scroll is used, so with the backpack open (READ, reader/
        DR_Component_CraftingRecipeItem.txt part Proxy0 action [3]: ISystemMsg PlaySystemMessage to the one who used it, type
        STUI_ESystemMsgType_CustomizationUnlock, the type banner_rules.py gives this text). MEASURED 28 December 2026, run
        respond-20261228-154851: read at 16:19:08.749 with the backpack open, the line came at 16:19:10.232, 0.2 s after the windows
        closed, and with the chat off nothing on the screen said it was learned in between (note 78). The refusals of a click in the
        backpack are lines of the same widget and never waited (red_message.py). Where it stands: with a window open in the place ABOVE the
        windows (banner_rules.kind_of), because the place of the game's own type lies behind them. NOT SEEN: this line with the backpack open."""
        later, there = getattr(self.world, "at", None), getattr(self.panels, "open", None)
        if there and callable(later) and tries > 0 and not _small_line():
            later(self.world.clock + 0.5, lambda: self.show(text, tries - 1))
        elif now() is self:                              # still the join this was made for
            if banner(text) and switches.on(SOUND_SWITCH):
                from . import sound
                sound.play(self.world, LEARN_SOUND)      # never raises; says nothing without ALTA_SOUNDS

    def use(self, bag, slot: int, who: str = "") -> str | None:
        """A right click on a teaching item (item_moves.use). Says the line itself. -> what was done, for the log, when the
        backpack changed or something was learned; None when nothing changed. Never raises a refusal."""
        item = bag.slots[slot][1]
        try:
            self.say(self.learn(item, bag, slot, who=who))
        except ValueError as ex:                         # ours or trade's Refused
            self.say(str(ex)[:1].upper() + str(ex)[1:] + ".")
            from . import red_message                    # ALTA_RED_MESSAGES
            red_message.refused(ex)
            return None
        return f"{item} in slot {slot} was read"

    def on_event(self, what: str, facts: dict) -> None:
        """A reward that names recipes (rewards.py, "recipes"): they are learned when it is handed over. Never raises."""
        try:
            if what != "reward" or facts.get("way") != "now":
                return
            keys = [k for k in (facts.get("reward") or {}).get("recipes") or () if k in self.recipes()]
            new = self.learn_recipes(keys, source="reward")
            if new:
                self.say("You learned to make " + ", ".join(self.made_by(k) for k in new) + ".")
        except Exception:  # noqa: BLE001 - a counting fault must not stop a reward
            log.exception("[LEARN] a reward's recipes could not be learned: %r", facts)

    # -- the chat --
    def teachers_in(self, bag) -> dict:
        """{item: its first slot} of what in the backpack teaches something."""
        have: dict[str, int] = {}
        for n, stack in sorted(getattr(bag, "slots", {}).items()):
            if stack[1] in self.scrolls() and teacher(stack[1]) is not None:
                have.setdefault(stack[1], n)
        return have

    def command(self, rest: str, bag=None, who: str = "") -> str:
        """/recipes learn: what in the backpack can be read. /learn <name>: reads it. /learn all: every recipe (a test, as the
        game's own console command DR_Player_ConsoleCommands [465]). /learn forget: all of it gone again (a test)."""
        word = " ".join(rest.lower().replace("_", " ").split())
        if word == "all":
            keys = sorted({r for key in self.scrolls() for q in range(4) for r in (teacher(key, q) or ((), 0))[0]})
            new = [k for k in keys if k not in self.book(who)]
            self.learn_recipes(keys, 3, source="/recipes learn all", who=who, credit=False)
            return f"Learned {len(new)} recipes; {len(self.book(who))} are known now. Challenges did not count them."
        if word == "forget":
            n = len(self.book(who))
            self.books[who] = {}
            was_open = who in self.open
            self.open.discard(who)
            if callable(self.changed):
                self.changed()                           # the crafting window shows them as locked again
            return f"Forgot {n} recipes." + (" What needs a schematic is locked from now on." if was_open and not locks_nothing() else "")
        have = self.teachers_in(bag) if bag is not None else {}
        if not word:
            if not have:
                return (f"Nothing in your backpack teaches a recipe. You know {len(self.book(who))} learned recipes; "
                        "/recipes learned lists them, /recipes locked what is still to learn here.")
            return "You can read: " + ", ".join(self.name(k) for k in have) + ". /recipes learn <name> reads one."
        if not have:
            raise _refused("nothing in your backpack teaches a recipe")
        item = self._pick(word, have)
        return self.learn(item, bag, have[item], who=who)

    def _pick(self, word: str, have: dict) -> str:
        names = {k: (k.replace("_", " "), k[len(SCROLL):].replace("_", " ") if k.startswith(SCROLL) else "", self.name(k).lower(),
                     self.made_by(teacher(k)[0][0]).lower()) for k in have}
        for fits in (lambda n: word in n, lambda n: any(word in x for x in n),
                     lambda n: any(all(w in x for w in word.split()) for x in n)):
            found = [k for k in have if fits(names[k])]
            if len(found) == 1:
                return found[0]
            if found:
                raise _refused(f"{word!r} can be " + ", ".join(sorted(self.name(k) + f" ({k})" for k in found)[:8]))
        raise _refused(f"nothing in your backpack that teaches is called {word!r}")

    def recipes_command(self, rest: str, here: dict | None = None, who: str = "") -> str | None:
        """/recipes learned, /recipes locked and /recipes locked <part of a name>; None for anything else (the caller's
        own list then). `here`: the recipes of where the player stands, before filtering, or None: all. A name asks all."""
        word, _, part = " ".join(rest.lower().replace("_", " ").split()).partition(" ")
        if part and word in ("locked", "unknown"):
            here = {k: r for k, r in self.recipes().items() if part in self.made_by(k).lower() or part in k.replace("_", " ")}
        elif part:
            return None
        if word in ("learned", "known"):
            book = self.book(who)
            if not book:
                return "You have learned no recipe yet. Read a schematic or a pattern: right click it, or /recipes learn."
            names = sorted({self.made_by(k) + (f" ({QUALITIES[q]})" if q else "") for k, q in book.items()})
            return f"Learned ({len(book)}): " + ", ".join(names[:40]) + (f" ... and {len(names) - 40} more" if len(names) > 40 else "")
        if word in ("locked", "unknown"):
            pool = self.recipes() if here is None else here
            rows = sorted({(self.made_by(k), self.missing(k, who)) for k in pool if not self.known(k, who)})
            if not rows:
                return f"Nothing with {part!r} in its name is locked." if part else "Nothing here is locked."
            lines = [f"{name}: {what}" for name, what in rows[:10]]
            return "\n".join(["Still to learn:"] + lines + ([f"... and {len(rows) - 10} more; /recipes locked <name> looks for one"]
                                                           if len(rows) > 10 else []))
        return None

    # -- the game's own window --
    def window_recipes(self, netids, who: str = "") -> list:
        """Of the recipes' NetIds the crafting window is sent (windows.HAND_RECIPES): the known ones, in their order.
        A number that is no recipe of ours stays."""
        by_id = {r.get("id"): k for k, r in self.recipes().items() if r.get("id") is not None}
        return [n for n in netids if n not in by_id or self.known(by_id[n], who)]

    # -- saving --
    def dump(self) -> dict:
        if self.not_ours is not None:
            return self.not_ours                         # a newer server wrote it: it is not lost by playing here
        kept = {"version": VERSION, "known": {who: dict(sorted(book.items())) for who, book in self.books.items() if book}}
        counted = {who: dict(sorted(had.items())) for who, had in self.counted.items() if had}
        if counted:
            kept["counted"] = counted
        still_open = sorted(self.open | ({""} if locks_nothing() else set()))
        return {**kept, "open": still_open} if still_open else kept

    load_problem = ""

    def load(self, kept) -> None:
        """Puts back what dump() gave. A form from a newer server, or anything that is no such dict, loads nothing."""
        if not isinstance(kept, dict) or not isinstance(kept.get("known"), dict) or kept.get("version", VERSION) > VERSION:
            self.load_problem = "not a list of learned recipes this server can read"
            log.warning("[LEARN] the saved recipes are left alone, and nothing is locked in this run: %s", self.load_problem)
            self.open.add("")                            # what he knew cannot be read: rather everything than less than he had
            if isinstance(kept, dict) and isinstance(kept.get("version"), int) and kept["version"] > VERSION:
                self.not_ours = kept
            return
        def read(saved) -> dict:
            return {who: {k: int(q) for k, q in book.items()
                          if isinstance(k, str) and isinstance(q, int) and not isinstance(q, bool) and 0 <= q < len(QUALITIES)}
                    for who, book in saved.items() if isinstance(who, str) and isinstance(book, dict)}
        books, counted = read(kept["known"]), kept.get("counted")
        self.books, self.counted = books, read(counted if isinstance(counted, dict) else {})
        self.open = {who for who in kept.get("open") or () if isinstance(who, str)}
        log.info("[LEARN] %d learned recipes are back%s", sum(len(b) for b in books.values()),
                 "; this company keeps everything it could make before" if self.open else "")


def old_save(part: Learning | None, keeper, again=()) -> bool:
    """HOOK progression.from_env, once everything is loaded. A character who was saved before recipes had to be learned could
    make everything. The save does not say what he made, so he keeps all of it: -> True when this was such a save.
    `keeper`: progress_save.ProgressKeeper; `again`: the names of the parts this run holds itself. Never raises."""
    try:
        if part is None or part.open or keeper is None or PART in again:
            return False
        stored, owner = getattr(keeper, "_stored", {}), getattr(keeper, "owner", None)
        unread = bool(getattr(keeper, "stopped", "")) or PART in getattr(keeper, "failed_loads", ())
        if PART in stored and not unread:
            return False
        if not (unread or stored or getattr(owner, "noted", None)):
            return False                                 # nobody was saved here: a new character learns from the start
        part.open.add("")
        log.info("[LEARN] an older save: everything this company could make stays open; scrolls still count")
        if not locks_nothing():
            part.say("Your company still knows every recipe it could make before. Schematics you read now still count.")
        return True
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[LEARN] the older save was not looked at: %s: %s", type(ex).__name__, ex)
        return False


_first: dict[tuple, tuple] = {}                          # the tables of a shelf -> the plans of tier 1 and 2 among them


def first_plans(group: dict, rows: list, make) -> None:
    """HOOK shops.Shops.stock: a fixed shelf also has the plans its own tables give at the first and the second tier, see OURS.
    `make(key)` -> a row. The shop's own dice are not touched. Does nothing while the switch is off."""
    if now() is None or group.get("limited"):
        return
    tables = tuple(group["tables"])
    if tables not in _first:
        import random

        from . import inventory, loot, trade
        found, prices, recipes = {}, trade.data()["prices"], trade.data()["recipes"]
        for tier in (1, 2):
            for table in tables:
                for key in loot.roll(table, random.Random(0), tier):       # MEASURED (the test): the same plans with any dice
                    row = recipes.get(teacher(key)[0][0]) if key.startswith(SCROLL) else None
                    if row and row.get("learned") and int(row.get("tier") or 0) <= 2 and key in prices and key in inventory.ITEMS:
                        found[key] = None
        _first[tables] = tuple(found)
    have = {r.key for r in rows}
    rows.extend(make(key) for key in _first[tables] if key not in have)


# --- one for the server, and the hooks that do nothing while it is off -----------------
_now: Learning | None = None


def now() -> Learning | None:
    """The one of this join while the switch is on; None otherwise (also when it was switched off since)."""
    return _now if _now is not None and enabled() else None


def from_env(trade=None, chat=None, tiers=None) -> Learning | None:
    """None without ALTA_LEARN. `trade` (trade.Trade) for the chat line and the backpack's update, `chat` when there is
    no trade, `tiers` (tiers.Tiers or None) for the tier rule. Called once per join (progression.from_env)."""
    global _now
    _now = None
    if not enabled():
        return None
    if trade is not None and callable(getattr(trade, "say", None)):
        say = trade.say
    else:
        lines = getattr(chat, "lines", None)
        say = lines.append if lines is not None else None
    _now = Learning(say=say, tier=(lambda: getattr(tiers, "tier", None)) if tiers is not None else None,
                    changed=getattr(trade, "changed", None))
    _now.panels, _now.world = getattr(trade, "panels", None), getattr(trade, "world", None)
    events.listen(_now.on_event, "reward")
    log.info("[LEARN] %s: %d items teach, the tier rule is %s", "scrolls can be read and count, nothing is locked"
             if locks_nothing() else "recipes have to be learned", len(_now.scrolls()),
             "on" if tiers is not None and not locks_nothing() else "off")
    return _now


def teaches(key: str) -> bool:
    """HOOK item_moves.use: this item is read on a right click. False while the switch is off."""
    part = now()
    return part is not None and key in part.scrolls() and teacher(key) is not None


def use(bag, slot: int) -> str | None:
    """HOOK item_moves.use, after teaches(). -> what was done (the backpack goes out again) or None."""
    part = now()
    return None if part is None else part.use(bag, slot)


def allowed(recipes: dict) -> dict:
    """HOOK crafting.Crafting.open_here: the same dict while the switch is off, else only what is known."""
    part = now()
    return recipes if part is None else part.filter(recipes)


def refuse(recipe: str) -> None:
    """HOOK crafting.Crafting.start: raises trade.Refused for a recipe that is not known. Nothing while off."""
    part = now()
    if part is not None:
        part.check(recipe)


def note(recipe: str) -> str:
    """HOOK crafting.Crafting.listing: " [not learned]" or " [tier 2]" behind a row; "" when known or off."""
    part = now()
    if part is None or part.known(recipe):
        return ""
    row = part.recipes().get(recipe) or {}
    return " [not learned]" if row.get("learned") else f" [tier {int(row.get('tier') or 0)}]"


def window_state(netid: int, made: dict | None) -> dict | None:
    """HOOK craft_window.live_state: the crafting manager's ValidRecipes without what is not known. `made` itself unless
    ALTA_LEARN and ALTA_LEARN_WINDOW are on and `made` is that script's state with a list in variable 11. NOT SEEN."""
    part = now()
    if part is None or made is None or netid != MANAGER or not _on(switches.text(WINDOW_SWITCH)):
        return made
    try:
        was = (made.get("var_values") or {}).get(VALID_RECIPES)
        items = getattr(was, "items", None)
        if not items or not all(hasattr(i, "netid") for i in items):
            return made
        keep = set(part.window_recipes([i.netid for i in items]))
        if len(keep) == len({i.netid for i in items}):
            return made
        return dict(made, var_values={**made["var_values"], VALID_RECIPES: type(was)(*(i for i in items if i.netid in keep))})
    except Exception as ex:  # noqa: BLE001 - the list as it was is better than no window
        log.error("[LEARN] the window's list stays whole: %s: %s", type(ex).__name__, ex)
        return made
