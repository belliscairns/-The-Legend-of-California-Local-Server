"""The game's Furnish tab: props one builds out of lumber and iron (ALTA_FURNISH, a list of words, off without it; 1: all). FORM: meshes that
were never shown yet, on script 36 (SEEN with others), their numbers announced (SEEN). Needs ALTA_BUILD_MENU=1.

  props    "Furnish" in the build menu: 132 of the 185 props, by the game's own groups; what each costs is READ (data/building.json)
  icebox   the Icebox has its own mesh (without it no picture, so it is not in the menu)
  heads    a trophy that hangs on a plaque (ALTA_HOME=trophies) is seen: the head's own mesh (28 kinds)

WHICH MESH: furnish_props.py says it with its marks. 53 props are prefabs of several meshes whose parts were not read: they are not offered.
NUMBERS: NUMBERS, the first use takes one. An announced number is in every message, so only those of things that stand or are shown are
announced; 10 s after the last one is gone it is left out. A number keeps its mesh while this server runs (the game keeps the first
meaning), so there are 50 different ones at most until a restart of server and game. The first try hangs on the path.
READ DCR_Prop_Base_Wall: WallPlacement. OURS: a wall prop goes to the nearest wall the player built, on his side of it, 1.5 m up (E and Q
as with all things); without a wall it stands as any other. WallYaw is READ, which way a prop with 0 looks is INFERRED (off the wall).
READ DR_TrophyContainer: the head hangs at the plaque's socket "Mount" by its own "trophy_attach", its size RelativeScale. Where those sockets
are is in no file of ours: HEAD_AT is OURS, a hidden run has to show it (ALTA_FURNISH_HEAD=x,y,z moves it). The plaque's board is not scaled,
and the fur (BP_Fur_..., a part of its own) is not there: the head is the bare mesh."""
from __future__ import annotations

import logging
import math
import zlib

from .. import switches
from . import building, furnish_props
from .trade import Refused

log = logging.getLogger("ds.furnish")

SWITCH, HEAD_SWITCH = "ALTA_FURNISH", "ALTA_FURNISH_HEAD"
WORDS = ("props", "icebox", "heads")
NUMBERS = range(32350, 32400)                            # announced: a mesh each
ICEBOX = "furniture_icebox"
ICEBOX_PATH = "/Game/Alta/Environments/PropsRanch/BasicRanch/SM_BasicRanch_Icebox_A.SM_BasicRanch_Icebox_A"          # READ: its DCR, allpaths.txt
GROUPS = {"Tabletop": "On a table", "Containers": "Sacks, crates and barrels", "Lumber": "Planks and beams", "Machinery": "Machinery",
          "Smokestacks": "Smokestacks", "DecorWall": "On the wall", "Tools": "Tools", "Ranch": "Ranch", "Tarps": "Tarps", "Shelves": "Shelves",
          "Kitchen": "Kitchen", "Living": "Living", "Trophies": "Trophies"}                   # READ: the sub categories; the words are OURS
TO_WALL, ON_WALL = 200.0, 150.0                          # OURS
TOUCH = 15.0                                             # OURS: only one in the very place of another is refused
HEAD_AT = (12.0, 0.0, 0.0)                               # OURS: off the plaque, in its own axes
LOOK, DROPS, RETRY = 1.0, 10.0, 10.0
_props: dict | None = None
_numbers: dict[str, int] = {}                            # path -> number, as long as this server runs
_now: "Furnish | None" = None
_Pages = None


def on(word: str) -> bool:
    if not switches.on(SWITCH, other=True):
        return False
    said = switches.text(SWITCH).strip().lower()
    return said in switches.ON_WORDS or word in {w.strip() for w in said.split(",")}


def props() -> dict[str, dict]:
    global _props
    if _props is None:
        _props = furnish_props.rows()
    return _props


def mine(key: str) -> bool:
    return on("props") and key in props()


def prepare(data: dict) -> None:
    """HOOK building.data: their rows; nothing without the words."""
    if on("props"):
        for key, row in props().items():
            if key in data.get("furnish", {}):
                data["placed"][key] = {"base": "item", "prop": row["path"]}
                data["asks"][key] = {"claim": True}
    if on("icebox") and ICEBOX in data["placed"]:
        data["placed"][ICEBOX] = {**{k: v for k, v in data["placed"][ICEBOX].items() if k != "own"}, "prop": ICEBOX_PATH}


# --- the numbers -----------------------------------------------------------------------------------------------------------
def number_of(path: str) -> int:
    """The announced number of this mesh; it is announced now. Refused: all numbers are used."""
    from . import producer
    if path not in _numbers:
        used, first = set(_numbers.values()), zlib.crc32(path.encode()) % len(NUMBERS)
        free = next((n for k in range(len(NUMBERS)) if (n := NUMBERS[(first + k) % len(NUMBERS)]) not in used), None)
        if free is None:
            raise Refused(f"{len(NUMBERS)} kinds of these were shown: no more until the server and the game start anew")
        _numbers[path] = free
    number, asset = _numbers[path], producer.ds_asset_id(path)
    if producer.ANNOUNCED.setdefault(number, asset) != asset:
        raise Refused("the server cannot show that one yet")
    return number


def ready(row: dict) -> dict:
    """HOOK placing.picture: the row with its mesh's number, which the game is told before a thing shows it."""
    return {**row, "mesh": number_of(row["prop"])} if "prop" in row else row


def listed(row: dict) -> bool:
    """HOOK build_menu.can_show: there is a picture of it; nothing is announced for a list."""
    return "prop" in row


def beside(row: dict, other: str | None, at, place) -> bool:
    """HOOK placing.Placing._spot_at: one of the two is a prop, and they may be as near as this (READ: a prop stands on the floor or on a
    surface, so on a table; how near is OURS)."""
    return on("props") and ("prop" in row or other in props()) and math.dist(at, place) >= TOUCH


def _used(world) -> set:
    from .prompts import _mesh
    out = set()
    for thing in world.things.values():
        ds = getattr(getattr(thing, "spawn", None), "ds", None)
        if ds and ds.get("instances"):
            out.add(_mesh(ds["instances"])[0])
    return out


def _announced() -> set:
    from . import producer
    return set(NUMBERS) & set(producer.ANNOUNCED)


# --- where a wall prop goes ------------------------------------------------------------------------------------------------
def wall_spot(b, key: str, look, feet, turns: int, lift: int):
    """HOOK build_place.thing_spot: a build_place.Spot at the nearest wall of the player's; None: it is no wall prop, or none is near."""
    from . import build_place as P
    if not mine(key) or props()[key]["rule"] != "W":
        return None
    best = None
    for wall in P.standing(b):
        if wall.kind != "wall":
            continue
        u, v = P.turned(look[0] - wall.at[0], look[1] - wall.at[1], -wall.yaw)
        off = math.hypot(u, max(0.0, v, -wall.y - v))
        if off <= TO_WALL and (best is None or off < best[0]) and abs(wall.at[2] - feet[2]) < 300.0:
            best = off, wall, min(0.0, max(-wall.y, v))
    if best is None:
        return None
    _, wall, along = best
    side = 1.0 if P.turned(feet[0] - wall.at[0], feet[1] - wall.at[1], -wall.yaw)[0] >= 0 else -1.0
    x, y = wall.spot(0.0, along)
    dx, dy = P.turned(side * 10.0, 0.0, wall.yaw)        # half a wall's thickness, OURS
    yaw = wall.yaw + (0.0 if side > 0 else 180.0) + props()[key]["yaw"] + P.TURN * turns
    return P.Spot((x + dx, y + dy, wall.at[2] + ON_WALL + P.LEVEL * lift), yaw)


# --- the menu --------------------------------------------------------------------------------------------------------------------
def _pages():
    global _Pages
    if _Pages is not None:
        return _Pages
    from .build_menu import BuildPage, Choices, Item, words
    from .shop_pages import Line

    class Group(Choices):
        def __init__(self, menu, number, back, group: str) -> None:
            super().__init__(menu, number, back)
            self.group = group

        def title(self) -> str:
            return GROUPS.get(self.group, self.group)

        def items(self) -> list:
            furnish = building.data()["furnish"]
            keys = [k for k, r in props().items() if r["group"] == self.group and k in furnish and k in building.data()["placed"]]
            return [Item(k, furnish[k]["costs"], made=1.0) for k in sorted(keys, key=lambda k: words(k).lower())]

        def lines(self) -> list:
            out, seen = super().lines(), {}
            for line in out:                             # many have the same name in the game: Crate, Crate 2
                seen[line.name] = seen.get(line.name, 0) + 1
                if seen[line.name] > 1:
                    line.name = line.iconed = f"{line.name} {seen[line.name]}"
            return out

    class Furnish(BuildPage):
        name = "Furnish"

        def lines(self) -> list:
            there = {r["group"] for r in props().values()}
            return [self.to(GROUPS[g], lambda g=g: Group(self.menu, self.number, self, g)) for g in GROUPS if g in there] or [Line("Nothing")]
    _Pages = Furnish, Group
    return _Pages


def rows(page) -> list:
    """HOOK build_menu.Main.lines."""
    b = page.menu.b
    if not on("props") or b.claim_at(*b.world.player.position[:2]) is None:
        return []
    return [page.to("Furnish", lambda: _pages()[0](page.menu, page.number, page))]


def _hook_back(placing) -> None:
    if getattr(placing, "_furnish_hooked", False):
        return
    placing._furnish_hooked, gives_back = True, placing.gives_back

    def back(key: str) -> dict:
        if mine(key):                                    # it is no item of the backpack: its materials
            return {item if isinstance(item, str) else item[0]: n for item, n in building.data()["furnish"][key]["costs"]}
        return gives_back(key)
    placing.gives_back = back


# --- heads, and what is not needed any more ------------------------------------------------------------------------------------------
def head_at() -> tuple:
    try:
        x, y, z = (float(v) for v in switches.text(HEAD_SWITCH).split(","))
        return x, y, z
    except ValueError:
        return HEAD_AT


class Furnish:
    def __init__(self, server) -> None:
        self.server, self.world, self.b = server, server.world, server.trade.placing.building
        self._game, self.unused = self.world.things, {}
        self.heads: dict[int, tuple] = {}                # plaque -> (the head's thing, its key)
        self.not_before = 0.0

    def here(self) -> bool:
        return self.world.things is self._game and _now is self

    def step(self) -> None:
        if on("heads"):
            self.hang()
        from . import producer, prompts
        if on("icebox") and prompts.on():                # a part of the storage (storage.REMOTE): it has its button like the others
            for n in [n for n, k in self.b.placing.up.items() if k == ICEBOX and n in self.world.things]:
                if prompts.shown(self.world, n) is None:
                    prompts.show(self.world, n, "storage")
        used, now = _used(self.world), self.world.clock
        for n in _announced():
            if n in used:
                self.unused.pop(n, None)
            elif now - self.unused.setdefault(n, now) >= DROPS:
                del producer.ANNOUNCED[n], self.unused[n]

    def hang(self) -> None:
        """Each hung head is seen, and none whose plaque is gone, asleep or empty."""
        from . import build_far, build_place, home_more, loot
        home, asleep = home_more.now(), getattr(build_far._now, "asleep", {})
        want = {}
        if home is not None:
            for n, key in self.b.placing.up.items():
                row = home.hung(n) if key == home_more.HEADS and n in self.world.things and n not in asleep else None
                if row and furnish_props.head(row["key"]):
                    want[n] = row["key"]
        for n, (number, key) in list(self.heads.items()):
            if want.get(n) != key or number not in self.world.things:
                self.world.remove_thing(number)
                del self.heads[n]
        for n, key in want.items():
            if n in self.heads or self.world.clock < self.not_before:
                continue
            path, scale = furnish_props.head(key)
            plaque = self.world.things[n]
            yaw = build_place.yaw_of(plaque)
            x, y, z = head_at()
            dx, dy = build_place.turned(x, y, yaw)
            try:
                spawn = loot._spawn(loot.BAG_CARRIER, loot.placed(number_of(path)), (plaque.place[0] + dx, plaque.place[1] + dy, plaque.place[2] + z), yaw)
                if scale != 1.0:
                    spawn.scale = (scale,) * 3
                thing = self.world.add_thing(spawn)
            except (Refused, ValueError) as ex:          # no room now
                self.not_before = self.world.clock + RETRY
                log.info("[FURNISH] %s is not seen now: %s", key, ex)
                return
            thing.join = True                            # it goes with the join (kept.py)
            self.heads[n] = thing.number, key

    def loop(self) -> None:
        if self.here():
            try:
                self.step()
            except Exception as ex:  # noqa: BLE001 - only a picture
                log.warning("[FURNISH] %s: %s", type(ex).__name__, ex)
            self.world.at(self.world.clock + LOOK, self.loop)


def joined(server) -> None:
    """Called by build_tools.joined."""
    global _now
    _now = None
    from . import producer
    if getattr(server, "world", None) is not None and _announced():
        for n in _announced() - _used(server.world):     # of the join before
            del producer.ANNOUNCED[n]
    placing = getattr(getattr(server, "trade", None), "placing", None)
    if not switches.on(SWITCH, other=True) or placing is None or placing.building is None:
        return
    _hook_back(placing)
    _now = Furnish(server)
    _now.loop()
