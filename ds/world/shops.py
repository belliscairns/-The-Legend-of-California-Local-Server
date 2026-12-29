"""Shops: F near a shopkeeper shows the shelves in the chat, "/buy 3" and "/sell stone 20" do the rest.

READ in the game's scripts and files (project-status/swarm-findings/game-side-2026-12-22/08-crafting-and-shops.md):
  * a shop has groups ("Goods", "Limited Time Only!"); what lies in them is rolled from its tables, the same dice as for chests;
  * a price is for a whole portion (10 cartridges); finished things cost cash, materials and recipes cost coins;
  * a limited group has only what was rolled, and is filled again every game day (3600 s); the others never run out;
  * a shop buys everything that has a price, for a fifth of it, and always pays in coins; what is worth nothing it does not take;
  * the last ten things sold can be had back for what was paid.
Which shop an outpost's keeper has depends on the kind of outpost. With ALTA_OUTPOSTS=1 the server knows its outposts
(outposts.py), and the keeper has the shop of the outpost he stands at; without it he has the general store. "/shop gun store"
still gives him another one. Not built: the full price back within half an hour.

Since 23 December 2026 (all of it logic and data; nothing new is sent):
  * Two more shops of the game: the fishing store (vendor_fishing, DCR_FishingVendor) and the black market (vendor_pvp,
    DCR_Vendor_PvP). Their goods are the game's own VendorPicker_Fishing_* and VendorPicker_PvP_* tables.
  * What a thing costs there (READ DR_Component_Vendorable.txt lines 49 to 104, Func_GetBuyCost): a thing with other prices
    (AlternateBuyPrices: fish heads, contraband) costs THAT, and not money, at a shop that takes such things; the fishing
    store's lists take fish heads, the black market's keeper takes contraband (DCR_Item_PvPToken). Everything else costs its
    money price: finished things cash, materials and recipes coins, line by line (Row.money). Row.pay is the item and how
    many.
    READ and NOT copied: a thing that has other prices but none the shop takes costs nothing at all in the game's script
    (an empty cost comes back); here it costs its money price.
  * A shelf entry that the game makes worn (the prospector's pickaxes, MakeWorn) is worn when it is bought, if durability
    is on (loot.apply_extras). Row.extras holds it, with the quality and mods the entry names, for whoever can use them.
  * groups(number) gives the shelves as the game's window groups them, for ds/world/shop_window.py."""
from __future__ import annotations

import logging
import math
from collections import deque

from . import events, game_numbers, habitat, inventory
from .trade import Refused, data, find, name_of, pieces, take_out

log = logging.getLogger("ds.shops")

REACH = 350.0                                            # units between the player and the shopkeeper
DAY = 3600.0                                             # seconds of a game day (READ: 50 minutes of day, 10 of night)
KEPT = 10                                                # how many sold things can be bought back
SHOP_OF = {"vendor_stable": "stables", "vendor_outpost": "general_store", "vendor_wandering": "wandering_vendor",
           "vendor_prospector": "prospector", "vendor_fishing": "fishing_store", "vendor_pvp": "black_market"}
OUTPOST = ("general_store", "gun_store", "clothing_store", "food_store", "mining_store", "wood_store", "fishing_store",
           "black_market")
OPEN_AT_NIGHT = {"vendor_wandering"}
NEVER_FILLED = {"wandering_vendor"}                       # READ all_DCR.txt DCR_WanderingVendor: NoItemRefresh (ALTA_GAME_NUMBERS: wandering_stock)
AT_OUTPOST = 3000.0                                      # units: a keeper this near an outpost's middle is that outpost's (READ:
#                                                          the game's keeper stands 3 to 15 m from it, data/outposts.json "stands")
LEAST_TIER = 2
FEW = 14                                                 # so many rows are shown at once; more only by group


def people_name(key: str) -> str | None:
    from . import people
    return people.name_of(key)


def money_text(amount: float, money: str) -> str:
    return f"${amount:,.2f}" if money == "cash" else f"{amount:,.2f} coins"


def cost_of(key: str, takes=()) -> tuple | None:
    """(item, how many) when a shop that takes the items `takes` sells this for one of them, else None: it costs money.
    The first of the thing's other prices that the shop takes (READ Func_GetBuyCost: FirstOrDefault; whole numbers)."""
    import math
    other = data()["prices"].get(key, {}).get("other") or {}
    return next(((item, float(math.ceil(count))) for item, count in other.items() if item in takes), None)


class Row:
    def __init__(self, key: str, left: float | None, takes=(), extras: dict | None = None) -> None:
        self.key, self.left = key, left                  # portions; None: it never runs out
        price = data()["prices"][key]
        self.price, self.pieces, self.money = price["buy"], price["pieces"], price["money"]
        self.pay = cost_of(key, takes)                   # (item, how many) for one portion in place of the money, or None
        self.extras = dict(extras or {})                 # loot.extras_of(): "worn", "quality", "mods"
        from . import better_price                       # ALTA_BETTER_PRICE: a better one costs more. Nothing without it
        better_price.set_price(self)

    def cost_text(self, portions: float = 1) -> str:
        if self.pay:
            return pieces(self.pay[1] * portions, self.pay[0])
        return money_text(round(self.price * portions, 2), self.money)

    def text(self, number: int) -> str:
        many = f"{self.pieces:g} " if self.pieces > 1 else ""
        worn = " (worn)" if "worn" in self.extras else ""
        return f"{number}. {many}{name_of(self.key)}{worn} {self.cost_text()}" + (
            "" if self.left is None else f" ({self.left:g} left)" if self.left else " (sold out)")

    def facts(self, number: int) -> dict:
        """The row as plain values, for a window: "money" is "cash" or "coins" and "price" the amount, also when the
        shop wants an item for it ("pay_item", "pay_count"); "currency" is the purse's number of that money."""
        from .purse import CURRENCY
        return {"number": number, "key": self.key, "name": name_of(self.key), "pieces": self.pieces, "price": self.price,
                "money": self.money, "currency": CURRENCY[self.money], "pay_item": self.pay[0] if self.pay else None,
                "pay_count": self.pay[1] if self.pay else None, "cost": self.cost_text(), "left": self.left,
                "extras": dict(self.extras)}


class Shops:
    def __init__(self, trade) -> None:
        self.trade, self.world = trade, trade.world
        self.kinds: dict[int, str] = {}                  # shopkeeper -> another shop than his usual one
        self._stock: dict = {}                           # (shopkeeper, shop) -> (day, [(group, [Row])])
        self._zones = None                               # the map of areas, read when the first shop is stocked
        self._at: dict[int, str | None] = {}             # shopkeeper of an outpost -> the shop of that outpost
        self.sold: deque = deque(maxlen=KEPT)            # (item, how many, coins), oldest first
        self.sold_gear: deque = deque(maxlen=KEPT)       # and beside each the records of the special ones (gear.py)
        # For the save (dump, load): a shopkeeper is known by what he is and where he stands, never by his thing's number.
        # Seconds of the shop day that were over at habitat.now 0. A new world of ALTA_DAYNIGHT begins before 0 (8:18): its first shop
        # day begins with it, else the shelves would be filled again after three minutes.
        self.day_began = max(0.0, -habitat.now(self.world))
        self.all_night: set[int] = set()                 # shopkeepers who sell by night too (wanderers.py)
        self.first_tier: set = set()                     # ("key@x,y", shop) whose goods are of tier 1 (trading.py)
        self._who: dict[int, str] = {}                   # shopkeeper -> "key@x,y", also after his thing is gone
        self._saved: dict[str, dict] = {}                # "key@x,y" -> what the file holds for one who was not asked yet

    # -- who and what --
    def keeper(self, number: int) -> str | None:
        """The shop of this thing of the world, None when it has none."""
        from . import people, spawns
        thing = self.world.things.get(number)
        if thing is None or thing.key not in spawns.RECIPES or people.kind_of(thing.key) != "vendor":
            return None
        from . import stagecoach
        if stagecoach.is_driver(self.world, number):     # ALTA_STAGECOACH: he looks like one and sells nothing
            return None
        name = people.name_of(thing.key)
        if self._saved and number not in self._who:      # the file may say that he has another shop than his usual one
            self._known(number)
        shop = self.kinds.get(number) or (self._of_outpost(number, thing) if name == "vendor_outpost" else None) or SHOP_OF.get(name)
        return shop if shop in data()["shops"] else None

    def _of_outpost(self, number: int, thing) -> str | None:
        """The shop of the outpost this keeper stands at ("gun store" -> "gun_store"); None when the outposts are not
        known (no ALTA_OUTPOSTS) or none is near: he then has the general store."""
        if number not in self._at:
            self._at[number] = None
            posts = getattr(self.world, "outposts", None)
            try:
                place = posts.nearest(*thing.place[:2]) if posts is not None else None
                if place is not None and math.dist(place.at[:2], thing.place[:2]) <= max(AT_OUTPOST, getattr(place, "reach", 0.0)):
                    self._at[number] = place.shop.strip().lower().replace(" ", "_") or None
            except Exception as ex:  # noqa: BLE001 - whatever is wrong with the outposts: the general store
                log.warning("[SHOP] the outpost of entity %d is not known: %s: %s", number, type(ex).__name__, ex)
        shop = self._at[number]
        return shop if shop in data()["shops"] else None

    def near(self) -> int | None:
        return self.trade.in_front([n for n in self.world.things if self.keeper(n)], REACH)

    def closed(self, number: int) -> str | None:
        """Why this one sells nothing now, or None. READ, DR_WorldVendor state 4: a shopkeeper is there by day; only the wandering one
        has AvailableAtNight."""
        thing = self.world.things.get(number)
        if thing is None or number in self.all_night or people_name(thing.key) in OPEN_AT_NIGHT or not habitat.sky(habitat.now(self.world)).night:
            return None
        return f"the shop is closed, it opens at sunrise in {habitat.minutes_left(habitat.now(self.world))}"

    def _here(self) -> int:
        self.trade.awake()
        number = self.near()
        if number is None:
            raise Refused("there is no shopkeeper in front of you")
        if (why := self.closed(number)):
            raise Refused(why)
        return number

    def stock(self, number: int) -> list:
        """[(group, [Row])] of this shopkeeper today."""
        shop, day = self.keeper(number), self.today()
        have = self._stock.get((number, shop))
        tier = self.tier(number)
        if have is None and self._saved:                 # what the file kept of his shelves: bought out stays bought out
            have = self._from_saved(number, shop)
            if have is not None:
                self._stock[number, shop] = have
        if have is None:
            have = self._stock[number, shop] = (day, [(g, self._fill(g, tier)) for g in data()["shops"][shop]["groups"]])
            self._mark_first(number, shop, tier)
            log.info("[SHOP] %s of entity %d is stocked: %s", shop, number, {g["title"]: len(rows) for g, rows in have[1]})
        elif self._mark_first(number, shop, tier):       # ALTA_SHOP_RULES was switched: what never runs out is of the other tier
            have = self._stock[number, shop] = (day, [(g, self._fill(g, tier)) for g, _ in have[1]])
        elif have[0] != day and not (shop in NEVER_FILLED and game_numbers.on("wandering_stock")):     # a new day: only what runs out is new
            have = self._stock[number, shop] = (day, [(g, self._fill(g, tier) if g["limited"] else rows) for g, rows in have[1]])
        from . import learning                           # ALTA_LEARN: the plans of tier 1 and 2 are in every such shop; nothing without it
        for group, rows in have[1]:
            learning.first_plans(group, rows, lambda key: Row(key, None, group.get("takes") or ()))
        return have[1]

    def _mark_first(self, number: int, shop: str, tier: int) -> bool:
        """Notes whether this shop has goods of the first tier. -> it was the other way round before."""
        from . import trading
        if not self.first_tier and not trading.on("tier"):
            return False
        who, first = self._known(number), tier == 1
        if who is None or ((who, shop) in self.first_tier) == first:
            return False
        (self.first_tier.add if first else self.first_tier.discard)((who, shop))
        return True

    # -- saving: the stock is the WORLD's (world start split, step 5c), what was sold for buying back the CHARACTER's --
    def today(self) -> int:
        """The number of the shop day. It goes on over a join and a restart: the file keeps how far into the day it was.
        ALTA_GAME_NUMBERS=shop_midnight: the game's own day, which changes at midnight (READ DR_Component_Vendor state 10)."""
        if game_numbers.on("shop_midnight"):
            from . import daynight
            return daynight.hour_of(habitat.now(self.world))[1]
        return int((habitat.now(self.world) + self.day_began) // DAY)

    def _known(self, number: int) -> str | None:
        """"key@x,y" of this shopkeeper; and what the file says of him other than his shelves is taken over."""
        who = self._who.get(number)
        thing = self.world.things.get(number)
        if who is None and thing is not None:
            who = self._who[number] = f"{thing.key}@{round(thing.place[0])},{round(thing.place[1])}"
            shop = (self._saved.get(who) or {}).get("shop")
            if shop in data()["shops"] and number not in self.kinds:
                self.kinds[number] = shop
        return who

    def _from_saved(self, number: int, shop: str) -> tuple | None:
        """(day, [(group, [Row])]) as the file has it for this shopkeeper and shop; None: nothing, or it no longer fits the
        shop's shelves (then they are filled anew). A thing the server does not sell any more is left out."""
        entry = self._saved.get(self._known(number) or "")
        saved = entry["stocks"].pop(shop, None) if entry else None
        if saved is None:
            return None
        try:
            day, shelves = saved
            groups = data()["shops"][shop]["groups"]
            if [g["title"] for g in groups] != [title for title, _ in shelves]:
                return None
            out = []
            for group, (_title, rows) in zip(groups, shelves):
                takes = group.get("takes") or ()
                out.append((group, [Row(str(k), None if left is None else float(left), takes, extras if isinstance(extras, dict) else None)
                                    for k, left, extras in rows if k in data()["prices"] and k in inventory.ITEMS]))
            return int(day), out
        except Exception as ex:  # noqa: BLE001 - then the shelves are filled anew
            log.warning("[SHOP] the saved shelves of %s are not read: %s: %s", shop, type(ex).__name__, ex)
            return None

    def dump(self) -> dict:
        """{"day_seconds": how far into the shop day it is, "keepers": {"key@x,y": {"shop": another shop than his usual
        one or None, "stocks": {shop: {"days_ago": the day it was filled, counted back from today, "groups": [[title,
        [[item, left or None, extras]]]]}}}}}. No thing's number and no time of the clock."""
        today = self.today()
        keepers: dict[str, dict] = {}
        for who, entry in self._saved.items():           # shopkeepers nobody asked in this game: as the file had them
            keepers[who] = {"shop": entry.get("shop"), "stocks": {
                shop: {"days_ago": today - day, "groups": shelves} for shop, (day, shelves) in entry["stocks"].items()}}
        for (number, shop), (day, shelves) in self._stock.items():
            who = self._known(number)
            if who is None:
                continue
            row = keepers.setdefault(who, {"shop": None, "stocks": {}})
            row["stocks"][shop] = {"days_ago": today - day, "groups": [
                [group["title"], [[r.key, r.left, dict(r.extras)] for r in rows]] for group, rows in shelves]}
        for number, shop in self.kinds.items():
            who = self._known(number)
            if who is not None:
                keepers.setdefault(who, {"shop": None, "stocks": {}})["shop"] = shop
        return {"version": 1, "day_seconds": round((habitat.now(self.world) + self.day_began) % DAY, 1), "keepers": keepers,
                **({"first_tier": sorted(map(list, self.first_tier))} if self.first_tier else {})}

    def load(self, saved) -> None:
        """What dump() gave. A shopkeeper's rows wait until he is asked (he may not stand yet)."""
        if not isinstance(saved, dict) or not isinstance(saved.get("keepers") or {}, dict):
            raise ValueError("no shopkeepers")
        seconds = float(saved.get("day_seconds") or 0.0)
        self.day_began = (seconds if 0.0 <= seconds < DAY else 0.0) - habitat.now(self.world)
        today, kept = self.today(), {}
        for who, entry in (saved.get("keepers") or {}).items():
            if not isinstance(entry, dict):
                continue
            stocks = {}
            for shop, row in (entry.get("stocks") or {}).items():
                if isinstance(row, dict) and isinstance(row.get("groups"), list):
                    stocks[str(shop)] = (today - int(row.get("days_ago") or 0), row["groups"])
            kept[str(who)] = {"shop": entry.get("shop"), "stocks": stocks}
        self._saved, self._who = kept, {}
        self.first_tier = {(str(who), str(shop)) for who, shop in saved.get("first_tier") or ()}

    def dump_sold(self) -> dict:
        from . import shop_sale                          # with its switches also what a thing had with it, in a form of its own
        made = {"sold": [[key, count, coins] for key, count, coins in self.sold]}
        if not shop_sale.rules() and any(self.sold_gear):
            made["gear"] = [list(rows) for rows in self.sold_gear]
        return shop_sale.dump(self, made)

    def load_sold(self, saved) -> None:
        rows = saved.get("sold") if isinstance(saved, dict) else None
        if not isinstance(rows, list):
            raise ValueError("no list of sold things")
        from . import gear, shop_sale
        kept = saved.get("gear") if isinstance(saved.get("gear"), list) and len(saved["gear"]) == len(rows) else [[]] * len(rows)
        more = saved.get("more")
        if isinstance(more, list) and len(more) == len(rows):      # shop_sale.py wrote it. Its switches may be off now: then only what
            pairs = [(r, m if isinstance(m, dict) else {}) for r, m in zip(rows, more)]      # was paid in coins is known here
            pairs = [(r, m) for r, m in pairs if not (m.get("pay") or m.get("money"))]
            rows, kept = [r for r, _ in pairs], [[[r[0], m["gear"]]] if m.get("gear") else [] for r, m in pairs]
        good = [((str(k), float(n), float(c)), gear.rows_of(rec)) for (k, n, c), rec in zip(rows, kept)
                if k in data()["prices"] and float(n) > 0]
        self.sold = deque((row for row, _ in good), maxlen=KEPT)
        self.sold_gear = deque((rec for _, rec in good), maxlen=KEPT)
        shop_sale.load(self, saved)

    def tier(self, number: int) -> int:
        """How good the goods are: by the area the shopkeeper stands in, as in the game, but never the first tier: there a gun store
        has no ammunition at all (READ), and here it may be the only shop near the start."""
        if self._zones is None:
            from . import zones
            self._zones = zones.Zones.load(self.world.start or self.world.player.position) or ()
        area = self._zones.facts(*self.world.things[number].place[:2]) if self._zones else {}
        from . import trading                            # ALTA_SHOP_RULES: the General Store has a first tier
        return trading.tier_of(self.keeper(number), area.get("tier", 0), LEAST_TIER)

    def _fill(self, group: dict, tier: int) -> list[Row]:
        from . import loot
        out: dict[str, float] = {}
        extras: dict[str, dict] = {}
        for table in group["tables"]:
            held, more = loot.merged(loot.roll_full(table, self.trade.rng, tier))      # the same dice as loot.roll
            for key, n in held.items():
                if key in data()["prices"] and key in inventory.ITEMS:
                    out[key] = out.get(key, 0) + n
                    if key in more:
                        extras.setdefault(key, more[key])
        takes = group.get("takes") or ()
        return [Row(k, n if group["limited"] else None, takes, extras.get(k)) for k, n in out.items()]

    def rows(self, number: int) -> list[Row]:
        return [row for _, rows in self.stock(number) for row in rows]

    def groups(self, number: int) -> list[dict]:
        """The shelves as the game's window groups them, in the game's order (READ STU_VendorListCollection.VendorLists):
        [{"title": "Limited Time Only!", "id": the list's number in the game's dictionary or None, "limited": it runs
        out, "own": rolled for this player alone ("Just For You!"), "takes": items it is paid with, "first": the number
        of its first row on the shelf (from 1, as /buy counts), "rows": [Row.facts()]}]. Empty groups are there too."""
        out, at = [], 0
        for group, part in self.stock(number):
            out.append({"title": group["title"], "id": group.get("id"), "limited": bool(group["limited"]),
                        "own": bool(group.get("own")), "takes": list(group.get("takes") or ()), "first": at + 1,
                        "rows": [row.facts(at + k + 1) for k, row in enumerate(part)]})
            at += len(part)
        return out

    # -- what the player reads --
    def title(self, number: int) -> str:
        return data()["shops"][self.keeper(number)]["title"]

    def greeting(self, number: int) -> str:
        return f"{self.title(number)}: press F"

    def shelves(self, number: int, text: str = "") -> str:
        """The groups, or the rows of the one that `text` names; a small shop shows everything."""
        stock, text, at = self.stock(number), text.strip().lower(), 0
        rows, groups = [], []
        for group, part in stock:
            if part:
                groups.append(f"{group['title']} {at + 1}-{at + len(part)}")
            if (not text and len(self.rows(number)) <= FEW) or (text and (text in group["title"].lower() or text == "all")):
                rows += [row.text(at + k + 1) for k, row in enumerate(part)]
            elif text:
                rows += [row.text(at + k + 1) for k, row in enumerate(part) if text in name_of(row.key).lower()]
            at += len(part)
        if text and not rows:
            raise Refused(f"{self.title(number)} has no {text!r}")
        if rows:
            return f"{self.title(number)}: " + "; ".join(rows) + "\n/buy 3 buys, /sell stone 20 sells."
        return f"{self.title(number)}: {', '.join(groups)}.\n/shop {next(g['title'] for g, part in stock if part).lower().rstrip('!')} shows a part, /buy 3 buys, /sell sells."

    def turn_into(self, text: str) -> str | None:
        """"gun store": the outpost's keeper has that shop from now on. None: the text names no shop."""
        from . import people
        shop = next((s for s in OUTPOST if text.strip().lower() in (s.replace("_", " "), s)), None)
        if shop is None:
            return None
        number = self._here()
        if people.name_of(self.world.things[number].key) != "vendor_outpost":
            raise Refused("only an outpost's shopkeeper can have another shop")
        self.kinds[number] = shop
        return self.shelves(number)

    def look(self, text: str) -> str:
        return self.turn_into(text) or self.shelves(self._here(), text)

    # -- buying and selling --
    def _pay_items(self, key: str, count: float) -> dict:
        """Takes `count` of an item out of the backpack as the price. -> {slot: (thing, item, how many)} to give it back."""
        from .trade import have, plan
        bag = self.trade.bag
        take, short = plan(bag, [[key, count]])
        if short:
            raise Refused(f"that costs {pieces(count, key)} and you have {pieces(have(bag, key), key)}")
        before = {slot: bag.slots[slot] for slot in take}
        locked = {slot for slot in take if slot in bag.locked}
        from . import extra_count                        # ALTA_CARRY=bag. Else {}
        pouch = extra_count.before(bag, take)
        take_out(bag, take)
        self.trade.changed()
        return {"slots": before, "locked": locked, "pouch": pouch}

    def _unpay_items(self, taken: dict) -> None:
        bag = self.trade.bag
        bag.slots.update(taken["slots"])
        bag.locked |= taken["locked"]
        from . import extra_count
        extra_count.undo(bag, taken.get("pouch") or {})
        self.trade.changed()

    def _pay(self, amount: float, money: str) -> None:
        from .purse import CURRENCY
        purse = self.trade.purse()
        there = purse.amounts.get(CURRENCY[money], 0.0)
        if there + 1e-6 < amount:
            raise Refused(f"that costs {money_text(amount, money)} and you have {money_text(there, money)}")
        purse.amounts[CURRENCY[money]] = round(max(0.0, there - amount), 2)
        self.trade.changed()

    def _earn(self, amount: float, money: str) -> None:
        from .purse import CURRENCY
        purse = self.trade.purse()
        purse.amounts[CURRENCY[money]] = round(purse.amounts.get(CURRENCY[money], 0.0) + amount, 2)
        self.trade.changed()

    def buy(self, text: str, portions: int = 1) -> str:
        """By its number on the shelf or its name."""
        rows = self.rows(self._here())
        if text.strip().isdigit():
            if not 1 <= int(text) <= len(rows):
                raise Refused(f"the shop has no number {int(text)}, only 1 to {len(rows)}")
            row = rows[int(text) - 1]
        else:
            key = find(text, dict.fromkeys(r.key for r in rows))
            row = next((r for r in rows if r.key == key and r.left != 0), next(r for r in rows if r.key == key))
        if portions < 1:
            raise Refused("buy at least one")
        from . import trading                            # ALTA_SHOP_RULES: 20 at once
        if (why := trading.too_many(row, portions)):
            raise Refused(why)
        if row.left is not None and row.left < portions:
            raise Refused(f"{name_of(row.key)} is sold out" if not row.left else f"only {row.left:g} of them are left")
        cost, count = round(row.price * portions, 2), row.pieces * portions
        taken = self._pay_items(row.pay[0], row.pay[1] * portions) if row.pay else self._pay(cost, row.money)
        giver = self.trade.giver
        before = len(getattr(giver, "waiting", ()))
        try:
            said = self.trade.hand_over({row.key: count}, keep=True)
        except Refused:
            if row.pay:
                self._unpay_items(taken)
            else:
                self._earn(cost, row.money)
            raise
        if row.extras:                                   # what the game sells worn is worn (needs ALTA_DURABILITY)
            from . import loot
            loot.apply_extras(self.world, [w[0] for w in list(getattr(giver, "waiting", ()))[before:]], row.key, row.extras)
        from . import shop_sale                          # ALTA_SHOP_SELLBACK: the full price back for half an hour
        shop_sale.bought(self, [w[0] for w in list(getattr(giver, "waiting", ()))[before:]], row)
        if row.left is not None:
            row.left -= portions
        paid = row.cost_text(portions)
        log.info("[SHOP] bought %g %s for %s", count, row.key, paid)
        events.tell("buy", item=row.key, count=count, price=0.0 if row.pay else cost)    # money spent; none when paid in fish heads
        return f"Bought {pieces(count, row.key)} for {paid}." + (f" {said}" if said else "")

    def offer(self) -> str:
        """What the shop would pay for the things in the backpack."""
        self._here()
        bag, sums = self.trade.bag, {}
        for slot, (_, key, count) in bag.slots.items():
            if slot not in bag.locked and data()["prices"].get(key, {}).get("sell"):
                sums[key] = sums.get(key, 0) + count
        from . import extra_count
        for key in dict.fromkeys(row[1] for _, row in extra_count.rows(bag)):
            if data()["prices"].get(key, {}).get("sell") and (n := sum(n for _, n in extra_count.plain(bag, key))):
                sums[key] = sums.get(key, 0) + n
        if not sums:
            return "Nothing in your backpack is worth something here."
        return "They would pay: " + "; ".join(f"{pieces(n, k)} {money_text(round(n * data()['prices'][k]['sell'], 2), 'coins')}"
                                              for k, n in sums.items()) + "\n/sell stone 20 sells, /buyback gets the last one back."

    def pays(self, key: str, count: float) -> tuple[float, dict]:
        """(what they pay for so many of the backpack, {slot: how many} that would go): a better thing is worth more (gear.py)."""
        from . import gear
        bag, take, left, sum_ = self.trade.bag, {}, count, 0.0
        each = data()["prices"].get(key, {}).get("sell") or 0.0
        held = set(bag.in_hands()) if callable(getattr(bag, "in_hands", None)) else set()
        free = {slot: s for slot, s in bag.slots.items() if slot not in bag.locked and s[1] == key}
        for slot, s in sorted(free.items(), key=lambda x: (x[1][0] in held, gear.worth(x[1][0], key), x[1][2])):
            if left > 0:                                 # what is in the hand goes last, and the plain ones before the good ones
                take[slot] = min(left, s[2])
                left -= take[slot]
                sum_ += take[slot] * gear.worth(s[0], key)
        if left > 0:
            from . import extra_count                    # ALTA_CARRY=bag: then out of the worn extra bag. Else []
            for slot, there in extra_count.plain(bag, key):
                if left > 0:
                    if not isinstance(take, extra_count.Take):
                        take = extra_count.Take(take)
                    take.pouch[slot] = min(left, there)
                    left -= take.pouch[slot]
                    sum_ += take.pouch[slot]
        return round(each * (count if sum_ == count else sum_), 2), take

    def sell(self, text: str, count: float | None = None) -> str:
        """`count` None: all of them. What the player locked stays: ours, the game's own rule does not ask for the lock (READ)."""
        self._here()
        bag = self.trade.bag
        self.trade.purse()                               # refuses before anything is taken
        free = {slot: s for slot, s in bag.slots.items() if slot not in bag.locked}
        from . import extra_count
        more = {row[1] for _, row in extra_count.rows(bag)}
        key = find(text, dict.fromkeys([s[1] for s in free.values()] + sorted(more)))
        each = data()["prices"].get(key, {}).get("sell") or 0.0
        if each <= 0:
            raise Refused(f"nobody pays for {name_of(key)}")
        there = sum(s[2] for s in free.values() if s[1] == key) + sum(n for _, n in extra_count.plain(bag, key))
        count = there if count is None else count
        if not 0 < count <= there:
            raise Refused(f"you have {pieces(there, key)} to sell")
        got, take = self.pays(key, count)
        from . import shop_sale                          # ALTA_SHOP_WINDOW=sell, ALTA_SHOP_BUYBACK, ALTA_SHOP_SELLBACK: the game's rules
        if shop_sale.rules():
            return shop_sale.sell_taken(self, key, take)
        if got <= 0:
            raise Refused(f"{pieces(count, key)} are worth less than a hundredth of a coin")
        from . import gear
        kept = gear.taken(bag, take)
        take_out(bag, take)
        self._earn(got, "coins")
        self.sold.append((key, count, got))
        self.sold_gear.append(kept)
        events.tell("sell", item=key, count=count, price=got)
        log.info("[SHOP] sold %g %s for %g coins", count, key, got)
        return f"Sold {pieces(count, key)} for {money_text(got, 'coins')}."

    def sell_slot(self, bag, slot: int, keeper: int | None = None) -> str:
        """A right click on a stack beside the open shop (shop_window.Window.sell)."""
        from . import shop_sale
        return shop_sale.sell_slot(self, bag, slot, keeper)

    def buyback(self) -> str:
        from . import shop_sale
        if shop_sale.rules():
            return shop_sale.buyback(self)
        self._here()
        if not self.sold:
            raise Refused("you have sold nothing here")
        key, count, paid = self.sold[-1]
        self._pay(paid, "coins")
        self.sold.pop()
        kept = self.sold_gear.pop() if self.sold_gear else []
        from . import gear
        there = gear.before(self.trade)
        said = self.trade.hand_over({key: count})
        gear.returned(self.trade, there, kept)
        return f"{pieces(count, key)} is yours again for {money_text(paid, 'coins')}." + (f" {said}" if said else "")
