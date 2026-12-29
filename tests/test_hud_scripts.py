"""The tables of ds/world/hud_scripts.py against the recorded script shapes and the encoder. Standalone:
    .venv\\Scripts\\python.exe tests\\test_hud_scripts.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ds.unreal.bitio import BitWriter
from ds.world import hud_scripts as hs
from ds.world import producer, script_state


def test_mover_numbers():
    # The Simulated numbers, with the Simulated-only members dropped, are the Viewed numbers the server uses.
    assert len(hs.MOVER_SIM_ONLY) == hs.MOVER_SIM_MEMBERS - hs.MOVER_VIEWED_MEMBERS
    viewed = {name: hs.mover_viewed_member(m) for name, m in hs.MOVER_SIM.items()}
    assert viewed["StandingMaxSpeed"] == 15 and viewed["MovementScalarFinal"] == 14
    assert viewed["WalkingSpeedStatMult"] == 17 and viewed["CrouchingSpeedStatMult"] == 10
    assert viewed["PlayerMover"] == 24 and viewed["Condition4Flag"] is None
    assert hs.mover_var_values(25, 600.0) == {15: 600.0, 14: 1.0, 17: 1.0, 10: 1.0}    # as ds/server.py today
    assert hs.mover_var_values(38, 600.0) == {22: 600.0, 21: 1.0, 24: 1.0, 17: 1.0, 36: True, 37: True}
    assert hs.mover_var_values(38, 0) == {} and hs.mover_var_values(11) == {}


def test_recorded_shapes():
    # data/script_state.json, keyed by script asset id: the HUD script and the mover script.
    for asset_id, bits, sim, viewed in (
            (0x66eee37757faf6b3, hs.HUD_BRANCH_BITS, (hs.HUD_SIM_TYPE, hs.HUD_SIM_MEMBERS),
             (hs.HUD_VIEWED_TYPE, hs.HUD_VIEWED_MEMBERS)),
            (0x66eef3983d6bc590, 61, (hs.MOVER_SIM_TYPE, hs.MOVER_SIM_MEMBERS),
             (hs.MOVER_VIEWED_TYPE, hs.MOVER_VIEWED_MEMBERS))):
        got = script_state.state_for(asset_id, hs.SYNC_SIMULATED)
        if got is None:
            print("   (no recorded shape for %016x: skipped)" % asset_id)
            continue
        assert got["branch_bits"] == bits, got
        assert (got["var_type"], got["var_members"]) == sim, got
        got = script_state.state_for(asset_id, hs.SYNC_VIEWED)
        assert (got["var_type"], got["var_members"]) == viewed, got


def test_hud_bits():
    assert hs.hud_branch() == 0x1000000000000000 and hs.hud_branch(False) == 0
    assert hs.hud_branch(True, True) == (1 << 60) | (1 << 93)
    assert all(bit < hs.HUD_BRANCH_BITS for bit in hs.HUD_BITS.values())
    assert hs.body_extra_scripts() == "12:c,225,279:1000000000000000"
    assert hs.body_extra_scripts(main_hud=False) == "12:c,225,279"
    own = [first for _, _, first, *_ in hs.HUD_WIDGET_STATES]
    assert len(set(own)) == len(own) and all(b < hs.HUD_BRANCH_BITS for b in own)
    assert [s for s, *_ in hs.HUD_WIDGET_STATES if s in (25, 68, 71)] == [25, 68, 71]    # the always-on three


def test_mode2_values_encode():
    # The encoder takes the mode 2 table (numbers and true/false members) for the 38-member type.
    w = BitWriter()
    producer.write_variable_scope(w, hs.MOVER_SIM_TYPE, hs.MOVER_SIM_MEMBERS,
                                  values=hs.mover_var_values(hs.MOVER_SIM_MEMBERS, 600.0))
    plain = BitWriter()
    producer.write_variable_scope(plain, hs.MOVER_SIM_TYPE, hs.MOVER_SIM_MEMBERS)
    assert w.num_bits > plain.num_bits + 4 * 32          # four numbers of 32 bits and two single bits


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all hud_scripts tests passed")
