"""People in the world (ds/world/people.py): outfits, the scripts of a person, the standing pose, places in towns.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_people.py"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader  # noqa: E402
from ds.world import people, producer as P, script_state, sim, spawns as S  # noqa: E402
from ds.world.inventory import AssetRef, ListOf, StructOf  # noqa: E402

NAMES = sorted(people.table()["people"])


def asked(words):
    os.environ["ALTA_PEOPLE"] = words
    people._made.clear()


def person(name, words, place="@400,0,0,180"):
    asked(words)
    return S.parse_spawns(f"{name}+{place}")[0]


def bits_of(w):
    r = BitReader(w.to_bytes(), w.num_bits)
    return [r.read_bit() for _ in range(w.num_bits)]


def script_of(spawn, netid):
    return next(i for i in spawn.ds["instances"] if i["script"] == netid)


def test_off_unless_asked():
    os.environ.pop("ALTA_PEOPLE", None)
    before = S.parse_spawns("bandit+@400")[0]
    assert [i["script"] for i in before.ds["instances"]] == [31] and before.ds["instances"][0]["state"]["branch_value"] == 0
    assert not before.ds["instances"][0]["state"]["var_values"] and not people.posed(before)
    for wrong in ("0", "off", "dance"):
        asked(wrong)
        assert S.parse_spawns("bandit+@400")[0].ds == before.ds
    asked("look")                                        # and other things are left alone while it is on
    assert len(S.parse_spawns("barrel+@400")[0].ds["instances"]) == 1
    assert S.parse_spawns("bandit@400")[0].ds is None    # no "+": place only, as before


def test_every_name():
    asked("look")
    assert len(NAMES) == 29 and {"bandit_pistol_t2", "vendor_stable", "vendor_outpost", "vendor_prospector", "target_dummy"} <= set(NAMES)
    for name in NAMES:
        one = S.parse_spawns(name + "@400,10,0,90")[0]
        recipe, wanted = S.RECIPES[one.recipe], people.table()["people"][name]
        assert recipe.guid == wanted["guid"] and recipe.dcr.lower() == wanted["dcr"].lower()
        assert S.root_script_netid(recipe) == (2301 if name.startswith("vendor") else 31), name
        assert S.guid_row(recipe) and S.interface_count(recipe.guid_bytes) > 0, name
    assert people.find("bandit_pistol", S.RECIPES) == "bandit"      # the recipe there was already
    assert len({r.guid for r in S.RECIPES.values()}) == len(S.RECIPES)


def test_outfits():
    """Every look gives whole outfits of numbers the dictionary has, the same for the same dice."""
    for path, look in people.table()["looks"].items():
        for seed in range(20):
            outfit = people.dress(look, random.Random(seed))
            assert outfit == people.dress(look, random.Random(seed)), path
            assert outfit and outfit.tags and (len(outfit.parts) >= 4 or "_T4" in path), path     # (soldiers: stand_in)
            for number in [n for part, tags in outfit.parts for n in (part, *tags)] + list(outfit.tags):
                assert 0 < number < len(sim.ADIC_RECORDS)
            assert outfit.left_out == 0 or "_T4" in path, (path, outfit.left_out)
    heads = {sim.name_to_netid(f["head"]) for v in people.table()["looks"].values() for f in v["filters"]}
    for name in NAMES:                                   # everybody ends up dressed, with one head
        one = person(name, "look")
        outfit = script_of(one, 368)["state"]["var_values"][0]
        assert isinstance(outfit, StructOf) and isinstance(outfit.values[0], ListOf)
        parts = [p.values[0].netid for p in outfit.values[0].items]
        assert len(set(parts) & heads) == 1 and len(parts) >= 5, (name, parts)


def test_two_of_a_kind_differ():
    asked("look")
    looks = [script_of(S.parse_spawns("vendor_outpost+@400")[0], 368)["state"]["var_values"] for _ in range(6)]
    assert len({repr([(p.values[0].netid) for p in v[0].values[0].items]) for v in looks}) > 1
    asked("look")                                        # and come out the same in the next run
    again = [script_of(S.parse_spawns("vendor_outpost+@400")[0], 368)["state"]["var_values"] for _ in range(6)]
    first = lambda vs: [[p.values[0].netid for p in v[0].values[0].items] for v in vs]
    assert first(looks) == first(again)


def test_values_fit_the_recorded_layouts():
    """A value of a wrong kind crashes the game: none may be dropped, and each asset goes where the game keeps an asset."""
    kind = lambda netid, member: script_state.state_for(sim.ADIC_RECORDS[netid], 0)["var_kinds"][member]
    asset, handle, struct = kind(31, 17), kind(31, 13), kind(368, 0)
    assert asset[0] == 8 and 12 <= handle[0] <= 16 and struct[0] == 112
    for words in ("look", "live", "live,pose"):
        for name in NAMES:
            for i in person(name, words).ds["instances"]:
                state = i["state"]
                values = state["var_values"] or {}
                linked = {k: P.NodeHandle(1, 1, 1) if isinstance(v, S.OwnState) else v for k, v in values.items()}
                kept = script_state.fitting_values(dict(state, var_values=linked), i["script"]) or {}     # (start values too)
                assert linked.items() <= kept.items(), (name, i["script"])
                for member, value in values.items():
                    size, _ = state["var_kinds"][member]
                    if isinstance(value, AssetRef):
                        assert state["var_kinds"][member] == asset, (name, i["script"], member)
                    if isinstance(value, StructOf):
                        assert size == 112, (name, i["script"], member)
                assert state["branch_value"] >> state["branch_bits"] == 0


def test_the_variables_are_the_right_ones():
    """By name, where the game's files gave them (data/script_values.json)."""
    import json
    source = script_state.DEFAULT_PATH.parent / "script_values.json"
    if not source.is_file():
        print("   (data/script_values.json is not on disk: names not checked)")
        return
    names = json.loads(source.read_text())
    want = {368: {people.OUTFIT: "LookDefInst", people.BODY_SCENE: "BodyScene", people.GRAPH: "AnimGraphVariation",
                  people.BODY_SCALE: "BodyScale", people.FEMALE: "Female", people.VENDOR: "Vendor"},
            31: {people.AGENT_BODY: "BodyScene", people.AGENT_GRAPH: "AnimGraphVariation",
                 people.AGENT_HIT_VOLUMES: "HitVolumes", people.AGENT_SCALE: "BodyScale"},
            2301: {people.SHOP_TYPE: "VendorType", people.SHOP_BODY: "BodyScene", people.SHOP_IDLE_SEED: "IdleSeed",
                   people.SHOP_FEMALE: "Female"},
            **{people.GUNS[g].script: {people.GUNS[g].handle: "MeshHandle"} for g in ("carbine", "shotgun", "bow")}}
    # (587 and 138 are not in that file. 138's list was counted from its asset: 0 AnimationData, 2 MeshHandle, 5 Mesh)
    S.parse_spawns("bandit+@1")                          # loads the dictionary
    for netid, members in want.items():
        known = names["%016x" % sim.ADIC_RECORDS[netid]]["modes"][0]["names"]
        assert {m: known[m] for m in members} == members, netid


def test_armed_bandit():
    """His root script names the body the look script draws; the gun finds it there."""
    one = person("bandit_pistol_t2", "live")
    root, look, gun = one.ds["instances"]
    assert (root["script"], look["script"], gun["script"]) == (31, 368, 587) and [root["id"], look["id"], gun["id"]] == [1, 2, 3]
    assert root["state"]["branch_value"] == sum(1 << b for b in (51, 52, 68, 73, 76, 77, 80))
    assert look["state"]["branch_value"] == 2 and gun["state"]["branch_value"] == 0b111 << 43
    linked = S.with_links(one.ds["instances"], 100)
    at = lambda i, member: (lambda h: (h.entity, h.instance, h.node))(linked[i]["state"]["var_values"][member])
    assert at(0, 13) == (100, 2, 3) == at(1, 1) and at(2, 1) == (100, 3, 58)
    guns = {n: script["script"] for n in NAMES for script in person(n, "live").ds["instances"][2:]}
    assert guns["bandit_bow"] == 217 and guns["bandit_carbine_t3"] == 548 and guns["bandit_shotgunner_t2"] == 509
    assert guns["bandit_breech_t2"] == guns["bandit_sapistol"] == 138 and "target_dummy" not in guns and "vendor_stable" not in guns
    assert guns["bandit_sniper_t4"] == guns["bandit_sniper_t5"] == 548      # their own script has no number and draws the same rifle
    named = script_of(person("bandit_breech_t2", "live"), 138)["state"]["var_values"]
    assert named[2] == S.OwnState(50) and isinstance(named[5], AssetRef) and list(named[0].values) == [0]
    assert all(len(person(n, "look").ds["instances"]) == 2 for n in NAMES)


def test_shopkeeper():
    root, look = person("vendor_stable", "live").ds["instances"]
    assert (root["script"], look["script"]) == (2301, 368)
    values = root["state"]["var_values"]
    assert sim.ADIC_RECORDS[values[3].number] == "Generic" and 1 <= values[7] <= 1000 and values[4].instance == look["id"]
    assert look["state"]["var_values"][9] is True
    asked("look")                                        # women and men, each with the clothes made for them
    sexes = {8 in script_of(S.parse_spawns("vendor_stable+@1")[0], 368)["state"]["var_values"] for _ in range(12)}
    assert sexes == {True, False}


def test_messages():
    """A person fits in a message, next to the player, and comes out as written."""
    for words in ("look", "live", "live,pose"):
        for name in NAMES:
            one = person(name, words)
            e, = S.build_entities([one], appear_frame=10)
            data = e.ds_data(e.appear_frame)
            assert 800 < data.num_bits < 12_000, (name, data.num_bits)
            prod = P.WorldStateProducer(controller_id=2)
            prod.add_entity(e)
            sim.try_out([S.build_entities([one], appear_frame=10)[0]])
            first, later = (prod.produce_frame(f) for f in (e.appear_frame, e.appear_frame + 1))
            size = lambda message: getattr(message, "num_bits", None) or 8 * len(message)
            assert data.num_bits < size(first) < 13_000 and size(later) < 1_500      # the scripts go once
            moving = e.bucket_payloads[P.MOVEMENT_BUCKET](e.appear_frame + 50).num_bits
            assert moving <= sim.Simulation.bits_of(one), (name, moving)


def test_pose():
    one = person("bandit_carbine", "pose")
    assert people.posed(one) and not people.posed(person("vendor_stable", "pose")) and not people.posed(person("bandit_carbine", "look"))
    assert people.posed(person("bandit_carbine", "live")) and people.posed(person("bandit_carbine", "on"))      # live brings the pose along
    asked("pose")
    e, = S.build_entities([one], appear_frame=10)
    root = one.ds["instances"][0]["state"]["var_values"]
    assert root[16] == one.ds["instances"][1]["state"]["var_values"][2] and sim.ADIC_RECORDS[root[18].netid] == P.ds_asset_id(people.HIT_VOLUMES)
    entry = lambda f: bits_of(e.bucket_payloads[P.MOVEMENT_BUCKET](f))
    assert entry(20) != entry(21) and entry(20) == entry(20)
    S.put(e, (1.0, 2.0, 3.0), 90.0, 30)                  # moved by the world: the pose goes along
    assert entry(20) != bits_of(P.encode_movement_bucket((1.0, 2.0, 3.0), rotation=(0.0, 90.0, 0.0)))
    assert people.clip_of(people.table()["people"]["bandit_carbine"])[1] == 2.0      # no gun in hand
    asked("live,pose")
    assert people.clip_of(people.table()["people"]["bandit_carbine"])[1] == 38.0
    for name in NAMES:
        people.clip_of(people.table()["people"][name])


def test_towns():
    """A town turned by 90 degrees turns its shopkeeper with it."""
    places = {"Outpost_Horse": [[1000.0, 2000.0, 30.0, 90.0]], "Nowhere": [[0.0, 0.0, 0.0, 0.0]]}
    (key, at, yaw), = people.shopkeepers(places)
    assert key == "vendor_stable" and all(map(math.isclose, at, (1000 + 600.4, 2000 + 770.7, 230.1))) and math.isclose(yaw, -85.0)
    asked("look")
    one, = S.parse_spawns(people.spawn_text(places, S.COAST_SPAWN))
    assert one.recipe == people.find("vendor_stable", S.RECIPES) and one.ds and all(abs(a - b) < 0.1 for a, b in zip(one.location, at))
    start = (5000.0, -3000.0, 120.0)                 # the player starts somewhere else: the shopkeeper stays at the counter
    one, = S.parse_spawns(people.spawn_text(places, start), start)
    assert all(abs(a - b) < 0.1 for a, b in zip(one.location, at)), (one.location, at)
    assert people.shopkeepers({}) == [] and people.spawn_text({}, S.COAST_SPAWN) == ""


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
