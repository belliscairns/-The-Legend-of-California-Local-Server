"""The switches of worker 6 of swarm 13's second round, all off: byte for byte the same messages as the copy it began from. In the whole server
with the owner's start file and swarm 13's lines. No game, no port. `python tests/test_round_two_off.py`

`--digest <folder of a server>`: one fixed visit with the code of that folder; prints a number for every byte it sent."""
import hashlib
import logging
import os
import random
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIGEST = len(sys.argv) > 2 and sys.argv[1] == "--digest"
TREE = Path(sys.argv[2]).resolve() if DIGEST else ROOT
sys.path.insert(0, str(TREE))
if DIGEST:                                               # dice with no number of their own get one: the same in every run
    class _Dice(random.Random):
        made = 0

        def __init__(self, x=None):
            if x is None:
                _Dice.made += 1
                x = _Dice.made
            super().__init__(x)
    random.Random = _Dice
BAT = {}
for name in ("switches/base_switches.bat", "switches/swarm13_switches.bat"):
    BAT.update(re.findall(r'^set "(ALTA_\w+)=(.*?)"', (TREE / name).read_text(encoding="utf-8"), re.M))

from ds import server as SV  # noqa: E402
from ds.world import producer  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

SV.DSProtocol.WORLD_MESSAGE_BITS_MAX = SV.bunch_mod.SPLIT_PIECE_BITS * SV.world_packets(BAT["ALTA_WORLD_PACKETS"])
MINE = ("ALTA_PING", "ALTA_SECOND_KEY", "ALTA_AFTER_FALL", "ALTA_LOGOUT_WAIT", "ALTA_AWAY", "ALTA_RANCH_TIP", "ALTA_UNLOCK_LIST", "ALTA_OWN_LAND")
ON = {k: v for k, v in {**BAT, "ALTA_SPAWNS": "", "ALTA_GIVE_COMMANDS": "1", "ALTA_WEATHER_SEED": "7"}.items()
      if k not in ("ALTA_SAVE", "ALTA_SAVE_WORLD", "ALTA_WORLD_START", *MINE)}
FIRE, HEAL, F, Z, INVENTORY, PING, FORWARD = 0, 16, 25, 26, 27, 71, 72


def visit(g):
    s = g.server
    g.play(seconds=4.0)
    for what in ("/give bandage_t2 5", "/give processing_station_campfire", "/give stone 40"):
        g.say(what, 1.5)
    g.play(PING, seconds=0.3), g.play(seconds=0.5)
    g.play(FORWARD, seconds=2.0)
    g.say("/place campfire", 2.0)
    g.play(Z, seconds=0.2), g.play(seconds=2.0)
    g.play(INVENTORY, seconds=0.2), g.play(seconds=1.0), g.play(INVENTORY, seconds=0.2)
    g.say("/logout", 1.0)                                # nothing is saved here, so that nobody leaves
    s.world.hurt(40.0, "a test", "test")
    g.play(HEAL, seconds=0.2), g.play(seconds=1.0)
    s.world.hurt(500.0, "a test", "test")
    g.play(seconds=5.0), g.play(F, seconds=8.0), g.play(seconds=5.0)


def digest(tree=None, **more):
    if tree is not None:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
        env.update(PYTHONPATH=str(tree), PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", **{"X" + k: v for k, v in more.items()})
        done = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--digest", str(tree)], cwd=str(tree), env=env,
                              capture_output=True, text=True, timeout=300)
        found = re.findall(r"^DIGEST (\w+) (\d+)$", done.stdout, re.M)
        assert found, (done.stdout[-600:], done.stderr[-1500:])
        return found[-1]
    random.seed(7)
    producer.ANNOUNCED.clear()
    with Started(**{**ON, **{k[1:]: v for k, v in os.environ.items() if k.startswith("XALTA_")}}) as g:
        visit(g)
        sent = g.server.transport.to(g.game.addr)
    h = hashlib.sha256()
    for data in sent:
        h.update(len(data).to_bytes(4, "little") + data)
    return h.hexdigest(), len(sent)


def test_off_is_the_same_bytes_as_before():
    before = ROOT.parents[1] / "t" / "alta-local-server"
    mine = digest(ROOT)
    assert int(mine[1]) > 500, mine
    assert digest(ROOT, **{name: "0" for name in MINE}) == mine, "off by its word is off"
    for name in ("ALTA_PING", "ALTA_OWN_LAND", "ALTA_LOGOUT_WAIT"):
        assert digest(ROOT, **{name: "1"}) != mine, f"the comparison does not see {name}"
    if (before / "ds" / "server.py").exists() and not (before / "ds" / "world" / "body_forms.py").exists():
        assert digest(before) == mine, "other bytes than the copy this one began from"
        print("     the same", mine[1], "messages, byte for byte, as", before.parent.name)


def test_all_of_them_on_together():
    producer.ANNOUNCED.clear()
    forms = {"ALTA_MUSIC": "1", "ALTA_MUSIC_MORE": "zone,ranch,coach", "ALTA_SCENERY_LIFE": "1"}
    with Started(**{**ON, **{name: "1" for name in MINE}, **forms}) as g:
        visit(g)
        bad = [x for x in g.faults.lines if any(w in x for w in ("failed", "left out", "could not", "Traceback", "taken by"))]
        assert not bad and not g.server.world_errors and not g.server.world.producer.failures, bad


if __name__ == "__main__":
    logging.getLogger().setLevel(logging.CRITICAL)
    logging.getLogger("ds").setLevel(logging.WARNING)
    if DIGEST:
        print("DIGEST", *digest())
        sys.exit(0)
    from tests.support import run
    run(globals())
