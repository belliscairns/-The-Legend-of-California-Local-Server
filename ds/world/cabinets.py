"""The storage cabinet's helpers: the Storage Shed's slots, the six places for boxes, what a pantry shows (swarm 13, worker 8).

  ALTA_CABINETS=shed,places,show      (1: all of them; needs ALTA_STORAGE=1). Rules and rows of the list window (SEEN), no new form
      shed    a Storage Shed that stands gives the claim's storage cabinet or crate 100 slots more
      places  a Storage Cabinet takes up to six storage boxes; each adds its own slots
      show    F at a pantry or an icebox lists the food, at a wardrobe the clothing, at a smelting bin ore, metal, fuel and stone;
              the row "Show everything >" lists the rest

READ emulator_out/swarm4/game-side/reader/out/: DR_StorageShed [2] (ModifySlotCount of the first storage cabinet of the claim, once it is
built) with ExtraSlotCount 100 (all_DCR.txt 23952); DR_StorageCabinet [3] and all_DCR.txt 51003 (NumExpansionSlots 6);
DR_StorageBox_Equipped [3] (its box adds its own SlotCount) and [4][5] (it cannot come out while its slots are needed: "Slots in use");
the FilterGroup of each helper (16982, 17626, 51068, 51113) and the filters of every item (ITF_IItem.Filters): SHOWN.
OURS: "the claim" is everything the player has put up, as in storage.py; the cabinet cannot be taken down while boxes are in it; a shed that is
taken down leaves what lies beyond the cabinet's slots where it is: it can be taken out, and nothing more goes in."""
from __future__ import annotations

import logging

from .shop_pages import Line, Page
from .. import switches

log = logging.getLogger("ds.cabinets")

SWITCH, WORDS, PART = "ALTA_CABINETS", ("shed", "places", "show"), "cabinet_places"
SHED, SHED_SLOTS = "building_storage_shed", 100          # READ
CABINET, PLACES = "storage_cabinet", 6                   # READ
KIND = {"furniture_icebox": "food", "storage_cabinet_remote_pantry": "food", "furniture_wardrobe": "clothing",
        "storage_cabinet_remote_smelting_bin": "smelting"}
SHOWN = {k: frozenset(v.split()) for k, v in {            # READ: the items whose Filters are in the helper's group
    "food": """
        potato animal_fat beans butter cactus_pad cave_truffle cooked_food_basic_meat_plus_plus cooked_food_bone_broth
        cooked_food_charred_meat cooked_food_cooked_fish cooked_food_cooked_vegetable cooked_food_hearty_broth cooked_food_jerky
        cooked_meal_biscuits cooked_meal_biscuits_for_looting cooked_meal_chili cooked_meal_chili_for_looting cooked_meal_empanadas
        cooked_meal_empanadas_for_looting cooked_meal_enchiladas cooked_meal_enchiladas_for_looting cooked_meal_fish_fry
        cooked_meal_fish_fry_for_looting cooked_meal_flapjacks cooked_meal_flapjacks_for_looting cooked_meal_pemmican
        cooked_meal_pemmican_for_looting cooked_meal_pie cooked_meal_pie_for_looting cooked_meal_pozole cooked_meal_pozole_for_looting
        cooked_meal_regen_when_low_health cooked_meal_roast cooked_meal_roast_for_looting cooked_meal_scramble
        cooked_meal_scramble_for_looting cooked_meal_stew cooked_meal_stew_for_looting corn currants fish_caviar fish_oil fish_roe
        flour flour_corn flour_wheat grapes herb horse_food_basic juniper_berry meat_bear meat_bird meat_bison meat_canid meat_felid
        meat_fish_excellent meat_fish_good meat_fish_poor meat_good meat_pork meat_prime meat_rabbit meat_sheep meat_unusual
        meat_venison moonshine mushroom onion orange pepper preserves prickly_pear rare_egg rare_meat_filet_mignon
        rare_meat_pork_belly rare_meat_tenderloin salt seaweed shark_oil strawberry sugar syrup tallow tough_meat wheat yarrow yucca""",
    "clothing": """
        shirt_t0 pants_t0 albino_bear_hide_coat_unique boots_legion_sangre boots_t0 boots_t1 boots_t2 boots_t3 boots_t4
        coat_legion_sangre coat_t3 coat_t4 dire_wolf_hide_coat_unique gloves_fast_bow_unique gloves_fishing_01 gloves_legion_sangre
        gloves_t1 gloves_t2 gloves_t3 gloves_t4 gloves_throw_cd_unique hat_bear_hat hat_fishing_01 hat_legion_sangre hat_mining_hat_01
        hat_raccoon_hat hat_t2 hat_t3 hat_t4 pants_legion_sangre pants_t1 pants_t2 pants_t3 pants_t4 shirt_black_panther_unique
        shirt_legion_sangre shirt_t1 shirt_t2 shirt_t3 shirt_t4""",
    "smelting": """
        stone black_powder bronze_bar charcoal charcoal_improved clay coal coke copper_bar copper_ore ea_generic_fuel flux
        furniture_light_wall glass_fragment gold_bar gold_nugget gunpowder iron_bar iron_ore iron_pure_ore lead_bar lead_ore quartz
        silver_bar silver_ore steel_bar stone_t2 stone_t3 stone_t4 sulfur_ore sulfur_processed timber_special_joshua
        timber_special_oak tin_bar tin_ore""",
}.items()}
_now: "Cabinets | None" = None


def words() -> frozenset:
    said = {w.strip().lower() for w in switches.text(SWITCH).replace("+", ",").split(",") if w.strip()}
    if said & {"1", "on", "yes", "true", "all"}:
        return frozenset(WORDS)
    for wrong in sorted(said - set(WORDS) - {"0", "off", "no", "false"}):
        log.warning("%s: %r is none of %s", SWITCH, wrong, ", ".join(WORDS))
    return frozenset(said & set(WORDS))


class Cabinets:
    """One for each storage.Storage."""

    def __init__(self, store) -> None:
        self.store, self.trade, self.world, self.words = store, store.trade, store.world, words()
        self.boxes: dict[str, list] = {}                 # "storage_cabinet@x,y" -> the storage boxes in it

    def of(self, number: int) -> list:
        """The boxes in this cabinet, [] for every other thing."""
        key = self.store._key(number)
        if key != CABINET or number not in self.world.things:
            return []
        return self.boxes.get(self.store._where(number, key), [])

    # -- the slots --
    def size(self, go, number: int) -> int:
        from .storage import BOXES, MAIN
        size = go(number)
        if "shed" in self.words and self.store._key(number) in MAIN and self.store.main() == number:
            size += SHED_SLOTS * sum(1 for n, k in self.trade.placing.up.items() if k == SHED and n in self.world.things)
        return size + (sum(BOXES.get(k, 0) for k in self.of(number)) if "places" in self.words else 0)

    def take(self, go, number: int) -> str:
        """Taking a cabinet down."""
        from .trade import Refused
        if self.of(number):
            raise Refused("take everything out of it first, the storage boxes too")
        return go(number)

    def put(self, number: int, key: str) -> str:
        from .storage import BOXES
        from .trade import Refused, name_of
        if key not in BOXES or not key.startswith("storage_box_"):
            raise Refused(f"{name_of(key)} does not go there")
        if self.store._key(number) != CABINET or number not in self.world.things:
            raise Refused("it is not there any more")
        if len(self.of(number)) >= PLACES:
            raise Refused(f"{name_of(CABINET)} is full")
        self.trade.placing._take_one(key)                # refuses when there is none
        self.boxes.setdefault(self.store._where(number, CABINET), []).append(key)
        log.info("[CABINET] %s goes into the cabinet %d: %d slots", key, number, self.store.size(number))
        return f"{name_of(key)} is in it: {BOXES[key]} slots more."

    def out(self, number: int, at: int) -> str:
        from .storage import BOXES
        from .trade import Refused, name_of
        there = self.of(number)
        if not 0 <= at < len(there):
            raise Refused("it is not there any more")
        used = self.store.box(number).slots
        if used and max(used) >= self.store.size(number) - BOXES[there[at]]:
            raise Refused("Its slots are in use")        # READ: LockReason.SlotsInUse
        key = there.pop(at)
        if not there:
            self.boxes.pop(self.store._where(number, CABINET), None)
        said = self.trade.hand_over({key: 1})
        self.trade.changed()
        return f"{name_of(key)} is out of it." + (f" {said}" if said else "")

    # -- saving --
    def dump(self) -> dict:
        return {where: list(keys) for where, keys in self.boxes.items() if keys}

    def load(self, saved) -> None:
        from .storage import BOXES
        self.boxes = {str(where): [k for k in keys if k in BOXES] for where, keys in (saved if isinstance(saved, dict) else {}).items()
                      if isinstance(keys, list)}


class Places(Page):
    """The six places of a Storage Cabinet."""
    hint = "Right click: put in or take out"

    def __init__(self, box) -> None:
        super().__init__(box.window, box.number)
        self.of = box

    def title(self) -> str:
        return "Storage boxes in it"

    def lines(self) -> list[Line]:
        from .shop_pages import _by_name, _free
        from .storage import BOXES
        from .trade import name_of
        number = self.of.box
        out = [Line(f"Take out: {name_of(key)}", act=lambda at=at: _now.out(number, at)) for at, key in enumerate(_now.of(number))]
        out += [Line(f"Put in: {name_of(key)}", act=lambda key=key: _now.put(number, key))
                for key, _ in _by_name(_free(self.trade.bag)) if key.startswith("storage_box_") and key in BOXES]
        return out or [Line("You carry no storage box")]

    def fixed(self) -> list[Line]:
        return [self.back("Back to what is in it", self.of)]


# --- what shop_pages.Box asks: each is nothing without the switch ----------------------------------------------------------
def _here(page) -> bool:
    return _now is not None and _now.store is page.store


def kind(page) -> str | None:
    """What this page of a helper lists; None: everything."""
    if not _here(page) or "show" not in _now.words or getattr(page, "everything", False):
        return None
    return KIND.get(page.trade.placing.up.get(page.number))


def shown(page, items: list) -> list:
    """HOOK shop_pages.Box.lines: [(item, count)] as this helper lists them."""
    which = kind(page)
    return items if which is None else [row for row in items if row[0] in SHOWN[which]]


def rows(page) -> list[Line]:
    """HOOK shop_pages.Box.fixed."""
    out = []
    if kind(page) is not None:
        def everything() -> None:
            page.everything = True
            page.window.turn(page)
        out.append(Line("Show everything >", go=everything))
    if _here(page) and "places" in _now.words and page.store._key(page.box) == CABINET:
        out.append(Line(f"Storage boxes in it ({len(_now.of(page.box))} of {PLACES}) >", go=lambda: page.window.turn(Places(page)),
                        short="Storage boxes in it >"))
    return out


def joined(server) -> Cabinets | None:
    """HOOK ds/server.py, _join_windows, after storage. Never raises."""
    global _now
    _now = None
    try:
        from . import hooks, progress_save, storage
        store = storage.of(getattr(server, "trade", None))
        if not words() or store is None or not storage.wanted():
            return None
        _now = made = Cabinets(store)
        hooks.on(store, "size").add(made.size, order=10, name="cabinets", kind="around", replace=True)
        hooks.on(store.trade.placing, "take").add(made.take, order=10, name="cabinets", kind="around", replace=True)
        progress_save.keep(progress_save.world_register(server), PART, made.dump, made.load)
        log.info("[CABINET] on: %s", ", ".join(sorted(made.words)))
        return made
    except Exception as ex:  # noqa: BLE001 - the player comes first
        _now = None
        log.warning("[CABINET] left out: %s: %s", type(ex).__name__, ex)
        return None
