"""The steady clock and the stopwatch (ds/rhythm.py). Run: PYTHONPATH=. python tests/test_rhythm.py"""
import ast
import asyncio
import os
import sys
import time
from pathlib import Path

from ds import play, rhythm

DS = Path(rhythm.__file__).parent


def _kept(tree) -> list[int]:
    """Lines where the clock itself (not its answer) is taken while the module is read: from time import monotonic, a name of the module
    or of a class, a default value. Inside a function it is taken when that runs, and the server is made after the change."""
    found = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "time"
             and any(a.name in ("monotonic", "*") for a in n.names)]

    def look(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            for n in (*node.args.defaults, *(d for d in node.args.kw_defaults if d), *getattr(node, "decorator_list", ())):
                look(n)
            return
        if isinstance(node, ast.Attribute) and node.attr == "monotonic":
            found.append(node.lineno)
        for n in ast.iter_child_nodes(node):
            look(n)
    look(tree)
    return found


def test_nothing_keeps_the_old_clock():
    """time.monotonic is changed after the import: a name of its own for it, or a time taken then, would be of another clock."""
    for bad in ("from time import monotonic", "import time\nX = time.monotonic", "import time\ndef f(c=time.monotonic): pass",
                "import time\nclass A:\n    began = time.monotonic()"):
        assert _kept(ast.parse(bad)), bad
    assert not _kept(ast.parse("import time\ndef f(c=None):\n    c = c or time.monotonic"))
    found = [f"{f.name}:{n}" for root in (DS, DS.parent / "gateway") for f in root.rglob("*.py") if f.name != "rhythm.py"
             for n in _kept(ast.parse(f.read_text(encoding="utf-8-sig")))]
    assert not found, found


def test_the_clock_is_steady_only_while_the_server_runs():
    before = time.monotonic

    async def job():
        loop = asyncio.get_running_loop()
        a, now = loop.time(), time.perf_counter()
        return time.monotonic is time.perf_counter, abs(a - now) < 0.01, loop._clock_resolution, rhythm.described()
    os.environ.pop("ALTA_STEADY_CLOCK", None)
    steady, same, step, words = rhythm.run(job())
    if sys.platform == "win32":
        assert steady and same and step < 1e-4 and "steady" in words and "Selector" in words, (steady, same, step, words)
    assert time.monotonic is before
    os.environ["ALTA_STEADY_CLOCK"] = "0"
    try:
        assert not rhythm.run(job())[0] and time.monotonic is before
    finally:
        del os.environ["ALTA_STEADY_CLOCK"]


def test_the_clock_comes_back_after_an_error():
    before = time.monotonic

    async def job():
        raise ValueError("x")
    try:
        rhythm.run(job())
        raise AssertionError("the error was lost")
    except ValueError:
        pass
    assert time.monotonic is before


def test_messages_come_evenly():
    """The real loop of ds/play.py with 4 ms of work. As it was: a gap in four over 40 ms (MEASURED). One try in three has to be even:
    another program may take the processor for a moment."""
    if sys.platform != "win32":
        return

    class Server:
        WORLD_MESSAGES_HZ = 30.0

        def __init__(self):
            self.at = []

        def world_tick(self):
            self.at.append(time.perf_counter())
            while time.perf_counter() - self.at[-1] < 0.004:
                pass

    async def main(server):
        task = asyncio.create_task(play.world_messages(server))
        await asyncio.sleep(3.0)
        task.cancel()
    shares = []
    for _ in range(3):
        server = Server()
        rhythm.run(main(server))
        gaps = [(b - a) * 1000 for a, b in zip(server.at, server.at[1:])]
        shares.append(sum(g > 40 for g in gaps) / len(gaps))
        if shares[-1] < 0.12:
            return
    raise AssertionError(shares)


def test_a_slow_step_is_told_with_its_part():
    said = []
    watch = rhythm.Stopwatch(said.append)
    watch.step(lambda: None)
    assert not said

    def heavy():
        with watch.part("packets from the game"):        # a part within a part counts once
            with watch.part("the rules of the world"):
                time.sleep(0.04)
    watch.step(heavy)
    assert len(said) == 1 and "[SLOW]" in said[0] and "the rules of the world" in said[0] and "packets" not in said[0], said
    watch.step(heavy)                                    # within the same second: counted, not told
    assert len(said) == 1 and watch.slow == 2
    assert "Rhythm: 2 steps" in watch.end()


def test_once_a_minute_it_says_how_even_it_was():
    said, before = [], rhythm.MINUTE
    rhythm.MINUTE = 0.05
    try:
        watch = rhythm.Stopwatch(said.append)
        for _ in range(9):
            watch.step(lambda: None)
            time.sleep(0.01)
    finally:
        rhythm.MINUTE = before
    assert len([x for x in said if x.startswith("[RHYTHM]")]) == 1 and len(watch._minute) < 5, said


def test_a_line_that_cannot_be_written():
    def full(line):
        raise OSError(28, "No space left on device")
    watch = rhythm.Stopwatch(full)
    for _ in range(3):
        watch.step(lambda: time.sleep(0.03))
    assert watch.slow == 2


def test_an_empty_world_begins_a_new_minute():
    watch = rhythm.Stopwatch(lambda line: None)
    for _ in range(5):
        watch.step(lambda: None)
    assert watch._minute
    watch.step(lambda: None, counts=False)
    assert not watch._minute and watch._minute_from is None


def test_ctrl_c_is_noticed_in_a_quiet_wait():
    """In this program itself: the signal is raised after 0.3 s, while nothing is due for 5 s."""
    if sys.platform != "win32":
        return
    import signal
    import threading
    began = time.perf_counter()
    threading.Timer(0.3, signal.raise_signal, (signal.SIGINT,)).start()
    try:
        rhythm.run(asyncio.sleep(5))
        raise AssertionError("not noticed")
    except KeyboardInterrupt:
        pass
    assert time.perf_counter() - began < 2.0
    assert signal.set_wakeup_fd(-1) == -1                # nothing left behind


def test_nobody_there_and_errors():
    said = []
    watch = rhythm.Stopwatch(said.append)
    for _ in range(3):
        watch.step(lambda: time.sleep(0.03), counts=False)
    assert not said and "nobody" in watch.end()

    def bad():
        raise ValueError
    watch.step(lambda: None)
    try:
        watch.step(bad)
    except ValueError:
        pass
    assert len(watch.gaps) == 1


def test_the_memory_tidying_is_seen():
    import gc
    watch = rhythm.Stopwatch(lambda line: None)
    watch.watch()
    gc.collect()
    assert "Python tidying its memory" in watch.parts
    watch.end()
    assert watch.collecting not in gc.callbacks


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
