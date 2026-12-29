"""What the game sends when the player does something with an item or a button of a window (22 December 2026).

Most clicks come as an event name (input_decode.USER_WIDGET_INPUT). The rest comes as a value: the window part of a game
script leaves through an exit, and the value of that exit goes to the server (Alta::FClientOnlyExitInput). Its type is
named by a 64-bit number, made from the type's name (READ, 148ee3bc0 and 141712ea0: FNV-1a over the capitals, each letter
as 4 bytes, top bit set). window_actions.json lists the types of all 251 exits of the game and of what is in them, read
from the game's own files (make_window_actions.py in emulator_out/swarm2/moving-items/tools).

The module works without that file: every such value is then of an unknown type, as before."""
from __future__ import annotations

import json
import logging
import os

log = logging.getLogger("ds.window_actions")
_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "window_actions.json")
TYPES: dict[str, tuple[str, list]] = {}              # number as 16 hex digits -> (name, members for input_decode._Reader)
_missed: set[str] = set()                            # files that could not be read, each told once


# STU_Command, which the list does not have: a command of the menu of a thing in the backpack comes back with it (item_menu.py). READ, the
# game's own type list; no recording has one yet.
COMMAND = ("STU_Command", [["TriggeringInput", "Asset()"], ["Visible", "bool"], ["Execute", "ActionProcedure()"], ["CanExecuteFunc", "Func"],
                           ["CanExecuteProcedure", "StateProcedure()"], ["Name", "Text()"], ["Generator", "StateProcedure()"],
                           ["Priority", "number"], ["CanBePrimary", "bool"], ["DismissTooltipOnExecute", "bool"]])


def type_key(name: str) -> str:
    """The number the game gives a type, as 16 hex digits."""
    h = 0xCBF29CE484222325
    for letter in name.upper():
        for b in ord(letter).to_bytes(4, "little"):
            h = (h ^ b) * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF
    return f"{h | 1 << 63:016x}"


def _member(name: str, kind: str, node: list) -> tuple:
    plain = {"number": ("float", None), "bool": ("bool", None), "entity": ("entity", None), "text": ("text", None),
             "node": ("struct", node), "typed": ("typed", None)}
    if "".join(kind.split()).startswith("Map<Asset"):      # MEASURED: the Challenges window's record, 24 December 2026;
        # the game's own text has line ends inside a map's type, hence the split.
        return name, "map", ("asset", None)                # a file's number as key; each value names its own type
    if kind == "Vector()":                                 # MEASURED: the four map clicks of run 20261223-145133
        return name, "struct", [("X", "float", None), ("Y", "float", None), ("Z", "float", None)]
    if kind in ("StateProcedure()", "ActionProcedure()"):  # READ Alta::FDSProcedure: the part's file, the state that defines it
        return name, "struct", [("Script", "asset", None), ("NodeId", "struct", node)]
    if kind == "Func":                                     # READ Alta::FDSFunc
        return name, "struct", [("EntityId", "int", 7), ("InstanceId", "int", 3), ("NodeIndex", "int", 6), ("PureFunctionIndex", "int", 6)]
    if kind == "Text()":                                   # READ Alta::FDSText
        return name, "struct", [("FileId", "text", None), ("StringKey", "text", None), ("IsFormattedString", "bool", None)]
    if kind == "Asset()" or kind.startswith("Asset<"):
        return name, "asset", None
    inner = kind.removeprefix("Array<").removesuffix(">") if kind.startswith("Array<") else ""
    if inner == "Asset" or inner.startswith("Asset<"):
        return name, "array", ("asset", None)
    if inner.startswith("Entity<") or inner == "Entity":
        return name, "array", ("entity", None)
    if kind.startswith("optional ") and kind[9:] in plain:
        return name, "optional", plain[kind[9:]]
    return (name, *plain.get(kind, ("opaque", None)))    # opaque: readable only when it was left as it is


def load(path: str = _FILE) -> int:
    """Read the list. -> how many types are known (0 when the file is missing or unreadable)."""
    from .input_decode import NODE_ID
    TYPES.clear()
    try:
        with open(path, encoding="utf-8") as f:
            data = {type_key(COMMAND[0]): COMMAND, **json.load(f)}
        TYPES.update({number: (name, [_member(m, kind, NODE_ID) for m, kind in members])
                      for number, (name, members) in data.items()})
    except (OSError, ValueError) as ex:
        TYPES.clear()
        if path not in _missed:                          # once: lookup() asks again at every click
            _missed.add(path)
            log.warning("[CLICKS] %s cannot be read (%s): right clicks, drags and window buttons that come as a value are not "
                        "understood. It is game data and not in Git: copy it from a full copy of the server", path, type(ex).__name__)
    return len(TYPES)


def lookup(number: str) -> tuple[str, list] | None:
    if not TYPES:
        load()
    return TYPES.get(number)


def exit_of(value: dict | None) -> tuple[str, int, int] | None:
    """(script asset, window part, exit) of an exit's value: ("DR_Component_ItemContainer", 5, 0) is a right click."""
    name = (value or {}).get("Name") or ""
    if not name.startswith("_+") or "+OutLink" not in name:
        return None
    _, asset, part, link = name.split("+")
    return asset, int(part.rsplit("Proxy", 1)[1]), int(link[len("OutLink"):])


def content(value: dict | None) -> tuple[str, dict] | None:
    """What an exit's value holds: its own type's name without STU_, and the members. ("ItemContainer_RequestMove", {...})"""
    inner = next(iter(((value or {}).get("Value") or {}).values()), None)
    if not isinstance(inner, dict) or "Name" not in inner:
        return None
    return inner["Name"].removeprefix("STU_"), inner.get("Value") or {}


def words(value: dict) -> str:
    """One line for the log. A text the player typed stays out of it: only how long it is."""
    def one(v) -> str:
        if isinstance(v, dict) and "Type" in v:
            return words(v)
        if isinstance(v, dict):
            return "{" + ", ".join(f"{k} {one(x)}" for k, x in v.items()) + "}"
        if isinstance(v, str):
            return f"a text of {len(v)} characters"
        return "none" if v is None else f"{v:g}" if isinstance(v, float) else str(v)
    where = exit_of(value)
    name = (value.get("Name") or value["Type"]).removeprefix("STU_")
    if where:
        name = "{} part {} exit {}".format(*where)
    members = value.get("Value")
    return name + (" " + one(members) if members else "")
