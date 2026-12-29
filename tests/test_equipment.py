"""What the player wears (ds/world/equipment.py), with a stand-in for the backpack. No game, no port.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_equipment.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import equipment as E, events  # noqa: E402
from ds.world.equipment import Equipment, Refused  # noqa: E402

# a small list in the shape of data/equipment.json (the numbers are the game's for these items)
ITEMS = {
    "hat_t2": {"types": ["Apparel_Hat"], "max": 150.0, "stats": {"DamageReduction": 5.0}, "mesh_3p": "MMO_Hat_01_Ranchero_01"},
    "hat_t3": {"types": ["Apparel_Hat"], "max": 225.0, "stats": {"DamageReduction": 7.0}},
    "shirt_t1": {"types": ["Apparel_Shirt"], "max": 100.0, "stats": {"DamageReduction": 7.0}},
    "boots_t1": {"types": ["Apparel_Boots"], "max": 100.0, "stats": {"DamageReduction": 3.0}},
    "inventory_expansion_hunting_bag_t3": {"types": ["PlayerInventory_Expansion", "PlayerInventory_Hunting"], "slot_count": 18},
    "inventory_expansion_hunting_bag_t4": {"types": ["PlayerInventory_Expansion", "PlayerInventory_Hunting"], "slot_count": 24},
    "inventory_expansion_hunting_bag_t2": {"types": ["PlayerInventory_Expansion"]},
    "backpack_small": {"types": ["PlayerInventory_Base"], "slot_count": 30},
    "axe_t1": {"types": ["Tool_Wood"], "max": 150.0},
}


class FakeBag:
    def __init__(self, contents, size=6):
        self.slots = {n: (100 + n, key, float(count)) for n, (key, count) in enumerate(contents)}
        self.locked = set()
        self.kind = {"slot_count": size}


def everything(worn: Equipment):
    """Every (entity, key) the player has, wherever it is: the list must never gain or lose a row."""
    rows = [(e, k) for e, k, _ in worn.bag.slots.values()] + list(worn.worn.values())
    for pouch in worn.pouches.values():
        rows += [(e, k) for e, k, _ in pouch.slots.values()]
    return sorted(rows)


def refused(do) -> bool:
    try:
        do()
    except Refused:
        return True
    return False


def make(contents, size=6, condition=None):
    bag = FakeBag(contents, size)
    return Equipment(bag, ITEMS, condition), bag


def test_equip_moves_the_item():
    worn, bag = make([("hat_t2", 1), ("stone", 3)])
    before = everything(worn)
    worn.equip(0)
    assert worn.wearing("hat") == (100, "hat_t2") and 0 not in bag.slots
    assert everything(worn) == before


def test_equip_tells_the_event():
    heard = []
    listener = lambda what, facts: heard.append((what, facts))
    events.listen(listener, "equip")
    try:
        worn, _ = make([("hat_t2", 1)])
        worn.equip(0)
    finally:
        events.forget(listener)
    assert heard == [("equip", {"item": "hat_t2", "slot": "hat"})]


def test_swap_puts_the_old_one_in_the_same_slot():
    worn, bag = make([("hat_t2", 1), ("stone", 3), ("hat_t3", 1)], size=3)       # a full backpack
    worn.equip(0)
    before = everything(worn)
    worn.equip(2)
    assert worn.wearing("hat") == (102, "hat_t3")
    assert bag.slots[2] == (100, "hat_t2", 1.0)
    assert everything(worn) == before


def test_the_same_thing_cannot_be_worn_twice():
    worn, bag = make([("hat_t2", 1)])
    worn.equip(0)
    bag.slots[1] = (100, "hat_t2", 1.0)                  # the same entity shows up in the ledger again
    assert refused(lambda: worn.equip(1))
    assert worn.wearing("hat") == (100, "hat_t2") and bag.slots[1] == (100, "hat_t2", 1.0)


def test_a_stack_is_not_equipped():
    worn, bag = make([("hat_t2", 2)])
    assert refused(lambda: worn.equip(0))
    assert bag.slots[0] == (100, "hat_t2", 2.0) and not worn.worn


def test_wrong_slots_are_refused():
    worn, bag = make([("hat_t2", 1), ("stone", 3), ("axe_t1", 1), ("backpack_small", 1)])
    before = everything(worn)
    assert refused(lambda: worn.equip(0, "boots"))       # a hat on the feet
    assert refused(lambda: worn.equip(0, "nose"))        # no such slot
    assert refused(lambda: worn.equip(1))                # a stone
    assert refused(lambda: worn.equip(2))                # a tool: weapons.py's, not ours
    assert refused(lambda: worn.equip(3))                # the base backpack is not a thing to put on here
    assert refused(lambda: worn.equip(5))                # an empty slot
    assert refused(lambda: worn.unequip("nose"))
    assert refused(lambda: worn.unequip("hat"))          # nothing worn there
    assert everything(worn) == before and not worn.worn


def test_a_locked_slot_takes_nothing_and_gives_nothing():
    worn, bag = make([("hat_t2", 1), ("hat_t3", 1)])
    worn.equip(0)
    worn.locked.add("hat")
    assert refused(lambda: worn.equip(1)) and refused(lambda: worn.unequip("hat"))
    assert worn.wearing("hat") == (100, "hat_t2")


def test_unequip_goes_back_into_the_backpack():
    worn, bag = make([("hat_t2", 1), ("stone", 3)])
    worn.equip(0)
    before = everything(worn)
    worn.unequip("hat")
    assert bag.slots[0] == (100, "hat_t2", 1.0) and not worn.worn
    assert everything(worn) == before


def test_unequip_into_a_full_backpack_is_refused():
    worn, bag = make([("hat_t2", 1), ("stone", 3)], size=2)
    worn.equip(0)
    bag.slots[0] = (150, "stone", 5.0)                   # the free slot is filled
    before = everything(worn)
    assert refused(lambda: worn.unequip("hat"))
    assert refused(lambda: worn.unequip("hat", 1))       # onto something else
    assert refused(lambda: worn.unequip("hat", 9))       # a slot that is not there
    assert worn.wearing("hat") == (100, "hat_t2") and everything(worn) == before


def test_bag_gives_capacity_and_cannot_be_taken_off_with_things_in_it():
    worn, bag = make([("inventory_expansion_hunting_bag_t3", 1), ("inventory_expansion_hunting_bag_t4", 1)])
    assert worn.capacity() == 6
    worn.equip(0)
    assert worn.capacity() == 6 + 18
    worn.pouches["bag"].slots[0] = (200, "stone", 4.0)   # something is put into the bag (item_moves, as a container)
    before = everything(worn)
    assert refused(lambda: worn.unequip("bag"))          # taking it off would delete the stone
    assert refused(lambda: worn.equip(1))                # so would changing it for another bag
    assert everything(worn) == before and worn.pouches["bag"].slots[0] == (200, "stone", 4.0)
    del worn.pouches["bag"].slots[0]
    worn.unequip("bag")
    assert worn.capacity() == 6 and "bag" not in worn.pouches


def test_a_bag_of_unknown_size_is_refused():
    worn, bag = make([("inventory_expansion_hunting_bag_t2", 1)])
    assert refused(lambda: worn.equip(0)) and 0 in bag.slots


def test_protection_adds_up_and_a_broken_piece_gives_none():
    left = {100: 10.0, 101: 0.0}
    worn, _ = make([("hat_t2", 1), ("shirt_t1", 1), ("boots_t1", 1)], condition=left.get)
    for slot in (0, 1, 2):
        worn.equip(slot)
    assert worn.protection() == 5.0 + 3.0                # the shirt (101) is broken; the boots have no condition kept
    left[101] = 50.0
    assert worn.protection() == 15.0
    assert abs(worn.damage_after(100.0) - 85.0) < 1e-9
    assert sorted(worn.clothing()) == [(100, "hat_t2"), (101, "shirt_t1"), (102, "boots_t1")]


def test_dump_and_load_keep_everything():
    worn, bag = make([("hat_t2", 1), ("inventory_expansion_hunting_bag_t3", 1), ("stone", 2)])
    worn.equip(0)
    worn.equip(1)
    worn.pouches["bag"].slots[3] = (200, "stone", 4.0)
    saved = worn.dump()
    again = Equipment(bag, ITEMS)
    again.load(saved)
    assert again.worn == worn.worn and again.pouches["bag"].slots == {3: (200, "stone", 4.0)}
    assert again.capacity() == worn.capacity() and everything(again) == everything(worn)


def test_load_never_makes_a_second_copy():
    worn, bag = make([("hat_t2", 1), ("shirt_t1", 1)])
    worn.equip(0)
    saved = worn.dump()
    saved["worn"]["shirt"] = [101, "shirt_t1"]           # a save that says the shirt is worn AND it is in the backpack
    saved["worn"]["boots"] = [100, "hat_t2"]             # a hat in the boots slot
    saved["worn"]["nose"] = [300, "hat_t3"]              # a slot that does not exist
    again = Equipment(bag, ITEMS)
    again.load(saved)
    assert again.worn == {"hat": (100, "hat_t2")}
    assert everything(again) == [(100, "hat_t2"), (101, "shirt_t1")]
    again.load({"worn": {"hat": [100, "hat_t2"], "shirt": "nonsense"}})          # a broken save must not raise
    assert again.worn == {"hat": (100, "hat_t2")}


def test_the_hook_for_item_moves():
    worn, bag = make([("hat_t2", 1), ("axe_t1", 1)])
    passed = []
    hook = worn.equipper(lambda key, entity, at: passed.append((key, entity, at)) or True)
    assert hook("hat_t2", 100, 0) is True and worn.wearing("hat") == (100, "hat_t2")
    assert hook("axe_t1", 101, 1) is True and passed == [("axe_t1", 101, 1)]      # the weapon's own equipper
    assert refused(lambda: worn.equipper()("axe_t1", 101, 1))
    bag.slots[2] = (102, "hat_t3", 1.0)
    assert refused(lambda: hook("hat_t3", 999, 2))       # the click names another entity than the slot holds


def test_switches():
    old = {name: os.environ.pop(name, None) for name in ("ALTA_EQUIPMENT", "ALTA_EQUIPMENT_LOOK")}
    try:
        bag = FakeBag([("hat_t2", 1)])
        assert E.from_env(bag, items=ITEMS) is None
        os.environ["ALTA_EQUIPMENT"] = "1"
        assert E.from_env(None, items=ITEMS) is None
        worn = E.from_env(bag, items=ITEMS)
        worn.equip(0)
        assert worn.look_values({"hat": 70}) == {}       # the second switch is off: nothing for the game
        plan = worn.look_plan()
        assert plan[0]["mesh_3p"] == "MMO_Hat_01_Ranchero_01" and (plan[0]["script"], plan[0]["member"]) == (66, 4)
        os.environ["ALTA_EQUIPMENT_LOOK"] = "1"
        values = worn.look_values({"hat": 70})
        assert list(values) == [100] and values[100][66][4].entity_id == 70
    finally:
        for name, value in old.items():
            os.environ.pop(name, None)
            if value is not None:
                os.environ[name] = value


def test_the_data_file_when_it_is_there():
    items = E.load_data()
    if not items:
        return
    worn = Equipment(FakeBag([]), items)
    assert worn.slots_for("hat_t2") == ["hat"] and worn.slots_for("shirt_t1") == ["shirt"]
    assert items["backpack_small"]["slot_count"] == 30 and not worn.handles("backpack_small")
    for key, row in items.items():                       # no item may fit two of our slots
        assert len(worn.slots_for(key)) <= 1, key


# ---- 23 December 2026: the game's Defense, buffs, the other stats, the extra bag, the glider, starting clothes ----
MORE = {
    **ITEMS,
    "coat_t4": {"types": ["Apparel_Coat"], "max": 400.0, "stats": {"DamageReduction": 60.0}},
    "shirt_t4": {"types": ["Apparel_Shirt"], "max": 400.0, "stats": {"DamageReduction": 50.0}},
    "dire": {"types": ["Apparel_Coat"], "stats": {"DamageReduction": 11.0}, "buffs": [
        {"buff": "IgnoredByCanines", "ignored_by": "Canines", "distance": 1250.0},
        {"buff": "NightDamage", "when": "night", "damage_dealt_multi": 20.0},
        {"buff": "DayDefense", "when": "day", "damage_reduction_multi": 15.0}]},
    "bow_gloves": {"types": ["Apparel_Gloves"], "stats": {"DamageReduction": 3.0},
                   "buffs": [{"buff": "FastBow", "stats": {"BowDrawSpeed": 0.2}}]},
    "miner_hat": {"types": ["Apparel_Hat"], "stats": {"DamageReduction": 2.0, "MiningYield": 0.1}},
    "hunter_hat": {"types": ["Apparel_Hat"], "stats": {"DamageIncrease_Animals": 0.4, "DamageIncrease_UnawareTarget": 0.5}},
    "albino": {"types": ["Apparel_Coat"], "stats": {"Health_ModHealthMax_Absolute": 25.0}},
    "ore_bag": {"types": ["PlayerInventory_Expansion"], "slot_count": 2, "only": ["Ore"], "never": ["gold_ore"]},
    "glider_t2": {"types": ["Glider"], "max": 5.0, "glider": {"speed_multi": 1.5, "terminal_velocity": 800.0}},
    "condor": {"types": ["Glider"], "max": 50.0, "glider": {"speed_multi": 2.5, "terminal_velocity": 300.0,
                                                            "ground_launch": {"durability": 3.0, "cooldown": 3.0}}},
    "pants_t0": {"types": ["Apparel_Pants"], "stats": {"DamageReduction": 1.0}},
    "shirt_t0": {"types": ["Apparel_Shirt"], "stats": {"DamageReduction": 1.0}},
    "boots_t0": {"types": ["Apparel_Boots"], "stats": {"DamageReduction": 1.0}},
}


def more(contents, size=8, condition=None):
    bag = FakeBag(contents, size)
    return Equipment(bag, MORE, condition, filters={"Ore": ["iron_ore", "gold_ore"]}), bag


def test_defense_is_capped_at_100_as_the_game_does():
    worn, _ = more([("coat_t4", 1), ("shirt_t4", 1)])
    worn.equip(0), worn.equip(1)
    assert worn.protection() == 100.0 and worn.damage_after(40.0) == 0.0       # 110 summed: the game says min(100, sum)
    worn.unequip("coat")
    assert worn.protection() == 50.0 and worn.damage_after(40.0) == 20.0


def test_quality_adds_its_step_only_when_somebody_knows_the_quality():
    worn, _ = more([("shirt_t1", 1), ("ore_bag", 1)])
    worn.equip(0), worn.equip(1)
    assert worn.protection() == 7.0
    worn.quality = lambda entity: 3
    assert worn.protection() == 10.0                      # the shirt's 7 and step 3; the bag has no Defense


def test_day_and_night_buffs():
    worn, _ = more([("dire", 1)])
    worn.equip(0)
    assert worn.typed_reduction() == 0.0 and worn.damage_dealt(100.0) == 100.0     # nobody says day or night: off
    worn.is_day = lambda: True
    assert worn.typed_reduction() == 15.0 and abs(worn.damage_after(100.0) - 100 * 0.89 * 0.85) < 1e-9
    assert worn.damage_dealt(100.0, "animal") == 100.0
    worn.is_day = lambda: False
    assert worn.typed_reduction() == 0.0 and abs(worn.damage_dealt(100.0, "animal") - 120.0) < 1e-9
    assert worn.ignored_by() == {"Canines": 1250.0}


def test_the_bow_buff_needs_a_bow_in_the_hand():
    worn, _ = more([("bow_gloves", 1)])
    worn.equip(0)
    assert "BowDrawSpeed" not in worn.stats()
    worn.holding = lambda: "Bow"
    assert worn.stats()["BowDrawSpeed"] == 0.2
    worn.holding = lambda: "Rifle"
    assert "BowDrawSpeed" not in worn.stats()


def test_damage_to_animals_people_and_the_unaware():
    worn, _ = more([("hunter_hat", 1)])
    worn.equip(0)
    assert abs(worn.damage_dealt(50.0, "animal") - 70.0) < 1e-9 and worn.damage_dealt(50.0, "humanoid") == 50.0
    assert abs(worn.damage_dealt(50.0, "animal", unaware=True) - 105.0) < 1e-9


def test_the_readers_of_the_module():
    old = os.environ.get("ALTA_EQUIPMENT")
    try:
        os.environ.pop("ALTA_EQUIPMENT", None)
        assert E.from_env(FakeBag([])) is None
        tool = {"MiningYield": 0.25}
        assert E.with_worn(tool) is tool and E.damage_dealt(10.0, "animal") == 10.0 and E.max_health(100.0) == 100.0
        os.environ["ALTA_EQUIPMENT"] = "1"
        bag = FakeBag([("miner_hat", 1), ("albino", 1)])
        worn = E.from_env(bag, items=MORE)
        assert E.now() is worn and E.with_worn(tool) is tool          # nothing worn: the very same dict
        worn.equip(0)
        both = E.with_worn(tool)
        assert abs(both["MiningYield"] - 0.35) < 1e-9 and "DamageReduction" not in both and tool == {"MiningYield": 0.25}
        worn.equip(1)
        assert E.max_health(100.0) == 125.0
    finally:
        os.environ.pop("ALTA_EQUIPMENT", None) if old is None else os.environ.__setitem__("ALTA_EQUIPMENT", old)
        E.from_env(None)
        assert E.now() is None


def test_a_broken_piece_gives_no_other_stat_either():
    left = {100: 0.0}
    worn, _ = more([("miner_hat", 1)], condition=left.get)
    worn.equip(0)
    assert worn.stat("MiningYield") == 0.0
    left[100] = 3.0
    assert worn.stat("MiningYield") == 0.1


def test_the_extra_bag_takes_only_what_its_filter_lets_in():
    worn, bag = more([("ore_bag", 1), ("iron_ore", 20), ("stone", 5), ("gold_ore", 2)])
    told = []
    worn.on_pouch = lambda entity, pouch: told.append((entity, pouch is not None))
    worn.equip(0)
    assert told == [(100, True)] and worn.capacity() == 10
    before = everything(worn)
    assert refused(lambda: worn.stow(2)) and refused(lambda: worn.stow(3)) and refused(lambda: worn.stow(7))
    assert "iron_ore" in worn.stow(1) and 1 not in bag.slots and worn.pouch().slots[0][1] == "iron_ore"
    assert everything(worn) == before
    assert "iron_ore" in worn.answer("/gear bag") and refused(lambda: worn.unequip("bag"))
    assert "backpack" in worn.answer("/gear take 0") and not worn.pouch().slots
    assert everything(worn) == before
    worn.unequip("bag")
    assert told[-1] == (100, False) and worn.pouch() is None


def test_load_registers_the_bag_again():
    worn, _ = more([("ore_bag", 1), ("iron_ore", 20)])
    worn.equip(0), worn.stow(1)
    saved = worn.dump()
    again, _ = more([])
    told = []
    again.on_pouch = lambda entity, pouch: told.append((entity, pouch is not None))
    again.load(saved)
    assert told == [(100, True)] and again.pouch().slots[0][1:] == ("iron_ore", 20.0)
    assert again.pouch().accepts("iron_ore") and not again.pouch().accepts("stone") and not again.started
    del saved["started"]                                  # a save from before: who wears something is no new character
    again.load(saved)
    assert again.started


def test_the_glider_wears_one_at_once_and_one_a_second():
    left = {100: 5.0}
    spent = []

    def wear(entity, key, amount):
        left[entity] = max(0.0, left[entity] - amount)
        spent.append(amount)
        return left[entity]
    worn, _ = more([("glider_t2", 1), ("hat_t2", 1)], condition=left.get)
    worn.wear = wear
    assert refused(worn.glide)                            # no glider worn
    worn.equip(0), worn.equip(1)
    assert worn.clothing() == [(101, "hat_t2")] and worn.fall_speed() == 800.0
    assert "x1.5" in worn.glide() and left[100] == 4.0    # READ: 1 when it opens
    worn.step(0.5), worn.step(0.4)
    assert left[100] == 4.0
    worn.step(0.2)
    assert left[100] == 3.0 and worn.gliding
    assert refused(lambda: worn.unequip("glider"))
    worn.step(10.0)                                       # the rest goes: it breaks in the air and closes
    assert left[100] == 0.0 and not worn.gliding and worn.fall_speed() == 1500.0
    assert refused(worn.glide) and refused(worn.launch)
    assert spent == [1.0] * 5


def test_the_legendary_glider_launches_for_three():
    left = {100: 50.0}
    worn, _ = more([("condor", 1)], condition=left.get)
    worn.wear = lambda e, k, amount: left.__setitem__(e, left[e] - amount) or left[e]
    worn.equip(0)
    assert "3 durability" in worn.answer("/gear launch") and left[100] == 47.0
    assert "open" in worn.answer("/gear glide") and "closed" in worn.answer("/gear glide off")


def test_starting_clothes_are_two_pieces_once():
    worn, bag = more([])
    later = []

    def give(key, count):
        later.append(lambda: bag.slots.__setitem__(len(bag.slots) + 50, (900 + len(bag.slots), key, 1.0)))
        return True
    plans = []
    assert worn.start_clothes(give, lambda seconds, do: plans.append(do)) == ["pants_t0", "shirt_t0"]   # READ: no boots
    plans.pop(0)()                                        # too early: nothing is in the backpack yet
    assert not worn.worn and len(plans) == 1
    for put in later:
        put()
    plans.pop(0)()
    assert sorted(worn.worn) == ["pants", "shirt"] and not bag.slots and not plans
    assert worn.start_clothes(give, None) == [] and worn.dump()["started"]
    other, _ = more([])
    assert other.start_clothes(lambda k, n: True, None, boots=True) == ["pants_t0", "shirt_t0", "boots_t0"]
    late, _ = more([])                                    # no backpack yet: nothing was given, so it is tried again
    assert late.start_clothes(lambda k, n: False, None) == [] and not late.started
    assert late.start_clothes(lambda k, n: True, None) == ["pants_t0", "shirt_t0"] and late.started


def test_gear_chat():
    worn, _ = more([("hat_t2", 1)])
    worn.equip(0)
    assert worn.answer("/horse") is None
    assert "hat: hat_t2" in worn.answer("/gear") and "Defense 5%" in worn.answer("/gear")
    assert "DamageReduction 5" in worn.answer("/gear stats")
    assert "taken off" in worn.answer("/gear off hat") and refused(lambda: worn.answer("/gear put x"))


def test_gear_take_hands_on_what_bring_says():
    """The contract of Equipment.bring, and no proof of a repair: this passes on the code before 28 December too. What bring() raises as
    Refused is the answer of /gear take, word for word; when it says nothing, the old words come. That overflow.py's bring names the
    backpack or the messages (FOUND 28 December 2026, RUN by the recheck of swarm 17: with full messages and an empty backpack the
    answer was "there is no more space") is shown with the real one in tests/test_feathers.py, test_it_says_which_of_the_two_is_full."""
    worn, bag = make([("inventory_expansion_hunting_bag_t4", 1), ("stone", 3)])
    worn.equip(0), worn.stow(1)
    asked = []

    def why_not(do) -> str:
        try:
            return do()
        except Refused as ex:
            return str(ex)
    worn.bring = lambda slot, count: asked.append((slot, count)) or 2.0
    assert worn.answer("/gear take 0 2") == "2 stone from slot 0 of the bag to the backpack" and asked == [(0, 2)]

    def full(slot, count):
        raise Refused("the messages to the game are full, not the backpack. It stays in the extra bag")
    worn.bring = full
    said = why_not(lambda: worn.answer("/gear take 0"))
    assert "messages to the game are full, not the backpack" in said and "no more space" not in said, said
    worn.bring = lambda slot, count: 0.0                 # it says nothing: the old words, which the red line knows
    assert why_not(lambda: worn.answer("/gear take 0")) == "there is no more space"
    assert why_not(lambda: worn.answer("/gear take 5")) == "slot 5 of the bag is empty"
    assert worn.pouch().slots[0][1:] == ("stone", 3.0) and 1 not in bag.slots, "nothing moved by a refusal"


class _Health:
    maximum, current, version = 100.0, 100.0, 0


class _World:
    def __init__(self, bag):
        self.bag, self.clock, self.health, self.plans, self.things = bag, 0.0, _Health(), [], {7: "wolf", 8: "bandit"}

    def at(self, when, do):
        self.plans.append((when, do))


def test_join_hangs_it_on_the_server():
    from types import SimpleNamespace
    old = {n: os.environ.get(n) for n in ("ALTA_EQUIPMENT", "ALTA_START_CLOTHES")}
    try:
        os.environ["ALTA_EQUIPMENT"] = "1"
        os.environ.pop("ALTA_START_CLOTHES", None)
        bag = FakeBag([("ore_bag", 1), ("albino", 1), ("hunter_hat", 1)], 8)
        worn = E.from_env(bag, items=MORE)
        world = _World(bag)
        struck = []
        combat = SimpleNamespace(world=world, strike=lambda n, d, *a, **k: struck.append((n, d)) or True,
                                 _is_creature=lambda thing: thing == "wolf")
        moves = SimpleNamespace(containers={})
        server = SimpleNamespace(world=world, item_moves=moves, combat=combat, body_anim=None)
        E.join(server, SimpleNamespace(durability=None, give_item=lambda k, n: True))
        first = combat.strike
        E.join(server, SimpleNamespace(durability=None, give_item=lambda k, n: True))   # a second join wraps nothing twice
        assert combat.strike is first
        worn.equip(0)
        assert moves.containers == {100: worn.pouch()}
        worn.equip(1)
        assert world.health.maximum == 125.0 and world.health.version >= 1
        worn.equip(2)
        combat.strike(7, 50.0), combat.strike(8, 50.0), combat.strike(7, 1e6)
        assert abs(struck[0][1] - 70.0) < 1e-9 and struck[1:] == [(8, 50.0), (7, 1e6)]
        world.health.current = 125.0
        worn.unequip("coat")
        assert world.health.maximum == 100.0 and world.health.current == 100.0
        worn.unequip("bag")
        assert moves.containers == {}
        assert len(world.plans) == 2                      # the glider's clock of each join; no starting clothes: the switch is off
    finally:
        for name, value in old.items():
            os.environ.pop(name, None) if value is None else os.environ.__setitem__(name, value)
        E.from_env(None)


def test_the_data_file_holds_what_the_rules_need():
    items = E.load_data()
    if not items:
        return
    rules, filters = E.load_more()
    assert rules["defense_cap"] == 100 and rules["start_clothes"] == ["pants_t0", "shirt_t0"]
    assert items["dire_wolf_hide_coat_unique"]["stats"]["DamageReduction"] == 11
    assert items["shirt_black_panther_unique"]["stats"]["DamageReduction"] == 15
    assert [items[k]["slot_count"] for k in ("inventory_expansion_hunting_bag_t2", "inventory_expansion_fishing_bag_t2",
                                             "inventory_expansion_pv_p")] == [12, 8, 2]
    worn = Equipment(FakeBag([]))
    for key in rules["start_clothes"]:
        assert worn.handles(key), key
    pouch = worn._made("inventory_expansion_fishing_bag_t2")
    assert pouch.only and not pouch.accepts("stone") and all(k in filters["FishingBag"] for k in pouch.only)
    assert worn._made("inventory_expansion_pv_p").never == {"pv_p_token"}
    assert worn.slots_for("glider_t2") == ["glider"] and items["glider_t2"]["glider"]["terminal_velocity"] == 800
    best = {}
    for key, row in items.items():                        # the best Defense a player can wear stays under the cap
        for slot in worn.slots_for(key):
            best[slot] = max(best.get(slot, 0.0), row.get("stats", {}).get("DamageReduction", 0.0))
    assert sum(best.values()) <= 100.0, best


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
    print("all passed")
