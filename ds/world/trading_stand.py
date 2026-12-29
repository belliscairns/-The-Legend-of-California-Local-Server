"""The trading post sells for the player: a stand-in for a feature that needs other players (swarm 13, round 2, worker 5).

  ALTA_TRADING_POST=1     F at the Trading Post one has built opens a list: up to 6 offers of things out of the backpack, for coins. An INVENTED
                          trader passes by now and then and buys one; the coins wait at the post. Needs ALTA_TRADE, ALTA_BUILDING and
                          ALTA_WINDOW_PAGES (with ALTA_SHOP_WINDOW). Rules only: a page of the list window that was SEEN. Off: nothing

READ (DR_Component_TradingPost): six offers at most (MaxOrders), a storage of its own, a wallet for the profit, both saved.
In the game other players' companies are the buyers and an offer is barter, thing for thing. OURS, all of the rest: the trader, that he pays coins
only, the three prices (what the shops pay, one and a half times that, twice that) and how likely each is bought when he comes (always, 1 in 2,
1 in 5), that he comes every 20 to 40 minutes of play while a post stands. Only what stacks and what somebody pays for can be offered, and
nothing lawless. An offer keeps its goods: they leave the backpack when it is made and come back when it is taken back.
A post that is taken down loses nothing: the offers and the coins wait until one stands again. Saved with the character, as the backpack is."""
from __future__ import annotations

import logging
import math
import random

from . import regular, shop_pages
from .. import switches
from .trade import Refused, name_of, pieces, take_out

log = logging.getLogger("ds.trading_stand")

SWITCH, PART, POST = "ALTA_TRADING_POST", "trading_post", "building_trading_post"
MOST = 6                                                 # READ
PRICES = (("the shops' price", 1.0, 1.0), ("half as much again", 1.5, 0.5), ("twice as much", 2.0, 0.2))      # OURS: words, factor, chance
AGAIN = (1200.0, 2400.0)                                 # OURS: seconds of play
AMOUNTS = (5, 10, 20, 50)


class Stand:
    """One for each join."""

    def __init__(self, server, rng: random.Random | None = None) -> None:
        self.server, self.world, self.trade = server, server.world, server.trade
        self.rng = rng or random.Random()
        self.offers: list = []                           # [item, how many, which of PRICES]
        self.profit = 0.0
        self.wait = self.rng.uniform(*AGAIN)             # seconds until the trader comes
        self._clock: float | None = None

    # -- what an offer is --
    def price(self, key: str, count: float, step: int) -> float:
        from .trade import data
        return round(float((data()["prices"].get(key) or {}).get("sell") or 0.0) * count * PRICES[step][1], 2)

    def goods(self) -> dict:
        """{item: how many} of the backpack that can be offered."""
        from . import lawless_marks
        from .storage import _stack
        out = {}
        for key, count in shop_pages._free(self.trade.bag).items():
            count = math.floor(lawless_marks.clean(key, count))
            if count >= 1 and _stack(key) > 1 and self.price(key, count, 0) > 0:
                out[key] = count
        return out

    def offer(self, key: str, count: float, step: int) -> str:
        if len(self.offers) >= MOST:
            raise Refused(f"there are {MOST} offers already")
        count = math.floor(count)
        if not 1 <= count <= self.goods().get(key, 0) or self.price(key, count, step) <= 0:
            raise Refused(f"you do not have so many {name_of(key)} to offer")
        bag, take, left = self.trade.bag, {}, count
        held, locked = shop_pages._in_hands(bag), set(getattr(bag, "locked", ()) or ())
        for slot, (entity, k, n) in sorted(bag.slots.items(), key=lambda s: (s[1][2], s[0])):
            if k == key and left > 0 and entity not in held and slot not in locked:
                take[slot] = min(left, n)
                left -= take[slot]
        take_out(bag, take)
        from . import lawless_marks
        lawless_marks.clean_went()
        self.offers.append([key, count, step])
        self.trade.changed()
        log.info("[TRADING POST] offered: %d %s at step %d", count, key, step)
        return f"Offered: {pieces(count, key)}."

    def back(self, row: list) -> str:
        at = next((n for n, one in enumerate(self.offers) if one is row), None)
        if at is None:
            raise Refused("that offer is not there any more")
        left = self.trade.hand_over({row[0]: row[1]}, keep=True)       # raises when it can lie neither here nor at the feet: still offered
        del self.offers[at]
        self.trade.changed()
        return f"Taken back: {pieces(row[1], row[0])}." + (f" {left}" if left else "")

    def cash_in(self) -> str:
        if self.profit <= 0:
            raise Refused("no coins wait here")
        self.trade.purse()                               # refuses before anything is taken (no money: ALTA_MONEY)
        paid, self.profit = self.profit, 0.0
        self.trade.shops._earn(paid, "coins")
        return f"{paid:,.2f} coins are yours."

    # -- the trader --
    def stands(self) -> bool:
        return any(key == POST and number in self.world.things for number, key in self.trade.placing.up.items())

    def step(self, clock: float, _x: float, _y: float) -> None:
        before, self._clock = self._clock, clock
        if before is None or not self.offers or not self.stands():
            return
        self.wait -= max(0.0, clock - before)
        if self.wait <= 0:
            self.wait = self.rng.uniform(*AGAIN)
            self.come()

    def come(self) -> bool:
        """The trader is there: he looks at the offers in an order of his own and buys the first that he likes."""
        for row in self.rng.sample(self.offers, len(self.offers)):
            if self.rng.random() < PRICES[row[2]][2]:
                paid = self.price(*row)
                self.offers = [one for one in self.offers if one is not row]
                self.profit = round(self.profit + paid, 2)
                log.info("[TRADING POST] bought: %d %s for %g coins", row[1], row[0], paid)
                from . import red_message
                red_message.say(f"Your trading post sold {pieces(row[1], row[0])}")
                return True
        log.info("[TRADING POST] the trader bought nothing")
        return False

    # -- saving --
    def dump(self) -> dict:
        return {"offers": [list(row) for row in self.offers], "profit": self.profit, "wait": round(self.wait, 1)}

    def load(self, saved) -> None:
        saved = saved if isinstance(saved, dict) else {}
        number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)  # noqa: E731
        self.offers = [[row[0], int(row[1]), int(row[2])] for row in saved.get("offers") or ()
                       if isinstance(row, (list, tuple)) and len(row) == 3 and isinstance(row[0], str) and number(row[1]) and row[1] >= 1
                       and number(row[2]) and 0 <= row[2] < len(PRICES)]
        self.profit = max(0.0, float(saved["profit"])) if number(saved.get("profit")) else 0.0
        if number(saved.get("wait")):
            self.wait = min(max(0.0, float(saved["wait"])), AGAIN[1])


# --- its pages ----------------------------------------------------------------------------------------------------------
class Offers(shop_pages.Page):
    hint = "Right click: take an offer back"

    def __init__(self, window, number: int, stand: Stand) -> None:
        super().__init__(window, number)
        self.stand = stand

    def title(self) -> str:
        return "Trading Post"

    def lines(self) -> list:
        stand = self.stand
        return [shop_pages.Line(pieces(row[1], row[0]), stand.price(*row), "coins", act=lambda row=row: stand.back(row), short=name_of(row[0]))
                for row in stand.offers] or [shop_pages.Line("You offer nothing yet")]

    def fixed(self) -> list:
        out = [shop_pages.Line("Take the coins", self.stand.profit, "coins", act=self.stand.cash_in)] if self.stand.profit > 0 else []
        if len(self.stand.offers) < MOST:
            out.append(shop_pages.Line("Offer something >", go=lambda: self.window.turn(What(self))))
        return out


class What(shop_pages.Page):
    def __init__(self, of: Offers) -> None:
        super().__init__(of.window, of.number)
        self.of = of

    def title(self) -> str:
        return "Offer what?"

    def lines(self) -> list:
        return [shop_pages.Line(f"{pieces(count, key)} >", go=lambda key=key: self.window.turn(HowMany(self.of, key)), short=f"{name_of(key)} >")
                for key, count in shop_pages._by_name(self.of.stand.goods())] or [shop_pages.Line("You have nothing somebody would buy")]

    def fixed(self) -> list:
        return [self.back("Back", self.of)]


class HowMany(shop_pages.Page):
    hint = "Right click: offer it for this price"

    def __init__(self, of: Offers, key: str) -> None:
        super().__init__(of.window, of.number)
        self.of, self.key, self.step = of, key, 0

    def title(self) -> str:
        return f"Offer {name_of(self.key)}"

    def _next(self) -> None:
        self.step = (self.step + 1) % len(PRICES)
        self.window.turn(self)

    def _offer(self, count: float) -> str:
        said = self.of.stand.offer(self.key, count, self.step)
        self.window.turn(self.of)
        return said

    def lines(self) -> list:
        stand, there = self.of.stand, self.of.stand.goods().get(self.key, 0)
        many = [n for n in (*AMOUNTS, there) if 1 <= n <= there]
        return [shop_pages.Line(pieces(n, self.key), stand.price(self.key, n, self.step), "coins", act=lambda n=n: self._offer(n), short=f"{n:g}")
                for n in dict.fromkeys(many) if stand.price(self.key, n, self.step) > 0] or [shop_pages.Line("You have none left")]

    def fixed(self) -> list:
        return [shop_pages.Line(f"Price: {PRICES[self.step][0]} >", go=self._next), self.back("Back", self.of)]


_now: Stand | None = None


def _page(window, number: int):
    """shop_pages.also: F at the post."""
    made = _now
    if made is None or window.trade is not made.trade or made.trade.placing.up.get(number) != POST:
        return None
    return Offers(window, number, made)


def joined(server) -> Stand | None:
    """HOOK ds/server.py: one of the parts by name."""
    global _now
    _now = None
    regular.stop(server.world, PART)
    if not switches.on(SWITCH):
        return None
    trade = getattr(server, "trade", None)
    if trade is None or trade.placing.building is None or not shop_pages.enabled():
        log.warning("[TRADING POST] %s needs ALTA_TRADE, ALTA_BUILDING and ALTA_WINDOW_PAGES", SWITCH)
        return None
    from . import progress_save
    _now = made = Stand(server)
    progress_save.keep(progress_save.character_register(server), PART, made.dump, made.load)
    regular.every(server.world, PART, 1.0, made.step)
    shop_pages.also(thing=_page)
    return made
