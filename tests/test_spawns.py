"""World entities other than the player (ds/world/spawns.py): recipe ids, placement and the message they make.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_spawns.py"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import producer as P, spawns as S  # noqa: E402
from ds.unreal.bitio import BitReader  # noqa: E402


def bits_of(w):
    r = BitReader(w.to_bytes(), w.num_bits)
    return "".join(str(r.read_bit()) for _ in range(w.num_bits))


def test_recipe_ids():
    # The id sent in bucket 0 is the root DR_ recipe's, not the DCR's (149eede10).
    want = {"barrel": 0x00008c91392a7baf, "tent": 0x00006a5c1c0a4f18, "horse": 0x000003614d52f65f,
            "doe": 0x00009c603312d388, "bandit": 0x00009c603312d388, "stone": 0x000059cd18df8e71}
    for key, asset in want.items():
        r = S.RECIPES[key]
        assert r.recipe_asset == asset, (key, hex(r.recipe_asset))
        assert r.recipe_asset == P.ds_asset_id(r.root) and r.recipe_asset != r.dcr_asset
        assert len(r.guid_bytes) == 16 and r.guid_words == struct.unpack("<4I", r.guid_bytes)
        assert r.root.rsplit("/", 1)[-1].startswith("DR_") and r.dcr.rsplit("/", 1)[-1].startswith("DCR_")
    assert S.RECIPES["horse"].dcr_asset == 0x0000fb48c85afbdf
    assert S.RECIPES["horse"].guid_words == (1255941590, 1266871042, 3040649862, 1841709911)   # the asset's JSON
    assert {r.kind for r in S.RECIPES.values()} == {"prop", "building", "animal", "npc", "item"}
    assert len({r.guid for r in S.RECIPES.values()}) == len(S.RECIPES)


def test_root_script_netids():
    want = {"barrel": 1078, "tent": 1009, "horse": 118, "doe": 31, "bandit": 31, "stone": 402}
    if S.root_script_netid(S.RECIPES["horse"]) is None:
        print("   (Alta.adic is not on disk: NetIds not checked)")
        return
    for key, netid in want.items():
        assert S.root_script_netid(S.RECIPES[key]) == netid, key


def test_in_front_and_table_bits():
    assert S.in_front((0.0, 0.0, 10.0), 500.0) == (500.0, 0.0, 10.0)                 # yaw 0 looks along +X
    assert S.in_front((0.0, 0.0, 10.0), 500.0, yaw_degrees=90.0) == (0.0, 500.0, 10.0)
    assert S.in_front((0.0, 0.0, 10.0), 500.0, right=100.0, up=5.0) == (500.0, 100.0, 15.0)
    assert S.in_front(S.COAST_SPAWN, 500.0) == (-281537.5, -89212.2, 14.8)
    assert [S.guid_table_bits(n) for n in (0, 1, 2, 3, 4096, 4097, 4821)] == [0, 0, 1, 2, 12, 13, 13]


def _message(prod, frame):
    return P.decode_message(prod.produce_frame(frame))


def test_demo_message_round_trip():
    prod = P.WorldStateProducer(controller_id=2)
    ents = S.build_entities(S.demo_spawns(), appear_frame=10, hold_frames=20)
    assert [e.entity_id for e in ents] == [100, 101]
    for e in ents:
        prod.add_entity(e)
    assert _message(prod, 9).bodies[0].entities == []                    # not before their frame
    for frame, desire_off, move_off in ((10, 0, 0), (25, 15, 0), (30, 20, 0), (95, 85, 65)):
        got = _message(prod, frame).bodies[0].entities
        assert [e.entity_id for e in got] == [100, 101]
        for e, key, where in zip(got, ("barrel", "horse"), ((-281537.5, -89312.2, 64.8), (-281537.5, -89012.2, 64.8))):
            r = S.RECIPES[key]
            assert e.bucket_mask == 0b011 and not e.leaving
            assert e.desire == {"replicating": True, "recipe": r.recipe_asset, "guid": r.guid_bytes}
            assert e.desire_frame_offset == desire_off                    # dated at the appear frame: acted on once
            assert e.movement_frame_offset == move_off                    # "now" while held, then a fixed frame
            entry = P.read_movement_entry(e.movement_bits)
            assert all(abs(a - b) < 0.05 for a, b in zip(entry["TransformLocation"], where)), entry
            assert ("TransformRotator" in entry) == (key == "horse")
            assert not e.has_ds_data and not e.has_voxel_data
    assert P.read_movement_entry(got[1].movement_bits)["TransformRotator"] == (0.0, 180.0, 0.0)


def test_ids_and_plain_recipe():
    ents = S.build_entities([S.Spawn("stone", (1.0, 2.0, 3.0), entity_id=7),
                             S.Spawn("doe", (1.0, 2.0, 3.0)),
                             S.Spawn("bandit", (1.0, 2.0, 3.0), plain_recipe=True)], first_id=1)
    assert [e.entity_id for e in ents] == [7, 4, 5]                        # 1, 2 and 3 are taken
    prod = P.WorldStateProducer()
    for e in ents:
        prod.add_entity(e)
    got = {e.entity_id: e for e in _message(prod, 1).bodies[0].entities}
    assert got[4].desire["guid"] == S.RECIPES["doe"].guid_bytes
    assert got[5].desire["guid"] is None and got[5].desire["recipe"] == got[4].desire["recipe"]
    for bad in ([S.Spawn("stone", (0, 0, 0), entity_id=3)],
                [S.Spawn("stone", (0, 0, 0), entity_id=9), S.Spawn("stone", (0, 0, 0), entity_id=9)]):
        try:
            S.build_entities(bad)
        except ValueError:
            continue
        raise AssertionError("a taken or repeated entity id was accepted")
    try:
        S.build_entities([S.Spawn("dragon", (0, 0, 0))])
    except KeyError:
        pass
    else:
        raise AssertionError("an unknown recipe was accepted")


SHAPE = {"branch_bits": 8, "branch_value": 0x05, "var_type": -1, "var_members": 0}


def test_ds_payload_matches_producer_without_a_recipe():
    # The same instances through the tested encoder and through this module's copy of it.
    mine = [{"id": 1, "script": 402, "state": SHAPE}, {"id": 2, "script": 15, "state": None}]
    theirs = [(1, 402, SHAPE), (2, 15, None)]
    for mode in (S.SYNC_REMOTE, S.SYNC_VIEWED, P.DS_SYNC_SIMULATED):
        assert bits_of(S.encode_ds_payload(mine, mode)) == bits_of(P.encode_ds_payload(theirs, mode))
        assert bits_of(S.encode_ds_data(mine, mode, 3)) == bits_of(P.encode_ds_data(theirs, mode, 3))


def test_ds_payload_recipe_reference():
    inst = [{"id": 1, "script": 402, "state": SHAPE}]
    plain = bits_of(S.encode_ds_payload(inst))
    with_ref = bits_of(S.encode_ds_payload(inst, guid_index=4696, guid_count=4821))
    # HasRecipe 0 becomes: 1, 1 (table index form), 13 index bits (low bit first), entry index 0 as `111`.
    index_bits = "".join(str((4696 >> i) & 1) for i in range(13))
    at = next(i for i in range(len(plain)) if plain[:i] == with_ref[:i] and plain[i] != with_ref[i])
    assert plain[at] == "0" and with_ref[at:at + 2 + 13 + 3] == "11" + index_bits + "111"
    assert with_ref[at + 2 + 13 + 3:] == plain[at + 1:]
    assert len(with_ref) == len(plain) + 1 + 13 + 3
    second = bits_of(S.encode_ds_payload(inst + [{"id": 2, "script": 15, "state": None, "entry": 1}],
                                         guid_index=1, guid_count=2))
    assert second.count("11" + "1" + "111") >= 1 and "11" + "1" + "0" + "10000000" in second   # entries 0 and 1 (index 1 of 2: one bit)
    for bad in ({"guid_index": 5}, {"guid_index": 5, "guid_count": 5}):
        try:
            S.encode_ds_payload(inst, **bad)
        except ValueError:
            continue
        raise AssertionError("a Guid index without a usable table size was accepted")


def test_ds_data_is_sent_once():
    spawn = S.Spawn("stone", S.in_front(), ds={"mode": S.SYNC_REMOTE,
                                              "instances": [{"id": 1, "script": 402, "state": SHAPE}]})
    prod = P.WorldStateProducer()
    prod.add_entity(S.build_entities([spawn], appear_frame=5 - S.DS_FRAME_STEP)[0])   # it appears at frame 5
    first = _message(prod, 5).bodies[0].entities[0]
    assert first.has_ds_data and first.ds["mode"] == 0 and first.ds["frame_offset"] == 0
    assert first.ds["instances"] == [{"id": 1, "script": 402, "active": True, "branch_bits": 8, "branch_value": 5}]
    assert not _message(prod, 18).bodies[0].entities[0].has_ds_data


def test_script_data_is_spread_over_frames():
    text = "|".join(f"stone+15:0,36:2200400000000:33=true&12=#52@300,{r}" for r in (-90, -30, 30, 90))
    ents = S.build_entities(S.parse_spawns(text + "|barrel@500,0"), appear_frame=2)
    assert [e.appear_frame for e in ents] == [6, 10, 14, 18, 2]
    prod = P.WorldStateProducer(controller_id=2)
    for e in ents:
        prod.add_entity(e)
    sizes = [prod.produce_frame_bits(f).num_bits for f in range(1, 30)]
    assert max(sizes) < 8192 - 256 < sum(sorted(sizes)[-4:]), max(sizes)    # each fits, all four at once would not


def test_own_links():
    spawn, = S.parse_spawns("stone+15:0,36:4:33=true&12=#52@300,0")
    given = spawn.ds["instances"][2]["state"]["var_values"]
    assert given == {33: True, 12: S.OwnState(52)}
    e = S.build_entity(spawn, 105)
    got = S.with_links(spawn.ds["instances"], 105)[2]["state"]["var_values"][12]
    assert (got.entity, got.instance, got.node) == (105, 3, 52) and e.ds_data(5).num_bits > 0


def test_things_stand_on_the_ground():
    """Without a height of their own things stand on the game's own height map; with one they are where it says."""
    from ds.world import terrain
    real = terrain.land
    class Slope:
        at = staticmethod(lambda x, y: 100.0)
    try:
        terrain.land = Slope
        assert [S.parse_spawns(f"barrel@500,0{up}")[0].location[2] for up in ("", ",0", ",10", ",-5,90")] == [100.0, 100.0, 24.8, 9.8]
        terrain.land = lambda: None                      # the height map is not there
        assert [S.parse_spawns(f"barrel@500,0{up}")[0].location[2] for up in ("", ",0")] == [64.8, 14.8]
    finally:
        terrain.land = real


def test_parse_spawns():
    from ds.world import sim, spawns as s
    sim.load_adic(str(s.GUID_FILE.parent / "Alta.adic"))
    a, b = s.parse_spawns("barrel@500,-100; stone+15:3@300,0,10,90")
    assert a.recipe == "barrel" and a.ds is None and abs(a.location[2] - s.COAST_SPAWN[2]) <= 50.0
    assert b.yaw == 90.0 and [x["script"] for x in b.ds["instances"]] == [402, 15]
    assert b.ds["instances"][1]["state"]["branch_value"] == 3
    assert s.parse_spawns("horse+@1,2")[0].ds is None or s.script_data(s.RECIPES["horse"])   # shape may be recorded later
    assert [e.entity_id for e in s.build_entities([a, b])] == [100, 101]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print(f"{len(tests)} tests passed")
