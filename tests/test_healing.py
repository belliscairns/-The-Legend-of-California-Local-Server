"""Bandage, poultice, salve, tonic and horse food used from the backpack (ds/world/healing.py). No game, no port.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_healing.py"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import healing as H, inventory, item_moves, sim  # noqa: E402

ALL_DCR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "emulator_out",
                       "swarm4", "game-side", "reader", "out", "all_DCR.txt")
BANDAGE, POULTICE, SALVE, TONIC, FEED = ("bandage_t2", "heal_primitive_poultice", "consumable_healing_salve",
                                         "consumable_healing_tonic", "horse_food_basic")


class Settings:
    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in self.values}
        os.environ.update(self.values)

    def __exit__(self, *_):
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.update({k: v})


def table(*contents, hurt=0.0):
    """(world, ItemMoves, what was said, how often the backpack went out)"""
    world, told, said = sim.Simulation(), [], []
    world.bag = inventory.Bag(contents)
    world.spawn_player()
    if hurt:
        world.health.damage(hurt, "test")
    items = item_moves.ItemMoves(world, lambda: told.append(1), 3)
    items.say = said.append
    return world, items, said, told


def rows(bag):
    return {n: (key, count) for n, (_, key, count) in sorted(bag.slots.items())}


def refused(do, words=""):
    try:
        do()
    except item_moves.Refused as ex:
        assert words in str(ex), ex
        return
    raise AssertionError("it was done")


def run(world, seconds, step=0.25):
    for _ in range(round(seconds / step)):
        world.step(step)


def test_the_numbers_are_the_printed_ones():
    assert H.ITEMS[BANDAGE]["amount"] == 60 and H.ITEMS[BANDAGE]["seconds"] == H.ITEMS[BANDAGE]["over"] == 3
    assert H.ITEMS[POULTICE]["amount"] == 40 and H.ITEMS[SALVE]["seconds"] == 4 and H.ITEMS[TONIC]["seconds"] == 1.5
    assert all(key in inventory.ITEMS for key in H.ITEMS), "every one is a thing the server can give"
    if not os.path.exists(ALL_DCR):
        return
    lines = open(ALL_DCR, encoding="utf-8", errors="replace").read().splitlines()

    def near_line(key, pattern):
        at = H.ITEMS[key]["line"]
        assert lines[at - 1].startswith("#### DCR_"), key
        block = []
        for text in lines[at:]:
            if text.startswith("#### "):
                break
            block.append(text)
        return [float(m[1]) for text in block if (m := re.search(pattern, text))]
    for key in (BANDAGE, POULTICE):
        assert near_line(key, r"Amount: ([\d.]+)") == [H.ITEMS[key]["amount"]], key
        assert near_line(key, r"Duration: ([\d.]+)") == [H.ITEMS[key]["seconds"]], key
    for key in (SALVE, TONIC, FEED):
        assert H.ITEMS[key]["seconds"] in near_line(key, r"UseTime: ([\d.]+)"), key
    assert H.ITEMS[FEED]["bond"] in near_line(FEED, r"BondGain: ([\d.]+)")
    assert any("InDurationSeconds: 3600" in text for text in lines[36405:36415]) and H.SALVE_COOLDOWN == 3600


def test_which_things_and_the_switch():
    assert [H.kind(k) for k in (BANDAGE, POULTICE, SALVE, TONIC, FEED, "potato", "stone")] == [
        "bandage", "bandage", "salve", "tonic", "horse_food", None, None]
    with Settings(ALTA_HEAL_ITEMS="0"):
        assert H.kind(BANDAGE) is None and not H.enabled()
        world, items, said, told = table((BANDAGE, 1), (SALVE, 1), hurt=50)
        refused(lambda: items.use(world.bag, 0), "equipped")                 # as before the module
        refused(lambda: items.use(world.bag, 1), "nothing to do")
        items.feed_input([H.HEAL_KEY])
        run(world, 7)
        assert world.health.current == 50 and rows(world.bag)[0] == (BANDAGE, 1) and not said and not told


def test_a_bandage_takes_three_seconds_then_gives_sixty_over_three():
    world, items, said, told = table((BANDAGE, 3), hurt=80)
    assert items.use(world.bag, 0) is None and items.healing.busy == BANDAGE and "Bandaging" in said[-1]
    refused(lambda: items.use(world.bag, 0), "busy")
    run(world, 2.75)
    assert world.health.current == 20 and rows(world.bag)[0] == (BANDAGE, 3) and not told
    run(world, 0.5)
    assert rows(world.bag)[0] == (BANDAGE, 2) and told == [1] and not items.healing.busy
    assert 20 <= world.health.current <= 30
    run(world, 1.5)
    assert 45 <= world.health.current <= 60, world.health.current
    run(world, 2.0)
    assert abs(world.health.current - 80) < 1e-6 and abs(items.healing.healed - 60) < 1e-6
    assert items.healing.used == {BANDAGE: 1} and items.healing.given == 1


def test_the_poultice_gives_forty():
    world, items, said, _ = table((POULTICE, 1), hurt=50)
    items.use(world.bag, 0)
    assert "Applying Poultice" in said[-1]
    run(world, 7)
    assert abs(world.health.current - 90) < 1e-6 and not world.bag.slots


def test_not_at_full_health_and_not_while_down():
    from ds.world import events
    heard = []
    listener = lambda what, facts: heard.append((what, dict(facts)))  # noqa: E731
    events.listen(listener, "equip", "heal")
    world, items, said, told = table((BANDAGE, 1))
    refused(lambda: items.use(world.bag, 0), "full health")
    refused(lambda: items.use(world.bag, 0), "full health")
    events.forget(listener)
    assert heard == [("equip", {"item": BANDAGE, "slot": "heal"})], "the first right click is the game's equip, once"
    assert "full health" in said[-1] and not items.healing.busy
    world.health.damage(100, "test")
    refused(lambda: items.use(world.bag, 0), "down")
    run(world, 7)
    assert rows(world.bag)[0] == (BANDAGE, 1) and not told


def test_going_down_meanwhile_uses_nothing_up():
    world, items, said, told = table((BANDAGE, 1), hurt=50)
    items.use(world.bag, 0)
    run(world, 1.0)
    world.health.damage(100, "test")
    run(world, 3.0)
    assert rows(world.bag)[0] == (BANDAGE, 1) and not told and not items.healing.busy


def test_a_moved_or_dropped_stack():
    world, items, _, told = table((BANDAGE, 2), hurt=50)
    items.use(world.bag, 0)
    item_moves.move(world.bag, 0, world.bag, 7)                              # moved while bandaging: still used
    run(world, 3.25)
    assert rows(world.bag)[7] == (BANDAGE, 1)
    run(world, 3.25)
    world.health.damage(30, "test")
    items.use(world.bag, 7)
    world.bag.slots.pop(7)                                                   # gone while bandaging: nothing happens
    before = world.health.current
    run(world, 7)
    assert world.health.current == before and items.healing.used == {BANDAGE: 1}


def test_only_out_of_the_backpack():
    """A stack in another container cannot be used up after the time: it is refused at once, with a line."""
    world, items, said, told = table((BANDAGE, 1), hurt=50)
    chest = inventory.Bag(((BANDAGE, 1),))
    refused(lambda: items.use(chest, 0), "backpack")
    assert said[-1] == "Take it into your backpack first." and not items.healing.busy
    run(world, 4.0)
    assert rows(chest)[0] == (BANDAGE, 1) and world.health.current == 50.0 and not told


def test_the_heal_key_and_the_keys_that_break_it_off():
    world, items, said, told = table(("potato", 1), (POULTICE, 1), (BANDAGE, 1), hurt=90)
    items.feed_input([H.HEAL_KEY])
    assert items.healing.busy == POULTICE, "the first one in the backpack"
    items.feed_input([H.HEAL_KEY])                                           # held: nothing more
    for key in H.STOP_KEYS:
        items.feed_input([key])
        assert not items.healing.busy and "broken off" in said[-1]
        items.feed_input([])
        items.feed_input([H.HEAL_KEY])
        assert items.healing.busy == POULTICE
        items.feed_input([])
    run(world, 7)
    assert rows(world.bag) == {0: ("potato", 1), 2: (BANDAGE, 1)} and abs(world.health.current - 50) < 1e-6
    items.feed_input([H.HEAL_KEY])
    run(world, 7)
    assert world.health.current == 100 and rows(world.bag) == {0: ("potato", 1)}
    world.health.damage(10, "test")
    items.feed_input([]), items.feed_input([H.HEAL_KEY])
    assert "no bandage" in said[-1]


def test_salve_and_tonic_answer_as_the_game_does_to_the_unhurt():
    world, items, said, told = table((SALVE, 2), (TONIC, 1), hurt=50)
    refused(lambda: items.use(world.bag, 0), "not injured")
    refused(lambda: items.use(world.bag, 1), "not injured")
    assert rows(world.bag) == {0: (SALVE, 2), 1: (TONIC, 1)} and not told
    heal = items.healer()
    heal.minor, heal.major = 2, 1                                            # the day injuries exist
    refused(lambda: items.use(world.bag, 0), "too badly")
    heal.major = 0
    items.use(world.bag, 0)
    run(world, 3.75)
    assert rows(world.bag)[0] == (SALVE, 2), "4 s"
    run(world, 0.5)
    assert rows(world.bag)[0] == (SALVE, 1) and heal.minor == 1
    refused(lambda: items.use(world.bag, 0), "too recently")
    heal.major = 1
    items.use(world.bag, 1)
    run(world, 1.75)
    assert 1 not in world.bag.slots and (heal.minor, heal.major) == (0, 0)
    world.step(H.SALVE_COOLDOWN)
    refused(lambda: items.use(world.bag, 0), "not injured")


def test_horse_food_feeds_the_own_horse():
    from ds.world import horses

    class Animal:
        name, alive, fed_day, bond = "Molly", True, -1, 0.0

    class Stable:
        def __init__(self):
            self.animal, self.near, self.rules, self.take_item = Animal(), True, {"food": {FEED: 100.0}}, None

        def _in_reach(self, reach):
            assert reach == horses.FEED_REACH
            return self.near

        def _day(self):
            return 0
        feed, gain_bond = horses.Stable.feed, horses.Stable.gain_bond

    world, items, said, told = table((FEED, 2), ("potato", 1))
    refused(lambda: items.use(world.bag, 0), "not nearby")                   # no horse at all
    stable = items.stable = Stable()
    stable.near = False
    refused(lambda: items.use(world.bag, 0), "not nearby")
    stable.near = True
    items.use(world.bag, 0)
    run(world, 1.25)
    assert rows(world.bag)[0] == (FEED, 2)
    run(world, 0.5)
    assert rows(world.bag)[0] == (FEED, 1) and stable.animal.bond == 100.0 and stable.animal.fed_day == 0
    assert "Molly eats" in said[-1] and told == [1] and stable.take_item is None
    refused(lambda: items.use(world.bag, 0), "already fed")
    assert rows(world.bag)[0] == (FEED, 1)


if __name__ == "__main__":
    failed = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print("ok  ", name)
            except Exception:  # noqa: BLE001 - show every one that fails
                import traceback
                failed += 1
                print("FAIL", name)
                traceback.print_exc()
    print("all passed" if not failed else f"{failed} failed")
    sys.exit(1 if failed else 0)
