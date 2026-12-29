"""The game's two panels for a storage box, the shipping bin and the horse's bags (ds/world/box_panel.py), wear kept in a box (box_wear.py) and
the bin that is fetched in the morning (trading.py), in the whole server with a stand-in game: F to the last stack; refusals, a full backpack, no
room, a swap that fails, walking away, a rejoin, the save, a box taken down, and the switches off.
Standalone: `python tests/test_box_panel.py [part of a name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_item_moves import CONTAINER, action, read_shot                  # noqa: E402
from tests.test_loot_panel import Boxes, move                                   # noqa: E402
from tests.test_loot_drag import give, right_click, slot                        # noqa: E402
from tests.test_lost_gear import tap                                            # noqa: E402
from tests.test_rejoin import Clock                                             # noqa: E402
from tests.test_world_start import KEPT, One                                    # noqa: E402
from ds.world import box_panel as B, box_wear, loot_panel as P, producer, script_state, shop_window as W, sim, storage as S  # noqa: E402
from ds.world.inventory import EntityRef                                        # noqa: E402
from ds.world.purse import CURRENCY                                             # noqa: E402
from ds.world.trade import data                                                 # noqa: E402

BOX = "storage_box_common_t1"
ON = {"ALTA_BOX_PANEL": "1", "ALTA_STORAGE": "1", "ALTA_WINDOW_PAGES": "1", "ALTA_SHOP_WINDOW": "buy", "ALTA_DURABILITY": "1", "ALTA_BOX_WEAR": "1"}
WAIT = 1.2


class Own(Boxes):
    """test_loot_panel.Boxes at a box of the player's own."""

    def __init__(self, **more):
        S._kept.clear()                                  # one run of a server keeps its boxes from join to join: here each is a new run
        super().__init__("1", **{**ON, **more})

    def open(self):
        return self.s.panels.open == P.NAME and B._now.mine()

    def up(self, key=BOX):
        """Puts one up in front of the player."""
        s = self.s
        self.places = getattr(self, "places", 0) + 1
        x, y, z = s.world.player.position
        s.trade.yaw = s.commands.yaw = 0.0
        s.trade.placing.land = None
        s.trade.placing.spot = lambda *a, **k: (x + 200.0, y + 700.0 * self.places, z)
        before = set(s.trade.placing.up)
        s.trade.placing.put_up(key)
        self.number, = set(s.trade.placing.up) - before
        self.g.play(seconds=0.5)
        self.stand()
        return S.of(s.trade).box(self.number) if key in S.BOXES else None

    def stand(self, number=None, away=0.0):
        s = self.s
        x, y, z = s.world.things[number or self.number].place
        s.world.player.position = (x - 200 - away, y, z)
        s.trade.yaw = s.commands.yaw = 0.0
        self.g.play(seconds=0.4)

    def f(self):
        tap(self.g), self.g.play(seconds=WAIT)
        return self.open()

    def ledger(self):
        tiles = B._now.tiles
        inst = next(i for i in tiles._instances() if i["script"] == P.CONTAINER)
        self.values = inst["state"]["var_values"]
        out = {}
        for n, stack in (self.values[9].slots.items() if 9 in self.values else ()):
            entity = stack.values[0].entity_id
            assert entity in self.s.world.producer.entities, "named and not in the game"
            out[n] = (self.s.world.producer.entities[entity].archetype, stack.values[1])
        return out

    def store_all(self):
        done = self.s.panels.feed_click(self.s.body_entity_id, self.s.panels._frame[1], 3, "StoreAllItems")
        self.g.play(seconds=0.5)
        return done

    def click(self, event, state=P.P_BOX, seconds=1.0):
        done = self.s.panels.feed_click(self.s.body_entity_id, P.INSTANCE, state, event)
        self.g.play(seconds=seconds)
        return done

    def fine(self):
        bad = [x for x in self.g.faults.lines if any(w in x for w in ("BOX", "LOOT", "WORLD]", "ITEM", "SHIP", "TRADE", "PAGES", "STORAGE"))]
        assert not bad and not self.s.world_errors, (bad, self.s.world_errors, self.g.faults.lines)


def rows(goods_or_box):
    return {n: tuple(row[:2]) for n, row in sorted(goods_or_box.slots.items())}


def test_what_is_sent_and_when():
    with Own() as c:
        box = c.up()
        box.put("stone", 7, 18), box.put("potato", 2, 18)
        c.g.play(seconds=2.5)
        room = c.room()
        assert not c.ours() and P.SCRIPT not in c.body(), "at rest nothing of it is there"
        tap(c.g)
        assert not c.open() and len(c.ours()) == 3, "first the container and two things"
        c.g.play(seconds=WAIT)
        assert c.open() and (W._now is None or not W._now.open), "never the list page"
        body, tiles = c.body(), B._now.tiles
        at, state = body[P.SCRIPT]
        assert (at, state["parent"], state["branch_value"]) == (P.INSTANCE, 9, P.OPEN_BITS)
        v = state["var_values"]
        assert v[P.P_CONTAINER] == EntityRef(tiles.container) and v[P.P_LOOT] == EntityRef(c.number)
        assert [a.netid for a in body[279][1]["var_values"][3].items] == [1613, 203]
        assert B.ACTIVE_CONTAINER not in body[279][1]["var_values"], "ALTA_BOX_PANEL_STORE is off"
        assert sorted(c.ledger()) == [0, 1] and c.values[19].value == 18.0, c.values
        assert producer.encode_ds_payload([(at, P.SCRIPT, state)], 2).num_bits < P.PART_BITS
        print("   bits: all of it", room - c.room())
        assert c.click(P.CLOSE) and not c.open() and c.room() == room and rows(box) == {0: ("stone", 7), 1: ("potato", 2)}
        c.g.play(seconds=2.0)
        assert not c.ours() and P.SCRIPT not in c.body()
        c.fine()
    print("a storage box: the things first, the window after them, all of it gone again: OK")


def test_store_all_and_the_active_container():
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    names = script_state.load(script_state.VALUES_PATH)[f"{sim.ADIC_RECORDS[279]:016x}"]["modes"][2]["names"]
    assert names[B.ACTIVE_CONTAINER] == "ActiveContainer"
    kinds = lambda net: script_state.state_for(sim.ADIC_RECORDS[net], 2)["var_kinds"]      # noqa: E731
    assert kinds(279)[B.ACTIVE_CONTAINER] == kinds(P.SCRIPT)[P.P_CONTAINER], "an entity, as in the loot window"
    with Own(ALTA_BOX_PANEL_STORE="1") as c:
        box = c.up()
        give(c, "stone 12", "potato 4", "timber_base 3")
        locked, held = slot(c, "potato"), c.s.world.bag.slots[slot(c, "timber_base")][0]
        c.s.world.bag.locked.add(locked)
        c.s.world.bag.in_hands = lambda: [held]
        assert B.ACTIVE_CONTAINER not in c.body()[279][1]["var_values"], "not before it is open"
        assert c.f() and c.ledger() == {}, "an empty box opens too"
        state = c.body()[279][1]
        assert state["var_values"][B.ACTIVE_CONTAINER] == EntityRef(B._now.tiles.container)
        assert producer.encode_ds_payload([(7, 279, state)], 2)
        assert c.store_all() and rows(box) == {0: ("stone", 12)} and c.bag() == {"potato": 4, "timber_base": 3}
        c.g.play(seconds=1.0)
        assert list(c.ledger().values())[0][1] == 12
        assert c.click(P.CLOSE) and not c.store_all(), "a closed one takes nothing"
        assert B.ACTIVE_CONTAINER not in c.body()[279][1]["var_values"]
        c.fine()
    print("Store All, not what is locked or in the hand; the HUD's container only while it is open: OK")


def test_clicks_and_drags():
    with Own() as c:
        give(c, "stone 12", "timber_base 3", "potato 4")
        box, bag = c.up(), c.s.world.bag
        assert c.f()
        mine, pack = B._now.tiles.container, bag.backpack_id
        assert right_click(c, pack, slot(c, "stone")) and rows(box) == {0: ("stone", 12)}, "Deposit"
        assert move(c, pack, slot(c, "timber_base"), mine, 5) and rows(box) == {0: ("stone", 12), 5: ("timber_base", 3)}, "the slot it was dropped on"
        assert sorted(c.ledger()) == [0, 5]
        assert move(c, mine, 0, mine, 5) and rows(box) == {0: ("timber_base", 3), 5: ("stone", 12)}, "they change places in the box"
        assert move(c, mine, 5, mine, 7, 1) and rows(box) == {0: ("timber_base", 3), 5: ("stone", 6), 7: ("stone", 6)}, "half of it"
        assert move(c, mine, 7, mine, 5) and rows(box) == {0: ("timber_base", 3), 5: ("stone", 12)}, "and together again"
        assert move(c, pack, slot(c, "potato"), mine, 5), "another kind lies there: they change places"
        assert rows(box) == {0: ("timber_base", 3), 5: ("potato", 4)} and c.bag() == {"stone": 12}
        assert move(c, mine, 0, pack, slot(c, "stone")) and rows(box) == {0: ("stone", 12), 5: ("potato", 4)} and c.bag() == {"timber_base": 3}
        assert right_click(c, mine, 5) and c.bag() == {"timber_base": 3, "potato": 4} and rows(box) == {0: ("stone", 12)}
        assert move(c, mine, 0, pack, next(n for n in range(30) if n not in bag.slots), 2)       # Shift+Alt: one
        assert c.bag()["stone"] == 1 and rows(box) == {0: ("stone", 11)}
        assert not c.s.item_moves.feed(read_shot(action(98, 9, CONTAINER, 5, 0, "PrimaryAction", [
            ("entity", c.s.body_entity_id), ("number", 9)], (mine, 4, 23)))), "an empty slot"
        assert c.click(P.CLOSE)
        assert not right_click(c, mine, 0) and rows(box) == {0: ("stone", 11)}, "a closed one gives nothing"
        c.fine()
    print("take, put, drags in and out and within the box, a part of a stack, a swap: OK")


def test_nothing_is_lost_when_it_fails():
    with Own() as c:
        give(c, "stone 12", "timber_base 3")
        box, bag, giver = c.up(), c.s.world.bag, c.s.giver
        box.put("potato", 4, 18), box.put("axe_t1", 17, 18)
        assert c.f()
        mine, pack, real = B._now.tiles.container, bag.backpack_id, giver.give
        before = rows(box), c.bag(), dict(bag.slots)

        def none(key, count):
            raise ValueError("the backpack has no room")
        giver.give = none
        try:
            assert not move(c, pack, slot(c, "stone"), mine, 0), "a swap whose other half has no room"
            assert not right_click(c, mine, 0) and not move(c, mine, 0, pack, slot(c, "stone"))
            assert (rows(box), c.bag(), dict(bag.slots)) == before
            c.said.clear()
            assert c.click(P.LOOT_ALL, seconds=3.0) and c.open() and rows(box) == before[0], "Loot All with a full backpack: it stays open"
            assert c.said and "backpack is full" in c.said[-1], c.said
        finally:
            giver.give = real
        assert not right_click(c, pack, slot(c, "stone")), "the box is full"
        assert (rows(box), c.bag()) == before[:2]
        bag.locked.add(slot(c, "stone"))
        assert not move(c, mine, 0, pack, slot(c, "stone")) and (rows(box), c.bag()) == before[:2], "a locked stack does not change places"
        bag.locked.clear()
        assert not c.s.trade.placing.up.get(-1)
        try:
            c.s.trade.placing.take(c.number)
            raise AssertionError("taken down with things in it")
        except ValueError as ex:
            assert "cannot be carried" in str(ex)
        c.s.world.bag.in_hands = lambda: [bag.slots[slot(c, "stone")][0]]
        assert not right_click(c, pack, slot(c, "stone")) and (rows(box), c.bag()) == before[:2]
        c.fine()
    print("no room, a full box, a lock, the hand, taking it down: nothing lost, nothing made: OK")


def test_loot_all_and_a_big_box():
    with Own() as c:
        box = c.up("storage_box_rare_t4")
        for key, n in (("stone", 9), ("potato", 25), ("axe_t1", 2)):
            box.put(key, n, 48)
        assert c.f() and c.click(P.LOOT_ALL, seconds=4.0)
        assert c.bag() == {"stone": 9, "potato": 25, "axe_t1": 2} and not box.slots and not c.open(), (c.bag(), rows(box))
        assert c.number in c.s.world.things, "an empty box of one's own stays"
        c.fine()
    with Own() as c:                                     # more stacks than a ledger was ever sent with
        box = c.up("storage_box_rare_t4")
        box.put("axe_t1", 40, 48)
        assert c.f() and 1 <= len(c.ledger()) <= B.MOST_TILES and c.values[19].value == 48.0
        print("   of 40 stacks", len(c.ledger()), "have a tile")
        first = B._now.tiles.container
        for n in range(3):
            assert right_click(c, first, n)
        c.g.play(seconds=2.0)
        assert 3 not in rows(box) or 3 in c.ledger()
        assert len(rows(box)) == 37 and c.bag() == {"axe_t1": 3}
        c.click(P.LOOT_ALL, seconds=14.0)
        assert len(rows(box)) + c.bag()["axe_t1"] == 40 and c.open(), "what finds no room stays"
        c.fine()
    print("Loot All, and a box with more than the window shows: OK")


def test_ways_out_and_no_room():
    with Own() as c:
        box = c.up()
        box.put("stone", 7, 18)
        assert c.f()
        c.g.play(53, seconds=0.2), c.g.play(seconds=2.0)         # Tab
        assert not c.open() and not c.ours() and B._now.tiles.container is None
        assert c.f()
        c.stand(away=1500.0)
        c.g.play(seconds=2.5)
        assert not c.open() and not c.ours() and rows(box) == {0: ("stone", 7)}
        c.stand(), tap(c.g), c.stand(away=1500.0)        # gone before it came
        c.g.play(seconds=2.5)
        assert not c.open() and not c.ours()
        c.stand()
        real = P.LootPanel._add
        P.LootPanel._add = lambda self, key, more=0: None
        try:
            assert not c.f() and W._now.open and W._now.page.title() == S.name_of(BOX), "no room: the list page, as before"
        finally:
            P.LootPanel._add = real
        W._now.hide()
        c.g.play(seconds=0.5)
        assert c.f()
        c.s.world.remove_thing(c.number)                 # /despawn while it is open: its things wait for the next box
        c.g.play(seconds=2.5)
        assert not c.open() and not c.ours()
        S.of(c.s.trade).tidy()
        assert list(S.of(c.s.trade).kept.values()) == [{"0": ["stone", 7.0]}]
        assert rows(c.up()) == {0: ("stone", 7)}
        c.fine()
    print("Tab, walking away, no room (the page), the box gone while it is open: OK")


def test_the_loot_window_beside_it():
    """Both windows in one join: each opens at its own things, and the other's requests go where they belong."""
    with Own() as c:
        box = c.up()
        own = c.number
        box.put("potato", 3, 18)
        assert c.f() and c.click(P.CLOSE)
        x, y, z = c.s.world.player.position
        chest = c.s.loot.add_box("chest_hideout_stash", (x + 100, y + 3000, z))
        c.g.play(seconds=0.5)
        c.stand(chest)
        assert not c.f() and c.s.panels.open == P.NAME and c.s.loot.window.mine() and not B._now.mine()
        assert P._open_now() is P._now and c.body()[P.SCRIPT][1]["var_values"][P.P_LOOT] == EntityRef(chest)
        stone = next(n for n, stack in P._now.stacks().items() if stack.key == "stone")
        assert right_click(c, P._now.container, stone) and c.bag() == {"stone": 7}
        assert c.click(P.CLOSE) and c.s.panels.open is None
        c.stand(own)
        assert c.f() and right_click(c, c.s.world.bag.backpack_id, slot(c, "stone")) and rows(box) == {0: ("potato", 3), 1: ("stone", 7)}
        c.fine()
    print("a chest and a storage box, one after the other: OK")


def wear_down(c, key, now):
    entity = next(row[0] for row in c.s.world.bag.slots.values() if row[1] == key)
    keeper = c.s.gameplay.durability
    keeper.track(entity, key)
    keeper.state[entity]["now"], keeper.state[entity]["life"] = float(now), 33.0


def worn(c, key):
    keeper = c.s.gameplay.durability
    return sorted(((keeper.state[row[0]]["now"], keeper.state[row[0]]["life"]) if row[0] in keeper.state else None
                  for row in c.s.world.bag.slots.values() if row[1] == key), key=str)


def test_wear():
    with Own() as c:
        give(c, "axe_t1")
        wear_down(c, "axe_t1", 11)
        box = c.up()
        assert c.f() and right_click(c, c.s.world.bag.backpack_id, slot(c, "axe_t1"))
        assert box.extras == {0: {"now": 11.0, "life": 33.0}} and box.dump() == {"0": ["axe_t1", 1.0, {"now": 11.0, "life": 33.0}]}
        again = S.Box(BOX)
        again.load(box.dump())
        assert again.dump() == box.dump()
        assert right_click(c, B._now.tiles.container, 0) and worn(c, "axe_t1") == [(11.0, 33.0)] and not box.extras
        c.click(P.CLOSE)
        store = S.of(c.s.trade)                          # by the chat and by the page the same
        assert "Put" in store.put(c.number, "axe_t1") and box.extras
        assert "Out of" in store.take_out(c.number, "all")
        c.g.play(seconds=1.0)
        assert worn(c, "axe_t1") == [(11.0, 33.0)] and not box.slots
        from ds.world import shop_pages, weapon_mods
        store.put(c.number, "axe_t1")
        page = shop_pages.Box(W.current(c.s.trade), c.number, store, c.number)
        assert "Out of" in page._take(["axe_t1"])
        c.g.play(seconds=1.0)
        assert worn(c, "axe_t1") == [(11.0, 33.0)] and not box.slots
        c.fine()
    with Own(ALTA_WEAPON_MODS="1") as c:
        give(c, "shotgun_double_barrel")
        mods, bag = weapon_mods._active, c.s.world.bag
        mods.on[bag.slots[slot(c, "shotgun_double_barrel")][0]] = ["some_mod"]
        box = c.up()
        assert c.f() and right_click(c, bag.backpack_id, slot(c, "shotgun_double_barrel")) and box.extras[0]["mods"] == ["some_mod"]
        assert right_click(c, B._now.tiles.container, 0)
        assert mods.on[bag.slots[slot(c, "shotgun_double_barrel")][0]] == ["some_mod"]
        c.fine()
    with Own(ALTA_BOX_WEAR="0", ALTA_BOX_PANEL="0", ALTA_BAGS_PANEL="0") as c:      # off: gear.py keeps the wear, as a list for the whole box
        c.s.gameplay.durability.state.clear()            # the wear of the servers before, of things with the same numbers
        give(c, "pickaxe_t1")
        wear_down(c, "pickaxe_t1", 11)
        box = c.up()
        S.of(c.s.trade).put(c.number, "pickaxe_t1")
        assert not box.extras and box.dump() == {"0": ["pickaxe_t1", 1.0], "gear": [["pickaxe_t1", {"w": [11.0, 33.0]}]]}
        again = S.Box(box.key)                           # the same box, read by a server that has the window
        os.environ["ALTA_BOX_PANEL"] = "1"
        again.load(box.dump())
        os.environ["ALTA_BOX_PANEL"] = "0"
        assert again.extras == {0: {"now": 11.0, "life": 33.0}} and not again.gear
        S.of(c.s.trade).take_out(c.number, "all")
        c.g.play(seconds=1.0)
        assert c.bag()["pickaxe_t1"] == 1 and worn(c, "pickaxe_t1") == [(11.0, 33.0)]
        c.fine()
    print("a worn axe and a gun's mods over a box, by window, chat and page: OK")


def test_two_of_a_kind_change_places():
    """FOUND by the review of 28 December: the things changed slots and their entities did not, so both came out as good as the better one."""
    from ds.world import gear, weapon_mods
    more = {"ALTA_ITEM_QUALITY": "craft,loot", "ALTA_WEAPON_MODS": "1"}

    def there(c, key):
        """{slot of the backpack: (quality, wear, mods)} of the things of this kind."""
        out = {}
        for n, (entity, k, _) in sorted(c.s.world.bag.slots.items()):
            if k == key:
                rec = gear.record(entity, k)
                out[n] = (rec.get("q", 0), rec.get("w"), weapon_mods._active.on.get(entity))
        return out

    def store(c, key, make):
        """Two of them, `make` makes the first one special, both into the box: slot 0 and slot 1. -> what is special, its entity"""
        give(c, key, key)
        bag = c.s.world.bag
        first, second = [n for n, row in sorted(bag.slots.items()) if row[1] == key]
        entity = bag.slots[first][0]
        make(entity)
        special = there(c, key)[first]
        assert special != (0, None, None) and there(c, key)[second] == (0, None, None)
        assert right_click(c, bag.backpack_id, first) and right_click(c, bag.backpack_id, second)
        return special, entity
    kinds = {"axe_t4": lambda c: lambda e: gear.put_back(e, "axe_t4", {"q": 3, "w": [40.0, 50.0]}),
             "shotgun_double_barrel": lambda c: lambda e: weapon_mods._active.on.__setitem__(e, ["some_mod"])}
    for key, make in kinds.items():
        with Own(**more) as c:
            box = c.up()
            assert c.f()
            special, entity = store(c, key, make(c))
            tiles, bag = B._now.tiles, c.s.world.bag
            assert tiles.stacks()[0].entity == entity
            assert move(c, tiles.container, 0, tiles.container, 1), c.said
            assert tiles.stacks()[1].entity == entity, "the thing goes with its condition, and its tile with it"
            assert box.extras.get(1) and not box.extras.get(0)
            assert right_click(c, tiles.container, 0) and right_click(c, tiles.container, 1) and not box.slots
            assert list(there(c, key).values()) == [(0, None, None), special], there(c, key)
            # To a free slot, and one of the backpack for one of the same kind in the box: each stays what it is.
            assert right_click(c, bag.backpack_id, 0) and right_click(c, bag.backpack_id, 1)
            assert move(c, tiles.container, 1, tiles.container, 5) and tiles.stacks()[5].entity == entity and sorted(box.slots) == [0, 5]
            assert right_click(c, tiles.container, 0) and list(there(c, key).values()) == [(0, None, None)]
            assert move(c, bag.backpack_id, slot(c, key), tiles.container, 5), c.said
            assert list(there(c, key).values()) == [special] and not box.extras
            c.fine()
        with Own(**more) as c:                           # and when the tile is another's all the same (the box was changed past the window)
            box = c.up()
            assert c.f()
            special, _ = store(c, key, make(c))
            tiles = B._now.tiles
            box.extras[1] = box.extras.pop(0)
            assert right_click(c, tiles.container, 0) and right_click(c, tiles.container, 1)
            assert list(there(c, key).values()) == [(0, None, None), special], there(c, key)
            c.fine()
    print("two of a kind, one of them special, change places in a box: OK")


def test_two_of_a_kind_in_the_bags():
    """The horse's bags go the same way."""
    from ds.world import gear
    with Own(ALTA_BAGS_PANEL="1", ALTA_BOX_PANEL="0", ALTA_HORSES="1", ALTA_MOUNTS="1", ALTA_ITEM_QUALITY="craft,loot") as c:
        animal = _animal(c).animal
        assert z(c)
        give(c, "axe_t4", "axe_t4")
        bag, tiles = c.s.world.bag, B._now.tiles
        gear.put_back(bag.slots[0][0], "axe_t4", {"q": 3})
        assert right_click(c, bag.backpack_id, 0) and right_click(c, bag.backpack_id, 1)
        assert move(c, tiles.container, 0, tiles.container, 1), c.said
        assert right_click(c, tiles.container, 0) and right_click(c, tiles.container, 1) and not animal.bags
        assert [gear.record(row[0], row[1]).get("q", 0) for _, row in sorted(bag.slots.items())] == [0, 3]
        c.fine()
    print("two of a kind in the horse's bags: OK")


def test_the_bin():
    with Own() as c:                                     # without the morning: its page, which sells
        c.up("shipping_bin")
        assert not c.f() and W._now.open
    with Own(ALTA_SHOP_RULES="bin", ALTA_MAIL="1") as c:
        give(c, "stone 12", "potato 2")
        box, store = c.up("shipping_bin"), S.of(c.s.trade)
        assert c.f() and right_click(c, c.s.world.bag.backpack_id, slot(c, "stone")) and rows(box) == {0: ("stone", 12)}
        real = store.price
        store.price = lambda key: 0.0 if key == "potato" else real(key)
        assert not right_click(c, c.s.world.bag.backpack_id, slot(c, "potato")) and c.bag() == {"potato": 2}, "nobody buys it"
        assert c.click(P.CLOSE)
        assert not [x for x in c.g.faults.lines if "BOX" in x or "STORAGE" in x], c.g.faults.lines
    print("the bin: the window when it is fetched in the morning, only what somebody buys: OK")


def _animal(c):
    c.g.say("/money 500", 0.5)
    stable = c.s.stable
    stable.near_keeper = None
    if stable.animal is None:                            # a second server of this test finds the mule in the save
        assert "bought" in stable.buy("mule"), stable.animal
    c.g.play(seconds=1.0)
    c.number = stable.number
    assert c.number is not None
    c.stand()
    return stable


def z(c):
    c.g.play(seconds=0.2), c.g.play(26, seconds=0.13), c.g.play(seconds=WAIT)
    return c.open()


def test_the_bags():
    with Own(ALTA_BAGS_PANEL="1", ALTA_BOX_PANEL="0", ALTA_HORSES="1", ALTA_MOUNTS="1") as c:
        stable = _animal(c)
        give(c, "stone 12", "potato 4", "axe_t1")
        wear_down(c, "axe_t1", 9)
        riding = c.s.riding
        assert not c.f() and riding.state != "off", "F gets on, as before"
        c.g.play(26, seconds=0.2), c.g.play(seconds=3.0)
        if riding.state != "off":
            c.g.play(26, seconds=0.2), c.g.play(seconds=3.0)
        assert riding.state == "off" and not stable.ridden and not c.open(), "Z on its back gets off"
        c.stand()
        assert z(c) and riding.state == "off", "Z opens the bags, and nobody gets on"
        bag, mine = c.s.world.bag, B._now.tiles.container
        assert c.ledger() == {} and c.values[19].value == 6.0
        for key in ("stone", "axe_t1", "potato"):
            assert right_click(c, bag.backpack_id, slot(c, key)), key
        assert stable.animal.bags == [["stone", 12.0], ["axe_t1", 1.0, {"now": 9.0, "life": 33.0}], ["potato", 4.0]] and not c.bag()
        assert sorted(c.ledger()) == [0, 1, 2]
        assert right_click(c, mine, 0) and c.bag() == {"stone": 12} and [r[0] for r in stable.animal.bags] == ["axe_t1", "potato"]
        assert sorted(B._now.goods.rows()) == [1, 2], "the others keep their slots"
        from ds.world import horses
        assert horses.Animal.load(stable.animal.dump()).bags == stable.animal.bags, "over the save"
        assert "axe_t1 x1" in stable.bags_text()
        for _ in range(4):
            give(c, "axe_t1")
        for _ in range(4):
            assert right_click(c, bag.backpack_id, slot(c, "axe_t1"))
        assert len(stable.animal.bags) == 6 and not right_click(c, bag.backpack_id, slot(c, "stone")), "six slots and no more"
        assert c.click(P.LOOT_ALL, seconds=5.0) and not c.open() and not stable.animal.bags
        assert c.bag() == {"stone": 12, "potato": 4, "axe_t1": 5} and (9.0, 33.0) in worn(c, "axe_t1")
        assert "into the bags" in stable.stow("axe_t1", 5) and len(stable.animal.bags) == 5 and "axe_t1" not in c.bag()
        assert "out of the bags" in stable.unstow("axe_t1") and not stable.animal.bags
        c.g.play(seconds=1.0)
        assert c.bag()["axe_t1"] == 5 and (9.0, 33.0) in worn(c, "axe_t1")
        c.stand()
        assert z(c)
        stable.ridden = True                             # somebody gets on
        c.g.play(seconds=1.0)
        assert not c.open()
        stable.ridden = False
        c.fine()
    with Own(ALTA_BAGS_PANEL="1", ALTA_BOX_PANEL="0", ALTA_HORSES="1", ALTA_MOUNTS="1", ALTA_PROMPTS="0") as c:
        _animal(c)
        assert c.f() and c.s.riding.state == "off" and c.click(P.CLOSE), "without the buttons Z is the only key to get on: F opens them"
        c.g.play(seconds=1.0)
        assert not z(c) and c.s.riding.state != "off"
        c.fine()
    with Own(ALTA_BAGS_PANEL="0", ALTA_HORSES="1", ALTA_MOUNTS="1") as c:
        _animal(c)
        assert not z(c) and c.s.riding.state != "off", "off: Z gets on, as before"
        c.fine()
    print("the bags of the own mule: OK")


def test_the_bags_in_the_save():
    from ds.world import horses
    bags = [["stone", 5.0], ["axe_t1", 1.0, {"now": 3.0, "life": 9.0}]]
    saved = horses.Animal(1, "mule", "Mule", (0.0, 0.0, 0.0), bags=bags).dump()
    assert [[str(k), float(c)] for k, c in saved["bags"]] == [["stone", 5.0], ["axe_t1", 1.0]], "a server from before reads pairs, or loses the animal"
    assert horses.Animal.load(saved).bags == bags
    del saved["bag_wear"]
    assert horses.Animal.load({**saved, "bags": bags}).bags == bags, "a save with the wear in the row"
    assert "bag_wear" not in horses.Animal(1, "mule", "Mule", (0.0, 0.0, 0.0), bags=bags[:1]).dump()
    print("the wear of a thing in the bags lies beside the rows of the save: OK")


def _left(name, **more):
    """Left while it is on its way and while it is open; with a new server over the same file at the end."""
    settings = {**ON, "ALTA_TRADE": "1", "ALTA_LOOT": "drops", "ALTA_SAVE_WORLD": "1", **more}

    def ahead(v):
        (number, _), = v.s.trade.placing.up.items()
        x, y, z = v.world.things[number].place
        v.play((x - 150, y, z), seconds=1.0)
        return number, S.of(v.s.trade).box(number)

    with Clock() as clock:
        v = One(name, clock, **settings)
        v.join(seconds=3.0)
        x, y, z = v.world.player.position
        v.s.trade.placing.land = None
        v.s.trade.placing.spot = lambda *a, **k: (x + 900.0, y, z)
        v.s.trade.placing.put_up(BOX)
        number, box = ahead(v)
        box.put("stone", 7, 18), box.put("axe_t1", 1, 18, {"now": 5.0, "life": 6.0})
        for wait in (0.1, 1.5):
            number, box = ahead(v)
            assert B.at_thing(v.s.trade, number)
            v.play(seconds=wait)
            assert B._now.mine() is (wait > 1), wait
            v.leave()
            v.join(place=False, seconds=3.0)
            assert not v.s.panels.shown and not [n for n in v.world.producer.entities if n in P.NUMBERS]
            assert rows(ahead(v)[1]) == {0: ("stone", 7), 1: ("axe_t1", 1)}, rows(ahead(v)[1])
        had = sum(n for _, key, n in v.world.bag.slots.values() if key == "stone")
        number, box = ahead(v)
        assert B.at_thing(v.s.trade, number)
        v.play(seconds=1.5)
        assert "stone out of" in B._now.out(0)
        v.play(seconds=1.0)
        v.leave()
        v = One(name, clock, **settings)                 # a new server, the same file
        v.join(place=False, seconds=3.0)
        number, box = ahead(v)
        assert rows(box) == {1: ("axe_t1", 1)} and box.extras == {1: {"now": 5.0, "life": 6.0}}, (rows(box), box.extras)
        assert sum(n for _, key, n in v.world.bag.slots.values() if key == "stone") == had + 7
        assert v.s.world_errors == 0
        v.leave()


def test_left_while_it_is_open_and_the_save():
    _left("box_panel_new")
    _left("box_panel_kept", **KEPT)
    print("left while it is open, joined again, and a new server with the same file: OK")


def test_with_the_whole_start_file():
    from tests.test_everything import switches
    from tests.test_trade_play import Started
    more = {"ALTA_BOX_PANEL": "1", "ALTA_BAGS_PANEL": "1", "ALTA_BOX_PANEL_STORE": "1", "ALTA_BOX_WEAR": "1", "ALTA_SHOP_RULES": "bin"}
    with Started(**{**switches(), **more}) as g:
        s = g.server
        g.play(seconds=4.5)
        x, y, z = s.world.player.position
        s.trade.placing.land = None
        s.trade.placing.spot = lambda *a, **k: (x + 150.0, y, z)
        before = set(s.trade.placing.up)
        s.trade.placing.put_up(BOX)
        number, = set(s.trade.placing.up) - before
        box = S.of(s.trade).box(number)
        for key, n in (("stone", 7), ("wooden_bow", 1), ("shirt_t0", 1), ("arrows_tier1", 30), ("potato", 2)):
            box.put(key, n, 18)
        room = s.world.room_bits - s.world.used_bits()
        assert B.at_thing(s.trade, number)
        g.play(seconds=1.5)
        tiles = B._now.tiles
        assert B._now.mine() and s.panels.shown == [P.NAME]
        print("   free bits before", room, "with the window", s.world.room_bits - s.world.used_bits(), "tiles",
              sum(stack.entity is not None for stack in tiles.stacks().values()), "of", len(box.slots))
        g.play(seconds=2.0)
        assert s.panels.feed_click(s.body_entity_id, P.INSTANCE, P.P_BOX, P.LOOT_ALL)
        g.play(seconds=4.0)
        assert not s.panels.shown and not box.slots, (s.panels.shown, box.slots)
        assert not g.faults.lines and not s.world_errors, (g.faults.lines, s.world_errors)
    print("with the whole start file: OK")


def digest() -> str:
    """Everything this server sends in one visit with a storage box, a bin and a mule, the switches of this file off."""
    import hashlib
    import random
    from tests.test_trade_play import Started
    random.seed(5)
    said = hashlib.sha256()
    with Started(ALTA_STORAGE="1", ALTA_WINDOW_PAGES="1", ALTA_SHOP_WINDOW="buy", ALTA_HORSES="1", ALTA_LOOT_PANEL="1", ALTA_LOOT_WINDOW="1",
                 ALTA_WILDLIFE="0", ALTA_SPAWNS="barrel@300,0,0", ALTA_LOOT_SEED="4") as g:
        s, real = g.server, producer.encode_ds_payload

        def told(*a, **k):
            out = real(*a, **k)
            said.update(bytes(out.data) if hasattr(out, "data") else repr(out.__dict__).encode())
            return out
        producer.encode_ds_payload = told
        try:
            x, y, z = s.world.player.position
            s.trade.placing.land = None
            for n, key in enumerate((BOX, "shipping_bin")):
                s.trade.placing.spot = lambda *a, n=n, **k: (x + 200.0, y + 700.0 * (n + 1), z)
                s.trade.placing.put_up(key)
                g.play(seconds=0.5)
                number = max(s.trade.placing.up)
                s.world.player.position = (x, y + 700.0 * (n + 1), z)
                s.trade.yaw = s.commands.yaw = 0.0
                g.say("/camp put stone"), g.play(25, seconds=0.13), g.play(seconds=1.0)
                assert s.panels.open == "shop", s.panels.open
                g.play(53, seconds=0.2), g.play(seconds=0.5)
                g.say("/camp ship"), g.say("/camp take all"), g.play(seconds=1.0)
                assert number in s.world.things
        finally:
            producer.encode_ds_payload = real
        assert not s.world_errors
    return said.hexdigest()


def test_off():
    """The same visit in a process of its own with this folder's server and with the one it was made from (where that is there)."""
    import subprocess
    from pathlib import Path
    with Own(ALTA_BOX_PANEL="0") as c:
        assert B._now is None and P._other is None
        box = c.up()
        box.put("stone", 7, 18)
        assert not c.f() and W._now.open and not c.ours(), "its page, as before"
        c.fine()
    here = Path(__file__).resolve().parents[1]
    base = Path(os.environ.get("ALTA_TEST_BASE", here.parents[1] / "base"))
    if not (base / "ds").is_dir():
        print("off: the page as before: OK (no base folder to compare the bytes with)")
        return
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import ds, tests; "
            "tests.__path__.append(sys.argv[2]); "
            "src = open(sys.argv[2] + '/test_box_panel.py', encoding='utf-8').read(); start = src.index('def digest'); "
            "end = src.index('def test_off'); ns = {}; from ds.world import producer; ns.update(producer=producer, BOX='storage_box_common_t1'); "
            "exec(src[start:end], ns); print('DIGEST', ns['digest'](), ds.__file__)")
    out = []
    for folder in (base, here):
        env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
        env.update(PYTHONPATH=str(folder), PYTHONDONTWRITEBYTECODE="1", ALTA_WORLD_PACKETS="24", PYTHONHASHSEED="0")
        said = subprocess.run([sys.executable, "-c", code, str(folder), str(here / "tests")], cwd=folder, env=env, capture_output=True, text=True, timeout=150)
        line = next((x for x in said.stdout.splitlines() if x.startswith("DIGEST")), None)
        assert line, said.stderr[-2000:]
        assert str(folder) in line
        out.append(line.split()[1])
    assert out[0] == out[1], out
    print("off: the page as before, and the same bytes as the server this was made from: OK")


if __name__ == "__main__":
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and wanted in name:
            test()
