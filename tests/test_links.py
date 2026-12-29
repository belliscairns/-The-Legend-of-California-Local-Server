"""The links between the parts of a script (ds/world/links.py)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from ds.world import links, producer as P, script_state, sim


def state(netid, mode=P.DS_SYNC_SIMULATED):
    return script_state.state_for(sim.ADIC_RECORDS[netid], mode)


def test_added_in_simulated_mode_only():
    os.environ.pop("ALTA_LINKS", None)
    body, hud, mover = state(976), dict(state(279), var_values={33: 1.0}), state(12)
    given = [(1, 976, body), (2, 12, mover), (4, 279, hud), (5, 976, None)]
    got = links.add_links(3, given, P.DS_SYNC_SIMULATED)
    h = got[0][2]["var_values"][7]
    assert (h.entity, h.instance, h.node) == (3, 1, 99)
    assert got[1] == given[1] and got[3] == given[3] and "var_values" not in body
    v = got[2][2]["var_values"]
    assert v[33] == 1.0 and (v[6].entity, v[6].instance, v[6].node) == (3, 4, 33) and v[11].node == 49
    assert links.add_links(3, given, P.DS_SYNC_VIEWED) == given
    P.encode_ds_data(got[:3], P.DS_SYNC_SIMULATED)                       # every member number exists


def test_switch():
    given = [(1, 976, state(976)), (4, 279, state(279))]
    for text, want in (("0", set()), ("976", {976}), ("976,279", {976, 279}), ("on", {976, 279}), ("5", set())):
        os.environ["ALTA_LINKS"] = text
        got = links.add_links(3, given, P.DS_SYNC_SIMULATED)
        assert {n for _, n, s in got if s.get("var_values")} == want, text
    os.environ.pop("ALTA_LINKS", None)


if __name__ == "__main__":
    sim.load_adic(os.path.join(os.path.dirname(__file__), "..", "data", "Alta.adic"))
    test_added_in_simulated_mode_only(); test_switch(); print("links: ok")
