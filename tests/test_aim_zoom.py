"""The view while a gun is aimed (ALTA_AIM_ZOOM). Standalone: python tests/test_aim_zoom.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import aim_zoom as Z, crosshair, gun_arms, weapon_mods, weapons  # noqa: E402
from ds.world.weapons import AIM, SLOT_KEYS  # noqa: E402
from tests import support  # noqa: E402
from tests.layout import Watch, bits, follows  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

GUNS = {"ALTA_WILDLIFE": "0", "ALTA_WEAPON": "pistol_single_action,rifle_bolt_action,axe"}
KEY = {slot: key for key, slot in SLOT_KEYS.items()}


def slot_of(hands, key):
    return KEY[next(n for n, k in hands.slots.items() if k == key)]


def test_off_is_nothing():
    with Started(ALTA_CROSSHAIR="hide,cross", **GUNS) as g, Watch(Z) as seen:
        hands = g.server.body_anim
        rows = [(1, 9, {})]
        assert Z.with_parts(g.server, rows, 3, 5) is rows and Z.key(hands) == () and Z.arm_seconds(hands, 0.2) == 0.2
        assert not Z.weapon_values(hands, {}) and not Z.felt()
        g.play(slot_of(hands, "rifle_bolt_action"), seconds=1.5)
        g.play(AIM, seconds=1.0)
        assert seen.rows and seen.last(Z.ZOOM) is None and not hasattr(hands, "aim_zoom")


def test_the_bolt_action_zooms():
    with Started(ALTA_AIM_ZOOM="bolt,scope", ALTA_CROSSHAIR="hide,cross", **GUNS) as g, Watch(Z) as seen:
        hands = g.server.body_anim
        g.play(slot_of(hands, "pistol_single_action"), seconds=1.5)
        g.play(AIM, seconds=0.5)
        assert seen.last(Z.ZOOM) is None, "only the bolt action was asked for"
        g.play(slot_of(hands, "rifle_bolt_action"), seconds=2.0)
        rest = seen.last(Z.ZOOM)
        assert rest["branch_value"] == Z.HERE | Z.ANSWERS and rest["var_values"][Z.VIEW] == 30.0 and not rest["var_values"][Z.DESIRED]
        follows(Z.ZOOM, rest)
        g.play(AIM, seconds=0.3)
        up = seen.last(Z.ZOOM)
        follows(Z.ZOOM, up)
        assert up["branch_value"] == 0b1101111 and up["var_values"][Z.DESIRED] and not up["var_values"][Z.FULL]
        moves = up["var_values"][Z.PROGRESS]
        assert (moves.start, moves.rate, moves.target) == (0.0, 2.0, 1.0) and seen.last(Z.SCOPE) is None
        g.play(AIM, seconds=0.6)
        full = seen.last(Z.ZOOM)
        assert full["branch_value"] == 0b1111111 and full["var_values"][Z.FULL] and full["var_values"][Z.PROGRESS] == moves
        scope = seen.last(Z.SCOPE)
        follows(Z.SCOPE, scope)
        assert scope["var_values"][0] == type(scope["var_values"][0])(hands.entity[hands.slot])
        root = hands.item_instances(hands.entity[hands.slot], "rifle_bolt_action", 3)[0]["state"]["var_values"]
        assert root[16] == moves and root[66] is True, "the scope reads the rifle's own ADSProgress"
        more = [row for row in seen.rows[-1] if row[1] in (Z.ZOOM, Z.SCOPE)]
        print("bits on the body:", bits(more))
        assert bits(more) < 1500, "within what the server keeps free for the body (ROOM_FOR_GROWTH)"
        g.play(seconds=0.2)
        down = seen.last(Z.ZOOM)
        assert down["branch_value"] == Z.HERE | Z.ANSWERS and down["var_values"][Z.PROGRESS].target == 0.0 and seen.last(Z.SCOPE) is None
        assert down["var_values"][Z.PROGRESS].start == 1.0
        g.play(slot_of(hands, "axe"), seconds=1.5)
        assert seen.last(Z.ZOOM) is None and hands.aim_zoom is None
        assert not g.faults.lines and not g.server.world_errors, g.faults.lines


def test_every_gun_a_mod_and_the_pozole():
    with Started(ALTA_AIM_ZOOM="1", ALTA_SURVIVAL="1", ALTA_GUN_ARMS="aim", **GUNS) as g, Watch(Z) as seen:
        hands = g.server.body_anim
        g.play(slot_of(hands, "pistol_single_action"), seconds=1.5)
        g.play(AIM, seconds=0.5)
        now = seen.last(Z.ZOOM)["var_values"]
        assert now[Z.VIEW] == 90.0 and now[Z.WALK] == 0.5 and seen.last(Z.SCOPE) is None
        g.play(slot_of(hands, "rifle_bolt_action"), seconds=2.0)
        assert Z.arm_seconds(hands, 0.2) == 0.5
        g.play(AIM, seconds=0.3)
        assert gun_arms.of(hands)._aim[2].rate == 2.0, "the arms take as long as the view"
        g.play(seconds=1.0)
        survival = g.server.survival
        assert survival is not None
        survival.meal, survival.meal_stats, survival.meal_left = "cooked_meal_pozole", {Z.ZOOMS: 0.1}, 600.0
        assert abs(Z.numbers(hands)[0] - 30 / 1.1) < 1e-9, "Pozole: the view gets narrower"
        kept = weapon_mods._active

        class Mods:
            on = {hands.entity[hands.slot]: ["m"]}
            weapon = staticmethod(lambda anim, slot, base: base)
        stats, weapon_mods._active, weapon_mods.stats_of = weapon_mods.stats_of, Mods, lambda have, aiming=False, steady=False: {
            Z.ZOOMS: 0.3, Z.TIME: -0.4, Z.MOVES: 0.4}
        try:
            view, world, _hands, begin, _end, walk = Z.numbers(hands)
        finally:
            weapon_mods._active, weapon_mods.stats_of = kept, stats
        assert abs(view - 30 / 1.4) < 1e-9 and abs(begin - 0.3) < 1e-9 and abs(world - 8 / 0.6) < 1e-9 and abs(walk - 0.42) < 1e-9
        from ds.world import fight_more
        assert {Z.ZOOMS, Z.TIME, Z.MOVES} <= fight_more.honoured()


def test_the_table_has_every_gun():
    assert set(Z.GUNS) >= {key for key, w in weapons.WEAPONS.items() if w.rounds or w.word == "Spear"}
    with support.env(ALTA_AIM_ZOOM="scope"):
        assert not Z.words(), "scope alone is nothing"
    with support.env(ALTA_AIM_ZOOM="bolt,nolink"):
        assert Z.words() == {"bolt", "nolink"}
    assert crosshair.ON == 7


if __name__ == "__main__":
    support.run(globals())
