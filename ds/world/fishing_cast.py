"""The arms of a cast, and the line from the rod to the bobber (swarm of 27 December 2026, bug 39: "fishing pole no animation").

  ALTA_FISHING_CAST=arms         the wind-up, the throw, the reel, pulling in, the catch held up. 1 and on mean this
  ALTA_FISHING_CAST=arms,line    ... and the game's own bobber with the line on it. Try "arms" alone first
Needs ALTA_FISHING=1; the arms need ALTA_FISHING_ARMS=1 too (the words). Off unless it is set: NOT SEEN in the game.

Why the arms did nothing. MEASURED in the owner's session (26 December, 23:31): the word "Casting" went out as HandState and the
game took it, and nothing moved. READ in the graph of the arms (AGV_Fishing_Player_Male): from "Hip" that word alone leads nowhere.
"Hip" is left for "Casting Transition" when FishingCastWindupProgress is over 0.01, and only from there does "Casting" throw (the
heavy throw from 0.5 on, else the light one). READ (DR_Component_AttackType_Fishing.txt): that number, the reel's, the phase of
pulling in and whether the fish fights come from state [16] of the script's part on the player (333), which was never sent.

BUILT as gun_arms.py does it for a gun and bow.py for the bow (SEEN by the owner): the part is on the body while something moves,
with only states [15] and [16] on. Its "^" variables lie in the pole's own script 1147, so that one is on the pole while it is in the
hand. Every number is a value that moves by itself (chaser.py), told once for each change.
OURS: the bend of the rod at a bite is left out: the part reads it from the bobber as a thing of the game.

The line. READ: the part RootScript_FISHINGBOBBER draws the bobber [2] and a cable [1] from it to the socket "Tip_Socket" of the
weapon's mesh. It finds that mesh by the pole's ITF_IPlayerWeapon.MeshHandle, which state [12] of script 69 gives. INFERRED: that
these three together are enough for the game to draw it."""
from __future__ import annotations

import logging
import re

from .chaser import Chaser
from .. import switches

log = logging.getLogger("ds.fishing_cast")

SWITCH, WORDS = "ALTA_FISHING_CAST", ("arms", "line")
ROOT, ROOT_SHAPE, ROOT_AT = 1147, (16, 27), 8            # DR_Component_AttackType_Fishing; its instance number on the pole is OURS
R_POLE, R_PLAYER, R_FIGHTS = 14, 17, 25                  # its variables (READ, the sim column)
PART, PART_SHAPE = 333, (79, 33)                         # its part on the player
INSTANCE = 1908                                          # beside the bow's, the guns' and the torch's (1900 to 1907)
ON = 1 << 6 | 1 << 7                                     # [15] this is the weapon in the hand, [16] the arms get the numbers
REEL, POWER, PHASE, LINE_IN, WEAPON, PULLS, REELS, CAUGHT = 3, 4, 15, 17, 25, 26, 27, 28
REACHES = 40 / 30                                        # READ [63]: so long the first part of pulling in takes
OUTRO, CANCELS, SNAPS = 0.43333334, 36 / 30, 15 / 30     # READ [76], [111], [14]: seconds after the end
AFTER = {"caught": (OUTRO, ("FishingLineIn", 18703)), "empty": (CANCELS, ("FishingLineInCancel", 18704)),
         "snapped": (SNAPS, ("FishingLineSnapped", 18705))}
BOBBER_PATH = ("/Game/Alta/Gameplay/Systems/Fishing/DR_Component_AttackType_Fishing.DR_Component_AttackType_Fishing"
               ":RootScript_FISHINGBOBBER_Compiled")
BOBBER_NUMBER, BOBBER_SHAPE = 18706, (66, 14)            # announced; the recorded Remote layout
B_MESH, B_POLE, B_MESH_STATE = 3, 7, 2                   # BobberMesh and src. INFERRED: the Simulated order without what Remote leaves out
G_MESH, G_GIVES = 32, 1 << 20                            # script 69: MeshHandle, and its state [12]


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    if switches.is_on(said):
        return frozenset(("arms",))
    return frozenset(w for w in re.split(r"[,+ ]+", said) if w in WORDS)


def _fits(shape, want) -> bool:
    return shape is not None and (shape.get("branch_bits"), shape.get("var_members")) == want


def ending(fishing) -> tuple | None:
    """(how the line came in, its word) for the moment after a cast in which the arms finish; None: nothing to finish."""
    cast, at, how = fishing.over
    if how not in AFTER or fishing.cast is not None or fishing.down() or fishing.pole() != cast.pole:
        return None
    if how == "caught" and not (cast.hooked and cast.hooked["fish"]):
        return None                                      # READ [70]: only a fish is held up
    seconds, word = AFTER[how]
    return (how, word) if fishing.clock() < at + seconds else None


class Arms:
    """For one join: what the arms are told. look() after each step of the fishing, with_pose() for each message of the body."""

    def __init__(self, hands, fishing) -> None:
        self.hands, self.fishing = hands, fishing
        self.now: tuple | None = None                    # what is to be seen; the body goes out again when it changes
        self._made: tuple | None = None                  # (what they were made for, the reel, the wind-up)
        self._turned: tuple | None = None                # the reel as it moves, and the cast it belongs to

    def key(self) -> tuple | None:
        return self.now

    def look(self, cast) -> None:
        self.now = self._now(cast) if "arms" in words() else None
        if self.now is None:
            self._made = self._turned = None

    def _now(self, cast) -> tuple | None:
        """(wind-up, phase, how fast the reel turns, the phase of pulling in, fights, he reels, caught)"""
        from . import fishing
        f, now = self.fishing, self.fishing.clock()
        if f.ended or f.down() or f.pole() is None:
            return None
        if cast is None:
            over = ending(f)
            if over is not None:
                return "", 3.0 if over[0] != "snapped" else -1.0, 0.0, 5.0 if over[0] == "caught" else 0.0, False, False, False
            if f.power <= 0.0:
                return None
            return "up" if fishing.AIM in f._held else "down", 0.0, 0.0, 0.0, False, False, False
        if cast.phase == "flying":                       # READ [157]: it stays where it was, and [158] is 0 afterwards
            return "thrown", 1.0, 0.0, 0.0, False, False, False
        if cast.phase in ("waiting", "biting"):
            return "", 2.0, 1.0 if f.reeling else 0.0, 0.0, False, f.reeling, False
        if cast.hooked is None:                          # READ [109]
            return "", 3.0, 2.0, 0.0, False, f.reeling, False
        if cast.phase == "landed":                       # READ [69], [72], [171]
            show = cast.hooked["fish"] and now >= cast.until - fishing.data()["fight"]["FishShowDuration"]
            return "", 3.0, 0.0, 4.0 if show else 3.0, False, False, True
        return ("", 3.0, 1.0 if f.reeling else 0.0, 1.0 if now < cast.pulled_at + REACHES else 2.0, cast.fighting, f.reeling, False)

    def fights(self) -> bool:
        return bool(self.now and self.now[4])

    def moving(self, frame: int) -> tuple:
        """(the reel, the wind-up) for these arms. Made once for each change: sent again they are the same values."""
        if self._made is None or self._made[0] != self.now:
            from . import fishing
            f, cast, frame = self.fishing, self.fishing.cast, max(1, int(frame))
            wind, _phase, rate, _line, _fights, _reels, caught = self.now
            at = 0.0
            if self._turned is not None and self._turned[1] is cast and wind != "thrown" and not caught:     # READ [156], [171]: from 0
                at = max(0.0, self._turned[0].value(frame))
            reel = Chaser.running(frame, at, rate) if rate else Chaser.still(frame, at)
            pole = f.pole()
            a_second = 1.0 / ((fishing.data()["poles"][pole]["power_time"] if pole else 0.0) or 1.0)
            if wind == "up":                             # READ [153], [154]
                power = Chaser.towards(frame, f.power, a_second, 1.0)
            elif wind == "down":
                power = Chaser.towards(frame, f.power, 3.0 * a_second, 0.0)
            else:
                power = Chaser.still(frame, cast.power if wind == "thrown" and cast is not None else 0.0)
            self._made, self._turned = (self.now, reel, power), (reel, cast)
        return self._made[1:]

    def with_pose(self, instances: list, body: int, frame: int) -> list:
        """HOOK ds/server.py: the body's scripts with the pole's part among them while the arms do something."""
        from .inventory import EntityRef
        from .weapons import recorded
        h = self.hands
        if self.now is None or not h.items or h.held is None or h.held.word != "FishingPole":
            return instances
        weapon, shape = h.entity.get(h.slot), recorded(PART)
        if not weapon or not _fits(shape, PART_SHAPE) or not _fits(recorded(ROOT), ROOT_SHAPE):
            return instances
        reel, power = self.moving(frame)
        _wind, phase, _rate, line, _fights, reels, caught = self.now
        source = weapon, ROOT_AT
        values = {REEL: reel, POWER: power, PHASE: phase, LINE_IN: line, WEAPON: EntityRef(weapon), PULLS: phase == 3.0,
                  REELS: reels, CAUGHT: caught}
        row = INSTANCE, PART, dict(shape, link=(body, source, source), branch_value=ON, var_values=values)
        return sorted([*instances, row], key=lambda one: one[0])


def with_script(hands, entity: int, body: int, instances: list) -> list:
    """HOOK weapons.item_instances, for the pole in the hand: the fishing script behind its others. The very list without the switch."""
    from .inventory import EntityRef
    from .producer import NodeHandle
    from .weapons import MESH_STATE, recorded
    said, shape = words(), recorded(ROOT)
    if not said or not instances or not _fits(shape, ROOT_SHAPE) or any(one["id"] >= ROOT_AT for one in instances):
        return instances
    arms = getattr(hands, "fishing_arms", None)
    out = list(instances)
    if "line" in said and hands.mesh_instance and out[0]["script"] == hands.FIREARM:
        state = out[0]["state"]
        out[0] = dict(out[0], state=dict(state, branch_value=state["branch_value"] | G_GIVES, var_values={
            **state["var_values"], G_MESH: NodeHandle(hands.mesh_owner, hands.mesh_instance, MESH_STATE)}))
    out.append({"id": ROOT_AT, "script": ROOT, "entry": 0, "interfaces": out[0]["interfaces"], "state": dict(
        shape, branch_value=0, var_values={R_POLE: EntityRef(entity), R_PLAYER: EntityRef(body),
                                           R_FIGHTS: arms is not None and arms.fights()})})
    return out


def lined_bobber(hands, at):
    """The bobber with the line on it, for world.add_thing. None: without the word "line", or when the pole is no thing of the game."""
    from . import loot, producer, script_state, spawns
    from .inventory import EntityRef
    pole = hands.entity.get(hands.slot) if hands.items else None
    if "line" not in words() or not pole or not hands.mesh_instance:
        return None
    path = producer.ds_asset_id(BOBBER_PATH)
    shape, recipe = script_state.state_for(path, spawns.SYNC_REMOTE), spawns.RECIPES[loot.BAG_CARRIER]
    if not _fits(shape, BOBBER_SHAPE):
        return None
    if producer.ANNOUNCED.setdefault(BOBBER_NUMBER, path) != path:
        raise ValueError(f"the number {BOBBER_NUMBER} is taken")
    ds = spawns.script_data(recipe)
    source = pole, ROOT_AT
    ds["instances"].append({"id": len(ds["instances"]) + 1, "script": BOBBER_NUMBER, "entry": 0,
                            "interfaces": ds["instances"][0]["interfaces"],
                            "state": dict(shape, branch_value=0, link=(1, source, source),      # 1: any thing that is not the pole
                                          var_values={B_MESH: spawns.OwnState(B_MESH_STATE), B_POLE: EntityRef(pole)})})
    return spawns.Spawn(loot.BAG_CARRIER, tuple(at), ds=ds)
