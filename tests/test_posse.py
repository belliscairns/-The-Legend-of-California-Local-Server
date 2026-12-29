"""The Wandering Posse and its leader (ds/world/posse.py) in the whole server, with the switches of run_everything.bat.
Standalone: python tests/test_posse.py"""
import math
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import encounters as E, leader_names, posse as P, red_message, world_events as W  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

PLAIN = -300_000.0, -130_800.0


def started(**more):
    return Started(**{**switches(), "ALTA_SAVE": "0", "ALTA_OUTPOST_DEFENCE": "0", "ALTA_POSSE": "1", "ALTA_ZONE_ANIMALS": "0", **more})


def go(g, x, y, seconds=0.5):
    from ds.world.terrain import land
    g.server.world.player_moved((x, y, (land().at(x, y) or 0.0)))
    g.play(seconds=seconds)


def camps(g):
    return next(m for m in g.server.world.life.managers if isinstance(m, E.Camps))


def faults(g):
    return [line for line in g.faults.lines if "[PARTY] no frame" not in line]


def event_of(g):
    return next(e for e in W.of(g.server.world).events if e.word == "posse")


def made(g, size="Standard", tier=2):
    """One of this size, about 60 m from the player, who is far enough not to be seen."""
    c, e = camps(g), event_of(g)
    go(g, *PLAIN, 1.0)
    c.next_try = c.quiet_until = 1e9
    for far in range(9_000, 13_000, 500):
        for n in range(12):
            p = PLAIN[0] + far * math.cos(n), PLAIN[1] + far * math.sin(n)
            if not c._why_not(*p) and e._build(c, p, tier, size):
                return e
    raise AssertionError("no ground")


def test_the_dice_and_the_sizes():
    with started() as g:
        e = event_of(g)
        assert set(e.rows(1, False)) == {"Mini"} and set(e.rows(2, True)) == {"Standard", "Medium"} and "Large" in e.rows(3, False)
        assert e.rows(2, True)["Medium"] == 1.5

        class C:
            rng = random.Random(4)
        e._build, n = lambda *a: True, 0
        for _ in range(4000):
            n += e.takes(C, 0.0, 0.0, 1, 5)
        assert abs(n / 4000 - 2 / 7) < 0.03, n


def test_a_camp_gives_its_turn():
    with started() as g:
        c, e = camps(g), event_of(g)
        go(g, *PLAIN, 1.0)
        assert c.posse is e
        c.rng.random = lambda: 0.0                       # the dice say posse
        for k in range(30):
            c._make(100.0, *PLAIN, float(k * 12))
            if c.camp:
                break
        assert e.camp is not None and c.camp is e.camp and e.camp in c.stand and e.camp.chest is None
        assert e.says().startswith("Wandering posse: ") and e.leader


def test_they_walk_together():
    with started() as g:
        e = made(g, "Medium")
        w, men = g.server.world, list(e.camp.men)
        assert 6 <= len(men) <= 8
        first = {n: w.things[n].place[:2] for n in men}
        began, looks = time.perf_counter(), 0
        for _ in range(180):
            g.play(seconds=0.5)
            looks += 2
        cost = (time.perf_counter() - began) / looks * 1000 / 4
        moved = [math.dist(first[n], w.things[n].place[:2]) for n in men]
        assert sum(m > 300.0 for m in moved) >= len(men) - 2, moved
        lead = w.things[e.leads].place[:2]
        spread = [math.dist(lead, w.things[n].place[:2]) for n in men]
        print(f"moved {[round(m) for m in moved]}, spread {[round(s) for s in spread]}, {cost:.1f} ms a look of play, "
              f"{sum(w.things[n].bits for n in men)} bits, spare {w.life.interest.spare_bits}")
        assert max(spread) < 4_000 and math.dist(e.origin, lead) < P.RADIUS + 1_000
        assert not faults(g) and not w.world_errors if hasattr(w, "world_errors") else not faults(g)


def test_a_man_on_the_legs_of_a_fight():
    """Run 135852: one of them saw to a coyote, was not alert, and the whole posse was gone before the player's eyes."""
    from ds.world import bandit_moves
    with started() as g:
        e = made(g)
        w, men, fighters = g.server.world, list(e.camp.men), e.bandits
        g.play(seconds=2.0)
        mind = fighters.minds[men[-1]]
        stance = w.things[men[-1]].entity.stance
        legs = stance.stroll = bandit_moves.Legs(bandit_moves.moves_of(mind.gun), w.things[men[-1]].place, mind.yaw, w.producer.frame_index + 1, None)
        mind.alert = False
        e._walk(camps(g), fighters.minds, men, 0.5)
        assert stance.stroll is legs, "he goes on as he was"
        g.play(seconds=3.0)
        assert e.camp is not None and all(n in w.things for n in men) and not faults(g), faults(g)


def test_the_leader():
    with started() as g:
        e = made(g)
        w, c, said = g.server.world, g.server.combat, []
        real, red_message.say = red_message.say, lambda text, seconds=3.0: said.append(text) or real(text, seconds)
        try:
            g.play(seconds=2.0)
            leader, name, boxes = e.named, e.leader, set(c.loot.boxes)
            at = w.things[leader].place
            assert c.strike(leader, 5000.0)
            g.play(seconds=6.0)
        finally:
            red_message.say = real
        assert any(line == f"{name.replace(chr(34), chr(34))} is dead" for line in said), (said, name)
        new = [c.loot.boxes[n] for n in set(c.loot.boxes) - boxes]
        his = [b for b in new if b.name == "What the leader had on him"]
        assert len(his) == 1 and his[0].found and his[0].holds.get("currency_cash_dollars", 0) >= 5 and len(his[0].holds) >= 3, [b.holds for b in new]
        assert e.leads != leader and e.camp is not None
        for n in list(e.camp.men):                       # the others: nobody has a second name or a second sack
            c.strike(n, 5000.0)
        g.play(seconds=6.0)
        assert sum(b.name == his[0].name for b in c.loot.boxes.values()) == 1 and e.camp.over
        go(g, PLAIN[0] - 60_000, PLAIN[1], 2.0)
        assert e.camp is None and w.life.interest.spare_bits > 0 and not faults(g), g.faults.lines


def test_left_behind_and_stopped():
    with started() as g:
        w = g.server.world
        spare = w.life.interest.spare_bits
        e = made(g, "Large", 3)
        men = list(e.camp.men)
        assert len(men) == P.MOST and w.life.interest.spare_bits > spare
        go(g, PLAIN[0] - 60_000, PLAIN[1], 2.0)
        assert e.camp is None and not any(n in w.things for n in men) and w.life.interest.spare_bits == spare
        e = made(g)
        men = list(e.camp.men)
        said = g.say("/event stop", 0.5)
        assert "ended" in said and not any(n in w.things for n in men) and camps(g).camp is None and w.life.interest.spare_bits == spare


def test_the_command_and_a_refusal():
    with started() as g:
        go(g, *PLAIN, 1.0)
        said = g.say("/event posse", 0.5)
        assert "more wander" in said, said
        assert "already" in g.say("/event posse", 0.5)
        assert not faults(g), g.faults.lines


def test_the_names():
    rng = random.Random(1)
    for tier in range(1, 6):
        for _ in range(200):
            name = leader_names.roll(tier, rng)
            assert name and name.isascii() and len(name) < 48 and "{" not in name
    with started() as g:                                 # its numbers are used up: a line without the name, and never another's
        e = made(g)
        for k in range(60):
            e.leader = f"Boss {k}"
            e._say("{} is dead", "The leader of the posse is dead")
        from ds.world import producer
        used = [n for n in range(P.WORDS_FIRST, P.WORDS_LAST + 1) if n in producer.ANNOUNCED]
        assert not faults(g), g.faults.lines
        assert all(n <= P.WORDS_LAST for n in red_message._numbers.values() if n > 22_000), used


def test_off_is_as_before():
    with started(ALTA_POSSE="0") as g:
        go(g, *PLAIN, 1.0)
        assert W.of(g.server.world) is None and camps(g).posse is None


if __name__ == "__main__":
    want = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not want or name in want):
            test()
            print("ok", name)
