REM Swarm 18, 29 December 2026: the owner's notes 66 to 79 and rows A to K of the play of 28 December. run_server.bat uses this file last of all.
REM Most fixes need no line here: they are in the code. A line here is something NEW that goes to the game, and an unknown form can close it.
REM Every line that is ON was in a game on 29 December 2026 and the game stayed open (runs respond-20261229-025928, -030147, -030408 in logs\).
REM If the game closes by itself, put REM in front of the lines below, the mail and the backpack first.

REM === ON: seen in a picture of the game ===
REM --- Note 75: what a letter holds as a coloured tile, with the game's Take All. SEEN with /mail take; the click, right click and drag are not
REM     tried. Needs ALTA_MAIL_WINDOW=tiles.
set "ALTA_MAIL_CONTAINER=1"
REM --- Row D: the Large Backpack is used by a right click, 30 places become 42. In place of the line in swarm13_switches.bat.
REM     SEEN: 42 empty places. Not tried: things past the thirtieth place, and a rejoin with 42.
set "ALTA_USE_ITEMS=backpack,chests,mods,map,lore,climb"
REM --- Note 78: a recipe scroll has the name of what it teaches. SEEN in the notice when it is picked up; under the mouse not tried.
set "ALTA_SCROLL_NAMES=1,item"
REM --- Note 78: the game's own sound when a recipe is learned. Sent, not heard: the run had no sound.
set "ALTA_LEARN_SOUND=1"
REM --- Note 79: a log sled shows its F button from where its F is heard, 3.55 m. SEEN on the small sled; F pulls it and lets go of it.
set "ALTA_SLED_BUTTON=1"
REM --- Horse Tack can be put up on the ranch. SEEN standing, with the ranch rules off for the run.
set "ALTA_HORSE_TACK=1"
REM --- Notes 38 and 67: the axe and the pickaxe swing at full speed and all the way. SEEN with the axe, three times. If the arms look wrong to
REM     you, put REM here.
set "ALTA_SWING_SPEED=1"

REM --- What lies on the ground lay in the air or in the floor until you were 25 m from it: the ground of the whole map to the metre
REM     (data\ground_1m_*.bin). MEASURED in your game of 29 December, 03:14: on open land your feet were 0 cm off it in nine of nine places,
REM     and up to 42 cm off the old one. The first start after this takes about 12 s longer, once.
set "ALTA_FINE_GROUND=1"
REM --- Build Mode in the ranch window is grey without a ranch, and away from it, with the game's own reason.
set "ALTA_BUILD_NEEDS_RANCH=1"

REM === OFF: tried in a game and NOT good ===
REM --- Note 79: a log sled that stands stops the body. The game stayed open, but the body walked over the small sled all the same.
REM set "ALTA_SLED_SOLID=1"

REM === OFF: the game stayed open, but it was not seen in a picture ===
REM --- Note 70: the button at a bed says Claim Bed or Sleep, the game's own words. Needs ALTA_PROMPTS=1. The server put the button there.
REM set "ALTA_BED_PROMPT=1"

REM === OFF: never in a game yet ===
REM --- Row G: a logout tells the game to leave by itself, so that it does not say connection lost. One of the two, never both.
REM set "ALTA_LOGOUT_GOODBYE=1"
REM set "ALTA_LOGOUT_GOODBYE=menu"
REM --- Note 78, another form of the scroll's name.
REM set "ALTA_SCROLL_NAMES=info"

REM === OFF: guesses at a cause, to be tried one by one ===
REM --- Note 66, the shadow of the own body jitters while he stands still (the owner saw it again on 29 December). One at a time.
REM set "ALTA_BODY_WHOLE=1"
REM set "ALTA_ANIM_LISTED=1"
REM set "ALTA_POSE_REST=0.2"
REM --- Row A, the line (Backpack bug) in the game's log. Only if ALTA_CARRIED_CHANGED turns out to bring it.
REM set "ALTA_CONTAINER_ALONG=1"

REM === ON without a line: here only to take it back ===
REM --- Note 76: a shot meets an animal's own hit places of the game and no longer a row of balls.
REM set "ALTA_ANIMAL_HITS=0"
