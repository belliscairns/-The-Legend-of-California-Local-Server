"""Two traders who are on the road: Salvador Rojas and the prospector. Each stands at an outpost for a while, then at another.

Off unless ALTA_WANDERERS is set (needs ALTA_OUTPOSTS and ALTA_TRADE).

  ALTA_WANDERERS=1            both, or by name: ALTA_WANDERERS=vendor or =prospector
    vendor        Salvador Rojas, "a dealer in rare goods": his own shop (shops.py, wandering_vendor), also by night
    prospector    Chiggins: ores, bars and worn pickaxes (prospector); by night he is away
  ALTA_WANDERERS_LOOKS=1      they look like themselves. Without it they have the body of an outpost's shopkeeper, the one form of
                              their kind the game was SEEN to take (as lawless.py and stagecoach.py do): a step of its own
  ALTA_WANDERERS_WAGON=1      (with ALTA_WANDERERS_LOOKS; NOT SEEN in the game) Salvador sits on his wagon. Without it he sits in the air: his
                              clips are all seated, 55 above his feet (the owner's note 43, "should be sat down but floating"). The wagon
                              is drawn as a thing that was put up (script 36 with a mesh: SEEN form, another mesh of the game's own list)
                              It is sent WITHOUT collision: the player walks through it and can use Salvador from any side
  ALTA_WANDERERS_WAGON=solid  the same wagon, and it stops the body: bit 47 of script 36, the one SEEN on doors and ladders. This mesh
                              was never sent with it: NOT SEEN, off by default. How well the mesh stops a body is the mesh's own
                              matter (as build_solid.py says of every mesh), and so is what it does to him who sits on it: UNKNOWN.
                              OURS: it never comes up round the player. While he stands in its place (the model's box and half a
                              body more) the wagon and Salvador wait, as build_solid.py's put_up() refuses a thing he stands in
  Where they are: "Travelling traders >" at every shopkeeper while one of them is somewhere, and a red line when one comes to an outpost the player has found.

READ (reader DR_Component_WorldEvent_WanderingVendor, DR_WorldVendor state 4, all_DCR.txt): the wandering vendor goes from one stop
  of the stagecoach to another that is 1 to 5 km away; he alone has AvailableAtNight. The prospector stands at a special place of
  the world, with one limited list; where that place is stands in no file that was read: UNKNOWN.
READ (DR_WanderingVendor, DR_Component_WorldEvent_WanderingVendor, SM_Gameplay_WanderingVendor_A): the game puts him on his wagon, at the
  model's socket "Attach", looking where the wagon goes, and there he plays the vihuela (his clip Idle_A has the song in it: the game itself
  plays it, on the bus of its MUSIC volume: with that slider at 0 nobody hears it). A mule stands in the shafts: not made here, for the
  server's animals walk away. The wagon does not roll and its two lanterns are not lit: script 3678, never sent.
READ (DR_WanderingVendor, state 1): the game draws the wagon with a "Static Mesh Scene State" and that script has no collision state of its
  own (DR_Component_Placeable has one, state 48, behind its bit 47). Whether one walks through the wagon in the real game is UNKNOWN.
WIKI: Salvador comes every 60 to 120 minutes, without a warning. The prospector leaves at nightfall.
OURS: there are no roads on the server, so nobody rides: he is at the stop, or away. He stays 40 minutes, the prospector 60; from one
  coming to the next 60 to 120 minutes go by; nobody leaves while the player is within 100 m; the prospector also comes to the
  outposts; the two are never at one outpost; the red line. The time runs only while somebody is in the world."""
from __future__ import annotations

import logging
import math
import random
from dataclasses import replace

from . import habitat, regular, shop_pages
from .. import switches

log = logging.getLogger("ds.wanderers")

SWITCH, LOOKS, WAGON, PART = "ALTA_WANDERERS", "ALTA_WANDERERS_LOOKS", "ALTA_WANDERERS_WAGON", "wanderers"
SOLID_WORD = "solid"                                     # ALTA_WANDERERS_WAGON=solid: the wagon with the bit that stops the body
SHOW, HIDE = 12_000.0, 15_000.0                          # as townsfolk.py
NEAR = 10_000.0                                          # so near, he does not leave
STEP = (100_000.0, 500_000.0)                            # READ: how far one journey goes
AGAIN = (3600.0, 7200.0)                                 # WIKI: from one coming to the next
RETRY, KILLED = 5.0, 1800.0                              # as townsfolk.py
BESIDE = 150.0                                           # from the clear spot where the coach's passengers arrive
WAGON_MESH = 8246                                        # SM_Gameplay_WanderingVendor_A in the game's dictionary: no announcing
SEAT = (96.2, 141.2)                                     # READ, its socket Attach: so far before its middle, so high above the ground
MODEL_TURN = -90.0                                       # READ: the model looks along its y, the wagon goes along x
# Where the wagon stands at each kind of outpost and where it looks, from the outpost's middle. MEASURED (data/outpost_ground.json, poi_placements.json):
# nothing is built or stands within 50 of it, the driver and who arrives have 150, the ground under its wheels is the levelled one, and at every
# outpost of that kind it lies within 6 of the wagon's own height under all four (nearer to the edge one wheel hung 24 in the air at San Luis
# Obispo Millworks, and from beside that wheel his button was 205 away, the game's reach is 200). OURS: which of all such places.
# The wagon is sent without collision (`_drive_up`), so the player can also walk into it and use him from any side: "beside the wheels" is
# where he has to stand only with ALTA_WANDERERS_WAGON=solid, if that mesh stops him (NOT SEEN).
# The player is in the wagon's way inside this. READ: the model's own box from its middle, along the way it goes: so far behind, so far
# ahead, so far to each side (the numbers of tests/test_trading.py, not read again on 28 December). OURS: half a body more. No wider: the
# view test stands 180 beside him (view_test.BESIDE), 34 outside the box. Whether a body so near a solid wagon is free: NOT SEEN.
# It is less than build_solid.py takes for the same question (WIDE, 45): a body 30 to 45 outside the box counts as free here and would
# be refused there. Before a hidden run with =solid: stand some metres from the stop, and look whether a body beside a wheel is pushed.
BOX, HALF_A_BODY = (-228.0, 385.0, 146.0), 30.0
WAGONS = {
    "Outpost_Armor": (-673.0, 262.0, 90.0), "Outpost_Food": (-449.0, 955.0, 60.0), "Outpost_General": (-444.0, -1152.0, 90.0),
    "Outpost_Horse": (129.0, 2019.0, 90.0), "Outpost_Prospector": (1550.0, 600.0, 30.0), "Outpost_Weapons": (771.0, -878.0, -90.0),
    "Outpost_Woodworking": (-480.0, 950.0, 150.0),
}
KINDS = {                                                # name -> (his shop, his own body, what he is called, how long he stays)
    "vendor": ("wandering_vendor", "vendor_wandering", "Salvador Rojas", 2400.0),
    "prospector": ("prospector", "vendor_prospector", "Chiggins the Prospector", 3600.0),
}


def wanted() -> tuple:
    word = switches.text(SWITCH).strip().lower()
    if not word or not switches.is_on(word, other=True):
        return ()
    if switches.is_on(word):
        return tuple(KINDS)
    chosen = {w.strip() for w in word.replace("+", ",").split(",") if w.strip()}
    for wrong in sorted(chosen - set(KINDS)):
        log.warning("[WANDERERS] %s has no %r; there are %s", SWITCH, wrong, ", ".join(KINDS))
    return tuple(k for k in KINDS if k in chosen)


def wagon_on() -> bool:
    """ALTA_WANDERERS_WAGON=1 or =solid."""
    return switches.on(WAGON) or wagon_solid()


def wagon_solid() -> bool:
    """ALTA_WANDERERS_WAGON=solid."""
    return switches.text(WAGON).strip().lower() == SOLID_WORD


def is_one(world, number) -> bool:
    """HOOK jobs.Jobs._is_giver: he has no jobs to give."""
    made = getattr(world, "wanderers", None)
    return made is not None and any(m.number == number for m in made.men.values())


class Man:
    def __init__(self, name: str) -> None:
        self.name = name
        self.shop, self.body, self.title, self.stays = KINDS[name]
        self.stop: str | None = None                     # the outpost's key while he is at one
        self.before: str | None = None                   # ... and the one he was at last
        self.until = 0.0                                 # he leaves then
        self.next = 0.0                                  # the next coming
        self.number: int | None = None
        self.wagon: int | None = None                    # ALTA_WANDERERS_WAGON: the thing he sits on
        self.waits = False                               # ALTA_WANDERERS_WAGON=solid: the player stands where the wagon comes up
        self.not_before = 0.0


class Wanderers:
    def __init__(self, server, names: tuple, ground=None) -> None:
        self.server, self.world, self.ground = server, server.world, ground
        self.outposts = server.world.outposts
        self.rng = random.Random(f"{self.outposts.seed} wanderers")
        self.men = {name: Man(name) for name in names}
        self.said = False

    # -- where --
    def clock(self) -> float:
        return getattr(self.world, "life_clock", self.world.clock)

    def stops(self) -> dict:
        """{key: outpost} with a stop of the coach."""
        from .stagecoach import STANDS
        return {p.key: p for p in self.outposts.outposts()
                if p.kind in STANDS and (self.outposts.kinds.get(p.kind) or {}).get("stands", {}).get("stagecoach")}

    def wagon(self, place, name: str) -> tuple | None:
        """(x, y, z), direction of the wagon he comes with; None: he has none."""
        if name != "vendor" or place.kind not in WAGONS or not (wagon_on() and switches.on(LOOKS)):
            return None
        from .townsfolk import _turned
        x, y, yaw = WAGONS[place.kind]
        return self._on_ground(place, *_turned(place, x, y, self.outposts.kinds[place.kind]["stands"]["stagecoach"]["at"][2], yaw))

    def in_its_way(self, place, name: str, x: float, y: float) -> bool:
        """ALTA_WANDERERS_WAGON=solid: a body at x, y stands where the wagon would come up. The game itself keeps the body out of a solid
        thing (build_solid.py), so it must not be made round him. Without the word `solid` never: that wagon stops nobody."""
        wagon = self.wagon(place, name) if wagon_solid() else None
        if wagon is None:
            return False
        (wx, wy, _), yaw = wagon
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        ahead, side = (x - wx) * c + (y - wy) * s, (y - wy) * c - (x - wx) * s
        return BOX[0] - HALF_A_BODY < ahead < BOX[1] + HALF_A_BODY and abs(side) < BOX[2] + HALF_A_BODY

    def _on_ground(self, place, at: tuple, turn: float) -> tuple:
        if place.source != "read":                       # no outpost of the game's stands there: on the bare ground
            low = self.ground(at[0], at[1]) if self.ground is not None else None
            at = (at[0], at[1], place.at[2] if low is None else low)
        return at, turn

    def spot(self, place, name: str = "") -> tuple:
        """(x, y, z), direction. On his wagon, when he comes with one; else beside the place where the coach's passengers arrive, which is clear for 2 m around (MEASURED,
        stagecoach.STANDS), away from the driver, looking at it."""
        from .stagecoach import STANDS
        from .townsfolk import _turned
        wagon = self.wagon(place, name)
        if wagon is not None:
            (x, y, z), yaw = wagon
            return (x + SEAT[0] * math.cos(math.radians(yaw)), y + SEAT[0] * math.sin(math.radians(yaw)), z + SEAT[1]), yaw
        (dx, dy, _), (ax, ay) = STANDS[place.kind]
        z = self.outposts.kinds[place.kind]["stands"]["stagecoach"]["at"][2]
        far = math.dist((dx, dy), (ax, ay)) or 1.0
        way = ((ax - dx) / far, (ay - dy) / far)
        return self._on_ground(place, *_turned(place, ax + BESIDE * way[0], ay + BESIDE * way[1], z, math.degrees(math.atan2(-way[1], -way[0]))))

    def _choose(self, man: Man, x: float, y: float):
        """The next stop: a journey away from the last one; the first time one of the five nearest to the player."""
        taken = {m.stop for m in self.men.values() if m is not man} | {man.before}
        free = [p for key, p in sorted(self.stops().items()) if key not in taken]
        last = self.stops().get(man.before) if man.before else None
        if last is not None:
            near = [p for p in free if STEP[0] <= math.dist(p.at[:2], last.at[:2]) <= STEP[1]]
        else:
            near = sorted(free, key=lambda p: math.dist(p.at[:2], (x, y)))[:5]
        rows = near or free
        return self.rng.choice(rows) if rows else None

    # -- time --
    def step(self, clock: float, x: float, y: float) -> None:
        from . import world_events
        stops, night = self.stops(), habitat.sky(habitat.now(self.world)).night
        for man in self.men.values():
            if man.stop is not None and man.stop not in stops:       # another world's outposts
                self._leave(man, clock)
            if man.stop is not None and clock >= man.until and math.dist(self.spot(stops[man.stop], man.name)[0][:2], (x, y)) > NEAR:
                self._leave(man, clock)
            if man.stop is None:
                if clock < man.next:
                    continue
                place = self._choose(man, x, y)
                if place is None:
                    man.next = clock + RETRY
                    continue
                man.stop, man.until, man.next = place.key, clock + man.stays, clock + self.rng.uniform(*AGAIN)
                log.info("[WANDERERS] %s is at %s for %.0f minutes", man.title, place.name, man.stays / 60.0)
                if place.key in self.outposts.found["outpost"]:
                    from . import red_message
                    red_message.say(f"{man.title} trades at {place.name}")
            place = stops[man.stop]
            at, yaw = self.spot(place, man.name)
            if man.number is not None:
                thing = self.world.things.get(man.number)
                if thing is None or (thing.health is not None and thing.health <= 0):
                    self._put_away(man)
                    man.number, man.not_before = None, clock + KILLED        # combat.py takes a dead one away
                    self._drive_off(man)
            away = world_events.shut(self.world, place.key) or (night and man.name != "vendor")
            far = math.dist(at[:2], (x, y))
            if man.number is not None and (far > HIDE or away):
                self._hide(man)
            elif man.number is not None:                 # a new join has new shops
                self._keeper(man)
            elif far <= SHOW and not away and clock >= man.not_before:
                if self.in_its_way(place, man.name, x, y):                   # =solid only: he and his wagon wait until the place is free
                    if not man.waits:
                        man.waits = True
                        log.info("[WANDERERS] %s waits with his solid wagon: the player stands in its place at %s", man.title, place.name)
                    continue
                man.waits = False
                self._show(man, at, yaw, place, clock)
            else:                                        # too far, shut, night or not yet: the next waiting is said in the log again
                man.waits = False

    def _leave(self, man: Man, clock: float) -> None:
        self._hide(man)
        log.info("[WANDERERS] %s has left; he comes again in %.0f minutes", man.title, max(0.0, man.next - clock) / 60.0)
        man.before, man.stop, man.waits = man.stop, None, False
        shops = self.server.trade.shops                  # his shelves go with him: he comes back with other goods
        for who in [w for w, row in shops._saved.items() if row.get("shop") == man.shop]:
            del shops._saved[who]

    def _keeper(self, man: Man) -> None:
        shops = self.server.trade.shops
        shops.kinds[man.number] = man.shop
        if man.name == "vendor":
            shops.all_night.add(man.number)

    def _show(self, man: Man, at: tuple, yaw: float, place, clock: float) -> None:
        from . import people, spawns
        try:
            self._drive_up(man, place)
            key = people.find(man.body if switches.on(LOOKS) else "vendor_outpost", spawns.RECIPES)
            spawn, = spawns.parse_spawns(key + "+")
            man.number = self.world.add_thing(replace(spawn, location=at, yaw=yaw)).number
        except Exception as ex:  # noqa: BLE001 - no room in the message, a missing data file: it is tried again
            self._drive_off(man)                         # no empty wagon
            man.not_before = clock + RETRY
            if not self.said:
                self.said = True
                log.warning("[WANDERERS] %s cannot be there: %s: %s", man.title, type(ex).__name__, ex)
            return
        self._keeper(man)
        log.info("[WANDERERS] %s (entity %d) %s at %s", man.title, man.number, "stands" if man.wagon is None else f"sits on his wagon ({man.wagon})",
                 place.name)

    def _drive_up(self, man: Man, place) -> None:
        """His wagon, before he sits on it. Raises when there is no room for it.
        It is only drawn: loot.placed() has the bit of the mesh (34) and not the bit of the collision (47, placing.SOLID; READ
        DR_Component_Placeable states 47 and 48), so the player walks through it. With ALTA_WANDERERS_WAGON=solid that bit is sent too:
        the bytes of a thing put up with ALTA_PLACE_SOLID (SEEN form), but never with this mesh: NOT SEEN. step() does not call this
        while the player stands in the solid wagon's place (in_its_way)."""
        from . import loot
        self._drive_off(man)
        wagon = self.wagon(place, man.name)
        if wagon is not None:
            at, yaw = wagon
            turn = (yaw + MODEL_TURN + 180.0) % 360.0 - 180.0
            script, bits, values = loot.placed(WAGON_MESH)
            if wagon_solid():
                from .placing import SOLID
                bits |= SOLID
            man.wagon = self.world.add_thing(loot._spawn(loot.BAG_CARRIER, (script, bits, values), at, turn)).number

    def _drive_off(self, man: Man) -> None:
        number, man.wagon = man.wagon, None
        if number is not None and number in self.world.things:
            self.world.remove_thing(number)

    def _put_away(self, man: Man) -> None:
        """His shelves wait in shops.py under his place, as they come out of a file: bought out stays bought out (as lawless.py)."""
        shops, number = self.server.trade.shops, man.number
        who, have = shops._known(number), shops._stock.pop((number, man.shop), None)
        if who is not None and have is not None:
            day, shelves = have
            shops._saved[who] = {"shop": man.shop, "stocks": {man.shop: (day, [
                [group["title"], [[r.key, r.left, dict(r.extras)] for r in rows]] for group, rows in shelves])}}
        shops.kinds.pop(number, None)
        shops.all_night.discard(number)

    def _hide(self, man: Man) -> None:
        if man.number is not None:
            self._put_away(man)
            if man.number in self.world.things:
                self.world.remove_thing(man.number)
            man.number = None
        self._drive_off(man)

    # -- what the player reads --
    def words(self, x: float, y: float) -> list:
        """["Salvador Rojas: Dusty Mercantile", "1.2 km north, 35 min left", ...]"""
        from .outposts import far, way
        out, clock, stops = [], self.clock(), self.stops()
        for man in self.men.values():
            place = stops.get(man.stop)
            if place is None:
                out.append(f"{man.title}: on the road")
                continue
            left = max(5, 5 * math.ceil((man.until - clock) / 300.0))
            out += [f"{man.title}: {place.name}", f"- {far((x, y), place.at)} {way((x, y), place.at)}, about {left} min more"
                    + (", by day" if man.name != "vendor" else "")]
        return out

    # -- saving: the world's --
    def dump(self) -> dict:
        clock = self.clock()
        return {"seed": self.outposts.seed, "men": {m.name: {"stop": m.stop, "before": m.before, "stays": round(max(0.0, m.until - clock), 1),
                                                             "next": round(max(0.0, m.next - clock), 1)} for m in self.men.values()}}

    def load(self, saved) -> None:
        if not isinstance(saved, dict) or saved.get("seed") != self.outposts.seed:
            return
        clock = self.clock()
        for name, row in (saved.get("men") or {}).items():
            man = self.men.get(name)
            if man is not None and man.number is None:
                man.stop, man.before = row.get("stop"), row.get("before")
                man.until, man.next = clock + float(row["stays"]), clock + float(row["next"])


class Told(shop_pages.Page):
    """Where the two are, seen from this shopkeeper."""

    def title(self) -> str:
        return "Travelling traders"

    def lines(self) -> list:
        made = getattr(self.trade.world, "wanderers", None)
        place = self.trade.world.things[self.number].place[:2]
        return [shop_pages.Line(words[:shop_pages.LETTERS]) for words in (made.words(*place) if made is not None else ["Nobody is on the road"])]

    def fixed(self) -> list:
        return [self.back("Back to the shop", None)]


def _at_keeper(window) -> list:
    made = getattr(window.world, "wanderers", None)
    if made is None or all(m.stop is None for m in made.men.values()):       # a row less for the goods while both are on the road
        return []
    return [shop_pages.Line("Travelling traders >", go=lambda: window.turn(Told(window, window.keeper)))]


def join(server) -> Wanderers | None:
    """Called by progression.from_env at every join, after the outposts. A kept world keeps its traders."""
    from . import progress_save
    world, names = server.world, wanted()
    regular.stop(world, PART)
    before = getattr(world, "wanderers", None)
    if not names or getattr(world, "outposts", None) is None or getattr(server, "trade", None) is None:
        if names:
            log.warning("[WANDERERS] nobody is on the road: it needs ALTA_OUTPOSTS=1 and ALTA_TRADE=1")
        world.wanderers = None
        return None
    if before is not None and tuple(before.men) == names and before.outposts.seed == world.outposts.seed:
        made, made.server, made.outposts = before, server, world.outposts
    else:
        from .terrain import land
        ground = land()
        made = world.wanderers = Wanderers(server, names, ground.at if ground is not None else None)
    register = progress_save.world_register(server)
    if made is before:                                   # what lives here is newer than what was written down
        if register is not None:
            register.add(PART, made.dump, lambda saved: None)
    else:
        progress_save.keep(register, PART, made.dump, made.load)
    regular.every(world, PART, 0.5, made.step)
    shop_pages.also(keeper=_at_keeper)
    log.info("[WANDERERS] on the road: %s", ", ".join(m.title for m in made.men.values()))
    return made
