"""Land claims, whole buildings, kit pieces, furnish recipes and beds (data/building.json, made by
emulator_out/swarm4/on-screen/items/make_building.py from the game's own files). placing.Placing makes one of these per join.

Switches, all off by default; with all of them off nothing here runs and nothing else is sent:
  ALTA_BUILDING=1      the things of data/building.json "placed" can be put up (the tent with a plain mesh, 7 stand-in
                       pictures, 13 buildings by their plan), a house stands as its kit pieces, the tent brings its mailbox,
                       /build works, a bed is a wake-up place. Sends only the form every placed thing has (loot.placed)
  ALTA_BUILDING_ITEMS=1  only with ALTA_BUILDING: the folded buildings are backpack items (/give cabin, /give tent; P folds a
                       house into its item). An item whose root script is 1009 (DR_BuildingPlaceable) was NEVER sent: its
                       own switch. Off: the tent goes up at once when it is crafted (as before) and P at a house gives its
                       materials back
  ALTA_LAND_CLAIM=1    the game's placing rules are asked in placing.spot: RequireLandClaim, RequireBuilding, the claim's
                       furniture limit, one tent each, claims must not lie over each other or near the water
  ALTA_BUILD_MENU=1    build_menu.py: the menu in the game's list window, the thing to be put up is seen before it stands, pieces
                       fit together, doors open. Needs ALTA_BUILDING, ALTA_SHOP_WINDOW=buy and ALTA_WINDOW_PAGES
  ALTA_BUILD_MESHES=1  the 70 pictures of house pieces that have no number in the game's list are announced (18210 to 18279,
                       data/build_meshes.json), as timber.py does with the log and the tree (SEEN); the mine's pieces, which name
                       no mesh, get their kit piece's usual one (INFERRED). These meshes themselves were never sent
  ALTA_BUILD_FLIP=1    mirrored pieces are sent with the scale -1 (READ DR_KitPiece.txt action 76: the game does the same) and
                       those that stand on their head with their turn. NEVER SENT: a scale below 0, a roll
  ALTA_BUILD_PIECES=24 how many kit pieces of one house are drawn at most: each thing is in every message (730 bits)

READ in the game's files (line numbers of emulator_out/swarm4/game-side/reader/out):
  the claim     DR_Component_ClaimsLand.txt:23-48: a placed tent makes DCR_LandClaim_Tent at its own place and turn. The claim
                is a square, RectangleHalfSize each way, turned as its founder (DR_LandClaim.txt:130-148): tent 800, ranch 4000
                (all_STUI.txt:51997, :52244). A ranch is founded from the ranch window (DR_BuildMode_HUDNew.txt:156), no item.
  RequireLandClaim  ..Validator_RequireLandClaim.txt: the claim is the one the PLACER stands on [3]; none -> "must be on a
                claim" [7]; MaxPerClaim of the same recipe [10]; ClaimTypeRequirements [13]; the spot must be inside it [19].
  NotOnLandClaim    ..Validator_NotOnLandClaim.txt [6]-[8]: only refused on a claim where the placer may NOT place. On their own
                claim a campfire may stand. This server has one player, so the rule never refuses.
  RequireBuilding   ..Validator_RequireBuilding.txt: a building of the type within PlacementRadius [5]-[13], or the thing below
                is in a building [18]-[23].
  the limit     DR_Component_LandClaimPlacementCap.txt: each thing counts ClaimCapCost, else 1; buildings and claims 0; the
                limit is the type's MaxPlacementCost (tent 50, ranch 450) plus ClaimCapBonus of the buildings on it.
  one tent      ..Validator_RequireNoOtherClaimsOfType.txt [5]: NumAllowedClaims of the type (tent 1, ranch 1).
  where a claim may be  ..Validator_RequireFindValidLandClaim.txt [12]-[21]: radius (half * 1.414 + BufferRadius) plus 1000
                from water, 100 from roads, 200 from other claims; claims of one party may be nearer when the squares do not
                overlap. Roads, camps and outposts are NOT asked here: placing.py cannot see those lists.
  a house       DR_Building.txt:717-732 and all_FN.txt:1385-1420: it costs its recipe (AdditionalResourcesRequired) and each
                unfinished piece by its cost table and material, lumber charged as timber. A packed building costs
                STUI_CraftingRecipe_Building_Unpack to stand again (DR_Building.txt:325-327). The game draws a house from one
                record of all pieces in ONE thing (script 545, CanonSchematic, DR_Building.txt:2691-2705).
  a bed         DR_Bed.txt:62-67: a placed bed with an owner is a wake-up place of that owner.
OURS: a house is drawn as single pictures, one thing per kit piece, in the form every placed thing has (loot.placed: SEEN for the
sack and the campfire). Only pieces whose mesh has a number can be drawn, and only ALTA_BUILD_PIECES of them. Materials are
taken when it is built with /build; P folds it into the item; standing the item again costs the unpack recipe. There is no
building site and no stockpile, and the game's own build menu and ghost are not served (build_menu.py is ours): see holes-building.md for the wire forms that are missing."""
from __future__ import annotations

import json
import logging
import math
import os
from pathlib import Path

from . import events, inventory
from .terrain import LOWEST_GROUND
from .trade import Refused, find, missing, name_of, pieces, plan, take_out
from .. import switches

log = logging.getLogger("ds.building")

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "building.json"
LOGS_NEAR = 2_000.0                                      # OURS: units from the player, see with_logs
RANCH = "land_claim_main_base"                           # the recipe of the ranch's claim; no item, founded with /build ranch
POST = 215                                               # SM_WoodKit_Fence_Post_4m_A: the ranch's flag; build_place.py shows it too
# The ranch claim has no picture in the game. READ: its fence (AutoCreatesFence, a ranch only: 78 segments of 4 m and an entrance,
# DR_LandClaim RootScript_Proxy6) is drawn by the game from the claim's own values, script 1079, which is not sent.
RANCH_ROW = {"base": "building", "mesh": POST, "stand_in": "SM_WoodKit_Fence_Post_4m_A", "tilt": 40}
RANCH_ASKS = {"founds": True, "one_of_type": True}       # DCR_LandClaim_MainBase validators, all_DCR.txt:26570-26573
MOST_PIECES = 24
_data: dict | None = None
MESH_FILE = DATA_FILE.with_name("build_meshes.json")
MESH_FIRST, MESH_LAST = 18210, 18279                     # announced meshes: the place in the file decides, so a number never changes
NUMBER_BITS = 85                                         # MEASURED: what an announced mesh adds to every message (84)
_meshes: dict | None = None
_shared: dict[str, dict | None] = {}                     # what share() put into trade.json's "placed": key -> the row before


def on(name: str = "ALTA_BUILDING") -> bool:
    return switches.on(name, other=True)


def data() -> dict:
    """The file; empty parts when it is not there (then nothing can be built, and nothing is refused)."""
    global _data
    if _data is None:
        _data = {k: {} for k in ("claims", "world", "claims_land", "buildings", "plans", "kit", "asks", "placed", "furnish")}
        _data.update(beds=[], seats=[], lights=[], unpack=[])
        try:
            _data.update(json.loads(DATA_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError) as ex:
            log.warning("[BUILD] no data/building.json (%s): make it with emulator_out/swarm4/on-screen/items/make_building.py",
                        type(ex).__name__)
        from . import mine                               # ALTA_MINE: the mine's pieces and the candle; nothing without it
        mine.prepare(_data)
        from . import ladders                            # ALTA_LADDER_BUILD: the Ladder's row; nothing without it
        ladders.prepare(_data)
        from . import build_more                         # ALTA_BUILD_MORE=unlocks: furnishings won by a challenge; nothing without it
        build_more.prepare(_data)
        from . import home_more                          # ALTA_HOME: pictures that stand for a bed, a sign, a plaque; nothing without it
        home_more.prepare(_data)
        from . import furnish                            # ALTA_FURNISH: the props and the icebox
        furnish.prepare(_data)
    return _data


def meshes() -> dict:
    """{mesh name: (its number, its path)} of data/build_meshes.json; {} without ALTA_BUILD_MESHES."""
    global _meshes
    if not on("ALTA_BUILD_MESHES"):
        return {}
    if _meshes is None:
        try:
            rows = json.loads(MESH_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError) as ex:
            log.warning("[BUILD] no data/build_meshes.json (%s): make it with emulator_out/swarm9/worker2/make_build_meshes.py", type(ex).__name__)
            rows = {}
        _meshes = {name: (n, rows[name]) for n, name in zip(range(MESH_FIRST, MESH_LAST + 1), sorted(rows))}
    return _meshes


def mesh_of(piece: dict) -> int | None:
    """The number this piece of a plan is drawn by; one that is not in the game's list is announced from now on."""
    if piece.get("n") is not None:
        return piece["n"]
    found = meshes().get(piece.get("mesh"))
    if found is not None:
        from . import producer
        number, path = found
        asset = producer.ds_asset_id(path)
        if producer.ANNOUNCED.setdefault(number, asset) == asset:
            return number
        log.error("[BUILD] the number %d is taken by something else", number)
        return None
    if not piece.get("mesh") and on("ALTA_BUILD_MESHES"):        # the mine: its plan names the kit piece only
        return (data()["kit"].get(piece.get("kit")) or {}).get("mesh")
    return None


def takes(costs: list) -> str:
    """The costs [[item or [items], count]] as a sentence part."""
    return missing([([item] if isinstance(item, str) else item, n) for item, n in costs])


def row(key: str, base: dict | None = None) -> dict | None:
    """The row placing.py puts this thing up by: trade.json's own, with what building.json adds or corrects."""
    if not on():
        return base
    more = RANCH_ROW if key == RANCH else data()["placed"].get(key) or kit_row(key)
    return base if more is None else {**(base or {}), **more}


def share() -> None:
    """crafting.py reads trade.data()["placed"][key] for everything that stands (stations) and for what goes up when it is
    made (the tent), without asking this module. So with ALTA_BUILDING the rows of this module are in that table too, and
    without it the table is what trade.json says again. MEASURED before this: with a ranch flag, a house or a kit piece up,
    every /craft and /recipes ended in KeyError."""
    from .trade import data as trade_data
    table = trade_data()["placed"]
    for key, before in _shared.items():                  # first as the file has it
        if before is None:
            table.pop(key, None)
        else:
            table[key] = before
    _shared.clear()
    if not on():
        return
    for key in [RANCH, *data()["placed"], *(k for k, v in data()["kit"].items() if v.get("mesh"))]:
        _shared[key] = table.get(key)
        table[key] = row(key, table.get(key))


def as_items() -> bool:
    """The folded buildings are backpack items: never sent, so a switch of its own beside ALTA_BUILDING."""
    return on() and on("ALTA_BUILDING_ITEMS")


def asks_always(key: str) -> bool:
    """A folded building out of the backpack asks the claim rules whatever ALTA_LAND_CLAIM says, as the build menu and tent.py ask
    them for one that is new: else a house stood without a ranch, and a second tent beside the first."""
    return as_items() and key in data()["buildings"]


def kit_row(key: str) -> dict | None:
    kit = data()["kit"].get(key)
    from . import build_more                             # ALTA_BUILD_MORE=double; the same row without it
    return build_more.door_row(key, {"base": "item", "mesh": kit["mesh"], "kit": True} if kit and kit.get("mesh") else None)


def back_for(key: str) -> dict | None:
    """What a thing of this module gives back when it is taken down, or None: placing.py's own rule."""
    if not on():
        return None
    if key in data()["kit"]:
        return {item: n for item, n in data()["kit"][key]["cost"] if isinstance(item, str)}
    if key == RANCH:
        return {}
    house = data()["buildings"].get(key)
    if house and house.get("plan") and key not in inventory.ITEMS:       # no item to fold it into: what it was built of
        back: dict = {}
        for item, n in [*house["cost"], *data()["plans"][house["plan"]]["cost"]]:
            one = item if isinstance(item, str) else item[0]
            back[one] = back.get(one, 0) + n
        return back
    return None


def first_piece(plan_name: str) -> dict | None:
    """The piece a house stands by: the first one of its plan that has a picture. Its thing is the house in placing.up."""
    pieces_ = [p for p in data()["plans"].get(plan_name or "", {}).get("pieces", ()) if "tilt" not in p]
    return next((p for p in pieces_ if p.get("n") is not None), None) or (      # the same one with and without the other pictures
        next((p for p in pieces_ if mesh_of(p) is not None), None) if on("ALTA_BUILD_MESHES") else None)


def add_items(items: dict) -> list[str]:
    """The folded buildings as items, in the form item_catalog.add_items gives every other item (which leaves kind "building"
    out). Only those whose root script's layout is recorded. -> the keys that are new."""
    from . import item_catalog
    from .producer import ds_asset_id
    new = []
    for key in data()["buildings"]:
        r = item_catalog.rows().get(key)
        if r is None or not r.get("item") or key in items:
            continue
        guid = bytes.fromhex(r["guid"])
        a, b, c, d = (int.from_bytes(guid[n:n + 4], "little") for n in (0, 4, 8, 12))
        entry = dict(asset=r["asset"], asset_id=int(r["id"], 16), guid=(a, b, c, d), guid_bytes=guid, base_recipe=r["base"],
                     base_recipe_id=ds_asset_id(r["base"]), root_script=r["base"] + ":RootScript_Compiled", max_stack=r.get("stack") or 1)
        try:
            if not item_catalog.ready(key, {key: entry}):
                continue
        except Exception:  # noqa: BLE001 - no dictionary: then it cannot be given either
            continue
        items[key] = entry
        new.append(key)
    return new


class Claim:
    """A square of land: `half` each way from the middle, turned by `yaw` degrees."""

    def __init__(self, kind: str, place, yaw: float, number: int | None = None) -> None:
        self.kind, self.place, self.yaw, self.number = kind, tuple(place), float(yaw), number
        self.spec = data()["claims"].get(kind) or {"half": 800.0, "buffer": 50.0, "radius": 1181.2, "most": 1, "cap": 50, "slots": {}}
        self.half = float(self.spec["half"])

    def local(self, x: float, y: float) -> tuple[float, float]:
        way, dx, dy = math.radians(self.yaw), x - self.place[0], y - self.place[1]
        return dx * math.cos(way) + dy * math.sin(way), -dx * math.sin(way) + dy * math.cos(way)

    def holds(self, x: float, y: float) -> bool:
        u, v = self.local(x, y)
        return abs(u) <= self.half and abs(v) <= self.half

    def corners(self) -> list[tuple[float, float]]:
        way, h = math.radians(self.yaw), self.half
        return [(self.place[0] + u * math.cos(way) - v * math.sin(way), self.place[1] + u * math.sin(way) + v * math.cos(way))
                for u, v in ((h, h), (-h, h), (-h, -h), (h, -h))]

    def overlaps(self, other: "Claim") -> bool:
        """Two turned squares overlap: no side of either parts them (the separating-axis rule)."""
        for one, two in ((self, other), (other, self)):
            mine = [one.local(*c) for c in two.corners()]
            if min(u for u, _ in mine) > one.half or max(u for u, _ in mine) < -one.half \
                    or min(v for _, v in mine) > one.half or max(v for _, v in mine) < -one.half:
                return False
        return True

    def size(self) -> str:
        return f"{self.half * 2 / 100:g} m by {self.half * 2 / 100:g} m"


def logs_near(placing, world) -> list:
    """The logs that lie ready within LOGS_NEAR of the player, or on a sled there, the nearest first (ALTA_BUILD_LOGS with ALTA_TIMBER;
    else none). For a building and for a saw (crafting.py)."""
    timber = getattr(placing, "timber", None)
    if timber is None or not on("ALTA_BUILD_LOGS"):
        return []
    here = world.player.position
    near = [p for p in timber.logs if p is not timber.hand and p.step[0] == "log" and math.dist(here[:2], p.pos[:2]) <= LOGS_NEAR]
    return sorted(near, key=lambda p: math.dist(here[:2], p.pos[:2]))


# what a tent's claim takes in place of a thing that needs the ranch. Which thing goes where is READ (`asks`: ClaimTypeRequirements of
# their recipes); that the refusal names the other one is OURS: with a Workbench in the hand nobody can know that there are two
AT_A_TENT = {"workbench": "workbench_cabin", "processing_station_blast_furnace": "processing_station_primitive_furnace",
             "processing_station_tanning_rack_large": "processing_station_tanning_rack_primitive", "storage_cabinet": "storage_crate"}


def at_a_tent(key: str) -> str:
    return f". At a tent there is the {name_of(AT_A_TENT[key])}" if key in AT_A_TENT else ""


class Building:
    """One for each join. Claims and houses are read from what stands (placing.up), so a save that puts things back
    (local_world.py) needs nothing more: tidy() raises the rest of a house round its first piece."""

    def __init__(self, placing) -> None:
        self.placing, self.trade, self.world = placing, placing.trade, placing.world
        self.parts: dict[int, list[int]] = {}            # number of a thing of placing.up -> the things that belong to it
        self.drawn: dict[int, tuple[int, int, int]] = {}  # a house -> pieces (drawn, without a number, left out for room)
        self.free: set[int] = set()                      # houses whose materials are paid (or that a save put back)
        self.ghosts: set[int] = set()                    # what build_place.py only shows: it stands in nobody's way
        self.menu = None                                 # build_menu.Menu, with ALTA_BUILD_MENU
        self._seen: frozenset = frozenset()
        self.items = add_items(inventory.ITEMS) if as_items() else []
        if on():
            self.world.beds = self.beds                  # sim.wakes_up_at asks building.beds_of(world): a hook
        if self.items:
            log.info("[BUILD] %d folded buildings are items now: %s", len(self.items), ", ".join(self.items))

    # -- claims --
    def claims(self) -> list[Claim]:
        out = []
        for number, key in self.placing.up.items():
            kind = "ranch" if key == RANCH else data()["claims_land"].get(key)
            thing = self.world.things.get(number)
            if kind and thing is not None:
                turn = thing.entity.rotation
                out.append(Claim(kind, thing.place, turn[1] if turn else 0.0, number))
        return out

    def claim_at(self, x: float, y: float) -> Claim | None:
        return next((c for c in self.claims() if c.holds(x, y)), None)

    def off_claim(self, what: str) -> str:
        """The refusal for one who is on no claim: where to go if he has one, for only one tent may stand."""
        mine = self.claims()
        return f"{what} on your land claim: " + (f"go to your {mine[0].kind}" if mine else "put up a tent first")

    def asks(self, key: str) -> dict:
        return RANCH_ASKS if key == RANCH else data()["asks"].get(key, {})

    def on_claim(self, claim: Claim) -> list[tuple[int, str]]:
        """What stands on it, without the thing that founded it and without the pieces of houses."""
        out = []
        for number, key in self.placing.up.items():
            thing = self.world.things.get(number)
            if thing is not None and number != claim.number and claim.holds(*thing.place[:2]):
                out.append((number, key))
        return out

    def cap(self, claim: Claim) -> tuple[int, int]:
        """(used, limit) of the claim's furniture limit; limit 0: it has none."""
        there = self.on_claim(claim)
        base = int(claim.spec.get("cap") or 0)
        limit = base and base + sum(data()["buildings"].get(k, {}).get("cap_bonus", 0) for _, k in there)
        return sum(self.cap_cost(k) for _, k in there), limit

    def cap_cost(self, key: str) -> int:
        cost = self.asks(key).get("cap_cost")
        return cost if cost is not None else 0 if key in data()["buildings"] or key == RANCH else 1

    def footprints(self) -> list[tuple[str, float, float, float, tuple]]:
        """(type, x, y, yaw, box) of every building that stands; the tent's floor is 2.5 m each way (OURS: its mesh's size)."""
        out = []
        for number, key in self.placing.up.items():
            b, thing = data()["buildings"].get(key), self.world.things.get(number)
            if b is None or thing is None:
                continue
            origin, yaw = self.origin(key, thing)
            box = data()["plans"][b["plan"]]["box"] if b.get("plan") in data()["plans"] else (-250.0, -250.0, 250.0, 250.0)
            out.append((b["type"], origin[0], origin[1], yaw, tuple(box)))
        return out

    def building_at(self, x: float, y: float, reach: float = 0.0) -> list[str]:
        """The types of the buildings this spot is in (`reach` 0) or nearer than `reach` to."""
        found = []
        for kind, bx, by, yaw, (x0, y0, x1, y1) in self.footprints():
            if reach:
                inside = math.dist((x, y), (bx, by)) < reach
            else:
                way, dx, dy = math.radians(yaw), x - bx, y - by
                u, v = dx * math.cos(way) + dy * math.sin(way), -dx * math.sin(way) + dy * math.cos(way)
                inside = x0 <= u <= x1 and y0 <= v <= y1
            if inside:
                found.append(kind)
        return found

    def check(self, key: str, at: tuple[float, float], yaw: float) -> None:
        """The game's rules for putting `key` up at `at`. Raises Refused. Asked only with ALTA_LAND_CLAIM."""
        asks = self.asks(key)
        x, y = self.world.player.position[:2]
        if asks.get("founds"):
            kind = "ranch" if key == RANCH else data()["claims_land"].get(key)
            if kind is None:
                return
            new, mine = Claim(kind, (*at, 0.0), yaw), self.claims()
            if asks.get("one_of_type") and sum(c.kind == kind for c in mine) >= int(new.spec.get("most", 1)):
                raise Refused(f"you have a {kind} already: take it down first")
            if any(new.overlaps(c) for c in mine):
                raise Refused("that claim would lie over your other claim")
            land, reach = self.placing.land, float(new.spec["radius"]) + float(data()["world"].get("DistanceFromWater", 1000.0))
            if land is not None:
                steps = max(2, int(reach // 500))
                for i in range(-steps, steps + 1):
                    for j in range(-steps, steps + 1):
                        px, py = at[0] + i * reach / steps, at[1] + j * reach / steps
                        height = land.at(px, py) if math.dist((px, py), at) <= reach else None
                        if height is not None and height < LOWEST_GROUND:
                            raise Refused(f"a {kind}'s claim has to be {reach / 100:.0f} m from the water")
            return
        here = self.claim_at(x, y)
        if asks.get("claim"):
            if here is None:
                there = next((c.kind for c in self.claims() if c.kind in (asks.get("on") or (c.kind,))), None)
                if there is not None:                    # they have one and are not on it
                    raise Refused(f"{name_of(key)} has to stand on your land claim: go to your {there}")
                if asks.get("on") and "tent" not in asks["on"]:      # it said "put up a tent first" here, and then refused it at the tent
                    raise Refused(f"{name_of(key)} has to stand on your ranch: found one first" + at_a_tent(key))
                raise Refused(f"{name_of(key)} has to stand on your land claim: put up a tent first"
                              + (", or found a ranch with /build ranch" if on() else " (the tent's picture needs ALTA_BUILDING=1)"))
            if asks.get("on") and here.kind not in asks["on"]:
                raise Refused(f"{name_of(key)} cannot stand on a {here.kind}'s claim: it needs a {' or a '.join(asks['on'])}"
                              + (at_a_tent(key) if here.kind == "tent" else ""))
            most = asks.get("most")
            if most and sum(k == key for _, k in self.on_claim(here)) >= most:
                raise Refused(f"only {most} {name_of(key)} can stand on one claim")
            if not here.holds(*at):
                raise Refused("that spot is outside your claim")
            used, limit = self.cap(here)
            if limit and self.cap_cost(key) and used + self.cap_cost(key) > limit:
                raise Refused(f"your claim is full: {used} of {limit} things stand on it")
        house = data()["buildings"].get(key)
        if house is not None and house.get("plan") and here is not None:       # INFERRED from BuildingSlotConfigs: one of a type
            room = int(here.spec.get("slots", {}).get(house["type"], 0))
            have = sum(data()["buildings"].get(k, {}).get("type") == house["type"] for _, k in self.on_claim(here))
            if have >= room:
                raise Refused(f"a {here.kind}'s claim has no place for a{'nother' if room else ''} {name_of(key)}"
                              + ("" if room or here.kind == "ranch" else ": that needs a ranch"))
        need = asks.get("building")
        if need:
            types = self.building_at(*at, reach=float(asks.get("near") or 0.0))
            if not types or (need is not True and not set(need) & set(types)):
                raise Refused(f"{name_of(key)} has to stand {'near' if asks.get('near') else 'in'} a {'building' if need is True else need[0]}")
        if key in data()["kit"] and here is None:        # INFERRED: build mode, the only way to a kit piece, opens on a claim
            raise Refused(self.off_claim("a kit piece has to stand"))

    def may_take(self, number: int, key: str) -> None:
        """DR_Component_PickupValidator_RequireNoBuildings (the ranch claim): not while a building stands on it."""
        if not on("ALTA_LAND_CLAIM") or key != RANCH:
            return
        claim = next((c for c in self.claims() if c.number == number), None)
        if claim and any(k in data()["buildings"] for _, k in self.on_claim(claim)):
            raise Refused("a building stands on the ranch: take that down first")

    # -- what belongs to a thing: the pieces of a house, the tent's mailbox --
    def is_part(self, number: int) -> bool:
        if number in self.ghosts:
            return True
        if any(number in numbers for numbers in self.parts.values()):
            return True
        return bool((row(self.placing.up.get(number, "")) or {}).get("plan"))    # the first piece of a house

    def anchor(self, key: str) -> dict | None:
        return first_piece((data()["buildings"].get(key) or {}).get("plan"))

    def origin(self, key: str, thing) -> tuple[tuple[float, float, float], float]:
        """Where the house's own zero point is and how it is turned, from its first piece."""
        turn = thing.entity.rotation
        yaw, first = (turn[1] if turn else 0.0), self.anchor(key)
        if first is None:
            return tuple(thing.place), yaw
        yaw -= first["yaw"]
        way, (u, v, w) = math.radians(yaw), first["at"]
        return (thing.place[0] - (u * math.cos(way) - v * math.sin(way)), thing.place[1] - (u * math.sin(way) + v * math.cos(way)),
                thing.place[2] - w), yaw

    @staticmethod
    def _at(origin, yaw: float, at) -> tuple[float, float, float]:
        way = math.radians(yaw)
        return (round(origin[0] + at[0] * math.cos(way) - at[1] * math.sin(way), 1),
                round(origin[1] + at[0] * math.sin(way) + at[1] * math.cos(way), 1), round(origin[2] + at[2], 1))

    def _stand(self, mesh: int, place, yaw: float, flip: bool = False, tilt=None) -> int | None:
        from . import build_far, build_solid, loot, placing      # ALTA_BUILD_SOLID; ALTA_BUILD_FAR: far pieces make room
        build_far.room()
        try:
            script, bits, values = build_solid.piece(loot.placed(mesh), mesh)
            spawn = loot._spawn(loot.BAG_CARRIER, (script, bits | (placing.SOLID if on("ALTA_PLACE_SOLID") else 0), values),
                                place, round(yaw % 360.0, 1))    # ALTA_PLACE_SOLID: every piece of a house, not only the first one
            if flip:
                spawn.scale = (-1.0, 1.0, 1.0)
            more, room = NUMBER_BITS if MESH_FIRST <= mesh <= MESH_LAST else 0, self.world.room_bits
            if more and room is not None and self.world.used_bits() + self.world.bits_of(spawn) + more > self.world.thing_room:
                raise ValueError("there is no room for its announced number")
            thing = self.world.add_thing(spawn)
            thing.bits += more                           # the room is given back when the piece goes
            if tilt:
                thing.entity.rotation = (float(tilt[0]), round(yaw % 360.0, 1), float(tilt[1]))
            return thing.number
        except ValueError as ex:                         # no room in the messages, no recorded layout
            log.info("[BUILD] a piece is left out: %s", ex)
            return None

    def tidy(self) -> None:
        """What stands decides what belongs to it: new houses get their pieces, tents their mailbox;
        what is gone takes its things along. Cheap while nothing changed."""
        now = frozenset((n, k) for n, k in self.placing.up.items() if n in self.world.things)
        if now == self._seen:
            return
        self._seen = now
        for number in [n for n in self.parts if n not in self.world.things]:
            for part in self.parts.pop(number):
                self.world.remove_thing(part)
            self.drawn.pop(number, None)
            self.free.discard(number)
            self._unname()
        if not on():
            return
        for number, key in sorted(now):
            if number in self.parts:
                continue
            thing, mine = self.world.things[number], []
            self.parts[number] = mine
            b = data()["buildings"].get(key)
            origin, yaw = self.origin(key, thing)
            if b and b.get("plan"):
                self._raise(number, key, origin, yaw, mine)
            for extra in (b or {}).get("objects", ()) if b and not b.get("plan") else ():     # the tent's mailbox
                picture = (row(extra["key"], _trade_row(extra["key"])) or {}).get("mesh")
                if picture is not None:
                    place = self._at(origin, yaw, extra["at"])
                    part = self._stand(picture, (*place[:2], round(self.placing._ground(*place[:2]) + extra["at"][2], 1)), yaw)
                    if part is not None:
                        mine.append(part)

    def _unname(self) -> None:
        """An announced mesh is in every message: those that no standing house needs go (a number keeps its meaning)."""
        from . import producer
        plans = [data()["buildings"].get(k, {}).get("plan") for n, k in self.placing.up.items() if n in self.world.things]
        used = {p.get("mesh") for plan_ in plans if plan_ for p in data()["plans"][plan_]["pieces"]}
        for name, (number, path) in (_meshes or {}).items():
            if name not in used and producer.ANNOUNCED.get(number) == producer.ds_asset_id(path):
                del producer.ANNOUNCED[number]

    def _raise(self, number: int, key: str, origin, yaw: float, mine: list) -> None:
        plan_ = data()["plans"][data()["buildings"][key]["plan"]]
        first, most = self.anchor(key), max(1, switches.number("ALTA_BUILD_PIECES", MOST_PIECES, int))
        drawn, blind, left = 1, 0, 0
        from . import producer
        told = {n for n in producer.ANNOUNCED if MESH_FIRST <= n <= MESH_LAST}      # by a piece that stands, here or in another house
        for piece in plan_["pieces"]:
            if piece is first:
                continue
            mesh, turned, before = mesh_of(piece), on("ALTA_BUILD_FLIP"), drawn
            if mesh is None or "tilt" in piece and not turned:
                blind += 1
            elif drawn >= most or left:
                left += 1
            else:
                part = self._stand(mesh, self._at(origin, yaw, piece["at"]), yaw + piece["yaw"], turned and bool(piece.get("flip")),
                                   piece.get("tilt"))
                if part is None:
                    left += 1
                else:
                    mine.append(part)
                    if piece["kit"] == "kit_piece_door":
                        self.world.things[part].entity.is_door = -1 if piece.get("flip") else 1       # build_menu.doors
                    drawn += 1
            if mesh is not None and MESH_FIRST <= mesh <= MESH_LAST and mesh not in told:
                if drawn > before:
                    told.add(mesh)
                else:                                    # mesh_of announced it, and nothing that stands shows it
                    producer.ANNOUNCED.pop(mesh, None)
        self.drawn[number] = (drawn, blind, left)
        log.info("[BUILD] %s (entity %d): %d of %d pieces drawn, %d have no picture number, %d left out for room",
                 key, number, drawn, len(plan_["pieces"]), blind, left)

    # -- what placing.py asks --
    def cost(self, key: str, new: bool) -> list:
        """What standing this building takes: new, its recipe and every piece; out of the folded item, the unpack recipe."""
        b = data()["buildings"].get(key)
        if b is None or not b.get("plan"):
            return []
        if not new:
            return [list(c) for c in data().get("unpack") or []]
        out: dict = {}
        for item, n in [*b["cost"], *data()["plans"][b["plan"]]["cost"]]:
            k = tuple(item) if isinstance(item, list) else item
            out[k] = out.get(k, 0) + n
        return [[list(k) if isinstance(k, tuple) else k, n] for k, n in out.items()]

    def pay(self, costs: list) -> None:
        if not costs:
            return
        bag = self.trade.bag
        take, short = plan(bag, costs)
        if short:
            raise Refused("that takes " + takes(costs) + "; you lack " + missing(short))
        take_out(bag, take)
        self.trade.changed()

    def up_said(self, number: int, key: str) -> str:
        """After placing.put_up: the rest of the thing, and what the player reads more."""
        self.tidy()
        said = ""
        b = data()["buildings"].get(key)
        kind = "ranch" if key == RANCH else data()["claims_land"].get(key)
        if kind:
            claim = Claim(kind, self.world.things[number].place, 0.0)
            said += f" The land {claim.half / 100:g} m around it is your claim now ({claim.size()})."
        if b and b.get("plan"):
            drawn, blind, left = self.drawn.get(number, (1, 0, 0))
            total = drawn + blind + left
            said += f" {drawn} of its {total} pieces are drawn" + (f"; {blind} have no picture the server can send" if blind else "") \
                    + (f"; {left} are left out, there is no room for more things" if left else "") + "."
            events.tell("build", item=key, type=b["type"])
        return said

    def use(self, number: int, key: str) -> str | None:
        """F at a thing that is no station. None: placing.py's own line."""
        kind = "ranch" if key == RANCH else data()["claims_land"].get(key)
        if kind:
            claim = next(c for c in self.claims() if c.number == number)
            used, limit = self.cap(claim)
            return f"{name_of(key) if key != RANCH else 'Ranch'}: your claim, {claim.size()}. {used}" + (f" of {limit}" if limit else "") \
                   + " things stand on it. /build tells what you can build here."
        if key in data()["beds"]:
            return f"{name_of(key)}: your bed. When you die nearer to it than to your trail, you wake up here."
        if key in data()["buildings"] and number in self.drawn:
            drawn, blind, left = self.drawn[number]
            return f"{name_of(key)}: {drawn} of {drawn + blind + left} pieces are drawn. P " \
                   + ("folds it up again." if key in inventory.ITEMS else "takes it down and gives its materials back.")
        if key in data()["seats"]:
            from . import sitting                        # ALTA_SIT, where the emotes are on
            return sitting.seat(name_of(key)) or f"{name_of(key)}: sitting is not built yet."
        return None

    def beds(self) -> list[tuple[float, float, float]]:
        """Where the player's beds stand (respawn.choose takes them as `beds`)."""
        from . import build_solid                        # ALTA_BUILD_SOLID: beside a solid bed; its own place without it
        return [build_solid.beside(self, n) for n, k in self.placing.up.items() if k in data()["beds"] and n in self.world.things]

    # -- /build --
    def command(self, text: str) -> str:
        if not on():
            raise Refused("building is switched off (ALTA_BUILDING=1)")
        word, _, rest = text.strip().partition(" ")
        if self.menu is not None and (said := self.menu.command(word.lower(), rest.strip())) is not None:
            return said
        word, rest = word.lower(), rest.strip()
        if word in ("", "help", "list", "plans"):
            return self.listing()
        if word == "claim":
            return self.claim_said()
        if word == "ranch":
            return self.placing.put_up(RANCH)
        if word == "furnish":
            return self.furnish(rest)
        if word == "piece":
            return self.piece(rest)
        if word == "cost":
            return self.price(rest)
        return self.build(text)

    def _buildable(self) -> dict:
        return {k: b for k, b in data()["buildings"].items() if b.get("plan") and self.anchor(k) is not None}

    def listing(self) -> str:
        names = sorted({b["name"] for b in self._buildable().values()})
        return ("You can build: " + ", ".join(names) + ".\n/build cost cabin: what it takes. /build cabin: builds it in front of you. "
                "/build ranch: founds a ranch here. /build claim: your land. /build piece: single walls and floors. /build furnish: furniture.")

    def price(self, text: str) -> str:
        key = find(text, self._buildable())
        plan_ = data()["plans"][data()["buildings"][key]["plan"]]
        return (f"{name_of(key)}: {len(plan_['pieces'])} pieces, {plan_['with_number']} of them with a picture. It takes "
                + takes(self.cost(key, True)) + ".")

    def build(self, text: str) -> str:
        """A new building in front of the player: the materials are taken, then it stands."""
        return self.raise_house(find(text, self._buildable()))

    def raise_house(self, key: str, pose=None) -> str:
        """`pose`: placing.Pose of its first piece, where build_menu.py showed it; None: in front of the player."""
        self.trade.awake()
        from . import station_work                       # ALTA_STATION_WORK=blueprints: Refused without its scroll; nothing while off
        station_work.ask_blueprint(key)
        self.placing.spot(self.placing.row(key), key=key, pose=pose)     # where it may not stand, before what it costs
        costs, bag = self.cost(key, True), self.trade.bag
        rest, logs = self.with_logs(costs)
        _, short = plan(bag, rest)
        if short:
            raise Refused(f"{name_of(key)} takes {takes(costs)}; you lack {missing(short)}"
                          + (f" ({len(logs)} logs lie ready)" if logs else ""))
        said = self.placing.put_up(key, paid=True, pose=pose)            # refuses before anything is taken
        self.pay(rest)
        for piece in logs:
            self.placing.timber.logs.remove(piece)
            self.placing.timber.hide(piece)
        return said + (f" {len(logs)} logs went into it." if logs else "")

    def with_logs(self, costs: list) -> tuple[list, list]:
        """ALTA_BUILD_LOGS=1 with ALTA_TIMBER: a log never comes into the backpack (timber.py: it is carried or lies on a sled),
        so without this no house could be paid. OURS: logs that lie within LOGS_NEAR of the player, or on a sled there, count;
        in the game they are carried to the building's stockpile one by one. -> (what the backpack must pay, the logs taken)."""
        near = logs_near(self.placing, self.world)
        if not near:
            return costs, []
        rest, used = [], []
        for keys, n in costs:
            if "log" in ([keys] if isinstance(keys, str) else keys):
                take = near[:int(n)]
                near, used, n = near[len(take):], used + take, n - len(take)
            if n > 0:
                rest.append([keys, n])
        return rest, used

    def claim_said(self) -> str:
        mine = self.claims()
        if not mine:
            return "You have no land claim. Put up a tent (16 m by 16 m), or found a ranch with /build ranch (80 m by 80 m)."
        x, y = self.world.player.position[:2]
        lines = []
        for c in mine:
            used, limit = self.cap(c)
            far = math.dist((x, y), c.place[:2]) / 100.0
            lines.append(f"{c.kind.capitalize()}: {c.size()}, {used}" + (f" of {limit}" if limit else "") + " things on it, "
                         + ("you stand on it" if c.holds(x, y) else f"its middle is {far:.0f} m from you") + ".")
        return "\n".join(lines) + ("" if on("ALTA_LAND_CLAIM") else "\nThe claim rules are not asked (ALTA_LAND_CLAIM=1).")

    def piece(self, text: str) -> str:
        can = {k: v for k, v in data()["kit"].items() if v.get("mesh")}
        if not text:
            return f"{len(can)} kit pieces have a picture, for example: " + ", ".join(sorted(v["name"] for v in can.values())[:25]) \
                   + ".\n/build piece wall4m puts one up; P takes it down and gives the material back."
        names = {k: v["name"].lower() for k, v in can.items()}
        word = " ".join(text.lower().replace("_", " ").split())
        found = [k for k, n in names.items() if n == word] or [k for k, n in names.items() if word in n or word in k.replace("_", " ")]
        if not found:
            raise Refused(f"no kit piece is called {text!r}; /build piece lists some")
        if len(found) > 1 and word not in (names[k] for k in found):
            raise Refused(f"{text!r} can be " + ", ".join(sorted(can[k]["name"] for k in found)[:10]))
        key, costs = found[0], [list(c) for c in can[found[0]]["cost"]]
        self.trade.awake()
        self.placing.spot(self.placing.row(key), key=key)
        _, short = plan(self.trade.bag, costs)
        if short:
            raise Refused(f"{can[key]['name']} takes {takes(costs)}; you lack {missing(short)}")
        said = self.placing.put_up(key)
        self.pay(costs)
        return said

    def furnish(self, text: str) -> str:
        """The furnish menu of build mode as a chat line: made on the spot, on your claim, out of the backpack."""
        recipes = data()["furnish"]
        can = {k: r for k, r in recipes.items() if r["item"] in inventory.ITEMS}
        if not text:
            return (f"{len(can)} things can be furnished, for example: " + ", ".join(sorted({name_of(r['item']) for r in can.values()})[:25])
                    + ".\n/build furnish chair makes one; with a name and 'cost' it tells what it takes.")
        tells = text.lower().endswith(" cost")
        text = text[:-5] if tells else text
        by_item = {r["item"]: k for k, r in can.items()}
        r = can[by_item[find(text, by_item)]]
        if tells:
            return f"{name_of(r['item'])} takes {takes(r['costs'])}."
        self.trade.awake()
        if on("ALTA_LAND_CLAIM") and self.claim_at(*self.world.player.position[:2]) is None:
            raise Refused(self.off_claim("furnishing is done"))
        from . import station_work                       # ALTA_STATION_WORK=blueprints
        station_work.ask_blueprint(r["item"])
        costs = [list(c) for c in r["costs"]]
        take, short = plan(self.trade.bag, costs)
        if short:
            raise Refused(f"{name_of(r['item'])} takes {takes(costs)}; you lack {missing(short)}")
        take_out(self.trade.bag, take)
        self.trade.changed()
        left = self.trade.hand_over({r["item"]: r["count"]})
        events.tell("craft", item=r["item"], count=r["count"])
        return f"Made {pieces(r['count'], r['item'])}." + (f" {left}" if left else "") \
               + (" /place puts it up." if r.get("placeable") else "")


def _trade_row(key: str) -> dict | None:
    from .trade import data as trade_data
    return trade_data()["placed"].get(key)


def attach(placing) -> Building | None:
    """placing.Placing asks once per join. None with both switches off: then placing.py is what it was."""
    try:
        share()
    except Exception as ex:  # noqa: BLE001 - must not keep the player out
        log.warning("[BUILD] the rows could not be shared with trade.json: %s: %s", type(ex).__name__, ex)
    if not (on() or on("ALTA_LAND_CLAIM")):
        return None
    try:
        made = Building(placing)
        if on("ALTA_BUILD_MENU"):
            from . import build_menu
            made.menu = build_menu.attach(made)
        return made
    except Exception as ex:  # noqa: BLE001 - must not keep the player out
        log.warning("[BUILD] no building: %s: %s", type(ex).__name__, ex)
        return None


BESIDE = 150.0                                           # OURS: units from a bed's middle: a double bed is about 2 m long


def beside(world, bed) -> tuple:
    """Where one wakes up at a bed that is solid (ALTA_PLACE_SOLID): beside it, not in it. The first side with nothing in the way."""
    x, y, z = bed
    turn = next((t.entity.rotation[1] for t in world.things.values() if tuple(t.place) == tuple(bed) and t.entity.rotation), 0.0)
    for side in (90.0, -90.0, 0.0, 180.0):
        way = math.radians(turn + side)
        at = (round(x + BESIDE * math.cos(way), 1), round(y + BESIDE * math.sin(way), 1), z)
        if all(math.dist(at[:2], t.place[:2]) >= 90.0 or abs(t.place[2] - z) > 200.0 for t in world.things.values()):
            return at
    return tuple(bed)


def beds_of(world) -> list:
    """For sim.wakes_up_at: the beds of whoever plays in this world, [] when building is off."""
    found = getattr(world, "beds", None)
    try:
        beds = list(found()) if found else []
        from . import build_solid
        if build_solid.on("things"):                     # Building.beds has moved them aside already, past walls too: not twice
            return beds
        return [beside(world, bed) for bed in beds] if on("ALTA_PLACE_SOLID") else beds
    except Exception:  # noqa: BLE001 - waking up must not fail on a bed
        log.exception("[BUILD] the beds could not be read")
        return []


if as_items():                                           # as early as the item list is asked: a saved backpack may hold one
    try:
        add_items(inventory.ITEMS)
    except Exception:  # noqa: BLE001 - the join's Building tries again and says why
        log.exception("[BUILD] the folded buildings could not be made items yet")
