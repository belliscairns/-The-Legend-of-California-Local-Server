"""The map behind the key M: the picture of California, and the arrow that shows where the player is.

  ALTA_MAP=1           the picture and the arrow
  ALTA_MAP=picture     the picture alone
  ALTA_MAP_ARROW_LATER=60     for a test: the arrow comes so many seconds after the join
  ALTA_MAP_ZOOM=1      with ALTA_MAP: the player's body also says how big the marks on the map are (see "The size of the
                       marks" below). Off: NOT SEEN in the game.
Off without ALTA_MAP: M then opens the window with "No Map Found", as before. SEEN in the game on 22 December 2026 (run
respond-20261222-215032): the picture is there, but the view stood in its top left corner. The ranges are sent since then.

How it works in the real game (READ from the scripts; notes: project-status/09-game-systems/MAP.md):
- The map is a thing in the world like any other, only without a place: recipe DCR_Map_California, script DR_Map (4458). The
  recipe itself holds the picture (T_Map_AltaCalifornia), both ranges (-816000 to 822400) and "this is the world map". The
  ranges say which place of the world is where in the picture. A range that nobody fills in is 0 to 1 (READ, the script's own
  start value): then every place lies far outside and the view is held in the corner. So they are sent.
- The player's script for the window (611) looks for the thing that is the world map, keeps it in its variable 5 and asks it
  for its picture. A real server lets the player's game run the map's script itself (state 8 of 611): Simulated mode, so its
  data goes out again together with the body's, like the backpack's.
- What is drawn on the map are things of their own. The player's arrow is DR_NavigationMarker_Player (2480) with the scripts
  137 (on which layer it lies) and 159 (who may see it). On a real server it hangs on the player; here it is put where the
  player is, so it needs nothing the server cannot write.

The size of the marks (23 December 2026). MEASURED on the pictures of run respond-20261223-003449: the player's mark IS drawn,
in the middle of the window, where the player is, but it is about 5 by 3 dots, against 10 by 10 in run 215032 (which had no
ranges). READ: each layer of the map takes a number from the player who looks at it, DR_Map part EachLayer state 0,
"TEMP_ZoomScalar: Self().IDiscoveryManager.TEMP_DevOptions.ZoomFactor". It comes from DR_DiscoveryManager (1179), a part of the
player's own body (DR_PlayerBody state 56 makes it), variable DEV_DiscoveryOptions, whose start value has ZoomFactor 1.5 and
the sizes 24, 24 and 32. This server never sent that script, so the layers get nothing: 0. INFERRED: that is why the mark is so
small. With ALTA_MAP_ZOOM=1 the body carries script 1179 with the start values (weapons.body_scripts adds it, as it adds the
hit mark; WeaponAnimation.live_state fills it in).

Not made yet: discovered zones, towns, camps, and a mark set by a click on the map (that click reaches the server as a signal
from entity 50)."""
from __future__ import annotations

import json
import logging
import math
import os

from . import producer, script_state, spawns
from .inventory import AssetRef, EntityRef, ListOf, StructOf
from .. import switches

log = logging.getLogger("ds.map")

MAP_ID, ARROW_ID = 50, 51                                # 41 to 46 are the weapons, 59 and up the backpack
FOLDER = "/Game/Alta/Gameplay/Core/Navigation/"
RECIPE = spawns.Recipe("world_map", "map", FOLDER + "Map/DCR_Map_California.DCR_Map_California",
                       FOLDER + "Map/DR_Map.DR_Map", "78e4bb2cea9566418596ef326dfd237b")
# DR_Map, Simulated: 8 variables, 13 branch bits. Conditions 6 and 8 both ask "is this the world map" (READ: their bits).
MAP_MEMBERS, IS_WORLD_MAP, WORLD_MAP_BITS = 8, 7, 1 << 8 | 1 << 9
BOUNDS_X, BOUNDS_Y, RANGE = 0, 1, (631, 2)               # STU_Range: its number in the game-wide list, members min and max (MEASURED)
WEST_NORTH, EAST_SOUTH = -816000.0, 822400.0             # both ranges, READ from the recipe
# DR_Player_Map on the body, Simulated: the variable that names the map.
WINDOW_SCRIPT, WINDOW_MEMBERS, WINDOW_MAP = 611, 10, 5

ARROW_RECIPE = FOLDER + "NavigationMarkers/Player/DR_NavigationMarker_Player.DR_NavigationMarker_Player"
ARROW, ONLINE_BIT = 2480, 1 << 1                         # variable 0: which player; condition 1: the player is there
ANNOTATION, LAYER_HIGH = 137, 1828                       # variable 0: the layer, STUI_EMapLayer_AnnotationsHigh
SEEN_BY = 159                                            # variable 0: the list of players who see it
# DR_DiscoveryManager on the body, Simulated: 5 variables, the first is DEV_DiscoveryOptions. Bits 0 and 1: its states 0 and 2,
# "I am the discovery manager" in and out. The record is STU_TEMP_DiscoveryManagerDevOptions: number 703 of the game-wide list
# with 11 members (READ: the game's own log names it at 703, and step6/i1items/global_types.json has its members; found by
# overview/record_numbers.py). The values are the script's own start values (READ, reader/out/DR_DiscoveryManager.txt):
# Radius, OutpostsStartUnknown, DiscoverMicros, ShowMicrosAfterDiscovery, ZoomFactor, three sizes, MicroZoomThreshold.
DISCOVERY, DISCOVERY_MEMBERS, DISCOVERY_BITS, OPTIONS, OPTIONS_TYPE = 1179, 5, 1 << 0 | 1 << 1, 0, (703, 11)
OPTIONS_START = {0: 30.0, 1: True, 2: True, 4: True, 5: 1.5, 6: 24.0, 7: 24.0, 8: 32.0, 9: 3.0}
FRAMES = 62.5                                            # of the server's count in a second
FAR, TURNED, HOLD = 25.0, 5.0, 30                        # units, degrees: what counts as moved; frames a place is told as new


def wanted(text: str | None = None) -> tuple[bool, bool]:
    """(the picture, the arrow) as ALTA_MAP asks for them."""
    text = (switches.text("ALTA_MAP") if text is None else text).strip().lower()
    if text in ("", "0", "off", "no", "false"):
        return False, False
    return True, text != "picture"


def later() -> float:
    try:
        return max(0.0, switches.number("ALTA_MAP_ARROW_LATER", 0.0))
    except ValueError:
        return 0.0


def _shape(netid: int, mode: int, members: int) -> dict:
    from . import sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    shape = script_state.state_for(sim.ADIC_RECORDS[netid], mode)
    if shape is None or shape["var_members"] != members:
        raise ValueError(f"no recorded layout for script {netid} (data/script_state.json)")
    return shape


def _named(entity_id: int, asset: int, guid: bytes | None, name: str, mode: int, appear: int) -> producer.Entity:
    e = producer.Entity(entity_id=entity_id, archetype=name, sync_mode=mode, appear_frame=appear)
    e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET
    e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
        asset, frame_offset=max(0, frame - appear), guid=guid)
    return e


class WorldMap:
    """One for each join. `body` is the player's entity; `place()` gives where the player is and looks: ((x, y, z), yaw),
    or None when that is not known now."""

    def __init__(self, body: int, place=None, appear_frame: int = 1) -> None:
        self.body, self.place, self.appear = body, place, max(1, int(appear_frame))
        self._again: int | None = None                   # the frame of the body's last update, see with_body
        self._back = 0

    def map_scripts(self) -> list:
        """The map's one script. The picture comes out of the game's own files."""
        along = StructOf(*RANGE, {0: WEST_NORTH, 1: EAST_SOUTH})
        script = spawns.root_script_netid(RECIPE)
        shape = _shape(script, producer.DS_SYNC_SIMULATED, MAP_MEMBERS)
        return [{"id": 1, "script": script, "entry": 0, "interfaces": spawns.interface_count(RECIPE.guid_bytes),
                 "state": dict(shape, branch_value=WORLD_MAP_BITS, var_values={BOUNDS_X: along, BOUNDS_Y: along,
                                                                                   IS_WORLD_MAP: True})}]

    def map_entity(self) -> producer.Entity:
        table = json.loads(spawns.GUID_FILE.read_text())["guids"]
        row, instances = table.index(RECIPE.guid), self.map_scripts()
        if not instances[0]["interfaces"]:
            raise ValueError("the recipe's values are not known (data/recipe_interfaces.json)")
        e = _named(MAP_ID, RECIPE.recipe_asset, RECIPE.guid_bytes, "DCR_Map_California", producer.DS_SYNC_SIMULATED, self.appear)
        sent = producer.SentOnce()

        def ds_data(frame):
            if not sent.due(frame) and frame != self._again:
                return None
            sent.note(frame)
            return spawns.encode_ds_data(instances, producer.DS_SYNC_SIMULATED, min(self._back, frame - sent.first),
                                         row, len(table))
        e.ds_data, e.ds_lost, e.ds_leader = ds_data, sent.lost, self.body    # the game replays it together with the player
        return e

    def arrow_scripts(self) -> list:
        remote = producer.DS_SYNC_REMOTE
        return [{"id": 1, "script": ARROW, "state": dict(_shape(ARROW, remote, 1), branch_value=ONLINE_BIT,
                                                         var_values={0: EntityRef(self.body)})},
                {"id": 2, "script": ANNOTATION, "state": dict(_shape(ANNOTATION, remote, 2),
                                                              var_values={0: AssetRef(LAYER_HIGH)})},
                {"id": 3, "script": SEEN_BY, "state": dict(_shape(SEEN_BY, remote, 1),
                                                           var_values={0: ListOf(EntityRef(self.body))})}]

    def arrow_entity(self) -> producer.Entity:
        instances = self.arrow_scripts()
        e = _named(ARROW_ID, producer.ds_asset_id(ARROW_RECIPE), None, "DR_NavigationMarker_Player",
                   producer.DS_SYNC_REMOTE, self.appear)
        e.bucket_mask |= 1 << producer.MOVEMENT_BUCKET
        spawns.put(e, *(self.place() or ((0.0, 0.0, 0.0), 0.0)), self.appear)

        def follow(frame):
            place, yaw = self.place() or (e.position, (e.rotation or (0, 0, 0))[1])
            turned = abs((yaw - (e.rotation or (0, 0, 0))[1] + 180.0) % 360.0 - 180.0)
            if math.dist(place, e.position) > FAR or turned > TURNED:
                spawns.put(e, place, yaw, frame)
            return producer.encode_movement_bucket(e.position, frame_offset=max(0, frame - e.moved_frame - HOLD),
                                                   rotation=e.rotation)
        e.bucket_payloads[producer.MOVEMENT_BUCKET] = follow
        sent = producer.SentOnce()

        def ds_data(frame):
            if not sent.due(frame):
                return None
            sent.note(frame)
            return spawns.encode_ds_data(instances, producer.DS_SYNC_REMOTE)
        e.ds_data, e.ds_lost = ds_data, sent.lost
        return e

    def with_body(self, frame: int, back: int) -> None:
        """The body's script data goes out again in the message of `frame`: the map's goes with it (Bag.with_body)."""
        self._again, self._back = frame, back


def why_not() -> str:
    """What is missing for the map, "" when nothing is."""
    try:
        producer.try_out([WorldMap(3).map_entity()])
        return ""
    except Exception as ex:  # noqa: BLE001 - a missing data file, no recorded layout, no such row
        return f"{type(ex).__name__}: {ex}"


def window_values(script: int, members: int) -> dict:
    """What the window's script on the body needs besides the rest: which thing is the map. Empty without ALTA_MAP."""
    if (script, members) != (WINDOW_SCRIPT, WINDOW_MEMBERS) or not wanted()[0] or why_not():
        return {}
    from . import map_cards                              # ALTA_MAP_CARDS: no travelling from the map's cards. Off: {}
    return {WINDOW_MAP: EntityRef(MAP_ID), **map_cards.modes()}


def zoom_wanted() -> bool:
    """ALTA_MAP_ZOOM, read each time it is asked; nothing without the map itself."""
    return wanted()[0] and switches.on("ALTA_MAP_ZOOM")


def body_scripts(extra: str) -> str:
    """The body's list of scripts ("12:c,225:...") with the discovery manager at its end, so that the numbers of the others
    stay. Unchanged without ALTA_MAP_ZOOM, without a list, or when the script's layout is not the recorded one."""
    if not extra or not zoom_wanted() or str(DISCOVERY) in {item.strip().partition(":")[0] for item in extra.split(",")}:
        return extra
    try:
        _shape(DISCOVERY, producer.DS_SYNC_SIMULATED, DISCOVERY_MEMBERS)
    except Exception as ex:  # noqa: BLE001 - no recorded layout: the marks stay small
        log.warning("[MAP] the size of the marks is not sent: %s: %s", type(ex).__name__, ex)
        return extra
    return f"{extra},{DISCOVERY}:{DISCOVERY_BITS:x}"


def body_state(script: int, state: dict) -> dict | None:
    """The discovery manager's state with its options in it; None for every other script and without ALTA_MAP_ZOOM."""
    if (script, state.get("var_members")) != (DISCOVERY, DISCOVERY_MEMBERS) or not zoom_wanted():
        return None
    values = {**(state.get("var_values") or {}), OPTIONS: StructOf(*OPTIONS_TYPE, OPTIONS_START)}
    return dict(state, var_values=values)


def entities(body: int, place, appear_frame: int = 1) -> tuple["WorldMap | None", list]:
    """What ds/server.py puts in the world for a join: (the map, its entities). Without a map (None, [])."""
    picture, arrow = wanted()
    if not picture or not body:
        return None, []
    if why := why_not():
        log.warning("[MAP] no map: %s", why)
        return None, []
    made = WorldMap(body, place, appear_frame)
    out = [made.map_entity()]
    if arrow:
        try:
            producer.try_out([WorldMap(body, place, appear_frame).arrow_entity()])
            out.append(WorldMap(body, place, made.appear + round(later() * FRAMES)).arrow_entity())
        except Exception as ex:  # noqa: BLE001 - the map is there without it
            log.warning("[MAP] the map has no arrow: %s: %s", type(ex).__name__, ex)
    log.info("[MAP] the map is entity %d%s", MAP_ID, f", the arrow {ARROW_ID}" if len(out) > 1 else ", without an arrow")
    return made, out
