"""A bird sits on the ridge of the player's roof (ALTA_ROOF_BIRDS=1, off without it; needs ALTA_SMALL_GAME=1 with ALTA_WILDLIFE=1).

READ: DR_Component_KitPieceBirdPerch: the kit pieces of a roof's top (HasBirdPerch, DCR_KitPiece_Roof_High_2m_Top) have a perch at the mesh's
socket "BirdPerch0", if nothing is within 800 units above it. STUI_CritterSpawnTable_MultiBirdPerches: crow 1, gull 5 (bats left out: no clips
here). DCR_AIAgent_Crow_POIPerch: the next one after 300 s. It sits, sees and flees as birds.py's birds on the ground.
MEASURED from the game's own house plans (data/building.json): a high roof rises 200 on 2 m, a low one 100, along its own x. Where the
socket of the mesh is, is not in our files: the bird sits on the middle of the upper edge (INFERRED, a hidden run shows whether its feet touch).
OURS: every roof piece that is drawn counts and not only the two "top" ones, the highest first; at most BIRDS at a time; it comes while nobody
is within 60 m, so nobody sees it appear, and flies when its roof is taken down. A dead one slides down the slope and falls beside the
house (the game's body is a ragdoll), so it can be reached. Nothing is saved: it is an animal of the wild."""
from __future__ import annotations

import logging
import math
import random

from .. import switches
from . import birds, build_place, footing
from .npc import FRAME_SECONDS

log = logging.getLogger("ds.roof_birds")

SWITCH = "ALTA_ROOF_BIRDS"
WEIGHTS = {"crow": 1.0, "gull": 5.0}                     # READ
REST = 300.0                                             # READ: seconds until the next one
BIRDS, APART = 2, 300.0                                  # OURS: at a time; between two
UNSEEN, FORGET = 6_000.0, 30_000.0                       # OURS: nobody nearer when it comes; farther than that it is forgotten
ABOVE = 800.0                                            # READ: free above it
HOP = 200.0                                              # OURS: how fast a dead one leaves the ridge upwards


def on() -> bool:
    return switches.on(SWITCH, other=True)


def ridge(piece) -> tuple | None:
    """((x, y, z), (x, y) one step down the slope) of a roof piece's upper edge; None: no sloping roof piece."""
    name = build_place.short(piece.key)
    if not name.startswith(("roof_high_", "roof_low_")):
        return None
    if "ridge_cap" in name or name.endswith("top_cap"):
        return None                                      # which way they lie is not known
    run = 200.0 if name.endswith("_half") else 400.0
    rise = run if name.startswith("roof_high") else run / 2
    x, y = piece.spot(run, -piece.y / 2)
    x0, y0 = piece.spot(run - 1.0, -piece.y / 2)
    return (x, y, piece.at[2] + rise), (x0 - x, y0 - y)


def drawn(b) -> list:
    """The pieces that stand and are seen (a house's piece without a picture is only in its plan)."""
    seen = {tuple(round(v) for v in b.world.things[n].place) for parts in b.parts.values() for n in parts if n in b.world.things}
    seen |= {tuple(round(v) for v in b.world.things[n].place) for n in b.parts if n in b.world.things}
    return [p for p in build_place.standing(b) if p.number is not None or tuple(round(v) for v in p.at) in seen]


def perches(b) -> list[tuple]:
    """[((x, y, z), way down)], the highest first."""
    pieces = drawn(b)
    out = [r for r in map(ridge, pieces) if r is not None]
    covers = [p for p in pieces if p.kind in ("floor", "roof")]
    return sorted((r for r in out if not any(10.0 < p.at[2] - r[0][2] < ABOVE and p.covers(*r[0][:2]) for p in covers)), key=lambda r: (-r[0][2], r[0][:2]))


class RoofBird(birds.Bird):
    """A bird whose ground is the ridge while it sits there."""
    perch, down, edge, fell = None, (1.0, 0.0), 400.0, False

    def sits_on(self, perch, down, edge: float) -> None:
        self.perch, self.down, self.edge = perch, down, edge

    def under(self, x: float, y: float) -> float:
        if self.perch is not None and not self.fell and math.dist((x, y), self.perch[:2]) < 50.0:
            return self.perch[2]
        return super().under(x, y)

    def die(self, frame: int) -> bool:
        if self.perch is None or self.flies(frame):
            return super().die(frame)
        pose = self.pose(frame)
        (x, y, z), self.fell = pose[0], True
        tips = footing.fall_of(self.creature) or {**self.moves["death"], "tip": 90.0, "lift": 10.0}
        low = birds.Bird.under(self, x + self.down[0] * self.edge, y + self.down[1] * self.edge)
        t = (HOP + math.sqrt(HOP ** 2 + 2 * birds.FALL * max(0.0, z - low))) / birds.FALL
        v = self.edge * birds.DRAG / (1.0 - math.exp(-birds.DRAG * t))
        self.drop = birds._Drop(frame, pose, (self.down[0] * v, self.down[1] * v, HOP), self, tips["lift"] * self.size)
        x, y, _ = self.drop.place(self.drop.seconds)
        self._fallen = (frame, (x, y, self.under(x, y)), pose[1], tips, 0.0)
        return True


class Roofs:
    """One of life.Life's managers."""

    def __init__(self, server, game, seed: int = 0) -> None:
        self.server, self.game, self.life = server, game, game.life
        self.rng, self.members = random.Random(f"{seed} roofs"), {}
        self._next, self._rests, self._of, self._perches = 0.0, 0.0, None, []
        self._game = self.life.world.things

    def perches(self) -> list:
        b = getattr(getattr(self.life.world, "placing", None), "building", None)
        if b is None:
            return []
        now = (id(b), tuple(b.placing.up.items()), sum(map(len, b.parts.values())))
        if now != self._of:                              # only when something was built or taken
            self._of, self._perches = now, perches(b)
        return self._perches

    def step(self, clock: float, x: float, y: float) -> None:
        if not on() or clock < self._next or self.life.world.things is not self._game:
            return
        self._next, frame = clock + 1.0, int(clock / FRAME_SECONDS)
        there = self.perches()
        for one in list(self.members):
            mover = one.mover
            if mover.over(frame) or math.dist(mover.home[:2], (x, y)) > FORGET or not any(r is one for _, r in self.life.grid.near(x, y, FORGET * 2)):
                self.life.interest.hide_one(one)
                self.life.grid.remove(one)
                del self.members[one]
                self._rests = clock + REST
            elif not mover.flies(frame) and not mover.dead and not any(math.dist(mover.perch, at) < 5.0 for at, _ in there):
                mover.take_off(frame)                    # its roof is gone
        if clock < self._rests or len(self.members) >= BIRDS:
            return
        for at, down in there:
            far = math.dist(at[:2], (x, y))
            if far < UNSEEN or far > FORGET / 2 or any(math.dist(at, m.mover.perch) < APART for m in self.members):
                continue
            one = self.born(at, down, clock)
            if one is not None:
                self.members[one] = None
                self.life.grid.put(one, *at[:2])
                self._rests = clock + REST
                log.info("[ROOF] a %s sits on the roof, %.0f m away", one.spawn.recipe, far / 100)
            return

    def _edge(self, at, down) -> float:
        """How far it is from the ridge down the slope until nothing is under it."""
        b = self.life.world.placing.building
        pieces, far = [p for p in drawn(b) if p.kind in ("floor", "roof")], 100.0
        while far < 2_000.0 and any(p.covers(at[0] + down[0] * far, at[1] + down[1] * far) for p in pieces):
            far += 50.0
        return far + 100.0

    def born(self, at, down, clock: float):
        from . import animals, habitat
        from .life import Resident
        kind = self.game.pick(WEIGHTS, self.game.land.facts(*at[:2]))
        name = habitat.recipe(kind, {}) if kind else ""
        if name not in self.game._made:
            return None
        spawn, creature, gait, posed = self.game._made[name]
        mover = RoofBird(at, self.rng.uniform(-180.0, 180.0), gait, self.rng.getrandbits(32), int(clock / FRAME_SECONDS), self.game.ground, creature,
                         animals.size_of(creature, spawn))
        mover.sits_on(at, down, self._edge(at, down))
        mover.herd = object()
        return Resident(spawn, mover, creature.get("health"), posed)


def joined(server) -> None:
    """Called by build_tools.joined."""
    life = getattr(getattr(server, "world", None), "life", None)
    if not on() or life is None or any(isinstance(m, Roofs) for m in life.managers):
        return
    from .small_game import SmallGame
    game = next((g for m in life.managers if isinstance(g := getattr(getattr(m, "make", None), "__self__", None), SmallGame)), None)
    if game is None:
        log.warning("[ROOF] no birds on roofs: they need ALTA_SMALL_GAME=1 and animals that walk about")
        return
    life.managers.append(Roofs(server, game))
