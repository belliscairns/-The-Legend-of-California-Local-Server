"""Checks that show the faults of note team-d-2026-12-24/9-bugs-items-crafting.md. Stand-ins only: no server, no port.
NEVER RUN BY ITS WRITER (rule 2): claude-code-1 runs it. Expected today: tests 1, 2 and 3 FAIL (they show faults 1 to 3),
test 4 passes (it guards what is right already).
  PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe tests/test_bug_items.py"""
from __future__ import annotations

import sys
import traceback
from types import SimpleNamespace

from ds.world import crafting, durability, give, inventory


class World:
    def __init__(self):
        self.clock, self.later, self.room_bits, self.carried_bits = 0.0, [], None, None

    def at(self, when, what):
        self.later.append((when, what))


def test_1_a_piece_that_cannot_be_handed_over_gives_its_materials_back():
    """Fault 1: crafting._made, the `except Exception` branch: the materials were taken at start() and are in job.used;
    when the hand-over fails for another reason than Refused they are neither given back nor is the piece made."""
    recipe = next(k for k, r in crafting.recipes().items() if r["item"] in inventory.ITEMS and not r.get("table"))
    calls = []

    def hand_over(items, keep=False):
        calls.append(dict(items))
        if len(calls) == 1:
            raise RuntimeError("the item cannot be sent")
        return ""

    c = crafting.Crafting.__new__(crafting.Crafting)
    c.trade = SimpleNamespace(hand_over=hand_over, say=lambda text: None)
    c.world = World()
    used = {"stone": 2.0}
    c.job = job = crafting.Job(recipe, 1, 1.0, [dict(used)])
    c._made(job)
    assert used in calls[1:], f"the materials {used} were not handed back after the failure; hand_over saw {calls}"


def test_2_a_given_thing_without_a_slot_is_not_thrown_away_in_silence():
    """Fault 2 (FIXED 24 Dec): when the backpack filled up in the half second between give() and the ledger, the thing was
    removed from the game and only the log knew. Now it waits for a free slot and goes in when there is one."""
    g = give.Giver.__new__(give.Giver)
    removed, later = [], []
    bag = SimpleNamespace(kind={"slot_count": 1}, slots={0: (61, "stone", 3.0)})
    g.world = SimpleNamespace(bag=bag, producer=SimpleNamespace(remove_entity=lambda n: removed.append(n) or True),
                              clock=0.0, at=lambda when, what: later.append(what))
    g.panels = SimpleNamespace(version=0)
    g._bits, g._again = {8000: 1}, False
    g.waiting = [(8000, "lumber", 5.0)]
    g._into_ledger()
    assert not removed and g.waiting == [(8000, "lumber", 5.0)] and bag.slots == {0: (61, "stone", 3.0)}, "5 lumber vanished"
    assert len(later) == 1, "nobody looks again"
    later.pop()()                                                 # still full: it goes on waiting, with one timer
    assert not removed and len(g.waiting) == 1 and len(later) == 1
    del bag.slots[0]
    later.pop()()
    assert bag.slots == {0: (8000, "lumber", 5.0)} and not g.waiting and not later and not removed


def test_3_a_new_given_thing_never_takes_the_number_of_a_carried_one():
    """Fault 3 (INFERRED, needs the kept-world rejoin to matter): every Giver starts its numbers at 8000 again and skips
    only what is WORN, not what lies in the backpack."""
    g = give.Giver.__new__(give.Giver)
    thing = lambda n, key, frame: SimpleNamespace(entity_id=n, ds_leader=0, ds_data=lambda f: SimpleNamespace(num_bits=8))
    bag = SimpleNamespace(kind={"slot_count": 10}, slots={0: (8000, "stone", 1.0)}, _entity=thing)
    prod = SimpleNamespace(RECORD_BITS_MOST={True: 0, False: 0}, frame_index=5, add_entity=lambda e: None)
    g.world = World()
    g.world.producer, g.world.bag = prod, bag
    g.body_id, g.waiting, g._bits = 3, [], {}
    g._numbers = iter(give.GIVEN_IDS)
    old_try, give.try_out = give.try_out, lambda rows: None
    from ds.world import equipment
    old_now, equipment._now = equipment._now, None
    try:
        g._add_entities(bag, "stone", [1.0])
    finally:
        give.try_out, equipment._now = old_try, old_now
    assert g.waiting[0][0] != 8000, "the new stack got entity 8000, which a stack in the backpack already has"


def test_4_wear_is_kept_by_place_and_follows_a_new_number():
    """Guard (right today): durability is written by place (dump_at) and read back onto the thing's new number."""
    d = durability.Durability({"axe_x": {"max": 10.0}})
    d.track(8001, "axe_x")
    d.use(8001, "axe_x", "axe", 4.0)
    saved = d.dump_at(lambda entity: ("bag", 2))
    e = durability.Durability({"axe_x": {"max": 10.0}})
    e.load_at(saved, lambda where, slot, key: 62 if (where, slot, key) == ("bag", 2, "axe_x") else None)
    assert e.left(62) == 6.0 and e.left(8001) is None, e.state


def main() -> int:
    failed = 0
    for name, test in sorted((n, t) for n, t in globals().items() if n.startswith("test_")):
        try:
            test()
            print("ok    ", name)
        except Exception:  # noqa: BLE001
            failed += 1
            print("FAILED", name)
            traceback.print_exc()
    print(f"{failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
