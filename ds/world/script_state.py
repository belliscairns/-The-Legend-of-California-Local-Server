"""The shape of each DeclareScript's synced state, per sync mode.

A script instance's summary must match the script the client has loaded: the number of branch bits and
the type of its variables (an index into the script's own type store) differ per script and per sync
mode (0 Remote, 1 Viewed, 2 Simulated). When they do not match the client logs
"[DS sync-diag] summary-type-mismatch" and names the values it expected.

The shapes are game data, so they are not in Git. `emulator_out/ghidra/overnight/script_peek.py` reads
them once (read-only) from a running client and writes `alta-local-server/data/script_state.json`;
the server only reads that file. ALTA_SCRIPT_STATE overrides the path.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.script_state")

DEFAULT_PATH = Path(switches.text("ALTA_SCRIPT_STATE") or
                    Path(__file__).resolve().parents[2] / "data" / "script_state.json")
_cache: dict[str, dict] = {}


def load(path: str | os.PathLike | None = None) -> dict:
    """{script asset id as 16 hex digits: shape}; empty when the file is absent."""
    p = Path(path or DEFAULT_PATH)
    key = str(p)
    if key not in _cache:
        try:
            _cache[key] = json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError:
            _cache[key] = {}
    return _cache[key]


def state_for(asset_id: int, mode: int, path: str | os.PathLike | None = None) -> dict | None:
    """The summary shape encode_ds_payload takes for this script in this sync mode, or None when the
    script was never recorded."""
    shape = load(path).get(f"{asset_id:016x}")
    if not shape or not 0 <= mode < 3:
        return None
    type_id = shape["abbreviated"][mode]
    recorded = shape["types"].get(str(type_id), {}) if type_id >= 0 else {}
    members = recorded.get("members", 0)
    kinds = member_kinds(recorded)
    if mode == 2 and type_id >= 0 and shape.get("sim_var_mask"):
        # In Simulated mode a script with this mask has its variables read for the set bits only
        # (SEEN: sending all 22 of the player body's left a stray bit and crashed the client).
        mask = int(shape["sim_var_mask"][1], 16)
        members = bin(mask).count("1")
        kinds = [k for i, k in enumerate(kinds) if mask >> i & 1]
    out = {"branch_bits": shape["branch_bits"][mode], "branch_value": 0,
           "var_type": type_id, "var_members": members}
    start = start_values(asset_id, mode) if kinds and path is None else {}
    if start:
        out["start_values"] = start
    return dict(out, var_kinds=kinds) if kinds else out


# What the game's own files say about each script's variables (emulator_out/swarm2/start-values/make_script_values.py):
# their names in wire order per sync mode, and the start values that are not 0. A variable the server leaves out is 0 in
# the game, not its start value, so these have to be sent (SEEN: the first backpack slot counted as "being dragged",
# because a slot number that starts at -1 = none was 0). ALTA_START_VALUES=0 leaves them out.
VALUES_PATH = DEFAULT_PATH.parent / "script_values.json"


def _variables(asset_id: int, mode: int) -> dict:
    modes = load(VALUES_PATH).get(f"{asset_id:016x}", {}).get("modes") or []
    return (modes[mode] if 0 <= mode < len(modes) else None) or {}


def start_values(asset_id: int, mode: int) -> dict:
    """{member number: value} of the script's variables that do not start at 0."""
    if not switches.on("ALTA_START_VALUES", True, other=True, empty=True):
        return {}
    return {int(member): value for member, value in _variables(asset_id, mode).get("start", {}).items()}


def variable_names(asset_id: int, mode: int) -> list:
    """The names of the script's variables in the order of their member numbers; [] when they are not known."""
    return _variables(asset_id, mode).get("names", [])


BOOL_KIND, NUMBER_KIND, STRUCT_KIND, TEXT_KIND = "14d447728", "14d447968", "14d394fa0", "14d447aa8"


def member_kinds(recorded: dict) -> list:
    """[(bytes, kind)] of a recorded variables type, one per member; [] when the kinds were not recorded."""
    rows = recorded.get("kinds") or []
    if not rows or len(rows) != recorded.get("members"):
        return []
    ends = [row[0] for row in rows[1:]] + [recorded["size"]]
    return [(end - at, kind) for (at, kind), end in zip(rows, ends)]


def fitting_values(state: dict, script=None) -> dict | None:
    """The state's variable values without those that do not fit the recorded kind of their member. A value of the
    wrong kind makes the game misread every bit after it and crash (SEEN 22 December 2026, run 021742: a link
    written to a list variable), so it is left out and named in the log."""
    values, kinds = state.get("var_values"), state.get("var_kinds") or []
    if state.get("start_values"):
        values = {**state["start_values"], **(values or {})}
    if not values or not kinds:
        return values
    out = {}
    for member, value in values.items():
        size, kind = kinds[member] if 0 <= member < len(kinds) else (0, "outside the type")
        if isinstance(value, bool):
            fits = kind == BOOL_KIND
        elif isinstance(value, (int, float)):
            fits = kind == NUMBER_KIND
        elif type(value).__name__ == "Text" or kind == TEXT_KIND:
            fits = type(value).__name__ == "Text" and kind == TEXT_KIND
        elif type(value).__name__ == "Chaser":
            fits = kind == STRUCT_KIND and size == 16
        elif type(value).__name__ == "NodeHandle":
            fits = kind == STRUCT_KIND and 12 <= size <= 16     # 16: padding before an 8-byte member
        else:
            fits = 0 <= member < len(kinds)
        if fits:
            out[member] = value
        else:
            log.error("script %s: variable %d is %d bytes of kind %s, a %s does not fit: value NOT sent", script, member,
                      size, kind, type(value).__name__)
    return out
