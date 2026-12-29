"""The rows behind ALTA_WEAPON_MORE and ALTA_WEAPON_STAND_IN made ready to be switched on (25 December 2026, swarm 3 worker 1):
the recurve bow is drawn like the short one, a powder gun tells which of its four reload stages it is in, Berg's Mighty Pick digs,
and what is in the hands when the switches go off lies in the backpack at once. Standalone: python tests/test_weapon_rows_ready.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import gun_arms, stations, tracer, weapons as W  # noqa: E402
from ds.world.body_anim import FIRE  # noqa: E402
from ds.world.weapons import AIM, RELOAD  # noqa: E402
from tests import test_trade_play as T  # noqa: E402
from tests.test_everything import switches  # noqa: E402  (sets the room of a message as well)
from tests.test_weapons import MORE, _armed, _press, _Settings, _wait  # noqa: E402

STAGE = W.MORE["ReloadStage"]


def test_the_stage_of_a_powder_reload():
    for key, times in (("powder_pistol", (0.966667, 3.033333, 2.666667, 1.433333)), ("powder_rifle", (1.0, 2.433333, 4.166667, 1.666667))):
        w = W.WEAPONS[key]
        assert w.stages == times and abs(sum(times) - w.reload[1]) < 1e-4, key       # READ StageDurations; the loop is all four
        with _Settings(ALTA_GUN_ARMS="1", **MORE):
            c, a = _armed({w.slots[0]: key})
            arms = gun_arms.of(a)
            rest = a.more_values()
            assert "ReloadStage" not in rest, "a gun at rest is sent as every other gun"
            _press(a, FIRE)
            _wait(c, a, 1.2)
            _press(a, RELOAD)
            _wait(c, a, w.reload[0] + 0.05)
            seen, versions = [], []
            for n, seconds in enumerate(times):
                moving = arms.reload(5_000)[gun_arms.LOOP]
                assert a.reload == "ReloadLoop" and a.rounds[a.slot] == 0, (key, n)
                assert (moving.start, moving.target) == (n, n + 1) and abs(moving.rate - 1 / seconds) < 1e-3, (key, n, moving)
                seen.append(a.more_values().get("ReloadStage", 0.0))
                versions.append(a._key())
                _wait(c, a, seconds)
            assert seen == [0.0, 1.0, 2.0, 3.0] and len(set(versions)) == 4, "each stage goes out by itself"
            assert a.rounds[a.slot] == 1 and a.reload == "ReloadOutro" and "ReloadStage" not in a.more_values()


def test_the_stage_fits_the_script():
    """READ DR_PlayerAnimation: member 43 is ReloadStage; a number in the recorded shape of script 9."""
    from ds.world import producer, script_state
    with _Settings(ALTA_GUN_ARMS="1", **MORE):
        c, a = _armed({3: "powder_pistol"})
        _press(a, FIRE)
        _wait(c, a, 1.2)
        _press(a, RELOAD)
        _wait(c, a, 0.75 + 1.5)
        state = a.live_state(9, W.recorded(9))
        assert STAGE == 43 and state["var_values"][STAGE] == 1.0
        assert script_state.fitting_values(state, 9) == state["var_values"]
        assert producer.encode_ds_data([(6, 9, state)], 2)


def test_no_other_gun_has_stages():
    assert {k for k, w in W.WEAPONS.items() if w.stages} == {"powder_pistol", "powder_rifle"} <= W.NEW
    c, a = _armed()                                             # the revolver, no switch
    a.rounds[3] = 0
    _press(a, RELOAD)
    _wait(c, a, 1.3)
    assert a.reload == "ReloadLoop" and a.reload_stage() is None and "ReloadStage" not in a.more_values()


def test_bergs_pick_digs():
    with _Settings(ALTA_WEAPON_MORE="0"):
        assert len(stations.Digging.tools()) == 4, "off: the four as before"
    with _Settings(**MORE):
        tools = stations.Digging.tools()
    assert tools["pickaxe_legendary_thrown"] == {"strength": 30.0, "size": 1.2, "yield": 0.6, "tier": 4}      # READ all_DCR.txt line 41674
    assert tools["pickaxe_t1"]["strength"] == 1.0 and tools["pickaxe_t4"]["strength"] == 27.0 and len(tools) == 5


def _take(g, key):
    s = g.server
    said = g.say("/give " + key, 1.0)
    at = next((n for n, (_e, k, _c) in s.world.bag.slots.items() if k == key), None)
    assert at is not None, said
    assert s.item_moves.on_equip(key, s.world.bag.slots[at][0], at), key
    g.play(seconds=1.5)


def test_the_recurve_bow_is_drawn():
    """With the switches of the start file and ALTA_BOW_DRAW=1, which play.py sets."""
    assert set(tracer.ARROWS) == {k for k, w in W.WEAPONS.items() if w.word == "Bow"}, "each bow has its arrow"
    with T.Started(**{**switches(), "ALTA_SAVE": "0", "ALTA_BOW_DRAW": "1", "ALTA_WILDLIFE": "0", "ALTA_WEAPON_MORE": "1"}) as g:
        a = g.server.body_anim
        g.say("/give arrows_tier3 9", 1.0)
        for key in ("wooden_bow", "recurve_bow"):
            if key not in a.slots.values():
                _take(g, key) if key not in g.bag() else None
            if key not in a.slots.values():
                at = next(n for n, (_e, k, _c) in g.server.world.bag.slots.items() if k == key)
                assert g.server.item_moves.on_equip(key, g.server.world.bag.slots[at][0], at)
            g.play(seconds=3.0)
            assert a.slots[a.slot] == key and a.rounds[a.slot] == 1, (key, a.slots, a.rounds)
            shots = a.shots
            g.play(FIRE)
            g.play(seconds=0.5)
            assert a.shots == shots, f"{key}: a click without the aim looses nothing"
            g.play(AIM, seconds=1.0)
            assert g.server.combat.anim.bow_draw.started is not None, key
            g.play(AIM, FIRE, seconds=0.2)
            g.play(seconds=0.5)
            assert a.shots == shots + 1, key
        assert g.server.combat.tracer.flown == 2 and g.server.combat.tracer.told == 0, "two arrows, no streak of a bullet"
        assert not [x for x in g.faults.lines if "[PARTY]" not in x], g.faults.lines


THINGS = ("recurve_bow", "powder_pistol", "axe_t3", "pickaxe_legendary_thrown", "spear_white_stag_unique")


def test_on_and_off_and_on_again():
    from ds.world import persistence
    real = T.new_server

    def kept():
        server = real()
        server.keeper = persistence.from_env(server)            # as ds/play.py
        return server

    def visit(more, do):
        with T.Started(**{**switches(), "ALTA_SAVE": path, **more}) as g:
            do(g)
            g.play(seconds=1.0)
            assert not [x for x in g.faults.lines if "[PARTY]" not in x], g.faults.lines
            g.game.leave()
            g.server.keeper.close()

    def arm(g):
        g.say("/clearinventory")
        g.say("/give ammo_powder_weapons_tier3 3", 1.0)
        for key in THINGS:
            _take(g, key)
            if key == "powder_pistol":
                g.play(RELOAD)
                g.play(seconds=11.0)
                assert g.server.body_anim.rounds[3] == 1 and g.server.body_anim.loaded[3] == "ammo_powder_weapons_tier3"

    def held(g):
        a = g.server.body_anim
        assert sorted(a.slots.values()) == sorted(THINGS) and not set(THINGS) & set(g.bag()), (a.slots, g.bag())
        assert a.rounds[3] == 1 and a.loaded[3] == "ammo_powder_weapons_tier3"

    def packed(g):
        a, bag = g.server.body_anim, g.server.world.bag
        assert not a.slots and all(g.bag().get(key) == 1 for key in THINGS), (a.slots, g.bag())
        number = next(e for e, k, _c in bag.slots.values() if k == "powder_pistol")
        assert a.put_away[number] == 1 and a._kind_away[number] == "ammo_powder_weapons_tier3", "loaded as it was"

    T.new_server = kept
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "saved_game.json")
            visit(MORE, arm)
            visit(MORE, held)
            visit({}, packed)                                   # it was gone for this one visit before: "stays in the file"
            visit({}, packed)

            def again(g):
                packed(g)
                bag = g.server.world.bag
                at = next(n for n, (_e, k, _c) in bag.slots.items() if k == "powder_pistol")
                assert g.server.item_moves.on_equip("powder_pistol", bag.slots[at][0], at)
                assert g.server.body_anim.rounds[3] == 1
            visit(MORE, again)
    finally:
        T.new_server = real


def test_all_of_them_are_refused_without_the_switch():
    asleep = set(W.NEW)
    assert {"recurve_bow", "powder_pistol", "powder_rifle", "axe_t2", "axe_t3", "axe_t4", "pickaxe_t2", "pickaxe_t3", "pickaxe_t4",
            "spear_white_stag_unique", "pickaxe_legendary_thrown"} <= asleep
    with _Settings(ALTA_WEAPON_MORE="0", ALTA_WEAPON_STAND_IN="0"):
        assert all("ALTA_WEAPON_MORE" in W.why_not(key) for key in asleep)
    with _Settings(ALTA_WEAPON_MORE="1", ALTA_WEAPON_STAND_IN="0"):
        no_mesh = {key for key in asleep if W.why_not(key)}
    with _Settings(**MORE):
        assert no_mesh and not {key: W.why_not(key) for key in asleep if W.why_not(key)}, "the four without an own mesh number"
    assert len(no_mesh) == 4 and {"axe_t3", "spear_white_stag_unique", "pickaxe_legendary_thrown"} <= no_mesh, no_mesh


def test_the_workbench_makes_each_of_them():
    from ds.world import crafting
    from tests.test_commands import at_work, step
    from tests.test_crafting import bag, shop_game
    made = {"axe_t2", "axe_t3", "axe_t4", "pickaxe_t2", "pickaxe_t3", "pickaxe_t4", "powder_pistol", "powder_rifle", "recurve_bow",
            "great_bison_revolver", "white_stag_spear"}         # Fellstrike and Berg's pick have no recipe in the game
    with at_work():
        for name in sorted(made):
            row = crafting.recipes()[name]
            costs = [(keys if isinstance(keys, str) else keys[-1], int(n)) for keys, n in row["costs"]]
            ds, c, t = shop_game([("workbench", 1), *costs])
            assert "near you" in c.answer(f"/craft {name}"), name
            assert c.answer("/place workbench").startswith("Workbench is up"), name
            assert c.answer(f"/craft {name}").startswith("Making 1"), name
            step(ds.world, 200)
            left = bag(ds)
            assert left.get(row["item"]) == 1 and not any(left.get(key) for key, _n in costs), (name, left)


def test_an_ancient_trunk_is_cover_until_it_falls():
    """ALTA_TREES, ALTA_COVER and ALTA_ANCIENT_TREES at once, the first two as the start file has them."""
    from tests import test_ancient_trees as N
    settings = switches()
    assert settings["ALTA_COVER"] != "0" and "fall" in settings["ALTA_TREES"], "a test of the three together"
    with N.started() as g:
        s = g.server
        tree = N.grove(g).trees[0]
        N.beside(g, tree)
        cover = s.combat.cover

        def ends():
            met = cover.meets((tree.x - 500.0, tree.y, tree.z + 150.0), (tree.x + 500.0, tree.y, tree.z + 150.0), frozenset({"trees"}))
            return met is not None and met[2] is s.timber.trees[tree.site][0]
        assert ends(), "a shot ends at the standing trunk"
        N.axe(g, "axe_t2")
        for _ in range(40):
            N.beside(g, tree)
            N.chop(g)
            site = s.gather.sites.get(tree.site)
            if site is not None and site.steps[0][0] != "tree":
                break
            assert ends(), "begun, but it still stands"
        assert site.steps[0][0] == "trunk" and not ends(), "over the felled one it goes on"
        g.play(seconds=6.0)
        assert not ends() and not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    names = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not names or name in names):
            test()
            print("ok", name, flush=True)
    print("ALL OK")
