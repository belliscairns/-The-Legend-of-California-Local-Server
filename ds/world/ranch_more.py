"""More for the ranch (ALTA_RANCH_MORE, a list of words, off without it; 1: all of them). Its rows need ALTA_RANCH_PAGE=1.

  where     no claim within 50 m of a place of the game and 10 m of an outpost, measured from the claim's edge
  bonus     the location bonus: a ranch within 500 m of an outpost rides free from and to the outpost nearest to it; any other one is
            "Wilderness", and travelling between one's claims rests 20 minutes in place of 30
  travel    "Your ranch" and "Your tent" on the stagecoach's page; F at a ranch's own stagecoach: the same page without a driver; and
            from the page of the ranch or the tent to the other one, for nothing, then a rest
  pack      the ranch is packed up with everything on it and unpacked at another place. 1000 ranch coins, twice as much each time
  name      the company has a name of one's own: a list on the ranch's page, or "/build name Black Creek"

NO NEW FORM: rows of the list window, the jump of the stagecoach (body_report.jump), things put up as local_world.py puts them back.
READ: distances STUI_LandClaimWorldSettings_Default (DistanceFromPOIs 5000, DistanceFromOutposts 1000; roads 100: no road is in this
server's data, so that rule is NOT made); DCR_LandClaim_MainBase DistanceConsideredNearOutpost 50000, traits FreeLocalStagecoachTravel
and FastTravelCooldownMult -0.33333; DR_Player_LocationManager 1800 s; DR_TravelMap needs two claims; DR_RanchPanel: price, "Your ranch
is empty", all or nothing, everything is packed with its place against the claim.
INFERRED: the 50 m begin at the middle of a place (how far its houses reach is known for outposts only).
OURS: where one arrives; that a building, and what stands in it, keeps its height over the ground; contents of boxes, fuel and claimed
beds move with it; what finds no room stays packed and the row stays there."""
from __future__ import annotations

import logging
import math

from .. import switches
from . import build_place, building
from .company_page import CompanyPage
from .shop_pages import Line
from .trade import Refused

log = logging.getLogger("ds.ranch_more")

SWITCH = "ALTA_RANCH_MORE"
WORDS = ("where", "bonus", "travel", "pack", "name")
FROM_OUTPOST, FROM_POI = 1_000.0, 5_000.0
NEAR_OUTPOST = 50_000.0
REST, WILDER = 1800.0, 1.0 - 0.33333
PRICE = 1000.0
COACH = "stagecoach_ranch"
NAME_LETTERS = 24                                        # OURS: "<name> Progress" has to fit
NAMES = ("Black Creek", "Broken Wheel", "Copper Ridge", "Lone Pine", "Iron Horse", "Red Canyon", "Silver Spur", "Three Rivers")
SPOTS = ((0.0, 500.0), (500.0, 0.0), (0.0, -500.0), (-500.0, 0.0), (500.0, 500.0), (-500.0, -500.0))      # READ: a tent's is 500 to its Y
TOO_NEAR_POI = "Too close to a point of interest"
SITE_FIRST = "give up the building site first"
_now: "Ranch | None" = None


def on(word: str) -> bool:
    if not switches.on(SWITCH, other=True):
        return False
    said = switches.text(SWITCH).strip().lower()
    return said in switches.ON_WORDS or word in {w.strip() for w in said.split(",")}


def now() -> "Ranch | None":
    return _now if _now is not None and _now.here() else None


# --- what moves with a thing ------------------------------------------------------------------------------------------
def _store(trade):
    from . import storage
    return storage.of(trade)


def _box_out(me, n: int):
    store = _store(me.trade)
    box = store.box(n) if store is not None else None
    if box is None or not box.slots:
        return None
    dump = box.dump()
    box.slots.clear()
    return dump


def _box_in(me, n: int, state) -> None:
    store = _store(me.trade)
    store.boxes.pop(n, None)
    store.kept[store._where(n, me.placing.up[n])] = state


def _stations():
    from . import stations
    return stations._kept.get("stations")


def _fire_out(me, n: int):
    made = _stations()
    fire = made.fire(n) if made is not None and made.world is me.world else None
    if fire is None:
        return None
    fire.advance(me.world.clock)
    if fire.empty() and not fire.active:
        return None
    dump = fire.dump()
    fire.take_all()
    return dump


def _fire_in(me, n: int, state) -> None:
    made = _stations()
    made.fires.pop(n, None)
    made.kept[made._where(n, me.placing.up[n])] = state


def _bed_out(me, n: int):
    from . import rest
    r = rest.now()
    return True if r is not None and r.is_bed(n) and r._spot(n) in r.claimed else None


def _bed_in(me, n: int, state) -> None:
    from . import rest
    if rest.now() is not None:
        rest.now().claimed.add(rest.now()._spot(n))


def _level_out(me, n: int):
    """The upgrades of a station: else placing.take keeps them for the next one that is put up, and the unpacked one has none."""
    from . import upgrades
    ups = upgrades.of(me.trade)
    level = ups.level(n) if ups is not None else 0
    if not level:
        return None
    ups.levels[n] = 0
    return level


def _level_in(me, n: int, state) -> None:
    from . import upgrades
    ups = upgrades.of(me.trade)
    if ups is not None:
        ups.levels[n] = min(int(state), len(upgrades.data().get(me.placing.up[n], ())))


def _work_out(me, n: int):
    """What a station that works by itself has in work, ready and waiting (station_work.py)."""
    from . import station_work
    work = station_work.of(me.trade)
    if work is None or work.word(n) not in station_work.AUTO:
        return None
    machine = work.machines.get(work._where(n))
    return work.machines.pop(work._where(n)).dump() if machine is not None and not machine.empty() else None


def _work_in(me, n: int, state) -> None:
    from . import station_work
    work = station_work.of(me.trade)
    work.machines[work._where(n)] = station_work.Machine.load(work.key_of(n), state)


def _places_out(me, n: int):
    """The storage boxes in a cabinet (cabinets.py): with them in it, it cannot be taken down."""
    from . import cabinets
    made = cabinets._now
    if made is None or made.store is not _store(me.trade) or not made.of(n):
        return None
    return made.boxes.pop(made.store._where(n, cabinets.CABINET), None)


def _places_in(me, n: int, state) -> None:
    from . import cabinets
    made = cabinets._now
    made.boxes[made.store._where(n, cabinets.CABINET)] = list(state)


IN_A_STATION: dict = {"fire": (_fire_out, _fire_in), "level": (_level_out, _level_in), "work": (_work_out, _work_in)}


def _mill_out(me, n: int):
    """The same of the saw mill that belongs to a Lumber Mill (build_more.py)."""
    from . import build_more
    mill = build_more.mill_of(me.b, n) if build_more.on("objects") else None
    if mill is None:
        return None
    out = {name: state for name, (take, _back) in IN_A_STATION.items() if (state := take(me, mill)) is not None}
    return out or None


def _mill_in(me, n: int, state) -> None:
    from . import build_more
    me.b.tidy()                                          # it comes with its house
    mill = build_more.mill_of(me.b, n)
    if mill is None:
        raise Refused("the saw mill has no room")
    for name, value in state.items():
        IN_A_STATION[name][1](me, mill, value)


CARRIED: dict = {"box": (_box_out, _box_in), "places": (_places_out, _places_in), "bed": (_bed_out, _bed_in), **IN_A_STATION,
                 "mill": (_mill_out, _mill_in)}          # home_more.py adds its own


def _nobody_for(me, state: dict) -> str:
    """The part of a packed thing's state that nothing can take now, for its switch is off: the thing stays packed, or it would be lost."""
    from . import cabinets, home_more, rest, station_work, upgrades
    there = {"box": _store(me.trade), "places": cabinets._now, "fire": _stations(), "work": station_work.of(me.trade), "level": upgrades.of(me.trade),
             "bed": rest.now(), "trophy": home_more.now(), "sign": home_more.now()}
    for name, value in state.items():
        if name == "mill":
            from . import build_more
            if not build_more.on("objects") or _nobody_for(me, value):
                return name
        elif name != "look" and (name not in CARRIED or there.get(name) is None):      # "look": of a save from before 26 December; it stands as it was built
            return name
    return ""


class Ranch:
    def __init__(self, server) -> None:
        self.server, self.world, self.trade = server, server.world, server.trade
        self.placing, self.b = self.trade.placing, self.trade.placing.building
        self._game = self.world.things
        kept = getattr(self.world, "_ranch_more", None) or {}        # a kept world without a saved game
        self.name, self.moves, self.packed = str(kept.get("name") or ""), int(kept.get("moves") or 0), list(kept.get("packed") or [])
        self.ready = self.world.clock + float(kept.get("rest") or 0.0)

    def here(self) -> bool:
        return self.world.things is self._game

    # -- where a claim may be --
    def forbidden(self, key: str, at) -> str:
        """"" or why this claim cannot be founded there."""
        from .outposts import FOUND_WITHIN
        from .permission import OCCUPIED
        kind = "ranch" if key == building.RANCH else building.data()["claims_land"].get(key)
        if not kind or not on("where"):
            return ""
        half = float((building.data()["claims"].get(kind) or {}).get("half") or 0.0)
        for place in getattr(getattr(self.world, "outposts", None), "places", ()) or ():
            away = FROM_OUTPOST if place.what == "outpost" else FROM_POI
            if math.dist(at[:2], place.at[:2]) < half + max(0.0, place.reach - FOUND_WITHIN) + away:
                return OCCUPIED if place.what == "outpost" else TOO_NEAR_POI
        return ""

    # -- the location bonus --
    def claim(self, kind: str = "ranch"):
        return next((c for c in self.b.claims() if c.kind == kind), None)

    def local_outpost(self):
        """The outpost a ranch near it rides free to; None: Wilderness, or no ranch."""
        claim, outposts = self.claim(), getattr(self.world, "outposts", None)
        if claim is None or outposts is None or not on("bonus"):
            return None
        near = min(outposts.outposts(), key=lambda p: math.dist(p.at[:2], claim.place[:2]), default=None)
        return near if near is not None and math.dist(near.at[:2], claim.place[:2]) <= NEAR_OUTPOST else None

    def bonus_words(self) -> str:
        near = self.local_outpost()
        return f"- Near {near.name}: free coach"[:44] if near is not None else "- Wilderness: travel rests 20 minutes only"

    def fare(self, start, to, cost: float) -> float:
        near = self.local_outpost()
        return 0.0 if near is not None and near.key in {getattr(p, "key", None) for p in (start, to)} else cost

    # -- travelling --
    def arrival(self, claim) -> tuple:
        """A free spot on the claim, its height a little over the ground."""
        from .stagecoach import LIFT
        built = [p for p in build_place.standing(self.b) if p.kind in ("wall", "floor")]
        for u, v in (*SPOTS, *((far * a, far * b) for far in (900.0, 1500.0, 2500.0) for a, b in ((0, 1), (1, 0), (0, -1), (-1, 0)))):
            dx, dy = build_place.turned(u, v, claim.yaw)
            x, y = claim.place[0] + dx, claim.place[1] + dy
            if not self.b.building_at(x, y) and all(math.dist((x, y), t.place[:2]) > 150.0 for t in self.world.things.values()) \
                    and not any(p.covers(x, y, 100.0) for p in built):      # nor in a wall or under a floor one built
                break
        else:
            x, y = claim.place[0] + build_place.turned(*SPOTS[0], claim.yaw)[0], claim.place[1] + build_place.turned(*SPOTS[0], claim.yaw)[1]
        return round(x, 1), round(y, 1), round(self.placing._ground(x, y) + LIFT, 1)

    def _ride(self, claim_or_driver, name: str, start_at, cost: float) -> str:
        """stagecoach.Coaches.travel for a place of one's own, or from one: pays, jumps, and that module watches over the arrival."""
        from . import stagecoach
        coaches = stagecoach.of(self.world)
        tracker = getattr(self.server, "body_tracker", None)
        if tracker is not None and not tracker.place_known():
            raise Refused("stand up first and try again")
        to = claim_or_driver
        at = self.arrival(to) if isinstance(to, building.Claim) else (to.arrive[0], to.arrive[1], to.arrive[2] + stagecoach.LIFT)
        shops = self.trade.shops
        if cost > 0:
            shops._pay(cost, "cash")
        try:
            gone = self.world.move_player(at)
        except Exception as ex:  # noqa: BLE001 - the money comes back first
            log.warning("[RANCH] the jump failed: %s: %s", type(ex).__name__, ex)
            gone = False
        if not gone:
            if cost > 0:
                shops._earn(cost, "cash")
            raise Refused("you cannot leave now, try again")
        coaches.ride = {"fare": cost, "at": [round(v, 1) for v in at], "name": name, "seconds": math.dist(start_at[:2], at[:2]) / stagecoach.SPEED}
        log.info("[RANCH] on the way to %s for %.0f dollars", name, cost)
        self._shut()
        return f"You go to {name}" + (f" for {cost:.0f} dollars." if cost else ", free of charge.")

    def _shut(self) -> None:
        from . import shop_window
        window = shop_window.current(self.trade)
        if window.open:
            window.hide()

    def _may_go(self):
        from . import stagecoach
        coaches = stagecoach.of(self.world)
        if coaches is None:
            raise Refused("travelling is switched off (ALTA_STAGECOACH=1)")
        why = coaches.not_you()
        if why:
            raise Refused(why)
        return coaches

    def by_coach(self, kind: str) -> str:
        """A row of the driver's page: to one's own land."""
        coaches = self._may_go()
        driver, claim = coaches.near(), self.claim(kind)
        if driver is None:
            raise Refused("there is no coach driver next to you")
        if claim is None:
            raise Refused(f"you have no {kind} any more")
        from .stagecoach import COST
        near = self.local_outpost()                      # READ: with the trait the coach is free from and to that outpost
        cost = 0.0 if near is not None and near.key == driver.place.key else COST
        return self._ride(claim, f"your {kind}", driver.place.at, cost)

    def from_ranch(self, number: int, key: str) -> str:
        """The ranch's own stagecoach: to an outpost."""
        coaches = self._may_go()
        thing = self.world.things.get(number)
        if thing is None or math.dist(thing.place[:2], self.world.player.position[:2]) > 600.0:
            raise Refused("go to your stagecoach first")
        to = coaches.drivers.get(key)
        if to is None or key not in coaches.outposts.found["outpost"]:
            raise Refused("no coach goes there")
        from .stagecoach import COST
        return self._ride(to, to.place.name, thing.place, self.fare(None, to.place, COST))

    def rest_left(self) -> float:
        return max(0.0, self.ready - self.world.clock)

    def between(self, kind: str) -> str:
        """READ DR_TravelMap: from one claim to the other, then a rest."""
        self._may_go()
        claim, here = self.claim(kind), self.b.claim_at(*self.world.player.position[:2])
        if claim is None:
            raise Refused(f"you have no {kind} any more")
        if here is None or here.kind == kind:
            raise Refused("you travel from your other land only")
        if self.rest_left() > 0:
            raise Refused(f"you can travel again in {math.ceil(self.rest_left() / 60)} min")
        said = self._ride(claim, f"your {kind}", here.place, 0.0)
        wild = on("bonus") and self.claim() is not None and self.local_outpost() is None
        self.ready = self.world.clock + REST * (WILDER if wild else 1.0)
        return said

    # -- packing up --
    def price(self) -> float:
        return PRICE * 2 ** self.moves

    def on_it(self, claim) -> list[int]:
        """What is packed, in the order it is taken down: loose things, kit pieces, houses."""
        from . import build_more
        data = building.data()
        rows = [(2 if k in data["buildings"] else 1 if k in data["kit"] else 0, n) for n, k in self.b.on_claim(claim)
                if build_more.house_of(self.b, n) is None and k not in data["claims_land"]]
        return [n for _, n in sorted(rows)]

    def pack(self, number: int) -> str:
        from . import build_more, local_world
        self.trade.awake()
        claim = next((c for c in self.b.claims() if c.number == number and c.kind == "ranch"), None)
        if claim is None:
            raise Refused("the ranch does not stand there any more")
        if self.packed:
            raise Refused("unpack what is packed first")
        things = self.on_it(claim)
        if not things:
            raise Refused("your ranch is empty: take it down instead")
        if getattr(getattr(self.b.menu, "more", None), "sites", None) is not None and self.b.menu.more.sites.sites:
            raise Refused(SITE_FIRST)
        if self.trade.crafting.job is not None:
            raise Refused("wait until your crafting is done")
        shops, cost = self.trade.shops, self.price()
        shops._pay(cost, "coins")                        # Refused: he has not so many. Given back when something does not come along
        base, rows, gone = self.placing._ground(*claim.place[:2]), [], []
        try:
            for n in things:
                key, pose = self.placing.up[n], local_world.pose(self.world.things[n])
                rows.append({"n": n, "key": key, "pose": pose, "state": {}})
            for row in rows:                             # first all contents: a pantry's slots hang on the cabinet's
                for name, (out, _back) in CARRIED.items():
                    state = out(self, row["n"])
                    if state is not None:
                        row["state"][name] = state
            for row in rows:
                build_more.collected(self.trade, lambda row=row: self.placing.take(row["n"]))
                gone.append(row)
            self.placing.take(number)
        except Exception as ex:                          # all or nothing
            for row in sorted(rows, key=lambda r: any(r is g for g in gone)):      # what still stands first: that cannot fail
                try:
                    n = self._up(row["key"], row["pose"]["place"], row["pose"]["yaw"]) if any(row is g for g in gone) else row["n"]
                except (Refused, ValueError) as no:      # no room for it any more: packed, with what is in it, and the page unpacks it
                    log.warning("[RANCH] %s stays packed: %s", row["key"], no)
                    self.packed.append(self._relative(claim, base, row, rows))
                    continue
                self._states(n, row["state"])
            self._keep()
            self.b.tidy()
            shops._earn(cost, "coins")
            if isinstance(ex, Refused):
                raise
            log.warning("[RANCH] it was not packed: %s: %s", type(ex).__name__, ex)
            raise Refused("it cannot be packed now") from None
        self.packed = [self._relative(claim, base, row, rows) for row in rows]
        self.moves += 1
        self._keep()
        log.info("[RANCH] packed: %d things for %g coins", len(rows), cost)
        return f"Your ranch is packed: {len(rows)} things. Found a ranch elsewhere and unpack it there."

    def _states(self, number: int, state: dict) -> None:
        for name, value in state.items():
            if name in CARRIED:
                try:
                    CARRIED[name][1](self, number, value)
                except Exception as ex:  # noqa: BLE001 - the thing itself stands
                    log.warning("[RANCH] %s of entity %d is not put back: %s: %s", name, number, type(ex).__name__, ex)

    def _relative(self, claim, base: float, row: dict, rows: list) -> dict:
        x, y, z = row["pose"]["place"]
        u, v = claim.local(x, y)
        group = self._group(row, rows)
        gx, gy = claim.local(*group)
        return {"key": row["key"], "at": [round(u, 1), round(v, 1), round(z - self.placing._ground(*group), 1)], "yaw": round(row["pose"]["yaw"] - claim.yaw, 2),
                "of": [round(gx, 1), round(gy, 1)], "state": row["state"]}

    def _group(self, row: dict, rows: list) -> tuple:
        """The spot whose ground this thing's height is measured from: its own; for what is built of pieces, and what stands on or in it,
        one spot for all of it, so that nothing is torn apart on other land."""
        data = building.data()
        x, y = row["pose"]["place"][:2]
        if row["key"] in data["buildings"]:
            return x, y
        kits = [r["pose"]["place"][:2] for r in rows if r["key"] in data["kit"]]
        near = [k for k in kits if math.dist(k, (x, y)) < 600.0]
        if row["key"] in data["kit"] or near:
            return min(kits)
        for r in rows:
            plan = (data["buildings"].get(r["key"]) or {}).get("plan")
            if plan and math.dist(r["pose"]["place"][:2], (x, y)) < 2_000.0:
                first = self.b.anchor(r["key"])
                yaw = r["pose"]["yaw"] - first["yaw"]
                dx, dy = build_place.turned(*first["at"][:2], yaw)
                u, v = build_place.turned(x - (r["pose"]["place"][0] - dx), y - (r["pose"]["place"][1] - dy), -yaw)
                x0, y0, x1, y1 = data["plans"][plan]["box"]
                if x0 <= u <= x1 and y0 <= v <= y1:
                    return tuple(r["pose"]["place"][:2])
        return x, y

    def _up(self, key: str, at, yaw: float) -> int:
        """As local_world.LocalWorld._place: nothing is paid and no challenge counts it. ValueError: no room."""
        from . import loot, placing
        spawn = loot._spawn(loot.BAG_CARRIER, placing.picture(self.placing.row(key)), tuple(round(float(v), 1) for v in at), round(yaw % 360.0, 1))
        number = self.world.add_thing(spawn).number
        self.placing.up[number] = key
        return number

    def unpack(self, number: int) -> str:
        self.trade.awake()
        claim = next((c for c in self.b.claims() if c.number == number and c.kind == "ranch"), None)
        if claim is None or not self.packed:
            raise Refused("there is nothing to unpack")
        order = building.data()["buildings"]
        rows, left, up = sorted(self.packed, key=lambda r: (r["key"] not in order, r["key"] not in building.data()["kit"])), [], 0

        def spot(u: float, v: float) -> tuple:
            dx, dy = build_place.turned(u, v, claim.yaw)
            return claim.place[0] + dx, claim.place[1] + dy
        from . import build_solid                        # ALTA_BUILD_SOLID: no wall comes up where he stands
        from .placing import Pose
        for row in rows:
            pose = Pose((*spot(*row["at"][:2]), self.placing._ground(*spot(*row["of"])) + row["at"][2]), claim.yaw + row["yaw"])
            if build_solid.in_the_way(self.b, row["key"], pose):
                raise Refused("you stand where a part of it comes: step aside")
        for row in rows:
            x, y = spot(*row["at"][:2])
            try:
                if no := _nobody_for(self, row["state"]):
                    raise Refused(f"nothing takes its {no} now")
                n = self._up(row["key"], (x, y, self.placing._ground(*spot(*row["of"])) + row["at"][2]), claim.yaw + row["yaw"])
            except (Refused, ValueError) as ex:          # no room now: it stays packed
                log.info("[RANCH] %s stays packed: %s", row["key"], ex)
                left.append(row)
                continue
            self._states(n, row["state"])
            up += 1
        self.packed = left
        self._keep()
        self.b.tidy()
        if not up:
            raise Refused("there is no room for it now")
        return f"{up} things stand again." + (f" {len(left)} are still packed: come back for them." if left else "")

    # -- the company's name --
    def call(self, text: str) -> str:
        from .company import plain
        from . import word_filter                        # ALTA_WORD_FILTER; the same text without it
        name = word_filter.clean(plain(text))[:NAME_LETTERS].strip()
        if len(name) < 2:
            raise Refused("a name has 2 to 24 plain letters")
        self.name = name
        self._keep()
        return f"Your company is called {name} now."

    # -- saved with the world --
    def dump(self) -> dict:
        return {"name": self.name, "moves": self.moves, "rest": round(self.rest_left(), 1), "packed": self.packed}

    def _keep(self) -> None:
        self.world._ranch_more = self.dump()

    def load(self, saved) -> None:
        if not isinstance(saved, dict):
            raise ValueError("no ranch")
        packed = []
        for r in saved.get("packed") or []:
            at, of = [float(v) for v in r["at"]], [float(v) for v in r["of"]]
            if len(at) != 3 or len(of) != 2 or not all(map(math.isfinite, (*at, *of, float(r["yaw"])))):
                raise ValueError("a packed thing without a place")
            packed.append({"key": str(r["key"]), "at": at, "yaw": float(r["yaw"]), "of": of, "state": dict(r.get("state") or {})})
        moves, rest = int(saved.get("moves") or 0), float(saved.get("rest") or 0.0)
        self.packed, self.moves = packed, max(0, min(moves, 20))
        self.ready = self.world.clock + min(max(0.0, rest), REST)
        self.name = str(saved.get("name") or "")[:NAME_LETTERS]
        self._keep()


# --- the hooks ------------------------------------------------------------------------------------------------------------
def fare(world, start, to, cost: float) -> float:
    """HOOK stagecoach.Coaches.fare: 0 with the trait of the ranch; the same number without the word."""
    me = now()
    return me.fare(start, to, cost) if me is not None and me.world is world and on("bonus") else cost


def company(player=None) -> str:
    """HOOK company.company_name: the name of one's own; "" without."""
    me = now()
    return me.name if me is not None and on("name") else ""


def coach_rows(page) -> list:
    """HOOK stagecoach.CoachPage.lines: one's own land, over the outposts."""
    me = now()
    if me is None or not on("travel"):
        return []
    from .stagecoach import COST
    near, out = me.local_outpost(), []
    for kind in ("ranch", "tent"):
        if me.claim(kind) is not None:
            cost = 0.0 if near is not None and near.key == page.driver.place.key else COST
            out.append(Line(f"Your {kind}", cost, "cash", act=lambda kind=kind: me.by_coach(kind)))
    return out


def page_rows(page, claim) -> list:
    """HOOK ranch.Ranch.lines, at its end."""
    me, out = now(), []
    if me is None:
        return out
    if on("travel"):
        for c in me.b.claims():
            if c.kind != claim.kind and c.kind in ("ranch", "tent"):
                left = math.ceil(me.rest_left() / 300.0) * 5
                out.append(Line(f"Travel to your {c.kind}" + (f" (in {left} min)" if left else ""), act=lambda k=c.kind: me.between(k),
                                short=f"Travel to your {c.kind}"))
    if claim.kind != "ranch":
        return out
    if on("bonus"):
        out.append(Line(me.bonus_words()))
    if on("pack"):
        if me.packed:
            out.append(Line(f"Unpack the ranch: {len(me.packed)} things", act=lambda: me.unpack(page.number), short="Unpack the ranch"))
        else:
            out.append(page.to("Pack up the ranch >", lambda: Pack(page.window, page.number, page)))
    if on("name"):
        out.append(page.to("Name the company >", lambda: Name(page.window, page.number, page)))
    return out


class Pack(CompanyPage):
    def title(self) -> str:
        return "Pack up the ranch"

    @property
    def hint(self) -> str:
        return "Right click: do it"

    def lines(self) -> list[Line]:
        me = now()
        claim = me and next((c for c in me.b.claims() if c.number == self.number), None)
        if claim is None:
            return [Line("The ranch is packed"), Line("- Found a ranch elsewhere (U)"), Line("- Its page unpacks everything")]
        many = len(me.on_it(claim))
        if not many:
            return [Line("Your ranch is empty. Take it down instead")]
        return [Line("Pack up everything on it", me.price(), "coins", act=self._pack),
                Line(f"- {many} things, with what is in them", short="- All things, with what is in them"),
                Line("- The next time costs twice as much")]

    def _pack(self) -> str:
        said, window = now().pack(self.number), self.window
        window.world.at(window.world.clock + 2.0, lambda: window.hide() if window.open and window.page is self else None)
        return said

    def fixed(self) -> list[Line]:
        return [self.back("Back", self.home)] if now() is not None and now().claim() is not None else []


class Name(CompanyPage):
    def title(self) -> str:
        return "Name the company"

    @property
    def hint(self) -> str:
        return "Right click: that is its name"

    def lines(self) -> list[Line]:
        me = now()
        return [Line(name, act=lambda name=name: self._call(name), chosen=name == me.name) for name in NAMES]

    def _call(self, name: str) -> str:
        said = now().call(name)
        self.window.page = self.home
        return said

    def fixed(self) -> list[Line]:
        return [Line("- Any other: /build name and the name"), self.back("Back", self.home)]


class OwnCoach(CompanyPage):
    """The ranch's own stagecoach."""
    hint = "Right click: pay and go there"

    def title(self) -> str:
        return "Stagecoach"

    def lines(self) -> list[Line]:
        from . import stagecoach
        from .outposts import far
        me, coaches = now(), stagecoach.of(self.trade.world)
        thing = self.trade.world.things[self.number]
        if coaches is None or me is None:
            return [Line("No coach comes here")]
        found = [d for d in coaches.drivers.values() if d.place.key in coaches.outposts.found["outpost"]]
        found.sort(key=lambda d: math.dist(d.place.at[:2], thing.place[:2]))
        out = []
        for d in found:
            way = f", {far(thing.place, d.place.at)}"
            out.append(Line(d.place.name[:44 - len(way)].rstrip() + way, me.fare(None, d.place, stagecoach.COST), "cash",
                            act=lambda key=d.place.key: me.from_ranch(self.number, key)))
        return out or [Line("It goes to outposts you have been to"), Line("You know none yet")]


def _at_thing(window, number: int):
    me = now()
    if me is None or not on("travel") or window.trade.placing.up.get(number) != COACH:
        return None
    return OwnCoach(window, number)


def _hook(me: Ranch) -> None:
    placing = me.placing
    if not getattr(placing, "_ranch_more_hooked", False):
        placing._ranch_more_hooked, put_up = True, placing.put_up

        def ranch_put_up(key: str, *args, **kw) -> str:
            one = now()
            pose = kw.get("pose")
            if one is not None:
                x, y = one.world.player.position[:2]
                no = one.forbidden(key, pose.at if pose is not None else (x, y))
                if no:
                    raise Refused(no)
            said = put_up(key, *args, **kw)
            if one is not None and key == building.RANCH:
                from . import red_message
                near = one.local_outpost()
                if one.packed and on("pack"):
                    red_message.say("F at the post unpacks your ranch")
                elif on("bonus"):
                    red_message.say(f"Near {near.name}: the coach is free there" if near is not None else "Wilderness: you travel more often")
            return said
        placing.put_up = ranch_put_up
    menu = me.b.menu
    if menu is not None and not getattr(menu, "_ranch_more_hooked", False):
        menu._ranch_more_hooked, command = True, menu.command

        def ranch_command(word: str, rest: str):
            if word == "name" and now() is not None and on("name"):
                return now().call(rest)
            return command(word, rest)
        menu.command = ranch_command


def joined(server) -> None:
    """HOOK: ds/server.py, by name, after ranch, permission, tent and build_more. Raises nothing that the caller does not log."""
    global _now
    _now = None
    placing = getattr(getattr(server, "trade", None), "placing", None)
    if placing is None or placing.building is None or not switches.on(SWITCH, other=True):
        return
    from . import progress_save, shop_pages
    me = Ranch(server)
    progress_save.keep(progress_save.world_register(server), "ranch_more", me.dump, me.load)
    _now = me
    _hook(me)
    if _at_thing not in shop_pages.THINGS:
        shop_pages.THINGS.insert(0, _at_thing)
