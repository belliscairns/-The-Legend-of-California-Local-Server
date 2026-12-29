"""Rows and pages of the list window for one's animals (swarm 13, worker 10, 25 December 2026). The window, its rows and its clicks are
those of shop_pages.py and ranch.py (the form was SEEN); only the words are new. NOT SEEN in the game.

  ALTA_HORSE_PAGES=1    Y beside one's horse opens its page, "Manage Stables" without the table (READ: Y is the game's "Horse
                        Overview"; farther off Y calls the horse, as before), and there is "Saddlebags >": what is in them, a right
                        click takes it out, "Put something in". Needs ALTA_RANCH_PAGE=1 and ALTA_WINDOW_PAGES=1.
  With ALTA_HORSE_RULES also: `several` "My other animals >" at the table, with "Make Active" and "Remove" (it asks once more, as the
  game does); `level` "Give a star >"; `tack` "Mend the saddle"; `traits` its traits, by the names the wiki has for them."""
from __future__ import annotations

import logging

from . import horse_rules, horses
from .company_page import CompanyPage, fit
from .durability import LIFETIME_SCALAR
from .shop_pages import Line, _by_name, _free, _in_hands

log = logging.getLogger("ds.stable_list")


def _more(stable) -> bool:
    return isinstance(stable, horse_rules.MoreStable)


def rows(page, stable) -> list[Line]:
    """HOOK: ranch.Stables.lines, before "Name it"."""
    if not _more(stable) or stable.animal is None:
        return []
    out, a = [], stable.animal
    if horse_rules.pages() and not a.away and a.alive:
        out.append(page.to(f"Saddlebags ({stable.slots_used()} of {a.bag_slots}) >", lambda: Bags(page), short="Saddlebags >"))
    if stable.stars_to_give():
        out.append(page.to("Give a star >", lambda: Stars(page)))
    if "several" in stable.words and page.number != stable.number:       # at the table only
        out.append(page.to(f"My animals: {1 + len(stable.others)} >", lambda: Animals(page), short="My animals >"))
    if "traits" in stable.words:
        out += [Line(f"- Trait: {horse_rules.spoken(name)}") for name in a.traits]
    return out


def gear_rows(stable) -> list[Line]:
    """HOOK: ranch.Gear.lines: how worn a piece is, and what mends it."""
    from .ranch import _done
    from .trade import name_of
    if not _more(stable) or "tack" not in stable.words or stable.animal is None:
        return []
    out = []
    for slot, row in stable.animal.gear.items():
        most = stable._gear_data()[0].get(row["key"], {}).get("max")
        if most and row.get("now") is not None and row["now"] < float(most):
            out.append(Line(f"- The {slot}: {row['now']:.0f} of {float(most):.0f} left", short=f"- The {slot} is worn"))
            cost = stable.mending(slot)
            if cost is not None:
                needs = ", ".join(f"{count:g} {name_of(key)}" for key, count in cost["materials"].items())
                out.append(Line(fit(f"Mend the {slot}: {needs}"), act=_done(stable, lambda slot=slot: stable.mend(slot)),
                                short=f"Mend the {slot}"))
    return out


class _Of(CompanyPage):
    """A page that one comes to from another, about the active animal."""

    def __init__(self, of) -> None:
        super().__init__(of.window, of.number, of)

    @property
    def stable(self):
        from .ranch import _stable
        stable = _stable()
        if stable is None or stable.animal is None:
            raise KeyError("no animal")                  # the window closes
        return stable

    def fixed(self) -> list[Line]:
        return [self.back("Back", self.home)]


class Bags(_Of):
    hint = "Right click: take it out"

    def title(self) -> str:
        return fit(f"Saddlebags of {self.stable.animal.name}")

    def lines(self) -> list[Line]:
        from .trade import name_of, pieces
        stable = self.stable
        if stable.gear_on and "back" not in stable.animal.gear:
            return [Line("It wears no bags")]
        held = list(_kinds(stable.animal).items())
        out = [Line(pieces(count, key), act=lambda key=key: self._take([key]), short=name_of(key)) for key, count in held]
        if len(out) > 1:
            out.insert(0, Line("Take everything", act=lambda: self._take([key for key, _ in held])))
        return out or [Line("They are empty")]

    def _take(self, keys: list) -> str:
        """Stack by stack, so that a part comes when not all of it has room."""
        from .storage import _stack
        from .trade import pieces
        stable, came, stays, why = self.stable, {}, False, ""
        for key in keys:
            while (there := _kinds(stable.animal).get(key, 0.0)) > 0:
                part = min(there, _stack(key))
                why = stable.unstow(key, part)
                now = _kinds(stable.animal).get(key, 0.0)
                if now >= there:
                    stays = True
                    break
                came[key] = came.get(key, 0) + there - now
        if not came:
            raise ValueError(why.rstrip(".") or "It is not in there any more")
        return f"Out of the bags: {', '.join(pieces(n, k) for k, n in came.items())}." + (
            " Your backpack is full: the rest stays there." if stays else "")

    def fixed(self) -> list[Line]:
        stable = self.stable
        more = [] if stable.gear_on and "back" not in stable.animal.gear else [Line(
            f"Put something in ({stable.slots_used()} of {stable.animal.bag_slots} used) >", go=lambda: self.window.turn(PutIn(self)),
            short="Put something in >")]
        return more + super().fixed()


def _kinds(animal) -> dict[str, float]:
    """{item: how many} in its bags: with ALTA_BOX_WEAR each worn thing lies in a slot of its own."""
    out: dict[str, float] = {}
    for key, count, *_ in animal.bags:
        out[key] = out.get(key, 0.0) + count
    return out


def _storable(server, bag) -> dict[str, float]:
    """What can go into the saddlebags and come out the same: the bags keep names and numbers only. OURS: a kind of which a piece is in
    the hand, worn, loaded or fitted with parts is not offered at all."""
    book = getattr(getattr(server, "gameplay", None), "durability", None)
    mods = getattr(getattr(server, "weapon_mods", None), "on", None) or {}
    loaded = getattr(getattr(server, "body_anim", None), "put_away", None) or {}
    free, held, own = _free(bag), _in_hands(bag), set()
    from . import box_wear
    keeps = box_wear.on()                                # then the bags keep a thing as it is
    for entity, key, _count in bag.slots.values():
        row = book.state.get(entity) if book is not None else None
        worn = row is not None and (row["now"] < book.most(key) or row["life"] < book.most(key) * float(
            book.items[key].get("lifetime_scalar") or LIFETIME_SCALAR) - 1.0)
        if entity in held or loaded.get(entity) or (worn or mods.get(entity)) and not (keeps and box_wear.alone(key)):
            own.add(key)
    return {key: count for key, count in free.items() if key not in own}


class PutIn(_Of):
    hint = "Right click: put it in"

    def _mine(self) -> dict[str, float]:
        return _storable(self.stable.server, self.trade.bag)

    def title(self) -> str:
        return "Into the saddlebags"

    def lines(self) -> list[Line]:
        from .ranch import _done
        from .trade import name_of, pieces
        stable = self.stable
        return [Line(pieces(count, key), act=_done(stable, lambda key=key: self._put(key)), short=name_of(key))
                for key, count in _by_name(self._mine()) if count >= 1] or [Line("You have nothing for it")]

    def _put(self, key: str) -> str:
        """All of it, or as many stacks as there is room for."""
        from .storage import _stack
        stable = self.stable
        said, whole = "", self._mine().get(key, 0)
        while (left := self._mine().get(key, 0)) >= 1:
            said = stable.stow(key, min(left, _stack(key)))
            if self._mine().get(key, 0) >= left:
                break
        gone = whole - self._mine().get(key, 0)
        if gone <= 0:
            return said
        from .trade import pieces
        return f"{pieces(gone, key)} into the bags." + (" It is full now." if gone < whole else "")


class Stars(_Of):
    hint = "Right click: one star more"

    def title(self) -> str:
        n = self.stable.stars_to_give()
        return f"{n} star{'s' if n != 1 else ''} to give"

    def lines(self) -> list[Line]:
        from .ranch import _done
        stable = self.stable
        more = stable.stars_to_give() > 0
        return [Line(f"{stat.capitalize()}: {horse_rules.star(stable.animal, stat)} of 5",
                     act=_done(stable, lambda stat=stat: stable.give_star(stat)) if more else None) for stat in horses.STATS]


class Animals(_Of):
    """READ DR_PlayerStables_Controller: one's horses, ACTIVE or INACTIVE."""
    hint = "Click one"

    def title(self) -> str:
        return "My Stable"

    def lines(self) -> list[Line]:
        stable = self.stable
        out = [Line(fit(stable.animal.name, f", {stable.animal.kind}: ACTIVE >"), go=lambda: self._to(stable.animal))]
        return out + [Line(fit(one.name, f", {one.kind}: {'INACTIVE' if one.alive else 'hurt'} >"), go=lambda one=one: self._to(one))
                      for one in stable.others]

    def _to(self, animal) -> None:
        self.window.turn(One(self, animal.id))


class One(_Of):
    hint = "Right click: do it"

    def __init__(self, of, ident: int) -> None:
        super().__init__(of)
        self.ident, self.sure = ident, False

    def _animal(self):
        stable = self.stable
        found = next((o for o in [stable.animal, *stable.others] if o.id == self.ident), None)
        if found is None:
            raise KeyError(self.ident)
        return found

    def title(self) -> str:
        return fit(self._animal().name)

    def lines(self) -> list[Line]:
        from .ranch import _done
        stable, a = self.stable, self._animal()
        out = []
        if self.sure:                                    # READ: the game asks before it takes a horse away
            return [Line(fit(f"Yes, let {a.name} go for good"), act=self._let_go), Line("No, keep it", act=self._keep)]
        if a is not stable.animal:
            out.append(Line("Make Active", act=_done(stable, lambda: stable.make_active(a.id, self._beside()))))
        out.append(Line("Remove", act=self._ask))
        out.append(Line(f"- Bond level {horses.level_of(a.bond)} of {len(horses.LEVEL_SHARES)}"))
        out += [Line(f"- {k.capitalize()}: {horse_rules.star(a, k)} of 5") for k in horses.STATS]
        return out + [Line(f"- Trait: {horse_rules.spoken(name)}") for name in a.traits]

    def _beside(self) -> tuple:
        from . import footing
        x, y, z = self.trade.world.player.position
        return footing.beside((x, y, z), x + self.stable.rules["summon_side"], y)

    def _ask(self) -> str:
        self.sure = True
        return ""

    def _keep(self) -> str:
        self.sure = False
        return ""

    def _let_go(self) -> str:
        stable, page = self.stable, self.home
        many = 1 + len(stable.others)
        said = stable.let_go(self.ident)
        self.sure = False
        if (stable.animal is not None) + len(stable.others) == many:
            raise ValueError(said.rstrip("."))
        self.window.page = page if stable.animal is not None else page.home
        return said


def open_overview(server, stable) -> bool:
    """Y beside the horse. -> the page is open."""
    trade = getattr(server, "trade", None)
    if trade is None:
        return False
    try:
        from . import ranch, shop_pages, shop_window
        if not ranch.on() or not shop_pages.enabled():
            return False
        window = shop_window.current(trade)
        return bool(window.show_page(ranch.Stables(window, stable.number)))
    except Exception as ex:  # noqa: BLE001 - then Y calls the horse, as it did
        log.warning("[STABLE LIST] no page: %s: %s", type(ex).__name__, ex)
        return False
