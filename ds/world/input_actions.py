"""Names for the bits in a player's input command.

Each bit in FPlayerSimulationInput.Buttons is one input action: bit N is entry N of the game's input action list
(Alta::FInputActionBitMap, filled at begin play from the asset /Game/Alta/Singletons/AltaInputActions; READ in the
game's code, emulator_out/ghidra/out/step6/q5command/NOTES.md). The table of names is game data, so it is kept in a
data file next to this module (input_actions.json: {"actions": {"<bit>": "<name>"}, "keys": {"<name>": "<key>"}})
and this module works without it: an unknown bit is shown as "bit N".

Throttle (SEEN, runs 202357 and 203234): ThrottleX +127 is full forward; W with a strafe key gave x +89, y -89.
"""
import json
import os

_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "input_actions.json")
ACTIONS: dict[int, str] = {}
KEYS: dict[str, str] = {}


def load(path: str = _FILE) -> int:
    """Read the name table. Returns how many bits have a name (0 when the file is missing or unreadable)."""
    ACTIONS.clear()
    KEYS.clear()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return 0
    ACTIONS.update({int(bit): str(name) for bit, name in (data.get("actions") or {}).items()})
    KEYS.update({str(name): str(key) for name, key in (data.get("keys") or {}).items()})
    return len(ACTIONS)


def action_name(bit: int) -> str:
    """'MoveForward' for a named bit, 'bit 17' otherwise."""
    name = ACTIONS.get(bit)
    return name[3:] if name and name.startswith("IA_") else (name or f"bit {bit}")


def held_names(bits: list[int]) -> list[str]:
    return [action_name(b) for b in bits]


def throttle_words(x: int, y: int, z: int = 0) -> str:
    """'forward', 'back and left', ... or '' when the player is not moving. X is forward, Y is sideways."""
    parts = []
    if x:
        parts.append("forward" if x > 0 else "back")
    if y:
        parts.append(_SIDE_POSITIVE if y > 0 else _SIDE_NEGATIVE)
    if z:
        parts.append("up" if z > 0 else "down")
    return " and ".join(parts)


# Which strafe direction a positive ThrottleY means. Set from a run where a known key was held (see the notes).
_SIDE_POSITIVE, _SIDE_NEGATIVE = "right", "left"

load()
