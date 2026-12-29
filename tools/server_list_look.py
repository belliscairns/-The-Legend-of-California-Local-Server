"""Which rows does the game's server list get? Asked of the real game, hidden, in its main menu (25 December 2026).

    python tools/server_list_look.py [--queue 900]

It starts the game without a window and without sound, waits for the menu, and three times has the game make its server list:
without a server, with one, and again without. It prints the rows and how long each took. It starts and closes everything
itself, and the server it starts has ALTA_SAVE=0 (never the owner's character) and ALTA_LIST_ANSWER=1.

How: it calls the game's own function (0x148cf5760, see project-status/07-server-browser/SERVER_LIST_CHECK.md) on the game's
mock online client, from a thread put into that hidden game, and reads the list it leaves. So it shows which rows the menu
gets, NOT what the menu draws, and not when the menu asks for them again."""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ds import play  # noqa: E402
from tools import game_picture, hidden_run, server_list_patch  # noqa: E402

MAKE_ROWS, CLIENT_TYPE = 0x148cf5760, 0x14d2e5db8          # the function; the mock client's table of functions
FUNCTION_STARTS = bytes.fromhex("48894c24085553564155")
ROWS, ROW_SIZE = 0x1a8, 0xf8                               # in the client: the list; in a row: +0 id, +10h name, +30h address, +70h official
MENU_WAIT = 90.0
k32 = game_picture.k32


class Region(ctypes.Structure):
    _fields_ = [("base", ctypes.c_void_p), ("owner", ctypes.c_void_p), ("first", wt.DWORD), ("part", wt.WORD), ("size", ctypes.c_size_t),
                ("state", wt.DWORD), ("protect", wt.DWORD), ("kind", wt.DWORD)]


k32.VirtualQueryEx.restype = ctypes.c_size_t
k32.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(Region), ctypes.c_size_t]
k32.CreateRemoteThread.restype = wt.HANDLE
k32.CreateRemoteThread.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.c_void_p]
k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
k32.CloseHandle.argtypes = [wt.HANDLE]


class Menu(game_picture.Game):
    def __init__(self, pid: int) -> None:
        super().__init__(pid)
        self.pid = pid
        if self.read(MAKE_ROWS, len(FUNCTION_STARTS)) != FUNCTION_STARTS:
            raise RuntimeError("the function is not where it should be: nothing called")

    def raw(self, at: int, size: int) -> bytes:
        return self.read(at - self.slide, size)

    def clients(self) -> list[int]:
        """Every object of the mock client's type: the type's own model and the one in use."""
        wanted, found, at, r = struct.pack("<Q", CLIENT_TYPE + self.slide), [], 0, Region()
        while k32.VirtualQueryEx(self.h, at, ctypes.byref(r), ctypes.sizeof(r)):
            if r.state == 0x1000 and r.kind == 0x20000 and r.protect == 0x04:      # in use, private, read and write
                for start in range(0, r.size, 1 << 26):
                    try:
                        data = self.raw(r.base + start, min(1 << 26, r.size - start))
                    except (OSError, RuntimeError):
                        continue
                    i = data.find(wanted)
                    while i >= 0:
                        if (r.base + start + i) % 16 == 0:
                            found.append(r.base + start + i)
                        i = data.find(wanted, i + 8)
            at = (r.base or 0) + r.size
        return found

    def make_rows(self, client: int) -> float:
        """Has the game make its list -> the seconds it took."""
        code = (b"\x48\x83\xec\x28" b"\x48\xb9" + struct.pack("<Q", client) + b"\x48\xb8" + struct.pack("<Q", MAKE_ROWS + self.slide)
                + b"\xff\xd0" b"\x48\x83\xc4\x28" b"\x31\xc0\xc3")
        place = k32.VirtualAllocEx(self.h, None, 4096, 0x3000, 0x40)
        done = ctypes.c_size_t()
        if not place or not k32.WriteProcessMemory(self.h, place, code, len(code), ctypes.byref(done)):
            raise RuntimeError("the call could not be written")
        more = k32.OpenProcess(0x2 | 0x8 | 0x10 | 0x20 | 0x400, False, self.pid)      # and: make a thread
        began = time.monotonic()
        thread = k32.CreateRemoteThread(more, None, 0, place, None, 0, None)
        if not thread:
            raise RuntimeError(f"no thread (error {ctypes.get_last_error()})")
        ended = k32.WaitForSingleObject(thread, 10_000) == 0
        took = time.monotonic() - began
        k32.CloseHandle(thread)
        k32.CloseHandle(more)
        if not ended:
            raise RuntimeError("the game did not come back from making the list")
        return took

    def text(self, at: int) -> str:
        where, count = struct.unpack("<Qi", self.raw(at, 12))
        return self.raw(where, 2 * count - 2).decode("utf-16le", "replace") if where and 1 < count < 500 else ""

    def rows(self, client: int) -> list[tuple]:
        where, count = struct.unpack("<Qi", self.raw(client + ROWS, 12))
        return [(self.text(r), self.text(r + 0x10), self.text(r + 0x30), "Official" if self.raw(r + 0x70, 1) != b"\0" else "Community")
                for r in (where + ROW_SIZE * i for i in range(max(0, min(count, 50))))]


def start_server():
    env = hidden_run.settings(["ALTA_SAVE=0", "ALTA_LIST_ANSWER=1"])
    server = subprocess.Popen([sys.executable, "-m", "ds.play", "--no-game", "--seconds", "120"], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=hidden_run.NO_WINDOW)
    if not hidden_run.wait_for(lambda: hidden_run.port_taken(play.PORT), hidden_run.SERVER_WAIT, lambda: server.poll() is None):
        hidden_run.end(server)
        raise RuntimeError("the server did not start")
    time.sleep(3.0)
    return server


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--queue", type=float, default=0.0, metavar="SECONDS", help="wait so long for the game slot")
    a = ap.parse_args()
    beside = server_list_patch.riot_open()
    if beside:                                             # this tool writes into the game's memory: not beside an anti-cheat
        print(f"nothing started: a program of Riot's is open ({beside})")
        return 1
    why = hidden_run.take_slot(a.queue)
    if why:
        print(f"nothing started: {why}")
        return 1
    game = server = None
    log = ROOT / "logs" / f"server-list-{time.strftime('%Y%m%d-%H%M%S')}.log"
    try:
        game = play.launch_game(play.GAME_BIN / play.COMMUNITY_EXE, log, True, "", True, "normal", hidden=True)
        alive = lambda: game.poll() is None
        if not hidden_run.wait_for(lambda: hidden_run.says(log, "Levels/Shell/AltaShell"), MENU_WAIT, alive):
            print("the menu never came")
            return 1
        time.sleep(15.0)
        menu = Menu(game.pid)
        clients = menu.clients()
        print(f"game log {log.name}; the exe's server list patch: see tools/server_list_patch.py --check; {len(clients)} mock client(s)")
        for what in ("no server", "a server", "no server again"):
            if what == "a server":
                server = start_server()
            elif server is not None:
                hidden_run.end(server)
                time.sleep(1.0)
            for client in clients:
                took = menu.make_rows(client)
                print(f"{what}: {took * 1000:.0f} ms, {menu.rows(client)}")
        time.sleep(5.0)
        print("the game stayed open" if alive() else f"the game ended by itself with {game.returncode}")
        return 0 if clients and alive() else 2
    finally:
        hidden_run.end(game)
        hidden_run.end(server)
        hidden_run.MARKER.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
