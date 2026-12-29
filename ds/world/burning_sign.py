"""The sign "Burning" on the HUD, with its 3 seconds, while the player stands in flames or burns on (throwing.py). Switch:
ALTA_BURNING_SIGN=1, with ALTA_BUFFS. Off: nothing is sent, also with ALTA_BUFFS=1.

READ all_DCR.txt: a fire bomb gives DCR_Buff_Molotov_DoT_Base and its kinds (3 s, picture T_BuffMolotovDoT_icon_New). The form is that of the
other signs, SEEN; this recipe was NEVER SENT: a hidden run comes first. The stronger bombs have recipes of their own with the same
picture: the base stands for all (OURS). The sound of burning (READ DR_BuffScript_Burning, AAE_VO_Player_PainBurning) needs ALTA_SOUNDS."""
from __future__ import annotations

from .. import switches

SWITCH, NAME, SECONDS = "ALTA_BURNING_SIGN", "burning", 3.0
ROW = (NAME, "Weapons/Molotov/DCR_Buff_Molotov_DoT_Base", "85ce71bfa177884a9cda43b373984f30", SECONDS, "Burning")


def joined(server) -> None:
    """HOOK ds/server.py, by name, after "buffs" and "rest": one more row at the end of the table, so that the copies of the
    others keep their numbers (as rest.py does it)."""
    if not switches.on(SWITCH):
        return
    from . import buffs
    buffs.SIGNS.setdefault(NAME, ROW)
    buffs.ORDER = tuple(buffs.SIGNS)
    if buffs._now is not None:
        buffs._now.words = buffs._now.words | {NAME}


def burns(world, seconds: float) -> None:
    """HOOK throwing._scorch: the player lost health to flames, and burns for so long still."""
    if not switches.on(SWITCH) or world.health.current <= 0:
        return
    from . import buffs, sound
    if buffs._now is not None and NAME in buffs._now.words:
        if NAME not in buffs._now.given:                 # it begins: one cry, not four a second
            sound.play(world, "AAE_VO_Player_PainBurning")
        buffs.give(NAME, max(0.1, seconds))
