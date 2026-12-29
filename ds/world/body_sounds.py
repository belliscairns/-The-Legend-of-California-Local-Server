"""The scripts on the player's body that make its own sounds. Each behind its own switch, all off without them.

ALTA_FOOTSTEPS=1     script 35, DR_Footsteps: running, sprinting, walking, crouching, jumping, landing, sliding, climbing, by the ground.
ALTA_PLAYER_AUDIO=1  script 1410, DR_PlayerAudio, and 142, DR_Component_UnitAudio: rain, thunder, wind, dust and snow round the player,
                     the height above the ground, under water, and which voice (man or woman) and side the player has.
ALTA_MUSIC=1         script 298, DR_PlayerMusic: the game's music.

WHY THE STEPS WERE SILENT (READ DR_Footsteps.txt, DR_CharacterMover.txt). The steps are no part of the animation: script 35 counts them
itself (run 0.4 s, sprint 0.32 s) and asks what ground is under the feet. In the original the mover (12) starts it in state 52. That
is the server's part, and this server never sent 35. And 35 asks "is this player alive" (IDeath.WhileAlive), which only script 45
answers: death.py, ALTA_LIFE_SCRIPT=1 with ALTA_DOWNED=1. Without 45 the steps are left out with a line in the log.

Bits (the rule of npcs.md: 1 for a Condition that is true, 0 for a part that only the game runs, those start by themselves):
35 bit 30 = "it is a player"; 1410 bit 2 = "it is a woman"; 298 bit 0 = "music is on".
HOOKS: ds/server.py, body_scripts() where the list is put together and live_state() in state_now, as join_fade.py."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.body_sounds")

STEPS, AUDIO, UNIT, MUSIC, LIFE = 35, 1410, 142, 298, 45
# script: (variables, branch bits) as recorded in data/script_state.json, Simulated
LAYOUT = {STEPS: (11, 33), AUDIO: (1, 7), UNIT: (0, 1), MUSIC: (13, 13)}
IS_PLAYER, IS_WOMAN, MUSIC_ON = 1 << 30, 1 << 2, 1 << 0
MUSIC_ENABLED = 10                                   # 298's variable


def _on(name: str) -> bool:
    return switches.on(name)


def wanted() -> dict[int, int]:
    """{script: its branch bits} as the switches say now."""
    out = {}
    if _on("ALTA_FOOTSTEPS"):
        out[STEPS] = IS_PLAYER
    if _on("ALTA_PLAYER_AUDIO"):
        out[AUDIO] = out[UNIT] = 0
    if _on("ALTA_MUSIC"):
        out[MUSIC] = MUSIC_ON
    return out


def body_scripts(extra: str, woman: bool = False) -> str:
    """The body's script list with these at its end, so that the numbers of the others stay. One that is in it already is not
    added again; one whose recorded layout is another is left out."""
    if not extra:
        return extra
    from . import producer, script_state, sim
    there = {x.partition(":")[0].strip() for x in extra.split(",")}
    for number, bits in wanted().items():
        if str(number) in there:
            continue
        if number == STEPS and str(LIFE) not in there:
            log.warning("[SOUND] no footsteps: they need script 45 (ALTA_LIFE_SCRIPT=1 and ALTA_DOWNED=1)")
            continue
        asset = sim.asset_of(number)
        shape = script_state.state_for(asset, producer.DS_SYNC_SIMULATED) if asset is not None else None
        if not shape or (shape.get("var_members"), shape.get("branch_bits")) != LAYOUT[number]:
            log.warning("[SOUND] script %d has another layout: it is left out", number)
            continue
        extra = f"{extra},{number}:{bits | (IS_WOMAN if number == AUDIO and woman else 0):x}"
    return extra


def live_state(netid: int, state: dict) -> dict:
    """298 with its music switched on; every other script as it was."""
    if netid != MUSIC or not state or state.get("var_members") != LAYOUT[MUSIC][0]:
        return state
    return dict(state, var_values={**(state.get("var_values") or {}), MUSIC_ENABLED: True})
