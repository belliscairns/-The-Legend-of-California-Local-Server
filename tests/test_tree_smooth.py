"""ALTA_TREE_SMOOTH (ds/world/tree_smooth.py): a felled tree has a new direction in every message, at an even pace, slow first and then
faster and faster; off, it falls as before. Whole server, offline. Standalone: python tests/test_tree_smooth.py [test_name ...]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import timber, tree_smooth as S                       # noqa: E402
from tests.test_clicks import frame_number, message, prod_of         # noqa: E402
from tests.test_tree_falls import beside, made_up, started          # noqa: E402
from tests.test_ancient_trees import FIRE, axe                      # noqa: E402

STEPS = (.032, .034, .025, .031, .051, .028, .030, .031, .032, .016, .016, .031, .032, .051, .026, .038, .007, .026)   # MEASURED: sent.11.jsonl


def falls(**more):
    """[(frame of the message, frame of its entry, pitch)] for every message of one fall, sent as unevenly as to the owner."""
    big, _thin = made_up()
    rows, turns = [], 0
    with started(**more) as g:
        s, t = g.server, g.server.timber
        axe(g, "axe_t1")
        for i in range(4000):
            if not t.falls:
                if i % 45 == 0:
                    s.world.health.heal(500)
                    beside(g, big)
                g.clock.now += 1 / 30
            else:
                g.clock.now += STEPS[turns % len(STEPS)]
            down = (FIRE,) if not t.falls and i % 45 < 10 else ()
            g.game.say(*message(frame_number(s), down, []), channel=3, name="AltaNetwork", index=None, reliable=False)
            s.send_world_heartbeats()
            if t.falls:
                key = next(iter(t.falls))
                e = s.world.things[t.trees[key][1]].entity
                frame, turns = prod_of(s, g.game).frame_index, turns + 1
                if not rows or rows[-1][0] != frame:             # no message goes out within one frame
                    rows.append((frame, e.moved_frame, (e.rotation or (0, 0, 0))[0]))
                if len(rows) > 110:
                    break
        assert len(rows) > 110, "no tree fell"
        assert not [x for x in g.faults.lines if "TIMBER" in x or "error" in x.lower()], g.faults.lines
        height = t.trees[key][0].height
    return rows, height


def way(rows):
    """The part in which it moves, one row for each message."""
    first = next(i for i, r in enumerate(rows) if r[2])
    last = next(i for i, r in enumerate(rows) if r[2] == -88.0)
    return rows[first:last + 1]


def still(rows):
    return sum(a[2] == b[2] and a[0] != b[0] for a, b in zip(rows, rows[1:]))


def test_every_message_has_a_new_direction():
    rows = way(falls(ALTA_TREE_SMOOTH="1")[0])
    assert still(rows) == 0, rows
    speeds = [(b[2] - a[2]) / (b[1] - a[1]) for a, b in zip(rows, rows[1:-1]) if b[1] > a[1]]
    assert all(b <= a + 1e-9 for a, b in zip(speeds, speeds[1:])), "faster and faster by the frames the game is told"
    assert speeds[-1] < 5 * speeds[0], speeds
    print("smooth: %d messages, none without a new direction, steps from %.2f to %.2f degrees a frame: OK" % (len(rows), -speeds[0], -speeds[-1]))


def test_off_it_is_as_before():
    rows = way(falls(ALTA_TREE_SMOOTH="0")[0])
    assert rows == way(falls()[0])
    share = still(rows) / len(rows)
    assert share > 0.25, share                                       # the owner's fault, seen again with the times of his session
    for t in (0.0, 0.1, 0.37, 0.7, 0.99, 1.0):
        assert S.angle(t, -88.0) == -88.0 * t * t
    assert S.wait(.033) == .033 and S.seconds(None, timber.FALL) == timber.FALL
    print("off: %.0f %% of the messages had no new direction, as in the owner's session: OK" % (100 * share))


def test_the_course():
    os.environ["ALTA_TREE_SMOOTH"] = "1"
    try:
        way_ = [S.share(i / 50) for i in range(51)]
        assert way_[0] == 0 and way_[-1] == 1 and all(b > a for a, b in zip(way_, way_[1:]))
        import math                                                  # the same rod by its energy, not step by step: speed^2 = PUSH^2 + 2 (1 - cos)
        parts, times = 20000, [0.0]
        for k in range(parts):
            times.append(times[-1] + 1 / math.sqrt(S.PUSH ** 2 + 2 * (1 - math.cos((k + .5) / parts * math.pi / 2))))
        for k in range(0, parts + 1, 500):
            assert abs(S.share(times[k] / times[-1]) - k / parts) < 0.001, (k / parts, S.share(times[k] / times[-1]))
        steps = [b - a for a, b in zip(way_, way_[1:])]
        assert all(b > a for a, b in zip(steps, steps[1:])) and way_[10] < 0.1 and way_[25] < 0.3, (way_[10], way_[25])
        class Tree: height = 800.0
        assert S.seconds(Tree, 1.8) == 1.8
        Tree.height = 2000.0
        assert 1.8 < S.seconds(Tree, 1.8) < S.LONGEST
        Tree.height = 9000.0
        assert S.seconds(Tree, 1.8) == S.LONGEST < 3.0               # timber.scan and ancient_trees.py begin a lying one 3 s back
    finally:
        del os.environ["ALTA_TREE_SMOOTH"]
    print("the course of a rod that tips over: slow, then faster and faster: OK")


if __name__ == "__main__":
    from tests.support import run
    run(globals())
