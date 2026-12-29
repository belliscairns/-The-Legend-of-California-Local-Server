"""Everything saves (project-status/swarm-findings/world-split-2026-12-23/PLAN.md, steps 5a to 5g).

Every stateful part lies in the right register of the saved game: what is the WORLD's under "world.parts" (and the camp
and the chests under "local_world"), what is the CHARACTER's under "players" and "progression.parts". The world is still
built anew at every join (stage 1). Offline: no port, no game. Every file is in a throwaway folder. Standalone, from
alta-local-server:
    PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python tests/test_world_save.py [part of a name]

  W4  the world's parts: storage boxes, station fuel, carcasses, shop stock, placed creatures     steps 5a to 5d
  W5  the character's parts that were not saved; worn things and wear in another slot order       steps 5e, 5f
  W6  all switches on: every part dumps, and json takes it                                        step 5g
  W7  leave and rejoin: everything is as it was                                                   step 5g
  W8  the same over a new server object (a restart)                                               step 5g

A dump never holds an entity number or a time of the world's clock: `no_numbers` looks at every one of them.
"""
import json
import logging
import math
import os
import shutil
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_world_start import FOLDER, START, Clock, One, P  # noqa: E402 - clears every ALTA_ setting

logging.getLogger().setLevel(logging.CRITICAL)

CAMP = dict(ALTA_SAVE_WORLD="1", ALTA_TRADE="1", ALTA_STORAGE="1", ALTA_STATIONS="1", ALTA_COLLECT="1")
HAT = "legacy_collectible_cazuela"


class Faults(logging.Handler):
    """What the server logs as a warning or worse while a test runs."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def say(v, text, seconds=0.5):
    said = v.s._command(text)
    v.play(None, seconds)
    return said


def given(v, *what):
    for one in what:
        said = say(v, "/give " + one, 1.0)
        assert said.startswith("Given"), (one, said)


def turn(v, yaw):
    """Look another way, so that the next thing is put up beside the one before."""
    v.s.commands.look(0.0, yaw)
    v.s.trade.yaw = yaw


def bag(v):
    out = {}
    for _, key, n in v.world.bag.slots.values():
        out[key] = out.get(key, 0) + n
    return out


def up(v, key):
    """The number of the one thing of this kind that the player has put up."""
    (number,) = [n for n, k in v.s.trade.placing.up.items() if k == key and n in v.world.things]
    return number


def rewrite(v, change):
    """The file as another server would have left it."""
    number, data = P.read(v.path)
    change(data)
    P.write(number + 1, json.dumps(data).encode(), v.path)


def no_numbers(v, value, where=""):
    """No number of a thing of this join is in what was dumped. Numbers of things are 100 and up; places are far larger or
    not whole, slots and counts are small: so a whole number that IS a thing's number, as a value or a key, is one."""
    things = set(v.world.things) | {e for e, _k, _n in (v.world.bag.slots.values() if v.world.bag else ())}
    things = {n for n in things if n >= 61}

    def look(x, path):
        if isinstance(x, dict):
            for k, val in x.items():
                assert not (str(k).lstrip("-").isdigit() and int(k) in things and int(k) >= 100), (where, path, k)
                look(val, path + [k])
        elif isinstance(x, (list, tuple)):
            for n, val in enumerate(x):
                look(val, path + [n])
    look(value, [])


# --- W4, step 5a: storage boxes and station fuel are the world's, the finds the character's -------------------------------
def _camp(v):
    """A storage box with 7 stones, a campfire with 4 pieces of wood as fuel, one collectible found."""
    say(v, "/clearinventory")
    given(v, "storage_box_common_t1", "processing_station_campfire", "stone 20", "timber_base 10")
    assert say(v, "/place storage box", 1.0).startswith("Makeshift Storage Box is up")
    assert say(v, "/camp put stone 7").startswith("Put 7 Stone")
    turn(v, 90.0)
    assert say(v, "/place campfire", 1.0).startswith("Campfire is up")
    said = say(v, "/camp fuel timber_base 4")
    assert "4" in said and "Wood" in said, said
    v.s.trade.storage.found.append(HAT)


def _camp_is_back(w, why):
    storage, stations = w.s.trade.storage, w.s.trade.stations
    box = storage.box(up(w, "storage_box_common_t1"))
    assert box is not None and box.items() == {"stone": 7.0}, (why, box and box.items())
    fire = stations.fire(up(w, "processing_station_campfire"))
    assert fire is not None and fire.count() + (1 if fire.active else 0) == 4, (why, fire.slots, fire.active)
    assert storage.found == [HAT], (why, storage.found)
    assert not storage.kept and not stations.kept, (why, "each went to the one box and the one fire that stand")
    assert bag(w).get("stone") == 13 and bag(w).get("timber_base") == 6, (why, bag(w))


def test_w4_a_box_and_a_fire_come_back_once():
    with Clock() as clock:
        v = One("camp", clock, **CAMP).join()
        assert v.s.keeper.progress is not None, "a register of the character is made though no progression is on"
        assert {"storage", "stations"} <= set(v.s.keeper.world_parts._parts)
        _camp(v)
        v.leave()
        data = v.file
        world, mine = data["world"]["parts"], data["progression"]["parts"]
        (where, held), = world["storage"]["boxes"].items()
        assert where.startswith("storage_box_common_t1@") and held == {"0": ["stone", 7.0]} and set(world["storage"]) == {"boxes"}
        (fire_at, fire), = world["stations"]["fires"].items()
        assert fire_at.startswith("processing_station_campfire@") and set(fire) == {"slots", "active", "burnt"}
        assert mine["collectibles"] == {"found": [HAT]} and "storage" not in mine and "stations" not in mine
        no_numbers(v, world, "world")
        for again in (False, True):                                            # the same server; one that was started again
            w = One("camp", clock, **CAMP) if again else v
            w.join()
            _camp_is_back(w, again)
            w.leave()
            assert len(w.file["world"]["parts"]["storage"]["boxes"]) == 1 and len(w.file["local_world"]["camp"]) == 2


def test_w4_an_old_file_with_the_boxes_in_the_progression():
    with Clock() as clock:
        v = One("camp-old", clock, **CAMP).join()
        _camp(v)
        v.leave()

        def as_before(data):                                                   # as the server of 22 December wrote it
            world, mine = data["world"]["parts"], data["progression"]["parts"]
            mine["storage"] = {"boxes": world.pop("storage")["boxes"], "found": mine.pop("collectibles")["found"]}
            mine["stations"] = world.pop("stations")
            data["world"] = {}
        rewrite(v, as_before)
        w = One("camp-old", clock, **CAMP).join()
        _camp_is_back(w, "old file")
        w.leave()
        world, mine = w.file["world"]["parts"], w.file["progression"]["parts"]
        assert len(world["storage"]["boxes"]) == 1 and len(world["stations"]["fires"]) == 1
        assert "storage" not in mine and "stations" not in mine and mine["collectibles"] == {"found": [HAT]}, "not twice"
        assert os.path.exists(w.path + P.BEFORE_SPLIT), "and the file as it was lies beside it"
        # a box part the world cannot read: it stays where it is, in both places, and the join works
        rewrite(w, lambda data: (data["world"]["parts"].__setitem__("storage", "broken"),
                                 data["progression"]["parts"].__setitem__("storage", {"boxes": {}, "found": []})))
        x = One("camp-old", clock, **CAMP).join()
        assert x.s.trade.storage is not None and x.s.keeper.world_parts.failed_loads == {"storage"}
        x.leave()
        assert x.file["world"]["parts"]["storage"] == "broken" and "storage" in x.file["progression"]["parts"]
        assert not x.s.keeper.stopped


def test_w4_without_a_saved_game_the_boxes_are_kept_as_before():
    from tests.test_trade_play import Started
    with Started(ALTA_STORAGE="1", ALTA_STATIONS="1") as g:
        assert g.server.keeper is None and g.server.trade.storage is not None and g.server.trade.stations is not None


# --- W4, steps 5b to 5d: carcasses, shop shelves, what ALTA_SPAWNS placed ------------------------------------------------
LIVING = dict(ALTA_SAVE_WORLD="1", ALTA_TRADE="1", ALTA_HARVESTING="1", ALTA_COMBAT_ANIMALS="1",
              ALTA_SPAWNS="vendor_outpost+@650,450,0|doe+@500,-1500,0|bandit_bow+@1700,300,0,180|bandit_bow+@1700,300,0,180")
BOW, TWIN = "bandit_bow+@1700,300,0,180", "bandit_bow+@1700,300,0,180#2"


def numbers_of(v, key):
    return sorted(n for n, t in v.world.things.items() if t.key == key)


def test_w4_a_carcass_is_the_worlds_and_comes_back():
    with Clock() as clock:
        v = One("carcass", clock, **LIVING).join()
        assert "harvest" in v.s.keeper.world_parts._parts and "harvest" not in v.s.gameplay.keeper._parts
        doe, = numbers_of(v, "doe")
        assert v.s.combat.strike(doe, 1e4) and len(v.s.harvest.carcasses) == 1
        (name, body), = v.s.harvest.carcasses.items()
        v.play(None, 2.0)
        left = body.ends - v.world.clock
        v.leave()
        world, mine = v.file["world"]["parts"], v.file["progression"]["parts"]
        row, = world["harvest"]["carcasses"]
        assert row["identity"] == name and abs(row["left"] - left) < 0.05 and "harvest" not in mine, (row, left)
        no_numbers(v, world["harvest"], "harvest")
        for again in (False, True):
            w = One("carcass", clock, **LIVING) if again else v
            w.join(START, 0.5)
            back, = w.s.harvest.carcasses.values()
            assert back.identity == name and back.table == body.table and tuple(back.place) == tuple(body.place)
            assert abs((back.ends - w.world.clock) + w.world.clock - left) < 0.05, (again, "seconds left go on from where they were")
            w.play(None, 1.0)
            left = back.ends - w.world.clock
            w.leave()
        # an old file has it in the character's register: it is read from there once
        rewrite(w, lambda data: (data["progression"]["parts"].__setitem__("harvest", data["world"]["parts"].pop("harvest")),
                                 data.__setitem__("world", {})))
        x = One("carcass", clock, **LIVING).join(START, 0.5)
        assert [c.identity for c in x.s.harvest.carcasses.values()] == [name]
        x.leave()
        assert "harvest" in x.file["world"]["parts"] and "harvest" not in x.file["progression"]["parts"], "not twice"


def _at_the_shop(v):
    """The player stands in front of the shopkeeper. -> the shopkeeper's number"""
    keeper, = numbers_of(v, "outpost_vendor")
    x, y, z = v.world.things[keeper].place
    v.play((x - 150.0, y, z), 1.0)
    turn(v, 0.0)
    assert v.s.trade.shops.near() == keeper
    return keeper


def _buy_out(v, keeper):
    """One limited row of the shelf is bought until none is left (what the shop has today is drawn, so: whichever). -> it"""
    from ds.world.purse import CURRENCY
    v.s.panels.purse.amounts[CURRENCY["cash"]] = 5000.0
    rows = lambda: [r for g in v.s.trade.shops.groups(keeper) for r in g["rows"]]  # noqa: E731
    one = min((r for r in rows() if r["left"] and r["money"] == "cash"), key=lambda r: (r["left"], r["price"]))
    for _ in range(int(one["left"])):
        said = say(v, f"/buy {one['number']}")
        assert said.startswith("Bought"), said
    assert next(r for r in rows() if r["number"] == one["number"])["left"] == 0
    title = next(g["title"] for g in v.s.trade.shops.groups(keeper) for r in g["rows"] if r["number"] == one["number"])
    return {**one, "at": (title, one["key"])}


def _limited(v, keeper):
    return {(g["title"], r["key"]): r["left"] for g in v.s.trade.shops.groups(keeper) for r in g["rows"] if r["left"] is not None}


def test_w4_a_bought_out_row_stays_bought_out_the_same_day():
    from ds.world import shops as shops_
    with Clock() as clock:
        v = One("shop", clock, **LIVING).join()
        keeper = _at_the_shop(v)
        shops = v.s.trade.shops
        one = _buy_out(v, keeper)
        assert say(v, "/sell stone 2").startswith("Sold 2")
        was, money, sold = _limited(v, keeper), dict(v.s.panels.purse.amounts), list(shops.sold)
        assert was[one["at"]] == 0 and sold == [("stone", 2.0, sold[0][2])]
        everything = [(r["key"], r["left"]) for g in shops.groups(keeper) for r in g["rows"]]
        v.leave()
        world, mine = v.file["world"]["parts"], v.file["progression"]["parts"]
        (who, row), = world["shops"]["keepers"].items()
        assert who.startswith("outpost_vendor@") and row["stocks"]["general_store"]["days_ago"] == 0
        assert 0 < world["shops"]["day_seconds"] < 60 and mine["buyback"] == {"sold": [["stone", 2.0, sold[0][2]]]}
        no_numbers(v, world["shops"], "shops")
        for again in (False, True):
            w = One("shop", clock, **LIVING) if again else v
            w.join()
            keeper = _at_the_shop(w)
            assert _limited(w, keeper) == was, (again, "bought out stays bought out; nothing was rolled anew")
            assert [(r["key"], r["left"]) for g in w.s.trade.shops.groups(keeper) for r in g["rows"]] == everything
            assert list(w.s.trade.shops.sold) == sold and dict(w.s.panels.purse.amounts) == money, again
            w.leave()
        # the next day the limited rows are new, as in a game that went on; the day goes on over the restart
        seconds = w.file["world"]["parts"]["shops"]["day_seconds"]
        rewrite(w, lambda data: data["world"]["parts"]["shops"].__setitem__("day_seconds", shops_.DAY - 3.0))
        x = One("shop", clock, **LIVING).join(START, 0.5)
        keeper, = numbers_of(x, "outpost_vendor")
        assert seconds < 60 and x.s.trade.shops.today() == 0 and _limited(x, keeper) == was
        x.play(None, 4.0)
        assert x.s.trade.shops.today() == 1
        assert _limited(x, keeper).get(one["at"]) != 0, "a new day: the row is full again, or another one"
        x.leave()
        assert x.file["world"]["parts"]["shops"]["keepers"][who]["stocks"]["general_store"]["days_ago"] == 0
        # shelves that cannot be read are left in the file, and the shop is stocked anew
        rewrite(x, lambda data: data["world"]["parts"].__setitem__("shops", ["no", "shops"]))
        y = One("shop", clock, **LIVING).join(START, 0.5)
        assert y.s.keeper.world_parts.failed_loads == {"shops"} and y.s.trade.shops.rows(numbers_of(y, "outpost_vendor")[0])
        y.leave()
        assert y.file["world"]["parts"]["shops"] == ["no", "shops"] and not y.s.keeper.stopped


def test_w4_a_placed_bandit_stays_dead_and_one_that_was_hurt_stays_hurt():
    from ds.world import sim
    with Clock() as clock:
        v = One("placed", clock, **LIVING).join()
        world = v.world
        assert world.placed_on and set(world.placed) == {"vendor_outpost+@650,450,0", "doe+@500,-1500,0", BOW, TWIN}
        first, second = world.placed[BOW], world.placed[TWIN]
        assert v.s.combat.strike(first, 30.0) and v.s.combat.strike(second, 1e4)
        hurt = world.things[first].health
        assert 0 < hurt < v.s.combat.full_health(world.things[first]) and world.fallen == {TWIN: world.clock}
        v.play(None, 2.0)
        v.leave()
        placed = v.file["world"]["parts"]["placed"]
        assert placed == {BOW: {"health": hurt}, TWIN: {"dead_for": placed[TWIN]["dead_for"]}} and 1.9 < placed[TWIN]["dead_for"] < 2.6
        no_numbers(v, placed, "placed")
        dead_for = placed[TWIN]["dead_for"]
        for again in (False, True):
            w = One("placed", clock, **LIVING) if again else v
            w.join(START, 1.0)
            assert len(numbers_of(w, "bow")) == 1 and TWIN not in w.world.placed, (again, "the dead one does not stand")
            assert w.world.things[w.world.placed[BOW]].health == hurt, (again, "the hurt one is as hurt as he was")
            assert abs((w.world.clock - w.world.fallen[TWIN]) - (dead_for + w.world.clock)) < 0.05
            w.leave()
            dead_for = w.file["world"]["parts"]["placed"][TWIN]["dead_for"]
        assert dead_for > 3.9, "the time he is dead goes on over a join and a restart"
        # RESPAWN seconds of the world after he died he stands again, unhurt; and the file forgets him
        was, sim.RESPAWN = sim.RESPAWN, dead_for + 3.0
        try:
            x = One("placed", clock, **LIVING).join(START, 1.0)
            assert len(numbers_of(x, "bow")) == 1
            x.play(None, 3.0)
            assert len(numbers_of(x, "bow")) == 2 and TWIN in x.world.placed and not x.world.fallen
            assert x.world.things[x.world.placed[TWIN]].health is None
            x.leave()
            assert x.file["world"]["parts"]["placed"] == {BOW: {"health": hurt}}
            # one that dies in this game: gone, and back in the same game when the time is over
            sim.RESPAWN = 4.0
            y = One("placed", clock, **LIVING).join(START, 1.0)
            assert y.s.combat.strike(y.world.placed[TWIN], 1e4)
            body = y.world.placed[TWIN]
            y.world.remove_thing(body)                                         # the body is taken away (combat does it later)
            y.play(None, 5.0)
            assert not y.world.fallen and y.world.placed[TWIN] != body and y.world.placed[TWIN] in y.world.things
            y.leave()
        finally:
            sim.RESPAWN = was
        assert sim.RESPAWN == 600.0, "the owner's number"


def test_w4_without_a_saved_game_nothing_placed_is_kept():
    from tests.test_trade_play import Started
    with Started() as g:
        world = g.server.world
        assert g.server.keeper is None and not world.placed_on and not world.placed and not world._placed_spawns
        bandit = next(n for n, t in world.things.items() if t.key == "bow")
        assert g.server.combat.strike(bandit, 1e4) and not world.fallen, "no RESPAWN without a saved game: as it was"


# --- W5, step 5e: the character's parts that were not saved -----------------------------------------------------------------
MINE = dict(ALTA_SAVE_WORLD="1", ALTA_TRADE="1", ALTA_AMMO="1", ALTA_FISHING="1", ALTA_COMBAT="1", ALTA_THROW="1",
            ALTA_HUD_TRACK="pin", ALTA_CHALLENGES="1", ALTA_CHALLENGE_LIST="1", ALTA_HEALING="1")
FISH, BAIT, PISTOL, TIER3 = "fish_albacore_tuna", "fishing_bait_improved", "pistol_single_action", "ammo_pistol_tier3"


def _a_pin():
    from ds.world import hud_track
    return next(key for key in sorted(hud_track._table()) if not hud_track.why_not(key))


def new_process():
    """What is the module's, not a server's, is gone when the server is started again."""
    from ds.world import challenge_list, hud_track
    hud_track._pins.clear()
    challenge_list._shown_group = None


def test_w5_what_the_character_chose_is_back():
    from ds.world import challenge_list, hud_track, throwing
    with Clock() as clock:
        new_process()
        v = One("mine", clock, **MINE).join()
        s = v.s
        hands, fishing, thrown = s.body_anim, s.fishing, s.throwing
        assert fishing is not None and thrown is not None and challenge_list._now is not None
        # the kind of the rounds in the gun, the kind asked for, and the kind in a gun that was put away
        slot = next(n for n, key in hands.slots.items() if key == PISTOL)
        hands.loaded[slot] = TIER3
        hands.ammo_choice[PISTOL] = TIER3
        away = next(row[0] for row in v.world.bag.slots.values() if row[1] == "pistol_double_action")
        hands.put_away[away], hands._kind_away[away] = 4, TIER3
        # fishing: the bait, the length of the fish in the backpack
        given(v, FISH, "tomahawk_t1 2")
        fish_slot, fish = next((n, row[0]) for n, row in v.world.bag.slots.items() if row[1] == FISH)
        fishing.bait, fishing.lengths[fish], fishing.caught = BAIT, (FISH, 61.5), [(FISH, 61.5)]
        # the auxiliary slot; one tomahawk of the two lies in the world, his to pick up again
        thrown.aux = "tomahawk_t1"
        assert thrown._take_one("tomahawk_t1")
        x, y, z = v.world.player.position
        thrown.lying.append(throwing.Lying("tomahawk_t1", (x + 900.0, y, z), None, v.world.clock, v.world.clock + 500.0))
        assert bag(v)["tomahawk_t1"] == 1 and thrown.outside() == {"tomahawk_t1": 1.0}
        # the wait after a salve; a pinned challenge; the group the challenge window shows
        s.item_moves.healer().salve_ready = v.world.clock + 40.0
        pin, group = _a_pin(), challenge_list.groups()[-1]
        assert hud_track.pin(pin) == "" and len(challenge_list.groups()) > 1
        challenge_list._shown_group = group
        v.play(None, 1.0)
        left = s.item_moves.healer().salve_ready - v.world.clock
        v.leave()
        me, mine = v.file["players"]["1"], v.file["progression"]["parts"]
        assert me["hands"]["loaded"][str(slot)] == TIER3 and me["hands"]["ammo_choice"] == {PISTOL: TIER3}
        assert all(len(row) == 3 for row in me["hands"]["slots"]), "an older server reads rows of three"
        assert mine["fishing"] == {"version": 1, "bait": BAIT, "caught": [[FISH, 61.5]], "lengths": [[fish_slot, FISH, 61.5]]}
        assert mine["throwing"] == {"aux": "tomahawk_t1"} and mine["pins"] == [pin] and mine["challenge_tab"] == {"group": group}
        assert abs(mine["healing"]["salve_left"] - left) < 0.2
        assert sum(row[2] for row in me["bag"] if row[1] == "tomahawk_t1") == 2, "the thrown one is in the saved backpack again"
        assert [row[4:] for row in me["bag"] if row[1] == "pistol_double_action"] == [[4, TIER3]], "rounds and their kind"
        for name in ("fishing", "throwing", "healing", "pins", "challenge_tab"):
            no_numbers(v, mine[name], name)
        for again in (False, True):
            if again:
                new_process()
            w = One("mine", clock, **MINE) if again else v
            w.join()
            s = w.s
            hands = s.body_anim
            slot = next(n for n, key in hands.slots.items() if key == PISTOL)
            assert hands.loaded[slot] == TIER3 and hands.ammo_choice == {PISTOL: TIER3}, (again, hands.loaded)
            away = next(row[0] for row in w.world.bag.slots.values() if row[1] == "pistol_double_action")
            assert hands.put_away.get(away) == 4 and hands._kind_away.get(away) == TIER3, (again, "the gun in the backpack")
            fish_slot, fish = next((n, row[0]) for n, row in w.world.bag.slots.items() if row[1] == FISH)
            assert s.fishing.bait == BAIT and s.fishing.lengths == {fish: (FISH, 61.5)} and s.fishing.caught == [(FISH, 61.5)]
            assert s.throwing.aux == "tomahawk_t1" and bag(w)["tomahawk_t1"] == 2 and not s.throwing.lying, again
            assert abs((s.item_moves.healer().salve_ready - w.world.clock) + 2.0 - left) < 0.3, (again, "seconds left")
            assert hud_track.pinned() == [pin] and challenge_list._shown_group == group, (again, hud_track.pinned())
            w.play(None, 1.0)
            left = s.item_moves.healer().salve_ready - w.world.clock
            w.leave()
            assert sum(row[2] for row in w.file["players"]["1"]["bag"] if row[1] == "tomahawk_t1") == 2, "and not a third one"
        new_process()


def test_w5_a_part_of_the_character_that_cannot_be_read_stops_nothing():
    with Clock() as clock:
        new_process()
        v = One("mine_bad", clock, **MINE).join()
        v.leave()
        rewrite(v, lambda data: data["progression"]["parts"].update(fishing="fish", throwing=7, healing=[1], pins={"a": 1},
                                                                    challenge_tab="x", buyback=3))
        with_faults = Faults()
        logging.getLogger().addHandler(with_faults)
        try:
            w = One("mine_bad", clock, **MINE).join()
            w.leave()
        finally:
            logging.getLogger().removeHandler(with_faults)
        assert not w.s.keeper.stopped and w.file["players"]["1"]["bag"], "the player's own save goes on"
        assert w.file["progression"]["parts"]["fishing"] == "fish", "what could not be read stays in the file"
        new_process()


def test_w5_weapon_mods_and_recipes_are_registered_and_come_back():
    """Both were saved before this step; here is the proof, also for a gun that lies in another slot at the next join, and
    for weapon mods alone (no progression, no gameplay: the character's register is made for them)."""
    from ds.world import weapon_mods
    for name, more in (("mods", {}), ("mods_learn", dict(ALTA_PROGRESSION="1", ALTA_LEARN="1"))):
        with Clock() as clock:
            v = One(name, clock, ALTA_SAVE_WORLD="1", ALTA_TRADE="1", ALTA_WEAPON_MODS="1", **more).join()
            mine = v.s.keeper.progress
            assert "weapon_mods" in mine._parts and ("learning" in mine._parts) == bool(more)
            given(v, MOD)
            v.s.weapon_mods._bench_near = lambda: True
            weapon_mods.answer(v.s, "add long barrel")
            if more:
                assert v.s.learning.learn_recipes([RECIPE], source="test") == [RECIPE]
            del v.world.bag.slots[_slot_of(v, "stone")]
            v.play(None, 1.0)
            v.leave()
            parts = v.file["progression"]["parts"]
            assert parts["weapon_mods"]["at"] == [["hand", 3, PISTOL, [MOD]]], parts["weapon_mods"]
            no_numbers(v, parts["weapon_mods"], "weapon_mods")
            for again in (False, True):
                w = One(name, clock, ALTA_SAVE_WORLD="1", ALTA_TRADE="1", ALTA_WEAPON_MODS="1", **more) if again else v
                w.join()
                places = w.s.weapon_mods.places()
                assert [(places[e][2], have) for e, have in w.s.weapon_mods.on.items() if have] == [(PISTOL, [MOD])], again
                assert MOD not in bag(w), "on the gun, and not also in the backpack"
                if more:
                    assert w.s.learning.book("") == {RECIPE: 0}, again
                w.leave()


# --- W5, step 5f: worn things, wear and opened chests in another slot order (written RED first) ---------------------------
WORN = dict(ALTA_SAVE_WORLD="1", ALTA_TRADE="1", ALTA_EQUIPMENT="1", ALTA_DURABILITY="1", ALTA_CHALLENGES="1")


def _slot_of(v, key):
    return next(slot for slot, row in sorted(v.world.bag.slots.items()) if row[1] == key)


def _wear_of(v, key):
    """What is left of the one thing of this kind, wherever it is: in the backpack or worn."""
    wear, worn = v.s.durability, v.s.equipment
    numbers = [row[0] for row in v.world.bag.slots.values() if row[1] == key] + [e for e, k in worn.worn.values() if k == key]
    assert len(numbers) == 1, (key, numbers)
    return wear.left(numbers[0])


def test_w5_worn_things_and_wear_in_another_slot_order():
    with Clock() as clock:
        v = One("worn", clock, **WORN).join()
        worn, wear = v.s.equipment, v.s.durability
        assert "hat_t2" in bag(v) and "pickaxe_t1" in bag(v), "the usual backpack"
        worn.equip(_slot_of(v, "hat_t2"))
        pick = v.world.bag.slots[_slot_of(v, "pickaxe_t1")][0]
        wear.use(pick, "pickaxe_t1", "pick", 5.0)
        wear.use(worn.worn["hat"][0], "hat_t2", "melee", 3.0)
        was = {key: _wear_of(v, key) for key in ("hat_t2", "pickaxe_t1")}
        assert was["hat_t2"] < wear.most("hat_t2") and was["pickaxe_t1"] < wear.most("pickaxe_t1"), was
        # another slot order: the first thing is gone, so every thing after it has another number at the next join
        del v.world.bag.slots[_slot_of(v, "stone")]
        things = len(v.world.bag.slots)
        v.play(None, 1.0)
        v.leave()
        mine = v.file["progression"]["parts"]
        no_numbers(v, mine["equipment"], "equipment")
        text = json.dumps([mine["equipment"], mine["durability"]])
        assert str(pick) not in text.replace("pickaxe", ""), ("no number of a thing of that join", text)
        for again in (False, True):                                            # the same server; one that was started again
            w = One("worn", clock, **WORN) if again else v
            w.join()
            assert set(w.s.equipment.worn) == {"hat"} and w.s.equipment.worn["hat"][1] == "hat_t2", (again, w.s.equipment.worn)
            assert "hat_t2" not in bag(w) and len(w.world.bag.slots) == things, (again, "worn, and not also in the backpack")
            assert {key: _wear_of(w, key) for key in was} == was, (again, was, w.s.durability.state)
            assert w.s.durability.left(w.world.bag.slots[_slot_of(w, "wooden_bow")][0]) in (None, w.s.durability.most("wooden_bow")), \
                "the wear is on the thing it was on, not on the one that has its old number now"
            numbers = [row[0] for row in w.world.bag.slots.values()] + [e for e, _ in w.s.equipment.worn.values()]
            assert len(numbers) == len(set(numbers)), "no number twice"
            w.leave()
        # taken off after a restart it is a thing of the backpack again, with its wear, and the game is told of it
        x = One("worn", clock, **WORN).join()
        x.s.equipment.unequip("hat")
        x.play(None, 1.0)
        numbers = [row[0] for row in x.world.bag.slots.values()]
        assert bag(x).get("hat_t2") == 1 and not x.s.equipment.worn and len(numbers) == len(set(numbers))
        assert _wear_of(x, "hat_t2") == was["hat_t2"] and not x.s.errors and not x.s.world_errors, (x.s.errors, x.s.world_errors)
        x.leave()
        y = One("worn", clock, **WORN).join()
        assert bag(y).get("hat_t2") == 1 and not y.s.equipment.worn and _wear_of(y, "hat_t2") == was["hat_t2"]
        y.leave()


def test_w5_an_opened_chest_is_known_by_its_place():
    with Clock() as clock:
        v = One("opened", clock, **WORN).join()
        tracker = v.s.challenges
        box = next(n for n, b in v.s.loot.boxes.items() if b.holds is None)
        v.s.loot.open(box)
        seen = {ident for idents in tracker.seen.values() for ident in idents}
        assert seen, "a chest that is opened is counted once, by what it is called"
        assert str(box) not in seen and all("@" in ident for ident in seen), ("by its kind and place, not its number", seen)
        v.leave()
        no_numbers(v, v.file["progression"]["parts"]["challenges"], "challenges")
        w = One("opened", clock, **WORN).join()
        assert {ident for idents in w.s.challenges.seen.values() for ident in idents} == seen
        w.leave()


# --- W6, W7, W8, step 5g: everything at once -----------------------------------------------------------------------------
ALL = dict(ALTA_SAVE_WORLD="1", ALTA_TRADE="1", ALTA_STORAGE="1", ALTA_STATIONS="1", ALTA_COLLECT="1", ALTA_HARVESTING="1",
           ALTA_GATHER_BODIES="0", ALTA_COMBAT="1", ALTA_COMBAT_ANIMALS="1", ALTA_AMMO="1", ALTA_FISHING="1", ALTA_THROW="1",
           ALTA_HUD_TRACK="pin", ALTA_CHALLENGES="1", ALTA_CHALLENGE_LIST="1", ALTA_HEALING="1", ALTA_EQUIPMENT="1",
           ALTA_DURABILITY="1", ALTA_WEAPON_MODS="1", ALTA_SURVIVAL="1", ALTA_HORSES="1", ALTA_MOUNTS="1",
           ALTA_PROGRESSION="1", ALTA_MAIL="1", ALTA_REWARDS="1", ALTA_JOBS="1", ALTA_GATHER="1", ALTA_TUTORIAL="1",
           ALTA_OUTPOSTS="1", ALTA_LEARN="1", ALTA_BUILDING="1", ALTA_LAND_CLAIM="1", ALTA_BUILDING_ITEMS="1",
           ALTA_LOOT="around",
           ALTA_SPAWNS="vendor_outpost+@650,450,0|vendor_stable+@600,-450,0|doe+@500,-1500,0|" + BOW + "|" + BOW)
WORLDS = {"time", "gathering_sites", "storage", "stations", "harvest", "placed", "shops"}
MINES = {"tiers", "mail", "rewards", "learning", "challenges", "jobs", "gathering", "outposts", "tutorial", "survival",
         "durability", "equipment", "horses", "mounts", "weapon_mods", "collectibles", "buyback", "fishing", "throwing",
         "healing", "pins", "challenge_tab", "gear", "played"}     # gear.py (what each piece is) and more_commands.py (/played)
MOD, RECIPE, BEDROLL, TENT, WALL = "weapon_mod_sa_pistol_long_barrel", "ammo_arrows_tier2", "furniture_bedroll", "building_tent", "wall4m"


def _stand(v, dx, dy):
    v.play((START[0] + dx, START[1] + dy, START[2]), 1.0)
    turn(v, 0.0)


def _flat(place, digits=0):
    return [round(float(c), digits) for c in place]


def _everything(v):
    """The player does a little of everything. -> what the test has to know of it."""
    from ds.world import hud_track, weapon_mods
    s = v.s
    # a land claim (the tent), on it a bed, a piece of a house, a storage box with things in it and a campfire with fuel
    given(v, TENT, BEDROLL, "storage_box_common_t1", "processing_station_campfire", "stone 17", "timber_base 30", "lumber_base 30")
    _stand(v, 0, 0)
    assert "your claim" in say(v, "/place tent", 1.0)
    _stand(v, -300, 600)
    assert "is up" in say(v, "/place bedroll", 1.0)
    _stand(v, -300, -600)
    assert "is up" in say(v, "/build piece " + WALL, 1.0)
    _stand(v, -100, 300)
    assert say(v, "/place storage box", 1.0).startswith("Makeshift Storage Box is up")
    assert say(v, "/camp put stone 7").startswith("Put 7 Stone")
    _stand(v, -700, -600)
    assert say(v, "/place campfire", 1.0).startswith("Campfire is up")
    assert "4" in say(v, "/camp fuel timber_base 4")
    s.trade.storage.found.append(HAT)
    # a chest that is half emptied
    first, second = sorted(n for n, box in s.loot.boxes.items() if box.holds is None and box.name == "Small Chest")[:2]
    s.loot.open(first)                                   # one is emptied (F takes all that has room),
    assert s.loot.boxes[first].holds == {}, s.loot.boxes[first].holds
    s.loot.boxes[second].holds = {"cloth": 2, "stone": 1}                      # of one a part is left
    # a placed bandit dies, another is hurt; a doe is a carcass; a rock is used up and a tree is begun
    assert s.combat.strike(v.world.placed[TWIN], 1e4) and s.combat.strike(v.world.placed[BOW], 30.0)
    assert s.combat.strike(numbers_of(v, "doe")[0], 1e4) and len(s.harvest.carcasses) == 1
    from tests.test_world_start import _use_up
    _use_up(v)
    # a row of the shop is bought out, something is sold; a mule is bought
    keeper = _at_the_shop(v)
    _buy_out(v, keeper)
    assert say(v, "/sell stone 2").startswith("Sold 2")
    stable, = numbers_of(v, "stable_vendor") or numbers_of(v, "vendor_stable")
    x, y, z = v.world.things[stable].place
    v.play((x - 150.0, y, z), 1.0)
    said = s.gameplay.stable.buy("mule")
    assert s.gameplay.stable.animal is not None, said
    s.gameplay.stable.animal.fed_day = s.gameplay.stable._day()
    # a recipe is learned; a mod is on the gun in the hand; the hat is worn, the pickaxe is worn down
    assert s.learning.learn_recipes([RECIPE], source="test") == [RECIPE]
    given(v, MOD)
    assert s.body_anim.slots.get(s.body_anim.slot) == PISTOL, "the pistol is in the hand"
    s.weapon_mods._bench_near = lambda: True              # the table it is done at is not what is asked here
    said = weapon_mods.answer(s, "add long barrel")
    assert any(MOD in have for have in s.weapon_mods.on.values()), said
    s.equipment.equip(_slot_of(v, "hat_t2"))
    s.durability.use(v.world.bag.slots[_slot_of(v, "pickaxe_t1")][0], "pickaxe_t1", "pick", 5.0)
    s.durability.use(s.equipment.worn["hat"][0], "hat_t2", "melee", 3.0)
    # a challenge is pinned; the first slot of the backpack is emptied, so that every thing has another number next time
    assert hud_track.pin(_a_pin()) == ""
    v.play(None, 1.0)


def _seen(w):
    """Everything of the scene, as plain values that are the same in every join (no numbers of things, no times)."""
    from ds.world import hud_track
    s, things = w.s, w.world.things
    trade, hands = s.trade, s.body_anim
    storage, stations, building = trade.storage, trade.stations, trade.placing.building
    box, fire = storage.box(up(w, "storage_box_common_t1")), stations.fire(up(w, "processing_station_campfire"))
    keeper, = numbers_of(w, "outpost_vendor")
    animal = s.gameplay.stable.animal
    places = s.weapon_mods.places()
    return {
        "camp": sorted((key, _flat(things[n].place)) for n, key in trade.placing.up.items() if n in things),
        "claims": sorted((c.kind, _flat(c.place)) for c in building.claims()),
        "beds": sorted(_flat(place) for place in building.beds()),
        "parts": sorted((key, len(building.parts.get(n, ()))) for n, key in trade.placing.up.items() if n in things),
        "box": box.items() if box is not None else None,
        "fuel": fire.count() + (1 if fire.active else 0) if fire is not None else None,
        "found": list(storage.found),
        "chests": sorted((b.name, _flat(things[n].place[:2]), b.holds) for n, b in s.loot.boxes.items() if n in things),
        "placed": {key: "dead" if "dead_for" in row else row for key, row in w.world.placed_state().items()},
        "standing": sorted(set(w.world.placed) - set(w.world.fallen)),
        "carcasses": sorted(c.identity for c in s.harvest.carcasses.values()),
        "sites": {str(key): [site.steps, site.back is not None] for key, site in sorted(s.gather.sites.items())},
        "counts": dict(s.gather.counts),
        "shop": [(r["key"], r["left"]) for g in trade.shops.groups(keeper) for r in g["rows"]],
        "sold": [tuple(row) for row in trade.shops.sold],
        "animal": None if animal is None else (animal.kind, animal.name, animal.fed_day == s.gameplay.stable._day()),
        "learned": dict(s.learning.book("")),
        "mods": sorted((places[e][2], list(have)) for e, have in s.weapon_mods.on.items() if have and e in places),
        "worn": {slot: key for slot, (_e, key) in s.equipment.worn.items()},
        "wear": {key: _wear_of(w, key) for key in ("hat_t2", "pickaxe_t1")},
        "money": dict(s.panels.purse.amounts),
        "pins": hud_track.pinned(),
        "bag": bag(w),
        "hands": [dict(hands.slots), dict(hands.rounds), dict(hands.loaded)],
        "tier": s.tiers.tier if getattr(s, "tiers", None) is not None else None,
    }


def _registers(v):
    return v.s.keeper.world_parts, v.s.keeper.progress


def test_w6_with_all_switches_on_every_part_dumps_and_json_takes_it():
    with Clock() as clock:
        new_process()
        v = One("all6", clock, **ALL).join()
        world, mine = _registers(v)
        assert set(world._parts) == WORLDS, sorted(set(world._parts) ^ WORLDS)
        assert set(mine._parts) == MINES, sorted(set(mine._parts) ^ MINES)
        _everything(v)
        for register in (world, mine):
            for name, (dump, _load) in sorted(register._parts.items()):
                value = dump()                                                 # raises: this part cannot be saved at all
                json.dumps(value)
                no_numbers(v, value, name)
            taken = json.loads(json.dumps(register.snapshot()))
            assert set(taken["parts"]) >= set(register._parts) and not register.stopped
        # one part that fails stops neither the others nor the player's own save
        from ds.world import progress_save
        world.add("broken", lambda: 1 / 0, lambda value: None)
        assert progress_save.keep(mine, "broken", lambda: 1 / 0, lambda value: None)
        assert progress_save.keep(mine, "no_json", lambda: {"x": {1, 2}}, lambda value: None)
        v.s.fishing.dump = lambda bag=None: 1 / 0
        was = json.loads(json.dumps(mine._stored.get("fishing")))
        v.s.fishing.bait = BAIT
        v.leave()
        data = v.file
        assert data["progression"]["parts"]["fishing"] == was, "its last value stays"
        assert set(data["world"]["parts"]) >= WORLDS and set(data["progression"]["parts"]) >= MINES and data["players"]["1"]["bag"]
        assert not v.s.keeper.stopped
        text = json.dumps([data["world"], data["progression"]])
        for word in ("fed_day\"", "salve_ready", "\"until\"", "\"ends\"", "\"entity\""):
            assert word not in text, ("a time of the clock or a number of a thing", word)
        new_process()


def _over(name, restart):
    with Clock() as clock:
        new_process()
        v = One(name, clock, **ALL).join()
        _everything(v)
        del v.world.bag.slots[_slot_of(v, "potato")]                           # every thing after it has another number
        v.play(None, 1.0)
        was = _seen(v)
        assert was["placed"] == {BOW: was["placed"][BOW], TWIN: "dead", "doe+@500,-1500,0": "dead"}, was["placed"]
        assert "health" in was["placed"][BOW] and len(was["standing"]) == 3 and len(was["beds"]) == 1 and len(was["claims"]) == 1
        assert was["worn"] == {"hat": "hat_t2"} and was["mods"] == [(PISTOL, [MOD])] and was["learned"] == {RECIPE: 0}
        assert was["box"] == {"stone": 7.0} and was["fuel"] == 4 and len(was["camp"]) == 5 and was["animal"] == ("mule", was["animal"][1], True)
        assert 0 in [left for _key, left in was["shop"]] and len(was["pins"]) == 1 and len(was["carcasses"]) == 1
        opened = [holds for _n, _p, holds in was["chests"] if holds is not None]
        assert {"cloth": 2, "stone": 1} in opened, (opened, len(was["chests"]))
        assert dict(was["parts"])[TENT] >= 1, "the tent has its mailbox: what belongs to a thing that stands comes with it"
        assert was["sites"] and was["wear"]["hat_t2"] < 300 and was["wear"]["pickaxe_t1"] < 600 and was["money"] != {771: 125.0}
        v.leave()
        for turn_ in (1, 2):                                                   # twice: what came back is written again
            if restart:
                new_process()
            w = One(name, clock, **ALL) if restart else v
            w.join()
            now = _seen(w)
            lost = {key: (was[key], now[key]) for key in was if now[key] != was[key]}
            assert not lost, (turn_, lost)
            w.leave()
        new_process()


def test_w7_leave_and_rejoin_everything_is_as_it_was():
    _over("all7", restart=False)


def test_w8_the_same_over_a_server_that_was_started_again():
    _over("all8", restart=True)


if __name__ == "__main__":
    import time
    bad = 0
    try:
        for name, test in [(n, t) for n, t in list(globals().items())
                           if n.startswith("test_") and (len(sys.argv) < 2 or any(a in n for a in sys.argv[1:]))]:
            t0 = time.perf_counter()
            try:
                test()
                print(f"ok   {name}  ({time.perf_counter() - t0:.1f} s)", flush=True)
            except Exception:
                bad += 1
                print(f"FAIL {name}", flush=True)
                traceback.print_exc()
    finally:
        shutil.rmtree(FOLDER, ignore_errors=True)
    print(f"failed: {bad}")
    sys.exit(1 if bad else 0)
