"""The middle mouse button marks what you look at (swarm 13, second round). Rules only, no new form. NOT SEEN in a game.

  ALTA_PING=1   button 71 (IA_PlayerPing, READ input_actions.json: the middle mouse button) sets the waypoint of waymarks.py at the point under
                the crosshair. It needs ALTA_MAP_MARKS with the waypoint; without the switch the button does nothing, as before.

READ, reader/out/DR_Component_PlayerPing.txt (1341, not on the body here):
- a ray from the head, 10 km long, stopped by things, the world and the land; then straight down 10 m to the floor. A ray that meets nothing
  sets no mark.
- PingThrottleChaser (0, 1, 10) and CostPerPing 3: a store of 10 that fills by 1 a second and pays 3 for each ping, so three at once and then
  one in three seconds. Too many: the red line "TooManyPings". The words of the key are in no file read: ours are OURS.
- held for 0.16 s the button opens a wheel of three kinds (gather, danger, question). NOT BUILT: a form never sent; held or tapped is the same.
- the sound of a ping without one of its own is Play_UI_Ping_Generic (played with ALTA_SOUNDS).
OURS: the mark is the waypoint itself, one alone, saved as it is. A press at the waypoint (15 m) takes it away. What the look meets is the nearest
thing with a body within a metre of the line, else the land; houses are not known as shapes, so the mark lies on the ground behind a wall.
In a window the button is the game's own lock of an item (item_lock.py): nothing is marked then."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.ping")

SWITCH, BUTTON = "ALTA_PING", 71
STORE, COST, A_SECOND = 10.0, 3.0, 1.0                   # READ
FAR, SKY = 1_000_000.0, 300_000.0                        # READ 10 km; OURS: a look at the sky is given up 3 km above the head
STEP, FINE = 100.0, 10                                   # OURS: how the ray walks: a metre, then 1 % of the way that lies behind it
WIDE, MIDDLE = 100.0, 60.0                               # OURS: so near the line a thing is meant; its middle above its feet
SAME = 1_500.0                                           # OURS: a press so near the waypoint takes it away
SOUND = "Play_UI_Ping_Generic"                           # READ
SET, GONE, TOO_MANY, NOTHING = "Waypoint set", "Waypoint taken away", "Too many pings", "Nothing there to mark"      # OURS


def on() -> bool:
    return switches.on(SWITCH)


def on_land(eye, ahead, height, far: float = FAR) -> tuple | None:
    """Where the line meets the land; None: it does not. `height(x, y)`: None outside the map."""
    before = was = 0.0
    while was < far:
        way = was + max(STEP, was * 0.01)
        x, y, z = (e + a * way for e, a in zip(eye, ahead))
        low = height(x, y)
        if low is None or z - eye[2] > SKY:
            return None
        if z <= low:
            before, after = was, way
            for _ in range(FINE):
                half = (before + after) / 2
                x, y, z = (e + a * half for e, a in zip(eye, ahead))
                low = height(x, y)
                if low is not None and z <= low:
                    after = half
                else:
                    before = half
            x, y = (e + a * after for e, a in zip(eye[:2], ahead[:2]))
            return x, y, float(height(x, y) or 0.0)
        was = way
    return None


def on_thing(world, eye, ahead, far: float) -> tuple | None:
    """The place of the nearest thing whose middle lies on the line, before `far`."""
    best = None
    for number, thing in world.things.items():
        x, y, z = thing.place[:3]
        to = (x - eye[0], y - eye[1], z + MIDDLE - eye[2])
        along = sum(a * b for a, b in zip(ahead, to))
        if not 150.0 < along < far or (best is not None and along >= best[0]):
            continue
        if math.dist(to, tuple(a * along for a in ahead)) <= WIDE:
            best = along, (x, y, z)
    return best and best[1]


class Ping:
    """One for each join: the button, and the store that pays for it."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.down = True                                 # a button that is down at the join was not pressed for this
        self.store, self.at = STORE, self.world.clock

    def pay(self) -> bool:
        clock = self.world.clock
        self.store, self.at = min(STORE, self.store + max(0.0, clock - self.at) * A_SECOND), clock
        if self.store < COST:
            return False
        self.store -= COST
        return True

    def looks_at(self, pitch: float, yaw: float) -> tuple | None:
        from . import saddle, terrain
        from .combat import facing
        combat = getattr(self.server, "combat", None)
        x, y, z = self.world.player.position
        eye = combat.eye() if combat is not None else (x, y, z + 160.0)
        ahead, land = facing((pitch + 180.0) % 360.0 - 180.0, yaw), terrain.land()
        ground = on_land(eye, ahead, land.at) if land is not None else None
        far = math.dist(eye, ground) if ground is not None else FAR
        own = saddle.sat_on(self.world)                  # READ: not the horse he sits on
        seen = _Without(self.world, own) if own is not None else self.world
        return on_thing(seen, eye, ahead, far + WIDE) or ground

    def press(self, pitch: float, yaw: float) -> None:
        from . import red_message, sound, waymarks
        marks = waymarks._now
        if marks is None or marks.server is not self.server or not marks.here() or "waypoint" not in marks.on:
            return
        if not self.pay():
            red_message.say(TOO_MANY)
            return
        place = self.looks_at(pitch, yaw)
        if place is None or max(map(abs, place[:2])) > waymarks.WORLD_EDGE:
            red_message.say(NOTHING)
            return
        if marks.waypoint is not None and math.dist(marks.waypoint[:2], place[:2]) <= SAME:
            marks.clear()
            red_message.say(GONE)
            return
        marks.set(*place[:2])
        sound.play(self.world, SOUND)
        red_message.say(SET)

    def feed(self, buttons, pitch: float, yaw: float, blocked: bool) -> None:
        was, self.down = self.down, BUTTON in buttons
        if self.down and not was and not blocked:
            self.press(pitch, yaw)


class _Without:
    def __init__(self, world, number: int) -> None:
        self.things = {n: t for n, t in world.things.items() if n != number}


def feed_input(server, buttons, pitch: float, yaw: float, blocked: bool) -> None:
    """HOOK: ds/server.py, after combat.feed_input, which has the eye. Never raises: this is the path of the player's input."""
    if not on():
        return
    try:
        ping = getattr(server, "ping", None)
        if ping is None or ping.game is not server.world.things:
            ping = server.ping = Ping(server)
            ping.game = server.world.things              # another join, another world
        ping.feed(buttons, pitch, yaw, blocked)
    except Exception as ex:  # noqa: BLE001
        log.warning("[PING] nothing is marked: %s: %s", type(ex).__name__, ex)
