"""The stockpile of the ranch's mine: the materials of the next level are put in piece by piece, and a full stockpile opens it (25 December 2026).

  ALTA_MINE_STOCKPILE=1   needs ALTA_MINE. Off: mine.py's own rule (all materials leave the backpack at once), page, words and save as before.

READ, emulator_out/swarm4/game-side/reader/out:
  * DR_Component_RanchMine_Dungeon.txt [26], [37]: the shaft has one stockpile (DR_Stockpile_Mine) for the next floor. When it is completed the floor opens.
  * DR_Stockpile_Mine.txt [0], [2], [5]: its costs are those of the floor's recipe; what was put in is saved; AllowWithdraw and AllowComplete are true.
  * DR_Stockpile_Base.txt, part 5924 [15]: a material's row puts in what is asked for, never more than the player has or than is still missing, or takes back
    what lies there; [17], [24], [25] out of the player's things and back to them. [4], [27], [28]: "complete" is a step of the player's own and works only when
    every material is there in full.
OURS: there is no cave and no shaft, so the stockpile stands nowhere: it is rows on the page at the entrance (F) and /mine put, /mine back, /mine dig. The game's
own panel for it (part 5924, WBP_StockpileUI) is not sent: its rows are lists of records (Costs, Contributions), a form no run has shown for them.
Nothing new is sent. What lies in the stockpile belongs to the ranch as its level does: it stays when the entrance is taken down and put up again, and it is
saved. With the switch off again it is kept in the save, untouched, until the switch is on."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.mine_stockpile")

SWITCH = "ALTA_MINE_STOCKPILE"


def on() -> bool:
    return switches.on(SWITCH)


def stock(mine) -> dict:
    """{item: how many} that lie in it."""
    if not hasattr(mine, "stock"):
        mine.stock = {}
    return mine.stock


def saved(mine) -> dict:
    """HOOK mine.Mine.dump: nothing when nothing lies there."""
    return {"stock": dict(stock(mine))} if stock(mine) else {}


def read(value) -> dict:
    """HOOK mine.Mine.load, before anything is changed. Raises when it is no stockpile."""
    out = {str(k): float(n) for k, n in (value or {}).items()}
    if any(not math.isfinite(n) or n < 0 for n in out.values()):
        raise ValueError("no stockpile")
    return {k: n for k, n in out.items() if n > 0}


def rows(mine) -> list:
    """[(item, how many it takes, how many are in)] for the next level."""
    from .mine import LEVELS, cost
    return [(key, n, min(n, stock(mine).get(key, 0.0))) for key, n in cost(mine.level + 1)] if mine.level < LEVELS else []


def ready(mine) -> bool:
    wants = rows(mine)
    return bool(wants) and all(there >= n for _, n, there in wants)


def _may(mine) -> None:
    from .mine import LEVELS
    from .trade import Refused
    if not mine.entrances():
        raise Refused("you have no mine: build a Mine Entrance on your ranch first")
    if mine.level >= LEVELS:
        raise Refused(f"all {LEVELS} levels are open")


def _lacks(mine) -> str:
    from .trade import missing
    return missing([([key], n - there) for key, n, there in rows(mine) if there < n])


def put(mine, item: str | None = None) -> str:
    """One material out of the backpack, or all of them: as many as are there and still missing. Raises Refused; then nothing was taken."""
    from .trade import Refused, have, name_of, pieces, plan, take_out
    _may(mine)
    mine.trade.awake()
    bag, went = mine.trade.bag, {}
    for key, n, there in rows(mine):
        if item is not None and key != item:
            continue
        count = math.floor(min(n - there, have(bag, key)))
        if count < 1:
            continue
        take, short = plan(bag, [[key, float(count)]])
        if short:
            continue
        take_out(bag, take)
        stock(mine)[key] = there + count                 # out of the backpack and into the stockpile in one step
        went[key] = count
    if not went:
        if ready(mine):
            raise Refused("the stockpile is full: open the level")
        raise Refused(f"you have no {name_of(item)} for it" if item else f"you lack {_lacks(mine)}")
    mine.trade.changed()
    log.info("[MINE] into the stockpile of level %d: %s", mine.level + 1, went)
    return f"In the stockpile: {', '.join(pieces(n, k) for k, n in went.items())}. " + ("It is full." if ready(mine) else f"It still lacks {_lacks(mine)}.")


def back(mine, item: str | None = None) -> str:
    """Out of the stockpile into the backpack: one material or all, as much as has room. What has none stays there."""
    from .item_moves import most
    from .trade import Refused, name_of, pieces
    got, why, there = {}, "", stock(mine)
    for key in [k for k in there if item is None or k == item]:
        while there.get(key, 0) > 0:                     # stack by stack: each is here or there, never both
            part = min(there[key], float(most(key)))
            try:
                mine.trade.giver.give(key, part)
            except Exception as ex:  # noqa: BLE001 - no room, no numbers left: nothing was given
                why = str(ex)
                break
            there[key] -= part
            if there[key] <= 0:
                del there[key]
            got[key] = got.get(key, 0) + part
    if not got:
        raise Refused(f"not taken: {why}" if why else f"there is no {name_of(item)} in it" if item else "nothing lies in the stockpile")
    mine.trade.changed()
    log.info("[MINE] out of the stockpile: %s", got)
    return f"Taken back: {', '.join(pieces(n, k) for k, n in got.items())}." + (" The rest has no room in your backpack." if why else "")


def complete(mine) -> str:
    """HOOK mine.Mine.dig: a full stockpile opens the level, and is used up. Raises Refused; then nothing has changed."""
    from .trade import Refused
    _may(mine)
    if not ready(mine):
        raise Refused(f"the stockpile lacks {_lacks(mine)}")
    left = dict(stock(mine))
    for key, n, _ in rows(mine):
        left[key] -= n
    mine.stock = {k: n for k, n in left.items() if n > 0}
    mine.level += 1
    mine.trade.changed()
    mine._tell()
    return f"Level {mine.level} of your mine is open."


# --- the page and the command -------------------------------------------------------------------------------------------
def lines(page, mine) -> list:
    """HOOK mine.page: the rows that stand in the place of "Dig level" and its costs."""
    from .shop_pages import Line
    from .trade import Refused, have, name_of
    level, out = mine.level + 1, []

    def still(do):
        def act() -> str:
            if mine.level + 1 != level:                  # /mine dig was quicker: this row named another level
                raise Refused("look again: this level is open already")
            return do()
        return act
    if ready(mine):
        out.append(Line(f"Open level {level}", act=still(mine.dig)))
    else:
        out.append(Line(f"Put in all you have for level {level}", act=still(lambda: put(mine)), short=f"Put in all for level {level}"))
    for key, n, there in rows(mine):
        name = name_of(key)
        if there >= n:
            out.append(Line(f"- {n:g} {name}: all in", item=(key, n), iconed=f"- {name}: all in", short=f"- {name}: all in"))
        else:
            out.append(Line(f"Put in {name}: {there:g} of {n:g} (you have {have(mine.trade.bag, key):g})", act=still(lambda k=key: put(mine, k)),
                            item=(key, n), iconed=f"Put in {name}: {there:g} of {n:g}", short=f"Put in {name}: {there:g} of {n:g}"))
    if stock(mine):
        out.append(Line("Take all of it back", act=still(lambda: back(mine))))
    return out


def text(mine) -> str:
    """HOOK mine.Mine.text: what the next level takes."""
    from .trade import name_of
    wants = ", ".join(f"{name_of(key)} {there:g} of {n:g}" for key, n, there in rows(mine))
    if not wants:
        return ""
    return f" The stockpile of level {mine.level + 1}: {wants}. " + ("It is full: /mine dig." if ready(mine) else "/mine put fills it, /mine back empties it.")


def command(mine, rest: str) -> str:
    """HOOK mine.Mine.command: /mine, /mine put [item], /mine back [item], /mine dig."""
    from .trade import Refused, name_of
    word, _, what = rest.strip().lower().partition(" ")
    if word not in ("", "dig", "put", "back") or (what and word not in ("put", "back")):
        raise Refused("/mine tells how your mine stands, /mine put [item] fills the stockpile, /mine back [item] empties it, /mine dig opens the next level")
    if not word:
        return mine.text()
    if not mine.at_entrance():
        raise Refused("you have to stand at your mine entrance")
    if word == "dig":
        return mine.dig()
    item, what = None, what.strip()
    if what:
        keys = [key for key, _, _ in rows(mine)] + [key for key in stock(mine)]
        item = next((k for k in keys if what in (k, name_of(k).lower())), None) or next((k for k in keys if what in name_of(k).lower()), None)
        if item is None:
            raise Refused(f"the stockpile takes no {what}")
    return put(mine, item) if word == "put" else back(mine, item)
