REM The second round of swarm 13 (25 December 2026, evening). NOT SEEN IN THE GAME YET, only in offline tests. run_server.bat uses it, after the
REM files of swarms 13, 14 and 15; the older set ("old tests\run_everything.bat") does not. Put REM in front of a line to leave that part out.

REM --- Animals: they flee when they burn, go round houses, hunt men too, feast and gather; a dead one lies longer; they are kept over a restart
set "ALTA_ANIMAL_MORE=birth,fire,houses,people"
set "ALTA_CARCASS_MORE=1"
set "ALTA_ANIMAL_SCENES=1"
set "ALTA_ANIMALS_KEPT=1"
REM --- Enemies: they run about when they burn, use doors, are thrown down by a horse, a blast or heavy arms
set "ALTA_BANDIT_TACTICS=1,burn"
set "ALTA_DOOR_FOLK=1"
set "ALTA_FLOORED=horse,blast,limbs"
REM --- X changes the tool; arrows that lie somewhere are marked; the place a thing is dragged from goes dark
set "ALTA_TOOL_KEY=1"
set "ALTA_ARROW_MARKS=1"
set "ALTA_DRAG_DARK=1"
REM --- Ranch: leftovers marked, take down all near, saved designs; 450 things; birds on the roof; the piano plays a song
set "ALTA_BUILD_TOOLS=1"
set "ALTA_FAR_THINGS=1"
set "ALTA_ROOF_BIRDS=1"
set "ALTA_LAND_ACCESS=1"
set "ALTA_PIANO=once"
REM --- Ship's treasure, caches in lawless land, feathers left behind, the Harvest Fest challenges, the travelling vendor on the map
set "ALTA_MORE_CHESTS=1"
set "ALTA_LEFT_FEATHER=1"
set "ALTA_HARVEST_FEST=1"
set "ALTA_VENDOR_MARK=1"
REM --- Middle mouse marks a spot, a line says what the second key does, a fall ends the bandaging, camp fires warm
set "ALTA_PING=1"
set "ALTA_SECOND_KEY=1"
set "ALTA_AFTER_FALL=1"
set "ALTA_SCENERY_LIFE=1"
REM --- A working station is heard; the Kaboom wagon; debris at a lost outpost; better ground in settlements
set "ALTA_STATION_SOUND=1"
set "ALTA_FINDS=1,kaboom"
set "ALTA_OUTPOST_RUIN=debris"
set "ALTA_GROUND_SPOTS=1"

REM 26 December: the owner said "Switch everything on by default". So lines below without REM are on also where a heading says NOT YET or the owner's choice.
REM === The owner's choice: these make the game harder or change how it plays. Take the REM off to have them.
REM Animals hunt your own horse too, and a pack tells each other whom it sees:
set "ALTA_ANIMAL_MORE=1"
REM Up to 24 guards in a stronghold instead of 8:
set "ALTA_GUARDS_NEAR=1"
REM A swing that hits stops for a moment:
set "ALTA_SWING_FREEZE=1"
REM Stronghold and War Chests need F held for 5 seconds:
set "ALTA_BIG_CHEST_HOLD=1"
REM Better scrolls cost more; a tent is needed for jobs; gestures have to be won first:
set "ALTA_BETTER_PRICE=1"
set "ALTA_JOBS_NEED_TENT=1"
REM set "ALTA_EMOTE_UNLOCKS=1"
REM The extra bag; a trading post with an invented buyer:
set "ALTA_CARRY=feet,bag"
set "ALTA_TRADING_POST=1"
REM Leaving takes 20 seconds; the world goes on while you are away (at most 8 hours count):
set "ALTA_LOGOUT_WAIT=1"
set "ALTA_AWAY=8"
REM A filter for rude words on signs and in the chat:
set "ALTA_WORD_FILTER=1"

REM === NOT YET: these send the game something it has never been sent, which can close it. Each needs a hidden run of its own, in this order.
REM set "ALTA_AIM_ZOOM=bolt"
REM set "ALTA_CROSSHAIR=hide,cross,circle"
REM set "ALTA_FIDGET=1"
REM set "ALTA_BULLET_HOLES=1"
REM set "ALTA_RECOIL=shake"
REM set "ALTA_RECOIL=shake,kick"
REM   needs this line too, and a run of its own: set "ALTA_RECOIL_TYPES=635,761,631"
REM set "ALTA_LOOTING_BODY=1"
REM set "ALTA_ROCK_CRACKS=1"
REM set "ALTA_TOOL_WHEEL=1"
REM set "ALTA_BLOOD_TRAIL=1"
REM set "ALTA_FISH_SHOWN=1"
REM set "ALTA_BANDIT_TACTICS=1,burn,crouch"
REM set "ALTA_FLOORED=horse,blast,limbs,clips"
REM set "ALTA_SPENT_CASES=reload,pump"
REM set "ALTA_SNIPER_GLINT=1"
REM set "ALTA_MINER_LIGHT=1"
REM set "ALTA_SIGN_TEXT=1"
REM set "ALTA_FURNISH=props,icebox,heads"
REM set "ALTA_PIANO=1"
REM set "ALTA_RANCH_TIP=1"
REM set "ALTA_UNLOCK_LIST=1"
REM set "ALTA_OWN_LAND=1"
REM set "ALTA_MUSIC_MORE=zone,ranch"
REM set "ALTA_STATION_LOOKS=loop,light,fire,smoke"
REM set "ALTA_CRAFT_BOXES=1"
REM set "ALTA_OUTPOST_RUIN=debris,smoke,fire"
REM set "ALTA_BURNING_BODY=flame,light,loop"
REM set "ALTA_HUD_BOXES=mission,left"
REM set "ALTA_PLACE_SIGNS=1"

REM === What the game has never been sent (26 December, the owner: "All of them now"). If the game closes at the start, put REM before the next line:
call "%~dp0never_sent_switches.bat"
