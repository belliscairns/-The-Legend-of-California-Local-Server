"""Storage boxes, cabinets and the shipping bin; and the collectibles that stand in the world (23 December 2026).
NOT SEEN in the game: tested offline only. Everything here is off without its switch, and then no byte to the game changes.

  ALTA_STORAGE=1    a storage box, crate, cabinet or shipping bin the player put up holds things: F tells what is in it,
                    "/camp put wood 20" and "/camp take wood" move them. Kept in the save.
  ALTA_COLLECT=1    the game's 18 collectibles stand where its places have them; F and five seconds find one.
Both need ALTA_TRADE=1. ds/server.py starts them with `joined(server)` (the hook is in the note holes-storage-stations.md).

WHY NO WINDOW. The game's own box window cannot be opened by this server yet, and loot.py does not open one either: F at a
chest hands its things to the backpack and says so in the chat. What the window needs is READ
(project-status/swarm-findings/game-side-2026-12-22/10-building-and-land.md, section 3) and none of it was ever sent:
the box as its own script 1570 (DR_StorageBox) with member 1 "Interactors" naming the player; on the player the part
4153 with the window's script 279; and on the box script 24 (ItemContainer) with its Ledger (member 9) and its slot count
(member 19), which the game wants as a thing it may predict, as it has the backpack. Until one recording of an open box
shows those bytes, a box here is drawn as placing.py draws it (its mesh on the plain item) and talks through the chat.

THE NUMBERS, READ in the game's recipes (emulator_out/swarm4/game-side/reader/out/all_DCR.txt, the line beside each):
  * slots: ITF_IItemContainer.InitialSlotCount of each box (BOXES);
  * a "remote" cabinet (pantry, smelting bin, icebox, wardrobe, storage shed) holds nothing itself: F at it opens the
    first main cabinet of the claim (a storage cabinet or crate) and it adds NumExtraSlotsForCabinet slots to that one
    (DR_StorageCabinet_Remote.txt states 1 and 8). OURS: "the claim" is everything the player has put up; the nearest
    main cabinet is the one. NOT made: that a pantry shows only food and a wardrobe only clothing (the filter groups
    STUI_ItemFilterGroup_* were not read), and the 6 expansion slots of the storage cabinet (NumExpansionSlots);
  * a box with something in it cannot be picked up (the guard RequireEmptyStorage of its recipe, in data/trade.json);
  * the shipping bin sells what is in it for ranch coins, each thing at its own sell price (DR_ShippingBin.txt lines
    30-36, 87, 100-132: after the morning, or when ITF_IShippingBin.Sell is called). The server has no time of day, so
    OURS: "/camp ship" sells now. What has no sell price stays in the bin.
OURS: a stack in a box is as large as in the backpack. A thing loses its wear when it goes into a box (the server keeps
items of a box as key and count).

COLLECTIBLES, READ in DR_LegacyCollectible.txt: F at one within 250 units, 5 seconds of looking, and the player has its
unlock for good ("Unlock" of its recipe); nothing goes into the backpack and it stays where it stands. Where they stand:
17 of the 18 have one point each in the layouts of the game's large places (the layouts file of stations.py: Boomtown,
Mission, Shipyard, ...); the outlaw chair has none. The server knows where a place of the game is from
data/poi_places.json (outposts.py, source "read"), so they stand there; the layouts file has to be on this computer (stations.LAYOUTS;
without it the log says "nothing of LegacyCollectible stands at a place").
Drawn like something put up, with its own mesh number where the game's list has a plain one (7 of 18: MESHES); the others
are a sack, because their meshes are painted ones or have no number (the painted member of script 36 was never sent).
What the game does with the unlock (the list in the Legacy window, a decoration to place at home) is not made: the
message that grants an unlock was never read. The server keeps the finds and tells events ("open", "collect")."""
from __future__ import annotations

import logging
import math
import os

from . import events, prompts, stations
from .trade import Refused, data, find, name_of, pieces, plan, take_out
from .. import switches

log = logging.getLogger("ds.storage")

SWITCH, COLLECT_SWITCH = "ALTA_STORAGE", "ALTA_COLLECT"
BOXES = {                                    # key -> slots. all_DCR.txt, the line of InitialSlotCount
    "storage_box_common_t1": 18,             # 50856
    "storage_box_common_t2": 30,             # 50873
    "storage_box_common_t3": 36,             # 50891
    "storage_box_common_t4": 42,             # 50909
    "storage_box_rare_t3": 42,               # 50927
    "storage_box_rare_t4": 48,               # 50945
    "storage_cabinet": 50,                   # 50997 (ITF_IStorage.InitialSlotCount beside it says 40, line 51000: the
                                             # container is made with the first; INFERRED which of the two the game shows)
    "storage_crate": 40,                     # 51186
    "shipping_bin": 12,                      # 51225
}
REMOTE = {                                   # key -> NumExtraSlotsForCabinet
    "furniture_icebox": 30,                  # 16983
    "furniture_wardrobe": 30,                # 17627
    "storage_cabinet_remote_pantry": 30,     # 51069
    "storage_cabinet_remote_smelting_bin": 30,       # 51114
    "storage_cabinet_remote_storage_shed": 0,        # it names none
}
MAIN = ("storage_cabinet", "storage_crate")  # ITF_IStorageCabinet
BIN = "shipping_bin"
AT_HAND = 500.0                              # how near a box has to be for /camp put and take (crafting.REACH)

# --- collectibles ---
PREFIX = "legacy_collectible_"
MESHES = {                                   # key -> the number of its plain mesh in the game's list (MEASURED: Alta.adic)
    "ainu_bear_carving": 8082, "coffee_mill": 11128, "dragonfly_tiffany_lamp": 10649, "lilies_tiffany_lamp": 10649,
    "mosaic_tiffany_lamp": 10649, "jackalope_carving": 11065, "sextant": 11255,
}
ALL = ("ainu_bear_carving", "cazuela", "clay_olla", "coffee_mill", "dragonfly_tiffany_lamp", "gothic_incense_burner",
       "jackalope_carving", "lilies_tiffany_lamp", "mosaic_tiffany_lamp", "outlaw_chair", "sarten", "satin_lamp", "sextant",
       "ship_wheel", "tonala_amarillo", "tonala_azul", "tonala_cafe", "tonala_rojo")
NAMES = {"ainu_bear_carving": "Ainu Bear Carving", "clay_olla": "Clay Olla", "sarten": "Sartén"}   # else from the key
CHANNEL = "LegacyCollectible"
LOOK_TIME, LOOK_REACH = 5.0, 250.0           # READ: LootingTime and the reach of DR_LegacyCollectible
REACH = 350.0                                # placing.REACH: how near F finds it
STAND, LEAVE, LOOK = 15_000.0, 19_500.0, 1.0  # as stations.py
BUTTON = "collectible"                       # READ: PromptText of every DCR_LegacyCollectible; Duration 0, the 5 s come after F
prompts.KINDS.setdefault(BUTTON, prompts.Kind((prompts.CONTENT, "DR_LegacyCollectible.Prompt"), 0.0))


def _on(name: str) -> bool:
    return switches.on(name, other=True)


def wanted() -> bool:
    return _on(SWITCH)


def collect_wanted() -> bool:
    return _on(COLLECT_SWITCH)


def slots_of(key: str) -> int:
    """How many slots a box has by itself; 0 for a thing that holds nothing."""
    return BOXES.get(key, 0)


def title(key: str) -> str:
    """The name of a collectible."""
    short = key.removeprefix(PREFIX)
    return NAMES.get(short) or short.replace("_", " ").title()


def _stack(key: str) -> float:
    from .item_moves import most
    try:
        return max(1.0, float(most(key)))
    except Exception:  # noqa: BLE001 - an item the server cannot give
        return 1.0


class Box:
    """What one box holds: slot -> [item, how many]."""

    def __init__(self, key: str) -> None:
        self.key, self.slots, self.where = key, {}, ""    # where: "key@x,y", the name it is saved by
        self.gear: list = []                             # [[item, record]] of the special and worn things in it (gear.py)
        self.extras: dict[int, dict] = {}                # slot -> the condition of the one thing in it (box_wear.py, ALTA_BOX_WEAR)

    def count(self, item: str) -> float:
        return sum(n for k, n in self.slots.values() if k == item)

    def items(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for k, n in self.slots.values():
            out[k] = out.get(k, 0.0) + n
        return out

    def room(self, item: str, size: int) -> float:
        """How many of this item still go in."""
        high = _stack(item)
        free = sum(1 for s in range(size) if s not in self.slots)
        return free * high + sum(high - n for s, (k, n) in self.slots.items() if k == item and s < size)

    def put(self, item: str, count: float, size: int, extras: dict | None = None) -> float:
        """Onto stacks of the same first, then into the lowest free slots. -> how many went in."""
        left, high = float(count), _stack(item)
        for slot in sorted(self.slots):
            if self.slots[slot][0] == item and left > 0 and self.slots[slot][1] < high:
                more = min(left, high - self.slots[slot][1])
                self.slots[slot][1] += more
                left -= more
        for slot in range(size):
            if left <= 0:
                break
            if slot not in self.slots:
                self.slots[slot] = [item, min(left, high)]
                left -= self.slots[slot][1]
                self.extras.pop(slot, None)
                if extras:
                    self.extras[slot] = dict(extras)
        return count - left

    def take(self, item: str, count: float) -> float:
        """Out of the highest slots first. -> how many came out."""
        left = float(count)
        for slot in sorted(self.slots, reverse=True):
            if self.slots[slot][0] == item and left > 0:
                n = min(left, self.slots[slot][1])
                left -= n
                self.lower(slot, n)
        for row in [r for r in self.gear if r[0] == item][int(self.count(item)):]:
            self.gear.remove(row)                        # never more records than things
        return count - left

    def lower(self, slot: int, n: float) -> None:
        """So many less in this slot."""
        self.slots[slot][1] -= n
        if self.slots[slot][1] <= 0:
            del self.slots[slot]
            self.extras.pop(slot, None)

    def dump(self) -> dict:
        return {**{str(s): [k, n, *([dict(self.extras[s])] if self.extras.get(s) else [])] for s, (k, n) in sorted(self.slots.items())},
                **({"gear": [list(r) for r in self.gear]} if self.gear else {})}

    def load(self, saved: dict) -> None:
        from . import box_wear, gear, item_catalog
        rows, self.slots, self.extras = item_catalog.rows(), {}, {}
        self.gear = gear.rows_of((saved or {}).get("gear"))
        for s, v in (saved or {}).items():
            if s == "gear":
                continue
            try:
                if v[0] in rows and float(v[1]) > 0:
                    self.slots[int(s)] = [str(v[0]), float(v[1])]
                    if len(v) > 2 and box_wear.clean(v[2]):
                        self.extras[int(s)] = box_wear.clean(v[2])
            except (TypeError, ValueError, IndexError):
                continue
        box_wear.adopt(self)


class Storage:
    """One for each join; `trade` is trade.Trade. It takes over greeting, use and take of placing.py for the boxes (and, with
    ALTA_COLLECT, for the collectibles), and hands every other thing on as it was."""

    def __init__(self, trade) -> None:
        self.trade, self.world = trade, trade.world
        self.boxes: dict[int, Box] = {}                  # number of the thing -> what it holds
        self.kept: dict[str, dict] = {}                  # "key@x,y" -> the contents of a box that is not in the world now
        self.found: list[str] = []                       # the collectibles the player has, in the order found
        self.standing: dict[int, str] = {}               # number of a collectible in the world -> its key
        self.stood: dict[str, list] = {}                 # place -> the numbers that stand for it
        self.looking: int | None = None                  # the collectible the player is looking over
        self._next_look, self._full = 0.0, False
        placing = trade.placing
        self._near, self._greeting, self._use, self._take = placing.near, placing.greeting, placing.use, placing.take
        placing.greeting, placing.use, placing.take = self.greeting, self.use, self.take
        if collect_wanted():
            placing.near = self.near
            feed = trade.feed_input

            def feed_input(buttons, yaw, in_window=False):
                feed(buttons, yaw, in_window)
                self.look()
            trade.feed_input = feed_input

    # ---- boxes ----
    def _key(self, number: int) -> str | None:
        return self.trade.placing.up.get(number)

    def _where(self, number: int, key: str) -> str:
        x, y, _ = self.world.things[number].place
        return f"{key}@{round(x)},{round(y)}"

    def tidy(self) -> None:
        for number in [n for n in self.boxes if n not in self.world.things or n not in self.trade.placing.up]:
            box = self.boxes.pop(number)
            if box.slots and box.where:                  # the world was made anew under it: its things wait
                self.kept[box.where] = box.dump()
        for number in [n for n in self.standing if n not in self.world.things]:
            del self.standing[number]

    def box(self, number: int) -> Box | None:
        """The contents of a box that stands; None for a thing that holds nothing itself."""
        key = self._key(number)
        if not wanted() or key not in BOXES or number not in self.world.things:
            return None
        box = self.boxes.get(number)
        if box is None:
            box = self.boxes[number] = Box(key)
            box.where = self._where(number, key)
            saved = self.kept.pop(box.where, None)
            if saved is None:                            # the camp was not put back where it stood (no ALTA_SAVE_WORLD):
                waiting = next((w for w in self.kept if w.startswith(key + "@") and not self._stands(w)), None)
                saved = self.kept.pop(waiting) if waiting else None      # OURS: the next box of that kind gets it
            if saved:
                box.load(saved)
        return box

    def _stands(self, where: str) -> bool:
        up, things = self.trade.placing.up, self.world.things
        return any(n in things and self._where(n, k) == where for n, k in up.items())

    def size(self, number: int) -> int:
        """The slots of a box now: its own, and for a main cabinet what the remote ones add."""
        key = self._key(number)
        size = slots_of(key)
        if key in MAIN and self.main() == number:
            size += sum(REMOTE[k] for n, k in self.trade.placing.up.items() if k in REMOTE and n in self.world.things)
        return size

    def main(self, near: int | None = None) -> int | None:
        """The main cabinet of the claim: the storage cabinet or crate nearest to the player (or to the thing `near`)."""
        things = self.world.things
        at = things[near].place[:2] if near in things else self.world.player.position[:2]
        mains = [(math.dist(at, things[n].place[:2]), n) for n, k in self.trade.placing.up.items() if k in MAIN and n in things]
        return min(mains)[1] if mains else None

    def target(self, number: int) -> int:
        """The box a thing opens: itself, or for a remote cabinet the main one. Refused: there is none."""
        key = self._key(number)
        if key in REMOTE:
            main = self.main(number)
            if main is None:
                raise Refused(f"{name_of(key)} opens your storage cabinet, and none stands: put a storage cabinet or crate up")
            return main
        if key not in BOXES:
            raise Refused(f"{name_of(key) if key else 'that'} holds nothing")
        return number

    def at_hand(self) -> int:
        """The box the player means: the one looked at, else the nearest within reach. Refused: none."""
        self.tidy()
        number = self.trade.placing.near()
        if number is not None and self._key(number) in (*BOXES, *REMOTE):
            return self.target(number)
        things, (x, y) = self.world.things, self.world.player.position[:2]
        near = [(math.dist((x, y), things[n].place[:2]), n) for n, k in self.trade.placing.up.items()
                if n in things and k in (*BOXES, *REMOTE)]
        near = [(far, n) for far, n in near if far <= AT_HAND]
        if not near:
            raise Refused("no storage box stands near you (/place puts one up)")
        return self.target(min(near)[1])

    def text(self, number: int) -> str:
        box, key, size = self.box(number), self._key(number), self.size(number)
        inside = sorted(box.items().items(), key=lambda kv: name_of(kv[0]))
        said = ", ".join(pieces(n, k) for k, n in inside[:25]) + (f" and {len(inside) - 25} more" if len(inside) > 25 else "")
        head = f"{name_of(key)} ({len(box.slots)} of {size} slots)"
        if key == BIN:
            worth = self.worth(box)
            return (f"{head}: {said or 'empty'}." + (f" Worth {worth:g} coins: /camp ship sells it." if worth else "")
                    + "\n/camp put wood 20 puts something in, /camp take wood takes it back.")
        return f"{head}: {said or 'empty'}.\n/camp put wood 20 puts something in, /camp take wood takes it out, /camp take all empties it."

    def _amount(self, words: list[str]) -> tuple[str, float | None]:
        """("wood", 20), ("wood", None) for all of it."""
        if len(words) > 1 and words[-1].replace(".", "", 1).isdigit():
            count = float(words[-1])
            if count < 1 or count != int(count):
                raise Refused("say a whole number")
            return " ".join(words[:-1]), count
        if len(words) > 1 and words[-1].lower() == "all":
            return " ".join(words[:-1]), None
        return " ".join(words), None

    def put(self, number: int, text: str) -> str:
        """Out of the backpack into the box: "wood 20", "wood" (all of it). Raises Refused."""
        box, key, bag = self.box(number), self._key(number), self.trade.bag
        name, count = self._amount(text.split())
        if not name:
            raise Refused("say what: /camp put wood 20")
        mine = sorted({k for _, k, _ in bag.slots.values()})
        item = find(name, mine)
        if key == BIN and not self.price(item):
            raise Refused(f"nobody buys {name_of(item)}: it does not go into the shipping bin")
        held = set(bag.in_hands()) if callable(getattr(bag, "in_hands", None)) else set()
        locked = set(getattr(bag, "locked", ()) or ())
        free = sum(n for slot, (entity, k, n) in bag.slots.items() if k == item and entity not in held and slot not in locked)
        if free <= 0:
            raise Refused(f"your {name_of(item)} is in your hand or locked")
        want = free if count is None else count
        if want > free:
            raise Refused(f"you have {free:g} {name_of(item)} to put away")
        want = min(want, box.room(item, self.size(number)))
        if want < 1:
            raise Refused(f"{name_of(key)} is full")
        want = float(math.floor(want))
        take, left = {}, want                            # small stacks first; never the one in the hand or a locked one
        for slot, (entity, k, n) in sorted(bag.slots.items(), key=lambda s: (s[1][2], s[0])):
            if k == item and left > 0 and entity not in held and slot not in locked:
                take[slot] = min(left, n)
                left -= take[slot]
        from . import box_wear, gear                     # ALTA_BOX_WEAR: slot by slot, with the mods. Else gear.py's list for the whole box
        worn = box_wear.parts(self.world, bag, take)
        if not box_wear.on():
            box.gear += gear.taken(bag, take)
        take_out(bag, take)
        from . import lawless_marks                      # ALTA_LAWLESS_ITEMS: what was lawless is it again when it comes out
        lawless_marks.put_down()
        for n, extras in worn:
            box.put(item, n, self.size(number), extras)
        self.trade.changed()
        log.info("[STORAGE] %g %s into %s (entity %d)", want, item, key, number)
        return f"Put {pieces(want, item)} into {name_of(key)}." + ("" if count is None or want == count else f" It is full now.")

    def take_out(self, number: int, text: str) -> str:
        """Out of the box into the backpack: "wood 20", "wood", "all". Raises Refused."""
        box, key = self.box(number), self._key(number)
        if not box.slots:
            raise Refused(f"{name_of(key)} is empty")
        if text.strip().lower() in ("all", "everything"):
            back = box.items()
        else:
            name, count = self._amount(text.split())
            if not name:
                raise Refused("say what: /camp take wood 20, or /camp take all")
            item = find(name, sorted(box.items()))
            there = box.count(item)
            if count is not None and count > there:
                raise Refused(f"there are {there:g} {name_of(item)} in it")
            back = {item: there if count is None else count}
        from . import box_wear, gear                     # what has a condition comes one by one, and stays where there is no room
        came = {item: box_wear.take(self.world, self.trade.giver, box, item, n) for item, n in back.items() if box_wear.has(box, item)}
        if came and not any(came.values()) and len(came) == len(back):
            raise Refused("your backpack has no room for it")
        back = {item: n for item, n in back.items() if item not in came}
        there, kept = gear.before(self.trade), []
        for item, n in back.items():
            rows = [r for r in box.gear if r[0] == item][:int(n)]
            box.gear = [r for r in box.gear if not any(r is one for one in rows)]
            kept += rows
            box.take(item, n)
        said = self.trade.hand_over(back)
        gear.returned(self.trade, there, kept)
        back.update({item: n for item, n in came.items() if n})
        self.trade.changed()
        log.info("[STORAGE] out of %s (entity %d): %s", key, number, back)
        return f"Out of {name_of(key)}: {', '.join(pieces(n, k) for k, n in back.items())}." + (f" {said}" if said else "")

    # ---- the shipping bin ----
    @staticmethod
    def price(item: str) -> float:
        return float((data()["prices"].get(item) or {}).get("sell") or 0.0)

    def worth(self, box: Box) -> float:
        return round(sum(self.price(k) * n for k, n in box.items().items()), 2)

    def ship(self, number: int | None = None) -> str:
        """Sell what the shipping bin holds (READ: every stack at its own sell price, for ranch coins)."""
        if number is None:
            things = self.world.things
            bins = [n for n, k in self.trade.placing.up.items() if k == BIN and n in things]
            if not bins:
                raise Refused("you have no shipping bin up")
            x, y = self.world.player.position[:2]
            number = min(bins, key=lambda n: math.dist((x, y), things[n].place[:2]))
        from . import trading                            # ALTA_SHOP_RULES: every morning, by letter
        if trading.waits_for_morning():
            raise Refused(trading.BIN_WAIT)
        box = self.box(number)
        self.trade.purse()                               # refuses before anything is taken (no money: ALTA_MONEY)
        sold = {k: n for k, n in box.items().items() if self.price(k) > 0}
        total = round(sum(self.price(k) * n for k, n in sold.items()), 2)
        if not sold or total <= 0:
            raise Refused("there is nothing to sell in the shipping bin")
        for item, n in sold.items():
            box.take(item, n)
            events.tell("sell", item=item, count=n, price=round(self.price(item) * n, 2))
        self.trade.shops._earn(total, "coins")
        log.info("[STORAGE] the shipping bin sold %s for %g coins", sold, total)
        return f"Shipped {', '.join(pieces(n, k) for k, n in sold.items())} for {total:g} coins."

    # ---- F and P ----
    def near(self) -> int | None:
        self.tidy()
        return self._near() or self.trade.in_front(self.standing, REACH)

    def greeting(self, number: int) -> str:
        if number in self.standing:
            key = self.standing[number]
            return f"{title(key)}: " + ("you have found this one" if key in self.found else "F looks it over (5 seconds)")
        key = self._key(number)
        if wanted() and key in BOXES:
            box = self.box(number)
            return f"{name_of(key)} ({len(box.slots)} of {self.size(number)} slots): F tells what is in it" + \
                (", P takes it down" if not box.slots else "")
        if wanted() and key in REMOTE:
            return f"{name_of(key)}: F opens your storage cabinet, P takes it down"
        return self._greeting(number)

    def use(self, number: int) -> str:
        if number in self.standing:
            return self.look_over(number)
        if wanted() and self._key(number) in (*BOXES, *REMOTE):
            target = self.target(number)
            events.tell("open", thing=self._key(target), id=target)
            return self.text(target)
        return self._use(number)

    def take(self, number: int) -> str:
        if number in self.standing:
            raise Refused(f"{title(self.standing[number])} stays where it is: F looks it over")
        key = self._key(number)
        if wanted() and key in BOXES:
            guards = (data()["placed"].get(key) or {}).get("guards", ())
            if self.box(number).slots and "RequireEmptyStorage" in guards:
                raise Refused(f"empty {name_of(key)} first (/camp take all): it cannot be carried with things in it")
        if wanted() and key in REMOTE and REMOTE[key]:
            main = self.main(number)
            if main is not None and len(self.box(main).slots) and max(self.box(main).slots) >= self.size(main) - REMOTE[key]:
                raise Refused(f"your storage cabinet uses the slots {name_of(key)} adds: take things out of it first")
        said = self._take(number)
        self.boxes.pop(number, None)
        return said

    # ---- collectibles ----
    def places(self) -> list[tuple]:
        """(name, [(collectible, x, y, z or None, yaw)]) of what should stand near: the game's places the server
        knows."""
        out, plans = [], stations.layouts(CHANNEL)
        for p in getattr(getattr(self.world, "outposts", None), "places", ()) or ():
            if p.kind in plans:
                rows = []
                for key, lx, ly, lz, turn in plans[p.kind]:
                    x, y = stations.turned(p.at, p.yaw, lx, ly)
                    rows.append((key, x, y, round(p.at[2] + lz, 1) if p.source == "read" else None, p.yaw + turn))
                out.append((p.key, tuple(p.at[:2]), rows))
        return out

    def look(self) -> None:
        """With every input of the game: once a second the collectibles of the places near the player come and go."""
        now = self.world.clock
        if now < self._next_look or self.world.player is None:
            return
        self._next_look = now + LOOK
        try:
            self.tidy()
            x, y = self.world.player.position[:2]
            known = {name: (at, rows) for name, at, rows in self.places()}
            for name in [n for n in self.stood if n not in known or math.dist((x, y), known[n][0]) > LEAVE]:
                for number in self.stood.pop(name):
                    if number in self.standing:
                        self.world.remove_thing(number)
                        del self.standing[number]
            for name, (at, rows) in known.items():
                if name not in self.stood and math.dist((x, y), at) <= STAND:
                    self.stood[name] = [n for n in (self._stand(*row) for row in rows) if n is not None]
        except Exception:  # noqa: BLE001 - the player comes first
            log.exception("[COLLECT] the collectibles could not be looked after")
            self._next_look = now + 30.0

    def _stand(self, key: str, x: float, y: float, z: float | None, yaw: float) -> int | None:
        from . import loot
        if z is None:
            land = self.trade.placing.land
            known = land.at(x, y) if land else None
            z = round(self.world.approximate_ground_height(x, y) if known is None else known, 1)
        mesh = MESHES.get(key.removeprefix(PREFIX), loot.BAG_MESH)
        try:
            spawn = loot._spawn(loot.BAG_CARRIER, loot.placed(mesh), (x, y, z), round((yaw + 180.0) % 360.0 - 180.0, 1))
            number = self.world.add_thing(spawn).number
        except Exception as ex:  # noqa: BLE001 - no room in the messages, or it cannot be made
            if not self._full:
                self._full = True
                log.warning("[COLLECT] no collectible: %s: %s", type(ex).__name__, ex)
            return None
        self.standing[number] = key
        self._button(number, key)
        log.info("[COLLECT] %s is entity %d at %.0f,%.0f,%.0f (mesh %d)", key, number, x, y, z, mesh)
        return number

    def _button(self, number: int, key: str) -> None:
        """The game's own words and name on it (a sack would say "Open"). READ: who has the unlock gets no prompt (RejectInteractors)."""
        if key in self.found:
            prompts.hide(self.world, number)
            return
        name = "".join(word.capitalize() for word in key.removeprefix(PREFIX).split("_"))
        prompts.show(self.world, number, BUTTON, (prompts.CONTENT, f"STUI_Unlock_LegacyCollectible_{name}.Name"))

    @staticmethod
    def _hud(text: str) -> str:
        """Also on the HUD: the server's chat lines are off for the owner."""
        try:
            from . import hud_status
            hud_status.hint(text)
        except Exception as ex:  # noqa: BLE001 - the chat has it
            log.info("[COLLECT] not shown on the HUD: %s: %s", type(ex).__name__, ex)
        return text

    def look_over(self, number: int) -> str:
        """F at a collectible: five seconds near it, then it is found."""
        key = self.standing[number]
        if key in self.found:
            return f"{title(key)}: you have found this one already."
        if self.looking == number:
            return f"You are looking {title(key)} over already."
        self.looking = number
        self.world.at(self.world.clock + LOOK_TIME, lambda: self._looked(number))
        self._hud(f"{title(key)}: stay with it for 5 seconds")
        return f"You look {title(key)} over. Stay with it for 5 seconds."

    def _looked(self, number: int) -> None:
        if self.looking != number:
            return
        self.looking = None
        key, thing = self.standing.get(number), self.world.things.get(number)
        if key is None or thing is None or self.world.player is None or key in self.found:
            return
        if math.dist(self.world.player.position[:2], thing.place[:2]) > LOOK_REACH:
            self._hud("You walked away: F at it again, and stay 5 seconds")
            self.trade.say(f"You walked away from {title(key)}: F at it again, and stay 5 seconds.")
            return
        self.found.append(key)
        self._hud(f"Collectible found: {title(key)} ({len(self.found)} of {len(ALL)})")
        for other in [n for n, k in self.standing.items() if k == key]:
            self._button(other, key)
        events.tell("open", thing=key, id=number)
        events.tell("collect", item=key, count=len(self.found))
        log.info("[COLLECT] %s is found: %d of %d", key, len(self.found), len(ALL))
        self.trade.say(f"Collectible found: {title(key)} ({len(self.found)} of {len(ALL)}). /camp finds lists them.")

    def finds(self) -> str:
        have = ", ".join(title(k) for k in self.found) or "none yet"
        left = [title(PREFIX + k) for k in ALL if PREFIX + k not in self.found]
        return f"Collectibles found ({len(self.found)} of {len(ALL)}): {have}." + (f"\nStill out there: {', '.join(left)}." if left else "")

    # ---- the chat ----
    def command(self, rest: str) -> str:
        """/camp, /camp put .., /camp take .., /camp ship, /camp finds."""
        first, _, more = rest.strip().partition(" ")
        first, more = first.lower(), more.strip()
        if first == "finds":
            if not collect_wanted():
                raise Refused("collectibles are switched off (ALTA_COLLECT=1)")
            return self.finds()
        if not wanted():
            raise Refused("storage boxes are switched off (ALTA_STORAGE=1)")
        if first == "ship":
            return self.ship()
        number = self.at_hand()
        if first == "put":
            return self.put(number, more)
        if first == "take":
            return self.take_out(number, more)
        return self.text(number)

    # ---- saving ----
    def dump(self) -> dict:
        self.tidy()
        boxes = dict(self.kept)
        for number in list(self.trade.placing.up):
            box = self.box(number)
            if box is not None and box.slots:
                boxes[box.where or self._where(number, box.key)] = box.dump()
        return {"boxes": boxes, "found": list(self.found)}

    def load(self, saved: dict | None) -> None:
        self.load_boxes(saved)
        self.load_found(saved)

    # With a saved game the two halves lie apart (world start split, 23 December 2026): what the boxes hold is the WORLD's
    # (key and place, never a thing's number), what was found is the CHARACTER's.
    def dump_boxes(self) -> dict:
        return {"boxes": self.dump()["boxes"]}

    def load_boxes(self, saved: dict | None) -> None:
        saved = saved if isinstance(saved, dict) else {}
        self.kept = {str(k): v for k, v in (saved.get("boxes") or {}).items() if isinstance(v, dict) and v}

    def dump_found(self) -> dict:
        return {"found": list(self.found)}

    def load_found(self, saved: dict | None) -> None:
        saved = saved if isinstance(saved, dict) else {}
        self.found = [k for k in saved.get("found") or () if isinstance(k, str) and k.removeprefix(PREFIX) in ALL]


# --- logs ---------------------------------------------------------------------------------------------------------------
LOGS = """A felled log is not an item of the backpack: its recipe has no "storable" part. The game carries it in the arms
(one at a time, slower, no weapon), lays it on the ground, on a log holder or a sled, and a saw takes it from there.
The server gives timber straight into the backpack instead, so nothing is lost; carrying is not made. What it needs is in
the note holes-storage-stations.md."""


# --- what the other modules call ---------------------------------------------------------------------------------------
def of(trade) -> Storage | None:
    return getattr(trade, "storage", None)


def attach(trade) -> Storage | None:
    """The storage of this join; None, and nothing touched, without ALTA_STORAGE and ALTA_COLLECT."""
    if trade is None or not (wanted() or collect_wanted()):
        return None
    if of(trade) is not None:                            # asked twice: the same one
        return of(trade)
    made = Storage(trade)
    trade.storage = made
    return made


def camp(trade, rest: str) -> str:
    """HOOK for trade_commands.py: the one chat command of storage.py and stations.py.
    /camp [put wood 20 | take wood | take all | ship | fuel [wood 5 | take] | dig | finds | logs | stations]"""
    first = rest.strip().partition(" ")[0].lower()
    if first == "logs":
        return LOGS.replace("\n", " ")
    if first in ("fuel", "dig", "stations"):
        made = stations.of(trade)
        if made is None:
            raise Refused({"dig": "digging is switched off (ALTA_DIG=1)"}.get(first, "the fuel of stations is switched off (ALTA_STATIONS=1)"))
        return made.command(rest)
    made = of(trade)
    if made is None:
        raise Refused("collectibles are switched off (ALTA_COLLECT=1)" if first == "finds"
                      else "storage boxes are switched off (ALTA_STORAGE=1)")
    return made.command(rest)


_kept: dict = {}                             # within one run of the server: the storage of the join before


def joined(server) -> Storage | None:
    """For ds/server.py, once for each join, after the trade, the progression and the gameplay are made. Never raises."""
    try:
        made = attach(getattr(server, "trade", None))
        if made is None:
            return None
        from . import progress_save
        keeper, world = stations._keeper(server), progress_save.world_register(server)
        if world is not None:                            # a saved game: the boxes are the world's, the finds the character's
            mine = progress_save.character_register(server)
            def boxes_back(saved) -> None:               # what cannot be read stays in the file, and is not written over
                if not isinstance(saved, dict) or not isinstance(saved.get("boxes") or {}, dict):
                    raise ValueError("no boxes")
                made.load_boxes(saved)
            progress_save.keep(world, "storage", made.dump_boxes, boxes_back)
            if mine is not None:
                if "collectibles" not in mine._stored:   # a file from before the split: they lie in the old part "storage"
                    made.load_found(mine._stored.get("storage") or world._stored.get("storage"))
                progress_save.keep(mine, "collectibles", made.dump_found, made.load_found)
                progress_save.moved(mine, world, "storage")
            keeper = world
        else:
            if keeper is not None:
                keeper.add("storage", made.dump, made.load)
            stations._back(keeper, "storage", made, _kept.get("storage"))
        _kept["storage"] = made
        log.info("[STORAGE] boxes %s (%d saved), collectibles %s (%d of %d found)%s", "on" if wanted() else "off",
                 len(made.kept), "on" if collect_wanted() else "off", len(made.found), len(ALL),
                 "" if keeper is not None else "; nothing of it is saved to the disk (no keeper: ALTA_SAVE with the progression)")
        return made
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[STORAGE] left out: %s: %s", type(ex).__name__, ex)
        return None
