"""Wagon Train Defense (ds/world/wagon_train.py) in the whole server, with the switches of run_everything.bat.
Standalone: python tests/test_wagon_train.py"""
import math
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import hud_status, inventory, loot, outpost_defence as D, producer, wagon_train as T, world_events as W  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_outpost_defence import go, hold, men_left  # noqa: E402
from tests.test_trade_play import Started, in_the_world  # noqa: E402

PLAIN = -300_000.0, -130_800.0


def started(**more):
    return Started(**{**switches(), "ALTA_SAVE": "0", "ALTA_OUTPOST_DEFENCE": "0", "ALTA_EVENTS": "wagon", "ALTA_EVENT_LOOKS": "", **more})


def faults(g):
    return [line for line in g.faults.lines if "[PARTY] no frame" not in line and "its helpers did not reach" not in line]


def event_of(g):
    return next(e for e in W.of(g.server.world).events if e.word == "wagon")


def attack(g):
    from ds.world.terrain import land
    go(g, (*PLAIN, land()(*PLAIN)), 4.0)
    began = time.perf_counter()
    said = g.say("/event wagon", 0.5)
    print(f"  a place was found in {1000 * (time.perf_counter() - began):.0f} ms with half a second of play")
    event = event_of(g)
    assert "attacked in 15 seconds" in said and event.phase == "soon", (said, g.faults.lines)
    go(g, event.middle, 5.0)
    g.play(seconds=12.0)
    assert event.phase == "on", event.says()
    return event


def test_the_words_and_the_reward():
    for text in T.WagonTrain.words.values():
        assert hud_status.plain(text) == text and len(text) <= 60, (text, len(text))
    assert set(T.WagonTrain.words) == set(D.OutpostDefence.words)
    rng, known = random.Random(5), set(inventory.ITEMS)
    for tier in (1, 2, 3, 4):
        for _ in range(150):
            items = loot.roll(T.TABLE, rng, tier)
            assert items.pop(D.CASH, 0) >= 50 and set(items) <= known, (tier, set(items) - known)


def test_it_is_held():
    with started() as g:
        s, w = g.server, g.server.world
        spare, land = w.life.interest.spare_bits, s.combat.bandits.land
        event = attack(g)
        g.play(seconds=1.0)
        assert 4 <= len(event.boxes) <= 8 and event.word in event.hub.marks.shown, (event.boxes, g.faults.lines)
        one = event.boxes[0]
        s.loot.open(one)
        assert s.loot.boxes[one].holds is None and s.loot.boxes[one].locked() == "hold the wagon train first"
        event.left = 100.0                               # all five minutes of it: tests/test_outpost_defence.py, the same code
        numbers, seen, most = [], {}, 0
        for _ in range(6):
            hold(g, event, 20.0, kill_after=4.0, seen=seen)
            most = max(most, w.used_bits())
            if event.phase != "on":
                break
        print(f"  {event.waves} waves, {event.came} men, most bits {most} of {w.thing_room}")
        assert event.phase == "won" and event.waves >= 2, (event.says(), event.waves, faults(g))
        came = [n for n, way in seen.items() if way[-1][0] <= D.CIRCLE + 500]
        assert len(came) >= 0.5 * event.came, (len(came), event.came)
        assert event.owed and s.combat.bandits.land is land
        letters = len(s.mail.letters)
        g.play(seconds=10.0)
        numbers = list(seen)
        assert not event.phase and not men_left(g, numbers) and event.boxes, "the men are gone, the chests are there"
        w.health.current = 100.0
        box = s.loot.boxes[one]
        s.loot.open(one)
        assert box.holds is not None, "now it opens"
        g.play(seconds=60.0)
        letter = s.mail.letters[-1]
        assert len(s.mail.letters) == letters + 1 and letter.subject == "Caravan defense rewards" and event.owed is None
        left = list(event.boxes)
        go(g, (event_far(w), PLAIN[1], 0.0), 2.0)
        assert not event.boxes and not any(n in w.things for n in left) and w.life.interest.spare_bits == spare
        assert not faults(g), faults(g)


def event_far(w):
    return w.player.position[0] - 90_000.0


def test_it_is_overrun():
    with started() as g:
        w, event = g.server.world, attack(g)
        spare_of = w.life.interest.spare_bits
        boxes = list(event.boxes)
        event.alone = D.ALONE
        go(g, (event.middle[0] + 12_000.0, event.middle[1], event.middle[2]), 1.0)
        assert not event.phase and event.owed is None and not event.boxes and not any(n in w.things for n in boxes), event.says()
        assert w.life.interest.spare_bits < spare_of and not event.lost and not faults(g), faults(g)
        assert "minutes of play" in g.say("/event")


def test_its_wagons_and_their_numbers():
    with started(ALTA_EVENT_LOOKS="wagon") as g:
        event = attack(g)
        g.play(seconds=1.0)
        assert 1 <= len(event.wagons) <= 4 and not faults(g), faults(g)
        assert {n for n in range(T.MESH_FIRST, T.MESH_FIRST + 10) if n in producer.ANNOUNCED} <= {22940, 22941, 22942}
        wagons = list(event.wagons)
        event.stop()
        assert not any(n in g.server.world.things for n in wagons)


def test_a_save_and_a_leave():
    with started(ALTA_WORLD_START="1") as g:
        s, w = g.server, g.server.world
        event = attack(g)
        numbers = [m.number for m in event.men]
        event.owed = {"left": 30.0, "reward": {"items": [["timber_base", 3]]}, "name": T.NAME}
        assert "soon" not in event.dump() and event.dump()["wait"] == 1_800.0
        s.end_join()
        for _ in range(8):
            w.step(0.25)
        g.game = in_the_world(s, g.clock)
        event = event_of(g)
        assert not event.phase and not men_left(g, numbers) and not event.boxes and event.owed
        go(g, w.player.position, 4.0)
        place = event._choose(*PLAIN)
        assert place is not None and math.dist(place.at[:2], PLAIN) >= T.FAR_OFF
        event._announce(place, 500.0)
        saved = event.hub.dump()
        event.stop()
        event.owed = None
        event.hub.load(saved)
        assert event.phase == "soon" and event.place.at == place.at and 490 < event.left <= 500 and event.owed["left"] <= 30, event.says()
        event.stop()
        event.hub.load({"wagon": {"soon": ["nonsense"]}})
        assert not event.phase and not faults(g)[1:], faults(g)


def test_not_the_same_twice():
    with started(ALTA_OUTPOST_DEFENCE="1") as g:
        go(g, g.server.world.player.position, 4.0)
        event = event_of(g)
        other = next(e for e in event.hub.events if e.word == "defence")
        event._last, event.wait, other.wait = "wagon", 5.0, 100.0
        g.play(seconds=1.0)
        assert event.wait > 150.0 and other.wait < 101.0
        other.wait = 300.0                               # it found no outpost: it had its turn
        g.play(seconds=0.5)
        assert event._last == ""
        event._last, event.wait, other.wait = "defence", 100.0, 5.0
        g.play(seconds=1.0)
        assert other.wait > 150.0
        from ds.world.terrain import land
        go(g, (*PLAIN, land()(*PLAIN)), 1.0)
        said = g.say("/event wagon")
        assert "attacked in" in said and "there is one already" in (more := g.say("/event defence")), (said, more, event.says())


if __name__ == "__main__":
    want = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not want or name in want):
            test()
            print("ok", name, flush=True)
