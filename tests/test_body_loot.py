"""Looting the dead body itself (ds/world/body_loot.py, ALTA_BODY_LOOT), in the whole server with the switches of run_everything.bat."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import body_loot as B, carcass_stays as R, combat, prompts     # noqa: E402
from tests.test_everything import switches                                    # noqa: E402
from tests.test_trade_play import F as INTERACT, Started                                     # noqa: E402


def started(on="1", **more):
    return Started(**{**switches(), "ALTA_SAVE": "0", "ALTA_ZONE_ANIMALS": "0", "ALTA_BANDIT_CAMPS": "0", "ALTA_LOOT_WINDOW": "0",
                      "ALTA_LOOT_PANEL": "0", B.SWITCH: on, **more})


def dead(g, holds):
    """A bandit in front of the player who dies, and what he has on him."""
    g.play(seconds=1.0)
    s = g.server
    s.combat._table_for = lambda thing: (None, 1)
    number = int(re.search(r"number (\d+)", g.say("/spawn bandit_pistol", 0.5))[1])
    man = s.world.things[number]
    s.combat._die(man, "front")
    g.play(seconds=0.2)
    s.combat._put_loot(man, dict(holds), {}, tuple(man.place))
    return man


def sacks(g):
    return [n for n, box in g.server.loot.boxes.items() if not getattr(box, "of_body", False) and box.name.startswith("What he had")]


def test_f_at_the_body_and_it_is_gone():
    with started() as g:
        s, shown = g.server, []
        real = prompts.show
        prompts.show = lambda world, number, kind, *a, **k: shown.append((number, kind)) or real(world, number, kind, *a, **k)
        try:
            man = dead(g, {"stone": 3.0, "bone": 2.0})
        finally:
            prompts.show = real
        assert (man.number, "body") in shown and not sacks(g) and man.number in s.world.things
        x, y, z = man.place
        s.world.player_moved((x - 100.0, y, z))
        g.play(seconds=0.3)
        bag = dict(g.bag()) if callable(g.bag) else {}
        g.play(INTERACT)
        g.play(seconds=3.0)
        now = g.bag()
        assert now.get("stone", 0) == bag.get("stone", 0) + 3 and now.get("bone", 0) == bag.get("bone", 0) + 2
        assert man.number not in s.world.things and man.number not in s.loot.boxes and not sacks(g), "the body goes, no sack"
        g.play(seconds=combat.BODY_STAYS + 5)
        assert not g.faults.lines, g.faults.lines


def test_it_lies_on_until_one_goes_away():
    with started() as g:
        s = g.server
        man = dead(g, {"stone": 3.0})
        empty = dead(g, {})
        s.loot.boxes[empty.number].holds.clear()
        s.world.at(s.world.clock + 1, lambda: None)
        g.play(seconds=combat.BODY_STAYS + 5)
        assert man.number in s.world.things and empty.number not in s.world.things
        assert g.server.loot.boxes[man.number].holds
        s.world.player_moved((man.place[0] + R.NEAR + 500.0, *man.place[1:]))
        real, R.ALONE = R.ALONE, 8.0                                 # five minutes of the game
        try:
            g.play(seconds=R.LOOK * 2)
            assert man.number in s.world.things
            g.play(seconds=8.0 + R.LOOK * 2)
        finally:
            R.ALONE = real
        assert man.number not in s.world.things and man.number not in s.loot.boxes


def test_at_most_so_many():
    with started() as g:
        s, men = g.server, []
        for _ in range(B.MOST + 2):
            men.append(dead(g, {"stone": 1.0}))
        assert [m.number in s.world.things for m in men] == [False, False] + [True] * B.MOST


def test_off_a_sack_as_before():
    with started("0") as g:
        man = dead(g, {"stone": 3.0})
        assert sacks(g) and man.number not in g.server.loot.boxes


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
