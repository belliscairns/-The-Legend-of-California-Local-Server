"""Designs: a building of single pieces that is kept as a list and put up again (ALTA_BUILD_TOOLS=designs). Off without it.

READ DR_BuildMode_Menu: "Save Schematic" and "Prefab building Assets"; whether that is the player's or a developer's tool is UNKNOWN, and
its file form was not read. So all of this is OURS. No new form: meshes on script 36, rows of the list window.
  U, "My designs", "Keep what stands here": the walls, floors and roofs that hang together with the one nearest to the player, and the furniture
  on them. Each is kept as its key, its place against one corner and its turn against it (the form of ranch_more.py's packed things).
  A design's page shows it (the corner piece, and posts at its four corners), F puts all of it up at once and takes what every piece costs.
All or nothing: rules, room and materials are asked first; when a piece finds no room in the messages, those before it go again, and nothing is
paid. Not kept: what lies in a box, stations, tents, whole houses (they have a row of their own).
Saved with the character (`designs`): a new ranch elsewhere can use them."""
from __future__ import annotations

import logging
import math

from . import build_place, building, build_tools, events
from .placing import MOST_KIT, Pose
from .trade import Refused, have, missing, name_of

log = logging.getLogger("ds.designs")

MOST, PIECES = 8, 150                                    # designs; pieces of one
NEAR, HANGS = 1_500.0, 600.0                             # from the player to the first piece; from one piece to the next
NAME_LETTERS = 20
KEY = "design"                                           # build_menu.Item.key: no thing is called that
_now: "Designs | None" = None
_Page = None


def now() -> "Designs | None":
    return _now if _now is not None and _now.here() and build_tools.on("designs") else None


def cost_of(key: str) -> list | None:
    """What one more of it costs, as in the build menu; None: it is nothing for a design."""
    data = building.data()
    if key in data["kit"]:
        return [list(c) for c in data["kit"][key]["cost"]] if data["kit"][key].get("mesh") else None
    if (data["asks"].get(key) or {}).get("most"):
        return None                                      # one of a kind on a claim
    row = next((r for r in data["furnish"].values() if r["item"] == key and r["count"] == 1), None)
    if row is None:
        return None
    from . import build_more, station_work
    if key in build_more.UNLOCKS and not build_more.unlocked(build_more.UNLOCKS[key][0]):
        return None
    return None if station_work.no_blueprint(key) else [list(c) for c in row["costs"]]


def together(rows: list) -> list:
    out: dict = {}
    for costs in rows:
        for keys, n in costs:
            one = tuple(keys) if isinstance(keys, list) else keys
            out[one] = out.get(one, 0) + n
    return [[list(k) if isinstance(k, tuple) else k, n] for k, n in out.items()]


class Designs:
    def __init__(self, server) -> None:
        self.server, self.world, self.trade = server, server.world, server.trade
        self.placing, self.b = self.trade.placing, self.trade.placing.building
        self._game = self.world.things
        kept = getattr(self.world, "_designs", None)     # a kept world without a saved game
        self.all: list[dict] = kept if kept is not None else []
        self.world._designs = self.all

    def here(self) -> bool:
        return self.world.things is self._game

    # -- keeping one --
    def group(self) -> list[int]:
        """The pieces that hang together with the nearest one, and what stands on or in them."""
        kit, things = building.data()["kit"], self.world.things
        spots = {n: things[n].place for n, k in self.placing.up.items() if n in things}
        here = self.world.player.position[:2]
        walls = {n for n in spots if self.placing.up[n] in kit}
        first = min(walls, key=lambda n: math.dist(here, spots[n][:2]), default=None)
        if first is None or math.dist(here, spots[first][:2]) > NEAR:
            raise Refused("no wall or floor of yours is near you")
        found, ask, left = {first}, [first], walls - {first}
        while ask:
            at = spots[ask.pop()]
            more = {n for n in left if math.dist(spots[n], at) <= HANGS}
            found |= more
            left -= more
            ask += more
        floors = [build_place.Piece(self.placing.up[n], spots[n], build_place.yaw_of(things[n])) for n in found]
        for n in set(spots) - walls:
            if self.placing.up[n] not in building.data()["buildings"] and any(
                    p.kind == "floor" and p.covers(*spots[n][:2]) and -20.0 < spots[n][2] - p.at[2] < 380.0 for p in floors):
                found.add(n)
        return sorted(found)

    def keep(self) -> str:
        from . import local_world, red_message
        if len(self.all) >= MOST:
            raise Refused(f"you have {MOST} designs: forget one first")
        rows, out = [], 0
        for n in self.group():
            if cost_of(self.placing.up[n]) is None:
                out += 1
                continue
            pose = local_world.pose(self.world.things[n])
            rows.append((self.placing.up[n], tuple(pose["place"]), pose["yaw"]))
        if len(rows) > PIECES:
            raise Refused(f"that is {len(rows)} pieces: a design has {PIECES} at most")
        kit = building.data()["kit"]
        corner = min((r for r in rows if r[0] in kit), key=lambda r: (build_place.shape(r[0])[0] != "floor", round(r[1][2]), round(r[1][0]), round(r[1][1])))
        pieces = []
        for key, at, yaw in sorted(rows, key=lambda r: (r is not corner, r[0] not in kit, r[1][2])):
            u, v = build_place.turned(at[0] - corner[1][0], at[1] - corner[1][1], -corner[2])
            pieces.append({"key": key, "at": [round(u, 1), round(v, 1), round(at[2] - corner[1][2], 1)], "yaw": round((yaw - corner[2]) % 360.0, 2)})
        number = next(i for i in range(1, MOST + 2) if not any(d["name"] == f"Design {i}" for d in self.all))
        self.all.append({"name": f"Design {number}", "pieces": pieces})
        log.info("[DESIGN] kept: %d pieces, %d left out", len(pieces), out)
        if out:
            red_message.say(f"{out} things are not in the design")
        return f"Kept as Design {number}: {len(pieces)} pieces." + (f" {out} things are left out." if out else "")

    def forget(self, design: dict) -> str:
        if not any(d is design for d in self.all):
            raise Refused("it is forgotten already")
        self.all[:] = [d for d in self.all if d is not design]
        return f"{design['name']} is forgotten. What stands of it stays."

    def call(self, text: str) -> str:
        from .company import plain
        from . import word_filter
        name = word_filter.clean(plain(text))[:NAME_LETTERS].strip()
        if not self.all:
            raise Refused("you have no design yet")
        if len(name) < 2:
            raise Refused(f"a name has 2 to {NAME_LETTERS} letters")
        self.all[-1]["name"] = name
        return f"Your newest design is called {name} now."

    # -- putting it up --
    def missing_picture(self, design: dict) -> bool:
        """A piece of it that this server cannot show or price now (another switch was on when it was kept)."""
        return any(cost_of(p["key"]) is None or not self.b.menu.can_show(p["key"]) for p in design["pieces"])

    def costs(self, design: dict) -> list:
        return together([cost_of(p["key"]) or [] for p in design["pieces"]])

    def poses(self, design: dict, pose) -> list[tuple]:
        """[(key, (x, y, z), yaw)], the corner piece first: `pose` is where that one stands."""
        return [(p["key"], self.b._at(pose.at, pose.yaw, p["at"]), (pose.yaw + p["yaw"]) % 360.0) for p in design["pieces"]]

    @staticmethod
    def box(design: dict) -> tuple:
        """(x0, y0, x1, y1) of all of it, in the corner piece's own axes."""
        points = [c for p in design["pieces"] for c in build_place.Piece(p["key"], p["at"], p["yaw"]).corners()]
        xs, ys = [x for x, _ in points], [y for _, y in points]
        return min(xs), min(ys), max(xs), max(ys)

    def ask(self, design: dict, pose) -> list[tuple]:
        """Everything that can be refused, before anything stands. -> poses()"""
        from . import build_far, build_solid
        b, kit = self.b, building.data()["kit"]
        if self.missing_picture(design):
            raise Refused("a piece of it cannot be put up now")
        rows = self.poses(design, pose)
        claim = b.claim_at(*self.world.player.position[:2])
        if claim is None:
            raise Refused(b.off_claim("a design is put up"))
        if not all(claim.holds(*at[:2]) for _, at, _ in rows):
            raise Refused("it would stand over the edge of your land")
        up = list(self.placing.up.values())
        walls = sum(k in kit for k in up)
        if walls + sum(k in kit for k, _, _ in rows) > build_far.kits(MOST_KIT):
            raise Refused(f"that would be more than {build_far.kits(MOST_KIT)} pieces: take some down first")
        if any(k not in kit for k, _, _ in rows) and len(up) - walls + sum(k not in kit for k, _, _ in rows) > build_far.most_things(self.placing):
            raise Refused("too many things stand already: take some down first")
        used, limit = b.cap(claim)
        if limit and used + sum(b.cap_cost(k) for k, _, _ in rows) > limit:
            raise Refused(f"your claim is full: {used} of {limit} things stand on it")
        there = build_place.standing(b)
        for key, at, yaw in rows:
            if key in kit:
                new = build_place.Piece(key, at, yaw)
                if any(new.clashes(p) for p in there):
                    raise Refused("a piece of yours stands where it would come")
            if build_solid.in_the_way(b, key, Pose(at, yaw)):
                raise Refused("you stand where a part of it comes: step aside")
            self.placing.spot(self.placing.row(key), key=key, pose=Pose(at, yaw, True, 9_000.0))      # the game's rules for each
        if any(box.holds(*at[:2]) for box in (build_place._Box((x, y), turn, size) for _, x, y, turn, size in b.footprints()) for _, at, _ in rows):
            raise Refused("another building stands there")
        lacks = build_tools.short(b, self.costs(design))
        if lacks:
            raise Refused(f"you lack {missing(lacks[:2])}")
        return rows

    def put_up(self, design: dict, pose) -> str:
        from . import mine
        self.trade.awake()
        rows, up = self.ask(design, pose), []
        try:
            for key, at, yaw in rows:
                up.append(build_tools.stand(self.b, key, at, yaw))
            build_tools.pay(self.b, self.costs(design))
        except (Refused, ValueError) as ex:              # all or nothing
            for n in up:
                self.placing.up.pop(n, None)
                self.world.remove_thing(n)
            self.b.tidy()
            log.info("[DESIGN] %s does not come up: %s", design["name"], ex)
            raise Refused(str(ex) if isinstance(ex, Refused) else "there is no room for all of it in the world now") from None
        self.b.tidy()
        for key, at, _ in rows:
            events.tell("place", item=key, **mine.place_facts(self.placing, at))
            if key not in building.data()["kit"]:
                events.tell("craft", item=key, count=1.0)
        log.info("[DESIGN] %s stands: %d pieces", design["name"], len(up))
        return f"{design['name']} stands: {len(up)} pieces."

    # -- saved with the character --
    def dump(self) -> list:
        return [{"name": d["name"], "pieces": [dict(p) for p in d["pieces"]]} for d in self.all]

    def load(self, saved) -> None:
        if not isinstance(saved, list):
            raise ValueError("no designs")
        out = []
        for d in saved:
            pieces = []
            for p in d["pieces"]:
                at, yaw = [float(v) for v in p["at"]], float(p["yaw"])
                if len(at) != 3 or not all(map(math.isfinite, (*at, yaw))):
                    raise ValueError("a design with a piece without a place")
                pieces.append({"key": str(p["key"]), "at": at, "yaw": yaw})
            if pieces:
                out.append({"name": str(d["name"])[:NAME_LETTERS], "pieces": pieces})
        self.all[:] = out


class Shown(build_place.Preview):
    """The corner piece where it would stand, and a post at each corner of the whole."""

    def __init__(self, b, designs: Designs, design: dict, do) -> None:
        super().__init__(b, design["pieces"][0]["key"], do)
        self.designs, self.design, self.box = designs, design, designs.box(design)

    def look(self, feet, pitch: float, yaw: float) -> None:
        if self.world.clock - self.moved < 0.033:
            return
        self.moved = self.world.clock
        x0, y0, x1, y1 = self.box
        near = math.hypot(x1 - x0, y1 - y0) / 2 + 200.0
        ground = self.b.placing._ground
        middle = build_place.looks_at(ground, feet, pitch, yaw, near, max(near, 2_500.0))
        turn = build_place.TURN * (round(yaw / build_place.TURN) + self.turns)
        dx, dy = build_place.turned((x0 + x1) / 2, (y0 + y1) / 2, turn)
        origin = (middle[0] - dx, middle[1] - dy)
        corners = [(origin[0] + u, origin[1] + v) for u, v in (build_place.turned(*c, turn) for c in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)))]
        heights = [ground(*c) for c in (*corners, middle)]
        why = "the ground is too uneven there" if max(heights) - min(heights) > build_place.UNEVEN else ""
        self._show(build_place.Spot((*origin, max(heights) + build_place.LEVEL * self.lift), turn, why, [(*c, ground(*c)) for c in corners]))

    def put(self) -> str:
        if self.spot is None:
            raise Refused("look where it should stand")
        if self.spot.why:
            raise Refused(self.spot.why)
        return self.do(Pose(self.spot.at, self.spot.yaw, True, 9_000.0))


def preview(menu, item):
    """HOOK build_menu.Menu._begin: what is shown for a design; None for everything else."""
    me = now()
    design = getattr(item, "design", None)
    return Shown(menu.b, me, design, menu._put_up) if me is not None and design is not None else None


# --- the pages --------------------------------------------------------------------------------------------------------------
def _pages():
    global _Page
    if _Page is not None:
        return _Page
    from .build_menu import BuildPage, Item
    from .shop_pages import Line

    class Mine(BuildPage):
        name = "My designs"

        def lines(self) -> list:
            me = now()
            if me is None:
                return [Line("There are none")]
            out = [Line("Keep what stands here as a design", act=me.keep)]
            for d in me.all:
                out.append(self.to(f"{d['name']}, {len(d['pieces'])} pieces", lambda d=d: One(self.menu, self.number, self, d)))
            return out if me.all else out + [Line("- Walls and floors near you, with what is on")]

    class One(BuildPage):
        def __init__(self, menu, number, back, design: dict) -> None:
            super().__init__(menu, number, back)
            self.design = design

        def title(self) -> str:
            return self.design["name"]

        def lines(self) -> list:
            me, d = now(), self.design
            if me is None or not any(x is d for x in me.all):
                return [Line("It is forgotten")]
            if me.missing_picture(d):
                return [Line("A piece of it cannot be put up now")]
            item = Item(KEY, me.costs(d), house=True)    # house: logs that lie ready count
            item.design = d
            out = [Line("Show it in front of me", act=lambda: self.menu.choose(item, self), chosen=True)]
            for keys, n in item.costs:
                first = keys if isinstance(keys, str) else keys[0]
                there = have(self.trade.bag, keys)
                out.append(Line(f"- {n:g} {name_of(first)} (you have {there:g})", item=(first, n), iconed=f"- {name_of(first)} (you have {there:g})",
                                short=f"- {n:g} {name_of(first)} " + ("(you have it)" if there >= n else "(you lack some)")))
            return out

        def fixed(self) -> list:
            return [Line("Forget this design", act=lambda: now().forget(self.design)), *super().fixed()]
    _Page = Mine
    return Mine


def rows(page) -> list:
    """HOOK build_tools.rows."""
    if now() is None or not (now().all or now().b.claims()):
        return []
    return [page.to("My designs", lambda: _pages()(page.menu, page.number, page))]


def _hook_menu(menu) -> None:
    if menu is None or getattr(menu, "_designs_hooked", False):
        return
    menu._designs_hooked, put_up, command = True, menu._put_up, menu.command

    def _put_up(pose) -> str:
        design = getattr(menu.item, "design", None)
        if design is None:
            return put_up(pose)
        if now() is None:
            raise Refused("designs are off")
        return now().put_up(design, pose)

    def _command(word: str, rest: str):
        me = now()
        if me is None or word != "design":
            return command(word, rest)
        first, _, more = rest.strip().partition(" ")
        if first in ("", "list"):
            return "Your designs: " + (", ".join(f"{d['name']} ({len(d['pieces'])})" for d in me.all) or "none; /build design keep") + "."
        return me.keep() if first == "keep" else me.call(more if first == "name" else rest)
    menu._put_up, menu.command = _put_up, _command


def joined(server) -> None:
    """Called by build_tools.joined."""
    global _now
    _now = None
    b = getattr(getattr(getattr(server, "trade", None), "placing", None), "building", None)
    if b is None or b.menu is None or not build_tools.on("designs"):
        return
    from . import progress_save
    me = Designs(server)
    progress_save.keep(progress_save.character_register(server), "designs", me.dump, me.load)
    _now = me
    _hook_menu(b.menu)
