"""The pages of station_work.py in the list window (shop_pages.py): F at a station, F at a workbench.

Nothing here is a new form for the game: a title and rows, the window that was SEEN. The rules are all in station_work.py; what a page
shows is asked anew each time it is drawn. OURS: every word and the order.

  a station      what is being made, what is ready (a right click takes it), what it can make, its fuel, its upgrades
  a recipe       right click makes 1, 5 or as many as the materials last; what it takes; which wood or meat goes in
  a workbench    what one has the materials for, and everything by its tier; the player crafts there himself (crafting.py, with its bar)"""
from __future__ import annotations

from . import station_work, trade as _trade
from .shop_pages import Line, Page, Upgrade
from .trade import Refused, name_of, pieces


def page(window, number: int):
    """What shop_pages.also takes: the page of this thing, or None."""
    part = station_work.of(window.trade)
    if part is None:
        return None
    if part.is_auto(number):
        return StationPage(window, number, part)
    key = window.trade.placing.up.get(number)
    if not station_work.has("bench") or key is None:
        return None
    if key == station_work.CARPENTER:
        from . import build_menu
        menu = build_menu._of(window.world)
        return build_menu.Groups(menu, number) if menu is not None else None
    word = part.word(number)
    return BenchPage(window, number, part, word) if word in station_work.BENCHES else None


GUNS = [("weapon_mod_" + k, item) for k, item in (         # a mod's name does not say its gun; its recipe's key does
        ("rifle_bolt", "rifle_bolt_action"), ("rifle", "rifle_lever_action"), ("shotgun_pump", "shotgun_pump"), ("shotgun", "shotgun_double_barrel"),
        ("sapistol", "pistol_single_action"), ("dapistol", "pistol_double_action"), ("recurve_bow", "recurve_bow"), ("repeater_carbine", "rifle_repeater"))]


def names(keys) -> dict[str, str]:
    """{recipe: its name}; two ways to the same thing are told apart by what goes in."""
    from .crafting import recipes
    plain = {r: name for r in keys if "DNT" not in (name := station_work.recipe_name(r))}      # "Not Yet Implemented", the game says
    many = {n for n in plain.values() if list(plain.values()).count(n) > 1}
    out: dict[str, str] = {}
    for recipe, name in plain.items():
        costs = recipes()[recipe]["costs"]
        if name in many and costs:
            first = costs[0][0]
            gun = next((g for start, g in GUNS if recipe.startswith(start)), None)
            name = f"{name} ({name_of(gun or (first if isinstance(first, str) else first[0]))})"
        out[recipe] = name
    return out


class _Own(Page):
    """A page over another one. `work`: station_work._show_again fills the window again when it is open."""

    def __init__(self, of: Page) -> None:
        super().__init__(of.window, of.number)
        self.of, self.work = of, of.work

    def fixed(self) -> list[Line]:
        return [self.back("Back", self.of)]


class StationPage(Page):
    hint = "Right click: take what is ready"

    def __init__(self, window, number: int, work) -> None:
        super().__init__(window, number)
        self.work = work

    def title(self) -> str:
        return name_of(self.work.key_of(self.number) or "")       # KeyError or empty: it is gone

    def lines(self) -> list[Line]:
        work, number = self.work, self.number
        machine, out = work.machine(number), []
        state, left = work.state(machine, number), sum(machine.left().values())
        if left:
            what = "Working" if state == "work" else station_work.STATES[state].capitalize()
            out.append(Line(f"{what}: {left} to make >", go=lambda: self.window.turn(QueuePage(self)), short=f"{what} >"))
        there = machine.out.items()
        if len(there) > 1:
            out.append(Line("Take everything", act=lambda: work.collect(number)))
        out += [Line(f"Take {pieces(n, k)}", act=lambda k=k: work.collect(number, k), short=f"Take {name_of(k)}") for k, n in there.items()]
        makes = work.makes(number)
        called = names(makes)
        for recipe in sorted(called, key=lambda r: (bool(makes[r]), called[r].lower())):
            out.append(Line(("Locked: " if makes[recipe] else "") + called[recipe] + " >",
                            go=lambda r=recipe: self.window.turn(RecipePage(self, r, called[r]))))
        return out or [Line("Nothing is made here")]

    def fixed(self) -> list[Line]:
        from . import upgrades
        work, number, out = self.work, self.number, []
        fire, part = work.fire(number), upgrades.of(self.trade)
        if fire is not None:
            word = "none" if fire.empty() and fire.active is None else f"{fire.count():g} in it"
            out.append(Line(f"Fuel: {word} >", go=lambda: self.window.turn(FuelPage(self)), short="Fuel >"))
        rows = upgrades.data().get(self.trade.placing.up.get(number)) if part is not None else None
        if rows:
            out.append(Line(f"Upgrades: {part.level(number)} of {len(rows)} >", go=lambda: self.window.turn(UpgradePage(self, part))))
        return out


class QueuePage(_Own):
    hint = "Right click: stop it, all comes back"

    def title(self) -> str:
        return "Work to do"

    def lines(self) -> list[Line]:
        work, number = self.work, self.number
        machine = work.machine(number)
        out = [Line(f"{n} times {station_work.recipe_name(r)}", act=lambda r=r: work.stop(number, r), short=station_work.recipe_name(r))
               for r, n in machine.left().items()]
        if not out:
            return [Line("Nothing is left to make")]
        state = work.state(machine, number)
        if state == "work":
            out.append(Line(f"- About {_about(work.seconds_left(machine, number))} in all", short="- It is at work"))
        else:
            out.append(Line(f"- It stands still: {station_work.STATES[state]}"))
        for name, faster, _ in work.buffs(number):
            out.append(Line(f"- {name}: {100 * faster:.0f}% faster"))
        craft = work.kitchen(number)[0]
        if craft:
            out.append(Line(f"- Kitchen Craft {craft}: better meals"))
        return out


def _about(seconds: float) -> str:
    """In few different words: each text takes a number."""
    for step, most in ((10, 60), (30, 300), (60, 1800)):
        if seconds <= most:
            n = max(step, step * -(-int(seconds) // step))
            return f"{n} s" if n < 60 else f"{n / 60:g} min"
    return f"{10 * -(-int(seconds) // 600)} min"


class RecipePage(_Own):
    hint = "Right click: make it"

    def __init__(self, of: Page, recipe: str, name: str) -> None:
        super().__init__(of)
        self.recipe, self.name, self.picked = recipe, name, {}     # picked: {the line of the recipe: the kind the player wants}

    def title(self) -> str:
        return self.name

    def costs(self) -> list:
        from .crafting import recipes
        return [[self.picked.get(i, keys), n] for i, (keys, n) in enumerate(recipes()[self.recipe]["costs"])]

    def why(self) -> str:
        if isinstance(self.of, StationPage):
            return self.work.makes(self.number).get(self.recipe, "")
        from . import learning
        part = learning.now()
        return part.missing(self.recipe) if part is not None else ""

    def most(self) -> int:
        from . import materials
        from .crafting import MOST
        costs, low, high = self.costs(), 0, MOST
        while low < high:
            mid = (low + high + 1) // 2
            low, high = (low, mid - 1) if materials.plan(self.trade, costs, mid)[1] else (mid, high)
        logs = 0 if self.picked else len(self.trade.crafting._logs(costs, MOST))
        return min(MOST, low + logs)

    def make(self, times: int) -> str:
        if isinstance(self.of, StationPage):
            return self.work.start(self.number, self.recipe, times, tuple(self.picked.values()))
        return self.trade.crafting.start(self.recipe, times, picked=tuple(self.picked.values()))

    def lines(self) -> list[Line]:
        from . import materials
        from .crafting import recipes
        row, out, why = recipes()[self.recipe], [], self.why()
        if why:
            out += station_work.locked_rows(why)
        else:
            most = self.most()
            whole = row["item"] not in _items()          # a thing that goes up at once: one at a time
            for n in [1] if whole else sorted({1, 5, max(1, most)}):
                if n == 1 or n <= most:
                    out.append(Line(f"Make {n}" if n in (1, 5) else f"Make {n}, all you can", act=lambda n=n: self.make(n), short=None if n in (1, 5) else "Make all you can"))
        if row["count"] != 1 and not row.get("table"):
            out.append(Line(f"- Each time {pieces(row['count'], row['item'])}"))
        for i, (keys, count) in enumerate(self.costs()):
            first = keys if isinstance(keys, str) else keys[0]
            choice = not isinstance(row["costs"][i][0], str) and len(row["costs"][i][0]) > 1
            more = " or alike" if choice and i not in self.picked else ""
            there = materials.have(self.trade, keys)
            out.append(Line(f"- {count:g} {name_of(first)}{more} (you have {there:g})" + (" >" if choice else ""), item=(first, count),
                            iconed=f"- {name_of(first)}{more} (you have {there:g})" + (" >" if choice else ""),
                            short=f"- {count:g} {name_of(first)}{more} " + ("(you have it)" if there >= count else "(you lack some)") + (" >" if choice else ""),
                            go=(lambda i=i: self.window.turn(KindPage(self, i))) if choice else None))
        return out


def _items() -> dict:
    from . import inventory
    return inventory.ITEMS


class KindPage(_Own):
    """Which of the things that fit shall go in."""
    hint = "Click the one to use"

    def __init__(self, of: RecipePage, line: int) -> None:
        super().__init__(of)
        self.line = line

    def title(self) -> str:
        return f"For {self.of.name}"

    def _pick(self, key) -> None:
        self.of.picked.pop(self.line, None)
        if key is not None:
            self.of.picked[self.line] = key
        self.window.turn(self.of)

    def lines(self) -> list[Line]:
        from . import materials
        from .crafting import recipes
        out = [Line("Any of them", go=lambda: self._pick(None))]
        for key in recipes()[self.of.recipe]["costs"][self.line][0]:
            there = materials.have(self.trade, key)
            if there >= 1 and key not in self.of.picked.values():
                out.append(Line(f"{name_of(key)} (you have {there:g})", go=lambda k=key: self._pick(k), short=name_of(key)))
        return out if len(out) > 1 else [Line("You have none of them")]


class FuelPage(_Own):
    hint = "Right click: put it in"

    def title(self) -> str:
        return f"Fuel: {self.of.title()}"

    def lines(self) -> list[Line]:
        from .stations import FUELS, fits
        from .shop_pages import _by_name, _free
        work, number = self.work, self.number
        fire, key, out = work.fire(number), work.key_of(number), []
        if fire is None:
            return [Line("It burns nothing")]
        if fire.active:
            faster = FUELS[fire.active].faster
            out.append(Line(f"- {name_of(fire.active)} burns" + (f", {100 * faster:.0f}% faster" if faster else "")))
        for fuel, n in _by_name(_of_slots(fire)):
            out.append(Line(f"- In it: {pieces(n, fuel)}", short=f"- In it: {name_of(fuel)}"))
        mine = [(k, n) for k, n in _by_name(_free(self.trade.bag)) if fits(key, k) and n >= 1]
        for fuel, n in mine:
            for count in dict.fromkeys((min(10, int(n)), int(n))):
                out.append(Line(f"Put in {pieces(count, fuel)}", act=lambda f=fuel, c=count: self._put(f, c), short=f"Put in {name_of(fuel)}"))
        if not mine:
            out.append(Line("You carry no fuel for it"))
            out += [Line(f"- It takes {name_of(f)}") for f in _plain_first(key)[:4]]
        return out

    def _put(self, fuel: str, count: int) -> str:
        from . import stations
        said = stations.of(self.trade).add_fuel(self.number, fuel, float(count))
        self.work.went_on(self.number)
        return said

    def _out(self) -> str:
        from . import stations
        said = stations.of(self.trade).empty_fuel(self.number)
        self.trade.changed()
        self.work.went_on(self.number)
        return said

    def fixed(self) -> list[Line]:
        fire = self.work.fire(self.number)
        out = [Line("Take the fuel out", act=self._out)] if fire is not None and not fire.empty() else []
        return out + super().fixed()


def _of_slots(fire) -> dict[str, float]:
    out: dict[str, float] = {}
    for fuel, n in fire.slots.values():
        out[fuel] = out.get(fuel, 0.0) + n
    return out


def _plain_first(key: str) -> list[str]:
    from .stations import FUELS, fits
    seen = {}
    for fuel in sorted(FUELS, key=lambda f: ("special" in f, f != "timber_base")):
        if fits(key, fuel):
            seen.setdefault(name_of(fuel), fuel)
    return list(seen.values())


class UpgradePage(Upgrade):
    """The page of shop_pages, with the way back."""

    def __init__(self, of: StationPage, part) -> None:
        super().__init__(of.window, of.number, part)
        self.of, self.work = of, of.work

    def fixed(self) -> list[Line]:
        return [self.back("Back", self.of)]


class BenchPage(Page):
    """A workbench: the player makes it himself, on the spot (crafting.Crafting), so there is no queue and nothing to collect.
    `tier`: None: what the materials are there for; else everything of that tier."""
    hint = "Click one to see what it takes"

    def __init__(self, window, number: int, work, word: str, tier: int | None = None, of=None) -> None:
        super().__init__(window, number)
        self.work, self.bench, self.tier, self.of = work, word, tier, of

    def title(self) -> str:
        return name_of(self.trade.placing.up[self.number]) + (f", tier {self.tier}" if self.tier is not None else "")

    def _rows(self) -> dict:
        from .crafting import recipes
        return {r: row for r, row in recipes().items() if self.bench in row["by"]}

    def lines(self) -> list[Line]:
        from . import learning, materials
        rows, part, out = self._rows(), learning.now(), []
        if self.tier is None:
            job = self.trade.crafting.job
            if job is not None:
                out.append(Line("Stop what you are making", act=self.trade.crafting.stop))
            rows = {r: row for r, row in rows.items() if not materials.plan(self.trade, row["costs"])[1] and not (part and part.missing(r))}
        else:
            rows = {r: row for r, row in rows.items() if int(row.get("tier") or 0) == self.tier}
        called = names(rows)
        for recipe in sorted(called, key=lambda r: called[r].lower()):
            locked = "Locked: " if self.tier is not None and part and part.missing(recipe) else ""
            out.append(Line(f"{locked}{called[recipe]} >", go=lambda r=recipe: self.window.turn(RecipePage(self, r, called[r]))))
        return out or [Line("You lack the materials for all of it")]

    def fixed(self) -> list[Line]:
        if self.of is not None:
            return [self.back("Back", self.of)]
        tiers = sorted({int(row.get("tier") or 0) for row in self._rows().values()})
        return [Line(f"Everything of tier {t} >", go=lambda t=t: self.window.turn(BenchPage(self.window, self.number, self.work, self.bench, t, self)))
                for t in tiers]
