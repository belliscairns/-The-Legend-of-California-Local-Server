"""One sees that a blow landed (26 December 2026). NOT SEEN in the game: tested offline only. No new form.

  ALTA_BLOW_SHOWS=1     off without it. Needs ALTA_BLOWS=1; for the blood ALTA_TRACER with "impact"

The owner's bug 22 of 26 December: "attacking some npcs with like an axe seems to not actually hit them with the animation its weird but it
does damage and kill them". CAUSE (the session's log, seven blows): each hit was counted at the right moment of the swing, but nothing at the
one who was hit showed it. An axe does not stagger (READ: DoNotStagger, stagger.py), so he stood there as before; the small jerk
that the game lays over his pose instead ("Flinch") was never sent by this server; and only a bullet made blood.
Now, where the blow meets the body:
  blood     the same effect and helper as a bullet in a body (tracer.py, NS_Blood_Entry: SEEN form)
  a jerk    OURS, in place of the game's small one: his light clip of being hit, cut to JERK seconds. It is no stagger: he is
            not kept from shooting, no immunity begins, and one who is already busy (staggering, reloading, dead) is left alone"""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.combat")

SWITCH = "ALTA_BLOW_SHOWS"
JERK = 0.6                                   # OURS: seconds of his light clip
CHEST = 115.0                                # OURS: nearer to this height than to the look's own
LOW, HIGH = 40.0, 170.0                      # OURS: units above his feet between which a blow meets him
SKIN = 25.0                                  # OURS: from the middle of the body to where the blood comes out


def on() -> bool:
    return switches.on(SWITCH)


def spot(combat, thing, ahead) -> tuple:
    """Where the blow meets the body: before the middle of him, on the height the player looks at."""
    eye, foot = combat.eye(), thing.place
    far = math.dist(eye[:2], foot[:2])
    flat = math.hypot(ahead[0], ahead[1]) or 1.0
    up = eye[2] + ahead[2] / flat * far - foot[2]
    up = max(LOW, min(HIGH, (up + CHEST) / 2))
    back = min(SKIN, far) / (far or 1.0)
    return foot[0] + (eye[0] - foot[0]) * back, foot[1] + (eye[1] - foot[1]) * back, foot[2] + up


def hit(combat, how: str, number: int, thing, ahead) -> None:
    """combat.blow: this one was hurt by a blow just now. Never raises."""
    if not on() or thing is None:
        return
    try:
        from . import tracer
        if "impact" in tracer.parts():
            if getattr(combat, "tracer", None) is None:
                combat.tracer = tracer.Tracer(combat)
            combat.tracer.burst(spot(combat, thing, ahead), tracer.BLOOD, how)
        _jerk(combat, number, thing)
    except Exception as ex:  # noqa: BLE001 - the blow has landed whatever is wrong with its look
        log.warning("[BLOW] nothing shows that it landed: %s: %s", type(ex).__name__, ex)


def _jerk(combat, number: int, thing) -> None:
    from . import people
    from .combat import FLINCHES
    from .spawns import RECIPES
    stance = getattr(thing.entity, "stance", None)
    person = people.person_of(RECIPES.get(thing.key))
    if number in combat.dead or stance is None or person is None or stance.busy(combat._next_frame()):
        return
    walks = stance.stroll                                    # his legs (bandit_fight.py) go on where they were
    path, _seconds = FLINCHES[person["stance"]][0][number % len(FLINCHES[person["stance"]][0])]
    if walks is None:
        stance.play(path, _seconds, combat._next_frame())
        combat.world.at(combat.world.clock + JERK, lambda: _ends(stance, people.clip_number(path)))


def _ends(stance, clip: int) -> None:
    if stance._plays is not None and stance._plays[0] == clip and not stance._plays[3]:
        stance._plays = None
