"""The waiting hidden runs of 25 December 2026, ready to start: `python tools/hidden_run.py --plan C2` (--plans lists them, --show tells the steps).

One plan is one row of project-status/01-status-and-next-steps/HIDDEN_RUNS_2026-12-25.md: that list says the order, the rules and the notes, this
file only what a program needs. NOTHING HERE HAS BEEN RUN. A plan has the switches of run_everything.bat, --keys, ALTA_SAVE=0 (or a scratch
file in logs/) and ALTA_TEST_VIEW=1, and its own settings after them.

"by hand" in what a plan must show: that part needs a real mouse or the owner's eye or ear, the plan only gets everything ready for it.
The rows of B and F that name nothing but switches are made here as short runs, one switch each: does the game stay open with it, and are there
faults in the logs. That a thing looks right they do not show: their notes say what to do for that.
tests/test_run_plans.py checks that every setting, command, button, item and thing named here exists."""
from __future__ import annotations

import shlex
from dataclasses import dataclass, field
from pathlib import Path

LOGS = Path(__file__).resolve().parents[1] / "logs"
LAND = "/tp -304800 15200; wait 6; /turn 0 179"          # flat, dry and free: where the list's building runs stand
SEA = "/tp -282800 -89212; wait 6; /turn 0 180; wait 4"
WALK = "/game Input.+key W; wait {}; /game Input.-key W"


@dataclass
class Plan:
    nr: str
    what: str
    sets: str                                            # as in the list: ALTA_X=1 ALTA_Y="two words"
    does: str                                            # the steps, with ; between them
    shows: str
    new: bool = False                                    # with the switches of run_everything_new.bat
    longest: int = 300
    scratch: str = ""                                    # a save of its own in logs/, instead of none
    steps: list = field(init=False)

    def __post_init__(self) -> None:
        self.steps = [s.strip() for s in self.does.split(";") if s.strip()]

    def settings(self) -> list[str]:
        save = f"ALTA_SAVE={LOGS / f'plan-{self.scratch}.json'}" if self.scratch else "ALTA_SAVE=0"
        return [save, "ALTA_TEST_VIEW=1", *shlex.split(self.sets)]

    def text(self) -> str:
        return "\n".join([f"{self.nr}: {self.what}", "start file: " + ("run_server.bat" if self.new else "old tests/run_everything.bat"),
                          "settings: " + " ".join(self.settings()), *("  " + s for s in self.steps), f"must show: {self.shows}"])


ROWS = (
    # A. the bug fixes
    Plan("A1", "The join", "", "wait 55; picture stand; /debug", "no crash; the hands hold the weapon normally"),
    Plan("A2", "The chest window, alone", "", "/spawn stash; wait 2; /see chest_hideout_stash; wait 3; /see chest_hideout_stash; wait 4; press Interact 0.2; wait 3; "
         "picture stash; expect [LOOT WINDOW] Hideout Stash (entity ; /window; press Interact 0.2; wait 2; /spawn stronghold_chest; wait 2; /see poi_main_chest; wait 3; /see poi_main_chest; "
         "wait 4; press Interact 0.2; wait 3; picture stronghold; expect [LOOT WINDOW] Stronghold Chest (entity ; /debug; never cannot be shown; never has no tile; never [LOOT PANEL] no window; never [LOOT PANEL] off",
         "the game's own chest window, no \"buy\" look, no crash, and a line \"[LOOT WINDOW] ... shows N things\" for BOTH chests (without it everything went straight into the backpack). By hand: take, put back, Loot All, the close button, a full backpack. After a crash again "
         "with --set ALTA_LOOT_PANEL=0, then also --set ALTA_LOOT_WINDOW=0"),
    Plan("A3", "Crafting", "", "/give timber_base 15; /give stone 10; wait 3; /recipes; /craft axe 2; film bar 7; wait 3; /craft axe; wait 1; /craft stop; "
         "wait 2; picture stopped", "the bar runs, the stop ends it. By hand: the cross of the bar"),
    Plan("A4", "The bow's draw", "", "/testkit bow; wait 3; /equip wooden_bow; wait 4; hold SecondaryFire 4; film draw 6; /debug",
         "picture of the draw. By hand: a weapon off by right click and by dragging, then the hands are empty"),
    Plan("A5", "Falling and dying", "", "/tp -304800 15200; wait 6; /game Input.+key W; wait 4; /damage 100; /game Input.-key W; film falling 9; picture lying; /respawn; wait 4; picture up; /damage 100; wait 6; picture dead; /respawn; wait 4; picture again", "he falls while he walks, ONE fall and one rise to hands and knees, no second fall or legs that start again (bug 10); up again and injured; the second fall kills at once: the death screen"),
    Plan("A6", "Trees", "", "/equip axe_t1; wait 4; /go cottonwood; wait 5; picture before; repeat 25 press PrimaryFire 0.13; picture after; expect [GATHER] ; expect at the tree of",
         "the felled tree is gone, the others stay solid (walk through the wood by hand)"),
    Plan("A8", "Shots that hit", "", "/spawn boar@700,0; /freezeai on; wait 2; /equip rifle_bolt_action; wait 4; /see boar; wait 3; /see boar; wait 2; /fire; wait 2; picture boar; never nobody hit; /despawn last; /freezeai off; /spawn bandit_pistol_t2@1500,0; "
         "wait 15; picture bandit; /nearby", "the boar is hit; cover stops shots only by hand: a bandit behind a trunk, a rock and a house"),
    Plan("A9", "Pace", "", "/coords; " + WALK.format(4) + "; /coords", "425 units a second between the two places; a new character on the beach needs a start of its own"),
    # B1
    Plan("B1", "The rules of all three swarms together", "", "wait 60; /debug; picture one; wait 120; /debug; wait 110; /entities; picture two; /event; never Traceback",
         "the join finishes, the game stays open for five minutes, no errors", new=True, longest=600),
    # C. rules only
    Plan("C1", "The words are off", "", WALK.format(5) + "; wait 55; never is full again", "the log is as before"),
    Plan("C2", "Exactly half health", "ALTA_GAME_NUMBERS=wounded_edge ALTA_HEALTH_HIT=50@14", "wait 40; picture edge; /debug; expect (wounded)",
         "50 of 100 (wounded) and no healing; red edge, the bar stays at half"),
    Plan("C3", "Starving takes health", "ALTA_GAME_NUMBERS=starving,hunger_rate ALTA_SURVIVAL_START=0 ALTA_SURVIVAL_STARVE_FLOOR=60",
         "wait 60; /hunger; /debug; picture bar; expect starving", "-2 every 2 s, stops at 60; the bar goes down"),
    Plan("C4", "A hit ends the bandage", "ALTA_GAME_NUMBERS=heal_broken ALTA_HEALTH_HIT=60@14",
         "/give bandage_t2 1; wait 3; /slots put bandage; wait 12; press HealItem 0.2; until 20 bandage; wait 5; /debug; /damage 5; /debug; wait 8; /debug",
         "health rises, drops 5, then no more from the bandage"),
    Plan("C5", "Horse of 200 health", "ALTA_GAME_NUMBERS=horse_health", "/money 5000; /spawn vendor; wait 2; /go vendor 1.5; wait 3; /horse buy mule; wait 2; /horse; expect 200/200", "health 200/200"),
    Plan("C6", "Place radius", "ALTA_OUTPOSTS=1 ALTA_DISCOVER=1 ALTA_HUD_TRACK=area ALTA_GAME_NUMBERS=place_radius",
         "/go barn 45; wait 6; picture far; /go barn 15; wait 6; picture near", "DISCOVERED at 45 m (with the old number it needs 40 m); at 15 m its name at the top right"),
    Plan("C7", "Animals keep off", "ALTA_OUTPOSTS=1 ALTA_TOWNSFOLK=1 ALTA_GAME_NUMBERS=settlement_radius", "/go barn 5; wait 180; /nearby 30; picture round",
         "no wild animal within 80 m of the middle", longest=420),
    Plan("C8", "The place fills again", "ALTA_OUTPOSTS=1 ALTA_TOWNSFOLK=1 ALTA_BANDITS_FIGHT=1 ALTA_GAME_NUMBERS=place_refill",
         "/go barn 25; wait 10; /nearby 20; /kill all; wait 3; /go barn 300; wait 130; /go barn 25; wait 8; /nearby 20; expect is full again",
         "[TOWN] ... is full again, and they stand there. If the first /kill all hits nobody, take a place with men (/outpost)", longest=480),
    Plan("C9", "Target practice camp", 'ALTA_ZONES=1 ALTA_GAME_NUMBERS=target_practice_chest,camp_box_distance ALTA_CAMP_HERE="target practice"',
         "/freezeai on; until 20 [CAMP] target practice; wait 5; /nearby 20; picture camp; expect boxes", "[CAMP] target practice has N boxes; three runs: some camps have no plain chest"),
    Plan("C11", "Shop goods new after midnight", "ALTA_GAME_NUMBERS=shop_midnight", "/money 50000; /spawn outpost_vendor; wait 2; /go outpost_vendor 1.5; wait 3; /shop; /buy 1; /time 23:50; /time 7; wait 2; /shop",
         "after /time 7 the list is new. Sold out needs a row of \"Limited Time Only!\" bought by its number"),
    Plan("C12", "Bunker charge", "ALTA_BUNKER=1 ALTA_GAME_NUMBERS=bunker_taking", "/bunker here; wait 5; /bunker; picture bunker; /nearby 20",
         "by hand: a charge set and one bandit at it takes about a minute to lose, not 10 s"),
    Plan("C13", "Outpost defence", "ALTA_OUTPOSTS=1 ALTA_OUTPOST_DEFENCE=1 ALTA_GAME_NUMBERS=defence_taking", "/go general store 5; wait 5; /event defence; wait 90; /event; picture stand; wait 60; /event",
         "the warning comes sooner, lost after about 25 s with three men in the circle"),
    Plan("C15", "A tier 1 player and a ranch", "ALTA_CLAIM_RULES=1", LAND + "; /build ranch; wait 2; expect must be Tier 2", "the company must be Tier 2, nothing stands"),
    Plan("C16", "Glider, rules only", "ALTA_GLIDER=1", "/give glider_t2; /gear on glider_t2; /tp -282000 -89200 9000; wait 2; press Jump 0.2; until 15 [GLIDER] closed; /debug; expect [GLIDER] open",
         "open, then closed after ... landed; no health lost. \"wait 2\" may need another number"),
    Plan("C17A", "Switch off again, first run", "ALTA_WEAPON_MORE=1", "/equip axe_t2; wait 10; /save", "the Rugged Axe in the hand; then C17B", scratch="C17"),
    Plan("C17B", "Switch off again, second run", "", "wait 5; /window inventory; wait 2; picture bag", "the Rugged Axe lies in the backpack, nothing is in the hand", scratch="C17"),
    Plan("C18", "Bow strength", "ALTA_BOW_ARMS=1 ALTA_BOW_PULL=1", "/testkit bow; wait 3; /equip wooden_bow; wait 4; press PrimaryFire 0.13; wait 2; press SecondaryFire 2; wait 1; /debug",
         "by hand: click after 0.1, 0.5 and 1.5 s of aim: \"not drawn far enough\", then two shots, the second arrow flies shorter"),
    Plan("C19", "Clothing squares", "", "wait 8; /window character; wait 2; picture alone; /window character; /game Input.+key Tab; /game Input.-key Tab; wait 2; picture list; "
         "/game Input.+key Tab; /game Input.-key Tab; wait 1; /window character; wait 2; picture again; /window character; /unequip shirt; /window inventory; wait 2; picture tile",
         "whether the squares and the tile fill only with the craft list open, and stay filled after it"),
    Plan("C20", "Wear", "ALTA_DURABILITY=1 ALTA_ITEM_QUALITY=1 ALTA_GEAR_PAGE=1 ALTA_BOX_WEAR=1",
         "/equip axe_t1; wait 4; /go tree; wait 5; repeat 25 press PrimaryFire 0.13; /equip pistol_single_action; wait 4; /fire 5; wait 6; /repair", "/repair names the axe and the gun"),
    # D. known forms in a new place
    Plan("D1", "Bow arms", "ALTA_BOW_ARMS=1", "/testkit bow; wait 3; /equip wooden_bow; wait 4; film draw 1; press SecondaryFire 4; picture after", "by hand with the real aim button: string back, bow stays up, hand fetches an arrow"),
    Plan("D2", "A gun takes its time to the eye", "ALTA_GAME_NUMBERS=aim_time", "/testkit guns; wait 3; /equip rifle_bolt_action; wait 4; /ammo 10; press SecondaryFire 2; /debug", "by hand: aim and click after 0.1 s: \"on its way to the eye\", after 1 s a shot"),
    Plan("D3", "First reload of the double barrel", "ALTA_GAME_NUMBERS=first_reload", "/testkit guns; wait 3; /equip shotgun_double_barrel; wait 4; press PrimaryFire 0.13; wait 2; press Reload 0.2; wait 6; press PrimaryFire 0.13; "
         "wait 1; film reload 3; press Reload 0.2; wait 5; expect [WEAPON] reloading", "1.0 s and 2.0 s; the arms do not jump"),
    Plan("D4", "Sniper aims first", "ALTA_GAME_NUMBERS=sniper_aim", "/spawn bandit_sniper_t4@2500,0; wait 25; expect takes aim; expect shoots from", "3 s from the first to the second, then 4 to 5 s apart"),
    Plan("D5", "Revolver at 4 m", "ALTA_GAME_NUMBERS=close_pause", "/spawn bandit_pistol_t3@400,0; wait 8; expect shoots from", "less than 1 s apart unless he strikes"),
    Plan("D6", "Tier 5 damage", "", "/spawn bandit_carbine_t5@1500,0; wait 8; expect 160", "160 damage within 25 m, not 100"),
    Plan("D7", "Bear gallops, then charges", "ALTA_GAME_NUMBERS=animal_gallop,animal_charge", "/spawn bear_tier2@3000,0; wait 12; film bear 6; expect charges", "legs fit the ground, no jump at 12 m"),
    Plan("D8", "Fox at its own speed", "ALTA_GAME_NUMBERS=animal_gallop", "/spawn fox_base@1500,0; film fox 6", "the fox runs slower, its feet do not slide"),
    Plan("D10", "Better tools, own meshes", "ALTA_WEAPON_MORE=1", "; ".join(f"/equip {t}; wait 3; picture {t}; press PrimaryFire 0.13; wait 2" for t in
         ("axe_t2", "axe_t4", "pickaxe_t2", "pickaxe_t3", "pickaxe_t4")) + "; /debug", "five pictures with a tool in the hand, 0 errors"),
    Plan("D11", "The Iron Bison", "ALTA_WEAPON_MORE=1", "/give ammo_pistol_tier2 12; /equip pistol_great_bison_unique; wait 3; press Reload 0.2; wait 10; picture bison; press PrimaryFire 0.13; film bang 2; /debug; expect [WEAPON] shot",
         "the revolver in the hand, one shot in the log"),
    Plan("D12", "Recurve Bow", "ALTA_WEAPON_MORE=1", "/give arrows_tier1 10; /equip recurve_bow; wait 4; picture rest; press PrimaryFire 0.13; wait 1; never [WEAPON] shot; press SecondaryFire 3; picture after; /debug",
         "the bow in the hand, no shot from the click without aim"),
    Plan("D13", "The four with a stand-in mesh", "ALTA_WEAPON_MORE=1 ALTA_WEAPON_STAND_IN=1", "; ".join(f"/equip {t}; wait 3; picture {t}" for t in
         ("axe_t3", "axe_legendary_one_shot", "pickaxe_legendary_thrown", "spear_white_stag_unique")) + "; /debug", "four pictures with something in the hand, 0 errors"),
    Plan("D14", "Ancient trees", "ALTA_WEAPON_MORE=1 ALTA_ANCIENT_TREES=1", "/equip axe_t2; /event ancient; wait 10; picture night; /event; /debug", "the event's marker and message, big trees if near"),
    Plan("D15", "Loaded with", "ALTA_AMMO_SHOWN=1", "/give ammo_pistol_tier2 20; /equip pistol_single_action; wait 4; press Reload 0.2; wait 6; /window inventory; wait 2; picture bag",
         "by hand: point at the gun: \"Loaded with\" and the round's name; then drop the rounds: no crash"),
    Plan("D16", "Thrown things", "ALTA_THROW=mesh ALTA_GAME_NUMBERS=throw_walls,throw_leave", "/testkit throw; wait 3; /throw use tomahawk_t1; /go tree 6; wait 5; film axe 2; press DamageItem 0.2; wait 2; picture trunk; /throw use dynamite; wait 1; "
         "press DamageItem 0.2; film stick 3", "tomahawk in the air and in the trunk; the stick bounces off"),
    Plan("D17", "Bang and burst", "ALTA_THROW=fx", "/testkit throw; wait 3; /throw use dynamite; wait 1; press DamageItem 0.2; wait 8; /throw use molotov_t3; wait 1; press DamageItem 0.2; film burst 3; expect Play_Wpn_Dynamite_Explosion",
         "the bang in the log; picture of the burst"),
    Plan("D19", "Throwing arm", "ALTA_THROW=arm", "/give tomahawk_t1 4; wait 3; /throw use tomahawk_t1; " + "; ".join("press DamageItem 0.2; picture arm%d; wait 4" % n for n in range(1, 4)), "the left arm throws"),
    Plan("D21", "Clock and lantern", "ALTA_QUICK_HUD=icons,counts,more,cooldown", "/testkit light; /testkit throw; wait 3; /slots put lantern; wait 1; picture t1; /slots light; wait 2; picture t2; /slots light; wait 2; picture t3; "
         "/slots put tomahawk; wait 1; press DamageItem 0.2; picture e05; wait 1; picture e15; wait 3; picture e4", "the lantern in T each time; a clock over E that is gone at 4 s"),
    Plan("D23", "Candle", "ALTA_MINE_CANDLE=1 ALTA_MINE=1", LAND + "; /give log 10; /give stone 120; /give component_building_rare_t2_t3 1; /give timber_base 251; /give candle 1; wait 5; /build mine entrance; wait 5; picture entrance",
         "by hand: F, \"Put up a Candle\": right way up, on the ground"),
    Plan("D24", "Selected tile", "ALTA_ITEM_SELECT=1", "/game Input.+key Tab; /game Input.-key Tab; wait 60; picture bag; /game Input.+key Tab; /game Input.-key Tab; rejoin 5; wait 10; /debug", "the form is still accepted; the mark needs a real mouse"),
    Plan("D25", "Window title", "ALTA_CHALLENGE_WINDOW=title", "/window challenges_personal; wait 2; picture title", "the head says \"Personal Progress\""),
    Plan("D27", "Pinned challenge", "ALTA_HUD_TRACK=area,pinrows", "/challenges pin 3; wait 2; picture pin; rejoin 5; wait 5; picture again", "a box with title and rows, once; there again after the join"),
    Plan("D28", "Stats", "ALTA_MENUS=character,stats,statlist", "/give hat_t2; wait 3; /use hat_t2; wait 2; /window character; wait 2; picture stats", "lines \"Max Health\" and \"Damage Reduction\""),
    Plan("D29", "A collectible", "ALTA_COLLECT=1", "/tp -477703 -574458; wait 10; picture yard; expect [COLLECT]", "[COLLECT] ... is entity; then /tp to its place and Interact: \"Collectible found\""),
    Plan("D30", "Still: nothing vanishes", "ALTA_WORLD_SKIP=still", "/spawn barrel; wait 2; picture one; wait 60; picture two; /despawn last; wait 2; picture gone; /door go; wait 5; /door use; wait 3; /door use; /debug",
         "the first two pictures the same; the barrel does not come back; the door turns both ways"),
    Plan("D31", "Still: rejoin and far away", "ALTA_WORLD_SKIP=still", "/nearby; picture start; /tp 600; wait 10; /tp back; wait 5; picture back; rejoin 5; picture again; /nearby", "nothing twice, nothing missing"),
    Plan("D32", "A campfire is solid", "ALTA_PLACE_SOLID=1", LAND + "; /give processing_station_campfire 1; wait 3; /place campfire; wait 2; " + WALK.format(3) + "; picture stop; /nearby", "the body stops at the fire and is not pulled back"),
    Plan("D33", "Ladder in the save", "ALTA_LADDER_BUILD=solid", LAND + "; /give ladder 1; wait 2; /place ladder; wait 2; picture up; rejoin 5; wait 10; picture again; /coords; " + WALK.format(3) + "; /coords; picture climb",
         "same ladder, same lean; height grows after the rejoin", scratch="D33"),
    Plan("D34", "Saloon leaves", "ALTA_DOOR_SALOON=1", "/door saloon go; wait 5; film swing 3; " + WALK.format(2) + "; film back 3", "the leaves turn away, the body walks through, they fall back"),
    Plan("D37", "A salvage station at a machine shop", "ALTA_SALVAGE_PLACES=1", "/tp 231385 121298; wait 10; /salvage; expect [SALVAGE] the station", "the toothed drum stands on the floor; F opens its page (/tp to the x y it names)"),
    Plan("D38", "Three new meshes", "ALTA_BUILD_MESHES=1", LAND + "; /give log 15; /give timber_base 120; /give stone 67; wait 5; /build cabin; wait 5; picture cabin; expect 0 have no picture number", "no hole in the row of pieces"),
    Plan("D39", "A whole cabin", "ALTA_BUILD_MESHES=1 ALTA_BUILD_FLIP=1 ALTA_BUILD_PIECES=80 ALTA_WILDLIFE=0 ALTA_TOWNSFOLK=0",
         LAND + "; /give log 15; /give timber_base 120; /give stone 67; wait 5; /build cabin; wait 5; picture front; never too big", "how many of 73 are drawn, and whether it looks like a house"),
    Plan("D41", "The bobber", "ALTA_FISHING=1 ALTA_FISHING_BOBBER=1 ALTA_FISHING_SEED=8", "/testkit fish; " + SEA + "; /use fishing_pole_t1; wait 3; press PrimaryFire 0.13; wait 3; picture bobber; /fish auto; wait 45; picture end; never no bobber is shown",
         "the bobber lies on the sea and is gone after the catch"),
    Plan("D42", "The fishing arms", "ALTA_FISHING=1 ALTA_FISHING_ARMS=1 ALTA_FISHING_SEED=8", "/testkit fish; " + SEA + "; /use fishing_pole_t1; wait 3; press PrimaryFire 0.13; film cast 3; /fish auto; wait 10; film reel 5", "the arms cast and hold the line"),
    Plan("D43", "Camp tents close up", 'ALTA_ZONES=1 ALTA_CAMP_SCENERY=tents ALTA_CAMP_HERE="camp site"', "/freezeai on; until 20 [CAMP]; wait 5; /nearby; /go bandit 5; wait 5; picture tents", "tents and fire stand on the ground"),
    Plan("D44", "Calm animal calls", "ALTA_ANIMAL_VOICE=idle,alert,attack,kin", "/spawn horse; wait 30; /voices now; expect [VOICE]", "a nicker or snort in the log; the owner must listen"),
    Plan("D45", "Saddle on a horse", "ALTA_HORSE_GEAR=tack", "/money 5000; /spawn vendor; wait 2; /go vendor 1.5; wait 3; /horse buy horse; wait 3; /horse call; /testkit horse; wait 3; picture before; /horse wear horse_equipment_saddle_tier1; /horse gear; wait 2; picture after; "
         "/horse strip saddle; /horse gear; expect in the saddle slot; /debug", "wears ... in the saddle slot, then it is back in the backpack; 0 errors"),
    # E. new forms
    Plan("E1", "Prices as pictures", "ALTA_WINDOW_ICONS=1", LAND + "; /give processing_station_kiln 1; wait 3; /place kiln; wait 2; press Interact 0.2; wait 2; picture none; press Interact 0.2; /give iron_bar 20; wait 3; press Interact 0.2; wait 2; picture some",
         "an item's picture and a count in the upgrade rows, red first, then not"),
    Plan("E2", "Night light", "ALTA_DAYNIGHT=light", "/time night; wait 5; picture light", "the ground near you is lighter than in the same run with --set ALTA_DAYNIGHT=1"),
    Plan("E4", "Flintlock pistol, four reload stages", "ALTA_WEAPON_MORE=1", "/give ammo_powder_weapons_tier2 5; /equip powder_pistol; wait 3; press Reload 0.2; film stages 10; press PrimaryFire 0.13; wait 2; /debug",
         "four different things in the film, 1 of 1 rounds, a shot"),
    Plan("E5", "Muzzle loader", "ALTA_WEAPON_MORE=1", "/give ammo_powder_weapons_tier2 5; /equip powder_rifle; wait 3; press Reload 0.2; film stages 11; press PrimaryFire 0.13; wait 2; /debug", "as E4, and only after E4 was good"),
    Plan("E6", "Upside-down pieces", "ALTA_BUILD_FLIP=1", LAND + "; /give stone 50; /give iron_bar 20; /give component_building_common 20; /give component_building_rare_t2_t3 1; /give timber_base 49; /give log 15; wait 5; /build lumber mill; wait 5; picture mill",
         "four small beams hang from their upper end"),
    Plan("E7", "Mirrored pieces", "ALTA_BUILD_FLIP=1", LAND + "; /give log 10; /give stone 120; /give component_building_rare_t2_t3 1; /give timber_base 251; wait 5; /build mine entrance; wait 5; picture mine",
         "four of the 24 pieces are mirrored, none black or inside out; compare with --set ALTA_BUILD_FLIP=0"),
    Plan("E8", "A tent as an item", "ALTA_BUILDING_ITEMS=1", LAND + "; /give building_tent 1; wait 5; /place tent; wait 2; picture tent; /give building_tent 1; wait 5; rejoin 5; wait 10; picture again", "open after /give and after the join with it in the backpack", scratch="E8"),
    Plan("E9", "Sangre Elite", "ALTA_BUNKER=1 ALTA_BUNKER_MEN=5 ALTA_BUNKER_HOLD=20", "/bunker here; wait 5; /nearby 20; wait 20; picture men; /kill all", "by hand: F at an ammo box; men of tier 5, a near hit is 128 or 160"),
    Plan("E11", "Tracked, the game's own way", "ALTA_HUD_TRACK=area,tracked", "/challenges pin 3; wait 3; picture tracked", "title and rows with the challenge's own icon"),
    Plan("E13", "Tomahawk in the hand", "ALTA_THROW=hand", "/give tomahawk_t1 4; wait 3; /throw use tomahawk_t1; press DamageItem 0.2; picture h1; wait 4; press DamageItem 0.2; picture h2", "tomahawk in the left hand, gun still in the right"),
    Plan("E14", "Animal's own voice, ended at death", "ALTA_ANIMAL_VOICE_OWN=gone", "/freezeai on; /spawn coyote; wait 10; /fell coyote; wait 20; /spawn coyote; wait 10; /debug", "no crash as the script leaves; dead animal silent (best with the owner's ear)"),
    Plan("E18", "Flight asleep", "ALTA_GLIDER=1 ALTA_GLIDER_FLIGHT=1", "wait 5; picture here", "the join holds, no script error in the game's log"),
    Plan("E19", "A wave", "ALTA_EMOTES=play", "wait 2; /emote wave; film arms 3; wait 3; expect [EMOTE] ends", "the arms wave; the weapon is back after it"),
    Plan("E20", "A dance from outside", "ALTA_EMOTES=play", "/emote dance; wait 1; film dance 4; /emote stop; wait 1; picture after", "the body dances, seen from outside; then first person and the weapon again"),
    Plan("E21", "The wheel", "ALTA_EMOTES=wheel", "/game Input.+key B; wait 1; picture wheel; /game Input.-key B; /debug", "eight places in a ring; only after E19"),
    Plan("E22", "One big camp piece", 'ALTA_ZONES=1 ALTA_CAMP_SCENERY=one ALTA_CAMP_HERE="camp site"', "/freezeai on; until 20 [CAMP]; wait 5; /go bandit 5; wait 5; picture tent", "one tent with cots; no crash"),
    Plan("E23", "Whole camp", 'ALTA_ZONES=1 ALTA_CAMP_SCENERY=1 ALTA_CAMP_HERE="camp site"', "/freezeai on; until 20 [CAMP]; wait 5; /go bandit 5; wait 5; picture camp", "wagon, tents and fire; only after E22"),
    Plan("E24", "Flight open", "ALTA_GLIDER=1 ALTA_GLIDER_FLIGHT=1", "/give glider_t2; /gear on glider_t2; /tp -282000 -89200 9000; wait 2; press Jump 0.2; until 25 [GLIDER] closed; /debug", "closed after about 8 s or more, not 1 to 3"),
    Plan("E25", "Flight with the calls' bits", "ALTA_GLIDER=1 ALTA_GLIDER_FLIGHT=1 ALTA_GLIDER_BITS=call", "/give glider_t2; /gear on glider_t2; /tp -282000 -89200 9000; wait 2; press Jump 0.2; until 25 [GLIDER] closed; /debug",
         "the same; only if E24 lived and fell like a stone"),
    # W: the game's own windows (swarm 14). B4 to B6 only join with the switch: these OPEN the windows. No picture is needed to see whether the game takes them
    Plan("W1", "A storage box's own window", "ALTA_BOX_PANEL=1", LAND + "; /give storage_box_common_t1 1; wait 3; /place storage_box_common_t1; wait 2; press Interact 0.2; wait 6; expect [PANEL] sent to the game: loot; picture empty; press Escape 0.2; wait 3; press Interact 0.2; wait 5; /debug",
         "the box's panel beside the backpack, twice; no crash"),
    Plan("W2", "The saddlebags' window", "ALTA_BAGS_PANEL=1 ALTA_HORSES=1", "/money 5000; /spawn vendor; wait 2; /go vendor 1.5; wait 3; /horse buy mule; wait 3; /horse call; wait 5; /horse stay; wait 1; /see mule; wait 3; /see mule; wait 3; press AlternateInteract 0.2; wait 6; expect [PANEL] sent to the game: loot; /nearby; picture bags; press Escape 0.2; wait 3; /debug",
         "the bags' slots beside the backpack"),
    Plan("W3", "A station's own window", "ALTA_STATION_WINDOW=1", LAND + "; /give processing_station_campfire 1; wait 3; /place campfire; wait 2; press Interact 0.2; wait 6; expect is open with; picture campfire; press Escape 0.2; wait 3; press Crafting 0.2; wait 4; picture hand; press Crafting 0.2; wait 2; /debug",
         "the campfire's dishes, then the hand's own list"),
    Plan("W4", "A workbench's own window", "ALTA_STATION_WINDOW=1", LAND + "; /give workbench 1; /give timber_base 40; /give stone 20; wait 3; /place workbench; wait 2; press Interact 0.2; wait 6; expect is open with; picture bench; press Escape 0.2; wait 2; /debug", "rows by tier, Craft lit"),
    Plan("W5", "Selling beside the shop", "ALTA_SHOP_WINDOW=sell", "wait 15; /give stone 5; /spawn vendor_outpost; wait 2; /go vendor 1.5; wait 3; press Interact 0.2; wait 6; expect [PANEL] sent to the game: shop; picture shop; press Escape 0.2; wait 3; press Interact 0.2; wait 4; /debug", "the shop and the inventory beside each other, twice"),
    Plan("W6", "Company Progress", "ALTA_COMPANY_WINDOW=1", "wait 20; press Challenges_Party 0.2; wait 8; expect [PANEL] sent to the game: challenges_party; picture company; press Challenges_Party 0.2; wait 3; press Challenges_Personal 0.2; wait 4; picture personal; press Challenges_Personal 0.2; wait 2; press Challenges_Party 0.2; wait 5; /debug",
         "tabs TIER 1 to 4; L still shows its own window"),
    Plan("W7", "Ranch window", "ALTA_RANCH_PANEL=1", LAND + "; expect [RANCH PANEL] on; press Build 0.2; wait 6; expect [PANEL] sent to the game: ranch; picture noland; press Build 0.2; wait 3; /build ranch; /build claim; wait 3; press Build 0.2; wait 6; picture ranch; press Build 0.2; wait 3; /debug; never the build menu instead", "Ranch Management with its buttons, without and with a ranch"),
    Plan("W8", "The JOBS window, empty frame", "ALTA_JOB_BOARDS=1 ALTA_JOB_WINDOW=window", "/tp -313260 -130978 2383; wait 10; expect stands at; /turn 0 171; wait 3; press Interact 0.2; wait 6; expect the window is open with; picture jobs; press Escape 0.2; wait 3; /debug", "an empty frame JOBS that closes"),
    Plan("W9", "The JOBS window with its cards", "ALTA_JOB_BOARDS=1 ALTA_JOB_WINDOW=card", "/tp -313260 -130978 2383; wait 10; expect stands at; /turn 0 171; wait 3; press Interact 0.2; wait 8; expect the window is open with; picture jobs; press Escape 0.2; wait 3; /debug", "Tier 1 with 3 rows and a card; only after W8"),
    Plan("W10", "The salvage window, frame", "ALTA_SALVAGE_WINDOW=frame", LAND + "; /give salvage_station 1; wait 3; /place salvage; wait 2; press Interact 0.2; wait 6; expect [PANEL] sent to the game: salvager; picture frame; press Escape 0.2; wait 3; /debug; never the page instead", "a frame with title and Start, the backpack beside it"),
    Plan("W11", "The salvage window, whole", "ALTA_SALVAGE_WINDOW=1", LAND + "; /give salvage_station 1; /give axe_t2 1; wait 3; /place salvage; wait 2; press Interact 0.2; wait 6; expect [PANEL] sent to the game: salvager; picture tiles; press Escape 0.2; wait 3; /debug; never the page instead", "6 and 18 tiles; only after W10"),
    Plan("W12", "My Stable", "ALTA_STABLE_PANEL=frame ALTA_HORSES=1 ALTA_HORSE_RULES=several", LAND + "; /give timber_base 80; /give stone 20; /give leather 75; /give component_building_common 10; /give component_building_rare_t2_t3 1; /give log 12; wait 3; /build stables; wait 5; /see stables; wait 3; /see stables; wait 3; press Interact 0.2; wait 6; expect [PANEL] sent to the game: my_stable; /nearby; picture frame; press Escape 0.2; wait 3; /debug", "the frame My Stable"),
    Plan("W13", "The bar while F is held", "ALTA_HOLD_BAR=1 ALTA_HOLD_COUNTS=1", "/give skinning_knife_t1 1; /freezeai on; /spawn deer; wait 4; /fell doe; wait 5; /see doe; wait 3; /see doe; wait 3; press Interact 3; wait 2; expect [HOLD] the bar; picture bar; /debug", "a bar that fills while F is held"),
    Plan("W14", "The fishing bars", "ALTA_FISHING=1 ALTA_FISHING_BARS=1 ALTA_FISHING_SEED=8", "/testkit fish; " + SEA + "; /use fishing_pole_t1; wait 3; press PrimaryFire 0.13; wait 3; /fish auto; wait 45; picture bars; expect [FISH] the bars; /debug; never no bar", "tension and stamina bars during the fight"),
    Plan("W15", "The plaque", "ALTA_WORLD_PLAQUE=count,bare,caches ALTA_WORLD_PLAQUE_TEST=8", "wait 20; expect [PLAQUE] entity; picture plaque; wait 30; picture running; wait 50; /debug; never no plaques", "a plaque with name and timer, then with a bar"),
    Plan("W16", "Black while sleeping", "ALTA_SLEEP_HOLD=1 ALTA_SLEEP_DARK=1 ALTA_REST_SIGN=bedroll", LAND + "; /give furniture_bedroll 1; wait 3; /place furniture_bedroll; wait 2; press Interact 3; wait 5; expect well rested; picture after; /debug", "the picture comes back; the sign of a rest on the HUD"),
    Plan("W17", "The comfort number", "ALTA_COMFORT_NUMBER=1", "press Character 0.2; wait 5; expect [PANEL] sent to the game: character; picture comfort; press Character 0.2; wait 3; press Character 0.2; wait 3; /debug", "a row for comfort in the character window"),
    Plan("W18", "The ghost in colour", "ALTA_GHOST=own", LAND + "; press Build 0.2; wait 4; /click found a ranch; wait 2; /click show it; wait 5; picture ghost; /debug; never without its colour", "a green or red post in front of you"),
    Plan("W19", "The travel map, first step", "ALTA_COACH_MAP=call", "/money 100; /tp -273493 -245735 2313; wait 12; /tp -312028 -130758 2385; wait 10; /coach list; /see coach; wait 3; /see coach; wait 3; press Interact 0.2; wait 6; expect [COACH MAP] open; picture coach; press Escape 0.2; wait 3; /debug; never a click that says nothing", "the map with marks of the outposts you know"),
    Plan("W20", "The travel map, whole", "ALTA_COACH_MAP=fare", "/money 100; /tp -273493 -245735 2313; wait 12; /tp -312028 -130758 2385; wait 10; /coach list; /see coach; wait 3; /see coach; wait 3; press Interact 0.2; wait 6; expect [COACH MAP] open; picture coach; press Escape 0.2; wait 3; /debug; never a click that says nothing", "the same with nodes and fares; only after W19"),
    Plan("W21", "A cave, only its values", "ALTA_CAVE=1", LAND + "; /cave form; wait 20; /cave off; wait 3; /debug", "nothing to see; the game stays open"),
    Plan("W22", "A cave with rooms", "ALTA_CAVE=1", LAND + "; /cave rooms; wait 40; picture cave; /cave off; wait 3; /debug", "last of all, and only after W21: rooms under the ground"),
    # Repeats after the first round: the loot window hides empty slots, so W1 and W2 could only show "EMPTY"; the titles have switches of their own
    Plan("W23", "A storage box with things in it", "ALTA_BOX_PANEL=1", LAND + "; /give storage_box_common_t1 1; /give stone 20; /give log 5; wait 3; /place storage_box_common_t1; wait 2; /camp put stone 20; /camp put log 5; wait 2; press Interact 0.2; wait 6; expect shows 6 of 6 stacks; expect [PANEL] sent to the game: loot; picture filled; press Escape 0.2; wait 3; /debug", "six tiles: 20 stone in one, and five logs, which do not stack"),
    Plan("W24", "Saddlebags with things in them", "ALTA_BAGS_PANEL=1 ALTA_HORSES=1", "/money 5000; /give stone 20; /give log 5; /spawn vendor; wait 2; /go vendor 1.5; wait 3; /horse buy mule; wait 3; /horse call; wait 5; /horse stay; wait 1; /horse put stone 20; /horse put log 5; wait 1; /see mule; wait 3; /see mule; wait 3; press AlternateInteract 0.2; wait 6; expect shows 2 of 2 stacks; expect [PANEL] sent to the game: loot; picture filled; press Escape 0.2; wait 3; /debug", "two tiles with their pictures and numbers"),
    Plan("W25", "The titles of both challenge windows", "ALTA_COMPANY_WINDOW=1 ALTA_COMPANY_WINDOW_TITLE=1 ALTA_CHALLENGE_WINDOW=title", "wait 20; press Challenges_Party 0.2; wait 8; expect [PANEL] sent to the game: challenges_party; picture company; press Challenges_Party 0.2; wait 3; press Challenges_Personal 0.2; wait 4; expect [PANEL] sent to the game: challenges_personal; picture personal; press Challenges_Personal 0.2; wait 2; /debug", "Company Progress with the company's name at J, Personal Progress at L"),
    # Runs of other threads, and what only stands in a session (SESSIONS)
    Plan("T7", "The test area after its repairs", "", "wait 8; /area; wait 8; /area go shops; wait 4; /area look shops; wait 4; picture shops; /area go stables; wait 4; /area look stables; wait 4; picture stables; /area go chests; wait 4; /area look chests; wait 4; picture chests; /area go treasure; wait 4; /area look treasure; wait 4; picture treasure; /area go benches; wait 4; /area look benches; wait 4; picture benches; /area go fires; wait 4; /area look fires; wait 4; picture fires; /area go targets; wait 4; /area look targets; wait 4; picture targets; /area go animals; wait 4; /area look animals; wait 4; picture animals; /entities; /debug; never Traceback; never [AREA] left out", "five chests in one picture, four fires on flat sand, two dummies and the barrel in the open, rabbit, doe and stag standing there", new=True, longest=420),
    Plan("N1", "What a posse's leader has on him", "", "wait 15; /tp 0 0; wait 10; /event posse; wait 3; /go bandit; wait 2; /kill all; wait 14; /nearby 8; /go stone 1; wait 2; press Interact 0.2; wait 3; picture sack1; press Interact 0.2; wait 2; /go stone 1; wait 2; press Interact 0.2; wait 3; picture sack2; press Interact 0.2; wait 2; /go stone 1; wait 2; press Interact 0.2; wait 3; picture sack3; press Interact 0.2; wait 2; /go stone 1; wait 2; press Interact 0.2; wait 3; picture sack4; press Interact 0.2; wait 2; /money; /debug; never Traceback; expect leads; expect What the leader had on him", "8 to 17 dollars at the standard size in danger 3; no red line with internal names in the sacks' windows", new=True, longest=420),
    Plan("R1", "What is there again after a join", "ALTA_ITEM_SELECT=1 ALTA_HUD_TRACK=area,pinrows ALTA_WORLD_SKIP=still ALTA_LADDER_BUILD=solid",
         "/window inventory; wait 20; picture bag; /window inventory; /nearby; picture start; /tp 600; wait 10; /tp back; wait 5; picture back; /challenges pin 3; wait 2; picture pin; " + LAND + "; /give ladder 1; wait 2; /place ladder; wait 2; picture up; "
         "rejoin 5; wait 10; picture again; /nearby; /coords; " + WALK.format(3) + "; /coords; picture climb; /debug", "D24, D27, D31 and D33 with ONE new start of the game: the box of the pinned challenge once, the ladder as before, nothing twice", scratch="R1"),
    Plan("F30", "The join screen at 30 pictures a second", "", "picture later; /debug", "with --fps 30: the line [FADE] says open after 7 to 9 s (--find [FADE]), and ground in the picture"),
    # F: the rows with steps of their own
    Plan("F6", "The bandit crouches behind cover", "ALTA_COVER=1 ALTA_BANDITS_FIGHT=1 ALTA_BANDIT_TACTICS=1,burn,crouch", "/go tree 8; wait 5; /spawn bandit_pistol_t2@1500,0; wait 60; picture crouch; expect goes behind cover", "he crouches there, not in a T-pose or gone, and gets up"),
    Plan("F6G", "The sniper's glint", "ALTA_SNIPER_GLINT=1", "/spawn bandit_sniper_t4@2500,0; film glint 12; expect a glint at the scope", "a bright point at his gun while he aims"),
    Plan("F4R", "Crack in a rock", "ALTA_ROCK_CRACKS=1", "/equip pickaxe_t1; wait 4; /go rock; wait 5; repeat 3 press PrimaryFire 0.13; picture crack; wait 9; picture gone; expect [GATHER]", "a crack that grows, gone after 8 s"),
)

# One switch a run, no steps of its own: does the game live with it. READ in the list's rows B2 to B6, F2 to F9
ALONE = {
    "B2": "ALTA_BOX_WEAR=1; ALTA_MINE_STOCKPILE=1; ALTA_DROP_JOIN=1; ALTA_VIEW=1; ALTA_SHOP_WORDS=1; ALTA_SHOP_BUYBACK=1 ALTA_SHOP_SELLBACK=1; ALTA_STATION_PAGE=1; "
          "ALTA_MOD_PAGE=1; ALTA_RIDE_F=1; ALTA_HOLD_COUNTS=1; ALTA_AMMO_KEY=1; ALTA_SLEEP_HOLD=1; ALTA_COACH_MAP=click; ALTA_TUTORIAL_SETTING=1",
    "B3": "ALTA_CHIPS=rock; ALTA_CHIPS=tree; ALTA_TREE_KIND=1; ALTA_TOOL_TRY=axe_t2; ALTA_FIRE_LIGHT=flame; ALTA_FIRE_LIGHT=light; ALTA_RARE_BODIES=mesh; ALTA_BANDIT_LIGHTS=mesh; ALTA_HUD_BOXES=job; "
          "ALTA_CALM_LINES=1; ALTA_TRACK_RECIPE=hud; ALTA_FLAGS=1; ALTA_EVENT_LOOKS=blast; ALTA_KNOCKDOWN=1; ALTA_BURNING_SIGN=1; ALTA_GEAR_SHOW=bar; ALTA_WANDERERS_LOOKS=1; ALTA_BIG_SLED=1; "
          "ALTA_MUSIC_MORE=zone; ALTA_HURT_MARKS=root",
    "B4": "ALTA_MAP_LAND=hatch; ALTA_JOB_BOARDS=1; ALTA_BIRD_FEATHERS=1; ALTA_SCHOOLS=splash; ALTA_SCHOOLS=spot; ALTA_REST_SIGN=bedroll; ALTA_SLEEP_DARK=1; ALTA_COMPANY_WINDOW=sets; ALTA_WORLD_PLAQUE=count; "
          "ALTA_WORLD_PLAQUE=bare,caches",
    "B5": "ALTA_BOX_PANEL=1; ALTA_BAGS_PANEL=1; ALTA_STATION_WINDOW=1; ALTA_SHOP_WINDOW=sell; ALTA_COMPANY_WINDOW=1; ALTA_RANCH_PANEL=1; ALTA_JOB_WINDOW=window; ALTA_SALVAGE_WINDOW=frame; ALTA_STABLE_PANEL=frame",
    "B6": "ALTA_HOLD_BAR=1; ALTA_FISHING_BARS=1; ALTA_GHOST=own; ALTA_COMFORT_NUMBER=1; ALTA_AMMO_WHEEL=1",
    "F2": "ALTA_AIM_ZOOM=bolt; ALTA_AIM_ZOOM=1; ALTA_AIM_ZOOM=1,scope",
    "F3": "ALTA_CROSSHAIR=hide,cross,circle; ALTA_FIDGET=5; ALTA_BULLET_HOLES=1; ALTA_RECOIL=shake",
    "F4": "ALTA_LOOTING_BODY=1; ALTA_TOOL_WHEEL=1",
    "F5": "ALTA_BLOOD_TRAIL=1; ALTA_FISH_SHOWN=1",
    "F7": "ALTA_SIGN_TEXT=1; ALTA_FURNISH=props; ALTA_FURNISH=icebox; ALTA_FURNISH=heads; ALTA_PIANO=1",
    "F8": "ALTA_RANCH_TIP=1; ALTA_UNLOCK_LIST=1; ALTA_OWN_LAND=1 ALTA_MUSIC_MORE=zone,ranch",
    "F9": "ALTA_STATION_LOOKS=loop; ALTA_STATION_LOOKS=light; ALTA_STATION_LOOKS=fire; ALTA_STATION_LOOKS=smoke; ALTA_CRAFT_BOXES=1; ALTA_OUTPOST_RUIN=debris,smoke; ALTA_OUTPOST_RUIN=debris,smoke,fire; "
          "ALTA_BURNING_BODY=flame; ALTA_HUD_BOXES=mission,left; ALTA_PLACE_SIGNS=1",
}
SHORT_RUN = "wait 10; picture here; /equip rifle_bolt_action; wait 4; /fire; wait 3; /entities; wait 15; picture later; /debug; never Traceback"
PLANS = {p.nr: p for p in ROWS}
for _row, _sets in ALONE.items():
    for _n, _one in enumerate(_sets.split(";"), 1):
        PLANS[f"{_row}.{_n}"] = Plan(f"{_row}.{_n}", f"{_one.strip()} alone", _one.strip(), SHORT_RUN, "the game stays open, no faults. What it looks like: the note of the row")
WHY_NOT = {"A7": "read_land.bat beside the game", "C10": "nothing finds a trunk that lies from the start", "C14": "a letter with a thing in it and a full backpack",
           "D9": "a felled tree's log has to be aimed at", "D18": "the mission has to be played", "D20": "a horse has to be mounted by hand", "D22": "a save with a torch at 3 of 100",
           "D26": "a stronghold's chest", "D36": "a whole ranch", "D40": "behind the mine's entrance", "D46": "a furnace of your own", "D47": "only after D46",
           "E3": "the lawless land has to be walked to", "E10": "the same", "E12": "the same", "E15": "riding at a gallop", "E16": "a mouse over the gun", "E17": "the owner has to listen", "E26": "riding, last of all",
           "F10": "only after F7 has shown a written sign",
           "D35": "the four made-up posts were deleted on 26 December 2026"}


BETWEEN = "/despawn all; /heal; /clearinventory"        # between two plans of one run: what the first one left behind goes away


def find(name: str) -> Plan | None:
    """One plan by its number, or several in one run: "C5+C11+C12", so that the game starts once. The checks of each stay their own steps.
    Only for plans that cannot stop the game; when a joined run fails, its plans are run again one by one."""
    names = name.upper().split("+")
    if len(names) == 1 or not all(n in PLANS for n in names):
        return PLANS.get(names[0]) if len(names) == 1 else None
    plans, sets = [PLANS[n] for n in names], {}
    for plan in plans:
        if plan.scratch or any(s.split(" ")[0] == "rejoin" for s in plan.steps):
            raise ValueError(f"{plan.nr} needs a run of its own")
        for pair in shlex.split(plan.sets):
            key, _, value = pair.partition("=")
            if key == "ALTA_GAME_NUMBERS":               # a list of words: all of them
                value = ",".join(dict.fromkeys(x for x in f"{sets.get(key, '')},{value}".split(",") if x))
            elif sets.get(key, value) != value:
                raise ValueError(f"{plan.nr} wants {pair}, another one {key}={sets[key]}")
            sets[key] = value
    return Plan("+".join(names), "; ".join(p.what for p in plans), " ".join(f"{k}={shlex.quote(v)}" for k, v in sets.items()),
                f"; {BETWEEN}; ".join(p.does for p in plans), " / ".join(f"{p.nr}: {p.shows}" for p in plans),
                new=any(p.new for p in plans), longest=min(900, sum(p.longest for p in plans)))


@dataclass
class Session:
    """Many plans in ONE server and ONE game that stays open (the owner's wish, 26 December 2026), with the switches of run_everything_new.bat."""
    plans: tuple
    sets: str = ""                                       # what counts where two plans want different things
    scratch: str = ""
    fps: int = 0


# These settings are lists of words: a session has the words of all its plans
LISTS = ("ALTA_GAME_NUMBERS", "ALTA_THROW", "ALTA_HORSE_RULES", "ALTA_ANIMAL_VOICE", "ALTA_MENUS", "ALTA_QUICK_HUD", "ALTA_HUD_TRACK")
# In a session nothing can count from the join: the same by a command
IN_SESSION = {
    "C2": "/damage 50; wait 25; picture edge; /debug; expect (wounded)",
    "C3": "/hunger 0; wait 50; /hunger; /debug; picture bar; expect starving",
    "C4": "/damage 60; " + PLANS["C4"].does,
}
FROM_JOIN = ("ALTA_HEALTH_HIT", "ALTA_SURVIVAL_START")
SESSIONS = {
    # W1 to W12 were played one by one. W19 is the first step of W20: only for a run alone, when W20 ends the game
    "S1": Session(("W15", "W5", "W13", "W16", "W17", "W18", "W20", "W23", "W24", "W25", "T7", "A3", "A4", "A5", "A6", "A8", "N1",
                   "C2", "C3", "C4", "C5", "C11", "C12", "C18", "C19", "C20", "D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D10", "D11", "D12", "D13", "D14", "D15",
                   "D16", "D17", "D19", "D21", "D25", "D28", "D29", "D32", "D34", "D37", "D38", "D23", "D44", "D45", "C6", "C13", "C8", "C7", "C16",
                   "W14", "D41", "D42", "W21", "W22"), "ALTA_ITEM_QUALITY=1 ALTA_THROW=mesh,fx,arm"),
    "S2": Session(("C9", "C15", "D30", "R1"), scratch="R1"),
    "S3": Session(("D43", "D39", "C17A"), scratch="C17"),
    "S4": Session(("C17B", "F30"), scratch="C17", fps=30),
}


def session(name: str, base: dict, start: str = "", without=()) -> tuple[list[str], list[str], int]:
    """-> its settings (they come after `base`, the start file's), its steps, the seconds it may take. Before each plan stands the step
    "test C5", which clears away what the last one left. `start`: go on with this plan; `without`: plans that are left out."""
    s, sets = SESSIONS[name], {}
    chosen = dict(p.partition("=")[::2] for p in shlex.split(s.sets))
    names = list(s.plans)
    names = [n for n in (names[names.index(start):] if start else names) if n not in without]
    for plan in (PLANS[n] for n in s.plans):             # all of them, also when only a part is played: the same game
        for key, value in (p.partition("=")[::2] for p in shlex.split(plan.sets)):
            if key in FROM_JOIN or key in chosen:
                continue
            if key in LISTS:
                value = ",".join(dict.fromkeys(x for x in f"{sets.get(key) or base.get(key, '')},{value}".split(",") if x))
            elif sets.get(key, value) != value:
                raise ValueError(f"{plan.nr} wants {key}={value}, another one {sets[key]}")
            sets[key] = value
    sets.update(chosen)
    steps, away = [], False
    for plan in (PLANS[n] for n in names):
        does = [x.strip() for x in IN_SESSION[plan.nr].split(";")] if plan.nr in IN_SESSION else plan.steps
        steps.append(f"test {plan.nr}")
        if away and not does[0].startswith("/tp"):
            steps += ["/tp start", "wait 6"]
        away = any(x.startswith(("/tp", "/go", "/game Input", "/area", "/coach", "/respawn", "/door")) for x in does)
        steps += does
    save = f"ALTA_SAVE={LOGS / f'plan-{s.scratch}.json'}" if s.scratch else "ALTA_SAVE=0"
    longest = 600 + sum(3 * PLANS[n].longest // 2 for n in names)
    return [save, "ALTA_TEST_VIEW=1", *(f"{k}={v}" for k, v in sets.items())], [*steps, "test end"], longest


# Joined runs that go well together (played offline, 26 December 2026)
TOGETHER = ("C5+C11+C12+C15", "D12+C18+D1+D11+D10+D15", "D2+D3+D8", "D21+D25+D28", "D34+D32", "D37+D29")


def listing() -> str:
    rows = [f"{p.nr:6}{p.what}" for p in PLANS.values()]
    rows += [f"{n:6}{len(s.plans)} of them in one game: {' '.join(s.plans)}" for n, s in SESSIONS.items()]
    return "\n".join([*rows, "", "without a plan, the list says how: " + "; ".join(f"{nr} ({why})" for nr, why in WHY_NOT.items())])
