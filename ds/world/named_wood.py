"""Named logs: a good axe gets the logs of the tree's own kind, and the saw gets named wood out of them (swarm 13, worker 13,
25 December 2026). ALTA_NAMED_WOOD=1, with ALTA_TIMBER=1. Rules only, nothing new is sent. Off: tests/test_named_wood.py.

READ (data/gathering.json and data/loot_tables.json, made from the game's files; all_DCR.txt 41118 for the axes):
- Every tree names its LogTypes: Oak, Redwood, Cypress, Juniper, Hemlock, Eucalyptus, Joshua, else Generic, whose named log is
  Finewood. An axe with Lumberjacking_ProducesNamedLogs (tiers 3 and 4, Fellstrike) makes every log of the trunk a named one.
- A named log that is SPLIT with an axe gives plain Wood. Its worth is at the saw: the table of the processed lumber
  (LootTable_CraftingRecipe_ProcessedLumber_Log_Top), rolled with CraftingOutput_Log_IsNamed and _IsOak and so on, gives with
  each piece of lumber a chance of named wood: finewood 20 %, redwood 4 %, the others 2 %.
- Heartwood and Tree Sap come from the log's and the stump's tables with an axe of tier 2 or better (Lumberjacking_DropsRareWood);
  gathering.py had that before: only the axe was missing (ALTA_TOOL_TRY, tool_try.py).
HOW: the kind is written among the log's own stats, which timber.py and gathering.py save already, so old saves load and the kind
survives a restart. A saw that is stopped gives the log back as the item of its kind. Ancient trees keep their own logs
(ancient_trees.py). A tree that was begun before the switch was on has plain logs."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.timber")

NAMED = "CraftingOutput_Log_IsNamed"
MAKES = "Lumberjacking_ProducesNamedLogs"
KINDS = {                                                # LogTypes -> (the saw's stat, the item, what the player reads)
    "Generic": ("CraftingOutput_Log_IsFineWood", "log_named_finewood", "Finewood"),
    "Oak": ("CraftingOutput_Log_IsOak", "log_named_oak", "Oak"),
    "Redwood": ("CraftingOutput_Log_IsRedwood", "log_named_redwood", "Redwood"),
    "Cypress": ("CraftingOutput_Log_IsCypress", "log_named_cypress", "Cypress"),
    "Juniper": ("CraftingOutput_Log_IsJuniper", "log_named_juniper", "Juniper"),
    "Hemlock": ("CraftingOutput_Log_IsHemlock", "log_named_hemlock", "Hemlock"),
    "Eucalyptus": ("CraftingOutput_Log_IsEucalyptus", "log_named_eucalyptus", "Eucalyptus"),
    "Joshua": ("CraftingOutput_Log_IsJoshua", "log_named_joshua", "Joshua"),
    "YellowPine": ("CraftingOutput_Log_IsPine", "log_named_yellow_pine", "Yellow Pine")}


def on() -> bool:
    return switches.on("ALTA_NAMED_WOOD")


def dress(site, row: dict) -> None:
    """HOOK gathering._real: a tree is begun. Its logs know what kind they would be."""
    kind = KINDS.get(str(row.get("logs") or "Generic")) if on() else None
    if kind is None or site.special:
        return
    for step in site.steps:
        if step[0] == "log":
            step[2] = [[table, times, {**stats, kind[0]: 1.0}] for table, times, stats in step[2]]      # their own: the list was shared


def felled(site, step, tool: dict) -> None:
    """HOOK gathering._work: this step is done. With the right axe the logs of a trunk are named ones."""
    if step[0] != "trunk" or not on() or (tool.get("stats") or {}).get(MAKES, 0) < 1:
        return
    for one in site.steps:
        if one[0] == "log" and one[2] and _kind(one):
            one[2][0][2][NAMED] = 1.0


def _kind(step) -> tuple | None:
    stats = step[2][0][2] if step[2] else {}
    return next((kind for kind in KINDS.values() if stats.get(kind[0])), None)


SPECIAL = "LootTable_ResourceNode_Wood_LogChunk_Special_"      # the table of an ancient tree's log says its kind (ancient_trees.dress)
LEGENDARY = "CraftingOutput_Log_IsLegendary"


def _special(step) -> str | None:
    """The item of an ancient tree's log."""
    from .inventory import ITEMS
    table = str(step[2][0][0]) if step[2] else ""
    key = "log_special_" + table[len(SPECIAL):].replace("YellowPine", "Yellow_Pine").lower()
    return key if table.startswith(SPECIAL) and key in ITEMS else None


def key_of(step) -> str:
    """The item this log is at a saw: "log", "log_named_oak", or "log_special_oak" of an ancient tree. `step`: timber.Piece.step"""
    if special := _special(step):
        return special
    kind = _kind(step)
    return kind[1] if kind and step[2][0][2].get(NAMED) else "log"


def words(steps) -> str:
    """"Oak logs" when these are named ones, else "3 logs". No number there: each text takes one of the HUD's for good."""
    kind = _kind(steps[0]) if steps and key_of(steps[0]) != "log" else None
    return f"{kind[2]} logs" if kind else f"{len(steps)} logs"


def paid(used: list, logs: list) -> None:
    """HOOK crafting.start: the first len(logs) entries of `used` were paid with logs from the ground: each says which kind."""
    if not on():
        return
    for entry, pieces in zip(used, logs):
        named: dict = {}
        for piece in pieces:
            named[key_of(piece.step)] = named.get(key_of(piece.step), 0) + 1
        entry.clear()
        entry.update(named)


def stats_of(used: dict) -> dict | None:
    """HOOK crafting._made: what the logs that went in say to the table of the saw. None: nothing."""
    if not on():
        return None
    kind = next((kind for kind in KINDS.values() if used.get(kind[1])), None)
    if kind:
        return {NAMED: 1.0, kind[0]: 1.0}
    kind = next((kind for kind in KINDS.values() if used.get(kind[1].replace("log_named_", "log_special_"))), None)
    return {NAMED: 1.0, kind[0]: 1.0, LEGENDARY: 1.0} if kind else None      # READ DCR_Log_Special_*: all three
