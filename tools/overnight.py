"""The waiting hidden runs, one after the other, while nobody sits at the PC. Started by overnight_tests.bat, by the owner.

    python tools/overnight.py [C2 D7 ...] [--hours 8] [--again] [--list]

It plays the plans of tools/run_plans.py in the order of the list, each as a run of its own (tools/hidden_run.py: no window, no sound, no
save of the owner's). A crash ends that run and not the night: it is played once more, written down, and the next one comes. After every run
the report is written anew: logs/overnight/report.html, with the pictures. What was run is remembered in logs/overnight/done.json: the next start
goes on with the rest, and after all are done, or with --again, from the beginning.

It stops, and says so in the report: when the plain join (A1) does not work, when the hours are over, when less than 5 GB are free. While the owner
has a game or a server open it waits. "Good" means: the game stayed open and what the plan looks for stood in the logs. How a thing looks,
only the pictures tell."""
from __future__ import annotations

import argparse
import gzip
import html
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import hidden_run as H, run_plans as R  # noqa: E402

NIGHT = ROOT / "logs" / "overnight"
FREE = 5_000_000_000
BIG = 1_000_000                                          # a log of a finished run from this size on is packed
OWNER_WAIT = 60.0                                        # seconds between two looks while the owner plays
GOOD, CHECK, CRASH, NO_JOIN, STUCK, SKIPPED = "good", "a check failed", "CRASH", "DID NOT GET IN", "STUCK", "left out"
BROKEN = (CRASH, NO_JOIN, STUCK)
# Only after another one that did not crash. READ in the list ("only if", "only after")
AFTER = {"E5": "E4", "E21": "E19", "E23": "E22", "E25": "E24", "C17B": "C17A", "F4.2": "E21", "B6.5": "E21", **{f"B5.{n}": "A2" for n in range(1, 30)}}
GROUPS = ("A", "B1", "C", "B2", "D", "B4", "B3", "B5", "E", "F", "B6")     # the order the list gives


def order() -> list[str]:
    def place(nr: str) -> int:
        return next(n for n, g in enumerate(GROUPS) if nr.split(".")[0] == g or (len(g) == 1 and nr.startswith(g)))
    return sorted(R.PLANS, key=place)                    # sorted() keeps the list's own order within a group


def run(arguments: list[str], longest: float) -> dict:
    """One hidden run in a program of its own -> what it told, with "said" (what it printed)."""
    NIGHT.mkdir(parents=True, exist_ok=True)
    told = NIGHT / "last-result.json"
    told.unlink(missing_ok=True)
    process = subprocess.Popen([sys.executable, str(ROOT / "tools" / "hidden_run.py"), *arguments, "--result", str(told)], cwd=ROOT,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=H.NO_WINDOW,
                               env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    stuck = False
    try:
        said = process.communicate(timeout=longest)[0]
    except subprocess.TimeoutExpired:
        stuck = True
        H.end(process)                                   # with the server and the game it started
        said = process.communicate()[0]
    except BaseException:                                # Ctrl+C, or the window is closed
        H.end(process)
        raise
    try:
        out = json.loads(told.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        out = {"started": False, "joined": False, "stayed": False, "checks": [], "refused": 0, "run": None}
    return dict(out, stuck=stuck, said=said.decode("utf-8", "replace"))


def verdict(told: dict) -> str:
    if told["stuck"]:
        return STUCK
    if not told["joined"]:
        return NO_JOIN
    if not told["stayed"]:
        return CRASH
    return GOOD if all(told["checks"]) and not told["refused"] else CHECK


def wait_for_the_pc(until: float) -> str:
    """Waits while the owner has a game or a server open. -> "" when the way is free, else what is in it when the time is over."""
    said = False
    while why := H.in_the_way():
        if time.time() >= until:
            return why
        if not said:
            print(f"   waiting: {why}", flush=True)
            said = True
        time.sleep(OWNER_WAIT)
    return ""


def pack(folder: str | None) -> None:
    """The big logs of a finished run, packed: a night of them fills the disk."""
    if not folder:
        return
    for path in Path(folder).iterdir():
        if path.is_file() and path.suffix not in (".png", ".gz") and path.stat().st_size > BIG:
            with path.open("rb") as raw, gzip.open(f"{path}.gz", "wb", 5) as packed:
                shutil.copyfileobj(raw, packed)
            path.unlink()


def stay_awake(on: bool) -> None:
    """The PC does not go to sleep while this runs; the screen may."""
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x1 if on else 0))


def last_lines(told: dict) -> list[str]:
    """What the game wrote last, for a crash."""
    if not told.get("run"):
        return []
    logs = sorted(Path(told["run"]).glob("client[0-9].log"))
    if not logs:
        return []
    with logs[-1].open("rb") as f:
        f.seek(max(0, logs[-1].stat().st_size - 20_000))
        return [x[:300] for x in f.read().decode("utf-8", "replace").splitlines()[-15:]]


def report(done: dict, end: str = "") -> Path:
    """logs/overnight/report.html: what went wrong first, each with its pictures."""
    e = html.escape
    counts = {k: sum(1 for r in done.values() if r["verdict"] == k) for k in (CRASH, NO_JOIN, STUCK, CHECK, GOOD, SKIPPED)}
    left = [n for n in order() if n not in done]
    parts = ["<!DOCTYPE html><meta charset='utf-8'><title>Overnight tests</title><style>body{font:15px sans-serif;max-width:1100px;margin:2em auto;padding:0 1em}"
             "section{border:1px solid #bbb;border-left:8px solid #999;padding:.5em 1em;margin:1em 0}.bad{border-left-color:#c22}.check{border-left-color:#d90}"
             ".good{border-left-color:#292}img{width:320px;margin:4px;vertical-align:top}pre{white-space:pre-wrap;font-size:12px}h3{margin:.3em 0}</style>",
             f"<h1>Overnight tests</h1><p>{e(time.strftime('%d %B %Y, %H:%M'))}. {len(done)} of {len(R.PLANS)} runs are done"
             + (f", {len(left)} are left." if left else ".") + (f" <b>{e(end)}</b>" if end else "") + "</p>",
             "<p>" + ", ".join(f"{n} {e(k)}" for k, n in counts.items() if n) + "</p>",
             "<p>Good means: the game stayed open and the logs say what they must. Whether it looks right, only the pictures tell.</p>"]
    rank = {k: n for n, k in enumerate(counts)}
    for nr, row in sorted(done.items(), key=lambda x: (rank.get(x[1]["verdict"], 9), order().index(x[0]) if x[0] in R.PLANS else 999)):
        kind = "bad" if row["verdict"] in BROKEN else "check" if row["verdict"] == CHECK else "good" if row["verdict"] == GOOD else ""
        parts.append(f"<section class='{kind}'><h3>{e(nr)}: {e(row['what'])}: {e(row['verdict'])}</h3><p>Must show: {e(row['shows'])}</p>")
        if row.get("note"):
            parts.append(f"<p><b>{e(row['note'])}</b></p>")
        pictures = sorted(Path(row["run"]).glob("*.png")) if row.get("run") else []
        for one in pictures[:12]:
            parts.append(f"<a href='{e(one.as_uri())}'><img loading='lazy' src='{e(one.as_uri())}' alt='{e(one.stem)}' title='{e(one.stem)}'></a>")
        if len(pictures) > 12:
            parts.append(f"<p>{len(pictures) - 12} more pictures in {e(row['run'])}</p>")
        parts.append(f"<details><summary>What was done and what came of it</summary><pre>{e(row.get('said', ''))}</pre></details>")
        if row.get("last"):
            parts.append("<details><summary>The last lines of the game's log</summary><pre>" + e("\n".join(row["last"])) + "</pre></details>")
        parts.append("</section>")
    path = NIGHT / "report.html"
    path.write_text("\n".join(parts), encoding="utf-8")
    return path


def remembered() -> dict:
    try:
        return {k: v for k, v in json.loads((NIGHT / "done.json").read_text(encoding="utf-8")).items()}
    except (OSError, ValueError, AttributeError):
        return {}


def remember(done: dict) -> None:
    fresh = NIGHT / "done.json.new"
    fresh.write_text(json.dumps(done, indent=1), encoding="utf-8")
    fresh.replace(NIGHT / "done.json")


def night(names: list[str], done: dict, until: float) -> str:
    """Plays them. -> why it ended."""
    for count, nr in enumerate(names, 1):
        if time.time() >= until:
            return "The time was over."
        if shutil.disk_usage(ROOT).free < FREE:
            return "Less than 5 GB are free on the disk."
        plan, first = R.PLANS[nr], AFTER.get(nr)
        row = {"what": plan.what, "shows": plan.shows}
        if first and done.get(first, {}).get("verdict") in (*BROKEN, SKIPPED, None):
            done[nr] = dict(row, verdict=SKIPPED, note=f"It needs {first} to work first.")
        else:
            if why := wait_for_the_pc(until):
                return f"The PC was in use: {why}."
            print(f"{time.strftime('%H:%M')}  {count} of {len(names)}  {nr}: {plan.what}", flush=True)
            longest = plan.longest + H.WORLD_WAIT + 120.0
            told = run(["--plan", nr], longest)
            if told.get("why"):                          # the owner was a moment faster
                told = run(["--plan", nr, "--queue", "600"], longest + 600.0)
            if told.get("why"):
                return f"The PC was in use: {told['why']}."
            result, note = verdict(told), ""
            if result in BROKEN:
                last = last_lines(told)
                if not wait_for_the_pc(until):
                    pack(told.get("run"))
                    again = run(["--plan", nr], longest)
                    note = "Twice the same." if verdict(again) in BROKEN else "The second time it stayed open: it does not happen every time."
                    told, last = (again, last_lines(again) or last) if verdict(again) in BROKEN else (told, last)
                row["last"] = last
                if told.get("step"):
                    note += f" It was at: {told['step']} ({told['seconds']:.0f} s in the world)."
            pack(told.get("run"))
            done[nr] = dict(row, verdict=result, note=note.strip(), said=told["said"][-8000:], run=told.get("run"))
            print(f"          {result}", flush=True)
            if nr == "B1" and result in BROKEN and time.time() < until:
                from tools import find_crash
                print("          looking for the feature that does it", flush=True)
                done[nr]["note"] += " " + find_crash.search(nr, until)
        remember(done)
        report(done)
        if nr == "A1" and done[nr]["verdict"] in BROKEN:
            return "The plain join did not work, so nothing else can be tried."
    return "All of them were played."


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="the waiting hidden runs, one after the other")
    ap.add_argument("plans", nargs="*", help="only these")
    ap.add_argument("--hours", type=float, default=8.0)
    ap.add_argument("--again", action="store_true", help="also what was run already")
    ap.add_argument("--list", action="store_true", help="what would be run; nothing is started")
    a = ap.parse_args(argv)
    names = [n.upper() for n in a.plans] or order()
    if wrong := [n for n in names if n not in R.PLANS]:
        print(f"there is no plan {', '.join(wrong)}")
        return 1
    done = {} if a.again and not a.plans else remembered()
    if not a.plans:
        names = [n for n in names if n not in done]
        if not names:
            names, done = order(), {}
        if "A1" not in names:
            names.insert(0, "A1")                        # the join first, every night: without it nothing else says anything
    if a.list:
        print("\n".join(f"{n:6}{R.PLANS[n].what}" for n in names))
        return 0
    NIGHT.mkdir(parents=True, exist_ok=True)
    print(f"{len(names)} runs, at most {a.hours:g} hours. Nothing will be seen or heard. Closing this window ends it.\n"
          "Please do not start the game or the server meanwhile: it waits then.\n", flush=True)
    stay_awake(True)
    end = "It was stopped."
    try:
        end = night(names, done, time.time() + a.hours * 3600)
    except KeyboardInterrupt:
        pass
    finally:
        stay_awake(False)
        path = report(done, end)
        print(f"\n{end} The report: {path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
