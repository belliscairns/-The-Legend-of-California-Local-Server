"""The salvage station's own window (ds/world/salvage_window.py: ALTA_SALVAGE_WINDOW), in the whole server with a stand-in game: what is sent and when,
putting in, starting, stopping, taking out with the game's own requests and buttons, refusals, no room, walking away, a leave, a save, the
switch off. Standalone: `python tests/test_salvage_window.py [part of a name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_item_moves import CONTAINER, action, read_shot                  # noqa: E402
from tests.test_loot_drag import give, right_click, slot                        # noqa: E402
from tests.test_loot_window import Chests                                       # noqa: E402
from tests.test_lost_gear import go_to, tap                                     # noqa: E402
from tests.test_move_player import up                                           # noqa: E402
from tests.test_rejoin import view_call                                         # noqa: E402
from ds.world import hud_status, producer, salvage, salvage_window as P, script_state, shop_window as W, sim    # noqa: E402
from ds.world.inventory import AssetRef, EntityRef                              # noqa: E402

ON = {"ALTA_SALVAGE": "1", "ALTA_SALVAGE_WINDOW": "1", "ALTA_RED_MESSAGES": "1", "ALTA_LOOT_DRAG": "1"}
AXE, KNIFE = "axe_t2", "skinning_knife_t1"
sim.load_adic(sim.DEFAULT_ADIC_PATH)


class Station(Chests):
    def __init__(self, **more):
        super().__init__("1", **{**ON, **more})

    def __enter__(self):
        super().__enter__()
        self.bench = salvage.of(self.s.trade)
        give(self, "salvage_station")
        said = self.s.trade.placing.put_up("salvage_station")
        assert "is up" in said, said
        (self.number,) = [n for n, k in self.s.trade.placing.up.items() if k == "salvage_station"]
        self.g.play(seconds=0.5)
        go_to(self.g, self.number)
        give(self, f"{AXE} 1", f"{KNIFE} 1", "stone 5")
        self.g.play(seconds=2.5)                         # give.py has counted what is carried
        self.said.clear()
        return self

    machine = property(lambda self: self.bench.machine(self.number))
    window = property(lambda self: P._now)

    def is_open(self):
        return self.s.panels.open == P.NAME

    def f(self, wait=1.0):
        tap(self.g), self.g.play(seconds=wait)
        return self.is_open()

    def rows(self):
        return P.with_parts([(7, 279, {}), (9, 703, {})], self.s.body_entity_id)

    def body(self):
        return {net: (at, st) for at, net, st in self.rows()}

    def ledger(self, side):
        inst = next(i for i in self.window._instances(side) if i["script"] == P.CONTAINER)
        out = {}
        for n, stack in inst["state"]["var_values"][9].slots.items():
            entity = stack.values[0].entity_id
            assert entity in self.s.world.producer.entities, "named and not in the game"
            out[n] = (self.window.tiles[side, n][0], stack.values[1])
        return out

    def ours(self):
        return sorted(n for n, e in self.s.world.producer.entities.items() if n in P.NUMBERS and not e.leaving)

    def room(self):
        return self.s.world.room_bits + (self.s.world.carried_bits or 0)

    def click(self, event, state=P.INSIDE, instance=P.ON_BODY_PART):
        done = self.s.panels.feed_click(self.s.body_entity_id, instance, state, event)
        self.g.play(seconds=0.5)
        return done

    def drag(self, source, at, dest, to, mode=0):
        self.n = getattr(self, "n", 0) + 1
        w = action(self.n, 9, CONTAINER, 5, 5 if to is not None else 7, "Move", [
            ("entity", self.s.body_entity_id), ("entity", source), ("entity", dest), ("optional", at), ("optional", to),
            ("number", mode)], (dest, 4, 23))
        done = self.s.item_moves.feed(read_shot(w))
        self.g.play(seconds=1.2)
        return done

    def away(self, x):
        at = (x[0] - 1500, x[1], x[2])
        assert self.s.world.move_player(at)
        self.g.game.call(*view_call(*up(at)))

    def everything(self):
        out = dict(self.bag())
        for _, key, n in getattr(self.s.giver, "waiting", ()):
            out[key] = out.get(key, 0) + n
        m = self.machine
        for key, n in [*((p.key, p.count) for p in m.inputs.values()), *m.out.items().items(), *m.over.items()]:
            out[key] = out.get(key, 0) + n
        return out

    def fine(self):
        bad = [x for x in self.g.faults.lines if "SALVAGE" in x or "WORLD]" in x or "ITEM" in x or "PRODUCER" in x]
        assert not bad and not self.s.world_errors, (bad, self.s.world_errors)


def test_the_form():
    assert P.fits() == ""
    folder = "/Game/Alta/Gameplay/Systems/Salvage/"
    for number, path in ((P.PANEL, "UI/STUI_EHUDPanel_Salvager"), (P.MODE, "STUI_ESalvageMode_Salvage")):
        assert sim.ADIC_RECORDS[number] == producer.ds_asset_id(f"{folder}{path}.{path.rsplit('/')[-1]}"), path
    names = script_state.variable_names(sim.ADIC_RECORDS[P.STATION], 2)
    want = {P.S_INTERACTORS: "Interactors", P.S_PROGRESS: "Progress", P.S_MODE: "Mode", P.S_PANEL: "PanelEnum", P.S_ACTIVE: "ActiveSlot",
            P.S_BASE: "BaseSlotCount", P.S_DURATION: "Duration", P.S_IN: "InputContainer", P.S_OUT: "OutputContainer",
            P.S_OUT_COUNT: "OutputSlotCount", P.S_COUNT: "SlotCount", P.S_RUNNING: "Running"}
    assert {n: names[n] for n in want} == want, {n: names[n] for n in want}
    names = script_state.variable_names(sim.ADIC_RECORDS[P.PART], 2)
    assert list(names) == ["VisiblePanels", "PanelsWidget", "PanelWidget", "SalvagerWidget", "src"], names


def test_what_is_sent_and_a_whole_visit():
    with Station() as c:
        s, me, pack = c.s, c.s.body_entity_id, c.s.world.bag.backpack_id
        room = c.room()
        assert not c.ours() and P.STATION not in c.body(), "at rest nothing of it is there"
        tap(c.g)
        assert not c.is_open() and len(c.ours()) == 2, "first the two containers"
        c.g.play(seconds=1.0)
        assert c.is_open(), c.g.faults.lines
        body = c.body()
        (at, st), (at2, part) = body[P.STATION], body[P.PART]
        assert (at, at2, part["parent"]) == (21202, 21203, 21202)
        assert (st["branch_value"], part["branch_value"]) == (1 << 28, 1 << 4 | 1 << 29)
        v, box = st["var_values"], P._now.containers
        assert v[P.S_MODE] == AssetRef(9220) and v[P.S_PANEL] == AssetRef(1552) and v[P.S_IN] == EntityRef(box["in"]) and v[P.S_OUT] == EntityRef(box["out"])
        assert (v[P.S_ACTIVE], v[P.S_RUNNING], v[P.S_BASE], v[P.S_OUT_COUNT]) == (-1.0, False, 6.0, 18.0)
        w = part["var_values"]
        assert (w[1].entity, w[1].instance, w[1].node) == (me, 7, 25) and (w[2].instance, w[2].node, w[3].node) == (21203, 4, 5)
        hud, inv = P.live_state(279, {}), P.live_state(703, {})
        assert [a.netid for a in hud["var_values"][3].items] == [1552, 203] == [a.netid for a in inv["var_values"][1].items] and inv["branch_value"] == 1
        base = [(7, 279, dict(hud_status._shape(279), branch_value=0, var_values={}))]
        rows = [r for r in c.rows() if r[0] >= 21202]
        bits = producer.encode_ds_data([*base, *rows], 2).num_bits - producer.encode_ds_data(base, 2).num_bits
        print("   bits: the two scripts", bits, "all of it, empty:", room - c.room())
        assert bits < P.PART_BITS <= 2 * bits, bits
        r = producer.BitReader(producer.encode_ds_data([*base, *((i, n, dict(x, var_values={}, start_values={})) for i, n, x in rows)], 2).to_bytes())
        r.read_bit()
        assert len(producer.decode_ds_data(r)["instances"]) == 3
        # in: a right click in the backpack, and a drag onto a tile
        all_of_it = c.everything()
        assert right_click(c, pack, slot(c, KNIFE)) and list(c.machine.inputs) == [0], c.said
        assert c.drag(pack, slot(c, AXE), box["in"], 4) and sorted(c.machine.inputs) == [0, 4]
        assert c.everything() == all_of_it and AXE not in c.bag()
        c.g.play(seconds=1.0)
        assert c.ledger("in") == {0: (KNIFE, 1.0), 4: (AXE, 1.0)} and not c.ledger("out")
        assert not right_click(c, pack, slot(c, "stone")) and c.bag()["stone"] == 5 and c.said, "stone cannot be taken apart, and he is told"
        assert not c.drag(pack, slot(c, "stone"), box["out"], 3) and c.everything() == all_of_it
        # another place in the input, and back into the backpack
        assert c.drag(box["in"], 4, box["in"], 2) and sorted(c.machine.inputs) == [0, 2]
        assert right_click(c, box["in"], 2) and c.bag()[AXE] == 1 and list(c.machine.inputs) == [0]
        assert right_click(c, pack, slot(c, AXE)) and c.everything() == all_of_it
        # Start: the bar runs
        assert c.click(P.START) and c.machine.running
        c.g.play(seconds=1.5)
        v = c.body()[P.STATION][1]["var_values"]
        assert (v[P.S_ACTIVE], v[P.S_RUNNING], v[P.S_DURATION]) == (0.0, True, 10.0)
        now = v[P.S_PROGRESS].value(s.world.producer.frame_index)
        c.g.play(seconds=3.0)
        later = c.body()[P.STATION][1]["var_values"][P.S_PROGRESS].value(s.world.producer.frame_index)
        assert 0 <= now < 3 and 2.7 < later - now < 3.3, (now, later)
        assert abs(v[P.S_PROGRESS].value(s.world.producer.frame_index) - later) < 0.3, "what was sent first still says the same: nothing has to be sent again"
        assert not right_click(c, box["in"], 0) and 0 in c.machine.inputs, "what is in work stays"
        # Stop
        assert c.click(P.STOP) and not c.machine.running and sorted(c.machine.inputs) == [0, 1]
        assert c.body()[P.STATION][1]["var_values"][P.S_ACTIVE] == -1.0
        # to the end
        assert c.click(P.START)
        c.g.play(seconds=24.0)
        assert not c.machine.running and not c.machine.inputs and c.machine.out.slots
        made = c.machine.out.items()
        c.g.play(seconds=1.0)
        assert sum(n for _, n in c.ledger("out").values()) == sum(made.values()) and not c.ledger("in")
        version = s.panels.version
        c.g.play(seconds=3.0)
        assert s.panels.version == version, "nothing is sent again while nothing changes"
        have = c.bag()
        n = min(c.machine.out.slots)
        key, count = c.machine.out.slots[n]
        assert right_click(c, box["out"], n) and c.bag().get(key, 0) == have.get(key, 0) + count and n not in c.machine.out.slots
        assert c.click(P.TAKE_ALL)
        c.g.play(seconds=2.0)
        assert not c.machine.out.slots and all(c.bag().get(k, 0) == have.get(k, 0) + n for k, n in made.items()), (made, have, c.bag())
        # the X
        assert c.click(P.CLOSED, P.FRAME) and not c.is_open()
        c.g.play(seconds=2.0)
        assert not c.ours() and P.STATION not in c.body() and not [n for n in s.world.bag.live if n in P.NUMBERS]
        assert c.f(), "and again"
        assert s.panels.feed_click(*s.panels._frame, "OnClosed") and not c.is_open(), "the X of the inventory"
        c.fine()


def test_refusals_and_ways_out():
    with Station() as c:
        pack, x = c.s.world.bag.backpack_id, c.s.world.player.position
        assert c.f()
        box = dict(P._now.containers)
        before = c.everything()
        assert c.click(P.START) and not c.machine.running and c.said, "nothing in it"
        assert c.click(P.STOP) and c.click(P.TAKE_ALL)
        assert not c.drag(pack, slot(c, AXE), box["in"], 0, mode=1), "a part of a stack"
        c.s.world.bag.locked.add(slot(c, AXE))
        assert not right_click(c, pack, slot(c, AXE)) and c.bag()[AXE] == 1, "locked"
        c.s.world.bag.locked.clear()
        assert not c.click("OnSomething") and not c.click(P.START, 3) and c.everything() == before
        assert right_click(c, pack, slot(c, AXE)) and c.click(P.START)
        # walking away: it closes, the work goes on
        c.away(x)
        c.g.play(seconds=1.0)
        assert not c.is_open() and c.s.panels.open is None and not P._now.containers
        assert not right_click(c, pack, 99) and not c.drag(pack, slot(c, KNIFE), box["in"], 0), "its old numbers are nobody's"
        c.g.play(seconds=12.0)
        assert not c.machine.inputs and c.machine.out.slots and c.bag().get(KNIFE) == 1 and not c.ours()
        go_to(c.g, c.number)
        assert c.f() and c.ledger("out")
        c.s.panels._show(None)                           # Escape, and F at once
        assert P.show(c.s.trade, c.number) and c.s.panels.open is None
        c.g.play(seconds=1.0)
        assert c.is_open()
        c.s.panels._show(None)
        c.g.play(seconds=2.0)
        assert not c.ours() and P._now.number is None
        tap(c.g)                                         # on its way, and he is gone before it comes
        c.away(x)
        c.g.play(seconds=2.0)
        assert not c.is_open() and not c.ours()
        go_to(c.g, c.number)
        assert c.f()
        c.g.say("/kill"), c.g.play(seconds=2.0)
        assert not c.is_open() and not c.ours()
        c.fine()


def test_a_full_output_and_the_forty_numbers():
    with Station() as c:
        c.machine.out.slots = {n: ["stone", 1.0] for n in range(18)}
        c.machine.over = {"timber_base": 4.0}
        for n in range(6):
            c.machine.inputs[n] = salvage.Piece(KNIFE, 1)
        assert c.f(2.0) and len(c.ledger("out")) == 18 and len(c.ledger("in")) == 6 and len(c.ours()) == 26
        print("   bits with 24 stacks:", sum(P._now._bits.values()))
        assert c.click(P.START) and not c.machine.running and any("full" in t.lower() for t in c.said), c.said
        out = P._now.containers["out"]
        assert right_click(c, out, 3)
        c.g.play(seconds=2.0)
        assert not c.machine.over and c.ledger("out")[3] == ("timber_base", 4.0), "what waited outside went in"
        c.machine.out.slots = {n: ["timber_base", 1.0] for n in range(18)}      # all of them others at once: more new ones than numbers are free
        c.g.play(seconds=2.0)
        assert 0 < len(c.ledger("out")) < 18 and "Not everything in it can be shown: use Take All" in c.said
        prod = c.s.world.producer                        # the stand-in game never says what it got: here it does (producer.arrived)
        for n in [n for n, e in prod.entities.items() if e.leaving]:
            del prod.entities[n]
        c.g.play(seconds=2.0)
        assert len(c.ledger("out")) == 18 and {k for k, _ in c.ledger("out").values()} == {"timber_base"} and len(c.ours()) == 26
        c.fine()


def test_no_room_and_the_frame_alone():
    with Station(ALTA_WINDOW_PAGES="1", ALTA_SHOP_WINDOW="buy", ALTA_SHOP_WINDOW_ROWS="12") as c:
        room = c.s.world.room_bits
        c.s.world.room_bits = c.s.world.used_bits() + 6000
        tap(c.g), c.g.play(seconds=1.0)
        assert not c.is_open() and c.s.panels.open == "shop" and not c.ours(), "today's page"
        assert W._now.page.title() == "Salvage Station"
        c.s.panels._show(None)
        c.s.world.room_bits = room
        c.g.play(seconds=1.5)
        assert c.f() and c.click(P.CLOSED, P.FRAME)
    with Station(ALTA_SALVAGE_WINDOW="frame") as c:
        assert c.f() and not c.ours() and not P._now.containers
        v = c.body()[P.STATION][1]["var_values"]
        assert P.S_IN not in v and P.S_OUT not in v
        assert c.click(P.START) and not c.machine.running
        assert not right_click(c, c.s.world.bag.backpack_id, slot(c, "stone")) and c.bag()["stone"] == 5
        assert c.click(P.CLOSED, P.FRAME) and not c.is_open()
        c.fine()


def test_left_while_it_is_open_and_saved():
    from tests.test_loot_window import BASE
    from tests.test_rejoin import Clock
    from tests.test_world_start import One
    with Clock() as clock:
        v = One("salvage_window", clock, **{**BASE, "ALTA_TRADE": "1", "ALTA_LOOT": "0", "ALTA_SAVE_WORLD": "1", **ON, "ALTA_BAG": "salvage_station*1,axe_t2*1"})
        v.join(seconds=3.0)
        v.s.trade.placing.put_up("salvage_station")
        for wait in (0.1, 2.0, 2.0):
            (number,) = [n for n, k in v.s.trade.placing.up.items() if k == "salvage_station"]
            x, y, z = v.world.things[number].place
            assert v.world.move_player((x - 150, y, z))
            v.play((x - 150, y, z), seconds=1.0)
            assert P._now is not None and P.show(v.s.trade, number)
            v.play(seconds=wait)
            assert (v.s.panels.open == P.NAME) is (wait > 1), wait
            bench = salvage.of(v.s.trade)
            at = next((n for n, (_, k, _) in v.world.bag.slots.items() if k == AXE), None)
            if wait > 1 and at is not None:
                v.s.item_moves.use(v.world.bag, at)
                bench.start(number)
                v.play(seconds=2.0)
                assert bench.machine(number).active == 0
            v.leave()
            v.join(place=False, seconds=3.0)
            assert not v.s.panels.shown and not [n for n in v.world.producer.entities if n in P.NUMBERS]
        machine = next(iter(salvage.of(v.s.trade).machines.values()))
        assert machine.inputs or machine.out.slots, "what was put in is still there"
        assert v.s.world_errors == 0
        v.leave()
        saved = v.file["world"]["parts"]["salvage"]
        assert "axe_t2" in str(saved) or "iron" in str(saved), saved


def test_off():
    with Station(ALTA_SALVAGE_WINDOW="", ALTA_WINDOW_PAGES="1", ALTA_SHOP_WINDOW="buy", ALTA_SHOP_WINDOW_ROWS="12") as c:
        assert P._now is None and not P.show(c.s.trade, c.number)
        some = [(7, 279, {})]
        assert P.with_parts(some, 3) is some and P.live_state(279, some[0][2]) is some[0][2] and not P.feed_click(3, 21203, 5, P.START)
        tap(c.g), c.g.play(seconds=1.0)
        assert c.s.panels.open == "shop" and not c.ours()
        assert not any("salvage window" in name for hook in ("_container", "move", "use", "drop", "lock")
                       for name in getattr(getattr(c.s.item_moves, hook), "names", list)())


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or any(a in name for a in sys.argv[1:])):
            test(), print(name, "OK")
