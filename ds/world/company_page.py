"""Company progress in the list window, and the pay of a finished tier (24 December 2026).

  ALTA_COMPANY_PAGE=1      J opens "<name>'s Company Progress" in the list window of shop_window.py: the challenges of the tier with
                           their counts, the finished ones last; a click opens one with its objectives and its reward; the tiers
                           with their locks; what opens the next tier and what all of a tier pays. J again closes it. It is there
                           while the game's own window (company.py, ALTA_COMPANY) is off: that one is empty without it (SEEN, run
                           160846). Also from the ranch's page (ranch.py). Needs ALTA_WINDOW_PAGES=1, ALTA_CHALLENGES=1.
  ALTA_COMPANY_REWARDS=1   a tier pays what the game's data says, once: the letter for opening the next tier and the letter for all
                           of its challenges. MEASURED: nobody paid them before (rewards.py pays challenges by their name, and no
                           event has the name of a set). Also looked at when the player joins: what was earned before is paid too.
Off: no page, no hook does anything, no byte changes. No new form is sent: titles and rows, as every page of shop_pages.py.

READ: owner's picture 9.png (the order, the counts, the track, the two rewards); data/challenges.json and progression_rewards.json
(made from STUI_ChallengeSet_Ranch_Tier1 to 4). A letter has no pay by itself in tier 3's first reward: then none is sent.
OURS: the words of the rows, that a locked tier can be read but says it is locked."""
from __future__ import annotations

import logging
import math
import os

from .shop_pages import LETTERS, Line, Page
from .. import switches

log = logging.getLogger("ds.company_page")

SWITCH, REWARDS = "ALTA_COMPANY_PAGE", "ALTA_COMPANY_REWARDS"
WINDOW = "challenges_party"                              # its name in windows.py: J
WALK = 300.0                                             # units one may walk before a page that belongs to no thing closes
TIERS = (1, 2, 3, 4)
_now = None                                              # the server of the newest join


def on(name: str = SWITCH) -> bool:
    return switches.on(name, other=True)


def fit(text: str, tail: str = "") -> str:
    """The text cut so that its count stays readable."""
    room = LETTERS - len(tail)
    return (text if len(text) <= room else text[:room - 2].rstrip() + "..")[:room] + tail


def counted(text: str, tail: str, **more) -> Line:
    """A row with a count: when the numbers of texts run low it is said without."""
    return Line(fit(text, tail), short=fit(text), **more)


def reward_words(items: list) -> list[str]:
    """["10 Cloth", "100 coins"] of [{"key", "count", "asset"}] (challenges.py) or of [[key, count]]."""
    from .purse import MONEY_ITEMS
    from .trade import name_of
    out = []
    for row in items or ():
        key, count = (row.get("key") or row.get("asset"), row.get("count", 1)) if isinstance(row, dict) else row
        if key in MONEY_ITEMS:
            name, worth = MONEY_ITEMS[key]
            out.append(f"{count * worth:g} {'gold coins' if name == 'coins' else name}")
        elif key:
            out.append(f"{count:g} {name_of(str(key))}")
    return out


def _challenges(server=None):
    return getattr(server or _now, "challenges", None)


def _tier(server=None) -> int:
    tiers = getattr(server or _now, "tiers", None)
    return max(1, min(4, int(getattr(tiers, "tier", None) or getattr(_challenges(server), "tier", 1) or 1)))


def _tier_name(tier: int) -> str:
    tiers = getattr(_now, "tiers", None)
    name = tiers._row(tier).get("name") if tiers is not None else ""
    return f"Tier {tier}" + (f" {name}" if name else "")


def done_of(c, tier: int) -> tuple[int, int]:
    rows = c.company(tier)
    return sum(1 for one in rows if one.key in c.done), len(rows)


def ready_of(c, one) -> tuple[int, int]:
    whole = one.key in c.done
    return sum(1 for o in one.objectives if whole or c.complete(o)), len(one.objectives)


# ---- the pages -----------------------------------------------------------------------------------------------------
class CompanyPage(Page):
    """`home`: the page one came from (the ranch's), or None."""

    def __init__(self, window, number: int, home=None) -> None:
        super().__init__(window, number)
        self.home = home

    def to(self, words: str, make, **more) -> Line:
        return Line(words, go=lambda: self.window.turn(make()), **more)


class Progress(CompanyPage):
    """The challenges of one tier."""

    def __init__(self, window, number: int, home=None, tier: int | None = None) -> None:
        super().__init__(window, number, home)
        self.tier = tier or _tier()

    def title(self) -> str:
        from .company import company_name
        return f"{company_name(getattr(getattr(_now, 'begun_play', None), 'character_name', ''))} Progress"

    @property
    def hint(self) -> str:
        done, most = done_of(_challenges(), self.tier)
        locked = ", locked" if self.tier > _tier() else ""
        return f"{_tier_name(self.tier)}{locked}: {done} of {most} done"

    def lines(self) -> list[Line]:
        c = _challenges()
        rows = c.company(self.tier)
        out = []
        for one in sorted(rows, key=lambda one: one.key in c.done):              # stable: the game's order in each half
            ready, most = ready_of(c, one)
            out.append(counted(one.title + " >", f" done {most}/{most}" if one.key in c.done else f" {ready}/{most}",
                               go=lambda one=one: self.window.turn(Challenge(self, one))))
        return out

    def fixed(self) -> list[Line]:
        out = [self.to("Rewards of this tier >", lambda: Rewards(self)), self.to("The other tiers >", lambda: Tiers(self))]
        return out + ([self.back("Back", self.home)] if self.home is not None else [])


class Tiers(CompanyPage):
    def __init__(self, of: Progress) -> None:
        super().__init__(of.window, of.number, of.home)
        self.of = of

    def title(self) -> str:
        return self.of.title()

    def lines(self) -> list[Line]:
        c, now, out = _challenges(), _tier(), []
        for tier in TIERS:
            done, most = done_of(c, tier)
            out.append(counted(_tier_name(tier) + (", locked" if tier > now else "") + " >", f" {done}/{most}",
                               go=lambda tier=tier: self.window.turn(Progress(self.window, self.number, self.home, tier))))
        need = c.needed_for_next(now)
        if need and now < TIERS[-1]:
            left = max(0, need - done_of(c, now)[0])
            out.append(Line(f"- {left} more of tier {now} open tier {now + 1}", short=f"- Tier {now + 1} is not open yet"))
        return out

    def fixed(self) -> list[Line]:
        return [self.back("Back to the challenges", self.of)]


class Challenge(CompanyPage):
    """One challenge: what it asks, how far it is, what it pays."""

    def __init__(self, of: Progress, one) -> None:
        super().__init__(of.window, of.number, of.home)
        self.of, self.one = of, one

    def title(self) -> str:
        return self.one.title

    @property
    def hint(self) -> str:
        return "Done" if self.one.key in _challenges().done else f"{_tier_name(self.of.tier)}, not done yet"

    def lines(self) -> list[Line]:
        c, one, out = _challenges(), self.one, []
        whole = one.key in c.done
        for o in one.objectives:
            most = o.target or 1
            have = most if whole else min(c.progress(o), most)
            out.append(counted(("+ " if whole or c.complete(o) else "- ") + (o.text or "?"), f" {have:g}/{most:g}"))
        words = reward_words(c.reward_of(one).get("items"))
        out.append(Line("Rewards, by mail" + (", paid:" if whole else ":") if words else "It pays nothing by itself"))
        return out + [Line(fit(f"- {text}")) for text in words]

    def fixed(self) -> list[Line]:
        from . import hud_track
        out = []
        if hud_track.box_level() and self.one.key not in _challenges().done and not hud_track.why_not(self.one.key):
            pinned = self.one.key in hud_track.pinned()
            out.append(Line("Take it off the screen" if pinned else "Show it on the screen", act=self._unpin if pinned else self._pin))
        return out + [self.back("Back to the challenges", self.of)]

    def _pin(self) -> str:
        from . import hud_track
        why = hud_track.pin(self.one.key)
        if why:
            raise ValueError("three are on the screen already" if "pinned already" in why and "it is" not in why else why)
        return f"{self.one.title} is on the screen."

    def _unpin(self) -> str:
        from . import hud_track
        hud_track.unpin(self.one.key)
        return f"{self.one.title} is off the screen."


class Rewards(CompanyPage):
    """The track under the game's list: what opens the next tier, what all of a tier pays."""

    def __init__(self, of: Progress) -> None:
        super().__init__(of.window, of.number, of.home)
        self.of = of

    def title(self) -> str:
        return "Progress Rewards"

    @property
    def hint(self) -> str:
        return self.of.hint

    def lines(self) -> list[Line]:
        c, out = _challenges(), []
        done, most = done_of(c, self.of.tier)
        for row in c.set_rewards(self.of.tier):
            need = row["threshold"] or most
            out.append(Line(fit(row["text"] or "Reward", ": done, it came by mail" if done >= need else f", at {need} of {most}")))
            out += [Line(fit(f"- {text}")) for text in reward_words(row["reward"].get("items"))]
        return out

    def fixed(self) -> list[Line]:
        return [self.back("Back to the challenges", self.of)]


# ---- a page that belongs to no thing of the world --------------------------------------------------------------------
class Door:
    """Opens a page where one stands. The window's own watch asks how far its thing is; such a page has none, so it asks how far one
    has walked (as build_menu.Menu.open does for U)."""

    def __init__(self, trade) -> None:
        self.trade, self.world, self.at, self.watched = trade, trade.world, None, None

    def window(self):
        from . import shop_window
        return shop_window.current(self.trade)

    def mine(self, window) -> bool:
        return window.open and not window.keeper and isinstance(window.page, CompanyPage)

    def open(self, page) -> bool:
        from . import shop_window
        window = self.window()
        if window._watching and self.watched is not window:      # its last look, for a window that is shut, comes first
            if window.open:
                window.hide()
            self.world.at(self.world.clock + shop_window.WATCH, lambda: window.open or window._watching or self.open(page))
            return True
        self.at = tuple(self.world.player.position[:2])
        window._watching = True
        if not window.show_page(page):
            window._watching = self.watched is window
            return False
        if self.watched is not window:
            self.watched = window
            self.world.at(self.world.clock + shop_window.WATCH, self._watch)
        return True

    def _watch(self) -> None:
        from . import shop_window
        window = self.watched
        if window is None:
            return
        mine, player = self.mine(window), self.world.player
        if mine and window.here() and player is not None and math.dist(self.at, player.position[:2]) <= WALK:
            self.world.at(self.world.clock + shop_window.WATCH, self._watch)
            return
        self.watched, window._watching = None, False
        if mine:
            window.hide()
        elif window.open and window.keeper:              # a shop or a box meanwhile: its own watch goes on
            window._watching = True
            self.world.at(self.world.clock + shop_window.WATCH, window._watch)
        elif not window.open:
            window._tell([])


_door: Door | None = None


def door(trade) -> Door:
    global _door
    if _door is None or _door.trade is not trade or _door.world is not trade.world:
        _door = Door(trade)
    return _door


def usable() -> bool:
    """The page can be shown: its switches are on and the challenges are counted."""
    from . import shop_pages
    return on() and shop_pages.enabled() and _now is not None and _challenges() is not None and getattr(_now, "trade", None) is not None


def key(panels, name: str) -> bool:
    """HOOK: panels.HudPanels.toggle. J, or the company's name on the bar. -> True: the page has it, the game's window stays shut.
    Never raises."""
    from . import company
    if name != WINDOW or not usable() or company.level() >= 2 or panels is not getattr(_now, "panels", None):
        return False
    try:
        from . import shop_window
        if not shop_window.has("buy") or name in panels.shown:
            return False
        here = door(_now.trade)
        window = here.window()
        if here.mine(window):
            window.hide()
            return True
        return here.open(Progress(window, 0))
    except Exception as ex:  # noqa: BLE001 - then the game's window opens, as before
        log.warning("[COMPANY PAGE] %s: %s", type(ex).__name__, ex)
        return False


def shown(name: str) -> bool:
    """HOOK: commands.cmd_window. The page is what J has open."""
    return name == WINDOW and usable() and _door is not None and _door.trade is _now.trade and _door.mine(_door.window())


def at_thing(window, number: int):
    """shop_pages: F at the ranch's post or the tent, only while the ranch has no page of its own (ALTA_RANCH_PAGE) and no build menu
    has that place already."""
    from . import build_menu, building, ranch
    if not usable() or ranch.on() or build_menu.enabled():
        return None
    up = window.trade.placing.up.get(number)
    return Progress(window, number) if up == building.RANCH or up in building.data()["claims_land"] else None


# ---- what a finished tier pays ---------------------------------------------------------------------------------------
def owed(server) -> list[tuple]:
    """[(the mark in rewards.paid, the letter's row of set_rewards, the pay)] of all that is earned and not paid yet."""
    c, rewards, out = _challenges(server), getattr(server, "rewards", None), []
    if c is None or rewards is None:
        return out
    from .rewards import clean
    table = rewards.table().get("challenge") or {}
    for tier in TIERS:
        done, most = done_of(c, tier)
        for row in c.set_rewards(tier) if most else ():
            name = f"Ranch_Tier{tier}" + ("" if row["threshold"] else "_Full")
            if done >= (row["threshold"] or most) and f"challenge:{name}" not in rewards.paid and name in table:
                out.append((f"challenge:{name}", row, clean(table[name].get("reward"))))
    return out


def pay(server) -> int:
    """-> how many letters went. The mark is set before anything is paid: a fault half way must not pay twice."""
    rewards, sent = getattr(server, "rewards", None), 0
    for mark, row, reward in owed(server):
        rewards.paid.add(mark)
        if not reward:
            continue
        what, sent = row["text"] or "Company progress", sent + 1
        log.info("[COMPANY] %s is paid: %s", mark, reward)
        try:
            if rewards.mail is None:
                raise ValueError("there is no mail")
            rewards.mail.send(row["reward"].get("sender") or "The Company", row["reward"].get("subject") or what, reward, text=what)
        except Exception as ex:  # noqa: BLE001 - a letter that cannot be written must not lose the pay (as rewards.grant)
            log.info("[COMPANY] no letter (%s): handed over at once", ex)
            rewards.grant(reward, why=what)
        else:
            rewards._tell(what, reward, "mail")          # progression.py writes the save now
    return sent


def heard(what: str, facts: dict) -> None:
    """The listener: a company challenge is done."""
    try:
        if on(REWARDS) and _now is not None and (what == "tier" or facts.get("group") == "company" and facts.get("state") == "done"):
            pay(_now)
    except Exception:  # noqa: BLE001 - it must not stop a shot or a craft
        log.exception("[COMPANY] the tier's reward failed")


def _pins(server) -> None:
    """What was put on the screen stays after a restart."""
    from . import hud_track, progress_save

    def back(saved) -> None:
        for one in saved if isinstance(saved, list) else ():
            if isinstance(one, str) and one not in hud_track.pinned() and one not in _challenges(server).done:
                hud_track.pin(one)
    progress_save.keep(progress_save.character_register(server), "company_pins", hud_track.pinned, back)


def joined(server) -> None:
    """HOOK: ds/server.py, by name, after hud_track. Raises nothing that the caller does not log."""
    global _now
    from . import events, hud_track, shop_pages
    events.forget(heard)
    _now = server
    if on():
        shop_pages.also(thing=at_thing)
        if hud_track.box_level() and _challenges(server) is not None:
            _pins(server)
    if on(REWARDS) and _challenges(server) is not None and getattr(server, "rewards", None) is not None:
        events.listen(heard, "challenge", "tier")
        pay(server)
