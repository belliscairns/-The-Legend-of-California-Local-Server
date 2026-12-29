"""run_server.bat, the start file: every file of settings it calls, all together, on a new character.
Every name is one the server reads, no part is left out, no fault, and the same after a leave and a second join."""
import logging
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tests.test_persistence import Clock, One  # noqa: E402
from tests.test_gameplay import fresh  # noqa: E402
from ds import switches  # noqa: E402

FILES = tuple("switches/" + name for name in ("base_switches.bat", "swarm13_switches.bat", "swarm14_switches.bat", "swarm15_switches.bat",
                                              "round2_switches.bat", "never_sent_switches.bat", "playtest_switches.bat", "swarm17_switches.bat",
                                              "swarm18_switches.bat"))      # in this order
INTERACT, KEYS = 25, (18, 23, 26)
LEAVE_OUT = ("ALTA_SAVE", "ALTA_GAME_EXE", "ALTA_DATA")


def lines(name):
    with open(os.path.join(ROOT, name), encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def sets(name):
    found = (re.match(r'\s*set "(ALTA_\w+)=(.*)"\s*$', line) for line in lines(name))
    return {m[1]: m[2] for m in found if m}


class Said(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.lines = []

    def emit(self, record):
        self.lines.append(f"{record.name}: {record.getMessage()}")


def test_the_files_name_only_what_the_server_reads():
    known = {row[0] for row in switches.SWITCHES}
    for name in FILES[1:]:
        every = {m for line in lines(name) for m in re.findall(r'set "(ALTA_\w+)=', line)}       # the REM lines too
        assert every and not every - known, (name, every - known)
    calls = lambda name: re.findall(r'(?m)^call "%~dp0(.+?)"', "\n".join(lines(name)))   # noqa: E731
    called = []
    for name in calls("run_server.bat"):
        called += [name.replace("\\", "/"), *("switches/" + inner for inner in calls(name))]
    assert tuple(called) == FILES, called
    assert not calls(FILES[0]) and calls("old tests/run_everything.bat") == ["..\\switches\\base_switches.bat", "run_local_server.bat"], "the older set"
    folder = os.path.join(ROOT, "switches")
    assert sorted(os.listdir(folder)) == sorted(os.path.basename(name) for name in FILES), "no file of settings is forgotten"
    print("the names, and who calls whom: OK")


def test_the_hidden_run_has_the_same_files():
    from tools import hidden_run
    assert hidden_run.OWNER == FILES, "tools/hidden_run.py --owner is what run_server.bat starts"
    now = {}
    for name in FILES:
        now.update(sets(name))
    got = dict(one.split("=", 1) for one in hidden_run.as_played(*hidden_run.OWNER))
    assert "ALTA_SAVE" not in got and {k: v for k, v in now.items() if k in got} == got and len(got) > 400, len(got)
    print("hidden_run --owner has the switches of run_server.bat: OK")


def test_all_of_it_together():
    env = {}
    for name in FILES:
        env.update(sets(name))
    for name in LEAVE_OUT:
        env.pop(name, None)
    said = Said()
    logging.getLogger().addHandler(said)
    logging.getLogger("ds").setLevel(logging.WARNING)    # test_persistence.py silences the root: then no warning came here
    try:
        fresh()
        with Clock() as clock:
            v = One(f"newstart{os.getpid()}/player", clock, **env).join(None, 1.0)
            s = v.s
            for key in (INTERACT, *KEYS):
                v.play(None, 0.4, key), v.play(seconds=0.4)
            for command in ("/view", "/view", "/event", "/horse list", "/gear", "/ammo what", "/buyback", "/explored"):
                print(command, "->", str(s._command(command))[:140])
            v.play(seconds=6.0)
            faults = list(s.errors) if hasattr(s, "errors") and isinstance(s.errors, (list, tuple)) else s.errors
            v.leave()
            v.join(None, 2.0)
            print("faults", faults, s.errors, "sent", len(s.transport.sent))
    finally:
        logging.getLogger().removeHandler(said)
        logging.getLogger("ds").setLevel(logging.NOTSET)
    print("\n".join(dict.fromkeys(line[:220] for line in said.lines)))
    bad = [line for line in said.lines if "left out" in line or "Error" in line]
    assert not bad and not s.errors, (bad, s.errors)
    print("the three swarms' files with the start file: OK")


def test_things_wear_out_and_are_told():
    """The owner's choice of 25 December: with the new start file a thing wears, a red line says so, and it is as worn after a new join."""
    from ds.world import red_message
    env = {}
    for name in FILES:
        env.update(sets(name))
    assert env["ALTA_DURABILITY"] == env["ALTA_JOBS_NIGHT"] == "1" and not {"ALTA_DURABILITY", "ALTA_JOBS_NIGHT"} & set(sets(FILES[0]))
    for name in LEAVE_OUT:
        env.pop(name, None)
    told, say = [], red_message.say
    red_message.say = lambda text, *more, **named: told.append(text) or say(text, *more, **named)
    try:
        fresh()
        with Clock() as clock:
            v = One(f"newwear{os.getpid()}/player", clock, **env).join(None, 1.0)
            s = v.s
            s.giver.give("axe_t2", 1), v.play(seconds=2.0)
            row = lambda: next(r for r in s.world.bag.slots.values() if r[1] == "axe_t2")   # noqa: E731
            wear, number = s.gameplay.durability, row()[0]
            most = wear.most_of(number, "axe_t2")
            assert wear.left(number) in (None, most) and s.gameplay._wear("axe_t2", "axe", most - 2)
            assert wear.left(number) == 2 and any("almost worn out" in t for t in told), told
            v.leave()
            v.join(None, 2.0)
            wear = s.gameplay.durability
            assert wear.left(row()[0]) == 2, "as worn as before the leave"
            assert s.gameplay._wear("axe_t2", "axe", 2) and not s.gameplay._wear("axe_t2", "axe"), "a broken axe is not used"
            assert any("is broken: repair it" in t for t in told), told
            wear.repair(row()[0], purse=type("Purse", (), {"amounts": {771: 9000.0}})(), use_cash=True)
            assert wear.left(row()[0]) == most and s.gameplay._wear("axe_t2", "axe") and not s.errors
    finally:
        red_message.say = say
    print("things wear, a red line tells it, the wear is kept, a repair mends it: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
