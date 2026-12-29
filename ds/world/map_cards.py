"""What the map's card says under a mark's title (27 December 2026, the owner's note 63: "map icons are right but all of them have
subtext outpost which is wrong"). NOT SEEN in a game: offline only.

  ALTA_MAP_CARDS=1        `job` and `market`: each as the game's own thing of its kind. Or these by name, with commas:
      job       the job's place: "<title of the job>", below it "Job", in the game's orange
      market    the black market: "Black Market", nothing below, and the game's own icon of it
    Not in "1", because no mark was ever seen in the form they need (see INFERRED below). Each has to be named, and first in a hidden run:
      unknown   a place not found yet, the "?": "Undiscovered", nothing below
      titles    ranch, tent, lost gear, events, arrows, names of lawless land: the title, nothing below
      waypoint  the waypoint the same way
Off without it: every mark as before, and every byte to the game is as before.

WHY (READ, emulator_out/swarm4/game-side/reader/out). The window DR_Map draws has three texts: Title, Type and Body, and Type is the
Subtitle that the mark's own script gives. 1656 DR_NavigationMarker_Outpost gives the fixed word "Outpost". The server used 1656 for
every mark that is no stronghold, because it is the form that was SEEN to draw with an icon and a title of ours. An outpost keeps
it, a stronghold (434) has its size there: both are right. What the others give:
  3413 DR_Component_Task_Poi             title ITask.Title of its own thing, "Job"
  5461 DR_BlackMarket                    title "Black Market"
   461 DR_NavigationMarker_Discoverable  title "Undiscovered"
  1757 DR_NavigationMarker_LandClaim     title and icon are its variables 0 and 1
TWO WAYS TO SEND THEM. 3413 and 5461 make their picture in a part "Client Only", as 1656 does: they go out as Remote, as every mark
so far. 1377 beside 3413 gives ITask, with bits 0 and 3 (the title came through in this way: SEEN, job_window.py). 461 and 1757 make
theirs in a part "Predicting Client Only", which the game runs for a Simulated thing alone (SEEN: 461 as Remote and as Viewed draws
nothing; DR_Map, the same kind of part, draws as Simulated). So these two go out as Simulated: a NEW FORM for a mark.
INFERRED, for the Simulated ones: that they stand on after their one message. The other Simulated things (map, backpack, button) go
out again with each data of the body, because the game replays them together (inventory.Bag.with_body). These do not (map_places._thing
sends the data once), and 24 marks of 1,037 bits can not go with each step and shot. If a hidden run
shows that they go from the map when a window opens or a weapon changes, they stay outposts. That the lists of viewers are needed is
INFERRED too: they are what the real server has there.

The ranch's card has a button to travel there, which this server does not do. READ: it is not there while the window's list of modes
(611, variable 0) holds STUI_TMapMode_SuppressQuickTravel (7045), so `titles` and `waypoint` put it in that list.

OURS, and not as the game: `titles` for what is neither ranch nor tent. The game's own box of the dead says "Contents" below "Lost
Gear" and an event has a text of its own; those need the things themselves, not a mark. The game's waypoint (3968) has no card.
A mark of 1757 can be picked with a click (READ, IsSelectable), so a click right ON the waypoint may no longer reach the map
(INFERRED); a click beside it and /waypoint off still take it away."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.map_cards")

SWITCH, WORDS = "ALTA_MAP_CARDS", ("job", "market", "unknown", "titles", "waypoint")
PLAIN = ("job", "market")                                # what "1" is: those that go out as every mark so far, as Remote
JOB, TASK, MARKET, UNKNOWN, CLAIM = 3413, 1377, 5461, 461, 1757
ANNOTATION, SEEN_BY, ON_COMPASS = 137, 159, 155
GAMEPLAY = "/Game/Alta/Gameplay/"
_MARKERS = GAMEPLAY + "Core/Navigation/NavigationMarkers/"
_PLAIN = _MARKERS + "Player/DR_NavigationMarker_Player.DR_NavigationMarker_Player"      # a place and nothing to see (SEEN, prompts.py)
RECIPES = {JOB: _PLAIN, MARKET: _PLAIN,
           UNKNOWN: _MARKERS + "Discoverable/DR_NavigationMarker_Discoverable.DR_NavigationMarker_Discoverable",
           CLAIM: _MARKERS + "LandClaim/DR_NavigationMarker_LandClaim.DR_NavigationMarker_LandClaim"}
SIMULATED = (UNKNOWN, CLAIM)
TASK_TITLE, TASK_BITS = 5, 1 << 0 | 1 << 3               # as job_window.py sends it (SEEN)
MARKET_BITS = 1 << 23                                    # state 17, "it is ready": its picture and its mark hang on it
MODES, NO_TRAVEL = 0, 7045                               # 611: its list of modes; STUI_TMapMode_SuppressQuickTravel
TEXT, ONE, LIST, ASSETS = "14d447aa8", "14d394fa0", "14d3f93d0", "14d3e92e0"
# (script, simulated) -> members, branch bits, {member: kind}: what this file was written for (data/script_state.json)
SHAPES = {(JOB, 0): (1, 6, {}), (TASK, 0): (8, 12, {TASK_TITLE: TEXT}), (MARKET, 0): (1, 27, {}),
          (UNKNOWN, 1): (3, 6, {1: LIST}), (CLAIM, 1): (4, 11, {0: TEXT, 1: ONE}),
          (ANNOTATION, 1): (7, 10, {1: LIST, 2: LIST, 3: ONE}), (SEEN_BY, 1): (1, 2, {0: LIST}), (ON_COMPASS, 1): (4, 6, {})}
USED = {"job": ((JOB, 0), (TASK, 0)), "market": ((MARKET, 0),), "unknown": ((UNKNOWN, 1), (ANNOTATION, 1), (SEEN_BY, 1), (ON_COMPASS, 1)),
        "titles": ((CLAIM, 1), (ANNOTATION, 1), (SEEN_BY, 1), (ON_COMPASS, 1))}
USED["waypoint"] = USED["titles"]

_warned: set = set()


def _once(key, text: str, *args) -> None:
    if key not in _warned:
        _warned.add(key)
        log.warning(text, *args)


def words() -> frozenset:
    """What ALTA_MAP_CARDS switches on; empty = off."""
    said = {w.strip() for w in switches.text(SWITCH).lower().split(",")} - {"", "0", "off", "no", "false"}
    if said & {"1", "on", "yes", "true", "all"}:         # "all" too: nobody gets the unseen form without naming it
        said = said - {"1", "on", "yes", "true", "all"} | set(PLAIN)
    for word in sorted(said - set(WORDS)):
        _once(word, "%s: nothing is called %r; there are: %s, or 1 for %s", SWITCH, word, ", ".join(WORDS), " and ".join(PLAIN))
    return frozenset(said & set(WORDS))


def _shape(netid: int, simulated: int) -> dict | None:
    from . import outpost_marks, producer
    return outpost_marks._shape(netid, producer.DS_SYNC_SIMULATED if simulated else producer.DS_SYNC_REMOTE)


def fits(word: str) -> bool:
    """The game's recorded layouts are the ones this file was written for. A wrong member crashes the game: it shows here."""
    for netid, simulated in USED[word]:
        shape, (members, bits, kinds) = _shape(netid, simulated), SHAPES[netid, simulated]
        if not shape or (shape.get("var_members"), shape.get("branch_bits")) != (members, bits) or any(
                shape["var_kinds"][member][1] != kind for member, kind in kinds.items()):
            _once(("layout", netid), "[MAP CARDS] script %d has another layout: %s stays as it was", netid, word)
            return False
    return True


def card(what: str, title: int, icon: int) -> tuple[int, dict]:
    """(script, values) of a mark for map_places._thing and _drawn. `what`: a name of waymarks.wanted, "unknown", "market"
    or any other; `title` an announced number, `icon` an asset's. An outpost without the switch."""
    from .map_places import OUTPOST
    from .inventory import AssetRef
    from .producer import Text
    word = what if what in WORDS else "titles"
    if word not in words() or not fits(word):
        return OUTPOST, {1: Text(title), 2: AssetRef(icon)}
    if word == "job":
        return JOB, {TASK_TITLE: Text(title)}
    if word in ("market", "unknown"):                    # the game has their words and their icon itself
        return {"market": MARKET, "unknown": UNKNOWN}[word], {}
    return CLAIM, {0: Text(title), 1: AssetRef(icon)}


def mode(script: int) -> int:
    from . import producer
    return producer.DS_SYNC_SIMULATED if script in SIMULATED else producer.DS_SYNC_REMOTE


def _script(number: int, netid: int, simulated: int, values: dict, bits: int = 0) -> dict:
    return {"id": number, "script": netid, "state": dict(_shape(netid, simulated), branch_value=bits, var_values=values)}


def drawn(script: int, values: dict, layer: int, body: int) -> list | None:
    """All scripts of a mark that card() chose, None for every other script: map_places._drawn then does it."""
    if script not in RECIPES:
        return None
    from . import waymarks
    from .inventory import AssetRef, EntityRef, ListOf
    me, compass = ListOf(EntityRef(body)), waymarks.on_compass(body)     # ALTA_COMPASS
    if script not in SIMULATED:
        return [_script(1, script, 0, {}, MARKET_BITS if script == MARKET else 0),
                _script(2, ANNOTATION, 0, {0: AssetRef(layer)}), _script(3, SEEN_BY, 0, {0: me}), *compass,
                *([_script(5, TASK, 0, values, TASK_BITS)] if script == JOB else ())]
    return [_script(1, script, 1, {1: me} if script == UNKNOWN else values),
            _script(2, ANNOTATION, 1, {1: me, 2: me, 3: AssetRef(layer)}), _script(3, SEEN_BY, 1, {0: me}),
            *([_script(4, ON_COMPASS, 1, {})] if compass else ())]


def modes() -> dict:
    """For worldmap.window_values: the map's window has no travelling. {} without the marks that would offer it."""
    if not any(word in words() and fits(word) for word in ("titles", "waypoint")):
        return {}
    from .inventory import AssetRef, ListOf
    return {MODES: ListOf(AssetRef(NO_TRAVEL))}
