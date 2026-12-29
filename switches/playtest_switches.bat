REM The owner's playtest of 26 December 2026: 22 notes and four wishes. run_server.bat uses this file, last of all; the older set ("old tests\run_everything.bat") does not.
REM NOTHING HERE WAS IN THE GAME YET, only in offline tests. The owner, 26 December: "Switch everything on by default". Put REM in front of a line
REM to leave that part out.

REM --- FIRST TO TRY WITHOUT, if the game closes at a shop: these two send the shop's list in a form the game was never sent
REM     (the pictures of the goods; the groups with the gold LIMITED TIME ONLY frame)
set "ALTA_SHOP_ICONS=1"
set "ALTA_SHOP_GROUPS=1"
REM --- Shop: the game's window with the backpack beside it, only goods to buy; what you sell goes from the backpack
set "ALTA_SHOP_WINDOW=sell"
set "ALTA_SHOP_WINDOW_ROWS=14"
set "ALTA_SHOP_CLEAN=1"
REM --- Dead men: F at the body, no sack; emptied, it goes
set "ALTA_BODY_LOOT=1"
REM --- Wood: chips and leaves, the chopped log falls, lies on the slope and breaks into pieces
set "ALTA_CHIPS=tree,rock,leaves"
set "ALTA_TREE_KIND=1"
set "ALTA_LOG_FALL=1"
set "ALTA_LOG_SPLIT=1"
REM --- Finds lie on the real ground and do not come before your eyes; 2288 more trees, stones and plants are known; recipes have a picture
set "ALTA_BEACH=24"
set "ALTA_GROUND_FINDS=1"
set "ALTA_PLACES_MORE=1"
set "ALTA_SCROLL_ICONS=1"
REM --- Tab and Escape shut the windows also when the chat had the keyboard
set "ALTA_ESC_CHAT=1"
REM --- A thrown spear flies and lies there as a spear, on the real ground; the Outlanders' arrows are on the string before they fly
set "ALTA_THROW=mesh,fx,arm"
set "ALTA_TRUE_GROUND=1"
set "ALTA_OUTLANDER_ARROWS=fly,hold,thud"
REM --- Bandits do not stand in a wreck's walls and do not shoot or see through walls
set "ALTA_PLACE_WALLS=1"
REM --- Animals near you as often as the game makes them
set "ALTA_ANIMALS_NEAR=1"
REM --- More of the large ones when you run, ride or stay in one place, and as many hunters among them as in the game
set "ALTA_ANIMALS_FULL=1"
REM --- Ancient trees on any day, one by the way now and then; rare animals among the hunters on the night of the ancient trees
set "ALTA_LONE_ANCIENT=1"
set "ALTA_GROVE_RARES=1"
REM --- A door that turns softly; a fallen body whose fall does not begin again; blood and a jerk where an axe lands
set "ALTA_DOOR_SWING=smooth"
set "ALTA_DOWNED_STILL=1"
set "ALTA_BLOW_SHOWS=1"
REM === The owner's notes 23 to 31 of the afternoon of 26 December 2026.
REM --- If the game closes: these three send a new form. Put REM in front of them one by one, in this order
REM     (the item menu in the backpack; the job's place; the trail of arrows)
set "ALTA_ITEM_MENU=1"
set "ALTA_JOB_PLACE=1"
set "ALTA_ARROW_TRAIL=1"
REM --- The bar while eating, healing and using something; hints go when they are of no use any more
set "ALTA_USE_BAR=eat,heal,use"
set "ALTA_HINT_RULES=carcass,ends,short,dark"
REM --- A tree falls evenly; a swing plays to its end whatever it meets
set "ALTA_TREE_SMOOTH=1"
REM     (since the evening of 26 December also at every tree and trunk you cut, with dust where a pickaxe strikes, and the quick melee moves the arms)
REM     If the arms vanish or the game closes: take ,bash out first, then ,dust; then ,ring in the line below
set "ALTA_SWING_WHOLE=world,run,sound,wood,late,dust,weak,bash"
REM --- The axe comes from above at a log, a stump and a felled trunk, and chops into the ring of a tree that stands
set "ALTA_SWING_CHOP=vertical,ring"
REM --- A running job stands at the right as the game's own job line, no longer headed Tutorial
set "ALTA_JOB_WINDOW=real,track"
set "ALTA_HUD_BOXES=mission,left"

REM --- The sign to write on has its picture; a recipe scroll says its name (new form: if the game closes when you get a scroll, put REM in front of the last line)
set "ALTA_SIGN_ICON=1"
set "ALTA_SCROLL_NAMES=1"
REM --- Calm animals call: beside wolf, bear, fox, bison and the like now also birds, bats, rabbits and raccoons, silent when they flee or die
set "ALTA_ANIMAL_VOICE_OWN=gone,birds,small"
REM --- The button Summary in the Challenges window (L) and the Company window (J): the server's record follows what the window chose.
REM     If the game closes at L, J or a click in one of them: put REM in front of this one
set "ALTA_CHALLENGE_SUMMARY=follow"
REM --- The notch in the trunk while you chop. A new form: if the game closes at the first chop, put REM in front of it
set "ALTA_TREE_NOTCH=1"
REM --- The walls of every kind of place (needs data/place_ground.json; without it only: nobody stands shut in between walls), and fences stop bandits' shots
set "ALTA_PLACE_GROUND=1"
REM === Found in the log of the evening of 26 December 2026 (run 203120). The word dark of ALTA_HINT_RULES above: no line behind the black screen of the join
REM --- A bandit's blow is heard to land; the Weapons challenges have the text under each goal again (they were 5202 bits over the limit)
set "ALTA_BLOW_HEARD=1"
set "ALTA_CHALLENGE_LIST_MOST=70000"
REM --- Who falls in the middle of a swing does not go on swinging: no blow, no cry, no swish, no punch of the empty hand
set "ALTA_DOWNED_HANDS=1"
