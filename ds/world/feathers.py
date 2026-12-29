"""The burst of feathers of a shot bird (swarm 14, worker 13, 25 December 2026). OFF BY DEFAULT. NEVER IN A GAME YET.

  ALTA_BIRD_FEATHERS=1     the game's own effect, once, where a bird or a bat was killed; needs ALTA_SMALL_GAME=1

READ: DR_AIBirdDeath [13][14]: when a bird is killed the effect Self().IAIBird.OnDeathEffect is played once at its body. Every bird
(DCR_AIAgent_BirdNew) has NS_Bird_Feathers, a bat (DCR_AIAgent_Bat) NS_Blood_Bat (all_DCR.txt).
SENT: one DR_OutroVFX that stands there and is told once "play where you stand": the form of the player's own muzzle flash
(own_shot.py, SEEN, run 012614). New: neither effect has a number in the game's dictionary, so its asset is announced, as
sound.py does for sounds; an effect's was never announced before. The file names are the game's own list of files.
Not here: the effect stays where the bird was hit, it does not fall with the body (READ: SceneParent is the body's scene)."""
from __future__ import annotations

import logging
import math
from types import SimpleNamespace

from .. import switches

log = logging.getLogger("ds.feathers")

SWITCH = "ALTA_BIRD_FEATHERS"
VFX_SCRIPT, VFX_MEMBERS, VFX_EFFECT = 2530, 5, 4         # READ DR_OutroVFX: five variables in Remote form, Effect is member 4
MOVES = 0.15                                             # OURS, as sound.MOVES: a helper stands there so long before it is told
FAR = 9_000.0                                            # OURS, as sound.HEARD: farther from the player nothing is told
# (the effect, the entity that plays it, the number it is announced by)
FEATHERS = "/Game/Alta/VFX/Impacts/BirdDeath/NS_Bird_Feathers", 12520, 27320
BLOOD = "/Game/Alta/VFX/Particles/Blood/NS_Blood_Bat", 12521, 27321


class Effect:
    """One effect of the game that ends by itself, played at places: one helper, made at the first time. fish_schools.py has it too."""

    def __init__(self, world, path: str, entity: int, number: int) -> None:
        self.world, self.producer = world, world.producer
        self.path, self.entity, self.number = path, entity, number
        self.spot, self.gun, self.failed, self.told = (0.0, 0.0, 0.0), None, False, 0
        self.announced = False

    def _make(self) -> None:
        from . import own_shot, producer, weapons
        name = self.path.rsplit("/", 1)[-1]
        known = weapons.asset_number(self.path)
        if known is None:
            asset = producer.ds_asset_id(f"{self.path}.{name}")
            mine = self.number not in producer.ANNOUNCED     # two effects may share a number: the first one takes it back
            if producer.ANNOUNCED.setdefault(self.number, asset) != asset:
                raise ValueError(f"the number {self.number} is taken")
            self.announced = mine                        # as long as the helper's data may name it: this connection
        else:
            self.number = known
        part = own_shot.PARTS["flash"][0], VFX_SCRIPT, VFX_MEMBERS, VFX_EFFECT, self.entity
        self.gun = own_shot.make(SimpleNamespace(world=self.world, pitch=0.0, yaw=0.0), {"it": part}, lambda: self.spot)["it"]
        log.info("[EFFECT] the helper for %s is in the world (entity %d)", name, self.entity)

    def play(self, place) -> bool:
        """-> it is on its way to the game."""
        from . import own_shot
        world, player = self.world, self.world.player
        if self.failed or self.producer is not world.producer or player is None or math.dist(place, player.position) > FAR:
            return False
        self.spot = spot = tuple(float(v) for v in place)
        if self.gun is None:
            try:
                self._make()
            except Exception as ex:  # noqa: BLE001 - no effect is better than no kill
                log.warning("[EFFECT] %s is left out: %s: %s", self.path.rsplit("/", 1)[-1], type(ex).__name__, ex)
                self.failed = True
                self.over()
                return False

        def tell() -> None:
            from .inventory import AssetRef
            if self.producer is not world.producer or self.spot != spot:
                return                                   # the join before, or a later one has moved it on already
            self.gun.values[VFX_EFFECT] = AssetRef(self.number)
            self.gun.fire(max(1, world.producer.frame_index + 1), 0, 0, 0.0)
            self.told += 1
        world.at(world.clock + MOVES, lambda: own_shot.when_there(world, [self.entity], tell, self.path.rsplit("/", 1)[-1]))
        return True

    def over(self) -> None:
        """Another game came in: nothing names the number any more."""
        from . import producer
        if self.announced:
            producer.ANNOUNCED.pop(self.number, None)
            self.announced = False


class Feathers:
    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.effects = {True: Effect(self.world, *BLOOD), False: Effect(self.world, *FEATHERS)}

    def killed(self, _what: str, facts: dict) -> None:
        from . import animals, birds
        from .spawns import RECIPES
        if getattr(self.server, "feathers", None) is not self or not switches.on(SWITCH) or facts.get("kind") != "animal":
            return
        recipe = RECIPES.get(facts.get("who"))
        creature = animals.creature_of(recipe) if recipe is not None else None
        if birds.moves_of(creature) is None or not facts.get("place"):
            return
        self.effects["_Bat" in creature["dcr"]].play(facts["place"])


def joined(server) -> Feathers | None:
    """At each join, by name in ds/server.py _join_windows."""
    from . import events
    old = getattr(server, "feathers", None)
    if old is not None:
        events.forget(old.killed)
        for effect in old.effects.values():
            effect.over()
    server.feathers = None
    if not switches.on(SWITCH):
        return None
    server.feathers = new = Feathers(server)
    events.listen(new.killed, "kill")
    return new
