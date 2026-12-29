"""What a death costs, and the box it lies in until its owner comes back for it (24 December 2026).

  ALTA_LOST_GEAR=1      at death some of the player's cash goes into a box at the place of death; F opens it. Off without
                        it: nothing is taken and nothing is sent. Needs ALTA_DOWNED (who is dead) and ALTA_MONEY.
  ALTA_LOST_GEAR=take   the same, but F takes everything at once, as the game does it the first time; the page comes only
                        for what found no room.

READ (emulator_out/swarm4/game-side/reader/out): DR_HealthDeathReive_Common state 82 makes one box for each death
("PendingDeathbox", "HasCreatedDeathbox", both saved) and its interface ITF_IDeathBox is DR_DeathBox (script 4503):
- Taken: personal cash, costs [5, 10, 15, 20] by the tier of the area, never more than there is (AllowPartialSuccess).
  Everything else stays with the player, but in lawless land also lawless things go (what_drops, also_drops below).
- It lies for Duration = 86400 s, and is then destroyed with all that is in it. LifetimeChaser is saved, so INFERRED that
  the time counts only while the world runs. Here it counts only while its owner is in the game (OURS).
- Only its owner opens it, for nothing. What finds no room stays in it. An empty box goes. He may give it up (Abandon,
  asked twice). Each death has its own box; nothing read says how many there can be.
It is NOT DR_DropStorage (3323): that is the sack of things that were dropped, 600 s, with no owner and no cost.

OURS: it is drawn as the sack of dropped things (loot.bag_spawn, SEEN), not as the game's coffin: script 4503 was never
sent to a game. A tap of F in place of 4 s. A box that is given up goes: there is nobody else to take it. No mark on the
map or the compass, which the game has. coffin.py (the ALTA_COFFIN_... switches, all off) draws the game's coffin,
opens it with the game's loot window and leaves a box that was given up where it lies.

NOTHING IS LOST OR DOUBLED. What is in the boxes is saved in the CHARACTER's register (progress_save.py), which
persistence.Keeper notes in the same step as the purse and the backpack: taking and giving back are each done within one
step, so every file has a coin in exactly one of the two. The sack in the world is only a picture of a row in here: it
belongs to the join, is in no other saved list (never in loot.boxes, which local_world.py saves) and is made anew."""
from __future__ import annotations

import logging
import math
import os

from .. import switches

log = logging.getLogger("ds.lost_gear")

SWITCH, PART = "ALTA_LOST_GEAR", "lost_gear"
COSTS = (5.0, 10.0, 15.0, 20.0)                          # READ DR_DeathBox, by tier 1 to 4
DURATION = 86400.0                                       # READ, seconds
CASH = "currency_cash_dollars"
USE = frozenset((25, 47))                                # button bits of IA_Interact (F) and IA_PickUp
WATCH = 1.0                                              # seconds between two looks. OURS
SHOWN, HIDDEN, MOST = 20000.0, 25000.0, 3                # units: a box is in the world only near its owner. OURS

PROVIDERS: list = []


def enabled() -> bool:
    return switches.on(SWITCH, other=True)


def at_once() -> bool:
    return switches.text(SWITCH).strip().lower() == "take"


# --- what a death costs: for lawless land too ---------------------------------------------------------------------------
class Part:
    """One stack that a death takes. `take()` takes it from the player NOW, all of it, or raises and takes nothing: then it
    stays with the player. `extras`: how worn it is and so on, as loot.extras_of."""

    def __init__(self, key: str, count: float, take, extras: dict | None = None) -> None:
        self.key, self.count, self.take, self.extras = key, float(count), take, dict(extras or {})


def also_drops(provider) -> None:
    """For other modules (lawless land): provider(server, place) -> [Part], asked at every death. It decides itself whether
    the place is lawless; [] when nothing more is lost. The same function is taken once."""
    if provider not in PROVIDERS:
        PROVIDERS.append(provider)


def what_drops(server, place) -> list[Part]:
    """What a death at `place` takes from the player. All of it goes into ONE box at that place. Takes nothing by itself."""
    out = []
    purse = getattr(getattr(server, "panels", None), "purse", None)
    if purse is not None:
        from .purse import CURRENCY
        count = round(min(COSTS[tier_at(server, place) - 1], purse.amounts.get(CURRENCY["cash"], 0.0)), 2)
        if count > 0:
            out.append(Part(CASH, count, lambda: purse.add("cash", -count)))
    for provider in PROVIDERS:
        try:
            out += [part for part in provider(server, place) or () if part.count > 0]
        except Exception:  # noqa: BLE001 - what is not known to be lost stays with the player
            log.exception("[LOST GEAR] something more that a death takes is left out")
    return out


def tier_at(server, place) -> int:
    loot = getattr(server, "loot", None)
    return min(len(COSTS), max(1, loot.tier_at(place))) if loot is not None else 1


# --- the boxes ----------------------------------------------------------------------------------------------------------
def _row(saved) -> dict:
    """A box from the file; raises when it cannot be one."""
    place = [float(v) for v in saved["place"]]
    holds = [[str(key), float(count), dict(extras or {})] for key, count, extras in saved["holds"]]
    left = float(saved["left"])
    if len(place) != 3 or not all(map(math.isfinite, (*place, left, *(h[1] for h in holds)))) or any(h[1] <= 0 for h in holds):
        raise ValueError("not a box")
    return {"place": place, "left": left, "holds": holds}


def _words(hold) -> str:
    from .purse import money_text, worth
    from .trade import pieces
    return money_text(worth({hold[0]: hold[1]})) or pieces(hold[1], hold[0])


class LostGear:
    """The boxes of the player of one join."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.rows: list[dict] = []                       # {"place", "left": seconds, "holds": [[item, how many, extras]]}
        self.strange: list = []                          # rows of the file that cannot be read: they stay in it
        self.things: dict[int, dict] = {}                # the sacks in the world -> their row
        self.fresh: dict | None = None                   # the box of a death whose player still lies there
        self._down = self._mine = self._full = False
        self._last = self.world.clock

    # -- saving --
    def dump(self) -> dict:
        return {"boxes": [{**row, "left": round(row["left"], 1)} for row in self.rows] + self.strange}

    def load(self, saved) -> None:
        rows, strange = [], []
        for one in (saved or {}).get("boxes", ()):
            try:
                rows.append(_row(one))
            except Exception as ex:  # noqa: BLE001 - one that cannot be read must not cost the others, nor be thrown away
                strange.append(one)
                log.warning("[LOST GEAR] a box of the file cannot be read, it stays there: %s: %s", type(ex).__name__, ex)
        self.rows, self.strange = rows, strange

    def _changed(self) -> None:
        panels, keeper = getattr(self.server, "panels", None), getattr(self.server, "keeper", None)
        if panels is not None:
            panels.version += 1
        if keeper is not None:
            keeper.requested = True                      # at the end of this step, the purse and the boxes together

    # -- a death --
    def here(self) -> bool:
        return getattr(self.server, PART, None) is self

    def died(self) -> None:
        """HOOK: downed.Downed._go, once for each death."""
        if not self.here() or self.world.player is None:
            return
        place = tuple(float(v) for v in self.world.player.position)
        row = {"place": list(place), "left": DURATION, "holds": []}
        for part in what_drops(self.server, place):
            try:
                part.take()
            except Exception as ex:  # noqa: BLE001 - it stays with the player
                log.warning("[LOST GEAR] %s stays with the player: %s: %s", part.key, type(ex).__name__, ex)
                continue
            row["holds"].append([part.key, part.count, part.extras])
        if not row["holds"]:
            log.info("[LOST GEAR] this death costs nothing: there is nothing to take")
            return
        self.rows.append(row)
        self.fresh = row
        self._changed()
        log.info("[LOST GEAR] a death at %.0f,%.0f,%.0f, tier %d takes %s; %d box(es) lie now", *place,
                 tier_at(self.server, place), ", ".join(map(_words, row["holds"])), len(self.rows))

    # -- the sacks in the world --
    def watch(self) -> None:
        """Every second of this join: the time of the boxes, and which of them are in the world."""
        if not self.here():
            return
        self.world.at(self.world.clock + WATCH, self.watch)
        passed, self._last = max(0.0, self.world.clock - self._last), self.world.clock
        for row in list(self.rows):
            row["left"] -= passed
            if row["left"] <= 0:
                log.info("[LOST GEAR] the time of a box is over, it goes with %s", ", ".join(map(_words, row["holds"])))
                self._gone(row)
        if self.world.player is None:
            return
        health = self.world.health
        if health.down:
            if self.fresh is not None and health.downed is not None and health.downed.phase == "dead":
                self.fresh["place"] = [float(v) for v in self.world.player.position]      # it may still fall or slide
            return
        if self.fresh is not None:
            self.fresh = None
            self.say("What you lost lies where you died, in a sack. It lies there for 24 hours of play.")
        self._draw()

    def _draw(self) -> None:
        from . import loot
        x, y = self.world.player.position[:2]
        far = {id(row): math.dist((x, y), row["place"][:2]) for row in self.rows}
        for number, row in list(self.things.items()):
            if number not in self.world.things:          # taken away by a command
                del self.things[number]
            elif far.get(id(row), HIDDEN) >= HIDDEN:
                self._hide(number)
        shown = {id(row) for row in self.things.values()}
        for row in sorted(self.rows, key=lambda r: far[id(r)]):
            if len(self.things) >= MOST or far[id(row)] > SHOWN:
                break
            if id(row) in shown:
                continue
            try:
                thing = self.world.add_thing(self._spawn(row))
            except Exception as ex:  # noqa: BLE001 - no room beside the others: tried again every second
                if not self._full:
                    log.warning("[LOST GEAR] a box is not shown yet: %s: %s", type(ex).__name__, ex)
                self._full = True
                return
            self._full = False
            thing.join = True                            # a kept world takes it out when this join ends (kept.World.end_join)
            self.things[thing.number] = row
            log.info("[LOST GEAR] the box at %.0f,%.0f,%.0f is entity %d", *row["place"], thing.number)

    def _spawn(self, row: dict):
        from . import loot
        return loot.bag_spawn(tuple(row["place"]))       # coffin.py draws the game's coffin in its place

    def _hide(self, number: int) -> None:
        self.things.pop(number, None)
        self.world.remove_thing(number)

    def _gone(self, row: dict) -> None:
        self.rows[:] = [r for r in self.rows if r is not row]
        if self.fresh is row:
            self.fresh = None
        for number in [n for n, r in self.things.items() if r is row]:
            self._hide(number)
        self._changed()

    # -- F --
    def near(self, yaw: float) -> int | None:
        from . import loot, prompts
        chests = getattr(self.server, "loot", None)
        if not self.things or chests is not None and chests.nearest(yaw) is not None:
            return None
        x, y, z = self.world.player.position
        best = None
        for number in self.things:
            thing = self.world.things.get(number)
            if thing is None or prompts.skips(self.world, number):
                continue
            bx, by, bz = thing.place
            far = math.dist((x, y), (bx, by))
            off = (math.degrees(math.atan2(by - y, bx - x)) - yaw + 180) % 360 - 180
            if far <= loot.REACH and abs(bz - z) <= loot.TOO_HIGH and (far <= 60 or abs(off) <= loot.IN_VIEW):
                best = min(best or (far, number), (far, number))
        return best and best[1]

    def feed_input(self, buttons, yaw: float, blocked: bool):
        """Every input. -> the buttons the others get: without the F that was for a box."""
        was, self._down = self._down, bool(USE.intersection(buttons))
        if not self._down:
            self._mine = False
            return buttons
        if not was and not blocked and self.world.player is not None:
            number = self.near(yaw)
            if number is not None:
                self._mine = True
                self.open(number)
        return [b for b in buttons if b not in USE] if self._mine else buttons

    def open(self, number: int) -> None:
        row = self.things[number]
        log.info("[LOST GEAR] the box (entity %d) is opened: %s", number, ", ".join(map(_words, row["holds"])))
        if at_once():
            self.say(self.take(row))
        if row["holds"] and not self._page(number, row) and not at_once():
            self.say(self.take(row))                     # no window, or no room in it: as the game, all of it

    def _page(self, number: int, row: dict) -> bool:
        trade = getattr(self.server, "trade", None)
        if trade is None:
            return False
        try:
            from . import shop_pages, shop_window
            if not shop_pages.enabled():
                return False
            window = shop_window.current(trade)
            if not window.show_page(_pages()[0](window, number, self, row)):
                return False
            if any(shown.row.act is not None for shown in window.rows):
                return True
            window.hide()                                # much is around: the messages have no room for the rows
            log.info("[LOST GEAR] there is no room for the rows of the page: without it")
            return False
        except Exception as ex:  # noqa: BLE001 - then without a window
            log.warning("[LOST GEAR] no page: %s: %s", type(ex).__name__, ex)
            return False

    def take(self, row: dict, only: list | None = None) -> str:
        """Back to the player: `only` this stack, or all. Each leaves the box in the moment it has arrived; what finds no
        room stays. -> the sentence for the player."""
        if not any(r is row for r in self.rows):
            raise ValueError("it is gone")
        from . import loot, purse
        giver, panels = getattr(self.server, "giver", None), getattr(self.server, "panels", None)
        came, stays = [], []
        for hold in [h for h in row["holds"] if only is None or h is only]:
            key, count, extras = hold
            try:
                if key == CASH:
                    if getattr(panels, "purse", None) is None:
                        raise ValueError("there is no purse (ALTA_MONEY)")
                    panels.purse.add("cash", count)
                else:
                    loot.give_with(self.world, giver, key, count, extras)
            except Exception as ex:  # noqa: BLE001 - no room, no layout: it stays in the box
                log.info("[LOST GEAR] %s stays in the box: %s: %s", _words(hold), type(ex).__name__, ex)
                stays.append(_words(hold))
                continue
            row["holds"][:] = [h for h in row["holds"] if h is not hold]
            came.append(_words(hold))
        self._changed()
        if came:
            log.info("[LOST GEAR] back with the player: %s", ", ".join(came))
        if not row["holds"]:
            self._gone(row)
        return " ".join((["You have back: " + ", ".join(came) + "."] if came else [])
                        + ([", ".join(stays) + " stays there."] if stays else []))

    def give_up(self, row: dict) -> str:
        if not any(r is row for r in self.rows):
            raise ValueError("it is gone")
        log.info("[LOST GEAR] given up: %s", ", ".join(map(_words, row["holds"])))
        self._gone(row)
        return "You gave it up."

    def say(self, text: str) -> None:
        trade, lines = getattr(self.server, "trade", None), getattr(getattr(self.server.panels, "chat", None), "lines", None)
        if trade is not None:
            trade.say(text)
        elif lines is not None:
            lines.append(text)


# --- its page in the list window ----------------------------------------------------------------------------------------
_made = None


def _pages() -> tuple:
    """(the box, the question before it is given up); made late: shop_pages.py is not needed without the switch."""
    global _made
    if _made is not None:
        return _made
    from .shop_pages import Line, Page

    class Lost(Page):
        def __init__(self, window, number: int, gear: LostGear, row: dict) -> None:
            super().__init__(window, number)
            self.gear, self.row = gear, row

        def title(self) -> str:
            return "What you lost"

        def lines(self) -> list:
            gear, row = self.gear, self.row
            if not any(r is row for r in gear.rows):     # the window closes in a moment: its thing is gone
                return [Line("It is empty")]
            out = [Line(f"Take {_words(hold)}", act=lambda hold=hold: gear.take(row, hold)) for hold in row["holds"]]
            if len(out) > 1:
                out.insert(0, Line("Take everything", act=lambda: gear.take(row)))
            hours = int(row["left"] // 3600)
            return out + [Line(f"- It lies here for {hours} more hours" if hours > 1 else "- It is gone in less than 2 hours")]

        def fixed(self) -> list:
            if not any(r is self.row for r in self.gear.rows):
                return []
            return [Line("Leave it for good >", go=lambda: self.window.turn(Sure(self)))]

    class Sure(Page):
        def __init__(self, of: Lost) -> None:
            super().__init__(of.window, of.number)
            self.of = of

        def title(self) -> str:
            return "Leave it for good?"

        def lines(self) -> list:
            return [Line("Yes, I do not want it back", act=self._yes)]

        def _yes(self) -> str:
            self.window.page = self.of
            return self.of.gear.give_up(self.of.row)

        def fixed(self) -> list:
            return [self.back("No, keep it", self.of)]

    _made = Lost, Sure
    return _made


# --- the hooks ----------------------------------------------------------------------------------------------------------
def joined(server) -> LostGear | None:
    """For ds/server.py, by name, at every join. None, and nothing touched, without the switch."""
    if not enabled():
        return None
    downed = server.world.health.downed
    if downed is None:
        log.warning("[LOST GEAR] off: nobody dies without ALTA_DOWNED")
        return None
    from . import coffin, progress_save
    made = server.lost_gear = coffin.maker(server)(server)     # LostGear itself while no ALTA_COFFIN_... is on
    kept = progress_save.keep(progress_save.character_register(server), PART, made.dump, made.load)
    downed.on_dead = made.died
    server.world.at(server.world.clock + WATCH, made.watch)
    log.info("[LOST GEAR] on: %d box(es) of this player lie in the world%s", len(made.rows), "" if kept else "; not saved (no saved game)")
    return made


def feed_input(server, buttons, yaw: float, blocked: bool):
    """HOOK: ds/server.py, before the chests, so that this F is for nobody else."""
    made = getattr(server, PART, None)
    if made is None:
        return buttons
    try:
        return made.feed_input(buttons, (yaw + 180.0) % 360.0 - 180.0, blocked)
    except Exception:  # noqa: BLE001 - a fault here must not stop the player's keys
        log.exception("[LOST GEAR] a key could not be answered")
        return buttons
