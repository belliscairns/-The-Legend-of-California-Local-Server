"""The player's own lock on a stack of the backpack (the game's "soft lock"): its two sounds, and what a move of many things leaves.

  ALTA_ITEM_LOCK_SOUND=1  the game's two sounds for it, on the player (needs ALTA_SOUNDS=1). OFF BY DEFAULT; without it nothing is
                          hung on anything and every byte is as before.

The lock itself needs no switch (item_moves.py, inventory.py, persistence.py): the game's request to lock (exit 4 of the
container's script, RequestSoftLock) is answered, the ledger says SoftLocked for the slot, the lock goes along when the stack
is moved, the sort button leaves it, and the save keeps it. Selling all, salvaging and "put it in the box" leave a locked
stack too (shops.py, salvage.py, storage.py, shop_pages.py), and so do the moves that ask `free()` (loot_drag.py, box_panel.py,
carry_moves.py). Until 26 December this file also had a lock by the right click, a lock that forbade dropping and the words "Item
locked" on the HUD: made up, deleted at the owner's word.

WHAT THE GAME DOES (READ, emulator_out/swarm4/game-side/reader/out/):
- DR_Component_PlayerCommands: the command SoftLock (names Command.Lock and Command.Unlock) has CanBePrimary = false, so a
  RIGHT CLICK NEVER LOCKS in the game. Its key is IA_UI_ToggleSoftLock, and ds/world/input_actions.json says that is the
  MIDDLE MOUSE BUTTON (the wheel, pressed) over the item. It is offered only where the container has SupportsSoftLocking
  (the backpack and the storage of the saddle bags) and not on a worn place.
- It plays Play_UI_Generic_Lock or Play_UI_Generic_Unlock on the player and sets STU_ItemStack.SoftLocked (member 4);
  the tile draws the lock (IsSoftLocked, icon MI_Item_SoftLock_Icon).
- Who asks for the lock: only the moves of MANY things (ITF_IItemContainer_Procedure_MoveAll and
  ITF_IItemReceiver_Procedure_ReceiveContainer with IncludeSoftLocked false): Store All, the saddle bags' Deposit, the
  salvager, the shipping bin, the trading post. One thing moved on purpose (a drag, Take, Deposit, Trade of one slot) goes
  with IncludeSoftLocked true. Selling one thing and dropping have no check for it at all: only a hard lock stops a drop.
- The order of the sort button is in the game's own code and was not read (item_moves.sort says so).

The numbers of the two sounds: 21300 and 21301 (ANNOUNCING_NUMBERS.md), used only when the game's dictionary has none for them.

BITS (MEASURED, emulator_out/swarm12/w6/repair/bits.py and rest.py): a locked slot is 35 bits more in the backpack's data. The sounds
have no thing of their own: they use the helpers of sound.py, and the world's FIRST sound of any kind makes those 7 (5,110 bits of the
room, for good; where the messages have no room for them the server plays no sound at all). A name without a number in the game's
dictionary is announced while a helper names it: 200 and 216 bits in every message (counted: 40 and 8 for each letter)."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.item_lock")

SOUND = "ALTA_ITEM_LOCK_SOUND"
LOCK, UNLOCK = "Play_UI_Generic_Lock", "Play_UI_Generic_Unlock"     # READ: DR_Component_PlayerCommands, command SoftLock
FIRST_NUMBER = 21300                                     # ANNOUNCING_NUMBERS.md: 21300 the lock, 21301 the unlock


def free(bag) -> dict:
    """{slot: (entity, item, count)} of what a move of MANY things may take: not what is locked, not what is in the hand.
    READ: the game's MoveAll leaves the soft-locked stacks. No switch: the other bulk moves of the server do the same."""
    held = set(bag.in_hands()) if callable(getattr(bag, "in_hands", None)) else set()
    locked = set(getattr(bag, "locked", ()) or ())
    return {slot: stack for slot, stack in sorted(bag.slots.items()) if slot not in locked and stack[0] not in held}


class Lock:
    """One for each join: what is hung on this join's item_moves.ItemMoves."""

    def __init__(self, world) -> None:
        self.world = world

    def told(self, bag, slot: int, locked: bool) -> None:
        """After ItemMoves.lock: it is done. Never raises: the lock itself must stand."""
        try:
            if slot not in bag.slots or bag is not getattr(self.world, "bag", None):
                return
            from . import sound
            sound.play(self.world, LOCK if locked else UNLOCK)
        except Exception as ex:  # noqa: BLE001 - a sound
            log.warning("[ITEM LOCK] not told: %s: %s", type(ex).__name__, ex)


def joined(server) -> Lock | None:
    """For ds/server.py, by name, at every join. Without the switch nothing is made and nothing is hung on. What is made
    belongs to this join's ItemMoves (`items.item_lock`): nothing of it is kept in this module."""
    items = getattr(server, "item_moves", None)
    if items is None or not switches.on(SOUND):
        return None
    from . import hooks, sound
    made = items.item_lock = Lock(server.world)
    sound.MORE.update({LOCK: FIRST_NUMBER, UNLOCK: FIRST_NUMBER + 1})
    # 10: the only hook on the lock. After it: a lock that was refused (an empty slot) makes no sound.
    hooks.on(items, "lock").add(made.told, order=10, name="item lock: told", kind="after", replace=True)
    log.info("[ITEM LOCK] sounds: on")
    return made
