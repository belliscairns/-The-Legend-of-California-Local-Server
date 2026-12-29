"""Server-side body simulation (claude-code-5, swarm round 1).

Turns the decoded client input commands (one per line in a run's
``client_inputs.jsonl``) into a position and facing the server can stand behind,
so the lead can answer the player's movement instead of resending a fixed start
point. Pure, dependency-free, deterministic; no sockets, no game launch.

INPUT SHAPE (SEEN, run respond-20261221-202357 / -202727): each line is
``{"Frame":{"Value":N}, "Input":{"Buttons":[b0,b1,b2], "RotationPitch":p,
"RotationYaw":y, "ThrottleX":tx, "ThrottleY":ty, "ThrottleZ":tz, ...}, ...}``.
Observed value ranges that fix the units:

* ``ThrottleX`` and ``ThrottleY`` take the values 0 and 127 only (W pressed =>
  ThrottleX 127; strafe => ThrottleY 127). SEEN. So a throttle axis is a signed
  8-bit stick value, full deflection +/-127 (INFERRED sign: only +127 was
  pressed in the captures). ``ThrottleZ`` stayed 0 (vertical / jump / swim,
  unused for walking). SEEN.
* ``RotationYaw`` ranged -32753..32380 and ``RotationPitch`` stayed within a
  smaller band: both fit a signed 16-bit angle. INFERRED unit: UE 16-bit angle,
  360 degrees == 65536 counts, so 1 count = 360/65536 deg. Treated here as the
  body's ABSOLUTE view facing (CursorWSRotationYaw mirrored RotationYaw in the
  captures). Whether it is absolute facing or a per-tick delta is still open
  (see 05-SERVER-BODY-SIMULATION.md); absolute is the reading used below.

WALK SPEED: not found in a capture; DEFAULT_WALK_SPEED_CMS below is INFERRED
(stock UE default) and must be confirmed from the CharacterMovement script
(movement NetId 12, asset 66eef3983d6bc590; cc-6 / move_tree.txt). Override it
when a real value is READ.

GROUND HEIGHT: the real surface is client-side voxel data; the server has no
height field (READ, project-status/08-world-terrain: terrain is local data, the
server supplies only the seed). So z is supplied by an injectable callable that
defaults to holding the reset z (the body lands at z ~= 14.8 at the coast and
stays there, SEEN run 202727). Give BodySim a real height sampler when one
exists.

THE HONEST SCHEME ("store what the client reports, send no corrections"):
the input command carries NO position -- only Frame, Buttons, Throttle and
Rotation (SEEN: client_inputs.jsonl has no x/y/z field). The client never tells
the server where it ended up in this message, so there is nothing to store. The
server's two options are therefore (a) send no Movement data at all and let the
client predict (a legal steady state only if the client walks on its own,
unknown B), or (b) simulate position from the input, which is what this module
does. State which message carries the client's position: none seen on the
client->server path; the resolved position is client-local.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field

# --- units and constants (label each use) ------------------------------------
THROTTLE_FULL = 127.0            # SEEN: a throttle axis reaches 127 at full press
ANGLE_UNIT_DEG = 360.0 / 65536.0  # INFERRED: UE 16-bit angle (65536 == 360 deg)
DEFAULT_WALK_SPEED_CMS = 600.0   # INFERRED: stock UE MaxWalkSpeed; CONFIRM from code
# The client command stream is one entry per client frame. The server tick is
# 16 ms (62.5 Hz) elsewhere in the sim (NETCODE_SPEC); use it as the per-frame
# step so holding W over N frames travels N * dt * speed. INFERRED.
DEFAULT_FRAME_DT = 0.016


def yaw_counts_to_deg(counts: int) -> float:
    """16-bit angle counts -> degrees (INFERRED unit)."""
    return counts * ANGLE_UNIT_DEG


@dataclass
class InputCommand:
    """One decoded client input command."""
    frame: int = 0
    buttons: tuple[int, int, int] = (0, 0, 0)
    throttle_x: int = 0          # forward(+)/back(-) axis, +/-127
    throttle_y: int = 0          # strafe axis, +/-127
    throttle_z: int = 0          # vertical axis (unused for walking)
    yaw_raw: int = 0             # 16-bit angle counts (absolute facing, INFERRED)
    pitch_raw: int = 0

    @classmethod
    def from_jsonl(cls, obj: dict) -> "InputCommand":
        """Parse one line of client_inputs.jsonl (nested under 'Input')."""
        frame = obj.get("Frame", {})
        frame = frame.get("Value", 0) if isinstance(frame, dict) else int(frame or 0)
        i = obj.get("Input", obj) or {}
        b = i.get("Buttons") or [0, 0, 0]
        b = tuple(int(x) for x in (list(b) + [0, 0, 0])[:3])
        return cls(
            frame=int(frame),
            buttons=b,
            throttle_x=int(i.get("ThrottleX") or 0),
            throttle_y=int(i.get("ThrottleY") or 0),
            throttle_z=int(i.get("ThrottleZ") or 0),
            yaw_raw=int(i.get("RotationYaw") or 0),
            pitch_raw=int(i.get("RotationPitch") or 0),
        )


@dataclass
class BodyState:
    """The body's resolved transform after a frame."""
    frame: int = 0
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    yaw_deg: float = 0.0
    pitch_deg: float = 0.0

    def as_tuple(self) -> tuple[float, float, float]:
        return (self.x, self.y, self.z)


class BodySim:
    """A small deterministic body simulation driven by input commands.

    Three calls the lead needs:
      * ``reset(x, y, z, yaw_deg, pitch_deg, frame)`` -- start position/facing.
      * ``feed(command)`` -- advance one command (dict or InputCommand);
        returns the new BodyState.
      * ``state()`` / ``state_for_frame(frame)`` -- read the current state, or
        the snapshot at/just before a given frame.
    """

    def __init__(self, walk_speed_cms: float = DEFAULT_WALK_SPEED_CMS,
                 frame_dt: float = DEFAULT_FRAME_DT,
                 ground_height=None):
        self.walk_speed_cms = float(walk_speed_cms)
        self.frame_dt = float(frame_dt)
        # ground_height(x, y) -> z. Default holds the reset z (flat).
        self._ground_height = ground_height
        self._reset_z = 0.0
        self.cur = BodyState()
        self._last_frame: int | None = None
        self._history: dict[int, BodyState] = {}

    # --- required call 3 ---------------------------------------------------
    def reset(self, x: float, y: float, z: float, yaw_deg: float = 0.0,
              pitch_deg: float = 0.0, frame: int = 0) -> BodyState:
        self._reset_z = float(z)
        self.cur = BodyState(frame=int(frame), x=float(x), y=float(y), z=float(z),
                             yaw_deg=float(yaw_deg), pitch_deg=float(pitch_deg))
        self._last_frame = None
        self._history = {int(frame): self._copy(self.cur)}
        return self._copy(self.cur)

    # --- ground ------------------------------------------------------------
    def ground_at(self, x: float, y: float) -> float:
        if self._ground_height is not None:
            return float(self._ground_height(x, y))
        return self._reset_z

    # --- required call 1 ---------------------------------------------------
    def feed(self, command) -> BodyState:
        cmd = command if isinstance(command, InputCommand) else InputCommand.from_jsonl(command)
        # dt from frame delta (commands may skip frames); clamp to >= 0.
        if self._last_frame is None:
            dt = self.frame_dt
        else:
            dframe = cmd.frame - self._last_frame
            dt = max(0, dframe) * self.frame_dt
        self._last_frame = cmd.frame

        # facing from absolute 16-bit yaw/pitch (INFERRED units).
        self.cur.yaw_deg = yaw_counts_to_deg(cmd.yaw_raw)
        self.cur.pitch_deg = yaw_counts_to_deg(cmd.pitch_raw)

        fwd = _clamp_axis(cmd.throttle_x) / THROTTLE_FULL     # W(+)/S(-)
        strafe = _clamp_axis(cmd.throttle_y) / THROTTLE_FULL   # D(+)/A(-)

        if (fwd or strafe) and dt > 0.0:
            yaw = math.radians(self.cur.yaw_deg)
            # UE convention: X forward, Y right; yaw 0 faces +X.
            cos_y, sin_y = math.cos(yaw), math.sin(yaw)
            dir_x = fwd * cos_y + strafe * (-sin_y)
            dir_y = fwd * sin_y + strafe * cos_y
            # normalise so diagonal is not faster, then scale by speed.
            mag = math.hypot(dir_x, dir_y)
            if mag > 1.0:
                dir_x /= mag
                dir_y /= mag
            step = self.walk_speed_cms * dt
            self.cur.x += dir_x * step
            self.cur.y += dir_y * step

        self.cur.z = self.ground_at(self.cur.x, self.cur.y)
        self.cur.frame = cmd.frame
        self._history[cmd.frame] = self._copy(self.cur)
        return self._copy(self.cur)

    # --- required call 2 ---------------------------------------------------
    def state(self) -> BodyState:
        return self._copy(self.cur)

    def state_for_frame(self, frame: int) -> BodyState:
        """Snapshot at `frame`, or the nearest recorded frame <= it."""
        if frame in self._history:
            return self._copy(self._history[frame])
        earlier = [f for f in self._history if f <= frame]
        if not earlier:
            return self._copy(self.cur)
        return self._copy(self._history[max(earlier)])

    @staticmethod
    def _copy(s: BodyState) -> BodyState:
        return BodyState(s.frame, s.x, s.y, s.z, s.yaw_deg, s.pitch_deg)


def _clamp_axis(v: int) -> int:
    """A throttle axis is a signed byte; clamp to +/-127 (SEEN magnitude 127)."""
    if v > 127:
        return 127
    if v < -127:
        return -127
    return v


def load_commands(path: str) -> list[InputCommand]:
    """Load every input command from a run's client_inputs.jsonl."""
    out: list[InputCommand] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(InputCommand.from_jsonl(json.loads(line)))
            except (ValueError, KeyError):
                continue
    return out


def replay(commands, start, walk_speed_cms: float = DEFAULT_WALK_SPEED_CMS,
           frame_dt: float = DEFAULT_FRAME_DT, ground_height=None) -> BodyState:
    """Convenience: reset to `start` (x,y,z[,yaw]) and feed every command."""
    sim = BodySim(walk_speed_cms=walk_speed_cms, frame_dt=frame_dt,
                  ground_height=ground_height)
    x, y, z = start[0], start[1], start[2]
    yaw = start[3] if len(start) > 3 else 0.0
    sim.reset(x, y, z, yaw)
    for c in commands:
        sim.feed(c)
    return sim.state()
