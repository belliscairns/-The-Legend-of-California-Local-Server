"""The server's clock, and a stopwatch on its steps (28 December 2026).

THE CLOCK. A world message should leave every 33 ms. MEASURED in the owner's session respond-20261228-154851: one gap in ten was 49 ms or
more, 33 gaps were over 100 ms. The work was not the reason: Python 3.12's time.monotonic() on Windows goes on in steps of 15.6 ms, and
asyncio both reads that clock and waits as coarsely. The world's own steps were counted with it too, so whatever moves went on by 16, 31 or
47 ms in turn. ALTA_STEADY_CLOCK (on by itself, 0 = as before) sets three things, for this program only:
- time.monotonic is time.perf_counter. Python 3.13 made the same change itself. Every time in the server is taken with time.monotonic(), called
  through its module, so all of them change together; nothing may keep the old function in a name of its own (tests/test_rhythm.py looks);
- Windows' timer runs at 1 ms while the server runs (timeBeginPeriod);
- the network loop is the select one: the other one (proactor) still waited unevenly with the first two (MEASURED, 7 s each: gaps over 40 ms
  50 of 203 as it was, 22 of 205 with clock and timer, 10 of 209 with this loop as well).

THE STOPWATCH (always on; it sends nothing). Every world step is timed and its parts too. A step that took SLOW ms or more, or that came
LATE ms or more after the one before, is a line in events.txt: "[SLOW] ...", at most one a second; what the log says just before it is what the
server was doing. Once a minute "[RHYTHM] ..." says how even that minute was, and the end of the run says it for all of it."""
from __future__ import annotations

import asyncio
import gc
import signal
import sys
import threading
import time
from collections import deque
from contextlib import contextmanager

from . import switches

SLOW, LATE = 25.0, 60.0                  # OURS, ms: most of a turn of 33; nearly two turns
MINUTE = 60.0
KEPT = 200_000                           # OURS: gaps kept for the summary, about two hours


def wanted() -> bool:
    return sys.platform == "win32" and switches.on("ALTA_STEADY_CLOCK", True, empty=True)


def _loop():
    loop = asyncio.SelectorEventLoop()
    # asyncio takes what is due within one step of the clock as due now, and asks Python for the step of the old clock: 15.6 ms too early.
    loop._clock_resolution = time.get_clock_info("perf_counter").resolution
    if threading.current_thread() is threading.main_thread():
        # Ctrl+C does not end a select() on Windows. The other loop has this by itself. MEASURED without it: noticed after 5 s in a quiet wait.
        signal.set_wakeup_fd(loop._csock.fileno(), warn_on_full_buffer=False)
    return loop


def run(job) -> object:
    """asyncio.run(job), with the steady clock if it is wanted."""
    if not wanted():
        return asyncio.run(job)
    import ctypes
    timer, before = ctypes.WinDLL("winmm"), time.monotonic
    fine = timer.timeBeginPeriod(1) == 0
    time.monotonic = time.perf_counter
    try:
        with asyncio.Runner(loop_factory=_loop) as runner:
            try:
                return runner.run(job)
            finally:                                     # before the loop closes its sockets
                if threading.current_thread() is threading.main_thread():
                    signal.set_wakeup_fd(-1)
    finally:
        time.monotonic = before
        if fine:
            timer.timeEndPeriod(1)


def described() -> str:
    fine = time.monotonic is time.perf_counter
    return f"clock {'steady' if fine else 'as Python has it'}, network loop {type(asyncio.get_running_loop()).__name__}"


class Stopwatch:
    """What the steps of the server take. All in ms."""

    def __init__(self, say) -> None:
        self.say, self.parts = say, {}
        self.gaps, self.works = deque(maxlen=KEPT), deque(maxlen=KEPT)
        self.last = self._gc_at = None
        self._told, self._inside = -1e9, 0.0             # _inside: ms already counted by the parts within the one that runs
        self.slow = 0
        self._minute: list = []                          # (gap, work) since the last [RHYTHM] line
        self._minute_from = None

    def _add(self, name: str, ms: float) -> None:
        self.parts[name] = self.parts.get(name, 0.0) + ms

    @contextmanager
    def part(self, name: str):
        """Time what is done inside. A part within a part counts only once, for the inner one: a join is a packet that also makes a message."""
        began, outer, self._inside = time.perf_counter(), self._inside, 0.0
        try:
            yield
        finally:
            took = (time.perf_counter() - began) * 1000.0
            self._add(name, max(0.0, took - self._inside))
            self._inside = outer + took

    def _tell(self, line: str) -> None:
        """A full disk must not end the sending of the world (test_a_line_that_cannot_be_written)."""
        try:
            self.say(line)
        except Exception:  # noqa: BLE001
            pass

    def collecting(self, phase: str, info: dict) -> None:
        """Python tidies its memory now and then, and everything stands still meanwhile (gc.callbacks)."""
        if phase == "start":
            self._gc_at = time.perf_counter()
        elif self._gc_at is not None:
            took, self._gc_at = (time.perf_counter() - self._gc_at) * 1000.0, None
            self._add("Python tidying its memory", took)
            self._inside += took

    def step(self, job, counts: bool = True) -> None:
        """Do one regular step and time it. Not `counts`: nobody is in the world, so nothing is judged."""
        began = time.perf_counter()
        gap = None if self.last is None else (began - self.last) * 1000.0
        try:
            job()
        finally:
            now = time.perf_counter()
            work, parts, self.parts = (now - began) * 1000.0, self.parts, {}
            self.last = began if counts else None
            if not counts:
                self._minute, self._minute_from = [], None
            if counts and gap is not None:
                self.gaps.append(gap)
                self.works.append(work)
                self._minute.append((gap, work))
                self._minute_from = began if self._minute_from is None else self._minute_from
                if work >= SLOW or gap >= LATE:
                    self.slow += 1
                    if now - self._told >= 1.0:
                        self._told = now
                        most = sorted(((ms, name) for name, ms in parts.items() if ms >= 1.0), reverse=True)
                        self._tell(f"[SLOW] this step took {work:.0f} ms and came {gap:.0f} ms after the one before; since then: "
                                   + (", ".join(f"{name} {ms:.0f}" for ms, name in most) or "nothing that is timed took long"))
                if now - self._minute_from >= MINUTE:
                    rows, self._minute, self._minute_from = self._minute, [], None
                    self._tell("[RHYTHM] the last minute: " + _words(*zip(*rows)))

    def watch(self) -> None:
        gc.callbacks.append(self.collecting)

    def end(self) -> str:
        if self.collecting in gc.callbacks:
            gc.callbacks.remove(self.collecting)
        if not self.gaps:
            return "Rhythm: nobody was in the world"
        return f"Rhythm: {_words(self.gaps, self.works)}; {self.slow} slow or late ones"


def _words(gaps, works) -> str:
    def at(row, share):
        return row[min(len(row) - 1, int(len(row) * share))]
    gaps, works = sorted(gaps), sorted(works)
    return (f"{len(gaps)} steps; from one to the next {at(gaps, .5):.0f} ms in the middle, 1 in 10 over {at(gaps, .9):.0f}, "
            f"1 in 100 over {at(gaps, .99):.0f}, {gaps[-1]:.0f} at most; the work of a step {at(works, .5):.0f} in the middle, "
            f"1 in 100 over {at(works, .99):.0f}, {works[-1]:.0f} at most")
