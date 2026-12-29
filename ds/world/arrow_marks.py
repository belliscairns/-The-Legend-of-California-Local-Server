"""Your own arrows and thrown weapons on the compass while they wait to be picked up (swarm 13 round 2, 25 December 2026).

  ALTA_ARROW_MARKS=1         a diamond within 50 m for the three nearest. OFF without it. Needs ALTA_COMPASS=1 with what that
                             needs, and ALTA_ARROWS_BACK=1 for the arrows; thrown weapons need ALTA_THROW=1.
  ALTA_ARROW_MARKS=picture   with the game's own picture for it (M_AutoPickupItem, a material: never sent; look at it alone)

READ DR_Component_AutoPickup [1][2]: while ShowOnCompass it makes DR_Component_NavigationMarker (626) for its owner alone: on the
compass within 5000 units, icon M_AutoPickupItem, not on the map. DR_Component_BasicProjectile [37], DR_WeaponComponent_Throwable: both ask for it.

NOT the script 626 itself: it only hands its values to a part of the real server that fills the compass's list (its [9]), so a lone
copy would show nothing (INFERRED). Here it is a mark in waymarks.py's own form: thing 1656 with script 155 and its number in the list
of script 756, SEEN on the compass (run 20261224-185737). The picture is waymarks.py's waypoint diamond, a number of its own.
OURS: at most three; it is on the map as well (that form is a map mark); the mark of an arrow in somebody who walks is put anew
only when he is 3 m on. Nothing is saved: the arrows are (arrows_back.py)."""
from __future__ import annotations

import math

from .. import switches

SWITCH = "ALTA_ARROW_MARKS"
RANGE, RANGE_OUT = 5000.0, 5500.0                        # READ 5000; and it stays a little longer, so that the edge does not flicker
MOST, MOVED = 3, 300.0                                   # OURS
PICTURE = 32220, "/Game/Alta/UI/HUD/Compass/M_AutoPickupItem.M_AutoPickupItem"
WORDS = {"arrow": (32221, "Your Arrow"), "thrown": (32222, "Your Weapon")}
NAME = "pickup "                                         # how waymarks.py calls these marks


def on() -> bool:
    return switches.on(SWITCH) or picture()


def picture() -> bool:
    return switches.text(SWITCH).strip().lower() == "picture"


def _waiting(server) -> list:
    """[(kind, the thing itself, its place)] of all that can be picked up now."""
    from . import arrows_back, throwing
    now, out = server.world.clock, []
    arrows = arrows_back._of(server)
    if arrows is not None and arrows_back.on() and arrows.producer is server.world.producer:
        out += [("arrow", one, one.place) for one in arrows.out if one.since + arrows_back.FROM <= now < one.since + arrows_back.STAYS]
    thrower = getattr(server, "throwing", None)
    out += [("thrown", one, one.place) for one in getattr(thrower, "lying", ())
            if one.owner and one.since + throwing.STICKS_BEFORE_PICKUP <= now < one.until]
    return out


def marks(waymarks) -> dict:
    """HOOK waymarks.Waymarks.wanted: {name: what Hand.show takes}; {} while the switch is off."""
    player = waymarks.world.player
    if not on() or player is None:
        return {}
    from . import producer
    from .waymarks import ICON_NUMBERS, NAVIGATION
    near, had = [], waymarks.hand.marks
    for kind, one, place in _waiting(waymarks.server):
        far, name = math.dist(place[:2], player.position[:2]), NAME + str(id(one))
        if far <= (RANGE_OUT if name in had else RANGE):
            near.append((far, name, kind, place))
    icon, path = PICTURE if picture() else (ICON_NUMBERS["waypoint"][0], NAVIGATION.format(ICON_NUMBERS["waypoint"][1]))
    out = {}
    for _far, name, kind, place in sorted(near)[:MOST]:
        before = had[name][1][3] if name in had else None
        title, words = WORDS[kind]
        out[name] = (icon, {title: words, icon: producer.ds_asset_id(path)}, title,
                     before if before is not None and math.dist(before, place) < MOVED else tuple(place))
    return out
