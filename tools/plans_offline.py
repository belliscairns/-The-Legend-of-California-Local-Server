"""The plans of tools/run_plans.py played against the server alone, without the game: is a step refused, does a check come true, is there a fault.

    python tools/plans_offline.py [C2 D7 ...] [--all]      all: the runs with one switch each too

It starts the server's own class in this program with a stand-in for the game (tests/test_trade_play.py), nothing listens and nothing is saved.
What it cannot tell: whether the game takes what is sent, and how anything looks. The stand-in always looks level and to the east, and does not walk:
what needs his real place, an aim or a walk may fail here and work in the game. SEEN on 25 December: C2, C16, D4, D5, D7, D29, D37, E24, E25, F6, F6G
(enemies who aim, the glider, what comes when he gets near) and C17A (no save here). C15 is refused as it must be."""
from __future__ import annotations

import logging
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
MOST = 15.0                                              # seconds of a wait that are played


class Lines(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.rows: list[str] = []

    def emit(self, record) -> None:
        self.rows.append(f"{record.levelname if record.levelno >= logging.WARNING else ''} {record.getMessage()}")
        if record.exc_info and record.exc_info[1]:
            self.rows[-1] += f" ({type(record.exc_info[1]).__name__}: {record.exc_info[1]})"


def play(plan) -> list[str]:
    """What went wrong in it."""
    from ds import mcp
    from tools import hidden_run as H
    given = dict(x.split("=", 1) for x in H.as_played(*(H.NEW if plan.new else ())) + plan.settings())
    now = {"test": "", "from": 0}                        # in a session: which test, and where its lines begin
    given["ALTA_SAVE"] = "0"
    given.setdefault("ALTA_BOW_DRAW", "1")               # as hidden_run.py does
    given.setdefault("ALTA_SPAWNS", "")                  # not the test's own crowd
    os.environ["ALTA_WORLD_PACKETS"] = packets = given.get("ALTA_WORLD_PACKETS", "24")      # read when the server's file is loaded, so set first
    from ds import server
    from ds.unreal import bunch
    server.DSProtocol.WORLD_MESSAGE_BITS_MAX = bunch.SPLIT_PIECE_BITS * server.world_packets(packets)
    from tests.test_trade_play import Started
    out, lines = [], Lines()
    log = logging.getLogger("ds")
    log.addHandler(lines)
    log.setLevel(logging.INFO)
    try:
        with Started(**given) as g:
            def step(one: str) -> None:
                kind, _, rest = one.partition(" ")
                if kind == "test":
                    if now["test"]:
                        H.ask = lambda c: g.say(c, 0.4) or ""
                        H.tidy()
                    now.update({"test": rest + ": ", "from": len(lines.rows)})
                elif kind == "repeat":
                    times, _, what = rest.partition(" ")
                    for _n in range(int(times)):
                        step(what)
                        g.play(seconds=0.7)
                elif kind in ("wait", "film"):
                    before = len(lines.rows)
                    g.play(seconds=min(MOST, float(rest.split()[-1])))
                    if "-v" in sys.argv:
                        print(f"      {one} ->", *dict.fromkeys(x[:200] for x in lines.rows[before:]), sep="\n          ")
                elif kind in ("press", "hold"):
                    name, _, seconds = rest.partition(" ")
                    g.play(H.button(name), seconds=float(seconds or 0.2))
                    g.play(seconds=0.3)
                    if "-v" in sys.argv:
                        print(f"      {one} -> open now: {getattr(getattr(g.server, 'panels', None), 'open', None)}")
                elif kind in ("until", "expect", "never"):
                    if kind == "until":
                        seconds, _, rest = rest.partition(" ")
                        g.play(seconds=min(MOST, float(seconds)))
                    if any(rest.lower() in x.lower() for x in lines.rows[now["from"]:]) == (kind == "never"):
                        out.append(f"{now['test']}{one}: not good")
                elif one.startswith("/"):
                    said = g.say(one, 1.0) or "no answer"
                    if "-v" in sys.argv:
                        print(f"      {one} -> {said[:300]}")
                    if mcp.refused(said) or "failed:" in said or said == "no answer":
                        out.append(f"{now['test']}{one} -> {said[:160]}")
            g.play(seconds=2.0)
            g.server.world.move_body = lambda place: True     # the stand-in tells no place of its own: what /tp says is where he is
            for one in plan.steps:
                step(one)
    except Exception as ex:  # noqa: BLE001 - the next plan still comes
        out.append(f"ENDED: {type(ex).__name__}: {ex}")
    finally:
        log.removeHandler(lines)
    out += [x[:260] for x in dict.fromkeys(lines.rows) if x.startswith("ERROR")]
    return out


def main(argv: list[str]) -> int:
    from tools import run_plans
    names = [a.upper() for a in argv if not a.startswith("-")] or [n for n in run_plans.PLANS if "." not in n or "--all" in argv]
    bad = 0
    os.chdir(tempfile.mkdtemp())
    for name in names:
        if name in run_plans.SESSIONS:
            from tools import hidden_run as H
            sets, steps, _ = run_plans.session(name, dict(x.split("=", 1) for x in H.as_played(*H.NEW)))
            plan = run_plans.Plan(name, "", "", "", "", new=True)
            plan.steps, plan.settings = steps, lambda sets=sets: sets
        else:
            plan = run_plans.find(name)
        found = play(plan)
        bad += bool(found)
        print(f"{name}: " + ("fine" if not found else "\n    " + "\n    ".join(found)), flush=True)
    print(f"{len(names) - bad} of {len(names)} plans without a remark")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
