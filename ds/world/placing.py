"""Putting things up: a right click on a campfire in the backpack, "/place campfire", or what "/craft tent" makes.

Rules READ in the game's scripts (DR_Component_InteractivePlacement and the validators, see
project-status/swarm-findings/living-world-2026-12-22/building-shops-and-crafting.md): not steeper than 40 degrees (a tent 15), a
campfire at least a metre from the water; a campfire gives its materials back when it is taken down, other things come back
as they are. In the game most furniture wants a land claim of the player's, and some a house. This server has neither, so
those rules are left out. The game also shows a ghost of the thing that is moved before it is put down; here it stands 3 m in
front of the player at once, turned to them.

What the game gets is a thing like a dropped sack, which was SEEN drawn, with another picture in it (loot.placed): the
placeable script 36 on the plain item recipe.
  ALTA_PLACE_PAINTED=1   also things whose picture can be painted (tent, sign, some beds): it lies in another member of the
                         same value, READ, and was never sent
  ALTA_PLACE_SOLID=1     bit 47 of script 36, "it has collision" (READ; SEEN at doors and ladders): one cannot walk through them then,
                         also not through the pieces of a house. What the build menu only shows is never solid
  ALTA_PLACE_OWN=1       the thing's own recipe in place of the plain one, never sent. With ALTA_BUILDING=1 also the 30
                         things whose mesh has no number: only their own recipe knows the picture, so no mesh is sent
                         (INFERRED from script 36: its params start as the recipe's InitialStaticMeshParams)
  ALTA_BUILDING=1        building.py: buildings, kit pieces, more pictures, the tent's claim; ALTA_LAND_CLAIM=1: the game's
                         rules "on your claim", "in a building", the claim's limit. Off: this module is what it was.
                         ALTA_BUILDING_ITEMS=1 (with ALTA_BUILDING): the folded buildings as backpack items, never sent.
  ALTA_HORSE_TACK=1      the Horse Tack table has a picture and can be put up: its own mesh, announced by its path, the form of
                         furnish.py's Icebox (ALTA_FURNISH=icebox). Needs ALTA_BUILDING=1. NOT SEEN: this mesh was never sent. Off
                         without it: the table is one of the things without a picture, as before.

NO PICTURE (28 December 2026, the owner's play: a right click on Horse Tack and two clicks in its menu, and nothing was shown). 40 of
the 147 things have no picture the server may send. put_up() said "the server cannot show that one yet", which red_texts.py keeps
off the HUD as "no fault of the player's"; with the chat lines off the player read nothing at all. Now put_up() says NO_PICTURE with
the thing's name, and red_texts.py has a row for it: one fixed line on the HUD, at every try. picture() itself says what it said:
the lists that only ask (the build menu, crafting) still keep quiet."""
from __future__ import annotations

import logging
import math
import os

from typing import NamedTuple

from . import building, events, inventory
from .terrain import LOWEST_GROUND
from .trade import Refused, data, find, name_of, plan, take_out
from .. import switches

log = logging.getLogger("ds.placing")

AHEAD, REACH = 300.0, 350.0                              # units in front of the player; how near one has to be to use it
APART = 120.0                                            # a thing stands no nearer than this to another
STEEPEST = 40.0                                          # degrees
MOST_UP = 40                                             # things that stand at the same time: each is in every message
MOST_KIT = 120                                           # OURS: pieces of walls and floors, with ALTA_BUILD_MENU
PAINTED, SOLID = 1, 1 << 47                              # member of STU_StaticMeshParams; branch bit of script 36
NO_PICTURE = "the server has no picture of it"           # red_texts.py has its row; "cannot show" stays off the HUD
TACK = "horse_tack"                                      # READ all_DCR.txt 52643 DCR_HorseTack: InitialStaticMeshParams StaticMesh; the
TACK_MESH = "/Game/Alta/Gameplay/WorldObjects/Workbench/HorseTack/SM_Gameplay_HorseTack_Table.SM_Gameplay_HorseTack_Table"   # path: allpaths.txt


def _on(name: str) -> bool:
    return switches.on(name, other=True)


def picture(row: dict) -> tuple:
    """Script 36 for this thing. Raises Refused when its picture was never tried in the game."""
    from . import build_more, build_solid                # ALTA_BUILD_SOLID; the same picture without it
    build_more.announce(row)                             # ALTA_BUILD_MORE=unlocks
    from . import furnish
    row = furnish.ready(row)                             # ALTA_FURNISH: its number; the same row without it
    from . import build_far
    build_far.room()                                     # ALTA_BUILD_FAR: far pieces make room; nothing without it
    return build_solid.picture(_picture(row), row)


def _picture(row: dict) -> tuple:
    from . import loot
    from .inventory import AssetRef, StructOf
    if "mesh" in row:
        script, bits, values = loot.placed(row["mesh"])
        return script, bits | (SOLID if _on("ALTA_PLACE_SOLID") or row.get("solid") else 0), values      # "solid": ladders.py
    if "plan" in row:                                    # a house: the first kit piece that has a picture (building.py)
        first = building.first_piece(row["plan"])
        if first is None:
            raise Refused("the server cannot show that one yet")
        script, bits, values = loot.placed(building.mesh_of(first))
        return script, bits | (SOLID if _on("ALTA_PLACE_SOLID") else 0), values
    if "own" in row:                                     # its mesh has no number: only its own recipe knows it
        if not _on("ALTA_PLACE_OWN"):
            raise Refused("the server cannot show that one yet")
        return loot.PLACEABLE, loot.PLACED_BITS, {loot.PLACED_SCENE: loot.PLACED_DRAWS, loot.IS_PLACED: True}
    if not _on("ALTA_PLACE_PAINTED"):
        raise Refused("the server cannot show that one yet")
    script, bits, values = loot.placed(0)
    return script, bits, {**values, loot.PLACED_MESH: StructOf(loot.PLACE_PARAMS, loot.PLACE_PARAMS_MEMBERS, {PAINTED: AssetRef(row["painted"])})}


class Pose(NamedTuple):
    """Where build_place.py showed a thing before it is put up."""
    at: tuple                                            # x, y, z
    yaw: float
    rules: bool = True                                   # ask the claim rules whatever ALTA_LAND_CLAIM says
    far: float = 2_500.0                                 # READ: tents and buildings are placed up to 2,500 units ahead


class Placing:
    aside: frozenset = frozenset()                       # tent.Tent.aside: things that move with what is placed now; they are in nobody's way

    def __init__(self, trade) -> None:
        self.trade, self.world = trade, trade.world
        self.up: dict[int, str] = {}                     # number of the thing in the world -> which one it is
        self.world.placing = self                        # encounters.py: no camp of bandits comes where he has put something up
        self.land = getattr(trade.loot, "land", None)
        if self.land is None:
            from .loot import _land
            self.land = _land()
        from . import big_sled                           # ALTA_BIG_SLED: one thing more that can be put up
        big_sled.prepare()
        self.building = building.attach(self)            # None without ALTA_BUILDING and ALTA_LAND_CLAIM

    # -- where --
    def _ground(self, x: float, y: float) -> float:
        known = self.land.at(x, y) if self.land else None
        return self.world.approximate_ground_height(x, y) if known is None else known

    def _spot_at(self, row: dict, key: str | None, pose: Pose) -> tuple[float, float, float]:
        """spot() for a place that was chosen: its height is the chooser's (a floor, the top of a wall)."""
        at, kit = tuple(pose.at[:2]), bool(row.get("kit"))
        x, y, z = self.world.player.position
        far = math.dist(at, (x, y))
        if far > pose.far + 100.0:
            raise Refused("that is too far away")
        ground = self._ground(*at)
        if abs(ground - z) > 300 + far / 2:
            raise Refused("the ground there is too far up or down")
        slope = self.land.slope(*at) if self.land else None
        if slope is not None:
            if not kit and slope > (row.get("tilt") or STEEPEST):
                raise Refused("it is too steep there")
            away = 100.0 * row.get("water", 0)
            if min(self._ground(at[0] + away * dx, at[1] + away * dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)) < LOWEST_GROUND:
                raise Refused("that is too near the water")
        if key is not None and self.building is not None and (pose.rules or _on("ALTA_LAND_CLAIM") or building.asks_always(key)):
            self.building.check(key, at, pose.yaw)
        if not kit:                                      # kit pieces touch each other: build_place.py has their own rule
            from . import furnish
            for number, thing in self.world.things.items():
                if thing.kind == "animal" or number in self.aside or self.building is not None and (
                        self.building.is_part(number) or self.up.get(number) in building.data()["kit"]):
                    continue
                if furnish.beside(row, self.up.get(number), pose.at, thing.place):      # ALTA_FURNISH=props: a prop on a table
                    continue
                if math.dist(at, thing.place[:2]) < APART and abs(thing.place[2] - pose.at[2]) < 200:
                    raise Refused("something of yours stands there already" if number in self.up else "something stands there already")
        return tuple(round(float(v), 1) for v in pose.at)

    def spot(self, row: dict, ahead: float = AHEAD, key: str | None = None, pose: Pose | None = None) -> tuple[float, float, float]:
        """The place in front of the player. Refused: it is too steep, in the water, or something stands there; with
        ALTA_LAND_CLAIM and a `key` also what the game's claim rules refuse."""
        if pose is not None:
            return self._spot_at(row, key, pose)
        x, y, z = self.world.player.position
        way = math.radians(self.trade.yaw)
        at = (round(x + ahead * math.cos(way), 1), round(y + ahead * math.sin(way), 1))
        ground = round(self._ground(*at), 1)
        if abs(ground - z) > 300:
            raise Refused("the ground in front of you is too far up or down")
        slope = self.land.slope(*at) if self.land else None
        if slope is not None:                            # else it is not known, and the player stands there anyway
            if slope > (row.get("tilt") or STEEPEST):
                raise Refused("it is too steep there")
            away = 100.0 * row.get("water", 0)           # metres to the nearest water
            if min(self._ground(at[0] + away * dx, at[1] + away * dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)) < LOWEST_GROUND:
                raise Refused("that is too near the water")
        if key is not None and self.building is not None and (_on("ALTA_LAND_CLAIM") or building.asks_always(key)):
            self.building.check(key, at, round(self.trade.yaw + 180.0, 1))
        for number, thing in self.world.things.items():  # run 231544: a campfire went up round the barrel at the start
            if self.building is not None and self.building.is_part(number):
                continue                                 # the floor and the walls of a house: things stand in it
            if thing.kind != "animal" and math.dist(at, thing.place[:2]) < APART:
                raise Refused("something of yours stands there already" if number in self.up else
                              "something stands there already; turn a little or take a step")
        return (*at, ground)

    # -- putting up --
    def row(self, key: str) -> dict:
        from . import candle                             # ALTA_CANDLE: the candle without a mine
        if (light := candle.row(key)) is not None:
            return light
        row = data()["placed"].get(key)
        if self.building is not None:
            row = building.row(key, row)
        if row is None:
            raise Refused(f"{name_of(key)} cannot be put up, or the server does not know its picture")
        if key == TACK and "own" in row and "mesh" not in row and _on("ALTA_HORSE_TACK"):
            row = {**{k: v for k, v in row.items() if k != "own"}, "prop": TACK_MESH}      # furnish.ready gives it its number when it is shown
        from . import build_solid                        # ALTA_BUILD_SOLID: the tent, a rug; the same row without it
        return build_solid.mark(row, key)

    @staticmethod
    def _shown(key: str, row: dict) -> tuple:
        """picture(row) of a thing that is to stand now. One without a picture: a sentence that is said on the HUD (see NO PICTURE)."""
        try:
            return picture(row)
        except Refused as ex:
            if "cannot show" not in str(ex):
                raise
            raise Refused(f"{name_of(key)} cannot be put up yet: {NO_PICTURE}") from None

    def _full(self, row: dict, key: str | None = None) -> bool:
        """MOST_UP things stand. With the build menu the pieces of a house one builds oneself are counted for themselves."""
        if self.building is None or self.building.menu is None:
            return len(self.up) >= MOST_UP
        kits = sum(key in building.data()["kit"] for key in self.up.values())
        from . import build_far                          # ALTA_BUILD_FAR: more of them; the same number without it
        return kits >= build_far.kits(MOST_KIT) if row.get("kit") else build_far.full(self, key, len(self.up) - kits)

    def put_up(self, key: str, ahead: float = AHEAD, paid: bool = False, pose: Pose | None = None) -> str:
        """In front of the player, without asking whether they have one. -> what they read. Raises Refused.
        `paid`: a building whose materials the caller takes (building.py); else standing a folded one costs the unpack recipe."""
        from . import loot, spawns
        self.trade.awake()
        row = self.row(key)
        if self._full(row, key):
            from . import build_far
            raise Refused(f"{build_far.kits(MOST_KIT) if row.get('kit') and self.building.menu is not None else build_far.refused_at(self, key)} things stand already; take one down first")
        own = _on("ALTA_PLACE_OWN") and key in spawns.RECIPES and not (row.get("stand_in") or row.get("plan") or row.get("kit"))
        if "own" in row and "mesh" not in row and _on("ALTA_PLACE_OWN") and (not own or spawns.RECIPES[key].needs):
            raise Refused(f"{name_of(key)} cannot be put up yet: {NO_PICTURE}")
        costs = self.building.cost(key, False) if self.building is not None and row.get("plan") and not paid else []
        whole, (costs, logs) = costs, self.building.with_logs(costs) if costs else ([], [])      # a log never comes into the backpack
        if costs and plan(self.trade.bag, costs)[1]:
            from .trade import missing
            raise Refused(f"unpacking {name_of(key)} takes {building.takes(whole)}; you lack {missing(plan(self.trade.bag, costs)[1])}")
        try:
            spawn = loot._spawn(key if own else loot.BAG_CARRIER, self._shown(key, row), self.spot(row, ahead, key, pose),
                                round(self.trade.yaw + 180.0 if pose is None else pose.yaw % 360.0, 1))
            if row.get("scale"):                         # big_sled.py
                spawn.scale = (float(row["scale"]),) * 3
            number = self.world.add_thing(spawn).number
        except Refused:
            raise
        except ValueError as ex:                         # no room in the messages, or a layout that was never recorded
            if self.building is None:
                raise
            raise Refused(str(ex)) from None
        self.up[number] = key
        from . import mine                               # ALTA_MINE: a candle in the ranch's mine
        events.tell("place", item=key, **mine.place_facts(self, spawn.location))
        self.trade._told.add(number)                     # who put it there knows
        log.info("[PLACE] %s is entity %d at %.0f,%.0f,%.0f", key, number, *spawn.location)
        said = f"{name_of(key)} is up. P takes it down again" + (", F shows what you can make at it." if row.get("station") else ".")
        if self.building is None:
            return said
        if costs:
            self.building.pay(costs)
        for piece in logs:
            self.timber.logs.remove(piece)
            self.timber.hide(piece)
        return said + self.building.up_said(number, key)

    def _take_one(self, key: str, slot: int | None = None) -> None:
        bag = self.trade.bag
        if slot is None:
            take, short = plan(bag, [[key, 1]])
            if short:
                raise Refused(f"you have no {name_of(key)}")
        else:
            take = {slot: 1}
        take_out(bag, take)
        self.trade.changed()

    def place(self, text: str) -> str:
        """/place: one out of the backpack."""
        bag = self.trade.bag
        known = data()["placed"] if self.building is None else {**data()["placed"], **building.data()["placed"]}
        mine = [k for _, k, _ in bag.slots.values() if k in known]
        if not text.strip():
            return "You can put up: " + (", ".join(sorted({name_of(k) for k in mine})) or "nothing; /craft campfire makes something") + "."
        try:
            key = find(text, dict.fromkeys(mine))
        except Refused:
            key = find(text, known)
            raise Refused(f"you have no {name_of(key)}") from None
        said = self.put_up(key)
        self._take_one(key)
        return said

    def from_bag(self, key: str, entity: int, slot: int) -> bool:
        """item_moves.use: a right click on something to put up. -> True: the backpack changed."""
        if self.building is not None and self.building.menu is not None and self.building.menu.from_bag(key):
            return False                                 # ALTA_BUILD_MENU: it is shown first, and taken when it stands
        try:
            said = self.put_up(key)
            self._take_one(key, slot)
        except Refused as ex:
            self.trade.say(str(ex)[:1].upper() + str(ex)[1:] + ".")
            from . import red_message                    # ALTA_RED_MESSAGES
            red_message.refused(ex)
            return False
        self.trade.say(said)
        return True

    # -- what stands --
    def near(self) -> int | None:
        for number in [n for n in self.up if n not in self.world.things]:
            del self.up[number]                          # /despawn took it
        if self.building is not None:
            self.building.tidy()                         # the pieces of a house come and go with it
        return self.trade.in_front(self.up, REACH)

    def greeting(self, number: int) -> str:
        row = self.row(self.up[number])
        return f"{name_of(self.up[number])}: " + ("F cooks, " if row.get("station") == "campfire" else "F shows what you can make, " if row.get("station") else "") + "P takes it down"

    def use(self, number: int) -> str:
        key = self.up[number]
        station = self.row(key).get("station")
        if station is None:
            return (self.building.use(number, key) if self.building is not None else None) or f"{name_of(key)}: there is nothing to do with it yet."
        from .crafting import recipes
        crafting = self.trade.crafting
        now = {recipes()[k]["item"]: k for k, r in recipes().items() if station in r["by"] and crafting.most(k)}
        if station == "campfire" and len(now) == 1:      # a campfire and some meat: the key itself cooks (run 231544: F was pressed 7 times)
            return crafting.start(*now.values()) + " F again adds one."
        makes = sorted({name_of(r["item"]) for r in recipes().values() if station in r["by"]})
        if now:
            return (f"{name_of(key)}, you have what it takes for: " + ", ".join(sorted(map(name_of, now))[:20])
                    + ".\n/craft and the name makes it.")
        return (f"{name_of(key)}: {', '.join(makes[:30])}" + (f" and {len(makes) - 30} more" if len(makes) > 30 else "")
                + ".\n/recipes and a name tells what it costs, /craft makes it.")

    @staticmethod
    def gives_back(key: str) -> dict[str, float]:
        """What the player has again when this is taken down: the thing itself, or the materials of a campfire and a tent."""
        back = building.back_for(key)                    # a kit piece: its material. None: not building.py's thing
        if back is not None:
            return back
        from . import ladders                            # ALTA_LADDER_BUILD: a Ladder is taken apart, as in the game
        if key == ladders.KEY and ladders.build():
            return ladders.gives_back()
        if not (data()["placed"].get(key) or {}).get("gives_back") and key in inventory.ITEMS:
            return {key: 1}
        from .crafting import recipes
        made = next((r for r in recipes().values() if r["item"] == key), None)
        back: dict[str, float] = {}
        for keys, n in made["costs"] if made else ():
            one = keys if isinstance(keys, str) else keys[0]
            back[one] = back.get(one, 0) + n
        return back or ({key: 1} if key in inventory.ITEMS else {})      # no recipe makes it: the thing itself, never nothing

    def take(self, number: int) -> str:
        key = self.up[number]
        from . import lineup
        if lineup.still(self.world.things.get(number)):
            raise Refused("that one is only there for a test: /test off takes it away")
        from . import log_holder                         # ALTA_LOG_CARRY=holder
        log_holder.refuse(getattr(self, "timber", None), number)
        if getattr(self, "timber", None) and (self.timber.load_of(number) or self.timber.tow == number):
            raise Refused("park and unload the sled first")
        if self.building is not None:
            self.building.may_take(number, key)
        back = self.gives_back(key)
        self.world.remove_thing(number)
        del self.up[number]
        if self.building is not None:
            self.building.tidy()
        said = self.trade.hand_over(back)
        log.info("[PLACE] %s (entity %d) is taken down: %s", key, number, back)
        return f"{name_of(key)} is down." + (f" {said}" if said else "")
