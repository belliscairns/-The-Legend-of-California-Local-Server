"""Green or red: whether the thing that is shown before it is put up may stand there (ALTA_GHOST). Off unless it is set.

  ALTA_GHOST=tint     TAKEN OUT (check of swarm 14): it gives the plain picture. The colour of script 468 hangs on the link PlayPPEffect of
                      its "Implement in" (bits 0 to 2), so it needs a FURTHER bit of such a state, and those close the game
                      (runs 153701 and 20261224-184850; waymarks.py, menu_fill.py, challenge_list.py).
  ALTA_GHOST=own      step B: the game's own part for a preview, DR_Component_Placeable RootScript_Proxy14, announced as 26800.

READ (emulator_out/swarm4/game-side/reader/out):
- Proxy14 ("DisplayPlacementPreview") draws a mesh at outLoc, outRot of the WORLD (state 19) and lays a material over it (state 5):
  IsInvalidPlacement or ShowAsError ? PPM_Placeable_Invalid : PPM_Placeable_Valid. Its shape is recorded: 11 bits, 10 variables.
- Script 468 lays PPMMaterial over its own mesh (state 15), started by "PlayPPEffect" of its state 0 (bits 0 to 2).
The game's other way (script 36, member 29, bits 54, 71, 72) looks for the player's controller and party. We send neither, so not used.

SEEN before, in other places: script 468 for the chests; an announced client-only part, sent Remote (barrel.py, 13300, run 015338);
script data that goes out again for a thing that stands (gunfire.py). NOT SEEN: a material of these over a mesh.
INFERRED: in Remote form the part's own check of the spot (state 18) writes nothing, so place and colour are what we send.

OURS: the server asks its own rules (placing.py, building.py) and says the colour. Things without a mesh of their own (houses, painted
ones) and everything that fails here keep the picture build_place.py has always shown. Nothing goes out before a thing is chosen."""
from __future__ import annotations

import logging

from . import producer as P
from .. import switches
from .trade import Refused, have, plan

log = logging.getLogger("ds.ghost")

PART = "/Game/Alta/Gameplay/Core/Components/Placement/DR_Component_Placeable.DR_Component_Placeable:RootScript_Proxy14_Compiled"
PART_NUMBER = 26800                                      # announced (ANNOUNCING_NUMBERS.md)
PART_SHAPE = 11, 10                                      # branch bits, variables in Remote form (recorded in the game)
AT, TURN, DRAWN, MESH, GOOD, BAD, NO = 1, 2, 3, 4, 5, 6, 9       # outLoc, outRot, previewHandle, StaticMeshAsset, the materials, IsInvalidPlacement
PART_BITS = 1 << 0 | 1 << 3                              # the procedure runs; it has a source: states 4, 5 and 13 to 19
PART_DRAWS = 19                                          # its state "Static Mesh Scene State"
CHEST_SHAPE, CHEST_OVER, CHEST_BITS = (14, 5), 4, 0b111  # script 468: PPMMaterial; state 0 is on with its two links
GREEN, RED = 209, 207                                    # PPM_Placeable_Valid, PPM_Placeable_Invalid (the game's dictionary)
ASK_MOVED, ASK_STILL = 0.2, 1.0                          # OURS: seconds between two askings of the rules (a claim looks at ~900 spots)
SAFE_TINT = False                                        # never True for a game: see the top; the tests of the colour set it
_said: set = set()
KEEP = 5.0                                               # seconds the number stays announced after the last one, as throwing.py


def _once(words: str) -> None:
    if words not in _said:
        _said.add(words)
        log.info(words)


def way() -> str:
    said = switches.text("ALTA_GHOST").strip().lower()
    if said == "tint" and not SAFE_TINT:
        _once("[GHOST] ALTA_GHOST=tint is not sent: its bits would close the game. The plain picture stays; there is `own`")
        return ""
    return said if said in ("tint", "own") else ""


def refusal(preview) -> str:
    """Why the thing would be refused where it is shown; "" when F would put it up. Changes nothing."""
    from . import building
    from .placing import Pose
    spot, b = preview.spot, preview.b
    if spot is None:
        return "look where it should stand"
    if spot.why:
        return spot.why
    ask = getattr(preview, "ask", None)                  # ranch_panel.py: F moves what stands already, by rules of its own
    if ask is not None and (said := ask(Pose(spot.at, spot.yaw, True, preview.reach()))) is not None:
        return said
    item = getattr(b.menu, "item", None)
    try:
        row = b.placing.row(preview.key)
        if b.placing._full(row):
            return "too many things stand already"
        rules = True
        if item is not None and item.key == preview.key:
            if item.own:
                rules = building.on("ALTA_LAND_CLAIM")
                if have(b.placing.trade.bag, item.key) < 1:
                    return "it is not in your backpack any more"
            else:
                if plan(b.placing.trade.bag, item.costs)[1]:
                    return "you lack materials"
                if item.made and item.key != "building_tent" and b.claim_at(*b.world.player.position[:2]) is None:
                    return b.off_claim("furnishing is done")
        b.placing.spot(row, key=preview.key, pose=Pose(spot.at, spot.yaw, rules, preview.reach()))
    except Refused as ex:
        return str(ex)
    return ""


class Ghost:
    """The colour of one preview. `number`: its thing in the world."""

    def __init__(self, preview, how: str, mesh: int) -> None:
        self.preview, self.world, self.how, self.mesh = preview, preview.world, how, mesh
        self.number: int | None = None
        self.bad = bool(refusal(preview))
        self.told = None                                 # what the game was told last
        self.asked, self.of = self.world.clock, None     # when the rules were asked, and about which spot

    # -- what is sent --
    def spawn(self, at, yaw: float):
        """What goes into the world in place of the plain picture. Raises when a layout is not the one this was written for."""
        from . import loot, spawns
        from .inventory import AssetRef
        if self.how == "tint":
            script, _, values = loot.looks_like(self.mesh)
            spawn = loot._spawn(loot._recipe(loot.boxes()["chest_small"]),
                                (script, CHEST_BITS, {**values, CHEST_OVER: AssetRef(RED if self.bad else GREEN)}), at, yaw)
            state = next(i["state"] for i in spawn.ds["instances"] if i["script"] == loot.CHEST_LOOKS)
            if (state["branch_bits"], state["var_members"]) != CHEST_SHAPE:
                raise ValueError("script 468 has another shape than the one this was written for")
        else:
            from .barrel import shape_of
            shape = shape_of(P.ds_asset_id(PART), PART_SHAPE)
            recipe = spawns.RECIPES[loot.BAG_CARRIER]
            ds = spawns.script_data(recipe)
            if ds is None:
                raise ValueError("no recorded layout for the carrier")
            ds["instances"].append({"id": len(ds["instances"]) + 1, "script": PART_NUMBER, "entry": 0,
                                    "interfaces": spawns.interface_count(recipe.guid_bytes),
                                    "state": dict(shape, branch_value=PART_BITS, var_values=self._values(at, yaw))})
            spawn = spawns.Spawn(loot.BAG_CARRIER, tuple(at), yaw=yaw, ds=ds)
        self.told = self._now(at, yaw)
        return spawn

    def _values(self, at, yaw: float) -> dict:
        from . import spawns
        from .animals import Vector
        from .inventory import AssetRef
        return {AT: Vector(at), TURN: Vector((0.0, yaw, 0.0)), DRAWN: spawns.OwnState(PART_DRAWS), MESH: AssetRef(self.mesh),
                GOOD: AssetRef(GREEN), BAD: AssetRef(RED), NO: self.bad}

    def _now(self, at, yaw: float) -> tuple:
        return (self.bad,) if self.how == "tint" else (self.bad, tuple(at), yaw)

    def tell(self) -> None:
        """The thing's script data goes once more when the colour (or, for the game's own part, the place) is another."""
        from . import loot, spawns
        from .inventory import AssetRef
        spot = self.preview.spot
        now = self._now(spot.at, spot.yaw)
        if now == self.told or self.number not in self.world.things:
            return
        entity, script = self.world.things[self.number].entity, loot.CHEST_LOOKS if self.how == "tint" else PART_NUMBER
        rows = entity.ds_instances
        at = next(i for i, inst in enumerate(rows) if inst["script"] == script)
        state = rows[at]["state"]
        new = {CHEST_OVER: AssetRef(RED if self.bad else GREEN)} if self.how == "tint" else \
            {AT: self._values(spot.at, spot.yaw)[AT], TURN: self._values(spot.at, spot.yaw)[TURN], NO: self.bad}
        row = dict(rows[at], state=dict(state, var_values={**state["var_values"], **new}))
        form = entity.ds_form                            # written once and thrown away first, as treasure.py does
        spawns.encode_ds_data([*rows[:at], row, *rows[at + 1:]], form.get("mode", spawns.SYNC_REMOTE), 0,
                              form.get("guid_index"), form.get("guid_count"))
        rows[at] = row
        entity.ds_lost(True)
        self.told = now

    # -- the colour --
    def look(self) -> None:
        spot, since = self.preview.spot, self.world.clock - self.asked
        where = spot.at, spot.yaw, spot.why
        if since >= ASK_STILL or since >= ASK_MOVED and where != self.of:
            self.asked, self.of = self.world.clock, where
            self.bad = bool(refusal(self.preview))
        self.tell()


# --- the announced number: only while a ghost needs it -------------------------------------------------------------
def _number_bits() -> int:
    said = P.BitWriter()
    P.write_announced(said, {PART_NUMBER: P.ds_asset_id(PART)})
    return said.num_bits - 1


def _data_bits(spawn) -> int:
    from . import spawns
    ds = spawn.ds
    return spawns.encode_ds_data(spawns.with_links(ds["instances"], 12320), ds["mode"], 0, ds.get("guid_index"), ds.get("guid_count")).num_bits


def fresh(world) -> None:
    """HOOK: build_menu.attach. What a join before had no time to take back is not announced to the next game."""
    if not getattr(world, "ghost_room", 0) and P.ANNOUNCED.get(PART_NUMBER) == P.ds_asset_id(PART):
        del P.ANNOUNCED[PART_NUMBER]


def new_join(world, kept: bool) -> None:
    """HOOK ds/server.py, new_game: the player left with a ghost in front of them. Its number is not told to the next game; the room is
    measured anew by the join. In a kept world the menu still ends that preview (build_place.Preview.gone), and it counts itself out."""
    if getattr(world, "ghost_room", 0):
        world.ghost_room = 0
        if not kept:
            world.ghost_users = 0
        fresh(world)


def _announce(world, more: int = 0) -> None:
    asset = P.ds_asset_id(PART)
    if P.ANNOUNCED.get(PART_NUMBER, asset) != asset:
        raise ValueError(f"number {PART_NUMBER} is taken by something else")
    world.ghost_users = getattr(world, "ghost_users", 0) + 1
    if PART_NUMBER not in P.ANNOUNCED or not getattr(world, "ghost_room", 0):
        bits = _number_bits()
        if world.room_bits is not None:
            if world.used_bits() + bits + more + world.THING_BITS > world.thing_room:
                world.ghost_users -= 1
                raise ValueError("the messages have no room for the number")
            world.room_bits -= bits
        world.ghost_room = bits
        P.ANNOUNCED[PART_NUMBER] = asset


def _release(world) -> None:
    """The number goes some seconds after the last ghost: messages with it may still be on their way."""
    world.ghost_users = max(0, getattr(world, "ghost_users", 0) - 1)

    def drop():
        if not world.ghost_users and getattr(world, "ghost_room", 0):
            if world.clock < world.ghost_until - 0.01:   # another ghost came and went meanwhile: its own drop follows
                return
            if world.room_bits is not None:
                world.room_bits += world.ghost_room
            world.ghost_room = 0
            P.ANNOUNCED.pop(PART_NUMBER, None)
    world.ghost_until = world.clock + KEEP
    world.at(world.ghost_until, drop)


# --- the hooks in build_place.Preview -----------------------------------------------------------------------------
def bring(preview, row: dict, at, yaw: float):
    """The thing for the world in green or red; None: build_place.py's plain picture. Never raises."""
    preview.ghost, how = None, way()
    if not how or "mesh" not in row:
        return None
    ghost = None
    try:
        ghost, again = Ghost(preview, how, row["mesh"]), 0
        spawn = ghost.spawn(at, yaw)
        if how == "own":
            again = _data_bits(spawn)                    # its script data goes with every move: counted like what goes always
            _announce(preview.world, again)
            ghost.counted = True
        thing = preview.world.add_thing(spawn)
        thing.bits += again
        ghost.number, preview.ghost = thing.number, ghost
        return thing
    except Exception as ex:  # noqa: BLE001 - the plain picture is better than none
        if getattr(ghost, "counted", False):
            _release(preview.world)
        log.warning("[GHOST] shown without its colour: %s: %s", type(ex).__name__, ex)
        return None


def look(preview) -> None:
    """After every move of what is shown. Never raises."""
    ghost = getattr(preview, "ghost", None)
    if ghost is None or preview.spot is None:
        return
    try:
        ghost.look()
    except Exception as ex:  # noqa: BLE001
        log.warning("[GHOST] the colour stays as it was: %s: %s", type(ex).__name__, ex)


def end(preview) -> None:
    ghost, preview.ghost = getattr(preview, "ghost", None), None
    if ghost is not None and ghost.how == "own":
        _release(preview.world)
