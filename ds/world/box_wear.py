"""A thing in a box of the player's own stays as worn as it was (25 December 2026, swarm 14). Rules only: nothing new is sent.

  ALTA_BOX_WEAR=1   a tool, a weapon or a piece of clothing that goes into a storage box or into the horse's bags keeps its quality, its durability,
                    what is left of its repair store, and the mods in it, and has them again when it comes out. Without it such a thing
                    comes back new and without its mods, as before. Needs ALTA_STORAGE (or ALTA_HORSES) and ALTA_DURABILITY.

READ: in the game a thing in a box is the same entity as before, so DurabilityCurrent, LifetimeDurabilityCurrent (its saved variables) and
its mods simply stay. Here a box keeps kinds and counts, so the condition is written beside the slot: {"now", "life", "mods"}
(storage.Box.extras; the third entry of a row of horses.Animal.bags). It is in the save as a third entry of the slot, for the bags as "bag_wear"
beside the rows; a server from before this file reads such a save too and only loses the wear.
Without the switch no condition is written down any more; one that is in a save already is still given back, so switching it off loses nothing.
OURS: only things that lie alone in a slot have a condition. The length of a caught fish and the rounds in a gun are not kept."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.box_wear")

SWITCH = "ALTA_BOX_WEAR"


def on() -> bool:
    """Also with the windows of box_panel.py: they move things from slot to slot, so a condition must lie at its slot."""
    return switches.on(SWITCH) or switches.on("ALTA_BOX_PANEL") or switches.on("ALTA_BAGS_PANEL")


def adopt(box) -> None:
    """gear.py's list for the whole box (written without this) becomes conditions of the slots. HOOK storage.Box.load."""
    if not on():
        return
    for row in list(box.gear):
        slot = next((n for n in sorted(box.slots) if box.slots[n][0] == row[0] and box.slots[n][1] == 1 and n not in box.extras), None)
        if slot is None:
            continue
        rec = dict(row[1])
        worn = rec.pop("w", None)
        out = {"now": float(worn[0]), "life": float(worn[1])} if isinstance(worn, (list, tuple)) and len(worn) == 2 else {}
        box.extras[slot] = {**out, **({"gear": rec} if rec else {})}
        box.gear.remove(row)


def worn_of(world, entity: int, key: str) -> dict:
    """The condition of the thing `entity`; {} for one that has none or is as new, and without the switch."""
    from .loot import wear_keeper
    from .storage import _stack
    if not on() or _stack(key) != 1:
        return {}
    out, wear = {}, wear_keeper(world)
    row = wear.state.get(entity) if wear is not None else None
    if row is not None and row["key"] == key:
        out = {"now": float(row["now"]), "life": float(row["life"])}
    from . import weapon_mods
    mods = weapon_mods._active.on.get(entity) if weapon_mods._active is not None else None
    if mods:
        out["mods"] = list(mods)
    from . import gear
    if rec := gear.record(entity, key):                  # its quality and what it was made of (gear.py); its wear stands above
        if rec := {name: value for name, value in rec.items() if name != "w" or "now" not in out}:
            out["gear"] = rec
    return out


def clean(extras) -> dict:
    """A condition out of a save: what cannot be one is left out."""
    out = {}
    for name in ("now", "life"):
        value = extras.get(name) if isinstance(extras, dict) else None
        if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 1e9:
            out[name] = float(value)
    mods = extras.get("mods") if isinstance(extras, dict) else None
    if isinstance(mods, list) and mods and all(isinstance(mod, str) for mod in mods):
        out["mods"] = list(mods)
    rec = extras.get("gear") if isinstance(extras, dict) else None
    if isinstance(rec, dict) and rec:
        out["gear"] = dict(rec)
    return out


def parts(world, bag, take: dict) -> list:
    """HOOK storage.put, before trade.take_out(bag, take): [(how many, condition or None)], the plain ones together."""
    plain, out = 0.0, []
    for slot, n in take.items():
        entity, key, _ = bag.slots[slot]
        extras = worn_of(world, entity, key)
        if extras:
            out.append((n, extras))
        else:
            plain += n
    return ([(plain, None)] if plain else []) + out


def give(world, giver, key: str, count: float, extras: dict | None) -> None:
    """giver.give(), and what came is in this condition and in no other. Raises, and nothing has changed, when there is no room."""
    before, extras = {row[0] for row in giver.waiting}, extras or {}
    giver.give(key, float(count))
    from . import gear, weapon_mods
    from .loot import wear_keeper
    wear = wear_keeper(world)
    new = [row[0] for row in giver.waiting if row[0] not in before]
    for entity in new:
        _as_new(world, entity, key, extras.get("mods") or [])
    if not extras:
        return
    for entity in new:
        gear.put_back(entity, key, extras.get("gear") or {})
        if wear is not None and "now" in extras and wear.most(key) > 0:
            wear.track(entity, key)
            wear._put(entity, key, extras["now"], extras.get("life", wear.state[entity]["life"]))
        if extras.get("mods") and weapon_mods._active is not None:
            weapon_mods._active.on[entity] = list(extras["mods"])
            weapon_mods._active.show_again(entity)       # the things of its mods again, for the tooltip; never raises
    log.info("[BOX] %s is back as it was: %s", key, extras)


def _as_new(world, entity: int, key: str, mods: list) -> None:
    """What hangs on this entity goes: the box says what the thing is. Out of an open box it comes as the entity of its tile
    (give.Giver.using), and that one was a thing of the player's before. FOUND 28 December: two axes of a kind both came out Epic.
    `mods`: when it has just these they stay, with their pictures."""
    from . import gear, lawless_marks, weapon_mods
    from .loot import wear_keeper
    wear, keeper = wear_keeper(world), weapon_mods._active
    if gear.record(entity, key):
        gear.now().put(entity, key, {})
    if wear is not None:
        wear.forget(entity)                              # whole: made again at the next look
    if keeper is not None and keeper.on.get(entity, mods) != mods:
        lawless_marks.Marks._bare(keeper, entity)


def has(box, key: str) -> bool:
    """One of these in the box has a condition written down."""
    return any(row[0] == key and box.extras.get(slot) for slot, row in box.slots.items())


def take(world, giver, box, key: str, count: float) -> float:
    """So many of this kind out of the box into the backpack, slot by slot from the highest, each in its condition. What finds no room stays
    in the box. -> how many came."""
    came = 0.0
    for slot in sorted((n for n, row in box.slots.items() if row[0] == key), reverse=True):
        n = min(count - came, box.slots[slot][1])
        if n <= 0:
            break
        try:
            give(world, giver, key, n, box.extras.get(slot))
        except Exception as ex:  # noqa: BLE001 - no room, or a thing that cannot be sent
            log.info("[BOX] %s stays in the box: %s", key, ex)
            break
        box.lower(slot, n)
        came += n
    return came


# --- the horse's bags by the chat (horses.Stable.stow and unstow) -------------------------------------------------------
def alone(key: str) -> bool:
    """A thing that lies alone in a slot, while conditions are kept."""
    from .storage import _stack
    return on() and _stack(key) == 1


def bag_has(animal, key: str) -> bool:
    return any(row[0] == key and len(row) > 2 for row in animal.bags)


def stow(world, animal, key: str, count: float, take_item) -> str:
    """So many of a thing that lies alone, each into a slot of its own. -> "" or why not; then nothing has changed."""
    bag, count = world.bag, int(count)
    if len(animal.bags) + count > animal.bag_slots:
        return "The bags are full."
    held = set(bag.in_hands()) if callable(getattr(bag, "in_hands", None)) else set()
    slots = [slot for slot, row in sorted(bag.slots.items()) if row[1] == key and slot not in bag.locked and row[0] not in held][:count]
    if len(slots) < count:
        return f"You do not have {count:g} {key}."
    from . import lawless_marks
    from .trade import take_out
    worn = [worn_of(world, bag.slots[slot][0], key) for slot in slots]
    take_out(bag, dict.fromkeys(slots, 1.0))
    animal.bags += [[key, 1.0, *([extras] if extras else [])] for extras in worn]
    take_item.__self__._changed()
    lawless_marks.clean_went()
    return ""


def unstow(world, animal, key: str, count: float | None) -> str:
    """Row by row out of the bags into the backpack; what finds no room stays in the bags."""
    rows, came = [row for row in animal.bags if row[0] == key], 0.0
    there = sum(row[1] for row in rows)
    count = there if count is None else float(count)
    if count <= 0 or count > there + 1e-9:
        return f"There are only {there:g} {key} in the bags."
    giver = world._gameplay.server.giver
    for row in rows:
        n = min(count - came, row[1])
        if n <= 0:
            break
        try:
            give(world, giver, key, n, row[2] if len(row) > 2 else None)
        except Exception as ex:  # noqa: BLE001 - the backpack is full
            log.info("[BOX] %s stays in the bags: %s", key, ex)
            break
        row[1] -= n
        came += n
    animal.bags[:] = [row for row in animal.bags if row[1] > 1e-9]
    return f"{came:g} {key} out of the bags." if came else "Your backpack has no room for that."
