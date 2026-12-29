"""A black screen from the moment the game begins to load until the ground around the player stands (ALTA_JOIN_FADE=1).

MEASURED in the two joins of run 145133: the game says ServerPlayerWorldReady before any ground is loaded at the player. The body
goes out then, and for another 3 to 8 seconds the game builds the ground around it, with a few pictures a second
("Entity 3 now waiting on voxels"). Its packets show it: 0 to 40 a second with gaps in between, then 60 to 80 a second for good.

ClientSetCameraFade (call 45, stock Unreal) lets the server hold the picture at black and open it when that is over. The game's own
loading screen is a window and is drawn above it. The game takes the call and draws it (run 152026).

ALTA_JOIN_FADE=screen: the same, and the game's own loading screen is told when loading is over.
READ: DR_MainMenu (reader/out/DR_MainMenu.txt, states 39 to 48) puts WBP_LoadingScreen up when a row of the server list is
joined. It goes away when GetInitialSessionLoadComplete() is true, and after 30 seconds in any case. That turns true while an
"Initial Load Complete State" runs in some script; the only one is in DR_Player_Loading (1249), which the real server has on
the player's body: state 7, under 3 "the controller is online" (bit 2) while 4 "DoFirstLoad" (bit 3) is false.
So 1249 goes on the body with bit 0 alone, and gets bit 2 when the ground stands. The first load of its own (state 6, a
procedure) is not used: the part it needs would have to be sent too. MEASURED script_state.json: 34 bits, all of them taken
from the server when Simulated; 11 variables. A game started with the server's address has no menu, so no loading screen
to keep: there only the black is seen. NOT SEEN in the game yet."""
from __future__ import annotations

import logging
import os
from collections import deque

from .unreal import actor, bunch, rpc_table
from .unreal.bitio import BitWriter
from . import switches

log = logging.getLogger("ds.join_fade")
CLIENT_SET_CAMERA_FADE = rpc_table.index_of("ClientSetCameraFade")     # 45
# Packets in each of the last half seconds: 36 in three of them, or 25 in eight of them (a game held at 60 pictures a second sends about 30).
# 25 in two of them was the rule until 24 December 2026: run 004441 had 24 to 26 for a moment and then less again, and the ground was
# still white 1.7 s after the picture had opened (23 pieces of it still being made, LogAltaVoxel). Good runs had 40 to 50 by then.
# A game held at 30 pictures a second sends 15 to 18: it never reached either and stayed black for the 20 s (MEASURED: runs 004503 and
# 004641 of 26 December 2026; its ground was there 2.8 s after "world ready"). So 13 in ten of them, five whole seconds without a gap.
HALF, RULES = 0.5, ((36, 3), (25, 8), (13, 10))
LONGEST = 20.0                           # seconds after "world ready": then it opens whatever the packets say
OPENING = 1.0                            # seconds from black to the picture

LOADING, LOADING_MEMBERS, LOADING_BITS = 1249, 11, 34                  # DR_Player_Loading, Simulated
DO_FIRST_LOAD = 6                                                      # its variable; true from the start in the game's data
STILL_LOADING, LOADED = 1 << 0, 1 << 0 | 1 << 2


def mode() -> str:
    """"" (off), "black" or "screen", as ALTA_JOIN_FADE says now."""
    text = switches.text("ALTA_JOIN_FADE").strip().lower()
    return "screen" if text == "screen" else "black" if text in ("1", "on", "yes", "true", "black") else ""


def body_scripts(extra: str) -> str:
    """The body's scripts with 1249 at the end, so that the numbers of the others stay. Unchanged without `screen`, and when
    the recorded layout is another one. HOOK: ds/server.py, where the body's scripts are put together."""
    if mode() != "screen" or not extra or any(x.partition(":")[0].strip() == str(LOADING) for x in extra.split(",")):
        return extra
    from .world import producer, script_state, sim
    asset = sim.asset_of(LOADING)
    shape = script_state.state_for(asset, producer.DS_SYNC_SIMULATED) if asset is not None else None
    if not shape or (shape.get("var_members"), shape.get("branch_bits")) != (LOADING_MEMBERS, LOADING_BITS):
        log.warning("[FADE] the loading script %d has another layout: it is left out", LOADING)
        return extra
    return f"{extra},{LOADING}:{STILL_LOADING:x}"


def live_state(fade, netid: int, state: dict) -> dict:
    """Script 1249 as it is now; every other script as it was. Without a fade the game is told that loading is over."""
    if netid != LOADING or not state:
        return state
    return dict(state, branch_value=STILL_LOADING if fade is not None and not fade.open else LOADED,
                var_values={**(state.get("var_values") or {}), DO_FIRST_LOAD: False})


def build_fade(start: float, end: float, seconds: float, hold: bool) -> tuple[bytes, int]:
    """Black at `start` (0 to 1) going to `end`. A bool is its value alone, everything else has a "was sent" bit first
    (HUD_RPC_WIRE.md). The colour is left at its default, which is black."""
    p = BitWriter()
    p.write_bit(1)                       # bEnableFading
    p.write_bit(0)                       # FadeColor: not sent
    p.write_bit(1)                       # FadeAlpha, from X to Y (two doubles, as every vector of this engine)
    p.write_double(float(start))
    p.write_double(float(end))
    p.write_bit(1)                       # FadeTime
    p.write_float(float(seconds))
    p.write_bit(0)                       # bFadeAudio
    p.write_bit(1 if hold else 0)        # bHoldWhenFinished
    return actor.build_server_call(CLIENT_SET_CAMERA_FADE, p.num_bits, p.to_bytes())


class JoinFade:
    """Of one connection."""

    def __init__(self, server, addr, channel: int) -> None:
        self.server, self.addr, self.channel = server, addr, channel
        self.heard: deque[float] = deque()
        self.ready_at: float | None = None
        self.open = False
        self._send(1.0, 1.0, 0.01, True)         # a time of 0 would leave the picture as it is
        log.info("[FADE] the picture is black until the ground around the player stands")

    def _send(self, start, end, seconds, hold) -> None:
        payload, bits = build_fade(start, end, seconds, hold)
        self.server._send_bunch(self.addr, payload, bits, ch_index=self.channel, name="Actor",
                                name_index=bunch.NAME_ACTOR_HARDCODED_INDEX)

    def packet(self, now: float) -> None:
        if not self.open:
            self.heard.append(now)

    def step(self, now: float) -> None:
        """Called with every world step, once the world goes out to the game."""
        if self.open:
            return
        if self.ready_at is None:
            self.ready_at = now
        while self.heard and self.heard[0] <= now - max(n for _, n in RULES) * HALF:
            self.heard.popleft()
        waited = now - self.ready_at
        halves = [0] * max(n for _, n in RULES)                  # the newest first
        for t in self.heard:
            halves[min(int((now - t) / HALF), len(halves) - 1)] += 1
        smooth = any(waited >= n * HALF and min(halves[:n]) >= least for least, n in RULES)
        if smooth or waited >= LONGEST:
            self.open = True
            self.heard.clear()
            self._send(1.0, 0.0, OPENING, False)
            panels = getattr(self.server, "panels", None)
            if mode() == "screen" and panels:
                panels.version += 1                      # the body's scripts go out again, with 1249 as loaded
            from .world import tip_widget                # the tutorial box is made anew: the first one was made while the game loaded
            tip_widget.again()
            log.info("[FADE] the picture opens %.1f s after the world was sent: %s", waited,
                     "the game runs smoothly" if smooth else "it did not become smooth in time")


def begin(server, addr, channel: int) -> JoinFade | None:
    """None without ALTA_JOIN_FADE. Never raises: without it the join goes on as before."""
    if not mode():
        return None
    try:
        return JoinFade(server, addr, channel)
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[FADE] off for this join: %s: %s", type(ex).__name__, ex)
        return None

