"""The game's own mail window, fed from the server's letters (ds/world/mail.py). OFF BY DEFAULT.
SEEN on 23 December 2026: `icon` (run 093213, picture mailicon.png: a white envelope at the left edge of the screen, half
under the corner of the chat box, which is why it was first written down as "no envelope") and `frame` (run 094230,
mailframe.png; in run 094453 the owner opened it at the mailbox). The steps from `inbox` on were in no game.

  ALTA_MAIL_WINDOW=icon      the envelope on the HUD while a letter is unread                                    SEEN
  ALTA_MAIL_WINDOW=frame     that, and the window "Mail" itself, empty (opened by /mail open, or F at the mailbox) SEEN
  ALTA_MAIL_WINDOW=inbox     that, and the game's mailbox part inside the window (search box, buttons), no letters.
                             NEEDS hook 8 (producer.py, in the note): the part is a procedure's, told with who called it
                             and whose it is. Without the hook this step and all after it are left out (a log line).
  ALTA_MAIL_WINDOW=letters   that, and one row for each letter: its subject and its sender. A click on a row takes it
  ALTA_MAIL_WINDOW=page      that, and the page of one letter: title, text, sender, the button Take All. The newest
                             letter is chosen when the window opens (as the game does, at EVERY opening: READ
                             DR_Player_Mail Proxy1 [7] and action [26], SelectedMail = DisplayedMail.Last()), a click
                             on a row chooses another, Take All calls mail.py: things to the backpack, money to the
                             purse. NEEDS hooks 9 and 10 (ds/server.py); without them a click takes, as in `letters`.
                             OURS, because the game's Take All never came in play (0 times on 28 December): a click
                             on the row that the PLAYER chose by a click before takes too. The first click on the
                             letter the window chose by itself only counts as his choosing it (FOUND 28 December:
                             that first click took everything). How to take stands in the letter's own text on its
                             page, and a line on the HUD says it at that first click; the chat has it too, but the
                             owner plays with ALTA_CHAT_MESSAGES=0, which drops such a line. A letter keeps its row
                             when it is chosen (FOUND the same day: it moved up, and the next click hit another
                             letter). When a letter was emptied its page is made anew and says so, with what was in
                             it as grey tiles; a click on it is answered on the HUD and is in the log each time.
  ALTA_MAIL_WINDOW=tiles     that, and what is in a letter as the game's item tiles on its page (drawn grey: the game
                             draws them from the letter's list of "cached attachments"), a paper clip on its row
  ALTA_MAIL_CONTAINER=1      with `tiles`: what the chosen letter still holds is in the letter's own item container, as in
                             the game: coloured tiles in a grid on its page, the game's own Take All takes them all, a
                             right click or a drag onto the backpack takes one, and what was taken is a grey tile.
                             NEW FORM, in no game yet, and a wrong form can close the game: off by default, try it in a
                             hidden game first; see "The letter's item container" below. Needs ALTA_MAIL, the HUD and the
                             backpack as they are by default. Off, or when it cannot be sent (no room in the messages,
                             another layout): the grey tiles of `tiles`, as before.
  ALTA_MAIL_WINDOW=1         means icon
  ALTA_MAIL_WINDOW_LINK      how a procedure's part names its two ends (READ 148b0ad80; which end is which is INFERRED):
                             not set = ScriptPlayerId is the caller, SourceInstanceId the script that defines it;
                             swap    = the other way round (ONE run, only if `inbox` crashed or drew nothing);
                             child   = as this file had it before 23 December 15:00: the part as a child of the frame,
                                       needs no hook, cannot do `page`
  ALTA_MAIL_WINDOW_BITS=all  with any step: also the bits of the widgets, of the "for each" states, of the call and of the
                             interfaces are set, as a real server has them. NOT SEEN: no script of the body ever got such a bit
                             from this server. Default (not set): only the bits that were SEEN to be taken from the server:
                             the outcome of a condition (panels.py, windows.py: eight windows) and the link of a started part
                             (purse.py: bit 0 of the money lines). The inventory (703) draws its frame, its backpack and its
                             money lines with bit 0 alone (SEEN); its widget bits 2, 3 and its "for each" bit 4 are never sent.
  ALTA_MAILBOX=1             a mailbox 4 m in front and 2.5 m to the right of the start ("400,250[,up[,yaw]]" = somewhere
                             else). F near it opens the window. A switch of its own: a thing in the world.
Each step holds the ones before it. TRY EACH STEP ALONE, in this order: every one sends something the game never got from
this server. Without ALTA_MAIL_WINDOW nothing is added and the server's bytes are the same as before. Letters need ALTA_MAIL=1.

How the real game does it (READ, emulator_out/swarm4/game-side/reader/out/DR_Player_Mail.txt, DR_MailManager.txt, DR_Mail.txt,
DR_Component_Mailbox.txt):
- DR_Player_Mail (script 1403) is on the player's body. Its state 2 asks "has any of my mail managers a letter I did not
  read", state 3 below it is the widget WBP_StatusIcon_NewMail in the HUD's row of status icons.
- The window is opened in two ways. A mailbox in the world (DR_Component_Mailbox, 1923) runs its part Proxy0 (4831) on whoever
  used it; that part reads a variable of the mailbox itself. Or the console command Mail.Show in the part RootScript_Cheats
  (1535) of 1403, which runs under state 4 "cheats are enabled" and reads only its own variables. This file sends the second:
  everything stays on the body, and the link to the starter is "an instance of the same entity", which the server writes
  already (the money lines, purse.py, SEEN). The mailbox that stands in the world is only a picture; the server sees the F.
- Both ways put the frame WBP_StandardPanel with the game's own title Text("GameUI","PanelHeader.Mail") into the HUD's window
  layer and then call the procedure GetMailBoxInterface: part Proxy1 (4833) of 1403. It makes WBP_Mailbox (state 12) and one
  list for each mail manager (state 17, part RootScript_EachInbox, 4695), and in it one row for each letter (state 2 of
  that part, part RootScript_EachMail, 3509): Title and From come from the letter's own script.
- A letter is a thing of its own, recipe DR_Mail, script 189: Info is a record MailInfo (Title, Body, Sender,
  SenderNameOverride ...). The manager is DR_MailManager (1038), made on the body by state 0 of 1403: Mail is the list.

Where each number is READ or MEASURED (reader = the folder above; layouts = alta-local-server/data/script_state.json):
  1403: 6 states + 1 action, 4 bits, 1 variable (MailManagers)          reader DR_Player_Mail.txt, RootScript; layouts
  1535, 4833, 4695, 3509 are the parts Cheats, Proxy1, EachInbox, EachMail  MEASURED: producer.ds_asset_id of
        "<DR_Player_Mail>:<part>_Compiled" is record 1535 / 4833 / 4695 / 3509 of data/Alta.adic, and all four layouts are
        recorded. (The reader prints "NetId none" for three of them; the dictionary has them.) So no number is announced
        for a script here.
  their variables, bits, states                                          reader, the part's own block (member "sim")
  1256 = STUI_EMail, what the list of open windows holds                 reader index.tsv, line of STUI_EMail
  539, 10 members = MailInfo in the game-wide list of records            emulator_out/ghidra/out/step6/i1items/global_types.json
        (members Title 0, Body 1, Sender 2, SenderNameOverride 3 ...; the same order as reader all_STU.txt, STU_MailInfo)
  the copies of a "for each index" (state 5 of 1403)                     READ emulator_out/ghidra/out/step6/tipwidget/1472c5b40.c:
        per copy a 1, the instance number as a 16-bit difference, the index as 111 = 0 | 0 + 4 bits | 10 + 8 | 110 + 32; then 0
  the copies of a "for each entity" (state 17 of 4833, state 2 of 4695)  READ emulator_out/ghidra/out/step6/mailbox/1472c8480.c:
        the same function as the money lines' (q1money/1472c86f0.c, SEEN working) with the value type 2477885e,
        FDSPropertyValue_FEntityId {Value}, in place of 78f11ccb (types_live.txt lines 1654 and 1618)
  a Text is three members, FileId, StringKey, IsFormattedString          types_live.txt lines 3096 to 3099 (challenge_window.py)
  4143 = the mesh of DCR_Mailbox_Tier1                                   alta-local-server/data/trade.json, "mailbox_tier1"

What the two runs showed, and what is still INFERRED (one step each: a run has to show it):
  icon     SEEN: the envelope draws with the condition's bit 1 alone, the widget's bit 2 is not needed. It sits at the left
           edge at mid height, where the chat box begins. The game's own sound for it is a one-off action and is not sent.
  frame    SEEN: the part 1535 runs with bit 3 of 1403 on although the body has no ICheats; the frame shows with the
           condition's bit 8 alone; the copies of a "for each index" are read as written (1472c5b40).
  inbox    which end of a procedure's part is which (ALTA_MAIL_WINDOW_LINK); which of its bits the server sets: 0
           (procedure in) alone; with ALTA_MAIL_WINDOW_BITS=all also 12 (procedure out), 3 (the widget), 4 (the search box).
  letters  that the game takes a thing made of the bare recipe DR_Mail in Remote mode without a place (the map is one with a
           Guid, Simulated: SEEN); which bit of the two of "Implement in" is on (the first); that a Text with no table shows
           its key as it is (a text made from a plain string has nowhere else to be); an Optional Text; that a row copy
           that is in no list does no harm (the rows are made at the join, before the letters are known).
  page     that the part lives on the body (Self() = the player) and not on the letter; that an entity "in full" is
           Unreal's packed int also when it is not 0; that the button Take All reports "OnTakeAllClicked" on state 2 of the
           part (the form of every other click, client_clicks.jsonl; this one was never recorded); that the button shows
           at all while the letter has no item container.
  tiles    that the item library answers GetItemTileWidget for a bare recipe (it does for the backpack's things: SEEN).

The page of a letter (step `page`), READ reader DR_Mail.txt, part RootScript_Proxy2 = script 4523 (MEASURED in Alta.adic):
  the procedure GetMailWidget. Its states use Self() for the player (action 7: Self() receives the container procSrc) and
  '^Info' for the letter's own variable, and the reader prints "DefiningEntityVar: procSrc" at 155 procedures in 92 files. So the part is an
  instance ON THE BODY whose other end is the letter, another entity. How the two ends are written is READ
  (emulator_out/ghidra/out/step6/dsread/148b0ad80.c, called twice in syncjob/148b07e50.c lines 552 to 581): an entity is
  one bit for each of the known ones (ScriptPlayerId: this entity; SourceInstanceId: nobody, then the ScriptPlayerId) and
  else the number in full; the instance the same way with a delta number. write_link below writes that. WHICH END IS WHICH
  is INFERRED from the names: ScriptPlayer() in the game's scripts is the thing that plays a script on somebody else, so
  the caller; "procSrc" and GetScriptSourceEntity (types_live.txt line 6146) are the source, so the definer.
  The text of the letter is a third announced text; it is only told for the chosen letter, whose thing is made anew for it.
Tiles (step `tiles`), READ DR_Mail.txt parts RootScript_Proxy3 and RootScript_EachCachedAttachment: both are "predicting
  client only", the game runs them by itself. For each record of the letter's CachedAttachments that is not in the letter's
  item container it asks the item library for a tile of Attachment.Item (the recipe) with Attachment.Stack.Count. So a list
  of records CachedItemInfo (155) = {Item: ItemInfo (493) {DCR}, Stack: ItemStack (497) {Count}} is enough for a tile; the
  game draws these desaturated, they are its "already taken" tiles. A list of records in a variable is SEEN (hud_status.py,
  run 092824; people.py). Money has no tile: it is named in the text.
Without ALTA_MAIL_CONTAINER the letter has no item container: no coloured tiles, and the game's Take All may find nothing
  to take by itself; the server does the taking when the click arrives.

The letter's item container (ALTA_MAIL_CONTAINER=1, 28 December 2026; the owner's note 75). READ, reader DR_Mail.txt,
DR_Player_Mail.txt, DR_Component_ItemContainer.txt and DR_Component_PlayerCommands.txt:
- RootScript [5], [6]: while ClearStorage is not set the letter makes itself a DR_Component_ItemContainer (script 24) with 10
  slots, as a grid. [2] hands out HasUnclaimedAttachments = "it has a container that is not empty" and UnclaimedAttachments =
  what its ledger holds: the game reckons both itself from the container. [8], [9], [13]: once the letter is no draft and the
  container is empty, ClearStorage is set and the container is gone.
- DR_Player_Mail Proxy1 [1], [2]: while the mailbox part runs (the window is open) the letters and the things in them are sent
  to the player and the letters are PREDICTED by the game, which is the mode this server calls Simulated. Script 24 draws
  its grid only in that mode (its state 23, "predicting client only", defines GetWidget: as for the backpack, SEEN).
- Proxy3 of the page (the game runs it alone): if procSrc's container has a ledger it asks that container for its grid
  (GetWidget, empty slots hidden) and puts it into the page's place for unclaimed things. The cached attachments that are in
  no ledger are the grey tiles below it.
- Proxy2 [7]: OnTakeAllClicked is "the player receives the container procSrc". A right click on a tile is the player's
  command Take (TakeGenerator: for every container that is not the own backpack), "the player receives this one slot"; a
  drag onto the backpack is the container's RequestMove. Proxy1 [1] of DR_Mail: nobody can add to a letter that was sent.
- EachMail [3]: a click on a row sets SelectedMail and does nothing else.
HOW IT IS SENT. Only the chosen letter has it, and only while the window is open (OURS: each thing in it is a thing of the
game in every message; the real game sends those of all letters). For that time the letter's thing is made anew as a
Simulated one that goes with the body's script data (as the backpack and what is in it): script 189 in its Simulated layout
(9 variables: Info 0, InitMailData 1, CachedAttachments 2, ReadBy 5; no bit set: its one condition, ClearStorage, is
false; ALTA_MAIL_WINDOW_BITS=all sets the two interface bits of the Remote form) and script 24 as its second script,
with the values and the two bits the backpack's own has (SEEN) and the letter's ledger of 10 slots.
InitMailData is the same record as Info (READ [11], [12]: a letter that was not saved copies it over Info). Each stack is
a thing as the backpack's are, with a number of the loot window's tiles (loot_panel.NUMBERS), and is named by the ledger
when the game has had it for a moment (give.there). The things are made FIRST, and until the ledger can name them all (0.6 s at
most) the letter stays the plain Remote thing and its page waits: a letter that is told with an empty container is what [8], [9]
and [13] take the container away for, and [7] lets the game reckon that itself. What is taken goes into the backpack as the thing it is
(give.Giver.using, as out of a box of the loot window) and stands in the backpack's ledger with the same message. The
letter's CachedAttachments name what is in the ledger with the very record the ledger has, so that the game does not draw
it grey as well, and what was taken as before (item and count: grey; mail.Letter.taken). When the letter is empty, when
another letter is chosen and when the window closes, the letter is made anew as the Remote thing it was before.
INFERRED, a hidden game has to show each: that the game takes script 189 as a predicted script from this server at all;
that a container which got none of a recipe's values (InitialSlotCount, GridBased: here they are variables, as for the
backpack) draws its grid; that the button Take All shows and sends OnTakeAllClicked; that a record of the cached list with
an Entity counts as "in the ledger"; that the requests of a tile name the letter's thing.
OURS: the page's own map "unclaimed at the time of opening" is not sent, so a taken thing is grey at once (the game: from the
next opening). Money and recipes have no tile (they are no attachments in the game) and come with the first thing taken. A
row of the list: a click on the row that is chosen takes nothing here, as in the game; a line on the HUD says how to take.
A thing in a letter cannot be dropped, locked or moved inside the letter (the first two READ: not offered for a container
that is not the backpack's; the third OURS).

Numbers announced: 12550 to 12599, each for one text (a subject, a sender, or the text of the chosen letter), given out as
they are needed and kept for the whole server run. Only the texts of the letters that are shown now are in the messages.
Numbers of things: the letters take LETTER_IDS; with ALTA_MAIL_CONTAINER the things in the chosen letter take numbers of
the loot window's tiles (loot_panel.NUMBERS, 13400 to 14399) from the END of that range, each only while no thing has it."""
from __future__ import annotations

import contextlib
import itertools
import logging
import math
import os

from .. import switches

log = logging.getLogger("ds.mail_window")

SWITCH, BOX_SWITCH, BITS_SWITCH = "ALTA_MAIL_WINDOW", "ALTA_MAILBOX", "ALTA_MAIL_WINDOW_BITS"
LINK_SWITCH = "ALTA_MAIL_WINDOW_LINK"
STEPS = ("icon", "frame", "inbox", "letters", "page", "tiles")
NAME = "mail"                                            # its name among the windows (panels.HudPanels.open)
PANEL = 1256                                             # STUI_EMail
HUD, HUD_PANEL_LAYER = 279, 25                           # as windows.py
SIM, REMOTE = 2, 0

PLAYER_MAIL, PLAYER_MAIL_NODES = 1403, 7                 # DR_Player_Mail; its states and actions
MANAGERS = 0
MANAGER_MADE, UNREAD, ICON, CHEATS_ON = 1 << 0, 1 << 1, 1 << 2, 1 << 3
EACH_CHEAT = 5                                           # its "for each index", count 1: the part below
CHEATS = 1535                                            # RootScript_Cheats: Mail.Show and the frame
C_VISIBLE, C_PANEL_WIDGET, C_PANELS_WIDGET, C_MAILBOX_WIDGET, C_ENUM, C_SELECTED, C_SHOWN = 0, 1, 2, 3, 4, 6, 9
C_OPEN, C_FRAME_BIT, C_CALLS = 1 << 8, 1 << 21, 1 << 22  # condition 15, the frame 17, the call of the procedure 18
C_FRAME, X_BUTTON = 17, "OnClosed"
INBOX, INBOX_NODES = 4833, 42                            # RootScript_Proxy1: GetMailBoxInterface
I_VISIBLE, I_STICKY, I_DISPLAYED, I_WIDGET = 1, 2, 4, 6
I_IN, I_WIDGET_BIT, I_SEARCH, I_EACH, I_OUT = 1 << 0, 1 << 3, 1 << 4, 1 << 8, 1 << 12
I_MAILBOX, I_EACH_INBOX = 12, 17                         # the state with WBP_Mailbox; "for each mail manager"
I_SELECTED_WIDGET, I_SELECTED = 7, 9                     # its variables SelectedMailWidget, SelectedMail
I_HAS_SELECTED, I_CALLS_PAGE = 1 << 9, 1 << 10           # condition 20 "if SelectedMail"; the call of GetMailWidget, 21
PAGE = 4523                                              # DR_Mail:RootScript_Proxy2, the procedure GetMailWidget
P_WIDGET, P_SRC = 1, 2                                   # its variables MailWidget, procSrc (0 is a map, never sent)
P_IN, P_NOT_DRAFT, P_WIDGET_BIT, P_CLIENT, P_OUT = 1 << 0, 1 << 1, 1 << 2, 1 << 3, 1 << 4
P_MAIL, TAKE_ALL = 2, "OnTakeAllClicked"                 # the state with WBP_Mailbox_Mail, and its button's event
EACH_INBOX, EACH_INBOX_NODES = 4695, 9
E_LIST, E_WIDGET, E_MANAGER = 0, 2, 3
E_LINK, E_WIDGET_BIT, E_EACH = 1 << 0, 1 << 1, 1 << 2
E_LIST_WIDGET, E_EACH_MAIL = 0, 2
EACH_MAIL = 3509
M_MAIL, M_LINK, M_ROW_BIT, M_ROW, CLICKED = 0, 1 << 0, 1 << 1, 0, "Clicked"
MANAGER = 1038                                           # DR_MailManager, on the body
G_MAIL, G_OWNERS = 1, 3
G_OWNED = 1 << 5                                         # the condition "it has owners"
G_BITS = 1 << 0 | 1 << 1 | G_OWNED                       # interface in, interface out, and that (ALTA_MAIL_WINDOW_BITS=all)
LETTER, LETTER_RECIPE = 189, "/Game/Alta/Gameplay/Systems/Mail/DR_Mail.DR_Mail"
L_INFO = 0
L_BITS = 1 << 0 | 1 << 2                                 # interface in (the first of its two bits), interface out
MAIL_INFO, MAIL_INFO_MEMBERS, TITLE, SENDER_NAME = 539, 10, 0, 3
BODY, IS_DRAFT = 1, 7                                    # two more members of MailInfo
L_ATTACHED, L_READ_BY = 1, 4                             # the letter's CachedAttachments and ReadBy, as Remote
CACHED_ITEM, ITEM_INFO, ITEM_STACK = (155, 2), (493, 2), (497, 9)    # records: {Item, Stack}, {DCR, Quality}, the stack
CI_ITEM, CI_STACK, II_DCR, IS_COUNT, IS_PICKED_UP = 0, 1, 0, 1, 3
RECORDS = "14d401fb8"                                    # the kind "a list of records"

# (script, mode) -> (members, bits) as this file was written for; and the kinds of the members it writes.
LIST, ASSETS, STRUCT = "14d3f93d0", "14d3e92e0", "14d394fa0"
SHAPES = {"icon": {(PLAYER_MAIL, SIM): (1, 4, {MANAGERS: (16, LIST)})},
          "frame": {(CHEATS, SIM): (10, 23, {C_VISIBLE: (16, ASSETS), C_PANEL_WIDGET: (12, STRUCT), C_PANELS_WIDGET: (12, STRUCT),
                                             C_MAILBOX_WIDGET: (16, STRUCT), C_ENUM: (8, STRUCT), C_SELECTED: (4, STRUCT)})},
          "inbox": {(INBOX, SIM): (15, 13, {I_VISIBLE: (16, LIST), I_STICKY: (16, LIST), I_DISPLAYED: (16, LIST),
                                            I_WIDGET: (12, STRUCT)})},
          "letters": {(EACH_INBOX, SIM): (4, 3, {E_LIST: (16, LIST), E_WIDGET: (12, STRUCT), E_MANAGER: (4, STRUCT)}),
                      (EACH_MAIL, SIM): (1, 2, {M_MAIL: (4, STRUCT)}),
                      (MANAGER, SIM): (4, 10, {G_MAIL: (16, LIST), G_OWNERS: (16, LIST)}),
                      (LETTER, REMOTE): (6, 11, {L_INFO: (112, STRUCT)})},
          "page": {(PAGE, SIM): (3, 5, {P_WIDGET: (12, STRUCT), P_SRC: (4, STRUCT)}),
                   (INBOX, SIM): (15, 13, {I_SELECTED_WIDGET: (12, STRUCT), I_SELECTED: (4, STRUCT)})},
          "tiles": {(LETTER, REMOTE): (6, 11, {L_ATTACHED: (16, RECORDS), L_READ_BY: (16, LIST)})}}

SLOTS = 4                                                # rows that can be shown at once: each letter is in every message
LETTER_IDS = (*range(9100, 9120), *range(9202, 9240), *range(9242, 9280), *range(9320, 9400))    # the numbers of the letters' things, each used
                                                         # once in a game. Others use 9120 on (sound), 9160 on (barrel), 9200 and 9201
                                                         # (melee_sound), 9240 and 9241 (pickup), 9280 on (prompts)
TEXT_FIRST, TEXT_LAST = 12550, 12599                     # project-status/05-entity-sync/ANNOUNCING_NUMBERS.md
SUBJECT_LETTERS, SENDER_LETTERS = 40, 24                 # an announced text is in every message: short ones only
BODY_LETTERS = 110                                       # the text of the chosen letter, with what it holds
PAGE_WAIT = 20                                           # frames a letter's thing is in the world before a part hangs on it
TILES = 4                                                # item tiles on a page at most
TILE_ROOM, PAGE_ROOM = 370, 100                          # bits one tile adds to a letter's first message; IsDraft and ReadBy (MEASURED, test)
LETTER_ROOM = 600                                        # bits a letter's thing takes in a message with its script data: 562, rounded up (MEASURED, test)
HOLD_SWITCH = "ALTA_MAIL_CONTAINER"                      # the chosen letter's own item container: see the top
CONTAINER, C_SLOTS = 24, 10                              # DR_Component_ItemContainer; READ DR_Mail [6]: InitialSlotCount 10
LS_INFO, LS_INIT, LS_ATTACHED, LS_READ_BY = 0, 1, 2, 5   # the letter's variables as Simulated (reader DR_Mail.txt, column sim)
HELD_SHAPES = {(LETTER, SIM): (9, 11, {LS_INFO: (112, STRUCT), LS_INIT: (112, STRUCT), LS_ATTACHED: (16, RECORDS),
                                       LS_READ_BY: (16, LIST)}),
               (CONTAINER, SIM): (29, 45, {})}           # as inventory.py writes the backpack's own (SEEN)
HOW_PLAIN = "click it once more to take what it holds, or say /mail take."       # OURS, see the top: step `page`
HOW_HELD = "Take All takes what it holds, a right click on a thing takes that one."
EMPTY = "Nothing is in it."
# The same on the HUD, 60 letters at most (hud_status.LETTERS), and at the end of the chosen letter's own text (OURS)
HUD_PLAIN, HUD_HELD = "Click the letter once more to take what it holds", "Take All takes it all, a right click takes one thing"
HUD_EMPTY, HUD_LEFT = "Nothing is in this letter any more", "Not all of it can be taken: the rest stays in the letter"
PAGE_HOW, PAGE_EMPTY = "Click its row twice to take it.", "Nothing is in it any more."
MAILBOX_MESH, MAILBOX_AT = 4143, (400.0, 250.0, 0.0, 180.0)
KEYS, REACH = frozenset((25, 47)), 300.0                 # IA_Interact (F) and IA_PickUp, as loot.py; units

_texts: dict[str, int] = {}                              # text -> its number, for the whole server run
_parts: dict = {}                                        # what with_copies put on the body: {"cheats": n, ..., "rows": [n]}
_now = None                                              # the Window of the newest join
_paged = False                                           # with_page was called: hooks 9 and 10 are in ds/server.py


# ---- the switch --------------------------------------------------------------------------------------------------
def level(text: str | None = None) -> str:
    """"" (off) or the step out of STEPS that ALTA_MAIL_WINDOW names."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    if text in ("", "0", "off", "no", "false"):
        return ""
    if text in ("1", "on", "yes", "true"):
        return STEPS[0]
    if text in STEPS:
        return text
    log.warning("%s=%r is none of %s: it stays off", SWITCH, text, ", ".join(STEPS))
    return ""


def all_bits() -> bool:
    """ALTA_MAIL_WINDOW_BITS=all: every bit as a real server has it. Default: conditions and links only, the SEEN way."""
    return switches.text(BITS_SWITCH).strip().lower() == "all"


def link_way() -> str:
    """"" (the caller plays it, the definer is its source), "swap" or "child": ALTA_MAIL_WINDOW_LINK."""
    text = switches.text(LINK_SWITCH).strip().lower()
    return text if text in ("swap", "child") else ""


_link_hook: list = []


def links_known() -> bool:
    """producer.encode_ds_payload writes state["link"] (hook 8 of the note is in). Asked once."""
    if not _link_hook:
        from . import producer
        told = [producer.encode_ds_payload([(2, PLAYER_MAIL, more)], producer.DS_SYNC_SIMULATED).to_bytes()
                for more in ({"parent": 1}, {"parent": 1, "link": (3, (3, 1), (3, 7))})]
        _link_hook.append(told[0] != told[1])
        if not _link_hook[0]:
            log.warning("[MAIL WINDOW] ds/world/producer.py does not write a procedure's two ends (hook 8 of mailbox.md is "
                        "not in): the steps from `inbox` on are left out; %s=child sends the old form", LINK_SWITCH)
    return _link_hook[0]


def has(step: str, now: str | None = None) -> bool:
    """The step `step` is switched on (a later step holds the earlier ones), its layouts are the recorded ones, and from
    `inbox` on the server's writer knows the form of a procedure's part."""
    now = level() if now is None else now
    if not now or STEPS.index(step) > STEPS.index(now) or kinds_fit(step):
        return False
    if STEPS.index(step) >= STEPS.index("page") and link_way() == "child":
        return False                                     # a part of another entity cannot be told as a child
    return STEPS.index(step) < STEPS.index("inbox") or link_way() == "child" or links_known()


def write_link(p, link) -> None:
    """The two ends of a script instance that a procedure made: `link` is (this entity, (entity, instance) of its
    ScriptPlayerId, (entity, instance) of its SourceInstanceId). READ 148b0ad80 with 148b07e50 lines 552 to 581: for the
    first the one known thing is (this entity, instance 0); for the second the known ones are nobody and the first. An
    entity or an instance is a 0 after as many 1s as known things were passed over, or all 1s and then the number: the
    entity as Unreal's packed int (as the "nobody" of every root script is written already), the instance as a delta
    number. Between the two one bit, bLifetimeBoundByState: 0, as for the copies of a "for each" (SEEN, purse.py).
    HOOK 8: ds/world/producer.py, encode_ds_payload."""
    from .inventory import write_int_packed
    from .producer import _write_int_delta
    this, (player, played_by), (source, defined_by) = link
    if not (this and player and played_by):
        raise ValueError("a procedure's part needs the instance that called it")
    if player == this:
        p.write_bit(0)                                   # ScriptPlayerId.Entity: this entity
    else:
        p.write_bit(1)
        write_int_packed(p, player)
    p.write_bit(1)                                       # ScriptPlayerId.Instance: in full
    _write_int_delta(p, played_by)
    p.write_bit(0)                                       # bLifetimeBoundByState
    for mine, theirs, full in ((source, player, lambda: write_int_packed(p, source)),
                               (defined_by, played_by, lambda: _write_int_delta(p, defined_by))):
        if not mine:
            p.write_bit(0)                               # nobody
        elif mine == theirs:
            p.write_bit(1)                               # the same as the ScriptPlayerId's
            p.write_bit(0)
        else:
            p.write_bit(1)
            p.write_bit(1)
            full()


def _shape(netid: int, mode: int) -> dict | None:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    if not 0 <= netid < len(sim.ADIC_RECORDS) or not isinstance(sim.ADIC_RECORDS[netid], int):
        return None
    return script_state.state_for(sim.ADIC_RECORDS[netid], mode)


_fit: dict[str, str] = {}


def kinds_fit(step: str) -> str:
    """"" when the recorded layouts of this step and of those before it are what this file was written for; else what is
    different. A value of another kind than the game expects crashes it, so then the step is left out."""
    if step in _fit:
        return _fit[step]
    why = ""
    for name in STEPS[:STEPS.index(step) + 1]:
        for (netid, mode), (members, bits, kinds) in SHAPES[name].items():
            shape = _shape(netid, mode)
            if shape is None:
                why = f"the layout of script {netid} is not recorded (data/script_state.json)"
            elif (shape.get("var_members"), shape.get("branch_bits")) != (members, bits):
                why = f"script {netid} has another layout than the one this was written for"
            elif any(tuple((shape.get("var_kinds") or [])[m]) != kind for m, kind in kinds.items()):
                why = f"a variable of script {netid} is of another kind than this was written for"
            if why:
                break
        if why:
            break
    _fit[step] = why
    if why:
        log.warning("[MAIL WINDOW] %s=%s is left out: %s", SWITCH, step, why)
    return why


def held_fit() -> str:
    """"" when the Simulated layouts of the letter and of the item container are the recorded ones ALTA_MAIL_CONTAINER was
    written for; else what is different: then the container is left out."""
    if "held" not in _fit:
        why = ""
        for (netid, mode), (members, bits, kinds) in HELD_SHAPES.items():
            shape = _shape(netid, mode)
            if shape is None or (shape.get("var_members"), shape.get("branch_bits")) != (members, bits) \
                    or any(tuple((shape.get("var_kinds") or [])[m]) != kind for m, kind in kinds.items()):
                why = f"script {netid} is not recorded as Simulated with the layout this was written for"
                break
        _fit["held"] = why
        if why:
            log.warning("[MAIL WINDOW] %s is left out: %s", HOLD_SWITCH, why)
    return _fit["held"]


# ---- texts -------------------------------------------------------------------------------------------------------
def plain(text, most: int) -> str:
    """A text as it can be announced: plain letters, one line, not long."""
    text = " ".join("".join(c if " " <= c <= "~" else " " for c in str(text or "")).split())
    return text[:most].strip()


def text_number(text: str) -> int | None:
    """The number this text is told to the game by; None when there is no text or no number left."""
    if not text:
        return None
    if text not in _texts:
        if TEXT_FIRST + len(_texts) > TEXT_LAST:
            return None
        _texts[text] = TEXT_FIRST + len(_texts)
    return _texts[text]


class PlainText:
    """A text that is in none of the game's tables, as a Text value (Alta::FDSText, member by member): FileId is left
    empty, StringKey is the text by its announced number, IsFormattedString is not set."""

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


class Unset:
    """A yes-or-no member told as "changed, to no": the game's start value of MailInfo.IsDraft is yes (READ reader
    DR_Mail.txt, Info), and whether a new thing's record starts from that or from nothing is not known. The same form as a
    "yes" (Asker.value), with the other bit."""

    def write_delta(self, p) -> int:
        from .producer import TAG_PRIM
        p.write_bits(TAG_PRIM, 32)
        p.write_bit(0)
        return 0


def dictionary_number(asset: str) -> int | None:
    """The number of an asset path in the game's dictionary (data/Alta.adic); None when it is not in it."""
    from . import sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return sim.name_to_netid(asset)


def recipe_of(key: str) -> int | None:
    """The dictionary number of an item's recipe; None: it has none, and so no tile."""
    from .inventory import ITEMS
    return dictionary_number(ITEMS[key]["asset"]) if key in ITEMS else None


def tiles_of(letter, taken: bool = False) -> list:
    """[(dictionary number of the item's recipe, how many)] of what a letter holds, for the item tiles. Money and things
    whose recipe has no number get no tile. `taken` (ALTA_MAIL_CONTAINER): and of what was taken out of it, after those."""
    out = []
    rows = list(getattr(letter, "items", ()) or ()) + (list(getattr(letter, "taken", ()) or ()) if taken else [])
    for key, count in rows:
        number = recipe_of(key)
        if number is not None and len(out) < TILES:
            out.append((number, float(count)))
    return out


def grey_tiles(tiles) -> list:
    """[(recipe, how many)] as records CachedItemInfo that name no thing: the game draws such a tile grey (see the top)."""
    from .inventory import AssetRef, StructOf
    return [StructOf(*CACHED_ITEM, {CI_ITEM: StructOf(*ITEM_INFO, {II_DCR: AssetRef(recipe)}),
                                    CI_STACK: StructOf(*ITEM_STACK, {IS_COUNT: count, IS_PICKED_UP: True})})
            for recipe, count in tiles]


def holds(letter) -> str:
    """"Holds: 5 cash, 2 potato": money has no tile, and without the step `tiles` nothing has."""
    parts = [f"{amount:g} {kind}" for kind, amount in (getattr(letter, "money", None) or {}).items()]
    parts += [f"{count:g} {key}" for key, count in getattr(letter, "items", ()) or ()]
    parts += [f"recipe {key}" for key in getattr(letter, "recipes", ()) or ()]
    return "Holds: " + ", ".join(parts) + "." if parts else ""


# ---- what a "for each" is told about its copies ------------------------------------------------------------------
def index_copies(copies: list):
    """[(instance number, index)] for a "for each index" state (READ 1472c5b40)."""
    from .producer import BitWriter, _write_int16_delta
    w, before = BitWriter(), 0
    for number, index in copies:
        w.write_bit(1)                                   # one more
        _write_int16_delta(w, number - before)
        before = number
        if index == 0:
            prefix, width = (1, 1, 1), 0
        elif index < 1 << 4:
            prefix, width = (0,), 4
        elif index < 1 << 8:
            prefix, width = (1, 0), 8
        else:
            prefix, width = (1, 1, 0), 32
        for bit in prefix:
            w.write_bit(bit)
        if width:
            w.write_bits(index, width)
    w.write_bit(0)
    return w


def entity_copies(copies: list):
    """[(instance number, entity)] for a "for each entity" state (READ 1472c8480). Written as purse.copies_list writes an
    asset's, with the entity's one member Data where the asset's 8 bytes are."""
    from .inventory import Asker, EntityRef
    from .producer import BitWriter, _write_int16_delta
    w, before = BitWriter(), 0
    for number, entity in copies:
        w.write_bit(1)                                   # one more
        _write_int16_delta(w, number - before)
        before = number
        w.write_bit(1)                                   # the value changed (a generic delta against nothing)
        q = Asker(w)
        for _ in range(3):                               # the struct, element 0, its member Value
            q.yes()
        q.noes = EntityRef(int(entity)).write_delta(w)   # Data: 'Prim' and the number
        q.yes()                                          # the end
    w.write_bit(0)
    return w


# ---- the chosen letter's item container (ALTA_MAIL_CONTAINER) -----------------------------------------------------
class LetterSlots:
    """The chosen letter's container as item_moves.py sees one: `slots`, `locked`, `kind`."""
    kind = {"slot_count": C_SLOTS}
    locked = frozenset()                                 # READ: only the own backpack has soft locks

    def __init__(self, held) -> None:
        self.held = held

    @property
    def slots(self) -> dict:
        return {n: (stack.entity or 0, stack.key, stack.count) for n, stack in self.held.tiles.items()}


class Held:
    """What the chosen letter still holds, as the tiles of its item container, for as long as the window shows it. The
    tiles and their things are kept as loot_panel.LootPanel keeps those of an open box (SEEN in play, 28 December), whose
    Stack and Lent these are: a thing that is taken goes into the backpack as the thing it is."""

    def __init__(self, window, letter) -> None:
        self.window, self.letter = window, letter
        self.world, self.server = window.world, window.server
        self.bag, self.giver = window.world.bag, window.server.giver
        self.entity: int | None = None                   # the letter's thing: the container is its second script
        self.cost = 0                                    # what that thing takes of a message at most
        self.tiles: dict = {}                            # slot -> loot_panel.Stack
        self.first: int | None = None                    # the slot something is taken from now: that tile gets smaller
        self._bits: dict[int, int] = {}                  # what each thing in it takes of a message, with its row
        self._ready: set[int] = set()                    # those the game has had for long enough to be named
        self._out = window.out                           # loot_panel.Lent: tools and weapons that left with their number
        self._cut()

    def _left(self) -> dict:
        """What the letter still holds: {kind: how many}."""
        left: dict = {}
        for key, count in self.letter.items:
            left[key] = left.get(key, 0.0) + float(count)
        return left

    def _cut(self) -> None:
        """What the letter holds and no tile shows yet, cut into the game's stacks, goes into the free slots."""
        from .item_moves import most
        from .loot_panel import Stack
        free = [n for n in range(C_SLOTS) if n not in self.tiles]
        for key, count in self._left().items():
            high = float(most(key)) if recipe_of(key) is not None else 0.0
            more = count - sum(stack.count for stack in self.tiles.values() if stack.key == key)
            while more > 1e-9 and high > 0 and free:
                self.tiles[free.pop(0)] = Stack(key, min(more, high))
                more -= min(more, high)

    def here(self) -> bool:
        return (self.window.held is self or self.window.coming is self) and self.window.here() and self.world.bag is self.bag

    def named(self) -> bool:
        """The ledger can name every thing that was made for it: now the letter can go out with its container."""
        made = [stack.entity for stack in self.tiles.values() if stack.entity is not None]
        return bool(made) and self._ready.issuperset(made)

    def may_share(self) -> bool:
        return False                                     # OURS: a part of a tile is a thing of its own (ALTA_LOOT_SPLIT is the loot window's)

    def slots(self) -> LetterSlots:
        return LetterSlots(self)

    # -- the things in the game --
    def _add(self, key: str) -> int | None:
        """One thing more in the game, made as the backpack makes its own. -> its number; None: no room, or no number."""
        from . import give, loot_panel, producer
        world, prod, bag, window = self.world, self.world.producer, self.bag, self.window
        if window.numbers is None:                       # from the end of the loot window's numbers: its own count from the start
            window.numbers = itertools.cycle(reversed(loot_panel.NUMBERS))
        kept = give.carried_numbers(bag) | self._out
        for panel in (loot_panel._now, loot_panel._other):
            kept |= getattr(panel, "_out", set())
        number = next((n for n in itertools.islice(window.numbers, len(loot_panel.NUMBERS))
                       if n not in prod.entities and n not in kept), None)
        if number is None:
            return None
        appear = max(1, prod.frame_index + 1)
        producer.try_out([bag._entity(number, key, appear)])
        bits = self.giver._bits_of(bag, number, key, appear) + give.ROW_BITS
        if world.room_bits is not None:
            if world.used_bits(wild=False) + bits + world.THING_BITS > world.room_bits:
                return None
            world.room_bits -= bits
        entity = bag._entity(number, key, appear)
        entity.ds_leader = self.giver.body_id            # the game replays the player and what is predicted with him together
        prod.add_entity(entity)
        self._bits[number] = bits
        return number

    def fill(self) -> list:
        """A thing for every tile, as far as the messages have room. -> the new ones."""
        new = []
        for stack in self.tiles.values():
            if stack.entity is None:
                try:
                    stack.entity = self._add(stack.key)
                except Exception as ex:  # noqa: BLE001 - this one has no tile; Take All gives it all the same
                    log.info("[MAIL WINDOW] %s has no tile: %s: %s", stack.key, type(ex).__name__, ex)
                if stack.entity is None:
                    break
                new.append(stack.entity)
        return new

    def soon(self, numbers) -> None:
        """The ledger names them as soon as the game has them, and after loot_panel.BEFORE seconds in any case."""
        from . import give
        from .loot_panel import ASK, BEFORE
        world, numbers = self.world, list(numbers)
        until = world.clock + BEFORE

        def look() -> None:
            if not self.here():
                return
            if world.clock >= until - 1e-6 or give.there(self.server, numbers):
                self._ready |= {n for n in numbers if n in self._bits}
                if self.window.coming is self:
                    self.window.sync()                   # the letter goes out with its container now (_prepare)
                else:
                    self.window.changed()
            else:
                world.at(min(until, world.clock + ASK), look)
        world.at(min(until, world.clock + ASK), look)

    def drop(self, numbers) -> None:
        """These things leave the game, a moment after the last message that names them. Their room is free at once."""
        from .loot_panel import AFTER
        world, prod, giver, bag = self.world, self.world.producer, self.giver, self.bag
        gone = [n for n in numbers if n in self._bits]
        for n in gone:
            self._ready.discard(n)
            bits = self._bits.pop(n)
            if world.room_bits is not None:
                world.room_bits += bits

        def leave() -> None:
            for n in gone:
                if n in giver._bits:                     # the backpack has it meanwhile: it goes when that has not (give._tidy)
                    continue
                prod.remove_entity(n)
                bag.live.pop(n, None)
        if gone:
            world.at(world.clock + AFTER, leave)

    def release(self) -> None:
        """The container is shown no longer: what is still in it leaves the game (the letter keeps it)."""
        self.drop(list(self._bits))
        self.tiles = {}

    # -- taking --
    def lend(self, slot: int | None = None, whole: bool = True):
        """What give.Giver.using takes over: the tile in this slot (not `whole`: a part of it goes), None: every tile."""
        from .loot_panel import Lent
        if slot is None:
            return Lent(self, list(self.tiles.values()))
        stack = self.tiles.get(slot)
        return Lent(self, [stack] if stack is not None and whole else [], None if whole else stack)

    def settle(self) -> None:
        """What the letter holds no more leaves its tiles: first from the tile that was clicked, then from the last ones.
        What it holds beyond its ten tiles moves up into the free ones, and a tile whose thing went gets a new one."""
        left = self._left()
        first, self.first = self.first, None
        gone = []
        for key in {stack.key for stack in self.tiles.values()}:
            mine = sorted((n for n, stack in self.tiles.items() if stack.key == key), key=lambda n: (n == first, n))
            over = sum(self.tiles[n].count for n in mine) - left.get(key, 0.0)
            while over > 1e-9 and mine:
                stack = self.tiles[mine[-1]]
                off = min(stack.count, over)
                stack.count, over = stack.count - off, over - off
                if stack.count <= 1e-9:
                    del self.tiles[mine.pop()]
                    if stack.entity is not None:         # it did not go along (it topped up a stack of the backpack)
                        gone.append(stack.entity)
        self.drop(gone)
        self._cut()
        if self.giver.lent is None:                      # not while the backpack takes them over (give.Giver.using)
            new = self.fill()
            if new:
                self.soon(new)

    # -- what the letter's thing says --
    def scripts(self, info, read_by, every: bool = False) -> list:
        """The letter's two scripts as Simulated: 189 with `info` (its record MailInfo) and the item container with the
        ledger. `every`: as if the ledger named every tile already (the room the thing takes at most)."""
        from . import inventory
        from .inventory import AssetRef, ListOf, Optional_, SlotMap, StructOf, item_stack
        shown = {n: stack for n, stack in sorted(self.tiles.items())
                 if stack.entity is not None and (every or stack.entity in self._ready)}
        # In the ledger: the very record the ledger has, so that it is no grey tile as well (READ Proxy3 [3], ContainsValue).
        cached = [StructOf(*CACHED_ITEM, {CI_ITEM: StructOf(*ITEM_INFO, {II_DCR: AssetRef(recipe_of(stack.key))}),
                                          CI_STACK: item_stack(stack.entity, stack.count)}) for stack in shown.values()]
        cached += grey_tiles(tiles_of(_Taken(self.letter)))
        values = {LS_INFO: info, LS_INIT: info}
        if cached:
            values[LS_ATTACHED] = ListOf(*cached)
        if read_by is not None:
            values[LS_READ_BY] = read_by
        size, used = float(C_SLOTS), float(len(shown))
        named = {"Ledger": SlotMap({n: item_stack(stack.entity, stack.count) for n, stack in shown.items()}),
                 "AvailableSlotCount": Optional_(size - used), "BaseSlotCount": Optional_(size), "SlotCount": Optional_(size),
                 "OccupiedSlotCount": used, "GridBased": True, **inventory._IC_NO_SLOT}
        return [{"id": 1, "script": LETTER, "state": dict(_shape(LETTER, SIM), branch_value=L_BITS if all_bits() else 0,
                                                          var_values=values)},
                {"id": 2, "script": CONTAINER, "state": dict(
                    _shape(CONTAINER, SIM), branch_value=inventory._IC_BRANCH_SIMULATED,
                    var_values={inventory._IC_SIMULATED[name]: value for name, value in named.items()})}]


class _Taken:
    """A letter's `taken` as its `items`, for tiles_of."""

    def __init__(self, letter) -> None:
        self.items = list(getattr(letter, "taken", ()) or ())


# ---- one join ----------------------------------------------------------------------------------------------------
class Window:
    """One for each join (joined makes it). Knows the letters, which of them the game has as things, and the mailbox."""

    def __init__(self, server) -> None:
        self.server = server
        self.world, self.panels = getattr(server, "world", None), getattr(server, "panels", None)
        self._game = getattr(self.world, "things", None)  # sim.new_game makes a new one: then this join is over
        self.level = level()                             # read at the join: the body's scripts were chosen then
        self.rows: dict[int, tuple] = {}                 # letter id -> (slot, entity number, its announced texts)
        self.selected: int | None = None                 # the letter whose page is shown (step `page`)
        self.since: dict[int, int] = {}                  # letter id -> the frame its thing came into the world
        self.waiting = False                             # the page waits for its letter's thing to be there
        self.hung: int | None = None                     # the letter's thing the body was last told its page hangs on
        self.unhung = 0                                  # the frame the body was first written without that page
        self.parked: list = []                           # things that were to go while the page hung on them (_drop_row)
        self.box: int | None = None                      # the mailbox's thing in the world
        self._held: frozenset = frozenset(KEYS)          # a key that is down at the join was not pressed for this
        self._next = iter(LETTER_IDS)
        self.keep: dict[int, int] = {}                   # letter id -> the row it had before its thing is made anew
        self.clicked: int | None = None                  # the letter the PLAYER chose by a click since the window opened
        self.said: set = set()                           # (letter id, what) the chat was told since the window opened
        self.showing = False                             # show() opened it and its closing was not seen yet (tick)
        self.boxed = switches.on(HOLD_SWITCH) and has("tiles", self.level)       # ALTA_MAIL_CONTAINER, read at the join
        self.held: Held | None = None                    # the chosen letter's item container, while the game has it
        self.coming: Held | None = None                  # the same before that: its things are made, the letter is still the plain one
        self.plain: int | None = None                    # the chosen letter whose container could not be sent in this opening
        self.out: set = set()                            # tools and weapons that left a letter with their number
        self.numbers = None                              # the numbers of the things in a letter (Held._add)

    @property
    def mail(self):
        return getattr(self.server, "mail", None)        # mail.Mail, there with ALTA_MAIL=1

    def here(self) -> bool:
        return bool(self.level) and getattr(self.world, "things", None) is self._game

    @property
    def open(self) -> bool:
        return getattr(self.panels, "open", None) == NAME

    def shown(self) -> list:
        """The letters of the game's default list: not read yet, or with something still in them. Oldest first."""
        return [l for l in getattr(self.mail, "letters", ()) if not l.read or l.has_attachments() or l.id == self.selected]

    def unread(self) -> bool:
        return any(not l.read for l in getattr(self.mail, "letters", ()))

    def changed(self) -> None:
        if self.panels is not None:
            self.panels._changed()                       # the body's scripts go out again

    # -- the letters as things --
    def _body(self) -> int:
        return getattr(self.server, "body_entity_id", 0) or getattr(getattr(self.world, "player", None), "entity_id", 0) or 3

    def letter_scripts(self, numbers: tuple, letter=None) -> list:
        """`numbers`: the announced numbers of its subject and its sender and, for the chosen letter, of its text.
        `letter` (from step `page` on): for what it holds and whether it was read."""
        from .inventory import EntityRef, ListOf
        values = {}
        if letter is not None and has("tiles", self.level):
            cached = grey_tiles(self._tiles(letter))
            if cached:
                values[L_ATTACHED] = ListOf(*cached)
            if letter.read:
                values[L_READ_BY] = ListOf(EntityRef(self._body()))
        values[L_INFO] = self._info(numbers, letter)
        state = dict(_shape(LETTER, REMOTE), branch_value=L_BITS, var_values=values)
        return [{"id": 1, "script": LETTER, "state": state}]

    def _tiles(self, letter) -> list:
        """The tiles of a letter that goes out plain. READ Proxy3: what was taken is a grey tile. Without the container what is
        still in it is grey too, so there the taken ones show only when nothing else is in it (OURS)."""
        return tiles_of(letter, self.boxed or not letter.items)

    def _info(self, numbers: tuple, letter=None):
        """The letter's record MailInfo."""
        from .inventory import Optional_, StructOf
        title, sender, body = (tuple(numbers) + (None,))[:3]
        info = {}
        if title is not None:
            info[TITLE] = PlainText(title)
        if sender is not None:
            info[SENDER_NAME] = Optional_(PlainText(sender))
        if body is not None:
            info[BODY] = PlainText(body)
        if letter is not None and has("page", self.level):
            info[IS_DRAFT] = Unset()
        return StructOf(MAIL_INFO, MAIL_INFO_MEMBERS, info)

    def letter_entity(self, number: int, numbers: tuple, appear: int, letter=None):
        """A letter: the bare recipe DR_Mail, no place, Remote. Its script data goes out once."""
        from . import producer, spawns
        asset, instances = producer.ds_asset_id(LETTER_RECIPE), self.letter_scripts(numbers, letter)
        e = producer.Entity(entity_id=number, archetype="DR_Mail", sync_mode=producer.DS_SYNC_REMOTE, appear_frame=appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
            asset, frame_offset=max(0, frame - appear), guid=None)
        sent = producer.SentOnce()

        def ds_data(frame):
            if not sent.due(frame):
                return None
            sent.note(frame)
            return spawns.encode_ds_data(instances, producer.DS_SYNC_REMOTE)
        e.ds_data, e.ds_lost = ds_data, sent.lost
        return e

    def held_entity(self, number: int, numbers: tuple, appear: int, held: Held, every: bool = False):
        """The chosen letter with its item container (ALTA_MAIL_CONTAINER): the same bare recipe, Simulated. Its script data
        goes with the body's, as the backpack's does, and is made anew each time: the ledger may have changed."""
        from . import producer, spawns
        from .inventory import EntityRef, ListOf
        asset, letter = producer.ds_asset_id(LETTER_RECIPE), held.letter
        e = producer.Entity(entity_id=number, archetype="DR_Mail", sync_mode=producer.DS_SYNC_SIMULATED, appear_frame=appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
            asset, frame_offset=max(0, frame - appear), guid=None)
        held.bag._timed(e, lambda offset: spawns.encode_ds_data(
            held.scripts(self._info(numbers, letter), ListOf(EntityRef(self._body())) if letter.read else None, every),
            producer.DS_SYNC_SIMULATED, offset))
        e.ds_leader = held.giver.body_id                 # the game replays the player and what is predicted with him together
        return e

    def _boxes(self, letter) -> bool:
        """This letter's thing is to have its item container now: it can have one, it is chosen and the window is open."""
        return self.showing and letter.id == self.selected and self._boxable(letter)

    def _boxable(self, letter) -> bool:
        """This letter can have its item container: the switch, something in it, no failure in this opening, and the backpack,
        the giver and the item moves of this join there."""
        world, server = self.world, self.server
        return bool(self.boxed and letter.id != self.plain and letter.items and self.pages()
                    and self.mail is not None and getattr(world, "bag", None) is not None and world.bag.mode == SIM
                    and getattr(server, "giver", None) is not None and getattr(server, "item_moves", None) is not None
                    and not held_fit())

    def _prepare(self) -> None:
        """ALTA_MAIL_CONTAINER: the things of the chosen letter are made while the letter is still the plain one (see the top: it
        must not go out with an empty container). When the ledger can name them all, the plain one goes and _add_row makes the
        letter anew with its container."""
        coming = self.coming
        if coming is not None:
            coming.settle()
            if not coming.tiles or not self._boxes(coming.letter):
                self.coming = None
                coming.release()
        letter = self._letter(self.selected)
        if letter is None or not self._boxes(letter):
            return
        if self.coming is None and self.held is None:
            held = None
            try:
                held = Held(self, letter)
                new = held.fill()
                if not new:
                    raise ValueError("the messages have no room for a thing in it" if held.tiles else "nothing in it has a tile")
                self.coming = held
                held.soon(new)
            except Exception as ex:  # noqa: BLE001 - then as without the switch
                self._no_box(letter, held, ex)
        elif self.coming is not None and self.coming.named() and letter.id in self.rows:
            self.keep.setdefault(letter.id, self.rows[letter.id][0])
            self._drop_row(letter.id)

    def _no_box(self, letter, held: Held | None, why: Exception) -> None:
        """This letter goes without its container until another one is chosen or the window opens again."""
        log.warning("[MAIL WINDOW] letter %d has no item container (%s: %s): what it holds is grey tiles",
                    letter.id, type(why).__name__, why)
        self.plain, self.coming = letter.id, None
        if held is not None:
            held.release()

    def _hold(self, letter, number: int, numbers: tuple, appear: int, texts: tuple) -> Held | None:
        """The item container for the thing `number` of this letter: the one _prepare made. None: it cannot be sent."""
        from . import producer
        world, held = self.world, self.coming
        try:
            producer.try_out([self.held_entity(number, numbers, appear, held, every=True)])     # what is wrong shows here
            data = self.held_entity(number, numbers, appear, held, every=True).ds_data(appear)    # only asked, not sent
            held.cost = world.producer.RECORD_BITS_MOST[True] + data.num_bits + self._text_room(texts)
            if world.room_bits is not None and world.used_bits(wild=False) + held.cost > world.room_bits:
                raise ValueError("the messages have no room for the letter with its container")
        except Exception as ex:  # noqa: BLE001 - then as without the switch
            self._no_box(letter, held, ex)
            return None
        held.entity, self.coming = number, None
        return held

    @staticmethod
    def _text_room(texts: tuple) -> int:
        from . import producer
        return sum(48 + 8 * len(t) for t in texts if t and producer.ANNOUNCED.get(_texts.get(t, -1)) != t)

    def _room(self, texts: tuple, letter=None) -> int:
        more = PAGE_ROOM if has("page", self.level) else 0
        if letter is not None and has("tiles", self.level):
            more += TILE_ROOM * len(self._tiles(letter))
        return LETTER_ROOM + more + self._text_room(texts)

    def _texts_of(self, letter) -> tuple:
        """The texts this letter's thing is told with: subject, sender and, for the letter whose page is shown, its own text with
        what it holds and how that is taken (the game's Take All needs no word) or that nothing is in it any more."""
        texts = (plain(letter.subject, SUBJECT_LETTERS), plain(letter.sender, SENDER_LETTERS))
        if not has("page", self.level) or letter.id != self.selected:
            return texts
        last = ""
        if letter.has_attachments():
            last = "" if self._boxable(letter) else PAGE_HOW
        elif getattr(letter, "taken", None):
            last = PAGE_EMPTY
        body = plain(" ".join(t for t in (letter.text, holds(letter)) if t), BODY_LETTERS - (len(last) + 1 if last else 0))
        return texts + (" ".join(t for t in (body, last) if t),)

    def _stale(self, letter) -> bool:
        """The page of the chosen letter says what is true no more (it was emptied): its thing has to be made anew. Not while its
        container is there or coming, and not when there is no number left for the new text."""
        if letter.id != self.selected or letter.id not in self.rows or any(
                one is not None and one.letter is letter for one in (self.held, self.coming)):
            return False
        numbers = {text_number(t) for t in self._texts_of(letter) if t}
        return None not in numbers and numbers != set(self.rows[letter.id][2])

    def _add_row(self, letter) -> bool:
        from . import producer
        world = self.world
        prod = getattr(world, "producer", None)
        used, kept = {row[0] for row in self.rows.values()}, self.keep.pop(letter.id, None)
        slot = kept if kept is not None and kept not in used else next(     # its own row again; else none that another one keeps
            (s for s in range(SLOTS) if s not in used and s not in self.keep.values()), None)
        if slot is None:
            slot = next((s for s in range(SLOTS) if s not in used), None)
        if prod is None or slot is None:
            return False
        paged, texts = has("page", self.level), self._texts_of(letter)
        room, cost = getattr(world, "room_bits", None), self._room(texts, letter)
        if room is not None and world.used_bits(wild=False) + cost > room:
            log.warning("[MAIL WINDOW] letter %d is not shown: the messages have no room for one more thing", letter.id)
            return False
        numbers = tuple(text_number(t) for t in texts)
        taken = {n: t for n, t in zip(numbers, texts) if n is not None}
        if any(producer.ANNOUNCED.get(n, t) != t for n, t in taken.items()):
            log.error("[MAIL WINDOW] a number of %d to %d is taken by something else: letter %d is not shown",
                      TEXT_FIRST, TEXT_LAST, letter.id)
            return False
        number = next((n for n in self._next if n not in prod.entities), None)
        if number is None:
            return False
        appear = max(1, prod.frame_index + 1)
        about = letter if paged else None
        coming = self.coming is not None and self.coming.letter is letter and self._boxes(letter) and self.coming.named()
        held = self._hold(letter, number, numbers, appear, texts) if coming else None
        if coming and held is None:                      # it cannot be sent: the plain one, whose text says how to take
            self.keep[letter.id] = slot
            return self._add_row(letter)
        if held is not None:                             # ALTA_MAIL_CONTAINER: tried out and measured by _hold
            cost, thing = held.cost, self.held_entity(number, numbers, appear, held)
        else:
            producer.try_out([self.letter_entity(number, numbers, appear, about)])    # what is wrong shows here, not in a message
            thing = self.letter_entity(number, numbers, appear, about)
        producer.ANNOUNCED.update(taken)                 # before the thing that names them (same message is early enough)
        prod.add_entity(thing)
        if room is not None:
            world.room_bits -= cost
        self.rows[letter.id] = (slot, number, tuple(taken), cost)
        self.since[letter.id] = appear
        if held is not None:
            self.held = held
        log.info("[MAIL WINDOW] letter %d is entity %d, row %d%s", letter.id, number, slot,
                 f", with its item container: {len(held.tiles)} stack(s)" if held is not None else "")
        return True

    def _drop_row(self, letter_id: int) -> None:
        from . import producer
        slot, number, texts, cost = self.rows.pop(letter_id)
        self.since.pop(letter_id, None)
        if self.held is not None and self.held.entity == number:
            self.held.release()                          # what was in its container leaves with it
            self.held = None
        if number == self.hung:                          # the body's page still names it as its other end: it goes
            self.parked.append((number, texts, cost))    # only after the body went out without that page (tick)
            return
        self._gone(number, texts, cost)

    def _gone(self, number: int, texts: tuple, cost: int) -> None:
        from . import producer
        prod = getattr(self.world, "producer", None)
        if prod is not None:
            prod.remove_entity(number)
        still = {n for row in self.rows.values() for n in row[2]} | {n for one in self.parked for n in one[1]}
        for n in texts:
            if n not in still:
                producer.ANNOUNCED.pop(n, None)          # no longer named by anything that is sent
        if getattr(self.world, "room_bits", None) is not None:
            self.world.room_bits += cost

    def sync(self) -> None:
        """Makes the things of the letters that are to be shown and takes away those of the others. Never raises."""
        try:
            if self.here() and has("letters", self.level) and _parts.get("rows"):
                if self.selected is not None and self.selected not in {l.id for l in getattr(self.mail, "letters", ())}:
                    self.selected = None
                held = self.held
                if held is not None:                     # ALTA_MAIL_CONTAINER: what was taken leaves its tiles
                    held.settle()
                    if not held.tiles or not self._boxes(held.letter):
                        # empty (READ DR_Mail [8], [13]: the container goes), closed, or another one is chosen: the
                        # letter is made anew below as the plain thing it was, in its row
                        if held.letter.id in self.rows:
                            self.keep.setdefault(held.letter.id, self.rows[held.letter.id][0])
                            self._drop_row(held.letter.id)
                        else:
                            held.release()
                            self.held = None
                self._prepare()
                shown = {l.id: l for l in self.shown()}
                for letter_id in [i for i in self.rows if i not in shown]:
                    self._drop_row(letter_id)
                for letter in shown.values():
                    if self._stale(letter):
                        self.keep.setdefault(letter.id, self.rows[letter.id][0])
                        self._drop_row(letter.id)
                    if letter.id not in self.rows and not self._add_row(letter):
                        break
        except Exception as ex:  # noqa: BLE001 - the post goes on in the chat
            log.warning("[MAIL WINDOW] the letters could not be shown: %s: %s", type(ex).__name__, ex)
        self.keep = {}
        self.changed()

    def listed(self) -> list:
        """[(slot, entity number)] of the letters the game has now, in the order of the list. A name of a thing that is
        not there is never sent."""
        entities = getattr(getattr(self.world, "producer", None), "entities", {})
        out = []
        for slot, number, _, _ in self.rows.values():
            e = entities.get(number)
            if e is not None and e.archetype == "DR_Mail" and not e.leaving:
                out.append((slot, number))
        return sorted(out)

    # -- the mailbox in the world --
    def place_box(self, text: str) -> None:
        from . import loot, spawns
        numbers = [] if text.strip().lower() in ("1", "on", "yes", "true") else [float(v) for v in text.split(",") if v.strip()]
        if not all(math.isfinite(v) for v in numbers):
            raise ValueError(f"{text} is not a place")
        forward, right, up, yaw = (numbers + list(MAILBOX_AT)[len(numbers):])[:4]
        world = self.world
        origin = getattr(world, "start", None) or (world.player.position if world.player else spawns.COAST_SPAWN)
        x, y, _ = spawns.in_front(origin, forward, right)
        land = loot._land()
        ground = land.at(x, y) if land else None
        if ground is None:
            ground = world.approximate_ground_height(x, y)
        self.box = world.add_thing(mailbox_spawn((x, y, round(ground + up, 1)), yaw)).number
        log.info("[MAIL WINDOW] the mailbox is entity %d at %.0f,%.0f", self.box, x, y)

    def near_box(self) -> bool:
        thing = getattr(self.world, "things", {}).get(self.box) if self.box else None
        player = getattr(self.world, "player", None)
        from . import prompts
        if thing is None or player is None or prompts.skips(self.world, self.box):
            return False
        (x, y, z), (bx, by, bz) = player.position, thing.place
        return math.dist((x, y), (bx, by)) <= REACH and abs(bz - z) <= REACH

    def feed_input(self, buttons, in_window: bool = False) -> None:
        held = frozenset(buttons) & KEYS
        pressed, self._held = held - self._held, held
        if pressed and not in_window and self.near_box():
            self.show()

    # -- opening, closing, clicking --
    def show(self) -> str:
        if not self.here() or not has("frame", self.level):
            return f"The mail window is off ({SWITCH}=frame)."
        if self.panels is None or CHEATS not in _parts:
            return "The mail window is not on the body in this join."
        if not self.open:
            register()
            self.showing, self.clicked, self.said, self.plain = True, None, set(), None
            if self.pages():
                # The game's own choice, at EVERY opening: the last of its default list, in which a letter that was read
                # and is empty is no more (READ DR_Player_Mail Proxy1 [7], [26]; the part is made anew each time).
                # FOUND 28 December: the letter of the opening before stayed chosen, empty, and the new one below it.
                # Only of those that get a row (SLOTS, the oldest first): the game chooses in the rows it has, and a letter without
                # one has no page. With five or six letters the window opened on nothing (found at the merge, 29 December 2026).
                default = [l for l in getattr(self.mail, "letters", ()) if not l.read or l.has_attachments()][:SLOTS]
                if not default:
                    self.selected = None
                elif default[-1].id != self.selected or self._boxes(default[-1]):
                    self.select(default[-1], again=True)
            self.sync()
            self.panels._show(NAME)
        return "The mail window is open." if has("letters", self.level) else "The mail window is open. Say /mail for the letters."

    def hide(self) -> str:
        if self.open:
            self.panels._show(None)
        if self.showing:
            self._closed()
        return "The mail window is closed."

    def _closed(self) -> None:
        """The window is closed (seen by hide or by tick): the chosen letter's item container leaves the game."""
        self.showing = False
        if self.held is not None or self.coming is not None:
            self.sync()

    def pages(self) -> bool:
        """The page of a letter can be shown: the step is on and ds/server.py calls with_page (hooks 9 and 10)."""
        return _paged and bool(_parts.get("page")) and self.here() and has("page", self.level)

    def _letter(self, letter_id):
        return next((l for l in getattr(self.mail, "letters", ()) if l.id == letter_id), None)

    def select(self, letter, again: bool = False) -> None:
        """This letter's page is the one shown. It counts as read from now on (the game's own "flag as read"). Its thing is
        made anew with its text; the one chosen before is made anew without. Both keep their rows (FOUND 28 December: the
        chosen letter took the first free row, so it moved and the next click hit another one). `again`: also when it is
        the chosen one already (show: its thing is made anew with its item container)."""
        if letter.id == self.selected and not again:
            return
        before, self.selected, self.plain = self.selected, letter.id, None
        letter.read = True
        for one in dict.fromkeys((before, letter.id)):
            if one in self.rows and not (one == letter.id and self._boxes(letter)):      # that one once, with its container (_prepare)
                self.keep[one] = self.rows[one][0]
                self._drop_row(one)
        log.info("[MAIL WINDOW] letter %d is chosen", letter.id)
        self.sync()

    def page_of(self) -> int | None:
        """The entity number of the letter whose page is shown now; None when there is none, also for the first frames
        after its thing was made (a part must not hang on a thing the game does not have yet)."""
        self.waiting = False
        if not self.pages() or not self.open or self.selected not in self.rows:
            return None
        if self.coming is not None and self.coming.letter.id == self.selected:
            return None                                  # its thing is made anew in a moment (_prepare, which calls sync)
        number = self.rows[self.selected][1]
        if number not in {thing for _, thing in self.listed()}:
            return None
        frame = getattr(getattr(self.world, "producer", None), "frame_index", 0)
        if frame < self.since.get(self.selected, 0) + PAGE_WAIT:
            self.waiting = True
            return None
        return number

    def tick(self) -> None:
        """Called with every input of the game: when the chosen letter's thing has been there long enough, its page goes out."""
        frame = getattr(getattr(self.world, "producer", None), "frame_index", 0)
        if self.showing and not self.open:
            self._closed()
        if self.waiting and frame >= self.since.get(self.selected, 0) + PAGE_WAIT:
            self.waiting = False
            self.changed()
        if self.parked and frame >= self.unhung + PAGE_WAIT:
            # a thing the page hung on leaves PAGE_WAIT frames after the body was written without that page: the game
            # never has a part whose other end is a thing that is gone
            late, self.parked = [one for one in self.parked if one[0] != self.hung], [
                one for one in self.parked if one[0] == self.hung]
            for one in late:
                self._gone(*one)

    def told_page(self, number: int | None) -> None:
        """with_page says what the body's script data names now as the letter of the page (None: no page)."""
        if number != self.hung:
            self.hung = number
            self.unhung = getattr(getattr(self.world, "producer", None), "frame_index", 0)

    def page_state(self, entity: int, letter_entity: int) -> dict:
        """The procedure GetMailWidget of the chosen letter, running on the body."""
        from .inventory import EntityRef
        from .producer import NodeHandle
        caller, definer = (entity, _parts[INBOX]), (letter_entity, 1)      # a letter's own script is its instance 1
        ends = (definer, caller) if link_way() == "swap" else (caller, definer)
        bits = P_IN | P_NOT_DRAFT | ((P_WIDGET_BIT | P_CLIENT | P_OUT) if all_bits() else 0)
        return dict(_shape(PAGE, SIM), link=(entity,) + ends, branch_value=bits,
                    var_values={P_WIDGET: NodeHandle(entity, _parts["page"], P_MAIL), P_SRC: EntityRef(letter_entity)})

    def click(self, entity: int, instance: int, state: int, event: str) -> bool:
        """A click on a row of the list, or on Take All of the page. -> True when it was one."""
        if entity != self._body() or not self.here():
            return False
        if event == TAKE_ALL and state == P_MAIL and instance == _parts.get("page") and self.pages():
            letter = self._letter(self.selected)
            if letter is None:
                return False
            self.take(letter)
            return True
        rows = _parts.get("rows") or []
        if event != CLICKED or state != M_ROW or instance not in rows:
            return False
        slot = rows.index(instance)
        letter = self._letter(next((i for i, row in self.rows.items() if row[0] == slot), None))
        if letter is None:
            return False
        if not self.pages():
            self.read(letter)                            # step `letters`: a click takes
        elif letter.id != self.selected:
            self.select(letter)
            self.clicked = letter.id                     # his own choice: a second click on it takes (OURS, see the top)
        elif not letter.has_attachments():
            self._nothing(letter)
        elif any(one is not None and one.letter is letter for one in (self.held, self.coming)):
            # READ EachMail [3]: a click on a row only chooses. Its things are in its grid, with the game's own Take All.
            log.info("[MAIL WINDOW] a click on the row of letter %d, which is chosen: nothing is taken, its things are in "
                     "its item container", letter.id)
            self._once(letter, "row", HOW_HELD, HUD_HELD)
        elif letter.id != self.clicked:
            # FOUND 28 December: the window opens with a letter chosen by itself, and the player's first click on it took
            # everything. That click only counts as his choosing it.
            self.clicked = letter.id
            log.info("[MAIL WINDOW] the first click on letter %d, which the window chose by itself: it counts as choosing "
                     "it, nothing is taken", letter.id)
            self._once(letter, "first", HOW_PLAIN, HUD_PLAIN)
        else:
            self.take(letter)                            # a second click on the row he chose: the same as Take All (OURS)
        return True

    @staticmethod
    def _hud(text: str) -> None:
        """On the HUD: the server's chat lines are off for the owner (ALTA_CHAT_MESSAGES=0; as tent.tell). No refusal, so not
        red. While the same words stand there they are not told again (red_message.py). Never raises."""
        from . import red_message
        red_message.say(text, 5.0, calm=True)

    def _once(self, letter, what: str, said: str, hud: str) -> None:
        """An answer to a click: `hud` on the HUD each time, and a line into the chat once for each letter and opening."""
        self._hud(hud)
        if (letter.id, what) in self.said:
            return
        self.said.add((letter.id, what))
        lines = getattr(getattr(self.panels, "chat", None), "lines", None)
        if lines is not None:
            import textwrap
            from .chat import LONGEST
            lines.extend(textwrap.wrap(f"{letter.subject}: {said}", LONGEST))

    def _nothing(self, letter) -> None:
        """A click on a letter that holds nothing is answered, and every such click is in the log (FOUND 28 December: twelve of
        them left no trace)."""
        log.info("[MAIL WINDOW] a click on letter %d: nothing is in it", letter.id)
        self._once(letter, "empty", EMPTY, HUD_EMPTY)

    def take(self, letter) -> None:
        """Take All: what the letter holds goes to the backpack and the purse (mail.Mail.take), a line into the chat. The
        letter stays the chosen one, so its page stays. What has a tile in its item container goes over as the thing it is."""
        lines = getattr(getattr(self.panels, "chat", None), "lines", None)
        held = self.held if self.held is not None and self.held.letter is letter else None
        with held.giver.using(held.lend()) if held is not None else contextlib.nullcontext():
            handed = self.mail.take(letter.id)           # tells the event "mail", which calls sync
        if not handed and not letter.has_attachments():
            self._nothing(letter)
        elif lines is not None:
            import textwrap
            from .chat import LONGEST
            said = self.mail._took(handed) if handed else (self.mail._left([letter]) or EMPTY)
            lines.extend(textwrap.wrap(f"{letter.subject}: {said}", LONGEST))
        if letter.has_attachments():
            self._hud(HUD_LEFT)
        letter.read = True
        self.sync()

    def take_slot(self, held: Held, slot: int, to: int | None, mode=0, count: float | None = None) -> str:
        """One tile of the chosen letter goes into the backpack: a right click on it (READ: the command Take), or a drag
        onto the backpack (`to`: the slot it was dropped on; `mode`: a part of it). Refused, and nothing of it has moved,
        when the backpack or the messages have no room. Money and recipes of the letter come with it (OURS, see the top)."""
        from .item_moves import Refused, split_count, stack_in
        if held is not self.held or not self.open or not self.here():
            raise Refused("that letter is not open")
        _, key, there = stack_in(held.slots(), slot)
        n = split_count(there, mode) if mode else there if count is None else min(float(count), there)
        if not n > 0:
            raise Refused("nothing of it is to be moved")
        letter, giver = held.letter, held.giver
        before = {row[0] for row in giver.waiting}
        held.first = slot
        with giver.using(held.lend(slot, n >= there)):
            handed = self.mail.take_part(letter.id, key, n)      # tells the event "mail", which calls sync
            new = [row[0] for row in giver.waiting if row[0] not in before]
            if len(new) == 1 and to is not None:
                giver.want[new[0]] = to                  # READ: MoveSlot lays it where it was dropped
        held.first = None
        self.sync()
        if not handed.get("items"):
            raise Refused(f"the backpack has no room for {n:g} {key}")
        return f"{n:g} {key} out of letter {letter.id}"

    def read(self, letter) -> None:
        """What a click on a letter does here: its text into the chat, its things into the backpack (mail.Mail.take)."""
        import textwrap
        lines = getattr(getattr(self.panels, "chat", None), "lines", None)
        said = [f"{letter.subject} - {letter.sender}"] + ([letter.text] if letter.text else [])
        handed = self.mail.take(letter.id)               # marks it as read; tells the event "mail", which calls sync
        last = self.mail._took(handed) if handed else self.mail._left([letter])
        if not last:                                     # nothing is in it: said once for each opening, logged each time
            log.info("[MAIL WINDOW] a click on letter %d: nothing is in it", letter.id)
            last = "" if (letter.id, "empty") in self.said else EMPTY
            self.said.add((letter.id, "empty"))
            self._hud(HUD_EMPTY)
        if last:
            said.append(last)
        if lines is not None:
            from .chat import LONGEST
            lines.extend(piece for line in said for part in str(line).splitlines() for piece in textwrap.wrap(part, LONGEST))
        letter.read = True
        self.sync()

    # -- what the body's scripts say --
    def state_of(self, netid: int, state: dict, entity: int, instances: dict) -> dict | None:
        from .inventory import AssetRef, EntityRef, ListOf
        from .producer import NodeHandle
        members, values = state.get("var_members"), dict(state.get("var_values") or {})
        branch = state.get("branch_value", 0)
        is_open = self.open and self.here()
        full = all_bits()                                # else only conditions and links: see the top of this file
        letters = self.listed() if self.here() and has("letters", self.level) else []
        mails = ListOf(*(EntityRef(number) for _, number in letters))
        if (netid, members) == (PLAYER_MAIL, 1) and has("icon", self.level):
            branch &= ~(UNREAD | ICON | CHEATS_ON | MANAGER_MADE)
            if self.here() and self.unread():
                branch |= UNREAD | (ICON if full else 0)
            if CHEATS in _parts and has("frame", self.level):
                branch |= CHEATS_ON
                state = dict(state, nodes=PLAYER_MAIL_NODES, custom_data={EACH_CHEAT: index_copies([(_parts[CHEATS], 0)])})
            if MANAGER in instances and has("letters", self.level):
                branch |= MANAGER_MADE if full else 0
                values[MANAGERS] = ListOf(EntityRef(entity))
            return dict(state, branch_value=branch, var_values=values)
        if (netid, members) == (CHEATS, 10) and has("frame", self.level) and _parts.get(CHEATS):
            own = _parts[CHEATS]
            values = {C_ENUM: AssetRef(PANEL), C_PANEL_WIDGET: NodeHandle(entity, own, C_FRAME)}
            if HUD in instances:
                values[C_PANELS_WIDGET] = NodeHandle(entity, instances[HUD], HUD_PANEL_LAYER)
            calls = _parts.get(INBOX) and has("inbox", self.level)
            if calls:
                values[C_MAILBOX_WIDGET] = NodeHandle(entity, _parts[INBOX], I_MAILBOX)
            if is_open:
                values[C_VISIBLE], values[C_SHOWN] = ListOf(AssetRef(PANEL)), True
            bits = C_OPEN | ((C_FRAME_BIT | (C_CALLS if calls else 0)) if full else 0)
            return dict(state, branch_value=branch & ~(C_OPEN | C_FRAME_BIT | C_CALLS) | (bits if is_open else 0),
                        var_values=values)
        if (netid, members) == (INBOX, 15) and has("inbox", self.level) and _parts.get(INBOX):
            values = {I_WIDGET: NodeHandle(entity, _parts[INBOX], I_MAILBOX)}
            bits = I_IN | ((I_WIDGET_BIT | I_SEARCH | I_OUT) if full else 0)
            if "parent" not in state and CHEATS in _parts and PLAYER_MAIL in instances:
                # a procedure's part: called by the frame's part (its state 18), defined by DR_Player_Mail itself,
                # whose variables it reads as ^MailManagers
                caller, definer = (entity, _parts[CHEATS]), (entity, instances[PLAYER_MAIL])
                state = dict(state, link=(entity,) + ((definer, caller) if link_way() == "swap" else (caller, definer)))
            chosen = self.page_of()
            if chosen is not None:
                bits |= I_HAS_SELECTED | (I_CALLS_PAGE if full else 0)
                values[I_SELECTED] = EntityRef(chosen)
                values[I_SELECTED_WIDGET] = NodeHandle(entity, _parts["page"], P_MAIL)
            if _parts.get(EACH_INBOX) and has("letters", self.level):
                bits |= I_EACH if full else 0
                values.update({I_VISIBLE: mails, I_STICKY: mails, I_DISPLAYED: mails})
                state = dict(state, nodes=INBOX_NODES, custom_data={I_EACH_INBOX: entity_copies([(_parts[EACH_INBOX], entity)])})
            return dict(state, branch_value=bits if is_open else 0, var_values=values)
        if (netid, members) == (EACH_INBOX, 4) and has("letters", self.level) and _parts.get(EACH_INBOX):
            rows = _parts.get("rows") or []
            values = {E_LIST: mails, E_WIDGET: NodeHandle(entity, _parts[EACH_INBOX], E_LIST_WIDGET), E_MANAGER: EntityRef(entity)}
            told = entity_copies(sorted((rows[slot], number) for slot, number in letters if slot < len(rows)))
            return dict(state, nodes=EACH_INBOX_NODES, custom_data={E_EACH_MAIL: told},
                        branch_value=E_LINK | (E_WIDGET_BIT | E_EACH if is_open and full else 0), var_values=values)
        if (netid, members) == (EACH_MAIL, 1) and has("letters", self.level) and "mail_row" in state:
            number = dict(letters).get(state["mail_row"])
            if number is None:
                return dict(state, branch_value=0, var_values={})
            return dict(state, branch_value=M_LINK | (M_ROW_BIT if is_open and full else 0), var_values={M_MAIL: EntityRef(number)})
        if (netid, members) == (MANAGER, 4) and has("letters", self.level):
            return dict(state, branch_value=G_BITS if full else G_OWNED,
                        var_values={G_MAIL: mails, G_OWNERS: ListOf(EntityRef(entity))})
        return None


def mailbox_spawn(place, yaw: float = 0.0):
    """The mailbox as a thing in the world: the picture of DCR_Mailbox_Tier1 on the plain item recipe with the placeable
    script 36, exactly as a campfire that was put up (placing.py, loot.placed: SEEN drawn). One can walk through it. The
    game's own "press F" line and its script 1923 are not sent."""
    from . import loot
    return loot._spawn(loot.BAG_CARRIER, loot.placed(MAILBOX_MESH), place, yaw)


def register() -> None:
    """Makes the mail window known by its name to panels.py and windows.py, without a key and without a script of its
    own there (this file sends it). Only called when the window is opened, so nothing changes while the switch is off."""
    from . import panels, windows
    panels.PANEL_ASSET.setdefault(NAME, PANEL)
    windows.WINDOWS.setdefault(NAME, windows.Window(PANEL, CHEATS, 10, frame=C_FRAME, x=X_BUTTON,
                                                    why_not="it is opened by /mail open or at a mailbox (mail_window.py)"))


# ---- the hooks (the lines for them are in the note) --------------------------------------------------------------
def body_scripts(extra: str) -> str:
    """The body's scripts plus DR_Player_Mail, and with `letters` the mail manager. At the end, so that the numbers of the
    others stay. HOOK: panels.HudPanels.body_scripts."""
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if str(HUD) not in have or not has("icon"):
        return extra
    for script, step in ((PLAYER_MAIL, "icon"), (MANAGER, "letters")):
        if has(step) and str(script) not in have:
            extra = f"{extra},{script}"
    return extra


def with_copies(instances: list) -> list:
    """The body's script instances [(number, script, state)] plus the parts of DR_Player_Mail that are started by one
    another: the frame, the mailbox procedure, the list and its rows. HOOK: panels.HudPanels.with_copies."""
    _parts.clear()
    numbers = {netid: number for number, netid, _ in instances}
    if PLAYER_MAIL not in numbers or not has("frame"):
        return instances
    out, number = list(instances), max(n for n, _, _ in instances)

    def add(netid: int, parent: int, **more) -> int:
        nonlocal number
        number += 1
        out.append((number, netid, dict(_shape(netid, SIM), parent=parent, **more)))
        return number
    _parts[CHEATS] = add(CHEATS, numbers[PLAYER_MAIL])
    if has("inbox"):
        if link_way() == "child":
            _parts[INBOX] = add(INBOX, _parts[CHEATS])
        else:                                            # its two ends are written by state_of, which knows the body's number
            number += 1
            out.append((number, INBOX, dict(_shape(INBOX, SIM))))
            _parts[INBOX] = number
    if has("letters"):
        _parts[EACH_INBOX] = add(EACH_INBOX, _parts[INBOX])
        if has("page"):
            number += 1                                  # kept free for the page of a letter (with_page); the rows after
            _parts["page"] = number                      # it are always there, so nobody else takes it as "the highest"
        _parts["rows"] = [add(EACH_MAIL, _parts[EACH_INBOX], mail_row=slot) for slot in range(SLOTS)]
    return out


def live_state(netid: int, state: dict, entity: int, instances: dict) -> dict | None:
    """The state of one of the body's scripts as the mail window needs it; None for every other script and always while the
    switch is off. HOOK: panels.HudPanels.live_state."""
    if not level() or netid not in (PLAYER_MAIL, CHEATS, INBOX, EACH_INBOX, EACH_MAIL, MANAGER):
        return None
    try:
        window = _now if _now is not None and _now.here() else _Nobody()
        return window.state_of(netid, state, entity, instances)
    except Exception as ex:  # noqa: BLE001
        log.error("[MAIL WINDOW] the state of script %d could not be written: %s: %s", netid, type(ex).__name__, ex)
        return None


def with_page(instances: list, entity: int) -> list:
    """The body's script instances [(number, script, state)] with the page of the chosen letter in its place, and without
    one when no letter is chosen or the window is closed. The same list while the step `page` is off. Never raises.
    HOOKS 9 and 10: ds/server.py, after each tip_widget.with_tip."""
    global _paged
    try:
        if not has("page"):
            return instances
        _paged = True
        out = [row for row in instances if row[1] != PAGE]
        chosen = _now.page_of() if _now is not None and _parts.get("page") and _parts.get(INBOX) else None
        if _now is not None:
            _now.told_page(chosen)
        if chosen is None:
            return out if len(out) != len(instances) else instances
        at = next((k for k, row in enumerate(out) if row[0] > _parts["page"]), len(out))
        out.insert(at, (_parts["page"], PAGE, _now.page_state(entity, chosen)))
        return out
    except Exception as ex:  # noqa: BLE001
        log.error("[MAIL WINDOW] the page of the letter could not be written: %s: %s", type(ex).__name__, ex)
        if _now is not None:
            _now.told_page(None)
        return [row for row in instances if row[1] != PAGE]


class _Nobody(Window):
    """Before `joined` was called for this join: the window is closed and there is no letter."""

    def __init__(self) -> None:
        self.server = self.world = self.panels = self._game = None
        self.level, self.rows, self.box, self._held = level(), {}, None, frozenset()
        self.selected, self.since, self.waiting = None, {}, False
        self.hung, self.unhung, self.parked = None, 0, []
        self.keep, self.clicked, self.said, self.showing = {}, None, set(), False
        self.boxed, self.held, self.out, self.numbers = False, None, set(), None
        self.coming, self.plain = None, None

    def here(self) -> bool:
        return False


def joined(server) -> "Window | None":
    """Once per join, after the progression was started (server.mail is there then). Never raises. HOOK: ds/server.py."""
    global _now
    _now = None
    if _texts:                                           # the letters of the join before are gone: their texts are told no longer
        from . import producer
        for text, number in _texts.items():
            if producer.ANNOUNCED.get(number) == text:
                del producer.ANNOUNCED[number]
    box = switches.text(BOX_SWITCH).strip()
    if not level() and box.lower() in ("", "0", "off", "no", "false"):
        return None
    try:
        _now = Window(server)
        if box.lower() not in ("", "0", "off", "no", "false"):
            try:
                _now.place_box(box)
            except Exception as ex:  # noqa: BLE001 - no room, no layout, a number that is none
                log.warning("[MAIL WINDOW] there is no mailbox: %s: %s", type(ex).__name__, ex)
        if _now.level:
            from . import events
            window = _now
            events.listen(lambda what, facts: window.sync() if window is _now else None, "mail")
            _now.sync()
            if _now.boxed:
                _hang(server)
            log.info("[MAIL WINDOW] %s=%s; the mail is %s%s", SWITCH, _now.level, "there" if _now.mail is not None else
                     "off (ALTA_MAIL=1), so there is no letter",
                     f"; {HOLD_SWITCH}: the chosen letter has its item container" if _now.boxed else "")
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[MAIL WINDOW] it is left out: %s: %s", type(ex).__name__, ex)
        _now = None
    return _now


# ---- the game's requests for a thing in the chosen letter (ALTA_MAIL_CONTAINER; item_moves.py) ---------------------
def _its_container(go, entity: int):
    """Around ItemMoves._container: the chosen letter's thing is a container of this player while its window is open."""
    held = _now.held if _now is not None else None
    if held is not None and entity is not None and entity == held.entity and _now.here():
        return held.slots()
    return go(entity)


def _its_click(go, bag, slot: int):
    """Around ItemMoves.use: a right click on a thing in the letter takes it (READ: Take, DR_Component_PlayerCommands)."""
    if isinstance(bag, LetterSlots):
        return bag.held.window.take_slot(bag.held, slot, None)
    return go(bag, slot)


def _its_move(go, bag, slot: int, dest, to, mode=0, count=None):
    """Around ItemMoves.move: a drag out of the letter onto the backpack takes that tile. Nothing goes into a letter that
    was sent (READ DR_Mail Proxy1 [1]: its permission to add is None), and its tiles have no order of their own (OURS)."""
    out, into = isinstance(bag, LetterSlots), isinstance(dest, LetterSlots)
    if not out and not into:
        return go(bag, slot, dest, to, mode, count)
    from .item_moves import Refused
    if into:
        raise Refused("nothing can be put into a letter")
    window = bag.held.window
    if dest is not window.world.bag:
        raise Refused("what is in a letter goes into the backpack only")
    return window.take_slot(bag.held, slot, to, mode, count)


def _its_stay(go, bag, slot: int, *more):
    """Around ItemMoves.drop and ItemMoves.lock: neither is for a thing that lies in a letter."""
    if isinstance(bag, LetterSlots):
        from .item_moves import Refused
        raise Refused("that lies in a letter: take it first")
    return go(bag, slot, *more)


def _hang(server) -> None:
    """The four answers above on this join's item moves. Order 3 on each: outside every other hook there, so that a
    letter's thing is never asked of a box or a station; all that names no letter is handed on as it came."""
    from . import hooks
    items = getattr(server, "item_moves", None)
    if items is None:
        return
    for method, fn, name in (("_container", _its_container, "mail: the chosen letter's container"),
                             ("use", _its_click, "mail: take out of the letter"),
                             ("move", _its_move, "mail: out of the letter"),
                             ("drop", _its_stay, "mail: not out of the letter"),
                             ("lock", _its_stay, "mail: no lock in the letter")):
        hooks.on(items, method).add(fn, order=3, name=name, kind="around", replace=True)


def feed_input(buttons, yaw: float = 0.0, in_window: bool = False) -> None:
    """Every input of the game: F near the mailbox opens the window. HOOK: ds/server.py, beside progression.feed_input."""
    if _now is not None and (_now.waiting or _now.parked or _now.showing):
        try:
            _now.tick()
        except Exception as ex:  # noqa: BLE001
            log.warning("[MAIL WINDOW] the page of the letter: %s: %s", type(ex).__name__, ex)
    if _now is not None and _now.box is not None:
        try:
            _now.feed_input(buttons, in_window)
        except Exception as ex:  # noqa: BLE001
            log.warning("[MAIL WINDOW] the key at the mailbox: %s: %s", type(ex).__name__, ex)


def feed_click(entity: int, instance: int, state: int, event: str) -> bool:
    """A click in one of the game's windows. -> True when it was a row of the mail list. HOOK: panels.HudPanels.feed_click."""
    if _now is None or not _now.level:
        return False
    try:
        return _now.click(entity, instance, state, event)
    except Exception as ex:  # noqa: BLE001
        log.warning("[MAIL WINDOW] the click on a letter: %s: %s", type(ex).__name__, ex)
        return False


def command(rest: str) -> str | None:
    """"/mail open", "/mail close", and "/mail test": a letter with 5 cash and 2 potatoes, for a test run. None for
    everything else of /mail, and for all of it while ALTA_MAIL_WINDOW and ALTA_MAILBOX are both off.
    HOOK: trade_commands.TradeCommands.cmd_mail."""
    word = rest.strip().lower()
    if word not in ("open", "window", "close", "test"):
        return None
    if _now is None:                                     # both switches off: /mail answers as it did before this file
        return None
    if not _now.level:
        return f"The mail window is off ({SWITCH}=frame)."
    if word == "test":
        if _now.mail is None:
            return "Mail is off (ALTA_MAIL=1)."
        number = _now.mail.send("The Company", "A test letter", {"money": {"cash": 5}, "items": [["potato", 2]]},
                                "This letter was made for a test.")
        return f"Letter {number} is in your mail."
    return _now.hide() if word == "close" else _now.show()
