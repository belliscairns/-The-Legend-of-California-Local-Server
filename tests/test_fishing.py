"""Quick test of ds/world/fishing.py. Offline: no game, no server, no port.
From alta-local-server:  PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python tests/test_fishing.py"""
from __future__ import annotations

import heapq
import math
import os
import random
import sys
from types import SimpleNamespace

for name in [k for k in os.environ if k.startswith("ALTA_FISHING")]:
    del os.environ[name]

from ds.world import events, fishing  # noqa: E402

D = fishing.data()
done = []


def check(what: str, ok: bool, more: str = "") -> None:
    ok = bool(ok)
    done.append(ok)
    print(("ok    " if ok else "WRONG ") + what + (f"  [{more}]" if more and not ok else ""))


class Water(fishing.Place):
    """Dry where x < 500, sea beyond; the player's place has the given stats."""

    def __init__(self, stats=None, tier=1):
        super().__init__()
        self._stats, self._tier = stats or {"Habitat_Water_Salt": 1.0, "Zone_CentralCoast": 1.0}, tier

    def wet(self, x, y):
        return "sea" if x >= 500 else ""

    def stats(self, x, y):
        return dict(self._stats)

    def tier(self, x, y):
        return self._tier


class Rig:
    """A Fishing with a clock, a backpack and a chat of its own."""

    def __init__(self, seed=1, bag=None, place=None, stats=None, broken=False):
        self.now, self.queue, self.n = 0.0, [], 0
        self.bag = dict(bag if bag is not None else {"fishing_pole_t1": 1})
        self.said, self.given, self.numbers = [], [], iter(range(1000, 9999))
        self.held, self.facing, self.at = set(), 0.0, (0.0, 0.0, 0.0)
        self.f = fishing.Fishing(
            lambda: self.now, place or Water(), position=lambda: self.at,
            pole=lambda: next((k for k in sorted(self.bag, reverse=True) if k in D["poles"] and self.bag[k] > 0), None),
            baits=lambda: {k: n for k, n in self.bag.items() if k in D["bait"] and n > 0}, take=self.take, give=self.give,
            say=self.said.append, later=self.later, buttons=lambda: self.held, yaw=lambda: self.facing,
            stats=lambda: dict(stats or {}), wear=lambda pole: not broken, rng=random.Random(seed))
        self.f.tick()

    def take(self, key, count):
        if self.bag.get(key, 0) < count:
            return False
        self.bag[key] -= count
        return True

    def give(self, key, count):
        self.bag[key] = self.bag.get(key, 0) + count
        self.given.append((key, count))
        return next(self.numbers)

    def later(self, seconds, do):
        self.n += 1
        heapq.heappush(self.queue, (self.now + seconds, self.n, do))

    def run(self, seconds, until=None):
        end = self.now + seconds
        while self.queue and self.queue[0][0] <= end:
            self.now, _n, do = heapq.heappop(self.queue)
            do()
            if until is not None and until():
                return True
        self.now = end
        return False


def main() -> int:
    # --- the data is the game's ----------------------------------------------------------------------------------------
    check("60 fish, 4 poles, 4 baits, 13 curves", (len(D["fish"]), len(D["poles"]), len(D["bait"]), len(D["curves"])) == (60, 4, 4, 13))
    f = D["fight"]
    check("the fight's numbers (READ: fixed values of the script)", (f["BaseReelSpeed"], f["BaseEscapeSpeed"], f["BaseEscapeSpeedFight"],
          f["BaseTensionGainRate"], f["BaseTensionGainRateFight"], f["RangeToCatch"], f["MinValidCastDistance"], f["OverallTimeout"],
          f["BaseFightDelayRange"], f["FightDuration"]) == (100, 175, 275, 0.08, 0.16, 750, 1000, 60, [2, 6], [6, 9]))
    p = D["poles"]
    check("the poles' numbers", [(p[k]["cast_speed"], p[k]["reel"], p[k]["tension"], p[k]["durability"]) for k in sorted(p)] ==
          [(2500, 1.2, 0.95, 50), (3500, 1.6, 0.8, 75), (4500, 2.25, 0.7, 140), (5500, 2.5, 0.55, 175)], str([p[k] for k in sorted(p)]))
    check("basic bait: scarce fish, a third less waiting", D["bait"]["fishing_bait_basic"]["stats"] ==
          {"FishingBait_EnableRareFish": 1.0, "Fishing_CatchTimeMulti": -0.33})
    check("every fish is an item that can be given", all(k in __import__("ds.world.inventory", fromlist=["ITEMS"]).ITEMS for k in D["fish"]))

    # --- curves ----------------------------------------------------------------------------------------------------------
    c = fishing.curve
    check("normal curve: 0.5 -> 0, 0.841 -> 1, ends level", abs(c("C_NormalCurve", 0.5)) < 1e-9 and abs(c("C_NormalCurve", 0.841) - 1) < 1e-6
          and c("C_NormalCurve", 0.0) == -3 and c("C_NormalCurve", 1.0) == 3)
    check("normal curve rises all the way", all(c("C_NormalCurve", n / 1000) <= c("C_NormalCurve", (n + 1) / 1000) + 1e-9 for n in range(1000)))
    check("linear curve between keys", abs(c("C_Fish_LengthToReelResistance", 50) - 0.85) < 1e-6 and c("C_Fish_LengthToReelResistance", 500) == 0.5)
    check("stepped curve", [c("C_Fish_RelativeSizeToSellPriceMult", n) for n in range(7)] == [0.5, 0.75, 1, 1.25, 1.5, 2, 4])

    # --- the size roll -----------------------------------------------------------------------------------------------------
    rng = random.Random(3)
    key = "fish_bluefin_tuna"
    longest = D["fish"][key]["max_length"]
    plain = [fishing.roll_length(key, 1.0, rng) for _ in range(4000)]
    baited = [fishing.roll_length(key, 1.35, rng) for _ in range(4000)]
    mean = sum(plain) / len(plain) / longest
    check("lengths: about 55 % of the longest, never under 40 %", 0.53 < mean < 0.57 and min(plain) >= 0.4 * longest - 1, f"{mean:.3f}")
    check("LengthMult 1.35 moves the middle to about 67 %", 0.65 < sum(baited) / len(baited) / longest < 0.69)
    check("10 cm and more is a whole number, less is not", all(x == int(x) for x in plain) and
          any(x != int(x) for x in (fishing.roll_length("fish_desert_pupfish", 1.0, rng) for _ in range(50))))
    check("size 0 at 40 %, 3 at 70 %, 6 at 100 %", [fishing.size_of(key, longest * x) for x in (0.4, 0.7, 1.0)] == [0, 3, 6])
    check("the name carries the size word", fishing.shown_name(key, longest * 0.71) == f"Large {D['fish'][key]['name']}")
    check("sell factor: size x rarity", fishing.sell_factor(key, longest) == 4 * c("C_Fish_RarityToSellPriceMult", D["fish"][key]["rarity_number"]))

    # --- the tables ----------------------------------------------------------------------------------------------------------
    rng = random.Random(5)
    sea = {"Habitat_Water_Salt": 1.0, "Zone_CentralCoast": 1.0, "Daytime": 1.0}
    rarity = lambda got: {D["fish"][k]["rarity"] for g in got for k in g if k in D["fish"]}          # noqa: E731
    open_water = [fishing.roll(D["everywhere_table"], rng, 1, sea) for _ in range(1500)]
    check("open water: only plentiful and frequent fish", rarity(open_water) <= {"Common", "Uncommon"} and rarity(open_water))
    share = sum(1 for g in open_water if any(k in D["fish"] for k in g)) / len(open_water)
    check("open water: three in five are fish (weights 3 and 2)", 0.55 < share < 0.65, f"{share:.2f}")
    spot = D["spot"]["table"]
    none = [fishing.roll(spot, rng, 1, sea) for _ in range(1500)]
    basic = [fishing.roll(spot, rng, 1, {**sea, "FishingBait_EnableRareFish": 1.0}) for _ in range(1500)]
    night = {k: v for k, v in sea.items() if k != "Daytime"} | {"Nighttime": 1.0, "FishingBait_EnableAllFishRarities": 1.0}
    best = [fishing.roll(spot, rng, 1, night) for _ in range(3000)] + [
        fishing.roll(spot, rng, 1, {**sea, "FishingBait_EnableAllFishRarities": 1.0}) for _ in range(1500)]
    check("a school without bait: no scarce fish", rarity(none) <= {"Common", "Uncommon"})
    check("a school with basic bait: scarce fish, nothing rarer", "Rare" in rarity(basic) and not rarity(basic) & {"UltraRare", "Special"})
    check("a school with premium bait: every rarity", rarity(best) >= {"Common", "Uncommon", "Rare", "UltraRare", "Special"}, str(rarity(best)))
    inland = {"Habitat_Water_Fresh_Lake": 1.0, "Zone_SierraNevada": 1.0, "Daytime": 1.0}
    salt_fish = {k for g in open_water for k in g if k in D["fish"]}
    lake_fish = {k for _ in range(1500) for k in fishing.roll(D["everywhere_table"], rng, 1, inland) if k in D["fish"]}
    check("the sea and a mountain lake give different fish", salt_fish and lake_fish and salt_fish != lake_fish)
    check("FishChanceMulti -0.9 makes fish rare", sum(1 for _ in range(1500) if any(
        k in D["fish"] for k in fishing.roll(D["everywhere_table"], rng, 1, {**sea, "Fishing_FishChanceMulti": -0.9}))) < 350)

    # --- cutting up -----------------------------------------------------------------------------------------------------------
    rng = random.Random(7)
    cuts = [fishing.cut_up("fish_black_bull_head", 14.0, rng) for _ in range(400)]
    check("a fish always gives its head", all(g.get("fish_head") == 1 for g in cuts))
    roe = sum(1 for g in cuts if "fish_roe" in g) / len(cuts)
    oil = sum(1 for g in cuts if "fish_oil" in g) / len(cuts)
    check("a bullhead (RoeChanceMult 1, ShinyScaleMult 0): roe mostly (a small fish's count may round to 0), scales never",
          roe > 0.6 and not any("fish_scales" in g for g in cuts), f"{roe:.2f}")
    check("its oil (OilChanceMult 0.5): half as often as roe", 0.4 < oil / roe < 0.6, f"{oil:.2f} {roe:.2f}")
    big = [fishing.cut_up("fish_black_bull_head", 24.0, rng) for _ in range(300)]
    check("a monstrous one always has roe", all(g.get("fish_roe", 0) >= 1 for g in big))
    meat = lambda k, length: sum(sum(n for i, n in fishing.cut_up(k, length, rng).items() if i.startswith("meat_")) for _ in range(300))  # noqa: E731
    check("a long fish gives more meat than a short one", meat(key, longest) > meat(key, longest * 0.4))

    # --- a cast -----------------------------------------------------------------------------------------------------------------
    r = Rig(bag={})
    try:
        r.f.command("cast")
        check("no pole: refused", False)
    except fishing.Refused as ex:
        check("no pole: refused", "pole" in str(ex))
    r = Rig()
    r.f.command("cast 10")                               # 2.5 m out: dry land
    r.run(5)
    check("a cast onto land: the game's own line, the line is in", r.f.cast is None and D["texts"]["missed_water"] in r.said)
    r = Rig(place=type("Near", (Water,), {"wet": lambda self, x, y: "sea"})())
    r.f.command("cast 20")                               # 5 m: water, but nearer than 10 m
    r.run(5)
    check("a cast nearer than 10 m: too close", r.f.cast is None and D["texts"]["too_close"] in r.said, str(r.said))

    told = []
    events.listen(lambda what, facts: told.append((what, facts)) if what in ("fish", "cast") else None)
    r = Rig(seed=11, bag={"fishing_pole_t1": 1, "fishing_bait_basic": 3})
    r.f.command("bait basic")
    r.f.command("cast")                                  # 20 m
    r.run(4)
    check("a cast into water: the bobber waits", r.f.cast is not None and r.f.cast.phase == "waiting" and any(w == "cast" for w, _ in told))
    wait = r.f.cast.until - r.now
    check("the wait: 9 to 18 s less a third with bait", 9 * 0.67 - 4 <= wait <= 18 * 0.67, f"{wait:.1f}")
    r.run(20, until=lambda: r.f.cast.phase == "biting")
    check("a bite, with something on the hook", r.f.cast.phase == "biting" and r.f.cast.hooked is not None)
    r.run(2.5)
    check("not pulled in 2 s: it is gone, the bobber waits again, the bait stays",
          r.f.cast.phase == "waiting" and r.f.cast.hooked is None and r.bag["fishing_bait_basic"] == 3)

    # --- a whole catch, played by the server ("/fish auto") -----------------------------------------------------------------
    caught = lost = 0
    for seed in range(40):
        r = Rig(seed=seed, bag={"fishing_pole_t2": 1, "fishing_bait_basic": 5})
        r.f.command("bait basic")
        told.clear()
        r.f.command("auto")
        r.run(400, until=lambda: r.f.cast is None and (r.given or r.now > 60))
        fish = [x for w, x in told if w == "fish"]
        if fish:
            caught += 1
            last = fish[-1]
            if last["fish"]:
                ok = (last["item"] in D["fish"] and last["length"] > 0 and 0 <= last["size"] <= 6 and last["tool"] == "fishing_pole_t2"
                      and r.bag["fishing_bait_basic"] == 4 and r.f.caught and r.f.lengths)
            else:
                ok = r.bag["fishing_bait_basic"] == 5 and last["length"] == 0
            if not ok:
                check(f"seed {seed}: the catch is right", False, str(last))
        else:
            lost += 1
    check("auto fishing lands most catches", caught >= 30, f"{caught} caught, {lost} lost")

    # --- the fight's rules, one at a time -------------------------------------------------------------------------------------
    def hooked(seed=2, fish="fish_bluefin_tuna", length=100.0, pole="fishing_pole_t1"):
        r = Rig(seed=seed, bag={pole: 1, "fishing_bait_basic": 2})
        r.f.command("bait basic")
        r.f.command("cast")
        r.run(40, until=lambda: r.f.cast.phase == "biting")
        r.f.cast.hooked = {"key": fish, "count": 1, "length": length, "fish": True, "all": {fish: 1}}
        r.f.pull()
        return r
    r = hooked()
    r.f.reeling = True
    r.run(60, until=lambda: r.f.cast is None)
    check("reeling a big fish without a pause snaps the line, the bait is gone",
          D["texts"]["line_snap"] in r.said and r.bag["fishing_bait_basic"] == 1 and not r.given, str(r.said[-3:]))
    r = hooked(fish="fish_red_herring", length=20.0)
    r.run(90, until=lambda: r.f.cast is None)
    check("never reeling: a small fish escapes after 10 s further out, the bait is gone",
          D["texts"]["escaped"] in r.said and r.bag["fishing_bait_basic"] == 1, str(r.said[-2:]))
    r = hooked()
    r.run(90, until=lambda: r.f.cast is None)
    check("never reeling: a big fast fish runs the line out past 60 m and it snaps", D["texts"]["line_snap"] in r.said)
    r = hooked(length=30.0)
    r.run(1.2)
    far = r.f._far(r.f.cast.at)
    r.f.reeling, r.f.cast.fight_at = True, 1e9
    r.run(1.0)
    row = D["fish"]["fish_bluefin_tuna"]
    speed = 1.2 * 100 * fishing.curve("C_Fish_LengthToReelResistance", 30.0) * row["pull"]
    check("reel speed: pole x 100 x resistance(length) x the fish's pull", abs((far - r.f._far(r.f.cast.at)) - speed) < speed * 0.15,
          f"{far - r.f._far(r.f.cast.at):.1f} against {speed:.1f}")
    rate = 0.08 * 0.95 * row["tension"] * fishing.curve("C_Fish_LengthToTensionMult", 30.0)
    check("tension: 0.08 x pole x fish x curve(length) a second", abs(r.f.cast.tension - rate) < rate * 0.15, f"{r.f.cast.tension:.3f} against {rate:.3f}")
    r.f.reeling = False
    r.run(0.5)
    check("let go: the tension falls by 0.25 a second", r.f.cast.tension < 0.01)
    r = Rig(broken=True)
    r.f.command("cast")
    r.run(5)
    check("a broken pole does not fish", r.f.cast is None and any("broken" in s for s in r.said))

    # --- a school of fish ---------------------------------------------------------------------------------------------------------
    r = Rig(seed=4, bag={"fishing_pole_t4": 1, "fishing_bait_premium": 2})
    r.f.command("bait premium")
    r.f.command("spot")
    left = r.f.spots[0]["left"]
    check("a school has 3 to 6 fish", 3 <= left <= 6)
    r.f.command("cast spot")
    r.run(4)
    check("a cast into the school: PERFECT CAST, a short wait", D["texts"]["perfect_cast"] in r.said and r.f.cast.perfect
          and r.f.cast.until - r.now <= 4 * 0.67 + 0.01, str(r.said))
    r.run(10, until=lambda: r.f.cast.phase == "biting")
    was = dict(r.f.cast.hooked)
    r.f.pull()
    check("a hooked fish leaves the school", (r.f.spots[0]["left"] if r.f.spots else 0) == left - (1 if was["fish"] else 0))

    # --- the mouse (ALTA_FISHING=1) -----------------------------------------------------------------------------------------------
    os.environ["ALTA_FISHING"] = "1"
    r = Rig(seed=6)
    r.held = {fishing.AIM}
    r.run(1.0)
    check("right mouse held for 1 s: half the power (MaxPowerTime 2 s)", 0.4 <= r.f.power <= 0.6, f"{r.f.power:.2f}")
    r.run(2.0)
    r.held = {fishing.AIM, fishing.FIRE}
    r.run(0.2)
    check("left mouse at full power: the cast is out", r.f.cast is not None and abs(r.f.cast.start - 2000) < 1)
    r.held = set()
    r.run(30, until=lambda: r.f.cast.phase == "biting")
    r.held = {fishing.AIM}
    r.run(0.2)
    check("right mouse at the bite: hooked", r.f.cast is not None and r.f.cast.phase == "pulling")
    r.facing = 180.0
    r.run(0.3)
    check("looking away more than 110 degrees snaps the line", r.f.cast is None and D["texts"]["line_snap"] in r.said)
    rows = fishing.pole_rows()
    from ds.world import weapons
    before = dict(weapons.WEAPONS)
    check("the poles are no weapon rows until from_env adds them", not set(rows) & set(before))
    held = fishing.install_poles()
    check("all four poles can be taken in the hand (mesh, graph, word and socket have numbers in the game's dictionary)",
          held == sorted(rows), str(held))
    check("an item of the backpack finds its row", weapons.weapon_of("fishing_pole_t1") == "fishing_pole_t1")
    check("its card has a number", weapons.asset_number(weapons._CARDS + rows["fishing_pole_t1"].card) is not None)
    for k in held:
        del weapons.WEAPONS[k]
    del os.environ["ALTA_FISHING"]

    # --- the join --------------------------------------------------------------------------------------------------------------
    check("without ALTA_FISHING there is none", fishing.from_env(SimpleNamespace()) is None and fishing.mode() == "")
    os.environ.update(ALTA_FISHING="chat", ALTA_FISHING_SEED="3")
    queue: list = []
    world = SimpleNamespace(clock=0.0, start=None, player=SimpleNamespace(position=(0.0, 0.0, 0.0)), health=SimpleNamespace(down=False),
                            bag=SimpleNamespace(slots={0: (50, "fishing_pole_t1", 1.0), 1: (51, "fish_black_bull_head", 1.0),
                                                       2: (52, "fishing_bait_basic", 4.0)}, locked=set(), live={}))
    world.at = lambda when, do: queue.append((when, do))
    lines: list = []
    given: list = []
    giver = SimpleNamespace(waiting=[])

    def give(key, count):
        given.append((key, count))
        giver.waiting.append((900 + len(given), key, count))
    giver.give = give
    item_use = []
    server = SimpleNamespace(world=world, body_anim=None, body_entity_id=3, giver=giver, commands=SimpleNamespace(yaw=0.0),
                             panels=SimpleNamespace(chat=SimpleNamespace(lines=lines), version=0, in_window=False),
                             item_moves=SimpleNamespace(use=lambda bag, slot: item_use.append(slot) or "other", on_equip=None))
    server.panels._changed = lambda: setattr(server.panels, "version", server.panels.version + 1)
    fish = fishing.from_env(server)
    check("ALTA_FISHING=chat: fishing with the pole of the backpack", fish is not None and fish.pole() == "fishing_pole_t1")
    check("chat mode adds no weapon row", not set(rows) & set(weapons.WEAPONS))
    check("a right click on bait puts it on the hook", server.item_moves.use(world.bag, 2) is None and fish.bait == "fishing_bait_basic")
    check("a right click on something else is as before", server.item_moves.use(world.bag, 0) == "other" and item_use == [0])
    server.item_moves.use(world.bag, 1)
    world.clock = 1.01
    for when, do in sorted((x for x in queue if x[0] <= world.clock), key=lambda x: x[0]):
        do()
    check("a right click on a fish cuts it up after 1 s: the fish is gone, its parts are given",
          1 not in world.bag.slots and ("fish_head", 1) in given and any(k == "fish_roe" for k, _ in given), str(given))
    check("the backpack was told to go out again", server.panels.version >= 1)
    check("/fish says how things stand", "Crude Fishing Pole" in fish.command("") and "Basic Bait" in fish.command("status"))
    check("/fish here names fish", "Here (" in fish.command("here"))
    try:
        fish.command("dance")
        check("an unknown word is refused with the list", False)
    except ValueError as ex:
        check("an unknown word is refused with the list", "/fish cast 80" in str(ex) and len(str(ex)) < 300)
    from ds.world import trade
    shop = trade.data()["shops"].get("fishing_store")
    check("the vendor's shelves are a shop row", shop is not None and [g["title"] for g in shop["groups"]] ==
          ["Limited Time Only!", "Bait and Tackle", "Recipes", "Other Goods"])
    from ds.world.loot import data as loot_data
    check("every shelf names a table the server has", all(t in loot_data()["tables"] for g in shop["groups"] for t in g["tables"]))
    trade.data()["shops"].pop("fishing_store", None)
    fish.ended = True

    # --- the length to the game (ALTA_FISHING_SIZE, never sent) ---------------------------------------------------------------
    try:
        from ds.world import inventory
        bag = inventory.bag_from_env()
        usual = bag._instances("fish_black_bull_head")
        more = fishing.size_instances(bag, "fish_black_bull_head", 14.0)
        check("with the size: a third script 2582, member 1 the length, the two others unchanged",
              more[:2] == usual and more[2]["script"] == 2582 and more[2]["state"]["var_values"] == {1: 14.0}
              and more[2]["state"]["branch_value"] == (1 << 3 | 1 << 7))
    except Exception as ex:  # noqa: BLE001
        check("with the size: a third script", False, f"{type(ex).__name__}: {ex}")

    # --- found by the review ---------------------------------------------------------------------------------------------------
    server.gameplay = SimpleNamespace(survival=SimpleNamespace(meal="cooked_meal_fish_fry", meal_left=60.0), durability=None,
                                      equipment=SimpleNamespace(worn={"hat": (70, "hat_fishing_01")}))
    world.bag.slots.update({1: (51, "fish_black_bull_head", 1.0), 3: (53, "fish_albacore_tuna", 1.0)})
    fish = fishing.from_env(server)
    stats = fish.stats_now()
    check("the meal now eaten and the worn hat count (READ food.json: fish fry reels 7 % faster, 5 % less tension; the hat 35 % longer)",
          stats.get("Fishing_ReelInSpeedMulti") == 0.07 and stats.get("Fishing_TensionGainMulti") == -0.05
          and stats.get("Fishing_LengthMult") == 0.35 and abs(fish._reel_mult() - 1.07) < 1e-9, str(stats))
    lines.clear()
    first, second = server.item_moves.use(world.bag, 1), server.item_moves.use(world.bag, 3)
    check("a second right click while one fish is cut up: said in the chat, not raised",
          first is None and second is None and any("already" in line for line in lines), str(lines))
    other = SimpleNamespace(slots={1: (80, "fish_albacore_tuna", 1.0)}, locked=set())
    check("a fish in another container than the backpack goes to the old right click",
          server.item_moves.use(other, 1) == "other")
    long = "word " * 150
    fish.say(long)
    check("a chat line is cut at 300 letters", all(len(line) <= 300 for line in lines) and sum(len(x.split()) for x in lines[-3:]) >= 150)
    fish.ended = True
    del os.environ["ALTA_FISHING"]
    hook = lambda r, key, length: r.f.cast.__dict__.update(  # noqa: E731 - this fish bites now
        phase="biting", until=r.now + 2, hooked={"key": key, "count": 1, "length": length, "fish": True, "all": {key: 1}})
    named = []
    for seed in range(12):                               # an easy fish on the best pole; some get away all the same
        told.clear()
        r = Rig(seed=seed, bag={"fishing_pole_t4": 1, "fishing_bait_basic": 1})
        r.f.command("bait basic")
        r.f.command("cast")
        r.run(4)
        hook(r, "fish_albacore_tuna", 30.0)
        r.f.auto = True
        r.run(300, until=lambda: r.f.cast is None)
        named += [(x["bait"], r.bag["fishing_bait_basic"]) for w, x in told if w == "fish"]
    check("the last bait: gone with the fish, and the event still names it",
          len(named) >= 3 and all(n == ("fishing_bait_basic", 0) for n in named), str(named))

    class Low(random.Random):
        def random(self):
            return 0.0

    r = Rig(seed=5)
    r.f.command("cast")
    r.run(4)
    hook(r, "fish_albacore_tuna", 30.0)
    r.f.pull()
    r.f.rng = Low()
    c = r.f.cast
    before = c.fight_at
    r.run(3, until=lambda: r.f.cast is not None and r.f.cast.jump_until > r.now)
    check("a jump: the wait for the next fight begins anew after it (the fight loop hangs on 'not Jumping')",
          c.jump_until > r.now and c.fight_at >= c.jump_until + 1.0 and c.fight_at != before and not c.fighting,
          f"{before:.1f} {c.fight_at:.1f} {c.jump_until:.1f}")

    r = Rig(seed=5)
    r.f.command("cast")
    r.run(4)
    hook(r, "fish_albacore_tuna", 30.0)
    r.f.pull()
    r.run(1.2)
    c = r.f.cast
    c.stamina, c.outside, c.fight_at = 0.0, 6.0, r.now + 999
    r.run(0.2)
    exhausted = r.now < c.broken_until and c.outside == 6.0
    r.run(5.2, until=lambda: r.f.cast is None)
    check("exhausted for 5 s; after it the fish is strong again and the escape timer starts at 0",
          exhausted and r.f.cast is c and c.stamina == 1.0 and c.outside < 1.0, f"{exhausted} {c.stamina} {c.outside:.1f}")

    r = Rig(bag={})
    try:
        r.f.command("auto")
        check("/fish auto without a pole: refused", False)
    except fishing.Refused:
        check("/fish auto without a pole: refused, and nothing is left switched on", r.f.auto is False)

    print(f"\n{sum(done)} of {len(done)} right")
    return 0 if all(done) else 1


if __name__ == "__main__":
    sys.exit(main())
