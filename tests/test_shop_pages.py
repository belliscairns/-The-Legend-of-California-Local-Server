"""The pages in the shop's window (ds/world/shop_pages.py, ALTA_WINDOW_PAGES). Offline, with the stand-ins of test_shop_window."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.world import producer, shop_pages as P, shop_window as W          # noqa: E402
from tests import test_shop_window as T                                   # noqa: E402


class Bag:
    def __init__(self, **items):
        self.slots, self.locked = {n: (100 + n, key, float(count)) for n, (key, count) in enumerate(items.items())}, set()


class paged(T.switches):
    def __enter__(self):
        super().__enter__()
        os.environ[P.SWITCH] = "1"

    def __exit__(self, *_):
        os.environ.pop(P.SWITCH, None)
        P.use_jobs(None)
        super().__exit__()


def opened(**items):
    trade = T.Trade()
    trade.bag, trade.shops.sold = Bag(**items), []
    T.body()
    assert W.show(trade, T.KEEPER) == ""
    return trade, W._now


def names(window):
    return [W.row_name(shown.row) for shown in window.rows]


def click(window, name, event=W.RIGHT_CLICK):
    at = names(window).index(name)
    assert W.feed_click(T.PLAYER, W._parts["rows"][at], W.R_ROW, event)


def test_the_shelf_turns_pages_and_leads_to_selling():
    with paged("buy", rows="4"):
        trade, window = opened(stone=20)
        assert names(window)[-1] == "Sell your things >" and len(window.rows) == 4 or len(trade.shops.shelf) < 4
        trade.shops.shelf += [T.Row("wood", 1.0) for _ in range(4)]
        window.fill()
        assert "More >" in names(window) and len(window.rows) == 4
        seen = set()
        for _ in range(8):
            seen |= {shown.shelf for shown in window.rows if shown.shelf >= 0}
            window.more()
        assert seen == set(range(7)), "every one of the goods is shown on some page"
        window.turn(None)
        click(window, "Sell your things >", W.LEFT_CLICK)
        row = next(n for n in names(window) if n.startswith("20 "))
        click(window, row, W.LEFT_CLICK)
        assert not window.trade.shops.__dict__["sold"], "a left click only chooses"
        assert all(n in producer.ANNOUNCED for n in (shown.number for shown in window.rows))
        click(window, "< Back to the shop")
        assert window.page is None


def test_off_there_are_only_goods():
    with T.switches("buy", rows="8"):
        _, window = opened(stone=20)
        assert all(shown.shelf >= 0 for shown in window.rows)


def test_a_refusal_is_said_and_nothing_breaks():
    with paged("buy", rows="8"):
        trade, window = opened(stone=20)

        def no():
            raise ValueError("it cannot be done")
        window._act(P.Line("x", act=no))
        assert trade.said[-1] == "it cannot be done" and window.open


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
