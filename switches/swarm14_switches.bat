REM The features of swarm 14 (25 December 2026): the game's own windows in place of our list pages. Most of it was only in offline
REM tests. run_server.bat uses this file, after swarm13_switches.bat; the older set ("old tests\run_everything.bat") does not. Put REM in front of a line to leave
REM that part out. The first half is rules, or is shown with forms the game has already been seen to take. The second half sends the game
REM something new: each of its lines has REM, and needs a hidden run of its own first. The order and the steps of those runs are in
REM project-status\swarm-findings\swarm14-2026-12-25\README.md

REM --- Things keep their wear, quality and mods inside boxes and saddlebags; things dropped side by side go into one sack
set "ALTA_BOX_WEAR=1"
set "ALTA_DROP_JOIN=1"
REM --- Shops: what you get is said in the row's name; the last ten sales can be had back; a purchase can be given back for half an hour
set "ALTA_SHOP_WORDS=1"
set "ALTA_SHOP_BUYBACK=1"
set "ALTA_SHOP_SELLBACK=1"
REM --- F at a station: a list of its recipes; at a Weapon Modification Table the mods for the gun in your hand
set "ALTA_STATION_PAGE=1"
set "ALTA_MOD_PAGE=1"
REM --- Holding F counts as in the game, a tap still works; F gets off the horse; F held at your bed for 2 seconds: you sleep
set "ALTA_HOLD_COUNTS=1"
set "ALTA_RIDE_F=1"
set "ALTA_SLEEP_HOLD=1"
REM --- R held: choose the ammunition with the mouse wheel. /view looks over your own shoulder
set "ALTA_AMMO_KEY=1"
set "ALTA_VIEW=1"
REM --- The stagecoach: click a town on the map. The mine: materials go into its stockpile bit by bit
set "ALTA_COACH_MAP=click"
set "ALTA_MINE_STOCKPILE=1"

REM 26 December: the owner said "Switch everything on by default". So lines below without REM are on also where a heading says NOT YET or the owner's choice.
REM === Windows that were OPENED in the game in a hidden run each (26 December 2026, plans W1 to W4, W6, W7): no crash, no error of the server.
REM Not yet all of them on together, and nobody has clicked in them yet.
REM F at a storage box; Z at your horse or mule; F at a campfire or workbench; J; U
set "ALTA_BOX_PANEL=1"
set "ALTA_BAGS_PANEL=1"
set "ALTA_STATION_WINDOW=1"
set "ALTA_COMPANY_WINDOW=1"
set "ALTA_RANCH_PANEL=1"

REM === The owner's choice
REM A mount gets its name only from bond level 2 on, and only once, as in the game:
set "ALTA_HORSE_NAMING=rule"

REM === NOT YET: these send the game something it has never been sent, which can close it. One at a time, in this order.
set "ALTA_TUTORIAL_SETTING=1"
REM set "ALTA_BIRD_FEATHERS=1"
REM set "ALTA_SCHOOLS=splash"
REM set "ALTA_REST_SIGN=bedroll"
REM set "ALTA_SLEEP_DARK=1"
REM set "ALTA_SLEEP_SOUND=1"
REM set "ALTA_MAP_LAND=hatch"
set "ALTA_WORLD_PLAQUE=count,bare,caches"
REM The next one was opened (W5, no crash), but the small pictures of the goods were black; unclear why:
REM set "ALTA_SHOP_WINDOW=sell"
REM The titles of J and L (plan W25). Without them the head of both windows is empty:
set "ALTA_COMPANY_WINDOW_TITLE=1"
set "ALTA_CHALLENGE_WINDOW=title"
REM F at a job board: the game's own JOBS window with the map beside it, as in the real game (26 December, never in a game). Both lines together:
set "ALTA_JOB_BOARDS=1"
set "ALTA_JOB_WINDOW=real"
set "ALTA_SALVAGE_WINDOW=1"
set "ALTA_STABLE_PANEL=frame"
REM set "ALTA_FISHING_BARS=quiet"
REM set "ALTA_GHOST=own"
REM set "ALTA_COMFORT_NUMBER=1"
REM set "ALTA_CAVE=1"
REM Only after ALTA_EMOTES=wheel was seen to work:
REM set "ALTA_AMMO_WHEEL=1"
