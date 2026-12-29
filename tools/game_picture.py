"""A picture of the running game, taken by the game itself: also of a game without a window (tools/hidden_run.py), with everything
that is drawn on the screen, and without bringing it to the front.

  python tools/game_picture.py [file.png]          (ALTA_PID picks a game when two are open)

How: the game has its own picture command, "shot showui". It keeps the order in three places: the file name, "wanted" and "with the
display" (READ 22 December 2026: 1447ef85c the command, 144f7d200 the order, 14480b920 takes it, 144f7d760 forgets it). This writes the
three from outside. The file name lies in memory of ours; its "reserved" number stays 0, so the game never tries to free it.
The addresses are those of build 0.1.25612; nothing is written when the program in memory is another one."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

EXE, STATIC = "AltaClient-Win64-Test.exe", 0x140000000
NAME, WANTED, WITH_DISPLAY = 0x14f1b4ff0, 0x14f1b4fb8, 0x14f1b4fb9
MESSAGES, MESSAGES_BEFORE = 0x14ece4f18, 0x14eefb6dd        # the yellow lines of the engine: put back after the picture
CHECK = 0x14480b941, bytes.fromhex("833d98fd6e0a00")        # "is a picture wanted?", to know this build
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
k32.OpenProcess.restype, k32.OpenProcess.argtypes = wt.HANDLE, [wt.DWORD, wt.BOOL, wt.DWORD]
_COPY = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.ReadProcessMemory.argtypes = k32.WriteProcessMemory.argtypes = _COPY
k32.VirtualAllocEx.restype = ctypes.c_void_p
k32.VirtualAllocEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wt.DWORD, wt.DWORD]
psapi.EnumProcessModules.argtypes = [wt.HANDLE, ctypes.POINTER(wt.HMODULE), wt.DWORD, ctypes.POINTER(wt.DWORD)]


def game_pid() -> int:
    if os.environ.get("ALTA_PID"):
        return int(os.environ["ALTA_PID"])
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE}", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if parts[0].lower() == EXE.lower():
            return int(parts[1])
    raise RuntimeError("the game is not running")


class Game:
    def __init__(self, pid: int | None = None) -> None:
        self.h = k32.OpenProcess(0x8 | 0x10 | 0x20 | 0x400, False, pid or game_pid())     # operate, read, write, query
        if not self.h:
            raise RuntimeError(f"the game could not be opened (error {ctypes.get_last_error()})")
        first, need = (wt.HMODULE * 1)(), wt.DWORD()
        if not psapi.EnumProcessModules(self.h, first, ctypes.sizeof(first), ctypes.byref(need)):
            raise RuntimeError("the game's place in memory is not known")
        self.slide = first[0] - STATIC
        if self.read(CHECK[0], len(CHECK[1])) != CHECK[1]:
            raise RuntimeError("this is another build of the game: nothing written")
        self.page = k32.VirtualAllocEx(self.h, None, 4096, 0x3000, 0x04)
        if not self.page:
            raise RuntimeError("no memory for the file name")

    def read(self, at: int, n: int) -> bytes:
        buf, got = ctypes.create_string_buffer(n), ctypes.c_size_t()
        if not k32.ReadProcessMemory(self.h, at + self.slide, buf, n, ctypes.byref(got)):
            raise RuntimeError("the game does not answer any more")
        return buf.raw

    def write(self, at: int, data: bytes, ours: bool = False) -> None:
        got = ctypes.c_size_t()
        if not k32.WriteProcessMemory(self.h, at if ours else at + self.slide, data, len(data), ctypes.byref(got)):
            raise RuntimeError("the game's memory could not be written")

    def picture(self, path, seconds: float = 6.0) -> Path:
        """Takes one picture and waits until the file is there."""
        path = Path(path).resolve().with_suffix(".png")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        name = str(path).replace("\\", "/")
        text = name.encode("utf-16le") + b"\0\0"
        if len(text) > 4096:
            raise RuntimeError("the file name is too long")
        if self.read(WANTED, 1) != b"\0" or self.read(NAME + 8, 8) != bytes(8):
            raise RuntimeError("another picture is on its way")
        self.write(self.page, text, ours=True)
        self.write(NAME, struct.pack("<Qii", self.page, len(text) // 2, 0))
        self.write(MESSAGES_BEFORE, self.read(MESSAGES, 1))
        self.write(WITH_DISPLAY, b"\1")
        self.write(WANTED, b"\1")
        end = time.monotonic() + seconds
        while self.read(WANTED, 1) != b"\0":
            if time.monotonic() > end:
                self.write(WANTED, b"\0")
                self.write(NAME, bytes(16))
                raise RuntimeError("the game took no picture")
            time.sleep(0.02)
        self.write(NAME, bytes(16))                          # no pointer to our memory stays behind
        size = -1
        while time.monotonic() < end:                        # it is written beside the game: until it grows no more
            now = path.stat().st_size if path.exists() else -1
            if now > 0 and now == size:
                return path
            size = now
            time.sleep(0.15)
        raise RuntimeError(f"no file {path.name}")

    def film(self, path, seconds: float) -> list[Path]:
        """Pictures one after the other, about three a second: name-0.0.png, name-0.4.png ... by the time each was asked for."""
        path, began, made = Path(path), time.monotonic(), []
        while (at := time.monotonic() - began) < seconds:
            made.append(self.picture(path.with_name(f"{path.name}-{at:04.1f}.png")))
        return made


if __name__ == "__main__":
    where = sys.argv[1] if len(sys.argv) > 1 else time.strftime("logs/picture-%H%M%S.png")
    print(Game().picture(where))
