"""Test runs only (ALTA_TEST_VIEW=1): two chat commands that act in the game itself, over the calls the game takes from its server.
  /turn -30 [90]       the player's view: up or down (degrees), and which way
  /game Input.+key F   a console command in the game; Input.+key F and Input.-key F hold and let go of a key THERE, as a finger does
  /sign stone 0 1 3471 another recipe, mode (2 = Simulated) and with or without a socket for the button's entity (prompts.VARIANT)
  /see chest           puts the player before the nearest thing with a button of that kind (prompts.KINDS) or of that name (/nearby; a word of it will do: deer) and looks at its dot; say it
                       twice, the second time the server knows where he stands
  /see seated [550]    Salvador Rojas, wherever he is: puts the player on the ground beside him (180 away, 120 without the wagon, or so far), not before him, for there
                       his wagon is (wanderers.py); say it twice as well, the second time some seconds later, when he is there
  /click sell [left]   a click on the first row of the open list window with that text in its name, as the game's mouse reports it
                       (the right button unless "left"); the click is the server's, what the game then draws is the game's
  /fell deer           the nearest living animal of that name dies as if shot from the front
  /stand 3641          a campfire with that mesh, 3 m before the player
Never for a game somebody plays."""
from __future__ import annotations

import logging
import math
import os
import time

from .. import switches

WORDS = ("turn", "game", "see", "sign", "fell", "stand", "click")
log = logging.getLogger("ds.qa")


def on() -> bool:
    return switches.on("ALTA_TEST_VIEW")


def _call(ds, payload: bytes, bits: int) -> None:
    from ..unreal import bunch
    for addr in ds.world_ready:
        channel = next(n for n, kind in ds.actor_channels.items() if kind == "pc")
        ds._send_bunch(addr, payload, bits, ch_index=channel, name="Actor", name_index=bunch.NAME_ACTOR_HARDCODED_INDEX)


def turn(ds, pitch: float, yaw: float, at=None, there=None) -> str:
    """The mouse is moved in the game until it looks there (ClientSetRotation does nothing: MEASURED, run 023018)."""
    ds._steer = {"to": (pitch, yaw), "aim": at, "thing": there, "at": 0.0, "until": time.monotonic() + 6.0, "last": [None, None], "sent": [0.0, 0.0], "per": [None, None]}
    return f"The view is turned to {pitch:g} up and {yaw:g}"


def let_go(ds) -> None:
    """The mouse is moved no more: a turn that is still going on ends where it is. HOOK commands.cmd_tp: the player was put somewhere else,
    and what the turn was for is not there. MEASURED in run 135852: 54 moves, after each the view was at 0, 0 (east) at once, but after
    /door look and /teleport in one go the turn went on for 3 s and brought the view back to the door's direction."""
    s = getattr(ds, "_steer", None)
    if s is None:
        return
    ds._steer = None
    for key, sent in zip(("MouseY", "MouseX"), s["sent"]):
        if sent:
            game(ds, f"Input.-key {key}")


def follow(ds, pitch: float, yaw: float) -> None:
    """Every input: how far off it still looks, and the mouse's next move."""
    s = getattr(ds, "_steer", None)
    if s is None or time.monotonic() < s["at"]:
        return
    s["at"] = time.monotonic() + 0.2
    if s["aim"] is not None and s["thing"]():            # it walks: look at where it is now
        s["to"] = s["aim"]()
    off = [s["to"][0] - pitch, (s["to"][1] - yaw + 180.0) % 360.0 - 180.0]
    ended = time.monotonic() > s["until"] or (max(map(abs, off)) < 1.0 and s["aim"] is None)
    for n, key in enumerate(("MouseY", "MouseX")):
        last, sent = s["last"][n], s["sent"][n]
        if last is not None and abs(sent) > 0.0:         # degrees that one unit turned it: the player's own mouse speed, and which way
            moved = ((last - off[n] + 180.0) % 360.0 - 180.0) / sent       # over the seam behind him: +179 and -179 are 2 apart
            if abs(moved) > 0.002:
                s["per"][n] = moved if s["per"][n] is None else 0.5 * s["per"][n] + 0.5 * moved
        s["last"][n] = off[n]
        if ended or abs(off[n]) < 0.7:
            s["sent"][n] = 0.0
            game(ds, f"Input.-key {key}")
        else:                                            # a third of the way: the view is seen a few pictures late
            want = 2.0 if s["per"][n] is None else 0.3 * off[n] / s["per"][n]
            s["sent"][n] = math.copysign(min(150.0, max(0.05, abs(want))), want)
            game(ds, f"Input.+key {key} {s['sent'][n]:.2f}")
    if ended:
        ds._steer = None
        log.info("[QA] the view is at %.1f, %.1f (%.1f and %.1f off)", pitch, yaw, *off)


def game(ds, words: str) -> str:
    from .. import hud
    _call(ds, *hud.build_console_command(words))
    return f"The game was told: {words}"


def nearest(world, word: str, alive: bool = False) -> tuple[float, int] | None:
    """(how far, number) of the nearest thing with a button of that kind or of that name; only when there is none, one with the word in
    its name: the deer that live here are "deer_doe_tier3" and the like."""
    from . import people, prompts
    x, y = world.player.position[:2]
    exact, partly = [], []
    for n, t in world.things.items():
        button = prompts.shown(world, n)
        if button is None or (alive and button.live):    # an animal's button is live once it is dead
            continue
        name = people.name_of(t.key)
        if word in (button.kind, name):
            exact.append((math.dist((x, y), t.place[:2]), n))
        elif word and f"_{word}_" in f"_{name}_":
            partly.append((math.dist((x, y), t.place[:2]), n))
    return min(exact or partly, default=None)


# Where the test puts the player to look at Salvador, not where anything keeps him: the wagon is only drawn and stops nobody unless
# ALTA_WANDERERS_WAGON=solid (wanderers.py; that word is NOT SEEN). 180: a wheel is 146 beside the wagon's middle, F reaches 200 from the eye
BESIDE, NO_WAGON = 180.0, 120.0


def beside(ds, far: float = 0.0) -> tuple | None:
    """(a free place on the ground so far from Salvador Rojas, seen from his side; how far); None while he is on the road."""
    from . import terrain, true_ground, wanderers
    made = getattr(ds.world, "wanderers", None)
    man = made.men.get("vendor") if made is not None else None
    place = made.stops().get(man.stop) if man is not None else None
    if place is None:
        return None
    (x, y, z), yaw = made.spot(place, man.name)
    wagon = made.wagon(place, man.name) is not None
    ground, far = z - wanderers.SEAT[1] if wagon else z, far or (BESIDE if wagon else NO_WAGON)
    known, ways = true_ground.of(terrain.land()), []
    for way in (90.0, -90.0, 70.0, -70.0, 50.0, -50.0):  # from the way he looks: nothing built between the two, or nobody sees him
        c, s = math.cos(math.radians(yaw + way)), math.sin(math.radians(yaw + way))
        ways.append((x + far * c, y + far * s, ground + 20.0))
        if known is None or not any(known.built(x + k * c, y + k * s) for k in range(int(NO_WAGON), int(far) + 51, 25)):
            return ways[-1], far
    return ways[0], far


def _see_seated(ds, far: float) -> str:
    found = beside(ds, far)
    if found is None:
        return "Salvador Rojas is on the road, or not in this world (ALTA_WANDERERS)"
    there, far = found
    number = ds.world.wanderers.men["vendor"].number
    if math.dist(ds.world.player.position[:2], there[:2]) > 60.0:
        if not ds.world.move_player(there):
            return "the game cannot move the player right now"
        return f"beside Salvador Rojas, {far:.0f} away" + ("" if number is None else f", entity {number}")
    if number is None:
        return "he is not there yet: say it again in some seconds"
    return _look(ds, number) + f", at entity {number}, {far:.0f} away"


def see(ds, kind: str) -> str:
    word, _, far = kind.partition(" ")
    if word in ("seated", "vendor_wandering"):
        return _see_seated(ds, float(far or 0.0))
    world, (x, y, z) = ds.world, ds.world.player.position
    near = nearest(world, kind)
    if near is None:
        return f"there is no {kind!r} with a button here; /nearby tells the names"
    thing = world.things[near[1]]
    tx, ty, tz = thing.place
    # A move turns the view to the east (SEEN 073650): he is put west of it, so only up and down is left to turn. The second
    # time he is where he was put, whatever way he looks: then he is turned and not moved again.
    if not 90.0 <= near[0] <= 130.0 or (getattr(ds, "_seen", None) != near[1] and math.cos(math.atan2(ty - y, tx - x) - math.radians(ds.commands.yaw)) < 0.98):
        floor = tz + 20.0
        try:                                             # never under the ground there (SEEN 073509)
            floor = max(floor, ds.commands._on_the_ground(tx - 110.0, ty)[2])
        except Exception:  # noqa: BLE001 - no height is known there, or it is steep: the thing's own height
            pass
        world.move_player((tx - 110.0, ty, floor))
        ds._seen = near[1]
        return f"before the {kind}, entity {near[1]}"
    return _look(ds, near[1]) + f", at entity {near[1]}, {near[0]:.0f} away"


def _look(ds, number: int) -> str:
    """The view goes to the dot of that thing, and with it when it walks."""
    from . import prompts
    world = ds.world

    def towards():
        (ex, ey, ez), (tx, ty, tz) = prompts.aim(ds).eye(), prompts.shown(world, number).place()
        return math.degrees(math.atan2(tz - ez, math.hypot(tx - ex, ty - ey))), math.degrees(math.atan2(ty - ey, tx - ex))
    return turn(ds, *(round(v, 1) for v in towards()), towards, lambda: number in world.things)


def run(ds, word: str, rest: str, yaw: float) -> str:
    try:
        return _run(ds, word, rest, yaw)
    except Exception as ex:  # noqa: BLE001 - a test's order must not stop the server
        return f"/{word} {rest} failed: {type(ex).__name__}: {ex}"


def _run(ds, word: str, rest: str, yaw: float) -> str:
    if word == "game":
        return game(ds, rest)
    if word == "click":
        from . import shop_window as w
        window = w._window()
        if window is None or not window.open:
            return "no list window is open"
        text, left = rest.lower().removesuffix(" left").strip(), rest.lower().endswith(" left")
        names = [w.row_name(shown.row) for shown in window.rows]
        at = next((k for k, name in enumerate(names) if text in name.lower()), None)
        if at is None:
            return f"no row with {text!r}: " + " / ".join(names)
        window.click(window._body(), w._parts["rows"][at], w.R_ROW, w.LEFT_CLICK if left else w.RIGHT_CLICK)
        return f"clicked {names[at]!r}; now: " + " / ".join(w.row_name(shown.row) for shown in window.rows)
    if word == "sign":
        from . import prompts
        recipe, mode, socket, spot = rest.split()
        prompts.VARIANT.update(recipe=recipe, mode=int(mode), socket=socket == "1", spot=int(spot))
        prompts.aim(ds).sign.show(None)
        return f"the button is now made as {rest}"
    if word == "stand":                                  # /stand 3641: a campfire (its mesh), 300 before the player
        from . import loot
        x, y, z = ds.world.player.position
        spawn = loot._spawn(loot.BAG_CARRIER, loot.placed(int(rest)), (x + 300 * math.cos(math.radians(yaw)), y + 300 * math.sin(math.radians(yaw)), z), 0.0)
        return f"entity {ds.world.add_thing(spawn).number} stands there"
    if word == "fell":                                   # /fell carcass: the nearest animal dies
        near = nearest(ds.world, rest, alive=True)
        if near is None:
            return f"there is no living {rest!r} here; /nearby tells the names"
        n = near[1]
        ds.combat._die(ds.world.things[n], "front")
        return f"entity {n} is dead"
    if word == "see":
        return see(ds, rest)
    angles = [float(x) for x in rest.split()]
    return turn(ds, angles[0], angles[1] if len(angles) > 1 else yaw)
