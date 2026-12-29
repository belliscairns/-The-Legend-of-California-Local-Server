"""What the player's own settings say, as the game tells it by itself (ALTA_TUTORIAL_SETTING=1, off without it).

The game sends its script settings with ServerPlayerWorldReady (call 131, at every join) and with
ServerSetDeclareScriptSettings (call 142; INFERRED: when one is changed). Each is a list of {asset number, kind, number,
yes or no, enum}. The wire form is the one of ds/unreal/rpc_table.py (INFERRED there; a message that does not add up is
left alone here). The asset number is INFERRED to be the one the server uses for every other asset (producer.ds_asset_id).

Used: DSS_ShowTutorial. READ DR_TutorialTips (state 0): with it off no tip is counted and no box is shown. Here the same
switch as /tip off is turned. "Yes" turns the tips on again only when it was this setting that turned them off: what the
player said with /tip off stays. UNKNOWN: whether the game also lists a setting that was never changed. So a join whose list
does not have it counts as "not changed", which is on (the box is there for a player who touched nothing, SEEN).

Only reads what the game sends; sends nothing. HOOKS: ds/server.py _drive_actor_channel (heard), _join_windows (joined);
tutorial.py state and restore (by_setting)."""
from __future__ import annotations

import logging
import struct

from .. import switches
from ..unreal.bitio import BitReader

log = logging.getLogger("ds.client_settings")

SWITCH = "ALTA_TUTORIAL_SETTING"
SHOW_TUTORIAL = "/Game/Alta/Gameplay/Settings/Script/DSS_ShowTutorial.DSS_ShowTutorial"
AT_JOIN, CHANGED = "ServerPlayerWorldReady", "ServerSetDeclareScriptSettings"
MOST = 1_000                                             # OURS: more settings than that is not a list of settings
BOOL = 1


def enabled() -> bool:
    return switches.on("ALTA_TUTORIAL_SETTING")


def read(params: bytes, bits: int) -> dict:
    """{asset number: (kind, number, yes or no, enum)}. ValueError when the message is not of this form."""
    if not bits:
        return {}
    r, out = BitReader(params, bits), {}
    try:
        if r.read_bit():
            count = r.read_bits(16)
            if count > MOST:
                raise ValueError(f"{count} settings")
            for _ in range(count):
                asset = r.read_bits(32) | (r.read_bits(32) << 32)
                kind = r.read_bits(2)
                number = struct.unpack("<f", struct.pack("<I", r.read_bits(32)))[0]
                yes = bool(r.read_bit())
                out[asset] = kind, number, yes, r.read_bits(32) | (r.read_bits(32) << 32)
    except EOFError:
        raise ValueError("it ends too early") from None
    if r.bits_left:
        raise ValueError(f"{r.bits_left} bits left over")
    return out


def show_tutorial(settings: dict) -> bool | None:
    """None: the game did not say."""
    from .producer import ds_asset_id
    row = settings.get(ds_asset_id(SHOW_TUTORIAL))
    return row[2] if row is not None and row[0] == BOOL else None


def heard(server, call) -> None:
    """HOOK: every call of the game on the controller. Never raises."""
    if call.name not in (AT_JOIN, CHANGED) or not enabled():
        return
    try:
        settings = read(call.params, call.param_bits)
    except Exception as ex:  # noqa: BLE001 - then the server goes on as without this
        log.warning("[SETTINGS] %s could not be read (%d bits): %s; nothing is changed", call.name, call.param_bits, ex)
        if call.name == AT_JOIN:
            server.told_settings = None
        return
    shown = show_tutorial(settings)
    log.info("[SETTINGS] %s: %d settings, show the tutorial: %s", call.name, len(settings),
             {None: "not in the list", True: "yes", False: "no"}[shown])
    if call.name == AT_JOIN:
        server.told_settings = shown, True               # the tutorial of this join is made later: joined()
    elif shown is not None:
        server.told_settings = shown, False
        apply(server)


def apply(server) -> None:
    tips, told = getattr(server, "tutorial", None), getattr(server, "told_settings", None)
    if tips is None or told is None:
        return
    shown, at_join = told
    if shown is False:
        if tips.on:
            tips.on, tips.by_setting = False, True
            log.info("[SETTINGS] the player's setting switches the tips off")
    elif getattr(tips, "by_setting", False) and (shown or at_join):
        if not tips.on:
            tips.on = True
            log.info("[SETTINGS] the player's setting switches the tips on again")
        tips.by_setting = False


def joined(server) -> None:
    """Once for each join, after the tutorial was made and has what was saved."""
    if enabled():
        apply(server)
