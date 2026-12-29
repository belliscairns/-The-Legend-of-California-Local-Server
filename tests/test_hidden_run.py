"""The test run without a window (tools/hidden_run.py). No game and no server is started here.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_hidden_run.py"""
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds import play  # noqa: E402
from tools import hidden_run as H  # noqa: E402


START = f"START udp={play.HOST}:{play.PORT} mode=respond\n"


class Fake:
    """A process that was never started."""
    pid, returncode = 4711, None

    def __init__(self, ends_after=10**9):
        self.left = ends_after

    def poll(self):
        self.left -= 1
        if self.left < 0:
            self.returncode = 3
        return self.returncode


def test_the_game_gets_no_window():
    with patch.object(play.subprocess, "Popen") as popen:
        play.launch_game(Path("x/a.exe"), Path("c.log"), False, "", True, "trace")
        seen, how = popen.call_args
        assert "RenderOffScreen" not in seen[0] and "creationflags" not in how and "-ResX=1280" in seen[0]
        play.launch_game(Path("x/a.exe"), Path("c.log"), False, "", True, "trace", hidden=True)
        hidden, how = popen.call_args
        assert all(w in hidden[0] for w in ("-RenderOffScreen", "-nosound", "-unattended", "-ResX=640", "127.0.0.1:7777"))
        assert "-ResX=1280" not in hidden[0] and hidden[0].count("-ExecCmds=") == 1
        assert os.name != "nt" or how["creationflags"] == subprocess.BELOW_NORMAL_PRIORITY_CLASS
    print("the hidden game has no window, no sound, a low priority; the normal one is as before: OK")


def test_settings():
    with patch.dict(os.environ, {"ALTA_OLD": "1", "KEEP": "x"}):
        env = H.settings(["ALTA_MAP=1"])
    assert env["ALTA_MAP"] == "1" and "ALTA_OLD" not in env and env["KEEP"] == "x"
    for wrong in ("ALTA_MAP", "PATH=x"):
        try:
            H.settings([wrong])
            raise AssertionError(wrong)
        except ValueError:
            pass
    print("only the settings that were asked for go to the server: OK")


def test_the_steps_beside_chat_commands():
    from tools import game_picture as G

    class Game(G.Game):
        """Keeps what is written, and is as quick as the real one is slow."""
        memory, orders = {}, []

        def __init__(self):
            self.page, self.asked = 0x5000, 0

        def read(self, at, n):
            if at == G.WANTED and self.memory.get(at) == b"\1":       # the next frame: the picture is taken, the order forgotten
                name = self.memory[0x5000].decode("utf-16le").rstrip("\0")
                where, length, reserved = struct.unpack("<Qii", self.memory[G.NAME])
                assert (where, length, reserved) == (0x5000, len(name) + 1, 0) and self.memory[G.WITH_DISPLAY] == b"\1"
                Path(name).write_bytes(b"picture")
                self.orders.append(name)
                self.memory.update({G.WANTED: b"\0", G.NAME: bytes(16)})
            return self.memory.get(at, bytes(n))[:n]

        def write(self, at, data, ours=False):
            assert ours == (at == 0x5000)
            self.memory[at] = data
    with tempfile.TemporaryDirectory() as folder, patch.object(G, "Game", lambda pid: Game()), \
            patch.dict(H.OWN, {"game": type("Started", (), {"pid": 77})}):
        run = Path(folder).resolve()
        assert H.step("picture down", run).endswith("down.png") and (run / "down.png").exists()
        assert H.step("film fall 0.4", run) == f"{len(list(run.glob('fall-*.png')))} pictures" and list(run.glob("fall-00.0.png"))
        assert Game.memory[G.NAME] == bytes(16), "no pointer to our memory stays in the game"
        assert H.step("wait 0", run) == "waited"
        with patch.object(H, "ask", lambda c: "to the chat: " + c):
            assert H.step("kill", run) == "to the chat: kill"
    print("wait, picture and film beside the chat commands: OK")


def a_run(folder, game, why="", commands=("/debug",), ready=True):
    """main() with everything that would start something replaced -> (its result, what was printed, what was ended)."""
    root, printed, ended, server = Path(folder), [], [], Fake()

    def start(command, **how):
        assert how["creationflags"] == H.NO_WINDOW and how["stdout"] == subprocess.DEVNULL
        run = root / "logs" / "respond-1"
        run.mkdir(parents=True)
        (run / "events.txt").write_text(START + ("[M6] world ready -> x\nb ERROR c\n" if ready else "a\n"))
        (run / "client1.log").write_text("LogX: fine\nLogY: Error: index out of range, WBP_MapPanel\n")
        return server
    with patch.object(H, "ROOT", root), patch.object(H, "MARKER", root / "GAME_RUNNING"), patch.object(H, "in_the_way", lambda: why), \
            patch.object(H.subprocess, "Popen", start), patch.object(H, "port_taken", lambda *_: True), \
            patch.object(H.play, "launch_game", lambda *a, **k: (printed.append(("hidden", k["hidden"])), game)[1]), \
            patch.object(H, "ask", lambda c: "fine"), patch.object(H, "end", lambda p: ended.append(p)), \
            patch.object(H.time, "sleep", lambda s: None), patch.object(H, "WORLD_WAIT", 0.05), \
            patch.object(H.play, "TRACE_CMDS", ""), patch("builtins.print", lambda *a: printed.append(" ".join(map(str, a)))):
        result = H.main([*commands, "--world", "0.05", "--find", "WBP_MapPanel"])
        assert not (root / "GAME_RUNNING").exists()
    return result, printed, ended, server


def test_a_whole_run():
    with tempfile.TemporaryDirectory() as folder:
        game = Fake()
        result, printed, ended, server = a_run(folder, game)
        assert result == 0 and ended == [game, server] and ("hidden", True) in printed
        text = "\n".join(p for p in printed if isinstance(p, str))
        assert "/debug -> fine" in text and "the game stayed open" in text and "server: 1 lines with a fault" in text
        assert "'WBP_MapPanel' in the game 1's log: 1" in text
    with tempfile.TemporaryDirectory() as folder:
        result, printed, ended, server = a_run(folder, Fake(3), ready=False)
        assert result == 1 and server in ended and any("it ended with 3" in p for p in printed if isinstance(p, str)), printed
    print("a run sends the commands, says what the logs hold, and closes both: OK")


def test_nothing_starts_in_the_way():
    with tempfile.TemporaryDirectory() as folder:
        result, printed, ended, _ = a_run(folder, Fake(), why="a game is open")
        assert result == 1 and printed == ["nothing started: a game is open"] and not ended and not (Path(folder) / "logs").exists()
        marker = Path(folder) / "GAME_RUNNING"
        marker.touch()
        with patch.object(H, "MARKER", marker), patch.object(H.play, "game_running", lambda: False), patch.object(H, "port_taken", lambda *_: False), \
                patch.object(H, "other_game", lambda *a: ""):
            assert "another session" in H.in_the_way()
    print("nothing starts while a game, a server or another session's run is there: OK")


def test_two_runs_side_by_side():
    with tempfile.TemporaryDirectory() as folder:
        one, two = Path(folder) / "GAME_RUNNING", Path(folder) / "GAME_RUNNING_2"
        port, talk = H.play.PORT, H.mcp.PORT
        with patch.object(H, "SLOTS", (one, two)), patch.object(H, "MARKER", one), patch.object(H.play, "PORT", port), patch.object(H.mcp, "PORT", talk), \
                patch.dict(H.OWN, {"game": None}), patch.object(H.play, "game_running", lambda: True), patch.object(H, "port_taken", lambda *_: False), \
                patch.object(H, "other_game", lambda *a: ""), patch.object(H, "left_behind", lambda: False):
            one.write_text("100 x")
            H.started(type("Game", (), {"pid": 200}))
            H.use_slot(2)
            assert (H.MARKER, H.play.PORT, H.mcp.PORT) == (two, port + 1, talk + 1)
            for open_now, free in (({"200"}, True), ({"200", "300"}, False), ({"300"}, False)):
                with patch.object(H, "game_pids", lambda: open_now):     # 300 is a game of the owner's
                    assert (H.in_the_way() == "") == free, open_now
            two.write_text("101 x\ngame 300")
            with patch.object(H, "game_pids", lambda: {"200", "300"}):
                assert "another session" in H.in_the_way() and H.only_our_games()
    env = dict(os.environ, ALTA_PORT="7778")
    told = subprocess.run([sys.executable, "-c", "from ds import play; print(play.PORT)"], cwd=H.ROOT, env=env, capture_output=True, text=True)
    assert told.stdout.strip() == "7778", told.stderr
    print("a second hidden run has its own ports and marker, and a game of the owner's stops it: OK")


def test_a_window_to_watch_takes_no_input():
    from tools import show_window as S

    class Windows:
        """One window, 5, that comes to the front by itself."""
        front_now, enabled, back = 5, True, 0

        def of(self, pid):
            return [5] if pid == 77 else []

        def takes_input(self, window):
            return self.enabled

        def no_input(self, window):
            self.enabled = False

        def front(self):
            return self.front_now

        def give_front_back(self, window):
            self.front_now, self.back = 9, self.back + 1
    with patch.object(S, "LOOK", 60.0):                                  # the test looks, not the thread
        windows = Windows()
        watched = S.Watched(77, windows)
        watched.look()
        assert not windows.enabled and windows.front_now == 9 and watched.in_front == 0
        watched.look()
        assert windows.back == 1, "it stands behind: nothing to do"
        windows.front_now = 5
        watched.look(0.2)
        assert windows.front_now == 9 and watched.stop().startswith("CAREFUL")
        quiet = S.Watched(77, Windows())
        quiet.look()
        assert quiet.stop() == "the window took no mouse and no keyboard" and "never seen" in S.Watched(1, Windows()).stop()
    with tempfile.TemporaryDirectory() as folder, patch.object(play, "HIDDEN_ARGS", play.HIDDEN_ARGS), patch.object(play, "HIDDEN_SIZE", play.HIDDEN_SIZE), \
            patch.dict(H.WINDOW, {"watch": False, "watched": None}), patch.object(S, "Watched", lambda pid: type("W", (), {"stop": lambda self: "watched"})()):
        game = Fake()
        game.pid = 77
        result, printed, _ended, _server = a_run(folder, game, commands=["/debug", "--window"])
        args = play.HIDDEN_ARGS
        with tempfile.TemporaryDirectory() as other:
            a_run(other, Fake(), commands=["/debug", "--fps", "45"])
        assert "t.MaxFPS 45" in play.HIDDEN_ARGS
        play.HIDDEN_ARGS = args
        assert result == 0 and ("hidden", True) in printed and "watched" in printed
        assert "-RenderOffScreen" not in play.HIDDEN_ARGS and "-nosound" in play.HIDDEN_ARGS and "t.MaxFPS 60" in play.HIDDEN_ARGS
    print("a window to watch is silent, takes no input, and says so when it was in front: OK")


def test_a_picture_is_written_only_into_the_runs_own_game():
    from types import SimpleNamespace
    asked = []
    game = SimpleNamespace(picture=lambda path: path, film=lambda path, seconds: [])
    fake = SimpleNamespace(Game=lambda pid=None: (asked.append(pid), game)[1])
    with patch.dict(sys.modules, {"tools.game_picture": fake}), patch.dict(H.OWN, {"game": SimpleNamespace(pid=77)}):
        H.step("picture one", Path("."))
        H.step("film one 1", Path("."))
        assert asked == [77, 77]                                         # never "the first game there is": it may be the owner's
        H.OWN["game"] = None
        try:
            H.step("picture one", Path("."))
            assert False, "without a game of its own it must not take another one"
        except RuntimeError:
            assert asked == [77, 77]
    print("a picture goes only into the game this run started: OK")


def test_a_hidden_run_keeps_away_from_the_owners_other_games():
    listing = '"explorer.exe","4321","Console","1","90,000 K"\n"cs2.exe","777","Console","1","2,000,000 K"\n'
    assert H.other_game(listing) == "cs2.exe" and H.other_game('"explorer.exe","1","Console","1","9 K"\n') == ""
    assert H.other_game('"DeltaForceClient-Win64-Shipping.exe","5","Console","1","9 K"\n').startswith("DeltaForce")
    with patch.dict(H.os.environ, {"ALTA_OTHER_GAMES": "MyGame, Another"}):
        assert H.other_game('"mygame-win64.exe","5","Console","1","9 K"\n') == "mygame-win64.exe"
    league = '"League of Legends.exe","5","Console","1","9 K"\n'
    assert H.other_game(league) == "League of Legends.exe"               # allowed only by name, and only that one
    assert H.other_game('"LeagueClient.exe","5","Console","1","9 K"\n') == "LeagueClient.exe"      # open between two matches too
    with patch.dict(H.os.environ, {"ALTA_BESIDE_GAMES": "League of Legends"}):
        assert H.other_game(league) == "" and H.other_game(league + listing) == "cs2.exe"
        assert H.step("picture one", Path(".")).startswith("left out") and H.step("film one 2", Path(".")).startswith("left out")
    with patch.object(H.play, "game_running", lambda: False), patch.object(H, "port_taken", lambda *_: False), \
            patch.object(H, "MARKER", Path("no such folder") / "GAME_RUNNING"), patch.object(H, "other_game", lambda *a: "cs2.exe"):
        assert "another game (cs2.exe)" in H.in_the_way()                # a hidden run waits or refuses
        assert H.in_the_way(False) == ""                                 # a run the owner asked to watch does not
        assert "another game" in H.take_slot(0.0) and H.take_slot(0.0, hidden=False) == ""
    print("a hidden run does not start beside another game of the owner's: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("all hidden run tests passed")
