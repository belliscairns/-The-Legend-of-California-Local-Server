"""What the checker of swarm 13 found in the player's body and the HUD's lines (25 December 2026). No game, no port.
Standalone: PYTHONPATH=. python tests/test_body_checked.py [part of a name]"""
import logging
import os
import re
from pathlib import Path

from tests.test_player_body import BAT, F, Z, started

from ds.world import producer, red_message

ROOT = Path(__file__).resolve().parents[1]


def new_switches():
    return dict(re.findall(r'^set "(ALTA_\w+)=(.*?)"', (ROOT / "switches/swarm13_switches.bat").read_text(encoding="utf-8"), re.M))


def test_nobody_drowns_where_the_game_lets_them_stand():
    """Not at any of the game's own start points, nor on the sea's bottom in water that is over the head only if the sea is at 0."""
    import json
    from ds.world import swimming as W, terrain
    land = terrain.land()
    rows = json.loads((ROOT / "data" / "player_starts.json").read_text(encoding="utf-8"))["player_starts"]
    assert len(rows) > 1500 and min(r[2] for r in rows) < -100
    for x, y, z, *_ in rows:
        for lower in (0.0, 100.0):                       # wading a metre deeper than the start point
            assert W.state_at((x, y, z - lower), (land.at(x, y) or 0.0) - lower) != W.SUBMERGED, (x, y, z)
    assert W.state_at((0, 0, -250), -250) != W.SUBMERGED and W.state_at((0, 0, -320), -1000) == W.SUBMERGED


def test_the_fire_is_banked_once():
    from ds.world import fires
    with started(ALTA_SIT="1", ALTA_FIRES="lamp,sit") as g:
        assert "sit" not in fires._now.rules and "lamp" in fires._now.rules and g.server.sitter is not None
    with started(ALTA_FIRES="lamp,sit") as g:
        assert "sit" in fires._now.rules


def test_red_lines_do_not_run_out_and_the_one_that_matters_stays():
    red_message._numbers.clear()
    with started(ALTA_SWIM="1") as g:
        red, clock = red_message._now, g.server.world
        assert red.level == "own"
        for n in range(120):
            assert red_message.say(f"{n} damage")
            g.play(seconds=0.1)
            assert red.lines[-1].text == f"{n} damage", "a red line, not a banner behind the windows"
        assert len([n for n in producer.ANNOUNCED if n >= red_message.MORE_FIRST]) <= 71
        assert len(set(red_message._numbers.values())) == len(red_message._numbers) >= 120
        red_message.say("You are drowning: swim up")
        for n in range(3):
            red_message.say(f"{n} damage more")
        assert [x.text for x in red.lines] == ["You are drowning: swim up", "2 damage more"]
        g.play(seconds=15.0)
        assert not red.lines and not g.faults.lines, g.faults.lines
        assert not [n for n in producer.ANNOUNCED if n >= red_message.MORE_FIRST and n <= red_message.MORE_LAST]
    red_message._numbers.clear()


def test_a_pelt_counts_once():
    """With gear.py on the worn stats hold the pelts' already (Equipment.more)."""
    from ds.world import body_moves
    for more in ({}, {"ALTA_ITEM_QUALITY": "1"}):
        with started(ALTA_MOVES="1", ALTA_PELT_BONUSES="1", **more) as g:
            game = g.server.gameplay
            game.equipment.worn["boots"] = (77001, "boots_t1")
            stats, material = next((r["wearer_stats"], m) for m in game.pelts.options("Boots")
                                   if (r := game.pelts.bonus(m, "Boots")).get("wearer_stats", {}).get("SprintSpeed"))
            assert game.equipment.more is not None and game.pelts.note(77001, material, "Boots")
            assert abs(body_moves.stat(g.server, "SprintSpeed") - stats["SprintSpeed"]) < 1e-6, (more, stats)


def test_all_the_new_switches_together():
    """Both start files at once: nothing is left out at the join, and a hurt, a death and the waking up go through."""
    with started(**new_switches()) as g:
        s = g.server
        left_out = [line for line in g.faults.lines if "left out" in line]
        g.play(seconds=3.0)
        s.world.hurt(500.0, "shot by bandit_bow", "arrow")
        g.play(seconds=3.0), g.play(F, seconds=8.0), g.play(seconds=45.0)
        assert not s.health.down and s.health.current > 0
        assert not left_out and not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    logging.getLogger().setLevel(logging.CRITICAL)
    logging.getLogger("ds").setLevel(logging.WARNING)
    from tests.support import run
    run(globals(), sort=False, end="all passed")
