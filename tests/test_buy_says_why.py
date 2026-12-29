"""The play of 28 December 2026, two findings of the shop's window (ds/world/shop_window.py), with the owner's start files and a
stand-in for the game:

  Buy   six presses of the button Buy on a page, after a left click on a row that only tells something: not a word, nothing done.
        Now such a row cannot take the choice away, and Buy without a row says over the rows and in the chat what it waits for.
  J     from the moment the stables' shelf opened the game's log said twice a second "Parent-transform resolve: parent entity
        1073745510 has no SimTransform", until logout. The row "Log Sled" named the sled's own recipe for its picture; the game makes
        a copy of that for itself, and the copy of a sled looks for its place for ever. That row has no picture now.

`python tests/test_buy_says_why.py [name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import producer, shop_pages as P, shop_window as W  # noqa: E402
from ds.world.inventory import ITEMS  # noqa: E402
from tests.test_bed_no_window import hear, owner, said  # noqa: E402
from tests.test_rest import Home, away  # noqa: E402

COUCH = "furniture_couch"


def page_for(g, lines):
    """F at the couch opens a page with these rows: `lines(page)` -> the rows."""
    class Asks(P.Page):
        hint = "Right click: do it"

        def title(self) -> str:
            return "A test page"

        def lines(self) -> list:
            return lines(self)

    def hook(window, number):
        return Asks(window, number) if window.trade.placing.up.get(number) == COUCH else None
    P.also(thing=hook)
    return hook


def at_the_couch(g):
    hear(g)
    away(g)
    couch = g.put(COUCH, 200, 0)
    g.go(couch), g.tap()
    assert g.window is not None and g.window.open and type(g.window.page).__name__ == "Asks", (g.server.panels.open, g.faults.lines)
    g.play(seconds=0.6)
    return couch


def click(g, at, event=W.LEFT_CLICK, wait=0.8):
    g.report(W._parts["rows"][at], W.R_ROW, event, wait)


def buy(g, wait=0.8):
    g.report(W._parts[W.IFACE], W.I_MAIN, W.BUY_BUTTON, wait)


def over_the_rows(g) -> str:
    """What the game is told to write over the rows now."""
    view = g.window.view()
    return producer.ANNOUNCED[view[4]] if len(view) > 4 else ""


def test_buy_after_a_row_that_only_tells():
    """The owner's clicks at the bedroll: the row that does something twice, a row that only tells, then Buy six times."""
    done = []
    with Home(**owner()) as g:
        hook = page_for(g, lambda page: [P.Line("Do it", act=lambda: done.append(1) or "It is done."),
                                         P.Line("- This only tells"), P.Line("- And so does this")])
        try:
            at_the_couch(g)
            w = g.window
            click(g, 1)
            assert w.selected == -1.0 and not done, "a row that only tells something is not chosen"
            buy(g)
            assert not done and w.note == W.CHOOSE == over_the_rows(g) and W.CHOOSE in said(g), (w.note, over_the_rows(g), said(g))
            click(g, 0), click(g, 0), click(g, 1)
            assert w.selected == 0.0 and not done and not w.note, "the row before stays chosen; a left click does nothing by itself"
            buy(g, wait=0.3)
            assert done == [1] and "It is done." in said(g), "Buy does the chosen row"
            buy(g, wait=0.3)                             # hammered: the rows changed just now
            assert done == [1] and w.note != W.CHOOSE
            g.play(seconds=0.6)
            for _ in range(4):
                buy(g, wait=0.3)
            assert done == [1] and w.selected == -1.0 and w.note == W.CHOOSE == over_the_rows(g), (done, w.note)
            assert said(g).count(W.CHOOSE) >= 2, said(g)
            click(g, 2, W.RIGHT_CLICK)
            assert done == [1] and w.note == W.TELLS == over_the_rows(g) and W.TELLS in said(g), (w.note, said(g))
            click(g, 0, W.RIGHT_CLICK)
            assert done == [1, 1] and w.note != W.TELLS, "a right click on the row itself still does it"
            for text in (W.CHOOSE, W.TELLS, W.NOTHING):
                assert len(text) <= W.NOTE_LETTERS, text
            assert not g.server.world_errors and not g.server.errors, (g.server.world_errors, g.server.errors)
        finally:
            P.THINGS.remove(hook)
    print("Buy: the chosen row, or the words why not; a row that only tells cannot be chosen: OK")


def test_buy_on_a_page_of_words_only():
    with Home(**owner()) as g:
        hook = page_for(g, lambda page: [P.Line("- Nothing but words"), P.Line("- Two rows of them")])
        try:
            at_the_couch(g)
            buy(g)
            assert g.window.note == W.NOTHING == over_the_rows(g) and W.NOTHING in said(g), (g.window.note, said(g))
        finally:
            P.THINGS.remove(hook)
    print("Buy on a page that only tells: it says so: OK")


def test_buy_at_the_shelf_as_before():
    """At a shopkeeper: Buy takes the chosen good, more than once; with none chosen it says what it waits for."""
    with Home(**owner()) as g:
        hear(g)
        s = g.server
        g.say("/money 500", 1.0)
        g.stand_at(g.keeper), g.tap()
        assert s.panels.open == "shop" and g.window.page is None, (s.panels.open, g.faults.lines)
        g.play(seconds=0.6)
        buy(g)
        assert g.window.note == W.CHOOSE and W.CHOOSE in said(g) and "Bought" not in said(g), (g.window.note, said(g))
        at = next(n for n, shown in enumerate(g.window.rows) if getattr(shown.row, "key", None) == "horse_food_basic")
        had = g.bag().get("horse_food_basic", 0)
        click(g, at)
        buy(g, wait=0.3), buy(g, wait=0.3)
        g.play(seconds=1.0)
        assert g.bag().get("horse_food_basic", 0) > had and said(g).count("Bought") == 2, (g.bag(), said(g))
    print("Buy at a shelf: the chosen good each time, and words without one: OK")


def test_the_sled_has_no_picture():
    """J. The stables of the owner's play: 10 rows, and ours of the big sled among them."""
    with Home(**owner()) as g:
        s = g.server
        g.stand_at(g.keeper), g.tap()
        assert s.panels.open == "shop" and s.trade.shops.keeper(g.keeper) == "stables", (s.panels.open, g.faults.lines)
        g.play(seconds=0.6)
        rows = g.window.rows
        keys = [getattr(shown.row, "key", None) for shown in rows]
        assert "log_sled_big" in keys and W.pictures(), keys
        sled = rows[keys.index("log_sled_big")]
        assert ITEMS["log_sled_big"]["asset"].endswith("DCR_LogSled_Big") and ITEMS["log_sled"]["asset"].endswith("DCR_LogSled"), "the sleds themselves"
        assert W.picture(sled.row) is None, "the game would make a sled of its own for this picture"
        drawn = [shown for shown in rows if W.picture(shown.row) is not None]
        assert len(drawn) >= 5, "the other goods keep their pictures"
        record = W.group_record(None, rows).values[W.GR_RESULTS].items
        assert len(record) == len(rows) and record[keys.index("log_sled_big")].values == {}
        assert all(W.PICKED_ASSET in record[rows.index(shown)].values for shown in drawn)
        told = [asset for number, asset in producer.ANNOUNCED.items() if W.PICTURE_FIRST <= number <= W.PICTURE_LAST]
        for key in W.NO_PICTURE:
            assert ITEMS[key]["asset_id"] not in told, "and it is not announced either"
        assert not s.world_errors and not s.errors, (s.world_errors, s.errors)
    print("the stables: every good has its picture but the sled: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or any(a in name for a in sys.argv[1:])):
            test()
