"""Seven built parts that wait for their first run, all on together with the whole start file: the tick on an opened stronghold,
the player's own light, the lawless sign, the list of attributes, the torch's sound, a pinned challenge, the title of the
challenge window. What is asked here is what each needs from the others: room, numbers, a leave and a second join.
Standalone, from alta-local-server: python tests/test_ready_rows.py [part of a name]"""
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_world_start import Clock, One  # noqa: E402 - clears every ALTA_ setting
from tests import test_everything, test_torch_more as TM  # noqa: E402
from tests.test_trade_play import Faults, Started  # noqa: E402

from ds.world import challenge_window, daynight, hud_track, lawless, lawless_marks, menu_fill, menus, producer  # noqa: E402
from ds.world import script_state, sim, torch, windows  # noqa: E402
from ds.world.producer import NodeHandle  # noqa: E402

HUNTER = "CRI_Journal_Player_Animals_Small_1"
MINE = {"ALTA_MAP_TICKS": "1", "ALTA_DAYNIGHT": "light", "ALTA_LAWLESS_SIGN": "1", "ALTA_LAWLESS_ICON": "1",
        "ALTA_LAWLESS_LOOKS": "1", "ALTA_MENUS": "character,stats,statlist", "ALTA_TORCH_SOUND": "1",
        "ALTA_HUD_TRACK": "area,pinrows,tracked", hud_track.PIN_SWITCH: HUNTER, "ALTA_CHALLENGE_WINDOW": "title"}
if not sim.ADIC_RECORDS:
    sim.load_adic(sim.DEFAULT_ADIC_PATH)
EYES, SAYS = daynight.IN_FIRST_PERSON, daynight.SAYS_FIRST_PERSON
PER_MESSAGE = 1000                                       # OURS: more bits than this in EVERY message is not a small thing


class Body:
    """The body's scripts as they really went out, and how many bits they took."""

    def __enter__(self):
        self.rows, self.bits, self.real = [], [], producer.encode_ds_data

        def spy(instances, *a, **k):
            out = self.real(instances, *a, **k)
            if any(net == daynight.HANDS for _i, net, _s in instances):
                self.rows = list(instances)
                self.bits.append(out.num_bits)
            return out
        producer.encode_ds_data = spy
        return self

    def __exit__(self, *_):
        producer.encode_ds_data = self.real

    def of(self, net):
        return [(number, state) for number, n, state in self.rows if n == net]

    def one(self, net):
        (row,) = self.of(net)
        return row


def shape(net, mode=2):
    return script_state.state_for(sim.ADIC_RECORDS[net], mode)


def handles(state):
    return {n: v.__dict__ for n, v in state["var_values"].items() if isinstance(v, NodeHandle)}


class Said:
    """ALTA_ settings for a moment, the rest away."""

    def __init__(self, **now):
        self.now = now

    def __enter__(self):
        self.kept = dict(os.environ)
        for name in [n for n in os.environ if n.startswith("ALTA_")]:
            del os.environ[name]
        os.environ.update(self.now)

    def __exit__(self, *_):
        os.environ.clear()
        os.environ.update(self.kept)


def test_the_light_asks_whose_eyes():
    hands = shape(daynight.HANDS)
    assert (hands["branch_bits"], hands["var_members"]) == daynight.HANDS_FORM, "the recorded form"
    hands["branch_value"] = EYES | 7
    for word in ("", "0", "1"):
        with Said(ALTA_DAYNIGHT=word):
            assert daynight.first_person(daynight.HANDS, hands) is hands, "without `light` the very same state"
    with Said(ALTA_DAYNIGHT="light"):
        up = daynight.first_person(daynight.HANDS, hands)
        assert up["branch_value"] == EYES | SAYS | 7 and hands["branch_value"] == EYES | 7
        assert daynight.first_person(daynight.HANDS, up) is up
        down = daynight.first_person(daynight.HANDS, dict(up, branch_value=SAYS | 7))
        assert down["branch_value"] == 7, "down or in third person nobody says it"
        for other in (9, daynight.LIGHT):
            assert daynight.first_person(other, up) is up
        strange = dict(hands, branch_bits=98)
        assert daynight.first_person(daynight.HANDS, strange) is strange, "another form: nothing is guessed"
        assert daynight.body_scripts("9") == f"9,{daynight.LIGHT}:1"
        assert script_state.fitting_values(shape(daynight.LIGHT), daynight.LIGHT) == {0: 4.0}, "its strength goes along"


def test_the_sign_has_its_tooltip():
    real, on = lawless.active, [True]
    lawless.active = lambda: on[0]
    try:
        with Said(ALTA_LAWLESS="1", ALTA_LAWLESS_ITEMS="1", ALTA_LAWLESS_SIGN="1"):
            state = shape(lawless_marks.PVP)
            made = lawless_marks.live_state(lawless_marks.PVP, state, 3, {lawless_marks.PVP: 61})
            assert handles(made) == {3: NodeHandle(3, 61, 19).__dict__, 2: NodeHandle(3, 61, 20).__dict__}
            assert made["branch_value"] == 1 << 4 | 1 << 22
            assert set(script_state.fitting_values(made, lawless_marks.PVP)) >= {2, 3, 5, 6}, "the recorded kinds take them"
            on[0] = False
            gone = lawless_marks.live_state(lawless_marks.PVP, made, 3, {lawless_marks.PVP: 61})
            assert not handles(gone) and gone["branch_value"] == 0 and gone["var_values"][5] is False
        with Said(ALTA_LAWLESS="1", ALTA_LAWLESS_ITEMS="1"):
            assert lawless_marks.live_state(lawless_marks.PVP, state, 3, {lawless_marks.PVP: 61}) is None
    finally:
        lawless.active = real


def test_the_title_is_announced_at_the_join():
    kept = dict(producer.ANNOUNCED)
    try:
        for word, there in (("", False), ("chat", False), ("title", True), ("1", True)):
            producer.ANNOUNCED.clear()
            with Said(ALTA_CHALLENGE_WINDOW=word):
                assert menus.announce("Somebody") == ""
            assert producer.ANNOUNCED == ({challenge_window.FILE_NUMBER: challenge_window.TEXT_FILE,
                                           challenge_window.KEY_NUMBER: challenge_window.TEXT_KEY} if there else {}), word
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED[challenge_window.KEY_NUMBER] = "something else"
        with Said(ALTA_CHALLENGE_WINDOW="title"):
            menus.announce("Somebody")
        assert producer.ANNOUNCED == {challenge_window.KEY_NUMBER: "something else"}, "a number that is taken stays"
    finally:
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED.update(kept)


def _game(name, clock, more):
    now = {**test_everything.switches(), **more}
    now.pop("ALTA_SAVE", None)                           # One has a file of its own
    game = One(name, clock, **now)
    game.join()
    game.play(seconds=8.0)
    return game


def _all_there(body, title=True):
    number, panel = body.one(challenge_window.PANEL)
    assert isinstance(panel["var_values"].get(challenge_window.TITLE), challenge_window.GameText) is title
    if not title:
        return
    assert body.one(daynight.HANDS)[1]["branch_value"] & (EYES | SAYS) == EYES | SAYS
    assert body.one(daynight.LIGHT)[1]["start_values"] == {0: 4.0}
    stats = body.one(menus.STAT_MANAGER)[1]["var_values"]
    assert set(stats) == {menu_fill.ALL_STATS, menu_fill.ALL_VALUES}
    assert 6000 in [n for n, _ in body.of(1325)] and [n for n, _ in body.of(3208)][-3:] == [6001, 6002, 6003]
    order = [row[0] for row in body.rows]
    assert order == sorted(set(order)), "every instance number once, and in order"


def test_all_together_and_a_second_join():
    faults, sizes, messages = Faults(), {}, {}
    logging.getLogger("ds").addHandler(faults)
    try:
        for name, more in (("ready_off", {}), ("ready_on", MINE)):
            with Clock() as clock, Body() as body:
                g = _game(name, clock, more)
                _all_there(body, title=bool(more))
                off = body.bits[-1]
                g.s._command("/window challenges_personal")
                g.play(seconds=1.0)
                assert g.s.panels.open == "challenges_personal"
                _all_there(body, title=bool(more))
                g.s._command("/window")
                g.s._command("/time night")
                from tests.test_lawless import inside
                x, y, z = inside(lawless.now())
                g.world.player_moved((x - 1500, y, z))
                g.play(seconds=9.0)
                assert lawless.active()
                signs = body.of(lawless_marks.PVP)
                assert bool(signs) is bool(more)
                if more:
                    (number, sign), = signs
                    assert sign["branch_value"] == lawless_marks.PVP_BITS
                    assert handles(sign) == {3: NodeHandle(3, number, 19).__dict__, 2: NodeHandle(3, number, 20).__dict__}
                if more:                                 # clothes put on: the list of attributes goes out again
                    stat = lambda: body.one(menus.STAT_MANAGER)[1]["var_values"][menu_fill.ALL_VALUES].items  # noqa: E731
                    before = stat()
                    g.s._command("/give hat_t2")
                    g.play(seconds=1.0)
                    slot = next(n for n, row in g.world.bag.slots.items() if row[1] == "hat_t2")
                    g.s.equipment.equip(slot)
                    g.play(seconds=1.0)
                    assert stat() == (g.s.equipment.protection(),) != before
                g.leave()
                g.join(place=None)
                g.play(seconds=8.0)
                _all_there(body, title=bool(more))
                sizes[name] = max(off, body.bits[-1])
                w = producer.BitWriter()
                producer.write_announced(w, producer.ANNOUNCED)
                messages[name] = w.num_bits
                g.leave()
        assert not faults.lines, faults.lines
        body_more, message_more = sizes["ready_on"] - sizes["ready_off"], messages["ready_on"] - messages["ready_off"]
        room = test_everything.DSProtocol.WORLD_MESSAGE_BITS_MAX
        assert sizes["ready_on"] < room * 2 // 3 and message_more < PER_MESSAGE, (sizes, messages, room)
        print(f"   the body's scripts {sizes['ready_off']} -> {sizes['ready_on']} bits (+{body_more}) of {room}; "
              f"in every message +{message_more} bits of announced texts")
    finally:
        logging.getLogger("ds").removeHandler(faults)


def test_the_sound_ends_with_its_part():
    """However the light goes out, the next list of the body has none of its parts: the sound is a state of part 711."""
    with TM.Heard() as heard, TM.started(**TM.REAL, ALTA_TORCH_SOUND="1", ALTA_TORCH_GLOW="1") as g:
        q = g.server.quick_slots

        def burning():
            last = next(rows for rows in reversed(heard.bodies) if any(net == daynight.HANDS for _n, net in rows))
            return any(net in (torch.PART, torch.LAMP) for _n, net in last)

        def lit():
            if not q.torch.lit:
                TM.tap(g, TM.LIGHT, 2.5)
            assert q.torch.lit and burning()
        g.say("/give torch 2", 1.0)
        for why, weapon_back in (("T", True), ("the hands cannot hold it", False), ("burned out", True)):
            lit()
            q.torch.out(why, weapon_back=weapon_back)
            g.play(seconds=1.0)
            assert not q.torch.lit and not burning(), why
        lit()
        g.server.world.hurt(1000.0, "a test")
        g.play(seconds=1.5)
        assert not burning(), "shot down"


if __name__ == "__main__":
    asked, bad = sys.argv[1:], 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not asked or any(part in name for part in asked)):
            try:
                test()
                print("ok", name, flush=True)
            except Exception:  # noqa: BLE001
                import traceback
                bad += 1
                print("FAILED", name, flush=True)
                traceback.print_exc()
    sys.exit(bool(bad))
