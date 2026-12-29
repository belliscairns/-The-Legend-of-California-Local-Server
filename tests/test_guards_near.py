"""More guards of a stronghold at once (ds/world/guards_near.py), beside the whole start file. Standalone: python tests/test_guards_near.py"""
import math
import os
import re
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds import server  # noqa: E402
from ds.world import guards_near as G, townsfolk as T  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_doors import StartFilesRoom, start_file  # noqa: E402
from tests.test_persistence import One  # noqa: E402
from tests.test_rejoin import Clock  # noqa: E402

NEW = dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', (Path(__file__).resolve().parents[1] / "switches/swarm13_switches.bat").read_text(encoding="utf-8"), re.M))


def world(free):
    return SimpleNamespace(free_for_life=lambda: math.inf if free is None else free)


def test_the_budget():
    os.environ.pop(G.SWITCH, None)
    assert [G.most(world(70_000), 8, n) for n in (0, 8, 20)] == [8, 8, 8], "off: the 8 as before"
    os.environ[G.SWITCH] = "1"
    try:
        assert G.most(world(70_000), 8, 0) == 8 and G.most(world(70_000), 8, 8) == 12 and G.most(world(70_000), 8, 23) == 24 == G.most(world(None), 8, 24)
        assert G.most(world(G.RESERVE + 2 * G.ONE), 8, 8) == 10 and G.most(world(G.RESERVE), 8, 8) == 8 and G.most(world(0), 8, 15) == 15
        for said, most in (("12", 12), ("99", 40), ("5", 8), ("nonsense", 8), ("0", 8)):
            os.environ[G.SWITCH] = said
            n = 8
            for _ in range(40):
                n = G.most(world(None), 8, n)
            assert n == most, (said, n)
    finally:
        os.environ.pop(G.SWITCH)


def visit(clock, sizes, **more):
    v = One("", clock, **{**start_file(), **NEW, **more}).join(seconds=3.0)
    s, w = v.s, v.world
    folk = w.townsfolk
    place = max((p for p in folk.outposts.places if p.what != "outpost" and p.source == "read" and T.layouts()[p.kind]["size"] == "large"),
                key=lambda p: (len(T.posts_of(p)), p.key))
    real = server.WorldStateProducer.build_inline_bunch_payload

    def build(msg):
        out = real(msg)
        sizes.append(out.num_bits)
        return out
    server.WorldStateProducer.build_inline_bunch_payload = staticmethod(build)
    try:
        w.health.current = w.health.maximum = 1e9
        v.play((place.at[0] + 1_500, place.at[1], place.at[2] + 100), 10.0)
        here = [p for p in folk.posts[place.key] if p.what == "guard" and p.number is not None]
        them = s.combat.bandits
        them._count()
        for mind in list(them.minds.values()):
            them.rouse(mind, "is hit")
        began = time.perf_counter()
        v.play(None, 6.0)
        spent = (time.perf_counter() - began) / 360 * 1000
        assert not s.world_errors, s.world_errors
        used, room, limit = w.used_bits(), w.thing_room, s.WORLD_MESSAGE_BITS_MAX
        far = place.at[0] + 60_000, place.at[1], place.at[2]
        v.play(far, 3.0)
        assert not [p for p in folk.posts[place.key] if p.number is not None], "far away they go"
        v.game.leave()
    finally:
        server.WorldStateProducer.build_inline_bunch_payload = staticmethod(real)
    return len(here), used, room, limit, spent, place


def test_a_large_stronghold_beside_the_start_file():
    seen = {}
    for word in ("0", "1", "40"):
        sizes = []
        with StartFilesRoom(), Clock() as clock:
            n, used, room, limit, spent, place = seen[word] = visit(clock, sizes, **{G.SWITCH: word})
        print(f"  {G.SWITCH}={word}, {place.name} ({place.kind}): {n} guards, {used} of {room} bits, the largest message {max(sizes)} of {limit}, "
              f"{spent:.1f} ms a frame with all of them after the player")
        assert max(sizes) < limit and used <= room - 5_000
        assert spent < 16.0, "a frame of 60 in a second"
    assert seen["0"][0] == 8 and seen["1"][0] == 24 and 24 < seen["40"][0] <= 40


if __name__ == "__main__":
    run(globals())
