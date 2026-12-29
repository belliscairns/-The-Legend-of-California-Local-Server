"""The game's own shop window, fed from the shelves of ds/world/shops.py. OFF BY DEFAULT. NOTHING HERE WAS IN A GAME.

  ALTA_SHOP_WINDOW=frame   F at a shopkeeper (or /shop open) opens the game's own panel: its frame, the title of the shop,
                           the tabs Purchase and Repair. Empty inside. The chat line stays away while it is open.
  ALTA_SHOP_WINDOW=shelf   that, and the game's vendor part inside (search box, filter bar) with ONE group header
  ALTA_SHOP_WINDOW=stock   that, and one row for each thing on the shelf: its name and its price with the coin picture
  ALTA_SHOP_WINDOW=buy     that, and the mouse buys: a right click on a row, or a left click and the button Buy
  ALTA_SHOP_WINDOW=sell    that, and the inventory opens beside the shop; a right click on a thing in it sells the stack (the sale
                           itself, buying back and its switches: shop_sale.py; two windows in the HUD's list: SEEN since, Tab's three)
  ALTA_SHOP_WINDOW=1       means frame
  ALTA_SHOP_WINDOW_ROWS=8  how many rows at most (1 to 14); /shop more shows the next ones. Goods under headings (ALTA_SHOP_GROUPS) are all there.
  ALTA_SHOP_WINDOW_BITS=data   from `shelf` on: also bits 20 and 21 of the panel's part 4204: its call of the vendor procedure
                           and the call's "Data". READ (review): state 13, which puts the vendor part INTO the frame, hangs
                           on that second bit ("[13] ... <- 10.Data"), and a named link of a state with several bits is its second
                           bit (emulator_out/ghidra/out/step6/q6branch/NOTES.md, section 2 and the two examples of section
                           4). Without it `shelf` most likely shows the empty frame only. NOT SEEN: no such bit ever came
                           from this server, so it is a value of its own.
  ALTA_SHOP_WINDOW_BITS=all    with any step: that, and the bits of widgets, "for each" states, calls and interfaces. Default:
                           only the outcome of conditions and the link of a started part, the way that was SEEN to work.
  ALTA_SHOP_WINDOW_NOTE=entity with any step: the vendor script's "for each interactor" is also told its copy, in the form
                           of a "for each entity value". A GUESS: try it only when `frame` draws nothing and does not crash.
Each step holds the ones before it. Try them one by one. Off: nothing is added and the bytes are as before.
buy and sell send nothing that stock does not send (sell: the inventory's window beside, see `beside`).

How the real game does it (READ: emulator_out/swarm4/game-side/reader/out/DR_Component_Vendor.txt, DR_Lib_Vendor.txt,
DR_Component_Vendorable.txt, DR_Component_PlayerCommands.txt):
- The shopkeeper has DR_Component_Vendor (2392). F is its interactable (state 3); the one who pressed it goes into its list
  Interactors, and a "for each target" (state 6) runs the part RootScript_InteractorsUI (4204) ON THE PLAYER. That part
  switches the panel STUI_EVendor (1527) on, makes the frame WBP_StandardPanel (state 7, title = the place's or the
  keeper's name, sub panels Purchase and Repair) and calls the library's procedure UI_GetVendorInterface.
- That procedure is part RootScript_Proxy0 (3800) of DR_Lib_Vendor: WBP_VendorInterface (state 1), a filter bar, a search
  box, and a "for each index" over the groups (state 3, part RootScript_Proxy1, 2560: WBP_VendorList_Group), in each a
  "for each value" over row numbers (state 4, part RootScript_EachVendorRow, 1278: WBP_VendorList_Row with Name, and a
  part that only the game runs for the price and the item's tile, from the row's variables BuyCost and Stack).
- Buying: a right click on a row (OnRightClicked) or a left click and the window's button (OnBuy of state 1 of 3800) sets
  Buy, and the server calls ITF_IVendor.BuyItem on the keeper. Both reach a server as a widget click, as every click in a
  window does. Selling is the item command Sell (DR_Component_PlayerCommands, part SellGenerator): it is there while the
  HUD's ActiveContainer is a vendor, and calls ITF_IVendor.SellItem. The procedure also switches the inventory panel on.
- The price is worked out by the item itself (DR_Component_Vendorable, 18: GetBuyCost from the recipe's BuyPrice); a shop
  buys for a fifth (ConstSellPriceScalar 0.2). ds/world/shops.py READ the same numbers out of the game's files.

What this file does instead (OURS), and why:
- Everything is on the PLAYER'S BODY: the vendor script 2392 (Simulated, like the crafting manager 356, SEEN), its part 4204
  started by it, 3800 started by 4204, 2560 by 3800, the rows by 2560. "Started by an instance of the same entity" is the
  only link the server's writer knows (producer.encode_ds_payload) and it was SEEN (money lines, the Mail frame). The real
  keeper carries nothing new: the server sees the F itself, as it does for chests.
- In Simulated mode the game takes every variable from the server (windows.py: "what is left out is empty"). So a row's name,
  price and count are SENT as the row's own variables, straight from shops.Row: chat and window show the same shelf. No item
  thing is made for a row, so the row's item tile stays empty (see the note: what Buy needs).
- A click is answered by shops.buy / shops.sell: the same rules, money and backpack as /buy and /sell.

Where each number is READ or MEASURED (reader = the folder above; layouts = alta-local-server/data/script_state.json):
  2392, 4204, 3800, 2560, 1278      MEASURED: producer.ds_asset_id("<path>:<part>_Compiled") is that record of data/Alta.adic,
                                    and all five layouts are recorded (the reader prints "NetId none" for 4204 and 1278)
  members, bits, states             reader, each part's own block (member "sim"); checked by tests/test_shop_window.py
  1527 STUI_EVendor, 3830 STUI_ItemFilterGroup_Crafting, 203 the inventory panel     reader index.tsv
  743 VendorList_GroupResult (9 members, Title 0), 497 ItemStack (Count 1), 485 ItemCost (Count 0, CurrencyType 3)
                                    emulator_out/ghidra/out/step6/i1items/global_types.json
  771 cash, 849 coins               purse.CURRENCY (SEEN in the inventory)
  the copies of a "for each index"  mail_window.index_copies (READ tipwidget/1472c5b40.c; the Mail frame was SEEN with it)
  the copies of a "for each value" over numbers     see number_copies

INFERRED, so a run has to show it (one step each):
  frame  that 2392 does no harm on a player's body; that its part runs there with the same-entity link and NO note for the
         "for each target" (FDSStateForEachTargetData has no member of its own, types_live.txt line 2150, and none of the 26
         callers of the copies reader 146f1e930 belongs to it: MEASURED with on-screen/tip-widget/copy_readers.py);
         that the frame draws with the conditions' bits 1, 4, 5 alone.
  shelf  that a procedure's part is told like any other started part (the same guess as the mail window's `inbox`, not
         SEEN yet); a LIST OF RECORDS in a variable (ListOf with StructOf inside: each was SEEN alone, never together); that
         the buy-back group stays away with its condition's bit 4 on.
  stock  number_copies; a row's three records (ItemStack with no item, ItemCost with a double, a Text made from an
         announced string: mail_window.PlainText, not SEEN); that a row which is in no list does no harm.
  buy    the names of the clicks: OnLeftClicked and OnRightClicked of state 2 of a row, OnBuy of state 1 of 3800.
  sell   that two windows can be in the HUD's list at once (the real game does it; this server never did).

ALTA_WINDOW_PAGES=1 (shop_pages.py): the same window also shows other lists (selling, jobs, a storage box, an upgrade) and turns
pages with the mouse. Then 14500 to 17999 are used; what a click could not do stands as the heading over the rows (the chat may be
off); and with a saved game window_texts.txt beside it holds which number had which text (as a check number, not the text), so
that a server that was started again does not give a running game another text for a number it knows.
ALTA_WINDOW_ICONS=1: a price that is an item (3 fish heads; what an upgrade takes) is drawn by the game with the item's picture, red when it
is not there (READ DR_Lib_Item RootScript_Proxy17, states 3 to 5; ItemCost.SpecificItem is member 1). NEVER SENT; without it the
row's name says it.
ALTA_SHOP_ICONS=1: the group's record also says WHICH item stands in each row, so that the game draws its picture. READ DR_Lib_Vendor, part
RootScript_ClientOnly, state 3: without a thing in the row's Stack the tile is made from `^^List.Results[^idx].Asset`, and until now no
Results were sent: that is why the pictures were black. Member 1 of record 743, a list of STU_DataPicker_Result (289), Asset is its member 0.
A LIST OF RECORDS INSIDE A RECORD OF A LIST WAS NEVER SENT: off until it was seen. A row that is no goods has an empty record.
ALTA_SHOP_CLEAN=1: the shelf shows goods only, as in the game. The tab Repair shows the repairs, and under them what used to stand
among the goods (jobs, buying back): the last is OURS. No new form.
A price of 0 draws nothing: READ DR_Lib_ICurrency RootScript_EachDenomination, state 1, with AutoCollapseEmptyDenoms.

Numbers announced: 14500 to 14999, each for one text (a shop's title, a row's name), kept for the whole server run; only
those of the open window are in the messages. 500 of them, because a number keeps its first text for as long as the game
runs (ANNOUNCING_NUMBERS.md) and a row's name changes with every "(3 left)": one visit with two buys and one /shop more
took 19 (MEASURED, review). The game finds a text by its number in a hash table (READ
emulator_out/ghidra/out/step6/p4text/148b063f0.c lines 17 to 28), so a number far from the others is as good as a near one."""
from __future__ import annotations

import logging
import math
import os

from .. import switches

log = logging.getLogger("ds.shop_window")

SWITCH, BITS_SWITCH, NOTE_SWITCH, ROWS_SWITCH = ("ALTA_SHOP_WINDOW", "ALTA_SHOP_WINDOW_BITS", "ALTA_SHOP_WINDOW_NOTE",
                                                 "ALTA_SHOP_WINDOW_ROWS")
STEPS = ("frame", "shelf", "stock", "buy", "sell")
NAME = "shop"                                            # its name among the windows (panels.HudPanels.open)
PANEL, INVENTORY_PANEL = 1527, 203                       # STUI_EVendor, STUI_EInventoryPanel
HUD, HUD_PANEL_LAYER, HUD_VISIBLE = 279, 25, 3           # as panels.py
INVENTORY, INV_VISIBLE = 703, 1                          # as panels.py
SIM = 2

VENDOR, VENDOR_NODES = 2392, 25                          # DR_Component_Vendor: 15 states and 10 actions
V_INTERACTORS, V_PANEL_ENUM = 2, 8
V_IN, V_OUT, V_AVAILABLE, V_EACH = 1 << 0, 1 << 2, 1 << 12, 1 << 13
EACH_INTERACTOR = 6                                      # its "for each target": the part below
UI = 4204                                                # RootScript_InteractorsUI: the panel and its frame
U_VISIBLE, U_TITLE, U_PANELS_WIDGET, U_PANEL_WIDGET, U_VENDOR_WIDGET, U_SRC, U_HAS_DATA = 0, 1, 2, 3, 4, 6, 7
U_LINK, U_SRC_BIT, U_DATA_BIT, U_OPEN = 1 << 0, 1 << 1, 1 << 4, 1 << 5
U_FRAME_BIT, U_CALLS = 1 << 18, 1 << 20                  # the frame's widget, the call of the procedure (ALTA_..._BITS=all)
U_CALL_DATA = 1 << 21                                    # the call's "Data": state 13 hangs on it (ALTA_..._BITS=data or all)
U_FRAME, X_BUTTON = 7, "OnClosed"
IFACE, IFACE_NODES = 3800, 26                            # DR_Lib_Vendor RootScript_Proxy0: UI_GetVendorInterface
I_LISTS, I_FILTERED, I_WIDGET, I_FILTER, I_FILTER_GROUP, I_ROW, I_GROUP, I_VENDOR = 2, 4, 6, 9, 12, 13, 14, 15
I_IN, I_WIDGET_BIT, I_EACH, I_NO_BUYBACK, I_OUT = 1 << 0, 1 << 2, 1 << 3, 1 << 4, 1 << 22
I_MAIN, I_EACH_GROUP, I_FILTER_STATE, BUY_BUTTON = 1, 3, 17, "OnBuy"
FILTER_GROUP = 3830                                      # STUI_ItemFilterGroup_Crafting, what state 16 of 3800 sets
GROUP, GROUP_NODES = 2560, 7                             # RootScript_Proxy1: one group of the list
G_LIST, G_INDICES, G_WIDGET, G_IDX = 0, 1, 2, 3
G_LINK, G_ANY, G_WIDGET_BIT, G_EACH = 1 << 0, 1 << 1, 1 << 2, 1 << 3
G_HEADER, G_EACH_ROW = 2, 4
ROW = 1278                                               # RootScript_EachVendorRow
R_STACK, R_COST, R_NAME, R_WIDGET, R_IDX = 0, 1, 2, 3, 5
R_LINK, R_WIDGET_BIT = 1 << 0, 1 << 1
R_ROW, LEFT_CLICK, RIGHT_CLICK = 2, "OnLeftClicked", "OnRightClicked"
GROUP_RESULT, GROUP_RESULT_MEMBERS, GR_TITLE, GR_RESULTS = 743, 9, 0, 1
PICKED, PICKED_MEMBERS, PICKED_ASSET = 289, 4, 0         # STU_DataPicker_Result, as cave.py
TAB = "OnSubpanelChange"                                 # state 7 of 4204: a tab was clicked, its place is the parameter
ITEM_STACK, ITEM_STACK_MEMBERS, IS_COUNT = 497, 9, 1
ITEM_COST, ITEM_COST_MEMBERS, IC_COUNT, IC_ITEM, IC_CURRENCY = 485, 8, 0, 1, 3

# (script, mode) -> (members, bits, the kinds of the members this file writes), as this file was written for.
ENTITIES, ASSETS, RECORDS, NUMBERS = "14d3f93d0", "14d3e92e0", "14d401fb8", "14d3fbcf0"
STRUCT, STRING, NUMBER, BOOL = "14d394fa0", "14d447aa8", "14d447968", "14d447728"
SHAPES = {"frame": {(VENDOR, SIM): (15, 19, {V_INTERACTORS: (16, ENTITIES), V_PANEL_ENUM: (8, STRUCT)}),
                    (UI, SIM): (8, 23, {U_VISIBLE: (16, ASSETS), U_TITLE: (16, STRING), U_PANELS_WIDGET: (12, STRUCT),
                                        U_PANEL_WIDGET: (12, STRUCT), U_VENDOR_WIDGET: (12, STRUCT), U_SRC: (4, STRUCT),
                                        U_HAS_DATA: (1, BOOL)})},
          "shelf": {(IFACE, SIM): (19, 23, {I_LISTS: (16, RECORDS), I_FILTERED: (16, RECORDS), I_WIDGET: (12, STRUCT),
                                            I_FILTER: (12, STRUCT), I_FILTER_GROUP: (8, STRUCT), I_ROW: (4, NUMBER),
                                            I_GROUP: (4, NUMBER), I_VENDOR: (4, STRUCT)}),
                    (GROUP, SIM): (4, 4, {G_LIST: (112, STRUCT), G_INDICES: (16, NUMBERS), G_WIDGET: (12, STRUCT),
                                          G_IDX: (4, NUMBER)})},
          "stock": {(ROW, SIM): (6, 3, {R_STACK: (112, STRUCT), R_COST: (112, STRUCT), R_NAME: (40, STRUCT),
                                        R_WIDGET: (12, STRUCT), R_IDX: (4, NUMBER)})},
          "buy": {}, "sell": {}}

ROWS, MOST_ROWS = 8, 14                                  # 14 is what the chat shows at once (shops.FEW)
TEXT_FIRST, TEXT_LAST = 14500, 14999                     # project-status/05-entity-sync/ANNOUNCING_NUMBERS.md (hook 9)
PAGES_LAST = 17999                                       # with ALTA_WINDOW_PAGES: "Take 20 Wood" changes with every number
NAME_LETTERS = 36                                        # an announced text is in every message: short ones only
FRAME_ROOM, ROW_ROOM = 4000, 1300                        # bits in a message: the open window without rows; one row: 950 of script data (MEASURED, test) and its announced name, up to 48 + 8 * NAME_LETTERS
PICTURE_ROOM = 700                                       # bits more for a row with ALTA_SHOP_ICONS (three lists name it; MEASURED, test_shop_clean)
RESERVE = 500                                            # so many numbers are kept for names without a count, once an evening has used the others
CALM = 0.5                                               # seconds after a page changed in which no right click buys or sells (a double click)
NOTE_LETTERS = 44                                        # what could not be done, over the rows
# OURS: why a click did nothing, over the rows and in the chat (the owner's play of 28 December: six presses of Buy, and not a word)
TELLS, CHOOSE, NOTHING = "This row only tells you something", "Left click a row first, then press Buy", "Nothing here is done with Buy"
ICONS_SWITCH, TEXTS_FILE = "ALTA_WINDOW_ICONS", "window_texts.txt"
WATCH, FAR = 1.0, 1.5                                    # seconds between two looks; times shops.REACH = walked away

_texts: dict[str, int] = {}                              # text -> its number, for the whole server run
_book: tuple = (None, {})                                # (file, {number: check number of its text}, the longest unused first)
PICTURE_FIRST, PICTURE_LAST = 33000, 33499               # announced: items without a number of their own (ALTA_SHOP_ICONS)
_pictures: dict[str, int] = {}                           # item -> its number, for the whole server run
_shown_pictures: set = set()                             # those that are in the messages now
# Rows that get NO picture, though they are items. READ DR_MainEntity, RootScript_Proxy2 action 4: for the picture of a row that names an
# asset the game makes a copy of that recipe for itself (numbers from 1073741824 on) and keeps it until it closes. READ all_DCR.txt: both
# sleds run DR_LogSled, whose client-only part (state 21, from the start, not only while it stands) looks twice a second how far the sled
# has moved (Track Distance, SecondsPerUpdate 0.5). The copy stands nowhere. MEASURED in the game's log of 28 December 2026: from the
# moment the stables' shelf with our row "Log Sled" opened until logout "Parent-transform resolve: parent entity 1073745510 has no
# SimTransform", always on the half second, also after the window was shut; the general store's 26 rows, opened half a minute before,
# gave one such line, once. OURS: no picture for the sleds. NOT SEEN IN A GAME YET: that the line is gone with it.
NO_PICTURE = ("log_sled", "log_sled_big")
_parts: dict = {}                                        # what with_copies put on the body: {UI: n, ..., "rows": [n]}
_now = None                                              # the Window of the newest opening


# ---- the switches ------------------------------------------------------------------------------------------------
def level(text: str | None = None) -> str:
    """"" (off) or the step out of STEPS that ALTA_SHOP_WINDOW names."""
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
    return switches.text(BITS_SWITCH).strip().lower() == "all"


def data_bit() -> bool:
    """ALTA_SHOP_WINDOW_BITS=data or all: the "Data" bit of the panel's call of the vendor procedure."""
    return switches.text(BITS_SWITCH).strip().lower() in ("data", "all")


def note() -> str:
    """"" or "entity": what the "for each target" of 2392 is told about its copy."""
    return "entity" if switches.text(NOTE_SWITCH).strip().lower() == "entity" else ""


def row_count() -> int:
    try:
        return max(1, min(MOST_ROWS, switches.number(ROWS_SWITCH, ROWS, int)))
    except ValueError:
        return ROWS


def _pages() -> bool:
    from . import shop_pages
    return shop_pages.enabled()


def _shape(netid: int, mode: int = SIM) -> dict | None:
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
        log.warning("[SHOP WINDOW] %s=%s is left out: %s", SWITCH, step, why)
    return why


def has(step: str, now: str | None = None) -> bool:
    """The step is switched on (a later step holds the earlier ones) and its layouts are the recorded ones."""
    now = level() if now is None else now
    return bool(now) and STEPS.index(step) <= STEPS.index(now) and not kinds_fit(step)


# ---- texts and notes ---------------------------------------------------------------------------------------------
def _last() -> int:
    return PAGES_LAST if _pages() else TEXT_LAST


def _file():
    """The list of the numbers' texts beside the saved game; None without one, and without ALTA_WINDOW_PAGES."""
    from . import persistence
    save = switches.text("ALTA_SAVE").strip().strip('"').strip()
    if not _pages() or save.lower() in ("", "0", "off", "no", "false"):
        return None
    return os.path.join(os.path.dirname(os.path.abspath(
        os.fspath(persistence.FILE) if save.lower() in ("1", "on", "yes", "true") else save)), TEXTS_FILE)


def _known() -> dict:
    """{number: check number of the text} of this run and of earlier ones, the longest unused first."""
    global _book
    path = _file()
    if _book[0] != path or path is None:
        book: dict[int, str] = {}
        try:
            if path is not None and os.path.exists(path):
                with open(path, encoding="ascii") as f:
                    lines = f.read().split("\n")
                for line in lines:
                    number, _, check = line.partition(" ")
                    if number.isdigit() and len(check) == 16 and TEXT_FIRST <= int(number) <= PAGES_LAST:
                        book.pop(int(number), None)      # used again: it is the newest now
                        book[int(number)] = check
                if len(lines) > 4 * (PAGES_LAST - TEXT_FIRST):
                    with open(path + ".part", "w", encoding="ascii") as f:
                        f.write("".join(f"{n} {c}\n" for n, c in book.items()))
                    os.replace(path + ".part", path)
        except (OSError, ValueError) as ex:
            log.warning("[SHOP WINDOW] the numbers of earlier runs are not known: %s", type(ex).__name__)
        _book = (path, book)
    return _book[1]


def _note_number(number: int, check: str) -> None:
    path, book = _book
    if path is None:
        return
    book.pop(number, None)
    book[number] = check
    try:
        with open(path, "a", encoding="ascii") as f:
            f.write(f"{number} {check}\n")
    except OSError as ex:
        log.warning("[SHOP WINDOW] the number of a text is not noted: %s", type(ex).__name__)


def scarce() -> bool:
    """Few numbers are left in this run: names with a count give way to names without."""
    return _pages() and _last() - TEXT_FIRST + 1 - len(_texts) <= RESERVE


def text_number(text: str) -> int | None:
    """The number this text is told to the game by; None when there is no text or no number left. A number that this run has
    given away keeps its text; one of an earlier run is given another text only when no unused one is left, the oldest first."""
    if not text:
        return None
    if text in _texts:
        return _texts[text]
    import hashlib
    check, book, used = hashlib.sha256(text.encode()).hexdigest()[:16], _known(), set(_texts.values())
    number = next((n for n, c in book.items() if c == check and n not in used), None)
    if number is None:
        number = next((n for n in range(TEXT_FIRST, _last() + 1) if n not in used and n not in book), None)
    if number is None:
        number = next((n for n in book if n not in used and n <= _last()), None)
    if number is not None:
        _texts[text] = number
        _note_number(number, check)
    return number


def number_copies(copies: list):
    """[(instance number, value)] for a "for each value" over numbers (state 4 of 2560). Its reader is 1472c5e50: READ,
    emulator_out/ghidra/out/step6/shopwindow/1472c5e50.c, line for line the entity reader mailbox/1472c8480.c with the
    value type 12b955d0, FDSPropertyValue_FDSNumber (line 90), in place of 2477885e. So it is written as the entity form
    (mail_window.entity_copies) with a script Number, 'Prim' and a float, where the entity's number is.
    INFERRED for the value 0, the first row: a member that is its default is answered "not changed" everywhere else, so
    the question for Value gets a no and nothing follows."""
    from .inventory import Asker
    from .producer import BitWriter, _write_int16_delta
    w, before = BitWriter(), 0
    for number, value in copies:
        w.write_bit(1)                                   # one more
        _write_int16_delta(w, number - before)
        before = number
        w.write_bit(1)                                   # the value changed (a generic delta against nothing)
        q = Asker(w)
        q.yes()                                          # the struct
        q.yes()                                          # element 0
        q.value(float(value))                            # its member Value: 'Prim' and the float, or a no for 0
        q.yes()                                          # the end
    w.write_bit(0)
    return w


# ---- one opening -------------------------------------------------------------------------------------------------
class Shown:
    """One row of the window: which shelf row of shops.py it is, and what the game is told about it."""

    def __init__(self, shelf: int, row, number: int) -> None:
        self.shelf, self.row, self.number = shelf, row, number      # place on the shelf (from 0), shops.Row, its text


def icons() -> bool:
    return switches.on(ICONS_SWITCH)


def pictures() -> bool:
    return switches.on("ALTA_SHOP_ICONS") and not (_now is not None and _now.bare)


def clean() -> bool:
    """ALTA_SHOP_CLEAN: only goods on the shelf, and the tab Repair does something."""
    return switches.on("ALTA_SHOP_CLEAN")


def picture(row) -> int | None:
    """The number of the row's item: the game's own, or the one that tell_pictures gave it. None: the row is no item, or one of NO_PICTURE."""
    from .inventory import ITEMS
    from .mail_window import dictionary_number
    key = getattr(row, "key", None)
    if key not in ITEMS or key in NO_PICTURE:
        return None
    number = dictionary_number(ITEMS[key]["asset"])
    if number is None and _pictures.get(key) in _shown_pictures:
        number = _pictures[key]
    return number


def tell_pictures(rows: list) -> None:
    """Announces the items of these rows that have no number of their own, and takes back the others of this file. More than half of
    what the shops sell has none (427 of 783, MEASURED). An item keeps its number for the server's run; with none left: no picture."""
    from . import producer
    from .inventory import ITEMS
    from .mail_window import dictionary_number
    wanted = {}
    for row in rows if pictures() else ():
        key = getattr(row, "key", None)
        if key in ITEMS and key not in NO_PICTURE and dictionary_number(ITEMS[key]["asset"]) is None:
            if key not in _pictures and PICTURE_FIRST + len(_pictures) <= PICTURE_LAST:
                _pictures[key] = PICTURE_FIRST + len(_pictures)
            if key in _pictures:
                wanted[_pictures[key]] = ITEMS[key]["asset_id"]
    for number in _shown_pictures - set(wanted):
        producer.ANNOUNCED.pop(number, None)
    _shown_pictures.clear()
    for number, asset in wanted.items():
        if producer.ANNOUNCED.setdefault(number, asset) == asset:
            _shown_pictures.add(number)


def pay_item(row) -> tuple | None:
    """(the recipe's number, how many) of a price that is an item, when the window draws it with its picture."""
    if not getattr(row, "pay", None) or not icons():
        return None
    from .inventory import ITEMS
    from .mail_window import dictionary_number
    number = dictionary_number(ITEMS[row.pay[0]]["asset"]) if row.pay[0] in ITEMS else None
    return None if number is None else (number, float(row.pay[1]))


def _grade(row) -> str:
    """"Rare " before a scroll of that quality (ALTA_STATION_WORK=scrolls); "" without it."""
    from . import station_work
    grade = station_work.grade(row.key, getattr(row, "extras", None))
    return ("", "Uncommon ", "Rare ", "Epic ")[grade]


def row_name(row, short: bool = False) -> str:
    """As the chat says it (shops.Row.text), without the number and the price: "10 Cartridges (3 left)". `short`: without what
    changes all the time."""
    from .mail_window import plain
    from .trade import name_of, pieces
    if hasattr(row, "act"):                              # a shop_pages.Line says its name itself
        from .shop_pages import LETTERS
        name = getattr(row, "short", None) if short else None
        return plain(name or (row.iconed if row.iconed and pay_item(row) else row.name), LETTERS)
    many = f"{row.pieces:g} " if row.pieces > 1 else ""
    left = "" if row.left is None else f" ({row.left:g} left)" if row.left else " (sold out)"
    if short and row.left:
        left = ""
    if getattr(row, "pay", None) and pay_item(row) is None:      # it costs an item, not the money of its price
        left = f" for {pieces(row.pay[1], row.pay[0])}{left}"
    return plain(f"{many}{_grade(row)}{name_of(row.key)}", NAME_LETTERS + (8 if getattr(row, "pay", None) else 0) - len(left)) + left


class Window:
    """Made when the window is first asked for in a join. Knows the keeper, the rows and what is selected."""

    def __init__(self, trade) -> None:
        self.trade = trade
        self.world = trade.world
        self._game = getattr(self.world, "things", None)  # sim.new_game makes a new one: then this join is over
        self.level = level()
        self.keeper: int | None = None
        self.title: int | None = None                    # the announced number of the shop's title
        self.rows: list[Shown] = []
        self.first = 0                                   # the shelf row the window begins with (/shop more)
        self.selected = -1.0                             # the row the game shows as chosen; -1: none
        self.page = None                                 # shop_pages.Page in place of the keeper's shelf
        self.step = 0                                    # rows of the list that are shown now: how far "More" goes
        self._watching = False                           # one look a second is planned
        self.note = ""                                   # what the last click could not do: the heading over the rows
        self.note_number: int | None = None
        self.hint_number: int | None = None              # Page.hint: what a right click does, there while there is no note
        self.bare = False                                # ALTA_SHOP_GROUPS: this shelf goes without pictures, the messages have no room for them
        self.short = False                               # and not all of it is shown as it should be: looked at again when there is more room
        self._free = 0.0                                 # the bits that were free when the rows were chosen
        self.groups: list = []                           # ALTA_SHOP_GROUPS (shop_groups.py): the headings the rows stand under
        self.back: list[Shown] = []                      # ALTA_SHOP_BUYBACK=group (shop_sale.py): the rows of the group "Buy back"
        self.back_title: int | None = None
        self.back_selected = -1.0
        self._sold: tuple = (None, -math.inf)            # the slot sold last, and until when a second click on it says nothing
        self._calm = -math.inf                           # until then a right click buys and sells nothing: the rows just changed

    # A kept world (ALTA_WORLD_START): the next game that joins has panels of its own, the Trade is the same one.
    panels = property(lambda self: self.trade.panels)

    def here(self) -> bool:
        return bool(self.level) and getattr(self.world, "things", None) is self._game

    @property
    def open(self) -> bool:
        return getattr(self.panels, "open", None) == NAME

    def _body(self) -> int:
        return getattr(getattr(self.world, "player", None), "entity_id", 0) or 3

    # -- texts --
    def _tell(self, wanted: list) -> list:
        """Announces these texts and no others of this file. -> their numbers (None: no number is left, or it is taken)."""
        from . import producer
        numbers = []
        for text in wanted:
            number = text_number(text)
            if number is not None and producer.ANNOUNCED.get(number, text) != text:
                log.error("[SHOP WINDOW] the number %d is taken by something else: %r is not shown", number, text)
                number = None
            numbers.append(number)
        keep = {n for n in numbers if n is not None}
        for text, number in _texts.items():
            if number in keep:
                producer.ANNOUNCED[number] = text        # before what names it: the same message is early enough
            elif producer.ANNOUNCED.get(number) == text:
                del producer.ANNOUNCED[number]           # an announced text is in EVERY message: only those in use
        return numbers

    @staticmethod
    def _name(row) -> str:
        """The row's name; the short one when the numbers run low and the long one has none yet."""
        name = row_name(row)
        return row_name(row, short=True) if name not in _texts and scarce() else name

    def fill(self) -> None:
        """The title and the rows as the shelf is now. Never raises: a window without rows is better than none."""
        from . import shop_groups, shop_sale
        from .mail_window import plain
        self.groups, self.bare, self.short, self._free = [], False, False, self.free()
        try:
            shops, room = self.trade.shops, self._room()
            most = min(len(_parts.get("rows") or ()), room)
            back, self.back = shop_sale.group_lines(self, room), []
            self.back_selected = -1.0                    # the newest sale stands first: another thing is in that place now
            self.back = [Shown(-1, row, 0) for row in back]                 # shop_pages.shop_lines asks: is there a group?
            most = min(most, room - len(back) - 1) if back else most
            shelf = list(enumerate(self.page.lines() if self.page else shops.rows(self.keeper))) if has("stock", self.level) else []
            if self.first >= len(shelf):
                self.first = 0
            part, groups = shop_groups.cut(self, shelf, most, room)
            title = self.page.title() if self.page else shops.title(self.keeper)
            goods = sum(at >= 0 for at, _ in part)
            if shop_groups.on() and self.page is None:
                most = 3 if goods >= min(3, len(shelf)) else goods
                if goods < len(shelf):
                    log.info("[SHOP WINDOW] the messages have room for %d of %d goods", goods, len(shelf))
            if _pages() and most < 3 and has("stock", self.level):
                self.note = "Too much is around you: try it farther off"
                log.warning("[SHOP WINDOW] the messages have room for %d rows only", most)
            numbers = self._tell([plain(title, NAME_LETTERS)] + [self._name(row) for _, row in part] + [
                plain(shop_sale.hint(self), NOTE_LETTERS), plain(self.note, NOTE_LETTERS)]
                + ([shop_sale.TITLE] + [self._name(row) for row in back] if back else [])
                + [plain(group.title or title, NAME_LETTERS) for group in groups])
            if groups:                                   # they stand at the very end
                for group, number in zip(groups, numbers[len(numbers) - len(groups):]):
                    group.number = number
                numbers = numbers[:len(numbers) - len(groups)]
            if back:                                     # they stand at the end
                own = len(numbers) - len(back) - 1
                self.back_title, told, numbers = numbers[own], numbers[own + 1:], numbers[:own]
                self.back = [Shown(-1, row, number) for row, number in zip(back, told) if number is not None]
            self.title, self.note_number, self.hint_number = numbers[0], numbers.pop(), numbers.pop()
            self.rows = [Shown(at, row, number) for (at, row), number in zip(part, numbers[1:]) if number is not None]
            tell_pictures([shown.row for shown in self.rows])
            self.groups = groups if len(self.rows) == len(part) else []
            if len(self.rows) < len(part):
                log.warning("[SHOP WINDOW] %d rows have no name left to be told by (%d to %d are used up): not shown",
                            len(part) - len(self.rows), TEXT_FIRST, _last())
        except Exception as ex:  # noqa: BLE001
            log.warning("[SHOP WINDOW] the shelf could not be read: %s: %s", type(ex).__name__, ex)
            self.rows, self.back = [], []
            if self.page is not None and self.open:      # the thing it belonged to is gone
                self.hide()
                return
        chosen = next((k for k, shown in enumerate(self.rows) if getattr(shown.row, "chosen", False)), None)
        if chosen is not None:
            self.selected = float(chosen)
        if self.selected >= len(self.rows):
            self.selected = -1.0
        self.changed()

    def _cut(self, shelf: list, most: int) -> list:
        """The part of the list that is shown now, [(place on the shelf or -1, row)]; with ALTA_WINDOW_PAGES also the rows
        that turn the page or lead to another."""
        self.step = most
        if not _pages() or not has("buy", self.level):
            return shelf[self.first:self.first + most]
        from . import shop_pages
        fixed = self.page.fixed() if self.page else [] if clean() else shop_pages.shop_lines(self)
        room = most - len(fixed)
        if len(shelf) > room:                            # not all of it at once: one row turns the page
            room -= 1
            last = self.first + max(1, room) >= len(shelf)
            fixed = [shop_pages.Line("< To the first ones" if last else "More >", go=self.more)] + fixed
        self.step = max(1, room)
        return (shelf[self.first:self.first + self.step] + [(-1, line) for line in fixed])[:max(0, most)]

    def more(self) -> None:
        """The next rows; after the last ones the first again (fill)."""
        self.first += self.step or 1
        self.selected = -1.0
        self._still()
        self.fill()

    def turn(self, page) -> None:
        """To another page; None: the keeper's shelf."""
        self.page, self.first, self.selected, self.note = page, 0, -1.0, ""
        self._still()
        self.fill()

    def _still(self) -> None:
        if _pages():
            self._calm = getattr(self.world, "clock", 0.0) + CALM

    def _calmed(self) -> bool:
        return getattr(self.world, "clock", 0.0) >= self._calm

    def free(self) -> float:
        """The bits of a message that nothing has taken."""
        room, used = getattr(self.world, "room_bits", None), getattr(self.world, "used_bits", None)
        return math.inf if room is None or not callable(used) else room - used(wild=False)

    def _room(self) -> int:
        """How many rows the messages have room for now. The window's parts go out with the body, the backpack and all
        that is in it, in one message; the room is not booked, the window is open for a short time only."""
        room, used = getattr(self.world, "room_bits", None), getattr(self.world, "used_bits", None)
        if room is None or not callable(used):
            return MOST_ROWS
        more = (64, 2 * (48 + 8 * NOTE_LETTERS)) if _pages() else (0, 0)       # a page's names are 8 letters longer; the note
        return max(0, int(room - used(wild=False) - FRAME_ROOM - more[1]) // (ROW_ROOM + more[0] + (PICTURE_ROOM if pictures() else 0)))

    def changed(self) -> None:
        if self.panels is not None:
            self.panels._changed()                       # the body's scripts go out again

    # -- opening and closing --
    def show(self, keeper: int) -> str | None:
        if not self.here() or not has("frame", self.level) or self.panels is None or UI not in _parts:
            return None
        self.trade.awake()
        if self.trade.shops.keeper(keeper) is None:
            return None
        if self.open and keeper == self.keeper and self.page is None:
            return ""
        self.page = None
        self._open_at(keeper)
        log.info("[SHOP WINDOW] %s of entity %d is open: %d rows", self.trade.shops.keeper(keeper), keeper, len(self.rows))
        return ""

    def show_page(self, page) -> bool:
        """Opens the window with another list than a shelf (shop_pages.py). -> it is open."""
        if not self.here() or not has("buy", self.level) or self.panels is None or not _parts.get("rows"):
            return False
        self.page = page
        self._open_at(page.number)
        log.info("[SHOP WINDOW] the page %r of entity %d is open: %d rows", page.title(), page.number, len(self.rows))
        return True

    def _open_at(self, number: int) -> None:
        self.keeper, self.first, self.selected, self.note = number, 0, -1.0, ""
        register()
        self.fill()
        self.panels._show(NAME)
        if callable(getattr(self.world, "at", None)) and not self._watching:
            self._watching = True                        # closed and opened again within a second: still one watch
            self.world.at(self.world.clock + WATCH, self._watch)

    def hide(self) -> None:
        if self.open:
            self.panels._show(None)
        self._tell([])
        tell_pictures([])

    def _watch(self) -> None:
        """Who walks away from the keeper has the window closed, as the game does (action 16 of the part)."""
        self._watching = False
        if not self.open or not self.here():
            self._tell([])
            tell_pictures([])
            return
        from .shops import REACH
        thing, player = self.world.things.get(self.keeper), getattr(self.world, "player", None)
        if thing is None or player is None or math.dist(player.position[:2], thing.place[:2]) > REACH * FAR:
            self.hide()
            return
        from .shop_groups import ROW_BITS
        if self.short and self.first == 0 and self.free() >= self._free + ROW_BITS:      # there is more room now: more of the shelf
            self._still()
            self.fill()
        self._watching = True
        self.world.at(self.world.clock + WATCH, self._watch)

    # -- the mouse --
    def _say(self, text: str, done: bool = True) -> None:
        """Into the chat, and what the player must know also over the rows (ALTA_WINDOW_PAGES): why not, and what found no room."""
        if text:
            self.trade.say(text)
        if text and _pages():
            from .chat import hint_for
            if not done:
                text = text[:1].upper() + text[1:]
                self.note = text if len(text) <= NOTE_LETTERS else hint_for(text) or text
            elif "No room for" in text:
                self.note = "No room: it lies at your feet"
            elif "stays there" in text:
                self.note = "Your backpack could not take all of it"
            elif "It is full now" in text:
                self.note = "It is full now"

    def _why(self, text: str) -> None:
        """A click that did nothing says why: over the rows (ALTA_WINDOW_PAGES) and in the chat. Never silence."""
        self._say(text, done=False)
        self.fill()

    def _act(self, line) -> None:
        """Does what a row of a page is for. A row that only tells something says so (TELLS). In the half second after the rows
        changed nothing is done and nothing is written over them: that click is the second half of a double click."""
        if not self._calmed():
            log.info("[SHOP WINDOW] a click is left out: the rows changed less than %g s ago", CALM)
            return
        if line.act is None:
            self._why(TELLS)
            return
        try:
            self.trade.awake()
            self._say(line.act())
        except ValueError as ex:                         # trade.Refused, jobs.Refused: nothing was changed
            self._say(str(ex), done=False)
        except Exception as ex:  # noqa: BLE001 - the thing is gone, or a fault of a page: fill() closes or shows what is left
            log.warning("[SHOP WINDOW] the row could not be done: %s: %s", type(ex).__name__, ex)
            self._say("that did not work", done=False)
        self.selected = -1.0                             # the rows are others now: a second click must not hit the next one
        self._still()
        self.fill()

    def _line(self, at: int, right: bool) -> None:
        """A click on a row of a page."""
        line = self.rows[at].row
        if line.go is not None:
            line.go()
        elif right:
            self._act(line)
        elif line.act is None and line.pick is None:
            self.changed()                               # OURS: a row that only tells something is not chosen, the one before stays
        else:
            self.selected = float(at)
            if line.pick is not None:
                line.pick()
                self.fill()
            else:
                self.changed()

    def _button(self) -> None:
        """The button Buy. READ DR_Lib_Vendor, part 3800 (action 24, state 14): the game's Buy takes the chosen row, and there one is
        always chosen (SelectedRowIdx and SelectedGroupIdx start at 0). Here none is chosen at first (OURS: -1, nothing is lit), so
        without one the button says what it waits for. It does not guess the row: on a page that asks "are you sure" the only row
        that does something is the yes (carry_moves.py, lost_gear.py, a job that is given up)."""
        at = int(self.selected) if 0 <= self.selected < len(self.rows) else None
        if at is None:
            if not self._calmed():                       # the second press of a hammered button: what the first one said stays there
                log.info("[SHOP WINDOW] Buy is left out: no row is chosen, and the rows changed less than %g s ago", CALM)
                return
            self._why(CHOOSE if any(getattr(shown.row, "act", True) is not None for shown in self.rows) else NOTHING)
        elif hasattr(self.rows[at].row, "act"):
            self._act(self.rows[at].row)                 # a row of a page; one that only tells something says so
        else:
            self.buy(at)                                 # a good on the shelf, as before

    def buy(self, at: int) -> None:
        from .trade import Refused
        shown = self.rows[at]
        try:
            rows = self.trade.shops.rows(self.keeper)
            if shown.shelf >= len(rows) or rows[shown.shelf] is not shown.row:
                raise Refused("the shelf has changed, look again")
            if self.trade.shops.near() not in (None, self.keeper):
                # shops.buy takes the shelf of the keeper in front; at an outpost six of them stand side by side
                raise Refused("another shopkeeper is in front of you now, close the window and press F again")
            self._say(self.trade.shops.buy(str(shown.shelf + 1)))
        except Refused as ex:
            self._say(str(ex), done=False)
        self.fill()                                      # "3 left" is "2 left" now, and a new day has new rows

    def tab(self, at: float) -> None:
        """The tab at this place was clicked: 0 Purchase, 1 Repair (READ DR_Component_Vendor, the slot orders of states 12 and 13)."""
        from . import shop_pages
        if self.trade.shops.keeper(self.keeper) is None or not _pages():
            return                                       # a page of a thing: it has no shelf and nothing to repair
        self.turn(shop_pages.repair_tab(self) if at >= 1 else None)

    def click(self, entity: int, instance: int, state: int, event: str, value: str = "") -> bool:
        """A click in the window. -> True when it was one of this window's. `value`: the click's parameter, if it has one."""
        if not self.open or not self.here() or entity != self._body():
            return False
        if (instance, state, event) == (_parts.get(UI), U_FRAME, TAB):
            if clean():
                try:
                    self.tab(float(value.strip('" ')))
                except ValueError:
                    log.warning("[SHOP WINDOW] a tab without its number: %r", value)
            return True
        if (instance, state, event) == (_parts.get(UI), U_FRAME, X_BUTTON):
            self.hide()
            return True
        if event == X_BUTTON and (entity, instance, state) == getattr(self.panels, "_frame", None):
            self.hide()                                  # the X of the inventory that stands beside the shop
            return True
        rows, buys = _parts.get("rows") or [], has("buy", self.level)
        self.note = ""                                   # it was about the click before
        from . import shop_sale
        if shop_sale.click(self, instance, state, event):                   # ALTA_SHOP_BUYBACK=group
            return True
        from . import shop_groups
        other = shop_groups.row_at(self, instance)       # a row under the second heading or a later one
        if (instance in rows or other is not None) and state == R_ROW and event in (LEFT_CLICK, RIGHT_CLICK):
            at = rows.index(instance) if other is None else other
            if at >= len(self.rows):
                return True
            if hasattr(self.rows[at].row, "act"):
                self._line(at, event == RIGHT_CLICK)
                return True
            self.selected = float(at)
            if event == RIGHT_CLICK and buys and self._calmed():
                self.buy(at)
            elif not buys:
                log.info("[SHOP WINDOW] a click on row %d: buying with the mouse is %s=buy", at, SWITCH)
            self.changed()
            return True
        if (instance, state, event) == (_parts.get(IFACE), I_MAIN, BUY_BUTTON):
            if buys:
                self._button()
            else:
                log.info("[SHOP WINDOW] the button Buy: buying with the mouse is %s=buy", SWITCH)
            return True
        return False

    def sell(self, bag, slot: int) -> str | None:
        """A right click on a slot of the backpack while the shop is open. -> what was sold; "": said why not; None: not
        this window's business."""
        if not self.open or not self.here() or not has("sell", self.level) or bag is not getattr(self.world, "bag", None):
            return None
        from . import shop_sale
        from .trade import Refused
        if not shop_sale.beside(self):                   # a page of a box, the build menu ...: nothing is sold there
            return None
        clock = getattr(self.world, "clock", 0.0)
        stack = bag.slots.get(slot)
        if stack is None:                                # "": the second half of a double click, no word about an empty slot
            return "" if self._sold[0] == slot and clock < self._sold[1] else None
        self.note = ""
        try:
            deal = getattr(self.trade.shops, "sell_slot", None)                # this very stack; by its name another one could go
            said = deal(bag, slot, self.keeper) if deal else self.trade.shops.sell(stack[1].replace("_", " "), stack[2])
        except Refused as ex:
            self._say(str(ex), done=False)
            self.fill()                                  # why not stands over the rows
            return ""
        self._sold = (slot, clock + CALM)
        self.selected = -1.0                             # the rows are others now: BUY must not hit the next one
        self._say(said)
        if _pages() and not self.note:
            self.note = said.rstrip(".") if len(said) <= NOTE_LETTERS + 1 else "Sold"
        self.fill()                                      # the thing can be had back now
        return said

    # -- what the body's scripts say --
    def view(self) -> tuple:
        """(open, the title's number, the rows, the selected row) as the game is to see it now."""
        if not self.open or not self.here():
            return False, None, [], -1.0
        shown = (True, self.title, self.rows, self.selected)
        heading = self.note_number if self.note else self.hint_number     # else the shop's title stands there too
        return shown if heading is None else (*shown, heading)


def group_record(title: int | None, rows=()):
    """`rows`: the Shown of the group, for their pictures (ALTA_SHOP_ICONS)."""
    from .inventory import AssetRef, ListOf, StructOf
    from .producer import Text
    values = {GR_TITLE: Text(title)} if title is not None else {}
    if rows and pictures():
        items = [picture(shown.row) for shown in rows]
        if any(item is not None for item in items):
            values[GR_RESULTS] = ListOf(*(StructOf(PICKED, PICKED_MEMBERS, {} if item is None else {PICKED_ASSET: AssetRef(item)})
                                          for item in items))
    return StructOf(GROUP_RESULT, GROUP_RESULT_MEMBERS, values)


def state_of(netid: int, state: dict, entity: int, instances: dict, view: tuple, now: str, parts: dict | None = None) -> dict | None:
    """The state of one of the five scripts. `view` is Window.view(). `parts`: other parts than _parts (shop_sale.with_parts)."""
    from .inventory import AssetRef, EntityRef, ListOf, StructOf
    from .mail_window import PlainText, entity_copies, index_copies
    from .producer import NodeHandle, Text
    from .purse import CURRENCY, BigNumber, FunctionRef
    is_open, title, rows, selected, *extra = view
    heading = extra[0] if extra else title               # over the rows; the frame keeps the title
    members, full = state.get("var_members"), all_bits()
    parts = _parts if parts is None else parts
    ui, iface, group, row_parts = parts.get(UI), parts.get(IFACE), parts.get(GROUP), parts.get("rows") or []
    if (netid, members) == (VENDOR, 15) and has("frame", now) and ui:
        values = {**(state.get("var_values") or {}), V_PANEL_ENUM: AssetRef(PANEL)}
        values.pop(V_INTERACTORS, None)                  # `state` is what was made the time before (ds/server.py, state_now)
        if is_open:
            values[V_INTERACTORS] = ListOf(EntityRef(entity))
        if note():
            state = dict(state, nodes=VENDOR_NODES, custom_data={EACH_INTERACTOR: entity_copies([(ui, entity)])})
        bits = V_AVAILABLE | ((V_IN | V_OUT | V_EACH) if full else 0)
        return dict(state, branch_value=state.get("branch_value", 0) | bits, var_values=values)
    if (netid, members) == (UI, 8) and has("frame", now) and ui:
        values = {U_PANEL_WIDGET: NodeHandle(entity, ui, U_FRAME), U_SRC: EntityRef(entity)}
        if HUD in instances:
            values[U_PANELS_WIDGET] = NodeHandle(entity, instances[HUD], HUD_PANEL_LAYER)
        calls = bool(iface) and has("shelf", now)
        if calls:
            values[U_VENDOR_WIDGET] = NodeHandle(entity, iface, I_MAIN)
        bits = U_LINK
        if is_open:
            panels = (PANEL, INVENTORY_PANEL) if has("sell", now) and _beside() else (PANEL,)
            values[U_VISIBLE], values[U_HAS_DATA] = ListOf(*map(AssetRef, panels)), True
            if title is not None:
                values[U_TITLE] = Text(title)
            bits |= U_SRC_BIT | U_DATA_BIT | U_OPEN | ((U_FRAME_BIT | (U_CALLS if calls else 0)) if full else 0)
            if calls and data_bit():                     # as a real server has the call while it runs: found, and its Data
                bits |= U_CALLS | U_CALL_DATA
        return dict(state, branch_value=bits, var_values=values)
    if (netid, members) == (IFACE, 19) and has("shelf", now) and iface:
        values = {I_WIDGET: NodeHandle(entity, iface, I_MAIN), I_FILTER: FunctionRef(entity, iface, I_FILTER_STATE),
                  I_FILTER_GROUP: AssetRef(FILTER_GROUP), I_VENDOR: EntityRef(entity), I_ROW: float(selected)}
        bits = 0
        if is_open:
            lists = ListOf(group_record(heading, rows[:len(row_parts)] if has("stock", now) else ()))
            values[I_LISTS], values[I_FILTERED] = lists, lists
            bits = I_IN | I_NO_BUYBACK | ((I_WIDGET_BIT | I_EACH | I_OUT) if full else 0)
        if group:
            state = dict(state, nodes=IFACE_NODES, custom_data={I_EACH_GROUP: index_copies([(group, 0)])})
        return dict(state, branch_value=bits, var_values=values)
    if (netid, members) == (GROUP, 4) and has("shelf", now) and group:
        shown = rows[:len(row_parts)] if has("stock", now) else []
        values = {G_WIDGET: NodeHandle(entity, group, G_HEADER)}
        bits = G_LINK
        if is_open:
            values[G_LIST] = group_record(heading, shown)
            if shown:
                values[G_INDICES] = ListOf(*(float(k) for k in range(len(shown))))
            bits |= (G_ANY if shown or not has("stock", now) else 0) | ((G_WIDGET_BIT | (G_EACH if shown else 0)) if full else 0)
        if row_parts:
            told = number_copies([(row_parts[k], k) for k in range(len(shown))] if is_open else [])
            state = dict(state, nodes=GROUP_NODES, custom_data={G_EACH_ROW: told})
        return dict(state, branch_value=bits, var_values=values)
    if (netid, members) == (ROW, 6) and has("stock", now) and "shop_row" in state:
        at = state["shop_row"]
        if not is_open or at >= len(rows) or at >= len(row_parts):
            return dict(state, branch_value=0, var_values={})
        row = rows[at].row
        cost = {IC_COUNT: BigNumber(0.0 if getattr(row, "pay", None) else row.price), IC_CURRENCY: AssetRef(CURRENCY[row.money])}
        if (item := pay_item(row)) is not None:          # ALTA_WINDOW_ICONS
            cost = {IC_COUNT: BigNumber(item[1]), IC_ITEM: AssetRef(item[0])}
        values = {R_STACK: StructOf(ITEM_STACK, ITEM_STACK_MEMBERS, {IS_COUNT: float(row.pieces)}),
                  R_COST: StructOf(ITEM_COST, ITEM_COST_MEMBERS, cost),
                  R_NAME: PlainText(rows[at].number), R_WIDGET: NodeHandle(entity, row_parts[at], R_ROW), R_IDX: float(at)}
        return dict(state, branch_value=R_LINK | (R_WIDGET_BIT if full else 0), var_values=values)
    return None


def register() -> None:
    """Makes the window known by its name to panels.py and windows.py, without a key and without a script of its own
    there (this file sends it). Only called when the window is opened, so nothing changes while the switch is off."""
    from . import panels, windows
    panels.PANEL_ASSET.setdefault(NAME, PANEL)
    windows.WINDOWS.setdefault(NAME, windows.Window(PANEL, UI, 8, frame=U_FRAME, x=X_BUTTON,
                                                    why_not="it is opened at a shopkeeper (shop_window.py)"))


# ---- the hooks (the lines for them are in the note) --------------------------------------------------------------
def body_scripts(extra: str) -> str:
    """The body's scripts plus the vendor script. At the end, so that the numbers of the others stay.
    HOOK: panels.HudPanels.body_scripts."""
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if str(HUD) not in have or str(VENDOR) in have or not has("frame"):
        return extra
    return f"{extra},{VENDOR}"


def with_copies(instances: list) -> list:
    """The body's script instances [(number, script, state)] plus the parts that are started by one another: the panel, the
    vendor procedure, its one group and the rows. HOOK: panels.HudPanels.with_copies."""
    _parts.clear()
    numbers = {netid: number for number, netid, _ in instances}
    if VENDOR not in numbers or not has("frame"):
        return instances
    out, number = list(instances), max(n for n, _, _ in instances)

    def add(netid: int, parent: int, **more) -> int:
        nonlocal number
        number += 1
        out.append((number, netid, dict(_shape(netid), parent=parent, **more)))
        return number
    _parts[UI] = add(UI, numbers[VENDOR])
    if has("shelf"):
        _parts[IFACE] = add(IFACE, _parts[UI])
        _parts[GROUP] = add(GROUP, _parts[IFACE])
    if has("stock"):
        _parts["rows"] = [add(ROW, _parts[GROUP], shop_row=at) for at in range(row_count())]
        from . import shop_sale
        shop_sale.group_copies(_parts)                    # ALTA_SHOP_BUYBACK=group: only the numbers
    return out


def _window():
    return _now if _now is not None and _now.here() else None


def _beside() -> bool:
    """The inventory stands beside what the window shows now (ALTA_SHOP_WINDOW=sell)."""
    from . import shop_sale
    return shop_sale.beside(_window())


def live_state(netid: int, state: dict, entity: int, instances: dict) -> dict | None:
    """The state of one of the body's scripts as the shop window needs it; None for every other script and always while
    the switch is off. HOOK: panels.HudPanels.live_state."""
    now = level()
    if not now or netid not in (VENDOR, UI, IFACE, GROUP, ROW):
        return None
    try:
        window = _window()
        return state_of(netid, state, entity, instances, window.view() if window else (False, None, [], -1.0), now)
    except Exception as ex:  # noqa: BLE001
        log.error("[SHOP WINDOW] the state of script %d could not be written: %s: %s", netid, type(ex).__name__, ex)
        return None


def beside(netid: int, made: dict, open_name: str | None) -> dict:
    """With `sell`: while the shop is open the HUD's list of open windows also holds the inventory, and the inventory's
    script is told so, as the game's own vendor procedure does (state 10 of 3800). `made` is what panels.py made for the
    HUD script (279) or the inventory script (703). -> `made` itself in every other case.
    HOOK: the last line of panels.HudPanels.live_state."""
    if open_name != NAME or netid not in (HUD, INVENTORY) or not has("sell") or not _beside():
        return made
    from .inventory import AssetRef, ListOf
    both = ListOf(AssetRef(PANEL), AssetRef(INVENTORY_PANEL))
    values = dict(made.get("var_values") or {})
    if netid == HUD:
        values[HUD_VISIBLE] = both
        return dict(made, var_values=values)
    values[INV_VISIBLE] = both
    return dict(made, branch_value=made.get("branch_value", 0) | 1, var_values=values)


def current(trade) -> Window:
    """The window of this join, made when it is first asked for."""
    global _now
    if _now is None or not _now.here() or _now.trade is not trade:
        _now = Window(trade)
    return _now


def show(trade, keeper: int) -> str | None:
    """F at a shopkeeper. -> None: the window is off or cannot open, say the chat line as before; "": it is open.
    HOOK: trade.Trade._keys."""
    if not level():
        return None
    try:
        return current(trade).show(keeper)
    except Exception as ex:  # noqa: BLE001 - the chat line is still there
        log.warning("[SHOP WINDOW] it does not open: %s: %s", type(ex).__name__, ex)
        return None


def feed_click(entity: int, instance: int, state: int, event: str, texts=()) -> bool:
    """A click in one of the game's windows. -> True when it was this window's. HOOK: panels.HudPanels.feed_click."""
    window = _window()
    if window is None:
        return False
    try:
        return window.click(entity, instance, state, event, str(texts[0]) if texts else "")
    except Exception as ex:  # noqa: BLE001
        log.warning("[SHOP WINDOW] the click: %s: %s", type(ex).__name__, ex)
        return False


def primary(bag, slot: int) -> str | None:
    """A right click on a slot of a container. -> None: not the shop's business (the item is used as before); "": it was,
    and nothing was sold (the chat says why); else what was sold. HOOK: item_moves.ItemMoves._answer, PrimaryAction."""
    window = _window()
    if window is None:
        return None
    try:
        return window.sell(bag, slot)
    except Exception as ex:  # noqa: BLE001
        log.warning("[SHOP WINDOW] the sale: %s: %s", type(ex).__name__, ex)
        return ""


def command(trade, rest: str) -> str | None:
    """"/shop open", "/shop close", "/shop more". None for everything else of /shop, and for all of it while the switch
    is off. HOOK: trade_commands.TradeCommands.cmd_shop."""
    word = rest.strip().lower()
    if word not in ("open", "window", "close", "more") or not level():
        return None
    if word == "close":
        if _window() is not None:
            _window().hide()
        return "The shop window is closed."
    if word == "more":
        window = _window()
        if window is None or not window.open:
            return "The shop window is not open."
        window.more()
        return f"From row {window.first + 1} on."
    keeper = trade.shops.near()
    if keeper is None:
        return "There is no shopkeeper in front of you."
    if (why := trade.shops.closed(keeper)):
        return why[:1].upper() + why[1:] + "."
    return "The shop window is open." if show(trade, keeper) is not None else f"The shop window cannot open ({SWITCH}=frame, and a HUD)."
