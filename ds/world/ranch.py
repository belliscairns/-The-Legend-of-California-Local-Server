"""The ranch: its name at the top right, its page, and the table at the stables (24 December 2026).

  ALTA_RANCH_NAME=1    on one's own land the first line at the top right is "<name>'s Company Ranch" (the tent: "<name> Camp")
                       instead of the region; the area with the colour of its danger stays the second. Needs ALTA_HUD_TRACK=area:
                       the same two texts in the same form (SEEN, runs 030958 and 031330), only another first text.
  ALTA_RANCH_PAGE=1    F at the ranch's post or the tent opens its page: size, things, members, comfort, houses, what one may do,
                       and the ways to the company's challenges, the stables and the build menu. F at a "Manage Stables" table (put
                       up from the backpack, or the one a built Stables has) opens "Manage Stables": which animal is active, call,
                       put away, feed, follow, gear, name. Needs ALTA_WINDOW_PAGES=1. The table of a built Stables is one more thing
                       in the world, the picture 4114 in the form every thing that is put up has.
Off: nothing of this runs and the bytes are the same.

READ (emulator_out/swarm4/game-side/reader/out):
  DR_Player_LocationManager.txt part RootScript_ClientData states 4 to 10: DisplayedZoneName = ClaimName ?? the zone's name; the sub
    zone and its colour stay. DR_LandClaim.txt states 10 and 115: the claim's name is "{the owner's name} {type}", the owner's name
    the party's CurrentName ("{0}'s Company", DR_Party state 3) or the player's name; the tent is a person's, the ranch the party's.
    Content: STUI_ElandClaimType_MainBase.Name "Ranch", ..._Tent.Name "Camp".
  DR_PlayerStables_Controller.txt: F opens "My Stable" with the horses, ACTIVE or INACTIVE, "Make Active" and "Remove"; empty it says
    "Purchased horses will appear here". DR_Horse.txt line 556: a horse can be named from bond level 2 on.
  data/building.json: the Stables has its table at (620, 140, 0). building.py puts such objects up only for a tent.
OURS: one animal is kept (horses.py), so "put away" is what INACTIVE is; an animal that is put away comes out at the table or when it
is called; calling, feeding and gear on that page; the list of names (the list window has no field for typing: /horse name does it);
"Remove" is not offered, it takes the horse away for good."""
from __future__ import annotations

import logging
import math
import os

from .company_page import CompanyPage, Progress, counted, fit, usable
from .shop_pages import Line
from .. import switches

log = logging.getLogger("ds.ranch")

SWITCH, NAME = "ALTA_RANCH_PAGE", "ALTA_RANCH_NAME"
NUMBERS = range(20300, 20310)                            # announced names of one's land (ANNOUNCING_NUMBERS.md: 20300 to 20399 are ours)
TABLE, STABLES, PICTURE = "player_stables_controller", "building_stables", 4114
MEMBERS_MOST = 4                                         # READ DR_Party: MaxPartySize
RENAME_LEVEL = 2                                         # READ DR_Horse line 556
LOOK = 2.0                                               # seconds
NAMES = ("Buck", "Copper", "Daisy", "Dusty", "Maple", "Ranger", "Shadow", "Whiskey")
MAY = (("build", "Build here"), ("place", "Put things up"), ("interact", "Use what stands here"), ("mine", "Go into the mine"),
       ("respawn", "Wake up here"), ("mark", "Set map marks"), ("move", "Move the claim"))
_now = None


def on(name: str = SWITCH) -> bool:
    return switches.on(name, other=True)


def _player() -> str:
    return switches.text("ALTA_MENUS_NAME") or getattr(getattr(_now, "begun_play", None), "character_name", "") or ""


def name_of_claim(claim) -> str:
    """READ DR_LandClaim state 10. "" for a kind that has no name here."""
    from .company import company_name, plain
    if claim.kind == "ranch":
        return f"{company_name(_player())} Ranch"
    if claim.kind == "tent":
        return f"{plain(_player())[:30].strip()} Camp".strip()
    return ""


def land_name(world, x: float, y: float) -> int | None:
    """HOOK: hud_track._Join.step. The number of the text for the first line while the player is on his own land; else None."""
    if not on(NAME) or _now is None or world is not getattr(_now, "world", None):
        return None
    building = getattr(getattr(getattr(_now, "trade", None), "placing", None), "building", None)
    claim = building.claim_at(x, y) if building is not None else None
    if claim is None:
        return None
    from .hud_track import number_of
    return number_of(name_of_claim(claim), NUMBERS)


# ---- the ranch's page ------------------------------------------------------------------------------------------------
class Ranch(CompanyPage):
    def claim(self):
        building = self.trade.placing.building
        claim = next((c for c in building.claims() if c.number == self.number), None)
        if claim is None:
            raise KeyError(self.number)                  # it is gone, and the window closes
        return claim

    def title(self) -> str:
        return name_of_claim(self.claim())

    @property
    def hint(self) -> str:
        from . import land_access                        # ALTA_LAND_ACCESS: "Public"
        return land_access.name(self.claim()) or ("Company Only" if self.claim().kind == "ranch" else "Personal")        # READ Content: AllowedPermissions0

    def lines(self) -> list[Line]:
        from . import build_menu, building, rest
        claim, b = self.claim(), self.trade.placing.building
        used, limit = b.cap(claim)
        out = []
        if usable():
            out.append(self.to("Company progress >", lambda: Progress(self.window, self.number, self)))
        if _stable() is not None and (claim.kind == "ranch" or _stable().animal is not None):
            out.append(self.to("Manage Stables >", lambda: Stables(self.window, self.number, self)))
        if build_menu.enabled() and b.menu is not None:
            out.append(self.to("Build menu >", lambda: build_menu.Main(b.menu, self.number)))
        out += [self.to("What you may do here >", lambda: May(self)), Line(f"- Size: {claim.size()}"),
                Line(f"- Things: {used}" + (f" of {limit}" if limit else ""), short="- Things put up")]
        if claim.kind == "ranch":
            out.append(Line(f"- Members: 1 of {MEMBERS_MOST}"))
            houses = [k for _, k in b.on_claim(claim) if k in building.data()["buildings"]]
            out.append(counted("- Houses:", f" {len(houses)} of {sum(claim.spec.get('slots', {}).values())}"))
        if rest.now() is not None:
            home = next((value for kind, value, _ in rest.now().homes() if kind == claim.kind), 0.0)
            out.append(Line(f"- Comfort: {home:.0f}, yours {rest.now().comfort():.0f} of {rest.MOST:.0f}", short="- Comfort"))
        from . import ranch_more                         # ALTA_RANCH_MORE: travel, bonus, packing up, a name; none without it
        from . import land_access                        # ALTA_LAND_ACCESS: who may enter; none without it
        return out + ranch_more.page_rows(self, claim) + land_access.rows(self, claim)


class May(CompanyPage):
    """What the game's permissions say about the player here (permission.py)."""

    def __init__(self, of: Ranch) -> None:
        super().__init__(of.window, of.number, of)

    def title(self) -> str:
        return "Permissions"

    @property
    def hint(self) -> str:
        return self.home.hint

    def lines(self) -> list[Line]:
        from . import permission
        self.home.claim()
        return [Line(f"- {words}: {'yes' if permission.allowed(what, self.number, server=_now) else 'no'}") for what, words in MAY]

    def fixed(self) -> list[Line]:
        return [self.back("Back", self.home)]


# ---- the stables -------------------------------------------------------------------------------------------------------
def _stable():
    return getattr(getattr(_now, "gameplay", None), "stable", None) or getattr(_now, "stable", None)


def _done(stable, act):
    """horses.py answers with a sentence in either case: when nothing changed it said why not, and that goes over the rows."""
    def seen():
        return stable.dump(), stable._whistle

    def go() -> str:
        before = seen()
        said = act()
        if seen() == before:
            raise ValueError(said.rstrip("."))
        return said
    return go


class Stables(CompanyPage):
    """The animal, and what one does with it."""
    def title(self) -> str:
        return "Manage Stables"

    @property
    def hint(self) -> str:
        return "Right click: do it"

    def lines(self) -> list[Line]:
        from . import horse_name, horses
        from .trade import have, name_of
        stable = _stable()
        if self.number not in self.trade.world.things:
            raise KeyError(self.number)
        if stable is None or stable.animal is None:
            return [Line("Purchased horses will appear here"), Line("- Stable keepers sell them")]
        a, level = stable.animal, horses.level_of(stable.animal.bond)
        state = "hurt" if not a.alive else "INACTIVE" if a.away else "ACTIVE"
        out = [Line(fit(a.name, f", {a.kind}: {state}"))]
        if a.away:
            out.append(Line("Make Active", act=lambda: stable.take_out(self._beside())))
        else:
            out += [Line("Call it to you", act=_done(stable, stable.call)),
                    Line("Put it into the stables", act=_done(stable, stable.put_away))]
            food = next(iter(stable.rules["food"]))
            fed = a.fed_day == stable._day()
            out.append(Line(f"Feed it: {name_of(food)}", act=_done(stable, stable.feed)) if not fed else Line("- It was fed today"))
            if not fed:
                out.append(Line(f"- You have {have(self.trade.bag, food):g} {name_of(food)}", short=f"- It eats {name_of(food)}"))
            out.append(Line("Stay here" if a.following else "Follow me", act=_done(stable, lambda: stable.follow(not a.following))))
            if stable.gear_on:
                out.append(self.to("Saddle, shoes and bags >", lambda: Gear(self)))
        from . import stable_list                        # ALTA_HORSE_RULES, ALTA_HORSE_PAGES: no row without them
        out += stable_list.rows(self, stable)
        name = horse_name.rows(self, stable)             # ALTA_HORSE_NAMING; None: off
        out += [self.to("Name it >", lambda: Name(self))] if name is None else name
        return out + [Line(f"- Bond level {level} of {len(horses.LEVEL_SHARES)}"),
                      Line(f"- Health: {a.health:.0f} of {a.max_health:.0f}", short="- Health")] \
            + [Line(f"- {k.capitalize()}: {v} of 5") for k, v in a.stats.items() if k != "health"]

    def _beside(self) -> tuple:
        from . import footing
        x, y, z = self.trade.world.player.position
        stable = _stable()
        return footing.beside((x, y, z), x + stable.rules["summon_side"], y)

    def fixed(self) -> list[Line]:
        return [self.back("Back", self.home)] if self.home is not None else []


class Gear(CompanyPage):
    def __init__(self, of: Stables) -> None:
        super().__init__(of.window, of.number, of)

    def title(self) -> str:
        return "Saddle, shoes and bags"

    @property
    def hint(self) -> str:
        return "Right click: put on, take off"

    def lines(self) -> list[Line]:
        from .trade import name_of
        stable = _stable()
        if stable is None or stable.animal is None:
            raise KeyError("no animal")
        a, open_now, out = stable.animal, stable.open_slots(), []
        for slot in stable.gear_slots():
            row = a.gear.get(slot)
            if row is not None:
                out.append(Line(fit(f"{slot.capitalize()}: {name_of(row['key'])}"), act=_done(stable, lambda slot=slot: stable.strip(slot))))
            else:
                out.append(Line(f"- {slot.capitalize()}: " + ("empty" if slot in open_now else f"opens at bond level {stable.rules['slot_level'][slot]}")))
        for key in sorted({key for _, key, _ in self.trade.bag.slots.values() if stable.slot_for(key)} | {row["key"] for row in stable.spare}):
            out.append(Line(fit(f"Put on: {name_of(key)}"), act=_done(stable, lambda key=key: stable.wear(key))))
        from . import stable_list
        out += stable_list.gear_rows(stable)
        return out

    def fixed(self) -> list[Line]:
        return [self.back("Back", self.home)]


class Name(CompanyPage):
    def __init__(self, of: Stables) -> None:
        super().__init__(of.window, of.number, of)

    def title(self) -> str:
        return "Name Horse"

    @property
    def hint(self) -> str:
        return "Right click: that is its name"

    def lines(self) -> list[Line]:
        from .horses import level_of
        stable = _stable()
        if stable is None or stable.animal is None:
            raise KeyError("no animal")
        if level_of(stable.animal.bond) < RENAME_LEVEL:
            return [Line(f"It can be named from bond level {RENAME_LEVEL} on"), Line("- Feeding and riding raise the bond")]
        return [Line(name, act=lambda name=name: self._call_it(name), chosen=name == stable.animal.name) for name in NAMES]

    def _call_it(self, name: str) -> str:
        from . import horse_name
        if horse_name.level():
            said = horse_name.give(_stable().animal, name)
            self.window.page = self.home
            return said
        _stable().animal.name = name
        self.window.page = self.home
        return f"It is called {name} now."

    def fixed(self) -> list[Line]:
        return [Line("- Any other name: /horse name and the name"), self.back("Back", self.home)]


# ---- the table ----------------------------------------------------------------------------------------------------------
def tables(building) -> dict:
    """{the table of a built Stables: that Stables}; they stay with a kept world."""
    if not hasattr(building, "_stables_tables"):
        building._stables_tables = {}
    here = building._stables_tables
    for table in [t for t, n in here.items() if t not in building.world.things or building.placing.up.get(n) != STABLES]:
        del here[table]
    return here


def look(placing) -> None:
    """The built Stables get their table; every table has its button."""
    from . import building as rules
    from . import prompts
    building = placing.building
    here = tables(building)
    for number, key in list(placing.up.items()):
        if key == STABLES and number in placing.world.things and number in building.parts and number not in here.values():
            thing = placing.world.things[number]
            origin, yaw = building.origin(key, thing)
            at = next((o["at"] for o in rules.data()["buildings"][key].get("objects", ()) if o["key"] == TABLE), None)
            table = building._stand(PICTURE, building._at(origin, yaw, at), yaw) if at is not None else None
            if table is not None:
                building.parts[number].append(table)     # it goes with the house
                here[table] = number
                log.info("[RANCH] the stables %d have their table, entity %d", number, table)
    if not prompts.on():
        return
    prompts.KINDS.setdefault("stables", prompts.Kind((prompts.GAME, "DR_PlayerStables_Controller.InteractPrompt"), 0.0,
                                                    (prompts.CONTENT, "Item_PlayerStables_Controller.Name"), dot=(0.0, 0.0, 90.0)))
    for number in [*here, *(n for n, k in placing.up.items() if k == TABLE and n in placing.world.things)]:
        button = prompts.shown(placing.world, number)
        if button is None or button.kind != "stables":
            prompts.show(placing.world, number, "stables")


def _hook(placing) -> None:
    """F and P at the table of a built Stables, once for each `placing`."""
    if getattr(placing, "_ranch_hooked", False):
        return
    placing._ranch_hooked = True
    near, greeting, use, take = placing.near, placing.greeting, placing.use, placing.take

    def is_table(number) -> bool:
        return on() and number is not None and number in tables(placing.building)

    def _near():
        found = near()                                   # it cleans up what is gone
        if on() and (found is None or placing.up.get(found) == STABLES):
            return placing.trade.in_front(tables(placing.building), 350.0) or found
        return found

    def _greeting(number: int) -> str:
        return "Manage Stables: F opens it" if is_table(number) else greeting(number)

    def _use(number: int) -> str:
        if is_table(number) or on() and placing.up.get(number) == TABLE:
            return "Your stables: /horse tells about your animal."
        return use(number)

    def _take(number: int) -> str:
        if is_table(number):
            from .trade import Refused
            raise Refused("it belongs to the stables: take those down")
        return take(number)
    placing.near, placing.greeting, placing.use, placing.take = _near, _greeting, _use, _take


def at_thing(window, number: int):
    """shop_pages: F at the ranch's post, the tent or a table."""
    from . import building, permission
    placing = window.trade.placing
    if not on() or placing.building is None:
        return None
    key = placing.up.get(number)
    if key == TABLE or number in tables(placing.building):
        no = permission.why("manage", number)
        if no:
            permission.say(no)
            return None
        from . import stable_panel                       # ALTA_STABLE_PANEL: the game's own window in place of the page
        return stable_panel.open_at(_now, _stable(), number) or Stables(window, number)
    if key == building.RANCH or key in building.data()["claims_land"]:
        return Ranch(window, number)
    return None


def joined(server) -> None:
    """HOOK: ds/server.py, by name, after hud_track, stations and rest. Raises nothing that the caller does not log."""
    global _now
    from . import shop_pages
    _now = server
    placing = getattr(getattr(server, "trade", None), "placing", None)
    if on() and placing is not None and placing.building is not None:
        _hook(placing)
        if at_thing not in shop_pages.THINGS:
            shop_pages.THINGS.insert(0, at_thing)        # before the build menu's page, which this one leads to
        world, game = placing.world, placing.world.things

        def again() -> None:
            if _now is not server or world.things is not game:
                return
            try:
                look(placing)
            except Exception as ex:  # noqa: BLE001 - the player comes first; not again in this join
                log.warning("[RANCH] no table at the stables: %s: %s", type(ex).__name__, ex)
                return
            world.at(world.clock + LOOK, again)
        again()
    if on(NAME):
        from . import hud_track
        if hud_track._now is not None and "area" in hud_track._now.words:
            hud_track._now.step()                        # who joins on his own land reads its name at once
