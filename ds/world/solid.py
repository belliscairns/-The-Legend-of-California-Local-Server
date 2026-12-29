"""Bodies one cannot walk through: bandits, animals and horses.

  ALTA_SOLID=1                     all of them          ALTA_SOLID=people,animals,horses    only these kinds
Off without ALTA_SOLID, until it was seen working in the game.

Why everybody could be walked through (READ, 22 December 2026, emulator_out/ghidra/out/step6/solid): the player's own mover asks
the game which entities are near (CollideMover 1489890a0, callback 14898d020). One counts only when it has bounds AND a row that
says how wide and how firm it is, FCharacterMovementConfig or FQuadrupedMovementConfig. Those rows are written by the entity's
mover script, which the original sends for each of them and this server did not:
  people    DR_CharacterMover (12), the one the player's own body has, with the same bits (c); radius 40, push 40
  animals   DR_CritterAnimMover (274) with bit 12, "the four-legged mover"; its sizes are a record out of the creature's recipe
  horses    bit 5 of their own script (118), "somebody owns it"; radius 40, push 40, fixed in the script
Push is how far one is pushed out in a frame. The small ones and some canines have 1 in the original, so one still wades through a
rabbit or a coyote there. Birds have another mover, shopkeepers none: they stay as they are.

That is not enough (run respond-20261222-215032: a bandit and animals put inside the player moved him by nothing). The player's own
mover says who counts, state 14 of DR_CharacterMover: RequireInterfaces = ITF_IHealth for a player; the filter (1489bb1b0 for
people, 1489bb2e0 for animals) leaves out whoever does not carry every interface of that list, before it looks at sizes. The
original gives ITF_IHealth to every agent and horse with DR_Component_Health (34), so whoever is solid gets that too, with the
three "tells the others" bits of its Remote mask and his health.

An entity only gets a mover's row by this. It does not begin to walk by itself: the game steps a mover only for who receives input
(FSharedMovementJob wants a FMovementSimulationInput row, READ), and the places the server sends stay what they are. NOT YET SEEN.

Whoever is dead can be walked over: the original turns the capsule off for a ragdoll, here the mover is switched off, by sending
the script data once more (as a shot does, gunfire.py)."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from . import producer as P
from .. import switches

log = logging.getLogger("ds.solid")

SIZES_FILE = Path(__file__).resolve().parents[2] / "data" / "solid.json"      # emulator_out/swarm4/solid/make_solid.py
KINDS = ("people", "animals", "horses")

PEOPLE_MOVER, PEOPLE_MOVER_ON = 12, 0xC              # bits 2 "not a player", 3 "ready"
AGENT_HAS_A_BODY = 1 << 7                            # script 31, bit 7: somebody carries ITF_IAIAgentBody (animals have it already)
ANIMAL_MOVER = 274
ANIMAL_MOVER_ON = 1 << 6 | 1 << 11 | 1 << 12         # somebody carries its interface; "do create a mover"; "the four-legged one"
SETTINGS, BODY_SCALE, CHEST_HEIGHT = 1, 5, 6         # its variables in a Remote message
SETTINGS_TYPE = (96, 7)                              # STU_AIQuadrupedMoverSettings: number in the game-wide list, members (MEASURED)
HORSE, HORSE_HAS_AN_OWNER = 118, 1 << 5
HEALTH = 34                                          # DR_Component_Health
HEALTH_ON = 1 << 3 | 1 << 4 | 1 << 5                 # tells about being killed; "Initialized"; tells the health
# Its numbers in a Remote message. Six numbers are sent (MEASURED) and state 9 reads six; the one at 7 is not certain and stays 0.
CURRENT, CURRENT_PART, MOST, CRITICAL, WOUNDED = 4, 5, 6, 8, 9

_sizes: dict | None = None


def kinds() -> set:
    """What ALTA_SOLID asks for."""
    text = switches.text("ALTA_SOLID").strip().lower()
    if text in ("", "0", "off", "no", "false"):
        return set()
    if text in ("1", "on", "yes", "true", "all"):
        return set(KINDS)
    asked = {word.strip() for word in text.split(",") if word.strip()}
    for word in sorted(asked - set(KINDS)):
        log.warning("ALTA_SOLID=%s: there is no %r, only %s", text, word, ", ".join(KINDS))
    return asked & set(KINDS)


def sizes() -> dict:
    """{recipe path: size of the body} of the animals with a four-legged mover; empty when the file is not there."""
    global _sizes
    if _sizes is None:
        try:
            _sizes = json.loads(SIZES_FILE.read_text(encoding="utf-8"))["animals"]
        except FileNotFoundError:
            log.warning("no %s: animals can be walked through", SIZES_FILE.name)
            _sizes = {}
    return _sizes


def _settings(size: dict):
    from .animals import Vector
    from .inventory import StructOf
    return StructOf(*SETTINGS_TYPE, {0: size["angle"], 1: Vector(size["front"]), 2: Vector(size["back"]), 3: size["radius"],
                                     4: size["push"], 5: size["pogo"], 6: size["eye"]})


def _append(instances: list, script: int, branch: int, values: dict | None, mode: int) -> bool:
    from . import script_state, sim
    shape = script_state.state_for(sim.ADIC_RECORDS[script], mode)
    if shape is None:
        log.warning("script %d has no layout in data/script_state.json: nothing to bump into", script)
        return False
    instances.append(dict(instances[0], id=instances[-1]["id"] + 1, script=script,
                          state=dict(shape, branch_value=branch, var_values=values)))
    return True


def _switch(instances: list, at: int, on: int = 0, off: int = 0) -> None:
    """Turns bits of one script on and off. The entry is replaced, not changed: others may hold the old one."""
    inst = instances[at]
    bits = inst["state"].get("branch_value", 0)
    instances[at] = dict(inst, state=dict(inst["state"], branch_value=(bits | on) & ~off))


def _health(instances: list, most: float, mode: int) -> bool:
    """What the player's mover asks of everybody it may bump into."""
    from .health import CRITICAL_BELOW, WOUNDED_BELOW
    return _append(instances, HEALTH, HEALTH_ON, {CURRENT: most, CURRENT_PART: 1.0, MOST: most, CRITICAL: most * CRITICAL_BELOW,
                                                  WOUNDED: most * WOUNDED_BELOW}, mode)


def add_scripts(instances: list, recipe, mode: int = P.DS_SYNC_REMOTE) -> None:
    """Gives the script data of somebody who has a body (spawns.script_data) the mover that makes it solid. Nothing happens for
    anything else, or while ALTA_SOLID is not set."""
    from . import animals, people
    asked = kinds()
    if not asked or mode != P.DS_SYNC_REMOTE or not instances or not instances[0]["state"].get("branch_value"):
        return                                       # (without bits its root script draws nobody)
    root = instances[0]["script"]
    person = people.person_of(recipe)
    if person is not None:
        if "people" in asked and person["kind"] == "npc" and root == people.AGENT and len(instances) > 1:
            if (_health(instances, float(person["health"] or 100.0), mode)
                    and _append(instances, PEOPLE_MOVER, PEOPLE_MOVER_ON, None, mode)):
                _switch(instances, 0, on=AGENT_HAS_A_BODY)
        return
    creature = animals.creature_of(recipe)
    if creature is None:
        return
    if root == HORSE:
        if "horses" in asked and _health(instances, float(creature.get("health") or 100.0), mode):
            _switch(instances, 0, on=HORSE_HAS_AN_OWNER)
        return
    size = sizes().get(creature["dcr"].split(".")[0]) if "animals" in asked and root == animals.AGENT else None
    if size and _health(instances, float(creature.get("health") or 100.0), mode):
        _append(instances, ANIMAL_MOVER, ANIMAL_MOVER_ON,
                {SETTINGS: _settings(size), BODY_SCALE: float(creature.get("scale") or 1.0), CHEST_HEIGHT: size["chest"]}, mode)


# --- the dead -------------------------------------------------------------------------
def lies_dead(entity) -> bool:
    """He plays a clip that he stays in at its end: only dying does that (combat.py)."""
    plays = getattr(getattr(entity, "stance", None), "_plays", None)
    return bool(plays and plays[3]) or bool(getattr(getattr(entity, "animal", None), "dead", False))


class Mover:
    """The mover of one entity in the world, until it dies."""
    OFF = {PEOPLE_MOVER: PEOPLE_MOVER_ON, ANIMAL_MOVER: ANIMAL_MOVER_ON & ~(1 << 6), HORSE: HORSE_HAS_AN_OWNER}

    def __init__(self, entity, instances: list, at: int) -> None:
        self.entity, self.instances, self.at = entity, instances, at
        self.off = False
        self._told: int | None = None                # the frame of the message that says it is off
        self._turned = False                         # saddle.py or animal_voice.py changed it while it lives: it has to go out once more

    def due(self, frame: int) -> bool:
        """Has the message of this frame to say that the body can be walked over now?"""
        if not self.off and lies_dead(self.entity):
            _switch(self.instances, self.at, off=self.OFF[self.instances[self.at]["script"]])
            from . import animal_voice               # ALTA_ANIMAL_VOICE_OWN: the dead do not call; nothing without script 195
            animal_voice.falls_silent(self.instances)
            for at, inst in enumerate(self.instances):
                if inst["script"] == HEALTH:         # and nobody is told that he is alive and well
                    values = {**inst["state"]["var_values"], CURRENT: 0.0, CURRENT_PART: 0.0}
                    self.instances[at] = dict(inst, state=dict(inst["state"], var_values=values))
            self.off, self._told = True, None        # also when something went out again while he lived: this is new
        elif not self.off:
            from . import animal_voice               # and an alarmed animal does not call as if nothing was
            animal_voice.mood(self, frame)
        return (self.off or self._turned) and self._told in (None, frame)

    def carry(self, yes: bool, values: dict | None = None) -> None:
        """saddle.py: nobody bumps into the horse he sits on. `values`: more of its variables; None takes one out."""
        if self.off:
            return
        bits = self.OFF[self.instances[self.at]["script"]]
        _switch(self.instances, self.at, on=0 if yes else bits, off=bits if yes else 0)
        if values:
            inst = self.instances[self.at]
            all_ = {**(inst["state"].get("var_values") or {}), **values}
            self.instances[self.at] = dict(inst, state=dict(inst["state"], var_values={k: v for k, v in all_.items() if v is not None}))
        self._turned, self._told = True, None

    def again(self) -> None:
        """Something in the scripts of one who lives has changed (animal_voice.mood): they go out once more."""
        self._turned, self._told = True, None

    def note(self, frame: int) -> None:
        """The scripts went out, as they are now."""
        if self.off or self._turned:
            self._told = frame

    def lost(self) -> None:
        """What was sent last did not reach the game."""
        self._told = None


def of(entity, instances: list) -> Mover | None:
    """The mover of somebody who is about to come into the world; None when there is none. `instances` is the entity's own
    list, the one its messages are made from."""
    for at, inst in enumerate(instances):
        bits = Mover.OFF.get(inst["script"], 0)
        if bits and inst["state"].get("branch_value", 0) & bits == bits:
            return Mover(entity, instances, at)
    return None
