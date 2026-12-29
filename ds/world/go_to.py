"""/go: puts the player in front of something to try out: a tree, a rock, a thing that stands here, or a place of the map (25 December 2026).

  /go tree, /go rock, /go branch     the nearest one the game itself drew (foliage.py, data/foliage_places.json), or by its name: /go juniper
  /go chest, /go 135                 the nearest thing of the server with that word in its name, or the one with that number (/nearby)
  /go barn, /go gun store            the nearest place of the map with that word in its name, kind or shop
  /go barn 45                        that many metres from its middle

SEEN run 073650: a move turns the view to the east. So he is put west of it and looks at it; where the ground there is no good (water, steep),
another side is taken and the answer says which way to turn. With ALTA_TEST_VIEW the view is turned as well (view_test.py). OURS, for tests:
nothing here is a rule of the game, and nothing new is sent (it is the move of /tp)."""
from __future__ import annotations

import math

METRE = 100.0
SIDES = (180.0, 135.0, 225.0, 90.0, 270.0, 45.0, 315.0, 0.0)          # where he stands, seen from the thing: west first
BEFORE = 90.0                                            # units between him and the outside of a tree or a rock: in reach of every tool
AT_A_THING = 200.0
AT_A_PLACE = 25.0                                        # metres
FARTHEST = 80_000.0                                      # units a tree or a rock may be away: the read circle round the start is 750 m
KINDS = {"tree": "tree", "rock": "rock", "stone": "rock"}


def _word(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


def growing(word: str, x: float, y: float):
    """The nearest tree, rock or thing to pick up that the game drew, or None."""
    from . import foliage
    known = foliage.load()
    if known is None:
        return None
    kind = KINDS.get(word)
    fits = [t for t in known.things if t.far(x, y) <= FARTHEST and (t.kind == kind if kind else len(word) > 2 and word in _word(t.key))]
    if word == "tree":                                   # a sapling is a tree to the game, but nobody wants to try the axe on one
        fits = [t for t in fits if "sapling" not in t.key.lower()] or fits
    return min(fits, key=lambda t: t.far(x, y), default=None)


def standing(world, word: str, x: float, y: float) -> int | None:
    """The number of the nearest thing of the server with that name, or with the word in it."""
    from . import people
    if word.isdigit():
        return int(word) if int(word) in world.things else None
    near = sorted((_word(people.name_of(t.key)) != word, math.dist(t.place[:2], (x, y)), n) for n, t in world.things.items()
                  if word in _word(people.name_of(t.key)) or word in _word(t.key))
    return near[0][2] if near else None


def place(world, word: str, x: float, y: float):
    from . import outposts
    known = outposts.of(world)
    fits = [p for p in getattr(known, "places", ()) if word in _word(p.kind) or word in _word(p.shop) or word in _word(p.name)]
    return min(fits, key=lambda p: math.dist(p.at[:2], (x, y)), default=None)


def command(commands, rest: str) -> str:
    """/go. ValueError: the sentence for the player."""
    from . import people, view_test
    world, words = commands.world, rest.lower().split()
    metres = None
    if len(words) > 1 and words[-1].replace(".", "", 1).isdigit():
        metres = float(words.pop())
        if not 1.0 <= metres <= 1000.0:
            raise ValueError("1 to 1000 metres from it")
    word = _word("".join(words))
    if not word:
        raise ValueError("say what: /go tree, /go rock, /go chest, /go barn, or a number from /nearby")
    x, y = world.player.position[:2]
    number = standing(world, word, x, y)
    grown = None if number is not None or word.isdigit() else growing(word, x, y)
    if number is not None:
        thing = world.things[number]
        (tx, ty, tz), name, off = thing.place, f"{people.name_of(thing.key)} (number {number})", AT_A_THING
    elif grown is not None:
        tx, ty, tz, name, off = grown.x, grown.y, grown.z, grown.key or grown.kind, grown.radius + BEFORE
    else:
        found = None if word.isdigit() else place(world, word, x, y)
        if found is None:
            raise ValueError(f"there is no {' '.join(words)} here that I know; /nearby tells what stands near, /outpost help the kinds of outposts")
        (tx, ty, tz), name, off = found.at, found.name, AT_A_PLACE * METRE
    off = off if metres is None else metres * METRE
    why = None
    for side in SIDES:
        sx, sy = tx + off * math.cos(math.radians(side)), ty + off * math.sin(math.radians(side))
        try:
            commands._on_the_ground(sx, sy)
        except ValueError as ex:
            why = why or ex
            continue
        break
    else:
        raise ValueError(f"no good ground beside {name}: {why}")
    said = commands.cmd_tp(f"{sx:.0f} {sy:.0f}")
    yaw = (side + 360.0) % 360.0 - 180.0                 # from him to the thing
    if side != 180.0 and view_test.on():
        view_test.turn(commands.ds, 0.0, yaw)
    return f"{off / METRE:.1f} m from {name}. " + ("It is in front of you. " if side == 180.0 else f"Turn to yaw {yaw:.0f} to see it. ") + said
