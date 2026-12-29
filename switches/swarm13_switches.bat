REM The features of swarm 13 (25 December 2026). NOT SEEN IN THE GAME YET, only in offline tests. run_server.bat uses this file;
REM the older set ("old tests\run_everything.bat") does not. Put REM in front of a line to leave that part out.
REM Everything here is rules, or is shown with forms the game has already been seen to take. What would send the game something new is in the
REM second half, each line with REM: those need a hidden run first, one at a time.

REM --- Animals (some kinds have not been seen in the game yet, in a form other animals have: put REM here if one looks wrong): more kinds, herds, rare ones, a quiet start; wolves and cats creep up, hunt and feed; a tent keeps them away
set "ALTA_ANIMAL_LANDS=1"
set "ALTA_ANIMAL_WAYS=1"
REM --- Bandits: patrols, ambushes, more men coming, a look at a dead body; cover, charges, fanning
set "ALTA_BANDIT_CAMPS=1"
set "ALTA_BANDIT_TACTICS=1"
REM --- The world: wandering posses, the strongbox, caches, the wagon train, invaded strongholds, small finds. /event says what is on
set "ALTA_POSSE=1"
set "ALTA_EVENTS=1"
set "ALTA_INVASION=1"
set "ALTA_FINDS=1"
REM --- Stations work by themselves; upgrades count; storage cabinets of your land are used for crafting
set "ALTA_STATION_WORK=1"
REM --- Fighting: both swings of the axe, more harm to who has not seen you, target dummies, arrows can be had back
set "ALTA_SWING=1"
set "ALTA_SWING_CHOP=1"
set "ALTA_SWING_SPRINT=1"
set "ALTA_SWING_SECOND=windup"
set "ALTA_FIGHT=all"
set "ALTA_ARROWS_BACK=1"
REM --- Quality of things, pelts in clothing. Your gear and pelts: F at a workbench. The quality of a thing one has is never raised:
REM     each quality has its own recipe, as in the real game
set "ALTA_ITEM_QUALITY=craft,loot"
set "ALTA_PELT_BONUSES=1"
set "ALTA_GEAR_PAGE=1"
REM --- Using and carrying: chests, letters and map pieces open with a right click; a full backpack drops at your feet; Delete = your things
set "ALTA_USE_ITEMS=chests,mods,map,lore,climb"
REM --- Lawless land (26 December): never at the Doomsday Bunker; a lawless satchel falls with what is in it; two chests roll as tier 4; the game's words
set "ALTA_LAWLESS_RULES=bunker,satchel,chest,words"
set "ALTA_CARRY=feet"
set "ALTA_CARRY_MOVES=1"
set "ALTA_CABINETS=1"
set "ALTA_CANDLE=1"
REM --- Challenges that could not be counted, their rewards by letter, letters that take their time, several at once in a shop, travelling traders
set "ALTA_JOURNAL=1"
set "ALTA_POST=1"
set "ALTA_PERSONAL_REWARDS=1"
set "ALTA_SHOP_RULES=1"
set "ALTA_WANDERERS=1"
REM --- Horses: traits, several of them, bags (Y beside the horse), tack; more to fish
set "ALTA_HORSE_RULES=traits,stats,health,medic,gatherer,level,several,needstables,tack"
set "ALTA_HORSE_PAGES=1"
set "ALTA_FISHING_MORE=finds,says"
REM --- The body: breath and drowning in the sea, food and gear that change the pace, meals, sitting by a fire (Z), who killed you, graveyards.
REM     The word starve (hunger then really kills) is left out: the owner decides.
set "ALTA_BODY=starve,edge,wolf,killer,graveyard,launch"
set "ALTA_MOVES=1"
set "ALTA_MEALS=1"
set "ALTA_SIT=1"
set "ALTA_SWIM=1"
REM --- Ranch: your walls stop shots, undo, double doors, travel to your ranch, packing it up, comfort, beds, signs
set "ALTA_BUILD_SOLID=shots"
set "ALTA_BUILD_MORE=1"
set "ALTA_BUILD_FAR=1"
set "ALTA_RANCH_MORE=where,bonus,travel,pack,name"
set "ALTA_HOME=1"
REM --- Fire and wood: lamps go on and off with F, the log holder, named wood
set "ALTA_FIRES=lamp,sit"
set "ALTA_LOG_CARRY=holder,sled"
set "ALTA_NAMED_WOOD=1"
REM --- Map and lines: 90 regions with names, the way back to safe land, lines that no longer cover each other
set "ALTA_SUBZONES=count,names"
set "ALTA_LAND_ALERT=way"
set "ALTA_BANNER_RULES=1"
REM --- Faults: the world waits when the game is gone, cleared camps stay cleared, more guards on their feet, your face is kept
set "ALTA_QUIET_HOLD=1"
set "ALTA_CAMPS_KEPT=1"
set "ALTA_GAME_COMMANDS=1"
set "ALTA_KEEP_LOOK=1"
set "ALTA_GUARDS_DOWN=half"

REM 26 December: the owner said "Switch everything on by default". So lines below without REM are on also where a heading says NOT YET or the owner's choice.
REM === The owner's choice: these make the game harder. Take the REM off to have them.
REM Guns, tools and clothes wear out and need repair (at a shopkeeper or a workbench):
REM set "ALTA_DURABILITY=1"
REM On since 26 December, as the game has it: hunger kills (starve in ALTA_BODY), a horse needs stables on your own land (needstables in
REM ALTA_HORSE_RULES), new claims only where the game allows them (where in ALTA_RANCH_MORE). Take the word out to be without it.
REM A downed player can be finished off:
set "ALTA_FINISH_OFF=1"

REM === NOT YET: these send the game something it has never been sent, which can close it. Each needs a hidden run of its own.
REM set "ALTA_CHIPS=rock,tree,leaves"
REM set "ALTA_TREE_KIND=1"
REM set "ALTA_FIRE_LIGHT=light,flame,candle"
REM set "ALTA_PLACED_SOUNDS=fire,lamp"
REM set "ALTA_FLAGS=1"
REM set "ALTA_TOOL_TRY=axe_t2"
REM set "ALTA_RARE_BODIES=mesh,skin"
REM set "ALTA_BANDIT_LIGHTS=mesh"
REM set "ALTA_EVENT_LOOKS=blast,wagon"
REM set "ALTA_KNOCKDOWN=1"
REM set "ALTA_BURNING_SIGN=1"
REM set "ALTA_HUD_BOXES=1"
REM set "ALTA_CALM_LINES=1"
REM set "ALTA_TRACK_RECIPE=1"
REM set "ALTA_MUSIC_MORE=zone"
REM set "ALTA_HURT_MARKS=1"
REM set "ALTA_GEAR_SHOW=bar,quality"
REM set "ALTA_WANDERERS_LOOKS=1"
REM set "ALTA_POST_SOUND=1"
REM set "ALTA_BIG_SLED=1"
REM set "ALTA_KNIFE_PLACE=1"
REM Your walls, floors and furniture stop you. Seen on a door only; if it goes wrong you can be stuck. Replaces the line with shots above:
REM set "ALTA_BUILD_SOLID=1"
