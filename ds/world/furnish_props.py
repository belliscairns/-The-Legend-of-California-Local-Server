"""The props of the game's Furnish tab (furnish.py): which mesh each one is. Made by a script from the game's own files, 25 December 2026.

READ all_DCR.txt (DCR_Prop_*): the mesh by name, its placing rule (F floor, W wall, S on a surface; DCR_Prop_Base_Floor, _Wall, _Surface), WallYaw and the
sub category of the menu. The folder of each mesh: allpaths.txt, one place each. "?" at the end of a line: the file names only a painted set (SMC_...),
and the plain mesh of the same name stands for it (INFERRED, the first of them). The 53 props that are prefabs of several meshes (APM_...) are not here:
BLOCKED names them. FOLDERS: {folder: "sub category prop mesh rule yaw [?]" lines}."""

BASE = "/Game/Alta/Environments/"
FOLDERS = {
    "Architecture/StoneKit/Trim/Meshes": """
Lumber stone_kit_trim_wall_railing_4m_a SM_StoneKit_Trim_Wall_Railing_4m_A F 0
""",
    "Architecture/WoodKit/Awning/Meshes": """
Tarps wood_kit_awning_post_ph_2m_b SM_WoodKit_Awning_Post_PH_2m_B W 0
Tarps wood_kit_awning_post_ph_4m_b SM_WoodKit_Awning_Post_PH_4m_B W 0
Tarps wood_kit_awning_trading_post_2m SM_WoodKit_Awning_TradingPost_2m W -90
""",
    "Architecture/WoodKit/Custom/Meshes": """
Ranch wood_kit_smoker_01a SM_WoodKit_Smoker_01a F 0
""",
    "Architecture/WoodKit/Door/Meshes": """
Lumber wood_kit_door_ph_trading_post_a SM_WoodKit_Door_PH_TradingPost_A W 0
Lumber wood_kit_door_ph_trading_post_b SM_WoodKit_Door_PH_TradingPost_B F 0
""",
    "Architecture/WoodKit/Plank/Meshes": """
Lumber wood_kit_plank_a SM_WoodKit_Plank_A W 0
Lumber wood_kit_plank_b SM_WoodKit_Plank_B W 0
Lumber wood_kit_plank_c SM_WoodKit_Plank_C W 0
Lumber wood_kit_plank_d SM_WoodKit_Plank_D W 0
Lumber wood_kit_plank_dest_a SM_WoodKit_Plank_Dest_A F 0
Lumber wood_kit_plank_e SM_WoodKit_Plank_E W 0
Lumber wood_kit_plank_f SM_WoodKit_Plank_F W 0
Lumber wood_kit_plank_g SM_WoodKit_Plank_G F 0
Lumber wood_kit_plank_i SM_WoodKit_Plank_I F 0
Lumber wood_kit_plank_j SM_WoodKit_Plank_J F 0
Lumber wood_kit_planks_a SM_WoodKit_Planks_A F 0
Lumber wood_kit_planks_b SM_WoodKit_Planks_B F 0
Lumber wood_kit_planks_c SM_WoodKit_Planks_C W 0
""",
    "Architecture/WoodKit/Trim/Meshes": """
Lumber wood_kit_trim_column SM_WoodKit_Trim_Column W 0
Lumber wood_kit_trim_horizontal_corner_outside SM_WoodKit_Trim_Horizontal_Corner_Outside W 0
Lumber wood_kit_trim_horizontal_half SM_WoodKIt_Trim_Horizontal_Half W -90
Lumber wood_kit_trim_vertical SM_WoodKit_Trim_Vertical W 0
Lumber wood_kit_trim_vertical_half SM_WoodKit_Trim_Vertical_Half W 0
""",
    "Props/Generic": """
Containers generic_burlap_sack_a1 SM_Generic_BurlapSack_A1 F 0
Containers generic_burlap_sack_a2 SM_Generic_BurlapSack_A2 F 0
Containers generic_burlap_sack_a3 SM_Generic_BurlapSack_A3 F 0
Containers generic_burlap_sack_a6 SM_Generic_BurlapSack_A6 F 0
Containers generic_burlap_sack_a7 SM_Generic_BurlapSack_A7 F 0
Containers generic_burlap_sack_a8 SM_Generic_BurlapSack_A8 F 0
Containers generic_crate_small_a SM_Generic_CrateSmall_A F 0
Containers os_generic_wooden_barrel_a SM_OS_Generic_WoodenBarrel_A F 0
Containers os_generic_wooden_barrel_b SM_OS_Generic_WoodenBarrel_B F 0
DecorWall generic_chain_a SM_Generic_Chain_A W 0
DecorWall generic_hanging_chain_a2 SM_Generic_HangingChain_A2 W 0
DecorWall generic_hanging_chain_a3 SM_Generic_HangingChain_A3 W 0
DecorWall generic_hanging_chain_a4 SM_Generic_HangingChain_A4 W 0
DecorWall generic_hanging_hook_a SM_Generic_Hanging_Hook_A W 0
DecorWall generic_hanging_hook_a1 SM_Generic_Hanging_Hook_A1 W 0
DecorWall generic_sign_blank_h SM_Generic_Sign_Blank_H W 0
Lumber generic_hatch_door_a SM_Generic_HatchDoor_A F 0
Lumber generic_hatch_door_b SM_Generic_HatchDoor_B F 0
Lumber generic_ladder_a SM_Generic_Ladder_4m_A F 0
Machinery generic_boxcar_handle_a2 SM_Generic_Boxcar_Handle_A2 F 0
Machinery generic_mine_cart_a SM_Generic_MineCart_A F 0
Machinery generic_water_tower_top_a SM_Generic_WaterTower_Top_A F 0
Ranch generic_hide_roll_a1 SM_Generic_HideRoll_A1 W 0
Ranch generic_hitching_post_a SM_Generic_HitchingPost_A F 0
Ranch generic_rope_pile_a5 SM_Generic_RopePile_A5 F 0
Ranch generic_water_trough_a SM_Generic_WaterTrough_A F 0
Shelves generic_basic_wall_shelf_a SM_Generic_BasicWallShelf_A W 0
Smokestacks vent_a SM_Generic_Vent_A W 0
Tarps generic_awning_b SM_Generic_Awning_B W 0
Tools generic_sawmill_blade_a SM_Generic_Sawmill_Blade_A W 90
Tools generic_sawmill_blade_a1 SM_Generic_Sawmill_Blade_A1 W 90
""",
    "Props/Generic/Cloth": """
Containers generic_crate_tarp_a10 SM_Generic_CrateTarp_A10 F 0
Tarps generic_tarp_d3 SM_Generic_Tarp_D3 W 0
Tarps generic_tarp_d3_small SM_Generic_Tarp_D3 W 0
""",
    "Props/Generic/Furniture": """
DecorWall generic_coat_hooks_a7 SM_Generic_CoatHooks_A7 W 0
Kitchen furniture_counter_woodkit_4m_a SM_Furniture_Counter_Woodkit_4m_A F 0
Kitchen os_furniture_bar_stool_a SM_OS_Furniture_BarStool_A F 0
Living os_furniture_chair_b SM_OS_Furniture_Chair_B F 0
Shelves furniture_wall_shelf_a3 SM_Furniture_WallShelf_A3 W 0
""",
    "Props/Generic/SmokeStacks/Meshes": """
Smokestacks generic_smoke_stacks_metal_f SM_Generic_SmokeStacks_Metal_F F 0
Smokestacks generic_smoke_stacks_metal_high_b SM_Generic_SmokeStacks_Metal_High_B F 0
Smokestacks generic_smoke_stacks_metal_mod_a SM_Generic_SmokeStacks_Metal_Mod_A F 0
Smokestacks generic_smoke_stacks_metal_mod_b SM_Generic_SmokeStacks_Metal_Mod_B F 0
Smokestacks generic_smoke_stacks_metal_mod_c SM_Generic_SmokeStacks_Metal_Mod_C F 0
Smokestacks generic_smoke_stacks_metal_mod_d SM_Generic_SmokeStacks_Metal_Mod_D F 0
Smokestacks generic_smoke_stacks_metal_mod_e SM_Generic_SmokeStacks_Metal_Mod_E F 0
Smokestacks smoke_stack SM_Generic_SmokeStacks_Metal_A F 0
Smokestacks smoke_stack_low SM_Generic_SmokeStacks_Metal_Low_B F 0
Smokestacks smoke_stacks_metal_c SM_Generic_SmokeStacks_Metal_C F 0
Smokestacks smoke_stacks_metal_large_c SM_Generic_SmokeStacks_Metal_Large_C F 0
Smokestacks smoke_stacks_metal_low_c SM_Generic_SmokeStacks_Metal_Low_C F 0
""",
    "Props/Industrial": """
Machinery industrial_steam_engine_a1 SM_Industrial_SteamEngine_A1 F 0
""",
    "Props/Industrial/Pipe": """
Smokestacks pipe_corner_elbow_a SM_Pipe_Corner_Elbow_A F 0
Smokestacks pipe_straight_half_a SM_Pipe_Straight_Half_A F 0
""",
    "Props/Mining": """
Lumber mining_machine_ladder_a SM_Mining_Machine_Ladder_A F 0
Machinery mining_complex_elevator_b SM_MiningComplex_Elevator_B F 0
Machinery mining_complex_elevator_engine_a SM_MiningComplex_ElevatorEngine_A F 0
Machinery mining_complex_elevator_engine_gear_a SM_MiningComplex_ElevatorEngine_Gear_A F 0
Machinery mining_complex_elevator_engine_gear_b SM_MiningComplex_ElevatorEngine_Gear_B F 0
Machinery mining_complex_misc1_b SM_MiningComplex_Misc1_B F 0
Machinery mining_complex_misc_b SM_MiningComplex_Misc_B F 0
Machinery mining_complex_stampmill_pulley_b SM_MiningComplex_Stampmill_Pulley_B F 0
Machinery mining_complex_stampmill_pulley_c SM_MiningComplex_Stampmill_Pulley_C F 0
""",
    "Props/Spanish": """
Tools spanish_tanning_rack_empty_a SM_Spanish_TanningRack_Empty_A F 0
""",
    "PropsRanch/Lights": """
Tabletop lantern_ship SM_Lantern_Ship_A S 0 ?
""",
    "PropsRanch/Special": """
DecorWall gourd_spoon_hanging SM_Decor_GourdSpoon_Hanging_A W 0 ?
DecorWall ship_wheel SM_Decor_ShipWheel_A W 0 ?
Ranch broom SM_Decor_Broom_A F 0 ?
Tabletop banneton SM_Banneton_Rectangle_A S 0 ?
Tabletop bread_loaf SM_Food_BreadLoaf_Oblong_A S 0 ?
Tabletop butter_churn SM_Decor_ButterChurn_A F 0 ?
Tabletop coffee_grinder_small SM_CoffeeGrinder_Small_A S 0 ?
Tabletop coffee_mug_fancy SM_Decor_CoffeeMug_Fancy_A S 0 ?
Tabletop dala_traditional SM_Decor_Dala_Traditional_A S 0 ?
Tabletop dinner_plate_fancy SM_Decor_DinnerPlate_Fancy_A S 0 ?
Tabletop dough_bowl SM_DoughBowl_A S 0 ?
Tabletop glass_float_a SM_Decor_GlassFloat_A S 0 ?
Tabletop glass_float_b SM_Decor_GlassFloat_B S 0 ?
Tabletop glass_float_small SM_Decor_GlassFloat_Small_A S 0 ?
Tabletop gourd_spoon SM_Decor_GourdSpoon_A S 0 ?
Tabletop hour_glass SM_Decor_HourGlass_A S 0 ?
Tabletop incense_burner SM_Decor_IncenseBurner_A S 0 ?
Tabletop medicine_box SM_Decor_MedicineBox_A S 0 ?
Tabletop metate SM_Metate_A S 0 ?
Tabletop pig_tonala SM_Pottery_Pig_Tonala_A S 0 ?
Tabletop pinecone SM_Decor_Pinecone_A S 0 ?
Tabletop pottery_cazuela SM_Decor_Pottery_Cazuela_A S 0 ?
Tabletop pottery_olla_barro SM_Decor_Pottery_OllaBarro_A S 0 ?
Tabletop sand_glass SM_Decor_SandGlass_A W 0 ?
Tabletop sarten_barro SM_Decor_SartenBarro_A S 0 ?
Tabletop sextant SM_Decor_Sextant_A S 0 ?
Tabletop tankard_pewter SM_Decor_Tankard_Pewter_A S 0 ?
Tabletop tankard_pint SM_Decor_Tankard_Pint_A S 0 ?
Tabletop tea_caddy SM_Decor_TeaCaddy_A S 0 ?
Tabletop tetsubin SM_Decor_Tetsubin_A S 0 ?
Trophies wood_carving_bear_ainu SM_WoodCarving_Bear_Ainu_A S 0 ?
Trophies wood_carving_bison SM_WoodCarving_Bison_A S 0 ?
Trophies wood_carving_stag_bunny SM_WoodCarving_StagBunny_A S 0 ?
""",
    "PropsReference/Generic": """
Containers generic_bucket_metal_b SM_Generic_BucketMetal_B F 0
Containers generic_crate_a1 SM_Generic_Crate_A1 F 0
Containers generic_wicker_basket_a SM_Generic_WickerBasket_A F 0
Ranch generic_wagon_wheel_a SM_Generic_WagonWheel_A F 0
Tools generic_toolbox_a SM_Generic_Toolbox_A F 0
""",
    "PropsReference/Generic/Tools": """
Tools tools_saw_a SM_Tools_Saw_A F 0
Tools tools_saw_b SM_Tools_Saw_B F 0
Tools tools_shovel_a SM_Tools_Shovel_A F 0
Tools tools_shovel_a1 SM_Tools_Shovel_A1 F 0
""",
}
BLOCKED = """furniture_coat_hanger_a2 generic_crate_a8 generic_crate_a9 generic_crate_cans_a generic_hanging_horseshoe_a generic_hanging_horseshoe_a1
generic_horseshoe_rack_a generic_rope_pile_a generic_water_tower_low_b prop_cluster_barrels_and_sacks_a prop_cluster_book_shelf_filled_bottles_a
prop_cluster_clothes_rack prop_cluster_crate_covered_a prop_cluster_crate_covered_b prop_cluster_crate_covered_double_a
prop_cluster_crate_covered_triple_stack_a prop_cluster_crate_supplies prop_cluster_debris_edge_a prop_cluster_industrial_pile_a2
prop_cluster_lumber_pile_rubble_b2 prop_cluster_lumber_rack_b prop_cluster_lumber_shelves prop_cluster_sawmill_c prop_cluster_sawmill_c2
prop_cluster_sawmill_c3 prop_cluster_shelf_industrial_a prop_cluster_shelf_industrial_b prop_cluster_wall_hook_conveyor_belts_a
prop_cluster_wall_hook_saws_a prop_cluster_wall_hook_saws_a1 prop_cluster_wall_hook_tools_a prop_cluster_wall_hook_tools_a2
prop_cluster_wall_hook_tools_a3 prop_cluster_wall_hook_vices_a prop_cluster_wall_shelf_books_a prop_cluster_wall_hanging_saws
prop_cluster_wall_hanging_tools prop_cluster_wall_shelf_01 prop_cluster_wall_shelf_02 prop_cluster_wall_tool_shelf prop_cluster_wall_tool_shelf_03
prop_cluster_wall_toolshelf_02 prop_cluster_wheelbarrow_a1 shelf_buckets_a shelf_food_a shelf_food_cans_a shelf_food_cheese_a shelf_food_pots_a
shelf_food_wheat_a shelf_horse_b shelf_horse_saddles_a shelf_horse_tac_a wall_trough_hay_a""".split()
# READ DCR_Item_TrophyHead_*: the mesh (allpaths.txt, one place each) and its RelativeScale
WILDLIFE = "/Game/Alta/Characters/Wildlife/"
HEADS = {
    "trophy_head_albino_bear": ("Bear/Bears/Mounted/SM_Bears_Mounted", 1.3),
    "trophy_head_antelope": ("Bovine/Pronghorn/Mounted/SM_Pronghorn_Mounted", 1),
    "trophy_head_bighorn_sheep": ("Bovine/BigHorn/Mounted/SM_Bighorn_Mounted", 1),
    "trophy_head_bison": ("Bovine/Bison/Mounted/SM_Bison_Mounted", 1),
    "trophy_head_black_bear": ("Bear/Bears/Mounted/SM_Bears_Mounted_Black", 0.75),
    "trophy_head_black_panther": ("Cats/Jaguar/Mounted/SM_Jaguar_Black_Mounted", 1.3),
    "trophy_head_boar": ("Boar/Mounted/SM_Boar_Mounted", 1),
    "trophy_head_bobcat": ("Cats/Bobcat/Mounted/SM_Bobcat_Mounted", 0.85),
    "trophy_head_brown_bear": ("Bear/Bears/Mounted/SM_Bears_Mounted", 0.85),
    "trophy_head_cougar": ("Cats/Cougar/Mounted/SM_Cougar_Mounted", 1),
    "trophy_head_coyote": ("Coyote/Mounted/SM_Coyote_Mounted", 1),
    "trophy_head_deer_doe": ("Deer/MuleDeer/Mounted/SM_Deer_Mule_Doe_Mounted", 1),
    "trophy_head_deer_stag": ("Deer/MuleDeer/Mounted/SM_Deer_Mule_Mounted", 1),
    "trophy_head_dire_wolf": ("Wolf/Mounted/SM_Gray_Wolf_Mounted", 1.2),
    "trophy_head_elk_bull": ("Deer/Elk/Mounted/SM_Elk_Mounted", 1),
    "trophy_head_elk_cow": ("Deer/Elk/Mounted/SM_Elk_Cow_Mounted", 1),
    "trophy_head_fox_grey": ("Fox/Mounted/SM_Red_Fox_Mounted", 0.72),
    "trophy_head_fox_kit": ("Fox/Mounted/SM_Red_Fox_Mounted", 0.63),
    "trophy_head_fox_red": ("Fox/Mounted/SM_Red_Fox_Mounted", 0.72),
    "trophy_head_giant_boar": ("Boar/Mounted/SM_Boar_Mounted", 1.2),
    "trophy_head_great_bison": ("Bovine/Bison/Mounted/SM_Bison_Great_Mounted", 1.5),
    "trophy_head_grizzly_bear": ("Bear/Bears/Mounted/SM_Bears_Mounted", 1),
    "trophy_head_jaguar": ("Cats/Jaguar/Mounted/SM_Jaguar_Mounted", 1.1),
    "trophy_head_nightfang": ("Wolf/Mounted/SM_Gray_Wolf_Mounted", 1.3),
    "trophy_head_rabbit": ("Hare/Jackrabbit/Mounted/SM_Jackrabbit_Mounted", 1),
    "trophy_head_raccoon": ("Raccoon/Mounted/SM_Raccoon_Mounted", 1),
    "trophy_head_white_stag": ("Deer/MuleDeer/Mounted/SM_Deer_Mule_Mounted", 1.25),
    "trophy_head_wolf": ("Wolf/Mounted/SM_Gray_Wolf_Mounted", 1),
}


def rows() -> dict[str, dict]:
    """{key: {"path", "rule", "yaw", "group", "sure"}}"""
    out = {}
    for folder, lines in FOLDERS.items():
        for line in lines.split("\n"):
            if line:
                group, key, mesh, rule, yaw, *sure = line.split()
                out["prop_" + key] = {"path": f"{BASE}{folder}/{mesh}.{mesh}", "rule": rule, "yaw": float(yaw), "group": group, "sure": not sure}
    return out


def head(key: str) -> tuple[str, float] | None:
    """(path, scale) of a trophy's head."""
    path, scale = HEADS.get(key) or (None, 1.0)
    return (f"{WILDLIFE}{path}.{path.rsplit('/', 1)[-1]}", scale) if path else None
