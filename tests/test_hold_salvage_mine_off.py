"""ALTA_HOLD_COUNTS, ALTA_HOLD_BAR, ALTA_SALVAGE_WINDOW and ALTA_MINE_STOCKPILE not set: every datagram is the one the server of before sends.
Standalone: `python tests/test_hold_salvage_mine_off.py`. `--bytes ROOT` is what it starts, once for each of the two servers: the settings of
run_everything.bat without those four, a chest, a death box, a salvage station and a mine, F at each. Without the server of before beside this
one (../../base, only while swarm 14 worked) the same server runs twice."""
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BYTES = sys.argv[1:2] == ["--bytes"]
OWN = ("ALTA_HOLD_COUNTS", "ALTA_HOLD_BAR", "ALTA_SALVAGE_WINDOW", "ALTA_MINE_STOCKPILE")
BASE = os.path.normpath(os.path.join(HERE, "..", "..", "base"))


def _walk() -> None:
    sys.path.insert(0, sys.argv[2])
    from tests.test_coffin import _fixed_dice
    _fixed_dice()
    from ds.world import building, prompts
    from tests.test_everything import switches
    from tests.test_lost_gear import die, go_to, tap, wake
    from tests.test_mine import QUIET, build, face
    from tests.test_trade_play import F, Started
    settings = {**{k: v for k, v in switches().items() if k not in OWN}, **QUIET, "ALTA_LOOT": "drops", "ALTA_PROMPTS": "1", "ALTA_SALVAGE": "1"}
    building._data, seen = None, [0]

    def told(g, word):
        sent, check = g.server.transport.sent, hashlib.sha256()
        for data, _addr in sent[seen[0]:]:
            check.update(len(data).to_bytes(4, "little") + data)
        print(f"BYTES {word}: {len(sent) - seen[0]} datagrams, {sum(len(d) for d, _ in sent[seen[0]:])} bytes, {check.hexdigest()[:24]}")
        seen[0] = len(sent)
    with Started(**settings) as g:
        s = g.server
        g.play(seconds=2.0)
        told(g, "the join")
        die(g), g.play(seconds=2.0), wake(g)
        (box,) = s.lost_gear.things
        go_to(g, box)
        aim = prompts.aim(s)
        real, aim.target = aim.target, lambda pitch, yaw: box if box in s.world.things else None      # the stand-in game always looks level
        g.play(F, seconds=1.0), g.play(seconds=1.0)
        assert s.panels.open or box not in s.world.things, g.faults.lines        # no room for the window: all of it at once
        told(g, "F held at the box of a death")
        s.panels._show(None)
        aim.target = real
        g.say("/give salvage_station 1", 1.5)
        s.trade.placing.put_up("salvage_station")
        number = next(n for n, k in s.trade.placing.up.items() if k == "salvage_station")
        face(g, number, 150.0)
        tap(g), g.play(seconds=1.0)
        assert s.panels.open == "shop", (s.panels.open, g.faults.lines)
        told(g, "F at the salvage station")
        s.panels._show(None)
        s.trade.placing.take(number)
        number = build(g)
        face(g, number)
        tap(g), g.play(seconds=1.0)
        assert s.panels.open == "shop", (s.panels.open, g.faults.lines)
        print("SAVED", s.trade.mine.dump())
        told(g, "F at the mine")
        print(f"BYTES state: {len(g.faults.lines)} {bool(s.world_errors)} {bool(s.errors)}")


def test_off_the_bytes_are_those_of_before():
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}, "PYTHONHASHSEED": "0", "PYTHONIOENCODING": "utf-8",
           "PYTHONDONTWRITEBYTECODE": "1", "ALTA_WORLD_PACKETS": os.environ.get("ALTA_WORLD_PACKETS", "24")}
    before = os.path.isfile(os.path.join(BASE, "ds", "world", "mine.py")) and not os.path.exists(os.path.join(BASE, "ds", "world", "hold_bar.py"))
    said = []
    for root in (HERE, BASE if before else HERE):        # one after the other
        run = subprocess.run([sys.executable, os.path.abspath(__file__), "--bytes", root], cwd=root, env={**env, "PYTHONPATH": root},
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        text = run.stdout.decode("utf-8", "replace")
        assert run.returncode == 0, text[-1500:]
        said.append([line.strip() for line in text.splitlines() if line.startswith(("BYTES ", "SAVED "))])
    print("\n".join(said[0]))
    assert len(said[0]) == 6 and said[0] == said[1], [(a, b) for a, b in zip(*said) if a != b]
    print("off, the same bytes as " + ("the server of before" if before else "a second run (no server of before beside it)") + ": OK")


if __name__ == "__main__":
    _walk() if BYTES else test_off_the_bytes_are_those_of_before()
