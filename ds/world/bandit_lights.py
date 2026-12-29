"""Lanterns and torches in the hands of bandits at night (swarm 13, 25 December 2026). NEVER SENT to a game: a hidden run of its own first.

    ALTA_BANDIT_LIGHTS=mesh   at night a calm bandit holds a lantern (a bow man a torch) and stands and walks with it. No light yet
    ALTA_BANDIT_LIGHTS=1      the same, and it shines: both lights of the game's own, the torch's flame and its sound
Needs ALTA_BANDITS_FIGHT and ALTA_BANDITS_WALK. Nothing without it.

READ (emulator_out/swarm4/game-side/reader/out): DR_Component_AILight (script 251), a part of every armed man's recipe:
DCR_Component_AI_Torch of the bow men, DCR_Component_AI_Lantern of all others. He takes it when somebody asks for it and it is neither
day nor twilight; a man on patrol asks every second time, one who walks about when nobody within 30 m has one. In combat and when he is
knocked down he drops it. The light: 50000, radius 20 m and 3250 degrees at a lantern, 12 m at a torch.
MEASURED: the clips (clips_pistol.txt, clips_other.txt), their seconds and travel.
HOW IT IS SENT: one instance more in the script data of the man, in the form of his gun (people.add_scripts, SEEN), with kinds of data that
torch.py has sent (SEEN): the record of a light, words and meshes of the dictionary, a link to its own state 13. INFERRED: the bits, read as
those of the guns: 0 he has a body; 4 and 5 somebody asks; 6 he holds it; 21 the second of waiting is over.
OURS: the light goes out and is gone, where the game lets it fall; it is taken and put away while he stands."""
from __future__ import annotations

import logging
import math
import random

from .. import switches
from . import habitat, hooks, patrol, people

log = logging.getLogger("ds.bandit_lights")

SWITCH, ORDER = "ALTA_BANDIT_LIGHTS", 61                 # behind bandit_camps.py (60) in the same lists
SCRIPT, MEMBERS, BITS = 251, 12, 25                      # READ; the recorded layout must say the same
ON = 1 << 0 | 1 << 4 | 1 << 5 | 1 << 6 | 1 << 21
ACTIVE, PASSIVE, SOCKET, EFFECT_SOCKET, HANDLE, GRAPH, EFFECT, MESH, SOUND, MESH_STATE = 0, 1, 2, 3, 4, 5, 6, 7, 9, 13
ALONE, HALF, EVERY = 3_000.0, 0.5, 0.25                  # READ, READ, OURS (seconds between two looks)
AGAIN = 10.0                                             # READ: the wait before he may change his mind
FLAME, TORCH_SOUND = 3671, 1466                          # torch.py, torch_more.py
_A = "/Game/Alta/Animations/AI/"
_LINE = [n / 20 for n in range(21)]                      # how the travel is spread over the time was not measured: evenly


def _clip(path: str, number: int, seconds: float, travel: float | None = None) -> dict:
    return {"clip": _A + path, "id": number, "seconds": seconds, **({} if travel is None else {"travel": travel, "way": _LINE})}


_P, _R, _B = "Pistol/Patrol/CLP_CHAR_AI_Pistol_Patrol_", "Rifle/Patrol/CLP_CHAR_AI_Patrol_Rifle_", "Bow/Patrol/CLP_CHAR_"
_LONG = {"idle": _clip(_R + "Idle_Lantern", 227963713885791, 38.0), "walk_start": _clip(_R + "Walk_F_Start_Lantern", 7417256364479, 2.9, 108.1),
         "walk": _clip(_R + "Walk_F_Lantern", 226036256649871, 5.0667, 297.9), "walk_stop": _clip(_R + "Walk_Stop_Lantern", 133914651998151, 1.7, 11.1),
         "rate": 0.8163}
MOVES = {
    "pistol": {"idle": _clip(_P + "Idle_Lantern", 15421141386966, 1.0), "walk_start": _clip(_P + "Walk_Start_Lantern", 130329518338662, 0.6333, 15.4),
               "walk": _clip(_P + "Walk_Lantern", 147550278247134, 5.1, 275.2), "walk_stop": _clip(_P + "Walk_Stop_Lantern", 4096825692166, 0.9333, 33.7),
               "rate": 0.8889},
    "carbine": _LONG, "shotgun": _LONG,             # and the breech-loader, which people.py stands like a carbine
    "bow": {"idle": _clip(_B + "AI_Bow_NC_Idle_OneHand_Torch", 280166903097793, 1.6667),
            "walk_start": _clip(_B + "Ai_Bow_NC_Walk_Start_F_OneHand_Torch", 176364925656065, 0.9, 0.0),
            "walk": _clip(_B + "Ai_Bow_NC_Walk_F_OneHand_Torch", 55676158454977, 1.6, 148.1),
            "walk_stop": _clip(_B + "Ai_Bow_NC_Walk_Stop_F_OneHand_Torch", 86800389550921, 2.7333, 0.0), "rate": 0.5187}}      # 48 units a second, READ
_checked: dict = {}


def level() -> str:
    said = switches.text(SWITCH).strip().lower()
    return "mesh" if said == "mesh" else "all" if switches.is_on(said) else ""


def moves_of(gun: str) -> dict | None:
    """`gun`: his stance in people.py. None when a clip would not be sent under the number that was measured: he has no light then."""
    if gun not in _checked:
        row = MOVES.get(gun)
        good = row is not None and all(people.clip_number(c["clip"]) == c["id"] for c in row.values() if isinstance(c, dict))
        if row is not None and not good:
            log.warning("[LIGHT] nobody with a %s has a light: a clip has another number", gun)
        _checked[gun] = row if good else None
    return _checked[gun]


def script(gun: str, shines: bool, number: int, instance: int) -> dict | None:
    """The values of script 251 for one man; None when a word or a mesh has no number."""
    from .animals import Vector
    from .body_anim import dictionary_number
    from .inventory import AssetRef, StructOf
    from .party_frame import Color
    from .producer import NodeHandle, Text
    from . import torch as T
    from . import torch_more as M
    from .weapons import asset_number
    torch = gun == "bow"
    _, mesh, graph = T.LIGHTS["torch" if torch else "weapon_lantern"]
    names = {SOCKET: "attach_torch_r" if torch else "attach_lantern_l", EFFECT_SOCKET: "Head" if torch else "Light"}
    words, assets = {k: dictionary_number(w) for k, w in names.items()}, {MESH: asset_number(mesh), GRAPH: asset_number(graph)}
    if None in (*words.values(), *assets.values()):
        return None
    values = {**{k: Text(n) for k, n in words.items()}, **{k: AssetRef(n) for k, n in assets.items()}, HANDLE: NodeHandle(number, instance, MESH_STATE)}
    if not shines:
        return values

    def light(place, strength: float, radius: float, size: float, shadows: bool):
        return StructOf(*T.LIGHT_SOURCE, {M.PLACE: Vector(place), M.SOCKET: Text(words[EFFECT_SOCKET]), M.INTENSITY: strength, M.COLOUR: Color(255, 255, 255),
                                          M.RADIUS: radius, M.DRAW: 8_000.0, M.FADE: 6_000.0, M.SOURCE: size, M.TEMPERATURE: 3_250.0,
                                          **({M.SHADOWS: True} if shadows else {})})
    if torch:
        values.update({PASSIVE: light((0.0, -35.0, 0.0), 50_000.0, 1_200.0, 24.0, True), EFFECT: AssetRef(FLAME), SOUND: AssetRef(TORCH_SOUND)})
    else:
        values.update({ACTIVE: light((27.8, -56.0, -42.8), 50_000.0, 2_000.0, 1.0, True), PASSIVE: light((2.4, 9.8, -35.7), 5_000.0, 500.0, 5.0, False)})
    return values


class Lights:
    def __init__(self, fighters, rng=None) -> None:
        self.them, self.combat, self.world, self.rng = fighters, fighters.combat, fighters.world, rng or random.Random()
        self.lit: dict = {}                              # number of a man -> the moves he had before
        self.asked: dict = {}                            # number of a man -> when he thinks about it again
        self.slow, self.bad = 0.0, set()

    def hang(self) -> None:
        hooks.on(self.them, "step", "bandits.step").add(self.after_step, order=ORDER, name="lights", kind="after", replace=True)
        hooks.on(self.them, "_stroll", "bandits._stroll").add(self.after_stroll, order=ORDER, name="lights", kind="after", replace=True)

    def night(self) -> bool:
        return habitat.sky(habitat.now(self.world)).night

    def after_step(self, dt: float) -> None:
        """In a fight, dead, or by day: it is gone."""
        self.slow += dt
        if self.slow < EVERY and not any((mind := self.them.minds.get(n)) is None or mind.alert for n in self.lit):
            return
        self.slow, night = 0.0, self.night()
        for number in list(self.lit):
            mind, thing = self.them.minds.get(number), self.world.things.get(number)
            if thing is None:
                del self.lit[number]
            elif mind is None or mind.alert or not night:
                self._put(thing, None)
                del self.lit[number]
                self.asked[number] = self.world.clock + AGAIN
        for number in [n for n in self.asked if n not in self.them.minds]:
            del self.asked[number]

    def after_stroll(self, mind) -> None:
        walk, number = mind.thing.entity.stance.stroll, mind.thing.number
        if not isinstance(walk, patrol.Stroll) or mind.sniper:
            return
        holds = people.table()["people"][mind.name]["stance"]
        moves = moves_of(holds)
        if number in self.lit:
            if walk.moves is not moves:
                self._holds(walk, moves)                 # a new way about: with the light in his hand
            return
        now = self.world.clock
        if walk.moves is moves:                          # put out while he stood there
            self._holds(walk, patrol.moves_of(holds))
        if moves is None or now < self.asked.get(number, 0.0) or not self.night() or isinstance(walk.steps[-1], patrol._Walk):
            return
        self.asked[number] = now + AGAIN
        x, y = mind.thing.place[:2]
        if getattr(walk, "kind", "") == "patrol":
            wants = self.rng.random() < HALF             # READ
        else:
            wants = not any(math.dist(self.them.minds[n].thing.place[:2], (x, y)) < ALONE for n in self.lit if n in self.them.minds)
        if wants and self._put(mind.thing, holds):
            self.lit[number] = True
            self._holds(walk, moves)

    @staticmethod
    def _holds(walk, moves) -> None:
        step = walk.steps[-1]
        if moves is None or isinstance(step, patrol._Walk):
            return                                       # he ends his walk as he began it
        if step.clip is walk.moves["idle"]:
            step.clip = moves["idle"]
        walk.moves = moves

    def _put(self, thing, gun: str | None) -> bool:
        """Into his script data or out of it, and all of it is sent once more, as with a shot (gunfire.py)."""
        entity = thing.entity
        rows = getattr(entity, "ds_instances", None)
        if not rows or not callable(getattr(entity, "ds_lost", None)):
            return False
        try:
            if gun is None:
                at = next((n for n, row in enumerate(rows) if row.get("script") == SCRIPT), None)
                if at is None:
                    return False
                del rows[at]
            else:
                from . import script_state, sim, spawns
                shape = script_state.state_for(sim.ADIC_RECORDS[SCRIPT], entity.ds_form.get("mode", spawns.SYNC_REMOTE))
                if shape is None or shape["branch_bits"] != BITS or shape["var_members"] != MEMBERS:
                    raise ValueError("script 251 is recorded with another shape")
                number = max(row["id"] for row in rows) + 1
                values = script(gun, level() == "all", thing.number, number)
                if values is None:
                    raise ValueError("a word or a mesh has no number in the dictionary")
                row = dict(rows[0], id=number, script=SCRIPT, state=dict(shape, branch_value=ON, var_values=values))
                form = entity.ds_form                    # written once and thrown away: what cannot be written is never put there
                spawns.encode_ds_data([*rows, row], form.get("mode", spawns.SYNC_REMOTE), 0, form.get("guid_index"), form.get("guid_count"))
                rows.append(row)                         # the gun's place in the list stays (gunfire.at)
            entity.ds_lost(True)
            log.info("[LIGHT] entity %d %s", thing.number, "puts his light away" if gun is None else "has a torch" if gun == "bow" else "has a lantern")
            return True
        except Exception as ex:  # noqa: BLE001 - he goes about in the dark
            if repr(ex) not in self.bad:
                self.bad.add(repr(ex))
                log.warning("[LIGHT] entity %d has no light: %s: %s", thing.number, type(ex).__name__, ex)
            return False


def hang(fighters, rng=None) -> Lights | None:
    """HOOK combat.from_env, behind bandit_camps.hang. None without the switch."""
    if not level() or fighters is None:
        return None
    if not hasattr(fighters, "_home_now") or fighters.land is None or not fighters.walks:
        log.warning("[LIGHT] %s needs ALTA_BANDITS_FIGHT=1 and ALTA_BANDITS_WALK=1: nothing of it", SWITCH)
        return None
    made = fighters.lights = Lights(fighters, rng)
    made.hang()
    return made
