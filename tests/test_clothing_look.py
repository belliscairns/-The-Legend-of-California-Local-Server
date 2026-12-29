"""A look for the garments without a dictionary number (ds/world/clothing_look.py; ALTA_CLOTHING_MESHES, ALTA_CLOTHING_PICTURES,
ALTA_CLOTHING_TAGS).

The data, the rows, and a play-through in the whole server with a stand-in for the game: put on, take off, a refusal, a
save with a rejoin and a restart, and the switches off (the same bytes). No game, no port.
Standalone: `python tests/test_clothing_look.py [test_name ...]`."""
import hashlib
import json
import logging
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import clothing_icons as I, clothing_look as C, equipment as E, inventory, producer, sim, worn_look as W  # noqa: E402
from tests.support import FakeBag  # noqa: E402

BODY = [(0, 976, {"branch_bits": 4, "branch_value": 1})]
NO_NUMBER = ["albino_bear_hide_coat_unique", "boots_legion_sangre", "coat_legion_sangre", "dire_wolf_hide_coat_unique",
             "hat_fishing_01", "hat_legion_sangre", "hat_mining_hat_01", "shirt_legion_sangre"]
ARMS = ["albino_bear_hide_coat_unique", "coat_legion_sangre", "dire_wolf_hide_coat_unique", "gloves_legion_sangre",
        "shirt_black_panther_unique", "shirt_legion_sangre"]
OURS = ("ALTA_CLOTHING_MESHES", "ALTA_CLOTHING_PICTURES", "ALTA_CLOTHING_TAGS", "ALTA_WORN_LOOK", "ALTA_WORN_LOOK_BRANCH",
        "ALTA_CLOTHING_ICONS")


class Set:
    """These settings for a while; the announced numbers and worn_look's copy numbers as they were, afterwards."""

    def __init__(self, **settings):
        self.settings = settings

    def __enter__(self):
        self.env, self.announced = {k: os.environ.get(k) for k in OURS}, dict(producer.ANNOUNCED)
        for k in OURS:
            os.environ.pop(k, None)
        os.environ.update(self.settings)
        producer.ANNOUNCED.clear()
        W.reset()
        C.reset()                                            # the pictures that found no room: as a new program has it
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
        return self

    def __exit__(self, *_):
        for k, v in self.env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED.update(self.announced)
        W.reset()
        C.reset()


def dressed(*keys):
    worn = E.Equipment(FakeBag(keys), E.load_data())
    for n in range(len(keys)):
        worn.equip(n)
    return worn


def copies(worn, body=BODY):
    """{slot: the values of its copy of script 458, assets as numbers}"""
    out = W.with_worn(body, 3, worn)
    by_number = {number: slot for slot, (_e, _k, number) in W._numbers.items()}
    return {by_number[n]: {m: ([a.netid for a in v.items] if isinstance(v, inventory.ListOf) else v.netid)
                           for m, v in state["var_values"].items()} for n, script, state in out if script == W.APPLIER}


# --- the data ------------------------------------------------------------------------------------------------------------
def test_the_data_names_every_garment_and_no_number_twice():
    with Set():
        data, items = C._data(), E.load_data()
        clothing = {k: v for k, v in items.items() if any(t.startswith("Apparel_") for t in v.get("types", ()))}
        assert len(clothing) == 41 and len(data["meshes"]) == 15 and len(data["pictures"]) == 17
        numbers = [r["number"] for r in data["meshes"].values()] + [r["number"] for r in data["pictures"].values() if "number" in r]
        assert len(set(numbers)) == len(numbers) == 31 and min(numbers) == 22000 and max(numbers) == 22035
        assert all(C.MESH_FIRST <= r["number"] <= C.MESH_LAST for r in data["meshes"].values())
        for row in (*data["meshes"].values(), *(r for r in data["pictures"].values() if "number" in r)):
            name = row["path"].rsplit("/", 1)[1]
            assert name.split(".")[0] == name.split(".")[1], row["path"]                # "/Game/folder/Name.Name"
            assert sim.name_to_netid(row["path"]) is None, f"{name} has a number of the dictionary: it must not be announced"
        (plain,) = [k for k, r in data["pictures"].items() if "number" not in r]
        assert plain == "shirt_t4" and sim.name_to_netid(data["pictures"][plain]["path"]) is not None
        said = C.report()
        assert said["announced"] == NO_NUMBER and said["arms_announced"] == ARMS and said["tags_announced"] == ["boots_legion_sangre"]
        assert said["no_look"] == ["test_equip_item"] and len(said["drawn"]) == 32 and len(said["arms"]) == 14
        assert sorted(set(said["pictures"]) | set(I._icons())) == sorted(k for k in clothing if k != "test_equip_item")
        assert not set(said["pictures"]) & set(I._icons()), "a garment has one picture, in one of the two files"
        for key in clothing:                                 # the names the rows are found by are the ones of equipment.json
            row = clothing[key]
            assert row.get("mesh_3p_number") is not None or row.get("mesh_3p") in data["meshes"] or key == "test_equip_item", key
    print("41 garments: 32 drawn by the dictionary, 8 by an announced mesh object, 1 has none; 40 pictures: OK")


def test_a_number_costs_84_bits_in_every_message():
    for many in (1, 3, 8):
        w, empty = producer.BitWriter(), producer.BitWriter()
        rows = list(C._data()["meshes"].values())[:many]
        producer.write_announced(w, {r["number"]: producer.ds_asset_id(r["path"]) for r in rows})
        producer.write_announced(empty, {})
        assert w.num_bits - empty.num_bits == many * C.NUMBER_BITS == many * 84
        back = producer.read_announced(producer.BitReader(w.to_bytes(), w.num_bits))
        assert back == {r["number"]: producer.ds_asset_id(r["path"]) for r in rows}
    print("an announced mesh object or picture: 84 bits in every message: OK")


# --- the rows ------------------------------------------------------------------------------------------------------------
def test_off_the_rows_are_the_very_same():
    for word in (None, "0", "off", "", "no"):
        with Set(ALTA_WORN_LOOK="1", **({} if word is None else {"ALTA_CLOTHING_MESHES": word})):
            worn = dressed("hat_mining_hat_01", "coat_legion_sangre", "shirt_t1")
            rows = W.plan(worn)
            assert C.mode() == "" and C.fill(rows, worn) is rows and C.fill(rows, worn, send=False) is rows
            assert copies(worn) == {"shirt": {W.MMO_3P: 1830, W.MMO_1P: 2655}} and not producer.ANNOUNCED
            assert "not drawn: coat_legion_sangre, hat_mining_hat_01" in W.answer(worn)
            producer.ANNOUNCED[19900] = "somebody's"
            told = list(worn.listeners)
            C.joined(worn)                                   # the two lines in equipment.py: nothing while it is off
            C.told(worn)
            worn.load(worn.dump())
            assert producer.ANNOUNCED == {19900: "somebody's"} and worn.listeners == told and not C._watched(worn)
            del producer.ANNOUNCED[19900]
    with Set(ALTA_CLOTHING_ICONS="1"):
        assert not C.pictures_on() and C.picture_values("hat_raccoon_hat") == {} and I.values("hat_raccoon_hat", 2) == {}
        assert I.values("hat_t2", 2) and not producer.ANNOUNCED
    print("off: the same rows, nothing announced, no picture more: OK")


def test_the_eight_are_drawn_and_announced_while_worn():
    with Set(ALTA_WORN_LOOK="1", ALTA_CLOTHING_MESHES="1"):
        table = C._data()["meshes"]
        for key in NO_NUMBER:
            worn = dressed(key)
            (slot,) = worn.worn
            row = worn.items[key]
            number = table[row["mesh_3p"]]["number"]
            assert copies(worn) == {slot: {W.MMO_3P: number}}, key          # "1": no first-person mesh object, no tag
            assert producer.ANNOUNCED == {number: producer.ds_asset_id(table[row["mesh_3p"]]["path"])}, key
            assert "not drawn" not in W.answer(worn) and key in W.answer(worn)
            worn.unequip(slot)
            assert copies(worn) == {} and not producer.ANNOUNCED, "taken off: the copy ends, the number is no longer said"
        worn = dressed("hat_t2", "shirt_t1", "gloves_legion_sangre")        # the dictionary has theirs: nothing is announced
        assert copies(worn) == {"hat": {W.MMO_3P: 2952}, "shirt": {W.MMO_3P: 1830, W.MMO_1P: 2655}, "gloves": {W.MMO_3P: 3636}}
        assert not producer.ANNOUNCED
        worn = dressed("test_equip_item")
        assert copies(worn) == {} and not producer.ANNOUNCED and "not drawn: test_equip_item" in W.answer(worn)
        worn = dressed("hat_mining_hat_01")
        rows = W.plan(worn)
        assert rows[0]["mesh_3p"] is None, "worn_look.plan itself is as it was: other_player.py sends its numbers unannounced"
        assert C.fill(rows, worn, send=False) == rows and not producer.ANNOUNCED, "only asked: nothing is announced by it"
        assert "not drawn: hat_mining_hat_01" in W.answer(worn), "and /gear look says what is on the body NOW"
        C.joined(worn)                                       # the join announces what is worn, before any message
        assert producer.ANNOUNCED == {22011: producer.ds_asset_id(C._data()["meshes"]["MMO_Hat_01_Mining_01"]["path"])}
        assert C.fill(rows, worn, send=False)[0]["mesh_3p"] == 22011 and rows[0]["mesh_3p"] is None
        assert "not drawn" not in W.answer(worn) and copies(worn) == {"hat": {W.MMO_3P: 22011}}
    print("each of the 8: a copy of 458 with its announced mesh object while worn, gone with it: OK")


def test_arms_and_the_colour_tag():
    with Set(ALTA_WORN_LOOK="1", ALTA_CLOTHING_MESHES="arms"):
        table = C._data()["meshes"]
        for key in ARMS:
            worn = dressed(key)
            (slot,) = worn.worn
            row = worn.items[key]
            first = table[row["mesh_1p"]]["number"]
            third = row.get("mesh_3p_number") or table[row["mesh_3p"]]["number"]
            assert copies(worn) == {slot: {W.MMO_3P: third, W.MMO_1P: first}}, key
            assert set(producer.ANNOUNCED) == {n for n in (first, third) if n >= 22000}, key
        worn = dressed("boots_legion_sangre")
        assert copies(worn) == {"boots": {W.MMO_3P: 22002}}, "the tag only with ALTA_WORN_LOOK=tags"
    gloves = {W.MMO_3P: 7723, W.MMO_1P: 10195, W.TAGS: [8160, 6058]}                     # tags of the dictionary: as before
    for meshes in ("1", "arms"):
        # An ANNOUNCED tag is a form of its own (never sent): not with tags and the meshes alone, only with its own switch
        with Set(ALTA_WORN_LOOK="tags", ALTA_CLOTHING_MESHES=meshes):
            worn = dressed("boots_legion_sangre", "gloves_t3")
            assert not C.tags_on() and copies(worn) == {"boots": {W.MMO_3P: 22002}, "gloves": gloves}, meshes
            assert set(producer.ANNOUNCED) == {22002}, "no announced tag without ALTA_CLOTHING_TAGS"
        with Set(ALTA_WORN_LOOK="tags", ALTA_CLOTHING_MESHES=meshes, ALTA_CLOTHING_TAGS="1"):
            worn = dressed("boots_legion_sangre", "gloves_t3")
            assert C.tags_on() and copies(worn) == {"boots": {W.MMO_3P: 22002, W.TAGS: [22003]}, "gloves": gloves}, meshes
            assert set(producer.ANNOUNCED) == {22002, 22003}
            worn.unequip("boots")
            assert copies(worn) == {"gloves": gloves} and not producer.ANNOUNCED, "taken off: the tag's number goes with the mesh's"
    with Set(ALTA_WORN_LOOK="1", ALTA_CLOTHING_MESHES="1", ALTA_CLOTHING_TAGS="1"):
        assert copies(dressed("boots_legion_sangre")) == {"boots": {W.MMO_3P: 22002}}, "worn_look sends no tags at all with =1"
        assert set(producer.ANNOUNCED) == {22002}
    for more in ({}, {"ALTA_CLOTHING_TAGS": "1"}):               # without the meshes the boots have no copy: the tag switch alone is nothing
        with Set(ALTA_WORN_LOOK="tags", **more):
            assert copies(dressed("boots_legion_sangre", "gloves_t3")) == {"gloves": gloves} and not producer.ANNOUNCED
    print("arms: the 6 first-person mesh objects; the boots' announced tag only with ALTA_CLOTHING_TAGS beside tags: OK")


def test_a_full_set_goes_through_the_writer():
    """The Legion Sangre set, all six: the copies go through the same writer as every script of the body."""
    from ds.world import script_state
    with Set(ALTA_WORN_LOOK="tags", ALTA_CLOTHING_MESHES="arms", ALTA_CLOTHING_TAGS="1"):
        worn = dressed(*(f"{part}_legion_sangre" for part in ("hat", "coat", "shirt", "gloves", "pants", "boots")))
        added = W.with_worn([], 3, worn)
        assert len(added) == 6 and len(producer.ANNOUNCED) == 8
        for _n, script, state in added:
            assert script == 458 and state["branch_value"] == 3
            assert script_state.fitting_values(state, script) == state["var_values"]
        bits = producer.encode_ds_payload(added, 2).num_bits
        with_numbers = [(n, s, dict(state, var_values={m: (inventory.AssetRef(2952) if isinstance(v, inventory.AssetRef) else v)
                                                       for m, v in state["var_values"].items()})) for n, s, state in added]
        plain = producer.encode_ds_payload([(n, s, dict(state, var_values={m: v for m, v in state["var_values"].items() if m != W.TAGS}))
                                            for n, s, state in with_numbers], 2).num_bits
        assert producer.encode_ds_payload([r for r in with_numbers], 2).num_bits == bits, "an announced number is as long as one of the dictionary"
        print(f"the Legion Sangre set: six copies, {bits} bits in the body's data ({plain} without the tag), "
              f"{len(producer.ANNOUNCED) * C.NUMBER_BITS} bits of numbers in every message: OK")


def test_no_room_no_number_and_a_taken_number():
    with Set(ALTA_WORN_LOOK="1", ALTA_CLOTHING_MESHES="1"):
        real = C._room
        try:
            C._room = lambda numbers, kept=0: False
            worn = dressed("hat_mining_hat_01", "shirt_t1")
            assert copies(worn) == {"shirt": {W.MMO_3P: 1830, W.MMO_1P: 2655}} and not producer.ANNOUNCED, "full: it keeps no look"
        finally:
            C._room = real
        assert "hat" not in copies(worn) and not producer.ANNOUNCED, "a message being built never announces by itself"
        worn.unequip("shirt")                                # the next change (or the next join) asks again
        assert copies(worn) == {"hat": {W.MMO_3P: 22011}} and 22011 in producer.ANNOUNCED, "room again: it is drawn"
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED[22009] = "somebody else's text"
        worn = dressed("hat_fishing_01")
        assert copies(worn) == {} and producer.ANNOUNCED == {22009: "somebody else's text"}, "a number never changes its meaning"
    with Set(ALTA_CLOTHING_ICONS="1", ALTA_CLOTHING_PICTURES="1"):
        real = C._room
        try:
            C._room = lambda numbers, kept=0: False
            assert I.values("hat_raccoon_hat", 2) == {} and not producer.ANNOUNCED
        finally:
            C._room = real
        # Room again. The item's data is written again and again, inside the message build too (inventory.py): a picture
        # that found no room at its first asking is never announced by another asking (test_a_refused_picture_comes_with_the_room).
        for _ in range(3):
            assert I.values("hat_raccoon_hat", 2) == {} and not producer.ANNOUNCED, "only a look for room (_look) changes a no"
        bag = inventory.Bag([("hat_raccoon_hat", 1)])
        for _ in range(2):                                   # the item's own data, as it is made each time it is written
            assert I.OVERRIDE_ICON not in bag._instances("hat_raccoon_hat")[1]["state"]["var_values"], "the item does not grow"
        assert not producer.ANNOUNCED
        assert I.values("hat_mining_hat_01", 2) and set(producer.ANNOUNCED) == {22030}, "another garment is asked for itself"
        C.reset()                                            # the server was started again
        assert I.values("hat_raccoon_hat", 2) and set(producer.ANNOUNCED) == {22030, 22031}
        assert I.values("hat_raccoon_hat", 2)[I.OVERRIDE_ICON].netid == 22031, "decided once: yes, and it stays"
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED[22031] = "somebody else's text"
        C.reset()
        assert I.values("hat_raccoon_hat", 2) == {} == I.values("hat_raccoon_hat", 2)
        assert producer.ANNOUNCED == {22031: "somebody else's text"}, "a number never changes its meaning"
    print("no room or a taken number: the piece keeps the look it had, nothing is announced, a picture is decided once: OK")


def test_the_room_is_asked_of_the_world():
    from ds.world import gameplay

    class World:
        room_bits = 10_000

        def __init__(self, used):
            self.used = used

        def used_bits(self, wild=True):
            return self.used + (5_000 if wild else 0)        # five wild animals or so: they make room by themselves

    class Last:
        pass
    real, now = gameplay._last, E._now
    try:
        with Set(ALTA_WORN_LOOK="1", ALTA_CLOTHING_MESHES="1"):
            gameplay._last = E._now = None
            assert C._world() is None and C._room(5), "nobody to ask: yes"
            gameplay._last = Last()
            gameplay._last.world = World(10_000 - C.ROOM_KEPT - 3 * C.NUMBER_BITS)
            assert C._world() is gameplay._last.world and C._room(3) and not C._room(4)
            # the numbers of this module that are announced already take their bits of every message too: they are counted
            producer.ANNOUNCED[22011], producer.ANNOUNCED[22030], producer.ANNOUNCED[19900] = 1, 2, "somebody's"
            assert C._own_bits() == 2 * C.NUMBER_BITS and C._room(1) and not C._room(2)
            producer.ANNOUNCED.clear()
            gameplay._last.world.room_bits = None
            assert C._room(99), "no limit"
            # During a join gameplay knows no world yet (from_env sets _last at its end): the join hook gives the server's
            gameplay._last = None
            E._now = worn = dressed("hat_mining_hat_01", "coat_legion_sangre")
            small = World(10_000 - C.ROOM_KEPT - 1 * C.NUMBER_BITS)     # room for ONE number more
            worn.load(worn.dump())                           # the save is read before the join hook: nothing yet, nobody to ask
            assert not producer.ANNOUNCED and not C._watched(worn) and C._world() is None
            C.joined(worn, small)
            assert C._world() is small, "the teller keeps the world the join gave"
            # the coat (asked first, from the skin outwards) took the room; the hat's asking counted the coat's number
            assert set(producer.ANNOUNCED) == {22004}, "two pieces at one join are not each told there is room for one"
            assert copies(worn) == {"coat": {W.MMO_3P: 22004}} and set(producer.ANNOUNCED) == {22004}
            small.used -= C.NUMBER_BITS                      # room for one more
            worn.unequip("hat")
            worn.equip(next(n for n, row in worn.bag.slots.items() if row[1] == "hat_mining_hat_01"))
            assert set(producer.ANNOUNCED) == {22004, 22011}, "the next change asks again"
            assert copies(worn) == {"coat": {W.MMO_3P: 22004}, "hat": {W.MMO_3P: 22011}}
            bigger = World(0)
            C.joined(worn, bigger)                           # the next join of the same Equipment: its world, one teller
            assert C._world() is bigger and sum(isinstance(t, C._Teller) for t in worn.listeners) == 1
    finally:
        gameplay._last, E._now = real, now
    print("the room: what the world has left, less 2,000 bits and less this module's own numbers; at a join the world the hook gave: OK")


# --- the pictures ----------------------------------------------------------------------------------------------------------
def test_the_seventeen_pictures():
    with Set(ALTA_CLOTHING_ICONS="1", ALTA_CLOTHING_PICTURES="1"):
        table = C._data()["pictures"]
        for key, row in table.items():
            before = dict(producer.ANNOUNCED)
            got = I.values(key, 2)
            assert list(got) == [I.OVERRIDE_ICON] and isinstance(got[I.OVERRIDE_ICON], inventory.AssetRef), key
            if "number" in row:
                assert got[I.OVERRIDE_ICON].netid == row["number"] and producer.ANNOUNCED[row["number"]] == producer.ds_asset_id(row["path"])
            else:
                assert got[I.OVERRIDE_ICON].netid == sim.name_to_netid(row["path"]) and producer.ANNOUNCED == before
            assert I.values(key, 1) == {}, "only in the Simulated form, as the pictures of today"
        assert len(producer.ANNOUNCED) == 16 and all(C.PICTURE_FIRST <= n <= C.PICTURE_LAST for n in producer.ANNOUNCED)
        assert I.values("hat_t2", 2)[I.OVERRIDE_ICON].netid == sim.name_to_netid(I._icons()["hat_t2"]), "the 23 of today: as they were"
        assert I.values("stone", 2) == {} and I.values("test_equip_item", 2) == {}
        C.fill([], dressed(), send=True)                     # what tidies the mesh numbers leaves the pictures alone
        assert len(producer.ANNOUNCED) == 16
    with Set(ALTA_CLOTHING_PICTURES="1"):
        assert I.values("hat_raccoon_hat", 2) == {} and not producer.ANNOUNCED, "not without ALTA_CLOTHING_ICONS"
    print("17 pictures: 16 announced, shirt_t4 by its dictionary number; nothing without the icons switch: OK")


def test_the_item_carries_its_picture():
    """The backpack's own writer: the item's script 15 has member 9, and the thing can be written."""
    def tile(key):
        bag = inventory.Bag([(key, 1)])
        entity = bag._entity(bag.slots[0][0], key, 1)
        return entity, producer.WorldStateProducer.build_entity(entity, 5, producer.WorldStateProducer.script_data(entity, 5)).num_bits
    with Set(ALTA_CLOTHING_ICONS="1"):
        _, black = tile("hat_raccoon_hat")
        assert not producer.ANNOUNCED
    with Set(ALTA_CLOTHING_ICONS="1", ALTA_CLOTHING_PICTURES="1"):
        _, shown = tile("hat_raccoon_hat")
        assert producer.ANNOUNCED == {22031: producer.ds_asset_id(C._data()["pictures"]["hat_raccoon_hat"]["path"])}
        _, known = tile("hat_t2")
        assert shown > black and len(producer.ANNOUNCED) == 1
        print(f"a hat's tile: {black} bits black, {shown} with its announced picture (and 84 in every message); "
              f"one of the dictionary {known}: OK")


# --- the whole server ------------------------------------------------------------------------------------------------------
def on_the_wire(message):
    """(the numbers a world message announces, the entities whose script data it carries), both read from the message's own bits
    with the reader of the message (producer.decode_message): what goes out, not what the server meant to write. An entity's script
    data is stepped over by the length written before it; its values cannot be read back without the game's list of types."""
    said, real = [], (producer.read_announced, producer.decode_ds_data)

    def announced(r):
        said.append(real[0](r))
        return said[-1]

    def stepped_over(r):                                     # the head that producer.encode_ds_data and changes.encode write
        r.read_bits(2), producer.read_small(r)
        if r.read_bit():                                     # built on an earlier update (ALTA_CHANGES_ONLY)
            producer.read_small(r)
        producer.read_small(r)
        assert not r.read_bit(), "the optional block is never sent"
        r.read_bits(producer.read_netid(r))
        return {}
    producer.read_announced, producer.decode_ds_data = announced, stepped_over
    try:
        (body,) = producer.decode_message(message.to_bytes(), message.num_bits).bodies
    finally:
        producer.read_announced, producer.decode_ds_data = real
    return said[0], {e.entity_id for e in body.entities if e.has_ds_data}


class Heard:
    """What the body is sent as copies of 458, and what each message announces, in the order of the sending.

    `events`, in this order for one message: ("body", rows) each time the body's script data is written; ("message", numbers) when
    the message is made; ("carried", (frame, rows, numbers)) when that message has the body's script data in it. The numbers, and
    whether the body's data is in the message, are read from the bits of the message (on_the_wire).

    Why it reads the bits (MEASURED 28 December 2026, offline): until then a message was known at the writer of the block, by
    `numbers is producer.ANNOUNCED`, and the body's data was held against "the next block written". Since ALTA_NUMBERS_ONCE came
    (f3ef772) producer.produce_frame_bits writes a message from a COPY of that dictionary, so the only block still seen was the one
    of the empty message that measures the room, which is written BEFORE the body's data. The data of one frame was then held
    against the numbers of the frame after it, and taking a hat off looked like a number that went out unannounced; a block that
    really lacked a number would not have been seen at all."""

    def __enter__(self):
        maker = producer.WorldStateProducer
        self.events, self.grown = [], []
        self.real = producer.encode_ds_data, maker.__dict__["script_data"], maker.produce_frame_bits
        self.fit = maker._fit
        asked, written = [], [None]                          # whose data is asked for now; {entity: rows} of the message being made

        def fit(prod, *a, **k):                              # the room of the message is measured before this is called
            before = set(producer.ANNOUNCED)
            try:
                return self.fit(prod, *a, **k)
            finally:
                self.grown += sorted(n for n in set(producer.ANNOUNCED) - before if 22000 <= n <= 22049)

        def script_data(ent, frame):                         # READ: every script data of a message is asked for here
            asked.append(ent.entity_id)
            try:
                return self.real[1].__func__(ent, frame)
            finally:
                asked.pop()

        def data(instances, *a, **k):
            if any(isinstance(i, tuple) and len(i) == 3 and i[1] == 976 for i in instances):
                rows = [(i[0], {m: ([x.netid for x in v.items] if isinstance(v, inventory.ListOf) else v.netid)
                                for m, v in (i[2].get("var_values") or {}).items()}) for i in instances if i[1] == W.APPLIER]
                self.events.append(("body", rows))
                if written[0] is not None and asked:
                    written[0][asked[-1]] = rows
            return self.real[0](instances, *a, **k)

        def message(prod, *a, **k):                          # READ server.py _send_world_message: the one maker of a message that goes out
            written[0] = {}
            try:
                bits = self.real[2](prod, *a, **k)
            finally:
                mine, written[0] = written[0], None
            numbers, with_data = on_the_wire(bits)
            self.events.append(("message", numbers))
            # Written for this message and left out of it (no room): it was never sent, and is asked for anew for the message it goes in.
            self.events += [("carried", (prod.frame_index, rows, numbers)) for entity, rows in mine.items() if entity in with_data]
            return bits
        producer.encode_ds_data = data
        maker._fit, maker.script_data, maker.produce_frame_bits = fit, staticmethod(script_data), message
        return self

    def __exit__(self, *_):
        maker = producer.WorldStateProducer
        producer.encode_ds_data, maker.script_data, maker.produce_frame_bits = self.real
        maker._fit = self.fit

    def body(self):
        return next((rows for kind, rows in reversed(self.events) if kind == "body"), [])

    def meshes(self):
        return sorted(v[W.MMO_3P] for _n, v in self.body())

    def never_unannounced(self):
        """Every number of ours in the body's data is announced in the very message that carries it. -> how many such messages."""
        checked = 0
        for kind, row in self.events:
            if kind != "carried":
                continue
            frame, rows, numbers = row
            used = {x for _i, v in rows for m in v.values() for x in (m if isinstance(m, list) else [m]) if x >= 22000}
            assert used <= set(numbers), (f"frame {frame}: the body's data uses {sorted(used - set(numbers))}, and its own message "
                                          f"announces only {sorted(n for n in numbers if n >= 22000)}")
            checked += bool(used)
        return checked


def settings(**more):
    from tests.test_everything import switches
    # Without this file's own switches unless `more` names them: the start file sets two of them itself since 25 December.
    bat = {k: v for k, v in switches().items() if k not in ("ALTA_CLOTHING_MESHES", "ALTA_CLOTHING_PICTURES", "ALTA_CLOTHING_TAGS")}
    return {**bat, "ALTA_START_KIT": "game", "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", **more}


def new_program():
    """What a run of the server keeps between its joins, as a program that was just started has it: no join before
    (gameplay._last, progression._last), nothing kept from one (their _kept, which goes BEFORE the save file), no
    Equipment, no copy numbers, no picture without room. One() itself empties producer.ANNOUNCED."""
    from ds.world import gameplay, progression
    progression._last, progression._kept, gameplay._last, gameplay._kept = None, {}, None, {}
    E._now = None
    W.reset()
    C.reset()


def put_on(g, key, seconds=1.0):
    """/give and a right click on it in the backpack (item_moves.use, the same way the game's own message takes)."""
    s = g.server if hasattr(g, "server") else g.s
    said = s._command(f"/give {key}")
    assert said.startswith("Given"), said
    wait(g, 1.5)
    bag = s.world.bag
    slot = next(n for n, row in sorted(bag.slots.items()) if row[1] == key)
    done = s.item_moves._try("test", lambda: s.item_moves.use(bag, slot))
    wait(g, seconds)
    return done


def wait(g, seconds):
    g.play(seconds=seconds) if hasattr(g, "server") else g.play(None, seconds)


def test_the_listener_reads_what_goes_out():
    """Heard itself, on one body with a Miner's Hat and three messages. The second is written without the hat's number in its own
    block while the block of the empty message that measures the room has it: that is found. The third has no room for the body's
    data: data that was written and not sent is held against nothing."""
    with Set(ALTA_WORN_LOOK="1", ALTA_CLOTHING_MESHES="1"), Heard() as heard:
        worn = dressed("hat_mining_hat_01")
        body = producer.Entity(entity_id=3, archetype="DR_PlayerBody")
        body.ds_data = lambda frame: producer.encode_ds_data(W.with_worn(BODY, 3, worn), 2)
        prod = producer.WorldStateProducer()
        prod.add_entity(body)
        prod.produce_frame_bits(max_bits=20_000)
        assert [kind for kind, _ in heard.events] == ["body", "message", "carried"] and heard.meshes() == [22011]
        assert heard.events[1][1] == producer.ANNOUNCED and 22011 in producer.ANNOUNCED and heard.never_unannounced() == 1
        maker, written = producer.WorldStateProducer, []
        real = maker.__dict__["build_body"]

        def without_the_hat(*a, numbers=None, **k):          # the fault: only a message written from a copy of the numbers lacks one
            written.append(numbers)
            return real.__func__(*a, numbers=numbers and {n: what for n, what in numbers.items() if n != 22011}, **k)
        maker.build_body = staticmethod(without_the_hat)
        try:
            prod.produce_frame_bits(max_bits=20_000)
        finally:
            maker.build_body = real
        assert written[0] is None and 22011 in written[1], "the measuring block is written from producer.ANNOUNCED itself, with the hat"
        try:
            heard.never_unannounced()
        except AssertionError as found:
            assert "frame 2" in str(found) and "[22011]" in str(found), found
        else:
            raise AssertionError("a number that the message itself leaves out was not noticed")
        del heard.events[:]
        prod.produce_frame_bits(max_bits=300)                # no room: the body's data is written, and waits
        assert [kind for kind, _ in heard.events] == ["body", "message"] and heard.never_unannounced() == 0
    print("the listener reads the message itself: a number its block lacks is found, data that was not sent counts for nothing: OK")


def test_played_through():
    _played_through()


def _played_through(game=None, **more):
    """`game`: another stand-in than tests/test_trade_play.Started; `more`: switches on top. -> (the Heard, the server)"""
    from ds.world import paper_doll as D
    from ds.world.item_moves import Refused
    from tests.test_trade_play import Started
    with Heard() as heard, (game or Started)(**settings(ALTA_CLOTHING_MESHES="arms", ALTA_CLOTHING_PICTURES="1", **more)) as g:
        s = g.server
        g.play(seconds=7.0)
        worn, bag, doll = s.equipment, s.world.bag, s.paper_doll
        assert set(worn.worn) == {"pants", "shirt"} and heard.meshes() == [2601, 4787], (worn.worn, heard.body())
        assert not [n for n in producer.ANNOUNCED if 22000 <= n <= 22049], "the starting clothes need nothing announced"
        room = s.world.room_bits - s.world.used_bits()
        # a right click on the Miner's Hat: worn, drawn with its announced mesh object, at once
        assert put_on(g, "hat_mining_hat_01")
        assert worn.worn["hat"][1] == "hat_mining_hat_01" and heard.meshes() == [2601, 4787, 22011], heard.body()
        assert 22011 in producer.ANNOUNCED and 22030 in producer.ANNOUNCED, "its mesh object and its picture"
        assert "not drawn" not in s._command("/gear look")
        # a coat with sleeves for the arms, by a drag onto its place round the body
        assert s._command("/give albino_bear_hide_coat_unique").startswith("Given")
        g.play(seconds=1.5)
        at = {place: D.FIRST + n for n, place in enumerate(D.PLACES)}
        coat = next(n for n, row in bag.slots.items() if row[1] == "albino_bear_hide_coat_unique")
        move = lambda src, slot, dst, to: D.answer(s.item_moves, "Move", {"SourceContainer": src, "SourceSlot": slot,  # noqa: E731
                                                                           "DestinationContainer": dst, "DestinationSlot": to}, 0)
        try:                                                 # the refusal: a coat is no hat; nothing changes
            move(bag.backpack_id, coat, at["slot_hat"], 0)
            raise AssertionError("a coat went onto the head")
        except Refused:
            pass
        g.play(seconds=0.5)
        assert "coat" not in worn.worn and 22000 not in producer.ANNOUNCED and heard.meshes() == [2601, 4787, 22011]
        assert move(bag.backpack_id, coat, at["slot_coat"], 0)
        g.play(seconds=1.0)
        assert heard.meshes() == [2601, 4787, 22000, 22011]
        assert next(v for _n, v in heard.body() if v[W.MMO_3P] == 22000)[W.MMO_1P] == 22001, "the sleeves for first person"
        assert {22000, 22001, 22011} <= set(producer.ANNOUNCED)
        # the hat off again: its copy ends and its mesh number is no longer said; its picture stays (the tile is in the backpack)
        assert "taken off" in g.say("/unequip hat", 1.0)
        assert heard.meshes() == [2601, 4787, 22000] and 22011 not in producer.ANNOUNCED and 22030 in producer.ANNOUNCED
        # dead and awake again: the clothes are still on the body
        g.say("/kill", 1.0)
        assert s.health.down and heard.meshes() == [2601, 4787, 22000]
        g.say("/respawn", 3.0)
        assert not s.health.down and heard.meshes() == [2601, 4787, 22000]
        assert heard.never_unannounced() >= 4 and s.world_errors == 0, "the body's data with one of our numbers went out"
        assert heard.grown == [], "a number was announced while a message was built: that message may be over its limit"
        used = room - (s.world.room_bits - s.world.used_bits())
        assert not [x for x in g.faults.lines if "CLOTHING" in x or "WORN" in x or "DOLL" in x], g.faults.lines
        ours = sorted(n for n in producer.ANNOUNCED if 22000 <= n <= 22049)
        print(f"played through: put on by a right click and by a drag, a refusal, taken off, dead and back. Announced now: {ours}, "
              f"{len(ours) * C.NUMBER_BITS} bits in every message; the things took {used} bits of the room more: OK")
    return heard, s


# The six switches for less in every message that switches/swarm17_switches.bat turns on (28 December 2026), and ALTA_WORLD_SHARE, which
# ALTA_ROOM_WAITS needs and the owner's start files set (never_sent_switches.bat). Written out here: the owner is told to take the
# lines out of his file one at a time if the game closes, and this test is to go on asking the same thing then.
LESS = {"ALTA_WORLD_SHARE": "1", "ALTA_CHANGES_ONLY": "1", "ALTA_CARRIED_CHANGED": "1", "ALTA_NUMBERS_ONCE": "1", "ALTA_OWN_STILL": "1",
        "ALTA_HEAL_EVERY": "0.25", "ALTA_ROOM_WAITS": "1"}


def confirming(lose=lambda n: False):
    """tests/test_trade_play.Started with a game that takes the server's packets, so that its next packet says which of them came
    (as tests/test_world_still.Eyes does it). MEASURED 28 December 2026: the game of Started takes none, the server is then never told
    that a message arrived or was lost, and ALTA_NUMBERS_ONCE, ALTA_CHANGES_ONLY and ALTA_CARRIED_CHANGED leave nothing out at all.
    `lose(n)`: is the n-th packet lost on the way? A message of several packets is lost with any one of them."""
    from tests.test_clicks import frame_number, message
    from tests.test_trade_play import Started

    class Confirming(Started):
        taken = packets = 0

        def play(self, *buttons, shots=(), seconds=0.4):
            for _ in range(round(seconds * 30)):
                self.clock.now += 1 / 30
                self.game.say(*message(frame_number(self.server), buttons, []), channel=3, name="AltaNetwork", index=None, reliable=False)
                self.server.send_world_heartbeats()
                new = self.server.transport.to(self.game.addr)[self.taken:]
                self.taken += len(new)
                for data in new:
                    self.packets += 1
                    if self.game.hs.parse(data) is None and not lose(self.packets):
                        self.game.codec.unwrap_packet(data)
            return []
    return Confirming


def test_played_through_with_less_in_every_message():
    """The same visit with the six switches on and a game that confirms what it gets, once with every packet and once with one in 23
    lost. No message with the body's data in it leaves out a number that the data uses, also when ALTA_NUMBERS_ONCE has taken the
    confirmed numbers out of the messages before it, and when ALTA_CHANGES_ONLY writes only the copies that changed. Offline only."""
    for name, lose in (("every packet arrives", lambda n: False), ("one packet in 23 is lost", lambda n: n % 23 == 0)):
        producer.ANNOUNCED.clear()
        new_program()                                        # the visit before this one left its coat on, and the program keeps that
        heard, s = _played_through(confirming(lose), **LESS)
        prod = s.world.producer
        assert prod.numbers_once and prod.waits and prod.own_still and prod.scripts.changes and prod.scripts.carried, "the six are on"
        assert {22000, 22001, 22030} <= set(prod._numbers), ("the game confirmed our numbers", sorted(prod._numbers))
        blocks = [numbers for kind, numbers in heard.events if kind == "message"]
        quiet = sum(1 for numbers in blocks if not numbers)
        with_body = [row for kind, row in heard.events if kind == "carried"]
        assert quiet > len(blocks) // 4, (name, quiet, len(blocks), "ALTA_NUMBERS_ONCE took nothing out: the test proves nothing")
        assert all(numbers for _frame, _rows, numbers in with_body), "with script data all the numbers go"
        print(f"   {name}: {len(blocks)} messages, {quiet} of them announce nothing, {len(with_body)} carry the body's data "
              f"and {heard.never_unannounced()} of those use our numbers")
    print("played through with less in every message (the six switches of swarm 17, a game that confirms): no number unannounced: OK")


def test_a_refused_picture_comes_with_the_room():
    """The owner's note 48: the hat came when the messages were full, and stayed black for good."""
    from tests.test_trade_play import Started
    with Heard() as heard, Started(**settings(ALTA_CLOTHING_PICTURES="1", ALTA_ITEM_PICTURES="0")) as g:
        s, key, number = g.server, "hat_fishing_01", 22028
        g.play(seconds=7.0)
        world, bag = s.world, s.world.bag
        spare = world.room_bits - world.used_bits(wild=False) - 500
        world.room_bits -= spare                             # an open box full of tiles, as in the note's run
        assert I.values(key, 2) == {} and number not in producer.ANNOUNCED
        world.room_bits += spare                             # the box is closed, and at once the hat is taken
        assert s._command(f"/give {key}").startswith("Given")
        g.play(seconds=1.0)
        world.room_bits -= spare                             # and the next box opened
        g.play(seconds=6.0)
        slot = next(row for row in bag.slots.values() if row[1] == key)
        shown = lambda: bag._instances(key)[1]["state"]["var_values"].get(I.OVERRIDE_ICON)      # noqa: E731
        assert shown() is None and number not in producer.ANNOUNCED, "no room: black, and looked at again without a word"
        del heard.events[:]
        world.room_bits += spare                             # the box is closed
        g.play(seconds=C.RETRY + 1.5)
        assert producer.ANNOUNCED.get(number) == producer.ds_asset_id(C._data()["pictures"][key]["path"]), "room again: announced"
        assert shown().netid == number and slot[0] in world.producer.entities
        assert any(kind == "body" for kind, _ in heard.events), "the body, and with it the hat, went out again"
        assert any(number in rows for kind, rows in heard.events if kind == "message")
        assert heard.grown == [] and s.world_errors == 0, "announced outside of a message"
        assert number not in C._black and getattr(world, "pictures_due", None) is None, "nothing waits any more"
        # nobody has a thing with it any more: it is forgotten, and announced for nobody
        C._black[22031] = (C._data()["pictures"]["hat_raccoon_hat"]["path"], "hat_raccoon_hat")
        C._wait()
        g.play(seconds=C.RETRY + 0.5)
        assert 22031 not in C._black and 22031 not in producer.ANNOUNCED
    producer.ANNOUNCED.clear()
    new_program()                                            # the hat stays in no backpack of the tests after this one
    print("a picture that found no room is announced when there is room, and the things go out again with it: OK")


def test_saved_rejoined_and_restarted():
    kept = dict(os.environ)                                  # (One sets the switches and leaves them)
    try:
        _saved_rejoined_and_restarted()
    finally:
        os.environ.clear()
        os.environ.update(kept)
        new_program()                                        # the tests after this one start as in a program of their own


def _saved_rejoined_and_restarted():
    from tests.test_rejoin import Clock
    from tests.test_world_start import One
    env = settings(ALTA_CLOTHING_MESHES="arms", ALTA_CLOTHING_PICTURES="1")
    env.pop("ALTA_SAVE", None)
    path = None
    with Heard() as heard:
        with Clock() as clock:
            v = One("clothing_look", clock, **env)
            path = v.path
            if os.path.exists(path):
                os.remove(path)
            v = One("clothing_look", clock, **env)
            v.join(seconds=7.0)
            assert put_on(v, "hat_legion_sangre") and put_on(v, "dire_wolf_hide_coat_unique")
            assert heard.meshes() == [2601, 4787, 22006, 22010], heard.body()
            v.leave()
            heard.events.clear()
            v.join(place=False, seconds=0.3)                 # the same game process comes back
            first = next(rows for kind, rows in heard.events if kind == "body")
            assert sorted(r[W.MMO_3P] for _n, r in first) == [2601, 4787, 22006, 22010], "in the body's very first data"
            assert next(n for k, n in heard.events if k == "message" and n) .keys() >= {22006, 22007, 22010}
            assert {slot: key for slot, (_e, key) in v.s.equipment.worn.items()} == {
                "pants": "pants_t0", "shirt": "shirt_t0", "hat": "hat_legion_sangre", "coat": "dire_wolf_hide_coat_unique"}
            v.play(None, 2.0)
            assert heard.never_unannounced() and v.s.world_errors == 0 and heard.grown == [], heard.grown
            v.leave()
        saved = json.dumps(v.file)                           # what the file has, read as the server reads it
        assert "hat_legion_sangre" in saved and "dire_wolf_hide_coat_unique" in saved
        with Clock() as clock:                               # the server was stopped and started
            heard.events.clear()
            new_program()                                    # no Equipment, no join before, nothing kept: only the file
            v = One("clothing_look", clock, **env)           # (One empties producer.ANNOUNCED, as a new program has it)
            v.join(place=False, seconds=0.3)
            # MEASURED, and so without this module: a new program reads the save's worn pieces after the body's first
            # data has gone out, so that one has no clothing at all; the next has all of it, within 0.3 s of the join.
            bodies = [rows for kind, rows in heard.events if kind == "body"]
            assert [len(rows) for rows in bodies][-1] == 4 and len(bodies) <= 4, [len(rows) for rows in bodies]
            assert heard.meshes() == [2601, 4787, 22006, 22010], "the same numbers after a restart"
            assert {22006, 22007, 22010} <= set(producer.ANNOUNCED)
            assert len(v.s.equipment.worn) == 4 and sum(1 for row in v.world.bag.slots.values() if "hat" in row[1] or "coat" in row[1]) == 0
            v.play(None, 2.0)
            assert "taken off" in v.s._command("/unequip coat")
            v.play(None, 1.0)
            assert heard.meshes() == [2601, 4787, 22010] and 22006 not in producer.ANNOUNCED and 22007 not in producer.ANNOUNCED
            assert heard.never_unannounced() and v.s.world_errors == 0 and heard.grown == [], heard.grown
            v.leave()
    print("saved, joined again (in the body's first data), stopped and started (in its second, within 0.3 s): "
          "the same pieces with the same numbers, each announced before its message was measured: OK")


def test_a_join_after_a_restart_asks_the_servers_world():
    """The whole Legion Sangre set in a save, the server stopped and started, a join: this is the one moment a whole set's
    numbers come at once. gameplay knows no world then (MEASURED), so the room must be asked of the world the join hook
    gave. Nothing here stands in for `_room` or for gameplay: the asking is only watched."""
    kept = dict(os.environ)
    try:
        _a_join_after_a_restart_asks_the_servers_world()
    finally:
        os.environ.clear()
        os.environ.update(kept)
        new_program()                                        # the tests after this one start as in a program of their own


def _a_join_after_a_restart_asks_the_servers_world():
    from ds.world import gameplay
    from tests.test_rejoin import Clock
    from tests.test_world_start import One
    env = settings(ALTA_CLOTHING_MESHES="arms", ALTA_CLOTHING_PICTURES="1")
    env.pop("ALTA_SAVE", None)
    pieces = ["hat_legion_sangre", "coat_legion_sangre", "shirt_legion_sangre", "boots_legion_sangre"]
    numbers = {22002, 22004, 22005, 22010, 22013, 22014}     # boots, coat and its sleeves, hat, shirt and its sleeves
    asked, real, server = [], C._room, []

    def watched(count, kept=None):
        world = C._world()
        got = real(count) if kept is None else real(count, kept)
        asked.append((count, world is not None and world is server[0].world, gameplay._last is None,
                      None if world is None else world.room_bits - world.used_bits(), C._own_bits(), got))
        return got
    with Heard() as heard:
        with Clock() as clock:
            v = One("clothing_look_join", clock, **env)
            if os.path.exists(v.path):
                os.remove(v.path)
            v = One("clothing_look_join", clock, **env)
            v.join(seconds=7.0)
            for key in pieces:
                assert put_on(v, key)
            assert numbers <= set(producer.ANNOUNCED)
            v.leave()
        mine = lambda: {n for n in producer.ANNOUNCED if C.MESH_FIRST <= n <= C.MESH_LAST}  # noqa: E731
        try:
            C._room = watched
            for kept_free, drawn in ((C.ROOM_KEPT, True), (10 ** 9, False)):
                with Clock() as clock:
                    heard.events.clear(), asked.clear()
                    new_program()                                    # nothing kept in the program: only the file
                    v = One("clothing_look_join", clock, **env)      # (One empties producer.ANNOUNCED)
                    server[:] = [v.s]
                    assert not producer.ANNOUNCED
                    C.ROOM_KEPT = kept_free
                    v.join(place=False, seconds=1.0)
                    C.ROOM_KEPT = 2_000
                    at_join = [a for a in asked if a[2]]             # while gameplay knew no world
                    assert [a[0] for a in at_join] == [1, 2, 2, 1], asked
                    assert all(a[1] and a[3] is not None for a in at_join), f"the server's own world was not asked: {at_join}"
                    assert [a[4] for a in at_join][:2] == [0, C.NUMBER_BITS if drawn else 0], ("each piece counts the ones before it", asked)
                    assert [a[5] for a in at_join] == [drawn] * 4 and mine() == (numbers if drawn else set()), (at_join, mine())
                    assert heard.meshes() == ([4787, 22002, 22004, 22010, 22013] if drawn else [4787]), heard.body()
                    assert heard.never_unannounced() >= (1 if drawn else 0) and heard.grown == [] and v.s.world_errors == 0
                    if not drawn:                                    # the next change asks again, with room now
                        assert "taken off" in v.s._command("/unequip pants")
                        v.play(None, 1.0)
                        assert mine() == numbers and heard.meshes() == [22002, 22004, 22010, 22013], (mine(), heard.body())
                        assert heard.never_unannounced() >= 1 and heard.grown == [] and v.s.world_errors == 0
                    v.leave()
        finally:
            C._room, C.ROOM_KEPT = real, 2_000
    print("a join after a restart with a whole set in the save: the server's world is asked for each piece (gameplay knows none "
          "yet), each counts the ones before; without room nothing is announced and the next change asks again: OK")


def everything_sent(how: str = "", **more):
    """Everything the game is sent in a short visit: clothes put on, the windows, a piece taken off."""
    from tests.test_trade_play import Started
    random.seed(5)
    if how == "before":                                      # what the five hook lines gave before this module was there
        C.fill = lambda rows, worn, send=True: rows
        C.picture_values = lambda key: {}
        C.joined, C.told = (lambda worn, world=None: None), (lambda worn: None)
    with Started(**settings(ALTA_WEATHER_SEED="5", **more)) as g:       # (the weather throws its own dice without one)
        s = g.server
        g.play(seconds=6.0)
        for key in ("hat_mining_hat_01", "gloves_legion_sangre", "boots_legion_sangre"):
            put_on(g, key, 0.5)
        for key in ("hat_raccoon_hat", "coat_t3"):
            s._command(f"/give {key}")
            g.play(seconds=1.0)
        from ds.world.panels import TAB
        g.play(TAB)
        g.play(seconds=1.0)
        g.say("/unequip hat", 1.0)
        sent = [b["payload"] for b in g.game.bunches() if b["channel"] == 3]       # the world's own channel, every bunch
        check = hashlib.sha256()
        for data in sent:
            check.update(len(data).to_bytes(4, "little") + data)
        return len(sent), sum(map(len, sent)), check.hexdigest()[:24], "+".join(sorted(s.equipment.worn))


def sent_in_a_program_of_its_own(how: str = "", **more) -> list:
    code = (f"import sys; sys.path.insert(0, '.'); import logging; logging.disable(logging.CRITICAL); "
            f"from tests import test_clothing_look as T; print('SENT', *T.everything_sent({how!r}, **{more!r}))")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_") or k == "ALTA_WORLD_PACKETS"}
    out = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, env={**env, "PYTHONHASHSEED": "0"},
                         cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    found = [line for line in out.stdout.splitlines() if line.startswith("SENT")]
    assert found, (out.stdout[-500:], out.stderr[-1500:])
    return found[0].split()[1:]


def test_off_the_same_bytes():
    """Each visit in a program of its own (worn_look's copy numbers and the announced numbers are kept by the program)."""
    before = sent_in_a_program_of_its_own("before")
    assert before == sent_in_a_program_of_its_own("before"), "the visit itself is the same every time"
    assert sent_in_a_program_of_its_own() == before, "no switch: the same bytes as before this module"
    assert sent_in_a_program_of_its_own(ALTA_CLOTHING_MESHES="0", ALTA_CLOTHING_PICTURES="0", ALTA_CLOTHING_TAGS="0") == before
    assert sent_in_a_program_of_its_own(ALTA_CLOTHING_TAGS="1") == before, "the tag switch alone (no tags, no meshes): nothing"
    meshes = sent_in_a_program_of_its_own(ALTA_CLOTHING_MESHES="1")
    arms = sent_in_a_program_of_its_own(ALTA_CLOTHING_MESHES="arms")
    pictures = sent_in_a_program_of_its_own(ALTA_CLOTHING_PICTURES="1")
    assert len({tuple(x) for x in (before, meshes, arms, pictures)}) == 4, "and each switch does change them"
    # the announced tag is a step of its own: tags and the meshes without ALTA_CLOTHING_TAGS send no byte of it
    tags_before = sent_in_a_program_of_its_own("before", ALTA_WORN_LOOK="tags")
    plain = sent_in_a_program_of_its_own(ALTA_WORN_LOOK="tags", ALTA_CLOTHING_MESHES="1")
    tagged = sent_in_a_program_of_its_own(ALTA_WORN_LOOK="tags", ALTA_CLOTHING_MESHES="1", ALTA_CLOTHING_TAGS="1")
    assert sent_in_a_program_of_its_own(ALTA_WORN_LOOK="tags", ALTA_CLOTHING_TAGS="1") == tags_before, "no meshes: no tag either"
    assert len({tuple(x) for x in (tags_before, plain, tagged)}) == 3 and int(tagged[1]) > int(plain[1])
    print(f"off: {before[0]} bunches of the world's channel, {before[1]} bytes, {before[2]}, the same as before the module; "
          f"meshes {meshes[1]}, arms {arms[1]}, pictures {pictures[1]} bytes; with tags: meshes {plain[1]}, and the tag {tagged[1]}: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    only = sys.argv[1:]
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test) and (not only or name in only):
            test()
    print("all passed" if not only else "passed: " + ", ".join(only))
