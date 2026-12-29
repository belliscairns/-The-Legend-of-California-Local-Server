"""A weapon taken off by the mouse in the character window (ALTA_WEAPON_OFF): right click and drag, as the owner did it on 25 December."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import paper_doll as D  # noqa: E402
from ds.world.item_moves import Refused  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

AT = {place: D.FIRST + n for n, place in enumerate(D.PLACES)}


def _started(on: str):
    return Started(**{**switches(), "ALTA_WILDLIFE": "0", "ALTA_MENUS_NAME": "Test Rider", "ALTA_WEAPON_OFF": on})


def _right_click(s, place):
    return s.item_moves._try("PrimaryAction", lambda: s.item_moves._answer(
        "PrimaryAction", {"Instigator": s.item_moves.body, "Slot": 0}, AT[place], 0))


def _drag(s, place, to):
    return s.item_moves._try("Move", lambda: s.item_moves._answer("Move", {
        "Instigator": s.item_moves.body, "SourceContainer": AT[place], "SourceSlot": 0,
        "DestinationContainer": s.world.bag.backpack_id, "DestinationSlot": to, "SplitMode": 0}, s.world.bag.backpack_id, 5))


def test_refused_without_the_switch():
    with _started("0") as g:
        s = g.server
        g.play(seconds=3)
        before = (dict(s.world.bag.slots), dict(s.body_anim.slots))
        assert before[1] and not _right_click(s, "slot_primary1") and before == (s.world.bag.slots, s.body_anim.slots)


def test_off_and_on_again():
    with _started("1") as g:
        s = g.server
        g.play(seconds=3)
        anim, bag, doll = s.body_anim, s.world.bag, s.paper_doll
        key, entity, rounds, kind = anim.slots[1], anim.entity[1], anim.rounds[1], anim.loaded.get(1)
        anim.select(1)
        g.play(seconds=3)
        assert anim.slot == anim.wanted == 1 and anim.held is not None
        free = next(n for n in range(int(bag.kind["slot_count"])) if n not in bag.slots)
        assert _right_click(s, "slot_primary1"), "a right click takes it off"
        assert bag.slots[free][0] == entity and 1 not in anim.slots and anim.held is None and anim.coming is None
        assert doll.item_in("slot_primary1") is None
        g.play(seconds=2)                                    # the hand is empty and stays so, and the thing is still in the game
        assert anim.slot == 0 and entity in s.world.producer.entities
        g.play(0, seconds=1)                                 # the fire button: fists
        assert s.item_moves.use(bag, free) == "equipped"     # a right click in the backpack brings it back as it was
        g.play(seconds=3)
        assert anim.slots[1] == key and anim.entity[1] == entity and anim.rounds[1] == rounds and anim.loaded.get(1) == kind
        assert free not in bag.slots and anim.slot == 1
        to = max(n for n in range(int(bag.kind["slot_count"])) if n not in bag.slots)
        assert _drag(s, "slot_primary1", to) and bag.slots[to][0] == entity, "dragged into the slot that was meant"
        assert not _right_click(s, "slot_primary1"), "nothing is left there"
        taken = next(iter(bag.slots))
        for n in sorted(anim.slots):                         # every other weapon as well, onto a slot that is taken
            place = next(p for p, (_, at) in D.PLACES.items() if at == n)
            had = set(bag.slots)
            assert _drag(s, place, taken) and len(set(bag.slots) - had) == 1 and taken in had, place
        assert not anim.slots
        g.play(12, seconds=1)                                # weapon keys, wheel, sheathe and reload with nothing there
        for button in range(3, 60):
            anim.feed_input([button], 0, 0)
            anim.feed_input([], 0, 0)
        g.play(seconds=2)
        assert not s.world_errors and not s.errors and not g.faults.lines, g.faults.lines


def test_a_full_backpack_keeps_it():
    with _started("1") as g:
        s = g.server
        g.play(seconds=2)
        bag, weapons = s.world.bag, dict(s.body_anim.slots)
        for n in range(int(bag.kind["slot_count"])):
            bag.slots.setdefault(n, (70000 + n, "stone", 1.0))
        try:
            s.item_moves._answer("PrimaryAction", {"Instigator": s.item_moves.body, "Slot": 0}, AT["slot_primary1"], 0)
            raise AssertionError("there was no room for it")
        except Refused as ex:
            assert "full" in str(ex)
        assert s.body_anim.slots == weapons


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
