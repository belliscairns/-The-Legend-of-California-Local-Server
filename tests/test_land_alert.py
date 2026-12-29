"""The warning on entering harder land and the mark that leads back (ds/world/land_alert.py, ALTA_LAND_ALERT), in the whole server with
a stand-in for the game. Standalone: `python tests/test_land_alert.py [part of a name]`."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import land_alert as L, map_places as M, outposts, producer, progression, red_message, waymarks as W  # noqa: E402
from tests.test_map_places import values  # noqa: E402
from tests.test_waymarks import on  # noqa: E402


class Said:
    """What red_message.say was asked for; the real one still runs."""

    def __enter__(self):
        self.real, self.lines = red_message.say, []

        def say(text, seconds=3.0):
            self.lines.append(text)
            return self.real(text, seconds)
        red_message.say = say
        return self.lines

    def __exit__(self, *_):
        red_message.say = self.real


def start(**more):
    progression._kept.clear()
    progression._last = None
    return on(ALTA_TUTORIAL="1", **more)


def land(world, danger):
    """The middle of an area of this danger."""
    areas = outposts.of(world).areas
    return next(tuple(areas.areas[a]["middle"][:2]) for a, t in sorted(areas.tiers.items())
                if t == danger and areas.at(*areas.areas[a]["middle"][:2]) == a)


def stay(me, clock, place, seconds=2.0):
    for n in range(int(seconds * 4)):
        me.step(clock + n / 4, *place)
    return clock + seconds


def test_the_line():
    with Said() as lines, start(ALTA_LAND_ALERT="line") as g:
        g.play(seconds=2.0)
        me, world = L._now, g.server.world
        lines.clear()
        assert me.own_tier() == 1 and me.back is None
        easy, hard, harder = (land(world, d) for d in (1, 3, 4))
        clock = stay(me, 1000.0, easy)
        assert lines == []
        me.step(clock, *hard), me.step(clock + 0.5, *easy)                       # over the border for a moment
        assert stay(me, clock + 1, easy) and lines == []
        clock = stay(me, clock + 5, hard)
        assert lines == ["Dangerous land: danger 3 of 4. You are tier 1."]
        clock = stay(me, clock, harder)                                          # READ: it was above the tier already
        clock = stay(me, stay(me, clock, easy), hard)                            # READ: not twice in 60 s
        assert len(lines) == 1
        clock = stay(me, stay(me, clock + 60, easy), hard)
        assert len(lines) == 2
        g.server.tutorial.reached = 3                                            # the player has grown: this land is his
        clock = stay(me, stay(me, clock + 60, easy), hard)
        assert len(lines) == 2
        stay(me, stay(me, clock + 60, easy), harder)
        assert lines[-1] == "Dangerous land: danger 4 of 4. You are tier 3."
        assert not g.faults.lines and not g.server.world_errors, g.faults.lines


def test_the_way_back():
    with start(ALTA_LAND_ALERT="way") as g:
        g.play(seconds=3.0)
        me, world, tutorial = L._now, g.server.world, g.server.tutorial
        assert "safety" not in W._now.hand.marks
        hard = land(world, 4)
        tutorial.away, tutorial.back = True, tutorial.way_back(*hard)
        me._way(*hard)
        first = me.back
        assert me.danger(*first) <= tutorial.reached < 4
        me.step = lambda *a: None                                                # the stand-in's body stays on the beach
        tutorial.walked = lambda *a: None
        W._now.step_ = "all"
        for _ in range(8):
            g.play(seconds=1.0)
        number, what, _ = W._now.hand.marks["safety"]
        assert math.dist(world.producer.entities[number].position[:2], first) < 1
        said = values(world.producer.entities[number], M.OUTPOST)
        assert said[2].netid == 19801 and what[1][23990] == "Head Back to Safety"
        assert number in W._now.named                                            # on the compass, however far
        del me.step
        # another place a little nearer: the mark stands still; much nearer: it goes there
        tutorial.back = (first[0] + 100.0, first[1])
        me._way(first[0] + 5_000, first[1])
        assert me.back == first
        tutorial.back = (first[0] + 40_000.0, first[1])
        me._way(first[0] + 40_000, first[1])
        assert me.back == (first[0] + 40_000.0, first[1])
        tutorial.away = False
        me._way(*first)
        assert me.back is None and L.mark(W._now) == {}
        tutorial.away, tutorial.on = True, False                                 # /tip off
        me._way(*first)
        assert me.back is None
        g.play(seconds=8.0)
        assert "safety" not in W._now.hand.marks and 23990 not in producer.ANNOUNCED
        assert not g.faults.lines and not g.server.world_errors, g.faults.lines


def test_off_is_nothing():
    with start() as g:
        g.play(seconds=1.0)
        assert L._now is None and L.mark(W._now) == {} and 23990 not in producer.ANNOUNCED
        assert not any(type(m).__name__ == "LandAlert" for m in g.server.world.life.managers)


if __name__ == "__main__":
    from tests.support import run
    run(globals())
