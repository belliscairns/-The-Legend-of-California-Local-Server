"""The ready-made hidden runs (tools/run_plans.py): what they name has to exist. No game and no server is started.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_run_plans.py"""
import os
import re
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds import normal_start, switches  # noqa: E402
from ds.world import give, inventory, item_catalog, people, spawns, view_test, weapons  # noqa: E402
from ds.world import commands as K, loot as L  # noqa: E402
from tools import hidden_run as H, run_plans as R  # noqa: E402

LIST = Path(H.ROOT).parent / "project-status" / "01-status-and-next-steps" / "HIDDEN_RUNS_2026-12-25.md"


def wrong(plan) -> list:
    """What in this plan does not exist."""
    out, env = [], dict(p.split("=", 1) for p in plan.settings())
    out += [n for n in env if switches.described(n) is None]
    known = {*K.Commands.names(), *view_test.WORDS}
    for one in plan.steps:
        kind, _, rest = one.partition(" ")
        if kind == "repeat":
            one = rest.partition(" ")[2]
            kind, _, rest = one.partition(" ")
        if kind in ("press", "hold"):
            try:
                H.button(rest.split()[0])
            except StopIteration:
                out.append(one)
        elif kind == "until":
            float(rest.split()[0])
        elif not one.startswith("/"):
            if kind not in H.STEPS:
                out.append(one)
        elif kind[1:] not in known:
            out.append(one)
        elif kind == "/give":
            name = give.read_order(rest)[0]
            if name not in inventory.ITEMS and not (name == "building_tent" and "ALTA_BUILDING_ITEMS" in env):
                out.append(one)
        elif kind == "/equip":
            if not any(weapons.weapon_of(k) for k in (rest, item_catalog.find(rest, inventory.ITEMS)) if k in inventory.ITEMS):
                out.append(one)
        elif kind == "/testkit" and rest and rest not in normal_start.TEST_KITS:
            out.append(one)
        elif kind == "/spawn":
            name = rest.partition("@")[0]
            if "@" in rest and name in K.BOXES or not (name in K.BOXES or people.find(K.SHORT.get(name, name), spawns.RECIPES) in spawns.RECIPES):
                out.append(one)
    return out


def test_every_plan_names_what_is_there():
    with patch.dict(os.environ, {"ALTA_WEAPON_MORE": "1", "ALTA_WEAPON_STAND_IN": "1"}):
        bad = {p.nr: w for p in R.PLANS.values() if (w := wrong(p))}
    assert not bad, bad
    assert set(K.BOXES.values()) <= set(L.boxes()), set(K.BOXES.values()) - set(L.boxes())
    assert all(p.settings()[0].startswith("ALTA_SAVE=") and "saved_game" not in p.settings()[0] for p in R.PLANS.values())
    print(f"{len(R.PLANS)} plans, every setting, command, button and item is there, none with the owner's save: OK")


def test_every_row_of_the_list_is_there():
    rows = set(re.findall(r"^\| ([A-FW]\d+) \|", LIST.read_text(encoding="utf-8"), re.M))
    have = {re.match(r"[A-FW]\d+", nr)[0] for nr in R.PLANS if nr not in ("T7", "N1", "R1", "F30")}      # those are not rows of the list
    assert rows - have - set(R.WHY_NOT) <= {"F1"}, rows - have - set(R.WHY_NOT)
    assert not have - rows and not have & set(R.WHY_NOT), (have - rows, have & set(R.WHY_NOT))
    print(f"{len(rows)} rows of the list, {len(have)} have a plan, the others say why not: OK")


def test_sessions():
    base = dict(x.split("=", 1) for x in H.as_played(*H.NEW))
    for name, s in R.SESSIONS.items():
        sets, steps, longest = R.session(name, base)
        assert [x[5:] for x in steps if x.startswith("test ")] == [*s.plans, "end"] and sets[0].startswith("ALTA_SAVE=") and longest > 600
        assert "saved_game" not in sets[0] and len({x.split("=")[0] for x in sets}) == len(sets)
    numbers = next(x for x in R.session("S1", base)[0] if x.startswith("ALTA_GAME_NUMBERS="))
    assert set(base["ALTA_GAME_NUMBERS"].split(",")) | {"wounded_edge", "close_pause"} <= set(numbers.split("=")[1].split(","))
    some = R.session("S1", base, "D41", ("D42",))[1]
    assert [x for x in some if x.startswith("test ")] == ["test D41", "test W21", "test W22", "test end"]
    with tempfile.TemporaryDirectory() as folder, patch.object(H, "ask", lambda c: "Open: map, inventory" if c == "/window" else "fine"), patch("builtins.print"):
        run = Path(folder)
        (run / "events.txt").write_text("old line\n")
        tests = H.Tests(run)
        tests.begin("A1")
        assert H.step("expect old line", run).startswith(H.BAD), "only what this test wrote counts"
        (run / "events.txt").write_text("old line\nnew line\n")
        assert H.step("expect new line", run).startswith(H.GOOD)
        tests.note("expect x", H.BAD, True, False)
        tests.begin("end")
        assert tests.rows[0]["bad"] and not H.FROM and "A1 ends: NOT GOOD" in (run / "tests.txt").read_text()
        H.tidy()
    print("sessions: every plan once, the words of all of them, and each test looks at its own lines: OK")


def test_checks():
    with tempfile.TemporaryDirectory() as folder, patch.object(H.time, "sleep", lambda s: None):
        run = Path(folder)
        (run / "events.txt").write_text("ds.x: [WEAPON] shot 1\n")
        (run / "client1.log").write_text("LogX: something\n")
        assert H.step("expect [weapon] SHOT", run).startswith(H.GOOD) and H.step("expect something", run).startswith(H.GOOD)
        assert H.step("never Traceback", run).startswith(H.GOOD) and H.step("never shot 1", run).startswith(H.BAD)
        assert H.step("until 0.05 shot", run).startswith(H.BAD), "a line from before does not count"
        asked = []
        with patch.object(H, "ask", lambda c: asked.append(c) or "fine"):
            assert H.step("repeat 3 /fire", run).startswith("3 times") and asked == ["/fire"] * 3
    print("until, expect, never and repeat: OK")


def test_nothing_starts_for_a_look():
    said = []
    with patch.object(H, "take_slot", lambda *a, **k: 1 / 0), patch("builtins.print", lambda *a, **k: said.append(" ".join(map(str, a)))):
        assert H.main(["--plans"]) == 0 and H.main(["--plan", "c2", "--show"]) == 0 and H.main(["--plan", "Z9"]) == 1
    assert "ALTA_HEALTH_HIT=50@14" in said[1] and "\n  wait 40\n" in said[1], said[1]
    new = dict(x.split("=", 1) for x in H.as_played(*H.NEW))
    assert new["ALTA_GLIDER"] == "1" and new["ALTA_PING"] == "1" and new["ALTA_BOX_WEAR"] == "1" and new["ALTA_EVENTS"] == "1"
    print("--plans and --show only talk; --new has the four switch files: OK")


def test_several_plans_in_one_run():
    for name in R.TOGETHER:
        plan = R.find(name)
        assert [n for n in name.split("+") if n not in R.PLANS] == [] and all(s in plan.steps for n in name.split("+") for s in R.PLANS[n].steps)
    both = R.find("D2+D3").settings()
    assert "ALTA_GAME_NUMBERS=aim_time,first_reload" in both and R.find("C2").nr == "C2" and R.find("C2+NO") is None
    for name in ("E4+D13+E13+D16", "D27+D2"):                             # two values for one setting, a second join
        try:
            assert not R.find(name), name
        except ValueError:
            pass
    print("several plans in one run, and those that do not go together are told: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
    print("all plan tests passed")
