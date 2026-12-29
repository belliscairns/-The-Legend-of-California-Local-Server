"""Storage boxes, the shipping bin and the collectibles (ds/world/storage.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_storage.py"""
import logging
import math
import os
import random
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, loot as L, purse, stations as St, storage as S, trade as T, trade_commands as TC  # noqa: E402
from tests.test_commands import START, at_work, step  # noqa: E402
from tests.test_crafting import Commands, bag, refused, shop_game  # noqa: E402

BOX = "storage_box_common_t1"
GAME = Path(__file__).resolve().parents[2] / "emulator_out" / "swarm4" / "game-side" / "reader" / "out"


class env:
    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        os.environ.update(self.values)

    def __exit__(self, *_):
        for k in self.values:
            os.environ.pop(k, None)


class Camp(Commands):                                    # the hook lines of the note, as trade_commands.py gets them
    @TC.command("/camp [put wood 20|take wood|take all|ship|fuel wood 5|fuel take|dig|finds|logs]",
                "your storage box, the fuel of a station, digging, collectibles")
    def cmd_camp(self, rest: str) -> str:
        from ds.world import storage
        return storage.camp(self._trade(), rest)


def game(items, **money):
    ds, _, t = shop_game(items, **money)
    return ds, Camp(ds, random.Random(2)), t


def put_up(ds, c, name, step_y=0):
    """Puts one thing up, each a little further on. -> its number."""
    x, y, z = START
    ds.world.player.position = (x, y + step_y, z)
    before = set(c.ds.trade.placing.up)
    said = c.answer(f"/place {name}")
    new = set(c.ds.trade.placing.up) - before
    assert len(new) == 1, said
    return new.pop()


def press(t, button=25, yaw=0.0):
    t.feed_input([], yaw), t.feed_input([button], yaw)


def test_the_numbers_are_the_games():
    placed = T.data()["placed"]
    assert all(k in placed for k in S.BOXES) and all("RequireEmptyStorage" in placed[k]["guards"] for k in S.BOXES)
    assert len(S.ALL) == 18 and set(S.MESHES) <= set(S.ALL)
    from ds.world import item_catalog
    rows = item_catalog.rows()
    assert all(S.PREFIX + k in rows for k in S.ALL)
    for key, slots in S.BOXES.items():                   # the catalogue has the count of six of them
        assert rows[key].get("bag_slots") in (None, slots), key
    printed = GAME / "all_DCR.txt"
    if not printed.is_file():
        print("the numbers: the game's print is not here, only their shape was checked: OK")
        return
    lines = printed.read_text(encoding="utf-8", errors="replace").splitlines()
    for n, value in ((50856, 18), (50873, 30), (50891, 36), (50909, 42), (50927, 42), (50945, 48), (50997, 50), (51186, 40),
                     (51225, 12)):
        assert "InitialSlotCount" in lines[n - 1] and f"Value={value}" in lines[n - 1], (n, lines[n - 1])
    for n in (16983, 17627, 51069, 51114):
        assert "NumExtraSlotsForCabinet: 30" in lines[n - 1], (n, lines[n - 1])
    print(f"{len(S.BOXES)} boxes and {len(S.REMOTE)} remote cabinets with the game's slot counts, 18 collectibles: OK")


def test_off_without_the_setting():
    with at_work():
        ds, c, t = game(((BOX, 1), ("timber_base", 5)))
        assert S.attach(t) is None and not hasattr(t, "storage") and "use" not in vars(t.placing)
        assert "ALTA_STORAGE=1" in c.answer("/camp put wood") and "ALTA_COLLECT=1" in c.answer("/camp finds")
        assert "carries it in the arms" in c.answer("/camp logs")
        put_up(ds, c, BOX)
        press(t)
        assert bag(ds) == {"timber_base": 5}
    print("without ALTA_STORAGE nothing is touched: OK")


def test_put_and_take():
    with at_work(), env(ALTA_STORAGE="1"):
        ds, c, t = game(((BOX, 1), ("timber_base", 250), ("stone", 40), ("axe_t1", 1)))
        made = S.attach(t)
        said = ds.panels.chat.lines
        heard = []

        def hear(what, facts):
            heard.append((what, facts))
        events.listen(hear, "open")
        box = put_up(ds, c, BOX)
        try:
            assert "18 slots" in t.placing.greeting(box) and made.size(box) == 18
            press(t)                                                         # F: what is in it
            assert "(0 of 18 slots): empty" in said[-2] and "/camp put" in said[-1], said
            assert heard and heard[0][1]["thing"] == BOX
        finally:
            events.forget(hear)
        assert "Put 20 Wood into" in c.answer("/camp put wood 20") and bag(ds)["timber_base"] == 230
        assert "Put 230 Wood" in c.answer("/camp put wood") and "timber_base" not in bag(ds)
        assert {s: v for s, v in made.box(box).slots.items()} == {0: ["timber_base", 100.0], 1: ["timber_base", 100.0], 2: ["timber_base", 50.0]}
        assert "Put 40 Stone" in c.answer("/camp put stone all")
        assert "Not done" in c.answer("/camp put coal") and "you have 1 " in c.answer("/camp put axe 2")
        assert "(4 of 18 slots): 40 Stone, 250 Wood" in c.answer("/camp")
        press(t, 84)                                                         # P: not with things in it
        assert box in ds.world.things and "/camp take all" in said[-1], said
        assert "there are 40" in c.answer("/camp take stone 50")
        assert "Out of" in c.answer("/camp take stone 15") and made.box(box).count("stone") == 25
        step(ds.world, 1)
        assert bag(ds)["stone"] == 15
        assert "250 Wood" in c.answer("/camp take all")
        step(ds.world, 1)
        assert bag(ds)["timber_base"] == 250 and bag(ds)["stone"] == 40 and not made.box(box).slots
        assert "is empty" in c.answer("/camp take all")
        press(t, 84)
        assert box not in ds.world.things and not made.boxes
        step(ds.world, 1)
        assert bag(ds)[BOX] == 1
        assert "no storage box stands near you" in c.answer("/camp put wood")
    print("into a box and out of it, by its 18 slots; it is carried only empty: OK")


def test_a_full_box():
    box = S.Box(BOX)
    assert box.put("axe_t1", 30, 18) == 18 and box.room("axe_t1", 18) == 0 and box.put("stone", 1, 18) == 0
    assert box.take("axe_t1", 3) == 3 and sorted(box.slots) == list(range(15)), "the highest slots empty first"
    assert box.put("stone", 10 ** 6, 18) == 3 * S._stack("stone")
    with at_work(), env(ALTA_STORAGE="1"):
        ds, c, t = game(((BOX, 1), ("stone", 5)))
        made = S.attach(t)
        number = put_up(ds, c, BOX)
        made.box(number).put("axe_t1", 18, 18)
        assert "is full" in c.answer("/camp put stone")
    print("a full box takes nothing more: OK")


def test_the_cabinet_and_its_remote_ones():
    with at_work(), env(ALTA_STORAGE="1"):
        ds, c, t = game((("storage_crate", 1), ("storage_cabinet_remote_pantry", 1), ("stone", 3)))
        made = S.attach(t)
        pantry = put_up(ds, c, "storage_cabinet_remote_pantry")
        refused(lambda: t.placing.use(pantry), "put a storage cabinet or crate up")
        crate = put_up(ds, c, "storage_crate", 600)
        assert made.size(crate) == 70 and made.target(pantry) == crate       # 40 and the pantry's 30
        ds.world.player.position = START
        assert "of 70 slots" in t.placing.use(pantry)
        assert "Put 3 Stone into" in c.answer("/camp put stone")             # at the pantry: into the crate
        assert made.box(crate).count("stone") == 3 and made.box(pantry) is None
        made.box(crate).slots[55] = ["stone", 1.0]
        refused(lambda: t.placing.take(pantry), "uses the slots")
        del made.box(crate).slots[55]
        assert "is down" in t.placing.take(pantry) and made.size(crate) == 40
    print("a pantry opens the crate and adds its 30 slots: OK")


def test_the_shipping_bin():
    with at_work(), env(ALTA_STORAGE="1"):
        ds, c, t = game((("shipping_bin", 1), ("timber_base", 50), ("stone", 10)), coins=1.0)
        made = S.attach(t)
        prices = T.data()["prices"]
        assert "no shipping bin" in c.answer("/camp ship")
        number = put_up(ds, c, "shipping_bin")
        assert made.size(number) == 12 and "nothing to sell" in c.answer("/camp ship")
        c.answer("/camp put wood"), c.answer("/camp put stone")
        worth = round(50 * prices["timber_base"]["sell"] + 10 * prices["stone"]["sell"], 2)
        assert worth > 0 and f"Worth {worth:g} coins" in c.answer("/camp")
        money, ds.panels.purse = ds.panels.purse, None     # no money (ALTA_MONEY off): refused, and the things stay in it
        try:
            assert "money is switched off" in c.answer("/camp ship") and made.box(number).count("timber_base") == 50
        finally:
            ds.panels.purse = money
        heard = []

        def hear(what, facts):
            heard.append(facts)
        events.listen(hear, "sell")
        try:
            assert f"for {worth:g} coins" in c.answer("/camp ship")
        finally:
            events.forget(hear)
        coins = ds.panels.purse.amounts[purse.CURRENCY["coins"]]
        assert abs(coins - (1.0 + worth)) < 0.005 and not made.box(number).slots
        assert sorted(f["item"] for f in heard) == ["stone", "timber_base"] and abs(sum(f["price"] for f in heard) - worth) < 0.011
        from ds.world import inventory as inv
        unsold = next(k for k in sorted(inv.ITEMS) if not made.price(k) and S._stack(k) >= 1 and "test" not in k and "debug" not in k)
        ds.giver.give(unsold, 1.0)
        step(ds.world, 1)
        assert "nobody buys" in c.answer(f"/camp put {unsold}")
    print("the shipping bin sells what is in it for ranch coins, each at its own price: OK")


def test_kept_in_the_save():
    with at_work(), env(ALTA_STORAGE="1"):
        ds, c, t = game(((BOX, 2), ("stone", 7)))
        made = S.attach(t)
        put_up(ds, c, BOX)
        c.answer("/camp put stone 7")
        saved = made.dump()
        (where, slots), = saved["boxes"].items()
        assert where.startswith(BOX + "@") and slots == {"0": ["stone", 7.0]}
        import json
        saved = json.loads(json.dumps(saved))
        ds2, c2, t2 = game(((BOX, 2),))                   # the camp stands again (ALTA_SAVE_WORLD): the same place
        new = S.attach(t2)
        new.load(saved)
        number = put_up(ds2, c2, BOX)
        assert new.box(number).count("stone") == 7 and not new.kept and new.dump() == saved
        ds3, c3, t3 = game(((BOX, 2),))                   # it does not: the next box of that kind has the things
        other = S.attach(t3)
        other.load(saved)
        assert other.dump() == saved, "what waits is not lost by a save"
        first = put_up(ds3, c3, BOX, 900)
        second = put_up(ds3, c3, BOX, 1800)
        assert other.box(first).count("stone") == 7 and not other.box(second).slots and not other.kept
        server = SimpleNamespace(trade=t3, progression=SimpleNamespace(keeper=None), gameplay=None)
        S._kept.clear()
        assert S.joined(server) is not None and S._kept["storage"] is t3.storage
        ds4, c4, t4 = game(((BOX, 2),))                   # the next join of this run, no file: what the join before had
        again = S.joined(SimpleNamespace(trade=t4, progression=None, gameplay=None)).dump()
        assert list(again["boxes"].values()) == list(saved["boxes"].values()), again
        ds5, c5, t5 = game(((BOX, 2),))                   # a saved part that cannot be read stays in the file
        keeper = SimpleNamespace(_stored={"storage": {"boxes": 5}}, failed_loads=set(), owner=object(),
                                 add=lambda *a: None)
        assert S.joined(SimpleNamespace(trade=t5, progression=SimpleNamespace(keeper=keeper), gameplay=None)) is not None
        assert keeper.failed_loads == {"storage"}
    print("what a box holds is saved by where it stands, and waits for the next box when the camp is not put back: OK")


def test_collectibles():
    with at_work(), env(ALTA_COLLECT="1"):
        ds, c, t = game((("stone", 1),))
        made = S.attach(t)
        said = ds.panels.chat.lines
        assert "ALTA_STORAGE=1" in c.answer("/camp put stone") and "(0 of 18): none yet" in c.answer("/camp finds")
        ds.world.life = SimpleNamespace(step=lambda *a: None, managers=())
        made.places = lambda: [("a place", (START[0] + 3000.0, START[1]), [(S.PREFIX + "sextant", START[0] + 3250.0, START[1], None, 0.0)])]
        before = set(ds.world.things)
        t.feed_input([], 0.0)
        (number,) = set(ds.world.things) - before
        key = made.standing[number]
        assert key.removeprefix(S.PREFIX) in S.ALL and number not in t.placing.up
        x, y, z = ds.world.things[number].place
        ds.world.player.position = (x - 150.0, y, z)
        heard = []

        def hear(what, facts):
            heard.append((what, facts))
        events.listen(hear, "open", "collect")
        try:
            assert t.placing.near() == number and "F looks it over" in t.placing.greeting(number)
            press(t)
            assert "Stay with it for 5 seconds" in said[-1] and not made.found
            step(ds.world, 2)
            ds.world.player.position = (x - 900.0, y, z)                     # he walks off
            step(ds.world, 4)
            assert not made.found and "walked away" in said[-1], said
            ds.world.player.position = (x - 150.0, y, z)
            press(t)
            step(ds.world, 4.5)
            assert not made.found
            step(ds.world, 1)
            assert made.found == [key] and "Collectible found: " + S.title(key) in said[-1], said
            assert [w for w, _ in heard] == ["open", "collect"] and heard[0][1] == {"thing": key, "id": number}
        finally:
            events.forget(hear)
        press(t)
        assert "found this one already" in said[-1] and number in ds.world.things, "it stays where it stands"
        press(t, 84)
        assert number in ds.world.things and "stays where it is" in said[-1]
        assert "(1 of 18): " + S.title(key) in c.answer("/camp finds")
        saved = made.dump()
        assert saved["found"] == [key]
        ds.world.player.position = (x + 40_000.0, y, z)
        step(ds.world, 2), t.feed_input([], 0.0)
        assert number not in ds.world.things and not made.standing
        ds2, c2, t2 = game((("stone", 1),))
        new = S.attach(t2)
        new.load(saved)
        assert new.found == [key]
    assert S.title("legacy_collectible_tonala_azul") == "Tonala Azul" and S.title("legacy_collectible_sarten") == "Sartén"
    print("a collectible stands at a place, F and five seconds find it, once, and it is kept: OK")


def test_collectibles_at_the_games_places():
    plans = St.layouts(S.CHANNEL)
    if not plans:
        print("collectibles at places: the layouts file is not here, not checked: OK")
        return
    assert sum(len(v) for v in plans.values()) == 17 and len(plans) == 14, "all but the outlaw chair have a point"
    with at_work(), env(ALTA_COLLECT="1"):
        ds, c, t = game((("stone", 1),))
        at = (START[0] + 2000.0, START[1], START[2])
        ds.world.outposts = SimpleNamespace(places=[SimpleNamespace(key="shipyard 1", kind="Shipyard", at=at, yaw=0.0, source="dealt")])
        made = S.attach(t)
        before = set(ds.world.things)
        t.feed_input([], 0.0)
        new = set(ds.world.things) - before
        assert sorted(made.standing[n] for n in new) == ["legacy_collectible_sextant", "legacy_collectible_ship_wheel"]
        sextant = next(n for n in new if made.standing[n].endswith("sextant"))
        row = next(r for r in plans["Shipyard"] if r[0].endswith("sextant"))
        assert math.dist(ds.world.things[sextant].place[:2], (at[0] + row[1], at[1] + row[2])) < 0.2
        assert L.placed(S.MESHES["sextant"]) != L.placed(L.BAG_MESH), "its own mesh, not the sack"
    print("the sextant and the ship's wheel stand at a shipyard where its layout has them: OK")


def test_a_collectible_has_its_button_and_speaks_on_the_hud():
    """The start file has the chat off (ALTA_CHAT_MESSAGES=0) and F goes to what has a button: without both nobody would find one."""
    from ds.world import hud_status, prompts
    told, real = [], hud_status.hint
    hud_status.hint = lambda text: told.append(text) or True
    layouts, kept = St._layouts, dict(St._layouts)
    layouts[S.CHANNEL] = {"Shipyard": [(S.PREFIX + "sextant", 0.0, 0.0, 0.0, 0.0), (S.PREFIX + "ship_wheel", 900.0, 0.0, 0.0, 0.0)]}
    try:
        with at_work(), env(ALTA_COLLECT="1", ALTA_PROMPTS="1"):
            ds, c, t = game((("stone", 1),))
            at = (START[0] + 2000.0, START[1], START[2])
            ds.world.outposts = SimpleNamespace(places=[SimpleNamespace(key="shipyard 1", kind="Shipyard", at=at, yaw=0.0, source="read")])
            made = S.attach(t)
            t.feed_input([], 0.0)
            sextant, wheel = (next(n for n, k in made.standing.items() if k.endswith(w)) for w in ("sextant", "ship_wheel"))
            for number, name in ((sextant, "Sextant"), (wheel, "ShipWheel")):      # the wheel is drawn as a sack, and is none
                button = prompts.shown(ds.world, number)
                assert button.live and button.kind == S.BUTTON and button.name == (prompts.CONTENT, f"STUI_Unlock_LegacyCollectible_{name}.Name")
            ds.world.player.position = (at[0] - 150.0, at[1], at[2])
            press(t)
            assert told == ["Sextant: stay with it for 5 seconds"], told
            step(ds.world, 6)
            assert told[-1] == "Collectible found: Sextant (1 of 18)" and not prompts.shown(ds.world, sextant).live
            assert prompts.shown(ds.world, wheel).live, "READ: only who has the unlock gets no prompt"
            made._next_look = 0.0
            for number in list(made.standing):
                ds.world.remove_thing(number)
            made.stood.clear(), made.tidy(), made.look()
            again = next(n for n, k in made.standing.items() if k.endswith("sextant"))
            button = prompts.shown(ds.world, again)
            assert button is None or not button.live, "found before: it stands without a button"
    finally:
        hud_status.hint = real
        layouts.clear(), layouts.update(kept)
    print("a collectible has the game's words and its name on the button, and the HUD tells what F did: OK")


def test_the_command():
    with at_work():
        ds, c, t = game((("stone", 1),))
        usage = Camp.cmd_camp.usage
        assert len(usage) < 90 and "camp" in c.names()
        assert all(len(line) <= 300 for line in c.answer("/help").split("\n"))
    print("/camp is one command with its sub-words: OK")


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
    print("ALL OK")
