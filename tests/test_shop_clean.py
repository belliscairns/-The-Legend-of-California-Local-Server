"""Only goods on the shelf, the tab Repair, and the pictures of the goods (ALTA_SHOP_CLEAN, ALTA_SHOP_ICONS). Offline."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.world import inventory, mail_window, producer, shop_window as W          # noqa: E402
from tests import test_shop_pages as P                                          # noqa: E402
from tests import test_shop_window as T                                         # noqa: E402

CLEAN, ICONS = "ALTA_SHOP_CLEAN", "ALTA_SHOP_ICONS"


class with_(P.paged):
    def __init__(self, *names, **more):
        super().__init__("sell", **more)
        self.on_ = names

    def __enter__(self):
        super().__enter__()
        os.environ.update({name: "1" for name in self.on_})

    def __exit__(self, *_):
        for name in self.on_:
            os.environ.pop(name, None)
        super().__exit__()


def tab(at):
    return W.feed_click(T.PLAYER, W._parts[W.UI], W.U_FRAME, "OnSubpanelChange", (f'"{at:.6f}"',))


def test_the_shelf_has_goods_only_and_the_tab_turns():
    with with_(CLEAN, rows="8"):
        _, window = P.opened(stone=20)
        goods = P.names(window)
        assert len(goods) == 3 and not any(">" in name for name in goods)
        assert tab(1.0) and window.page is not None and not set(P.names(window)) & set(goods)
        assert not any(name.startswith(("Repair your gear", "What they pay", "Sell your")) for name in P.names(window))
        assert tab(0.0) and P.names(window) == goods and window.page is None
        assert W.feed_click(T.PLAYER, W._parts[W.UI], W.U_FRAME, "OnSubpanelChange", ()), "without its number: nothing happens"
        assert P.names(window) == goods


def test_off_the_tab_does_nothing():
    with with_(rows="8"):
        _, window = P.opened(stone=20)
        before = P.names(window)
        assert any(">" in name for name in before) and tab(1.0) and P.names(window) == before


def test_the_pictures():
    types = json.load(open(os.path.join(T.OUT, "ghidra", "out", "step6", "i1items", "global_types.json")))
    assert types[str(W.GROUP_RESULT)]["members"][W.GR_RESULTS][0] == "Results"
    picked = types[str(W.PICKED)]["members"]
    assert len(picked) == W.PICKED_MEMBERS and picked[W.PICKED_ASSET][0] == "Asset"
    sizes, before = {}, dict(producer.ANNOUNCED)
    for names in ((), (ICONS,)):
        with with_(CLEAN, *names, rows="3"):
            _, window = P.opened(stone=20)
            made, sizes[names] = T.states()
            results = [made[W.IFACE]["var_values"][W.I_LISTS].items[0].values.get(W.GR_RESULTS),
                       made[W.GROUP]["var_values"][W.G_LIST].values.get(W.GR_RESULTS)]
            told = {n: v for n, v in producer.ANNOUNCED.items() if W.PICTURE_FIRST <= n <= W.PICTURE_LAST}
            if not names:
                assert results == [None, None] and not told, "off: as before"
                continue
            wanted = [mail_window.dictionary_number(inventory.ITEMS[key]["asset"]) for key in ("animal_fat", "bone", "clay")]
            assert wanted[2] is None and list(told.values()) == [inventory.ITEMS["clay"]["asset_id"]], "clay has no number: it is told"
            wanted[2] = next(iter(told))
            for listed in results:
                assert [record.values[W.PICKED_ASSET].netid for record in listed.items] == wanted
            window.hide()
            assert not [n for n in producer.ANNOUNCED if W.PICTURE_FIRST <= n <= W.PICTURE_LAST], "only while it is shown"
    producer.ANNOUNCED.clear(), producer.ANNOUNCED.update(before)
    grown = (sizes[(ICONS,)] - sizes[()]) / 3 + 84                 # 84: a number that is told
    print("bits for each picture:", grown)
    assert 0 < grown <= W.PICTURE_ROOM


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
