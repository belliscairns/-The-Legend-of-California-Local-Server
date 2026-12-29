"""How worn out a weapon, a tool or a piece of clothing is, and repairing it (23 December 2026).

Switch: ALTA_DURABILITY=1 (default off). With it off `from_env` gives None: nothing is counted and nothing is sent.

READ in the game's files:
  - DR_Component_Durability (script 82). DurabilityCurrent starts at the maximum (state 36); the maximum is the
    recipe's BaseMaxDurability (data/equipment.json, "max"; times a quality curve and a stat that are not modelled
    here). A second store, LifetimeDurability, starts at maximum * 2 (state 27, LifetimeDurabilityScalar default 2):
    it is what repairs are paid out of, so a thing can be repaired by twice its maximum in all and then no more.
    Broken: current <= 0 (state 12). Damaged: current <= 20 % of the maximum (states 1 and 13); the game warns then.
    A change is clamped to 0..maximum (part ModifyDurability, action 8).
  - What a use costs (each is one call of ModifyDurability):
      a shot                      1    DR_Component_AttackType_BasicProjectile 19, _Shotgun 26
      a melee blow that hits      1    DR_Component_AttackType_Melee 37
      an axe blow that hits       1    DR_Component_AttackType_Tool_Axe 116, 172
      a pick blow that hits       1    DR_Component_AttackType_Tool_Pick 124, 201
      harvesting a body or plant  1 for each thing looted     DR_Component_Harvestable 21
      a cast of the fishing rod   1    DR_Component_AttackType_Fishing 159
      clothing when the wearer is hit   min(4, damage * 0.02), each worn piece    DR_Equipable_Clothing 10
  - Repair (DR_Lib_Repair, action 1 and part Repair): the amount is min(maximum - current, lifetime left). The cost
    is the recipe's RepairRecipe times amount / maximum: money rounded to cents, each material
    max(1, round(count * share)). Paid with materials: when the player has only part of them, that part is repaired
    and that part is taken (PaymentPct, at least 1 of each). Paid with money: the same with what the purse has.
    The repaired amount is added to the durability and taken from the lifetime store.
  - A broken thing: a worn piece gives no stats (DR_IEquipableDefault 6); CheckDurability answers "is broken" with a
    message, and the caller does not go on.
OURS:
  - quality does not exist here, so its scaling of maximum and repair cost is left out (everything is plain quality);
  - where a repair is done: the game's repair window and its station were not read, so `repair` takes a `station`
    only to pass on to `needs_station` (default: none needed);
  - a thing not in the list has no durability and never wears.
Nothing here is sent to the game: the item's bar (script 82, members DurabilityCurrent 2 and MaxDurability_Final 7 in
Remote and Viewed form) is NOT SEEN IN THE GAME and no value of it is written."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.durability")

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "equipment.json"
LIFETIME_SCALAR = 2.0                                    # READ: script 82 action 27, the default
DAMAGED_SHARE = 0.2                                      # READ: script 82 state 1
# READ: the game's cost of one use, see the module's text
COSTS = {"shot": 1.0, "melee": 1.0, "axe": 1.0, "pick": 1.0, "harvest": 1.0, "fish": 1.0}
CLOTHING_SHARE, CLOTHING_MOST = 0.02, 4.0                # READ: DR_Equipable_Clothing action 10


class Refused(ValueError):
    """It cannot be done; nothing was changed."""


class Broken(Refused):
    """The thing has no durability left and cannot be used."""


def _on(name: str) -> bool:
    return switches.on(name, other=True)


def load_data(path=None) -> dict:
    try:
        with open(path or DATA_FILE, encoding="utf-8") as f:
            return json.load(f).get("items", {})
    except (OSError, ValueError) as ex:
        log.warning("[DURABILITY] %s cannot be read (%s): nothing wears", path or DATA_FILE, ex)
        return {}


def _round(value: float) -> int:
    """Round half up, as the game's Round does (INFERRED: Unreal's FMath::RoundToInt)."""
    import math
    return int(math.floor(value + 0.5))


class Durability:
    """The condition of every item entity that has one. `items` are the rows of data/equipment.json."""

    def __init__(self, items: dict | None = None, needs_station=None) -> None:
        self.items = load_data() if items is None else items
        self.state: dict[int, dict] = {}                 # entity -> {"key", "now", "life"}
        self.needs_station = needs_station               # needs_station(key) -> name of a station or None (OURS)
        self.on_broken = None                            # on_broken(entity, key): told once when a thing breaks
        # gear.py: a thing's own quality and material. Without them every thing is plain
        self.scale = None                                # scale(entity, key) -> (maximum, repair store) as factors
        self.cost_scale = None                           # cost_scale(entity, key) -> the factor on a repair's price
        self.on_low = None                               # on_low(entity, key): told once when it comes down to 20 %
        self.roomy = 1.0                                 # how far over the plain maximum a saved wear is believed (trim)

    # -- questions --
    def most(self, key: str) -> float:
        return float(self.items.get(key, {}).get("max") or 0.0)

    def most_of(self, entity: int, key: str) -> float:
        """The maximum of this very thing. READ: Round(base x (1 + stat) x (1 + quality curve))."""
        plain = self.most(key)
        return plain if self.scale is None or plain <= 0 else float(_round(plain * self.scale(entity, key)[0]))

    def life_of(self, entity: int, key: str) -> float:
        """The whole repair store of this very thing."""
        more = 1.0 if self.scale is None else self.scale(entity, key)[1]
        return float(_round(self.most(key) * more * float(self.items.get(key, {}).get("lifetime_scalar") or LIFETIME_SCALAR)))

    def trim(self, entity: int) -> None:
        """Not more than its own maximum: after gear.py knows what the thing is."""
        row = self.state.get(entity)
        if row is not None:
            row["now"] = min(row["now"], self.most_of(entity, row["key"]))
            row["life"] = min(row["life"], self.life_of(entity, row["key"]))

    def _row(self, entity: int, key: str | None = None) -> dict | None:
        """The item's condition; made at the first look, full, as the game makes a new item."""
        row = self.state.get(entity)
        if row is None and key is not None and self.most(key) > 0:
            row = self.state[entity] = {"key": key, "now": self.most_of(entity, key), "life": _round(self.life_of(entity, key))}
        return row

    def track(self, entity: int, key: str) -> None:
        self._row(entity, key)

    def left(self, entity: int) -> float | None:
        """Durability left, None for a thing that has none (it never breaks)."""
        row = self.state.get(entity)
        return None if row is None else row["now"]

    def broken(self, entity: int) -> bool:
        row = self.state.get(entity)
        return row is not None and row["now"] <= 0

    def damaged(self, entity: int) -> bool:
        row = self.state.get(entity)
        return row is not None and row["now"] <= self.most_of(entity, row["key"]) * DAMAGED_SHARE

    def usable(self, entity: int, key: str | None = None) -> bool:
        row = self._row(entity, key)
        return row is None or row["now"] > 0

    # -- wear --
    def use(self, entity: int, key: str, kind: str, amount: float = 1.0) -> float | None:
        """One use of the item: `kind` is a word of COSTS, `amount` how many (things looted for "harvest").
        -> what is left, or None for a thing without durability. Raises Broken when it was broken already: the caller
        must then not do the shot, the blow, the harvest."""
        if kind not in COSTS:
            raise Refused(f"there is no use called {kind}")
        if not amount > 0:
            raise Refused("a use counts at least once")
        row = self._row(entity, key)
        if row is None:
            return None
        if row["now"] <= 0:
            raise Broken(f"{key} is broken")
        return self._lower(entity, row, COSTS[kind] * amount)

    def hit(self, worn, damage: float) -> dict:
        """The wearer took `damage`: every worn piece (`worn` is [(entity, key)], equipment.Equipment.clothing())
        loses min(4, damage * 0.02). A broken piece stays at 0. -> {entity: what is left}."""
        out = {}
        if not damage > 0:
            return out
        for entity, key in worn:
            row = self._row(entity, key)
            if row is not None:
                out[entity] = self._lower(entity, row, min(CLOTHING_MOST, damage * CLOTHING_SHARE)) if row["now"] > 0 else 0.0
        return out

    def _lower(self, entity: int, row: dict, by: float) -> float:
        before = row["now"]
        row["now"] = max(0.0, before - by)
        if before > 0 and row["now"] <= 0:
            log.info("[DURABILITY] %s (entity %d) broke", row["key"], entity)
            if self.on_broken:
                self.on_broken(entity, row["key"])
        elif self.on_low and row["now"] <= self.most_of(entity, row["key"]) * DAMAGED_SHARE < before:
            self.on_low(entity, row["key"])
        return row["now"]

    # -- repair --
    def repair_cost(self, entity: int) -> dict | None:
        """{"amount": durability it would give back, "cash": money, "materials": {key: count}} for a full repair, or
        None when there is nothing to repair (whole, no lifetime left, or the item has no repair recipe)."""
        row = self.state.get(entity)
        recipe = None if row is None else self.items.get(row["key"], {}).get("repair")
        if not recipe:
            return None
        most = self.most_of(entity, row["key"])
        amount = min(most - row["now"], row["life"])
        if not amount > 0:
            return None
        share = amount / most
        if self.cost_scale is not None:
            share *= self.cost_scale(entity, row["key"])
        return {"amount": amount, "cash": _round(float(recipe.get("cash", 0)) * share * 100) / 100,
                "materials": {key: max(1, _round(float(count) * share)) for key, count in recipe.get("materials", {}).items()}}

    def repair(self, entity: int, bag=None, purse=None, use_cash: bool = False, station: str | None = None) -> str:
        """Repairs as far as the payment goes and takes exactly that payment, once. With `use_cash` the money comes out
        of `purse` (purse.Purse, its personal cash); else the materials come out of `bag`'s ledger.
        -> what was done, in words. Raises Refused and changes nothing."""
        row = self.state.get(entity)
        if row is None:
            raise Refused(f"entity {entity} has no durability")
        key = row["key"]
        wanted = self.needs_station(key) if self.needs_station else None
        if wanted and station != wanted:
            raise Refused(f"{key} is repaired at a {wanted}")
        cost = self.repair_cost(entity)
        if cost is None:
            raise Refused(f"{key} has nothing to repair" if row["now"] >= self.most_of(entity, key) or row["life"] <= 0
                          else f"{key} cannot be repaired")
        if use_cash:
            from .purse import CURRENCY
            if purse is None:
                raise Refused("there is no purse")
            cash = CURRENCY["cash"]
            have = float(purse.amounts.get(cash, 0.0))
            paid = min(have, cost["cash"])
            share = 1.0 if cost["cash"] <= 0 else paid / cost["cash"]
            if not share > 0:
                raise Refused(f"repairing {key} costs {cost['cash']:g} and the purse is empty")
            purse.amounts[cash] = have - paid
            took = f"{paid:g} cash"
        else:
            if bag is None:
                raise Refused("there is no backpack")
            if not cost["materials"]:
                raise Refused(f"{key} is not repaired with materials")
            from . import extra_count                    # ALTA_CARRY=bag: the worn extra bag too. Else 0
            have = {m: sum(c for _, k, c in bag.slots.values() if k == m) + extra_count.count(bag, (m,)) for m in cost["materials"]}
            if any(stack[0] == entity for stack in bag.slots.values()) and key in cost["materials"]:
                raise Refused(f"{key} cannot pay for itself")
            share = min(min(1.0, have[m] / need) for m, need in cost["materials"].items())
            if not share > 0:
                raise Refused("of " + ", ".join(f"{n:g} {m}" for m, n in cost["materials"].items()) + " something is missing")
            take = {m: max(1, _round(need * share)) for m, need in cost["materials"].items()}
            if any(have[m] < n for m, n in take.items()):
                raise Refused("the materials are not enough")
            for material, n in take.items():
                self._take(bag, material, n)
            took = ", ".join(f"{n:g} {m}" for m, n in take.items())
        gain = cost["amount"] * share
        row["now"] = min(self.most_of(entity, key), row["now"] + gain)
        row["life"] = max(0.0, row["life"] - gain)
        log.info("[DURABILITY] %s repaired by %g for %s: %g of %g, %g repair left", key, gain, took, row["now"],
                 self.most_of(entity, key), row["life"])
        return f"{key} repaired by {gain:g} for {took}"

    @staticmethod
    def _take(bag, key: str, count: float) -> None:
        """Takes `count` of an item out of the ledger, the smallest stacks first. The caller has checked there is enough."""
        for slot, (entity, _, there) in sorted(((s, st) for s, st in bag.slots.items() if st[1] == key),
                                               key=lambda pair: (pair[1][2], pair[0])):
            if count <= 0:
                break
            gone = min(there, count)
            count -= gone
            if there > gone:
                bag.slots[slot] = (entity, key, there - gone)
            else:
                del bag.slots[slot]
                bag.locked.discard(slot)
        if count > 0:
            from . import extra_count
            extra_count.draw(bag, key, count)

    def forget(self, entity: int) -> None:
        """The item is gone for good (sold, eaten, destroyed)."""
        self.state.pop(entity, None)

    # -- saving --
    def dump(self) -> dict:
        return {"items": {str(entity): [row["key"], row["now"], row["life"]] for entity, row in self.state.items()}}

    def load(self, saved: dict) -> None:
        """Takes over what `dump` gave; a value outside 0..maximum is put inside it, an unknown item is left out."""
        self.state = {}
        for entity, row in ((saved or {}).get("items") or {}).items():
            try:
                self._put(int(entity), str(row[0]), float(row[1]), float(row[2]))
            except (TypeError, ValueError, IndexError):
                continue

    def _put(self, entity: int, key: str, now: float, life: float) -> None:
        most = self.most(key)
        if most > 0 and now == now and life == life:
            scalar = float(self.items[key].get("lifetime_scalar") or LIFETIME_SCALAR)
            self.state[entity] = {"key": key, "now": min(most * self.roomy, max(0.0, now)),
                                  "life": min(_round(most * scalar * self.roomy), max(0.0, life))}

    # A thing's number is dealt anew at every join (persistence.py), so over a join the condition is kept by the PLACE of
    # the thing: [where, slot, key, now, life] (world start split, step 5f; gameplay.py knows the places).
    waiting: list = []                                   # rows whose place cannot be asked in this join (clothing switched off)

    def dump_at(self, where_of) -> dict:
        """`where_of(entity)` -> (where, slot), or None for a thing that is nowhere any more: its row is forgotten."""
        rows = []
        for entity, row in self.state.items():
            at = where_of(entity)
            if at is not None:
                rows.append([at[0], at[1], row["key"], row["now"], row["life"]])
        return {"at": rows + [list(row) for row in self.waiting]}

    def load_at(self, saved: dict, entity_at) -> None:
        """What dump_at gave, or dump (a file from before: "items" by number, read as the place "number").
        `entity_at(where, slot, key)` -> the thing's number now; None: no such thing lies there, the row is left out;
        False: that place cannot be asked now, the row waits and is written again."""
        saved = saved if isinstance(saved, dict) else {}
        rows = saved.get("at")
        if not isinstance(rows, list):
            rows = [["number", entity, *row] for entity, row in (saved.get("items") or {}).items()
                    if isinstance(row, (list, tuple))]
        self.state, self.waiting = {}, []
        for row in rows:
            try:
                where, slot, key, now, life = str(row[0]), row[1], str(row[2]), float(row[3]), float(row[4])
                entity = entity_at(where, slot, key)
            except (TypeError, ValueError, IndexError):
                continue
            if entity is False:
                self.waiting.append([where, slot, key, now, life])
            elif entity is not None and entity not in self.state:
                self._put(int(entity), key, now, life)


def from_env(items: dict | None = None, needs_station=None) -> Durability | None:
    """The keeper of all conditions, or None when ALTA_DURABILITY is off."""
    if not _on("ALTA_DURABILITY"):
        return None
    keeper = Durability(items, needs_station)
    log.info("[DURABILITY] on: %d kinds of things wear out", sum(1 for row in keeper.items.values() if row.get("max")))
    return keeper
