"""Bullet holes (ALTA_BULLET_HOLES) and the crack in a rock (ALTA_ROCK_CRACKS). Standalone: python tests/test_wall_marks.py"""
import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import bullet_holes as B, cracks as K, producer as P, script_state, sim, still_piece, tracer  # noqa: E402
from ds.world.weapons import FIRE, SLOT_KEYS  # noqa: E402
from tests import support  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

GUNS = {"ALTA_WILDLIFE": "0", "ALTA_SPAWNS": "", "ALTA_WEAPON": "rifle_lever_action,wooden_bow", "ALTA_AMMO": "0"}
EYE = (0.0, 0.0, 160.0)


def flight(seconds=0.1, cover=None, hit=None, ahead=(1.0, 0.0, 0.0)):
    return tracer.Flight(EYE, EYE, ahead, 10000.0, seconds, hit, cover)


def test_what_is_met_and_how_it_faces():
    combat = SimpleNamespace(world=SimpleNamespace(doors=None), holes_server=SimpleNamespace(built_walls=None))
    trunk = SimpleNamespace(x=1040.0, y=0.0)
    seconds, surface, normal = B.meets(combat, flight(cover=("trees", trunk)))
    assert (seconds, surface) == (0.1, "wood") and B.turned(normal) == (0.0, 180.0), "it faces away from the trunk's middle"
    assert B.meets(combat, flight(cover=("rocks", trunk)))[1] == "stone" and B.meets(combat, flight(cover=("houses", None)))[1] == "wood"
    seconds, surface, normal = B.meets(combat, flight())
    assert surface == "ground" and B.turned(normal)[0] == 90.0
    assert B.meets(combat, flight(hit=7)) is None and B.meets(combat, flight(seconds=tracer.FAR / 10000.0)) is None, "somebody; the sky"
    # a built wall 5 m on, and a shut door 3 m on: the nearer one counts, also before a trunk
    wall = SimpleNamespace(met=lambda a, b: ((500.0 - a[0]) / (b[0] - a[0]), None) if a[0] < 500.0 <= b[0] else None)
    combat.holes_server.built_walls = wall
    seconds, surface, normal = B.meets(combat, flight(cover=("rocks", trunk)))
    assert abs(seconds - 0.05) < 1e-6 and surface == "wood" and abs(abs(B.turned(normal)[1]) - 180.0) < 1e-6
    door = SimpleNamespace(leaf=lambda way: ((300.0, -50.0), (300.0, 50.0)))
    combat.world.doors = SimpleNamespace(blocks=lambda a, b: door if a[0] < 300.0 <= b[0] else None)
    assert abs(B.meets(combat, flight())[0] - 0.03) < 1e-6


def test_shots_at_the_ground():
    kept = dict(P.ANNOUNCED)
    try:
        with Started(**GUNS) as g:
            g.server.commands.look(-50.0, 0.0)
            g.play(FIRE, seconds=1.0)
            assert B._now is None and not set(B.ENTITIES) & set(g.server.world.producer.entities)
            assert not [n for n in P.ANNOUNCED if 32240 <= n <= 32245]
        with Started(ALTA_BULLET_HOLES="1", **GUNS) as g:
            s = g.server
            g.play(next(k for k, n in SLOT_KEYS.items() if s.body_anim.slots.get(n) == "rifle_lever_action"), seconds=2.0)
            s.commands.look(-50.0, 0.0)
            for _ in range(4):
                s.combat.pitch, s.combat.yaw = -50.0, 0.0
                s.combat.fire("rifle_lever_action")
                g.play(seconds=1.5)
            me = B._now
            assert len(me.told) == 4 and not me.failed, (me.told, g.faults.lines)
            surface, number, where, look = me.told[-1]
            feet = s.world.player.position
            assert surface == "ground" and number == 32244 and look[0] == 90.0 and abs(where[2] - s.combat.ground(*where[:2])) < 30.0
            assert math.dist(where[:2], feet[:2]) < 400.0
            assert P.ANNOUNCED[32244] == P.ds_asset_id("/Game/Alta/VFX/Particles/Material/NS_Bul_Imp_Dirt.NS_Bul_Imp_Dirt")
            assert set(B.ENTITIES) <= set(s.world.producer.entities)
            thing = s.world.producer.entities[B.ENTITIES[0]]
            assert abs(thing.rotation[0] - 90.0) < 1e-6
            s.combat.fire("wooden_bow")
            g.play(seconds=1.5)
            assert me.told[-1][1] == 32245, "an arrow has its own"
            assert not g.faults.lines, g.faults.lines
        with Started(ALTA_BULLET_HOLES="wood", **GUNS) as g:
            g.server.combat.pitch = -50.0
            g.server.combat.fire("rifle_lever_action")
            g.play(seconds=1.5)
            assert not B._now.told, "the ground is not asked for"
            assert not [n for n in P.ANNOUNCED if 32240 <= n <= 32245]
    finally:
        P.ANNOUNCED.clear(), P.ANNOUNCED.update(kept)


def test_the_crack():
    from ds.world import chips
    from tests.test_tree_falls import made_up, started
    made_up()
    with started() as g:
        x, y, z = g.server.world.player.position
        chips.hit(g.server.gather, "pickaxe", "rock", "Stone rock", (x + 200.0, y, z))
        assert K._now is None and not set(K.NUMBERS) & set(g.server.world.producer.entities)
    with started(ALTA_ROCK_CRACKS="1") as g:
        world, gather = g.server.world, g.server.gather
        g.play(seconds=12.0)                             # other parts take their room in the first seconds
        x, y, z = world.player.position
        rock, room = (x + 200.0, y, z), world.room_bits
        for hp in (3, 2, 1, 1):
            chips.hit(gather, "pickaxe", "rock", "Stone rock", rock)
            g.play(seconds=0.7)
            assert [h for _at, h in K._now.up.values()] == [hp], K._now.up
            there = [n for n in K.NUMBERS if n in world.producer.entities and not world.producer.entities[n].leaving]
            assert len(there) == 1
            assert world.room_bits == room - world.THING_BITS, "one thing's room, however often it grows"
        shape = script_state.state_for(sim.ADIC_RECORDS[K.SCRIPT], P.DS_SYNC_REMOTE)
        root, (_at, script, state) = K.scripts(2)
        assert (script, state["branch_bits"], state["var_members"], state["var_type"]) == (2311, 8, 1, shape["var_type"])
        assert state["branch_value"] == 0b111 and state["var_values"] == {0: 2.0} and root[1] == 2530
        assert script_state.fitting_values(dict(state, start_values=None), 2311) == {0: 2.0}
        chips.hit(gather, "axe", "tree", "aspen", rock)
        assert len(K._now.up) == 1, "only rocks"
        g.play(seconds=9.0)
        assert not K._now.up and not K._now.pieces.up, "gone after 8 s"
        assert not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    support.run(globals())
