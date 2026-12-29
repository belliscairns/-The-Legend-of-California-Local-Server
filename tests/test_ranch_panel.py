"""The game's own ranch window with its inside, Pack Up with its price (ds/world/ranch_panel.py, ranch_more.py), in the whole server with
a stand-in game: the start file's switches, taps of 0.13 s, clicks as the game sends them. `python tests/test_ranch_panel.py [name]`.
`--visit` is no test: the scripted visit whose bytes test_off_sends_the_same_bytes compares with the base tree's."""
import hashlib
import logging
import math
import os
import random
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VISIT = "--visit" in sys.argv
sys.path.insert(0, os.getcwd() if VISIT else ROOT)
U, F, P, RIGHT, ESCAPE, TAP = 46, 25, 84, 1, 31, 0.13


def visit() -> None:
    """U, the build menu, a ranch post, U again, Escape: every datagram the server sent, as one number."""
    random.seed(7)
    from tests.test_build_menu import Flat
    from tests.test_shop_pages_play import Game
    with Game(ALTA_WEATHER_SEED="7") as g:
        s = g.server
        x, y, z = s.world.things[g.keeper].place
        s.world.player.position = (x - 9000.0, y, z)
        s.trade.placing.land = Flat(z)
        g.play(seconds=0.5)
        for button in (U, U, U, ESCAPE):
            g.play(button, seconds=TAP), g.play(seconds=0.6)
        s.trade.placing.put_up("land_claim_main_base")
        for button in (U, ESCAPE):
            g.play(button, seconds=TAP), g.play(seconds=2.0)
        total = hashlib.sha256()
        for sent in s.transport.sent:
            data = sent[0] if isinstance(sent, tuple) else sent
            total.update(len(data).to_bytes(4, "big") + data)
        print("SHA", len(s.transport.sent), sorted(s.trade.placing.up.values()), total.hexdigest())


if VISIT:
    visit()
    sys.exit(0)

from ds.world import build_place as BP, building as B, producer, ranch_panel as R, script_state, sim  # noqa: E402
from ds.world import rest, shop_window as W, storage, tent as T, upgrades  # noqa: E402
from ds.world.inventory import AssetRef, EntityRef  # noqa: E402
from ds.world.mail_window import PlainText  # noqa: E402
from ds.world.menu_fill import GameText  # noqa: E402
from tests.test_build_menu import Flat  # noqa: E402
from tests.test_shop_pages_play import Game  # noqa: E402
from tests.test_tent import Heard  # noqa: E402

ON = {"ALTA_RANCH_PANEL": "1", "ALTA_RANCH_PANEL_ASK": "1", "ALTA_RANCH_MORE": "pack", "ALTA_MONEY": "cash*100,coins*2500"}
NUMBERS = {279: 7, 703: 9, 1105: 20}


class Hills(Flat):
    """Level land with a step of 400 units beyond a line."""
    def __init__(self, z, edge):
        super().__init__(z)
        self.edge = edge
    at = lambda self, x, y: self.z if x < self.edge else self.z + 400.0  # noqa: E731


class Ranch(Game):
    def __init__(self, **more):
        super().__init__(**{**ON, **more})

    def __enter__(self):
        ds = logging.getLogger("ds")                     # test_persistence.py, which some files import, silences the root: then no warning came to fine()
        self._level = ds.level
        ds.setLevel(logging.WARNING)
        super().__enter__()
        s = self.server
        x, y, z = s.world.things[self.keeper].place
        self.home, self.level = (x - 20000.0, y, z), z
        self.placing = s.trade.placing
        self.b, self.menu = self.placing.building, self.placing.building.menu
        self.placing.land = Flat(z)
        self.go(0, 0)
        self.body()
        return self

    def __exit__(self, *a):
        logging.getLogger("ds").setLevel(self._level)
        super().__exit__(*a)

    def go(self, x, y):
        """Stands so far from where he began."""
        pos = (self.home[0] + x, self.home[1] + y, self.level)
        self.server.world.player.position = pos
        self.play(seconds=0.1)
        self.server.world.player.position = pos

    def key(self, button, after=0.7):
        self.play(button, seconds=TAP)
        self.play(seconds=after)

    def rows_in(self):
        panels, out = self.server.panels, []
        for net, at in NUMBERS.items():
            shape = script_state.state_for(sim.ADIC_RECORDS[net], 2)
            out.append((at, net, panels.live_state(net, dict(shape, branch_value=0, var_values={}), 3, NUMBERS, 60)))
        return out

    def body(self):
        """The body's scripts as they go out now, {script: (instance, state)}."""
        return {net: (at, st) for at, net, st in R.with_parts(self.rows_in(), self.server.body_entity_id or 3)}

    def press(self, event, instance=None, state=2):
        instance = R.ON_BODY[R.UI] if instance is None else instance
        done = self.server.panels.feed_click(self.server.body_entity_id or 3, instance, state, event)
        self.play(seconds=0.5)
        return done

    def put(self, key, x, y, yaw=0.0, z=0.0):
        """One of these at this place, without asking what it costs."""
        from ds.world.placing import Pose
        before, spot = set(self.placing.up), self.placing.__class__._spot_at
        self.placing._spot_at = lambda row, key, pose: pose.at
        try:
            self.placing.put_up(key, paid=True, pose=Pose((self.home[0] + x, self.home[1] + y, self.level + z), yaw))
        finally:
            del self.placing._spot_at
        assert spot
        self.play(seconds=0.3)
        number, = set(self.placing.up) - before
        return number

    def look(self, x, y=0.0):
        menu = self.menu
        menu.pitch, menu.yaw = -math.degrees(math.atan2(BP.EYE, math.hypot(x, y))), math.degrees(math.atan2(y, x))
        menu.shown.moved = -math.inf
        menu._look()
        return menu.shown.spot

    def listed(self):
        """The build menu's list is open."""
        return self.window is not None and self.window.open

    def fine(self):
        bad = [x for x in self.faults.lines if "RANCH" in x or "BUILD" in x or "TENT" in x or "failed" in x]
        assert not bad and not self.server.world_errors, (bad, self.server.world_errors)


def words(value):
    """A sent text as (table, text)."""
    from ds.world.sim import ADIC_RECORDS
    name = lambda n: producer.ANNOUNCED[n] if n in producer.ANNOUNCED else ADIC_RECORDS[n]  # noqa: E731
    return (name(value.table_number), name(value.key_number)) if isinstance(value, GameText) else (None, name(value.number))


def ours():
    return {n: t for n, t in producer.ANNOUNCED.items() if 26700 <= n < 26800}


def test_u_opens_the_games_window_with_nothing_there():
    with Ranch() as g:
        s = g.server
        rest_rows = g.body()
        assert not set(R.ON_BODY) & set(rest_rows) and not ours() and not rest_rows[1105][1]["branch_value"], "at rest nothing"
        g.key(U)
        assert s.panels.open == "ranch" and not g.listed()
        body = g.body()
        at, root = body[1105]
        assert root["branch_value"] == 1 << 15 | 1 << 17 and root["var_values"][10] == AssetRef(1616)
        v = root["var_values"]
        assert words(v[2]) == R.T_FOUND and words(v[7]) == R.T_MOVE and words(v[6]) == R.NO_TENT
        assert v[14] is True and v[17] is True and v[22] is True and not {1, 3, 4, 19, 21} & set(v), sorted(v)
        inside, part = body[R.UI]
        assert (inside, part["parent"], part["branch_value"]) == (21140, at, 0b110000)
        for handle in (v[9], part["var_values"][0]):
            assert (handle.entity, handle.instance, handle.node) == (3, 21140, 2)
        assert (v[8].instance, v[8].node) == (at, 4) and R.DIALOG not in body
        g.key(U)
        g.play(seconds=1.5)
        assert s.panels.open is None and not ours() and R.UI not in g.body() and not g.listed(), "U closes it, not our list"
        g.key(U), g.key(ESCAPE), g.play(seconds=1.5)
        assert s.panels.open is None and not ours()
        s.panels.toggle("ranch")                         # its name on the bar
        assert R.is_open(s) and R.UI in g.body()
        g.go(700, 0), g.play(seconds=1.0)
        assert s.panels.open is None, "who walks away"
        g.key(U)
        assert g.press("BuildModeClicked") and g.listed() and s.panels.open == "shop", "the way into build mode"
        g.key(U)
        assert s.panels.open is None
        g.key(U)
        assert g.press("CustomizeFenceClicked") and s.panels.open == "ranch"
        assert not g.press("NoSuchButton") and not g.press("BuildModeClicked", instance=20)
        g.fine()
    print("U: the window, what is sent, its closing, walking away, build mode: OK")


def test_found_and_demolish():
    with Ranch() as g, Heard() as h:
        s = g.server
        g.key(U)
        assert g.press("FreeRelocateClicked") is False, "no ranch: no such button"
        assert g.press("FoundRanch") and s.panels.open is None and g.menu.shown is not None
        g.look(900)
        g.key(F)
        post = next(n for n, k in g.placing.up.items() if k == B.RANCH)
        g.key(U)
        v = g.body()[1105][1]["var_values"]
        assert v[19] and v[21] and 22 not in v and 3 not in v and words(v[4]) == R.EMPTY and v[12] == 1000.0
        fire = g.put("furniture_bedroll", 900, 500)
        g.play(seconds=1.0)                              # seen while it is open
        v = g.body()[1105][1]["var_values"]
        assert words(v[3]) == R.NOT_EMPTY and 4 not in v
        assert g.press("FreeRelocateClicked") and post in s.world.things, "a click that came too late changes nothing"
        g.placing.take(fire), g.play(seconds=1.0)
        assert g.press("FreeRelocateClicked") and post not in s.world.things and s.panels.purse.amounts[849] == 2500.0
        assert h.shown("Your ranch is demolished") and 22 in g.body()[1105][1]["var_values"]
        g.fine()
    print("found, not empty, demolished: OK")


def test_build_mode_needs_a_ranch_and_him_on_it():
    with Ranch(ALTA_BUILD_NEEDS_RANCH="1") as g:
        s = g.server
        g.key(U)
        v = g.body()[1105][1]["var_values"]
        assert words(v[R.BUILD_ERROR]) == R.NO_RANCH and v[R.BUILD_SHOW], "the button is there, grey"
        assert g.press("BuildModeClicked") and s.panels.open == "ranch" and not g.listed(), "no list of ours opens"
        assert g.press("FoundRanch")
        g.look(900)
        g.key(F)
        g.key(U)
        assert R.BUILD_ERROR not in g.body()[1105][1]["var_values"], "on his ranch"
        was = s.world.player.position
        s.world.player.position = was[0] + 20_000.0, *was[1:]
        assert R._now.state()[R.BUILD_ERROR] == R.NOT_AT_RANCH, "200 m from it"
        s.world.player.position = was
        assert g.press("BuildModeClicked") and g.listed()
        g.fine()
    print("Build Mode: grey without a ranch and away from it, by the game's own rule: OK")


def test_a_low_tier_cannot_found():
    with Ranch(ALTA_CLAIM_RULES="1") as g:
        if g.server.tiers is None or g.server.tiers.unlocked("ranch"):
            g.server.tiers = type("Low", (), {"tier": 1, "unlocked": lambda self, what: False})()
        g.key(U)
        v = g.body()[1105][1]["var_values"]
        assert words(v[5]) == R.LOW_TIER and v[22]
        assert g.press("FoundRanch") and g.menu.shown is None and g.server.panels.open == "ranch"
    print("tier 1: grey, with the game's own reason: OK")


def test_the_tent_moves():
    with Ranch() as g, Heard() as h:
        s, me = g.server, T.now()
        me._set(1)
        g.key(U)
        v = g.body()[1105][1]["var_values"]
        assert words(v[7]) == R.T_UNPACK and 6 not in v
        assert g.press("PackUpClicked") and g.menu.shown is not None
        g.look(600), g.key(F)
        first = me.standing()
        old = tuple(s.world.things[first].place)
        assert first and me.folded == 0
        g.key(U)
        v = g.body()[1105][1]["var_values"]
        assert words(v[7]) == R.T_MOVE and 6 not in v
        assert g.press("PackUpClicked") and me.standing() == first, "it stands until F"
        g.key(RIGHT)
        assert me.standing() == first and me.folded == 0, "a right click: as it was"
        g.key(U), g.press("PackUpClicked")
        g.placing.land = type("Wet", (Flat,), {"at": lambda self, x, y: -1e6 if x > g.home[0] + 500 else self.z})(g.level)
        g.menu.shown.spot.at = (g.home[0] + 700.0, g.home[1], g.level)
        g.menu.shown.moved = math.inf
        try:
            g.menu.shown.put()
            raise AssertionError("in the sea")
        except ValueError:
            assert me.standing() == first and me.folded == 0
        g.placing.land = Flat(g.level)
        g.look(-900), g.key(F)
        assert me.standing() and me.folded == 0 and s.world.things[me.standing()].place[0] < old[0] - 1000, h.red
        g.fine()
    print("the tent: unpack, move, a right click, a refusal: OK")


CAMP = {"ALTA_STATIONS": "1", "ALTA_UPGRADES": "1", "ALTA_STORAGE": "1", "ALTA_REST": "1", "ALTA_BUILD_SOLID": "1", "ALTA_TENT_SOLID": "1",
        "ALTA_TIMBER": "1", "ALTA_TREES": "steady", "ALTA_LOG_CARRY": "holder,sled"}       # the start file's, and swarm 17's line for the tent
BENCH, BED, BOX, FURNACE, SLED, HOLDER, KILN = ("workbench_cabin", "furniture_bedroll", "storage_crate", "processing_station_primitive_furnace",
                                                "log_sled", "log_holder", "processing_station_kiln")


def turn(thing) -> float:
    return (thing.entity.rotation or (0.0, 0.0, 0.0))[1]


def claim_of(g, number):
    return next(c for c in g.b.claims() if c.number == number)


def camp(g, me):
    """The tent 6 m in front of him, and what the owner had on his camp on 28 December (note 74), a kiln with an upgrade, a sled and a
    log holder with a log.
    -> the tent's number, {key: number}."""
    from ds.world import stations, timber
    s = g.server
    me._set(1)
    g.key(U), g.press("PackUpClicked"), g.look(600), g.key(F)
    tent = me.standing()
    assert tent and me.folded == 0
    up = {key: g.put(key, x, y, yaw) for key, x, y, yaw in ((BENCH, 900, 250, 30.0), (BED, 350, -300, 90.0), (BOX, 700, -350, 200.0),
                                                            (FURNACE, 300, 350, 0.0), (SLED, 1000, -200, 45.0), (HOLDER, 250, 0, 10.0),
                                                            (KILN, 1100, 500, 120.0))}
    storage.of(s.trade).box(up[BOX]).slots = {0: ["stone", 7.0]}
    rest.now().claimed.add(rest.now()._spot(up[BED]))
    if upgrades.of(s.trade) is not None:                 # ALTA_UPGRADES
        upgrades.of(s.trade).levels[up[KILN]] = 1
    fire = stations._kept["stations"].fire(up[FURNACE])
    assert fire is not None and fire.put("timber_base", 3.0) == 3.0
    piece = timber.Piece(tuple(s.world.things[up[HOLDER]].place), 0.0, ["log", 60.0, [["LootTable_ResourceNode_Wood_LogChunk", 1, {}]]], None, up[HOLDER])
    s.timber.logs.append(piece)
    s.timber.render(piece)
    g.play(seconds=0.3)
    return tent, up


def test_move_tent_takes_the_camp_along(make=None):
    """The owner's note 74: Move Tent moved the tent, and workbench, bedroll, box and furnace stayed 300 m behind. READ: the game puts
    everything that stands on the claim at the same place and turn beside the new tent; the sleds are no part of a claim and stay.
    `make`: another game than this file's (tests/test_tent_and_ranch_owner.py: every switch the owner plays with)."""
    from ds.world import stations
    with (make or (lambda: Ranch(**CAMP)))() as g, Heard() as h:
        s, me = g.server, T.now()
        first, up = camp(g, me)
        things, old = s.world.things, claim_of(g, first)
        was = {key: (old.local(*things[n].place[:2]), things[n].place[2], turn(things[n])) for key, n in up.items()}
        sled_at, log_at = tuple(things[up[SLED]].place), tuple(things[s.timber.load_of(up[HOLDER])[0].number].place)
        # he stands where the bench would come up: refused, and everything is as it was
        g.key(U), g.press("PackUpClicked")
        g.menu.shown.turn(3)
        spot = g.look(-900)
        new = B.Claim("tent", spot.at, spot.yaw % 360.0)
        (u, v), _z, _yaw = was[BENCH]
        dx, dy = BP.turned(u, v, new.yaw)
        g.server.world.player.position = (new.place[0] + dx, new.place[1] + dy, g.level)
        g.menu.shown.moved = math.inf
        try:
            g.menu.shown.put()
            raise AssertionError("a bench came up where he stands")
        except ValueError as ex:
            assert str(ex) == T.IN_CAMPS_WAY and me.standing() == first and all(n in things for n in up.values()), ex
        # he steps back. The tent may be turned where it stands: neither it nor its camp is in its own way
        g.go(0, 0)
        from ds.world.placing import Pose
        assert g.menu.shown.ask(Pose((old.place[0] + 60.0, old.place[1], g.level), 45.0)) == "", "what the ghost would say there: nothing"
        # the tent moves 15 m and turns, and the camp with it
        g.look(-900), g.key(F)
        tent = me.standing()
        new = claim_of(g, tent)
        assert tent and tent != first and me.folded == 0 and math.dist(new.place[:2], old.place[:2]) > 1400 and abs((new.yaw - old.yaw) % 360.0) > 1, h.red
        now = {k: n for n, k in g.placing.up.items()}
        for key in (BENCH, BED, BOX, FURNACE, HOLDER, KILN):
            (u, v), z, yaw = was[key]
            thing = things[now[key]]
            assert up[key] not in things or key == HOLDER, f"{key}: the old one is gone"
            assert math.dist(new.local(*thing.place[:2]), (u, v)) < 0.3 and abs(thing.place[2] - z) < 0.2, (key, new.local(*thing.place[:2]), (u, v))
            assert abs((turn(thing) - yaw - (new.yaw - old.yaw) + 180.0) % 360.0 - 180.0) < 0.2, (key, thing.entity.rotation, yaw)
        assert sorted(g.placing.up.values()) == sorted([T.TENT, *up]), sorted(g.placing.up.values())
        assert storage.of(s.trade).box(now[BOX]).slots == {0: ["stone", 7.0]}, storage.of(s.trade).box(now[BOX]).slots
        assert rest.now().mine(now[BED]) and len(rest.now().claimed) == 1, rest.now().claimed
        ups = upgrades.of(s.trade)
        assert ups is None or ups.level(now[KILN]) == 1 and not ups.spare, (ups.levels, ups.spare)
        fire = stations._kept["stations"].fire(now[FURNACE])
        assert fire is not None and fire.count() == 3.0, fire and fire.slots
        # the holder kept its log, and the log lies in it at the new place; the sled is no part of the camp (READ) and stays
        log, = s.timber.load_of(now[HOLDER])
        assert now[HOLDER] == up[HOLDER] and math.dist(things[log.number].place[:2], things[now[HOLDER]].place[:2]) < 150
        assert math.dist(things[log.number].place[:2], log_at[:2]) > 300
        assert now[SLED] == up[SLED] and tuple(things[up[SLED]].place) == sled_at
        assert [t for t, _ in h.red][-1] == T.MOVED and h.shown(T.MOVED), h.red
        assert not g.bag(), g.bag()
        g.fine()
    print("Move Tent: the camp comes along with what is in it, turned with the tent; the sled stays; nothing comes up where he stands: OK")


def test_move_tent_leaves_what_cannot_be_taken_down(make=None):
    """What its own rule keeps (here: may_take refuses the box) stays where it is, with what is in it, and the HUD says so."""
    from ds.world.trade import Refused
    with (make or (lambda: Ranch(**CAMP)))() as g, Heard() as h:
        s, me = g.server, T.now()
        first, up = camp(g, me)
        box_at, may = tuple(s.world.things[up[BOX]].place), g.b.may_take

        def keeps(number, key):
            if key == BOX:
                raise Refused("somebody looks into it")
            return may(number, key)
        g.b.may_take = keeps
        try:
            g.key(U), g.press("PackUpClicked"), g.look(-900), g.key(F)
        finally:
            del g.b.may_take
        now = {k: n for n, k in g.placing.up.items()}
        assert me.standing() != first and now[BOX] == up[BOX] and tuple(s.world.things[up[BOX]].place) == box_at
        assert storage.of(s.trade).box(up[BOX]).slots == {0: ["stone", 7.0]} and now[BENCH] != up[BENCH]
        assert [t for t, _ in h.red][-1] == T.PART_STAYED, h.red
        g.fine()
    print("Move Tent: what cannot be taken down stays as it was, and the player is told: OK")


def test_move_tent_loses_nothing_that_can_stand_nowhere(make=None):
    """FOUND by the review of swarm 18: a thing that finds no room at the new place nor at the old one came into the backpack, but what was
    in it was gone, and the HUD said it stayed where it was. Here the room is taken away by hand (a natural way to it is not known)."""
    from ds.world import station_work, stations
    with (make or (lambda: Ranch(**CAMP)))() as g, Heard() as h:
        s, me = g.server, T.now()
        first, up = camp(g, me)
        stand, nowhere = T.Tent._stand, (BOX, FURNACE, KILN)
        work = station_work.of(s.trade)                  # None without ALTA_STATION_WORK
        if work is not None and work.word(up[KILN]) in station_work.AUTO:
            work.machine(up[KILN]).out.slots[0] = ["charcoal", 4.0]

        def full(self, key, at, yaw):
            if key in nowhere:
                raise ValueError("there is no room for another thing")
            return stand(self, key, at, yaw)
        T.Tent._stand = full
        try:
            g.key(U), g.press("PackUpClicked"), g.look(-900), g.key(F)
        finally:
            T.Tent._stand = stand
        said = [line for line in g.faults.lines if "[TENT]" in line]
        assert len(said) == 6 and not any("could not be kept" in line for line in said), said
        g.faults.lines[:] = [line for line in g.faults.lines if line not in said]
        g.play(seconds=1.0)
        assert me.standing() != first and not set(nowhere) & set(g.placing.up.values()) and BENCH in g.placing.up.values()
        assert [t for t, _ in h.red][-1] == T.PART_CARRIED, h.red
        bag = g.bag()
        assert bag.get("timber_base", 0) >= 3 and all(bag.get(k) or s.trade.placing.gives_back(k) != {k: 1} for k in nowhere), bag
        # the next box and the next kiln have what was in these, as when such a thing is gone from the world (OURS, storage.box)
        assert storage.of(s.trade).dump()["boxes"], "and until then it is saved"
        box, kiln = g.put(BOX, 700, -350), g.put(KILN, 1100, 500)
        assert storage.of(s.trade).box(box).slots == {0: ["stone", 7.0]}, storage.of(s.trade).box(box).slots
        ups = upgrades.of(s.trade)
        assert ups is None or ups.level(kiln) == 1, (ups.levels, ups.spare)
        if work is not None and work.word(kiln) in station_work.AUTO:
            assert work.machine(kiln).out.slots == {0: ["charcoal", 4.0]}
        furnace = g.put(FURNACE, 300, 350)
        assert stations._kept["stations"].fire(furnace).empty(), "its fuel is in the backpack, not twice"
        g.fine()
    print("Move Tent: what can stand nowhere is the player's again, with all that was in it: OK")


def test_pack_up_takes_everything_for_its_price():
    with Ranch(ALTA_STATIONS="1", ALTA_UPGRADES="1", ALTA_STORAGE="1", ALTA_REST="1") as g, Heard() as h:
        s, purse = g.server, g.server.panels.purse
        g.key(U), g.press("FoundRanch"), g.look(1000), g.key(F)
        post = next(n for n, k in g.placing.up.items() if k == B.RANCH)
        px, py, pz = s.world.things[post].place
        ox, oy = px - g.home[0], py - g.home[1]
        house = g.put("building_cabin_1room" if "building_cabin_1room" in g.b._buildable() else sorted(g.b._buildable())[0], ox + 1200, oy)
        box = g.put(next(k for k in storage.BOXES if g.menu.can_show(k)), ox - 800, oy + 300)
        bed = g.put("furniture_bedroll", ox - 800, oy - 600)
        better = g.put(next(k for k in sorted(upgrades.data()) if g.menu.can_show(k)), ox - 1500, oy + 1200)
        keys = sorted(g.placing.up[n] for n in (house, box, bed, better))
        storage.of(s.trade).box(box).slots = {0: ["stone", 7.0]}
        rest.now().claimed.add(rest.now()._spot(bed))
        upgrades.of(s.trade).levels[better] = 1
        # the question
        g.key(U)
        assert words(g.body()[1105][1]["var_values"][3]) == R.HOUSES and g.body()[1105][1]["var_values"][12] == 1000.0
        assert g.press("PickupRanch")
        body = g.body()
        at, dialog = body[R.DIALOG]
        assert (at, dialog["parent"], dialog["branch_value"]) == (21141, 21140, 0b11) and body[R.UI][1]["branch_value"] == 0b110011
        v = dialog["var_values"]
        assert words(v[0]) == (None, R.QUESTION.format("1000")) and words(v[1]) == R.CONFIRM and words(v[2]) == R.CANCEL
        assert v[11] == EntityRef(3) and (v[9].instance, v[9].node) == (21142, 1) and v[10] == 26.0
        at, each = body[R.EACH]
        assert (at, each["parent"], each["branch_value"], each["var_values"]) == (21142, 21141, 1 << 2, {})
        rows = [(at, net, st_) for net, (at, st_) in body.items() if net in (1105, *R.ON_BODY)]
        bits = producer.encode_ds_payload(rows, 2).num_bits
        assert bits + sum(8 * len(t) + 40 for t in ours().values()) < R.ROOM
        assert g.press("BuildModeClicked") and s.panels.open == "ranch", "the dialog has the mouse"
        assert g.press("CancelPressed", 21142, 1) and R.DIALOG not in g.body() and s.panels.open == "ranch"
        assert purse.amounts[849] == 2500.0
        g.press("PickupRanch")
        assert g.press("OKPressed", 21142, 1)
        g.play(seconds=1.0)
        me = R._now.mover
        assert purse.amounts[849] == 1500.0 and R._now.post() is None and sorted(r["key"] for r in me.packed) == keys, (h.red, me.packed)
        assert not upgrades.of(s.trade).spare, "the upgrade is in the pack, not kept for another one"
        # another ranch, and all of it stands there again
        g.go(20000, 0), g.key(U), g.press("FoundRanch"), g.look(1000), g.key(F)
        new = R._now.post()
        assert new is not None and math.dist(s.world.things[new].place[:2], (px, py)) > 15000
        g.key(U), g.press("PickupRanch"), g.play(seconds=0.2)
        assert R.DIALOG not in g.body() and purse.amounts[849] == 1500.0, "nothing is packed twice"
        me.unpack(new)
        up = {k: n for n, k in g.placing.up.items()}
        house, box, bed, better = (up[k] for k in (next(k for k in keys if k in B.data()["buildings"]), next(k for k in keys if k in storage.BOXES),
                                                   "furniture_bedroll", next(k for k in keys if k in upgrades.data())))
        assert not me.packed and storage.of(s.trade).box(box).slots == {0: ["stone", 7.0]}, (me.packed, storage.of(s.trade).box(box).slots)
        assert rest.now().mine(bed), (rest.now().claimed, rest.now()._spot(bed))
        assert upgrades.of(s.trade).level(better) == 1
        g.key(U)
        if s.panels.open != "ranch":
            g.key(U)
        assert g.body()[1105][1]["var_values"][12] == 2000.0, "the second one costs twice as much: 1500 is too little"
        assert g.press("PickupRanch") and R.DIALOG not in g.body() and h.red[-1][0].startswith("Not enough gold"), h.red
        g.fine()
    print("Pack Up: the question, Cancel, everything packed and put up again with what is in it, twice the price: OK")


def test_without_the_question_and_without_the_move():
    with Ranch(ALTA_RANCH_PANEL_ASK="0") as g, Heard() as h:
        g.key(U), g.press("FoundRanch"), g.look(1000), g.key(F)
        g.put("furniture_bedroll", 900, 600)
        g.key(U), g.press("PickupRanch"), g.play(seconds=1.0)
        assert g.server.panels.open is None and g.menu.shown is None and "Pack up for 1000 gold? Press U, Pack Up again" in [t for t, _ in h.red]
        g.key(U), g.press("PickupRanch")
        g.play(seconds=1.0)
        assert g.server.panels.purse.amounts[849] == 1500.0 and R._now.post() is None and [r["key"] for r in R._now.mover.packed] == ["furniture_bedroll"]
        g.fine()
    with Ranch(ALTA_RANCH_MORE="0") as g:
        g.key(U), g.press("FoundRanch"), g.look(1000), g.key(F)
        g.key(U)
        v = g.body()[1105][1]["var_values"]
        assert words(v[4]) == R.NOT_HERE and 12 not in v and g.press("PickupRanch") and g.menu.shown is None
        g.fine()
    print("without the dialog a second click; without the move a grey button: OK")


def test_no_room_and_a_rejoin():
    with Ranch() as g:
        s = g.server
        room, s.world.room_bits = s.world.room_bits, s.world.used_bits(wild=False) + 1000
        g.key(U)
        assert s.panels.open is None and not g.listed() and not ours(), "no room: no window, and no list without a row (it opened one, run 232043)"
        s.world.room_bits = room
        g.key(U)
        assert s.panels.open == "ranch" and ours()
        R.joined(s)                                      # a new join while it was open
        assert not ours() and R._now._said is None and not set(R.ON_BODY) & set(g.body())
        R._now.mover.moves = 3
        assert R._now.mover.price() == 8000.0
        s.panels._show(None)
        g.key(U)
        assert R.UI in g.body()
        R._now.live = False                              # a fault while it was written
        g.key(U), g.key(U)
        assert R.UI not in g.body()
    with Game(ALTA_RANCH_PANEL="1", ALTA_BUILD_MENU="0"):
        assert R._now is None, "it needs the build menu"
    print("no room, a rejoin with the window open, the saved count, a fault: OK")


def test_off_sends_the_same_bytes():
    base = os.path.join(os.path.dirname(os.path.dirname(ROOT)), "base")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
    env.update(PYTHONDONTWRITEBYTECODE="1", ALTA_WORLD_PACKETS="24", PYTHONHASHSEED="0")
    said = []
    for tree in (ROOT, base):
        if not os.path.isdir(os.path.join(tree, "ds")):
            print("   no base tree here: compared with itself only")
            return
        done = subprocess.run([sys.executable, os.path.abspath(__file__), "--visit"], cwd=tree, env=dict(env, PYTHONPATH=tree),
                              capture_output=True, text=True, timeout=150)
        said.append(next((x for x in done.stdout.splitlines() if x.startswith("SHA")), done.stderr[-1500:]))
    assert said[0].startswith("SHA") and said[0] == said[1], said
    print("off: the same bytes as base:", said[0][:40], "OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or any(a in name for a in sys.argv[1:])):
            test()
