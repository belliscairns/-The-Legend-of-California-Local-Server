"""The character's look: which head, skin tone and hair the player's body is built from.

The body script (NetId 976) holds the look in its variable 1, LookSettings, a value of the game's declared struct
STU_PlayerLookSettings (eight assets). The visible parts of the body come from it: state 107 takes its mesh object from
the Head's MMO, the skin materials from SkinTone, and IsMale from the Head's Female flag (READ, rt_exprs.py on the
saved dump of 976). With no look sent the game builds the body and the first-person arms from the bare SK_Player
only (SEEN 22 December 2026, run 015655: both mesh components exist and are visible, nothing is drawn).

Where the look comes from: the client sends the player's own choice in ServerBegunPlay (session JSON, LookSettings).
A direct join sends an empty one, so a default is used. So does every join by "Enter World" (READ, DR_MainMenu): only the
join right after Character Create brings the look, and kept_look.py keeps it for the others.

Wire form (READ 149e939e0, 149e94cc0, 148b06090): see producer.StructValue. The struct type is in the
game's global type store (store 1), and its number there is its place in that list (READ 149e7ba80, 1420c5590). The
number and the order of the members are recorded from a running game by overnight/look_type_record.py in
data/look_type.json: {"type_id": n, "store": 1, "members": ["Head", ...]}. Without that file nothing is sent."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .. import switches

BODY_SCRIPT = 976
LOOK_VARIABLE = 1                  # LookSettings: member 1 in every sync mode (READ, vars_hud_sprint_stat_body.txt)
IS_MALE_VARIABLE = 18              # IsMale, sync mode 2 only (READ, a2bodymesh/NOTES.md). Not sent = female: the game built
                                   # the female parts and dropped the male head (SEEN, client log of run 022310)
MALE_BIT = 148                     # 976 Condition 88 on IsMale: 1 = male hit volumes and pose graph (READ)
WEAPON_MANAGER, FEMALE_ARMS_BIT = 225, 61   # 225 Condition 44: 1 = the female first-person arms (READ)
TYPE_FILE = Path(__file__).resolve().parents[2] / "data" / "look_type.json"
_UI = "/Game/Alta/UI/Widgets/Character/"
# 976 Conditions 101, 103, 105 (branch bits): 1 = the hair / moustache / beard mesh is made. Each tests whether the
# chosen asset has a mesh object (READ, e4playerinit/body_exprs.txt); the "None" choices have none.
PART_BITS = {"Hair": 159, "FacialHair_Mustache": 160, "FacialHair_Beard": 161}


def _asset(path: str) -> str:
    return path + "." + path.rsplit("/", 1)[1]


# A complete look, as character creation sends it. The head needs the skin tone: its mesh object has one material set
# per tone, and with a head alone the body was drawn without a head (SEEN, run 021954).
DEFAULT_LOOK = {
    "Head": _asset(_UI + "Heads/STUI_CharacterHead_Cody"),
    "SkinTone": _asset(_UI + "SkinTones/STUI_CharacterSkinTone_3"),
    "Hair": _asset(_UI + "Hair/STUI_CharacterHair_Short_BrushedBack_01"),
    "HairColor": _asset("/Game/Alta/Characters/MaterialLibrary/HairLooks/STUI_HairLook_Brown_Dark"),
    "Gender": _asset("/Game/Alta/Gameplay/Core/BaseCharacter/STUI_GenderLook_Male"),
    "FacialHair_Beard": _asset(_UI + "Hair/Facial_Hair/Beard/STUI_CharacterFacialHair_Beard_None"),
    "FacialHair_Mustache": _asset(_UI + "Hair/Facial_Hair/Mustache/STUI_CharacterFacialHair_Mustache_None"),
}


def load_type(path=None) -> dict | None:
    try:
        shape = json.loads(Path(path or TYPE_FILE).read_text(encoding="utf-8"))
        return shape if isinstance(shape["type_id"], int) and "Head" in shape["members"] else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def look_from_session(session) -> dict:
    """{"Head": asset path, ...} from the session JSON text of ServerBegunPlay; {} when no look was chosen."""
    try:
        data = json.loads(session or "")["Data"]["LookSettings"]["Value"]["Data"]
    except (ValueError, KeyError, TypeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, str) and v.startswith("/Game/")}


def is_female(look: dict) -> bool:
    return "Female" in look.get("Gender", "")


def look_value(look: dict, name_to_netid, path=None):
    """The StructValue for LookSettings, or None when it cannot be written (type not recorded, Head unknown)."""
    from .producer import StructValue
    shape = load_type(path)
    if shape is None:
        return None
    look = look if look.get("Head") else DEFAULT_LOOK
    assets = {}
    for index, name in enumerate(shape["members"]):
        netid = name_to_netid(look[name]) if look.get(name) else None
        if netid is not None:
            assets[index] = netid
    if shape["members"].index("Head") not in assets:
        return None
    return StructValue(shape["type_id"], len(shape["members"]), assets, store=shape.get("store", 1))


def _shared_pose() -> bool:
    return switches.on("ALTA_SHARED_POSE")


def with_pose(netid: int, state: dict, sent: bool) -> dict | None:
    """The body's root state with the hit boxes on the body's own animation graph (`sent`: the game then shows the
    pose the server sends) or on the other one (the game's own animation); None for the other scripts."""
    is_male = (state.get("var_values") or {}).get(IS_MALE_VARIABLE)
    if netid != BODY_SCRIPT or is_male is None:
        return None
    branch = state.get("branch_value", 0) & ~(1 << MALE_BIT)
    return dict(state, branch_value=branch | (1 << MALE_BIT if bool(is_male) == bool(sent) else 0))


def adjust(netid: int, state: dict, look: dict, name_to_netid, path=None, mode: int = 2) -> dict:
    """The starting state of one of the body's scripts with the look in it; unchanged when there is none to send."""
    if netid not in (BODY_SCRIPT, WEAPON_MANAGER):
        return state
    value = look_value(look, name_to_netid, path)
    if value is None:
        return state
    branch = state.get("branch_value", 0)
    if netid == WEAPON_MANAGER:
        return dict(state, branch_value=branch | 1 << FEMALE_ARMS_BIT) if is_female(look) else state
    look = look if look.get("Head") else DEFAULT_LOOK
    # The body moves by itself only when its hit boxes use the OTHER animation set. With the same set the game poses
    # the body from the simulation's own animation (READ, e5predictanim/NOTES.md B1), which nothing drives yet: the
    # body then stands with its arms out (SEEN, run 022604). ALTA_SHARED_POSE=1 gives the game's own pairing.
    male_volumes = is_female(look) if mode == 2 and not _shared_pose() else not is_female(look)
    branch = branch | 1 << MALE_BIT if male_volumes else branch & ~(1 << MALE_BIT)
    for part, bit in PART_BITS.items():
        if look.get(part) and "_None" not in look[part] and name_to_netid(look[part]) is not None:
            branch |= 1 << bit
    values = {**(state.get("var_values") or {}), LOOK_VARIABLE: value}
    if mode == 2:
        values[IS_MALE_VARIABLE] = not is_female(look)
    return dict(state, branch_value=branch, var_values=values)
