"""One thing out of a chest and into it, Loot All, and laying something down, while the messages to the game are full: what the owner
reported on 26 December 2026 (his bugs 34, 35, 36, 52 and 65). ds/world/give.py (using, there, let_go), loot_panel.py (Lent, put_in),
loot_drag.py, loot_window.py, item_moves.py and red_message.take_back, in the whole server with a stand-in game.
Standalone: `python tests/test_loot_moves.py [part of a name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_item_moves import action, read_shot                              # noqa: E402
from tests.test_loot_drag import give, right_click, slot, total                  # noqa: E402
from tests.test_loot_panel import Boxes, move                                    # noqa: E402
from tests.test_loot_window import HOLDS, MONEY                                  # noqa: E402
from tests.test_lost_gear import cash, tap                                       # noqa: E402
from ds.world import hud_status, loot_drag as D, loot_panel as P, loot_window as LW, red_message   # noqa: E402

KINDS = ("stone", "potato", "timber_base", "arrows_tier1", "bandage_t1", "wooden_bow", "shirt_t0", "pants_t0", "plant_fiber",
         "coal", "sulfur", "clay", "flint", "bone", "feather", "leather", "rope", "nails", "cloth", "sand")


def crowded(c, free=0):
    """So much is around the player that only `free` bits of the messages are left."""
    world = c.s.world
    world.room_bits = world.used_bits(wild=False) + free


def answered(c, late=2):
    """From now on the game says of each world message that it came, `late` messages later (the stand-in game of the tests never does)."""
    send, waiting = c.s._send_world_message, []

    def sent(addr, t0, prod, now):
        out = send(addr, t0, prod, now)
        waiting.append((prod, prod.sent))
        if len(waiting) > late:
            c.s._world_message_answer(waiting.pop(0), True)
        return out
    c.s._send_world_message = sent


def entity_at(c, key):
    return P._now.stacks()[c.at(key)].entity


def all_there(c):
    """Every thing the backpack or a tile names is in the game, and stays there."""
    world = c.s.world
    c.g.play(seconds=5.0)                                # longer than give._tidy and loot_panel._drop need
    for entity, key, _ in world.bag.slots.values():
        assert entity in world.producer.entities and not world.producer.entities[entity].leaving, (entity, key)
    if P._now.container is not None:
        c.ledger()


def drop(c, at):
    c.n = getattr(c, "n", 0) + 1
    me = c.s.body_entity_id
    w = action(c.n, 9, "DR_PlayerBody_HUD", 5, 0, "Drop", [("entity", me), ("entity", c.s.world.bag.backpack_id), ("number", at), ("number", 0)], (me, 4, 62))
    done = c.s.item_moves.feed(read_shot(w))
    c.g.play(seconds=0.5)
    return done


def test_34_one_thing_out_of_a_box_in_a_full_world():
    with Boxes() as c:
        give(c, "timber_base 3")
        box, bag = c.chest(), c.s.world.bag
        assert c.f()
        tile = entity_at(c, "stone")
        crowded(c)
        assert right_click(c, P._now.container, c.at("stone")), c.g.faults.lines
        assert c.bag() == {"timber_base": 3, "stone": 7} and "stone" not in box.holds and c.open(), (c.bag(), box.holds)
        assert bag.slots[slot(c, "stone")][0] == tile, "it is the thing the tile showed"
        tile = entity_at(c, "potato")
        assert move(c, P._now.container, c.at("potato"), bag.backpack_id, 17), c.g.faults.lines
        assert bag.slots[17] == (tile, "potato", 2), "and it lies where it was dropped"
        assert box.holds == {MONEY: 5} and not c.said
        all_there(c)
        assert c.click(P.CLOSE)
        all_there(c)
        assert c.bag() == {"timber_base": 3, "stone": 7, "potato": 2}
        c.fine()
    print("one thing by a right click and by a drag, with no room for an entity more: OK")


def test_34_it_is_there_in_the_same_step():
    with Boxes() as c:
        c.chest()
        assert c.f()
        drag = c.s.loot.window.drag
        drag.out(c.s.loot.window.box, c.at("stone"), None)
        assert [k for _, k, _ in c.s.world.bag.slots.values()] == ["stone"] and "stone" not in [k for k, _ in c.ledger().values()]
        c.fine()
    print("out of the one ledger and in the other with the same message: OK")


def test_34_a_part_of_a_stack():
    with Boxes() as c:                                   # room: an entity of its own, as ever
        c.chest()
        assert c.f() and move(c, P._now.container, c.at("stone"), c.s.world.bag.backpack_id, 5, 2)
        assert c.s.world.bag.slots[5][1:] == ("stone", 1) and c.s.world.bag.slots[5][0] != entity_at(c, "stone")
        c.fine()
    with Boxes() as c:                                   # none, and without the switch: words, and nothing moved
        box = c.chest()
        assert c.f()
        crowded(c, 600)
        assert not move(c, P._now.container, c.at("stone"), c.s.world.bag.backpack_id, 5, 2)
        assert not c.bag() and box.holds == HOLDS and c.said == ["Too much is around you: try it farther off"], c.said
        c.fine()
    with Boxes(ALTA_LOOT_SPLIT="1") as c:                # none, and with it: both name one entity, and every way of ending goes well
        box, bag, world = c.chest(), c.s.world.bag, c.s.world
        assert c.f()
        crowded(c, 1000)
        one = entity_at(c, "stone")
        assert move(c, P._now.container, c.at("stone"), bag.backpack_id, 5, 2), c.said
        assert bag.slots[5] == (one, "stone", 1) and box.holds["stone"] == 6 and entity_at(c, "stone") == one
        all_there(c)
        assert right_click(c, bag.backpack_id, 5) and box.holds["stone"] == 7 and not c.bag(), "put back"
        all_there(c)
        assert entity_at(c, "stone") == one and one in world.producer.entities
        assert move(c, P._now.container, c.at("stone"), bag.backpack_id, 5, 2) and c.click(P.CLOSE)
        all_there(c)
        assert bag.slots[5] == (one, "stone", 1) and total(c, "stone") == 7
        bag.slots.clear()
        c.g.play(seconds=6.0)
        assert world.producer.entities[one].leaving and not c.ours()
        c.fine()
    print("a part of a stack: with room, without, and with ALTA_LOOT_SPLIT: OK")


def test_35_what_is_put_in_has_its_tile_at_once():
    with Boxes() as c:
        give(c, "timber_base 3", "stone 12")
        box, bag, pack = c.chest(), c.s.world.bag, c.s.world.bag.backpack_id
        assert c.f()
        wood, (thing, _, _) = slot(c, "timber_base"), bag.slots[slot(c, "timber_base")]
        crowded(c)
        assert c.s.item_moves._try("PrimaryAction", lambda: c.s.item_moves.use(bag, wood)), c.said
        assert "timber_base" not in c.bag() and box.holds["timber_base"] == 3
        assert 3 in [n for _, n in c.ledger().values()] and entity_at(c, "timber_base") == thing, "it is in the window in the same moment"
        all_there(c)
        # A part of a stack needs an entity of its own. There is no room for one: it stays, and he is told.
        assert not move(c, pack, slot(c, "stone"), P._now.container, None, 1) or box.holds["stone"] > 7, "onto the stack that is there"
        del box.holds["stone"]
        before = dict(box.holds), c.bag()
        crowded(c, 600)
        assert not move(c, pack, slot(c, "stone"), P._now.container, None, 1)
        assert (box.holds, c.bag()) == before and c.said == ["Too much is around you to put a part of it in"], c.said
        # And out again.
        assert right_click(c, P._now.container, c.at("timber_base")) and c.bag()["timber_base"] == 3 and bag.slots[slot(c, "timber_base")][0] == thing
        all_there(c)
        c.fine()
    print("a right click in the backpack with a chest open: seen in the chest at once, or it stays: OK")


def test_35_of_two_of_a_kind_the_one_that_was_clicked():
    """The chest keeps what is special about its things as a list for the kind: the tile that is clicked gets its own."""
    from ds.world import gear
    with Boxes(ALTA_ITEM_QUALITY="craft,loot", ALTA_DURABILITY="1") as c:
        give(c, "axe_t4", "axe_t4")
        bag = c.s.world.bag
        c.s.gameplay.durability.state.clear()            # of the servers before, things with the same numbers
        best, plain = (bag.slots[n][0] for n in (0, 1))
        gear.put_back(best, "axe_t4", {"q": 3, "w": [40.0, 50.0]})
        c.chest()
        assert c.f() and right_click(c, bag.backpack_id, 0) and right_click(c, bag.backpack_id, 1), c.said
        tiles = {stack.entity: n for n, stack in P._now.stacks().items()}
        assert right_click(c, P._now.container, tiles[plain])
        assert bag.slots[slot(c, "axe_t4")][0] == plain and not gear.record(plain, "axe_t4"), gear.record(plain, "axe_t4")
        assert right_click(c, P._now.container, c.at("axe_t4"))
        assert gear.record(best, "axe_t4") == {"q": 3, "w": [40.0, 50.0]} and c.bag() == {"axe_t4": 2}
        assert "axe_t4" not in c.box.extras or not c.box.extras["axe_t4"].get(gear.PART)
        c.fine()
    print("two of a kind in a chest, the plain one clicked first: OK")


def test_35_they_change_places():
    with Boxes() as c:
        give(c, "timber_base 3", "bandage_t1 1")
        box, bag, pack = c.chest(), c.s.world.bag, c.s.world.bag.backpack_id
        assert c.f()
        wood, (thing, _, _), tile = slot(c, "timber_base"), bag.slots[slot(c, "timber_base")], entity_at(c, "stone")
        crowded(c)
        assert move(c, pack, wood, P._now.container, c.at("stone")), c.said
        assert bag.slots[wood] == (tile, "stone", 7) and box.holds["timber_base"] == 3 and entity_at(c, "timber_base") == thing
        assert move(c, P._now.container, c.at("timber_base"), pack, wood), c.said
        assert bag.slots[wood] == (thing, "timber_base", 3) and box.holds["stone"] == 7 and entity_at(c, "stone") == tile
        all_there(c)
        c.fine()
    print("two stacks change places in a full world: OK")


def test_36_laid_down_or_it_stays_and_never_a_fault():
    with Boxes(ALTA_ITEM_DROP="1") as c:
        give(c, "stone 12", "timber_base 3")
        world, many = c.s.world, len(c.s.world.things)
        crowded(c)
        assert drop(c, slot(c, "stone")), c.said         # what it took in the backpack is room enough for the sack
        assert len(world.things) == many + 1 and "stone" not in c.bag() and total(c, "stone") == 12 and not c.said
        room = world.room_bits
        c.g.play(seconds=5.0)
        assert world.room_bits == room, "its room was given back once"
        crowded(c, -9000)
        assert not drop(c, slot(c, "timber_base"))
        assert c.bag() == {"timber_base": 3} and c.said == ["Too much is around you to lay it down, it stays with you"], (c.bag(), c.said)
        room = world.room_bits
        all_there(c)
        assert world.room_bits == room
        c.fine()                                         # no line "could not be done"
    print("dropped in a full world: a sack, or it stays and he is told: OK")


def test_36_a_bag_that_is_put_on_is_not_gone_without_a_word():
    """The last right click before he wrote bug 36 (log 23:27:51.776): a hunting bag. It was worn, and no window shows that."""
    bag_key = "inventory_expansion_hunting_bag_t4"
    with Boxes(ALTA_EQUIPMENT="1") as c:
        give(c, bag_key, "hat_t2")
        bag, worn = c.s.world.bag, c.s.equipment
        c.said.clear()
        assert right_click(c, bag.backpack_id, slot(c, bag_key)) and bag_key not in c.bag() and worn.worn["bag"][1] == bag_key
        assert c.said == ["You wear this bag now. Chat: /gear bag, /gear off bag"] and len(c.said[0]) <= hud_status.LETTERS, c.said
        c.said.clear()
        assert right_click(c, bag.backpack_id, slot(c, "hat_t2")) and not c.said, "a hat has its place in the character window"
        assert "0/24" in c.g.say("/gear bag", 1.0)
        c.g.say("/gear off bag", 1.0)
        assert c.bag() == {bag_key: 1} and "bag" not in worn.worn, "and the words that are told work"
        c.fine()
    print("a bag that is put on by a right click: he is told, and gets it back: OK")


def test_36_a_full_box_is_told_as_the_box():
    with Boxes() as c:
        give(c, "timber_base 3")
        box, bag = c.chest(), c.s.world.bag
        assert c.f()
        real, D.SLOTS = D.SLOTS, len(D.BoxSlots(box).slots)
        try:
            assert not right_click(c, bag.backpack_id, slot(c, "timber_base"))
        finally:
            D.SLOTS = real
        assert c.bag() == {"timber_base": 3} and c.said == ["The box is full: it stays with you"], c.said
        c.fine()
    print("a full box: OK")


def _kinds(count):
    from ds.world import inventory, item_catalog
    have = [k for k in KINDS if k in inventory.ITEMS and item_catalog.rows().get(k)]
    assert len(have) >= 10, have
    return [{"item": k, "count": 1, "extras": {}} for k in have[:count]]


def test_52_all_of_it_at_once():
    what = _kinds(20)
    with Boxes() as c:
        c.what = what
        c.chest()
        assert c.f() and len(c.ledger()) == len(what)
        assert c.s.panels.feed_click(c.s.body_entity_id, P.INSTANCE, P.P_BOX, P.LOOT_ALL)
        assert sum(c.bag().values()) == len(what), ("in the same step as the click", c.bag())
        c.g.play(seconds=1.5)
        assert not c.open() and c.number not in c.s.loot.boxes and not c.ours()
        all_there(c)
        c.fine()
    with Boxes() as c:                                   # a common chest has no window: its things come new into the game, all in one step
        c.what = what
        c.chest("chest_small")
        tap(c.g), c.g.play(seconds=0.9)
        assert sum(c.bag().values()) == len(what), c.bag()
        c.fine()
    print(f"{len(what)} kinds at once, with the window and without: OK")


def test_52_the_window_waits_for_the_game_and_no_longer():
    with Boxes() as c:
        c.chest()
        answered(c)
        c.s.loot.open(c.number)
        for early in range(40):
            if c.open():
                break
            c.g.play(seconds=0.05)
        assert early * 0.05 < P.BEFORE - 0.1, early
        assert all(n in c.s.world.producer.got for n in P._now._ready), "the game has said that it has each of them"
        c.fine()
    with Boxes() as c:                                   # an answer that does not come: after BEFORE seconds, as before
        c.chest()
        real = P.LootPanel._soon
        from ds.world import give as G
        there, G.there = G.there, lambda server, numbers: False
        try:
            c.s.loot.open(c.number)
            c.g.play(seconds=P.BEFORE - 0.2)
            assert not c.open()
            c.g.play(seconds=0.4)
            assert c.open() and P.LootPanel._soon is real
        finally:
            G.there = there
        c.fine()
    print("the window comes when the game has the things: OK")


def test_65_the_line_goes_when_it_is_not_true_any_more():
    for how in ("all", "room", "close"):
        with Boxes(ALTA_HUD_STATUS="banner", ALTA_RED_LINE="") as c:
            box = c.chest()
            red_message.say = c.real[1]                  # the real one: does the player get to see it?
            seen, real = [], hud_status.HudStatus.say
            hud_status.HudStatus.say = lambda self, text, instead=None: seen.append(text) or real(self, text, instead)
            add = P.LootPanel._add
            P.LootPanel._add = lambda self, key, more=0: add(self, key, more) if key != "potato" else None
            try:
                assert c.f() and red_message._now.held and red_message._now.held[0] == P.MORE, red_message._now.held
                if how == "all":
                    assert c.click(P.LOOT_ALL)
                elif how == "room":
                    P.LootPanel._add = add               # it has its tile now
                    c.g.play(seconds=1.0)
                    assert len(c.ledger()) == 3 and c.click(P.CLOSE)
                else:
                    assert c.click(P.CLOSE)
                c.g.play(seconds=3.0)
            finally:
                P.LootPanel._add, hud_status.HudStatus.say = add, real
            if how == "all":
                assert not box.holds and c.bag() == {"stone": 7, "potato": 2}
            assert (P.MORE in seen) is (how == "close"), (how, seen)
            c.fine()
    print("'There is more in it' is told only while it is true: OK")


def test_65_every_way_it_is_shown_is_taken_back():
    with Boxes(ALTA_HUD_STATUS="banner", ALTA_RED_LINE="own") as c:
        red_message.say = c.real[1]
        red, text = red_message._now, P.MORE
        assert red.say(text, 3.0) and [x.text for x in red.lines] == [text]
        red_message.take_back(text)
        assert not red.lines
        red.level = ""
        assert red.say(text, 3.0) and hud_status._now.active == hud_status._numbers[text]
        red_message.take_back(text)
        assert hud_status._now.active is None and not hud_status._now.queue
        red_message.take_back("never said")
        c.fine()
    print("the red line and the banner are taken back: OK")


def test_the_room_does_not_drift():
    """In and out and in again, with and without a shared entity: what the messages have left is what it was."""
    for split in ("", "1"):
        with Boxes(ALTA_LOOT_SPLIT=split) as c:
            give(c, "timber_base 3")
            c.chest()
            c.g.play(seconds=6.0)
            world, bag = c.s.world, c.s.world.bag

            def cycle():
                assert c.f()
                pack, box = bag.backpack_id, P._now.container
                assert right_click(c, box, c.at("stone")) and right_click(c, pack, slot(c, "stone"))
                assert move(c, box, c.at("stone"), pack, 9, 2) and right_click(c, pack, 9)
                assert right_click(c, pack, slot(c, "timber_base")) and right_click(c, box, c.at("timber_base"))
                assert c.click(P.CLOSE)
                c.g.play(seconds=8.0)
                assert c.bag() == {"timber_base": 3} and not c.ours(), (c.bag(), c.ours())
                return world.room_bits, world.carried_bits
            first = cycle()
            assert [cycle() for _ in range(3)] == [first] * 3, (split, first)
            c.fine()
    print("the room of the messages is the same after each time: OK")


def test_money_and_loot_all_in_a_full_world():
    with Boxes() as c:
        c.chest()
        before = cash(c.s)
        assert c.f()
        crowded(c)
        assert c.click(P.LOOT_ALL)
        c.g.play(seconds=1.0)
        assert c.bag() == {"stone": 7, "potato": 2} and cash(c.s) == before + 5 and not c.said and c.number not in c.s.loot.boxes
        assert LW.TAKE_ALL in c.names()
        all_there(c)
        c.fine()
    print("Loot All with no room for an entity more: OK")


if __name__ == "__main__":
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    failed = 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and wanted in name:
            try:
                test()
            except Exception:  # noqa: BLE001
                import traceback
                failed += 1
                print("FAILED", name)
                traceback.print_exc(limit=-2, file=sys.stdout)
    print("ALL OK" if not failed else f"{failed} FAILED")
    sys.exit(bool(failed))
