"""/kit: everything there is to try out, in one go (26 December 2026, the owner's wish). OURS, the game has nothing like it.

    /kit            what is needed most goes into the backpack; all the rest lies in sacks in front of him, one for each kind of thing
    /kit guns       only that kind, into the backpack; what finds no room there lies in a sack at his feet
    /kit list       the words, and what each brings

It only ever adds. What the backpack has enough of is not given again, and a sack of the kit that still lies near is not put down twice.
What cannot be given (no room, no recorded layout) is said, never dropped in silence.

Nothing new is sent: the backpack is filled by give.py and the sacks are loot.Loot.drop's, as with /give and /spawn. The names are keys of
data/item_catalog.json; a name that this server cannot send is left out and counted in the answer."""
from __future__ import annotations

import logging
import math

from . import give, inventory, item_catalog

log = logging.getLogger("ds.commands")

MONEY = 1000.0                                           # OURS: dollars, topped up to this
FIRST = ("pistol_single_action,rifle_lever_action,shotgun_pump,wooden_bow,ammo_pistol_tier2*100,ammo_rifle_tier2*100,"
         "ammo_shotgun_tier2*100,arrows_tier1*100,axe_t2,pickaxe_t2,skinning_knife_t2,bandage_t2*20,consumable_healing_salve*5,"
         "consumable_healing_tonic,torch,weapon_lantern,dynamite*10,molotov_t3*10,tomahawk_t1*3,cooked_meal_stew*20")
# word -> (what it is, the things). At most 30 stacks each: so many go into an empty Small Backpack.
KINDS = {
    "guns": ("all other guns, bows and spears, and better ammunition",
             "pistol_double_action,powder_pistol,powder_rifle,rifle_repeater,rifle_bolt_action,rifle_breech_loader,shotgun_double_barrel,"
             "recurve_bow,spear,pistol_great_bison_unique,spear_white_stag_unique,ammo_powder_weapons_tier2*100,"
             "ammo_pistol_tier3*100,ammo_rifle_tier3*100,ammo_shotgun_tier3*100,ammo_powder_weapons_tier3*100,arrows_tier2*100,"
             "ammo_pistol_tier4*100,ammo_rifle_tier4*100,ammo_shotgun_tier4*100,ammo_powder_weapons_tier4*100,arrows_tier3*100,arrows_tier4*100"),
    "tools": ("axes, pickaxes, knives, things to throw, gliders, ladders",
              "axe_t1,axe_t3,axe_t4,axe_legendary_one_shot,pickaxe_t1,pickaxe_t3,pickaxe_t4,pickaxe_legendary_thrown,skinning_knife_t1,"
              "skinning_knife_t3,skinning_knife_t4,skinning_knife_butcher_unique,tomahawk_t2*3,tomahawk_t3*3,tomahawk_t4*3,"
              "tomahawk_legendary_throwing_knives*20,molotov_t4*10,candle*10,climbing_hook,glider_t2,glider_t3,glider_t4,"
              "glider_legendary_vertical_boost,ladder*5,consumable_bivouac"),
    "pistolmods": ("mods for pistols and shotguns",
                   "weapon_mod_da_pistol_counterweight,weapon_mod_da_pistol_dual_wield,weapon_mod_da_pistol_large_caliber,"
                   "weapon_mod_da_pistol_large_cylinder,weapon_mod_da_pistol_light_stock,weapon_mod_da_pistol_long_barrel,"
                   "weapon_mod_da_pistol_speed_loader,weapon_mod_sa_pistol_custom_grip,weapon_mod_sa_pistol_large_cylinder,"
                   "weapon_mod_sa_pistol_long_barrel,weapon_mod_sa_pistol_polished_cylinder,weapon_mod_sa_pistol_quick_draw_grip,"
                   "weapon_mod_sa_pistol_quick_hammer,weapon_mod_shotgun_db_choke,weapon_mod_shotgun_db_custom_grip,"
                   "weapon_mod_shotgun_db_light_stock,weapon_mod_shotgun_db_linked_hammers,weapon_mod_shotgun_db_sawed_off,"
                   "weapon_mod_shotgun_db_shell_ejector,weapon_mod_shotgun_pump_choke,weapon_mod_shotgun_pump_large_ammo_tube,"
                   "weapon_mod_shotgun_pump_light_stock,weapon_mod_shotgun_pump_slugs,weapon_mod_shotgun_pump_snap_port"),
    "riflemods": ("mods for rifles and the Recurve Bow",
                  "weapon_mod_repeater_carbine_ammo_increase,weapon_mod_repeater_carbine_bayonet,weapon_mod_repeater_carbine_light_stock,"
                  "weapon_mod_repeater_carbine_long_barrel,weapon_mod_repeater_carbine_overpressure_rounds,"
                  "weapon_mod_repeater_carbine_speed_loader,weapon_mod_rifle_ammo_increase,weapon_mod_rifle_fast_receiver,"
                  "weapon_mod_rifle_light_stock,weapon_mod_rifle_long_barrel,weapon_mod_rifle_reload_speed,weapon_mod_rifle_scope,"
                  "weapon_mod_rifle_spring_lever,weapon_mod_rifle_bolt_greased_bolt,weapon_mod_rifle_bolt_large_ammo_tube,"
                  "weapon_mod_rifle_bolt_light_scope,weapon_mod_rifle_bolt_light_stock,weapon_mod_rifle_bolt_power_stock,"
                  "weapon_mod_recurve_bow_custom_grip,weapon_mod_recurve_bow_focused_sight,weapon_mod_recurve_bow_heavy_limbs,"
                  "weapon_mod_recurve_bow_light_limbs,weapon_mod_recurve_bow_speed_string,weapon_mod_recurve_bow_stealth_string"),
    "clothes": ("every set of clothes",
                "hat_t2,hat_t3,hat_t4,shirt_t1,shirt_t2,shirt_t3,shirt_t4,pants_t1,pants_t2,pants_t3,pants_t4,coat_t3,coat_t4,"
                "gloves_t1,gloves_t2,gloves_t3,gloves_t4,boots_t1,boots_t2,boots_t3,boots_t4,hat_legion_sangre,coat_legion_sangre,"
                "shirt_legion_sangre,pants_legion_sangre,gloves_legion_sangre,boots_legion_sangre,hat_raccoon_hat,hat_bear_hat,hat_mining_hat_01"),
    "food": ("meals, raw food and poultices",
             "cooked_meal_chili*20,cooked_meal_roast*20,cooked_meal_pie*20,cooked_meal_flapjacks*20,cooked_meal_biscuits*20,"
             "cooked_meal_empanadas*20,cooked_meal_enchiladas*20,cooked_meal_fish_fry*20,cooked_meal_pemmican*20,cooked_meal_pozole*20,"
             "cooked_meal_scramble*20,cooked_food_jerky*20,cooked_food_bone_broth*20,moonshine*20,preserves*20,potato*20,corn*20,"
             "flour*50,sugar*50,tough_meat*20,meat_good*20,meat_prime*20,heal_primitive_poultice*20"),
    "materials": ("wood, stone, metal, leather and parts to craft, build and put up a tent with",
                  "timber_base*500,stone*500,stone_t2*200,stone_t3*200,iron_bar*200,copper_bar*200,bronze_bar*200,steel_bar*200,"
                  "iron_ore*50,coal*50,charcoal*50,cloth*100,leather*200,leather_t3*100,leather_t4*100,leather_strap*100,animal_hide*30,"
                  "animal_fat*100,sinew*100,herb*100,gunpowder*100,black_powder*100,component_building_common*100,"
                  "component_building_rare_t2_t3*20,component_tool_common_t2_t3*100,component_weapon_common_t1_t2*100"),
    "build": ("stations, storage boxes and furniture to put up",
              "workbench,processing_station_campfire,processing_station_kiln,processing_station_primitive_furnace,"
              "processing_station_blast_furnace,processing_station_stove,processing_station_tanning_rack_large,"
              "processing_station_saw_pedal_powered,processing_station_stamp_mill,processing_station_kitchen_mill,weapon_mod_bench,"
              "research_station,salvage_station,drafting_table,carpenter_bench,horse_tack,storage_box_common_t1,storage_box_common_t4,"
              "storage_cabinet,shipping_bin,mailbox,log_holder,log_sled,furniture_bedroll,furniture_bed_single,furniture_piano,"
              "furniture_dining_chair,item_lantern,travel_map,sign_wall_blank_01"),
    "fish": ("fishing poles, bait, fishing clothes and some fish to cut up",
             "fishing_pole_t1,fishing_pole_t2,fishing_pole_t3,fishing_pole_t4,fishing_bait_basic*50,fishing_bait_improved*50,"
             "fishing_bait_premium*50,fishing_bait_signature_custom*20,hat_fishing_01,gloves_fishing_01,inventory_expansion_fishing_bag_t3,"
             "consumable_randomized_fishing_chest,fishing_recipe_in_a_bottle,fish_lake_trout,fish_chinook_salmon"),
    "horse": ("saddles, saddlebags, bridle, shoes and horse food",
              "horse_equipment_saddle_tier2,horse_equipment_saddle_tier3,horse_equipment_saddle_tier4,horse_equipment_saddle_extra_trait_unique,"
              "horse_equipment_bags_tier1,horse_equipment_bags_tier2,horse_equipment_bags_tier3,horse_equipment_bags_tier4,"
              "horse_equipment_bridle_tier1,horse_equipment_shoes_tier1,horse_food_basic*20"),
    "other": ("bags to wear, the Large Backpack, map pieces, letter boxes, schematics and some recipes",
              "backpack_upgrade_t3,inventory_expansion_hunting_bag_t4,inventory_expansion_mining_legendary,map_fragment*8,"
              "consumable_challenge_random_rare_recipe,consumable_challenge_random_uncommon_recipe,consumable_purchaseable_pv_p_chest,"
              "consumable_random_weapon_mod_sa_pistol,consumable_random_weapon_mod_rifle,consumable_random_weapon_mod_shotgun_pump,"
              "crafting_recipe_axe_t3,crafting_recipe_healing_salve,crafting_recipe_ladder,crafting_recipe_dynamite,"
              "crafting_recipe_storage_chest_common_t2,crafting_recipe_piano,piano_roll_song1,feather*10"),
}
IN_A_ROW, AHEAD, BEHIND, BESIDE = 4, 300.0, 200.0, 200.0        # OURS: units; the sacks stand in rows of four, so that F takes the one looked at
NEAR = 6_000.0                                           # OURS: a sack of the kit that lies no farther away is not put down again


def sack_name(word: str) -> str:
    return f"Kit: {word}"                                # never "Dropped items": dropped.py would put his own things in with it


def order(text: str) -> list[tuple[str, float]]:
    """[(key, how many)] of one of the lists above."""
    return [give.read_order(item) for item in text.split(",")]


def _known(rows) -> tuple[dict, list]:
    """What this server can send as {key: how many}, and the names it cannot."""
    good, wrong = {}, []
    for key, count in rows:
        if key in inventory.ITEMS and item_catalog.ready(key, inventory.ITEMS):
            good[key] = good.get(key, 0.0) + count
        else:
            wrong.append(key)
    return good, wrong


def _has(giver, key: str) -> float:
    """How many of it are in the backpack, or on their way there."""
    bag = giver.world.bag
    return sum(n for _, there, n in (*bag.slots.values(), *giver.waiting) if there == key)


def _into_backpack(giver, wanted: dict) -> tuple[int, dict]:
    """Tops the backpack up to `wanted`. -> how many kinds came, and what found no place."""
    came, left = 0, {}
    for key, count in wanted.items():
        missing = count - _has(giver, key)
        if missing <= 0:
            continue
        said = giver.try_give(key, missing)
        if said.startswith("Given"):
            came += 1
        else:
            left[key] = missing
    return came, left


def _lies_near(commands, name: str) -> bool:
    boxes, things, here = commands.ds.loot.boxes, commands.world.things, commands.world.player.position
    return any(box.name == name and box.holds and n in things and math.dist(things[n].place[:2], here[:2]) <= NEAR
               for n, box in boxes.items())


def _sack(commands, word: str, holds: dict, ahead: float, right: float) -> bool:
    """One sack on the ground, as high as the player stands himself where the map is off (commands._spot). False: the messages to
    the game have no room for another thing."""
    commands._make_room(commands.world.THING_BITS)
    try:
        commands._note(commands.ds.loot.drop(holds, commands._spot(ahead, right, as_he_stands=True), name=sack_name(word)))
    except ValueError as ex:
        log.warning("[KIT] no sack for %s: %s", word, ex)
        return False
    return True


def _money(commands) -> bool:
    from .commands import CASH
    purse = getattr(commands.panels, "purse", None)
    if purse is None or purse.amounts.get(CASH, 0.0) >= MONEY:
        return False
    purse.amounts[CASH] = MONEY
    commands.panels._changed()
    return True


def _rest(commands, left: dict) -> str:
    """What found no room in the backpack, into a sack at his feet."""
    if not left:
        return ""
    if getattr(commands.ds, "loot", None) is not None and _sack(commands, "the rest", left, 0.0, 0.0):
        return f" {len(left)} more found no room and lie in a sack at your feet."
    return f" {len(left)} more found no room and were not given: {', '.join(left)}."


def _everything(commands, giver) -> str:
    wanted, wrong = _known(order(FIRST))
    came, left = _into_backpack(giver, wanted)
    lines = [f"{came} kinds of things are in your backpack" + (f", and you have {MONEY:g} dollars." if _money(commands) else ".")
             + _rest(commands, left)]
    if getattr(commands.ds, "loot", None) is None:
        return lines[0] + " There are no sacks without ALTA_LOOT: say /kit guns and so on, /kit list names them."
    rows, there, without, spot = [], [], [], 0
    for word, (_, text) in KINDS.items():
        if _lies_near(commands, sack_name(word)):
            there.append(word)
            continue
        holds, bad = _known(order(text))
        wrong += bad
        row, place = divmod(spot, IN_A_ROW)
        if not holds or not _sack(commands, word, holds, AHEAD + row * BEHIND, (place - (IN_A_ROW - 1) / 2) * BESIDE):
            without.append(word)
            continue
        if place == 0:
            rows.append([])
        rows[-1].append(word)
        spot += 1
    if rows:
        lines.append("The rest is in sacks in front of you, F takes one. From left to right, the nearest row first: "
                     + "; ".join(", ".join(row) for row in rows) + ".")
    if there:
        lines.append(f"Still lying near you from before: {', '.join(there)}.")
    if without:
        lines.append(f"No room for a sack with {', '.join(without)}: say /kit {without[0]} for it.")
    if wrong:
        log.warning("[KIT] this server cannot send: %s", ", ".join(wrong))
        lines.append(f"{len(wrong)} things cannot be given here; the log names them.")
    return "\n".join(lines)


def answer(commands, rest: str) -> str:
    from .commands import Refused
    word = rest.strip().lower()
    if word == "list":
        return "\n".join(["/kit gives all of it. One kind only:"] + [f"/kit {name}: {what}" for name, (what, _) in KINDS.items()])
    if word and word not in KINDS:
        raise Refused("write /kit, /kit list, or one of these behind it: " + ", ".join(KINDS))
    giver = commands._part("giver", "there is no backpack")
    if commands.world.bag is None or commands.panels is None:
        raise Refused("there is no backpack")
    if not word:
        return _everything(commands, giver)
    wanted, wrong = _known(order(KINDS[word][1]))
    came, left = _into_backpack(giver, wanted)
    if wrong:
        log.warning("[KIT] this server cannot send: %s", ", ".join(wrong))
    return (f"{came} kinds of things are in your backpack." if came else "Nothing new went into your backpack.") + _rest(commands, left) + (
        f" {len(wrong)} cannot be given here; the log names them." if wrong else "")
