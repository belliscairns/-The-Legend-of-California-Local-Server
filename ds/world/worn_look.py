"""Worn clothing drawn on the player's body (23 December 2026). SEEN in the character window: runs 20261224-020536, 020910, 021531.

Switch: ALTA_WORN_LOOK=1 (default off). With it off `with_worn` gives back the very list it was given: no byte of
any message changes. It needs ALTA_EQUIPMENT=1 (equipment.py keeps what is worn); without that there is nothing
to draw and the list is unchanged too.
  ALTA_WORN_LOOK=1          one copy of script 458 on the body for each worn piece that has a mesh number
  ALTA_WORN_LOOK=tags       the same, and the piece's colour tags (a list of assets) where it has any
  ALTA_WORN_LOOK_BRANCH=3   the copy's branch bits as a hex number (default 3), for experiments

READ (emulator_out/swarm4/game-side/reader/out/DR_Component_Clothing.txt, DR_Equipable_Clothing.txt;
project-status/swarm-findings/game-side-2026-12-22/09-clothing-and-equipment.md):
  - A garment is an item with root script 216. That makes script 832 (DR_Component_Clothing) on the item, and
    832 state 2 runs its part RootScript_MMOApplier ON THE WEARER'S BODY, once for each worn garment.
  - That part has the number 458 in the game's dictionary (MEASURED: the hash of its path is record 458 of
    data/Alta.adic; the script reader prints "NetId none" for it). Its layout is recorded in data/script_state.json:
    type 18, 4 members, 2 branch bits (MEASURED).
  - 458, Simulated: member 0 Tags (list of assets), 1 MMO1P (asset), 2 MMO3P (asset), 3 item (entity).
    Bit 0 is the link to its maker, bit 1 the condition "the body has a mesh scene and the garment a mesh object".
    State 4 hangs the mesh object on `Self().I3PVisuals.Data.BodyScene`, the first-person one as its mimic.
  - The body (976) hangs its own head, hair and underwear on with the same kind of state (SEEN), and a part of a
    script runs without the script that made it (SEEN with 450, the gun in the hand, run 160622).
  - First person: only shirts, coats and gloves have a first-person mesh object.
INFERRED: that 458 alone, without the item entity in member 3, shows the garment. The part works its variables out
  from the item (states 1 to 3); if the game does that again with an empty member 3 the garment is gone as a whole.
  One run shows it. Should it not show, the missing form is the garment's own entity with scripts 216, 832 (bits 0
  and 1, member 7 = the mesh object), 160, 66 and 82, named in member 3; nothing on the server makes that entity.
MEASURED: 31 of the 40 pieces have a number for their mesh object (data/equipment.json "mesh_3p_number"); the other
  9 (most of the Legion Sangre set, both hide coats, the fishing and the mining hat) have none and are not drawn.

How it reaches the game: ds/server.py builds the list of the body's script instances at the join and again at
every change. Three lines there (the note has them) call `without_worn` before the weapon in the hand takes its
number and `with_worn` last of all. A piece that is put on gets a new copy number; a piece taken off is left out
of the next list, which ends its copy (READ 148b07e50; SEEN with 450).
"""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.worn_look")

APPLIER, MEMBERS, TYPE = 458, 4, 18                      # RootScript_MMOApplier and its recorded layout (MEASURED)
TAGS, MMO_1P, MMO_3P, ITEM = 0, 1, 2, 3                  # Simulated member numbers (READ)
BRANCH = 3                                               # bit 0: made by its maker; bit 1: body scene and mesh are there
FIRST_INSTANCE = 7400                                    # above every other copy on the body (tips: 2000 and up)
SLOTS = ("pants", "boots", "shirt", "gloves", "coat", "hat")      # from the skin outwards (OURS: the order of the copies)

_numbers: dict[str, tuple] = {}                          # slot -> (entity, key, copy number)
_next = [FIRST_INSTANCE]
_said: set = set()


def mode() -> str:
    """"" (off), "1" or "tags"."""
    word = switches.text("ALTA_WORN_LOOK", "0").strip().lower()
    return "" if word in ("", "0", "off", "no", "false") else "tags" if word == "tags" else "1"


def _once(line: str, *args) -> None:
    if line % args not in _said:
        _said.add(line % args)
        log.warning(line, *args)


def _shape() -> dict | None:
    """The recorded layout of 458 in Simulated form, None when it is not the one this module was written for."""
    try:
        from .weapons import recorded
        shape = recorded(APPLIER)
    except Exception as ex:  # noqa: BLE001 - no dictionary, no file
        _once("[WORN] the layout of script %d cannot be read (%s): nothing is drawn", APPLIER, ex)
        return None
    if not shape or shape.get("var_members") != MEMBERS or shape.get("var_type") != TYPE or shape.get("branch_bits") != 2:
        _once("[WORN] script %d has no recorded layout of %d members: nothing is drawn", APPLIER, MEMBERS)
        return None
    return shape


def _is_asset(number) -> bool:
    """A number of the game's dictionary that stands for an asset (not for a word)."""
    from . import sim
    if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
        return False
    records = sim.ADIC_RECORDS
    return not records or (number < len(records) and not isinstance(records[number], str))


def plan(worn) -> list[dict]:
    """What would be drawn, piece by piece, from the skin outwards: [{"slot", "entity", "item", "mesh_3p", "mesh_1p",
    "tags", "why_not"}]. `mesh_3p` is the mesh object's number, None with `why_not` set when the piece cannot be
    drawn. Sends nothing and does not ask the switch."""
    rows = []
    for slot in SLOTS:
        pair = worn.worn.get(slot)
        if pair is None:
            continue
        entity, key = pair
        item = worn.items.get(key, {})
        third, first = item.get("mesh_3p_number"), item.get("mesh_1p_number")
        tags = [n for n in item.get("mesh_tag_numbers") or () if _is_asset(n)]
        row = {"slot": slot, "entity": entity, "item": key, "mesh_3p": third if _is_asset(third) else None,
               "mesh_1p": first if _is_asset(first) else None,
               "tags": tags if len(tags) == len(item.get("mesh_tags") or ()) else [], "why_not": ""}
        if row["mesh_3p"] is None:
            row["why_not"] = (f"its mesh object {item.get('mesh_3p')} has no number in the game's dictionary"
                              if item.get("mesh_3p") else "it has no mesh object in the game's files")
        rows.append(row)
    return rows


def _ours(row) -> bool:
    """A copy this module added: script 458 with one of our numbers. A 458 that came from anywhere else is left alone."""
    return row[1] == APPLIER and row[0] >= FIRST_INSTANCE


def without_worn(instances: list) -> list:
    """The body's script instances without the copies this module added. The same list when there are none.
    HOOK: ds/server.py, before the weapon in the hand takes "the highest number plus one"."""
    if not any(_ours(row) for row in instances):
        return instances
    return [row for row in instances if not _ours(row)]


def with_worn(instances: list, entity: int = 0, worn=None) -> list:
    """The body's script instances [(number, script, state)] with one copy of script 458 for each worn piece, last
    in the list. The same list while the switch is off, nothing is worn or equipment is off. Never raises.
    HOOK: ds/server.py, last of all that change the list. `worn`: equipment.Equipment; None: the one of this join."""
    how = mode()
    if not how:
        return instances
    try:
        if worn is None:
            from . import equipment
            worn = equipment.now()
        others = without_worn(instances)
        if worn is None:
            return others
        shape = _shape()
        if shape is None:
            return others
        return others + _copies(worn, shape, how)
    except Exception as ex:  # noqa: BLE001 - the body comes first
        log.error("[WORN] the worn pieces could not be written: %s: %s", type(ex).__name__, ex)
        return without_worn(instances)


def _copies(worn, shape: dict, how: str) -> list:
    from .inventory import AssetRef, ListOf
    branch = int(switches.text("ALTA_WORN_LOOK_BRANCH") or f"{BRANCH:x}", 16) & ((1 << shape["branch_bits"]) - 1)
    rows, here = [], set()
    from . import clothing_look                          # ALTA_CLOTHING_MESHES: the same rows when it is off
    for row in clothing_look.fill(plan(worn), worn):
        slot = row["slot"]
        if row["mesh_3p"] is None:
            _once("[WORN] %s is not drawn: %s", row["item"], row["why_not"])
            continue
        here.add(slot)
        had = _numbers.get(slot)
        if had is None or had[:2] != (row["entity"], row["item"]):
            _numbers[slot] = had = (row["entity"], row["item"], _next[0])      # put on: a new copy number
            _next[0] += 1
            log.info("[WORN] %s is drawn on the body: copy %d of script %d, mesh object %d%s", row["item"], had[2],
                     APPLIER, row["mesh_3p"], f" and {row['mesh_1p']} in first person" if row["mesh_1p"] else "")
        values = {MMO_3P: AssetRef(row["mesh_3p"])}
        if row["mesh_1p"] is not None:
            values[MMO_1P] = AssetRef(row["mesh_1p"])
        if how == "tags" and row["tags"]:
            values[TAGS] = ListOf(*(AssetRef(n) for n in row["tags"]))
        rows.append((had[2], APPLIER, dict(shape, branch_value=branch, var_values=values)))
    for slot in [s for s in _numbers if s not in here]:
        log.info("[WORN] %s is no longer drawn", _numbers.pop(slot)[1])
    return sorted(rows, key=lambda r: r[0])              # copy numbers go up in the list


def answer(worn) -> str:
    """A line for the chat: what is drawn and what is not, and why."""
    from . import clothing_look                          # ALTA_CLOTHING_MESHES: the same rows when it is off
    rows = clothing_look.fill(plan(worn), worn, send=False)
    if not rows:
        return "You wear no clothing."
    drawn = [r["item"] for r in rows if r["mesh_3p"] is not None]
    left = [r["item"] for r in rows if r["mesh_3p"] is None]
    state = "sent to the game" if mode() else "not sent: ALTA_WORN_LOOK=1 draws them"
    return (f"On the body ({state}): {', '.join(drawn) or 'nothing'}."
            + (f" No mesh number, not drawn: {', '.join(left)}." if left else ""))


def reset() -> None:
    """Forgets which copy stands for which piece (tests)."""
    _numbers.clear()
    _said.clear()
    _next[0] = FIRST_INSTANCE
