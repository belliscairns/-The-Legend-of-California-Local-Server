"""Where the player's body really is, as reported from this PC, and when to tell the game about it.

Two sources, both loopback only:
  * the game's own ServerSetSpectatorLocation call (about 2.5 a second), decoded by `read_spectator_location`.
    SEEN 21 December 2026 (run 222515): its x and y are the body's own, and its z is the body's plus 160
    (body 29.8 -> 189.8, body 14.8 -> 174.5 to 175.2). So the game does report where the body is; this is
    the source used when the bridge is not running.
    Each place the body stands still at is also kept as a ground height (`HeightMap`).
  * tools/body_bridge.py, OFF by default (ALTA_BODY_BRIDGE=1 turns it on): a measuring tool that reads the
    body's exact position, velocity and movement mode out of the game's memory and sends them as small JSON
    datagrams to 127.0.0.1:BRIDGE_PORT (`BodyReports`). With it on, every report made while walking is a
    ground height sample too. The server does not need it.

In first person (body script 225 bit 59, the default since 22 December 2026) the reported location is the EYE:
250 above the body plus a 70 unit arm that turns with the look direction, so it is 320 above the body when
looking level and moves 70 x sin(pitch) backward or forward when looking up or down. SEEN in runs 011109,
013128 and 013652 (pitch -16.0 -> 19.3 forward, -30.3 -> 35.3, -14.9 -> 18.0, +25.3 -> 29.9 back and 6.7 lower).
Until this was known the server told the game the body stood 160 too high and up to 35 units further on, every
few seconds, and the body hopped each time. `BodyTracker._body_from_camera` undoes it; which of the two views
is in use is read off the first report, when the body stands where the server put it.

Why the server needs it: the game shows the camera partly at the last position the server sent. While that
differs from where the body stands, the camera bounces whenever the player is near it (seen 21 December 2026,
run 221511). So once the body has stood still for a moment the server sends that exact position, and nothing
while it moves (a position sent during movement pulls the body back)."""
from __future__ import annotations

import asyncio
import json
import logging
import math
import struct
import time
from pathlib import Path

from ..unreal.bitio import BitReader
from . import cave

log = logging.getLogger("ds.server")
BRIDGE_PORT = 5101
WALKING = 9                 # movement mode number of Walking (b2mover notes)
REST_SECONDS = 2.0          # well past the game's 63-frame input history, so a replay holds no walking input
CAMERA_ABOVE_BODY = 160.0   # z of the location the game reports, less the body's own z (SEEN, see above)
CROUCH_DROP = 50.0          # a crouched body's view point is this much lower (SEEN: 183.1 -> 133.1, run 040431)
EYE_PIVOT_ABOVE_BODY = 250.0    # first person: height of the point the eye turns around
EYE_ARM = 70.0                  # first person: length of the arm from that point to the eye
VIEW_STEP = 125.0           # going from one view to the other moves the reported height by this much or more
VIEW_SECONDS = 2.0          # and is taken for done after this time: the body may have fallen or climbed meanwhile
HEIGHT_CELL = 50.0          # ground heights are kept per 50 x 50 unit cell (half a metre)
HEIGHTS_FILE = Path(__file__).resolve().parents[2] / "data" / "terrain_heights.json"
SAME_PLACE = 0.5            # a body worked out of the first-person eye this near its last place has not moved, see resting_at
RESEND_DISTANCE = 1.0       # only tell the game about a rest position this far from the last one sent
REPEAT_MESSAGES = 3
JUMP_NEAR = 1000.0          # a jump is over when the game reports a place this near the new one, sideways
JUMP_FRAMES = 4             # to somebody who walks the new place is sent only this long after the game reported itself there
SHORT_JUMP, SHORT_WAIT = 500.0, 0.5      # in a jump this short the two places look alike: over after this time
JUMP_SECONDS = 60.0         # or given up after this time: far ground took up to 52.6 s to load at a join (MEASURED)


def read_spectator_location(params: bytes, param_bits: int) -> tuple[float, float, float] | None:
    """NewLoc of ServerSetSpectatorLocation: one "was sent" bit, then three doubles (CAPTURED: 1+192+1+3 bits)."""
    if param_bits < 193:
        return None
    r = BitReader(params, param_bits)
    if not r.read_bit():
        return None
    x, y, z = struct.unpack("<3d", bytes(r.read_bits(8) for _ in range(24)))
    if not all(abs(v) < 1e8 and v == v for v in (x, y, z)):
        return None
    return x, y, z


def read_spectator_rotation(params: bytes, param_bits: int) -> tuple[float, float, float] | None:
    """NewRot of the same call, in degrees (pitch, yaw, roll): one "was sent" bit after the location, then per
    component one bit and, when set, 16 bits of angle (stock Unreal compressed rotator; 197 or 229 bits SEEN)."""
    if param_bits < 197:
        return None
    r = BitReader(params, param_bits)
    for _ in range(193):
        r.read_bit()
    if not r.read_bit():
        return None
    try:
        return tuple(round(r.read_bits(16) * 360.0 / 65536.0, 2) if r.read_bit() else 0.0 for _ in range(3))
    except Exception:
        return None


def eye_offset(rotation) -> tuple[float, float, float]:
    """Where the first-person eye is, seen from the body, for a (pitch, yaw, roll) in degrees."""
    pitch, yaw = (math.radians(a) for a in (rotation or (0.0, 0.0))[:2])
    ahead = -EYE_ARM * math.sin(pitch)
    return ahead * math.cos(yaw), ahead * math.sin(yaw), EYE_PIVOT_ABOVE_BODY + EYE_ARM * math.cos(pitch)


class HeightMap:
    """Standing heights the body was seen walking at, per cell, kept between runs in HEIGHTS_FILE.
    `at(x, y)` is the height the body rests at there, which is what a position sent to the game needs."""

    def __init__(self, path=None) -> None:
        self.path = Path(path) if path else HEIGHTS_FILE
        self.cells: dict[tuple[int, int], float] = {}
        self.added = 0
        self._saved_at = 0.0
        try:
            for key, z in json.loads(self.path.read_text(encoding="utf-8")).get("cells", {}).items():
                ix, iy = key.split(",")
                self.cells[(int(ix), int(iy))] = float(z)
        except (OSError, ValueError):
            pass

    @staticmethod
    def cell(x: float, y: float) -> tuple[int, int]:
        return int(x // HEIGHT_CELL), int(y // HEIGHT_CELL)

    def add(self, x: float, y: float, z: float) -> None:
        key = self.cell(x, y)
        if self.cells.get(key) != z:
            self.cells[key] = round(z, 1)
            self.added += 1

    def at(self, x: float, y: float, reach: int = 2):
        """Height of the cell at x, y, or of the nearest recorded cell within `reach` cells; None if unknown."""
        ix, iy = self.cell(x, y)
        best = None
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                z = self.cells.get((ix + dx, iy + dy))
                if z is not None and (best is None or dx * dx + dy * dy < best[0]):
                    best = (dx * dx + dy * dy, z)
        return None if best is None else best[1]

    def save(self, now: float | None = None, every: float = 0.0) -> None:
        now = time.monotonic() if now is None else now
        if not self.added or now - self._saved_at < every:
            return
        self._saved_at, self.added = now, 0
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({
                "about": "Heights the player's body stood at while walking, per 50 x 50 unit cell (ix,iy = "
                         "floor(x/50), floor(y/50)). Recorded by ds/world/body_report.py from the body bridge.",
                "cell": HEIGHT_CELL,
                "cells": {f"{ix},{iy}": z for (ix, iy), z in sorted(self.cells.items())}}), encoding="utf-8")
        except OSError:
            pass


class BodyTracker:
    def __init__(self, heights: HeightMap | None = None) -> None:
        self.heights = heights if heights is not None else HeightMap()
        self._camera_changed = 0.0               # when the game's reported location last moved
        self._stands: tuple | None = None        # (the place of the body worked out of the eye, since when), see resting_at
        self.linked_frame: int | None = None     # server frame at which the game's view was first at the body
        self.held = None                         # ladders.py (ALTA_LADDER): a function, True while the body climbs
        self._log_all_until = 0.0
        self.latest: dict | None = None          # last bridge report
        self.camera: tuple | None = None         # last camera location the game sent
        self.rest_since: float | None = None
        self.rest_pos: tuple | None = None
        self.last_sent: tuple | None = None
        self._repeat = 0
        self.track_path = None                   # set by the launcher: a JSON-lines file in the run's folder
        self._track_file = None
        self.first_person: bool | None = None    # which view the game reports; known from the first report
        self.camera_rotation: tuple | None = None
        self.crouched = False                    # the game's own report shows the lower view point
        self._stance: tuple | None = None        # (crouched?, view height at the key) until the report shows it
        self._view: tuple | None = None          # (first person?, view height, when) until the report shows it
        self._rest_tries: list = []              # times the same resting place was sent, see to_send
        self._next_log = 0.0
        self.reports = 0
        self.teleports = 0                       # the TeleportIndex of this join: goes in EVERY Movement entry of the body
        self.put_at: tuple | None = None         # where the last jump went
        self.jumping: tuple | None = None        # (the place left, when) until the game reports itself at put_at

    def new_join(self) -> None:
        """A player joins (again): forget where the last one stood; keep the heights, the log file and counts."""
        self.linked_frame = self.latest = self.camera = self.camera_rotation = None
        self.rest_since = self.rest_pos = self.last_sent = self.first_person = None
        self._camera_changed, self._repeat, self._rest_tries, self._stands = 0.0, 0, [], None
        self.crouched, self._stance, self._view = False, None, None
        self.teleports, self.put_at, self.jumping = 0, None, None

    def jump(self, place, now: float | None = None) -> bool:
        """The server puts the body somewhere else. From here on its Movement entries carry `place` and a new
        TeleportIndex (server.move_tracked), until the game reports itself there. What is known of the old place is
        forgotten: it would be sent once more as the place the body rests at, and pull the body back. The view stays
        known. False: the game is not in the world yet, or still on its way from the last jump."""
        if self.linked_frame is None or self.jumping is not None:
            return False
        now = time.monotonic() if now is None else now
        old = self.latest["pos"] if self.latest else self.last_sent
        self.teleports += 1
        self.jumping = old, now
        self.put_at = self.last_sent = tuple(float(v) for v in place)
        self.linked_frame = self.latest = self.camera = self.rest_since = self.rest_pos = None
        self._camera_changed, self._repeat, self._rest_tries, self._stands = now, 0, [], None
        if self._view is not None:               # a change under way is recognised by the heights over there
            self._view = self._view[0], self._height_reported(), self._view[2]
        if self._stance is not None:
            self._stance = self._stance[0], self._height_reported()
        self._log({"jump": self.teleports, "from": [round(v, 1) for v in old],
                   "to": [round(v, 1) for v in self.put_at]}, now, force=True)
        log.info("[BODY] jump %d: from %.0f, %.0f, %.0f to %.0f, %.0f, %.0f (%.0f m)", self.teleports, *old, *self.put_at,
                 _dist(old, self.put_at) / 100.0)
        return True

    def _jump_over(self, location, now: float) -> bool:
        """The game reports itself here: is that the place it was sent to? A report from before the jump is not."""
        old, since = self.jumping
        there = _dist(location[:2], self.put_at[:2])
        short = _dist(old[:2], self.put_at[:2]) <= SHORT_JUMP and now - since > SHORT_WAIT
        if there <= JUMP_NEAR and (short or there < _dist(location[:2], old[:2])):
            log.info("[BODY] jump %d: the game reports itself there after %.1f s", self.teleports, now - since)
        elif now - since > JUMP_SECONDS:
            log.warning("[BODY] jump %d: the game did not go there in %.0f s, what it reports counts again",
                        self.teleports, now - since)
            self.linked_frame = 0                # the new place is not sent any more
        else:
            return False
        self.jumping = None
        return True

    def _height_reported(self) -> float | None:
        """The height of the last report; during a jump the one to expect at the new place, looking level."""
        if self.camera is not None:
            return self.camera[2]
        if self.jumping is None:
            return None
        if self.first_person:
            return self.last_sent[2] + eye_offset(None)[2] - (2 * CROUCH_DROP if self.crouched else 0.0)
        return self.last_sent[2] + CAMERA_ABOVE_BODY - (CROUCH_DROP if self.crouched else 0.0)

    def note_sent(self, location) -> None:
        """The position the server itself placed the body at (the spawn)."""
        self.last_sent = tuple(location)

    def view_at_body(self) -> bool:
        """True once the game has reported a location other than the world origin: its view follows the body."""
        return self.camera is not None and self.camera != (0.0, 0.0, 0.0)

    def bridge_live(self, now: float) -> bool:
        return (self.latest is not None and self.latest.get("source") != "game"
                and now - self.latest["at"] < 1.0)

    def feed_crouch(self, held: bool) -> None:
        """The crouch key. The body is taken for crouched (or up again) only when the game's own report has dropped
        (or risen) with it; until then its place is not known and nothing is sent. Without this the server took the
        lower view point for a body half a metre underground, sent that, and the game threw the body out sideways
        (SEEN, run 040431)."""
        if held == self.crouched:
            self._stance = None
        elif self._stance is None and self._height_reported() is not None:
            self._stance = held, self._height_reported()

    def feed_view(self, first_person: bool, now: float | None = None) -> None:
        """The server switched the camera to first or third person. The reported height tells when the game did (the two
        are 160 apart looking level, 125 looking steeply down); until then the body's place is not known."""
        if self.first_person is None or self._height_reported() is None:
            return
        if first_person == self.first_person:
            self._view = None
        elif self._view is None:
            self._view = first_person, self._height_reported(), time.monotonic() if now is None else now

    def settled(self) -> bool:
        """False while a change of view or a crouch is under way: the height worked out for the body may be far off."""
        return self._stance is None and self._view is None

    def place_known(self) -> bool:
        """Known well enough to send it to the game: settled, and not a crouched first-person eye (100 lower looking level,
        run 041002; not measured looking up or down)."""
        return self.settled() and not (self.crouched and self.first_person)

    def feed_camera(self, location, now: float | None = None, rotation=None) -> bool:
        """A location the game itself reported. Without the bridge it stands in for the body's position.
        False: it is still the old place, from before a jump, and says nothing about where the player is."""
        now = time.monotonic() if now is None else now
        location = tuple(location)
        if self.jumping is not None and not self._jump_over(location, now):
            self._log({"camera": [round(v, 1) for v in location], "jumping": self.teleports}, now, force=True)
            return False
        if self.camera is None or _dist(location, self.camera) > 0.05:
            self._camera_changed = now
        self.camera = location
        if rotation is not None:
            self.camera_rotation = tuple(rotation)
        if self._stance is not None:
            crouched, before = self._stance
            if (before - location[2] if crouched else location[2] - before) > CROUCH_DROP / 2:
                self.crouched, self._stance = crouched, None
        if self._view is not None:
            wanted, before, since = self._view
            if (location[2] - before if wanted else before - location[2]) > VIEW_STEP / 2 or now - since > VIEW_SECONDS:
                self.first_person, self._view = wanted, None
                self._camera_changed = now
        if self.first_person is None and location != (0.0, 0.0, 0.0):
            self._recognise_view()
        row = {"camera": [round(v, 1) for v in location]}
        if rotation is not None:
            row["rot"] = list(rotation)
        self._log(row, now, force=True)          # every one the game sends
        if location == (0.0, 0.0, 0.0) or self.bridge_live(now):
            return True                          # before the world is up, or the exact source is running
        place = self._body_from_camera()
        if self._stands is None or _dist(place, self._stands[0]) > SAME_PLACE:
            self._stands = place, now
        self.latest = {"pos": place, "speed": 0.0, "at": now, "source": "game"}
        return True

    def _recognise_view(self) -> None:
        """First person or not: at the first report the body stands where the server put it, so the height of
        the reported location above that place tells the two apart (160, or 320 when looking level)."""
        self.first_person = False
        if self.last_sent is None:
            return
        above = self.camera[2] - self.last_sent[2]
        eye = eye_offset(self.camera_rotation)[2]
        self.first_person = abs(above - eye) < abs(above - CAMERA_ABOVE_BODY)
        log.info("[BODY] the game reports its %s, %.0f above the body",
                 "first-person eye" if self.first_person else "view point", above)

    def _body_from_camera(self):
        x, y, z = self.camera
        if self.first_person:
            dx, dy, dz = eye_offset(self.camera_rotation)
            return x - dx, y - dy, z - dz + (2 * CROUCH_DROP if self.crouched else 0.0)
        return x, y, z - CAMERA_ABOVE_BODY + (CROUCH_DROP if self.crouched else 0.0)

    def feed(self, report: dict, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        pos = (float(report["x"]), float(report["y"]), float(report["z"]))
        speed = sum(float(report.get(k, 0.0)) ** 2 for k in ("vx", "vy", "vz")) ** 0.5
        if self.jumping is not None:             # the game's own report tells when a jump is over
            self._log({"body": [round(v, 1) for v in pos], "jumping": self.teleports}, now, force=True)
            return
        self.latest = dict(report, pos=pos, speed=speed, at=now)
        self.reports += 1
        walking = int(report.get("mode", WALKING)) == WALKING
        if walking and abs(float(report.get("vz", 0.0))) < 1.0 and not cave.below(pos):
            self.heights.add(*pos)               # on the ground: a height sample for this cell
            self.heights.save(now, every=10.0)
        still = speed < 1.0 and walking
        if still and self.rest_pos is not None and _dist(pos, self.rest_pos) < 0.05:
            pass                                  # still resting at the same place
        elif still:
            self.rest_since, self.rest_pos = now, pos
        else:
            self.rest_since = self.rest_pos = None
        self._log({"body": [round(v, 1) for v in pos], "speed": round(speed, 1), "mode": report.get("mode")}, now,
                  force=(still and self.rest_since == now) or now < self._log_all_until)

    def to_send(self, now: float | None = None):
        """The rest position to put in this message's Movement entry, or None for "nothing new"."""
        now = time.monotonic() if now is None else now
        if self._repeat:
            self._repeat -= 1
            return self.last_sent
        if self.held is not None and self.held():        # ALTA_LADDER: on a ladder the body is told no place
            return None
        if not self.bridge_live(now):
            # No bridge: the game's own report. It has not moved for REST_SECONDS, so the body stands there.
            if (self.camera is None or self.camera == (0.0, 0.0, 0.0) or self.latest is None
                    or self.latest.get("source") != "game" or now - self._camera_changed < REST_SECONDS
                    or not self.place_known()):
                return None
            self.rest_pos, self.rest_since = self._body_from_camera(), self._camera_changed
            self.latest = dict(self.latest, at=now)
            if self._sent_here_before(now):
                return None
            # After a jump the body hangs in the air until the ground there is loaded: that is no height to keep.
            walked = self.put_at is None or _dist(self.rest_pos[:2], self.put_at[:2]) > 100.0
            if walked and self.heights.at(*self.rest_pos[:2], reach=0) is None and not cave.below(self.rest_pos):
                self.heights.add(*self.rest_pos)     # standing still on the ground: a height for this cell
                self.heights.save(now, every=10.0)
        if (self.rest_pos is not None and now - self.rest_since >= REST_SECONDS
                and (self.last_sent is None or _dist(self.rest_pos, self.last_sent) > RESEND_DISTANCE)
                and self.latest is not None and now - self.latest["at"] < 1.0):
            self.last_sent = self.rest_pos
            self._repeat = REPEAT_MESSAGES - 1
            self._log_all_until = now + 2.0      # keep every report after it, to see what the game does with it
            self._log({"sent": [round(v, 1) for v in self.rest_pos]}, now, force=True)
            log.info("[BODY] standing still at %.1f, %.1f, %.1f (from the %s): told the game", *self.rest_pos,
                     "game's own report" if self.latest.get("source") == "game" else "bridge")
            return self.last_sent
        return None

    def drop_repeats(self) -> None:
        """The rest of a resting place being told is not sent any more (server.py, while the player lies on the ground)."""
        self._repeat = 0

    def resting_at(self, seconds: float, now: float | None = None, looking: bool = False):
        """The place the game itself has reported unchanged for `seconds`; None while it moves or nothing is known.
        looking: a player who stands and looks around rests too. The first-person eye swings around the body then (up to
        66 cm), while the place worked out of it stays within 0.1 cm (MEASURED, the owner's session of 25 December)."""
        now = time.monotonic() if now is None else now
        if self.held is not None and self.held():        # ALTA_LADDER: hanging on a ladder is not standing
            return None
        if self.bridge_live(now):
            return self.rest_pos if self.rest_pos is not None and now - self.rest_since >= seconds else None
        since = self._camera_changed
        if looking and self.first_person and self._stands is not None:
            since = min(since, self._stands[1])
        if not self.view_at_body() or now - since < seconds or not self.place_known():
            return None
        return self._body_from_camera()

    def _sent_here_before(self, now: float) -> bool:
        """True when this place, give or take a metre, was already sent twice in the last half minute. A body
        standing still that has to be put right again and again means the position being sent is wrong, and
        sending it once more only makes it hop."""
        if self.last_sent is None or _dist(self.rest_pos, self.last_sent) <= RESEND_DISTANCE:
            return False
        self._rest_tries = [(t, p) for t, p in self._rest_tries if now - t < 30.0]
        if sum(_dist(p[:2], self.rest_pos[:2]) < 100.0 for _t, p in self._rest_tries) >= 2:
            return True
        self._rest_tries.append((now, self.rest_pos))
        return False

    def close(self) -> None:
        if self._track_file is not None:
            self._track_file.close()
            self._track_file = None

    def _log(self, row: dict, now, force: bool = False) -> None:
        now = time.monotonic() if now is None else now
        if self.track_path is None or (now < self._next_log and not force):
            return
        self._next_log = now + 1.0
        try:
            if self._track_file is None:         # kept open: opening it per line cost 4 ms a time
                self._track_file = open(self.track_path, "a", encoding="utf-8")
            self._track_file.write(json.dumps(dict(row, t=round(now, 2))) + "\n")
            self._track_file.flush()
        except OSError:
            pass


def _dist(a, b) -> float:
    return sum((p - q) ** 2 for p, q in zip(a, b)) ** 0.5


class BodyReports(asyncio.DatagramProtocol):
    """Listens on 127.0.0.1:BRIDGE_PORT for the bridge's reports."""

    def __init__(self, tracker: BodyTracker) -> None:
        self.tracker = tracker

    def datagram_received(self, data: bytes, addr) -> None:
        if addr[0] != "127.0.0.1":
            return
        try:
            report = json.loads(data)
            self.tracker.feed(report)
        except (ValueError, KeyError, TypeError):
            return
        if self.tracker.reports == 1:
            log.info("[BODY] bridge connected: body at %.1f, %.1f, %.1f", *self.tracker.latest["pos"])
