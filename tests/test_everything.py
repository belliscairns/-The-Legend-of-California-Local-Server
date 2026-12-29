"""run_everything.bat in the whole server, with a stand-in for the game: every switch of that file on at once.

Every message the server sends is built for real, so two things that do not go together show here and not in the game.
Standalone: `python tests/test_everything.py`."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BAT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switches/base_switches.bat")

from ds.world import barrel, spawns  # noqa: E402
from ds.world.body_anim import FIRE  # noqa: E402
from ds.unreal import bunch as bunch  # noqa: E402
from ds.server import DSProtocol, world_packets  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402


def switches() -> dict:
    found = dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', open(BAT, encoding="utf-8").read(), re.M))
    assert {"ALTA_TRADE", "ALTA_MAP", "ALTA_COMBAT_ANIMALS", "ALTA_BLOWS"} <= set(found), found
    assert {"ALTA_GUNFIRE_OWN", "ALTA_SOLID", "ALTA_BANDITS_WALK"} <= set(found), found      # seen in runs 012614 and 012937
    found["ALTA_START_KIT"] = "test"                     # the test gear: these tests shoot; the game's own bare start has a test in test_server_audit.py
    return found


# The server reads this one when it is loaded, and the tests clear all switches then: so it is set here.
DSProtocol.WORLD_MESSAGE_BITS_MAX = bunch.SPLIT_PIECE_BITS * world_packets(switches().get("ALTA_WORLD_PACKETS"))


def test_everything_at_once():
    heard = []
    real = spawns.encode_ds_data

    def spy(instances, *args, **more):
        heard.extend(i["actions"] for i in instances if i["script"] == barrel.PART_NUMBER and i.get("actions"))
        return real(instances, *args, **more)
    spawns.encode_ds_data = spy
    try:
        with Started(**switches()) as g:
            s = g.server
            g.play(seconds=3.0)
            assert s.trade is not None and s.combat is not None and not g.faults.lines, g.faults.lines
            assert 138 not in [net for _n, net, _s in s.body_anim.with_hand([(5, 976, {})], 3)], "run 234505: never on the body"
            before = s.body_anim.rounds[s.body_anim.slot]
            g.play(FIRE)
            g.play(seconds=0.8)
            assert s.body_anim.rounds[s.body_anim.slot] == before - 1 and heard and heard == [(6, (0, 5))], (heard, g.faults.lines)
            assert g.say("/fire 2", 2.0).startswith("Pulled the trigger"), g.faults.lines
            assert heard == [(6, (0, 5))] * 3 and s.combat.barrel.flash is not None, heard
            at = next(n for n, (_e, key, _c) in s.world.bag.slots.items() if key == "spear")
            assert s.item_moves.on_equip("spear", s.world.bag.slots[at][0], at), "the spear goes into the hands"
            g.play(seconds=1.5)
            assert s.body_anim.slots[s.body_anim.slot] == "spear" and s.body_anim.named_values()["RightHandItem"] == "Spear"
            told = len(heard)
            assert g.say("/fire", 1.0).startswith("Pulled the trigger of spear") and len(heard) == told, "a spear makes no bang"
            g.say("/window map", 1.0)
            g.say("/window", 0.5)
            g.play(seconds=20.0)
            assert not g.faults.lines, g.faults.lines
    finally:
        spawns.encode_ds_data = real
    print("everything at once, a shot, the spear, the map: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
