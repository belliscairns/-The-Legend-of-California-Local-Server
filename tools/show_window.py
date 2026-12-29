"""The game of a hidden run in a window the owner can WATCH (tools/hidden_run.py --window, 26 December 2026).

The window takes no mouse and no keyboard: it is disabled (EnableWindow) and never keeps the front, so the owner's clicks and keys go to the
program he works in and cannot spoil a result. That is asked of Windows for this one window; nothing is written into the game's memory.
Should the window be in front all the same, the time is counted and the run says so at its end."""
from __future__ import annotations

import threading
import time

LOOK = 0.2                                               # seconds between two looks
MINIMIZE, SHOW_WITHOUT_FRONT = 6, 4                      # ShowWindow: the first gives the front to the program before


class Watched:
    """Looks after the windows of one process until stop()."""

    def __init__(self, pid: int, windows=None) -> None:
        self.pid, self.windows = pid, windows or Windows()
        self.seen, self.in_front, self._first, self._end = set(), 0.0, True, threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def look(self, seconds: float = LOOK) -> None:
        for window in self.windows.of(self.pid):
            if window not in self.seen or self.windows.takes_input(window):
                self.windows.no_input(window)
                self.seen.add(window)
                new = True
            else:
                new = False
            if self.windows.front() == window:
                if not new:                              # just opened it takes the front once: no key can have come yet that matters
                    self.in_front += seconds
                self.windows.give_front_back(window)

    def _run(self) -> None:
        while not self._end.wait(LOOK):
            try:
                self.look()
            except OSError:
                pass                                     # the window was closing

    def stop(self) -> str:
        self._end.set()
        self.thread.join(2.0)
        if not self.seen:
            return "the game's window was never seen"
        return ("the window took no mouse and no keyboard" if not self.in_front else
                f"CAREFUL: the game's window was in front for about {self.in_front:.1f} s, a key or a click may have reached it")


class Windows:
    """What is asked of Windows (user32)."""

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes as wt
        self.c, self.wt, u = ctypes, wt, ctypes.WinDLL("user32", use_last_error=True)
        self.each = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        u.GetForegroundWindow.restype = wt.HWND
        for name, more in (("IsWindowVisible", ()), ("IsWindowEnabled", ()), ("EnableWindow", (wt.BOOL,)), ("ShowWindow", (ctypes.c_int,))):
            getattr(u, name).argtypes = [wt.HWND, *more]
        u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
        u.EnumWindows.argtypes = [self.each, wt.LPARAM]
        self.u = u

    def of(self, pid: int) -> list[int]:
        found = []

        def one(window, _):
            owner = self.wt.DWORD()
            self.u.GetWindowThreadProcessId(window, self.c.byref(owner))
            if owner.value == pid and self.u.IsWindowVisible(window):
                found.append(window)
            return True
        self.u.EnumWindows(self.each(one), 0)
        return found

    def takes_input(self, window: int) -> bool:
        return bool(self.u.IsWindowEnabled(window))

    def no_input(self, window: int) -> None:
        self.u.EnableWindow(window, False)

    def front(self) -> int:
        return self.u.GetForegroundWindow()

    def give_front_back(self, window: int) -> None:
        self.u.ShowWindow(window, MINIMIZE)
        time.sleep(0.05)
        self.u.ShowWindow(window, SHOW_WITHOUT_FRONT)
