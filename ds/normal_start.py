"""What a normal start of the server switches on, so that nobody has to type settings (22 December 2026).

ds.play sets these when it starts, each one only if it is not set already: `set ALTA_MONEY=0` before the start still
turns the money off. ALTA_NORMAL_START=0 leaves all of them out, for a bare test. Only what was SEEN working in the
game belongs here; the rest stays behind its own setting until then."""
from __future__ import annotations

import os

# What stood at the start until 24 December 2026. Nothing is placed there now: the chat command /test (commands.py) brings all of it,
# in front of wherever the player is. As in ALTA_SPAWNS: name@forward,right,up,yaw.
# Run 161022: the animals, walking about; run 142437 and later ones: the barrel. An animal walks up to 6 m from its place,
# so they stand where nobody else is: until 22 December, 16:50, the bear walked through the bandits after 7 seconds.
TEST_THINGS = ("barrel+@450,-200,0|vendor_stable+@600,-450,0|vendor_outpost+@650,450,0|horse+@900,-650,0|"
               "bandit_pistol_t2+@1700,-300,0,180|bandit_shotgunner_t2+@1750,-100,0,180|bandit_carbine_t3+@1800,100,0,180|"
               "bandit_bow+@1700,300,0,180|"
               "doe+@500,-1500,0|bear_tier2+@2800,0,0|wolf_tier1+@1900,-1500,0|rabbit_base+@-900,0,0|deer_stag_tier3+@1900,1500,0")
TEST_BOXES = ("chest_small@1000,100|chest_medium@1000,300|chest_supply_box@1000,500|chest_ammo_crate@1000,700|"
              "chest_food_crate@1000,900|flavor_lumber_pile@1000,1100")
TEST_MAILBOX = (400.0, 250.0)

NORMAL = {
    "ALTA_MONEY": "125",                                       # run 145804: 125.00 in the inventory
    "ALTA_BAG": "stone*3,potato*5,ammo_rifle_tier2*50,hat_t2,spear,wooden_bow,shotgun_pump,rifle_repeater,"
                "pistol_double_action,pickaxe_t1",     # runs 160104, 161626: a right click takes a weapon in the hand
    "ALTA_WEAPON": "pistol_single_action,rifle_lever_action,axe",     # run 160329: keys 3, 1 and 4, fire, R
    "ALTA_WEAPON_ITEM": "1",                                   # run 161022: the number of rounds beside the weapon
    "ALTA_ANIMALS": "wander",
    "ALTA_WILDLIFE": "1",                                      # a few of the region's own kind (deer, elk or antelope), far apart
    "ALTA_PEOPLE": "live,pose",                                # run 161939: shopkeepers and bandits, standing
    "ALTA_LOOT": "drops",                                      # chests and sacks work (run 162121), none is placed at the start
    "ALTA_ITEM_DROP": "1",                                     # run 162441: dragged out of the window it lies there as a sack
    "ALTA_COMBAT": "1",                                        # run 174538: shots hit bandits, two in the body or one in the head kill
    "ALTA_DOWNED": "1",                                        # runs 184311, 185044: BLEEDING OUT at 0 health, the ragdoll, up again
    # Run 185440: they aim, fire and hit. The owner wants it on; "back" = only when shot at, so nobody dies while standing at the start.
    "ALTA_BANDITS": "back",
    "ALTA_GUNFIRE": "1",                                       # run 185440: the flash at the gun of a bandit who fires
    "ALTA_WINDOWS": "1",                                       # runs 160846, 162441: all open and close; most are empty inside
    "ALTA_GIVE_COMMANDS": "1",                                 # run 162441: /give <item> [count] in the chat box
}

# ALTA_START_KIT=game (run_everything.bat; the owner's choice, 24 December 2026): a new character has what the game gives him, and that
# is an empty Small Backpack, the Survivor's Pants and Shirt, bare hands and no money (READ, DR_PlayerContainers "Starting Gear"; SEEN,
# run 175106). "empty" is a word of these settings, for a batch file cannot set an empty value. cash*0: a purse with nothing in it.
# Without it the things above, for tests; the chat command /testkit gives those at any time. Who is in the save keeps what he has.
GAME_KIT = {"ALTA_MONEY": "cash*0", "ALTA_BAG": "empty", "ALTA_WEAPON": "empty"}
TEST_KIT = NORMAL["ALTA_WEAPON"] + "," + NORMAL["ALTA_BAG"]
# /testkit with a word: what it takes to try one thing of the waiting hidden runs (HIDDEN_RUNS_2026-12-25.md)
TEST_KITS = {
    "throw": "tomahawk_t1*3,dynamite*3,molotov_t3*3,spear",
    "heal": "bandage_t2*5,potato*5",
    "light": "torch,weapon_lantern,candle*3",
    "tools": "axe_t1,axe_t2,axe_t4,pickaxe_t1,pickaxe_t2,pickaxe_t4",
    "guns": "pistol_single_action,shotgun_double_barrel,rifle_bolt_action,ammo_pistol_tier2*50,ammo_shotgun_tier2*50,ammo_rifle_tier2*50",
    "bow": "wooden_bow,recurve_bow,arrows_tier1*40",
    "fish": "fishing_pole_t1,fishing_bait_basic*10",
    "camp": "processing_station_campfire,ladder,log*10,stone*50,timber_base*50,iron_bar*20",
    "horse": "horse_equipment_saddle_tier1",
}
TEST_MONEY = float(NORMAL["ALTA_MONEY"])

# With ALTA_ZONES=1 (encounters.py) animals and bandits come by themselves, by the danger of the area. ALTA_ZONES, ALTA_SOLID and ALTA_MAP are not in NORMAL yet: NOT SEEN in the game.
WITH_ZONES = {
    "ALTA_WILDLIFE": "0",
}


def apply(environ=os.environ) -> list[str]:
    """Set what is not set yet. -> the names that were added."""
    if environ.get("ALTA_NORMAL_START", "1").strip().lower() in ("0", "off", "no", "false"):
        return []
    zones = environ.get("ALTA_ZONES", "").strip().lower() not in ("", "0", "off", "no", "false")
    normal = {**NORMAL, **WITH_ZONES} if zones else NORMAL
    if environ.get("ALTA_START_KIT", "").strip().lower() == "game":
        normal = {**normal, **GAME_KIT}
    added = [name for name in normal if name not in environ]
    for name in added:
        environ[name] = normal[name]
    return added


def described(environ=os.environ) -> str:
    """Every ALTA_ setting of this run, for the log: without it a run cannot be repeated from its folder."""
    return ", ".join(f"{k}={v}" for k, v in sorted(environ.items()) if k.startswith("ALTA_")) or "none"
