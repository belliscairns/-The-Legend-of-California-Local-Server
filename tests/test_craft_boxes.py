"""The storage cabinet in the game's own crafting window (ds/world/craft_boxes.py, ALTA_CRAFT_BOXES), in the whole server. Offline.
`python tests/test_craft_boxes.py [part of a name]`"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import craft_boxes as B, craft_window as W, inventory as I, producer as P, script_state, storage  # noqa: E402
from ds.world.inventory import EntityRef  # noqa: E402
from tests.support import run, shape  # noqa: E402
from tests.test_rest import Home, away  # noqa: E402

ON = {"ALTA_CRAFT_BOXES": "1", "ALTA_CRAFT_BUTTON": "slot", "ALTA_CRAFT_INSIDE": "menu", "ALTA_STATION_WORK": "boxes", "ALTA_STORAGE": "1"}


class Ranch(Home):
    def __enter__(self):
        super().__enter__()
        away(self)
        return self

    def cabinet(self, **items):
        n = self.put("storage_cabinet", 300, 0)
        box = storage.of(self.server.trade).box(n)
        box.slots.clear()                                # one of the test before may have stood there
        for key, count in items.items():
            assert box.put(key, count, 50) == count
        return n, box

    def named(self):
        """What script 1250 says now."""
        b = self.server.trade.crafting.button
        state = b.live_state(W.STORAGE, None, shape(W.STORAGE, 2), self.server.world.bag.backpack_id)
        return state["var_values"][W.IN_STORAGES].items


def test_the_cabinet_is_named_with_what_is_in_it():
    with Ranch(**ON) as g:
        s, bag = g.server, g.server.world.bag
        assert g.named() == (EntityRef(bag.backpack_id),)
        n, box = g.cabinet(stone=250, iron_ore=30)
        g.play(seconds=3.0)
        assert g.named() == (EntityRef(bag.backpack_id), EntityRef(B.FIRST)), g.faults.lines
        store, prod = B._now.store, s.world.producer
        assert {k: c for _, k, c in store.slots.values()} == {"stone": 250.0, "iron_ore": 30.0}, (store.slots, B._now.coming, B._now.bits)
        for number in (B.FIRST, *(e for e, _, _ in store.slots.values())):
            assert number in prod._shown and prod.entities[number].ds_leader == B._now.body, "it goes with the body"
        box.take("iron_ore", 30), box.take("stone", 50)
        g.play(seconds=1.5)
        assert {k: c for _, k, c in store.slots.values()} == {"stone": 200.0}
        g.play(seconds=2.0)
        assert not B._now.going and len(store.free) == B.KINDS - 1
        x, y, z = g.home
        s.world.player.position = (x + 90000.0, y, z)
        g.play(seconds=0.1)
        s.world.player.position = (x + 90000.0, y, z)
        B._now.step()
        assert g.named() == (EntityRef(bag.backpack_id),) and len(store.free) == B.KINDS and not B._now.bits
        assert not prod.failures, prod.failures
        assert not [f for f in g.faults.lines if "CRAFT" in f or "NOT sent" in f or "left out" in f], g.faults.lines


def test_the_bytes_follow_the_recorded_layout():
    with Ranch(**ON) as g:
        store = B.Store()
        store.slots = {k: (B.FIRST + 1 + k, key, 100.0) for k, key in enumerate(B.asked_for()[:B.KINDS]) if key in I.ITEMS}
        rows = store._instances(B.KEY)
        assert [r["script"] for r in rows][-2:] == [1441, 24] and rows[0]["script"] == P_ROOT(), rows
        for row in rows:
            real = shape(row["script"], 2)
            state = row["state"]
            assert (state["branch_bits"], state["var_members"]) == (real["branch_bits"], real["var_members"])
            assert state["branch_value"] < 1 << real["branch_bits"]
            values = state["var_values"] or {}
            assert set(values) <= set(script_state.fitting_values(state, row["script"]) or {}), row["script"]
        assert rows[-2]["state"]["branch_value"] == 0 and rows[-2]["state"]["branch_bits"] == 20
        full = store._entity(B.FIRST, B.KEY, 5).ds_data(6).num_bits
        store.slots = {}
        empty = store._entity(B.FIRST, B.KEY, 5).ds_data(6).num_bits
        assert (full - empty) / B.KINDS < B.ROW, "the room that is kept for a row is enough"
        one = store._entity(B.FIRST + 1, "stone", 5).ds_data(6).num_bits
        print(f"a cabinet of {B.KINDS} kinds: {full} bits, {one} more for each kind, with every update of the body")
        assert g


def P_ROOT():
    from ds.world import sim
    return sim.name_to_netid(I.ITEMS[B.KEY]["root_script"])


def test_no_room_leaves_the_window_as_it_was():
    with Ranch(**ON) as g:
        g.cabinet(stone=20)
        B._now.clear()
        world = g.server.world
        room, world.room_bits = world.room_bits, 0
        B._now.step()
        assert not B._now.there and len(g.named()) == 1
        world.room_bits = room


def test_what_it_needs_and_off():
    for more in ({"ALTA_CRAFT_BUTTON": "0"}, {"ALTA_STATION_WORK": "0"}, {"ALTA_CRAFT_BOXES": "0"}):
        with Ranch(**{**ON, **more}) as g:
            g.cabinet(stone=20)
            g.play(seconds=1.5)
            assert B._now is None and not any(n in g.server.world.producer.entities for n in range(B.FIRST, B.FIRST + 17))
            if W.level():
                assert g.named() == (EntityRef(g.server.world.bag.backpack_id),)


if __name__ == "__main__":
    run(globals())
