"""Pages in the game's own list window: selling, jobs, storage boxes, station upgrades (24 December 2026).

  ALTA_WINDOW_PAGES=1   the window of shop_window.py also shows other lists than a shelf. Off without it. Needs
                        ALTA_SHOP_WINDOW=buy (or sell): it is the same window, the same parts and the same mouse.

    at a shopkeeper     the shelf, and under it "More goods", "Sell your things" and "Jobs here"
    a storage box       F opens it: what is in it (a right click takes it out), "Put something in"; the shipping bin sells
    a station           F shows its next upgrade, what it costs and what you have; a right click on it buys it

WHY THIS WINDOW. The game has a window of its own for each of these (storage.py, upgrades.py and job_window.py say what they need);
their forms were never sent to a game. The rows of the shop window were: the owner bought in it (run 20261224-141647). So
nothing here is a new form: every page is a title and rows of a name and a price. OURS, all of it: the words, the order,
and that the button below still says Buy. The rules are those of the chat commands (/sell, /job, /camp, /upgrade).

A left click chooses a row, a right click or the button does it. Rows that lead to another page begin or end with an arrow and go
with either click. For half a second after a page changed a right click does nothing (a double click must not sell the next thing).
What could not be done, and what found no room, stands as the heading over the rows: the chat may be off.
The button's word cannot be another one: READ all_ITF.txt, ITF_IWBP_VendorInterface takes two cheat switches and no text.
Taking out of a box leaves there what the backpack has no room for. The texts take the numbers of shop_window.py
(ANNOUNCING_NUMBERS.md): a number keeps its first text, and "20 Wood" is another text than "19 Wood". When few numbers are left in a
run, a row says its `short` name, "Wood"."""
from __future__ import annotations

import logging
import math
import os

from .. import switches

log = logging.getLogger("ds.shop_pages")

SWITCH = "ALTA_WINDOW_PAGES"
LETTERS = 44                                             # of a row's name; it is in every message while the window is open
CASH = "currency_cash_dollars"

THINGS: list = []                                        # more pages for a thing: f(window, number) -> Page or None (see also)
KEEPERS: list = []                                       # more rows at a shopkeeper: f(window) -> [Line]
_jobs = None                                             # jobs.Jobs of the newest join (progression.py)


def enabled() -> bool:
    return switches.on(SWITCH, other=True)


def also(thing=None, keeper=None) -> None:
    """For other modules, at import or at a join: a page of their own for a thing of the world, rows at a shopkeeper. The same
    function is taken once. One that fails is left out and logged."""
    for one, row in ((thing, THINGS), (keeper, KEEPERS)):
        if one is not None and one not in row:
            row.append(one)


def use_jobs(jobs) -> None:
    """HOOK: progression.py, after the jobs are made (None: there are none)."""
    global _jobs
    _jobs = jobs


class Line:
    """One row that is no goods of a shelf: its name and price, and what a click does. `act()` -> the sentence for the
    player, or raises ValueError with why not; `go()` turns to another page; `pick()` is told of a left click. `short`: the
    name without what changes all the time (a count), for when the numbers of texts run low: give one to every row with a count.
    `item`: (item, how many), the price with ALTA_WINDOW_ICONS; the row is then called `iconed`. `gain`: the price is what one gets."""
    pieces, left = 1.0, None

    def __init__(self, name: str, price: float = 0.0, money: str = "cash", act=None, go=None, pick=None, chosen=False,
                 short: str | None = None, item: tuple | None = None, iconed: str | None = None, gain: bool = False) -> None:
        if gain and price > 0:                           # ALTA_SHOP_WORDS: what one gets is no price: the game draws a price red
            from . import shop_sale
            if shop_sale.words_on():
                more = shop_sale.gain_text(price, money)
                name, price = name[:LETTERS - len(more)] + more, 0.0
        self.short, self.pay, self.iconed = short, item, iconed
        self.name, self.price, self.money = name, float(price), money
        self.act, self.go, self.pick, self.chosen = act, go, pick, chosen


class Page:
    """What the window shows in place of a shelf. `number`: the thing it belongs to; who walks away from it closes it. `hint`: the
    words over the rows, what a right click does here (44 letters; "": the title once more). The verb stands there and not in every
    row, so that "20 Wood" is one text for selling, putting in and taking out: the numbers of texts are few."""
    hint = ""

    def __init__(self, window, number: int) -> None:
        self.window, self.trade, self.number = window, window.trade, number

    def title(self) -> str:
        raise NotImplementedError

    def lines(self) -> list[Line]:
        raise NotImplementedError

    def fixed(self) -> list[Line]:
        """The rows that stay at the end, however many others there are."""
        return []

    def back(self, words: str, page) -> Line:
        return Line(f"< {words}", go=lambda: self.window.turn(page))


def _in_hands(bag) -> set:
    return set(bag.in_hands()) if callable(getattr(bag, "in_hands", None)) else set()


def _free(bag) -> dict[str, float]:
    """{item: how many} of the backpack that are neither locked nor in the hand."""
    held, locked, out = _in_hands(bag), set(getattr(bag, "locked", ()) or ()), {}
    for slot, (entity, key, count) in bag.slots.items():
        if entity not in held and slot not in locked:
            out[key] = out.get(key, 0) + count
    return out


def _by_name(items: dict) -> list[tuple]:
    from .trade import name_of
    return sorted(items.items(), key=lambda kv: name_of(kv[0]).lower())


# --- at a shopkeeper -----------------------------------------------------------------------------------------------
def shop_lines(window) -> list[Line]:
    """What stands under the goods of a shelf."""
    from . import shop_sale                              # ALTA_SHOP_WINDOW=sell: one sells out of the inventory, the page says the prices
    out = [Line("What they pay >" if shop_sale.mouse_sells() else "Sell your things >", go=lambda: window.turn(Sell(window, window.keeper)))]
    out += shop_sale.shelf_lines(window)                 # ALTA_SHOP_BUYBACK
    if _gives_jobs(window, window.keeper):
        out += _job_lines(window)
    for more in KEEPERS:
        try:
            out += more(window)
        except Exception as ex:  # noqa: BLE001 - the shop itself comes first
            log.warning("[PAGES] rows at a shopkeeper are left out: %s: %s", type(ex).__name__, ex)
    return out


def repair_tab(window) -> Page:
    """The tab "Repair" of the shop's frame (ALTA_SHOP_CLEAN): what a keeper mends (gear_page.py), and under it OURS: the rows that are
    no goods and stood on the shelf before."""
    from . import gear_page
    made = gear_page.repair_page(window)

    class Tab(Page):
        hint = made.hint if made is not None else ""
        sells = True                                     # the inventory stays beside the shop, as in the game

        def title(self) -> str:
            return window.trade.shops.title(self.number)

        def lines(self) -> list[Line]:
            return made.lines() if made is not None else [Line("Nothing wears out: repairs are switched off")]

        def fixed(self) -> list[Line]:
            extra = made.fixed() if made is not None else []
            return [row for row in extra if not row.name.startswith("<")] + [
                row for row in shop_lines(window) if not row.name.startswith(("Repair your gear", "What they pay"))]
    return Tab(window, window.keeper)


class Sell(Page):
    hint = "Right click: sell"
    sells = True                                         # shop_sale.beside

    def title(self) -> str:
        return "Sell your things"

    def lines(self) -> list[Line]:
        from . import shop_sale
        if shop_sale.rules():                            # what is bought back in full has a price of its own
            return shop_sale.page_lines(self)
        from .trade import data, name_of, pieces
        from . import trading                            # ALTA_SHOP_RULES: a price is drawn as what one must pay
        from . import extra_count                        # ALTA_CARRY=bag: what lies in the worn extra bag is sold too
        bag, shops, out = self.trade.bag, self.trade.shops, []
        free = _free(bag)
        for key in dict.fromkeys(row[1] for _, row in extra_count.rows(bag)):
            if n := sum(n for _, n in extra_count.plain(bag, key)):
                free[key] = free.get(key, 0) + n
        for key, count in _by_name(free):                # shops.sell takes the stack in the hand last, so never for this many
            each = data()["prices"].get(key, {}).get("sell") or 0.0
            if round(each * count, 2) <= 0:
                continue
            from . import gear                           # a good thing is worth more, a worn one less
            paid = round(each * count, 2) if gear.now() is None else shops.pays(key, count)[0]
            name, price = trading.sell_words(pieces(count, key), paid)
            out.append(Line(name, price, "coins",
                            act=lambda key=key, count=count: shops.sell(key.replace("_", " "), count), short=name_of(key), gain=True))
        return out or [Line("You have nothing they pay for")]

    def fixed(self) -> list[Line]:
        from .trade import name_of, pieces
        shops, out = self.trade.shops, []
        from . import shop_sale
        if shops.sold and shop_sale.rules():
            out.append(shop_sale.back_line(shops, shops.sold[-1], "Buy back "))
        elif shops.sold:
            key, count, paid = shops.sold[-1]
            out.append(Line(f"Buy back {pieces(count, key)}", paid, "coins", act=shops.buyback, short=f"Buy back {name_of(key)}"))
        return out + [self.back("Back to the shop", None)]


def _gives_jobs(window, number: int) -> bool:
    return _jobs is not None and getattr(_jobs, "world", None) is window.world and _jobs._is_giver(number)


def _job_lines(window) -> list[Line]:
    """With the game's own window JOBS (ALTA_JOB_WINDOW=card or more) that one opens, not a page in the shop's; the job you have can be given
    up here, because that window has no button for it. Without it the page."""
    from . import job_window
    keeper = window.keeper
    if not job_window.at_keeper(window.world, keeper, look=True):
        return [Line("Jobs here >", go=lambda: window.turn(JobList(window, keeper)))]

    def jobs() -> None:
        window.hide()
        job_window.at_keeper(window.world, keeper)
    mine = _jobs.current
    return [Line("Jobs here >", go=jobs)] + ([] if mine is None else [
        Line("Give up your job >", go=lambda: window.turn(JobPage(JobList(window, keeper), mine, sure=True, home=True)))])


def _way(place: tuple) -> str:
    """jobs.Jobs._way, rounded: every new text takes a number, and the player walks."""
    x, y = _jobs._here()[:2]
    far, way = math.dist((x, y), place[:2]) / 100.0, _jobs._way(place).rsplit(" ", 1)[1]
    return f"{far / 1000:.1f} km {way}" if far >= 1000 else f"{max(50, 50 * round(far / 50))} m {way}"


def _wait() -> str:
    """Until sunrise, in steps of five minutes."""
    minutes = float(_jobs._wait().split()[0])
    return f"{5 * math.ceil(minutes / 5)} min"


class JobList(Page):
    def title(self) -> str:
        return "Jobs"

    def giver(self) -> tuple[str, tuple]:
        """As jobs.Jobs._giver, for this very shopkeeper: at an outpost six of them stand side by side."""
        x, y = self.trade.world.things[self.number].place[:2]
        return f"{round(x / 100)},{round(y / 100)}", (x, y)

    def _open(self, job) -> None:
        self.window.turn(JobPage(self, job))

    def lines(self) -> list[Line]:
        jobs, out, mine = _jobs, [], _jobs.current
        if mine is not None:
            out.append(Line(f"Yours: {mine.title} >", go=lambda: self._open(mine)))
        if jobs.resting():
            out.append(Line(f"One job a day: the next in {_wait()}"))
        for job in jobs.offered(*self.giver()):
            if mine is None or job.id != mine.id:
                out.append(Line(f"{job.title} >", job.reward.get(CASH, 0.0), "cash", go=lambda job=job: self._open(job), gain=True))
        return out or [Line("No jobs here today")]

    def fixed(self) -> list[Line]:
        return [self.back("Back to the shop", None)]


class JobPage(Page):
    """One job: what it asks and pays, and the row that takes it or gives it up."""

    def __init__(self, of: JobList, job, sure: bool = False, home: bool = False) -> None:
        """`home`: the shop is before and after it, not the list of jobs."""
        super().__init__(of.window, of.number)
        self.of, self.job, self.sure, self.home = of, job, sure, home

    def title(self) -> str:
        return self.job.title

    def lines(self) -> list[Line]:
        from .jobs import name_of_kind, shown
        jobs, job = _jobs, self.job
        if jobs.current is not None and job.id == jobs.current.id:
            if self.sure:
                return [Line("Yes, give this job up", act=self._give_up)]
            out = [Line(f"- {job.goal()}")]
        elif all(job.id != other.id for other in jobs.offered(*self.of.giver())):
            return [Line("This job is not offered any more")]
        else:
            if jobs.resting():
                out = [Line(f"One job a day: the next in {_wait()}")]
            else:
                out = [Line("Take this job" if jobs.current is None else "Give up yours and take this one", act=self._take)]
            out.append(Line(f"- {job.count} {name_of_kind(job.target, job.count)}" + (", at night" if job.night else "")))
        out += [Line(f"- {job.place}"), Line(f"- {_way(job.middle)}, tier {job.tier}")]
        for whom, items in (("Company", job.party), ("You", job.personal)):
            out += [Line(f"- {whom}: {shown({key: count})}") for key, count in items.items()]
        return out

    def _take(self) -> str:
        if all(self.job.id != other.id for other in _jobs.offered(*self.of.giver())):       # sunrise while it was read
            raise ValueError("this job is not offered any more")
        return _jobs.take(self.job, sure=True)

    def _give_up(self) -> str:
        if _jobs.current is None or _jobs.current.id != self.job.id:
            raise ValueError("you do not have this job any more")
        said = _jobs.abandon()
        self.window.page = None if self.home else self.of
        return said

    def fixed(self) -> list[Line]:
        if self.sure:
            return [self.back("No, keep it", None if self.home else JobPage(self.of, self.job))]
        mine = _jobs.current is not None and _jobs.current.id == self.job.id
        up = [Line("Give this job up >", go=lambda: self.window.turn(JobPage(self.of, self.job, sure=True)))] if mine else []
        return up + [self.back("Back to the jobs", self.of)]


# --- a storage box -------------------------------------------------------------------------------------------------
class Told(Page):
    """Nothing but a sentence."""

    def __init__(self, window, number: int, words: str) -> None:
        super().__init__(window, number)
        self.words = words

    def title(self) -> str:
        from .trade import name_of
        return name_of(self.trade.placing.up[self.number])

    def lines(self) -> list[Line]:
        return [Line(self.words)]


class Box(Page):
    """`number` is what F was pressed at, `box` the thing that holds the goods (a pantry opens the main cabinet)."""
    hint = "Right click: take it out"

    def __init__(self, window, number: int, store, box: int) -> None:
        super().__init__(window, number)
        self.store, self.box = store, box

    def title(self) -> str:
        from .trade import name_of
        return name_of(self.trade.placing.up[self.box])  # KeyError: it is gone, and the window closes

    def lines(self) -> list[Line]:
        from .storage import BIN
        from .trade import name_of, pieces
        store, number, box = self.store, self.box, self.store.box(self.box)
        from . import cabinets                           # ALTA_CABINETS: a pantry lists the food; the same rows without it
        items = cabinets.shown(self, _by_name(box.items()))
        out = [Line(pieces(count, key), act=lambda key=key: self._take([key]), short=name_of(key))
               for key, count in items]
        if not out:
            return [Line("Nothing of that kind is in it" if box.slots else "It is empty")]
        from . import trading
        if store._key(number) == BIN and trading.waits_for_morning():
            out.insert(0, Line(f"Fetched every morning, for {store.worth(box):,.2f} coins", short="Fetched every morning"))
        elif store._key(number) == BIN:
            out.insert(0, Line("Ship it all: sell what is in it", store.worth(box), "coins", act=lambda: store.ship(number), gain=True))
        elif len(out) > 1:
            out.insert(0, Line("Take everything", act=lambda: self._take([key for key, _ in items])))
        return out

    def _take(self, keys: list) -> str:
        """Stack by stack; what the backpack has no room for stays in the box (/camp take would lay it on the ground)."""
        from .storage import _stack
        from .trade import name_of, pieces
        box, bag, giver, came, stays = self.store.box(self.box), self.trade.bag, self.trade.giver, {}, False
        for key in keys:
            most = _stack(key)
            from . import box_wear                       # what has a condition of its own (ALTA_BOX_WEAR) comes one by one
            if box_wear.has(box, key):
                there = box.count(key)
                n = box_wear.take(self.trade.world, giver, box, key, there)
                if n:
                    came[key] = n
                stays |= n < there
                continue
            while (there := box.count(key)) > 0:
                fits = sum(most - n for _, k, n in bag.slots.values() if k == key and n < most)
                for count in dict.fromkeys((min(there, most), min(there, most, fits))):
                    if count <= 0:
                        continue
                    first = len(giver.waiting)
                    try:
                        giver.give(key, count)
                    except Exception as ex:  # noqa: BLE001 - no room, or an item that cannot be sent
                        log.info("[PAGES] %g %s stay in the box: %s", count, key, ex)
                        continue
                    from . import gear                   # how good and how worn it is comes out with it
                    gear.give_back(giver, first, box.gear)
                    box.take(key, count)
                    came[key] = came.get(key, 0) + count
                    break
                else:
                    stays = True
                    break
        if not came:
            raise ValueError("Your backpack has no room for it" if stays else "It is not in there any more")
        self.trade.changed()
        log.info("[PAGES] out of %s: %s", name_of(box.key), came)
        return f"Out of {name_of(box.key)}: {', '.join(pieces(n, k) for k, n in came.items())}." + (
            " Your backpack is full: the rest stays there." if stays else "")

    def fixed(self) -> list[Line]:
        used, size = len(self.store.box(self.box).slots), self.store.size(self.box)
        from . import cabinets
        return cabinets.rows(self) + [Line(f"Put something in ({used} of {size} used) >", go=lambda: self.window.turn(PutIn(self)), short="Put something in >")]


class PutIn(Page):
    hint = "Right click: put it in"

    def __init__(self, box: Box) -> None:
        super().__init__(box.window, box.number)
        self.of = box

    def title(self) -> str:
        return f"Into: {self.of.title()}"

    def lines(self) -> list[Line]:
        from .storage import BIN
        from .trade import name_of, pieces
        store, number = self.of.store, self.of.box
        ships = store._key(number) == BIN                # it takes only what somebody buys
        from . import carry_moves                        # ALTA_CARRY_MOVES: "Put everything in" over them; [] without it
        return carry_moves.put_rows(self) + [Line(pieces(count, key), store.price(key) * count if ships else 0.0, "coins" if ships else "cash",
                     act=lambda key=key: self._put(key), short=name_of(key), gain=ships)
                for key, count in _by_name(_free(self.trade.bag))
                if count >= 1 and (not ships or store.price(key))] or [Line("You have nothing for it")]

    def _put(self, key: str) -> str:
        said = self.of.store.put(self.of.box, f"{key.replace('_', ' ')} all")
        left = _free(self.trade.bag).get(key, 0)
        return said + (" It is full now." if left >= 1 else "")

    def fixed(self) -> list[Line]:
        return [self.back("Back to what is in it", self.of)]


# --- a station -----------------------------------------------------------------------------------------------------
class Upgrade(Page):
    hint = "Right click: buy this upgrade"

    def __init__(self, window, number: int, part) -> None:
        super().__init__(window, number)
        self.part = part

    def title(self) -> str:
        from .trade import name_of
        return name_of(self.trade.placing.up[self.number])

    def lines(self) -> list[Line]:
        from . import materials, upgrades                # materials: ALTA_STATION_WORK=boxes, else the backpack alone
        from .trade import name_of
        part, number = self.part, self.number
        rows, level = upgrades.data()[self.trade.placing.up[number]], part.level(number)
        if level >= len(rows):
            return [Line(f"All {len(rows)} upgrades are bought")]
        row = rows[level]
        name, _, gives = row["title"].partition(" (")
        out = [Line(name, act=lambda: self._buy(level))] + ([Line(f"- {gives.rstrip(')')}")] if gives else [])
        out.append(Line(f"- Upgrade {level + 1} of {len(rows)}. It takes:"))
        for keys, count in row["costs"]:
            first = keys if isinstance(keys, str) else keys[0]
            more = "" if isinstance(keys, str) or len(keys) == 1 else " or alike"
            there = materials.have(self.trade, keys)
            out.append(Line(f"- {count:g} {name_of(first)}{more} (you have {there:g})", item=(first, count),
                            iconed=f"- {name_of(first)}{more} (you have {there:g})",
                            short=f"- {count:g} {name_of(first)}{more} " + ("(you have it)" if there >= count else "(you lack some)")))
        if part.note(row):
            out.append(Line("- Counts for challenges, no effect here yet"))
        return out

    def _buy(self, level: int) -> str:
        if self.part.level(self.number) != level:        # bought by /upgrade meanwhile: the row named another one
            raise ValueError("look again: this one is bought already")
        return self.part.buy(self.number)


# --- the hook ------------------------------------------------------------------------------------------------------
def at_thing(trade, number: int, refused: str = "") -> bool:
    """F at something the player put up. -> True: its page is open, the chat line is not needed. `refused`: why F did nothing,
    which a storage thing says in its window. HOOK: trade.Trade._keys."""
    from . import box_panel                              # ALTA_BOX_PANEL: the game's own window in place of a box's page
    if not refused and box_panel.at_thing(trade, number):
        return True
    from . import salvage_window
    if not refused and salvage_window.show(trade, number):       # ALTA_SALVAGE_WINDOW: the station's own window
        return True
    if not enabled():
        return False
    try:
        from . import shop_window, storage, upgrades
        window = shop_window.current(trade)
        key = trade.placing.up.get(number)
        store, part = storage.of(trade), upgrades.of(trade)
        for more in THINGS if not refused else ():
            try:
                page = more(window, number)
            except Exception as ex:  # noqa: BLE001 - the other pages stay
                log.warning("[PAGES] a page is left out: %s: %s", type(ex).__name__, ex)
                continue
            if page is not None:                         # True: it has opened a window of its own (stable_panel.py)
                return page is True or window.show_page(page)
        if store is not None and storage.wanted() and key in (*storage.BOXES, *storage.REMOTE):
            if refused:                                  # the only one: a pantry, and no cabinet stands
                return window.show_page(Told(window, number, "Put up a storage cabinet or crate first"))
            return window.show_page(Box(window, number, store, store.target(number)))
        if part is not None and key in upgrades.data() and not refused:
            return window.show_page(Upgrade(window, number, part))
    except Exception as ex:  # noqa: BLE001 - the chat line is still there
        log.warning("[PAGES] no page: %s: %s", type(ex).__name__, ex)
    return False
