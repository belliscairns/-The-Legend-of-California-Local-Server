"""/test npcs, animals, chests, stations, build: all there is of one kind side by side in front of the player, to look at and to try out
(26 December 2026, the owner's wish). OURS, for tests: the game has nothing like it. commands.Commands.cmd_test asks here for every word but "off".

    /test npcs      the people. They cannot move or shoot
    /test animals   one of each kind of animal. They stay where they are, can be shot, and the dead ones can be skinned
    /test chests    one of each chest, crate and pile, and a sack: all full, and full again when it is said again
    /test stations  the crafting stations, and materials for them in the backpack (kit.py's list)
    /test build     the pieces of a house and the furniture. Pictures only: F and P do nothing at them
    /test npcs 2    those that had no room in the first row; the same for the others
    /test build left    what is left out
    /test who       the name of the one he looks at
    /test off       takes away whatever /test put there. One row at a time: another word takes the one before away

Another row is one more word in LINEUPS. No switch: it does nothing until it is typed.

THEY DO NOTHING (Thing.lineup). bandits.py gives them no mind, so they never see, hear, walk, aim or shoot; prey.py, predators.py and
animal_ways.py pass over the animals. Everybody else goes on as ever. They still jerk when they are hit, fall when they are dead and are
taken away with the other dead.
NOTHING OF THEM STAYS in the save. trial_area.kept_out leaves the chests and stations out, `scrub` what the parts of the save note by a
station's place, trade.py gives nothing back for them, and P does not take a station down. combat.py neither counts a death (jobs,
challenges, tutorial, the guards of a place) nor leaves a sack; opening a chest and skinning count for no challenge. What he takes out of a
chest or off an animal, and the materials, are his.

NOTHING NEW IS SENT.
  people, animals, chests   UNSENT, UNSENT_ANIMALS, UNSENT_CHESTS: forms that no log of a run on the owner's PC has (all 646 looked through on 26
            December). They are left out of the row, because a form the game never had can close it. Once one was seen, move its line up.
            Of an animal one tier stands there: the tiers differ in health, not in the body.
  stations, build   the form of every placed thing (loot.placed, SEEN) with a mesh of the game's own list, as /place and the build menu send
            it. placing._picture refuses what has no such picture, and that is left out. MANY OF THESE MESHES were never looked at
            in the game: the logs have a dozen things put up."""
from __future__ import annotations

import logging
import math
import re
from typing import NamedTuple

from .guards_near import ONE                             # the bits of a man at his largest

log = logging.getLogger("ds.commands")

AHEAD, APART = 1_100.0, 190.0                            # OURS: how far the row is, and from one to the next
THING = 730                                              # sim.Simulation.THING_BITS
BEHIND = 600.0                                           # OURS: from one line of a row to the next
SPARE = 5_000                                            # interest.SPARE_BITS: bits of a message that stay free for hit marks, windows, ...
MOST_NAMED = 20                                          # so many that are left out are named at once
LONGEST = 280                                            # letters of a line in the chat (300 are its most)
TURNS = (0.0, 45.0, -45.0, 90.0, -90.0, 135.0, -135.0, 180.0)

NPCS = (                                                 # (name in data/people.json, what the player reads); the tiers: READ, the recipes
    ("bandit_bow", "Outlander, bow"),
    ("bandit_pistol", "Bandit without a tier, pistol"),
    ("bandit_sapistol", "Bandit without a tier, single-action revolver"),
    ("bandit_pistol_t2", "Desperado, pistol"),
    ("bandit_sapistol_t2", "Desperado, single-action revolver"),
    ("bandit_breech_t2", "Desperado, breech rifle"),
    ("bandit_shotgunner_t2", "Desperado, shotgun"),
    ("bandit_pistol_t3", "Syndicate, pistol"),
    ("bandit_carbine_t3", "Syndicate, rifle"),
    ("bandit_shotgunner_t3", "Syndicate, shotgun"),
    ("bandit_pistol_t4", "Legion Sangre, pistol"),
    ("bandit_carbine_t4", "Legion Sangre, rifle"),
    ("bandit_shotgunner_t4", "Legion Sangre, shotgun"),
    ("vendor_outpost", "Shopkeeper of an outpost"),
    ("vendor_stable", "Stable keeper"),
    ("vendor_wandering", "Wandering trader"),
)
UNSENT = (
    ("bandit_breech", "Bandit without a tier, breech rifle"),
    ("bandit_carbine", "Bandit without a tier, rifle"),
    ("bandit_shotgunner", "Bandit without a tier, shotgun"),
    ("bandit_carbine_t2", "Desperado, rifle"),
    ("bandit_sniper_t4", "Legion Sangre, sniper"),
    ("bandit_pistol_t5", "Sangre Elite, pistol"),
    ("bandit_carbine_t5", "Sangre Elite, rifle"),
    ("bandit_shotgunner_t5", "Sangre Elite, shotgun"),
    ("bandit_sniper_t5", "Sangre Elite, sniper"),
    ("vendor_prospector", "Prospector"),
    ("vendor_fishing", "Fishing shopkeeper"),
    ("vendor_pvp", "Black market dealer"),
)
ANIMALS = (                                              # one of each body: (name in spawns.RECIPES, what the player reads)
    ("rabbit_base", "Rabbit"), ("raccoon", "Raccoon"), ("tortoise", "Tortoise"),
    ("fox_base", "Fox"), ("fox_red_regional_color_variant", "Red fox"), ("fox_grey_regional_color_variant", "Grey fox"),
    ("doe", "Doe"), ("deer_stag_tier3", "Stag"), ("antelope_tier1", "Antelope"), ("big_horn_tier1", "Bighorn sheep"),
    ("elk_cow_tier1", "Elk cow"), ("bison_tier2", "Bison"),
    ("boar_tier1", "Boar"), ("coyote_tier1", "Coyote"), ("bobcat_tier2", "Bobcat"), ("wolf_tier1", "Wolf"),
    ("cougar_tier3", "Mountain lion"), ("jaguar_tier3", "Jaguar"), ("bear_tier2", "Bear"),
    ("gull_stationary", "Seagull"), ("crow_stationary", "Crow"), ("vulture_stationary", "Vulture"),
    ("horse", "Horse"), ("mule", "Mule"),
)
UNSENT_ANIMALS = (
    ("elk_bull_tier1", "Elk bull"), ("deer_white_stag_rare_spawn", "White stag"), ("fox_kit_regional_color_variant", "Fox kit"),
    ("snake", "Snake"), ("bat", "Bat"), ("dog", "Dog"), ("dire_wolf_tier3", "Dire wolf"), ("black_panther_rare_spawn", "Black panther"),
    ("bear_albino_rare_spawn", "Albino bear"), ("boar_giant_boar_rare_spawn", "Giant boar"), ("great_bison_rare_spawn", "Great bison"),
    ("hawk_stationary", "Hawk"), ("eagle_stationary_new", "Eagle"), ("condor_stationary", "Condor"),      # only circling ones were sent
)
SACK = "sack"
CHESTS = (                                               # (kind of loot.boxes(), what the player reads)
    ("chest_small", "Small Chest"), ("chest_medium", "Medium Chest"), ("chest_hideout_stash", "Hideout Stash"),
    ("poi_main_chest", "Stronghold Chest"), ("invasion_dungeon_main_chest", "War Chest"), ("chest_pv_p", "Contraband Cache"),
    ("spoi_shipwreck_loot", "Ship's Treasure"), ("chest_supply_box", "Supply Box"), ("chest_ammo_crate", "Ammo Box"),
    ("chest_food_crate", "Food Crate"), ("camp_supplies", "Camp Supplies"), ("flavor_butcher_crate", "Butcher Crate"),
    ("flavor_med_supplies", "Medical Supplies"), ("flavor_toolbox", "Toolbox"), ("flavor_mine_crate", "Mine Cart"),
    ("flavor_construction_pile", "Construction Pile"), ("flavor_lumber_pile", "Lumber Pile"), ("flavor_wood_pile", "Wood Pile"),
    (SACK, "Sack"),
)
UNSENT_CHESTS = (("spoi_safehouse_loot", "Stolen Coins"), ("bundle_legendary_glider", "Mysterious Box"), ("bird_nest", "Bird Nest"),
                 ("cave_mushroom", "Cave Truffle"), ("flavor_mine_bucket", "Ore Bucket"))
IN_THE_SACK = {"potato": 3, "stone": 5}
STATIONS = ("workbench", "workbench_cabin", "carpenter_bench", "weapon_mod_bench", "research_station", "salvage_station", "drafting_table",
            "horse_tack", "processing_station_campfire", "processing_station_stove", "processing_station_kitchen_stove",
            "processing_station_kitchen_mill", "processing_station_primitive_furnace", "processing_station_industrial_furnace",
            "processing_station_blast_furnace", "processing_station_kiln", "processing_station_tanning_rack_primitive",
            "processing_station_tanning_rack_large", "processing_station_saw_pedal_powered", "processing_station_saw_mill",
            "processing_station_stamp_mill", "processing_station_stamp_mill_double")
MORE_MATERIALS = "tough_meat*10,corn*20,iron_pure_ore*20,flux*10,coke*20"        # for the campfire, the kitchen mill and the blast furnace
# Not furniture: stations, what only the world has, whole houses and the tent, what stands for a claim or a ranch.
NOT_FURNITURE = re.compile(r"^(processing_station_|building_|outpost_bed_|temp_|land_claim_|stagecoach_)|_lootable$|_controller$|_template$")


class Row(NamedTuple):
    rows: object                                         # commands -> (those who stand there, those left out), each (key, label)
    make: object                                         # (commands, key, ahead, right) -> the number of the thing
    said: str                                            # the first line; {} is where they are
    ends: str                                            # a last word, before /test who and /test off
    side: int = 12                                       # so many side by side
    deep: int = 1                                        # so many such lines, one behind the other
    apart: float = 300.0
    bits: int = ONE                                      # of one in every message
    first: object = None                                 # commands -> a line, once they stand


def still(thing) -> bool:
    """HOOK, bandits, prey, animal_ways, animal_more, combat, skinning, loot, placing, trade: one of a row. It does nothing, and nothing of it counts."""
    return bool(getattr(thing, "lineup", None))


def numbers(world) -> set:
    """HOOK, trial_area.kept_out: what is not written into the save."""
    return {n for n, thing in world.things.items() if still(thing)}


def scrub(world, value):
    """HOOK, persistence.py: the piece of a save without what its parts note by the place of a station of the row ("key@x,y"): its fuel, its
    work, its level. The same object when there never was one."""
    spots = getattr(world, "lineup_spots", None)
    if not spots:
        return value

    def ours(name) -> bool:
        return isinstance(name, str) and any(name == spot or name.startswith(spot + ",") for spot in spots)

    def clean(v):
        if isinstance(v, dict):
            return {k: clean(one) for k, one in v.items() if not ours(k)}
        return [clean(one) for one in v if not ours(one)] if isinstance(v, list) else v
    return clean(value)


# -- how one of each kind is made --
def _being(commands, key: str, ahead: float, right: float) -> int:
    made = commands._thing(key, ahead, right)
    animal = getattr(commands.world.things[made].entity, "animal", None)
    if animal is not None:
        animal.roam = False                              # it does not walk about by itself either
    return made


def _chest(commands, key: str, ahead: float, right: float) -> int:
    from . import lawless, loot, more_chests
    from .commands import Refused
    if key == SACK:
        boxes = commands._part("loot", "a sack needs ALTA_LOOT")
        commands._make_room(commands.world.THING_BITS)
        return commands._note(boxes.drop(IN_THE_SACK, commands._spot(ahead, right), round(commands.yaw + 180.0, 1), "Sack"))
    row = loot.boxes()[key]
    if key in (lawless.CACHE, more_chests.SHIP) and more_chests.drawn(key, lawless.drawn(key, row)) is row:
        raise Refused("its own picture was never tried")  # they are drawn as another chest, with their switches
    made = commands._box(key, ahead, right)
    commands.ds.loot.boxes[made].sure = True             # loot.py: the dice are thrown until there is something in it
    return made


def _station(commands, key: str, ahead: float, right: float) -> int:
    made = _picture(commands, key, ahead, right)
    commands._trade().placing.up[made] = key             # as local_world.py puts a saved one back: nothing is paid and no challenge counts it
    world = commands.world
    x, y = world.things[made].place[:2]
    world.lineup_spots = {*getattr(world, "lineup_spots", ()), f"{key}@{round(x)},{round(y)}"}
    return made


def _picture(commands, key: str, ahead: float, right: float) -> int:
    """It stands there and is nothing but its picture: placing.up does not know it."""
    from . import loot, placing
    p = commands._trade().placing
    picture = placing.picture(p.row(key))
    commands._make_room(commands.world.THING_BITS)
    return commands._note(commands.world.add_thing(
        loot._spawn(loot.BAG_CARRIER, picture, commands._spot(ahead, right), round(commands.yaw + 180.0, 1))).number)


# -- what stands in the rows that are asked from the server's own lists --
def _shown(commands, keys, label) -> tuple:
    """(those the server has a picture for, the others)"""
    from . import placing
    from .commands import Refused as No
    from .trade import Refused
    p, there, left = commands._trade().placing, [], []
    for key in keys:
        try:
            placing._picture(p.row(key))
        except (Refused, No, ValueError):
            left.append((key, label(key)))
        else:
            there.append((key, label(key)))
    return tuple(there), tuple(left)


def _stations(commands) -> tuple:
    from .trade import name_of
    return _shown(commands, STATIONS, name_of)


def _build(commands) -> tuple:
    from . import building
    from .trade import data, name_of
    kit = building.data()["kit"]
    order = ("Floor", "Wall", "Doors", "Windows", "Roof", "Stairs", "Railings", "Posts", "Awnings", "Chimneys")
    pieces = sorted(kit, key=lambda k: order.index(kit[k]["category"]) if kit[k]["category"] in order else len(order))
    others = sorted(k for k in {**data()["placed"], **building.data()["placed"]}
                    if k not in kit and k not in STATIONS and not NOT_FURNITURE.search(k))
    there, left = _shown(commands, pieces, lambda k: re.sub(r"(?<=[a-z][a-z])(?=\d)", " ", kit[k]["name"]))
    more, gone = _shown(commands, others, name_of)
    return there + more, left + gone


def _materials(commands) -> str:
    from . import kit
    giver = commands._part("giver", "there is no backpack")
    wanted, _ = kit._known(kit.order(MORE_MATERIALS + "," + kit.KINDS["materials"][1]))
    came, left = kit._into_backpack(giver, wanted)
    world, before = commands.world, set(commands.world.things)
    said = kit._rest(commands, left)
    for made in set(world.things) - before:              # the sack with what found no room goes with the row
        world.things[made].lineup = SACK, "Sack of materials"
        world.test_things.append(made)
    return ("Materials for them are in your backpack, and stay yours." if came or not left else "") + said


LINEUPS = {                                              # /test <word>
    "npcs": Row(lambda _: (NPCS, UNSENT), _being, "{n} people stand {way}. They cannot move or shoot.",
                "Shopkeepers cannot be hurt.", side=16, apart=APART),
    "animals": Row(lambda _: (ANIMALS, UNSENT_ANIMALS), _being, "{n} animals stand {way}. They stay where they are, and you can shoot and "
                   "skin them.", "Horse and mule cannot be skinned."),
    "chests": Row(lambda _: (CHESTS, UNSENT_CHESTS), _chest, "{n} chests and sacks lie {way}, all full. F opens one.",
                  "/test chests fills them all again.", side=10, deep=2, apart=250.0, bits=THING),
    "stations": Row(_stations, _station, "{n} stations stand {way}. F opens one.", "The two saws need a log you carry to them. Take your things out before /test off.",
                    side=6, deep=4, apart=500.0, bits=THING, first=_materials),
    "build": Row(_build, _picture, "{n} building pieces and furniture stand {way}, only to look at.", "Whole houses and the tent are not among them.",
                 side=6, deep=4, apart=550.0, bits=THING),
}
LABELS = {key: label for rows in (NPCS, UNSENT) for key, label in rows}


def _fits(world, row: Row, most: int) -> int:
    """So many have room in a message, the wild animals making way."""
    most = min(most, row.side * row.deep)
    if world.room_bits is None:
        return most
    return max(0, min(most, int((world.free_for_life(world.wild_numbers(), moving=row.bits > THING) - SPARE) // row.bits)))


def _turn(commands, places) -> float:
    """The way nearest to his look where the most of them stand on good ground and about as high as he does."""
    from . import terrain
    from .commands import LEVEL
    if not terrain.land():
        return 0.0
    looks, feet = commands.yaw, commands.world.player.position[2]

    def good(turn: float) -> int:
        commands.yaw = looks + turn
        spots = [commands._spot(*place) for place in places]
        return sum(commands._good_ground(x, y) and abs(z - feet) <= LEVEL for x, y, z in spots)
    try:
        return max(TURNS, key=good)                      # the first of equals
    finally:
        commands.yaw = looks


def _lines(parts, end: str = ".") -> list[str]:
    """The parts with commas between, over as many lines as the chat needs."""
    out = [""]
    for n, part in enumerate(parts, 1):
        part += end if n == len(parts) else ","
        if out[-1] and len(out[-1]) + 1 + len(part) > LONGEST:
            out.append("")
        out[-1] += (" " if out[-1] else "") + part
    return out


def who(commands) -> str:
    thing = commands.world.things[commands._target()]
    from . import people
    key, label = getattr(thing, "lineup", None) or (people.name_of(thing.key),) * 2
    return f"{LABELS.get(key, label)} ({key}, number {thing.number})"


def left(commands, word: str) -> str:
    _, unsent = LINEUPS[word].rows(commands)
    if not unsent:
        return f"Nothing is left out of /test {word}."
    return "\n".join(_lines([f"Left out of /test {word}, the server has no picture for them that was tried: " + unsent[0][1],
                             *(label for _, label in unsent[1:])]))


def show(commands, word: str, page: str) -> str:
    """The row of this word. What /test put there before is gone already."""
    from . import terrain
    from .commands import Refused
    row, world, looks = LINEUPS[word], commands.world, commands.yaw
    rows, unsent = row.rows(commands)
    fits = _fits(world, row, len(rows))
    if not fits:
        raise Refused("there is no room for anything here: too much stands around you. Go away from towns and camps and try again")
    asked, size = getattr(world, "lineup_page", ("", 0))
    if page != "1" and asked == word and size:
        fits = min(fits, size)                           # page 2 begins where page 1 ended, or earlier; never later
    pages = -(-len(rows) // fits)
    if not 1 <= int(page) <= pages:
        raise Refused(f"all {len(rows)} fit at once: write /test {word}" if pages == 1 else f"there are {pages} pages: /test {word} 1 to {pages}")
    world.lineup_page = word, fits
    first = (int(page) - 1) * fits
    here = rows[first:first + fits]
    places = []
    for n in range(len(here)):
        line, at = divmod(n, row.side)
        places.append((AHEAD + line * BEHIND, (at - (min(row.side, len(here) - line * row.side) - 1) / 2) * row.apart))
    turn, taken, there, without = _turn(commands, places), [], [], []
    commands.yaw = looks + turn
    try:
        for n, ((key, label), place) in enumerate(zip(here, places)):
            try:
                if terrain.land():
                    place = commands._free_place(*place, taken)
                made = row.make(commands, key, *place)
            except Exception as ex:  # noqa: BLE001 - one that cannot be made must not keep the others away
                without.append(f"{label} ({ex.args[0] if ex.args else type(ex).__name__})")
                continue
            world.things[made].lineup = key, label
            world.test_things.append(made)
            log.info("[TEST] %s is entity %d", key, made)
            taken.append(place)
            there.append((n // row.side, place[1], label))
    finally:
        commands.yaw = looks
    if not there:
        raise Refused("nothing could stand here: " + without[0])
    way = {0: "in front of you", 180: "behind you"}.get(abs(round(turn)), f"to your {'right' if turn > 0 else 'left'}")
    there.sort(key=lambda one: one[:2])                  # one may have had to step aside for a rock
    out = [row.said.format(n=len(there), way=way) + (" From left to right:" if there[-1][0] == 0 else " From left to right, the nearest line first:")]
    out += _lines([f"{n} {label}" for n, (*_, label) in enumerate(there, 1)])
    if row.first is not None:
        out.append(row.first(commands))
    if pages > 1:
        out.append(f"This is page {page} of {pages}, more do not fit at once. /test {word} {int(page) % pages + 1} shows the next.")
    if without:
        out += _lines(["Not placed: " + without[0], *without[1:]])
    if len(unsent) > MOST_NAMED:
        out.append(f"{len(unsent)} more are left out, the server has no picture for them that was tried. /test {word} left names them.")
    elif unsent:
        out += _lines(["Left out, never tried in the game: " + unsent[0][1], *(label for _, label in unsent[1:])])
    out.append(row.ends + " /test who names the one you look at. /test off takes all away.")
    return "\n".join(line for line in out if line)


def answer(commands, rest: str) -> str:
    """/test with a word."""
    from .commands import Refused
    word, _, page = rest.lower().partition(" ")
    page = page.strip()
    if word == "who" and not page:
        return who(commands)
    if word in LINEUPS and page == "left":
        return left(commands, word)
    if word not in LINEUPS or not (page or "1").isdecimal():
        raise Refused("write /test, " + ", ".join(f"/test {w}" for w in LINEUPS) + ", /test who or /test off")
    commands.clear_test()
    return show(commands, word, page or "1")
