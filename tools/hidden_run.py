"""A test run nobody sees: server and game without a window, without sound, and without taking the keyboard or the mouse.

  python tools/hidden_run.py [--world 10] [--set ALTA_MAP=1] [--find WBP_MapPanel] ["/spawn deer" "/debug" ...]

It starts the server, starts the game straight into it, waits until the world is there, sends the chat commands over the direct
connection (ds/mcp.py), waits the seconds of --world, closes both, and prints what the two logs say.

With --played it has the switches of run_everything.bat; with --keys the step "press Interact 0.2" holds a button on the server's side
("hold Interact 5": the next step comes at once).
--queue 900 waits for the game slot. Besides chat commands there are these steps: "wait 5" (seconds), "picture down" (the game saves what it shows as down.png in the run's
folder, tools/game_picture.py), "film down 5" (such pictures for 5 seconds, about three a second) and "program python x.py" (runs it, for tools that read the game, and prints what it says).

Steps that check something: "until 20 TEXT" waits up to 20 seconds for a new line with TEXT in the server's log, "expect TEXT" and
"never TEXT" look in both logs of the whole run (one text each, capitals do not matter), "repeat 12 press
PrimaryFire 0.13" does a step so many times. At the end stands how many checks were good; the program ends with 2 if one was not.
--session S1 plays many tests in one server and one game that stays open; before each one what the last one left is cleared away, and
"expect" and "never" look only at what this test wrote. A game that ends is opened again for the next test. tests.txt in the run's folder says when
each began and ended and what came of it. --from C5 goes on in the middle, --without C5,D2 leaves some out.
--plan C2 is a row of project-status/01-status-and-next-steps/HIDDEN_RUNS_2026-12-25.md, ready to run (tools/run_plans.py); --plans lists them.
--new adds the switches of run_everything_new.bat; --owner has every switch file run_server.bat calls, in its order: what the owner plays
with, and --keys as well. Without a word about ALTA_SAVE a run has ALTA_SAVE=0: never the owner's character.

The game has a start option for this, -RenderOffScreen (READ: it is in the program; SEEN in every hidden run since 22 December 2026).
One step more: "rejoin 5" closes the game (without a goodbye, as a crash would), waits 5 seconds and starts it again into the SAME
server; its log is client2.log. For what must live over a join: the save, a world that is kept (ALTA_WORLD_START).

Keys: the game itself takes them by its own command, "/game Input.+key W" ... "/game Input.-key W" (SEEN 25 December 2026: W, Shift, F, M).
What cannot be done this way: move the mouse. It still uses the graphics card; a low priority and a small picture keep that small,
and nothing starts beside another game of the owner's (OTHER_GAMES). Since 25 December 2026 a run needs no asking first. The limit of 30 frames a second does NOT hold: the game sets
its own afterwards (SEEN run 184311: about 100 to 135).

It closes only what it started itself. Nothing starts when a game or a server is open already."""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ds import mcp, play  # noqa: E402

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MARKER = ROOT.parent / "emulator_out" / "swarm2" / "GAME_RUNNING"        # tells the other sessions that the game slot is taken
MORE_LOG = (",LogAltaNetwork VeryVerbose,LogAltaOnline VeryVerbose,LogAltaWorld VeryVerbose,LogDeclareRecipe VeryVerbose,"
            "LogDeclareScriptPrint VeryVerbose,LogDeclareScriptWorkflow VeryVerbose,LogAltaPhysics Verbose,LogSpawn Verbose")
WORLD_WAIT, SERVER_WAIT = 90.0, 20.0                     # seconds
LONGEST = 300                                            # the server ends by itself after this, whatever happens here
WORLD_READY = "world ready"


OWN = {"game": None}                                      # the game this run started: pictures are written into that one and no other
KEYS = {"file": None}
WINDOW = {"watch": False, "watched": None}               # --window
SLOTS = (MARKER, MARKER.with_name("GAME_RUNNING_2"))


def port_taken(port: int, kind=socket.SOCK_DGRAM) -> bool:
    with socket.socket(socket.AF_INET, kind) as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return True
    return False


# Other games the owner plays. A hidden run beside one of them is starved of frames and proves nothing (24 December 2026: two
# runs with a median of 0 frames), and it takes frames from the owner's game. The names are compared without case, as a part
# of the program's name. ALTA_OTHER_GAMES adds more, separated by commas; this tool is no part of the server, so it reads it itself.
# ALTA_BESIDE_GAMES names those the owner has allowed a run beside, for that run (a run short of frames proves nothing all the same).
# Such a run takes no pictures: they are asked for by writing into the game's memory, which an anti-cheat may take amiss.
OTHER_GAMES = ("cs2.exe", "DeltaForce", "FortniteClient", "VALORANT", "r5apex", "RustClient", "EscapeFromTarkov", "GTA5",
               "RDR2.exe", "eldenring", "Cyberpunk2077", "bg3", "helldivers2", "cod.exe", "ModernWarfare", "Overwatch",
               "RainbowSix", "PUBG", "TslGame", "dota2", "League of Legends", "LeagueClient", "RocketLeague", "destiny2", "Warframe",
               "ArmaReforger", "DayZ", "HuntGame", "Marvel-Win64", "Palworld", "EFT.exe", "ShardRealm")


def other_game(listing: str | None = None) -> str:
    """The name of another game that is open; "" when none is. `listing` is tasklist's answer (for a test)."""
    if listing is None:
        try:
            listing = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=20,
                                     creationflags=NO_WINDOW).stdout
        except (OSError, subprocess.SubprocessError):
            return ""
    more = [n.strip() for n in os.environ.get("ALTA_OTHER_GAMES", "").split(",") if n.strip()]
    beside = [n.strip().lower() for n in os.environ.get("ALTA_BESIDE_GAMES", "").split(",") if n.strip()]     # the owner said: go on
    for line in listing.splitlines():
        program = line.split(",")[0].strip().strip('"')
        for name in (*OTHER_GAMES, *more):
            if name.lower() in program.lower() and not any(allowed in program.lower() for allowed in beside):
                return program
    return ""


def in_the_way(hidden: bool = True) -> str:
    """Why no run can start now; "" when one can. A hidden run also keeps away from the owner's other games."""
    if play.game_running() and not only_our_games():
        return "a game is open"
    playing = other_game() if hidden else ""
    if playing:
        return f"the owner is playing another game ({playing}): a hidden run beside it is starved and proves nothing"
    if port_taken(play.PORT):
        return "a server is open"
    if MARKER.exists() and not left_behind():
        return f"another session has the game slot ({MARKER})"
    return ""


def use_slot(number: int) -> None:
    """--slot 2: a second hidden run beside the first one, with ports, a marker and a button file of its own. Both are hidden runs of ours; a
    game of the owner's still stops either of them. Two games share the PC's frames: what goes by time (pace, films) belongs into slot 1 alone."""
    global MARKER
    if number == 1:
        return
    MARKER = SLOTS[number - 1]
    play.PORT, mcp.PORT = play.PORT + 1, mcp.PORT + 1    # 7778 and 5111


def game_pids() -> set[str]:
    listing = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {play.COMMUNITY_EXE}", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                             timeout=20, creationflags=NO_WINDOW).stdout
    return {line.split('","')[1] for line in listing.splitlines() if line.count('","') > 1}


def only_our_games() -> bool:
    """Every game that is open was started by a hidden run that still goes: each writes its game's number into its marker."""
    ours = set()
    for marker in SLOTS:
        try:
            ours |= {line.split()[1] for line in marker.read_text(encoding="ascii").splitlines()[1:] if line.startswith("game ")}
        except (OSError, ValueError, IndexError):
            pass
    try:
        return bool(ours) and game_pids() <= ours
    except (OSError, subprocess.SubprocessError):
        return False                                     # not known: then it may be the owner's


def started(game):
    """Remember the run's own game: for its pictures, and in the marker for the other slot."""
    OWN["game"] = game
    if WINDOW["watch"]:
        from tools.show_window import Watched
        if WINDOW["watched"] is not None:                # the window of the join before this one
            print(WINDOW["watched"].stop())
        WINDOW["watched"] = Watched(game.pid)
    if MARKER.exists():
        with MARKER.open("a", encoding="ascii") as f:
            f.write(f"\ngame {game.pid}")
    return game


def left_behind() -> bool:
    """The marker names a program that is gone: that run was killed. Then the slot is free again."""
    try:
        text = MARKER.read_text(encoding="ascii", errors="replace").split()
        if not text or not text[0].isdigit():            # an older or a hand-made marker: only its age tells
            return time.time() - MARKER.stat().st_mtime > 2 * LONGEST
        seen = subprocess.run(["tasklist", "/FI", f"PID eq {text[0]}", "/NH"], capture_output=True, text=True, creationflags=NO_WINDOW)
        return text[0] not in seen.stdout
    except OSError:
        return False


def take_slot(patience: float, hidden: bool = True) -> str:
    """Waits up to so many seconds for the one game slot, and takes it. -> "" when it is ours, else what is in the way."""
    end = time.monotonic() + patience
    while True:
        why = in_the_way() if hidden else in_the_way(False)      # a run the owner watches is the owner's own choice
        if not why:
            if not MARKER.parent.is_dir():
                return ""
            if left_behind():
                MARKER.unlink(missing_ok=True)
            try:
                with MARKER.open("x", encoding="ascii") as f:        # only one can make it
                    f.write(f"{os.getpid()} {ROOT.parent.name}")
                return ""
            except FileExistsError:
                why = "another session was a moment faster"
        if time.monotonic() >= end:
            return why
        time.sleep(3.0)


def settings(extra: list[str]) -> dict:
    """The environment for the server: a normal start plus NAME=VALUE pairs, whatever this window has set."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
    for pair in extra:
        name, sign, value = pair.partition("=")
        if not sign or not name.startswith("ALTA_"):
            raise ValueError(f"--set takes ALTA_NAME=VALUE, not {pair!r}")
        env[name] = value
    return dict(env, PYTHONIOENCODING="utf-8")


def ask(command: str, timeout: float = 5.0) -> str:
    """One chat command over the direct connection -> its answer. The game shows both in its chat box."""
    return _call("run_command", {"command": command}, timeout)


def quietly(timeout: float = 5.0) -> str:
    """How the world is doing and where the player is, with nothing written in the chat box: for asking again and again."""
    return _call("status", {}, timeout)


def _call(tool: str, arguments: dict, timeout: float) -> str:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
    request = urllib.request.Request(f"http://{mcp.HOST}:{mcp.PORT}/mcp", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        out = json.loads(reply.read())
    return out["result"]["content"][0]["text"] if "result" in out else str(out.get("error"))


def wait_for(what, seconds: float, alive=lambda: True):
    """what() until it gives something, or None after so many seconds or when nothing is alive any more."""
    end = time.monotonic() + seconds
    while time.monotonic() < end and alive():
        found = what()
        if found:
            return found
        time.sleep(0.25)
    return what()


FROM: dict = {}                                          # log -> where the test that is going began in it (--session)


def says(path: Path, *words: str, whole: bool = False) -> list[str]:
    """The lines of a log with one of the words (upper and lower case count as the same); in a session only this test's, unless `whole`."""
    try:
        with path.open("rb") as f:
            f.seek(0 if whole else FROM.get(path, 0))
            text = f.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    small = [w.lower() for w in words]
    return [line.rstrip() for line in text.splitlines() if any(w in line.lower() for w in small)]


def button(name: str) -> int:
    """The number of a button: by its number or its name in the game (Interact, PrimaryFire, Jump ...)."""
    if name.isdigit():
        return int(name)
    from ds.world import input_actions
    if not input_actions.ACTIONS:
        input_actions.load()
    return next(n for n, b in input_actions.ACTIONS.items() if b.lower() in (name.lower(), "ia_" + name.lower()))


def as_played(*files: str) -> list[str]:
    """The switches of run_everything.bat, as the owner plays; or of other start files."""
    lines = [x for f in files or ("switches/base_switches.bat",) for x in (ROOT / f).read_text(encoding="utf-8", errors="replace").splitlines()]
    return [x[5:-1] for x in lines if x.startswith('set "ALTA_') and x.endswith('"')]


NEW = ("switches/base_switches.bat", "switches/swarm13_switches.bat", "switches/swarm14_switches.bat", "switches/swarm15_switches.bat", "switches/round2_switches.bat")     # as run_everything.bat calls them
OWNER = (*NEW, "switches/never_sent_switches.bat", "switches/playtest_switches.bat", "switches/swarm17_switches.bat", "switches/swarm18_switches.bat")     # as run_server.bat
STEPS = ("test", "wait", "picture", "film", "program", "rejoin", "press", "hold", "until", "expect", "never", "repeat")      # everything else is a chat command
GOOD, BAD = "GOOD", "NOT GOOD"


def check(kind: str, text: str, run: Path, seconds: float = 0.0, seen: int = 0) -> str:
    """until, expect and never -> a sentence that begins with GOOD or NOT GOOD."""
    if not text:
        return f"{BAD}: say which text"
    if kind == "until":                                  # only what is written from now on counts
        found = wait_for(lambda: says(run / "events.txt", text)[seen:], seconds)
    else:
        found = [x for path in (run / "events.txt", *sorted(run.glob("client[0-9].log"))) for x in says(path, text)]
    if kind == "never":
        return f"{BAD}: it is there, {len(found)} times: {found[-1][:200]}" if found else f"{GOOD}: it is not there"
    return f"{GOOD}: {found[-1][:200]}" if found else f"{BAD}: no such line"


TIDY = ("/despawn all", "/despawn placed", "/freezeai off", "/event stop", "/bunker stop", "/emote stop", "/clearinventory", "/heal", "/hunger 45")


def tidy() -> None:
    """Between two tests of a session: what the last one left goes. What there was nothing of answers with a refusal: that is fine."""
    opened = ask("/window").partition("Open: ")[2].strip()
    for name in opened.split(", ") if opened and opened != "none" else ():
        ask(f"/window {name}")
    for command in TIDY:
        ask(command)


class Tests:
    """The tests of a session: when each began and ended, and what came of it -> tests.txt in the run's folder."""

    def __init__(self, run: Path) -> None:
        self.run, self.rows, self.now = run, [], None

    def logs(self) -> list[Path]:
        return [self.run / "events.txt", *sorted(self.run.glob("client[0-9]*.log"))]

    def write(self, text: str) -> None:
        with (self.run / "tests.txt").open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {text}\n")
        print(f"== {text}", flush=True)

    def begin(self, name: str) -> None:
        self.close()
        if name == "end":
            return
        FROM.update({p: p.stat().st_size for p in self.logs() if p.exists()})
        self.now = {"test": name, "bad": [], "good": 0}
        self.write(f"{name} begins")

    def note(self, command: str, said: str, check: bool, refused: bool) -> None:
        if self.now is not None and check and said.startswith(GOOD):
            self.now["good"] += 1
        elif self.now is not None and (check or refused):
            self.now["bad"].append(f"{command} -> {said[:200]}")

    def close(self, why: str = "") -> None:
        if self.now is None:
            return
        row, self.now = self.now, None
        faults = [x for x in says(self.run / "events.txt", " ERROR ", "[ERROR]", "Traceback")]
        row["bad"] += [why] * bool(why) + [x[:200] for x in faults[-3:]]
        self.rows.append(row)
        self.write(f"{row['test']} ends: " + (f"good, {row['good']} checks" if not row["bad"] else "NOT GOOD: " + " | ".join(row["bad"])))
        FROM.clear()

    def summary(self) -> None:
        bad = [r["test"] for r in self.rows if r["bad"]]
        self.write(f"{len(self.rows)} tests, {len(self.rows) - len(bad)} without a remark" + (f"; look at {' '.join(bad)}" if bad else ""))


def _own_game() -> int:
    if OWN["game"] is None:
        raise RuntimeError("this run has no game of its own")
    return OWN["game"].pid


def step(words: str, run: Path) -> str:
    """One step of the run: wait, picture, program, or a chat command -> what came of it."""
    kind, _, rest = words.partition(" ")
    if kind == "repeat":
        times, _, one = rest.partition(" ")
        said = ""
        for _n in range(int(times)):
            said = step(one, run)
            time.sleep(0.7)                              # a swing of an axe is over
        return f"{times} times, the last: {said}"
    if kind == "until":
        seconds, _, text = rest.partition(" ")
        return check(kind, text, run, float(seconds), len(says(run / "events.txt", text)))
    if kind in ("expect", "never"):
        return check(kind, rest, run)
    if kind == "wait":
        time.sleep(float(rest))
        return "waited"
    if kind in ("press", "hold"):                                  # needs --keys (tests/hidden_keys.py)
        name, _, seconds = rest.partition(" ")
        with (KEYS["file"] or run.parent / "keys.txt").open("a", encoding="ascii") as f:
            f.write(f"{time.time() + float(seconds or 0.2):.3f} {button(name)}\n")
        if kind == "hold":                               # the next step comes at once: a picture while the button is down
            return "held, on the server's side only"
        time.sleep(float(seconds or 0.2) + 0.3)
        return "pressed, on the server's side only"
    if kind in ("picture", "film") and os.environ.get("ALTA_BESIDE_GAMES"):
        return "left out: tools/game_picture.py writes into the game's memory, never beside a game with an anti-cheat"
    if kind == "film":
        from tools.game_picture import Game
        name, _, seconds = rest.partition(" ")
        return f"{len(Game(_own_game()).film(run / name, float(seconds or 3)))} pictures"
    if kind == "picture":
        from tools.game_picture import Game
        return str(Game(_own_game()).picture(run / rest))
    if kind == "program":
        done = subprocess.run(rest, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, creationflags=NO_WINDOW)
        return (done.stdout + done.stderr[-600:]).strip()
    return ask(words)


def report(run: Path, find: list[str]) -> None:
    server, games = run / "events.txt", sorted(run.glob("client[0-9].log")) or [run / "client1.log"]
    print(f"run {run.name}")
    for name, path, words in (("server", server, (" ERROR ", "[ERROR]", "Traceback", " WARNING ")),
                              *((f"game {g.stem[-1]}", g, ("Fatal error", "Error: ", "Assertion failed", "Unhandled Exception")) for g in games)):
        lines = says(path, *words)
        print(f"{name}: {len(lines)} lines with a fault")
        for line in lines[-5:]:
            print("   " + line[:220])
    for text in find:
        for name, path in (("server", server), *((f"game {g.stem[-1]}", g) for g in games)):
            lines = says(path, text)
            print(f"{text!r} in the {name}'s log: {len(lines)}" + (f", the last: {lines[-1][:220]}" if lines else ""))


def end(process) -> None:
    """Close a process this file started, with what it started itself."""
    if process is None or process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)
    else:
        process.kill()
    try:
        process.wait(10)
    except subprocess.TimeoutExpired:
        print(f"process {process.pid} is still there")


def keep_result(path: str | None, told: dict) -> None:
    if path:
        Path(path).write_text(json.dumps(told), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="a test run without a window")
    ap.add_argument("commands", nargs="*", help="chat commands, one second apart")
    ap.add_argument("--world", type=float, default=10.0, help="seconds in the world after the last command")
    ap.add_argument("--set", action="append", default=[], metavar="ALTA_NAME=VALUE")
    ap.add_argument("--visible", action="store_true", help="the game in a window with sound, for the owner to watch")
    ap.add_argument("--find", action="append", default=[], metavar="TEXT", help="look for this text in both logs")
    ap.add_argument("--queue", type=float, default=0.0, metavar="SECONDS", help="wait so long for the game slot when it is taken")
    ap.add_argument("--played", action="store_true", help="with the switches of run_everything.bat; --set comes after them")
    ap.add_argument("--menu", action="store_true", help="the game starts in its main menu and travels to the server from there (console command "
                    "open): nearer to a join through the Local tab, but nobody clicks a row, so there is no loading screen")
    ap.add_argument("--keys", action="store_true", help='for the step "press Interact 0.2": a button held on the server\'s side')
    ap.add_argument("--new", action="store_true", help="with the switches of run_everything_new.bat; --set comes after them")
    ap.add_argument("--owner", action="store_true", help="with all the switches of run_server.bat, and --keys; --set comes after them")
    ap.add_argument("--plan", metavar="C2", help="a waiting run of the list, ready made: its switches, steps and checks (tools/run_plans.py); C5+C11: both in one run")
    ap.add_argument("--plans", action="store_true", help="which plans there are; nothing is started")
    ap.add_argument("--show", action="store_true", help="with --plan: say what it would do; nothing is started")
    ap.add_argument("--settings-from", metavar="FILE", help="ALTA_NAME=VALUE lines in place of the start file's (tools/find_crash.py)")
    ap.add_argument("--result", metavar="FILE", help="writes what came of it as JSON (tools/overnight.py)")
    ap.add_argument("--window", action="store_true", help="as a hidden run in every way, but in a window the owner can watch: no sound, and it "
                    "takes no mouse and no keyboard (tools/show_window.py)")
    ap.add_argument("--fps", type=int, default=0, help="hold the game at so many pictures a second (without it 30, with --window 60)")
    ap.add_argument("--slot", type=int, choices=(1, 2), default=1, help="2: beside the run in slot 1, with ports of its own")
    ap.add_argument("--longest", type=int, default=LONGEST, help="the server ends by itself after so many seconds")
    ap.add_argument("--session", metavar="S1", help="many tests in one server and one game that stays open (run_plans.SESSIONS); a game that ends is opened "
                    "again for the next test")
    ap.add_argument("--from", dest="start", default="", metavar="C5", help="with --session: go on with this test")
    ap.add_argument("--without", default="", metavar="C5,D2", help="with --session: leave these out")
    a = ap.parse_args(argv)
    if a.plans or a.plan:
        from tools import run_plans
        if a.plans:
            print(run_plans.listing())
            return 0
        try:
            plan = run_plans.find(a.plan)
        except ValueError as ex:
            print(f"these do not go together: {ex}")
            return 1
        if plan is None:
            print(f"there is no plan {a.plan}; --plans lists them")
            return 1
        if a.show:
            print(plan.text())
            return 0
        print(f"{plan.nr}: {plan.what}\nmust show: {plan.shows}")
        a.played, a.keys, a.new = True, True, a.new or plan.new
        if plan.scratch and not plan.nr.endswith("B"):   # the second run of two goes on with the first one's file
            for old in run_plans.LOGS.glob(f"plan-{plan.scratch}.json*"):
                old.unlink()
        a.set, a.commands, a.longest = plan.settings() + a.set, plan.steps + a.commands, max(a.longest, plan.longest)
    tests = None
    if a.session:
        from tools import run_plans
        a.new = a.played = a.keys = True
        name, base = a.session.upper(), dict(x.split("=", 1) for x in as_played(*NEW))
        sets, a.commands, longest = run_plans.session(name, base, a.start.upper(), a.without.upper().split(","))
        a.fps, a.longest = a.fps or run_plans.SESSIONS[name].fps, max(a.longest, longest)
        if a.show:
            print("\n".join([*sets, *a.commands]))
            return 0
        a.set = sets + a.set
        scratch = run_plans.SESSIONS[name].scratch
        if scratch and name != "S4" and not a.start:     # S4 goes on with the save of S3
            for old in run_plans.LOGS.glob(f"plan-{scratch}.json*"):
                old.unlink()
    if a.settings_from:
        a.set = Path(a.settings_from).read_text(encoding="utf-8").splitlines() + a.set
    elif a.owner:
        a.keys = True
        a.set = ["ALTA_BOW_DRAW=1"] + as_played(*OWNER) + a.set
    elif a.played or a.new:                              # ds/play.py adds ALTA_BOW_DRAW by itself for the owner only (--seconds 0)
        a.set = ["ALTA_BOW_DRAW=1"] + as_played(*(NEW if a.new else ())) + a.set
    if not a.visible and not any(pair.startswith("ALTA_SAVE=") for pair in a.set):
        a.set.append("ALTA_SAVE=0")                      # a run nobody sees never touches the owner's character
    told = {"started": False, "joined": False, "stayed": False, "code": None, "seconds": 0.0, "checks": [], "refused": 0, "run": None}
    use_slot(a.slot)
    why = take_slot(a.queue, hidden=not a.visible)
    if why:
        keep_result(a.result, dict(told, why=why))
        print(f"nothing started: {why}")
        return 1
    if a.slot == 2:
        a.set += [f"ALTA_PORT={play.PORT}", f"ALTA_MCP={mcp.PORT}"]
    a.commands = [c.replace("C:/Program Files/Git/", "/", 1) for c in a.commands]      # what Git Bash makes of a leading slash
    env, logs = settings(a.set), ROOT / "logs"
    if a.keys:
        logs.mkdir(exist_ok=True)
        KEYS["file"] = logs / ("keys.txt" if a.slot == 1 else "keys-2.txt")
        KEYS["file"].unlink(missing_ok=True)
        env["ALTA_QA_KEYS"] = str(KEYS["file"])
    before = set(logs.glob("respond-*"))
    server = game = run = None
    play.TRACE_CMDS += MORE_LOG
    if any(c.startswith(("picture ", "film ")) for c in a.commands):
        play.HIDDEN_SIZE = "-ResX=1280 -ResY=720"        # small ones cannot be read
    if a.window:
        play.HIDDEN_SIZE, play.HIDDEN_ARGS = "-ResX=1280 -ResY=720 -WinX=40 -WinY=40", (
            # 60, not 30: at 30 ds/join_fade.py held the black join screen for 20 s (SEEN 26 December 2026, W5 and W6; 5.9 s with 60)
            play.HIDDEN_ARGS.replace("-RenderOffScreen ", "").replace("t.MaxFPS 30", "t.MaxFPS 60"))
        WINDOW["watch"] = True
    if a.fps:
        play.HIDDEN_ARGS = re.sub(r"t\.MaxFPS \d+", f"t.MaxFPS {a.fps}", play.HIDDEN_ARGS)
    try:
        module = "tests.hidden_controls" if not a.visible and env.get("ALTA_QA_INPUT") else "tests.hidden_keys" if a.keys else "ds.play"
        server = subprocess.Popen([sys.executable, "-m", module, "--no-game", "--seconds", str(a.longest),
                                   *(["--no-gateway"] if a.slot == 2 else [])], cwd=ROOT, env=env,          # the gateway has one port
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        up = lambda: server.poll() is None
        mine = lambda folder: says(folder / "events.txt", f"udp={play.HOST}:{play.PORT} ")      # not the one of the other slot
        run = wait_for(lambda: next((f for f in set(logs.glob("respond-*")) - before if mine(f)), None), SERVER_WAIT, up)
        if run is None or not wait_for(lambda: port_taken(play.PORT), SERVER_WAIT, up):
            print("the server did not start")
            return 1
        told["started"] = True
        if a.menu:
            play.HIDDEN_ARGS = re.sub(r"t\.MaxFPS \d+", rf"\g<0>,open {play.HOST}:{play.PORT}", play.HIDDEN_ARGS)
        game = started(play.launch_game(play.GAME_BIN / play.COMMUNITY_EXE, run / "client1.log", a.menu, "", True, "trace", hidden=not a.visible))
        both = lambda: up() and game.poll() is None
        if not wait_for(lambda: says(run / "events.txt", WORLD_READY), WORLD_WAIT, both):
            print("the game never got into the world" + ("" if game.poll() is None else f": it ended with {game.returncode}"))
            return 1
        time.sleep(5.0)
        began, joins, checks, refused = time.monotonic(), 1, told["checks"], 0
        told["joined"] = True
        tests = Tests(run) if a.session else None

        def again(why: str) -> bool:
            """The game once more into the same server."""
            nonlocal game, joins
            ready = len(says(run / "events.txt", WORLD_READY, whole=True))
            end(game)
            time.sleep(5.0)
            joins += 1
            print(why, flush=True)
            game = started(play.launch_game(play.GAME_BIN / play.COMMUNITY_EXE, run / f"client{joins}.log", a.menu, "", True, "trace",
                                            hidden=not a.visible))
            if not wait_for(lambda: len(says(run / "events.txt", WORLD_READY, whole=True)) > ready, WORLD_WAIT, both):
                return False
            time.sleep(5.0)
            return True
        skip = False
        for command, following in zip(a.commands, a.commands[1:] + [""]):
            if not both():
                if tests is None or not up():
                    break
                code = game.poll()
                name = tests.now["test"] if tests.now else "between two tests"
                tests.close(f"THE GAME ENDED by itself with {code} at: {told.get('step')}")
                checks.append(False)
                skip = True
                if not again(f"the game ended in {name}: once more, and on with the next test"):
                    print("the game does not come into the world any more")
                    break
            if tests is not None and command.startswith("test "):
                skip = False
                tests.begin(command[5:])
                if command != "test end" and len(tests.rows):      # not before the first: a kept backpack is what C17B looks at
                    tidy()
                continue
            if skip:
                continue
            told["seconds"], told["step"] = round(time.monotonic() - began, 1), command
            try:
                if command.split(" ")[0] == "rejoin":
                    ready = len(says(run / "events.txt", WORLD_READY, whole=True))
                    end(game)
                    time.sleep(float(command.partition(" ")[2] or 5))
                    joins += 1
                    game = started(play.launch_game(play.GAME_BIN / play.COMMUNITY_EXE, run / f"client{joins}.log", a.menu, "", True, "trace",
                                                    hidden=not a.visible))
                    if not wait_for(lambda: len(says(run / "events.txt", WORLD_READY, whole=True)) > ready, WORLD_WAIT, both):
                        print(f"join {joins}: the game never got into the world"
                              + ("" if game.poll() is None else f": it ended with {game.returncode}"))
                        return 1
                    time.sleep(5.0)
                    said = f"join {joins} is in the world"
                else:
                    said = step(command, run)
            except Exception as ex:  # noqa: BLE001 - a step that fails is told, and the next one still comes
                said = f"FAILED: {ex}"
            print(f"{time.monotonic() - began:5.1f} s  {command} -> {said}")
            if command.split(" ")[0] in ("until", "expect", "never"):
                checks.append(said.startswith(GOOD))
            refused += said.startswith("FAILED: ") or mcp.refused(said)
            if tests is not None:
                tests.note(command, said, command.split(" ")[0] in ("until", "expect", "never"), said.startswith("FAILED: ") or mcp.refused(said))
            told["refused"] = refused
            if command.split(" ")[0] not in STEPS and not following.startswith("film "):      # a film begins at once
                time.sleep(1.0)
        if tests is not None:
            tests.close("" if both() else "it did not come to its end")
            tests.summary()
            told["tests"] = tests.rows
        wait_for(lambda: None, a.world, both)
        stayed = told["stayed"] = game.poll() is None and up()
        if not up():
            print("the server ended by itself")
        print("the game stayed open" if game.poll() is None else f"the game ended by itself with {game.returncode}")
        if refused:
            print(f"{refused} step(s) were refused or failed: what comes after them proves little")
        if checks:
            print(f"checks: {sum(checks)} of {len(checks)} good")
        return 0 if all(checks) and (stayed or not checks) else 2
    finally:
        if WINDOW["watched"] is not None:
            told["window"] = WINDOW["watched"].stop()
            print(told["window"])
        told["code"] = None if game is None else game.poll()       # None: it was still open
        end(game)
        end(server)
        MARKER.unlink(missing_ok=True)
        if run is not None:
            told["run"] = str(run)
            report(run, a.find)
        keep_result(a.result, told)


if __name__ == "__main__":
    raise SystemExit(main())
