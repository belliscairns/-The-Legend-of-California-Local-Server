"""The man with a pistol crouches behind his cover: the word "crouch" of ALTA_BANDIT_TACTICS (swarm 13, 25 December 2026).
NOT SEEN, and its three clips were NEVER SENT to the game: only by its own name ("1" does not mean it), and not before a hidden run.
Needs the word "cover" (bandit_tactics.py) and ALTA_COVER.

READ, AGV_Biped_AI_Locomotion_Pistol: the state CrouchADS (Locomotion_Stance) has a standing clip and two for turning; only the pistol's
men have crouching clips that were measured. MEASURED in the game's files (emulator_out/swarm4/game-side/04/clips_pistol.txt): names,
lengths and numbers; the same skeleton and the same kind as the clips of the raised pistol, which are SEEN.
OURS: when. He goes down once he is behind his cover, turns there, and gets up to step out, to shoot when he is seen, and to leave. While
he reloads there he only stays down: no clip of reloading so was measured. SHARE, how high he is then: his eye for what hides him (so rocks
from 1 m on will do as well: MEASURED 7 instead of 2 of the 1,225 known ones, so it is trunks still) and the boxes the player's shots meet."""
from __future__ import annotations

import logging
import math

from . import hooks

log = logging.getLogger("ds.bandit_tactics")

WORD, ORDER, GUN, SHARE = "crouch", 55, "pistol", 0.66
_C = "/Game/Alta/Animations/AI/Pistol/CLP_CHAR_AI_Pistol_ADS_Crouch_"
IDS = {"Idle": 172892764088797, "Turn_Left_90": 120871510120517, "Turn_Right_90": 266144268132429}      # MEASURED


def _clip(name: str, seconds: float, turn: float = 0.0) -> dict:
    path = _C + name
    return {"clip": path + "." + path.rsplit("/", 1)[1], "seconds": seconds, **({"turn": turn} if turn else {})}


IDLE = _clip("Idle", 1.0)
LOW = {"aim": IDLE, "alert": IDLE}
for _side, _turn in (("Left", -90.0), ("Right", 90.0)):
    LOW["turn_" + _side.lower()] = LOW["alert_turn_" + _side.lower()] = _clip(f"Turn_{_side}_90", 1.3333, _turn)


def known() -> bool:
    """Every clip would go out under the number that was measured (a clip the game does not know crashes it)."""
    from . import people
    return all(people.clip_number(_C + name) == number for name, number in IDS.items())


def tall(tactics, mind) -> float:
    """The share of a standing man that has to be hidden, with his own size."""
    return mind.size * (SHARE if WORD in tactics.words and mind.gun == GUN else 1.0)


def lower(tactics, mind, legs) -> None:
    if WORD not in tactics.words or mind.gun != GUN or getattr(legs, "stood", None) is not None or not legs.still:
        return
    legs.stood, legs.moves = legs.moves, {**legs.moves, **LOW}
    legs.stand("aim")


def rise(legs) -> None:
    stood = getattr(legs, "stood", None)
    if stood is None:
        return
    legs.moves, legs.stood = stood, None
    if legs.doing in ("stand", "turn"):
        legs._stop()
    elif legs.doing == "act" and legs.acts and legs.acts[0][0] is IDLE:
        legs.acts = []
        legs._stop()


def down(thing) -> bool:
    return getattr(getattr(getattr(thing.entity, "stance", None), "stroll", None), "stood", None) is not None


def reloads(legs, seconds: float) -> bool:
    """He reloads where he crouches: he stays down for as long. False: he stands."""
    if getattr(legs, "stood", None) is None:
        return False
    many = max(1, math.ceil(seconds / IDLE["seconds"]))
    legs.act([(IDLE, seconds / many, 0.0)] * many)
    return True


def hang(tactics) -> bool:
    if not known():
        log.warning("[BANDIT] nobody crouches: a clip would not go out under its own number")
        return False

    def live(go, mind, *more):
        """Whoever has no cover any more, for whatever reason, does not stay down."""
        if getattr(mind.legs, "stood", None) is not None:
            row = tactics.states.get(mind.thing.number)
            if mind.phase != "fight" or row is None or row[0] is not mind or row[1].cover is None:
                rise(mind.legs)
        return go(mind, *more)

    def target(go, thing):
        got = go(thing)
        if got and got[1] and down(thing):
            return got[0], tuple((low * SHARE, high * SHARE, radius) for low, high, radius in got[1])
        return got
    hooks.on(tactics.them, "_live", "bandits._live").add(live, order=ORDER, name="crouch", kind="around", replace=True)
    hooks.on(tactics.combat, "_target_of", "combat._target_of").add(target, order=ORDER, name="crouch", kind="around", replace=True)
    return True
