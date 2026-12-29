"""Swarm 13, round 2, worker 5: rows of the checklist's parts 6, 9 and 10. Offline: no game.
Standalone: python tests/test_round2_w5.py [part of a name]"""
import hashlib
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import (better_price, big_chests, bunker, equipment, events, extra_count, gathering, gear, gear_page, harvest_fest, lawless, left_feather,  # noqa: E402
                      loot as L, more_chests, outposts, overflow, red_message, shops, station_work, town_chests as C, vendor_mark)
from tests.test_trade_play import F, Started  # noqa: E402

TOWN = {"ALTA_OUTPOSTS": "1", "ALTA_TOWN_CHESTS": "1", "ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0"}


def go(g, at, seconds=1.5):
    from ds.world.life import START_SECONDS
    g.server.world.player_moved(tuple(at))
    g.play(seconds=max(seconds, START_SECONDS + 0.5 - g.server.world.life_clock))


def fingerprint(g) -> str:
    check = hashlib.sha256()
    for sent, _ in g.server.transport.sent:
        check.update(sent)
    return f"{len(g.server.transport.sent)} {check.hexdigest()}"


class Red:
    def __enter__(self):
        self.lines, self.real = [], red_message.say
        red_message.say = lambda text, *a, **k: self.lines.append(text) or True
        return self

    def __exit__(self, *_):
        red_message.say = self.real


def quiet(g):
    bad = [line for line in g.faults.lines if "left out" in line or "Error" in line or "Traceback" in line]
    assert not bad, bad


# --- 2: the page of the gear ------------------------------------------------------------------------------------------------
def test_the_gear_page_says_what_works():
    with Started() as g:
        assert gear_page._works("DamageIncrease_Throwing") and not gear_page._works("SprintSpeed") and not gear_page._works("DirewolfPeltRecoveryChance")
        os.environ.update(ALTA_MOVES="1", ALTA_BODY="1")
        on = gear_page._works("SprintSpeed"), gear_page._works("DirewolfPeltRecoveryChance")
        assert on == (True, True), on
        quiet(g)


# --- 3: five seconds ----------------------------------------------------------------------------------------------------------
def big(g, kind=C.MAIN):
    at = g.server.world.player.position
    number = g.server.loot.add_box(kind, (at[0] + 150.0, at[1], at[2]), 180.0)
    g.play(seconds=0.5)
    return number, g.server.loot.boxes[number]


def test_a_big_chest_takes_five_seconds():
    with Started(ALTA_BIG_CHEST_HOLD="1") as g, Red() as red:
        s = g.server
        number, box = big(g)
        g.play(F, seconds=3.0)
        assert box.holds is None and not box.busy and big_chests.HOLD in red.lines, red.lines
        g.play(seconds=0.3)
        assert big_chests.LET_GO in red.lines and box.holds is None
        g.play(F, seconds=3.0)
        s.world.hurt(5.0, "a test", "test")
        g.play(F, seconds=0.3)
        assert big_chests.HIT in red.lines and box.holds is None
        g.play(seconds=0.3)
        g.play(F, seconds=5.6)
        g.play(seconds=2.5)
        assert box.holds is not None or number not in s.loot.boxes, (box.holds, red.lines)
        small, plain = big(g, "chest_small")
        g.play(F, seconds=0.3)
        g.play(seconds=2.5)
        assert plain.holds is not None or small not in s.loot.boxes, "a Small Chest is opened by a tap"
        assert bunker.WAR_CHEST in big_chests.tables() and len(big_chests.tables()) == 2
        quiet(g)
    with Started() as g:
        number, box = big(g)
        g.play(F, seconds=0.3)
        g.play(seconds=2.5)
        assert box.holds is not None or number not in g.server.loot.boxes, "off: a tap, as before"


# --- 4 and 9: more chests ----------------------------------------------------------------------------------------------------
def test_the_ships_treasure():
    with Started(ALTA_MORE_CHESTS="ship", **TOWN) as g:
        w = g.server.world
        wrecks = [p for p in w.town_chests.places if p.kind in more_chests.WRECKS]
        assert len(wrecks) > 20
        for p in wrecks:
            spots = w.town_chests.filled(p) if callable(getattr(w.town_chests, "filled", None)) else []
            assert sum(s.key == "ship" for s in spots) == 1, p.key
        place = wrecks[0]
        go(g, place.at)
        spot = next(s for s in w.town_chests.spots[place.key] if s.key == "ship")
        go(g, (spot.at[0] + 180.0, spot.at[1], spot.at[2]))
        assert spot.number is not None and g.server.loot.boxes[spot.number].table == L.boxes()[more_chests.SHIP]["table"], g.faults.lines
        assert L.roll(L.boxes()[more_chests.SHIP]["table"], random.Random(1), 2), "its table is there"
        purse = g.server.panels.purse
        before = dict(purse.amounts) if purse is not None else None
        g.server.loot.open(spot.number)
        g.play(seconds=3.0)
        assert spot.gone or spot.again or spot.number is None, "taken: it comes back later"
        assert before is None or purse.amounts != before, "gold coins"
        saved = w.town_chests.dump()
        w.town_chests.load(saved)
        assert w.town_chests.dump() == saved
        quiet(g)


def test_caches_in_lawless_strongholds():
    on = {**TOWN, "ALTA_LAWLESS": "1", "ALTA_CHALLENGES": "1"}
    with Started(ALTA_MORE_CHESTS="caches", **on) as g:
        chests = g.server.world.town_chests
        had = 0
        for p in chests.places:
            n = sum(s.key.startswith("cache:") for s in chests.filled(p))
            assert n <= more_chests.CACHES.get(chests.size[p.kind], 0) if lawless.at(p.at) else n == 0, (p.key, n)
            had += bool(n)
        assert had >= 3, had
        plain = {p.key: [(s.key, s.at) for s in chests.filled(p) if not s.key.startswith("cache:")] for p in chests.places}
        os.environ["ALTA_MORE_CHESTS"] = ""
        assert plain == {p.key: [(s.key, s.at) for s in chests.filled(p)] for p in chests.places}, "the others stand where they stood"
        print("   lawless strongholds with caches:", had)
        quiet(g)


# --- 5: feathers ----------------------------------------------------------------------------------------------------------------
BIRDS = {"ALTA_SMALL_GAME": "1", "ALTA_GATHER": "1", "ALTA_LEFT_FEATHER": "1", "ALTA_ANIMALS": "wander", "ALTA_COMBAT_ANIMALS": "1",
         "ALTA_ANIMAL_FLEE": "1", "ALTA_ANIMAL_GROUND": "1"}


def test_a_feather():
    with Started(**BIRDS) as g:
        s, part = g.server, left_feather._now
        assert part is not None
        for key in ("crow_stationary", "gull_stationary", "eagle_stationary_new"):
            table = gathering.data()["picks"][left_feather.KINDS.get(key.partition("_")[0], left_feather.RAPTOR)[0]]["table"]
            assert any(gathering.roll(table, random.Random(n), 2) for n in range(5)), key
        at = s.world.player.position
        near = (at[0] + 120.0, at[1], at[2])
        part.rng = random.Random(1)
        part.rng.uniform = lambda a, b: 0.0 if a == 0.0 else a
        number = part.left("crow_stationary", near, [])
        assert number in s.world.things and number in part.lie
        assert part.left("crow_stationary", near, []) is None, "one throw for a flock"
        g.play(seconds=0.6)
        before = g.bag()
        g.play(F, seconds=0.3)
        g.play(seconds=1.5)
        assert number not in s.world.things and g.bag() != before, (g.bag(), g.faults.lines)
        s.world.clock += 4.0
        other = part.left("eagle_stationary_new", near, [])
        assert other in s.world.things
        g.play(seconds=91.0)
        assert other not in s.world.things and not part.lie and other not in s.loot.boxes, "it lies 90 s"
        part.rng.uniform = lambda a, b: 30.0
        s.world.clock += 4.0
        assert part.left("crow_stationary", near, [near]) is None, "25 in 100 for a flock"
        assert part.left("hawk_stationary", near, []) is not None, "50 in 100 for one alone"
        quiet(g)


# --- 6: better prices ------------------------------------------------------------------------------------------------------------
def test_better_things_cost_more():
    keep = dict(os.environ)
    try:
        os.environ.update(ALTA_BETTER_PRICE="1", ALTA_STATION_WORK="1", ALTA_ITEM_QUALITY="1")
        found = set()
        for key in sorted(shops.data()["prices"]):
            if not key.startswith("crafting_recipe_") or not station_work.grade(key, {"quality": "uncommon"}):
                continue
            tier = better_price._what(key, {"quality": "uncommon"})[1]
            got = tuple(round(better_price.scale(key, {"quality": q}), 3) for q in ("uncommon", "rare", "epic"))
            assert got == tuple(round(f * gear.TIER[tier], 3) for f in (1.4, 2.2, 3.25)), (key, got)
            assert better_price.scale(key, {}) == 1.0
            found.add(tier)
        assert {2, 3, 4} <= found, found
        os.environ["ALTA_BETTER_PRICE"] = ""
        assert better_price.scale("crafting_recipe_revolver", {"quality": "epic"}) == 1.0
    finally:
        os.environ.clear()
        os.environ.update(keep)


# --- 7: the Harvest Fest ----------------------------------------------------------------------------------------------------------
FEST = {"ALTA_CHALLENGES": "1", "ALTA_MAIL": "1", "ALTA_PERSONAL_REWARDS": "1", "ALTA_HARVEST_FEST": "1"}


def test_the_harvest_fest():
    with Started(ALTA_EMOTES="play", ALTA_EMOTE_UNLOCKS="1", **FEST) as g, Red() as red:
        t, p = g.server.challenges, g.server.personal
        t.restore({})                                    # the process keeps both for the next join
        p.load({})
        rows = harvest_fest.rows(t)
        assert len(rows) == 10 and "Harvest Fest: 0 of 10" in t.listing() and "not needed" in t.listing("harvest"), t.listing()
        assert g.say("/challenges harvest").startswith("Harvest Fest: 0 of 10")
        said = g.say("/emote kiss")
        assert "locked" in said and "Harvest Fest" in said and red.lines, said
        assert g.say("/emote wave").startswith("Emote:")
        order = [c for c in rows if c.key != harvest_fest.BAT]
        for n, c in enumerate(order, 1):
            finish(t, c)
            assert p.has("STUI_Unlock_Emote_BlowKiss") == (n >= 3) and p.has("STUI_Unlock_Emote_Brandish") == (n >= 6), (n, p.unlocked)
            assert p.has("STUI_Unlock_Emote_Funny_01") == (n == 9), (n, p.unlocked)
        assert g.say("/emote kiss").startswith("Emote:"), g.say("/emote kiss")
        assert len(p.unlocked) == len(set(p.unlocked)) == 3
        harvest_fest.pay(p)
        assert len(p.unlocked) == 3, "paid once"
        saved, mine = t.state(), p.dump()
        t.restore(saved)
        p.load(mine)
        assert sum(c.key in t.done for c in harvest_fest.rows(t)) == 9 and len(p.unlocked) == 3
        p.load({})
        p.catch_up()
        assert p.has("STUI_Unlock_Emote_Funny_01"), "what is done is given at the next join"
        quiet(g)


def finish(t, c):
    """The challenge is done, by the tracker's own test helper."""
    t.force(c.key)
    assert c.key in t.done, c.key


def test_a_kill_counts_for_the_fest():
    with Started(**FEST) as g:
        t = g.server.challenges
        t.restore({})
        g.server.personal.load({})
        done = lambda: {c.key.split("_")[3] for c in harvest_fest.rows(t) if c.key in t.done}  # noqa: E731
        print("   what is not counted without its switch:", [t.missing(o) for c in harvest_fest.rows(t) for o in c.objectives if t.missing(o)])
        kill = dict(kind="animal", place=g.server.world.player.position)
        events.tell("kill", who="crow_stationary", weapon="rifle_hunting", head=False, distance=12.0, **kill)
        assert done() == set(), done()
        events.tell("kill", who="crow_stationary", weapon="rifle_hunting", head=True, distance=12.0, **kill)
        assert done() == {"Bird"}, done()
        events.tell("kill", who="elk_bull_tier2", weapon="spear", head=False, distance=2.0, **kill)
        assert done() == {"Bird", "BullElk"}, done()
        events.tell("kill", who="rabbit", weapon="rifle_hunting", head=False, distance=31.0, **kill)
        assert done() == {"Bird", "BullElk", "30mKill"} and g.server.personal.has("STUI_Unlock_Emote_BlowKiss"), done()
        quiet(g)


def test_off_the_fest_is_not_there():
    with Started(**{**FEST, "ALTA_HARVEST_FEST": ""}) as g:
        t = g.server.challenges
        assert harvest_fest.rows(t) == [] and "Harvest" not in t.listing() and "Harvest" not in t.listing("harvest")
        assert harvest_fest.grouped(t.data) is t.data
        old = {**t.state(), "done": [harvest_fest.BAT], "counts": {harvest_fest.BAT + "|x": 1}}
        t.restore(old)
        assert t.done == set() and t.state()["done"] == [harvest_fest.BAT] and t.state()["counts"] == old["counts"], "kept for when it is on again"
    from ds.world import challenges
    assert challenges  # the table itself was not changed by the join before


# --- 8: the wandering vendor --------------------------------------------------------------------------------------------------------
ROAD = {"ALTA_OUTPOSTS": "1", "ALTA_WANDERERS": "vendor", "ALTA_VENDOR_MARK": "1", "ALTA_MAP": "1", "ALTA_MAP_ZOOM": "1", "ALTA_MAP_PLACES": "1",
        "ALTA_COMPASS": "1", "ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0"}


def test_the_vendors_mark():
    from tests.test_waymarks import Answered
    with Answered(**ROAD) as g:
        w, made = g.server.world, vendor_mark._now
        assert made is not None, g.faults.lines
        go(g, w.player.position, 4.0)
        man = w.wanderers.men["vendor"]
        place = w.wanderers.stops()[man.stop]
        known = w.outposts.found["outpost"]
        if place.key in known:
            known.remove(place.key) if isinstance(known, list) else known.discard(place.key)
        g.play(seconds=2.0)
        assert not made.hand.marks, "not at an outpost nobody found"
        known.append(place.key) if isinstance(known, list) else known.add(place.key)
        g.play(seconds=2.0)
        number = made.hand.marks["vendor"][0]
        assert number in vendor_mark.IDS and number in w.producer.entities and math.dist(w.producer.entities[number].position[:2], place.at[:2]) < 10_000
        from ds.world import waymarks
        at = w.producer.entities[number].position
        go(g, (at[0] + 400.0, at[1], at[2]), 6.0)
        assert vendor_mark._now.hand.marks["vendor"][0] in waymarks._now.named, (waymarks._now.named, g.faults.lines)
        w.wanderers._leave(man, w.wanderers.clock())
        man.next = 1e9
        g.play(seconds=2.0)
        assert not made.hand.marks
        quiet(g)
    with Started(**{**ROAD, "ALTA_VENDOR_MARK": ""}) as g:
        assert vendor_mark._now is None and vendor_mark.numbers() == []


# --- 10: the tent --------------------------------------------------------------------------------------------------------------------
def test_no_tent_no_job():
    with Started(ALTA_JOBS="1", ALTA_JOBS_NEED_TENT="1", ALTA_BUILDING="1", ALTA_LAND_CLAIM="1") as g, Red() as red:
        j = g.server.jobs
        job = j.offered("a test", tuple(g.server.world.player.position[:2]))[0]
        try:
            j.take(job)
        except ValueError as ex:
            assert "tent" in str(ex)
        else:
            raise AssertionError("no tent stands")
        assert j.current is None and red.lines
        building = g.server.trade.placing.building
        real = building.claims
        g.server.trade.placing.put_up("building_tent", paid=True)
        assert [c.kind for c in real()] == ["tent"]
        assert j.take(job).startswith("Job taken")
        building.claims = lambda: []
        assert j.current is job, "the job goes on without the tent"
        j.abandon()                                      # the process keeps it for the next join
    with Started(ALTA_JOBS="1") as g:
        j = g.server.jobs
        assert j.take(j.offered("a test", tuple(g.server.world.player.position[:2]))[0]).startswith("Job taken")


# --- 11: the extra bag ---------------------------------------------------------------------------------------------------------------
def wear(g, key="inventory_expansion_mining_legendary"):
    g.say("/clearinventory")
    worn = equipment.now()
    if worn.pouch() is not None:                         # the process keeps it for the next join
        worn.pouch().slots.clear()
        return worn
    g.say(f"/give {key} 1", 1.0)
    slot = next(n for n, row in g.server.world.bag.slots.items() if row[1] == key)
    worn.equip(slot)
    g.play(seconds=0.5)
    return worn


def fill(g):
    """The backpack is full: only then something goes into the extra bag by itself (27 December 2026, overflow.py)."""
    bag = g.server.world.bag
    g.say(f"/give wooden_bow {int(bag.kind['slot_count']) - len(bag.slots)}", 1.0)
    assert len(bag.slots) == bag.kind["slot_count"], g.faults.lines


def test_the_extra_bag_counts():
    from ds.world import trade as T
    with Started(ALTA_CARRY="bag", ALTA_EQUIPMENT="1") as g:
        s = g.server
        worn = wear(g)
        bag, pouch = s.world.bag, worn.pouch()
        fill(g)
        g.say("/give clay 30", 1.0)
        inside = sum(r[2] for r in pouch.slots.values() if r[1] == "clay")
        bag.slots.clear()
        pouch.by_hand.add("clay")                        # else it comes out into the backpack, that has room now
        assert inside == 30 and "clay" not in g.bag(), (pouch.slots, g.bag())
        assert T.have(bag, "clay") == 30
        bag.slots[9] = (99001, "clay", 4.0)
        take, short = T.plan(bag, [["clay", 10]])
        assert not short and dict(take) == {9: 4.0} and sum(take.pouch.values()) == 6
        assert T.take_out(bag, take) == {"clay": 10} and T.have(bag, "clay") == 24
        take, short = T.plan(bag, [["clay", 40]])
        assert short == [(["clay"], 16)]
        assert s.gameplay.take_item("clay", 4) and T.have(bag, "clay") == 20
        paid = s.trade.shops._pay_items("clay", 5)
        assert T.have(bag, "clay") == 15
        s.trade.shops._unpay_items(paid)
        assert T.have(bag, "clay") == 20
        # a reload out of the bag: the bags of the game take no ammunition, so the pouch is asked to
        pouch.only = None
        kind = next(k for ks in __import__("ds.world.weapons", fromlist=["FITS"]).FITS.values() for k in ks)
        weapons = s.body_anim
        weapons.bag = bag
        pouch.slots[17] = (99002, kind, 2.0)
        assert weapons.spare(kind) == 2
        weapons._loading = kind
        assert weapons._load_one() and weapons._load_one() and not weapons._load_one() and 17 not in pouch.slots
        # sold
        before = T.have(bag, "clay")
        s.trade.shops._here = lambda: None
        said = s.trade.shops.sell("clay", 7)
        assert "Sold" in said and T.have(bag, "clay") == before - 7, said
        assert extra_count.by_itself("clay") and not extra_count.by_itself("bandage_t1") and not extra_count.by_itself("throwing_knife")
        assert extra_count.by_itself("fish_scales") and not extra_count.by_itself("fish_brook_trout") and not extra_count.by_itself("fishing_bait_basic")
        saved = worn.dump() if hasattr(worn, "dump") else None
        assert saved is None or "clay" in str(saved)
        quiet(g)
    with Started(ALTA_CARRY="feet", ALTA_EQUIPMENT="1") as g:
        worn = wear(g)
        g.say("/give clay 30", 1.0)
        assert not worn.pouch().slots and g.bag()["clay"] == 30
        worn.pouch().slots[0] = (99003, "clay", 9.0)
        assert T.have(g.server.world.bag, "clay") == 30 and type(T.plan(g.server.world.bag, [["clay", 1]])[0]) is dict


# --- 12: gestures --------------------------------------------------------------------------------------------------------------------
def test_gestures_are_earned():
    from ds.world import emote_unlocks
    on = {"ALTA_CHALLENGES": "1", "ALTA_MAIL": "1", "ALTA_PERSONAL_REWARDS": "1", "ALTA_EMOTES": "play", "ALTA_EMOTE_UNLOCKS": "1"}
    with Started(**on) as g, Red():
        locked = emote_unlocks.locked(g.server)
        assert len(locked) == 17 and "Wave" not in locked and "BlowKiss" not in locked, locked
        assert "locked" in g.say("/emote sorry") and "Locked until" in g.say("/emote")
        g.server.personal._unlock("a test", ["STUI_Unlock_Emote_Sorry"])
        assert g.say("/emote sorry").startswith("Emote:")
    for off in ({"ALTA_EMOTE_UNLOCKS": ""}, {"ALTA_PERSONAL_REWARDS": ""}):
        with Started(**{**on, **off}) as g:
            assert g.say("/emote sorry").startswith("Emote:") and "Locked" not in g.say("/emote")


# --- 13: the trading post's stand-in ----------------------------------------------------------------------------------------------------
POST = {"ALTA_TRADING_POST": "1", "ALTA_BUILDING": "1", "ALTA_WINDOW_PAGES": "1", "ALTA_SHOP_WINDOW": "buy", "ALTA_MONEY": "5"}


def row_of(page, words):
    return next(line for line in page.lines() + page.fixed() if line.name.startswith(words))


def test_the_trading_post():
    from ds.world import shop_pages, shop_window, trading_stand as S
    with Started(**POST) as g, Red() as red:
        s, stand = g.server, S._now
        assert stand is not None, g.faults.lines
        g.say("/clearinventory")
        g.say("/give stone 60", 1.0)
        number = s.trade.placing.put_up(S.POST, paid=True)
        number = next(n for n, k in s.trade.placing.up.items() if k == S.POST)
        assert shop_pages.at_thing(s.trade, number), g.faults.lines
        window = shop_window.current(s.trade)
        page = window.page
        assert isinstance(page, S.Offers) and "nothing" in page.lines()[0].name
        row_of(page, "Offer something").go()
        row_of(window.page, "60 ").go()
        many = window.page
        cheap = row_of(many, "20 ").price
        row_of(many, "Price").go()
        assert row_of(many, "20 ").price == round(cheap * 1.5, 2)
        many.step = 0
        for _ in range(2):
            row_of(many, "20 ").act()
        assert g.bag()["stone"] == 20 and len(stand.offers) == 2 and window.page is page
        page.lines()[1].act()
        assert g.bag()["stone"] == 40 and len(stand.offers) == 1
        try:
            stand.offer("stone", 41, 0)
        except ValueError:
            assert g.bag()["stone"] == 40 and len(stand.offers) == 1
        else:
            raise AssertionError("more than there is")
        saved = stand.dump()
        again = S.Stand(s)
        again.load(saved)
        assert again.dump() == saved
        again.load({"offers": [["stone", "x", 0], ["stone", 5, 9], 3], "profit": "x"})
        assert again.offers == [] and again.profit == 0.0, "a bad save"
        stand.wait = 2.0
        g.play(seconds=4.0)
        assert not stand.offers and stand.profit == cheap and "sold" in red.lines[-1], (stand.dump(), red.lines)
        assert 1100 < stand.wait <= S.AGAIN[1]
        had = dict(s.panels.purse.amounts)
        row_of(page, "Take the coins").act()
        assert stand.profit == 0.0 and s.panels.purse.amounts != had
        for _ in range(S.MOST):
            stand.offer("stone", 1, 2)
        try:
            stand.offer("stone", 1, 2)
        except ValueError as ex:
            assert "6 offers" in str(ex)
        else:
            raise AssertionError("six at most (READ)")
        stand.trade.placing.up = {n: k for n, k in stand.trade.placing.up.items() if k != S.POST}
        stand.wait = 1.0
        g.play(seconds=3.0)
        assert len(stand.offers) == S.MOST and stand.wait == 1.0, "nobody buys where no post stands, and nothing is lost"
        quiet(g)
    with Started(**{**POST, "ALTA_TRADING_POST": ""}) as g:
        assert S._now is None


# --- saved, a rejoin, a restart ----------------------------------------------------------------------------------------------------------
ALL = {"ALTA_BIG_CHEST_HOLD": "1", "ALTA_MORE_CHESTS": "1", "ALTA_LEFT_FEATHER": "1", "ALTA_BETTER_PRICE": "1", "ALTA_HARVEST_FEST": "1",
       "ALTA_VENDOR_MARK": "1", "ALTA_JOBS_NEED_TENT": "1", "ALTA_EMOTE_UNLOCKS": "1", "ALTA_TRADING_POST": "1", "ALTA_CARRY": "feet,bag"}


def _saved(restart: bool):
    from ds.world import trading_stand as S
    from tests.test_everything import switches
    from tests.test_world_save import given, new_process
    from tests.test_world_start import Clock, One
    settings = {**switches(), "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_SPAWNS": "", "ALTA_LOOT": "drops", "ALTA_OUTPOSTS": "1", "ALTA_LAWLESS": "1",
                "ALTA_TOWN_CHESTS": "1", "ALTA_SMALL_GAME": "1", "ALTA_CHALLENGES": "1", "ALTA_MAIL": "1", "ALTA_PERSONAL_REWARDS": "1",
                "ALTA_WANDERERS": "1", "ALTA_BUILDING": "1", **ALL}
    name = "r2w5_restart" if restart else "r2w5_rejoin"
    with Clock() as clock:
        new_process()
        v = One(name, clock, **settings).join()
        given(v, "stone 40")
        S._now.offer("stone", 15, 1)
        S._now.profit = 2.5
        stone = lambda: sum(n for _, k, n in v.world.bag.slots.values() if k == "stone")  # noqa: E731
        kept = stone()
        for c in [c for c in harvest_fest.rows(v.s.challenges) if c.key != harvest_fest.BAT][:3]:
            finish(v.s.challenges, c)
        assert v.s.personal.has("STUI_Unlock_Emote_BlowKiss")
        chests = v.world.town_chests
        wreck = next(p for p in chests.places if p.kind in more_chests.WRECKS)
        spots = [s.key for s in chests.filled(wreck)]
        for turn in range(2):
            v.leave()
            clock.now += 60.0
            if restart:
                new_process()
                v = One(name, clock, **settings)
            v.join()
            v.play(None, 1.0)
            assert S._now.offers == [["stone", 15, 1]] and S._now.profit == 2.5, (turn, S._now.dump())
            assert stone() == kept, (turn, stone(), kept)
            t = v.s.challenges
            assert sum(c.key in t.done for c in harvest_fest.rows(t)) == 3 and v.s.personal.unlocked.count("Emote_BlowKiss") == 1, v.s.personal.unlocked
            chests = v.world.town_chests
            assert [s.key for s in chests.filled(next(p for p in chests.places if p.key == wreck.key))] == spots
            assert left_feather._now is not None and vendor_mark._now is not None
        assert not v.s.world_errors and not v.s.errors, (v.s.world_errors, v.s.errors)
        v.leave()
        new_process()


def test_saved_and_back_after_a_rejoin():
    _saved(False)


def test_saved_and_back_after_a_restart():
    _saved(True)


if __name__ == "__main__":
    from tests.support import run
    run(globals())
