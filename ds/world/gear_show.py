"""The game's own signs on a thing: the durability bar and the colour of its quality (swarm 13, worker 7, 25 December 2026).

  ALTA_GEAR_SHOW=bar      each thing that wears is sent with script 82 (how worn it is); needs ALTA_DURABILITY
  ALTA_GEAR_SHOW=quality  each thing that can differ is sent with script 17 (its quality); needs ALTA_ITEM_QUALITY
  ALTA_GEAR_SHOW=1        both. NEVER SENT TO A GAME: off, and only for a hidden run. A wrong form crashes the game.

READ (reader/out DR_Component_Durability, DR_Component_Quality): Simulated members of 82: 7 DurabilityCurrent, 10 and 11 the repair store
and its maximum, 13 MaxDurability_Final; of 17: 3 Quality, one of five assets. State 0 takes the recipe's numbers (bit 0), state 1 or 2
gives them to who draws (bit 1). MEASURED (script_state): 82 has 15 bits and 17 members, 17 has 8 and 7. INFERRED: that these two bits are
enough, and that a component's script may stand beside the root as 15 does. The numbers go out again with the body's data, not
with each shot: the bar follows late. Until it was seen, gear_page.py and the lines on the HUD stand in for it."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.gear")

SWITCH, DURABILITY, QUALITY = "ALTA_GEAR_SHOW", 82, 17
SHAPES = {DURABILITY: (15, 17), QUALITY: (8, 7)}
D_NOW, D_LIFE, D_LIFE_MOST, D_MOST, Q_QUALITY = 7, 10, 11, 13, 3
BITS = 0b11
ASSETS = (94, 1980, 2616, 2737, 2747)                    # STUI_EQuality_Common to _Legendary, their numbers in Alta.adic
_told = False


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    if said in ("", *switches.OFF_WORDS):
        return frozenset()
    return frozenset(("bar", "quality")) if said in switches.ON_WORDS else \
        frozenset(w for w in said.replace("+", ",").split(",") if w in ("bar", "quality"))


def _state(netid: int, values: dict) -> dict:
    from . import script_state, sim
    shape = script_state.state_for(sim.ADIC_RECORDS[netid], 2)
    if shape is None or (shape["branch_bits"], shape["var_members"]) != SHAPES[netid]:
        raise ValueError(f"script {netid} has another shape than this file was written for")
    return dict(shape, branch_value=BITS, var_values=values)


def with_scripts(entity: int, key: str, instances: list) -> list:
    """HOOK inventory.Bag._entity, weapons.item_instances: the scripts of a thing, and these behind them. The very list without
    the switch. Never raises."""
    global _told
    asked = words()
    if not asked:
        return instances
    from . import gear
    part = gear.now()
    if part is None or not instances or any(i["script"] in SHAPES for i in instances):
        return instances
    try:
        more = []
        if "bar" in asked and part.wear is not None and part.wear.most(key) > 0:
            most, life = part.wear.most_of(entity, key), part.wear.life_of(entity, key)
            row = part.wear.state.get(entity) or {"now": most, "life": life}
            more.append((DURABILITY, {D_NOW: float(row["now"]), D_LIFE: float(row["life"]), D_LIFE_MOST: life, D_MOST: most}))
        if "quality" in asked and part.shown(entity, key):
            from .inventory import AssetRef
            more.append((QUALITY, {Q_QUALITY: AssetRef(ASSETS[gear.QUALITIES.index(part.shown(entity, key))])}))
        last = max(i["id"] for i in instances)
        return list(instances) + [{"id": last + n, "script": netid, "entry": 0, "interfaces": instances[-1].get("interfaces", 0),
                                   "state": _state(netid, values)} for n, (netid, values) in enumerate(more, 1)]
    except Exception as ex:  # noqa: BLE001 - the thing itself comes first
        if not _told:
            _told = True
            log.warning("[GEAR] %s shows nothing: %s: %s", SWITCH, type(ex).__name__, ex)
        return instances
