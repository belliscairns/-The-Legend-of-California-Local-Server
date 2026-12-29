"""The guard that keeps a value of the wrong kind out of a script's variables (script_state.fitting_values)."""
import logging, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from ds.world import health, hud_scripts, links, producer as P, script_state, sim, vitals


def state(netid, mode):
    return script_state.state_for(sim.ADIC_RECORDS[netid], mode)


def test_wrong_kinds_are_left_out():
    logging.getLogger("ds.script_state").disabled = True
    stone = state(36, 0)                       # 15 scene (a link), 36 isPlaced, 12 a list, 33 an entity
    link = P.NodeHandle(100, 3, 52)
    good = {15: link, 36: True}
    assert script_state.fitting_values(dict(stone, var_values=good)) == good
    assert script_state.fitting_values(dict(stone, var_values={**good, 12: link, 33: True, 34: False, 99: 1.0})) == good
    assert script_state.fitting_values({"var_values": {3: 1.0}}) == {3: 1.0}      # no recorded kinds: as before
    logging.getLogger("ds.script_state").disabled = False


def test_what_the_server_sends_fits():
    for netid in (12, 45, 279, 1102, 34):
        s = state(netid, 2)
        if s is None: continue
        v = hud_scripts.mover_var_values(s["var_members"], 600.0) if netid == 12 else vitals.body_var_values(netid, s["var_members"], 100.0)
        if v: assert script_state.fitting_values(dict(s, var_values=v), netid) == {**s.get("start_values", {}), **v}, netid
    for netid, made in links.MADE.items():
        s = links.add_links(3, [(1, netid, state(netid, 2))], 2)[0][2]
        assert set(script_state.fitting_values(s, netid)) == set(made), netid


if __name__ == "__main__":
    sim.load_adic(os.path.join(os.path.dirname(__file__), "..", "data", "Alta.adic"))
    test_wrong_kinds_are_left_out(); test_what_the_server_sends_fits(); print("script state values: ok")
