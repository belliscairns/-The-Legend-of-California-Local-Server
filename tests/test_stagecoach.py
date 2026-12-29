"""The stagecoach (ds/world/stagecoach.py) with the whole server and a stand-in for the game. Standalone: python tests/test_stagecoach.py [part of a name]"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import chat, daynight, habitat, outposts, producer, prompts, shop_window as W, stagecoach as C  # noqa: E402
from tests.test_everything import switches  # noqa: E402 - also sets the size of a message as run_everything.bat does
from tests.test_move_player import up  # noqa: E402
from tests.test_rejoin import view_call  # noqa: E402
from tests.test_trade_play import CASH, F, Started  # noqa: E402

ON = {**switches(), "ALTA_STAGECOACH": "1", "ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_BANDITS": "0"}


def is_there(g, at, seconds=0.5):
    """The game says it is at this place."""
    g.game.call(*view_call(*up(at)))
    g.play(seconds=seconds)


def stand_at(g, driver, seconds=2.0):
    """The player stands 2 m from the driver and looks at him."""
    s, w = g.server, g.server.world
    at = tuple(a + (b - a) * 200.0 / math.dist(driver.at[:2], driver.arrive[:2]) for a, b in zip(driver.at[:2], driver.arrive[:2])) + (driver.at[2],)
    assert w.move_player(at), "one step"
    is_there(g, at, seconds)
    look(g, driver)
    g.play(seconds=0.4)
    assert driver.number in w.things, g.faults.lines


def look(g, driver):
    x, y = g.server.world.player.position[:2]
    yaw = math.degrees(math.atan2(driver.at[1] - y, driver.at[0] - x))
    g.server.commands.look(0.0, yaw)
    g.server.trade.yaw = yaw


def ready(g, kinds=("Outpost_General", "Outpost_Food", "Outpost_Horse"), money=100):
    """Three outposts are known, the player stands at the first one's driver."""
    s, w = g.server, g.server.world
    is_there(g, w.player.position, 1.0)
    c = w.coaches
    drivers = [next(d for d in c.drivers.values() if d.place.kind == k) for k in kinds]
    w.outposts.found["outpost"][:] = [d.place.key for d in drivers]
    daynight.move_to(s, 10.0)
    stand_at(g, drivers[0])
    s.panels.purse.amounts[CASH] = float(money)
    return c, drivers


def cash(g):
    return g.server.panels.purse.amounts[CASH]


def names(window):
    return [W.row_name(shown.row) for shown in window.rows]


def press(g, driver):
    """F through the server's own way for keys; the stand-in game does not turn its view, so the look is given here."""
    s = g.server
    look(g, driver)
    s.trade.feed_input([], s.trade.yaw), s.trade.feed_input([F], s.trade.yaw), s.trade.feed_input([], s.trade.yaw)
    g.play(seconds=0.2)


def test_off_without_the_switch():
    with Started(**{**ON, "ALTA_STAGECOACH": "0"}) as g:
        assert not hasattr(g.server.world, "coaches") and C.of(g.server.world) is None
        assert "there are no coaches" in g.say("/coach")


def test_every_stop_is_beside_the_coach():
    with Started(**ON) as g:
        c = g.server.world.coaches
        assert len(c.drivers) == 37 and all(d.place.kind != "Outpost_Fishing" for d in c.drivers.values())
        for d in c.drivers.values():
            x, y, z, _ = c.outposts.kinds[d.place.kind]["stands"]["stagecoach"]["at"]
            real, _ = C.Coaches._spot(c, d.place, x, y, z, 0.0)
            assert math.dist(d.at, real) < 300 and 199 <= math.dist(d.at, d.arrive) <= 320 and d.at[2] == real[2]
            turn = math.degrees(math.atan2(d.arrive[1] - d.at[1], d.arrive[0] - d.at[0])) - d.yaw
            assert abs((turn + 180) % 360 - 180) < 12, "he looks at who arrives"


def test_f_a_click_and_there():
    with Started(**ON) as g:
        s, w = g.server, g.server.world
        c, (here, near, far) = ready(g)
        assert s.trade.shops.keeper(here.number) is None and not s.jobs._is_giver(here.number), "he is no shopkeeper"
        assert prompts.shown(w, here.number).kind == "coach" and prompts.sign_scripts("coach")
        press(g, here)
        window = W.current(s.trade)
        assert window.open and window.page.title() == "Stagecoach", (g.faults.lines, list(s.panels.chat.lines))
        assert len(window.rows) == 2 and all(row.row.price == 5 for row in window.rows), names(window)
        order = sorted((near, far), key=lambda d: math.dist(d.place.at[:2], here.place.at[:2]))
        assert [n.rsplit(",", 1)[0] for n in names(window)] == [d.place.name[:len(n.rsplit(",", 1)[0])] for n, d in zip(names(window), order)]
        to, clock = order[0], habitat.now(w)
        assert window.click(3, W._parts["rows"][0], W.R_ROW, W.LEFT_CLICK) and cash(g) == 100, "a left click only chooses"
        g.play(seconds=1.0)
        assert window.click(3, W._parts["rows"][0], W.R_ROW, W.RIGHT_CLICK)
        assert cash(g) == 95 and not window.open and c.ride, (cash(g), window.note)
        assert not window.click(3, W._parts["rows"][0], W.R_ROW, W.RIGHT_CLICK)
        assert w.player.position[:2] == to.arrive[:2] and w.player.position[2] == to.arrive[2] + C.LIFT
        g.play(seconds=1.0)
        assert c.ride, "the game has not said yet that it is there"
        is_there(g, w.player.position, 2.0)
        assert c.ride is None and cash(g) == 95
        ride = math.dist(here.place.at[:2], to.place.at[:2]) / C.SPEED
        assert ride < habitat.now(w) - clock < ride + 10, "the ride took its time of the day"
        assert to.number in w.things and here.number is None, "the driver here is there, the one left behind is not"
        press(g, to)
        assert W.current(s.trade).page.driver is to and any(here.place.name[:20] in n for n in names(W.current(s.trade)))
        assert not [x for x in g.faults.lines if "COACH" in x or "SHOP" in x or "failed" in x], g.faults.lines


def test_refusals_cost_nothing():
    with Started(**ON) as g:
        s, w = g.server, g.server.world
        c, (here, near, far) = ready(g, money=4)
        at = w.player.position

        def no(words, what=None):
            before = cash(g)
            said = s._command(f"/coach {what or near.place.name}")
            assert words in said, (words, said)
            assert cash(g) == before and w.player.position == at and c.ride is None, words
        no("that costs")
        s.panels.purse.amounts[CASH] = 50.0
        no("already there", here.place.name)
        other = next(d for d in c.drivers.values() if d not in (here, near, far) and
                     sum(d.place.name.lower() in e.place.name.lower() for e in c.drivers.values()) == 1)
        no("have not been there", other.place.name)
        no("list has 2", "7")
        daynight.move_to(s, 23.5)
        press(g, here)
        assert not any("night" in str(name) for name in names(W.current(s.trade))) and len(names(W.current(s.trade))) == 2, "by night the coach runs too (READ)"
        daynight.move_to(s, 10.0)
        s.riding.state = "Ride"
        no("off your horse")
        s.riding.state = "off"
        from ds.world import lawless
        real, lawless.active = lawless.active, lambda: True
        no("lawless")
        lawless.active = real
        s.timber.hand = object()
        no("log down")
        s.timber.hand = None
        real, c._hunted = c._hunted, lambda: True
        no("in a fight")
        c._hunted = real
        real, w.move_player = w.move_player, lambda place: False
        no("cannot leave now")

        def broken(place):
            raise RuntimeError("test")
        w.move_player = broken
        no("cannot leave now")
        w.move_player = real
        w.player.position = (at[0] + 2_000, at[1], at[2])
        assert "no coach driver" in s._command("/coach 1") and "The nearest you know" in s._command("/coach")
        w.player.position = at
        g.say("/kill")
        assert s.health.down
        assert "you are down" in s._command("/coach 1") and cash(g) == 50


def test_a_bandit_who_saw_you():
    with Started(**{**ON, "ALTA_BANDITS": switches().get("ALTA_BANDITS", "1") or "1"}) as g:
        c, (here, near, _) = ready(g)
        assert not c._hunted()
        g.say("/spawn bandit", 2.0)
        minds = g.server.combat.bandits.minds
        assert minds, g.faults.lines
        next(iter(minds.values())).alert = True
        assert "in a fight" in g.server._command("/coach 1") and cash(g) == 100


def test_the_game_never_went():
    with Started(**ON) as g:
        s, w = g.server, g.server.world
        c, (here, near, _) = ready(g)
        at, clock = w.player.position, habitat.now(w)
        assert s._command(f"/coach {near.place.name}").startswith("The coach takes you"), g.faults.lines
        assert cash(g) == 95
        for _ in range(9):
            is_there(g, at, 10.0)                        # it goes on to report the old place
        assert c.ride is None and cash(g) == 100, (c.ride, cash(g))
        assert math.dist(w.player.position[:2], at[:2]) < 500 and habitat.now(w) - clock < 95


def test_words_for_the_player():
    assert chat.hint_for("Get off your horse first") and chat.hint_for("Not while you are in a fight")
    assert chat.hint_for("The coach did not get there: you have your money back.")
    assert all(len(short) <= 60 for _, short in chat.HINTS)
    known = open(os.path.join(os.path.dirname(C.__file__), "stagecoach.py"), encoding="utf-8").read()
    assert "18500" not in known and producer                # no announced number of its own


def test_a_ride_that_the_end_of_the_server_cut_off():
    """Paid and not there: the saved game holds the ride. Back at the old place the fare comes back, once; at the new place it does not."""
    with Started(**ON) as g:
        c, (here, near, _) = ready(g)
        g.server._command(f"/coach {near.place.name}")
        kept, there = g.server.progression.dump()["stagecoach"], near.arrive
        assert kept["ride"]["fare"] == 5
    import json
    kept = json.loads(json.dumps(kept))
    for arrived in (False, True):
        with Started(**ON) as g:
            c, (here, near, _) = ready(g, money=95)
            if arrived:
                assert g.server.world.move_player(there)
                is_there(g, there)
            c.load(kept)
            g.play(seconds=1.0)
            assert c.ride is None and cash(g) == (95 if arrived else 100), (arrived, cash(g))
            g.play(seconds=2.0)
            assert cash(g) == (95 if arrived else 100) and g.server.progression.dump()["stagecoach"] == {"ride": None}
    for bad in (None, {}, {"ride": 3}, {"ride": None}):
        c.load(bad)
        assert c.ride is None


def test_the_real_key():
    """F in an input of the game, with the choice of prompts.py: the driver stands straight ahead."""
    with Started(**ON) as g:
        s, w = g.server, g.server.world
        c, (here, _, _) = ready(g)
        at = (here.at[0] - 180.0, here.at[1], here.at[2])
        is_there(g, w.player.position, 1.0)
        assert w.move_player(at)
        is_there(g, at, 1.0)
        g.play(F, seconds=0.15), g.play(seconds=0.3)
        window = W.current(s.trade)
        assert window.open and window.page.title() == "Stagecoach", (s.trade.yaw, g.faults.lines)
        assert not [x for x in g.faults.lines if "PARTY" not in x], g.faults.lines


def test_a_world_nobody_has_read():
    from tests.test_townsfolk import own
    with own(), Started(**ON) as g:
        from ds.world import terrain
        c = g.server.world.coaches
        assert c.outposts.source == "own" and c.drivers
        for d in c.drivers.values():
            low = terrain.land().at(*d.arrive[:2])
            assert low is None or abs(d.arrive[2] - low) < 1


def _visit(v, money=None):
    w = v.world
    c = w.coaches
    drivers = [next(d for d in c.drivers.values() if d.place.kind == k) for k in ("Outpost_General", "Outpost_Food")]
    if money is not None:
        w.outposts.found["outpost"][:] = [d.place.key for d in drivers]
        daynight.move_to(v.s, 10.0)
        v.play(w.player.position, 1.0)
        assert w.move_player(drivers[0].arrive)
        v.play(drivers[0].arrive, 6.0)
        v.money[CASH] = float(money)
    return c, drivers


def test_leave_and_come_back():
    """The saved game itself: after a ride, and out of the game in the middle of one; the world kept, and a server started again."""
    from tests.test_persistence import Clock, One
    more = {k: v for k, v in ON.items() if k not in ("ALTA_SAVE", "ALTA_JOIN_FADE")}
    kept = dict(os.environ)
    try:
        for again in (False, True):
            with Clock() as clock:
                name = f"coach{again:d}"
                v = One(name, clock, **more).join()
                c, (here, to) = _visit(v, 100)
                assert here.number in v.world.things
                assert v.s._command(f"/coach {to.place.name}").startswith("The coach takes you")
                v.play(v.world.player.position, 3.0)
                assert c.ride is None and v.money[CASH] == 95
                v.leave()
                v = One(name, clock, **more) if again else v
                v.join(to.arrive, 6.0)
                c, (here, to) = _visit(v)
                assert v.money[CASH] == 95 and c.ride is None and math.dist(v.world.player.position[:2], to.arrive[:2]) < 300
                assert {here.place.key, to.place.key} <= set(v.world.outposts.found["outpost"])
                assert to.number in v.world.things and sum(C.is_driver(v.world, n) for n in v.world.things) == 1
                assert v.s._command(f"/coach {here.place.name}").startswith("The coach takes you"), v.s._command("/coach")
                v.leave()                                # paid, and the game has not said that it is there
                v = One(name, clock, **more) if again else v
                v.join(v.world.player.position if v.world.player else to.arrive, 6.0)
                c, (here, to) = _visit(v)
                there = math.dist(v.world.player.position[:2], here.arrive[:2]) < 2_000
                assert c.ride is None and v.money[CASH] == (90 if there else 95), (again, there, v.money[CASH])
                v.leave()
    finally:
        os.environ.clear()
        os.environ.update(kept)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (len(sys.argv) < 2 or sys.argv[1] in name):
            test()
            print("ok", name)
