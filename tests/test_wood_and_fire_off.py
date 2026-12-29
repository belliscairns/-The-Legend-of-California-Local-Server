"""The switches of swarm 13's worker 13 off: a tree that is felled, a campfire and a lamp put up, a log on a sled give the game the
same bytes as the server this work started from. Each in a program of its own. `python tests/test_wood_and_fire_off.py [name]`"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.support import run  # noqa: E402

OURS = ("ALTA_FIRES", "ALTA_FIRE_LIGHT", "ALTA_PLACED_SOUNDS", "ALTA_CHIPS", "ALTA_TREE_KIND", "ALTA_LOG_CARRY", "ALTA_NAMED_WOOD",
        "ALTA_TOOL_TRY", "ALTA_FLAGS")
SESSION = '''
import hashlib, random, sys
sys.path.insert(0, ".")
random.seed(7)
_R, _n = random.Random, [0]
class Seeded(_R):                                        # as in test_doors.py: dice nobody seeded are the same in every run
    def __init__(self, x=None):
        if x is None:
            _n[0] += 1
            x = _n[0]
        super().__init__(x)
random.Random = random.SystemRandom = Seeded
import tests.test_tree_falls as F
from ds.world import timber as T
big, _thin = F.made_up()
with F.started(ALTA_SPAWNS="0", ALTA_OUTPOSTS="1", **{more!r}) as g:
    random.seed(7)
    s, w, t = g.server, g.server.world, g.server.timber
    F.fell(g, big)
    g.play(seconds=2.5)
    x, y, z = w.player.position
    placing = s.trade.placing
    placing.land = None
    for i, key in enumerate((T.SLED, "processing_station_campfire", "decoration_lighting_lantern_a")):
        placing.spot = lambda *a, i=i, **k: (x + 300.0, y + 300.0 * i, z)
        placing.put_up(key)
    piece = T.Piece((x + 100.0, y, z), 0.0, ["log", 60.0, [["LootTable_ResourceNode_Wood_LogChunk", 1, {}]]])
    t.logs.append(piece)
    t.render(piece)
    t.carry(piece)
    g.play(seconds=1.0)
    t.put(next(n for n, k in placing.up.items() if k == T.SLED))
    g.play(seconds=1.0)
    sent = [b["payload"] for b in g.game.bunches() if b["channel"] == 3]
    print("SENT", len(sent), hashlib.sha256(b"".join(sent)).hexdigest())
'''


def session(root, **more):
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_") or k == "ALTA_WORLD_PACKETS"},
           "PYTHONHASHSEED": "0", "PYTHONPATH": str(root), "PYTHONDONTWRITEBYTECODE": "1"}
    out = subprocess.run([sys.executable, "-B", "-c", SESSION.replace("{more!r}", repr(more))], capture_output=True, text=True, cwd=str(root), env=env)
    line = next((x for x in out.stdout.splitlines() if x.startswith("SENT")), None)
    assert line is not None, out.stderr[-1500:]
    return line.split()[1:]


def base_folder():
    """What this work started from: beside the worker's folder. None once the work is merged."""
    for parent in Path(__file__).resolve().parents:
        found = parent / "base" / "alta-local-server"
        if (found / "ds" / "server.py").is_file() and not (found / "ds" / "world" / "fires.py").exists():
            return found
    return None


def test_off_the_same_bytes_as_before():
    off = session(ROOT)
    assert int(off[0]) > 100
    assert session(ROOT, **{k: "0" for k in OURS}) == off
    base = base_folder()
    if base is None:
        print("     (the base is not there: compared with the switches written out as off only)")
    else:
        assert session(base) == off
        print(f"     {off[0]} messages, the same bytes as from the base")
    assert session(ROOT, ALTA_FIRE_LIGHT="light") != off, "the walk does meet what the switches change"


if __name__ == "__main__":
    run(globals())
