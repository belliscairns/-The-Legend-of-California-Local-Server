"""Films the game's window fast (20 to 30 pictures a second), for what "film" of tools/hidden_run.py (3 a second) is too slow for: a shadow
that jitters, a swing. Only with hidden_run.py --window. Windows copies the window's own picture (PrintWindow), also when another window
lies over it; nothing is written into the game.

  python tools/film_window.py FOLDER SECONDS [x0 y0 x1 y1]          the part of the picture, 0 to 1 (without: all of it)

Says how much each picture differs from the one before (0 = the same) and lays every picture down in FOLDER. Needs Pillow."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import sys
import time
from pathlib import Path

EXE = "AltaClient-Win64-Test.exe"
FULL = 1 | 2                                             # PrintWindow: only the inside, and what the graphics card drew


def window() -> int:
    """The largest visible window of the game."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tools.game_picture import game_pid
    pid, found, user = game_pid(), [], ctypes.windll.user32

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def one(hwnd, _):
        his, box = wt.DWORD(), wt.RECT()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(his))
        if his.value == pid and user.IsWindowVisible(hwnd):
            user.GetClientRect(hwnd, ctypes.byref(box))
            found.append((box.right * box.bottom, hwnd))
        return True
    user.EnumWindows(one, 0)
    if not found:
        raise SystemExit("no window of the game")
    return max(found)[1]


def film(folder: Path, seconds: float, part=(0.0, 0.0, 1.0, 1.0)) -> list:
    from PIL import Image, ImageChops, ImageStat
    user, gdi = ctypes.windll.user32, ctypes.windll.gdi32
    user.GetDC.restype = gdi.CreateCompatibleDC.restype = gdi.CreateCompatibleBitmap.restype = gdi.SelectObject.restype = ctypes.c_void_p
    user.SetProcessDPIAware()
    hwnd, box = window(), wt.RECT()
    user.GetClientRect(hwnd, ctypes.byref(box))
    wide, high = box.right, box.bottom
    dc = ctypes.c_void_p(user.GetDC(hwnd))
    mem, bitmap = ctypes.c_void_p(gdi.CreateCompatibleDC(dc)), ctypes.c_void_p(gdi.CreateCompatibleBitmap(dc, wide, high))
    gdi.SelectObject(mem, bitmap)
    head = (ctypes.c_uint32 * 10)(40, wide, (1 << 32) - high, 1 | 32 << 16)
    data, taken, start = ctypes.create_string_buffer(wide * high * 4), [], time.perf_counter()
    cut = (int(part[0] * wide), int(part[1] * high), int(part[2] * wide), int(part[3] * high))
    while (now := time.perf_counter() - start) < seconds:
        user.PrintWindow(hwnd, mem, FULL)
        gdi.GetDIBits(mem, bitmap, 0, high, data, head, 0)
        taken.append((now, Image.frombuffer("RGB", (wide, high), data, "raw", "BGRX", 0, 1).crop(cut)))
        time.sleep(max(0.0, 0.033 - (time.perf_counter() - start - now)))
    folder.mkdir(parents=True, exist_ok=True)
    rows, before = [], None
    for at, picture in taken:
        change = 0.0 if before is None else sum(ImageStat.Stat(ImageChops.difference(picture, before)).mean) / 3
        rows.append((at, change))
        picture.save(folder / f"{at:06.3f}.png", compress_level=1)
        before = picture
    return rows


if __name__ == "__main__":
    out, long, *where = sys.argv[1:]
    said = film(Path(out), float(long), tuple(map(float, where)) or (0.0, 0.0, 1.0, 1.0))
    print(f"{len(said)} pictures in {float(long):g} s; how much each differs from the one before: " + " ".join(f"{c:.2f}" for _, c in said))
