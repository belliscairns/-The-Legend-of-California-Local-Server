"""The taken job on the game's own HUD: the line under the compass with the job's title (23 December 2026).

  ALTA_JOB_WINDOW=hud        TRY ALONE, 1st: script 1405 (DR_HUD_TrackingList) on the player's body, with nothing in it
  ALTA_JOB_WINDOW=entity     TRY ALONE, 2nd: the job you took is a thing in the world; nobody names it, nothing is drawn
  ALTA_JOB_WINDOW=track      both, and the body's script names the job: the HUD shows its title. "1" means the same
  ALTA_JOB_WINDOW=count      track, and the job also says how many of whom (script 1426) and its tier. Nothing draws them yet
  ALTA_JOB_WINDOW=progress   track, and the title ends in "(2/6)". OURS: the game's own counter needs a form that is not read
  ALTA_JOB_WINDOW=window     the job giver's own window, the frame titled JOBS and nothing in it. F at a job board (job_board.py),
                             or /job window, opens it; X, Escape, walking away or /job close closes it. Nothing of it is on
                             the body before it opens and after it closes (25 December: before, 2 to 11 scripts were, from the join on)
  ALTA_JOB_WINDOW=card       window, and inside it the game's job panel: the offered jobs as things, the list (one group for
                             each tier, one row for each job) and the card of the chosen job (title, text). A click on a row
                             chooses it. The Accept button is drawn but only tells how to take the job in the chat
  ALTA_JOB_WINDOW=accept     card, and the Accept button takes the chosen job (jobs.py) and closes the window
  ALTA_JOB_WINDOW=objective  with entity, track or card: a job's thing also says its objective as the game's own record
                             ("Animals Eliminated", 0, 10). The HUD line and the card draw their counter row from it
  ALTA_JOB_WINDOW=bits       with window, card, accept: also the bits of the widgets, of the calls and of the "for each"
                             states are set, as a real server has them. Default: only conditions and links, the SEEN way
  ALTA_JOB_WINDOW=note       with window, card, accept: also the two "which scripts did I start" notes (state 4 of 2607, state 6
                             of 4624). A GUESS, off by itself since 25 December: the shop window, which the owner plays, has the
                             same two states and sends no such note. (`nonote`, the word from before, still takes them out)
  THE LOOK OF THE REAL WINDOW (26 December 2026, after the owner's pictures of the real game). Each needs card or accept:
  ALTA_JOB_WINDOW=icons      the picture in front of each job (paw, bandit) and the job's tier, from which the game takes the colour
  ALTA_JOB_WINDOW=place      where each job is: the distance on its row, and the sign of a night job
  ALTA_JOB_WINDOW=tiles      what it pays as the game's tiles: company and individual. The text then is the job's own words only
  ALTA_JOB_WINDOW=map        the map opens beside the window (needs ALTA_MAP), and the chosen job's region is marked on it
  ALTA_JOB_WINDOW=real       accept, objective, icons, place, tiles and map together. See "THE REAL LOOK" below
Words can be joined with commas. Off (the default): nothing here is sent and the server's bytes are the same as before.
It only does something together with ALTA_JOBS=1 (ds/world/jobs.py has the jobs). SEEN in a game: hud alone, no crash
(run 093131). Everything else was in no game yet. The window is described at "THE WINDOW" below.

The note: project-status/swarm-findings/on-screen-2026-12-23/job-board.md.

READ, in emulator_out/swarm4/game-side/reader/out (the game's own scripts, printed):
  DR_HUD_TrackingList.txt   script 1405. Variable v4 TrackedJob, member 1 when Simulated. Its part RootScript_Client_TrackJob
                            ("Predicting Client Only": the game runs it by itself) draws the widget WBP_JournalTracking with
                            `Title: ^TrackedJob.ITask.Title` while TrackedJob is set (states 0 and 2).
  DR_PlayerBody_HUD.txt     state 11: the HUD script makes 1405 on the player's own body. State 46 gives the place the line
                            hangs in ("Objectives"); the server sends that handle already (links.py, 279: 8 -> 46).
  DR_Component_Task.txt     script 1377 gives ITask. State 6 (bit 3, under state 0, bit 0): `Title: TaskTitle`. TaskTitle is v7,
                            a String, member 5 when Remote. SelectedTier is v11, member 6.
  DR_Component_Task_Kill.txt  script 1426: v3 SelectedAgentType member 0, v4 SelectedKillCount member 1 when Remote; states 0,
                            1, 2 have bits 0, 1, 2.
  DR_JobBoard_Eliminate_Subzone.txt  script 1563, the root script of a job; it makes 1377 and 1426 on itself (states 2, 3).
  all_DCR.txt               DCR_JobBoard_Bounty_Subzone (Guid e5c85d80...) and DCR_JobBoard_Hunting_All (8d5d6ced...).
  index.tsv                 the numbers of the tiers (178, 107, 227, 344) and of the kinds of target.
MEASURED (data/script_state.json, checked at every join by kinds_fit before anything is sent): 1405 has 2 members when
  Simulated, member 1 is 4 bytes like the map window's "which thing is the map" (script 611 member 5); 1377 has 8 members when
  Remote, member 5 is a String; 1426 has 2, member 1 is a number.
SEEN before, and all this uses: a body script that names a thing (the map, run 215032); a thing by its recipe's Guid with
  component scripts that hand out an interface (bandits and their health, run 003449); a String the server announced itself
  (run 184311); a part of a body script that only the game runs draws a list (the crafting window, run 013116).
INFERRED, so a run has to show it:
  * bits 0 and 3 of 1377 are enough for another script to read ITask.Title. (For the health script the "tells the others"
    bits alone were enough, SEEN; the other eight bits of 1377 are not read and stay 0, so ITier is not handed out.)
  * the game keeps TrackedJob as sent, although it steps the body's scripts itself (the map window's variable is kept, SEEN).
  * the HUD line asks the job for its area and its camp too (`Highlight`); a job without them is taken for "nothing".
  * the line finds its parent, Self().IHUD.WIdgetHandles.Objectives. The handle is sent (links.py), but script 279 goes out
    with bit 60 alone: its state [42] that hands ITF_IHUD out (bit 73) and [46] "Objectives" (bit 74) are left to the game,
    which runs the body's scripts itself. No widget that hangs in "Objectives" was SEEN yet (tip_widget.py leans on the same).
  * script 1426 (`count` only) is sent with its bit 1, an Invoke State on a stat manager the job does not have.
Added by the reviewer (23 December 2026): the job is named only after the game was really SENT the thing with its script
  data (producer._shown and _data_frame), not after a fixed second: a thing can wait for room in a message (producer._fit).
OURS: animal jobs of every kind use the recipe DCR_JobBoard_Hunting_All and bandit jobs DCR_JobBoard_Bounty_Subzone, because
  only these two have a number in the game's dictionary. The title is ours anyway (jobs.py fills the game's own texts in).

The order matters and is kept here: the job is put in the world first, named a second after the game was sent it, and when
it ends it is first un-named and taken out a second after that. A text gets a number of 12500 to 12549 and keeps it for this run of the server;
it is announced only while a job in the world uses it (a text costs its letters in every message).

THE WINDOW (window, card, accept). How the real game does it, READ in reader/out/DR_Component_JobGiver.txt and DR_Lib_Jobs.txt:
  * the board carries script 2607. Its state 4, a "For Each Target State" over the players who pressed F, runs the part
    4624 ON THE PLAYER. That part draws the frame WBP_StandardPanel with the title Text("GameUI","PanelHeader.Jobs")
    (state 4) while the HUD's list of open windows holds STUI_EJobs (1869; condition 0, bit 1), and calls the procedure
    UI_GetJobsInterface of the library entity (state 6).
  * the procedure is the part 3988 of DR_Lib_Jobs. It runs on the player too (its Self() is the requester, the one who is
    shown the map). It draws WBP_JobPanel_Main (state 3) with the chosen job's title and text, one WBP_JobPanel_JobGroup for
    each tier (state 8, part 4257) and in it one WBP_JobPanel_JobListing for each job (part 2792): icon, title, distance.
    A click on a row sets SelectedJob (action 3 of 2792); the button is the event ClickedAccept of state 3.
  * the rewards are a part that only the game runs (state 12): it reads the job's reward lists by itself.
REPAIRED on 25 December (offline; note: swarm 14, worker 5), each measured against the shop window (shop_window.py), which is built
the same way (keeper's script 2392, its part 4204, the library's procedure 3800) and is PLAYED by the owner:
  * the parts are on the body only while the window is open (with_parts), with numbers of their own, and only the groups and rows
    that show something;
  * the panel (7 of 4624) hangs on "6.Data", that call on "5.Output", and the panel's widget (3 of 3988) on "0.Data". A named link of
    a state with several bits is its SECOND bit (shop_window.py, ALTA_SHOP_WINDOW_BITS=data, set in the start file). None of the three
    was sent, so `card` would most likely have shown an empty frame. Now bits 17 to 20 of 4624 and 4 and 5 of 3988 go with `card`.
    The shop shows only the two bits of a CALL (its 3800 hangs on "0.WhileActive" and has the first bit alone): the second bit of a
    "Procedure In" was in NO game. MEASURED over all printed scripts: such a state has 1 bit and one more for each "while" link its
    interface brings in (673 of 673), and here states 2 and 3 hang on that link. Bit 18 of 4624 also starts its state 8 (Net
    Controller Relevancy), which has no bit of its own;
  * no played-scripts notes (see `note`);
  * the instance numbers in the lists of copies have 32 bits above 255, not 16 (READ 146f1e930, by three readers: tip_widget.py,
    red_message.py, whose lines were SEEN with 1941);
  * (until 27 December) the window was all or nothing: a job that found no room opened the page of job_board.py. See "LITTLE ROOM";
  * walking away closes it; the pay stands in the card's text, because the game draws the tiles only from records that are not read;
  * Accept with a job running asks first, as the game does (state 14). See "ASKING".
What is sent here, and why it is not the real arrangement: script 2607 is put ON THE PLAYER'S BODY, as one more body script,
and "the board" of the window is the body itself. Then every part is started by a script of the same entity, and that link
is the one form the server writes already (SEEN: the money lines, purse.py; the mail window's frame, run 094149). The real
arrangement needs "started by a script of another entity": READ (dsread/148b0ad80.c: a 1, the entity in full, a 1, the
instance) but producer.encode_ds_payload does not write it, and that file is not mine. OURS, and the reason for a run.
The four parts have numbers in the game's dictionary and recorded layouts (MEASURED: 4624, 3988, 4257, 2792; the test
looks them up by producer.ds_asset_id of "<script>:<part>_Compiled").
The notes the states leave for the game (custom data):
  * state 4 of 2607 and state 6 of 4624, "which scripts did I start, on whom": READ, new decompile,
    emulator_out/ghidra/out/step6/jobswin/146f485c0.c (called by jobswin/146f17d90.c when the entity comes from a server):
    how many entities (small number, 14602e0b0); for each the entity as a difference from the one before, the first from
    the state's own entity (146f1e1b0); then for each instance a 1, the instance as a difference (146f1df60), one more bit
    (1 + a small number, or 0 = none); a 0 ends the entity. 22 functions read this form (11 kinds of state, twice).
    INFERRED: that "For Each Target" and "Invoke Procedure Entity State" are among the 11 (both keep the list
    PlayedScripts of the same kind, types_live.txt lines 2239 and 2308; which function belongs to which kind is not read).
  * state 8 of 3988, "for each tier": the asset form of the money lines (q1money/1472c86f0.c, SEEN run 145804).
  * state 1 of 4257, "for each job": the entity form (mailbox/1472c8480.c, READ, in no game yet).
INFERRED, so each step needs its run:
  window   that script 2607 does no harm on a body (no bit of it is set: its state 0 would make an "interactable" there);
           that the frame draws with condition bit 1 and link bit 0 alone, as the mail window's and the shop's did.
  card     that bits 4 and 5 are the two of "Procedure In" in that order; that the list under the Invoke State 6 of 3988
           runs without that state's bits (else: `bits`). (That a procedure's part is told like any other started part, and that
           a panel is hung into the frame by an "Override Widget Parent" state, is PLAYED: 3800 in the shop window.)
           that 1377 with bits 0 and 3 hands out Title and Description. The distance is wrong: the job's Position is not
           sent in this mode (the game reads 0,0,0). No tier colour: the bits of ITier are not read. No rewards and no
           objective row in the card: lists of records as "for each" values are not read.
  accept   that the click on the button comes as the event "ClickedAccept" of state 3 (READ; other windows' events
           came by their names, SEEN). With a job running the game would ask first (state 14): here the old one is given up.
  objective  a Text that is in none of the game's tables: FileId empty, StringKey the announced text (as mail_window.PlainText,
           in no game yet); that the game takes the record Criteria_Status from the server (tip_widget.py: no crash, the
           row was not drawn, run 093813).
THE REAL LOOK (26 December). `window` (run 20261226-004932) and `card` (005043) were SEEN: no crash, three rows, a click-able card, but
black squares for the pictures, 3,395 m on every row, a pale title and nothing under OBJECTIVES and REWARDS. The causes, all READ:
  icons      a row draws Job.ITask.Icon, which is 1377's TaskIcon (member 7): it was never sent. T_Job_Animal is 3439, T_Job_Bandit 2783 in
             the game's own dictionary. The colour is SelectedJob.ITier.Tier.DifficultyData.Color: 1377's SelectedTier (member 6).
             INFERRED: that ITier is given out without the bits of states [9] and [10], as 155's interface is (waymarks.py, SEEN).
  place      the distance is Dist(JobGiver, Job.ITask.Position). Position is an "in" value of the interface ITF_ITask (1398, record
             3410), not a variable: 0,0,0 without it, and 3,395 m was the way to the world's origin. It goes with 1377's creation
             data, by the interface's number (the form of the crafting window, SEEN there); RequireNighttime goes the same way. The other
             values of the recipe's own ITask (its texts, its icons) are then not there: only the real server's side reads them.
             SEEN 26 December (run 135852): no crash, but 4,782 m on every row, the way to 0,0,0 again. Cause (READ 148b0aee0, 148ee8750,
             149e939e0): the game asks only for the members that some script reads on the player's side, not for all 12. That list is in
             the scripts' own files (InterfaceRefMap_ClientRead, all 3,121 compiled parts read): for ITask 0, 1, 6, 8, 9, 10. So
             Position is its question 4, and written as number 9 it is never reached. ALTA_JOB_PLACE=1 counts as the game does.
             The crafting window's one value was right by itself: its list is member 0 alone.
  objective  the counter row is the part 4333, one for each record of the job's status (state 11). Its list of copies is the form of
             the red line (red_message.record_copies, SEEN), its record the one of tip_widget.py (SEEN drawing "Loot Debris").
  tiles      a part that the game runs itself (state 12) reads 1377's Rewards_Party (item stacks, each a real thing) and
             Rewards_Personal (bare recipes). The things are made as those of the loot window (Bag._entity, SEEN), 0.6 s before a job
             names them. What has no number in the dictionary has no tile and stays in the text.
  map        the real game opens the player's own map window (4624 state 2, ShowMap). Here panels.py shows it beside this one. The region is
             drawn by 1562 (DR_Component_Task_Subzone, RegionId) with 137 and 159, as the coloured regions of map_places.py are (SEEN,
             3711). Only the chosen job names the player as its viewer (READ: state 4 of 3988, AddViewers).
None of these five was in a game yet.
LITTLE ROOM (27 December 2026; the owner: "jobs using buy menu wrong menu completely"). MEASURED, run 20261226-232043: "the page instead:
there is no room in the messages", and then the shop's window came up with the jobs as its goods. The game's own window is the only one that
opens now. READ (4624 state 4, 3988 states 2 and 8): the frame JOBS stands whatever the list holds, and with no job the panel is empty. So,
OURS: with too little room it opens without the map, then without the counter rows, then without the tiles, then with fewer jobs (the
highest tier first), and the jobs that are left out are added while it is open, as soon as there is room. When not one thing of it has
room for SHORT seconds a red line says so and nothing opens. No job today: the frame with nothing in it (SEEN, run 004932) and a red line.
F again while it is on its way changes nothing, and right after it was closed it opens once more: never the shop's window then either (test).
ASKING.
  ALTA_JOB_ASK=1   Accept with a job running brings the game's own question over the window, Yes or No (ask_window.py). NEVER SENT.
READ, 3988 states 13 and 14: the words "DR_Lib_Jobs.CancelCurrentJobDialog.Message", "DR_Lib_Jobs.Dialog.Yes" and "...No". Without it,
OURS: a red line, and a second click on Accept within SURE seconds gives the old job up.
NOT BUILT: the job manager (script 1624 on a party
entity: "is this the job you have" is always no), the board entity with 2607 on it."""
from __future__ import annotations

import itertools
import logging
import os

from .. import switches

log = logging.getLogger("ds.job_window")

SWITCH = "ALTA_JOB_WINDOW"
WORDS = ("hud", "entity", "track", "count", "progress", "window", "card", "accept", "objective", "bits", "note", "nonote",
         "icons", "place", "tiles", "map", "real")
REAL = ("accept", "objective", "icons", "place", "tiles", "map")          # what "real" stands for
WINDOW_STEPS = ("window", "card", "accept")              # each holds the ones before it
OFF, ON = ("", "0", "off", "no", "false"), ("1", "on", "yes", "true")
TRACKER, TRACKER_MEMBERS, TRACKED_JOB = 1405, 2, 1       # DR_HUD_TrackingList, Simulated; TrackedJob
HUD = 279                                                # DR_PlayerBody_HUD: without it there is nowhere to draw
MAP_WINDOW, MAP_WINDOW_MEMBER = 611, 5                   # worldmap.py: a variable of the same kind, SEEN to work
ROOT = 1563                                              # DR_JobBoard_Eliminate_Subzone
TASK, TASK_MEMBERS, TASK_TITLE, TASK_TIER = 1377, 8, 5, 6        # DR_Component_Task, Remote
TASK_BITS = 1 << 0 | 1 << 3                              # [0] takes ITask in, [6] hands it out
KILL, KILL_MEMBERS, KILL_TYPE, KILL_COUNT = 1426, 2, 0, 1        # DR_Component_Task_Kill, Remote
KILL_BITS = 1 << 0 | 1 << 1 | 1 << 2                     # [0], [1], [2] hands out ITask_Kill
FOLDER = "/Game/Alta/Gameplay/Systems/Tasks/JobBoard/"
ROOT_PATH = FOLDER + "DR_JobBoard_Eliminate_Subzone.DR_JobBoard_Eliminate_Subzone"
RECIPES = {                                              # key in spawns.RECIPES -> (recipe, its Guid)
    "job_bounty": ("DCR_JobBoard_Bounty_Subzone", "e5c85d8019ba9f44b0278aa348c4171b"),
    "job_hunt": ("DCR_JobBoard_Hunting_All", "8d5d6cede7b6f840bb33602f74b1c34a"),
}
INTERFACES = 4                                           # of both recipes (data/recipe_interfaces.json)
TIERS = {1: 178, 2: 107, 3: 227, 4: 344}                 # STUI_ETier_1 to 4
TARGETS = {"Outlander": 2443, "Desperado": 1878, "Syndicate": 3472, "LegionSangre": 5375, "Critter": 2596}
BANDITS = ("Outlander", "Desperado", "Syndicate", "LegionSangre")          # the others are animals; Predator and Wolf have no number
FIRST_NUMBER, NUMBERS = 12500, 50                        # announced; project-status/05-entity-sync/ANNOUNCING_NUMBERS.md
LETTERS = 60                                             # of a title: it is sent in every message while its job is there
LOOK, GAP = 0.25, 1.0                                    # seconds between two looks; between "the game has it" and "named"
SLOW = 10.0                                              # seconds after which a thing that was not sent yet is told in the log
CANCEL_EXIT = ("DR_Lib_Jobs", 8, 0)                      # window_actions.exit_of: the game's "abandon" (see feed)
CANCEL_REQUEST = "CancelJob_ClientRequest"

# ---- the window (window, card, accept); every number is checked by window_fit and by the test ----
NAME, PANEL = "jobs", 1869                               # its name among the windows (panels.py); STUI_EJobs
HUD_PANEL_LAYER, SIM = 25, 2                             # as windows.py; Simulated
USE = frozenset((25, 47))                                # IA_Interact (F) and IA_PickUp, as jobs.py
GIVER, GIVER_MEMBERS, GIVER_BIT_COUNT, GIVER_NODES = 2607, 5, 12, 14     # DR_Component_JobGiver: 5 states + 9 actions
G_INTERACTORS, G_ENUM = 0, 3                             # its variables as Simulated
G_EACH, G_EACH_BIT = 4, 1 << 11                          # its "for each target", and that state's bit (only with `bits`)
PART, PART_MEMBERS, PART_BIT_COUNT, PART_NODES = 4624, 6, 21, 12         # its part Proxy0: 10 states + 2 actions
P_VISIBLE, P_JOBS, P_PANELS_WIDGET, P_PANEL_WIDGET, P_JOBS_WIDGET, P_SRC = 0, 1, 2, 3, 4, 5
P_LINK, P_OPEN = 1 << 0, 1 << 1                          # the link to its starter [9]; condition [0]
P_PANEL_ON, P_FRAME_BIT = 1 << 2, 1 << 16                # only with `bits`: [1], the frame [4]
P_LISTED, P_PANEL_DATA = 3 << 17, 3 << 19                # the calls [5] and [6], each with its named link: "Output", "Data"
P_FRAME, P_CALL, X_BUTTON = 4, 6, "OnClosed"
MAIN, MAIN_MEMBERS, MAIN_BIT_COUNT, MAIN_NODES = 3988, 5, 22, 18         # DR_Lib_Jobs Proxy0: 15 states + 3 actions
M_JOBS, M_WIDGET, M_PLAYER, M_SELECTED, M_GIVER = 0, 1, 2, 3, 4
M_IN, M_HAS, M_HAS_TOO, M_CHOSEN = 3 << 4, 1 << 7, 1 << 14, 1 << 19      # "Procedure In" [0] and its "Data"; conditions [2], [7], [10]
M_OUT, M_WIDGET_BIT, M_MAP, M_EACH = 1 << 6, 1 << 8, 1 << 11, 1 << 15    # only with `bits`: [1], [3], [6], [8]
M_PANEL, M_EACH_TIER, ACCEPT = 3, 8, "ClickedAccept"
TIER, TIER_MEMBERS, TIER_BIT_COUNT, TIER_NODES = 4257, 2, 3, 3           # RootScript_2_EachTier
T_WIDGET, T_TIER = 0, 1
T_LINK, T_WIDGET_BIT, T_EACH = 1 << 0, 1 << 1, 1 << 2
T_GROUP, T_EACH_JOB = 0, 1
ROW, ROW_MEMBERS, ROW_BIT_COUNT = 2792, 1, 2             # RootScript_3_EachJob
R_JOB, R_LINK, R_WIDGET_BIT, R_ROW, CLICKED = 0, 1 << 0, 1 << 1, 0, "OnLeftClicked"
_PATHS = "/Game/Alta/Gameplay/Systems/Jobs/"
PART_NAMES = {PART: _PATHS + "DR_Component_JobGiver.DR_Component_JobGiver:RootScript_Proxy0_Compiled",
              MAIN: _PATHS + "DR_Lib_Jobs.DR_Lib_Jobs:RootScript_Proxy0_Compiled",
              TIER: _PATHS + "DR_Lib_Jobs.DR_Lib_Jobs:RootScript_2_EachTier_Compiled",
              ROW: _PATHS + "DR_Lib_Jobs.DR_Lib_Jobs:RootScript_3_EachJob_Compiled",
              4333: _PATHS + "DR_Lib_Jobs.DR_Lib_Jobs:RootScript_4_EachObjective_Compiled"}
_LIST, _ASSETS = "14d3f93d0", "14d3e92e0"                # an entity list, an asset list (data/script_state.json)
WINDOW_SHAPES = {                                        # step -> {script: (members, bits, {member: (bytes, kind)})}
    "window": {GIVER: (GIVER_MEMBERS, GIVER_BIT_COUNT, {G_INTERACTORS: (16, _LIST), G_ENUM: (8, "14d394fa0")}),
               PART: (PART_MEMBERS, PART_BIT_COUNT, {P_VISIBLE: (16, _ASSETS), P_JOBS: (16, _LIST),
                                                     P_PANELS_WIDGET: (12, "14d394fa0"), P_PANEL_WIDGET: (12, "14d394fa0"),
                                                     P_JOBS_WIDGET: (12, "14d394fa0"), P_SRC: (4, "14d394fa0")})},
    "card": {MAIN: (MAIN_MEMBERS, MAIN_BIT_COUNT, {M_JOBS: (16, _LIST), M_WIDGET: (12, "14d394fa0"), M_PLAYER: (4, "14d394fa0"),
                                                   M_SELECTED: (4, "14d394fa0"), M_GIVER: (4, "14d394fa0")}),
             TIER: (TIER_MEMBERS, TIER_BIT_COUNT, {T_WIDGET: (16, "14d394fa0"), T_TIER: (8, "14d394fa0")}),
             ROW: (ROW_MEMBERS, ROW_BIT_COUNT, {R_JOB: (4, "14d394fa0")}),
             4333: (1, 2, {0: (112, "14d394fa0")})},
}
TIER_SLOTS, ROWS = 4, 3                                  # groups and rows at most: READ, 3 jobs for each tier from 1 to 4
INSTANCE = 21060                                         # 2607; 4624 and 3988 follow, then each group with its rows: up to 21078; the counter row up to 21090
CARD_FIRST, CARD_NUMBERS = 26500, 100                    # announced: titles and texts of the offered jobs
MORE_FIRST, MORE_NUMBERS = 34200, 400                    # and when those are given away: 100 are the jobs of about ten boards
OBJECTIVE_ROW, OBJECTIVE_ROW_MEMBERS, OBJECTIVE_ROW_BITS = 4333, 1, 2     # RootScript_4_EachObjective: variable 0, its record
O_ROW_LINK, O_ROW_WIDGET_BIT, M_EACH_OBJECTIVE, M_OBJECTIVES = 1 << 0, 1 << 1, 11, 1 << 20       # state 11 of 3988, and its bit
M_REWARDS = 1 << 21                                      # only with `bits`: state 12
OBJECTIVE_AT = 19                                        # INSTANCE + 19 + the job's place in the list: another job is another copy
TASK_REWARDS_PARTY, TASK_REWARDS_PERSONAL, TASK_ICON = 2, 3, 7           # of 1377 when Remote
ICONS = {"T_Job_Animal": 3439, "T_Job_Bandit": 2783}     # the game's dictionary
ITASK, ITASK_PLACE, ITASK_RECORD, I_NIGHT, I_POSITION = 1398, 3, (3410, 12), 1, 9     # ITF_ITask: its place in both recipes, its "in" record
PLACE_SWITCH, ITASK_READ = "ALTA_JOB_PLACE", (0, 1, 6, 8, 9, 10)         # the members of it that the game asks for ("place" above)
RESULT, RESULT_MEMBERS, RESULT_ASSET, RESULT_COUNT = 289, 4, 0, 1        # DataPicker_Result
MOST_TILES = 4                                           # OURS: tiles of one kind on a card
ITEM_NUMBERS = range(14800, 14900)                       # the things behind the company's tiles, each used again only after all the others
AREA, AREA_MEMBERS, AREA_BIT_COUNT, AREA_REGION = 1562, 2, 5, 0          # DR_Component_Task_Subzone when Remote: RegionId
ON_MAP, SEEN_BY, ZONE_LAYER, MAP = 137, 159, 2542, "map"                 # as map_places.py; STUI_EMapLayer_ZoneAnnotations
MAP_BITS = 1200                                          # of a message, a guess with air: a few values more of a script that is on the body anyway
OBJECTIVE_BITS = 2200                                    # of a message: the counter row, twice, once with its text's letters (test)
CARD_LETTERS = 180                                       # of a card's text: it is in every message while the window is open
WINDOW_BITS, ROW_BITS, TEXT_BITS = 1900, 600, 48         # of a message: the open window, one more job in it (MEASURED, test); a text without its letters
LESS = (frozenset(), frozenset(("map",)), frozenset(("map", "objective")), frozenset(("map", "objective", "tiles")))        # OURS: what is left out, in this order
SURE, CALM, AGAIN = 10.0, 0.5, 1.0                       # seconds for the second click on Accept, after CALM (a double click); between two tries to add a job
SHORT = 3.0                                              # seconds to wait for room when not one job has it
ASK_SWITCH = "ALTA_JOB_ASK"
CROWDED, NO_MORE, EMPTY = ("Too much is around you for the jobs: try again", "One job a day: the next one after sunrise",
                           "No jobs here today")
GIVE_UP = "You have a job: Accept again gives it up"
AWAY = 1.5                                               # times jobs.REACH from the giver: the window closes, as shop_window.py
TASK_STATUS, TASK_DESCRIPTION = 0, 4                     # of 1377 when Remote: CriteriaStatus, TaskDescription
STATUS, STATUS_MEMBERS, S_OBJECTIVES = 238, 7, 4         # Criteria_Status (tip_widget.py; i1items/global_types.json)
OBJECTIVE, OBJECTIVE_MEMBERS, O_TEXT, O_HAVE, O_TOTAL, O_COMPLETE = 236, 8, 1, 3, 4, 6     # Criteria_ObjectiveStatus
_parts: dict = {}                                        # what with_parts put on the body: {GIVER: n, PART: n, MAIN: n, "tiers": [n], "rows": [[n]]}; {} while closed

_texts: dict[str, int] = {}                              # text -> its number, for this run of the server
_cards: dict[str, int] = {}                              # the same for the texts of the offered jobs
_item_numbers = itertools.cycle(ITEM_NUMBERS)
_warned: set = set()
_now: "Tracker | None" = None                            # of the newest join: the server has one player


def chosen(text: str | None = None) -> frozenset:
    """What ALTA_JOB_WINDOW switches on, out of WORDS. Empty = off."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    names = {n.strip() for n in text.split(",") if n.strip()} - set(OFF)
    if names & set(ON):
        names = names - set(ON) | {"track"}
    if "real" in names:
        names |= set(REAL)
    for name in sorted(names - set(WORDS) - _warned):
        _warned.add(name)
        log.warning("%s: nothing is called %r; there are: %s", SWITCH, name, ", ".join(WORDS))
    return frozenset(names & set(WORDS))


def on_body(words=None) -> bool:
    """Script 1405 belongs on the body."""
    return bool((chosen() if words is None else words) & {"hud", "track", "count", "progress"})


def in_world(words=None) -> bool:
    """The taken job is a thing in the world."""
    return bool((chosen() if words is None else words) & {"entity", "track", "count", "progress"})


def named(words=None) -> bool:
    """The body's script names the job."""
    return bool((chosen() if words is None else words) & {"track", "count", "progress"})


def window_level(words=None) -> str:
    """"" or the highest of window, card, accept that is switched on."""
    words = chosen() if words is None else words
    return next((step for step in reversed(WINDOW_STEPS) if step in words), "")


def _has(step: str, level: str) -> bool:
    return bool(level) and WINDOW_STEPS.index(step) <= WINDOW_STEPS.index(level)


_window_fit: dict[str, str] = {}


def window_fit(level: str) -> str:
    """"" when the recorded layouts of the window's scripts up to this step are what this file was written for and the
    four parts have the numbers named here; else what is different. Then the window is left out."""
    if level in _window_fit:
        return _window_fit[level]
    from . import producer, sim
    why = ""
    for step in WINDOW_STEPS[:WINDOW_STEPS.index(level) + 1]:
        for netid, (members, bits, kinds) in WINDOW_SHAPES.get(step, {}).items():
            shape = _shape(netid, SIM)
            if shape is None:
                why = f"the layout of script {netid} is not recorded (data/script_state.json)"
            elif netid in PART_NAMES and sim.ADIC_RECORDS[netid] != producer.ds_asset_id(PART_NAMES[netid]):
                why = f"number {netid} of the game's dictionary is not the part this file means"
            elif (shape.get("var_members"), shape.get("branch_bits")) != (members, bits):
                why = f"script {netid} has another layout than the one this was written for"
            elif any(tuple((shape.get("var_kinds") or [])[m]) != kind for m, kind in kinds.items()):
                why = f"a variable of script {netid} is of another kind than this was written for"
            if why:
                break
        if why:
            break
    _window_fit[level] = why
    if why:
        log.warning("[JOB WINDOW] the window is left out: %s", why)
    return why


def _shape(netid: int, mode: int) -> dict | None:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    if not 0 <= netid < len(sim.ADIC_RECORDS):
        return None
    return script_state.state_for(sim.ADIC_RECORDS[netid], mode)


def kinds_fit() -> str:
    """"" when the game's recorded layouts are what this file was written for; else what is different. A value of the wrong
    kind crashes the game, so nothing is sent then."""
    from . import producer, script_state, spawns
    remote, simulated = producer.DS_SYNC_REMOTE, producer.DS_SYNC_SIMULATED
    tracker, window = _shape(TRACKER, simulated), _shape(MAP_WINDOW, simulated)
    root, task, kill = _shape(ROOT, remote), _shape(TASK, remote), _shape(KILL, remote)
    if not tracker or not window or not root or not task or not kill:
        return "a layout is not recorded (data/script_state.json)"
    try:
        if tracker["var_members"] != TRACKER_MEMBERS or tracker["var_kinds"][TRACKED_JOB] != window["var_kinds"][MAP_WINDOW_MEMBER]:
            return f"script {TRACKER} has another layout"
        if task["var_members"] != TASK_MEMBERS or task["var_kinds"][TASK_TITLE] != (16, script_state.TEXT_KIND) \
                or task["var_kinds"][TASK_TIER] != (8, script_state.STRUCT_KIND) or task["branch_bits"] <= 3:
            return f"script {TASK} has another layout"
        if task["var_kinds"][TASK_DESCRIPTION] != (16, script_state.TEXT_KIND) \
                or tuple(task["var_kinds"][TASK_STATUS])[1] != script_state.STRUCT_KIND:      # card, objective
            return f"script {TASK} has another layout"
        if kill["var_members"] != KILL_MEMBERS or kill["var_kinds"][KILL_COUNT] != (4, script_state.NUMBER_KIND) \
                or kill["var_kinds"][KILL_TYPE] != (8, script_state.STRUCT_KIND) or kill["branch_bits"] <= 2:
            return f"script {KILL} has another layout"
    except (KeyError, IndexError):
        return "the kinds of the variables are not recorded"
    for key in RECIPES:
        recipe = _recipe(key)
        if spawns.root_script_netid(recipe) != ROOT:
            return f"the root script of {RECIPES[key][0]} is not number {ROOT} in this game's dictionary"
        if spawns.guid_row(recipe) is None or spawns.interface_count(recipe.guid_bytes) != INTERFACES:
            return f"the recipe {RECIPES[key][0]} is not in the saved tables (data/recipe_guids.json, recipe_interfaces.json)"
    return ""


def _recipe(key: str):
    from . import spawns
    if key not in spawns.RECIPES:
        name = RECIPES[key][0]
        spawns.RECIPES[key] = spawns.Recipe(key, "prop", f"{FOLDER}Content/{name}.{name}", ROOT_PATH, RECIPES[key][1])
    return spawns.RECIPES[key]


# --- texts ---------------------------------------------------------------------------------
def plain(text, letters: int = LETTERS) -> str:
    """A text as it can be announced: plain letters only, not longer than `letters`."""
    text = "".join(c for c in str(text or "") if " " <= c <= "~").strip()
    return text[:letters].strip()


def number_of(text: str, card: bool = False) -> int | None:
    """The number this text has for the whole run of the server; None when it is empty or all are given away. `card`: a text of
    an offered job, from the numbers of the window."""
    text = plain(text, CARD_LETTERS if card else LETTERS)
    book, first, most = (_cards, CARD_FIRST, CARD_NUMBERS + MORE_NUMBERS) if card else (_texts, FIRST_NUMBER, NUMBERS)
    if not text:
        return None
    if text not in book:
        if len(book) >= most:
            return None
        book[text] = first + len(book) if not card or len(book) < CARD_NUMBERS else MORE_FIRST + len(book) - CARD_NUMBERS
    return book[text]


def announce(text: str, card: bool = False) -> int | None:
    """Has the text announced from the next message on. -> its number, or None (then nothing may name it)."""
    from . import producer
    number, text = number_of(text, card), plain(text, CARD_LETTERS if card else LETTERS)
    if number is None:
        return None
    if producer.ANNOUNCED.setdefault(number, text) != text:
        log.error("[JOB WINDOW] the number %d is taken by something else: the title is not sent", number)
        return None
    return number


def _forget(number: int) -> None:
    """No job in the world uses this text any more: it need not go out with every message."""
    from . import producer
    ours = any(first <= number < first + most for first, most in ((FIRST_NUMBER, NUMBERS), (CARD_FIRST, CARD_NUMBERS), (MORE_FIRST, MORE_NUMBERS)))
    if ours and isinstance(producer.ANNOUNCED.get(number), str):
        producer.ANNOUNCED.pop(number, None)


# --- the job as a thing --------------------------------------------------------------------
def title_of(job, progress: bool = False) -> str:
    done = f" ({job.done}/{job.count})" if progress else ""
    return plain(job.title)[:LETTERS - len(done)].strip() + done


class PlainText:
    """A text that is in none of the game's tables, as a Text value inside a record (Alta::FDSText, member by member):
    FileId stays empty, StringKey is the text by its announced number, IsFormattedString is not set. The same form as
    mail_window.PlainText; in no game yet."""

    def __init__(self, number: int) -> None:
        self.number = number

    def write_delta(self, p) -> int:
        from .inventory import Asker
        from .producer import Text
        q = Asker(p)
        q.no()                                           # FileId
        q.value(Text(self.number))                       # StringKey
        q.no()                                           # IsFormattedString
        return q.noes


def _number_of_item(key: str) -> int | None:
    from . import mail_window
    from .inventory import ITEMS
    return mail_window.dictionary_number(ITEMS[key]["asset"]) if key in ITEMS else None


def tiles_of(job) -> tuple[dict, dict, dict]:
    """What the job pays, as ({company's things with a tile}, {each player's}, {what is left for the text})."""
    from .inventory import ITEMS
    party = dict([(k, n) for k, n in job.party.items() if k in ITEMS][:MOST_TILES])
    own = dict([(k, n) for k, n in job.personal.items() if _number_of_item(k) is not None][:MOST_TILES])
    left = {k: n for k, n in job.party.items() if k not in party}
    for k, n in job.personal.items():
        if k not in own:
            left[k] = left.get(k, 0) + n
    return party, own, left


def card_text(job, words=frozenset()) -> str:
    """The card's text: what it pays first, then the job's own words, cut between two words. With `tiles` the pay is in the
    tiles, and only what has none is said; with `place` the row has the sign for the night."""
    from .jobs import shown
    pays = f"Pays {job.pays()}. " if "tiles" not in words else f"Also pays {shown(left)}. " if (left := tiles_of(job)[2]) else ""
    whole = " ".join(f"{pays}{'At night. ' if job.night and 'place' not in words else ''}{job.text}".split())
    whole = "".join(c for c in whole if " " <= c <= "~")
    return whole if len(whole) <= CARD_LETTERS else whole[:CARD_LETTERS - 3].rsplit(" ", 1)[0] + "..."


def objective_of(job) -> str:
    """What the counter row says: "Animals Eliminated", "Outlanders Eliminated"."""
    from .jobs import name_of_kind
    who = "Animals" if job.target not in BANDITS else name_of_kind(job.target, 2)
    return plain(f"{who[:1].upper()}{who[1:]} Eliminated")


def objective_record(text, done: int, total: int):
    """One Criteria_ObjectiveStatus: its text, how many are done, how many it takes."""
    from .inventory import StructOf
    row = {O_TEXT: text, O_HAVE: float(done), O_TOTAL: float(total)}
    if done >= total:
        row[O_COMPLETE] = True
    return StructOf(OBJECTIVE, OBJECTIVE_MEMBERS, row)


def status_record(text_number: int, done: int, total: int):
    """The job's Criteria_Status with one objective."""
    from .inventory import ListOf, StructOf
    return StructOf(STATUS, STATUS_MEMBERS, {S_OBJECTIVES: ListOf(objective_record(PlainText(text_number), done, total))})


def played(own_entity: int, started: dict):
    """What a state that starts scripts on entities is told about them: {entity: [instance numbers]}. READ
    jobswin/146f485c0.c: the number of entities; for each the entity as a difference (the first from the state's own
    entity), then for each instance a 1, the instance as a difference from the one before, a 0 ("no further number"); a 0
    ends the entity."""
    from .inventory import _write_count_delta
    from .producer import BitWriter, _write_int_delta, write_small
    w, before = BitWriter(), int(own_entity)
    write_small(w, len(started))                         # 14602e0b0
    for entity in sorted(started):
        _write_int_delta(w, int(entity) - before)        # 146f1e1b0
        before, last = int(entity), 0
        for instance in sorted(started[entity]):
            w.write_bit(1)                               # one more
            _write_signed(w, instance - last, _write_count_delta)       # 146f1df60
            last = instance
            w.write_bit(0)                               # the second number of the pair stays -1
        w.write_bit(0)
    return w


def _write_signed(w, delta: int, write) -> None:
    if delta < 0:
        raise ValueError("instance numbers go up in a list of copies")
    write(w, delta)                                      # `111` = 0; `0` sign 4 bits; `10` sign 8 bits; `110` sign 32 (or 16) bits


def asset_copies(copies: list):
    """[(instance number, NetId of an asset)] for a "for each asset" state: the form of the money lines (purse.copies_list,
    SEEN), with the instance difference as 146f1e930 reads it. In this list an asset is its 8 raw bytes."""
    from . import sim
    from .inventory import Asker, TAG_DSAS, _write_count_delta
    from .producer import BitWriter
    w, before = BitWriter(), 0
    for number, netid in copies:
        w.write_bit(1)                                   # one more
        _write_signed(w, number - before, _write_count_delta)        # 146f1e930, as tip_widget.py: 32 bits above 255
        before = number
        w.write_bit(1)                                   # the value changed (a generic delta against nothing)
        q = Asker(w)
        for _ in range(3):                               # the struct, element 0, its member Value
            q.yes()
        q.yes(TAG_DSAS)
        raw = sim.ADIC_RECORDS[netid]
        w.write_bits(raw & 0xFFFFFFFF, 32)
        w.write_bits(raw >> 32, 32)
        q.yes()                                          # the end
    w.write_bit(0)
    return w


def entity_copies(copies: list):
    """[(instance number, entity)] for a "for each entity" state. READ mailbox/1472c8480.c: as the asset form, with the
    entity's one member Data where the asset's 8 bytes are (mail_window.entity_copies writes the same)."""
    from .inventory import Asker, EntityRef, _write_count_delta
    from .producer import BitWriter
    w, before = BitWriter(), 0
    for number, entity in copies:
        w.write_bit(1)                                   # one more
        _write_signed(w, number - before, _write_count_delta)        # 146f1e930, as tip_widget.py: 32 bits above 255
        before = number
        w.write_bit(1)                                   # the value changed
        q = Asker(w)
        for _ in range(3):                               # the struct, element 0, its member Value
            q.yes()
        q.noes = EntityRef(int(entity)).write_delta(w)   # Data: 'Prim' and the number
        q.yes()                                          # the end
    w.write_bit(0)
    return w


def icon_of(job) -> int:
    """The picture of the job's kind (jobs.json has the game's own name of it)."""
    from . import jobs
    names = jobs.data()["kinds"].get(getattr(job, "kind", ""), {}).get("icon") or ()
    return next((ICONS[name] for name in names if name in ICONS), ICONS["T_Job_Bandit" if job.target in BANDITS else "T_Job_Animal"])


class _RawText:
    """A text of ours inside a list of copies: there a string is its letters (red_message.py, SEEN)."""

    def __init__(self, text: str) -> None:
        self.text = text

    def write_delta(self, p) -> int:
        from .red_message import _Raw, _TextValue
        return _TextValue(None, _Raw(self.text)).write_delta(p)


class _Copy:
    """One counter row for red_message.record_copies: its instance number and its record, there with the text's letters."""

    def __init__(self, instance: int, job) -> None:
        self.instance, self.job = instance, job

    def record(self, raw: bool):
        text = objective_of(self.job)
        value = _RawText(text) if raw else PlainText(number_of(text))
        return objective_record(value, self.job.done, self.job.count)


def job_spawn(job, text_number: int, place, words=frozenset(), description: int | None = None, objective: int | None = None,
              items: dict | None = None, region: int | None = None, viewer: int = 0):
    """The spawn (spawns.Spawn) of one job: its recipe by Guid, the root script with no bit, script 1377 with the title, and
    with `count` script 1426. `text_number` must be announced already; so must `description` (the card's text) and
    `objective` (the counter row's text), which are left out when None. `items`: {key: the thing in the game that shows it}, for the
    company's tiles. `region`: the number of the map's region to mark for the player `viewer`. Raises when it cannot be made."""
    from . import producer, spawns
    from .inventory import AssetRef
    recipe = _recipe("job_bounty" if job.target in BANDITS else "job_hunt")
    task = {TASK_TITLE: producer.Text(text_number)}
    if description is not None:
        task[TASK_DESCRIPTION] = producer.Text(description)
    if objective is not None:
        task[TASK_STATUS] = status_record(objective, job.done, job.count)
    parts = [(TASK, TASK_BITS, task)]
    if words & {"count", "icons"} and job.tier in TIERS:
        task[TASK_TIER] = AssetRef(TIERS[job.tier])
    if "icons" in words:
        task[TASK_ICON] = AssetRef(icon_of(job))
    if "tiles" in words and items is not None:
        from .inventory import ListOf, StructOf, item_stack
        party, own, _ = tiles_of(job)
        stacks = [item_stack(items[k], n) for k, n in party.items() if items.get(k)]
        bare = [StructOf(RESULT, RESULT_MEMBERS, {RESULT_ASSET: AssetRef(_number_of_item(k)), RESULT_COUNT: float(n)}) for k, n in own.items()]
        task.update({m: ListOf(*rows) for m, rows in ((TASK_REWARDS_PARTY, stacks), (TASK_REWARDS_PERSONAL, bare)) if rows})
    if "count" in words:
        kill = {KILL_COUNT: float(job.count)}
        if job.target in TARGETS:
            kill[KILL_TYPE] = AssetRef(TARGETS[job.target])
        parts.append((KILL, KILL_BITS, kill))
    if "map" in words and region is not None and viewer:
        from .inventory import EntityRef, ListOf
        parts += [(AREA, 0, {AREA_REGION: float(region)}), (ON_MAP, 0, {0: AssetRef(ZONE_LAYER)}),
                  (SEEN_BY, 0, {0: ListOf(EntityRef(int(viewer)))})]
    ds = spawns.script_data(recipe, tuple(parts))
    if ds is None or "guid_index" not in ds:
        raise ValueError("no recorded layout or no Guid row for the job's recipe")
    if "place" in words:
        from .tracer import ParentTransform
        own, record = {I_POSITION: ParentTransform(place), **({I_NIGHT: True} if job.night else {})}, ITASK_RECORD
        if switches.on(PLACE_SWITCH):
            own, record = {ITASK_READ.index(m): value for m, value in own.items()}, (ITASK_RECORD[0], len(ITASK_READ))
        for inst in ds["instances"]:
            if inst["script"] == TASK:
                inst["own_interfaces"] = ((ITASK_PLACE, ITASK, record, own),)
    return spawns.Spawn(recipe.key, tuple(float(v) for v in place), ds=ds)


class _Shown:
    """One job as it is in the world: what it says, its entity, its text's number, when it was put there, and from when
    it may be named (None until the game was sent it)."""

    def __init__(self, key: tuple, number: int, text: int, put: float, more: tuple = (), job=None) -> None:
        self.key, self.number, self.text, self.put, self.at, self.told = key, number, text, put, None, False
        self.more, self.job = tuple(more), job           # its other announced texts; for an offered job: the job

    @property
    def texts(self) -> tuple:
        return (self.text, *self.more)


class Tracker:
    """One for each join. `jobs` is ds/world/jobs.Jobs (or None), `changed()` has the body's scripts sent again."""

    def __init__(self, world, jobs=None, changed=None) -> None:
        self.world, self.jobs, self.changed = world, jobs, changed
        self._game = getattr(world, "things", None)      # sim.new_game makes a new one: then this join is over
        self.words = chosen()                            # read at the join: the body's scripts are chosen then
        self.named: _Shown | None = None                 # what the body's script names now
        self.coming: _Shown | None = None                # in the world, not named yet (with `entity` alone: never)
        self.failed = None                               # a job that could not be made: not tried at every look
        self.clicks = 0
        self.panels = getattr(changed, "__self__", None)  # panels.HudPanels, when `changed` is its method
        if not callable(getattr(self.panels, "_show", None)):
            self.panels = None
        self.offers: list[_Shown] = []                   # the offered jobs as things, while the window is open (card)
        self.leaving: list[_Shown] = []                  # of a window that was closed: they go a moment later
        self.stage, self.selected, self.giver = "closed", None, 0       # closed | coming | open; the chosen job's id; the giver's thing
        self.server = None                               # job_board.joined: whom ask_window.py asks for
        self.less = frozenset()                          # words that this opening goes without: LESS
        self.missing: list = []                          # offered jobs that are not in the world yet: no room, or their things first
        self._ready, self._next = 0.0, 0.0               # from when a job may name its things; when the next one is tried
        self._again = 0                                  # F while the window before is tidied up: this giver's opens after it
        self._sure = None, 0.0                           # the job Accept was clicked for, and when
        self._held, self._asked = USE, -SLOW
        self.items: dict[str, int] = {}                  # `tiles`: a thing of the company's pay -> its entity, while the window is open
        self._item_bits: dict[int, int] = {}             # and what each takes of a message
        self._bare: set = set()                          # the things that found no room for a tile, or cannot be made
        self._beside = False                             # `map`: the map was opened with the window
        self.why_not = kinds_fit() if self.words else ""
        if self.why_not:
            log.warning("[JOB WINDOW] %s is left out: %s", SWITCH, self.why_not)
            self.words = frozenset()
        self.level = window_level(self.words)
        if self.level and window_fit(self.level):
            self.level = ""
        if (in_world(self.words) or self.level) and jobs is not None and callable(getattr(world, "at", None)):
            world.at(world.clock + LOOK, self._look)
            log.info("[JOB WINDOW] on: %s", ", ".join(sorted(self.words)))
            if self.level:
                self._listen()
        elif in_world(self.words) or self.level:
            log.warning("[JOB WINDOW] there are no jobs (ALTA_JOBS=1): the HUD has no job to show and the window does not open")

    @property
    def shows(self) -> frozenset:
        """What this opening of the window shows, out of `words`."""
        return self.words - self.less

    def here(self) -> bool:
        """Still the join this was made for."""
        return getattr(self.world, "things", None) is self._game

    def there(self, shown: _Shown | None) -> bool:
        """Its entity is in the world now. A thing that is not there is never named."""
        if shown is None or not self.here():
            return False
        entity = getattr(getattr(self.world, "producer", None), "entities", {}).get(shown.number)
        return entity is not None and not entity.leaving and shown.number in self.world.things

    def delivered(self, shown: _Shown | None) -> bool:
        """It is there, and a message with it and with its script data went out. A new thing can wait for room
        (producer._fit); a name for a thing the game was never sent would point at nothing."""
        if not self.there(shown):
            return False
        prod = self.world.producer
        sent, data = getattr(prod, "_shown", None), getattr(prod, "_data_frame", None)
        return (sent is None or shown.number in sent) and (data is None or shown.number in data)

    # -- following jobs.py --
    def _wanted(self):
        job = getattr(self.jobs, "current", None)
        if job is None or getattr(self.jobs, "closed", False):
            return None, None
        key = (job.id, title_of(job, "progress" in self.words))
        return job, key + ((job.done,) if "objective" in self.words else ())     # a new count is a new thing

    def _look(self) -> None:
        if not self.here() or not (in_world(self.words) or self.level):
            return
        try:
            if in_world(self.words):
                self.look()
            if self.level:
                self.window_look()
        except Exception as ex:  # noqa: BLE001 - the chat still tells the job
            log.warning("[JOB WINDOW] the job could not be shown: %s: %s", type(ex).__name__, ex)
        self.world.at(self.world.clock + LOOK, self._look)

    def look(self) -> None:
        """One step: bring what the game is shown nearer to the job jobs.py has now."""
        job, key = self._wanted()
        things = self.world.things
        if self.coming is not None and self.coming.number not in things:       # taken away by somebody else
            gone, self.coming = self.coming, None
            self._texts_free(gone)
        if self.named is not None and self.named.number not in things:
            gone, self.named = self.named, None
            self._texts_free(gone)
            self._tell()
        newest = self.coming or self.named
        if (newest.key if newest else None) != key:
            if self.coming is not None:                  # nobody names it: it can go at once
                gone, self.coming = self.coming, None
                self._take_out(gone)
            if key is None:
                self._unname()
            elif key != self.failed and (self.named is None or self.named.key != key):
                self.coming = self._put(job, key)
        ready = self.coming
        if ready is None or not named(self.words):
            return
        if ready.at is None:
            if self.delivered(ready):                    # the game has it from now on: the name follows GAP later
                ready.at = self.world.clock + GAP
            elif not ready.told and self.world.clock >= ready.put + SLOW:
                ready.told = True
                log.warning("[JOB WINDOW] the job's thing (entity %d) was not sent to the game yet: no room in the "
                            "messages? The HUD names it when it is", ready.number)
        elif self.world.clock >= ready.at and self.delivered(ready):
            old, self.named, self.coming = self.named, ready, None
            self._tell()
            if old is not None:                          # the game has the new name first, then loses the old thing
                self.world.at(self.world.clock + GAP, lambda: self._take_out(old))

    def _put(self, job, key: tuple, card: bool = False) -> _Shown | None:
        """Puts one job in the world as a thing. `card`: with the text of its card (an offered job of the window)."""
        text = announce(key[1], card) or (announce(title_of(job)) if "progress" in self.words and not card else None)
        if text is None:
            self.failed = key
            log.warning("[JOB WINDOW] no number is left for one more title (%d are given away): %s until the server starts again",
                        len(_cards if card else _texts), "the window goes without this job" if card else "the HUD shows no job")
            return None
        more, words = {}, self.shows if card else self.words
        if card:
            more["description"] = announce(card_text(job, words), card)
            if more["description"] is None:              # a card without its text is none
                self._text_free(text)
                return None
        if "objective" in words:
            more["objective"] = announce(objective_of(job))
        more = {k: n for k, n in more.items() if n is not None}        # no number left: the job comes without that text
        try:
            x, y = job.middle[0], job.middle[1]
            looks = {"items": self.items, "region": self._region(x, y), "viewer": self.body()} if card else {}
            thing = self.world.add_thing(job_spawn(job, text, (x, y, self.world.approximate_ground_height(x, y)),
                                                   words, **more, **looks))
        except Exception as ex:  # noqa: BLE001 - no room in the messages, a missing table
            self.failed = key
            for number in (text, *more.values()):
                self._text_free(number)
            log.warning("[JOB WINDOW] the job is not put in the world: %s: %s", type(ex).__name__, ex)
            return None
        self.failed = None
        log.info("[JOB WINDOW] the job %r is entity %d (text %d)", key[1], thing.number, text)
        return _Shown(key, thing.number, text, self.world.clock, tuple(more.values()), job)

    def _unname(self) -> None:
        old, self.named = self.named, None
        if old is not None:
            self._tell()
            self.world.at(self.world.clock + GAP, lambda: self._take_out(old))

    def _take_out(self, shown: _Shown) -> None:
        if self.here():
            self.world.remove_thing(shown.number)
        self._texts_free(shown)

    def _texts_free(self, shown: _Shown) -> None:
        for text in shown.texts:
            self._text_free(text)

    def _text_free(self, text: int) -> None:
        users = [s for s in (self.named, self.coming, *self.offers, *self.leaving) if s is not None]
        if not any(text in s.texts for s in users):
            _forget(text)

    def _tell(self) -> None:
        if callable(self.changed):
            self.changed()                               # the body's scripts go out again

    def close(self) -> None:
        """The join is over: its texts need not be announced any more. The offered jobs of an open window go out of a world that is
        kept; the taken job's thing goes with the join (sim)."""
        if self.here():
            for shown in (*self.offers, *self.leaving):
                self.world.remove_thing(shown.number)
        for shown in (self.named, self.coming, *self.offers, *self.leaving):
            if shown is not None:
                for text in shown.texts:
                    _forget(text)
        self.named = self.coming = None
        self._items_out()
        self.offers, self.leaving, self.missing, self.stage, self.level = [], [], [], "closed", ""
        self._again = 0
        _parts.clear()
        self._unlisten()
        self.words = frozenset()

    # -- the window: opening and closing --
    def is_open(self) -> bool:
        return self.here() and self.stage == "open" and getattr(self.panels, "open", None) == NAME

    def body(self) -> int:
        return _parts.get("body") or getattr(getattr(self.world, "player", None), "entity_id", 0) or 3

    def open_window(self, giver: int = 0) -> str:
        """F at a giver, or /job window; `giver`: this one, whoever is nearest (shop_pages.py). -> what to say in the chat ("" when a
        window is the answer). Raises jobs.Refused (a ValueError) when no giver is near. Never another window than the game's own:
        with little room it comes with less in it ("LITTLE ROOM" above)."""
        if not self.level or not self.here():
            return f"The job window is off ({SWITCH}=window)."
        if self.panels is None:
            return "The job window cannot open in this join: there is no HUD."
        if self.stage == "open" and getattr(self.panels, "open", None) != NAME:      # closed a moment ago: that is tidied up first
            self.window_look()
        if self.stage != "closed":                       # it is there, or on its way
            return ""
        if not giver:
            self.jobs._giver()                           # Refused: nobody near who gives jobs
            giver = self.jobs.near() or 0
        if self.leaving:                                 # the jobs of the window before are still on their way out: then it opens
            self._again = giver
            return ""
        self.giver, self._again, self.less, self._sure = giver, 0, frozenset(), (None, 0.0)
        self.offers, self.missing, self.selected, self._asked = [], [], None, self.world.clock
        self._bare, self._ready, self._next = set(), 0.0, 0.0
        if _has("card", self.level):
            jobs = self.missing = self._list(self._offered(rest=self.jobs.resting()))
            if jobs:
                self.selected = jobs[0].id               # READ 3988 action 15: the first job of the highest tier
                fit = self._fitting(jobs)
                if len(fit) < len(jobs) or self.less:
                    log.info("[JOB WINDOW] little room in the messages: %d of %d jobs at first%s", len(fit), len(jobs),
                             ", without " + ", ".join(sorted(self.less)) if self.less else "")
                if self._items_in(fit):
                    from .loot_panel import BEFORE
                    self._ready = self.world.clock + BEFORE          # a thing is in the game for a moment before a job names it
            else:
                self._tell_player(NO_MORE if self.jobs.resting() else EMPTY)
        self.stage = "coming"
        self.window_look()
        return ""

    def _tell_player(self, text: str) -> None:
        """In the chat, and as a red line (ALTA_RED_MESSAGES): the chat may be off."""
        from . import red_message
        self.jobs.say(text + ".")
        if red_message.on():
            red_message.say(text)

    def _fitting(self, jobs: list) -> list:
        """The first of these jobs, as many as there is room for, with as much of the window's look as goes with them (`less`)."""
        looks = list(dict.fromkeys(less & self.words for less in LESS))
        for many in range(len(jobs), 0, -1):
            for self.less in looks:
                if self._room(jobs[:many]):
                    return jobs[:many]
        return []

    def _more_jobs(self) -> None:
        """Puts the offered jobs in the world that are not there yet, one after the other, while there is room."""
        clock, came = self.world.clock, False
        while self.missing and clock >= self._ready:
            job = self.missing[0]
            if not self._room([*(o.job for o in self.offers), job], new=[job]) or not self._thing_room(job):
                break
            if any(k not in self.items and k not in self._bare for k in self._pays(job)) and self._items_in([job]):
                from .loot_panel import BEFORE
                self._ready = clock + BEFORE
                break
            self.missing.pop(0)
            shown = self._put(job, (("offer", job.id), title_of(job)), card=True)
            self.failed = None                           # _put's note belongs to the HUD's job
            if shown is None:
                log.warning("[JOB WINDOW] the window goes without the job %r", job.title)
                continue
            self.offers.append(shown)
            came = True
        if came:
            self._mark_area()

    # -- the look of the real window: the pay's things, the map --
    def _items_in(self, jobs: list) -> bool:
        """`tiles`: a thing in the game for each kind of what the companies get, as those of the loot window are made. What cannot be made
        has no tile. -> True when there is a new one."""
        bag, prod, had = getattr(self.world, "bag", None), self.world.producer, len(self.items)
        if bag is None:
            return False
        appear = max(1, prod.frame_index + 1)
        for key in dict.fromkeys(k for job in jobs for k in self._pays(job) if k not in self.items):
            self._bare.add(key)                          # until it is there
            try:
                number = next(n for n in _item_numbers if n not in prod.entities)
                bits = prod.RECORD_BITS_MOST[True] + bag._entity(number, key, appear).ds_data(appear).num_bits
                room = getattr(self.world, "room_bits", None)
                if room is not None:
                    if self.world.used_bits(wild=False) + bits * self._times() > room:
                        log.info("[JOB WINDOW] no room for the tile of %s", key)
                        continue
                entity = bag._entity(number, key, appear)
                entity.ds_leader = self.body()           # the game replays the player and what it carries together (loot_panel.py)
                from . import producer
                producer.try_out([bag._entity(number, key, appear)])
                prod.add_entity(entity)
            except Exception as ex:  # noqa: BLE001 - the job is shown without this tile
                log.info("[JOB WINDOW] %s has no tile: %s: %s", key, type(ex).__name__, ex)
                continue
            self.items[key], self._item_bits[number] = number, bits
            self._bare.discard(key)
            if room is not None:
                self.world.room_bits -= bits
        return len(self.items) > had

    def _pays(self, job) -> dict:
        """What of the job's pay is a thing with a tile in this opening."""
        return tiles_of(job)[0] if "tiles" in self.shows else {}

    def _times(self) -> float:
        """How much less is free for each bit that is taken off room_bits. READ sim.used_bits: with ALTA_WORLD_SHARE the room counts twice."""
        room, shared = getattr(self.world, "room_bits", None), getattr(self.world, "shared_bits", 0)
        return 1 + shared / room if room and shared else 1

    def _tile_bits(self, key: str) -> float:
        """What is less free with the thing behind a tile: as _items_in books it."""
        bag, prod = getattr(self.world, "bag", None), self.world.producer
        if bag is None or key in self._bare:
            return 0
        try:
            appear = max(1, prod.frame_index + 1)
            return (prod.RECORD_BITS_MOST[True] + bag._entity(ITEM_NUMBERS[0], key, appear).ds_data(appear).num_bits) * self._times()
        except Exception:  # noqa: BLE001 - it gets no tile then
            return 0

    def _items_out(self, later: bool = False) -> None:
        """The pay's things leave, `later`: after the jobs that name them. Their room is free at once."""
        gone, self._item_bits = self._item_bits, {}
        self.items = {}
        if not gone or not self.here():
            return
        if getattr(self.world, "room_bits", None) is not None:
            self.world.room_bits += sum(gone.values())
        prod = self.world.producer

        def leave() -> None:
            for number in gone:
                prod.remove_entity(number)
        self.world.at(self.world.clock + 2 * GAP, leave) if later else leave()

    def _region(self, x: float, y: float) -> int | None:
        """`map`: the number of the map's region a place lies in (map_places.py measured them); None: not known."""
        if "map" not in self.shows:
            return None
        managers = getattr(getattr(self.world, "life", None), "managers", ())
        regions = next((r for r in (getattr(m, "regions", None) for m in managers) if callable(getattr(r, "at", None))
                        and hasattr(r, "tiers")), None)
        return None if regions is None else regions.at(x, y)

    def _mark_area(self) -> None:
        """Only the chosen job's region is on the map: the others name no viewer."""
        from .inventory import EntityRef, ListOf
        for shown in self.offers:
            entity = self.world.producer.entities.get(shown.number)
            inst = next((i for i in getattr(entity, "ds_instances", None) or () if i["script"] == SEEN_BY), None)
            values = {0: ListOf(EntityRef(self.body()))} if shown.job.id == self.selected else {}
            if inst is None or bool(inst["state"].get("var_values")) == bool(values):
                continue
            inst["state"] = dict(inst["state"], var_values=values)
            entity.ds_lost(True)                         # the whole of its scripts goes out once more

    def _map_beside(self) -> None:
        """`map`: the player's map stands left of the jobs, as in the real game (READ 4624 state 2, ShowMap)."""
        from . import worldmap
        self._beside = "map" in self.shows and MAP in getattr(self.panels, "windows", ()) and worldmap.wanted()[0]
        if self._beside:
            self.panels.shown = [MAP, NAME]

    @staticmethod
    def _list(jobs: list) -> list:
        """The jobs that are shown: the highest tier first (READ 3988 state 8)."""
        tiers = sorted({j.tier for j in jobs if j.tier in TIERS}, reverse=True)[:TIER_SLOTS]
        return [job for tier in tiers for job in [j for j in jobs if j.tier == tier][:ROWS]]

    def _thing_bits(self, job) -> int:
        words = self.shows
        return self.world.bits_of(job_spawn(job, CARD_FIRST, (100000.0, 100000.0, 1000.0), words, CARD_FIRST,
                                            CARD_FIRST if "objective" in words else None, dict.fromkeys(job.party, ITEM_NUMBERS[-1]),
                                            90, self.body()))

    def _thing_room(self, job) -> bool:
        """World.add_thing would take the job's thing now: it also counts the animals, which go away for others by themselves."""
        room, used = getattr(self.world, "thing_room", None), getattr(self.world, "used_bits", None)
        return room is None or not callable(used) or used() + self._thing_bits(job) <= room

    def _room(self, jobs: list, new: list | None = None) -> bool:
        """The messages have room for the open window with these jobs; `new`: those of them that are not in the world yet (None: all).
        The things of the jobs ask for theirs (add_thing); the window's scripts go out with the body and are not booked, as the
        shop's: it is open for a short time only."""
        room, used = getattr(self.world, "room_bits", None), getattr(self.world, "used_bits", None)
        if room is None or not callable(used):
            return True
        words, new = self.shows, jobs if new is None else new
        letters = sum(8 * (len(title_of(j)) + len(card_text(j, words))) + 2 * TEXT_BITS for j in jobs)
        things = sum(map(self._thing_bits, new)) + sum(self._tile_bits(k) for k in dict.fromkeys(
            k for j in new for k in self._pays(j)) if k not in self.items)
        more = (MAP_BITS if "map" in words else 0) + (sum(8 * len(objective_of(j)) + TEXT_BITS for j in jobs) + OBJECTIVE_BITS if "objective" in words else 0)
        return used(wild=False) + more + WINDOW_BITS + ROW_BITS * len(jobs) + letters + things <= room

    def _clear(self, why: str) -> None:
        """It does not open: what was made for it goes again."""
        log.info("[JOB WINDOW] it does not open: %s", why)
        gone, self.offers, self.missing, self.stage = self.offers, [], [], "closed"
        for shown in gone:                               # nothing on the body names them yet
            self._take_out(shown)
        self._items_out(later=True)

    def window_look(self) -> None:
        """One step of the window: it is shown when the game has the offered jobs, and tidied up when it was closed."""
        clock = self.world.clock
        if self.stage == "coming":
            if getattr(self.panels, "open", None) or not self._stands():         # another window came first, or he went away
                self._clear("the player does something else")
            else:
                self._more_jobs()
                self._had()
                here, late = [o for o in self.offers if self._ready_to_name(o)], clock >= self._asked + (SLOW if self.offers else SHORT)
                if self.offers and len(here) == len(self.offers) and (clock >= self._ready or late):
                    self._open()
                elif not self.offers and (late or not self.missing) and self._room([]):
                    if self.missing:
                        self._tell_player(CROWDED)
                    self._open()                         # no job today, or none finds room yet: the frame JOBS alone
                elif late and here:                      # the others come into the list when the game has them
                    self._open()
                elif late:
                    self._clear("the messages have no room for it" if not self.offers else "the offered jobs were not sent to the game in time")
                    self._tell_player(CROWDED)
        elif self.stage == "open":
            if getattr(self.panels, "open", None) == NAME and not self._stands():
                self.panels._show(None)
            if getattr(self.panels, "open", None) != NAME:               # X, Escape, another window, /job close
                self.stage = "closed"
                self.leaving, self.offers, self.missing = self.leaving + self.offers, [], []
                self._items_out(later=True)
                if self._beside and getattr(self.panels, "shown", None) == [MAP]:      # it came with this window and goes with it
                    self.panels._show(None)
                self._beside = False
                gone = list(self.leaving)
                self.world.at(clock + GAP, lambda: self._leave(gone))    # the body's scripts un-name them first
            else:
                if self.missing and clock >= max(self._next, self._ready):
                    self._next = clock + AGAIN
                    self._more_jobs()
                self._had()
                if len(self.listed()) != getattr(self, "_listed", None):         # one was taken away, or one more has come
                    self._tell()
        self._listed = len(self.listed())

    def _had(self) -> None:
        """Notes which of the jobs the game was sent: they may be named GAP later."""
        for o in self.offers:
            if o.at is None and self.delivered(o):
                o.at = self.world.clock + GAP

    def _ready_to_name(self, shown: _Shown) -> bool:
        return shown.at is not None and self.world.clock >= shown.at and self.delivered(shown)

    def _open(self) -> None:
        register()
        self.stage = "open"
        self.panels._show(NAME)
        self._map_beside()
        log.info("[JOB WINDOW] the window is open with %d job(s)%s", len(self.listed()),
                 f", {len(self.missing)} wait for room" if self.missing else "")

    def _stands(self) -> bool:
        """The player is alive and still at the giver."""
        import math
        from .jobs import REACH
        thing, player = self.world.things.get(self.giver), getattr(self.world, "player", None)
        health = getattr(self.world, "health", None)
        return thing is not None and player is not None and getattr(health, "current", 1) > 0 \
            and math.dist(player.position[:2], thing.place[:2]) <= REACH * AWAY

    def _leave(self, gone: list) -> None:
        for shown in gone:
            if shown in self.leaving:
                self.leaving.remove(shown)
                self._take_out(shown)
        again, self._again = (self._again, 0) if not self.leaving else (0, self._again)
        if again and self.here() and self.stage == "closed" and getattr(self.panels, "open", None) is None:
            self.giver = again
            if self._stands():                           # F was pressed again while this was going on
                self.open_window(again)

    def close_window(self) -> str:
        if self.panels is not None and getattr(self.panels, "open", None) == NAME:
            self.panels._show(None)
        if self.stage == "coming":
            self._clear("it was closed")
        if self.here():
            self.window_look()
        return "The job window is closed."

    def listed(self) -> list:
        """The offered jobs the game has now, as [(group, row, its _Shown)]: group 0 is the highest tier."""
        if self.stage != "open" or not self.here():
            return []
        have = [o for o in self.offers if self._ready_to_name(o)]
        tiers = sorted({o.job.tier for o in have}, reverse=True)[:TIER_SLOTS]
        out = []
        for group, tier in enumerate(tiers):
            out += [(group, row, o) for row, o in enumerate([o for o in have if o.job.tier == tier][:ROWS])]
        return out

    def chosen_offer(self) -> "_Shown | None":
        rows = [o for _, _, o in self.listed()]
        return next((o for o in rows if o.job.id == self.selected), rows[0] if rows else None)

    # -- the window: keys, the chat, clicks --
    def _listen(self) -> None:
        """F and "/job window" reach jobs.py first (progression.py, trade_commands.py): this join's Jobs passes them on.
        Only while the window is switched on; close() puts jobs.py's own functions back."""
        jobs = board = self.jobs
        if jobs is None or "feed_input" in vars(jobs) or "command" in vars(jobs):
            return
        keys, said = jobs.feed_input, jobs.command

        def feed_input(buttons, yaw: float = 0.0, in_window: bool = False):
            board.yaw = yaw                              # where he looks now: near(True) asks it before jobs.py's own keys run
            mine = self.feed_input(buttons, in_window)
            keys(buttons, yaw, in_window or mine)        # opened: no list in the chat
            board.took = board.took or mine              # progression.py: this press is used up, the gathering does not get it

        def command(rest: str = "") -> str:
            word = rest.strip().lower()
            if word in ("window", "open"):
                return self.open_window() or "The job window opens."
            if word == "close":
                return self.close_window()
            return said(rest)
        jobs.feed_input, jobs.command = feed_input, command

    def _unlisten(self) -> None:
        for name in ("feed_input", "command"):
            if self.jobs is not None and name in vars(self.jobs):
                delattr(self.jobs, name)

    def feed_input(self, buttons, in_window: bool = False) -> bool:
        """Every input of the game. -> True: F was pressed at a job giver and is answered here, also when the window is on its way already
        or was closed a moment ago (then it opens again). A window that another part opened for the same key (a shop) keeps the key."""
        held = frozenset(buttons) & USE
        pressed, self._held = held - self._held, held
        if not pressed or in_window or not self.level or getattr(self.panels, "open", None):
            return False
        try:
            giver = self.jobs.near(True)                 # 28 December 2026: only one F is for, as the shop asks it (jobs._faced)
            if giver is None or getattr(getattr(self.world, "health", None), "down", False):
                return False
            said = self.open_window(giver)
            if said:
                self.jobs.say(said)
            return True                                  # a window or a sentence: jobs.py need not say the list as well
        except ValueError:                               # jobs.Refused
            return False
        except Exception as ex:  # noqa: BLE001 - a key must not stop the player's other keys
            log.warning("[JOB WINDOW] the key at the job giver: %s: %s", type(ex).__name__, ex)
            return False

    def click(self, entity: int, instance: int, state: int, event: str) -> bool:
        """An event of one of the game's windows. -> True: it was a row of the job list (chosen) or the Accept button."""
        if not self.is_open() or entity != self.body():
            return False
        rows = _parts.get("rows") or []
        if (instance, state, event) == (_parts.get(PART), P_FRAME, X_BUTTON):
            self.close_window()
            return True
        if event == CLICKED and state == R_ROW:
            at = next(((g, r) for g, group in enumerate(rows) for r, number in enumerate(group) if number == instance), None)
            shown = next((o for g, r, o in self.listed() if (g, r) == at), None)
            if shown is None:
                return False
            self.clicks += 1
            self.selected = shown.job.id
            log.info("[JOB WINDOW] chosen in the list: %s", shown.job.title)
            self._mark_area()
            self._tell()
            return True
        if event != ACCEPT or (instance, state) != (_parts.get(MAIN), M_PANEL):
            return False
        self.clicks += 1
        shown = self.chosen_offer()
        if shown is None:
            return False
        if not _has("accept", self.level):
            number = 1 + next((k for k, j in enumerate(self._offered()) if j.id == shown.job.id), 0)
            self.jobs.say(f"{shown.job.title}: /job take {number} takes it ({SWITCH}=accept lets the button do it).")
            return False
        log.info("[JOB WINDOW] the game's Accept button: %s", shown.job.title)
        mine = self.jobs.current
        if mine is not None and mine.id != shown.job.id and not self.jobs.resting() and any(
                j.id == shown.job.id for j in self._offered()):          # READ 3988 state 14: the game asks first
            if self._ask(shown.job):
                return True
            since = self.world.clock - self._sure[1]
            if self._sure[0] != shown.job.id or since > SURE:
                self._sure = shown.job.id, self.world.clock
                self._tell_player(GIVE_UP)
                return True
            if since < CALM:
                return True
        return self._take(shown.job)

    def _ask(self, job) -> bool:
        """ALTA_JOB_ASK: the game's own question over the window. -> it stands there."""
        if self.server is None or not switches.on(ASK_SWITCH):
            return False
        from . import ask_window

        def yes(_text: str) -> None:
            if self.is_open():
                self._take(job)
        return ask_window.ask(self.server, ask_window.GIVE_UP_JOB, yes)

    def _take(self, job) -> bool:
        try:
            if all(j.id != job.id for j in self._offered()):             # sunrise while the window was open
                raise ValueError("this job is not offered any more")
            said = self.jobs.take(job, sure=True)
        except ValueError as ex:                         # jobs.Refused: "you finished a job today", "that is the job you have"
            self.jobs.say(str(ex)[:1].upper() + str(ex)[1:] + ".")
            from . import red_message                    # ALTA_RED_MESSAGES: the chat may be off
            red_message.refused(ex)
            return False
        self.jobs.say(said)
        self.close_window()
        return True

    def _offered(self, rest: bool = False) -> list:
        """Today's list of the giver the window was opened at: at an outpost another one can be nearer by now. `rest`: the day's job is
        done; READ DR_Component_JobGiver: a list that was made stays, no new one is."""
        thing = self.world.things.get(self.giver)
        if thing is None:
            return []
        x, y = thing.place[:2]                           # as jobs.Jobs._giver
        giver = f"{round(x / 100)},{round(y / 100)}"
        return list(self.jobs.offers.get(giver) or ()) if rest else self.jobs.offered(giver, (x, y))

    # -- the window: what the body's scripts say --
    def window_values(self) -> dict:
        """What window_state needs of this join: is it open, the rows."""
        return {"open": self.is_open(), "rows": self.listed(), "chosen": self.chosen_offer(), "full": "bits" in self.words,
                "notes": "note" in self.words and "nonote" not in self.words, "objective": "objective" in self.shows,
                "tiles": "tiles" in self.shows}

    # -- what the body's script says --
    def live_state(self, netid: int, state: dict) -> dict | None:
        from .inventory import EntityRef
        if (netid, state.get("var_members")) != (TRACKER, TRACKER_MEMBERS) or not named(self.words):
            return None
        if not self.delivered(self.named) or not named():
            return None
        return dict(state, var_values={**(state.get("var_values") or {}), TRACKED_JOB: EntityRef(self.named.number)})

    # -- what the game asks --
    def feed(self, shot: dict, body: int = 3) -> bool:
        """A one-shot of the game. -> True: it was the game's own "abandon this job" and the job is given up.

        READ, reader/out/DR_Lib_Jobs.txt: part RootScript_Proxy8 (the job's details, with the button) leaves through its
        action 14 "Exit Proxy with Value" with CancelJob_ClientRequest {Requester, JobManager}; states 10 and 11 hand it to
        the server as the part's first value. ds/world/window_actions.json has both types (e876cd9c9282e9b8 and
        8e731c5b331dc30e). On the real server DR_Lib_Jobs action 2 then checks that the requester is in the company and
        calls CancelCurrentJob. The game cannot send it yet: nothing shows that part. The handler is here so that the first
        time it comes it is answered and logged."""
        from . import window_actions
        done = False
        for click in (shot.get("UserWidgetInputs") or ()) if self.level else ():     # a row of the list, the Accept button
            at = ((click.get("NodeId") or {}).get("Data") or {})
            try:
                done |= self.click(at.get("EntityId"), at.get("InstanceId"), at.get("NodeIndex"), click.get("PulseName"))
            except Exception:  # noqa: BLE001 - a message of the game must not end the server's reading
                log.exception("[JOB WINDOW] the click could not be answered")
        for act in shot.get("ClientOnlyExitInputs") or ():
            if window_actions.exit_of(act.get("Data")) != CANCEL_EXIT:
                continue
            self.clicks += 1
            what = window_actions.content(act.get("Data"))
            who = (what[1].get("Requester") or 0) if what and what[0] == CANCEL_REQUEST else None
            log.info("[JOB WINDOW] the game asks to give the job up (requester %s)", who)
            if not self.words or self.jobs is None or who is None or (who and who != body):
                continue
            try:
                self.jobs.say(self.jobs.abandon())
                done = True
            except ValueError as ex:                     # jobs.Refused: "you have no job"
                self.jobs.say(str(ex)[:1].upper() + str(ex)[1:] + ".")
            except Exception:  # noqa: BLE001 - a message of the game must not end the server's reading
                log.exception("[JOB WINDOW] the request could not be answered")
        return done


# --- for the hooks ---------------------------------------------------------------------------
def joined(world, jobs=None, changed=None) -> Tracker | None:
    """HOOK: ds/server.py, after progression.from_env (it makes the jobs). Never raises. None while the switch is off."""
    global _now
    try:
        if _now is not None:
            _now.close()
        _now = Tracker(world, jobs, changed) if chosen() else None
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[JOB WINDOW] %s is left out: %s: %s", SWITCH, type(ex).__name__, ex)
        _now = None
    return _now


def body_scripts(extra: str) -> str:
    """The body's scripts plus the tracking list: at the end, so the numbers of the others stay. Only next to the HUD script.
    The window's scripts come when it opens (with_parts). HOOK: panels.HudPanels.body_scripts."""
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    words = chosen()
    if not words or str(HUD) not in have or kinds_fit():
        return extra
    if on_body(words) and str(TRACKER) not in have:
        extra = f"{extra},{TRACKER}"
    return extra


def with_copies(instances: list) -> list:
    """The same list: at a join nothing of the window is on the body. HOOK: panels.HudPanels.with_copies, when the body's
    scripts are made anew."""
    _parts.clear()
    return instances


def with_parts(instances: list, entity: int) -> list:
    """The body's script instances [(number, script, state)] with the window's among them while it is open, else the same
    list: script 2607, its part, and with `card` the job panel, a group for each tier and in it a row for each job, each started by
    the one before. HOOK: ds/server.py, beside loot_panel.with_parts. Never raises."""
    if _now is None or not _now.level or not _now.is_open():
        _parts.clear()
        return instances
    try:
        at = {row[1]: row[0] for row in instances}
        if HUD not in at or GIVER in at or any(INSTANCE <= row[0] < INSTANCE + 40 for row in instances):
            return instances
        now, made = _now.window_values(), []
        _parts.clear()
        _parts.update({GIVER: INSTANCE, "hud": at[HUD], "body": int(entity), PART: INSTANCE + 1})

        def add(number: int, netid: int, parent: int | None = None, **more) -> int:
            made.append((number, netid, dict(_shape(netid, SIM), **({} if parent is None else {"parent": parent}), **more)))
            return number
        add(INSTANCE, GIVER)
        add(INSTANCE + 1, PART, INSTANCE)
        if _has("card", _now.level) and now["rows"]:     # without a job: the frame alone, as `window` sends it (SEEN)
            _parts.update({MAIN: add(INSTANCE + 2, MAIN, INSTANCE + 1), "tiers": [], "rows": []})
            for group in sorted({g for g, _, _ in now["rows"]}):
                own = INSTANCE + 3 + group * (1 + ROWS)
                _parts["tiers"].append(add(own, TIER, INSTANCE + 2, job_group=group))
                _parts["rows"].append([add(own + 1 + row, ROW, own, job_row=(group, row)) for g, row, _ in now["rows"] if g == group])
            at = next((n for n, (_, _, o) in enumerate(now["rows"]) if o is now["chosen"]), None)
            if now["objective"] and at is not None and announce(objective_of(now["chosen"].job)) is not None:
                _parts["objective"] = add(INSTANCE + OBJECTIVE_AT + at, OBJECTIVE_ROW, INSTANCE + 2)
        rows = [(number, netid, window_state(netid, state, int(entity), now)) for number, netid, state in made]
        if any(state is None for _, _, state in rows):
            raise ValueError("a script of the window has no state")
        return sorted([*instances, *rows], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001 - without the window the player plays on
        log.error("[JOB WINDOW] the window could not be written: %s: %s", type(ex).__name__, ex)
        return instances


def window_state(netid: int, state: dict, entity: int, now: dict) -> dict | None:
    """The state of one of the open window's scripts on the body; None for every other script. `now` is Tracker.window_values()."""
    from .inventory import AssetRef, EntityRef, ListOf
    from .producer import NodeHandle
    members, is_open, full, rows = state.get("var_members"), now["open"], now["full"], now["rows"]
    card = bool(_parts.get(MAIN))
    notes = now["notes"]                                 # the played-scripts notes: READ form, a guess for these two states
    giver = entity                                       # the body, as the shop window has it (PLAYED): a board can go while the window names it
    jobs = ListOf(*(EntityRef(o.number) for _, _, o in rows))
    if (netid, members) == (GIVER, GIVER_MEMBERS) and _parts.get(GIVER):
        values = {G_ENUM: AssetRef(PANEL), G_INTERACTORS: ListOf(EntityRef(entity))}
        if notes:
            state = dict(state, nodes=GIVER_NODES, custom_data={G_EACH: played(entity, {entity: [_parts[PART]]})})
        return dict(state, branch_value=G_EACH_BIT if full else 0, var_values=values)
    if (netid, members) == (PART, PART_MEMBERS) and state.get("parent") and _parts.get(PART):
        own = _parts[PART]
        values = {P_SRC: EntityRef(giver), P_PANEL_WIDGET: NodeHandle(entity, own, P_FRAME)}
        if _parts.get("hud"):
            values[P_PANELS_WIDGET] = NodeHandle(entity, _parts["hud"], HUD_PANEL_LAYER)
        bits = P_LINK
        if card:
            values[P_JOBS_WIDGET] = NodeHandle(entity, _parts[MAIN], M_PANEL)
            if notes:
                state = dict(state, nodes=PART_NODES, custom_data={P_CALL: played(entity, {entity: [_parts[MAIN]]})})
        if is_open:
            values[P_VISIBLE] = ListOf(AssetRef(PANEL))
            bits |= P_OPEN | (P_LISTED | P_PANEL_DATA if card else 0) | (P_PANEL_ON | P_FRAME_BIT if full else 0)
            if rows:
                values[P_JOBS] = jobs
        return dict(state, branch_value=bits, var_values=values)
    if (netid, members) == (MAIN, MAIN_MEMBERS) and state.get("parent") and card:
        own = _parts[MAIN]
        values = {M_WIDGET: NodeHandle(entity, own, M_PANEL), M_PLAYER: EntityRef(entity), M_GIVER: EntityRef(giver)}
        bits = M_IN
        if is_open:
            bits |= (M_OUT | M_WIDGET_BIT | M_MAP) if full else 0
            if rows:
                groups = sorted({group for group, _, _ in rows})
                tier_of = {group: next(o.job.tier for g, _, o in rows if g == group) for group in groups}
                told = [(_parts["tiers"][g], TIERS[tier_of[g]]) for g in groups if tier_of[g] in TIERS]
                told = {M_EACH_TIER: asset_copies(told)}
                if _parts.get("objective") and now["chosen"] is not None:
                    from .red_message import record_copies
                    told[M_EACH_OBJECTIVE] = record_copies([_Copy(_parts["objective"], now["chosen"].job)])
                state = dict(state, nodes=MAIN_NODES, custom_data=told)
                values[M_JOBS] = jobs
                bits |= M_HAS | M_HAS_TOO | (M_EACH if full else 0)
                if now["chosen"] is not None:
                    values[M_SELECTED] = EntityRef(now["chosen"].number)
                    bits |= M_CHOSEN | (M_REWARDS if full and now["tiles"] else 0) | (M_OBJECTIVES if full and _parts.get("objective") else 0)
        return dict(state, branch_value=bits, var_values=values)
    if (netid, members) == (OBJECTIVE_ROW, OBJECTIVE_ROW_MEMBERS) and state.get("parent") and _parts.get("objective"):
        return dict(state, branch_value=O_ROW_LINK | (O_ROW_WIDGET_BIT if full else 0),
                    var_values={0: _Copy(_parts["objective"], now["chosen"].job).record(raw=False)})
    if (netid, members) == (TIER, TIER_MEMBERS) and "job_group" in state and card:
        group = state["job_group"]
        mine = [(row, o) for g, row, o in rows if g == group]
        if not is_open or not mine or mine[0][1].job.tier not in TIERS:
            return dict(state, branch_value=0, var_values={})
        own = _parts["tiers"][group]
        told = [(_parts["rows"][group][row], o.number) for row, o in mine]
        return dict(state, nodes=TIER_NODES, custom_data={T_EACH_JOB: entity_copies(told)},
                    branch_value=T_LINK | ((T_WIDGET_BIT | T_EACH) if full else 0),
                    var_values={T_WIDGET: NodeHandle(entity, own, T_GROUP), T_TIER: AssetRef(TIERS[mine[0][1].job.tier])})
    if (netid, members) == (ROW, ROW_MEMBERS) and "job_row" in state and card:
        shown = next((o for g, row, o in rows if (g, row) == tuple(state["job_row"])), None)
        if not is_open or shown is None or shown.job.tier not in TIERS:
            return dict(state, branch_value=0, var_values={})
        return dict(state, branch_value=R_LINK | (R_WIDGET_BIT if full else 0), var_values={R_JOB: EntityRef(shown.number)})
    return None


def register() -> None:
    """Makes the job window known by its name to panels.py and windows.py, without a key and without a script of its own
    there (this file sends it). Only called when the window is opened: nothing changes while the switch is off."""
    from . import panels, windows
    panels.PANEL_ASSET.setdefault(NAME, PANEL)
    windows.WINDOWS.setdefault(NAME, windows.Window(PANEL, PART, PART_MEMBERS, frame=P_FRAME, x=X_BUTTON,
                                                    why_not="it is opened by F at a job giver or by /job window (job_window.py)"))


def live_state(netid: int, state: dict, entity: int | None = None, instances: dict | None = None) -> dict | None:
    """The tracking list's state with the job in it; None for every other script and always while the switch is off. (The window's
    scripts are not in the chain: with_parts writes their states.)
    HOOK: panels.HudPanels.live_state."""
    if not state:
        return None
    try:
        if _now is not None and _now.words:
            made = _now.live_state(netid, state)
            if made is not None:
                return made
        return None
    except Exception as ex:  # noqa: BLE001
        log.error("[JOB WINDOW] the job could not be written: %s: %s", type(ex).__name__, ex)
        return None


def in_charge(world) -> bool:
    """HOOK job_board.press: F at a job board of this world is answered by this window, so the page in the shop's window never is."""
    return _now is not None and _now.here() and _now.world is world and bool(_now.level) and _now.panels is not None


def coming() -> bool:
    """The window is there, or it opens by itself in a moment."""
    return _now is not None and (_now.stage != "closed" or bool(_now._again))


def at_keeper(world, number: int, look: bool = False) -> bool:
    """HOOK shop_pages.shop_lines, "Jobs here" at a shopkeeper: the game's own window at this giver. `look`: only say whether it is that
    window's business. -> it is on its way. The shop's window must be shut by then."""
    if not in_charge(world) or not _has("card", _now.level):
        return False
    if look:
        return True
    _now.open_window(number)
    return coming()


def feed_input(buttons, yaw: float = 0.0, in_window: bool = False) -> bool:
    """F at a job giver opens the window. Not needed as a hook: jobs.py's own feed_input passes the keys on (Tracker._listen)."""
    return _now is not None and bool(_now.level) and _now.feed_input(buttons, in_window)


def command(rest: str) -> str | None:
    """"/job window" and "/job close"; None for everything else of /job and while the window is off. Not needed as a hook
    either: jobs.command passes these two words on."""
    word = rest.strip().lower()
    if _now is None or not _now.level or word not in ("window", "open", "close"):
        return None
    try:
        return _now.close_window() if word == "close" else (_now.open_window() or "The job window opens.")
    except ValueError as ex:
        return str(ex)[:1].upper() + str(ex)[1:] + "."


def feed(shot: dict, body: int = 3) -> bool:
    """HOOK: ds/server.py, where crafting.feed is called."""
    return _now is not None and _now.feed(shot, body)
