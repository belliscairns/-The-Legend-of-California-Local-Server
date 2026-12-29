"""World entities other than the player: a recipe table, and builders that turn a spawn list into
producer.Entity objects (a static prop, a camp building, a horse, a deer, an armed NPC, an item on the ground).

Written 22 December 2026 from a static read (emulator_out/ghidra/out/step6/g4spawn/NOTES.md). The world adds, moves
and removes them (Simulation.add_thing and its neighbours, ds/world/sim.py); ALTA_SPAWNS places some at every join.

How the client makes such an entity (READ unless marked):
  1. Bucket 0 (ReplicationDesire, 148c3d220) names the recipe. A DCR_ asset ("configured recipe",
     UDeclareConfiguredRecipe) is NOT what goes in the 64-bit id: the id is the root DR_ recipe the DCR is built
     on (149eede10 walks DCR -> parent DCR -> ... -> DR), and the DCR itself is named by its 16-byte Guid
     (FNSReplicationDesireEntry.ConfiguredRecipeGuid; wire: raw id, HasGuid = 1, 128 raw bits). 148c3c960 then
     stores (recipe, guid) in the entity's recipe-reference row. That is bookkeeping only: nothing is drawn.
  2. Bucket 1 (Movement, 148c02890 / 148c00440) is the only place a position travels. For an entity that is not
     the local player's body the entry's transform is written to the entity's FSimTransform row every time a
     newer entry arrives; with no row yet the value waits (148c93aa0).
  3. The DS data after the buckets (ReceiveEntity 148b065c0, Unpack 148b07e50) starts the recipe's scripts: one
     record per script instance. An instance of a configured recipe also carries HasRecipe = 1, the Guid as an
     index into the client's sorted Guid table (148b061d0, table 14f339018 / count 14f339020, sorted A, B, C, D
     by 148ee1fd0) and an entry index. Without DS data the client runs no script, so there is no transform
     row, no mesh and no collision (SEEN for the body, runs 091758 and 095913).
  Bucket 2 (TerrainSpawnInstancing) is for the terrain's own tree and rock grids, not for placed things.

What is still unknown per recipe is listed in RECIPES[...].needs and in the notes: the script state shape of
most root scripts (data/script_state.json holds only scripts a client had loaded), which branch bits to set,
which component script instances to send, and the Guid table index (one read-only look at a running client).
"""
from __future__ import annotations

import json
import logging
import math
import struct
from dataclasses import dataclass
from pathlib import Path

from .. import switches
from ..unreal.bitio import BitWriter
from . import item_catalog
from . import animals
from . import changes
from . import gunfire
from . import people
from . import producer as P
from . import script_state
from . import solid
from . import terrain
from .inventory import ITEMS

SYNC_REMOTE, SYNC_VIEWED = P.DS_SYNC_REMOTE, P.DS_SYNC_VIEWED
FIRST_SPAWN_ENTITY_ID = 100          # 1 main entity, 2 controller, 3 player body; any unused uint32 works (INFERRED)
COAST_SPAWN = (-282037.5, -89212.2, 14.8)   # the default player start (resting height)


@dataclass(frozen=True)
class Recipe:
    """One spawnable thing. `dcr` and `root` are object paths ("/Game/Dir/Asset.Asset"); `guid` is the DCR's
    Guid as 32 hex digits in memory order (uint32 A, B, C, D, each little-endian), as read from the DCR
    asset's own JSON in Alta-WindowsClient.ucas. `parents` are the DCRs between `dcr` and `root`."""
    key: str
    kind: str                         # prop | building | animal | npc | item
    dcr: str
    root: str
    guid: str
    parents: tuple = ()
    needs: str = ""
    branch: int = 0                   # root script's branch bits for one that stands in the world (0: not known)

    @property
    def recipe_asset(self) -> int:
        """The 64-bit FDSAsset sent in bucket 0: the root DR_ recipe."""
        return P.ds_asset_id(self.root)

    @property
    def dcr_asset(self) -> int:
        """The FDSAsset of the DCR asset itself (not sent in bucket 0; kept for look-ups)."""
        return P.ds_asset_id(self.dcr)

    @property
    def guid_bytes(self) -> bytes:
        return bytes.fromhex(self.guid)

    @property
    def guid_words(self) -> tuple:
        """(A, B, C, D): the order the client sorts its Guid table by (148ee1090)."""
        return struct.unpack("<4I", self.guid_bytes)

    @property
    def root_script(self) -> str:
        return self.root + ":RootScript_Compiled"


def _r(key, kind, dcr, root, guid, parents=(), needs="", branch=0):
    name = lambda p: p + "." + p.rsplit("/", 1)[-1]
    return Recipe(key, kind, name(dcr), name(root), guid, tuple(name(p) for p in parents), needs, branch)


# Asset paths, Guids and parent chains: READ from the game's own files (22 December 2026). Root script NetIds
# (the record number of "<root>:RootScript_Compiled" in Alta.adic) are in the notes; root_script_netid() looks
# them up. "Shape recorded" = data/script_state.json has the root script's branch-bit count and variables type.
RECIPES: dict[str, Recipe] = {r.key: r for r in (
    _r("barrel", "prop",
       "/Game/Alta/Gameplay/Items/Props/DCR_Prop_OS_Generic_WoodenBarrel_A",
       "/Game/Alta/Gameplay/Items/Props/DR_Prop",
       "3c39985bc2315b4a8d0d525d6df7c0e5",
       ("/Game/Alta/Gameplay/Items/Props/DCR_Prop_Base_Floor", "/Game/Alta/Gameplay/Items/Props/DCR_Prop_Base"),
       "nothing: the root script (NetId 1078) takes mesh and collision from ITF_IProp in the DCR",
       branch=1 << 3 | 1 << 5),       # condition 1 "is placed and has a StaticMesh", condition 7 "Collides"
    _r("tent", "building",
       "/Game/Alta/Gameplay/Systems/Building/BuildingDCRs/DCR_Building_Tent",
       "/Game/Alta/Gameplay/Systems/Building/BuildingObjects/DR_BuildingPlaceable",
       "c22192558ab9f94e83aa0e0bfb953705", (),
       "root script NetId 1009, shape NOT recorded; ITF_IBuilding names the schematic and kit pieces"),
    _r("horse", "animal",
       "/Game/Alta/Gameplay/Vehicles/Horse/DCR_Horse",
       "/Game/Alta/Gameplay/Vehicles/Horse/DR_Horse",
       "d625dc4a02eb824b86a23cb55743c66d", (),
       "root script NetId 118, shape NOT recorded; needs its mover script's state to stand and animate"),
    _r("doe", "animal",
       "/Game/Alta/Gameplay/AI/Fauna/Deer/DCR_AIAgent_Deer_Doe_Tier1",
       "/Game/Alta/Gameplay/AI/DR_AIAgent",
       "03fe1846fa03da4abab15050da9b029b",
       ("/Game/Alta/Gameplay/AI/Fauna/Deer/DCR_AIAgent_Deer_Doe_Base",
        "/Game/Alta/Gameplay/AI/Fauna/Deer/DCR_AIAgent_Deer_Base",
        "/Game/Alta/Gameplay/AI/Fauna/DCR_AIAgent_Quadruped_Prey",
        "/Game/Alta/Gameplay/AI/Fauna/DCR_AIAgent_Quadruped"),
       "root script NetId 31, shape NOT recorded; body, perception and behaviour come from the DCR chain"),
    _r("bandit", "npc",
       "/Game/Alta/Gameplay/AI/HumanoidAgents/DCR_AIAgent_Pistol_Base",
       "/Game/Alta/Gameplay/AI/DR_AIAgent",
       "cd5227e87b370f41a747dfa235dd98d0",
       ("/Game/Alta/Gameplay/AI/DCR_AIAgent_Biped", "/Game/Alta/Gameplay/AI/DCR_AIAgent_Biped_NoBehavior"),
       "root script NetId 31, shape NOT recorded; same root recipe as the doe, the Guid makes it a human"),
)}
# Every item the server knows can also lie on the ground: the same list as the backpack's (inventory.ITEMS). An item's
# root script is small; its mesh and pickup live in component scripts (DR_Component_Item 15, DR_Component_Placeable 36),
# which need instances of their own.
RECIPES.update({key: Recipe(key, "item", item["asset"], item["base_recipe"], item["guid_bytes"].hex())
                for key, item in ITEMS.items() if not key.startswith("slot_")})
RECIPES.update(animals.recipes(RECIPES, Recipe))     # every other creature of the game, by name (data/creatures.json)
item_catalog.add_recipes(RECIPES, Recipe)        # and everything else that can stand in the world


def root_script_netid(recipe: Recipe) -> int | None:
    """The NetId of the recipe's root script (its record number in Alta.adic), or None when the dictionary
    is not on disk."""
    from . import sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return sim.name_to_netid(recipe.root_script)


def guid_table_bits(count: int) -> int:
    """How many bits the DS data uses for a Guid table index (148ee1fd0 stores it at 14edf5ad4): the bit
    length of count - 1. `count` is the client's table size (the int at 14f339020)."""
    return max(0, count - 1).bit_length()


def in_front(origin=COAST_SPAWN, forward: float = 500.0, right: float = 0.0, up: float = 0.0,
             yaw_degrees: float = 0.0) -> tuple:
    """A point `forward` units ahead of `origin` for a view yaw (0 = +X, which is the way the body faced
    and walked in run 220411; +90 = +Y). 100 units = 1 metre. The ground height there is not known to the
    server unless the body has walked over it (ds/world/body_report.HeightMap), so `up` is the caller's
    guess."""
    a = math.radians(yaw_degrees)
    x = origin[0] + forward * math.cos(a) - right * math.sin(a)
    y = origin[1] + forward * math.sin(a) + right * math.cos(a)
    return (round(x, 1), round(y, 1), round(origin[2] + up, 1))


@dataclass
class Spawn:
    recipe: str                              # a key of RECIPES
    location: tuple
    yaw: float = 0.0                         # degrees; sent as FRotator3f (pitch, yaw, roll)
    entity_id: int | None = None             # None = next free id from FIRST_SPAWN_ENTITY_ID
    scale: tuple | None = None               # None = the entry's default (1, 1, 1)
    plain_recipe: bool = False               # True = send the root DR_ recipe with no Guid (the bare recipe)
    # DS data for the root script, or None for "recipe and position only". Keys:
    #   mode          0 Remote (default) or 1 Viewed
    #   instances     [{"id", "script" (NetId), "state" (script_state shape, with "branch_value"),
    #                   "entry" (configured-recipe entry index, default 0)}]
    #   guid_index    this DCR's index in the client's sorted Guid table, and
    #   guid_count    that table's size; both from one read of a running client. Without them the instances
    #                 are sent with HasRecipe = 0 (the script then runs as the bare DR_ recipe).
    ds: dict | None = None
    after: float = 0.0                       # seconds after the join at which it appears
    until: float | None = None               # and at which it is taken away again (None: it stays)
    offer: object = None                     # horse_window.Offer: which horse this is (its coat, its price)


# --- DS data with a configured-recipe reference --------------------------------
def write_interfaces(p: BitWriter, count: int, own=()) -> None:
    """Creation data (148b0aee0): what the instance was made with. For each of the `count` interfaces of its recipe `1`,
    `1` = named by its place in the recipe's list, the place (only on the wire when there are two or more), and the
    interface's values as a delta against the recipe's own: unchanged. `0` ends the list. Without these entries the game
    has none of the recipe's values: an item without name, picture or stack size (SEEN, run 035839).
    `own`: [(place, interface NetId, (record type, its members), {member: value})], the interfaces whose values are ours: named by
    their number in place of their place, the form of producer.write_creation (SEEN: the crafting window's 356). NOT SEEN on a thing
    with a recipe; job_window.py and scroll_icons.py use it."""
    ours = {place for place, *_ in own}
    for place in range(count):
        if place in ours:
            continue
        p.write_bit(1)
        p.write_bit(1)
        if count > 1:
            p.write_int_wrapped(place, count)
        P._write_unchanged(p)
    for _, interface, (record, members), values in own:
        p.write_bit(1)
        p.write_bit(0)                   # named by its number
        P.write_netid(p, interface)
        p.write_bit(0)                   # no names
        P.write_variable_scope(p, record, members, 1, values)
    p.write_bit(0)


INTERFACES_FILE = Path(__file__).resolve().parents[2] / "data" / "recipe_interfaces.json"
_interfaces: dict = {}


def interface_count(guid: bytes) -> int:
    """How many interfaces the configured recipe with this Guid has (data/recipe_interfaces.json)."""
    if not _interfaces:
        try:
            _interfaces.update(json.loads(INTERFACES_FILE.read_text())["interfaces"])
        except (OSError, ValueError, KeyError):
            _interfaces[""] = ()                 # say it once
            logging.getLogger("ds.server").warning(
                "%s is missing or unreadable: items get no name or picture. Make it again with "
                "emulator_out/ghidra/overnight/recipe_interfaces_peek.py", INTERFACES_FILE)
    return len(_interfaces.get(guid.hex(), ()))


def encode_ds_payload(instances: list, mode: int = SYNC_REMOTE, guid_index: int | None = None,
                      guid_count: int | None = None) -> BitWriter:
    """Unpack's payload (148b07e50). Same layout as producer.encode_ds_payload (also what Simulated mode adds),
    plus the recipe reference producer always writes as "none": HasRecipe(1); then the Guid (148b061d0):
    `1` + table index in guid_table_bits(count) raw bits; then the entry index as a NetId-style int.
    READ, not yet run in a game."""
    sim = mode == P.DS_SYNC_SIMULATED
    with_recipe = guid_index is not None
    if with_recipe and (not guid_count or not 0 <= guid_index < guid_count):
        raise ValueError("guid_index needs guid_count (the client's Guid table size), with index < count")
    p = BitWriter()
    p.write_bit(0)                       # interface data: none
    p.write_bit(0)
    prev = 0
    for inst in instances:
        state = inst.get("state") or {}
        p.write_bit(1)                   # more instances
        P._write_int_delta(p, inst["id"] - prev)
        prev = inst["id"]
        start = p.num_bits
        p.write_bit(0)                   # HasBaseline = 0: a new instance
        P.write_netid(p, inst["script"])
        p.write_bit(1)                   # bActive
        P.write_branch_bits(p, state.get("branch_bits", 0), state.get("branch_value", 0))
        P.write_variable_scope(p, state.get("var_type", -1), state.get("var_members", 0),
                               values=script_state.fitting_values(state, inst["script"]))
        if sim:
            p.write_bit(0)               # Simulated: no entries in the 148b0b7f0 list
        if with_recipe:
            p.write_bit(1)               # HasRecipe
            p.write_bit(1)               # Guid given as a table index (0 would be a dynamic NetId)
            p.write_bits(guid_index, guid_table_bits(guid_count))
            P.write_netid(p, inst.get("entry", 0))       # ConfiguredRecipeEntryIndex
        else:
            p.write_bit(0)               # HasRecipe = 0
        if state.get("link"):            # a part of a script on another thing (fishing_cast.py), as producer.py writes it
            from .mail_window import write_link
            write_link(p, state["link"])
        else:
            p.write_bit(1)               # ScriptPlayerId.Entity: read in full
            p.write_bits(0, 8)
            p.write_bit(1)               # ScriptPlayerId.Instance: delta int 0
            P._write_int_delta(p, 0)
            p.write_bit(0)               # SourceInstanceId.Entity: none
            p.write_bit(0)               # SourceInstanceId.Instance: none
        write_interfaces(p, inst.get("interfaces", 0) if with_recipe else 0, inst.get("own_interfaces") or ())
        p.write_bit(0)                   # creation data: no asset entries
        gunfire.write_actions(p, inst.get("actions"))    # HasButtons: actions that happened just now
        p.write_bit(0)                   # HasCustomData
        if sim:
            p.write_bit(0)               # Simulated: no entries in the per-instance list
        changes.mark(p, inst["id"], inst["script"], start, once=bool(inst.get("actions")))
    p.write_bit(0)                       # end of instances
    if sim:
        p.write_bit(0)                   # no earlier data-at-frame record
        P._write_unchanged(p)            # FDSSyncEntityIdData: unchanged
        p.write_bit(0)                   # no bit array
        P._write_int_delta(p, 0)
    return p


def encode_ds_data(instances: list, mode: int = SYNC_REMOTE, frame_offset: int = 0,
                   guid_index: int | None = None, guid_count: int | None = None) -> BitWriter:
    """Everything after an entity's buckets (ReceiveEntity 148b065c0): header, then the payload above."""
    payload = encode_ds_payload(instances, mode, guid_index, guid_count)
    w = BitWriter()
    w.told = (mode, frame_offset, instances)             # for the decode log
    w.payload, w.last = payload, None                    # for changes.py
    w.write_bit(1)                       # HasDSData
    w.write_bits(mode & 3, 2)
    P.write_small(w, frame_offset)       # A: the data's frame = partition frame - A
    w.write_bit(0)                       # no second frame
    P.write_small(w, 0)                  # C
    w.write_bit(0)                       # no optional block
    P.write_netid(w, payload.num_bits)   # L
    P.append_bits(w, payload)
    return w


# --- entities -----------------------------------------------------------------
@dataclass(frozen=True)
class OwnState:
    """A variable value: the link to a state of the same script instance (see links.py). The entity number is only
    known when the entity is built, so build_entity turns it into a producer.NodeHandle."""
    node: int
    instance: int | None = None              # another script instance of the same entity (None: its own)
    wrap: object = None                      # what makes the value of the NodeHandle, for a variable of another form (sign_text.py)


def with_links(instances: list, entity_id: int) -> list:
    out = []
    for inst in instances:
        values = (inst.get("state") or {}).get("var_values") or {}
        if any(isinstance(v, OwnState) for v in values.values()):
            values = {k: (v.wrap or (lambda link: link))(P.NodeHandle(entity_id, v.instance or inst["id"], v.node)) if isinstance(v, OwnState) else v
                      for k, v in values.items()}
            inst = dict(inst, state=dict(inst["state"], var_values=values))
        out.append(inst)
    return out


def build_entity(spawn: Spawn, entity_id: int, appear_frame: int = 1, hold_frames: int = 125) -> P.Entity:
    """One producer.Entity for a spawn.

    Bucket 0: the root recipe's id and the DCR's Guid, dated at `appear_frame` in every message, so the
    client acts on it once (it ignores an entry that is not newer than the last one).
    Bucket 1: location, rotation (and scale when given), dated "now" for `hold_frames` frames from the moment it was
    put there, and at the last of these afterwards. put() gives it another place.
    DS data: when spawn.ds is given, in the first message that carries the entity and then never again
    (the client keeps it; the same rule the body uses with ALTA_DS_BODY=once), unless that message was lost; and again
    with every shot of a bandit (gunfire.py)."""
    recipe = RECIPES[spawn.recipe]
    asset = recipe.recipe_asset
    guid = None if spawn.plain_recipe else recipe.guid_bytes
    appear = max(1, int(appear_frame))
    hold = max(0, int(hold_frames))
    e = P.Entity(entity_id=entity_id, archetype=recipe.dcr.rsplit(".", 1)[-1], sync_mode=P.SYNC_REMOTE,
                 appear_frame=appear)
    put(e, spawn.location, spawn.yaw, appear)
    e.bucket_mask = (1 << P.REPLICATION_DESIRE_BUCKET) | (1 << P.MOVEMENT_BUCKET)
    e.bucket_payloads[P.REPLICATION_DESIRE_BUCKET] = (
        lambda frame: P.encode_replication_desire_bucket(asset, frame_offset=max(0, frame - appear), guid=guid))
    e.bucket_payloads[P.MOVEMENT_BUCKET] = (
        lambda frame: P.encode_movement_bucket(e.position, frame_offset=max(0, frame - e.moved_frame - hold),
                                               rotation=e.rotation, scale=spawn.scale))
    people.add_pose(spawn, recipe, e, appear)        # ALTA_PEOPLE=pose
    creature = animals.payload(spawn, recipe, e, appear)
    if creature:                                     # it walks by itself (ALTA_ANIMALS)
        e.bucket_payloads[P.MOVEMENT_BUCKET] = creature
    if spawn.ds:
        from . import horse_window
        ds = dict(spawn.ds, instances=with_links(spawn.ds["instances"], entity_id))
        ds = horse_window.dressed(spawn, recipe, e, ds)      # ALTA_HORSE_WINDOW: a horse's coat, and what the window asks it
        sent = P.SentOnce()
        e.gunfire = gun = gunfire.of(recipe, ds["instances"])      # ALTA_GUNFIRE: a shot sends the data again
        e.mover = mover = solid.of(e, ds["instances"])         # ALTA_SOLID: so does dying, and the body can be walked over
        if mover is None:
            from . import animal_voice               # ALTA_ANIMAL_VOICE_OWN=...,birds: a bird falls silent; None without it
            e.throat = mover = animal_voice.throat_of(e, ds["instances"])
        from . import prompts
        e.prompt = prompts.of(e, ds)                 # ALTA_PROMPTS: which button it has
        e.ds_instances, e.ds_form = ds["instances"], ds      # treasure.py: the very list the messages are made from, and how

        def ds_data(frame):
            fallen = mover is not None and mover.due(frame)
            if not sent.due(frame) and not (gun and gun.due(frame)) and not fallen:
                return None
            sent.note(frame)
            if mover:
                mover.note(frame)
            return encode_ds_data(gun.told(frame) if gun else ds["instances"], ds.get("mode", SYNC_REMOTE), 0,
                                  ds.get("guid_index"), ds.get("guid_count"))

        def ds_lost(alone=False):
            if gun:                      # what is sent with a shot is everything, so everything is due again
                gun.lost()
                alone = True
            if mover:
                mover.lost()
                alone = True
            sent.lost(alone)
        e.ds_data, e.ds_lost = ds_data, ds_lost
    return e


def put(e: P.Entity, location, yaw: float | None, frame: int) -> None:
    """Give a placed entity a place, and a direction unless `yaw` is None (= as it was), from this frame on."""
    location = tuple(float(v) for v in location)
    if len(location) != 3 or not all(math.isfinite(v) for v in location + (yaw or 0.0,)):
        raise ValueError(f"{location} is not a usable place")
    e.position, e.moved_frame = location, max(1, int(frame))
    if yaw is not None:
        e.rotation = (0.0, float(yaw), 0.0) if yaw or e.rotation else None


DS_FRAME_STEP = 4                    # frames between two things that bring script data
AFTER_THE_JOIN = 625                 # OURS, frames (10 s): until then DS_FRAME_STEP holds, whatever ALTA_FILL_FAST says


def fill_step(frame: int) -> int:
    """ALTA_FILL_FAST=2 or 1 (off: 4): so many frames between two new things that bring script data, once the game has been in the world for
    10 s. The 4 is OURS and lets in 16 a second: it is from the time when a message held 8,191 bits (build_entities), now it holds 182,784. A
    message goes out every 2 frames, so 2 is one new thing a message and 1 is two. What has no room waits in the producer, near things first."""
    step = _fill_fast()
    return min(step, DS_FRAME_STEP) if step and frame > AFTER_THE_JOIN else DS_FRAME_STEP


def in_one_look(count: int) -> int:
    """How many of one kind may come in one look of their module, there `count`: twice as many with ALTA_FILL_FAST."""
    return 2 * count if _fill_fast() else count


def _fill_fast() -> int:
    try:
        return max(0, switches.number("ALTA_FILL_FAST", 0, int))
    except ValueError:                   # a word: a typing mistake must not keep things out of the world
        return 0


def build_entities(spawns: list, first_id: int = FIRST_SPAWN_ENTITY_ID, appear_frame: int = 1,
                   hold_frames: int = 125, taken: tuple = (1, 2, 3), step: int | None = None) -> list:
    """producer.Entity objects for a spawn list, ids from `first_id` upward unless a spawn names its own.
    Add them with WorldStateProducer.add_entity; the producer writes entities in id order, so they follow
    the main entity (id 1), whose root script the client wants before it unpacks anyone else's DS data
    (148b04ec0).

    Things with script data appear one after the other, `step` (DS_FRAME_STEP) frames apart, after `appear_frame`: one
    message holds at most 8191 bits and the player's own body already takes about 4300 of the first one. Four
    stones in the first message made 10049 bits and the game closed the connection (SEEN, run 021518)."""
    used = set(taken)
    appear = appear_frame
    for s in spawns:
        if s.entity_id:
            if s.entity_id in used:
                raise ValueError(f"entity id {s.entity_id} is used twice or is taken")
            used.add(s.entity_id)
    out, next_id = [], first_id
    for s in spawns:
        if s.recipe not in RECIPES:
            raise KeyError(f"unknown recipe {s.recipe!r}: {item_catalog.no_such(s.recipe, RECIPES)}")
        eid = s.entity_id
        if not eid:
            while next_id in used:
                next_id += 1
            eid = next_id
            used.add(eid)
        if s.ds:
            appear += step or DS_FRAME_STEP
        out.append(build_entity(s, eid, appear if s.ds else appear_frame, hold_frames))
    return out


def demo_spawns(origin=COAST_SPAWN, yaw_degrees: float = 0.0, lift: float = 50.0) -> list:
    """One prop and one horse 5 metres in front of the spawn point: the barrel 1 metre to the left, the
    horse 2 metres to the right, both `lift` units above the body's resting height because the ground
    height there is not known (the recorded cells nearby rise about 1 unit per 50 forward)."""
    return [Spawn("barrel", in_front(origin, 500.0, -100.0, lift, yaw_degrees)),
            Spawn("horse", in_front(origin, 500.0, 200.0, lift, yaw_degrees), yaw=180.0)]


# --- ALTA_SPAWNS text -----------------------------------------------------------
GUID_FILE = Path(__file__).resolve().parents[2] / "data" / "recipe_guids.json"


def guid_row(recipe: Recipe, path=GUID_FILE) -> tuple[int, int] | None:
    """(row, table size) of the recipe's Guid in the game's sorted table, saved from the running game by
    guid_table_peek.py (11,179 rows, 22 December 2026). None when there is no saved table or no such row."""
    try:
        table = json.loads(Path(path).read_text())["guids"]
    except (OSError, ValueError, KeyError):
        return None
    return (table.index(recipe.guid_bytes.hex()), len(table)) if recipe.guid_bytes.hex() in table else None


def script_data(recipe: Recipe, components: tuple = (), mode: int = SYNC_REMOTE) -> dict | None:
    """Spawn.ds for the recipe's root script (with the recipe's branch bits) and the given component scripts
    [(NetId, branch value[, {member number: value}])]; None when a shape was never recorded (a wrong shape crashes the game).

    Every instance names entry 0, the recipe's own entry. A component has an entry of its own only when the DCR
    lists it (1464d4d80 looks it up and falls back to the parent's); the stone's DCR has one entry, and the game
    reads past the end of the list for an index equal to its length (SEEN: crash, run 020048 of 22 December)."""
    from . import script_state, sim
    instances = []
    own = animals.scripts(recipe) or [(root_script_netid(recipe), recipe.branch)]
    for n, (netid, branch, *values) in enumerate([*own, *components]):
        shape = script_state.state_for(sim.ADIC_RECORDS[netid], mode) if netid is not None else None
        if shape is None:
            return None
        # Every script gets the recipe's own values, as the backpack's items do (without them an item has no name and
        # no picture; SEEN, runs 035839 and 040219).
        instances.append({"id": n + 1, "script": netid, "entry": 0, "interfaces": interface_count(recipe.guid_bytes),
                          "state": dict(shape, branch_value=branch, var_values=values[0] if values else None)})
    people.add_scripts(instances, recipe, mode)      # ALTA_PEOPLE: a person's body and gun
    solid.add_scripts(instances, recipe, mode)       # ALTA_SOLID: nobody walks through him
    from . import animal_voice                       # ALTA_ANIMAL_VOICE_OWN: the game's own voice script; nothing without it
    animal_voice.add_scripts(instances, recipe, mode)
    ds = {"mode": mode, "instances": instances}
    row = guid_row(recipe)
    if row:
        ds["guid_index"], ds["guid_count"] = row
    return ds


def split_spawns(text: str) -> list[str]:
    """The items of an ALTA_SPAWNS text, one text each."""
    return [x.strip() for x in text.replace(";", "|").split("|") if x.strip()]


def parse_spawns(text: str, origin=COAST_SPAWN) -> list:
    """Spawn objects from "key@forward,right[,up[,yaw]]|..." (";" works too), on the ground when `up` is 0 or left out and
    the heights of the map are known (terrain.py). "key+" also sends the root script's data and
    "key+15:0,36:1f" component scripts with their branch bits in hex, "36:1f:33=true&5=2.5" also variable values
    by member number: true, false, a number, or #52 for the link to state 52 of the same script. "m2" among the
    scripts sends them in Simulated mode. "~5-12" at the end: it appears 5 seconds after the join and is taken away at
    12 seconds; "~5" stays, "~-12" is there from the start."""
    def number(v):
        if not math.isfinite(n := float(v)):
            raise ValueError(f"{v} is not a usable number")
        return n

    def value(v):
        return OwnState(int(v[1:])) if v.startswith("#") else v == "true" if v in ("true", "false") else number(v)

    def component(c):
        netid, branch, values = (c.strip().split(":") + ["", ""])[:3]
        pairs = (v.split("=") for v in values.split("&") if v)
        return int(netid), int(branch or "0", 16), {int(k): value(v) for k, v in pairs}
    out = []
    for item in split_spawns(text):
        item, _, times = item.partition("~")
        after, _, until = (v.strip() for v in times.partition("-"))
        after, until = number(after or 0), number(until) if until else None
        if after < 0 or (until is not None and until <= after):
            raise ValueError(f"~{times}: it has to go after it came")
        name, _, where = item.partition("@")
        key, plus, comps = name.partition("+")
        key = people.find(key, RECIPES)
        key = item_catalog.find(key, RECIPES) or key
        if key not in RECIPES:
            raise KeyError(f"unknown recipe {key!r}: {item_catalog.no_such(key, RECIPES)}")
        nums = [number(v) for v in where.split(",") if v.strip()]
        forward, right, up, yaw = (nums + [500.0, 0.0, 50.0, 0.0][len(nums):])[:4]
        place = in_front(origin, forward, right, up, 0.0)
        if len(nums) < 3 or not up:                      # no height of its own: it stands on the ground
            try:
                land = terrain.land()
                ground = land.at(*place[:2]) if land else None
            except Exception as ex:  # noqa: BLE001 - a damaged height map: better a hand too high than not there at all
                ground = None
                logging.getLogger("ds.server").warning("[SPAWN] the ground height is not known, data/terrain_map.bin may be "
                                                       "damaged: %s: %s", type(ex).__name__, ex)
            place = place if ground is None else (*place[:2], round(ground, 1))
        spawn = Spawn(key, place, yaw=yaw, after=after, until=until)
        if plus:
            parts = [c.strip() for c in comps.split(",") if c.strip()]
            mode = P.DS_SYNC_SIMULATED if "m2" in parts else SYNC_REMOTE
            spawn.ds = script_data(RECIPES[key], tuple(component(c) for c in parts if c != "m2"), mode)
        out.append(spawn)
    return out
