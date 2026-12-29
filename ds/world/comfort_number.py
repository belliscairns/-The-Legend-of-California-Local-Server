"""Your comfort where the game shows it: a row of the character window's list of attributes (swarm 14, worker 7). OFF BY DEFAULT.

  ALTA_COMFORT_NUMBER=1     while the character window is open its list has the row of comfort, with rest.py's number. Needs ALTA_REST=1.
  ALTA_COMFORT_NUMBER=all   also Lucky Gathering, Gold Scavenging (what the comfort gives) and Damage Reduction (the worn clothes).
Off: the same bytes. On: nothing new until the character window opens (C, or Tab with ALTA_WINDOWS_TOGETHER), and it goes with the window.

READ: DR_CharacterPanel makes one row for each stat of Self().IStatManager_Client.Stats that has ShowOnPlayerStatPanel. The stat
STUI_AltaStat_Comfort_Final_DisplayOnly (1747, all_STUI.txt line 10409) has it: that is where a player reads comfort. The comfort bar of
DR_Player_Comfort (1102) is for the build menu alone. The list comes from DR_StatManager (7), whose part for it the game runs by itself;
it takes the root's AllStats and AllValues (members 2 and 3 as Simulated).
FORMS: a list of assets (SEEN); a list of numbers of the same kind 14d3fbcf0 is in the shop window (shop_window.G_INDICES, PLAYED).
INFERRED: that the game's part reads our two lists. NEVER SENT before: script 7 itself. No bit of it is set: 0 to 7 belong to "Implement
in" states, whose further bits read a list without looking (the crash of run 153701), and 9 is the part the game runs alone."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.comfort_number")

SWITCH = "ALTA_COMFORT_NUMBER"
MANAGER, INSTANCE = 7, 21143                             # DR_StatManager; its place on the body
STATS, VALUES = 2, 3
SHAPES = {MANAGER: (8, 10, {STATS: (16, "14d3e92e0"), VALUES: (16, "14d3fbcf0")})}      # MEASURED, data/script_state.json
COMFORT, LUCKY, GOLD, ARMOUR = 1747, 1404, 1357, 80
_fit: list = []
_said: set = set()


def level() -> str:
    """"" (off), "comfort" or "all"."""
    if not switches.on(SWITCH, other=True):
        return ""
    return "all" if switches.text(SWITCH).strip().lower() == "all" else "comfort"


def rows() -> list:
    """[(the stat's NetId, its number)]"""
    from . import menu_fill, rest
    me, how = rest.now(), level()
    if me is None or not how:
        return []
    out = [(COMFORT, float(me.comfort()))]
    if how == "all":
        luck = me.stats()
        out += [(LUCKY, float(luck.get(rest.LUCKY, 0.0))), (GOLD, float(luck.get(rest.GOLD, 0.0))), (ARMOUR, float(menu_fill.protection()))]
    return out


def with_parts(instances: list, panels) -> list:
    """The body's script instances with script 7 while the character window is open, else the same list. Where ALTA_MENUS=statlist has 7
    there already, its lists get longer. HOOK: ds/server.py, wire_instances. Never raises."""
    if not level() or "character" not in getattr(panels, "shown", ()):
        return instances
    try:
        from . import party_frame
        from .inventory import AssetRef, ListOf
        if not _fit:
            _fit.append(party_frame.differs(SHAPES))
        mine = rows()
        if _fit[0] or not mine or INSTANCE in {row[0] for row in instances}:
            return instances
        there = next((k for k, row in enumerate(instances) if row[1] == MANAGER), None)
        state = party_frame.shape_of(MANAGER) if there is None else instances[there][2]
        values = dict(state.get("var_values") or {}) if there is not None else {}
        stats, numbers = (list(getattr(values.get(m), "items", ())) for m in (STATS, VALUES))
        have = {a.netid for a in stats}
        mine = [row for row in mine if row[0] not in have]
        values[STATS] = ListOf(*stats, *(AssetRef(n) for n, _ in mine))
        values[VALUES] = ListOf(*numbers, *(v for _, v in mine))
        if there is not None:
            return [(n, net, dict(state, var_values=values)) if k == there else (n, net, st) for k, (n, net, st) in enumerate(instances)]
        return sorted([*instances, (INSTANCE, MANAGER, dict(state, branch_value=0, var_values=values))], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001 - asked at every send
        if str(ex) not in _said:
            _said.add(str(ex))
            log.error("[COMFORT] the number is left out: %s: %s", type(ex).__name__, ex)
        return instances
