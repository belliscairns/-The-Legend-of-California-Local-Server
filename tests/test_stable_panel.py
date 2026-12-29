"""Several mounts, the game's own "My Stable" window, its question and the name field (ds/world/horse_rules.py, stable_panel.py,
ask_window.py, horse_name.py) and F to get off (mounts.py), in the whole server with the switches of run_everything.bat. No port is
opened, no save of the owner is touched. `python tests/test_stable_panel.py [name]`."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import ask_window as A, horse_name as N, horse_window as H, horses, mounts, producer, ranch as R, horse_rules as L, stable_panel as S  # noqa: E402
from ds.world.inventory import EntityRef  # noqa: E402
from tests.test_company_ranch import F, Land  # noqa: E402

ON = {"ALTA_HORSE_RULES": "several,needstables", "ALTA_STABLE_PANEL": "1", "ALTA_HORSE_NAMING": "1"}
OFF = {name: "0" for name in ON}
HUD_ROW = (7, 279, {})


class Yard(Land):
    """Land with stables, their table and a purse."""

    def __init__(self, **more):
        super().__init__(**{**ON, **more})

    def __enter__(self):
        from ds.world import gameplay
        S._now = A._now = None                           # the server of the test before is no more
        for number in self.told():
            del producer.ANNOUNCED[number]
        gameplay._last = None
        gameplay._kept.clear()                           # what the test before owned
        return super().__enter__()

    def build(self):
        s = self.server
        s.panels.purse.amounts[771] = 9000.0
        self.stable = R._stable()
        self.stable.near_keeper = None
        self.ranch()
        self.house = self.put("building_stables", 1500)
        self.play(seconds=2.6)
        self.table, = R.tables(s.trade.placing.building)
        return self

    def buy(self, *kinds):
        for kind in kinds:
            assert "You bought" in self.stable.buy(kind), kind
        self.play(seconds=0.5)

    def f(self):
        self.before(self.table)
        self.tap(F)
        self.play(seconds=1.0)
        return self.server.panels.open

    @property
    def me(self):
        return self.server.body_entity_id or 3

    def parts(self):
        rows = A.with_parts(S.with_parts([HUD_ROW], self.me), self.me)
        assert producer.encode_ds_payload([r for r in rows if r is not HUD_ROW], 2) if len(rows) > 1 else True
        return {at: (net, state) for at, net, state in rows if at != 7}

    def press(self, instance, state, event, texts=()):
        done = self.server.panels.feed_click(self.me, instance, state, event, texts)
        self.play(seconds=0.3)
        return done

    def choose(self, animal):
        rows = S._now._rows()
        return self.press(S.ROWS_AT + rows.index(animal.id), 1, S.SELECTED)

    def ours(self):
        return [n for n, e in self.server.world.producer.entities.items() if n in S.NUMBERS and not e.leaving]

    def told(self):
        return [n for n in producer.ANNOUNCED if 27100 <= n < 27200]

    def room(self):
        return self.server.world.room_bits + (self.server.world.carried_bits or 0)

    def fine(self):
        bad = [x for x in self.faults.lines if any(w in x for w in ("STABLE", "ASK", "WORLD]", "HORSE"))]
        assert not bad and not self.server.world_errors, (bad, self.server.world_errors)


def test_the_window():
    with Yard() as g:
        g.build().buy("mule")
        g.stable.animal.name = "Buttercup"
        g.buy("horse")
        s = g.server
        one, two = L.owned(g.stable)
        g.play(seconds=1.0)
        rest = g.room()
        assert not g.ours() and not g.told() and not g.parts()
        g.before(g.table), g.tap(F)
        assert s.panels.open is None and len(g.ours()) == 2, "the animals first"
        g.play(seconds=1.0)
        assert s.panels.open == S.NAME, g.faults.lines
        parts = g.parts()
        assert [parts[n][0] for n in sorted(parts)] == [2968, 27100, 27101, 27101, 2953, 903]
        twins = [S._now.twins[a.id][0] for a in (one, two)]
        assert parts[S.HOUSE_AT][1]["var_values"][0].items == tuple(map(EntityRef, twins))
        assert parts[S.OWNER_AT][1]["var_values"][3] == EntityRef(twins[1]), "the new one is the active one"
        assert "Buttercup" in producer.ANNOUNCED.values() and s.world.producer.entities[twins[0]].position[2] < -5000 + s.world.player.position[2]
        bits = producer.encode_ds_payload([(a, *p) for a, p in parts.items()], 2).num_bits
        print("   bits: the parts", bits, "| booked with 2 animals", rest - g.room(), S._now.bits)
        # Make Active: the question first
        assert S.U_SELECTED not in parts[S.UI_AT][1]["var_values"]
        assert g.press(S.UI_AT, S.BODY, S.MAKE_ACTIVE) and A._now is None, "nothing is chosen"
        assert g.choose(one) and g.parts()[S.UI_AT][1]["var_values"][S.U_SELECTED] == EntityRef(twins[0])
        assert g.press(S.UI_AT, S.BODY, S.MAKE_ACTIVE) and A.current() is not None and g.stable.animal is two
        asked, ui = g.parts(), g.parts()[S.UI_AT][1]
        # READ states 15 and 16: the caller is the window's part, with its Power and its call; one form with ranch_panel.py
        assert asked[A.ASK_AT][1]["parent"] == S.UI_AT and asked[A.BOX_AT][1]["parent"] == A.ASK_AT
        assert ui["branch_value"] == S.U_LINK | S.U_OPEN | S.U_HAS_MINE | 0b11
        from ds.world import ranch_panel as R
        assert (A.ASK_BITS, A.BOX_BITS, A.BOX_STATE) == (R.D_IN, R.E_LINK, R.E_WIDGET)
        both = [(1, 27100, dict(branch_value=0)), (5, 6101, {})]
        assert A.with_parts(both, 3) is both and A.with_parts([(1, 279, {})], 3) == [(1, 279, {})], "one question, and only with its caller"
        assert g.press(A.BOX_AT, 1, A.CANCELLED) and g.stable.animal is two and s.panels.open == S.NAME
        g.press(S.UI_AT, S.BODY, S.MAKE_ACTIVE)
        s.panels.feed_input(()), s.panels.feed_input((31,))
        assert A.current() is None and s.panels.open == S.NAME and g.stable.animal is two, "Escape says no and the window stays"
        s.panels.feed_input(())
        g.press(S.UI_AT, S.BODY, S.MAKE_ACTIVE)
        assert g.press(A.BOX_AT, 1, A.OK, ["\"\""]) and g.stable.animal is one and g.parts()[S.OWNER_AT][1]["var_values"][3] == EntityRef(twins[0])
        assert not g.press(A.BOX_AT, 1, A.OK), "a second OK is nobody's"
        # Remove
        two.bags = [["stone", 1.0]]
        g.choose(two), g.press(S.UI_AT, S.BODY, S.REMOVE)
        assert A._now is None and "still carries" in g.red[-1] and len(L.owned(g.stable)) == 2
        two.bags = []
        g.press(S.UI_AT, S.BODY, S.REMOVE)
        assert g.parts()[S.UI_AT][1]["branch_value"] == S.U_LINK | S.U_OPEN | S.U_HAS_MINE | 0b11 << 6, "states 19 and 20"
        g.press(A.BOX_AT, 1, A.OK)
        assert not g.parts()[S.UI_AT][1]["branch_value"] & 0b11 << 6
        assert L.owned(g.stable) == [one] and S._now.selected is None
        g.play(seconds=1.5)
        assert g.ours() == [twins[0]] and [p[0] for _, p in sorted(g.parts().items())].count(27101) == 1
        # the X, and all of it goes
        assert g.press(S.UI_AT, S.FRAME, S.CLOSED) and s.panels.open is None and not g.parts()
        g.play(seconds=3.0)
        assert not g.ours() and not g.told() and g.room() == rest, (g.told(), g.room(), rest)
        assert g.f() == S.NAME, "and again"
        s.world.player.position = tuple(v + 3000 for v in g.home[:2]) + (g.home[2],)
        for _ in range(4):
            g.play(seconds=1.0)
            s.world.player.position = tuple(v + 3000 for v in g.home[:2]) + (g.home[2],)
        assert s.panels.open is None and not g.ours() and not g.told() and not S._now.bits, "walked away"
        g.fine()
    print("the window: rows, choosing, the question, Make Active, Remove, the X, walking away: OK")


def test_the_steps():
    made = []
    real = S.Opening._twin

    def spy(self, *a):
        from ds.world import spawns
        write, seen = spawns.encode_ds_data, []
        spawns.encode_ds_data = lambda scripts, *b, **k: seen.append(scripts) or write(scripts, *b, **k)
        try:
            return real(self, *a)
        finally:
            spawns.encode_ds_data = write
            made.append((self.step, set(seen[0][0]["state"]["var_values"])))
    S.Opening._twin = spy
    try:
        _the_steps()
    finally:
        S.Opening._twin = real
    assert {n for n, _ in made} >= {2, 3} and all((S.H_OWNER in v) is (n >= 3) for n, v in made), made


def _the_steps():
    want = {"frame": [2968, 27100], "list": [2968, 27100, 27101, 2953], "active": [2968, 27100, 27101, 2953, 903]}
    for step, nets in want.items():
        with Yard(ALTA_STABLE_PANEL=step) as g:
            g.build().buy("mule")
            assert g.f() == S.NAME, step
            assert [p[0] for _, p in sorted(g.parts().items())] == nets and bool(g.ours()) == (step != "frame"), step
            if step != "frame":
                g.choose(g.stable.animal)
                g.press(S.UI_AT, S.BODY, S.REMOVE)
                assert A._now is None and L.owned(g.stable), "never at the first click"
                g.press(S.UI_AT, S.BODY, S.REMOVE)
                assert bool(L.owned(g.stable)) == (step == "list")
            g.fine()
    with Yard() as g:                                    # nobody lives there yet
        g.build()
        assert g.f() == S.NAME and [p[0] for _, p in sorted(g.parts().items())] == [2968, 27100]
        g.fine()
    print("the four steps, and the window without an animal: OK")


def test_no_room_and_another_layout():
    with Yard() as g:
        g.build().buy("mule")
        world, room = g.server.world, g.server.world.room_bits
        world.room_bits = world.used_bits(wild=False) + 900
        left = world.room_bits
        g.before(g.table), g.tap(F)
        assert g.window.open and g.title() == "Manage Stables", "the page as before"
        assert not g.ours() and (S._now is None or S._now.over)
        world.room_bits = room
        g.window.hide()
        g.play(seconds=2.0)
        assert not g.told()
        shape, S.SHAPES[S.ROW] = S.SHAPES[S.ROW], (3, 2, 2, {})
        try:
            g.before(g.table), g.tap(F)
            assert g.window.open and not g.told() and not g.ours()
        finally:
            S.SHAPES[S.ROW] = shape
        g.window.hide()
        g.play(seconds=2.0)
        assert g.f() == S.NAME                           # and no room for the question: a second click does it
        world.room_bits = world.used_bits(wild=False) + 10
        g.choose(g.stable.animal), g.press(S.UI_AT, S.BODY, S.REMOVE)
        assert A._now is None and L.owned(g.stable)
        g.press(S.UI_AT, S.BODY, S.REMOVE)
        assert not L.owned(g.stable)
    print("no room, another layout: the page, and nothing is left behind: OK")


def test_a_rejoin_with_the_window_open():
    with Yard() as g:
        g.build().buy("mule", "mule")
        assert g.f() == S.NAME
        g.choose(L.owned(g.stable)[0]), g.press(S.UI_AT, S.BODY, S.MAKE_ACTIVE)
        assert A.current() is not None
        kept, active = g.server.gameplay._horse_dump(), g.stable.animal.id
        old = S._now
        g.server.world.things = dict(g.server.world.things)          # sim.new_game: this join is over
        assert not old.open and S.with_parts([HUD_ROW], g.me) == [HUD_ROW] and A.with_parts([HUD_ROW], g.me) == [HUD_ROW] and A._now is None
        assert not S.feed_click(g.me, S.UI_AT, S.BODY, S.MAKE_ACTIVE) and not A.feed_click(g.me, A.BOX_AT, 1, A.OK)
        assert g.stable.animal.id == active and len(kept["others"]) == 1
        g.play(seconds=2.5)
        assert not g.told() and not g.ours(), "nor does it leave a number behind"
    print("a new join: the old window and its question answer nobody: OK")


def test_the_name():
    class Beast:
        def __init__(self, bond=0.0):
            self.name, self.kind, self.bond = "Mule", "mule", bond
    good = 0.1 * horses.BOND_MAX
    assert "level 2" in N.said(Beast(), "Daisy") and "26 letters" in N.said(Beast(good), "x" * 27) and "Write a name" in N.said(Beast(good), " \n ")
    b = Beast(good)
    assert N.give(b, " Miss\n  Daisy ") == "It is called Miss Daisy now." or b.name == "Miss Daisy", b.name
    assert "already" in N.said(b, "Other") and b.name == "Miss Daisy", "once"
    assert A.typed(['"Old \\"Red\\""']) == 'Old "Red"' and A.typed([]) == "" and A.typed(["Bo"]) == "Bo"
    with Yard(ALTA_STABLE_PANEL="0") as g:
        g.build().buy("mule")
        a = g.stable.animal
        assert "level 2" in g.say("/horse name Daisy") and a.name == "Mule"
        g.open(g.table)
        a.bond = good
        g.window.fill()
        # checker 4: the field has no caller that can be sent (ask_window.py), so nothing of it ever goes out: the list, and /horse name
        assert not A.ask(g.server, A.NAME_HORSE, lambda text: None) and A._now is None and not g.told()
        assert "Name it" not in g.names() and "Name it >" in g.names(), g.names()
        assert "called Daisy" in g.say("/horse name Daisy") and a.name == "Daisy"
        g.window.fill()
        assert not g.told() and not g.parts() and "Name it" not in " ".join(g.names())
        g.fine()
    with Yard(ALTA_STABLE_PANEL="0", ALTA_HORSE_NAMING="rule") as g:
        g.build().buy("mule")
        g.stable.animal.bond = good
        g.open(g.table)
        g.click("Name it >"), g.click("Dusty")
        assert g.stable.animal.name == "Dusty" and A._now is None
    print("the name: the rule, the field, the list: OK")


def test_the_buying_window_says_why():
    with Yard() as g:
        g.build()
        w = H.Window(g.server)
        w.offer = H.Offer("horse", price=100.0)
        assert w.reasons() == []
        g.buy("mule")
        assert w.reasons() == [], "there are stables"
        g.server.trade.placing.up.pop(g.house)
        R.tables(g.server.trade.placing.building)
        assert w.reasons() == [L.NEED_STABLES]
        while not L.full(g.stable):
            g.buy("mule")
        assert w.reasons() == [H.FULL] and "full" in g.stable.buy("mule") and len(L.owned(g.stable)) == L.MOST == S.ROWS
        os.environ["ALTA_HORSE_RULES"] = "0"
        assert w.reasons() == [H.OWNS_ONE] and H.texts() == H.TEXTS
        os.environ["ALTA_HORSE_RULES"] = "several,needstables"
        H.announce()
        assert H.said(L.NEED_STABLES) is not None and H.said(H.FULL) is not None
        H.forget()
        assert not [n for n in producer.ANNOUNCED if 13800 <= n < 13850]
    print("the buying window: stables are asked for with the second animal: OK")


def test_f_gets_off():
    from tests.test_horses import stable
    os.environ["ALTA_RIDE_F"] = "1"
    try:
        for on in (True, False):
            os.environ["ALTA_RIDE_F"] = "1" if on else "0"
            s = stable(100.0)[0] if isinstance(stable(100.0), tuple) else stable(100.0)
            s.buy("mule")
            s.step(0.1)
            r = mounts.Riding(s)
            r.controls((), False, False)
            r.mount()
            for _ in range(3):
                s.world.clock += 0.5
                r.step(0.5), r.controls((), False, False)
            assert r.state == mounts.RIDING
            r.controls((25,), False, False), r.controls((), False, False)
            assert r.state == mounts.RIDING, "too early"
            s.world.clock += 3.0
            s.world.aimed = 4711
            r.controls((25,), False, False), r.controls((), False, False)
            assert r.state == mounts.RIDING, "F is for that thing"
            s.world.aimed = None
            r.controls((25,), False, True), r.controls((25,), False, False), r.controls((), False, False)
            assert r.state == mounts.RIDING, "pressed in a window"
            r.controls((25,), False, False)
            assert (r.state == mounts.DISMOUNTING) is on
    finally:
        os.environ.pop("ALTA_RIDE_F")
    print("F gets off, only with the switch: OK")


def test_f_at_a_box_while_riding():
    """One F does one thing: what trade.py finds in its wider view (no button shows at it) is not also the way off the horse."""
    with Yard(ALTA_RIDE_F="1", ALTA_STABLE_PANEL="0") as g:
        g.build().buy("mule")
        s, me = g.server, g.server.world.player
        x, y, z = me.position
        here = lambda dx, dy: (x + dx, y + dy, z)  # noqa: E731
        for near in (True, False):
            up, s.trade.placing.near = s.trade.placing.near, lambda: g.house if near else None
            s.trade.placing.use = lambda number: "used"
            from ds.world import prompts
            shown, prompts.shown = prompts.shown, lambda world, number: object() if number == g.house else shown(world, number)
            try:
                r = s.riding
                g.stable._put(here(-200, 0))
                r.state, g.stable.ridden, r._f_held, r._rides_since, s.world.aimed = mounts.RIDING, True, False, -99.0, None
                assert r.f_gets_off((F,), False) is not near
            finally:
                s.trade.placing.near, prompts.shown = up, shown
                r.state, g.stable.ridden = mounts.OFF, False
    print("F at a box while riding does not get off too: OK")


def test_switched_off():
    with Yard(**OFF) as g:
        g.build().buy("mule")
        rows = [HUD_ROW]
        g.open(g.table)
        assert g.title() == "Manage Stables" and g.names()[0] == "Mule, mule: ACTIVE"
        assert not any(n.startswith(("Give it away", "Name it from")) for n in g.names())
        assert S.with_parts(rows, g.me) is rows and A.with_parts(rows, g.me) is rows and not g.told() and not g.ours()
        assert "already own" in g.stable.buy("mule") and H.texts() is H.TEXTS
        assert "called Any Name" in g.say("/horse name Any Name")
        assert set(g.stable.dump()) == {"animal", "next_id"}
        pressed = frozenset((31, 27))
        assert A.keys(pressed) is pressed
        g.fine()
    print("switched off: the same lists, texts, rules and save: OK")


if __name__ == "__main__":
    tests = [f for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f) and (len(sys.argv) < 2 or any(a in n for a in sys.argv[1:]))]
    for test in tests:
        test()
    print(f"all {len(tests)} tests passed")
