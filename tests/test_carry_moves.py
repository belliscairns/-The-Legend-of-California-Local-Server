"""Store All, the rows of an own box, "Your things" (unload, split, destroy: ds/world/carry_moves.py) and the cabinet's helpers (cabinets.py), in
the whole server with a stand-in for the game. Nothing here says that anybody saw it. That nothing changes with the switches off is in
tests/test_use_items.py. Standalone: `python tests/test_carry_moves.py [test name ...]`."""
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import cabinets, carry_moves as M, inventory, item_moves, overflow, shop_pages, shop_window, storage  # noqa: E402
from ds.world.trade import Refused  # noqa: E402
from tests.test_quick_slots import at, given  # noqa: E402
from tests.test_rejoin import Clock  # noqa: E402
from tests.test_use_items import CALM, NEW, Red, One, fill, of, quiet, started, switches  # noqa: E402

DELETE, RELOAD = M.DELETE, M.RELOAD


def click(what=M.STORE_ALL, body=None, node=None):
    return {"UserWidgetInputs": [{"NodeId": {"Data": {"EntityId": body, "NodeIndex": item_moves.BACKPACK_WINDOW if node is None else node}},
                                  "PulseName": what, "PulseData": []}]}


def store_all(g):
    items = g.server.item_moves
    items.on = True
    done = items.feed(click(body=items.body))
    g.play(seconds=0.3)
    return done


def put(g, key, x=300.0):
    """A thing of the player's stands there. -> its number"""
    from ds.world.placing import Pose
    p = g.server.world.player.position
    before = set(g.server.trade.placing.up)
    storage.of(g.server.trade).kept.clear()              # storage.py remembers by place what a box held, over the tests too
    g.server.trade.placing.put_up(key, pose=Pose((p[0] - x, p[1] + 100, p[2]), 0.0, rules=False), paid=True)
    g.play(seconds=0.5)
    return (set(g.server.trade.placing.up) - before).pop()


def refused(do, words):
    try:
        do()
    except (Refused, ValueError) as ex:
        assert words.lower() in str(ex).lower(), ex
        return
    raise AssertionError(f"not refused: {words}")


def lines(page):
    return [line.name for line in [*page.lines(), *page.fixed()]]


def row(page, word):
    return next(line for line in [*page.lines(), *page.fixed()] if word in line.name)


def test_store_all():
    with started() as g, Red() as red:
        s = g.server
        given(g, "stone 20", "timber_base 3")
        store_all(g)
        assert "No storage container open" in " ".join(red.lines) and g.bag()["stone"] == 20, red.lines
        box = put(g, "storage_box_common_t1", 200.0)
        store = storage.of(s.trade)
        slot = at(g, "timber_base")
        s.world.bag.locked.add(slot)
        assert store_all(g), g.faults.lines
        assert "stone" not in g.bag() and g.bag()["timber_base"] == 3, "what is locked stays"
        assert store.box(box).items().get("stone") == 20
        red.lines.clear()
        store_all(g)
        assert red.lines and "nothing for it" in red.lines[-1], red.lines
        s.world.bag.locked.clear()
        size = store.size(box)                           # nearly full: what does not fit stays with the player
        for n in range(size):
            store.box(box).slots.setdefault(n, ("bandage_t2", 20.0) if len(next(iter(store.box(box).slots.values()))) == 2 else (0, "bandage_t2", 20.0))
        store_all(g)
        assert g.bag()["timber_base"] == 3 and "full" in red.lines[-1].lower(), red.lines
        quiet(g)


def test_the_rows_of_a_box():
    with started() as g:
        s = g.server
        given(g, "stone 20", "timber_base 3")
        number = put(g, "storage_box_common_t1", 200.0)
        store = storage.of(s.trade)
        window = shop_window.current(s.trade)
        box = shop_pages.Box(window, number, store, number)
        page = shop_pages.PutIn(box)
        assert lines(page)[0] == "Put everything in" and "Add to what is in it" not in lines(page)
        store.put(number, "stone 1")
        assert lines(page)[1] == "Add to what is in it"
        row(page, "Add to what").act()
        assert store.box(number).items()["stone"] == 20 and g.bag()["timber_base"] == 3
        given(g, "stone 2", "timber_base 3")
        row(page, "Put everything").act()
        assert store.box(number).items()["stone"] == 22 and store.box(number).items()["timber_base"] == 3 and "stone" not in g.bag()
        g.play(seconds=1.0)
        quiet(g)
    with started(ALTA_CARRY_MOVES="store") as g:
        given(g, "stone 20", "timber_base 3")
        number = put(g, "storage_box_common_t1", 200.0)
        page = shop_pages.PutIn(shop_pages.Box(shop_window.current(g.server.trade), number, storage.of(g.server.trade), number))
        assert "Put everything in" not in lines(page)


def test_split_and_destroy():
    with started() as g:
        s = g.server
        given(g, "stone 21")
        g.play(DELETE, seconds=0.14)
        g.play(seconds=0.5)
        window = shop_window._now
        assert window is not None and window.open and isinstance(window.page, M.Things), g.faults.lines
        row(window.page, "Stone").go()
        page = window.page
        row(page, "Split it").go()
        page = window.page
        assert lines(page)[0] == "Split off 10", lines(page)
        row(page, "1 more").go()
        page = window.page
        assert lines(page)[0] == "Split off 11"
        row(page, "Split off 11").act()
        g.play(seconds=1.0)
        assert sorted(r[2] for r in s.world.bag.slots.values() if r[1] == "stone") == [10, 11]
        assert isinstance(window.page, M.Things)
        fill(g)
        row(window.page, "Stone").go()
        page = window.page
        row(page, "Split it").go()
        refused(row(window.page, "Split off").act, "No space to split")
        window.turn(page)
        row(page, "Destroy it").go()
        page = window.page
        assert any("Yes, destroy" in text for text in lines(page))
        row(page, "keep it").go()
        assert sum(r[2] for r in s.world.bag.slots.values() if r[1] == "stone") == 21
        window.turn(page)
        s.world.bag.locked.add(page.slot)
        refused(row(page, "Yes, destroy").act, "locked")
        s.world.bag.locked.clear()
        row(page, "Yes, destroy").act()
        assert sum(r[2] for r in s.world.bag.slots.values() if r[1] == "stone") in (10, 11)
        g.play(seconds=1.0)
        quiet(g)
        stale = M.Thing(window, page.slot, page.entity, page.item, sure=True)
        assert "not there any more" in lines(stale)[0]


def test_unload_a_gun():
    with started(ALTA_AMMO="1") as g, Red() as red:
        s = g.server
        anim = s.body_anim
        n, key = next((n, k) for n, k in sorted(anim.slots.items()) if anim._counts_ammo(k) and anim.rounds.get(n, 0))
        from ds.world import weapons
        item = next(k for k in inventory.ITEMS if weapons.weapon_of(k) == key)
        kind, count = M.rounds_in(anim, anim.entity[n], item)
        assert count > 0
        have = g.bag().get(kind, 0)
        g.play(seconds=0.5)
        said = M.unload(s, anim.entity[n], item)
        g.play(seconds=1.0)
        assert g.bag().get(kind, 0) == have + count and anim.rounds[n] == 0, (said, have, count, g.bag())
        refused(lambda: M.unload(s, anim.entity[n], item), "not loaded")
        assert M.rounds_in(anim, anim.entity[n], item) == ("", 0)
        quiet(g)
        given(g, f"{item} 1")                            # one that lies in the backpack
        slot = at(g, item)
        entity = s.world.bag.slots[slot][0]
        anim.put_away[entity] = 3
        moves = M._now
        moves.held = frozenset((RELOAD,))                # R held and a right click
        assert s.item_moves._try("test", lambda: s.item_moves.use(s.world.bag, slot))
        g.play(seconds=1.0)
        assert anim.put_away[entity] == 0 and g.bag()[weapons.FITS[key][0]] == 3 and g.bag()[item] == 1, g.bag()
        fill(g)
        anim.put_away[entity] = 2
        s.world.bag.slots.pop(next(n for n, r in s.world.bag.slots.items() if r[1] == weapons.FITS[key][0]))
        s.world.bag.slots[next(n for n in range(30) if n not in s.world.bag.slots)] = (99900, "bandage_t2", 20.0)
        moves.held = frozenset()
        M.unload(s, entity, item)
        assert [b.holds for b in s.loot.boxes.values() if b.name == overflow.NAME] == [{weapons.FITS[key][0]: 2.0}]


def test_the_shed():
    with started() as g:
        s = g.server
        store = storage.of(s.trade)
        main = put(g, "storage_cabinet", 250.0)
        size = store.size(main)
        shed = put(g, cabinets.SHED, 1500.0)
        assert store.size(main) == size + 100
        store.box(main).put("stone", 1.0, store.size(main))
        s.trade.placing.take(shed)
        assert store.size(main) == size and store.box(main).items()["stone"] == 1
        quiet(g)


def test_the_places_of_a_cabinet():
    with started() as g:
        s = g.server
        store = storage.of(s.trade)
        main = put(g, "storage_cabinet", 250.0)
        size = store.size(main)
        given(g, *["storage_box_common_t1 1"] * 2, "stone 4")
        made, window = cabinets._now, shop_window.current(s.trade)
        page = shop_pages.Box(window, main, store, main)
        assert "Storage boxes in it (0 of 6) >" in lines(page)
        row(page, "Storage boxes in it").go()
        places = window.page
        assert isinstance(places, cabinets.Places)
        row(places, "Put in").act()
        more = storage.BOXES["storage_box_common_t1"]
        assert store.size(main) == size + more and g.bag()["storage_box_common_t1"] == 1
        refused(lambda: made.put(main, "stone"), "does not go there")
        given(g, "stone 1")
        refused(lambda: made.put(main, "storage_box_common_t1"), "you have no")
        assert store.size(main) == size + more
        box = store.box(main)
        for n in range(size + 1):
            box.put("bandage_t2", float(item_moves.most("bandage_t2")), store.size(main))
        refused(lambda: made.out(main, 0), "in use")
        refused(lambda: s.trade.placing.take(main), "first")
        box.slots.clear()
        refused(lambda: s.trade.placing.take(main), "storage boxes")
        row(places, "Take out").act()
        g.play(seconds=1.0)
        assert g.bag()["storage_box_common_t1"] == 1 and store.size(main) == size and made.dump() == {}
        made.boxes[store._where(main, cabinets.CABINET)] = ["storage_box_common_t1"] * 6
        refused(lambda: made.put(main, "storage_box_common_t1"), "full")
        quiet(g)


def test_a_pantry_shows_the_food():
    with started() as g:
        s = g.server
        store = storage.of(s.trade)
        main = put(g, "storage_cabinet", 250.0)
        pantry = put(g, "storage_cabinet_remote_pantry", 600.0)
        box = store.box(main)
        for key in ("stone", "food_charred_meat" if "food_charred_meat" in inventory.ITEMS else "tough_meat"):
            box.put(key, 2.0, store.size(main))
        page = shop_pages.Box(shop_window.current(s.trade), pantry, store, store.target(pantry))
        assert "stone" not in str(lines(page)).lower() and "meat" in str(lines(page)).lower(), lines(page)
        row(page, "Show everything").go()
        assert "stone" in str(lines(page)).lower()
        whole = shop_pages.Box(shop_window.current(s.trade), main, store, main)
        assert "stone" in str(lines(whole)).lower() and "Show everything >" not in lines(whole)
        assert all(k in inventory.ITEMS for keys in cabinets.SHOWN.values() for k in keys)
        quiet(g)


def test_left_rejoined_and_restarted():
    env = {k: v for k, v in {**switches(), **CALM, **NEW, "ALTA_SAVE_WORLD": "1"}.items() if k != "ALTA_SAVE"}
    kept = dict(os.environ)
    try:
        with Clock() as clock:
            v = One("cabinets", clock, **env).join()
            g = of(v)
            main = put(g, "storage_cabinet", 250.0)
            given(g, "storage_box_common_t1 1", "stone 7")
            cabinets._now.put(main, "storage_box_common_t1")
            size = storage.of(v.s.trade).size(main)
            M.store_all(v.s.trade, storage.of(v.s.trade), main)
            v.play(None, 1.0)
            for again in ("rejoin", "restart"):
                v.leave()
                if again == "restart":
                    v = One("cabinets", clock, **env)
                v.join(None)
                v.play(None, 1.5)
                store = storage.of(v.s.trade)
                main = next(n for n, k in v.s.trade.placing.up.items() if k == "storage_cabinet")
                assert cabinets._now.of(main) == ["storage_box_common_t1"] and store.size(main) == size, again
                assert store.box(main).items().get("stone") == 7 and "storage_box_common_t1" not in of(v).bag(), (again, store.box(main).items())
            v.leave()
    finally:
        os.environ.clear()
        os.environ.update(kept)


if __name__ == "__main__":
    logging.getLogger("ds").setLevel(logging.ERROR)
    from tests.support import run
    run({k: v for k, v in globals().items() if getattr(v, "__module__", "") == "__main__"} | {"__file__": __file__})
