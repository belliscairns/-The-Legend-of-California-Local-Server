"""The list window for what one owns: repair it, make a piece with a pelt (swarm 13, worker 7, 25 December 2026).

  ALTA_GEAR_PAGE=1   at a shopkeeper the row "Repair your gear"; F at a workbench or a makeshift workbench opens a page with
                     "Repair your gear", "Your gear" and "Make a piece with a pelt" (each only when its own switch is on:
                     ALTA_DURABILITY, ALTA_ITEM_QUALITY, ALTA_PELT_BONUSES), and "Make things here" when
                     another module has a page for that bench.
                     Off without it. Needs ALTA_WINDOW_PAGES=1 and ALTA_SHOP_WINDOW=buy: it is that window, SEEN, and no new form.

READ (DR_Lib_Repair, DR_WBP_VendorInterface's repair tab): a vendor mends for the player's cash, a workbench and a makeshift workbench
for materials; both show what is worn AND what is in the backpack, the most worn first; "Repair all" only when all of it can be paid;
less money or material mends a part. A repair at a vendor is open at every shopkeeper that has the window (OURS: at all of them).
OURS: the words and the order of the rows.

For the page of another module at the same bench: bench_lines(window, number, back) -> the rows of this one."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.gear")

SWITCH = "ALTA_GEAR_PAGE"
BENCHES = ("workbench", "makeshift_workbench")


def enabled() -> bool:
    return switches.on(SWITCH)


def _gear():
    from . import gear
    return gear.now() if enabled() else None


def _names(part, entity: int, key: str, where: str) -> tuple[str, str]:
    """("Rare Hacendado Coat 45% (worn)", the same without the number)."""
    from .trade import name_of
    word = part.shown(entity, key)
    name = (f"{word} " if word not in ("", "Common") else "") + name_of(key)
    at = " (worn)" if where == "worn" else " (in hand)" if where == "hand" else ""
    row = part.wear.state.get(entity) if part.wear is not None else None
    if part.wear is None or part.wear.most(key) <= 0:
        return name + at, name + at
    most = part.wear.most_of(entity, key)
    now = most if row is None else row["now"]
    percent = 0 if now <= 0 else 100 if now >= most else min(95, max(5, 5 * round(20 * now / most)))      # few texts: their numbers are few
    return f"{name}{at} " + ("broken" if not percent else f"{percent}%"), name + at


def _things(part) -> list[tuple]:
    """[(where, thing, key)] of what can wear or differ, without what is still on its way into the backpack."""
    from . import gear
    return [(where, entity, key) for where, _slot, entity, key, _n in part.held() if where != "coming" and (
        gear.can_vary(key) or part.shown(entity, key) or entity in part.rec or (part.wear is not None and part.wear.most(key) > 0))]


def _page_class():
    """The pages are made when first asked for: shop_pages imports the window, and nothing of it is wanted while this is off."""
    global _Pages
    if _Pages is None:
        _Pages = _make()
    return _Pages


_Pages = None


def _make():
    from .shop_pages import Line, Page

    class Gears(Page):
        """What all these pages share."""

        def __init__(self, window, number: int, home) -> None:
            super().__init__(window, number)
            self.home = home                             # the page to go back to; None: the keeper's shelf

        def part(self):
            part = _gear()
            if part is None:
                raise ValueError("it is switched off")
            return part

        def fixed(self) -> list:
            return [self.back("Back", self.home)]

        def did(self, said: str) -> str:
            self.trade.changed()
            return said

    class Repair(Gears):
        hint = "Right click: repair"

        def __init__(self, window, number, home, cash: bool) -> None:
            super().__init__(window, number, home)
            self.cash = cash

        def title(self) -> str:
            return "Repair your gear"

        def rows(self) -> list[tuple]:
            """[(share left, thing, key, where, cost)], the most worn first."""
            part, out = self.part(), []
            for where, entity, key in _things(part):
                cost = part.wear.repair_cost(entity)
                if cost is not None and (cost["cash"] > 0 if self.cash else cost["materials"]):
                    out.append((part.wear.state[entity]["now"] / part.wear.most_of(entity, key), entity, key, where, cost))
            return sorted(out, key=lambda r: r[:2])

        def lines(self) -> list:
            from .trade import have, name_of
            out = []
            for _share, entity, key, where, cost in self.rows():
                name, short = _names(self.part(), entity, key, where)
                out.append(Line(name, cost["cash"] if self.cash else 0.0, "cash", act=lambda e=entity, k=key: self.mend(e, k), short=short))
                if not self.cash:
                    for m, n in cost["materials"].items():
                        there = have(self.trade.bag, m)
                        out.append(Line(f"- {n:g} {name_of(m)} (you have {there:g})", item=(m, n), iconed=f"- {name_of(m)} (you have {there:g})",
                                        short=f"- {name_of(m)} " + ("(you have it)" if there >= n else "(you lack some)")))
            return out or [Line("Nothing you have needs a repair")]

        def _pay(self, entity: int) -> None:
            self.part().wear.repair(entity, bag=self.trade.bag, purse=self.trade.purse() if self.cash else None, use_cash=self.cash)

        def mend(self, entity: int, key: str) -> str:
            from .trade import missing, name_of
            row = next((r for r in self.rows() if r[1] == entity and r[2] == key), None)
            if row is None:
                raise ValueError("look again: that is mended or gone")
            try:
                self._pay(entity)
            except ValueError as ex:
                if self.cash:
                    raise ValueError("You do not have the money for that") from ex
                raise ValueError(f"It takes {missing([([m], n) for m, n in row[4]['materials'].items()])}") from ex
            part = self.part()
            left = part.wear.repair_cost(entity)
            return self.did(f"{name_of(key)} is " + ("whole again" if left is None else "mended as far as it goes"))

        def all_of_it(self) -> dict:
            total: dict = {}
            for *_x, cost in self.rows():
                for m, n in ({"cash": cost["cash"]} if self.cash else cost["materials"]).items():
                    total[m] = total.get(m, 0.0) + n
            return total

        def mend_all(self) -> str:
            from .purse import CURRENCY
            from .trade import have, missing
            rows, total = self.rows(), self.all_of_it()
            if not rows:
                raise ValueError("Nothing you have needs a repair")
            if self.cash:
                if self.trade.purse().amounts.get(CURRENCY["cash"], 0.0) + 1e-9 < round(total["cash"], 2):
                    raise ValueError("You do not have the money for all of it")
            else:
                short = [([m], n - have(self.trade.bag, m)) for m, n in total.items() if have(self.trade.bag, m) < n]
                if short:
                    raise ValueError(f"For all of it you still need {missing(short)}")
            for row in rows:
                self._pay(row[1])
            return self.did(f"{len(rows)} things are mended")

        def fixed(self) -> list:
            many = self.rows()
            up = [Line("Repair all of it", round(self.all_of_it().get("cash", 0.0), 2) if self.cash else 0.0, "cash", act=self.mend_all)]
            return (up if len(many) > 1 else []) + super().fixed()

    class Mine(Gears):
        hint = "What you have, and how good it is"

        def title(self) -> str:
            return "Your gear"

        def lines(self) -> list:
            part, out = self.part(), []
            for where, entity, key in _things(part):
                name, short = _names(part, entity, key, where)
                out.append(Line(name, short=short))
                if part.pelts is not None and (says := part.pelts.says(entity)):
                    out.append(Line("- " + _words(says)))
            return out or [Line("You have nothing that wears out")]

    class Pelts(Gears):
        hint = "Right click: which pelt"

        def title(self) -> str:
            return "Make a piece with a pelt"

        def lines(self) -> list:
            from .trade import name_of
            from . import gear
            part, crafting, out = self.part(), self.trade.crafting, []
            for recipe, r in crafting.open_here().items():
                if part.optional(r["item"]):
                    q = gear.quality_of_recipe(recipe, r["item"]) if "craft" in part.words else 0
                    word = f"{gear.QUALITIES[q]} " if q else ""
                    out.append((name_of(r["item"]), q, Line(f"{word}{name_of(r['item'])} >",
                                go=lambda k=recipe: self.window.turn(Which(self.window, self.number, self, k)))))
            return [line for _n, _q, line in sorted(out, key=lambda x: x[:2])] or [Line("You know no such recipe that is made here")]

    class Which(Gears):
        hint = "Right click a pelt: make it"

        def __init__(self, window, number, home, recipe: str) -> None:
            super().__init__(window, number, home)
            self.recipe = recipe

        def _r(self) -> dict:
            from .crafting import recipes
            return recipes()[self.recipe]

        def title(self) -> str:
            from .trade import name_of
            return name_of(self._r()["item"])

        def lines(self) -> list:
            from . import materials                      # ALTA_STATION_WORK=boxes: crafting takes from the cabinet too
            from .trade import name_of
            part, r, out = self.part(), self._r(), []
            for pelt in part.optional(r["item"]):
                if materials.have(self.trade, pelt) >= 1:
                    out.append(Line(f"With {name_of(pelt)}", act=lambda p=pelt: self._make(p)))
                    kind = next(k for k in _kinds(r["item"]) if part.pelts.bonus(pelt, k) is not None)
                    out.append(Line("- " + _words(part.pelts.told(pelt, kind))))
            out = out or [Line("You have no pelt that does something for it")]
            out.append(Line("It also takes:"))
            for keys, n in r["costs"]:
                first = keys if isinstance(keys, str) else keys[0]
                there = materials.have(self.trade, keys)
                out.append(Line(f"- {n:g} {name_of(first)} (you have {there:g})", item=(first, n), iconed=f"- {name_of(first)} (you have {there:g})",
                                short=f"- {n:g} {name_of(first)} " + ("(you have it)" if there >= n else "(you lack some)")))
            return out

        def _make(self, pelt: str) -> str:
            return self.trade.crafting.start(self.recipe, 1, picked=[pelt])

    class Bench(Gears):
        hint = "Right click: go there"

        def title(self) -> str:
            from .trade import name_of
            return name_of(self.trade.placing.up[self.number])

        def lines(self) -> list:
            return other_pages(self.window, self.number) + bench_lines(self.window, self.number, self)

        def fixed(self) -> list:
            return []

    return {"repair": Repair, "mine": Mine, "pelts": Pelts, "bench": Bench}


def _kinds(item: str) -> tuple:
    from .gear import kinds_of
    return kinds_of(item)


SAID = {"DamageIncrease_Throwing": "thrown damage", "ProjectileSpeed_Throwing": "throwing speed", "SprintSpeed": "sprint",
        "CanSprintWhileInjured": "", "Climbing_ClimbingStaminaDrainMulti": "climbing effort (no effect yet)",
        "Weapon_ReloadSpeedMulti": "reload speed", "HorseTrait_ReloadSpeedWhileMountedMulti": "reload speed in the saddle",
        "HorseTrait_DamageToHorseFromTramplingMulti": "harm to the horse in a charge", "HorseTrait_RiderFallingDamageMulti": "harm of a fall in the saddle",
        "DirewolfPeltRecoveryChance": "chance to get up by yourself when you are down", "Weapon_RateOfFireMulti": "rate of fire",
        "Weapon_ADSTimeMulti": "", "Weapon_ADSMovementSpeedMulti": "", "Durability_Increase": "durability", "Repairability_Increase": "",
        "MeleeDamageMulti": "damage of a blow", "Weapon_MeleeSwingSpeedMulti": "swing speed (no effect yet)"}


# Which switch and word gives a stat its effect; without it the row says so.
_NOT_YET = " (no effect yet)"


def _works(stat: str) -> bool:
    from . import body_moves, body_rules
    return {"SprintSpeed": lambda: "gear" in body_moves.chosen(), "sprint while carrying": lambda: "carry" in body_moves.chosen(),
            "DirewolfPeltRecoveryChance": lambda: body_rules.on("wolf")}.get(stat, lambda: True)()


def _words(says: str) -> str:
    """PeltBonuses.told in words a player reads: "Weapon_ReloadSpeedMulti +0.2" is "+20% reload speed"."""
    out = []
    for bit in says.split(": ", 1)[-1].split(", "):
        stat, _, value = bit.partition(" ")
        if stat not in SAID:
            out.append(bit if _works(bit) else bit + _NOT_YET)
        elif SAID[stat]:
            out.append(f"{100 * float(value):+.0f}% {SAID[stat]}" + ("" if _works(stat) else _NOT_YET))
    return ", ".join(out)


def bench_lines(window, number: int, back) -> list:
    """The rows of this file at a workbench; `back`: the page that shows them."""
    from .shop_pages import Line
    part, made, out = _gear(), _page_class(), []
    if part is None:
        return out
    if part.wear is not None:
        out.append(Line("Repair your gear >", go=lambda: window.turn(made["repair"](window, number, back, False))))
    if part.pelts is not None and window.trade.placing.up.get(number) == "workbench":
        out.append(Line("Make a piece with a pelt >", go=lambda: window.turn(made["pelts"](window, number, back))))
    return out + [Line("Your gear >", go=lambda: window.turn(made["mine"](window, number, back)))]


def other_pages(window, number: int) -> list:
    """What another module shows at the same bench (shop_pages.THINGS): its page is one row further on, not lost."""
    from . import shop_pages
    for more in shop_pages.THINGS:
        if more is not _thing and (page := more(window, number)) is not None:
            return [shop_pages.Line("Make things here >", go=lambda: window.turn(page))]
    return []


# --- the two hooks of shop_pages.py ----------------------------------------------------------------------------------------
def _thing(window, number: int):
    """F at something the player put up: the page of a workbench, or None."""
    from .trade import data
    part, key = _gear(), window.trade.placing.up.get(number)
    if part is None or (data()["placed"].get(key) or {}).get("station") not in BENCHES:
        return None
    return _page_class()["bench"](window, number, None)


def _keeper(window) -> list:
    from .shop_pages import Line
    part = _gear()
    if part is None or part.wear is None:
        return []
    number = window.keeper
    return [Line("Repair your gear >", go=lambda: window.turn(_page_class()["repair"](window, number, None, True)))]


def repair_page(window):
    """What this shopkeeper mends, as a page of its own; None: nothing wears out. For shop_pages.repair_tab."""
    part = _gear()
    return None if part is None or part.wear is None else _page_class()["repair"](window, window.keeper, None, True)


def joined(_server) -> None:
    """ds/server.py, by name in _join_windows. The two functions ask for the switch and the newest join themselves."""
    if enabled():
        from . import shop_pages
        shop_pages.also(keeper=_keeper)
        if _thing not in shop_pages.THINGS:              # the first: another page of the bench is a row of this one
            shop_pages.THINGS.insert(0, _thing)
        if not shop_pages.enabled():
            log.warning("[GEAR] %s shows nothing without %s=1", SWITCH, shop_pages.SWITCH)
