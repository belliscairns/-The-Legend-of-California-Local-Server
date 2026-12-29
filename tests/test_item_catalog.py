"""The list of all items (ds/world/item_catalog.py) and items given to a player in the world (ds/world/give.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_item_catalog.py"""
import json
import logging
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader  # noqa: E402
from ds.world import give, inventory as inv, item_catalog as cat, producer as P, spawns as S  # noqa: E402
from ds.world.sim import Simulation  # noqa: E402

HAND = ("wooden_bow", "recurve_bow", "arrows_tier1", "backpack_small", "potato", "skinning_knife_t1", "shirt_t0", "pants_t0",
        "stone", "slot_primary1", "slot_primary2", "slot_secondary", "slot_ammo_arrows")


def with_env(do, **env):
    before = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        return do()
    finally:
        for k, v in before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


class Warnings(logging.Handler):
    """What a logger warned about while this is open."""
    def __init__(self, name):
        super().__init__(logging.WARNING)
        self.logger, self.lines = logging.getLogger(name), []
        self.logger.setLevel(logging.WARNING)

    def emit(self, record):
        self.lines.append(record.getMessage())

    def __enter__(self):
        self.logger.addHandler(self)
        return self.lines

    def __exit__(self, *_):
        self.logger.removeHandler(self)


def test_the_hand_written_entries_and_the_file_agree():
    rows = cat.rows()
    for key in HAND:
        item, row = inv.ITEMS[key], rows[key]
        assert (row["asset"], row["guid"], row["base"], int(row["id"], 16)) == (
            item["asset"], item["guid_bytes"].hex(), item["base_recipe"], item["asset_id"]), key
        for mine, theirs in (("stack", "max_stack"), ("bag_slots", "slot_count")):
            assert theirs not in item or row[mine] == item[theirs], key
        assert "equip_type" not in item or item["equip_type"] in row["equip"]
    for key in ("barrel", "tent", "horse", "doe", "bandit"):
        row = next(r for r in rows.values() if r["guid"] == S.RECIPES[key].guid)
        assert (row["asset"], row["base"]) == (S.RECIPES[key].dcr, S.RECIPES[key].root)
        assert tuple(rows[p]["asset"] for p in row.get("parents", ())) == S.RECIPES[key].parents, key


def test_every_thing_can_be_named_and_has_its_creation_data():
    assert len(inv.ITEMS) > 950 and len(S.RECIPES) > 2000
    table = set(json.loads(S.GUID_FILE.read_text())["guids"])
    for key, item in inv.ITEMS.items():
        assert S.interface_count(item["guid_bytes"]) >= 1, key           # without it: no name, no picture
        assert item["guid_bytes"].hex() in table and struct.pack("<4I", *item["guid"]) == item["guid_bytes"], key
        assert item["asset_id"] == P.ds_asset_id(item["asset"]) and key == key.lower() and not set(key) & set(" ,*@+:~|;"), key
    for key, r in S.RECIPES.items():
        assert S.interface_count(r.guid_bytes) >= 1 and r.guid in table, key
    for what in (inv.ITEMS.values(), S.RECIPES.values()):
        guids = [v["guid_bytes"].hex() if isinstance(v, dict) else v.guid for v in what]
        assert len(set(guids)) == len(guids)


def test_what_the_file_says_about_weapons_and_slots():
    rows = cat.rows()
    gun = rows["rifle_lever_action"]
    assert (gun["name"], gun["magazine"], gun["slots"], gun["sort"]) == (
        "Harrison Repeater", 15, ["slot_primary1", "slot_primary2"], "rifle")
    assert gun["ammo"] == ["ammo_rifle_tier2", "ammo_rifle_tier3", "ammo_rifle_tier4"]
    assert rows["wooden_bow"]["ammo_slot"] == "slot_ammo_arrows" and rows["hat_t2"]["slots"] == ["slot_hat"]
    for key, r in rows.items():                          # every weapon, tool and piece of clothing for players has its slot
        if r["kind"] in ("weapon", "tool", "ammo", "clothing") and not r.get("flags"):
            assert r.get("slots") and r.get("name"), key
        if r["kind"] == "slot":
            assert r["takes"], key


def test_names():
    assert [cat.find(t, inv.ITEMS) for t in ("wooden_bow", "Short Bow", "dcr_weapon_woodenbow", "WOODEN-BOW")] == ["wooden_bow"] * 4
    assert cat.find("prop_os_generic_wooden_barrel_a", S.RECIPES) == "barrel"        # the hand-written name stays the name
    assert cat.find("Potato", inv.ITEMS) == "potato" and cat.find("no such thing", inv.ITEMS) is None
    said = cat.no_such("rifle_bolt", inv.ITEMS)
    assert "rifle_bolt_action" in said and len(said) < 400


def test_any_item_in_the_backpack():
    """Each item whose layout is recorded is written once; the others are left out with a warning and nothing else."""
    good = bad = 0
    guids = json.loads(S.GUID_FILE.read_text())["guids"]
    for key, item in inv.ITEMS.items():
        if key.startswith("slot_") or key == "backpack_small":
            continue
        if not cat.ready(key, inv.ITEMS):
            bad += 1
            continue
        rows = inv.Bag([(key, 1)])._instances(key)
        data = S.encode_ds_data(rows, 2, 0, guids.index(item["guid_bytes"].hex()), len(guids))
        assert rows[0]["interfaces"] == S.interface_count(item["guid_bytes"]) and data.num_bits > 100, key
        good += 1
    print(f"   ({good} items can be sent, {bad} wait for the layout of their script)")
    assert good > 600
    with Warnings("ds.inventory") as said:
        bag = with_env(inv.bag_from_env, ALTA_BAG="Harrison Repeater*1, ammo_rifle_tier2*50, makeshift_shelter*1, no_such_rifle*1")
    assert [(k, n) for _, k, n in bag.slots.values()] == [("rifle_lever_action", 1.0), ("ammo_rifle_tier2", 50.0)]
    assert len(said) == 2 and any("makeshift_shelter" in t for t in said) and any("near it" in t for t in said)


def test_any_thing_in_the_world():
    one, two = S.parse_spawns("prop_os_generic_wooden_barrel_a+@500,0|tomahawk_t1@600,0")
    assert one.recipe == "barrel" and one.ds["instances"][0]["state"]["branch_value"] == 0x28 and two.recipe == "tomahawk_t1"
    props = [r for r in S.RECIPES.values() if r.root == cat.PROP_ROOT]
    assert len(props) > 200 and {r.branch for r in props} == {0, 0x28} and all(r.branch or r.needs for r in props)
    prop = next(r for r in props if r.branch and r.key != "barrel")
    P.try_out(S.build_entities(S.parse_spawns(f"{prop.key}+@500,0")))
    try:
        S.parse_spawns("barrell@1,2")
    except KeyError as ex:
        assert "barrel" in str(ex) and len(str(ex)) < 500
    else:
        raise AssertionError("a wrong name was taken")


def test_without_the_file():
    """The old entries are all there is, and one warning says so."""
    before, cat._rows, names = cat._rows, None, dict(cat._names)
    cat._names.clear()
    try:
        with Warnings("ds.item_catalog") as said:
            with_env(cat.rows, ALTA_ITEM_CATALOG="Z:/not/there.json")
            table = {k: inv.ITEMS[k] for k in HAND}
            cat.add_items(table)
            assert len(said) == 1 and set(table) == set(HAND)
            assert cat.find("wooden_bow", table) == "wooden_bow" and cat.find("rifle", table) is None
            assert "wooden_bow" in cat.no_such("rifle", table)
        cat._rows = None
        with Warnings("ds.item_catalog") as said:
            assert with_env(cat.rows, ALTA_ITEM_CATALOG="0") == {} and not said
    finally:
        cat._rows = before
        cat._names.update(names)


class Hud:
    version = 0


def _world(contents, **env):
    world = Simulation()
    world.bag = inv.Bag(contents)
    for e in world.bag.entities():
        world.producer.add_entity(e)
    hud = Hud()
    return world, hud, with_env(lambda: give.Giver(world, hud, 3), **env)


def test_give():
    world, hud, giver = _world([("stone", 3), ("arrows_tier1", 90)], ALTA_GIVE_COMMANDS="1", ALTA_GIVE="")
    bag, prod = world.bag, world.producer
    old = [e.ds_data(1) for e in prod.entities.values() if e.entity_id == bag.backpack_id][0]
    assert giver.answer("hello there") is None and giver.answer("/giver x") is None
    assert giver.answer("/give short bow").startswith("Given: 1 Short Bow")
    assert 8000 in prod.entities and prod.entities[8000].ds_leader == 3 and len(bag.slots) == 2 and hud.version == 0
    world.step(0.6)                                      # the ledger names it half a second later
    assert bag.slots[2] == (8000, "wooden_bow", 1.0) and hud.version == 1
    bag.with_body(50)
    new = prod.entities[bag.backpack_id].ds_data(50)     # the backpack's next update has the new ledger in it
    assert new is not None and new.num_bits > old.num_bits
    giver.answer("!give arrows_tier1 130")               # 10 fill the stack, 100 and 20 are new ones
    assert bag.slots[1][2] == 100 and hud.version == 2
    world.step(0.6)
    assert [bag.slots[n][1:] for n in (3, 4)] == [("arrows_tier1", 100.0), ("arrows_tier1", 20.0)]
    assert sorted(e for e, _, _ in bag.slots.values()) == [61, 62, 8000, 8001, 8002] and hud.version == 3


def test_give_refuses():
    world, hud, giver = _world([("stone", 3)] * (inv.MOST_ITEMS - 1), ALTA_GIVE_COMMANDS="yes", ALTA_GIVE="")
    before = set(world.producer.entities)
    with Warnings("ds.give"):
        for text, why in (("/give", "say it like"), ("/give ropes", "near it: grapes"), ("/give rifel_bolt_action 3", "no room for 3 rifle_bolt_action"), ("/give makeshift_shelter", "no number"),
                          ("/give wooden_bow 3", "no room"), ("/give slot_primary1", "not a thing"), ("/give stone*0", "say it like")):
            assert why in giver.answer(text), (text, giver.answer(text))
    assert set(world.producer.entities) == before and not giver.waiting and hud.version == 0
    assert "Given" in giver.answer("/give wooden_bow") and "no room" in giver.answer("/give wooden_bow")
    world.room_bits = 100
    world, hud, giver = _world([], ALTA_GIVE_COMMANDS="1", ALTA_GIVE="")
    world.room_bits = 100
    assert "no room for another" in giver.answer("/give wooden_bow") and not giver.waiting


def test_the_room_does_not_drift():
    """What comes and goes takes its room and gives all of it back, also what the player had from the start."""
    world, hud, giver = _world([("stone", 3), ("potato", 5)], ALTA_GIVE_COMMANDS="1", ALTA_GIVE="")
    world.room_bits, bag = 40_000, world.bag

    def later(seconds=6.0):
        for _ in range(round(seconds * 10)):
            world.producer.produce_frame_bits()
            world.producer.arrived(world.producer.sent)
            world.step(0.1)
        return world.room_bits
    assert later() == 40_000
    stone = bag.slots.pop(0)                             # dropped: more room than at the start
    more = later()
    assert more > 40_000 + give.ROW_BITS and stone[0] not in world.producer.entities
    for _ in range(3):                                   # picked up, dropped, picked up ... always the same two numbers
        giver.give("stone", 3)
        assert later() == 40_000, world.room_bits
        bag.slots.pop(0)
        assert later() == more, world.room_bits


def test_a_full_backpack_can_be_emptied():
    """Whatever the last gift was, there is room for the sack of the first thing that is dropped."""
    from ds.world import spawns
    for room in range(9_000, 12_000, 500):
        world, hud, giver = _world([("stone", 3)], ALTA_GIVE_COMMANDS="1", ALTA_GIVE="")
        world.room_bits, answer = room, "Given"
        while "Given" in answer:
            answer = giver.answer("/give wooden_bow")
        assert "no room" in answer, answer
        world.add_thing(spawns.Spawn("stone", spawns.COAST_SPAWN))


def test_give_at_a_time():
    with Warnings("ds.give") as said:
        world, hud, giver = _world([], ALTA_GIVE_COMMANDS="", ALTA_GIVE="2:short bow*1, 3:potato*4, x:potato, 4:")
    assert len(said) == 2 and giver.answer("/give potato") is None         # the chat command is off
    for _ in range(40):
        world.step(0.1)
    assert [v[1:] for v in world.bag.slots.values()] == [("wooden_bow", 1.0), ("potato", 4.0)] and hud.version == 2


def test_a_given_item_in_the_messages():
    """The new item comes in a message of its own time, with script data, and once."""
    world, hud, giver = _world([("stone", 3)], ALTA_GIVE_COMMANDS="1", ALTA_GIVE="")
    prod = world.producer
    prod.produce_frame_bits(1)
    assert 60 in [e.entity_id for e in prod.sent.data]                      # the backpack, as at every join
    giver.answer("/give wooden_bow")
    prod.produce_frame_bits(2)
    assert [e.entity_id for e in prod.sent.data] == [8000]
    prod.produce_frame_bits(3)
    assert not prod.sent.data and 8000 in prod.entities
    world.step(0.6)
    world.bag.with_body(80)                              # what the server does when the HUD's version has moved
    prod.produce_frame_bits(80)
    assert [e.entity_id for e in prod.sent.data] == [59, 60, 61, 8000]


def test_a_word_that_is_no_name():
    said = {w: cat.guess(w, inv.ITEMS) for w in ("shotgun", "rifle", "axe", "carbine", "no such thing", "")}
    print(said)
    kinds = {w: cat.rows()[k].get("kind") for w, k in said.items() if k}
    assert kinds == {"shotgun": "weapon", "rifle": "weapon", "axe": "tool", "carbine": "weapon"}, said


def test_the_stack_bit():
    """Bit 9 of script 15 is "MaxStackCount > 1 || ForceFungible"; the backpack keeps what every game got."""
    def branch(key, **more):
        return next(i for i in inv.Bag([], **more)._instances(key) if i["script"] == 15)["state"]["branch_value"]
    assert {branch(k) for k in ("stone", "potato", "arrows_tier1", "ammo_rifle_tier2", "backpack_small")} == {0x220}
    assert {branch(k) for k in ("wooden_bow", "rifle_lever_action", "axe_t1", "hat_t2", "spear")} == {0x20}
    assert branch("consumable_random_weapon_mod_rifle") == 0x220 and branch("wooden_bow", branches={15: 0x220}) == 0x220


def test_a_key_right_after_giving():
    """The player's update is dated a few frames back: the new item's data is never dated before the item was there."""
    world, hud, giver = _world([("stone", 3)], ALTA_GIVE_COMMANDS="1", ALTA_GIVE="")
    prod, dates, write = world.producer, [], S.encode_ds_data
    prod.produce_frame_bits(50)
    giver.answer("/give wooden_bow")
    prod.produce_frame_bits(101)
    S.encode_ds_data = lambda rows, mode, offset, *more: (dates.append(offset), write(rows, mode, offset, *more))[1]
    try:
        world.bag.with_body(104, 10)
        prod.produce_frame_bits(104)
    finally:
        S.encode_ds_data = write
    assert dates == [10, 10, 3], dates                   # backpack, stone, bow


def test_given_items_still_go_together():
    """However many are given: when a window opens, the player, the backpack and every item fit in one message."""
    from tests.test_rejoin import Clock, Game, I_KEY, new_server, play_a_while, prod_of
    for things in ("", "|".join(["barrel@500,0"] * 6)):
        with Clock() as clock:
            server = with_env(new_server, ALTA_GIVE_COMMANDS="1")
            g = with_env(lambda: Game(server, 50001).join(), ALTA_GIVE_COMMANDS="1", ALTA_SPAWNS=things)
            clock.now += 5000.0                          # frame numbers that take the most room
            play_a_while(server, g, clock, 300_000)
            with Warnings("ds.give"):
                given = 0
                while server.giver.answer("/give wooden_bow").startswith("Given"):
                    given += 1
            play_a_while(server, g, clock, 300_100)
            play_a_while(server, g, clock, 300_200, I_KEY)
            data = prod_of(server, g)._data_frame
            assert given >= 4 and server.panels.open == "inventory" and not server.world_errors, (given, server.world_errors)
            assert {data[eid] for eid, _, _ in server.world.bag.slots.values()} == {data[3]} and len(server.world.bag.slots) == given + 2


def test_give_in_a_whole_join():
    """The real server and the stand-in game of test_rejoin.py: an item at a set time, one asked for in the chat."""
    from types import SimpleNamespace
    from ds import hud
    from ds.unreal.bitio import BitWriter
    from tests.test_rejoin import Clock, Game, new_server, play_a_while, prod_of

    def say(server, g, text):
        w = BitWriter()
        for part in ("", text):
            hud._text_param(w, part, True)
        before = len(server.transport.sent)
        server._chat(g.addr, 3, SimpleNamespace(name="ServerSendChatMessage", params=w.to_bytes(), param_bits=w.num_bits))
        return len(server.transport.sent) - before
    lines, build = [], hud.build_chat_message
    hud.build_chat_message = lambda **line: (lines.append(line), build(**line))[1]

    def play():
        with Clock() as clock:
            server = new_server()
            g = Game(server, 50001).join()
            prod, slots = prod_of(server, g), server.world.bag.slots
            play_a_while(server, g, clock, 300)
            assert sorted(slots) == [0, 1] and 8000 not in prod.entities
            for n in range(1, 4):
                play_a_while(server, g, clock, 300 + 125 * n)
            assert slots[2] == (8000, "wooden_bow", 1.0) and 8000 in prod.entities
            sent = server.panels.version
            assert say(server, g, "/give arrows_tier1 40") == 1 and lines[-1]["message"] == "Given: 40 Arrows"
            assert say(server, g, "hello") == 1 and lines[-1]["message"] == "hello"
            for n in range(4, 6):
                play_a_while(server, g, clock, 300 + 125 * n)
            assert slots[3] == (8001, "arrows_tier1", 40.0) and server.panels.version > sent and not server.world_errors
            assert prod._data_frame[60] == prod._data_frame[8001] == prod._data_frame[3]     # the last update held them all
    try:
        with_env(play, ALTA_GIVE="2:short bow*1", ALTA_GIVE_COMMANDS="1")
    finally:
        hud.build_chat_message = build


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)          # the warnings are part of the tests: not on the screen
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
