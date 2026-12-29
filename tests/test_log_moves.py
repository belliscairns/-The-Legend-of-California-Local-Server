"""A dropped log falls and lies along the slope, a chopped one breaks into pieces (ds/world/log_moves.py). Whole server, offline."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import log_moves as L, producer, timber as T        # noqa: E402
from tests.test_ancient_trees import axe, chop, go                # noqa: E402
from tests.test_tree_falls import X, Y, started                   # noqa: E402

ON = {L.FALL: "1", L.SPLIT: "1"}


def log_at(g, x=X, y=Y):
    from ds.world.terrain import land
    t, z = g.server.timber, land().at(x, y)
    go(g, (x, y, z), 0.7)
    piece = T.Piece((x + 100.0, y, z), 0.0, ["log", 60.0, []])
    t.logs.append(piece)
    g.play(seconds=1.0)
    return t, piece


def steep(g):
    """A slope of 10 to 25 degrees not far away."""
    from ds.world.terrain import land
    for k in range(400):
        x, y = X + 400.0 * (k % 20), Y + 400.0 * (k // 20)
        if 10 < (land().slope(x, y) or 0) < 25:
            return x, y
    raise AssertionError("no slope")


def ends(g, piece):
    """Both ends of the log as it is drawn."""
    e = g.server.world.things[piece.number]
    p, yaw, _ = e.entity.rotation
    x, y, z = e.place
    a = math.radians(p + 90.0)
    return (x, y, z), (x + 140 * math.cos(a) * math.cos(math.radians(yaw)), y + 140 * math.cos(a) * math.sin(math.radians(yaw)), z + 140 * math.sin(a))


def test_it_falls_and_lies_on_the_slope():
    with started(**ON) as g:
        x, y = steep(g)
        t, piece = log_at(g, x, y)
        t.carry(piece)
        g.play(seconds=0.3)
        high = g.server.world.things[piece.number].place[2]
        t.put(None)
        heights = []
        for _ in range(12):
            g.play(seconds=0.07)
            heights.append(g.server.world.things[piece.number].place[2])
        assert heights[0] > heights[-1] + 50 and heights == sorted(heights, reverse=True) and heights[-1] == heights[-2], (high, heights)
        assert not L.falling(t)
        land = t.g.land
        for ex, ey, ez in ends(g, piece):
            assert -5 < ez - L.ground(t, ex, ey) < 2 * L.THICK, (ez, land.at(ex, ey))
        assert g.server.world_errors == 0 and not g.faults.lines, g.faults.lines


def test_it_breaks_into_pieces_that_go():
    before = dict(producer.ANNOUNCED)
    with started(**ON) as g:
        t, piece = log_at(g)
        w = g.server.world
        axe(g, "axe_t1")
        g.server.commands.look(0.0, 0.0)
        t.yaw = 0.0
        for _ in range(12):
            chop(g)
            if piece not in t.logs:
                break
        assert piece not in t.logs and len(t.chunks) == 1 and len(t.chunks[0].rows) == L.CHUNKS
        numbers = [row[0] for row in t.chunks[0].rows]
        assert producer.ANNOUNCED[L.NUMBER] == producer.ds_asset_id(L.CHUNK)
        g.play(seconds=L.FLY + L.LIE + 0.3)
        assert not t.chunks and not set(numbers) & set(w.things)
        assert g.server.world_errors == 0 and not g.faults.lines, g.faults.lines
    producer.ANNOUNCED.clear(), producer.ANNOUNCED.update(before)


def test_off_as_before():
    with started() as g:
        t, piece = log_at(g)
        t.carry(piece)
        t.put(None)
        assert not L.falling(t) and g.server.world.things[piece.number].entity.rotation[0] == -90.0


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
