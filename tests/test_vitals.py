"""The tables of ds/world/vitals.py against the recorded script shapes and the encoder. Standalone:
    .venv\\Scripts\\python.exe tests\\test_vitals.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ds.unreal.bitio import BitReader, BitWriter
from ds.world import producer, script_state
from ds.world import vitals as vt


def _bits(w):
    data = w.to_bytes()
    return [data[i >> 3] >> (i & 7) & 1 for i in range(w.num_bits)]


def _kinds(shape, mode):
    """[(kind, size)] of the variables type the script uses in this sync mode."""
    t = shape["types"][str(shape["abbreviated"][mode])]
    offs = [o for o, _ in t["kinds"]] + [t["size"]]
    return [(k, offs[i + 1] - offs[i]) for i, (_o, k) in enumerate(t["kinds"])]


NUMBER, BOOL = "14d447968", "14d447728"


def test_recorded_shapes():
    # data/script_state.json, keyed by script asset id.
    for path, variables, bits, sim, remote, viewed in (
            (vt.HEALTH_SCRIPT, vt.HEALTH_VARS, vt.HEALTH_BRANCH_BITS, (vt.HEALTH_SIM_TYPE, vt.HEALTH_SIM_MEMBERS),
             vt.HEALTH_REMOTE_TYPE, (vt.HEALTH_VIEWED_TYPE, vt.HEALTH_VIEWED_MEMBERS)),
            (vt.HUNGER_SCRIPT, vt.HUNGER_VARS, vt.HUNGER_BRANCH_BITS, (vt.HUNGER_SIM_TYPE, vt.HUNGER_SIM_MEMBERS),
             vt.HUNGER_REMOTE_TYPE, (vt.HUNGER_VIEWED_TYPE, vt.HUNGER_VIEWED_MEMBERS)),
            (vt.COMFORT_SCRIPT, vt.COMFORT_VARS, vt.COMFORT_BRANCH_BITS,
             (vt.COMFORT_SIM_TYPE, vt.COMFORT_SIM_MEMBERS), vt.COMFORT_REMOTE_TYPE,
             (vt.COMFORT_VIEWED_TYPE, vt.COMFORT_VIEWED_MEMBERS))):
        shape = script_state.load()[f"{producer.ds_asset_id(path):016x}"]
        assert shape["branch_bits"] == [bits] * 3, path
        assert shape["abbreviated"] == [remote, viewed[0], sim[0]], path
        assert len(variables) == sim[1] == shape["types"][str(sim[0])]["members"], path
        assert shape["types"][str(viewed[0])]["members"] == viewed[1], path
        # every variable the list calls a number / true-false is one in the Simulated type, at that place
        kinds = _kinds(shape, 2)
        for i, (name, kind, _modes) in enumerate(variables):
            if kind == "number":
                assert kinds[i] == (NUMBER, 4), (path, name)
            elif kind == "bool":
                assert kinds[i][0] == BOOL, (path, name)
            elif kind == "chaser":
                assert kinds[i][1] == 16, (path, name)
            else:
                assert kinds[i][0] not in (NUMBER, BOOL), (path, name)


def test_viewed_orders():
    # The Viewed order of each script lines up with the kinds of the recorded Viewed type.
    for path, variables, order in ((vt.HEALTH_SCRIPT, vt.HEALTH_VARS, vt.HEALTH_VIEWED_ORDER),
                                   (vt.HUNGER_SCRIPT, vt.HUNGER_VARS, vt.HUNGER_VIEWED_ORDER),
                                   (vt.COMFORT_SCRIPT, vt.COMFORT_VARS, vt.COMFORT_VIEWED_ORDER)):
        shape = script_state.load()[f"{producer.ds_asset_id(path):016x}"]
        sim, viewed = _kinds(shape, 2), _kinds(shape, 1)
        assert len(order) == len(viewed), path
        last = -1
        for place, name in enumerate(order):
            if name is None:
                assert viewed[place] == (NUMBER, 4), path       # the two unsettled places hold numbers
                continue
            i = vt.sim_member(variables, name)
            assert i > last and sim[i] == viewed[place], (path, name)
            last = i
        # every variable the asset marks Viewed is in the order (or one of the unsettled places)
        marked = [n for n, _k, m in variables if m & 2]
        assert all(n in order for n in marked if n != "HungerState"), path
    assert vt.viewed_member(vt.HEALTH_VIEWED_ORDER, "HealthCurrent") == 6
    assert vt.viewed_member(vt.HEALTH_VIEWED_ORDER, "CurrentState") == 5
    assert vt.viewed_member(vt.HUNGER_VIEWED_ORDER, "HungerCurrent") == 1
    assert vt.viewed_member(vt.HUNGER_VIEWED_ORDER, "HungerState") is None


def test_sim_numbers():
    assert vt.sim_member(vt.HEALTH_VARS, "HealthCurrent") == 16 and vt.sim_member(vt.HEALTH_VARS, "IsAlive") == 28
    assert vt.sim_member(vt.HUNGER_VARS, "HungerCurrent") == 3 and vt.sim_member(vt.HUNGER_VARS, "HungerState") == 19
    assert vt.sim_member(vt.COMFORT_VARS, "Comfort") == 5
    # Hunger: the variables in no mode are exactly the bits missing from the recorded "variables read" mask.
    mask = sum(1 << i for i, (_n, _k, m) in enumerate(vt.HUNGER_VARS) if m & 4)
    shape = script_state.load()[f"{producer.ds_asset_id(vt.HUNGER_SCRIPT):016x}"]
    assert mask == vt.HUNGER_SIM_MASK == int(shape["sim_var_mask"][1], 16)
    assert vt.sim_wire_member(vt.HUNGER_VARS, "HungerState") == 18
    assert vt.sim_wire_member(vt.HUNGER_VARS, "DamageDone_Amount") is None
    assert script_state.state_for(producer.ds_asset_id(vt.HUNGER_SCRIPT), 2)["var_members"] == 24
    # The HUD's health numbers are numbers in its recorded Simulated type, the two flags true/false.
    hud = script_state.load()[f"{producer.ds_asset_id(vt.HUD_SCRIPT):016x}"]
    kinds = _kinds(hud, 2)
    assert hud["abbreviated"][2] == vt.HUD_SIM_TYPE and len(kinds) == vt.HUD_SIM_MEMBERS
    for name, i in vt.HUD_HEALTH_SIM.items():
        assert kinds[i][0] == (BOOL if name.startswith("is") else NUMBER), name


def test_values():
    assert vt.health_var_values(11, 80.0) == {6: 80.0}
    assert vt.health_var_values(36) == {16: 100.0, 28: True}
    assert vt.health_var_values(34) == {14: 100.0, 26: True}
    assert vt.health_var_values(5) == {}
    assert vt.comfort_var_values(4, 2.0, 1.0) == {2: 2.0, 3: 1.0}
    assert vt.comfort_var_values(9, 2.0, 1.0) == {5: 2.0, 6: 1.0}
    assert vt.hud_health_var_values(42, 75.0, 100.0) == {33: 100.0, 34: 75.0, 35: 100.0}
    assert vt.hud_health_var_values(17) == {}
    assert vt.hunger_var_values(6) == {1: (0, 30.0, 1.0 / 60.0, 0.0)}
    assert list(vt.hunger_var_values(24)) == [3] and list(vt.hunger_var_values(26)) == [3]
    assert vt.extra_scripts_text() == "12:c,225,45,625,1102"


def test_scope_writer():
    # Without chasers the bits are producer's own.
    for values in ({}, {6: 100.0}, {2: 1.5, 3: True}):
        a, b = BitWriter(), BitWriter()
        vt.write_variable_scope(a, 178, 11, values=values)
        producer.write_variable_scope(b, 178, 11, values=values)
        assert _bits(a) == _bits(b), values
    # With a chaser: the same header, then the member as the worked-out form says.
    a, b = BitWriter(), BitWriter()
    vt.write_variable_scope(a, 108, 6, values={1: (7, 30.0, 0.5, 0.0)})
    producer.write_variable_scope(b, 108, 6, values={})
    head = b.num_bits - len(producer._RUN_CODES[6])
    assert _bits(a)[:head] == _bits(b)[:head]
    r = BitReader(a.to_bytes(), a.num_bits)
    r.read_bits(head)
    assert producer._read_run(r) == 1                    # member 0 unchanged, member 1 (HungerCurrent) changed
    assert producer._read_run(r) == 0 and producer._read_run(r) == 0     # StartTime, Frames
    assert r.read_bits(32) == producer.TAG_PRIM and producer._read_int_delta(r) == 7
    for want in (30.0, 0.5, 0.0):
        assert producer._read_run(r) == 0 and r.read_bits(32) == producer.TAG_PRIM and r.read_bit() == 0
        assert struct.unpack("<f", struct.pack("<I", r.read_bits(32)))[0] == want
    assert producer._read_run(r) == 4 and r.bits_left == 0   # members 2..5 unchanged, the pending "changed" ends it
    try:
        vt.write_variable_scope(BitWriter(), 108, 6, values={6: (0, 1.0, 1.0, 1.0)})
        raise AssertionError("member 6 of 6 was accepted")
    except producer.BucketPayloadUnknown:
        pass


def test_instances():
    # Viewed: three instance records the existing encoder takes and its own reader reads back.
    inst = vt.body_vitals_instances(vt.SYNC_VIEWED, 10)
    assert [(i, n) for i, n, _s in inst] == [(10, 45), (11, 625), (12, 1102)]
    inst = [(i, n, {k: v for k, v in s.items() if k not in ("var_kinds", "start_values")})
            for i, n, s in inst]                             # both come from script_state.py
    assert inst[0][2] == {"branch_bits": 93, "branch_value": 0, "var_type": 178, "var_members": 11,
                          "var_values": {6: 100.0}}
    assert inst[1][2] == {"branch_bits": 56, "branch_value": 0, "var_type": 108, "var_members": 6}
    assert inst[2][2]["var_values"] == {2: 0.0, 3: 1.0} and inst[2][2]["var_type"] == 46
    plain = [(i, n, {k: v for k, v in s.items() if k != "var_values"}) for i, n, s in inst]
    w = producer.encode_ds_data(plain, producer.DS_SYNC_VIEWED)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert r.read_bit() == 1
    back = producer.decode_ds_data(r)
    assert [(d["id"], d["script"], d["var_type"], d["var_members"]) for d in back["instances"]] == \
        [(10, 45, 178, 11), (11, 625, 108, 6), (12, 1102, 46, 4)]
    assert producer.encode_ds_data(inst, producer.DS_SYNC_VIEWED).num_bits > w.num_bits   # the values add bits
    # Simulated: health without its two in-no-mode variables, hunger with the masked count.
    sim = vt.body_vitals_instances(vt.SYNC_SIMULATED, 10)
    assert sim[0][2]["var_members"] == 34          # mask ffffffbf7 recorded live, 22 December 2026 (run 013652)
    assert sim[0][2]["var_type"] == 174 and sim[0][2]["var_values"] == {14: 100.0, 26: True}
    assert sim[1][2]["var_type"] == 104 and sim[1][2]["var_members"] == 24
    assert sim[2][2]["var_values"] == {5: 0.0, 6: 1.0}
    assert producer.encode_ds_data(sim, producer.DS_SYNC_SIMULATED).num_bits > 0
    # The health component, recorded on 22 December 2026 (run 020143): 27 branch bits, 18 Simulated variables.
    assert vt.instance_state(vt.COMPONENT_HEALTH_SCRIPT, vt.SYNC_VIEWED)["branch_bits"] == 27
    assert vt.instance_state(vt.COMPONENT_HEALTH_SCRIPT, 2)["var_members"] == 18
    st = vt.instance_state(vt.HEALTH_SCRIPT, vt.SYNC_VIEWED, {6: 50.0})
    assert st["var_values"] == {6: 50.0} and st["var_type"] == 178


def test_hunger_limits_read():
    # The limits the Hunger class uses are the DR_Hunger start values recorded in script_values.json.
    import json
    rec = [r for r in json.load(open(os.path.join(os.path.dirname(__file__), "..", "data",
                                                   "script_values.json"))).values() if r.get("netid") == 625][0]
    start = rec["modes"][2]["start"]
    names = rec["modes"][2]["names"]
    read = {names[int(k)]: v for k, v in start.items()}
    assert read["HungerMax"] == vt.HUNGER_MAX == 45.0
    assert read["HungerLowMax"] == vt.HUNGER_LOW_MAX == 15.0
    assert read["HealthRegenPerSecond"] == vt.HEALTH_REGEN_PER_SECOND == 15.0
    assert read["HealthRegenMulti"] == vt.HEALTH_REGEN_MULTI == 1.0


def test_hunger_states():
    assert vt.Hunger().state == 1                       # full (45), no meal buff
    assert vt.Hunger(current=10.0).state == 2           # 0 < 10 < 15: hungry
    assert vt.Hunger(current=0.0).state == 3            # starving
    fed = vt.Hunger(current=20.0)
    fed.eat(5.0)
    assert fed.buff_from_meal and fed.state == 0        # a meal buff while fed: well fed
    assert vt.Hunger(current=15.0).state == 1 and vt.Hunger(current=14.9).state == 2   # the HungerLowMax edge


def test_hunger_step_and_eat():
    h = vt.Hunger(current=30.0)
    before = h.version
    h.step(60.0)                                        # falls HUNGER_RATE (1/60) a second: 1.0 in 60 s
    assert abs(h.current - 29.0) < 1e-6 and h.version > before
    h.step(0.0)
    assert h.version == before + 1                      # no time, no change, no new version
    low = vt.Hunger(current=0.5)
    low.step(600.0)
    assert low.current == 0.0 and low.state == 3        # clamps at HungerMin, does not go negative
    cap = vt.Hunger(current=40.0)
    assert cap.eat(10.0) == 5.0 and cap.current == 45.0  # capped at HungerMax, returns what was added
    assert vt.Hunger(current=20.0).eat(0.0) == 0.0


def test_hunger_health_regen():
    assert vt.Hunger(current=45.0).health_regen_per_second() == 15.0   # fed: HealthRegenPerSecond * HealthRegenMulti
    assert vt.Hunger(current=10.0).health_regen_per_second() == 0.0    # hungry: stops
    assert vt.Hunger(current=0.0).health_regen_per_second() == 0.0     # starving: no positive regen


def test_hunger_send_values():
    h = vt.Hunger(current=10.0)                         # state 2
    # Simulated, 24 masked members: HungerState (number) at wire member 18; nothing else by default.
    assert h.send_values(625, 24, vt.SYNC_SIMULATED) == {18: 2.0}
    assert h.send_values(625, 26, vt.SYNC_SIMULATED) == {19: 2.0}       # full 26-member type: sim place 19
    # Viewed: HungerState's place is not pinned, so nothing by default.
    assert h.send_values(625, 6, vt.SYNC_VIEWED) == {}
    # The HUD and foreign scripts get nothing from hunger.
    assert h.send_values(279, 42, vt.SYNC_SIMULATED) == {} and h.send_values(45, 36, vt.SYNC_SIMULATED) == {}
    # With the chaser asked for: HungerCurrent joins, as a 4-tuple (the recorded chaser kind), never a guess.
    sim = h.send_values(625, 24, vt.SYNC_SIMULATED, frame=5, include_chaser=True)
    assert set(sim) == {18, 3} and isinstance(sim[3], tuple) and len(sim[3]) == 4
    viewed = h.send_values(625, 6, vt.SYNC_VIEWED, frame=5, include_chaser=True)
    assert set(viewed) == {1} and isinstance(viewed[1], tuple)
    # Only recorded kinds leave: every plain value is a number/true-false, every tuple is a chaser member.
    for members, mode in ((24, vt.SYNC_SIMULATED), (26, vt.SYNC_SIMULATED), (6, vt.SYNC_VIEWED)):
        number = vt.sim_wire_member if members == 24 else vt.sim_member
        for member, value in h.send_values(625, members, mode, frame=5, include_chaser=True).items():
            if isinstance(value, tuple):
                name = "HungerCurrent"
            else:
                assert isinstance(value, (int, float)) and not isinstance(value, bool) or isinstance(value, bool)
                name = "HungerState"
            kind = dict((n, k) for n, k, _m in vt.HUNGER_VARS)[name]
            assert kind in ("number", "chaser"), (name, kind)


def test_hunger_live_state():
    h = vt.Hunger(current=10.0)
    st = vt.instance_state(vt.HUNGER_SCRIPT, vt.SYNC_SIMULATED)
    live = h.live_state(st)
    assert live is not None and live["var_values"][18] == 2.0 and live["var_type"] == 104
    assert h.live_state(vt.instance_state(vt.HUNGER_SCRIPT, vt.SYNC_VIEWED)) is None   # nothing safe in Viewed


def test_food_value():
    assert vt.food_value("cooked_food_jerky") == 45.0
    assert vt.food_value("Jerky") == 45.0 and vt.food_value("JERKY") == 45.0          # id or friendly name
    assert vt.food_value("Nopal") == 3.0 and vt.food_value("cactus_pad") == 3.0
    assert vt.food_value("potato") == 3.0
    assert vt.food_value("not_a_food_at_all") is None and vt.food_value("") is None and vt.food_value(None) is None
    assert vt.Hunger(current=20.0).eat_item("cooked_food_charred_meat") == 20.0       # 20 hunger
    assert vt.Hunger(current=20.0).eat_item("rock") == 0.0
    assert max(vt.FOOD_HUNGER.values()) == vt.HUNGER_MAX                              # a full meal fills the bar


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all vitals tests passed")
