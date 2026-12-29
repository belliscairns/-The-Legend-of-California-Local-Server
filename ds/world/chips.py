"""Chips when an axe meets a tree, dust when a pickaxe meets a rock, leaves when a felled tree lands (swarm 13, worker 13,
25 December 2026). ALTA_CHIPS=tree,rock,leaves (each word by itself, "1" = all). Off: no byte changes (tests/test_chips.py).

NOT SEEN in the game yet. The FORM is the one-time effect of seedlings.py (recipe DR_OutroVFX, script 2530, remote action 1),
SEEN in run 052704; new are only the effects' own numbers. Effects without a number in the game's dictionary are announced.
READ (emulator_out/swarm4/game-side/reader/out): the axe's own chips NS_Impact_WoodSplinter_Axe at the point of the chop;
OnHitVFX of the rocks: Coal NS_Impact_Pickaxe_Coal, Iron_Generic_Ore NS_Impact_Pickaxe_Gold, Stone
NS_Mining_Stone_PickAxe_Impact, Stone_Mine_* NS_Impact_Pickaxe_Stone, Dirt NS_Impact_Pickaxe_Soil; each kind of tree has its
NS_Tree_<Kind>_BranchImpact (LeafImpactEffect).
OURS: a wild Stone uses NS_Impact_Pickaxe_Stone (number 2896), the one with a number; where the point of the hit lies (along the
look, at the thing's near side); the leaves once, in the middle of the crown, as the tree lands.
The dust where a pickaxe strikes the ground, a wall or a trunk is asked for by whole_swing.py (ALTA_SWING_WHOLE=dust), not by this switch.
Numbers: entities 13312 to 13314, and 13318 for that dust; announced 23802 to 23805."""
from __future__ import annotations

import logging
import math
from types import SimpleNamespace

from . import still_piece
from .. import switches

log = logging.getLogger("ds.chips")

WORDS = ("tree", "rock", "leaves")
ENTITIES = {"tree": 13312, "rock": 13313, "leaves": 13314, "world": 13318}
SCRIPT, MEMBERS, EFFECT = 2530, 5, 4                     # DR_OutroVFX in Remote form, Effect is member 4 (seedlings.py)
MOVES = 0.15                                             # OURS, as seedlings.MOVES: it is moved there so long before it is told
_JACK = "/Game/Alta/VFX/Particles/Interaction/Lumberjacking/"
_PICK = "/Game/Alta/VFX/Impacts/Mining/NS_Impact_Pickaxe_"
SPLINTER = (23802, _JACK + "WoodSplinter/NS_Impact_WoodSplinter_Axe")
ROCKS = (("coal", 23803, "Coal"), ("copper", 23804, "Copper"), ("iron", 23805, "Gold"),   # part of the rock's name -> the effect
         ("dirt", 0, "Soil"), ("soil", 0, "Soil"), ("", 0, "Stone"))
KINDS = ("BlueOak", "CaliFanPalm", "CoastalRedwood", "Cottonwood", "DouglasFir", "Eucalyptus", "FoothillPine", "IncenseCedar",
         "JoshuaTree", "Juniper", "LeylandCypress", "LiveOak", "Manzanita", "MontereyCypress", "MountainHemlock", "PaloVerde",
         "QuakingAspen", "Redshank", "Sapling", "ScrubOak", "Sequoia", "YellowPine")      # the ones with a number
NEAREST, THICK = 45.0, {"tree": 35.0, "rock": 70.0}      # OURS: units from the eye at least; half of a thing nobody measured


def words() -> frozenset:
    said = switches.text("ALTA_CHIPS").strip().lower()
    return frozenset(WORDS) if switches.is_on(said) else frozenset(w.strip() for w in said.split(",")) & frozenset(WORDS)


def effect_of_rock(name: str) -> int | None:
    _part, number, effect = next(row for row in ROCKS if row[0] in name.lower())
    return still_piece.announce(number, _PICK + effect)


def effect_of_leaves(name: str) -> int | None:
    """"yellow pine tree" -> the number of NS_Tree_YellowPine_BranchImpact. None for a kind without one."""
    from . import weapons
    plain = "".join(c for c in name.lower() if c.isalpha())
    kind = max((k for k in KINDS if k.lower() in plain), key=len, default=None)
    return weapons.asset_number(f"{_JACK}NS_Tree_{kind}_BranchImpact") if kind else None


def spot(gather, how: str, at, thick: float | None, kind: str) -> tuple:
    """Where the blade meets it: along the look, at the near side of the thing that stands at `at` (None: nobody knows where)."""
    eye, ahead = gather._aim()
    reach = gather._reach(how)
    away = reach if at is None else math.dist(eye[:2], at[:2]) - (THICK[kind] if thick is None else thick)
    level = max(0.2, math.hypot(ahead[0], ahead[1]))
    far = min(reach, max(NEAREST, away / level))
    return tuple(e + far * a for e, a in zip(eye, ahead))


class Chips:
    """The helpers of one connection: made at the first blow, moved to each one, told once."""

    def __init__(self, world) -> None:
        from . import whole_swing
        self.world, self.producer = world, world.producer
        self.on = words() | ({"world"} if "dust" in whole_swing.words() else set())
        self.looks: dict = {}                            # name -> which way it is turned
        self.guns, self.spots, self.failed = {}, {}, set()
        self.told: list = []                             # the last effects the game was told of: (which, number, where)

    def _make(self, name: str) -> None:
        from . import own_shot
        looks = self.looks.setdefault(name, SimpleNamespace(world=self.world, pitch=0.0, yaw=0.0))
        part = own_shot.PARTS["flash"][0], SCRIPT, MEMBERS, EFFECT, ENTITIES[name]
        self.guns.update(own_shot.make(looks, {name: part}, lambda: self.spots[name]))

    def play(self, name: str, number: int | None, where: tuple, turn: tuple = (0.0, 0.0)) -> bool:
        from . import own_shot
        from .inventory import AssetRef
        world = self.world
        if name not in self.on or number is None or name in self.failed or world.producer is not self.producer:
            return False
        self.spots[name] = where = tuple(float(v) for v in where)
        looks = self.looks.setdefault(name, SimpleNamespace(world=world, pitch=0.0, yaw=0.0))
        looks.pitch, looks.yaw = turn
        if name not in self.guns:
            try:
                self._make(name)
            except Exception as ex:  # noqa: BLE001 - a chop without chips is still a chop
                log.warning("[CHIPS] no %s: %s: %s", name, type(ex).__name__, ex)
                self.failed.add(name)
                return False

        def tell() -> None:
            if world.producer is not self.producer or self.spots[name] != where:
                return                                   # another join, or a later blow has moved it on
            self.guns[name].values[EFFECT] = AssetRef(number)
            self.guns[name].fire(max(1, world.producer.frame_index + 1), 0, 0, 0.0)
            self.told = [*self.told[-9:], (name, number, where)]
        world.at(world.clock + MOVES, lambda: own_shot.when_there(world, [ENTITIES[name]], tell, "the chips"))
        return True


_now: Chips | None = None


def hit(gather, how: str, kind: str, name: str, at=None, thick: float | None = None) -> None:
    """HOOK gathering._work, timber.hit, mine.hit: a blow has landed on this. Never raises."""
    from . import cracks                                 # ALTA_ROCK_CRACKS: nothing when off
    cracks.hit(gather, how, kind, at, thick)
    shown(gather, how, kind, name, at, thick)


def shown(gather, how: str, kind: str, name: str, at=None, thick: float | None = None) -> None:
    """The effect alone, also of a blow that wins nothing (whole_swing.too_weak). Never raises."""
    me = _now
    if me is None or me.world is not gather.world or kind not in me.on:
        return
    try:
        me.play(kind, still_piece.announce(*SPLINTER) if kind == "tree" else effect_of_rock(name), spot(gather, how, at, thick, kind))
    except Exception as ex:  # noqa: BLE001 - what was won is worth more
        log.warning("[CHIPS] %s: %s", type(ex).__name__, ex)


def fell(world, name: str, crown: tuple, after: float) -> None:
    """HOOK timber.cut: a tree of this kind has begun to fall and its crown lands there `after` seconds from now. Never raises."""
    me = _now
    if me is None or me.world is not world or "leaves" not in me.on:
        return
    try:
        number = effect_of_leaves(name)
        world.at(world.clock + max(0.0, after - MOVES), lambda: me.play("leaves", number, crown))
    except Exception as ex:  # noqa: BLE001
        log.warning("[CHIPS] %s: %s", type(ex).__name__, ex)


def strike(world, what: str, where: tuple, turn: tuple, after: float = 0.0) -> None:
    """HOOK whole_swing.py: a pickaxe strikes this of the world `after` seconds from now; the effect comes MOVES later, which is
    the game's own 0.15 s (READ Tool_Pick [63], [192]). Never raises."""
    me = _now
    if me is None or me.world is not world or "world" not in me.on:
        return

    def go() -> None:
        try:
            number = (effect_of_rock("soil") if what == "ground" else effect_of_rock("") if what == "rocks" else
                      still_piece.announce(*SPLINTER))
            me.play("world", number, where, turn)
        except Exception as ex:  # noqa: BLE001 - a swing without dust is still a swing
            log.warning("[CHIPS] %s: %s", type(ex).__name__, ex)
    world.at(world.clock + after, go) if after > 0 else go()


def joined(server) -> Chips | None:
    """HOOK ds/server.py _join_windows, by name. None without the switch."""
    global _now
    from . import whole_swing
    wanted = words() or "dust" in whole_swing.words()
    _now = Chips(server.world) if wanted and getattr(server, "world", None) is not None else None
    for number, path in (SPLINTER, *((n, _PICK + e) for _p, n, e in ROCKS if n)):
        still_piece.forget(number, path)                 # those of the join before: announced again when they are used
    return _now
