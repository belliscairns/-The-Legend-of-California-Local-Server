"""The red line under the compass (ds/world/red_message.py, red_texts.py) and who speaks through it. Offline.
Run: PYTHONPATH=. python tests/test_red_message.py"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import chat, hud_status, producer, red_message as M, red_texts as T, sim  # noqa: E402
from ds.world.body_anim import FIRE  # noqa: E402
from ds.world.weapons import RELOAD  # noqa: E402
from tests.test_clicks import frame_number, play  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_item_moves import right_click  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

sim.load_adic(sim.DEFAULT_ADIC_PATH)
F = 25
HUD_ON = {"ALTA_HUD_STATUS": "banner", "ALTA_CHAT_MESSAGES": "0"}


def fresh():
    """The announced numbers are for as long as the server runs: each test begins as a new server does."""
    for number in [n for n in producer.ANNOUNCED if 20000 <= n <= 20099 or M.MORE_FIRST <= n <= M.MORE_LAST]:
        del producer.ANNOUNCED[number]
    for text in M._numbers:
        hud_status._numbers.pop(text, None)
    M._numbers.clear()


def banner():
    now = hud_status._now
    return next((t for t, n in hud_status._numbers.items() if n == now.active), None)


def rows(g):
    """What the body's script list is on the wire now, read back by the server's own reader (which reads no variables: they
    are left out for it; their writers are the ones every other window uses)."""
    parts = M._now.parts(3)
    bare = [(i, net, dict(st, var_values={})) for i, net, st in parts]
    r = producer.BitReader(producer.encode_ds_data([(1, 279, hud_status._shape(279)), *bare], 2).to_bytes())
    r.read_bit()
    return parts, producer.decode_ds_data(r)["instances"]


def test_the_table():
    words = [w for w, _k, _n, _p in T.ROWS]
    assert len(set(words)) == len(words) and all(hud_status.plain(w) == w for w in words)
    # more rows than numbers of the first range: a line goes on with 30000 and up, a banner with hud_status.py's, so none is left without
    fresh()
    given = [M.number_for(w, more=True) for w in words]
    assert None not in given and len(set(given)) == len(words) and all(n <= M.LAST or M.MORE_FIRST <= n <= M.MORE_LAST for n in given), given
    fresh()
    for w, key, number, _ in T.ROWS:
        assert number is None or sim.ADIC_RECORDS[number] == key, (w, key, number)
    for line, wanted in {
        "No ammunition for Lever Action Rifle in the backpack: it takes Rifle Bullet.": "Out of ammo",
        "Pickaxe not strong enough: this needs a pickaxe of tier 3.": "Pickaxe not strong enough",
        "the backpack has no room for 3 stone": "Your backpack is full",
        "there is no more space": "Your backpack is full",
        "Campfire takes 5 wood; you lack 3 wood": "You do not have the materials for that",
        "For 3 Planks you still need 6 Logs.": "You do not have the materials for that",
        "it is too steep there": "It is too steep there",
        "That costs 20 cash and you have 3 cash": "You cannot pay for that",
        "You are already at full health.": "You are already at full health",
        "Charred Meat needs Campfire or Cooking Stove": "You have to be at the right station for that",
        "Barn needs a company of tier 3 (yours is tier 1)": "Your company's tier is too low for that",
        "Storage Crate is full": "It is full", "the stack in slot 4 is full": "It is full",
        "The shop is closed, it opens at sunrise in 12 min": "The shop is closed by night",
        "you know how to make Bow already: the recipe stays in your backpack": "You know that recipe already",
        "Made 3 Planks. No room for 1 Plank: it lies at your feet.": "No room: it lies at your feet",
        "This crate belongs to this place: it stays": T.PERMISSION,
    }.items():
        assert T.words_for(line) == wanted, (line, T.words_for(line))
    for line in ("Made 2 Campfires.", "You get on Blaze.", "Bandage: +50 health over 5 s.", "The tree is down.", "Job taken: Wolves", "New job accepted! Wolves",
                 "Storage Crate: 3 wood\n  is full", "You learned to make Bow.", "You pick up: Sage.", "Chat is connected to your local server"):
        assert T.words_for(line) is None, (line, T.words_for(line))
    for line in ("slot 4 is empty", "entity 9 is not the player", "stone has nothing to do on a right click", "storage boxes are switched off (ALTA_STORAGE=1)"):
        assert T.words_for(line) == "", line
    assert T.sentence("wind up first: hold the right mouse button, or say /fish cast 80 and then a great deal more") == "Wind up first"
    assert T.sentence("x" * 80) == ""


def test_off_is_as_before():
    fresh()
    with Started(ALTA_BAG="bandage_t2*2", **HUD_ON) as g:
        s, said = g.server, []
        real, hud_status.hint = hud_status.hint, lambda text: said.append(text) or True
        try:
            for line in ("You are already at full health.", "That costs 5 cash and you have 1 cash"):
                s.panels.chat.lines.append(line)
        finally:
            hud_status.hint = real
        assert said == ["You cannot pay for that"], "only what chat.HINTS knows, as before"
        assert not M.heard("You are already at full health.") and not M.refused("it is too steep there")
        some = [(1, 279, {})]
        assert M.with_parts(some, 3) is some and not s.panels.chat.lines
        assert not [n for n in producer.ANNOUNCED if 20000 <= n <= 20099] and not g.faults.lines, g.faults.lines


def test_a_click_is_refused_and_told_when_the_window_is_closed():
    fresh()
    with Started(ALTA_BAG="bandage_t2*2,stone*3", ALTA_RED_MESSAGES="1", **HUD_ON) as g:
        s = g.server
        key = next(k for _e, k, _c in s.world.bag.slots.values() if k.startswith("bandage"))
        from ds.world import healing
        assert healing.kind(key) == "bandage"
        g.play(15), g.play()
        opened = s.panels.open
        s.panels.open = opened or "inventory"
        assert play(s, g.game, g.clock, shots=[(1, right_click(1, frame_number(s), 0))]) == []
        assert banner() is None and M._now.held, "behind the window nobody would read it"
        s.panels.open = None
        g.play(seconds=0.5)
        assert banner() == "You are already at full health", banner()
        g.play(seconds=6.0)
        assert banner() is None
        g.play(seconds=1.0)
        assert not [n for n in producer.ANNOUNCED if 20000 <= n <= 20099], "nothing stays announced"
        assert not g.faults.lines, g.faults.lines


def test_the_trigger():
    """No rounds anywhere: the words. Rounds in the backpack: the gun is loaded, when ALTA_EMPTY_RELOAD is on."""
    for switch in ("0", "1"):
        fresh()
        with Started(ALTA_BAG="stone*3,pistol_single_action*1", ALTA_AMMO="1", ALTA_WEAPON_ITEM="1", ALTA_RED_MESSAGES="1",
                     ALTA_WEAPON="", ALTA_EMPTY_RELOAD=switch, **HUD_ON) as g:
            s = g.server
            bag, anim = s.world.bag, s.body_anim
            assert s.item_moves._try("PrimaryAction", lambda: s.item_moves.use(bag, 1))
            g.play(seconds=1.5)
            assert anim.rounds[anim.slot] == 0
            g.play(FIRE, seconds=0.15)
            assert banner() == "Out of ammo", (banner(), g.faults.lines)
            shown = hud_status._now.shown
            g.play(), g.play(FIRE, seconds=0.15)
            assert hud_status._now.shown == shown, "the same words are up already"
            g.play(seconds=5.0)
            g.play(RELOAD, seconds=0.15)
            assert banner() == "Out of ammo" and not anim.reload, "and the reload key says the same"
            g.say("/give ammo_pistol_tier3 4", 2.0)
            g.play(seconds=6.0)
            g.play(FIRE, seconds=0.15)
            assert bool(anim.reload) == (switch == "1") and banner() is None and not anim.shots
            g.play(seconds=6.0)
            assert anim.rounds[anim.slot] == (4 if switch == "1" else 0)
            assert not g.faults.lines, g.faults.lines


def test_a_refusal_without_a_row_says_its_own_sentence():
    fresh()
    with Started(ALTA_RED_MESSAGES="1", **HUD_ON) as g:
        for why, words in {"wooden_bow does not fit your hands": "Wooden bow does not fit your hands",
                           "you finished a job today; the next one after sunrise, in 4 min": "One job a day: come back after sunrise"}.items():
            assert M.refused(ValueError(why)) and banner() == words, banner()
        assert not M.refused("slot 4 is empty") and not g.faults.lines


def test_f_at_a_shut_shop_and_a_drag_that_does_not_go():
    """Two whole ways: the key F to the words, and a move in the backpack to the words."""
    fresh()
    with Started(ALTA_BAG="stone*3,potato*5", ALTA_RED_MESSAGES="1", **HUD_ON) as g:
        s = g.server
        from ds.world.item_moves import Refused
        def full():
            raise Refused("there is no more space")
        assert not s.item_moves._try("Move", full) and banner() == "Your backpack is full"
        g.play(seconds=6.0)
        s.trade.shops.near, s.trade.shops.closed = lambda: 1, lambda n: "the shop is closed, it opens at sunrise in 5 min"
        g.play(F, seconds=0.15)
        assert banner() == "The shop is closed by night", (banner(), g.faults.lines)
        assert not g.faults.lines, g.faults.lines


def test_the_warning_of_the_tools():
    fresh()
    from ds.world import hud_track
    with Started(ALTA_RED_MESSAGES="1", ALTA_HUD_TRACK="area", **HUD_ON):
        assert hud_track.say_warning("Pickaxe not strong enough") and banner() == "Pickaxe not strong enough"


def test_everybody_may_call_say():
    fresh()
    with Started(ALTA_RED_MESSAGES="1", **HUD_ON) as g:
        assert M.say("Recipes cannot be learned while they are lawless") and M.say("Recipes cannot be learned while they are lawless")
        assert banner() == "Recipes cannot be learned while they are lawless" and hud_status._now.shown == 1
        assert M.say("") is False and M.say(None) is False
        before = dict(hud_status._numbers)
        for n in range(60):
            g.clock.now += 0.1
            M.say(f"Text {n}")
        assert max(M._numbers.values()) <= M.LAST, "49 of our own, the rest out of hud_status.py's"
        assert all(before[t] == hud_status._numbers[t] for t in before)
        for text in [t for t in hud_status._numbers if t.startswith("Text ")]:
            producer.ANNOUNCED.pop(hud_status._numbers.pop(text), None)


# --- the game's own line -----------------------------------------------------------------------------------------------
class Read:
    """The game's reader of the list (1472c9190 and the generic delta behind it), written down a second time."""

    def __init__(self, bits):
        self.bits, self.at, self.noes = bits, 0, None

    def bit(self):
        self.at += 1
        return self.bits[self.at - 1]

    def raw(self, n):
        return sum(self.bit() << i for i in range(n))

    def tag(self):
        return struct.pack(">I", self.raw(32)).decode()

    def small(self):                                     # 146f1e930
        if not self.bit():
            sign, n = self.bit(), 4
        elif not self.bit():
            sign, n = self.bit(), 8
        elif self.bit():
            return 0
        else:
            sign, n = self.bit(), 32
        return -self.raw(n) if sign else self.raw(n)

    def ask(self):                                       # 149e91dd0
        if self.noes is None:
            r = producer.BitReader(b"")
            r.read_bit, r.read_bits = self.bit, self.raw
            self.noes = producer._read_run(r)
        if self.noes:
            self.noes -= 1
            return False
        self.noes = None
        return True

    def text(self):
        if not self.ask():
            return ""
        assert self.tag() == "Str " and self.bit() == 1 and self.bit() == 0
        return "".join(chr(self.raw(16)) for _ in range(self.raw(8)))

    def number(self):
        if not self.ask():
            return 0.0
        assert self.tag() == "Prim"
        assert self.bit() == 0                           # 149e8e580: 32 bits as they are
        return struct.unpack("<f", struct.pack("<I", self.raw(32)))[0]

    def copies(self):
        out, instance = [], 0
        while self.bit():
            instance += self.small()
            assert self.bit() == 1
            self.noes = None
            assert self.ask() and self.ask() and self.ask()          # the struct, element 0, Value
            assert self.ask() and self.ask() and self.tag() == "DStc"
            self.type = [self.bit() for _ in range(3)], self.bit(), self.bit(), self.bit(), self.raw(16)
            words = (self.text(), self.text(), self.ask()) if self.ask() else None
            assert not self.ask()                                    # ServerText
            assert self.ask() and self.ask() and self.tag() == "DSAs"
            asset = self.raw(32) | self.raw(32) << 32
            assert not self.ask()                                    # StyleOverride
            one = self.number()
            assert not any(self.ask() for _ in range(4)) and self.ask()
            out.append((instance, words, asset, one))
        return out


def test_the_games_line_on_the_wire():
    fresh()
    assert M.fits() == ""
    with Started(ALTA_RED_LINE="own", ALTA_RED_MESSAGES="1", **HUD_ON) as g:
        s, now = g.server, M._now
        parts, back = rows(g)
        assert [p[:2] for p in parts] == [(M.ON_BODY, M.ROOT)] and back[-1]["script"] == M.ROOT
        rest = producer.encode_ds_payload(parts, 2).num_bits
        assert M.say(T.PERMISSION) and M.say("Out of ammo") and banner() is None
        assert [(x.key, x.number) for x in now.lines] == [("STU_Permissions.NoPermission", 4), ("", M._numbers["Out of ammo"])]
        assert producer.ANNOUNCED[M.FILE_NUMBER] == "Content" and producer.ANNOUNCED[now.lines[1].number] == "Out of ammo"
        parts, back = rows(g)
        assert [(p[0], p[1]) for p in parts] == [(1940, 659), (1941, 994), (1942, 994)]
        assert [i["parent"] for i in back[-2:]] == [1940, 1940] and set(back[-3]["custom_data"]) == {M.EACH_STATE}
        told = Read(back[-3]["custom_data"][M.EACH_STATE]).copies()
        error = sim.ADIC_RECORDS[M.ERROR]
        assert told == [(1941, ("Content", "STU_Permissions.NoPermission", False), error, 1.0),
                        (1942, ("", "Out of ammo", False), error, 2.0)], told
        two = producer.encode_ds_payload(parts, 2).num_bits
        print(f"  659 at rest: {rest} bits; with one line {M.cost(now.lines[:1])} / {M.cost(now.lines[1:])}, with two {two}")
        assert M.say("It is full") and [x.text for x in now.lines] == ["Out of ammo", "It is full"], "two at most"
        g.play(seconds=2.0)
        assert M.say("It is full") and [(x.text, x.instance) for x in now.lines] == [("Out of ammo", 1942), ("It is full", 1943)], \
            "READ DR_SystemMessageHandler: the same text that stands there already is no new message"
        g.play(seconds=15.0)
        assert not now.lines and not [n for n in producer.ANNOUNCED if 20000 <= n <= 20099]
        assert not g.faults.lines, g.faults.lines


def test_the_steps():
    fresh()
    with Started(ALTA_RED_LINE="root", ALTA_RED_LINE_TEST="1", **HUD_ON) as g:
        g.play(seconds=1.5)
        assert not M._now.lines and banner() == T.PERMISSION and len(M._now.parts(3)) == 1
        assert not g.faults.lines, g.faults.lines
    fresh()
    with Started(ALTA_RED_LINE="line", ALTA_RED_LINE_TEST="1", **HUD_ON) as g:
        g.play(seconds=1.5)
        assert [x.text for x in M._now.lines] == [T.PERMISSION] and banner() is None
        g.play(seconds=5.0)
        assert banner() == "Out of ammo", "no word of the game's dictionary: the banner still"
        assert not g.faults.lines, g.faults.lines


def test_the_numbers_go_round_and_no_room_means_later():
    fresh()
    with Started(ALTA_RED_LINE="own", **HUD_ON) as g:
        now = M._now
        now.count = M.ONE_LAST - M.ONE_FIRST                         # the last number, then the first again
        assert M.say("One") and M.say("Two")
        parts, back = rows(g)
        assert [p[0] for p in parts] == [1940, 1941, 1989]
        assert [i for i, *_ in Read(back[-3]["custom_data"][2]).copies()] == [1941, 1989], "they go up in the list"
        used = g.server.world.used_bits()
        g.server.world.room_bits = used + 100
        assert M.say("Three") and banner() is None and [x.text for x in now.lines] == ["One", "Two"], "the owner's notes 33 and 47"
        assert not g.faults.lines, g.faults.lines


def test_what_the_checker_found():
    """Sentences that had the wrong words, a second number for a text of hud_status, a line that was a banner before."""
    for line, wanted in {
        "a door needs a wall with a hole for it": None,
        "The outpost is lost: nobody trades there for an hour": None,
        "Lawless fuel does not go into your own station": None,
        "No more Rifle Bullet in the backpack. Lever Action Rifle still holds 3: another kind goes in when it is empty.": None,
        "No more Rifle Bullet in the backpack.": "Out of ammo",
        "coal does not go into Campfire: it takes wood": "It does not go there",
        "12 wood is lost: the backpack has no slot": "Your backpack could not take all of it",
        "Charred Meat needs a Campfire near you": "You have to be at the right station for that",
    }.items():
        assert T.words_for(line) == wanted, (line, T.words_for(line))
    assert T.sentence("a door needs a wall with a hole for it") == "A door needs a wall with a hole for it"
    assert T.sentence("No more Rifle Bullet in the backpack. Lever Action Rifle still holds 3: another kind goes in when it is empty.") \
        == "No more Rifle Bullet in the backpack"
    fresh()
    with Started(ALTA_RED_MESSAGES="1", **HUD_ON) as g:
        assert hud_status.hint("A word of the hud")                  # it has a number of hud_status now
        g.play(seconds=0.5)
        assert M.refused("a word of the hud") and banner() == "A word of the hud"
        g.play(seconds=9.0)
        assert "A word of the hud" not in M._numbers and "A word of the hud" not in producer.ANNOUNCED.values(), "no second number stays"
        assert not g.faults.lines, g.faults.lines
    fresh()
    with Started(ALTA_RED_LINE="own", **HUD_ON) as g:
        room, g.server.world.room_bits = g.server.world.room_bits, g.server.world.used_bits()
        assert M.say("Three") and banner() is None and not M._now.lines
        g.play(seconds=9.0)
        g.server.world.room_bits = room
        assert M.say("Three") and M._now.lines
        for _ in range(12):
            g.play(seconds=0.5)
            g.server.panels.version += 1
            assert M._now.lines[0].announced(), "the line still names it"
        assert not g.faults.lines, g.faults.lines


def test_with_everything_and_a_second_join():
    fresh()
    with Started(**{**switches(), "ALTA_RED_MESSAGES": "1", "ALTA_RED_LINE": "own", "ALTA_EMPTY_RELOAD": "1", "ALTA_PICKUP_MORE": "1"}) as g:
        s = g.server
        g.play(seconds=3.0)
        sent, real = [], producer.encode_ds_data
        first = M._now
        assert M.say("Out of ammo")
        g.play(seconds=1.0)
        assert not g.faults.lines, g.faults.lines
        from ds.world import red_message
        red_message.joined(s)
        assert M._now is not first and not first.lines and not M._now.lines and not first.say("Late", 3.0)
        g.play(seconds=9.0)
        assert not g.faults.lines, g.faults.lines


def test_asked_for_again_is_just_said():
    """just_said() is what keeps a general "that does not go" from taking the reason's place. A reason asked for again while its line is new
    makes no new line and did not count, so the second press of a key got the general line (the owner's run, 23:28:21.324 and .631)."""
    fresh()
    with Started(ALTA_RED_MESSAGES="1", ALTA_RED_LINE="own", **HUD_ON) as g:
        assert not M.just_said()
        assert M.refused("it is too steep there") and M.just_said()
        g.play(seconds=0.3)
        assert not M.just_said(), "a moment later nothing was said"
        assert M.refused("it is too steep there") and M.just_said(), "the same reason again within the second: no new line, but told"
        assert len(M._now.lines) == 1 and M._now.shown == 1
        g.play(seconds=1.5)
        assert not M.just_said()
        assert M.refused("it is too steep there") and M.just_said() and M._now.shown == 1, "it stands there still"
        g.play(seconds=0.3)
        assert M.refused("it is too steep there")
        M.take_back("It is too steep there")
        assert not M.just_said() and not M._now.lines, "what is taken back was not said"
        os.environ["ALTA_RED_MESSAGES"] = "0"
        assert not M.refused("it is too steep there") and not M.just_said()
        assert not g.faults.lines, g.faults.lines


def test_more_numbers_for_the_picked_up_list():
    from ds.world import pickup as K
    kept, old = dict(K._numbers), os.environ.pop(K.MORE, None)
    K._numbers.clear()
    try:
        last = K.LAST - K.FIRST_RECIPE + 1
        got = [K._number(10 ** 12 + n, K.FIRST_RECIPE, K.LAST) for n in range(last + 1)]
        assert got[:-1] == list(range(K.FIRST_RECIPE, K.LAST + 1)) and got[-1] is None
        os.environ[K.MORE] = "1"
        assert [K._number(10 ** 13 + n, K.FIRST_RECIPE, K.LAST) for n in range(51)] == [*range(20050, 20100), None]
        assert K._number(10 ** 14, K.FIRST, K.FIRST_RECIPE - 1) == K.FIRST, "a sound keeps to its own"
    finally:
        os.environ.pop(K.MORE, None)
        for number in K._numbers.values():
            producer.ANNOUNCED.pop(number, None)
        K._numbers.clear(), K._numbers.update(kept)
        if old is not None:
            os.environ[K.MORE] = old


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (len(sys.argv) < 2 or sys.argv[1] in name):
            test()
            print("ok", name, flush=True)
