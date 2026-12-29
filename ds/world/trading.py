"""Rules of trade that were not the game's: the first tier's goods, twenty at once, the shipping bin's morning, letter boxes.

Off unless ALTA_SHOP_RULES is set (needs ALTA_TRADE). Nothing new is sent: pages of the shop's list window, letters, the red line.

  ALTA_SHOP_RULES=1       all of the parts below, or some of them by name: ALTA_SHOP_RULES=tier,many
    tier    a General Store where the danger is 1 has the goods of tier 1. Without it every shop sells tier 2 at least
    many    "Buy several at once" at a shopkeeper: a thing, then 2, 5, 10 or 20 of it. Of what never runs out one gets at most
            20 at a time, also by /buy
    sell    the page "Sell your things" names what is paid in the row's own words ("5 Wood, for 0.10 coins"). The window draws a
            price as what the player must pay, red when he has less: on a page that sells it told him the wrong thing
    bin     what lies in the shipping bin is fetched every morning and the gold comes by letter; there is no "Ship it all"
    boxes   a right click on a Polished or an Ornate Letter Box (the reward for a whole tier) gives one recipe

READ: only the General Store has tier 1 in its list of tiers (data/outposts.json, "kinds"); a gun store of tier 1 has no
  ammunition. DR_ShippingBin: when the world's morning ends every stack is sold at its own sell price and the gold is posted
  (STUI_MailCreationInfo_ShippingBin). DCR_Consumable_Challenge_RandomUncommonRecipe and _RandomRareRecipe are consumed to loot:
  one entry of AllDroppedRecipes_Qualityable, uncommon or rare.
WIKI: up to 20 at once from a list that is always in stock.
OURS: the amounts 2, 5, 10, 20; the bin is fetched at sunrise, and one sunrise that passed while the player was away counts at the
  next look (not over a restart of the server); the letter's words; the box is
  open at once (the game takes 2 seconds); the scroll has no quality, for a thing of the
  backpack carries none here."""
from __future__ import annotations

import functools
import logging
import math

from . import regular
from .. import switches

log = logging.getLogger("ds.trading")

SWITCH = "ALTA_SHOP_RULES"
PARTS = ("tier", "many", "sell", "bin", "boxes")
MOST = 20                                                # WIKI
AMOUNTS = (2, 5, 10, 20)
FROM_TIER_1 = ("general_store",)                         # READ
LETTER_BOXES = ("consumable_challenge_random_uncommon_recipe", "consumable_challenge_random_rare_recipe")
BIN_WAIT = "it is fetched every morning, the gold comes by letter"


def parts() -> frozenset:
    word = switches.text(SWITCH).strip().lower()
    if not word or not switches.is_on(word, other=True):
        return frozenset()
    if switches.is_on(word):
        return frozenset(PARTS)
    chosen = {w.strip() for w in word.replace("+", ",").split(",") if w.strip()}
    for wrong in sorted(chosen - set(PARTS)):
        log.warning("[TRADING] %s has no part %r; there are %s", SWITCH, wrong, ", ".join(PARTS))
    return frozenset(chosen & set(PARTS))


def on(part: str) -> bool:
    return part in parts()


# --- the tier of the goods ------------------------------------------------------------------------------------------------
def tier_of(shop, area: int, least: int) -> int:
    """HOOK shops.Shops.tier: the tier of this shop's goods where the danger is `area` (0: not known)."""
    if area == 1 and shop in FROM_TIER_1 and on("tier"):
        return 1
    return max(least, area)


# --- several at once ------------------------------------------------------------------------------------------------------
def too_many(row, portions: float) -> str:
    """HOOK shops.Shops.buy: why so many portions are not sold at once, or ""."""
    if row.left is None and portions > MOST and on("many"):
        return f"you get at most {MOST} at a time"
    return ""


def _cost(row, portions: float) -> dict:
    """The price of a Line: money, or in words what else it costs."""
    return {} if row.pay else {"price": round(row.price * portions, 2), "money": row.money}


@functools.lru_cache(maxsize=None)
def _pages():
    """The page classes; shop_pages imports nothing of this module, and this one is asked by shops.py very early."""
    from . import shop_pages
    from .trade import Refused, name_of, pieces

    class Many(shop_pages.Page):
        hint = "Click a thing, then choose how many"

        def title(self) -> str:
            return "Buy several at once"

        def lines(self) -> list:
            out = []
            for at, row in enumerate(self.trade.shops.rows(self.number)):
                if row.left is None or row.left >= 2:
                    words = f", {row.cost_text()}" if row.pay else ""
                    name = pieces(row.pieces, row.key) if row.pieces > 1 else name_of(row.key)
                    out.append(shop_pages.Line(f"{name}{words} >", go=lambda at=at, row=row: self.window.turn(HowMany(self, at, row)), **_cost(row, 1)))
            return out or [shop_pages.Line("There is only one of everything")]

        def fixed(self) -> list:
            return [self.back("Back to the shop", None)]

    class HowMany(shop_pages.Page):
        hint = "Right click: buy so many"

        def __init__(self, of, at: int, row) -> None:
            super().__init__(of.window, of.number)
            self.of, self.at, self.row = of, at, row

        def title(self) -> str:
            return name_of(self.row.key)

        def lines(self) -> list:
            row, out = self.row, []
            for n in AMOUNTS:
                if row.left is None or row.left >= n:
                    words = f", {row.cost_text(n)}" if row.pay else ""
                    out.append(shop_pages.Line(f"{pieces(row.pieces * n, row.key)}{words}", act=lambda n=n: self._buy(n), **_cost(row, n)))
            return out or [shop_pages.Line("Too few are left")]

        def _buy(self, n: int) -> str:
            shops = self.trade.shops
            rows = shops.rows(self.number)
            if self.at >= len(rows) or rows[self.at] is not self.row:
                raise Refused("the shelf has changed, look again")
            if shops.near() not in (None, self.number):  # as shop_window.Window.buy
                raise Refused("another shopkeeper is in front of you now, close the window and press F again")
            return shops.buy(str(self.at + 1), n)

        def fixed(self) -> list:
            return [self.back("Another thing", self.of)]

    return Many, HowMany


def at_keeper(window) -> list:
    """shop_pages.KEEPERS"""
    if not on("many"):
        return []
    from . import shop_pages
    return [shop_pages.Line("Buy several at once >", go=lambda: window.turn(_pages()[0](window, window.keeper)))]


# --- the words of the sell page -------------------------------------------------------------------------------------------
def sell_words(name: str, coins: float) -> tuple[str, float]:
    """HOOK shop_pages.Sell: (the row's name, its price)."""
    if not on("sell"):
        return name, coins
    from .shop_pages import LETTERS
    tail = f", for {coins:,.2f} coins"
    if len(name) + len(tail) > LETTERS:                  # a row is cut at its end: the name gives way, not the price
        name = name[:LETTERS - len(tail) - 2].rstrip() + ".."
    return name + tail, 0.0


# --- the shipping bin and the letter boxes --------------------------------------------------------------------------------
def waits_for_morning() -> bool:
    """HOOK storage.Storage.ship, shop_pages.Box: the bin is not sold on the spot."""
    return on("bin")


class Trading:
    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        # On the world, not here: a kept world goes on while the player is away, and the sunrise of that time still counts.
        self.world.__dict__.setdefault("_bin_day", self._day())

    def _day(self) -> int:
        """The number of the day, counted from sunrise to sunrise."""
        from . import habitat
        return math.floor((habitat.now(self.world) + habitat.FIRST) / (habitat.DAY_SECONDS + habitat.NIGHT_SECONDS))

    def step(self, clock: float, x: float, y: float) -> None:
        day, before = self._day(), self.world.__dict__["_bin_day"]
        if day == before:
            return
        later, self.world.__dict__["_bin_day"] = day > before, day       # back: a command set the clock
        if later and on("bin"):
            self.fetch()

    def fetch(self) -> float:
        """Every bin that stands is emptied of what has a price. -> the coins of the letter."""
        from . import events, storage
        from .trade import pieces
        trade = self.server.trade
        store, mail, total, words = storage.of(trade), getattr(self.server, "mail", None), 0.0, []
        if store is None:
            return 0.0
        fetched, place = [], None
        for number, key in list(trade.placing.up.items()):
            thing = self.world.things.get(number)
            if key != storage.BIN or thing is None or (box := store.box(number)) is None:
                continue
            for item, n in box.items().items():
                if store.price(item) > 0 and round(store.price(item) * n, 2) > 0:
                    fetched.append((box, item, n, round(store.price(item) * n, 2)))
                    place = thing.place
        if not fetched:
            return 0.0
        total = round(sum(coins for *_, coins in fetched), 2)
        words = ", ".join(pieces(n, item) for _, item, n, _ in fetched)
        if mail is not None:
            mail.send(self._sender(place), "Shipping Bin Received", {"money": {"coins": total}}, text=f"The gold for what was in your shipping bin: {words}.")
        else:
            trade.shops._earn(total, "coins")
        for box, item, n, coins in fetched:              # after the letter: what could not be posted stays in the bin
            box.take(item, n)
            events.tell("sell", item=item, count=n, price=coins)
        log.info("[TRADING] the shipping bin was fetched: %s for %g coins", words, total)
        from . import red_message
        red_message.say(f"The shipping bin was fetched: {total:g} coins come by mail" if mail is not None else f"The shipping bin was sold for {total:g} coins")
        return total

    def _sender(self, place) -> str:
        """READ: the letter is from the keeper of the nearest outpost; here it is the outpost's own name."""
        posts = getattr(self.world, "outposts", None)
        near = posts.nearest(*place[:2]) if posts is not None and place is not None else None
        return near.name if near is not None else "Shipping Bin"

    def open_box(self, go, bag, slot: int):
        """Around ItemMoves.use: a right click on a letter box."""
        row = bag.slots.get(slot)
        if row is None or row[1] not in LETTER_BOXES or not on("boxes"):
            return go(bag, slot)
        from . import learning, red_message
        from .item_moves import Refused
        from .trade import name_of, take_out
        if slot in getattr(bag, "locked", ()):
            raise Refused("the slot is locked")
        part, trade = learning.now() or learning.Learning(), self.server.trade
        pool = sorted(s for s in part.scrolls() if (t := learning.teacher(s)) is not None and set(t[0]) & learning.QUALITY)
        scroll, what = trade.rng.choice(pool), row[1]
        kept = bag.slots[slot]
        take_out(bag, {slot: 1})                         # first: its slot is then free for the recipe
        try:
            trade.giver.give(scroll, 1.0)
        except Exception as ex:  # noqa: BLE001 - no room, or an item that cannot be sent: the box stays
            bag.slots[slot] = kept
            raise Refused(f"the box stays closed: {ex}") from None
        log.info("[TRADING] %s had %s in it", what, scroll)
        red_message.say(f"In the box: {name_of(scroll)}")
        return f"{what} in slot {slot} was opened"


def join(server) -> Trading | None:
    """Called by progression.from_env at every join. None without the switch."""
    regular.stop(server.world, "trading")
    if not parts() or getattr(server, "trade", None) is None:
        return None
    from . import hooks, shop_pages
    made = Trading(server)
    if on("many"):
        shop_pages.also(keeper=at_keeper)
    if on("bin"):
        regular.every(server.world, "trading", 1.0, made.step)
    items = getattr(server, "item_moves", None)
    if on("boxes") and items is not None:
        # 15: after fishing (10) and the loot window's deposit (5), before the item lock's right click (20), which takes a thing
        # that has no other use
        hooks.on(items, "use").add(made.open_box, order=15, name="letter boxes", kind="around", replace=True)
    log.info("[TRADING] on: %s", ", ".join(p for p in PARTS if on(p)))
    return made
