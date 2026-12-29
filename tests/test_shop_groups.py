"""The shelf under its own headings (ds/world/shop_groups.py, ALTA_SHOP_GROUPS), in the whole server with a stand-in for the game."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import producer, shop_groups as G, shop_window as W          # noqa: E402
from tests.test_shop_sale import SELL, Game                                 # noqa: E402

ON = {**SELL, G.SWITCH: "1", "ALTA_SHOP_CLEAN": "1", "ALTA_SHOP_WINDOW_ROWS": "14"}


class Spy:
    """What with_parts makes of the body's scripts, the newest."""

    def __enter__(self):
        self.real, self.last = G.with_parts, None

        def spy(instances, entity):
            out = self.real(instances, entity)
            numbers = [row[0] for row in out]
            assert numbers == sorted(set(numbers))
            self.last, self.same = {row[0]: row for row in out}, out is instances
            return out
        G.with_parts = spy
        return self

    def __exit__(self, *_):
        G.with_parts = self.real


def stock(g, rows: list):
    """The keeper's shelf in groups: [(title, [key])]."""
    from ds.world.shops import Row
    shops = g.server.trade.shops
    made = [({"title": title, "limited": title == G.LIMITED}, [Row(key, 3 if title == G.LIMITED else None) for key in keys])
            for title, keys in rows]
    shops.stock = lambda number: made
    return made


SHELF = [(G.LIMITED, ["metal_parts", "bone"]), ("Nothing here", []), ("Food", ["jerky"]), ("Wares", ["stone", "animal_fat", "clay"])]


def test_headings_frame_and_clicks():
    from ds.world.trade import data
    rows = [(t, [k if k in data()["prices"] else "bone" for k in keys]) for t, keys in SHELF]
    with Game(**ON) as g, Spy() as spy:
        assert spy.last is None or spy.same
        stock(g, rows)
        window = g.shop()
        g.play(seconds=0.5)
        groups = window.groups
        assert [(x.title, x.first, x.count) for x in groups] == [(G.LIMITED, 0, 2), ("Food", 2, 1), ("Wares", 3, 3)]
        lists = spy.last[W._parts[W.IFACE]][2]["var_values"][W.I_LISTS].items
        assert [producer.ANNOUNCED[r.values[W.GR_TITLE].number if hasattr(r.values[W.GR_TITLE], "number") else x.number]
                for r, x in zip(lists, groups)] == [x.title for x in groups]
        assert [r.values.get(G.IS_LIMITED_TIME) for r in lists] == [True, None, None]
        assert [r.values[G.DISPLAY_INDEX] for r in lists] == [0.0, 1.0, 2.0]
        second, lines = G._numbers(1)
        assert spy.last[second][2]["parent"] == W._parts[W.IFACE] and spy.last[lines[0]][2]["parent"] == second
        assert len(spy.last[second][2]["var_values"][W.G_INDICES].items) == 1 and lines[1] not in spy.last
        # a left click in the third group: its place in the group is told; the button buys it
        third = G._numbers(2)[1]
        g.report(third[1], W.R_ROW, W.LEFT_CLICK)
        g.play(seconds=0.3)
        values = spy.last[W._parts[W.IFACE]][2]["var_values"]
        assert window.selected == 4.0 and (values[W.I_GROUP], values[W.I_ROW]) == (2.0, 1.0)
        bought = []
        g.server.trade.shops.buy = lambda text: bought.append(text) or "Bought."
        g.report(W._parts[W.IFACE], W.I_MAIN, W.BUY_BUTTON)
        g.play(seconds=0.8)
        g.report(lines[0], W.R_ROW, W.RIGHT_CLICK)
        g.play(seconds=0.8)
        g.report(W._parts["rows"][0], W.R_ROW, W.RIGHT_CLICK)
        assert bought == ["5", "3", "1"]
        window.hide()
        g.play(seconds=0.3)
        assert spy.same and not g.faults.lines


def bits(g, spy) -> int:
    """What the body's scripts and the announced words take."""
    said = producer.BitWriter()
    producer.write_announced(said, producer.ANNOUNCED)
    return said.num_bits + producer.encode_ds_data([spy.last[n] for n in sorted(spy.last)], producer.DS_SYNC_SIMULATED).num_bits


def test_every_shop_lists_all_its_goods():
    """Bug 44, "isnt listing all items they are hidden behind like a more option": no row "More >", at any shop and any tier, and what the
    window takes is what was reckoned."""
    from ds.world.trade import data
    tight = 0
    for pictures in ("1", "0"):
        with Game(**ON, ALTA_SHOP_ICONS=pictures) as g, Spy() as spy:
            shops = g.server.trade.shops
            for name in data()["shops"]:
                for tier in (1, 4):
                    shops.keeper, shops.tier = lambda n, name=name: name if n == g.keeper else None, lambda n, tier=tier: tier
                    shops._stock.clear()
                    goods = shops.rows(g.keeper)
                    g.server.panels._changed(), g.play(seconds=0.3)
                    shut = bits(g, spy)
                    window = W.current(g.server.trade)
                    window.show(g.keeper)
                    g.play(seconds=0.3)
                    assert [shown.row for shown in window.rows] == goods and not window.short, (name, tier, len(goods), len(window.rows))
                    held = [n for n, row in spy.last.items() if row[1] == W.ROW and row[2]["var_values"]]
                    assert len(held) == len(goods), "each stands on the body"
                    titles = [title for title in dict.fromkeys(group["title"] for group in shops.groups(g.keeper) if group["rows"])]
                    assert [group.title for group in window.groups] == titles
                    took = bits(g, spy) - shut
                    room = G.need(window, [(s.shelf, s.row) for s in window.rows], window.groups, pictures == "0")
                    assert took <= room, (name, tier, took, room)
                    tight = max(tight, took / room)
                    last = window.groups[-1]              # a click on the last row of the last heading
                    lines = G._numbers(len(window.groups) - 1)[1] if len(window.groups) > 1 else G._first_rows()
                    assert G.row_at(window, lines[last.count - 1]) == len(goods) - 1
                    window.hide()
            g.fine()
    assert tight > 0.85, "and not much more is asked for than it takes"


def test_a_long_first_heading():
    with Game(**ON, ALTA_SHOP_ICONS="1") as g, Spy() as spy:
        from ds.world.trade import data
        keys = [k for k in data()["prices"]][:60]
        stock(g, [("One", keys[:40]), ("Two", keys[40:60])])
        window = g.shop()
        g.play(seconds=0.5)
        assert len(window.rows) == 60 and [group.count for group in window.groups] == [34, 6, 19, 1]
        assert [group.title for group in window.groups] == ["One", "One", "Two", "Two"]
        assert sum(row[1] == W.ROW and bool(row[2]["var_values"]) for row in spy.last.values()) == 60
        assert G.PARTS_FIRST <= min(n for n in spy.last if n > 21800) and max(spy.last) < 21980
        g.fine()
        window.hide()


OTHER_KIND = {}                                          # "file.py": (numbers): 21820 to 21979 there as ANOTHER kind of number (announced, entity)


def _in_row(value, deep: int = 0) -> bool:
    """A number of 21820 to 21979, or a range, tuple, list, set or dict with one."""
    low, high = G.NUMBERS[0], G.NUMBERS[-1]
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return low <= value <= high
    if isinstance(value, range):
        return any(n in value for n in G.NUMBERS)
    if deep < 3 and isinstance(value, (tuple, list, set, frozenset)):
        return any(_in_row(v, deep + 1) for v in value)
    if deep < 3 and isinstance(value, dict):
        return any(_in_row(v, deep + 1) for v in (*value, *value.values()))
    return False


def written(root: str, but: str = "") -> list:
    """[(file, line, number)]: every number of the row that is written in the code of a .py file under `root` (not in `but`), however
    it is written: 21850, 21_850, 0x555A, 0o52532, 0b101010101011010, 21850.0."""
    import tokenize
    found = []
    for folder, _, names in os.walk(root):
        for name in sorted(n for n in names if n.endswith(".py") and n != but):
            with open(os.path.join(folder, name), "rb") as f:
                for token in tokenize.tokenize(f.readline):
                    number = _whole(token.string) if token.type == tokenize.NUMBER else None
                    if number is not None and _in_row(number) and number not in OTHER_KIND.get(name, ()):
                        found.append((name, token.start[0], number))
    return found


def _whole(word: str) -> "int | None":
    """The whole number a number of Python's stands for; None: it is none (1.5, 2j)."""
    try:
        return int(word, 0)                              # 21850, 21_850 and the ones with 0x, 0o, 0b
    except ValueError:
        pass
    try:
        value = float(word)
    except ValueError:
        return None
    return int(value) if value.is_integer() else None


def numbers_elsewhere() -> list:
    """The search: every place outside shop_groups.py that has a number of its row.
      * written in the code of any file of ds/ (the numbers Python reads, not the words of comments and texts)
      * the value of a name at the top of any module of ds/world, or at the top of a class of that module, also when it is reckoned
        (FIRST + 120) or a range, tuple, list or dict
    NOT found by it: a number that is only reckoned inside a function, or kept only on an object. -> [(file, line or name, number or
    value)]"""
    import importlib
    import pkgutil
    import ds.world
    mine = os.path.basename(G.__file__)
    found = written(os.path.dirname(os.path.dirname(os.path.abspath(ds.world.__file__))), mine)
    for module in pkgutil.iter_modules(ds.world.__path__):
        file = module.name + ".py"
        if file != mine:
            top = vars(importlib.import_module("ds.world." + module.name))
            rows = [(name, value) for name, value in top.items()]
            for kind in [v for v in top.values() if isinstance(v, type) and v.__module__ == "ds.world." + module.name]:
                rows += [(f"{kind.__name__}.{name}", value) for name, value in vars(kind).items()]
            for name, value in rows:
                if not name.split(".")[-1].startswith("__") and _in_row(value) and value not in OTHER_KIND.get(file, ()):
                    found.append((file, name, repr(value)[:60]))
    return found


def test_its_numbers_are_its_own():
    """Script instances 21820 to 21979 on the body. The recheck of swarm 17: 21820 to 21899 lay in the row of swarm 13, round 2, of
    ANNOUNCING_NUMBERS.md. Of that row only 21740 to 21745 are used as instances, so nothing clashed; the table has this file's row now.
    No other file of the server may have a number of this row: numbers_elsewhere() searches for one, it is not a list of named files."""
    from ds.world import aim_zoom, crosshair, tool_wheel
    assert (G.NUMBERS[0], G.NUMBERS[-1]) == (21820, 21979)
    assert numbers_elsewhere() == [], numbers_elsewhere()
    # the search itself finds one: a name on another module, and a number written in a file (but not in its comments and texts)
    import tempfile
    from ds.world import headshot
    assert _in_row(21820) and _in_row(21979) and not _in_row(21819) and not _in_row(21980) and not _in_row(True)
    assert _in_row(range(21700, 21900)) and _in_row({"at": (1, 21900)}) and _in_row([range(21979, 22000)]) and not _in_row(range(21700, 21820))
    for value in (21850, range(21700, 21900), (1, [21979])):
        headshot.TAKEN_IN_THE_TEST = value
        try:
            assert numbers_elsewhere() == [("headshot.py", "TAKEN_IN_THE_TEST", repr(value))], (value, numbers_elsewhere())
        finally:
            del headshot.TAKEN_IN_THE_TEST
    kind = next(v for v in vars(headshot).values() if isinstance(v, type) and v.__module__ == headshot.__name__)
    kind.TAKEN_IN_THE_TEST = G.PARTS_FIRST + 30          # reckoned at the top of a class of another module
    try:
        assert numbers_elsewhere() == [("headshot.py", kind.__name__ + ".TAKEN_IN_THE_TEST", "21850")], numbers_elsewhere()
    finally:
        del kind.TAKEN_IN_THE_TEST
    with tempfile.TemporaryDirectory() as folder:
        with open(os.path.join(folder, "other.py"), "w", encoding="utf-8") as f:
            f.write('"""21900 in a text"""\nFIRST = 21_850  # 21901 in a comment\n\n\ndef number(k):\n    return 21700 + k, 21979\n'
                    '\n\nclass Kit:\n    HEX, OCT, BIN, PART = 0x5550, 0o52540, 0b101010101100000, 21840.0\n    NOT = 0x5500, 21840.5, 2j, 1e400\n')
        with open(os.path.join(folder, "shop_groups.py"), "w", encoding="utf-8") as f:
            f.write("PARTS_FIRST = 21820\n")
        assert written(folder, "shop_groups.py") == [
            ("other.py", 2, 21850), ("other.py", 6, 21979), ("other.py", 10, 0x5550), ("other.py", 10, 0o52540),
            ("other.py", 10, 0b101010101100000), ("other.py", 10, 21840)], written(folder, "shop_groups.py")
    mine = set(range(G.MORE_FIRST, G.MORE_FIRST + G.EACH))
    for at in range(1, G.GROUPS):
        first, rows = G._numbers(at)
        assert not mine & {first, *rows}, "no number twice"
        mine |= {first, *rows}
    assert mine == set(G.NUMBERS), "every number of the row and no other"
    others = {aim_zoom.ZOOM_AT, aim_zoom.SCOPE_AT, crosshair.CIRCLE_AT, *range(tool_wheel.SLOT_AT, tool_wheel.SLOT_AT + 3)}
    assert others == set(range(21740, 21746)) and not others & mine, "the instances swarm 13 uses in its row"
    table = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "project-status", "05-entity-sync",
                         "ANNOUNCING_NUMBERS.md")
    if os.path.isfile(table):                            # (a copy of the server alone has no documents)
        with open(table, encoding="utf-8") as f:
            text = f.read()
        assert "| script instances 21820 to 21979 on the body | `ds/world/shop_groups.py`" in text
        assert "script instances 21700 to 21819 on the body | swarm 13, round 2" in text and "script instances 21700 to 21899" not in text


def test_little_room():
    """First the pictures go, then goods wait behind "More >", and nothing is lost; more room while it is open brings the rest."""
    with Game(**ON, ALTA_SHOP_ICONS="1") as g:
        rows = stock(g, [(t, ["stone", "animal_fat", "clay", "bone"]) for t in ("One", "Two", "Three", "Four", "Five", "Six", "Seven")])
        world, goods = g.server.world, sum(len(r) for _, r in rows)
        wide = world.room_bits
        window = g.shop()
        assert len(window.rows) == goods and len(window.groups) == 7 and W.pictures(), (len(window.rows), goods, window.free(), window.bare)
        part = [(s.shelf, s.row) for s in window.rows]
        most, bare = G.need(window, part, window.groups, False), G.need(window, part, window.groups, True)
        window.hide()
        g.play(seconds=0.5)
        world.room_bits = world.used_bits(wild=False) + (most + bare) // 2
        g.shop()
        assert len(window.rows) == goods and window.bare and not W.pictures() and window.short
        window.hide()
        g.play(seconds=0.5)
        world.room_bits, seen = world.used_bits(wild=False) + 9_054, []          # as in the owner's run
        g.shop()
        assert 4 <= len(window.rows) < goods, len(window.rows)          # there were 2
        for _ in range(12):
            seen += [s.shelf for s in window.rows if s.shelf >= 0]
            window.more()
            if window.first == 0:
                break
        assert seen == list(range(goods))
        world.room_bits = wide
        g.play(seconds=2.5)
        assert len(window.rows) == goods and W.pictures() and not window.short
        window.hide()


def test_off_nothing_changes():
    with Game(**{**ON, G.SWITCH: "0"}) as g, Spy() as spy:
        window = g.shop()
        g.play(seconds=0.5)
        assert spy.same and window.groups == [] and window.rows


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
