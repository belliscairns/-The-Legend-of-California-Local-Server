"""The small helpers and stand-ins that many test files had their own copy of, in one place.

    from tests.support import run, with_env, env, shape, FakeBag, FakeTransport

  run(globals())             the loop under `if __name__ == "__main__":`; names on the command line choose tests
  with_env(do, ALTA_X="1")   do() with these switches, then every one of them as it was before
  env(ALTA_X="1")            the same as a `with`. It REMOVES what it set at the end (so its four copies did)
  shape(netid)               the recorded state of one of the game's scripts (11 copies)
  FakeBag(contents)          a backpack: slot -> (entity, key, count) (8 copies, each a little different)
  start_file()               the settings run_server.bat makes, from all its files (test_everything.switches() has only the first of them)
  FakeTransport()            in the place of the socket: keeps what the server sends (4 copies)

Importing this file imports nothing of the server: a helper imports what it needs when it is called, so a small
test stays small and no switch is read early. Most test files still hold their own copies (24 December 2026: three
use this file). Which helper is copied where: project-status/swarm-findings/swarm11-2026-12-24/5-tests-for.md.
The whole server with a stand-in game (Started, new_server, Clock, Game) is NOT here yet: it lives in
tests/test_trade_play.py, test_clicks.py and test_rejoin.py, and 45 + 20 + 34 files import it from there.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def run(namespace: dict, argv=None, *, sort: bool = True, end: str = "") -> int:
    """Call every test_... function of a test file and print "ok name" after each; how many ran.

    The order is that of the names (sort=False: as they stand in the file). A test that fails ends the run with its
    traceback, as the copies did. Words on the command line choose: a word that is the whole name of a test means
    that test, any other word means every test with the word in its name; a word that begins with "-" is not a name.
    A word that fits no test, or a file without any test, is an error (exit code 2): no file passes by doing nothing.
    `end` is printed after the last test ("all passed")."""
    words = [w for w in (sys.argv[1:] if argv is None else argv) if not w.startswith("-")]
    tests = [(name, test) for name, test in (sorted(namespace.items()) if sort else list(namespace.items()))
             if name.startswith("test_") and callable(test)]
    if not tests:
        raise SystemExit(f"{namespace.get('__file__', 'this file')}: no test_... function in it")
    if words:
        names = [name for name, _ in tests]
        wrong = [w for w in words if not any(w in name for name in names)]
        if wrong:
            sys.stderr.write(f"no test with {', '.join(wrong)} in its name. There are: {', '.join(names)}\n")
            raise SystemExit(2)
        chosen = set()
        for w in words:
            chosen |= {w} if w in names else {name for name in names if w in name}
        tests = [(name, test) for name, test in tests if name in chosen]
    for name, test in tests:
        test()
        print("ok", name)
    if end:
        print(end)
    return len(tests)


def start_file(**more) -> dict:
    """The settings the owner plays with: every file run_server.bat calls, in its order, without his places and his saved game. The start
    kit is the tests' own, as in test_everything.switches(). `more`: on top. The size of a message comes with importing tests.test_everything."""
    import re
    env = {}
    for name in ("base", "swarm13", "swarm14", "swarm15", "round2", "never_sent", "playtest"):
        with open(os.path.join(ROOT, "switches", name + "_switches.bat"), encoding="utf-8", errors="replace") as f:
            env.update(re.findall(r'(?m)^\s*set "(ALTA_\w+)=(.*)"\s*$', f.read()))
    for name in ("ALTA_SAVE", "ALTA_GAME_EXE", "ALTA_DATA"):
        env.pop(name, None)
    return {**env, "ALTA_START_KIT": "test", **more}


def with_env(do, **env):
    """do() with these environment values; afterwards each of them is what it was before, also after a fault."""
    before = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        return do()
    finally:
        for k, v in before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


class env:
    """`with env(ALTA_X="1"):` these environment values for the block. At the end they are REMOVED, not put back to
    what they were: so the copies in test_placing, test_stations, test_storage and test_upgrades did it, and their
    tests may count on it. For "as it was before" use with_env."""

    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        os.environ.update(self.values)

    def __exit__(self, *_):
        for k in self.values:
            os.environ.pop(k, None)


def shape(netid: int, mode=None) -> dict:
    """The state of one of the game's scripts as it was recorded (script_state.state_for), for the simulated side
    when no mode is given. Reads the game's dictionary (data/Alta.adic) the first time."""
    from ds.world import producer, script_state, sim
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[netid], producer.DS_SYNC_SIMULATED if mode is None else mode)


def moved_dates(entity, first: int, many: int) -> list:
    """The frame each of so many messages in a row gives as the date of the entity's place. The same date again is nothing new."""
    from ds.unreal.bitio import BitReader
    from ds.world import producer as P
    out = []
    for frame in range(first, first + many):
        entry = entity.bucket_payloads[P.MOVEMENT_BUCKET](frame)
        r = BitReader(entry.to_bytes(), entry.num_bits)
        assert r.read_bit()                              # it has data
        out.append(frame - P.read_packed_u32(r))
    return out


class FakeBag:
    """A backpack as equipment.py, durability.py and worn_look.py read it: slots is slot -> (entity, key, count).

    contents: keys ("hat_t1", count 1) or (key, count) pairs, one for each slot from 0 on. first: the entity number
    of slot 0 (the copies used 100, 61, 60 and 500). size: how many slots the backpack says it has."""

    def __init__(self, contents=(), first: int = 100, size: int = 12):
        self.slots = {}
        for n, item in enumerate(contents):
            key, count = (item, 1.0) if isinstance(item, str) else item
            self.slots[n] = (first + n, key, float(count))
        self.locked = set()
        self.kind = {"slot_count": size}

    def count(self, key) -> float:
        return sum(c for _, k, c in self.slots.values() if k == key)


class FakeTransport:
    """In the place of the UDP socket of the server: `sent` keeps what it would have sent, oldest first.
    pairs=True keeps (data, address) instead of the data alone (test_join_world and test_world_heartbeat did)."""

    def __init__(self, pairs: bool = False):
        self.sent, self.pairs = [], pairs

    def sendto(self, data, addr):
        self.sent.append((data, addr) if self.pairs else data)
