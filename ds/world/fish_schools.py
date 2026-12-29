"""A mark on the water where a school of fish is (swarm 14, worker 13, 25 December 2026). OFF BY DEFAULT. NEVER IN A GAME YET.

  ALTA_SCHOOLS=splash      a splash of the game's now and then where the school is
  ALTA_SCHOOLS=spot        the game's own thing, its fishing spot, with its rings on the water and its sound
  ALTA_SCHOOLS=1           means splash. Needs ALTA_FISHING=1: fishing.py says where a school is and how many fish are left.

READ (DR_FishingSpot.txt, DCR_FishingSpot_T1 in all_DCR.txt): root script 3695 draws Self().IFishingSpot.VFX, which the recipe has as
NS_Fishing_AOE, at its place ([1], no condition) and plays the loop AAE_Wpn_FishingRod_FishingSpot_Lp there ([2]); "the client does
not predict it". It has 3 to 6 fish, a size of 300 and drifts a little ([6] to [17]); here it stands still.
SENT for spot: a thing of the world like the others, its recipe by its row in the game's table (data/recipe_guids.json), the recorded
Remote layout (13 bits, 2 variables): bit 0 (its values have come in), SceneHandle, FishRemaining. The effect comes from the
recipe, so nothing is announced. INFERRED: that the values of the recipe alone are enough for IFishingSpot.VFX.
SENT for splash: feathers.Effect with NS_Fishing_Buoy_Entry, which the game itself plays ONCE at a cast and at a jumping fish
(DR_Component_AttackType_Fishing [125][143][145]). NS_Fishing_AOE is not played that way: it is an effect that stays, and
nothing could take it away again."""
from __future__ import annotations

import logging
import math
import random

from .. import switches

log = logging.getLogger("ds.fish_schools")

SWITCH, STEPS = "ALTA_SCHOOLS", ("splash", "spot")
SPLASH = "/Game/Alta/VFX/Particles/Interaction/Fishing/NS_Fishing_Buoy_Entry"
HELPERS, SPLASH_NUMBER = (12522, 12523), 27322           # one for each school: there are two at most (data/fishing.json "most")
EVERY, WITHIN = (2.0, 4.0), 200.0                        # OURS: seconds between two splashes, how far from the middle
KEY = "fishing_spot"
_FOLDER = "/Game/Alta/Gameplay/Systems/Fishing/"
GUID = "5bd361019329c84fb7cc07658ee197a5"                # READ all_DCR.txt, DCR_FishingSpot_T1
ROOT, SHAPE, SCENE, FISH, VALUES_IN = 3695, (13, 2), 0, 1, 1


def step() -> str:
    said = switches.text(SWITCH).strip().lower()
    return said if said in STEPS else "splash" if said in switches.ON_WORDS else ""


def spot_spawn(place, left: int):
    """The game's own fishing spot as a thing of the world. Raises when something of it is not known."""
    from . import spawns
    recipe = spawns.RECIPES.get(KEY) or spawns._r(KEY, "prop", _FOLDER + "DCR_FishingSpot_T1", _FOLDER + "DR_FishingSpot", GUID)
    if spawns.root_script_netid(recipe) != ROOT or spawns.guid_row(recipe) is None or not spawns.interface_count(recipe.guid_bytes):
        raise ValueError("the fishing spot's script or recipe is not the one that was read")
    spawns.RECIPES[KEY] = recipe
    ds = spawns.script_data(recipe)
    state = ds["instances"][0]["state"] if ds else {}
    if (state.get("branch_bits"), state.get("var_members")) != SHAPE:
        raise ValueError(f"no recorded layout of script {ROOT}")
    state.update(branch_value=VALUES_IN, var_values={SCENE: spawns.OwnState(1), FISH: float(left)})
    return spawns.Spawn(KEY, tuple(place), ds=ds)


class Schools:
    def __init__(self, server, fishing) -> None:
        self.server, self.world, self.fishing = server, server.world, fishing
        self.marks: dict[int, dict] = {}                 # id of the school -> {"spot", "thing"} or {"spot", "effect", "next"}
        self.effects: list = []
        self.rng, self.failed = random.Random(5), False

    def look(self) -> None:
        """After every step of the fishing: the marks are where the schools are, and nowhere else."""
        how, spots = step(), [] if self.fishing.ended else self.fishing.spots
        here = {id(spot): spot for spot in spots} if how and not self.failed else {}
        for key in [k for k, mark in self.marks.items() if here.get(k) is not mark["spot"]]:
            self._gone(self.marks.pop(key))
        for key, spot in here.items():
            if key not in self.marks:
                mark = self._new(how, spot)
                if mark is None:
                    return
                self.marks[key] = mark
            self._splash(self.marks[key])

    def _place(self, at) -> tuple:
        from .fishing import _water_height
        return at[0], at[1], _water_height(self.fishing.place, *at)

    def _new(self, how: str, spot: dict) -> dict | None:
        if how == "spot":
            try:
                number = self.world.add_thing(spot_spawn(self._place(spot["at"]), spot["left"])).number
            except Exception as ex:  # noqa: BLE001 - no room, no layout: the banner says where it is
                self.failed = True
                log.warning("[FISH] a school is not shown: %s: %s", type(ex).__name__, ex)
                return None
            log.info("[FISH] the school is entity %d", number)
            return {"spot": spot, "thing": number}
        from .feathers import Effect
        if not self.effects:
            self.effects = [Effect(self.world, SPLASH, entity, SPLASH_NUMBER) for entity in HELPERS]
        busy = [mark.get("effect") for mark in self.marks.values()]
        return {"spot": spot, "effect": next((e for e in self.effects if e not in busy), None), "next": self.world.clock}

    def _splash(self, mark: dict) -> None:
        if mark.get("effect") is None or self.world.clock < mark["next"]:
            return
        mark["next"] = self.world.clock + self.rng.uniform(*EVERY)
        far, way = WITHIN * math.sqrt(self.rng.random()), self.rng.uniform(0.0, 2 * math.pi)
        x, y = mark["spot"]["at"]
        at = x + far * math.cos(way), y + far * math.sin(way)
        mark["effect"].play(self._place(at if self.fishing.place.wet(*at) else (x, y)))

    def _gone(self, mark: dict) -> None:
        thing = self.world.things.get(mark.get("thing"))
        if thing is not None and thing.key == KEY:
            self.world.remove_thing(mark["thing"])

    def over(self) -> None:
        for mark in self.marks.values():
            self._gone(mark)
        self.marks.clear()
        for effect in self.effects:
            effect.over()


def joined(server) -> Schools | None:
    """At each join, by name in ds/server.py _join_windows."""
    old, fishing = getattr(server, "fish_schools", None), getattr(server, "fishing", None)
    server.fish_schools = None
    if old is not None:
        old.over()                                       # a world that is kept would keep the mark too
    if not step() or fishing is None:
        return None
    server.fish_schools = new = Schools(server, fishing)
    shown = fishing.show

    def show(cast) -> None:
        try:
            shown(cast)
        finally:
            new.look()
    fishing.show = show
    return new
