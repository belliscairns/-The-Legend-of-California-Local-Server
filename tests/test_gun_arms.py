"""Reloading and aiming arms, the card of every weapon, and where a bullet hits. Standalone: python tests/test_gun_arms.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import gun_arms as A, producer, spawns, tracer, weapons  # noqa: E402
from ds.world.weapons import AIM, FIRE, RELOAD, SLOT_KEYS  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

ON = {"ALTA_WILDLIFE": "0", "ALTA_WEAPON": "pistol_single_action,rifle_lever_action,axe"}
KEY = {slot: key for key, slot in SLOT_KEYS.items()}


def watched(g):
    """Every (frame, part 97's values, body's animation values) the body is sent with."""
    arms, seen = A.of(g.server.body_anim), []
    real = arms.with_pose

    def spy(rows, body, frame):
        out = real(rows, body, frame)
        seen.append((frame, next((s for _i, net, s in out if net == A.PART), None), next(s for _i, net, s in out if net == 9)))
        return out
    arms.with_pose = spy
    return arms, seen


def test_off_without_the_switch():
    with Started(**ON) as g:
        g.play(RELOAD, seconds=1.0)
        assert A.of(g.server.body_anim) is None and g.server.body_anim.gun_arms is None


def test_a_reload_moves_the_arms():
    with Started(ALTA_GUN_ARMS="1", **ON) as g:
        hands = g.server.body_anim
        g.play(KEY[3], seconds=1.5)
        assert hands.held.word == "Revolver1A" and hands.items
        for _ in range(2):
            g.play(FIRE, seconds=0.2), g.play(seconds=1.0)
        have = hands.rounds[3]
        arms, seen = watched(g)
        g.play(RELOAD, seconds=0.2)
        g.play(seconds=7.0)
        assert hands.rounds[3] == 6 and not hands.reload
        part = [(f, s["var_values"]) for f, s, _b in seen if s]
        assert part and all(s["branch_value"] == A.ON and s["link"][1] == (hands.entity[3], 1) for _f, s, _b in seen if s)
        intro = [v[A.INTRO] for _f, v in part if v[A.IS_INTRO]]
        loop = [v[A.LOOP] for _f, v in part if not v[A.IS_INTRO] and not v[A.IS_OUTRO]]
        outro = [v[A.OUTRO] for _f, v in part if v[A.IS_OUTRO]]
        assert len(set(intro)) == 1 and intro[0].target == 1.0, "sent again it is the same moving value, or the arms would jump"
        assert sorted({(c.start, c.target) for c in loop}) == [(n, n + 1.0) for n in range(have, 6)], loop
        assert len(set(outro)) == 1 and outro[0].target == 1.0
        first = min(c.frames for c in loop)
        assert abs(first - intro[0].frames - 1.0 / 0.016) < 4, "the first round begins when the intro ends"
        assert seen[-1][1] is None, "afterwards the part is gone"
        assert not g.faults.lines and not g.server.world_errors, g.faults.lines


def test_aiming():
    with Started(ALTA_GUN_ARMS="aim", **ON) as g:
        hands = g.server.body_anim
        g.play(KEY[3], seconds=1.5)
        arms, seen = watched(g)
        g.play(AIM, seconds=1.0)
        _f, part, body = seen[-1]
        assert part["var_values"][A.AIMS] and body["var_values"][0].target == 1.0 and body["var_values"][48] is True
        root = hands.item_instances(hands.entity[3], "pistol_single_action", 3)[0]["state"]["var_values"]
        assert root[16].target == 1.0 and root[66] is True
        g.play(seconds=1.0)
        _f, part, body = seen[-1]
        assert part is None and body["var_values"][0].target == 0.0 and not body["var_values"][48]
        assert not g.faults.lines and not g.server.world_errors, g.faults.lines


def test_every_weapon_has_its_picture():
    kept = dict(producer.ANNOUNCED)
    try:
        assert weapons.card_number("spear") is None, "off: what the dictionary does not have is not shown"
        os.environ["ALTA_WEAPON_CARDS"] = "all"
        cards = {key: weapons.card_number(key) for key in weapons.WEAPONS}
        assert all(cards.values()), cards
        for key, (picture, number) in weapons.CARDS.items():
            assert weapons.card_number(key) == number
            mine = {n: t for n, t in producer.ANNOUNCED.items() if 13000 <= n < 13020}
            assert mine == {number: producer.ds_asset_id(f"{weapons._CARDS}{picture}.T_WeaponCard_{picture}")}, "one at a time"
        weapons.card_number("axe")
        assert not any(13000 <= n < 13020 for n in producer.ANNOUNCED)
    finally:
        os.environ.pop("ALTA_WEAPON_CARDS", None)
        producer.ANNOUNCED.clear(), producer.ANNOUNCED.update(kept)


def test_the_message_that_names_a_picture_announces_it():
    with Started(ALTA_WEAPON_CARDS="all", **ON) as g:
        said, real = [], producer.WorldStateProducer.build_body

        def spy(*args, **more):
            said.append(13000 in producer.ANNOUNCED)
            return real(*args, **more)
        producer.WorldStateProducer.build_body = staticmethod(spy)
        used, live = [], g.server.body_anim.live_state
        g.server.body_anim.live_state = lambda net, state, *a: (lambda out: (used.append((len(said), (out or {}).get(
            "var_values", {}).get(26))) if net == 279 else None, out)[1])(live(net, state, *a))
        try:
            g.play(KEY[1], seconds=2.0)
        finally:
            producer.WorldStateProducer.build_body = staticmethod(real)
        at = [n for n, card in used if card is not None and card.netid == 13000]
        assert at and all(said[n] for n in at if n < len(said)), "announced in the message it goes out with"


def test_where_a_bullet_hits():
    told, real = [], spawns.encode_ds_data

    def spy(instances, *args, **more):
        told.extend((i["script"], dict(i["state"]["var_values"])) for i in instances
                    if i["script"] in (1174, 2530) and i.get("actions"))
        return real(instances, *args, **more)
    spawns.encode_ds_data = spy
    try:
        with Started(ALTA_TRACER="impact", **ON) as g:
            s = g.server
            g.play(KEY[3], seconds=1.5)
            s.combat.pitch = -20.0
            real_pitch = s.combat.feed_input
            s.combat.feed_input = lambda pitch, *a, **k: real_pitch(-20.0, *a, **k)     # he looks at the ground
            g.play(FIRE, seconds=0.2), g.play(seconds=1.5)
            t = s.combat.tracer
            assert t.landed == 1 and {98, 99} <= set(s.world.producer.entities), g.faults.lines
            assert sorted((n, next(iter(v.values())).netid) for n, v in told) == [(1174, 41), (2530, tracer.SOIL)], told
            at = s.world.producer.entities[98].position
            assert math.dist(at, t.spot) < 1.0 and math.dist(at, s.combat.eye()) > 100
            assert abs(at[2] - s.combat.ground(*at[:2])) < 60, "on the ground"
            assert not g.faults.lines and not s.world_errors, g.faults.lines
    finally:
        spawns.encode_ds_data = real


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
