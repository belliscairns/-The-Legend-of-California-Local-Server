"""Each of two players sees the other's body (ds/world/other_player.py), with pretended games: no socket, no game.
  python tests/test_other_player.py [part of a name]"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_second_player import EYE, OTHER, OWNER, START, Two, view_call  # noqa: E402

from ds.world import other_player as O, people, producer as P, spawns  # noqa: E402

ON = {O.SWITCH: "1"}


def figure(two, viewer):
    prod, made = two.front.sight.figures.get(viewer, (None, None))
    assert made is None or prod.entities.get(made.entity.entity_id) is made.entity
    return made


def both(t, seconds=3.0):
    a, b = t.game(OWNER).join(), t.game(OTHER, client_id=2).join()
    t.play(seconds)
    return a, b


def no_faults(t):
    assert not t.first.errors and not t.second.errors, t.lines.bad
    assert not t.front.sight.failed and not [x for x in t.lines.bad if "[OTHER]" in x], t.lines.bad


def test_off_there_is_none():
    with Two() as t:
        both(t)
        assert t.front.sight is None
        assert not [n for s in t.servers for n in s.world.producer.entities if O.FIRST <= n <= O.LAST]


def test_both_see_each_other_and_nobody_is_a_thing_of_the_world():
    with Two(**ON) as t:
        both(t)
        one, two = figure(t, 0), figure(t, 1)
        assert one and two and one is not two
        for server, made in ((t.first, one), (t.second, two)):
            number = made.entity.entity_id
            assert O.FIRST <= number <= O.LAST and number not in server.world.things
            prod = next(iter(server.world_ready.values()))[1]
            assert number in prod._shown and number in prod._known or made.sent.first, "the game was told of it"
            netids = [row["script"] for row in made.instances]
            assert netids[:2] == [people.AGENT, people.LOOK]
        no_faults(t)


def test_it_goes_where_the_other_goes():
    with Two(**ON) as t:
        a, b = both(t)
        path = []
        for n in range(1, 13):
            b.call(*view_call(START[0] + 170 * n, START[1], START[2] + EYE))
            for _ in range(12):
                t.play(1 / 30)
                path.append((figure(t, 0).entity.position, figure(t, 0).pose))
        steps = [math.dist(p[0], q[0]) for p, q in zip(path, path[1:])]
        assert max(steps) < 40.0, max(steps)              # no jerk: 170 in 0.4 s is 14 a round
        assert 0 < path[-1][0][0] - START[0] <= 170 * 12 + 1
        assert path[-1][0][0] < t.second.world.player.position[0] - 50, "behind by DELAY"
        assert len({pose[0] for _, pose in path[60:]}) == 1 and len({round(pose[1], 2) for _, pose in path[60:]}) > 10, "the legs go"
        t.play(2.0)
        assert math.dist(figure(t, 0).entity.position, t.second.world.player.position) < 2.0
        assert math.dist(figure(t, 1).entity.position, t.first.world.player.position) < 2.0
        no_faults(t)


def test_far_away_leaves_and_comes_back_under_another_number():
    with Two(**ON) as t:
        a, b = both(t)
        first = figure(t, 0).entity.entity_id
        b.call(*view_call(START[0] + 40_000, START[1], START[2] + EYE))
        t.play(2.0)
        assert figure(t, 0) is None and figure(t, 1) is None
        b.call(*view_call(START[0] + 500, START[1], START[2] + EYE))
        t.play(2.0)
        assert figure(t, 0) and figure(t, 0).entity.entity_id != first
        no_faults(t)


def test_the_hand_and_the_clothes():
    with Two(**ON) as t:
        a, b = both(t)
        t.play(1.0)                                      # the clothes of the start are put on by now
        number = figure(t, 0).entity.entity_id
        t.say(1, "/equip pistol_single_action")
        t.play(3.0)
        made = figure(t, 0)
        assert made.entity.entity_id == number and made.hand and "Revolver" in made.hand[0]
        assert [r["script"] for r in made.instances] == [people.AGENT, people.LOOK, people.GUNS["named"].script]
        before = made.instances[-1]["id"]
        t.say(1, "/equip spear")
        t.play(3.0)
        assert "Spear" in made.hand[0] and made.instances[-1]["id"] > before
        had = len(made.looks[1])
        t.say(1, "/give shirt_t1")
        t.play(1.0)
        assert t.say(1, "/use shirt_t1") == "shirt_t1: equipped."
        t.play(2.0)
        now = figure(t, 0)
        assert now.looks != made.looks and now.entity.entity_id != number, (had, len(now.looks[1]))
        no_faults(t)


def test_one_leaves_and_comes_back():
    with Two(**ON) as t:
        a, b = both(t)
        b.leave()
        t.play(1.0)
        assert figure(t, 0) is None and figure(t, 1) is None
        t.game(OTHER, 50103).join()
        t.play(5.0)
        assert figure(t, 0) and figure(t, 1)
        no_faults(t)


def test_mirror_with_one_game():
    with Two(**{O.SWITCH: "mirror"}) as t:
        t.game(OWNER).join()
        t.play(3.0)
        made = figure(t, 0)
        assert made and abs(math.dist(made.entity.position, t.first.world.player.position) - O.MIRROR) < 1.0
        no_faults(t)


def test_every_choice_of_a_character_can_be_written():
    from ds.world import looks as L
    from ds.world.inventory import AssetRef  # noqa: F401
    with Two(**ON):
        ui = O.data()["parts"]
        for choice in [k for k in ui if "Head_" in k]:
            for gender in ("Male", "Female"):
                look = dict(L.DEFAULT_LOOK, Head=choice, Gender=f"/Game/Alta/Gameplay/Core/BaseCharacter/STUI_GenderLook_{gender}.STUI_GenderLook_{gender}")
                rows = spawns.with_links(O.scripts((tuple(sorted(look.items())), ()), None, 3), 9900)
                assert spawns.encode_ds_data(rows, P.DS_SYNC_REMOTE).num_bits > 500
        assert all(O.ANNOUNCED <= n <= O.ANNOUNCED_LAST for n in O._numbers.values())


def test_every_clip_is_one_of_the_games():
    for moves in O.data()["moves"].values():
        for word, clip in moves.items():
            assert people.clip_number(clip["clip"]) == P.ds_asset_id(clip["clip"]), clip
            assert word in ("idle", "aim", "creep_idle") or clip.get("travel") or clip.get("side"), word


def test_the_chat_goes_to_both_but_no_command():
    from types import SimpleNamespace
    from ds.world import chat
    real, said = chat.read_message, []
    with Two(**ON) as t:
        both(t)
        send = t.second._send_bunch
        t.second._send_bunch = lambda *a, **k: (said.append(a[1]), send(*a, **k))[1]
        t.second.send_world_heartbeats = lambda *a, **k: 0
        try:
            for text in ("hello there", "/give stone 5", "  "):
                chat.read_message = lambda *_a, text=text: ("", text)
                t.front.sight._tell(1, SimpleNamespace(params=b"", param_bits=0))
        finally:
            chat.read_message = real
        assert len(said) == 1, len(said)


if __name__ == "__main__":
    want = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, test in list(globals().items()):
        if name.startswith("test_") and want in name:
            test()
            print("ok", name, flush=True)
