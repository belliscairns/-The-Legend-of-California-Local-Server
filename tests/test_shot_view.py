"""The circle of the double barrelled shotgun (ALTA_CROSSHAIR=circle), the shake and the kick (ALTA_RECOIL).
Standalone: python tests/test_shot_view.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import crosshair as C, gun_arms, producer, recoil as R  # noqa: E402
from ds.world.producer import NodeHandle  # noqa: E402
from ds.world.weapons import AIM, FIRE, SLOT_KEYS  # noqa: E402
from tests import support  # noqa: E402
from tests.layout import Watch, bits, follows  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

GUNS = {"ALTA_WILDLIFE": "0", "ALTA_WEAPON": "shotgun_double_barrel,rifle_bolt_action,axe"}
KEY = {slot: key for key, slot in SLOT_KEYS.items()}


def slot_of(hands, key):
    return KEY[next(n for n, k in hands.slots.items() if k == key)]


def test_the_circle():
    kept = dict(producer.ANNOUNCED)
    try:
        with Started(ALTA_CROSSHAIR="hide,cross", **GUNS) as g, Watch(R, "with_part") as seen:
            g.play(slot_of(g.server.body_anim, "axe"), seconds=2.0)      # it holds the shotgun at first
            g.play(slot_of(g.server.body_anim, "shotgun_double_barrel"), seconds=2.0)
            assert seen.last(C.CIRCLE_NUMBER) is None and not seen.last(C.HUD)["branch_value"] & C.OVERRIDE_BIT, "the dot, as before"
            assert C.CIRCLE_NUMBER not in producer.ANNOUNCED
        with Started(ALTA_CROSSHAIR="hide,cross,circle", **GUNS) as g, Watch(R, "with_part") as seen:
            hands, body = g.server.body_anim, g.server.body_entity_id or 3
            g.play(slot_of(hands, "axe"), seconds=2.0)
            g.play(slot_of(hands, "shotgun_double_barrel"), seconds=2.0)
            hud, circle = seen.last(C.HUD), seen.last(C.CIRCLE_NUMBER)
            assert circle["branch_value"] == 7 and hud["branch_value"] & C.OVERRIDE_BIT
            for handle in (hud["var_values"][C.OVERRIDE], circle["var_values"][0]):
                assert isinstance(handle, NodeHandle) and (handle.entity, handle.instance, handle.node) == (body, C.CIRCLE_AT, 1)
            assert producer.ANNOUNCED[C.CIRCLE_NUMBER] == producer.ds_asset_id(C.CIRCLE_SCRIPT)
            follows(C.SCRIPT, dict(circle))              # the cross's layout is the one that was recorded
            g.play(slot_of(hands, "rifle_bolt_action"), seconds=2.0)
            assert seen.last(C.CIRCLE_NUMBER) is None and seen.last(C.SCRIPT)["branch_value"] == C.ON
            g.play(slot_of(hands, "axe"), seconds=2.0)
            assert not seen.last(C.HUD)["branch_value"] & C.OVERRIDE_BIT
            assert not g.faults.lines and not g.server.world_errors, g.faults.lines
    finally:
        producer.ANNOUNCED.clear(), producer.ANNOUNCED.update(kept)


def test_the_shake():
    kept = dict(producer.ANNOUNCED)
    try:
        with Started(ALTA_RECOIL="shake", ALTA_GUN_ARMS="1", ALTA_AMMO="0", **GUNS) as g, Watch(R, "with_part") as seen:
            hands = g.server.body_anim
            g.play(slot_of(hands, "rifle_bolt_action"), seconds=2.0)
            number = hands.entity[hands.slot]
            part = seen.last(gun_arms.PART)
            follows(gun_arms.PART, part)
            assert part["branch_value"] == 1 << 1 | 1 << 28 | 1 << 29 | 1 << 42 and part["link"][1] == (number, 1)
            root = hands.item_instances(number, "rifle_bolt_action", 3)[0]
            assert root["state"]["var_values"][R.M_SHAKE].netid == 32211 and R.M_RECOIL not in root["state"]["var_values"]
            follows(root["script"], root["state"])
            shots = root["state"]["var_values"][61]
            g.play(FIRE, seconds=0.2)
            assert hands.item_instances(number, "rifle_bolt_action", 3)[0]["state"]["var_values"][61] == shots + 1, "what it watches"
            assert all(part is not None for part in seen.every(gun_arms.PART)[-6:]), "it was there before the shot"
            g.play(seconds=2.0), g.play(AIM, seconds=0.5)
            aimed = seen.last(gun_arms.PART)
            assert aimed["branch_value"] == gun_arms.ON | R.EFFECTS and sum(n == gun_arms.PART for _i, n, _s in seen.rows[-1]) == 1
            print("bits on the body:", bits([row for row in seen.rows[-1] if row[1] == gun_arms.PART]))
            g.play(slot_of(hands, "axe"), seconds=2.0)
            assert seen.last(gun_arms.PART) is None
            assert not g.faults.lines and not g.server.world_errors, g.faults.lines
    finally:
        producer.ANNOUNCED.clear(), producer.ANNOUNCED.update(kept)


def test_the_kick_needs_its_numbers():
    with support.env(ALTA_RECOIL="shake,kick"):
        assert R.types() is None and not R.felt()
    with Started(ALTA_RECOIL="kick", ALTA_RECOIL_TYPES="700,701,702", **GUNS) as g, Watch(R, "with_part"):
        hands = g.server.body_anim
        g.play(slot_of(hands, "rifle_bolt_action"), seconds=2.0)
        root = hands.item_instances(hands.entity[hands.slot], "rifle_bolt_action", 3)[0]
        follows(root["script"], root["state"])
        kick, stats = (root["state"]["var_values"][n] for n in (R.M_RECOIL, R.M_STATS))
        assert (kick.type_id, kick.values[1].type_id, kick.values[1].values) == (700, 702, {0: 4.0, 1: 5.0}) and R.felt() == (R.STAT,)
        assert stats.type_id == 701 and stats.values[R.STATS_RECOIL] == 1.0 and R.STATS_MAX_AMMO not in stats.values
        assert R.M_SHAKE not in root["state"]["var_values"]


def test_the_log_says_what_the_view_did():
    """The angles are those the game reports: up 4 at once, back 3 of them, within a second of the shot."""
    from types import SimpleNamespace as Is
    said, real = [], R.log.info
    hands = Is(slots={3: "rifle_bolt_action"}, slot=3, held=Is(rounds=1, word="Rifle"), shots=0)
    server = Is(body_anim=hands, combat=Is(pitch=1.0, yaw=359.0), world=Is(clock=0.0))

    def look(clock, pitch, yaw):
        server.world.clock, server.combat.pitch, server.combat.yaw = clock, pitch, yaw
        R.looked(server)
    R.log.info = lambda text, *a: said.append(text % a)
    try:
        with support.env(ALTA_RECOIL="shake,kick", ALTA_RECOIL_TYPES="635,761,631"):
            look(0.0, 1.0, 359.0)
            hands.shots = 1
            for row in ((0.1, 1.0, 359.0), (0.2, 5.0, 1.0), (0.6, 2.0, 359.5), (1.2, 2.0, 359.5), (3.0, 9.0, 0.0)):
                look(*row)
            hands.shots = 2
            look(3.1, 9.0, 0.0), look(4.2, 9.0, 0.0)
        with support.env(ALTA_RECOIL="0"):
            hands.shots = 3
            look(5.0, 5.0, 0.0), look(7.0, 5.0, 0.0)
    finally:
        R.log.info = real
    assert said == ["[RECOIL] shot 1 with rifle_bolt_action (shake and kick sent): the view went 4.0 up and 2.0 to a side, and is 1.0 above where it was",
                    "[RECOIL] shot 2 with rifle_bolt_action (shake and kick sent): the view did not move"], said


def test_off_is_nothing():
    with Started(**GUNS) as g:
        rows, hands = [(1, 9, {})], g.server.body_anim
        g.play(slot_of(hands, "rifle_bolt_action"), seconds=1.5)
        assert R.with_part(g.server, rows, 3) is rows and C.with_circle(rows, 3) is rows and not R.weapon_values(hands, hands.slot)


if __name__ == "__main__":
    support.run(globals())
