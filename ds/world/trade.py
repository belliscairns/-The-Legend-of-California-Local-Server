"""What crafting, shops and placing share: the game's own lists, looking for a name, and taking things out of the backpack.

  ALTA_TRADE=1      crafting (crafting.py), shops (shops.py) and putting things up (placing.py). Off without it

The lists are game data in data/trade.json, made by emulator_out/swarm4/trade/make_trade.py; never in Git. What the player does
goes three ways: the chat (trade_commands.py), the keys F and P near a shopkeeper or something put up, and a right click in
the backpack. All of it uses only what the game was already SEEN to take: items into the backpack (give.py), the money
(purse.py), lines in the chat, and a picture on the ground as for a dropped sack (loot.placed)."""
from __future__ import annotations

import json
import logging
import math
import os
from pathlib import Path

from . import inventory, item_catalog, prompts
from .. import switches

log = logging.getLogger("ds.trade")

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "trade.json"
USE, TAKE = frozenset((25, 47)), 84                      # button bits of IA_Interact (F) and IA_PickUp; IA_Placement_Take (P)
IN_VIEW, TOO_HIGH = 60.0, 300.0                          # degrees to each side of where the player looks; units up or down
SAME_AGAIN = 3.0                                         # seconds after a sentence was shown in which it is not shown again
_data: dict | None = None


class Refused(ValueError):
    """It cannot be done, and nothing was changed. The sentence is for the player."""


def data() -> dict:
    """The file with the lists; empty parts when it is not there."""
    global _data
    if _data is None:
        _data = {k: {} for k in ("recipes", "prices", "shops", "placed")}
        try:
            _data.update(json.loads(DATA_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError) as ex:
            log.warning("no lists for crafting and shops (%s): make them with emulator_out/swarm4/trade/make_trade.py",
                        type(ex).__name__)
    return _data


def name_of(key: str) -> str:
    """The name in the game. A recipe whose result is rolled ("crush stone") names a placeholder without one."""
    found = item_catalog.rows().get(key, {}).get("name")
    if not found and key.startswith("crafting_recipe_"):
        return "Recipe: " + name_of(key.removeprefix("crafting_recipe_"))
    return found or key.removeprefix("dummy_item_crafting_recipe_").replace("_", " ").capitalize()


def find(text: str, keys) -> str:
    """The one of `keys` that the player means, by its name in the game or in the files. Refused: none, or it is not clear."""
    keys, word = list(keys), " ".join(text.lower().replace("_", " ").split())
    if not word:
        raise Refused("say what")
    names = {k: (k.replace("_", " "), name_of(k).lower()) for k in keys}
    for fits in (lambda n: word in n, lambda n: any(word.rstrip("s") == x.rstrip("s") for x in n),
                 lambda n: any({w.rstrip("s") for w in word.split()} <= {w.rstrip("s") for w in x.split()} for x in n),     # "axe" is no pickaxe
                 lambda n: any(all(w.rstrip("s") in x for w in word.split()) for x in n)):
        found = [k for k in keys if fits(names[k])]
        if len(found) == 1 or found and len({name_of(k) for k in found}) == 1:
            return found[0]
        if found:
            exact = [k for k in found if names[k][1].split()[-1:] == word.split()[-1:]]
            if len(exact) == 1:
                return exact[0]
            raise Refused(f"{text!r} can be " + ", ".join(sorted(name_of(k) + f" ({k})" for k in found)[:8]))
    raise Refused(f"there is no {text!r} here")


def pieces(n: float, key: str) -> str:
    return f"{n:g} {name_of(key)}"


# --- what is in the backpack ---------------------------------------------------------
def have(bag, keys) -> float:
    """How many of these the player carries (`keys`: one item or a list of which any will do)."""
    keys = [keys] if isinstance(keys, str) else keys
    from . import extra_count                            # ALTA_CARRY=bag: the worn extra bag too. Else 0
    return sum(count for _, key, count in bag.slots.values() if key in keys) + extra_count.count(bag, keys)


def plan(bag, costs, times: float = 1) -> tuple[dict, list]:
    """What to take for these costs [[item or [items], count], ...]: ({slot: how many}, [(items, how many are missing)]).
    A cost that names one item goes first: "any meat" must not eat the venison another line asks for. Small stacks first, what
    the player locked last. (That a lock does not protect from crafting: the game's cost rules do not ask for it, READ.)"""
    take: dict[int, float] = {}
    short = []
    for keys, count in sorted(costs, key=lambda c: not isinstance(c[0], str)):
        keys, left = ([keys] if isinstance(keys, str) else keys), count * times
        for slot, (_, key, there) in sorted(bag.slots.items(), key=lambda s: (s[0] in bag.locked, s[1][2], s[0])):
            free = there - take.get(slot, 0)
            if key in keys and free > 0 and left > 0:
                take[slot] = take.get(slot, 0) + min(free, left)
                left -= min(free, left)
        if left > 0:
            short.append((keys, left))
    from . import extra_count
    return extra_count.plan(bag, take, short)


def take_out(bag, take: dict) -> dict[str, float]:
    """Take what plan() found. -> {item: how many}. The empty stacks leave the game by themselves (give.Giver._tidy)."""
    out: dict[str, float] = {}
    for slot, n in take.items():
        entity, key, there = bag.slots[slot]
        out[key] = out.get(key, 0) + n
        if there - n > 0:
            bag.slots[slot] = (entity, key, there - n)
        else:
            del bag.slots[slot]
            bag.locked.discard(slot)
    from . import extra_count
    for key, n in extra_count.take_out(bag, take).items():
        out[key] = out.get(key, 0) + n
    return out


def missing(short: list) -> str:
    return ", ".join(pieces(n, keys[0]) if len(keys) == 1 else f"{n:g} of " + " or ".join(sorted({name_of(k) for k in keys})[:3])
                     + (" ..." if len({name_of(k) for k in keys}) > 3 else "") for keys, n in short)


class Trade:
    """One for each join: the three parts, and what they need of the server."""

    def __init__(self, world, giver, panels=None, loot=None, moves=None, rng=None) -> None:
        import random
        from . import crafting, placing, shops
        self.world, self.giver, self.panels, self.loot = world, giver, panels, loot
        self.rng = rng or random.Random()
        self.yaw = 0.0
        self._held: frozenset = USE | {TAKE}             # a key that is down at the join was not pressed for this
        self._told: set = set()
        self._said: tuple = ("", 0.0)
        self._box = None                                 # the chest the player looked at in the input before
        self.placing, self.shops, self.crafting = placing.Placing(self), shops.Shops(self), crafting.Crafting(self)
        if moves is not None:
            moves.on_place = self.placing.from_bag       # item_moves.use: a right click on something to put up

    def joined(self, giver, panels=None, moves=None) -> None:
        """A kept world (ALTA_WORLD_START, ds/world/kept.py): this Trade lives on and the next game is in. Its giver, its
        windows and its keys; what stands, the shelves of the shops and the camp stay. The crafting keeps its object
        (stations.py hangs its fuel on it) and gets what a new one would have: no job, no clicks, and the button of the
        game's crafting window for this join. Never called without the switch."""
        from . import craft_window
        self.giver, self.panels = giver, panels
        self.yaw = 0.0
        self._held, self._told, self._said, self._box = USE | {TAKE}, set(), ("", 0.0), None
        self.shops.fresh = {}                            # shop_sale.py: by the things' numbers, and those are others in the new join
        crafting = self.crafting
        crafting.job, crafting.clicks, crafting.picks = None, 0, 0
        crafting.button = craft_window.joined(self.world, self.changed)
        if moves is not None:
            moves.on_place = self.placing.from_bag       # item_moves.use: a right click on something to put up

    bag = property(lambda self: self._bag())

    def _bag(self):
        if self.world.bag is None or self.giver is None:
            raise Refused("there is no backpack")
        return self.world.bag

    def purse(self):
        purse = getattr(self.panels, "purse", None)
        if purse is None:
            raise Refused("the money is switched off (ALTA_MONEY)")
        return purse

    def awake(self) -> None:
        """Refused while the player is dead or bleeding out: the game's crafting button is off then ("Incapacitated", READ:
        DR_Component_CraftingManager). What is already being made goes on: the slot does not ask for it. A death can move the
        player 300 m in one step, so whoever asks what is near asks at that moment and keeps no answer."""
        if getattr(getattr(self.world, "health", None), "down", False):
            raise Refused("you are down, get up first")

    def changed(self) -> None:
        """The backpack or the money is not what the game thinks: it gets both again with the next message."""
        if self.panels is not None:
            self.panels.version += 1

    def say(self, text: str) -> None:
        import textwrap
        from .chat import LONGEST
        if text == self._said[0] and self.world.clock - self._said[1] < SAME_AGAIN:
            # A key that is hammered must not fill the chat with one line. OURS, 28 December 2026: the log still has it (a second and a
            # third try looked as if the server had not heard them), and the clock stays where the sentence was last SHOWN, so that
            # somebody who tries every two seconds reads it again after three and not never.
            log.info("[TRADE] %s (said again, not shown)", text.replace("\n", " | "))
            return
        self._said = (text, self.world.clock)
        log.info("[TRADE] %s", text.replace("\n", " | "))
        lines = getattr(getattr(self.panels, "chat", None), "lines", None)
        if lines is not None:
            lines.extend(piece for line in text.split("\n") for piece in textwrap.wrap(line, LONGEST))

    def hand_over(self, items: dict, keep: bool = False) -> str:
        """Things into the backpack; what has no room goes to the player's feet, as in the game (READ: DropUnaccepted).
        -> "" or what was dropped. `keep`: Refused, and nothing given, when it cannot end in one of the two."""
        left = {}
        for key, count in items.items():
            if count <= 0:
                continue
            try:
                self.giver.give(key, float(count))
            except Exception as ex:  # noqa: BLE001 - no room, no recorded layout
                log.info("[TRADE] %g %s do not go into the backpack: %s", count, key, ex)
                if keep and (self.loot is None or "room" not in str(ex)):
                    raise Refused(str(ex)) from None
                left[key] = count
        if not left:
            return ""
        what = ", ".join(pieces(n, k) for k, n in left.items())
        if self.loot is None:
            log.warning("[TRADE] %s is lost: no room, and nothing can lie on the ground (ALTA_LOOT)", what)
            return f"No room for {what}."
        self.loot.drop(left, tuple(self.world.player.position))
        return f"No room for {what}: it lies at your feet."

    def outside(self, *, refund_placed: bool = True) -> dict[str, float]:
        """{item: how many} that belong to the player and are in no slot now: the materials of what is still being made, and
        what they put up, as if it were taken down (persistence.py: the world is new at the next join). It changes nothing."""
        from . import lineup                             # /test stations: they are not the player's
        job = self.crafting.job
        out: dict[str, float] = {}
        for part in [*(job.used if job else ()),
                     *(self.placing.gives_back(key) for number, key in self.placing.up.items()
                       if refund_placed and number in self.world.things and not lineup.still(self.world.things[number]))]:
            for key, n in part.items():
                out[key] = out.get(key, 0) + n
        return out

    def in_front(self, things: dict, reach: float):
        """The nearest of {number of a thing: anything} that the player looks at, or None."""
        x, y, z = self.world.player.position
        best = None
        for number in things:
            thing = self.world.things.get(number)
            if thing is None or prompts.skips(self.world, number):
                continue
            bx, by, bz = thing.place
            far = math.dist((x, y), (bx, by))
            off = (math.degrees(math.atan2(by - y, bx - x)) - self.yaw + 180) % 360 - 180
            if far <= reach and abs(bz - z) <= TOO_HIGH and (far <= 60 or abs(off) <= IN_VIEW) and (best is None or far < best[0]):
                best = (far, number)
        return best and best[1]

    def feed_input(self, buttons, yaw: float, in_window: bool = False) -> None:
        """Every input command of the game: the keys that are down, where the player looks."""
        held = frozenset(buttons) & (USE | {TAKE})
        pressed, self._held = held - self._held, held
        self.yaw = (yaw + 180.0) % 360.0 - 180.0
        if in_window and pressed & USE:
            from . import station_window                 # F in a station's window: its upgrades. Nothing while off
            station_window.key(self)
        if in_window or self.world.player is None or getattr(getattr(self.world, "health", None), "down", False):
            return
        try:
            self._keys(pressed)
        except Refused as ex:
            self.say(str(ex)[:1].upper() + str(ex)[1:])
            from . import red_message                    # ALTA_RED_MESSAGES: also when no row of red_texts.py is made for it
            red_message.refused(ex)
        except Exception:  # noqa: BLE001 - a fault here must not stop the player's keys
            log.exception("[TRADE] a key could not be answered")

    def _keys(self, pressed) -> None:
        before, self._box = self._box, self.loot.nearest(self.yaw) if self.loot is not None else None
        if self._box is not None or before is not None and pressed & USE:
            return                                       # the key is for the chest, also for one that this press just opened
        if pressed & USE:
            from . import stagecoach                     # ALTA_STAGECOACH: the coach driver
            if stagecoach.press(self):
                return
        keeper = self.shops.near()
        up = None if keeper is not None else self.placing.near()
        shut = keeper is not None and self.shops.closed(keeper)
        if shut:                                         # by night: said once each night he is met, and F says it again
            if pressed & USE or (keeper, "shut") not in self._told:
                self._told.add((keeper, "shut"))
                self.say(shut[:1].upper() + shut[1:])
            return
        self._told.discard((keeper, "shut"))
        for number, line in ((keeper, keeper is not None and self.shops.greeting(keeper)), (up, up is not None and self.placing.greeting(up))):
            if number is not None and number not in self._told:
                self._told.add(number)
                self.say(line)
        if pressed & USE and keeper is not None:
            from . import shop_window                    # ALTA_SHOP_WINDOW: the game's own window in place of the chat line
            if shop_window.show(self, keeper) is None:
                self.say(self.shops.shelves(keeper))
        elif pressed & USE and up is not None:
            from . import station_window                 # ALTA_STATION_WINDOW, ALTA_STATION_PAGE, ALTA_MOD_PAGE: False while off
            if station_window.at_thing(self, up):
                return
            from . import shop_pages                     # ALTA_WINDOW_PAGES: a box or a station opens its page in place of the chat line
            try:
                said = self.placing.use(up)
            except Refused as ex:                        # a pantry without a cabinet: its page says so
                if not shop_pages.at_thing(self, up, str(ex)):
                    raise
                return
            if not shop_pages.at_thing(self, up):
                self.say(said)
        elif pressed & USE:
            from . import box_panel                      # ALTA_BAGS_PANEL: the bags of the own animal in front of the player
            box_panel.at_animal(self, pressed)
        elif TAKE in pressed and up is not None:
            self.say(self.placing.take(up))


def from_env(world, giver, panels=None, loot=None, moves=None) -> Trade | None:
    """Crafting, shops and placing of this join, or None without ALTA_TRADE. Whatever is wrong must not keep the player out."""
    if not switches.on("ALTA_TRADE", other=True):
        return None
    try:
        trade = Trade(world, giver, panels, loot, moves)
    except Exception as ex:  # noqa: BLE001
        log.warning("[TRADE] no crafting and no shops: %s: %s", type(ex).__name__, ex)
        return None
    log.info("[TRADE] %d recipes, %d prices, %d shops, %d things to put up", *(len(data()[k]) for k in ("recipes", "prices", "shops", "placed")))
    return trade
