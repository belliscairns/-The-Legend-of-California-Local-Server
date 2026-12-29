"""tests/support.py: the helpers that many test files had a copy of do what the copies did.

No game, no port, no server. Standalone: `python tests/test_support.py [part of a name]`."""
import ast
import contextlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tests import support as S  # noqa: E402


def ran(namespace, words, **more):
    """(what run() gave back or the exit code it ended with, what it printed, what it wrote as a fault)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            got = S.run(namespace, words, **more)
        except SystemExit as ex:
            got = ("exit", ex.code)
    return got, out.getvalue().splitlines(), err.getvalue()


def a_file():
    called = []
    names = ("test_b_second", "test_a_first", "test_c", "test_c_more")
    space = {name: (lambda name=name: called.append(name)) for name in names}
    space.update(helper=lambda: called.append("helper"), test_not_a_function=3, __file__="tests/test_made_up.py")
    return space, called


def test_run_is_the_loop_of_the_copies():
    space, called = a_file()
    assert ran(space, []) == (4, ["ok test_a_first", "ok test_b_second", "ok test_c", "ok test_c_more"], "")
    assert called == ["test_a_first", "test_b_second", "test_c", "test_c_more"]                # by name, never the helper or the 3
    space, called = a_file()
    assert ran(space, [], sort=False, end="all passed")[1] == ["ok test_b_second", "ok test_a_first", "ok test_c", "ok test_c_more", "all passed"]
    assert called[0] == "test_b_second"                                                        # sort=False: as they stand in the file
    was = sys.argv
    try:                                                                                       # no list given: the command line
        sys.argv = ["tests/test_made_up.py", "test_a_first"]
        assert ran(a_file()[0], None)[:2] == (1, ["ok test_a_first"])
    finally:
        sys.argv = was


def test_run_with_names():
    assert ran(a_file()[0], ["test_c"])[:2] == (1, ["ok test_c"])                              # a whole name: that test alone
    assert ran(a_file()[0], ["_c"])[:2] == (2, ["ok test_c", "ok test_c_more"])                # a part: all that have it
    assert ran(a_file()[0], ["test_c_more", "first"])[1] == ["ok test_a_first", "ok test_c_more"]     # still in their order, each once
    assert ran(a_file()[0], ["first", "test_a_first", "a_first"])[0] == 1
    assert ran(a_file()[0], ["--verbose", "test_c"])[:2] == (1, ["ok test_c"])                 # a word with "-" is not a name
    assert ran(a_file()[0], ["--verbose"])[0] == 4


def test_run_never_passes_by_doing_nothing():
    space, called = a_file()
    got, printed, fault = ran(space, ["test_a_first", "test_zzz"])
    assert got == ("exit", 2) and printed == [] and called == [], (got, printed, called)       # one wrong word: nothing runs
    assert "test_zzz" in fault and "test_a_first" in fault and "test_c_more" in fault          # and it says what there is
    got, printed, fault = ran({"helper": len, "__file__": "tests/test_empty.py"}, [])
    assert got[0] == "exit" and "tests/test_empty.py: no test_" in str(got[1]) and got[1] != 0


def test_run_stops_at_a_test_that_fails():
    called = []

    def test_b_fails():
        raise AssertionError("this one")
    space = {"test_a": lambda: called.append("a"), "test_b_fails": test_b_fails, "test_c": lambda: called.append("c")}
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            S.run(space, [])
    except AssertionError as ex:
        assert str(ex) == "this one"
    else:
        raise AssertionError("the fault was swallowed")
    assert called == ["a"] and out.getvalue().splitlines() == ["ok test_a"]


def test_with_env_puts_back_what_was_there():
    os.environ["ALTA_SUPPORT_A"] = "before"
    os.environ.pop("ALTA_SUPPORT_B", None)
    try:
        seen = S.with_env(lambda: (os.environ["ALTA_SUPPORT_A"], os.environ["ALTA_SUPPORT_B"]), ALTA_SUPPORT_A="now", ALTA_SUPPORT_B="1")
        assert seen == ("now", "1")
        assert os.environ["ALTA_SUPPORT_A"] == "before" and "ALTA_SUPPORT_B" not in os.environ
        try:
            S.with_env(lambda: 1 / 0, ALTA_SUPPORT_A="now", ALTA_SUPPORT_B="1")
        except ZeroDivisionError:
            pass
        assert os.environ["ALTA_SUPPORT_A"] == "before" and "ALTA_SUPPORT_B" not in os.environ      # also after a fault
        assert S.with_env(lambda: 7) == 7
    finally:
        os.environ.pop("ALTA_SUPPORT_A", None)


def test_env_removes_what_it_set():
    os.environ["ALTA_SUPPORT_A"] = "before"
    try:
        with S.env(ALTA_SUPPORT_A="now", ALTA_SUPPORT_B="1") as nothing:
            assert nothing is None and os.environ["ALTA_SUPPORT_A"] == "now" and os.environ["ALTA_SUPPORT_B"] == "1"
        assert "ALTA_SUPPORT_A" not in os.environ and "ALTA_SUPPORT_B" not in os.environ       # removed, NOT "before": so the four copies
        try:
            with S.env(ALTA_SUPPORT_B="1"):
                raise KeyError("inside")
        except KeyError:
            pass
        assert "ALTA_SUPPORT_B" not in os.environ
    finally:
        os.environ.pop("ALTA_SUPPORT_A", None)


def test_shape_is_the_recorded_state():
    from ds.world import producer, script_state, sim
    got = S.shape(976)
    assert sim.ADIC_RECORDS, "the game's dictionary is read by the first call"
    assert got == script_state.state_for(sim.ADIC_RECORDS[976], producer.DS_SYNC_SIMULATED) and got
    assert S.shape(976, producer.DS_SYNC_SIMULATED) == got
    other = [m for m in (0, 1, 2, 3) if m != producer.DS_SYNC_SIMULATED][0]
    assert S.shape(976, other) == script_state.state_for(sim.ADIC_RECORDS[976], other)         # a mode that is given is passed on, 0 too
    assert S.shape(450) == script_state.state_for(sim.ADIC_RECORDS[450], producer.DS_SYNC_SIMULATED)


def test_the_fake_bag_is_each_of_its_copies():
    bag = S.FakeBag(["hat_t1", "coat_t2"])                                                     # test_worn_look: keys, 12 slots
    assert bag.slots == {0: (100, "hat_t1", 1.0), 1: (101, "coat_t2", 1.0)} and bag.locked == set() and bag.kind == {"slot_count": 12}
    assert all(type(c) is float for _e, _k, c in bag.slots.values())
    bag = S.FakeBag([("arrow", 40), ("bow", 1)], size=10)                                      # test_durability: pairs, 10 slots, count()
    assert bag.slots == {0: (100, "arrow", 40.0), 1: (101, "bow", 1.0)} and bag.kind == {"slot_count": 10}
    assert bag.count("arrow") == 40.0 and bag.count("nothing") == 0
    assert S.FakeBag([("arrow", 2), ("arrow", 3)], first=500, size=30).count("arrow") == 5.0   # test_gameplay_loop: from 500 on
    assert S.FakeBag([("scope", 1)], first=61).slots == {0: (61, "scope", 1.0)}                # test_weapon_mods: from 61 on
    assert S.FakeBag(("a", "b"), first=60).slots[1] == (61, "b", 1.0)                          # test_gathering: Bag(*keys)
    assert S.FakeBag({"stone": 5, "wood": 2}.items()).slots == {0: (100, "stone", 5.0), 1: (101, "wood", 2.0)}     # test_shop_pages: Bag(**items)
    assert S.FakeBag().slots == {} and S.FakeBag().locked is not S.FakeBag().locked


def test_the_fake_transport_keeps_what_was_sent():
    plain, pairs = S.FakeTransport(), S.FakeTransport(pairs=True)
    for t in (plain, pairs):
        t.sendto(b"one", ("127.0.0.1", 50000))
        t.sendto(b"two", ("127.0.0.1", 50001))
    assert plain.sent == [b"one", b"two"]                                                      # test_handshake_capture, test_server_audit
    assert pairs.sent == [(b"one", ("127.0.0.1", 50000)), (b"two", ("127.0.0.1", 50001))]      # test_join_world, test_world_heartbeat


def test_importing_it_imports_nothing_of_the_server():
    with open(S.__file__, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    at_the_top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert sorted(a.name for n in at_the_top for a in n.names) == ["os", "sys"], ast.dump(tree.body[1])
    inside = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert inside == ["ds.world"], inside                                                      # shape() alone, when it is called


def test_the_three_files_that_use_it_have_no_copy_left():
    for name, taken in (("test_purse.py", {"run", "with_env"}), ("test_worn_look.py", {"FakeBag", "run"}), ("test_discovery.py", {"shape"})):
        with open(os.path.join(ROOT, "tests", name), encoding="utf-8-sig") as f:
            tree = ast.parse(f.read())
        own = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        got = {a.name for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "tests.support" for a in n.names}
        assert got == taken and not own & taken, (name, got, own & taken)


if __name__ == "__main__":
    S.run(globals())
