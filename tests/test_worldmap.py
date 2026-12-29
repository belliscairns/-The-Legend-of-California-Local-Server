"""The map behind the key M (ds/world/worldmap.py): its numbers against the game's own lists, what goes out for it, and that it
goes out with the player's data. Standalone: `python tests/test_worldmap.py`."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader
from ds.world import producer, script_state, sim, spawns, worldmap
from ds.world.windows import WINDOWS
from ds.world.worldmap import ARROW_ID, MAP_ID, WorldMap
from tests.test_inventory import _Game
from tests.test_clicks import PLAYER, in_the_world, play
from tests.test_rejoin import Clock, new_server, prod_of

HERE = lambda: ((1000.0, -2000.0, 300.0), 90.0)


class setting:
    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in self.values}
        os.environ.update(self.values)

    def __exit__(self, *_):
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.update({k: v})


def again(entity, frame):
    r = BitReader(entity.ds_data(frame).to_bytes(), 1 << 20)
    assert r.read_bit() == 1
    return r


def test_the_numbers_fit_the_game():
    folder = "/Game/Alta/Gameplay/Core/Navigation/"
    script = lambda path: sim.name_to_netid(f"{folder}{path}.{path.rsplit('/', 1)[1]}:RootScript_Compiled")
    assert worldmap.why_not() == "", worldmap.why_not()
    assert spawns.root_script_netid(worldmap.RECIPE) == script("Map/DR_Map") == 4458
    assert script("NavigationMarkers/Player/DR_NavigationMarker_Player") == worldmap.ARROW
    assert script("Map/DR_Component_MapAnnotation") == worldmap.ANNOTATION
    assert script("Map/DR_Component_MapAnnotation_SpatiallyRelevant") == worldmap.SEEN_BY
    assert sim.name_to_netid(folder + "Map/STUI_EMapLayer_AnnotationsHigh.STUI_EMapLayer_AnnotationsHigh") == worldmap.LAYER_HIGH
    w = WINDOWS["map"]
    assert (w.script, w.members) == (worldmap.WINDOW_SCRIPT, worldmap.WINDOW_MEMBERS)
    interfaces = json.loads(spawns.INTERFACES_FILE.read_text())["interfaces"][worldmap.RECIPE.guid]
    asked = producer.ds_asset_id(folder + "Map/ITF_IMap.ITF_IMap")
    assert f"{asked:016x}" in interfaces, "the values with the picture and the ranges"


def test_every_value_has_the_right_kind():
    m = WorldMap(PLAYER, HERE)
    for inst in m.map_scripts() + m.arrow_scripts():
        state = inst["state"]
        assert script_state.fitting_values(state, inst["script"]).keys() == state["var_values"].keys(), inst["script"]
        assert state["branch_value"] >> state["branch_bits"] == 0


def test_the_setting():
    for text, both in (("", (False, False)), ("0", (False, False)), ("1", (True, True)), ("picture", (True, False))):
        assert worldmap.wanted(text) == both, text
        with setting(ALTA_MAP=text):
            made, out = worldmap.entities(PLAYER, HERE)
            assert [e.entity_id for e in out] == [MAP_ID, ARROW_ID][:sum(both)] and bool(made) == both[0]
            assert bool(worldmap.window_values(611, 10)) == both[0] and not worldmap.window_values(712, 10)


def test_what_the_map_says_on_the_wire():
    """Read back bit by bit as the game does (148b07e50): the recipe by its row, the values of both its interfaces unchanged."""
    m = WorldMap(PLAYER, HERE)
    r = again(m.map_entity(), 1)
    assert r.read_bits(2) == producer.DS_SYNC_SIMULATED and producer.read_small(r) == 0
    assert (r.read_bit(), producer.read_small(r), r.read_bit()) == (0, 0, 0)
    end = producer.read_netid(r) + r._pos
    assert (r.read_bit(), r.read_bit(), r.read_bit()) == (0, 0, 1)
    assert producer._read_int_delta(r) == 1 and r.read_bit() == 0 and producer.read_netid(r) == 4458 and r.read_bit() == 1
    assert producer._read_delta_form(r) and [r.read_bit() for _ in range(4)] == [1] * 4 and r.read_bits(32) == producer.TAG_BITS
    assert (r.read_bits(32), r.read_bits(32), r.read_bit()) == (13, 1 << 8 | 1 << 9, 1)
    assert producer._read_delta_form(r) and [r.read_bit() for _ in range(4)] == [1] * 4 and r.read_bits(32) == producer.TAG_DSTC
    assert [r.read_bit() for _ in range(3)] == [1] * 3 and (r.read_bit(), r.read_bit(), r.read_bits(8)) == (0, 0, 27)
    game, across = _Game(r), ("struct", 631, (("number",), ("number",)))
    assert [game.read(across) for _ in range(2)] == [[-816000.0, 822400.0]] * 2, "which part of the world the picture shows"
    assert [game.ask() for _ in range(5)] == [False] * 5, "the next five are left to the recipe"
    assert game.read(("bool",)), "the eighth: this is the world map"
    assert not game.skip and not game.pending and producer._read_run(r) == 0, "the end of the variables"
    assert r.read_bit() == 0, "Simulated: an empty list"
    guids = json.loads(spawns.GUID_FILE.read_text())["guids"]
    assert (r.read_bit(), r.read_bit()) == (1, 1) and guids[r.read_bits(14)] == worldmap.RECIPE.guid
    assert producer.read_netid(r) == 0, "the recipe's own entry"
    assert r.read_bit() == 1 and r.read_bits(8) == 0 and r.read_bit() == 1 and producer._read_int_delta(r) == 0
    assert (r.read_bit(), r.read_bit()) == (0, 0)
    for place in range(2):
        assert (r.read_bit(), r.read_bit(), r.read_bit()) == (1, 1, place) and not producer._read_delta_form(r)
    assert [r.read_bit() for _ in range(5)] == [0] * 5 and r.read_bit() == 0, "no more values, buttons, notes; no more scripts"
    assert not (r.read_bit() or producer._read_delta_form(r) or r.read_bit() or producer._read_int_delta(r)) and r._pos == end


def test_the_arrow_goes_where_the_player_goes():
    at = [((0.0, 0.0, 0.0), 0.0)]
    e = WorldMap(PLAYER, lambda: at[0]).arrow_entity()
    where = e.bucket_payloads[producer.MOVEMENT_BUCKET]
    where(1)
    at[0] = ((10.0, 0.0, 0.0), 2.0)
    where(50)
    assert e.position == (0.0, 0.0, 0.0), "a small step is not worth telling"
    at[0] = ((500.0, 40.0, 7.0), 2.0)
    where(60)
    assert e.position == (500.0, 40.0, 7.0) and e.moved_frame == 60
    at[0] = ((500.0, 40.0, 7.0), -170.0)
    where(70)
    assert e.rotation == (0.0, -170.0, 0.0)
    at[0] = None
    where(80)
    assert e.position == (500.0, 40.0, 7.0) and e.moved_frame == 70, "not known now: it stays"


def in_a_game(check, **values):
    with setting(ALTA_WINDOWS="1", **values), Clock() as clock:
        server = new_server()
        game = in_the_world(server, clock)
        prod, seen = prod_of(server, game), []
        fit = prod._fit
        prod._fit = lambda *a, **k: (lambda got: (seen.append({e.entity_id: e.entity_id in prod.sent.scripts for e in got[0]}),
                                                  got)[1])(fit(*a, **k))
        check(server, game, clock, prod, seen)
        assert not prod.failures, prod.failures


def test_in_the_running_server():
    def check(server, game, clock, prod, seen):
        assert {MAP_ID, ARROW_ID} <= prod._shown, "both are in the world"
        for key, is_open in ((WINDOWS["map"].key, "map"), (WINDOWS["map"].key, None)):
            seen.clear()
            play(server, game, clock, [key])
            assert server.panels.open == is_open
            told = [m for m in seen if m.get(PLAYER)]
            assert told and all(m[MAP_ID] for m in told), "the map's data goes out with the player's"
            assert not any(m[ARROW_ID] for m in seen), "the arrow's went out once"
            play(server, game, clock)
        server.world.player_moved((90000.0, 80000.0, 100.0))
        play(server, game, clock)
        assert prod.entities[ARROW_ID].position == (90000.0, 80000.0, 100.0), "it follows"
    in_a_game(check, ALTA_MAP="1")


def test_nothing_changes_without_the_setting():
    def check(server, game, clock, prod, seen):
        assert not {MAP_ID, ARROW_ID} & set(prod.entities) and server.world_map is None
        play(server, game, clock, [WINDOWS["map"].key])
        assert server.panels.open == "map"
    in_a_game(check, ALTA_MAP="")


# --- ALTA_MAP_ZOOM: the body says how big the marks on the map are -------------------------------------------------------

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BODY = "12:c,9:0"


def test_the_numbers_of_the_mark_size_fit_the_game():
    path = "/Game/Alta/Gameplay/Core/Components/Discoverable/DR_DiscoveryManager"
    shape = worldmap._shape(worldmap.DISCOVERY, producer.DS_SYNC_SIMULATED, worldmap.DISCOVERY_MEMBERS)
    assert sim.name_to_netid(path + ".DR_DiscoveryManager:RootScript_Compiled") == worldmap.DISCOVERY
    assert shape["branch_bits"] == 23 and worldmap.DISCOVERY_BITS >> shape["branch_bits"] == 0
    assert shape["var_kinds"][worldmap.OPTIONS][0] == 112, "a record, as the map's own ranges are"
    number, members = worldmap.OPTIONS_TYPE
    assert max(worldmap.OPTIONS_START) < members
    lists = os.path.join(ROOT, "emulator_out", "ghidra", "out", "step6", "i1items", "global_types.json")
    if os.path.exists(lists):                            # the list of every record type, written down from the running game
        record = json.load(open(lists, encoding="utf-8"))[str(number)]
        names = [m[0] for m in record["members"]]
        assert len(names) == members and names[5] == "ZoomFactor" and names[0] == "Radius", names
        for member, value in worldmap.OPTIONS_START.items():
            assert (record["members"][member][3] == "b") == isinstance(value, bool), names[member]
    printed = os.path.join(ROOT, "emulator_out", "swarm4", "game-side", "reader", "out", "DR_DiscoveryManager.txt")
    if os.path.exists(printed):                          # the script as the reader printed it: its number and start values
        text = open(printed, encoding="utf-8").read()
        assert f"NetId {worldmap.DISCOVERY} " in text and "ZoomFactor=1.5" in text and "OutpostSize=32" in text


def test_the_mark_size_is_off_until_asked_for():
    for values in ({"ALTA_MAP": "", "ALTA_MAP_ZOOM": ""}, {"ALTA_MAP": "1", "ALTA_MAP_ZOOM": ""},
                   {"ALTA_MAP": "", "ALTA_MAP_ZOOM": "1"}, {"ALTA_MAP": "1", "ALTA_MAP_ZOOM": "0"}):
        with setting(**values):
            assert worldmap.body_scripts(BODY) == BODY, values
            assert worldmap.body_state(worldmap.DISCOVERY, {"var_members": worldmap.DISCOVERY_MEMBERS}) is None, values


def test_the_mark_size_on_the_body():
    with setting(ALTA_MAP="1", ALTA_MAP_ZOOM="1"):
        assert worldmap.body_scripts(BODY) == BODY + ",1179:3"
        assert worldmap.body_scripts(BODY + ",1179:3") == BODY + ",1179:3", "once"
        assert worldmap.body_scripts("") == "", "a body without a list of scripts keeps none"
        assert worldmap.body_state(worldmap.ARROW, {"var_members": 5}) is None
        assert worldmap.body_state(worldmap.DISCOVERY, {"var_members": 2}) is None, "the Remote layout is another one"
        shape = worldmap._shape(worldmap.DISCOVERY, producer.DS_SYNC_SIMULATED, worldmap.DISCOVERY_MEMBERS)
        state = worldmap.body_state(worldmap.DISCOVERY, dict(shape, branch_value=worldmap.DISCOVERY_BITS))
        assert state["var_values"].keys() == {worldmap.OPTIONS}
        assert script_state.fitting_values(state, worldmap.DISCOVERY).keys() == {worldmap.OPTIONS}
        sent = int.from_bytes(producer.encode_ds_data([(1, worldmap.DISCOVERY, state)], producer.DS_SYNC_SIMULATED).to_bytes(),
                              "little")
        zoom = int.from_bytes(__import__("struct").pack("<f", 1.5), "little")
        assert any(sent >> n & 0xFFFFFFFF == zoom for n in range(sent.bit_length())), "ZoomFactor 1.5 is in what goes out"


def test_the_mark_size_in_the_running_server():
    bodies, real = [], producer.encode_ds_data

    def spy(instances, *args, **more):
        if any(net == 9 for _, net, _ in instances):     # the animation script: this is the player's body
            bodies.append(list(instances))
        return real(instances, *args, **more)

    def check(server, game, clock, prod, seen):
        mine = [state for _, net, state in bodies[-1] if net == worldmap.DISCOVERY]
        assert len(mine) == 1, [net for _, net, _ in bodies[-1]]
        assert mine[0]["branch_value"] == worldmap.DISCOVERY_BITS and mine[0]["var_members"] == worldmap.DISCOVERY_MEMBERS
        value = mine[0]["var_values"][worldmap.OPTIONS]
        assert (value.type_id, value.members) == worldmap.OPTIONS_TYPE and value.values[5] == 1.5
        play(server, game, clock, [WINDOWS["map"].key])
        assert server.panels.open == "map"
        assert all(worldmap.DISCOVERY in [net for _, net, _ in body] for body in bodies), "also when the body is told again"

    def without(server, game, clock, prod, seen):
        play(server, game, clock, [WINDOWS["map"].key])
        assert bodies and not any(net == worldmap.DISCOVERY for body in bodies for _, net, _ in body)
    producer.encode_ds_data = spy
    try:
        in_a_game(check, ALTA_MAP="1", ALTA_MAP_ZOOM="1")
        del bodies[:]
        in_a_game(without, ALTA_MAP="1", ALTA_MAP_ZOOM="")
    finally:
        producer.encode_ds_data = real


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as ex:                          # noqa: BLE001 - show every one that fails
                import traceback
                failed += 1
                print("FAIL", name, "-", type(ex).__name__, str(ex)[:300], traceback.format_exc().splitlines()[-3])
    print("all passed" if not failed else f"{failed} failed")
    sys.exit(bool(failed))
