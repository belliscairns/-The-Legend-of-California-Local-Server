REM Swarm 17, 28 December 2026: the fixes for the owner's notes 1, 21 and 32 to 65. run_server.bat uses it before swarm18_switches.bat.
REM Most fixes need no line here: they are in the code. A line here is something NEW that goes to the game, and an unknown form can close it.
REM Every line that is ON was in a hidden game on 28 December 2026 and the game stayed open (runs respond-20261228-0435 to -0509 in logs\).
REM If the game closes by itself, or something looks old or flickers, put REM in front of the lines below, the first group first.

REM === FIRST TO TRY WITHOUT: less in every message (the owner, 27 December: "changed since last time is super important") ===
REM SEEN in three hidden runs with a full backpack (beach with a rejoin, a stronghold with 24 men, a town with a death): the game stayed open,
REM windows opened and closed, the backpack was right. NOT tried: dragging with the mouse. If a carried or worn thing flickers or shows an old
REM state, take out ALTA_CHANGES_ONLY first, then ALTA_CARRIED_CHANGED.
REM     only the scripts that changed go out, the others stay as the game has them (a whole update every 20 to 30 s)
set "ALTA_CHANGES_ONLY=1"
REM     the backpack, what is in it and the doll stay out of the body's message when the game has them already
set "ALTA_CARRIED_CHANGED=1"
REM     the list of announced numbers goes only with a message that has script data; a helper that stands still is not dated anew
set "ALTA_NUMBERS_ONCE=1"
set "ALTA_OWN_STILL=1"
REM     health that comes back is told 4 times a second, not 30
set "ALTA_HEAL_EVERY=0.25"
REM     what does not fit waits its turn and is not refused: three messages' room, things that stand still take none once the game has them
set "ALTA_ROOM_WAITS=1"
REM     29 December: a place fills three to five times as fast, two new things a message in place of one every other message (put REM here for before).
REM     SEEN in a hidden game, run respond-20261229-002839: people and chests there after 0.6 to 1.05 s where it took 2.2 to 5.5 s.
set "ALTA_FILL_FAST=1"

REM === ON: seen in a hidden game ===
REM --- Notes 32, 33 and 47: everything the server says in the middle of the screen is a small line under the compass. Needs ALTA_RED_LINE=own.
REM     SEEN: "INVENTORY FULL" as the small red line, no banner in the middle.
set "ALTA_SMALL_LINES=1"
REM --- Note 57: the tent's canvas stops you on three sides, you go in at the open front. SEEN: walking into it stops the body.
set "ALTA_TENT_SOLID=1"
REM --- Note 45: the arrow stays on the bow while it is in the hand. Needs ALTA_BOW_DRAW=1 and ALTA_BOW_ARMS=1. SEEN at rest and after a shot.
set "ALTA_BOW_ARROW=1"
REM --- Notes 40 and 48: things whose own picture is the word TEST or another gun show a fitting one of the game's own;
REM     weapon mods in the window of a box get the game's coloured background. SEEN: a box of 18 mods opens and the game stays open;
REM     whether the backgrounds have their colours is for the owner to judge.
set "ALTA_ITEM_PICTURES=1"
set "ALTA_MOD_TILES=1"
REM --- Note 43: Salvador Rojas sits on his wagon and no longer in the air. Needs ALTA_WANDERERS=1 and ALTA_WANDERERS_LOOKS=1. SEEN.
set "ALTA_WANDERERS_WAGON=1"

REM --- Note 63: the job's card on the map no longer says Outpost below its name. SEEN (run -050546): with a job taken the map opens, the
REM     job's mark is on it and the game stays open. The words on the card show only under the mouse: for the owner to judge.
set "ALTA_MAP_CARDS=job"

REM === OFF: tried in a hidden game and NOT good ===
REM --- Notes 38 and 67, the arms swing the axe and the pickaxe at full speed; without it they run at a hundredth of it and seem to stop.
REM     In run respond-20261228-043751 the game stayed open and the swing IS drawn. "Arms and tool gone" was pictures 0.3 s apart that fell
REM     where the game's own swing has the hands out of the view. How it looks is for the owner to judge.
REM set "ALTA_SWING_SPEED=1"
REM --- Note 37, the explosion of dynamite. burst = only an effect where it goes off: the game stayed open (run -045756), but nothing in the
REM     log says an explosion was shown. real = the game's own stick with sparks, hiss and explosion: not tried.
REM set "ALTA_DYNAMITE=burst"
REM set "ALTA_DYNAMITE=real"

REM === OFF: in a hidden game the game stayed open, but how it looks was not judged ===
REM --- Hints stay only as long as it takes to read them (2.5 to 6 s). Needs ALTA_SMALL_LINES=1. Runs -050409 and -050546.
REM set "ALTA_LINE_TIMES=1"
REM --- Note 21, a second try: kneel still while bleeding out. Works against ALTA_DOWNED_STILL. Needs ALTA_POSE=1 and ALTA_DOWNED=1.
REM     Run -050749 against -050915: the body kneels in both, with this line it moves less from picture to picture.
REM set "ALTA_DOWNED_REST=1"
REM --- Note 39, fishing: the arms wind up, throw, reel and hold up the catch (arms). Run -050205: a cast, a bite and reeling, the game
REM     stayed open; the throw itself was not in a picture. The same with the line to the bobber (arms,line): not tried.
REM set "ALTA_FISHING_CAST=arms"
REM set "ALTA_FISHING_CAST=arms,line"

REM === OFF: never in a game yet, each needs a hidden run of its own before its REM is taken away ===
REM --- Note 63, the other half: the black market's card on the map (ALTA_MAP_CARDS=1 = job and market). No black market was known in a run.
REM set "ALTA_MAP_CARDS=1"
REM --- A part of a stack (Shift) also goes in or out of a chest when the messages have no room for one thing more.
REM set "ALTA_LOOT_SPLIT=1"
REM --- Accept with a job running: the game's own question, Yes or No, over the JOBS window.
REM set "ALTA_JOB_ASK=1"
REM --- Note 43, more: the vendor's wagon stops the player like a wall (in place of the line above).
REM set "ALTA_WANDERERS_WAGON=solid"
