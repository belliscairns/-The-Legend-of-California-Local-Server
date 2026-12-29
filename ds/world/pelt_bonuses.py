"""What an optional material gives the piece it was crafted into: a pelt in a coat, hat or boots (24 December 2026).

Switch: ALTA_PELT_BONUSES=1 (default off). With it off `from_env` gives None: nothing is kept and nothing changes.
JOINED on 25 December 2026 by gear.py (swarm 13): see the end of this text. No new form is sent. NOT SEEN IN THE GAME.

READ in the game's files (the numbers are in data/pelt_bonuses.json, made from reader/out/all_DCR.txt):
  - A material names what it gives in ITF_ICraftingIngredientInfo.BonusList. Each entry holds for the kinds of piece in
    RequiredItemTypes (Coat, Hat, Boots, Saddle, a kind of weapon or tool) and gives stats to the wearer
    (StatsAddedToEquipper), stats to the piece (StatsAddedToItem) or buffs to the wearer (BuffsAddedToEquipper).
  - DR_Apparel_DamageReductionMultiFullHP: while the piece's durability is above 0 and HealthCurrentPercent >= 1, a
    MultiplicativeDamageReduction of the buff's Amount (bear, boar: 30, high quality 50).
  - DR_Apparel_DamageReductionMultiLowHP: the same while IHealth.WhileWounded (jaguar, elk: 20, high quality 30).
  - DR_Apparel_MeleeDamageReductionMulti: the same at any health, OnlyAgainstTypes Melee (wolf: 15, high quality 30).
  - DR_Apparel_PeriodicDamageMultiEffect: the wearer's next melee hit that takes health deals (1 + Amount / 100) times
    the damage, then EffectCooldown seconds pass without it (coyote, antelope: 100 and 300, 10 s).
  - DR_Apparel_CarrySprint: sprinting while carrying, SprintSpeedMulti -50 (fox) and -100 (fox, high quality).
  - These reductions go into the same sum as the day and night reductions of equipment.typed_reduction:
    damage x (1 - Defense / 100) x (1 - sum of the multiplicative reductions / 100).
THE WIKI (a later build) differs for some pelts: it gives the bobcat and cougar pelts other effects. Our game's files win.
OURS:
  - that a piece remembers its material by its entity number (`made`); the game keeps it in the item's own saved
    data, whose form on the wire was not read.
  - "carry_sprint" -100 is passed on as the game prints it; the wiki reads the high quality one as full speed. UNKNOWN.

THE JOINS: crafting.py marks the new piece (gear.with_pelt, gear.made); equipment.stats adds `wearer_stats` (Equipment.more);
hurt_door.py reckons `reduction`; gear.join_fight multiplies a blow by `next_hit`; gear.py saves the material by the place of the
piece (`dump` and `load` here, by number, are for tests). With no effect yet: carry_sprint, SprintSpeed, climbing, swing speed.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.pelt_bonuses")

DATA = Path(__file__).resolve().parents[2] / "data" / "pelt_bonuses.json"
# equipment.py's slot names -> the game's kind of piece (RequiredItemTypes). Shirt, trousers and gloves take no material.
KIND_OF_SLOT = {"hat": "Hat", "coat": "Coat", "boots": "Boots", "saddle": "Saddle"}
MELEE = "melee"


def _on(name: str) -> bool:
    return switches.on(name)


def load_table(path=None) -> dict:
    """{material key: {"recipe", "high_quality", "bonuses": [{"for": [kinds], "wearer_stats", "item_stats", "buffs"}]}}."""
    with open(path or DATA, encoding="utf-8") as f:
        return json.load(f)["items"]


class PeltBonuses:
    """Which crafted piece holds which material, and what that gives its wearer.

    `worn` in every call: the pieces worn now, as (entity, slot, whole) with `whole` False for a broken piece, which
    gives nothing (READ: every script begins with DurabilityCurrent > 0)."""

    def __init__(self, table: dict | None = None) -> None:
        self.table = load_table() if table is None else table
        self.made: dict[int, tuple[str, str]] = {}       # entity of the piece -> (material, kind of piece)
        self.ready_at = 0.0                              # the clock when the next boosted hit is allowed again

    # what fits where
    def bonus(self, material: str, kind: str) -> dict | None:
        """The entry of this material for this kind of piece, or None when it gives that kind nothing."""
        for row in self.table.get(material, {}).get("bonuses", ()):
            if kind in row.get("for", ()):
                return row
        return None

    def options(self, kind: str) -> list[str]:
        """The materials that give a piece of this kind something, plain before high quality."""
        fit = [m for m in self.table if self.bonus(m, kind) is not None]
        return sorted(fit, key=lambda m: (bool(self.table[m].get("high_quality")), m))

    # the crafted pieces
    def note(self, entity: int, material: str, kind: str) -> bool:
        """A piece was crafted with this material. -> False (and nothing kept) when it gives that kind nothing."""
        if self.bonus(material, kind) is None:
            return False
        self.made[int(entity)] = (material, kind)
        log.info("[PELT] piece %d (%s) holds %s", entity, kind, material)
        return True

    def forget(self, entity: int) -> None:
        self.made.pop(int(entity), None)

    def of(self, entity: int) -> dict | None:
        held = self.made.get(int(entity))
        return self.bonus(*held) if held else None

    def _rows(self, worn):
        for entity, _slot, whole in worn:
            row = self.of(entity) if whole else None
            if row is not None:
                yield row

    def _buffs(self, worn, kind: str):
        for row in self._rows(worn):
            for buff in row.get("buffs", ()):
                if buff.get("kind") == kind:
                    yield buff

    # what the wearer gets
    def wearer_stats(self, worn) -> dict[str, float]:
        """The sum of StatsAddedToEquipper of the worn, unbroken pieces."""
        total: dict[str, float] = {}
        for row in self._rows(worn):
            for stat, value in (row.get("wearer_stats") or {}).items():
                total[stat] = total.get(stat, 0.0) + float(value)
        return total

    def item_stats(self, entity: int) -> dict[str, float]:
        """StatsAddedToItem of one piece (a weapon or tool made with a special timber)."""
        row = self.of(entity)
        return {s: float(v) for s, v in ((row or {}).get("item_stats") or {}).items()}

    def reduction(self, worn, health_share: float, wounded: bool, melee: bool = False) -> float:
        """The multiplicative reduction of a hit, in per cent, at most 100. `health_share`: current / maximum."""
        total = 0.0
        for buff in self._buffs(worn, "reduction"):
            when = buff.get("when")
            if when == "full_health" and health_share < 1.0:
                continue
            if when == "wounded" and not wounded:
                continue
            only = buff.get("only_against") or ()
            if only and not (melee and MELEE in only):
                continue
            total += float(buff.get("amount") or 0.0)
        return min(100.0, total)

    def damage_after(self, damage: float, worn, health_share: float, wounded: bool, melee: bool = False,
                     other_reduction: float = 0.0) -> float:
        """What is left of a hit after the multiplicative reductions. `other_reduction`: equipment.typed_reduction(),
        which the game adds into the same sum."""
        both = min(100.0, max(0.0, float(other_reduction)) + self.reduction(worn, health_share, wounded, melee))
        return float(damage) * (1.0 - both / 100.0)

    def next_hit(self, worn, now: float, took_health: bool = True, kind: str = MELEE) -> float:
        """What a blow of the wearer is multiplied by. The boost holds for a blow of the named kind while the cooldown
        is over; a blow that takes health starts the cooldown (READ: OnDamaged_Instigator, HealthLost > 0)."""
        fits = [b for b in self._buffs(worn, "next_hit") if kind in (b.get("damage_types") or (MELEE,))]
        if not fits or now < self.ready_at:
            return 1.0
        if took_health:
            self.ready_at = float(now) + max(float(b.get("cooldown") or 0.0) for b in fits)
        return 1.0 + sum(float(b.get("amount") or 0.0) for b in fits) / 100.0

    def carry_sprint(self, worn) -> float | None:
        """The game's SprintSpeedMulti (per cent) for sprinting while carrying, or None when no worn piece allows it."""
        found = [float(b.get("sprint_speed_multi") or 0.0) for b in self._buffs(worn, "carry_sprint")]
        return min(found) if found else None

    def says(self, entity: int) -> str:
        """One line for the player about a piece, or "" when it holds no material."""
        held = self.made.get(int(entity))
        return self.told(*held) if held else ""

    def told(self, material: str, kind: str) -> str:
        """The same for a material that is not in anything yet."""
        row = self.bonus(material, kind) or {}
        parts = [f"{stat} {value:+g}" for part in ("wearer_stats", "item_stats") for stat, value in (row.get(part) or {}).items()]
        for buff in row.get("buffs", ()):
            if buff.get("kind") == "reduction":
                when = {"full_health": " at full health", "wounded": " while wounded"}.get(buff.get("when"), "")
                what = " melee" if buff.get("only_against") else ""
                parts.append(f"{buff['amount']:g}% less{what} damage{when}")
            elif buff.get("kind") == "next_hit":
                parts.append(f"next melee hit x{1 + buff['amount'] / 100:g}, every {buff['cooldown']:g} s")
            elif buff.get("kind") == "carry_sprint":
                parts.append("sprint while carrying")
        return f"{material.replace('_', ' ')}: " + ", ".join(parts)

    # keeping
    def dump(self) -> dict:
        return {"made": {str(entity): list(held) for entity, held in self.made.items()}}

    def load(self, saved: dict | None) -> None:
        """Takes over what `dump` gave. A row that cannot be true is left out, with a line in the log."""
        self.made = {}
        for entity, held in ((saved or {}).get("made") or {}).items():
            try:
                material, kind = held
                if self.bonus(material, kind) is None:
                    raise ValueError("gives that kind nothing")
                self.made[int(entity)] = (str(material), str(kind))
            except (TypeError, ValueError) as ex:
                log.warning("[PELT] a saved row was left out (%s: %s): %s", entity, held, ex)


def from_env(table: dict | None = None) -> PeltBonuses | None:
    return PeltBonuses(table) if _on("ALTA_PELT_BONUSES") else None
