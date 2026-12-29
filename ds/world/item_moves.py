"""What the player does with the items in the backpack: move, split, stack, swap, lock, use, drop, sort (22 December 2026).

The game only asks. A drag, a right click or a click on the sort button comes as a one-shot (window_actions.py has the
members), the server changes the backpack's ledger, and the changed ledger goes out with the player's next update, like an
opened window. Entities are not made or taken away: a split stack has the same item entity in both slots, a slot is only a
row of the ledger (READ: the game's own split, 1487ddc40, copies the row; that the entity stays the same is INFERRED).

The rules are the game's, READ in its MoveSlot (1487d7790) and in the container script (DR_Component_ItemContainer).
Notes: emulator_out/swarm2/moving-items/NOTES.md.

  ALTA_ITEM_MOVES=0       answers none of it (default: on)
  ALTA_ITEM_DROP=1        an item dropped outside the windows leaves the backpack and is put at the player's feet. Off by
                          default: the thing on the ground cannot be picked up again and may not be seen yet
  ALTA_EAT_HEALS=0        without survival.py (ALTA_SURVIVAL) an eaten thing still heals by its own HealAmount (READ, the
                          game heals at once whatever the hunger is); 0 makes eating do nothing at all, as it was
  ALTA_HEAL_ITEMS=0       a right click on a bandage, a poultice, a salve, a tonic or horse food is refused, as it was
                          (healing.py; on by default)
  ALTA_ITEM_TEST="8:move 1 7,11:split 7 9 2,14:use 9,17:lock 1,20:sort"
                          the same without a hand on the mouse, at so many seconds after the join
Other topics take over at two points: `on_equip(key, entity, slot)` for a right click on something to wear or to hold,
`containers` {entity: something with .slots, .locked and .kind["slot_count"]} for a second container (a chest)."""
from __future__ import annotations

import logging
import math
import os

from . import events, inventory, window_actions
from .producer import ds_asset_id
from .. import switches

log = logging.getLogger("ds.items")

BACKPACK_WINDOW, SORT_BUTTON = 3, "SortItems"            # state of the inventory panel (703), its event (SEEN, 155220)
EAT_HEALS = 10.0                                         # only for a thing data/food.json does not know: INFERRED, ours
EAT_TIME = 1.5                                           # seconds. READ: ITF_IConsumable.UseTime 1.5 on the bases every food
                                                         # is built on (all_DCR lines 15450, 38529, 38797, 15915, 15981)
ROW_BITS = 450                                           # one more row of the ledger in a message (MEASURED: 385, locked 420)
MORE_STACKS = {"stone": 1000}                            # ITF_IItem.MaxStackCount, READ in the recipe
_IDS = {word: f"{ds_asset_id(path):016x}" for word, path in {
    "equip": "/Game/Alta/Gameplay/Core/Items/Behaviors/ITF_IEquipable.ITF_IEquipable",
    "ammo": "/Game/Alta/Gameplay/Weapons/ITF_IAmmo.ITF_IAmmo",
    "place": "/Game/Alta/Gameplay/Core/Components/Placement/ITF_IPlaceable.ITF_IPlaceable",
    "eat": "/Game/Alta/Gameplay/Core/Components/Consumable/ITF_IConsumable.ITF_IConsumable"}.items()}


class Refused(ValueError):
    """The game asked for something that is not possible; nothing was changed."""


def _on(name: str, default: str) -> bool:
    return switches.on(name, default, other=True)


def most(key: str) -> float:
    """How many of an item fit in one slot. 1 when it is not known: then nothing is ever stacked too high."""
    stack = inventory.ITEMS[key].get("max_stack") or MORE_STACKS.get(key)
    if not stack:
        try:
            from . import item_catalog                   # the list of every item, when it is there
            stack = item_catalog.rows().get(key, {}).get("stack")
        except (ImportError, OSError, ValueError):
            pass
    return stack or 1


def right_click(key: str) -> str | None:
    """What a right click does with an item in the own backpack: "equip", "place", "eat" or None. The first that fits, in
    the order of the game's commands (READ: DR_Component_PlayerCommands, equip 40, place 50, use 60)."""
    from . import spawns
    guid = inventory.ITEMS[key]["guid_bytes"]
    spawns.interface_count(guid)                         # reads the file the first time
    has = spawns._interfaces.get(guid.hex(), ())
    if _IDS["equip"] in has and _IDS["ammo"] not in has:
        return "equip"
    return next((word for word in ("place", "eat") if _IDS[word] in has), None)


def split_count(count: float, mode) -> float:
    """How many go along when the player holds Shift (1), Shift+Alt (2), Shift+Ctrl (3) or all three (4) while dragging
    (READ: FN_Item_GetStackCountForSplitMode). 0 is the whole stack."""
    if mode not in (0, 1, 2, 3, 4):
        raise Refused(f"there is no way of splitting with number {mode}")
    asked = (count, math.floor(count / 2 + 0.5), 1, count - 10, count - 1)[int(mode)]
    return max(1.0, min(count, float(asked)))


def slot_number(bag, value, what: str = "slot") -> int:
    """A slot number as the game sends it (a script number, a float), checked."""
    if not isinstance(value, (int, float)) or not math.isfinite(value) or value != int(value) \
            or not 0 <= value < bag.kind["slot_count"]:
        raise Refused(f"{what} {value} is none of the {bag.kind['slot_count']} slots")
    return int(value)


def stack_in(bag, slot: int) -> tuple:
    if slot not in bag.slots:
        raise Refused(f"slot {slot} is empty")
    return bag.slots[slot]


def _put(bag, slot: int, stack: tuple | None, locked: bool = False) -> None:
    """One row of a ledger. The player's own lock belongs to the stack, so it moves along."""
    if stack is None:
        bag.slots.pop(slot, None)
    else:
        bag.slots[slot] = stack
    (bag.locked.add if locked and stack else bag.locked.discard)(slot)


def move(source, slot: int, dest, dest_slot: int | None = None, count: float | None = None, swap: bool = False) -> str:
    """The game's MoveSlot (READ, 1487d7790): from one slot to another, or to where there is room when `dest_slot` is None.
    `count` None is the whole stack. -> what was done, in words. Raises Refused and changes nothing."""
    entity, key, there = stack_in(source, slot)
    count, whole = (there, True) if count is None else (count, count >= there)
    if not count > 0:
        raise Refused("nothing of it is to be moved")
    count, locked = min(count, there), slot in source.locked
    name = f"{count:g} {key} from slot {slot}"

    def take(n: float) -> None:
        left = there - n
        _put(source, slot, (entity, key, left) if left > 0 else None, locked)

    if dest_slot is None:
        steps, left = [], count
        if dest is not source:                           # another container: first onto what is there of the same kind
            for n, (_, other, has) in sorted(dest.slots.items()):
                if left and other == key and has < most(key):
                    steps.append((n, min(left, most(key) - has)))
                    left -= steps[-1][1]
        if left:
            free = next((n for n in range(dest.kind["slot_count"]) if n not in dest.slots), None)
            if free is None:
                raise Refused("there is no more space")
            steps.append((free, left))
        for n, part in steps:
            had = dest.slots.get(n)
            _put(dest, n, (*had[:2], had[2] + part) if had else (entity, key, part), n in dest.locked if had else locked)
        take(count)
        return name + " to slot " + ", ".join(str(n) for n, _ in steps)
    if dest is source and dest_slot == slot:
        raise Refused(f"slot {slot} is where it is already")
    other = dest.slots.get(dest_slot)
    if other is None:
        take(count)
        _put(dest, dest_slot, (entity, key, count), locked)
        return f"{name} to slot {dest_slot}"
    if other[1] == key and most(key) != 1:
        count = min(count, most(key) - other[2])
        if count < 1:
            raise Refused(f"the stack in slot {dest_slot} is full")
        take(count)
        _put(dest, dest_slot, (*other[:2], other[2] + count), dest_slot in dest.locked)
        return f"{count:g} {key} from slot {slot} onto the stack in slot {dest_slot}"
    if not (swap and whole):
        raise Refused(f"slot {dest_slot} has something else in it")
    other_locked = dest_slot in dest.locked
    _put(dest, dest_slot, (entity, key, there), locked)
    _put(source, slot, other, other_locked)
    return f"{key} in slot {slot} and {other[1]} in slot {dest_slot} changed places"


def sort(bag) -> str:
    """The sort button: stacks of one kind are put together, then everything from slot 0 on by name, the largest stack first.
    The order is OURS: how the game orders them is in its own code and was not read. Locked stacks stay as they are and
    where they are."""
    before, sums = (dict(bag.slots), set(bag.locked)), {}
    for slot in sorted(set(bag.slots) - bag.locked):
        entity, key, count = bag.slots.pop(slot)
        sums.setdefault(key, []).append((entity, count))
    free = iter([n for n in range(bag.kind["slot_count"]) if n not in bag.slots])
    for key in sorted(sums):
        stacks, high = sums[key], most(key)
        if high > 1 and all(count <= high for _, count in stacks):
            total = sum(count for _, count in stacks)
            parts = [min(high, total - n * high) for n in range(math.ceil(total / high))]
            stacks = [(entity, float(part)) for (entity, _), part in zip(stacks, parts)]
        for entity, count in sorted(stacks, key=lambda s: -s[1]):
            bag.slots[next(free)] = (entity, key, count)
    if (bag.slots, bag.locked) == before:
        raise Refused("it is in order already")
    return "sorted"


class ItemMoves:
    """One for each join. `changed` is called when the ledger has to go to the game again, `body` is the player's number."""

    def __init__(self, world, changed, body: int, on_equip=None) -> None:
        self.world, self.changed, self.body, self.on_equip = world, changed, body, on_equip
        self.on = _on("ALTA_ITEM_MOVES", "1")
        self.drop_on = _on("ALTA_ITEM_DROP", "0")
        self.containers: dict = {}                       # other containers, by entity
        self.dragged: dict[int, int] = {}                # slot -> who drags it, as the game tells it
        self._eating = False
        self.giver = None                                # give.Giver of this join (ds/server.py): the room of what is dropped
        self.on_eaten = None                             # on_eaten(key, count): what a meal does; None: see _ate
        self.healing = None                              # healing.Healing, made at the first use
        self._at_hand: set = set()                       # heal things whose first right click was told as "equip"
        self.stable = None                               # horses.Stable, for horse food (gameplay.py sets it: a hook)
        self.say = None                                  # say(line): a chat line; None: the chat of the panels, if any
        self.on_place = None                             # on_place(key, entity, slot): puts it up (placing.py); -> done or not
        for order in (o.strip() for o in switches.text("ALTA_ITEM_TEST").split(",") if o.strip()):
            self._plan(order)

    # -- what comes from the game --
    def feed(self, shot: dict) -> bool:
        """One one-shot. -> True: the ledger changed. Whatever is wrong with it never reaches the caller."""
        if not self.on or self.world.bag is None:
            return False
        done = False
        for click in shot.get("UserWidgetInputs") or ():
            at = click["NodeId"]["Data"]
            if (at["EntityId"], at["NodeIndex"], click["PulseName"]) == (self.body, BACKPACK_WINDOW, SORT_BUTTON):
                done |= self._try("sort", lambda: sort(self.world.bag))
        for act in shot.get("ClientOnlyExitInputs") or ():
            where, what = window_actions.exit_of(act.get("Data")), window_actions.content(act.get("Data"))
            if where is None or what is None or not what[0].startswith("ItemContainer_Request"):
                continue
            kind, values = what[0][len("ItemContainer_Request"):], what[1]
            done |= self._try(kind, lambda: self._answer(kind, values, act["SourceNodeId"]["Data"]["EntityId"], where[2]))
        return done

    def _try(self, what: str, do) -> bool:
        """-> True when `do` changed the ledger: it says in words what it did, or None when it did not."""
        try:
            said = do()
        except Refused as ex:
            log.info("[ITEM] %s: not done, %s", what, ex)
            from . import red_message                    # ALTA_RED_MESSAGES: the player reads why
            red_message.refused(ex)
            return False
        except Exception as ex:  # noqa: BLE001 - a message of the game must not end the server's reading
            log.error("[ITEM] %s could not be done: %s: %s", what, type(ex).__name__, ex)
            return False
        if said is None:
            return False
        log.info("[ITEM] %s: %s", what, said)
        self.changed()
        return True

    def _container(self, entity: int):
        bag = self.world.bag
        if entity == bag.backpack_id:
            return bag
        if entity in self.containers:
            return self.containers[entity]
        raise Refused(f"entity {entity} is no container of this player")

    def _answer(self, kind: str, v: dict, source: int, link: int) -> str | None:
        who = v.get("Player") if kind == "Drag" else v.get("Instigator")
        if who != self.body:
            raise Refused(f"entity {who} is not the player")
        if kind == "Drag":
            from . import paper_doll                     # a drag out of the character window: nothing to note, and no fault
            if paper_doll.is_place(source):
                return None
            return self._drag(self._container(source), v, link)
        from . import paper_doll                         # ALTA_PAPER_DOLL: onto and off the places in the character window
        said = paper_doll.answer(self, kind, v, source)
        if said is not None:
            return said
        if kind == "PrimaryAction":
            bag = self._container(source)
            from . import shop_window                    # ALTA_SHOP_WINDOW=sell: at an open shop a right click sells
            sold = shop_window.primary(bag, slot_number(bag, v["Slot"]))
            if sold is not None:
                return sold or None
            return self.use(bag, slot_number(bag, v["Slot"]))
        if kind == "SoftLock":
            bag = self._container(source)
            return self.lock(bag, slot_number(bag, v["Slot"]), v["Locked"])
        if kind == "Move":
            bag, dest = self._container(v["SourceContainer"]), self._container(v["DestinationContainer"])
            if v["SourceSlot"] is None:
                raise Refused("it does not say which slot")
            slot = slot_number(bag, v["SourceSlot"])
            to = None if v["DestinationSlot"] is None else slot_number(dest, v["DestinationSlot"], "destination slot")
            return self.move(bag, slot, dest, to, v["SplitMode"])
        if kind == "Drop":
            bag = self._container(v["Container"])
            return self.drop(bag, slot_number(bag, v["Slot"]), v["SplitMode"])
        raise Refused(f"the server has no answer to {kind} yet")

    # -- what can be done --
    def move(self, bag, slot: int, dest, to: int | None, mode=0, count: float | None = None) -> str:
        if mode:
            count = split_count(stack_in(bag, slot)[2], mode)
        rows = lambda: len(bag.slots) + (len(dest.slots) if dest is not bag else 0)
        had = rows()
        before = [(b, dict(b.slots), set(b.locked)) for b in (bag, dest)]
        said = move(bag, slot, dest, to, count, swap=to is not None)
        more, room = (rows() - had) * ROW_BITS, self.world.room_bits
        if room is not None:
            if more > 0 and self.world.used_bits() + more > room:
                for b, slots, locked in before:
                    b.slots, b.locked = slots, locked
                raise Refused("the messages to the game have no room for another stack")
            self.world.room_bits = room - more
            if getattr(self.world, "carried_bits", None) is not None:
                self.world.carried_bits += more          # give.py counts it anew in its next look
        return said

    def lock(self, bag, slot: int, locked: bool) -> str:
        key = stack_in(bag, slot)[1]
        (bag.locked.add if locked else bag.locked.discard)(slot)
        return f"{key} in slot {slot} is {'locked' if locked else 'unlocked'}"

    def use(self, bag, slot: int) -> str | None:
        """A right click on an item."""
        entity, key, _ = stack_in(bag, slot)
        what = right_click(key)
        if what is None:
            from . import learning                       # ALTA_LEARN: a schematic is read (the game's "use", priority 60)
            if learning.teaches(key):
                return learning.use(bag, slot)           # says its own line; None: nothing changed (known already)
        from . import quick_slots                        # ALTA_QUICK_SLOTS: into the slot Q, E or T, as in the game
        said = quick_slots.equip(bag, slot)
        if said is not None:
            return said
        from . import healing
        if healing.kind(key):                            # bandage, poultice, salve, tonic, horse food: used, with its time
            if healing.kind(key) == "bandage" and key not in self._at_hand:
                # OURS: the game's right click puts a bandage into the heal slot (told as "equip": the tutorial's
                # "Equip a Bandage" waits for it). There is no heal slot here: it is at hand in the backpack.
                self._at_hand.add(key)
                events.tell("equip", item=key, slot="heal")
            if self._eating:
                raise Refused("the player is still eating")
            try:
                self.healer().use(bag, slot, entity, key)
            except healing.No as ex:
                raise Refused(str(ex)) from None
            return None                                  # the stack goes down when the use time is over
        if what == "equip":
            if self.on_equip is None:
                raise Refused(f"{key} is to be equipped, and nothing on the server does that yet (on_equip)")
            return "equipped" if self.on_equip(key, entity, slot) else None
        if what == "place" and self.on_place is not None:
            return "put up" if self.on_place(key, entity, slot) else None
        if what != "eat":
            if what is None:
                from . import use_items                  # a thing the game uses and this server only with its word of ALTA_USE_ITEMS:
                why = use_items.not_yet(key)             # the player reads that, the click is no longer silent (the Large Backpack)
                if why:
                    raise Refused(why)
            raise Refused(f"{key} has nothing to do on a right click" if what is None
                          else f"putting up {key} is switched off (ALTA_TRADE=1)")
        if self._eating or (self.healing is not None and self.healing.busy):
            raise Refused("the player is still eating")
        health = getattr(self.world, "health", None)
        if health is not None and (health.current <= 0 or getattr(health, "down", False)):
            raise Refused("the player is down")          # INFERRED: the hands do nothing then
        self._eating = True
        self.world.at(self.world.clock + EAT_TIME, lambda: self._eaten(bag, slot, entity, key))
        log.info("[ITEM] eating one %s from slot %d", key, slot)
        from . import sound                              # ALTA_SOUNDS
        sound.eating(self.world, EAT_TIME)
        from . import quick_slots, use_bar               # ALTA_USE_BAR: the game's bar fills meanwhile
        use_bar.begin(self.changed, self.world, "eat", f"Eating {quick_slots.name_of(key)}", EAT_TIME)
        return None

    def _eaten(self, bag, slot: int, entity: int, key: str) -> None:
        self._eating = False
        here = [n for n, stack in sorted(bag.slots.items()) if stack[:2] == (entity, key)]
        if bag is not self.world.bag or not here:        # dropped, or another game, while eating
            return
        at = slot if slot in here else here[0]
        left = bag.slots[at][2] - 1
        _put(bag, at, (entity, key, left) if left > 0 else None, at in bag.locked)
        log.info("[ITEM] one %s is eaten, %g left in slot %d", key, max(0, left), at)
        events.tell("eat", item=key, count=1)
        self._ate(key)
        self.changed()

    def _ate(self, key: str) -> None:
        """What one eaten thing does: `on_eaten` when somebody set it (survival.py: hunger, the heal, the meal buff).
        Else it heals by the food's own HealAmount (READ: DR_Consumable_Food_New Proxy1 [6] heals at once, before
        and apart from the hunger; data/food.json has the number), unless ALTA_EAT_HEALS=0. A thing food.json does
        not know heals by EAT_HEALS (ours)."""
        if self.on_eaten is not None:
            self.on_eaten(key, 1)
            return
        if not _on("ALTA_EAT_HEALS", "1"):
            log.info("[ITEM] %s has no effect on the player (ALTA_EAT_HEALS=0)", key)
            return
        amount = None
        try:
            from . import survival
            row = survival.food(key)
            amount = row.heals if row is not None else None
        except Exception:  # noqa: BLE001 - the food list cannot be read
            amount = None
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount < 0:
            amount = EAT_HEALS
        heal = getattr(self.world, "heal", None)
        if heal is not None and amount > 0:
            log.info("[ITEM] %s heals %g: health is %g (no hunger is counted: ALTA_SURVIVAL=1 does)", key, amount,
                     heal(float(amount)))

    # -- healing things and horse food (healing.py) --
    def _line(self, line: str) -> None:
        if self.say is not None:
            self.say(line)
            return
        lines = getattr(getattr(getattr(self.changed, "__self__", None), "chat", None), "lines", None)
        if lines is not None and line:                   # `changed` is the panels' own: their chat
            lines.append(line)

    def healer(self):
        if self.healing is None:
            from . import healing
            self.healing = healing.Healing(self.world, self.changed, self._line, lambda: self.stable,
                                           lambda: self._eating)
        return self.healing

    def feed_input(self, buttons) -> None:
        """The held buttons of one input command, () while a window is open: the heal key (Q) and the keys that
        break a bandage off. Never raises."""
        if not self.on or self.world.bag is None:
            return
        try:
            self.healer().feed_input(buttons)
        except Exception as ex:  # noqa: BLE001 - a key must not end the server's reading
            log.error("[ITEM] a key could not be reckoned: %s: %s", type(ex).__name__, ex)

    def drop(self, bag, slot: int, mode=0) -> str:
        entity, key, there = stack_in(bag, slot)
        if not self.drop_on:
            raise Refused(f"{key} stays in the backpack (ALTA_ITEM_DROP=1 drops it)")
        from . import spawns
        count = split_count(there, mode)
        place = self.world.player.position               # raises when there is no player; the item stays then
        put_down = getattr(self, "put_down", None)       # loot.Loot.drop, with ALTA_LOOT

        def lay() -> None:
            if put_down:
                from . import dropped, gear              # what the thing is goes into the sack with it (then a sack of its own)
                rec = gear.record(entity, key) if count >= there else {}
                number = put_down({key: count}, tuple(place)) if rec else dropped.put(put_down, {key: count}, tuple(place))      # ALTA_DROP_JOIN
                gear.in_sack(getattr(put_down, "__self__", None), number, key, rec)
            else:
                self.world.add_thing(spawns.Spawn(key, tuple(place)), amount=count)
        self._lay(lay, entity if count >= there else None)
        _put(bag, slot, (entity, key, there - count) if there > count else None, slot in bag.locked)
        from . import lawless_marks                      # ALTA_LAWLESS_ITEMS: what was lawless is it again when it is picked up
        lawless_marks.put_down()
        return f"{count:g} {key} from slot {slot} dropped"

    def _lay(self, lay, entity: int | None) -> None:
        """A thing on the ground; where the messages have no room for one more, with the room of the `entity` that leaves the backpack for it.
        Refused, and nothing has changed, when that is not enough either: the thing stays in the backpack (READ: the game's Drop leaves it
        there when it finds no container for it). FOUND 26 December: it was a fault in the log and no word for the player."""
        try:
            return lay()
        except ValueError as ex:
            if "no room" not in str(ex):
                raise
            why = ex
        giver = self.giver
        undo = giver.let_go(entity) if giver is not None and entity is not None else None
        if undo is not None:
            try:
                return lay()
            except ValueError as ex:
                undo()
                why = ex
            except Exception:
                undo()
                raise
        log.info("[ITEM] not laid down: %s", why)
        raise Refused("too much is around you to lay it down, it stays with you")

    def _drag(self, bag, v: dict, link: int) -> None:
        """Begin (exit 1), "still dragging" (2) and end (3). Only noted: the game needs no answer to go on with the drag.
        The tile goes dark with ALTA_DRAG_DARK (drag_dark.py)."""
        slot = slot_number(bag, v["Slot"])
        if link == 1:
            self.dragged[slot] = self.body
        elif link == 3:
            self.dragged.pop(slot, None)
        if link != 2:
            log.info("[ITEM] drag of slot %d %s", slot, "begins" if link == 1 else "ends")
        from . import drag_dark                          # ALTA_DRAG_DARK: nothing when off
        drag_dark.noted(self, bag, slot, link)

    # -- the same without the mouse --
    def _plan(self, order: str) -> None:
        when, _, what = order.partition(":")
        words = what.split()
        try:
            at, name, numbers = float(when), words[0].lower(), [float(w) for w in words[1:]]
            low, high = {"move": (2, 2), "split": (2, 3), "use": (1, 1), "lock": (1, 1), "unlock": (1, 1), "drop": (1, 1),
                         "sort": (0, 0)}[name]
            if not (math.isfinite(at) and at >= 0 and low <= len(numbers) <= high):
                raise ValueError(order)
        except (ValueError, IndexError, KeyError):
            log.warning("[ITEM] ALTA_ITEM_TEST: %r is left out; say it like 8:move 1 7", order)
            return
        self.world.at(at, lambda: self._try(f"test {what}", lambda: self._order(name, numbers)))

    def _order(self, name: str, numbers: list) -> str | None:
        bag = self.world.bag
        if bag is None:
            raise Refused("there is no backpack")
        if name == "sort":
            return sort(bag)
        slot = slot_number(bag, numbers[0])
        if name in ("move", "split"):
            to = slot_number(bag, numbers[1], "destination slot")
            if name == "move":
                return self.move(bag, slot, bag, to)
            count = numbers[2] if len(numbers) > 2 else split_count(stack_in(bag, slot)[2], 1)
            return self.move(bag, slot, bag, to, count=count)
        if name in ("lock", "unlock"):
            return self.lock(bag, slot, name == "lock")
        return self.use(bag, slot) if name == "use" else self.drop(bag, slot)
