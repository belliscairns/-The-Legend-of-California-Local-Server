"""The slot a thing is dragged out of goes dark while the mouse holds it (swarm 13 round 2, 25 December 2026). OFF BY DEFAULT.

  ALTA_DRAG_DARK=1         by the number DEBUG_SimulateSlotBeingDragged. The form was SEEN: sent as 0 it made the first slot dark
                           (run 040307), sent as -1 it does not. New is only that it names the slot that is dragged.
  ALTA_DRAG_DARK=map       by the game's own list SlotsBeingDragged, {slot: who drags it}. NEVER SENT: a map of another kind of
                           value than the ledger's. Only for a run of its own; there is nothing more to see.

READ (emulator_out/swarm4/game-side/reader/out/DR_Component_ItemContainer.txt, script 24 of the backpack): the tile's
IsBeingDragged = SlotsBeingDragged.ContainsKey(Slot) || DEBUG_SimulateSlotBeingDragged == Slot. [39][40] a drag that begins
puts (slot, player) into the map unless it is there or the slot is locked hard, [43][44] its end takes it out, [26] and so do
5 s without a word that it goes on ([41][42]). A slot in that state takes no other drag and no right click: so it is there.
MEASURED: members 10 (kind 80, the ledger's) and 21 (a number) of the 29. READ (148eb4b70): an entity in a map's box is type 24.
INFERRED: that the drag goes on when its own tile goes dark; it is what the game's own server does.
Only the backpack; the tiles of a box (loot_panel.py) stay bright. Nothing is saved.
Hooks: item_moves.ItemMoves._drag (noted), inventory.Bag._container_values (values)."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.drag_dark")

SWITCH = "ALTA_DRAG_DARK"
SLOTS, DEBUG_SLOT = 10, 21                               # members of the Simulated form
TIMEOUT = 5.0                                            # READ [26]


def way() -> str:
    text = switches.text(SWITCH).strip().lower()
    return "map" if text == "map" else "1" if switches.is_on(text) else ""


class _EntityBox:
    """An entity in a map's value box (inventory.AnyValue holds a struct there, purse._Box money)."""
    ENTITY = 24

    def __init__(self, entity: int) -> None:
        self.entity = entity

    def write_delta(self, p) -> int:
        from .inventory import TAG_VRNT, Asker, EntityRef, _write_count_delta
        q = Asker(p)
        q.yes(TAG_VRNT)
        _write_count_delta(p, self.ENTITY)
        q.value(EntityRef(self.entity))
        return q.noes


def _slot_map(slots: dict):
    from .inventory import Asker, SlotMap

    class Who(SlotMap):
        """inventory.SlotMap with an entity in each box."""

        def write_delta(self, p) -> int:
            q = Asker(p)
            for slot in sorted(self.slots):
                q.yes()
                q.value(float(slot))
                q.value(_EntityBox(self.slots[slot]))
            q.no()
            q.no()
            return q.noes
    return Who(slots)


def noted(moves, bag, slot: int, link: int) -> None:
    """HOOK item_moves.ItemMoves._drag, after it was noted there: 1 begins, 2 goes on, 3 ends. Never raises."""
    if not way() or bag is not moves.world.bag:
        return
    try:
        world, have = moves.world, bag.__dict__.setdefault("dark", {})
        if link == 3:
            _bright(moves, bag, slot)
            return
        if link == 1 and slot not in bag.slots:
            return
        new = slot not in have
        if link == 2 and new:
            return                                       # it timed out, or never began
        have[slot] = moves.body, world.clock
        if new:
            moves.changed()
            _watch(moves, bag, slot)
    except Exception:  # noqa: BLE001 - the drag itself goes on
        log.exception("[DRAG] the slot could not be made dark")


def _bright(moves, bag, slot: int) -> None:
    if bag.__dict__.get("dark", {}).pop(slot, None) is not None:
        moves.changed()


def _watch(moves, bag, slot: int) -> None:
    at = bag.dark[slot][1]

    def look() -> None:
        row = bag.dark.get(slot)
        if row is None or moves.world.bag is not bag:
            return
        if moves.world.clock - row[1] >= TIMEOUT - 1e-6:
            log.info("[DRAG] nothing more is heard of slot %d: it is let go", slot)
            _bright(moves, bag, slot)
        else:
            _watch(moves, bag, slot)
    moves.world.at(at + TIMEOUT, look)


def values(bag) -> dict:
    """HOOK inventory.Bag._container_values: {member: value} over its own ones, {} while nothing is dragged."""
    dark = bag.__dict__.get("dark")
    how = way() if dark else ""
    if not how:
        return {}
    if how == "map":
        return {SLOTS: _slot_map({slot: who for slot, (who, _at) in dark.items()})}
    return {DEBUG_SLOT: float(max(dark, key=lambda slot: dark[slot][1]))}
