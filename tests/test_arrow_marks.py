"""Arrows and thrown weapons on the compass (ALTA_ARROW_MARKS). Standalone: python tests/test_arrow_marks.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import arrow_marks as M, arrows_back, throwing, waymarks as W  # noqa: E402
from tests import support  # noqa: E402
from tests.test_waymarks import clean, listed, on  # noqa: E402


def lay(s, far, kind="arrows_tier2"):
    x, y, z = s.world.player.position
    one = arrows_back.Arrow(kind, (x + far, y, z), None, s.world.clock)
    s.combat.arrows_back.out.append(one)
    return one


def test_near_arrows_are_marked():
    with on(ALTA_MAP_MARKS="0", ALTA_ARROW_MARKS="1", ALTA_ARROWS_BACK="1", ALTA_THROW="1") as g:
        s, marks = g.server, W._now
        g.play(seconds=1.0)
        arrows = [lay(s, 1000.0 + 500 * n) for n in range(4)]
        far = lay(s, 9000.0)
        g.play(seconds=6.0)
        assert len(marks.hand.marks) == M.MOST and M.NAME + str(id(far)) not in marks.hand.marks
        numbers = {mark[0] for mark in marks.hand.marks.values()}
        assert numbers <= set(listed(g)), (numbers, listed(g))
        assert {mark[1][2] for mark in marks.hand.marks.values()} == {32221}
        s.combat.arrows_back.out.remove(arrows[0])
        g.play(seconds=4.0)
        assert M.NAME + str(id(arrows[0])) not in marks.hand.marks and M.NAME + str(id(arrows[3])) in marks.hand.marks
        s.combat.arrows_back.out.clear()
        x, y, z = s.world.player.position
        s.throwing.lying.append(throwing.Lying("weapon_tomahawk_t1", (x + 600.0, y, z), None, s.world.clock, s.world.clock + 500))
        g.play(seconds=4.0)
        assert [mark[1][2] for mark in marks.hand.marks.values()] == [32222]
        s.throwing.lying.clear()
        g.play(seconds=3.0)
        assert not marks.hand.marks and not set(listed(g)) & numbers
        clean(g)


def test_off_is_nothing():
    with on(ALTA_ARROWS_BACK="1") as g:
        lay(g.server, 500.0)
        g.play(seconds=3.0)
        assert not any(name.startswith(M.NAME) for name in W._now.hand.marks) and M.marks(W._now) == {}


def test_the_picture_is_a_word_of_its_own():
    with support.env(ALTA_ARROW_MARKS="picture"):
        assert M.on() and M.picture()
    with support.env(ALTA_ARROW_MARKS="1"):
        assert M.on() and not M.picture()


if __name__ == "__main__":
    support.run(globals())
