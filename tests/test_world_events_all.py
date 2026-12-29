"""All the world's events at once (ds/world/world_events.py): room in a message, time of a step, and a join in the middle.
Standalone: python tests/test_world_events_all.py"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import world_events as W  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_outpost_defence import go  # noqa: E402
from tests.test_trade_play import Started, in_the_world  # noqa: E402

ALL = {"ALTA_POSSE": "1", "ALTA_EVENTS": "1", "ALTA_INVASION": "1", "ALTA_FINDS": "1"}
PLAIN = -300_000.0, -130_800.0


def test_all_at_once():
    from ds.world.terrain import land
    with Started(**{**switches(), "ALTA_SAVE": "0", "ALTA_WORLD_START": "1", **ALL}) as g:
        w = g.server.world
        w.health.damage = lambda *a, **k: None
        go(g, (*PLAIN, land()(*PLAIN)), 4.0)
        hub = W.of(w)
        assert [e.word for e in hub.events] == ["defence", "wagon", "posse", "strongbox", "caches", "invasion"], [e.word for e in hub.events]
        for word in ("posse", "strongbox", "caches", "invasion", "wagon"):
            said = g.say("/event " + word, 0.3)
            assert not said.startswith("Not done"), said
        assert "one already" in g.say("/event defence")
        event = next(e for e in hub.events if e.word == "wagon")
        spent, worst, most, step = [0.0], [0.0], 0, hub.step

        def timed(*args):
            t = time.process_time()
            step(*args)
            t = time.process_time() - t
            spent[0], worst[0] = spent[0] + t, max(worst[0], t)
        hub.step = timed
        go(g, event.middle, 1.0)
        for _ in range(60):
            g.play(seconds=0.5)
            most = max(most, w.used_bits())
        del hub.step
        print(f"  30 s with all of them: most bits {most} of {w.thing_room}, the events {1000 * spent[0] / 30:.1f} ms of a second, "
              f"the longest step {1000 * worst[0]:.0f} ms, marks {sorted(hub.marks.shown)} {hub.marks.fault}")
        assert most < w.thing_room and not hub.marks.fault and {"strongbox", "caches", "invasion", "wagon"} <= set(hub.marks.shown)
        g.server.end_join()
        for _ in range(8):
            w.step(0.25)
        g.game = in_the_world(g.server, g.clock)
        g.play(seconds=5.0)
        assert not event.phase and all(e.phase for e in hub.events if e.word in ("strongbox", "caches", "invasion")), g.say("/event")
        assert set(hub.dump()) == {e.word for e in hub.events}
        g.say("/event stop", 1.0)
        assert not any(e.phase for e in hub.events) and not hub.marks.wanted
        bad = [line for line in g.faults.lines if "[PARTY] no frame" not in line and "its helpers did not reach" not in line]
        assert not bad and not getattr(g.server, "world_errors", None), (bad, g.server.world_errors)


def test_off_touches_nothing():
    """No manager, no hook in use, no number announced: the messages are those of before (the whole stream was compared with the server
    before this work, see 4-world-events.md of swarm 13)."""
    from ds.world import camp_chests, encounters, outlanders, producer, wild_finds
    for word in ("", "0"):
        off = {name: word for name in (*ALL, "ALTA_EVENT_LOOKS", "ALTA_OUTPOST_DEFENCE")}
        with Started(**{**switches(), "ALTA_SAVE": "0", **off}) as g:
            w = g.server.world
            go(g, w.player.position, 5.0)
            assert W.of(w) is None and not hasattr(w, "elites") and "needs" not in vars(w.town_chests)
            assert next(m for m in w.life.managers if isinstance(m, encounters.Camps)).posse is None
            assert not any(outlanders.tier(p) == 5 or "invaded" in vars(p) for p in w.outposts.places)
            rows = camp_chests.layouts()["overturned wagon"]
            assert wild_finds.more("overturned wagon", rows) is rows and not wild_finds.kinds()
            assert not any(22_900 <= n <= 22_999 for n in producer.ANNOUNCED)


if __name__ == "__main__":
    want = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not want or name in want):
            test()
            print("ok", name, flush=True)
