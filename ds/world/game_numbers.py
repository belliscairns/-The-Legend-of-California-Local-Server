"""Numbers and rules put right after a comparison with the game's own scripts and data (25 December 2026).

ALTA_GAME_NUMBERS is a list of words, one for each correction: "sprint,wolf_health". A module asks

    game_numbers.on("sprint")

and keeps its old number when the answer is no. Nothing set: every number is as it was. "all" takes every correction,
"all,-sprint" every one but that. The words, what each changes and where the game says so stand in WORDS; a word that is
not in WORDS raises in a test run, so a typing mistake cannot pass as "off".
"""
from __future__ import annotations

from .. import switches

SWITCH = "ALTA_GAME_NUMBERS"

# word: (what was, what is now, where the game says so)
WORDS: dict[str, tuple[str, str, str]] = {
    "throw_walls": ("dynamite flew through trunks, rocks and shut doors and hurt whoever stood behind them; a thrown thing went on "
                    "through a shut door", "dynamite bounces off them at 0.35 of its speed, its blast needs a free line, a thrown thing "
                    "stops at the door", "DR_DynamiteProjectile action 24 and state 13 (RequireLineOfSight); that a thrown thing "
                    "stops at a door is INFERRED; needs ALTA_COVER, ALTA_DOOR_SHOTS"),
    "throw_leave": ("a tomahawk or spear that was still flying when the player left was lost", "it is in the saved backpack, as one "
                    "that already lay there", "OURS, as throwing.outside: what the thrower may fetch is still his"),
    "air_aim": ("a gun aimed in a jump spreads as wide as one that is not aimed: times 2",
                "times 1.5 when it is aimed",
                "DR_Component_AttackType_BasicProjectile states 5 to 8, DR_Component_AttackType_Shotgun states 10 to 13"),
    "aim_time": ("a gun is fully aimed the moment the aim button goes down, and shoots at once",
                 "0.2 s up to the eye and 0.2 s down again, the bolt action 0.5 s; a click on the way is lost",
                 "DR_PlayerWeapon_Firearm Proxy10 states 74 and 75, action 95; DR_Lib_PlayerWeapons Proxy0 states 3 and 4; "
                 "ZoomInDuration and ZoomOutDuration in each gun's recipe, all_DCR.txt"),
    "first_reload": ("every reload of the double barrel begins with 1.633 s",
                     "0.633 s when there is no fired shell in it",
                     "DR_PlayerWeapon_Firearm Proxy10 state 78; IntroDurationFirstReload of DCR_Weapon_ShotgunDoubleBarrel, "
                     "all_DCR.txt line 44139"),
    # animals and enemies
    "animal_gallop": ("bear 941, fox 944, white stag 850 units a second", "bear 753, fox 566, white stag 978",
                      "all_STUI.txt, STUI_AIGait_Bear_Gallop, _Fox_Gallop, _Deer_Gallop_WhiteStag: Speed times SpeedScalar 0.8, 0.6, 1.15 "
                      "(READ); that the scalar changes the pace over the ground is INFERRED"),
    "animal_charge": ("a chase is run at the speed of the charge all the way: bear 1200, boar 900, elk 1000",
                      "it gallops (bear 941, boar 600, elk 850) and charges only from 12 m (bear), 5.5 m (boar), 7.5 m (elk) on",
                      "all_DCR.txt, AIStraightGaitFits of each kind; StartAttackDistance 1200 of the bear; InitiateAttackRange 750 "
                      "and 550 in swarm4/game-side/03/BehaviorFSM_Combat_StandoffRammer.txt and _Boar.txt"),
    "predator_side_sight": ("a hunter that is calm notices you beside it a quarter as fast as ahead", "half as fast",
                            "all_STUI.txt, STUI_AISightSettings_Wolf: OutOfCombatPeripheralVisionAcquireScalar 0.5"),
    "ram_senses": ("bighorn, bull elk, bison: calm they see 75 degrees to each side; the first two hear 20 m, loudness 2",
                   "45 degrees; the first two hear 25 m, loudness 0.75",
                   "all_STUI.txt, STUI_AISightSettings_StandoffPrey and _CalmPrey, STUI_AIHearingSettings_StandoffPrey"),
    "sniper_aim": ("a sniper has 5 rounds and fires as soon as a rifle man", "one round, and he aims 2 s (tier 5: 1.5 s) before each",
                   "DR_AI_Carbine_Sniper.txt, v12 AmmoMax 1, states 22 and 23, 68 AimTime"),
    "close_pause": ("within 5 m a gun man fires four times as slowly at first, up to speed in 5 s", "every 0.3 to 0.75 s at once",
                    "DR_AIBehavior_IC_PointBlank state 37, STUI_FiringCadence_Fast; FireRateMult is read by DR_AI_Bow alone"),
    "horse_health": ("a bought horse or mule has 100 health, times its star", "200, times its star",
                     "DR_Horse.txt state 58, MaxHealth_Base 200"),
    # the player's body (note 12 in project-status/swarm-findings/off-features-and-numbers-2026-12-25)
    "wounded_edge": ("wounded and badly hurt begin just below 50 and 25 of 100 health",
                     "they begin at exactly 50 and 25, as our own message to the game already says",
                     "swarm4/game-side/reader/out/DR_Component_Health.txt [10][11][12]: healthy > threshold, wounded and critical <="),
    "starving": ("starving takes no health: each step's 1/30 is rounded away",
                 "2 health every 2 seconds, until dead",
                 "DR_Hunger.txt [17][25][26]: 1 health a second; DR_Component_Health.txt [22], [2][6]: in pieces of 2"),
    "hunger_rate": ("each step's loss of hunger is rounded to 4 places: 8 % too fast at 30 steps a second",
                    "1 hunger a minute, not rounded", "DR_Hunger.txt: HungerRate 1/60 a second"),
    "heal_broken": ("a bandage goes on healing after a hit",
                    "a hit that takes health ends what is left of the bandage's healing",
                    "DR_Component_Health.txt [16][30][31]: 'HoTs are broken on damage taken'"),
    "log_no_sprint": ("one sprints with a log in the arms", "no sprint with a log in the arms",
                      "DR_Sprint.txt [9]: !ICarrier.WhileCarrying"),
    "true_pace": ("between two reports of the place the server reckons every step at the walking speed",
                  "a sprint, a crouch, a bandage and crawling count at their own speed",
                  "DR_CharacterMover.txt CrouchingMaxSpeed 215; DR_Sprint.txt [29] 1.5; DR_Bandage.txt [17] 0.35; "
                  "DR_IReviveDefault.txt 0.25"),
    "target_practice_chest": ("a target practice camp always has a generic chest (2 asked for, 1 fits; one in the middle when none does)",
                              "it has 0 or 1", "all_DCR.txt DCR_Vignette_TargetPractice: STU_LootChannelCount names no Info; "
                              "all_STU.txt STU_Range: Min 0, Max 1; DR_Component_LootContainerSpawner state 8: RandInt(Min, Max)"),
    "camp_box_distance": ("the other boxes of a camp and of the shore lie at least 600 units apart", "at least 500",
                          "all_STUI.txt STUI_LootChannel_Vignette_FlavorChests names no ExclusionRadius; all_STU.txt STU_LootChannel: "
                          "250, once for each of the two"),
    "sniper_body": ("a sniper (tiers 4 and 5) leaves what a man with a carbine leaves", "his own table: components too, 30 in 100",
                    "all_DCR.txt DCR_AIAgent_Sniper_Tier4: LootTable STUI_LootTable_SniperEnemy, in data/loot_tables.json"),
    "lying_trunk": ("a trunk that lies from the start counts as 6 units thick: one chop, one log's wood",
                    "as thick as its box is high; the whole tree's health first, then the trunk's, then its logs",
                    "DR_HarvestableTree.txt action 80 (isPreFelled: scalar 1), action 90 (the last blow goes on into the trunk); "
                    "DR_HarvestableTree_Felled.txt; the thickness from the mesh's box is INFERRED"),
    "shop_midnight": ("what runs out in a shop is new when the world's first shop day comes round again (8:18 in a new world)",
                      "it is new at the game's midnight, so the first look after sunrise shows it",
                      "DR_Component_Vendor.txt state 10 (TimeGenerated != DayOfCycle), DR_WorldTime.txt actions 23 and 24"),
    "wandering_stock": ("the wandering vendor's limited goods are new every day", "they are never filled again",
                        "all_DCR.txt line 13891 (NoItemRefresh: true), DR_Component_Vendor.txt state 10"),
    "defence_taking": ("outpost defence: how fast it is taken goes by the bandits MORE than players in the circle", "by all bandits in the circle",
                       "DR_Component_WorldEvent_OutpostDefense, part CaravanDefenseTracker, action 12 (ContestingAICount); the curve's own "
                       "values .15, .4, 1 agree with the WIKI: 66.7 s, 25 s, 10 s with 1, 2, 3 men"),
    "bunker_taking": ("bunker: a blast charge is taken in 10 s, however many men are at it", "0.15 of that speed with one man, 0.4 with two, all of it with three",
                      "DR_Dungeons_Objective_Dynamite action 55 (C_CaptureSpeedScalar of ContestingAICount); the curve's values: WIKI, as defence_taking"),
    "settlement_radius": ("animals keep 37.5, 50, 106, 162 m from the middle of a micro, small, medium, large place, camps 90, 100, 145, 190 m",
                          "animals 50, 80, 140, 180 m, camps 80, 100, 140, 180 m",
                          "all_DCR.txt DCR_POIM_*, DCR_POI_SML/MED/LRG_*: InRadius x CritterSuppressionRadiusScalar; DR_CombatPoi states 22, 25, 60"),
    "place_radius": ("a place reaches as far as the farthest thing in it (ALTA_DISCOVER)", "20, 40, 80, 120 m for micro, small, medium, large",
                     "all_DCR.txt InRadius of DCR_POIM_*, DCR_POI_*; DR_Poi state 2; DR_CombatPoi state 60"),
    # numbers by the danger and of mods: found in the wiki, then READ in the game's own curves (25 December 2026, evening)
    "tier_money": ("the money of a wagon train, an outpost defence, a posse's leader, a wreck and a camp's supplies is the same in every danger",
                   "times 1, 1.3, 1.7, 2, 2 for danger 1 to 5, gold and cash",
                   "all_STUI.txt names C_Loot_StandardGoldPerTier and _StandardCashPerTier at these lines; both READ (curve.py):"
                   " 1, 1.3, 1.7, 2 at danger 1 to 4. The wiki's tables agree"),
    "tier_skins": ("high quality pelts, rare parts and a kind's own meat come as often in every danger",
                   "pelts times 0.5, 0.75, 1, 1.25, parts and meat 0.75, 0.9, 1, 1.1 for danger 1 to 4",
                   "all_STUI.txt names C_LootTable_Skinning_*_TierChanceIncrease; their points are READ (curve.py)"),
    "found_mods": ("a found or bought gun that may have mods has one in 25 of 100 cases, never more",
                   "none in 55, one in 20, two in 17.5, three in 7.5 of 100, as far as its quality has room",
                   "WIKI, the mod table in 13-wiki-reference/03-places-settlements-spawns.md; the curve is in DR_DataPickerPayload_CreateRandomMods"),
    "place_refill": ("each dead bandit of a settlement comes back 1800 s after his death", "also all at once, 60 to 120 s after the player went away; the five small Primitive camps 20 to 40 s",
                     "DR_NavGraph states 52 to 57, actions 168 and 173; swarm6/chests/creation.txt lines 33 to 38 (OverridePoIFullRespawnTime)"),
}

# The game's curves by danger, READ out of its files (curve.py, 25 December 2026): name -> (word, the values for danger 1 to 5)
_MONEY, _PARTS = (1.0, 1.3, 1.7, 2.0, 2.0), (0.75, 0.9, 1.0, 1.1, 1.1)
TIER_CURVES = {"C_Loot_StandardGoldPerTier": ("tier_money", _MONEY), "C_Loot_StandardCashPerTier": ("tier_money", _MONEY),
               "C_LootTable_Skinning_HQPelt_TierChanceIncrease": ("tier_skins", (0.5, 0.75, 1.0, 1.25, 1.25)),
               "C_LootTable_Skinning_RareItem_TierChanceIncrease": ("tier_skins", _PARTS),
               "C_LootTable_Skinning_SpecialMeat_TierChanceIncrease": ("tier_skins", _PARTS)}


def by_tier(mods, tier: int) -> float:
    """What the modifiers of a table's entry that go by the danger make of a chance or a number; 1.0 without their word."""
    out = 1.0
    for m in mods or ():
        word, values = TIER_CURVES.get(m.get("curve"), ("", ()))
        if word and m.get("use_tier") and on(word):
            out *= values[min(len(values), max(1, int(tier))) - 1]
    return out


def chosen() -> set:
    """The words that are on now. Words nobody knows are left out: unknown() names them."""
    asked = [w.strip().lower() for w in switches.text(SWITCH, "").split(",") if w.strip()]
    if not asked or asked in (["0"], ["off"], ["no"], ["false"]):
        return set()
    words = set(WORDS) if any(w in ("all", "1", "on", "yes", "true") for w in asked) else {w for w in asked if w in WORDS}
    return words - {w[1:] for w in asked if w.startswith("-")}


def on(word: str) -> bool:
    if word not in WORDS:
        raise KeyError(f"{word!r} is not in game_numbers.WORDS")
    return word in chosen()


def unknown() -> list:
    """Words that were asked for and do not exist."""
    known = set(WORDS) | {"all", "1", "on", "yes", "true", "0", "off", "no", "false"}
    asked = [w.strip().lower() for w in switches.text(SWITCH, "").split(",") if w.strip()]
    return [w for w in asked if w.lstrip("-") not in known]
