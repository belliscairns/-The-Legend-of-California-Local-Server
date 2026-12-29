"""The game's own loot window (ds/world/loot_panel.py: ALTA_LOOT_PANEL), in the whole server with a stand-in game: which boxes have
it, what is sent and in which order, Loot All, Close, taking and putting in with the game's own requests, no room, a leave, and the
switch off. Standalone: `python tests/test_loot_panel.py [part of a name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_loot_drag import give, looted, right_click, slot, total         # noqa: E402
from tests.test_item_moves import CONTAINER, action, read_shot                  # noqa: E402
from tests.test_loot_window import HOLDS, MONEY, Chests, full                   # noqa: E402
from tests.test_lost_gear import cash, tap                                      # noqa: E402
from ds.world import loot_panel as P, loot_window as LW, producer, script_state, shop_window as W, sim  # noqa: E402
from ds.world.inventory import AssetRef, EntityRef                              # noqa: E402

ON = {"ALTA_LOOT_PANEL": "1", "ALTA_LOOT_DRAG": "0", "ALTA_RED_MESSAGES": "1"}
WAIT = 1.0                                               # the things first, the window 0.6 s later


class Boxes(Chests):
    def __init__(self, how="1", **more):
        super().__init__(how, **{**ON, **more})

    def open(self):
        assert self.s.panels.open != "shop", "never the shop's window"
        return self.s.panels.open == P.NAME

    def f(self):
        tap(self.g), self.g.play(seconds=WAIT)
        return self.open()

    def body(self):
        """The body's scripts as they go out now, {script: (instance, state)}."""
        rows = P.with_parts([(at, net, st) for at, net, st in self.rows()], self.s.body_entity_id)
        return {net: (at, st) for at, net, st in rows}

    def rows(self):
        panels = self.s.panels
        numbers = {279: 7, 703: 9}
        out = []
        for net, at in numbers.items():
            shape = script_state.state_for(sim.ADIC_RECORDS[net], 2)
            out.append((at, net, panels.live_state(net, dict(shape, branch_value=0, var_values={}), self.s.body_entity_id, numbers, 60)))
        return out

    def ledger(self):
        """{slot: (item, count)} as the box's container tells the game."""
        panel = P._now
        inst = next(i for i in panel._instances() if i["script"] == P.CONTAINER)
        out = {}
        for n, stack in inst["state"]["var_values"][9].slots.items():
            entity = stack.values[0].entity_id
            assert entity in self.s.world.producer.entities, "named and not in the game"
            out[n] = (self.s.world.producer.entities[entity].archetype, stack.values[1])
        return out

    def ours(self):
        """The box's own things in the game. What was taken out of it keeps its number, and is the backpack's."""
        return sorted(n for n, e in self.s.world.producer.entities.items() if n in P.NUMBERS and not e.leaving and n not in self.s.giver._bits)

    def room(self):
        """The free room of the messages, without what the backpack takes (give._tidy counts that anew)."""
        return self.s.world.room_bits + (self.s.world.carried_bits or 0)

    def at(self, key):
        return next(n for n, stack in P._now.stacks().items() if stack.key == key)

    def click(self, event, state=P.P_BOX):
        done = self.s.panels.feed_click(self.s.body_entity_id, P.INSTANCE, state, event)
        self.g.play(seconds=0.5)
        return done

    def fine(self):
        bad = [x for x in self.g.faults.lines if "LOOT" in x or "WORLD]" in x or "ITEM" in x or "RED" in x]
        assert not bad and not self.s.world_errors, (bad, self.s.world_errors)


def move(c, source, at, dest, to, mode=0):
    c.n = getattr(c, "n", 0) + 1
    w = action(c.n, 9, CONTAINER, 5, 5 if to is not None else 7, "Move", [
        ("entity", c.s.body_entity_id), ("entity", source), ("entity", dest), ("optional", at), ("optional", to),
        ("number", mode)], (dest, 4, 23))
    done = c.s.item_moves.feed(read_shot(w))
    c.g.play(seconds=1.2)
    return done


def test_what_is_sent_and_when():
    with Boxes() as c:
        box = c.chest()
        c.g.play(seconds=2.5)                            # give.py has counted what is carried
        assert c.f() and c.click(P.CLOSE)                # once before: the sounds have booked their helpers' room
        c.g.play(seconds=2.0), c.heard.clear()
        room = c.room()
        assert not c.ours() and P.SCRIPT not in c.body(), "at rest nothing of it is there"
        tap(c.g)
        assert not c.open() and len(c.ours()) == 4, "first the container and three things"
        tap(c.g)
        assert len(c.ours()) == 4, "a second F while it is on its way changes nothing"
        c.g.play(seconds=WAIT)
        assert c.open() and box.holds == HOLDS and not c.bag()
        assert [n for n, _ in c.heard] == ["AAE_UI_Panel_Loot_Stash_Open"], c.heard
        body, me, panel = c.body(), c.s.body_entity_id, P._now
        at, state = body[P.SCRIPT]
        assert (at, state["parent"], state["branch_value"]) == (P.INSTANCE, 9, 0b10101)
        v = state["var_values"]
        assert v[P.P_ENUM] == AssetRef(1613) and v[P.P_CONTAINER] == EntityRef(panel.container) and v[P.P_LOOT] == EntityRef(c.number)
        assert (v[P.P_PANEL_WIDGET].entity, v[P.P_PANEL_WIDGET].instance, v[P.P_PANEL_WIDGET].node) == (me, 7, 25)
        assert [a.netid for a in v[P.P_VISIBLE].items] == [1613, 203] == [a.netid for a in body[279][1]["var_values"][3].items]
        assert [a.netid for a in body[703][1]["var_values"][1].items] == [1613, 203] and body[703][1]["branch_value"] & 1
        assert body[279][1]["branch_value"] & 1 << 93, "the mouse pointer"
        assert sorted(n for _, n in c.ledger().values()) == [2, 5, 7], c.ledger()
        bits = producer.encode_ds_payload([(at, P.SCRIPT, state)], 2).num_bits
        assert bits < P.PART_BITS, bits
        assert producer.encode_ds_payload([(9, 703, body[703][1]), (at, P.SCRIPT, state)], 2)
        print("   bits: the part", bits, "all of it", room - c.room())
        assert c.click(P.CLOSE) and not c.open() and box.holds == HOLDS and not c.bag()
        assert c.names()[-1] == "AAE_UI_Panel_Loot_Chest_Small_Close" and c.room() == room
        c.g.play(seconds=2.0)
        assert not c.ours() and P.SCRIPT not in c.body() and not [n for n in c.s.world.bag.live if n in c.ours()]
        assert c.f() and c.number in c.s.loot.boxes, "and again"
        c.fine()
    print("what is sent: the things first, the window after them, all of it gone again: OK")


def test_which_boxes():
    for kind, window in (("chest_hideout_stash", True), ("poi_main_chest", True), ("invasion_dungeon_main_chest", True),
                         ("chest_small", False), ("chest_medium", False)):
        with Boxes() as c:
            c.chest(kind)
            assert c.f() is window, kind
            c.g.play(seconds=1.5)
            assert bool(c.bag()) is not window, kind
            c.fine()
    with Boxes() as c:
        c.sack({"stone": 3})
        assert c.f(), "a sack that lies there"
        c.fine()
    with Boxes() as c:                                   # a common chest shows what found no room the first time
        box, undo = c.chest("chest_small"), full(c, {"potato": 9})
        assert not c.f()
        c.g.play(seconds=1.5)
        assert box.holds == {"stone": 7} and c.f() and list(c.ledger().values())[0][1] == 7
        undo()
        c.fine()
    print("the window at the big chests and sacks, the others at once: OK")


def test_loot_all_and_f():
    for how in ("button", "key"):
        with Boxes() as c:
            before = cash(c.s)
            c.chest("poi_main_chest")
            assert c.f()
            assert c.click(P.LOOT_ALL) if how == "button" else not c.f()
            c.g.play(seconds=2.5)
            assert not c.open() and c.bag() == {"stone": 7, "potato": 2} and cash(c.s) == before + 5, c.bag()
            assert c.number not in c.s.loot.boxes and LW.TAKE_ALL in c.names() and not c.said and not c.ours()
            assert looted(c) == [(MONEY, 5), ("potato", 2), ("stone", 7)]
            c.fine()
    with Boxes() as c:                                   # what finds no room stays, and is there at the next F
        box, undo = c.chest(), full(c, {"potato": 9})
        assert c.f() and c.click(P.LOOT_ALL)
        c.g.play(seconds=2.0)
        assert box.holds == {"stone": 7} and c.said == ["Your backpack is full"], (box.holds, c.said)
        undo()
        assert c.f() and list(c.ledger().values()) == [c.ledger()[0]]
        c.fine()
    print("Loot All and F take everything: OK")


def test_right_clicks_and_drags():
    with Boxes() as c:
        give(c, "stone 12", "timber_base 3")
        box, pack, before = c.chest(), c.s.world.bag.backpack_id, cash(c.s)
        assert c.f()
        mine = P._now.container
        potato, money = c.at("potato"), c.at(MONEY)
        assert right_click(c, mine, c.at("stone"))       # Take: the others keep their slots
        assert c.bag()["stone"] == 19 and "stone" not in box.holds and (c.at("potato"), c.at(MONEY)) == (potato, money)
        assert len(c.ledger()) == 2 and c.open()
        assert right_click(c, pack, slot(c, "timber_base"))      # Deposit
        c.g.play(seconds=1.0)
        assert box.holds["timber_base"] == 3 and "timber_base" not in c.bag() and len(c.ledger()) == 3, c.ledger()
        assert move(c, pack, slot(c, "stone"), mine, None, 1)    # with Shift: half of it, onto the box
        assert (box.holds["stone"], c.bag()["stone"]) in ((9, 10), (10, 9)) and total(c, "stone") == 19
        free = next(n for n in range(30) if n not in c.s.world.bag.slots)
        assert move(c, mine, c.at("potato"), pack, free)
        assert c.bag()["potato"] == 2 and right_click(c, mine, c.at(MONEY)) and cash(c.s) == before + 5
        for key in ("timber_base", "stone"):
            assert right_click(c, mine, c.at(key))
        assert not box.holds and c.open() and c.ledger() == {} and c.number in c.s.loot.boxes, "empty, and still open"
        c.g.play(seconds=2.0)
        assert len(c.ours()) == 1, "only the container is left"
        assert right_click(c, pack, slot(c, "stone")) and box.holds == {"stone": 19}, "something goes into it again"
        assert right_click(c, mine, c.at("stone")) and c.click(P.CLOSE)
        c.g.play(seconds=1.0)
        assert c.number not in c.s.loot.boxes and c.number not in c.s.world.things, "an empty box goes when it is closed"
        assert c.bag() == {"stone": 19, "timber_base": 3, "potato": 2} and total(c, "stone") == 19
        assert not c.s.item_moves.feed(read_shot(action(99, 9, CONTAINER, 5, 0, "PrimaryAction", [
            ("entity", c.s.body_entity_id), ("number", 0)], (mine, 4, 23)))), "a closed one takes nothing"
        c.fine()
    print("take, deposit, a part of a stack, an emptied box: OK")


def test_a_stack_keeps_its_slot():
    with Boxes() as c:
        c.what = [{"item": "potato", "count": 50, "extras": {}}, {"item": "stone", "count": 1, "extras": {}}]
        box = c.chest()
        assert c.f() and sorted(n for _, n in c.ledger().values()) == [1, 10, 20, 20]
        first = c.at("potato")
        assert right_click(c, P._now.container, first)
        left = P._now.stacks()
        assert first not in left and box.holds["potato"] == 30 and sorted(s.count for s in left.values()) == [1, 10, 20]
        assert c.bag() == {"potato": 20}
        c.fine()
    print("the tile that is clicked is the one that goes: OK")


def test_ways_out_and_no_room():
    with Boxes() as c:
        box, x = c.chest(), c.s.world.player.position
        assert c.f()
        c.g.play(53, seconds=0.2), c.g.play(seconds=2.0)         # Tab
        assert not c.open() and not c.ours() and box.holds == HOLDS and P._now.container is None
        assert c.f()
        assert c.s.world.move_player((x[0] - 2000, *x[1:]))
        c.g.play(seconds=2.5)
        assert not c.open() and not c.ours() and box.holds == HOLDS and c.names()[-1].endswith("_Close")
        c.fine()
    with Boxes() as c:                                   # walked away before it came
        box, x = c.chest(), c.s.world.player.position
        tap(c.g)
        c.s.world.move_player((x[0] - 2000, *x[1:]))
        c.g.play(seconds=2.5)
        assert not c.open() and not c.ours() and box.holds == HOLDS and not c.names()
        c.fine()
    with Boxes() as c:                                   # no room for the window: at once, and never the shop's window
        c.chest()
        real = P.LootPanel._add
        P.LootPanel._add = lambda self, key, more=0: None
        try:
            assert not c.f()
        finally:
            P.LootPanel._add = real
        c.g.play(seconds=2.0)
        assert c.bag() == {"stone": 7, "potato": 2}
        c.fine()
    with Boxes() as c:                                   # room for one tile: the rest is told, and Loot All gives it
        c.chest()
        real, seen = P.LootPanel._add, []
        P.LootPanel._add = lambda self, key, more=0: real(self, key, more) if len(seen.append(key) or seen) <= 2 else None
        try:
            assert c.f() and len(c.ledger()) == 1 and c.said == [P.MORE], (c.ledger(), c.said)
            assert c.click(P.LOOT_ALL)
        finally:
            P.LootPanel._add = real
        c.g.play(seconds=2.0)
        assert c.bag() == {"stone": 7, "potato": 2}
        c.fine()
    print("Tab, walking away, no room: OK")


def _left(name, **more):
    """Left while it is on its way and while it is open: nothing is lost, and the next join can open it."""
    from tests.test_loot_window import BASE
    from tests.test_rejoin import Clock
    from tests.test_world_start import One

    def at_it(v):
        v.play(seconds=0.5)
        (number, box), = v.s.loot.boxes.items()
        x, y, z = v.world.things[number].place
        assert v.world.move_player((x - 150, y, z))
        v.play((x - 150, y, z), seconds=1.0)
        v.s.loot.open(number)
        return box

    with Clock() as clock:
        v = One(name, clock, **{**BASE, "ALTA_LOOT_WINDOW": "1", "ALTA_LOOT": "drops", "ALTA_TRADE": "1", "ALTA_SAVE_WORLD": "1", **ON, **more})
        v.join(seconds=3.0)
        x, y, z = v.world.player.position
        v.s.loot.add_box("chest_hideout_stash", (x + 900, y, z))
        next(iter(v.s.loot.boxes.values())).holds = {"stone": 7.0, "potato": 2.0}
        for wait in (0.1, 1.5, 1.5):
            box = at_it(v)
            v.play(seconds=wait)
            assert v.s.loot.window.mine() is (wait > 1), wait
            v.leave()
            assert box.holds == {"stone": 7, "potato": 2} and not box.busy
            v.join(place=False, seconds=3.0)
            assert not v.s.panels.shown and not [n for n in v.world.producer.entities if n in P.NUMBERS]
        at_it(v)
        v.play(seconds=1.5)
        assert v.s.panels.feed_click(v.s.body_entity_id, P.INSTANCE, P.P_BOX, P.LOOT_ALL)
        v.play(seconds=3.0)
        have = {key: n for _, key, n in v.world.bag.slots.values()}
        assert have.get("stone", 0) >= 7 and have.get("potato", 0) >= 2 and not v.s.loot.boxes, have
        assert v.s.world_errors == 0
        v.leave()


def test_left_while_it_is_open():
    from tests.test_world_start import KEPT
    _left("loot_panel_new")
    _left("loot_panel_kept", **KEPT)
    print("left while it is open, and joined again: OK")


def test_with_the_whole_start_file():
    """Every switch of run_everything.bat at once: there is room for the window, and every message is built for real."""
    from tests.test_everything import switches
    from tests.test_trade_play import Started
    from ds.world import loot
    real, what = loot.roll_full, {"stone": 7, MONEY: 5, "wooden_bow": 1, "shirt_t0": 1, "arrows_tier1": 30, "potato": 2}
    loot.roll_full = lambda *a, **k: [{"item": key, "count": n, "extras": {}} for key, n in what.items()]
    try:
        with Started(**switches()) as g:
            s = g.server
            g.play(seconds=4.5)                          # the starting clothes are on by now
            x, y, z = s.world.player.position
            number = s.loot.add_box("chest_hideout_stash", (x + 100, y, z))
            before = g.bag().get("shirt_t0", 0)
            s.loot.open(number)
            g.play(seconds=1.5)
            assert s.panels.shown == [P.NAME] and [stack.key for stack in P._now.stacks().values()] == list(what)
            assert all(stack.entity in P._now._ready for stack in P._now.stacks().values())
            g.play(seconds=2.0)
            assert s.panels.feed_click(s.body_entity_id, P.INSTANCE, P.P_BOX, P.LOOT_ALL)
            g.play(seconds=4.0)
            assert not s.panels.shown and number not in s.loot.boxes and g.bag().get("shirt_t0", 0) == before + 1, (before, number in s.loot.boxes, s.panels.shown, g.bag())
            assert not g.faults.lines and not s.world_errors, (g.faults.lines, s.world_errors)
    finally:
        loot.roll_full = real
    print("with the whole start file: OK")


def test_off_and_alone():
    with Chests("1") as c:                               # without the switch: as before
        c.chest()
        tap(c.g)
        assert P._now is None and c.s.loot.window.panel is None and W._now.open
        rows = [(1, 279, {})]
        assert P.with_parts(rows, 3) is rows and P.live_state(279, rows[0][2]) is rows[0][2] and not P.feed_click(3, P.INSTANCE, 8, P.CLOSE)
    with Boxes(how="") as c:                             # the switch alone: the boxes of the game's own data
        c.chest()
        assert c.f() and c.s.loot.window.how == LW.AS_THE_GAME
        c.fine()
    print("off, and the switch alone: OK")


if __name__ == "__main__":
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and wanted in name:
            test()
