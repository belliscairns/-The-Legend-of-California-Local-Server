REM ONE start for everything that is built, also what nobody has seen in the game yet (22 December 2026).
REM Start the game yourself: Play, Community, Local. To leave one thing out, put REM in front of its line.
REM Only settings: run_server.bat, one folder up, calls this file first and then the other switch files. A later file wins.
REM Camps of bandits between the settlements, one at a time, on your way once you are 200 m from where you began, with a chest.
REM The animals stay as they are (ALTA_ZONE_ANIMALS=0, ALTA_WILDLIFE=1). The slow run 215032 had no camp in it: the camps were not the cause.
REM Not seen in the game yet: a camp. ALTA_CAMP_SCENERY=tents adds tents and fires, never sent to a game: try it alone.
set "ALTA_ZONES=1"
REM A new character starts as in the game: pants, shirt, an empty backpack, bare hands, no money. /testkit in the chat gives the test gear.
REM REM in front of the line: new characters start with the test gear. Who is saved already keeps what he has.
set "ALTA_START_KIT=game"
REM A second player on the same port, in a world of their own (stage 1; you do not see each other). OFF, as the owner wants for now: never tried with two real games.
REM For a second player on ANOTHER PC. The first PC that joins with it on counts as yours. One real game got in and came back (run 193838).
REM It does not open the server to the network: that is a step of its own and not made.
REM set "ALTA_SECOND_PLAYER=1"
REM Stage 2, needs the line above: each of you sees the other one walk, with their looks, clothes and weapon, and reads their chat. Animals,
REM bandits and chests stay your own. OFF: never tried with two real games. "mirror" shows you a copy of yourself, to look at it alone.
REM set "ALTA_SECOND_PLAYER_SEEN=1"
set "ALTA_ZONE_ANIMALS=0"
set "ALTA_WILDLIFE=1"
REM Bandits shoot at you on sight (the owner's choice, 24 December). ALTA_BANDITS=back: they only answer shots.
set "ALTA_BANDITS=1"
REM One door for hurting you (world.hurt, 24 December): clothing with Defense now also counts against bullets, arrows, gun blows,
REM dynamite and fire, as it did against bites. To go back to the old numbers take the REM off the next line.
REM set "ALTA_HURT_OLD=1"
REM Crafting, shops, putting things up: /craft, /place, /shop, /buy, /sell, F and P
set "ALTA_TRADE=1"
REM Runs 234505 and 235940 (22 December) crashed with every line on: walking bandits were sent wrong animation numbers.
REM Repaired; run 012937 (23 December) had every line of this file on and stayed open.
REM People and animals are solid: you cannot walk through them
set "ALTA_SOLID=1"
REM The map behind M
set "ALTA_MAP=1"
REM Animals can be shot; deer run away; fists, axe and spear hurt; tougher bandits; bandits walk about
set "ALTA_COMBAT_ANIMALS=1"
set "ALTA_ANIMAL_FLEE=1"
REM Wolves, coyotes, bears, cougars and boars attack you; bison, bighorn and bull elk warn first (24 December, NOT yet seen in the game).
REM A few of them live far apart in their own areas; with REM in front of this line there are none.
set "ALTA_ANIMAL_ATTACK=1"
REM ALTA_SMALL_GAME: rabbits, foxes, raccoons, tortoises and birds, few of them, where and when the game has them; birds fly away, circle
REM and can be shot (seen in hidden runs 20261224-120929 and 20261224-121807).
set "ALTA_SMALL_GAME=1"
set "ALTA_BLOWS=1"
set "ALTA_TIERS=1"
set "ALTA_BANDITS_WALK=1"
set "ALTA_BANDITS_FIGHT=1"
REM Your own gun's bang and flash
REM Your own gun has its sound and its flash (heard and seen by the owner, run 012614)
set "ALTA_GUNFIRE_OWN=1"
REM 23 December, NOT yet seen in the game: the bullet's tracer and where it hits; the arms while you reload and aim;
REM the right picture at the bottom right for every weapon. If the game crashes at a shot, a reload or a weapon change,
REM put REM in front of the first, second or third of these lines.
set "ALTA_TRACER=beam,arrow,impact"
set "ALTA_GUN_BARREL=1"
set "ALTA_GUN_ARMS=1"
set "ALTA_WEAPON_CARDS=all"
REM The game's own crafting window shows its list (seen, run 013116). The Craft button's parts came without a crash;
REM whether a click on Craft works is NOT tried yet. If it does not, /craft in chat still does.
set "ALTA_CRAFT_INSIDE=menu"
set "ALTA_CRAFT_BUTTON=slot"
REM The progression, counted by the server and drawn by the game's own interface. All SEEN in runs of 23 Dec
REM (082901, 083435, 092824 to 094453): challenges, tier, reward letters, jobs, gathering, tips, outposts;
REM the big banner, the tutorial box, the outpost icon on the map, the challenge window's tabs, the Mail window.
set "ALTA_CHALLENGES=1"
set "ALTA_PROGRESSION=1"
set "ALTA_REWARDS=1"
set "ALTA_MAIL=1"
set "ALTA_JOBS=1"
REM Only mapped trees and rocks. Outside mapped areas use loose sticks and stones.
set "ALTA_GATHER=1"
set "ALTA_GATHER_SQUARES=0"
REM Animals stand on slopes with all feet and lie on them when dead; skinning is seen, no sack from animals (SEEN 24 December 2026).
set "ALTA_ANIMAL_GROUND=1"
set "ALTA_SKINNING=1"
REM F carries/drops/loads logs or tows a parked log sled. Shift+F unloads.
set "ALTA_TIMBER=1"
REM The first thing to do in the game: debris, driftwood and rocks lie along the shore, F picks them up (NOT yet seen in the game).
REM Show eight nearby pickups at a time so wildlife still fits at spawn.
set "ALTA_BEACH=8"
REM Sticks and rocks lie on the ground wherever you walk, also inland: F picks them up, wood and stone (NOT yet seen in the game).
REM If the sticks cannot be seen: ALTA_STICKS=driftwood
set "ALTA_STICKS=1"
set "ALTA_TUTORIAL=1"
set "ALTA_OUTPOSTS=1"
REM The shopkeepers, stable horses and guards come when you are near a settlement (keeper and guard SEEN, runs 233856 and 234910)
set "ALTA_TOWNSFOLK=1"
REM Z for horse, Shift+Z for mule. Repeat to confirm price. Y calls, Z mounts or dismounts.
set "ALTA_HORSES=1"
set "ALTA_MOUNTS=1"
REM F at a horse or mule for sale opens its own window with BUY (window, prices and saving seen, runs 033218, 034845, 035413).
set "ALTA_HORSE_WINDOW=1"
REM Banners with what a reward held, and food gauge
set "ALTA_HUD_STATUS=banner,tier,gained,bars"
REM Your name and health at the top left (SEEN run 024741), and the signs of buffs and ailments with their time (SEEN run 031550)
set "ALTA_PARTY_FRAME=1"
set "ALTA_BUFFS=1"
REM The game's own notice and sound for what comes into the backpack
set "ALTA_PICKUP=notice,sound"
REM Objective counts, personal challenge rows, reward letters and trader stock.
set "ALTA_TIP_WIDGET=rows"
REM A completed tip is ticked for a second and fades out, then the next one comes (seen, run 020649, 24 December).
set "ALTA_TIP_FADE=1"
REM The tutorial box is made once more when the loading is over (run 020649, started through the menu; NOT tried with a Local tab join).
set "ALTA_TIP_AGAIN=1"
REM The tent and the other buildings can be put up: the tip Establish Camp needs the tent (seen, run 020125, 24 December).
set "ALTA_BUILDING=1"
set "ALTA_MAP_ZOOM=1"
set "ALTA_OUTPOST_MARKS=marks"
REM The map of key M: regions not visited are covered, open ones have the colour of their danger, question marks, found places.
set "ALTA_MAP_PLACES=1"
REM DISCOVERED with the name and its sound at a first visit; region, area or place at the top right
set "ALTA_DISCOVER=1"
set "ALTA_HUD_TRACK=area"
set "ALTA_CHALLENGE_LIST=follow"
set "ALTA_MAIL_WINDOW=tiles"
REM No mailbox at the start: /test puts one in front of you with everything else for testing. /mail open opens it anywhere.
set "ALTA_SHOP_WINDOW=buy"
set "ALTA_SHOP_WINDOW_BITS=data"
REM The same window also turns pages, sells your things, lists jobs, opens storage boxes and shows station upgrades (24 December, not seen yet).
set "ALTA_WINDOW_PAGES=1"
set "ALTA_SHOP_WINDOW_ROWS=12"
REM Switched on 24 December 2026, each seen working in a hidden run of the real game (notes: project-status/swarm-findings/swarm9-2026-12-24).
REM U opens the build menu (tent, ranch, pieces); the mine entrance, the stagecoach driver at outposts (F, 5 dollars), the
REM salvage and research stations and the box of lost gear after a death all open in the list window with F.
set "ALTA_BUILD_MENU=1"
set "ALTA_MINE=1"
set "ALTA_STAGECOACH=1"
set "ALTA_HIDEOUTS=1"
set "ALTA_CAMP_BOUNTY=1"
set "ALTA_LOST_GEAR=1"
set "ALTA_SALVAGE=1"
set "ALTA_RESEARCH=1"
set "ALTA_OUTPOST_DEFENCE=1"
REM Weather by area, drawn in the game's own sky (rain, fog, storm, snow, dust). Seen in hidden runs 20261224-173505, -174357, -175106.
REM /weather rain, fog, storm, clear; each area only has the weather the game gives it ("/weather snow anyway" forces it).
set "ALTA_WEATHER=1"
set "ALTA_WEATHER_SEND=1"
REM Beds: F at a bed you put up, right click Sleep; Well Rested, comfort, more health and luck (seen, run 20261224-180753).
set "ALTA_REST=1"
REM Lawless land: contraband chests, a black market that takes only contraband; who dies there loses it. /lawless (seen, run 180753).
set "ALTA_LAWLESS=1"
REM The Doomsday Bunker: 3 intel from danger 4 strongholds, then 3 charges to hold and a detonator. /bunker (seen, run 181211).
set "ALTA_BUNKER=1"
REM A galloping horse runs bandits and animals down (seen, run 180753; the horse under you is still not drawn).
set "ALTA_TRAMPLING=1"
REM Still off, never seen in the game: ALTA_ANCIENT_TREES (needs ALTA_WEAPON_MORE), ALTA_CAMP_SCENERY=tents (ran, tents not seen
REM close up), ALTA_WINDOW_ICONS, ALTA_BUILD_MESHES, ALTA_BUILD_FLIP, ALTA_MINE_ORE, ALTA_MINE_CANDLE, ALTA_SALVAGE_PLACES,
REM ALTA_FISHING_BOBBER, ALTA_FISHING_ARMS.
REM Tab opens character, crafting and inventory side by side; what is worn and the weapons show round the body, clothes on it.
REM Seen in runs 20261224-015755, 020536 and 020910, 24 December. The name on top is your character's own.
set "ALTA_WINDOWS_TOGETHER=1"
set "ALTA_MENUS=character"
set "ALTA_PAPER_DOLL=1"
set "ALTA_CLOTHING_ICONS=1"
set "ALTA_WORN_LOOK=tags"
set "ALTA_CLOTHING_TAGS=1"
REM Item logic joined on 23 Dec (server logic and chat lines only, nothing new is sent; NOT yet played in a game):
REM hunger and meals, clothing with starting clothes, storage boxes, digging, weapon mods, throwing, fishing by chat.
REM Not here but in swarm15_switches.bat: ALTA_BOW_PULL, ALTA_STATIONS (stations need fuel), ALTA_LAND_CLAIM.
REM Recipes are learned: a NEW character reads a schematic (right click) before he can make the thing, and it counts for Higher Learning.
REM A character from an older save keeps everything he could make; his schematics count too. /recipes locked tells what is missing.
REM The crafting window shows what is known. Seen in runs 20261224-121039, 121315 and 121639. ALTA_LEARN=open: read and count, lock nothing.
set "ALTA_LEARN=1"
set "ALTA_LEARN_WINDOW=known"
set "ALTA_SURVIVAL=1"
set "ALTA_EQUIPMENT=1"
set "ALTA_START_CLOTHES=1"
set "ALTA_STORAGE=1"
set "ALTA_DIG=1"
set "ALTA_WEAPON_MODS=1"
set "ALTA_THROW=1"
set "ALTA_FISHING=1"
REM Hand weapons: the spear's stab is shown (seen, runs 20261224-014845 and 020014), the aim button raises it and a click throws it
REM (seen, run 20261224-021017). ALTA_MELEE_SOUND: swing and hit sounds of hand weapons (the game starts the swings; not yet heard by a person).
set "ALTA_SPEAR_STAB=1"
set "ALTA_SPEAR_AIM=1"
set "ALTA_MELEE_SOUND=1"
REM The world starts with the server and stays when you leave and join again (seen, runs 141208 and 141756; the owner said yes).
REM Take out the next line to get a new world at every join.
set "ALTA_WORLD_START=1"
REM Room in every world message for a settlement's people and the wild animals together (12 was too little: no animals near a town).
REM Seen in runs 233856 and 233934, 23 December: 54 and 63 things at once, no fault.
REM 24 December: with everything on, 16 left no room for the cover of the map beside the places round the body.
set "ALTA_WORLD_PACKETS=24"
REM Day and night: the sky follows the server's clock, 50 minutes of day and 10 of night. /time tells it, /time noon sets it.
REM Seen in runs 025751 and 030053, 24 December: noon, evening, night, sunrise, morning, and night again after a rejoin.
set "ALTA_DAYNIGHT=1"
REM The game's own loading screen stays up until the ground is ready (join by Play, Community, Local; NOT yet seen in the game).
REM If the game crashes while joining, put REM in front of the next line first, then of ALTA_BEACH.
set "ALTA_JOIN_FADE=screen"
REM Dying (seen in hidden run 015053, 24 December): the game is told that you live (without this it says Incapacitated in the crafting window),
REM the screen Rest in Peace with its button Respawn, and you wake up 75 to 300 m away on the way you came, not beside who killed you.
REM Injured for 5 minutes after a fall: the next one kills at once and you wake up farther away. All your things stay with you.
set "ALTA_LIFE_SCRIPT=1"
set "ALTA_DEATH_SCREEN=1"
set "ALTA_RESPAWN=near"
set "ALTA_INJURY=1"
REM Sounds (24 December; measured in hidden runs with the sound engine off, so NOBODY has heard them yet: listen).
REM Your own footsteps, jumping, falling and landing: the game's own script for them (needs ALTA_LIFE_SCRIPT and ALTA_DOWNED).
set "ALTA_FOOTSTEPS=1"
REM Wind, rain and the voice of your character's body; and the game's music. Put REM in front of the second line for no music.
set "ALTA_PLAYER_AUDIO=1"
set "ALTA_MUSIC=1"
REM Sounds the server starts itself: weapon in the hand, swings, empty gun, hits, animals' and bandits' voices, chopping, mining, eating.
set "ALTA_SOUNDS=1"
REM A dot, a line to the name and the key with its word on every thing one can use (SEEN, run 031132).
set "ALTA_PROMPTS=1"
REM A tap on F is enough for plants, sticks and chests. =1 asks for the game's own 0.3 seconds, but the ring that shows it is not there yet.
set "ALTA_F_HOLD=0"
REM The server's own messages in the chat box: off. In the game /debuginfo turns them on and off. What you type is always answered.
set "ALTA_CHAT_MESSAGES=0"
REM Chests in the settlements, at the game's own places (SEEN, runs 122144, 122441, 122814). A stronghold's chest opens when its guards
REM are dead.
set "ALTA_TOWN_CHESTS=1"
REM Stations can be upgraded: stand at one, /upgrade tells what the next step takes, /upgrade buy buys it (SEEN, runs 121133 and 122952).
set "ALTA_UPGRADES=1"
REM Logs that lie near you, or on a sled, pay for a building (/build stables). Without it no house, mill or stable can be paid.
REM (SEEN, run 122952: 12 logs became a stable.)
set "ALTA_BUILD_LOGS=1"
REM --- 24 December, evening: map, HUD, chests, riding, company (swarm 10). Each line was seen in a hidden run of the game that day. ---
REM Marks on the map and on the compass with their distance: your waypoint (click on the map, or /waypoint x y), job, lost gear, ranch,
REM places near you (runs 184514, 185737). If the game ever closes at the start, put REM in front of ALTA_COMPASS first.
set "ALTA_MAP_MARKS=1"
set "ALTA_COMPASS=1"
REM The three small slots: Q bandage, E something to throw, T torch. Right click in the backpack puts a thing in or takes it out (run 184514).
set "ALTA_QUICK_SLOTS=1"
set "ALTA_QUICK_HUD=icons,counts"
REM T: the burning torch in the left hand, with light (run 190634). It wears down and needs a torch in the T slot. real alone: no light.
set "ALTA_TORCH=real,light"
REM The white cross with guns and bows, the dot with everything else, nothing while a window is open (run 184752).
set "ALTA_CROSSHAIR=hide,cross"
REM The game's own red line under the compass, for what cannot be done and why (runs 184942, 185835). ALTA_RED_LINE= empty: a plain banner.
set "ALTA_RED_MESSAGES=1"
set "ALTA_RED_LINE=own"
set "ALTA_EMPTY_RELOAD=1"
REM A reload takes its rounds out of the backpack; with none left: OUT OF AMMO (the owner's choice, 24 December). Stores sell them,
REM camps and chests have them. R loads, "/ammo what" tells what is left, "/ammo use KIND" picks one. =0: reloads are free again.
set "ALTA_AMMO=1"
REM The small number under the loaded rounds: how many fitting rounds are left in the backpack (run 195133: 6 over 14).
set "ALTA_AMMO_HELD=1"
set "ALTA_PICKUP_MORE=1"
REM F gives everything at once at common chests and bodies, as the game does. Hideout Stash, Stronghold Chest, War Chest, dropped sacks,
REM and whatever something had to stay in, open the game's own loot window: tiles beside the backpack, Loot All, Close. NEW on
REM 25 December and NOT YET SEEN in the game. Should the game stop when you open such a chest: ALTA_LOOT_PANEL=0 and ALTA_LOOT_WINDOW=0
REM (everything at once everywhere). ALTA_LOOT_PANEL=0 alone brings back the window that was the shop's.
set "ALTA_LOOT_WINDOW=1"
set "ALTA_LOOT_PANEL=1"
set "ALTA_LOOT_SOUNDS=1"
set "ALTA_CHESTS_SHOWN=12"
REM Camps have the boxes of the game's own layouts at their places: Camp Supplies, Ammo Box, chests, fire (run 191709). =1: only those on the ground.
set "ALTA_CAMP_CHESTS=stands"
REM J: Company Progress, and the tiers' rewards are really paid (run 184514). What belongs to others cannot be picked up.
set "ALTA_COMPANY_PAGE=1"
set "ALTA_COMPANY_REWARDS=1"
set "ALTA_PERMISSION=1"
REM F at the ranch post: the ranch page. F at a placed Manage Stables table: your horses (run 190458). Entering your land shows its name.
set "ALTA_RANCH_PAGE=1"
set "ALTA_RANCH_NAME=1"
REM In lawless land what you take is marked lawless until you are on your own land: such recipes cannot be learned, and death takes it (run 190014).
set "ALTA_LAWLESS_ITEMS=1"
REM You sit on the horse and see its head before you (run 185454). Z on and off, Shift gallop, Y call. Speed and turning: not yet judged by a person.
set "ALTA_RIDE=1"
REM No footsteps of your own while you ride (run 191503, not heard by a person).
set "ALTA_RIDE_QUIET=1"
REM --- 25 December: seventeen groups of missing play (swarm 12). Each line below was tried in hidden direct runs of the game that
REM night (no window, no sound; not a join through the Local tab) and SEEN there, but for the sounds,
REM ALTA_OUTLANDER_DRAW and ALTA_TREASURE_FIRST: the game took those without a fault, and no picture shows them. The run notes are project-status\swarm-findings\swarm12-2026-12-24\N-...-runs.md.
REM To leave one out, put REM in front of its line. Nobody has HEARD any sound of this block: the runs are silent.
REM Outlanders (note 1): bow men stand at their own 17 places (runs 040656, 041533), those places are teal on map and compass (040912),
REM their arrows fly and stick (035502, 034741), they draw before loosing (041122).
set "ALTA_OUTLANDER_PLACES=1"
set "ALTA_OUTLANDER_MAP=1"
set "ALTA_OUTLANDER_ARROWS=fly,thud"
set "ALTA_OUTLANDER_DRAW=1"
REM The arm reaches at a pick-up, bare-handed and with a gun in the hand (note 2, runs 034507, 034627). Sprinting is really faster:
REM about 870 a second against 600 (run 035059). =scalar,flag showed nothing more.
set "ALTA_PICKUP_HAND=bare,armed"
set "ALTA_RUN=scalar"
REM A man who is hit flinches (note 3, runs 041019, 041256). ALTA_SWING stays off: its second swing hits but is not drawn (run 034939).
set "ALTA_STAGGER=1"
REM The torch's second light on the ground, the lantern that lights, and a light that burned at the leave burns again (note 4, runs
REM 042843, 043821, 044020). Off: ALTA_TORCH_SOUND=1 (a crackle that loops; listen once that it stops with T) and ALTA_TORCH_BURN=1
REM (a torch then ends after about 16 minutes of light: your choice).
set "ALTA_TORCH_GLOW=1"
set "ALTA_TORCH_LANTERN=light"
set "ALTA_TORCH_REJOIN=1"
REM Ladders can be climbed: W up, S down (note 5, runs 043922, 044153, 045503). The first three lines belong together: the bit
REM without the speed leaves the body stuck on the ladder (run 045711). =225 in place of =1 is the game's own, faster climb.
set "ALTA_LADDER_BIT=1"
set "ALTA_LADDER_SPEED=225"
set "ALTA_LADDER=1"
set "ALTA_LADDER_SCRIPT=1"
set "ALTA_LADDER_ANIM=1"
REM The two sounds of the game's own lock on a stack of the backpack: press the MIDDLE mouse button on it (note 6, run 042316).
set "ALTA_ITEM_LOCK_SOUND=1"
REM The row "Put something in >" of the shop-like list window (runs 043726, 045114): the game's own loot window does not need it.
set "ALTA_LOOT_DRAG=0"
set "ALTA_LOOT_DRAG_SOUND=1"
REM After a death a coffin lies where you fell, with the game's window LOST GEAR, its button, a mark for each one on map and
REM compass, and "/lostgear abandon" (note 7, runs 050646, 051044, 051334, 051745, 052522).
set "ALTA_COFFIN_WINDOW=1"
set "ALTA_COFFIN_MODEL=1"
set "ALTA_COFFIN_PROMPT=1"
set "ALTA_COFFIN_MARKS=1"
set "ALTA_COFFIN_SOUNDS=1"
set "ALTA_COFFIN_ABANDON=1"
REM The covered map: a region opens 16 to 30 m inside it and not on the first step, and "/explored" can cover land again
REM (note 8, runs 050820, 051636, 051957, 052237).
set "ALTA_MAP_FOG=deep,shorter,anew,empty"
REM Seedlings: F reaches the one you look at, a harvested one says so in the red line, a dust puff at the harvest (note 9, runs
REM 050927, 051514, 052704). Off: claim (on your ranch a seedling is then gone for 24 to 48 hours).
set "ALTA_SEEDLING=aim,told,claim"
set "ALTA_SEEDLING_SOUND=1"
set "ALTA_SEEDLING_LEAVES=burst"
rem What was harvested goes from the picture and comes back when it has grown back (SEEN 25 December, needs data\plant_grids.json)
set "ALTA_PLANT_GONE=seedling,pick,tree,rock"
REM Animal voices that end by themselves: a deer's or fox's alert call, the wolf's bark before a bite, a horse that sounds like a
REM horse, a voice for the big bear's death (note 10, runs 055604, 055800, 055959: sent, the game did not complain, nobody heard them).
REM Calm animals call through ALTA_ANIMAL_VOICE_OWN in playtest_switches.bat; the word loop stays off (a dead animal kept its idle voice, run 062922).
set "ALTA_ANIMAL_VOICE=alert,attack,kin"
REM The game's sounds for a hit, a head hit and a kill (note 11, runs 060055, 061026: sent, not heard). If a hit sounds twice,
REM make it =kill,quiet,assist.
set "ALTA_HEADSHOT_SOUND=all"
REM A dead animal falls away from the shot (runs 060754, 063517), up to three bodies lie longer than three minutes (062015), what
REM does not fit when skinning lies in a sack at your feet (062646), and the bear is the one of the land's danger (063153: a
REM tier 4 bear takes 133 with one strike). Off: ALTA_CARCASS_FALL=run or =1 (the body glides on; only a person can judge it).
set "ALTA_CARCASS_FALL=side"
set "ALTA_CARCASS_STAYS=1"
set "ALTA_CARCASS_SACK=1"
set "ALTA_BEAR_TIERS=1"
REM The eight garments that were never drawn, the sleeves in first person, and pictures for 17 black tiles (note 13, runs 065634, 065917).
set "ALTA_CLOTHING_MESHES=arms"
set "ALTA_CLOTHING_PICTURES=1"
REM A crafted tent is carried folded: U, Tent, Show, F puts it up, P folds it; only one; it is saved. Its mailbox opens the mail
REM (note 14, runs 065508, 071008, 071931).
set "ALTA_TENT=1"
set "ALTA_TENT_MAILBOX=1"
REM Bandaging: you walk slowly for its 3 seconds, both hands wrap the wrist, the gun is put away and comes back, a carried log is
REM dropped, food heals over time, bleeding can be stopped (note 15, runs 064810, 065220, 070031, 070620, 070243).
set "ALTA_MEDICAL=regen,hold,carry,slow,arms,sounds,bleed"
REM Doors stand in the doorways of settlements; F opens and shuts them, the leaf turns, enemies hear it (note 16, runs 073509,
REM 074214, 074818). A shut door stops your body (_COLLIDES; not a saloon's swing doors, F does not open those), its button has a
REM name and with it "[F] Open" (_NAME), and F works anywhere on the leaf (_AIM). Shots stop at a shut door
REM (_SHOTS, not seen yet). Off: ALTA_DOOR_SOLID=1 (rubber-bands; _COLLIDES is the game's own way).
set "ALTA_DOORS=1"
set "ALTA_DOOR_SWING=1"
set "ALTA_DOOR_SOUNDS=1"
set "ALTA_DOOR_NOISE=1"
set "ALTA_DOOR_COLLIDES=1"
set "ALTA_DOOR_NAME=1"
set "ALTA_DOOR_AIM=1"
REM A stronghold's chest counts its guards down in the red line and says when it is unlocked (runs 073650, 074630); an opened
REM chest loses its fireflies and hum (074929); the unlock sound; the chest is sent from 100 m so its hum can be heard sooner.
set "ALTA_TREASURE_COUNT=1"
set "ALTA_TREASURE_QUIET=now"
set "ALTA_TREASURE_ALERT=1"
set "ALTA_TREASURE_FIRST=1"
REM The player's bug list of 25 December (project-status\README.md, "Immediate bugs"). Checked offline, NOT YET SEEN in the game.
REM Any line can be taken out alone (or =0): then that part is as it was before.
REM The game's own walking pace; 600 was a guess of the server.
set "ALTA_WALK_SPEED=425"
REM Trees stay drawn while you run, a felled one falls and goes, the axe reaches as far as it looks.
set "ALTA_TREES=steady,fall,reach"
REM Trees, rocks and house walls stop shots, arrows and thrown things, yours and the bandits'; so does a shut door.
set "ALTA_COVER=1"
set "ALTA_DOOR_SHOTS=1"
REM A shot at a boar's trunk is no head hit any more.
set "ALTA_HEAD_FAIR=1"
REM The bow is heard when it is drawn.
set "ALTA_BOW_SOUND=1"
REM The body stands still while you do: its shadow is seen in first person too.
set "ALTA_POSE=1"
REM Lying wounded or dead you are not put back to where you fell, which started the fall again.
set "ALTA_DOWNED_QUIET=1"
REM A weapon in the hand can be put away into the backpack.
set "ALTA_WEAPON_OFF=1"
REM The bar while something is crafted, in its slot of the window, with the cross that stops it.
set "ALTA_CRAFT_BAR=1"
