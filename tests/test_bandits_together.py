"""Features of swarm 13 that touch each other: a posse beside the bandits' own rounds (ALTA_POSSE with ALTA_BANDIT_CAMPS), and the sacks of the
dead when a message is full. The whole server with the settings of run_everything.bat. Standalone: python tests/test_bandits_together.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import posse as P  # noqa: E402
from tests.test_posse import camps, faults, go, made, PLAIN, started  # noqa: E402

CAMPS = {"ALTA_BANDIT_CAMPS": "patrol,bodies"}


def test_nobody_of_a_posse_goes_on_a_round_of_his_own():
    with started(**CAMPS) as g:
        w, bandits = g.server.world, g.server.combat.bandits
        kept = P.SIZES["Medium"]
        P.SIZES["Medium"] = ((6, 6), *kept[1:])
        try:
            e = made(g, "Medium")
        finally:
            P.SIZES["Medium"] = kept
        bandits.sees = lambda *a: False                  # they stay calm
        far = []
        for k in range(50):
            g.play(seconds=1.0)
            strolls = [getattr(bandits.minds[n].thing.entity.stance, "stroll", None) for n in e.camp.men]
            assert not any(getattr(s, "kind", "") == "patrol" for s in strolls), k
            if k > 25:
                at = w.things[e.leads].place
                far.append(sum(math.dist(w.things[n].place[:2], at[:2]) for n in e.camp.men) / (len(e.camp.men) - 1))
        assert not bandits.camp_life.routes and all(isinstance(s, P.March) for s in strolls)
        print(f"  behind their leader: {min(far):.0f} to {max(far):.0f} units on average")
        assert max(far) < 1_600 and not faults(g), (far, faults(g))


def test_who_looks_at_a_dead_man_is_let_go_there():
    with started(**CAMPS) as g:
        e = made(g, "Standard")
        bandits = g.server.combat.bandits
        bandits.sees = lambda *a: False
        g.play(seconds=2.0)
        mind = bandits.minds[next(n for n in e.camp.men if n != e.leads)]
        life, walk = bandits.camp_life, mind.thing.entity.stance.stroll
        x, y, _ = mind.thing.place
        life._goes(mind, walk, bandits._frame(), "body", life._stands_at(mind, (x, y), (x + 100, y), 6.0, None))
        errand = mind.thing.entity.stance.stroll
        g.play(seconds=3.0)
        assert mind.thing.entity.stance.stroll is errand, "the posse does not call him away in the middle of it"
        g.play(seconds=6.0)
        assert isinstance(mind.thing.entity.stance.stroll, P.March), "and then he goes with them again"


def _sack_when_full(**more):
    """-> (sacks while the message was full, sacks after there was room again)"""
    with started(**more) as g:
        w, c = g.server.world, camps(g)
        go(g, *PLAIN, 1.0)
        c.quiet_until = 0.0
        assert c.beside("camp site", *PLAIN)
        g.play(seconds=1.0)
        combat, thing = g.server.combat, w.things[c.camp.men[0]]
        combat._table_for = lambda t: ("LootTable_NamedNPC_Mini", 1)        # one that always gives something
        before, room = set(g.server.loot.boxes), w.room_bits
        thing.health = 0.0
        combat._die(thing, "front")
        w.room_bits = 0
        g.play(seconds=8.0)
        full = len(set(g.server.loot.boxes) - before)
        w.room_bits = room
        g.play(seconds=4.0)
        return full, len(set(g.server.loot.boxes) - before)


def test_a_full_message_costs_nobody_his_loot():
    assert _sack_when_full() == (0, 1)
    assert _sack_when_full(ALTA_POSSE="0") == (0, 0), "without the switches as before"


if __name__ == "__main__":
    want = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not want or name in want):
            test()
            print("ok", name, flush=True)
