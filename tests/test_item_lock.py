"""The player's lock on a stack (item_moves.py; ds/world/item_lock.py: ALTA_ITEM_LOCK_SOUND), in the whole server with a stand-in
game: the game's own request, to what the backpack says, what is heard, that a right click and a drop do not ask for it, what the moves of many things leave, the save and a rejoin. Standalone: `python tests/test_item_lock.py [part of a name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_item_moves import action, lock, move_to, read_shot, right_click   # noqa: E402
from tests.test_lost_gear import ON                                                      # noqa: E402
from tests.test_rejoin import Clock                                                      # noqa: E402
from tests.test_trade_play import Started                                                # noqa: E402
from tests.test_world_start import KEPT, One                                             # noqa: E402
from ds.world import hooks, item_lock, item_moves, red_message, shop_pages, sound        # noqa: E402

ALL = {**ON, "ALTA_LOST_GEAR": "0", "ALTA_SOUNDS": "1", "ALTA_RED_MESSAGES": "1", "ALTA_ITEM_LOCK_SOUND": "1"}


class Played:
    """A Started server; what is told on the HUD and what is played is written down."""

    def __init__(self, **settings):
        self.g = Started(**settings)

    def __enter__(self):
        self.g.__enter__()
        self.s, self.said, self.heard, self.n = self.g.server, [], [], 0
        self.real = red_message.say, sound.play
        red_message.say = lambda text, seconds=3.0: self.said.append(text) or True

        def play(world, name, place=None, after=0.0):
            self.heard.append(name)
            return self.real[1](world, name, place, after)
        sound.play = play
        self.g.say("/clearinventory", 1.0)
        return self

    def __exit__(self, *a):
        red_message.say, sound.play = self.real
        self.g.__exit__(*a)

    bag = property(lambda self: self.s.world.bag)

    def give(self, *what):
        for text in what:
            assert not self.g.say(f"/give {text}", 1.0).startswith("Not"), text
        self.said.clear(), self.heard.clear()

    def slot(self, key):
        return next(n for n, (_, k, _) in sorted(self.bag.slots.items()) if k == key)

    def feed(self, make, *a, **k):
        """One request as the game writes it. -> the ledger changed."""
        self.n += 1
        done = self.s.item_moves.feed(read_shot(make(self.n, 9, *a, who=self.s.body_entity_id, **k)))
        self.g.play(seconds=0.2)
        return done

    def fine(self):
        bad = [x for x in self.g.faults.lines if "ITEM" in x and ("could not" in x or "not told" in x)]
        assert not bad and not self.s.world_errors, bad


def test_the_games_request():
    with Played(**ALL) as p:
        p.give("stone 5", "potato 3")
        stone, potato = p.slot("stone"), p.slot("potato")
        # the game's own key (READ: the middle mouse button) sends RequestSoftLock
        assert p.feed(lock, stone, True) and p.bag.locked == {stone}
        assert p.heard == [item_lock.LOCK] and not p.said, (p.said, p.heard)
        assert soft_locked(p.bag) == {stone}, "the ledger that goes to the game says SoftLocked for this slot"
        assert p.feed(lock, stone, False) and not p.bag.locked and p.heard[-1] == item_lock.UNLOCK and not p.said
        # READ, CanBePrimary false: a right click never locks. A stone has nothing to do on it, food is eaten, locked or not
        assert not p.feed(right_click, stone) and not p.bag.locked
        assert p.feed(lock, stone, True) and p.feed(lock, potato, True) and p.bag.locked == {stone, potato}
        assert not p.feed(right_click, stone)
        p.feed(right_click, potato)
        p.g.play(seconds=2.5)
        assert p.bag.slots[potato][2] == 2 and p.bag.locked == {stone, potato}
        assert p.feed(lock, potato, False) and p.bag.locked == {stone}
        # the lock goes along with the stack, and an empty slot has none
        many = p.heard.count(item_lock.LOCK)
        assert p.feed(move_to, stone, 9) and p.bag.locked == {9}
        assert not p.feed(lock, stone, True) and p.bag.locked == {9} and p.heard.count(item_lock.LOCK) == many, "an empty slot"
        p.fine()
    print("the game's lock request: done and heard; a right click never locks, and food is still eaten: OK")


def test_what_many_things_at_once_leave():
    with Played(**ALL) as p:
        p.give("stone 5", "potato 3", "timber_base 4")
        stone = p.slot("stone")
        assert p.feed(lock, stone, True)
        assert {k for _, k, _ in item_lock.free(p.bag).values()} == {"potato", "timber_base"}
        assert "stone" not in shop_pages._free(p.bag), "selling and putting into a box by the list"
        assert p.feed(move_to, stone, 12)
        before = p.bag.slots[12]
        item_moves.sort(p.bag)
        assert p.bag.slots[12] == before and p.bag.locked == {12}, "the sort button"
        held = p.bag.slots[p.slot("potato")][0]
        p.bag.in_hands = lambda: [held]
        assert {k for _, k, _ in item_lock.free(p.bag).values()} == {"timber_base"}, "nor what is in the hand"
        p.fine()
    print("the moves of many things leave a locked stack: OK")


def test_a_locked_stack_can_be_dropped():
    with Played(**{**ALL, "ALTA_ITEM_DROP": "1"}) as p:      # the game's own rule: a drop does not ask for the lock
        p.give("stone 5")
        stone = p.slot("stone")
        assert p.feed(lock, stone, True) and p.feed(drop_of(p), stone) and stone not in p.bag.slots and not p.bag.locked
    print("a locked stack is dropped as in the game: OK")


def soft_locked(bag):
    """The slots whose row of the ledger, as it is sent, has SoftLocked (member 4 of STU_ItemStack) set."""
    from ds.world import inventory
    ledger = next(v for v in bag._container_values().values() if isinstance(v, inventory.SlotMap))
    rows = next(v for v in vars(ledger).values() if isinstance(v, dict))
    return {n for n, stack in rows.items() if next(v for v in vars(stack).values() if isinstance(v, dict)).get(4) is True}


def drop_of(p):
    """The drop request names the backpack of this player."""
    pack = p.bag.backpack_id
    return lambda n, frame, slot, who: action(n, frame, "DR_PlayerBody_HUD", 5, 0, "Drop", [
        ("entity", who), ("entity", pack), ("number", slot), ("number", 0)], (who, 4, 62))


def test_off_nothing_is_hung_on_and_nothing_changes():
    with Played(**{k: v for k, v in ALL.items() if not k.startswith("ALTA_ITEM_LOCK")}) as p:
        items = p.s.item_moves
        assert not hasattr(items, "item_lock")
        for name in ("lock", "drop", "use", "move", "_container"):
            now = getattr(items, name)
            assert not isinstance(now, hooks.Hooks) or not [n for n in now.names() if "lock" in n or "loot" in n], (name, now)
        p.give("stone 5")
        stone = p.slot("stone")
        assert not p.feed(right_click, stone) and not p.bag.locked and not p.said and not p.heard
        assert p.feed(lock, stone, True) and p.bag.locked == {stone} and not p.said and not p.heard, "the lock itself was there"
        assert item_lock.LOCK not in sound.MORE or sound.MORE[item_lock.LOCK] == item_lock.FIRST_NUMBER
    print("without the switches: no hook, no sound: OK")


def _saved(name, **env):
    """Locked, the server stops, a new one loads; they leave and come again: the same stack is locked each time."""
    on = {**ON, "ALTA_LOST_GEAR": "0", "ALTA_TRADE": "1", "ALTA_ITEM_LOCK_SOUND": "1", **env}
    with Clock() as clock:
        v = One(name, clock, **on)
        v.join()
        v.s._command("/clearinventory"), v.play(seconds=1.0)
        v.s._command("/give stone 5"), v.s._command("/give potato 3"), v.play(seconds=1.5)
        bag = v.world.bag
        stone = next(n for n, (_, k, _) in bag.slots.items() if k == "stone")
        assert v.s.item_moves.lock(bag, stone, True) and bag.locked == {stone}      # as the request does it, through the hooks
        v.play(seconds=0.5)
        assert v.s.keeper.close(), v.s.keeper.error
        rows = v.file["players"]["1"]["bag"]
        assert [r[3] for r in rows if r[1] == "stone"] == [True] and [r[3] for r in rows if r[1] == "potato"] == [False], rows
    with Clock() as clock:
        v = One(name, clock, **on)
        v.join(place=False, seconds=3.0)
        for _ in range(2):
            bag = v.world.bag
            assert {bag.slots[n][1] for n in bag.locked} == {"stone"} and len(bag.locked) == 1, (bag.slots, bag.locked)
            assert sum(c for _, k, c in bag.slots.values() if k == "stone") == 5
            v.leave()
            v.join(place=False, seconds=3.0)
        bag = v.world.bag
        (stone,) = bag.locked
        assert v.s.item_moves.lock(bag, stone, False) and not bag.locked, "and the new join's hooks unlock it"
        v.leave()
        assert not [r for r in v.file["players"]["1"]["bag"] if r[3]]
        assert v.s.world_errors == 0


def test_saved_stopped_loaded_and_joined_again():
    _saved("lock_new")
    print("the lock: saved, loaded, joined again: OK")


def test_the_same_in_a_kept_world():
    _saved("lock_kept", **KEPT)
    print("the lock: the same in a kept world: OK")


if __name__ == "__main__":
    words = sys.argv[1:]
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test) and (not words or any(w in name for w in words)):
            test()
    print("ALL OK")
