"""The Furnish tab, the icebox and hung heads (ds/world/furnish.py). Run: PYTHONPATH=. python tests/test_furnish.py [part of a name]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_far as F, build_menu as M, build_place as BP, building as B, furnish as U, furnish_props as T, home_more as H, producer, prompts, storage  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_build_menu import begin, put  # noqa: E402
from tests.test_build_tools import Yard, refused  # noqa: E402


class Room(Yard):
    def __init__(self, **more):
        B._data = None
        U._numbers.clear()
        super().__init__(**more)

    def __exit__(self, *a):
        super().__exit__(*a)
        B._data = None


def mine():
    return {k: v for k, v in producer.ANNOUNCED.items() if k in U.NUMBERS}


def test_the_table():
    rows = T.rows()
    assert len(rows) == 132 and len(T.BLOCKED) == 53 and len(T.HEADS) == 28 and not {"prop_" + k for k in T.BLOCKED} & set(rows)
    furnish = B.data()["furnish"]
    assert all(k in furnish and furnish[k]["costs"] for k in rows), "every one has the game's own price"
    assert all(r["path"].startswith("/Game/Alta/") and r["path"].rsplit(".", 1)[1] == r["path"].rsplit("/", 1)[1].split(".")[0] and r["rule"] in "FWS"
               and r["group"] in U.GROUPS for r in rows.values())
    assert T.head("trophy_head_wolf")[0].endswith("/Wolf/Mounted/SM_Gray_Wolf_Mounted.SM_Gray_Wolf_Mounted") and T.head("rope") is None


def test_off():
    with Room() as g:
        assert not [ln for ln in M.Main(g.b.menu).lines() if ln.name == "Furnish"] and not g.b.menu.can_show(U.ICEBOX) and U._now is None
        assert "prop_banneton" not in B.data()["placed"] and "own" in B.data()["placed"][U.ICEBOX]


def test_a_prop_from_the_menu():
    with Room(ALTA_FURNISH="props") as g:
        g.go(0, 0)
        page = U._pages()[0](g.b.menu, 0, M.Main(g.b.menu))
        assert "Furnish" in [ln.name for ln in M.Main(g.b.menu).lines()] or [ln for ln in M.Main(g.b.menu).lines() if ln.name.startswith("Furnish")]
        names = [ln.name for ln in page.lines()]
        assert len(names) == 13, names
        group = U._pages()[1](g.b.menu, 0, page, "Containers")
        rows = group.lines()
        assert len(rows) == 13 and len({r.name for r in rows}) == 13, [r.name for r in rows]
        assert not mine(), "a list announces nothing"
        key = "prop_generic_crate_small_a"
        item = next(i for i in group.items() if i.key == key)
        refused(lambda: g.b.menu.choose(item, group), "you lack")
        for one, n in item.costs:
            g.server.giver.give(one if isinstance(one, str) else one[0], float(n))
        g.play(seconds=2.0)
        g.b.menu.choose(item, group)
        g.play(seconds=0.3)
        path = T.rows()[key]["path"]
        assert mine() == {U._numbers[path]: producer.ds_asset_id(path)}, "the one that is shown"
        number = U._numbers[path]
        assert prompts._mesh(g.w.things[g.b.menu.shown.numbers[0]].spawn.ds["instances"])[0] == number
        said = g.b.menu.confirm()
        assert key in g.up.values(), (said, g.b.menu.why, g.b.menu.shown)
        n = next(n for n, k in g.up.items() if k == key)
        assert not g.bag(), g.bag()
        g.play(seconds=15.0)
        assert set(mine()) == {number}, "it stands: it is still announced"
        g.placing.take(n)
        g.play(seconds=1.0)
        assert g.bag() == {(o if isinstance(o, str) else o[0]): c for o, c in item.costs}, "its materials"
        g.play(seconds=12.0)
        assert not mine() and U.number_of(path) == number, "it keeps its number"


def test_a_wall_prop_hangs_on_the_wall():
    with Room(ALTA_FURNISH="props") as g:
        x, y, z = g.home
        g.at("kit_piece_wall4m", 300, 200)
        feet = (x, y, z)
        for turns, yaw in ((0, 180.0), (1, 180.0 + BP.TURN)):
            spot = BP.thing_spot(g.b, "prop_generic_chain_a", (x + 250, y), feet, 0.0, turns, 0)
            assert abs(spot.at[0] - (x + 290)) < 1 and abs(spot.at[1] - y) < 1 and abs(spot.at[2] - z - 150) < 1 and spot.yaw == yaw, (spot.at, spot.yaw, feet)
        assert BP.thing_spot(g.b, "prop_generic_chain_a", (x - 900, y), feet, 0.0, 0, 0).at[0] < x - 899, "no wall there"
        assert BP.thing_spot(g.b, "prop_generic_crate_small_a", (x + 250, y), feet, 0.0, 0, 0).at[2] < z + 100


def test_a_prop_on_a_table():
    from ds.world.placing import Pose
    with Room(ALTA_FURNISH="props") as g:
        x, y, z = g.home
        g.at("furniture_piano", 300, 0)
        up = lambda key, dx, dz: g.placing.put_up(key, paid=True, pose=Pose((x + dx, y, z + dz), 0.0, False, 9e9))  # noqa: E731
        up("prop_metate", 300, 90)
        up("prop_pinecone", 330, 90)
        refused(lambda: up("prop_pinecone", 330, 90), "something of yours stands there")
        refused(lambda: up("furniture_piano", 330, 0), "something of yours stands there")
        assert len(mine()) == 2


def test_the_numbers_run_out():
    with Room(ALTA_FURNISH="props") as g:
        rows = list(T.rows().values())
        for r in rows[:len(U.NUMBERS)]:
            U.number_of(r["path"])
        assert len(mine()) == 50 and len(set(U._numbers.values())) == 50
        refused(lambda: U.number_of(rows[-1]["path"]), "until the server")
        g.play(seconds=12.0)
        assert not mine()


def test_the_icebox():
    with Room(ALTA_FURNISH="icebox", ALTA_STORAGE="1", ALTA_PROMPTS="1", ALTA_BUILD_FAR="1", ALTA_FAR_THINGS="1") as g:
        assert g.b.menu.can_show(U.ICEBOX) and "prop_banneton" not in B.data()["placed"]
        n = g.at(U.ICEBOX, 300, 0)
        g.play(seconds=1.5)
        assert len(mine()) == 1 and prompts.shown(g.w, n).kind == "storage"
        g.go(40000, 0)
        F._now.step()
        g.play(seconds=12.0)
        assert len(mine()) == 1, "it sleeps, and its number stays"
        g.go(300, 0)
        F._now.step()
        n = next(n for n, k in g.up.items() if k == U.ICEBOX)
        g.play(seconds=1.5)
        assert U.ICEBOX in storage.REMOTE and prompts.shown(g.w, n).kind == "storage"


def test_a_head_hangs():
    with Room(ALTA_FURNISH="heads", ALTA_HOME="trophies", ALTA_REST="1", ALTA_STORAGE="1") as g:
        n = g.at(H.HEADS, 300, 0, 90.0)
        home = H.now()
        g.go(300, 0)
        g.give(trophy_head_grizzly_bear=1, trophy_head_wolf=1)
        g.play(seconds=2.0)
        assert not U._now.heads
        slot = next(r for r in home.fitting(n) if r[1] == "trophy_head_grizzly_bear")
        home.hang(n, *slot[:2])
        g.play(seconds=1.5)
        number, key = U._now.heads[n]
        x, y, z = g.w.things[n].place
        assert key == "trophy_head_grizzly_bear" and [round(v) for v in g.w.things[number].place] == [round(x), round(y + 12), round(z)]
        assert list(mine().values()) == [producer.ds_asset_id(T.head(key)[0])] and number not in g.up
        home.unhang(n)
        g.play(seconds=1.5)
        assert number not in g.w.things and not U._now.heads
        home.trophies[home.spot(n)] = {"key": "trophy_head_white_stag"}
        g.play(seconds=1.5)
        assert g.w.things[U._now.heads[n][0]].spawn.scale == (1.25,) * 3
        home.trophies.clear()
        g.placing.take(n)
        g.play(seconds=13.0)
        assert not U._now.heads and not mine()
        assert not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    run(globals())
