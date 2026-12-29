"""How a bandit's body goes in a fight: standing with the gun up, turning, walking sideways, ahead and back with the gun raised, running,
reloading and striking (24 December 2026, for bandit_fight.py; ALTA_BANDITS_FIGHT).

Legs takes the place of a patrol.Stroll in people.Stance: people.add_pose asks it where he is at a frame. It is moved on by the game step.

Feet that do not slide (the clips' own travel is READ, data/bandit_moves.json, made by emulator_out/swarm5/bandits/make_bandit_moves.py):
he moves only the way the clip he is in carries him, and as fast. So with a raised gun he goes ahead, back, left or right of where he looks and
nothing in between; as he keeps looking at the player, going sideways is a bow round the player. Running he goes where he looks, and
turns as he runs. A walk begins and ends at the moment of the clip that is nearest to the aiming pose ("from")."""
from __future__ import annotations

import json
import logging
import math
from collections import deque
from pathlib import Path

log = logging.getLogger("ds.bandit_moves")

FILE = Path(__file__).resolve().parents[2] / "data" / "bandit_moves.json"
WALKS = {"ahead": "aim_walk", "back": "aim_walk_back", "left": "aim_walk_left", "right": "aim_walk_right"}
SIDEWAYS = {"ahead": 0.0, "right": 90.0, "back": 180.0, "left": -90.0}      # degrees from where he looks
NEEDED = ("aim", "alert", "run", "turn_left", "turn_right", *WALKS.values())
TURNS_AT = 55.0                          # OURS: further round than that he takes the clip that turns
TURN_RATE = 1.6                          # OURS: how much faster than it was made that clip plays
FOLLOWS, WALKING, RUNNING = 110.0, 100.0, 220.0      # OURS: degrees a second: standing with small turns, walking, running
KEPT = 160                               # frames he remembers: a shot of the player is worked out in the past
_moves: dict = {}


def moves_of(stance: str) -> dict | None:
    """The clips of who holds this; None: he cannot move in a fight. Every clip is checked: one that the game does not know crashes it."""
    if not _moves:
        from . import people, producer as P
        try:
            rows = json.loads(FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError) as ex:
            log.warning("bandits stand still in a fight: %s: %s", type(ex).__name__, ex)
            rows = {}
        for name, row in rows.items():
            clips = [clip for clip in row.values() if isinstance(clip, dict)]
            good = all(word in row for word in NEEDED) and all(
                clip["clip"].count(".") == 1 and clip["clip"].rsplit(".", 1)[1] == clip["clip"].split(".")[0].rsplit("/", 1)[1]
                and people.clip_number(clip["clip"]) == P.ds_asset_id(clip["clip"]) for clip in clips)
            if not good:
                log.warning("no moves in a fight for who holds a %s: a clip is missing or would not be sent under its own number", name)
            _moves[name] = row if good else None
        _moves.setdefault("", None)
    return _moves.get(stance)


def apart(a: float, b: float) -> float:
    return (a - b + 180.0) % 360.0 - 180.0


def _along(clip: dict, share: float) -> float:
    """How much of the clip's way (or turn) is done at this share of its time."""
    way = clip.get("way")
    if not way:
        return share
    n = min(19, int(share * 20))
    return way[n] + (way[n + 1] - way[n]) * (share * 20 - n)


class Legs:
    def __init__(self, moves: dict, place, yaw: float, frame: int, ground, size: float = 1.0) -> None:
        self.moves, self.size, self.ground = moves, size, ground
        self.x, self.y, self.yaw = place[0], place[1], yaw
        self.lift = place[2] - ground(place[0], place[1]) if ground is not None else None
        self.z = place[2]
        self.doing = "stand"                       # stand, turn, walk, run or act
        self.clip, self.share = moves["aim"], 0.0
        self.stands = "aim"                        # or "alert"
        self.way_word, self.rounds = "", 0         # walk: which way, how many rounds are still to come
        self.turning = 0.0
        self.acts: list = []                       # (clip, seconds, how much of its travel)
        self.speed = (0.0, 0.0)
        self.sent: tuple | None = None
        self.kept = deque(maxlen=KEPT)
        self._keep(frame)

    # -- what he is told to do --
    @property
    def still(self) -> bool:
        return self.doing == "stand"

    def stand(self, how: str = "aim") -> None:
        """The pose he stands in from now on; who runs or walks stops at the end of the round."""
        self.stands = how
        self.halt()
        if self.doing == "stand" and self.clip is not self.moves[how]:
            self.clip, self.share = self.moves[how], 0.0

    def halt(self) -> None:
        self.rounds = 0

    def walk(self, way: str, rounds: int) -> None:
        """With the gun up: "ahead", "back", "left" or "right", a round is 1.7 m and a second."""
        self.doing, self.way_word, self.rounds = "walk", way, max(1, rounds) - 1
        self.clip = self.moves[WALKS[way]]
        self.share = self.clip.get("from", 0.0)

    def run(self) -> None:
        if self.doing != "run":
            self.doing, self.clip = "run", self.moves["run"]
            self.share = self.clip.get("from", 0.0)
        self.rounds = 1                            # until halt()

    def act(self, clips) -> None:
        """One after the other: [(clip, seconds it takes, share of its own travel)]."""
        self.acts = list(clips)
        self._next_act()

    def _next_act(self) -> None:
        if self.acts:
            self.doing, self.clip, self.share = "act", self.acts[0][0], 0.0
        else:
            self._stop()

    def _stop(self) -> None:
        self.doing, self.clip, self.share, self.rounds = "stand", self.moves[self.stands], 0.0, 0

    # -- the time that goes by --
    def step(self, dt: float, frame: int, look: float) -> None:
        """`look`: the direction he wants to look in, or to run to."""
        before = self.x, self.y
        getattr(self, "_" + self.doing)(dt, look)
        if dt > 0:
            self.speed = (self.x - before[0]) / dt, (self.y - before[1]) / dt
        if self.ground is not None and (self.x, self.y) != before:
            self.z = self.ground(self.x, self.y) + self.lift
        self.yaw = (self.yaw + 180.0) % 360.0 - 180.0
        self._keep(frame)

    def _toward(self, look: float, most: float) -> None:
        self.yaw += max(-most, min(most, apart(look, self.yaw)))

    def _stand(self, dt: float, look: float) -> None:
        off = apart(look, self.yaw)
        if abs(off) > TURNS_AT:
            self.doing, self.turning = "turn", max(-1.35, min(1.35, off / 90.0))
            self.clip, self.share = self.moves[("alert_" if self.stands == "alert" else "") + ("turn_right" if off > 0 else "turn_left")], 0.0
            return self._turn(dt, look)
        self._toward(look, FOLLOWS * dt)
        self.share = (self.share + dt / self.clip["seconds"]) % 1.0

    def _turn(self, dt: float, look: float) -> None:
        share = min(1.0, self.share + dt * TURN_RATE / self.clip["seconds"])
        self.yaw += 90.0 * self.turning * (_along(self.clip, share) - _along(self.clip, self.share))
        self.share = share
        if share >= 1.0:
            self._stop()

    def _go(self, ahead: float, side: float) -> None:
        c, s = math.cos(math.radians(self.yaw)), math.sin(math.radians(self.yaw))
        self.x += (ahead * c - side * s) * self.size
        self.y += (ahead * s + side * c) * self.size

    def _round(self, dt: float) -> bool:
        """On in a clip that goes round. -> it came by its beginning and he is to stop."""
        begin, part = self.clip.get("from", 0.0), dt / self.clip["seconds"]
        ends = (self.share - begin) % 1.0 + part >= 1.0 - 1e-9
        if ends and self.rounds <= 0:
            part = 1.0 - (self.share - begin) % 1.0
        self._go(self.clip.get("travel", 0.0) * part, self.clip.get("side", 0.0) * part)
        self.share = (self.share + part) % 1.0
        if ends and self.doing == "walk":
            self.rounds -= 1
            return self.rounds < 0
        return ends and self.rounds <= 0

    def _walk(self, dt: float, look: float) -> None:
        self._toward(look, WALKING * dt)
        if self._round(dt):
            self._stop()

    def _run(self, dt: float, look: float) -> None:
        self._toward(look, RUNNING * dt)
        if self._round(dt):
            self._stop()

    def _act(self, dt: float, look: float) -> None:
        clip, seconds, part = self.acts[0]
        share = min(1.0, self.share + dt / seconds)
        if clip.get("travel") and part:
            done = (_along(clip, share) - _along(clip, self.share)) * part
            self._go(clip["travel"] * done, clip.get("side", 0.0) * done)
        elif abs(apart(look, self.yaw)) < TURNS_AT:
            self._toward(look, FOLLOWS / 2 * dt)                 # he keeps an eye on him while he reloads
        self.share = share
        if share >= 1.0:
            del self.acts[0]
            self._next_act()

    # -- what people.py and combat.py ask --
    def _keep(self, frame: int) -> None:
        now = frame, (self.x, self.y, self.z), self.yaw, self.clip, min(self.share, 0.999)
        if self.kept and self.kept[-1][0] == frame:
            self.kept[-1] = now
        else:
            self.kept.append(now)

    def at(self, frame: int) -> tuple:
        """(place, direction, clip, how far into it from 0 to 1)"""
        for one in reversed(self.kept):
            if one[0] <= frame:
                return one[1:]
        return self.kept[0][1:]

    def soon(self, frame: int) -> tuple:
        seconds = (frame - self.kept[-1][0]) * 0.016
        if seconds <= 0:
            return self.at(frame)[0]
        return self.x + self.speed[0] * seconds, self.y + self.speed[1] * seconds, self.z

    def way(self) -> list[tuple]:
        """Where he is and will be in the next second: the others keep clear of it (patrol.keeps_from)."""
        return [(self.x + self.speed[0] * t, self.y + self.speed[1] * t) for t in (0.0, 0.5, 1.0)]

    def give_way(self, frame: int, places) -> None:
        pass
