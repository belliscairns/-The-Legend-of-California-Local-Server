"""More that can be done with what one carries: Store All, unload a gun, split by a number, destroy (swarm 13, worker 8).

  ALTA_CARRY_MOVES=store,rows,tools      (1: all of them). Off without it, byte for byte. No new form: list window, red lines, prompts
      store   the button "Store All" of the inventory (the game's event StoreAllItems) puts everything into the player's own storage box:
              the one whose list is open, else the one looked at, else the nearest within 5 m. The game's red line when there is none
      rows    in the list of an own box, under "Put something in": "Put everything in" and "Add to what is in it"
      tools   the key DELETE opens the list "Your things"; a thing's page unloads a gun, splits off so many, and destroys (it asks again).
              With the inventory open: R held and a right click on a gun unloads it, DELETE held and a right click opens that thing's page

READ emulator_out/swarm4/game-side/reader/out/:
  DR_InventoryPanel (703) node 3    StoreAllItems: sound AAE_UI_Button_DepositAll; without an active container the red line "No Storage
                            Container Open"; MoveAll of the backpack, then of each expansion bag, into it; what is soft-locked stays
  DR_Component_PlayerCommands       Unload (70): only a gun with rounds in it, EmptyWeapon to the receiver. Split (90): MaxStack and Count over 1
                            and a free slot, else "No Space to Split"; its box begins at half, from 1 to all but one. No command destroys: only the
                            container has DestroyItems. The three come from a menu on the tile, scripts 1365 and 1260 on the body, which this
                            server never sent; so the list window stands in for them (OURS), with the game's numbers and words
OURS: the key and the pages; "Add to what is in it"; that a locked stack is not destroyed; the reach of 5 m is storage.AT_HAND.
OURS, 28 December 2026: the key does not open the list in a frame in which the chat key is down too, nor while the chat is open to type,
and a list the key opened is shut again when the chat key follows within ROLL seconds. MEASURED that day, 16:05:24.007: "buttons 30,54
(Chat, Delete)" in one frame, the only Delete of the session; the list lay open under the chat for 11 s. IA_Delete is Backspace too, the
key beside Enter: INFERRED that one finger met both.
UNKNOWN: whether the game sends DELETE and R while its inventory is open (it does send I and Tab). The page needs neither."""
from __future__ import annotations

import logging
import math

from . import company_page, shop_pages
from .shop_pages import Line, Page
from .. import switches

log = logging.getLogger("ds.carry_moves")

SWITCH, WORDS = "ALTA_CARRY_MOVES", ("store", "rows", "tools")
STORE_ALL, DEPOSIT_ALL, SOUND_NUMBER = "StoreAllItems", "AAE_UI_Button_DepositAll", 21302       # the sound's number is loot_drag.py's
RELOAD, DELETE = 2, 54                                   # READ input_actions.json: IA_Reload (R), IA_Delete (Delete, Backspace)
ROLL = 0.3                                               # OURS: seconds; two keys under one finger come down so far apart at most
NO_BOX, NO_SPLIT = "No storage container open", "No space to split"
_now: "Moves | None" = None


def words() -> frozenset:
    said = {w.strip().lower() for w in switches.text(SWITCH).replace("+", ",").split(",") if w.strip()}
    if said & {"1", "on", "yes", "true", "all"}:
        return frozenset(WORDS)
    for wrong in sorted(said - set(WORDS) - {"0", "off", "no", "false"}):
        log.warning("%s: %r is none of %s", SWITCH, wrong, ", ".join(WORDS))
    return frozenset(said & set(WORDS))


# --- into the own boxes --------------------------------------------------------------------------------------------------
def store_all(trade, store, number: int, only=None) -> str:
    """Everything of the backpack and then of the extra bag that is neither locked nor in the hand, into this box; `only`: these items.
    Refused: nothing went in."""
    from . import equipment
    from .item_lock import free
    from .trade import Refused, name_of
    box, went, full = store.box(number), 0, None
    for key in dict.fromkeys(row[1] for row in free(trade.bag).values()):
        if only is not None and key not in only:
            continue
        have = sum(n for _, k, n in free(trade.bag).values() if k == key)
        try:
            store.put(number, f"{key.replace('_', ' ')} all")
        except Refused as ex:                            # it is full, or a shipping bin that nobody buys this from
            full = full or ex
            continue
        went += 1
        if any(k == key for _, k, _ in free(trade.bag).values()) and have:
            full = full or Refused("full")
    worn = equipment.now()
    pouch = worn.pouch() if worn is not None else None
    for slot, (entity, key, count) in sorted(pouch.slots.items()) if pouch is not None else ():
        if slot in pouch.locked or (only is not None and key not in only) or (store._key(number) == "shipping_bin" and not store.price(key)):
            continue
        put = box.put(key, count, store.size(number))
        if put > 0:
            went += 1
            if count - put > 0:
                pouch.slots[slot] = (entity, key, count - put)
            else:
                from . import gear                       # as storage.put: how good and how worn it is goes along
                box.gear += gear.taken(pouch, {slot: count})
                del pouch.slots[slot]
        if put < count:
            full = full or Refused("full")
    from . import lawless_marks                          # and what was lawless in that bag is it again when it comes out
    lawless_marks.put_down()
    if not went:
        raise full or Refused("You have nothing for it")
    trade.changed()
    return f"Put {went} kinds of things into {name_of(box.key)}." + (" It is full now." if full else "")


def put_rows(page) -> list:
    """HOOK shop_pages.PutIn.lines: the rows over the single things. [] without the switch."""
    if _now is None or not _now.here() or "rows" not in _now.words:
        return []
    store, number = page.of.store, page.of.box
    mine = shop_pages._free(page.trade.bag)
    if len(mine) < 2:
        return []

    def act(only=None):
        def do() -> str:
            said = store_all(page.trade, store, number, only() if only else None)
            _now.sound()
            return said
        return do
    out = [Line("Put everything in", act=act())]
    if set(mine) & set(store.box(number).items()):
        out.append(Line("Add to what is in it", act=act(lambda: set(store.box(number).items()))))
    return out


# --- a gun is unloaded ---------------------------------------------------------------------------------------------------
def rounds_in(anim, entity: int, item: str) -> tuple[str, int]:
    """(the kind, how many) of what is loaded in this gun, in the hands, on a key or in the backpack; ("", 0) for everything else, and while
    ALTA_AMMO is off (then rounds are no things)."""
    from . import weapons
    if not isinstance(anim, weapons.WeaponAnimation):
        return "", 0
    slot = next((n for n, e in anim.entity.items() if e == entity and n in anim.slots), None)
    key = anim.slots[slot] if slot is not None else weapons.weapon_of(item)
    if key is None or not anim._counts_ammo(key):
        return "", 0
    count = anim.rounds.get(slot, 0) if slot is not None else anim.put_away.get(entity, 0)
    kind = (anim.loaded.get(slot) if slot is not None else anim._kind_away.get(entity)) or weapons.FITS[key][0]
    return (kind, int(count)) if int(count) > 0 else ("", 0)


def unload(server, entity: int, item: str) -> str:
    """The rounds go into the backpack, what does not fit to the feet; the gun is empty. Refused: there is nothing in it."""
    from . import overflow
    from .item_moves import Refused
    anim = server.body_anim
    kind, count = rounds_in(anim, entity, item)
    if not count:
        raise Refused("It is not loaded")
    slot = next((n for n, e in anim.entity.items() if e == entity and n in anim.slots), None)
    if slot is not None and anim.reload and slot == anim.slot:
        raise Refused("You are still busy")
    overflow.of(server).give(kind, count)                # raises before anything changed
    if slot is not None:
        anim.rounds[slot] = 0
        anim.loaded.pop(slot, None)
        anim.version += 1
    else:
        anim.put_away[entity] = 0
        anim._kind_away.pop(entity, None)
    log.info("[CARRY] %d %s out of %s (entity %d)", count, kind, item, entity)
    from .trade import name_of
    return f"{count} {name_of(kind)} taken out."


# --- the pages -----------------------------------------------------------------------------------------------------------
class Things(Page):
    """Everything in the backpack, and the guns on the weapon keys that are loaded."""
    hint = "Click: what to do with it"

    def title(self) -> str:
        return "Your things"

    def rows(self) -> list[tuple]:
        """[(slot of the backpack or None, entity, item, count)]"""
        from . import inventory, weapons
        server, bag, out = _now.server, self.trade.bag, []
        anim = server.body_anim
        if isinstance(anim, weapons.WeaponAnimation):
            for n, key in sorted(anim.slots.items()):
                item = next((k for k in inventory.ITEMS if weapons.weapon_of(k) == key), None)
                if item is not None and rounds_in(anim, anim.entity[n], item)[1]:
                    out.append((None, anim.entity[n], item, 1.0))
        from .trade import name_of
        return out + sorted(((slot, *row) for slot, row in bag.slots.items()), key=lambda r: (name_of(r[2]).lower(), r[0]))

    def lines(self) -> list[Line]:
        from .trade import name_of, pieces
        return [Line((f"{name_of(item)} (in your hands)" if slot is None else pieces(count, item)) + " >", short=name_of(item) + " >",
                     go=lambda row=(slot, entity, item): self.window.turn(Thing(self.window, *row)))
                for slot, entity, item, count in self.rows()] or [Line("Your backpack is empty")]


class Thing(Page):
    hint = "Right click: do it"

    def __init__(self, window, slot: int | None, entity: int, item: str, split: int | None = None, sure: bool = False) -> None:
        super().__init__(window, 0)
        self.slot, self.entity, self.item, self.split, self.sure = slot, entity, item, split, sure

    def title(self) -> str:
        from .trade import name_of
        return name_of(self.item)

    def _count(self) -> float:
        """How many are in the slot now; 0: another thing lies there."""
        row = self.trade.bag.slots.get(self.slot) if self.slot is not None else None
        return row[2] if row is not None and row[:2] == (self.entity, self.item) else 0.0

    def _to(self, **more) -> None:
        self.window.turn(Thing(self.window, self.slot, self.entity, self.item, **more))

    def lines(self) -> list[Line]:
        from .trade import name_of, pieces
        count = self._count()
        if self.slot is not None and not count:
            return [Line("It is not there any more")]
        if self.sure:
            return [Line(f"Yes, destroy {pieces(count, self.item)}", act=self._destroy, short="Yes, destroy it")]
        if self.split is not None:
            most, n = int(count) - 1, max(1, min(int(count) - 1, self.split))
            steps = [s for s in (100, 10, 1, -1, -10, -100) if 1 <= n + s <= most]
            return [Line(f"Split off {n}", act=lambda: self._split(n), short="Split it")] + [
                Line(f"{abs(s)} {'more' if s > 0 else 'fewer'}", go=lambda s=s: self._to(split=n + s)) for s in steps]
        out, (kind, loaded) = [], rounds_in(_now.server.body_anim, self.entity, self.item)
        if loaded:
            out.append(Line(f"Unload it: {loaded} {name_of(kind)}", act=self._unload, short="Unload it"))
        if count >= 2 and count == int(count):
            half = max(1, min(int(count) - 1, math.floor(count / 2)))       # READ: the box begins at half
            out.append(Line("Split it >", go=lambda: self._to(split=half)))
        if self.slot is not None:
            out.append(Line("Destroy it >", go=lambda: self._to(sure=True)))
        return out or [Line("There is nothing to do with it")]

    def fixed(self) -> list[Line]:
        if self.sure or self.split is not None:
            return [Line("< No, keep it" if self.sure else "< Back", go=self._to)]
        return [self.back("Your things", Things(self.window, 0))]

    def _unload(self) -> str:
        said = unload(_now.server, self.entity, self.item)
        self.trade.changed()
        return said

    def _split(self, n: int) -> str:
        from .item_moves import Refused
        bag, count = self.trade.bag, self._count()
        if not 1 <= n < count:
            raise Refused("It is not there any more")
        to = next((s for s in range(bag.kind["slot_count"]) if s not in bag.slots), None)
        if to is None:
            raise Refused(NO_SPLIT)
        _now.items.move(bag, self.slot, bag, to, count=float(n))
        self.trade.changed()
        self.window.page = Things(self.window, 0)
        log.info("[CARRY] %d %s split off into slot %d", n, self.item, to)
        return f"{n} split off."

    def _destroy(self) -> str:
        from .item_moves import Refused, _put
        from .trade import pieces
        bag, count = self.trade.bag, self._count()
        if not count:
            raise Refused("It is not there any more")
        if self.slot in bag.locked:
            raise Refused("That is locked or in your hand")
        _put(bag, self.slot, None)
        anim = _now.server.body_anim
        for kept in (getattr(anim, "put_away", {}), getattr(anim, "_kind_away", {})):
            kept.pop(self.entity, None)
        self.trade.changed()
        self.window.page = Things(self.window, 0)
        log.info("[CARRY] %g %s destroyed", count, self.item)
        return f"{pieces(count, self.item)} destroyed."


class Door(company_page.Door):
    """A page that belongs to no thing of the world: it closes when the player walks away."""

    def mine(self, window) -> bool:
        return window.open and not window.keeper and isinstance(window.page, (Things, Thing))


# --- a join ----------------------------------------------------------------------------------------------------------------
class Moves:
    def __init__(self, server, items) -> None:
        self.server, self.world, self.items, self.trade = server, server.world, items, getattr(server, "trade", None)
        self.words = words()
        self.held: frozenset = frozenset((RELOAD, DELETE))       # a key that is down at the join was not pressed for this
        self.door = Door(self.trade) if self.trade is not None else None
        self._chat_key, self._by_key = True, -math.inf   # the chat key was down at the last look; when DELETE opened the list

    def here(self) -> bool:
        return _now is self and getattr(self.server, "item_moves", None) is self.items

    def sound(self) -> None:
        from . import sound
        sound.MORE.setdefault(DEPOSIT_ALL, SOUND_NUMBER)
        sound.play(self.world, DEPOSIT_ALL)

    # -- Store All --
    def feed(self, go, shot: dict) -> bool:
        done = go(shot)
        if self.items.on and self.here() and self.world.bag is not None:
            from .item_moves import BACKPACK_WINDOW
            for click in shot.get("UserWidgetInputs") or ():
                at = click["NodeId"]["Data"]
                if (at["EntityId"], at["NodeIndex"], click["PulseName"]) == (self.items.body, BACKPACK_WINDOW, STORE_ALL):
                    done |= self.items._try("store all", self.store)
        return done

    def store(self) -> str:
        from . import shop_window, storage
        from .item_moves import Refused
        store = storage.of(self.trade) if self.trade is not None else None
        if store is None or not storage.wanted():
            raise Refused(NO_BOX)
        page = getattr(shop_window._now, "page", None) if getattr(shop_window._now, "open", False) else None
        page = getattr(page, "of", page)                 # PutIn belongs to its Box
        if isinstance(page, shop_pages.Box) and page.trade is self.trade:
            number = page.box
        else:
            try:
                number = store.at_hand()
            except ValueError:
                raise Refused(NO_BOX) from None
        try:
            said = store_all(self.trade, store, number)
        except ValueError as ex:                         # trade.Refused is another class: item_moves says only its own
            raise Refused(str(ex)) from None
        self.sound()
        return said

    # -- the keys --
    def feed_input(self, buttons, blocked: bool) -> None:
        from .chat import CHAT_KEY
        held = frozenset(buttons) & {RELOAD, DELETE}
        pressed, self.held = held - self.held, held
        chat = CHAT_KEY in buttons
        chat_pressed, self._chat_key = chat and not self._chat_key, chat
        if chat_pressed and self.world.clock - self._by_key <= ROLL:
            self._shut()                                 # the same finger, one frame later: he wanted the chat
        if DELETE in pressed and not blocked and not chat and not self._typing() and "tools" in self.words:
            if self.open():
                self._by_key = self.world.clock

    def _typing(self) -> bool:
        """The chat is open to type: Backspace is this key too, and it belongs to the text."""
        return bool(getattr(getattr(getattr(self.server, "panels", None), "chat", None), "typing", False))

    def _shut(self) -> None:
        self._by_key = -math.inf
        window = self.door.window() if self.door is not None else None
        if window is not None and self.door.mine(window) and isinstance(window.page, Things):
            window.hide()
            log.info("[CARRY] the list 'Your things' is shut again: the chat key came right after the key that opened it")

    def open(self, page=None) -> bool:
        from . import shop_window
        if self.door is None or not shop_pages.enabled() or not shop_window.has("buy"):
            return False
        window = self.door.window()
        return self.door.open(page or Things(window, 0))

    def use(self, go, bag, slot: int):
        """A right click on a tile with R or DELETE held."""
        if not self.held or bag is not self.world.bag or slot not in bag.slots or not self.here():
            return go(bag, slot)
        entity, item, _ = bag.slots[slot]
        if RELOAD in self.held and rounds_in(self.server.body_anim, entity, item)[1]:
            return unload(self.server, entity, item)
        if DELETE in self.held and self.door is not None and self.open(Thing(self.door.window(), slot, entity, item)):
            return None
        return go(bag, slot)


def feed_input(server, buttons, blocked: bool) -> None:
    """HOOK ds/server.py, every input command: `buttons` as they are, also while a window is open. Never raises."""
    if _now is None or _now.server is not server or not _now.here():
        return
    try:
        _now.feed_input(buttons, blocked)
    except Exception as ex:  # noqa: BLE001 - a key must not end the server's reading
        log.error("[CARRY] a key could not be reckoned: %s: %s", type(ex).__name__, ex)


def joined(server) -> Moves | None:
    """HOOK ds/server.py, _join_windows. Never raises."""
    global _now
    _now = None
    try:
        items = getattr(server, "item_moves", None)
        if not words() or items is None or server.world.bag is None:
            return None
        from . import hooks
        made = Moves(server, items)
        if "store" in made.words:
            hooks.on(items, "feed").add(made.feed, order=50, name="carry_moves", kind="around", replace=True)
        if "tools" in made.words:                        # 7: before the guts of a fish (10) and every use of the thing: a key is held for it
            hooks.on(items, "use").add(made.use, order=7, name="carry_moves", kind="around", replace=True)
        _now = made
        log.info("[CARRY] on: %s", ", ".join(sorted(made.words)))
        return made
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[CARRY] left out: %s: %s", type(ex).__name__, ex)
        return None
