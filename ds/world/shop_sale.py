"""Selling to a shopkeeper and buying back, by the game's rules, in the shop window (25 December 2026). NOTHING HERE WAS IN A GAME.

  ALTA_SHOP_WINDOW=sell      the game's own way (shop_window.py): the inventory beside the shop, a right click sells THAT stack. This file
                             does the sale: never a locked stack, never what is in the hand, and what was sold keeps its wear and mods.
  ALTA_SHOP_BUYBACK=1        the shelf gets a row "Buy back >": a page with the last ten things sold, any of them can be had back.
                             Sends no new form: a page like the others (shop_pages.py, SEEN run 20261224-174001).
  ALTA_SHOP_BUYBACK=group    that, and the last things sold stand under the shelf in a group of their own, "Buy back", as in the game.
                             NEW: a second group in the window's list. Where the messages have no room for it, the page alone.
  ALTA_SHOP_SELLBACK=1       what was bought is taken back for its full price within half an hour.
  ALTA_SHOP_WORDS=1          what one GETS stands in the row's name ("50 Stone, pays 1.00 coins") and no longer as a price, which the
                             game draws red; and the words over the rows say what the button BUY does there. No new form.
Needs ALTA_TRADE and ALTA_MONEY; the pages need ALTA_WINDOW_PAGES. All off: every byte and every rule is as before.

WHAT THE GAME DOES (READ, emulator_out/swarm4/game-side/reader/out/):
- DR_Component_Vendor, SellItem (Proxy7): one slot, the whole stack. The money is the thing's own GetSellCost. The stack goes into the seller's
  own box at this keeper (DR_BuybackContainer, NumMaxItemsBeforeDestroy 10). The soft lock is not asked for: that a locked thing is
  never sold is OURS.
- DR_Component_Vendorable, GetSellCost: who bought the thing gets the same cost back, in the same money or the same item, while SellbackInfo
  is there: SellbackDuration 1800 s. Else a fifth. BuyItem sets SellbackInfo only on a "bespoke" thing: one that does not stack
  (DR_Component_Item states 14 to 16: MaxStackCount > 1 or ForceFungible is "fungible").
- GetBuyCost with isBuyback: what one was paid for it. (Read to the letter the full price is asked only while the half hour runs, and a
  fifth afterwards: a way to make money. OURS: always what was paid.)
- DR_Lib_Vendor, Proxy0 state 6: the group stands last in the list (SlotOrder 999) and has the same widgets as the others,
  WBP_VendorList_Group and WBP_VendorList_Row. Its own rows are the part RootScript_EachBuyback. NOT BUILT that way: that part has no
  number in the game's dictionary, and it asks a sold THING for its name and price, which would have to stay in the game.
OURS as well: the ten are one list for all keepers (shops.py, as before); what has wear or mods is not laid on the ground when
the backpack is full, the buying back is refused instead (a sack knows neither).

THE GROUP. A second copy of script 2560 under 3800 and rows 1278 under it: the scripts, members and bits of the first group (SEEN).
New is only: two copies in 3800's "for each index" (mail_window.index_copies; READ, never SEEN with two), two records in its list, member 8
of the record, DisplayIndex, a Number (READ all_STU.txt, STU_VendorList_GroupResult), member 3 of 2560, idx, a Number, and member 14 of
3800, SelectedGroupIdx (both layouts recorded). The extra parts are on the body only while the shelf is open and something was
sold (as the box panel's is, loot_panel.py; SEEN for red_message.py): nothing of it goes out at a join.

Numbers: script instances 21080 (the group) and 21081 to 21083 (its rows) on the body. The texts take those of shop_window.py."""
from __future__ import annotations

import logging

from . import shop_pages
from .. import switches
from .shop_pages import Line, Page

log = logging.getLogger("ds.shop_sale")

BUYBACK, SELLBACK, WORDS = "ALTA_SHOP_BUYBACK", "ALTA_SHOP_SELLBACK", "ALTA_SHOP_WORDS"
HALF_HOUR = 1800.0                                       # READ: SellbackDuration
MOST = 10                                                # READ: NumMaxItemsBeforeDestroy (shops.KEPT)
FUNGIBLE = "consumable_random_weapon_mod_"               # READ: ForceFungible on DCR_Consumable_RandomWeaponMod_Base
TITLE = "Buy back"
BACK, BACK_ROWS = "back", "back_rows"                    # names in shop_window._parts
GROUP_ROWS = 3                                           # rows of the group: the last two or three things, or two and "All you sold >"
SHELF_ROWS = 5                                           # the shelf keeps at least so many rows, else there is no group
PARTS_FIRST = 21080                                      # the group's instance on the body, its rows follow
DISPLAY_INDEX, LAST = 8, 999.0                           # of the group's record; READ: SlotOrder 999


# --- the switches ---------------------------------------------------------------------------------------------------
def buyback_on() -> bool:
    return switches.on(BUYBACK, other=True)


def grouped() -> bool:
    from . import shop_groups
    return switches.text(BUYBACK).strip().lower() == "group" and not shop_groups.on()     # with that one: the page alone


def sellback_on() -> bool:
    return switches.on(SELLBACK)


def words_on() -> bool:
    return switches.on(WORDS)


def mouse_sells() -> bool:
    from . import shop_window
    return shop_window.has("sell")


def rules() -> bool:
    """This file does the sales and the buying back; else shops.py does them as before."""
    return buyback_on() or sellback_on() or mouse_sells()


# --- one sale -------------------------------------------------------------------------------------------------------
class Sale(tuple):
    """(item, how many, what was paid), as shops.py always kept it, and `more`, only what is not the usual:
    "money" ("cash" when it was no coins), "pay" [item, how many] paid in place of money, "wear" [now, life], "mods" [...],
    "lawless" how many, "fresh" [price, money, pay, the clock until which the full price is paid]."""

    def __new__(cls, key: str, count: float, paid: float, more: dict | None = None):
        made = super().__new__(cls, (key, count, paid))
        made.more = dict(more or {})
        return made


def _more(sale) -> dict:
    return getattr(sale, "more", None) or {}


def paid_text(sale) -> str:
    from .shops import money_text
    from .trade import pieces
    more = _more(sale)
    if more.get("pay"):
        return pieces(more["pay"][1], more["pay"][0])
    return money_text(sale[2], more.get("money", "coins"))


def single(key: str) -> bool:
    """A "bespoke" thing: it does not stack."""
    from .item_moves import most
    return most(key) == 1 and not key.startswith(FUNGIBLE)


# --- the full price for half an hour ---------------------------------------------------------------------------------
def _fresh(shops) -> dict:
    """{thing: (item, price, money, pay, until)} of what was bought a short time ago."""
    if not hasattr(shops, "fresh"):
        shops.fresh = {}
    return shops.fresh


def bought(shops, things, row) -> None:
    """HOOK shops.Shops.buy: `things` are the new items of one purchase, `row` the shelf's row."""
    if not sellback_on() or not single(row.key):
        return
    book, now = _fresh(shops), shops.world.clock
    for thing in [t for t, r in book.items() if r[4] <= now]:
        del book[thing]
    for thing in things:                                 # one piece each: BuyCost is that of one
        book[thing] = (row.key, float(row.price), row.money, list(row.pay) if row.pay else None, now + HALF_HOUR)


def fresh_of(shops, thing: int, key: str) -> tuple | None:
    row = _fresh(shops).get(thing) if sellback_on() else None
    return row if row is not None and row[0] == key and row[4] > shops.world.clock else None


def _worth(shops, thing: int, key: str, count: float) -> tuple[float, dict]:
    """(what is paid for it, what a Sale must know of the kind of money)."""
    from .trade import data
    row = fresh_of(shops, thing, key)
    if row is not None:
        _, price, money, pay, until = row
        more = {"fresh": [price, money, pay, until]}
        if pay:
            return 0.0, {**more, "pay": [pay[0], pay[1] * count]}
        return round(price * count, 2), {**more, **({"money": money} if money != "coins" else {})}
    from . import gear                                   # a better thing is worth more, a worn one less
    return round((data()["prices"].get(key, {}).get("sell") or 0.0) * count * gear.worth(thing, key), 2), {}


# --- what a thing carries with it ------------------------------------------------------------------------------------
def _state_of(shops, thing: int, bag_key: str) -> dict:
    """Wear, mods and marks of a thing that is about to be sold."""
    from . import gear, lawless_marks, loot, weapon_mods
    out, wear = {}, loot.wear_keeper(shops.world)
    row = wear.state.get(thing) if wear is not None else None
    if row is not None and (row["now"] < wear.most(row["key"]) or row["life"] < _whole_life(wear, row["key"])):
        out["wear"] = [row["now"], row["life"]]
    mods = weapon_mods._active.on.get(thing) if weapon_mods._active is not None else None
    if mods:
        out["mods"] = list(mods)
    if rec := gear.record(thing, bag_key):               # its quality and what it was made of (gear.py)
        out["gear"] = rec
    if (marked := lawless_marks.marked(thing)) > 0:
        out["lawless"] = float(marked)
    return out


def _whole_life(wear, key: str) -> float:
    from .durability import LIFETIME_SCALAR, _round
    return _round(wear.most(key) * float(wear.items[key].get("lifetime_scalar") or LIFETIME_SCALAR))


def _gone(shops, thing: int) -> None:
    """The thing was sold: nothing of it may stay for another thing that gets its number."""
    from . import loot, weapon_mods
    wear = loot.wear_keeper(shops.world)
    if wear is not None:
        wear.forget(thing)
    if weapon_mods._active is not None:
        weapon_mods._active.on.pop(thing, None)
        weapon_mods._active._cache.clear()
    _fresh(shops).pop(thing, None)


def _give_state(shops, things, sale) -> None:
    from . import gear, loot, weapon_mods
    more, wear = _more(sale), loot.wear_keeper(shops.world)
    for thing in things[:1]:                             # a single thing: there is one
        if more.get("wear") and wear is not None:
            wear._put(thing, sale[0], *map(float, more["wear"]))
        if more.get("gear"):
            gear.put_back(thing, sale[0], more["gear"])
        if more.get("mods") and weapon_mods._active is not None:
            weapon_mods._active.on[thing] = list(more["mods"])
            weapon_mods._active._refit(thing)
            weapon_mods._active.show_again(thing)        # the things of its mods again, for the tooltip; never raises
        if more.get("fresh"):
            price, money, pay, until = more["fresh"]
            _fresh(shops)[thing] = (sale[0], price, money, pay, until)


# --- selling --------------------------------------------------------------------------------------------------------
def _sell(shops, parts: list) -> str:
    """`parts`: [{slot: how many}], one sale each. Everything is reckoned before anything is taken."""
    from . import events
    from .trade import Refused, data, name_of, pieces, take_out
    from . import extra_count                            # ALTA_CARRY=bag: `take.pouch` is what comes out of the worn extra bag
    bag, sales = shops.trade.bag, []
    pouch = extra_count.of(bag)
    shops.trade.purse()                                  # refuses before anything is taken
    if len(parts) > MOST:
        raise Refused(f"at most {MOST} things at once")
    for take in parts:
        if any(slot in bag.locked for slot in take):
            raise Refused("that is locked: unlock it first")
        more_of = getattr(take, "pouch", None) or {}
        thing, key, _there = bag.slots[next(iter(take))] if len(take) else pouch.slots[next(iter(more_of))]
        count = sum(take.values()) + sum(more_of.values())
        paid, more = _worth(shops, thing, key, count)
        if paid <= 0 and not more.get("pay"):
            raise Refused(f"{pieces(count, key)} are worth too little" if data()["prices"].get(key, {}).get("sell") else
                          f"nobody pays for {name_of(key)}")
        if len(take) + len(more_of) == 1 and count >= _there:
            more.update(_state_of(shops, thing, key))
        sales.append((take, thing, Sale(key, count, paid, more)))
    before = (dict(bag.slots), set(bag.locked), dict(pouch.slots) if pouch is not None else {})
    for take, _thing, _sale in sales:
        take_out(bag, take)
    items = {}                                           # what was paid for with fish heads is paid back with them
    for _take, _thing, sale in sales:
        if pay := _more(sale).get("pay"):
            items[pay[0]] = items.get(pay[0], 0.0) + pay[1]
    if items:
        try:
            for n, (key, count) in enumerate(items.items()):
                if n:
                    raise Refused("sell them one after the other")
                shops.trade.hand_over({key: count}, keep=True)
        except Exception:
            bag.slots.clear(), bag.slots.update(before[0])
            bag.locked.clear(), bag.locked.update(before[1])
            extra_count.undo(bag, before[2])
            raise
    for _take, thing, sale in sales:
        if sale[2] > 0:
            shops._earn(sale[2], _more(sale).get("money", "coins"))
        if all(row[0] != thing for row in (*bag.slots.values(), *(pouch.slots.values() if pouch is not None else ()))):
            _gone(shops, thing)
        shops.sold.append(sale)
        events.tell("sell", item=sale[0], count=sale[1], price=sale[2])
        log.info("[SHOP] sold %g %s for %s", sale[1], sale[0], paid_text(sale))
    shops.trade.changed()
    if len(sales) == 1:
        return f"Sold {pieces(sales[0][2][1], sales[0][2][0])} for {paid_text(sales[0][2])}."
    return f"Sold {pieces(sum(s[2][1] for s in sales), sales[0][2][0])} for {_sum_text([s[2] for s in sales])}."


def _sum_text(sales: list) -> str:
    from .shops import money_text
    sums: dict = {}
    for sale in sales:
        if not _more(sale).get("pay"):
            money = _more(sale).get("money", "coins")
            sums[money] = sums.get(money, 0.0) + sale[2]
    return " and ".join([money_text(round(n, 2), money) for money, n in sums.items()] + [
        paid_text(sale) for sale in sales if _more(sale).get("pay")])


def sell_slot(shops, bag, slot: int, keeper: int | None = None) -> str:
    """The game's command Sell: this stack and no other, whole. Raises trade.Refused; nothing was changed then."""
    from .trade import Refused
    here = shops._here()
    if keeper is not None and here != keeper:
        raise Refused("another shopkeeper is in front of you")
    if bag is not shops.trade.bag or slot not in bag.slots:
        raise Refused("there is nothing in that slot")
    if slot in bag.locked:
        raise Refused("that is locked: unlock it first")
    thing, _key, count = bag.slots[slot]
    if thing in (set(bag.in_hands()) if callable(getattr(bag, "in_hands", None)) else ()):
        raise Refused("that is in your hands")
    return _sell(shops, [{slot: count}])


def sell_taken(shops, key: str, take: dict) -> str:
    """HOOK shops.Shops.sell: the slots it chose for a sale by name. Things that do not stack are a sale each: each has its own price,
    wear and mods."""
    if not single(key):
        return _sell(shops, [take])
    from . import extra_count
    return _sell(shops, [{slot: n} for slot, n in take.items()] + [extra_count.Take({}, {slot: n}) for slot, n in (getattr(take, "pouch", None) or {}).items()])


# --- buying back ----------------------------------------------------------------------------------------------------
def buyback(shops, sale=None) -> str:
    """`sale` None: the last one. Raises trade.Refused: then the thing is still at the shop and the money in the purse."""
    from .trade import Refused, pieces
    shops._here()
    if not shops.sold:
        raise Refused("you have sold nothing here")
    at = len(shops.sold) - 1 if sale is None else next((n for n, s in enumerate(shops.sold) if s is sale), None)
    if at is None:
        raise Refused("that is not there any more")
    sale = shops.sold[at]
    key, count, paid = sale
    more, giver = _more(sale), shops.trade.giver
    money, pay = more.get("money", "coins"), more.get("pay")
    taken = shops._pay_items(*pay) if pay else shops._pay(paid, money)
    before, waiting = {row[0] for row in getattr(giver, "waiting", ())}, []
    try:
        if single(key):                                  # not onto the ground: a sack knows no wear and no mods
            try:
                giver.give(key, count)
            except Exception as ex:  # noqa: BLE001 - no room
                log.info("[SHOP] %g %s stay at the shop: %s", count, key, ex)
                raise Refused("your backpack has no room for it") from None
            said = ""
        else:
            said = shops.trade.hand_over({key: count}, keep=True)
        waiting = [row[0] for row in getattr(giver, "waiting", ()) if row[0] not in before]
    except Exception as ex:
        if pay:
            shops._unpay_items(taken)
        else:
            shops._earn(paid, money)
        if isinstance(ex, ValueError):
            raise
        log.warning("[SHOP] the buying back failed: %s: %s", type(ex).__name__, ex)
        raise Refused("that did not work") from None
    del shops.sold[at]
    try:
        if more.get("lawless"):
            from . import lawless_marks
            if (part := lawless_marks.now()) is not None:
                part._loose(key, more["lawless"])        # it is marked again when it is seen in the backpack
        _give_state(shops, waiting, sale)
    except Exception as ex:  # noqa: BLE001 - the thing itself is there
        log.warning("[SHOP] what %s had with it is not back: %s: %s", key, type(ex).__name__, ex)
    return f"{pieces(count, key)} is yours again for {paid_text(sale)}." + (f" {said}" if said else "")


# --- the save -------------------------------------------------------------------------------------------------------
def dump(shops, made: dict) -> dict:
    """HOOK shops.Shops.dump_sold: what a file without the switches does not have. The half hours are kept as seconds left and the things
    by their slot: a thing gets another number at every join."""
    if not rules():
        return made
    now = shops.world.clock

    def out(more: dict) -> dict:
        more = dict(more)
        if more.get("fresh"):
            more["fresh"] = [*more["fresh"][:3], round(more["fresh"][3] - now, 1)]
        return more
    if any(_more(sale) for sale in shops.sold):
        made["more"] = [out(_more(sale)) for sale in shops.sold]
    bag = getattr(shops.world, "bag", None)
    rows = [[slot, key, *row[1:4], round(row[4] - now, 1)] for slot, (thing, key, _n) in (bag.slots.items() if bag is not None else ())
            if (row := fresh_of(shops, thing, key)) is not None]
    if rows:
        made["fresh"] = rows
    return made


def load(shops, saved: dict) -> None:
    """HOOK shops.Shops.load_sold, after it read the list. Whatever is wrong with the additions: the list itself stays."""
    if not rules():
        return
    from . import gear, inventory
    now, shops.fresh = shops.world.clock, {}

    def until(left) -> float:
        return now + min(HALF_HOUR, max(0.0, float(left)))

    def pay_of(value):
        if not value:
            return None
        if value[0] not in inventory.ITEMS or not float(value[1]) > 0:
            raise ValueError("no item to pay with")
        return [str(value[0]), float(value[1])]
    try:
        from .trade import data
        rows, mores, out = saved.get("sold") or [], saved.get("more") or [], []
        plain = saved.get("gear") if isinstance(saved.get("gear"), list) else []      # written while these switches were off
        for n, row in enumerate(rows):
            if row[0] not in data()["prices"] or not float(row[1]) > 0:
                continue
            more = dict(mores[n]) if n < len(mores) and isinstance(mores[n], dict) else {}
            if not mores and n < len(plain) and (rec := gear.rows_of(plain[n])):
                more["gear"] = rec[0][1]
            if more.get("fresh"):
                price, money, pay, left = more["fresh"]
                more["fresh"] = [float(price), str(money), pay_of(pay), until(left)]
            if more.get("pay"):
                more["pay"] = pay_of(more["pay"])
            if more.get("money") not in (None, "cash", "coins"):
                raise ValueError("no such money")
            out.append(Sale(str(row[0]), float(row[1]), float(row[2]), more))
        shops.sold.clear()
        shops.sold.extend(out)
        bag = getattr(shops.world, "bag", None)
        for slot, key, price, money, pay, left in saved.get("fresh") or ():
            there = bag.slots.get(int(slot)) if bag is not None else None
            if there is not None and there[1] == key and money in ("cash", "coins"):
                shops.fresh[there[0]] = (key, float(price), money, pay_of(pay), until(left))
    except Exception as ex:  # noqa: BLE001
        log.warning("[SHOP] what was sold is only partly read: %s: %s", type(ex).__name__, ex)


# --- the pages ------------------------------------------------------------------------------------------------------
def gain_text(price: float, money: str) -> str:
    from .shops import money_text
    return f", pays {money_text(price, money)}"


def back_line(shops, sale, before: str = "") -> Line:
    from .trade import name_of, pieces
    pay = _more(sale).get("pay")
    name = f"{before}{pieces(sale[1], sale[0])}"
    long = f"{name} for {pieces(pay[1], pay[0])}" if pay else name
    return Line(long, 0.0 if pay else sale[2], _more(sale).get("money", "coins"), act=lambda: buyback(shops, sale),
                short=f"{before}{name_of(sale[0])}", item=tuple(pay) if pay else None, iconed=name if pay else None)


class BuyBack(Page):
    """The last ten things sold, the newest first."""
    hint = "Right click: buy it back"
    sells = True                                         # the inventory stands beside it too, with ALTA_SHOP_WINDOW=sell

    def title(self) -> str:
        return TITLE

    def lines(self) -> list[Line]:
        shops = self.trade.shops
        return [back_line(shops, sale) for sale in reversed(shops.sold)] or [Line("You have sold nothing")]

    def fixed(self) -> list[Line]:
        return [self.back("Back to the shop", None)]


def shelf_lines(window) -> list[Line]:
    """HOOK shop_pages.shop_lines: rows under the shelf."""
    if not buyback_on() or not getattr(window.trade.shops, "sold", None) or getattr(window, "back", None):
        return []
    return [Line(f"{TITLE} >", go=lambda: window.turn(BuyBack(window, window.keeper)))]


def page_lines(page) -> list[Line]:
    """HOOK shop_pages.Sell.lines: each stack that is paid in full in a row of its own, the others by the kind."""
    from .trade import data, name_of, pieces
    shops, bag, out, full = page.trade.shops, page.trade.bag, [], set()
    held = shop_pages._in_hands(bag)
    for slot, (thing, key, count) in sorted(bag.slots.items(), key=lambda row: name_of(row[1][1]).lower()):
        if slot in bag.locked or thing in held or fresh_of(shops, thing, key) is None:
            continue
        full.add(thing)
        paid, more = _worth(shops, thing, key, count)
        name = f"{name_of(key)}, full price" + (f" {pieces(more['pay'][1], more['pay'][0])}" if more.get("pay") else "")
        out.append(Line(name, paid, more.get("money", "coins"), gain=True, short=name_of(key),
                        act=lambda slot=slot, thing=thing: _same(shops, bag, slot, thing)))
    rest: dict[str, dict] = {}
    for slot, (thing, key, count) in bag.slots.items():
        if slot not in bag.locked and thing not in held and thing not in full:
            rest.setdefault(key, {})[slot] = (thing, count)
    for key in sorted(rest, key=lambda k: name_of(k).lower()):
        stacks = rest[key]
        if single(key):
            stacks = dict(list(stacks.items())[:MOST])
        count, each = sum(n for _, n in stacks.values()), data()["prices"].get(key, {}).get("sell") or 0.0
        if round(each * count, 2) > 0:
            out.append(Line(pieces(count, key), round(each * count, 2), "coins", gain=True, short=name_of(key),
                            act=lambda key=key, stacks=stacks: _these(shops, bag, key, stacks)))
    return out or [Line("You have nothing they pay for")]


def _same(shops, bag, slot: int, thing: int) -> str:
    from .trade import Refused
    if bag.slots.get(slot, (None,))[0] != thing:
        raise Refused("your backpack has changed, look again")
    return sell_slot(shops, bag, slot)


def _these(shops, bag, key: str, stacks: dict) -> str:
    from .trade import Refused
    shops._here()
    if any(bag.slots.get(slot) != (thing, key, count) for slot, (thing, count) in stacks.items()):
        raise Refused("your backpack has changed, look again")
    return sell_taken(shops, key, {slot: count for slot, (_, count) in stacks.items()})


def hint(window) -> str:
    """HOOK shop_window.Window.fill: the words over the rows while nothing went wrong."""
    from .shop_window import NOTE_LETTERS
    said = getattr(window.page, "hint", "")
    if window.page is None:
        return "Right click your own things to sell them" if mouse_sells() and shop_pages.enabled() else said
    if not words_on():
        return said
    if not said:
        try:
            if not any(line.act is not None for line in window.page.lines()):
                return ""
        except Exception:  # noqa: BLE001 - fill() finds the same fault and closes the window
            return ""
        said = "Right click a row to do it"
    more = said + " (or BUY)"
    return more if len(more) <= NOTE_LETTERS else said


# --- the inventory beside the shop ------------------------------------------------------------------------------------
def beside(window) -> bool:
    """The inventory stands beside the shelf and the pages that sell; not beside a storage box, a bed or the build menu, which are
    pages of the same window: there a right click would sell or eat what the player means to put in."""
    if window is None or not window.open or not window.here():
        return False
    return window.page is None or bool(getattr(window.page, "sells", False))


# --- the group under the shelf ----------------------------------------------------------------------------------------
def group_copies(parts: dict) -> None:
    """HOOK shop_window.with_copies: the numbers the group will have. Nothing is put on the body here."""
    from . import shop_window as w
    if grouped() and w.has("buy") and shop_pages.enabled():
        parts[BACK], parts[BACK_ROWS] = PARTS_FIRST, [PARTS_FIRST + 1 + at for at in range(GROUP_ROWS)]


def group_lines(window, most: int) -> list[Line]:
    """HOOK shop_window.Window.fill: the rows of the group now; [] when there is none or no room."""
    from . import shop_window as w
    sold = getattr(window.trade.shops, "sold", None)
    if window.page is not None or not sold or BACK not in w._parts:
        return []
    rows = min(len(sold), GROUP_ROWS, most - SHELF_ROWS - 1)         # 1: the group itself, about a row's bits (test)
    if rows < 1:
        return []
    shown = [back_line(window.trade.shops, sale) for sale in list(reversed(sold))[:rows]]
    if len(sold) > rows:
        shown[-1] = Line("All you sold >", go=lambda: window.turn(BuyBack(window, window.keeper)))
    return shown


def with_parts(instances: list, entity: int) -> list:
    """The body's script instances with the group, its rows and the list with two groups in it; the same list while the group
    is not shown. HOOK: ds/server.py, wire_instances. All of it or nothing. Never raises."""
    from . import shop_window as w
    window, parts = w._now, w._parts
    if BACK not in parts or window is None or not getattr(window, "back", None):
        return instances
    try:
        if window.back_title is None or window.page is not None or not window.open or not window.here():
            return instances
        rows, numbers = window.back, [parts[BACK], *parts[BACK_ROWS]]
        if set(numbers) & {row[0] for row in instances}:
            log.error("[SHOP WINDOW] the numbers of the group \"Buy back\" are taken: no group")
            return instances
        own = {**parts, w.GROUP: parts[BACK], "rows": parts[BACK_ROWS][:len(rows)]}
        view, now = (True, window.back_title, rows, window.back_selected), w.level()
        group = w.state_of(w.GROUP, dict(w._shape(w.GROUP), parent=parts[w.IFACE]), entity, {}, view, now, own)
        group["var_values"].update({w.G_LIST: _record(window.back_title), w.G_IDX: 1.0})
        more = [(parts[BACK], w.GROUP, group)]
        for at in range(len(rows)):
            shape = dict(w._shape(w.ROW), parent=parts[BACK], shop_row=at)
            more.append((parts[BACK_ROWS][at], w.ROW, w.state_of(w.ROW, shape, entity, {}, view, now, own)))
        at = next(n for n, row in enumerate(instances) if row[0] == parts[w.IFACE])
        out = list(instances)
        out[at] = (*instances[at][:2], _two_groups(window, instances[at][2]))
        return sorted(out + more, key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001
        log.error("[SHOP WINDOW] the group \"Buy back\" could not be written: %s: %s", type(ex).__name__, ex)
        return instances


def _two_groups(window, made: dict) -> dict:
    """The vendor procedure's state with both groups in its list."""
    from . import shop_window as w
    from .inventory import ListOf
    from .mail_window import index_copies
    values = dict(made["var_values"])
    heading = window.view()[4:] or (window.title,)
    lists = ListOf(w.group_record(heading[0]), _record(window.back_title))
    values[w.I_LISTS], values[w.I_FILTERED] = lists, lists
    if window.back_selected >= 0:
        values[w.I_ROW], values[w.I_GROUP] = float(window.back_selected), 1.0
    return dict(made, var_values=values, custom_data={w.I_EACH_GROUP: index_copies([(w._parts[w.GROUP], 0), (w._parts[BACK], 1)])})


def _record(title: int):
    from . import shop_window as w
    from .inventory import StructOf
    from .producer import Text
    return StructOf(w.GROUP_RESULT, w.GROUP_RESULT_MEMBERS, {w.GR_TITLE: Text(title), DISPLAY_INDEX: LAST})


def click(window, instance: int, state: int, event: str) -> bool:
    """HOOK shop_window.Window.click: a click in the group's rows, or the button BUY while one of them is chosen."""
    from . import shop_window as w
    rows, shown = w._parts.get(BACK_ROWS) or [], getattr(window, "back", None) or []
    if instance in rows and state == w.R_ROW and event in (w.LEFT_CLICK, w.RIGHT_CLICK):
        at = rows.index(instance)
        if at < len(shown):
            line = shown[at].row
            if line.go is not None:
                line.go()
            elif event == w.RIGHT_CLICK:
                window._act(line)
            else:
                window.selected, window.back_selected = -1.0, float(at)
                window.changed()
        return True
    if (instance, state, event) == (w._parts.get(w.IFACE), w.I_MAIN, w.BUY_BUTTON):
        at, window.back_selected = int(getattr(window, "back_selected", -1.0)), -1.0
        if 0 <= at < len(shown) and window.selected < 0:
            window._act(shown[at].row)
            return True
    elif instance in (w._parts.get("rows") or ()):
        window.back_selected = -1.0                      # a row of the shelf is chosen now
    return False
