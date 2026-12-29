"""Item tables and encoders (ds/world/inventory.py). Nothing here was run against the game; the tests pin the
wire forms to the ones the producer already sends and to the ids read from the game's files."""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.unreal.bitio import BitReader, BitWriter
from ds.world import inventory as inv
from ds.world import producer


def _bits(w):
    r = BitReader(w.to_bytes(), w.num_bits)
    return [r.read_bit() for _ in range(w.num_bits)]


def test_item_ids_match_the_game_files():
    bow = inv.ITEMS["wooden_bow"]
    assert bow["asset_id"] == 0x3E6C7780403B                 # record 1594 of Alta.adic
    assert bow["base_recipe_id"] == 0xF8F9191C1231           # DR_PlayerWeapon_Firearm
    assert producer.ds_asset_id(bow["root_script"]) == 0x66EEF8F9191C1231   # record 69
    assert bow["guid_bytes"] == struct.pack("<4I", 2496623266, 1178271761, 843071396, 2330758907)
    assert inv.ITEMS["arrows_tier1"]["asset_id"] == 0x52B312585204           # record 369
    assert inv.ITEMS["potato"]["asset_id"] == 0x59DBFA0E8E24                 # record 568
    assert inv.ITEMS["potato"]["base_recipe_id"] == 0xB910BEFB80B0           # DR_Food_New
    assert inv.ITEMS["shirt_t0"]["base_recipe_id"] == 0x7631147B4A01         # DR_Equipable_Clothing
    assert inv.ITEMS["slot_primary1"]["base_recipe_id"] == 0x65AF3C5873DA    # DR_IEquipmentSlotDefault
    assert len({i["guid_bytes"] for i in inv.ITEMS.values()}) == len(inv.ITEMS)


def test_variable_tables_have_the_recorded_sizes():
    assert len(inv._WM_SIM) == 46 and len(inv._WM_VIEWED) == 16
    assert len(inv._PC_SIM) == 31 and len(inv._PC_VIEWED) == 25
    assert inv.WEAPON_MANAGER_VARS_VIEWED["ActiveWeaponEntity"] == (5, "E")
    assert inv.WEAPON_MANAGER_VARS_VIEWED["ActiveSlot"] == (2, "N")
    assert inv.WEAPON_MANAGER_VARS_SIMULATED["WeaponPrimary1"] == (31, "E")
    assert inv.PLAYER_CONTAINERS_VARS_SIMULATED["PrimaryWeaponSlot1"] == (22, "E")
    assert inv.PLAYER_CONTAINERS_VARS_VIEWED["PrimaryWeaponSlot1"] == (17, "E")
    assert inv.PLAYER_CONTAINERS_VARS_VIEWED["Backpack"] == (7, "E")
    # every kind agrees with the member kinds recorded from the client, when that record is present
    from ds.world import script_state
    kinds = {"14d447968": "N", "14d447728": "B"}
    for asset, mode, spec in (("66eea094efd457a1", 2, inv._WM_SIM), ("66eea094efd457a1", 1, inv._WM_VIEWED),
                              ("66eebe33b28647b3", 2, inv._PC_SIM), ("66eebe33b28647b3", 1, inv._PC_VIEWED)):
        shape = script_state.load().get(asset)
        if not shape:
            continue
        rec = shape["types"][str(shape["abbreviated"][mode])]
        assert rec["members"] == len(spec)
        offsets = [k[0] for k in rec["kinds"]] + [rec["size"]]
        for i, name in enumerate(spec):
            kind, size = name.rsplit(":", 1)[1], offsets[i + 1] - offsets[i]
            if kind in "NB":
                assert kinds.get(rec["kinds"][i][1]) == kind, (asset, mode, name)
            elif kind == "E":
                assert rec["kinds"][i][1] == "14d394fa0" and size == 4, (asset, mode, name)


def test_plain_values_are_written_exactly_as_the_producer_writes_them():
    values = {15: 600.0, 14: 1.0, 24: True}
    a, b = BitWriter(), BitWriter()
    producer.write_variable_scope(a, 128, 25, values=values)
    inv.write_variable_scope(b, 128, 25, values=values)
    assert _bits(a) == _bits(b)


def test_an_entity_id_is_written_like_the_movement_entry_controller_id():
    values = inv.vars_for(inv.WEAPON_MANAGER_VARS_VIEWED, ActiveSlot=1, ActiveWeaponEntity=10)
    assert values == {2: 1.0, 5: inv.EntityRef(10)}
    w = BitWriter()
    inv.write_variable_scope(w, 179, 16, values=values)
    expect = BitWriter()
    expect.write_bit(1)
    for _ in range(4):
        producer._write_run(expect, 0)
    expect.write_bits(producer.TAG_DSTC, 32)
    for bit in (1, 1, 1, 0, 0):                       # store 0, type id below 256
        expect.write_bit(bit)
    expect.write_bits(179, 8)
    producer._write_run(expect, 2)                    # members 0 and 1 unchanged, member 2 changed
    expect.write_bits(producer.TAG_PRIM, 32)
    producer._write_float(expect, 1.0)
    producer._write_run(expect, 2)                    # members 3 and 4 unchanged, member 5 changed
    producer._write_run(expect, 0)                    # FEntityId.Data changed
    expect.write_bits(producer.TAG_PRIM, 32)
    producer._write_int_delta(expect, 10)
    producer._write_run(expect, 10)                   # members 6..15 unchanged
    assert _bits(w) == _bits(expect)
    try:
        inv.vars_for(inv.WEAPON_MANAGER_VARS_VIEWED, SlotIndex=1)
    except producer.BucketPayloadUnknown:
        pass
    else:
        raise AssertionError("a member that is not a plain value must be refused")


def test_bucket0_without_creator_equals_the_producer_and_creator_is_a_packed_int():
    item = inv.ITEMS["wooden_bow"]
    mine = inv.encode_replication_desire(item["base_recipe_id"], 7, item["guid_bytes"])
    theirs = producer.encode_replication_desire_bucket(item["base_recipe_id"], 7, item["guid_bytes"])
    assert _bits(mine) == _bits(theirs)
    with_creator = inv.item_bucket0("wooden_bow", creator=3, frame_offset=7)
    assert with_creator.num_bits == mine.num_bits + 8
    tail = _bits(with_creator)[-9:]
    assert tail[0] == 1                               # HasCreator
    assert sum(bit << i for i, bit in enumerate(tail[1:])) == 3 << 1   # SerializeIntPacked(3), no more bytes
    w = BitWriter()
    inv.write_int_packed(w, 300)                      # 300 = 0b10_0101100 -> (0x2c << 1) | 1, then 2 << 1
    assert w.to_bytes() == bytes([0x59, 0x04])


def test_instance_recipe_uses_the_recorded_guid_table():
    guid = inv.ITEMS["wooden_bow"]["guid_bytes"]
    w = BitWriter()
    inv.write_instance_recipe(w, None)
    assert _bits(w) == [0]
    table = {"count": 5000, "bits": 13, "index": {guid.hex(): 1234}}
    w = BitWriter()
    inv.write_instance_recipe(w, guid, 0, table)
    bits = _bits(w)
    assert bits[:2] == [1, 1] and sum(b << i for i, b in enumerate(bits[2:15])) == 1234
    assert bits[15:] == [1, 1, 1]                     # entry index 0 as a NetId-style int
    try:
        inv.write_instance_recipe(BitWriter(), guid)
    except producer.BucketPayloadUnknown:
        pass
    else:
        raise AssertionError("no table: must refuse instead of guessing")


class _Game:
    """The game's reader, step by step (149e91dd0 questions; 149e94cc0, 149e939e0, 149e93de0, 149e94200, 149e93610,
    149e94370). Written from the decompiled reader, not from the writer. `shape` says what the variables look like."""

    def __init__(self, r):
        self.r, self.skip, self.pending = r, 0, False

    def ask(self):
        if self.skip:
            self.skip -= 1
            return False
        if self.pending:
            self.pending = False
            return True
        self.skip, self.pending = producer._read_run(self.r), True
        return self.ask()

    def tag(self, want):
        got = self.r.read_bits(32)
        assert got == want, (hex(got), hex(want))

    def count(self):
        if not self.r.read_bit():
            width = 4
        elif not self.r.read_bit():
            width = 8
        elif self.r.read_bit():
            return 0
        else:
            width = 32
        sign = self.r.read_bit()
        return self.r.read_bits(width) * (-1 if sign else 1)

    def read(self, shape):
        kind = shape[0]
        if kind == "number":
            if not self.ask():
                return 0.0
            self.tag(0x5072696D)
            assert self.r.read_bit() == 0
            return struct.unpack("<f", struct.pack("<I", self.r.read_bits(32)))[0]
        if kind == "bool":
            if not self.ask():
                return False
            self.tag(0x5072696D)
            return bool(self.r.read_bit())
        if kind == "int":
            if not self.ask():
                return 0
            self.tag(0x5072696D)
            return producer._read_int_delta(self.r)
        if kind == "entity":
            return self.read(("int",)) if self.ask() else 0
        if kind == "asset":
            if not self.ask() or not self.ask():
                return None
            self.tag(0x44534173)
            return producer.read_netid(self.r)
        if kind == "struct":
            if not self.ask() or not self.ask() or not self.ask():
                return None
            self.tag(0x44537463)
            store = 0 if [self.r.read_bit() for _ in range(3)] == [1, 1, 1] else 1
            wide = self.r.read_bit()
            if wide:
                assert self.r.read_bit() == 0
            assert self.r.read_bit() == 0
            assert (self.r.read_bits(16 if wide else 8), store) == (shape[1], 1)
            return [self.read(m) for m in shape[2]]
        if kind == "optional":
            if not self.ask():
                return None
            self.tag(0x4F70746E)
            return self.read(shape[1])
        if kind == "list":
            if not self.ask():
                return []
            n = 0
            if self.ask():
                self.tag(0x41727220)
                n = self.count()
            assert not self.ask()
            return [self.read(shape[1]) for _ in range(n)]
        if kind == "any":                    # 149e94cc0, 149e950a0, 149e94560, 146911f80
            if not self.ask() or not self.ask():
                return None
            self.tag(0x56726E74)
            assert self.count() == 32
            assert self.ask() and self.ask()
            self.tag(0x52656620)
            assert self.r.read_bit() == 1 and self.r.read_bits(32) == 0x3E2BAB22
            return self.read(shape[1])
        if kind == "map":
            out = {}
            if self.ask():
                while self.ask():
                    slot = self.read(("number",))
                    out[slot] = self.read(("any", shape[1]))
                while self.ask():
                    raise AssertionError("a slot was removed")
            return out
        raise AssertionError(kind)


_STACK_SHAPE = ("struct", 497, [("entity",), ("number",), ("asset",), ("bool",), ("bool",), ("bool",), ("bool",),
                                ("number",), ("list", ("struct", 498, [("number",), ("asset",)]))])


def _round_trip(shapes, values):
    w = BitWriter()
    producer.write_variable_scope(w, 124, len(shapes), values=values)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert r.read_bit() == 1
    g = _Game(r)
    assert all(g.ask() for _ in range(4))
    g.tag(producer.TAG_DSTC)
    assert r.read_bits(3) == 7 and r.read_bits(2) == 0 and r.read_bits(8) == 124
    out = [g.read(s) for s in shapes]
    assert g.skip == 0 and g.ask() and r._pos == w.num_bits        # one last yes ends the list (149e90680)
    return out


def test_the_game_reads_back_a_ledger_with_items():
    shapes = [("number",), ("map", _STACK_SHAPE), ("bool",), ("list", ("entity",)), ("optional", ("number",)),
              ("list", _STACK_SHAPE), _STACK_SHAPE, ("entity",), ("bool",)]
    values = {1: inv.SlotMap({0: inv.item_stack(200), 3: inv.item_stack(201, 12), 29: inv.item_stack(70000, 100, False)}),
              3: inv.ListOf(inv.EntityRef(110), inv.EntityRef(300)), 4: inv.Optional_(30.0),
              5: inv.ListOf(inv.item_stack(7)), 6: inv.item_stack(9, 2, SoftLocked=True), 8: True}
    got = _round_trip(shapes, values)
    empty = [None, False, False, False, 0.0, []]
    assert got[1] == {0: [200, 1.0, None, True] + empty[1:], 3: [201, 12.0, None, True] + empty[1:],
                      29: [70000, 100.0, None, False] + empty[1:]}
    assert got[0] == 0.0 and got[2] is False and got[3] == [110, 300] and got[4] == 30.0
    assert got[5] == [[7, 1.0, None, True] + empty[1:]]
    assert got[6] == [9, 2.0, None, True, True, False, False, 0.0, []]
    assert got[7] == 0 and got[8] is True


def test_an_unboxed_item_stack_explains_the_crash():
    """Run 023557: a stack written without its box. The game stops at the tag, its list keeps asking, and the next
    fields are read from the wrong place."""
    w = BitWriter()
    q = inv.Asker(w)
    q.yes(); q.no(); q.value(inv.item_stack(61, 3.0))        # one more slot, slot 0, the stack: the old form
    g = _Game(BitReader(w.to_bytes(), w.num_bits))
    assert g.ask() and g.read(("number",)) == 0.0
    try:
        g.read(("any", _STACK_SHAPE))
        raise AssertionError("the old form must not be readable")
    except AssertionError as e:
        assert "0x56726e74" in str(e)
    start = g.r._pos
    assert not g.ask() and not g.ask() and g.r._pos - start == 4        # "one more?" no, "one removed?" no
    assert g.r._pos == 40       # 855 + 40 = bit 895 of the real message, where the crash report shows it reading on


def test_every_mix_of_values_reads_back():
    import random
    rnd = random.Random(7)
    kinds = [(("number",), lambda: float(rnd.randint(1, 900))), (("bool",), lambda: True),
             (("entity",), lambda: inv.EntityRef(rnd.randint(1, 99999))), (("asset",), lambda: inv.AssetRef(rnd.randint(1, 60000))),
             (("list", ("entity",)), lambda: inv.ListOf(*[inv.EntityRef(rnd.randint(0, 9)) for _ in range(rnd.choice([0, 1, 5, 20, 300]))])),
             (("map", _STACK_SHAPE), lambda: inv.SlotMap({s: inv.item_stack(s + 200, rnd.randint(1, 100)) for s in rnd.sample(range(30), rnd.randint(0, 9))})),
             (("optional", ("number",)), lambda: inv.Optional_(float(rnd.randint(0, 3))))]
    for _ in range(400):
        picked = [rnd.choice(kinds) for _ in range(rnd.randint(1, 40))]
        values = {i: make() for i, (_, make) in enumerate(picked) if rnd.random() < 0.5}
        got = _round_trip([s for s, _ in picked], values)
        for i, (shape, _) in enumerate(picked):
            v = values.get(i)
            if shape[0] == "map":
                assert {s: (x[0], x[1]) for s, x in got[i].items()} == (
                    {s: (x.values[0].entity_id, x.values[1]) for s, x in v.slots.items()} if v else {})
            elif shape[0] == "list":
                assert got[i] == ([e.entity_id for e in v.items] if v else [])
            elif shape[0] == "optional":
                assert got[i] == (v.value if v else None)
            else:
                want = getattr(v, "entity_id", getattr(v, "netid", v))
                assert got[i] == (want if v is not None else {"number": 0.0, "bool": False, "entity": 0, "asset": None}[shape[0]])


_OPT = ("optional", ("number",))


def test_the_game_reads_back_the_backpack():
    bag = inv.Bag([("stone", 3), ("potato", 5)], mode=1)
    # the ten Viewed variables of the container script, in the order the running game lists them
    got = _round_trip([("number",)] * 4 + [("map", _STACK_SHAPE), ("list", _STACK_SHAPE), _OPT, _OPT,
                      _OPT, ("number",)], bag._container_values())
    assert {n: (s[0], s[1], s[3]) for n, s in got[4].items()} == {0: (61, 3.0, True), 1: (62, 5.0, True)}
    assert got[6:] == [28.0, 30.0, 30.0, 2.0]


def test_the_backpack_in_the_mode_that_draws_its_grid():
    from ds.world import producer as P, script_state, sim
    bag = inv.Bag([("stone", 3), ("potato", 5)])
    assert bag.mode == P.DS_SYNC_SIMULATED
    st = bag._instances("backpack_small")[3]["state"]
    assert st["var_members"] == 29 and st["branch_value"] == 1 << 5 | 1 << 18
    assert script_state.fitting_values(st, 24).keys() == {9, 18, 19, 20, 21, 22, 23, 26, 28}         # every value fits its kind
    kinds = {"14d401600": _OPT, "14d447968": ("number",), "14d447728": ("bool",)}
    order = [("map", _STACK_SHAPE) if n in (9, 10) else kinds.get(k[1], ("number",)) for n, k in enumerate(st["var_kinds"])]
    from ds.world import spawns                              # the two writers agree in every mode (no recipe)
    for mode in (0, 1, 2):
        row = {"id": 7, "script": 402, "state": script_state.state_for(sim.ADIC_RECORDS[402], mode)}
        a, b = spawns.encode_ds_payload([row], mode), P.encode_ds_payload([(7, 402, row["state"])], mode)
        assert (a.num_bits, a.to_bytes()) == (b.num_bits, b.to_bytes())
    got = _round_trip(order, st["var_values"])
    assert {n: (s[0], s[1]) for n, s in got[9].items()} == {0: (61, 3.0), 1: (62, 5.0)}
    assert got[18:21] == [28.0, 30.0, 30.0] and got[23] == 2.0 and got[26] is True


def test_the_bag_as_entities():
    from ds.world import producer as P
    bag = inv.Bag([("stone", 3), ("potato", 5)])
    ents = bag.entities()
    assert [e.entity_id for e in ents] == [59, 60, 61, 62] == [bag.library_id, bag.backpack_id] + [
        e for e, _, _ in bag.slots.values()]
    assert [i["script"] for i in bag._instances("backpack_small")] == [160, 15, 2650, 24]
    assert [i["script"] for i in bag._instances("stone")] == [402, 15]
    assert [i["script"] for i in bag._instances("potato")] == [1040, 15]
    for e in ents:
        assert e.ds_data(5).num_bits > 100 and e.ds_data(6) is None        # script data goes out once
        assert e.bucket_payloads[P.REPLICATION_DESIRE_BUCKET](5).num_bits > (64 if e.entity_id == 59 else 128)   # a Guid too
    bag.with_body(9)                                                       # and again with the body's own update
    assert all(e.ds_data(9).num_bits > 100 and e.ds_data(10) is None for e in ents)
    prod = P.WorldStateProducer()
    for e in bag.entities():
        prod.add_entity(e)


def test_the_body_names_the_backpack():
    bag = inv.Bag()
    assert bag.body_scripts("12:c,34:50") == "12:c,34:50,650:0,703:0" and bag.body_scripts("703:1,650") == "703:1,650"
    values = bag.body_var_values(650, 31)
    assert values == {12: inv.EntityRef(60), 30: True} and bag.body_var_values(650, 25) == {7: inv.EntityRef(60)}
    assert bag.body_var_values(703, 8) is None


def test_items_carry_their_recipes_values():
    from ds.unreal.bitio import BitWriter
    from ds.world import spawns
    assert [spawns.interface_count(inv.ITEMS[k]["guid_bytes"]) for k in ("stone", "potato", "slot_primary1")] == [4, 7, 1]
    assert spawns.interface_count(bytes(16)) == 0
    for count, bits in ((0, 1), (1, 1 + 2 + 3), (4, 1 + 4 * (2 + 2 + 3))):    # `1`, `1`, the place, "unchanged"; `0` ends
        w = BitWriter()
        spawns.write_interfaces(w, count)
        assert w.num_bits == bits, (count, w.num_bits)
    bag = inv.Bag()
    assert all(i["interfaces"] == 4 and i["state"]["branch_value"] == (0x220 if i["script"] == 15 else 0)
               for i in bag._instances("stone"))


def test_the_main_entity_names_the_library():
    from ds.world import script_state
    bag = inv.Bag()
    shapes = [script_state.state_for(0x66ee468a273391e5, mode) for mode in (1, 2)]       # DR_MainEntity
    for shape, member in zip(shapes, (3, 9)):
        assert bag.main_var_values(shape["var_members"]) == {member: inv.EntityRef(59)}
        assert shape["var_kinds"][member][1] == script_state.STRUCT_KIND                  # an entity id, not a number
    assert bag.main_var_values(5) is None


def test_the_switch():
    import os
    old = os.environ.pop("ALTA_BAG", None)
    try:
        assert [s[1:] for s in inv.bag_from_env().slots.values()] == [("stone", 3.0), ("potato", 5.0)]
        os.environ["ALTA_BAG"] = "0"
        assert inv.bag_from_env() is None
        os.environ["ALTA_BAG"] = "stone*3,potato"
        assert [s[1:] for s in inv.bag_from_env().slots.values()] == [("stone", 3.0), ("potato", 1.0)]
    finally:
        os.environ.pop("ALTA_BAG", None)
        if old is not None:
            os.environ["ALTA_BAG"] = old


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
