"""Falling asleep with F held (ds/world/bed_sleep.py), the comfort number (comfort_number.py) and the signs of the beds (rest.py, buffs.py)
in the whole server with a stand-in game. `python tests/test_bed_sleep.py [name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds import join_fade  # noqa: E402
from ds.world import bed_sleep as B, buffs, comfort_number as C, learn_window, producer, rest as R, script_state, sim, sound  # noqa: E402
from tests.test_rest import Home, away  # noqa: E402

F = 25
HOLD = {"ALTA_SLEEP_HOLD": "1", "ALTA_SLEEP_DARK": "1", "ALTA_SLEEP_SOUND": "1"}


class Fade:
    """The join's fade, open; what would go out."""
    open = True

    def __init__(self):
        self.sent = []

    def _send(self, *how):
        payload, bits = join_fade.build_fade(*how)       # it can be written
        assert payload and bits
        self.sent.append(how)

    packet = step = lambda self, now: None  # noqa: E731


def bed_of(g):
    away(g)
    bed = g.put("furniture_bedroll", 200, 0)
    g.server.join_fade = Fade()
    g.heard, g.play_sound = [], sound.play
    sound.play = lambda world, name, *a, **k: g.heard.append(name) or True
    g.go(bed)
    g.play(seconds=0.3)
    return bed


def page_open(g):
    return g.window is not None and g.window.open


def test_hold_sleeps_and_a_tap_too():
    with Home(**HOLD) as g:
        bed, me, sent = bed_of(g), R.now(), g.server.join_fade.sent
        try:
            g.tap()
            assert not page_open(g) and me.going and not sent, "a tap: rest.py's two seconds, no page (note 70 of 28 December), no dark"
            g.play(seconds=1.6)
            assert me.going is None and me.left > 895 and not sent and not page_open(g), "asleep, without the dark"
            me.left = 0.0
            g.play(seconds=0.6)
            g.health.current = 40.0
            for held in (0.5, 1.5):                      # let go before the end: it goes on by itself (READ DR_PlayerBody_Interact, "Latched")
                g.play(F, seconds=held)
                assert me.going and sent == [(0.0, 1.0, 0.5, True)], held
                g.play(seconds=1.9 - held)
                assert me.going and me.left == 0 and len(sent) == 1, held
                g.play(seconds=0.4)
                assert not me.going and me.left > 895 and g.health.current == 105 and sent[1:] == [(1.0, 0.0, 0.5, False)], (held, sent, me.left)
                g.play(seconds=2.5)
                assert me.left < 898 and len(sent) == 2 and not page_open(g), "once"
                del sent[:]
                me.left, g.health.current = 0.0, 40.0
                g.play(seconds=0.6)
            g.play(F, seconds=1.0), g.play(B.ESCAPE, seconds=0.2), g.play(seconds=2.0)
            assert not me.going and me.left == 0 and [s[:2] for s in sent] == [(0.0, 1.0), (1.0, 0.0)], "Escape breaks it off (READ, state 43)"
            del sent[:]
            g.play(F, seconds=2.4)
            assert me.kind == "furniture_bedroll" and me.left > 895 and g.health.current == g.health.maximum == 105
            assert sent == [(0.0, 1.0, 0.5, True), (1.0, 0.0, 0.5, False)] and B.YAWN in g.heard
            g.play(F, seconds=3.0)                       # still down: not a second time, and no page
            assert len(sent) == 2 and not page_open(g)
            g.play(seconds=0.5)
            assert not page_open(g)
            # a wound, a step away, the bed gone: light again each time, and no second buff; with F down and with F let go
            for spoil, key in (("wound", F), ("step", F), ("wound", None), ("step", None), ("gone", F)):
                del sent[:]
                me.left = 0.0
                g.go(bed)
                g.health.current = 80.0
                g.play(seconds=0.3), g.play(F, seconds=1.0)
                assert me.going, spoil
                x, y, z = g.server.world.player.position
                if spoil == "wound":
                    g.server.world.hurt(5.0, "test")
                elif spoil == "step":
                    g.server.world.player.position = (x - 100, y, z)
                else:
                    g.server.world.remove_thing(bed)
                g.play(*([key] if key else []), seconds=1.5)
                assert not me.going and me.left == 0 and [s[:2] for s in sent] == [(0.0, 1.0), (1.0, 0.0)], (spoil, sent)
                g.play(seconds=0.3)
        finally:
            sound.play = g.play_sound
    print("held or let go: dark, asleep, light; a tap: asleep without the dark; hurt, away, Escape: light: OK")


def test_steps_alone_and_off():
    for more, dark in (({"ALTA_SLEEP_HOLD": "1"}, 0), ({}, None), ({"ALTA_SLEEP_DARK": "1", "ALTA_SLEEP_SOUND": "1"}, None)):
        with Home(**more) as g:
            bed_of(g)
            try:
                keys = [F]
                if dark is None:
                    assert B.feed_input(g.server, keys, 0.0, False) is keys, "off: the very same buttons"
                g.play(F, seconds=2.4)
                assert not g.server.join_fade.sent and not g.heard
                assert R.now().left > 0 and not page_open(g), "held or not: F at one's own bed sleeps, and no page opens"
                if dark == 0:                            # the picture of the join is still black: nothing is sent
                    g.play(seconds=0.3)
            finally:
                sound.play = g.play_sound
    with Home(**HOLD) as g:                              # what stops coming: the light comes back by itself
        bed_of(g)
        try:
            g.play(F, seconds=1.0)
            going = R.now().going
            g.server.world.step(5.0) if hasattr(g.server.world, "step") else None
            g.play(seconds=0.2)
            assert going and not R.now().going and g.server.join_fade.sent[-1][:2] == (1.0, 0.0)
        finally:
            sound.play = g.play_sound
    print("each switch alone, off, and a key that never comes up: OK")


def test_the_light_that_did_not_go_out_goes_again():
    """Checker 4: a sending that failed left the picture black for good; so did another world under the same connection."""
    with Home(**HOLD) as g:
        bed_of(g)
        try:
            fade = g.server.join_fade
            real, bad = fade._send, [1]

            def fails(*how):
                if how[1] == 0.0 and bad[0]:
                    bad[0] -= 1
                    raise OSError("test")
                real(*how)
            fade._send = fails
            g.play(F, seconds=1.0), g.play(B.ESCAPE, seconds=0.2)
            assert not bad[0] and fade.sent[-1][:2] == (0.0, 1.0)
            g.play(seconds=1.0)
            assert fade.sent[-1][:2] == (1.0, 0.0) and not g.server._sleeper.black, fade.sent
            g.play(F, seconds=1.0)
            old = g.server._sleeper
            assert old.black
            old.things = {}
            g.play(seconds=0.2)
            assert fade.sent[-1][:2] == (1.0, 0.0) and g.server._sleeper is not old
        finally:
            sound.play = g.play_sound
    print("the light goes out again until it went: OK")


def body(panels, more=()):
    shape = script_state.state_for(sim.ADIC_RECORDS[279], 2)
    return [(7, 279, dict(shape, branch_value=0, var_values={})), *more]


def test_the_comfort_number():
    with Home(ALTA_COMFORT_NUMBER="1") as g:
        away(g)
        me, panels = R.now(), g.server.panels
        rows = body(panels)
        assert C.with_parts(rows, panels) is rows, "the window is shut"
        me.rested("furniture_bedroll", 900.0)
        panels._show("character")
        _, (at, net, state) = C.with_parts(rows, panels)
        assert (at, net, state["branch_value"]) == (21143, 7, 0) and set(state["var_values"]) == {2, 3}
        assert [a.netid for a in state["var_values"][2].items] == [1747] and state["var_values"][3].items == (5.0,)
        bits = producer.encode_ds_payload([(at, net, state)], 2).num_bits
        print("   bits of the number:", bits)
        assert bits < 600
        from ds.world.inventory import AssetRef, ListOf
        there = body(panels, [(12, 7, dict(state, var_values={2: ListOf(AssetRef(80)), 3: ListOf(3.0)}))])
        got = C.with_parts(there, panels)
        assert len(got) == 2 and [a.netid for a in got[1][2]["var_values"][2].items] == [80, 1747] and got[1][2]["var_values"][3].items == (3.0, 5.0)
        panels._show(None)
        assert C.with_parts(rows, panels) is rows
        os.environ["ALTA_COMFORT_NUMBER"] = "all"
        panels._show("character")
        assert [n for n, _ in C.rows()] == [1747, 1404, 1357, 80] and C.rows()[1][1] == R.luck_of(5.0)
        assert producer.encode_ds_payload(C.with_parts(rows, panels)[1:], 2).num_bits
        os.environ["ALTA_COMFORT_NUMBER"] = "0"
        assert C.with_parts(rows, panels) is rows
    print("the comfort number: only with the character window: OK")


def test_the_signs_have_numbers_of_their_own():
    kept, order = dict(buffs.SIGNS), buffs.ORDER
    try:
        R._signs()
        numbers = [buffs.one_of(n) for n in buffs.ORDER]
        assert numbers == [*range(1922, 1929), *range(21150, 21155)]
        assert not set(numbers) & set(learn_window.ON_BODY.values()) and len(set(numbers)) == 12
    finally:
        buffs.SIGNS.clear(), buffs.SIGNS.update(kept)
        buffs.ORDER = order
    for value, beds in (("0", 0), ("1", 5), ("bedroll", 1), ("single,double", 2)):
        os.environ["ALTA_REST_SIGN"] = value
        assert sum(map(R.sign_for, R.BEDS)) == beds, value
    del os.environ["ALTA_REST_SIGN"]
    try:
        with Home(ALTA_REST_SIGN="bedroll", ALTA_BUFFS="1") as g:
            away(g)
            R.now().rested("furniture_bed_single", 900.0), g.play(seconds=2.0)
            assert "rest_furniture_bed_single" not in buffs._now.signs
            R.now().rested("furniture_bedroll", 900.0), g.play(seconds=2.0)
            rows = buffs._now.parts(body(g.server.panels), 3)
            at, state = next((r[0], r[2]) for r in rows if r[1] == buffs.ONE and r[2]["var_values"])
            assert at == 21150 and state["parent"] == buffs.SHOW_AT and producer.encode_ds_payload(rows[1:], 2).num_bits
    finally:
        buffs.SIGNS.clear(), buffs.SIGNS.update(kept)
        buffs.ORDER = order
    print("the beds' signs: numbers nobody else has, one bed at a time: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or any(a in name for a in sys.argv[1:])):
            test()
