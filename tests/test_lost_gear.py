"""What a death costs and the box it lies in (ds/world/lost_gear.py, ALTA_LOST_GEAR), in the whole server with a stand-in game:
the settings of run_everything.bat that touch it. Standalone: `python tests/test_lost_gear.py [part of a name]`."""
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_trade_play import CASH, F, Started                        # noqa: E402
from tests.test_move_player import up                                     # noqa: E402
from tests.test_rejoin import Clock, view_call                            # noqa: E402
from tests.test_world_start import KEPT, One                              # noqa: E402
from ds.world import hud_status, lost_gear as L, shop_window as W         # noqa: E402

ON = {"ALTA_LOST_GEAR": "1", "ALTA_WINDOW_PAGES": "1", "ALTA_SHOP_WINDOW": "buy", "ALTA_SHOP_WINDOW_ROWS": "12",
      "ALTA_SHOP_WINDOW_BITS": "data", "ALTA_PROMPTS": "1", "ALTA_CHAT_MESSAGES": "0", "ALTA_LIFE_SCRIPT": "1",
      "ALTA_WILDLIFE": "0", "ALTA_SPAWNS": "0", "ALTA_BEACH": "0"}


def on(**more):
    return Started(**{**ON, **more})


def cash(s):
    return s.panels.purse.amounts.get(CASH, 0.0)


def boxed(s):
    return sum(h[1] for row in s.lost_gear.rows for h in row["holds"] if h[0] == L.CASH)


def die(g):
    """Down, given up, and dead."""
    g.say("/kill")
    assert g.server.health.downed.phase == "bleeding"
    g.server.health.downed.die(g.server.health.downed.clock(), "the test")
    assert g.server.health.downed.phase == "dead"


def wake(g):
    g.say("/respawn", 1.0)
    g.game.call(*view_call(*up(g.server.world.player.position)))
    g.play(seconds=2.5)
    assert not g.server.health.down


def go_to(g, number):
    """Beside the box, looking at it (the stand-in game always looks along yaw 0)."""
    s = g.server
    x, y, z = s.world.things[number].place
    assert s.world.move_player((x - 150, y, z))
    for _ in range(3):
        g.game.call(*view_call(*up((x - 150, y, z))))
        g.play(seconds=0.5)
    assert math.dist(s.world.player.position[:2], (x, y)) < 250




def tap(g):
    g.play(seconds=0.2), g.play(F, seconds=0.13), g.play(seconds=0.3)


def names():
    return [W.row_name(shown.row) for shown in W._now.rows]


def click(g, name, event=None):
    at = names().index(name)
    assert W.feed_click(W._now._body(), W._parts["rows"][at], W.R_ROW, event or W.RIGHT_CLICK)
    g.play(seconds=0.5)


def clean(g):
    bad = [x for x in g.faults.lines if "LOST" in x or "PAGES" in x or "SHOP WINDOW" in x or "failed" in x or "could not" in x]
    assert not bad and not g.server.world_errors, bad


def test_death_box_key_page_and_back():
    with on() as g:
        s = g.server
        before, many = cash(s), len(s.world.things)
        die(g)
        cost = before - cash(s)
        assert cost in L.COSTS and boxed(s) == cost and len(s.lost_gear.rows) == 1, (before, cash(s))
        body = s.world.player.position
        g.play(seconds=2.0)
        assert not s.lost_gear.things and len(s.world.things) == many, "not before they are up"
        wake(g)
        assert cash(s) == before - cost
        (number,), (row,) = s.lost_gear.things, s.lost_gear.rows
        assert math.dist(s.world.things[number].place[:2], body[:2]) < 1 and number not in s.loot.boxes
        assert s.world.things[number].entity.prompt.kind == "sack"
        go_to(g, number)
        tap(g)
        assert W._now is not None and W._now.open, g.faults.lines
        g.play(seconds=1.0)
        assert names()[0] == f"Take ${cost:.2f}" and names()[-1] == "Leave it for good >", names()
        assert cash(s) == before - cost, "opening it takes nothing"
        click(g, names()[0])
        assert cash(s) == before and not s.lost_gear.rows and number not in s.world.things
        g.play(seconds=2.0)
        assert not W._now.open
        tap(g)
        assert cash(s) == before, "a second time there is nothing"
        clean(g)
    print("death, box, F, page, back: OK")


def test_little_cash_none_and_two_deaths():
    with on() as g:
        s = g.server
        s.panels.purse.amounts[CASH] = 7.25
        die(g), wake(g)
        first = boxed(s)
        die(g), wake(g)
        assert boxed(s) + cash(s) == 7.25 and cash(s) == 7.25 - first - (boxed(s) - first)
        assert len(s.lost_gear.rows) == 2 and all(h[1] > 0 for r in s.lost_gear.rows for h in r["holds"]), "each its own box"
        s.panels.purse.amounts[CASH] = 0.0
        die(g), wake(g)
        assert len(s.lost_gear.rows) == 2 and cash(s) == 0.0, "no cash, no box"
        clean(g)
    print("less than it costs, nothing, two boxes: OK")


def test_down_far_and_full():
    """Refusals: who is down cannot take it; what finds no room stays, and is there once."""
    with on() as g:
        s = g.server
        lost = []

        def lawless(server, place):
            """As the lawless land would: 3 stone out of the backpack, worn as they were."""
            return [L.Part("stone", 3.0, lambda: lost.append(3)), L.Part("wood", 1.0, lambda: 1 / 0)]
        L.also_drops(lawless)
        try:
            die(g), wake(g)
        finally:
            L.PROVIDERS.clear()
        (row,), (number,) = s.lost_gear.rows, s.lost_gear.things
        assert lost == [3] and [h[0] for h in row["holds"]] == [L.CASH, "stone"], "what cannot be taken stays with the player"
        go_to(g, number), tap(g), g.play(seconds=1.0)
        assert names()[0] == "Take everything", names()
        give, have = s.giver.give, cash(s)

        def full(*_):
            raise ValueError("the backpack has no room for it")
        s.giver.give = full
        click(g, "Take everything")
        assert [h[0] for h in row["holds"]] == ["stone"] and cash(s) > have and s.lost_gear.rows == [row]
        assert W._now.note == "Your backpack could not take all of it", W._now.note
        s.giver.give = give
        before = g.bag().get("stone", 0)
        g.say("/kill")
        g.play(seconds=0.5)
        W._now._act(W._now.rows[0].row)
        assert row["holds"], "not while they are down"
        g.say("/respawn", 1.0)
        assert s.lost_gear.take(row).startswith("You have back: 3 "), row
        g.play(seconds=1.0)
        assert g.bag().get("stone", 0) == before + 3 and not s.lost_gear.rows
        try:
            s.lost_gear.take(row)
            raise AssertionError("twice")
        except ValueError:
            pass
        clean(g)
    print("down, no room, other things too: OK")


def test_given_up_only_when_asked_twice_and_the_time():
    with on() as g:
        s = g.server
        die(g), wake(g)
        (number,), left = s.lost_gear.things, cash(s)
        go_to(g, number), tap(g), g.play(seconds=1.0)
        click(g, "Leave it for good >", W.LEFT_CLICK)
        g.play(seconds=1.0)
        click(g, "< No, keep it", W.LEFT_CLICK)
        assert len(s.lost_gear.rows) == 1
        g.play(seconds=1.0)
        click(g, "Leave it for good >", W.LEFT_CLICK)
        g.play(seconds=1.0)
        click(g, "Yes, I do not want it back")
        assert not s.lost_gear.rows and number not in s.world.things and cash(s) == left
        die(g), wake(g)
        s.lost_gear.rows[0]["left"] = 1.5
        g.play(seconds=3.0)
        assert not s.lost_gear.rows and not s.lost_gear.things
        clean(g)
    print("given up, and the time over: OK")


def test_f_takes_all_at_once_and_without_a_window():
    for more in ({"ALTA_LOST_GEAR": "take"}, {"ALTA_WINDOW_PAGES": "0"}):
        with on(**more) as g:
            s, before = g.server, cash(g.server)
            die(g), wake(g)
            (number,) = s.lost_gear.things
            assert cash(s) < before
            go_to(g, number), tap(g)
            assert cash(s) == before and not s.lost_gear.rows, more
            clean(g)
    print("F takes it all: OK")


def test_with_all_that_the_owner_has_on():
    """Every switch of run_everything.bat; and the F that woke them up must not keep the next F from working."""
    text = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switches/base_switches.bat"),
                encoding="utf-8", errors="replace").read()
    env = dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', text, re.M))
    env.pop("ALTA_SAVE", None)
    with Started(**{**env, "ALTA_LOST_GEAR": "1", "ALTA_START_KIT": "test"}) as g:
        s, said, hint = g.server, [], hud_status.hint
        hud_status.hint = lambda text: said.append(text) or hint(text)
        try:
            before = cash(s)
            die(g)
            assert s.health.downed.screen is not None and cash(s) < before
            g.play(seconds=1.0)
            for _ in range(40):                              # the death screen's button, with F, which stays down a moment
                g.play(seconds=0.5), g.play(F, seconds=0.5)
                if not s.health.down:
                    break
            g.play(F, seconds=0.2)
            assert not s.health.down, "F at the death screen gets them up"
            g.game.call(*view_call(*up(s.world.player.position)))
            g.play(seconds=6.0)
            assert "What you lost lies where you died: go and get it" in said, said
            x, y, z = s.lost_gear.rows[0]["place"]
            assert s.world.move_player((x - 1000, y, z))     # they walk back: only then it is certain to be in the world
            g.game.call(*view_call(*up((x - 1000, y, z)))), g.play(seconds=2.0)
            (number,) = s.lost_gear.things
            go_to(g, number)
            tap(g), g.play(seconds=1.0)
            if s.lost_gear.rows:                             # the page; when too much is around for its rows F took it all
                assert W._now.open and names()[0].startswith("Take $"), (names(), g.faults.lines)
                click(g, names()[0])
            else:
                assert not W._now.open
            assert cash(s) == before and not s.lost_gear.rows and number not in s.world.things
            clean(g)
        finally:
            hud_status.hint = hint
    print("with everything on, woken up with F: OK")


def test_off_nothing_is_taken():
    with on(ALTA_LOST_GEAR="0") as g:
        before = cash(g.server)
        die(g), wake(g)
        assert cash(g.server) == before and getattr(g.server, "lost_gear", None) is None
        assert g.server.health.downed.on_dead is None
    print("off: OK")


def _total(file):
    """All the cash of a saved game: the purse and the boxes."""
    boxes = file["progression"]["parts"]["lost_gear"]["boxes"]
    return file["players"]["1"]["money"]["cash"] + sum(h[1] for b in boxes for h in b["holds"]), len(boxes)


def _dies(v):
    v.s._command("/kill")
    v.s.health.downed.die(v.s.health.downed.clock(), "the test")


def _saves(name, **env):
    """The server stops while they are dead; a new one; they leave and come again; the box is there once, and so is the cash."""
    path = None
    with Clock() as clock:
        v = One(name, clock, **{**ON, **env})
        v.join()
        all_of_it = cash(v.s)
        _dies(v)
        assert cash(v.s) + boxed(v.s) == all_of_it and boxed(v.s) > 0
        cost = boxed(v.s)
        assert v.s.keeper.close(), v.s.keeper.error          # the console window is closed, in the same moment
        assert _total(v.file) == (all_of_it, 1), v.file["progression"]
    with Clock() as clock:
        v = One(name, clock, **{**ON, **env})
        v.join(place=False, seconds=4.0)
        assert not v.s.health.down and cash(v.s) == all_of_it - cost and boxed(v.s) == cost
        left = v.s.lost_gear.rows[0]["left"]
        assert left <= L.DURATION
        sacks = lambda: [n for n, t in v.world.things.items() if n in v.s.lost_gear.things]            # noqa: E731
        place = v.s.lost_gear.rows[0]["place"]
        for _ in range(2):
            v.leave()
            assert _total(v.file) == (all_of_it, 1)
            assert not [r for r in v.file.get("local_world", {}).get("containers", ())
                        if math.dist(r["place"][:2], place[:2]) < 1], "in one list only"
            v.join(place=False, seconds=4.0)
            assert len(v.s.lost_gear.rows) == 1 and len(sacks()) == 1, v.world.things
            at = [n for n, t in v.world.things.items() if math.dist(t.place[:2], place[:2]) < 1]
            assert at == sacks(), "one sack at that place, not one more for each join"
        assert v.s.lost_gear.rows[0]["left"] < left
        assert v.s.lost_gear.take(v.s.lost_gear.rows[0]) and cash(v.s) == all_of_it
        assert v.s.keeper.close()                              # and stops in the moment it is taken
        assert _total(v.file) == (all_of_it, 0) and v.s.world_errors == 0
    with Clock() as clock:
        v = One(name, clock, **{**ON, **env})
        v.join(place=False, seconds=3.0)
        assert cash(v.s) == all_of_it and not v.s.lost_gear.rows and not v.s.lost_gear.things
        v.leave()


def test_saved_stopped_and_joined_again():
    _saves("lost_new")
    print("stop, load, join again: OK")


def test_the_same_in_a_kept_world():
    _saves("lost_kept", **KEPT)
    print("stop, load, join again, in a kept world: OK")


def test_a_game_that_falls_quiet():
    """The connection is gone without a goodbye around a death: whichever moment is saved, the cash is there once."""
    with Clock() as clock:
        v = One("lost_quiet", clock, **{**ON, **KEPT})
        v.join()
        all_of_it = cash(v.s)
        for _ in range(8):                                   # the server goes on alone, and they die meanwhile
            clock.now += 0.5
            v.s.send_world_heartbeats()
        _dies(v)
        for _ in range(40):
            clock.now += 0.5
            v.s.send_world_heartbeats()
        assert v.s.keeper.close()
        assert _total(v.file)[0] == all_of_it, _total(v.file)
    print("fallen quiet: OK")


def test_a_box_that_cannot_be_read_stays_in_the_file():
    class S:
        class world:
            clock = 0.0
    made = L.LostGear(S)
    good = {"place": [1, 2, 3], "left": 5, "holds": [[L.CASH, 5, {}]]}
    made.load({"boxes": [good, {"place": "?"}]})
    assert len(made.rows) == 1 and {"place": "?"} in json.loads(json.dumps(made.dump()))["boxes"]
    print("a broken row: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in name):
            test()
