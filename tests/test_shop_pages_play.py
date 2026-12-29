"""The pages of the shop's window in the whole server (ALTA_WINDOW_PAGES), with every switch of run_everything.bat and a stand-in
for the game: F is a tap of 0.13 s, clicks come as the game's own messages. Nothing here opens a port or writes the save.
Standalone: `python tests/test_shop_pages_play.py [name]`."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import chat, hud_status, producer, shop_pages as P, shop_window as W, storage, upgrades  # noqa: E402
from ds.world.panels import ESCAPE  # noqa: E402
from ds.world.purse import CURRENCY  # noqa: E402
from ds.world.trade import data, name_of  # noqa: E402
from tests.test_clicks import one_shot  # noqa: E402
from tests.test_everything import switches  # noqa: E402  (also sets the size of a message)
from tests.test_rejoin import prod_of  # noqa: E402
from tests.test_trade_play import CASH, COINS, F, Started  # noqa: E402

BODY = 3


class Game(Started):
    """A player who taps, clicks and reads the window."""

    def __init__(self, **more):
        super().__init__(**{**switches(), "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_SMALL_GAME": "0", "ALTA_BEACH": "0",
                            "ALTA_STICKS": "0", "ALTA_SPAWNS": "stable_vendor+@3000,0,0,180", **more})
        self.shot, self.biggest = 0, 0

    def __enter__(self):
        self.written, self.real = {}, W.state_of         # script -> the last state shop_window gave the game

        def spy(netid, *a):
            made = self.real(netid, *a)
            if made is not None:
                self.written[netid] = made
            return made
        W.state_of = spy
        super().__enter__()
        self.play(seconds=2.0)
        s = self.server
        self.keeper = next(n for n in s.world.things if s.trade.shops.keeper(n))
        self.bare()
        return self

    def __exit__(self, *_):
        W.state_of = self.real
        super().__exit__(*_)

    def sent(self):
        """The window's five scripts were really written, open, with the heading and the rows the player should see."""
        ours, w = self.written, self.window
        assert set(ours) >= {W.VENDOR, W.UI, W.IFACE, W.GROUP, W.ROW}, sorted(ours)
        root = ours[W.VENDOR]
        assert root["branch_value"] & W.V_AVAILABLE and root["var_values"][W.V_INTERACTORS].items[0].entity_id == BODY
        view = w.view()
        assert ours[W.UI]["var_values"][W.U_TITLE].number == w.title
        group = ours[W.GROUP]["var_values"]
        assert group[W.G_LIST].values[W.GR_TITLE].number == (view[4] if len(view) > 4 else w.title)
        assert len(group[W.G_INDICES].items) == len(w.rows)

    def bare(self):
        """An empty backpack, as after /clearinventory."""
        self.say("/clearinventory", 5.0)
        return self

    def give(self, key, count=1):
        self.server.giver.give(key, float(count))
        self.play(seconds=1.0)

    def stand_at(self, number):
        s = self.server
        x, y, z = s.world.things[number].place
        s.world.player.position = (x - 200, y, z)
        s.trade.yaw = s.commands.yaw = 0.0
        self.play(seconds=0.2)
        s.world.player.position = (x - 200, y, z)

    def tap(self):
        self.play(F, seconds=0.13)
        self.play(seconds=0.6)

    def up(self, key):
        """Puts one up in front of the player, a place of its own for each. -> its number."""
        s = self.server
        self.places = getattr(self, "places", 0) + 1
        x, y, z = s.world.things[self.keeper].place
        s.world.player.position = (x - 1500 - 600 * self.places, y, z)
        s.trade.yaw = s.commands.yaw = 0.0
        before = set(s.trade.placing.up)
        s.trade.placing.land = None                      # the ground of this place is not what is tested
        s.trade.placing.spot = lambda *a, **k: (s.world.player.position[0] + 200.0, y, z)
        s.trade.placing.put_up(key)
        number, = set(s.trade.placing.up) - before
        self.play(seconds=0.5)
        return number

    window = property(lambda self: W._now)

    def rows(self):
        """The rows as the game has them: the announced texts of the numbers in the scripts' state."""
        w = self.window
        assert w.open, "the window is closed"
        self.sent()
        out = []
        for shown in w.rows:
            assert producer.ANNOUNCED[shown.number], shown.number
            out.append(producer.ANNOUNCED[shown.number])
        return out

    def click(self, name, event=W.RIGHT_CLICK, wait=0.8):
        """A click on the first row that begins so, as the game reports it."""
        rows = self.rows()
        at = next((n for n, r in enumerate(rows) if r.startswith(name)), None)
        assert at is not None, (name, rows)
        self.report(W._parts["rows"][at], W.R_ROW, event, wait)

    def report(self, instance, state, event, wait=0.8):
        from tests.test_clicks import frame_number
        self.shot += 1
        number = prod_of(self.server, self.game).oneshot_ack + 1
        shot = one_shot(number, frame_number(self.server), (BODY, instance, state, event))
        left = self.play(shots=[(number, shot)], seconds=wait)
        assert not left, "the server did not confirm the click"

    def money(self, which):
        return self.server.panels.purse.amounts.get(which, 0.0)

    def heading(self):
        return self.window.note

    def fine(self):
        s = self.server
        lines = [x for x in self.faults.lines if not x.startswith("[PARTY] no frame: the join brought no name")]    # the stand-in has none
        assert not s.world_errors and not s.errors and not lines, (s.world_errors, s.errors, lines)
        assert self.written.get(W.VENDOR), "the shop's main script was never written"


def test_selling():
    with Game() as g:
        s = g.server
        g.give("stone", 50), g.give("wood", 20) if "wood" in data()["prices"] else None
        g.stand_at(g.keeper), g.tap()
        assert s.panels.open == "shop" and "Sell your things >" in g.rows(), (s.panels.open, g.faults.lines)
        g.click("Sell your things", W.LEFT_CLICK)
        assert "50 Stone" in g.rows(), g.rows()
        assert producer.ANNOUNCED[g.window.view()[4]] == "Right click: sell"
        g.click("50 Stone", W.LEFT_CLICK)
        assert g.bag().get("stone") == 50, "a left click only chooses"
        coins = g.money(COINS)
        g.report(W._parts[W.IFACE], W.I_MAIN, W.BUY_BUTTON)
        assert "stone" not in g.bag() and g.money(COINS) == round(coins + 50 * data()["prices"]["stone"]["sell"], 2)
        g.report(W._parts[W.IFACE], W.I_MAIN, W.BUY_BUTTON)
        assert g.money(COINS) == round(coins + 50 * data()["prices"]["stone"]["sell"], 2), "nothing is chosen any more"
        assert "Buy back 50 Stone" in g.rows(), g.rows()
        g.click("Buy back 50 Stone")
        g.play(seconds=1.0)
        assert g.bag().get("stone") == 50 and g.money(COINS) == coins
        slot = next(n for n, (_, k, _c) in s.world.bag.slots.items() if k == "stone")
        s.world.bag.locked.add(slot)
        g.click("< Back to the shop"), g.click("Sell your things")
        assert not [r for r in g.rows() if "Stone" in r], "what is locked is not offered"
        s.world.bag.locked.clear()
        g.play(ESCAPE), g.play()
        assert s.panels.open is None
        g.play(seconds=1.5)
        assert not [n for n in producer.ANNOUNCED if W.TEXT_FIRST <= n <= W.PAGES_LAST], "closed: no text is told any more"
        g.fine()
    print("selling, the button, buying back, a locked thing, Escape: OK")


def test_double_click_and_refusals():
    with Game() as g:
        s = g.server
        g.give("stone", 5), g.give("animal_fat", 5)
        g.stand_at(g.keeper), g.tap()
        g.click("Sell your things")
        first = g.rows()[0]
        g.click(first, wait=0.15)
        had = g.bag()
        g.click(g.rows()[0], wait=0.15)
        assert g.bag() == had, "the second half of a double click sells nothing else"
        g.play(seconds=0.6)
        g.click("< Back to the shop")
        for which in (CASH, COINS):
            s.panels.purse.amounts[which] = 0.0
        good = g.rows()[0]
        g.click(good)
        assert g.heading() and g.bag() == had, (g.heading(), good)
        view = g.window.view()
        assert len(view) == 5 and producer.ANNOUNCED[view[4]] == g.heading(), "the game is told why not"
        g.click(good, W.LEFT_CLICK)
        assert not g.heading() and len(g.window.view()) == 4, "the shop's title is back"
        for number in range(1):
            s.world.move_thing(g.keeper, (s.world.player.position[0] + 5000, *s.world.player.position[1:]))
        g.play(seconds=1.5)
        assert s.panels.open is None, "he is too far away"
        g.fine()
    print("a double click, no money, walking away: OK")


def test_box():
    with Game() as g:
        s = g.server
        box = g.up("storage_box_common_t1")
        store = storage.of(s.trade)
        g.give("stone", 30)
        g.stand_at(box), g.tap()
        assert g.rows() == ["It is empty", "Put something in (0 of 18 used) >"], g.rows()
        g.click("Put something in")
        g.click("30 Stone")
        assert store.box(box).items() == {"stone": 30} and "stone" not in g.bag(), (store.box(box).items(), g.bag())
        assert g.rows()[0] == "You have nothing for it", g.rows()
        g.click("< Back")
        g.click("30 Stone")
        g.play(seconds=1.0)
        assert g.bag().get("stone") == 30 and not store.box(box).slots
        # stacks spread over several slots, and one of them in the hand
        axes = [g.give("axe_t1") for _ in range(3)]
        slots = [(n, e) for n, (e, k, _) in s.world.bag.slots.items() if k == "axe_t1"]
        assert len(slots) == 3, (axes, s.world.bag.slots)
        real = s.world.bag.in_hands
        s.world.bag.in_hands = lambda: [*real(), slots[0][1]]
        g.click("Put something in"), g.click("2 ")
        assert store.box(box).count("axe_t1") == 2 and slots[0][0] in s.world.bag.slots, "the one in the hand stays there"
        s.world.bag.in_hands = real
        # a full backpack: what has no room stays in the box, nothing on the ground
        for key in [k for k in data()["prices"] if k.startswith("crafting_recipe_")][:40]:
            try:
                g.server.giver.give(key, 1.0)
            except ValueError:
                break
        g.play(seconds=1.5)
        size = s.world.bag.kind["slot_count"]
        assert len(s.world.bag.slots) == size, (len(s.world.bag.slots), size)
        g.click("< Back")
        things, had = len(s.world.things), g.bag()
        g.click("2 ")
        assert g.bag() == had and store.box(box).count("axe_t1") == 2 and len(s.world.things) == things
        assert g.heading() == "Your backpack has no room for it", g.heading()
        assert not [x for x in g.faults.lines if "rows only" in x], g.faults.lines
        # it goes while its page is open
        s.world.remove_thing(box)
        g.click("2 ")
        g.play(seconds=1.2)
        assert s.panels.open is None
        lines = [x for x in g.faults.lines if "could not be done" not in x and "could not be read" not in x]
        assert not lines and not s.errors and not s.world_errors, lines
    print("a box: in, out, the one in the hand, a full backpack, gone while open: OK")


def test_bin_and_pantry():
    with Game() as g:
        s = g.server
        pantry = g.up("storage_cabinet_remote_pantry")
        g.stand_at(pantry), g.tap()
        assert g.rows() == ["Put up a storage cabinet or crate first"], g.rows()
        g.play(ESCAPE), g.play()
        crate = g.up("storage_crate")
        g.give("stone", 10)
        g.stand_at(pantry), g.tap()
        g.click("Put something in (0 of 70 used)"), g.click("10 Stone")
        assert storage.of(s.trade).box(crate).items() == {"stone": 10}
        g.play(ESCAPE), g.play()
        ship = g.up("shipping_bin")
        g.give("stone", 40)
        g.stand_at(ship), g.tap()
        g.click("Put something in"), g.click("40 Stone"), g.click("< Back")
        coins = g.money(COINS)
        g.click("Ship it all")
        assert g.money(COINS) == round(coins + 40 * data()["prices"]["stone"]["sell"], 2)
        assert not storage.of(s.trade).box(ship).slots and g.rows()[0] == "It is empty"
        g.fine()
    print("a pantry without and with a cabinet, the shipping bin: OK")


def test_stations():
    with Game() as g:
        s = g.server
        for key in upgrades.data():
            number = g.up(key)
            g.stand_at(number), g.tap()
            part, rows = s.trade.upgrades, upgrades.data()[key]
            assert g.window.page.title() == name_of(key), key
            first = rows[0]["title"].partition(" (")[0]
            assert g.rows()[0] == first and len([r for r in g.rows() if "(you have " in r]) == len(rows[0]["costs"]), g.rows()
            g.click(first)
            assert part.level(number) == 0 and g.heading(), "without the materials"
            for keys, count in rows[0]["costs"]:
                g.give(keys if isinstance(keys, str) else keys[0], count)
            before = g.bag()
            g.click(first)
            assert part.level(number) == 1, (key, g.heading(), g.bag())
            for keys, count in rows[0]["costs"]:
                one = keys if isinstance(keys, str) else keys[0]
                assert before[one] - g.bag().get(one, 0) == count
            assert g.rows()[0] == rows[1]["title"].partition(" (")[0]
            part.levels[number] = len(rows)
            g.window.fill(), g.play()
            assert g.rows() == [f"All {len(rows)} upgrades are bought"]
            g.play(ESCAPE), g.play()
            s.trade.placing.take(number)
            g.bare()
        g.fine()
    print("the eight stations: OK")


def test_jobs():
    with Game() as g:
        s = g.server
        g.stand_at(g.keeper), g.tap(), g.click("Jobs here", W.LEFT_CLICK)
        jobs = s.jobs
        offered = jobs.offered(*g.window.page.giver())
        assert len(offered) >= 3 and g.rows()[-1] == "< Back to the shop", g.rows()
        g.click(offered[0].title)
        assert g.rows()[0] == "Take this job" and jobs.current is None
        g.click("Take this job")
        assert jobs.current is offered[0] and "Give this job up >" in g.rows(), (g.rows(), g.heading())
        g.click("< Back"), g.click(offered[1].title)
        g.click("Give up yours and take this one")
        assert jobs.current is offered[1]
        g.click("Give this job up"), g.click("< No, keep it")
        assert jobs.current is offered[1]
        g.click("Give this job up"), g.click("Yes, give this job up")
        assert jobs.current is None and any(r.startswith(offered[1].title) for r in g.rows()), g.rows()
        # finished: a rest until sunrise
        g.click(offered[0].title), g.click("Take this job")
        job = jobs.current
        job.done = job.count - 1
        from ds.world import events
        who = next(k for k in __import__("ds.world.spawns", fromlist=["x"]).RECIPES if job.target in __import__(
            "ds.world.jobs", fromlist=["x"]).kinds_of(k))
        os.environ["ALTA_JOBS_NIGHT"] = "0"
        events.tell("kill", who=who, kind="", place=job.middle, number=None)
        assert jobs.current is None and jobs.resting()
        g.click("< Back")
        assert g.rows()[0].startswith("One job a day") and not [r for r in g.rows() if r.startswith("Yours")], g.rows()
        rest = jobs.offered(*g.window.page.giver())
        g.click(rest[0].title)
        assert g.rows()[0].startswith("One job a day") and "Take this job" not in g.rows()
        jobs.rest_until = -1
        g.window.fill()
        jobs.offers.clear()                              # sunrise while the page is read
        g.click("Take this job")
        assert jobs.current is None and g.heading() == "This job is not offered any more", g.heading()
        g.fine()
    print("jobs: read, take, swap, give up, rest, a new list meanwhile: OK")


def test_full_messages():
    """Twelve rows with the longest names and a full backpack: does every message go out whole?"""
    with Game() as g:
        s = g.server
        for key in [k for k in data()["prices"] if k.startswith("crafting_recipe_")][:60]:
            try:
                s.giver.give(key, 1.0)
            except ValueError:
                break
        g.play(seconds=2.0)
        g.stand_at(g.keeper), g.tap()

        class Long(P.Page):
            def title(self):
                return "T" * 60

            def lines(self):
                return [P.Line(f"{n:02} " + "W" * 60, 1234.56) for n in range(30)]
        g.window.turn(Long(g.window, g.keeper))
        g.window._say("n" * 80, done=False)
        g.window.fill()
        prod, sizes = prod_of(s, g.game), []
        real = prod.produce_frame_bits

        def spy(*a, **k):
            out = real(*a, **k)
            sizes.append((out[0] if isinstance(out, tuple) else out).num_bits)
            return out
        prod.produce_frame_bits = spy
        g.play(seconds=2.0)
        assert len(g.rows()) == 12, len(g.rows())
        print("  room", s.world.room_bits, "used", s.world.used_bits(), "rows", g.window._room(), "largest message", max(sizes), "of",
              s.WORLD_MESSAGE_BITS_MAX, "slots", len(s.world.bag.slots))
        assert max(sizes) < s.WORLD_MESSAGE_BITS_MAX
        # less and less room
        room = s.world.room_bits
        for rows in (6, 3, 1, 0):
            g.window.note = ""
            s.world.room_bits = s.world.used_bits(wild=False) + W.FRAME_ROOM + 800 + rows * (W.ROW_ROOM + 64) + 10
            g.window.fill()
            assert len(g.window.rows) == rows, (rows, len(g.window.rows))
            assert bool(g.window.note) == (rows < 3)
        s.world.room_bits = room
        g.faults.lines[:] = [x for x in g.faults.lines if "rows only" not in x]
        g.fine()
    print("the longest rows and a full backpack: OK")


def test_town_chest_is_loot():
    with Game(ALTA_LOOT="chest_small@700,-500") as g:
        s = g.server
        number, opened = next(iter(s.loot.boxes)), []
        box = g.up("storage_box_common_t1")              # one of the player's own stands right beside it
        real, s.loot.open = s.loot.open, lambda n: (opened.append(n), real(n))[1]
        g.stand_at(number)
        x, y, z = s.world.things[number].place
        s.world.move_thing(box, (x + 60, y, z))
        g.tap()
        if s.panels.open:                                # ALTA_LOOT_WINDOW: the chest's own contents, the next F takes them
            assert g.window.page is not None and "Loot & Close" in " ".join(g.rows()), g.rows()
            g.tap()
        assert opened == [number] and s.panels.open is None, (opened, s.panels.open)
        g.fine()
    print("a chest is loot, not a page: OK")


def test_rejoin_keeps_the_window_working():
    from tests.test_rejoin import Game as Client
    with Game() as g:
        s = g.server
        g.stand_at(g.keeper), g.tap(), g.click("Sell your things")
        assert g.window.open and g.window.page is not None
        trade = s.trade
        g.game.leave()                                   # with the window open
        g.game = Client(s, 50002).join()
        g.play(seconds=2.0)
        assert s.trade is trade, "ALTA_WORLD_START: the same world and shops"
        g.keeper = next(n for n in s.world.things if s.trade.shops.keeper(n))
        g.stand_at(g.keeper), g.tap()
        assert s.panels.open == "shop" and g.window.page is None and "Sell your things >" in g.rows(), (s.panels.open, g.faults.lines)
        g.fine()
    print("a second join: the window opens again: OK")


def test_with_the_wild_land_around():
    """With the animals, camps and pickups of run_everything.bat: the window's own message is not crowded out."""
    with Game(ALTA_WILDLIFE="1", ALTA_ZONES="1", ALTA_SMALL_GAME="1", ALTA_BEACH="8", ALTA_STICKS="1") as g:
        s = g.server
        for key in [k for k in data()["prices"] if k.startswith("crafting_recipe_")][:60]:
            try:
                s.giver.give(key, 1.0)
            except ValueError:
                break
        g.play(seconds=20.0)
        g.stand_at(g.keeper), g.tap()
        print("  things", len(s.world.things), "room", s.world.room_bits, "used", s.world.used_bits(), s.world.used_bits(wild=False),
              "rows", g.window._room())
        assert "Sell your things >" in g.rows()
        g.fine()
    print("with everything around: OK")


def test_numbers_over_runs():
    """A number keeps its text while a game may still know it, also when the server was started again; and they do not run out."""
    kept = {k: os.environ.get(k) for k in ("ALTA_SAVE", P.SWITCH)}
    texts, book = dict(W._texts), W._book
    with tempfile.TemporaryDirectory() as folder:
        try:
            os.environ["ALTA_SAVE"], os.environ[P.SWITCH] = os.path.join(folder, "save.json"), "1"
            W._texts.clear()
            W._book = (None, {})
            first = {t: W.text_number(t) for t in (f"Take {n} Wood" for n in range(1, 50))}
            W._texts.clear()                             # the server is started again, the game runs on
            W._book = (None, {})
            again = W.text_number("Sell 7 Stone")
            assert again not in first.values()
            assert W.text_number("Take 7 Wood") == first["Take 7 Wood"]
            text = open(os.path.join(folder, W.TEXTS_FILE)).read()
            assert "Wood" not in text and "Stone" not in text, "no words in the file"
            for n in range(5000):
                W.text_number(f"text {n}")
            assert W.scarce() and W.text_number("one more") is None, "never another text for a number of this run"
            assert len(set(W._texts.values())) == len(W._texts) == W.PAGES_LAST - W.TEXT_FIRST + 1
            line = P.Line("Take 9 Coal", short="Take Coal")
            assert W.Window._name(line) == "Take Coal"
            W._texts.clear()
            W._book = (None, {})
            assert W.text_number("new in the third run") is not None, "the oldest of an earlier run"
        finally:
            W._texts.clear(), W._texts.update(texts)
            W._book = book
            for k, v in kept.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    print("numbers of texts over several runs: OK")


def test_items_as_a_price():
    from ds.world import shops
    key = next(k for k, p in data()["prices"].items() if "fish_head" in (p.get("other") or {}))
    row = shops.Row(key, None, ["fish_head"])
    assert " for " in W.row_name(row) and W.row_name(row).endswith(name_of("fish_head")), W.row_name(row)
    os.environ[W.ICONS_SWITCH] = "1"
    try:
        assert W.pay_item(row)[1] == row.pay[1] and " for " not in W.row_name(row)
        with Game(ALTA_WINDOW_ICONS="1") as g:
            number = g.up("processing_station_kiln")
            g.stand_at(number), g.tap()
            assert "- Iron Bar (you have 0)" in g.rows(), g.rows()
            g.play(seconds=1.0)
            g.fine()
    finally:
        os.environ.pop(W.ICONS_SWITCH, None)
    print("a price that is an item: OK")


if __name__ == "__main__":
    import traceback                                     # the log level stays: Game.fine() has to see every warning
    failed = 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not sys.argv[1:] or name in sys.argv[1:]):
            try:
                test()
            except Exception:  # noqa: BLE001
                failed += 1
                print("FAILED", name)
                traceback.print_exc()
    sys.exit(1 if failed else 0)
