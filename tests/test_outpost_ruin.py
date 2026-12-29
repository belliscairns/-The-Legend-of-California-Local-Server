"""A lost outpost lies in ruins (ds/world/outpost_ruin.py, ALTA_OUTPOST_RUIN), in the whole server. Offline.
`python tests/test_outpost_ruin.py [part of a name]`"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import outpost_defence as D, outpost_ruin as R, producer as P  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_outpost_defence import event_of, faults, go, started  # noqa: E402


def lose(g):
    event = event_of(g)
    place = min((p for p in event._outposts().outposts() if event._can_be(p)), key=lambda p: p.key)
    event.lost[place.key] = D.SHUT
    return event, place


def helpers(g):
    prod = g.server.world.producer
    return [n for n in R.NUMBERS if n in prod.entities and not prod.entities[n].leaving]


def test_it_lies_in_ruins_until_it_is_back():
    with started(ALTA_OUTPOST_RUIN="1,smoke,fire") as g:
        event, place = lose(g)
        middle, w = event.middle_of(place), g.server.world
        for _ in range(12):
            go(g, middle, 1.0)
        me = R._now
        ground = D.Ground(event.bandits.land, place)
        lie = [w.things[n].place for n in me.lie]
        assert len(lie) == R.PIECES and len(helpers(g)) == 4, (len(lie), helpers(g), faults(g))
        for x, y, z in lie:
            assert ground.usable(x, y) and abs(z - ground(x, y)) < 1.0 and math.dist((x, y), middle[:2]) <= R.ROUND[1]
        assert R.FIRST in P.ANNOUNCED and R.hides_flag(place.key)
        assert R.spots(place, middle, ground) == R.spots(place, middle, ground), "the same every time"
        old = list(me.lie)
        again = R.joined(g.server)                       # a rejoin into the kept world: nothing is doubled
        assert not any(n in w.things for n in old)
        for _ in range(8):
            go(g, middle, 1.0)
        assert len(again.lie) == R.PIECES
        event.lost.clear()                               # an hour later
        go(g, middle, 2.0)
        assert not again.lie and not helpers(g) and R.FIRST not in P.ANNOUNCED and not R.hides_flag(place.key)
        assert not faults(g), faults(g)


def test_one_is_only_the_seen_form():
    with started(ALTA_OUTPOST_RUIN="1") as g:
        event, place = lose(g)
        for _ in range(8):
            go(g, event.middle_of(place), 1.0)
        assert len(R._now.lie) == R.PIECES and not helpers(g) and R.FIRST not in P.ANNOUNCED
        go(g, (place.at[0] + 30_000, place.at[1], place.at[2]), 2.0)
        assert not R._now.lie


def test_off_is_nothing():
    with started() as g:
        event, place = lose(g)
        go(g, event.middle_of(place), 3.0)
        assert R._now is None and not helpers(g) and not R.hides_flag(place.key)


if __name__ == "__main__":
    run(globals())
