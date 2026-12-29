"""Every window and HUD part that panels.py serves, each declared ONCE (24 December 2026). OURS: an order of the code.
Nothing here is sent: no form, no script, no text and no number is new, and the bytes are the same as before.

WHY. panels.HudPanels has four chains, and every window had a line of its own in each of them, written by hand:
  scripts  body_scripts   which scripts stand on the player's body (each part adds its own at the end)
  copies   with_copies    the parts of a window that are started by one another: further instances on the body
  click    feed_click     a click in a window: the first part that says "mine" has it
  live     live_state     the state of each of the body's scripts as it is to be now
A window that was forgotten in one of them did nothing there and nothing said so (code review of 24 December, note 8).
Now a window says once, in a `declare` below, what it is, how it opens and closes, what a rejoin does with it, and what
it does in each of the four chains, with a number for its place there. panels.py walks the chains made from that.

A NEW WINDOW: one `declare` in PARTS. Each of the four chains needs an answer: `at`/`first`/`then` with the order number,
or `no("why it has no part in this chain")`. What is forgotten is found when the first HudPanels is made (`check`):
a test run stops there with all that is missing; a real run logs a warning and plays on. What cannot be run (a step that
cannot be called, every step of a part that is no module) is in no chain, so a join never stops at it.
tests/test_window_registry.py also finds a window module of ds/world that is not declared at all.

THE ORDER is that of panels.py before this file, line for line (tests/test_window_registry.py holds the old chains and
compares). The numbers go in tens, so that a new part finds room. It matters: each part adds its scripts and its copies
at the END, so the place in the chain is the instance number on the body, and in `live` the first answer wins.

`live` has three kinds of step:
  first(...)            its answer, when it has one, is the state: nobody after it is asked
  then(...)             it gets what the steps before made (`c.made`, None: nothing yet) and its answer goes on to the next
  on=OTHER / on=OWN     only for the scripts that are not, or are, the HUD's (279) and the inventory's (703) own
Two optional chains more: `key` (a window's key or its name on the bar: True = this part took it, the game's window
stays shut) and `opened` (told of every opening and closing).

What a step is called with: `m` the part itself (its module; for `held` parts the object on the HudPanels, and the step
is left out while that is None), `p` the HudPanels, and the chain's own value. The hook is looked up in the module at
every call, as `from . import x` did, so a test that puts another function there is still asked.

NOT HERE (ds/server.py wires these itself; review item 7): what a part does at a join (`joined`, by name in
_join_windows), its keys (`feed_input`), a value that leaves a window part (`feed`, `feed_exit`), parts that are put on
the body later (`with_parts`, `with_page`, `with_tip`) and `announce`. `opens`, `closes` and `rejoin` below say in words
where each of them is; EXCEPTIONS and SERVER_PARTS name the modules that look like a window and are not declared."""
from __future__ import annotations

import importlib
import importlib.util
import logging
import os
import sys
from typing import NamedTuple

log = logging.getLogger("ds.windows")

CHAINS = ("scripts", "copies", "click", "live")          # each window must answer these four
MORE = ("key", "opened")                                 # these two only when it has something to say
ANY, OTHER, OWN = "any", "other", "own"                  # `live`: which of the body's scripts a step is asked for


class Step(NamedTuple):
    order: int                                           # its place in the chain: the smaller, the earlier
    call: object                                         # f(m, p, value); see the head of the file
    first: bool = False                                  # `live` only: a true answer ends the chain
    on: str = ANY                                        # `live` only


class No(str):
    """Why a window has no part in a chain. An empty reason is none."""


def at(order: int, call) -> Step:
    return Step(order, call)


def first(order: int, call, on: str = ANY) -> Step:
    return Step(order, call, True, on)


def then(order: int, call, on: str = OTHER) -> Step:
    return Step(order, call, False, on)


def no(why: str) -> No:
    return No(why)


class Part(NamedTuple):
    name: str                                            # the module in ds/world; a `held` part: the member of HudPanels
    what: str | None                                     # what the player sees
    opens: str | None                                    # how it comes on the screen
    closes: str | None                                   # how it goes
    rejoin: str | None                                   # what a new join does with it, and who does it
    scripts: object
    copies: object
    click: object
    live: object
    key: object
    opened: object
    held: bool


def declare(name: str, *, what: str | None = None, opens: str | None = None, closes: str | None = None, rejoin: str | None = None,
            scripts=None, copies=None, click=None, live=None, key=None, opened=None, held: bool = False) -> Part:
    """One window or HUD part. Nothing is checked here, so that a fault in it never stops the server: see `faults`."""
    return Part(name, what, opens, closes, rejoin, scripts, copies, click, live, key, opened, held)


class Click(NamedTuple):
    entity: int
    instance: int
    state: int
    event: str
    texts: tuple


class Live:
    """One call of live_state: the script, what it was given, and what the steps so far made of it."""
    __slots__ = ("netid", "state", "entity", "instances", "backpack", "made", "own")

    def __init__(self, netid: int, state: dict, entity: int, instances: dict, backpack: int) -> None:
        self.netid, self.state, self.entity, self.instances, self.backpack = netid, state, entity, instances, backpack
        self.made = None                                 # what the `then` steps made so far
        self.own = None                                  # is it the HUD's or the inventory's own script (panels says)


_HOOK = "its own lines in ds/server.py"

PARTS = (
    declare("chat", held=True,
            what="the chat box (script 1335), ALTA_CHAT",
            opens="the chat key; a line of the server shows by itself",
            closes="Escape, or the box says it is done (OnDesireChanged)",
            rejoin="made anew with the HudPanels of every game that connects: no line is kept",
            scripts=at(10, lambda m, p, extra: m.body_scripts(extra)),
            copies=no("the box is one script, the game makes its lines itself"),
            click=at(10, lambda m, p, c: m.feed_click(c.entity, c.instance, c.state, c.event, c.texts)),
            live=first(10, lambda m, p, c: m.live_state(c.netid, c.state, c.entity, c.instances))),
    declare("purse", held=True,
            what="the money at the bottom of the inventory window (the purse, script 880, and one copy of 801 for each currency), ALTA_MONEY",
            opens="with the inventory",
            closes="with the inventory",
            rejoin="made anew with the HudPanels (purse.from_env); the save puts the amounts back",
            scripts=at(20, lambda m, p, extra: m.body_scripts(extra)),
            copies=at(10, lambda m, p, made: m.with_copies(made)),
            click=no("the money cannot be clicked"),
            live=first(20, lambda m, p, c: m.live_state(c.netid, c.state, c.entity, c.instances))),
    declare("panels",
            what="the HUD's list of open windows (279), the bar with their names, and the inventory window (703)",
            opens="I or Tab; a window's key or its name on the bar (windows.py has the table)",
            closes="the same key again, Escape, Cancel, Close all, or the X of the window",
            rejoin="a new HudPanels for every game that connects (ds/server.py): no window is open",
            scripts=no("279 and 703 are among the body's default scripts (ALTA_BODY_EXTRA_SCRIPTS)"),
            copies=no("neither has parts that are started by another"),
            click=at(60, lambda m, p, c: p._own_click(c.entity, c.instance, c.state, c.event)),
            live=(first(30, lambda m, p, c: p._begin(c)),
                  then(220, lambda m, p, c: p._own_state(c.netid, c.state, c.entity, c.instances, c.backpack), on=OWN))),
    declare("windows",
            what="the game's windows behind the bar: character, crafting, map, social, ranch, both challenge windows "
                 "(one script each, frame and title), ALTA_WINDOWS",
            opens="its key or its name on the bar (panels.py)",
            closes="the same again, Escape, Cancel, Close all, its X (an event of its frame, or a value that leaves its part: feed_exit)",
            rejoin="a table: nothing of a join is kept in it. The rows that the shop, mail, job and horse windows add "
                   "when they first open (register) stay for the whole run",
            scripts=at(30, lambda m, p, extra: m.body_scripts(extra, p.windows)),
            copies=no("each is one script"),
            click=no("the bar and the X are answered by panels.py (the step of `panels`)"),
            live=then(130, lambda m, p, c: m.live_state(c.netid, c.state, c.entity, c.instances, p.windows, p.shown))),
    declare("craft_window",
            what="the button Craft inside the game's crafting window (the storage accessor), ALTA_CRAFT_BUTTON; and with "
                 "ALTA_LEARN_WINDOW the list without what is not learned",
            opens="with the crafting window (K)",
            closes="with the crafting window",
            rejoin="craft_window.joined(world, changed), called by crafting.Crafting for each join",
            scripts=at(40, lambda m, p, extra: m.body_scripts(extra)),
            copies=no("the accessor is one script"),
            click=no(f"the button comes as a one-shot: trade.crafting.feed, {_HOOK} (_on_one_shots)"),
            live=then(150, lambda m, p, c: m.live_state(c.netid, c.made, c.state, c.backpack))),
    declare("station_window",
            what="the crafting window with what a station makes (another copy of 356 on the body), ALTA_STATION_WINDOW",
            opens="F at a station the player put up, or one of the world",
            closes="as the crafting window: its X, K, Escape; walking away; F turns to the upgrades where there are any",
            rejoin="station_window.joined(server), by name in _join_windows: no station is used",
            scripts=no(f"its copy is on the body only while a station is used: with_parts, {_HOOK} (wire_instances)"),
            copies=no("the same"),
            click=no("the clicks are the crafting window's: trade.crafting.feed; its X: panels.feed_exit"),
            live=no("with_parts writes the state itself, out of what the chain gave the hand's copy")),
    declare("menus",
            what="the player's name in the character window and the script of the list of attributes, ALTA_MENUS",
            opens="with the character window (C)",
            closes="with the character window",
            rejoin="menus.announce(name), called by ds/server.py before the body's scripts are put together; the "
                   "numbers of the names (_names) stay for the run",
            scripts=at(50, lambda m, p, extra: m.body_scripts(extra)),
            copies=no("one script"),
            click=no("nothing in it is clicked"),
            live=first(120, lambda m, p, c: m.live_state(c.netid, c.state, p.player_name), on=OTHER)),
    declare("challenge_list",
            what="the game's own list of challenges in the personal window (the challenge manager), ALTA_CHALLENGE_LIST",
            opens="with the personal challenge window (L)",
            closes="with that window",
            rejoin="challenge_list.joined(world, body, changed), called by ds/server.py when the body's things are "
                   "made; the save keeps the group that was shown (world_save.py)",
            scripts=at(60, lambda m, p, extra: m.body_scripts(extra)),
            copies=no("its sets are things of the world, not copies on the body"),
            click=no(f"the chosen tab comes as a value that leaves the window: challenge_list.feed, {_HOOK}"),
            live=then(180, lambda m, p, c: m.live_state(c.netid, c.made, c.state, c.entity))),
    declare("mail_window",
            what="the game's own mail window: frame, the list of letters, the page of a letter, ALTA_MAIL_WINDOW",
            opens=f"F at the mailbox (mail_window.feed_input, {_HOOK}) or /mail open",
            closes="its X, Escape, Tab, or walking away",
            rejoin="mail_window.joined(server) in _join_windows: a new window, the texts of the join before are taken back",
            scripts=at(70, lambda m, p, extra: m.body_scripts(extra)),
            copies=at(20, lambda m, p, made: m.with_copies(made)),
            click=at(20, lambda m, p, c: m.feed_click(c.entity, c.instance, c.state, c.event)),
            live=first(60, lambda m, p, c: m.live_state(c.netid, c.state, c.entity, c.instances))),
    declare("job_window",
            what="the line of the taken job under the compass, and the game's own job window, ALTA_JOB_WINDOW",
            opens="F at a job board (job_board.py; jobs.py passes the key on) or /job window",
            closes="its X, Escape, Tab, or walking away",
            rejoin="job_window.joined(world, jobs, changed) in _join_windows: the old one is closed, a new one made",
            scripts=at(80, lambda m, p, extra: m.body_scripts(extra)),
            copies=at(40, lambda m, p, made: m.with_copies(made)),    # adds nothing: its scripts are on the body only while it is open (with_parts)
            click=no(f"its clicks and 'abandon this job' are read by job_window.feed, {_HOOK}"),
            live=then(160, lambda m, p, c: m.live_state(c.netid, c.made or c.state, c.entity) or c.made)),
    declare("hud_status",
            what="the big message in the middle of the screen (1434) and the food bar (625), ALTA_HUD_STATUS",
            opens="by itself: a challenge done, a tier, a reward; the bar is always there",
            closes="the message fades by itself",
            rejoin="hud_status.joined(server) in _join_windows: its listener is taken off, a new one made",
            scripts=at(90, lambda m, p, extra: m.body_scripts(extra)),
            copies=no("two scripts, no parts"),
            click=no("nothing in it is clicked"),
            live=first(50, lambda m, p, c: m.live_state(c.netid, c.state, c.entity, c.instances))),
    declare("red_message",
            what="the lines under the compass (659, a copy of 994 for each), ALTA_RED_LINE",
            opens="by itself: something is refused or told",
            closes="after 8 seconds, or when the next one takes its place: the game says so (OnRemove)",
            rejoin="red_message.joined(server), by name in _join_windows",
            scripts=no(f"they are on the body only for a while: red_message.with_parts, {_HOOK} (wire_instances)"),
            copies=no("the same"),
            click=at(58, lambda m, p, c: m.feed_click(c.entity, c.instance, c.state, c.event)),
            live=no("the same")),
    declare("hud_track",
            what="the name of the area at the top right (713) and the pinned challenges, ALTA_HUD_TRACK",
            opens="by itself; /challenges pin pins a challenge",
            closes="by itself",
            rejoin="hud_track.joined(server), by name in _join_windows; the save keeps the pins (world_save.py)",
            scripts=at(100, lambda m, p, extra: m.body_scripts(extra)),
            copies=no(f"the pinned boxes are parts of the tip box: tip_widget.with_tip, {_HOOK}"),
            click=no("nothing in it is clicked"),
            live=(then(170, lambda m, p, c: m.live_state(c.netid, c.made or c.state) or c.made),
                  then(190, lambda m, p, c: m.panel_state(c.netid, c.made)))),
    declare("shop_window",
            what="the game's own shop window, which is also THE LIST WINDOW of shop_pages.py (selling, jobs, storage, "
                 "upgrades, loot, building, the company's page ...), ALTA_SHOP_WINDOW, ALTA_WINDOW_PAGES",
            opens="F at a shopkeeper or at a thing that has a page (trade.py), /shop open",
            closes="its X, Escape, Tab, or walking away",
            rejoin="no `joined`: shop_window.current(trade) makes a new window when the trade is another one; the "
                   "numbers of its texts stay for the whole run (and in window_texts.txt beside a save)",
            scripts=at(110, lambda m, p, extra: m.body_scripts(extra)),
            copies=at(30, lambda m, p, made: m.with_copies(made)),
            click=at(30, lambda m, p, c: m.feed_click(c.entity, c.instance, c.state, c.event, c.texts)),
            live=(first(80, lambda m, p, c: m.live_state(c.netid, c.state, c.entity, c.instances)),
                  then(230, lambda m, p, c: m.beside(c.netid, c.made, p.open), on=OWN))),
    declare("loot_panel",
            what="the game's own loot window: a box's things as tiles, the inventory beside it, ALTA_LOOT_PANEL; and the same "
                 "window for storage boxes and the horse's bags (box_panel.py), ALTA_BOX_PANEL, ALTA_BAGS_PANEL",
            opens="F at a box that has a window (loot_window.py); box_panel.at_thing, box_panel.at_animal",
            closes="Close, the X of the inventory, Escape, Tab, Loot All, F, or walking away",
            rejoin="loot_window.joined(server) makes a new one, box_panel.joined(server) the other",
            scripts=no("its script 5344 is on the body only while it is open: with_parts, ds/server.py"),
            copies=no("the same"),
            click=at(35, lambda m, p, c: m.feed_click(c.entity, c.instance, c.state, c.event)),
            live=then(240, lambda m, p, c: m.live_state(c.netid, c.made), on=OWN)),
    declare("salvage_window",
            what="the salvage station's own window: two fields of tiles, Start, Stop, Take All, ALTA_SALVAGE_WINDOW",
            opens="F at a salvage station (shop_pages.at_thing)",
            closes="its X, the X of the inventory, Escape, Tab, or walking away",
            rejoin="salvage_window.joined(server) makes a new one; the station keeps what is in it",
            scripts=no("its scripts 2743 and 4563 are on the body only while it is open: with_parts, ds/server.py"),
            copies=no("the same"),
            click=at(37, lambda m, p, c: m.feed_click(c.entity, c.instance, c.state, c.event)),
            live=then(250, lambda m, p, c: m.live_state(c.netid, c.made), on=OWN)),
    declare("stable_panel",
            what="the game's own window at a Manage Stables table, My Stable, ALTA_STABLE_PANEL",
            opens="F at the table (ranch.at_thing, stable_panel.open_at)",
            closes="its X, Escape, Tab, or walking away",
            rejoin="an opening belongs to one join (Opening.here): the next F makes a new one",
            scripts=no("its scripts are on the body only while it is open: with_parts, ds/server.py"),
            copies=no("the same"),
            click=at(46, lambda m, p, c: m.feed_click(c.entity, c.instance, c.state, c.event)),
            live=no("it needs nothing of the other scripts; the HUD has its list of windows from panels.PANEL_ASSET")),
    declare("ask_window",
            what="the game's own question with two buttons, and a field for typing (6101 and 7479)",
            opens="ask_window.ask, called by stable_panel.py while its window is open",
            closes="either button, Escape, or the window under it closes",
            rejoin="a question belongs to one join (Asked.here)",
            scripts=no("its scripts are on the body only while something is asked: with_parts, ds/server.py"),
            copies=no("the same"),
            click=at(47, lambda m, p, c: m.feed_click(c.entity, c.instance, c.state, c.event, c.texts)),
            live=no("the dialog hangs in a layer of its own and needs no other script")),
    declare("lawless_marks",
            what="the game's own sign for lawless land on the HUD (397), ALTA_LAWLESS_SIGN",
            opens="by itself, in lawless land",
            closes="by itself",
            rejoin="lawless_marks.joined(server), by name in _join_windows",
            scripts=at(120, lambda m, p, extra: m.body_scripts(extra)),
            copies=no("one script"),
            click=no("nothing in it is clicked"),
            live=first(110, lambda m, p, c: m.live_state(c.netid, c.state, c.entity, c.instances))),
    declare("horse_window",
            what="the game's own window of a horse or mule for sale: picture, stars, traits, price, BUY, ALTA_HORSE_WINDOW",
            opens=f"F at an animal for sale (horse_window.feed_input, {_HOOK})",
            closes="its X, Escape, Tab, walking away, or BUY",
            rejoin="no `joined`: horse_window.window_of(server) makes a new window for another server or world; its "
                   "texts are announced only while it is open",
            scripts=at(130, lambda m, p, extra: m.body_scripts(extra)),
            copies=at(60, lambda m, p, made: m.with_copies(made)),
            click=at(40, lambda m, p, c: m.feed_click(c.entity, c.instance, c.state, c.event)),
            live=first(90, lambda m, p, c: m.live_state(c.netid, c.state, c.entity, c.instances))),
    declare("paper_doll",
            what="clothing and weapons round the body in the character window (script 312), ALTA_PAPER_DOLL",
            opens="with the character window (C)",
            closes="with the character window",
            rejoin="paper_doll.joined(server) in _join_progress, after the clothing is there",
            scripts=at(140, lambda m, p, extra: m.body_scripts(extra)),
            copies=no("the places are things of the world"),
            click=no("a thing dragged onto a place is an item move: item_moves.py asks paper_doll.answer"),
            live=first(40, lambda m, p, c: m.live_state(c.netid, c.state))),
    declare("menu_fill",
            what="what stands inside the ranch window and in the list of attributes, ALTA_MENUS=ranchtext, ranchui, statlist",
            opens="with the ranch window (U) or the character window (C)",
            closes="with them",
            rejoin="menu_fill.joined(server), by name in _join_windows; menus.announce has its texts announced",
            scripts=no("the ranch window's script is a row of windows.py, the attributes' script is added by menus.py"),
            copies=at(50, lambda m, p, made: m.with_copies(made)),
            click=no("nothing in it is clicked"),
            live=then(210, lambda m, p, c: m.live_state(c.netid, c.made, c.state, c.entity, c.instances, p.open))),
    declare("pickup",
            what="the game's own notice 'you got this' at the side of the screen, ALTA_PICKUP",
            opens="by itself, when something comes into the backpack",
            closes=f"it fades; the game says so by a value that leaves its part: pickup.feed_exit, {_HOOK}",
            rejoin="pickup.joined(server), by name in _join_windows: the numbers of the join before are taken back",
            scripts=no("its part hangs under script 650, which the backpack puts on the body"),
            copies=at(70, lambda m, p, made: m.with_copies(made)),
            click=no("it cannot be clicked"),
            live=first(70, lambda m, p, c: m.live_state(c.netid, c.state, c.entity, c.instances))),
    declare("glider",
            what="the two scripts of an open glider (1872, 382), ALTA_GLIDER_FLIGHT",
            opens=f"Space in the air (glider.feed_input, {_HOOK})",
            closes="F, or the ground",
            rejoin="glider.joined(server), by name in _join_windows",
            scripts=no("both scripts are put at the end of the instances by with_copies, asleep until it opens"),
            copies=at(80, lambda m, p, made: m.with_copies(made)),
            click=no("it cannot be clicked"),
            live=first(100, lambda m, p, c: m.live_state(c.netid, c.state, c.entity, c.instances))),
    declare("emotes",
            what="the game's own wheel of emotes (script 119), ALTA_EMOTES=wheel",
            opens=f"B held (emotes.feed_input, {_HOOK})",
            closes="B let go",
            rejoin="emotes.joined(server), by name in _join_windows",
            scripts=no(f"119 and its parts are put on the body later: emotes.with_parts, {_HOOK} (wire_instances)"),
            copies=no("the same: emotes.with_parts"),
            click=at(50, lambda m, p, c: m.feed_click(c.entity, c.instance, c.state, c.event)),
            live=no("emotes.with_parts writes the states of its parts itself")),
    declare("ammo_wheel",
            what="the game's own wheel of the kinds of ammunition (script 716, its parts), ALTA_AMMO_WHEEL",
            opens="R held with a gun in the hand (ammo_wheel.keys, called by weapons.WeaponAnimation.feed_input)",
            closes="R let go, a click in it, another weapon, or a window",
            rejoin="ammo_wheel.joined(server), by name in _join_windows: a new one, kept at server and panels",
            scripts=no(f"its scripts are put on the body only while it is up: ammo_wheel.with_parts, {_HOOK} (wire_instances)"),
            copies=no("the same: ammo_wheel.with_parts"),
            click=at(55, lambda m, p, c: m.feed_click(p, c.instance, c.state, c.event)),
            live=no("ammo_wheel.with_parts writes the states of its parts itself")),
    declare("tool_wheel",
            what="the game's own wheel of tools (script 225, already on the body), ALTA_TOOL_WHEEL=1",
            opens="X held (tool_wheel.keys, asked by weapons.feed_input)",
            closes="X let go, a click on a tool, a window, another weapon",
            rejoin="tool_wheel.joined(server), by name in _join_windows",
            scripts=no(f"the copies are put on the body later: tool_wheel.with_parts, {_HOOK} (wire_instances)"),
            copies=no("the same: tool_wheel.with_parts"),
            click=at(56, lambda m, p, c: m.feed_click(p, c.instance, c.state, c.event)),
            live=no("tool_wheel.with_parts writes the state of 225 itself while the wheel is open")),
    declare("challenge_window",
            what="the title of the personal challenge window, and what was counted, said in the chat when one of the "
                 "two windows opens, ALTA_CHALLENGE_WINDOW",
            opens="with a challenge window (L, J)",
            closes="with it",
            rejoin="no `joined`: progression.from_env gives it the challenges of the join (challenge_window.use). Its "
                   "`announce` (the two texts of the title) is called by menus.announce, before the body's scripts are made",
            scripts=no("the window's script (932) is a row of windows.py"),
            copies=no("one script"),
            click=no("nothing in it is clicked"),
            live=then(140, lambda m, p, c: m.live_state(c.netid, c.made) or c.made),
            opened=at(10, lambda m, p, name: m.opened(name, getattr(p.chat, "lines", None)))),
    declare("company",
            what="the game's own company window (the party challenge window pointed at the company), ALTA_COMPANY",
            opens="with the party challenge window (J)",
            closes="with it",
            rejoin="company.joined(server), by name in _join_windows",
            scripts=no("the window's script (932) is a row of windows.py; the company itself is a thing of the world"),
            copies=no(f"what it puts on the body goes later: company.with_parts, {_HOOK} (wire_instances)"),
            click=no(f"the chosen tab comes as a value that leaves the window: company.feed, {_HOOK}"),
            live=then(200, lambda m, p, c: m.live_state(c.netid, c.made, c.state, c.entity)),
            key=at(4, lambda m, p, name: m.key(p, name))),
    declare("company_window",
            what="the game's own company window with the player's body as the holder of the challenges, ALTA_COMPANY_WINDOW",
            opens="J, or the company's name on the bar; the first time in a join about two seconds later",
            closes="J again, its X, Escape, Tab, or another window",
            rejoin="company_window.joined(server), by name in _join_windows; the save keeps the tab (company_tab)",
            scripts=no("the window's script (932) is a row of windows.py, the manager's is challenge_list's"),
            copies=no(f"the tier goes on the body while it is open: company_window.with_parts, {_HOOK} (wire_instances)"),
            click=no(f"the chosen tab comes as a value that leaves the window: company_window.feed, {_HOOK}"),
            live=then(205, lambda m, p, c: m.live_state(c.netid, c.made, c.entity)),
            key=at(6, lambda m, p, name: m.key(p, name))),
    declare("company_page",
            what="the company's page in the list window while the game's own company window is empty, ALTA_COMPANY_PAGE",
            opens="J, or the company's name on the bar",
            closes="J again, or as the list window",
            rejoin="company_page.joined(server), by name in _join_windows",
            scripts=no("a page of the list window: shop_window.py has the scripts"),
            copies=no("the same"),
            click=no("the same: shop_window.feed_click turns its pages"),
            live=no("the same"),
            key=at(10, lambda m, p, name: m.key(p, name))),
    declare("ranch_panel",
            what="the inside of the game's own ranch window, Ranch Management, and its question before Pack Up, ALTA_RANCH_PANEL",
            opens="U (build_menu.py asks it first), or the ranch's name on the bar",
            closes="U again, Escape, the X, a button that leads elsewhere, or walking away",
            rejoin="ranch_panel.joined(server), by name in _join_windows; its texts are taken back there",
            scripts=no("the window's script (1105) is a row of windows.py"),
            copies=no(f"its parts are on the body only while it is open: ranch_panel.with_parts, {_HOOK} (wire_instances)"),
            click=at(45, lambda m, p, c: m.feed_click(c.entity, c.instance, c.state, c.event)),
            live=no("the same: with_parts gives 1105 its texts"),
            key=at(20, lambda m, p, name: m.key(p, name)),
            opened=at(20, lambda m, p, name: m.opened(p, name))),
)

# Modules of ds/world that look like a window by their name and are not one of the PARTS: the reason for each.
EXCEPTIONS = {
    "loot_window": "a page of the list window (shop_pages.Page), opened by loot.py at a chest: the shop window's steps serve it",
    "learn_window": "no window: it tells the crafting window which recipes are learned (craft_window's step asks "
                    "learning.window_state); its part goes on the body in ds/server.py (wire_instances)",
    "gear_page": "pages of the list window (shop_pages.Page): repair, quality, pelts; the shop window's steps serve them",
    "shop_pages": "the pages of the list window; shop_window is declared and asks them",
    "window_actions": "no window: it names the type of a value that leaves a window part (input_decode.py)",
    "window_registry": "this file: the list of the windows, no window",
}

# Modules that have a hook of the same NAME as one of the four chains but are no part of panels.py: ds/server.py asks
# them itself, before and after the panels (its own long chains; the code review's item 7 is about those).
SERVER_PARTS = frozenset("""body_sounds crosshair daynight death discovery downed health outpost_marks prompts quick_slots
    run_anim saddle tip_widget waymarks weapons worldmap""".split())


def _steps(given) -> tuple:
    """What a window declared for one chain, as steps: (steps, why it is none of them)."""
    if isinstance(given, Step):
        return (given,), ""
    if isinstance(given, tuple) and given and all(isinstance(one, Step) for one in given):
        return given, ""
    if isinstance(given, No):
        return (), "" if given.strip() else "no(...) without a reason"
    return (), "nothing is said" if given is None else f"neither a step nor no(...): {given!r}"


def _unsound(step: Step) -> str:
    """Why this step cannot be run ('' when it can). `chains` leaves such a step out."""
    if not callable(step.call):
        return "cannot be called"
    if step.on not in (ANY, OTHER, OWN):
        return f"has an `on` that is none of any, other, own: {step.on!r}"
    return "" if isinstance(step.order, int) else f"has a place that is no number: {step.order!r}"


def _lost(part: Part) -> bool:
    """Is this part named after a module that ds/world has not (a typing mistake)? Imports no window."""
    if part.held:
        return False
    try:
        return importlib.util.find_spec(f"{__package__}.{part.name}") is None
    except (ImportError, ValueError):
        return True


def faults(parts) -> list:
    """What is wrong with these declarations, in words; [] when nothing is. Runs no hook and imports no window.
    Each line that has a consequence for a real run says it (a test run stops at any of them)."""
    out, names = [], [part.name for part in parts]
    for name in sorted({n for n in names if names.count(n) > 1}):
        out.append(f"the window {name} is declared {names.count(name)} times")
    for part in parts:
        for word in ("what", "opens", "closes", "rejoin"):
            if not (getattr(part, word) or "").strip():
                out.append(f"the window {part.name} does not say `{word}`")
        for chain in CHAINS + MORE:
            given = getattr(part, chain)
            if given is None and chain in MORE:
                continue
            steps, why = _steps(given)
            if why:
                out.append(f"the window {part.name} forgot the chain `{chain}` ({why}): give it a step or no('why not'). "
                           "It has no step there")
            for step in steps:
                if _unsound(step):
                    out.append(f"the window {part.name}: the step {step.order} of `{chain}` {_unsound(step)}. That step is left out")
        if _lost(part):
            out.append(f"the window {part.name} is no module of ds/world. All its steps are left out")
    for chain in CHAINS + MORE:
        seen: dict = {}
        for part in parts:
            for step in _steps(getattr(part, chain))[0]:
                if _unsound(step) or _lost(part):
                    continue                             # it is in no chain, so it takes nobody's place
                if step.order in seen:
                    out.append(f"`{chain}`: {seen[step.order]} and {part.name} have the same place, {step.order}. "
                               "Both are asked, in the order they are declared")
                seen.setdefault(step.order, part.name)
    return out


def undeclared(parts, folder: str | None = None) -> list:
    """The files of ds/world that are a window by their name and neither declared nor in EXCEPTIONS."""
    known = {part.name for part in parts} | set(EXCEPTIONS)
    try:
        files = sorted(os.listdir(folder or os.path.dirname(os.path.abspath(__file__))))
    except OSError:
        return []
    stems = [f[:-3] for f in files if f.endswith(".py")]
    looks = [s for s in stems if s.endswith(("_window", "_page", "_pages")) or s.startswith("window")]
    return [f"the file {s}.py looks like a window and is not declared: add it to PARTS, or to EXCEPTIONS with the reason"
            for s in looks if s not in known]


def chains(parts) -> dict:
    """{chain: ((part, step), ...)} in the order of the numbers. Only what can be run: a step that cannot be called and every
    step of a part that is no module are left out (`faults` names them), so that a real run never stops at one of them."""
    there = [part for part in parts if not _lost(part)]
    return {chain: tuple(sorted(((part, step) for part in there for step in _steps(getattr(part, chain))[0] if not _unsound(step)),
                                key=lambda row: row[1].order)) for chain in CHAINS + MORE}


BUILT = chains(PARTS)
FAULTS = tuple(faults(PARTS) + undeclared(PARTS))


class Forgotten(Exception):
    """A window's declaration is not whole. Raised in a test run only."""


def strict() -> bool:
    """Is this a test run? There a fault in the declarations stops at once; a real run plays on (the player comes first).
    The tests of this server are files named test_*.py that are started as they are, or by pytest."""
    return os.path.basename(sys.argv[0] or "").startswith("test_") or "pytest" in sys.modules


def check(found=None, stop: bool | None = None) -> tuple:
    """HOOK: panels.HudPanels.__init__. -> what is wrong (nothing: ()). A test run raises Forgotten with all of it.
    `found`: the faults to speak of (None: those of PARTS); `stop`: raise or not (None: only in a test run)."""
    found = FAULTS if found is None else found
    if found and (strict() if stop is None else stop):
        raise Forgotten("window_registry.py: " + "; ".join(found))
    for line in found:
        log.warning("[WINDOWS] %s. The server goes on", line)
    return tuple(found)


def _of(part: Part, panels):
    """The module of a part as `from . import name` gives it; for a held part the object on the HudPanels (None: off)."""
    if part.held:
        return getattr(panels, part.name, None)
    try:
        return getattr(sys.modules[__package__], part.name)
    except AttributeError:
        return importlib.import_module(f".{part.name}", __package__)


# --- the chains, as panels.HudPanels runs them -------------------------------------------------------------------------
def body_scripts(panels, extra: str) -> str:
    for part, step in BUILT["scripts"]:
        m = _of(part, panels)
        if m:
            extra = step.call(m, panels, extra)
    return extra


def with_copies(panels, instances: list) -> list:
    for part, step in BUILT["copies"]:
        m = _of(part, panels)
        if m:
            instances = step.call(m, panels, instances)
    return instances


def feed_click(panels, entity: int, instance: int, state: int, event: str, texts=()) -> bool:
    c = Click(entity, instance, state, event, texts)
    for part, step in BUILT["click"]:
        m = _of(part, panels)
        if m and step.call(m, panels, c):
            return True
    return False


def live_state(panels, netid: int, state: dict, entity: int, instances: dict, backpack: int = 0) -> dict | None:
    c = Live(netid, state, entity, instances, backpack)
    for part, step in BUILT["live"]:
        if step.on != ANY:
            if c.own is None:
                c.own = panels._is_own(netid, state)
            if c.own != (step.on == OWN):
                continue
        m = _of(part, panels)
        if not m:
            continue
        answer = step.call(m, panels, c)
        if not step.first:
            c.made = answer
        elif answer:
            return answer
    return c.made


def key(panels, name: str) -> bool:
    """A window's key or its name on the bar. -> True: a part took it, the game's own window is not opened or closed."""
    for part, step in BUILT["key"]:
        m = _of(part, panels)
        if m and step.call(m, panels, name):
            return True
    return False


def opened(panels, name: str | None) -> None:
    """A window was opened (None: all were closed)."""
    for part, step in BUILT["opened"]:
        m = _of(part, panels)
        if m:
            step.call(m, panels, name)
