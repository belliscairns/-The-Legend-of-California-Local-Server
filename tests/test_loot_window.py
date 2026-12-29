"""The loot window and the sounds of chests (ds/world/loot_window.py, ALTA_LOOT_WINDOW and ALTA_LOOT_SOUNDS), in the whole server
with a stand-in game: F to the things in the backpack. Standalone: `python tests/test_loot_window.py [part of a name]`."""
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_lost_gear import CASH, ON, cash, click, go_to, names, tap  # noqa: E402
from tests.test_move_player import up                                     # noqa: E402
from tests.test_rejoin import Clock, view_call                            # noqa: E402
from tests.test_trade_play import F, Started                              # noqa: E402
from tests.test_world_start import KEPT, One, Records                     # noqa: E402
from ds import server                                                 # noqa: E402
from ds.world import events, loot as L, loot_window as LW, producer, red_message, shop_window as W, sound  # noqa: E402

BASE = {**ON, "ALTA_LOST_GEAR": "0", "ALTA_SOUNDS": "1", "ALTA_LOOT_SOUNDS": "1", "ALTA_TOWN_CHESTS": "0", "ALTA_LOOT_TIER": "1"}
MONEY = "currency_cash_dollars"
WHAT = [{"item": "stone", "count": 7, "extras": {}}, {"item": MONEY, "count": 5, "extras": {}}, {"item": "potato", "count": 2, "extras": {}}]
HOLDS = {"stone": 7, MONEY: 5, "potato": 2}


class Chests:
    """A Started server; what is told to the player, played and counted is written down; every chest rolls WHAT."""

    def __init__(self, how="1", what=WHAT, **more):
        self.g, self.what = Started(**{**BASE, "ALTA_LOOT_WINDOW": how, **more}), what

    def __enter__(self):
        self.g.__enter__()
        self.s, self.said, self.heard, self.told = self.g.server, [], [], []
        self.real = L.roll_full, red_message.say, sound.play
        L.roll_full = lambda *a, **k: [dict(row) for row in self.what]
        red_message.say = lambda text, seconds=3.0: self.said.append(text) or True

        def play(world, name, place=None, after=0.0):
            self.heard.append((name, place))
            return self.real[2](world, name, place, after)
        sound.play = play
        events.listen(lambda what, facts: self.told.append((what, facts)), "loot", "open")
        self.g.game.call(*view_call(*up(self.s.world.player.position)))      # the game says where it is: then it can be moved
        self.g.say("/clearinventory", 1.0)
        return self

    def __exit__(self, *a):
        L.roll_full, red_message.say, sound.play = self.real
        self.g.__exit__(*a)

    def chest(self, kind="chest_hideout_stash", off=900.0):
        x, y, z = self.s.world.player.position
        self.number = self.s.loot.add_box(kind, (x + off, y, z))
        return self._at()

    def sack(self, holds, found=False):
        x, y, z = self.s.world.player.position
        self.number = self.s.loot.drop(dict(holds), (x + 900, y, z))
        self.s.loot.boxes[self.number].found = found
        return self._at()

    def _at(self):
        self.box = self.s.loot.boxes[self.number]
        self.g.play(seconds=0.5)
        go_to(self.g, self.number)
        self.heard.clear(), self.said.clear(), self.told.clear()
        return self.box

    def bag(self):
        return {k: n for k, n in self.g.bag().items() if n}

    def names(self):
        return [name for name, _ in self.heard if name in LW.NAMES or name == LW.OF_KIND["chest_medium"][0]]

    def open(self):
        return W._now is not None and W._now.open

    def fine(self):
        bad = [x for x in self.g.faults.lines if "LOOT" in x or "PAGES" in x or "SHOP WINDOW" in x or "SOUND" in x or "WORLD]" in x]
        assert not bad and not self.s.world_errors, bad
        self.g.play(seconds=1.5)
        if not self.open():
            left = [t for n, t in producer.ANNOUNCED.items() if W.TEXT_FIRST <= n <= W.PAGES_LAST]
            assert not left, f"texts of a closed window are still in every message: {left}"


def full(c, room=()):
    """The backpack takes only `room`: {item: how many}."""
    give, room = c.s.giver.give, dict(room)

    def some(key, count):
        if count > room.get(key, 0):
            raise ValueError(f"the backpack has no room for {count:g} {key}")
        room[key] -= count
        return give(key, count)
    c.s.giver.give = some
    return lambda: setattr(c.s.giver, "give", give)


def test_stash_window_one_row_and_loot_and_close():
    with Chests() as c:
        before, box = cash(c.s), c.chest()
        tap(c.g)
        assert c.open() and names() == ["7 Stone", "$5.00", "2 Potato", "Loot & Close"], names()
        assert W._now.page.title() == "Hideout Stash" and box.holds == HOLDS and not c.bag() and cash(c.s) == before
        assert c.names() == ["AAE_UI_Panel_Loot_Stash_Open"] and c.heard[0][1] is None
        assert [w for w, _ in c.told] == ["open"]
        c.g.play(seconds=0.6)
        click(c.g, "7 Stone")
        c.g.play(seconds=0.5)
        assert c.bag() == {"stone": 7} and "stone" not in box.holds and names()[:-1] == ["$5.00", "2 Potato"]
        click(c.g, "Loot & Close", W.LEFT_CLICK)
        assert not c.open()
        c.g.play(seconds=2.0)
        assert c.bag() == {"stone": 7, "potato": 2} and cash(c.s) == before + 5
        assert c.number not in c.s.world.things and c.number not in c.s.loot.boxes
        assert c.names() == ["AAE_UI_Panel_Loot_Stash_Open", "AAE_UI_Panel_Loot_Chest_Small_Close", LW.TAKE_ALL], c.heard
        assert sorted((f["item"], f["count"]) for w, f in c.told if w == "loot") == [(MONEY, 5), ("potato", 2), ("stone", 7)]
        assert not c.said
        c.fine()
    print("a stash: window, one thing, Loot & Close: OK")


def test_f_again_takes_everything():
    with Chests() as c:
        c.chest("poi_main_chest")
        tap(c.g)
        assert c.open()
        c.g.play(seconds=0.5)
        tap(c.g)
        assert not c.open()
        c.g.play(seconds=2.0)
        assert c.bag() == {"stone": 7, "potato": 2} and c.number not in c.s.world.things
        assert c.names()[0] == "AAE_UI_Panel_Pack_Open"
        c.fine()
        # The F that opened it is not the F that takes everything; nor is one that is typed in the chat.
        c.chest("poi_main_chest")
        c.g.play(F, seconds=1.5), c.g.play(seconds=0.3)
        assert c.open() and c.bag() == {"stone": 7, "potato": 2}, "a long press opens it and no more"
        c.s.panels.chat.typing = True
        c.s.loot.window.key()
        assert c.open()
        c.s.panels.chat.typing = False
    print("F again: OK")


def test_the_last_row_closes_it():
    with Chests(what=WHAT[:1]) as c:
        c.chest()
        tap(c.g), c.g.play(seconds=0.6)
        click(c.g, "7 Stone")
        assert not c.open() and c.number not in c.s.world.things
        c.g.play(seconds=0.5)                                        # a new thing is in its slot a moment later (give.py)
        assert c.bag() == {"stone": 7}
        assert not c.said
        c.fine()
    print("the last thing: OK")


def test_common_chest_gives_at_once_and_shows_what_stayed():
    with Chests() as c:
        box, undo = c.chest("chest_small"), full(c, {"potato": 9})
        x, y, z = c.s.world.things[c.number].place
        tap(c.g), c.g.play(seconds=2.0)
        assert not c.open() and c.bag() == {"potato": 2} and box.holds == {"stone": 7} and not box.busy
        assert c.heard[0] == ("Play_Obj_Chest_Small_Open_Loot", (x, y, z + 50)) and LW.TAKE_ALL not in c.names(), c.heard
        assert c.said == ["Your backpack is full"], c.said
        c.heard.clear()
        tap(c.g)
        assert c.open() and names() == ["7 Stone", "Loot & Close"], "the second time: the window"
        assert c.names() == ["AAE_UI_Panel_Loot_Chest_Small_Open"]
        c.g.play(seconds=0.6)
        click(c.g, "7 Stone")
        assert c.open() and box.holds == {"stone": 7} and W._now.note == "Your backpack is full", W._now.note
        undo()
        c.g.play(seconds=0.6), tap(c.g), c.g.play(seconds=1.0)
        assert c.bag() == {"potato": 2, "stone": 7} and c.number not in c.s.world.things
        assert sum(f["count"] for w, f in c.told if w == "loot") == 14
        c.fine()
    print("a small chest: at once, then the window: OK")


def test_emptied_at_once_and_all():
    with Chests() as c:
        c.chest("chest_medium")
        tap(c.g), c.g.play(seconds=2.0)
        assert c.number not in c.s.world.things and [n for n, _ in c.heard if n in LW.NAMES] == ["Play_Obj_Chest_Medium_Loot", LW.TAKE_ALL], c.heard
        c.fine()
    with Chests("all") as c:
        c.chest("chest_medium")
        tap(c.g)
        assert c.open() and c.names() == ["AAE_UI_Panel_Loot_Chest_Medium_Open"] and not c.bag()
        c.fine()
    print("a medium chest, both ways: OK")


def test_part_of_a_heap():
    """Two stacks have room, the rest stays; nothing is doubled."""
    with Chests(what=[{"item": "stone", "count": 5000, "extras": {}}]) as c:
        most = LW._stack("stone")
        box, undo = c.chest(), full(c, {"stone": 2 * most})
        tap(c.g), c.g.play(seconds=0.5), tap(c.g), c.g.play(seconds=2.0)
        assert c.bag() == {"stone": 2 * most} and box.holds == {"stone": 5000 - 2 * most} and c.said == ["Your backpack is full"]
        assert [f["count"] for w, f in c.told if w == "loot"] == [2 * most]
        undo()
        c.fine()
    print("part of a heap: OK")


def test_sack_and_body():
    with Chests() as c:
        c.sack({"stone": 3})
        tap(c.g)
        assert c.open() and names()[0] == "3 Stone" and c.names() == ["AAE_UI_Panel_Pack_Open"]
        c.g.play(seconds=0.5), tap(c.g), c.g.play(seconds=1.0)
        assert c.bag() == {"stone": 3} and not [w for w, _ in c.told if w == "loot"], "his own things are no loot"
        box, undo = c.sack({"potato": 1}, found=True), full(c)
        tap(c.g), c.g.play(seconds=1.0)
        assert not c.open() and c.names() == ["Play_Obj_Pack_Loot"] and box.holds == {"potato": 1}
        tap(c.g)
        assert c.open(), "a body with something left"
        undo()
        c.fine()
    print("a sack, a body: OK")


def test_closed_without_taking_and_away():
    with Chests() as c:
        box = c.chest()
        tap(c.g), c.g.play(seconds=0.6)
        c.g.play(31, seconds=0.13), c.g.play(seconds=0.5)            # Escape
        assert not c.open() and box.holds == HOLDS and not c.bag() and c.names()[-1] == "AAE_UI_Panel_Loot_Chest_Small_Close"
        tap(c.g)
        assert c.open() and len([w for w, _ in c.told if w == "open"]) == 1, "opened once for the challenges"
        x, y, z = c.s.world.things[c.number].place
        assert c.s.world.move_player((x - 460, y, z))
        c.g.game.call(*view_call(*up((x - 460, y, z)))), c.g.play(seconds=0.6)
        assert not c.open() and box.holds == HOLDS and not c.bag()
        c.fine()
        go_to(c.g, c.number)
        for _ in range(4):                                           # shut and opened again at once: still one look at a time
            c.s.loot.open(c.number)
            assert c.open()
            c.s.loot.window.close()
        c.s.loot.open(c.number)
        assert sum(getattr(do, "__name__", "") == "_look" for _, _, do, *_ in c.s.world._plans) == 1
    print("Escape, and walking away: OK")


def test_gone_down_or_changed_while_open():
    with Chests() as c:
        box = c.chest()
        tap(c.g)
        assert c.open()
        c.s.loot.boxes.pop(c.number)                                 # as town_chests._hide and a camp that goes
        c.s.world.remove_thing(c.number)
        c.s.loot.window.key()
        c.g.play(seconds=0.6)
        assert not c.open() and box.holds == HOLDS and not c.bag(), "what is in it stays in it"
        box = c.chest()
        tap(c.g)
        act = next(r.row for r in W._now.rows if W.row_name(r.row) == "7 Stone").act
        c.g.say("/kill"), c.g.play(seconds=0.6)
        assert not c.open() and box.holds == HOLDS
        try:
            act()
            raise AssertionError("not while they are down")
        except ValueError:
            pass
        assert not c.bag() and box.holds == HOLDS
        c.fine()
    print("gone, down: OK")


def test_never_two_and_no_window_without_its_parts():
    with Chests() as c:
        c.chest()
        c.s.panels._show("inventory")
        c.s.loot.open(c.number), c.g.play(seconds=2.0)
        assert c.s.panels.shown == ["inventory"] and c.bag() == {"stone": 7, "potato": 2}
        c.s.panels._show(None)
    for more in ({"ALTA_WINDOW_PAGES": "0"}, {"ALTA_SHOP_WINDOW": "0"}):
        with Chests(**more) as c:
            c.chest()
            tap(c.g), c.g.play(seconds=2.0)
            assert not c.open() and c.bag() == {"stone": 7, "potato": 2}, more
    with Chests() as c:
        c.chest()
        room, W.Window._room = W.Window._room, lambda self: 0
        try:
            tap(c.g), c.g.play(seconds=2.0)
        finally:
            W.Window._room = room
        assert not c.open() and c.bag() == {"stone": 7, "potato": 2}, "no room for the rows: all at once"
    print("one window, or none: OK")


def test_locked_and_empty():
    with Chests() as c:
        box = c.chest("poi_main_chest")
        box.locked = lambda: "defeat 3 more of its guards first"
        tap(c.g)
        assert not c.open() and box.holds is None and not c.names()
        box.locked, box.stays = None, True
        tap(c.g), c.g.play(seconds=0.6), tap(c.g), c.g.play(seconds=2.0)
        assert box.holds == {} and c.number in c.s.loot.boxes
        tap(c.g)
        assert not c.open() and c.said == ["It is empty"], c.said
        c.fine()
    print("locked, and empty: OK")


def test_faults_of_the_window_stop_nothing():
    """FOUND by the checker: a fault in the window went on into the reading of the keys, and a window that failed while it opened
    stayed there empty after everything had been given."""
    with Chests() as c:
        box = c.chest()
        tap(c.g), c.g.play(seconds=0.5)

        def boom(*a):
            raise RuntimeError("the test")
        hide, W.Window.hide = W.Window.hide, boom
        try:
            c.s.loot.feed_input((), 0.0, True)
            c.s.loot.feed_input((F,), 0.0, True)
        finally:
            W.Window.hide = hide
        assert box.holds == HOLDS and not c.bag() and not box.busy, "nothing was handed over: it is all still there"
        c.g.play(seconds=0.5), tap(c.g), c.g.play(seconds=2.0)
        assert not c.open() and c.bag() == {"stone": 7, "potato": 2}
    with Chests() as c:
        c.chest()
        kind, times = type(c.s.panels), []
        show = kind._show

        def half(self, name):
            show(self, name)
            times.append(name)
            if len(times) == 1:
                raise RuntimeError("the test")
        kind._show = half
        try:
            tap(c.g), c.g.play(seconds=2.0)
        finally:
            kind._show = show
        assert not c.open() and c.bag() == {"stone": 7, "potato": 2} and c.number not in c.s.world.things, "without a window, as before"
    print("faults of the window: OK")


def test_words_about_what_stays():
    assert LW._why("the backpack has no room for 3 mushroom") == LW.FULL
    assert LW._why("the messages to the game have no room for another item").startswith("Too much is around you")
    assert LW._why("no such item: mushroom") == "This cannot be taken", "'room' is also in mushroom"
    with Chests() as c:                                              # gone right after the things came: nobody is there to be told
        box = c.chest()
        tap(c.g), c.g.play(seconds=0.5)
        c.s.loot.window.take_all()
        c.s.loot.giver = None
        c.g.play(seconds=2.0)
        assert not c.said and not box.busy and {k: n + box.holds.get(k, 0) for k, n in c.bag().items()} == {"stone": 7, "potato": 2}, (c.said, c.bag(), box.holds)
    print("the words: OK")


def test_every_box_has_its_sounds():
    known = sound.table()["names"]
    assert set(L.boxes()) == set(LW.OF_KIND), set(L.boxes()) ^ set(LW.OF_KIND)
    numbers = {name: LW.FIRST_NUMBER + n for n, name in enumerate(dict.fromkeys(LW.NAMES))}
    assert max(numbers.values()) <= 20449
    for kind, names_ in LW.OF_KIND.items():
        for name in filter(None, names_):
            assert name in known and "_Lp" not in name and name in numbers, (kind, name)
    sound.MORE.clear()
    sound.MORE.update(numbers)
    try:
        for name in numbers:
            number, thing = sound.number_of(name)
            assert (thing is None and number < LW.FIRST_NUMBER) or number == numbers[name], name
        assert not set(numbers) & set(sound._numbers), "none of the shared numbers is used up"
    finally:
        sound.MORE.clear()
    individual = [k for k, row in L.boxes().items() if row["root"] == LW.INDIVIDUAL]
    assert sorted(individual) == ["chest_hideout_stash", "invasion_dungeon_main_chest", "poi_main_chest"]
    print("the table of sounds: OK")


def test_off_nothing_changes():
    """Without the switches every record of every message is what it is when this module is not there at all."""
    def bits(**env):
        with Records() as seen, Started(**{**BASE, "ALTA_LOOT_SOUNDS": "0", "ALTA_LOOT_SEED": "4", **env}) as g:
            assert g.server.loot.window is None and not sound.MORE
            random.seed(5)
            x, y, z = g.server.world.player.position
            g.game.call(*view_call(*up((x, y, z)))), g.play(seconds=0.5)
            number = g.server.loot.add_box("chest_small", (x + 900, y, z))
            g.play(seconds=0.5), go_to(g, number), tap(g), g.play(seconds=2.0)
            assert number not in g.server.world.things
            return [rows for _, rows in seen.by.values()], g.bag()
    sound.MORE.clear()
    off = bits(ALTA_LOOT_WINDOW="0")
    joined, LW.joined = LW.joined, lambda server: None
    try:
        without = bits()
    finally:
        LW.joined = joined
    assert off == without
    print("off: OK")


def _kept(name, **env):
    """Half of it is taken, the server stops and starts, they leave with the window open and while the things come."""
    real, L.roll_full = L.roll_full, lambda *a, **k: [dict(row) for row in WHAT]
    env = {**BASE, "ALTA_LOOT_WINDOW": "1", "ALTA_LOOT": "drops", "ALTA_TRADE": "1", "ALTA_SAVE_WORLD": "1", **env}

    def all_of_it(v, number=None):
        boxes = [b.holds or {} for b in v.s.loot.boxes.values()]
        have = {}
        for holds in boxes + [{k: n} for _, k, n in (*v.world.bag.slots.values(), *v.s.giver.waiting)]:
            for k, n in holds.items():
                have[k] = have.get(k, 0) + n
        return have.get("stone", 0), have.get("potato", 0), have.get(MONEY, 0) + v.s.panels.purse.amounts.get(CASH, 0)

    def press(v, seconds=0.5):
        x, y, z = next(v.world.things[n].place for n in v.s.loot.boxes)
        v.world.move_player((x - 150, y, z))
        v.play((x - 150, y, z), 1.0)
        v.play(None, 0.13, F)
        v.play(None, seconds)
    try:
        with Clock() as clock:
            v = One(name, clock, **env)
            v.join(seconds=3.0)
            x, y, z = v.world.player.position
            start = all_of_it(v)
            v.s.loot.add_box("chest_hideout_stash", (x + 600, y + 300, z))
            press(v)
            total = tuple(a + b for a, b in zip(start, (7, 2, 5)))
            assert W._now.open and all_of_it(v) == total, (all_of_it(v), total)
            v.play(None, 0.6)
            W._now._act(next(r.row for r in W._now.rows if W.row_name(r.row) == "7 Stone"))
            v.play(None, 1.0)
            (box,) = v.s.loot.boxes.values()
            assert box.holds == {MONEY: 5, "potato": 2} and all_of_it(v) == total
            v.leave()                                                # with the window open
        with Clock() as clock:
            v = One(name, clock, **env)
            v.join(place=False, seconds=4.0)
            (box,) = v.s.loot.boxes.values()
            assert box.holds == {MONEY: 5, "potato": 2} and all_of_it(v) == total, (box.holds, all_of_it(v), total)
            press(v)
            assert W._now.open
            v.play(None, 0.6), v.play(None, 0.1, F)                  # everything, and gone before it has come
            v.leave()
            v.join(place=False, seconds=4.0)
            assert not v.s.panels.in_window and all(not b.busy for b in v.s.loot.boxes.values())
            assert all_of_it(v) == total, (all_of_it(v), total)
            if v.s.loot.boxes:
                press(v), v.play(None, 0.6), v.play(None, 0.13, F), v.play(None, 2.0)
            assert not v.s.loot.boxes and all_of_it(v) == total and v.s.world_errors == 0
            v.leave()
        with Clock() as clock:
            v = One(name, clock, **env)
            v.join(place=False, seconds=3.0)
            assert not v.s.loot.boxes and all_of_it(v) == total
            v.leave()
    finally:
        L.roll_full = real


def test_saved_and_joined_again():
    _kept("loot_window_new")
    print("stop, load, leave with it open: OK")


def test_the_same_in_a_kept_world():
    _kept("loot_window_kept", **KEPT)
    print("the same in a kept world: OK")


def test_what_it_costs():
    """Bits of the messages at rest, and with the window open."""
    def most(how, press):
        with Records() as seen, Chests(how) as c:
            c.chest()
            start = {k: len(rows) for k, (_, rows) in seen.by.items()}
            if press:
                tap(c.g)
            c.g.play(seconds=1.0)
            told = sum(48 + 8 * len(t) for t in producer.ANNOUNCED.values() if isinstance(t, str))
            return max(sum(b for b, _ in rec.values()) for k, (_, rows) in seen.by.items() for _, rec, _ in rows[start.get(k, 0):]), told
    rest_off, rest_on, opened = most("0", False), most("1", False), most("1", True)
    print(f"bits of the records and of the texts: at rest {rest_off}, with the switch {rest_on}, window open {opened}")
    assert rest_on == rest_off, "at rest it costs nothing"


def test_with_all_that_the_owner_has_on():
    text = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switches/base_switches.bat"),
                encoding="utf-8", errors="replace").read()
    env = dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', text, re.M))
    env.pop("ALTA_SAVE", None)
    usual = server.DSProtocol.WORLD_MESSAGE_BITS_MAX         # read when that file is loaded, before these settings were there
    server.DSProtocol.WORLD_MESSAGE_BITS_MAX = server.bunch_mod.SPLIT_PIECE_BITS * server.world_packets(env.get("ALTA_WORLD_PACKETS"))
    try:
        _everything(env)
    finally:
        server.DSProtocol.WORLD_MESSAGE_BITS_MAX = usual
    print("with everything on: OK")


def _everything(env):
    with Chests("1", **{**env, "ALTA_LOOT_WINDOW": "1", "ALTA_LOOT_PANEL": "0", "ALTA_LOOT_SOUNDS": "1"}) as c:
        c.chest(), c.g.play(seconds=1.0)
        have = c.bag()
        print(f"room {c.s.world.room_bits}, used {c.s.world.used_bits(wild=False)}, {W._now._room() if W._now else W.current(c.s.trade)._room()} rows")
        c.g.play(seconds=0.3), c.g.play(F, seconds=0.3), c.g.play(seconds=0.3)
        assert c.open() and names()[-1] == "Loot & Close" and "7 Stone" in names(), (names(), c.g.faults.lines[-5:])
        c.g.play(seconds=0.5), tap(c.g), c.g.play(seconds=2.5)
        assert not c.open() and c.number not in c.s.world.things
        assert c.bag().get("stone", 0) == have.get("stone", 0) + 7 and c.bag().get("potato", 0) == have.get("potato", 0) + 2
        c.fine()


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in name):
            test()
