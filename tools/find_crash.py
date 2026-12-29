"""Which feature closes the game: switches them off in halves until one is left. Started by find_crash.bat, by the owner, or by overnight.py.

    python tools/find_crash.py [B1] [--hours 4]         the plan whose steps are played (tools/run_plans.py)

The features are the settings that run_everything_new.bat has and run_everything.bat has not. How: with all of them it must crash, with none it must
not. Then the first half of them, and so on: at the end stands the one with which it begins, and it is left out to see whether that is enough.
If it is not, the next one is looked for among the others, up to MOST. A setting with several words (ALTA_GAME_NUMBERS=a,b,c) is searched word by
word too. Does run_everything.bat crash by itself, then its own settings are searched the same way.
About ten runs, each hidden. The answer: logs/overnight/crash.txt. Nothing is changed: the start files stay as they are."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import hidden_run as H, overnight as N, run_plans as R  # noqa: E402

MOST = 3


class Over(Exception):
    """The time is over, or the PC is in use."""


def table(rows: list[str]) -> dict:
    return dict(x.split("=", 1) for x in rows)           # the last of two is the one that counts


class Finder:
    def __init__(self, nr: str, until: float, say=print) -> None:
        self.nr, self.until, self.say, self.runs = nr, until, say, 0

    def crashes(self, settings: dict) -> bool:
        """One hidden run with these. True: the game closed, hung or did not get in."""
        if time.time() >= self.until:
            raise Over("the time was over")
        if why := N.wait_for_the_pc(self.until):
            raise Over(f"the PC was in use: {why}")
        N.NIGHT.mkdir(parents=True, exist_ok=True)
        file = N.NIGHT / "crash-settings.txt"
        file.write_text("\n".join(f"{k}={v}" for k, v in {"ALTA_BOW_DRAW": "1", **settings}.items()), encoding="utf-8")
        told = N.run(["--plan", self.nr, "--settings-from", str(file)], R.PLANS[self.nr].longest + H.WORLD_WAIT + 120.0)
        if told.get("why") or not told["started"] and not told["stuck"]:
            raise Over("a run could not start: " + (told.get("why") or told["said"][-200:]))
        self.runs += 1
        N.pack(told.get("run"))
        bad = N.verdict(told) in N.BROKEN
        self.say(f"   run {self.runs}: {len(settings)} settings: {'crash' if bad else 'fine'}")
        return bad

    def first(self, count: int, bad) -> int:
        """bad(0) is False and bad(count) is True: the n with bad(n) and not bad(n - 1)."""
        low, high = 0, count
        while high - low > 1:
            half = (low + high) // 2
            low, high = (low, half) if bad(half) else (half, high)
        return high

    def words(self, base: dict, name: str, value: str) -> str:
        """The word of a setting with several that does it; "" when it is one word, or when no word alone tells."""
        parts = value.split(",")
        if len(parts) < 2:
            return ""
        def at(n: int) -> dict:
            out = {k: v for k, v in base.items() if k != name}
            return out | {name: ",".join(parts[:n])} if n else out
        if self.crashes(at(0)) or not self.crashes(at(len(parts))):
            return ""
        return parts[self.first(len(parts), lambda n: self.crashes(at(n))) - 1]

    def look(self, base: dict, more: list) -> list[str]:
        """`base` is fine, with all of `more` [(name, value)] it crashes. -> what does it, a sentence each."""
        found = []
        while len(found) < MOST:
            n = self.first(len(more), lambda n: self.crashes(base | dict(more[:n])))
            name, value = more[n - 1]
            word = self.words(base | dict(more[:n - 1]), name, value)
            alone = n == 1 or self.crashes(base | {name: value})
            more = more[:n - 1] + ([(name, ",".join(w for w in value.split(",") if w != word))] if word else []) + more[n:]
            found.append(f"{name}={value}" + (f", the word {word}" if word else "") + ("" if alone else " (only together with others that are on before it)"))
            self.say(f"   found: {found[-1]}")
            if not more or not self.crashes(base | dict(more)):
                return found
        return [*found, "and at least one more"]


def search(nr: str = "B1", until: float | None = None, say=print) -> str:
    """The answer in a sentence or two, also in logs/overnight/crash.txt."""
    until = time.time() + 4 * 3600 if until is None else until
    finder = Finder(nr, until, say)
    old, new = table(H.as_played()), table(H.as_played(*H.NEW))
    more = [(k, v) for k, v in new.items() if old.get(k) != v]
    try:
        if not finder.crashes(new):
            answer = "With everything on the game stayed open this time: the crash does not come every time, so halves would only mislead."
        elif finder.crashes(old):
            say("   the usual start file crashes by itself: its own settings are searched")
            plain = {k: v for k, v in old.items() if k in ("ALTA_WORLD_PACKETS",)}
            if finder.crashes(plain):
                answer = "The game closes even with every feature off: it is not one of the settings."
            else:
                answer = "The older set (switches/base_switches.bat) crashes by itself. It is: " + "; ".join(finder.look(plain, [(k, v) for k, v in old.items() if k not in plain])) + "."
        else:
            answer = "The game closes because of: " + "; ".join(finder.look(old, more)) + ". Without it the game stayed open."
            if "at least one more" in answer:
                answer = answer.replace(" Without it the game stayed open.", "")
    except Over as ex:
        answer = f"The search is not finished: {ex}."
    answer += f" ({finder.runs} runs)"
    N.NIGHT.mkdir(parents=True, exist_ok=True)
    (N.NIGHT / "crash.txt").write_text(answer + "\n", encoding="utf-8")
    return answer


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="which feature closes the game")
    ap.add_argument("plan", nargs="?", default="B1")
    ap.add_argument("--hours", type=float, default=4.0)
    a = ap.parse_args(argv)
    if a.plan.upper() not in R.PLANS:
        print(f"there is no plan {a.plan}")
        return 1
    print("Looking for the feature that closes the game. Nothing will be seen or heard. Closing this window ends it.\n", flush=True)
    N.stay_awake(True)
    try:
        print("\n" + search(a.plan.upper(), time.time() + a.hours * 3600, lambda x: print(x, flush=True)))
    except KeyboardInterrupt:
        print("It was stopped.")
    finally:
        N.stay_awake(False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
