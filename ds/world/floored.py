"""People who are thrown off their feet lie there and get up again (swarm 13, 25 December 2026). NOT SEEN in the game. Off unless set.

  ALTA_FLOORED=horse,blast,limbs      (words; 1 = horse; clips has to be named)
  horse   the galloping horse (needs ALTA_TRAMPLING; with ALTA_TRAMPLING_CLIPS=1 its own clips stay instead). READ
  blast   dynamite within 4 m of somebody who lives through it (MEASURED: it kills every bandit up to 2.5 m). OURS: the game only pushes the body with an impulse
  limbs   an arrow of the fully drawn bow with the mod Heavy Limbs. READ DCR_WeaponMod_RecurveBow_HeavyLimbs: only at full draw, an impulse of
          2000 (Knockback); WIKI "Full charge shots will now cause knockback". That he falls from it is OURS: a push cannot be shown
  clips   he gets up in the game's own clip of getting up. NEVER SENT: not before a hidden run

READ, DR_AIAgentCombat [72]-[80], [132]-[134] (Knockdown): he lies until he was on the ground for 1.0 s, then he gets up for 2.5 s, and
does nothing else in all that time. Who gives it: the trampling horse, exploding things of the world, a felled tree, the thrown pickaxe.
In the game he falls as a ragdoll, which this server cannot send. Here: the fall that the dead have (Head_Front_03, on the back: SEEN), 1.7
times as fast; half a second of falling (OURS) and the 1.0 s. Getting up is the same clip backwards (OURS: a SEEN clip, so no new
form), or with `clips` GetUp_Back01, which begins in the pose that fall ends in (MEASURED in the files; its own 3.0 s take the 2.5 s).
A lying man does not flinch and is hit low. Who dies on the ground stays as he lies. Who lies is not thrown down again.
Nothing is saved: a join finds everybody on their feet."""
from __future__ import annotations

import logging
import math

from .. import switches
from . import hooks
from .npc import FRAME_SECONDS

log = logging.getLogger("ds.combat")

SWITCH, WORDS, MORE, ORDER = "ALTA_FLOORED", ("horse", "blast", "limbs"), ("clips",), 50
FALL = ("/Game/Alta/Animations/AI/Bow/Death/CLP_CHAR_AI_Bow_Death_Head_Front_03", 2.533)                   # SEEN (combat.FALLS)
GETS_UP = ("/Game/Alta/Animations/AI/GetUps/CLP_CHAR_AI_HitReact_GetUp_Back01", 3.0, 148675029058864)      # MEASURED; never sent
LIES, RISES = 0.5 + 1.0, 2.5                             # OURS + READ [80]; READ [77]
# OURS: the balls a lying body is hit in: (how far behind his feet, how high, radius, is it the head)
BALLS = (30.0, 18.0, 20.0, False), (75.0, 18.0, 24.0, False), (120.0, 18.0, 26.0, False), (160.0, 16.0, 16.0, True)
NEAR = 400.0                                             # OURS: of the 5 m that dynamite reaches
BOW, LIMBS, FLIES = "recurve_bow", "weapon_mod_recurve_bow_heavy_limbs", 5.0


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    if switches.is_on(said):
        return frozenset(("horse",))
    return frozenset(w.strip() for w in said.replace("+", ",").split(",")) & frozenset(WORDS + MORE)


def _full(path: str) -> str:
    return path + "." + path.rsplit("/", 1)[1]


class Lying:
    """Stands in people.Stance.stroll while he lies and gets up: which moment of which clip a message shows."""
    kind = "lies"                                        # posse.py, bandit_camps.py: this way is not theirs to change

    def __init__(self, place, yaw: float, frame: int, clips: bool) -> None:
        self.place, self.yaw, self.since, self.sent = tuple(place), yaw, frame, None
        self.fall = {"clip": _full(FALL[0]), "seconds": FALL[1]}
        self.up = {"clip": _full(GETS_UP[0]), "seconds": GETS_UP[1]} if clips else None

    def at(self, frame: int) -> tuple:
        t = max(0.0, (frame - self.since) * FRAME_SECONDS)
        if t < LIES:
            return self.place, self.yaw, self.fall, t / LIES
        part = min(1.0, (t - LIES) / RISES)
        if self.up is not None:
            return self.place, self.yaw, self.up, part
        return self.place, self.yaw, self.fall, 1.0 - part

    def lies(self, frame: int) -> bool:
        return (frame - self.since) * FRAME_SECONDS < LIES

    def soon(self, frame: int) -> tuple:
        return self.place

    def way(self) -> list:
        return [self.place[:2]] * 3

    def give_way(self, frame: int, places) -> None:
        pass


class Floored:
    def __init__(self, combat) -> None:
        self.combat, self.world = combat, combat.world
        self.down: dict = {}                             # number -> Lying
        self.arrow = None                                # (key, until when) a fully drawn arrow with the heavy limbs is on its way

    def hang(self) -> None:
        c = self.combat
        for owner, name, fn in ((c, "_play", self.play), (c, "targets", self.targets), (c.bandits, "_live", self.live)):
            if owner is not None:
                hooks.on(owner, name).add(fn, order=ORDER, name="floored", kind="around", replace=True)
        if "limbs" in words():
            hooks.on(c, "_fire").add(self.shot, order=ORDER, name="floored", kind="before", replace=True)
            hooks.on(c, "strike").add(self.struck, order=ORDER, name="floored", kind="around", replace=True)

    def lying(self, thing) -> Lying | None:
        row = self.down.get(getattr(thing, "number", None))
        if row is None:
            return None
        if row.thing is not thing or getattr(getattr(thing.entity, "stance", None), "stroll", None) is not row:
            del self.down[thing.number]
            return None
        return row

    def knock(self, thing, why: str) -> bool:
        """He goes down. False: he cannot (dead, no person, nothing is shown of him), then the caller does what it did before."""
        stance = getattr(getattr(thing, "entity", None), "stance", None)
        if stance is None or why not in words() or thing.number in self.combat.dead or not hasattr(stance, "_plays"):
            return False
        if self.lying(thing) is not None:
            return True
        if self.combat.bandits:                          # he knows of the player, and does not shoot meanwhile
            self.combat.bandits.hurt(thing.number, LIES + RISES + 0.3)
        from . import people
        frame, clips = self.combat._next_frame(), "clips" in words()
        if clips and people.clip_number(GETS_UP[0]) != GETS_UP[2]:
            clips = False                                # it would go out under a number that is no clip's
        row = Lying(thing.place, (thing.entity.rotation or (0.0, 0.0, 0.0))[1], frame, clips)
        row.thing = thing
        stance._plays = people.clip_number(FALL[0]), LIES + RISES, frame, False      # busy(): nobody makes him do anything
        stance.stroll = self.down[thing.number] = row
        self.world.at(self.world.clock + LIES + RISES, lambda: self._up(row))
        log.info("[HIT] %s (entity %d) is thrown down (%s) and gets up in %.1f s", people.name_of(thing.key), thing.number, why, LIES + RISES)
        return True

    def _up(self, row) -> None:
        if self.lying(row.thing) is not row:
            return
        del self.down[row.thing.number]
        stance = row.thing.entity.stance
        stance._plays = stance.stroll = None

    # -- the hooks --
    def play(self, go, thing, clip, stays: bool = False) -> None:
        row = self.lying(thing)
        if row is None:
            return go(thing, clip, stays)
        if not stays:
            return None                                  # who lies does not flinch
        del self.down[thing.number]
        if not row.lies(self.combat._next_frame()):
            return go(thing, clip, stays)                # half on his feet: he falls again
        stance = thing.entity.stance
        stance._plays, stance.stroll = (stance._plays[0], LIES, row.since, True), None      # dead: he stays as he lies
        return None

    def targets(self, go, shot=None) -> list:
        """Who lies is several entries, one for each part of his body, as an animal is."""
        out, lie, frame = go(shot), {}, self.combat._next_frame()
        for number in list(self.down):
            row = self.lying(self.world.things.get(number))
            if row is not None and row.lies(frame):
                lie[number] = row
        if not lie:
            return out
        for number, row in lie.items():
            if not any(t[0] == number for t in out):
                continue
            size, (x, y, z), a = row.thing.entity.stance.size, row.place, math.radians(row.yaw)
            out = [t for t in out if t[0] != number]
            for back, high, radius, head in BALLS:
                box = high * size, high * size, radius * size
                out.append((number, (x - back * size * math.cos(a), y - back * size * math.sin(a), z), (box, None) if head else (None, box)))
        return out

    def live(self, go, mind, *more):
        return None if self.lying(mind.thing) is not None else go(mind, *more)

    def shot(self, key: str, *_more) -> None:
        self.arrow = None
        if key == BOW and getattr(self.combat.anim, "pull", 1.0) >= 0.999 and LIMBS in _mods(key):
            self.arrow = key, self.world.clock + FLIES

    def struck(self, go, number, damage, *more, **named):
        landed, arrow = go(number, damage, *more, **named), self.arrow
        if landed and arrow is not None and getattr(self.combat, "last_weapon", "") == arrow[0] and self.world.clock <= arrow[1]:
            self.arrow = None                            # one arrow, one man
            thing = self.world.things.get(number)
            if thing is not None:
                self.knock(thing, "limbs")
        return landed


def _mods(key: str) -> tuple:
    from . import weapon_mods
    part = weapon_mods._active
    if part is None:
        return ()
    _slot, held, entity = part.in_hand()
    return tuple(part.on.get(entity) or ()) if held == key else ()


# --- what the rest of the server calls ---------------------------------------------------------------------------------------
def join(combat) -> None:
    """combat.from_env and Combat.joined, at their end. In a kept world whoever lay there stands."""
    old = getattr(combat, "floored", None)
    if old is not None:
        for row in list(old.down.values()):
            old._up(row)
        old.arrow = None
    if combat is None or old is not None or not words() & frozenset(WORDS):
        return
    combat.floored = Floored(combat)
    combat.floored.hang()
    log.info("[HIT] thrown down by: %s", ", ".join(w for w in WORDS + MORE if w in words()))


def knock(combat, thing, why: str) -> bool:
    """trampling.py: True, he lies there."""
    made = getattr(combat, "floored", None)
    return made is not None and made.knock(thing, why)


def blast(combat, place) -> None:
    """throwing._explode, after its damage: whoever is near and lives goes down."""
    made = getattr(combat, "floored", None)
    if made is None or "blast" not in words():
        return
    for thing in list(made.world.things.values()):
        if thing.kind == "npc" and math.dist(thing.place, place) <= NEAR and combat._target_of(thing):
            made.knock(thing, "blast")


def honoured() -> tuple:
    """fight_more.honoured: the names of weapon_mods.NOT_COUNTED_SCRIPT that do count now."""
    return ("recurve_bow_heavy_limbs",) if "limbs" in words() else ()
