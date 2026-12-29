"""A caught fish is held up before the player for 3.33 seconds (swarm 13, round 2, worker 1; 25 December 2026). A NEW FORM: never sent. Off.

    ALTA_FISH_SHOWN=1      nothing without it. Needs ALTA_FISHING and ALTA_ANIMALS (its script draws the fish)

READ DR_Component_AttackType_Fishing, part Proxy2, states 70 to 77: after the catch the game draws the fish for _FishShowDuration = 3.3333333 s as a
puppet mesh in the player's left hand: the mesh of the item (ITF_IFish Mesh), its skin (MaterialOverrides) and its animation graph (AnimGraph), at
size 1. Which mesh, skin and graph each of the 60 fish has: READ all_DCR.txt; where they are in the game's files: allpaths.txt.
WHAT IS SENT: one entity as every animal is sent (SEEN: script 31 with a mesh, a graph and a pose), with the fish's mesh, graph and skin. What the
game's dictionary has no number for (65 of the 76 parts) is announced with one of ours while the fish is there (SEEN for clothing; never seen for a
graph, a skin or an animal's mesh). Its pose is the game's own clip for this moment, Casted_Pull_Catch_P4 of that kind of fish.
OURS: it hangs AHEAD of the eyes and a little below, and not in the hand: the server cannot hang one thing on a socket of another. The glint
(NS_Fishing_Caught_Fish) is left out. Seaweed and the like are not shown. UNKNOWN: which way round the clip holds the fish.

HIDDEN RUN that would show it: ALTA_FISH_SHOWN=1 and ALTA_FISHING=1 with the usual switches; at the sea "/fish" as in the notes of the fishing, reel one
in. Must be seen: right after "Caught: ..." a fish in the middle of the picture, in its own colours, for 3.3 s, then nothing. First with a fish whose
parts the game knows all by itself (widow rockfish, smallmouth bass, starry flounder): that tries the form without announced numbers.
Must not happen: a grey or missing body, "Unknown asset" in the game's log, a stop.

THE NUMBERS. Entities 14410 and 14411. Announced: 32000 to 32075, at most three at a time."""
from __future__ import annotations

import logging
import math
from dataclasses import replace

from .. import switches

log = logging.getLogger("ds.fishing_show")

SWITCH = "ALTA_FISH_SHOWN"
SHOWN = 3.3333333                                        # READ: seconds
AHEAD, BELOW = 75.0, 18.0                                # OURS: units from the eyes
NUMBERS, FIRST, LAST = (14410, 14411), 32000, 32075
CARRIER = "rabbit_base"                                  # an animal whose form was SEEN; nothing of the rabbit is left but the kind of thing
LATER = 1.0                                              # seconds after the fish is gone until its numbers are free
FISH, CLIPS = "/Game/Alta/Characters/Wildlife/Fish/", "/Game/Alta/Animations/Wildlife/"
_P4 = "P1P_Systems_Fishing_Casted_Pull_Catch_P4_"
# READ. The first word of a skin's folder, or the whole -> (mesh, graph, clip)
BODIES = {
    "Tuna": ("Tuna/SK_Tuna", "Tuna", "CLP_TUNA_" + _P4 + "Tuna"), "Catfish": ("Catfish/SK_Catfish", "Catfish", "CLP_WILD_" + _P4 + "Catfish"),
    "Sunfish": ("Sunfish/SK_Sunfish", "Sun", "CLP_SUN_" + _P4 + "Sun"), "Rockfish": ("Rockfish/SK_Rockfish", "Rockfish", "CLP_ROCK_" + _P4 + "Rockfish"),
    "Trout": ("Trout/Steelhead/SK_Trout", "Default", "CLP_WILD_" + _P4 + "Bass"), "Shark": ("Shark/SK_Shark", "Default", "CLP_WILD_" + _P4 + "Bass"),
    "Salmon": ("Salmon/Chinook/SK_SalmonChinook", "Default", "CLP_WILD_" + _P4 + "Bass"),
    "Flatfish": ("Flatfish/SK_Flatfish_Sanddab", "Flat", "CLP_FLAT_" + _P4 + "Flat"),
    "Flatfish/Diamond_Turbot": ("Flatfish/SK_Flatfish_Turbot", "Flat", "CLP_FLAT_" + _P4 + "Flat"),
    "Flatfish/Starry_Flounder": ("Flatfish/SK_Flatfish_Turbot", "Flat", "CLP_FLAT_" + _P4 + "Flat"),
    "Bass": ("Bass/Smallmouth/SK_BassSmallmouth_01", "Default", "CLP_WILD_" + _P4 + "Bass"),
    "Bass/Striped": ("Bass/Striped/SK_BassStriped", "Default", "CLP_WILD_" + _P4 + "Bass"),
    "Sturgeon": ("Sturgeon/White/SK_Sturgeon", "Sturgeon", "CLP_WILD_" + _P4 + "Sturgeon"),
    "Lamprey": ("Lamprey/SK_Lamprey", "Lamprey", "CLP_LAMP_" + _P4 + "Lamprey"),
}
# READ: each fish of data/fishing.json (without "fish_"), the folder of its skin | the skin (without "MI_")
SKINS = dict(one.split("=") for one in """
albacore_tuna=Tuna/Albacore|Tuna_Albacore_01 bluefin_tuna=Tuna/Bluefin|Tuna_Bluefin_01 skipjack=Tuna/Skipjack|Tuna_Skipjack_01
yellowfin_tuna=Tuna/Yellowfin|Tuna_Yellowfin_01 black_bull_head=Catfish/Black_Bullhead|Catfish_Black_Bullhead_01
brown_bullhead=Catfish/Brown_Bullhead|Catfish_Brown_Bullhead_01 channel_catfish=Catfish/Channel|Catfish_Channel_01
santa_ana_sucker=Catfish/Yellow_Bullhead|Catfish_Yellow_Bullhead_01 yellow_bullhead=Catfish/Yellow_Bullhead|Catfish_Yellow_Bullhead_01
black_crappie_sunfish=Sunfish/Black_Crappie|Sunfish_Black_Crappie_01 bluegill_sunfish=Sunfish/Bluegill|Sunfish_Bluegill_01
green_sunfish=Sunfish/Green|Sunfish_Green_01 pumpkinseed_sunfish=Sunfish/Pumpkinseed|Sunfish_Pumpkinseed_01
redear_sunfish=Sunfish/Redear|Sunfish_Redear_01 sacramento_perch=Sunfish/Sacramento_Perch|Sacramento_Perch_01
warmouth_sunfish=Sunfish/Warmouth|Sunfish_Warmouth_01 black_rockfish=Rockfish/Black|Rockfish_Black_01 bocaccio=Rockfish/Bocaccio|Rockfish_Bocaccio_01
chilipepper=Rockfish/Chilipepper|Rockfish_Chilipepper_01 copper_rockfish=Rockfish/Copper|Rockfish_Copper_01
lingcod=Rockfish/Lingcod|Rockfish_Lingcod_01 widow_rockfish=Rockfish/Widow|Rockfish_Widow_01
yellow_perch=Rockfish/Yellow_Perch|Rockfish_Yellow_Perch_01 brook_trout=Trout/Brook|Trout_Brook_01 bull_trout=Trout/Bull|Trout_Bull_01
california_golden_trout=Trout/Golden|Trout_Golden_01 coastal_cutthroat_trout=Trout/Coastal_Cutthroat|Trout_Coastal_Cutthroat_01
desert_pupfish=Trout/Coastal_Cutthroat|Trout_Coastal_Cutthroat_01 hardhead=Trout/Hardhead|Hardhead_01 lake_trout=Trout/Lake|Trout_Lake_01
mojave_tui_chub=Trout/Lake|Trout_Lake_01 mountain_whitefish=Trout/Mountain_Whitefish|Mountain_Whitefish_01
pauite_cutthroat_trout=Trout/Pauite_Cutthroat|Trout_Pauite_Cutthroat_01 rainbow_trout=Trout/Rainbow|Trout_Rainbow_01
steelhead_trout=Trout/Steelhead|Trout_Steelhead_01 brown_smoothhound=Shark/Brown_Smoothhound|Shark_Brown_Smoothhound_01
gray_smoothhound=Shark/Gray_Smoothhound|Shark_Gray_Smoothhound_02 leopard_shark=Shark/Leopard|Shark_Leopard_02
california_halibut_flatfish=Flatfish/California_Halibut|Flatfish_California_Halibut_01
pacific_halibut_flatfish=Flatfish/Pacific_Halibut|Flatfish_Pacific_Halibut_01
speckled_sanddab_flatfish=Flatfish/Speckled_Sanddab|Flatfish_Speckled_Sanddab_01 chinook_salmon=Salmon/Chinook|Salmon_Chinook_01
coho_salmon=Salmon/Coho|Salmon_Coho_01 kokanee_salmon=Salmon/Kokanee|Salmon_Kokanee_01 red_herring=Salmon/Coho|Salmon_Coho_01
sockeye_salmon=Salmon/Sockeye|Salmon_Sockeye_01 diamond_turbot_flatfish=Flatfish/Diamond_Turbot|Flatfish_Diamond_Turbot_01
starry_flounder_flatfish=Flatfish/Starry_Flounder|Flatfish_Starry_Flounder_01 giant_sea_bass=Bass/Giant_Sea|Bass_Giant_Sea_01
largemouth_bass=Bass/Largemouth|Bass_Largemouth_01 silver_bass=Bass/White_Sea|Bass_White_Sea_01 smallmouth_bass=Bass/Smallmouth|Bass_Smallmouth_01
white_sea_bass=Bass/White_Sea|Bass_White_Sea_01 green_sturgeon=Sturgeon/Green|Sturgeon_Green_01 white_sturgeon=Sturgeon/White|Sturgeon_White_01
kern_brook_lamprey=Lamprey/Kern_Brook|Lamprey_Kern_Brook_01 klamath_river_lamprey=Lamprey/Klamath_River|Lamprey_Klamath_River_01
pit_klamath_brook_lamprey=Lamprey/Pit-Klamath_Brook|Lamprey_Pit-Klamath_Brook_01 western_brook_lamprey=Lamprey/Western_Brook|Lamprey_Western_Brook_01
striped_bass=Bass/Striped|Bass_Striped
""".split())
_now = None                                              # the Show of the newest join


def on() -> bool:
    return switches.on(SWITCH)


def _asset(path: str) -> str:
    return f"{path}.{path.rsplit('/', 1)[1]}"


def parts(key: str) -> tuple | None:
    """(mesh, graph, skin, clip) of this item, as the game's own paths; None for what is no fish."""
    skin = SKINS.get(key.removeprefix("fish_"))
    if skin is None:
        return None
    folder, name = skin.split("|")
    mesh, graph, clip = BODIES.get(folder) or BODIES[folder.split("/")[0]]
    return _asset(FISH + mesh), _asset(f"{CLIPS}AGV_AI_Fish_{graph}"), _asset(f"{FISH}{folder}/Materials/MI_{name}"), _asset(f"{CLIPS}Fish/{clip}")


def own_numbers() -> dict:
    """{path: our number} of every part that is not in the game's dictionary: the same in every run."""
    from . import sim
    paths = sorted({path for key in SKINS for path in parts(key)[:3]})
    return {path: FIRST + n for n, path in enumerate(paths) if sim.name_to_netid(path) is None}


def spawn_of(key: str) -> tuple:
    """(spawns.Spawn with the fish's body, {number: what is announced for it}, the clip). ValueError: it cannot be drawn."""
    from . import animals, producer, sim, spawns
    from .animal_bodies import MATERIALS
    from .inventory import AssetRef, ListOf
    of = parts(key)
    if of is None:
        raise ValueError(f"{key} is no fish")
    spawn, = spawns.parse_spawns(CARRIER + "+")
    if not spawn.ds or spawn.ds["instances"][0]["script"] != animals.AGENT:
        raise ValueError("the script that draws an animal is not known (ALTA_ANIMALS)")
    mine, told, numbers = own_numbers(), {}, []
    for path in of[:3]:
        number = sim.name_to_netid(path)
        if number is None:
            number = mine[path]
            told[number] = producer.ds_asset_id(path)
        numbers.append(number)
    mesh, graph, skin = map(AssetRef, numbers)
    first = spawn.ds["instances"][0]
    values = {member: value for member, value in first["state"]["var_values"].items() if member not in (animals.HIT_VOLUMES, animals.RIM)}
    values.update({animals.MESH: mesh, animals.GRAPH: graph, MATERIALS: ListOf(skin), animals.SCALE: 1.0})
    first = dict(first, state=dict(first["state"], var_values=values))
    return replace(spawn, ds=dict(spawn.ds, instances=[first, *spawn.ds["instances"][1:]])), told, of[3]


class Show:
    """One for each join, one fish at a time."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.number: int | None = None
        self.told: dict = {}

    def place(self) -> tuple:
        """((x, y, z), direction): before the eyes, across the picture."""
        fishing, combat = getattr(self.server, "fishing", None), getattr(self.server, "combat", None)
        x, y, z = combat.feet() if combat is not None else self.world.player.position
        yaw = math.radians(float(fishing.yaw() or 0.0) if fishing is not None and fishing.yaw is not None else 0.0)
        from .prompts import HEAD
        return (x + AHEAD * math.cos(yaw), y + AHEAD * math.sin(yaw), z + HEAD - BELOW), (math.degrees(yaw) + 270.0) % 360.0 - 180.0

    def entity(self, number: int, spawn, clip: str, appear: int):
        from . import producer, spawns
        at, yaw = self.place()
        e = spawns.build_entity(replace(spawn, location=at, yaw=yaw, ds=None), number, appear)
        pose = producer.ds_asset_id(clip)

        def moves(frame):
            spawns.put(e, *self.place(), frame)
            share = min(0.999, max(0, frame - appear) * 0.016 / SHOWN)
            return producer.encode_movement_bucket(e.position, rotation=e.rotation, scale=spawn.scale, pose=(pose, share))
        e.bucket_payloads[producer.MOVEMENT_BUCKET] = moves
        instances, sent = spawns.with_links(spawn.ds["instances"], number), producer.SentOnce()

        def ds_data(frame):
            if not sent.due(frame):
                return None
            sent.note(frame)
            return spawns.encode_ds_data(instances, spawn.ds.get("mode", spawns.SYNC_REMOTE), 0, spawn.ds.get("guid_index"), spawn.ds.get("guid_count"))
        e.ds_data, e.ds_lost = ds_data, sent.lost
        return e

    def heard(self, what: str, facts: dict) -> None:
        if _now is not self or not facts.get("fish"):
            return
        try:
            self.show(str(facts.get("item") or ""))
        except Exception as ex:  # noqa: BLE001 - it is caught all the same
            log.warning("[FISH] %s is not shown: %s: %s", facts.get("item"), type(ex).__name__, ex)
            self.hide(self.number)

    def show(self, key: str) -> int:
        from . import producer
        self.hide(self.number)
        prod = self.world.producer
        number = next((n for n in NUMBERS if n not in prod.entities), None)
        if number is None:
            raise ValueError("the one before is still leaving")
        spawn, told, clip = spawn_of(key)
        taken = [n for n, thing in told.items() if producer.ANNOUNCED.get(n, thing) != thing]
        if taken:
            raise ValueError(f"the numbers {taken} are taken")
        appear = max(1, prod.frame_index + 1)
        producer.try_out([self.entity(number, spawn, clip, appear)])
        producer.ANNOUNCED.update(told)                  # in the same message as the fish: a number nobody told stops the game
        self.told = told
        prod.add_entity(self.entity(number, spawn, clip, appear))
        self.number = number
        self.world.at(self.world.clock + SHOWN, lambda: self.hide(number))
        log.info("[FISH] %s is held up (entity %d, %d numbers announced)", key, number, len(told))
        return number

    def hide(self, number) -> None:
        if number is None or number != self.number:
            return
        self.world.producer.remove_entity(number)
        self.number, told, self.told = None, self.told, {}
        self.world.at(self.world.clock + LATER, lambda: self._free(told))

    def _free(self, told: dict) -> None:
        from . import producer
        for number in told:
            if number not in self.told:                  # the next fish may have the same
                producer.ANNOUNCED.pop(number, None)


def joined(server) -> Show | None:
    """HOOK: ds/server.py _join_windows."""
    global _now
    from . import events, producer
    _now = None
    for number in range(FIRST, LAST + 1):                # of a join that ended in the middle of it
        producer.ANNOUNCED.pop(number, None)
    if not on() or getattr(server, "fishing", None) is None:
        return None
    _now = made = Show(server)
    events.listen(made.heard, "fish")
    log.info("[FISH] a caught fish is held up (a form that was never sent)")
    return made
