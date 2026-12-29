"""People: bandits, the target dummy and shopkeepers.

ALTA_PEOPLE says how much of them the game is told when one is put in the world with its script data
(ALTA_SPAWNS="bandit_pistol_t2+@400,0,0,180|vendor_stable+@400,200,0,0"). Off unless it is set. Words, "," between them:
  look   the body only: head, hair, clothes. For looking for faults: nothing moves a bandit then
  live   everything: a bandit holds his gun and stands as the server says, a shopkeeper does his idle movements ("on" too)
  pose   look, and the server says which clip a bandit plays (standing), as it does for the player's body at rest
SEEN on 22 December, run 161939 (live and pose): seven people dressed, pistol, shotgun, carbine and bow in the hands. Without the
pose (run 161752) a bandit stands with his arms spread and no gun in his hand: the game does not move him by itself. So live
brings the pose along. A shopkeeper looks to the side opposite to his yaw (runs 161752, 161939, 162232), a bandit does not.

data/people.json (made from the game's own files by emulator_out/swarm2/npcs/tools/make_people.py; the evidence is in
NOTES.md of that folder) holds every person with outfit, animation graph and gun, and where shopkeepers stand in a town.

How a person is made (READ, 22 December 2026). Nothing is a separate entity: all of it is script instances on one.
  DR_Component_CharacterLook (368) draws the body. Its variable 0 is the finished outfit, a list of parts with their colour
      tags; the server picks it. The game's own server throws dice for every person (1463d7940), here Outfit does. Bit 1
      runs state 3, the body, which hangs the parts on.
  DR_AIAgent (31) and DR_WorldVendor (2301) are the root scripts. Without any bit set they draw nothing and hide nothing.
      Their "I3PVisuals" tells other scripts which body the person has; the gun looks there for a hand to hang on.
  DR_AI_Pistol and its like draw the gun. The game has no child entity for it.
Some parts have no number in the game's dictionary and cannot be named in a message; the choice leaves them out.
"""
from __future__ import annotations

import json
import logging
import math
import os
import random
from dataclasses import dataclass
from pathlib import Path

from . import producer as P
from .npc import FRAME_SECONDS
from .. import switches

log = logging.getLogger("ds.people")

PEOPLE_FILE = Path(__file__).resolve().parents[2] / "data" / "people.json"
WORDS = ("look", "live", "pose")
POSE_BITS = 300                                      # a pose adds 289 bits to a turned thing's place (as in animals.py)

LOOK = 368                                           # NetId of the body's script
LOOK_BRANCH = 1 << 1                                 # "the outfit is known"
BODY = 3                                             # its state that draws the body
OUTFIT, BODY_SCENE, GRAPH, BODY_SCALE, FEMALE, VENDOR = 0, 1, 2, 7, 8, 9     # its variables
OUTFIT_TYPE, PART_TYPE = (524, 2), (525, 2)          # STU_LookDefInstance {parts, tags}, STU_LookDefMMO {part, tags}

AGENT, SHOP = 31, 2301                               # NetIds of the root scripts
# DR_AIAgent: 51, 52 alive and wanted, 68 Visible, 73 "the body is known", 76 and 77 what it tells other scripts
# (I3PVisuals, root scene), 80 "has an outfit": without it the script draws an animal's body. 69 stays 0: "not granted".
AGENT_BRANCH = 1 << 51 | 1 << 52 | 1 << 68 | 1 << 73 | 1 << 76 | 1 << 77 | 1 << 80
AGENT_BODY, AGENT_GRAPH, AGENT_HIT_VOLUMES, AGENT_SCALE = 13, 16, 18, 23
HIT_VOLUMES = "/Game/Alta/Characters/Player/Player_Male_A/HV_Player.HV_Player"      # people have the player's
# DR_WorldVendor: 5 open, 8 the town is awake, 16 looks about (its idle data), 18 I3PVisuals, 19 root scene.
SHOP_BRANCH = 1 << 5 | 1 << 8 | 1 << 16 | 1 << 18 | 1 << 19
SHOP_TYPE, SHOP_BODY, SHOP_IDLE_SEED, SHOP_FEMALE = 3, 4, 7, 9
GENERIC = 6130                                       # the text "Generic" in the dictionary


@dataclass(frozen=True)
class Gun:
    """A gun's script: its NetId, the bits that lead to the state that draws it (healthy; somebody asks for the weapon;
    it is the one in use; the bit "hide it" stays 0), that state, and the variable that holds the link to it."""
    script: int
    branch: int
    mesh: int
    handle: int = 1


GUNS = {"pistol": Gun(587, 1 << 43 | 1 << 44 | 1 << 45, 58), "carbine": Gun(548, 1 << 58 | 1 << 59 | 1 << 60, 74),
        "shotgun": Gun(509, 1 << 20 | 1 << 21 | 1 << 22, 25), "bow": Gun(217, 1 << 44 | 1 << 45 | 1 << 46, 54),
        "named": Gun(138, 1 << 36 | 1 << 37 | 1 << 38, 50, handle=2)}
NAMED_ANIMATION, NAMED_MESH, ANIMATION_TYPE = 0, 5, (757, 9)       # variables of 138, which any gun can use

_AI = "/Game/Alta/Animations/AI/"
# Standing still: clip and its seconds (READ from the clips; the first is the player's own, SEEN in the game).
STANDING = {None: ("/Game/Alta/Animations/3P/Weapons/Shared_1H/Unarmed/CLP_CHAR_C3P_Human_S1H_Unarmed_NC_Idle", 2.0),
            "pistol": (_AI + "Pistol/Alert/CLP_CHAR_AI_Pistol_Alert_Idle", 4.6),
            "carbine": (_AI + "Rifle/Patrol/CLP_CHAR_AI_Patrol_Rifle_Idle", 38.0),
            "bow": (_AI + "Bow/Alert/CLP_CHAR_AI_Bow_Alert_Idle", 8.7)}
STANDING["shotgun"] = STANDING["carbine"]

_table: dict = {}
_numbers: dict = {}                                  # asset path -> number in the dictionary, or None
_made: dict = {}                                     # Guid -> how many of them were made, so that they differ
_told: set = set()


def table() -> dict:
    """data/people.json; empty when it is missing."""
    if not _table:
        try:
            _table.update(json.loads(PEOPLE_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError) as ex:
            log.warning("no people: %s: %s", type(ex).__name__, ex)
            _table.update(people={}, looks={}, posts={})
        _table["by_guid"] = {p["guid"]: p for p in _table["people"].values()}
    return _table


def words() -> set:
    """What ALTA_PEOPLE asks for; empty = off."""
    text = switches.text("ALTA_PEOPLE").strip().lower()
    if text in ("", "0", "off", "no", "false"):
        return set()
    asked = {"live" if w in ("1", "on", "yes", "true") else w for w in (w.strip() for w in text.split(",")) if w}
    if not asked <= set(WORDS):
        if text not in _told:
            log.warning("ALTA_PEOPLE=%r: only %s are known; people stay off", text, ", ".join(WORDS))
        _told.add(text)
        return set()
    return asked | {"look"} | ({"pose"} if "live" in asked else set())


def person_of(recipe) -> dict | None:
    """The person a spawn recipe stands for when people are on, else None."""
    return table()["by_guid"].get(recipe.guid) if words() else None


def find(name: str, recipes: dict) -> str:
    """The key in the spawn table (`recipes`) for a person's name here ("bandit_pistol" is "bandit" there). One the table
    does not have yet is added. Any other name comes back as it is."""
    person = table()["people"].get(name)
    if person is None or name in recipes:
        return name
    for key, recipe in recipes.items():
        if recipe.guid == person["guid"]:
            return key
    make = type(next(iter(recipes.values())))
    recipes[name] = make(name, "npc", person["dcr"], person["root"], person["guid"], tuple(person["parents"]),
                         "a body: ds/world/people.py")
    return name


def kind_of(key: str) -> str:
    """What a thing of the spawn table is: "vendor" for a shopkeeper (the table calls some of them props), else its kind there."""
    from .spawns import RECIPES
    person = person_of(RECIPES[key])
    return person["kind"] if person else RECIPES[key].kind


def name_of(key: str) -> str:
    """What a thing of the spawn table is called for the player: "bandit_pistol_t2" for "pistol_tier2", else its key."""
    from .spawns import RECIPES
    recipe = RECIPES.get(key)
    return next((name for name, p in table()["people"].items() if recipe and p["guid"] == recipe.guid),
                key.removeprefix("loot_container_").removesuffix("_base"))


def number_of(path: str | None) -> int | None:
    """An asset's number in the game's dictionary; None = the game has none for it and it cannot be sent."""
    from . import sim
    from .spawns import RECIPES, root_script_netid
    if not sim.ADIC_RECORDS:
        root_script_netid(RECIPES["bandit"])         # loads the dictionary
    if path not in _numbers and sim.ADIC_RECORDS:
        _numbers[path] = sim.name_to_netid(path) if path else None
    return _numbers.get(path)


# --- the outfit ---------------------------------------------------------------------
@dataclass(frozen=True)
class Outfit:
    """What one person wears: (part, its colour tags) in order, and the tags of the whole body, all as numbers."""
    parts: tuple
    tags: tuple
    left_out: int                                    # places of the outfit for which nothing could be sent

    def value(self):
        """As the look script's variable 0."""
        from .inventory import AssetRef, ListOf, StructOf
        refs = lambda numbers: ListOf(*map(AssetRef, numbers))
        return StructOf(*OUTFIT_TYPE, {0: ListOf(*(StructOf(*PART_TYPE, {0: AssetRef(part), 1: refs(tags)})
                                                   for part, tags in self.parts)), 1: refs(self.tags)})


def dress(look: dict, dice: random.Random) -> Outfit | None:
    """One outfit from a look definition, the way the game's server picks (1463d7940): one of its head filters with a hair,
    moustache, beard, skin and hair colour, then one weighted choice for every place of the outfit, with one weighted
    colour for each of its colour places. Only from what has a number. None when no head has one."""
    parts, tags, left_out = [], [], 0

    def one(paths):
        known = [n for n in map(number_of, paths) if n is not None]
        return dice.choice(known) if known else None

    def weighted(options):                           # [[weight, path], ...] -> number or None
        known = [(w, n) for w, n in ((w, number_of(p)) for w, p in options) if n is not None and w > 0]
        return dice.choices([n for _, n in known], [w for w, _ in known])[0] if known else None

    if look["filters"]:
        filters = [f for f in look["filters"] if number_of(f["head"]) is not None]
        if not filters:
            return None
        f = dice.choice(filters)
        parts += [(n, ()) for n in (number_of(f["head"]), one(f["hair"]), one(f["mustache"]), one(f["beard"])) if n is not None]
        tags += [n for n in (one(f["skin"]), one(f["hair_color"])) if n is not None]
    for options in look["slots"]:
        usable = [o for o in options if o[0] > 0 and (not o[1] or number_of(o[1]) is not None)]
        if not usable:
            left_out += bool(options)
            continue
        _, part, colours = dice.choices(usable, [o[0] for o in usable])[0]
        if part:                                     # "": this one wears nothing there
            parts.append((number_of(part), tuple(n for n in map(weighted, colours) if n is not None)))
    tags += [n for n in map(weighted, look["global_tags"]) if n is not None]
    return Outfit(tuple(parts), tuple(tags), left_out)


# --- the script instances -------------------------------------------------------------
def scripts(recipe, nth: int = 0, first_id: int = 2) -> list | None:
    """[(NetId, branch value, {member: value})] of a person, the root script first; None when this module has nothing to
    say about it. `nth`: the nth person of this recipe (they look different, and the same in every run). The root script is
    instance 1 of the entity, the others are numbered from `first_id`."""
    from .inventory import AssetRef
    from .producer import Text
    from .spawns import OwnState
    person = person_of(recipe)
    if person is None:
        return None
    asked, dice = words(), random.Random(f"{recipe.guid}/{nth}")
    sex = dice.choice(sorted(person["look"]))
    look, shop = table()["looks"][person["look"][sex]], person["kind"] == "vendor"
    outfit, graph = dress(look, dice), number_of(person["graph"][sex])
    if outfit and outfit.left_out and person.get("stand_in"):
        outfit = dress(table()["looks"][person["stand_in"]], dice)
    if outfit is None or graph is None:
        log.warning("%s gets no body: the game's dictionary has no %s for it", recipe.key, "head" if graph else "animation")
        return None
    look_id = first_id
    body = OwnState(BODY, instance=look_id)
    values = {OUTFIT: outfit.value(), BODY_SCENE: OwnState(BODY), GRAPH: AssetRef(graph), BODY_SCALE: 1.0}
    values.update({m: True for m, yes in ((FEMALE, sex == "female"), (VENDOR, shop)) if yes})
    rest = [(LOOK, LOOK_BRANCH, values)]
    branch, own = 0, {}
    if "live" in asked and shop:
        branch = SHOP_BRANCH
        own = {SHOP_BODY: body, SHOP_TYPE: Text(GENERIC), SHOP_IDLE_SEED: float(dice.randint(1, 1000))}
        if sex == "female":
            own[SHOP_FEMALE] = True
    elif not shop and "pose" in asked:
        branch, own = AGENT_BRANCH, {AGENT_BODY: body}
        if "live" in asked and person["gun"]:
            rest.append(gun_script(person))
        hit_volumes = number_of(HIT_VOLUMES)
        if hit_volumes is not None:                         # the game shows a sent pose only on a body whose hit boxes
            own.update({AGENT_GRAPH: AssetRef(graph), AGENT_HIT_VOLUMES: AssetRef(hit_volumes), AGENT_SCALE: 1.0})   # have its graph
    return [(SHOP if shop else AGENT, branch, own), *rest]


def gun_script(person: dict) -> tuple:
    from .inventory import AssetRef, StructOf
    from .spawns import OwnState
    gun = GUNS[person["gun"]]
    values = {gun.handle: OwnState(gun.mesh)}
    if person["gun"] == "named":
        values[NAMED_MESH] = AssetRef(number_of(person["gun_mesh"]))
        values[NAMED_ANIMATION] = StructOf(*ANIMATION_TYPE, {0: AssetRef(number_of(person["gun_graph"]))})
    return gun.script, gun.branch, values


def add_scripts(instances: list, recipe, mode: int = P.DS_SYNC_REMOTE) -> None:
    """Turns the script data of a bare person (spawns.script_data: its root script, perhaps others) into a dressed one: the
    root script's bits and variables, and the instances of body and gun behind those that are there. Nothing happens for
    anything else, or while ALTA_PEOPLE is not set."""
    from . import script_state, sim
    if person_of(recipe) is None or mode != P.DS_SYNC_REMOTE or not instances:
        return
    nth = _made.get(recipe.guid, 0)
    made = scripts(recipe, nth, first_id=instances[-1]["id"] + 1)
    if made is None:
        return
    shapes = [script_state.state_for(sim.ADIC_RECORDS[netid], mode) for netid, _, _ in made]
    if None in shapes:
        log.warning("%s gets no body: a script's layout is not in data/script_state.json", recipe.key)
        return
    _made[recipe.guid] = nth + 1
    root = instances[0]
    root["state"] = dict(root["state"], branch_value=made[0][1], var_values=made[0][2] or None)
    for (netid, branch, values), shape in zip(made[1:], shapes[1:]):
        instances.append(dict(root, id=instances[-1]["id"] + 1, script=netid,
                              state=dict(shape, branch_value=branch, var_values=values)))


# --- standing still --------------------------------------------------------------------
def posed(spawn) -> bool:
    """The server sends this one's pose."""
    from .spawns import RECIPES
    person = person_of(RECIPES[spawn.recipe]) if spawn.ds and "pose" in words() else None
    return person is not None and person["kind"] == "npc"


def clip_of(person: dict) -> tuple[str, float]:
    """Without the gun in his hand he stands like anybody."""
    return STANDING[person["stance"] if "live" in words() else None]


class Stance:
    """Which clip somebody is in, and how far. He goes round in the standing one; `play` puts another in between once
    (combat.py: flinching), or for good, held at its end (falling)."""
    HELD_AT = 0.999                                  # 1.0 would be the clip's beginning again

    def __init__(self, path: str, seconds: float, start: float, appear: int, size: float = 1.0) -> None:
        self.stands, self.start, self.appear, self.size = (clip_number(path), seconds), start, appear, size
        self._plays: tuple | None = None             # (clip, seconds, from which frame, stays)
        self.stroll = None                           # patrol.Stroll while he walks about; any other clip ends that

    def stand(self, path: str, seconds: float) -> None:
        """Another clip to go round in from now on (bandits.py: aiming, and back)."""
        self.stands, self.stroll = (clip_number(path), seconds), None

    def play(self, path: str, seconds: float, frame: int, stays: bool = False) -> None:
        self._plays, self.stroll = (clip_number(path), seconds, frame, stays), None

    def busy(self, frame: int) -> bool:
        """In the middle of a clip that somebody made him play, or dead."""
        return self._plays is not None and (self._plays[3] or (frame - self._plays[2]) * FRAME_SECONDS < self._plays[1])

    def at(self, frame: int) -> tuple[int, float]:
        """(clip, how far into it from 0 to 1) for the message of this frame."""
        if self._plays:
            clip, seconds, since, stays = self._plays
            part = max(0.0, (frame - since) * FRAME_SECONDS / seconds)
            if part < 1.0 or stays:
                return clip, min(part, self.HELD_AT)
        clip, seconds = self.stands
        return clip, ((frame - self.appear) * FRAME_SECONDS + self.start) / seconds % 1.0


def clip_number(path: str) -> int:
    """The number of a clip, from "/Game/.../CLP_X" or from the game's own full form "/Game/.../CLP_X.CLP_X".
    The full form used to get the name added a second time: a number of no clip, which crashed the game when bandits walked
    (runs 234505 and 235940, found 23 December)."""
    leaf = path.rsplit("/", 1)[1]
    return P.ds_asset_id(path if "." in leaf else path + "." + leaf)


def add_pose(spawn, recipe, e, appear: int) -> None:
    """Every message says which moment of which clip the person is in, with the true place: an entry replaces the
    whole record. Each starts at a moment of its own, or a group would breathe as one."""
    if not posed(spawn):
        return
    path, seconds = clip_of(person_of(recipe))
    e.stance = Stance(path, seconds, e.entity_id * 0.37, appear, (spawn.scale or (1.0, 1.0, 1.0))[2])
    e.bucket_payloads[P.MOVEMENT_BUCKET] = lambda frame: P.encode_movement_bucket(
        e.position, rotation=e.rotation, scale=spawn.scale, pose=_walked(e, frame) or e.stance.at(frame))


def _walked(e, frame: int) -> tuple | None:
    """Puts him where his stroll has him now. -> (clip, how far into it); None: he does not walk about."""
    stroll = e.stance.stroll
    if stroll is None:
        return None
    if stroll.sent is not None and stroll.sent != (e.position, e.rotation):
        e.stance.stroll = None                       # somebody else put him somewhere: he stands there
        return None
    e.position, yaw, clip, share = stroll.at(frame)
    e.rotation, e.moved_frame = (0.0, yaw, 0.0), frame
    stroll.sent = e.position, e.rotation
    return clip_number(clip["clip"]), min(share, Stance.HELD_AT)


# --- where they stand -------------------------------------------------------------------
def shopkeepers(places: dict) -> list:
    """[(key, (x, y, z), yaw)] of the shopkeepers of every town. `places`: {point of interest: [[x, y, z, yaw], ...]}, which
    the game works out from the world's seed; npcs/tools/poi_peek.py reads them from the running game."""
    out = []
    for point, rows in table()["posts"].items():
        for x, y, z, turn in places.get(point, ()):
            c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            out += [(key, (x + dx * c - dy * s, y + dx * s + dy * c, z + dz), (turn + yaw + 180.0) % 360.0 - 180.0)
                    for key, dx, dy, dz, yaw in rows]
    return out


def spawn_text(places: dict, near, count: int = 8) -> str:
    """ALTA_SPAWNS text for the `count` shopkeepers nearest to `near`, the place where the player starts: the server
    reads the distances from there."""
    home = near
    rows = sorted(shopkeepers(places), key=lambda r: math.dist(r[1][:2], near[:2]))[:count]
    return "|".join(f"{key}+@{at[0] - home[0]:.1f},{at[1] - home[1]:.1f},{at[2] - home[2]:.1f},{yaw:.1f}" for key, at, yaw in rows)


if __name__ == "__main__":       # python -m ds.world.people data/poi_places.json [count]: the text for ALTA_SPAWNS
    import sys
    from .spawns import COAST_SPAWN
    found = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["points"]
    print(spawn_text(found, COAST_SPAWN, int(sys.argv[2]) if len(sys.argv) > 2 else 8))


# --- turning to aim at the player (ds/world/bandit_fire.py; ALTA_BANDIT_FIRE) ----------
def face(thing, target) -> float:
    """Turn a posed person to look at `target` (x, y) and return the yaw in degrees. thing.entity carries the place
    and pose sent in every message, so setting its rotation here is what the game shows. Nothing happens without a
    body (no ALTA_PEOPLE pose). Used only by the bandit-fire manager; a plain start never calls it."""
    entity = getattr(thing, "entity", None)
    if entity is None or getattr(entity, "position", None) is None:
        return 0.0
    bx, by = entity.position[:2]
    yaw = (math.degrees(math.atan2(target[1] - by, target[0] - bx)) + 180.0) % 360.0 - 180.0
    rot = entity.rotation or (0.0, 0.0, 0.0)
    entity.rotation = (rot[0], yaw, rot[2] if len(rot) > 2 else 0.0)
    return yaw
