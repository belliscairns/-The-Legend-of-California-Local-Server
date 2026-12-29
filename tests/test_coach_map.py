"""The stagecoach's map (ds/world/coach_map.py: ALTA_COACH_MAP), in the whole server with a stand-in for the game: F, what is sent in each
step, the two kinds of click, refusals, no room, walking away, a rejoin, and the switch off. Offline: no game.
Standalone: `python tests/test_coach_map.py [part of a name]`."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from ds.world import coach_map as K, daynight, map_places as M, producer, shop_window as W, window_actions, worldmap  # noqa: E402
from ds.world.inventory import EntityRef  # noqa: E402
from tests import test_item_moves as I  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_stagecoach import cash, is_there, press, ready  # noqa: E402
from tests.test_trade_play import CASH  # noqa: E402
from tests.test_waymarks import Answered, recorded  # noqa: E402

BASE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "base")
PLAIN = {**switches(), "ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_BANDITS": "0"}


def on(step="click", **more):
    return Answered(**{**PLAIN, "ALTA_COACH_MAP": step, **more})


def the_map(g):
    return g.server.world.coaches.map


def marks(g):
    return {n: e for n, e in g.server.world.producer.entities.items() if n in K.IDS and not e.leaving}


def told(entity):
    entity.ds_lost()
    return {one["script"]: one["state"] for one in entity.ds_data(10_000).told[2]}


def body(g):
    """The body's scripts as wire_instances gives them: 611 and what comes with the coach's map."""
    return {net: (at, st) for at, net, st in K.with_parts(g.server, [(5, 279, {}), (8, 611, {})], g.server.body_entity_id)}


def map_click(g, x, y):
    """A click on the map as the server reads one (the form of the owner's four, test_waymarks.py)."""
    w = recorded(29)                                     # one of the owner's own, with another place in it
    value = I.input_decode._Reader(I.BitReader(w.to_bytes(), w.num_bits)).value(
        I.input_decode.ONE_SHOT, I.input_decode._default(I.input_decode.ONE_SHOT))["ClientOnlyExitInputs"][0]["Data"]
    window_actions.content(value)[1]["Location"].update(X=x, Y=y)
    shoot(g, worldmap.MAP_ID, value)


def shoot(g, entity, value):
    s = g.server
    s._on_one_shots([{"Id": 1, "Frame": {"Value": s.input_seen}, "UserWidgetInputs": [],
                      "ClientOnlyExitInputs": [{"SourceNodeId": {"Data": {"EntityId": entity, "InstanceId": 1, "NodeIndex": 0}}, "Data": value}]}])
    g.play(seconds=0.3)


def button(g, number, part=2):
    """The card's Travel, written with the game's own bits and read by the server's reader."""
    c = I.Changes()
    c.changed(), c.changed(), c.number(77), c.changed(), c.number(9), c.same()
    c.changed(), c.changed(), c.raw("00"), c.w.write_bits(1, 4), c.same(), c.changed(), c.changed(), c.changed()
    c.number(g.server.body_entity_id), c.number(K.I_TARGET), c.number(1, 16)
    I.typed(c, f"_+DR_Lib_Stagecoach+RootScript_Proxy{part}+OutLink0", [("entity", number)])
    c.same(), c.changed()
    shoot(g, g.server.body_entity_id, I.read_shot(c.w)["ClientOnlyExitInputs"][0]["Data"])


def clean(g):
    bad = [x for x in g.faults.lines if "COACH" in x or "MAP" in x or "failed" in x or "left out" in x or "WORLD]" in x]
    assert not bad and not g.server.world_errors and not g.server.world.producer.failures, bad


def test_f_opens_the_map_and_a_click_travels():
    with on() as g:
        s, w = g.server, g.server.world
        c, (here, near, far) = ready(g)
        g.play(seconds=3.0)
        room = w.room_bits
        assert not marks(g) and not [n for n in producer.ANNOUNCED if 26900 <= n <= 26999], "at rest nothing of it is there"
        press(g, here)
        assert s.panels.shown == ["map"] and not W.current(s.trade).open, (s.panels.shown, g.faults.lines)
        g.play(seconds=1.0)
        assert len(marks(g)) == 2 and set(the_map(g).hand.marks) == {near.place.key, far.place.key}, "not where one is already"
        number = the_map(g).hand.marks[near.place.key][0]
        said = told(marks(g)[number])
        assert set(said) == {M.OUTPOST, M.ANNOTATION, M.SEEN_BY} and set(said[M.OUTPOST]["var_values"]) == {1, 2}, "the form that was SEEN"
        assert said[M.ANNOTATION]["var_values"][0].netid == worldmap.LAYER_HIGH
        title = producer.ANNOUNCED[said[M.OUTPOST]["var_values"][1].number]
        assert title.endswith(" (5 dollars)") and len(title) <= 40 and title[:5] == near.place.name[:5], title
        assert body(g).keys() == {279, 611}, "step click puts nothing on the body"
        press(g, here)
        assert s.panels.shown == ["map"], "F again: it is open"
        x, y = near.place.at[:2]
        map_click(g, x + 300_000.0, y + 300_000.0)
        assert the_map(g) is not None and cash(g) == 100 and c.ride is None, "far from every stop: the waypoint's"
        g.play(seconds=7.0)
        assert not [n for n in producer.ANNOUNCED if 26900 <= n <= 26999] and w.room_bits <= room, "the texts are not told for ever"
        map_click(g, x + 9_000.0, y)
        assert cash(g) == 95 and c.ride and c.map is None and not s.panels.shown
        assert w.player.position[:2] == near.arrive[:2] and not marks(g)
        map_click(g, x, y)
        assert cash(g) == 95, "a second click pays nothing"
        is_there(g, w.player.position, 8.0)
        assert c.ride is None and cash(g) == 95
        assert not [m for m in w.life.managers if isinstance(m, K.CoachMap)] and not [n for n in producer.ANNOUNCED if 26900 <= n <= 26999]
        press(g, near)
        assert s.panels.shown == ["map"] and the_map(g).driver is near and here.place.key in the_map(g).hand.marks
        clean(g)
    print("F, the map, a click, there: OK")


def test_the_steps_and_the_button():
    for step, scripts in (("call", {7610, 4600}), ("mode", {7610, 4600, 7620}), ("node", {7610, 4600, 7620}), ("fare", {7610, 4600, 7620})):
        with on(step) as g:
            s, w = g.server, g.server.world
            c, (here, near, _) = ready(g)
            library = lambda: {row[1] for row in told_of(w.bag._library(1))}
            before, books = w.room_bits, library()
            assert body(g).keys() == {279, 611}, "at rest nothing"
            press(g, here)
            g.play(seconds=1.0)
            rows, me = body(g), s.body_entity_id
            assert rows.keys() - {279, 611} == scripts, (step, rows.keys(), g.faults.lines)
            at, state = rows[7610]
            assert (at, state["parent"], state["branch_value"]) == (21180, 8, 0b11001)
            assert state["var_values"] == {0: EntityRef(me), 1: EntityRef(here.number), 2: EntityRef(here.number)}
            assert (rows[4600][0], rows[4600][1]["parent"], rows[4600][1]["branch_value"], rows[4600][1]["var_values"]) == (21181, 21180, 0b101, {})
            assert rows[4600][1]["link"] == (me, (me, 21180), (me, 8)), "called by 7610, defined by the map's 611: ^ShowMap is looked up there"
            sent = [(at, net, st) for net, (at, st) in rows.items() if net in scripts]
            bits = producer.encode_ds_payload(sent, 2).num_bits
            assert bits < K.PART_BITS, bits
            number = the_map(g).hand.marks[near.place.key][0]
            said = told(marks(g)[number])
            print(f"   {step}: the body's parts {bits} bits; a mark {producer.encode_ds_payload([(n + 1, k, v) for n, (k, v) in enumerate(said.items())], 0).num_bits}; room {before - w.room_bits}")
            assert library() - books == ({4909} if step == "fare" else set())
            if step in ("node", "fare"):
                assert said[1727]["var_values"] == {0: EntityRef(number)} == {0: said[1656]["var_values"][5]} and said[1727]["branch_value"] == 0
                map_click(g, *near.place.at[:2])
                assert cash(g) == 100 and c.ride is None and the_map(g) is not None, "here the card's button travels"
                button(g, 4), button(g, 0)
                assert cash(g) == 100 and the_map(g) is not None, "no stop of ours"
                button(g, number, 1 if step == "fare" else 2)
            else:
                assert 1727 not in said
                button(g, number)
                assert cash(g) == 100, "a step that has no card takes no button"
                map_click(g, *near.place.at[:2])
            assert cash(g) == 95 and c.ride and body(g).keys() == {279, 611} and library() == books
            is_there(g, w.player.position, 2.0)
            clean(g)
    print("every step, and the button of the card: OK")


def told_of(entity):
    entity.ds_lost()
    return entity.ds_data(entity.appear_frame).told[2]


def test_refusals_walking_away_and_closing():
    with on("mode") as g:
        s, w = g.server, g.server.world
        c, (here, near, far) = ready(g, money=4)
        g.play(seconds=3.0)
        room, at = w.room_bits, w.player.position

        def shut():
            assert c.map is None and not s.panels.shown and not marks(g) and body(g).keys() == {279, 611}
        press(g, here)
        g.play(seconds=1.0)
        map_click(g, *near.place.at[:2])
        assert cash(g) == 4 and c.ride is None and w.player.position == at, "not enough money"
        shut()
        s.panels.purse.amounts[CASH] = 50.0
        assert w.room_bits == room, (w.room_bits, room)
        for how in ("key", "walk", "driver"):
            press(g, here)
            g.play(seconds=1.0)
            assert s.panels.shown == ["map"] and marks(g), how
            if how == "key":
                g.play(31, seconds=0.2)                  # Escape
            elif how == "walk":
                assert w.move_player((at[0] + 900, *at[1:]))
                is_there(g, (at[0] + 900, *at[1:]), 0.6)
            else:
                c._hide(here)
            g.play(seconds=0.6)
            shut()
            if how == "walk":
                assert w.move_player(at)
                is_there(g, at, 1.0)
        g.play(seconds=6.0)
        assert not [m for m in w.life.managers if isinstance(m, K.CoachMap)] and cash(g) == 50
        clean(g)
    print("refused, closed, walked away: OK")


def test_it_runs_by_night():
    """READ DR_Stagecoach: no rule for the night."""
    with on("mode") as g:
        c, (here, near, _far) = ready(g, money=50)
        daynight.move_to(g.server, 23.5)
        press(g, here)
        g.play(seconds=1.0)
        map_click(g, *near.place.at[:2])
        assert cash(g) == 45 and c.ride
        clean(g)


def test_opened_again_at_once():
    with on() as g:
        s = g.server
        c, (here, near, _) = ready(g)
        press(g, here)
        g.play(seconds=1.0)
        g.play(31, seconds=0.2)
        press(g, here)
        g.play(seconds=0.6)
        assert s.panels.shown == ["map"] and len([m for m in s.world.life.managers if isinstance(m, K.CoachMap)]) == 1
        texts = the_map(g).hand._texts
        g.play(seconds=1.0)
        assert len(marks(g)) == 2 and set(texts) <= set(producer.ANNOUNCED), "a text is told as long as a mark may need it"
        clean(g)


def test_fallbacks_are_the_page():
    def page(g, what):
        c, (here, near, _) = ready(g)
        what(g, c)
        press(g, here)
        assert c.map is None and W.current(g.server.trade).open and not marks(g), g.faults.lines
        assert W.current(g.server.trade).page.title() == "Stagecoach"
    with on("wrong") as g:
        page(g, lambda g, c: None)
    with on(ALTA_WINDOWS="character") as g:
        page(g, lambda g, c: None)
    with on("mode") as g:                                # the page needs little; the first mark asks for 2000 bits
        real, K.CoachMap._mark = K.CoachMap._mark, lambda self, to: False
        try:
            before = []
            page(g, lambda g, c: before.append(g.server.world.room_bits))
            assert g.server.world.room_bits <= before[0] and not [m for m in g.server.world.life.managers if isinstance(m, K.CoachMap)]
        finally:
            K.CoachMap._mark = real
    with on("call") as g:
        real, K._fits = K._fits, lambda step: False
        try:
            page(g, lambda g, c: None)
        finally:
            K._fits = real
    print("something missing: the page: OK")


def test_every_stop_and_the_room():
    """All 36 others are found: every one gets its mark, in some seconds, and the message still has its room."""
    with on("fare") as g:
        s, w = g.server, g.server.world
        c, (here, *_) = ready(g)
        w.outposts.found["outpost"][:] = list(c.drivers)
        g.play(seconds=6.0)
        before = w.used_bits(wild=False)
        press(g, here)
        g.play(seconds=0.5)
        busy = w.used_bits(wild=False)
        g.play(seconds=9.0)
        assert len(marks(g)) == 36 == len({e.position for e in marks(g).values()}), (len(marks(g)), g.faults.lines)
        assert len(K._texts) <= 100
        print(f"   used bits: at rest {before}, while the marks come {busy}, open {w.used_bits(wild=False)}; free {w.room_bits}")
        clean(g)


def test_left_while_it_is_open():
    from tests.test_rejoin import Clock
    from tests.test_world_start import KEPT, One
    for name, more in (("coach_map_new", {}), ("coach_map_kept", KEPT)):
        with Clock() as clock:
            v = One(name, clock, **{**PLAIN, "ALTA_COACH_MAP": "fare", "ALTA_SAVE_WORLD": "1", **more})
            v.join(seconds=3.0)
            for again in range(2):
                c = v.world.coaches
                drivers = list(c.drivers.values())
                here, near = drivers[0], drivers[1]
                v.world.outposts.found["outpost"][:] = [here.place.key, near.place.key]
                daynight.move_to(v.s, 10.0)
                assert v.world.move_player(here.arrive)
                v.play(here.arrive, seconds=2.0)
                v.s.panels.purse.amounts[CASH] = 100.0
                assert here.number is not None and K.show(c, here) and c.map.shown
                v.play(here.arrive, seconds=1.0)
                old = c.map
                if again:
                    c.map.since = -1.0
                    old.click(*near.place.at[:2])
                    assert v.s.panels.purse.amounts[CASH] == 95 and c.dump()["ride"], "paid, and left on the way"
                v.leave()
                v.join(place=False, seconds=3.0)
                c = v.world.coaches
                assert c.map is None and not v.s.panels.shown, name
                assert not [n for n in v.world.producer.entities if n in K.IDS] and not [n for n in producer.ANNOUNCED if 26900 <= n <= 26999]
                assert not [m for m in v.world.life.managers if isinstance(m, K.CoachMap)] and not old.shown
                assert v.s.world_errors == 0
            v.leave()
    print("left while it is open, and joined again: OK")


VISIT = r'''
import hashlib, random, sys
sys.path.insert(0, ".")
count = [0]
class Dice(random.Random):
    def __init__(self, x=None):
        if x is None:
            count[0] += 1
            x = 7919 * count[0]
        super().__init__(x)
random.seed(20261225)
random.Random = random.SystemRandom = Dice
from tests.test_everything import switches
from tests.test_trade_play import Started
from tests.test_stagecoach import ready, press
from ds.world import shop_window as W
more, driver = %r
with Started(**{**switches(), "ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0", "ALTA_BANDITS": "0", **more}) as g:
    c, (here, near, far) = ready(g)
    g.play(seconds=2.0)
    if driver:
        press(g, here)
        assert W.current(g.server.trade).open
        g.play(seconds=1.0)
        assert W.current(g.server.trade).click(3, W._parts["rows"][0], W.R_ROW, W.RIGHT_CLICK)
        g.play(seconds=2.0)
    g.say("/window map", 2.0)
    g.say("/window", 1.0)
    sent = [b["payload"] for b in g.game.bunches() if b["channel"] == 3]
    print("SENT", len(sent), hashlib.sha256(b"".join(sent)).hexdigest())
'''


def visit(folder, driver=True, **more):
    out = subprocess.run([sys.executable, "-B", "-c", VISIT % ((more, driver),)], capture_output=True, text=True, cwd=folder,
                         env={**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_") or k == "ALTA_WORLD_PACKETS"},
                              "PYTHONHASHSEED": "0", "PYTHONPATH": ".", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"})
    line = next((row for row in out.stdout.splitlines() if row.startswith("SENT")), None)
    assert line is not None, (out.stdout[-600:], out.stderr[-1500:])
    return line


def test_off_is_the_server_of_before():
    """A ride through the page and a look at the map, in programs of their own: the same bytes. On, but not at a driver: too."""
    off = visit(HERE)
    assert int(off.split()[1]) > 100
    if os.path.isfile(os.path.join(BASE, "ds", "world", "stagecoach.py")) and not os.path.exists(os.path.join(BASE, "ds", "world", "coach_map.py")):
        assert visit(BASE) == off, "the server from before sends other bytes"
        print("   compared with the copy the swarm started from")
    else:
        print("   NOT compared with the server from before: no copy of it is here")
    rest = visit(HERE, driver=False)
    assert visit(HERE, driver=False, ALTA_COACH_MAP="fare") == rest, "nothing new goes out before F at a driver"


if __name__ == "__main__":
    from tests.support import run
    run(globals(), sort=False, end="all passed")
