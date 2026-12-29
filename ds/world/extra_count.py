"""The worn extra bag counts with the backpack (swarm 13, round 2, worker 5): what ALTA_CARRY=bag was held back for.

  ALTA_CARRY=bag (or feet,bag; overflow.py)     what lies in the worn extra bag loads a gun, pays for crafting, building, repairs and prices,
                                                and can be sold; the backpack pays first. Without that word every sum is the backpack's, as before

Since 27 December 2026 only what the backpack has no room for goes there by itself (overflow.py says why).
READ (DR_PlayerContainers): the backpack and the expansion bags are one storage for whoever asks for a thing. OURS: the backpack pays first.
What still is taken by hand out of the backpack alone (food, weapons, tools, clothes, scrolls, medicine, bait, fuel, things to put up), and a
whole fish, whose length fishing.py keeps by its place in the backpack, is not put into the extra bag by itself: `by_itself`. /gear bag lists what is in it, /gear take brings it back."""
from __future__ import annotations

from .. import switches

COUNTED = frozenset(("material", "ammo", "other"))               # kinds of item_catalog.py that are only ever counted, never used by hand


class Take(dict):
    """What trade.plan found: {slot of the backpack: how many}, and `pouch` the same for the extra bag."""

    def __init__(self, bag=(), pouch=()) -> None:
        super().__init__(bag)
        self.pouch = dict(pouch)

    def __bool__(self) -> bool:
        return bool(len(self) or self.pouch)


def of(bag):
    """The worn extra bag that counts with this backpack, or None (a box is no backpack)."""
    if "bag" not in switches.text("ALTA_CARRY").lower():             # asked at every look at the rounds: the cheap question first
        return None
    from . import equipment, overflow
    worn = equipment.now()
    if worn is None or worn.bag is not bag or not worn.pouches or "bag" not in overflow.words():
        return None
    return worn.pouch()


def rows(bag) -> list:
    """[(slot, (entity, item, count))] of the extra bag, the smallest stacks first and the locked ones last; []."""
    pouch = of(bag)
    return [] if pouch is None else sorted(pouch.slots.items(), key=lambda s: (s[0] in pouch.locked, s[1][2], s[0]))


def count(bag, keys) -> float:
    return sum(row[2] for _, row in rows(bag) if row[1] in keys)


def plan(bag, take: dict, short: list) -> tuple[dict, list]:
    """HOOK trade.plan: what the backpack lacks out of the extra bag. The same two back when there is none."""
    there = rows(bag) if short else []
    if not there:
        return take, short
    pouch, left_over = {}, []
    for keys, left in short:
        for slot, (_, key, many) in there:
            n = min(left, many - pouch.get(slot, 0.0))
            if key in keys and n > 0:
                pouch[slot] = pouch.get(slot, 0.0) + n
                left -= n
        if left > 0:
            left_over.append((keys, left))
    return (Take(take, pouch) if pouch else take), left_over


def take_out(bag, take: dict) -> dict[str, float]:
    """HOOK trade.take_out: the part of it that comes out of the extra bag. -> {item: how many}"""
    wanted, out = getattr(take, "pouch", None), {}
    pouch = of(bag) if wanted else None
    if pouch is None:
        return out
    for slot, n in wanted.items():
        entity, key, there = pouch.slots[slot]
        out[key] = out.get(key, 0.0) + n
        if there - n > 0:
            pouch.slots[slot] = (entity, key, there - n)
        else:
            del pouch.slots[slot]
            pouch.locked.discard(slot)
    _told()
    return out


def draw(bag, key: str, n: float) -> float:
    """`n` of an item out of the extra bag, as much as there is. -> how many"""
    take, short = plan(bag, {}, [([key], n)])
    return sum(take_out(bag, take).values())


def before(bag, take: dict) -> dict:
    """HOOK shops._pay_items: the slots of the extra bag as they are, for undo()."""
    pouch = of(bag) if getattr(take, "pouch", None) else None
    return {} if pouch is None else {slot: pouch.slots[slot] for slot in take.pouch}


def undo(bag, slots: dict) -> None:
    pouch = of(bag) if slots else None
    if pouch is not None:
        pouch.slots.update(slots)
        _told()


def plain(bag, key: str) -> list:
    """[(slot, count)] of an item in the extra bag that may be sold: neither locked nor with a record of its own (gear.py)."""
    from . import gear
    pouch = of(bag)
    return [] if pouch is None else [(slot, row[2]) for slot, row in rows(bag)
                                     if row[1] == key and slot not in pouch.locked and gear.worth(row[0], key) == 1.0]


def by_itself(key: str) -> bool:
    """HOOK overflow._then_bag and come_back: may a new thing go into the extra bag without being asked?"""
    from . import item_catalog, throwing
    kind = item_catalog.rows().get(key, {}).get("kind")
    return key not in throwing.THROWN and not key.startswith("fishing_bait") and (kind in COUNTED or key.startswith("meat_"))


def _told() -> None:
    from . import equipment
    if (worn := equipment.now()) is not None:
        worn._told()
