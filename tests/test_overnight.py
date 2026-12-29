"""The night of hidden runs and the search for a crash (tools/overnight.py, tools/find_crash.py). No game and no server is started.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_overnight.py"""
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import find_crash as F, hidden_run as H, overnight as N, run_plans as R  # noqa: E402

FINE = {"started": True, "joined": True, "stayed": True, "checks": [], "refused": 0, "run": None, "stuck": False, "said": "ok <b>", "seconds": 5, "step": "/x"}


class Quiet:
    """A night in a folder of its own, with runs that are made up."""

    def __init__(self, run):
        self.folder, self.run, self.asked = tempfile.TemporaryDirectory(), run, []

    def __enter__(self):
        def one(arguments, longest):
            self.asked.append(arguments[1])
            return dict(FINE, **self.run(arguments))
        self.patches = [patch.object(N, "NIGHT", Path(self.folder.name) / "overnight"), patch.object(N, "run", one), patch.object(H, "in_the_way", lambda *a: ""),
                        patch.object(N, "stay_awake", lambda on: None), patch("builtins.print", lambda *a, **k: None)]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *_):
        for p in self.patches:
            p.stop()
        self.folder.cleanup()


def test_the_order():
    names = N.order()
    assert sorted(names) == sorted(R.PLANS) and names[0] == "A1" and names.index("B1") < names.index("C1") < names.index("B2.1") < names.index("D1")
    assert all(names.index(first) < names.index(nr) for nr, first in N.AFTER.items() if nr in R.PLANS), "what it needs comes before it"
    assert names.index("B2.2") < names.index("B2.10") and all(first in R.PLANS for first in N.AFTER.values())
    print("the order is the list's: OK")


def test_a_night():
    with Quiet(lambda a: {"stayed": False, "code": 3} if a[1] == "E4" else {"checks": [False]} if a[1] == "C2" else {}) as q:
        assert N.main(["A1", "C2", "E4", "E5"]) == 0
        done = N.remembered()
        assert {k: v["verdict"] for k, v in done.items()} == {"A1": N.GOOD, "C2": N.CHECK, "E4": N.CRASH, "E5": N.SKIPPED}
        assert q.asked == ["A1", "C2", "E4", "E4"] and done["E4"]["note"].startswith("Twice the same."), (q.asked, done["E4"])
        page = (N.NIGHT / "report.html").read_text(encoding="utf-8")
        assert page.index("<h3>E4:") < page.index("<h3>C2:") < page.index("<h3>A1:") and "ok &lt;b&gt;" in page
        q.asked.clear()
        assert N.main([]) == 0 and q.asked[0] == "A1" and "C2" not in q.asked and "D1" in q.asked, "the next night goes on with the rest"
        q.asked.clear()
        assert N.main([]) == 0 and len(q.asked) > 170, "all were played: from the beginning"
    print("a crash does not end the night, the next night goes on: OK")


def test_it_stops():
    with Quiet(lambda a: {"joined": False, "stayed": False}) as q:
        N.main([])
        assert q.asked == ["A1", "A1"] and "The plain join did not work" in (N.NIGHT / "report.html").read_text(encoding="utf-8")
    with Quiet(lambda a: {}) as q:
        N.main(["--hours", "0"])
        assert not q.asked
        with patch.object(H, "in_the_way", lambda *a: "a game is open"), patch.object(N.time, "sleep", lambda s: None):
            assert N.wait_for_the_pc(time.time() - 1) == "a game is open"
    print("without a join, without time, and while the owner plays nothing is started: OK")


def looked_for(crash, old, new) -> tuple[str, int]:
    """The search with made-up start files; crash(settings) says when the game closes."""
    seen = []

    def run(a):
        settings = F.table(Path(a[a.index("--settings-from") + 1]).read_text(encoding="utf-8").splitlines())
        seen.append(settings)
        return {"stayed": not crash(settings)}
    with Quiet(run), patch.object(H, "as_played", lambda *files: [f"{k}={v}" for k, v in (old | new if files else old).items()]):
        return F.search("B1", say=lambda x: None), len(seen)


def test_the_search():
    old, new = {"ALTA_OLD": "1", "ALTA_WORLD_PACKETS": "24"}, {f"ALTA_N{n}": "1" for n in range(100)} | {"ALTA_WORDS": "a,b,c,d,e"}
    for bad in (0, 37, 99):
        said, runs = looked_for(lambda s: f"ALTA_N{bad}" in s, old, new)
        assert f"because of: ALTA_N{bad}=1. Without it" in said and runs <= 13, (said, runs)
    said, _ = looked_for(lambda s: "ALTA_N5" in s and "ALTA_N60" in s, old, new)
    assert "ALTA_N60=1 (only together" in said
    said, _ = looked_for(lambda s: "ALTA_N5" in s or "ALTA_N60" in s, old, new)
    assert "ALTA_N5=1; ALTA_N60=1. Without" in said, said
    said, _ = looked_for(lambda s: "d" in s.get("ALTA_WORDS", "").split(","), old, new)
    assert "ALTA_WORDS=a,b,c,d,e, the word d. Without" in said, said
    assert "stayed open this time" in looked_for(lambda s: False, old, new)[0]
    assert "The older set (switches/base_switches.bat) crashes by itself. It is: ALTA_OLD=1" in looked_for(lambda s: "ALTA_OLD" in s, old, new)[0]
    assert "every feature off" in looked_for(lambda s: True, old, new)[0]
    assert "at least one more" in looked_for(lambda s: any(f"ALTA_N{n}" in s for n in (1, 2, 3, 4, 5)), old, new)[0]
    print("one, two, a pair, a word, the old file, none: the search finds each: OK")


def test_a_run_that_hangs():
    """A real program of its own is ended when it takes too long, and one that says nothing is no good run."""
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "tools").mkdir()
        (Path(folder) / "tools" / "hidden_run.py").write_text("import sys, time\nprint('began', flush=True)\nif 'hang' in sys.argv: time.sleep(60)\n")
        with patch.object(N, "ROOT", Path(folder)), patch.object(N, "NIGHT", Path(folder) / "night"):
            began = time.monotonic()
            told = N.run(["hang"], 1.5)
            assert N.verdict(told) == N.STUCK and "began" in told["said"] and time.monotonic() - began < 20
            assert N.verdict(N.run(["quick"], 20)) == N.NO_JOIN
        big = Path(folder) / "run"
        big.mkdir()
        (big / "client1.log").write_bytes(b"x" * (N.BIG + 1))
        (big / "a.png").write_bytes(b"x" * (N.BIG + 1))
        N.pack(str(big))
        assert sorted(p.name for p in big.iterdir()) == ["a.png", "client1.log.gz"]
    print("a run that hangs is ended, big logs are packed: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
    print("all overnight tests passed")
