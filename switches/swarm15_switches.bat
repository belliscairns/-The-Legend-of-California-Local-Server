REM The features of swarm 15 (25 December 2026): what was built and switched off, and the game's own numbers. NOT SEEN IN THE GAME YET, only in
REM offline tests. run_server.bat uses this file, after swarm14_switches.bat; the older set ("old tests\run_everything.bat") does not. Put REM in front of a line to
REM leave that part out. The order and the steps of the hidden runs: project-status\01-status-and-next-steps\HIDDEN_RUNS_2026-12-25.md

REM --- The game's own numbers where ours were wrong and nothing gets harder: how fast you are hungry, the first reload, a horse with 200 health,
REM     snipers that aim first, animals that gallop and charge, what a camp, a shop and a place hold and when they fill again
REM     starving to throw_walls make it harder or slower. The owner said yes to them on 25 December: hunger kills, a hit ends a bandage, no sprint with a
REM     log in the arms, a gun takes its real time to the eye, dynamite bounces off walls and trees
REM     The last three are from the wiki, the owner asked for them on 25 December: more money where it is more dangerous, better pelts and parts
REM     there and fewer in the first land, found guns that come with up to three mods
set "ALTA_GAME_NUMBERS=hunger_rate,true_pace,first_reload,air_aim,throw_leave,horse_health,sniper_aim,animal_gallop,animal_charge,ram_senses,target_practice_chest,camp_box_distance,sniper_body,lying_trunk,shop_midnight,wandering_stock,settlement_radius,place_radius,place_refill,starving,heal_broken,log_no_sprint,aim_time,throw_walls,tier_money,tier_skins,found_mods,close_pause,predator_side_sight,defence_taking,bunker_taking"
REM --- The glider: Space in the air opens it, F closes it, the landing does no harm. The body still falls fast
set "ALTA_GLIDER=1"
REM --- Collectibles in large places; salvage stations at machine shops and the like
set "ALTA_COLLECT=1"
set "ALTA_SALVAGE_PLACES=1"

REM --- The owner's choice of 25 December, "both on, like the real game". Guns, tools and clothes wear out; a red line says when one is almost
REM     worn out or broken; a shopkeeper or a workbench repairs them. A burning torch or lantern wears too: about 16 and 33 minutes of light
set "ALTA_DURABILITY=1"
REM     The night jobs (the wolf job) count only at night
set "ALTA_JOBS_NIGHT=1"

REM 26 December: the owner said "Switch everything on by default". So lines below without REM are on also where a heading says NOT YET or the owner's choice.
REM === The owner's choice, see project-status\01-status-and-next-steps\CHOICES_2026-12-25.md
REM Yes, each after its hidden run:
REM set "ALTA_TORCH_BURN=1"
REM   (does nothing while ALTA_DURABILITY=1 is set above)
set "ALTA_HORSE_GEAR=tack"
set "ALTA_STATIONS=1"
REM set "ALTA_STATIONS_MOST=8"
REM   and from the lists below: ALTA_BOW_ARMS and ALTA_BOW_PULL, ALTA_ANCIENT_TREES, ALTA_WEAPON_STAND_IN, ALTA_WORLD_SHARE
REM 26 December, the owner: what the real game has goes on. A ranch only from company tier 2; building only on your own land, with the game's limits:
set "ALTA_CLAIM_RULES=1"
set "ALTA_LAND_CLAIM=1"

REM === NOT YET, forms the game knows, in a new place or with new numbers. Each needs a hidden run.
set "ALTA_BOW_ARMS=1"
set "ALTA_BOW_PULL=1"
set "ALTA_WEAPON_MORE=1"
set "ALTA_WEAPON_STAND_IN=1"
set "ALTA_ANCIENT_TREES=1"
set "ALTA_AMMO_SHOWN=1"
REM set "ALTA_THROW=mesh,fx,arm"
set "ALTA_BUNKER_BLAST=1"
set "ALTA_RIDE_SIT=1"
set "ALTA_QUICK_HUD=icons,counts,more,cooldown"
set "ALTA_MINE_CANDLE=1"
set "ALTA_ITEM_SELECT=1"
REM set "ALTA_CHALLENGE_WINDOW=title"
set "ALTA_MAP_TICKS=1"
set "ALTA_HUD_TRACK=area,pinrows"
set "ALTA_MENUS=character,stats,statlist"
REM set "ALTA_WORLD_SKIP=still"
REM set "ALTA_WORLD_SHARE=1"
REM set "ALTA_LADDER_BUILD=solid"
set "ALTA_DOOR_SALOON=1"
set "ALTA_BUILD_MESHES=1"
set "ALTA_MINE_ORE=1"
REM set "ALTA_FISHING_BOBBER=1"
REM set "ALTA_FISHING_ARMS=1"
set "ALTA_CAMP_SCENERY=tents"

REM === NOT YET, never sent to the game: each can close it. One at a time, in this order.
REM set "ALTA_WINDOW_ICONS=1"
REM set "ALTA_DAYNIGHT=light"
REM set "ALTA_LAWLESS_ICON=1"
REM set "ALTA_BUILD_FLIP=1"
REM set "ALTA_BUILDING_ITEMS=1"
REM set "ALTA_BUNKER_MEN=5"
REM set "ALTA_LAWLESS_LOOKS=1"
REM set "ALTA_LAWLESS_SIGN=1"
REM set "ALTA_ANIMAL_VOICE_OWN=gone"
REM set "ALTA_RIDE_PART=8000000084"
REM set "ALTA_WEAPON_MODS_SHOW=tooltip"
REM set "ALTA_TORCH_SOUND=1"
REM set "ALTA_EMOTES=play"
REM set "ALTA_GLIDER_FLIGHT=1"
