"""Tools for the one who builds, second part (ALTA_BUILD_TOOLS, a list of words, off without it; 1: all of them). Needs ALTA_BUILD_MENU=1.

  mark      the sack of leftovers (ALTA_BUILD_MORE=left) has its mark on the map and the compass until it is empty (needs ALTA_MAP_MARKS and
            for the compass ALTA_COMPASS=1), and 10 s after it came nothing can be put into it any more
  area      "Take down all within 5 m" on the page "Take something down", and "Put it all back" as one step
  designs   designs.py: what one built of single pieces is kept as a design, put up again elsewhere and paid

NO NEW FORM: rows of the list window, meshes on script 36, the mark of lost gear with another title.
READ DR_BuildingLeftoversBox: state 9 waits 10 s after the first thing is in it, then `Sealed` is true and state 8 sets the right to ADD to
None; its F (state 18) has no wait and takes things out from the first moment on. So it is NOT true that F works only after 10 s, and it is
not built so. State 13 and 14: shown on the compass to players within 25 m. OURS: the mark is seen from everywhere, as that of lost gear
(one who took his house down and died finds his things again); its picture is the game's diamond.
OURS: 5 m (the game's build mode selects pieces one by one or by a frame); the land's own tent or post is left out; what holds something stays
and is counted. A step is for this visit only, and the last three are kept."""
from __future__ import annotations

import logging
import math

from .. import switches
from . import building
from .trade import Refused, missing, plan, take_out

log = logging.getLogger("ds.build_tools")

SWITCH = "ALTA_BUILD_TOOLS"
WORDS = ("mark", "area", "designs")
SEALED, LEFTOVERS = 10.0, "Leftovers"
MARK_TITLE = 32300                                       # announced: "Leftovers"
AREA, STEPS = 500.0, 3
SAID = ("sign", "bed")                           # ranch_more.CARRIED: what a thing says or is, not what it holds
MARKS = 4                                                # OURS: so many sacks have a mark
OTHERS = ("designs", "sign_text", "piano", "furnish", "roof_birds", "land_access")      # joined by joined() below
_now: "Tools | None" = None


def on(word: str) -> bool:
    if not switches.on(SWITCH, other=True):
        return False
    said = switches.text(SWITCH).strip().lower()
    return said in switches.ON_WORDS or word in {w.strip() for w in said.split(",")}


def now() -> "Tools | None":
    return _now if _now is not None and _now.here() else None


# --- the sack of leftovers ------------------------------------------------------------------------------------------------
def dropped(trade, number) -> None:
    """HOOK build_more._leftovers: this sack has just come."""
    if not on("mark"):
        return
    box = getattr(trade.loot, "boxes", {}).get(number)
    if box is not None:
        box.sealed_at = trade.world.clock + SEALED


def sealed(world, box) -> bool:
    """HOOK loot_drag.Drag.takes: nothing goes in any more. One that came out of a save was there for longer than 10 s."""
    return on("mark") and box is not None and box.name == LEFTOVERS and world.clock >= getattr(box, "sealed_at", -math.inf)


def marks(way) -> dict:
    """HOOK waymarks.Waymarks.wanted: {name: what Hand.show takes} of the sacks that still hold something."""
    drops = getattr(way.server, "loot", None)
    if not on("mark") or drops is None:
        return {}
    from . import producer, waymarks
    number, picture = waymarks.ICON_NUMBERS["waypoint"]
    if producer.ANNOUNCED.get(MARK_TITLE, LEFTOVERS) != LEFTOVERS:
        return {}
    out = {}
    for n in sorted((n for n, box in drops.boxes.items() if box.name == LEFTOVERS and box.holds and n in way.world.things), reverse=True)[:MARKS]:
        out[f"leftovers{n}"] = (number, {MARK_TITLE: LEFTOVERS, number: producer.ds_asset_id(waymarks.NAVIGATION.format(picture))}, MARK_TITLE,
                                tuple(way.world.things[n].place))
    return out


# --- standing again what was taken down --------------------------------------------------------------------------------------
def stand(b, key: str, at, yaw: float) -> int:
    """One thing comes up, nothing is asked, paid or counted (as ranch_more.Ranch._up). ValueError: no room."""
    from . import loot, placing
    row = b.placing.row(key)
    spawn = loot._spawn(loot.BAG_CARRIER, placing.picture(row), tuple(round(float(v), 1) for v in at), round(yaw % 360.0, 1))
    if row.get("scale"):                                 # big_sled.py
        spawn.scale = (float(row["scale"]),) * 3
    number = b.world.add_thing(spawn).number
    b.placing.up[number] = key
    b.trade._told.add(number)
    return number


def pay(b, costs: list) -> None:
    """What was asked before (`short`), out of the backpack; for logs what lies ready (building.with_logs)."""
    rest, logs = b.with_logs(costs)
    take, less = plan(b.trade.bag, rest)
    if less:
        raise Refused(f"you lack {missing(less[:2])}")
    take_out(b.trade.bag, take)
    for piece in logs:
        b.placing.timber.logs.remove(piece)
        b.placing.timber.hide(piece)
    b.trade.changed()


def short(b, costs: list) -> list:
    return plan(b.trade.bag, b.with_logs(costs)[0])[1]


def total(piles) -> list:
    """[{item: n}] -> costs [[item, n]]."""
    out: dict = {}
    for pile in piles:
        for item, n in pile.items():
            out[item] = out.get(item, 0) + n
    return [[item, n] for item, n in out.items() if n > 0]


class Tools:
    def __init__(self, server) -> None:
        self.server, self.world, self.trade = server, server.world, server.trade
        self.placing, self.b = self.trade.placing, self.trade.placing.building
        self._game = self.world.things
        self.steps: list[list[dict]] = []                # what one row took down: [{"key", "at", "yaw", "pile", "level"}]

    def here(self) -> bool:
        return self.world.things is self._game

    # -- all within 5 m --
    def around(self) -> list[int]:
        """What the row would take down: single things first, then walls and floors, houses last."""
        data, (x, y) = building.data(), self.world.player.position[:2]
        near = []
        for n, k in self.placing.up.items():
            thing = self.world.things.get(n)
            if thing is None or k == building.RANCH or k in data["claims_land"] or math.dist(thing.place[:2], (x, y)) > AREA:
                continue
            near.append((2 if k in data["buildings"] else 1 if k in data["kit"] else 0, math.dist(thing.place[:2], (x, y)), n))
        return [n for *_, n in sorted(near)]

    def take_all(self) -> str:
        from . import build_more, home_more, local_world, ranch_more, red_message, upgrades
        self.trade.awake()
        numbers = self.around()
        if not numbers:
            raise Refused("nothing of yours stands within 5 m")
        step, stays, ups = [], 0, upgrades.of(self.trade)
        for n in numbers:
            key = self.placing.up.get(n)
            if key is None or n not in self.world.things:
                continue                                 # it went with its house
            home = home_more.now()
            pose = local_world.pose(self.world.things[n])
            level = ups.level(n) if ups is not None else 0
            state = {name: value for name in SAID if name in ranch_more.CARRIED and (value := ranch_more.CARRIED[name][0](self, n)) is not None}
            try:
                if home is not None and home.hung(n):    # as a box with things in it: a worn trophy has to come back as worn
                    raise Refused("a trophy hangs on it")
                pile = build_more.collected(self.trade, lambda n=n: self.placing.take(n))
            except Refused as ex:                        # something is in it, or it belongs to a house: it stays as it is
                self._say(n, state)
                log.info("[BUILD] %s stays: %s", key, ex)
                stays += 1
                continue
            step.append({"key": key, "at": pose["place"], "yaw": pose["yaw"], "pile": pile, "level": level, "state": state})
        if not step:
            raise Refused("something is in all of it: empty it first")
        self.steps = [*self.steps, step][-STEPS:]
        said = self.trade.hand_over({item: n for item, n in total(r["pile"] for r in step)})
        self.b.tidy()
        log.info("[BUILD] %d things within 5 m are taken down, %d stay", len(step), stays)
        if stays:
            red_message.say(f"{stays} stay: something is in them")
        return f"{len(step)} things are down." + (f" {stays} stay: something is in them." if stays else "") + (f" {said}" if said else "")

    def back(self) -> str:
        """The last such step, whole: paid with what it gave. What finds no room now is not paid and waits in the step."""
        from . import build_solid, red_message, upgrades
        from .placing import Pose
        self.trade.awake()
        if not self.steps:
            raise Refused("there is nothing to put back")
        step = self.steps[-1]
        lacks = short(self.b, total(r["pile"] for r in step))
        if lacks:
            raise Refused(f"you lack {missing(lacks[:2])}")
        for r in step:
            if building.data()["buildings"].get(r["key"], {}).get("plan") or r["key"] in building.data()["kit"]:
                if self.b.claim_at(*r["at"][:2]) is None:
                    raise Refused("that land is not yours any more")
            if self._taken(r):
                raise Refused("something stands there now: take it away first")
            if build_solid.in_the_way(self.b, r["key"], Pose(tuple(r["at"]), r["yaw"])):
                raise Refused("you stand where a part of it comes: step aside")
        there, left, ups = [], [], upgrades.of(self.trade)
        for r in reversed(step):                         # houses first, then the walls, then what stands on them
            try:
                n = stand(self.b, r["key"], r["at"], r["yaw"])
            except (Refused, ValueError) as ex:
                log.info("[BUILD] %s has no room now: %s", r["key"], ex)
                left.insert(0, r)
                continue
            there.append(r)
            self._say(n, r["state"])
            spare = getattr(ups, "spare", {}).get(r["key"]) if ups is not None else None
            if r["level"] and spare and r["level"] in spare:      # upgrades.py put it aside when the thing was taken down
                spare.remove(r["level"])
                if not spare:
                    del ups.spare[r["key"]]
                ups.levels[n] = r["level"]
        if there:
            pay(self.b, total(r["pile"] for r in there))
        self.b.tidy()
        if not there:
            raise Refused("there is no room for it now")
        self.steps = [*self.steps[:-1], *([left] if left else [])]
        if left:
            red_message.say(f"{len(left)} wait: there is no room for them")
        return f"{len(there)} things stand again." + (f" {len(left)} wait: there is no room for them." if left else "")

    def _say(self, n: int, state: dict) -> None:
        """A sign's words and whose bed it is: back on the thing."""
        from . import ranch_more
        for name, value in state.items():
            ranch_more.CARRIED[name][1](self, n, value)

    def _taken(self, r: dict) -> bool:
        """The same kind of piece, or another thing, stands in that very place."""
        kit = building.data()["kit"]
        for n, k in self.placing.up.items():
            thing = self.world.things.get(n)
            if thing is not None and (k == r["key"] or (k in kit) == (r["key"] in kit) and k not in building.data()["buildings"]) \
                    and math.dist(thing.place, r["at"]) < (5.0 if k in kit else 60.0):
                return True
        return False


# --- rows ----------------------------------------------------------------------------------------------------------------------
def rows(page) -> list:
    """HOOK build_menu.Main.lines, after build_more's rows."""
    from .shop_pages import Line
    me, out = now(), []
    if me is None:
        return out
    if on("area") and me.steps:
        out.append(Line(f"Put back all {len(me.steps[-1])} things", act=me.back, short="Put back all of that"))
    if on("designs"):
        from . import designs
        out += designs.rows(page)
    return out


def down_rows(page) -> list:
    """HOOK build_menu.Down.lines, at its top."""
    from .shop_pages import Line
    me = now()
    many = len(me.around()) if me is not None and on("area") else 0
    return [Line(f"Take down all within 5 m: {many}", act=me.take_all, short="Take down all within 5 m")] if many > 1 else []


def _hook_menu(menu) -> None:
    if menu is None or getattr(menu, "_tools_hooked", False):
        return
    menu._tools_hooked, command = True, menu.command

    def _command(word: str, rest: str):
        me = now()
        if me is not None and on("area") and word == "clear":
            return me.back() if rest.strip() == "back" else me.take_all()
        return command(word, rest)
    menu.command = _command


def joined(server) -> None:
    """HOOK: ds/server.py, by name, after home_more. It joins the other parts of round 2's building, each alone."""
    global _now
    _now = None
    b = getattr(getattr(getattr(server, "trade", None), "placing", None), "building", None)
    if b is not None and switches.on(SWITCH, other=True):
        _now = Tools(server)
        _hook_menu(b.menu)
    import importlib
    for name in OTHERS:
        try:
            importlib.import_module(f".{name}", __package__).joined(server)
        except Exception as ex:  # noqa: BLE001 - one that fails does not take the others with it
            log.warning("[BUILD] %s is left out: %s: %s", name, type(ex).__name__, ex)
