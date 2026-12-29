"""The flash and the bang when a bandit fires (ALTA_GUNFIRE=1; needs ALTA_PEOPLE=live,pose, and ALTA_BANDITS for anybody to fire).

Off unless it is set: not seen in the game yet.

How the game learns of a shot (READ, 22 December 2026; the evidence is in
project-status/swarm-findings/living-world-2026-12-22/bandits-flash-and-bang.md). A gun's script has actions that last no time:
"play this sound at the barrel", "show this flash there". A game that does not run the script itself is told by the server that
one of them happened, in a list beside the script's variables: how many frames ago, and which actions, by their place among the
script's remote actions. The game plays each one once: a list that is not newer than the last one is passed over. With data that is
sent in full so is everything more than 4 frames old, but NOT with an update that builds on another one (ALTA_CHANGES_ONLY; READ 148b07e50:
the age is asked only when there is no first frame). So it is this server that has to keep an old shot back: every list is dated with its own
message, and after STILL_NEW frames a lost shot is not told any more. What the flash looks like and how loud the bang is, it takes from
the script's variables, so those have to be there: which effect it is, and how many rounds are in the gun.

The list can only be sent with everything else the script data says, so a shot sends a bandit's data again (3400 to 4700 bits).

INFERRED: that data with the same values as before changes nothing about his body and his clothes.
Not here: the bullet. It is an entity of its own (DR_Component_BasicProjectile)."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from . import producer as P
from .. import switches

log = logging.getLogger("ds.gunfire")

FLASH = "/Game/Alta/VFX/Particles/Weapon/NS_Muzzle_Generic.NS_Muzzle_Generic"          # every bandit's (READ, their recipes)
_SHOTS = "/Game/Alta/Audio/Weapons/"
REVOLVER = _SHOTS + "Revolver/AAE_Wpn_Revolver_Shot.AAE_Wpn_Revolver_Shot"
BREECH = _SHOTS + "Rifle_Breech/AAE_Wpn_Rifle_Breech_Shot.AAE_Wpn_Rifle_Breech_Shot"
STILL_NEW = 12                                       # MADE: frames (0.2 s) after which a shot that found no room, or was lost, is not told


@dataclass(frozen=True)
class Actions:
    """What a gun's script can be told: how many remote actions it has, which of them are a shot (sound, flash), and its
    variables, by their number: the flash effect, the sound (when the script does not have one of its own), the rounds in
    the gun, the most it holds, and how long ago it was fired (0 to 1 second)."""
    count: int
    shot: tuple
    flash: int | None = None
    sound: int | None = None
    rounds: int | None = None
    most: int | None = None
    ago: int | None = None


# READ from the compiled scripts (emulator_out/swarm2/combat/src): RemoteActionIndices, and the variables of the Remote mode.
GUNS = {"pistol": Actions(2, (0, 1), flash=2, rounds=3, ago=8), "carbine": Actions(2, (0, 1), flash=2, rounds=3, most=4),
        "shotgun": Actions(2, (0, 1), flash=2, rounds=3, most=4), "bow": Actions(2, (0,)),
        "named": Actions(3, (1, 2), flash=6, sound=4, rounds=7, most=8)}


def on() -> bool:
    return switches.on("ALTA_GUNFIRE")


def write_actions(p: P.BitWriter, told: tuple | None) -> None:
    """The list of actions that happened (148b07e50, stored as the instance's frame pulses): `0` = none; else `1`, how many
    frames it speaks of (one), how long ago that was (now), how many actions, and each one's place among `count`."""
    if not told:
        p.write_bit(0)
        return
    count, places = told
    p.write_bit(1)
    P.write_small(p, 1)
    P.write_small(p, 0)
    P.write_small(p, len(places))
    for place in places:
        if count > 1:                                # with a single action there is nothing to say
            P._write_up_to(p, place, count)


class Gunfire:
    """The gun of one bandit, as far as the game is told about it."""

    def __init__(self, actions: Actions, assets: dict, instances: list, at: int) -> None:
        self.actions, self.values = actions, dict(assets)
        self.instances, self.at = instances, at      # all scripts of the bandit, and which one is the gun's
        self._shot: int | None = None                # the frame he fired in
        self._told: int | None = None                # and the one of the message that says so

    def fire(self, frame: int, rounds: int, most: int, ago: float) -> None:
        """He fires in this frame, with so many rounds in the gun, the last shot being `ago` seconds old."""
        a = self.actions
        for member, value in ((a.rounds, rounds), (a.most, most), (a.ago, min(1.0, max(0.0, ago)))):
            if member is not None:
                self.values[member] = float(value)
        self._shot, self._told = frame, None

    def due(self, frame: int) -> bool:
        """Has the message of this frame a shot to tell?"""
        return (self._shot is not None and self._told in (None, frame) and 0 <= frame - self._shot <= STILL_NEW)

    def lost(self) -> None:
        """What was asked for last did not reach the game."""
        self._told = None

    def told(self, frame: int) -> list:
        """The script instances for the message of this frame, with the shot when there is one."""
        out = list(self.instances)
        inst = out[self.at]
        out[self.at] = inst = dict(inst, state=dict(inst["state"], var_values={**(inst["state"].get("var_values") or {}), **self.values}))
        if self.due(frame):
            inst["actions"] = self.actions.count, self.actions.shot
            self._told = frame
        return out


def of(recipe, instances: list) -> Gunfire | None:
    """The gun of somebody who is about to come into the world; None when he has none, or while this is off."""
    from . import people
    from .inventory import AssetRef
    person = people.person_of(recipe) if on() else None
    if not person or not person["gun"] or person["kind"] != "npc":
        return None
    script, actions = people.GUNS[person["gun"]].script, GUNS[person["gun"]]
    at = next((n for n, inst in enumerate(instances) if inst["script"] == script), None)
    if at is None:                                   # ALTA_PEOPLE without "live": no gun in his hand
        return None
    # One rifle's recipe names no sound: it gets the other's (MADE).
    assets = {actions.flash: FLASH, actions.sound: BREECH if person["stance"] == "carbine" else REVOLVER}
    numbers = {member: people.number_of(path) for member, path in assets.items() if member is not None}
    if None in numbers.values():
        log.warning("%s fires without flash and bang: the game's dictionary has no number for one of them", recipe.key)
        return None
    return Gunfire(actions, {member: AssetRef(n) for member, n in numbers.items()}, instances, at)
