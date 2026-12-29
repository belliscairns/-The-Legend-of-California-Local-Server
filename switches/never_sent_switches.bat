REM What the game has NEVER been sent before (26 December 2026). All on at the owner's word: "All of them now". Offline tests only; each can close the game.
REM round2_switches.bat calls this file on its last line. ALL OFF AGAIN: put REM before that one line. ONE GROUP OFF: put REM before its lines here.
REM To find the one that closes the game: take groups out from 2 on, one after the other. Left out: ALTA_RECOIL=kick (does not work), ALTA_TOOL_TRY (ALTA_WEAPON_MORE
REM has the same tools).

REM --- 1. How the world is sent; the light of the night
set "ALTA_WORLD_SHARE=1"
set "ALTA_DAYNIGHT=light"

REM --- 2. Scripts on your own body, sent at the join. FIRST SUSPECTS if the game closes while joining
set "ALTA_EMOTES=wheel"
set "ALTA_EMOTE_UNLOCKS=1"
set "ALTA_GLIDER_FLIGHT=1"
set "ALTA_UNLOCK_LIST=1"
set "ALTA_OWN_LAND=1"
set "ALTA_RANCH_TIP=1"
set "ALTA_HURT_MARKS=1"
set "ALTA_TRACK_RECIPE=1"
set "ALTA_LAWLESS_SIGN=1"
set "ALTA_COMFORT_NUMBER=1"
set "ALTA_FIDGET=1"
set "ALTA_LOOTING_BODY=1"
set "ALTA_RIDE_PART=8000000084"

REM --- 3. The backpack and the windows
set "ALTA_GEAR_SHOW=bar,quality"
set "ALTA_LAWLESS_ICON=1"
set "ALTA_KNIFE_PLACE=1"
set "ALTA_WEAPON_MODS_SHOW=tooltip"
set "ALTA_WINDOW_ICONS=1"
set "ALTA_CRAFT_BOXES=1"
set "ALTA_BUILDING_ITEMS=1"

REM --- 4. The HUD and the map
set "ALTA_HUD_BOXES=job,mission,left"
set "ALTA_CALM_LINES=1"
set "ALTA_BURNING_SIGN=1"
set "ALTA_REST_SIGN=1"
set "ALTA_HOLD_BAR=1"
set "ALTA_FISHING_BARS=1"
set "ALTA_TOOL_WHEEL=1"
set "ALTA_AMMO_WHEEL=1"
set "ALTA_MAP_LAND=hatch"
set "ALTA_CROSSHAIR=hide,cross,circle"

REM --- 5. Guns and fighting
set "ALTA_AIM_ZOOM=1"
set "ALTA_RECOIL=shake"
set "ALTA_BULLET_HOLES=1"
set "ALTA_SPENT_CASES=reload,pump"
set "ALTA_ROCK_CRACKS=1"
set "ALTA_KNOCKDOWN=1"
set "ALTA_FLOORED=horse,blast,limbs,clips"
set "ALTA_BANDIT_TACTICS=1,burn,crouch"
set "ALTA_SNIPER_GLINT=1"
set "ALTA_BURNING_BODY=flame,light,loop"

REM --- 6. Animals and people
set "ALTA_RARE_BODIES=mesh,skin"
set "ALTA_ANIMAL_VOICE_OWN=gone"
set "ALTA_BLOOD_TRAIL=1"
set "ALTA_BIRD_FEATHERS=1"
set "ALTA_SCHOOLS=splash"
set "ALTA_FISH_SHOWN=1"
set "ALTA_FISHING_BOBBER=1"
set "ALTA_FISHING_ARMS=1"
set "ALTA_BANDIT_LIGHTS=mesh"
set "ALTA_WANDERERS_LOOKS=1"
set "ALTA_BUNKER_MEN=5"

REM --- 7. Places, fires, sounds
set "ALTA_FIRE_LIGHT=light,flame,candle"
set "ALTA_PLACED_SOUNDS=fire,lamp"
set "ALTA_STATION_LOOKS=loop,light,fire,smoke"
set "ALTA_STATIONS_MOST=8"
set "ALTA_TORCH_SOUND=1"
set "ALTA_MINER_LIGHT=1"
set "ALTA_FLAGS=1"
set "ALTA_PLACE_SIGNS=1"
set "ALTA_EVENT_LOOKS=blast,wagon"
set "ALTA_OUTPOST_RUIN=debris,smoke,fire"
set "ALTA_LAWLESS_LOOKS=1"
set "ALTA_MUSIC_MORE=zone,ranch"
set "ALTA_POST_SOUND=1"
set "ALTA_SLEEP_DARK=1"
set "ALTA_SLEEP_SOUND=1"
set "ALTA_CAVE=1"

REM --- 8. Your ranch. BUILD_SOLID: if you are stuck in a wall, /unstuck or put REM before it
set "ALTA_BUILD_SOLID=1"
set "ALTA_BUILD_FLIP=1"
set "ALTA_GHOST=own"
set "ALTA_LADDER_BUILD=solid"
set "ALTA_SIGN_TEXT=1"
set "ALTA_FURNISH=props,icebox,heads"
set "ALTA_PIANO=1"
set "ALTA_BIG_SLED=1"

REM --- 9. The last real features that were still off (26 December 2026, the owner: "anything in the real game needs to be in this")
REM The first four are rules of the server; the others send something new.
set "ALTA_FISHING_GAME_KEYS=1"
set "ALTA_LADDER_SLIDE=1"
set "ALTA_THROW_PICK=1"
set "ALTA_DOOR_BUILT=1"
set "ALTA_SWING_VOICE=1"
set "ALTA_FISHING_SIZE=1"
set "ALTA_RANCH_PANEL_ASK=1"
set "ALTA_TRAMPLING_CLIPS=1"
set "ALTA_BOX_PANEL_STORE=1"
